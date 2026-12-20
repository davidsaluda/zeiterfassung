# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
import unittest
from kern import zeit
from kern.zeit import parse_hhmm, fmt_hhmm, fmt_prozent


class T(unittest.TestCase):
    """Prüft das Lesen von Uhrzeiten und Dauern in beiden Schreibweisen und das Formatieren."""
    def test_parse(self):
        self.assertEqual(parse_hhmm("7:45"), 465)
        self.assertEqual(parse_hhmm("07:45"), 465)
        self.assertEqual(parse_hhmm("0:00"), 0)
        self.assertEqual(parse_hhmm("23:59"), 1439)
        self.assertIsNone(parse_hhmm(""))
        self.assertIsNone(parse_hhmm(None))
        for bad in ("7.75", "24:01", "-1:00", "7:60", "abc", "7", "1:2"):
            with self.assertRaises(ValueError, msg=bad):
                parse_hhmm(bad)

    def test_parse_nur_ascii_ziffern(self):
        """Uhrzeit nur mit 0–9 wie dauer_lesen: arabisch-indische und vollbreite Ziffern sind keine Uhrzeit (auch kein Zeilenumbruch am Ende)."""
        for bad in ("٧:٤٥", "０７:４５", "7:4٥"):
            with self.assertRaises(ValueError, msg=repr(bad)):
                parse_hhmm(bad)

    def test_dauer_lesen_beide_schreibweisen(self):
        """„8:30“ = „8,5“ = „8.5“ = 510; „6“ = 360; „0“ = 0 (0 Minuten, ob erlaubt entscheidet der Aufrufer); „8,25“ = 495;
        „8,01“ = 480 + round(0,6) = 481; „0:59“ = 59; „100:00“ = 6000; Startwerte bis ein Jahr: „1840:00“ = 110400, „1840,5“ = 110430 (rund 230 Werktage × 8 h)."""
        werte = {"8:30": 510, "8,5": 510, "8.5": 510, " 6 ": 360, "0": 0, "8,25": 495, "8,01": 481, "0:59": 59, "100:00": 6000, "08:05": 485, "1840:00": 110400, "1840,5": 110430}
        self.assertEqual({t: zeit.dauer_lesen(t) for t in werte}, werte)

    def test_dauer_lesen_unsinn(self):
        """Unsinn ergibt ValueError mit Meldung, ohne die Eingabe zu wiederholen (auch kein float(): „1e9“, „NaN“, „inf“)."""
        for bad in ("", None, "8,123", "25:99", "8:60", "8:5", "-1", "-1:00", "1e9", "NaN", "inf", "8h", "8,", ",5", "12345", "8:30:00", "8 30", "8\n1", "٨", "x" * 21, True):
            with self.assertRaises(ValueError, msg=repr(bad)) as f:
                zeit.dauer_lesen(bad)
            self.assertEqual(str(f.exception), zeit.DAUER_FEHLER)

    def test_fmt(self):
        self.assertEqual(fmt_hhmm(510), "08:30")
        self.assertEqual(fmt_hhmm(6000), "100:00")
        self.assertEqual(fmt_prozent(0.7986), "79,86 %")
        self.assertEqual(fmt_prozent(None), "–")


if __name__ == "__main__":
    unittest.main()
