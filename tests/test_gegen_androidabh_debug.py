# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zum Startbildschirm-Widget der Android-Fassung (Debugging 29.11.2026, androidabh), unabhängig vom Team geschrieben.
Verhalten der Meldung aus der Seite (widgetMelden in Node: Mitternacht, Jahreswechsel, Schaltjahr, 0 Minuten, ohne Hülle),
dazu Widget.java, Layout und Ressourcen gegeneinander: dieselben Kurzbefehle überall, nur feste Texte im Widget, Stand nicht in der Sicherung,
Touch-Flächen und Kontrast nach WCAG AA in Hell und Dunkel."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import webtext  # noqa: E402
from test_akzentfarben import kontrast  # noqa: E402
from test_sicherheit_android import HAUPT, KURZBEFEHLE, _lesen, _ohne_kommentare, _rumpf  # noqa: E402

JAVA = (HAUPT, "java", "de", "zeiterfassung", "app")
MINUTE_MS = 60_000
TEXT, BEDIEN = 4.5, 3.0                                       # WCAG AA: Schrift, Bedienelement
TAPETEN = ("#000000", "#FFFFFF")                              # ungünstigste Hintergründe hinter der halbdurchsichtigen Fläche


def _ms(t: datetime) -> int:
    """Zeitpunkt als ms seit 1970 (ohne Zeitzone gerechnet, für Node und Python gleich, da nur Differenzen zählen)."""
    return int((t - datetime(1970, 1, 1)).total_seconds() * 1000)


def melden(stempel, jetzt_ms: int, huelle: str = "rec") -> dict:
    """Führt widgetMelden aus stempeluhr.js in Node aus. stempel: stempelDaten (t0 = jetzt_ms) oder None; huelle: „rec“ (zeichnet auf),
    „keine“ (window ohne Hülle), „ohne_funktion“ (Hülle ohne uhrMelden), „wirft“ (uhrMelden wirft). Rückgabe: {"aufrufe": [[beginn, art], ...], "fehler": str}."""
    js = webtext.lesen("stempeluhr.js")
    sekunden = re.search(r"^function stempelSekunden\(\).*$", js, re.M).group(0)
    widget = webtext.block(js, "function widgetMelden(")
    huellen = {"rec": "{uhrMelden(b, a) { aufrufe.push([b, a]); }}", "keine": "undefined", "ohne_funktion": "{}",
               "wirft": "{uhrMelden() { throw new Error('kaputt'); }}"}
    prog = "\n".join([
        "const aufrufe = []; const window = {ZeiterfassungHuelle: " + huellen[huelle] + "};",
        f"Date.now = () => {jetzt_ms};",
        f"let stempelDaten = {json.dumps(stempel)};",
        "const pauseHeute = () => false, pauseGemerkt = () => null, uhrMeldungAn = () => true;",   # Pause und Schalter prüft test_widget_pause_android
        "const wandZeitpunkt = Date.parse, wanduhrAbweichung = () => null;",   # Dienst in derselben Zone; Reise prüft test_zeitzone_reisen_oberflaeche
        sekunden, widget,
        "let fehler = '';",
        "try { widgetMelden(!!(stempelDaten && stempelDaten.laeuft)); } catch (e) { fehler = String(e); }",
        "console.log(JSON.stringify({aufrufe, fehler}));"])
    with tempfile.TemporaryDirectory() as ordner:
        datei = os.path.join(ordner, "melden.js")
        with open(datei, "w", encoding="utf-8") as f:
            f.write(prog)
        aus = subprocess.run(["node", datei], capture_output=True, text=True, encoding="utf-8", timeout=60)
    if aus.returncode:
        raise AssertionError(aus.stderr)
    return json.loads(aus.stdout)


def laufend(beginn: datetime, jetzt: datetime, art: str = "ho") -> dict:
    """stempelDaten, wie GET /api/stempel sie liefert (Sekunden seit dem Beginn, abgeschnitten), mit t0 = jetzt."""
    return {"laeuft": True, "art": art, "sekunden": int((jetzt - beginn).total_seconds()), "t0": _ms(jetzt)}


