# Was Leute von bexio wollen

Auswertung von rund 580 öffentlichen Bewertungen und Diskussionen, gesammelt am 2. Dezember 2026 über Apify:

| Quelle | Anzahl | Bemerkung |
|---|---:|---|
| Trustpilot | 347 | Schnitt 2.6 Sterne; 205 × 1 Stern, 98 × 5 Sterne; 263 deutsch, 49 englisch, 35 französisch |
| Capterra | 22 | mit Pro, Contra, Wechselgründen und Alternativen |
| App Store / Google Play | 24 | App bexio Go |
| Reddit | 195 | Beiträge und Kommentare mit «bexio» |

**Verzerrung:** Trustpilot ist stark negativ. Gleichzeitig kamen 62 der 98 Fünf-Stern-Bewertungen allein im November 2025, meist als Einzeiler. Das deutet auf eine Einladungskampagne hin. Rund 60 % der Reddit-Treffer sind neutrale Empfehlungen oder haben mit dem Thema nichts zu tun. Die Zahlen unten sind von Hand ausgezählte Näherungen.

## Was geschätzt wird

| Thema | ca. Erwähnungen |
|---|---:|
| Einfach, auch ohne Buchhaltungswissen | 70 (viele aus der Welle im Nov. 2025) |
| Netter Support, einzelne Mitarbeitende namentlich gelobt | 30 |
| Offerten und Rechnungen an einem Ort | 20 |
| Schweizer Pflichten aus einer Hand (MWST, QR, Lohn) | 20 |
| Der Treuhänder kennt es | 10 |
| Lohnmodul für 2–3 Angestellte | 8 |
| Belege per App scannen | 5 |

## Was stört

| Thema | ca. | Worum es geht |
|---|---:|---|
| Support | 110 | Lange Warteschleifen, Tickets ohne Lösung geschlossen, Textbausteine. Beim Verkauf kommt man dagegen sofort durch. |
| Vertrag und Kündigung | 75 | Automatische Jahresverlängerung, rasch Inkasso, Testphase wird zum Abo, Kündigung nur im Konto, nach Kündigung sind die Daten weg (Wiederherstellung CHF 400) |
| Bugs | 50 | Bankanbindung importiert doppelt oder lässt Buchungen aus, falsche MWST- und Fremdwährungsbeträge, E-Mail-Versand im März 2026 tagelang ausgefallen |
| Fehlende Funktionen | 45 | siehe unten |
| Preis und Pakete | 40 | Starter abgeschafft, ungefragt auf Advanced umgestellt (2026), rund 20 % teurer, Funktionen in teurere Pakete verschoben |
| Oberfläche und App | 35 | Wirkt veraltet, viele Klicks, langsame App, die neue Navigation 2026 gilt als Kosmetik |
| Datenbindung | 15 | Kein Gesamtexport, Belege nur einzeln herunterladbar, Backups kosten extra |

Die Ein-Stern-Bewertungen nehmen zu: 2022: 21, 2023: 46, 2024: 38, 2025: 39, 2026: 54. Im Jahr 2026 kündigen auffällig viele langjährige Kunden.

## Wohin sie wechseln

Banana (ca. 12 Erwähnungen, gelobt für Regeln beim Bankimport und den Preis), Abacus (ca. 10, als «Upgrade»), AbaNinja/swiss21 (ca. 8), Odoo/ERPNext (ca. 6, Technikaffine), Klara und Milkee (je ca. 5), QuickBooks (ca. 4), Cashctrl (ca. 3), dazu Einzelnennungen.

## Konkrete Wünsche

- Wiederkehrende Rechnungen, die wirklich automatisch laufen; Serienrechnungen für Vereine
- Bankimport (camt.053) mit Duplikaterkennung und Zuordnungsregeln
- Fremdwährung korrekt: Monatsmittelkurse der ESTV, Kursdifferenzen ausbuchen
- Buchungstexte nach dem Bankabgleich ändern können; Belegnummern; Perioden sperren; Buchungen nicht spurlos löschbar
- Audit-Log («wer hat was gebucht»)
- Vollexport, Backup, GeBüV-konforme Archivierung
- Mahntexte je Kundensegment
- Journal als PDF, brauchbare Auswertungen, Budget, Kostenstellen
- Mehrere Firmen, Holding
- Kreditoren-Gutschriften, Vorauszahlungen
- Bedienung in natürlicher Sprache: Ein Nutzer hat eine MCP-Anbindung für bexio gebaut, ein anderer automatisiert bexio per KI über die API.

## Was das für buechli heisst

1. **Was wir automatisch mitbringen:** Preis, Vertrag und Datenbindung sind zusammen rund 40 % der negativen Stimmen. buechli hat kein Abo, keine Verlängerung und kein Inkasso. Die Daten sind Text und PDF in git, ein Vollexport ist also selbstverständlich. `git log` ist das Protokoll aller Änderungen, und `buechli sperren` ist die Periodensperre.
2. **Bankimport mit Duplikaterkennung und Regeln** ist der häufigste funktionale Wunsch → `buechli import`.
3. **Korrektheit vor Funktionen:** Jede Zahl muss sich prüfen lassen (`buechli pruefen`, Tests), nicht nur dem Urteil des Sprachmodells überlassen sein.
4. **Die Skills ersetzen den Support.** Sie müssen erklären, was sie gebucht haben, Unsicherheit offenlegen und an einen Treuhänder übergeben können (`buechli paket`).
5. **Wiederkehrende Rechnungen, Serienrechnungen, Mahnungen mit Segmenttexten, Fremdwährung mit den Kursen der ESTV** → `buechli-rechnungen`, `buechli kurs`.
6. **Dealbreaker für Nicht-Techniker:** Terminal und git, kein Zugang für den Treuhänder, keine Belegerfassung per Handy, kein Lohn. Erste Zielgruppe sind deshalb technikaffine Einzelfirmen und GmbHs mit 0–2 Personen.
