# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zum Debugging 29.11.2026 (istzeit), unabhängig vom Team geschrieben: Grenzfälle zu „Ist-Zeit“ gegen „Gearbeitet“,
zur Zeile „davon Krank im Dienst aufgefüllt“, zum leeren Ring und zur KW-Achse des Gleitzeit-Verlaufs."""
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


def _jahre(befuellen, jahre):
    """Rechnet bericht.jahr für die Jahre auf einer Wegwerf-Datenbank mit dem Prüfdatensatz (befuellen) und gibt {jahr: Antwort} zurück."""
    import pruefdaten
    from daten import konfig
    from kern import bericht
    with konfig.eigener_stand(), tempfile.TemporaryDirectory() as ordner:
        db = pruefdaten._wegwerf_db(os.path.join(ordner, "p.db"))
        getattr(pruefdaten, befuellen)(db)
        return {j: bericht.jahr(db, j) for j in jahre}


class KernMonateUndJahr(unittest.TestCase):
    """Ist-Zeit (mit Auffüllung) und Basis der Quote (HO + Büro) hängen je Monat und im Jahr gleich zusammen, auch mit Elternzeit und Teilzeit."""

    def test_je_monat_ist_gleich_quote_basis_plus_auffuellung(self):
        for befuellen, jahre in (("befuellen", (2023,)), ("befuellen_b", (2025,))):
            for j, antwort in _jahre(befuellen, jahre).items():
                for m in antwort["monate"]:
                    s = m["summe"]
                    with self.subTest(jahr=j, monat=m["monat"]):
                        self.assertEqual(s["ist_soll_min"], s["ist_min"] + s["aufgefuellt_min"])
                        self.assertGreaterEqual(s["aufgefuellt_min"], 0)

    def test_auffuellung_des_jahres_ist_summe_der_monate(self):
        for befuellen, j in (("befuellen", 2023), ("befuellen_b", 2025)):
            antwort = _jahre(befuellen, (j,))[j]
            with self.subTest(jahr=j):
                self.assertEqual(antwort["gesamt"]["aufgefuellt_min"], sum(m["summe"]["aufgefuellt_min"] for m in antwort["monate"]))
                self.assertGreater(antwort["gesamt"]["aufgefuellt_min"], 0)

    def test_quote_rechnet_ohne_auffuellung(self):
        # Zählregel: „Krank im Dienst“ zählt nicht in die Quote; die Quote ist HO geteilt durch HO + Büro, nicht durch die Ist-Zeit mit Auffüllung.
        g = _jahre("befuellen", (2023,))[2023]["gesamt"]
        self.assertGreater(g["ist_min"], 0)
        self.assertAlmostEqual(g["quote"], g["ho_min"] / g["ist_min"], places=6)
        self.assertNotAlmostEqual(g["quote"], g["ho_min"] / g["ist_soll_min"], places=6)

    def test_jahr_ohne_tage_hat_keine_auffuellung(self):
        # Jahreswechsel: 2026 liegt nach dem Prüfdatensatz, alles 0, nichts aufgefüllt.
        g = _jahre("befuellen", (2026,))[2026]["gesamt"]
        self.assertEqual((g["ist_min"], g["aufgefuellt_min"], g["ist_soll_min"]), (0, 0, 0))


@MIT_NODE
class JahrKopfGrenzen(unittest.TestCase):
    """Seite Jahr: die Zeile der Auffüllung auch ohne Quote (nur Büro), nur bei mehr als 0 Minuten und mit maskiertem Text."""

    def kopf(self, aufgefuellt_min, text="03:24", modus="grenze") -> str:
        """Rendert die Seite Jahr 2026 mit Auffüllung, Text und Homeoffice-Modus nach Wahl und liefert den Kopf vor der Tabelle."""
        antwort = jahr_antwort(aufgefuellt_min=aufgefuellt_min)
        antwort["text"]["aufgefuellt"] = text
        html = node("seiten/jahr.js", "seiteJahr()", {"GET /jahr/2026": antwort, "GET /gleitzeit/verlauf/2026": VERLAUF}, {"ho_modus": modus},
                    ZEIT_HELFER + webtext.lesen("bausteine/gleitzeit_verlauf.js") + webtext.lesen("bausteine/formate.js"))
        return html.split('<div class="tbl')[0]

    def test_kein_homeoffice_zeigt_auffuellung(self):
        self.assertIn("Ist-Zeit 192:00<br>davon Krank im Dienst aufgefüllt 03:24", self.kopf(204, modus="kein"))

    def test_eine_minute_reicht(self):
        self.assertIn("davon Krank im Dienst aufgefüllt 00:01", self.kopf(1, "00:01"))

    def test_fehlendes_feld_zeigt_keine_zeile(self):
        # Ältere Antwort ohne aufgefuellt_min (z. B. Cache der Web-App): keine Zeile, kein Fehler.
        self.assertNotIn("aufgefüllt", self.kopf(None))

    def test_text_wird_maskiert(self):
        kopf = self.kopf(5, "<img src=x onerror=alert(1)>")
        self.assertNotIn("<img", kopf)
        self.assertIn("&lt;img", kopf)


class AuffuellZeileEinmal(unittest.TestCase):
    """auffuellZeile liegt genau einmal in der Grundlage und wird von Monat und Jahr genutzt (keine doppelte Logik)."""

    def test_eine_definition_zwei_nutzer(self):
        alles = webtext.lesen(webtext.GESAMT_SKRIPT)
        self.assertEqual(len(re.findall(r"const auffuellZeile\s*=", alles)), 1)
        self.assertIn("const auffuellZeile", webtext.lesen("grundlage.js"))
        for seite in ("seiten/monat.js", "seiten/jahr.js"):
            with self.subTest(seite=seite):
                self.assertIn("auffuellZeile(", webtext.lesen(seite))


@MIT_NODE
class SpielraumKopfGrenzen(unittest.TestCase):
    """HO-Spielraum heißt auch ohne Grenze „Gearbeitet“; der Wert ist der aus dem Block (HO + Büro)."""

    def test_ohne_grenze(self):
        vorab = "const KONFIG = {ho_grenze: 80, ho_modus: 'ohne', arbeitstage: 'Mo,Di,Mi,Do,Fr'}; const modulAn = n => true;"
        kopf = js_ausfuehren(SPIELRAUM_TEILE, vorab, f'restKarte({json.dumps(BLOCK)}, "m", null)').split('<div class="spiel-kern')[0]
        self.assertIn("Gearbeitet 1674:48", kopf)
        self.assertNotIn("Ist-Zeit", kopf)


@MIT_NODE
class RingGrenzen(unittest.TestCase):
    """Ring: Bogen ab dem kleinsten Anteil über 0, voll bei 100 % und darüber begrenzt."""

    def ring(self, q) -> str:
        """Rendert den Ring für die Quote q mit Grenze 80 % und liefert das SVG."""
        return js_ausfuehren(("ring", "hoModus", "mitGrenze"), "const KONFIG = {ho_grenze: 80, ho_modus: 'grenze'};", f"ring({json.dumps(q)}, '–', false)")

    def bogen(self, q) -> str:
        """Liefert (Länge, Lücke) des Bogens im Ring für die Quote q oder None ohne Bogen."""
        treffer = re.search(r'class="fort"[^>]*stroke-dasharray="([\d.]+) ([\d.]+)"', self.ring(q))
        return treffer and (float(treffer.group(1)), float(treffer.group(2)))

    def test_winziger_anteil_hat_bogen(self):
        self.assertIsNotNone(self.bogen(0.0001))

    def test_ueber_hundert_prozent_voll_begrenzt(self):
        for q in (1, 1.5):
            with self.subTest(q=q):
                lang, umfang = self.bogen(q)
                self.assertAlmostEqual(lang, umfang, places=1)

    def test_bahn_bleibt_bei_leerem_ring(self):
        self.assertIn('class="bahn"', self.ring(None))
        self.assertIn('class="bahn"', self.ring(0))


@MIT_NODE
class KwAchseGrenzen(unittest.TestCase):
    """KW-Achse: mit dem neuen Abstand bleiben beide Zeilen im Bild, auch bei großer Schrift und am Jahreswechsel (53 KW, Schaltjahr)."""

    def texte(self, v, breite=480, schrift=None):
        """Rendert das Gleitzeit-Bild in Breite und Schrift nach Wahl und liefert (SVG, y-Werte der KW-Texte, Schriftgröße, Höhe)."""
        aufruf = f"[gzBildSvg({json.dumps(v)}, {breite}{'' if schrift is None else ', ' + str(schrift)}), GZ_SCHRIFT, GZ_HOEHE]"
        bild, normal, hoehe = node_zeit("bausteine/gleitzeit_verlauf.js", aufruf, vorher=STUBS + ZEIT_HELFER)
        ys = [float(y) for y in re.findall(r'<g class="kw[^"]*"><line [^>]*/><text x="[\d.]+" y="([\d.]+)"', bild)]
        return bild, ys, normal, hoehe

    def test_beide_zeilen_im_bild(self):
        for jahr in (2026, 2020, 2024):   # 2020: 53 KW und Schaltjahr, 2024: Schaltjahr
            v = {"jahr": jahr, "punkte": [{"datum": f"{jahr}-01-01", "saldo_min": 0}, {"datum": f"{jahr}-12-31", "saldo_min": -600}],
                 "plus_min": 600, "minus_min": 600}
            with self.subTest(jahr=jahr):
                bild, ys, schrift, hoehe = self.texte(v)
                self.assertTrue(ys)
                self.assertLessEqual(max(ys) + 0.25 * schrift, hoehe)   # Unterlänge der zweiten Zeile im Bild
                self.assertIn(f'viewBox="0 0 480 {hoehe}"', bild)

    def test_grosse_schrift_gleiche_lage(self):
        v = {"jahr": 2026, "punkte": [{"datum": "2026-03-02", "saldo_min": 0}], "plus_min": 0, "minus_min": 0}
        _, normal, schrift, hoehe = self.texte(v)
        _, gross, *_ = self.texte(v, schrift=24)
        # Teilmenge statt gleich: bei 24 px rückt „KW 51“ ganz ins Bild (ragte 19 px hinaus) und die Achse dünnt auf die groben Marken aus
        self.assertTrue(gross)
        self.assertLessEqual(set(gross), set(normal))
        self.assertLessEqual(max(gross) + 0.25 * schrift, hoehe)

    def test_null_minuten_ohne_grenzen(self):
        # Konto 0, keine Grenzen: die Zeichenfläche endet über der KW-Achse, die Texte überlappen die Fläche nicht.
        v = {"jahr": 2026, "punkte": [{"datum": "2026-01-05", "saldo_min": 0}], "plus_min": 0, "minus_min": 0}
        bild, ys, schrift, _ = self.texte(v)
        unten = max(float(y) for y in re.findall(r'<g class="kw[^"]*"><line [^>]*y2="([\d.]+)"/>', bild))
        self.assertGreaterEqual(min(ys) - schrift - unten, 4)


if __name__ == "__main__":
    unittest.main()
