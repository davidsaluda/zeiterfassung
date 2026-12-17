# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""„Jetzt auf Update prüfen“ (Einstellungen › Über die App, Karte „Neue Version“): Kern update.jetzt_pruefen und Route POST /api/update/pruefen.
Sicherheit der Route: JSON-Kopf, eigene Seite (Sec-Fetch-Site, Origin), nicht über den Fern-Anschluss 8794, Server nur für Admins, Prüfläufe fragen nie,
höchstens eine Abfrage je 60 s. Keine Anfrage ins Netz: die Abfrage ist eine Attrappe (update.jetzt_pruefen.__defaults__), das Laden ebenso."""
import json
import os
import tempfile
import threading
import types
import unittest
from datetime import date
from unittest import mock

import server
from daten import sicherung, update
from routen import eingabe, routen_einstellungen
from routen.routen_einstellungen import EinstellungenRouten
from tests import testhilfen, vorlage

ECHTE_VERSION = "20261201.1742"                              # eine Release-Nummer statt der Prüfversion, sonst fragt die App nie
NEUER = "20261215.0800"
TAG = date(2026, 12, 10)
STEMPEL_FRIST = 15                                           # Sekunden: so lange darf ein Kommen neben einer hängenden Abfrage höchstens dauern


def antwort(version: str):
    """Attrappe der Abfrage: merkt die Adressen in .gefragt und antwortet mit Status 200 und tag_name = v<version>."""
    def anfrage(adresse):
        """Antwort von GitHub nachgestellt."""
        anfrage.gefragt.append(adresse)
        return 200, json.dumps({"tag_name": "v" + version}).encode()
    anfrage.gefragt = []
    return anfrage


class JetztPruefen(unittest.TestCase):
    """Kern: update.jetzt_pruefen fragt sofort, ohne Prüfabstand, und meldet „aktuell“, „neu“ oder „fehler“."""

    def setUp(self):
        """Eigener Datenordner, eigene Version eine Release-Nummer."""
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.daten = t.name
        p = mock.patch.object(update, "VERSION", ECHTE_VERSION)
        p.start()
        self.addCleanup(p.stop)

    def test_neu_trotz_abfrage_heute(self):
        """Heute schon gefragt (faellig wäre False): Jetzt fragt trotzdem, nur an die erlaubte Adresse, und merkt die neueste Version."""
        sicherung.geraet_aendern(self.daten, update_versuch=TAG.isoformat(), update_zuletzt=TAG.isoformat())
        a = antwort(NEUER)
        self.assertEqual(update.jetzt_pruefen(self.daten, TAG, a), "neu")
        self.assertEqual(a.gefragt, [update.RELEASE_API])
        g = sicherung.geraet_lesen(self.daten)
        self.assertEqual((g["update_neueste"], g["update_zuletzt"]), (NEUER, TAG.isoformat()))

    def test_aktuell(self):
        """GitHub meldet dieselbe Version: aktuell."""
        self.assertEqual(update.jetzt_pruefen(self.daten, TAG, antwort(ECHTE_VERSION)), "aktuell")

    def test_abgelehnte_oder_installierte_version_ist_aktuell(self):
        """Gemeldete Version abgelehnt (Rückweg, Abbruch auf Android) oder schon installiert: aktuell wie stand().neuer, die App lädt sie nie."""
        for merker in ({"update_abgelehnt": NEUER}, {"update_installiert": NEUER}):
            with self.subTest(merker=merker):
                sicherung.geraet_aendern(self.daten, **{"update_abgelehnt": "", "update_installiert": "", **merker})
                self.assertEqual(update.jetzt_pruefen(self.daten, TAG, antwort(NEUER)), "aktuell")

    def test_fehler_unterscheidet_sich_von_aktuell(self):
        """Keine Verbindung, Fehlantwort oder unlesbarer Tag: fehler, nie „aktuell“; update_zuletzt bleibt leer."""
        def ohne_netz(adresse):
            """Keine Verbindung."""
            raise OSError("weg")
        for fall in (ohne_netz, lambda a: (503, b""), lambda a: (200, b'{"tag_name": "kaputt"}')):
            with self.subTest(fall=fall):
                self.assertEqual(update.jetzt_pruefen(self.daten, TAG, fall), "fehler")
        self.assertEqual(sicherung.geraet_lesen(self.daten)["update_zuletzt"], "")

    def test_fragt_auch_bei_ausgeschalteter_pruefung(self):
        """„Nach einer neuen Version fragen“ aus: Der Knopf ist ein ausdrücklicher Wunsch, er fragt einmal; die Automatik bleibt aus."""
        sicherung.geraet_aendern(self.daten, update_pruefen=False)
        self.assertEqual(update.jetzt_pruefen(self.daten, TAG, antwort(NEUER)), "neu")
        self.assertIs(sicherung.geraet_lesen(self.daten)["update_pruefen"], False)


class Route(unittest.TestCase):
    """POST /api/update/pruefen über HTTP gegen einen Dienst im Temp-Ordner."""

    def setUp(self):
        """Dienst starten; Umgebung ohne Prüflauf-Schalter, eigene Version eine Release-Nummer, Abfrage und Laden als Attrappe, Merker der Rate leer."""
        vorlage.server_starten(self)
        umgebung = mock.patch.dict(os.environ, HO_PLATTFORM="desktop", HO_OHNE_UPDATE="", HO_UPDATE_SPIEGEL="")
        umgebung.start()
        self.addCleanup(umgebung.stop)
        self.anfrage = antwort(NEUER)
        self.geladen = []
        for p in (mock.patch("urheber.VERSION", ECHTE_VERSION), mock.patch.object(update, "VERSION", ECHTE_VERSION),
                  mock.patch.object(update.jetzt_pruefen, "__defaults__", (self.anfrage,)),
                  mock.patch.object(server, "_laden_starten", lambda daten, heute: self.geladen.append(daten)),
                  mock.patch.object(routen_einstellungen, "_JETZT", {"zuletzt": None}),
                  mock.patch.object(routen_einstellungen, "_uhr", lambda: 1000.0)):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(eingabe.SERVER_ADMIN.clear)

    def post(self, kopf=None, daten=None):
        """POST /api/update/pruefen mit JSON-Kopf von der eigenen Seite (kopf ergänzt) -> (Status, Antwort als Objekt)."""
        return testhilfen.json_anfrage(self.port, "POST", "/api/update/pruefen", {} if daten is None else daten, kopf, timeout=10)

    def test_windows_neu_und_laedt(self):
        """Windows: Ergebnis neu mit Versionsnummer, danach Laden wie automatisch; Antwort ohne Pfade."""
        s, r = self.post()
        self.assertEqual(s, 200, r)
        self.assertEqual((r["ergebnis"], r["neueste"]), ("neu", NEUER))
        self.assertEqual(self.geladen, [self.ordner])
        self.assertNotIn(self.ordner.replace("\\", "\\\\"), json.dumps(r))

    def test_aktuell(self):
        """GitHub meldet die eigene Version: aktuell (das Laden entscheidet wie in der Automatik update.paket_laden)."""
        self.anfrage_setzen(antwort(ECHTE_VERSION))
        s, r = self.post()
        self.assertEqual((s, r["ergebnis"], r["neuer"]), (200, "aktuell", False))

    def anfrage_setzen(self, a):
        """Andere Attrappe der Abfrage für diesen Test."""
        p = mock.patch.object(update.jetzt_pruefen, "__defaults__", (a,))
        p.start()
        self.addCleanup(p.stop)
        self.anfrage = a

    def test_rate_eine_je_minute(self):
        """Zweite Abfrage binnen 60 s: 429, ohne GitHub zu fragen; nach 60 s wieder erlaubt. Auch eine gescheiterte Abfrage zählt."""
        self.anfrage_setzen(lambda a: (503, b""))
        self.assertEqual(self.post()[1]["ergebnis"], "fehler")
        a = antwort(NEUER)
        self.anfrage_setzen(a)
        with mock.patch.object(routen_einstellungen, "_uhr", lambda: 1059.0):
            s, r = self.post()
        self.assertEqual(s, 429)
        self.assertEqual(a.gefragt, [])
        with mock.patch.object(routen_einstellungen, "_uhr", lambda: 1060.0):
            self.assertEqual(self.post()[0], 200)
        self.assertEqual(len(a.gefragt), 1)

    def test_nur_json_und_eigene_seite(self):
        """Ohne JSON-Kopf 415, fremde Seite 403: keine Abfrage, und die Rate bleibt frei."""
        kopf_text = {"Content-Type": "text/plain"}
        self.assertEqual(self.post(kopf_text)[0], 415)
        for kopf in ({"Sec-Fetch-Site": "cross-site"}, {"Origin": "https://boese.example"}):
            with self.subTest(kopf=kopf):
                self.assertEqual(self.post(kopf)[0], 403)
        self.assertEqual(self.anfrage.gefragt, [])
        self.assertEqual(self.post()[0], 200)

    def test_langsame_abfrage_sperrt_stempeln_nicht(self):
        """Die Abfrage bei GitHub läuft ohne db.lock: Hängt sie, kommt ein paralleles Kommen (POST /api/stempel) sofort durch."""
        haengt, frei = threading.Event(), threading.Event()

        def langsam(adresse):
            """Abfrage, die hängt, bis der Test sie freigibt."""
            haengt.set()
            frei.wait(STEMPEL_FRIST * 4)
            return 200, json.dumps({"tag_name": "v" + NEUER}).encode()
        self.anfrage_setzen(langsam)
        knopf = threading.Thread(target=self.post, daemon=True)
        knopf.start()
        self.addCleanup(knopf.join, STEMPEL_FRIST * 4)
        self.addCleanup(frei.set)
        self.assertTrue(haengt.wait(STEMPEL_FRIST))
        s, _ = testhilfen.json_anfrage(self.port, "POST", "/api/stempel", {"aktion": "start", "art": "ho"}, timeout=STEMPEL_FRIST)
        self.assertEqual(s, 200)

    def test_get_gibt_es_nicht(self):
        """Nur POST fragt; ein GET (etwa über ein eingebettetes Bild) löst nichts aus."""
        s, _ = testhilfen.json_anfrage(self.port, "GET", "/api/update/pruefen", None, timeout=10)
        self.assertNotEqual(s, 200)
        self.assertEqual(self.anfrage.gefragt, [])

    def test_prueflaeufe_fragen_nie(self):
        """HO_OHNE_UPDATE=1 oder Prüfversion ohne Spiegel: 409 mit festem Text, keine Abfrage."""
        for umgebung, version in (({"HO_OHNE_UPDATE": "1"}, ECHTE_VERSION), ({}, server.urheber.PRUEFVERSION)):
            with self.subTest(umgebung=umgebung), mock.patch.dict(os.environ, umgebung), mock.patch("urheber.VERSION", version), \
                    mock.patch.object(routen_einstellungen, "_JETZT", {"zuletzt": None}):
                s, r = self.post()
                self.assertEqual(s, 409)
                self.assertEqual(r["fehler"], routen_einstellungen.PRUEFLAUF_FRAGT_NICHT)
        self.assertEqual(self.anfrage.gefragt, [])

    def test_web_app_404(self):
        """Web-App (browser): Die Route gibt es nicht, sie prüft ihren Service Worker selbst."""
        with mock.patch.dict(os.environ, HO_PLATTFORM="browser"):
            self.assertEqual(self.post()[0], 404)
        self.assertEqual(self.anfrage.gefragt, [])

    def server_post(self, admin):
        """POST hinter dem Anmeldedienst (Plattform server) mit Admin-Kopf "1" oder "0"."""
        with mock.patch.dict(os.environ, HO_PLATTFORM="server", HO_ANMELDEDIENST="1"):
            return self.post({eingabe.ADMIN_KOPF: "1" if admin else "0"})

    def test_server_nur_admin_ohne_laden(self):
        """Server (Docker): andere Personen 403; Admin 200 mit Ergebnis, aber nie Laden (nur Link)."""
        self.assertEqual(self.server_post(False)[0], 403)
        self.assertEqual(self.anfrage.gefragt, [])
        s, r = self.server_post(True)
        self.assertEqual((s, r["ergebnis"], r["art"]), (200, "neu", "link"))
        self.assertEqual(self.geladen, [])

    def test_fern_anschluss_403_ueber_http(self):
        """Über die freigegebene Oberfläche (8794) nie: 403, keine Abfrage."""
        klasse = self.httpd.RequestHandlerClass
        with mock.patch.object(klasse, "fern", True), mock.patch.object(klasse, "_zugang_pruefen", return_value=False), \
                mock.patch.dict(server.anschluesse._oberflaeche, dienst=self.httpd):
            self.assertEqual(self.post()[0], 403)
        self.assertEqual(self.anfrage.gefragt, [])

    def test_fern_in_der_route_selbst(self):
        """Auch wenn die Vorprüfung durchließe: Die Route lehnt den Fern-Anschluss selbst ab (403), vor Rate und Abfrage."""
        dienst = types.SimpleNamespace(fern=True, daten_ordner=self.ordner, update_jetzt=lambda *a: self.fail("abgefragt"))
        with self.assertRaises(eingabe.Fehler) as f:
            EinstellungenRouten._update_jetzt(dienst)
        self.assertEqual(f.exception.status, 403)
        self.assertIsNone(routen_einstellungen._JETZT["zuletzt"])


WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app", "web")


def funktion(datei: str, kopf: str) -> str:
    """Quelltext einer Funktion in app/web/<datei> ab kopf bis zur schließenden Klammer am Zeilenanfang."""
    with open(os.path.join(WEB, datei), encoding="utf-8") as f:
        teil = f.read().split(kopf, 1)[1]
    return teil[:teil.index("\n}\n")]


def lesen_web(datei: str) -> str:
    """Ganzer Text der Datei app/web/<datei>."""
    with open(os.path.join(WEB, datei), encoding="utf-8") as f:
        return f.read()


class Oberflaeche(unittest.TestCase):
    """Texte und Wege des Knopfs in der Oberfläche (Quelltext, ohne Browser)."""

    def test_ergebnis_ohne_doppelten_ablauf(self):
        """Windows/Android: Unter dem Knopf nur „Version X verfügbar.“; was geschieht, sagt die neu gezeichnete Karte (sie kennt Fehler,
        geladenes Paket und Ladeversuch). Der Server (art "link") bekommt den Link zur Zip."""
        ergebnis = funktion("seiten/einstellungen_ueber.js", "function updateGithubErgebnis")
        self.assertNotIn("Hintergrund", ergebnis)
        self.assertNotIn("r.auto", ergebnis)
        self.assertIn("UPDATE_SERVER_ZIP", ergebnis)

    def test_web_app_ohne_dienst_skript_meldet_fehler(self):
        """Ohne registrierten Service Worker (privater Modus) wurde nichts gefragt: versionJetzt wirft, der Knopf zeigt UPDATE_WEB_FEHLT statt „Aktuell“."""
        self.assertRegex(funktion("grundlage.js", "async function versionJetzt"), r"if \(!reg\) throw new Error\([^)]*\);[^\n]*\s*await reg\.update\(\)")

    def test_ohne_dienst_skript_eigener_text(self):
        """Privater Modus: „Keine Verbindung … später“ wäre falsch, denn später klappt es auch nicht; dafür steht ein eigener Text."""
        self.assertIn("throw new Error(OHNE_DIENST_SKRIPT)", funktion("grundlage.js", "async function versionJetzt"))
        self.assertIn("e.message === OHNE_DIENST_SKRIPT ? UPDATE_WEB_PRIVAT : UPDATE_WEB_FEHLT", funktion("seiten/einstellungen_ueber.js", "async function updateJetzt"))
        self.assertIn('UPDATE_WEB_PRIVAT = "In diesem Browser-Fenster lässt sich nicht nach Updates fragen (privater Modus?)."', lesen_web("seiten/einstellungen_ueber.js"))

    def test_hinweis_ohne_web_app(self):
        """Die Karte steht auch auf dem Server (Docker) für Nicht-Admins; dort ist es nicht „die Web-App“."""
        self.assertIn('UPDATE_WEB_HINWEIS = "Die App holt neue Versionen von ihrer eigenen Adresse, nicht von GitHub."', lesen_web("seiten/einstellungen_ueber.js"))

    def test_server_ergebnis_nur_link(self):
        """Server-Admin: Die neu gezeichnete Karte sagt schon „Es gibt eine neuere Version“; unter dem Knopf steht nur der Link zur Zip."""
        ergebnis = funktion("seiten/einstellungen_ueber.js", "function updateGithubErgebnis")
        self.assertIn('if (r.art === "link") return `<p class="hinweis"><a href="${UPDATE_SERVER_ZIP}" target="_blank" rel="noopener">Jetzt aktualisieren</a></p>`;', ergebnis)

    def test_datenschutz_nennt_knopf(self):
        """Datenschutz der Hilfe (Punkt Update): Der Knopf fragt sofort, auch bei ausgeschalteter Prüfung; die Web-App nur ihre eigene Adresse."""
        datenschutz = next(z for z in lesen_web("seiten/hilfe.js").splitlines() if z.lstrip().startswith("datenschutz: {"))
        self.assertIn("Auf „Jetzt auf Update prüfen“ stellt die App dieselbe Abfrage sofort, höchstens einmal je Minute. "
                      "Das geht auch, wenn die Prüfung ausgeschaltet ist. {update_stand} {update_aus}", datenschutz)
        # die eigene Adresse der Web-App nennt {update_aus} (N3: nur einmal statt zusätzlich im Satz davor)
        self.assertIn(': "Die Web-App fragt nicht bei GitHub, nur bei ihrer eigenen Adresse."}', lesen_web("seiten/hilfe.js"))
        # „Abfrage aus“ direkt dahinter darf dem Knopf nicht widersprechen: aus heißt nur, die App fragt nicht von selbst
        self.assertIn('false: "Bei dir ist die Abfrage aus. Die App fragt nicht von selbst bei GitHub nach und lädt nichts."', lesen_web("seiten/hilfe.js"))


if __name__ == "__main__":
    unittest.main()
