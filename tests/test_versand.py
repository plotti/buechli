import email
from decimal import Decimal

import pytest

from buechli import firma as firma_mod
from buechli import rechnungen, versand
from buechli.journal import JournalFehler, laden_ohne_fehler

RECHNUNG = 'kunde = "schule-seen"\ndatum = 2026-03-10\ntitel = "Driftcart-Nachmittag"\n' \
           '[[position]]\ntext = "Miete"\npreis = 450\n'


@pytest.fixture
def mit_rechnung(firma):
    (firma / "kunden.toml").write_text((firma / "kunden.toml").read_text().replace(
        'segment = "schule"', 'segment = "schule"\nemail = "sekretariat@schule-seen.example"'))
    f = firma / "firma.toml"
    f.write_text(f.read_text().replace('email = ""', 'email = "buchhaltung@test.example"', 1))
    (firma / "eingang").mkdir(exist_ok=True)
    (firma / "eingang/r.toml").write_text(RECHNUNG)
    eintraege, _ = laden_ohne_fehler(firma)
    [e] = rechnungen.erstelle_aus_datei(firma, eintraege, firma_mod.lade_firma(firma), firma / "eingang/r.toml")
    return firma, e.nummer


def _mail(ordner, nummer, **kw):
    eintraege, _ = laden_ohne_fehler(ordner)
    return versand.baue_mail(ordner, eintraege, firma_mod.lade_firma(ordner), nummer, **kw)


def test_mail_und_eml(mit_rechnung):
    ordner, nr = mit_rechnung
    m = _mail(ordner, nr)
    assert m.an == "sekretariat@schule-seen.example" and m.kopie == "buchhaltung@test.example"
    assert nr in m.betreff and "CHF 450.00" in m.text and "09.04.2026" in m.text
    assert m.anhang.stat().st_size < 60_000  # klein genug für E-Mail und Connector
    eml = versand.schreibe_eml(ordner, m, firma_mod.lade_firma(ordner))
    msg = email.message_from_bytes(eml.read_bytes())
    assert msg["X-Unsent"] == "1"
    assert [p.get_filename() for p in msg.walk() if p.get_filename()] == [f"{nr}.pdf"]


def test_ohne_adresse(firma):
    (firma / "eingang").mkdir(exist_ok=True)
    (firma / "eingang/r.toml").write_text(RECHNUNG)
    eintraege, _ = laden_ohne_fehler(firma)
    [e] = rechnungen.erstelle_aus_datei(firma, eintraege, firma_mod.lade_firma(firma), firma / "eingang/r.toml")
    with pytest.raises(JournalFehler, match="E-Mail-Adresse"):
        _mail(firma, e.nummer)


def test_gmail_json_und_protokoll(mit_rechnung):
    ordner, nr = mit_rechnung
    m = _mail(ordner, nr)
    j = versand.gmail_json(m)
    assert j["to"] == [m.an] and j["attachments"][0]["mimeType"] == "application/pdf"
    versand.protokolliere(ordner, m, "gmail", "abc")
    assert versand.versendet(ordner)[(nr, "rechnung")]["kanal"] == "gmail"


def test_smtp_mit_ersatzserver(mit_rechnung, monkeypatch):
    ordner, nr = mit_rechnung
    f = ordner / "firma.toml"
    f.write_text(f.read_text().replace("[versand]\n", '[versand]\nsmtp_host = "smtp.test.example"\n', 1))
    monkeypatch.setenv("BUECHLI_SMTP_PASSWORT", "geheim")
    gesendet = []

    class Ersatz:
        def __init__(self, host, port, timeout):
            assert (host, port) == ("smtp.test.example", 587)
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def starttls(self): pass
        def login(self, u, p): assert p == "geheim"
        def send_message(self, e): gesendet.append(e)

    m = _mail(ordner, nr)
    versand.sende_smtp(m, firma_mod.lade_firma(ordner), smtp=Ersatz)
    assert gesendet[0]["To"] == "sekretariat@schule-seen.example"


def test_mahnung_mail(mit_rechnung):
    from datetime import date
    ordner, nr = mit_rechnung
    eintraege, _ = laden_ohne_fehler(ordner)
    rechnungen.mahne(ordner, eintraege, firma_mod.lade_firma(ordner), nr, heute=date(2026, 4, 20))
    m = _mail(ordner, nr, mahnung=True)
    assert m.art == "mahnung-1" and "Zahlungserinnerung" in m.betreff and m.anhang.name.startswith(f"{nr}-mahnung-1")
