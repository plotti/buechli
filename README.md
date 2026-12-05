# buechli

Buchhaltung für Schweizer Kleinfirmen. Du sagst Claude, was passiert ist, und es wird gebucht.

**Website:** https://plotti.github.io/buechli/

Keine Web-App, kein Abo, keine Befehle zum Auswendiglernen. Die Buchhaltung ist eine Textdatei im [Beancount](https://beancount.github.io/)-Format, die Belege liegen als PDF daneben, und git hält jede Änderung fest. Du redest mit Claude Code, am Rechner oder unterwegs per Telegram. Im Hintergrund rechnet und prüft ein kleines Programm, damit jede Zahl stimmt.

Gebaut für eine GmbH oder Einzelfirma mit ein paar hundert Buchungen im Jahr, einem Bankkonto, einer Geschäftskarte, ohne Angestellte und ohne MWST. Entstanden aus der Buchhaltung 2025 der Maschinenraum GmbH ([Blogpost](https://www.datapeople.ch/blog/buchhaltung-mit-claude/)).

## So redest du mit buechli

| Du sagst | Was passiert |
|---|---|
| «Richte mir eine Buchhaltung für meine GmbH ein.» | Claude fragt nach Firma, Bank und Gesellschaftern, legt den Ordner mit Kontenplan nach Kontenrahmen KMU an. Eine bestehende Excel- oder LibreOffice-Buchhaltung wird übernommen, bis jede Zahl stimmt. |
| «Hier ist der PostFinance-Export vom November.» | Gebuchtes wird erkannt, der Rest vorgeschlagen. Nur bei Unklarem fragt Claude nach, gesammelt in einer Tabelle. |
| «Shell 74.20 war privat, OBI waren Schrauben für die Carts.» | Wird gebucht, privat geht aufs Konto des Gesellschafters. |
| «Schreib der Musterschule eine Offerte für einen Driftcart-Nachmittag.» | Offerte als PDF mit Details, Bedingungen und Unterschriftsfeld. Erst Vorschau, dann auf dein OK verschickt. |
| «Mach aus der Offerte die Rechnung.» | QR-Rechnung mit denselben Positionen, verbucht, auf dein OK per Mail verschickt. |
| «Wer hat noch nicht bezahlt?» | Offene Rechnungen mit Fälligkeit, und welche gemahnt werden können. |
| «Mahn die Primarschule.» | Mahnung mit QR-Zahlteil, Stufe und Text passend zum Kunden. |
| «Welche Belege fehlen noch?» | Claude sucht im Postfach und in den Downloads, legt Gefundenes ab und macht Eigenbelege, wo es keine Quittung gibt. |
| Foto einer Quittung an den Telegram-Bot | Wird gelesen und der Buchung zugeordnet. Die Bestätigung kommt nach etwa einer Minute. |
| «Wie viel schuldet mir die Firma?» | Antwort in normaler Sprache, auch per Telegram. |
| «Mach den Abschluss 2026 für den Treuhänder.» | Abschreibungen und Abgrenzungen klärt Claude mit dir, dann entstehen Jahresrechnung mit Anhang und ein Paket aus PDF, Excel und Belegen. |
| «Die Gesellschafterversammlung hat genehmigt, sperr 2026.» | Jede Datei bekommt einen Fingerabdruck. Verändert jemand danach etwas, fällt es auf. |

Claude entscheidet nichts Wichtiges allein: Was geschäftlich ist, welcher Abschreibungssatz gilt und ob eine Mail rausgeht, bestimmst du.

## Installation

Du brauchst [Claude Code](https://claude.com/claude-code) mit einem Claude-Abo. In Claude Code eingeben:

```
/plugin marketplace add plotti/buechli
/plugin install buechli@buechli
```

Dann in einem leeren Ordner: «Richte mir eine Buchhaltung für meine GmbH ein.» Den Rest installiert Claude selbst (das Programm `buechli` mit uv, falls nötig auch uv und git).

**Optional**, jeweils mit einem Satz an Claude:
- «Richte mir das GitHub-Backup ein.» Privates Repo, wegen der zehn Jahre Aufbewahrung sehr empfohlen.
- «Richte mir die Gmail-Anbindung für Belege ein.» Braucht ein Google-Cloud-Projekt mit OAuth-Client, Claude führt dich durch.
- «Richte mir den Telegram-Bot ein.» Braucht einen Bot bei @BotFather und ein Gratis-Konto bei Cloudflare.

## Was drin ist

| Skill | Wofür |
|---|---|
| `buechli-einrichten` | Neue Firma anlegen oder eine bestehende Buchhaltung übernehmen |
| `buechli-import` | Bank- und Kartenauszüge (PostFinance-CSV, camt.053) abgleichen und Buchungen vorschlagen |
| `buechli-buchen` | Buchen, korrigieren, stornieren, Fremdwährungen |
| `buechli-rechnungen` | Offerten, QR-Rechnungen, Serien und wiederkehrende Rechnungen, Mahnungen, Mailversand |
| `buechli-belege` | Belege suchen, aus Gmail und Telegram zuordnen, Eigenbelege |
| `buechli-pruefen` | Stand, offene Punkte, Salden in normaler Sprache |
| `buechli-abschluss` | Jahresabschluss, Paket für Treuhänder, Jahr sperren |

Dazu `cloud/`: Telegram-Bot (Cloudflare Worker) und Auftrag für eine Claude-Routine, die Fragen per Telegram beantwortet.

## Aufbau eines Firmenordners

```
meine-firma-buchhaltung/        ← eigenes, privates git-Repo
  main.beancount                ← Einstieg
  firma.toml, kunden.toml       ← Absender, Konten, Texte; Kundenadressen
  journal/                      ← Kontenplan und Buchungen pro Jahr
  belege/2026/                  ← PDFs, mit der Buchung verknüpft
  auszuege/2026/                ← Bank- und Kartenauszüge
  offerten/2026/, rechnungen/2026/
  abschluss/2026/               ← Jahresrechnung, Fingerabdrücke nach dem Sperren
```

Firmendaten gehören nie in das buechli-Repo, sondern in ein eigenes, privates.

## Aufbewahrung nach GeBüV

Das Gesetz verlangt, dass Bücher und Belege 10 Jahre lesbar bleiben und nicht unbemerkt verändert werden können (Art. 3 und 9 GeBüV):

- **Nachvollziehbar:** Jede Änderung ist ein git-Commit mit Zeit und Person.
- **Unveränderbar nach dem Abschluss:** Beim Sperren bekommt jede Beleg-, Auszugs- und Journaldatei einen SHA-256-Fingerabdruck, git setzt einen Tag. Jede spätere Abweichung meldet die Prüfung als Fehler. Korrekturen gehören ins neue Jahr.
- **Lesbar:** Text und PDF, keine proprietären Formate.
- **Ausser Haus:** Das Repo an einem zweiten Ort sichern. Ein Cloud-Ordner allein gilt als veränderbarer Datenträger.

Technische Umsetzung, keine Rechtsberatung. Die GeBüV verlangt zusätzlich eine kurze Beschreibung der Organisation der Buchhaltung; diese README und die `CLAUDE.md` im Firmenordner sind ein guter Anfang.

## Was bewusst fehlt

MWST-Abrechnung (Pflicht erst ab CHF 100'000 Umsatz), Lohnbuchhaltung, Lager, Projekte, Zeiterfassung, Live-Bankanbindung, mehrere Benutzer mit Rechten. Wer das braucht, ist mit bexio, Banana oder einem Treuhänder besser bedient. Was Nutzerinnen und Nutzer an bexio schätzen und was sie stört: [docs/recherche-bexio.md](docs/recherche-bexio.md).

## Für Neugierige: was im Hintergrund läuft

Claude versteht, fragt nach und entscheidet mit dir. Das Programm `buechli` rechnet, prüft und erzeugt Dokumente: Zahlen müssen auf den Rappen stimmen, QR-Codes und camt-Dateien einer Norm folgen, und manches läuft ganz ohne Claude (Telegram-Bot, GitHub Action). Du musst diese Befehle nie selbst tippen.

| Befehl | Macht |
|---|---|
| `pruefen`, `stand`, `abfrage`, `ansehen` | Journal prüfen, Kurzstand als JSON, Abfragen, Fava im Browser |
| `import` | Bank- und Kartenauszüge abgleichen, Buchungen vorschlagen, Zahlungen Rechnungen zuordnen |
| `offerte`, `rechnung`, `wiederkehrend`, `offen`, `mahnung`, `versand` | Verkauf von der Offerte bis zur Mahnung |
| `zuordnen`, `mail` | Belege aus dem Eingang und aus Gmail den Buchungen zuordnen |
| `kurs` | Monatsmittelkurse des BAZG, im Journal festgehalten |
| `jahresrechnung`, `paket`, `sperren` | Abschluss, Treuhänder-Paket, GeBüV-Sperre |
| `telegram` | Telegram-Bot lokal (die Cloud-Variante liegt in `cloud/telegram-worker`) |

Installation von Hand: `uv tool install -e <Ordner>`; Hilfe: `buechli --help`. Tests: `uv run pytest`.

## Geplant

- Lesezugang für Treuhänder
- Weitere Banken beim Import testen

## Lizenz

MIT
