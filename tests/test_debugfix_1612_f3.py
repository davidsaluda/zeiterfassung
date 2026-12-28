# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging 16.12.2026, Erfassung und Start (Fassungen Web, Server (Docker), Windows, Exporte): Startwerte beim Tippen der Jahreszahl,
Tag vor dem Erfassungsbeginn, Vorbelegung nach „Ab heute“, Demo-Angebot bei laufender Uhr, Namen der Wochensalden, Passwort-Meldung,
Hilfe zur Tagessicherung und Wortlaut ohne Tippen am Rechner. Alle Werte sind erfunden; es gibt keine Anfrage ins Netz."""
import json
import os
import shutil
import sys
import unittest
from datetime import date, datetime, timedelta

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import block, lesen  # noqa: E402
from tests.testhilfen import node_json  # noqa: E402
from test_kern_routen import MitDienst  # noqa: E402
from test_hilfe import hilfe  # noqa: E402
from test_uebersicht_kacheln import WOCHE, node, text  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
HEUTE = date.today()
ZWEITER_JANUAR = date(HEUTE.year, 1, 2)       # Einrichtung „Ab heute“ im laufenden Jahr nach dem 1.1., unabhängig vom Tag des Laufs


def startwerte_datum(wert: str, max_: str = "2026-12-16") -> dict:
    """Ruft startwerteDatum (einstellungen_person.js) mit einem Feld des Werts auf. Rückgabe: {api: [Pfade], fehler: [Texte]}."""
    js = lesen("seiten/einstellungen_person.js")
    prog = "\n".join([
        "const aufrufe = [], fehler = []; const el = {innerHTML: '', value: '', textContent: ''};",
        "const $ = () => el; const api = async (m, p) => { aufrufe.push(p); return {gleitzeit: '+00:00', ab: '', stand_bis: ''}; };",
        "const formFehler = (z, t) => fehler.push(t); const startwerteSperren = () => {};",
        *[z for z in js.splitlines() if z.startswith(("const STARTWERTE_FRUEHESTENS ", "const STARTWERTE_ZUKUNFT "))],
        block(js, "async function startwerteDatum("),
        f"startwerteDatum({{value: {json.dumps(wert)}, min: '1970-01-01', max: {json.dumps(max_)}}})",
        "  .then(() => console.log(JSON.stringify({api: aufrufe, fehler})));"])
    return node_json(prog)


@MIT_NODE
class StartwerteBeimTippen(unittest.TestCase):
    """Fund: Beim Tippen der Jahreszahl schickte jeder Zwischenwert (0002-…, 0020-…) GET /api/startwerte und bekam 400 (Konsole)."""

    def test_zwischenwert_fragt_nicht(self):
        for wert in ("0002-03-04", "0020-03-04", "0202-03-04", "1969-12-31"):
            with self.subTest(wert=wert):
                self.assertEqual(startwerte_datum(wert), {"api": [], "fehler": []})

    def test_gueltiges_datum_fragt(self):
        self.assertEqual(startwerte_datum("2026-03-04")["api"], ["/startwerte?ab=2026-03-04"])

    def test_zukunft_meldet_ohne_anfrage(self):
        r = startwerte_datum("2027-01-04")
        self.assertEqual(r["api"], [])
        self.assertEqual(len(r["fehler"]), 1)

    def test_feld_hat_untergrenze(self):
        self.assertIn('min="${STARTWERTE_FRUEHESTENS}"', block(lesen("seiten/einstellungen_person.js"), "function startwerteKarte("))


class TagVorBeginn(MitDienst):
    """Fund: Ein Tag vor „Erfassung gültig ab“ ließ sich ohne Hinweis speichern und zählt nicht. PUT /api/tag meldet ihn jetzt mit „vor_beginn“
    (Datum von ab); gespeichert wird er trotzdem."""

    def setUp(self):
        """Startwerte ab dem 01.12.2026 (vor heute)."""
        super().setUp()
        self.gut("PUT", "/api/startwerte", {"ab": "2026-12-01", "ho": "0:00", "dst": "0:00"})

    def test_vor_beginn_gemeldet_und_gespeichert(self):
        r = self.gut("PUT", "/api/tag", {"datum": "2026-11-30", "ho": "8:00"})
        self.assertEqual(r.get("vor_beginn"), "2026-12-01")
        self.assertIn("2026-11-30", self.tage())

    def test_ab_selbst_nicht(self):
        self.assertNotIn("vor_beginn", self.gut("PUT", "/api/tag", {"datum": "2026-12-01", "ho": "8:00"}))

    def test_jahreswechsel_davor(self):
        self.assertEqual(self.gut("PUT", "/api/tag", {"datum": "2025-12-31", "ho": "8:00"}).get("vor_beginn"), "2026-12-01")

    def test_geleert_nicht(self):
        self.gut("PUT", "/api/tag", {"datum": "2026-11-30", "ho": "8:00"})
        self.assertNotIn("vor_beginn", self.gut("PUT", "/api/tag", {"datum": "2026-11-30", "ho": ""}))

    def test_ohne_startwerte_nicht(self):
        self.gut("PUT", "/api/startwerte", {"ab": ""})
        self.assertNotIn("vor_beginn", self.gut("PUT", "/api/tag", {"datum": "2026-11-30", "ho": "8:00"}))


class TagVorBeginnOberflaeche(unittest.TestCase):
    """Beide Wege zum Speichern im Tagblatt fragen nach dem Speichern, ob der Beginn vorverlegt werden soll (Sprung zu den Startwerten)."""

    def test_beide_senden_fragen(self):
        js = lesen("bausteine/tagblatt.js")
        self.assertEqual(js.count(" vorBeginnFragen(r, datum);"), 2)
        frage = block(js, "function vorBeginnFragen(")
        self.assertIn("EI_STARTWERTE_ZIEL", frage)
        self.assertIn("r?.vor_beginn", frage)
        self.assertIn("liegt vor dem Erfassungsbeginn", js)


class StartwerteVorschlag(MitDienst):
    """Fund: Nach „Ab heute“ in der Einrichtung war „Erfassung gültig ab“ in den Startwerten leer. GET /api/startwerte schlägt den Tag der
    Einrichtung vor (wie die Erinnerung in „Zu tun“: nur im selben Jahr, nicht am 1.1., nur ohne gespeicherte Startwerte)."""

    def vorschlag(self) -> str:
        """Feld vorschlag von GET /api/startwerte."""
        return self.gut("GET", "/api/startwerte").get("vorschlag")

    def test_ab_heute(self):
        self.db.einrichtung_setzen("fertig", "heute", heute=ZWEITER_JANUAR)
        self.assertEqual(self.vorschlag(), ZWEITER_JANUAR.isoformat())
        self.assertEqual(self.gut("GET", "/api/startwerte")["ab"], "")        # nichts gespeichert: kein „Startwerte löschen“

    def test_seit_jahresbeginn_leer(self):
        self.gut("PUT", "/api/einrichtung", {"stand": "fertig", "seit": "jahresbeginn"})
        self.assertEqual(self.vorschlag(), "")

    def test_vorjahr_und_neujahr_leer(self):
        for tag in (date(HEUTE.year - 1, 6, 1), date(HEUTE.year, 1, 1)):
            with self.subTest(tag=tag):
                self.db.einrichtung_setzen("fertig", "heute", heute=tag)
                self.assertEqual(self.vorschlag(), "")

    def test_mit_startwerten_leer(self):
        self.db.einrichtung_setzen("fertig", "heute", heute=ZWEITER_JANUAR)
        self.gut("PUT", "/api/startwerte", {"ab": date(HEUTE.year, 1, 1).isoformat(), "ho": "0:00", "dst": "0:00"})
        self.assertEqual(self.vorschlag(), "")


@MIT_NODE
class StartwerteKarteVorschlag(unittest.TestCase):
    """Die Karte trägt den Vorschlag ins Feld, ohne „Startwerte löschen“ zu zeigen."""

    def karte(self, s: dict) -> str:
        """HTML von startwerteKarte(s)."""
        js = lesen("seiten/einstellungen_person.js")
        prog = "\n".join([
            "const esc = s => String(s); const md = () => ''; const einOrt = () => ''; const datumZuIso = () => '2026-12-16'; const zeitHeuteIso = () => '2026-12-16';",
            *[z for z in js.splitlines() if z.startswith(("const startwertFeld ", "const STARTWERTE_FRUEHESTENS "))], block(js, "function startwerteKarte("),
            f"console.log(JSON.stringify(startwerteKarte({json.dumps(s)})));"])
        return node_json(prog)

    def test_vorschlag_im_feld(self):
        s = {"ab": "", "vorschlag": "2026-12-01", "stand_bis": "", "ho": "00:00", "dst": "00:00", "urlaub": 0, "gleittage": 0, "krank": 0, "kind_krank": 0, "gleitzeit": "+00:00"}
        html = self.karte(s)
        self.assertIn('value="2026-12-01"', html)
        self.assertNotIn("sw-loeschen", html)


class DemoAngebotUhr(MitDienst):
    """Fund: Die Karte „Noch keine Einträge – Erst einmal ausprobieren?“ stand da, während die Uhr lief. Die Einrichtung bleibt davon unberührt."""

    def test_nicht_bei_laufender_uhr(self):
        self.gut("PUT", "/api/einrichtung", {"stand": "uebersprungen"})
        self.assertIs(self.gut("GET", "/api/demo")["angebot"], True)
        self.db.stempel_setzen("ho", datetime.now().replace(second=0, microsecond=0) - timedelta(minutes=5))
        self.assertIs(self.gut("GET", "/api/demo")["angebot"], False)

    def test_einrichtung_bleibt(self):
        self.db.stempel_setzen("ho", datetime.now().replace(second=0, microsecond=0) - timedelta(minutes=5))
        self.assertIs(self.gut("GET", "/api/einrichtung")["zeigen"], True)


@MIT_NODE
class WochensaldoNamen(unittest.TestCase):
    """Fund: „Saldo dieser Woche“ (Live-Stand, bis heute) und „Saldo der Woche“ (Seite Woche, ganze Woche) waren nicht zu unterscheiden."""

    def test_kachel_bis_heute(self):
        self.assertIn("Saldo bis heute −02:28", text(node(f"wocheKachel({json.dumps(WOCHE)}, 47)")))

    def test_karte_ganze_woche(self):
        self.assertIn('wertZeile("Saldo der ganzen Woche"', block(lesen("bausteine/tagblatt.js"), "function wocheKarteHtml("))


class PasswortMeldung(unittest.TestCase):
    """Fund: „Passwort gespeichert …“ widersprach „Es wird nirgends gespeichert“ (Sicherung und Synchronisieren)."""

    def test_festgelegt(self):
        for datei in ("seiten/sicherung.js", "seiten/sync.js"):
            with self.subTest(datei=datei):
                js = lesen(datei)
                self.assertNotIn("Passwort gespeichert", js)
                self.assertIn("Passwort festgelegt. Notiere es", js)


@MIT_NODE
class HilfeTagessicherung(unittest.TestCase):
    """Fund: Die Hilfe sagte, die App lege jeden Tag eine Sicherung an; das gilt nur, wenn Tage eingetragen sind (server.sichern_wenn_tage)."""

    def test_nur_mit_tagen(self):
        for plattform in ("server", "desktop", "browser"):
            with self.subTest(plattform=plattform):
                html = hilfe(plattform=plattform)["html"]
                self.assertNotIn("jeden Tag beim ersten Start", html)
                self.assertIn("sobald tage eingetragen sind", html.lower())   # steht seit der Hilfe in kurzen Sätzen am Satzanfang


class OhneTippenAmRechner(unittest.TestCase):
    """Fund: Touch-Wortlaut am Rechner („Tippe auf einen Vorschlag“, „Bereich antippen“): neutral „Wähle …“."""

    def test_urlaub_und_hilfe(self):
        self.assertNotIn("Tippe auf einen Vorschlag", lesen("seiten/urlaub.js"))
        self.assertIn("Wähle einen Vorschlag", lesen("seiten/urlaub.js"))
        self.assertNotIn("Bereich antippen", lesen("seiten/hilfe.js"))
        self.assertIn("Wähle einen Bereich zum Aufklappen.", lesen("seiten/hilfe.js"))


if __name__ == "__main__":
    unittest.main()
