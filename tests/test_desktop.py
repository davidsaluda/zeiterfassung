# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Starter der portablen Desktop-Fassung (desktop.py): Datenordner, nur eine laufende App, lokaler Dienst, Fenster, Beenden."""
import http.client
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
import unittest.mock
from datetime import date

import desktop
from daten import konfig
import server
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))                # tests/webtext.py (bei „-m unittest tests.test_desktop“ nicht von selbst auf dem Pfad)
import webtext  # noqa: E402
from tests.vorlage import SERVER_TAKT  # noqa: E402


class Grundlage(unittest.TestCase):
    """Gemeinsamer Rahmen: eigener Datenordner im Temp-Ordner, HO_PLATTFORM und Einstellungen danach wie vorher."""
    def setUp(self):
        """Leeren Temp-Ordner anlegen und HO_PLATTFORM merken."""
        self.t = tempfile.TemporaryDirectory()
        self.daten = os.path.join(self.t.name, "daten")
        self.alt = os.environ.get("HO_PLATTFORM")

    def tearDown(self):
        """HO_PLATTFORM und Einstellungen wie vorher, Temp-Ordner weg."""
        os.environ.pop("HO_PLATTFORM", None)
        if self.alt is not None:
            os.environ["HO_PLATTFORM"] = self.alt
        konfig.zuruecksetzen()
        self.t.cleanup()

    def anfrage(self, port, methode, pfad, daten=None, kopf=None):
        """Eine Anfrage an den lokalen Dienst, mit Zugangs-Cookie, falls die App eines vergeben hat. -> (Status, Antwort)"""
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        try:
            zugang = {"Cookie": "ho_zugang=" + self.zugang} if getattr(self, "zugang", "") else {}
            c.request(methode, pfad, body=json.dumps(daten).encode() if daten is not None else None, headers={"Content-Type": "application/json", **zugang, **(kopf or {})})
            r = c.getresponse()
            return r.status, r.read()
        finally:
            c.close()


