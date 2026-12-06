# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
import json
import os
import sys
from datetime import date, timedelta
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

import server
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))                # tests/webtext.py (bei „-m unittest tests.test_api“ nicht von selbst auf dem Pfad)
import webtext  # noqa: E402
from kern import regeln  # noqa: E402
from daten.profil_buero_homeoffice import NAME as BUERO_HOMEOFFICE                # Name des mitgelieferten Voreinstellungs-Profils (steht nur dort)
from tests.vorlage import SERVER_TAKT  # noqa: E402


class T(unittest.TestCase):
    """Prüft die HTTP-Schnittstelle gegen einen echten Server mit leerer Datenbank: Tage, Import, Urlaub, Profile, Abschnitte, Stempeluhr
    und Fehler."""
    @classmethod
    def setUpClass(cls):
        """Startet einen Server mit leerer Datenbank in einem Temp-Ordner auf einem freien Port."""
        cls.httpd, cls.db = server.erstellen(tempfile.mkdtemp(), 0)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        """Stoppt den Server."""
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def call(self, methode, pfad, daten=None):
        """Schickt eine Anfrage mit JSON-Kopf an den Server und liefert (Status, Kopfzeilen, Körper), auch bei HTTP-Fehlern."""
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{pfad}", method=methode,
                                     data=json.dumps(daten).encode() if daten is not None else None,
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, r.headers, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read()

    def js(self, *a):
        """Wie call, liefert aber (Status, JSON-Körper)."""
        s, h, b = self.call(*a)
        return s, json.loads(b)

    def test_health_und_start(self):
        s, d = self.js("GET", "/health")                                    # Debugging 29.11.2026: dazu Alter der Nachtsicherung und freier Platz
        self.assertEqual((s, d["ok"], d["version"], d["alter_nachtsicherung_stunden"]), (200, True, server.VERSION, None))
        s, h, b = self.call("GET", "/")
        self.assertEqual(s, 200)
        self.assertIn(b"text/html", h["Content-Type"].encode())
        self.assertEqual(self.call("GET", "/../server.py")[0], 404)

    def test_tag_eintragen_und_fehler(self):
        s, r = self.js("PUT", "/api/tag", {"datum": "2027-01-04", "ho": "24:01", "dst": ""})
        self.assertEqual(s, 400)
        self.assertIn("Ungültige Zeit", r["fehler"])
        s, r = self.js("PUT", "/api/tag", {"datum": "2027-01-04", "ho": "7:45", "dst": "", "art": "", "notiz": "x"})
        self.assertEqual(s, 200)
        s, m = self.js("GET", "/api/monat/2027/1")
        self.assertEqual(m["tage"][3]["ho"], "07:45")
        self.assertEqual(m["text"]["quote"], "100,00 %")
        self.assertTrue(m["rot"])
        self.assertEqual(self.js("PUT", "/api/tag", {"datum": "morgen"})[0], 400)
        self.assertEqual(self.js("PUT", "/api/tag", {"datum": "2027-01-05", "art": "gibtsnicht"})[0], 400)

    def test_sammelimport(self):
        tage = [{"datum": "2028-03-01", "ho": "8:00", "dst": "", "art": "", "notiz": ""},
                {"datum": "2028-03-02", "ho": "", "dst": "", "art": "urlaub", "notiz": "Reise"}]
        self.assertEqual(self.js("POST", "/api/tage", {"tage": tage}), (200, {"ok": True, "tage": 2}))
        s, m = self.js("GET", "/api/monat/2028/3")
        self.assertEqual((m["tage"][0]["ho"], m["tage"][1]["art"]), ("08:00", "urlaub"))
        # ein fehlerhafter Tag: nichts wird geschrieben
        schlecht = [{"datum": "2028-04-03", "ho": "8:00"}, {"datum": "2028-04-04", "ho": "99:99"}]
        self.assertEqual(self.js("POST", "/api/tage", {"tage": schlecht})[0], 400)
        self.assertEqual(self.js("GET", "/api/monat/2028/4")[1]["tage"][2]["ho"], "")
        self.assertEqual(self.js("POST", "/api/tage", {"tage": [{"datum": "2028-04-03", "art": "angespart"}]})[0], 400)

    def test_sammelimport_hat_dieselben_grenzen_wie_ein_einzelner_tag(self):
        """SecOps 18.11.2026: Der Sammel-Import nahm über 10 Stunden ohne Freigabe und mehr Gleittage als erlaubt an und verlor Uhrzeiten und Attest."""
        self.assertEqual(self.js("POST", "/api/tage", {"tage": [{"datum": "2031-03-03", "ho": "11:00"}]})[0], 400)
        self.assertEqual(self.js("POST", "/api/tage", {"tage": [{"datum": "2031-03-03", "ho": "11:00", "freigabe": True}]})[0], 200)
        self.assertTrue(self.js("GET", "/api/monat/2031/3")[1]["tage"][2]["freigabe"])
        self.assertEqual(self.js("POST", "/api/tage", {"tage": [{"datum": "2031-03-04", "kommen": "07:00", "gehen": "15:30", "pause": "0:30"}]})[0], 200)
        self.assertEqual(self.js("GET", "/api/monat/2031/3")[1]["tage"][3]["kommen"], "07:00")
        werktage = [d for d in (date(2032, 1, 1) + timedelta(days=n) for n in range(80)) if regeln.ist_werktag(d, set())][:21]   # ohne Neujahr
        zu_viele = [{"datum": d.isoformat(), "art": "gleittag"} for d in werktage]
        self.assertEqual(self.js("POST", "/api/tage", {"tage": zu_viele})[0], 400)
        self.assertEqual(self.js("POST", "/api/tage", {"tage": zu_viele[:20]})[0], 200)
        self.assertEqual(self.js("POST", "/api/tage", {"tage": zu_viele[:20]})[0], 200)              # Review 18.11.2026: dieselbe Datei noch einmal zählt nicht doppelt
        umgestellt = [{"datum": werktage[0].isoformat(), "art": "urlaub"}, {"datum": werktage[20].isoformat(), "art": "gleittag"}]
        self.assertEqual(self.js("POST", "/api/tage", {"tage": umgestellt})[0], 200)                  # ein Gleittag wird Urlaub, dafür passt ein neuer

    def test_horest(self):
        self.js("PUT", "/api/tag", {"datum": "2035-03-05", "ho": "8:00", "dst": "2:00"})
        s, r = self.js("GET", "/api/horest/2035/3")
        self.assertEqual(s, 200)
        self.assertEqual(r["monat_block"]["ho"], "08:00")
        self.assertEqual(r["monat_block"]["soll"], "160:00")      # 22 Werktage minus Karfreitag und Ostermontag = 20 x 8:00
        self.assertEqual(r["monat_block"]["ist"], "10:00")
        self.assertEqual(r["monat_block"]["gesamt"], "162:00")     # 10:00 gearbeitet + 19 weitere Soll-Tage x 8:00
        self.assertEqual(r["monat_block"]["grenze80"], "129:36")
        self.assertEqual(r["monat_block"]["rest"], "121:36")

    def test_angesparter_urlaub(self):
        s, r = self.js("PUT", "/api/tag", {"datum": "2031-03-01", "art": "angespart"})
        self.assertEqual(s, 400)                      # noch kein Konto
        self.assertEqual(self.js("PUT", "/api/urlaub", {"jahr": 2031, "anspruch": 30, "konten": [{"herkunft": 2029, "tage": 2}, {"herkunft": 2030, "tage": 3}]})[0], 200)
        self.assertEqual(self.js("PUT", "/api/urlaub", {"jahr": 2031, "anspruch": 30, "konten": [{"herkunft": 2029, "tage": 16}]})[0], 400)
        # Sa 01.03. und So 02.03. sind keine Werktage und werden abgelehnt (Zählregel Werktag, Debugging 29.11.2026)
        for tag in ("2031-03-01", "2031-03-02"):
            s, r = self.js("PUT", "/api/tag", {"datum": tag, "art": "angespart"})
            self.assertEqual((s, r["fehler"].split(" nur")[0]), (400, "Angesparter Urlaub"), tag)
        for tag in ("2031-03-03", "2031-03-04", "2031-03-05", "2031-03-05"):   # Mi zweimal: neu speichern zählt nicht doppelt
            s, r = self.js("PUT", "/api/tag", {"datum": tag, "art": "angespart"})
            self.assertEqual(s, 200, tag)
        s, u = self.js("GET", "/api/urlaub/2031")
        self.assertEqual({k["herkunft"]: k["rest"] for k in u["konten"]}, {2029: 0, 2030: 2})   # älteste zuerst: Mo, Di aus 2029, Mi aus 2030
        self.assertEqual(u["naechstes_konto"], 2030)

    def test_urlaub_mit_brueckentagen(self):
        """GET /api/urlaub/<Jahr> enthält den Brückentage-Vorschlag (Christi Himmelfahrt Do 22.05.2031: Fr 23.05.)."""
        s, u = self.js("GET", "/api/urlaub/2031")
        self.assertEqual(s, 200)
        self.assertIn(["2031-05-23"], [v["urlaub"] for v in u["brueckentage"]])
        self.assertEqual(set(u["brueckentage"][0]), {"urlaub", "von", "bis", "tage", "frei", "anlass", "text", "name", "zeitraum", "sterne", "rang", "status"})
        self.assertEqual({v["status"] for v in u["brueckentage"]}, {"offen"})          # Rest 30 Tage reicht für jeden Vorschlag (höchstens 10)

    def test_brueckentage_vergleichen_mit_dem_rest_der_urlaubskarte(self):
        """Der Server vergleicht mit dem Rest des Erholungsurlaubs (wie die Karte): bei Anspruch 0 ist jeder offene Vorschlag „ueber_rest“."""
        self.assertEqual(self.js("PUT", "/api/urlaub", {"jahr": 2031, "anspruch": 0})[0], 200)
        s, u = self.js("GET", "/api/urlaub/2031")
        self.assertEqual((u["rest"], {v["status"] for v in u["brueckentage"]}), (0, {"ueber_rest"}))

    def test_grenzen_der_oberflaeche_stehen_an_einer_stelle(self):
        from daten import konfig
        from kern import regeln
        self.assertEqual((regeln.ANSPRUCH_MAX, regeln.UEBERTRAG_MAX, regeln.WOCHENSTUNDEN_MAX), (60, 120, 60))   # Werte unverändert
        self.assertIs(regeln.WOCHENSTUNDEN_MAX, konfig.WOCHENSTUNDEN_MAX)
        self.assertLessEqual(regeln.UEBERTRAG_MAX, regeln.URLAUB_MAX)   # was die Oberfläche annimmt, nimmt auch Wiederherstellen und Sync an
        jahr = {"jahr": 2090, "anspruch": 30}
        for feld, grenze, name in (("anspruch", regeln.ANSPRUCH_MAX, "Anspruch"), ("uebertrag", regeln.UEBERTRAG_MAX, "Übertrag")):
            self.assertEqual(self.js("PUT", "/api/urlaub", {**jahr, feld: grenze})[0], 200)
            for falsch in (grenze + 0.5, -0.5):
                s, r = self.js("PUT", "/api/urlaub", {**jahr, feld: falsch})
                self.assertEqual((s, r["fehler"]), (400, f"{name}: 0 bis {grenze} Tage"))
        abschnitt = {"von": "2091-01-01", "bis": "2091-01-31", "arbeitstage": "Mo,Di,Mi,Do,Fr"}
        s, r = self.js("POST", "/api/abschnitt", {**abschnitt, "wochenstunden": regeln.WOCHENSTUNDEN_MAX + 0.5})
        self.assertEqual((s, r["fehler"]), (400, f"Wochenstunden: 0 bis {regeln.WOCHENSTUNDEN_MAX}"))
        self.assertEqual(self.js("POST", "/api/abschnitt", {**abschnitt, "wochenstunden": regeln.WOCHENSTUNDEN_MAX})[0], 200)
        self.js("DELETE", f"/api/abschnitt/{self.db.abschnitte(2091)[0].id}")
        self.assertEqual(konfig.pruefen({"wochenstunden": konfig.WOCHENSTUNDEN_MAX})["wochenstunden"], 60.0)
        with self.assertRaisesRegex(konfig.KonfigFehler, f"zwischen 1 und {konfig.WOCHENSTUNDEN_MAX}"):
            konfig.pruefen({"wochenstunden": konfig.WOCHENSTUNDEN_MAX + 0.5})

    def test_profile(self):
        """Vorbelegungen: die festen Profile, eigene Profile speichern, überschreiben, löschen."""
        fest = self.js("GET", "/api/profile")[1]["profile"]
        buero = next(x for x in fest if x["name"] == BUERO_HOMEOFFICE)                 # seit 19.11.2026 nicht mehr vorne (funktionen.md 6.1)
        self.assertEqual((buero["fest"], buero["akzent"], buero["farbe"]), (True, "#007aff", "auto"))
        self.assertTrue(all(x["fest"] for x in fest))                                  # dahinter höchstens Profile aus dem Datenordner
        self.assertEqual(buero["werte"]["pausen"], [[360, 30]])
        self.assertEqual(self.js("POST", "/api/profile", {"name": "Bunt", "farbe": "rosa"})[0], 400)
        self.assertEqual(self.js("PUT", "/api/konfig", {"modus": "ab_heute", "werte": {**buero["werte"], "ho_grenze": 60}})[0], 200)
        for name, akzent in ((BUERO_HOMEOFFICE, ""), ("", ""), ("x" * 41, ""), ("a<b", ""), ("Teilzeit", "rot")):
            self.assertEqual(self.js("POST", "/api/profile", {"name": name, "akzent": akzent})[0], 400, name)
        s, r = self.js("POST", "/api/profile", {"name": " Teilzeit ", "akzent": "#AA3300", "farbe": "hell"})
        n_fest = len(fest)
        eigen = r["profile"][n_fest]
        self.assertEqual((s, eigen["name"], eigen["fest"], eigen["akzent"], eigen["farbe"], eigen["werte"]["ho_grenze"]), (200, "Teilzeit", False, "#aa3300", "hell", 60))
        self.assertEqual(self.js("PUT", "/api/konfig", {"modus": "ab_heute", "werte": buero["werte"]})[0], 200)   # festes Profil anwenden
        self.assertEqual(self.js("GET", "/api/konfig")[1]["werte"]["ho_grenze"], 80)
        self.assertEqual(self.js("GET", "/api/profile")[1]["profile"][n_fest]["werte"]["ho_grenze"], 60)   # das eigene Profil bleibt, wie es gespeichert wurde
        self.assertEqual(self.js("POST", "/api/profile/loeschen", {"name": BUERO_HOMEOFFICE})[0], 400)
        for falsch in ([], {}, 5):                                  # Prüfung 17.11.2026: falscher Typ ist ein Eingabefehler, kein interner Fehler
            with self.assertRaises(server.konfig.KonfigFehler):
                server.konfig.profil_loeschen(self.db, falsch)
            self.assertEqual(self.js("POST", "/api/profile/loeschen", {"name": falsch}), (400, {"fehler": "Dieses eigene Profil gibt es nicht"}))
        self.assertEqual(self.js("POST", "/api/profile/loeschen", {"name": "Teilzeit"})[0], 200)
        self.assertEqual(len(self.js("GET", "/api/profile")[1]["profile"]), n_fest)

    def test_mitgelieferte_profile_aus_eigenen_dateien(self):
        """Seit 18.11.2026 (Auftrag, Weg 3+4): die mitgelieferten Profile kommen je aus einer eigenen Datei (profil_*.py),
        private Profile als JSON aus dem Ordner „profile“ im Datenordner. „Büro + Homeoffice“ ist die Voreinstellung; fehlt eine Datei, fehlt nur dieses Profil."""
        from daten import profil_buero_homeoffice
        k = server.konfig
        self.assertEqual(k.PROFILE_FEST[BUERO_HOMEOFFICE]["akzent"], profil_buero_homeoffice.PROFIL["akzent"])
        self.assertEqual(k.PROFILE_FEST[BUERO_HOMEOFFICE]["werte"], {**k.STANDARD, **profil_buero_homeoffice.PROFIL["werte"]})
        self.assertEqual(k.voreinstellung(), BUERO_HOMEOFFICE)
        r = self.js("GET", "/api/profile")[1]
        self.assertEqual(r["voreinstellung"], {"name": BUERO_HOMEOFFICE, "akzent": "#007aff", "farbe": "auto"})
        dateien = {m.PROFIL["name"]: m.PROFIL["aktiv"] for m in k.MITGELIEFERT}
        self.assertEqual({x["name"]: x["aktiv"] for x in r["profile"] if x["fest"]}, dateien)   # mitgeliefert: aktiv, wie die Datei es sagt
        self.assertEqual(sorted(n for n, a in dateien.items() if not a), ["Nur Büro", "Nur Homeoffice"])   # funktionen.md 6.1: ab Werk aus

    def test_mitgeliefertes_profil_wird_geprueft(self):
        """Ein kaputtes oder unvollständiges Profil in einer Datei bringt die App nicht zum Absturz: es fehlt einfach."""
        k = server.konfig
        gut = {"name": "Probe", "aktiv": False, "akzent": "#112233", "farbe": "hell", "werte": {"wochenstunden": 39}}
        self.assertEqual(k.mitgeliefert(gut), ("Probe", {"werte": {**k.STANDARD, "wochenstunden": 39.0}, "akzent": "#112233", "farbe": "hell", "aktiv": False, "voreinstellung": False, "beschreibung": ""}))
        for kaputt in ({**gut, "werte": {"wochenstunden": "viel"}}, {**gut, "werte": {"unbekannt": 1}}, {**gut, "name": "a<b"}, {**gut, "akzent": "rot"},
                       {**gut, "farbe": "rosa"}, {**gut, "aktiv": "ja"}, {**gut, "voreinstellung": 1}, None, [], {"name": "X"}):
            self.assertIsNone(k.mitgeliefert(kaputt), kaputt)

    def test_profile_aus_dem_datenordner(self):
        """Private Profile liegen als JSON im Datenordner (Unterordner „profile“): geprüft geladen, kaputte, zu große und doppelte übersprungen."""
        k = server.konfig
        vorher = dict(k.PROFILE_FEST)
        with tempfile.TemporaryDirectory() as t:
            schreiben = lambda n, inhalt: open(os.path.join(t, n), "w", encoding="utf-8").write(inhalt)
            schreiben("b_probe.json", json.dumps({"name": "Probe B", "akzent": "#123456", "farbe": "hell", "werte": {"wochenstunden": 39}}))
            schreiben("a_probe.json", json.dumps({"name": "Probe A", "aktiv": False, "werte": {}}))
            schreiben("c_kaputt.json", "{kein json")
            schreiben("d_falsch.json", json.dumps({"name": "Falsch", "werte": {"ho_grenze": 500}}))
            schreiben("e_doppelt.json", json.dumps({"name": BUERO_HOMEOFFICE, "werte": {}}))
            schreiben("f_gross.json", json.dumps({"name": "Gross", "werte": {}, "x": "y" * k.PROFIL_DATEI_MAX}))
            schreiben("g_kein_json.txt", json.dumps({"name": "Text", "werte": {}}))
            try:
                self.assertEqual(k.profile_aus_ordner(t), ["Probe A", "Probe B"])
                self.assertEqual(k.PROFILE_FEST["Probe B"]["werte"]["wochenstunden"], 39.0)
                self.assertEqual(k.PROFILE_FEST[BUERO_HOMEOFFICE], vorher[BUERO_HOMEOFFICE])               # ein Name nur einmal, das vorhandene bleibt
                self.assertEqual(k.profile_aus_ordner(os.path.join(t, "fehlt")), [])
            finally:
                k.PROFILE_FEST.clear(); k.PROFILE_FEST.update(vorher)

    def test_voreinstellung_je_datenordner_mit_regeln(self):
        """Auftrag 18.11.2026: Bei einer Person ist ein privates Profil voreingestellt. Ein Profil im Datenordner mit „voreinstellung“ geht vor „Büro + Homeoffice“,
        und seine Regeln gelten in einer neuen Datenbank, bis jemand etwas anderes einstellt. Eine Datenbank mit gespeicherten Regeln bleibt, wie sie ist."""
        from daten import db as dbmod
        k = server.konfig
        vorher = dict(k.PROFILE_FEST)
        with tempfile.TemporaryDirectory() as t:
            os.makedirs(os.path.join(t, "profile"))
            with open(os.path.join(t, "profile", "firma.json"), "w", encoding="utf-8") as f:
                json.dump({"name": "Firma", "voreinstellung": True, "akzent": "#00a4a4", "farbe": "hell", "werte": {"wochenstunden": 40.5, "ho_modus": "kein"}}, f)
            try:
                k.profile_aus_ordner(os.path.join(t, "profile"))
                self.assertEqual(k.voreinstellung(), "Firma")
                self.assertEqual(k.grundwerte()["wochenstunden"], 40.5)
                neu = dbmod.Db(os.path.join(t, "neu.db"))
                k.laden(neu)
                self.assertEqual((k.CFG["wochenstunden"], k.CFG["ho_modus"]), (40.5, "kein"))      # neue Datenbank: Regeln des Voreinstellungs-Profils
                alt = dbmod.Db(os.path.join(t, "alt.db"))
                k.laden(alt); k.aendern({"wochenstunden": 38}, "rueckwirkend"); k.speichern(alt)
                k.laden(alt)
                self.assertEqual(k.CFG["wochenstunden"], 38.0)                                    # gespeicherte Regeln bleiben
            finally:
                k.PROFILE_FEST.clear(); k.PROFILE_FEST.update(vorher)
                k.zuruecksetzen()
        self.assertEqual(k.voreinstellung(), BUERO_HOMEOFFICE)
        self.assertEqual(k.grundwerte(), {**k.STANDARD, **__import__("daten.profil_buero_homeoffice", fromlist=["PROFIL"]).PROFIL["werte"]})

    def test_profile_ein_und_ausschalten(self):
        """Jedes Profil (fest oder eigen) lässt sich aus- und wieder einschalten. Gilt für dieses Gerät (Datenbank), wandert nicht mit der Synchronisierung."""
        self.assertEqual(self.js("POST", "/api/profile", {"name": "Teilzeit"})[0], 200)
        s, r = self.js("POST", "/api/profile/schalten", {"name": BUERO_HOMEOFFICE, "aktiv": False})
        self.assertEqual(s, 200)
        aktiv = {x["name"]: x["aktiv"] for x in r["profile"]}
        self.assertEqual((aktiv[BUERO_HOMEOFFICE], aktiv["Teilzeit"]), (False, True))
        self.assertEqual(self.js("POST", "/api/profile/schalten", {"name": "Teilzeit", "aktiv": False})[0], 200)
        aktiv = {x["name"]: x["aktiv"] for x in self.js("GET", "/api/profile")[1]["profile"]}
        self.assertEqual((aktiv[BUERO_HOMEOFFICE], aktiv["Teilzeit"]), (False, False))           # bleibt gespeichert
        self.assertEqual(self.js("POST", "/api/profile/schalten", {"name": BUERO_HOMEOFFICE, "aktiv": True})[0], 200)
        self.assertTrue({x["name"]: x["aktiv"] for x in self.js("GET", "/api/profile")[1]["profile"]}[BUERO_HOMEOFFICE])
        for falsch in ({"name": "Gibt es nicht", "aktiv": False}, {"name": BUERO_HOMEOFFICE, "aktiv": "nein"}, {"name": BUERO_HOMEOFFICE}, {"name": [], "aktiv": True}):
            self.assertEqual(self.js("POST", "/api/profile/schalten", falsch)[0], 400, falsch)
        from daten import db
        self.assertIsNone(db.SYNC_META.fullmatch("profile_aktiv"))     # Ein/Aus gilt je Gerät; die eigenen Profile selbst wandern seit 18.11.2026 mit, je Profil ein Satz
        self.assertTrue(db.SYNC_META.fullmatch("profil:Teilzeit"))
        self.assertIsNone(db.SYNC_META.fullmatch("profile"))
        self.assertIsNone(db.SYNC_META.fullmatch("profil:a<b"))
        self.js("POST", "/api/profile/loeschen", {"name": "Teilzeit"})

    def test_profilname_ohne_steuer_und_formatzeichen(self):
        """SecOps 18.11.2026: Bidi-, Format-, Trenn- und Steuerzeichen, / \\ und reine Punkte waren als Profilname erlaubt (auch in der Synchronisierung)."""
        from daten import db
        k = server.konfig
        for gut in (BUERO_HOMEOFFICE, "Teilzeit 30 h", "Müller und Co.", "a-b_c.(d)", "Ä" * 40, "a..b"):
            self.assertTrue(k.profil_name_gueltig(gut), gut)
            self.assertTrue(db.SYNC_META.fullmatch(k.PROFIL_VORSILBE + gut), gut)
        for falsch in ("", "x" * 41, " a", "a ", "a‮b", "a\u200bb", "a b", "a b", "a\u00adb", "a\ufeffb", "a\x85b", "a\tb",
                       "a\U000e0041b", "a/b", "a\\b", "..", ".", "a<b", "a&b", "a\"b", 5, None):
            self.assertFalse(k.profil_name_gueltig(falsch), repr(falsch))
            if falsch not in (" a", "a "):                              # die Oberfläche schneidet Rand-Leerzeichen ab (test_profile)
                self.assertEqual(self.js("POST", "/api/profile", {"name": falsch})[0], 400, repr(falsch))
        for falsch in ("a‮b", "a/b", "a\\b", "a b"):
            self.assertIsNone(db.SYNC_META.fullmatch(k.PROFIL_VORSILBE + falsch), repr(falsch))
        text = k.profil_text({"werte": {}})
        for name in ("..", " a", "a\U000e0041b"):                      # aus einer alten Datenbank oder Sicherung: wird übergangen
            self.db.meta_setzen(k.PROFIL_VORSILBE + name, text)
        try:
            self.assertFalse({"..", " a", "a\U000e0041b"} & set(k._eigene_profile(self.db)))
        finally:
            for name in ("..", " a", "a\U000e0041b"):
                self.db.meta_loeschen(k.PROFIL_VORSILBE + name)

    def test_zu_tief_verschachtelte_profile_kippen_nichts(self):
        """Zweite Absicherung: ein zu tief verschachtelter Eintrag zählt wie ein kaputter (RecursionError statt Absturz)."""
        k = server.konfig
        tief = "[" * 200000 + "]" * 200000
        self.db.meta_setzen(k.PROFIL_VORSILBE + "Tief", tief)
        alt = self.db.meta_lesen(k.SCHALTER)
        self.db.meta_setzen(k.SCHALTER, tief)
        try:
            self.assertNotIn("Tief", k._eigene_profile(self.db))
            self.assertEqual(k._schalter(self.db), {})
        finally:
            self.db.meta_loeschen(k.PROFIL_VORSILBE + "Tief")
            self.db.meta_setzen(k.SCHALTER, alt or "{}")

    def test_profil_exportieren_und_importieren(self):
        """Ein Profil als Datei herunterladen und auf einem anderen Gerät als eigenes Profil übernehmen."""
        self.assertEqual(self.js("PUT", "/api/konfig", {"modus": "ab_heute", "werte": {"ho_grenze": 60}})[0], 200)
        self.assertEqual(self.js("POST", "/api/profile", {"name": "Teilzeit Ä", "akzent": "#aa3300", "farbe": "hell"})[0], 200)
        liste = self.js("GET", "/api/profile")[1]["profile"]
        nr = [x["name"] for x in liste].index("Teilzeit Ä")
        s, kopf, daten = self.call("GET", f"/api/profile/{nr}.json")
        self.assertEqual(s, 200)
        self.assertIn("attachment", kopf["Content-Disposition"])
        self.assertTrue(kopf["Content-Disposition"].isascii())
        datei = json.loads(daten)
        self.assertEqual((datei["zeiterfassung_profil"], datei["name"], datei["akzent"], datei["werte"]["ho_grenze"]), (1, "Teilzeit Ä", "#aa3300", 60))
        self.assertEqual(self.call("GET", f"/api/profile/{len(liste)}.json")[0], 404)
        self.assertEqual(self.js("POST", "/api/profile/loeschen", {"name": "Teilzeit Ä"})[0], 200)
        s, r = self.js("POST", "/api/profile/import", datei)
        self.assertEqual(s, 200)
        neu = [x for x in r["profile"] if x["name"] == "Teilzeit Ä"][0]
        self.assertEqual((neu["fest"], neu["akzent"], neu["farbe"], neu["werte"]["ho_grenze"]), (False, "#aa3300", "hell", 60))
        for falsch in ({**datei, "zeiterfassung_profil": 2}, {k: v for k, v in datei.items() if k != "zeiterfassung_profil"}, {**datei, "werte": {"ho_grenze": 500}},
                       {**datei, "werte": "x"}, {**datei, "name": BUERO_HOMEOFFICE}, {**datei, "name": "a<b"}, {**datei, "akzent": "rot"}, {**datei, "farbe": "rosa"}):
            self.assertEqual(self.js("POST", "/api/profile/import", falsch)[0], 400, falsch)
        self.js("POST", "/api/profile/loeschen", {"name": "Teilzeit Ä"})

    def test_altes_modul_darstellung_bleibt_gueltig(self):
        """„Darstellung“ ist seit 18.11.2026 kein Menüpunkt mehr; gespeicherte Module mit „darstellung“ (alte Sicherung, älteres Gerät) gehen weiter durch."""
        vorher = self.js("GET", "/api/konfig")[1]["werte"]["module_aus"]
        s, r = self.js("PUT", "/api/konfig", {"modus": "ueberall", "werte": {"module_aus": ["darstellung"]}})
        self.assertEqual((s, r["werte"]["module_aus"]), (200, ["darstellung"]))
        self.assertEqual(self.js("PUT", "/api/konfig", {"modus": "ueberall", "werte": {"module_aus": vorher}})[0], 200)

    def test_feste_profile_als_datei(self):
        """Namen mit „+“, Leerzeichen und Umlaut: Export mit ASCII-Dateinamen, die Datei lässt sich nicht als eigenes Profil gleichen Namens übernehmen."""
        liste = self.js("GET", "/api/profile")[1]["profile"]
        for nr, x in enumerate(liste):
            if not x["fest"]:
                continue
            s, kopf, daten = self.call("GET", f"/api/profile/{nr}.json")
            self.assertEqual(s, 200)
            self.assertTrue(kopf["Content-Disposition"].isascii())
            self.assertRegex(kopf["Content-Disposition"], r'filename="Profil-[A-Za-z0-9_-]+\.json"')
            self.assertEqual(json.loads(daten)["name"], x["name"])
            self.assertEqual(self.js("POST", "/api/profile/import", json.loads(daten))[0], 400)
        s, kopf, _ = self.call("GET", f"/api/profile/{[x['name'] for x in liste].index(BUERO_HOMEOFFICE)}.json")
        self.assertIn('filename="Profil-Buero_Homeoffice.json"', kopf["Content-Disposition"])

    def test_profile_im_demo_modus_unveraendert(self):
        """Im Demo-Modus lassen sich Profile weder schalten, übernehmen noch für den ersten Start wählen."""
        vorher = self.js("GET", "/api/profile")[1]["profile"]
        for pfad, daten in (("/api/profile/schalten", {"name": BUERO_HOMEOFFICE, "aktiv": False}), ("/api/profile/wahl", {"name": BUERO_HOMEOFFICE}),
                            ("/api/profile/import", {"zeiterfassung_profil": 1, "name": "X", "werte": {}, "akzent": "", "farbe": ""})):
            req = urllib.request.Request(f"http://127.0.0.1:{self.port}{pfad}", method="POST", data=json.dumps(daten).encode(),
                                         headers={"Content-Type": "application/json", "Cookie": "ho_demo=1"})
            with self.assertRaises(urllib.error.HTTPError) as f:
                urllib.request.urlopen(req)
            self.assertEqual(f.exception.code, 400, pfad)
            f.exception.close()
        self.assertEqual(self.js("GET", "/api/profile")[1]["profile"], vorher)

    def test_zeitraeume_nur_mit_eintraegen(self):
        """Der Export bietet nur Monate und Jahre an, in denen etwas steht (neueste zuerst)."""
        for datum in ("2041-03-05", "2041-03-06", "2040-12-01"):
            self.assertEqual(self.js("PUT", "/api/tag", {"datum": datum, "ho": "6:30", "dst": "", "art": "", "notiz": ""})[0], 200)
        monate = self.js("GET", "/api/zeitraeume")[1]["monate"]
        self.assertEqual(monate, sorted(set(monate), reverse=True))
        self.assertIn("2041-03", monate)
        self.assertIn("2040-12", monate)
        self.assertNotIn("2041-04", monate)

    def test_abschnitt_und_steuer(self):
        s, r = self.js("POST", "/api/abschnitt", {"von": "2033-01-01", "bis": "2033-02-28", "wochenstunden": 0, "art": "elternzeit", "arbeitstage": "Mo,Di,Mi,Do,Fr"})
        self.assertEqual(s, 200)
        self.assertEqual(self.js("POST", "/api/abschnitt", {"von": "2033-03-01", "bis": "2033-01-01"})[0], 400)
        s, st = self.js("GET", "/api/steuer/2033")
        self.assertEqual(st["elternzeit_tage"], 40)    # 41 Werktage Jan+Feb 2033 minus 6.1.
        s, h, b = self.call("GET", "/api/steuer/2033.xlsx")
        self.assertEqual(s, 200)
        self.assertIn("spreadsheetml", h["Content-Type"])
        s, r = self.js("DELETE", f"/api/abschnitt/{self.db.abschnitte(2033)[0].id}")
        self.assertEqual(self.js("GET", "/api/steuer/2033")[1]["elternzeit_tage"], 0)

    def test_pdf_ohne_dienst(self):
        s, h, b = self.call("GET", "/api/steuer/2027.pdf")
        self.assertIn(s, (200, 503))

    def test_stempel_zustand_und_knopf(self):
        """Punkt 17: Vor dem Start läuft nichts, nach „Kommen“ läuft die Uhr, nach „Gehen“ und „Verwerfen“ wieder nicht.
        Die Oberfläche übernimmt jede dieser Antworten an einer Stelle und zeichnet den Knopf der Übersicht sofort neu."""
        self.assertFalse(self.js("GET", "/api/stempel")[1]["laeuft"])
        s, r = self.js("POST", "/api/stempel", {"aktion": "start", "art": "ho"})
        self.assertTrue(s == 200 and r["laeuft"])
        self.assertTrue(self.js("GET", "/api/stempel")[1]["laeuft"])              # auch nach Neuladen
        self.assertEqual(self.js("POST", "/api/stempel", {"aktion": "start", "art": "ho"})[0], 400)   # kein doppelter Stempel
        self.assertFalse(self.js("POST", "/api/stempel", {"aktion": "verwerfen"})[1]["laeuft"])
        self.js("POST", "/api/stempel", {"aktion": "start", "art": "dst"})
        s, r = self.js("POST", "/api/stempel", {"aktion": "stop"})
        self.assertTrue(s == 200 and not r["laeuft"])
        self.assertFalse(self.js("GET", "/api/stempel")[1]["laeuft"])
        text = webtext.lesen("app.js")
        self.assertIn('const stempelKnopf = d => d && d.laeuft ? `${STEMPEL_GEHEN} (${jetztZeit()})` : pauseHeute() ? STEMPEL_WEITER : STEMPEL_KOMMEN;', text)   # „Weiter“ nach einer Pause (25.11.2026), Uhrzeit von jetzt (29.11.2026)
        self.assertIn('${esc(stempelKnopf(st))}</button>', text)                  # Knopf der Übersicht kommt aus dem Zustand
        self.assertIn('if (tagGeaendert || STEMPEL_NEU_ZEICHNEN.includes(seitenName())) zeigen();', text)
        blatt = webtext.block(text, "function stempelBlatt()")
        self.assertEqual(blatt.count("stempelUebernehmen("), 2)                   # Kommen, Verwerfen
        self.assertIn("gehenSenden(", blatt)                                      # Gehen: gemeinsam mit „Gehen vergessen?“
        self.assertEqual(webtext.block(text, "async function gehenSenden(").count("stempelUebernehmen("), 1)
        self.assertNotIn("stempelDaten =", blatt)                                 # kein Weg am gemeinsamen Übernehmen vorbei



