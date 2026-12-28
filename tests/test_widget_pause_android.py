# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Android-Hülle, Bedienung 16.12.2026 Punkte 8 bis 10: Widget und Kurzbefehle mit „Pause“ und „Weiter“, „Soll um hh:mm“ im Widget und eine leise,
dauerhafte Benachrichtigung, solange die Uhr läuft. Die Seite rechnet alles (Stand aus GET /api/stempel) und meldet der Hülle nur Zahlen;
die Hülle prüft die Grenzen und zeigt feste Texte aus strings.xml."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import webtext  # noqa: E402
from test_hilfe import hilfe  # noqa: E402
from test_sicherheit_android import HAUPT, _lesen, _ohne_kommentare, _rumpf  # noqa: E402

JAVA = (HAUPT, "java", "de", "zeiterfassung", "app")
HEUTE = "2026-12-16"


def melden(stempel, speicher=None, huelle: str = "rec") -> dict:
    """Führt widgetMelden(l) aus stempeluhr.js in Node (Zeitzone Europe/Berlin, heute HEUTE 12:00) aus. stempel: stempelDaten; speicher: lokaler Speicher.
    Rückgabe: {"aufrufe": [[beginn, art, pause, soll, meldung] mit Zeitpunkten als „JJJJ-MM-TT hh:mm“ oder 0], "fehler": str}."""
    js = webtext.lesen("stempeluhr.js")
    huellen = {"rec": "{uhrMelden(...a) { aufrufe.push(a); }}", "keine": "undefined", "wirft": "{uhrMelden() { throw new Error('kaputt'); }}"}
    zeilen = [re.search(rf"^(const|function) {n}\b.*$", js, re.M).group(0) for n in ("pauseGemerkt", "pauseHeute", "stempelSekunden", "UHR_MELDUNG", "uhrMeldungAn")]
    prog = "\n".join([
        "const aufrufe = []; const window = {ZeiterfassungHuelle: " + huellen[huelle] + "};",
        f"const ECHT = Date; Date = class extends ECHT {{ constructor(...a) {{ super(...(a.length ? a : [{json.dumps(HEUTE + 'T12:00')}])); }} static now() {{ return new ECHT({json.dumps(HEUTE + 'T12:00')}).getTime(); }} }};",
        f"const zeitHeuteIso = () => {json.dumps(HEUTE)};",
        f"const SPEICHER = {json.dumps(speicher or {})}; const speicher = {{l: (k, v) => k in SPEICHER ? SPEICHER[k] : v}};",
        f"let stempelDaten = {json.dumps(stempel)}; if (stempelDaten) stempelDaten.t0 = Date.now();",
        "const wandZeitpunkt = Date.parse, wanduhrAbweichung = () => null;",   # Dienst in derselben Zone; Reise prüft test_zeitzone_reisen_oberflaeche
        *zeilen, webtext.block(js, "function widgetMelden("),
        "const zwei = n => String(n).padStart(2, '0'), lokal = z => { if (!z) return 0; const d = new ECHT(z); return `${d.getFullYear()}-${zwei(d.getMonth() + 1)}-${zwei(d.getDate())} ${zwei(d.getHours())}:${zwei(d.getMinutes())}`; };",
        "let fehler = '';",
        "try { widgetMelden(!!(stempelDaten && stempelDaten.laeuft)); } catch (e) { fehler = String(e); }",
        "console.log(JSON.stringify({aufrufe: aufrufe.map(([b, a, p, s, m]) => [lokal(b), a, lokal(p), lokal(s), m]), fehler}));"])
    with tempfile.TemporaryDirectory() as ordner:
        datei = os.path.join(ordner, "widget.js")
        with open(datei, "w", encoding="utf-8") as f:
            f.write(prog)
        aus = subprocess.run(["node", datei], capture_output=True, text=True, encoding="utf-8", timeout=60, env={**os.environ, "TZ": "Europe/Berlin"})
    if aus.returncode:
        raise AssertionError(aus.stderr)
    return json.loads(aus.stdout)


LAUFEND = {"laeuft": True, "art": "ho", "start": HEUTE + "T07:30:00", "start_text": "07:30", "start_datum": HEUTE, "sekunden": 4.5 * 3600,
           "soll_erreicht_um": HEUTE + "T16:12:00"}


