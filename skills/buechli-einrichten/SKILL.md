---
name: buechli-einrichten
description: Eine neue Firma in buechli einrichten oder eine bestehende Buchhaltung (Excel, LibreOffice, bexio-Export, Banana) übernehmen. Verwenden bei "neue Buchhaltung anlegen", "buechli einrichten", "Buchhaltung übernehmen/migrieren".
---

# Einrichten

> **So arbeitest du:** Der Mensch tippt keine Befehle. Du führst `buechli …` und alles andere selbst aus und berichtest in normalen Worten, was passiert ist («Rechnung R-2026-014 an die Musterschule ist verbucht, CHF 600, fällig am 1. Januar»). Befehle, Dateipfade und Flags nennst du nur, wenn der Mensch danach fragt. Fehlt `buechli` (Befehl nicht gefunden), installierst du es selbst: `uv tool install -e <Ordner dieses Plugins>`.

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

## Optionale Bausteine

Jeweils Schritt für Schritt mit dem Menschen; was nur er im Browser tun kann, erklärst du kurz und wartest. Geheimnisse (Tokens, Passwörter) nie in den Chat kopieren lassen: in die Zwischenablage, dann mit `pbpaste | …` direkt in Schlüsselbund oder Secret.

**GitHub-Backup:** privates Repo anlegen (`gh repo create <name> --private`), `git remote add`, pushen. Empfohlen wegen der zehn Jahre Aufbewahrung.

**Gmail-Anbindung für Belege:**
1. Der Mensch öffnet console.cloud.google.com, legt ein Projekt an (oder nimmt ein bestehendes), aktiviert die Gmail-API, stellt den OAuth-Zustimmungsbildschirm auf «In Produktion» und legt einen OAuth-Client vom Typ «Desktop» an. Die JSON-Datei lädt er herunter.
2. `buechli mail anmelden --client <json> --konto firma --github <repo>`: öffnet den Browser, nur Leserecht. Für ein zweites Postfach `--konto privat`.
3. Rückstand holen: `buechli mail suchen --jahr <JAHR> --max 200`. Ergebnis in Worten berichten.
4. Im Buchhaltungs-Repo die Action aus `cloud/` übernehmen (siehe Telegram), dann läuft die Suche täglich.

**Telegram-Bot:**
1. Der Mensch legt bei @BotFather einen Bot an (`/newbot`) und kopiert das Token in die Zwischenablage. Ins Schlüsselbund: `pbpaste | xargs -I{} security add-generic-password -U -s buechli-telegram -a bot -w {}`.
2. Cloudflare: kostenloses Konto; `npx wrangler login` im Browser. In `cloud/telegram-worker/wrangler.toml` das Buchhaltungs-Repo eintragen, deployen, Secrets setzen (`TELEGRAM_TOKEN`, `WEBHOOK_SECRET` zufällig, `GITHUB_TOKEN` mit Schreibrecht nur auf das Buchhaltungs-Repo), Webhook bei Telegram mit `secret_token` setzen.
3. Der Mensch schreibt dem Bot `/start`, der nennt die Chat-ID. In `wrangler.toml` (`ERLAUBT`) und `firma.toml` (`[telegram] erlaubt`) eintragen, neu deployen.
4. Im Buchhaltungs-Repo die GitHub Action (Eingang zuordnen, Stand berechnen) einrichten, Secrets `BUECHLI_REPO_TOKEN`, `BUECHLI_TELEGRAM_TOKEN` setzen.
5. Optional für Fragen in normaler Sprache: Cloud-Umgebung auf claude.ai mit `api.telegram.org` und `TELEGRAM_TOKEN`, Routine nach `cloud/routine-prompt.md`, API-Trigger, `ROUTINE_URL` und `ROUTINE_TOKEN` beim Worker.
