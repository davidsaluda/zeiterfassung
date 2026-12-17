# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging 16.12.2026, Einrichtung des Synchronisierens und Passwortfelder (Abnahme, Fassung sync):
- Geführte Einrichtung: Das Sync-Passwort aus Schritt 3 geht in den ersten Lauf (Schritt 4) ein, danach wird es vergessen.
- Die Meldung nach „Jetzt synchronisieren“ richtet sich nach dem Ergebnis (Fehler mit Grund, ein anderes Gerät wartet, Erfolg), nie fest „Synchronisiert.“.
- Leeres Ordnerfeld: „Ordner entfernt“ statt „Ordner gespeichert.“.
- Eigener Server ohne Sync-Passwort: Hinweis gleich beim Speichern der Adresse.
- Konflikt eines Tages und seiner Eintragsliste (meta eintraege_<datum>) wird zusammen entschieden.
- Passwortfelder stehen je in einem Formular (ohne new-password, siehe test_webapp); der Anmeldedienst hat ein zugeordnetes Benutzerfeld.
Wegwerf-Ordner, erfundene Tage, Test-Passwort, Adresse aus dem Dokumentationsbereich."""
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.dirname(HIER)
sys.path.insert(0, HIER)
sys.path.insert(0, os.path.join(WURZEL, "app"))
sys.path.insert(0, os.path.join(WURZEL, "anmeldedienst"))
from webtext import block, lesen  # noqa: E402
from test_ui_abwesenheit import _helfer  # noqa: E402
from tests.testhilfen import node_json  # noqa: E402
from daten import sicherung, stempel, sync  # noqa: E402
from daten.db import Db  # noqa: E402
from routen import ziele  # noqa: E402
import anmeldedienst  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
PW = "Testpasswort-2033"
TAG = "2033-05-02"
ADRESSE = "http://192.0.2.10:8099"
DARSTELLUNG = lesen("darstellung.js")
PW_DATEIEN = ("seiten/sync.js", "darstellung.js", "seiten/sicherung.js")
FORM_ENDE = re.compile(r"`(?:, false)?\)")                                # Ende des Inhalts von pwForm(`…`) bzw. pwForm(`…`, false)


def zeile(text: str, kopf: str) -> str:
    """Die eine Zeile, die mit kopf beginnt (einzeilige Konstanten; block reichte bis zum Ende der nächsten Funktion). ValueError, wenn sie fehlt."""
    for z in text.splitlines():
        if z.startswith(kopf):
            return z
    raise ValueError(f"Zeile fehlt: {kopf!r}")


def node(aufruf: str, api: dict = None, vorher: str = "") -> object:
    """sync.js mit den echten Helfern der Grundlage (auch pwForm), syncErgebnisText aus darstellung.js und einer kleinen Attrappe (DOM nach Selektor,
    syncKarte merkt Stand und Hinweis). api beantwortet „METHODE /pfad“. Rückgabe: Ergebnis von aufruf als JSON."""
    prog = "\n".join([
        "const window = globalThis; let PLATTFORM = 'desktop', EIGEN = '', DEMO = null, PERSON = null, NETZ = false;",
        "let KONFIG = {}; const SYNC_PASSWORT_MIN = 12, SYNC_PASSWORT_ALT_MIN = 8; const seitenCacheLeeren = () => {};",
        "const feld = (wert = '') => ({value: wert, innerHTML: '', scrollIntoView() {}});",
        "const DOM = {}; const $ = s => DOM[s] ?? null; const KARTE = []; async function syncKarte(s, h) { KARTE.push([s, h ?? '']); }",
        "function formFehler(box, t) { box.innerHTML = 'FEHLER:' + t; } async function netzBelege() { return []; } const toast = () => {};",
        f"const ANTWORT = {json.dumps(api or {})}; const GESENDET = [];",
        "async function api(m, p, b) { GESENDET.push([m, p, b]); const a = ANTWORT[m + ' ' + p]; if (a === undefined) throw new Error('keine Antwort: ' + m + ' ' + p); return a; }",
        _helfer(),
        *(zeile(DARSTELLUNG, k) for k in ("const anzahlText =", "const SYNC_WARTET =", "const SYNC_NICHT =", "const syncLaufText =")),
        block(DARSTELLUNG, "function syncErgebnisText("),
        lesen("seiten/sync.js"), vorher,
        f"(async () => console.log(JSON.stringify(await (async () => {{ {aufruf} }})())))();"])
    return node_json(prog)


LAUF_OK = {"ok": True, "fehler": "", "geraete": 1, "uebernommen": 3, "gesperrt": 0}
LAUF_GESPERRT = {**LAUF_OK, "geraete": 0, "uebernommen": 0, "gesperrt": 1}
LAUF_FEHLER = {**LAUF_OK, "ok": False, "fehler": sicherung.ABLAGE_OHNE_PASSWORT}


@MIT_NODE
class PasswortImErstenLauf(unittest.TestCase):
    """Geführte Einrichtung auf dem zweiten Gerät: Schritt 4 hat kein Passwortfeld, der erste Lauf braucht das Passwort aus Schritt 3."""

    API = {"POST /abgleich/passwort": {}, "POST /abgleich/jetzt": {"letzter": LAUF_OK}}
    SCHRITT_3 = (f"SYNC_WEG = 'ordner'; SYNC_SCHRITT = SYNC_PASSWORT_SCHRITT; DOM['#sync-pw1'] = feld({json.dumps(PW)}); DOM['#sync-pw2'] = feld({json.dumps(PW)});"
                 " DOM['#sync-meldung'] = feld(); await syncWeiter(); delete DOM['#sync-pw1']; delete DOM['#sync-pw2'];")

    def test_erster_lauf_schickt_das_passwort_aus_schritt_3(self):
        gesendet = node(self.SCHRITT_3 + " await syncJetzt(); return [SYNC_SCHRITT === SYNC_ERSTER_LAUF, GESENDET.at(-1)];", self.API)
        self.assertTrue(gesendet[0])
        self.assertEqual(gesendet[1], ["POST", "/abgleich/jetzt", {"passwort": PW}])

    def test_nach_fertig_ist_das_passwort_vergessen(self):
        gesendet = node(self.SCHRITT_3 + " syncFertig(); await syncJetzt(); return GESENDET.at(-1);", self.API)
        self.assertEqual(gesendet, ["POST", "/abgleich/jetzt", {"passwort": ""}])

    def test_nach_abbrechen_ist_das_passwort_vergessen(self):
        gesendet = node(self.SCHRITT_3 + " syncAbbrechen(); await syncJetzt(); return GESENDET.at(-1);", self.API)
        self.assertEqual(gesendet, ["POST", "/abgleich/jetzt", {"passwort": ""}])

    def test_leeres_feld_nimmt_das_passwort_aus_schritt_3(self):
        gesendet = node(self.SCHRITT_3 + " DOM['#sync-pw'] = feld(''); await syncJetzt(); return GESENDET.at(-1);", self.API)
        self.assertEqual(gesendet[2], {"passwort": PW})

    def test_feld_der_karte_geht_vor(self):
        gesendet = node(self.SCHRITT_3 + " DOM['#sync-pw'] = feld('anderes-Passwort-1'); await syncJetzt(); return GESENDET.at(-1);", self.API)
        self.assertEqual(gesendet[2], {"passwort": "anderes-Passwort-1"})


@MIT_NODE
class MeldungNachDemLauf(unittest.TestCase):
    """„Jetzt synchronisieren“: Die Meldung unter dem Knopf folgt dem Ergebnis (letzter), nie fest „Synchronisiert.“."""

    def hinweis(self, letzter: dict) -> str:
        """Hinweis, mit dem syncJetzt die Karte zeichnet."""
        return node("DOM['#sync-meldung'] = feld(); await syncJetzt(); return KARTE.at(-1)[1];", {"POST /abgleich/jetzt": {"letzter": letzter}})

    def test_fehlschlag_nennt_den_grund(self):
        text = self.hinweis(LAUF_FEHLER)
        self.assertNotIn("Synchronisiert.", text)
        self.assertIn(sicherung.ABLAGE_OHNE_PASSWORT, text)

    def test_gesperrte_datei_sagt_ein_anderes_geraet_wartet(self):
        text = self.hinweis(LAUF_GESPERRT)
        self.assertNotIn("Synchronisiert.", text)
        self.assertIn("Ein anderes Gerät wartet", text)

    def test_erfolg_bleibt_synchronisiert(self):
        self.assertIn("Synchronisiert.", self.hinweis(LAUF_OK))

    def test_schritt_4_mit_gesperrter_datei_kein_erfolg(self):
        html = node(f"SYNC_SCHRITT = SYNC_ERSTER_LAUF; return syncSchrittInhalt({{plattform: 'desktop', letzter: {json.dumps(LAUF_GESPERRT)}}})[1];")
        self.assertNotIn("<b>Synchronisiert.</b>", html)
        self.assertIn("Ein anderes Gerät wartet", html)

    def test_schritt_4_mit_erfolg_nennt_die_zahl(self):
        html = node(f"SYNC_SCHRITT = SYNC_ERSTER_LAUF; return syncSchrittInhalt({{plattform: 'desktop', letzter: {json.dumps(LAUF_OK)}}})[1];")
        self.assertIn("3 Änderungen übernommen", html)

    def test_statuszeile_nennt_das_wartende_geraet(self):
        self.assertIn("wartet", node(f"return syncLaufText({json.dumps(LAUF_GESPERRT)});"))

    def test_statuszeile_mit_gesperrt_als_wahrheitswert(self):
        self.assertIn("ein Gerät wartet", node(f"return syncLaufText({json.dumps({**LAUF_GESPERRT, 'gesperrt': True})});"))

    def test_schritt_4_mit_gesperrter_datei_hat_ein_passwortfeld(self):
        """Schritt 3 übersprungen (Passwort schon da, Koppeln) oder falsches Passwort: in Schritt 4 lässt es sich eingeben."""
        html = node(f"SYNC_SCHRITT = SYNC_ERSTER_LAUF; return syncSchrittInhalt({{plattform: 'desktop', letzter: {json.dumps(LAUF_GESPERRT)}}})[1];")
        self.assertRegex(html, r'<form class="pw-form">.*<input type="password" id="sync-pw" autocomplete="current-password">')

    def test_schritt_4_mit_fehlschlag_hat_ein_passwortfeld(self):
        html = node(f"SYNC_SCHRITT = SYNC_ERSTER_LAUF; return syncSchrittInhalt({{plattform: 'desktop', letzter: {json.dumps(LAUF_FEHLER)}}})[1];")
        self.assertIn('id="sync-pw"', html)

    def test_schritt_4_mit_erfolg_ohne_passwortfeld(self):
        html = node(f"SYNC_SCHRITT = SYNC_ERSTER_LAUF; return syncSchrittInhalt({{plattform: 'desktop', letzter: {json.dumps(LAUF_OK)}}})[1];")
        self.assertNotIn('id="sync-pw"', html)

    def test_statuszeile_ohne_gesperrt_wie_bisher(self):
        self.assertEqual(node(f"return syncLaufText({json.dumps(LAUF_OK)});"), "ein anderes Gerät gelesen, 3 Änderungen übernommen")


@MIT_NODE
class OrdnerEntfernt(unittest.TestCase):
    """Leeres Ordnerfeld und „Ordner speichern“: Die Meldung sagt, dass der Ordner entfernt ist."""

    def meldung(self, pfad: str) -> str:
        """Meldung im Feld der Karte nach syncOrdner."""
        return node(f"DOM['#sync-ordner'] = feld({json.dumps(pfad)}); DOM['#sync-ordner-meldung'] = feld(); await syncOrdner();"
                    " return DOM['#sync-ordner-meldung'].innerHTML;", {"PUT /abgleich": {}})

    def test_leer_heisst_entfernt(self):
        text = self.meldung("   ")
        self.assertIn("Ordner entfernt", text)
        self.assertNotIn("Ordner gespeichert", text)

    def test_pfad_heisst_gespeichert(self):
        self.assertIn("Ordner gespeichert.", self.meldung("C:/Ordner"))


class PasswortfelderInFormularen(unittest.TestCase):
    """Chrome meldet Passwortfelder außerhalb eines Formulars; Passwort-Manager ordnen sie dann schlecht zu. Jedes Feld steht in pwForm."""

    def test_jedes_passwortfeld_steht_in_pwform(self):
        for datei in PW_DATEIEN:
            text = lesen(datei)
            for treffer in re.finditer(r'<input type="password"', text):
                with self.subTest(datei=datei, stelle=treffer.start()):
                    davor = text[:treffer.start()]
                    ende = max((m.start() for m in FORM_ENDE.finditer(davor)), default=-1)
                    self.assertGreater(davor.rfind("pwForm(`"), ende, "Passwortfeld außerhalb von pwForm")

    def test_je_formular_ein_passwortfeld_ohne_new_password(self):
        """Safari hielte Passwort und Wiederholung in einem Formular oder new-password für eine Anmeldung neu und setzte ein zufälliges Passwort ein."""
        for datei in PW_DATEIEN:
            text = lesen(datei)
            self.assertNotIn('autocomplete="new-password"', text)
            for anfang in (m.end() for m in re.finditer(r"pwForm\(`", text)):
                with self.subTest(datei=datei, stelle=anfang):
                    self.assertEqual(text[anfang:FORM_ENDE.search(text, anfang).start()].count('type="password"'), 1)

    def test_token_nicht_im_konto_der_passwoerter(self):
        """Chrome speichert auch Felder mit autocomplete="off"; im Konto PW_KONTO überschriebe das GitHub-Token sonst das Sync-Passwort."""
        for datei in ("seiten/sync.js", "darstellung.js"):
            text = lesen(datei)
            stelle = text.index('id="sync-gh-token"')
            with self.subTest(datei=datei):
                self.assertTrue(FORM_ENDE.search(text, stelle)[0].startswith("`, false"), "Token-Formular mit verstecktem Benutzerfeld PW_KONTO")

    def test_formulare_werden_nie_abgeschickt(self):
        self.assertRegex(lesen("anlauf.js"), r'document\.addEventListener\("submit", [^\n]*preventDefault\(\)')

    def test_buttons_nicht_im_formular(self):
        """Ein Knopf im Formular wäre ein Absende-Knopf (Enter klickte ihn); Knöpfe stehen deshalb außerhalb."""
        for datei in PW_DATEIEN:
            text = lesen(datei)
            for anfang in (m.end() for m in re.finditer(r"pwForm\(`", text)):
                with self.subTest(datei=datei, stelle=anfang):
                    self.assertNotIn("<button", text[anfang:FORM_ENDE.search(text, anfang).start()])

    @MIT_NODE
    def test_schritt_3_im_formular_mit_benutzerfeld(self):
        html = node("SYNC_SCHRITT = SYNC_PASSWORT_SCHRITT; return syncSchrittInhalt({plattform: 'desktop'})[1];")
        self.assertEqual(html.count('<form class="pw-form"'), 2)
        self.assertEqual(html.count('autocomplete="username"'), 2)
        self.assertNotIn("new-password", html)

    def test_anmeldedienst_festlegen_mit_zugeordnetem_benutzerfeld(self):
        vorlage = anmeldedienst.FESTLEGEN.template
        self.assertNotIn('type="hidden" name="benutzer"', vorlage)
        self.assertRegex(vorlage, r'<input type="text" name="benutzer" value="\$benutzer" autocomplete="username"[^>]* hidden>')


class KonfliktTagMitEintraegen(unittest.TestCase):
    """Derselbe Tag ergibt zwei Konflikte: den Tag und seine Eintragsliste (meta eintraege_<datum>). Die Wahl gilt für beide."""

    def setUp(self):
        """Datenbank mit einem Tag, seiner Eintragsliste und je einem offenen Konflikt des anderen Geräts."""
        self.t = tempfile.mkdtemp()
        self.db = Db(os.path.join(self.t, "zeiterfassung.db"))
        self.db.tag_setzen(__import__("datetime").date.fromisoformat(TAG), 0, 26, "", "")
        self.meta = stempel.EINTRAEGE_META.format(TAG)
        self.db.meta_setzen(self.meta, '[["dst",405,431,0,26]]')
        saetze = self.db.saetze()
        fremd = {"zeit": "2033-05-02T08:00:00", "geraet": "b", "fassung": {"b": 1}}
        self.fremd_tag = {**saetze[("tag", TAG)]["wert"], "ho": 37, "dst": 0}
        self.fremd_liste = '[["ho",390,427,0,37]]'
        self.db.konflikte_aendern({("tag", TAG): {**fremd, "wert": self.fremd_tag}, ("meta", self.meta): {**fremd, "wert": {"v": self.fremd_liste}}})

    def tearDown(self):
        """Entfernt den Wegwerf-Ordner."""
        shutil.rmtree(self.t, ignore_errors=True)

    def test_tag_dort_nimmt_die_eintraege_mit(self):
        sync.entscheiden(self.db, "tag", TAG, sync.DORT)
        self.assertEqual(self.db.konflikte(), {})
        self.assertEqual(self.db.meta_lesen(self.meta, ""), self.fremd_liste)

    def test_eintraege_hier_nehmen_den_tag_mit(self):
        sync.entscheiden(self.db, "meta", self.meta, sync.HIER)
        self.assertEqual(self.db.konflikte(), {})
        self.assertEqual(self.db.meta_lesen(self.meta, ""), '[["dst",405,431,0,26]]')

    def test_alle_auf_einmal_zaehlt_beide_einmal(self):
        self.assertEqual(sync.alle_entscheiden(self.db, sync.DORT), 2)
        self.assertEqual(self.db.konflikte(), {})

    def test_ohne_partner_nur_der_eine(self):
        self.db.konflikte_aendern({}, [("meta", self.meta)])
        sync.entscheiden(self.db, "tag", TAG, sync.DORT)
        self.assertEqual(self.db.konflikte(), {})


class FalschesZiel:
    """NetzZiel ohne Netz: sync_namen setzt die Ankündigung wie die Liste des Servers (None: dort kein Sync-Passwort)."""
    ankuendigung_vom_server = None

    def __init__(self, adresse, schluessel=""):
        """Merkt nur den Schlüssel."""
        self.schluessel, self.ankuendigung = schluessel, None

    def sync_namen(self):
        """Liste des Servers: leer, Ankündigung wie eingestellt."""
        self.ankuendigung = self.ankuendigung_vom_server
        return []


class ServerOhneSyncPasswort(unittest.TestCase):
    """Eigener Server: Ist dort noch kein Sync-Passwort festgelegt, sagt es schon das Speichern der Adresse."""

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_fuehrung_zeigt_den_hinweis_in_schritt_3(self):
        """Geführt zeichnet „Weiter“ in Schritt 2 die Karte neu (#sync-srv-meldung gibt es dann nicht mehr): der Hinweis steht in Schritt 3."""
        api = {"PUT /abgleich": {"hinweis": ziele.SERVER_OHNE_SYNC_PASSWORT}}
        schritt, text = node("SYNC_WEG = 'server'; SYNC_SCHRITT = 2; DOM['#sync-server'] = feld('https://zeit.example'); DOM['#sync-srv-meldung'] = feld();"
                             " DOM['#sync-meldung'] = feld(); syncKarte = async () => { delete DOM['#sync-srv-meldung']; };"
                             " await syncWeiter(); return [SYNC_SCHRITT === SYNC_PASSWORT_SCHRITT, DOM['#sync-meldung'].innerHTML];", api)
        self.assertTrue(schritt)
        self.assertIn("noch kein Sync-Passwort", text)

    def setUp(self):
        """Wegwerf-Ordner für geraet.json."""
        self.t = tempfile.mkdtemp()

    def tearDown(self):
        """Entfernt den Wegwerf-Ordner."""
        shutil.rmtree(self.t, ignore_errors=True)

    def einrichten(self, ankuendigung):
        """ablage_einrichten mit einem Server, der die Ankündigung liefert -> (Felder, Hinweis)."""
        with mock.patch.object(FalschesZiel, "ankuendigung_vom_server", ankuendigung), mock.patch.object(sicherung, "NetzZiel", FalschesZiel):
            return ziele.ablage_einrichten(self.t, ADRESSE)

    def test_ohne_passwort_am_server_ein_hinweis(self):
        felder, hinweis = self.einrichten(None)
        self.assertEqual(felder["ablage_adresse"], ADRESSE)
        self.assertEqual(hinweis, ziele.SERVER_OHNE_SYNC_PASSWORT)

    def test_mit_passwort_am_server_kein_hinweis(self):
        self.assertEqual(self.einrichten({"salz": "00" * 16, "runden": sicherung.RUNDEN_MIN})[1], "")

    def test_ohne_adresse_kein_hinweis(self):
        self.assertEqual(ziele.ablage_einrichten(self.t, ""), ({"ablage_adresse": ""}, ""))


@MIT_NODE
class SchrittDreiMitDateienAmSpeicherort(unittest.TestCase):
    """Abnahme 16.12.2026: Auf dem zweiten Gerät liegen am Speicherort schon Sync-Dateien; Schritt 3 heißt dann „Sync-Passwort eingeben“.
    Das Merkmal kommt mit der Antwort auf Schritt 2 (dateien_da) und bleibt, auch wenn die Karte danach ohne es neu gezeichnet wird."""

    SCHRITT_3 = "SYNC_SCHRITT = SYNC_PASSWORT_SCHRITT; "

    def test_ohne_dateien_festlegen(self):
        self.assertEqual(node(self.SCHRITT_3 + "return syncSchrittInhalt({plattform: 'desktop'})[0];"), "Sync-Passwort festlegen")

    def test_mit_dateien_eingeben_auch_nach_neuzeichnen(self):
        titel = node(self.SCHRITT_3 + "const a = syncSchrittInhalt({plattform: 'desktop', dateien_da: true})[0];"
                     " return [a, syncSchrittInhalt({plattform: 'desktop'})[0]];")
        self.assertEqual(titel, ["Sync-Passwort eingeben"] * 2)

    def test_neuer_weg_vergisst_merkmal(self):
        titel = node(self.SCHRITT_3 + "syncSchrittInhalt({plattform: 'desktop', dateien_da: true}); syncWegWaehlen('github');"
                     " SYNC_SCHRITT = SYNC_PASSWORT_SCHRITT; return syncSchrittInhalt({plattform: 'desktop'})[0];")
        self.assertEqual(titel, "Sync-Passwort festlegen")

    def weiter(self, antwort: dict) -> str:
        """Schritt 2 (Ordner) mit „Weiter“ speichern; der Dienst antwortet mit antwort. Rückgabe: Überschrift von Schritt 3 aus der neu gezeichneten Karte."""
        return (f"SYNC_WEG = 'ordner'; SYNC_SCHRITT = 2; DOM['#sync-ordner'] = feld('/ablage'); DOM['#sync-meldung'] = feld();"
                f" ANTWORT['PUT /abgleich'] = {json.dumps(antwort)}; await syncWeiter(); return syncSchrittInhalt(KARTE.at(-1)[0])[0];")

    def test_antwort_auf_schritt_2_fuehrt_bis_zum_titel(self):
        self.assertEqual(node(self.weiter({"plattform": "desktop", "dateien_da": True})), "Sync-Passwort eingeben")

    def test_zurueck_und_leerer_ordner_wieder_festlegen(self):
        aufruf = self.weiter({"plattform": "desktop", "dateien_da": True}).replace("return ", "const erst = ", 1)
        titel = node(aufruf + " SYNC_SCHRITT = 2; " + self.weiter({"plattform": "desktop"}).replace("return ", "return [erst, ", 1).rstrip(";") + "];")
        self.assertEqual(titel, ["Sync-Passwort eingeben", "Sync-Passwort festlegen"])

    def test_festlegen_mit_wiederholung(self):
        self.assertIn('id="sync-pw2"', node(self.SCHRITT_3 + "return syncSchrittInhalt({plattform: 'desktop'})[1];"))

    def test_eingeben_ohne_wiederholung(self):
        """Fund 17.12.2026: Ein vorhandenes Passwort wird nur eingegeben; die Wiederholung gehört nur zum Festlegen."""
        html = node(self.SCHRITT_3 + "return syncSchrittInhalt({plattform: 'desktop', dateien_da: true})[1];")
        self.assertIn('id="sync-pw1"', html)
        self.assertNotIn("sync-pw2", html)
        self.assertNotIn("wiederholen", html)

    def test_eingeben_weiter_ohne_wiederholungsfeld(self):
        ergebnis = node(self.SCHRITT_3 + f"SYNC_WEG = 'ordner'; SYNC_DATEIEN_DA = true; DOM['#sync-pw1'] = feld({json.dumps(PW)}); DOM['#sync-meldung'] = feld();"
                        " await syncWeiter(); return [SYNC_SCHRITT === SYNC_ERSTER_LAUF, GESENDET.at(-1)[1], DOM['#sync-meldung'].innerHTML];",
                        {"POST /abgleich/passwort": {}})
        self.assertEqual(ergebnis, [True, "/abgleich/passwort", ""])


class EinleitungNenntAlleSpeicherorte(unittest.TestCase):
    """Abnahme 16.12.2026: Die Einleitung der Sync-Karte (lokale Fassungen) nennt Cloud-Ordner, eigenen Server und GitHub, nicht „keinen eigenen Server“."""

    def test_wortlaut(self):
        karte = block(DARSTELLUNG, "async function syncKarte(")
        self.assertIn("Hält deine Geräte auf demselben Stand: Jedes Gerät legt seine Einträge verschlüsselt am gemeinsamen Speicherort ab"
                      " (Cloud-Ordner, eigener Server oder GitHub) und liest die der anderen.", karte)
        self.assertNotIn("keinen eigenen Server", karte)


if __name__ == "__main__":
    unittest.main()
