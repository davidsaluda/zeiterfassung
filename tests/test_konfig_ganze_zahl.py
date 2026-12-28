# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Ganze Zahlen in den Regeln (konfig.pruefen): Kommazahlen und Wahrheitswerte werden abgelehnt statt still abgeschnitten."""
import http.client
import json
import unittest

from daten import konfig
from tests import vorlage


class GanzeZahlStreng(unittest.TestCase):
    """Eine Regel mit ganzer Zahl nimmt nur ganze Zahlen an; nichts wird still gekürzt oder umgedeutet."""

    def test_kommazahl_wird_abgelehnt(self):
        """3.7 Urlaubstage waren still 3: jetzt Meldung „ganze Zahl“."""
        for feld in ("urlaub_tage", "ho_grenze", "gleittage_max", "tagesgrenze_min"):
            with self.subTest(feld=feld), self.assertRaises(konfig.KonfigFehler) as e:
                konfig.pruefen({feld: 3.7})
            self.assertIn("ganze Zahl", str(e.exception))

    def test_ganze_float_bleibt_gueltig(self):
        """30.0 (JSON aus alten Dateien) ist eine ganze Zahl und wird 30."""
        self.assertEqual(konfig.pruefen({"urlaub_tage": 30.0}), {"urlaub_tage": 30})

    def test_wahrheitswert_wird_abgelehnt(self):
        """true war still 1 Urlaubstag."""
        with self.assertRaises(konfig.KonfigFehler):
            konfig.pruefen({"urlaub_tage": True})

    def test_text_mit_ganzer_zahl_bleibt_gueltig(self):
        """Die Oberfläche schickt Zahlen auch als Text."""
        self.assertEqual(konfig.pruefen({"urlaub_tage": "28"}), {"urlaub_tage": 28})


class FaschingNull(unittest.TestCase):
    """Faschingsdienstag: 0 in jeder Schreibweise schaltet den verkürzten Tag ab (None)."""

    def test_null_als_zahl_oder_text_ist_kein_verkuerzter_tag(self):
        """Die Oberfläche schickt „0“ und „0,0“ als Text: wie leer, nicht abgelehnt."""
        for wert in (0, 0.0, "0", "0,0", "0.00", ""):
            with self.subTest(wert=wert):
                self.assertEqual(konfig.pruefen({"fasching_std": wert}), {"fasching_std": None})

    def test_ueber_null_bleibt_gueltig_und_zu_gross_wird_abgelehnt(self):
        """„4,5“ zählt; über der Grenze bleibt die Meldung."""
        self.assertEqual(konfig.pruefen({"fasching_std": "4,5"}), {"fasching_std": 4.5})
        with self.assertRaises(konfig.KonfigFehler):
            konfig.pruefen({"fasching_std": "13"})


class GanzeZahlUeberDieSchnittstelle(unittest.TestCase):
    """PUT /api/konfig: Kommazahl und true geben 400 mit klarer Meldung, nie 500 und nichts wird gespeichert."""

    def test_put_konfig_lehnt_kommazahl_ab(self):
        """urlaub_tage 3.7 und true: 400 „ganze Zahl“, Regel bleibt."""
        vorlage.server_starten(self)
        vorher = konfig.fuer("2027-06-01")["urlaub_tage"]
        for wert in (3.7, True):
            c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
            try:
                c.request("PUT", "/api/konfig", body=json.dumps({"werte": {"urlaub_tage": wert}}).encode(), headers={"Content-Type": "application/json"})
                r = c.getresponse()
                antwort = json.loads(r.read())
            finally:
                c.close()
            self.assertEqual(r.status, 400, antwort)
            self.assertIn("ganze Zahl", antwort["fehler"])
        self.assertEqual(konfig.fuer("2027-06-01")["urlaub_tage"], vorher)


if __name__ == "__main__":
    unittest.main()
