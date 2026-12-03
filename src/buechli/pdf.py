"""PDF-Ausgabe: Rechnung und Mahnung mit QR-Zahlteil, Jahresrechnung, Journal."""

import io
import re
from decimal import Decimal

from qrbill import QRBill
from reportlab.graphics import renderPDF
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from svglib.svglib import svg2rlg

from buechli.firma import adresse_qr, adresse_zeilen
from buechli.journal import chf, datum_lang, kontonummer

SCHRIFT, FETT = "Helvetica", "Helvetica-Bold"
BREITE, HOEHE = A4
RAND = 20 * mm
QR_HOEHE = 105 * mm


def qr_zahlteil(firma, kunde, betrag, waehrung, referenz, mitteilung):
    bill = QRBill(account=firma["firma"]["iban"].replace(" ", ""), creditor=adresse_qr(firma["firma"]),
                  amount=f"{Decimal(betrag):.2f}" if betrag else None, currency=waehrung,
                  debtor=adresse_qr(kunde), reference_number=referenz,
                  additional_information=mitteilung[:140], language="de")
    svg = io.StringIO()
    bill.as_svg(svg)
    # Standardschrift Helvetica statt eingebetteter TrueType-Schrift: das PDF wird ~6x kleiner (gut für E-Mail)
    text = re.sub(r'font-family="[^"]*"', 'font-family="Helvetica"', svg.getvalue())
    return svg2rlg(io.BytesIO(text.encode()))


def _briefkopf(c, firma, kunde, datum):
    f = firma["firma"]
    y = HOEHE - RAND
    c.setFont(FETT, 11)
    c.drawString(RAND, y, f["name"])
    c.setFont(SCHRIFT, 9)
    for z in adresse_zeilen(f)[1:] + [x for x in (f.get("email"), f.get("telefon"), f.get("web")) if x] + \
            ([f"UID {f['uid']}"] if f.get("uid") else []):
        y -= 11
        c.drawString(RAND, y, z)
    # Empfänger im Fenster rechts (Fensterkuvert C5/6 rechts)
    y = HOEHE - 50 * mm
    c.setFont(SCHRIFT, 10)
    for z in adresse_zeilen(kunde):
        c.drawString(118 * mm, y, z)
        y -= 13
    c.drawString(RAND, HOEHE - 92 * mm, f"{f['ort']}, {datum_lang(datum)}")


def _absatz(c, text, y, breite=BREITE - 2 * RAND, schrift=SCHRIFT, groesse=10):
    c.setFont(schrift, groesse)
    for zeile in simpleSplit(text, schrift, groesse, breite):
        c.drawString(RAND, y, zeile)
        y -= groesse + 3
    return y


def _qr_unten(c, zahlteil, y_inhalt):
    """QR-Zahlteil an den unteren Rand. Reicht der Platz nicht, auf eine eigene Seite."""
    if y_inhalt < QR_HOEHE + 8 * mm:
        c.showPage()
    renderPDF.draw(zahlteil, c, 0, 0)


GRAU = colors.HexColor("#5a6b62")


def _positionen(c, y, positionen, waehrung, total):
    """Positionstabelle für Rechnung und Offerte. positionen: dicts mit text, beschreibung, menge, einheit,
    preis, betrag. Preis 0 erscheint als «inkl.»."""
    pos_x, text_x = RAND, RAND + 10 * mm
    menge_r, preis_r, betrag_r = BREITE - RAND - 58 * mm, BREITE - RAND - 30 * mm, BREITE - RAND
    text_breite = menge_r - 24 * mm - text_x
    y -= 6
    c.setFont(FETT, 9)
    c.drawString(pos_x, y, "Pos.")
    c.drawString(text_x, y, "Beschreibung")
    c.drawRightString(menge_r, y, "Menge")
    c.drawRightString(preis_r, y, "Preis")
    c.drawRightString(betrag_r, y, f"Betrag {waehrung}")
    y -= 4
    c.line(RAND, y, BREITE - RAND, y)
    for i, p in enumerate(positionen, 1):
        zeilen = simpleSplit(p["text"], SCHRIFT, 9.5, text_breite)
        besch = simpleSplit(p.get("beschreibung") or "", SCHRIFT, 8.5, text_breite)
        y -= 13
        if y < 40 * mm + 12 * (len(zeilen) + len(besch)):
            c.showPage()
            y = HOEHE - RAND
        c.setFont(SCHRIFT, 9.5)
        c.drawString(pos_x, y, str(i))
        c.drawString(text_x, y, zeilen[0])
        menge = f"{p['menge'].normalize():f}" + (f" {p['einheit']}" if p.get("einheit") else "")
        c.drawRightString(menge_r, y, menge)
        c.drawRightString(preis_r, y, chf(p["preis"]) if p["preis"] else "inkl.")
        c.drawRightString(betrag_r, y, chf(p["betrag"]) if p["preis"] else "inkl.")
        for z in zeilen[1:]:
            y -= 12
            c.drawString(text_x, y, z)
        c.setFont(SCHRIFT, 8.5)
        c.setFillColor(GRAU)
        for z in besch:
            y -= 11
            c.drawString(text_x, y, z)
        c.setFillColor(colors.black)
    y -= 6
    c.line(RAND, y, BREITE - RAND, y)
    y -= 14
    c.setFont(FETT, 10.5)
    c.drawString(text_x, y, "Total")
    c.drawRightString(betrag_r, y, f"{waehrung} {chf(total)}")
    return y, text_x, betrag_r


