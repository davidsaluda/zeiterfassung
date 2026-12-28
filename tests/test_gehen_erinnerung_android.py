# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Benachrichtigung „Gehen vergessen?“ der Android-Fassung (Debugging 29.11.2026, Entscheidung des Entwicklers): dieselbe Regel wie die Rückfrage der
Web-App (nachRegelzeit). Die Seite meldet der Hülle nur den Zeitpunkt, ab dem die Uhr nach dem Ende der Regelarbeitszeit läuft (0 = nichts planen);
die Hülle plant den Alarm genau, wenn das Recht für exakte Alarme besteht, sonst im Fenster von 10 Minuten plus einem ungenauen Alarm und zeigt feste Texte aus strings.xml."""
import importlib.util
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
LAUFEND = {"laeuft": True, "art": "ho", "start_text": "07:30", "sekunden": 3600}


def melden(heute: str, stempel, konfig=None, demo=None, module_aus=(), huelle: str = "rec", geladen: bool = True) -> dict:
    """Führt erinnerungMelden aus stempeluhr.js in Node (Zeitzone Europe/Berlin) aus, mit den echten Regeln aus darstellung.js (kappRegeln).
    heute: Datum des Geräts; stempel: stempelDaten oder None; geladen: Regeln (GET /konfig, liefert den Schalter immer) und Demo-Stand schon da. Rückgabe: {"aufrufe": [lokale Zeit „JJJJ-MM-TT hh:mm“ oder 0, ...], "fehler": str}."""
    js, darstellung, grundlage = webtext.lesen("stempeluhr.js"), webtext.lesen("darstellung.js"), webtext.lesen("grundlage.js")
    huellen = {"rec": "{erinnerungMelden(z) { aufrufe.push(z); }}", "keine": "undefined", "wirft": "{erinnerungMelden() { throw new Error('kaputt'); }}"}
    prog = "\n".join([
        "const aufrufe = []; const window = {ZeiterfassungHuelle: " + huellen[huelle] + "};",
        f"const ECHT = Date; Date = class extends ECHT {{ constructor(...a) {{ super(...(a.length ? a : [{json.dumps(heute + 'T12:00')}])); }} }};",
        "const iso = (j, m, t) => `${j}-${String(m).padStart(2, '0')}-${String(t).padStart(2, '0')}`;",
        f"let KONFIG = {json.dumps({'gehen_hinweis_regelzeit': True, **(konfig or {})} if geladen else {})}, DEMO = {json.dumps((demo or {}) if geladen else None)}; const AUS = {json.dumps(list(module_aus))}, modulAn = n => !AUS.includes(n);",
        f"let stempelDaten = {json.dumps(stempel)};",
        *(re.search(rf"^const {n} = .*$", darstellung, re.M).group(0) for n in ("KAPPZEIT_AB", "REGELZEIT_VORGABE", "TAGESGRENZE_VORGABE")), re.search(r"^const kappRegeln = .*$", darstellung, re.M).group(0),
        re.search(r"^const minuten = .*$", darstellung, re.M).group(0),
        re.search(r"^const MODUL_GEHEN = .*$", js, re.M).group(0), re.search(r"^const MINUTEN_JE_STUNDE = .*$", webtext.lesen("bausteine/dauer.js"), re.M).group(0), "let ZEIT_VERSATZ = null;", *(webtext.block(grundlage, f"function {n}(") for n in ("wanduhrVersatz", "wanduhr", "wanduhrAbweichung", "wandZeitpunkt")), re.search(r"^const pad = .*$", darstellung, re.M).group(0),
        webtext.block(js, "function stempelFrueher("), webtext.block(js, "function regelzeitEnde("), webtext.block(js, "function erinnerungMelden("),
        "const zwei = n => String(n).padStart(2, '0'), lokal = z => { const d = new ECHT(z); return `${d.getFullYear()}-${zwei(d.getMonth() + 1)}-${zwei(d.getDate())} ${zwei(d.getHours())}:${zwei(d.getMinutes())}`; };",
        "let fehler = '';",
        "try { erinnerungMelden(); } catch (e) { fehler = String(e); }",
        "console.log(JSON.stringify({aufrufe: aufrufe.map(z => z ? lokal(z) : 0), fehler}));"])
    with tempfile.TemporaryDirectory() as ordner:
        datei = os.path.join(ordner, "erinnerung.js")
        with open(datei, "w", encoding="utf-8") as f:
            f.write(prog)
        aus = subprocess.run(["node", datei], capture_output=True, text=True, encoding="utf-8", timeout=60, env={**os.environ, "TZ": "Europe/Berlin"})
    if aus.returncode:
        raise AssertionError(aus.stderr)
    return json.loads(aus.stdout)


def heute_laufend(datum: str, **mehr) -> dict:
    """stempelDaten einer heute (datum) gestarteten Uhr."""
    return {**LAUFEND, "start_datum": datum, **mehr}


class ErinnerungZeitpunkt(unittest.TestCase):
    """Zeitpunkt aus der Regel der Web-App: erste Minute nach dem Ende der Regelarbeitszeit des Starttags; sonst 0 (Alarm löschen)."""

    def test_ab_werk_20_01(self):
        self.assertEqual(melden("2026-12-01", heute_laufend("2026-12-01"))["aufrufe"], ["2026-12-01 20:01"])

    def test_eigene_regelzeit(self):
        aus = melden("2026-12-01", heute_laufend("2026-12-01"), {"regelzeit": [420, 1080]})
        self.assertEqual(aus["aufrufe"], ["2026-12-01 18:01"])

    def test_jahreswechsel_und_schaltjahr(self):
        self.assertEqual(melden("2026-12-31", heute_laufend("2026-12-31"))["aufrufe"], ["2026-12-31 20:01"])
        self.assertEqual(melden("2028-02-29", heute_laufend("2028-02-29"))["aufrufe"], ["2028-02-29 20:01"])

    def test_zeitumstellung_ortszeit(self):
        """Am Tag der Sommerzeit hat der Tag 23 Stunden: gerechnet wird in Ortszeit, nicht Mitternacht plus Minuten."""
        self.assertEqual(melden("2027-03-28", heute_laufend("2027-03-28"))["aufrufe"], ["2027-03-28 20:01"])
        self.assertEqual(melden("2027-10-31", heute_laufend("2027-10-31"))["aufrufe"], ["2027-10-31 20:01"])

    def test_ende_23_59_mitternacht(self):
        aus = melden("2026-12-01", heute_laufend("2026-12-01"), {"regelzeit": [360, 1439]})
        self.assertEqual(aus["aufrufe"], ["2026-12-02 00:00"])

    def test_kommen_nach_dem_ende_keine_erinnerung(self):
        """Kommen nach 20:00 (UX-Prüfung 05.12.2026, Punkt 4): keine Erinnerung, 0 löscht einen alten Alarm (wie die Rückfrage der Web-App)."""
        for start in ("21:00", "20:00"):
            aus = melden("2026-12-01", heute_laufend("2026-12-01", start_text=start, sekunden=0))
            self.assertEqual(aus["aufrufe"], [0], start)
        aus = melden("2026-12-01", heute_laufend("2026-12-01", start_text="18:30", sekunden=0), {"regelzeit": [420, 1080]})
        self.assertEqual(aus["aufrufe"], [0])

    def test_kommen_kurz_vor_dem_ende(self):
        """Kommen um 19:59: Erinnerung trotzdem um 20:01."""
        aus = melden("2026-12-01", heute_laufend("2026-12-01", start_text="19:59", sekunden=0))
        self.assertEqual(aus["aufrufe"], ["2026-12-01 20:01"])

    def test_null_ohne_regel(self):
        datum = "2026-12-01"
        faelle = {"keine Uhr": melden(datum, None), "Uhr steht": melden(datum, {"laeuft": False}),
                  "Schalter aus": melden(datum, heute_laufend(datum), {"gehen_hinweis_regelzeit": False}),
                  "Regelzeit aus": melden(datum, heute_laufend(datum), {"regelzeit_an": False}),
                  "früherer Tag": melden(datum, heute_laufend("2026-11-30")),
                  "vor KAPPZEIT_AB": melden("2026-11-25", heute_laufend("2026-11-25")),
                  "Demo": melden(datum, heute_laufend(datum), demo={"aktiv": True}),
                  "Stempeluhr aus": melden(datum, heute_laufend(datum), module_aus=("stempel",))}
        for name, aus in faelle.items():
            self.assertEqual(aus["aufrufe"], [0], name)

    def test_vor_dem_laden_nichts(self):
        """Vor GET /konfig kennt die Vorgabe der Seite weder Schalter noch eigene Regelzeit: nichts melden, auch keine 0 (sonst feuerte am Abend ein
        Alarm trotz Schalter aus, oder eine gezeigte Benachrichtigung verschwände)."""
        self.assertEqual(melden("2026-12-01", heute_laufend("2026-12-01"), geladen=False)["aufrufe"], [])

    def test_ohne_huelle_kein_fehler(self):
        for huelle in ("keine", "wirft"):
            self.assertEqual(melden("2026-12-01", heute_laufend("2026-12-01"), huelle=huelle)["fehler"], "", huelle)


class ErinnerungSeite(unittest.TestCase):
    """Eine Regel für Rückfrage und Benachrichtigung; gemeldet bei jeder Anzeige der Uhr."""

    def setUp(self):
        """Liest stempeluhr.js."""
        self.js = webtext.lesen("stempeluhr.js")

    def test_nach_regelzeit_nutzt_dieselbe_grenze(self):
        self.assertIn("regelzeitEnde()", webtext.block(self.js, "function nachRegelzeit("))

    def test_anzeige_meldet(self):
        self.assertIn("erinnerungMelden()", webtext.block(self.js, "function stempelAnzeige("))


class ErinnerungManifest(unittest.TestCase):
    """Empfänger nur für die App selbst, nur die Rechte für Benachrichtigungen, Neustart und genaue Alarme (SCHEDULE_EXACT_ALARM, nie USE_EXACT_ALARM)."""

    def setUp(self):
        """Liest AndroidManifest.xml."""
        self.manifest = _lesen(HAUPT, "AndroidManifest.xml")

    def test_empfaenger_nicht_exportiert_nur_neustart(self):
        """Nicht exportiert: Nur das System (Neustart, neue Version) und der eigene Alarm erreichen ihn."""
        empfaenger = [r.split("</receiver>")[0] for r in self.manifest.split("<receiver")[1:] if 'android:name=".Erinnerung"' in r]
        self.assertEqual(len(empfaenger), 1)
        self.assertIn('android:exported="false"', empfaenger[0])
        self.assertEqual(re.findall(r'<action android:name="([^"]+)"', empfaenger[0]),
                         ["android.intent.action.BOOT_COMPLETED", "android.intent.action.MY_PACKAGE_REPLACED",
                          "android.app.action.SCHEDULE_EXACT_ALARM_PERMISSION_STATE_CHANGED"])

    def test_rechte(self):
        """Benachrichtigungen und Start nach dem Neustart (Entscheidung des Entwicklers 29.11.2026); genaue Alarme nur mit SCHEDULE_EXACT_ALARM
        (Entscheidung des Entwicklers 27.12.2026), nie USE_EXACT_ALARM (das wäre ohne Rückfrage und nur für Wecker und Kalender erlaubt)."""
        rechte = re.findall(r'<uses-permission android:name="([^"]+)"', self.manifest)
        self.assertIn("android.permission.POST_NOTIFICATIONS", rechte)
        self.assertIn("android.permission.RECEIVE_BOOT_COMPLETED", rechte)
        self.assertIn("android.permission.SCHEDULE_EXACT_ALARM", rechte)
        self.assertNotIn("USE_EXACT_ALARM", self.manifest)


class ErinnerungHuelle(unittest.TestCase):
    """Erinnerung.java und die Brücke in MainActivity: nur eine Zahl von der Seite, feste Texte, ungenauer Alarm, Frage nach dem Recht höchstens einmal."""

    def setUp(self):
        """Liest Erinnerung.java und MainActivity.java ohne Kommentare."""
        self.java = _ohne_kommentare(_lesen(*JAVA, "Erinnerung.java"))
        self.haupt = _ohne_kommentare(_lesen(*JAVA, "MainActivity.java"))

    def test_bruecke_nimmt_nur_eine_zahl(self):
        self.assertIn("public void erinnerungMelden(long zeitpunkt) {", self.haupt)
        self.assertIn("Erinnerung.planen(getApplicationContext(), zeitpunkt)", self.haupt)

    def test_recht_erst_bei_bedarf_einmal(self):
        rumpf = _rumpf(self.haupt, "public void erinnerungMelden(long zeitpunkt) {")
        self.assertIn("zeitpunkt > 0", rumpf)
        self.assertIn("meldungErlaubnisFragen()", rumpf)
        frage = _rumpf(self.haupt, "private void meldungErlaubnisFragen() {")
        self.assertIn("SDK_INT < 33", frage)
        self.assertIn("Manifest.permission.POST_NOTIFICATIONS", frage)
        # je Prozess, nicht je Activity: Ein Kurzbefehl ohne CLEAR_TOP baut eine zweite Activity, die sonst noch einmal fragte (Emulator 29.11.2026)
        self.assertIn("private static boolean meldungGefragt;", self.haupt)

    def test_alarm_genau_ohne_recht_fuer_exakte_alarme(self):
        """30.11.2026: setAndAllowWhileIdle allein kam bis zu einer Stunde zu spät. Exakt nur, wo es ohne Recht geht (bis Android 11) oder das Recht schon
        besteht (canScheduleExactAlarms, sonst SecurityException); sonst ein Fenster von 10 Minuten (kürzestes ohne Recht). setWindow ruht im Tiefschlaf
        (Doze), darum zusätzlich der ungenaue Alarm, der auch dann kommt; was zuerst kommt, zeigt, der zweite findet GEZEIGT und zeigt nichts."""
        wecken = _rumpf(self.java, "private static void wecken(Context c, long z) {")
        self.assertIn("SDK_INT < 31 || a.canScheduleExactAlarms()", wecken)
        self.assertIn("setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, z, alarm(c, GENAU))", wecken)
        self.assertIn("setWindow(AlarmManager.RTC_WAKEUP, z, FENSTER_MS, alarm(c, GENAU))", wecken)
        self.assertIn("setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, z, alarm(c, RUHE))", wecken)
        self.assertIn("FENSTER_MS = 10 * MINUTE_MS", self.java)
        self.assertNotIn("setAlarmClock", self.java)
        planen = _rumpf(self.java, "static synchronized void planen(Context c, long zeitpunkt) {")
        self.assertIn("cancel(alarm(c, GENAU))", planen)
        self.assertIn("cancel(alarm(c, RUHE))", planen)
        self.assertIn("gezeigt(c) != geplanterZeitpunkt(c)", _rumpf(self.java, "public void onReceive(Context c, Intent i) {"))

    def test_ungenauer_alarm_unveraenderlich(self):
        self.assertNotIn("FLAG_MUTABLE", self.java)
        self.assertIn("PendingIntent.FLAG_IMMUTABLE", self.java)
        self.assertNotIn("HttpURLConnection", self.java)

    def test_zeigt_nur_mit_laufender_uhr_und_recht(self):
        rumpf = _rumpf(self.java, "public void onReceive(Context c, Intent i) {")
        self.assertIn("areNotificationsEnabled()", self.java)
        self.assertIn("Widget.beginn(c)", self.java)
        self.assertIn("zeigen(c)", rumpf)

    def test_empfaenger_nur_mit_geplantem_zeitpunkt(self):
        """Ein Broadcast, der nach dem Löschen (Zeitpunkt 0) noch ankommt, zeigt nichts (sonst stünde „Nach 00:59 Uhr“ darin)."""
        self.assertIn("geplanterZeitpunkt(c) > 0", _rumpf(self.java, "public void onReceive(Context c, Intent i) {"))

    def test_neustart_plant_neu(self):
        """Nach Neustart oder neuer Version: den gemerkten Zeitpunkt neu planen, aber nur heute oder später und nur, wenn er noch nicht gezeigt wurde."""
        rumpf = _rumpf(self.java, "public void onReceive(Context c, Intent i) {")
        self.assertIn("Intent.ACTION_BOOT_COMPLETED", rumpf)
        self.assertIn("Intent.ACTION_MY_PACKAGE_REPLACED", rumpf)
        self.assertIn("neuPlanen(c)", rumpf)
        neu = _rumpf(self.java, "static void neuPlanen(Context c) {")
        self.assertIn("gezeigt(c) != z", neu)
        self.assertIn("heuteOderSpaeter(z)", neu)
        self.assertIn("wecken(c, z)", neu)

    def test_gezeigt_gemerkt(self):
        """Gezeigt wird je Zeitpunkt einmal: Neustart, neuer Prozess und erteiltes Recht holen nur Ungezeigtes nach."""
        self.assertIn("putLong(GEZEIGT, z)", _rumpf(self.java, "private static synchronized void zeigen(Context c) {"))
        # Gehen (0) vergisst es: Eine neue Uhr am selben Tag hat denselben Zeitpunkt und soll wieder erinnern (Emulator 29.11.2026)
        self.assertIn("remove(GEZEIGT)", _rumpf(self.java, "static synchronized void planen(Context c, long zeitpunkt) {"))

    def test_recht_erteilt_holt_nach(self):
        rumpf = _rumpf(self.haupt, "public void onRequestPermissionsResult(int anfrage, String[] rechte, int[] ergebnis) {")
        self.assertIn("anfrage == MELDUNGEN", rumpf)
        self.assertIn("Erinnerung.nachholen(getApplicationContext())", rumpf)
        nach = _rumpf(self.java, "static void nachholen(Context c) {")
        self.assertIn("gezeigt(c) != z", nach)

    def test_dienst_sagt_uhr_steht(self):
        """Läuft der Dienst im Prozess (App offen oder im Hintergrund, Sync aktiv), zählt sein Stand: Hat ein anderes Gerät „Gehen“ gebucht, kommt nichts."""
        self.assertIn("uhrLaeuftLautDienst()", _rumpf(self.java, "public void onReceive(Context c, Intent i) {"))
        self.assertIn('callAttr("uhr_laeuft")', self.java)

    def test_null_loescht_alarm_und_meldung(self):
        self.assertIn(".cancel(alarm(c, GENAU))", self.java)
        self.assertIn(".cancel(MELDUNG_ID)", self.java)


class DienstUhrLaeuft(unittest.TestCase):
    """handy_start.uhr_laeuft: Stand der Stempeluhr aus der Datenbank des Dienstes (nach dem Sync auch die Buchung eines anderen Geräts)."""

    def setUp(self):
        """Lädt handy_start als eigenes Modul."""
        pfad = os.path.join(HAUPT, "python", "handy_start.py")
        spec = importlib.util.spec_from_file_location("handy_start_erinnerung", pfad)
        self.hs = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.hs)

    def test_ohne_dienst_unbekannt(self):
        self.assertIsNone(self.hs.uhr_laeuft())

    def test_mit_dienst(self):
        from datetime import datetime
        from daten.db import Db
        with tempfile.TemporaryDirectory() as ordner:
            db = Db(os.path.join(ordner, "z.db"))
            self.hs._zustand["db"] = db
            self.assertFalse(self.hs.uhr_laeuft())
            db.stempel_setzen("ho", datetime(2026, 12, 1, 7, 30))
            self.assertTrue(self.hs.uhr_laeuft())
            db.stempel_loeschen()
            self.assertFalse(self.hs.uhr_laeuft())


class ErinnerungNachSync(unittest.TestCase):
    """Neuer Datenstand (Sync, auch „Gehen“ auf einem anderen Gerät): die Uhr neu holen, damit die Seite der Hülle 0 meldet, auch wenn ein Blatt offen ist."""

    def _lauf(self, stand_alt, stand_neu, zeichnen_klappt):
        """Führt seiteAktuellHalten (grundlage.js) in Node mit Attrappen aus. Rückgabe: wie oft die Uhr neu geholt wurde."""
        prog = "\n".join([
            "let geholt = 0; const document = {hidden: false}; const modulAn = () => true, syncSymbol = () => {}, syncKarteAuffrischen = () => {};",
            f"let STAND = {json.dumps(stand_alt)}; const api = async () => ({{stand: {json.dumps(stand_neu)}}});",
            f"const neuZeichnen = () => {json.dumps(zeichnen_klappt)}; const stempelAuffrischen = async () => {{ geholt++; }};",
            *(z for z in webtext.lesen("grundlage.js").splitlines() if z.startswith(("const uebernommenZeigen", "let EIGENE_AENDERUNG_BIS"))),   # holt die Uhr (seit Sync-Format 13 für jeden Sync-Weg)
            webtext.block(webtext.lesen("grundlage.js"), "async function seiteAktuellHalten("),
            "seiteAktuellHalten().then(() => console.log(geholt));"])
        aus = subprocess.run(["node", "-e", prog], capture_output=True, text=True, encoding="utf-8", timeout=60)
        if aus.returncode:
            raise AssertionError(aus.stderr)
        return int(aus.stdout)

    def test_neuer_stand_holt_uhr(self):
        self.assertEqual(self._lauf("a", "b", True), 1)
        self.assertEqual(self._lauf("a", "b", False), 1)          # Blatt „Gehen vergessen?“ offen: Seite bleibt, Uhr trotzdem neu

    def test_gleicher_stand_nicht(self):
        self.assertEqual(self._lauf("a", "a", True), 0)
        self.assertEqual(self._lauf(None, "a", True), 0)          # erster Abruf nach dem Start

    def test_auffrischen_behaelt_alten_stand_ohne_verbindung(self):
        rumpf = webtext.block(webtext.lesen("stempeluhr.js"), "async function stempelAuffrischen(")
        self.assertIn("catch", rumpf)
        self.assertIn("stempelAnzeige()", rumpf)


class ErinnerungTexte(unittest.TestCase):
    """Wortlaut wie die Rückfrage der Web-App (Titel, „Die Stempeluhr läuft seit …“, Satz zur Kappzeit)."""

    def setUp(self):
        """Liest die Texte aus strings.xml und stempeluhr.js."""
        self.texte = _lesen(HAUPT, "res", "values", "strings.xml")
        self.js = webtext.lesen("stempeluhr.js")

    def _text(self, name):
        """Text des Eintrags name aus strings.xml."""
        return re.search(f'<string name="{name}">([^<]*)</string>', self.texte).group(1)

    def test_titel_wie_web(self):
        self.assertIn(f"<h3>{self._text('erinnerung_titel')}</h3>", self.js)

    def test_text_wie_web(self):
        text = self._text("erinnerung_text")
        self.assertTrue(text.startswith("Die Stempeluhr läuft seit %1$s Uhr (%2$s)."), text)
        self.assertIn("Die Stempeluhr läuft seit ${", self.js)
        satz = "(Ende der Regelarbeitszeit) zählt jede weitere Minute als Kappzeit."
        self.assertIn(f"Nach %3$s Uhr {satz}", text)
        self.assertIn(satz, self.js)

    def test_kanal_benannt(self):
        self.assertIn('<string name="erinnerung_kanal">', self.texte)


class ErinnerungDoku(unittest.TestCase):
    """Hilfe und Datenschutz nennen die Benachrichtigung nur in der Android-Fassung."""

    def test_nur_android(self):
        satz = "Benachrichtigung „Gehen vergessen?“"
        self.assertIn(satz, hilfe(plattform="android")["html"])
        self.assertNotIn(satz, hilfe(plattform="desktop")["html"])
        self.assertNotIn(satz, hilfe(plattform="server")["html"])


if __name__ == "__main__":
    unittest.main()
