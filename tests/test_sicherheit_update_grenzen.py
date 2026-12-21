# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Update-Grenzen der CLAUDE.md als feste Zahlen (Mutation: ein Wert geändert, der Test wird rot): Gesamtfrist, Länge der Adresse, Größe der Signatur und der API-Antwort.
Alle Werte sind erfunden; es geht nichts ins Netz."""
import json
import os
import unittest
import urllib.request
from unittest import mock

from daten import update

NEU = "20261208.1200"
ADRESSE = f"https://github.com/davidsaluda/zeiterfassung-app/releases/download/v{NEU}/"


def antwort(**anhang) -> bytes:
    """Antwort der Release-Abfrage mit Paket und Signatur; anhang überschreibt Felder des Pakets bzw. der Signatur (sig_size, url)."""
    datei = update.DATEIEN["desktop"]
    return json.dumps({"tag_name": "v" + NEU, "assets": [
        {"name": datei, "size": 10, "browser_download_url": anhang.get("url", ADRESSE + datei)},
        {"name": datei + update.SIG, "size": anhang.get("sig_size", 10), "browser_download_url": ADRESSE + datei + update.SIG}]}).encode()


class Grenzen(unittest.TestCase):
    """Feste Grenzen des Update-Pfads."""

    def test_gesamtfrist_600_sekunden_und_64_mib(self):
        self.assertEqual(update.ZEITLIMIT_GESAMT, 600)
        self.assertEqual(update.MAX_PAKET, 64 * 1024 * 1024)
        self.assertEqual(update.MAX_WEITER, 3)

    def test_adresse_hoechstens_2048_zeichen(self):
        lang = ADRESSE + "a" * (update.MAX_URL - len(ADRESSE))
        self.assertEqual(len(lang), 2048)
        self.assertEqual(update.MAX_URL, 2048)
        self.assertTrue(update._adresse_erlaubt(lang, update._quelle()))
        self.assertFalse(update._adresse_erlaubt(lang + "a", update._quelle()))

    def test_anhang_mit_zu_langer_adresse_zaehlt_nicht(self):
        zu_lang = ADRESSE + "a" * update.MAX_URL
        self.assertIsNone(update.paket_aus(antwort(url=zu_lang), NEU, "desktop"))
        self.assertIsNotNone(update.paket_aus(antwort(), NEU, "desktop"))

    def test_signatur_hoechstens_1024_bytes(self):
        paket = update.paket_aus(antwort(), NEU, "desktop")
        quelle = update._quelle()
        self.assertEqual(update.MAX_SIG, 1024)
        update._paket_pruefen(dict(paket, sig_groesse=1024), "desktop", quelle)
        for falsch in (1025, 0, True):
            with self.subTest(sig_groesse=falsch), self.assertRaises(update.UpdateFehler):
                update._paket_pruefen(dict(paket, sig_groesse=falsch), "desktop", quelle)

    def test_antwort_hoechstens_256_kib(self):
        self.assertEqual(update.MAX_ANTWORT, 256 * 1024)
        gut = json.dumps({"tag_name": "v" + NEU, "x": "a" * (update.MAX_ANTWORT - 40)}).encode()
        self.assertLessEqual(len(gut), update.MAX_ANTWORT)
        self.assertEqual(update.tag_lesen(gut), NEU)
        self.assertIsNone(update.tag_lesen(gut + b" " * (update.MAX_ANTWORT - len(gut) + 1)))

    def test_spiegel_nur_auf_dem_eigenen_rechner(self):
        self.assertEqual(update.SPIEGEL_HOSTS, {"127.0.0.1"})
        for adresse in ("http://10.0.0." + "5:9", "http://example.invalid:9", "http://127.0.0.1", "http://nutzer@127.0.0.1:9", "http://127.0.0.1:9/pfad"):
            with self.subTest(adresse=adresse), mock.patch.dict(os.environ, {update.SPIEGEL: adresse}), mock.patch.object(update, "VERSION", update.PRUEFVERSION):
                self.assertEqual(update._quelle()["api"], update.RELEASE_API)

    def test_anfragen_neutral_ohne_token_version_und_geraetekennung(self):
        """Abfrage und Laden senden nur Accept und einen festen User-Agent; mitgeschnitten an der Anfrage selbst, nicht an der Konstante."""
        self.assertEqual(update.KOPF["User-Agent"], "Zeiterfassung")
        self.assertEqual(update.KOPF_LADEN["User-Agent"], "Zeiterfassung")
        echt = urllib.request.Request
        gesehen = []

        def merken(*a, **k):
            """Merkt die Kopfzeilen jeder Anfrage und bricht dann ab (nichts geht ins Netz)."""
            gesehen.append(dict(k.get("headers") or {}))
            return echt(*a, **k)
        ziel = f"{ADRESSE}{update.DATEIEN['desktop']}"
        with mock.patch.object(urllib.request, "Request", merken), mock.patch.object(urllib.request, "build_opener", return_value=mock.Mock(open=mock.Mock(side_effect=OSError("kein Netz")))):
            with self.assertRaises(OSError):
                update._anfrage(update.RELEASE_API)
            with self.assertRaises(update.UpdateFehler):
                update._holen(ziel, os.devnull + ".x", 10)
        self.assertEqual(len(gesehen), 2)
        for kopf in gesehen:
            self.assertEqual(set(kopf), {"Accept", "User-Agent"})


if __name__ == "__main__":
    unittest.main()
