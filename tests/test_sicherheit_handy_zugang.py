# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""S5 (Entscheidung des Entwicklers 09.12.2026): Oberflächen-Freigabe 8794. Der Code im QR gilt einmal und 10 Minuten und wird gegen ein eigenes
Geräte-Cookie getauscht (in geraet.json nur dessen Hash); Liste „Verbundene Handys“ mit Entfernen; das Cookie gilt 7 Tage nach der letzten
Nutzung (gleitend). Nur Wegwerf-Ordner und 127.0.0.1."""
import hashlib
import http.client
import json
import os
import tempfile
import threading
import time
import unittest
import unittest.mock
import urllib.request

import server
from daten import sicherung
from routen import anschluesse
from tests.vorlage import SERVER_TAKT
import socket
import sys
from datetime import datetime, timedelta
from unittest import mock
from tests import webtext


class MitFreigabe(unittest.TestCase):
    """Desktop mit eingeschalteter Oberflächen-Freigabe auf einem freien Anschluss von 127.0.0.1."""

    def setUp(self):
        """Startet den Dienst, schaltet 8794 (umgebogen) ein und merkt den Code."""
        t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(t.cleanup)
        alt = os.environ.get("HO_PLATTFORM")
        self.addCleanup(lambda: os.environ.pop("HO_PLATTFORM", None) if alt is None else os.environ.__setitem__("HO_PLATTFORM", alt))
        os.environ["HO_PLATTFORM"] = "desktop"
        for name, wert in (("netz_adresse", "127.0.0.1"), ("eigene_adressen", ["127.0.0.1"])):
            netz = unittest.mock.patch.object(anschluesse, name, return_value=wert)
            netz.start()
            self.addCleanup(netz.stop)
        port, anschluesse.OBERFLAECHE_PORT = anschluesse.OBERFLAECHE_PORT, 0
        self.addCleanup(setattr, anschluesse, "OBERFLAECHE_PORT", port)
        self.daten = os.path.join(t.name, "daten")
        self.httpd, _ = server.erstellen(self.daten, 0)
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        self.addCleanup(anschluesse.oberflaeche_schalten, None, self.daten, False)
        self.assertEqual(self.app("PUT", "/api/abgleich", {"oberflaeche": True})[0], 200)
        self.port = anschluesse._oberflaeche["dienst"].server_address[1]

    def app(self, methode, pfad, daten=None):
        """Anfrage an die App selbst (Rechner) -> (Status, JSON)."""
        a = urllib.request.Request(f"http://127.0.0.1:{self.httpd.server_address[1]}{pfad}", data=json.dumps(daten).encode() if daten is not None else None,
                                   method=methode, headers={"Content-Type": "application/json"} if daten is not None else {})
        try:
            with urllib.request.urlopen(a, timeout=10) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            with e:
                return e.code, json.loads(e.read() or b"{}")

    def handy(self, methode, pfad, keks="", daten=None):
        """Anfrage an 8794 wie vom Handy -> (Status, Set-Cookie, Körper)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        kopf = {**({"Cookie": keks} if keks else {}), **({"Content-Type": "application/json"} if daten is not None else {})}
        c.request(methode, pfad, body=json.dumps(daten) if daten is not None else None, headers=kopf)
        r = c.getresponse()
        inhalt = r.read()
        c.close()
        return r.status, r.getheader("Set-Cookie") or "", inhalt

    def code(self):
        """Der Code aus dem QR (wie ihn die Karte am Rechner zeigt)."""
        return anschluesse.oberflaeche_stand(self.daten)["adresse"].split("?z=")[1]

    def einloesen(self):
        """Tauscht einen frischen Code -> Cookie „name=wert“."""
        s, keks, _ = self.handy("GET", "/?z=" + self.code())
        self.assertEqual(s, 303)
        return keks.split(";")[0]


