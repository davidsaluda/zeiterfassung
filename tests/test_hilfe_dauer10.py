# © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Die Hilfe erklärt die Änderungen des Dauer-Debugs (Eingaben, Synchronisieren, Zeitumstellung, Feiertag, Export, Anmeldedienst)."""
import os
import re
import unittest

import server

WEB = os.path.join(os.path.dirname(server.__file__), "web")


def eintrag(schluessel):
    """Zeile eines Hilfe-Eintrags aus app/web/seiten/hilfe.js."""
    with open(os.path.join(WEB, "seiten", "hilfe.js"), encoding="utf-8") as f:
        return re.search(r"^  %s: \{.*$" % schluessel, f.read(), re.M).group(0)


class HilfeDauer10(unittest.TestCase):
    """Je Änderung ein Satz im passenden Eintrag."""

    def test_ganze_zahlen_und_datum(self):
        """Regeln: meist ganze Zahlen, Frist und Stichtag als TT.MM. (geändert 21.12.2026: Daten sind Datumsfelder)."""
        e = eintrag("gueltigkeit")
        self.assertIn("ganze Zahlen", e)
        self.assertIn("TT.MM.", e)

    def test_server_adresse_port(self):
        """Sync: Adresse des eigenen Servers mit Port 1 bis 65535."""
        self.assertIn("1 bis 65535", eintrag("sync"))

    def test_beschaedigte_datei_neu_abgelegt(self):
        """Sync: beschädigte eigene Datei legt die App neu ab."""
        self.assertRegex(eintrag("sync"), r"beschädigt[^<]*neu ab")

    def test_zukunft_haelt_nicht_an(self):
        """Sync: eine Zeit in der Zukunft hält die Sicherung nicht an."""
        self.assertRegex(eintrag("sync"), r"zurückgestellt[^<]*nicht an")

    def test_zeitumstellung_doppelte_stunde(self):
        """Zeiten: in der Herbstnacht zählt die doppelte Stunde."""
        self.assertIn("doppelte Stunde", eintrag("tag_blatt"))

    def test_abschnitt_stunden_je_tag(self):
        """Abschnitt: die Summe der Stunden je Tag zählt, nicht das Feld Wochenstunden."""
        self.assertRegex(eintrag("abschnitte"), r"Summe[^<]*Wochenstunden")

    def test_tag_der_arbeit(self):
        """Feiertag 01.05. heißt Tag der Arbeit, eigener am selben Tag wird abgewiesen."""
        e = eintrag("eigene_feiertage")
        self.assertIn("Tag der Arbeit", e)
        self.assertRegex(e, r"Doppelung|doppelt")

    def test_excel_ungueltige_zahl(self):
        """Export: ungültige Zahl wird eine leere Zelle."""
        self.assertRegex(eintrag("export"), r"ungültige Zahl[^<]*leer")

    def test_papierkorb_fehlermeldung(self):
        """Papierkorb: Fehler beim Löschen nennt das Datum."""
        self.assertRegex(eintrag("datenschutz"), r"Endgültig löschen.*nicht klappt[^<]*Datum")

    def test_familientage_schalter(self):
        """Familientage: abgelehnter Schalter springt zurück."""
        self.assertIn("springt der Schalter zurück", eintrag("familientage"))

    def test_sperren_entwertet_links(self):
        """Admin: Sperren entwertet offene Links, Wartezeiten nach zurückgestellter Uhr."""
        e = eintrag("admin")
        self.assertRegex(e, r"sperrst[^<]*Links")
        self.assertRegex(e, r"Uhr[^<]*zurückgestellt")


if __name__ == "__main__":
    unittest.main()