def minute(ms: int) -> int:
    """Auf die Minute gerundet wie Widget.uhrSetzen (Math.round)."""
    return round(ms / MINUTE_MS) * MINUTE_MS


class SeiteMeldetBeginn(unittest.TestCase):
    """Die Seite meldet den Beginn der Uhr so, dass die Hülle nach dem Runden genau die gebuchte Minute bekommt, auch über Datumsgrenzen."""

    def pruefe(self, beginn: datetime, jetzt: datetime, art: str = "ho"):
        """Ein Aufruf, Beginn nach dem Runden gleich der Minute des Beginns, Ort unverändert."""
        r = melden(laufend(beginn, jetzt, art), _ms(jetzt))
        self.assertEqual(r["fehler"], "")
        self.assertEqual(len(r["aufrufe"]), 1)
        gesendet, ort = r["aufrufe"][0]
        self.assertEqual(minute(gesendet), _ms(beginn))
        self.assertEqual(ort, art)

    def test_homeoffice_am_vormittag(self):
        self.pruefe(datetime(2030, 3, 5, 7, 30), datetime(2030, 3, 5, 10, 15, 42))

    def test_buero_meldet_dst(self):
        self.pruefe(datetime(2030, 3, 5, 7, 30), datetime(2030, 3, 5, 8, 0, 1), "dst")

    def test_null_minuten_beginn_ist_jetzt(self):
        """Gerade gekommen (0 Sekunden): Beginn = jetzt, größer 0, damit das Widget 00:00 zeigt und nicht „Keine Zeit läuft“."""
        jetzt = datetime(2030, 3, 5, 9, 0)
        r = melden(laufend(jetzt, jetzt), _ms(jetzt))
        self.assertEqual(r["aufrufe"], [[_ms(jetzt), "ho"]])

    def test_ueber_mitternacht(self):
        self.pruefe(datetime(2030, 3, 5, 23, 59), datetime(2030, 3, 6, 0, 1, 30))

    def test_jahreswechsel(self):
        self.pruefe(datetime(2030, 12, 31, 22, 45), datetime(2031, 1, 1, 0, 30, 59))

    def test_schaltjahr_29_februar(self):
        self.pruefe(datetime(2028, 2, 28, 23, 0), datetime(2028, 2, 29, 1, 0, 15))

    def test_feiertag_1_mai_wie_jeder_tag(self):
        """Am Feiertag (1. Mai) gestempelt: das Widget zeigt die laufende Uhr wie an jedem Tag, Zählregeln macht nur der Dienst."""
        self.pruefe(datetime(2030, 5, 1, 9, 0), datetime(2030, 5, 1, 9, 45))

    def test_halbe_minute_nach_dem_abruf_bleibt_die_minute(self):
        """Die Seite rechnet den Beginn aus Sekunden + vergangener Zeit zurück; 29 s nach dem Abruf darf er nicht auf die nächste Minute springen."""
        beginn, abruf = datetime(2030, 3, 5, 7, 30), datetime(2030, 3, 5, 9, 0, 0)
        daten = laufend(beginn, abruf)
        r = melden(daten, _ms(abruf) + 29_000)
        self.assertEqual(minute(r["aufrufe"][0][0]), _ms(beginn))


class SeiteOhneLaufendeUhr(unittest.TestCase):
    """Ohne laufende Uhr meldet die Seite 0 und leeren Ort; ohne Hülle oder mit kaputter Hülle passiert nichts und nichts bricht ab."""

    JETZT = _ms(datetime(2030, 3, 5, 12, 0))

    def test_keine_uhr_meldet_null(self):
        self.assertEqual(melden({"laeuft": False, "heute": {}}, self.JETZT)["aufrufe"], [[0, ""]])

    def test_noch_kein_stand_meldet_null(self):
        self.assertEqual(melden(None, self.JETZT)["aufrufe"], [[0, ""]])

    def test_ohne_huelle_kein_fehler(self):
        for art in ("keine", "ohne_funktion", "wirft"):
            with self.subTest(huelle=art):
                r = melden(laufend(datetime(2030, 3, 5, 8, 0), datetime(2030, 3, 5, 12, 0)), self.JETZT, art)
                self.assertEqual(r["fehler"], "")


