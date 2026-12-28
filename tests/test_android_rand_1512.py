# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Android, Fund 15.12.2026: Seitenkopf unter der Statusleiste, Leiste unten unter der Gestenleiste (Android 15+, Edge-to-Edge).

Der WebView bleibt bildschirmfüllend hinter den Leisten (Hintergrund der Seite durchgehend wie auf dem iPhone); die Hülle gibt die Ränder als
CSS-Variablen --rand-oben/--rand-unten an die Seite, grundlage.css führt sie mit env(safe-area-inset-*) in --sicher-oben/--sicher-unten zusammen.
Nur die Tastatur bekommt Padding auf dem Rahmen um den WebView (der WebView übergeht eigenes Padding).
Quelltext-Prüfungen (kein Android im Testlauf)."""
import os
import re
import unittest

STAMM = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JAVA = os.path.join(STAMM, "mobil", "android", "app", "src", "main", "java", "de", "zeiterfassung", "app", "MainActivity.java")
CSS = os.path.join(STAMM, "app", "web", "grundlage.css")


def lesen(pfad):
    """Liest eine Datei als Text."""
    with open(pfad, encoding="utf-8") as datei:
        return datei.read()


def methode(java, name):
    """Schneidet den Rumpf einer Methode (Deklaration, nicht Aufruf) bis zur nächsten Javadoc heraus."""
    start = re.search(r"private [\w.]+ " + name + r"\(", java).start()
    ende = java.find("/**", start)
    return java[start:ende if ende > 0 else len(java)]


class RandAlsVariable(unittest.TestCase):
    """Hülle: Leisten als CSS-Variable an die Seite, nur die Tastatur als Padding."""

    def test_raender_nur_mit_geladener_seite(self):
        """Probe-Bau 15.12.2026: vor dem Laden (about:blank) warf evaluateJavascript „Cannot read properties of null (reading 'style')“;
        die Ränder gehen darum nur an ein vorhandenes documentElement."""
        self.assertIn("var d=document.documentElement;if(d){", lesen(JAVA))

    def test_webview_steckt_in_einem_rahmen(self):
        java = lesen(JAVA)
        self.assertNotIn("setContentView(web)", java)
        self.assertIn("setContentView(mitRand(web))", java)
        self.assertNotIn("web.setOnApplyWindowInsetsListener", java)

    def test_rahmen_polstert_tastatur_und_seiten(self):
        rumpf = methode(lesen(JAVA), "mitRand")
        # oben und unten nie (Hintergrund hinter den Leisten); links und rechts nur im Querformat (seitliche Leiste, Aussparung), das CSS kennt sie nicht
        self.assertRegex(rumpf, r"v\.setPadding\(leisten\.left, 0, leisten\.right, \w+\)")
        self.assertIn("Type.ime()", rumpf)
        self.assertIn("return android.view.WindowInsets.CONSUMED;", rumpf)

    def test_erst_ab_android_15(self):
        # Android 7 bis 14 ohne Edge-to-Edge: das Fenster hält den Abstand selbst
        rumpf = methode(lesen(JAVA), "mitRand")
        stelle = rumpf.index("setOnApplyWindowInsetsListener")
        self.assertRegex(rumpf[:stelle], r"SDK_INT >= 35")

    def test_raender_gehen_als_ganze_css_pixel_an_die_seite(self):
        java = lesen(JAVA)
        rumpf = methode(java, "randAnSeite")
        self.assertIn("--rand-oben", rumpf)
        self.assertIn("--rand-unten", rumpf)
        self.assertIn("evaluateJavascript", rumpf)
        # nur ganze Zahlen im Skript, nie Text von außen; aufgerundet, keine halben Pixel
        self.assertNotRegex(rumpf, r"evaluateJavascript\([^;]*String ")
        self.assertIn("Math.ceil", java)
        self.assertRegex(java, r"randOben\s*=")

    def test_unten_nur_was_die_tastatur_nicht_deckt(self):
        # schwebende oder geteilte Tastatur: sichtbar, aber Höhe 0 – dann bleibt der Rand der Gestenleiste
        rumpf = methode(lesen(JAVA), "mitRand")
        self.assertIn("Math.max(0, leisten.bottom - tastaturHoehe)", rumpf)
        self.assertNotIn("isVisible(", rumpf)

    def test_rahmen_fragt_die_raender_sofort_an(self):
        # die Meldungsseite wird erst nach dem Start eingesetzt, ohne Anfrage käme kein Rückruf
        rumpf = methode(lesen(JAVA), "mitRand")
        self.assertIn("rahmen.requestApplyInsets();", rumpf)

    def test_weiche_ueber_parameter_nicht_feld(self):
        rumpf = methode(lesen(JAVA), "mitRand")
        self.assertIn("istWeb", rumpf)
        self.assertNotIn("!= web", rumpf)

    def test_nach_jedem_laden_neu_gesetzt(self):
        java = lesen(JAVA)
        fertig = java[java.index("public void onPageFinished"):]
        fertig = fertig[:fertig.index("\n            }\n")]
        self.assertIn("randAnSeite()", fertig)


class RandSchonVorDemErstenZeichnen(unittest.TestCase):
    """Kein Sprung des Kopfs beim Start: Die Seite fragt die Ränder synchron über die Brücke ab, bevor sie zeichnet."""

    def test_bruecke_liefert_nur_zahlen(self):
        java = lesen(JAVA)
        rumpf = java[java.index("public String rand()"):]
        rumpf = rumpf[:rumpf.index("\n            }\n")]
        self.assertIn("eigeneSeite()", rumpf.split(";")[0])
        self.assertIn('return randOben + "," + randUnten;', rumpf)
        self.assertRegex(java, r"private volatile int randOben, randUnten;")

    def test_seite_setzt_sie_vorab(self):
        js = lesen(os.path.join(STAMM, "app", "web", "browserpruefung.js"))
        self.assertIn("ZeiterfassungHuelle", js)
        rumpf = js[js.index("function randVorab()"):]
        rumpf = rumpf[:rumpf.index("\n  }\n")]
        self.assertIn("try", rumpf)
        self.assertIn("isFinite", rumpf)                     # nur Zahlen kommen in die Variablen
        self.assertIn("--rand-oben", rumpf)
        self.assertIn("randVorab();", js)


class NavigationssymboleVorDerErstenMeldung(unittest.TestCase):
    """Ab Android 15 bis zur ersten Themen-Meldung: dunkle Navigationssymbole auf hellem Fenstergrund (hell), helle im Dunkel (values-night)."""

    def test_values_v35_mit_hellen_navigationsleisten(self):
        xml = lesen(os.path.join(STAMM, "mobil", "android", "app", "src", "main", "res", "values-v35", "fenster.xml"))
        self.assertIn('<item name="android:windowLightNavigationBar">true</item>', xml)
        self.assertIn('<item name="android:windowBackground">@color/fenster_grund</item>', xml)


class SichererRandImCss(unittest.TestCase):
    """grundlage.css: alle Ränder über --sicher-oben/--sicher-unten; fehlt die Variable der Hülle, gilt env() allein (Web, iPhone, Desktop unverändert)."""

    def test_variablen_nehmen_das_groessere(self):
        css = lesen(CSS)
        self.assertIn("--sicher-oben:max(env(safe-area-inset-top,0px),var(--rand-oben,0px))", css)
        self.assertIn("--sicher-unten:max(env(safe-area-inset-bottom,0px),var(--rand-unten,0px))", css)

    def test_env_nur_noch_in_den_variablen(self):
        css = lesen(CSS)
        self.assertEqual(len(re.findall(r"env\(safe-area-inset-(?:top|bottom)", css)), 2)   # links und rechts nutzt nur das Tag-Blatt im Querformat
        self.assertGreaterEqual(css.count("var(--sicher-oben)"), 4)
        self.assertGreaterEqual(css.count("var(--sicher-unten)"), 4)


class ThemaDerSeiteFuerDieLeisten(unittest.TestCase):
    """Symbole der Leisten und Fenstergrund folgen ab Android 15 der Wahl in der App, nicht dem Gerät (Hintergrund der Seite liegt hinter den Leisten)."""

    def test_seite_meldet_das_angewendete_thema(self):
        js = lesen(os.path.join(STAMM, "app", "web", "darstellung.js"))
        rumpf = js[js.index("function darstellung()"):js.index("function istDunkel()")]
        self.assertIn('try { window.ZeiterfassungHuelle?.themaMelden?.(dunkel ? "dunkel" : "hell"); } catch (e)', rumpf)

    def test_nur_bei_aenderung_anwenden(self):
        java = lesen(JAVA)
        rumpf = java[java.index("public void themaMelden(String thema)"):]
        rumpf = rumpf[:rumpf.index("\n            }\n")]
        self.assertIn("equals(seitenDunkel)", rumpf)

    def test_huelle_setzt_symbole_und_grund(self):
        java = lesen(JAVA)
        rumpf = methode(java, "leistenNachThema")
        self.assertIn("APPEARANCE_LIGHT_STATUS_BARS", rumpf)
        self.assertIn("APPEARANCE_LIGHT_NAVIGATION_BARS", rumpf)
        self.assertIn("setBackgroundDrawable", rumpf)
        self.assertRegex(rumpf, r"SDK_INT < 35")

    def test_systemwechsel_ueberschreibt_die_wahl_nicht(self):
        # fensterwerteSetzen läuft bei jedem Wechsel des Geräts; eine feste Wahl in der App muss danach wieder gelten
        rumpf = methode(lesen(JAVA), "fensterwerteSetzen")
        self.assertIn("leistenNachThema(", rumpf)


class LadeseiteNachGemerkterWahl(unittest.TestCase):
    """Fund 17.12.2026: Die Ladeseite „Zeiterfassung startet …“ folgte dem Gerät; bei App dunkel und Gerät hell blitzte sie hell auf.
    Die Hülle merkt sich das zuletzt gemeldete Thema und nimmt es beim Start für Ladeseite und Fenstergrund."""

    def test_gemeldetes_thema_wird_gemerkt(self):
        java = lesen(JAVA)
        rumpf = java[java.index("public void themaMelden(String thema)"):]
        rumpf = rumpf[:rumpf.index("\n            }\n")]
        self.assertIn("putBoolean(THEMA_DUNKEL, dunkel)", rumpf)

    def test_ladeseite_ohne_festes_farbschema(self):
        java = lesen(JAVA)
        ladeseite = java[java.index("String LADESEITE ="):]
        ladeseite = ladeseite[:ladeseite.index(";\n")]
        self.assertNotIn('content=\\"light dark\\"', ladeseite)
        self.assertIn('content=\\"%s\\"', ladeseite)

    def test_start_nimmt_gemerkte_wahl_vor_der_ladeseite(self):
        java = lesen(JAVA)
        start = java[java.index("protected void onCreate(Bundle zustand)"):]
        stelle = start.index("loadDataWithBaseURL(")
        self.assertIn("gemerktesThema()", start[:stelle])
        self.assertIn("leistenNachThema(", start[:stelle])
        rumpf = methode(java, "gemerktesThema")
        self.assertIn("contains(THEMA_DUNKEL)", rumpf)          # erster Start ohne Meldung: wie das Gerät
        self.assertIn('"light dark"', java[java.index("private String farbschema("):])


class MeldungsseiteMitAbstand(unittest.TestCase):
    """Die native Meldungsseite (WebView zu alt) bekommt ab Android 15 Padding auf allen Seiten, sie kennt keine CSS-Variablen."""

    def test_nativer_inhalt_mit_padding_oben_und_unten(self):
        rumpf = methode(lesen(JAVA), "mitRand")
        self.assertIn("leisten.top", rumpf.split("randOben")[0] + rumpf.split("else")[-1])
        self.assertRegex(rumpf, r"v\.setPadding\(leisten\.left, leisten\.top, leisten\.right, Math\.max\(leisten\.bottom, tastaturHoehe\)\)")


if __name__ == "__main__":
    unittest.main()
