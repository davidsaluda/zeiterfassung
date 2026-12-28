# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Z11 „Web-App startet schneller“ (Auftrag 14.12.2026), unabhängig vom Bauteam geschrieben.
Ein schnellerer Start darf nichts kosten: dieselben Zahlen wie der Server (Schaltjahr, Jahreswechsel, Feiertag, Teilzeit, Elternzeit, Mitternacht,
0 Minuten), derselbe Schutz der Anfragen (JSON-Kopf, keine eingeschleusten Kopfzeilen wie Origin, Grenzen, Fehler ohne Echo), keine neuen
Verbindungen nach außen, das Dienst-Skript lagert nur Geprüftes ein, die Startreihenfolge mit ihren Schutzschritten bleibt, und die Starttafel
ist sichtbar, bis der Rechenkern bereit ist. Die Text-Prüfungen laufen zur Gegenprobe auch gegen eine absichtlich verdorbene Kopie der Quelle.
Annahme der Schnittstelle: Die Messwerte stehen in doku/messwerte.md in einem Abschnitt, dessen Überschrift „Z11“ nennt (rot, bis er dort steht)."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import date

HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.join(HIER, "..")
ANBINDUNG = os.path.join(WURZEL, "mobil", "web")
sys.path.insert(0, os.path.join(WURZEL, "app"))
sys.path.insert(0, ANBINDUNG)
sys.path.insert(0, os.path.join(WURZEL, "werkzeuge", "bauen"))
sys.path.insert(0, WURZEL)
import web_start  # noqa: E402
import web_bauen  # noqa: E402
import buendel  # noqa: E402
import pruefdaten  # noqa: E402
import server  # noqa: E402
import urheber  # noqa: E402
from daten import konfig  # noqa: E402
from tests import testhilfen, vorlage  # noqa: E402

UMGEBUNG = ("HO_PLATTFORM", "HO_DATEN", "HO_SICHERUNG_ZIEL", "HO_SICHERUNG_ART", "HO_GERAET")
JSON = "application/json"
ERLAUBTER_FREMDER_HOST = "api.github.com"
GEHEIM = "Zz11Echo<script>"                                  # darf in keiner Fehlermeldung zurückkommen

# Eingaben für beide Wege; Jahre fest in der Vergangenheit, damit „heute“ nichts verschiebt
ABSCHNITTE = (
    {"von": "2024-04-01", "bis": "2024-06-30", "art": "teilzeit", "wochenstunden": 20},
    {"von": "2024-07-01", "bis": "2024-09-30", "art": "elternzeit", "wochenstunden": 0},
)
TAGE = (
    {"datum": "2024-02-29", "ho": "8:00", "dst": "", "art": ""},              # Schalttag (Do)
    {"datum": "2024-02-28", "ho": "0:00", "dst": "", "art": ""},              # 0 Minuten
    {"datum": "2024-03-05", "kommen": "00:00", "gehen": "00:01", "pause": "0:00"},   # Mitternacht
    {"datum": "2024-03-06", "kommen": "22:00", "gehen": "23:59", "pause": "0:00"},   # bis vor Mitternacht, Kappzeit nach 20:00
    {"datum": "2024-04-03", "ho": "4:00", "dst": "", "art": ""},              # Teilzeit
    {"datum": "2024-07-03", "ho": "2:00", "dst": "", "art": ""},              # Elternzeit
    {"datum": "2024-05-01", "ho": "3:00", "dst": "", "art": ""},              # Feiertag (Tag der Arbeit)
    {"datum": "2024-12-31", "ho": "4:00", "dst": "", "art": ""},              # Jahreswechsel
    {"datum": "2025-01-01", "ho": "", "dst": "2:00", "art": ""},              # Neujahr
    {"datum": "2025-01-02", "ho": "3:00", "dst": "5:00", "art": ""},          # HO und Büro am Tag: Büro-Tag
    {"datum": "2025-01-03", "ho": "6:00", "dst": "", "art": "", "befreit": "0:00"},  # Dienstbefreiung 0 Minuten
)
LESEN = ("/api/monat/2024/2", "/api/monat/2024/3", "/api/monat/2024/4", "/api/monat/2024/5", "/api/monat/2024/7",
         "/api/monat/2024/12", "/api/monat/2025/1", "/api/abschnitte")


def lesen(*teile: str) -> str:
    """Inhalt einer Datei des Projekts als Text."""
    with open(os.path.join(WURZEL, *teile), encoding="utf-8") as f:
        return f.read()


def umgebung_merken(test: unittest.TestCase) -> None:
    """Stellt nach dem Test Umgebung, Regeln und den Dienst der Web-App wieder her (web_start setzt sie global)."""
    alt = {k: os.environ.get(k) for k in UMGEBUNG}

    def zurueck():
        """Umgebung wie vor dem Test."""
        for k, v in alt.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    test.addCleanup(zurueck)
    test.addCleanup(konfig.laden, vorlage.frisch())
    test.addCleanup(web_start.beenden)


def browser_frisch(test: unittest.TestCase) -> str:
    """Startet die Web-App (web_start) in einem eigenen Temp-Ordner; Rückgabe der Ordner."""
    umgebung_merken(test)
    web_start.beenden()
    ordner = tempfile.mkdtemp()
    test.addCleanup(shutil.rmtree, ordner, True)
    web_start.starten(ordner)
    return ordner


def browser_js(methode: str, pfad: str, daten=None) -> tuple:
    """Anfrage an die Web-App mit JSON-Kopf; Rückgabe (Status, Antwort als Objekt)."""
    status, _, inhalt = web_start.anfrage(methode, pfad, JSON if daten is not None else "", "",
                                          json.dumps(daten).encode() if daten is not None else b"")
    return status, json.loads(inhalt)


def eingeben(js) -> list:
    """Schickt ABSCHNITTE und TAGE über js und liest LESEN; Rückgabe [(Pfad, Status, Antwort)] in fester Folge."""
    ergebnis = [("POST /api/abschnitt", *js("POST", "/api/abschnitt", a)) for a in ABSCHNITTE]
    ergebnis += [("PUT /api/tag " + t["datum"], js("PUT", "/api/tag", t)[0], None) for t in TAGE]
    return ergebnis + [(pfad, *js("GET", pfad)) for pfad in LESEN]


# --- Text-Prüfungen der Quellen (je mit Gegenprobe) ---

def fremde_hosts(text: str) -> set:
    """Alle Hosts aus http(s)-Adressen im Text."""
    return set(re.findall(r"https?://([A-Za-z0-9.\-]+)", text))


def kern_erlaubt(kern: str) -> list:
    """Die Einträge der Liste ERLAUBT in kern.js als Texte."""
    treffer = re.search(r"const ERLAUBT = \[(.*?)\];", kern)
    if not treffer:
        raise AssertionError("ERLAUBT fehlt in kern.js")
    return [t.strip() for t in treffer.group(1).split(",")]


def put_ungeprueft(sw: str) -> list:
    """Zeilen mit „.put(“ ins Lager, vor denen in den 8 Zeilen davor keine Prüfung mit passt() steht."""
    zeilen = sw.splitlines()
    return [z for i, z in enumerate(zeilen) if ".put(" in z and not any("passt(" in v for v in zeilen[max(0, i - 8):i])]


