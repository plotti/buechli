from datetime import datetime
from pathlib import Path

from reportlab.pdfgen import canvas

from buechli import mail
from buechli.journal import laden_ohne_fehler


def _pdf(zeilen):
    p = Path("/tmp") / f"buechli-test-{abs(hash(tuple(zeilen)))}.pdf"
    c = canvas.Canvas(str(p))
    for i, z in enumerate(zeilen):
        c.drawString(50, 800 - 16 * i, z)
    c.save()
    return p.read_bytes()


class FakePostfach:
    """Postfach mit festen Mails: {Suchwort: [(dateiname, bytes, absender)]}."""
    konto = "firma"

    def __init__(self, mails):
        self.mails, self.anfragen = mails, []

    def suche(self, query, maximal=10):
        self.anfragen.append(query)
        return [w for w in self.mails if w in query]

    def pdfs(self, msg_id):
        ts = int(datetime(2026, 3, 5).timestamp())
        return [(n, d, v, ts) for n, d, v in self.mails[msg_id]]


def _buchung(ordner, datum, text, betrag):
    with open(ordner / "journal/2026.beancount", "a") as j:
        j.write(f'\n{datum} * "{text}"\n  Aufwand:4000-Materialaufwand  {betrag} CHF\n  Aktiven:1029-Kreditkarte\n')


def test_suchbegriff():
    class T:
        payee = None
        narration = "CURSOR, AI POWERED IDE CURSOR.COM US"
    assert mail.suchbegriff(T) == "cursor"
    T.narration = "Lastschrift an Allianz Suisse Versicherungs-Gesell"
    assert mail.suchbegriff(T) == "allianz"


def test_suchen_uebernimmt_nur_eindeutiges(firma):
    _buchung(firma, "2026-03-07", "digitec Galaxus (Online) Zurich", "39.30")
    _buchung(firma, "2026-03-20", "OBI Winterthur", "12.50")
    passend = _pdf(["Digitec Galaxus AG", "Rechnungsdatum 05.03.2026", "Total CHF 39.30"])
    falsch = _pdf(["Digitec Galaxus AG", "Rechnungsdatum 01.03.2026", "Total CHF 999.00"])
    fach = FakePostfach({"digitec": [("rechnung.pdf", passend, "Digitec <info@digitec.ch>"),
                                     ("andere.pdf", falsch, "Digitec <info@digitec.ch>")],
                         "obi": []})
    eintraege, _ = laden_ohne_fehler(firma)
    ergebnisse, geprueft = mail.suchen(firma, eintraege, faecher=[fach])
    assert geprueft == 2
    zugeordnet = [e for e in ergebnisse if e.status == "zugeordnet"]
    assert len(zugeordnet) == 1 and zugeordnet[0].buchung.narration.startswith("digitec")
    belege = list((firma / "belege/2026").glob("*.pdf"))
    assert len(belege) == 1 and belege[0].read_bytes() == passend
    eingang = firma / "eingang/belege"
    assert not eingang.exists() or list(eingang.iterdir()) == []  # die falsche Datei wurde verworfen
    laden_ohne_fehler(firma)
    # zweiter Lauf: nichts Neues, keine Doppelten
    eintraege, _ = laden_ohne_fehler(firma)
    ergebnisse, _ = mail.suchen(firma, eintraege, faecher=[fach])
    assert [e for e in ergebnisse if e.status == "zugeordnet"] == []
    assert len(list((firma / "belege/2026").glob("*.pdf"))) == 1


def test_label_holt_alles_in_den_eingang(firma):
    doc = _pdf(["Irgendwas", "CHF 12.00"])
    fach = FakePostfach({"label:Belege": [("quittung.pdf", doc, "Thomas <t@example.ch>")]})
    neu = mail.label_holen(firma, "Belege", faecher=[fach])
    assert len(neu) == 1 and neu[0].exists() and neu[0].with_name(neu[0].name + ".txt").exists()
    assert mail.label_holen(firma, "Belege", faecher=[fach]) == []  # schon da
