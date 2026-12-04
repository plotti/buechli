---
name: buechli-rechnungen
description: Offerten und QR-Rechnungen mit buechli schreiben, Offerten in Rechnungen umwandeln, verbuchen, per E-Mail verschicken und nachverfolgen - einzelne Rechnungen, Serienrechnungen (z.B. an alle Vereinsmitglieder), wiederkehrende Rechnungen (Miete, Abo, Wartung), offene Posten und Mahnungen. Verwenden bei "Rechnung schreiben/stellen", "Offerte in Rechnung umwandeln", "wer hat noch nicht bezahlt", "offene Rechnungen", "mahnen", "Mahnung", "Rechnung jeden Monat", "Mitgliederbeiträge verrechnen".
---

# Rechnungen

> **So arbeitest du:** Der Mensch tippt keine Befehle. Du führst `buechli …` und alles andere selbst aus und berichtest in normalen Worten, was passiert ist («Rechnung R-2026-014 an die Musterschule ist verbucht, CHF 600, fällig am 1. Januar»). Befehle, Dateipfade und Flags nennst du nur, wenn der Mensch danach fragt. Fehlt `buechli` (Befehl nicht gefunden), installierst du es selbst: `uv tool install -e <Ordner dieses Plugins>`.

Arbeitsordner ist der Firmenordner mit `main.beancount`. Voraussetzung: `firma.toml` (Absender, IBAN, Konten) und `kunden.toml`. Fehlt eins, zuerst mit dem Menschen ausfüllen (Vorlage in `vorlagen/firma/` des buechli-Plugins).

## Offerte schreiben

Offerten werden nicht gebucht, sie liegen unter `offerten/<JAHR>/` mit Status (offen, angenommen, abgelehnt, verrechnet).

1. **Kunde** wie bei der Rechnung (strukturierte Adresse in `kunden.toml`, mit `email`, wenn verschickt werden soll).
2. **Preise nie erfinden.** Steht in der `CLAUDE.md` der Firma, woher Preise und Leistungen kommen (z.B. Angebotsdateien), nur diese verwenden. Fehlt etwas, nachfragen.
3. **Entwurf** als `eingang/offerte-<kunde>.toml`:
   ```toml
   kunde = "beispiel-ag"
   titel = "Driftcart Action pur"
   gueltig_tage = 30                  # Standard aus firma.toml
   [details]                          # erscheint als Tabelle über den Positionen
   Datum = "Freitag, 15. Mai 2026, 16:30 bis 18:30"
   Ort = "bei euch vor Ort"
   Teilnehmende = "ca. 25 Personen"
   [[position]]
   text = "Teamevent: Driftcart Action vor Ort"
   beschreibung = "XL-Driftcarts, 2 Stunden, inkl. Auf- und Abbau, Instruktor"   # kleine Zeile darunter
   menge = 1
   einheit = "Pauschale"
   preis = 2900
   [[position]]
   text = "Transport und Logistik"
   preis = 0                          # erscheint als «inkl.»
   ```
4. `buechli offerte neu eingang/offerte-<kunde>.toml --vorschau`, dem Menschen zeigen, dann ohne `--vorschau` erstellen. Seite 2 enthält die Bedingungen aus `offerten/bedingungen.md` und ein Feld zum Unterschreiben.
5. Verschicken wie eine Rechnung: `buechli versand O-2026-001` (siehe «Verschicken»).
6. `buechli offerte liste` zeigt alle Offerten mit Status und Ablauf.

## Offerte in Rechnung umwandeln

- Sagt der Kunde zu: `buechli offerte annehmen <NUMMER>`.
- Nach dem Anlass (oder wann vereinbart): `buechli offerte verrechnen <NUMMER> [--datum JJJJ-MM-TT]`, vorher mit `--vorschau` zeigen. Die Rechnung übernimmt Titel und Positionen, trägt «Gemäss Offerte … vom …», wird verbucht und die Offerte steht danach auf «verrechnet». Haben sich Leistungen geändert (mehr Personen, Verlängerung), zuerst die Offerten-TOML anpassen oder statt dessen eine normale Rechnung schreiben.
- Absage: `buechli offerte ablehnen <NUMMER>`.

## Rechnung schreiben

1. **Kunde:** Steht er nicht in `kunden.toml`, nach Name, Strasse, Hausnummer, PLZ und Ort fragen und eintragen. Strasse und Hausnummer getrennt erfassen: QR-Rechnungen dürfen seit November 2025 nur noch strukturierte Adressen enthalten.
2. **Entwurf** als `eingang/rechnung-<kunde>.toml` schreiben:
   ```toml
   kunde = "primarschule-seen"
   datum = 2026-12-02                 # weglassen = heute
   titel = "Driftcart-Nachmittag Schulreise"
   waehrung = "CHF"                   # oder "EUR"
   [[position]]
   text = "Miete 6 Driftcarts, halber Tag"
   menge = 1
   preis = 450.00
   [[position]]
   text = "Betreuung vor Ort (Stunden)"
   menge = 2.5
   preis = 60.00
   konto = "Ertrag:3100-..."          # nur wenn nicht das Standardkonto aus firma.toml
   ```
   Preise und Texte nie erfinden. Was fehlt, fragst du nach. Frühere Rechnungen an denselben Kunden (`rechnungen/*/*.toml`) sind gute Vorlagen.