def fetch_teil(sw: str) -> str:
    """Der fetch-Abschnitt des Dienst-Skripts."""
    a = sw.find('addEventListener("fetch"')
    if a < 0:
        raise AssertionError("fetch-Abschnitt fehlt")
    return sw[a:]


def api_vor_lager(sw: str) -> bool:
    """True, wenn im fetch-Abschnitt „api/“ an Python geht, bevor irgendetwas aus dem Lager kommt."""
    teil = fetch_teil(sw)
    api, lager = teil.find('startsWith("api/")'), teil.find("caches.")
    return 0 <= api < lager and "anPython" in teil[api:lager]


def los_teil(start: str) -> str:
    """Rumpf von los() in start.js (bis zum Aufruf los().catch)."""
    a, b = start.find("async function los()"), start.find("los().catch")
    if a < 0 or b < a:
        raise AssertionError("los() fehlt")
    return start[a:b]


def vor(text: str, erst: str, dann: str) -> bool:
    """True, wenn erst im Text steht und vor dem ersten dann kommt."""
    a, b = text.find(erst), text.find(dann)
    return 0 <= a and (b < 0 or a < b)


def tauschen(text: str, a: str, b: str) -> str:
    """Kopie von text mit a und b vertauscht (für die Gegenprobe)."""
    return text.replace(a, "\0").replace(b, a).replace("\0", b)


class GleicheZahlenImBrowser(unittest.TestCase):
    """Dieselben Tage über die Web-App (web_start, ohne Netz) und über den Dienst mit Anschluss ergeben dieselben Antworten."""

    def server_ergebnis(self) -> list:
        """Dieselben Eingaben gegen einen frischen Dienst mit Anschluss im Temp-Ordner."""
        ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ordner, True)
        httpd, _ = server.erstellen(ordner, 0)
        threading.Thread(target=httpd.serve_forever, kwargs=vorlage.SERVER_TAKT, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        port = httpd.server_address[1]
        return eingeben(lambda m, p, d=None: testhilfen.json_anfrage(port, m, p, d))

    def test_monate_und_abschnitte_wie_beim_server(self):
        """Schaltjahr, 0 Minuten, Mitternacht, Teilzeit, Elternzeit, Feiertag, Jahreswechsel, Büro-Tag, Dienstbefreiung 0: alles gleich."""
        browser_frisch(self)
        im_browser = eingeben(browser_js)
        web_start.beenden()
        konfig.laden(vorlage.frisch())
        beim_server = self.server_ergebnis()
        for b, s in zip(im_browser, beim_server):
            with self.subTest(b[0]):
                self.assertEqual(b, s)

    def test_schalttag_kommt_im_monat_an(self):
        """Gegenprobe gegen gleiches Versagen beider Wege: 29.02.2024 mit 8:00 HO steht im Februar."""
        browser_frisch(self)
        self.assertEqual(200, browser_js("PUT", "/api/tag", TAGE[0])[0])
        status, monat = browser_js("GET", "/api/monat/2024/2")
        self.assertEqual((200, "08:00"), (status, monat["tage"][28]["ho"]))

    def test_jahreswechsel_trennt_die_monate(self):
        """31.12.2024 zählt im Dezember 2024, nicht im Januar 2025."""
        browser_frisch(self)
        browser_js("PUT", "/api/tag", TAGE[7])
        _, januar = browser_js("GET", "/api/monat/2025/1")
        _, dezember = browser_js("GET", "/api/monat/2024/12")
        self.assertEqual("04:00", dezember["tage"][30]["ho"])
        self.assertFalse(any(t.get("ho") == "04:00" for t in januar["tage"]))

    def test_dienstbefreiung_null_minuten_abgewiesen(self):
        """0 Minuten Dienstbefreiung weist die Web-App ab (CLAUDE.md), ohne den Eingabewert zu wiederholen."""
        browser_frisch(self)
        status, antwort = browser_js("PUT", "/api/tag", {"datum": "2025-01-03", "ho": "6:00", "dst": "", "art": "", "befreit": "0:00"})
        self.assertEqual(400, status)
        self.assertIn("fehler", antwort)


class StartBleibtVollstaendig(unittest.TestCase):
    """Auch ein schnellerer Start lädt den ganzen Rechenkern: Selbsttest, sofortige erste Anfrage, zweiter Start ohne Wirkung."""

    def test_selbsttest_ohne_abweichung(self):
        """Derselbe Satz wie in jeder Fassung, mit 0 Abweichungen und Verschlüsselung."""
        browser_frisch(self)
        self.assertEqual(web_start.selbsttest(), f"{pruefdaten.anzahl()} Rechenwerte, 0 Abweichungen, AES-256-GCM in Ordnung")

    def test_erste_anfrage_direkt_nach_dem_start(self):
        """Die erste Anfrage ohne Aufwärmen liefert die Version der Plattform „browser“ (nichts wird erst später nachgeladen)."""
        browser_frisch(self)
        self.assertEqual(browser_js("GET", "/api/version"), (200, {"version": server.VERSION, "name": urheber.VERSIONSNAME, "plattform": "browser", "fern": False}))

    def test_zweiter_start_aendert_nichts(self):
        """starten() ein zweites Mal (auch mit anderem Ordner) behält Dienst und Daten."""
        browser_frisch(self)
        browser_js("PUT", "/api/tag", TAGE[0])
        handler = web_start._zustand["handler"]
        anderer = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, anderer, True)
        web_start.starten(anderer)
        self.assertIs(handler, web_start._zustand["handler"])
        self.assertEqual("08:00", browser_js("GET", "/api/monat/2024/2")[1]["tage"][28]["ho"])

    def test_tagessicherung_beim_start(self):
        """Folgestart mit gespeicherten Tagen legt die Tagessicherung von heute an wie bisher (ein schnellerer Start darf sie nicht weglassen)."""
        ordner = browser_frisch(self)
        browser_js("PUT", "/api/tag", TAGE[0])
        web_start.beenden()
        web_start.starten(ordner)
        heute = f"zeiterfassung-{date.today().isoformat()}.db"
        self.assertIn(heute, os.listdir(os.path.join(ordner, server.SICHERUNG_ORDNER)))


