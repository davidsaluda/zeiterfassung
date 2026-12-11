# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""S7 (Entscheidung des Entwicklers 09.12.2026): GitHub als Speicherort nur mit privatem Repo und fein abgestuftem Token (github_pat_…).
Ein öffentliches Repo gäbe die verschlüsselten Dateien jedem zum Raten; ein klassisches Token (ghp_…) deckt alle Repos des Kontos ab.
Ohne Netz: Die Probe bei GitHub ist ersetzt."""
import json
import os
import tempfile
import unittest
import unittest.mock

from daten import sicherung
from routen import kopplung, ziele
from routen.eingabe import Fehler

REPO = "pruef-konto/pruef-daten"
FEIN = "github_pat_" + "A1b2" * 10                         # Testwert, nie ein echtes Token
KLASSISCH = "ghp_" + "0" * 36                              # Testwert, nie ein echtes Token


def mit_probe(privat: bool = True, schreiben: bool = True):
    """Ersetzt die Probe bei GitHub durch eine feste Antwort."""
    return unittest.mock.patch.object(sicherung.GitHubZiel, "pruefen", lambda ziel: {"privat": privat, "schreiben": schreiben})


class NurPrivatUndFein(unittest.TestCase):
    """github_verbinden nimmt nur ein privates Repo und ein fein abgestuftes Token."""

    def test_privat_mit_feinem_token_verbunden(self):
        with mit_probe():
            angaben = ziele.github_verbinden({"repo": REPO, "token": FEIN})
        self.assertEqual((angaben["github_repo"], angaben["github_token"], angaben["github_privat"]), (REPO, FEIN, True))

    def test_oeffentliches_repo_abgelehnt(self):
        with mit_probe(privat=False), self.assertRaises(Fehler) as f:
            ziele.github_verbinden({"repo": REPO, "token": FEIN})
        self.assertEqual(str(f.exception), ziele.GITHUB_OEFFENTLICH)
        self.assertIn("privat", ziele.GITHUB_OEFFENTLICH)

    def test_klassisches_token_abgelehnt_ohne_anfrage_bei_github(self):
        gefragt = []
        with unittest.mock.patch.object(sicherung.GitHubZiel, "pruefen", lambda ziel: gefragt.append(1)), self.assertRaises(Fehler) as f:
            ziele.github_verbinden({"repo": REPO, "token": KLASSISCH})
        self.assertEqual(str(f.exception), ziele.GITHUB_NUR_FEIN)
        self.assertIn("github_pat_", ziele.GITHUB_NUR_FEIN)
        self.assertEqual(gefragt, [])

    def test_meldungen_nennen_das_token_nie(self):
        for meldung in (ziele.GITHUB_OEFFENTLICH, ziele.GITHUB_NUR_FEIN):
            self.assertNotIn(KLASSISCH, meldung)
            self.assertNotIn(FEIN, meldung)
    def test_hinweis_bei_verbundenem_oeffentlichem_repo(self):
        """Schon verbundene öffentliche Repos bleiben verbunden; der Hinweis sagt, dass neu verbinden nur mit einem privaten geht."""
        with open(os.path.join(os.path.dirname(sicherung.__file__), "..", "web", "darstellung.js"), encoding="utf-8") as f:
            js = f.read()
        self.assertIn("<b>Dieses Repo ist öffentlich.</b> Jeder kann deine verschlüsselten Sync-Dateien abrufen. Stelle es bei GitHub auf privat; "
                      "neu verbinden geht nur mit einem privaten Repo.", js)


class KoppelnNurPrivatUndFein(unittest.TestCase):
    """Koppeln übernimmt die GitHub-Verbindung des anderen Geräts ohne Probe bei GitHub: Auch dort nur ein fein abgestuftes Token und kein Repo,
    das das andere Gerät als öffentlich kennt. Sonst bleibt der GitHub-Teil weg, der Schlüssel kommt trotzdem, und die Antwort nennt den Grund."""

    def setUp(self):
        """Wegwerf-Ordner für das annehmende Gerät; Inhalt wie vom anderen Gerät, mit Passwort-Schlüssel."""
        self.t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.t.cleanup)
        self.ordner = self.t.name
        self.basis = {"salz": "11" * 16, "schluessel": "22" * 64, "runden": sicherung.RUNDEN_MIN}

    def merken(self, token, privat=True) -> str:
        """Koppelt mit einem Inhalt samt GitHub-Angaben -> Hinweis von _koppel_merken."""
        inhalt = json.dumps({**self.basis, "github": {"repo": REPO, "token": token, "privat": privat}}).encode()
        return kopplung._koppel_merken(self.ordner, inhalt, uebernehmen=True)

    def test_feines_token_privates_repo_uebernommen(self):
        self.assertEqual(self.merken(FEIN), "")
        g = sicherung.geraet_lesen(self.ordner)
        self.assertEqual((g["github_repo"], g["github_token"], g["github_privat"]), (REPO, FEIN, True))

    def test_klassisches_token_nicht_uebernommen(self):
        self.assertEqual(self.merken(KLASSISCH), ziele.GITHUB_NUR_FEIN)
        g = sicherung.geraet_lesen(self.ordner)
        self.assertEqual((g["github_repo"], g["github_token"], g["schluessel"]), ("", "", self.basis["schluessel"]))

    def test_oeffentliches_repo_nicht_uebernommen(self):
        self.assertEqual(self.merken(FEIN, privat=False), ziele.GITHUB_OEFFENTLICH)
        self.assertEqual(sicherung.geraet_lesen(self.ordner)["github_repo"], "")


if __name__ == "__main__":
    unittest.main()