class EinheitlicheKurzbefehle(unittest.TestCase):
    """Widget, Hülle und App-Symbol kennen genau dieselben Kurzbefehle; Knöpfe und Layout passen zusammen."""

    def setUp(self):
        """Liest Widget.java ohne Kommentare und das Layout widget.xml."""
        self.java = _ohne_kommentare(_lesen(*JAVA, "Widget.java"))
        self.layout = _lesen(HAUPT, "res", "layout", "widget.xml")

    def test_widget_knoepfe_gleich_den_kurzbefehlen_der_huelle(self):
        haupt = _ohne_kommentare(_lesen(*JAVA, "MainActivity.java"))
        liste = re.search(r"KURZBEFEHLE = \{([^}]*)\}", haupt).group(1)
        self.assertEqual(tuple(re.findall(r'"(\w+)"', liste)), KURZBEFEHLE)
        self.assertEqual(tuple(re.findall(r'knopf\(c, v, R\.id\.\w+, "(\w+)"\)', self.java)), KURZBEFEHLE)

    def test_widget_knoepfe_gleich_den_symbol_kurzbefehlen(self):
        kurz = _lesen(HAUPT, "res", "xml", "shortcuts.xml")
        self.assertEqual(tuple(re.findall(r'android:name="kurzbefehl" android:value="(\w+)"', kurz)), KURZBEFEHLE)

    def test_alle_ids_aus_widget_java_stehen_im_layout(self):
        ids = set(re.findall(r"R\.id\.(\w+)", self.java))
        self.assertTrue(ids)
        for i in ids:
            with self.subTest(id=i):
                self.assertIn(f'android:id="@+id/{i}"', self.layout)

    def test_jeder_knopf_hat_sichtbaren_text(self):
        """Screenreader liest den Text des Knopfs; jeder Knopf trägt einen Text aus strings.xml, der dort existiert."""
        texte = _lesen(HAUPT, "res", "values", "strings.xml")
        knoepfe = re.findall(r"<Button(.*?)/>", self.layout, re.S)
        self.assertEqual(len(knoepfe), len(KURZBEFEHLE))
        for k in knoepfe:
            name = re.search(r'android:text="@string/(\w+)"', k).group(1)
            self.assertRegex(texte, rf'<string name="{name}">[^<]+</string>')


class NurFesteTexteImWidget(unittest.TestCase):
    """Sicherheit: Text aus der Seite (Ort) gelangt nie ins Widget; angezeigt werden nur strings.xml, Uhrzeit und Dauer."""

    def setUp(self):
        """Liest Widget.java ohne Kommentare."""
        self.java = _ohne_kommentare(_lesen(*JAVA, "Widget.java"))

    def test_settextviewtext_nur_mit_festen_texten_oder_dauer(self):
        aufrufe = re.findall(r"setTextViewText\(R\.id\.\w+, ([^;]+)\);", self.java)
        self.assertTrue(aufrufe)
        for a in aufrufe:
            with self.subTest(wert=a):
                # fuss: nur aus Zahlen der Seite und festen Texten gebaut (Widget.fuss), nie aus Text der Seite
                self.assertTrue(a.startswith("c.getString(") and "R.string." in a or a in ("dauer", "fuss"), a)

    def test_ort_nur_als_index_in_feste_liste(self):
        """Der gemerkte Ort wird nur als Index in ORTE benutzt und gespeichert wird nur ein Wert aus ORTE, nie der übergebene Text."""
        setzen = _rumpf(self.java, "static void uhrSetzen(Context c, long beginn, String art, long pause, long soll, boolean meldung) {")
        self.assertIn("ORTE[ort]", setzen)
        self.assertNotIn("putString(ART, art)", setzen)

    def test_seit_format_hat_zwei_platzhalter(self):
        texte = _lesen(HAUPT, "res", "values", "strings.xml")
        self.assertIn('<string name="widget_seit">%1$s seit %2$s</string>', texte)

    def test_sichtbar_buero_statt_dienststelle(self):
        """Sichtbar überall „Büro“ statt „Dienststelle“ (CLAUDE.md)."""
        texte = _lesen(HAUPT, "res", "values", "strings.xml")
        for name in ("widget_ort_dst", "kurzbefehl_kommen_dst_kurz"):
            self.assertRegex(texte, rf'<string name="{name}">Büro</string>')
        self.assertNotIn("Dienststelle", self.java + texte)

    def test_mit_datum_wenn_seit_frueherem_tag(self):
        """Läuft die Uhr seit gestern (Mitternacht), zeigt das Widget das Datum mit; heute nur die Uhrzeit, deutsches Format."""
        self.assertIn('"dd.MM., HH:mm"', self.java)
        self.assertIn('"HH:mm"', self.java)
        self.assertIn("Locale.GERMANY", self.java)