class SchutzDerAnfragen(unittest.TestCase):
    """web_start.anfrage nimmt nichts an, was Kopfzeilen (Origin, Sec-Fetch-Site) einschleusen könnte; der Dienst prüft wie beim Server."""

    def setUp(self):
        """Web-App im Temp-Ordner."""
        browser_frisch(self)

    def test_kopfzeilen_nicht_einschleusbar(self):
        """CR/LF oder Steuerzeichen in Pfad, Inhaltsart oder Cookie: ValueError, nichts erreicht den Dienst."""
        faelle = {"pfad": ("PUT", "/api/tag\r\nOrigin: https://fremd.example", JSON, ""),
                  "typ": ("PUT", "/api/tag", JSON + "\r\nSec-Fetch-Site: cross-site", ""),
                  "cookie": ("PUT", "/api/tag", JSON, "a=1\nOrigin: https://fremd.example"),
                  "steuerzeichen": ("GET", "/api/monat/2024/2\x00", "", ""),
                  "leerzeichen im pfad": ("GET", "/api/monat/2024/2 HTTP/1.0", "", "")}
        for name, (m, p, t, c) in faelle.items():
            with self.subTest(name), self.assertRaises(ValueError):
                web_start.anfrage(m, p, t, c, b"{}")

    def test_nur_bekannte_methoden(self):
        """PATCH, OPTIONS und Kleinschreibung: ValueError."""
        for m in ("PATCH", "OPTIONS", "get", ""):
            with self.subTest(m), self.assertRaises(ValueError):
                web_start.anfrage(m, "/api/version")

    def test_pfad_muss_mit_schraegstrich_beginnen(self):
        """Ein Pfad ohne führenden Schrägstrich (etwa eine volle Adresse) wird abgelehnt."""
        with self.assertRaises(ValueError):
            web_start.anfrage("GET", "https://fremd.example/api/version")

    def test_schreiben_ohne_json_kopf_abgelehnt(self):
        """PUT ohne JSON-Kopf: 415, nichts gespeichert, Fehlermeldung ohne Echo."""
        daten = json.dumps({"datum": "2024-02-29", "ho": "8:00", "dst": "", "art": "", "notiz": GEHEIM}).encode()
        for typ in ("", "text/plain", "application/x-www-form-urlencoded"):
            with self.subTest(typ):
                status, _, inhalt = web_start.anfrage("PUT", "/api/tag", typ, "", daten)
                self.assertEqual(415, status)
                self.assertNotIn(GEHEIM.encode(), inhalt)
        self.assertEqual("", browser_js("GET", "/api/monat/2024/2")[1]["tage"][28]["ho"])

    def test_datum_ausserhalb_der_grenzen(self):
        """1969 und 2201 werden mit 400 abgelehnt; die Meldung wiederholt die Eingabe nicht."""
        for datum in ("1969-12-31", "2201-01-01"):
            with self.subTest(datum):
                status, antwort = browser_js("PUT", "/api/tag", {"datum": datum, "ho": "1:00", "dst": "", "art": "", "notiz": GEHEIM})
                self.assertEqual(400, status)
                self.assertNotIn(GEHEIM, json.dumps(antwort, ensure_ascii=False))

    def test_zu_grosser_koerper(self):
        """Über 8 MB: 413, ohne den Körper auszuwerten. Befund 14.12.2026 (vor Z11): server._ungelesenes_verwerfen ruft connection.shutdown,
        das web_start._Verbindung nicht hat; die Anfrage endet mit AttributeError, im Browser als „nicht bereit“ statt „Anfrage zu groß“."""
        status, _, inhalt = web_start.anfrage("PUT", "/api/tag", JSON, "", b" " * (server.MAX_BODY + 1))
        self.assertEqual(413, status)
        self.assertIn(b"fehler", inhalt)

    def test_kaputtes_json_ohne_interna(self):
        """Ungültiges JSON: 400, ohne Traceback, Dateipfad oder Eingabe in der Antwort."""
        status, _, inhalt = web_start.anfrage("PUT", "/api/tag", JSON, "", b'{"datum": "' + GEHEIM.encode())
        self.assertEqual(400, status)
        for verboten in (b"Traceback", b"File \"", b".py", GEHEIM.encode()):
            self.assertNotIn(verboten, inhalt)


class KeineNeuenVerbindungen(unittest.TestCase):
    """Die Web-App lädt nur von der eigenen Adresse; einzige fremde Adresse bleibt das Synchronisieren über api.github.com."""

    def test_keine_fremden_adressen_in_der_anbindung(self):
        """Alle Dateien in mobil/web, die zur Seite gehören: nur api.github.com als fremder Host."""
        for name in web_bauen.ANBINDUNG + ("sw.js", "web_start.py"):
            with self.subTest(name):
                self.assertLessEqual(fremde_hosts(lesen("mobil", "web", name)), {ERLAUBTER_FREMDER_HOST})

    def test_gegenprobe_fremde_adresse_faellt_auf(self):
        """Gegenprobe: ein eingeschleustes Vorladen von einem CDN wird gefunden."""
        verdorben = lesen("mobil", "web", "kern.js") + '\nfetch("https://cdn.jsdelivr.net/pyodide/x.whl");'
        self.assertFalse(fremde_hosts(verdorben) <= {ERLAUBTER_FREMDER_HOST})

    def test_rechenkern_erlaubt_nur_eigene_adresse_und_github(self):
        """ERLAUBT in kern.js: genau die eigene Adresse und api.github.com."""
        self.assertEqual(kern_erlaubt(lesen("mobil", "web", "kern.js")), ["self.location.origin", '"https://api.github.com"'])

    def test_schutzregel_der_seite_unveraendert(self):
        """Die CSP der Startseite: Skripte, Arbeitsfäden und Verbindungen nur von der eigenen Adresse (plus api.github.com)."""
        csp = web_bauen.CSP
        for regel in ("default-src 'self'", "script-src 'self' 'wasm-unsafe-eval'", "connect-src 'self' https://api.github.com", "worker-src 'self'"):
            self.assertIn(regel, csp)
        self.assertNotIn("unsafe-inline", csp.split("style-src")[0])
        self.assertLessEqual(fremde_hosts(csp), {ERLAUBTER_FREMDER_HOST})

    def test_startseite_ohne_eingebettetes_skript_und_nur_eigene_dateien(self):
        """Startseite: jedes Skript mit eigener Datei, jedes Vorladen (preload, modulepreload, prefetch) nur auf eigene relative Dateien."""
        html = web_bauen.startseite(buendel.mit_buendel(lesen("app", "web", "index.html")))
        for skript in re.findall(r"<script\b[^>]*>", html):
            with self.subTest(skript):
                self.assertRegex(skript, r'src="[^":/][^":]*"')
        for link in re.findall(r"<link\b[^>]*>", html):
            ziel = re.search(r'href="([^"]*)"', link)
            with self.subTest(link):
                self.assertTrue(ziel and not re.match(r"[a-z]+:|//|\.\./", ziel.group(1)), link)

    def test_pycryptodome_wird_geladen(self):
        """Ohne pycryptodome keine Verschlüsselung in Pyodide 314: Der Rechenkern lädt es weiterhin, aus dem eigenen Lager."""
        kern = lesen("mobil", "web", "kern.js")
        self.assertIn('"pycryptodome"', kern)
        self.assertIn("pycryptodome", web_bauen.PAKETE)


