# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging 29.11.2026, Team Einrichtung: erster Start ohne Sackgasse, Arbeitszeit-Vorlagen (Vollzeit 40 Std. und 40,5 h, Teilzeit 30 Std. und 20 h)
beim ersten Start und unter Einstellungen, geführter Umzug auf ein anderes Gerät (Wegweiser zu Synchronisieren und Sicherung).

Die HTML-Bauer laufen in Node mit erfundenen Antworten; Regeln und Demo rechnen in Wegwerf-Datenbanken."""
import json
import os
import shutil
import sys
import unittest
from datetime import date

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import block, lesen  # noqa: E402
from test_ui_abwesenheit import node  # noqa: E402
from test_ui_daten_start import PROFILE, VORHER_EINRICHTUNG, zustaende  # noqa: E402
from daten import konfig  # noqa: E402
from tests.vorlage import frisch  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
VORLAGEN_NAMEN = ["Vollzeit 40 Std.", "Vollzeit 40,5 Std.", "Teilzeit 30 Std.", "Teilzeit 20 Std."]
GEWAEHLT = {**PROFILE, "gewaehlt": "Mit Homeoffice-Grenze"}


def js_konstante(name: str) -> object:
    """Wert der Konstante name aus grundlage.js (JSON-Literal bis zum Semikolon)."""
    return json.loads(lesen("grundlage.js").split(f"const {name} = ")[1].split(";")[0])


class Vorlagen(unittest.TestCase):
    """Die Vorlagen setzen nur Werte der Regeln; alles bleibt danach änderbar."""

    def tearDown(self):
        """Setzt die Voreinstellungen zurück."""
        konfig.zuruecksetzen()

    def test_genau_die_vier_vorlagen(self):
        self.assertEqual(list(konfig.VORLAGEN), VORLAGEN_NAMEN)

    def test_stunden_und_tage(self):
        stunden = {n: v["wochenstunden"] for n, v in konfig.VORLAGEN.items()}
        self.assertEqual(stunden, {"Vollzeit 40 Std.": 40.0, "Vollzeit 40,5 Std.": 40.5, "Teilzeit 30 Std.": 30.0, "Teilzeit 20 Std.": 20.0})
        self.assertTrue(all(v["arbeitstage"] == "Mo,Di,Mi,Do,Fr" for v in konfig.VORLAGEN.values()))

    def test_nur_regeln_und_gueltig(self):
        """Jede Vorlage besteht die Prüfung der Regeln und kennt nur Schlüssel der Regeln (kein Homeoffice-Modus, keine Module)."""
        for name, werte in konfig.VORLAGEN.items():
            self.assertLessEqual(set(werte), set(konfig.STANDARD), name)
            self.assertNotIn("ho_modus", werte)
            self.assertNotIn("module_aus", werte)
            konfig.pruefen({**konfig.STANDARD, **werte})

    def test_kein_dienst_und_kein_kind_krank(self):
        """Debugging 29.11.2026, vorlagen: Eine Vorlage stellt nie Dienstverhältnis oder Kind krank um (die wählt die Person selbst)."""
        for name, werte in konfig.VORLAGEN.items():
            for k in ("dienstverhaeltnis", "kind_krank_dienst", "kind_krank_max", "resturlaub_frist", "resturlaub_ansparen"):
                self.assertNotIn(k, werte, name)

    def test_oberflaeche_spiegelt_den_dienst(self):
        self.assertEqual(js_konstante("VORLAGEN"), konfig.VORLAGEN)


class DemoMitVorlagen(unittest.TestCase):
    """Dauerregel Demo: Sie folgt dem Profil, also auch den Werten einer Vorlage (Arbeitstage und Wochenstunden)."""

    def tearDown(self):
        """Setzt die Voreinstellungen zurück."""
        konfig.zuruecksetzen()

    def test_demo_folgt_jeder_vorlage(self):
        from daten import demo
        for name, werte in konfig.VORLAGEN.items():
            konfig.aendern(werte, "rueckwirkend")
            soll = round(werte["wochenstunden"] * 60 / 5)
            for samen in range(3):
                db = frisch()
                demo.befuellen(db, date(2031, 6, 18), samen)
                gearbeitet = [t for t in db.tage_alle() if (t.ho or t.dst) and t.datum.weekday() < 5 and not t.art]
                self.assertTrue(gearbeitet, name)
                mittel = sum(t.ho + t.dst for t in gearbeitet) / len(gearbeitet)
                self.assertLessEqual(abs(mittel - soll), 30, (name, samen, mittel))
                self.assertTrue(demo.passt(db), name)
            konfig.zuruecksetzen()


@MIT_NODE
class ErsterStartOhneSackgasse(unittest.TestCase):
    """Fund 29.11.2026: Nach der Wahl einer Vorlage und „Zurück“ (oder nach Neuladen) stand Schritt 1 ohne „Weiter“ da, jeder Klick meldete
    „Das Profil ist schon gewählt“. Jetzt: „Weiter“ ist da, das gewählte Profil führt ohne neue Anfrage weiter, die anderen sind gesperrt."""

    def karte(self, schritt, profile):
        """Rendert die Karte „Erster Start“ für den Schritt mit den gegebenen Profilen und liefert das HTML."""
        return node("seiten/start.js", f"(EINRICHTUNG = {{schritt: {schritt}, pr: {json.dumps(profile)}, werte: {{}}}}, einrichtungKarte())",
                    vorher=VORHER_EINRICHTUNG)

    def test_ohne_wahl_kein_weiter(self):
        self.assertNotIn('data-klick="einrichtungWeiter"', self.karte(1, PROFILE))

    def test_nach_wahl_weiter_und_andere_gesperrt(self):
        html = self.karte(1, GEWAEHLT)
        self.assertIn('data-klick="einrichtungWeiter"', html)
        self.assertEqual(html.count(" disabled"), 1)                                 # „Nur Zeiterfassung“ gesperrt, das gewählte nicht
        self.assertIn('aria-pressed="true"', html)

    def test_gewaehltes_profil_geht_ohne_anfrage_weiter(self):
        vorher = VORHER_EINRICHTUNG + "einrichtungZeigen = s => { EINRICHTUNG.schritt = s; };"
        r = node("seiten/start.js", f"(EINRICHTUNG = {{schritt: 1, pr: {json.dumps(GEWAEHLT)}, werte: {{}}}}, profilWaehlen('Mit Homeoffice-Grenze'))"
                 ".then(() => [EINRICHTUNG.schritt, GESENDET])", vorher=vorher)
        self.assertEqual(r, [2, []])


@MIT_NODE
class VorlagenBeimErstenStart(unittest.TestCase):
    """Schritt 3 „Wie viel arbeitest du?“ bietet die Vorlagen an; eine Vorlage füllt Stunden und Tage, gespeichert wird erst mit „Fertig“."""

    def test_schritt_3_zeigt_vorlagen(self):
        html = node("seiten/start.js", f"(EINRICHTUNG = {{schritt: 3, pr: {json.dumps(PROFILE)}, werte: {{}}}}, einrichtungKarte())",
                    vorher=VORHER_EINRICHTUNG)
        for name in VORLAGEN_NAMEN:
            self.assertIn(f'&quot;{name}&quot;]">{name}</button>', html)
        self.assertEqual(html.count('data-klick="einrichtungVorlage"'), len(VORLAGEN_NAMEN))
        self.assertIn('role="group" aria-label="Arbeitszeit-Vorlagen"', html)

    def test_vorlage_ersetzt_die_werte_einer_anderen(self):
        vorher = VORHER_EINRICHTUNG + "einrichtungZeichnen = () => {}; einrichtungMerken = () => {}; const toast = () => {};"
        werte = node("seiten/start.js", "(EINRICHTUNG = {schritt: 3, pr: null, werte: {bundesland: 'BE'}}, einrichtungVorlage('Vollzeit 40,5 Std.'), "
                     "einrichtungVorlage('Teilzeit 20 Std.'), EINRICHTUNG.werte)", vorher=vorher)
        self.assertEqual(werte, {"bundesland": "BE", **konfig.VORLAGEN["Teilzeit 20 Std."]})


class VorlagenInDenEinstellungen(unittest.TestCase):
    """Einstellungen › Arbeitszeit und Regeln: Vorlage trägt nur Stunden und Tage in die Regeln ein;
    gespeichert wird mit den vorhandenen Knöpfen (ab heute, ab Datum oder rückwirkend wählt die Person)."""

    def test_knoepfe_in_der_regelkarte(self):
        self.assertIn("vorlagenKnoepfe(", block(lesen("seiten/einstellungen_arbeitszeit.js"), "function regelnKarte("))

    def test_eintragen_ohne_speichern(self):
        rumpf = block(lesen("seiten/einstellungen_arbeitszeit.js"), "function regelnVorlage(")
        for feld in ('"#r-ws"', '"#r-tage input"'):
            self.assertIn(feld, rumpf)
        self.assertNotIn("api(", rumpf)


@MIT_NODE
class Umzug(unittest.TestCase):
    """Geführter Umzug Desktop, Handy, Web: Blatt mit den vorhandenen Wegen, nur die Wege, die es in dieser Fassung gibt."""

    def blatt(self, konfig_=None, fern=False):
        """Rendert das Blatt für den Umzug mit Regeln und Fern-Zugang nach Wahl und liefert das HTML."""
        vorher = f"let FERN = {json.dumps(fern)}, PLATTFORM = 'server'; let HTML = ''; const blatt = h => {{ HTML = h; }}; const weg = s => s;"
        grundlage = lesen("grundlage.js")
        teil = grundlage[grundlage.index("const UMZUG_TITEL"):grundlage.index("function umzugBlatt(")] + block(grundlage, "function umzugBlatt(")
        return node("seiten/einstellungen_geraete.js", "(umzugBlatt(), HTML)", konfig=konfig_, vorher=vorher + teil)

    def test_beide_wege(self):
        html = self.blatt()
        self.assertIn('href="#/sync"', html)
        self.assertIn('href="#/sicherung"', html)
        self.assertIn("<h3", html)

    def test_ohne_synchronisieren_nur_sicherung(self):
        html = self.blatt({"module_aus": ["abgleich"]})
        self.assertNotIn('href="#/sync"', html)
        self.assertIn('href="#/sicherung"', html)

    def test_fern_ohne_sync(self):
        self.assertNotIn('href="#/sync"', self.blatt(fern=True))

    def test_ohne_beide_module_hinweis(self):
        html = self.blatt({"module_aus": ["abgleich", "sicherung"]})
        self.assertNotIn('href="#/sync"', html)
        self.assertIn('href="#/einstellungen/module"', html)

    def test_fern_ohne_sicherung_eigener_hinweis(self):
        """Freigegebene Oberfläche: Synchronisieren an, aber hier nicht einrichtbar; Sicherung aus. Kein falsches „ausgeschaltet“."""
        html = self.blatt({"module_aus": ["sicherung"]}, fern=True)
        self.assertIn("Synchronisieren lässt sich hier nicht einrichten", html)
        self.assertNotIn("Synchronisieren und Sicherung sind ausgeschaltet", html)

    def test_hilfe_nennt_dieselbe_anleitung(self):
        """„Ja, Daten holen“ öffnet das Umzug-Blatt, nicht die Hilfe-Seite."""
        text = lesen("seiten/hilfe.js").split("  umzug: {")[1].split("\n")[0]
        self.assertIn("Beim ersten Start öffnet „Ja, Daten holen“ dieselbe Anleitung.", text)

    def test_einstieg_beim_ersten_start(self):
        html = node("seiten/start.js", f"(EINRICHTUNG = {{schritt: 0, pr: {json.dumps(PROFILE)}, werte: {{}}}}, einrichtungKarte())",
                    vorher=VORHER_EINRICHTUNG)
        self.assertIn('data-klick="umzugBlatt"', html)

    def test_einstieg_in_geraete_und_hilfe(self):
        self.assertIn("umzugKarte()", block(lesen("seiten/einstellungen_geraete.js"), "async function einstGeraete("))
        hilfe = lesen("seiten/hilfe.js")
        self.assertIn('"umzug"', hilfe.split("const HILFE_GRUPPEN")[1].split("];")[0])
        self.assertIn("  umzug: \"Synchronisieren#welcher-weg-passt-zu-mir\",", hilfe)
        self.assertIn('data-klick="umzugBlatt"', hilfe.split("  umzug: {")[1].split("\n")[0])

    def test_klicks_sind_aktionen(self):
        """Ohne Eintrag in AKTIONEN (anlauf.js) tut ein Knopf mit data-klick nichts (im Browser gesehen 29.11.2026)."""
        for aktion in ("umzugBlatt", "einrichtungVorlage", "regelnVorlage"):
            self.assertRegex(lesen("anlauf.js"), rf"const AKTIONEN = \{{[^}}]*\b{aktion}\b")

    def test_zustaende(self):
        mjs = zustaende("start.mjs") + zustaende("einstellungen.mjs")
        self.assertIn("Debugging 29.11. einrichtung", mjs)
        for name in ("leer/start-einrichtung-zurueck", "leer/start-einrichtung-vorlage", "leer/start-umzug", "leer/start-umzug-fern", "einstellungen/arbeitszeit-vorlage"):
            self.assertIn(f'"{name}"', mjs)


if __name__ == "__main__":
    unittest.main()
