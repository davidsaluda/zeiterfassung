# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zu N2 und N9 der Windows-App (Auftrag 12.12.2026, Plan D3, D5), unabhängig vom Bauteam geschrieben.

N2: „Zu tun“ › „Nicht mehr anzeigen“ merkt sich die Oberfläche in localStorage (speicher.s, Schlüssel ho_zutun_aus). localStorage hängt am
Ursprung samt Anschluss; der Dienst der Windows-App bekommt bei jedem Start einen neuen Anschluss (server.erstellen(daten, 0, …)), das
App-Fenster sieht danach einen leeren Speicher. Geprüft wird das Verhalten: Ein zweiter Start im selben Datenordner hat denselben Ursprung,
ein belegter Anschluss hält den Start nicht auf, die Schutzregeln bleiben, gespeicherte Merker bleiben lesbar.

N9: Das Fenster öffnet so breit, dass die Übersicht 3 Kacheln nebeneinander zeigt (Container „uebersicht“ ab der Breite aus start.css), höchstens so
groß wie die Arbeitsfläche, in deren Mitte. Eine gewählte Fenstergröße bleibt, außer sie ist kleiner als die bisherige Vorgabe 1180 × 860.
Die Gruppe StartgroesseRechnung prüft die Rechnung desktop.startgroesse des Bauteams."""
import http.client
import inspect
import json
import os
import re
import socket
import sys
import tempfile
import threading
import types
import unittest

import desktop
from daten import konfig
from tests.vorlage import eigener_desktop_anschluss

WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app", "web")
BISHER = (1180, 860)                     # Vorgabe vor N9 (desktop.app_fenster); kleinere gespeicherte Größen weichen der neuen Vorgabe
MINDEST = (360, 520)                     # min_size des Fensters
# Abstand zwischen innerWidth und Breite von .dash im Design „web“ (Seitenleiste 248, Hülle 16, main 2 × 32). Gemessen 12.12.2026 in WebView2
# (pywebview, 100 %, Edg/158): Fenster 1203 und 1204 px -> innerWidth 1187/1188, .dash 860 px, 3 Kacheln, auch mit Bildlauf (die Rinne der
# Bildlaufleiste, 15 px, geht nicht von .dash ab). Ungerade Breiten verschenken ein Pixel an mod(…, 2px).
RAND_UEBERSICHT = 328
FENSTER_RAHMEN = 16                      # Windows 11: unsichtbarer Rand zum Ziehen, 8 px je Seite, gehört zur Fensterbreite von pywebview
WARTEN_S = 20
FREIGABEN = (8793, 8794)                 # feste Anschlüsse: Ablage-Freigabe, Fern-Freigabe (CLAUDE.md, Grenzen)
SPI_GETWORKAREA = 0x0030


def css_breakpunkt() -> int:
    """Breite des Containers „uebersicht“, ab der die Kennzahlen in 3 Spalten stehen (--start-kennzahlen:3 in seiten/start.css)."""
    with open(os.path.join(WEB, "seiten", "start.css"), encoding="utf-8") as f:
        css = f.read()
    treffer = re.search(r"@container uebersicht \(min-width:(\d+)px\)\{\.dash>\*\{[^}]*--start-kennzahlen:3", css)
    assert treffer, "Breakpunkt der 3 Kacheln in start.css nicht gefunden"
    return int(treffer.group(1))


def bedarf_breite() -> int:
    """Fensterbreite (logische Pixel, wie pywebview sie nimmt), ab der die Übersicht 3 Kacheln nebeneinander zeigt."""
    return css_breakpunkt() + RAND_UEBERSICHT + FENSTER_RAHMEN


def arbeitsflaeche() -> tuple:
    """Arbeitsfläche des Hauptbildschirms ohne Taskleiste in logischen Pixeln -> (links, oben, breite, hoehe).
    Fläche und DPI werden im selben Moment gelesen, so passt die Umrechnung, ob der Prozess DPI-bewusst ist oder nicht."""
    import ctypes
    from ctypes import wintypes
    r = wintypes.RECT()
    ctypes.windll.user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(r), 0)
    skala = ctypes.windll.user32.GetDpiForSystem() / 96
    return tuple(int(v / skala) for v in (r.left, r.top, r.right - r.left, r.bottom - r.top))


def rufen(handler, *werte) -> None:
    """Ruft einen Ereignis-Handler mit so vielen der Werte, wie er Parameter hat (pywebview reicht je nach Fassung das Fenster mit oder nicht)."""
    try:
        zahl = len([p for p in inspect.signature(handler).parameters.values() if p.default is p.empty and p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)])
    except (TypeError, ValueError):
        zahl = len(werte)
    handler(*werte[-zahl:] if zahl else ())


class Ereignis:
    """Ersatz für webview.Event: Handler mit += anmelden, mit ausloesen aufrufen."""
    def __init__(self):
        """Ohne Handler, noch nicht ausgelöst."""
        self.handler, self.gesetzt = [], False

    def __iadd__(self, handler):
        """Meldet einen Handler an."""
        self.handler.append(handler)
        return self

    def __isub__(self, handler):
        """Meldet einen Handler ab."""
        self.handler.remove(handler)
        return self

    def is_set(self) -> bool:
        """Wie webview.Event.is_set: Wurde das Ereignis schon ausgelöst?"""
        return self.gesetzt

    def ausloesen(self, *werte) -> None:
        """Ruft alle Handler; werte sind die Argumente von pywebview (Fenster zuerst)."""
        self.gesetzt = True
        for h in list(self.handler):
            rufen(h, *werte)


class Ereignisse:
    """Ersatz für window.events: jedes Ereignis (closing, closed, resized, moved …) entsteht beim ersten Zugriff."""
    def __getattr__(self, name):
        """Legt das Ereignis name an und gibt es zurück."""
        if name.startswith("__"):
            raise AttributeError(name)
        e = Ereignis()
        setattr(self, name, e)
        return e


class Fenster:
    """Ersatz für webview.Window: merkt Größe, Lage, geladene Adresse; schließen setzt zu und weckt das falsche webview.start."""
    def __init__(self, kw: dict):
        """Größe und Lage aus den Argumenten von create_window (x und y fehlen: pywebview stellt das Fenster selbst in die Mitte)."""
        self.kw, self.events, self.zu = kw, Ereignisse(), threading.Event()
        self.width, self.height = kw.get("width", 800), kw.get("height", 600)
        self.x, self.y = kw.get("x"), kw.get("y")
        self.adresse, self.html = kw.get("url"), kw.get("html")

    def load_url(self, adresse):
        """Merkt die geladene Adresse."""
        self.adresse = adresse

    def load_html(self, html):
        """Merkt die geladene Seite."""
        self.html = html

    def resize(self, breite, hoehe, *_):
        """Ändert die Größe wie pywebview und meldet resized."""
        self.person_zieht(breite, hoehe)

    set_window_size = resize

    def move(self, x, y):
        """Verschiebt das Fenster und meldet moved."""
        self.x, self.y = x, y
        self.events.moved.ausloesen(self, x, y)

    def show(self):
        """Nichts zu tun."""

    def restore(self):
        """Nichts zu tun."""

    def person_zieht(self, breite: int, hoehe: int) -> None:
        """Die Person zieht das Fenster auf breite × hoehe."""
        self.width, self.height = breite, hoehe
        self.events.resized.ausloesen(self, breite, hoehe)

    def destroy(self):
        """Schließt das Fenster einmal (closing, closed); weitere Aufrufe tun nichts."""
        if not self.zu.is_set():
            self.events.closing.ausloesen(self)
            self.events.closed.ausloesen(self)
            self.zu.set()


def falsches_webview() -> types.ModuleType:
    """Ersatz-Modul „webview“: create_window merkt Argumente und Fenster, start lässt den Wächter laufen, bis das Fenster zu ist (wie das echte)."""
    modul = types.ModuleType("webview")
    modul.settings, modul.fenster, modul.start_kw = {}, [], {}
    links, oben, breite, hoehe = arbeitsflaeche()
    modul.screens = [types.SimpleNamespace(x=links, y=oben, width=breite, height=hoehe)]

    def create_window(titel, url=None, html=None, **kw):
        """Legt das Schein-Fenster an."""
        f = Fenster({"url": url, "html": html, **kw})
        modul.fenster.append(f)
        return f

    def start(wache=None, *args, **kw):
        """Startet den Wächter im eigenen Faden und kehrt zurück, wenn das Fenster zu ist."""
        modul.start_kw = kw
        modul.fenster[0].events.shown.ausloesen(modul.fenster[0])
        if wache:
            threading.Thread(target=wache, daemon=True).start()
        modul.fenster[0].zu.wait(60)
    modul.create_window, modul.start = create_window, start
    return modul


@unittest.skipUnless(os.name == "nt", "Die Desktop-Fassung gibt es nur für Windows")
class Grundlage(unittest.TestCase):
    """Eigener Datenordner im Temp-Ordner, falsches webview, Umgebung und Einstellungen danach wie vorher."""
    def setUp(self):
        """Temp-Ordner, falsches webview einsetzen, Umgebung merken."""
        self.t = tempfile.TemporaryDirectory()
        self.daten = os.path.join(self.t.name, "daten")
        alt_modul = sys.modules.get("webview")
        self.addCleanup(lambda: sys.modules.pop("webview", None) if alt_modul is None else sys.modules.__setitem__("webview", alt_modul))
        for name in ("HO_PLATTFORM", "HO_FENSTER"):
            self.addCleanup(lambda n=name, w=os.environ.get(name): os.environ.pop(n, None) if w is None else os.environ.__setitem__(n, w))
        self.addCleanup(konfig.zuruecksetzen)
        self.addCleanup(self.t.cleanup)
        eigener_desktop_anschluss(self, desktop)

    def anfrage(self, port: int, methode: str, pfad: str, daten=None, kopf=None) -> tuple:
        """Anfrage an den Dienst mit Zugangs-Cookie und JSON-Kopf (kopf ersetzt einzelne Köpfe) -> (Status, Text)."""
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        try:
            koepfe = {"Content-Type": "application/json", "Cookie": "ho_zugang=" + self.zugang, **(kopf or {})}
            c.request(methode, pfad, body=json.dumps(daten).encode() if daten is not None else None, headers=koepfe)
            r = c.getresponse()
            return r.status, r.read().decode("utf-8", "replace")
        finally:
            c.close()

    def oeffnen(self) -> dict:
        """Startet die App mit dem falschen webview in einem Faden und wartet, bis das Fenster die App geladen hat.
        -> {"faden", "port", "fenster", "modul"}"""
        modul = falsches_webview()
        sys.modules["webview"] = modul
        bereit, lauf = threading.Event(), {"modul": modul}

        def da(port, zugang):
            """Rückruf von desktop.lauf: Dienst läuft."""
            self.zugang, lauf["port"] = zugang, port
            bereit.set()
        lauf["faden"] = threading.Thread(target=lambda: lauf.update(code=desktop.lauf(self.daten, bereit=da)), daemon=True)
        lauf["faden"].start()
        self.assertTrue(bereit.wait(WARTEN_S), "Dienst nicht bereit")
        for _ in range(WARTEN_S * 10):
            if modul.fenster and modul.fenster[0].adresse:
                break
            bereit.wait(0.1)
        self.assertTrue(modul.fenster, "kein App-Fenster")
        lauf["fenster"] = modul.fenster[0]
        return lauf

    def schliessen(self, lauf: dict) -> None:
        """Die Person schließt das Fenster (X); die App endet."""
        lauf["fenster"].destroy()
        lauf["faden"].join(WARTEN_S)
        self.assertFalse(lauf["faden"].is_alive(), "App endet nicht")

    def einmal(self, groesse: tuple = None) -> dict:
        """Ein Lauf: öffnen, mit groesse die Person das Fenster so ziehen lassen, schließen. -> der Lauf"""
        lauf = self.oeffnen()
        if groesse:
            lauf["fenster"].person_zieht(*groesse)
        self.schliessen(lauf)
        return lauf


class N2UrsprungBleibt(Grundlage):
    """N2: Der Ursprung des App-Fensters (http://127.0.0.1:<Anschluss>) bleibt zwischen Starts gleich, sonst ist localStorage leer."""
    def test_zweiter_start_hat_denselben_ursprung(self):
        """Ursache N2: Mit neuem Anschluss je Start sieht das Fenster einen anderen Ursprung und damit einen leeren localStorage
        (ho_zutun_aus, Farbe, Fehlerprotokoll …). Zwei Starts im selben Datenordner müssen dieselbe Adresse ohne Zugang laden."""
        erster = self.einmal()
        zweiter = self.einmal()
        ursprung = lambda lauf: lauf["fenster"].adresse.split("/?")[0]      # noqa: E731 – ohne den Zugang, der gilt nur je Start
        self.assertEqual(ursprung(erster), ursprung(zweiter))
        self.assertEqual(erster["port"], zweiter["port"])

    def test_belegter_anschluss_haelt_den_start_nicht_auf(self):
        """Belegt ein anderes Programm den gemerkten Anschluss, startet die App trotzdem (auf einem anderen) und antwortet."""
        erster = self.einmal()
        with socket.socket() as fremd:
            fremd.bind(("127.0.0.1", erster["port"]))
            fremd.listen(1)
            zweiter = self.oeffnen()
            self.assertNotEqual(zweiter["port"], erster["port"])
            self.assertEqual(self.anfrage(zweiter["port"], "GET", "/api/zutun")[0], 200)
            self.schliessen(zweiter)

    def test_nach_belegtem_anschluss_kommt_der_alte_ursprung_zurueck(self):
        """Weicht ein Start auf einen anderen Anschluss aus, weil der gemerkte belegt war, kehrt der nächste Start zum alten zurück, sobald er
        frei ist. Sonst wären die Merker der Person (localStorage des alten Ursprungs) nach einem einzigen belegten Start dauerhaft weg."""
        erster = self.einmal()
        with socket.socket() as fremd:
            fremd.bind(("127.0.0.1", erster["port"]))
            fremd.listen(1)
            self.einmal()
        self.assertEqual(self.einmal()["port"], erster["port"])

    def test_anschluss_nicht_der_der_freigaben(self):
        """Der Dienst des Fensters liegt nie auf den festen Anschlüssen der Freigaben (8793 Ablage, 8794 Fern), auch nicht beim zweiten Start."""
        for _ in range(2):
            self.assertNotIn(self.einmal()["port"], FREIGABEN)

    def merker_schreiben(self, inhalt: str) -> None:
        """Schreibt inhalt in die Datei, in der sich die App ihren Anschluss merkt (Name desktop.ANSCHLUSS; fehlt er, wird übersprungen)."""
        name = getattr(desktop, "ANSCHLUSS", None)
        if not isinstance(name, str):
            self.skipTest("kein Anschluss-Merker desktop.ANSCHLUSS")
        os.makedirs(self.daten, exist_ok=True)
        with open(os.path.join(self.daten, name), "w", encoding="utf-8") as f:
            f.write(inhalt)

    def test_unlesbarer_anschluss_merker(self):
        """Unsinn, leere Datei, 0, negative, zu große Zahl oder Fremdzeichen im Merker: Die App startet trotzdem und antwortet."""
        for inhalt in ("", "x", "0", "-1", "70000", "8796\x00", "\u20ac"):
            with self.subTest(inhalt=inhalt):
                self.merker_schreiben(inhalt)
                lauf = self.oeffnen()
                try:
                    self.assertEqual(self.anfrage(lauf["port"], "GET", "/api/zutun")[0], 200)
                finally:
                    self.schliessen(lauf)

    def test_merker_auf_freigabe_anschluss_gilt_nicht(self):
        """Steht im Merker ein Anschluss der Freigaben (8793, 8794), nimmt die App ihn nicht (sonst sperrt das Fenster die Fern-Freigabe aus)."""
        for port in FREIGABEN:
            with self.subTest(port=port):
                self.merker_schreiben(str(port))
                self.assertNotIn(self.einmal()["port"], FREIGABEN)

    def test_dienst_nur_auf_dem_eigenen_rechner(self):
        """Ein fester Anschluss darf den Dienst nicht ins Netz öffnen: nur 127.0.0.1 nimmt Verbindungen an."""
        lauf = self.oeffnen()
        try:
            for adresse in {a[4][0] for a in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)} - {"127.0.0.1"}:
                with socket.socket() as s:
                    s.settimeout(1)
                    self.assertNotEqual(s.connect_ex((adresse, lauf["port"])), 0, "Dienst im Netz erreichbar")
        finally:
            self.schliessen(lauf)

    def test_fremde_seite_und_ohne_json_kopf_abgewiesen(self):
        """Ein vorhersehbarer Anschluss macht fremde Seiten nicht mächtiger: Schreiben nur mit JSON-Kopf und von der eigenen Seite,
        die Antwort wiederholt die Eingabe nicht. Die App läuft danach weiter."""
        lauf = self.oeffnen()
        try:
            fremd = "http://boese.test"
            status, text = self.anfrage(lauf["port"], "POST", "/api/desktop/beenden", {}, {"Origin": fremd, "Sec-Fetch-Site": "cross-site"})
            self.assertIn(status, (400, 403))
            self.assertNotIn("boese", text)
            status, _ = self.anfrage(lauf["port"], "POST", "/api/desktop/beenden", {}, {"Content-Type": "text/plain"})
            self.assertNotEqual(status, 200)
            anderer = f"http://127.0.0.1:{lauf['port'] + 1}"                 # Nachbar-Anschluss: fremder Ursprung
            self.assertIn(self.anfrage(lauf["port"], "POST", "/api/desktop/beenden", {}, {"Origin": anderer})[0], (400, 403))
            lauf["faden"].join(1)
            self.assertTrue(lauf["faden"].is_alive(), "App wurde von fremder Seite beendet")
        finally:
            self.schliessen(lauf)

    def test_fensterspeicher_bleibt_im_datenordner(self):
        """Der Speicher von WebView2 (localStorage) liegt dauerhaft im Datenordner, nicht privat (sonst wäre er nach jedem Start leer)."""
        lauf = self.einmal()
        self.assertFalse(lauf["modul"].start_kw.get("private_mode", True))
        self.assertEqual(lauf["modul"].start_kw.get("storage_path"), os.path.join(self.daten, desktop.APP_PROFIL))