class ProfilWahlBeimErstenStart(unittest.TestCase):
    """Auftrag 18.11.2026: Beim ersten Start fragt die App „Wie arbeitest du?“. Die Wahl setzt die Regeln des Profils (bei leerer App für alle Tage)
    und macht es zur Voreinstellung dieser Datenbank; bis dahin gilt die mitgelieferte Voreinstellung."""

    def setUp(self):
        """Startet für jeden Test einen Server mit leerer Datenbank auf einem freien Port."""
        self.httpd, self.db = server.erstellen(tempfile.mkdtemp(), 0)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()

    def tearDown(self):
        """Stoppt den Server und setzt die Voreinstellungen zurück."""
        self.httpd.shutdown()
        self.httpd.server_close()
        server.konfig.zuruecksetzen()

    call, js = T.call, T.js

    def test_wahl(self):
        from daten.profil_nur_buero import NAME as NUR_BUERO
        r = self.js("GET", "/api/profile")[1]
        self.assertEqual((r["gewaehlt"], r["voreinstellung"]["name"]), ("", BUERO_HOMEOFFICE))
        s, r = self.js("POST", "/api/profile/wahl", {"name": NUR_BUERO})
        self.assertEqual(s, 200, r)
        self.assertEqual((r["gewaehlt"], r["voreinstellung"]["name"]), (NUR_BUERO, NUR_BUERO))
        self.assertEqual([x["name"] for x in r["profile"] if x["voreinstellung"]], [NUR_BUERO])
        werte = server.konfig.PROFILE_FEST[NUR_BUERO]["werte"]
        k = self.js("GET", "/api/konfig")[1]
        self.assertEqual(k["werte"], {**werte, "zutun_sicherung_tage": server.konfig.sicherung_tage(werte),                 # die Oberfläche bekommt die wirksame Zahl statt der 0
                                      server.konfig.SICHERUNG_ROT_FELD: server.konfig.sicherung_rot_tage(werte)})   # und die Rot-Grenze fürs Band
        self.assertEqual(k["standard"], werte)                                                 # „Voreinstellung laden“ folgt der Wahl
        self.assertEqual(len(k["versionen"]), 1)                                               # leere App: gilt für alle Tage
        server.konfig.laden(self.db)
        self.assertEqual(server.konfig.CFG, werte)                                             # gespeichert
        self.assertEqual(self.js("POST", "/api/profile/wahl", {"name": BUERO_HOMEOFFICE}), (400, {"fehler": server.konfig.WAHL_SCHON}))   # nur einmal

    def test_wahl_mit_eintraegen_gilt_nur_ab_heute(self):
        from daten.profil_nur_buero import NAME as NUR_BUERO
        self.assertEqual(self.js("PUT", "/api/tag", {"datum": "2020-01-06", "ho": "8:00", "dst": "", "art": "", "notiz": ""})[0], 200)
        self.assertEqual(self.js("POST", "/api/profile/wahl", {"name": NUR_BUERO})[0], 200)
        versionen = self.js("GET", "/api/konfig")[1]["versionen"]
        self.assertEqual(versionen[0]["werte"]["ho_modus"], "grenze")                         # vergangene Tage rechnen weiter wie bisher
        self.assertEqual(versionen[-1]["werte"]["ho_modus"], "kein")

    def test_falsche_wahl(self):
        self.assertEqual(self.js("POST", "/api/profile", {"name": "Eigen"})[0], 200)
        for falsch in ({"name": "Eigen"}, {"name": "Gibt es nicht"}, {"name": 5}, {}, {"name": "a<b"}):
            self.assertEqual(self.js("POST", "/api/profile/wahl", falsch), (400, {"fehler": "Bitte eines der mitgelieferten Profile wählen"}), falsch)
        self.assertEqual(self.js("GET", "/api/profile")[1]["gewaehlt"], "")


