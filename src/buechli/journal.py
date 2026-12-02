"""Gemeinsame Hilfen rund ums Journal: laden, Salden, Kontonamen, Jahresrechnung, Buchungen anhängen."""

import hashlib
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path

from beancount import loader
from beancount.core import data

HAUPTDATEI = "main.beancount"
RAPPEN = Decimal("0.01")
MONATE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August",
          "September", "Oktober", "November", "Dezember"]


class JournalFehler(Exception):
    pass


def laden(ordner):
    eintraege, fehler, optionen = loader.load_file(str(Path(ordner) / HAUPTDATEI))
    return eintraege, fehler, optionen


def laden_ohne_fehler(ordner):
    eintraege, fehler, optionen = laden(ordner)
    if fehler:
        raise JournalFehler("Journal hat Fehler, zuerst `buechli pruefen` laufen lassen.")
    return eintraege, optionen


def buchungen(eintraege, jahr=None):
    for e in eintraege:
        if isinstance(e, data.Transaction) and (jahr is None or e.date.year == jahr):
            yield e


def belege_von(t):
    return [v for k, v in t.meta.items() if k.startswith("beleg") and k != "beleg-nr" and isinstance(v, str)]


def sha256(pfad):
    h = hashlib.sha256()
    with open(pfad, "rb") as f:
        for block in iter(lambda: f.read(1 << 16), b""):
            h.update(block)
    return h.hexdigest()


def salden(eintraege, bis, von=None):
    s = defaultdict(Decimal)
    for t in buchungen(eintraege):
        if t.date > bis or (von and t.date < von):
            continue
        for p in t.postings:
            s[p.account] += p.units.number
    return s


def kontonamen(eintraege):
    def lesbar(konto):
        teil = konto.split(":")[-1]
        return teil.split("-", 1)[-1].replace("-", " ") if "-" in teil else teil
    return {e.account: e.meta.get("name", lesbar(e.account)) for e in eintraege if isinstance(e, data.Open)}


def kontonummer(konto):
    return konto.split(":")[-1].split("-")[0]


def chf(x):
    x = Decimal(x).quantize(RAPPEN)
    s = f"{abs(x):,.2f}".replace(",", "'")
    return f"-{s}" if x < 0 else s


def datum_lang(d):
    return f"{d.day}. {MONATE[d.month - 1]} {d.year}"


@dataclass
class Jahresrechnung:
    jahr: int
    titel: str
    aktiven: list  # (konto, name, betrag)
    passiven: list
    erfolg: list  # (konto, name, betrag) Ertrag positiv, Aufwand negativ
    gewinn: Decimal
    differenz: Decimal

    @property
    def total_aktiven(self):
        return sum((b for _, _, b in self.aktiven), Decimal(0))

    @property
    def total_passiven(self):
        return sum((b for _, _, b in self.passiven), Decimal(0))


def jahresrechnung(eintraege, optionen, jahr):
    namen = kontonamen(eintraege)
    bilanz = salden(eintraege, date(jahr, 12, 31))
    erfolg = salden(eintraege, date(jahr, 12, 31), date(jahr, 1, 1))
    gewinn = -sum((v for k, v in erfolg.items() if k.startswith(("Ertrag", "Aufwand"))), Decimal(0))

    # Bilanz nach Saldo-Seite: Forderungen an Gesellschafter (Fremdkapital-Konto mit Soll-Saldo)
    # stehen bei den Aktiven, wie es OR 959a verlangt.
    aktiven, passiven = [], []
    for k, v in sorted(bilanz.items(), key=lambda kv: kontonummer(kv[0])):
        if v.quantize(RAPPEN) == 0 or k.startswith(("Ertrag", "Aufwand")):
            continue
        if k.startswith("Aktiven") or (k.startswith("Fremdkapital") and v > 0):
            aktiven.append((k, namen.get(k, k), v))
        else:
            passiven.append((k, namen.get(k, k), -v))
    # Beancount führt Ertrag und Aufwand über die Jahre weiter. Ergebnisse früherer Jahre, die (noch) nicht mit
    # einer Gewinnverwendung aufs Eigenkapital gebucht sind, erscheinen als eigene Zeile im Eigenkapital.
    vorjahre = -sum((v for k, v in salden(eintraege, date(jahr - 1, 12, 31)).items()
                     if k.startswith(("Ertrag", "Aufwand"))), Decimal(0))
    if vorjahre.quantize(RAPPEN) != 0:
        passiven.append(("", "Ergebnis Vorjahre (Gewinnverwendung nicht gebucht)", vorjahre))
    passiven.append(("", "Jahresergebnis", gewinn))
    er = [(k, namen.get(k, k), -v) for k, v in sorted(erfolg.items(), key=lambda kv: kontonummer(kv[0]))
          if k.startswith(("Ertrag", "Aufwand")) and v.quantize(RAPPEN) != 0]
    jr = Jahresrechnung(jahr, optionen.get("title", ""), aktiven, passiven, er, gewinn, Decimal(0))
    jr.differenz = jr.total_aktiven - jr.total_passiven
    return jr


def journal_datei(ordner, jahr):
    p = Path(ordner) / "journal" / f"{jahr}.beancount"
    if not p.exists():
        raise JournalFehler(f"journal/{jahr}.beancount gibt es nicht. Zuerst das Jahr {jahr} eröffnen "
                            f"(Skill buechli-abschluss, Schritt «Neues Jahr eröffnen»).")
    if (Path(ordner) / "abschluss" / str(jahr) / "manifest.json").exists():
        raise JournalFehler(f"Das Jahr {jahr} ist gesperrt. Buchungen gehören ins laufende Jahr.")
    return p


def anhaengen(ordner, jahr, text):
    """Hängt Buchungen ans Jahresjournal an. Beancount sortiert selbst nach Datum."""
    p = journal_datei(ordner, jahr)
    alt = p.read_text()
    p.write_text(alt.rstrip("\n") + "\n\n" + text.strip("\n") + "\n")
    return p


def esc(s):
    return str(s).replace("\\", "\\\\").replace('"', '\\"')
