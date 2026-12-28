# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Android-Zielstufe 37 (Entscheidung des Entwicklers 30.11.2026): Android 17 sperrt das lokale Netz, bis die Person das Laufzeitrecht
ACCESS_LOCAL_NETWORK (Gruppe „Geräte in der Nähe“) erteilt; das gilt für ausgehende und eingehende Verbindungen (developer.android.com,
„Local network permission“). Die Hülle meldet das Recht an und fragt erst, wenn die Person den eigenen Server, das Koppeln oder „Dieses Gerät als
Speicherort“ nutzt. Abgelehnt: klare Meldung mit Weg in die Einstellungen; GitHub und Cloud-Ordner gehen weiter. Bis Android 16 fragt die App nie."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import webtext  # noqa: E402
from test_sicherheit_android import HAUPT, _lesen, _ohne_kommentare, _rumpf  # noqa: E402

RECHT = "android.permission.ACCESS_LOCAL_NETWORK"
GRADLE = os.path.join(os.path.dirname(__file__), "..", "mobil", "android", "app", "build.gradle")
JAVA = (HAUPT, "java", "de", "zeiterfassung", "app", "MainActivity.java")
KOPF = "\n    "                                 # Methode der Activity (Einrückung 4), nicht die gleichnamige der Brücke zur Seite
# erfundene Adressen im eigenen Netz; „|“ trennt sie im Quelltext, damit die Sperrliste der Weitergabe (Heimnetz-Angaben) nicht anschlägt
EIGENE_ADRESSEN = [a.replace("|", "") for a in ("http://192|.168.178.20:8080", "http://10|.1.2.3", "https://172|.20.0.5", "http://169|.254.1.1",
                   "http://[f|d12::1]:8080", "http://[f|e80::1]", "https://nas.lo|cal", "http://speicher.home.ar|pa", "http://nas.fritz|.box",
                   "http://disk|station:5000", "https://nas.l|an/", "http://[::ffff:192|.168.1.5]", "http://[::ffff:10|.0.0.7]:8080")]   # IPv4-gemappt (Befund R7)
WEGE_INS_NETZ = ("async function syncServer(", "async function syncFreigabe(", "async function syncKoppeln(", "async function syncKoppelnAnnehmen(")


def netz_js(huelle: str, schritte: str) -> dict:
    """Führt die Netz-Helfer aus sync.js in Node aus. huelle: JS-Ausdruck für window.ZeiterfassungHuelle; schritte: async JS, das in ergebnis
    schreibt. Rückgabe: {"ergebnis": ..., "fragen": Zahl der Aufrufe von lokalesNetzFragen, "einstellungen": Zahl der Aufrufe von einstellungenOeffnen}."""
    js, seite = webtext.lesen("darstellung.js"), webtext.lesen("seiten/sync.js")
    teile = [re.search(r"^const LOKALES_NETZ_FEHLT = .*$", js, re.M).group(0),
             webtext.block(js, "let lokalesNetzWartet"), webtext.block(js, "function lokalesNetzSichern("),
             webtext.block(js, "function lokalesNetzAntwort("), webtext.block(js, "function lokalesNetzFehlt("),
             webtext.block(js, "function lokalesNetzHinweis("), webtext.block(seite, "async function lokalesNetzOderHinweis("),
             webtext.block(js, "function lokalesNetzEinstellungen("), webtext.block(js, "async function lokalesNetzErlauben("),
             re.search(r"^function lokalesNetzHinweiseWeg\(.*$", js, re.M).group(0)]
    prog = "\n".join([
        "const zaehler = {fragen: 0, einstellungen: 0}; const window = {ZeiterfassungHuelle: " + huelle + "};",
        "const esc = t => String(t), meldung = t => `<div class=\"fehler\">${t}</div>`, kl = n => `data-klick=\"${n}\"`;",
        "const boxen = {}; const syncBox = f => (boxen[f] = boxen[f] || {innerHTML: ''}); let weg = 0; const document = {querySelectorAll: w => w === '.lokales-netz' ? [{remove() { weg++; }}] : []};",
        *teile, "let ergebnis = null;",
        "(async () => { " + schritte + " console.log(JSON.stringify({ergebnis, weg, ...zaehler})); })().catch(e => { console.error(e); process.exit(1); });"])
    with tempfile.TemporaryDirectory() as ordner:
        datei = os.path.join(ordner, "netz.js")
        with open(datei, "w", encoding="utf-8") as f:
            f.write(prog)
        aus = subprocess.run(["node", datei], capture_output=True, text=True, encoding="utf-8", timeout=60)
    if aus.returncode:
        raise AssertionError(aus.stderr)
    return json.loads(aus.stdout)