3. **Vorschau:** `buechli rechnung eingang/rechnung-<kunde>.toml --vorschau` legt ein PDF nach `eingang/`. Dem Menschen Positionen, Total und Fälligkeit zeigen und bestätigen lassen.
4. **Erstellen:** `buechli rechnung eingang/rechnung-<kunde>.toml`. Das vergibt die nächste Nummer, legt `rechnungen/<JAHR>/<NUMMER>.pdf` und `.toml` ab, bucht «Forderungen an Ertrag» mit QR-Referenz und Fälligkeit und löscht den Entwurf.
5. `buechli pruefen`, committen («Rechnung R-2026-007 an …»).
6. Verschicken: siehe unten.

## Verschicken

Eine Rechnung verlässt die Firma. Deshalb gilt: **erst zeigen, dann auf ein ausdrückliches OK warten, dann senden.** Ein OK gilt für die Rechnungen, die du gezeigt hast, nicht für spätere.

1. `buechli versand <NUMMER>` (bzw. `--mahnung` für die letzte Mahnung) zeigt Empfänger, Betreff, Text und Anhang. Fehlt die Adresse, nachfragen und in `kunden.toml` als `email` eintragen. Meldet der Befehl «schon verschickt», nicht noch einmal senden, ohne nachzufragen.
2. Dem Menschen zeigen und fragen, über welchen Weg:
   - **Gmail** (wenn der Gmail-Connector verfügbar ist): `buechli versand <NUMMER> --gmail` liefert JSON mit `to`, `bcc`, `subject`, `body` und dem PDF als Base64. Damit einen **Entwurf** anlegen (`create_draft`). Erst nach dem OK den Entwurf senden (`send_message` mit `draftId`). Danach `buechli versand <NUMMER> --erledigt gmail --kennung <message-id>`.
   - **Mail-Programm:** `buechli versand <NUMMER> --eml` legt einen Entwurf nach `eingang/`, `open eingang/mail-….eml` öffnet ihn in Apple Mail oder Outlook. Der Mensch sendet selbst und sagt Bescheid, dann `--erledigt mail`.
   - **SMTP** (wenn `[versand]` in `firma.toml` einen `smtp_host` hat): `buechli versand <NUMMER> --smtp --senden`. Protokolliert selbst.
3. Bei mehreren Rechnungen (Serie, wiederkehrend): die Liste mit Empfängern und Beträgen zeigen und ein OK für genau diese Liste einholen.
4. `buechli offen` zeigt «nicht verschickt» bei Rechnungen ohne Eintrag in `rechnungen/versand.tsv`.

Fremdwährung: Rechnungen in EUR werden zum Monatsmittelkurs des BAZG in CHF gebucht (`buechli kurs`). Den Originalbetrag hält die Buchung fest. Kommt die Zahlung, bucht der Import die Kursdifferenz separat.

## Serienrechnungen

Statt `kunde` entweder `kunden = ["a", "b"]` oder `segment = "verein"` (alle Kunden mit diesem `segment` in `kunden.toml`). Pro Kunde entsteht eine eigene Rechnung mit eigener Nummer. `{name}` im Titel wird durch den Kundennamen ersetzt. Vorher mit `--vorschau` die Liste zeigen.

## Wiederkehrende Rechnungen

Vorlage unter `rechnungen/wiederkehrend/<name>.toml` mit `intervall` (monatlich, quartalsweise, halbjaehrlich, jaehrlich), `start`, optional `ende` und `tag`. `{periode}` in Titel und Positionen wird zu «November 2026», «4. Quartal 2026» usw. Beispiel: `BEISPIEL.toml.txt` in der Vorlage.

- `buechli wiederkehrend` zeigt, was bis heute fällig und noch nicht erstellt ist.
- `buechli wiederkehrend --erstellen` erstellt und verbucht alles Fällige. Biete das zu Monatsbeginn an. Verpasste Perioden werden nachgeholt, deshalb die Liste vorher zeigen.

## Offene Posten und Zahlungen

- `buechli offen` listet offene Rechnungen mit Fälligkeit, Mahnstufe und «→ mahnbar».
- Zahlungen kommen über `buechli import` (Skill `buechli-import`). Eingänge werden über die QR-Referenz, die Rechnungsnummer im Text oder einen eindeutigen Betrag den Rechnungen zugeordnet. Teil- und Überzahlungen werden markiert.
- Zahlt ein Kunde bar oder per TWINT, die Zahlung von Hand buchen: Gegenkonto ist das Forderungskonto, mit `rechnung: "<NUMMER>"` als Metazeile. Sonst bleibt die Rechnung offen.
- Uneinbringlich: nach Rücksprache ausbuchen (Verluste aus Forderungen an Forderungen, mit `rechnung:`).

## Mahnen

1. `buechli offen`, die mahnbaren dem Menschen zeigen. Nachfragen, ob es Gründe gibt, nicht zu mahnen (Absprache, Reklamation).
2. `buechli mahnung <NUMMER>` erstellt die nächste Stufe (Zahlungserinnerung, 2. Mahnung, letzte Mahnung) als PDF mit QR-Zahlteil und neuer Frist. Mahngebühren aus `firma.toml` werden verbucht. Texte lassen sich pro Kundensegment in `firma.toml` anpassen.
3. `--trotzdem` nur, wenn der Mensch es ausdrücklich will.
4. Verschicken wie eine Rechnung, mit `buechli versand <NUMMER> --mahnung` (siehe «Verschicken»).
5. Nach der letzten Mahnung: nicht selbst eskalieren. Betreibung entscheidet der Mensch.