class TeilzeitJeTagRoute(unittest.TestCase):
    """R4 über HTTP: drei Wege am Abschnitt (POST /api/abschnitt) und die Antwort von GET /api/abschnitte mit wochensoll_min, wochensoll und weg."""
    TEILWEISE = "Stunden je Tag: bitte für jeden gewählten Arbeitstag Stunden eintragen (fehlt: Di) oder alle Felder leeren."

    def setUp(self):
        """Startet für jeden Test einen Server mit leerer Datenbank auf einem freien Port."""
        self.httpd, self.db = server.erstellen(tempfile.mkdtemp(), 0)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()

    def tearDown(self):
        """Stoppt den Server."""
        self.httpd.shutdown()
        self.httpd.server_close()

    call, js = T.call, T.js

    def speichern(self, **felder) -> tuple:
        """Einen Abschnitt 2027 (Teilzeit) mit den Feldern speichern; (Status, Antwort)."""
        return self.js("POST", "/api/abschnitt", {"von": "2027-01-01", "bis": "2027-12-31", "art": "teilzeit", **felder})

    def gelesen(self) -> dict:
        """Der einzige Abschnitt aus GET /api/abschnitte."""
        liste = self.js("GET", "/api/abschnitte")[1]["abschnitte"]
        self.assertEqual(len(liste), 1)
        return liste[0]

    def test_weg1_nur_wochenstunden(self):
        self.assertEqual(self.speichern(wochenstunden=30, arbeitstage="")[0], 200)
        a = self.gelesen()
        self.assertEqual((a["weg"], a["wochensoll_min"], a["wochensoll"], a["arbeitstage"], a["stunden_je_tag"]), (1, 1800, "30:00", "", {}))

    def test_weg2_tage_ohne_stunden(self):
        self.assertEqual(self.speichern(wochenstunden=21, arbeitstage="Mo,Di,Mi")[0], 200)
        a = self.gelesen()
        self.assertEqual((a["weg"], a["wochensoll_min"], a["wochensoll"]), (2, 1260, "21:00"))

    def test_wochensoll_im_zeitformat(self):
        """funktionen.md 0.8: Das Wochensoll steht im Zeitformat, das heute gilt (dezimal 19:30 als 19,50)."""
        from daten import konfig
        konfig.aendern({"zeitformat": "dezimal"})
        self.addCleanup(konfig.zuruecksetzen)
        self.assertEqual(self.speichern(wochenstunden=19.5, arbeitstage="")[0], 200)
        self.assertEqual(self.gelesen()["wochensoll"], "19,50")

    def test_weg3_beide_schreibweisen_und_wochenstunden_aus_der_summe(self):
        s, r = self.speichern(wochenstunden="99", arbeitstage="Mo,Di,Mi", stunden_je_tag={"Mo": "8", "Di": "6:30", "Mi": "4,5"})
        self.assertEqual(s, 200, r)
        a = self.gelesen()
        self.assertEqual((a["weg"], a["stunden_je_tag"], a["wochensoll_min"], a["wochensoll"], a["wochenstunden"]),
                         (3, {"Mo": 480, "Di": 390, "Mi": 270}, 1140, "19:00", 19.0))

    def test_weg3_zahlen_als_wert(self):
        self.assertEqual(self.speichern(arbeitstage="Mo,Di", stunden_je_tag={"Mo": 8, "Di": 6.5})[0], 200)
        self.assertEqual(self.gelesen()["stunden_je_tag"], {"Mo": 480, "Di": 390})

    def test_alle_felder_leer_ist_weg2(self):
        self.assertEqual(self.speichern(wochenstunden=20, arbeitstage="Mo,Di", stunden_je_tag={"Mo": "", "Di": ""})[0], 200)
        self.assertEqual((self.gelesen()["weg"], self.gelesen()["stunden_je_tag"]), (2, {}))

    def test_teilweise_ausgefuellt_meldung(self):
        self.assertEqual(self.speichern(arbeitstage="Mo,Di,Mi", stunden_je_tag={"Mo": "8", "Mi": "4"}), (400, {"fehler": self.TEILWEISE}))
        self.assertEqual(self.speichern(arbeitstage="Mo,Di,Mi", stunden_je_tag={"Mo": "8", "Di": "", "Mi": "4"}), (400, {"fehler": self.TEILWEISE}))
        self.assertEqual(self.db.abschnitte(), [])

    def test_null_stunden_tag_abwaehlen(self):
        s, r = self.speichern(arbeitstage="Mo,Di", stunden_je_tag={"Mo": "0", "Di": "6"})
        self.assertEqual(s, 400)
        self.assertIn("Tag abwählen", r["fehler"])
        self.assertEqual(self.db.abschnitte(), [])

    def test_nicht_gewaehlter_tag(self):
        s, r = self.speichern(arbeitstage="Mo", stunden_je_tag={"Mo": "8", "Do": "4"})
        self.assertEqual(s, 400)
        self.assertIn("Do", r["fehler"])
        self.assertEqual(self.db.abschnitte(), [])

    def test_ueber_10_stunden(self):
        self.assertEqual(self.speichern(arbeitstage="Mo", stunden_je_tag={"Mo": "10,5"})[0], 400)
        self.assertEqual(self.speichern(arbeitstage="Mo", stunden_je_tag={"Mo": "10:00"})[0], 200)

    def test_schaltjahr_und_jahreswechsel(self):
        s, r = self.js("POST", "/api/abschnitt", {"von": "2028-02-29", "bis": "2029-01-31", "art": "teilzeit", "arbeitstage": "Di",
                                                  "stunden_je_tag": {"Di": "6"}})
        self.assertEqual(s, 200, r)
        a = self.gelesen()
        self.assertEqual((a["von"], a["bis"], a["wochensoll"]), ("2028-02-29", "2029-01-31", "06:00"))

    def test_elternzeit_ohne_stunden_ist_weg2_mit_0(self):
        self.assertEqual(self.speichern(art="elternzeit", wochenstunden=0, arbeitstage="")[0], 200)
        self.assertEqual((self.gelesen()["weg"], self.gelesen()["wochensoll_min"]), (2, 0))


