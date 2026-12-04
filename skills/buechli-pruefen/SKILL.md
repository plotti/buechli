---
name: buechli-pruefen
description: Das buechli-Journal prüfen und den Stand der Buchhaltung zusammenfassen. Verwenden bei Fragen wie "stimmt die Buchhaltung", "was ist noch offen", "welche Belege fehlen", "wie steht Konto X", "wie viel schuldet mir die Firma", oder vor jedem Abschluss.
---

# Prüfen

> **So arbeitest du:** Der Mensch tippt keine Befehle. Du führst `buechli …` und alles andere selbst aus und berichtest in normalen Worten, was passiert ist («Rechnung R-2026-014 an die Musterschule ist verbucht, CHF 600, fällig am 1. Januar»). Befehle, Dateipfade und Flags nennst du nur, wenn der Mensch danach fragt. Fehlt `buechli` (Befehl nicht gefunden), installierst du es selbst: `uv tool install -e <Ordner dieses Plugins>`.

Arbeitsordner ist der Firmenordner mit `main.beancount`.

1. `buechli pruefen <JAHR> --offen` ausführen.
   - `FEHLER` müssen behoben werden: Syntax, Summe ungleich 0, Beleg-Datei fehlt, gesperrtes Jahr verändert.
   - `WARNUNG` (z.B. Beträge unter dem Rappen) dem Menschen zeigen und eine Rundung vorschlagen.
2. Salden abfragen, wenn nach Konten gefragt wird:
   ```
   buechli abfrage "SELECT account, sum(position) WHERE year = 2025 GROUP BY account ORDER BY account"
   ```
   Vorzeichen: Aktiven und Aufwand positiv, Fremdkapital, Eigenkapital und Ertrag negativ. Beim Erklären in normale Sprache übersetzen ("die Firma schuldet Markus CHF 1'390.56").
3. Belege ohne Buchung finden: alle Dateien unter `belege/<JAHR>/` gegen die `beleg:`-Pfade im Journal abgleichen.
4. Plausibilität:
   - Saldo von Bank und Karte per Monatsende gegen die Auszüge in `auszuege/<JAHR>/` (wenn eine `balance`-Zeile fehlt, eine vorschlagen).
   - Doppelbuchungen: gleicher Betrag, wenige Tage auseinander.
   - Gesellschafterkonten: unerwartete Bewegungen erwähnen.
   - Rechnungen auf eine Privatperson statt auf die Firma.

## Ausgabe

Eine kurze Liste, nach Wichtigkeit sortiert: zuerst Fehler, dann fehlende Belege mit Betrag (die grössten zuerst), dann Hinweise. Am Schluss die drei, vier Zahlen, die den Stand zusammenfassen (Bank, Gewinn bisher, Gesellschafterkonten). Nichts ändern ohne Rückfrage; dafür ist `buechli-buchen` da.