class N2MerkerLesbar(unittest.TestCase):
    """N2 in allen Fassungen: Die Oberfläche liest gespeicherte Merker weiter unter ihren Schlüsseln; rote Einträge lassen sich nie dauerhaft ausblenden."""
    def lesen(self, *teile) -> str:
        """Inhalt einer Datei unter app/web."""
        with open(os.path.join(WEB, *teile), encoding="utf-8") as f:
            return f.read()

    def test_alte_schluessel_werden_gelesen(self):
        """Merker aus früheren Fassungen (localStorage ho_zutun_aus, ho_zutun_spaeter) bleiben lesbar (einmal an den Dienst übergeben, zutunMerkerUebernehmen)."""
        js = self.lesen("bausteine", "bereiche.js")
        self.assertIn('zutunGemerkt("ho_zutun_aus"', js)
        self.assertIn('zutunGemerkt("ho_zutun_spaeter"', js)

    def test_kaputter_merker_gilt_als_leer(self):
        """Unsinn im Speicher (kaputtes JSON) bricht die Karte nicht, er gilt als leer."""
        self.assertRegex(self.lesen("bausteine", "bereiche.js"), r"zutunGemerkt = \(schluessel, leer\) => \{ try \{[^}]*JSON\.parse[^}]*\} catch \(e\) \{ return leer; \} \}")

    def test_rote_eintraege_nie_dauerhaft_aus(self):
        """„Nicht mehr anzeigen“ gilt nie für rote Einträge; seit 16.12.2026 filtert der Dienst (zutun.markieren, Verhalten in test_zutun_merker)."""
        with open(os.path.join(WEB, "..", "kern", "zutun.py"), encoding="utf-8") as f:
            self.assertIn('e["stufe"] != "rot" and e["id"] in aus', f.read())