class UrlaubEigeneFreiMitNamen(unittest.TestCase):
    """R4b und U18 über HTTP: PUT /api/urlaub nimmt in eigene_frei Text oder {datum, name}; was die Anfrage nicht schickt, bleibt stehen."""

    def setUp(self):
        """Startet für jeden Test einen Server mit leerer Datenbank auf einem freien Port."""
        self.httpd, self.db = server.erstellen(tempfile.mkdtemp(), 0)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()

    def tearDown(self):
        """Stoppt den Server."""
        self.httpd.shutdown()
        self.httpd.server_close()

    call, js = T.call, T.js

    def frei(self, jahr=2027) -> list:
        """Die einmaligen eigenen freien Tage des Jahres als [(Datum, Name)]."""
        return [(x["datum"].isoformat(), x["name"]) for x in self.db.eigene_feiertage(jahr)]

    def test_objekte_mit_namen(self):
        r = self.js("PUT", "/api/urlaub", {"jahr": 2027, "anspruch": 30, "eigene_frei": [{"datum": "2027-05-07", "name": "Betriebsausflug"}, "2027-12-23"]})
        self.assertEqual(r, (200, {"ok": True}))
        self.assertEqual(self.frei(), [("2027-05-07", "Betriebsausflug"), ("2027-12-23", "")])
        einmalig = [x for x in self.js("GET", "/api/feiertage/2027")[1] if x["quelle"] == "einmalig"]
        self.assertEqual([(x["datum"], x["name"]) for x in einmalig][0], ("2027-05-07", "Betriebsausflug"))

    def test_text_behaelt_den_gespeicherten_namen(self):
        self.js("PUT", "/api/urlaub", {"jahr": 2027, "anspruch": 30, "eigene_frei": [{"datum": "2027-05-07", "name": "Betriebsausflug"}]})
        self.assertEqual(self.js("PUT", "/api/urlaub", {"jahr": 2027, "anspruch": 28, "eigene_frei": ["2027-05-07", "2027-05-08"]})[0], 200)
        self.assertEqual(self.frei(), [("2027-05-07", "Betriebsausflug"), ("2027-05-08", "")])

    def test_ohne_eigene_frei_verliert_nichts(self):
        """U18: Eine Anfrage nur mit Jahr und Anspruch (z. B. die Urlaub-Seite) lässt die freien Tage und ihre Namen stehen."""
        self.js("PUT", "/api/urlaub", {"jahr": 2027, "anspruch": 30, "eigene_frei": [{"datum": "2027-05-07", "name": "Betriebsausflug"}]})
        self.assertEqual(self.js("PUT", "/api/urlaub", {"jahr": 2027, "anspruch": 25})[0], 200)
        self.assertEqual(self.frei(), [("2027-05-07", "Betriebsausflug")])
        self.assertEqual(self.db.jahr_einstellung(2027)["anspruch"], 25)

    def test_ohne_anspruch_bleibt_der_anspruch(self):
        self.js("PUT", "/api/urlaub", {"jahr": 2027, "anspruch": 25})
        self.assertEqual(self.js("PUT", "/api/urlaub", {"jahr": 2027, "eigene_frei": [{"datum": "2027-05-07", "name": "Ausflug"}]})[0], 200)
        self.assertEqual(self.db.jahr_einstellung(2027)["anspruch"], 25)

    def test_leere_liste_loescht(self):
        self.js("PUT", "/api/urlaub", {"jahr": 2027, "anspruch": 30, "eigene_frei": [{"datum": "2027-05-07", "name": "Ausflug"}]})
        self.assertEqual(self.js("PUT", "/api/urlaub", {"jahr": 2027, "anspruch": 30, "eigene_frei": []})[0], 200)
        self.assertEqual(self.frei(), [])

    def test_schaltjahr_und_jahreswechsel(self):
        self.assertEqual(self.js("PUT", "/api/urlaub", {"jahr": 2028, "anspruch": 30, "eigene_frei": [{"datum": "2028-02-29", "name": "Schalttag"}]})[0], 200)
        self.assertEqual(self.frei(2028), [("2028-02-29", "Schalttag")])
        self.assertEqual(self.js("PUT", "/api/urlaub", {"jahr": 2028, "anspruch": 30, "eigene_frei": [{"datum": "2029-02-29", "name": "x"}]})[0], 400)
        self.assertEqual(self.frei(2028), [("2028-02-29", "Schalttag")])
        self.assertEqual(self.frei(2029), [])