class DienstSkriptLagertNurGeprueftes(unittest.TestCase):
    """Vorwärmen oder Vorladen im Dienst-Skript darf nur einlagern, was zur Summe aus dem Bau passt; „api/“ kommt nie aus dem Lager."""

    def setUp(self):
        """Liest sw.js."""
        self.sw = lesen("mobil", "web", "sw.js")

    def test_jedes_einlagern_nach_der_pruefung(self):
        """Jedes .put( ins Lager hat davor passt()."""
        self.assertEqual([], put_ungeprueft(self.sw))

    def test_gegenprobe_einlagern_ohne_pruefung(self):
        """Gegenprobe: ein Vorwärmen ohne passt() fällt auf."""
        self.assertTrue(put_ungeprueft(self.sw + "\nconst w = async () => { const l = await caches.open(LAGER);\n  l.put(BASIS + 'app.zip', await fetch(BASIS + 'app.zip')); };\n"))

    def test_startseite_und_rechenkern_immer_frisch(self):
        """IMMER_FRISCH behält index.html und kern.js (Sicherheitsrichtlinie des Rechenkerns unter …/mobil/)."""
        treffer = re.search(r"IMMER_FRISCH = \[([^\]]*)\]", self.sw)
        self.assertIsNotNone(treffer)
        self.assertIn('"index.html"', treffer.group(1))
        self.assertIn('"kern.js"', treffer.group(1))

    def test_api_geht_vor_dem_lager_an_python(self):
        """Im fetch-Abschnitt wird „api/“ (und health) an Python gegeben, bevor das Lager gefragt wird."""
        self.assertTrue(api_vor_lager(self.sw))
        self.assertIn('datei === "health"', fetch_teil(self.sw))

    def test_gegenprobe_api_aus_dem_lager(self):
        """Gegenprobe: Lager vor „api/“ fällt auf."""
        teil = fetch_teil(self.sw)
        verdorben = 'self.addEventListener("fetch", ev => { caches.match(ev.request); ' + teil[teil.find('if (datei.startsWith("api/")'):]
        self.assertFalse(api_vor_lager(verdorben))

    def test_antworten_aus_python_mit_sandbox(self):
        """Antworten aus Python tragen weiter die strenge Richtlinie: Als Seite geöffnet läuft darin nichts."""
        self.assertIn("\"Content-Security-Policy\", \"default-src 'none'; sandbox\"", self.sw)

    def test_dienst_skript_listet_jede_datei_mit_summe(self):
        """dienst_skript setzt jede Datei der Seite mit ihrer Kurzsumme ein und die Version genau einmal."""
        seite = {"index.html": b"<html>", "app.zip": b"PK", "pyodide/pyodide.mjs": b"x", "neu/vorab.bin": b"y"}
        text = web_bauen.dienst_skript(seite).decode("utf-8")
        liste = json.loads(re.search(r"const DATEIEN = (\{.*?\});", text, re.S).group(1))
        self.assertEqual(set(seite), set(liste))
        self.assertEqual(liste["app.zip"], web_bauen._summe(b"PK")[:16])
        self.assertNotIn("__VERSION__", text)


class StartreihenfolgeBleibt(unittest.TestCase):
    """Parallel laden ja, aber die Schutzschritte in los() behalten ihre Reihenfolge; die Starttafel steht sofort."""

    def setUp(self):
        """Liest start.js und den Rumpf von los()."""
        self.start = lesen("mobil", "web", "start.js")
        self.los = los_teil(self.start)

    def test_sperre_vor_der_uebernahme(self):
        """Erst die Sperre (nur ein Fenster), dann ein wartendes Dienst-Skript übernehmen."""
        self.assertTrue(vor(self.los, "navigator.locks.request", "wartendeUebernehmen()"))

    def test_erster_start_erst_dienst_dann_rechenkern(self):
        """Beim ersten Start lädt der Rechenkern erst nach dem geprüften Einlagern (sonst ungeprüft aus dem Netz)."""
        self.assertRegex(self.los, r"if \(erst\) await dienstAnmelden\(\);")
        self.assertTrue(vor(self.los, "if (erst) await dienstAnmelden();", "kernStarten("))

    def test_alte_kekse_vor_dem_rechenkern(self):
        """Einstellungen aus alten Cookies (Demo) vor der ersten Anfrage übernehmen."""
        self.assertTrue(vor(self.los, "alteKekseUebernehmen()", "kernStarten("))

    def test_gegenprobe_reihenfolge(self):
        """Gegenprobe: vertauschte Schritte fallen auf."""
        verdorben = tauschen(self.los, "alteKekseUebernehmen();", "const bereit = kernStarten(person);")
        self.assertFalse(vor(verdorben, "alteKekseUebernehmen()", "kernStarten("))

    def test_person_wird_vor_jeder_antwort_geprueft(self):
        """anfragenAnnehmen prüft vor jeder Antwort, ob noch dieselbe Person angemeldet ist."""
        self.assertIn("personFeststellen() !== person", self.start)

    def test_starttafel_sichtbar_vor_dem_start_und_mit_waechter(self):
        """Die Tafel (role=status) steht sofort, bevor los() läuft; ein Wächter verhindert endloses Warten."""
        self.assertIn('setAttribute("role", "status")', self.start)
        self.assertTrue(vor(self.start, "document.body.appendChild(tafel)", "async function los()"))
        self.assertIn("waechterStellen(erst);", self.los)
        self.assertRegex(self.start, r"function waechterStellen\(netzphase, frist = START_WAECHTER_MS\) \{[\s\S]*?setTimeout\([\s\S]*?\}, frist\)")

    def test_tafel_weg_erst_nach_bereitem_rechenkern(self):
        """Ein Ladezustand bleibt sichtbar, bis der Rechenkern bereit ist: Entweder steht tafel.remove() hinter dem Warten auf „bereit“,
        oder die Tafel geht früher weg (gemerkte Seite, Auftrag Z11), dann gibt es die Ladeanzeige „wird aktualisiert“ und halt() holt die Tafel
        zurück, damit Wächter und Fehler auch über einer gemerkten Seite sichtbar sind."""
        self.assertIn("tafel.remove()", self.los, "Tafel wird nicht entfernt (nur ausgeblendet?): Ladeanzeige nicht prüfbar")
        if vor(self.los, "await bereit", "tafel.remove()"):
            return
        self.assertIn("wird aktualisiert", web_texte().lower())
        self.assertRegex(funktion_in(self.start, "halt"), r"appendChild\(tafel\)|append\(tafel\)|isConnected")

    def test_messwerte_fuer_das_messwerkzeug(self):
        """webapp_messen.mjs liest window.ZEIT_START.kern_ms, self.ZEIT_PHASEN und die Tafel mit der ID start."""
        kern = lesen("mobil", "web", "kern.js")
        self.assertRegex(self.start, r"window\.ZEIT_START = \{[^}]*kern_ms")
        self.assertIn("self.ZEIT_PHASEN", kern)
        self.assertIn('tafel.id = "start"', self.start)


# Die Weitergabe-Kopie der Tests hat kein doku/: dort entfallen die Prüfungen der Messwerte.
MIT_MESSWERTEN = unittest.skipUnless(os.path.isfile(os.path.join(WURZEL, "doku", "messwerte.md")), "doku/messwerte.md fehlt (Weitergabe-Kopie)")