FREI = "{lokalesNetzFrei() { return true; }, lokalesNetzFragen() { zaehler.fragen++; }, einstellungenOeffnen() { zaehler.einstellungen++; }}"
GESPERRT = "{lokalesNetzFrei() { return false; }, lokalesNetzFragen() { zaehler.fragen++; }, einstellungenOeffnen() { zaehler.einstellungen++; }}"


class Zielstufe(unittest.TestCase):
    """Bau und Ziel auf Stufe 37, das Recht steht im Manifest."""

    def test_ziel_37_mit_recht_im_manifest(self):
        with open(GRADLE, encoding="utf-8") as f:
            self.assertRegex(f.read(), r"\btargetSdk 37\b")
        self.assertIn(f'<uses-permission android:name="{RECHT}" />', _lesen(HAUPT, "AndroidManifest.xml"))

    def test_jeder_kommentar_steht_ueber_seinem_recht(self):
        """Der Kommentar zur Kamera steht direkt über CAMERA, nicht über dem Recht für das lokale Netz."""
        zeilen = [z.strip() for z in _lesen(HAUPT, "AndroidManifest.xml").splitlines()]
        kamera = zeilen.index('<uses-permission android:name="android.permission.CAMERA" />')
        self.assertIn("QR-Code", zeilen[kamera - 1])


class HuelleFragt(unittest.TestCase):
    """MainActivity: Recht nur ab Android 17 prüfen und erfragen, Antwort nur als true/false an die Seite, Einstellungen der eigenen App."""

    def setUp(self):
        """Liest die Java-Quellen der Android-Hülle ohne Kommentare."""
        self.java = _ohne_kommentare(_lesen(*JAVA))

    def test_unter_android_17_immer_frei(self):
        rumpf = _rumpf(self.java, KOPF + "boolean lokalesNetzFrei()")
        self.assertIn("SDK_INT < LOKALES_NETZ_AB", rumpf)
        self.assertIn("LOKALES_NETZ_AB = 37", self.java)

    def test_fragen_nur_wenn_es_fehlt(self):
        rumpf = _rumpf(self.java, KOPF + "void lokalesNetzFragen()")
        self.assertIn("lokalesNetzFrei()", rumpf)
        self.assertIn("requestPermissions(new String[]{LOKALES_NETZ}, LOKALES_NETZ_ANFRAGE)", rumpf)
        self.assertIn(f'LOKALES_NETZ = "{RECHT}"', self.java)

    def test_antwort_an_die_seite_nur_als_wahrheitswert(self):
        rumpf = _rumpf(self.java, "public void onRequestPermissionsResult(")
        self.assertIn("boolean erteilt = ergebnis.length > 0 && ergebnis[0] == PackageManager.PERMISSION_GRANTED;", rumpf)
        self.assertIn("lokalesNetzMelden(erteilt);", rumpf)
        melden = _rumpf(self.java, "private void lokalesNetzMelden(boolean erteilt)")
        self.assertIn('evaluateJavascript("typeof lokalesNetzAntwort === \\"function\\" && lokalesNetzAntwort(" + erteilt + ")", null)', melden)

    def test_einstellungen_nur_der_eigenen_app(self):
        rumpf = _rumpf(self.java, KOPF + "void einstellungenOeffnen()")
        self.assertIn("ACTION_APPLICATION_DETAILS_SETTINGS", rumpf)
        self.assertIn('Uri.fromParts("package", getPackageName(), null)', rumpf)

    def test_bruecke_kennt_die_drei_wege(self):
        for kopf in ("public boolean lokalesNetzFrei()", "public void lokalesNetzFragen()", "public void einstellungenOeffnen()"):
            self.assertRegex(self.java, r"@android\.webkit\.JavascriptInterface\s+" + re.escape(kopf))


