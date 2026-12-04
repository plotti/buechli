---
name: buechli-buchen
description: Buchungen im buechli-Journal erfassen, korrigieren oder stornieren (Schweizer KMU-Buchhaltung in Beancount). Verwenden, wenn jemand etwas buchen, verbuchen, umbuchen, korrigieren oder stornieren will, eine Rechnung oder Zahlung erfassen will, oder fragt, auf welches Konto etwas gehört.
---

# Buchen

> **So arbeitest du:** Der Mensch tippt keine Befehle. Du führst `buechli …` und alles andere selbst aus und berichtest in normalen Worten, was passiert ist («Rechnung R-2026-014 an die Musterschule ist verbucht, CHF 600, fällig am 1. Januar»). Befehle, Dateipfade und Flags nennst du nur, wenn der Mensch danach fragt. Fehlt `buechli` (Befehl nicht gefunden), installierst du es selbst: `uv tool install -e <Ordner dieses Plugins>`.

Das Journal ist Beancount-Text in `journal/<JAHR>.beancount`, der Kontenplan steht in `journal/konten.beancount`. Arbeitsordner ist der Firmenordner mit `main.beancount`.

## Bevor du schreibst

1. Lies `journal/konten.beancount`, um die Konten der Firma zu kennen. Erfinde keine Konten. Fehlt eins, schlage eine Nummer aus dem Kontenrahmen KMU vor und frage nach.
2. Prüfe, ob das Jahr gesperrt ist: Existiert `abschluss/<JAHR>/manifest.json`, darfst du `journal/<JAHR>.beancount` **nicht** ändern. Korrekturen für ein gesperrtes Jahr buchst du im laufenden Jahr, mit Verweis auf die alte Buchung.
3. Suche nach Doppelbuchungen: gleicher Betrag, ±5 Tage, ähnlicher Text (`grep` im Journal). Ein Kauf kann als Kartenzahlung und als Gutschrift an einen Gesellschafter auftauchen; dann gilt die Zahlung, die das Geld wirklich bewegt hat.

## So sieht eine Buchung aus

```beancount
2025-03-14 * "Digitec" "USB-RS232-Adapter"
  beleg: "belege/2025/2025-03-14_Digitec_CHF39.30.pdf"
  Aufwand:4000-Materialaufwand                 39.30 CHF
  Aktiven:1029-Kreditkarte                    -39.30 CHF
```

- Erste Zeile: Datum der Zahlung, `*`, Händler, Text.
- `beleg:` relativer Pfad zum PDF. Mehrere Belege: `beleg2:`, `beleg3:`. Ohne Beleg: keine `beleg:`-Zeile, dafür `fehlt: "Beleg"` setzen, damit `buechli pruefen --offen` es auflistet.
- Soll positiv, Haben negativ. Die Summe muss 0 sein.
- Beträge auf den Rappen runden. Keine Bruchteile von Rappen.
- Neue Buchungen chronologisch an der richtigen Stelle einfügen.

## Typische Fälle

| Fall | Soll | Haben |
|---|---|---|
| Ausgabe über Geschäftskonto | Aufwandkonto | 1020 Bank |
| Ausgabe über Geschäftskarte | Aufwandkonto | 1029 Kreditkarte |
| Monatliche Kartenabrechnung | 1029 Kreditkarte | 1020 Bank |
| Gesellschafter zahlt Geschäftsausgabe privat | Aufwandkonto | 2160 Verbindlichkeiten Gesellschafter (Unterkonto der Person) |
| Private Ausgabe über Geschäftskarte | 1140 Forderungen Gesellschafter | 1029 Kreditkarte |
| Kunde zahlt Rechnung | 1020 Bank | 1100 Forderungen |
| Rechnung gestellt | 1100 Forderungen | 3xxx Ertrag |
| Fremdwährungszuschlag, Kartengebühr | 6900 Finanzaufwand | 1029 / 1020 |

Fremdwährung: immer in CHF buchen.
- Bezahlt über Bank oder Karte: der Betrag, der tatsächlich belastet wurde. Den Originalbetrag als Metadatum festhalten (`original: "USD 29.99"`), den Zuschlag der Bank als eigene Zeile auf das Finanzaufwand-Konto.
- Noch nicht bezahlt (Lieferantenrechnung in EUR/USD, die auf 2000 gebucht wird): mit `buechli kurs <WÄHRUNG> <DATUM> <BETRAG>` zum Monatsmittelkurs des BAZG umrechnen und `kurs: "…"` als Metadatum mitschreiben. Bei der Zahlung die Differenz zwischen gebuchtem und belastetem CHF-Betrag als Kursgewinn oder Kursverlust buchen.
- Dieselbe Methode das ganze Jahr beibehalten.

## Korrigieren

- Jahr offen: Die Zeile direkt korrigieren ist erlaubt, git hält den alten Stand fest. Commit-Nachricht sagt, was und warum.
- Jahr gesperrt: Gegenbuchung im laufenden Jahr, Text beginnt mit `Korrektur <Datum der alten Buchung>:`.
- Nie Belege löschen oder überschreiben.

## Danach

Führe `buechli pruefen <JAHR>` aus und behebe Fehler, bevor du fertig meldest. Committe mit einer Nachricht, die die Buchung in einem Satz beschreibt. Zeige dem Menschen die Buchung und den Saldo der betroffenen Konten. Bei Unsicherheit über das Konto: frag, statt zu raten. Die Entscheidung, was geschäftlich ist, trifft der Mensch.
