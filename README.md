# buechli

Buchhaltung für Schweizer Kleinfirmen als Text in git, bedient über Claude-Skills.

Keine Web-App, kein Abo. Die Buchhaltung ist eine Textdatei im [Beancount](https://beancount.github.io/)-Format, die Belege liegen als PDF daneben, und git hält jede Änderung fest. Die Arbeit macht Claude Code mit ein paar Skills: buchen, Belege suchen und zuordnen, prüfen, abschliessen. Wer eine Oberfläche will, startet [Fava](https://beancount.github.io/fava/) im Browser.

Gebaut für eine GmbH mit ein paar hundert Buchungen im Jahr, einem Bankkonto, einer Geschäftskarte, ohne Angestellte und ohne MWST. Entstanden aus der Buchhaltung 2025 der Maschinenraum GmbH ([Blogpost](https://www.datapeople.ch/blog/buchhaltung-mit-claude/)).

## Was drin ist

| | |
|---|---|
| `skills/buechli-buchen` | Buchungen erfassen, korrigieren, stornieren. Kennt die typischen Fälle einer Kleinfirma, inkl. privat bezahlter Geschäftsausgaben. |
| `skills/buechli-import` | PostFinance-Konto- und Karten-CSV sowie camt.053 einlesen, mit dem Journal abgleichen, Buchungen vorschlagen (feste Muster am Konto plus Gedächtnis aus früheren Buchungen), Unklares mit dir klären. Fremdwährungszuschläge werden separat gebucht. |
| `skills/buechli-rechnungen` | Offerten mit Bedingungen und Unterschriftsfeld, mit einem Befehl in eine Rechnung umgewandelt. QR-Rechnungen (CHF und EUR, strukturierte Adressen, RF-Referenz) schreiben, verbuchen und per E-Mail verschicken (Gmail-Entwurf, Mail-Programm oder SMTP, immer erst nach deinem OK), Serienrechnungen pro Kundensegment, wiederkehrende Rechnungen, offene Posten, Mahnungen in drei Stufen mit eigenen Texten pro Segment. Zahlungseingänge werden beim Import automatisch der Rechnung zugeordnet. |
| `buechli telegram` | Telegram-Bot, läuft ohne Server: Fotos und PDFs von Belegen einwerfen (landen in `eingang/belege/`), `/offen`, `/fehlt`, `/saldo`, und Fragen in normaler Sprache, die Claude Code im Firmenordner beantwortet – nur lesend. |
| `skills/buechli-belege` | Fehlende Belege in Postfächern, Downloads und Händlerportalen suchen, benennen, verknüpfen. Eigenbelege. |
| `skills/buechli-pruefen` | Journal prüfen, offene Punkte, Salden in normaler Sprache. |
| `skills/buechli-abschluss` | Abschreibungen, Abgrenzungen, Jahresrechnung mit Anhang (OR 959c), Abschlusspaket für Treuhänder und Steuererklärung (PDF, Excel mit Kontoblättern, Belege als ZIP), Jahr sperren. |
| `skills/buechli-einrichten` | Neue Firma anlegen oder eine Excel-/LibreOffice-Buchhaltung übernehmen. |
| `buechli` (Python) | `pruefen`, `import`, `offerte`, `rechnung`, `wiederkehrend`, `offen`, `mahnung`, `versand`, `telegram`, `kurs`, `jahresrechnung`, `paket`, `sperren`, `abfrage`, `ansehen` |
| `vorlagen/firma` | Leerer Firmenordner mit Kontenplan nach Kontenrahmen KMU |

## Installation

Voraussetzungen: [Claude Code](https://claude.com/claude-code), [uv](https://docs.astral.sh/uv/), git.

```bash
git clone https://github.com/<user>/buechli.git ~/code/buechli
uv tool install -e ~/code/buechli          # stellt den Befehl `buechli` bereit
```

In Claude Code das Plugin einbinden:

```
/plugin marketplace add ~/code/buechli
/plugin install buechli@buechli
```

Dann in einem leeren Ordner: «Richte mir eine Buchhaltung für meine GmbH ein.»

## Aufbau eines Firmenordners

```
meine-firma-buchhaltung/        ← eigenes, privates git-Repo
  main.beancount                ← Einstieg, Optionen, includes
  journal/
    konten.beancount            ← Kontenplan
    2025.beancount              ← Buchungen eines Jahres
  belege/2025/                  ← PDFs, verknüpft über `beleg:` in der Buchung
  auszuege/2025/                ← Bank- und Kartenauszüge
  abschluss/2025/               ← Jahresrechnung, manifest.json nach dem Sperren
```

Firmendaten gehören nie in dieses Repo, sondern in ein eigenes, privates.

## Aufbewahrung nach GeBüV

Das Gesetz verlangt, dass Bücher und Belege 10 Jahre lang lesbar bleiben und nicht unbemerkt verändert werden können (Art. 3 und 9 GeBüV). buechli löst das so:

- **Nachvollziehbar:** Jede Änderung ist ein git-Commit mit Zeit und Person.
- **Unveränderbar nach dem Abschluss:** `buechli sperren 2025` schreibt einen SHA-256-Hash jeder Beleg-, Auszugs- und Journaldatei nach `abschluss/2025/manifest.json` und setzt den Tag `abschluss-2025`. `buechli pruefen` schlägt danach bei jeder Abweichung Alarm. Korrekturen werden im neuen Jahr gebucht.
- **Lesbar:** Text und PDF, keine proprietären Formate.
- **Ausser Haus:** Das Repo zusätzlich an einem zweiten Ort sichern. Ein Cloud-Ordner allein gilt als veränderbarer Datenträger.

Das ist eine technische Umsetzung, keine Rechtsberatung. Zusätzlich verlangt die GeBüV eine kurze Beschreibung, wie die Buchhaltung organisiert ist. Diese README plus die `CLAUDE.md` im Firmenordner sind ein guter Anfang.

## Was bewusst fehlt

MWST-Abrechnung (Pflicht erst ab CHF 100'000 Umsatz), Lohnbuchhaltung, Lager, Projekte, Zeiterfassung, Live-Bankanbindung. Wer das braucht, ist mit bexio, Banana oder einem Treuhänder besser bedient.

## Fremdwährungen

`buechli kurs EUR 2026-10-15 1000` liefert den Monatsmittelkurs des BAZG (auf diese Kurse verweist die ESTV) und hält ihn als `price`-Eintrag in `journal/kurse.beancount` fest. So bleibt nachvollziehbar, mit welchem Kurs gebucht wurde. Rechnungen in EUR werden damit in CHF gebucht, die Kursdifferenz beim Zahlungseingang separat.

## Warum so

Was Nutzerinnen und Nutzer an bexio schätzen und was sie stört, steht in [docs/recherche-bexio.md](docs/recherche-bexio.md) (Auswertung von rund 580 Bewertungen und Diskussionen, Dezember 2026).

## Belege aus Gmail

`buechli mail` holt Rechnungen direkt aus dem Postfach, nur mit Leserecht:

1. Im Google-Cloud-Projekt einen OAuth-Client vom Typ «Desktop» anlegen (oder einen bestehenden nehmen), die Gmail-API aktivieren, den Zustimmungsbildschirm auf «In Produktion» stellen und die Client-Datei als JSON herunterladen.
2. `buechli mail anmelden --client ~/Downloads/client_secret_….json --konto firma --github OWNER/BUCHHALTUNGS-REPO` (für ein zweites Postfach `--konto privat`).
3. `buechli mail suchen --jahr 2025 --max 200` holt den Rückstand. Danach erledigt die GitHub Action das täglich für die letzten 60 Tage.
4. Rechnungen, die nicht automatisch gefunden werden, ins Gmail-Label «Belege» verschieben oder weiterleiten. `buechli mail label` holt alles dort ab.

Übernommen wird nur, was eindeutig zu einer Buchung passt. Der Rest wird verworfen, im Label-Fall bleibt er im Eingang.

## Telegram-Bot

1. In Telegram @BotFather öffnen, `/newbot`, Token kopieren.
2. Token in den Schlüsselbund: `security add-generic-password -s buechli-telegram -a bot -w`
3. Im Firmenordner `buechli telegram` starten und dem Bot `/start` schreiben. Er nennt die Chat-ID.
4. ID in `firma.toml` unter `[telegram] erlaubt = [...]` eintragen, neu starten.

Fremde Chats bekommen nur ihre ID genannt, sonst nichts. Für eine Gruppe mit dem Bot bei @BotFather `/setprivacy` auf «Disable» stellen, sonst sieht er keine Fotos. Gebucht wird nicht über Telegram: Fragen beantwortet Claude nur lesend, die Belege im Eingang verarbeitet der Skill `buechli-belege` am Rechner.

## Geplant

- Offerten, die sich in eine Rechnung umwandeln lassen
- Lesezugang für Treuhänder
- Den Bot als Dienst im Hintergrund starten (launchd)
- Belege per E-Mail einwerfen (IMAP)

## Lizenz

MIT
