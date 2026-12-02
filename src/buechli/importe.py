"""Bank- und Kartenauszüge einlesen, mit dem Journal abgleichen und Buchungen vorschlagen.

Unterstützt:
  - PostFinance Konto-Export (CSV, deutsch oder englisch)
  - PostFinance Visa/Mastercard-Export (CSV, deutsch oder englisch), inkl. Fremdwährungsangaben
  - ISO 20022 camt.053 (alle Versionen, Namespace wird ignoriert)

Welches Journal-Konto zu einer Datei gehört, steht in der `open`-Zeile des Kontos:
    2025-01-01 open Aktiven:1020-PostFinance CHF
      iban: "CH3609000000155584879"
    2025-01-01 open Aktiven:1029-Kreditkarte CHF
      karte: "7230"

Feste Kontierungsregeln ebenfalls an der `open`-Zeile, als regulärer Ausdruck auf den Buchungstext:
      muster: "CH-DD PostFinance, Kreditkarten"
Das Konto für Fremdwährungszuschläge der Karte trägt `zuschlag: TRUE`.
"""

import csv
import hashlib
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from xml.etree import ElementTree as ET

from beancount.core import data

from buechli.rechnungen import zahlung_zuordnen

TOLERANZ_TAGE = 5


@dataclass
class Bewegung:
    datum: date
    betrag: Decimal  # aus Sicht des Kontos: + Eingang, - Ausgang
    text: str
    meta: dict = field(default_factory=dict)
    zuschlag: Decimal = Decimal(0)  # Fremdwährungszuschlag, im Betrag enthalten

    @property
    def import_id(self):
        roh = f"{self.datum}|{self.betrag}|{' '.join(self.text.split())}"
        return hashlib.sha1(roh.encode()).hexdigest()[:12]


@dataclass
class Auszug:
    format: str
    iban: str | None = None
    karte: str | None = None
    bewegungen: list = field(default_factory=list)
    schlusssaldo: tuple | None = None  # (datum, betrag)


# --- Einlesen ------------------------------------------------------------

def _dez(s):
    s = (s or "").strip().replace("'", "").replace("’", "")
    return Decimal(s) if s else None