class WegeTexte(unittest.TestCase):
    """aufbau.md 7 „Texte mit Wegen“: Meldungen nennen die neuen Orte (Abwesenheit → Urlaub → Erweitert, Module und Profile, Geräte und Anmeldung)."""

    call, js = T.call, T.js

    def tearDown(self):
        """Setzt die Voreinstellungen zurück."""
        server.konfig.zuruecksetzen()

    def test_urlaub_seite_unabhaengig_vom_modul(self):
        self.assertEqual(server.konfig.urlaub_seite(), "Abwesenheit → Urlaub")
        server.konfig.setzen({"module_aus": ["gleittage"]})
        self.assertEqual(server.konfig.urlaub_seite(), "Abwesenheit → Urlaub")

    def test_profil_schon_gewaehlt(self):
        self.assertIn("Einstellungen → Module und Profile", server.konfig.WAHL_SCHON)

    def test_verwaltung_fuehrt_zu_geraete_und_anmeldung(self):
        from kern import zutun
        ziele = {e["id"]: e["ziel"] for e in zutun._admin({"passwort_offen": 1, "papierkorb": 2})}
        self.assertEqual(ziele, {"admin-passwort-offen": "#/einstellungen/geraete", "admin-papierkorb": "#/einstellungen/geraete"})

    def test_meldungen_mit_erweitert(self):
        httpd, db = server.erstellen(tempfile.mkdtemp(), 0)
        threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        self.port = httpd.server_address[1]
        s, r = self.js("PUT", "/api/tag", {"datum": "2031-03-03", "art": "familientag"})
        self.assertEqual((s, r["fehler"]), (400, "Familientage sind für 2031 nicht aktiviert (unter „Abwesenheit → Urlaub → Erweitert“ einschalten)"))
        s, r = self.js("PUT", "/api/tag", {"datum": "2031-03-03", "art": "angespart"})
        self.assertEqual((s, r["fehler"]), (400, "Kein angesparter Urlaub verfügbar (unter „Abwesenheit → Urlaub → Erweitert“ ein Konto anlegen)"))


