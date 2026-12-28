# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Zeitzone auf Reisen, Seite und Android-Hülle (Entscheidung des Entwicklers 27.12.2026): Die Seite zeigt die Wanduhr des Rechenkerns (Versatz aus den Antworten der
Stempeluhr), meldet sie der Hülle, und Widget, Meldung und Erinnerung formatieren in derselben Zone. Node mit fester Zone des Browsers, alle Zeiten erfunden."""
import json
import os
import shutil
import subprocess
import sys
import unittest
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from webtext import block, lesen  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
JAVA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "mobil", "android", "app", "src", "main", "java", "de", "zeiterfassung", "app")
NEUNZEHN_UHR_EINS_WELTZEIT = int(datetime(2026, 12, 7, 19, 1, tzinfo=timezone.utc).timestamp() * 1000)    # 20:01 Berlin im Winter
BROWSER_ZONE = "America/New_York"                              # der Browser steht in New York (Winter: -300), der Dienst in Berlin (+60)


def java(name: str) -> str:
    """Quelltext einer Java-Datei der Hülle."""
    with open(os.path.join(JAVA, name), encoding="utf-8") as f:
        return f.read()


def node(programm: str, zone: str = BROWSER_ZONE):
    """Führt programm in Node mit der Zone des Browsers aus und liefert die letzte Ausgabe als JSON."""
    lauf = subprocess.run(["node"], input=programm, capture_output=True, text=True, check=True, encoding="utf-8", env={**os.environ, "TZ": zone})
    return json.loads(lauf.stdout)


def vorspann() -> str:
    """Die Zeit-Funktionen der Seite (grundlage.js, darstellung.js: pad) für Node."""
    teile = [lesen("darstellung.js").split("const pad = ")[1].split("\n")[0], block(lesen("grundlage.js"), "let ZEIT_VERSATZ"), block(lesen("grundlage.js"), "function versatzMerken("),
             block(lesen("grundlage.js"), "function wanduhrVersatz("), block(lesen("grundlage.js"), "function wanduhr("), block(lesen("grundlage.js"), "function wanduhrAbweichung("),
             block(lesen("grundlage.js"), "function wandZeitpunkt(")]
    return "const MINUTEN_JE_STUNDE = 60;\nconst pad = " + teile[0] + "\n" + "\n".join(teile[1:])


@MIT_NODE
class WanduhrDerSeite(unittest.TestCase):
    """wanduhr, wanduhrAbweichung und wandZeitpunkt: die Wanduhr des Dienstes statt der des Browsers."""

    def ausfuehren(self, rumpf: str, zone: str = BROWSER_ZONE):
        """Führt rumpf mit den Zeit-Funktionen der Seite in Node aus (Browser in zone) und liefert die JSON-Ausgabe."""
        return node(f"{vorspann()}\n{rumpf}", zone)

    def test_wanduhr_zeigt_die_zeit_des_dienstes(self):
        """Browser in New York, Dienst in Berlin: um 15:00 Weltzeit zeigt die Wanduhr 16:00 Berlin."""
        r = self.ausfuehren("versatzMerken({versatz_min: 60}); const d = wanduhr(new Date('2026-12-07T15:00:00Z')); console.log(JSON.stringify([d.getHours(), d.getDate()]));")
        self.assertEqual(r, [16, 7])

    def test_ohne_angabe_und_bei_gleichem_versatz_aendert_sich_nichts(self):
        """Ohne Versatz und mit dem Versatz des Browsers (-300) bleibt es dasselbe Date."""
        r = self.ausfuehren("const t = new Date('2026-12-07T15:00:00Z'); const a = wanduhr(t) === t; versatzMerken({versatz_min: -300}); console.log(JSON.stringify([a, wanduhr(t) === t, wanduhrAbweichung()]));")
        self.assertEqual(r, [True, True, None])

    def test_zeitumstellung_zwischen_zwei_antworten(self):
        """versatz_wechsel [Zeitpunkt, neuer Versatz]: ab dem Zeitpunkt gilt der neue Versatz, davor der alte."""
        r = self.ausfuehren("""const w = Date.parse('2026-10-25T01:00:00Z'); versatzMerken({versatz_min: 120, versatz_wechsel: [w, 60]});
          console.log(JSON.stringify([wanduhr(new Date(w - 60000)).getHours(), wanduhr(new Date(w)).getHours()]));""", "UTC")
        self.assertEqual(r, [2, 2])                            # 00:59 Weltzeit = 02:59 (Sommerzeit), 01:00 Weltzeit = 02:00 (Winterzeit)

    def test_mitternacht_ueber_den_tag(self):
        """Browser New York 20:00 am 07.12., Dienst Tokio (+540): dort schon 10:00 am 08.12."""
        r = self.ausfuehren("versatzMerken({versatz_min: 540}); const d = wanduhr(new Date('2026-12-08T01:00:00Z')); console.log(JSON.stringify([d.getHours(), d.getDate()]));")
        self.assertEqual(r, [10, 8])

    def test_wandzeitpunkt_liest_in_der_zone_des_dienstes(self):
        """„Soll um“ 17:30 Wanduhr Berlin ist 16:30 Weltzeit, auch wenn der Browser in New York steht; ohne Abweichung wie Date.parse."""
        r = self.ausfuehren("""const a = Date.parse('2026-12-07T17:30:00'); versatzMerken({versatz_min: 60});
          console.log(JSON.stringify([wandZeitpunkt('2026-12-07T17:30:00') === Date.parse('2026-12-07T16:30:00Z'), wandZeitpunkt('x'), (versatzMerken({versatz_min: -300}), wandZeitpunkt('2026-12-07T17:30:00') === a)]));""")
        self.assertEqual(r, [True, None, True])                # NaN wird in JSON zu null

    def test_unlesbare_angaben_werden_ignoriert(self):
        """Eine Antwort ohne Zahl (leer, Text, null) ändert die Wanduhr nicht."""
        r = self.ausfuehren("versatzMerken({versatz_min: 'x'}); versatzMerken({}); versatzMerken(null); console.log(JSON.stringify(wanduhrVersatz()));")
        self.assertIsNone(r)


@MIT_NODE
class ErinnerungAnDieHuelle(unittest.TestCase):
    """erinnerungMelden nennt der Hülle die erste Minute nach der Regelarbeitszeit als Zeitpunkt in der Zone des Rechenkerns."""

    def zeitpunkt(self, versatz, zone):
        """Der gemeldete Zeitpunkt (ms) für eine Uhr vom 07.12.2026, Regelzeit bis 20:00 (1200 Minuten), Browser in zone, Rechenkern mit versatz (Minuten)."""
        rumpf = block(lesen("stempeluhr.js"), "function erinnerungMelden(")
        return node(f"""{vorspann()}
          const KONFIG = {{gehen_hinweis_regelzeit: true}}, DEMO = {{aktiv: false}}, MODUL_GEHEN = 'g'; const modulAn = () => true, regelzeitEnde = () => 1200;
          const stempelDaten = {{start_datum: '2026-12-07'}}; let gemeldet = null;
          globalThis.window = {{ZeiterfassungHuelle: {{erinnerungMelden: ms => {{ gemeldet = ms; }}}}}};
          versatzMerken({json.dumps({"versatz_min": versatz})});
          {rumpf}
          erinnerungMelden(); console.log(JSON.stringify(gemeldet));""", zone)

    def test_berlin_in_new_york(self):
        """20:01 Berlin (Winter) ist 19:01 Weltzeit, auch wenn der Browser in New York steht."""
        self.assertEqual(self.zeitpunkt(60, BROWSER_ZONE), NEUNZEHN_UHR_EINS_WELTZEIT)

    def test_gleiche_zone_wie_vorher(self):
        """Browser und Rechenkern in Berlin: 20:01 Ortszeit wie bisher mit new Date(j, m, t, 0, ende + 1)."""
        self.assertEqual(self.zeitpunkt(60, "Europe/Berlin"), NEUNZEHN_UHR_EINS_WELTZEIT)


@MIT_NODE
class MeldungAnDieHuelle(unittest.TestCase):
    """widgetMelden nennt der Hülle die Zone der Anzeige vor dem Stand der Uhr."""

    def melden(self, versatz):
        """Aufrufe der Hülle (Name, Argumente), wenn die Uhr mit Versatz des Dienstes läuft; Browser in New York."""
        rumpf = block(lesen("stempeluhr.js"), "function widgetMelden(")
        return node(f"""{vorspann()}
          const aufrufe = []; globalThis.window = {{ZeiterfassungHuelle: {{uhrZone: (...a) => aufrufe.push(['uhrZone', ...a]), uhrMelden: (...a) => aufrufe.push(['uhrMelden', a[1]])}}}};
          const stempelDaten = {{laeuft: true, art: 'ho', soll_erreicht_um: '2026-12-07T17:30:00'}}; const pauseHeute = () => false, pauseGemerkt = () => null, stempelSekunden = () => 3600, uhrMeldungAn = () => true;
          versatzMerken({json.dumps({"versatz_min": versatz})});
          {rumpf}
          widgetMelden(true); console.log(JSON.stringify(aufrufe));""")

    def test_abweichung_geht_vor_dem_stand_an_die_huelle(self):
        """Rechenkern in Berlin (+60), Browser in New York: uhrZone(true, 60) kommt vor uhrMelden."""
        self.assertEqual(self.melden(60), [["uhrZone", True, 60], ["uhrMelden", "ho"]])

    def test_ohne_abweichung_gilt_die_zone_des_geraets(self):
        """Rechenkern und Browser gleich (-300): uhrZone(false, 0), die Hülle nimmt die Zone des Geräts."""
        self.assertEqual(self.melden(-300), [["uhrZone", False, 0], ["uhrMelden", "ho"]])


class HuelleFormatiertInDerZoneDerSeite(unittest.TestCase):
    """Widget, Meldung und Erinnerung nehmen Widget.seit(c, …) und Widget.format(c, …) statt der Zone des Geräts; MainActivity reicht die Zone der Seite durch."""

    def test_keine_uhrzeit_in_der_zone_des_geraets(self):
        """Kein Aufruf von Widget.seit ohne Context und kein HH:mm-Formatierer mit der Zone des Geräts in Widget, Meldung und Erinnerung."""
        for datei in ("Widget.java", "Uhrmeldung.java", "Erinnerung.java"):
            quelltext = java(datei)
            with self.subTest(datei=datei):
                self.assertNotIn("Widget.seit(Widget.beginn", quelltext)
                self.assertNotRegex(quelltext, r"Widget\.seit\((?!c, )")
                self.assertNotIn('new SimpleDateFormat("HH:mm"', quelltext)

    def test_bruecke_und_zone(self):
        """MainActivity hat die Brücke uhrZone; Widget bildet die feste Zone „GMT±hh:mm“ aus dem Versatz."""
        self.assertIn("public void uhrZone(boolean fest, int minuten)", java("MainActivity.java"))
        widget = java("Widget.java")
        self.assertIn("static TimeZone zone(Context c)", widget)
        self.assertIn('"GMT%s%02d:%02d"', widget)
        self.assertIn("static String seit(Context c, long zeitpunkt)", widget)


if __name__ == "__main__":
    unittest.main()
