# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Befunde aus dem vollen Design-Lauf 1 (Debugging 29.11.2026, designfix): Texte, Druck-Überschrift, Wiki-Ausschnitt, Zustände."""
import json
import os
import re
import subprocess
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import lesen  # noqa: E402
from tests import test_gegen_designfix_debug as gegen  # noqa: E402  (Wegwerf-Dienst wie dort, Tests dort laufen nicht doppelt)
from datetime import date  # noqa: E402

PRUEFEN = os.path.join(HIER, "..", "werkzeuge", "pruefen", "zustaende")
ZU_BREIT = ("Altersteilzeit (Freistellung, 0 Std.)", "Sonderurlaub o. Bezüge (0 Std.)")   # abgeschnitten bei 375 px und Schrift 130 % (Design-Läufe 29.11.)


def zustaende(datei: str) -> str:
    """Text einer Zustands-Datei der Design-Prüfung."""
    with open(os.path.join(PRUEFEN, datei), encoding="utf-8") as f:
        return f.read()


class AbschnittArtPasst(unittest.TestCase):
    """select#a-art: jede Art passt in das Feld (375 px, Schrift 130 %), ohne die Angabe „0 Std.“ zu verlieren."""

    def arten(self) -> dict:
        """Liefert die Arten der Abschnitte (ABSCHNITT_ART) als Wörterbuch."""
        zeile = re.search(r"const ABSCHNITT_ART = (\{.*?\});", lesen("seiten/einstellungen_arbeitszeit.js")).group(1)
        return json.loads(re.sub(r"(\w+):", r'"\1":', zeile))

    def test_keine_zu_breite_art(self):
        for v in ZU_BREIT:
            self.assertNotIn(v, self.arten().values())

    def test_arten_ohne_stunden_nennen_null_stunden(self):
        for k in ("elternzeit", "altersteilzeit_frei", "sonderurlaub", "mutterschutz"):
            self.assertIn("0 Std.", self.arten()[k], k)
        self.assertIn(self.arten()["altersteilzeit_frei"], zustaende("einstellungen.mjs"))


class ZahlUndStundenZusammen(unittest.TestCase):
    """„40 h“ (Hilfe, Vorlagen) bricht nicht um: festText setzt ein geschütztes Leerzeichen auch vor „h“."""

    def fest(self, text: str) -> str:
        """Wendet die Regel ZAHL_VOR_EINHEIT aus darstellung.js in Node auf den Text an und liefert ihn mit geschützten Leerzeichen."""
        quelle = lesen("darstellung.js")
        regel = re.search(r"const ZAHL_VOR_EINHEIT = (/.*/gu);", quelle).group(1)
        r = subprocess.run(["node", "-e", f"process.stdout.write({json.dumps(text)}.replace({regel}, '\\u00a0'))"], capture_output=True, text=True, encoding="utf-8", check=True)
        return r.stdout

    def test_stunden_als_h(self):
        self.assertEqual(self.fest("Vollzeit 40 h oder Teilzeit 20 h, sie"), "Vollzeit 40 h oder Teilzeit 20 h, sie")

    def test_wort_mit_h_bleibt(self):
        self.assertEqual(self.fest("3 hoch"), "3 hoch")


class DruckZeigtTitel(unittest.TestCase):
    """Druckansicht: der Seitentitel (einziges h1) bleibt sichtbar, der übrige Kopf nicht."""

    def druck(self) -> str:
        """Liefert den Druck-Teil aus grundlage.css."""
        css = lesen("grundlage.css")
        return css[css.index("@media print{"):]

    def test_kopf_nicht_ganz_ausgeblendet(self):
        liste = re.search(r"\n\s*(header[^{]*)\{display:none!important\}", self.druck()).group(1)
        self.assertNotIn("header,", liste)
        self.assertIn("header>:not(.kopfleiste),.kopfleiste>:not(.titel-allein)", liste)   # seit D12 steht der Titel in der Kopfleiste


@unittest.skipUnless(os.path.isfile(os.path.join(HIER, "..", "werkzeuge", "bauen", "wiki_bilder.py")), "nur im Quellprojekt")
class WikiAusschnittArbeitszeit(unittest.TestCase):
    """Wiki-Bild „einstellungen-arbeitszeit“ (Handy) war 931 px hoch: Bereich ohne Kartenüberschrift. Seit U7 stehen Bundesland
    und Homeoffice in eingeklappten Gruppen; das Bild zeigt deren Kopfzeilen mit Kurzwerten."""

    def test_bereich_ohne_ueberschrift(self):
        """Der Bereich nimmt die Gruppen der Karte „Regeln“, nicht deren Überschrift."""
        with open(os.path.join(HIER, "..", "werkzeuge", "bauen", "wiki_bilder.py"), encoding="utf-8") as f:
            zeile = next(z for z in f if '"einstellungen-arbeitszeit"' in z)
        self.assertNotIn("> h2", zeile)
        self.assertIn("#regeln-karte > details.einst-gruppe", zeile)