class KindKrankVorgabe(unittest.TestCase):
    """N5: Limit „Kind krank“ nach Gesetz, Jahr und Dienstverhältnis (Regel kind_krank_dienst); ein eigener Wert gilt mit „eigen“."""

    def setUp(self):
        """Setzt die Voreinstellungen vor und nach dem Test zurück."""
        self.konfig = server.konfig
        self.konfig.zuruecksetzen()
        self.addCleanup(self.konfig.zuruecksetzen)

    def grenzen(self, jahre=(2023, 2024, 2025, 2026, 2027, 2031)) -> list:
        """Limit je Jahr aus den Regeln, die zum Jahr gehören."""
        return [self.konfig.kind_krank_grenze(self.konfig.fuer(date(j, 6, 1)), j) for j in jahre]

    def test_vorgabe_je_jahr_und_dienst(self):
        v = self.konfig.kind_krank_vorgabe
        self.assertEqual([v(j, "gesetzlich") for j in (2023, 2024, 2025, 2026, 2027, 2100)], [10, 15, 15, 15, 10, 10])
        self.assertEqual([v(j, "beamte_by") for j in (2023, 2024, 2025, 2026, 2027, 2100)], [8, 12, 12, 12, 8, 8])
        self.assertTrue(all(0 <= v(j, d) <= self.konfig.GRENZEN["kind_krank_max"][1] for j in range(1970, 2201) for d in ("gesetzlich", "beamte_by")))

    def test_leeres_profil_gesetzlich(self):
        self.assertEqual(self.konfig.CFG["kind_krank_dienst"], "gesetzlich")
        self.assertEqual(self.grenzen(), [10, 15, 15, 15, 10, 10])

    def test_beamte_bayern(self):
        self.konfig.setzen({"kind_krank_dienst": "beamte_by"})
        self.assertEqual(self.grenzen(), [8, 12, 12, 12, 8, 8])

    def test_eigener_wert(self):
        self.konfig.setzen({"kind_krank_dienst": "eigen", "kind_krank_max": 20})
        self.assertEqual(self.grenzen(), [20] * 6)

    def test_zahl_eintippen_heisst_eigen(self):
        """Wer nur kind_krank_max ändert, wählt den eigenen Wert; ein unveränderter Wert (Seite schickt alle Felder) lässt die Wahl stehen."""
        self.konfig.aendern({"kind_krank_max": 10, "wochenstunden": 39}, "ab_datum", "2026-01-01")
        self.assertEqual(self.konfig.fuer(date(2026, 6, 1))["kind_krank_dienst"], "gesetzlich")
        self.konfig.aendern({"kind_krank_max": 0}, "ab_datum", "2027-01-01")
        self.assertEqual(self.grenzen((2026, 2027)), [15, 0])
        self.konfig.aendern({"kind_krank_max": 5, "kind_krank_dienst": "beamte_by"}, "ab_datum", "2028-01-01")
        self.assertEqual(self.grenzen((2028,)), [8])

    def test_wahl_ab_jahr_ueber_jahreswechsel(self):
        self.konfig.aendern({"kind_krank_dienst": "beamte_by"}, "ab_datum_folgend", "2027-01-01")
        self.assertEqual(self.grenzen((2026, 2027, 2028)), [15, 8, 8])

    def test_alte_regeln_ohne_wahl(self):
        """Gespeicherte Regeln vor N5: Limit 10 (die alte Vorgabe) folgt dem Gesetz, ein anderer Wert bleibt der eigene."""
        for alt, erwartet in ((10, "gesetzlich"), (5, "eigen")):
            with self.subTest(alt=alt), tempfile.TemporaryDirectory() as ordner:
                from daten.db import Db
                db = Db(os.path.join(ordner, "t.db"))
                db.meta_setzen("konfig", json.dumps({"versionen": [{"ab": "0001-01-01", "werte": {"kind_krank_max": alt}}]}))
                self.konfig.laden(db)
                self.assertEqual(self.konfig.CFG["kind_krank_dienst"], erwartet)
                self.assertEqual(self.grenzen((2026,)), [15 if alt == 10 else 5])

    def test_unbekannter_dienst(self):
        with self.assertRaises(self.konfig.KonfigFehler):
            self.konfig.pruefen({"kind_krank_dienst": "tarif"})
        self.assertEqual(self.konfig.pruefen({"kind_krank_dienst": "tarif", "wochenstunden": 30}, gespeichert=True), {"wochenstunden": 30.0})

    def test_limit_folgt_dem_dienstverhaeltnis(self):
        from kern import regeln
        self.konfig.setzen({"kind_krank_dienst": "beamte_by"})
        self.assertEqual([regeln.kind_krank_max(j) for j in (2026, 2027)], [12, 8])

    def test_regeln_jahreswechsel_gesetzlich(self):
        """Leeres Profil: 31.12.2026 gilt noch die befristete Erhöhung, ab 2027 wieder die Grundregel (§ 45 SGB V); Schaltjahr 2024 schon 15."""
        from kern import regeln
        self.assertEqual([regeln.kind_krank_max(j) for j in (2023, 2024, 2026, 2027, 2028)], [10, 15, 15, 10, 10])

    def test_regeln_eigener_wert_und_alte_regeln(self):
        """Eigener Wert 0 gilt in jedem Jahr; alte Regeln mit 10 ohne Wahl folgen dem Gesetz (2026: 15)."""
        from kern import regeln
        self.konfig.setzen({"kind_krank_dienst": "eigen", "kind_krank_max": 0})
        self.assertEqual([regeln.kind_krank_max(j) for j in (2025, 2027)], [0, 0])
        with tempfile.TemporaryDirectory() as ordner:
            from daten.db import Db
            db = Db(os.path.join(ordner, "t.db"))
            db.meta_setzen("konfig", json.dumps({"versionen": [{"ab": "0001-01-01", "werte": {"kind_krank_max": 10}}]}))
            self.konfig.laden(db)
            self.assertEqual([regeln.kind_krank_max(j) for j in (2026, 2027)], [15, 10])

    def test_altes_geraet_aendert_nur_die_zahl(self):
        """Ein Gerät vor N5 kennt kind_krank_dienst nicht und reicht „gesetzlich“ über UNBEKANNT weiter. Ändert die Person dort nur
        kind_krank_max auf 20, muss auf dem neuen Gerät die eigene Zahl gelten (wie _eigener_kind_krank_wert auf dem neuen Gerät)."""
        from unittest import mock
        from kern import regeln
        with tempfile.TemporaryDirectory() as ordner:
            from daten.db import Db
            db = Db(os.path.join(ordner, "t.db"))
            db.meta_setzen("konfig", json.dumps({"versionen": [{"ab": "0001-01-01", "werte": {"kind_krank_max": 10, "kind_krank_dienst": "gesetzlich"}}]}))
            alt = {k: v for k, v in self.konfig.STANDARD.items() if k != "kind_krank_dienst"}
            with mock.patch.dict(self.konfig.STANDARD, alt, clear=True), mock.patch.object(self.konfig, "_eigener_kind_krank_wert", lambda neu, bisher: neu):
                self.konfig.laden(db)                                                    # altes Gerät
                self.konfig.aendern({"kind_krank_max": 20}, "rueckwirkend")
                self.konfig.speichern(db)
            self.konfig.laden(db)                                                        # neues Gerät
            self.assertEqual([regeln.kind_krank_max(j) for j in (2026, 2027)], [20, 20])


