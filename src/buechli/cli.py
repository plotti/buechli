"""Kommandozeile von buechli. Die Skills rufen diese Befehle auf.

    buechli pruefen [JAHR]        Journal prüfen: Syntax, Salden, Belege, gesperrte Jahre
    buechli jahresrechnung JAHR   Bilanz und Erfolgsrechnung als Markdown
    buechli sperren JAHR          Jahr abschliessen: Hash-Liste der Belege + git-Tag
    buechli import DATEI          Auszug (PostFinance-CSV, camt.053) abgleichen, Buchungen vorschlagen
    buechli ansehen               Fava im Browser starten
    buechli abfrage "SQL"         Abfrage ans Journal (bean-query), z.B. Salden

Alle Befehle laufen im Firmenordner (dort, wo main.beancount liegt).
"""

import argparse
import hashlib
import json
import subprocess
import sys
from collections import defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path

from beancount import loader
from beancount.core import data

HAUPTDATEI = "main.beancount"
RAPPEN = Decimal("0.01")


def laden(ordner):
    eintraege, fehler, optionen = loader.load_file(str(ordner / HAUPTDATEI))
    return eintraege, fehler, optionen


def buchungen(eintraege, jahr=None):
    for e in eintraege:
        if isinstance(e, data.Transaction) and (jahr is None or e.date.year == jahr):
            yield e


def belege_von(t):
    return [v for k, v in t.meta.items() if k.startswith("beleg") and k != "beleg-nr" and isinstance(v, str)]


def sha256(pfad):
    h = hashlib.sha256()
    with open(pfad, "rb") as f:
        for block in iter(lambda: f.read(1 << 16), b""):
            h.update(block)
    return h.hexdigest()


def manifest_pfad(ordner, jahr):
    return ordner / "abschluss" / str(jahr) / "manifest.json"


# --- pruefen -------------------------------------------------------------

def cmd_pruefen(args):
    ordner = Path.cwd()
    eintraege, fehler, _ = laden(ordner)
    probleme = 0

    for f in fehler:
        print(f"FEHLER  {f.source.get('filename', '')}:{f.source.get('lineno', '')}  {f.message}")
        probleme += 1

    ohne_beleg, fehlende_datei, krumme_betraege, ungeklaert = [], [], [], []
    for t in buchungen(eintraege, args.jahr):
        if "Saldovortrag" in (t.narration or "") or t.flag == "P":
            continue
        if t.flag == "!":
            ungeklaert.append(t)
        for p in t.postings:
            if p.units and p.units.number != p.units.number.quantize(RAPPEN):
                krumme_betraege.append((t, p))
        belege = belege_von(t)
        if not belege and not t.meta.get("beleg-nr"):
            ohne_beleg.append(t)
        for b in belege:
            if not (ordner / b).exists():
                fehlende_datei.append((t, b))

    for t, b in fehlende_datei:
        print(f"FEHLER  {t.date}  {t.narration[:50]}  Beleg-Datei fehlt: {b}")
    probleme += len(fehlende_datei)

    for t, p in krumme_betraege:
        print(f"WARNUNG {t.date}  {t.narration[:50]}  Betrag unter dem Rappen: {p.account} {p.units.number}")

    # Gesperrte Jahre: Belege dürfen sich nach dem Abschluss nicht mehr ändern.
    for m in sorted((ordner / "abschluss").glob("*/manifest.json")):
        inhalt = json.loads(m.read_text())
        for datei, hash_soll in inhalt["belege"].items():
            p = ordner / datei
            if not p.exists():
                print(f"FEHLER  Jahr {inhalt['jahr']} gesperrt, Beleg gelöscht: {datei}")
                probleme += 1
            elif sha256(p) != hash_soll:
                print(f"FEHLER  Jahr {inhalt['jahr']} gesperrt, Beleg verändert: {datei}")
                probleme += 1
        if inhalt.get("journal"):
            for datei, hash_soll in inhalt["journal"].items():
                p = ordner / datei
                if p.exists() and sha256(p) != hash_soll:
                    print(f"FEHLER  Jahr {inhalt['jahr']} gesperrt, Journal verändert: {datei} "
                          f"(Korrekturen gehören als Buchung ins neue Jahr)")
                    probleme += 1

    print()
    if ungeklaert:
        print(f"{len(ungeklaert)} ungeklärte Buchungen (Flag !):")
        for t in ungeklaert:
            betrag = max((abs(p.units.number) for p in t.postings if p.units), default=0)
            print(f"  {t.date}  {betrag:>10.2f}  {t.narration[:70]}")
    print(f"{len(ohne_beleg)} Buchungen ohne Beleg" + (" (Liste mit --offen)" if ohne_beleg and not args.offen else ""))
    if args.offen:
        for t in ohne_beleg:
            betrag = max((abs(p.units.number) for p in t.postings if p.units), default=0)
            print(f"  {t.date}  {betrag:>10.2f}  {t.narration[:70]}")
    print("OK" if probleme == 0 else f"{probleme} Fehler")
    return 1 if probleme else 0


