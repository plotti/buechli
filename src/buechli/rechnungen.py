"""Rechnungen, offene Posten, Mahnungen, wiederkehrende und Serienrechnungen.

Eine Rechnung ist eine TOML-Datei unter rechnungen/<JAHR>/. Beim Erstellen bekommt sie eine Nummer,
ein PDF mit QR-Zahlteil und eine Buchung (Forderungen an Ertrag) im Journal. Offene Posten ergeben sich
aus dem Journal: Rechnungsbuchungen, Zahlungen und Mahngebühren tragen dieselbe Metazeile `rechnung:`.

    kunde = "primarschule-seen"       # Kürzel aus kunden.toml (oder kunden = [...] / segment = "...")
    datum = 2026-12-02                # optional, Standard heute
    titel = "Driftcart-Nachmittag"
    waehrung = "CHF"                  # CHF oder EUR
    [[position]]
    text = "Miete 6 Driftcarts, halber Tag"
    menge = 1
    preis = 450.00
    konto = "Ertrag:3100-..."         # optional, Standard aus firma.toml
"""

import calendar
import re
import tomllib
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path


from buechli import kurse, pdf
from buechli.firma import kunde as lade_kunde
from buechli.firma import lade_kunden
from buechli.journal import (MONATE, RAPPEN, JournalFehler, anhaengen, buchungen, chf, esc, journal_datei,
                             laden_ohne_fehler)

INTERVALLE = {"monatlich": 1, "quartalsweise": 3, "halbjaehrlich": 6, "jaehrlich": 12}


# --- Referenz und Nummer ------------------------------------------------------

def rf_referenz(nummer):
    """Creditor Reference nach ISO 11649 (SCOR), passt zu jeder normalen IBAN."""
    rumpf = re.sub(r"[^0-9A-Za-z]", "", nummer).upper()[:21]
    n = int("".join(str(int(z, 36)) for z in rumpf + "RF00"))
    return f"RF{98 - n % 97:02d}{rumpf}"


def _gebrauchte_nummern(ordner, eintraege):
    nummern = {t.meta["rechnung"] for t in buchungen(eintraege) if "rechnung" in t.meta}
    nummern |= {p.stem for p in (Path(ordner) / "rechnungen").glob("*/*.toml")}
    return nummern


def naechste_nummer(ordner, eintraege, firma, jahr):
    fmt = firma["rechnung"]["nummer"]
    gebraucht = _gebrauchte_nummern(ordner, eintraege)
    hoechste = max((nr for nr in range(1, 10000) if fmt.format(jahr=jahr, nr=nr) in gebraucht), default=0)
    return fmt.format(jahr=jahr, nr=hoechste + 1)


# --- Erstellen ----------------------------------------------------------------

def _dez(x):
    return Decimal(str(x))


def positionen(spec, firma):
    aus = []
    for p in spec.get("position", []):
        menge = _dez(p.get("menge", 1))
        preis = _dez(p["preis"])
        aus.append({"text": p["text"], "beschreibung": p.get("beschreibung", ""), "einheit": p.get("einheit", ""),
                    "menge": menge, "preis": preis, "betrag": (menge * preis).quantize(RAPPEN),
                    "konto": p.get("konto", firma["konten"]["ertrag"])})
    if not aus:
        raise JournalFehler("Die Rechnung hat keine Position ([[position]] mit text und preis).")
    return aus


def kunden_der_spec(ordner, spec):
    if "kunde" in spec:
        return [spec["kunde"]]
    if "kunden" in spec:
        return list(spec["kunden"])
    if "segment" in spec:
        treffer = [k for k, v in lade_kunden(ordner).items() if v.get("segment") == spec["segment"]]
        if not treffer:
            raise JournalFehler(f"Kein Kunde mit segment = \"{spec['segment']}\" in kunden.toml.")
        return treffer
    raise JournalFehler("Die Rechnung braucht kunde = \"...\" (oder kunden = [...] / segment = \"...\").")


