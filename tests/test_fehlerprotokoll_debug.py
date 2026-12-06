# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging 29.11.2026, Team fehlerprotokoll: Container-Log begrenzt, keine Endlos-Meldungen, /health ausführlich, Fehlerprotokoll für Nutzer."""
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.dirname(HIER)
sys.path.insert(0, os.path.join(WURZEL, "app"))
sys.path.insert(0, os.path.join(WURZEL, "anmeldedienst"))
sys.path.insert(0, HIER)

import anmeldedienst  # noqa: E402
from webtext import block, lesen  # noqa: E402
from daten import protokoll, sync  # noqa: E402
from daten import konfig  # noqa: E402

COMPOSE = (os.path.join(WURZEL, "compose.yaml"), os.path.join(WURZEL, "anmeldedienst", "compose-vorschlag.yaml"))
# zusammengesetzt: sonst träfe die Sperrliste der Weitergabe die erfundenen Pfade (Laufwerk ab D:, Netzwerkpfad)
LW, NETZ = "D" + ":", "\\" * 2


def ausgabe(f) -> str:
    """Was f nach stdout schreibt."""
    puffer = io.StringIO()
    with contextlib.redirect_stdout(puffer):
        f()
    return puffer.getvalue()


class ContainerLog(unittest.TestCase):
    """Das Log des Containers wächst nicht ohne Grenze: json-file mit max-size und max-file in beiden Compose-Dateien."""

    @unittest.skipUnless(os.path.isfile(COMPOSE[0]), "nur im Quellprojekt (eigene compose.yaml)")
    def test_compose_begrenzt_das_log(self):
        for pfad in COMPOSE:
            with open(pfad, encoding="utf-8") as f:
                text = f.read()
            with self.subTest(datei=os.path.basename(pfad)):
                self.assertRegex(text, r"\r?\n    logging:\r?\n      driver: json-file\r?\n      options:\r?\n        max-size: \"\d+m\"\r?\n        max-file: \"\d+\"\r?\n")


class KeineEndlosMeldungen(unittest.TestCase):
    """Dieselbe Meldung erscheint höchstens einmal je Frist; danach mit der Zahl der unterdrückten."""

    def setUp(self):
        """Leert das Fehlerprotokoll."""
        protokoll.zuruecksetzen()

    def test_gleiche_meldung_nur_einmal_je_frist(self):
        uhr = [1000.0]
        text = ausgabe(lambda: [protokoll.melden("a", "Fehler A", jetzt=uhr[0]) for _ in range(50)])
        self.assertEqual(text.count("Fehler A"), 1)

    def test_nach_der_frist_wieder_mit_zahl(self):
        ausgabe(lambda: [protokoll.melden("a", "Fehler A", jetzt=1000.0) for _ in range(4)])
        text = ausgabe(lambda: protokoll.melden("a", "Fehler A", jetzt=1000.0 + protokoll.MELDUNG_FRIST))
        self.assertIn("Fehler A", text)
        self.assertIn("3", text)

    def test_andere_meldung_kommt_gleich(self):
        text = ausgabe(lambda: (protokoll.melden("a", "Fehler A", jetzt=1.0), protokoll.melden("b", "Fehler B", jetzt=1.0)))
        self.assertIn("Fehler A", text)
        self.assertIn("Fehler B", text)

    def test_sync_fehler_endlos_nur_einmal(self):
        text = ausgabe(lambda: [sync.fehlertext(ValueError("weg")) for _ in range(20)])
        self.assertEqual(text.count("Synchronisieren"), 1)

    def test_sync_eigene_meldung_bleibt_still(self):
        self.assertEqual(ausgabe(lambda: sync.fehlertext(konfig.Meldung("x"))), "")

    def test_anmeldedienst_drosselt_ungueltige_anfragen(self):
        anmeldedienst._GEMELDET.clear()
        text = ausgabe(lambda: [anmeldedienst.melden_gedrosselt("Anmeldedienst: ungültige Anfrage (ValueError)", jetzt=5.0) for _ in range(30)])
        self.assertEqual(text.count("ungültige Anfrage"), 1)

    def test_server_meldet_fehler_gedrosselt(self):
        with open(os.path.join(WURZEL, "app", "server.py"), encoding="utf-8") as f:
            quelle = f.read()
        self.assertNotRegex(quelle, re.compile(r"print\(f\"(Speicherfehler|Fehler) bei"))
        self.assertIn("protokoll.melden(", quelle)


MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")


def protokoll_js() -> str:
    """Der Teil von grundlage.js, der das Fehlerprotokoll führt: Konstanten, Filter, Seite, Liste, Merken."""
    js = lesen("grundlage.js")
    zeilen = [z for z in js.splitlines() if z.startswith(("const FEHLER_SPEICHER", "const fehlerBereinigen", "const fehlerSeite"))]
    return "\n".join(zeilen + [block(js, "const FEHLER_FILTER"), block(js, "function fehlerListe("), block(js, "function fehlerMerken(")])


