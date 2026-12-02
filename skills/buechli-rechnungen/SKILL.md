---
name: buechli-rechnungen
description: QR-Rechnungen mit buechli schreiben, verbuchen und nachverfolgen - einzelne Rechnungen, Serienrechnungen (z.B. an alle Vereinsmitglieder), wiederkehrende Rechnungen (Miete, Abo, Wartung), offene Posten und Mahnungen. Verwenden bei "Rechnung schreiben/stellen", "Offerte in Rechnung umwandeln", "wer hat noch nicht bezahlt", "offene Rechnungen", "mahnen", "Mahnung", "Rechnung jeden Monat", "Mitgliederbeiträge verrechnen".
---

# Rechnungen

Arbeitsordner ist der Firmenordner mit `main.beancount`. Voraussetzung: `firma.toml` (Absender, IBAN, Konten) und `kunden.toml`. Fehlt eins, zuerst mit dem Menschen ausfüllen (Vorlage in `vorlagen/firma/` des buechli-Plugins).

## Rechnung schreiben

1. **Kunde:** Steht er nicht in `kunden.toml`, nach Name, Strasse, Hausnummer, PLZ und Ort fragen und eintragen. Strasse und Hausnummer getrennt erfassen: QR-Rechnungen dürfen seit November 2025 nur noch strukturierte Adressen enthalten.
2. **Entwurf** als `eingang/rechnung-<kunde>.toml` schreiben:
   ```toml
   kunde = "primarschule-seen"
   datum = 2026-12-02                 # weglassen = heute
   titel = "Driftcart-Nachmittag Schulreise"
   waehrung = "CHF"                   # oder "EUR"
   [[position]]
   text = "Miete 6 Driftcarts, halber Tag"
   menge = 1
   preis = 450.00
   [[position]]
   text = "Betreuung vor Ort (Stunden)"
   menge = 2.5
   preis = 60.00
   konto = "Ertrag:3100-..."          # nur wenn nicht das Standardkonto aus firma.toml
   ```
   Preise und Texte nie erfinden. Was fehlt, fragst du nach. Frühere Rechnungen an denselben Kunden (`rechnungen/*/*.toml`) sind gute Vorlagen.
3. **Vorschau:** `buechli rechnung eingang/rechnung-<kunde>.toml --vorschau` legt ein PDF nach `eingang/`. Dem Menschen Positionen, Total und Fälligkeit zeigen und bestätigen lassen.
4. **Erstellen:** `buechli rechnung eingang/rechnung-<kunde>.toml`. Das vergibt die nächste Nummer, legt `rechnungen/<JAHR>/<NUMMER>.pdf` und `.toml` ab, bucht «Forderungen an Ertrag» mit QR-Referenz und Fälligkeit und löscht den Entwurf.
5. `buechli pruefen`, committen («Rechnung R-2026-007 an …»). Das PDF verschickt der Mensch selbst. Mit einem E-Mail-Werkzeug höchstens einen Entwurf vorbereiten, nie selbst senden.

Fremdwährung: Rechnungen in EUR werden zum Monatsmittelkurs des BAZG in CHF gebucht (`buechli kurs`). Den Originalbetrag hält die Buchung fest. Kommt die Zahlung, bucht der Import die Kursdifferenz separat.

## Serienrechnungen

Statt `kunde` entweder `kunden = ["a", "b"]` oder `segment = "verein"` (alle Kunden mit diesem `segment` in `kunden.toml`). Pro Kunde entsteht eine eigene Rechnung mit eigener Nummer. `{name}` im Titel wird durch den Kundennamen ersetzt. Vorher mit `--vorschau` die Liste zeigen.

## Wiederkehrende Rechnungen

Vorlage unter `rechnungen/wiederkehrend/<name>.toml` mit `intervall` (monatlich, quartalsweise, halbjaehrlich, jaehrlich), `start`, optional `ende` und `tag`. `{periode}` in Titel und Positionen wird zu «November 2026», «4. Quartal 2026» usw. Beispiel: `BEISPIEL.toml.txt` in der Vorlage.

- `buechli wiederkehrend` zeigt, was bis heute fällig und noch nicht erstellt ist.
- `buechli wiederkehrend --erstellen` erstellt und verbucht alles Fällige. Biete das zu Monatsbeginn an. Verpasste Perioden werden nachgeholt, deshalb die Liste vorher zeigen.

## Offene Posten und Zahlungen

- `buechli offen` listet offene Rechnungen mit Fälligkeit, Mahnstufe und «→ mahnbar».
- Zahlungen kommen über `buechli import` (Skill `buechli-import`). Eingänge werden über die QR-Referenz, die Rechnungsnummer im Text oder einen eindeutigen Betrag den Rechnungen zugeordnet. Teil- und Überzahlungen werden markiert.
- Zahlt ein Kunde bar oder per TWINT, die Zahlung von Hand buchen: Gegenkonto ist das Forderungskonto, mit `rechnung: "<NUMMER>"` als Metazeile. Sonst bleibt die Rechnung offen.
- Uneinbringlich: nach Rücksprache ausbuchen (Verluste aus Forderungen an Forderungen, mit `rechnung:`).

## Mahnen

1. `buechli offen`, die mahnbaren dem Menschen zeigen. Nachfragen, ob es Gründe gibt, nicht zu mahnen (Absprache, Reklamation).
2. `buechli mahnung <NUMMER>` erstellt die nächste Stufe (Zahlungserinnerung, 2. Mahnung, letzte Mahnung) als PDF mit QR-Zahlteil und neuer Frist. Mahngebühren aus `firma.toml` werden verbucht. Texte lassen sich pro Kundensegment in `firma.toml` anpassen.
3. `--trotzdem` nur, wenn der Mensch es ausdrücklich will.
4. Nach der letzten Mahnung: nicht selbst eskalieren. Betreibung entscheidet der Mensch.
