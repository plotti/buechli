"""Belege aus Gmail holen.

    buechli mail anmelden --client client_secret.json [--konto firma] [--github OWNER/REPO]
        Einmalige Google-Anmeldung im Browser (nur Leserecht auf Gmail). Der Zugang landet im
        macOS-Schlüsselbund und mit --github als Secret BUECHLI_GMAIL_<KONTO> im Repo (für die Action).
    buechli mail suchen [--jahr J] [--max N] [--melden]
        Sucht zu jeder Buchung ohne Beleg im Postfach (Händler, ±Tage um das Buchungsdatum, PDF-Anhang).
        Die PDFs werden in einen Zwischenordner geladen; übernommen wird nur, was `buechli zuordnen`
        eindeutig einer Buchung zuordnet. Der Rest wird verworfen.
    buechli mail label [--label Belege] [--melden]
        Holt alle PDF-Anhänge aus Mails mit diesem Label (z.B. weitergeleitete Rechnungen) in den Eingang
        und ordnet sie zu. Was nicht passt, bleibt im Eingang.

Zugang: Umgebungsvariablen BUECHLI_GMAIL_<KONTO> (JSON mit client_id, client_secret, refresh_token)
oder Schlüsselbund-Einträge «buechli-gmail» (Konto = Name). Mehrere Postfächer gehen gleichzeitig.
"""

import base64
import http.server
import json
import os
import re
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from datetime import timedelta
from pathlib import Path

from buechli.importe import merkmale
from buechli.journal import JournalFehler, sha256

SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
API = "https://gmail.googleapis.com/gmail/v1/users/me"
KEYCHAIN = "buechli-gmail"
PORT = 3457
VORHER, NACHHER = 25, 7  # Rechnungen kommen meist vor der Belastung, selten danach


# --- Zugang -----------------------------------------------------------------