class PauseStempelTaste(unittest.TestCase):
    """Zustand start/pause-stempeltaste erwartet den heutigen Namen der Taste (Begriffe-Entscheidung „Weiter (Kommen buchen)“)."""

    def test_erwarteter_name(self):
        name = re.search(r'const STEMPEL_WEITER_NAME = "([^"]+)"', lesen("stempeluhr.js")).group(1)
        zeile = next(z for z in zustaende("start.mjs").splitlines() if "Stempel-Taste heißt in der Pause" in z)
        self.assertIn(f'!== "{name}"', zeile)


class ZustaendeMitEchtenDaten(unittest.TestCase):
    """Entscheidung des Entwicklers: Zustände mit Fachlogik legen echte Daten im Wegwerf-Dienst an (Schalter vorher), statt API-Antworten vorzutäuschen."""

    def test_aufteilung_mit_echten_konten(self):
        z = zustaende("urlaub.mjs")[zustaende("urlaub.mjs").index('["urlaub/planen-aufteilung"'):]
        z = z[:z.index("}],") + 1]
        self.assertIn("{vorher: ANGESPART_KONTEN}", z)
        self.assertNotIn("api = async", z)
        self.assertIn('__api("PUT", "/urlaub"', zustaende("urlaub.mjs"))

    def test_elternzeit_in_der_leer_phase_mit_echter_regel(self):
        z = zustaende("urlaub.mjs")[zustaende("urlaub.mjs").index('["urlaub/elternzeit-gekuerzt"'):]
        z = z[:z.index("}],") + 1]
        self.assertIn("{vorher: ELTERNZEIT_KUERZEN}", z)
        self.assertNotIn("api = async", z)
        self.assertIn("export const LEER_ELTERNZEIT", zustaende("urlaub.mjs"))

    def test_alte_tage_ohne_vorgetaeuschte_antwort(self):
        for datei, name in (("tag.mjs", "tag/alter-tag-kein-werktag"), ("woche.mjs", "woche/alter-tag-kein-werktag"), ("tag.mjs", "tag/elternzeit-urlaub")):
            z = zustaende(datei)[zustaende(datei).index(f'["{name}"'):]
            z = z[:z.index("]],") if "]]," in z[:z.index("}],") + 3] else z.index("}],") + 1]
            self.assertIn("{vorher:", z, name)
        self.assertNotIn("api = async", zustaende("tag.mjs")[zustaende("tag.mjs").index("export const ALTER_TAG"):])


class AlteTageEchtImWegwerfDienst(unittest.TestCase):
    """Punkt 6c (Entscheidung des Entwicklers): alte Tage, die so nicht mehr gespeichert werden können, entstehen echt über die Routen:
    erst ein Urlaubstag an einem Werktag, danach wird der Tag frei (eigener freier Tag) oder liegt in einer Elternzeit."""

    setUp = gegen.EchteWegwerfDatenUeberDieRouten.setUp
    anfrage = gegen.EchteWegwerfDatenUeberDieRouten.anfrage

    def zeile(self, d: date) -> dict:
        """Tageszeile von GET /api/woche/<J>/<KW> für d."""
        j, kw, _ = d.isocalendar()
        s, roh = self.anfrage("GET", f"/api/woche/{j}/{kw}")
        self.assertEqual(s, 200, roh)
        return next(z for z in json.loads(roh)["tage"] if z["datum"] == d.isoformat())

    def urlaub_am(self, d: date) -> int:
        """Speichert Urlaub am Tag über PUT /api/tag und liefert den Status."""
        return self.anfrage("PUT", "/api/tag", {"datum": d.isoformat(), "ho": "", "dst": "", "art": "urlaub", "notiz": ""})[0]

    def test_urlaub_dann_eigener_freier_tag_gibt_kein_werktag(self):
        d = date(2026, 11, 20)                                        # Freitag der Woche von FEST
        self.assertEqual(self.urlaub_am(d), 200)
        self.assertFalse(self.zeile(d)["kein_werktag"])
        self.assertEqual(self.anfrage("PUT", "/api/urlaub", {"jahr": d.year, "eigene_frei": [{"datum": d.isoformat(), "name": "Prüfung"}]})[0], 200)
        z = self.zeile(d)
        self.assertEqual((z["art"], z["kein_werktag"], z["ohne_stunden_urlaub"]), ("urlaub", True, ""))

    def test_urlaub_dann_elternzeit_gibt_ohne_stunden_urlaub(self):
        d = date(2026, 11, 20)
        self.assertEqual(self.urlaub_am(d), 200)
        self.assertEqual(self.anfrage("POST", "/api/abschnitt", {"von": "2026-11-16", "bis": "2026-11-22", "art": "elternzeit", "wochenstunden": 0, "arbeitstage": ""})[0], 200)
        z = self.zeile(d)
        self.assertEqual((z["art"], z["kein_werktag"], z["ohne_stunden_urlaub"]), ("urlaub", False, "Elternzeit (0 Std.)"))