def rechnung_pdf(ziel, firma, kunde, r):
    """r: dict mit nummer, datum, faellig, titel, positionen[(text, menge, preis, betrag)], total, waehrung,
    referenz, frist."""
    c = canvas.Canvas(str(ziel), pagesize=A4, pageCompression=1)
    c.setTitle(f"Rechnung {r['nummer']}")
    c.setAuthor(firma["firma"]["name"])
    _briefkopf(c, firma, kunde, r["datum"])
    y = HOEHE - 105 * mm
    c.setFont(FETT, 14)
    c.drawString(RAND, y, f"Rechnung {r['nummer']}")
    if r.get("titel"):
        y -= 16
        c.setFont(SCHRIFT, 11)
        c.drawString(RAND, y, r["titel"])
    if r.get("bezug"):
        y -= 14
        c.setFont(SCHRIFT, 9.5)
        c.drawString(RAND, y, r["bezug"])
    y = _absatz(c, firma["rechnung"]["einleitung"], y - 22)

    y, text_x, betrag_r = _positionen(c, y, r["positionen"], r["waehrung"], r["total"])
    c.setFont(SCHRIFT, 9)
    if not firma["firma"].get("mwst"):
        y -= 12
        c.drawString(text_x, y, "Nicht MWST-pflichtig.")
    schluss = firma["rechnung"]["schluss"].format(frist=r["frist"], faellig=f"{r['faellig']:%d.%m.%Y}")
    y = _absatz(c, schluss, y - 24)
    y = _absatz(c, firma["rechnung"]["gruss"], y - 10)
    y = _absatz(c, firma["firma"]["name"], y - 2)
    _qr_unten(c, qr_zahlteil(firma, kunde, r["total"], r["waehrung"], r["referenz"], f"Rechnung {r['nummer']}"), y)
    c.save()


def mahnung_pdf(ziel, firma, kunde, m):
    """m: dict mit stufe, titel, text, datum, nummer, rechnungsdatum, offen, gebuehr, total, waehrung, referenz, frist."""
    c = canvas.Canvas(str(ziel), pagesize=A4, pageCompression=1)
    c.setTitle(f"{m['titel']} {m['nummer']}")
    c.setAuthor(firma["firma"]["name"])
    _briefkopf(c, firma, kunde, m["datum"])
    y = HOEHE - 105 * mm
    c.setFont(FETT, 14)
    c.drawString(RAND, y, f"{m['titel']}: Rechnung {m['nummer']}")
    y = _absatz(c, m["text"], y - 24)
    y -= 10
    zeilen = [(f"Rechnung {m['nummer']} vom {m['rechnungsdatum']:%d.%m.%Y}, offen", m["offen"])]
    if m["gebuehr"]:
        zeilen.append(("Mahngebühr", m["gebuehr"]))
    c.setFont(SCHRIFT, 10)
    for text, betrag in zeilen:
        y -= 14
        c.drawString(RAND, y, text)
        c.drawRightString(BREITE - RAND, y, f"{m['waehrung']} {chf(betrag)}")
    y -= 6
    c.line(RAND, y, BREITE - RAND, y)
    y -= 14
    c.setFont(FETT, 10.5)
    c.drawString(RAND, y, f"Zu bezahlen bis {m['frist']:%d.%m.%Y}")
    c.drawRightString(BREITE - RAND, y, f"{m['waehrung']} {chf(m['total'])}")
    y = _absatz(c, firma["rechnung"]["gruss"], y - 30)
    y = _absatz(c, firma["firma"]["name"], y - 2)
    _qr_unten(c, qr_zahlteil(firma, kunde, m["total"], m["waehrung"], m["referenz"],
                             f"Rechnung {m['nummer']}"), y)
    c.save()