def _keychain(konto, wert=None):
    if wert is not None:
        subprocess.run(["security", "add-generic-password", "-U", "-s", KEYCHAIN, "-a", konto, "-w", wert],
                       check=True, capture_output=True)
        return wert
    r = subprocess.run(["security", "find-generic-password", "-s", KEYCHAIN, "-a", konto, "-w"],
                       capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def zugaenge():
    """{konto: {client_id, client_secret, refresh_token}} aus Umgebung, sonst Schlüsselbund."""
    aus = {}
    for k, v in os.environ.items():
        if k.startswith("BUECHLI_GMAIL_") and v.strip():
            aus[k[len("BUECHLI_GMAIL_"):].lower()] = json.loads(v)
    if aus:
        return aus
    konten = _keychain("_konten")
    for konto in (konten or "").split(","):
        if konto and (z := _keychain(konto)):
            aus[konto] = json.loads(z)
    return aus


def anmelden(client_datei, konto="firma", github=None):
    c = json.loads(Path(client_datei).expanduser().read_text())
    c = c.get("installed") or c.get("web") or c
    client_id, secret = c["client_id"], c["client_secret"]
    redirect = f"http://localhost:{PORT}"
    code = {}

    class Antwort(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            code["wert"] = (q.get("code") or [None])[0]
            self.send_response(200)
            self.send_header("content-type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write("<h2 style='font-family:sans-serif'>Fertig. Dieses Fenster kann zu.</h2>".encode())

        def log_message(self, *a):
            pass

    server = http.server.HTTPServer(("localhost", PORT), Antwort)
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
        "client_id": client_id, "redirect_uri": redirect, "response_type": "code", "scope": SCOPE,
        "access_type": "offline", "prompt": "consent"})
    print(f"Browser öffnet sich. Mit dem Postfach «{konto}» anmelden.\nFalls nicht: {url}")
    webbrowser.open(url)
    server.timeout = 300
    while "wert" not in code:
        server.handle_request()
    if not code["wert"]:
        raise JournalFehler("Google hat keinen Code geliefert (Anmeldung abgebrochen?).")
    daten = urllib.parse.urlencode({"code": code["wert"], "client_id": client_id, "client_secret": secret,
                                    "redirect_uri": redirect, "grant_type": "authorization_code"}).encode()
    with urllib.request.urlopen("https://oauth2.googleapis.com/token", data=daten, timeout=30) as r:
        tok = json.loads(r.read())
    if "refresh_token" not in tok:
        raise JournalFehler("Kein Refresh-Token erhalten. Beim Google-Projekt den Zustimmungsbildschirm auf "
                            "«In Produktion» stellen und neu anmelden.")
    zugang = json.dumps({"client_id": client_id, "client_secret": secret, "refresh_token": tok["refresh_token"]})
    _keychain(konto, zugang)
    konten = {k for k in (_keychain("_konten") or "").split(",") if k} | {konto}
    _keychain("_konten", ",".join(sorted(konten)))
    adresse = Postfach(konto, json.loads(zugang)).adresse()
    meldung = f"Angemeldet: {adresse} (Konto «{konto}», im Schlüsselbund)."
    if github:
        subprocess.run(["gh", "secret", "set", f"BUECHLI_GMAIL_{konto.upper()}", "-R", github],
                       input=zugang, text=True, check=True, capture_output=True)
        meldung += f" Secret BUECHLI_GMAIL_{konto.upper()} in {github} gesetzt."
    return meldung


# --- Gmail ------------------------------------------------------------------------

class Postfach:
    def __init__(self, konto, zugang):
        self.konto, self.zugang, self._token = konto, zugang, None

    def _access(self):
        if not self._token:
            daten = urllib.parse.urlencode({**{k: self.zugang[k] for k in ("client_id", "client_secret",
                                                                           "refresh_token")},
                                            "grant_type": "refresh_token"}).encode()
            try:
                with urllib.request.urlopen("https://oauth2.googleapis.com/token", data=daten, timeout=30) as r:
                    self._token = json.loads(r.read())["access_token"]
            except urllib.error.HTTPError as e:
                raise JournalFehler(f"Gmail-Zugang «{self.konto}» ungültig ({e.code}). Neu anmelden: "
                                    f"buechli mail anmelden --konto {self.konto} …")
        return self._token

    def _get(self, pfad, **q):
        url = f"{API}/{pfad}" + ("?" + urllib.parse.urlencode(q) if q else "")
        req = urllib.request.Request(url, headers={"authorization": f"Bearer {self._access()}"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())

    def adresse(self):
        return self._get("profile")["emailAddress"]

    def suche(self, query, maximal=10):
        return [m["id"] for m in self._get("messages", q=query, maxResults=maximal).get("messages", [])]

    def pdfs(self, msg_id):
        """[(dateiname, bytes, absender, datum)] aller PDF-Anhänge einer Mail."""
        m = self._get(f"messages/{msg_id}", format="full")
        kopf = {h["name"].lower(): h["value"] for h in m["payload"].get("headers", [])}
        aus = []

        def teile(p):
            yield p
            for k in p.get("parts", []) or []:
                yield from teile(k)

        for p in teile(m["payload"]):
            name = p.get("filename") or ""
            if not name.lower().endswith(".pdf") or not p.get("body", {}).get("attachmentId"):
                continue
            a = self._get(f"messages/{msg_id}/attachments/{p['body']['attachmentId']}")
            daten = base64.urlsafe_b64decode(a["data"] + "=" * (-len(a["data"]) % 4))
            aus.append((name, daten, kopf.get("from", ""), int(m.get("internalDate", 0)) // 1000))
        return aus


def postfaecher():
    z = zugaenge()
    if not z:
        raise JournalFehler("Kein Gmail-Zugang. Einmal anmelden: buechli mail anmelden --client <client_secret.json>")
    return [Postfach(k, v) for k, v in z.items()]


# --- Suchen --------------------------------------------------------------------------

def suchbegriff(t):
    """Das aussagekräftigste Händlerwort aus dem Buchungstext, in Textreihenfolge."""
    text = f"{t.payee or ''} {t.narration or ''}"
    w = merkmale(text)
    for wort in re.findall(r"[A-Za-zÄÖÜäöü][A-Za-zÄÖÜäöü0-9]{2,}", text):
        if wort.upper() in w and len(wort) >= 4 and not wort.upper().startswith(("PREIS", "GEBUEHR", "ZUSCHLAG")):
            return wort.split(".")[0].lower()
    return None


def _datum_q(d):
    return f"{d:%Y/%m/%d}"


def _dateiname(konto, absender, ts, name):
    from datetime import datetime
    von = re.sub(r"[^A-Za-z0-9]+", "-", re.sub(r"<.*?>", "", absender)).strip("-")[:20] or "mail"
    return f"{datetime.fromtimestamp(ts):%Y-%m-%d}_mail-{konto}_{von}_{re.sub(r'[^A-Za-z0-9._-]+', '-', name)}"


def _bekannte_hashes(ordner):
    ordner = Path(ordner)
    return {sha256(p) for teil in ("belege", "eingang") for p in (ordner / teil).rglob("*")
            if p.is_file() and not p.name.startswith(".")}


def suchen(ordner, eintraege, jahr=None, maximal=40, faecher=None, tage=None):
    """Sucht Belege zu Buchungen ohne Beleg. Gibt (zugeordnete Ergebnisse, Anzahl geprüfter Buchungen) zurück."""
    from buechli import zuordnen
    ordner = Path(ordner)
    # Nur Buchungen mit Aufwand oder Ertrag: für Umbuchungen, Einlagen usw. gibt es keine Rechnung im Postfach
    offene = [t for t in zuordnen.kandidaten(eintraege, ordner) if (jahr is None or t.date.year == jahr)
              and any(p.account.startswith(("Aufwand", "Ertrag")) for p in t.postings)]
    if tage:
        from datetime import date
        offene = [t for t in offene if (date.today() - t.date).days <= tage]
    offene.sort(key=lambda t: -max(abs(p.units.number) for p in t.postings))
    faecher = faecher or postfaecher()
    bekannt = _bekannte_hashes(ordner)
    zwischen = Path(tempfile.mkdtemp(prefix="buechli-mail-"))
    geprueft = 0
    try:
        (zwischen / zuordnen.EINGANG).mkdir(parents=True)
        for t in offene[:maximal]:
            begriff = suchbegriff(t)
            if not begriff:
                continue
            geprueft += 1
            q = (f"{begriff} has:attachment filename:pdf after:{_datum_q(t.date - timedelta(days=VORHER))} "
                 f"before:{_datum_q(t.date + timedelta(days=NACHHER))}")
            for fach in faecher:
                for mid in fach.suche(q, 5):
                    for name, daten, von, ts in fach.pdfs(mid):
                        ziel = zwischen / zuordnen.EINGANG / _dateiname(fach.konto, von, ts, name)
                        if ziel.exists():
                            continue
                        ziel.write_bytes(daten)
                        if sha256(ziel) in bekannt:
                            ziel.unlink()
        # Nur Eindeutiges übernehmen: im Zwischenordner zuordnen, Treffer ins echte Eingangsfach legen
        return _uebernehmen(ordner, eintraege, zwischen), geprueft
    finally:
        shutil.rmtree(zwischen, ignore_errors=True)


def _uebernehmen(ordner, eintraege, zwischen):
    from buechli import zuordnen
    treffer = []
    offene = zuordnen.kandidaten(eintraege, ordner)
    belegt = {}
    for datei in sorted((zwischen / zuordnen.EINGANG).glob("*.pdf")):
        e = zuordnen.pruefe(datei, f"{zuordnen.text_aus(datei)} {datei.name}", offene, belegt)
        if e.status == "zugeordnet" and e.buchung in offene:
            offene.remove(e.buchung)
            ziel = ordner / zuordnen.EINGANG / datei.name
            ziel.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(datei, ziel)
            ziel.with_name(ziel.name + ".txt").write_text("von: Gmail-Suche\nnotiz: \n")
            treffer.append(ziel)
    if not treffer:
        return []
    # Jetzt regulär zuordnen (schreibt beleg: ins Journal und verschiebt nach belege/)
    return zuordnen.zuordnen(ordner, eintraege)


def label_holen(ordner, label="Belege", faecher=None):
    """Alle PDF-Anhänge aus Mails mit dem Label in den Eingang. Gibt die neuen Dateien zurück."""
    from buechli import zuordnen
    ordner = Path(ordner)
    bekannt = _bekannte_hashes(ordner)
    neu = []
    for fach in faecher or postfaecher():
        for mid in fach.suche(f"label:{label} has:attachment filename:pdf newer_than:400d", 50):
            for name, daten, von, ts in fach.pdfs(mid):
                ziel = ordner / zuordnen.EINGANG / _dateiname(fach.konto, von, ts, name)
                ziel.parent.mkdir(parents=True, exist_ok=True)
                if ziel.exists():
                    continue
                ziel.write_bytes(daten)
                if sha256(ziel) in bekannt:
                    ziel.unlink()
                    continue
                bekannt.add(sha256(ziel))
                ziel.with_name(ziel.name + ".txt").write_text(f"von: Gmail-Label {label}\nnotiz: \n")
                neu.append(ziel)
    return neu
