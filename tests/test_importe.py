from decimal import Decimal
from pathlib import Path

from beancount import loader

from buechli import importe

DATEN = Path(__file__).parent / "daten"

JOURNAL = """
option "name_assets" "Aktiven"
option "name_liabilities" "Fremdkapital"
option "name_equity" "Eigenkapital"
option "name_income" "Ertrag"
option "name_expenses" "Aufwand"
2025-01-01 open Aktiven:1020-Bank CHF
  iban: "CH9300762011623852957"
2025-01-01 open Aktiven:1029-Kreditkarte CHF
  karte: "1234"
2025-01-01 open Ertrag:3400-Dienstleistungserloese CHF
2025-01-01 open Aufwand:6500-Verwaltungsaufwand CHF
2025-01-01 open Aufwand:6900-Finanzaufwand CHF
  zuschlag: TRUE
  muster: "ZUSCHLAG CHF (IM )?AUSLAND|^Preis für "
2025-03-10 * "Lastschrift an Swisscom (Schweiz) AG"
  Aufwand:6500-Verwaltungsaufwand   80.00 CHF
  Aktiven:1020-Bank
2025-04-10 * "Lastschrift an Swisscom (Schweiz) AG"
  Aufwand:6500-Verwaltungsaufwand   80.00 CHF
  Aktiven:1020-Bank
2026-01-11 * "Swisscom Januar (schon gebucht)"
  Aufwand:6500-Verwaltungsaufwand   80.00 CHF
  Aktiven:1020-Bank
"""


def _laden():
    eintraege, fehler, _ = loader.load_string(JOURNAL)
    assert not fehler, fehler
    return eintraege


def test_camt053():
    a = importe.lies(DATEN / "camt053_beispiel.xml")
    assert a.format == "camt.053" and a.iban == "CH9300762011623852957"
    assert [b.betrag for b in a.bewegungen] == [Decimal("-80.00"), Decimal("300.00"), Decimal("200.00")]
    assert "Swisscom" in a.bewegungen[0].text
    assert a.bewegungen[1].meta["referenz"] == "210000000003139471430009017"
    assert a.schlusssaldo[1] == Decimal("1420.00")


def test_konto_csv_abgleich_und_vorschlag():
    a = importe.lies(DATEN / "konto_beispiel.csv")
    eintraege = _laden()
    konto = importe.finde_konto(eintraege, a)
    assert konto == "Aktiven:1020-Bank"
    ab, _ = importe.abgleichen(eintraege, a, konto)
    assert len(ab.gebucht) == 1  # Swisscom 10.01. ist schon als 11.01. gebucht
    nach_text = {v.bewegung.text: v for v in ab.neu}
    assert nach_text["Preis für die Kontoführung"].gegenkonto == "Aufwand:6900-Finanzaufwand"
    assert nach_text["Gutschrift von Primarschule Seen"].gegenkonto == ""  # kein Vorbild


def test_visa_csv_fremdwaehrung():
    a = importe.lies(DATEN / "visa_beispiel.csv")
    assert a.karte == "1234"
    g = a.bewegungen[0]
    assert g.text == "Google Workspace_firma Dublin IE"
    assert g.meta["original"] == "EUR 17.51" and g.zuschlag == Decimal("0.28")
    assert a.bewegungen[2].betrag == Decimal("12.00")
    eintraege = _laden()
    ab, zk = importe.abgleichen(eintraege, a, importe.finde_konto(eintraege, a))
    text = importe.als_beancount(ab, zk, "visa_beispiel.csv")
    assert "16.48 CHF" in text and "0.28 CHF" in text  # Aufwand ohne Zuschlag, Zuschlag separat
