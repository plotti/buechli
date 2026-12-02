---
name: buechli-einrichten
description: Eine neue Firma in buechli einrichten oder eine bestehende Buchhaltung (Excel, LibreOffice, bexio-Export, Banana) übernehmen. Verwenden bei "neue Buchhaltung anlegen", "buechli einrichten", "Buchhaltung übernehmen/migrieren".
---

# Einrichten

## Neue Firma

1. Nach Firmenname, Rechtsform, Sitz, erstem Geschäftsjahr, Bank und Karte, und den Gesellschaftern fragen.
2. Firmenordner anlegen (z.B. `~/code/<firma>-buchhaltung`) und die Vorlage aus dem buechli-Plugin kopieren: `vorlagen/firma/` → Firmenordner. `journal/JAHR.beancount` in `journal/<JAHR>.beancount` umbenennen und in allen Dateien `{{FIRMA}}` und `{{JAHR}}` ersetzen.
3. Kontenplan anpassen: nicht benötigte Konten entfernen, pro Gesellschafter Unterkonten anlegen, z.B. `Fremdkapital:2160-Verbindlichkeiten-Gesellschafter:Anna`.
4. Ordner `belege/<JAHR>/`, `auszuege/<JAHR>/`, `eingang/` anlegen.
5. `firma.toml` ausfüllen (Adresse strukturiert, IBAN, Konten für Forderungen, Ertrag, Mahngebühren, Kursdifferenzen) und, falls Rechnungen gestellt werden, die ersten Kunden in `kunden.toml`.
6. Beim Bankkonto in `journal/konten.beancount` die IBAN als `iban: "CH…"` und bei der Karte `karte: "1234"` ergänzen, damit `buechli import` die Auszüge zuordnet.
7. Saldovortrag buchen (Eröffnungsbilanz oder Gründung: Stammkapital an Bank).
8. `git init`, `buechli pruefen`, erster Commit.
9. Dem Menschen empfehlen, das Repo privat an einem zweiten Ort zu sichern. Firmendaten gehören nie in ein öffentliches Repo.

## Bestehende Buchhaltung übernehmen

Ziel ist, dass nach der Übernahme Bilanz und Erfolgsrechnung auf den Rappen mit der bisherigen Jahresrechnung übereinstimmen.

1. Die Quelle anschauen: Blätter, Spalten, wie Soll/Haben und Saldovortrag dargestellt sind. LibreOffice-Dateien (`.ods`) sind ZIP mit `content.xml` und lassen sich mit der Python-Standardbibliothek lesen, auch die Links zu Belegen (`xlink:href`).
2. Ein Migrationsskript unter `migration/` im Firmenordner schreiben, das `journal/konten.beancount` und `journal/<JAHR>.beancount` erzeugt. Kontonummern der Quelle übernehmen, auch wenn sie vom Kontenrahmen KMU abweichen; der Treuhänder kennt sie so.
3. Zeilen ohne Betrag überspringen und zählen. Die Zeilennummer der Quelle als `quelle-zeile:` mitschreiben.
4. Saldovortrag als eine Buchung per 1.1. Den Rundungsrest auf das Vortragskonto legen und dem Menschen nennen.
5. Gegenprobe: `buechli jahresrechnung <JAHR>` und jede Zahl der bisherigen Jahresrechnung vergleichen. Abweichungen erklären, nicht wegbuchen.
6. Belege mitkopieren und `buechli pruefen` laufen lassen, bis keine Beleg-Datei mehr fehlt.