# --- jahresrechnung ------------------------------------------------------

def salden(eintraege, bis, von=None):
    s = defaultdict(Decimal)
    for t in buchungen(eintraege):
        if t.date > bis or (von and t.date < von):
            continue
        for p in t.postings:
            s[p.account] += p.units.number
    return s


def kontonamen(eintraege):
    def lesbar(konto):
        teil = konto.split(":")[-1]
        return teil.split("-", 1)[-1].replace("-", " ") if "-" in teil else teil
    return {e.account: e.meta.get("name", lesbar(e.account)) for e in eintraege if isinstance(e, data.Open)}


def chf(x):
    x = x.quantize(RAPPEN)
    s = f"{abs(x):,.2f}".replace(",", "'")
    return f"-{s}" if x < 0 else s


def cmd_jahresrechnung(args):
    ordner = Path.cwd()
    eintraege, fehler, optionen = laden(ordner)
    if fehler:
        print("Journal hat Fehler, zuerst `buechli pruefen` laufen lassen.", file=sys.stderr)
        return 1
    j = args.jahr
    namen = kontonamen(eintraege)
    bilanz = salden(eintraege, date(j, 12, 31))
    erfolg = salden(eintraege, date(j, 12, 31), date(j, 1, 1))

    def nr(k):
        return k.split(":")[-1].split("-")[0]

    gewinn = -sum(v for k, v in erfolg.items() if k.startswith(("Ertrag", "Aufwand")))

    # Bilanz nach Saldo-Seite: Forderungen an Gesellschafter (Fremdkapital-Konto mit Soll-Saldo)
    # stehen bei den Aktiven, wie es OR 959a verlangt.
    aktiven, passiven = [], []
    for k, v in sorted(bilanz.items(), key=lambda kv: nr(kv[0])):
        if v.quantize(RAPPEN) == 0 or k.startswith(("Ertrag", "Aufwand")):
            continue
        if k.startswith("Aktiven") or (k.startswith("Fremdkapital") and v > 0):
            aktiven.append((k, v))
        else:
            passiven.append((k, -v))
    passiven.append(("Eigenkapital:Jahresergebnis", gewinn))

    titel = optionen.get("title", "")
    zeilen = [f"# Jahresrechnung {j}", "", f"**{titel}**", "", f"## Bilanz per 31.12.{j}", ""]
    for seite, posten in (("Aktiven", aktiven), ("Passiven", passiven)):
        zeilen += [f"| {seite} | | CHF |", "|---|---|---:|"]
        for k, v in posten:
            zeilen.append(f"| {'' if k == 'Eigenkapital:Jahresergebnis' else nr(k)} | {namen.get(k, 'Jahresergebnis')} | {chf(v)} |")
        zeilen += [f"| | **Total {seite}** | **{chf(sum(v for _, v in posten))}** |", ""]
    diff = sum(v for _, v in aktiven) - sum(v for _, v in passiven)

    zeilen += [f"## Erfolgsrechnung {j}", "", "| | | CHF |", "|---|---|---:|"]
    for k, v in sorted(erfolg.items(), key=lambda kv: nr(kv[0])):
        if k.startswith(("Ertrag", "Aufwand")) and v.quantize(RAPPEN) != 0:
            zeilen.append(f"| {nr(k)} | {namen.get(k, k)} | {chf(-v)} |")
    zeilen += [f"| | **{'Jahresgewinn' if gewinn >= 0 else 'Jahresverlust'}** | **{chf(gewinn)}** |", ""]
    if abs(diff) >= RAPPEN:
        zeilen += [f"> Achtung: Aktiven und Passiven weichen um CHF {chf(diff)} ab.", ""]

    text = "\n".join(zeilen)
    ziel = ordner / "abschluss" / str(j) / f"jahresrechnung-{j}.md"
    ziel.parent.mkdir(parents=True, exist_ok=True)
    ziel.write_text(text)
    print(text)
    print(f"\nGespeichert: {ziel.relative_to(ordner)}")
    return 0


