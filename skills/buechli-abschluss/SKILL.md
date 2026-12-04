---
name: buechli-abschluss
description: Jahresabschluss mit buechli machen - Abschlussbuchungen, Bilanz, Erfolgsrechnung, Anhang, Unterlagen für Steuererklärung und Treuhänder, und das Jahr nach GeBüV sperren. Verwenden bei "Jahresabschluss", "Jahresrechnung", "Bilanz", "Steuererklärung vorbereiten", "Jahr abschliessen".
---

# Jahresabschluss

> **So arbeitest du:** Der Mensch tippt keine Befehle. Du führst `buechli …` und alles andere selbst aus und berichtest in normalen Worten, was passiert ist («Rechnung R-2026-014 an die Musterschule ist verbucht, CHF 600, fällig am 1. Januar»). Befehle, Dateipfade und Flags nennst du nur, wenn der Mensch danach fragt. Fehlt `buechli` (Befehl nicht gefunden), installierst du es selbst: `uv tool install -e <Ordner dieses Plugins>`.

Ein Jahr wird in dieser Reihenfolge abgeschlossen. Jeder Schritt braucht die Bestätigung des Menschen, bevor du weitergehst.

## 1. Vollständigkeit

- `buechli-pruefen` für das Jahr durchlaufen. Keine Fehler, fehlende Belege möglichst erledigt (`buechli-belege`).
- Bank- und Kartensaldo per 31.12. gegen den Dezember-Auszug in `auszuege/<JAHR>/`. Eine `balance`-Zeile per 1.1. des Folgejahres ins Journal schreiben, z.B. `2026-01-01 balance Aktiven:1020-Bank 9315.17 CHF`.

## 2. Abschlussbuchungen (per 31.12.)

Frage gezielt nach, statt zu raten:
- **Abschreibungen** auf Anlagen (1500–1540): Satz pro Anlage erfragen (üblich 25–40 % degressiv vom Restwert). Betrag auf den Rappen runden.
- **Abgrenzungen:** Aufwand des Jahres, der erst im Folgejahr bezahlt wird (2300), oder im Voraus bezahlt wurde (1300).
- **Gesellschafterkonten:** Saldo pro Person nennen und bestätigen lassen.
- **Steuern:** geschätzte Gewinn- und Kapitalsteuer als Rückstellung (2330 an 8900), wenn der Mensch das will.

## 3. Jahresrechnung

`buechli jahresrechnung <JAHR>` schreibt `abschluss/<JAHR>/jahresrechnung-<JAHR>.md` mit Bilanz und Erfolgsrechnung. Dazu ergänzt du in derselben Datei den **Anhang** nach Art. 959c OR, für eine Kleinst-GmbH meist:
- Firma, Rechtsform, Sitz; Vollzeitstellen im Jahresdurchschnitt nicht über 10
- Verzicht auf eingeschränkte Revision (Opting-out), wenn im Handelsregister so eingetragen
- Forderungen und Verbindlichkeiten gegenüber Gesellschaftern, wenn nicht in der Bilanz gesondert ausgewiesen
- Weitere Angaben nach Art. 959c OR, falls zutreffend

Mit `pandoc` (wenn vorhanden) eine PDF-Fassung erzeugen. Beide Gesellschafter unterschreiben die Jahresrechnung, die Gesellschafterversammlung genehmigt sie. Ein Protokoll-Entwurf gehört in `abschluss/<JAHR>/`.

## 4. Unterlagen weitergeben

`buechli paket <JAHR>` erstellt `abschluss/<JAHR>/treuhaender/`:
- `jahresrechnung-<JAHR>.pdf`: Bilanz, Erfolgsrechnung, und der Anhang, falls er in `jahresrechnung-<JAHR>.md` unter `## Anhang` steht. Deshalb zuerst den Anhang schreiben (Schritt 3).
- `journal-<JAHR>.pdf`: alle Buchungen mit Soll, Haben, Beleg.
- `buchhaltung-<JAHR>.xlsx`: Bilanz, Erfolgsrechnung, Journal, Kontoblätter mit laufendem Saldo, offene Posten per 31.12., Buchungen ohne Beleg.
- `belege-<JAHR>.zip`: Belege, Auszüge, Rechnungen.
- `LIESMICH.txt` mit Kontrollzahlen.

Die Kontrollzahlen aus der Ausgabe dem Menschen zeigen. Stehen noch Buchungen ohne Beleg drin, das erwähnen. Der Ordner ist in `.gitignore`, weil er sich jederzeit neu erzeugen lässt. Verschicken macht der Mensch.

## 5. Sperren

Erst wenn die Jahresrechnung genehmigt ist: `buechli sperren <JAHR>`. Das schreibt `abschluss/<JAHR>/manifest.json` mit einem SHA-256-Hash pro Beleg, Auszug und Journaldatei, committet und setzt den git-Tag `abschluss-<JAHR>`. Danach meldet `buechli pruefen` jede Veränderung an diesen Dateien als Fehler. Das ist der Integritätsnachweis nach Art. 3 und 9 GeBüV. Die Belege müssen 10 Jahre aufbewahrt werden; das Repo zusätzlich an einem zweiten Ort sichern (z.B. privates GitHub-Repo oder Speicher mit Aufbewahrungssperre).

## 6. Neues Jahr eröffnen

`journal/<JAHR+1>.beancount` aus der Vorlage anlegen (die fünf `option`-Zeilen oben nicht vergessen) und in `main.beancount` einbinden. **Keinen Saldovortrag buchen:** Beancount führt alle Salden über die Jahre weiter, ein Saldovortrag würde sie verdoppeln. Einen Saldovortrag gibt es nur im ersten Jahr, das in buechli geführt wird.

Zur Kontrolle eine `balance`-Zeile per 1.1. für Bank und Karte schreiben (Saldo laut Auszug).

Gewinnverwendung nach Beschluss der Gesellschafterversammlung, datiert auf den Tag des Beschlusses, z.B.:
```beancount
2027-05-20 * "Gewinnverwendung 2026" "Beschluss Gesellschafterversammlung"
  Eigenkapital:2970-Gewinnvortrag     -3502.13 CHF
  Eigenkapital:2979-Ergebnis-Vorjahre  3502.13 CHF
```
Das Konto für Ergebnisse der Vorjahre (hier 2979) muss einmal eröffnet werden. Bis die Gewinnverwendung gebucht ist, zeigt `buechli jahresrechnung` die Ergebnisse der Vorjahre als eigene Zeile «Ergebnis Vorjahre (Gewinnverwendung nicht gebucht)».