@unittest.skipUnless(os.name == "nt", "Die Desktop-Fassung gibt es nur für Windows")
class Starter(Grundlage):
    """Der Starter der Windows-Fassung: Datenordner, Sperre, Browser, Fenster, Beenden."""
    def starten(self, fenster=None):
        """Die App in einem eigenen Faden starten. -> (Faden, Port, Halt, geöffnete Adressen)"""
        halt, bereit, geoeffnet, ergebnis = threading.Event(), threading.Event(), [], {}

        def auf(adresse, daten):
            """Ersatz für das Öffnen eines Fensters: merkt die Adresse und liefert das Schein-Fenster."""
            geoeffnet.append(adresse)
            return fenster

        def los():
            """Führt desktop.lauf aus, merkt Port und Zugang und legt die Rückgabe in ergebnis ab."""
            ergebnis["code"] = desktop.lauf(self.daten, auf, halt, lambda port, zugang: (setattr(self, "zugang", zugang), ergebnis.update(port=port), bereit.set()))
        faden = threading.Thread(target=los, daemon=True)
        faden.start()
        self.assertTrue(bereit.wait(20))
        return faden, ergebnis, halt, geoeffnet

    def test_datenordner_im_benutzerprofil(self):
        alt = os.environ.pop("HO_DATEN", None)
        try:
            self.assertEqual(desktop.datenordner(), os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(desktop.__file__))), "daten"))
            sys.frozen, exe, lokal = True, sys.executable, os.environ.get("LOCALAPPDATA")
            try:
                sys.executable = os.path.join(self.t.name, "Downloads", "Zeiterfassung.exe")
                os.environ["LOCALAPPDATA"] = os.path.join(self.t.name, "profil")
                profil, neben = os.path.join(self.t.name, "profil", "Zeiterfassung"), os.path.join(self.t.name, "Downloads", "daten")
                # gebaute Fassung: Daten und Zugangsdaten liegen versteckt im Benutzerprofil, egal von wo die Datei startet. Nichts neben der .exe.
                os.makedirs(os.path.dirname(neben))
                self.assertEqual(desktop.datenordner(), profil)
                self.assertFalse(os.path.exists(neben))
                # Fassungen 20261117.1201 bis .1422 legten „daten“ neben die .exe: Der Ordner zieht ganz ins Profil um (verschoben, nicht kopiert).
                # Ein älterer Stand im Profil (Umzug von damals) bleibt unter neuem Namen als Reserve liegen.
                os.makedirs(profil)
                with open(os.path.join(profil, "zeiterfassung.db"), "w") as f:
                    f.write("alt")
                os.makedirs(os.path.join(neben, "fenster"))
                for name in ("zeiterfassung.db", "geraet.json"):
                    with open(os.path.join(neben, name), "w") as f:
                        f.write("neu")
                self.assertEqual(desktop.datenordner(), profil)
                self.assertFalse(os.path.exists(neben))
                self.assertEqual(sorted(os.listdir(profil)), ["fenster", "geraet.json", "zeiterfassung.db"])
                self.assertEqual(open(os.path.join(profil, "zeiterfassung.db")).read(), "neu")
                reserve = [n for n in os.listdir(os.path.dirname(profil)) if n.startswith("Zeiterfassung-vor-umzug-")]
                self.assertEqual(len(reserve), 1)
                self.assertEqual(open(os.path.join(os.path.dirname(profil), reserve[0], "zeiterfassung.db")).read(), "alt")
                self.assertEqual(desktop.datenordner(), profil)                                      # zweiter Start: nichts mehr zu tun
                os.makedirs(neben)                                                                   # Umzug geht gerade nicht (Datei gesperrt): diesmal der alte Ordner, kein Datenverlust
                with open(os.path.join(neben, "zeiterfassung.db"), "w") as f:
                    f.write("gesperrt")
                echt, desktop.shutil.move = desktop.shutil.move, lambda *a: (_ for _ in ()).throw(PermissionError())
                try:
                    self.assertEqual(desktop.datenordner(), neben)
                finally:
                    desktop.shutil.move = echt
                self.assertEqual(open(os.path.join(profil, "zeiterfassung.db")).read(), "neu")
            finally:
                del sys.frozen
                sys.executable = exe
                if lokal is None:
                    os.environ.pop("LOCALAPPDATA", None)
                else:
                    os.environ["LOCALAPPDATA"] = lokal
            os.environ["HO_DATEN"] = self.daten
            self.assertEqual(desktop.datenordner(), self.daten)
        finally:
            os.environ.pop("HO_DATEN", None)
            if alt is not None:
                os.environ["HO_DATEN"] = alt

    def test_datenordner_ohne_localappdata(self):
        """Fehlt LOCALAPPDATA (leer gesetzt), liegt der Datenordner der gebauten Fassung trotzdem im Benutzerprofil (Ordner AppData/Local)."""
        sys.frozen, exe = True, sys.executable
        self.addCleanup(setattr, sys, "executable", exe)
        self.addCleanup(delattr, sys, "frozen")
        sys.executable = os.path.join(self.t.name, "Zeiterfassung.exe")
        with unittest.mock.patch.dict(os.environ, {"LOCALAPPDATA": "", "HO_DATEN": ""}):
            self.assertEqual(desktop.datenordner(), os.path.join(os.path.expanduser("~"), "AppData", "Local", "Zeiterfassung"))

    def test_nur_eine_laufende_app(self):
        os.makedirs(self.daten)
        a, b = desktop.Sperre(self.daten), desktop.Sperre(self.daten)
        self.assertTrue(a.bekommen())
        self.assertFalse(b.bekommen())
        a.freigeben()
        self.assertTrue(b.bekommen())
        b.freigeben()

    def test_fenster_befehl(self):
        befehl = desktop.fenster_befehl("browser.exe", "http://127.0.0.1:5/", self.daten)
        self.assertEqual(befehl[:2], ["browser.exe", "--app=http://127.0.0.1:5/"])
        self.assertIn(f"--user-data-dir={os.path.join(self.daten, 'fenster')}", befehl)       # eigenes Profil im Datenordner
        self.assertIsNone(desktop.browser_suchen({}, lambda p: False))
        # Firefox: eigenes Profil ohne Begrüßung, der Prozess lebt mit dem Fenster; die Wahl der Person geht vor
        ff = desktop.fenster_befehl(os.path.join("x", "Firefox.exe"), "http://127.0.0.1:5/", self.daten)
        self.assertEqual(ff[1:4] + ff[5:7], ["-no-remote", "-wait-for-browser", "-profile", "-new-window", "http://127.0.0.1:5/"])
        self.assertIn("checkDefaultBrowser", open(os.path.join(ff[4], "user.js"), encoding="utf-8").read())
        alle = lambda p: True
        umgebung = {"ProgramFiles": "P", "ProgramFiles(x86)": "Q", "LOCALAPPDATA": "L"}
        self.assertTrue(all(isinstance(t, str) for stellen in desktop.BROWSER.values() for paar in stellen for t in paar))   # nur Stellen unter Windows
        da = desktop.browser_vorhanden(umgebung, alle)
        self.assertEqual(list(da), ["edge", "chrome", "firefox"])
        self.assertEqual(desktop.browser_suchen(umgebung, alle), da["edge"])                    # ohne Wahl: der erste vorhandene
        self.assertEqual(desktop.browser_suchen(umgebung, alle, wahl="firefox"), da["firefox"])
        self.assertEqual(desktop.browser_suchen(umgebung, alle, wahl="gibt-es-nicht"), da["edge"])
        self.assertEqual(desktop.browser_wahl(self.daten), "")

    def test_lauf_dienst_fenster_beenden(self):
        faden, e, halt, geoeffnet = self.starten()
        port = e["port"]
        self.assertEqual(geoeffnet, [f"http://127.0.0.1:{port}/?z={self.zugang}"])
        self.assertRegex(self.zugang, r"^[0-9a-f]{64}$")
        self.assertEqual(json.load(open(os.path.join(self.daten, "laeuft.json")))["port"], port)
        for m, p in (("GET", "/"), ("GET", "/api/version"), ("GET", "/api/sicherung"), ("GET", "/health"), ("PUT", "/api/tag")):       # ein anderes Programm ohne das Geheimnis
            self.assertEqual(self.anfrage(port, m, p, None if m == "GET" else {"datum": "2033-05-02", "ho": "1:00"}, {"Cookie": "ho_zugang=geraten"})[0], 403, p)
        s, b = self.anfrage(port, "GET", "/api/version")
        self.assertEqual((s, json.loads(b)["plattform"]), (200, "desktop"))
        self.assertEqual(self.anfrage(port, "GET", "/")[0], 200)
        self.assertEqual(self.anfrage(port, "GET", "/api/version", kopf={"Host": "boese.example"})[0], 421)        # nur die eigene Adresse
        self.assertEqual(self.anfrage(port, "GET", "/api/abgleich")[0], 200)
        self.assertEqual(self.anfrage(port, "PUT", "/api/tag", {"datum": "2033-05-02", "ho": "8:00"})[0], 200)
        # zweiter Start: kein zweiter Dienst, nur das Fenster der laufenden App
        zweites = []
        self.assertEqual(desktop.lauf(self.daten, lambda adresse, daten: zweites.append(adresse)), 0)
        self.assertEqual(zweites, [f"http://127.0.0.1:{port}/?z={self.zugang}"])
        self.assertEqual(self.anfrage(port, "POST", "/api/desktop/beenden", {}, {"Sec-Fetch-Site": "cross-site"})[0], 403)
        self.assertFalse(halt.is_set())
        self.assertEqual(self.anfrage(port, "POST", "/api/desktop/beenden", {})[0], 200)
        faden.join(10)
        self.assertFalse(faden.is_alive())
        self.assertEqual(e["code"], 0)
        self.assertFalse(os.path.exists(os.path.join(self.daten, "laeuft.json")))
        with self.assertRaises(OSError):
            self.anfrage(port, "GET", "/api/version")                       # der Dienst ist wirklich aus
        # neuer Start mit denselben Daten: Eintrag ist da, und es gibt die Sicherung des Tages
        erstes_geheimnis = self.zugang
        faden, e, halt, _ = self.starten()
        self.assertNotEqual(self.zugang, erstes_geheimnis)                  # je Start ein neues
        s, b = self.anfrage(e["port"], "GET", "/api/monat/2033/5")
        self.assertEqual(next(t for t in json.loads(b)["tage"] if t["datum"] == "2033-05-02")["ho"], "08:00")
        sicherungen = os.path.join(self.daten, "sicherung")             # die Tagessicherung läuft seit 08.12.2026 nach dem Start im Hintergrund (Fund 14)
        for _ in range(100):
            if f"zeiterfassung-{date.today().isoformat()}.db" in (os.listdir(sicherungen) if os.path.isdir(sicherungen) else []):
                break
            threading.Event().wait(0.05)
        self.assertIn(f"zeiterfassung-{date.today().isoformat()}.db", os.listdir(sicherungen))
        halt.set()
        faden.join(10)
        self.assertFalse(faden.is_alive())

    class Fenster:
        """Ersatz für den Browser-Prozess des App-Fensters."""
        offen, beendet = True, False

        def poll(self):
            """Liefert None, solange das Fenster offen ist, sonst 0."""
            return None if self.offen else 0

        def terminate(self):
            """Schließt das Fenster."""
            self.beendet, self.offen = True, False

    def test_fenster_zu_beendet_die_app(self):
        frist, desktop.WEITERGEREICHT = desktop.WEITERGEREICHT, 0.0
        try:
            fenster = self.Fenster()
            faden, e, halt, _ = self.starten(fenster)
            self.assertEqual(self.anfrage(e["port"], "GET", "/health")[0], 200)
            fenster.offen = False                                           # die Person schließt das Fenster
            faden.join(10)
            self.assertFalse(faden.is_alive())
            self.assertTrue(halt.is_set())
            self.assertFalse(fenster.beendet)
        finally:
            desktop.WEITERGEREICHT = frist

    def test_weitergereichtes_fenster_haelt_die_app_am_leben(self):
        """Läuft schon ein Browser mit dem Profil der App (zum Beispiel das Fenster „beendet“ vom letzten Mal), endet der neu gestartete Prozess
        sofort, obwohl ein Fenster offen ist. Die App darf dann nicht aufhören."""
        fenster = self.Fenster()
        fenster.offen = False
        faden, e, halt, _ = self.starten(fenster)
        faden.join(1.5)
        self.assertTrue(faden.is_alive())
        self.assertEqual(self.anfrage(e["port"], "GET", "/health")[0], 200)
        self.assertEqual(self.anfrage(e["port"], "POST", "/api/desktop/beenden", {})[0], 200)       # die Antwort kommt an, erst danach endet die App
        faden.join(10)
        self.assertFalse(faden.is_alive())

    def test_eigenes_app_fenster(self):
        """Wunsch vom 17.11.2026: eigenes App-Fenster (pywebview) statt Browser. Hier mit einem nachgebauten webview-Modul:
        keine Browser-Wahl, ein zweiter Start holt das Fenster nach vorn, „App beenden“ schließt es."""
        import types
        falsch = types.ModuleType("webview")
        falsch.settings, falsch.fenster, falsch.start_kw = {}, [], {}

        def create_window(titel, url=None, html=None, **kw):
            """Ersatz für webview.create_window: legt ein Schein-Fenster an, merkt, ob der Dienst schon lief, und liefert es."""
            f = types.SimpleNamespace(titel=titel, adresse=url, html=html, zu=False, vorn=0, restore=lambda: None,
                                      dienst_lief=os.path.exists(os.path.join(self.daten, "laeuft.json")))
            f.show, f.destroy = lambda: setattr(f, "vorn", f.vorn + 1), lambda: setattr(f, "zu", True)
            f.load_url = lambda adresse: setattr(f, "adresse", adresse)
            falsch.fenster.append(f)
            return f

        def start(wache, **kw):
            """Ersatz für webview.start: merkt die Argumente und ruft den Wächter auf, bis das Fenster zu ist."""
            falsch.start_kw = kw
            wache()                                                       # blockiert wie das echte start(), bis das Fenster zu ist
        falsch.create_window, falsch.start = create_window, start
        alt = sys.modules.get("webview")
        sys.modules["webview"] = falsch
        self.addCleanup(lambda: sys.modules.pop("webview") if alt is None else sys.modules.__setitem__("webview", alt))
        self.addCleanup(os.environ.pop, "HO_FENSTER", None)
        halt, bereit, e = threading.Event(), threading.Event(), {}
        faden = threading.Thread(target=lambda: e.update(code=desktop.lauf(self.daten, halt=halt, bereit=lambda port, zugang: (setattr(self, "zugang", zugang), e.update(port=port), bereit.set()))), daemon=True)
        faden.start()
        self.assertTrue(bereit.wait(20))
        for _ in range(40):                                               # der Dienst ist bereit, bevor der Wächter die Adresse lädt
            if falsch.fenster and falsch.fenster[0].adresse:
                break
            halt.wait(0.05)
        f = falsch.fenster[0]
        self.assertEqual((f.titel, f.adresse), ("Zeiterfassung", desktop.adresse(e["port"], self.zugang)))
        # Tempo (22.11.2026): Das Fenster entsteht mit der Ladeseite vor dem Dienst; WebView2 startet, während der Dienst hochfährt
        self.assertFalse(f.dienst_lief)
        self.assertEqual(f.html, desktop.LADESEITE)
        self.assertEqual(falsch.start_kw["storage_path"], os.path.join(self.daten, desktop.APP_PROFIL))
        self.assertFalse(falsch.start_kw["private_mode"])
        self.assertFalse(json.loads(self.anfrage(e["port"], "GET", "/api/desktop/browser")[1])["desktop"])     # keine Browser-Wahl
        self.assertEqual(desktop.lauf(self.daten), 0)                    # zweiter Start: kein zweites Fenster, nur nach vorn
        for _ in range(40):
            if f.vorn:
                break
            halt.wait(0.05)
        self.assertEqual((len(falsch.fenster), f.vorn), (1, 1))
        self.assertEqual(self.anfrage(e["port"], "POST", "/api/desktop/beenden", {})[0], 200)
        faden.join(10)
        self.assertFalse(faden.is_alive())
        self.assertTrue(f.zu)
        self.assertEqual(e["code"], 0)

    def test_dienst_scheitert_hinter_der_ladeseite(self):
        """Startet der Dienst hinter der Ladeseite nicht, schließt sich das Fenster und der Fehler kommt aus lauf (kein Fenster, das ewig lädt)."""
        import server
        import types
        falsch = types.ModuleType("webview")
        falsch.settings, falsch.fenster = {}, []

        def create_window(titel, **kw):
            """Ersatz für webview.create_window: legt ein Schein-Fenster an, das sich schließen lässt, und liefert es."""
            f = types.SimpleNamespace(zu=False, load_url=lambda adresse: None)
            f.destroy = lambda: setattr(f, "zu", True)
            falsch.fenster.append(f)
            return f
        falsch.create_window, falsch.start = create_window, lambda wache, **kw: wache()
        alt = sys.modules.get("webview")
        sys.modules["webview"] = falsch
        self.addCleanup(lambda: sys.modules.pop("webview") if alt is None else sys.modules.__setitem__("webview", alt))
        self.addCleanup(os.environ.pop, "HO_FENSTER", None)
        with unittest.mock.patch.object(server, "erstellen", side_effect=OSError("Anschluss belegt")), self.assertRaises(OSError):
            desktop.lauf(self.daten, halt=threading.Event())
        self.assertTrue(falsch.fenster[0].zu)
        self.assertFalse(os.path.exists(os.path.join(self.daten, "laeuft.json")))

    def test_dienst_startet_waehrend_die_anzeige_hochfaehrt(self):
        """Tempo (30.11.2026): Der Dienst startet gleich nach dem Anlegen des Fensters, nicht erst im Wächter. webview.start braucht für
        WebView2 und .NET bis zu Sekunden, bevor der Wächter läuft; laeuft.json steht so schon während dieser Zeit."""
        import types
        falsch = types.ModuleType("webview")
        falsch.settings, gesehen = {}, {}
        laeuft = os.path.join(self.daten, "laeuft.json")
        falsch.create_window = lambda titel, **kw: types.SimpleNamespace(load_url=lambda adresse: None, destroy=lambda: None,
                                                                         restore=lambda: None, show=lambda: None)

        def start(wache, **kw):                                           # „Anzeige fährt hoch“: wartet auf den Dienst, ohne den Wächter
            """Ersatz für webview.start: wartet auf die Laufdatei des Dienstes, ohne den Wächter, und merkt, ob der Dienst vorher lief."""
            for _ in range(200):
                if os.path.exists(laeuft):
                    break
                threading.Event().wait(0.05)
            gesehen["dienst_vor_dem_waechter"] = os.path.exists(laeuft)
            halt.set()
            wache()
        falsch.start = start
        alt = sys.modules.get("webview")
        sys.modules["webview"] = falsch
        self.addCleanup(lambda: sys.modules.pop("webview") if alt is None else sys.modules.__setitem__("webview", alt))
        self.addCleanup(os.environ.pop, "HO_FENSTER", None)
        halt = threading.Event()
        self.assertEqual(desktop.lauf(self.daten, halt=halt), 0)
        self.assertTrue(gesehen["dienst_vor_dem_waechter"])
        self.assertFalse(os.path.exists(laeuft))

    def test_fenster_zu_waehrend_der_dienst_startet(self):
        """Nachprüfung 22.11.2026: Schloss die Person das Fenster, während der Dienst noch startete, räumte lauf zu früh auf; danach schrieb
        der Start laeuft.json mit einem toten Geheimnis. Jetzt wartet das Aufräumen auf den Start, und danach startet keiner mehr."""
        import server
        import types
        falsch = types.ModuleType("webview")
        falsch.settings, waechter = {}, []
        falsch.create_window = lambda titel, **kw: types.SimpleNamespace(load_url=lambda adresse: None, destroy=lambda: None)

        def start(wache, **kw):                                           # das Fenster ist zu, bevor der Wächter fertig ist
            """Ersatz für webview.start: startet den Wächter in einem Faden und kehrt sofort zurück, als wäre das Fenster schon zu."""
            waechter.append(threading.Thread(target=wache, daemon=True))
            waechter[0].start()
        falsch.start = start
        alt = sys.modules.get("webview")
        sys.modules["webview"] = falsch
        self.addCleanup(lambda: sys.modules.pop("webview") if alt is None else sys.modules.__setitem__("webview", alt))
        self.addCleanup(os.environ.pop, "HO_FENSTER", None)
        tor, echt = threading.Event(), server.erstellen
        threading.Timer(0.5, tor.set).start()
        with unittest.mock.patch.object(server, "erstellen", side_effect=lambda *a: (tor.wait(), echt(*a))[1]):
            self.assertEqual(desktop.lauf(self.daten, halt=threading.Event()), 0)
            waechter[0].join(10)
        self.assertFalse(os.path.exists(os.path.join(self.daten, "laeuft.json")))

    def test_gescheitertes_app_fenster_steht_nicht_in_der_laufdatei(self):
        """Prüfung 19.11.2026: Scheitert webview.start und die App fällt auf den Browser zurück, steht in laeuft.json app_fenster: false.
        Sonst hielte ein zweiter Start den Browser für das eigene Fenster und legte nur die Datei „zeigen“ an."""
        import types
        falsch = types.ModuleType("webview")
        falsch.settings = {}
        falsch.create_window = lambda titel, **kw: types.SimpleNamespace()

        def start(wache, **kw):
            """Ersatz für webview.start, der immer mit RuntimeError scheitert."""
            raise RuntimeError("Anzeige kaputt")
        falsch.start = start
        alt = sys.modules.get("webview")
        sys.modules["webview"] = falsch
        self.addCleanup(lambda: sys.modules.pop("webview") if alt is None else sys.modules.__setitem__("webview", alt))
        self.addCleanup(os.environ.pop, "HO_FENSTER", None)
        browser = threading.Event()
        with unittest.mock.patch.object(desktop, "browser_wahl", return_value="standard"),                 unittest.mock.patch.object(desktop.webbrowser, "open", side_effect=lambda adresse: browser.set()):
            halt, e = threading.Event(), {}
            faden = threading.Thread(target=lambda: e.update(code=desktop.lauf(self.daten, halt=halt)), daemon=True)
            faden.start()
            try:
                self.assertTrue(browser.wait(20))                            # Rückfall auf den Browser
                with open(os.path.join(self.daten, "laeuft.json"), encoding="utf-8") as f:
                    self.assertIs(json.load(f)["app_fenster"], False)
            finally:
                halt.set()                                                   # auch bei rotem Test: Sperre frei, bevor der Temp-Ordner weg ist
                faden.join(10)
        self.assertFalse(faden.is_alive())
        self.assertEqual(e["code"], 0)

    def test_app_beenden_schliesst_das_fenster(self):
        fenster = self.Fenster()
        faden, e, halt, _ = self.starten(fenster)
        self.assertEqual(self.anfrage(e["port"], "POST", "/api/desktop/beenden", {})[0], 200)
        faden.join(10)
        self.assertFalse(faden.is_alive())
        self.assertTrue(fenster.beendet)

    def test_datenordner_schuetzen_randfaelle(self):
        """Prüfung 18.11.2026: Fehlende Zwischenordner entstehen, ein vorhandener Ordner behält seinen Inhalt. Liegt an der Stelle eine Datei,
        bricht der Start mit einem Fehler ab, statt die Datei zu ersetzen."""
        tief = os.path.join(self.daten, "a", "b")
        desktop.ordner_schuetzen(tief)
        self.assertTrue(os.path.isdir(tief))
        with open(os.path.join(tief, "zeiterfassung.db"), "wb") as f:
            f.write(b"bleibt")
        desktop.ordner_schuetzen(tief)
        with open(os.path.join(tief, "zeiterfassung.db"), "rb") as f:
            self.assertEqual(f.read(), b"bleibt")
        datei = os.path.join(self.t.name, "keine-mappe")
        with open(datei, "wb") as f:
            f.write(b"inhalt")
        with self.assertRaises(FileExistsError):
            desktop.ordner_schuetzen(datei)
        with open(datei, "rb") as f:
            self.assertEqual(f.read(), b"inhalt")