# --- sperren -------------------------------------------------------------

def cmd_sperren(args):
    """Schliesst ein Jahr nach GeBüV ab: Hash jeder Beleg- und Journaldatei, git-Commit und Tag."""
    ordner = Path.cwd()
    j = args.jahr
    if cmd_pruefen(argparse.Namespace(jahr=j, offen=False)) != 0:
        print("\nJahr wird nicht gesperrt, solange das Journal Fehler hat.", file=sys.stderr)
        return 1
    ziel = manifest_pfad(ordner, j)
    if ziel.exists():
        print(f"Jahr {j} ist schon gesperrt ({ziel.relative_to(ordner)}).", file=sys.stderr)
        return 1
    belege = sorted(p for p in (ordner / "belege" / str(j)).rglob("*") if p.is_file() and not p.name.startswith("."))
    auszuege = sorted(p for p in (ordner / "auszuege" / str(j)).rglob("*") if p.is_file() and not p.name.startswith("."))
    journal = [ordner / "journal" / f"{j}.beancount"]
    inhalt = {
        "jahr": j,
        "gesperrt_am": date.today().isoformat(),
        "belege": {str(p.relative_to(ordner)): sha256(p) for p in belege + auszuege},
        "journal": {str(p.relative_to(ordner)): sha256(p) for p in journal if p.exists()},
    }
    ziel.parent.mkdir(parents=True, exist_ok=True)
    ziel.write_text(json.dumps(inhalt, indent=2, ensure_ascii=False) + "\n")
    subprocess.run(["git", "add", "-A"], cwd=ordner, check=True)
    subprocess.run(["git", "commit", "-q", "-m", f"Abschluss {j}: Jahr gesperrt"], cwd=ordner, check=True)
    subprocess.run(["git", "tag", "-a", f"abschluss-{j}", "-m", f"Abschluss {j}"], cwd=ordner, check=True)
    print(f"Jahr {j} gesperrt: {len(inhalt['belege'])} Dateien gehasht, Tag abschluss-{j} gesetzt.")
    return 0


# --- import --------------------------------------------------------------