class WidgetMeldenSeite(unittest.TestCase):
    """Was die Seite der Hülle meldet: Beginn und Ort wie bisher, dazu Beginn der Pause von heute, Zeitpunkt „Soll erreicht“ und den Schalter."""

    def test_laufende_uhr_mit_soll(self):
        self.assertEqual(melden(LAUFEND)["aufrufe"], [[HEUTE + " 07:30", "ho", 0, HEUTE + " 16:12", True]])

    def test_soll_ueber_mitternacht_und_leer(self):
        morgen = melden({**LAUFEND, "soll_erreicht_um": "2026-12-17T00:05:00"})["aufrufe"][0]
        self.assertEqual(morgen[3], "2026-12-17 00:05")
        for leer in ("", None):
            self.assertEqual(melden({**LAUFEND, "soll_erreicht_um": leer})["aufrufe"][0][3], 0, leer)

    def test_pause_von_heute(self):
        pause = {"laeuft": False, "pause": {"datum": HEUTE, "seit": "10:30", "art": "dst"}}
        self.assertEqual(melden(pause)["aufrufe"], [[0, "", HEUTE + " 10:30", 0, True]])

    def test_pause_von_gestern_und_ohne_pause(self):
        """Eine Pause von gestern zeigt das Widget nicht (die Seite meldet sie beim Start als „nicht beendet“); ohne Pause und ohne Uhr alles 0."""
        gestern = {"laeuft": False, "pause": {"datum": "2026-12-15", "seit": "10:30", "art": "ho"}}
        self.assertEqual(melden(gestern)["aufrufe"], [[0, "", 0, 0, True]])
        self.assertEqual(melden({"laeuft": False})["aufrufe"], [[0, "", 0, 0, True]])
        self.assertEqual(melden(None)["aufrufe"], [[0, "", 0, 0, True]])

    def test_schalter_aus(self):
        self.assertEqual(melden(LAUFEND, {"ho_uhr_meldung": "aus"})["aufrufe"][0][4], False)

    def test_ohne_huelle_kein_fehler(self):
        for huelle in ("keine", "wirft"):
            self.assertEqual(melden(LAUFEND, huelle=huelle)["fehler"], "", huelle)


def tag_melden(tag, laeuft=False, huelle: str = "rec") -> dict:
    """Führt widgetTagMelden(tag) aus stempeluhr.js in Node aus (tagAbwesend nachgebaut: Art gesetzt). Rückgabe: {"aufrufe": [[soll, ist]], "fehler": str}."""
    js = webtext.lesen("stempeluhr.js")
    huellen = {"rec": "{tagMelden(...a) { aufrufe.push(a); }}", "keine": "undefined", "wirft": "{tagMelden() { throw new Error('kaputt'); }}"}
    prog = "\n".join([
        "const aufrufe = []; const window = {ZeiterfassungHuelle: " + huellen[huelle] + "};",
        "const tagAbwesend = t => !!t.art;",
        f"let stempelDaten = {json.dumps({'laeuft': laeuft})};",
        webtext.block(js, "function widgetTagMelden("),
        "let fehler = '';",
        f"try {{ widgetTagMelden({json.dumps(tag)}); }} catch (e) {{ fehler = String(e); }}",
        "console.log(JSON.stringify({aufrufe, fehler}));"])
    with tempfile.TemporaryDirectory() as ordner:
        datei = os.path.join(ordner, "tag.js")
        with open(datei, "w", encoding="utf-8") as f:
            f.write(prog)
        aus = subprocess.run(["node", datei], capture_output=True, text=True, encoding="utf-8", timeout=60)
    if aus.returncode:
        raise AssertionError(aus.stderr)
    return json.loads(aus.stdout)