@dataclass
class Erstellt:
    nummer: str
    pdf: Path
    total: Decimal
    waehrung: str
    total_chf: Decimal
    kunde: str
    hinweis: str = ""


def erstelle(ordner, eintraege, firma, spec, kuerzel, nummer=None, meta=None, vorschau=False):
    """Erzeugt PDF und Buchung für eine Rechnung an einen Kunden."""
    ordner = Path(ordner)
    k = lade_kunde(ordner, kuerzel)
    datum = spec.get("datum") or date.today()
    jahr = datum.year
    if not vorschau:
        journal_datei(ordner, jahr)  # prüft, ob das Jahr offen ist
    pos = positionen(spec, firma)
    waehrung = spec.get("waehrung", "CHF").upper()
    if waehrung not in ("CHF", "EUR"):
        raise JournalFehler("QR-Rechnungen gibt es nur in CHF oder EUR.")
    nummer = nummer or naechste_nummer(ordner, eintraege, firma, jahr)
    if not vorschau and nummer in {t.meta.get("rechnung") for t in buchungen(eintraege) if "faellig" in t.meta}:
        raise JournalFehler(f"Rechnung {nummer} ist schon gebucht.")
    frist = int(k.get("zahlungsfrist_tage", spec.get("zahlungsfrist_tage", firma["rechnung"]["zahlungsfrist_tage"])))
    faellig = datum + timedelta(days=frist)
    total = sum((p["betrag"] for p in pos), Decimal(0))
    titel = spec.get("titel", "").replace("{name}", k["name"])
    r = {"nummer": nummer, "datum": datum, "faellig": faellig, "titel": titel, "frist": frist,
         "positionen": pos, "bezug": spec.get("bezug", ""),
         "total": total, "waehrung": waehrung, "referenz": rf_referenz(nummer)}

    if vorschau:
        ziel = ordner / "eingang" / f"vorschau-{nummer}-{kuerzel}.pdf"
    else:
        ziel = ordner / "rechnungen" / str(jahr) / f"{nummer}.pdf"
    ziel.parent.mkdir(parents=True, exist_ok=True)
    pdf.rechnung_pdf(ziel, firma, k, r)
    if vorschau:
        return Erstellt(nummer, ziel, total, waehrung, total, kuerzel, "Vorschau, nicht gebucht")

    # Buchung: Fremdwährung zum Monatsmittelkurs in CHF, Originalbetrag als Metadatum
    kurs, quelle, hinweis = kurse.kurs(ordner, waehrung, datum)
    ertrag = {}
    for p in pos:
        ertrag[p["konto"]] = ertrag.get(p["konto"], Decimal(0)) + kurse.umrechnen(p["betrag"], kurs)
    total_chf = sum(ertrag.values(), Decimal(0))
    z = [f'{datum} * "{esc(k["name"])}" "Rechnung {nummer}{": " + esc(titel) if titel else ""}"',
         f'  rechnung: "{nummer}"', f'  referenz: "{r["referenz"]}"', f"  faellig: {faellig}",
         f'  kunde: "{kuerzel}"', f'  beleg: "{ziel.relative_to(ordner)}"']
    for m, w in (meta or {}).items():
        z.append(f'  {m}: "{esc(w)}"')
    if waehrung != "CHF":
        z += [f'  original: "{waehrung} {total:.2f}"', f'  kurs: "{kurs.normalize():f} ({quelle})"']
    z.append(f"  {firma['konten']['forderungen']:<50} {total_chf:>10} CHF")
    for konto, betrag in ertrag.items():
        z.append(f"  {konto:<50} {-betrag:>10} CHF")
    anhaengen(ordner, jahr, "\n".join(z))
    # Die Rechnungsdaten neben dem PDF ablegen (Nachvollziehbarkeit)
    toml = ziel.with_suffix(".toml")
    if not toml.exists():
        toml.write_text(_als_toml(spec, kuerzel, nummer, datum))
    return Erstellt(nummer, ziel, total, waehrung, total_chf, kuerzel, hinweis)


