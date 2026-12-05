import shutil
from pathlib import Path

import pytest

VORLAGE = Path(__file__).parent.parent / "vorlagen" / "firma"


@pytest.fixture
def firma(tmp_path, monkeypatch):
    """Testfirma aus der Vorlage, Jahr 2026, mit Stammkapital, Kunden und Firmendaten."""
    ordner = tmp_path / "testfirma"
    shutil.copytree(VORLAGE, ordner)
    (ordner / "journal" / "JAHR.beancount").rename(ordner / "journal" / "2026.beancount")
    for p in list(ordner.rglob("*.beancount")) + list(ordner.rglob("*.toml")):
        p.write_text(p.read_text().replace("{{FIRMA}}", "Test GmbH").replace("{{JAHR}}", "2026"))
    f = ordner / "firma.toml"
    f.write_text(f.read_text()
                 .replace('strasse = ""', 'strasse = "Bachtelstrasse"', 1)
                 .replace('hausnummer = ""', 'hausnummer = "25c"', 1)
                 .replace('plz = ""', 'plz = "8400"', 1)
                 .replace('ort = ""', 'ort = "Winterthur"', 1)
                 .replace('iban = ""', 'iban = "CH9300762011623852957"', 1))
    (ordner / "kunden.toml").write_text('''
[schule-seen]
name = "Primarschule Seen"
strasse = "Schulweg"
hausnummer = "1"
plz = "8405"
ort = "Winterthur"
segment = "schule"

[tv-toess]
name = "Turnverein Töss"
strasse = "Zürcherstrasse"
hausnummer = "100"
plz = "8406"
ort = "Winterthur"
segment = "verein"

[cafe-berlin]
name = "Café Kreuzberg GmbH"
strasse = "Oranienstrasse"
hausnummer = "5"
plz = "10999"
ort = "Berlin"
land = "DE"
''')
    with open(ordner / "journal" / "2026.beancount", "a") as j:
        j.write('''
2026-01-05 * "Gründung" "Einzahlung Stammkapital"
  Aktiven:1020-Bank                     20000.00 CHF
  Eigenkapital:2800-Stammkapital       -20000.00 CHF
''')
    monkeypatch.chdir(ordner)
    return ordner