@MIT_MESSWERTEN
class MesswerteBelegt(unittest.TestCase):
    """Z11 verlangt Zahlen vorher/nachher in doku/messwerte.md (auch, wenn kein Gewinn ≥ 10 % belegbar ist)."""

    def test_abschnitt_z11_mit_vorher_und_nachher(self):
        """Ein Abschnitt mit „Z11“ in der Überschrift nennt vorher und nachher mit Zahlen in ms (Annahme der Schnittstelle)."""
        text = messwerte()
        treffer = re.search(r"^##[^\n]*Z11[^\n]*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
        self.assertIsNotNone(treffer, "Abschnitt Z11 fehlt in doku/messwerte.md")
        abschnitt = treffer.group(1).lower()
        self.assertIn("vorher", abschnitt)
        self.assertRegex(abschnitt, r"nachher|jetzt")
        self.assertRegex(abschnitt, r"\d[\d ]*\s*(ms|s\b)|\bms\b")


def messwerte() -> str:
    """doku/messwerte.md als Text; SkipTest in der Weitergabe-Kopie, die keine Messwerte enthält."""
    if not os.path.exists(os.path.join(WURZEL, "doku", "messwerte.md")):
        raise unittest.SkipTest("doku/messwerte.md fehlt (Weitergabe-Kopie)")
    return lesen("doku", "messwerte.md")


def z11_abschnitt() -> str:
    """Der Abschnitt mit „Z11“ in der Überschrift aus doku/messwerte.md, klein geschrieben."""
    treffer = re.search(r"^##[^\n]*Z11[^\n]*\n(.*?)(?=^## |\Z)", messwerte(), re.M | re.S)
    if not treffer:
        raise AssertionError("Abschnitt Z11 fehlt in doku/messwerte.md")
    return treffer.group(1).lower()


@MIT_MESSWERTEN
class MesswerteNachWiederaufnahme(unittest.TestCase):
    """Wiederaufnahme 14.12.2026 22:38: Gewinn-Schwelle 10 % in allen 3 Paaren, gemessen nur bei „frei“ des Last-Wächters, mit Lastprotokoll."""

    def test_schwelle_zehn_prozent_genannt(self):
        """Die Bewertung nennt die Schwelle 10 % (vorher 15 %)."""
        self.assertRegex(z11_abschnitt(), r"10\s*%")

    def test_lastwaechter_und_lastprotokoll(self):
        """Gemessen wurde nach lastwaechter.py mit „frei“, und das Lastprotokoll ist genannt."""
        abschnitt = z11_abschnitt()
        self.assertIn("lastwaechter", abschnitt.replace("ä", "ae"))
        self.assertRegex(abschnitt, r"lastprotokoll|last-protokoll|protokoll der last")


# Probe in einem eigenen Prozess wie in Pyodide: kein OpenSSL über ctypes, kein hashlib.pbkdf2_hmac. argv: app-Ordner, Fall.
PROBE_OHNE_OPENSSL = r"""
import ctypes, hashlib, sys
def ohne_openssl(*_, **__):
    raise OSError("kein OpenSSL")
ctypes.CDLL = ohne_openssl
del hashlib.pbkdf2_hmac
sys.path.insert(0, sys.argv[1])
from daten import aes
ergebnis = [str(aes.verfuegbar())]
for name, aufruf in (("ableiten", lambda: aes.ableiten(b"g", b"s" * 16, 1, 32)),
                     ("verschluesseln", lambda: aes.verschluesseln(b"k" * 32, b"e" * 12, b"x")),
                     ("entschluesseln", lambda: aes.entschluesseln(b"k" * 32, b"e" * 12, b"x" * 32))):
    try:
        aufruf()
        ergebnis.append(name + ":ohne-fehler")
    except aes.Fehlt:
        ergebnis.append(name + ":Fehlt")
    except Exception as e:
        ergebnis.append(name + ":" + type(e).__name__)
ergebnis.append(str(aes.selbsttest()))
print(" ".join(ergebnis))
"""

# Probe mit OpenSSL: Ein Paket „Crypto“, das beim Import auffällt, liegt vorn auf dem Suchpfad. argv: app-Ordner, Ordner mit dem Köder.
PROBE_MIT_OPENSSL = r"""
import sys
sys.path.insert(0, sys.argv[2])
sys.path.insert(0, sys.argv[1])
from daten import aes
if not aes.verfuegbar():
    print("kein-openssl")
    raise SystemExit
k, e = b"k" * 32, b"e" * 12
gut = aes.entschluesseln(k, e, aes.verschluesseln(k, e, b"Zeit")) == b"Zeit" and aes.selbsttest() and len(aes.ableiten(b"g", b"s" * 16, 2, 32)) == 32
print(gut, "Crypto" in sys.modules)
"""


def probe(test: unittest.TestCase, skript: str, *argumente: str) -> list:
    """Startet skript isoliert mit app-Ordner und argumente; Rückgabe der Wörter der Ausgabe."""
    lauf = subprocess.run([sys.executable, "-I", "-c", skript, os.path.join(WURZEL, "app"), *argumente],
                          capture_output=True, text=True, timeout=60)
    test.assertEqual(0, lauf.returncode, lauf.stderr[-800:])
    return lauf.stdout.split()


class ErsatzFuerOpensslErstBeiBedarf(unittest.TestCase):
    """aes.py nimmt pycryptodome nur als Ersatz, wo OpenSSL fehlt. Wo beides fehlt, bleibt die Meldung „AES fehlt“ sauber; wo OpenSSL da ist, wird nie gesucht."""

    def test_ohne_beides_sauber_fehlt(self):
        """Ohne OpenSSL und ohne pycryptodome: verfuegbar False, jede Nutzung meldet aes.Fehlt (kein TypeError aus dem leeren Ersatz)."""
        self.assertEqual(probe(self, PROBE_OHNE_OPENSSL),
                         ["False", "ableiten:Fehlt", "verschluesseln:Fehlt", "entschluesseln:Fehlt", "False"])

    def test_mit_openssl_wird_pycryptodome_nie_geladen(self):
        """Desktop, Android und Server rechnen weiter mit OpenSSL: Auch nach Ver- und Entschlüsseln und Ableiten wird „Crypto“ nicht importiert."""
        koeder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, koeder, True)
        os.makedirs(os.path.join(koeder, "Crypto"))
        with open(os.path.join(koeder, "Crypto", "__init__.py"), "w", encoding="utf-8") as f:
            f.write("raise SystemExit('Crypto geladen')\n")
        ausgabe = probe(self, PROBE_MIT_OPENSSL, koeder)
        if ausgabe == ["kein-openssl"]:
            self.skipTest("OpenSSL auf diesem Rechner nicht gefunden")
        self.assertEqual(ausgabe, ["True", "False"])


# Zweiter Satz Grenzfälle für den Vergleich Browser gegen Server: Wochen und Jahre über den Jahreswechsel, Urlaub, Dienstbefreiung stundenweise.
TAGE_ZWEI = (
    {"datum": "2024-12-30", "ho": "", "dst": "", "art": "urlaub"},            # Urlaub vor Neujahr, KW 1/2025
    {"datum": "2024-12-31", "ho": "", "dst": "", "art": "urlaub"},
    {"datum": "2025-01-02", "ho": "", "dst": "", "art": "urlaub"},            # Urlaub im neuen Jahr, gleiche Woche
    {"datum": "2024-03-29", "ho": "2:00", "dst": "", "art": ""},              # Karfreitag
    {"datum": "2024-03-04", "ho": "6:00", "dst": "", "art": "", "befreit": "2:00"},   # Dienstbefreiung stundenweise
    {"datum": "2024-03-07", "ho": "", "dst": "4:00", "art": "krank_dienst"},  # Krank im Dienst
    {"datum": "2024-02-29", "kommen": "05:30", "gehen": "21:00", "pause": "0:00"},   # Schalttag mit Kappzeit an beiden Enden
)
LESEN_ZWEI = ("/api/woche/2025/1", "/api/woche/2024/9", "/api/jahr/2024", "/api/jahr/2025", "/api/feiertage/2024",
              "/api/gleitzeit/verlauf/2024", "/api/krank/2024", "/api/monat/2024/3")