def _als_toml(spec, kuerzel, nummer, datum):
    def wert(v):
        if isinstance(v, str):
            return '"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"'
        return str(v)
    z = [f'nummer = "{nummer}"', f'kunde = "{kuerzel}"', f"datum = {datum}"]
    z += [f"{k} = {wert(v)}" for k, v in spec.items()
          if k not in ("nummer", "kunde", "kunden", "segment", "datum", "position", "intervall", "start", "ende", "tag")]
    for p in spec.get("position", []):
        z.append("\n[[position]]")
        z += [f"{k} = {wert(v)}" for k, v in p.items()]
    return "\n".join(z) + "\n"


def erstelle_aus_datei(ordner, eintraege, firma, datei, vorschau=False):
    datei = Path(datei)
    spec = tomllib.loads(datei.read_text())
    ergebnisse = []
    for kuerzel in kunden_der_spec(ordner, spec):
        e = erstelle(ordner, eintraege, firma, spec, kuerzel, nummer=spec.get("nummer") if "kunde" in spec else None,
                     vorschau=vorschau)
        ergebnisse.append(e)
        if not vorschau:
            eintraege, _ = laden_ohne_fehler(ordner)  # damit die nächste Nummer stimmt
    # Entwurf aufräumen: die endgültige Fassung liegt jetzt als <NUMMER>.toml neben dem PDF
    im_ordner = Path(ordner).resolve() in datei.resolve().parents
    if not vorschau and im_ordner and datei.parent.name != "wiederkehrend" \
            and datei.stem not in {e.nummer for e in ergebnisse}:
        datei.unlink()
    return ergebnisse


# --- Offene Posten --------------------------------------------------------------

@dataclass
class OffenerPosten:
    nummer: str
    kunde: str
    name: str
    datum: date
    faellig: date
    referenz: str
    betrag: Decimal  # CHF, inkl. Mahngebühren
    bezahlt: Decimal
    waehrung: str
    original: Decimal  # Betrag in Originalwährung (bei CHF = betrag ohne Gebühren)
    mahnstufe: int = 0
    letzte_mahnung: date | None = None
    beleg: str = ""

    @property
    def offen(self):
        return self.betrag - self.bezahlt


def _mahnungen(ordner, nummer):
    treffer = []
    for p in (Path(ordner) / "rechnungen").glob(f"*/{nummer}-mahnung-*.pdf"):
        m = re.search(r"-mahnung-(\d)-(\d{4}-\d{2}-\d{2})$", p.stem)
        if m:
            treffer.append((int(m[1]), date.fromisoformat(m[2])))
    return sorted(treffer)


def offene_posten(ordner, eintraege, firma, alle=False):
    forderungen = firma["konten"]["forderungen"]
    posten = {}
    bewegungen = []
    for t in buchungen(eintraege):
        nr = t.meta.get("rechnung")
        betrag = sum((p.units.number for p in t.postings if p.account == forderungen), Decimal(0))
        if not nr or betrag == 0:
            continue
        if "faellig" in t.meta:
            orig = t.meta.get("original", "")
            waehrung, original = (orig.split()[0], Decimal(orig.split()[1])) if orig else ("CHF", betrag)
            posten[nr] = OffenerPosten(nr, t.meta.get("kunde", ""), t.payee or "", t.date, t.meta["faellig"],
                                       t.meta.get("referenz", ""), betrag, Decimal(0), waehrung, original,
                                       beleg=t.meta.get("beleg", ""))
        else:
            bewegungen.append((nr, betrag))
    for nr, betrag in bewegungen:
        if nr in posten:
            if betrag > 0:
                posten[nr].betrag += betrag  # Mahngebühr
            else:
                posten[nr].bezahlt -= betrag
    for op in posten.values():
        m = _mahnungen(ordner, op.nummer)
        if m:
            op.mahnstufe, op.letzte_mahnung = m[-1]
    return sorted((op for op in posten.values() if alle or op.offen.quantize(RAPPEN) != 0), key=lambda o: o.faellig)


