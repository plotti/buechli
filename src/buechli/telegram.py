"""Telegram-Bot für die Buchhaltung: Belege einwerfen, Stand abfragen, Fragen stellen.

Läuft ohne eigenen Server (holt Nachrichten per Long Polling bei Telegram ab), z.B. auf dem Mac:
    buechli telegram

Einrichten:
  1. In Telegram @BotFather öffnen, /newbot, Namen wählen, Token kopieren.
  2. Token ablegen:  security add-generic-password -s buechli-telegram -a bot -w
     (oder Umgebungsvariable BUECHLI_TELEGRAM_TOKEN)
  3. buechli telegram starten, dem Bot /start schreiben. Er antwortet mit deiner Chat-ID.
  4. Die ID in firma.toml unter [telegram] erlaubt = [...] eintragen und neu starten.
  Für eine Gruppe (z.B. beide Gesellschafter plus Bot): bei @BotFather /setprivacy → Disable,
  sonst sieht der Bot in Gruppen keine Fotos. Die Gruppen-ID (negativ) ebenfalls erlauben.

Was der Bot macht:
  Foto oder PDF      → eingang/belege/, Bildtext wird daneben als .txt abgelegt
  /offen /fehlt /saldo /eingang
  andere Texte       → Claude Code beantwortet sie im Firmenordner, nur lesend (agent = true)
Gebucht wird nicht über Telegram. Die Belege im Eingang verarbeitet der Skill buechli-belege am Rechner.
"""

import json
import os
import re
import subprocess
import time
import urllib.parse
import urllib.request
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from buechli.journal import JournalFehler, belege_von, buchungen, chf, kontonamen, laden_ohne_fehler, salden

ZUSTAND = ".buechli/telegram-offset"
EINGANG = "eingang/belege"
MAX_TEXT = 3900
LESEN = ["Read", "Grep", "Glob", "Bash(buechli pruefen:*)", "Bash(buechli offen:*)",
         "Bash(buechli abfrage:*)", "Bash(buechli kurs:*)", "Bash(ls:*)", "Bash(git log:*)"]
HILFE = ("Schick mir Fotos oder PDFs von Quittungen und Rechnungen, ich lege sie in den Eingang. "
         "Ein Satz dazu (Bildtext) hilft beim Zuordnen, z.B. «Schrauben für die Carts».\n\n"
         "/offen – offene Rechnungen\n/fehlt – Buchungen ohne Beleg\n/saldo – Bank und Karte\n"
         "/eingang – Belege, die noch nicht zugeordnet sind")


def token():
    if os.environ.get("BUECHLI_TELEGRAM_TOKEN"):
        return os.environ["BUECHLI_TELEGRAM_TOKEN"]
    try:
        r = subprocess.run(["security", "find-generic-password", "-s", "buechli-telegram", "-a", "bot", "-w"],
                           capture_output=True, text=True, check=True)
        return r.stdout.strip()
    except (FileNotFoundError, subprocess.CalledProcessError):
        raise JournalFehler("Telegram-Token fehlt. Bei @BotFather einen Bot anlegen und das Token ablegen:\n"
                            "  security add-generic-password -s buechli-telegram -a bot -w")


class Api:
    """Dünne Hülle um die Telegram Bot API (nur Standardbibliothek)."""

    def __init__(self, tok):
        self.basis = f"https://api.telegram.org/bot{tok}/"
        self.dateien = f"https://api.telegram.org/file/bot{tok}/"

    def _rufe(self, methode, http_timeout=70, **werte):
        daten = urllib.parse.urlencode({k: v for k, v in werte.items() if v is not None}).encode()
        with urllib.request.urlopen(self.basis + methode, data=daten, timeout=http_timeout) as r:
            antwort = json.loads(r.read())
        if not antwort.get("ok"):
            raise RuntimeError(antwort.get("description", "Telegram-Fehler"))
        return antwort["result"]

    def updates(self, offset, warten=50):
        return self._rufe("getUpdates", http_timeout=warten + 20, offset=offset, timeout=warten,
                          allowed_updates='["message"]')

    def herunterladen(self, file_id):
        pfad = self._rufe("getFile", file_id=file_id)["file_path"]
        with urllib.request.urlopen(self.dateien + pfad, timeout=60) as r:
            return r.read(), pfad

    def senden(self, chat_id, text):
        for i in range(0, max(len(text), 1), MAX_TEXT):
            self._rufe("sendMessage", chat_id=chat_id, text=text[i:i + MAX_TEXT])


