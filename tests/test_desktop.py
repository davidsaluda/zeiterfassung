# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Starter der portablen Desktop-Fassung (desktop.py): Datenordner, nur eine laufende App, lokaler Dienst, Fenster, Beenden."""
import http.client
import io
import json
import os
import re
import socket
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
from tests.vorlage import SERVER_TAKT, eigener_desktop_anschluss  # noqa: E402


class Grundlage(unittest.TestCase):
    """Gemeinsamer Rahmen: eigener Datenordner im Temp-Ordner, HO_PLATTFORM und Einstellungen danach wie vorher."""
    def setUp(self):
        """Leeren Temp-Ordner anlegen und HO_PLATTFORM merken; ein eigener freier Port statt DESKTOP_ANSCHLUSS (parallele Läufe)."""
        self.t = tempfile.TemporaryDirectory()
        self.daten = os.path.join(self.t.name, "daten")
        self.alt = os.environ.get("HO_PLATTFORM")
        eigener_desktop_anschluss(self, desktop)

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
        self.assertEqual(len(geoeffnet), 1)
        self.assertRegex(geoeffnet[0], rf"^http://127\.0\.0\.1:{port}/\?z=[0-9a-f]+\.[0-9a-f]{{32}}\.[0-9a-f]{{64}}$")   # Einmal-Token, nie das Geheimnis
        self.assertNotIn(self.zugang, geoeffnet[0])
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
        self.assertEqual(len(zweites), 1)
        self.assertTrue(zweites[0].startswith(f"http://127.0.0.1:{port}/?z=") and self.zugang not in zweites[0] and zweites[0] != geoeffnet[0])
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
        self.assertEqual(f.titel, "Zeiterfassung")
        self.assertTrue(f.adresse.startswith(f"http://127.0.0.1:{e['port']}/?z=") and self.zugang not in f.adresse)   # Einmal-Token statt Geheimnis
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

    def beenden(self, faden, halt):
        """Beendet eine mit starten() gestartete App und wartet auf ihr Ende."""
        halt.set()
        faden.join(10)
        self.assertFalse(faden.is_alive())

    def test_neustart_behaelt_den_ursprung(self):
        """N2 (Auftrag 12.12.2026): „Zu tun“ › „Ausblenden“ › „Nicht mehr zeigen“ merkt sich die Oberfläche im Speicher des Fensters (localStorage), und der gilt
        je Ursprung samt Port. Mit einem freien Port je Start war er nach jedem Neustart leer, der Hinweis kam wieder. Derselbe Datenordner bekommt
        darum beim nächsten Start denselben Port."""
        faden, e, halt, geoeffnet = self.starten()
        erster = e["port"]
        self.beenden(faden, halt)
        faden, e, halt, wieder = self.starten()
        self.beenden(faden, halt)
        self.assertEqual(e["port"], erster)
        self.assertEqual(wieder[0].split("/?")[0], geoeffnet[0].split("/?")[0])        # gleicher Ursprung, nur das Geheimnis ist neu

    def test_belegter_anschluss_weicht_nur_einmal_aus(self):
        """Ist der gemerkte Port belegt (anderes Programm), startet die App auf einem freien, merkt sich aber weiter den alten: Der nächste
        Start kehrt zu ihm und damit zu den Merkern der Person zurück."""
        faden, e, halt, _ = self.starten()
        erster = e["port"]
        self.beenden(faden, halt)
        with socket.socket() as fremd:
            fremd.bind(("127.0.0.1", erster))
            fremd.listen()
            faden, e, halt, _ = self.starten()
            self.beenden(faden, halt)
        self.assertNotEqual(e["port"], erster)
        self.assertEqual(desktop.anschluss_lesen(self.daten), erster)

    def test_zwei_datenordner_zugleich_zwei_anschluesse(self):
        """Zwei Apps mit verschiedenen Datenordnern (zwei Personen am Rechner) laufen zugleich: Die zweite teilt sich den Port nie mit der ersten
        (unter Windows kein SO_REUSEADDR), sie weicht aus und merkt sich ihren."""
        erste = self.starten()
        try:
            self.daten = os.path.join(self.t.name, "zweite")
            zweite = self.starten()
            self.beenden(zweite[0], zweite[2])
        finally:
            self.beenden(erste[0], erste[2])
        self.assertNotEqual(zweite[1]["port"], erste[1]["port"])
        self.assertEqual(desktop.anschluss_lesen(self.daten), zweite[1]["port"])

    def test_anschluss_nicht_schreibbar(self):
        """Scheitert das Merken des Ports (OSError), startet der Dienst trotzdem; gemerkt wird beim nächsten Start."""
        import types
        os.makedirs(self.daten)
        dienst = types.SimpleNamespace(server_address=("127.0.0.1", 8796))
        server = types.SimpleNamespace(erstellen=lambda *a: (dienst, "db"))
        with unittest.mock.patch("builtins.open", side_effect=OSError("voll")):
            self.assertEqual(desktop._dienst_erstellen(server, self.daten, "geheim"), (dienst, "db"))
        self.assertFalse(os.path.exists(os.path.join(self.daten, desktop.ANSCHLUSS)))

    def test_ausweichen_oeffnet_die_datenbank_einmal(self):
        """Ist der gemerkte Port belegt, öffnet der Start die Datenbank nur einmal und bindet nur neu (die erste bliebe sonst offen). Ein anderer
        Fehler beim Öffnen (etwa Rechte) läuft nicht ein zweites Mal."""
        os.makedirs(self.daten)
        with socket.socket() as fremd:
            fremd.bind(("127.0.0.1", 0))
            fremd.listen()
            belegt = fremd.getsockname()[1]
            with open(os.path.join(self.daten, desktop.ANSCHLUSS), "w", encoding="ascii") as f:
                f.write(str(belegt))
            with unittest.mock.patch.object(server, "Db", wraps=server.Db) as db_klasse:
                httpd, _ = desktop._dienst_erstellen(server, self.daten, "geheim")
            try:
                self.assertEqual(db_klasse.call_count, 1)
                self.assertNotEqual(httpd.server_address[1], belegt)
                self.assertEqual(httpd.server_address[0], "127.0.0.1")
            finally:
                httpd.server_close()
        with unittest.mock.patch.object(server, "handler_erstellen", side_effect=PermissionError("Rechte")) as handler, \
                self.assertRaises(PermissionError):
            desktop._dienst_erstellen(server, self.daten, "geheim")
        self.assertEqual(handler.call_count, 1)

    def test_gemerkter_anschluss_unsinn(self):
        """Fehlt die Datei oder steht Unsinn darin (kein Port über 1023, ein Port der Freigaben), gilt der feste Port der Desktop-Fassung, nie 8793/8794 (Freigaben)."""
        os.makedirs(self.daten)
        self.assertEqual(desktop.anschluss_lesen(self.daten), desktop.DESKTOP_ANSCHLUSS)
        self.assertNotIn(desktop.DESKTOP_ANSCHLUSS, (8793, 8794, 8795))
        for inhalt in ("", "abc", "80", "70000", "-1", "8793", "8794"):
            with open(os.path.join(self.daten, desktop.ANSCHLUSS), "w", encoding="ascii") as f:
                f.write(inhalt)
            self.assertEqual(desktop.anschluss_lesen(self.daten), desktop.DESKTOP_ANSCHLUSS, inhalt)
        self.assertIn(desktop.ANSCHLUSS, desktop.APP_NAMEN)                   # gehört der App: zieht beim Umzug des Datenordners mit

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

    def test_text_nur_in_eingaben_markierbar(self):
        """Statt pywebview (text_select=False hängt einen <style>-Block an, den die CSP sperrt) setzt die eigene CSS im Desktop-Fenster
        Text unmarkierbar und den Pfeil; Eingabefelder bleiben markierbar. Der Schalter data-plattform kommt nur am Desktop ohne fern."""
        self.assertIn('document.documentElement.dataset.plattform = "desktop"', webtext.block(webtext.lesen("app.js"), "function beendenKnopf("))
        css = webtext.ohne_kommentare(webtext.lesen("grundlage.css"))
        regel = re.search(r'\[data-plattform="desktop"\] body\{([^}]*)\}', css)
        self.assertIsNotNone(regel)
        self.assertIn("user-select:none", regel.group(1))
        self.assertIn("-webkit-user-select:none", regel.group(1))
        self.assertIn("cursor:default", regel.group(1))
        eingaben = re.search(r'\[data-plattform="desktop"\] :is\(input,textarea,select,\[contenteditable\]\)\{([^}]*)\}', css)
        self.assertIsNotNone(eingaben)
        self.assertIn("user-select:text", eingaben.group(1))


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


