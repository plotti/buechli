from datetime import datetime

from buechli import telegram

ERLAUBT = {"erlaubt": [42], "agent": True}


class FakeApi:
    def __init__(self):
        self.gesendet = []

    def senden(self, chat, text):
        self.gesendet.append((chat, text))

    def herunterladen(self, file_id):
        return b"%PDF-1.4 beleg " + file_id.encode(), f"documents/{file_id}.pdf"


def _n(chat=42, **kw):
    return {"message_id": 7, "date": int(datetime(2026, 12, 2, 14, 5).timestamp()),
            "chat": {"id": chat}, "from": {"first_name": "Markus"}, **kw}


def test_fremder_chat_wird_ignoriert(firma):
    api = FakeApi()
    assert telegram.verarbeite(firma, api, _n(chat=99, text="/start"), ERLAUBT) is None
    assert "99" in api.gesendet[0][1] and "nicht freigeschaltet" in api.gesendet[0][1]
    api.gesendet.clear()
    telegram.verarbeite(firma, api, _n(chat=99, photo=[{"file_id": "x"}]), ERLAUBT)
    assert api.gesendet == [] and not (firma / telegram.EINGANG).exists()


def test_beleg_wird_abgelegt(firma):
    api = FakeApi()
    ziel = telegram.verarbeite(firma, api, _n(document={"file_id": "abc", "file_name": "OBI Quittung.pdf"},
                                             caption="Schrauben für die Carts"), ERLAUBT)
    assert ziel.name == "2026-12-02_140500_Markus_OBI-Quittung.pdf"
    assert ziel.read_bytes().startswith(b"%PDF")
    assert "Schrauben" in ziel.with_name(ziel.name + ".txt").read_text()
    assert "abgelegt" in api.gesendet[-1][1]
    foto = telegram.verarbeite(firma, api, _n(photo=[{"file_id": "klein"}, {"file_id": "gross"}]), ERLAUBT)
    assert foto.name.endswith("foto-7.jpg")
    telegram.verarbeite(firma, api, _n(text="/eingang"), ERLAUBT)
    assert "2 Belege" in api.gesendet[-1][1]


def test_befehle(firma):
    api = FakeApi()
    telegram.verarbeite(firma, api, _n(text="/fehlt"), ERLAUBT)
    assert "ohne Beleg" in api.gesendet[-1][1]
    telegram.verarbeite(firma, api, _n(text="/offen@buechli_bot"), ERLAUBT)
    assert api.gesendet[-1][1] == "Keine offenen Rechnungen."
    telegram.verarbeite(firma, api, _n(text="/saldo"), ERLAUBT)
    assert "iban" in api.gesendet[-1][1]


def test_frage_geht_lesend_an_claude(firma):
    api = FakeApi()
    aufrufe = []

    class R:
        stdout = "Die Firma hat CHF 20'000.00 auf der Bank."

    def ausfuehren(cmd, **kw):
        aufrufe.append((cmd, kw))
        return R()
    telegram.verarbeite(firma, api, _n(text="Wie viel ist auf der Bank?"), ERLAUBT, ausfuehren)
    cmd, kw = aufrufe[0]
    assert cmd[:3] == ["claude", "-p", "Wie viel ist auf der Bank?"] and kw["cwd"] == firma
    erlaubt = cmd[cmd.index("--allowedTools") + 1: cmd.index("--output-format")]
    assert "Edit" not in erlaubt and "Write" not in erlaubt and not any(t == "Bash" for t in erlaubt)
    assert api.gesendet[-1][1].startswith("Die Firma hat")
