"""Abschlusspaket für Treuhänder und Steuererklärung.

abschluss/<JAHR>/treuhaender/
  jahresrechnung-<JAHR>.pdf   Bilanz, Erfolgsrechnung, Anhang
  journal-<JAHR>.pdf          alle Buchungen mit Soll, Haben, Beleg
  buchhaltung-<JAHR>.xlsx     Bilanz, Erfolgsrechnung, Journal, Kontoblätter, offene Posten, fehlende Belege
  belege-<JAHR>.zip           Belege, Auszüge, Rechnungen (Ordnerstruktur wie im Repo)
  LIESMICH.txt
"""

import re
import zipfile
from datetime import date
from decimal import Decimal
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter

from buechli import pdf
from buechli.journal import (RAPPEN, belege_von, buchungen, chf, jahresrechnung, kontonamen, kontonummer,
                             laden_ohne_fehler, salden)

FETT = Font(bold=True)
CHF_FORMAT = "#,##0.00;-#,##0.00"


def journalzeilen(eintraege, jahr):
    """Eine Zeile pro Buchung (Soll/Haben). Sammelbuchungen mit mehr als zwei Konten: eine Zeile pro Konto."""
    zeilen = []
    for nr, t in enumerate(sorted(buchungen(eintraege, jahr), key=lambda t: t.date), 1):
        text = " – ".join(x for x in (t.payee, t.narration) if x)
        beleg = (belege_von(t) or [""])[0]
        posten = [(p.account, p.units.number) for p in t.postings]
        if len(posten) == 2:
            soll = next(k for k, b in posten if b > 0) if any(b > 0 for _, b in posten) else posten[0][0]
            haben = next(k for k, b in posten if k != soll)
            zeilen.append((nr, t.date, text, soll, haben, abs(posten[0][1]), beleg))
        else:
            for k, b in posten:
                zeilen.append((nr, t.date, text, k if b > 0 else "", "" if b > 0 else k, abs(b), beleg))
    return zeilen


def _breiten(ws, breiten):
    for i, b in enumerate(breiten, 1):
        ws.column_dimensions[get_column_letter(i)].width = b


def _kopf(ws, werte):
    ws.append(werte)
    for c in ws[ws.max_row]:
        c.font = FETT


def _betrag(zelle):
    zelle.number_format = CHF_FORMAT
    zelle.alignment = Alignment(horizontal="right")


