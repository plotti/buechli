"""Belege aus eingang/belege/ automatisch den Buchungen zuordnen.

Für jede Datei:
  1. Gleiche Datei schon unter belege/? → doppelt, aus dem Eingang entfernen.
  2. Text lesen: PDF-Text (pypdf), bei Fotos Texterkennung mit tesseract (falls installiert),
     dazu Dateiname und die Notiz aus der .txt daneben.
  3. Beträge, Daten und Händlerwörter herauslesen.
  4. Kandidaten: Buchungen ohne Beleg in offenen Jahren. Ein Treffer braucht denselben Betrag
     (CHF-Betrag der Buchung oder ein Betrag aus dem Buchungstext, z.B. «EUR 14.92») und ein Datum
     innert 45 Tagen. Verknüpft wird nur, wenn genau eine Buchung passt.
  5. Treffer: Datei nach belege/<JAHR>/ verschieben, `beleg:` in die Buchung schreiben.
     Alles andere bleibt im Eingang und wird gemeldet.
"""

import re
import shutil
import subprocess
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path

from buechli.importe import merkmale
from buechli.journal import RAPPEN, belege_von, buchungen, esc, sha256

EINGANG = "eingang/belege"
BILD = {".jpg", ".jpeg", ".png", ".heic", ".webp", ".tif", ".tiff"}
TAGE = 45
MONATE = {"jan": 1, "feb": 2, "mär": 3, "mar": 3, "mrz": 3, "apr": 4, "mai": 5, "may": 5, "jun": 6, "jul": 7,
          "aug": 8, "sep": 9, "okt": 10, "oct": 10, "nov": 11, "dez": 12, "dec": 12}
BETRAG = re.compile(r"(?<![\d.,'’])(\d{1,3}(?:['’ ]\d{3})+|\d+)[.,](\d{2})(?![\d])")
DATUM_ISO = re.compile(r"\b(20\d{2})-(\d{2})-(\d{2})\b")
DATUM_CH = re.compile(r"\b(\d{1,2})\.(\d{1,2})\.(20\d{2}|\d{2})\b")
DATUM_TEXT = re.compile(r"\b(\d{1,2})\.?\s+([A-Za-zÄÖÜäöü]{3,9})\.?\s+(20\d{2})\b")
DATUM_EN = re.compile(r"\b([A-Za-zÄÖÜäöü]{3,9})\.?\s+(\d{1,2}),\s+(20\d{2})\b")
WAEHRUNG = re.compile(r"(?:(USD|EUR|US\$|\$|€)\s*(\d+[.,]\d{2}))|(?:(\d+[.,]\d{2})\s*(USD|EUR|€|\$))")
# Ungefähre Kurse nur für die Plausibilität bei Fremdwährungsbelegen (Kartenkurs + Zuschlag weichen ab)
KURSBAND = {"USD": (Decimal("0.74"), Decimal("0.98")), "EUR": (Decimal("0.88"), Decimal("1.02"))}
TELEGRAM_PRAEFIX = re.compile(r"^\d{4}-\d{2}-\d{2}_\d{6}_[A-Za-z0-9]+_")


@dataclass
class Ergebnis:
    datei: Path
    status: str  # zugeordnet | doppelt | unklar | mehrdeutig | unlesbar
    text: str
    ziel: Path | None = None
    buchung: object = None
    kandidaten: list = field(default_factory=list)
    notiz: str = ""
    von: str = ""
    ziel_rel: str = ""


def text_aus(datei):
    if datei.suffix.lower() == ".pdf":
        try:
            from pypdf import PdfReader
            return " ".join((s.extract_text() or "") for s in PdfReader(str(datei)).pages[:4])
        except Exception:
            return ""
    if datei.suffix.lower() in BILD and shutil.which("tesseract"):
        r = subprocess.run(["tesseract", str(datei), "stdout", "-l", "deu+eng"], capture_output=True, text=True)
        return r.stdout
    return ""


def betraege(text):
    aus = set()
    for ganz, rappen in BETRAG.findall(text):
        aus.add(Decimal(re.sub(r"['’ ]", "", ganz) + "." + rappen))
    return {b for b in aus if Decimal("0.5") <= b < Decimal("1000000")}


