# © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Abgebrochene Übertragung: eine Antwort, die kürzer endet als angekündigt, ist ein Netzfehler (OSError), kein kurzer „Inhalt“."""
import http.server
import sys
import threading
import unittest

sys.path.insert(0, "app")
from daten import sicherung  # noqa: E402
from tests.vorlage import SERVER_TAKT  # noqa: E402


class _Halb(http.server.BaseHTTPRequestHandler):
    """Kündigt 100 Byte an, schickt 10 und schließt."""

    def do_GET(self):
        """Antwort ohne den Rest."""
        self.send_response(200)
        self.send_header("Content-Length", "100")
        self.end_headers()
        self.wfile.write(b"x" * 10)
        self.close_connection = True

    def log_message(self, *a):
        """Keine Ausgabe."""


class AbgebrochenTest(unittest.TestCase):
    """Lesen einer abgebrochenen Antwort."""

    def test_halbe_antwort_ist_ein_fehler(self):
        """Statt der 10 Byte kommt ein OSError, damit das Synchronisieren es als Netzfehler wiederholt."""
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Halb)
        threading.Thread(target=server.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with self.assertRaises(OSError):
            sicherung._netz_anfrage("GET", f"http://127.0.0.1:{server.server_port}/", {}, None, 5.0)


if __name__ == "__main__":
    unittest.main()