def excel(ziel, ordner, eintraege, jr, offene, ohne_beleg):
    wb = Workbook()
    namen = kontonamen(eintraege)
    jahr = jr.jahr

    ws = wb.active
    ws.title = "Bilanz"
    for seite, posten in (("Aktiven", jr.aktiven), ("Passiven", jr.passiven)):
        _kopf(ws, ["Konto", seite, "CHF"])
        for k, n, v in posten:
            ws.append([kontonummer(k) if k else "", n, float(v)])
            _betrag(ws.cell(ws.max_row, 3))
        ws.append(["", f"Total {seite}", float(sum(v for _, _, v in posten))])
        ws.cell(ws.max_row, 2).font = ws.cell(ws.max_row, 3).font = FETT
        _betrag(ws.cell(ws.max_row, 3))
        ws.append([])
    _breiten(ws, [10, 45, 16])

    ws = wb.create_sheet("Erfolgsrechnung")
    _kopf(ws, ["Konto", "Bezeichnung", "CHF"])
    for k, n, v in jr.erfolg:
        ws.append([kontonummer(k), n, float(v)])
        _betrag(ws.cell(ws.max_row, 3))
    ws.append(["", "Jahresgewinn" if jr.gewinn >= 0 else "Jahresverlust", float(jr.gewinn)])
    ws.cell(ws.max_row, 2).font = ws.cell(ws.max_row, 3).font = FETT
    _betrag(ws.cell(ws.max_row, 3))
    _breiten(ws, [10, 45, 16])

    ws = wb.create_sheet("Journal")
    _kopf(ws, ["Nr", "Datum", "Text", "Soll", "Haben", "CHF", "Beleg"])
    for nr, d, text, soll, haben, betrag, beleg in journalzeilen(eintraege, jahr):
        ws.append([nr, d, text, kontonummer(soll) if soll else "", kontonummer(haben) if haben else "",
                   float(betrag), Path(beleg).name if beleg else ""])
        ws.cell(ws.max_row, 2).number_format = "DD.MM.YYYY"
        _betrag(ws.cell(ws.max_row, 6))
        if beleg:
            # Link funktioniert, wenn belege-<JAHR>.zip im selben Ordner entpackt ist
            ws.cell(ws.max_row, 7).hyperlink = beleg
    _breiten(ws, [6, 11, 60, 8, 8, 13, 40])
    ws.auto_filter.ref = f"A1:G{ws.max_row}"

    ws = wb.create_sheet("Kontoblätter")
    vortrag = salden(eintraege, date(jahr - 1, 12, 31))
    nach_konto = {}
    for t in sorted(buchungen(eintraege, jahr), key=lambda t: t.date):
        for p in t.postings:
            gegen = [q.account for q in t.postings if q.account != p.account]
            nach_konto.setdefault(p.account, []).append(
                (t.date, " – ".join(x for x in (t.payee, t.narration) if x),
                 kontonummer(gegen[0]) if len(gegen) == 1 else "div.", p.units.number))
    for konto in sorted(nach_konto, key=kontonummer):
        ws.append([f"{kontonummer(konto)} {namen.get(konto, konto)}"])
        ws.cell(ws.max_row, 1).font = Font(bold=True, size=12)
        ws.append(["Datum", "Text", "Gegenkonto", "Soll", "Haben", "Saldo"])
        for c in ws[ws.max_row]:
            c.font = FETT
        saldo = vortrag.get(konto, Decimal(0)) if konto.startswith(("Aktiven", "Fremdkapital", "Eigenkapital")) \
            else Decimal(0)
        ws.append(["", f"Saldo per 31.12.{jahr - 1}", "", "", "", float(saldo)])
        _betrag(ws.cell(ws.max_row, 6))
        for d, text, gegen, b in nach_konto[konto]:
            saldo += b
            ws.append([d, text, gegen, float(b) if b > 0 else None, float(-b) if b < 0 else None, float(saldo)])
            ws.cell(ws.max_row, 1).number_format = "DD.MM.YYYY"
            for s in (4, 5, 6):
                _betrag(ws.cell(ws.max_row, s))
        ws.append([])
    _breiten(ws, [11, 60, 11, 13, 13, 14])

    ws = wb.create_sheet("Offene Posten")
    _kopf(ws, ["Rechnung", "Kunde", "Datum", "Fällig", "Betrag CHF", "Bezahlt CHF", "Offen CHF", "Mahnstufe"])
    for op in offene:
        ws.append([op.nummer, op.name, op.datum, op.faellig, float(op.betrag), float(op.bezahlt), float(op.offen),
                   op.mahnstufe])
        for s in (3, 4):
            ws.cell(ws.max_row, s).number_format = "DD.MM.YYYY"
        for s in (5, 6, 7):
            _betrag(ws.cell(ws.max_row, s))
    _breiten(ws, [14, 35, 11, 11, 13, 13, 13, 10])

    ws = wb.create_sheet("Ohne Beleg")
    _kopf(ws, ["Datum", "Text", "CHF"])
    for t in ohne_beleg:
        ws.append([t.date, t.narration, float(max(abs(p.units.number) for p in t.postings))])
        ws.cell(ws.max_row, 1).number_format = "DD.MM.YYYY"
        _betrag(ws.cell(ws.max_row, 3))
    _breiten(ws, [11, 70, 13])
    for name in ("Erfolgsrechnung", "Journal", "Offene Posten", "Ohne Beleg"):
        wb[name].freeze_panes = "A2"
    wb.save(ziel)