# --- Antworten -------------------------------------------------------------------

def _konto_kurz(namen, k):
    nr = k.split(":")[-1].split("-")[0]
    return f"{nr} {namen.get(k, k)}"


def antwort_offen(ordner):
    from buechli.firma import lade_firma
    from buechli.rechnungen import offene_posten
    eintraege, _ = laden_ohne_fehler(ordner)
    posten = offene_posten(ordner, eintraege, lade_firma(ordner))
    if not posten:
        return "Keine offenen Rechnungen."
    heute = date.today()
    zeilen = [f"{op.nummer} {op.name}: CHF {chf(op.offen)}, "
              + (f"{(heute - op.faellig).days} Tage überfällig" if heute > op.faellig else f"fällig {op.faellig:%d.%m.}")
              for op in posten]
    return "\n".join(zeilen + [f"Total CHF {chf(sum(op.offen for op in posten))}"])


def antwort_fehlt(ordner, anzahl=10):
    eintraege, _ = laden_ohne_fehler(ordner)
    jahr = max((t.date.year for t in buchungen(eintraege)), default=date.today().year)
    ohne = [t for t in buchungen(eintraege, jahr) if not belege_von(t) and not t.meta.get("beleg-nr")
            and "Saldovortrag" not in (t.narration or "")]
    if not ohne:
        return f"{jahr}: alle Buchungen haben einen Beleg."
    gross = sorted(ohne, key=lambda t: -max(abs(p.units.number) for p in t.postings))[:anzahl]
    zeilen = [f"{t.date:%d.%m.} CHF {chf(max(abs(p.units.number) for p in t.postings))}  {t.narration[:45]}"
              for t in gross]
    return f"{jahr}: {len(ohne)} Buchungen ohne Beleg, die grössten:\n" + "\n".join(zeilen)


def antwort_saldo(ordner):
    from beancount.core import data
    eintraege, _ = laden_ohne_fehler(ordner)
    namen = kontonamen(eintraege)
    s = salden(eintraege, date.today())
    konten = [e.account for e in eintraege if isinstance(e, data.Open) and ("iban" in e.meta or "karte" in e.meta)]
    if not konten:
        return "Keine Bank- oder Kartenkonten markiert (iban:/karte: in journal/konten.beancount)."
    letzte = max((t.date for t in buchungen(eintraege)), default=date.today())
    return "\n".join([f"{_konto_kurz(namen, k)}: CHF {chf(s.get(k, Decimal(0)))}" for k in konten]
                     + [f"Stand Journal, letzte Buchung {letzte:%d.%m.%Y}"])


def antwort_eingang(ordner):
    dateien = sorted(p for p in (Path(ordner) / EINGANG).glob("*") if p.suffix != ".txt" and not p.name.startswith("."))
    if not dateien:
        return "Der Eingang ist leer."
    return f"{len(dateien)} Belege warten auf Zuordnung:\n" + "\n".join(p.name for p in dateien[-15:])


def frage_claude(ordner, wer, frage, ausfuehren=subprocess.run):
    system = (f"Du beantwortest per Telegram eine Frage von {wer} zur Buchhaltung in diesem Ordner. "
              "Nur lesen, nichts ändern, nichts buchen. Antworte kurz auf Deutsch, ohne Markdown-Tabellen, "
              "Beträge als CHF 1'234.50. Wenn etwas gebucht oder geändert werden soll, sag, dass das am Rechner "
              "mit den buechli-Skills passiert.")
    try:
        r = ausfuehren(["claude", "-p", frage, "--append-system-prompt", system, "--allowedTools", *LESEN,
                        "--output-format", "text"], cwd=ordner, capture_output=True, text=True, timeout=240)
    except FileNotFoundError:
        return "Claude Code ist auf diesem Rechner nicht installiert."
    except subprocess.TimeoutExpired:
        return "Das hat zu lange gedauert. Frag mich am Rechner."
    return (r.stdout or "").strip() or "Darauf habe ich keine Antwort gefunden."


# --- Nachrichten verarbeiten -------------------------------------------------------

def _dateiname(nachricht, original):
    zeit = datetime.fromtimestamp(nachricht["date"])
    von = re.sub(r"[^A-Za-z0-9]", "", nachricht.get("from", {}).get("first_name", "")) or "unbekannt"
    sauber = re.sub(r"[^A-Za-z0-9._-]+", "-", original).strip("-") or "beleg"
    return f"{zeit:%Y-%m-%d_%H%M%S}_{von}_{sauber}"


