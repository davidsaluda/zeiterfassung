# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""GitHub-Ziel der CLAUDE.md als feste Werte (Mutation: ein Wert geändert, der Test wird rot): nur api.github.com, Repo und Token nur in der erlaubten Form
(nichts, was Adresse oder Kopfzeile verändert), nur ein fein abgestuftes Token. Alle Werte sind erfunden; es geht nichts ins Netz."""
import unittest
from unittest import mock

from daten import sicherung
from routen import ziele

TOKEN = "github_pat_" + "A1b2C3d4" * 3


class Adresse(unittest.TestCase):
    """Die einzige fremde Adresse."""

    def test_nur_api_github_com(self):
        self.assertEqual(sicherung.GITHUB_API, "https://api.github.com")
        self.assertEqual(sicherung.GitHubZiel.api, "https://api.github.com")

    def test_anfrage_geht_an_api_github_com_mit_repo_im_pfad(self):
        gesehen = []

        def senden(methode, adresse, kopf, koerper, warten, antwort_kopf=None):
            """Merkt die Adresse und antwortet wie GitHub auf die Repo-Abfrage."""
            gesehen.append(adresse)
            return 200, b'{"private": true}'
        with mock.patch.object(sicherung, "_netz_anfrage", senden):
            sicherung.GitHubZiel("ich/daten", TOKEN).pruefen()
        self.assertEqual(gesehen, ["https://api.github.com/repos/ich/daten"])


class Angaben(unittest.TestCase):
    """Repo und Token werden als ganze Zeichenkette geprüft."""

    def test_gutes_repo_und_token(self):
        self.assertEqual(ziele._github_angaben({"repo": " ich/zeiterfassung-daten ", "token": TOKEN + " "}), ("ich/zeiterfassung-daten", TOKEN))

    def test_repo_nie_ein_pfad_und_ohne_zeichen_fuer_adresse_oder_kopf(self):
        for repo in ("..", "ich/..", "ich/.", "ich/a/b", "/ich/daten", "ich/daten?x=1", "ich/daten#a", "ich/da ten", "ich/daten\nX: 1", "ich@host/daten",
                     "-ich/daten", "ich/", "/daten", "ich/" + "a" * 101, "a" * 40 + "/daten", "http://host/a/b", "ich\\daten", "ich/da%2Fta", ""):
            with self.subTest(repo=repo), self.assertRaises(ValueError):
                ziele._github_angaben({"repo": repo, "token": TOKEN})

    def test_token_nur_buchstaben_ziffern_unterstrich(self):
        for token in ("", "kurz", "github_pat_" + "a" * 5, TOKEN + "\nX: 1", TOKEN[:20] + " " + TOKEN[21:], TOKEN + "!", TOKEN + "ä", "a" * 256):
            with self.subTest(token=token), self.assertRaises(ValueError):
                ziele._github_angaben({"repo": "ich/daten", "token": token})

    def test_falsche_typen(self):
        for w in (None, "ich/daten", [], {"repo": "ich/daten"}, {"token": TOKEN}, {"repo": 1, "token": TOKEN}, {"repo": "ich/daten", "token": None}):
            with self.subTest(w=w), self.assertRaises(ValueError):
                ziele._github_angaben(w)


class Verbinden(unittest.TestCase):
    """Nur ein fein abgestuftes Token und nur ein privates Repo; das Token steht in keiner Fehlermeldung."""

    def test_klassisches_token_vor_jeder_anfrage_abgelehnt(self):
        with mock.patch.object(sicherung.GitHubZiel, "pruefen", side_effect=AssertionError("keine Anfrage")):
            with self.assertRaises(ziele.Fehler) as f:
                ziele.github_verbinden({"repo": "ich/daten", "token": "ghp_" + "A1b2C3d4" * 3})
        self.assertNotIn("ghp_A1b2", str(f.exception))

    def test_oeffentliches_repo_abgelehnt(self):
        with mock.patch.object(sicherung.GitHubZiel, "pruefen", return_value={"privat": False, "schreiben": True}), self.assertRaises(ziele.Fehler) as f:
            ziele.github_verbinden({"repo": "ich/daten", "token": TOKEN})
        self.assertEqual(str(f.exception), ziele.GITHUB_OEFFENTLICH)

    def test_token_ohne_schreibrecht_abgelehnt(self):
        with mock.patch.object(sicherung.GitHubZiel, "pruefen", return_value={"privat": True, "schreiben": False}), self.assertRaises(ziele.Fehler):
            ziele.github_verbinden({"repo": "ich/daten", "token": TOKEN})

    def test_fehler_der_probe_ohne_token(self):
        for fehler in (OSError(TOKEN), sicherung.GitHubFehler("GitHub: " + TOKEN)):
            with self.subTest(fehler=type(fehler).__name__), mock.patch.object(sicherung.GitHubZiel, "pruefen", side_effect=fehler):
                with self.assertRaises(ziele.Fehler) as f:
                    ziele.github_verbinden({"repo": "ich/daten", "token": TOKEN})
                self.assertNotIn(TOKEN, str(f.exception))


if __name__ == "__main__":
    unittest.main()