class CodeGiltEinmalUndKurz(MitFreigabe):
    """Der Code im QR gilt einmal und HANDY_CODE_DAUER Sekunden."""

    def test_zweiter_aufruf_mit_demselben_code_403(self):
        code = self.code()
        self.assertEqual(self.handy("GET", "/?z=" + code)[0], 303)
        self.assertEqual(self.handy("GET", "/?z=" + code)[0], 403)
        self.assertNotEqual(self.code(), code)                                   # die Karte zeigt danach einen neuen Code

    def test_abgelaufener_code_403(self):
        code = self.code()
        spaeter = time.time() + anschluesse.HANDY_CODE_DAUER + 1
        with unittest.mock.patch.object(anschluesse.time, "time", return_value=spaeter):
            status, _, inhalt = self.handy("GET", "/?z=" + code)
        self.assertEqual(status, 403)
        self.assertIn(anschluesse.HANDY_CODE_UNGUELTIG, inhalt.decode())          # sagt, was zu tun ist, statt nur „Kein Zugang“

    def test_cookie_sieben_tage_und_nur_hash_in_geraet_json(self):
        s, keks, _ = self.handy("GET", "/?z=" + self.code())
        self.assertIn(f"Max-Age={anschluesse.HANDY_COOKIE_DAUER}", keks)
        self.assertEqual(anschluesse.HANDY_COOKIE_DAUER, 7 * 24 * 3600)
        wert = keks.split(";")[0].split("=", 1)[1]
        with open(os.path.join(self.daten, sicherung.GERAET_DATEI), encoding="utf-8") as f:
            roh = f.read()
        self.assertNotIn(wert, roh)
        self.assertIn(hashlib.sha256(wert.encode()).hexdigest(), roh)
        self.assertEqual(self.handy("GET", "/api/version", self.einloesen())[0], 200)


class VerbundeneHandys(MitFreigabe):
    """Liste am Rechner, Entfernen je Handy; das Handy selbst sieht und ändert die Liste nicht."""

    def test_liste_ohne_hash_und_entfernen(self):
        a, b = self.einloesen(), self.einloesen()
        handys = self.app("GET", "/api/abgleich")[1]["oberflaeche"]["handys"]
        self.assertEqual(len(handys), 2)
        self.assertEqual({k for h in handys for k in h}, {"id", "name", "seit", "zuletzt"})
        erstes = next(h["id"] for h in handys)
        self.assertEqual(self.app("POST", "/api/abgleich/handy-entfernen", {"id": erstes})[0], 200)
        status = sorted(self.handy("GET", "/api/version", k)[0] for k in (a, b))
        self.assertEqual(status, [200, 403])                                     # nur das entfernte Handy ist draußen

    def test_handy_kann_liste_nicht_aendern(self):
        keks = self.einloesen()
        self.assertNotIn("oberflaeche", json.loads(self.handy("GET", "/api/abgleich", keks)[2]))
        hid = self.app("GET", "/api/abgleich")[1]["oberflaeche"]["handys"][0]["id"]
        self.assertEqual(self.handy("POST", "/api/abgleich/handy-entfernen", keks, {"id": hid})[0], 403)

    def test_unbekannte_id_400(self):
        for falsch in ("gibt-es-nicht", 5, None):
            self.assertEqual(self.app("POST", "/api/abgleich/handy-entfernen", {"id": falsch})[0], 400, falsch)

    def test_neu_einschalten_wirft_alle_handys_raus(self):
        keks = self.einloesen()
        self.assertEqual(self.app("PUT", "/api/abgleich", {"oberflaeche": False})[0], 200)
        self.assertEqual(self.app("PUT", "/api/abgleich", {"oberflaeche": True})[0], 200)
        self.port = anschluesse._oberflaeche["dienst"].server_address[1]
        self.assertEqual(self.handy("GET", "/api/version", keks)[0], 403)