def plan_zeitraum(heute: tuple, frei=(), belegt=()) -> dict:
    """Führt PLAN_ZEITRAUM (gemeinsam.mjs) in Node aus: Uhr fest auf „heute“, POST /planung/vorschau vorgetäuscht (neu = Mo–Fr, nicht frei, nicht belegt)."""
    url = "file:///" + os.path.abspath(os.path.join(PRUEFEN, "gemeinsam.mjs")).replace(os.sep, "/")
    j, m, t = heute
    code = f"""import {{PLAN_ZEITRAUM}} from {json.dumps(url)};
const D = Date, fest = new D({j}, {m - 1}, {t}, 10, 30).getTime(), frei = {json.dumps(list(frei))}, belegt = {json.dumps(list(belegt))};
globalThis.Date = class extends D {{ constructor(...a) {{ a.length ? super(...a) : super(fest); }} static now() {{ return fest; }} }};
const pad = n => String(n).padStart(2, "0"); globalThis.iso = (j, m, t) => `${{j}}-${{pad(m)}}-${{pad(t)}}`;
globalThis.api = async (me, p, b) => {{ const neu = [], schon = [];
  for (let d = new D(b.von + "T12:00"); d <= new D(b.bis + "T12:00"); d.setDate(d.getDate() + 1)) {{
    const s = iso(d.getFullYear(), d.getMonth() + 1, d.getDate()); if (d.getDay() % 6 && !frei.includes(s)) (belegt.includes(s) ? schon : neu).push(s); }}
  return {{neu, uebersprungen: schon.map(datum => ({{datum, grund: "schon eingetragen"}})), schon: 0, jahre: []}}; }};
const f = new (Object.getPrototypeOf(async function () {{}}).constructor)(PLAN_ZEITRAUM + " return __plan;");
process.stdout.write(JSON.stringify(await f()));"""
    r = subprocess.run(["node", "--input-type=module", "-e", code], capture_output=True, text=True, encoding="utf-8", check=True)
    return json.loads(r.stdout)


class PlanZeitraumRelativZuHeute(unittest.TestCase):
    """Zeitraum der Planung: drei freie Werktage am Stück, frühestens 14 Tage nach heute der Prüf-Uhr (FEST), ohne Feiertag und ohne Eintrag."""

    def test_heute_der_pruef_uhr(self):
        self.assertEqual(plan_zeitraum((2026, 11, 18)), {"von": "2026-12-02", "bis": "2026-12-04"})

    def test_eintrag_im_zeitraum_wird_uebersprungen(self):
        self.assertEqual(plan_zeitraum((2026, 11, 18), belegt=["2026-12-03"]), {"von": "2026-12-07", "bis": "2026-12-09"})

    def test_ueber_das_monatsende(self):
        self.assertEqual(plan_zeitraum((2026, 11, 16)), {"von": "2026-11-30", "bis": "2026-12-02"})

    def test_feiertage_und_jahreswechsel(self):
        frei = ["2026-12-24", "2026-12-25", "2026-12-31", "2027-01-01", "2027-01-06"]
        self.assertEqual(plan_zeitraum((2026, 12, 16), frei=frei), {"von": "2027-01-11", "bis": "2027-01-13"})

    def test_schaltjahr(self):
        self.assertEqual(plan_zeitraum((2028, 2, 13)), {"von": "2028-02-28", "bis": "2028-03-01"})

    def test_kein_fester_tag_mehr(self):
        self.assertNotRegex(zustaende("gemeinsam.mjs"), r'PLAN_TAG = "\d{4}-')
        self.assertNotIn("PLAN_TAG", zustaende("urlaub.mjs"))


class AufteilungPrueftDieWerte(unittest.TestCase):
    """urlaub/planen-aufteilung prüft die Vorschau: beide Konten sinken genau um ihre gebuchten Tage, nichts übersprungen."""

    def test_zustand_rechnet_nach(self):
        z = zustaende("urlaub.mjs")[zustaende("urlaub.mjs").index('["urlaub/planen-aufteilung"'):]
        z = z[:z.index("}],") + 1]
        for teil in ("Übersprungen", "schon so eingetragen", "vor - nach"):
            self.assertIn(teil, z)


if __name__ == "__main__":
    unittest.main()
