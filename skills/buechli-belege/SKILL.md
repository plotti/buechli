---
name: buechli-belege
description: Fehlende Belege zu Buchungen im buechli-Journal suchen, ablegen, benennen und verknüpfen. Verwenden, wenn Belege, Quittungen oder Rechnungen fehlen, gesucht, zugeordnet oder abgelegt werden sollen, oder wenn neue PDFs im Downloads-Ordner, im Postfach oder per Telegram in eingang/belege/ liegen ("Eingang abarbeiten").
---

# Belege

> **So arbeitest du:** Der Mensch tippt keine Befehle. Du führst `buechli …` und alles andere selbst aus und berichtest in normalen Worten, was passiert ist («Rechnung R-2026-014 an die Musterschule ist verbucht, CHF 600, fällig am 1. Januar»). Befehle, Dateipfade und Flags nennst du nur, wenn der Mensch danach fragt. Fehlt `buechli` (Befehl nicht gefunden), installierst du es selbst: `uv tool install -e <Ordner dieses Plugins>`.

Grundsatz aus dem Obligationenrecht: keine Buchung ohne Beleg. Ein Beleg ist eine Rechnung, Quittung, Bestätigung oder ein Eigenbeleg.

## Eingang abarbeiten

Belege, die per Telegram-Bot (`buechli telegram`) oder von Hand eingeworfen wurden, liegen in `eingang/belege/`. Neben jeder Datei steht eine `.txt` mit Absender, Zeit und Notiz.

1. Jede Datei anschauen. Fotos und PDFs kannst du direkt lesen: Händler, Datum, Betrag, Währung herausschreiben. Die Notiz sagt oft, wofür es war.
2. Passende Buchung suchen: gleicher Betrag, Datum ±5 Tage (bei Karten zählt das Einkaufsdatum `einkauf:`). Gibt es sie, Beleg ablegen und verknüpfen (Schritte 4–5 unten).
3. Gibt es noch keine Buchung (z.B. bar oder privat bezahlt): eine Buchung vorschlagen und mit dem Menschen klären (Skill `buechli-buchen`). Privat bezahlt → an das Kontokorrent der Person, die den Beleg geschickt hat.
4. Unleserlich oder unklar: liegen lassen und dem Menschen sagen, was fehlt.
5. Erledigte Dateien samt `.txt` aus `eingang/belege/` entfernen, wenn der Beleg unter `belege/<JAHR>/` liegt.

## Ablauf (fehlende Belege suchen)

1. **Liste holen:** `buechli pruefen <JAHR> --offen` zeigt Buchungen ohne Beleg. Mit den grössten Beträgen anfangen.
2. **Suchen**, in dieser Reihenfolge:
   - Postfächer automatisch: `buechli mail suchen --jahr <JAHR> --max 200` sucht zu jeder Buchung ohne Beleg nach Händler und Zeitraum in allen angemeldeten Gmail-Postfächern und übernimmt nur eindeutige Treffer. Ohne Zugang zuerst `buechli mail anmelden` (siehe README).
   - Postfächer von Hand für den Rest: Gmail-Connector (findet Mails, kann Anhänge aber nicht herunterladen). Gefundene Rechnungen den Menschen ins Gmail-Label «Belege» verschieben lassen; `buechli mail label` holt sie dann ab.
   - `~/Downloads` und der Ordner `eingang/` im Firmenordner.
   - Händlerportale (Digitec, Google, Cursor, Versicherungen): Wenn ein Browser-Werkzeug verfügbar ist, im Kundenkonto unter Rechnungen nachsehen. Sonst dem Menschen sagen, wo er den Beleg holen kann.
3. **Prüfen, ob der Beleg passt:** Betrag (bei Fremdwährung: Originalbetrag im Beleg gegen `original:` in der Buchung, CHF-Betrag kann wegen Kurs und Zuschlag abweichen), Datum, Empfänger (auf die Firma ausgestellt? Sonst als Hinweis melden).
4. **Ablegen:** nach `belege/<JAHR>/` mit dem Namen `JJJJ-MM-TT_Haendler_WAEBETRAG_Referenz.pdf`, z.B. `2025-12-29_Cursor_USD29.99_RG-0019.pdf`. Keine Leerzeichen.
5. **Verknüpfen:** in der Buchung `beleg: "belege/<JAHR>/<datei>"` setzen und eine allfällige `fehlt:`-Zeile entfernen. Gilt nicht für gesperrte Jahre (siehe `buechli-buchen`).
6. `buechli pruefen <JAHR>` und committen.

## Wenn es keinen Beleg gibt

- **Eigenbeleg** erstellen, wenn der Mensch bestätigt, dass die Ausgabe geschäftlich war: Markdown oder PDF unter `belege/<JAHR>/` mit Datum, Betrag, Zahlungsweg, Zweck, Grund für das Fehlen, Name und Datum der Person. Den Menschen unterschreiben lassen, wenn es auf Papier geht.
- **Einnahmen ohne Nachweis** (TWINT, SumUp, Bareinnahmen an Anlässen): Auszahlungsreport aus dem Portal holen oder eine Kassenabrechnung als Eigenbeleg erstellen (Anlass, Datum, Einnahmen, Kasse am Anfang und Ende).

## Grenzen

Nie einen Beleg erfinden oder einen Betrag anpassen, damit er passt. Nie fremde Postfächer durchsuchen, ohne dass der Mensch es verlangt hat. Belege, die schon im Journal hängen, nicht umbenennen.
