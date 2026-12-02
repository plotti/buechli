from pathlib import Path

from reportlab.pdfgen import canvas

from buechli import zuordnen
from buechli.journal import laden_ohne_fehler


def _pdf(pfad, zeilen):
    c = canvas.Canvas(str(pfad))
    for i, z in enumerate(zeilen):
        c.drawString(50, 800 - 16 * i, z)
    c.save()


def _buchung(ordner, datum, text, betrag):
    with open(ordner / "journal/2026.beancount", "a") as j:
        j.write(f'\n{datum} * "{text}"\n  Aufwand:4000-Materialaufwand  {betrag} CHF\n  Aktiven:1029-Kreditkarte\n')


def test_eindeutig_doppelt_und_unklar(firma):
    _buchung(firma, "2026-03-07", "digitec Galaxus (Online) Zurich", "39.30")
    _buchung(firma, "2026-04-02", "OBI Winterthur", "12.50")
    eingang = firma / zuordnen.EINGANG
    eingang.mkdir(parents=True)
    _pdf(eingang / "2026-03-08_101500_Markus_digitec.pdf",
         ["Digitec Galaxus AG", "Rechnungsdatum 05.03.2026", "USB-RS232-Adapter", "Total CHF 39.30"])
    (eingang / "2026-03-08_101500_Markus_digitec.pdf.txt").write_text("von: Markus\nnotiz: Adapter für die Carts\n")
    _pdf(eingang / "unbekannt.pdf", ["Quittung", "Datum 01.01.2026", "Total CHF 99.90"])
    # Doppelt: dieselbe Datei liegt schon unter belege/
    (firma / "belege/2026").mkdir(parents=True)
    (firma / "belege/2026/alt.pdf").write_bytes((eingang / "unbekannt.pdf").read_bytes())

    eintraege, _ = laden_ohne_fehler(firma)
    erg = {e.datei.name: e for e in zuordnen.zuordnen(firma, eintraege)}
    e = erg["2026-03-08_101500_Markus_digitec.pdf"]
    assert e.status == "zugeordnet" and e.buchung.narration.startswith("digitec")
    assert (firma / "belege/2026/2026-03-07_digitec.pdf").exists()
    assert erg["unbekannt.pdf"].status == "doppelt" and not (eingang / "unbekannt.pdf").exists()
    journal = (firma / "journal/2026.beancount").read_text()
    assert 'beleg: "belege/2026/2026-03-07_digitec.pdf"' in journal
    assert 'beleg-notiz: "Adapter für die Carts"' in journal
    laden_ohne_fehler(firma)  # Journal bleibt gültig
    assert list(eingang.iterdir()) == []


def test_abo_mit_gleichem_betrag_nimmt_rechnungsdatum(firma):
    for monat in ("09-15", "10-13", "11-17"):
        _buchung(firma, f"2026-{monat}", "LOVABLE LOVABLE.DEV US USD 25.00", "20.60")
    eingang = firma / zuordnen.EINGANG
    eingang.mkdir(parents=True)
    _pdf(eingang / "lovable.pdf", ["Invoice", "Date of issue October 12, 2026", "Lovable Labs",
                                   "Oct 12 - Nov 12, 2026", "$25.00 USD"])
    eintraege, _ = laden_ohne_fehler(firma)
    [e] = zuordnen.zuordnen(firma, eintraege)
    assert e.status == "zugeordnet" and str(e.buchung.date) == "2026-10-13"


def test_ohne_haendler_keine_zuordnung(firma):
    _buchung(firma, "2026-05-02", "Kauf Coop Pronto", "20.00")
    eingang = firma / zuordnen.EINGANG
    eingang.mkdir(parents=True)
    _pdf(eingang / "x.pdf", ["Migros", "Datum 01.05.2026", "Total CHF 20.00"])
    eintraege, _ = laden_ohne_fehler(firma)
    [e] = zuordnen.zuordnen(firma, eintraege)
    assert e.status == "unklar" and (eingang / "x.pdf").exists()