# --- Berichte für Treuhänder ------------------------------------------------

def _tabelle(daten, breiten, rechts_ab=None, fett_zeilen=()):
    t = Table(daten, colWidths=breiten, repeatRows=1)
    stil = [("FONT", (0, 0), (-1, -1), SCHRIFT, 8.5), ("FONT", (0, 0), (-1, 0), FETT, 8.5),
            ("LINEBELOW", (0, 0), (-1, 0), 0.5, colors.black), ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2), ("TOPPADDING", (0, 0), (-1, -1), 2)]
    if rechts_ab is not None:
        stil.append(("ALIGN", (rechts_ab, 0), (-1, -1), "RIGHT"))
    for z in fett_zeilen:
        stil += [("FONT", (0, z), (-1, z), FETT, 8.5), ("LINEABOVE", (0, z), (-1, z), 0.5, colors.black)]
    t.setStyle(TableStyle(stil))
    return t


def jahresrechnung_pdf(ziel, jr, anhang_absaetze=()):
    st = getSampleStyleSheet()
    teile = [Paragraph(f"Jahresrechnung {jr.jahr}", st["Title"]), Paragraph(jr.titel, st["Heading3"]),
             Paragraph(f"Bilanz per 31.12.{jr.jahr}", st["Heading2"])]
    for seite, posten in (("Aktiven", jr.aktiven), ("Passiven", jr.passiven)):
        daten = [["Konto", seite, "CHF"]] + [[kontonummer(k) if k else "", n, chf(v)] for k, n, v in posten]
        daten.append(["", f"Total {seite}", chf(sum(v for _, _, v in posten))])
        teile += [_tabelle(daten, [20 * mm, 110 * mm, 35 * mm], 2, [len(daten) - 1]), Spacer(1, 8)]
    daten = [["Konto", "Erfolgsrechnung", "CHF"]] + [[kontonummer(k), n, chf(v)] for k, n, v in jr.erfolg]
    daten.append(["", "Jahresgewinn" if jr.gewinn >= 0 else "Jahresverlust", chf(jr.gewinn)])
    teile += [Paragraph(f"Erfolgsrechnung {jr.jahr}", st["Heading2"]),
              _tabelle(daten, [20 * mm, 110 * mm, 35 * mm], 2, [len(daten) - 1])]
    if anhang_absaetze:
        teile.append(Paragraph(f"Anhang zur Jahresrechnung {jr.jahr}", st["Heading2"]))
        for a in anhang_absaetze:
            if a.startswith("### "):
                teile.append(Paragraph(a[4:], st["Heading4"]))
            else:
                teile.append(Paragraph(a, st["BodyText"]))
    if abs(jr.differenz) >= Decimal("0.01"):
        teile.append(Paragraph(f"Achtung: Aktiven und Passiven weichen um CHF {chf(jr.differenz)} ab.", st["BodyText"]))
    SimpleDocTemplate(str(ziel), pagesize=A4, title=f"Jahresrechnung {jr.jahr}", leftMargin=RAND,
                      rightMargin=RAND).build(teile)


def journal_pdf(ziel, titel, zeilen):
    """zeilen: (nr, datum, text, soll, haben, betrag, beleg)"""
    st = getSampleStyleSheet()
    klein = st["BodyText"].clone("klein", fontSize=7.5, leading=9)
    daten = [["Nr", "Datum", "Text", "Soll", "Haben", "CHF", "Beleg"]]
    for nr, d, text, soll, haben, betrag, beleg in zeilen:
        daten.append([str(nr), f"{d:%d.%m.%Y}", Paragraph(text, klein), kontonummer(soll) if soll else "",
                      kontonummer(haben) if haben else "", chf(betrag), Paragraph(beleg.split("/")[-1], klein)])
    t = _tabelle(daten, [10 * mm, 18 * mm, 72 * mm, 12 * mm, 12 * mm, 20 * mm, 36 * mm])
    t.setStyle(TableStyle([("ALIGN", (5, 0), (5, -1), "RIGHT"), ("FONT", (0, 1), (-1, -1), SCHRIFT, 7.5)]))
    SimpleDocTemplate(str(ziel), pagesize=A4, title=titel, leftMargin=12 * mm, rightMargin=12 * mm).build(
        [Paragraph(titel, st["Title"]), t])