def mahnbar(op, firma, heute=None):
    heute = heute or date.today()
    if op.offen <= 0 or op.mahnstufe >= 3:
        return False
    if op.letzte_mahnung:
        return heute >= op.letzte_mahnung + timedelta(days=int(firma["mahnung"]["abstand_tage"]))
    return heute > op.faellig


# --- Mahnung ----------------------------------------------------------------------

def mahne(ordner, eintraege, firma, nummer, heute=None, trotzdem=False):
    heute = heute or date.today()
    op = next((o for o in offene_posten(ordner, eintraege, firma) if o.nummer == nummer), None)
    if not op:
        raise JournalFehler(f"Rechnung {nummer} ist nicht offen (oder unbekannt).")
    if not trotzdem and not mahnbar(op, firma, heute):
        grund = "noch nicht fällig" if heute <= op.faellig else \
            f"letzte Mahnung am {op.letzte_mahnung:%d.%m.%Y}" if op.letzte_mahnung else "dritte Mahnung schon verschickt"
        raise JournalFehler(f"Rechnung {nummer} ist nicht mahnbar ({grund}). Mit --trotzdem erzwingen.")
    stufe = min(op.mahnstufe + 1, 3)
    m = firma["mahnung"]
    k = lade_kunde(ordner, op.kunde)
    texte = m.get("segment", {}).get(k.get("segment", ""), {}).get("texte", m["texte"])
    gebuehr = _dez(m["gebuehr"][stufe - 1]) if stufe <= len(m["gebuehr"]) else Decimal(0)
    if op.waehrung != "CHF":
        gebuehr = Decimal(0)  # Gebühren nur in CHF-Rechnungen
        offen_anzeige = (op.original * op.offen / op.betrag).quantize(RAPPEN)
    else:
        offen_anzeige = op.offen
    frist = heute + timedelta(days=int(m["frist_tage"]))
    text = texte[stufe - 1].format(nummer=op.nummer, datum=f"{op.datum:%d.%m.%Y}", frist=f"{frist:%d.%m.%Y}",
                                   betrag=f"{op.waehrung} {chf(offen_anzeige)}", name=k["name"])
    ziel = Path(ordner) / "rechnungen" / str(op.datum.year) / f"{op.nummer}-mahnung-{stufe}-{heute}.pdf"
    ziel.parent.mkdir(parents=True, exist_ok=True)
    pdf.mahnung_pdf(ziel, firma, k, {
        "stufe": stufe, "titel": m["titel"][stufe - 1], "text": text, "datum": heute, "nummer": op.nummer,
        "rechnungsdatum": op.datum, "offen": offen_anzeige, "gebuehr": gebuehr, "total": offen_anzeige + gebuehr,
        "waehrung": op.waehrung, "referenz": op.referenz, "frist": frist})
    if gebuehr:
        konto = firma["konten"].get("mahngebuehren", firma["konten"]["ertrag"])
        anhaengen(ordner, heute.year, "\n".join([
            f'{heute} * "{esc(k["name"])}" "Mahngebühr {stufe}. Mahnung Rechnung {op.nummer}"',
            f'  rechnung: "{op.nummer}"', f'  beleg: "{ziel.relative_to(ordner)}"',
            f"  {firma['konten']['forderungen']:<50} {gebuehr:>10} CHF",
            f"  {konto:<50} {-gebuehr:>10} CHF"]))
    return stufe, ziel, offen_anzeige + gebuehr, op


# --- Wiederkehrende Rechnungen ---------------------------------------------------

def _plus_monate(d, n, tag):
    m = d.month - 1 + n
    j, m = d.year + m // 12, m % 12 + 1
    return date(j, m, min(tag, calendar.monthrange(j, m)[1]))


