"""Firmen- und Kundendaten aus firma.toml und kunden.toml im Firmenordner."""

import tomllib
from pathlib import Path

from buechli.journal import JournalFehler

STANDARD = {
    "firma": {"land": "CH", "email": "", "telefon": "", "web": "", "uid": ""},
    "konten": {},
    "rechnung": {
        "nummer": "R-{jahr}-{nr:03d}",
        "zahlungsfrist_tage": 30,
        "einleitung": "Wir danken für Ihren Auftrag und stellen Ihnen in Rechnung:",
        "schluss": "Zahlbar innert {frist} Tagen, bis {faellig}. Besten Dank.",
        "gruss": "Freundliche Grüsse",
    },
    "offerte": {
        "nummer": "O-{jahr}-{nr:03d}",
        "gueltig_tage": 30,
        "einleitung": "Gerne unterbreiten wir Ihnen folgendes Angebot:",
        "schluss": "Wir freuen uns auf Ihren Auftrag.",
        "gruss": "",
        "bedingungen": "offerten/bedingungen.md",
        "annahme": "Hiermit bestätige ich die oben aufgeführten Leistungen und akzeptiere die Bedingungen.",
    },
    "mahnung": {
        "frist_tage": 10,
        "abstand_tage": 14,
        "gebuehr": [0, 0, 0],
        "titel": ["Zahlungserinnerung", "2. Mahnung", "Letzte Mahnung"],
        "texte": [
            "Bei der Durchsicht unserer Buchhaltung haben wir festgestellt, dass die Rechnung {nummer} vom "
            "{datum} noch offen ist. Vermutlich ist sie untergegangen. Wir bitten Sie, den Betrag bis {frist} "
            "zu überweisen. Hat sich Ihre Zahlung mit diesem Schreiben gekreuzt, betrachten Sie es bitte als "
            "gegenstandslos.",
            "Leider haben wir für die Rechnung {nummer} vom {datum} trotz unserer Erinnerung noch keine Zahlung "
            "erhalten. Bitte überweisen Sie den offenen Betrag bis {frist}.",
            "Die Rechnung {nummer} vom {datum} ist trotz zweier Mahnungen noch offen. Wir bitten Sie, den Betrag "
            "bis spätestens {frist} zu begleichen. Andernfalls müssen wir weitere Schritte prüfen.",
        ],
    },
}

PFLICHT_FIRMA = ["name", "strasse", "plz", "ort", "iban"]
PFLICHT_KONTEN = ["forderungen", "ertrag"]


def _mischen(basis, neu):
    aus = dict(basis)
    for k, v in neu.items():
        aus[k] = _mischen(basis[k], v) if isinstance(v, dict) and isinstance(basis.get(k), dict) else v
    return aus


def lade_firma(ordner):
    p = Path(ordner) / "firma.toml"
    if not p.exists():
        raise JournalFehler("firma.toml fehlt. Vorlage: vorlagen/firma/firma.toml im buechli-Repo.")
    f = _mischen(STANDARD, tomllib.loads(p.read_text()))
    fehlt = [f"firma.{k}" for k in PFLICHT_FIRMA if not f["firma"].get(k)] + \
            [f"konten.{k}" for k in PFLICHT_KONTEN if not f["konten"].get(k)]
    if fehlt:
        raise JournalFehler(f"In firma.toml fehlt: {', '.join(fehlt)}")
    return f


def lade_kunden(ordner):
    p = Path(ordner) / "kunden.toml"
    return tomllib.loads(p.read_text()) if p.exists() else {}


def kunde(ordner, kuerzel):
    kunden = lade_kunden(ordner)
    if kuerzel not in kunden:
        raise JournalFehler(f"Kunde «{kuerzel}» steht nicht in kunden.toml.")
    k = dict(kunden[kuerzel])
    k.setdefault("land", "CH")
    fehlt = [x for x in ("name", "plz", "ort") if not k.get(x)]
    if fehlt:
        raise JournalFehler(f"Kunde «{kuerzel}»: es fehlt {', '.join(fehlt)} (strukturierte Adresse ist für "
                            f"QR-Rechnungen Pflicht).")
    k["kuerzel"] = kuerzel
    return k


def adresse_qr(a):
    """Strukturierte Adresse (Typ S) für die QR-Rechnung, seit Nov. 2025 die einzig zulässige."""
    return {"name": a["name"][:70], "street": a.get("strasse", ""), "house_num": str(a.get("hausnummer", "")),
            "pcode": str(a["plz"]), "city": a["ort"], "country": a.get("land", "CH")}


def adresse_zeilen(a):
    zeilen = [a["name"]]
    if a.get("zusatz"):
        zeilen.append(a["zusatz"])
    strasse = f"{a.get('strasse', '')} {a.get('hausnummer', '')}".strip()
    if strasse:
        zeilen.append(strasse)
    land = "" if a.get("land", "CH") == "CH" else f"{a['land']}-"
    zeilen.append(f"{land}{a['plz']} {a['ort']}")
    return zeilen
