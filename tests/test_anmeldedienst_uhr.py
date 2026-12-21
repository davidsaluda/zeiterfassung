# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Anmeldedienst und die Wanduhr: springt die Uhr zurück, dürfen Fristen und Grenzen nicht um den Sprung länger sperren."""
import time
import unittest
from unittest import mock

from tests.test_anmeldedienst import anmeldedienst
from tests.test_anmeldedienst_mail import MailBasis


class UhrZurueckTest(MailBasis):
    """Uhr zurückgestellt (etwa nach einer Zeitkorrektur): alte Zeitmarken liegen dann in der Zukunft."""

    def test_sperre_laenger_als_hoechstens_nach_uhrsprung(self):
        """Eine mit der Wanduhr gesetzte Sperre gilt nie länger als ihr Höchstwert ab jetzt, auch wenn die Uhr danach zurückspringt."""
        jetzt = [1_000_000.0]
        sperre = anmeldedienst.Sperre(gemerkt=lambda: None)
        sperre.uhr = lambda: jetzt[0]
        for _ in range(sperre.GRENZE):
            sperre.fehlversuch("x")
        self.assertTrue(sperre.gesperrt("x"))
        jetzt[0] -= 86400
        self.assertFalse(sperre.gesperrt("x"))
        self.assertFalse(sperre.gesperrt("x"))

    def test_bestaetigungsmails_je_stunde_nach_uhrsprung(self):
        """Mails aus der „Zukunft“ zählen nicht gegen die Stundengrenze (sonst bliebe Neu anlegen tagelang ohne Mail)."""
        self.mit_mail("anna")
        jetzt = time.time()
        self.pf.anlage_mails = [jetzt + 86400] * anmeldedienst.ANLAGE_MAILS_JE_STUNDE
        self.assertTrue(self.pf._anlage_mail_frei(jetzt))

    def test_neuer_link_nach_uhrsprung(self):
        """Ein Link „neue Adresse“ mit Zeitpunkt in der Zukunft sperrt den nächsten nicht länger als ERNEUT_NACH."""
        self.mit_mail("anna")
        anmeldedienst.mail_neu_vormerken(self.liste, self.ids["anna"], "eins@example.org", "a" * 64)
        with mock.patch.object(anmeldedienst.time, "time", return_value=time.time() - 86400):
            anmeldedienst.mail_neu_vormerken(self.liste, self.ids["anna"], "zwei@example.org", "b" * 64)


if __name__ == "__main__":
    unittest.main()
