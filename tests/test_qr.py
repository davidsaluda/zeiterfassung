# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""QR-Code für den Kopplungs-Code: Das Muster ist einmal Modul für Modul gegen eine Referenz-Bibliothek geprüft worden (16.11.2026) und hier festgehalten."""
import hashlib
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
from ausgabe import qr  # noqa: E402


class Qr(unittest.TestCase):
    """Prüft Größe (25 × 25) und Muster des QR-Codes für einen festen Text."""
    def test_muster(self):
        m = qr.matrix("ABCD-EFGH-IJKL-MNOP")
        self.assertEqual((len(m), {len(z) for z in m}), (25, {25}))
        self.assertEqual(hashlib.sha256("".join("1" if v else "0" for z in m for v in z).encode()).hexdigest(),
                         "0bf1f6627ce6fd306bd2b6253db96734204536f5a98b562f9dcf23c837aef305")
        self.assertNotEqual(m, qr.matrix("ABCD-EFGH-IJKL-MNOQ"))
        lang = "http://192.0.2.10:8794/?z=0123456789abcdef0123456789abcdef"            # Adresse der freigegebenen Oberfläche: Version 4, Stufe L
        m = qr.matrix(lang)
        self.assertEqual(len(m), 33)
        self.assertEqual(hashlib.sha256("".join("1" if v else "0" for z in m for v in z).encode()).hexdigest(),
                         "5b23262050b76a1bf0d66a86d588936ec0ae9dd8756f4dc745a3dc36e7b846d2")
        self.assertEqual([len(qr.matrix("x" * n)) for n in (27, 53, 54, 78, 79, 106)], [29, 29, 33, 33, 37, 37])
        for falsch in ("", "x" * 107):
            with self.assertRaises(ValueError):
                qr.matrix(falsch)
        bild = qr.svg("ABCD-EFGH-IJKL-MNOP")
        self.assertTrue(bild.startswith("<svg ") and 'fill="#fff"' in bild and "<script" not in bild)


if __name__ == "__main__":
    unittest.main()
