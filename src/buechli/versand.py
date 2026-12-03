"""Rechnungen und Mahnungen per E-Mail verschicken.

Drei Wege, alle mit dem PDF als Anhang:
  --eml     E-Mail-Entwurf als .eml-Datei (öffnet sich in Apple Mail/Outlook als bearbeitbarer Entwurf)
  --gmail   JSON für den Gmail-Connector von Claude (Entwurf anlegen, nach OK senden)
  --smtp    direkt über SMTP senden (Zugang in firma.toml, Passwort in BUECHLI_SMTP_PASSWORT
            oder im macOS-Schlüsselbund unter dem Dienst «buechli-smtp»)

Jeder Versand wird in rechnungen/versand.tsv festgehalten, damit `buechli offen` zeigt, was noch nicht
verschickt ist.
"""

import base64
import json
import os
import smtplib
import subprocess
from dataclasses import dataclass
from datetime import datetime
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
from pathlib import Path

from buechli.firma import kunde as lade_kunde
from buechli.journal import JournalFehler, buchungen, chf

LOG = "rechnungen/versand.tsv"
STANDARD = {
    "kopie_an_mich": True,
    "betreff_rechnung": "Rechnung {nummer} – {firma}",
    "text_rechnung": "Guten Tag\n\nIm Anhang finden Sie unsere Rechnung {nummer}{titel_zusatz} über {betrag}, "
                     "zahlbar bis {faellig}. Am einfachsten zahlen Sie mit dem QR-Code im PDF.\n\n"
                     "Freundliche Grüsse\n{firma}",
    "betreff_offerte": "Offerte {nummer} – {firma}",
    "text_offerte": "Guten Tag\n\nIm Anhang finden Sie unsere Offerte {nummer}{titel_zusatz} über {betrag}, "
                    "gültig bis {gueltig}. Für einen Auftrag genügt eine kurze Antwort auf diese Mail oder die "
                    "unterschriebene Offerte.\n\nFreundliche Grüsse\n{firma}",
    "betreff_mahnung": "{mahnung_titel}: Rechnung {nummer} – {firma}",
    "text_mahnung": "Guten Tag\n\nIm Anhang finden Sie unsere {mahnung_titel} zur Rechnung {nummer} vom {datum}. "
                    "Offen sind {betrag}. Hat sich Ihre Zahlung mit dieser E-Mail gekreuzt, betrachten Sie sie bitte "
                    "als gegenstandslos.\n\nFreundliche Grüsse\n{firma}",
    "smtp_host": "",
    "smtp_port": 587,
    "smtp_benutzer": "",
}


@dataclass
class Mail:
    nummer: str
    art: str  # rechnung | mahnung-1 | mahnung-2 | mahnung-3
    an: str
    absender: str
    kopie: str
    betreff: str
    text: str
    anhang: Path


def _einstellungen(firma):
    return {**STANDARD, **firma.get("versand", {})}


def _rechnung(ordner, eintraege, nummer):
    t = next((t for t in buchungen(eintraege) if t.meta.get("rechnung") == nummer and "faellig" in t.meta), None)
    if not t:
        raise JournalFehler(f"Rechnung {nummer} ist nicht gebucht.")
    return t


def _offerte_mail(ordner, firma, nummer, an):
    from buechli import offerten
    v = _einstellungen(firma)
    pfad, spec = offerten.lade(ordner, nummer)
    k = lade_kunde(ordner, spec["kunde"])
    empfaenger = an or k.get("email")
    if not empfaenger:
        raise JournalFehler(f"Für «{k['kuerzel']}» fehlt die E-Mail-Adresse (email = \"…\" in kunden.toml).")
    absender = v.get("absender") or firma["firma"].get("email")
    if not absender:
        raise JournalFehler("Absender fehlt: email in [firma] oder absender in [versand] (firma.toml).")
    o = next(x for x in offerten.alle(ordner) if x["nummer"] == nummer)
    titel = spec.get("titel", "")
    werte = {"nummer": nummer, "firma": firma["firma"]["name"], "titel": titel,
             "titel_zusatz": f" ({titel})" if titel else "", "betrag": f"{o['waehrung']} {chf(o['total'])}",
             "gueltig": f"{spec['gueltig_bis']:%d.%m.%Y}", "name": k["name"]}
    return Mail(nummer, "offerte", empfaenger, absender, absender if v["kopie_an_mich"] else "",
                v["betreff_offerte"].format(**werte), v["text_offerte"].format(**werte).replace("\\n", "\n"),
                pfad.with_suffix(".pdf"))


