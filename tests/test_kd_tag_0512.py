# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Fund 05.12.2026 (iPhone, Seite Tag): Bei „Krank im Dienst“ stand die Auffüllung hinten in der einzeiligen Info-Zeile der Tageszeile
(`.tag .info` schneidet mit „…“ ab) und war am Handy nur als „aufgef…“ zu sehen. Jetzt eigene Zeile „Krank im Dienst aufgefüllt 02:45“,
die umbricht statt abzuschneiden; dieselbe Wortwahl im Formular des Tages."""
import json
import os
import re
import shutil
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import lesen  # noqa: E402
from test_ui_zeit import STUBS, TAGBLATT, node, tag  # noqa: E402

KD_TAG = tag("2026-12-02", wt="Mi", art="krank_dienst", ho="02:30", dst="02:45", kommen="07:30", gehen="13:15", aufgefuellt="02:45",
             aufgefuellt_min=165, ist_min=315, ist_soll_min=480, saldo="+00:00", saldo_min=0)
ZEILE = '<div class="info kd-aufgefuellt">Krank im Dienst aufgefüllt 02:45</div>'


def zeile(t: dict, einzeln: bool) -> str:
    """HTML der Tageszeile (Seite Tag mit einzeln, sonst Woche) für den Tag t."""
    return node(TAGBLATT, f"tagZeileHtml({json.dumps(t)}, '2026-12-05', saldoKlasse, {json.dumps(einzeln)})", vorher=STUBS)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class AuffuellungEigeneZeile(unittest.TestCase):
    """Die Auffüllung steht ausgeschrieben in einer eigenen, umbrechenden Zeile, nicht am Ende der abgeschnittenen Info-Zeile."""

    def test_tag_und_woche_eigene_zeile(self):
        for einzeln in (True, False):
            with self.subTest(einzeln=einzeln):
                html = zeile(KD_TAG, einzeln)
                self.assertIn(ZEILE, html)
                self.assertEqual(html.count("aufgefüllt"), 1)          # nicht noch einmal in der einzeiligen Info-Zeile

    def test_ohne_auffuellung_keine_zeile(self):
        for mehr in ({"aufgefuellt": "", "aufgefuellt_min": 0}, {"aufgefuellt": "00:00", "aufgefuellt_min": 0}):
            with self.subTest(mehr=mehr):
                self.assertNotIn("aufgefüllt", zeile({**KD_TAG, **mehr}, True))

    def test_zeile_bricht_um(self):
        regel = re.search(r"\.tag \.info\.kd-aufgefuellt\{[^}]*\}", lesen("grundlage.css"))
        self.assertIn("white-space:normal", regel.group(0) if regel else "")


class FormularWortwahl(unittest.TestCase):
    """Das Formular des Tages nennt die Auffüllung mit derselben Wortwahl wie Tag, Woche, Monat und Kachel."""

    def test_formular_krank_im_dienst_aufgefuellt(self):
        js = lesen(TAGBLATT)
        self.assertNotIn("Aufgefüllt:", js)
        self.assertRegex(js, re.compile(r'id="kd-hinweis".*\$\{KD_AUFGEFUELLT\} \$\{esc\(z\.aufgefuellt\)\} Std\.'))


if __name__ == "__main__":
    unittest.main()
