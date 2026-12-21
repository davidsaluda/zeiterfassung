# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Mutationsprobe Anmeldedienst und Fern-Anschluss (Dauerlauf 7): Jeder Test tötet einen Mutanten, den die übrigen Tests überleben ließen.
Der Mutant steht jeweils im Docstring."""
import http.client
import json
import os
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "anmeldedienst"))
from routen import anschluesse
from tests.test_sicherheit_handy_zugang import MitFreigabe


class FernGrenzen(MitFreigabe):
    """Was das Handy an 8794 nicht darf: beenden, ersetzen, einrichten, aktualisieren; und nur an der eigenen Adresse."""

    def roh(self, methode, pfad, keks, daten=None, host=None):
        """Anfrage an 8794 mit frei wählbarem Host-Kopf -> (Status, Körper als Text)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        kopf = {"Cookie": keks, **({"Content-Type": "application/json"} if daten is not None else {}), **({"Host": host} if host else {})}
        c.request(methode, pfad, body=json.dumps(daten) if daten is not None else None, headers=kopf)
        r = c.getresponse()
        text = r.read().decode("utf-8", "replace")
        c.close()
        return r.status, text

    def test_app_beenden_nicht_ueber_das_handy(self):
        """Mutant: „or self.fern“ aus POST /api/desktop/beenden gestrichen. Mit gesetztem Beenden-Haken antwortet 8794 trotzdem 404 und ruft ihn nie."""
        keks = self.einloesen()
        haken = mock.Mock()
        with mock.patch.object(anschluesse._oberflaeche["dienst"].RequestHandlerClass, "beenden", haken, create=True):
            status, _ = self.roh("POST", "/api/desktop/beenden", keks, {})
            time.sleep(0.8)
        self.assertEqual(status, 404)
        haken.assert_not_called()

    def test_zuruecksetzen_und_wiederherstellen_nur_am_rechner(self):
        """Mutant: eine der beiden Routen aus der Fern-Sperre gestrichen. Beide antworten am Handy 403, die Daten bleiben."""
        keks = self.einloesen()
        for pfad in ("/api/sicherung/wiederherstellen", "/api/werkseinstellungen"):
            with self.subTest(pfad=pfad):
                self.assertEqual(self.roh("POST", pfad, keks, {"bestaetigt": True})[0], 403)
        self.assertTrue(os.path.isfile(os.path.join(self.daten, "zeiterfassung.db")))

    def test_synchronisieren_einrichten_nicht_am_handy(self):
        """Mutant: „/api/abgleich“ in die Liste der erlaubten Fern-Wege aufgenommen. Das Handy darf die Freigabe nicht ausschalten."""
        keks = self.einloesen()
        self.assertEqual(self.roh("PUT", "/api/abgleich", keks, {"oberflaeche": False})[0], 403)
        self.assertIsNotNone(anschluesse.oberflaeche_stand(self.daten))

    def test_update_einstellen_nicht_am_handy(self):
        """Mutant: Fern-Sperre in PUT /api/update entfernt. Das Handy bekommt 403 und ändert nichts."""
        keks = self.einloesen()
        self.assertEqual(self.roh("PUT", "/api/update", keks, {"auto": False})[0], 403)

    def test_nur_die_eigene_adresse_gilt(self):
        """Mutanten: Host-Prüfung „nur IP“ oder „nur die erreichte Adresse“ entfernt. Name localhost und fremde IP gleicher Anschluss: 421."""
        keks = self.einloesen()
        self.assertEqual(self.roh("GET", "/api/version", keks)[0], 200)
        for host in (f"localhost:{self.port}", f"127.0.0.2:{self.port}", f"127.0.0.1:{self.port + 1}"):
            with self.subTest(host=host):
                self.assertEqual(self.roh("GET", "/api/version", keks, host=host)[0], 421)


if __name__ == "__main__":
    unittest.main()
