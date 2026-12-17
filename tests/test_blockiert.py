# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Prüft die Tabelle „Blockiert (braucht den Entwickler)“ in OPTIMIERUNG.md: Ihre Schritte nennen nur Skripte aus dem Repo.
Skripte im Temp-Bereich verschwinden beim Aufräumen, der Schritt ginge dann nicht mehr."""
import os
import re
import unittest

STAMM = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OPTIMIERUNG = os.path.join(STAMM, "OPTIMIERUNG.md")
KOPF_BLOCKIERT = "**Blockiert (braucht den Entwickler)**"
SKRIPT = re.compile(r"[\w.-]+\.py\b")
GESCHLOSSEN = ("Play Store", "signieren", "echten Geräten", "am Gerät")
CODE = re.compile(r"`[^`]*`")                            # Befehle und Dateinamen (etwa `signieren.py anlegen`) sind kein geschlossener Punkt


def blockiert_zeilen() -> list:
    """Tabellenzeilen unter KOPF_BLOCKIERT in OPTIMIERUNG.md, bis zur ersten Zeile außerhalb der Tabelle. -> Zeilen"""
    with open(OPTIMIERUNG, encoding="utf-8") as f:
        zeilen = f.read().split("\n")
    start = zeilen.index(KOPF_BLOCKIERT) + 1
    tabelle = []
    for zeile in zeilen[start:]:
        if not zeile.startswith("|"):
            break
        tabelle.append(zeile)
    return tabelle


def repo_skripte() -> set:
    """Dateinamen aller Python-Skripte im Repo (ohne .git und build). -> Namen"""
    namen = set()
    for ordner, unter, dateien in os.walk(STAMM):
        unter[:] = [u for u in unter if u not in (".git", "build")]
        namen.update(d for d in dateien if d.endswith(".py"))
    return namen


@unittest.skipUnless(os.path.exists(OPTIMIERUNG), "OPTIMIERUNG.md fehlt (GitHub-Kopie)")
class BlockiertNurRepoSkripte(unittest.TestCase):
    """Jedes in einem Blockiert-Schritt genannte Skript liegt im Repo."""

    def test_skripte_liegen_im_repo(self):
        """Ein Skript außerhalb des Repos (etwa in einem Temp-Ordner) macht den Schritt nach dem Aufräumen unausführbar."""
        zeilen = blockiert_zeilen()
        self.assertTrue(zeilen, "Tabelle Blockiert nicht gefunden")
        vorhanden = repo_skripte()
        fremd = sorted({s for z in zeilen for s in SKRIPT.findall(z)} - vorhanden)
        self.assertEqual(fremd, [])

    def test_keine_geschlossenen_punkte(self):
        """Entscheidung des Entwicklers 02.12.2026: App bleibt frei (Quelltext öffentlich, Source Available), Android-Rückmeldungen über Issues.
        Play Store, Signieren der Windows-App und echte Geräte sind darum nicht mehr blockiert."""
        zeilen = blockiert_zeilen()
        treffer = [z for z in zeilen for wort in GESCHLOSSEN if wort in CODE.sub("", z)]
        self.assertEqual(treffer, [])


if __name__ == "__main__":
    unittest.main()
