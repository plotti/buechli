"""Kommandozeile von buechli. Die Skills rufen diese Befehle auf.

    buechli pruefen [JAHR]        Journal prüfen: Syntax, Salden, Belege, gesperrte Jahre
    buechli jahresrechnung JAHR   Bilanz und Erfolgsrechnung als Markdown
    buechli sperren JAHR          Jahr abschliessen: Hash-Liste der Belege + git-Tag
    buechli import DATEI          Auszug (PostFinance-CSV, camt.053) abgleichen, Buchungen vorschlagen
    buechli rechnung DATEI        QR-Rechnung aus einer TOML-Datei erstellen und verbuchen (--vorschau)
    buechli offerte neu|liste|annehmen|ablehnen|verrechnen   Offerten, in Rechnung umwandeln
    buechli wiederkehrend         fällige wiederkehrende Rechnungen anzeigen (--erstellen)
    buechli offen                 offene Rechnungen, Mahnstufe, was mahnbar ist
    buechli mahnung NUMMER        Mahnung mit QR-Zahlteil erstellen (Gebühr wird verbucht)
    buechli versand NUMMER        Rechnung/Mahnung mailen: --eml (Entwurf), --gmail (JSON), --smtp --senden
    buechli mail anmelden|suchen|label   Belege aus Gmail holen und zuordnen
    buechli zuordnen              Belege aus eingang/belege/ automatisch den Buchungen zuordnen
    buechli telegram              Telegram-Bot: Belege einwerfen, Stand abfragen, Fragen stellen
    buechli kurs WAEHRUNG [DATUM] Monatsmittelkurs des BAZG (wird in journal/kurse.beancount festgehalten)
    buechli paket JAHR            Abschlusspaket für Treuhänder: PDF, Excel, Belege als ZIP
    buechli ansehen               Fava im Browser starten
    buechli abfrage "SQL"         Abfrage ans Journal (bean-query), z.B. Salden

Alle Befehle laufen im Firmenordner (dort, wo main.beancount liegt).
"""

import argparse
import json
import subprocess
import sys
from datetime import date
from pathlib import Path

from buechli.journal import (HAUPTDATEI, RAPPEN, JournalFehler, belege_von, buchungen, chf, jahresrechnung,
                             kontonummer, laden, laden_ohne_fehler, salden, sha256)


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

def jahresrechnung_markdown(jr):
    zeilen = [f"# Jahresrechnung {jr.jahr}", "", f"**{jr.titel}**", "", f"## Bilanz per 31.12.{jr.jahr}", ""]
    for seite, posten in (("Aktiven", jr.aktiven), ("Passiven", jr.passiven)):
        zeilen += [f"| {seite} | | CHF |", "|---|---|---:|"]
        for k, name, v in posten:
            zeilen.append(f"| {kontonummer(k) if k else ''} | {name} | {chf(v)} |")
        zeilen += [f"| | **Total {seite}** | **{chf(sum(v for _, _, v in posten))}** |", ""]
    zeilen += [f"## Erfolgsrechnung {jr.jahr}", "", "| | | CHF |", "|---|---|---:|"]
    for k, name, v in jr.erfolg:
        zeilen.append(f"| {kontonummer(k)} | {name} | {chf(v)} |")
    zeilen += [f"| | **{'Jahresgewinn' if jr.gewinn >= 0 else 'Jahresverlust'}** | **{chf(jr.gewinn)}** |", ""]
    if abs(jr.differenz) >= RAPPEN:
        zeilen += [f"> Achtung: Aktiven und Passiven weichen um CHF {chf(jr.differenz)} ab.", ""]
    return "\n".join(zeilen)