def perioden(vorlage, bis):
    """(Rechnungsdatum, Periodenkennung, lesbare Periode) von start bis `bis`."""
    schritt = INTERVALLE.get(vorlage.get("intervall", ""))
    if not schritt:
        raise JournalFehler(f"intervall muss eines von {', '.join(INTERVALLE)} sein.")
    start, ende = vorlage["start"], vorlage.get("ende")
    tag = int(vorlage.get("tag", start.day))
    d, i = _plus_monate(start, 0, tag), 0
    while d <= bis and (not ende or d <= ende):
        if schritt == 1:
            kenn, lesbar = f"{d:%Y-%m}", f"{MONATE[d.month - 1]} {d.year}"
        elif schritt == 3:
            q = (d.month - 1) // 3 + 1
            kenn, lesbar = f"{d.year}-Q{q}", f"{q}. Quartal {d.year}"
        elif schritt == 6:
            h = 1 if d.month <= 6 else 2
            kenn, lesbar = f"{d.year}-H{h}", f"{h}. Halbjahr {d.year}"
        else:
            kenn, lesbar = f"{d.year}", f"{d.year}"
        yield d, kenn, lesbar
        i += 1
        d = _plus_monate(start, i * schritt, tag)


def faellige_wiederkehrende(ordner, eintraege, bis=None):
    bis = bis or date.today()
    erledigt = {(t.meta.get("vorlage"), t.meta.get("periode"), t.meta.get("kunde"))
                for t in buchungen(eintraege) if "vorlage" in t.meta}
    aus = []
    for datei in sorted((Path(ordner) / "rechnungen" / "wiederkehrend").glob("*.toml")):
        v = tomllib.loads(datei.read_text())
        for kuerzel in kunden_der_spec(ordner, v):
            for d, kenn, lesbar in perioden(v, bis):
                if (datei.stem, kenn, kuerzel) not in erledigt:
                    aus.append((datei.stem, v, kuerzel, d, kenn, lesbar))
    return aus


def erstelle_wiederkehrende(ordner, eintraege, firma, bis=None):
    ergebnisse = []
    for name, v, kuerzel, d, kenn, lesbar in faellige_wiederkehrende(ordner, eintraege, bis):
        spec = dict(v, datum=d)
        spec["titel"] = v.get("titel", "").replace("{periode}", lesbar)
        spec["position"] = [dict(p, text=p["text"].replace("{periode}", lesbar)) for p in v.get("position", [])]
        ergebnisse.append(erstelle(ordner, eintraege, firma, spec, kuerzel, meta={"vorlage": name, "periode": kenn}))
        eintraege, _ = laden_ohne_fehler(ordner)
    return ergebnisse


# --- Zahlungseingang zuordnen (für den Import) -----------------------------------

def zahlung_zuordnen(betrag, text, referenz, offene):
    """Sucht zu einem Zahlungseingang den offenen Posten. Gibt (posten, sicher, grund) oder (None, ...) zurück."""
    if betrag <= 0:
        return None, False, ""
    if referenz:
        r = re.sub(r"\s", "", referenz).upper()
        for op in offene:
            if op.referenz and op.referenz == r:
                return op, True, f"Referenz {op.referenz}"
    norm = re.sub(r"[^0-9A-Z]", "", text.upper())
    for op in offene:
        if op.nummer.upper() in text.upper() or re.sub(r"[^0-9A-Z]", "", op.nummer.upper()) in norm:
            return op, True, f"Rechnungsnummer {op.nummer} im Text"
    gleich = [op for op in offene if op.offen == betrag]
    if len(gleich) == 1:
        op = gleich[0]
        woerter = {w for w in re.findall(r"[A-ZÄÖÜ]{3,}", op.name.upper())}
        namentlich = any(w in text.upper() for w in woerter)
        return op, False, f"gleicher Betrag wie {op.nummer}" + (" und Name im Text" if namentlich else "")
    return None, False, ""
