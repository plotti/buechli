"""Fremdwährungskurse: Monatsmittelkurse des BAZG (die Kurse, auf die die ESTV verweist).

Abgefragte Kurse werden in journal/kurse.beancount als `price`-Einträge festgehalten. So bleibt
nachvollziehbar, mit welchem Kurs gebucht wurde, auch wenn die Quelle später nicht mehr erreichbar ist.

Regel: pro Firma und Jahr immer dieselbe Methode verwenden. buechli nimmt den Monatsmittelkurs des
Monats, in dem der Geschäftsfall liegt. Ist dieser Monat noch nicht publiziert (laufender Monat),
gilt der letzte publizierte Monat, und das wird im Hinweis gesagt.
"""

import re
import urllib.request
from datetime import date
from decimal import Decimal
from pathlib import Path
from xml.etree import ElementTree as ET

URL = "https://www.backend-rates.bazg.admin.ch/api/xmlavgmonth?j={jahr}&m={monat}"
DATEI = "journal/kurse.beancount"
KOPF = ("; Monatsmittelkurse des BAZG (https://www.bazg.admin.ch), vom Befehl `buechli kurs` eingetragen.\n"
        "; Datum = erster Tag des Monats, für den der Kurs gilt. Nicht von Hand ändern.\n")
PREIS = re.compile(r"^(\d{4})-(\d{2})-01 price ([A-Z]{3})\s+([\d.]+) CHF", re.M)


def parse_bazg(xml):
    """XML des BAZG -> {Währung: CHF pro 1 Einheit}. Leeres dict, wenn der Monat (noch) nicht publiziert ist."""
    root = ET.fromstring(xml)
    kurse = {}
    for d in (e for e in root if e.tag.endswith("devise")):
        felder = {e.tag.rsplit("}", 1)[-1]: (e.text or "").strip() for e in d}
        if not felder.get("kurs"):
            continue
        einheit = Decimal(felder.get("waehrung", "1").split()[0] or 1)
        kurse[d.get("code", "").upper()] = Decimal(felder["kurs"]) / einheit
    return kurse


def lade_monat(jahr, monat, abruf=None):
    abruf = abruf or (lambda url: urllib.request.urlopen(url, timeout=30).read())
    return parse_bazg(abruf(URL.format(jahr=jahr, monat=monat)))


def gespeicherte(ordner):
    p = Path(ordner) / DATEI
    if not p.exists():
        return {}
    return {(int(j), int(m), w): Decimal(k) for j, m, w, k in PREIS.findall(p.read_text())}


def _speichern(ordner, jahr, monat, waehrung, kurs):
    p = Path(ordner) / DATEI
    p.parent.mkdir(parents=True, exist_ok=True)
    alt = p.read_text() if p.exists() else KOPF
    p.write_text(alt.rstrip("\n") + f"\n{jahr:04d}-{monat:02d}-01 price {waehrung} {kurs.normalize():f} CHF\n")


def _vormonat(jahr, monat):
    return (jahr - 1, 12) if monat == 1 else (jahr, monat - 1)


def kurs(ordner, waehrung, datum, abruf=None, heute=None):
    """Kurs CHF pro 1 Einheit `waehrung` für das Datum. Gibt (kurs, quelle, hinweis) zurück."""
    waehrung = waehrung.upper()
    if waehrung == "CHF":
        return Decimal(1), "", ""
    heute = heute or date.today()
    jahr, monat = datum.year, datum.month
    hinweis = ""
    if (jahr, monat) >= (heute.year, heute.month):
        jahr, monat = _vormonat(heute.year, heute.month)
        hinweis = f"Monatsmittel {datum:%m.%Y} noch nicht publiziert, verwendet: {monat:02d}.{jahr}"
    cache = gespeicherte(ordner)
    for _ in range(3):  # notfalls bis zu zwei Monate zurück, falls das BAZG spät publiziert
        if (jahr, monat, waehrung) in cache:
            return cache[(jahr, monat, waehrung)], f"BAZG Monatsmittel {monat:02d}.{jahr}", hinweis
        kurse = lade_monat(jahr, monat, abruf)
        if waehrung in kurse:
            _speichern(ordner, jahr, monat, waehrung, kurse[waehrung])
            return kurse[waehrung], f"BAZG Monatsmittel {monat:02d}.{jahr}", hinweis
        if kurse:
            raise LookupError(f"Das BAZG führt keinen Kurs für {waehrung}.")
        jahr, monat = _vormonat(jahr, monat)
        hinweis = f"Monatsmittel {datum:%m.%Y} noch nicht publiziert, verwendet: {monat:02d}.{jahr}"
    raise LookupError(f"Kein Monatsmittelkurs für {waehrung} um {datum:%m.%Y} gefunden.")


def umrechnen(betrag, kurs_):
    return (Decimal(betrag) * kurs_).quantize(Decimal("0.01"))