class Server(Grundlage):
    """Was der Server ohne Starter tut; gilt auf jedem System, auch für den Server im Container."""
    def test_beenden_gibt_es_nur_am_desktop(self):
        httpd, db = server.erstellen(self.daten, 0)
        threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        try:
            port = httpd.server_address[1]
            self.assertEqual(self.anfrage(port, "POST", "/api/desktop/beenden", {})[0], 404)
            os.environ["HO_PLATTFORM"] = "desktop"
            self.assertEqual(self.anfrage(port, "POST", "/api/desktop/beenden", {})[0], 404)      # ohne Starter gibt es nichts zu beenden
            self.assertEqual(json.loads(self.anfrage(port, "GET", "/api/version")[1])["plattform"], "desktop")
        finally:
            httpd.shutdown()
            httpd.server_close()

    def test_oberflaeche(self):
        text = webtext.lesen("app.js")
        self.assertIn('if (d.plattform === "desktop" && !d.fern) beendenKnopf();', text)
        self.assertIn("App beenden", text)


@unittest.skipUnless(os.name == "nt", "Die Markierung aus dem Internet gibt es nur unter Windows (NTFS)")
class MarkierungAusDemInternet(unittest.TestCase):
    """Entpackte Dateien aus einer geladenen Zip tragen den Stream Zone.Identifier; .NET lädt solche Assemblys nicht (kein App-Fenster)."""
    def setUp(self):
        """Programmordner mit markierter DLL in einem Unterordner und markierter Datei außerhalb."""
        self.t = tempfile.TemporaryDirectory()
        self.programm = os.path.join(self.t.name, "_internal")
        os.makedirs(os.path.join(self.programm, "pythonnet", "runtime"))
        self.dll = os.path.join(self.programm, "pythonnet", "runtime", "Python.Runtime.dll")
        self.fremd = os.path.join(self.t.name, "fremd.txt")
        for pfad in (self.dll, self.fremd):
            with open(pfad, "wb") as f:
                f.write(b"x")
            with open(pfad + desktop.MARKIERUNG, "w") as f:
                f.write("[ZoneTransfer]\nZoneId=3\n")

    def tearDown(self):
        """Temp-Ordner weg."""
        self.t.cleanup()

    def test_entfernt_markierung_nur_im_programmordner(self):
        self.assertEqual(desktop.markierung_entfernen(self.programm), 1)
        self.assertFalse(os.path.exists(self.dll + desktop.MARKIERUNG))
        self.assertTrue(os.path.exists(self.dll))
        self.assertTrue(os.path.exists(self.fremd + desktop.MARKIERUNG))      # außerhalb bleibt alles, wie es ist
        self.assertEqual(desktop.markierung_entfernen(self.programm), 0)      # zweiter Start: nichts mehr zu tun

    def test_fehler_still_und_einmal_gemeldet(self):
        with unittest.mock.patch.object(desktop.os, "remove", side_effect=PermissionError("schreibgeschützt")), \
                unittest.mock.patch("builtins.print") as meldung:
            os.makedirs(os.path.join(self.programm, "webview", "lib"))
            zweite = os.path.join(self.programm, "webview", "lib", "a.dll")
            with open(zweite, "wb") as f:
                f.write(b"x")
            with open(zweite + desktop.MARKIERUNG, "w") as f:
                f.write("ZoneId=3")
            self.assertEqual(desktop.markierung_entfernen(self.programm), 0)
        self.assertEqual(meldung.call_count, 1)
        self.assertIn("Zulassen", meldung.call_args[0][0])

    def test_nur_in_der_gebauten_fassung(self):
        with unittest.mock.patch.object(desktop, "markierung_entfernen") as entfernen:
            desktop.eigene_markierung_entfernen()
            entfernen.assert_not_called()
            with unittest.mock.patch.object(desktop.sys, "frozen", True, create=True), \
                    unittest.mock.patch.object(desktop.sys, "_MEIPASS", self.programm, create=True):
                desktop.eigene_markierung_entfernen()
            entfernen.assert_called_once_with(self.programm)

    def test_hilfe_nennt_notweg(self):
        """Seit 23.11.2026 (Hilfe kurz) steht der Notweg im Wiki; die Hilfe verlinkt den Abschnitt zum Update, die README der Windows-App nennt ihn selbst."""
        self.assertIn('update: "Bedienung-Daten-und-Sync#neue-version-installieren-windows-und-android"', webtext.lesen("seiten/hilfe.js"))