class KindKrankWahlJeJahr(unittest.TestCase):
    """Fehler 22.11.: GET /api/urlaub/<J> nennt das Dienstverhältnis des Jahres (dieselben Regeln wie kind_krank_max). Die Seite zeigte
    sonst die Wahl von heute: nach „Beamte ab 2027“ stand bei 2027 wieder „gesetzlich“, und ein weiteres Speichern hätte es zurückgestellt."""

    setUp, call, js = TeilzeitJeTagRoute.setUp, T.call, T.js

    def tearDown(self):
        """Stoppt den Server und setzt die Voreinstellungen zurück."""
        TeilzeitJeTagRoute.tearDown(self)
        server.konfig.zuruecksetzen()

    def wahl(self, ab: str, dienst: str, zahl: int = 15) -> None:
        """Speichert wie die Seite (kindKrankSpeichern): ab dem 1.1. für alle folgenden Versionen."""
        s, r = self.js("PUT", "/api/konfig", {"modus": "ab_datum_folgend", "ab": ab, "werte": {"kind_krank_dienst": dienst, "kind_krank_max": zahl}})
        self.assertEqual(s, 200, r)

    def jahre(self, *jahre) -> list:
        """(Dienstverhältnis, Limit) je Jahr aus GET /api/urlaub/<J>."""
        return [(u["kind_krank_dienst"], u["kind_krank_max"]) for u in (self.js("GET", f"/api/urlaub/{j}")[1] for j in jahre)]

    def test_leeres_profil(self):
        self.assertEqual(self.jahre(2023, 2024, 2027), [("gesetzlich", 10), ("gesetzlich", 15), ("gesetzlich", 10)])

    def test_beamte_ab_folgejahr_und_zurueck(self):
        self.wahl("2027-01-01", "beamte_by")
        self.assertEqual(self.jahre(2024, 2027, 2028), [("gesetzlich", 15), ("beamte_by", 8), ("beamte_by", 8)])
        self.wahl("2027-01-01", "gesetzlich", 8)                                   # Rückweg: die Seite schickt die gezeigte Zahl mit
        self.assertEqual(self.jahre(2027, 2028), [("gesetzlich", 10), ("gesetzlich", 10)])

    def test_vergangenes_jahr_schaltjahr_und_eigener_wert(self):
        self.wahl("2024-01-01", "beamte_by")
        self.assertEqual(self.jahre(2023, 2024, 2027), [("gesetzlich", 10), ("beamte_by", 12), ("beamte_by", 8)])
        self.wahl("2028-01-01", "eigen", 0)
        self.assertEqual(self.jahre(2027, 2028, 2029), [("beamte_by", 8), ("eigen", 0), ("eigen", 0)])