def eingeben_zwei(js) -> list:
    """Schickt TAGE_ZWEI über js und liest LESEN_ZWEI; Rückgabe [(Pfad, Status, Antwort)] in fester Folge."""
    ergebnis = [("PUT /api/tag " + t["datum"], js("PUT", "/api/tag", t)[0], None) for t in TAGE_ZWEI]   # Antwort trägt eine zufällige Rückgängig-ID
    return ergebnis + [(pfad, *js("GET", pfad)) for pfad in LESEN_ZWEI]


class GleicheZahlenUeberJahreswechsel(unittest.TestCase):
    """Woche 1/2025 über den Jahreswechsel, Jahreswerte, Feiertage, Gleitzeitverlauf und Krank-Liste: im Browser wie beim Server."""

    def server_ergebnis_zwei(self) -> list:
        """TAGE_ZWEI gegen einen frischen Dienst mit Anschluss."""
        ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ordner, True)
        httpd, _ = server.erstellen(ordner, 0)
        threading.Thread(target=httpd.serve_forever, kwargs=vorlage.SERVER_TAKT, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        port = httpd.server_address[1]
        return eingeben_zwei(lambda m, p, d=None: testhilfen.json_anfrage(port, m, p, d))

    def test_wochen_und_jahre_wie_beim_server(self):
        """Gleiche Antworten auf beiden Wegen; die Lesewege antworten mit 200 (sonst wäre „gleich“ nur gleich falsch)."""
        browser_frisch(self)
        im_browser = eingeben_zwei(browser_js)
        web_start.beenden()
        konfig.laden(vorlage.frisch())
        beim_server = self.server_ergebnis_zwei()
        for b, s in zip(im_browser, beim_server):
            with self.subTest(b[0]):
                self.assertEqual(b, s)
        for pfad, status, _ in im_browser[len(TAGE_ZWEI):]:
            with self.subTest("200 " + pfad):
                self.assertEqual(200, status)

    def test_woche_eins_reicht_ueber_den_jahreswechsel(self):
        """KW 1/2025 beginnt am 30.12.2024: Die Woche nennt Tage aus beiden Jahren."""
        browser_frisch(self)
        status, woche = browser_js("GET", "/api/woche/2025/1")
        text = json.dumps(woche)
        self.assertEqual(200, status)
        self.assertIn("2024-12-30", text)
        self.assertIn("2025-01-05", text)


# --- Schwerpunkt der Wiederaufnahme (Entscheidung des Entwicklers 14.12.2026 22:43): letzte Seite sofort aus dem Seitenspeicher ---
# Annahmen der Schnittstelle (rot, bis das Bauteam sie erfüllt; weicht es begründet ab, diese Tests anpassen):
# - Ladeanzeige mit dem Text „wird aktualisiert“ (role="status") in app/web oder mobil/web/start.js, erklärt in der Hilfe (hilfe.js).
# - Veralteter Stand trägt „Stand von …“; dafür merkt seiteMerken den Ortstag (nicht UTC) unter einem Schlüssel mit EIGEN + SEITEN_MERKER.
# - Bis zur Bereitschaft keine Schreibaktion: #inhalt ist „inert“ oder die zentrale Klick-Behandlung fragt die Bereitschaft ab.
# - Ein Zustand in ZUSTAENDE (werkzeuge/pruefen) mit „speicher“ im Namen zeigt den Start aus dem Speicher.
MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
LADEANZEIGE = "wird aktualisiert"
STAND_VON = "Stand von"
SEITEN_KEY = "ho_seite_"
WEB_DATEIEN = (("app", "web"), ("app", "web", "bausteine"), ("app", "web", "seiten"))

# Lädt grundlage.js in Node mit Attrappen (DOM als Proxy, Speicher als Map, feste Uhr in der Zeitzone TZ); argv: Datei, Zeitpunkt (ISO, Ortszeit), Programm.
NODE_RAHMEN = r"""
const fs = require("fs"), vm = require("vm");
const [datei, jetzt, programm] = process.argv.slice(1);         // node -e: argv[1] ist das erste Argument
const nichts = new Proxy(function () {}, {get: (t, k) => k === Symbol.toPrimitive ? () => "" : k === "then" ? undefined : nichts, apply: () => nichts, construct: () => nichts});
const daten = new Map();
const ls = new Proxy({getItem: k => daten.has(k) ? daten.get(k) : null, setItem: (k, v) => daten.set(k, String(v)), removeItem: k => daten.delete(k),
  key: i => [...daten.keys()][i], get length() { return daten.size; }},
  {ownKeys: () => [...daten.keys()], getOwnPropertyDescriptor: (t, k) => daten.has(k) ? {enumerable: true, configurable: true, value: daten.get(k)} : Reflect.getOwnPropertyDescriptor(t, k)});
const fest = new Date(jetzt).getTime();
class FesteUhr extends Date { constructor(...a) { a.length ? super(...a) : super(fest); } static now() { return fest; } }
const ctx = {localStorage: ls, location: {pathname: "/", hash: "#/start", search: ""}, document: nichts, window: nichts, navigator: nichts, console,
  setTimeout: () => 0, setInterval: () => 0, clearTimeout() {}, clearInterval() {}, addEventListener() {}, fetch: () => new Promise(() => {}),
  Date: FesteUhr, JSON, Object, Array, Promise, Math, URL, Intl, Set, Map, RegExp, String, Number, Boolean, Error, Symbol, encodeURIComponent, decodeURIComponent};
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(datei, "utf8"), ctx);
vm.runInContext(programm, ctx);
console.log(JSON.stringify(Object.fromEntries(daten)));
"""


def web_texte() -> str:
    """Alle Skripte der Oberfläche (app/web, bausteine, seiten) und mobil/web/start.js als ein Text."""
    teile = [lesen("mobil", "web", "start.js")]
    for ordner in WEB_DATEIEN:
        pfad = os.path.join(WURZEL, *ordner)
        teile += [lesen(*ordner, n) for n in sorted(os.listdir(pfad)) if n.endswith(".js")]
    return "\n".join(teile)


def funktion_in(text: str, name: str) -> str:
    """Rumpf der Funktion name in text (bis zur nächsten Funktion oder Konstante gleicher Einrückung); AssertionError, wenn sie fehlt."""
    treffer = re.search(r"^([ \t]*)(?:async )?function " + re.escape(name) + r"\(.*?(?=^\1(?:async )?function |^\1const |^\1let |\Z)", text, re.M | re.S)
    if not treffer:
        raise AssertionError(f"Funktion {name} fehlt")
    return treffer.group(0)


def speicher_nach(test: unittest.TestCase, jetzt: str, programm: str) -> dict:
    """Führt programm nach dem Laden von grundlage.js in Node aus, Uhr fest auf jetzt (Ortszeit Europe/Berlin); Rückgabe der Speicher."""
    umgebung = dict(os.environ, TZ="Europe/Berlin")
    lauf = subprocess.run(["node", "-e", NODE_RAHMEN, os.path.join(WURZEL, "app", "web", "grundlage.js"), jetzt, programm],
                          capture_output=True, text=True, encoding="utf-8", env=umgebung, timeout=60)
    test.assertEqual(0, lauf.returncode, lauf.stderr[-800:])
    return json.loads(lauf.stdout.strip().splitlines()[-1])


def schreiben_gesperrt(js: str) -> bool:
    """True, wenn #inhalt beim Start „inert“ wird oder die zentrale Klick-Behandlung (closest("[data-klick]")) die Bereitschaft abfragt."""
    inhalt_inert = re.search(r"inhalt[^\n]{0,80}\binert\b|\binert\b[^\n]{0,80}inhalt", js)
    klick = js.find('closest("[data-klick]")')
    return bool(inhalt_inert or (klick >= 0 and re.search(r"\bbereit\b|BEREIT", js[max(0, klick - 400):klick + 400])))


def gemerkte_seiten(speicher: dict) -> dict:
    """Nur die Einträge des Seitenspeichers (Schlüssel mit SEITEN_KEY)."""
    return {k: v for k, v in speicher.items() if k.startswith(SEITEN_KEY)}


class StartAusDemSpeicher(unittest.TestCase):
    """Beim Start steht die zuletzt gesehene Seite sofort da, mit sichtbarer Ladeanzeige, bis der Rechenkern bereit ist."""

    def setUp(self):
        """Alle Skripte der Oberfläche als ein Text."""
        self.js = web_texte()

    def test_ladeanzeige_mit_status(self):
        """Die Ladeanzeige sagt „wird aktualisiert“ und ist für den Screenreader eine Statusmeldung."""
        stelle = self.js.lower().find(LADEANZEIGE)
        self.assertGreaterEqual(stelle, 0, "Ladeanzeige „wird aktualisiert“ fehlt")
        umkreis = self.js[max(0, stelle - 600):stelle + 600]
        self.assertRegex(umkreis, r'role[=:"\s,]+"?status|aria-live', "Ladeanzeige ohne Status für den Screenreader")

    def test_veralteter_stand_markiert(self):
        """Ein Stand eines anderen Tages trägt „Stand von …“ (außerhalb der Hilfe; dort steht „Stand von heute“ schon in anderem Sinn)."""
        ohne_hilfe = self.js.replace(lesen("app", "web", "seiten", "hilfe.js"), "")
        self.assertTrue(STAND_VON in ohne_hilfe, "„Stand von …“ fehlt außerhalb der Hilfe")

    def test_schreiben_bis_zur_bereitschaft_gesperrt(self):
        """Solange nur die gemerkte Seite steht, nimmt die Seite keine Schreibaktion an: #inhalt „inert“ oder die Klick-Behandlung prüft die Bereitschaft."""
        self.assertTrue(schreiben_gesperrt(self.js), "keine Sperre der Schreibaktionen bis zur Bereitschaft gefunden")

    def test_hilfe_erklaert_die_ladeanzeige(self):
        """Die Hilfe sagt, was „wird aktualisiert“ bedeutet."""
        self.assertTrue(LADEANZEIGE in lesen("app", "web", "seiten", "hilfe.js").lower(), "Hilfe erklärt „wird aktualisiert“ nicht")

    def test_zustand_fuer_die_design_pruefung(self):
        """ZUSTAENDE kennt den Start aus dem Speicher (Name mit „speicher“ oder „vorschau“); geprüft wird zentral."""
        ordner = os.path.join(WURZEL, "werkzeuge", "pruefen")
        texte = [lesen("werkzeuge", "pruefen", n) for n in os.listdir(ordner) if n.endswith(".mjs")]
        texte += [lesen("werkzeuge", "pruefen", "zustaende", n) for n in os.listdir(os.path.join(ordner, "zustaende")) if n.endswith(".mjs")]
        namen = re.findall(r"\[\s*[`\"']([a-z-]+/[^`\"'\n]+)[`\"']", "\n".join(texte))
        self.assertTrue([n for n in namen if "start" in n and ("speicher" in n or "vorschau" in n) and "voll" not in n], "Zustand Start aus dem Speicher fehlt")

    def test_nur_eigener_speicher(self):
        """Gemerkte Seiten kommen nur aus localStorage unter der eigenen Vorsilbe: kein sessionStorage, keine Adresse, kein Fenster-Name als Quelle."""
        self.assertNotRegex(self.js, r"sessionStorage[^\n]*" + SEITEN_KEY + "|window\\.name|postMessage\\([^)]*" + SEITEN_KEY)

    def test_gegenprobe_sperre_fehlt_faellt_auf(self):
        """Gegenprobe: Die Sperre des Blatts (inert auf body.children) zählt nicht, nur eine Sperre von #inhalt oder im Klick."""
        self.assertFalse(schreiben_gesperrt("function blattSperre(offen) { for (const k of document.body.children) k.inert = offen; }\n"
                                            'const a = e.target.closest("[data-klick]"); AKTIONEN[a.dataset.klick]();'))


class PersonVorDemSpeicher(unittest.TestCase):
    """Keine Seite einer anderen Person: Die Personenprüfung läuft vor jeder Anzeige aus dem Speicher und leert ihn bei Wechsel und Abmeldung."""

    def test_anlauf_prueft_die_person_vor_dem_ersten_zeichnen(self):
        """In anlauf.js steht personPruefen vor dem ersten zeigen( und vor jedem Lesen des Seitenspeichers."""
        anlauf = lesen("app", "web", "anlauf.js")
        p = anlauf.find("personPruefen(")
        self.assertGreaterEqual(p, 0)
        spaeter = [m.start() for m in re.finditer(r"\bzeigen\(|SEITEN_MERKER|" + SEITEN_KEY + r"|speicher\.l\(merk", anlauf)]
        self.assertTrue(all(p < s for s in spaeter), "Seite aus dem Speicher vor der Personenprüfung")

    def test_start_js_liest_den_speicher_erst_nach_der_person(self):
        """Liest start.js den Seitenspeicher selbst (vor anlauf.js und dessen personPruefen), dann vergleicht es vorher die angemeldete Person
        mit der gemerkten (MERKER_ALT, ho_person) und zeigt bei abgelaufener Anmeldung (null) nichts."""
        start = lesen("mobil", "web", "start.js")
        if not re.search(SEITEN_KEY + "|SEITEN_MERKER", start):
            self.skipTest("start.js liest den Seitenspeicher nicht selbst")
        self.assertRegex(start, r"getItem\([^)]*MERKER_ALT[^)]*\)[^;\n]*(?:!==?|===?)\s*person|person\s*(?:!==?|===?)[^;\n]*getItem\([^)]*MERKER_ALT",
                         "kein Vergleich der Person mit der gemerkten vor dem Zeigen")
        los = los_teil(start)
        halt_null, erste = los.find("person === null"), re.search(r"seite|SEITEN|speicher", los[los.find("personFeststellen()"):], re.I)
        self.assertGreaterEqual(halt_null, 0)
        self.assertTrue(erste is None or halt_null < los.find("personFeststellen()") + erste.start(), "Seitenspeicher vor dem Abbruch bei null")

    @MIT_NODE
    def test_personenwechsel_leert_die_gemerkten_seiten(self):
        """Person a merkt eine Seite, dann meldet sich b an: Keine Seite von a bleibt."""
        speicher = speicher_nach(self, "2024-06-03T10:00:00",
                                 'personPruefen("a"); seiteMerken("ho_seite_#/start", "<p>von a</p>"); personPruefen("b");')
        self.assertEqual({}, gemerkte_seiten(speicher))

    @MIT_NODE
    def test_abmeldung_leert_die_gemerkten_seiten(self):
        """Ohne Anmeldung (Cookie fehlt) bleibt keine Seite der vorigen Person."""
        speicher = speicher_nach(self, "2024-06-03T10:00:00",
                                 'personPruefen("a"); seiteMerken("ho_seite_#/start", "<p>von a</p>"); personPruefen("");')
        self.assertEqual({}, gemerkte_seiten(speicher))

    @MIT_NODE
    def test_gegenprobe_gleiche_person_behaelt_die_seite(self):
        """Gegenprobe: dieselbe Person behält ihre gemerkte Seite (sonst prüften die beiden Tests davor nichts)."""
        speicher = speicher_nach(self, "2024-06-03T10:00:00",
                                 'personPruefen("a"); seiteMerken("ho_seite_#/start", "<p>von a</p>"); personPruefen("a");')
        self.assertIn("<p>von a</p>", json.dumps(gemerkte_seiten(speicher), ensure_ascii=False))

    def test_demo_wechsel_leert_die_gemerkten_seiten(self):
        """Eine in der Demo gemerkte Seite erscheint nach dem Abschalten nicht als echter Stand."""
        self.assertIn("seitenCacheLeeren()", funktion_in(lesen("app", "web", "demo.js"), "demoCookie"))


@MIT_NODE
class TagDerGemerktenSeite(unittest.TestCase):
    """„Stand von …“ braucht den Zeitpunkt, an dem die Seite gemerkt wurde (Form frei: Datum, Zeitstempel); geprüft wird ohne Formatvorgabe:
    Zwei Zeitpunkte am selben UTC-Tag, aber an verschiedenen Ortstagen, müssen verschieden gemerkt werden, sonst fehlte der Tag (oder er wäre der UTC-Tag)."""

    def merken_um(self, jetzt: str) -> dict:
        """Seitenspeicher nach seiteMerken zur Ortszeit jetzt (Europe/Berlin)."""
        return gemerkte_seiten(speicher_nach(self, jetzt, 'seiteMerken("ho_seite_#/start", "<p>x</p>");'))

    def assertVerschieden(self, vorher: str, nachher: str):
        """Merken um vorher und um nachher (Ortszeit, verschiedene Ortstage) ergibt verschiedene Einträge."""
        a, b = self.merken_um(vorher), self.merken_um(nachher)
        self.assertNotEqual(a, b, f"Seitenspeicher trägt keinen Zeitpunkt: {json.dumps(a)[:200]}")

    def test_jahreswechsel(self):
        """31.12.2024 23:30 und 01.01.2025 00:30 Ortszeit (beide 31.12. in UTC)."""
        self.assertVerschieden("2024-12-31T23:30:00", "2025-01-01T00:30:00")

    def test_schalttag(self):
        """28.02.2024 23:59 und 29.02.2024 00:10 Ortszeit."""
        self.assertVerschieden("2024-02-28T23:59:00", "2024-02-29T00:10:00")

    def test_sommerzeit_mitternacht(self):
        """30.06.2024 23:50 und 01.07.2024 01:30 Ortszeit (UTC+2, beide 30.06. in UTC)."""
        self.assertVerschieden("2024-06-30T23:50:00", "2024-07-01T01:30:00")

    def test_gegenprobe_uhr_wirkt(self):
        """Gegenprobe: Die feste Uhr greift in Node (TZ beachtet); sonst prüften die Tests davor nichts."""
        lauf = subprocess.run(["node", "-e", "console.log(new Date('2025-01-01T00:30:00').toISOString())"], capture_output=True, text=True,
                              env=dict(os.environ, TZ="Europe/Berlin"), timeout=60)
        self.assertEqual("2024-12-31T23:30:00.000Z", lauf.stdout.strip())


class NichtsDoppeltNachDemStart(unittest.TestCase):
    """Wartende Klicks aus der gemerkten Seite dürfen nach der Bereitschaft nichts doppelt buchen; der Dienst weist das Zweite ab."""

    def test_zweimal_kommen_bucht_einmal(self):
        """Zweimal „Kommen“ direkt nacheinander: das zweite wird abgewiesen, ohne Interna in der Meldung."""
        browser_frisch(self)
        erst, _ = browser_js("POST", "/api/stempel", {"aktion": "start", "art": "ho"})
        zweit, antwort = browser_js("POST", "/api/stempel", {"aktion": "start", "art": "ho"})
        self.assertEqual(200, erst)
        self.assertEqual(400, zweit)
        self.assertNotRegex(json.dumps(antwort, ensure_ascii=False), r"Traceback|File \"|\.py")

    def test_zweimal_gehen_bucht_einmal(self):
        """Zweimal „Gehen“: das zweite findet keine laufende Uhr und bucht nichts."""
        browser_frisch(self)
        browser_js("POST", "/api/stempel", {"aktion": "start", "art": "ho"})
        erst, _ = browser_js("POST", "/api/stempel", {"aktion": "stop"})
        zweit, _ = browser_js("POST", "/api/stempel", {"aktion": "stop"})
        self.assertIn(erst, (200, 400))                      # 0 Minuten am Stück dürfen abgewiesen werden, aber nie zweimal gebucht
        self.assertEqual(400, zweit)

    def test_gleicher_tag_zweimal_gleiche_zahlen(self):
        """Derselbe Tag zweimal gespeichert (gepufferter Klick): der Monat zeigt dieselben Zahlen wie nach einmal."""
        browser_frisch(self)
        tag = {"datum": "2024-02-29", "ho": "8:00", "dst": "", "art": ""}
        browser_js("PUT", "/api/tag", tag)
        _, einmal = browser_js("GET", "/api/monat/2024/2")
        browser_js("PUT", "/api/tag", tag)
        _, zweimal = browser_js("GET", "/api/monat/2024/2")
        self.assertEqual(einmal, zweimal)

    def test_schreiben_ohne_json_kopf_auch_nach_dem_start_abgelehnt(self):
        """Ein Klick aus der gemerkten Seite geht denselben Weg: ohne JSON-Kopf kein Schreiben."""
        browser_frisch(self)
        status, _, _ = web_start.anfrage("POST", "/api/stempel", "text/plain", "", json.dumps({"aktion": "start", "art": "ho"}).encode())
        self.assertNotEqual(200, status)
        _, stand = browser_js("GET", "/api/stempel")
        self.assertFalse(stand.get("laeuft") or stand.get("art"))


class MesswerteLetzteSeite(unittest.TestCase):
    """Der Abschnitt Z11 nennt die Messgrößen des Schwerpunkts: erste Seite sichtbar und bedienbar, kalt und warm."""

    def test_sichtbar_und_bedienbar_kalt_und_warm(self):
        """Beide Zeitpunkte und beide Lagen stehen im Abschnitt Z11."""
        abschnitt = z11_abschnitt()
        self.assertRegex(abschnitt, r"sichtbar")
        self.assertRegex(abschnitt, r"bedienbar")
        self.assertIn("kalt", abschnitt)
        self.assertIn("warm", abschnitt)

if __name__ == "__main__":
    unittest.main()
