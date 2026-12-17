# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Hilfe- und Textfunde vom 15.12.2026: Die sichtbaren Sätze sagen, was der Code tut (Datenschutz, Zu tun, Quote-Karte, Passwort-Regeln,
Meldungen des Anmeldedienstes). Geprüft wird nur der Wortlaut im Quelltext."""
import os
import unittest

WURZEL = os.path.join(os.path.dirname(__file__), "..")


def lesen(*teile: str) -> str:
    """Inhalt einer Datei relativ zum Stammordner."""
    with open(os.path.join(WURZEL, *teile), encoding="utf-8") as f:
        return f.read()


def hilfe_abschnitt(schluessel: str) -> str:
    """Die eine Zeile des Hilfe-Abschnitts schluessel aus hilfe.js."""
    return next(z for z in lesen("app", "web", "seiten", "hilfe.js").splitlines() if z.startswith(f"  {schluessel}: {{"))


class Datenschutz(unittest.TestCase):
    """Abschnitt datenschutz der Hilfe."""

    def setUp(self):
        """Liest den Abschnitt einmal je Test."""
        self.text = hilfe_abschnitt("datenschutz")

    def test_token_geht_verschluesselt_mit_dem_koppel_paket(self):
        self.assertNotIn("Das Token bleibt auf deinem Gerät.", self.text)
        self.assertIn("Das Token bleibt auf deinen Geräten. Beim Koppeln geht es nur verschlüsselt im Koppel-Paket an dein anderes Gerät.", self.text)

    def test_web_app_spricht_auch_mit_github(self):
        self.assertIn("Sie spricht nur mit dem Server, der sie ausliefert, und, wenn du es einrichtest, mit GitHub (siehe oben).", self.text)

    def test_github_es_einrichten(self):
        """„Synchronisieren“ ist ein Vorgang: „wenn du es einrichtest“, nicht „sie“."""
        self.assertIn("<b>Synchronisieren über GitHub</b>, nur wenn du es einrichtest:", self.text)
        self.assertNotIn("wenn du sie einrichtest", self.text)

    def test_anmeldungen_mit_geraetename_der_apps(self):
        self.assertIn("nur grob die Art. Beispiele sind „Browser · Chrome · Windows“ oder „Android-App“. Bei Apps merkt er sich dazu den Gerätenamen.", self.text)

    def test_adressen_gegen_raten(self):
        for satz in ("zählt der Anmeldedienst je Adresse falsche Passwörter und Links, Anfragen bei „Passwort vergessen“ und neue Konten. Bei IPv6 zählt er nur den Netzanteil",
                     "Nach einer Anmeldung merkt er sich 30 Tage lang, von welcher Adresse du dich angemeldet hast.",
                     "nur im Arbeitsspeicher",
                     "höchstens eine Stunde"):
            self.assertIn(satz, self.text)

    def test_openssl_mit_namen_der_fassungen(self):
        self.assertNotIn("Server-Fassung", self.text)
        self.assertIn("Die Windows-App, die Android-App und der Server (Docker) nutzen dafür OpenSSL.", self.text)


class Hilfe(unittest.TestCase):
    """Übrige Abschnitte der Hilfe."""

    def test_zutun_nennt_die_probe(self):
        self.assertIn("Ist die Nachtsicherung oder ihre Probe fehlgeschlagen, steht das sofort rot da", hilfe_abschnitt("zutun"))

    def test_quote_karten_ausblendbar_nur_auf_dem_live_stand(self):
        self.assertIn("stehen auf dem Live-Stand und auf den Seiten Monat und Jahr. Auf dem Live-Stand blendest du sie unter „Kacheln anpassen“ aus.",
                      hilfe_abschnitt("quote_ampel"))


class Meldungen(unittest.TestCase):
    """Feste Meldungen in Oberfläche und Anmeldedienst."""

    def test_passwort_regeln_ohne_aendern(self):
        self.assertIn('const PW_REGELN_HINWEIS = "Gilt für neue Passwörter beim Anlegen, Festlegen und Zurücksetzen. Bestehende Passwörter bleiben gültig.";',
                      lesen("app", "web", "seiten", "einstellungen_geraete.js"))

    def test_anmeldedienst_sperre_und_versand(self):
        a = "".join(lesen("anmeldedienst", n) for n in os.listdir(os.path.join(WURZEL, "anmeldedienst")) if n.endswith(".py"))   # alle Teile
        self.assertIn('TEXT_GESPERRT = "Zu viele Fehlversuche. Bitte später noch einmal versuchen (höchstens eine Stunde)."', a)
        self.assertIn('TEXT_MAIL_GESTOERT_AENDERN = "E-Mail-Versand gestört. Bitte später noch einmal versuchen."', a)

    def test_lese_sperre_nennt_ihre_dauer(self):
        """Die Lese-Sperre der Ablage endet spätestens LESE_FENSTER nach dem ersten falschen Nachweis (ziele._lese_fehler_zaehlen)."""
        from daten import sicherung
        from routen import ziele
        self.assertNotIn("in einigen Minuten", sicherung.LESE_GESPERRT)
        self.assertIn(f"(höchstens {ziele.LESE_FENSTER // 60} Minuten)", sicherung.LESE_GESPERRT)


@unittest.skipUnless(os.path.isfile(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "alles_bauen.py")),
                     "nur im Quellprojekt (in der Weitergabe ist README.md die WEITERGABE)")
class Readme(unittest.TestCase):
    """README, Abschnitt Sicherheit: was der Anmeldedienst gegen Raten speichert."""

    def test_sperren_datei_und_speicher(self):
        """Die Zeile zum Anmeldedienst nennt Datei, Dauer der Sperren und was nur im Speicher liegt."""
        zeile = next(z for z in lesen("README.md").splitlines() if z.startswith("- **Anmeldedienst (seit 10.12.2026"))
        for teil in ("`sperren.json`", "nur laufende Sperren", "jede höchstens 1 h", "IPv6 als /64", "30 Tage, `BEKANNT_DAUER`", "nur im Speicher"):
            self.assertIn(teil, zeile)


if __name__ == "__main__":
    unittest.main()