class WidgetTagMelden(unittest.TestCase):
    """Was die Seite für die Fußzeile des Widgets meldet: Tagessoll und Ist von heute (Minuten), Grenzfälle 0 und Abwesenheit."""

    def test_arbeitstag_ohne_und_mit_uhr(self):
        tag = {"soll_min": 480, "arbeit_min": 456, "ist_min": 252}
        self.assertEqual(tag_melden(tag)["aufrufe"], [[456, 252]])
        self.assertEqual(tag_melden(tag, laeuft=True)["aufrufe"], [[456, -1]])

    def test_freier_tag_null_minuten_und_abwesenheit(self):
        self.assertEqual(tag_melden({"soll_min": 0, "arbeit_min": 0, "ist_min": 0})["aufrufe"], [[0, 0]])
        self.assertEqual(tag_melden({"soll_min": 480, "arbeit_min": 480})["aufrufe"], [[480, 0]])
        self.assertEqual(tag_melden({"art": "urlaub", "soll_min": 0, "ist_min": 0})["aufrufe"], [[-1, 0]])

    def test_ohne_huelle_kein_fehler(self):
        for huelle in ("keine", "wirft"):
            self.assertEqual(tag_melden({"soll_min": 480, "arbeit_min": 480}, huelle=huelle)["fehler"], "", huelle)


class KurzbefehlPauseWeiter(unittest.TestCase):
    """kurzbefehl("pause") und kurzbefehl("weiter") buchen nur, wenn die Lage passt, auf denselben Wegen wie die Karte Heute; sonst öffnet sich das Blatt."""

    def setUp(self):
        """Liest den Rumpf von kurzbefehl()."""
        self.js = webtext.block(webtext.lesen("stempeluhr.js"), "async function kurzbefehl(kennung) {")

    def test_pause_nur_bei_laufender_uhr(self):
        self.assertIn('kennung === "pause") return laeuft && !gehenNachtragen() ? pauseMachen() : stempelBlatt()', self.js)

    def test_weiter_nur_in_einer_pause_von_heute(self):
        self.assertIn('kennung === "weiter") return pauseHeute() ? weiterMachen() : stempelBlatt()', self.js)

    def test_erst_nach_dem_laden(self):
        laden = self.js.index("await stempelLaden()")
        self.assertLess(laden, self.js.index("pauseMachen()"))
        self.assertLess(laden, self.js.index("weiterMachen()"))


class WidgetHuelle(unittest.TestCase):
    """Widget.java: nimmt nur Zahlen an, prüft ihre Grenzen, zeigt in der Pause „Pause seit“ und „Weiter“, bei laufender Uhr „Soll um“, Pause und Gehen."""

    def setUp(self):
        """Liest Widget.java, MainActivity.java und das Layout."""
        self.java = _ohne_kommentare(_lesen(*JAVA, "Widget.java"))
        self.haupt = _ohne_kommentare(_lesen(*JAVA, "MainActivity.java"))
        self.layout = _lesen(HAUPT, "res", "layout", "widget.xml")
        self.texte = _lesen(HAUPT, "res", "values", "strings.xml")

    def test_bruecke_nur_zahlen_und_schalter(self):
        self.assertIn("public void uhrMelden(long beginn, String art, long pause, long soll, boolean meldung) {", self.haupt)
        rumpf = _rumpf(self.haupt, "public void uhrMelden(long beginn, String art, long pause, long soll, boolean meldung) {")
        self.assertIn("Widget.uhrSetzen(getApplicationContext(), beginn, art, pause, soll, meldung)", rumpf)
        self.assertIn("meldungErlaubnisFragen()", rumpf)                     # das vorhandene Recht der Erinnerung, erst bei Bedarf

    def test_grenzen_geprueft(self):
        setzen = _rumpf(self.java, "static void uhrSetzen(Context c, long beginn, String art, long pause, long soll, boolean meldung) {")
        self.assertIn("pause > 0 && pause <= jetzt + SPIELRAUM_MS", setzen)
        self.assertIn("Math.abs(soll - jetzt) <= SOLL_SPIELRAUM_MS", setzen)
        for schluessel in ("PAUSE", "SOLL", "MELDUNG"):
            self.assertIn(schluessel, setzen)
        self.assertIn("Uhrmeldung.zeichnen(c)", setzen)

    def test_knoepfe_und_zeilen(self):
        for knopf in ("widget_pause", "widget_weiter", "widget_fuss"):
            self.assertIn(f'android:id="@+id/{knopf}"', self.layout)
        ansicht = _rumpf(self.java, "private static RemoteViews ansicht(Context c, int hoehe) {")
        self.assertIn('knopf(c, v, R.id.widget_pause, "pause")', ansicht)
        self.assertIn('knopf(c, v, R.id.widget_weiter, "weiter")', ansicht)
        self.assertIn("R.string.widget_pause_seit", ansicht)
        self.assertIn("R.string.widget_fuss_erreicht", _rumpf(self.java, "static String fuss(Context c, boolean laeuft, long soll) {"))
        self.assertIn('<string name="widget_pause_seit">Pause seit %1$s</string>', self.texte)
        self.assertIn('<string name="widget_fuss_erreicht">erreicht um %1$s</string>', self.texte)
        self.assertIn('<string name="kurzbefehl_pause">Pause</string>', self.texte)
        self.assertIn('<string name="kurzbefehl_weiter">Weiter</string>', self.texte)

    def test_knopf_hoehe(self):
        """Touch-Flächen: alle Knöpfe nutzen den Stil WidgetKnopf (mindestens 48 dp)."""
        knoepfe = re.findall(r"<Button(.*?)/>", self.layout, re.S)
        self.assertEqual(len(knoepfe), 5)
        for knopf in knoepfe:
            self.assertIn('style="@style/WidgetKnopf"', knopf)


