# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Feste Zahlen und Kopfzeilen aus der README „Sicherheit“ (Mutation: ein Wert geändert, der Test wird rot): Anfragegröße 8 MB, Kopfzeilen, Content-Security-Policy."""
import re
import unittest

import server


class FesteWerte(unittest.TestCase):
    """Die Grenze steht als Zahl hier, nicht als Bezug auf die Konstante."""

    def test_anfrage_hoechstens_8_mb(self):
        self.assertEqual(server.MAX_BODY, 8 * 1024 * 1024)

    def test_csp_nur_eigene_quelle(self):
        for csp in (server.CSP, server.WEBAPP_CSP):
            with self.subTest(csp=csp[:30]):
                self.assertIn("connect-src 'self'", csp)
                self.assertNotIn("unsafe-inline", csp)
                self.assertNotIn("'unsafe-eval'", csp)
                self.assertRegex(csp, r"default-src 'self'")
                self.assertIsNone(re.search(r"(script|connect|style|default)-src[^;]*(\*|https?:)", csp))

    def test_schutzkopfzeilen(self):
        self.assertEqual(server.SCHUTZ_KOPF["X-Content-Type-Options"], "nosniff")
        self.assertEqual(server.SCHUTZ_KOPF["X-Frame-Options"], "DENY")
        self.assertEqual(server.SCHUTZ_KOPF["Cross-Origin-Opener-Policy"], "same-origin")
        self.assertEqual(server.SCHUTZ_KOPF["Cross-Origin-Resource-Policy"], "same-origin")


if __name__ == "__main__":
    unittest.main()