class StartwerteRoute(unittest.TestCase):
    """R6 über HTTP: Zeiten in beiden Schreibweisen, Hinweis beim Verschieben von „Erfassung gültig ab“ (Auflage Prüfung Stufe c)."""
    START = {"ab": "2025-06-16", "ho": "300:00", "dst": "240:00", "urlaub": 12, "gleittage": 3, "krank": 4, "kind_krank": 0, "gleitzeit": "+12:30"}

    setUp, tearDown = TeilzeitJeTagRoute.setUp, TeilzeitJeTagRoute.tearDown
    call, js = T.call, T.js

    def test_zeiten_beide_schreibweisen(self):
        self.assertEqual(self.js("PUT", "/api/startwerte", {**self.START, "ho": "300,5", "dst": "240"})[0], 200)
        sw = self.db.startwerte_lesen()
        self.assertEqual((sw.ho_min, sw.dst_min), (18030, 14400))

    def test_verschieben_nennt_den_neuen_stand(self):
        self.assertEqual(self.js("PUT", "/api/startwerte", self.START), (200, {"ok": True, "hinweise": []}))
        s, r = self.js("PUT", "/api/startwerte", {**self.START, "ab": "2025-07-01", "gleitzeit": ""})
        self.assertEqual(s, 200, r)
        self.assertEqual(r["hinweise"], ["Erfassung gültig ab jetzt 01.07.2025 (vorher 16.06.2025): Gleitzeit- und Freizeitkonto zeigen den Stand vom "
                                         "30.06.2025, Einträge vor dem 01.07.2025 zählen nicht."])
        s, r = self.js("PUT", "/api/startwerte", {**self.START, "ab": "2025-07-01"})
        self.assertEqual(r["hinweise"], [])                                       # gleiches Datum: nichts verschoben

    def test_erstes_setzen_und_jahreswechsel(self):
        self.assertEqual(self.js("PUT", "/api/startwerte", {**self.START, "ab": "2025-12-31"})[1]["hinweise"], [])
        s, r = self.js("PUT", "/api/startwerte", {"ab": "2026-01-01", "ho": "0:00", "dst": "0", "urlaub": 0, "gleittage": 0, "krank": 0, "kind_krank": 0})
        self.assertEqual(s, 200, r)
        self.assertIn("vorher 31.12.2025", r["hinweise"][-1])


if __name__ == "__main__":
    unittest.main()