class UhrmeldungHuelle(unittest.TestCase):
    """Uhrmeldung.java: leise, dauerhaft, nur solange die Uhr läuft, nur mit erlaubten Benachrichtigungen und Schalter an; Gehen und Pause als Kurzbefehl."""

    def setUp(self):
        """Liest Uhrmeldung.java, MainActivity.java, Erinnerung.java und das Manifest."""
        self.java = _ohne_kommentare(_lesen(*JAVA, "Uhrmeldung.java"))
        self.haupt = _ohne_kommentare(_lesen(*JAVA, "MainActivity.java"))
        self.erinnerung = _ohne_kommentare(_lesen(*JAVA, "Erinnerung.java"))
        self.manifest = _lesen(HAUPT, "AndroidManifest.xml")

    def test_leiser_eigener_kanal(self):
        self.assertIn("NotificationManager.IMPORTANCE_LOW", self.java)
        self.assertIn('KANAL = "uhr_laeuft"', self.java)
        self.assertIn("Notification.PRIORITY_LOW", self.java)             # Android 7 kennt keine Kanäle
        self.assertIn(".setOngoing(true)", self.java)
        self.assertIn(".setOnlyAlertOnce(true)", self.java)
        self.assertNotIn("MELDUNG_ID = 1", self.java)                     # eigene Kennung, nicht die der Erinnerung

    def test_nur_mit_uhr_recht_und_schalter(self):
        zeichnen = _rumpf(self.java, "static void zeichnen(Context c) {")
        bedingung = zeichnen.split("m.cancel(MELDUNG_ID)")[0]
        for teil in ("Widget.beginn(c)", "Widget.ort(c)", "Widget.meldungAn(c)", "areNotificationsEnabled()"):
            self.assertIn(teil, bedingung)

    def test_knoepfe_ueber_den_alias(self):
        self.assertIn('Widget.kurzbefehl(c, GEHEN, "gehen")', self.java)
        self.assertIn('Widget.kurzbefehl(c, PAUSE, "pause")', self.java)
        widget = _ohne_kommentare(_lesen(*JAVA, "Widget.java"))
        self.assertIn("MainActivity.KURZBEFEHL_ZIEL", _rumpf(widget, "static PendingIntent kurzbefehl(Context c, int code, String kennung) {"))

    def test_kein_neues_recht_und_kein_dienst(self):
        rechte = re.findall(r'<uses-permission android:name="([^"]+)"', self.manifest)
        self.assertEqual(rechte, ["android.permission.INTERNET", "android.permission.ACCESS_LOCAL_NETWORK", "android.permission.CAMERA",
                                  "android.permission.POST_NOTIFICATIONS", "android.permission.RECEIVE_BOOT_COMPLETED", "android.permission.SCHEDULE_EXACT_ALARM",
                                  "android.permission.REQUEST_INSTALL_PACKAGES", "android.permission.UPDATE_PACKAGES_WITHOUT_USER_ACTION"])
        self.assertNotIn("<service", self.manifest)

    def test_recht_erteilt_und_neustart_zeichnen(self):
        self.assertIn("Uhrmeldung.zeichnen(getApplicationContext())", _rumpf(self.haupt, "public void onRequestPermissionsResult("))
        self.assertIn("Uhrmeldung.zeichnen(c)", _rumpf(self.erinnerung, "public void onReceive(Context c, Intent i) {"))