def baue_mail(ordner, eintraege, firma, nummer, mahnung=False, an=None):
    ordner = Path(ordner)
    if any(p.stem == nummer for p in (ordner / "offerten").glob("*/*.toml")):
        return _offerte_mail(ordner, firma, nummer, an)
    v = _einstellungen(firma)
    t = _rechnung(ordner, eintraege, nummer)
    k = lade_kunde(ordner, t.meta["kunde"])
    empfaenger = an or k.get("email")
    if not empfaenger:
        raise JournalFehler(f"Für «{k['kuerzel']}» fehlt die E-Mail-Adresse (email = \"…\" in kunden.toml).")
    absender = v.get("absender") or firma["firma"].get("email")
    if not absender:
        raise JournalFehler("Absender fehlt: email in [firma] oder absender in [versand] (firma.toml).")
    forderung = sum(p.units.number for p in t.postings if p.units.number > 0)
    betrag = t.meta.get("original") or f"CHF {chf(forderung)}"
    if " " in betrag and not betrag.startswith("CHF"):
        w, b = betrag.split()
        betrag = f"{w} {chf(b)}"
    titel = t.narration.split(": ", 1)[1] if ": " in t.narration else ""
    werte = {"nummer": nummer, "firma": firma["firma"]["name"], "titel": titel,
             "titel_zusatz": f" ({titel})" if titel else "", "betrag": betrag, "name": k["name"],
             "faellig": f"{t.meta['faellig']:%d.%m.%Y}", "datum": f"{t.date:%d.%m.%Y}"}
    if mahnung:
        pdfs = sorted((ordner / "rechnungen").glob(f"*/{nummer}-mahnung-*.pdf"))
        if not pdfs:
            raise JournalFehler(f"Zu {nummer} gibt es noch keine Mahnung. Zuerst `buechli mahnung {nummer}`.")
        anhang = pdfs[-1]
        stufe = int(anhang.stem.split("-mahnung-")[1][0])
        werte["mahnung_titel"] = firma["mahnung"]["titel"][stufe - 1]
        from buechli.rechnungen import offene_posten
        op = next((o for o in offene_posten(ordner, eintraege, firma) if o.nummer == nummer), None)
        if op and op.waehrung == "CHF":
            werte["betrag"] = f"CHF {chf(op.offen)}"
        art, betreff, text = f"mahnung-{stufe}", v["betreff_mahnung"], v["text_mahnung"]
    else:
        anhang = ordner / t.meta["beleg"]
        art, betreff, text = "rechnung", v["betreff_rechnung"], v["text_rechnung"]
    if not anhang.exists():
        raise JournalFehler(f"PDF fehlt: {anhang.relative_to(ordner)}")
    return Mail(nummer, art, empfaenger, absender, absender if v["kopie_an_mich"] else "",
                betreff.format(**werte), text.format(**werte).replace("\\n", "\n"), anhang)


def als_email(m, firma):
    e = EmailMessage()
    e["From"] = formataddr((firma["firma"]["name"], m.absender))
    e["To"] = m.an
    if m.kopie:
        e["Bcc"] = m.kopie
    e["Subject"] = m.betreff
    e["Message-ID"] = make_msgid(domain=m.absender.split("@")[-1])
    e.set_content(m.text)
    e.add_attachment(m.anhang.read_bytes(), maintype="application", subtype="pdf", filename=m.anhang.name)
    return e


def schreibe_eml(ordner, m, firma):
    e = als_email(m, firma)
    e["X-Unsent"] = "1"  # Apple Mail und Outlook öffnen die Datei als Entwurf
    ziel = Path(ordner) / "eingang" / f"mail-{m.nummer}-{m.art}.eml"
    ziel.parent.mkdir(exist_ok=True)
    ziel.write_bytes(bytes(e))
    return ziel


def gmail_json(m):
    return {"to": [m.an], "bcc": [m.kopie] if m.kopie else [], "subject": m.betreff, "body": m.text,
            "attachments": [{"filename": m.anhang.name, "mimeType": "application/pdf",
                             "content": base64.b64encode(m.anhang.read_bytes()).decode()}]}


def _passwort(benutzer):
    if os.environ.get("BUECHLI_SMTP_PASSWORT"):
        return os.environ["BUECHLI_SMTP_PASSWORT"]
    try:
        r = subprocess.run(["security", "find-generic-password", "-s", "buechli-smtp", "-a", benutzer, "-w"],
                           capture_output=True, text=True, check=True)
        return r.stdout.strip()
    except (FileNotFoundError, subprocess.CalledProcessError):
        raise JournalFehler("SMTP-Passwort fehlt: BUECHLI_SMTP_PASSWORT setzen oder im Schlüsselbund ablegen:\n"
                            f"  security add-generic-password -s buechli-smtp -a {benutzer} -w")


def sende_smtp(m, firma, smtp=smtplib.SMTP):
    v = _einstellungen(firma)
    if not v["smtp_host"]:
        raise JournalFehler("smtp_host fehlt in [versand] (firma.toml).")
    benutzer = v["smtp_benutzer"] or m.absender
    e = als_email(m, firma)
    with smtp(v["smtp_host"], int(v["smtp_port"]), timeout=30) as s:
        s.starttls()
        s.login(benutzer, _passwort(benutzer))
        s.send_message(e)
    return e["Message-ID"]


def protokolliere(ordner, m, kanal, kennung=""):
    p = Path(ordner) / LOG
    p.parent.mkdir(parents=True, exist_ok=True)
    neu = not p.exists()
    with open(p, "a") as f:
        if neu:
            f.write("zeit\tnummer\tart\tan\tkanal\tkennung\n")
        f.write(f"{datetime.now():%Y-%m-%d %H:%M}\t{m.nummer}\t{m.art}\t{m.an}\t{kanal}\t{kennung}\n")


def versendet(ordner):
    """{(nummer, art): letzte Zeile} aus dem Versandprotokoll."""
    p = Path(ordner) / LOG
    if not p.exists():
        return {}
    aus = {}
    for z in p.read_text().splitlines()[1:]:
        teile = z.split("\t")
        if len(teile) >= 5:
            aus[(teile[1], teile[2])] = {"zeit": teile[0], "an": teile[3], "kanal": teile[4]}
    return aus