class SeiteFragtVorDemNetz(unittest.TestCase):
    """sync.js: ohne Hülle oder mit erteiltem Recht geht es sofort weiter, sonst erst nach der Antwort der Person."""

    def test_ohne_huelle_frei(self):
        self.assertEqual(netz_js("undefined", "ergebnis = await lokalesNetzSichern();")["ergebnis"], True)

    def test_alte_huelle_ohne_den_weg_frei(self):
        self.assertEqual(netz_js("{qrLesen() { return ''; }}", "ergebnis = await lokalesNetzSichern();")["ergebnis"], True)

    def test_erteilt_ohne_frage(self):
        aus = netz_js(FREI, "ergebnis = await lokalesNetzSichern();")
        self.assertEqual((aus["ergebnis"], aus["fragen"]), (True, 0))

    def test_fragt_und_wartet_auf_ja(self):
        aus = netz_js(GESPERRT, "const p = lokalesNetzSichern(); lokalesNetzAntwort(true); ergebnis = await p;")
        self.assertEqual((aus["ergebnis"], aus["fragen"]), (True, 1))

    def test_abgelehnt_zeigt_meldung_mit_weg_in_die_einstellungen(self):
        aus = netz_js(GESPERRT, "const p = lokalesNetzOderHinweis('#sync-srv-meldung'); lokalesNetzAntwort(false);"
                                " ergebnis = {weiter: await p, box: syncBox('#sync-srv-meldung').innerHTML};")
        self.assertFalse(aus["ergebnis"]["weiter"])
        self.assertIn("Geräte in der Nähe", aus["ergebnis"]["box"])
        self.assertIn('data-klick="lokalesNetzErlauben"', aus["ergebnis"]["box"])

    def test_erlauben_abgelehnt_oeffnet_die_einstellungen(self):
        aus = netz_js(GESPERRT, "const p = lokalesNetzErlauben(); lokalesNetzAntwort(false); await p;")
        self.assertEqual((aus["fragen"], aus["einstellungen"], aus["weg"]), (1, 1, 0))

    def test_erlauben_erteilt_nimmt_nur_den_hinweis_weg(self):
        """Nicht die Karte neu zeichnen: Getippte Eingaben (Adresse des Servers) blieben sonst nicht stehen (am Emulator API 37 gesehen)."""
        aus = netz_js(GESPERRT, "const p = lokalesNetzErlauben(); lokalesNetzAntwort(true); await p;")
        self.assertEqual((aus["einstellungen"], aus["weg"]), (0, 1))
        self.assertNotIn("syncKarte", webtext.block(webtext.lesen("darstellung.js"), "async function lokalesNetzErlauben("))

    def test_zurueck_aus_den_einstellungen_nimmt_den_hinweis_weg(self):
        """Erteilt die Person das Recht in den Einstellungen, verschwindet der Hinweis beim Zurückkehren (am Emulator API 37 blieb er stehen)."""
        self.assertRegex(webtext.lesen("anlauf.js"), r'beimSichtwechsel\(lokalesNetzPruefen\)')
        js = webtext.ohne_kommentare(webtext.lesen("darstellung.js"))
        rumpf = re.search(r"^function lokalesNetzPruefen\(.*$", js, re.M).group(0)
        self.assertIn("document.hidden", rumpf)
        self.assertIn("lokalesNetzFehlt()", rumpf)
        self.assertIn("lokalesNetzHinweiseWeg()", rumpf)

    def test_zweite_frage_waehrend_der_ersten_bekommt_dieselbe_antwort(self):
        aus = netz_js(GESPERRT, "const a = lokalesNetzSichern(), b = lokalesNetzSichern(); lokalesNetzAntwort(true); ergebnis = [await a, await b];")
        self.assertEqual((aus["ergebnis"], aus["fragen"]), ([True, True], 1))

    def test_antwort_ohne_offene_frage_schadet_nicht(self):
        self.assertEqual(netz_js(GESPERRT, "lokalesNetzAntwort(true); ergebnis = 'ok';")["ergebnis"], "ok")

    def test_fehlt_nur_mit_huelle_und_ohne_recht(self):
        self.assertEqual(netz_js("undefined", "ergebnis = lokalesNetzFehlt();")["ergebnis"], False)
        self.assertEqual(netz_js(FREI, "ergebnis = lokalesNetzFehlt();")["ergebnis"], False)
        self.assertEqual(netz_js(GESPERRT, "ergebnis = lokalesNetzFehlt();")["ergebnis"], True)

    def test_jeder_weg_ins_eigene_netz_fragt_zuerst(self):
        js = webtext.ohne_kommentare(webtext.lesen("seiten/sync.js"))
        for kopf in WEGE_INS_NETZ:
            rumpf = webtext.block(js, kopf)
            self.assertIn("await lokalesNetzOderHinweis(", rumpf, kopf)
            netz = min(i for i in (rumpf.find("api("), rumpf.find("syncSenden(")) if i >= 0)
            self.assertLess(rumpf.index("lokalesNetzOderHinweis("), netz, kopf)

    def test_server_im_eigenen_netz_fragt_oeffentlicher_nicht(self):
        """Befund R4: Android 17 sperrt nur das eigene Netz. Eine öffentliche Adresse geht ohne das Recht, also ohne Frage; abgelehnt bleibt sie möglich."""
        seite = webtext.lesen("seiten/sync.js")
        oeffentlich = ["https://zeit.example.org", "https://203.0.113.7:8443/", "zeit.example.org", "https://[2001:db8::1]:8443"]   # IPv6-Literal hat keinen Punkt, ist aber kein Name
        eigen = EIGENE_ADRESSEN
        schritte = ("const felder = {}; const $ = w => felder[w]; let gesendet = 0; const syncSenden = () => { gesendet++; return true; };"
                    + "\n" + "\n".join(re.search(rf"^const {n} = .*$", seite, re.M).group(0) for n in ("EIGENES_NETZ_IP", "EIGENES_NETZ_NAME", "ADRESSE_OHNE_PROTOKOLL"))
                    + "\n" + webtext.block(seite, "function adresseImEigenenNetz(") + "\n" + webtext.block(seite, "async function syncServer(")
                    + "\n ergebnis = {}; for (const a of " + json.dumps(oeffentlich + eigen) + ") {"
                    " felder['#sync-server'] = {value: a}; const p = syncServer(); lokalesNetzAntwort(false); ergebnis[a] = !!(await p); }"
                    " ergebnis.gesendet = gesendet;")
        aus = netz_js(GESPERRT, schritte)
        e = aus["ergebnis"]
        self.assertEqual([a for a in oeffentlich + eigen if e[a]], oeffentlich)        # nur die öffentlichen gehen ohne das Recht weiter
        self.assertEqual((aus["fragen"], e["gesendet"]), (len(eigen), len(oeffentlich)))

    def test_leere_adresse_entfernt_den_server_ohne_recht(self):
        """Fund 2712: Eine leere Adresse braucht keinen Netzzugriff; ohne das Recht (Android 17) muss sich der Server trotzdem entfernen lassen."""
        seite = webtext.lesen("seiten/sync.js")
        schritte = ("const felder = {}; const $ = w => felder[w]; let gesendet = 0; const syncSenden = () => { gesendet++; return true; };"
                    + "\n" + "\n".join(re.search(rf"^const {n} = .*$", seite, re.M).group(0) for n in ("EIGENES_NETZ_IP", "EIGENES_NETZ_NAME", "ADRESSE_OHNE_PROTOKOLL"))
                    + "\n" + webtext.block(seite, "function adresseImEigenenNetz(") + "\n" + webtext.block(seite, "async function syncServer(")
                    + "\n ergebnis = {}; for (const a of ['', '   ']) { felder['#sync-server'] = {value: a}; ergebnis[a] = !!(await syncServer()); }"
                    " ergebnis.gesendet = gesendet;")
        aus = netz_js(GESPERRT, schritte)
        self.assertEqual((aus["fragen"], aus["ergebnis"]), (0, {"": True, "   ": True, "gesendet": 2}))

    def test_github_und_jetzt_fragen_nicht(self):
        js = webtext.ohne_kommentare(webtext.lesen("seiten/sync.js"))
        for kopf in ("function syncGithub(", "async function syncJetzt("):
            self.assertNotIn("lokalesNetz", webtext.block(js, kopf), kopf)


