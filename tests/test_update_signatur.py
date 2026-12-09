# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Ed25519-Prüfung (daten/signatur.py, Schnittstelle U „Signatur“): RFC 8032 Testfall 1, verfälschte Daten, falsche Längen, fehlende libcrypto."""
import unittest
from unittest import mock

from daten import signatur

# RFC 8032, Abschnitt 7.1, Testfall 1 (öffentlich bekannt, nur für Tests und den Prüf-Spiegel)
OEFFENTLICH = bytes.fromhex("d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a")
SIG = bytes.fromhex("e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b")


class Ed25519(unittest.TestCase):
    """Prüfung über OpenSSL per ctypes; False statt Ausnahme bei jedem Fehler."""

    def test_rfc8032_testfall_1(self):
        self.assertTrue(signatur.pruefen(OEFFENTLICH, SIG, b""))

    def test_selbsttest(self):
        self.assertTrue(signatur.selbsttest())

    def test_verfaelschte_nachricht(self):
        self.assertFalse(signatur.pruefen(OEFFENTLICH, SIG, b"x"))

    def test_verfaelschte_signatur(self):
        self.assertFalse(signatur.pruefen(OEFFENTLICH, bytes([SIG[0] ^ 1]) + SIG[1:], b""))

    def test_anderer_schluessel(self):
        self.assertFalse(signatur.pruefen(bytes([OEFFENTLICH[0] ^ 1]) + OEFFENTLICH[1:], SIG, b""))

    def test_falsche_laengen(self):
        for schluessel, sig in ((OEFFENTLICH[:31], SIG), (OEFFENTLICH + b"\0", SIG), (OEFFENTLICH, SIG[:63]), (OEFFENTLICH, SIG + b"\0"), (b"", b"")):
            with self.subTest(laengen=(len(schluessel), len(sig))):
                self.assertFalse(signatur.pruefen(schluessel, sig, b""))

    def test_keine_bytes(self):
        self.assertFalse(signatur.pruefen("d75a", SIG, b""))
        self.assertFalse(signatur.pruefen(OEFFENTLICH, SIG, ""))

    def test_ohne_libcrypto(self):
        with mock.patch.object(signatur, "_lib", None):
            self.assertFalse(signatur.verfuegbar())
            self.assertFalse(signatur.pruefen(OEFFENTLICH, SIG, b""))
            self.assertFalse(signatur.selbsttest())


if __name__ == "__main__":
    unittest.main()
