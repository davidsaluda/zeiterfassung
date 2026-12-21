# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Härtung H1 (Entscheidung des Entwicklers 14.12.2026): Das Koppel-Paket auf 8793 gibt es nur mit Nachweis, dass der Abholer das Einmal-Geheimnis
aus dem Code kennt. Ohne Nachweis kommt nur die Herausforderung (Zufall, Salz, Runden) und nichts zählt; ein falscher Nachweis zählt je Absender
wie ein falscher Code, nicht gegen KOPPEL_ABRUFE. Eine ältere Gegenstelle ohne Nachweis meldet „bitte beide Geräte aktualisieren“.
Nur Wegwerf-Ordner, nur 127.0.0.1."""
import http.client
import http.server
import json
import os
import tempfile
import threading
import unittest
from unittest import mock

import server
from daten import sicherung
from routen import anschluesse, kopplung
from tests import testhilfen  # noqa: E402,F401  Neuversuch beim Verbinden (WinError 10048 unter Last)
from tests.vorlage import SERVER_TAKT  # noqa: E402


def loopback_als_eigenes_netz(test: unittest.TestCase) -> None:
    """Im Test ist das andere Gerät dieser Rechner (Loopback); R3 (nur eigenes Netz) prüft test_sicherheit_anschluesse.KoppelCodeNurImEigenenNetz."""
    p = mock.patch.object(kopplung, "_im_eigenen_netz", lambda ip: ip.is_private)
    p.start()
    test.addCleanup(p.stop)


class KoppelAbrufMitNachweis(unittest.TestCase):
    """GET /api/ablage/koppeln auf dem freigegebenen Anschluss: Paket nur mit gültigem Nachweis."""

    def setUp(self):
        """Wegwerf-Ordner mit Sync-Schlüssel, Netz = 127.0.0.1, Anschluss 8793 auf einem freien Port."""
        t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(t.cleanup)
        self.ordner = t.name
        for p in (mock.patch.dict(anschluesse._freigabe, {"dienst": None, "handler": None}), mock.patch.dict(os.environ, HO_PLATTFORM="desktop"),
                  mock.patch.object(anschluesse, "netz_adresse", return_value="127.0.0.1"),
                  mock.patch.object(anschluesse, "eigene_adressen", return_value=["127.0.0.1"])):
            p.start()
            self.addCleanup(p.stop)
        port, anschluesse.FREIGABE_PORT = anschluesse.FREIGABE_PORT, 0
        self.addCleanup(setattr, anschluesse, "FREIGABE_PORT", port)
        self.addCleanup(anschluesse.freigabe_schalten, None, False)
        self.addCleanup(kopplung._kopplung.clear)
        loopback_als_eigenes_netz(self)
        sicherung.geraet_aendern(self.ordner, salz="00" * 16, schluessel="11" * 64, runden=sicherung.RUNDEN)
        kopplung.koppeln_starten(server.handler_erstellen(self.ordner, "")[0], self.ordner)
        self.port = anschluesse._freigabe["dienst"].server_address[1]

    def abruf(self, abfrage: str = "") -> tuple:
        """GET /api/ablage/koppeln[?abfrage] wie ein anderes Gerät -> (Status, Körper)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request("GET", "/api/ablage/koppeln" + (f"?{abfrage}" if abfrage else ""), headers={"Host": f"127.0.0.1:{self.port}"})
            r = c.getresponse()
            return r.status, r.read()
        finally:
            c.close()

    def herausforderung(self) -> str:
        """Holt eine frische Herausforderung und gibt ihren Zufall zurück."""
        status, koerper = self.abruf()
        self.assertEqual(status, 200)
        return json.loads(koerper)["zufall"]

    def mit_nachweis(self, zufall: str = None, schluessel: bytes = None) -> tuple:
        """GET mit Nachweis über den Zufall (ohne Angabe: frisch) und dem Schlüssel des Codes (ohne Angabe: der richtige)."""
        zufall = zufall or self.herausforderung()
        nachweis = sicherung.koppel_nachweis(schluessel or kopplung._kopplung["schluessel"], zufall)
        return self.abruf(f"zufall={zufall}&nachweis={nachweis}")

    def test_ohne_nachweis_kein_paket_und_kein_verbrauch(self):
        """Beliebig viele Abrufe ohne Nachweis liefern nur die Herausforderung; der Code bleibt danach voll nutzbar."""
        for _ in range(kopplung.KOPPEL_ABRUFE + kopplung.KOPPEL_VERSUCHE + 2):
            status, koerper = self.abruf()
            self.assertEqual(status, 200)
            self.assertFalse(koerper.startswith(sicherung.KENNUNG))
            frage = json.loads(koerper)
            self.assertEqual(set(frage), {"zufall", "salz", "runden"})
            self.assertTrue(sicherung.ZUFALL.fullmatch(frage["zufall"]))
        self.assertEqual((kopplung._kopplung["abrufe"], kopplung._kopplung["versuche"]), (0, {}))
        self.assertNotEqual(self.herausforderung(), self.herausforderung())   # nie aus dem Antwort-Merker: jede Herausforderung frisch
        status, paket = self.mit_nachweis()
        self.assertEqual(status, 200)
        self.assertTrue(paket.startswith(sicherung.KENNUNG))

    def test_falscher_nachweis_zaehlt_je_absender_nicht_gegen_abrufe(self):
        """Ein falscher Nachweis ist ein Rateversuch: zählt wie ein falscher Code je Absender (danach 404), verbraucht keinen Abruf."""
        falsch = b"f" * 64
        status = [self.mit_nachweis(schluessel=falsch)[0] for _ in range(kopplung.KOPPEL_VERSUCHE + 1)]
        self.assertEqual(status, [403] * kopplung.KOPPEL_VERSUCHE + [404])
        self.assertEqual(kopplung._kopplung["abrufe"], 0)
        self.assertEqual(kopplung._kopplung["versuche"], {"127.0.0.1": kopplung.KOPPEL_VERSUCHE})

    def test_kaputter_nachweis_zaehlt_als_versuch(self):
        """Fremder Zufall oder kein Hex im Nachweis: 403 und ein Versuch, nie 500."""
        for abfrage in ("zufall=1-2-3&nachweis=00", "zufall=x&nachweis=%FF%FE", "nachweis=00"):
            with self.subTest(abfrage=abfrage):
                self.assertEqual(self.abruf(abfrage)[0], 403)
        self.assertEqual(kopplung._kopplung["abrufe"], 0)

    def test_gueltige_nachweise_zaehlen_gegen_abrufe(self):
        """Mit gültigem Nachweis gibt es das Paket höchstens KOPPEL_ABRUFE Mal."""
        status = [self.mit_nachweis()[0] for _ in range(kopplung.KOPPEL_ABRUFE + 1)]
        self.assertEqual(status, [200] * kopplung.KOPPEL_ABRUFE + [404])

    def test_nachweis_gilt_nur_einmal(self):
        """Derselbe Zufall mit demselben Nachweis noch einmal: abgewiesen, verbraucht keinen weiteren Abruf."""
        zufall = self.herausforderung()
        self.assertEqual(self.mit_nachweis(zufall)[0], 200)
        self.assertEqual(self.mit_nachweis(zufall)[0], 403)
        self.assertEqual(kopplung._kopplung["abrufe"], 1)

    def test_annehmen_koppelt_mit_nachweis(self):
        """Das neue Gerät gibt den Code ein und koppelt über Herausforderung und Nachweis."""
        neu = tempfile.mkdtemp(dir=self.ordner)
        with mock.patch.object(anschluesse, "FREIGABE_PORT", self.port):
            kopplung.koppeln_annehmen(neu, kopplung._kopplung["code"])
        self.assertEqual(sicherung.geraet_lesen(neu)["schluessel"], "11" * 64)

    def test_annehmen_mit_falschem_code_verbraucht_nichts(self):
        """Richtige Adresse, falsches Geheimnis: klare Meldung, kein Abruf verbraucht, ein Versuch gezählt; der richtige Code koppelt danach noch."""
        import base64
        neu = tempfile.mkdtemp(dir=self.ordner)
        falsch = base64.b32encode(bytes([127, 0, 0, 1]) + b"falsch").decode()
        with mock.patch.object(anschluesse, "FREIGABE_PORT", self.port):
            with self.assertRaises(kopplung.Fehler) as f:
                kopplung.koppeln_annehmen(neu, falsch)
            self.assertEqual(str(f.exception), kopplung.TEXT_CODE_FALSCH)
            self.assertEqual((kopplung._kopplung["abrufe"], kopplung._kopplung["versuche"]), (0, {"127.0.0.1": 1}))
            kopplung.koppeln_annehmen(neu, kopplung._kopplung["code"])
        self.assertEqual(sicherung.geraet_lesen(neu)["schluessel"], "11" * 64)


