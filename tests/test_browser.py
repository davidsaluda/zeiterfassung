# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Die Browser-Fassung (mobil/web): derselbe Dienst und derselbe Rechenkern, aber ohne Netz-Anschluss. Die Seite reicht jede Anfrage
an web_start.anfrage() weiter (im Browser läuft Python als WebAssembly, dort gibt es keine Ports). Hier läuft dieselbe Datei unter normalem Python."""
import base64
import json
import os
import sys
import tempfile
import unittest
from datetime import date, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "mobil", "web"))
import web_start  # noqa: E402

import pruefdaten  # noqa: E402
import server  # noqa: E402
import urheber  # noqa: E402

SICHERUNG_ALT_TAGE = 61                         # wie in pruef_webapp.mjs: über jeder Grenze, ab der „Zu tun“ die Sicherung mahnt
UMGEBUNG = ("HO_PLATTFORM", "HO_DATEN", "HO_SICHERUNG_ZIEL", "HO_SICHERUNG_ART")


class Browser(unittest.TestCase):
    """Prüft die Web-App ohne Server (web_start): Tage, Kopfzeilen, Sicherung, Sync über Dateien, Rechenwerte und Schutz wie beim Server."""
    def setUp(self):
        """Merkt die Umgebung und startet die Web-App in einem Temp-Ordner."""
        self.alt = {k: os.environ.get(k) for k in UMGEBUNG}
        self.ordner = tempfile.TemporaryDirectory()
        web_start.starten(self.ordner.name)

    def tearDown(self):
        """Beendet die Web-App, räumt den Temp-Ordner weg und stellt die Umgebung wieder her."""
        web_start.beenden()
        self.ordner.cleanup()
        for k, v in self.alt.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def js(self, methode, pfad, daten=None, cookie=""):
        """Schickt eine Anfrage an die Web-App (JSON optional, Cookie optional) und liefert (Status, JSON-Körper)."""
        status, kopf, inhalt = web_start.anfrage(methode, pfad, "application/json" if daten is not None else "", cookie,
                                                 json.dumps(daten).encode() if daten is not None else b"")
        return status, json.loads(inhalt)

    def test_version_nennt_die_plattform(self):
        self.assertEqual(self.js("GET", "/api/version"), (200, {"version": server.VERSION, "name": urheber.VERSIONSNAME, "plattform": "browser", "fern": False}))

    def test_tag_eintragen_und_lesen(self):
        self.assertEqual(self.js("PUT", "/api/tag", {"datum": "2027-01-04", "ho": "7:45", "dst": "", "art": "", "notiz": "x"})[0], 200)
        status, monat = self.js("GET", "/api/monat/2027/1")
        self.assertEqual((status, monat["tage"][3]["ho"], monat["text"]["quote"]), (200, "07:45", "100,00 %"))

    def test_antwort_ist_nicht_gepackt_und_traegt_die_kopfzeilen(self):
        status, kopf, inhalt = web_start.anfrage("GET", "/api/monat/2027/1.pdf")
        kopf = dict(kopf)
        self.assertEqual((status, kopf["Content-Type"], inhalt[:4]), (200, "application/pdf", b"%PDF"))
        self.assertIn("attachment", kopf["Content-Disposition"])
        self.assertNotIn("Content-Encoding", kopf)

    def test_erster_start_ohne_sync_mahnung_mit_einrichtung(self):
        """Abnahme 30.11.2026: Der Speicher der Seite ist kein eingerichtetes Synchronisieren. Frisch: keine Mahnung zum Passwort,
        die Einrichtung erscheint; mit dem ersten Tag mahnt „Zu tun“ die Sicherung wie in jeder Fassung."""
        kennungen = lambda: [e["id"] for e in self.js("GET", "/api/zutun")[1]["eintraege"]]
        self.assertNotIn("abgleich-passwort", kennungen())
        self.assertEqual(self.js("GET", "/api/einrichtung"), (200, {"zeigen": True}))
        self.assertEqual(self.js("PUT", "/api/einrichtung", {"stand": "uebersprungen"}), (200, {"zeigen": False}))
        self.assertTrue(self.js("GET", "/api/demo")[1]["angebot"])                       # danach die Karte „Erst einmal ausprobieren?“
        vor_langem = (date.today() - timedelta(days=SICHERUNG_ALT_TAGE)).isoformat()
        self.js("PUT", "/api/tag", {"datum": vor_langem, "ho": "7:45", "dst": "", "art": "", "notiz": ""})
        self.assertIn("sicherung-nie", kennungen())
        self.js("POST", "/api/handysicherung/passwort", {"passwort": "pruef-passwort-1"})      # Passwort für die Sicherung, synchronisiert wird nicht
        self.assertFalse(self.js("GET", "/api/abgleich")[1]["sync_eingerichtet"])
        self.assertIn("sicherung-nie", kennungen())
        self.js("POST", "/api/abgleich/jetzt", {})
        self.assertTrue(self.js("GET", "/api/abgleich")[1]["sync_eingerichtet"])

    def test_rechenwerte_wie_in_jeder_fassung(self):
        self.assertEqual(web_start.selbsttest(), f"{pruefdaten.anzahl()} Rechenwerte, 0 Abweichungen, AES-256-GCM in Ordnung")

    def test_demo_cookie_wird_durchgereicht(self):
        self.assertEqual(self.js("POST", "/api/demo", {})[0], 200)
        echt = self.js("GET", f"/api/jahr/{pruefdaten.date.today().year}")[1]
        demo = self.js("GET", f"/api/jahr/{pruefdaten.date.today().year}", cookie="ho_demo=1")[1]
        self.assertNotEqual(echt, demo)

    def test_verschluesselte_sicherung_als_datei_und_zurueck(self):
        """Im Browser gibt es keinen Cloud-Ordner: Die Sicherung entsteht im Speicher der App und wird als Datei herausgegeben."""
        self.js("PUT", "/api/tag", {"datum": "2027-02-01", "ho": "8:00", "dst": "", "art": "", "notiz": ""})
        self.assertEqual(self.js("POST", "/api/handysicherung/passwort", {"passwort": "geheim-123456"})[0], 200)
        status, stand = self.js("POST", "/api/handysicherung/jetzt", {})
        self.assertEqual((status, stand["ziel"], len(stand["sicherungen"])), (200, {"eingerichtet": True, "art": "browser", "erreichbar": True}, 1))
        name = stand["sicherungen"][0]["name"]
        status, kopf, datei = web_start.anfrage("GET", "/api/handysicherung/datei/" + name)
        self.assertEqual((status, datei[:8]), (200, b"ZEITSICH"))
        self.assertEqual(dict(kopf)["Content-Disposition"], f'attachment; filename="{name}"')
        self.assertNotIn(b"SQLite format", datei)
        self.js("PUT", "/api/tag", {"datum": "2027-02-01", "ho": "1:00", "dst": "", "art": "", "notiz": ""})
        hoch = {"bestaetigt": True, "daten": base64.b64encode(datei).decode(), "passwort": "geheim-123456"}
        self.assertEqual(self.js("POST", "/api/handysicherung/wiederherstellen", {**hoch, "passwort": "falsch-1234"})[0], 400)
        self.assertEqual(self.js("POST", "/api/handysicherung/wiederherstellen", hoch)[0], 200)
        self.assertEqual(self.js("GET", "/api/monat/2027/2")[1]["tage"][0]["ho"], "08:00")

    def test_sicherungsdatei_nur_mit_namen_aus_der_liste(self):
        for name in ("zeiterfassung-2027-01-01_000000-abcdef.zsich", "..%2Fzeiterfassung.db", "geraet.json"):
            self.assertEqual(web_start.anfrage("GET", "/api/handysicherung/datei/" + name)[0], 404, name)

    def test_sync_im_browser_ueber_dateien(self):
        """Seit 20261116.2300: Die Web-App synchronisiert, indem die Person die verschlüsselten Sync-Dateien selbst austauscht."""
        import base64
        self.assertEqual(self.js("GET", "/api/abgleich")[0], 200)
        self.assertEqual(web_start.anfrage("GET", "/api/abgleich/datei")[0], 404)                       # vor dem ersten Sync gibt es keine Datei
        self.assertEqual(self.js("POST", "/api/handysicherung/passwort", {"passwort": "pruef-passwort-1"})[0], 200)
        self.assertEqual(self.js("PUT", "/api/tag", {"datum": "2027-01-04", "ho": "7:45", "dst": "", "art": "", "notiz": "vom iPhone"})[0], 200)
        status, stand = self.js("POST", "/api/abgleich/jetzt", {})
        self.assertEqual((status, stand["letzter"]["ok"]), (200, True))
        status, kopf, eigene = web_start.anfrage("GET", "/api/abgleich/datei")
        name = dict(kopf)["Content-Disposition"].split('"')[1]
        self.assertEqual((status, eigene[:8]), (200, b"ZEITSICH"))
        self.assertRegex(name, r"^abgleich-[0-9a-f]{16}\.zsich$")
        hoch = {"daten": base64.b64encode(eigene).decode(), "passwort": "pruef-passwort-1"}
        self.assertEqual(self.js("POST", "/api/abgleich/einlesen", {**hoch, "name": name})[0], 400)       # die eigene Datei ist nicht die des anderen Geräts
        for falsch in ("geraet.json", "../abgleich.zsich", "zeiterfassung.db"):
            self.assertEqual(self.js("POST", "/api/abgleich/einlesen", {**hoch, "name": falsch})[0], 400, falsch)
        self.assertEqual(self.js("POST", "/api/abgleich/einlesen", {"name": "abgleich-00000000000000aa.zsich", "daten": base64.b64encode(b"kein Inhalt").decode()})[0], 400)
        # Zweites Gerät: frische App, liest die Datei des ersten ein (Name vom Gerät verändert) und hat danach dessen Tag
        web_start.beenden()
        zweites = tempfile.TemporaryDirectory()
        self.addCleanup(zweites.cleanup)
        web_start.starten(zweites.name)
        self.assertEqual(self.js("POST", "/api/handysicherung/passwort", {"passwort": "anderes-passwort-2"})[0], 200)
        status, stand = self.js("POST", "/api/abgleich/einlesen", {**hoch, "name": name.replace(".zsich", " 2.zsich")})
        self.assertEqual((status, stand["letzter"]["ok"], stand["letzter"]["uebernommen"] > 0), (200, True, True))
        self.assertEqual(self.js("GET", "/api/monat/2027/1")[1]["tage"][3]["ho"], "07:45")

    def test_nachweis_ohne_eigene_datei_oder_ziel(self):
        """22.11.2026 (Codeprüfung c): Noch keine eigene Synchronisierungsdatei oder kein Ziel: sauberer 404 wie bei „Meine Sync-Datei“, kein 500."""
        from unittest import mock
        from daten import sicherung
        self.assertEqual(self.js("POST", "/api/handysicherung/passwort", {"passwort": "pruef-passwort-1"})[0], 200)
        ablage = sicherung.nachweis_ankuendigung(sicherung.geraet_lesen(self.ordner.name))
        self.assertEqual(self.js("POST", "/api/abgleich/nachweis", {"ablage": ablage})[0], 404)
        with mock.patch.object(server.Handler, "_ziel", return_value=None):
            self.assertEqual(self.js("POST", "/api/abgleich/nachweis", {"ablage": ablage})[0], 404)

    def test_nachweis_fuer_die_ablage_des_servers(self):
        """Seit 21.11.2026: Die Web-App vom eigenen Server legt ihre Datei mit Schreib-Nachweis ab. Den rechnet Python; der Schlüssel bleibt in der App."""
        from daten import sicherung
        self.assertEqual(self.js("POST", "/api/handysicherung/passwort", {"passwort": "pruef-passwort-1"})[0], 200)
        self.assertEqual(self.js("POST", "/api/abgleich/jetzt", {})[0], 200)
        _, kopf, eigene = web_start.anfrage("GET", "/api/abgleich/datei")
        name = dict(kopf)["Content-Disposition"].split('"')[1]
        host = tempfile.TemporaryDirectory()                                    # der Server mit eigenem Passwort (eigenes Salz)
        self.addCleanup(host.cleanup)
        sicherung.passwort_setzen(host.name, "pruef-passwort-1")
        g = sicherung.geraet_lesen(host.name)
        ablage = sicherung.nachweis_ankuendigung(g)
        self.assertEqual(self.js("POST", "/api/abgleich/nachweis", {"ablage": ablage}), (200, {"nachweis": ""}))   # Schlüssel des Servers noch unbekannt
        self.assertEqual(self.js("POST", "/api/abgleich/nachweis", {"ablage": {"salz": "zz"}, "passwort": "pruef-passwort-1"}), (200, {"nachweis": ""}))
        vorher = "ab" * 32                                                     # Summe der Datei, die dort schon liegt (aus der Liste der Ablage)
        status, antwort = self.js("POST", "/api/abgleich/nachweis", {"ablage": ablage, "passwort": "pruef-passwort-1", "vorher": vorher})
        erwartet = sicherung.schreib_nachweis(bytes.fromhex(g["schluessel"]), bytes.fromhex(g["salz"]), name, eigene, vorher)
        self.assertEqual((status, antwort), (200, {"nachweis": erwartet}))
        for falsch in ("ab", "zz" * 32, 5, ["x"]):                              # nur leer oder eine Prüfsumme
            self.assertEqual(self.js("POST", "/api/abgleich/nachweis", {"ablage": ablage, "vorher": falsch})[0], 400, falsch)
        self.assertNotIn(g["schluessel"], json.dumps(antwort))

    def test_unverschluesselte_sicherung_und_health(self):
        status, kopf, inhalt = web_start.anfrage("GET", "/api/sicherung")
        self.assertEqual((status, inhalt[:13]), (200, b"SQLite format"))
        self.assertEqual(self.js("GET", "/health")[0], 200)

    def test_steuerzeichen_in_der_anfrage_werden_abgelehnt(self):
        """Pfad, Art und Cookie landen in den Kopfzeilen: Ein Zeilenumbruch darin dürfte keine zweite Kopfzeile oder Anfrage ergeben."""
        for methode, pfad, typ, cookie in (("GET", "/api/version\r\nX: 1", "", ""), ("GET", "/api/version", "a\nb", ""), ("GET", "/api/version", "", "a=1\r\nHost: x"),
                                           ("GET\r\n", "/api/version", "", ""), ("GET", "/api/ver sion", "", ""), ("TRACE", "/api/version", "", "")):
            with self.assertRaises(ValueError, msg=repr((methode, pfad, typ, cookie))):
                web_start.anfrage(methode, pfad, typ, cookie)

    def test_schreiben_braucht_json(self):
        self.assertEqual(web_start.anfrage("PUT", "/api/tag", "text/plain", "", b"{}")[0], 415)

    def test_daten_bleiben_nach_neustart(self):
        self.js("PUT", "/api/tag", {"datum": "2027-03-01", "ho": "6:00", "dst": "", "art": "", "notiz": ""})
        web_start.beenden()
        web_start.starten(self.ordner.name)
        self.assertEqual(self.js("GET", "/api/monat/2027/3")[1]["tage"][0]["ho"], "06:00")


class OhneAnschluss(unittest.TestCase):
    """Prüft, dass server.handler_erstellen die Bearbeitung ohne Anschluss liefert."""
    def test_handler_ohne_dienst(self):
        """server.handler_erstellen liefert die Bearbeitung ohne Port; erstellen() setzt den Dienst darauf (alle anderen Fassungen)."""
        with tempfile.TemporaryDirectory() as ordner:
            handler, db = server.handler_erstellen(ordner)
            self.assertTrue(issubclass(handler, server.Handler))
            self.assertIs(handler.db, db)
            self.assertEqual(handler.daten_ordner, ordner)


class SelbsttestAusEinerQuelle(unittest.TestCase):
    """Der Text des Selbsttests (Rechenwerte, Abweichungen, AES) entsteht nur in pruefdaten.geraet_selbsttest: Web- und Android-Fassung
    rufen ihn nur auf, damit beide Fassungen nie auseinanderlaufen (Bericht code-betrieb Punkt 15)."""

    HUELLEN = (("mobil", "web", "web_start.py"), ("mobil", "android", "app", "src", "main", "python", "handy_start.py"))

    def test_web_start_gibt_den_gemeinsamen_text_weiter(self):
        from unittest import mock
        with mock.patch.object(pruefdaten, "geraet_selbsttest", return_value="gemeinsam"):
            self.assertEqual(web_start.selbsttest(), "gemeinsam")

    def test_keine_huelle_baut_den_text_selbst(self):
        for teile in self.HUELLEN:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", *teile), encoding="utf-8") as f:
                self.assertFalse("Rechenwerte," in f.read(), "/".join(teile))


if __name__ == "__main__":
    unittest.main()