def node(programm: str, hash_: str = "#/start", gespeichert: str = None):
    """Führt programm in Node mit dem Protokoll-Code, erfundenem Speicher und Adresse aus; Rückgabe: JSON der Ausgabe."""
    vorher = {} if gespeichert is None else {"ho_fehlerprotokoll": gespeichert}
    prog = "\n".join([f"const WERTE = {json.dumps(vorher)}; const location = {{hash: {json.dumps(hash_)}}};",
                      "const speicher = {l: (k, v) => k in WERTE ? WERTE[k] : v, s: (k, v) => { WERTE[k] = v; }};",
                      "let APP_VERSION = '20261129.0537', GELADEN = '', PLATTFORM = 'server';", protokoll_js(), programm])
    lauf = subprocess.run(["node", "-e", prog], capture_output=True, text=True, encoding="utf-8")
    if lauf.returncode:
        raise AssertionError(lauf.stderr)
    return json.loads(lauf.stdout)


def bereinigt(text: str) -> str:
    """fehlerBereinigen(text) in Node."""
    return node(f"console.log(JSON.stringify(fehlerBereinigen({json.dumps(text)})));")


@MIT_NODE
class FehlerAusfiltern(unittest.TestCase):
    """Im Protokoll stehen nie persönliche Daten: keine Zeiten, Daten, Pfade, Adressen, Mails, Schlüssel oder zitierten Texte."""

    def test_uhrzeit_und_datum(self):
        t = bereinigt("Eintrag 07:45 bis 16:30:12 am 2026-11-29 und 29.11.2026 und 2026-11-29T08:15:00Z")
        for verboten in ("07:45", "16:30", "2026", "29.11"):
            self.assertNotIn(verboten, t)

    def test_pfade(self):
        t = bereinigt("kann " + LW + r"\Ablage\anna\daten\zeiterfassung.db nicht lesen, auch /srv/ablage/anna/daten.db nicht")
        self.assertNotIn("anna", t)
        self.assertNotIn("Ablage", t)

    def test_adresse_nur_dateiname(self):
        t = bereinigt("TypeError at https://zeiten.example.org:8443/seiten/tag.js?v=1:12:5")
        self.assertNotIn("example", t)
        self.assertIn("tag.js", t)

    def test_mail_und_schluessel(self):
        t = bereinigt("anna.muster@example.org mit " + "ghp_" + "abcdefghijklmnopqrstuvwxyz0123456789" + " und a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4")
        for verboten in ("anna", "ghp_", "a1b2c3"):
            self.assertNotIn(verboten, t)

    def test_zitierte_texte(self):
        t = bereinigt("Unexpected token in JSON at \"Notiz: Arzt Dr. Weber\" und 'geheim' und „Name“")
        for verboten in ("Arzt", "Weber", "geheim", "Name"):
            self.assertNotIn(verboten, t)

    def test_dauern_mit_vielen_stunden(self):
        t = bereinigt("Ist 160:00 von 1701:54 und -12:30")
        for verboten in ("160", "1701", "12:30"):
            self.assertNotIn(verboten, t)

    def test_pfade_mit_leerzeichen(self):
        t = bereinigt("kann " + LW + r"\Ablage\Anna Muster\daten.db nicht lesen, auch file:///" + LW + "/Ablage/Anna Muster/daten.db nicht")
        self.assertNotIn("Muster", t)
        self.assertNotIn("Anna", t)

    def test_netzwerk_und_relative_pfade(self):
        t = bereinigt("kann " + NETZ + r"rechner\freigabe\Anna\daten.db nicht lesen, auch ./daten/anna/x und ../ablage/anna nicht")
        for verboten in ("rechner", "Anna", "anna", "ablage"):
            self.assertNotIn(verboten, t)

    def test_laenge_begrenzt(self):
        self.assertLessEqual(len(bereinigt("x " * 1000)), 160)

    def test_code_text_bleibt_lesbar(self):
        self.assertTrue(bereinigt("Cannot read properties of undefined (reading 'x')").startswith("Cannot read properties of undefined"))

    def test_seite_nur_erstes_stueck(self):
        self.assertEqual(node("console.log(JSON.stringify([fehlerSeite('#/tag/2026-11-29'), fehlerSeite('#/suche/Arzt Weber'), fehlerSeite(''), fehlerSeite('#/<b>')]));"),
                         ["tag", "suche", "start", ""])