class AlteGegenstelle(unittest.TestCase):
    """Das andere Gerät ist älter und gibt das Paket ohne Nachweis heraus: klare Meldung statt Koppeln ohne Nachweis."""

    def setUp(self):
        """Ein lokaler Dienst wie die alte Ablage: jedes GET liefert gleich das Paket."""
        t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(t.cleanup)
        self.ordner = t.name
        paket = sicherung.packen(b"{}", "kopplung", b"k" * 64, b"s" * 16, sicherung.RUNDEN_MIN)

        class Alt(http.server.BaseHTTPRequestHandler):
            """Gibt auf jedes GET das Paket heraus."""
            def log_message(self, *a):
                """Kein Protokoll in der Testausgabe."""

            def do_GET(self):
                """Paket ohne Prüfung."""
                self.send_response(200)
                self.send_header("Content-Length", str(len(paket)))
                self.end_headers()
                self.wfile.write(paket)
        dienst = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Alt)
        threading.Thread(target=dienst.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(dienst.server_close)
        self.addCleanup(dienst.shutdown)
        p = mock.patch.object(anschluesse, "FREIGABE_PORT", dienst.server_address[1])
        p.start()
        self.addCleanup(p.stop)
        loopback_als_eigenes_netz(self)

    def test_meldet_beide_geraete_aktualisieren(self):
        """Ohne Herausforderung: Fehler mit dem Hinweis auf das Aktualisieren, nichts gemerkt."""
        import base64
        code = base64.b32encode(bytes([127, 0, 0, 1]) + b"geheim").decode()
        with self.assertRaises(kopplung.Fehler) as f:
            kopplung.koppeln_annehmen(self.ordner, code)
        self.assertEqual(str(f.exception), kopplung.TEXT_AKTUALISIEREN)
        self.assertIn("beide Geräte", kopplung.TEXT_AKTUALISIEREN)
        self.assertEqual(sicherung.geraet_lesen(self.ordner)["schluessel"], "")


if __name__ == "__main__":
    unittest.main()