class Fenstergroesse(unittest.TestCase):
    """N9 (Auftrag 12.12.2026): Das App-Fenster öffnet so breit, dass die Übersicht die Kennzahlen (Heute, Woche, Gleitzeit) zu dritt nebeneinander zeigt,
    nie größer als die Arbeitsfläche (ohne Taskleiste), in logischen Pixeln wie pywebview."""
    CSS = os.path.join(os.path.dirname(os.path.abspath(desktop.__file__)), "web", "seiten", "start.css")

    def test_breite_folgt_der_stufe_im_css(self):
        """Die Stufe für drei Kacheln steht in start.css (Container „uebersicht“, --start-kennzahlen:3); ändert sie sich, muss die Startbreite folgen."""
        with open(self.CSS, encoding="utf-8") as f:
            css = f.read()
        stufe = re.search(r"@container uebersicht \(min-width:(\d+)px\)\{\.dash>\*\{[^}]*--start-kennzahlen:3", css)
        self.assertIsNotNone(stufe)
        self.assertEqual(desktop.UEBERSICHT_DREI_KACHELN, int(stufe.group(1)))
        self.assertEqual(desktop.FENSTER_BREITE, desktop.UEBERSICHT_DREI_KACHELN + desktop.NEBEN_DER_UEBERSICHT + desktop.FENSTER_RAHMEN
                         + desktop.SPIELRAUM)
        self.assertGreater(desktop.FENSTER_BREITE, desktop.BISHERIGE_VORGABE[0])     # breiter als die bisherige Vorgabe (zwei Kacheln)

    def test_groesse_je_bildschirm(self):
        """Großer Bildschirm: die Vorgabe in der Mitte der Arbeitsfläche; kleiner: höchstens die Arbeitsfläche."""
        b, h = desktop.FENSTER_BREITE, desktop.FENSTER_HOEHE
        self.assertEqual(desktop.startgroesse((0, 0, 2560, 1400), 1.0), ((2560 - b) // 2, (1400 - h) // 2, b, h))
        self.assertEqual(desktop.startgroesse((0, 0, 1366, 728), 1.0), ((1366 - b) // 2, 0, b, 728))      # Laptop: Höhe bis zur Taskleiste
        self.assertEqual(desktop.startgroesse((0, 0, 1024, 720), 1.0), (0, 0, 1024, 720))                 # schmaler als die Vorgabe: ganze Arbeitsfläche
        self.assertEqual(desktop.startgroesse((60, 48, 1860, 1032), 1.0)[:2], (60 + (1860 - b) // 2, 48 + (1032 - h) // 2))   # Taskleiste links/oben

    def test_skalierung(self):
        """Physische Pixel der Arbeitsfläche werden logische (skala = DPI / 96), abgerundet: nie größer als die Fläche."""
        b = desktop.FENSTER_BREITE
        self.assertEqual(desktop.startgroesse((0, 0, 1920, 1032), 1.5), ((1280 - b) // 2, 0, b, 688))            # 150 %
        self.assertEqual(desktop.startgroesse((0, 0, 3840, 2080), 2.0)[2:], (b, desktop.FENSTER_HOEHE))           # 4K, 200 %
        self.assertEqual(desktop.startgroesse((0, 0, 1366, 728), 1.25), (0, 0, 1092, 582))                         # 125 %

    def test_gespeicherte_groesse(self):
        """Die von der Person gezogene Größe bleibt, außer sie ist kleiner als die bisherige Vorgabe (1180 × 860) oder Unsinn;
        größer als die Arbeitsfläche wird sie begrenzt."""
        flaeche, b, h = (0, 0, 1920, 1040), desktop.FENSTER_BREITE, desktop.FENSTER_HOEHE
        self.assertEqual(desktop.startgroesse(flaeche, 1.0, (1500, 1000))[2:], (1500, 1000))
        self.assertEqual(desktop.startgroesse(flaeche, 1.0, desktop.BISHERIGE_VORGABE)[2:], desktop.BISHERIGE_VORGABE)
        for kleiner in ((1000, 700), (1500, 800), (900, 1000), (0, 0), (-5, 900)):
            self.assertEqual(desktop.startgroesse(flaeche, 1.0, kleiner)[2:], (b, h), kleiner)
        self.assertEqual(desktop.startgroesse(flaeche, 1.0, (2500, 1400)), (0, 0, 1920, 1040))

    def test_gespeicherte_groesse_auf_kleinem_bildschirm(self):
        """Ist die Arbeitsfläche kleiner als die bisherige Vorgabe (1366 × 768 bei 100 %, 1920 × 1080 bei 150 %), bleibt eine gezogene Größe, die
        sie je Achse ausfüllt; verglichen wird je Achse mit dem kleineren Wert aus Vorgabe und Arbeitsfläche."""
        self.assertEqual(desktop.startgroesse((0, 0, 1366, 728), 1.0, (1300, 728))[2:], (1300, 728))
        self.assertEqual(desktop.startgroesse((0, 0, 1920, 1032), 1.5, (1200, 688))[2:], (1200, 688))
        self.assertEqual(desktop.startgroesse((0, 0, 1366, 728), 1.0, (1100, 728))[2:], (desktop.FENSTER_BREITE, 728))   # schmaler als die Vorgabe

    def test_groesse_lesen_und_schreiben(self):
        """Die Größe liegt als JSON im Datenordner (gehört der App); fehlt die Datei oder ist sie kaputt: None, kein Fehler."""
        self.assertIn(desktop.FENSTER_GROESSE, desktop.APP_NAMEN)
        with tempfile.TemporaryDirectory() as t:
            self.assertIsNone(desktop.groesse_lesen(t))
            desktop.groesse_schreiben(t, (1300, 900))
            self.assertEqual(desktop.groesse_lesen(t), (1300, 900))
            for kaputt in ('{"breite": "x", ', '[1, 2]', '{"breite": 1300}', '{"breite": true, "hoehe": 900}', '{"breite": 1e9, "hoehe": 900}',
                           '{"breite": 40000, "hoehe": 900}'):
                with open(os.path.join(t, desktop.FENSTER_GROESSE), "w", encoding="utf-8") as f:
                    f.write(kaputt)
                self.assertIsNone(desktop.groesse_lesen(t), kaputt)

    @unittest.skipUnless(os.name == "nt", "Die Arbeitsfläche liest nur Windows")
    def test_arbeitsflaeche_unter_windows(self):
        """Echte Messung: Fläche (links, oben, Breite, Höhe) mit positiver Breite und Höhe, Skala ab 1."""
        flaeche, skala = desktop.arbeitsflaeche()
        self.assertTrue(all(isinstance(x, int) for x in flaeche) and min(flaeche[2:]) > 0, flaeche)
        self.assertGreaterEqual(skala, 1.0)

    def test_app_fenster_merkt_keine_unveraenderte_groesse(self):
        """Meldet pywebview beim Öffnen nur die Startgröße (resized ohne Ziehen), schreibt die App nichts: Gemerkt wird nur, was die Person wählt."""
        with tempfile.TemporaryDirectory() as t:
            self.fenster_oeffnen(t, (desktop.FENSTER_BREITE, 728))
            self.assertIsNone(desktop.groesse_lesen(t))

    def test_app_fenster_merkt_keine_startgroesse_bei_skalierung(self):
        """Bei 125 % und 150 % rechnet pywebview die Startgröße in physische Pixel und zurück (je abgerundet) und meldet etwa 1228 statt 1229:
        Auch das ist keine gewählte Größe."""
        for skala in (1.25, 1.5, 1.75):
            with tempfile.TemporaryDirectory() as t:
                flaeche = ((0, 0, int(1920 * skala), int(1040 * skala)), skala)
                hin_und_zurueck = (int(int(desktop.FENSTER_BREITE * skala) / skala), int(int(desktop.FENSTER_HOEHE * skala) / skala))
                self.fenster_oeffnen(t, hin_und_zurueck, flaeche=flaeche)
                self.assertIsNone(desktop.groesse_lesen(t), skala)

    def test_app_fenster_merkt_nur_normales_fenster(self):
        """Maximiert (größer als die Arbeitsfläche, samt Rahmen) oder minimiert (kleiner als FENSTER_MIN) geschlossen: Es bleibt die zuletzt
        gezogene Größe im normalen Fenster, ohne eine solche wird nichts gemerkt."""
        maximiert, minimiert = (1366 + 16, 728 + 16), (160, 28)               # gemessen mit pywebview 6.2.1 (100 %): Fläche + 16, 160 × 28
        for gemeldet, erwartet in (((1300, 700), (1300, 700)), ((maximiert,), None), ((minimiert,), None), (((1300, 700), maximiert), (1300, 700)),
                                   (((1300, 700), minimiert), (1300, 700)), (((1300, 700), maximiert, (1250, 710)), (1250, 710))):
            gemeldet = gemeldet if isinstance(gemeldet[0], tuple) else (gemeldet,)
            with tempfile.TemporaryDirectory() as t:
                self.fenster_oeffnen(t, *gemeldet)
                self.assertEqual(desktop.groesse_lesen(t), erwartet, gemeldet)

    def test_app_fenster_nimmt_die_groesse_beim_schliessen(self):
        """pywebview ruft jeden resized-Handler in einem eigenen Faden: Eine ältere Größe kann zuletzt ankommen. Gemerkt wird darum die Größe,
        die das Fenster beim Schließen hat (closing läuft gesperrt im Fenster-Faden); ist es da maximiert, die letzte gemeldete normale."""
        for gemeldet, am_ende, erwartet in ((((1250, 710), (1300, 700)), (1250, 710), (1250, 710)),
                                            (((1300, 700),), (1366 + 16, 728 + 16), (1300, 700)),
                                            ((), (desktop.FENSTER_BREITE, 728), None)):
            with tempfile.TemporaryDirectory() as t:
                self.fenster_oeffnen(t, *gemeldet, am_ende=am_ende)
                self.assertEqual(desktop.groesse_lesen(t), erwartet, (gemeldet, am_ende))

    def test_app_fenster_merkt_die_groesse(self):
        """app_fenster legt das Fenster mit startgroesse an (Mitte der Arbeitsfläche) und merkt die zuletzt gezogene Größe beim Schließen."""
        with tempfile.TemporaryDirectory() as t:
            angelegt = self.fenster_oeffnen(t, (1350, 720))                # im normalen Fenster höchstens die Arbeitsfläche
            self.assertEqual(desktop.groesse_lesen(t), (1350, 720))
        b = desktop.FENSTER_BREITE
        self.assertEqual((angelegt["x"], angelegt["y"], angelegt["width"], angelegt["height"]), ((1366 - b) // 2, 0, b, 728))

    def test_text_markieren_regelt_die_eigene_css(self):
        """text_select=True: Sonst hängt pywebview einen <style>-Block an, den die CSP (style-src 'self') mit einem Konsolen-Fehler sperrt."""
        with tempfile.TemporaryDirectory() as t:
            self.assertIs(self.fenster_oeffnen(t).get("text_select"), True)

    def fenster_oeffnen(self, daten: str, *gezogen: tuple, flaeche=((0, 0, 1366, 728), 1.0), am_ende=None) -> dict:
        """Öffnet app_fenster mit falschem webview auf der Arbeitsfläche flaeche (ab Werk 1366 × 728, 100 %); pywebview meldet resized
        nacheinander mit jeder Größe aus gezogen, danach closing mit der Größe am_ende (None: kein closing). -> Angaben an create_window"""
        import types
        falsch, angelegt = types.ModuleType("webview"), {}
        falsch.settings = {}

        class Ereignis(list):
            """Ersatz für ein Ereignis von pywebview: += meldet an, ausloesen ruft."""
            def __iadd__(self, f):
                """Meldet f an."""
                self.append(f)
                return self

        fenster = types.SimpleNamespace(load_url=lambda a: None, load_html=lambda h: None, destroy=lambda: None, restore=lambda: None,
                                        show=lambda: None, width=0, height=0,
                                        events=types.SimpleNamespace(resized=Ereignis(), closing=Ereignis(), shown=threading.Event()))

        def create_window(titel, **kw):
            """Ersatz für webview.create_window: merkt die Angaben."""
            angelegt.update(kw)
            return fenster

        def start(wache, **kw):
            """Ersatz für webview.start: Die Person zieht das Fenster, dann läuft der Wächter."""
            fenster.events.shown.set()
            for groesse in gezogen:
                for f in fenster.events.resized:
                    f(*groesse)
            wache()
            if am_ende:
                fenster.width, fenster.height = am_ende
                for f in fenster.events.closing:
                    self.assertIsNot(f(), False)                              # False brächte pywebview dazu, das Schließen abzubrechen
        falsch.create_window, falsch.start = create_window, start
        alt = sys.modules.get("webview")
        sys.modules["webview"] = falsch
        self.addCleanup(lambda: sys.modules.pop("webview") if alt is None else sys.modules.__setitem__("webview", alt))
        halt = threading.Event()
        halt.set()                                                            # der Wächter endet gleich nach dem Laden
        with unittest.mock.patch.object(desktop, "arbeitsflaeche", return_value=flaeche):
            self.assertTrue(desktop.app_fenster(lambda: "http://127.0.0.1:1/", daten, halt))
        return angelegt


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