class StandNichtInDerSicherung(unittest.TestCase):
    """Der Stand des Widgets liegt in den Einstellungen der Hülle; die Sicherungsregeln nehmen nur die Datenbank, keine Einstellungen."""

    def test_sicherungsregeln_ohne_einstellungen(self):
        for datei in ("backup_rules.xml", "data_extraction_rules.xml"):
            with self.subTest(datei=datei):
                regeln = re.sub(r"<!--.*?-->", "", _lesen(HAUPT, "res", "xml", datei), flags=re.S)
                self.assertNotIn('domain="sharedpref"', regeln)
                self.assertEqual(set(re.findall(r'<include[^>]*path="([^"]+)"', regeln)), {"daten/zeiterfassung.db"})


class TouchUndKontrast(unittest.TestCase):
    """Knöpfe mindestens 44 px (48 dp), Schrift 4,5:1 gegen die Fläche in Hell und Dunkel, auch über schwarzem und weißem Hintergrund."""

    def farben(self, ordner: str) -> dict:
        """Farben aus values/widget.xml, überschrieben aus ordner (values-night)."""
        werte = dict(re.findall(r'<color name="(\w+)">(#[0-9A-Fa-f]+)</color>', _lesen(HAUPT, "res", "values", "widget.xml")))
        if ordner != "values":
            werte.update(re.findall(r'<color name="(\w+)">(#[0-9A-Fa-f]+)</color>', _lesen(HAUPT, "res", ordner, "widget.xml")))
        return werte

    @staticmethod
    def flaeche(argb: str, tapete: str) -> str:
        """#AARRGGBB über der Tapete gemischt, als #RRGGBB."""
        a = int(argb[1:3], 16) / 255
        oben = [int(argb[i:i + 2], 16) for i in (3, 5, 7)]
        unten = [int(tapete[i:i + 2], 16) for i in (1, 3, 5)]
        return "#" + "".join(f"{round(o * a + u * (1 - a)):02x}" for o, u in zip(oben, unten))

    def test_knopf_hoehe_mindestens_48dp(self):
        stil = _lesen(HAUPT, "res", "values", "widget.xml")
        self.assertGreaterEqual(int(re.search(r'"android:layout_height">(\d+)dp<', stil).group(1)), 48)

    def test_knopfschrift_auf_knopf(self):
        for ordner in ("values", "values-night"):
            with self.subTest(modus=ordner):
                self.assertGreaterEqual(kontrast("#FFFFFF", self.farben(ordner)["widget_knopf"]), TEXT)

    def test_schrift_auf_flaeche_hell_und_dunkel(self):
        for ordner in ("values", "values-night"):
            werte = self.farben(ordner)
            for tapete in TAPETEN:
                with self.subTest(modus=ordner, tapete=tapete):
                    self.assertGreaterEqual(kontrast(werte["widget_text"], self.flaeche(werte["widget_flaeche"], tapete)), TEXT)

    def test_knopf_hebt_sich_von_der_flaeche_ab(self):
        """Bedienelement 3:1 gegen die Fläche (Projektmaß BEDIEN, WCAG 1.4.11), in Hell und Dunkel."""
        for ordner in ("values", "values-night"):
            werte = self.farben(ordner)
            for tapete in TAPETEN:
                with self.subTest(modus=ordner, tapete=tapete):
                    self.assertGreaterEqual(kontrast(werte["widget_knopf"], self.flaeche(werte["widget_flaeche"], tapete)), BEDIEN)


if __name__ == "__main__":
    unittest.main()
