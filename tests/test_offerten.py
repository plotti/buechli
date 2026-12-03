from datetime import date
from decimal import Decimal

import pytest
import tomllib
from pypdf import PdfReader

from buechli import firma as firma_mod
from buechli import offerten, rechnungen, versand
from buechli.journal import JournalFehler, laden_ohne_fehler

OFFERTE = '''
kunde = "schule-seen"
datum = 2026-03-01
titel = "Driftcart Action pur"
[details]
Datum = "15. Mai 2026"
Teilnehmer = "25"
[[position]]
text = "Teamevent: Driftcart Action vor Ort"
beschreibung = "XL Driftcarts, inkl. Auf- und Abbau, Instruktor, Parcours"
menge = 1
einheit = "Pauschale"
preis = 2900
[[position]]
text = "Transport und Logistik"
preis = 0
'''


def _neu(ordner, text=OFFERTE):
    (ordner / "eingang").mkdir(exist_ok=True)
    (ordner / "eingang/o.toml").write_text(text)
    (ordner / "offerten").mkdir(exist_ok=True)
    (ordner / "offerten/bedingungen.md").write_text("## Stornierung\nBis 14 Tage vorher kostenlos.\n\n- Helmpflicht\n")
    return offerten.erstelle(ordner, firma_mod.lade_firma(ordner), ordner / "eingang/o.toml")


def test_offerte_erstellen(firma):
    o = _neu(firma)
    assert o["nummer"] == "O-2026-001" and o["total"] == Decimal("2900.00")
    assert o["gueltig_bis"] == date(2026, 3, 31)
    text = " ".join(p.extract_text() for p in PdfReader(str(o["pdf"])).pages)
    for wort in ("Offerte O-2026-001", "15. Mai 2026", "inkl.", "1 Pauschale", "Stornierung", "Helmpflicht",
                 "Unterschrift", "31.03.2026"):
        assert wort in text, wort
    spec = tomllib.loads((firma / "offerten/2026/O-2026-001.toml").read_text())
    assert spec["status"] == "offen" and spec["nummer"] == "O-2026-001"
    assert not (firma / "eingang/o.toml").exists()
    assert _neu(firma)["nummer"] == "O-2026-002"
    # Offerten werden nicht gebucht
    assert "O-2026" not in (firma / "journal/2026.beancount").read_text()


def test_verrechnen(firma):
    o = _neu(firma)
    f = firma_mod.lade_firma(firma)
    offerten.setze_status(firma, o["nummer"], "angenommen")
    eintraege, _ = laden_ohne_fehler(firma)
    e = offerten.verrechnen(firma, eintraege, f, o["nummer"], date(2026, 5, 16))
    assert e.nummer == "R-2026-001" and e.total == Decimal("2900.00")
    text = PdfReader(str(e.pdf)).pages[0].extract_text()
    assert "Gemäss Offerte O-2026-001 vom 01.03.2026" in text and "inkl." in text
    journal = (firma / "journal/2026.beancount").read_text()
    assert 'offerte: "O-2026-001"' in journal
    [op] = rechnungen.offene_posten(firma, laden_ohne_fehler(firma)[0], f)
    assert op.offen == Decimal("2900.00")
    assert offerten.alle(firma)[0]["status"] == "verrechnet" and offerten.alle(firma)[0]["rechnung"] == "R-2026-001"
    with pytest.raises(JournalFehler):
        offerten.verrechnen(firma, laden_ohne_fehler(firma)[0], f, o["nummer"])


def test_abgelehnt_nicht_verrechenbar(firma):
    o = _neu(firma)
    offerten.setze_status(firma, o["nummer"], "abgelehnt")
    with pytest.raises(JournalFehler):
        offerten.verrechnen(firma, laden_ohne_fehler(firma)[0], firma_mod.lade_firma(firma), o["nummer"])


def test_offerte_per_mail(firma):
    (firma / "kunden.toml").write_text((firma / "kunden.toml").read_text().replace(
        'segment = "schule"', 'segment = "schule"\nemail = "sek@schule.example"'))
    f = firma / "firma.toml"
    f.write_text(f.read_text().replace('email = ""', 'email = "info@test.example"', 1))
    o = _neu(firma)
    m = versand.baue_mail(firma, laden_ohne_fehler(firma)[0], firma_mod.lade_firma(firma), o["nummer"])
    assert m.art == "offerte" and m.anhang.name == "O-2026-001.pdf" and "31.03.2026" in m.text
