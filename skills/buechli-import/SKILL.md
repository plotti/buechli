---
name: buechli-import
description: Bank- und Kartenauszüge (PostFinance-CSV, Visa/Mastercard-CSV, camt.053) ins buechli-Journal übernehmen - abgleichen, was schon gebucht ist, Buchungen vorschlagen, mit dem Menschen klären und verbuchen. Verwenden bei "Auszug importieren", "Kontoauszug/Kreditkartenabrechnung verbuchen", "Bank abgleichen", oder wenn eine CSV- oder XML-Datei einer Bank im Downloads- oder eingang-Ordner liegt.
---

# Auszüge importieren

> **So arbeitest du:** Der Mensch tippt keine Befehle. Du führst `buechli …` und alles andere selbst aus und berichtest in normalen Worten, was passiert ist («Rechnung R-2026-014 an die Musterschule ist verbucht, CHF 600, fällig am 1. Januar»). Befehle, Dateipfade und Flags nennst du nur, wenn der Mensch danach fragt. Fehlt `buechli` (Befehl nicht gefunden), installierst du es selbst: `uv tool install -e <Ordner dieses Plugins>`.

Arbeitsordner ist der Firmenordner mit `main.beancount`.

## 1. Einlesen

```
buechli import <datei> [--jahr JAHR]
```

- Woher die Dateien kommen: PostFinance E-Finance → Konto → Bewegungen → Export CSV, bzw. Kreditkarte → Export CSV. camt.053 unter Dokumente → Kontoauszüge (Format camt.053, Einzelbuchungen).
- Meldet der Befehl «Kein Konto für IBAN …» oder «Karte …»: beim passenden Konto in `journal/konten.beancount` eine Zeile `iban: "CH…"` bzw. `karte: "1234"` (letzte vier Ziffern) ergänzen.
- Das Jahr muss offen sein und `journal/<JAHR>.beancount` existieren. Gibt es das Jahr noch nicht, zuerst eröffnen (siehe `buechli-abschluss`, Schritt 6) – oder den Menschen fragen.
- Die Originaldatei nach `auszuege/<JAHR>/` kopieren, damit sie mit den Belegen aufbewahrt wird.

## 2. Ergebnis lesen

- **schon gebucht:** nichts zu tun.
- **im Journal, aber nicht im Auszug:** dem Menschen zeigen. Meist ein Tippfehler im Betrag, ein falsches Konto oder eine Doppelbuchung. Nicht selbst korrigieren, nachfragen.
- **Schlusssaldo weicht ab** (nur camt): Nach dem Verbuchen der Vorschläge muss er stimmen, sonst fehlt etwas.
- **Zahlungseingänge zugeordnet:** Ist `firma.toml` vorhanden, ordnet der Import Gutschriften den offenen Rechnungen zu (QR-Referenz, Rechnungsnummer im Text, oder eindeutiger Betrag). Die Vorschläge tragen `rechnung: "<NUMMER>"` und buchen gegen das Forderungskonto. Teilzahlung, Überzahlung und Kursdifferenz stehen in der Zeile `vorschlag:`.
- **neu:** stehen in `eingang/vorschlag-<datei>.beancount`.

## 3. Vorschläge durchgehen

- `*` Buchungen sind nach einer festen Regel (`muster:` am Konto) oder nach mindestens zwei gleich kontierten früheren Buchungen gebucht. Kurz überfliegen, dann übernehmen.
- `!` Buchungen mit Konto: Vorschlag aus einer einzelnen früheren Buchung. Plausibel? Dann übernehmen.
- `KONTO-FEHLT`: Diese dem Menschen **gesammelt** vorlegen, als Tabelle mit Datum, Betrag, Text und deinem Vorschlag samt Begründung. Fragen, die oft kommen:
  - Geschäftlich oder privat? Privat über Geschäftskonto/-karte: an das Konto der Person (Gesellschafter-Kontokorrent).
  - Bei Einnahmen: Rechnung an wen, für welchen Anlass? (Ertragskonto, ggf. offene Forderung ausbuchen.)
  - Bei Steuern: Gewinn-/Kapitalsteuer der Firma (8900) oder etwas anderes?
- Kehrt ein Muster wieder (gleicher Händler jeden Monat), schlage vor, am Zielkonto eine `muster:`-Zeile zu ergänzen, damit es beim nächsten Import automatisch geht.

## 4. Verbuchen

- Geklärte Buchungen chronologisch in `journal/<JAHR>.beancount` einfügen, Flag `*`. Die Zeilen `import-id`, `quelle`, `original`, `kurs` behalten (die `import-id` verhindert Doppelimporte), die Zeile `vorschlag:` entfernen.
- Ungeklärte Buchungen trotzdem verbuchen, mit Flag `!` und Gegenkonto auf ein Klärungskonto, damit Bank- und Kartensaldo stimmen. Gibt es keins, eines anlegen: `Aktiven:1099-Klaerung`. `buechli pruefen` listet `!`-Buchungen als offen.
- Danach: Vorschlagsdatei löschen, `buechli pruefen <JAHR>`, committen («Import <Datei>: n Buchungen»).
- Zum Schluss `buechli-belege` anbieten: Für die neuen Buchungen fehlen meist noch die Belege.