def cmd_jahresrechnung(args):
    ordner = Path.cwd()
    eintraege, optionen = laden_ohne_fehler(ordner)
    j = args.jahr
    text = jahresrechnung_markdown(jahresrechnung(eintraege, optionen, j))
    ziel = ordner / "abschluss" / str(j) / f"jahresrechnung-{j}.md"
    ziel.parent.mkdir(parents=True, exist_ok=True)
    # Einen von Hand ergänzten Anhang behalten
    if ziel.exists() and "## Anhang" in ziel.read_text():
        text += "\n" + ziel.read_text()[ziel.read_text().index("## Anhang"):]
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
    offene, konten = None, None
    if (ordner / "firma.toml").exists():
        from buechli import firma as firma_mod
        from buechli import rechnungen
        f = firma_mod.lade_firma(ordner)
        offene, konten = rechnungen.offene_posten(ordner, eintraege, f), f["konten"]
    ab, zuschlag_konto = importe.abgleichen(eintraege, auszug, konto, offene, konten)

    print(f"{Path(args.datei).name}: {auszug.format}, {len(auszug.bewegungen)} Bewegungen "
          f"vom {ab.von:%d.%m.%Y} bis {ab.bis:%d.%m.%Y} auf {konto}")
    print(f"  {len(ab.gebucht)} schon gebucht")
    sicher = sum(1 for v in ab.neu if v.sicher)
    zahlungen = [v for v in ab.neu if v.rechnung]
    if zahlungen:
        print(f"  {len(zahlungen)} Zahlungseingänge offenen Rechnungen zugeordnet: "
              + ", ".join(v.rechnung for v in zahlungen))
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


# --- rechnungen ------------------------------------------------------------

def _firma(ordner):
    from buechli.firma import lade_firma
    return lade_firma(ordner)


def cmd_rechnung(args):
    from buechli import rechnungen

    ordner = Path.cwd()
    eintraege, _ = laden_ohne_fehler(ordner)
    for e in rechnungen.erstelle_aus_datei(ordner, eintraege, _firma(ordner), args.datei, vorschau=args.vorschau):
        betrag = f"{e.waehrung} {chf(e.total)}" + (f" = CHF {chf(e.total_chf)}" if e.waehrung != "CHF" else "")
        print(f"{e.nummer}  {e.kunde:<25} {betrag:>14}  {e.pdf.relative_to(ordner)}"
              + (f"  ({e.hinweis})" if e.hinweis else ""))
    if not args.vorschau:
        print("Verbucht. Nicht vergessen: PDF verschicken und committen.")
    return 0


def cmd_offerte(args):
    from buechli import offerten

    ordner = Path.cwd()
    firma = _firma(ordner)
    if args.aktion == "neu":
        if not args.ziel:
            print("Datei fehlt: buechli offerte neu eingang/offerte-<kunde>.toml", file=sys.stderr)
            return 1
        o = offerten.erstelle(ordner, firma, args.ziel, vorschau=args.vorschau)
        print(f"{o['nummer']}  {o['name']:<28} {o['waehrung']} {chf(o['total']):>10}  gültig bis "
              f"{o['gueltig_bis']:%d.%m.%Y}  {o['pdf'].relative_to(ordner)}" + ("  (Vorschau)" if args.vorschau else ""))
        return 0
    if args.aktion == "liste":
        liste = offerten.alle(ordner)
        if not liste:
            print("Noch keine Offerten.")
            return 0
        heute = date.today()
        for o in liste:
            stand = o["status"]
            if stand == "offen" and o["gueltig_bis"] and o["gueltig_bis"] < heute:
                stand = "offen, abgelaufen"
            if o["rechnung"]:
                stand += f" → {o['rechnung']}"
            print(f"{o['nummer']:<13} {o['kunde']:<24} {o['waehrung']} {chf(o['total']):>10}  {stand}")
        return 0
    if not args.ziel:
        print("Offertnummer fehlt, z.B. buechli offerte " + args.aktion + " O-2026-001", file=sys.stderr)
        return 1
    if args.aktion in ("annehmen", "ablehnen"):
        offerten.setze_status(ordner, args.ziel, "angenommen" if args.aktion == "annehmen" else "abgelehnt")
        print(f"Offerte {args.ziel}: {'angenommen' if args.aktion == 'annehmen' else 'abgelehnt'}.")
        return 0
    eintraege, _ = laden_ohne_fehler(ordner)
    d = date.fromisoformat(args.datum) if args.datum else None
    e = offerten.verrechnen(ordner, eintraege, firma, args.ziel, d, vorschau=args.vorschau)
    print(f"{'Vorschau' if args.vorschau else 'Rechnung'} {e.nummer} aus Offerte {args.ziel}: "
          f"{e.waehrung} {chf(e.total)}  {e.pdf.relative_to(ordner)}")
    if not args.vorschau:
        print("Verbucht. Verschicken mit: buechli versand " + e.nummer)
    return 0