def daten(text):
    aus = set()
    for j, m, t in DATUM_ISO.findall(text):
        aus.add((int(j), int(m), int(t)))
    for t, m, j in DATUM_CH.findall(text):
        aus.add((int(j) + (2000 if len(j) == 2 else 0), int(m), int(t)))
    for t, mname, j in DATUM_TEXT.findall(text):
        m = MONATE.get(mname[:3].lower())
        if m:
            aus.add((int(j), m, int(t)))
    for mname, t, j in DATUM_EN.findall(text):
        m = MONATE.get(mname[:3].lower())
        if m:
            aus.add((int(j), m, int(t)))
    gueltig = set()
    for j, m, t in aus:
        try:
            gueltig.add(date(j, m, t))
        except ValueError:
            pass
    return gueltig


STICHWORT = re.compile(r"(Rechnungsdatum|Belegdatum|Datum der Rechnung|Bestelldatum|Kaufdatum|Date of issue|"
                       r"Invoice date|Order date|Date paid|Datum)\W{0,5}(.{0,40})", re.I)


def rechnungsdatum(text):
    """Datum direkt hinter einem Stichwort wie «Rechnungsdatum» oder «Date of issue», sonst None."""
    for m in STICHWORT.finditer(text):
        d = daten(m.group(2))
        if d:
            return min(d)
    return None


def fremdbetraege(text):
    """{(Währung, Betrag)} für Beträge mit $/USD/€/EUR davor oder danach."""
    aus = set()
    for w1, b1, b2, w2 in WAEHRUNG.findall(text):
        w, b = (w1, b1) if w1 else (w2, b2)
        w = "USD" if "$" in w or w == "USD" else "EUR"
        aus.add((w, Decimal(b.replace(",", "."))))
    return aus


def _betraege_der_buchung(t):
    aus = {abs(p.units.number).quantize(RAPPEN) for p in t.postings if p.units}
    aus |= betraege(f"{t.narration or ''} {t.meta.get('original', '')}")
    return aus


def _gesperrt(ordner):
    return {int(p.parent.name) for p in (Path(ordner) / "abschluss").glob("*/manifest.json")}


def kandidaten(eintraege, ordner):
    gesperrt = _gesperrt(ordner)
    return [t for t in buchungen(eintraege)
            if t.date.year not in gesperrt and not belege_von(t)
            and "Saldovortrag" not in (t.narration or "")]


def _abstand(t, d):
    """Tage von Belegdatum bis Buchung. Bezahlt wird nach der Rechnung: -5 bis +TAGE zählen."""
    tage = (t.date - d).days
    return tage if -5 <= tage <= TAGE else None


def pruefe(datei, text, offene, belegt_hashes):
    if sha256(datei) in belegt_hashes:
        return Ergebnis(datei, "doppelt", text, ziel=belegt_hashes[sha256(datei)])
    if not text.strip():
        return Ergebnis(datei, "unlesbar", text)
    b, d, w, fremd = betraege(text), daten(text), merkmale(text), fremdbetraege(text)
    if not d:
        return Ergebnis(datei, "unklar", text)

    def passt_betrag(t):
        if _betraege_der_buchung(t) & b:
            return True
        # Fremdwährung: CHF-Betrag der Buchung im plausiblen Kursband, und der Händler muss passen
        chf = max(abs(p.units.number) for p in t.postings if p.units)
        if not merkmale(f"{t.payee or ''} {t.narration or ''}") & w:
            return False
        return any(KURSBAND[wae][0] * x <= chf <= KURSBAND[wae][1] * x for wae, x in fremd)

    # Ohne passenden Händler wird nie automatisch verknüpft
    betrag_passt = [t for t in offene if passt_betrag(t)
                    and merkmale(f"{t.payee or ''} {t.narration or ''}") & w]
    stichtag = rechnungsdatum(text)
    stichtage = [stichtag] if stichtag else sorted(d)
    treffer = []
    for t in betrag_passt:
        abstaende = [a for a in (_abstand(t, x) for x in stichtage) if a is not None]
        if abstaende:
            treffer.append((min(abs(a) for a in abstaende), t))
    treffer.sort(key=lambda x: x[0])
    if len(treffer) == 1 or (len(treffer) > 1 and treffer[1][0] - treffer[0][0] >= 10):
        return Ergebnis(datei, "zugeordnet", text, buchung=treffer[0][1])
    if treffer:
        return Ergebnis(datei, "mehrdeutig", text, kandidaten=[x[1] for x in treffer[:3]])
    return Ergebnis(datei, "unklar", text)


def _zielname(datei, t):
    rest = TELEGRAM_PRAEFIX.sub("", datei.name)
    rest = re.sub(r"^\d{4}-\d{2}-\d{2}_", "", rest)
    return f"{t.date}_{rest}"


