# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging 29.11.2026, Team Kopfzeilen: Jede Antwort des Dienstes (Daten, Fehler, Umleitung, 304) trägt die Schutz-Kopfzeilen,
Antworten mit Daten werden nie gespeichert (no-store). Die Kopfzeilen selbst prüft tests/test_sicherheit.py (test_kopfzeilen, Kamera, Anmeldedienst)."""
import http.client
import shutil
import tempfile
import threading
import unittest

import server
from tests.vorlage import SERVER_TAKT

DATEN_PFADE = ("/api/konfig", "/api/heute", "/api/stempel", "/api/export.json", "/api/sicherung/info")


class KopfzeilenJederAntwort(unittest.TestCase):
    """Ein Dienst mit leerer Datenbank in einem Wegwerf-Ordner."""

    @classmethod
    def setUpClass(cls):
        """Startet einen Server mit leerer Datenbank in einem Wegwerf-Ordner."""
        cls.ordner = tempfile.mkdtemp()
        cls.httpd, cls.db = server.erstellen(cls.ordner, 0)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        """Stoppt den Server und räumt den Wegwerf-Ordner weg."""
        cls.httpd.shutdown()
        cls.httpd.server_close()
        shutil.rmtree(cls.ordner, True)

    def kopf(self, methode: str, pfad: str, kopf: dict = None) -> tuple:
        """Anfrage -> (Status, Kopfzeilen mit kleinen Namen)."""
        v = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            v.request(methode, pfad, headers=kopf or {})
            r = v.getresponse()
            r.read()
            return r.status, {k.lower(): w for k, w in r.getheaders()}
        finally:
            v.close()

    def schutz_da(self, kopf: dict, wo) -> None:
        """Alle Schutz-Kopfzeilen der Fassung stehen in der Antwort."""
        for name, wert in server.schutz_kopf().items():
            if name != "Cross-Origin-Resource-Policy":           # das App-Symbol darf cross-origin sein
                self.assertEqual(kopf.get(name.lower()), wert, (wo, name))

    def test_daten_nie_gespeichert(self):
        for pfad in DATEN_PFADE:
            status, kopf = self.kopf("GET", pfad)
            self.assertEqual(status, 200, pfad)
            self.assertEqual(kopf["cache-control"], "no-store", pfad)
            self.schutz_da(kopf, pfad)

    def test_fehler_und_304_mit_schutz(self):
        status, kopf = self.kopf("BREW", "/")                     # Fehler der Standardbibliothek (send_error)
        self.assertEqual(status, 501)
        self.schutz_da(kopf, "send_error")
        status, kopf = self.kopf("GET", "/gibt-es-nicht")
        self.assertEqual(status, 404)
        self.schutz_da(kopf, "404")
        status, kopf = self.kopf("GET", "/")
        status, kopf = self.kopf("GET", "/", {"If-None-Match": kopf["etag"]})
        self.assertEqual(status, 304)
        self.schutz_da(kopf, "304")


if __name__ == "__main__":
    unittest.main()