def cmd_wiederkehrend(args):
    from buechli import rechnungen

    ordner = Path.cwd()
    eintraege, _ = laden_ohne_fehler(ordner)
    bis = date.fromisoformat(args.bis) if args.bis else date.today()
    faellig = rechnungen.faellige_wiederkehrende(ordner, eintraege, bis)
    if not faellig:
        print(f"Keine wiederkehrenden Rechnungen fällig bis {bis:%d.%m.%Y}.")
        return 0
    if not args.erstellen:
        print(f"Fällig bis {bis:%d.%m.%Y}:")
        for name, _, kuerzel, d, _, lesbar in faellig:
            print(f"  {d:%d.%m.%Y}  {name:<20} {kuerzel:<25} {lesbar}")
        print("Mit --erstellen werden sie erstellt und verbucht.")
        return 0
    for e in rechnungen.erstelle_wiederkehrende(ordner, eintraege, _firma(ordner), bis):
        print(f"{e.nummer}  {e.kunde:<25} {e.waehrung} {chf(e.total):>10}  {e.pdf.relative_to(ordner)}")
    return 0


def cmd_offen(args):
    from buechli import rechnungen

    ordner = Path.cwd()
    eintraege, _ = laden_ohne_fehler(ordner)
    firma = _firma(ordner)
    posten = rechnungen.offene_posten(ordner, eintraege, firma)
    if not posten:
        print("Keine offenen Rechnungen.")
        return 0
    heute = date.today()
    from buechli.versand import versendet
    gesendet = versendet(ordner)
    print(f"{'Rechnung':<13} {'Kunde':<28} {'fällig':>10} {'offen CHF':>11}  Stand")
    for op in posten:
        tage = (heute - op.faellig).days
        stand = f"{tage} Tage überfällig" if tage > 0 else "nicht fällig"
        if op.mahnstufe:
            stand += f", {op.mahnstufe}. Mahnung am {op.letzte_mahnung:%d.%m.%Y}"
        if (op.nummer, "rechnung") not in gesendet:
            stand += ", nicht verschickt"
        if rechnungen.mahnbar(op, firma, heute):
            stand += "  → mahnbar"
        print(f"{op.nummer:<13} {op.name[:28]:<28} {op.faellig:%d.%m.%Y} {chf(op.offen):>11}  {stand}")
    print(f"{'':<13} {'Total':<28} {'':>10} {chf(sum(op.offen for op in posten)):>11}")
    return 0


def cmd_mahnung(args):
    from buechli import rechnungen

    ordner = Path.cwd()
    eintraege, _ = laden_ohne_fehler(ordner)
    stufe, pfad, total, op = rechnungen.mahne(ordner, eintraege, _firma(ordner), args.nummer, trotzdem=args.trotzdem)
    print(f"{stufe}. Mahnung für {op.nummer} ({op.name}), zu bezahlen {op.waehrung} {chf(total)}: "
          f"{pfad.relative_to(ordner)}")
    return 0


def cmd_versand(args):
    from buechli import versand

    ordner = Path.cwd()
    eintraege, _ = laden_ohne_fehler(ordner)
    firma = _firma(ordner)
    if args.erledigt:
        m = versand.baue_mail(ordner, eintraege, firma, args.nummer, args.mahnung, args.an)
        versand.protokolliere(ordner, m, args.erledigt, args.kennung or "")
        print(f"Festgehalten: {m.nummer} ({m.art}) an {m.an} über {args.erledigt}.")
        return 0
    m = versand.baue_mail(ordner, eintraege, firma, args.nummer, args.mahnung, args.an)
    if args.gmail:
        print(json.dumps(versand.gmail_json(m), ensure_ascii=False))
        return 0
    print(f"An:      {m.an}" + (f"   (Kopie an {m.kopie})" if m.kopie else ""))
    print(f"Betreff: {m.betreff}")
    print(f"Anhang:  {m.anhang.relative_to(ordner)} ({m.anhang.stat().st_size // 1024} KB)")
    print()
    print(m.text)
    frueher = versand.versendet(ordner).get((m.nummer, m.art))
    if frueher:
        print(f"\nAchtung: schon verschickt am {frueher['zeit']} an {frueher['an']} ({frueher['kanal']}).")
    if args.eml:
        ziel = versand.schreibe_eml(ordner, m, firma)
        print(f"\nEntwurf: {ziel.relative_to(ordner)}  (öffnen mit: open {ziel.relative_to(ordner)})")
        print(f"Nach dem Senden: buechli versand {m.nummer}{' --mahnung' if args.mahnung else ''} --erledigt mail")
    elif args.smtp:
        if not args.senden:
            print("\nNoch nicht gesendet. Mit --senden wirklich verschicken.")
            return 0
        kennung = versand.sende_smtp(m, firma)
        versand.protokolliere(ordner, m, "smtp", kennung)
        print(f"\nGesendet und festgehalten ({kennung}).")
    return 0