def falsches_webview(**teile):
    """Ein Ersatz-Modul „webview“ mit den übergebenen Teilen (create_window, start); settings leer."""
    import types
    modul = types.ModuleType("webview")
    modul.settings = {}
    for name, wert in teile.items():
        setattr(modul, name, wert)
    return modul


@unittest.skipUnless(os.name == "nt", "Die Desktop-Fassung gibt es nur für Windows")
class HuellenFunde(Grundlage):
    """Debugging 08.12.2026, Hüllen (Funde 2, 3, 4, 5, 14): Start und Beenden der Windows-App."""

    def webview_setzen(self, modul):
        """Setzt das Ersatz-Modul für diesen Test."""
        alt = sys.modules.get("webview")
        sys.modules["webview"] = modul
        self.addCleanup(lambda: sys.modules.pop("webview") if alt is None else sys.modules.__setitem__("webview", alt))
        self.addCleanup(os.environ.pop, "HO_FENSTER", None)

    def test_fund2_waechter_haelt_den_browser_weg_nicht_an(self):
        """Scheitert webview.start nach dem Start des Wächters, öffnet lauf den Browser; der Wächter darf danach halt nicht setzen."""
        import types
        faeden = []

        def load_url(adresse):
            """Wie pywebview ohne Fenster: wartet und meldet dann einen Fehler."""
            threading.Event().wait(0.3)
            raise RuntimeError("Fenster nie gezeigt")

        def start(wache, **kw):
            """Startet den Wächter wie pywebview und scheitert dann an der Fensteranlage."""
            faden = threading.Thread(target=wache, daemon=True)
            faden.start()
            faeden.append(faden)
            raise RuntimeError("Fensteranlage gescheitert")
        self.webview_setzen(falsches_webview(create_window=lambda titel, **kw: types.SimpleNamespace(load_url=load_url, destroy=lambda: None),
                                             start=start))
        halt = threading.Event()
        self.assertFalse(desktop.app_fenster(lambda: "http://127.0.0.1:1/", self.t.name, halt))
        faeden[0].join(5)
        self.assertFalse(faeden[0].is_alive())
        self.assertFalse(halt.is_set())

    def test_fund3_startfehler_im_fenster_sichtbar(self):
        """Startet der Dienst nicht, zeigt das App-Fenster einen festen Text (ohne Details) und bleibt offen, bis die Person es schließt."""
        import types
        geladen, offen_beim_laden = [], []
        halt = threading.Event()

        def load_html(html):
            """Merkt den Text und ob das Fenster da noch offen war."""
            geladen.append(html)
            offen_beim_laden.append(not halt.is_set())
        fenster = types.SimpleNamespace(load_url=lambda adresse: None, load_html=load_html, destroy=lambda: None, restore=lambda: None, show=lambda: None)

        def start(wache, **kw):
            """Wächter im Faden; die Person schließt das Fenster, sobald der Fehlertext steht."""
            threading.Thread(target=wache, daemon=True).start()
            for _ in range(100):
                if geladen:
                    break
                threading.Event().wait(0.05)
        self.webview_setzen(falsches_webview(create_window=lambda titel, **kw: fenster, start=start))
        with unittest.mock.patch.object(server, "erstellen", side_effect=OSError("INTERN Anschluss belegt")), \
                unittest.mock.patch.object(desktop, "startfehler_zeigen") as meldung, self.assertRaises(OSError):
            desktop.lauf(self.daten, halt=halt)
        self.assertEqual(geladen, [desktop.STARTFEHLER_SEITE])
        self.assertEqual(offen_beim_laden, [True])
        self.assertNotIn("INTERN", geladen[0])
        meldung.assert_not_called()

    def test_fund3_startfehler_sonst_als_meldung(self):
        """Ohne Fenster (Browser-Weg, Datenordner nicht beschreibbar): eine feste Meldung von Windows, einmal; der Traceback geht nur ins Protokoll,
        main endet mit 1 statt mit der Ausnahme (sonst zeigte die exe ohne Konsole einen zweiten Dialog mit internen Pfaden)."""
        protokoll = io.StringIO()
        with unittest.mock.patch.object(desktop, "lauf", side_effect=OSError("INTERN")), unittest.mock.patch.object(desktop, "datenordner", return_value=self.daten), \
                unittest.mock.patch.object(desktop, "startfehler_zeigen") as meldung, unittest.mock.patch.object(desktop.sys, "stderr", protokoll):
            self.assertEqual(desktop.main([]), 1)
        meldung.assert_called_once_with()
        self.assertIn("OSError", protokoll.getvalue())
        self.assertNotIn("INTERN", protokoll.getvalue())             # S9: Meldungstext nur mit HO_DEBUG (protokoll.fehler_text)
        fehler = OSError("schon im Fenster gezeigt")
        fehler.gezeigt = True
        with unittest.mock.patch.object(desktop, "lauf", side_effect=fehler), unittest.mock.patch.object(desktop, "datenordner", return_value=self.daten), \
                unittest.mock.patch.object(desktop, "startfehler_zeigen") as meldung, unittest.mock.patch.object(desktop.sys, "stderr", None):
            self.assertEqual(desktop.main([]), 1)                   # vor dem Protokoll (Datenordner nicht beschreibbar): kein stderr, trotzdem kein Absturz
        meldung.assert_not_called()
        self.assertNotIn("{", desktop.STARTFEHLER)

    def test_s9_fenster_meldungen_nur_mit_art(self):
        """S9: Scheitert das App-Fenster, nennt das Protokoll nur die Art des Fehlers, nie seinen Text (kann Pfade enthalten)."""
        with open(desktop.__file__, encoding="utf-8") as f:
            self.assertNotIn("{e}", f.read())
        echt = __import__

        def laden(name, *args, **kwargs):
            """Import wie sonst, nur webview scheitert mit einem Text, der nicht ins Protokoll darf."""
            if name == "webview":
                raise ImportError("INTERN-PFAD")
            return echt(name, *args, **kwargs)
        with unittest.mock.patch("builtins.__import__", side_effect=laden), unittest.mock.patch("sys.stdout", new_callable=io.StringIO) as aus:
            self.assertFalse(desktop.app_fenster_da())
        self.assertIn("ImportError", aus.getvalue())
        self.assertNotIn("INTERN-PFAD", aus.getvalue())

    def test_fund4_zweiter_start_leert_das_protokoll_nicht(self):
        os.makedirs(self.daten)
        with open(os.path.join(self.daten, desktop.PROTOKOLL), "w", encoding="utf-8") as f:
            f.write("Spur der laufenden App\n")
        erste = desktop.Sperre(self.daten)
        self.assertTrue(erste.bekommen())
        try:
            with unittest.mock.patch.object(sys, "stdout", None), unittest.mock.patch.object(sys, "stderr", None):
                desktop.lauf(self.daten, lambda *a: None)
        finally:
            erste.freigeben()
        with open(os.path.join(self.daten, desktop.PROTOKOLL), encoding="utf-8") as f:
            self.assertEqual(f.read(), "Spur der laufenden App\n")

    def test_fund5_zweiter_start_in_den_ersten_sekunden(self):
        """Sperre belegt, laeuft.json fehlt noch: trotzdem „zeigen“ anlegen, das erste Fenster holt sich nach vorn."""
        os.makedirs(self.daten)
        erste = desktop.Sperre(self.daten)
        self.assertTrue(erste.bekommen())
        try:
            self.assertEqual(desktop.lauf(self.daten, lambda *a: None), 0)
        finally:
            erste.freigeben()
        self.assertTrue(os.path.exists(os.path.join(self.daten, desktop.ZEIGEN)))

    def test_fund14_tagessicherung_haelt_den_start_nicht_auf(self):
        """Die Tagessicherung läuft nach dem Start des Dienstes im Hintergrund: Die Seite kommt, auch wenn das Kopieren dauert."""
        frei, bereit, gesichert = threading.Event(), threading.Event(), threading.Event()

        def langsam(db, daten):
            """Tagessicherung, die erst nach dem Start fertig wird."""
            frei.wait(10)
            gesichert.set()
        halt = threading.Event()
        with unittest.mock.patch.object(server, "tagessicherung", langsam):
            faden = threading.Thread(target=desktop.lauf, args=(self.daten, lambda *a: None, halt, lambda port, zugang: bereit.set()), daemon=True)
            faden.start()
            self.assertTrue(bereit.wait(5))
            self.assertFalse(gesichert.is_set())
            frei.set()
            self.assertTrue(gesichert.wait(5))
            halt.set()
            faden.join(10)