def _beleg_einfuegen(ergebnisse):
    """Schreibt `beleg:`-Zeilen in die Journaldateien (von unten nach oben, damit Zeilennummern stimmen)."""
    nach_datei = {}
    for e in ergebnisse:
        nach_datei.setdefault(e.buchung.meta["filename"], []).append(e)
    for datei, liste in nach_datei.items():
        zeilen = Path(datei).read_text().split("\n")
        for e in sorted(liste, key=lambda e: -e.buchung.meta["lineno"]):
            neu = [f'  beleg: "{esc(e.ziel_rel)}"']
            if e.notiz:
                neu.append(f'  beleg-notiz: "{esc(e.notiz)}"')
            i = e.buchung.meta["lineno"]  # Zeile nach der Kopfzeile (lineno ist 1-basiert)
            zeilen[i:i] = neu
        Path(datei).write_text("\n".join(zeilen))


def _notiz(datei):
    txt = datei.with_name(datei.name + ".txt")
    if not txt.exists():
        return "", ""
    inhalt = txt.read_text()
    m = re.search(r"^notiz:\s*(.*)$", inhalt, re.M)
    v = re.search(r"^von:\s*(.*)$", inhalt, re.M)
    return (m[1].strip() if m else ""), (v[1].strip() if v else "")


def zuordnen(ordner, eintraege, ausfuehren=True):
    ordner = Path(ordner)
    eingang = ordner / EINGANG
    dateien = sorted(p for p in eingang.glob("*") if p.is_file() and p.suffix != ".txt"
                     and not p.name.startswith(".")) if eingang.exists() else []
    belegt = {sha256(p): p for p in (ordner / "belege").rglob("*") if p.is_file() and not p.name.startswith(".")}
    offene = kandidaten(eintraege, ordner)
    ergebnisse = []
    for datei in dateien:
        notiz, von = _notiz(datei)
        e = pruefe(datei, f"{text_aus(datei)} {datei.name} {notiz}", offene, belegt)
        e.notiz, e.von = notiz, von
        if e.status == "zugeordnet":
            offene.remove(e.buchung)  # zwei Belege nie auf dieselbe Buchung
            e.ziel = ordner / "belege" / str(e.buchung.date.year) / _zielname(datei, e.buchung)
            e.ziel_rel = str(e.ziel.relative_to(ordner))
        ergebnisse.append(e)

    if ausfuehren:
        for txt in eingang.glob("*.txt") if eingang.exists() else []:
            if not txt.with_suffix("").exists():  # Notiz ohne Beleg
                txt.unlink()
        zugeordnet = [e for e in ergebnisse if e.status == "zugeordnet"]
        _beleg_einfuegen(zugeordnet)
        for e in zugeordnet:
            e.ziel.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(e.datei), e.ziel)
        for e in ergebnisse:
            if e.status in ("zugeordnet", "doppelt"):
                if e.status == "doppelt":
                    e.datei.unlink()
                txt = e.datei.with_name(e.datei.name + ".txt")
                if txt.exists():
                    txt.unlink()
    return ergebnisse


def zusammenfassung(ordner, ergebnisse):
    if not ergebnisse:
        return ""
    zeilen = []
    for e in ergebnisse:
        name = TELEGRAM_PRAEFIX.sub("", e.datei.name)
        if e.status == "zugeordnet":
            t = e.buchung
            betrag = max(abs(p.units.number) for p in t.postings)
            zeilen.append(f"✓ {name} → Buchung vom {t.date:%d.%m.%Y}, CHF {betrag:.2f}, {t.narration[:40]}")
        elif e.status == "doppelt":
            zeilen.append(f"= {name} ist schon abgelegt als {e.ziel.name}, aus dem Eingang entfernt")
        elif e.status == "mehrdeutig":
            opt = "; ".join(f"{t.date:%d.%m.} {t.narration[:25]}" for t in e.kandidaten)
            zeilen.append(f"? {name}: passt zu mehreren Buchungen ({opt}), bleibt im Eingang")
        elif e.status == "unlesbar":
            zeilen.append(f"? {name}: kann ich nicht lesen, bleibt im Eingang. Ein Satz mit Betrag und Händler hilft.")
        else:
            zeilen.append(f"? {name}: keine passende Buchung ohne Beleg gefunden (vielleicht noch nicht importiert), "
                          f"bleibt im Eingang")
    return "\n".join(zeilen)