def cmd_telegram(args):
    from buechli import telegram

    try:
        telegram.laufen(Path.cwd())
    except KeyboardInterrupt:
        print("\nBot angehalten.")
    return 0


def cmd_zuordnen(args):
    from buechli import zuordnen

    ordner = Path.cwd()
    eintraege, _ = laden_ohne_fehler(ordner)
    ergebnisse = zuordnen.zuordnen(ordner, eintraege, ausfuehren=not args.trocken)
    text = zuordnen.zusammenfassung(ordner, ergebnisse)
    if not text:
        print("Der Eingang ist leer.")
        return 0
    print(text)
    if args.trocken:
        print("\n(Probelauf, nichts geändert)")
        return 0
    if any(e.status == "zugeordnet" for e in ergebnisse):
        _, fehler, _ = laden(ordner)
        if fehler:
            print("\nACHTUNG: Journal nach dem Zuordnen fehlerhaft:", fehler[0].message, file=sys.stderr)
            return 1
    if args.melden:
        from buechli import telegram
        from buechli.firma import lade_firma
        api = telegram.Api(telegram.token())
        for chat in lade_firma(ordner).get("telegram", {}).get("erlaubt", []):
            api.senden(chat, "Eingang verarbeitet:\n" + text)
    return 0


def cmd_mail(args):
    from buechli import mail, zuordnen

    ordner = Path.cwd()
    if args.aktion == "anmelden":
        if not args.client:
            print("Für die Anmeldung braucht es die Zugangsdatei des Google-Projekts (OAuth-Client, Typ Desktop):\n"
                  "console.cloud.google.com → APIs & Dienste → Anmeldedaten → Client → JSON herunterladen.\n"
                  "Dann: buechli mail anmelden --client ~/Downloads/client_secret_….json", file=sys.stderr)
            return 1
        print(mail.anmelden(args.client, args.konto, args.github))
        return 0
    eintraege, _ = laden_ohne_fehler(ordner)
    if args.aktion == "suchen":
        ergebnisse, geprueft = mail.suchen(ordner, eintraege, args.jahr, args.max, tage=args.tage)
        zugeordnet = [e for e in ergebnisse if e.status == "zugeordnet"]
        text = zuordnen.zusammenfassung(ordner, zugeordnet)
        print(f"{geprueft} Buchungen ohne Beleg im Postfach gesucht, {len(zugeordnet)} Belege gefunden und zugeordnet.")
    else:
        neu = mail.label_holen(ordner, args.label)
        print(f"{len(neu)} neue PDFs aus dem Label «{args.label}» im Eingang.")
        eintraege, _ = laden_ohne_fehler(ordner)
        ergebnisse = zuordnen.zuordnen(ordner, eintraege) if neu else []
        text = zuordnen.zusammenfassung(ordner, ergebnisse)
    if text:
        print(text)
        if args.melden:
            from buechli import telegram
            from buechli.firma import lade_firma
            api = telegram.Api(telegram.token())
            for chat in lade_firma(ordner).get("telegram", {}).get("erlaubt", []):
                api.senden(chat, "📧 Belege aus dem Postfach:\n" + text)
    return 0