@unittest.skipUnless(os.name == "nt", "Die Desktop-Fassung gibt es nur für Windows")
class JetztInstallieren(Grundlage):
    """Selbst-Update: POST /api/update/installieren beendet die laufende App, danach startet lauf das Hilfsprogramm (tausch_starten)."""

    def test_route_beendet_und_tauscht(self):
        from daten import update
        app = os.path.join(self.t.name, "Programme", "Zeiterfassung")
        os.makedirs(app)
        getauscht, bereit, halt, ergebnis = [], threading.Event(), threading.Event(), {}
        with unittest.mock.patch.object(update, "app_ordner", return_value=app),                 unittest.mock.patch.object(update, "bereit", return_value={"version": "20990101.0000"}),                 unittest.mock.patch.object(desktop, "tausch_starten", lambda daten, ordner, starten: getauscht.append((daten, ordner)) or True):
            def los():
                """Startet die App im Browser-Weg und merkt die Rückgabe."""
                ergebnis["code"] = desktop.lauf(self.daten, lambda *a: None, halt, lambda port, zugang: (setattr(self, "zugang", zugang), ergebnis.update(port=port), bereit.set()))
            faden = threading.Thread(target=los, daemon=True)
            faden.start()
            self.assertTrue(bereit.wait(20))
            s, _ = self.anfrage(ergebnis["port"], "POST", "/api/update/installieren", {})
            self.assertEqual(s, 200)
            faden.join(10)
        self.assertFalse(faden.is_alive())
        self.assertEqual((ergebnis["code"], getauscht), (0, [(self.daten, app)]))