class UhrmeldungSeite(unittest.TestCase):
    """Schalter nur in der Android-Fassung und nur auf diesem Gerät; Hilfe nennt Widget, Kurzbefehle und Benachrichtigung."""

    def test_schalter_nur_android(self):
        js = webtext.lesen("seiten/einstellungen_aussehen.js")
        karte = webtext.block(js, "function uhrMeldungKarte(")
        self.assertIn('PLATTFORM !== "android"', karte)
        self.assertIn("data-nur-geraet", karte)
        self.assertIn('data-wechsel="uhrMeldungSchalten"', karte)
        self.assertIn("uhrMeldungSchalten", webtext.lesen("anlauf.js").split("const WECHSEL = {")[1].split("};")[0])

    def test_hilfe(self):
        android = hilfe(plattform="android")["html"]
        self.assertIn("<b>Pause</b>", android)
        self.assertIn("Soll um", android)
        self.assertIn("Benachrichtigung, solange die Uhr läuft", android)
        self.assertNotIn("Benachrichtigung, solange die Uhr läuft", hilfe(plattform="desktop")["html"])


sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
try:
    from werkzeuge.bauen import wiki_bilder  # noqa: E402
except ImportError:                      # GitHub-Kopie: das Wiki-Werkzeug kommt nicht mit
    wiki_bilder = None
WIKI_SEITE = os.path.join(os.environ.get("ZEITERFASSUNG_WIKI") or (wiki_bilder.WIKI if wiki_bilder else ""), "Bedienung-Zeiten-und-Stempeluhr.md")


def wiki_abschnitte() -> dict:
    """Abschnitte der Wiki-Seite Bedienung-Zeiten-und-Stempeluhr als {GitHub-Anker: Text bis zur nächsten Überschrift ##}."""
    with open(WIKI_SEITE, encoding="utf-8") as f:
        teile = re.split(r"^## ", f.read(), flags=re.M)[1:]
    return {re.sub(r"[^\w\- ]", "", t.split("\n")[0].strip().lower()).replace(" ", "-"): t for t in teile}


@unittest.skipUnless(os.path.isfile(WIKI_SEITE), "Wiki nicht auf diesem Rechner")
class UhrmeldungWiki(unittest.TestCase):
    """Die Links der Hilfe (HILFE_WIKI) führen auf vorhandene Abschnitte, und das Wiki nennt Pause, Weiter und „Soll um“."""

    def setUp(self):
        """Liest die Abschnitte des Wikis und die Ziele der Hilfe-Links uhr_meldung, widget und kurzbefehle."""
        self.abschnitte = wiki_abschnitte()
        js = webtext.lesen("seiten/hilfe.js")
        self.ziel = {k: re.search(rf'^  {k}: "Bedienung-Zeiten-und-Stempeluhr#([^"]+)"', js, re.M)[1] for k in ("uhr_meldung", "widget", "kurzbefehle")}

    def test_anker_da(self):
        for k, anker in self.ziel.items():
            with self.subTest(k):
                self.assertIn(anker, self.abschnitte)

    def test_widget_mit_pause_weiter_und_soll(self):
        text = self.abschnitte[self.ziel["widget"]]
        for wort in ("**Pause**", "**Weiter**", "erreicht um", "Pause seit"):
            with self.subTest(wort):
                self.assertIn(wort, text)

    def test_kurzbefehle_fuenf(self):
        text = self.abschnitte[self.ziel["kurzbefehle"]]
        for wort in ("**Pause**", "**Weiter**", "fünf"):
            with self.subTest(wort):
                self.assertIn(wort, text)

    def test_benachrichtigung(self):
        text = self.abschnitte[self.ziel["uhr_meldung"]]
        for wort in ("**Gehen**", "**Pause**", "Android 14", "Einstellungen → Aussehen"):
            with self.subTest(wort):
                self.assertIn(wort, text)


if __name__ == "__main__":
    unittest.main()