def cmd_stand(args):
    """Kurzer Stand als JSON (für Telegram-Worker und andere Anzeigen)."""
    from beancount.core import data as bdata

    from buechli.journal import kontonamen

    ordner = Path.cwd()
    eintraege, optionen = laden_ohne_fehler(ordner)
    namen = kontonamen(eintraege)
    heute = date.today()
    alle = list(buchungen(eintraege))
    letzte = max((t.date for t in alle), default=None)
    s = salden(eintraege, heute)
    konten = [e.account for e in eintraege if isinstance(e, bdata.Open) and ("iban" in e.meta or "karte" in e.meta)]
    gesellschafter = [e.account for e in eintraege if isinstance(e, bdata.Open)
                      and kontonummer(e.account) in ("2090", "2091", "1140", "2160")]
    jahr = letzte.year if letzte else heute.year
    ohne = [t for t in buchungen(eintraege, jahr) if not belege_von(t) and not t.meta.get("beleg-nr")
            and "Saldovortrag" not in (t.narration or "")]
    ohne.sort(key=lambda t: -max(abs(p.units.number) for p in t.postings))

    def betrag(t):
        return float(max(abs(p.units.number) for p in t.postings))

    offen = []
    if (ordner / "firma.toml").exists():
        from buechli.firma import lade_firma
        from buechli.rechnungen import offene_posten
        offen = [{"nummer": o.nummer, "kunde": o.name, "offen": float(o.offen), "faellig": o.faellig.isoformat(),
                  "mahnstufe": o.mahnstufe} for o in offene_posten(ordner, eintraege, lade_firma(ordner))]
    stand = {
        "firma": optionen.get("title", ""),
        "letzte_buchung": letzte.isoformat() if letzte else None,
        "saldo": [{"konto": kontonummer(k), "name": namen.get(k, k), "betrag": float(s.get(k, 0))}
                  for k in konten + gesellschafter],
        "offen": offen,
        "ohne_beleg": {"jahr": jahr, "anzahl": len(ohne),
                       "groesste": [{"datum": t.date.isoformat(), "text": t.narration[:60], "betrag": betrag(t)}
                                    for t in ohne[:10]]},
    }
    print(json.dumps(stand, ensure_ascii=False, indent=1))
    return 0


def cmd_kurs(args):
    from buechli import kurse

    datum = date.fromisoformat(args.datum) if args.datum else date.today()
    k, quelle, hinweis = kurse.kurs(Path.cwd(), args.waehrung, datum)
    print(f"1 {args.waehrung.upper()} = {k.normalize():f} CHF ({quelle})")
    if args.betrag:
        print(f"{args.waehrung.upper()} {args.betrag} = CHF {chf(kurse.umrechnen(args.betrag, k))}")
    if hinweis:
        print(f"Hinweis: {hinweis}")
    return 0