class Aufraeumen(Grundlage):
    """Das Ende von lauf (desktop._aufraeumen): Dienst beenden, laeuft.json löschen, Sperre freigeben, danach bei Bedarf installieren, in dieser Folge."""

    class Dienst:
        """Ersatz für den httpd: merkt die Aufrufe in einer gemeinsamen Liste."""
        def __init__(self, folge):
            """folge: Liste aller Aufrufe in Reihenfolge."""
            self.folge = folge

        def shutdown(self):
            """Wie httpd.shutdown."""
            self.folge.append("shutdown")

        def server_close(self):
            """Wie httpd.server_close."""
            self.folge.append("server_close")

    class Sperre:
        """Ersatz für desktop.Sperre: merkt das Freigeben."""
        def __init__(self, folge):
            """folge: Liste aller Aufrufe in Reihenfolge."""
            self.folge = folge

        def freigeben(self):
            """Wie Sperre.freigeben."""
            self.folge.append("freigeben")

    def aufraeumen(self, dienst_felder: dict, laeuft_da: bool = True):
        """_aufraeumen mit Ersatzteilen ausführen. -> (Folge der Aufrufe, dienst)"""
        os.makedirs(self.daten)
        if laeuft_da:
            open(os.path.join(self.daten, desktop.LAEUFT), "w").close()
        folge = []
        dienst = {k: (self.Dienst(folge) if k == "httpd" else v) for k, v in dienst_felder.items()}
        with unittest.mock.patch.object(desktop, "jetzt_installieren", lambda daten, app: folge.append(("installieren", daten, app))):
            desktop._aufraeumen(self.daten, "APP", dienst, threading.Lock(), self.Sperre(folge))
        return folge, dienst

    def test_laufender_dienst_wird_beendet_und_alles_freigegeben(self):
        folge, dienst = self.aufraeumen({"httpd": None, "port": 1234})
        self.assertEqual(folge, ["shutdown", "server_close", "freigeben"])
        self.assertTrue(dienst["ende"])
        self.assertFalse(os.path.exists(os.path.join(self.daten, desktop.LAEUFT)))

    def test_nicht_gestarteter_dienst_wird_nur_geschlossen(self):
        folge, _ = self.aufraeumen({"httpd": None})
        self.assertEqual(folge, ["server_close", "freigeben"])

    def test_ohne_dienst_und_ohne_laufdatei_nur_freigeben(self):
        folge, dienst = self.aufraeumen({}, laeuft_da=False)
        self.assertEqual((folge, dienst), (["freigeben"], {"ende": True}))


class NurWindows(unittest.TestCase):
    """Der Starter auf einem anderen System als Windows."""
    def test_start_auf_anderem_system_endet_mit_meldung(self):
        """Wer desktop.py außerhalb von Windows startet, bekommt eine kurze Meldung statt eines Absturzes, und es entsteht kein Datenordner.
        Eigener Prozess, damit das vorgetäuschte System nicht die Fäden anderer Tests trifft; os.name erst nach dem Import umstellen,
        sonst laden ctypes und Co. unter Windows den falschen Zweig."""
        app = os.path.dirname(os.path.abspath(desktop.__file__))
        kind = f"import os, runpy, desktop; os.name = 'posix'; runpy.run_path({desktop.__file__!r}, run_name='__main__')"
        with tempfile.TemporaryDirectory() as t:
            umgebung = {**os.environ, "HO_DATEN": t, "PYTHONPATH": app, "PYTHONIOENCODING": "utf-8"}
            ende = subprocess.run([sys.executable, "-c", kind], env=umgebung, capture_output=True, encoding="utf-8", timeout=60)
            self.assertEqual((ende.returncode, ende.stderr.strip(), os.listdir(t)), (1, desktop.NUR_WINDOWS, []))

if __name__ == "__main__":
    unittest.main()
