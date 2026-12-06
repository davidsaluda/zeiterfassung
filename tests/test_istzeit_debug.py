# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging 29.11.2026 (istzeit): „Ist-Zeit“ meint überall dieselbe Größe, dazu kleine Darstellungsfehler der Seite Jahr.

Fund: Homeoffice › Jahr zeigte „Ist-Zeit“ mit der bei „Krank im Dienst“ aufgefüllten Zeit (ist_soll_min), der HO-Spielraum unter demselben
Namen nur HO + Büro (ist_min, Basis der Quote). Die Zählregel bleibt; der Spielraum heißt jetzt „Gearbeitet“, Jahr nennt die Auffüllung wie Monat."""
import json
import os
import re
import shutil
import sys
import tempfile
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
import webtext  # noqa: E402
from test_ui_abwesenheit import ZEIT_HELFER, jahr_antwort, node  # noqa: E402
from test_webapp import SPIELRAUM_TEILE, js_ausfuehren  # noqa: E402
from test_ui_zeit import STUBS  # noqa: E402
from test_ui_zeit import node as node_zeit  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
VERLAUF = {"jahr": 2026, "punkte": [{"datum": "2026-01-04", "saldo_min": 30}], "plus_min": 600, "minus_min": 600}
BLOCK = {"titel": "Jahr 2026", "ueberschritten_min": 0, "rot": False, "rest": "46:00", "rest_tage": 5, "rest_tage_std": "06:00", "tag_laenge": "08:00",
         "quote": "50,00 %", "quote_zahl": 0.5, "ist": "1674:48", "geplant": "2:00", "gesamt": "3:00", "grenze80": "2:24", "ho": "837:24", "dst": "837:24"}


class Kern(unittest.TestCase):
    """Die beiden Größen unterscheiden sich genau um die aufgefüllte Zeit (Prüfdatensatz, 2023 mit „Krank im Dienst“)."""

    def test_ist_soll_gleich_ist_plus_auffuellung(self):
        import pruefdaten
        from daten import konfig
        from kern import bericht
        with konfig.eigener_stand(), tempfile.TemporaryDirectory() as ordner:
            db = pruefdaten._wegwerf_db(os.path.join(ordner, "p.db"))
            pruefdaten.befuellen(db)
            for j in (2022, 2023, 2024):
                g = bericht.jahr(db, j)["gesamt"]
                with self.subTest(jahr=j):
                    self.assertEqual(g["ist_min"], g["ho_min"] + g["dst_min"])
                    self.assertEqual(g["ist_soll_min"], g["ist_min"] + g["aufgefuellt_min"])
            self.assertGreater(bericht.jahr(db, 2023)["gesamt"]["aufgefuellt_min"], 0)


@MIT_NODE
class JahrKopf(unittest.TestCase):
    """Seite Jahr: unter „Ist-Zeit“ steht wie auf Monat die aufgefüllte Zeit, nur wenn es welche gibt."""

    def kopf(self, aufgefuellt_min: int, modus: str = "grenze") -> str:
        """Rendert die Seite Jahr 2026 mit Auffüllung und Homeoffice-Modus nach Wahl und liefert den Kopf vor der Tabelle."""
        antwort = jahr_antwort(aufgefuellt_min=aufgefuellt_min)
        antwort["text"]["aufgefuellt"] = "03:24"
        html = node("seiten/jahr.js", "seiteJahr()", {"GET /jahr/2026": antwort, "GET /gleitzeit/verlauf/2026": VERLAUF}, {"ho_modus": modus},
                    ZEIT_HELFER + webtext.lesen("bausteine/gleitzeit_verlauf.js") + webtext.lesen("bausteine/formate.js"))
        return html.split('<div class="tbl')[0]

    def test_auffuellung_steht_unter_ist_zeit(self):
        self.assertIn("Ist-Zeit 192:00<br>davon Krank im Dienst aufgefüllt 03:24", self.kopf(204))
        self.assertIn("Ist-Zeit 192:00<br>davon Krank im Dienst aufgefüllt 03:24", self.kopf(204, "nur"))

    def test_ohne_auffuellung_keine_zeile(self):
        self.assertNotIn("aufgefüllt", self.kopf(0))


@MIT_NODE
class SpielraumKopf(unittest.TestCase):
    """HO-Spielraum: die Zeit neben dem Ring ist HO + Büro (Basis der Quote) und heißt deshalb nicht „Ist-Zeit“."""

    def kopf(self, modus: str) -> str:
        """Rendert die Karte HO-Spielraum im Homeoffice-Modus und liefert den Kopf vor dem Kern."""
        vorab = f"const KONFIG = {{ho_grenze: 80, ho_modus: '{modus}', arbeitstage: 'Mo,Di,Mi,Do,Fr'}}; const modulAn = n => true;"
        return js_ausfuehren(SPIELRAUM_TEILE, vorab, f'restKarte({json.dumps(BLOCK)}, "j", null)').split('<div class="spiel-kern')[0]

    def test_heisst_gearbeitet(self):
        for modus in ("grenze", "nur"):
            with self.subTest(modus=modus):
                kopf = self.kopf(modus)
                self.assertIn("Gearbeitet 1674:48", kopf)
                self.assertNotIn("Ist-Zeit", kopf)

    def test_hilfe_erklaert_den_unterschied(self):
        eintrag = next(z for z in webtext.lesen("seiten/hilfe.js").splitlines() if z.lstrip().startswith("spielraum: {titel:"))
        self.assertIn("„Gearbeitet“", eintrag)
        self.assertIn("Krank im Dienst", eintrag)


@MIT_NODE
class Ring(unittest.TestCase):
    """Leerer Ring (Quote 0 oder ohne Zeiten): kein Bogen, sonst zeigt die runde Kappe einen Punkt auf 12 Uhr."""

    def ring(self, q) -> str:
        """Rendert den Ring für die Quote q mit Grenze 80 % und liefert das SVG."""
        return js_ausfuehren(("ring", "hoModus", "mitGrenze"), "const KONFIG = {ho_grenze: 80, ho_modus: 'grenze'};", f"ring({json.dumps(q)}, '–', false)")

    def test_ohne_bogen_bei_null(self):
        for q in (None, 0):
            with self.subTest(q=q):
                self.assertNotIn('class="fort"', self.ring(q))
        self.assertIn('class="fort"', self.ring(0.5))


class JahrTabellenKopf(unittest.TestCase):
    """„T HO“ und „T Büro“: zweizeilig nur, wo die Tabelle schmal ist (Handy); mit Platz einzeilig wie die anderen Köpfe."""

    def test_umbruch_nur_schmal(self):
        js, css = webtext.lesen("seiten/jahr.js"), webtext.lesen("seiten/jahr.css")
        self.assertIn('["T <br>HO", \' class="t"\'], ["T <br>Büro", \' class="t"\']', js)   # Leerzeichen: ohne Umbruch „T HO“, nicht „THO“
        self.assertRegex(css, r"@container jahrtab \(min-width:[\d.]+em\)\{[^}]*table\.jahr-tab th br\{display:none\}")


@MIT_NODE
class KwAchse(unittest.TestCase):
    """Gleitzeit-Verlauf: die KW-Texte halten Abstand zur unteren Kante der Zeichenfläche (dort liegt oft die Grenzlinie)."""

    def test_abstand_zur_flaeche(self):
        v = {"jahr": 2026, "punkte": [{"datum": "2026-01-05", "saldo_min": -2400}, {"datum": "2026-06-01", "saldo_min": 60}], "plus_min": 600, "minus_min": 2400}
        bild, schrift = node_zeit("bausteine/gleitzeit_verlauf.js", f"[gzBildSvg({json.dumps(v)}, 480), GZ_SCHRIFT, GZ_HOEHE]", vorher=STUBS + ZEIT_HELFER)[:2]
        unten = max(float(y) for y in re.findall(r'<line x1="[\d.]+" x2="[\d.]+" y1="[\d.]+" y2="([\d.]+)"/>', bild))
        oberkante = min(float(y) for y in re.findall(r'<g class="kw[^"]*"><line [^>]*/><text x="[\d.]+" y="([\d.]+)"', bild)) - schrift
        self.assertGreaterEqual(oberkante - unten, 4)
        self.assertIn('viewBox="0 0 480 152"', bild)   # Höhe des Bilds bleibt (Kachel, Tag, Woche, Monat)


if __name__ == "__main__":
    unittest.main()