def cmd_import(args):
    from buechli import importe

    ordner = Path.cwd()
    eintraege, fehler, _ = laden(ordner)
    if fehler:
        print("Journal hat Fehler, zuerst `buechli pruefen` laufen lassen.", file=sys.stderr)
        return 1
    auszug = importe.lies(args.datei)
    if args.jahr:
        auszug.bewegungen = [b for b in auszug.bewegungen if b.datum.year == args.jahr]
    if not auszug.bewegungen:
        print("Keine Bewegungen in der Datei (oder im gewählten Jahr).")
        return 0
    try:
        konto = importe.finde_konto(eintraege, auszug)
    except LookupError as e:
        print(e, file=sys.stderr)
        return 1
    ab, zuschlag_konto = importe.abgleichen(eintraege, auszug, konto)

    print(f"{Path(args.datei).name}: {auszug.format}, {len(auszug.bewegungen)} Bewegungen "
          f"vom {ab.von:%d.%m.%Y} bis {ab.bis:%d.%m.%Y} auf {konto}")
    print(f"  {len(ab.gebucht)} schon gebucht")
    sicher = sum(1 for v in ab.neu if v.sicher)
    print(f"  {len(ab.neu)} neu: {sicher} sicher kontiert (*), {len(ab.neu) - sicher} bitte prüfen (!)")
    if ab.nur_im_journal:
        print(f"  {len(ab.nur_im_journal)} Buchungen im Journal, die im Auszug fehlen:")
        for t in ab.nur_im_journal:
            s = sum(p.units.number for p in t.postings if p.account == konto)
            print(f"    {t.date}  {s:>10}  {t.narration[:60]}")

    if auszug.schlusssaldo:
        d, soll = auszug.schlusssaldo
        ist = salden(eintraege, d)[konto]
        offen = sum(v.bewegung.betrag for v in ab.neu if v.bewegung.datum <= d)
        status = "stimmt" if ist + offen == soll else f"weicht ab (Journal {ist}, mit Vorschlägen {ist + offen})"
        print(f"  Schlusssaldo laut Bank per {d:%d.%m.%Y}: {soll} CHF, {status}")

    if ab.neu:
        ziel = ordner / "eingang" / f"vorschlag-{Path(args.datei).stem}.beancount"
        ziel.parent.mkdir(exist_ok=True)
        ziel.write_text(f"; Vorschläge aus {Path(args.datei).name}, erstellt {date.today():%d.%m.%Y}\n"
                        f"; * = nach Regel oder Gedächtnis kontiert, ! = bitte prüfen. Nach dem Prüfen ins Journal verschieben.\n\n"
                        + importe.als_beancount(ab, zuschlag_konto, Path(args.datei).name))
        print(f"\nVorschläge: {ziel.relative_to(ordner)}")
    return 0


# --- ansehen -------------------------------------------------------------

def werkzeug(name):
    """Beancount-Programme aus derselben Umgebung wie buechli, auch wenn sie nicht im PATH liegen."""
    neben = Path(sys.executable).parent / name
    return str(neben) if neben.exists() else name


def cmd_ansehen(args):
    return subprocess.call([werkzeug("fava"), "--port", str(args.port), HAUPTDATEI])


def cmd_abfrage(args):
    zusatz = ["-f", "csv"] if args.csv else []
    return subprocess.call([werkzeug("bean-query"), "-q", *zusatz, HAUPTDATEI, args.sql])


def main():
    p = argparse.ArgumentParser(prog="buechli", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="befehl", required=True)
    s = sub.add_parser("pruefen", help="Journal prüfen")
    s.add_argument("jahr", type=int, nargs="?")
    s.add_argument("--offen", action="store_true", help="Buchungen ohne Beleg auflisten")
    s.set_defaults(f=cmd_pruefen)
    s = sub.add_parser("jahresrechnung", help="Bilanz und Erfolgsrechnung")
    s.add_argument("jahr", type=int)
    s.set_defaults(f=cmd_jahresrechnung)
    s = sub.add_parser("sperren", help="Jahr abschliessen (GeBüV)")
    s.add_argument("jahr", type=int)
    s.set_defaults(f=cmd_sperren)
    s = sub.add_parser("ansehen", help="Fava starten")
    s.add_argument("--port", type=int, default=5000)
    s.set_defaults(f=cmd_ansehen)
    s = sub.add_parser("import", help="Bank-/Kartenauszug abgleichen und Buchungen vorschlagen")
    s.add_argument("datei")
    s.add_argument("--jahr", type=int, help="nur Bewegungen dieses Jahres")
    s.set_defaults(f=cmd_import)
    s = sub.add_parser("abfrage", help="BQL-Abfrage, z.B. Salden")
    s.add_argument("sql")
    s.add_argument("--csv", action="store_true")
    s.set_defaults(f=cmd_abfrage)
    a = p.parse_args()
    sys.exit(a.f(a))