@MIT_NODE
class FehlerSpeichern(unittest.TestCase):
    """Höchstens 50 Einträge, neueste zuerst, mit Zeit, Seite, Text, Version und Fassung; kaputter Speicher stört nicht."""

    def test_eintrag_mit_allen_feldern(self):
        l = node("fehlerMerken('Boom um 08:00'); console.log(JSON.stringify(fehlerListe()));", "#/tag/2026-11-29")
        self.assertEqual(len(l), 1)
        self.assertEqual(set(l[0]), {"zeit", "seite", "text", "version", "fassung"})
        self.assertEqual((l[0]["seite"], l[0]["version"], l[0]["fassung"]), ("tag", "20261129.0537", "server"))
        self.assertNotIn("08:00", l[0]["text"])

    def test_hoechstens_fuenfzig_neueste_zuerst(self):
        l = node("for (let i = 0; i < 51; i++) fehlerMerken('Fehler Nummer ' + i); console.log(JSON.stringify(fehlerListe()));")
        self.assertEqual(len(l), 50)
        self.assertEqual(l[0]["text"], "Fehler Nummer 50")

    def test_kaputter_speicher(self):
        self.assertEqual(node("console.log(JSON.stringify(fehlerListe()));", gespeichert="{kaputt"), [])
        self.assertEqual(node("console.log(JSON.stringify(fehlerListe()));", gespeichert='{"a": 1}'), [])
        self.assertEqual(node("console.log(JSON.stringify(fehlerListe()));", gespeichert='[null, 3, "x", {"text": "a"}]'), [{"text": "a"}])

    def test_wiederholter_fehler_verdraengt_nichts(self):
        l = node("fehlerMerken('Alt'); for (let i = 0; i < 60; i++) fehlerMerken('Takt'); console.log(JSON.stringify(fehlerListe()));")
        self.assertEqual([e["text"] for e in l], ["Takt", "Alt"])


class FehlerprotokollOberflaeche(unittest.TestCase):
    """Einstellungen › Über die App: Liste maskiert, Kopieren und Leeren, nichts wird gesendet; Fänger für Skript- und Serverfehler."""

    @classmethod
    def setUpClass(cls):
        """Liest die Skripte der Oberfläche, die das Fehlerprotokoll betreffen, einmal für alle Tests."""
        cls.grundlage, cls.einst, cls.ueber, cls.bereiche, cls.anlauf = (lesen(n) for n in ("grundlage.js", "seiten/einstellungen.js", "seiten/einstellungen_ueber.js", "bausteine/bereiche.js", "anlauf.js"))

    def test_unterseite_ueber_die_app(self):
        self.assertIn('["ueber", "Über die App"]', self.bereiche)
        self.assertIn("ueber: [() => einstUeber()", self.einst)

    def test_liste_maskiert(self):
        zeile = block(self.ueber, "function fehlerZeile(")
        for feld in ("zeit", "seite", "text", "version", "fassung"):
            self.assertRegex(zeile, r"esc\([^)]*f\." + feld)

    def test_knoepfe_kopieren_und_leeren(self):
        karte = block(self.ueber, "function fehlerKarte(")
        self.assertIn('kl("fehlerKopieren")', karte)
        self.assertIn('kl("fehlerLeeren")', karte)
        self.assertRegex(self.anlauf, r"const AKTIONEN = \{[^}]*fehlerKopieren, fehlerLeeren")

    def test_hinweis_verspricht_nur_was_der_filter_kann(self):
        """Namen ohne Anführungszeichen erkennt kein Filter; Hinweis und Hilfe nennen nur, was wirklich wegfällt."""
        wortlaut = "Zeiten, Daten, Pfade, Adressen und zitierte Texte fallen vorher weg."
        hilfe = lesen("seiten/hilfe.js")
        for text in (self.ueber, hilfe):
            self.assertIn(wortlaut, text)
            self.assertNotIn("Namen und Pfade fallen", text)

    def test_karte_heisst_version(self):
        self.assertIn("<h2>Version</h2>", block(self.ueber, "async function einstUeber("))

    def test_leeren_fragt_vorher(self):
        self.assertIn("await frage(", block(self.ueber, "async function fehlerLeeren("))

    def test_nie_gesendet(self):
        teile = protokoll_js() + block(self.ueber, "function fehlerKarte(") + block(self.ueber, "async function fehlerKopieren(")
        teile += block(self.ueber, "async function fehlerLeeren(")
        for verboten in ("api(", "fetch(", "XMLHttpRequest", "sendBeacon", "innerHTML"):
            self.assertNotIn(verboten, teile)

    def test_faenger_fuer_skript_und_serverfehler(self):
        self.assertIn('addEventListener("error"', self.grundlage)
        self.assertIn('addEventListener("unhandledrejection"', self.grundlage)
        self.assertIn("r.status >= SERVERFEHLER_AB", block(self.grundlage, "async function api("))


if __name__ == "__main__":
    unittest.main()