def _bedingungen(c, y, text):
    """Einfaches Markdown: «## Titel» fett, «- Punkt» als Aufzählung, Leerzeile trennt Absätze."""
    absaetze, aktuell = [], []
    for zeile in text.splitlines():
        z = zeile.strip()
        if not z:
            if aktuell:
                absaetze.append(("p", " ".join(aktuell)))
                aktuell = []
        elif z.startswith("#"):
            if aktuell:
                absaetze.append(("p", " ".join(aktuell)))
                aktuell = []
            absaetze.append(("h", z.lstrip("#").strip()))
        elif z.startswith(("- ", "* ", "• ")):
            if aktuell:
                absaetze.append(("p", " ".join(aktuell)))
                aktuell = []
            absaetze.append(("li", z[2:].strip()))
        else:
            aktuell.append(z)
    if aktuell:
        absaetze.append(("p", " ".join(aktuell)))
    for art, inhalt in absaetze:
        if y < 30 * mm:
            c.showPage()
            y = HOEHE - RAND
        if art == "h":
            y -= 8
            c.setFont(FETT, 10)
            c.drawString(RAND, y, inhalt)
            y -= 14
        elif art == "li":
            c.setFont(SCHRIFT, 9)
            zeilen = simpleSplit(inhalt, SCHRIFT, 9, BREITE - 2 * RAND - 6 * mm)
            c.drawString(RAND, y, "•")
            for z in zeilen:
                c.drawString(RAND + 6 * mm, y, z)
                y -= 12
        else:
            c.setFont(SCHRIFT, 9)
            for z in simpleSplit(inhalt, SCHRIFT, 9, BREITE - 2 * RAND):
                c.drawString(RAND, y, z)
                y -= 12
            y -= 4
    return y


def offerte_pdf(ziel, firma, kunde, o, bedingungen=""):
    """o: dict mit nummer, datum, gueltig_bis, titel, details{}, positionen, total, waehrung."""
    of = firma["offerte"]
    c = canvas.Canvas(str(ziel), pagesize=A4, pageCompression=1)
    c.setTitle(f"Offerte {o['nummer']}")
    c.setAuthor(firma["firma"]["name"])
    _briefkopf(c, firma, kunde, o["datum"])
    y = HOEHE - 105 * mm
    c.setFont(FETT, 14)
    c.drawString(RAND, y, f"Offerte {o['nummer']}")
    if o.get("titel"):
        y -= 16
        c.setFont(SCHRIFT, 11)
        c.drawString(RAND, y, o["titel"])
    y = _absatz(c, of["einleitung"], y - 22)
    if o.get("details"):
        y -= 8
        c.setFont(FETT, 9)
        c.drawString(RAND, y, "DETAILS")
        for k, v in o["details"].items():
            y -= 13
            c.setFont(SCHRIFT, 9.5)
            c.setFillColor(GRAU)
            c.drawString(RAND, y, str(k))
            c.setFillColor(colors.black)
            for i, z in enumerate(simpleSplit(str(v), SCHRIFT, 9.5, BREITE - 2 * RAND - 35 * mm)):
                if i:
                    y -= 12
                c.drawString(RAND + 35 * mm, y, z)
        y -= 8
    y, text_x, _ = _positionen(c, y, o["positionen"], o["waehrung"], o["total"])
    c.setFont(SCHRIFT, 9)
    if not firma["firma"].get("mwst"):
        y -= 12
        c.drawString(text_x, y, "Nicht MWST-pflichtig.")
    y = _absatz(c, f"Diese Offerte ist gültig bis {o['gueltig_bis']:%d.%m.%Y}.", y - 22)
    if of.get("schluss"):
        y = _absatz(c, of["schluss"], y - 6)
    y = _absatz(c, of.get("gruss") or firma["rechnung"]["gruss"], y - 10)
    y = _absatz(c, firma["firma"]["name"], y - 2)

    c.showPage()
    y = HOEHE - RAND
    if bedingungen.strip():
        y = _bedingungen(c, y, bedingungen)
    if y < 60 * mm:
        c.showPage()
        y = HOEHE - RAND
    y -= 14
    c.setFont(FETT, 10)
    c.drawString(RAND, y, f"Auftrag zur Offerte {o['nummer']}")
    y = _absatz(c, of["annahme"], y - 16, groesse=9)
    y -= 36
    c.line(RAND, y, RAND + 70 * mm, y)
    c.line(BREITE - RAND - 75 * mm, y, BREITE - RAND, y)
    c.setFont(SCHRIFT, 8.5)
    c.drawString(RAND, y - 11, "Ort, Datum")
    c.drawString(BREITE - RAND - 75 * mm, y - 11, "Unterschrift")
    c.save()