class N9Fenster(Grundlage):
    """N9: Startgröße des App-Fensters über das falsche webview, verglichen mit der echten Arbeitsfläche dieses Rechners."""
    def test_css_breakpunkt_gelesen(self):
        """Der Breakpunkt kommt aus start.css (heute 860 px); ändert er sich, ändert sich der Bedarf mit."""
        self.assertGreater(css_breakpunkt(), 0)
        self.assertGreater(bedarf_breite(), BISHER[0])

    def test_neue_vorgabe_zeigt_drei_kacheln(self):
        """Ohne gespeicherte Größe: breit genug für 3 Kacheln, soweit die Arbeitsfläche reicht, nie breiter oder höher als sie."""
        _, _, breite, hoehe = arbeitsflaeche()
        kw = self.einmal()["fenster"].kw
        self.assertGreaterEqual(kw["width"], min(bedarf_breite(), breite))
        self.assertLessEqual(kw["width"], breite)
        self.assertLessEqual(kw["height"], hoehe)
        self.assertGreaterEqual((kw["width"], kw["height"]), MINDEST)
        self.assertEqual(tuple(kw.get("min_size", MINDEST)), MINDEST)

    def test_ganze_zahlen(self):
        """pywebview braucht ganze Pixel: Breite, Höhe und, wenn gesetzt, Lage sind int; Breite und Höhe positiv."""
        kw = self.einmal()["fenster"].kw
        for name in ("width", "height", "x", "y"):
            if kw.get(name) is not None:
                self.assertIsInstance(kw[name], int, name)
        self.assertGreater(min(kw["width"], kw["height"]), 0)

    def test_mitte_der_arbeitsflaeche(self):
        """Mit Lage: in der Mitte der Arbeitsfläche (Taskleiste links oder oben verschiebt sie), auf ein Pixel genau; ohne Lage stellt pywebview das Fenster mittig."""
        links, oben, breite, hoehe = arbeitsflaeche()
        kw = self.einmal()["fenster"].kw
        if kw.get("x") is None and kw.get("y") is None:
            return
        self.assertAlmostEqual(kw["x"], links + (breite - kw["width"]) // 2, delta=1)
        self.assertAlmostEqual(kw["y"], oben + (hoehe - kw["height"]) // 2, delta=1)

    def test_gewaehlte_groesse_bleibt(self):
        """Zieht die Person das Fenster größer als die bisherige Vorgabe, öffnet der nächste Start in dieser Größe."""
        _, _, breite, hoehe = arbeitsflaeche()
        gewaehlt = (min(BISHER[0] + 150, breite), min(BISHER[1] + 60, hoehe))
        if gewaehlt[0] < BISHER[0] or gewaehlt[1] < BISHER[1]:
            self.skipTest("Arbeitsfläche dieses Rechners kleiner als die bisherige Vorgabe")
        self.einmal(gewaehlt)
        kw = self.einmal()["fenster"].kw
        self.assertEqual((kw["width"], kw["height"]), gewaehlt)

    def test_groesse_genau_wie_bisherige_vorgabe_bleibt(self):
        """Grenze: genau 1180 × 860 ist nicht kleiner als die bisherige Vorgabe und bleibt (Auslegung von D5)."""
        _, _, breite, hoehe = arbeitsflaeche()
        if breite < BISHER[0] or hoehe < BISHER[1]:
            self.skipTest("Arbeitsfläche dieses Rechners kleiner als die bisherige Vorgabe")
        self.einmal(BISHER)
        kw = self.einmal()["fenster"].kw
        self.assertEqual((kw["width"], kw["height"]), BISHER)

    def test_kleinere_groesse_weicht_der_neuen_vorgabe(self):
        """Ist die gespeicherte Größe kleiner als die bisherige Vorgabe, gilt die neue Vorgabe (3 Kacheln)."""
        _, _, breite, _ = arbeitsflaeche()
        self.einmal((900, 600))
        self.assertGreaterEqual(self.einmal()["fenster"].kw["width"], min(bedarf_breite(), breite))

    def test_gespeicherte_groesse_ueber_der_arbeitsflaeche(self):
        """Eine gespeicherte Größe über der heutigen Arbeitsfläche (anderer Bildschirm, andere Skalierung) wird auf sie begrenzt."""
        _, _, breite, hoehe = arbeitsflaeche()
        self.einmal((breite + 600, hoehe + 400))
        kw = self.einmal()["fenster"].kw
        self.assertLessEqual(kw["width"], breite)
        self.assertLessEqual(kw["height"], hoehe)

    def test_kaputte_gespeicherte_groesse(self):
        """Ist die gespeicherte Größe unlesbar, startet die App mit der neuen Vorgabe (kein Absturz, kein Datenverlust der Datenbank)."""
        lauf = self.oeffnen()
        vorher = self.dateien()
        lauf["fenster"].person_zieht(BISHER[0] + 100, BISHER[1] + 40)
        self.schliessen(lauf)
        neu = [p for p, stand in self.dateien().items() if p.endswith(".json") and os.path.basename(p) != desktop.LAEUFT and vorher.get(p) != stand]
        if not neu:
            self.skipTest("Fenstergröße liegt nicht in einer eigenen JSON-Datei")
        for pfad in neu:
            with open(pfad, "w", encoding="utf-8") as f:
                f.write('{"breite": "x", ')
        _, _, breite, _ = arbeitsflaeche()
        self.assertGreaterEqual(self.einmal()["fenster"].kw["width"], min(bedarf_breite(), breite))
        self.assertTrue(desktop.hat_datenbank(self.daten))

    def dateien(self) -> dict:
        """Dateien im Datenordner ohne den Speicher von WebView2 -> {Pfad: (Größe, Änderungszeit)}."""
        stand = {}
        for wurzel, ordner, namen in os.walk(self.daten):
            ordner[:] = [o for o in ordner if not o.startswith(desktop.APP_PROFIL)]
            for n in namen:
                p = os.path.join(wurzel, n)
                s = os.stat(p)
                stand[p] = (s.st_size, s.st_mtime_ns)
        return stand


class StartgroesseRechnung(unittest.TestCase):
    """N9 als reine Rechnung über die Schnittstelle des Bauteams: desktop.startgroesse(flaeche, skala, gespeichert=None) -> (x, y, breite, hoehe);
    flaeche = Arbeitsfläche (links, oben, breite, hoehe) in Bildschirm-Pixeln, skala = DPI / 96, gespeichert = (breite, hoehe) in logischen
    Pixeln oder None; Ergebnis in logischen Pixeln (wie pywebview)."""
    def rechnen(self, flaeche, skala=1.0, gespeichert=None) -> tuple:
        """Ruft desktop.startgroesse und prüft die gemeinsamen Regeln: ganze Zahlen, nicht größer als die Fläche, nicht kleiner als min_size
        (soweit die Fläche reicht), in deren Mitte."""
        ergebnis = tuple(desktop.startgroesse(flaeche, skala, gespeichert))
        links, oben, breite, hoehe = (int(v / skala) for v in flaeche)
        x, y, b, h = ergebnis
        for wert in ergebnis:
            self.assertIsInstance(wert, int)
        self.assertLessEqual(b, breite)
        self.assertLessEqual(h, hoehe)
        self.assertGreaterEqual(b, min(MINDEST[0], breite))
        self.assertGreaterEqual(h, min(MINDEST[1], hoehe))
        self.assertAlmostEqual(x, links + (breite - b) // 2, delta=1)
        self.assertAlmostEqual(y, oben + (hoehe - h) // 2, delta=1)
        return ergebnis

    def test_grosser_bildschirm_drei_kacheln(self):
        """1920 × 1040 bei 100 %: breit genug für 3 Kacheln."""
        self.assertGreaterEqual(self.rechnen((0, 0, 1920, 1040))[2], bedarf_breite())

    def test_4k_bei_200_prozent(self):
        """3840 × 2080 bei 200 % sind logisch 1920 × 1040: wie oben."""
        self.assertGreaterEqual(self.rechnen((0, 0, 3840, 2080), 2.0)[2], bedarf_breite())

    def test_laptop_1366_bei_125_prozent(self):
        """1366 × 728 bei 125 % sind logisch 1092,8 × 582,4: abgerundet auf die Fläche, sonst ragt das Fenster ein Pixel hinaus."""
        self.assertEqual(self.rechnen((0, 0, 1366, 728), 1.25)[2:], (1092, 582))

    def test_150_prozent(self):
        """1920 × 1032 bei 150 % sind logisch 1280 × 688: 3 Kacheln passen, Höhe auf die Fläche begrenzt."""
        e = self.rechnen((0, 0, 1920, 1032), 1.5)
        self.assertGreaterEqual(e[2], bedarf_breite())
        self.assertLessEqual(e[3], 688)

    def test_genau_der_bedarf(self):
        """Grenze: Fläche genau so breit wie der Bedarf, und ein Pixel schmaler: nie breiter als die Fläche."""
        for breite in (bedarf_breite(), bedarf_breite() - 1):
            with self.subTest(breite=breite):
                self.assertGreaterEqual(self.rechnen((0, 0, breite, 1040))[2], min(bedarf_breite(), breite))

    def test_taskleiste_links(self):
        """Taskleiste links (Fläche ab x = 60): Mitte der Arbeitsfläche, nicht des Bildschirms."""
        self.rechnen((60, 0, 1860, 1080))

    def test_taskleiste_oben_bei_150_prozent(self):
        """Taskleiste oben (Fläche ab y = 72 Bildschirm-Pixel = 48 logisch): Lage in logischen Pixeln."""
        self.assertGreaterEqual(self.rechnen((0, 72, 2880, 1548), 1.5)[1], 48)

    def test_kleiner_bildschirm_unter_min_size(self):
        """800 × 500: kleiner als min_size in der Höhe; nie größer als die Fläche."""
        e = self.rechnen((0, 0, 800, 500))
        self.assertLessEqual((e[2], e[3]), (800, 500))

    def test_gespeichert_kleiner_als_bisher(self):
        """Gespeichert 1000 × 700 ist kleiner als 1180 × 860: neue Vorgabe."""
        self.assertGreaterEqual(self.rechnen((0, 0, 1920, 1040), 1.0, (1000, 700))[2], bedarf_breite())

    def test_gespeichert_nur_hoehe_kleiner(self):
        """Gespeichert 1500 × 700: breiter, aber niedriger als die bisherige Vorgabe; gilt als kleiner -> neue Vorgabe (Auslegung von D5)."""
        self.assertNotEqual(self.rechnen((0, 0, 1920, 1040), 1.0, (1500, 700))[2:], (1500, 700))

    def test_gespeichert_gleich_bisher(self):
        """Gespeichert genau 1180 × 860 bleibt (nicht kleiner)."""
        self.assertEqual(self.rechnen((0, 0, 1920, 1040), 1.0, BISHER)[2:], BISHER)

    def test_gespeichert_groesser(self):
        """Gespeichert 1500 × 1000 bleibt."""
        self.assertEqual(self.rechnen((0, 0, 1920, 1040), 1.0, (1500, 1000))[2:], (1500, 1000))

    def test_gespeichert_groesser_als_flaeche(self):
        """Gespeichert 2500 × 1400 auf 1920 × 1040: auf die Fläche begrenzt."""
        self.assertEqual(self.rechnen((0, 0, 1920, 1040), 1.0, (2500, 1400))[2:], (1920, 1040))

    def test_gespeichert_unsinn(self):
        """Gespeichert 0 × 0 oder negativ gilt nicht: neue Vorgabe."""
        for unsinn in ((0, 0), (-5, 900)):
            with self.subTest(unsinn=unsinn):
                self.assertGreaterEqual(self.rechnen((0, 0, 1920, 1040), 1.0, unsinn)[2], bedarf_breite())


if __name__ == "__main__":
    unittest.main()