def _anhang(ordner, jahr):
    """Absätze aus dem Abschnitt «## Anhang» in abschluss/<JAHR>/jahresrechnung-<JAHR>.md, falls vorhanden."""
    md = Path(ordner) / "abschluss" / str(jahr) / f"jahresrechnung-{jahr}.md"
    if not md.exists() or "## Anhang" not in md.read_text():
        return []
    text = md.read_text().split("## Anhang", 1)[1].split("\n", 1)[-1]
    absaetze = [re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", " ".join(a.split())) for a in re.split(r"\n\s*\n", text)]
    return [a for a in absaetze if a and not a.startswith("## ")]


def erstelle_paket(ordner, jahr):
    from buechli import firma as firma_mod
    from buechli import rechnungen

    ordner = Path(ordner)
    eintraege, optionen = laden_ohne_fehler(ordner)
    jr = jahresrechnung(eintraege, optionen, jahr)
    ziel = ordner / "abschluss" / str(jahr) / "treuhaender"
    ziel.mkdir(parents=True, exist_ok=True)

    offene = []
    if (ordner / "firma.toml").exists():
        alle = rechnungen.offene_posten(ordner, eintraege, firma_mod.lade_firma(ordner), alle=True)
        # Stand per 31.12.: Rechnungen des Jahres oder früher, die Ende Jahr noch offen waren
        offene = [op for op in alle if op.datum.year <= jahr and op.offen.quantize(RAPPEN) != 0]
    ohne_beleg = [t for t in buchungen(eintraege, jahr)
                  if not belege_von(t) and not t.meta.get("beleg-nr") and "Saldovortrag" not in (t.narration or "")]

    anhang = _anhang(ordner, jahr)
    pdf.jahresrechnung_pdf(ziel / f"jahresrechnung-{jahr}.pdf", jr, anhang)
    zeilen = journalzeilen(eintraege, jahr)
    pdf.journal_pdf(ziel / f"journal-{jahr}.pdf", f"Journal {jahr} – {jr.titel}", zeilen)
    excel(ziel / f"buchhaltung-{jahr}.xlsx", ordner, eintraege, jr, offene, ohne_beleg)

    dateien = []
    with zipfile.ZipFile(ziel / f"belege-{jahr}.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for teil in ("belege", "auszuege", "rechnungen"):
            for p in sorted((ordner / teil / str(jahr)).rglob("*")):
                if p.is_file() and not p.name.startswith("."):
                    z.write(p, p.relative_to(ordner))
                    dateien.append(p)

    (ziel / "LIESMICH.txt").write_text(f"""{jr.titel} – Abschlussunterlagen {jahr}
Erstellt am {date.today():%d.%m.%Y} mit buechli.

jahresrechnung-{jahr}.pdf   Bilanz per 31.12.{jahr}, Erfolgsrechnung{', Anhang' if anhang else ' (Anhang fehlt noch)'}
journal-{jahr}.pdf          {len({z[0] for z in zeilen})} Buchungen mit Soll, Haben und Beleg
buchhaltung-{jahr}.xlsx     Bilanz, Erfolgsrechnung, Journal, Kontoblätter, offene Posten, Buchungen ohne Beleg
belege-{jahr}.zip           {len(dateien)} Dateien: Belege, Bank- und Kartenauszüge, Rechnungen
                            Im selben Ordner entpacken, dann führen die Links im Excel zum Beleg.

Kontrollzahlen
  Bilanzsumme           CHF {chf(jr.total_aktiven)}
  {'Jahresgewinn ' if jr.gewinn >= 0 else 'Jahresverlust'}         CHF {chf(jr.gewinn)}
  Differenz Aktiven/Passiven CHF {chf(jr.differenz)}
  Offene Debitoren      {len(offene)}, total CHF {chf(sum((o.offen for o in offene), Decimal(0)))}
  Buchungen ohne Beleg  {len(ohne_beleg)}

Kontonummern nach dem Kontenplan der Firma (journal/konten.beancount).
""")
    return ziel, jr, len(offene), len(ohne_beleg), len(dateien)