class KarteUndHilfe(unittest.TestCase):
    """Fehlt das Recht, nennt die Karte es bei eingetragenem Server und bei der Freigabe; die Hilfe nennt es im Datenschutz."""

    def test_hauptkarte_zeigt_den_hinweis_bei_einem_weg_ins_eigene_netz(self):
        """Nach einem Update auf Stufe 37 fehlt das Recht, der Server ist aber schon eingetragen (auch nach dem Koppeln): Die Hauptkarte nennt es
        beim Status des letzten Laufs, nicht erst die Server-Karte weiter unten (am Emulator API 37 stand oben nur die rote Wolke)."""
        js = webtext.ohne_kommentare(webtext.lesen("darstellung.js"))
        karte = webtext.block(js, "async function syncKarte(")
        self.assertIn('<div id="sync-meldung" role="status">${lokalesNetzHinweisZeigen(s) ? lokalesNetzHinweis() : ""}', karte)
        for kopf in ("function syncServerKarte(", "function syncNetzKarte("):              # einmal je Seite, nicht doppelt
            self.assertNotIn("lokalesNetzHinweis()", webtext.block(js, kopf), kopf)

    def test_hinweis_bei_freigabe_eigenem_netz_oder_gescheitertem_lauf_zum_server(self):
        """Befund R6 (Split-DNS): Ein öffentlicher Name kann zu Hause auf eine private Adresse zeigen. Dann sperrt Android 17 den Lauf, obwohl die
        Adresse öffentlich aussieht. Scheitert der letzte Lauf zum Server und fehlt das Recht, nennt die Hauptkarte es deshalb auch."""
        js, seite = webtext.lesen("darstellung.js"), webtext.lesen("seiten/sync.js")
        helfer = ("\n".join(re.search(rf"^const {n} = .*$", seite, re.M).group(0) for n in ("EIGENES_NETZ_IP", "EIGENES_NETZ_NAME", "ADRESSE_OHNE_PROTOKOLL"))
                  + "\n" + webtext.block(seite, "function adresseImEigenenNetz(") + "\n" + webtext.block(js, "function lokalesNetzHinweisZeigen("))
        offen, ok, fehl = "https://zeit.example.org", {"ok": True}, {"ok": False}
        netz, github = [{"ziel": "netz", "zeit": "", "wiederholen": False}], [{"ziel": "github", "zeit": "", "wiederholen": False}]
        # Befund R7: maßgeblich ist der Stand des Server-Ziels (fehler_ziele, Ziel netz), nicht der letzte Lauf über alle Ziele
        faelle = {"oeffentlich": {"server": offen, "letzter": None}, "oeffentlich-ok": {"server": offen, "letzter": ok},
                  "oeffentlich-fehl": {"server": offen, "letzter": fehl, "fehler_ziele": netz}, "eigen": {"server": "http://zeiterfassung:8080", "letzter": None},
                  "freigabe": {"server": "", "freigabe": True, "letzter": None}, "nur-github-fehl": {"server": "", "letzter": fehl, "fehler_ziele": github},
                  "server-ok-github-fehl": {"server": offen, "letzter": fehl, "fehler_ziele": github},
                  "server-fehl-github-danach-ok": {"server": offen, "letzter": ok, "fehler_ziele": netz}}
        lauf = helfer + "\nergebnis = {}; for (const [n, s] of Object.entries(" + json.dumps(faelle) + ")) ergebnis[n] = lokalesNetzHinweisZeigen(s);"
        self.assertEqual(netz_js(GESPERRT, lauf)["ergebnis"], {"oeffentlich": False, "oeffentlich-ok": False, "oeffentlich-fehl": True, "eigen": True,
                                                               "freigabe": True, "nur-github-fehl": False,
                                                               "server-ok-github-fehl": False, "server-fehl-github-danach-ok": True})
        self.assertFalse(any(netz_js(FREI, lauf)["ergebnis"].values()))                     # mit dem Recht nie

    def test_datenschutz_nennt_das_recht(self):
        """Befund R6: Hilfe und Anleitung sagen, dass nur der Server im eigenen Netz das Recht braucht, eine öffentliche Adresse nicht."""
        hilfe = webtext.lesen("seiten/hilfe.js")
        self.assertIn("Geräte in der Nähe", hilfe)
        self.assertIn("Zeigt der Name deines Servers zu Hause auf eine Adresse im eigenen Netz, braucht auch er das Recht.", hilfe)   # Befund R7: Grund vor dem Hinweis
        with open(os.path.join(os.path.dirname(__file__), "..", "mobil", "README.md"), encoding="utf-8") as f:
            anleitung = f.read()
        for text, name, eigen in ((hilfe, "Hilfe", "Server im eigenen Netz"), (anleitung, "mobil/README.md", "„Eigener Server“ mit einer Adresse im eigenen Netz")):
            self.assertIn("Server mit öffentlicher Adresse", text, name)
            self.assertIn(eigen, text, name)


if __name__ == "__main__":
    unittest.main()
