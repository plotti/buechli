from datetime import date
from decimal import Decimal

import pytest
from stdnum import iso11649

from buechli import firma as firma_mod
from buechli import importe, kurse, paket, rechnungen
from buechli.journal import JournalFehler, laden, laden_ohne_fehler

RECHNUNG = '''
kunde = "schule-seen"
datum = 2026-03-10
titel = "Driftcart-Nachmittag"
[[position]]
text = "Miete 6 Driftcarts, halber Tag"
menge = 1
preis = 450
[[position]]
text = "Betreuung"
menge = 2.5
preis = 60
'''


def _laden(ordner):
    eintraege, fehler, _ = laden(ordner)
    assert not fehler, fehler
    return eintraege


def _erstelle(ordner, text, name="entwurf.toml"):
    p = ordner / "eingang" / name
    p.parent.mkdir(exist_ok=True)
    p.write_text(text)
    return rechnungen.erstelle_aus_datei(ordner, _laden(ordner), firma_mod.lade_firma(ordner), p)


def test_rf_referenz_ist_gueltig():
    for nr in ("R-2026-001", "R-2026-123", "2026/7"):
        assert iso11649.is_valid(rechnungen.rf_referenz(nr))


def test_rechnung_erstellen_und_buchen(firma):
    [e] = _erstelle(firma, RECHNUNG)
    assert e.nummer == "R-2026-001" and e.total == Decimal("600.00")
    assert (firma / "rechnungen/2026/R-2026-001.pdf").stat().st_size > 10_000
    assert (firma / "rechnungen/2026/R-2026-001.toml").exists()
    assert not (firma / "eingang/entwurf.toml").exists()
    [op] = rechnungen.offene_posten(firma, _laden(firma), firma_mod.lade_firma(firma))
    assert op.offen == Decimal("600.00") and op.faellig == date(2026, 4, 9)
    # zweite Rechnung bekommt die nächste Nummer, gleiche Nummer zweimal geht nicht
    [e2] = _erstelle(firma, RECHNUNG)
    assert e2.nummer == "R-2026-002"
    with pytest.raises(JournalFehler):
        _erstelle(firma, 'nummer = "R-2026-001"\n' + RECHNUNG)


def test_zahlung_wird_zugeordnet(firma):
    [e] = _erstelle(firma, RECHNUNG)
    eintraege = _laden(firma)
    f = firma_mod.lade_firma(firma)
    offene = rechnungen.offene_posten(firma, eintraege, f)
    (firma / "journal/konten.beancount").write_text(
        (firma / "journal/konten.beancount").read_text().replace(
            "open Aktiven:1020-Bank                               CHF",
            'open Aktiven:1020-Bank                               CHF\n  iban: "CH3609000000155584879"'))
    eintraege = _laden(firma)
    a = importe.Auszug("test", iban="CH3609000000155584879", bewegungen=[
        importe.Bewegung(date(2026, 4, 2), Decimal("600.00"), "Gutschrift von Primarschule Seen",
                         {"referenz": rechnungen.rf_referenz(e.nummer)}),
        importe.Bewegung(date(2026, 4, 3), Decimal("80.00"), "Gutschrift von Unbekannt")])
    ab, zk = importe.abgleichen(eintraege, a, "Aktiven:1020-Bank", offene, f["konten"])
    zahlung = next(v for v in ab.neu if v.rechnung)
    assert zahlung.sicher and zahlung.rechnung == "R-2026-001"
    # Vorschlag verbuchen -> Rechnung ist bezahlt
    text = importe.als_beancount(ab, zk, "test")
    block = next(b for b in text.split("\n\n") if "rechnung:" in b)
    with open(firma / "journal/2026.beancount", "a") as j:
        j.write("\n" + block.replace(" ! ", " * ") + "\n")
    assert rechnungen.offene_posten(firma, _laden(firma), f) == []