class GleitendSiebenTage(MitFreigabe):
    """Das Cookie gilt 7 Tage nach der letzten Nutzung; einmal am Tag wird es neu gesetzt."""

    def test_nach_einem_tag_neu_gesetzt(self):
        keks = self.einloesen()
        spaeter = time.time() + anschluesse.HANDY_VERLAENGERN + 1
        with unittest.mock.patch.object(anschluesse.time, "time", return_value=spaeter):
            s, neu, _ = self.handy("GET", "/api/version", keks)
        self.assertEqual(s, 200)
        self.assertIn(f"Max-Age={anschluesse.HANDY_COOKIE_DAUER}", neu)
        self.assertEqual(neu.split(";")[0], keks)                               # derselbe Wert, nur länger gültig

    def test_ohne_nutzung_nach_sieben_tagen_403(self):
        keks = self.einloesen()
        spaeter = time.time() + anschluesse.HANDY_COOKIE_DAUER + 1
        with unittest.mock.patch.object(anschluesse.time, "time", return_value=spaeter):
            self.assertEqual(self.handy("GET", "/api/version", keks)[0], 403)

    def test_cookie_gilt_nur_an_der_adresse_des_einloesens(self):
        keks = self.einloesen()
        liste = sicherung.geraet_lesen(self.daten)["oberflaeche_handys"]
        self.assertEqual(liste[0]["host"], f"127.0.0.1:{self.port}")
        sicherung.geraet_aendern(self.daten, oberflaeche_handys=[{**h, "host": "192.0.2.7:8794"} for h in liste])
        self.assertEqual(self.handy("GET", "/api/version", keks)[0], 403)      # mitgenommen an eine andere Adresse: kein Zugang

    def test_innerhalb_eines_tages_kein_neues_cookie(self):
        keks = self.einloesen()
        self.assertEqual(self.handy("GET", "/api/version", keks)[1], "")

    def test_abgelaufene_handys_nicht_mehr_in_der_liste(self):
        """Ein Handy, dessen Cookie abgelaufen ist, steht nicht mehr unter „Verbundene Handys“ und fällt beim nächsten Einlösen weg."""
        self.einloesen()
        spaeter = time.time() + anschluesse.HANDY_COOKIE_DAUER + 1
        with unittest.mock.patch.object(anschluesse.time, "time", return_value=spaeter):
            self.assertEqual(anschluesse.handys(self.daten), [])
            self.assertIsNotNone(anschluesse.handy_einloesen(self.daten, anschluesse.handy_code(self.daten), "127.0.0.1:1"))
        self.assertEqual(len(sicherung.geraet_lesen(self.daten)["oberflaeche_handys"]), 1)



class DatenschutzStimmt(unittest.TestCase):
    """Die Datenschutz-Aussage der Hilfe nennt die Zahlen aus den Konstanten (Platzhalter) und sagt richtig, was ohne Nachweis herausgeht."""

    def lesen(self, *teile):
        """Inhalt einer Datei unter app/web."""
        with open(os.path.join(os.path.dirname(server.__file__), "web", *teile), encoding="utf-8") as f:
            return f.read()

    def test_platzhalter_statt_fester_zahlen(self):
        hilfe = self.lesen("seiten", "hilfe.js")
        for platzhalter in ("{handy_code_minuten} Minuten", "{handy_tage} Tage nach der letzten Nutzung", "mindestens {sync_passwort_min} Zeichen"):
            self.assertIn(platzhalter, hilfe)
        self.assertNotIn("weder die Liste noch eine Datei", hilfe)
        self.assertIn("nur die Liste mit Namen und Prüfsummen", hilfe)
        self.assertIn("die Kennung des Routers, nur auf diesem Gerät", hilfe)
        self.assertIn("Er gilt nur einmal und höchstens {handy_code_minuten} Minuten. Beim Scannen bekommt das Handy einen eigenen Schlüssel", hilfe)   # nicht erst nach Ablauf

    def test_karte_zeigt_neuen_code_von_selbst(self):
        """Nach Ablauf oder Nutzung des Codes lädt der QR-Takt die Karte neu: Sie sagt, dass sie dann von selbst einen neuen zeigt."""
        karte = self.lesen("darstellung.js")
        self.assertNotIn("Danach die Seite neu öffnen", karte)
        self.assertIn("Minuten und nur für ein Handy. Danach zeigt die Kachel von selbst einen neuen.", karte)

    def test_js_konstanten_wie_python(self):
        grundlage = self.lesen("grundlage.js")
        self.assertIn(f"const HANDY_CODE_MINUTEN = {anschluesse.HANDY_CODE_DAUER // 60};", grundlage)
        self.assertIn(f"const HANDY_TAGE = {anschluesse.HANDY_COOKIE_DAUER // 86400};", grundlage)
        self.assertIn(f"const SYNC_PASSWORT_MIN = {sicherung.SYNC_PASSWORT_MIN};", grundlage)


