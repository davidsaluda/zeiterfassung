# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Anmeldedienst: „Angemeldete Geräte sehen und überall abmelden“ (Z5, Entscheidung des Entwicklers 14.12.2026). Jede Person sieht ihre
Browser-Sitzungen und Geräte-Schlüssel (Art grob, seit, zuletzt aktiv, „dieses Gerät“), meldet einzelne oder alle anderen ab; ein Admin beendet
alle einer Person. Nur Wegwerf-Ordner und 127.0.0.1."""
import json
import os
import re
import time
import unittest
from unittest import mock

from tests.test_anmeldedienst import GLEICH, KleinBasis, anmeldedienst, passwort

UA_CHROME_WINDOWS = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
UA_FIREFOX_ANDROID = "Mozilla/5.0 (Android 14; Mobile; rv:133.0) Gecko/133.0 Firefox/133.0"
ZEIT = re.compile(r"\d{4}-\d\d-\d\d(T\d\d:\d\d)?")
FELDER = {"id", "typ", "art", "name", "seit", "zuletzt", "dieses"}


class SitzungenBasis(KleinBasis):
    """Hilfen: anmelden mit User-Agent, Gerät anmelden, Liste holen, Aktionen senden."""

    def anmelden_mit(self, benutzer, ua):
        """Anmeldung per JSON mit diesem User-Agent -> Sitzungswert."""
        _, kopf, _ = self.anfrage("POST", "/anmelden", {"benutzer": benutzer, "passwort": passwort(benutzer)}, {**GLEICH, "User-Agent": ua})
        return self.sitzung_aus(kopf)

    def geraet(self, benutzer, fassung=None, name="Pixel"):
        """Meldet ein Gerät an wie die App (mit Fassung) -> Geräte-Schlüssel."""
        daten = {"benutzer": benutzer, "passwort": passwort(benutzer), "name": name, **({"fassung": fassung} if fassung else {})}
        status, _, text = self.anfrage("POST", "/anmeldedienst/geraet", daten)
        self.assertEqual(status, 200, text)
        return json.loads(text)["schluessel"]

    def ablage(self, schluessel) -> int:
        """GET /api/ablage mit dem Geräte-Schlüssel -> Status."""
        return self.anfrage("GET", "/api/ablage", kopf={"Authorization": f"Bearer {schluessel}"})[0]

    def alle(self, sitzung) -> list:
        """GET /anmeldedienst/sitzungen der angemeldeten Person -> Einträge."""
        status, _, text = self.anfrage("GET", "/anmeldedienst/sitzungen", kopf=GLEICH, sitzung=sitzung)
        self.assertEqual(status, 200, text)
        return json.loads(text)["sitzungen"]

    def post(self, sitzung, weg, daten):
        """POST mit JSON von der eigenen Seite -> (Status, Antwort als dict)."""
        status, _, text = self.anfrage("POST", weg, daten, GLEICH, sitzung)
        return status, json.loads(text or b"{}")

    def api(self, sitzung) -> int:
        """Eine Anfrage an die App hinter der Sitzung -> Status."""
        return self.anfrage("GET", "/api/x", sitzung=sitzung)[0]


class ListeTest(SitzungenBasis):
    """GET /anmeldedienst/sitzungen: Browser und Geräte der Person mit grober Art, seit, zuletzt aktiv und „dieses Gerät“."""

    def test_browser_und_geraete_mit_art(self):
        self.starten("anna")
        a = self.anmelden_mit("anna", UA_CHROME_WINDOWS)
        self.anmelden_mit("anna", UA_FIREFOX_ANDROID)
        self.geraet("anna", "android", "Pixel 8")
        self.geraet("anna", "desktop", "Windows")
        self.geraet("anna", name="Alt")                                                # ältere App ohne Fassung
        liste = self.alle(a)
        self.assertEqual(len(liste), 5)
        for e in liste:
            self.assertEqual(set(e), FELDER)
            self.assertRegex(e["id"], r"^[0-9a-f]{32}$")
            self.assertRegex(e["seit"], ZEIT)
            self.assertRegex(e["zuletzt"], ZEIT)
        self.assertEqual([e["dieses"] for e in liste], [True, False, False, False, False])     # dieses Gerät zuerst
        self.assertEqual(liste[0]["art"], "Browser · Chrome · Windows")
        self.assertEqual(sorted(e["art"] for e in liste[1:]), ["Android-App", "App", "Browser · Firefox · Android", "Windows-App"])
        self.assertEqual({e["name"] for e in liste if e["typ"] == "app"}, {"Pixel 8", "Windows", "Alt"})
        self.assertEqual({e["typ"] for e in liste if e["art"].startswith("Browser")}, {"browser"})

    def test_neues_geraet_seit_mit_uhrzeit(self):
        """Ein neu angemeldetes Gerät trägt „angemeldet seit“ mit Datum und Uhrzeit wie die Browser-Sitzungen."""
        self.starten("anna")
        a = self.anmelden_mit("anna", UA_CHROME_WINDOWS)
        self.geraet("anna", "android", "Pixel 8")
        app = next(e for e in self.alle(a) if e["typ"] == "app")
        self.assertRegex(app["seit"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d$")

    def test_altes_geraet_seit_nur_datum(self):
        """Ein Gerät aus der Zeit vor der Uhrzeit (seit nur als Datum, ohne zuletzt) bleibt lesbar: seit und zuletzt aktiv = das Datum."""
        self.starten("anna")
        a = self.anmelden_mit("anna", UA_CHROME_WINDOWS)
        self.geraet("anna", "android", "Pixel 8")
        daten = anmeldedienst.liste_lesen(self.liste)
        daten["personen"][0]["geraete"][0]["seit"] = "2026-11-18"
        daten["personen"][0]["geraete"][0].pop("zuletzt", None)
        anmeldedienst.liste_schreiben(self.liste, daten)
        self.pf.geraet_zuletzt.clear()
        app = next(e for e in self.alle(a) if e["typ"] == "app")
        self.assertEqual((app["seit"], app["zuletzt"]), ("2026-11-18", "2026-11-18"))

    def test_unbekannter_browser_nur_browser(self):
        self.starten("anna")
        self.assertEqual(self.alle(self.anmelden_mit("anna", "irgendwas/1.0"))[0]["art"], "Browser")

    def test_zuletzt_aktiv_wird_gemerkt(self):
        """Jede Anfrage mit Sitzung oder Geräte-Schlüssel setzt „zuletzt aktiv“ (im Speicher, ohne die Datei je Anfrage zu schreiben)."""
        self.starten("anna")
        a = self.anmelden_mit("anna", UA_CHROME_WINDOWS)
        b = self.anmelden_mit("anna", UA_FIREFOX_ANDROID)
        s = self.geraet("anna", "android")
        frueher = time.time() - 3 * 86400
        with self.pf.lock:
            for angaben in self.pf.sitzung_angaben.values():
                angaben["zuletzt"] = frueher
        self.pf.geraet_zuletzt.clear()
        alt = {e["art"]: e["zuletzt"] for e in self.alle(a)}
        with mock.patch.object(anmeldedienst.anmelde_sitzungen, "sitzungen_schreiben", wraps=anmeldedienst.sitzungen_schreiben) as schreiben:
            self.assertEqual(self.api(b), 200)
            self.assertEqual(self.ablage(s), 200)
        self.assertEqual(schreiben.call_count, 0)
        neu = {e["art"]: e["zuletzt"] for e in self.alle(a)}
        heute = time.strftime("%Y-%m-%dT%H:")
        self.assertTrue(neu["Browser · Firefox · Android"].startswith(heute[:11]), neu)
        self.assertNotEqual(neu["Browser · Firefox · Android"], alt["Browser · Firefox · Android"])
        self.assertTrue(neu["Android-App"].startswith(heute[:11]), neu)

    def test_ungueltige_eintraege_fehlen(self):
        """Abgelaufene Sitzungen und Geräte mit altem Salz (neues Passwort) erscheinen nicht."""
        self.starten("anna")
        a = self.anmelden_mit("anna", UA_CHROME_WINDOWS)
        self.anmelden_mit("anna", UA_FIREFOX_ANDROID)
        self.geraet("anna", "android")
        with self.pf.lock:
            k = next(k for k in self.pf.sitzungen if k != anmeldedienst.schluessel_hash(a))
            s = self.pf.sitzungen[k]
            self.pf.sitzungen[k] = (s[0], s[1], time.time() - 1, s[3])
        daten = anmeldedienst.liste_lesen(self.liste)
        daten["personen"][0]["geraete"][0]["salz"] = "alt"
        anmeldedienst.liste_schreiben(self.liste, daten)
        self.assertEqual([e["dieses"] for e in self.alle(a)], [True])

    def test_neustart_behaelt_kennung_und_art(self):
        """Kennung, Art und „zuletzt aktiv“ der Sitzung stehen in sitzungen.json (nur so lange wie die Sitzung) und gelten nach einem Neustart weiter."""
        self.starten("anna")
        a = self.anmelden_mit("anna", UA_CHROME_WINDOWS)
        vorher = self.alle(a)
        self.pf.beenden()
        self.pf = None
        self.starten()
        nachher = self.alle(a)
        self.assertEqual([(e["id"], e["art"], e["seit"]) for e in nachher], [(e["id"], e["art"], e["seit"]) for e in vorher])

    def test_alte_sitzungsdatei_ohne_angaben(self):
        """Eine sitzungen.json von vorher (nur kennung, salz, ablauf, beginn) lädt; die Sitzung erscheint als „Browser“ mit neuer zufälliger Kennung."""
        self.starten("anna")
        a = self.anmelden_mit("anna", UA_CHROME_WINDOWS)
        datei = os.path.join(os.path.dirname(self.liste), anmeldedienst.SITZUNGEN_DATEI)
        self.pf.beenden()
        self.pf = None
        with open(datei, encoding="utf-8") as f:
            daten = json.load(f)
        alt = {k: {f: s[f] for f in ("kennung", "salz", "ablauf", "beginn")} for k, s in daten.items()}
        anmeldedienst.liste_schreiben(datei, alt)
        self.starten()
        liste = self.alle(a)
        self.assertEqual([(e["art"], e["dieses"]) for e in liste], [("Browser", True)])
        self.assertRegex(liste[0]["id"], r"^[0-9a-f]{32}$")


class AbmeldenTest(SitzungenBasis):
    """Einzelne Sitzung oder ein Gerät abmelden, „Alle anderen Geräte abmelden“, Admin beendet alle einer Person, Passwort vergessen."""

    def test_einzelne_sitzung_und_geraet_abmelden(self):
        self.starten("anna")
        a = self.anmelden_mit("anna", UA_CHROME_WINDOWS)
        b = self.anmelden_mit("anna", UA_FIREFOX_ANDROID)
        s = self.geraet("anna", "android")
        andere = {e["typ"]: e["id"] for e in self.alle(a) if not e["dieses"]}
        self.assertEqual(self.post(a, "/anmeldedienst/sitzung-beenden", {"id": andere["browser"]}), (200, {"ok": True}))
        self.assertEqual((self.api(b), self.api(a)), (401, 200))
        self.assertEqual(self.post(a, "/anmeldedienst/sitzung-beenden", {"id": andere["app"]}), (200, {"ok": True}))
        self.assertEqual(self.ablage(s), 401)                                          # das Gerät muss sich neu anmelden
        self.assertEqual([e["dieses"] for e in self.alle(a)], [True])
        self.assertEqual(self.post(a, "/anmeldedienst/sitzung-beenden", {"id": andere["browser"]})[0], 400)     # schon weg

    def test_ueberall_sonst_abmelden(self):
        self.starten("anna")
        a = self.anmelden_mit("anna", UA_CHROME_WINDOWS)
        b = self.anmelden_mit("anna", UA_FIREFOX_ANDROID)
        s = self.geraet("anna", "android")
        self.assertEqual(self.post(a, "/anmeldedienst/sitzungen-beenden", {}), (200, {"ok": True, "beendet": 2}))
        self.assertEqual((self.api(a), self.api(b), self.ablage(s)), (200, 401, 401))
        self.assertEqual([e["dieses"] for e in self.alle(a)], [True])

    def test_ueberall_sonst_ohne_andere_schreibt_nichts(self):
        """Begrenzung: Ohne andere Sitzung oder Gerät schreibt die Aktion keine Datei (Schreiben nur bei einer Änderung)."""
        self.starten("anna")
        a = self.anmelden_mit("anna", UA_CHROME_WINDOWS)
        with mock.patch.object(anmeldedienst.anmelde_sitzungen, "sitzungen_schreiben") as sitzungen, mock.patch.object(anmeldedienst.anmelde_grund, "liste_schreiben") as liste:
            for _ in range(5):
                self.assertEqual(self.post(a, "/anmeldedienst/sitzungen-beenden", {}), (200, {"ok": True, "beendet": 0}))
        self.assertEqual((sitzungen.call_count, liste.call_count), (0, 0))

    def test_admin_beendet_alle_einer_person(self):
        self.starten("anna", "ben")
        a = self.anmelden("anna")
        b = self.anmelden("ben")
        s = self.geraet("ben", "desktop")
        self.assertEqual(self.post(b, "/anmeldedienst/admin/sitzungen-beenden", {"id": self.ids["anna"]})[0], 403)   # ben ist kein Admin
        self.assertEqual(self.post(a, "/anmeldedienst/admin/sitzungen-beenden", {"id": self.ids["ben"]}), (200, {"ok": True, "beendet": 2}))
        self.assertEqual((self.api(b), self.ablage(s), self.api(a)), (401, 401, 200))
        self.assertEqual(self.post(a, "/anmeldedienst/admin/sitzungen-beenden", {"id": "p0000000"})[0], 400)

    def test_admin_fuer_sich_selbst_behaelt_diese_sitzung(self):
        """Wählt der Admin sich selbst, enden seine anderen Sitzungen und Geräte, die gerade benutzte bleibt (kein 401 nach der Meldung)."""
        self.starten("anna")
        a = self.anmelden_mit("anna", UA_CHROME_WINDOWS)
        a2 = self.anmelden_mit("anna", UA_CHROME_WINDOWS)
        s = self.geraet("anna", "desktop")
        self.assertEqual(self.post(a, "/anmeldedienst/admin/sitzungen-beenden", {"id": self.ids["anna"]}), (200, {"ok": True, "beendet": 2}))
        self.assertEqual((self.api(a), self.api(a2), self.ablage(s)), (200, 401, 401))

    def test_passwort_vergessen_beendet_alle(self):
        """Nachweis (galt schon vorher über das Salz): Nach „Passwort vergessen“ gelten keine Sitzung und kein Geräte-Schlüssel mehr."""
        self.starten("anna")
        a = self.anmelden_mit("anna", UA_CHROME_WINDOWS)
        s = self.geraet("anna", "android")
        token, link_hash = anmeldedienst.link_neu()
        daten = anmeldedienst.liste_lesen(self.liste)
        daten["personen"][0][anmeldedienst.FELD_ZURUECKSETZEN] = [anmeldedienst.link_felder(link_hash, 3600)]
        anmeldedienst.liste_schreiben(self.liste, daten)
        self.pf.passwort_neu_per_link(token, anmeldedienst.passwort_hash("ganz-neues-pw-1", 1000))
        self.assertEqual((self.api(a), self.ablage(s)), (401, 401))
        neu = self.anmelden("anna", "ganz-neues-pw-1")
        self.assertEqual([e["dieses"] for e in self.alle(neu)], [True])

    def test_unbekannte_kennung_ohne_dateizugriff(self):
        """Begrenzung: Eine Kennung, die die Person weder als Sitzung noch als Gerät hat, wird ohne Sperrdatei und Schreiben abgelehnt."""
        self.starten("anna")
        a = self.anmelden_mit("anna", UA_CHROME_WINDOWS)
        self.geraet("anna", "android")
        self.alle(a)
        with mock.patch.object(anmeldedienst.anmelde_grund, "_liste_aendern") as aendern:
            for _ in range(5):
                self.assertEqual(self.post(a, "/anmeldedienst/sitzung-beenden", {"id": "f" * 32})[0], 400)
        self.assertEqual(aendern.call_count, 0)

    def test_geraet_zuletzt_gedrosselt(self):
        """„zuletzt aktiv“ eines Geräts geht höchstens alle GERAET_ZULETZT_TAKT in die Liste, nicht je Sync-Anfrage."""
        self.starten("anna")
        s = self.geraet("anna", "android")
        self.assertEqual(self.ablage(s), 200)                                          # erste Aktivität: einmal schreiben
        with mock.patch.object(anmeldedienst.anmelde_grund, "liste_schreiben", wraps=anmeldedienst.liste_schreiben) as schreiben:
            for _ in range(3):
                self.assertEqual(self.ablage(s), 200)
        self.assertEqual(schreiben.call_count, 0)

    def test_alter_weg_raeumt_zuletzt_auf(self):
        """Der alte Weg /anmeldedienst/geraet-entfernen (nur noch für offene alte Seiten) vergisst „zuletzt aktiv“ des Geräts im Speicher."""
        self.starten("anna")
        a = self.anmelden_mit("anna", UA_CHROME_WINDOWS)
        s = self.geraet("anna", "android")
        self.assertEqual(self.ablage(s), 200)
        gid = next(e["id"] for e in self.alle(a) if e["typ"] == "app")
        self.assertIn(gid, self.pf.geraet_zuletzt)
        self.assertEqual(self.post(a, "/anmeldedienst/geraet-entfernen", {"id": gid}), (200, {"ok": True}))
        self.assertNotIn(gid, self.pf.geraet_zuletzt)

    def test_neues_passwort_entfernt_alte_geraete(self):
        """Speicherung nur so lange, wie die Anmeldung gilt: Nach „Passwort vergessen“ und nach Zurücksetzen durch den Admin stehen die
        ungültigen Geräte samt Art und „zuletzt aktiv“ nicht mehr in der Liste."""
        self.starten("anna", "ben")
        self.geraet("anna", "android")
        self.geraet("ben", "desktop")
        token, link_hash = anmeldedienst.link_neu()
        daten = anmeldedienst.liste_lesen(self.liste)
        daten["personen"][0][anmeldedienst.FELD_ZURUECKSETZEN] = [anmeldedienst.link_felder(link_hash, 3600)]
        anmeldedienst.liste_schreiben(self.liste, daten)
        self.pf.passwort_neu_per_link(token, anmeldedienst.passwort_hash("ganz-neues-pw-1", 1000))
        self.pf.passwort_zuruecksetzen(self.ids["ben"], self.ids["anna"])
        self.assertEqual([p.get("geraete") for p in anmeldedienst.personen_lesen(self.liste)], [None, None])

    def zuletzt_gemerkt(self, *benutzer) -> dict:
        """Meldet je Person ein Gerät an und nutzt es einmal -> {Benutzer: Geräte-ID}, „zuletzt aktiv“ steht im Speicher."""
        ids = {}
        for b in benutzer:
            self.assertEqual(self.ablage(self.geraet(b, "android")), 200)
            person = next(p for p in anmeldedienst.personen_lesen(self.liste) if p["kennung"] == self.ids[b])
            ids[b] = person["geraete"][-1]["id"]
            self.assertIn(ids[b], self.pf.geraet_zuletzt)
        return ids

    def test_zuletzt_weg_bei_passwort_sperre_loeschen(self):
        """Neues Passwort (Link), Zurücksetzen, Sperre und Löschen vergessen „zuletzt aktiv“ der Geräte der Person im Speicher;
        andere Personen behalten ihres."""
        self.starten("anna", "ben", "carl", "dora")
        ids = self.zuletzt_gemerkt("anna", "ben", "carl", "dora")
        schritte = {
            "ben": lambda: self.pf.passwort_zuruecksetzen(self.ids["ben"], self.ids["anna"]),
            "carl": lambda: self.pf.sperren(self.ids["carl"], True, self.ids["anna"]),
            "dora": lambda: self.pf.loeschen(self.ids["dora"], self.ids["anna"]),
        }
        for benutzer, schritt in schritte.items():
            with self.subTest(benutzer):
                schritt()
                self.assertNotIn(ids[benutzer], self.pf.geraet_zuletzt)
        self.assertIn(ids["anna"], self.pf.geraet_zuletzt)

    def test_zuletzt_bleibt_mit_ausser(self):
        """„Alle anderen Geräte abmelden“ (sitzungen_beenden mit ausser) räumt die Geräte nicht mit ab; das macht geraete_beenden."""
        self.starten("anna")
        ids = self.zuletzt_gemerkt("anna")
        self.pf.sitzungen_beenden(self.ids["anna"], ausser="x")
        self.assertIn(ids["anna"], self.pf.geraet_zuletzt)

    def test_zuletzt_weg_bei_passwort_per_link(self):
        """Neues Passwort über „Passwort vergessen“ vergisst „zuletzt aktiv“ der Geräte der Person."""
        self.starten("anna")
        ids = self.zuletzt_gemerkt("anna")
        token, link_hash = anmeldedienst.link_neu()
        daten = anmeldedienst.liste_lesen(self.liste)
        daten["personen"][0][anmeldedienst.FELD_ZURUECKSETZEN] = [anmeldedienst.link_felder(link_hash, 3600)]
        anmeldedienst.liste_schreiben(self.liste, daten)
        self.pf.passwort_neu_per_link(token, anmeldedienst.passwort_hash("ganz-neues-pw-1", 1000))
        self.assertNotIn(ids["anna"], self.pf.geraet_zuletzt)

    def test_ua_tabellen_wie_app(self):
        """Die Art im Anmeldedienst nutzt dieselben Merkmale wie die App (sync.UA_BROWSER, UA_SYSTEM); der Dienst ist eigenständig, darum eine Kopie."""
        from daten import sync
        self.assertEqual((anmeldedienst.UA_BROWSER, anmeldedienst.UA_SYSTEM), (sync.UA_BROWSER, sync.UA_SYSTEM))


if __name__ == "__main__":
    unittest.main()


WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@unittest.skipUnless(os.path.isfile(os.path.join(WURZEL, "WEITERGABE.md")), "nur im Quellprojekt")
class DokuTest(unittest.TestCase):
    """Prüfrunde Z5: Die Doku nennt die Karte „Angemeldete Geräte“ mit ihren Wegen und sagt, was gespeichert wird."""

    WURZEL = WURZEL

    def lesen(self, name):
        """Liest eine Doku-Datei des Repos."""
        with open(os.path.join(self.WURZEL, name), encoding="utf-8") as f:
            return f.read()

    def test_alter_name_weg(self):
        """„Meine Geräte“ steht in keiner Haupt-Doku mehr."""
        for name in ("README.md", "DESKTOP.md", "WEITERGABE.md"):
            with self.subTest(name):
                self.assertNotIn("Meine Geräte", self.lesen(name))

    def test_readme_nennt_wege(self):
        """README (Sicherheit) nennt alle Wege der Karte."""
        readme = self.lesen("README.md")
        for weg in ("GET /anmeldedienst/sitzungen", "POST /anmeldedienst/sitzung-beenden", "POST /anmeldedienst/sitzungen-beenden",
                    "POST /anmeldedienst/admin/sitzungen-beenden"):
            with self.subTest(weg):
                self.assertIn(weg, readme)
        wege = next(z for z in readme.splitlines() if z.startswith("- **Sicherheit der Geräte-Anmeldung"))
        self.assertIn("`GET /anmeldedienst/sitzungen`", wege)                    # Aufzählung „Wege des Anmeldedienstes“
        self.assertNotIn("nur SHA-256 der Cookie-Werte", readme)          # sitzungen.json trägt seit Z5 auch Art und Zeitpunkte

    def test_art_und_admin_genau(self):
        """Anmeldedienst-README: Art der Apps kommt aus der Fassung der Anmeldung; der Admin beendet Sitzungen und Geräte, seine eigene bleibt."""
        text = self.lesen("anmeldedienst/README.md")
        self.assertIn("Apps als Android-App oder Windows-App nach der Fassung, die die App bei der Anmeldung mitschickt", text)
        self.assertIn("alle Browser-Sitzungen und Geräte beenden (`POST /anmeldedienst/admin/sitzungen-beenden` `{\"id\"}`); wählt er sich "
                      "selbst, bleibt seine gerade benutzte Sitzung.", text)

    def test_hilfe_link_geraete_verwalten(self):
        """Die Hilfe-Karte „Wo bin ich am Server angemeldet?“ verweist auf den Wiki-Abschnitt „Geräte verwalten“."""
        self.assertIn('angemeldete_geraete: "Server-Docker-Synchronisieren#geräte-verwalten"', self.lesen("app/web/seiten/hilfe.js"))

    def test_ip_und_sicherungen_genannt(self):
        """Anmeldedienst-README: IP-Adresse und User-Agent werden nicht gespeichert (mit Grund), Sicherungen des Datenordners enthalten die Zeitpunkte."""
        text = self.lesen("anmeldedienst/README.md")
        self.assertIn("IP-Adresse und vollständiger User-Agent werden nicht gespeichert", text)
        self.assertIn("Sicherung des Datenordners", text)


class TexteTest(unittest.TestCase):
    """Prüfrunde Z5, Runde 2: Texte der App nutzen den neuen Begriff und sagen dasselbe zum neuen Passwort."""

    def lesen(self, name):
        """Liest eine Datei unter app/web."""
        with open(os.path.join(WURZEL, "app", "web", name), encoding="utf-8") as f:
            return f.read()

    def test_geraet_ungueltig_neuer_begriff(self):
        self.assertIn("Dieses Gerät ist beim Server abgemeldet (Passwort geändert oder unter „Angemeldete Geräte“ abgemeldet). Bitte mit "
                      "Benutzername oder E-Mail und Passwort neu anmelden.", self.lesen("grundlage.js"))

    def test_kein_alter_name_im_stil(self):
        self.assertNotIn("Meine Geräte", self.lesen("grundlage.css"))

    def test_hilfe_und_karte_gleich_zum_passwort(self):
        """Ein neues Passwort beendet alle Sitzungen (passwort_neu_per_link); Karte und Hilfe sagen „alle“."""
        self.assertIn("Ein neues Passwort meldet alle ab.", self.lesen("seiten/einstellungen_geraete.js"))
        hilfe = self.lesen("seiten/hilfe.js")
        self.assertIn("Ein neues Passwort meldet ohnehin alle ab.", hilfe)
        self.assertNotIn("alle anderen ab.`", hilfe)