def test_mahnung_mit_gebuehr(firma):
    [e] = _erstelle(firma, RECHNUNG)
    f = firma_mod.lade_firma(firma)
    with pytest.raises(JournalFehler):  # noch nicht fällig
        rechnungen.mahne(firma, _laden(firma), f, e.nummer, heute=date(2026, 4, 1))
    stufe, pfad, total, _ = rechnungen.mahne(firma, _laden(firma), f, e.nummer, heute=date(2026, 4, 20))
    assert stufe == 1 and total == Decimal("600.00") and pfad.exists()  # Erinnerung ohne Gebühr
    with pytest.raises(JournalFehler):  # zu früh für die zweite
        rechnungen.mahne(firma, _laden(firma), f, e.nummer, heute=date(2026, 4, 25))
    stufe, _, total, _ = rechnungen.mahne(firma, _laden(firma), f, e.nummer, heute=date(2026, 5, 10))
    assert stufe == 2 and total == Decimal("620.00")
    [op] = rechnungen.offene_posten(firma, _laden(firma), f)
    assert op.offen == Decimal("620.00") and op.mahnstufe == 2


def test_serienrechnung_nach_segment(firma):
    with open(firma / "kunden.toml", "a") as k:
        k.write('\n[tv-veltheim]\nname = "TV Veltheim"\nstrasse = "Feldstrasse"\nhausnummer = "2"\nplz = "8400"\n'
                'ort = "Winterthur"\nsegment = "verein"\n')
    ergebnisse = _erstelle(firma, 'segment = "verein"\ndatum = 2026-02-01\ntitel = "Jahresbeitrag {name}"\n'
                                  '[[position]]\ntext = "Beitrag 2026"\npreis = 50\n')
    assert sorted(e.kunde for e in ergebnisse) == ["tv-toess", "tv-veltheim"]
    assert len({e.nummer for e in ergebnisse}) == 2


def test_wiederkehrend(firma):
    (firma / "rechnungen/wiederkehrend/miete.toml").write_text(
        'kunde = "tv-toess"\ntitel = "Garagenmiete {periode}"\nintervall = "quartalsweise"\nstart = 2026-01-01\n'
        '[[position]]\ntext = "Garage {periode}"\npreis = 300\n')
    f = firma_mod.lade_firma(firma)
    faellig = rechnungen.faellige_wiederkehrende(firma, _laden(firma), date(2026, 8, 15))
    assert [x[4] for x in faellig] == ["2026-Q1", "2026-Q2", "2026-Q3"]
    erstellt = rechnungen.erstelle_wiederkehrende(firma, _laden(firma), f, date(2026, 8, 15))
    assert len(erstellt) == 3
    assert rechnungen.faellige_wiederkehrende(firma, _laden(firma), date(2026, 8, 15)) == []
    assert "3. Quartal 2026" in (firma / "journal/2026.beancount").read_text()


BAZG = b'''<?xml version="1.0"?><monatsmittelkurs xmlns="https://www.backend-rates.bazg.admin.ch/avgratesmonth">
<monat>2026-02</monat>
<devise code="eur"><waehrung>1 EUR</waehrung><kurs>0.9400</kurs></devise>
<devise code="jpy"><waehrung>100 JPY</waehrung><kurs>0.5600</kurs></devise>
</monatsmittelkurs>'''
LEER = b'<?xml version="1.0"?><monatsmittelkurs xmlns="https://www.backend-rates.bazg.admin.ch/avgratesmonth"></monatsmittelkurs>'


