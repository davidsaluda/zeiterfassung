# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Hinweis bei einer Uhr von einem anderen Gerät (Entscheidung des Entwicklers 16.12.2026): Übernimmt der Sync eine laufende Uhr, die ein anderes
Gerät gestartet hat, meldet er sie (Rückgabe fremde_uhr, gemerkt je Gerät); GET /api/stempel nennt sie mit dem Gerätenamen, solange sie läuft,
die Oberfläche zeigt sie einmal je Uhr-Kennung (Toast, auf Android eine Benachrichtigung). Alle Daten sind erfunden."""
import json
import os
import sys
import tempfile
import threading
import unittest
from datetime import timedelta
from unittest import mock

from daten import konfig, sicherung, stempel, sync
from daten.db import Db
import server
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.speicherziel import TestZiel  # noqa: E402
from tests.testhilfen import json_anfrage  # noqa: E402
from tests.vorlage import SERVER_TAKT  # noqa: E402
from webtext import lesen  # noqa: E402
from test_gegen_einhaendig_debug import node, zeile  # noqa: E402
from test_uebersicht_kacheln import MIT_NODE  # noqa: E402
from test_sync_uhr import ACHT, PASSWORT, ZweiGeraete  # noqa: E402

JAVA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "mobil", "android", "app", "src", "main")


def kennung(db: Db) -> str:
    """Kennung der laufenden Uhr von db aus ihrem Sync-Satz."""
    return stempel.satz_lesen(db.meta_lesen(stempel.UHR_META))[1]


class RueckgabeDesZusammenfuehrens(ZweiGeraete):
    """zusammenfuehren meldet nur eine neu übernommene Uhr eines anderen Geräts (fremde_uhr {kennung, geraet}), sonst None."""

    def test_fremde_uhr_wird_gemeldet(self):
        stempel.start(self.a, "ho", self.um(8, 0))
        self.assertEqual(self.holen(self.b, self.a)["fremde_uhr"], {"kennung": kennung(self.a), "geraet": "a" * 16})

    def test_eigene_uhr_kommt_zurueck_ohne_meldung(self):
        stempel.start(self.a, "ho", self.um(8, 0))
        self.holen(self.b, self.a)
        stempel.beginn_korrigieren(self.b, self.um(8, 10), "07:45")      # B schreibt den Satz, die Uhr bleibt die von A
        self.assertNotIn("fremde_uhr", self.holen(self.a, self.b))

    def test_schon_bekannte_uhr_nicht_noch_einmal(self):
        stempel.start(self.a, "ho", self.um(8, 0))
        self.holen(self.b, self.a)
        stempel.beginn_korrigieren(self.a, self.um(8, 10), "07:45")      # gleiche Kennung: dieselbe Uhr
        self.assertNotIn("fremde_uhr", self.holen(self.b, self.a))

    def test_stopp_ist_keine_uhr(self):
        stempel.start(self.a, "ho", self.um(8, 0))
        self.holen(self.b, self.a)
        stempel.stop(self.a, self.um(12, 0))
        self.assertNotIn("fremde_uhr", self.holen(self.b, self.a))

    def test_ohne_uhr_nichts(self):
        self.assertNotIn("fremde_uhr", self.holen(self.b, self.a))

    def test_getrennt_fremde_gewinnt_gemeldet_eigene_gewinnt_nicht(self):
        stempel.start(self.a, "ho", self.um(8, 0))
        stempel.start(self.b, "dst", self.um(8, 30))
        k = kennung(self.a)
        self.assertNotIn("fremde_uhr", self.holen(self.a, self.b))            # das frühere Kommen von A gilt: auf A keine Meldung
        self.assertEqual(self.holen(self.b, self.a)["fremde_uhr"], {"kennung": k, "geraet": "a" * 16})

    def test_uhr_ohne_kennung_nicht(self):
        """Sätze ohne Kennung (Arbeitsstände vom 16.12.2026): ohne Kennung lässt sich „einmal je Uhr“ nicht halten, also keine Meldung."""
        stempel.start(self.a, "ho", self.um(8, 0))
        with self.a._c() as c:
            self.a._meta_schreiben(c, stempel.UHR_META, stempel.uhr_text(self.a.stempel_lesen()))
        self.assertNotIn("fremde_uhr", self.holen(self.b, self.a))


class UeberDenLauf(unittest.TestCase):
    """synchronisieren meldet die fremde Uhr mit dem Namen aus der Geräteliste, merkt sie je Gerät, und GET /api/stempel nennt sie, solange sie läuft."""

    def setUp(self):
        """A als Datenbank, B als laufender Dienst (Server (Docker)), beide mit demselben Passwort und einem Ziel im Speicher."""
        self.addCleanup(konfig.zuruecksetzen)
        for patch in (mock.patch.dict(os.environ, HO_PLATTFORM="server"), mock.patch.object(sicherung, "RUNDEN", sicherung.RUNDEN_MIN)):
            patch.start()
            self.addCleanup(patch.stop)
        os.environ.pop("HO_SICHERUNG_ZIEL", None)
        t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(t.cleanup)
        self.ziel, self.ordner = TestZiel(), {n: os.path.join(t.name, n) for n in "ab"}
        os.makedirs(self.ordner["a"])
        sicherung.passwort_setzen(self.ordner["a"], PASSWORT)
        self.a = Db(os.path.join(self.ordner["a"], "zeiterfassung.db"), sicherung.geraet_lesen(self.ordner["a"])["geraet"])
        self.httpd, self.b = server.erstellen(self.ordner["b"], 0)
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        sicherung.passwort_setzen(self.ordner["b"], PASSWORT)
        for n in "bab":
            self.lauf(n)

    def lauf(self, n: str) -> dict:
        """Ein Sync von Gerät n über das gemeinsame Ziel."""
        return sync.synchronisieren(self.a if n == "a" else self.b, self.ordner[n], self.ziel, PASSWORT)

    def status_b(self) -> dict:
        """GET /api/stempel am Dienst B."""
        status, antwort = json_anfrage(self.httpd.server_address[1], "GET", "/api/stempel")
        self.assertEqual(status, 200, antwort)
        return antwort

    def test_name_aus_der_geraeteliste_und_einmal_gemerkt(self):
        sicherung.geraet_aendern(self.ordner["a"], geraet_name="Laptop Büro")
        stempel.start(self.a, "ho", stempel.jetzt() - timedelta(minutes=5))
        self.lauf("a")
        erwartet = {"kennung": kennung(self.a), "name": "Laptop Büro"}
        self.assertEqual(self.lauf("b")["fremde_uhr"], erwartet)
        self.assertEqual(self.status_b()["fremd"], erwartet)
        self.assertNotIn("fremde_uhr", self.lauf("b"))                     # nichts Neues: keine zweite Meldung im Ergebnis
        self.assertEqual(self.status_b()["fremd"], erwartet)              # gemerkt bleibt sie, solange die Uhr läuft

    def test_ohne_namen_leer_und_nach_gehen_weg(self):
        stempel.start(self.a, "dst", stempel.jetzt() - timedelta(minutes=5))
        self.lauf("a")
        self.assertEqual(self.lauf("b")["fremde_uhr"]["name"], "")
        stempel.stop(self.b, stempel.jetzt())
        self.assertNotIn("fremd", self.status_b())

    def test_eigene_uhr_nie_fremd(self):
        stempel.start(self.b, "ho", stempel.jetzt() - timedelta(minutes=5))
        self.lauf("b"), self.lauf("a")
        self.assertNotIn("fremde_uhr", self.lauf("b"))
        self.assertNotIn("fremd", self.status_b())

    def test_gesperrte_geraetedatei_haelt_die_uhr_nicht_an(self):
        stempel.start(self.b, "ho", stempel.jetzt() - timedelta(minutes=5))
        with mock.patch.object(sicherung, "geraet_lesen", side_effect=PermissionError("gesperrt")):
            antwort = self.status_b()
        self.assertTrue(antwort["laeuft"])
        self.assertNotIn("fremd", antwort)

    def test_beschaedigter_merker_gilt_wie_keiner(self):
        stempel.start(self.b, "ho", stempel.jetzt() - timedelta(minutes=5))
        for kaputt in ("x", {"kennung": 5}, {"kennung": kennung(self.b), "name": ["x"]}):
            with self.subTest(kaputt=kaputt):
                sicherung.geraet_aendern(self.ordner["b"], sync_fremde_uhr=kaputt)
                self.assertNotIn("fremd", self.status_b())


@MIT_NODE
class OberflaecheMeldetEinmal(unittest.TestCase):
    """stempeluhr.js: fremdeUhrMelden zeigt den Toast und ruft die Hülle einmal je Uhr-Kennung, nie für die eigene Uhr."""

    def lauf(self, daten: list) -> dict:
        """Ruft fremdeUhrMelden nacheinander mit den Antworten daten auf; -> {toasts, huelle}."""
        js = lesen("stempeluhr.js")
        return node("\n".join([
            "const toasts = [], huelle = []; const ablage = {};",
            "const speicher = {l: (k, v) => ablage[k] ?? v, s: (k, v) => { ablage[k] = v; }};",
            "const toast = t => toasts.push(t);",
            "globalThis.window = {ZeiterfassungHuelle: {uhrFremdMelden: (s, n) => huelle.push([s, n])}};",
            zeile(js, "const FREMDE_UHR_MERKER"), zeile(js, "const fremdeUhrText"), zeile(js, "function fremdeUhrMelden"),
            *[f"fremdeUhrMelden({json.dumps(d)});" for d in daten],
            "console.log(JSON.stringify({toasts, huelle}));"]))

    def test_einmal_je_kennung_mit_name_und_ersatz(self):
        fremd = {"laeuft": True, "start_text": "07:45", "fremd": {"kennung": "1" * 16, "name": "Laptop $& Büro"}}
        zweite = {"laeuft": True, "start_text": "13:00", "fremd": {"kennung": "2" * 16, "name": ""}}
        r = self.lauf([fremd, fremd, zweite, {"laeuft": True, "start_text": "13:00"}, {"laeuft": False}])
        self.assertEqual(r["toasts"], ["Uhr läuft seit 07:45 (von Laptop $& Büro)", "Uhr läuft seit 13:00 (von einem anderen Gerät)"])
        self.assertEqual(r["huelle"], [["07:45", "Laptop $& Büro"], ["13:00", ""]])

    def test_anzeige_ruft_den_helfer(self):
        self.assertIn("fremdeUhrMelden(stempelDaten)", lesen("stempeluhr.js"))


class HuelleZeigtNurAn(unittest.TestCase):
    """Android: Die Brücke uhrFremdMelden prüft die eigene Seite und reicht Uhrzeit und Namen nur geprüft an Uhrmeldung.fremd weiter."""

    def test_bruecke_und_meldung(self):
        with open(os.path.join(JAVA, "java", "de", "zeiterfassung", "app", "MainActivity.java"), encoding="utf-8") as f:
            haupt = f.read()
        with open(os.path.join(JAVA, "java", "de", "zeiterfassung", "app", "Uhrmeldung.java"), encoding="utf-8") as f:
            meldung = f.read()
        with open(os.path.join(JAVA, "res", "values", "strings.xml"), encoding="utf-8") as f:
            texte = f.read()
        self.assertIn("public void uhrFremdMelden(String seit, String name)", haupt)
        self.assertIn("static void fremd(Context c, String seit, String name)", meldung)
        self.assertIn("Widget.meldungAn(c)", meldung.split("static void fremd(")[1])
        self.assertIn("areNotificationsEnabled()", meldung.split("static void fremd(")[1])
        rumpf = meldung.split("static void fremd(")[1].split("\n    }\n")[0]
        self.assertIn("UHRZEIT.matcher(seit).matches()", rumpf)                      # nur hh:mm aus der Seite
        self.assertIn("name.length() <= NAME_MAX", rumpf)
        self.assertIn("\\\\p{Cntrl}", rumpf)                                        # Steuerzeichen: Ersatztext statt Name
        self.assertIn("m.cancel(FREMD_ID)", meldung.split("static void zeichnen(")[1].split("\n    }\n")[0])   # nach Gehen verschwindet der Hinweis
        self.assertIn('<string name="uhrmeldung_fremd">Kommen um %1$s auf %2$s – die Uhr läuft auch hier</string>', texte)
        self.assertIn('<string name="uhrmeldung_fremd_geraet">einem anderen Gerät</string>', texte)


if __name__ == "__main__":
    unittest.main()