class QrKarteBleibtAktuell(unittest.TestCase):
    """Ist der QR für 8794 offen, lädt die Karte alle QR_TAKT ms neu (neuer Code nach Ablauf, „Verbundene Handys“ aktuell); nur bei sichtbarer
    Seite und ohne laufende Eingabe in der Karte (Runde 1 der Prüfung 10.12.2026)."""

    def lauf(self, offen: bool, versteckt: bool = False, eingabe: bool = False, getippt: bool = False, aufgeklappt: bool = False) -> dict:
        """Führt qrTaktStellen in Node mit nachgebautem Zeitgeber aus, löst den Zeitgeber einmal aus und meldet Neuladen und neue Zeitgeber.
        eingabe: ein Feld der Karte hat den Fokus; getippt: ein Feld hat ohne Fokus einen geänderten Wert; aufgeklappt: details offen oder Fehlermeldung da."""
        import shutil
        import subprocess
        if not shutil.which("node"):
            self.skipTest("node fehlt")
        from tests.test_einheitlich_p1 import funktion
        from tests.webtext import lesen
        quelle = lesen("darstellung.js")
        js = quelle[quelle.index("const QR_TAKT ="):quelle.index("function qrTaktStellen(")] + funktion(quelle, "qrTaktStellen")
        prog = "\n".join([
            "let zeitgeber = [], neu = 0; const setTimeout = (f, ms) => { zeitgeber.push([f, ms]); return zeitgeber.length; }, clearTimeout = () => {};",
            f"const knopf = {{matches: () => false}}, feld = {{value: {json.dumps('pw' if getippt else '')}, defaultValue: '', matches: () => true}}, document = {{hidden: {json.dumps(versteckt)}, activeElement: {'feld' if eingabe else 'knopf'}}};",
            f"const box = {{contains: e => e === feld || e === knopf, querySelectorAll: () => [feld], querySelector: () => {'({})' if aufgeklappt else 'null'}}}, $ = () => box;",
            "async function syncKarte() { neu++; }",
            js, f"qrTaktStellen({json.dumps(offen)}); const n = zeitgeber.length; if (n) zeitgeber[0][0]();",
            "console.log(JSON.stringify({gestellt: n, ms: n ? zeitgeber[0][1] : 0, neu, wieder: zeitgeber.length - n}));"])
        lauf = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        return json.loads(lauf.stdout)

    def test_offen_laedt_nach_dem_takt_neu(self):
        self.assertEqual(self.lauf(True), {"gestellt": 1, "ms": 30000, "neu": 1, "wieder": 0})

    def test_ohne_qr_kein_zeitgeber(self):
        self.assertEqual(self.lauf(False)["gestellt"], 0)

    def test_versteckt_oder_bei_eingabe_nicht_neu_aber_wieder_gestellt(self):
        for art in ({"versteckt": True}, {"eingabe": True}, {"getippt": True}, {"aufgeklappt": True}):
            with self.subTest(**art):
                self.assertEqual(self.lauf(True, **art), {"gestellt": 1, "ms": 30000, "neu": 0, "wieder": 1})

    def aufgeklappt_lauf(self, offen_ids: list) -> dict:
        """qrTaktStellen mit echter Auswahl aus karteInArbeit: Die Attrappe wertet genau die Selektoren der App aus (sonst Fehler) und kennt
        details mit id; offen_ids: ids der aufgeklappten details. -> wie lauf()."""
        import shutil
        import subprocess
        if not shutil.which("node"):
            self.skipTest("node fehlt")
        from tests.test_einheitlich_p1 import funktion
        from tests.webtext import lesen
        quelle = lesen("darstellung.js")
        js = quelle[quelle.index("const QR_TAKT ="):quelle.index("function qrTaktStellen(")] + funktion(quelle, "qrTaktStellen")
        prog = "\n".join([
            "let zeitgeber = [], neu = 0; const setTimeout = (f, ms) => { zeitgeber.push([f, ms]); return zeitgeber.length; }, clearTimeout = () => {};",
            f"const OFFEN = {json.dumps(offen_ids)}, document = {{hidden: false, activeElement: null}};",
            "const AUSWAHL = {'details[open]:not(#sync-andere)': () => OFFEN.some(id => id !== 'sync-andere'), '[id$=-meldung] .fehler': () => false};",
            "const box = {contains: () => false, querySelectorAll: () => [], querySelector: s => s.split(', ').some(t => { if (!AUSWAHL[t]) throw new Error('Selektor ' + t); return AUSWAHL[t](); }) ? {} : null}, $ = () => box;",
            "async function syncKarte() { neu++; }",
            js, "qrTaktStellen(true); const n = zeitgeber.length; if (n) zeitgeber[0][0]();",
            "console.log(JSON.stringify({gestellt: n, ms: n ? zeitgeber[0][1] : 0, neu, wieder: zeitgeber.length - n}));"])
        lauf = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        return json.loads(lauf.stdout)

    def test_anderen_speicherort_offen_haelt_den_takt_nicht_an(self):
        """Merge 10.12.2026: „Anderen Speicherort einrichten“ (#sync-andere) merkt sich syncKarte selbst; offen darf es das Neuladen nicht
        dauerhaft aufhalten. Ein anderes aufgeklapptes details (etwa „Passwort neu festlegen“) hält die Karte weiter fest."""
        self.assertEqual(self.aufgeklappt_lauf(["sync-andere"]), {"gestellt": 1, "ms": 30000, "neu": 1, "wieder": 0})
        self.assertEqual(self.aufgeklappt_lauf(["sync-andere", "pw-neu"]), {"gestellt": 1, "ms": 30000, "neu": 0, "wieder": 1})

    def test_karte_stellt_den_zeitgeber(self):
        from tests.test_einheitlich_p1 import funktion
        from tests.webtext import lesen
        self.assertIn("qrTaktStellen(!!s.oberflaeche?.qr)", funktion(lesen("darstellung.js"), "syncKarte"))

    def ablauf(self, schritte: str) -> dict:
        """Echter Ablauf in Node: syncSenden, syncBox, meldung, karteInArbeit und qrTaktStellen aus den Dateien der App. Die DOM-Attrappe leitet
        jede Antwort aus dem geschriebenen innerHTML der Meldungsfelder ab und wirft bei einem Selektor, den sie nicht kennt. syncKarte zeichnet wie
        die echte die Meldungsfelder neu (mit hinweis in #sync-meldung) und stellt den Zeitgeber. schritte: JS nach dem Aufbau; feuern() löst den
        zuletzt gestellten Zeitgeber aus. -> {neu: Aufrufe von syncKarte, offen: gestellte und nicht gelöschte Zeitgeber}."""
        import shutil
        import subprocess
        if not shutil.which("node"):
            self.skipTest("node fehlt")
        from tests.test_einheitlich_p1 import funktion
        from tests.webtext import lesen
        darstellung, sync = lesen("darstellung.js"), lesen(os.path.join("seiten", "sync.js"))
        zeile = lambda quelle, anfang: next(z for z in quelle.splitlines() if z.startswith(anfang))   # noqa: E731
        prog = "\n".join([
            "let zeitgeber = [], neu = 0; const setTimeout = f => zeitgeber.push({f, an: true}), clearTimeout = n => { if (zeitgeber[n - 1]) zeitgeber[n - 1].an = false; };",
            "const feuern = () => { const z = zeitgeber.filter(t => t.an).pop(); z.an = false; return z.f(); };",
            "const felder = {'#sync-meldung': {innerHTML: '', scrollIntoView() {}}, '#sync-netz-meldung': {innerHTML: '', scrollIntoView() {}}};",
            "const meldungen = () => Object.values(felder).map(f => f.innerHTML);",
            "const AUSWAHL = {'details[open]:not(#sync-andere)': () => false, '[id$=-meldung]:not(:empty)': () => meldungen().some(h => h !== ''),",
            "  '[id$=-meldung] .fehler': () => meldungen().some(h => h.includes('class=\"fehler\"'))};",
            "const box = {contains: () => false, querySelectorAll: s => { if (s !== 'input, textarea') throw new Error('Selektor ' + s); return []; },",
            "  querySelector: s => s.split(', ').some(t => { if (!AUSWAHL[t]) throw new Error('Selektor ' + t); return AUSWAHL[t](); }) ? {} : null};",
            "const document = {hidden: false, activeElement: null}, $ = s => s === '#sync-karte' ? box : felder[s] || null;",
            "const esc = t => String(t ?? ''), festText = t => t, seitenCacheLeeren = () => {}, PLATTFORM = 'desktop', WIEDERHOLEN_KENNUNG = 'x';",
            "const formFehler = (b, t) => { b.innerHTML = meldung(t); };",
            "let antwort = {oberflaeche: {qr: '<svg></svg>'}}; const api = async () => { if (antwort instanceof Error) throw antwort; return antwort; };",
            "async function syncKarte(s, hinweis) { neu++; for (const f of Object.values(felder)) f.innerHTML = '';",
            "  if (hinweis) felder['#sync-meldung'].innerHTML = `<p class=\"hinweis\">${esc(hinweis)}</p>`; qrTaktStellen(true); }",
            zeile(darstellung, "const meldung = "), zeile(sync, "const syncBox = "),
            darstellung[darstellung.index("const QR_TAKT ="):darstellung.index("function qrTaktStellen(")], funktion(darstellung, "qrTaktStellen"),
            funktion(sync, "syncSenden"),
            f"(async () => {{ {schritte}; console.log(JSON.stringify({{neu, offen: zeitgeber.filter(t => t.an).length}})); }})();"])
        lauf = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        return json.loads(lauf.stdout)

    def test_hinweis_nach_freigabe_haelt_den_takt_nicht_an(self):
        """Hauptweg: syncOberflaeche schreibt „Freigegeben …“ in #sync-netz-meldung; der Takt lädt die Karte trotzdem neu."""
        erg = self.ablauf("await syncSenden('PUT', '/abgleich', {oberflaeche: true}, 'Freigegeben. Jetzt den Code mit dem Handy scannen.', '#sync-netz-meldung');"
                          "await feuern()")
        self.assertEqual(erg, {"neu": 2, "offen": 1})

    def test_hinweis_der_hauptkarte_haelt_den_takt_nicht_an(self):
        """„Jetzt synchronisieren“ oder „Handy abmelden“: Der Hinweis steht in #sync-meldung."""
        self.assertEqual(self.ablauf("await syncSenden('POST', '/abgleich/jetzt', {}, 'Synchronisiert.'); await feuern()"), {"neu": 2, "offen": 1})

    def test_fehlermeldung_haelt_die_karte_fest(self):
        """Gegenprobe: Eine Fehlermeldung (formFehler) bleibt stehen, bis die Person etwas tut; der Takt versucht es später noch einmal."""
        erg = self.ablauf("await syncSenden('PUT', '/abgleich', {oberflaeche: true}, 'Freigegeben.', '#sync-netz-meldung');"
                          "antwort = new Error('Der Anschluss ist belegt.'); await syncSenden('PUT', '/abgleich', {}, 'x', '#sync-netz-meldung'); await feuern()")
        self.assertEqual(erg, {"neu": 1, "offen": 1})