def test_kurse(firma):
    abrufe = []

    def abruf(url):
        abrufe.append(url)
        return BAZG if "m=2" in url else LEER
    k, quelle, hinweis = kurse.kurs(firma, "EUR", date(2026, 2, 14), abruf, heute=date(2026, 6, 1))
    assert k == Decimal("0.94") and "02.2026" in quelle and not hinweis
    assert kurse.kurs(firma, "JPY", date(2026, 2, 14), abruf, heute=date(2026, 6, 1))[0] == Decimal("0.0056")
    # zweiter Aufruf kommt aus journal/kurse.beancount, ohne Abruf
    n = len(abrufe)
    assert kurse.kurs(firma, "EUR", date(2026, 2, 3), abruf, heute=date(2026, 6, 1))[0] == Decimal("0.94")
    assert len(abrufe) == n
    # laufender Monat: letzter publizierter Monat, mit Hinweis
    k, _, hinweis = kurse.kurs(firma, "EUR", date(2026, 3, 5), abruf, heute=date(2026, 3, 20))
    assert k == Decimal("0.94") and "noch nicht publiziert" in hinweis
    laden_ohne_fehler(firma)  # price-Einträge sind gültiges Beancount


def test_eur_rechnung_mit_kursdifferenz(firma, monkeypatch):
    # März ist beim BAZG (noch) leer -> es gilt der Februar aus journal/kurse.beancount, kein Netzzugriff
    monkeypatch.setattr(kurse, "lade_monat", lambda jahr, monat, abruf=None: {})
    (firma / "journal/kurse.beancount").write_text("2026-02-01 price EUR 0.94 CHF\n")
    [e] = _erstelle(firma, 'kunde = "cafe-berlin"\ndatum = 2026-03-02\nwaehrung = "EUR"\n'
                           '[[position]]\ntext = "Event"\npreis = 1000\n', name="eur.toml")
    assert e.waehrung == "EUR" and e.total == Decimal("1000.00") and e.total_chf == Decimal("940.00")
    f = firma_mod.lade_firma(firma)
    [op] = rechnungen.offene_posten(firma, _laden(firma), f)
    assert op.waehrung == "EUR" and op.original == Decimal("1000.00")
    b = importe.Bewegung(date(2026, 4, 1), op.offen + Decimal("12.30"), f"Zahlung {e.nummer}")
    v = importe._zahlung(b, op, True, "test", f["konten"])
    assert v.zeilen == [(f["konten"]["forderungen"], -op.offen), (f["konten"]["kursgewinn"], Decimal("-12.30"))]


def test_paket(firma):
    _erstelle(firma, RECHNUNG)
    ziel, jr, offene, ohne_beleg, dateien = paket.erstelle_paket(firma, 2026)
    namen = {p.name for p in ziel.iterdir()}
    assert {"jahresrechnung-2026.pdf", "journal-2026.pdf", "buchhaltung-2026.xlsx", "belege-2026.zip",
            "LIESMICH.txt"} <= namen
    assert offene == 1 and jr.differenz == 0 and jr.gewinn == Decimal("600.00")
    from openpyxl import load_workbook
    wb = load_workbook(ziel / "buchhaltung-2026.xlsx")
    assert wb.sheetnames == ["Bilanz", "Erfolgsrechnung", "Journal", "Kontoblätter", "Offene Posten", "Ohne Beleg"]


def test_jahreswechsel_ohne_saldovortrag(firma):
    """Beancount führt Salden weiter: 2027 balanciert ohne Saldovortrag, das Ergebnis 2026 steht als Vorjahre."""
    from buechli.journal import jahresrechnung
    _erstelle(firma, RECHNUNG)
    (firma / "journal/2027.beancount").write_text((firma / "journal/2026.beancount").read_text().split(";")[0] + \
        "\n".join(l for l in (firma / "journal/2026.beancount").read_text().splitlines() if l.startswith("option")) + \
        '\n2027-02-01 * "Test" "Bankspesen"\n  Aufwand:6900-Finanzaufwand  5.00 CHF\n  Aktiven:1020-Bank\n')
    main = firma / "main.beancount"
    main.write_text(main.read_text() + 'include "journal/2027.beancount"\n')
    eintraege, optionen = laden_ohne_fehler(firma)
    jr = jahresrechnung(eintraege, optionen, 2027)
    assert jr.differenz == 0 and jr.gewinn == Decimal("-5.00")
    assert ("", "Ergebnis Vorjahre (Gewinnverwendung nicht gebucht)", Decimal("600.00")) in jr.passiven