def _datum(s):
    s = s.strip()
    for fmt in ("%d.%m.%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s[:10], fmt).date()
        except ValueError:
            pass
    return None


def _wert(zelle):
    """PostFinance schreibt Kopfwerte als ="..." in die Zelle."""
    return zelle.strip().strip('="').strip()


FX = re.compile(
    r"\s(?P<waehrung>[A-Z]{3}) (?P<original>[\d.]+) (?:Rate|Kurs) (?P<kurs>[\d.]+) (?:of|vom) (?P<kursdatum>[\d.]+) "
    r"CHF (?P<chf>[\d.]+)(?: (?P<prozent>[\d.]+)% (?:Processing surcharge|Bearbeitungszuschlag) CHF (?P<zuschlag>[\d.]+))?"
)


def lies_postfinance_csv(pfad):
    zeilen = list(csv.reader(Path(pfad).read_text(encoding="utf-8-sig").splitlines(), delimiter=";"))
    kopf = {z[0].strip().rstrip(":").lower(): _wert(z[1]) for z in zeilen if len(z) > 1 and z[0].strip().endswith(":")}
    start = next(i for i, z in enumerate(zeilen) if z and z[0].strip() in ("Date", "Datum", "Invoicing period", "Abrechnungsperiode"))
    spalten = [s.strip() for s in zeilen[start]]

    if spalten[0] in ("Invoicing period", "Abrechnungsperiode"):
        karte = re.search(r"(\d{4})\b", kopf.get("card", kopf.get("karte", "")))
        a = Auszug("postfinance-karte-csv", karte=karte[1] if karte else None)
        for z in zeilen[start + 1:]:
            if len(z) < 6 or not _datum(z[1]):
                continue
            betrag = _dez(z[4]) or _dez(z[5])
            details = z[3]
            meta = {"einkauf": _datum(z[2]).isoformat()} if _datum(z[2]) else {}
            zuschlag = Decimal(0)
            m = FX.search(details)
            if m:
                meta["original"] = f"{m['waehrung']} {m['original']}"
                meta["kurs"] = f"{m['kurs']} vom {m['kursdatum']}"
                zuschlag = Decimal(m["zuschlag"] or 0)
                details = details[: m.start()]
            a.bewegungen.append(Bewegung(_datum(z[1]), betrag, " ".join(details.split()), meta, zuschlag))
        return a

    a = Auszug("postfinance-konto-csv", iban=kopf.get("account", kopf.get("konto", "")).replace(" ", "") or None)
    for z in zeilen[start + 1:]:
        if len(z) < 5 or not _datum(z[0]):
            continue
        betrag = _dez(z[3]) or _dez(z[4])
        a.bewegungen.append(Bewegung(_datum(z[0]), betrag, " ".join(z[2].split())))
    return a


def _lokal(tag):
    return tag.rsplit("}", 1)[-1]


def _finde(el, *pfad):
    """Sucht einen Kindpfad ohne Rücksicht auf den Namespace."""
    for teil in pfad:
        if el is None:
            return None
        el = next((k for k in el if _lokal(k.tag) == teil), None)
    return el


def _text(el, *pfad):
    e = _finde(el, *pfad)
    return e.text.strip() if e is not None and e.text else ""


def lies_camt053(pfad):
    root = ET.parse(pfad).getroot()
    stmt = next(e for e in root.iter() if _lokal(e.tag) == "Stmt")
    a = Auszug("camt.053", iban=_text(stmt, "Acct", "Id", "IBAN") or None)
    for bal in (e for e in stmt if _lokal(e.tag) == "Bal"):
        if _text(bal, "Tp", "CdOrPrtry", "Cd") == "CLBD":
            betrag = Decimal(_text(bal, "Amt"))
            if _text(bal, "CdtDbtInd") == "DBIT":
                betrag = -betrag
            a.schlusssaldo = (_datum(_text(bal, "Dt", "Dt") or _text(bal, "Dt", "DtTm")), betrag)
    for ntry in (e for e in stmt if _lokal(e.tag) == "Ntry"):
        vz = -1 if _text(ntry, "CdtDbtInd") == "DBIT" else 1
        datum = _datum(_text(ntry, "BookgDt", "Dt") or _text(ntry, "BookgDt", "DtTm") or _text(ntry, "ValDt", "Dt"))
        info = _text(ntry, "AddtlNtryInf")
        txs = [e for e in ntry.iter() if _lokal(e.tag) == "TxDtls"]
        # Sammelbuchung mit Einzelbeträgen: pro Transaktion eine Bewegung (Hinweis: camt.054 liefert die Details)
        teile = [(t, _finde(t, "Amt") if _finde(t, "Amt") is not None else _finde(t, "AmtDtls", "TxAmt", "Amt")) for t in txs]
        if len(teile) > 1 and all(amt is not None for _, amt in teile):
            quellen = [(t, Decimal(amt.text)) for t, amt in teile]
        else:
            quellen = [(txs[0] if txs else None, Decimal(_text(ntry, "Amt")))]
        for tx, betrag in quellen:
            teile_text = [info]
            meta = {}
            if tx is not None:
                partei = _text(tx, "RltdPties", "Cdtr", "Nm") or _text(tx, "RltdPties", "Cdtr", "Pty", "Nm") \
                    if vz < 0 else _text(tx, "RltdPties", "Dbtr", "Nm") or _text(tx, "RltdPties", "Dbtr", "Pty", "Nm")
                zweck = " ".join(e.text.strip() for e in tx.iter() if _lokal(e.tag) == "Ustrd" and e.text)
                ref = _text(tx, "RmtInf", "Strd", "CdtrRefInf", "Ref")
                teile_text = [partei or info, zweck]
                if ref:
                    meta["referenz"] = ref
            text = " ".join(" ".join(t for t in teile_text if t).split()) or info
            a.bewegungen.append(Bewegung(datum, vz * betrag, text, meta))
    return a


def lies(pfad):
    pfad = Path(pfad)
    kopf = pfad.read_bytes()[:2000]
    if b"camt.053" in kopf or b"BkToCstmrStmt" in kopf:
        return lies_camt053(pfad)
    if pfad.suffix.lower() == ".csv":
        return lies_postfinance_csv(pfad)
    raise ValueError(f"Format von {pfad.name} nicht erkannt (unterstützt: PostFinance-CSV, camt.053)")


# --- Abgleich und Vorschläge -----------------------------------------------

STOPP = {"KAUF", "DIENSTLEISTUNG", "VOM", "LASTSCHRIFT", "GUTSCHRIFT", "AUFTRAG", "CHF", "EUR", "USD", "RATE", "KURS",
         "GMBH", "AG", "SA", "LTD", "LLC", "INC", "COM", "WWW", "UND", "DER", "DIE", "DAS", "FUER", "FÜR", "VON", "AN",
         "CH", "DE", "US", "IE", "LU", "GB", "NL", "PURCHASE", "SERVICE", "THE", "OF"}


def merkmale(text):
    text = re.sub(r"\d{2}\.\d{2}\.\d{2,4}", " ", text.upper())
    return {w for w in re.findall(r"[A-ZÄÖÜ][A-ZÄÖÜ0-9]{2,}", text) if w not in STOPP}


def _aehnlich(a, b):
    return len(a & b) / len(a | b) if a and b else 0.0


@dataclass
class Vorschlag:
    bewegung: Bewegung
    gegenkonto: str
    sicher: bool
    grund: str
    rechnung: str = ""
    zeilen: list = field(default_factory=list)  # (konto, betrag) statt einer einzelnen Gegenbuchung


@dataclass
class Abgleich:
    konto: str
    gebucht: list  # (Bewegung, Transaction)
    neu: list  # Vorschlag
    nur_im_journal: list  # Transaction
    von: date
    bis: date


def finde_konto(eintraege, auszug):
    for e in eintraege:
        if not isinstance(e, data.Open):
            continue
        iban = str(e.meta.get("iban", "")).replace(" ", "")
        if auszug.iban and iban and iban == auszug.iban:
            return e.account
        if auszug.karte and str(e.meta.get("karte", "")) == auszug.karte:
            return e.account
    wer = f"IBAN {auszug.iban}" if auszug.iban else f"Karte …{auszug.karte}"
    raise LookupError(f"Kein Konto für {wer}. In journal/konten.beancount beim Konto eine Zeile "
                      f"{'iban' if auszug.iban else 'karte'}: \"{auszug.iban or auszug.karte}\" ergänzen.")


def _zahlung(b, op, sicher, grund, konten):
    """Vorschlag für einen Zahlungseingang zu einer offenen Rechnung."""
    forderungen = konten["forderungen"]
    differenz = b.betrag - op.offen
    if op.waehrung != "CHF" and differenz != 0:
        # Fremdwährungsrechnung: Forderung ganz ausbuchen, Kursdifferenz separat
        konto_diff = konten.get("kursgewinn") if differenz > 0 else konten.get("kursverlust")
        zeilen = [(forderungen, -op.offen), (konto_diff or "KONTO-FEHLT", -differenz)]
        return Vorschlag(b, forderungen, sicher, f"{grund}, Kursdifferenz {differenz}", op.nummer, zeilen)
    if differenz < 0:
        return Vorschlag(b, forderungen, sicher, f"{grund}, Teilzahlung, offen bleiben {-differenz}", op.nummer)
    if differenz > 0:
        return Vorschlag(b, forderungen, False, f"{grund}, Überzahlung um {differenz}", op.nummer)
    return Vorschlag(b, forderungen, sicher, grund, op.nummer)


def abgleichen(eintraege, auszug, konto, offene=None, konten=None):
    """`offene`: offene Posten (rechnungen.offene_posten), `konten`: [konten] aus firma.toml."""
    offen_konten = [e for e in eintraege if isinstance(e, data.Open)]
    regeln = [(re.compile(str(e.meta["muster"]), re.I), e.account) for e in offen_konten if "muster" in e.meta]
    zuschlag_konto = next((e.account for e in offen_konten if e.meta.get("zuschlag") is True), None)

    txs = [e for e in eintraege if isinstance(e, data.Transaction) and any(p.account == konto for p in e.postings)]
    von = min(b.datum for b in auszug.bewegungen)
    bis = max(b.datum for b in auszug.bewegungen)

    # Abgleich: zuerst über import-id, dann gleicher Betrag ± TOLERANZ_TAGE
    kandidaten = [(t, sum(p.units.number for p in t.postings if p.account == konto)) for t in txs]
    benutzt = set()
    nach_id = {t.meta["import-id"]: i for i, (t, _) in enumerate(kandidaten) if "import-id" in t.meta}
    gebucht, rest = [], []
    for b in sorted(auszug.bewegungen, key=lambda b: b.datum):
        i = nach_id.get(b.import_id)
        if i is None:
            passend = [(abs((t.date - b.datum).days), j)
                       for j, (t, s) in enumerate(kandidaten)
                       if j not in benutzt and s == b.betrag and abs((t.date - b.datum).days) <= TOLERANZ_TAGE]
            i = min(passend)[1] if passend else None
        if i is not None and i not in benutzt:
            benutzt.add(i)
            gebucht.append((b, kandidaten[i][0]))
        else:
            rest.append(b)

    # Überträge zwischen eigenen Konten (z.B. Kartenabrechnung ab Bankkonto) fehlen im Karten-Export.
    eigene = {e.account for e in offen_konten if "iban" in e.meta or "karte" in e.meta}
    nur_im_journal = [t for j, (t, _) in enumerate(kandidaten)
                      if j not in benutzt and von <= t.date <= bis and "Saldovortrag" not in (t.narration or "")
                      and not (auszug.karte and all(p.account in eigene for p in t.postings))]

    # Gedächtnis: frühere Buchungen auf diesem Konto -> Gegenkonto
    gedaechtnis = []
    for t in txs:
        gegen = [p.account for p in t.postings if p.account not in (konto, zuschlag_konto)]
        if len(gegen) == 1:
            gedaechtnis.append((merkmale(f"{t.payee or ''} {t.narration}"), gegen[0]))

    neu = []
    offene = list(offene or [])
    for b in rest:
        if offene and konten:
            op, sicher, grund = zahlung_zuordnen(b.betrag, b.text, b.meta.get("referenz"), offene)
            if op:
                offene.remove(op)
                neu.append(_zahlung(b, op, sicher, grund, konten))
                continue
        regel = next((k for m, k in regeln if m.search(b.text) and k != konto), None)
        if regel:
            neu.append(Vorschlag(b, regel, True, "Muster am Konto"))
            continue
        m = merkmale(b.text)
        treffer = sorted(((_aehnlich(m, g), k) for g, k in gedaechtnis), reverse=True)
        gute = [k for s, k in treffer if s >= 0.5]
        if gute:
            k, n = Counter(gute).most_common(1)[0]
            einig = n == len(gute)
            neu.append(Vorschlag(b, k, einig and len(gute) >= 2,
                                 f"wie {len(gute)} frühere Buchung(en)" + ("" if einig else ", aber nicht einheitlich")))
        elif treffer and treffer[0][0] >= 0.25:
            # Zu unsicher für einen Vorschlag: Konto offen lassen, das Vorbild nur als Hinweis nennen.
            neu.append(Vorschlag(b, "", False, f"entfernt ähnlich ({treffer[0][0]:.0%}) wie Buchungen auf {treffer[0][1]}"))
        else:
            neu.append(Vorschlag(b, "", False, "kein Vorbild gefunden"))
    return Abgleich(konto, gebucht, neu, nur_im_journal, von, bis), zuschlag_konto


def _esc(s):
    return s.replace("\\", "\\\\").replace('"', '\\"')


def als_beancount(abgleich, zuschlag_konto, quelle):
    """Vorschläge als Beancount-Text. `!` = bitte prüfen, `*` = sicher nach Regel oder Gedächtnis."""
    teile = []
    for v in sorted(abgleich.neu, key=lambda v: v.bewegung.datum):
        b = v.bewegung
        z = [f'{b.datum} {"*" if v.sicher else "!"} "{_esc(b.text)}"',
             f'  import-id: "{b.import_id}"',
             f'  quelle: "{_esc(quelle)}"',
             f'  vorschlag: "{_esc(v.grund)}"']
        z += [f'  {k}: "{_esc(str(w))}"' for k, w in b.meta.items()]
        if v.rechnung:
            z.append(f'  rechnung: "{v.rechnung}"')
        gegen = v.gegenkonto or "KONTO-FEHLT"
        if v.zeilen:
            z += [f"  {k:<50} {betrag:>10} CHF" for k, betrag in v.zeilen]
        elif b.zuschlag and zuschlag_konto:
            z.append(f"  {gegen:<50} {-(b.betrag + b.zuschlag):>10} CHF")
            z.append(f"  {zuschlag_konto:<50} {b.zuschlag:>10} CHF")
        else:
            z.append(f"  {gegen:<50} {-b.betrag:>10} CHF")
        z.append(f"  {abgleich.konto:<50} {b.betrag:>10} CHF")
        teile.append("\n".join(z))
    return "\n\n".join(teile) + ("\n" if teile else "")