# --- Sicherheit Welle 2 (16.12.2026, Bericht optimierung-1612/sicherheit.md, Funde 1 bis 3) ---------------------------------------------------

W2_FRIST_TEST = 1                                          # Sekunden: Kopf-Frist an 8794 im Test (statt OBERFLAECHE_KOPF_FRIST)
W2_WARTE_MAX = 30                                          # Sekunden: großzügige Obergrenze, bis die Trennung sichtbar sein muss (Last)
W2_TROPFEN = 0.3                                           # Sekunden zwischen zwei Kopf-Bytes des langsamen Geräts


class W2OberflaecheGrenzen(MitFreigabe):
    """Fund 1: 8794 hat eine Kopf-Frist, ein kurzes Zeitlimit vor gültigem Zugang und Plätze je Adresse wie 8793 (Slowloris im Heimnetz)."""

    def verbinden(self):
        """Rohe Verbindung zu 8794."""
        s = socket.create_connection(("127.0.0.1", self.port), timeout=10)
        self.addCleanup(s.close)
        return s

    @staticmethod
    def zu(s) -> bool:
        """Hat 8794 die Verbindung geschlossen (ohne zu antworten oder nach der Antwort)?"""
        try:
            while s.recv(4096):
                pass
            return True
        except (ConnectionError, socket.timeout):
            return isinstance(sys.exc_info()[1], ConnectionError)

    def test_tropfender_kopf_wird_nach_der_frist_getrennt(self):
        """Ein Gerät, das alle W2_TROPFEN Sekunden ein Byte des Kopfes schickt, hält die Verbindung nicht länger als die Kopf-Frist."""
        with mock.patch.object(anschluesse, "OBERFLAECHE_KOPF_FRIST", W2_FRIST_TEST, create=True):
            s = self.verbinden()
            s.sendall(b"GET / HTTP/1.1\r\n")
            beginn = time.monotonic()
            ende = beginn + W2_WARTE_MAX
            getrennt = False
            while time.monotonic() < ende and not getrennt:
                try:
                    s.sendall(b"X")
                except OSError:
                    getrennt = True
                time.sleep(W2_TROPFEN)
            s.settimeout(W2_WARTE_MAX)
            self.assertTrue(getrennt or self.zu(s))
            self.assertGreaterEqual(time.monotonic() - beginn, W2_FRIST_TEST - 0.1)   # nie vor der Frist getrennt

    def test_nach_gueltigem_zugang_gilt_keep_alive_laenger(self):
        """Mit gültigem Cookie bleibt die Verbindung über die Kopf-Frist hinaus für die nächste Anfrage offen."""
        keks = self.einloesen()
        with mock.patch.object(anschluesse, "OBERFLAECHE_KOPF_FRIST", W2_FRIST_TEST, create=True):
            c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
            self.addCleanup(c.close)
            for _ in range(2):
                c.request("GET", "/api/version", headers={"Cookie": keks})
                r = c.getresponse()
                r.read()
                self.assertEqual(r.status, 200)
                time.sleep(W2_FRIST_TEST + 0.5)

    def test_zeitlimit_vor_zugang_kurz(self):
        """Vor gültigem Zugang gilt OBERFLAECHE_ZEITLIMIT_VORHER statt der 120 s der Oberfläche."""
        klasse = anschluesse._oberflaeche["dienst"].RequestHandlerClass
        self.assertEqual(klasse.timeout, anschluesse.OBERFLAECHE_ZEITLIMIT_VORHER)
        self.assertLess(anschluesse.OBERFLAECHE_ZEITLIMIT_VORHER, server.Handler.timeout)

    def test_plaetze_je_adresse(self):
        """Hält eine Adresse alle ihre Plätze, wartet die nächste Verbindung ohne Faden und wird nach OBERFLAECHE_WARTEN ohne Antwort geschlossen."""
        with mock.patch.object(anschluesse, "OBERFLAECHE_JE_GERAET", 1, create=True), mock.patch.object(anschluesse, "OBERFLAECHE_WARTEN", 0.5, create=True):
            erste = self.verbinden()
            erste.sendall(b"GET / HTTP/1.1\r\n")
            time.sleep(0.3)
            zweite = self.verbinden()
            zweite.sendall(f"GET /api/version HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\n\r\n".encode())
            zweite.settimeout(5)
            self.assertEqual(zweite.recv(100), b"")