def cmd_paket(args):
    from buechli.paket import erstelle_paket

    ordner = Path.cwd()
    ziel, jr, offene, ohne_beleg, dateien = erstelle_paket(ordner, args.jahr)
    print(f"Abschlusspaket {args.jahr}: {ziel.relative_to(ordner)}/")
    for p in sorted(ziel.iterdir()):
        print(f"  {p.name:<28} {p.stat().st_size / 1024:>8.0f} KB")
    print(f"Bilanzsumme CHF {chf(jr.total_aktiven)}, {'Gewinn' if jr.gewinn >= 0 else 'Verlust'} CHF {chf(jr.gewinn)}, "
          f"{offene} offene Debitoren, {ohne_beleg} Buchungen ohne Beleg, {dateien} Dateien im ZIP")
    if abs(jr.differenz) >= RAPPEN:
        print(f"Achtung: Aktiven und Passiven weichen um CHF {chf(jr.differenz)} ab.")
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
    s = sub.add_parser("rechnung", help="QR-Rechnung erstellen und verbuchen")
    s.add_argument("datei", help="TOML-Datei mit kunde, titel, [[position]]")
    s.add_argument("--vorschau", action="store_true", help="nur PDF nach eingang/, nichts buchen")
    s.set_defaults(f=cmd_rechnung)
    s = sub.add_parser("offerte", help="Offerten: neu, liste, annehmen, ablehnen, verrechnen")
    s.add_argument("aktion", choices=["neu", "liste", "annehmen", "ablehnen", "verrechnen"])
    s.add_argument("ziel", nargs="?", help="neu: TOML-Datei; sonst Offertnummer")
    s.add_argument("--vorschau", action="store_true", help="nur PDF nach eingang/, nichts speichern oder buchen")
    s.add_argument("--datum", help="verrechnen: Rechnungsdatum JJJJ-MM-TT, Standard heute")
    s.set_defaults(f=cmd_offerte)
    s = sub.add_parser("wiederkehrend", help="fällige wiederkehrende Rechnungen")
    s.add_argument("--bis", help="Stichtag JJJJ-MM-TT, Standard heute")
    s.add_argument("--erstellen", action="store_true")
    s.set_defaults(f=cmd_wiederkehrend)
    s = sub.add_parser("offen", help="offene Rechnungen")
    s.set_defaults(f=cmd_offen)
    s = sub.add_parser("mahnung", help="Mahnung erstellen")
    s.add_argument("nummer")
    s.add_argument("--trotzdem", action="store_true", help="auch wenn noch nicht mahnbar")
    s.set_defaults(f=cmd_mahnung)
    s = sub.add_parser("versand", help="Rechnung oder Mahnung per E-Mail")
    s.add_argument("nummer")
    s.add_argument("--mahnung", action="store_true", help="die letzte Mahnung statt der Rechnung")
    s.add_argument("--an", help="andere Empfängeradresse als in kunden.toml")
    weg = s.add_mutually_exclusive_group()
    weg.add_argument("--eml", action="store_true", help="Entwurf als .eml für Apple Mail/Outlook")
    weg.add_argument("--gmail", action="store_true", help="JSON mit Anhang für den Gmail-Connector")
    weg.add_argument("--smtp", action="store_true", help="über SMTP aus firma.toml")
    weg.add_argument("--erledigt", metavar="KANAL", help="Versand festhalten, z.B. --erledigt gmail")
    s.add_argument("--senden", action="store_true", help="mit --smtp: wirklich senden")
    s.add_argument("--kennung", help="mit --erledigt: Message-ID o.ä.")
    s.set_defaults(f=cmd_versand)
    s = sub.add_parser("zuordnen", help="Belege aus eingang/belege/ den Buchungen zuordnen")
    s.add_argument("--trocken", action="store_true", help="nur anzeigen, nichts ändern")
    s.add_argument("--melden", action="store_true", help="Ergebnis per Telegram an die erlaubten Chats")
    s.set_defaults(f=cmd_zuordnen)
    s = sub.add_parser("mail", help="Belege aus Gmail holen (anmelden, suchen, label)")
    s.add_argument("aktion", choices=["anmelden", "suchen", "label"])
    s.add_argument("--client", help="anmelden: OAuth-Zugangsdatei (JSON) des Google-Projekts")
    s.add_argument("--konto", default="firma", help="anmelden: Name des Postfachs, z.B. firma oder privat")
    s.add_argument("--github", help="anmelden: Zugang auch als Secret in dieses Repo (OWNER/REPO)")
    s.add_argument("--jahr", type=int, help="suchen: nur Buchungen dieses Jahres")
    s.add_argument("--max", type=int, default=40, help="suchen: höchstens so viele Buchungen (grösste zuerst)")
    s.add_argument("--tage", type=int, help="suchen: nur Buchungen der letzten N Tage")
    s.add_argument("--label", default="Belege", help="label: Gmail-Label mit weitergeleiteten Rechnungen")
    s.add_argument("--melden", action="store_true", help="Ergebnis per Telegram melden")
    s.set_defaults(f=cmd_mail)
    s = sub.add_parser("stand", help="Kurzer Stand als JSON (Saldo, offene Rechnungen, fehlende Belege)")
    s.set_defaults(f=cmd_stand)
    s = sub.add_parser("telegram", help="Telegram-Bot starten")
    s.set_defaults(f=cmd_telegram)
    s = sub.add_parser("kurs", help="Monatsmittelkurs BAZG")
    s.add_argument("waehrung")
    s.add_argument("datum", nargs="?")
    s.add_argument("betrag", nargs="?")
    s.set_defaults(f=cmd_kurs)
    s = sub.add_parser("paket", help="Abschlusspaket für Treuhänder")
    s.add_argument("jahr", type=int)
    s.set_defaults(f=cmd_paket)
    s = sub.add_parser("abfrage", help="BQL-Abfrage, z.B. Salden")
    s.add_argument("sql")
    s.add_argument("--csv", action="store_true")
    s.set_defaults(f=cmd_abfrage)
    a = p.parse_args()
    try:
        sys.exit(a.f(a))
    except JournalFehler as e:
        print(e, file=sys.stderr)
        sys.exit(1)
