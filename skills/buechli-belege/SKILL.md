---
name: buechli-belege
description: Fehlende Belege zu Buchungen im buechli-Journal suchen, ablegen, benennen und verknüpfen. Verwenden, wenn Belege, Quittungen oder Rechnungen fehlen, gesucht, zugeordnet oder abgelegt werden sollen, oder wenn neue PDFs im Downloads-Ordner oder im Postfach liegen.
---

# Belege

Grundsatz aus dem Obligationenrecht: keine Buchung ohne Beleg. Ein Beleg ist eine Rechnung, Quittung, Bestätigung oder ein Eigenbeleg.

## Ablauf

1. **Liste holen:** `buechli pruefen <JAHR> --offen` zeigt Buchungen ohne Beleg. Mit den grössten Beträgen anfangen.
2. **Suchen**, in dieser Reihenfolge:
   - Postfächer: Ist ein Gmail-Connector verfügbar, nach Händlername und Betrag suchen (`from:` Händler, Zeitraum ±10 Tage um das Buchungsdatum). Anhänge herunterladen. Mehrere Postfächer nacheinander durchgehen.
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