class W2HandyHoechstdauer(MitFreigabe):
    """Fund 2: Das Handy-Cookie gilt höchstens HANDY_HOECHSTDAUER ab dem Einlösen („seit“), auch wenn es täglich benutzt wird."""

    def seit_setzen(self, seit: str) -> None:
        """Setzt „seit“ aller Handys in geraet.json."""
        g = sicherung.geraet_lesen(self.daten)
        sicherung.geraet_aendern(self.daten, oberflaeche_handys=[{**h, "seit": seit} for h in g["oberflaeche_handys"]])

    def test_nach_hoechstdauer_neu_koppeln(self):
        keks = self.einloesen()
        self.assertEqual(self.handy("GET", "/api/version", keks)[0], 200)
        alt = datetime.now() - timedelta(seconds=anschluesse.HANDY_HOECHSTDAUER + 3600)
        self.seit_setzen(alt.isoformat(timespec="minutes"))
        self.assertEqual(self.handy("GET", "/api/version", keks)[0], 403)
        self.assertEqual(anschluesse.handys(self.daten), [])

    def test_kurz_vor_der_grenze_gilt_es(self):
        keks = self.einloesen()
        knapp = datetime.now() - timedelta(seconds=anschluesse.HANDY_HOECHSTDAUER - 3600)
        self.seit_setzen(knapp.isoformat(timespec="minutes"))
        self.assertEqual(self.handy("GET", "/api/version", keks)[0], 200)

    def test_seit_weit_in_der_zukunft_gilt_nicht(self):
        """Ein „seit“ mehr als einen Tag in der Zukunft (verstellte Uhr) verlängert das Cookie nicht über die Höchstdauer hinaus."""
        keks = self.einloesen()
        self.seit_setzen((datetime.now() + timedelta(days=2)).isoformat(timespec="minutes"))
        self.assertEqual(self.handy("GET", "/api/version", keks)[0], 403)

    def test_seit_eine_stunde_voraus_gilt(self):
        """Zeitumstellung im Herbst: „seit“ (Ortszeit) liegt bis zu einer Stunde voraus, das Handy bleibt verbunden."""
        keks = self.einloesen()
        self.seit_setzen((datetime.now() + timedelta(hours=1)).isoformat(timespec="minutes"))
        self.assertEqual(self.handy("GET", "/api/version", keks)[0], 200)

    def test_unlesbares_seit_gilt_nicht(self):
        keks = self.einloesen()
        self.seit_setzen("kein Datum")
        self.assertEqual(self.handy("GET", "/api/version", keks)[0], 403)

    def test_hoechstdauer_ist_30_tage_und_in_der_hilfe(self):
        self.assertEqual(anschluesse.HANDY_HOECHSTDAUER, 30 * 86400)
        grundlage = webtext.lesen("grundlage.js")
        self.assertIn(f"const HANDY_HOECHST_TAGE = {anschluesse.HANDY_HOECHSTDAUER // 86400};", grundlage)
        hilfe = webtext.lesen(os.path.join("seiten", "hilfe.js"))
        self.assertIn("{handy_hoechst_tage}", hilfe)
        self.assertIn("unverschlüsselt (http)", hilfe)


class W2SicherungNichtUeberHandy(MitFreigabe):
    """Fund 3: Über 8794 gibt es keinen Komplett-Export der Datenbank, die Übersicht der Sicherungen bleibt."""

    def test_sicherung_403(self):
        keks = self.einloesen()
        for pfad in ("/api/sicherung", "/api/sicherung/davor/vor-wiederherstellung-2030-01-01.db"):
            s, _, inhalt = self.handy("GET", pfad, keks)
            self.assertEqual(s, 403, pfad)
            self.assertNotIn(b"SQLite", inhalt)
        self.assertEqual(self.handy("GET", "/api/sicherung/info", keks)[0], 200)


if __name__ == "__main__":
    unittest.main()