def verarbeite(ordner, api, nachricht, telegram_cfg, ausfuehren=subprocess.run):
    """Eine Nachricht bearbeiten und antworten. Gibt den Pfad eines abgelegten Belegs zurück (oder None)."""
    chat = nachricht["chat"]["id"]
    erlaubt = set(telegram_cfg.get("erlaubt", []))
    text = (nachricht.get("text") or "").strip()
    if chat not in erlaubt:
        wer = nachricht.get("from", {}).get("first_name", "?")
        print(f"{datetime.now():%H:%M} Nicht freigeschalteter Chat {chat} ({wer}): {text[:30]!r}", flush=True)
        if text.startswith("/start") or text.startswith("/id"):
            api.senden(chat, f"Dieser Chat ist noch nicht freigeschaltet. Chat-ID: {chat}\n"
                             f"In firma.toml unter [telegram] erlaubt = [{chat}] eintragen.")
        return None

    datei = None
    if nachricht.get("photo"):
        datei = (nachricht["photo"][-1]["file_id"], f"foto-{nachricht['message_id']}.jpg")
    elif nachricht.get("document"):
        d = nachricht["document"]
        datei = (d["file_id"], d.get("file_name") or f"datei-{nachricht['message_id']}")
    if datei:
        inhalt, pfad = api.herunterladen(datei[0])
        name = _dateiname(nachricht, datei[1])
        if "." not in Path(name).name and "." in pfad:
            name += Path(pfad).suffix
        ziel = Path(ordner) / EINGANG / name
        ziel.parent.mkdir(parents=True, exist_ok=True)
        ziel.write_bytes(inhalt)
        notiz = nachricht.get("caption", "")
        von = nachricht.get("from", {}).get("first_name", "")
        ziel.with_name(ziel.name + ".txt").write_text(
            f"von: {von}\nam: {datetime.fromtimestamp(nachricht['date']):%d.%m.%Y %H:%M}\nnotiz: {notiz}\n")
        api.senden(chat, f"Beleg abgelegt ({len(inhalt) // 1024} KB)." + ("" if notiz else
                         " Tipp: ein Satz dazu, wofür es war, hilft beim Zuordnen."))
        return ziel

    befehl = text.split()[0].split("@")[0].lower() if text.startswith("/") else ""
    try:
        if befehl in ("/start", "/hilfe", "/help"):
            antwort = HILFE
        elif befehl == "/id":
            antwort = f"Chat-ID: {chat}"
        elif befehl == "/offen":
            antwort = antwort_offen(ordner)
        elif befehl == "/fehlt":
            antwort = antwort_fehlt(ordner)
        elif befehl == "/saldo":
            antwort = antwort_saldo(ordner)
        elif befehl == "/eingang":
            antwort = antwort_eingang(ordner)
        elif text and telegram_cfg.get("agent", False):
            api.senden(chat, "Moment, ich schaue nach …")
            antwort = frage_claude(ordner, nachricht.get("from", {}).get("first_name", "jemand"), text, ausfuehren)
        elif text:
            antwort = HILFE
        else:
            return None
    except JournalFehler as e:
        antwort = f"Das Journal hat gerade einen Fehler: {e}"
    api.senden(chat, antwort)
    return None


def laufen(ordner, api=None, telegram_cfg=None, einmal=False):
    ordner = Path(ordner)
    if telegram_cfg is None:
        from buechli.firma import lade_firma
        telegram_cfg = lade_firma(ordner).get("telegram", {})
    api = api or Api(token())
    zustand = ordner / ZUSTAND
    zustand.parent.mkdir(exist_ok=True)
    offset = int(zustand.read_text()) if zustand.exists() else None
    print(f"Telegram-Bot läuft für {ordner.name}. Erlaubte Chats: {telegram_cfg.get('erlaubt', []) or 'noch keine'}."
          f" Abbrechen mit Ctrl+C.", flush=True)
    while True:
        try:
            for u in api.updates(offset):
                offset = u["update_id"] + 1
                zustand.write_text(str(offset))
                n = u.get("message") or u.get("channel_post")
                if n:
                    ziel = verarbeite(ordner, api, n, telegram_cfg)
                    if ziel:
                        print(f"{datetime.now():%H:%M} Beleg: {ziel.relative_to(ordner)}", flush=True)
        except (OSError, RuntimeError) as e:
            print(f"{datetime.now():%H:%M} Verbindungsproblem: {e}. Neuer Versuch in 15 s.", flush=True)
            time.sleep(15)
        if einmal:
            return
