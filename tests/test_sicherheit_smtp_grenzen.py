# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""SMTP-Grenzen der CLAUDE.md als feste Werte (Mutation: ein Wert geändert, der Test wird rot): nur SSL/TLS oder STARTTLS, nur SMTP-Ports,
Zeitlimit je Schritt, kein Ziel auf diesem Rechner. Alle Werte sind erfunden; es geht nichts ins Netz."""
import unittest

from tests.test_anmeldedienst import anmeldedienst

MAIL = anmeldedienst.anmelde_mail
EINSTELLUNG = {"host": "mail.example.org", "port": 587, "art": "starttls", "benutzer": "", "absender": "zeit@example.org", "basis": "https://zeit.example.org"}


class SmtpGrenzen(unittest.TestCase):
    """Feste Grenzen der Einrichtung."""

    def test_nur_verschluesselte_arten(self):
        self.assertEqual(set(MAIL.SMTP_ARTEN), {"ssl", "starttls"})
        for art in ("klar", "none", "plain", "", None, "SSL"):
            with self.subTest(art=art), self.assertRaises(MAIL.Ungueltig):
                MAIL._smtp_pruefen({**EINSTELLUNG, "art": art})

    def test_nur_smtp_ports(self):
        self.assertEqual(MAIL.SMTP_PORTE, {25, 465, 587, 2525})
        for port in (22, 80, 443, 3306, 8793, 0, "587", True):
            with self.subTest(port=port), self.assertRaises(MAIL.Ungueltig):
                MAIL._smtp_pruefen({**EINSTELLUNG, "port": port})
        for port in sorted(MAIL.SMTP_PORTE):
            self.assertEqual(MAIL._smtp_pruefen({**EINSTELLUNG, "port": port})["port"], port)

    def test_zeitlimit_je_schritt(self):
        self.assertEqual(MAIL.MAIL_ZEIT, 20)

    def test_kein_ziel_auf_diesem_rechner(self):
        for host in ("localhost", "app.localhost", "127.0.0.1", "::1", "169.254" + ".169.254", "0.0.0.0", "224.0.0.1"):
            with self.subTest(host=host), self.assertRaises(MAIL.Ungueltig):
                MAIL._smtp_pruefen({**EINSTELLUNG, "host": host})

    def test_nur_text_mail_an_genau_eine_adresse(self):
        einst = {"absender": "zeit@example.org"}
        mail = MAIL.mail_bauen(einst, "a@example.org", "Betreff", "Text")
        self.assertEqual((mail["To"], mail["Auto-Submitted"], mail.get_content_type()), ("a@example.org", "auto-generated", "text/plain"))
        for an in ("a@example.org\nBcc: b@example.org", "a@example.org, b@example.org", " a@example.org", "a@example.org ", None):
            with self.subTest(an=an), self.assertRaises(MAIL.Ungueltig):
                MAIL.mail_bauen(einst, an, "Betreff", "Text")


if __name__ == "__main__":
    unittest.main()
