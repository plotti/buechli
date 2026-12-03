"""Offerten: schreiben, verfolgen und in eine Rechnung umwandeln.

Eine Offerte ist eine TOML-Datei wie eine Rechnung (kunde, titel, [[position]]), dazu optional:
    gueltig_tage = 30
    [details]                 # erscheint als Tabelle über den Positionen
    Datum = "15. Mai 2026"
    Teilnehmer = "25"
Positionen können `beschreibung` (kleine Zeile darunter) und `einheit` («Pauschale») haben; Preis 0 = «inkl.».

Offerten werden nicht gebucht. Sie liegen unter offerten/<JAHR>/<NUMMER>.toml und .pdf, der Status steht
in der TOML-Datei: offen, angenommen, abgelehnt, verrechnet.
"""

import re
import tomllib
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from buechli import pdf, rechnungen
from buechli.firma import kunde as lade_kunde
from buechli.journal import JournalFehler

ORDNER = "offerten"
STATUS = ("offen", "angenommen", "abgelehnt", "verrechnet")


def _alle_dateien(ordner):
    return sorted((Path(ordner) / ORDNER).glob("*/*.toml"))


def naechste_nummer(ordner, firma, jahr):
    fmt = firma["offerte"]["nummer"]
    da = {p.stem for p in _alle_dateien(ordner)}
    nr = max((n for n in range(1, 10000) if fmt.format(jahr=jahr, nr=n) in da), default=0) + 1
    return fmt.format(jahr=jahr, nr=nr)


def lade(ordner, nummer):
    for p in _alle_dateien(ordner):
        if p.stem == nummer:
            return p, tomllib.loads(p.read_text())
    raise JournalFehler(f"Offerte {nummer} gibt es nicht.")


def alle(ordner):
    aus = []
    for p in _alle_dateien(ordner):
        s = tomllib.loads(p.read_text())
        total = sum((Decimal(str(x.get("menge", 1))) * Decimal(str(x["preis"])) for x in s.get("position", [])),
                    Decimal(0))
        aus.append({"nummer": p.stem, "kunde": s.get("kunde", ""), "datum": s.get("datum"),
                    "gueltig_bis": s.get("gueltig_bis"), "titel": s.get("titel", ""), "total": total,
                    "waehrung": s.get("waehrung", "CHF"), "status": s.get("status", "offen"),
                    "rechnung": s.get("rechnung", "")})
    return aus


def _kopfzeilen_setzen(text, werte):
    """Setzt oder ersetzt Schlüssel ganz oben in der TOML-Datei (vor der ersten Tabelle)."""
    for k, v in werte.items():
        zeile = f"{k} = {v}"
        if re.search(rf"^{k}\s*=.*$", text, re.M):
            text = re.sub(rf"^{k}\s*=.*$", zeile, text, count=1, flags=re.M)
        else:
            text = zeile + "\n" + text
    return text


def erstelle(ordner, firma, datei, vorschau=False):
    ordner, datei = Path(ordner), Path(datei)
    roh = datei.read_text()
    spec = tomllib.loads(roh)
    if "kunde" not in spec:
        raise JournalFehler("Die Offerte braucht kunde = \"…\" (Kürzel aus kunden.toml).")
    k = lade_kunde(ordner, spec["kunde"])
    datum = spec.get("datum") or date.today()
    nummer = spec.get("nummer") or naechste_nummer(ordner, firma, datum.year)
    if not vorschau and any(p.stem == nummer for p in _alle_dateien(ordner)) and datei.stem != nummer:
        raise JournalFehler(f"Offerte {nummer} gibt es schon.")
    pos = rechnungen.positionen(spec, firma)
    total = sum((p["betrag"] for p in pos), Decimal(0))
    gueltig_bis = datum + timedelta(days=int(spec.get("gueltig_tage", firma["offerte"]["gueltig_tage"])))
    o = {"nummer": nummer, "datum": datum, "gueltig_bis": gueltig_bis, "titel": spec.get("titel", ""),
         "details": spec.get("details", {}), "positionen": pos, "total": total,
         "waehrung": spec.get("waehrung", "CHF").upper()}
    bed_pfad = spec.get("bedingungen") or firma["offerte"].get("bedingungen")
    bedingungen = (ordner / bed_pfad).read_text() if bed_pfad and (ordner / bed_pfad).exists() else ""
    if vorschau:
        ziel = ordner / "eingang" / f"vorschau-{nummer}.pdf"
    else:
        ziel = ordner / ORDNER / str(datum.year) / f"{nummer}.pdf"
    ziel.parent.mkdir(parents=True, exist_ok=True)
    pdf.offerte_pdf(ziel, firma, k, o, bedingungen)
    if not vorschau:
        text = _kopfzeilen_setzen(roh, {"nummer": f'"{nummer}"', "datum": str(datum), "status": '"offen"',
                                        "gueltig_bis": str(gueltig_bis)})
        ziel.with_suffix(".toml").write_text(text)
        if datei.resolve() != ziel.with_suffix(".toml").resolve() and ordner.resolve() in datei.resolve().parents:
            datei.unlink()
    return {"nummer": nummer, "pdf": ziel, "total": total, "kunde": spec["kunde"], "name": k["name"],
            "gueltig_bis": gueltig_bis, "waehrung": o["waehrung"]}


def setze_status(ordner, nummer, status, **mehr):
    if status not in STATUS:
        raise JournalFehler(f"Status muss einer von {', '.join(STATUS)} sein.")
    pfad, spec = lade(ordner, nummer)
    if spec.get("status") == "verrechnet" and status != "verrechnet":
        raise JournalFehler(f"Offerte {nummer} ist schon verrechnet ({spec.get('rechnung')}).")
    werte = {"status": f'"{status}"', "entschieden": str(date.today())}
    werte.update({k: f'"{v}"' for k, v in mehr.items()})
    pfad.write_text(_kopfzeilen_setzen(pfad.read_text(), werte))


def verrechnen(ordner, eintraege, firma, nummer, datum=None, vorschau=False):
    """Erstellt aus der Offerte eine Rechnung (gleiche Positionen, Bezug auf die Offerte) und verbucht sie."""
    pfad, spec = lade(ordner, nummer)
    if spec.get("status") == "verrechnet":
        raise JournalFehler(f"Offerte {nummer} ist schon verrechnet mit {spec.get('rechnung')}.")
    if spec.get("status") == "abgelehnt":
        raise JournalFehler(f"Offerte {nummer} ist als abgelehnt markiert.")
    r = {k: spec[k] for k in ("titel", "waehrung", "position", "zahlungsfrist_tage") if k in spec}
    r["datum"] = datum or date.today()
    r["bezug"] = f"Gemäss Offerte {nummer} vom {spec['datum']:%d.%m.%Y}"
    e = rechnungen.erstelle(ordner, eintraege, firma, r, spec["kunde"], meta={"offerte": nummer}, vorschau=vorschau)
    if not vorschau:
        setze_status(ordner, nummer, "verrechnet", rechnung=e.nummer)
    return e
