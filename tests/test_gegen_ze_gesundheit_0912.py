# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Code-Gesundheit 09.12.2026 (Plan T7, Abläufe 25 und 27 a bis d), unabhängig vom Bauteam geschrieben.

Zwei Arten: Wächter (grün am unveränderten Stand, müssen grün bleiben: Verhalten gleich) und Ziele (rot, bis das Bauteam fertig ist).
Ziele tragen „Ziel“ im Klassennamen. Erfundene Tage, keine echten Daten."""
import os
import re
import sys
import unittest
from datetime import date, datetime, timedelta, timezone

HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.abspath(os.path.join(HIER, ".."))
sys.path.insert(0, os.path.join(WURZEL, "app"))
sys.path.insert(0, WURZEL)
import buendel  # noqa: E402
from daten import konfig, stempel, sync  # noqa: E402
from kern import eintraege_pruefen, zutun  # noqa: E402
from tests import webtext  # noqa: E402
from tests.vorlage import frisch  # noqa: E402

DIESE_DATEI = os.path.basename(__file__)
TOTE_RESTE = {"zu_json": "app/ausgabe/export.py", "kind_krank_gesetz": "app/daten/konfig.py", "geraet_name_setzen": "app/daten/sync.py"}
SUCHORDNER = ("app", "mobil", "anmeldedienst", "tests", "werkzeuge")
SUCHENDUNGEN = (".py", ".js", ".mjs", ".java", ".kt", ".html")
WEB_START = "mobil/web/web_start.py"
TAG = date(2030, 3, 5)                                       # ein Dienstag
SILVESTER = date(2030, 12, 31)
SCHALTTAG = date(2032, 2, 29)
FEIERTAG = date(2030, 5, 1)                                  # Tag der Arbeit, bundesweit
TAG_IM_ZIEL = re.compile(r"\d{4}-\d{2}-\d{2}")                 # Datum im Sprungziel (zutun.ZIEL_TAG)
SICHTBAR = re.compile(r"""addEventListener\(\s*["'`]visibilitychange["'`]|onvisibilitychange""")


def _quelle(pfad: str) -> str:
    """Text einer Datei des Projekts (UTF-8), pfad relativ zur Wurzel."""
    with open(os.path.join(WURZEL, pfad), encoding="utf-8") as f:
        return f.read()


def _dateien(ordner: str):
    """Alle Quelldateien unter ordner (SUCHENDUNGEN), ohne diese Datei und ohne Bau-Ausgaben."""
    for wurzel, unter, namen in os.walk(os.path.join(WURZEL, ordner)):
        unter[:] = [u for u in unter if u not in ("build", "node_modules", "__pycache__", ".gradle")]
        for name in namen:
            if name.endswith(SUCHENDUNGEN) and name != DIESE_DATEI:
                yield os.path.join(wurzel, name)


def wand(stunde: int, minute: int = 0, tag: date = TAG) -> datetime:
    """Wanduhrzeit ohne Versatz (so rechnen Stempeluhr und PUT /api/tag)."""
    return datetime(tag.year, tag.month, tag.day, stunde, minute)


def mit_uhr(db, jetzt: datetime):
    """Die Uhr der Datenbank (db.uhr) zeigt die Wanduhrzeit jetzt, in Weltzeit wie im Betrieb."""
    db.uhr = lambda: jetzt.astimezone(timezone.utc)
    return db


def buchen(db, tag: date, kommen: int, gehen: int):
    """Ein Tag Homeoffice von kommen bis gehen (Minuten ab Mitternacht, Gehen bis 48:00), wie Synchronisieren ihn schreibt."""
    db.tag_setzen(tag, gehen - kommen, 0, "", "", 0, "", 0, kommen, gehen, 0)


def tage_pruefen(db) -> list:
    """Tage der Befunde „laufende-uhr“ von „Daten prüfen“ (ISO, sortiert)."""
    return sorted(f["datum"] for f in eintraege_pruefen.funde(db) if f["id"] == stempel.LAUFENDE_UHR_ID)


def tage_zutun(db, heute) -> list:
    """Tage der Einträge „laufende-uhr“ der Karte Zu tun (ISO aus dem Ziel, sortiert)."""
    return sorted(TAG_IM_ZIEL.search(e["ziel"])[0] for e in zutun.eintraege(db, heute, {}) if e["id"] == stempel.LAUFENDE_UHR_ID)


# ---- 25: tote Reste ----

class ToteResteWaechter(unittest.TestCase):
    """Was nach dem Löschen bleiben muss: geraet_aus_ua (die Web-App ruft es), die Werte hinter kind_krank_gesetz und die Prüfung des Gerätenamens."""

    def test_web_start_findet_alles_aus_sync(self):
        """mobil/web/web_start.py ruft sync.geraet_aus_ua: der Befund „tot“ in Abläufe 25 stimmt dafür nicht, es bleibt."""
        if not os.path.exists(os.path.join(WURZEL, WEB_START)):
            self.skipTest("nur im Quellprojekt")
        namen = set(re.findall(r"\bsync\.(\w+)", _quelle(WEB_START)))
        self.assertIn("geraet_aus_ua", namen)
        for name in namen:
            self.assertTrue(hasattr(sync, name), f"{WEB_START} ruft sync.{name}, das fehlt")

    def test_geraet_aus_ua_bleibt(self):
        self.assertEqual(sync.geraet_aus_ua(""), "")
        self.assertIsInstance(sync.geraet_aus_ua("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Safari/604.1"), str)

    def test_kind_krank_gesetzlich_jahresgrenzen(self):
        """§ 45 Abs. 2a SGB V: 2024 bis 2026 15 Tage, davor und danach 10; 2024 ist Schaltjahr, zählt wie die anderen."""
        erwartet = {2023: 10, 2024: 15, 2025: 15, 2026: 15, 2027: 10, 1970: 10, 2200: 10}
        self.assertEqual({j: konfig.kind_krank_vorgabe(j, "gesetzlich") for j in erwartet}, erwartet)

    def test_kind_krank_vorgaben_nennen_gesetzlich(self):
        self.assertEqual(konfig.kind_krank_vorgaben(2026)["gesetzlich"], 15)
        self.assertEqual(konfig.kind_krank_vorgaben(2027)["gesetzlich"], 10)

    def test_geraet_name_grenzen(self):
        """Leer heißt Vorgabe; GERAET_NAME_MAX Zeichen gehen, eins mehr nicht; unsichtbare Zeichen und Ränder fallen weg; Steuerzeichen nicht."""
        self.assertEqual(sync.geraet_name_pruefen(""), "")
        self.assertEqual(sync.geraet_name_pruefen("x" * sync.GERAET_NAME_MAX), "x" * sync.GERAET_NAME_MAX)
        self.assertEqual(sync.geraet_name_pruefen("  Dienst​handy "), "Diensthandy")
        for falsch in ("x" * (sync.GERAET_NAME_MAX + 1), "a\x07b", "a b", None, 5):
            with self.subTest(falsch=falsch), self.assertRaises(sync.SyncFehler):
                sync.geraet_name_pruefen(falsch)

    def test_fehlertext_ohne_echo(self):
        """Die Meldung nennt die Eingabe nicht (Fehler ohne Echo)."""
        geheim = "Zeichen\x01Geheimnis"
        with self.assertRaises(sync.SyncFehler) as f:
            sync.geraet_name_pruefen(geheim)
        self.assertNotIn("Geheimnis", str(f.exception))


class ToteResteZiel(unittest.TestCase):
    """Ziel Abläufe 25: zu_json, kind_krank_gesetz und geraet_name_setzen sind weg, auch aus den Tests (dort durch die Zeilen von alle_tage, kind_krank_vorgabe bzw. den Weg der Route ersetzt)."""

    def test_nicht_mehr_definiert(self):
        for name, datei in TOTE_RESTE.items():
            with self.subTest(name=name):
                self.assertNotRegex(_quelle(datei), rf"def {name}\(")

    def test_nirgends_mehr_genannt(self):
        muster = re.compile(r"\b(" + "|".join(TOTE_RESTE) + r")\b")
        treffer = []
        for ordner in SUCHORDNER:
            for pfad in _dateien(ordner):
                with open(pfad, encoding="utf-8", errors="replace") as f:
                    treffer += [f"{os.path.relpath(pfad, WURZEL)}: {m}" for m in muster.findall(f.read())]
        self.assertEqual(treffer, [])


# ---- 27a: eine Dateiliste ----

class DateilisteZiel(unittest.TestCase):
    """Ziel Abläufe 27a: webtext und pruef_design nehmen die Ausdrücke aus app/buendel.py statt einer Kopie. Nur am Quelltext prüfbar:
    re.compile liefert für gleiche Muster dasselbe Objekt aus dem Zwischenspeicher, ein Vergleich mit „is“ wäre schon heute grün."""

    def test_keine_kopie_des_ausdrucks(self):
        for name in ("tests/webtext.py", "pruef_design.py"):
            if os.path.exists(os.path.join(WURZEL, name)):
                with self.subTest(name=name):
                    self.assertNotIn(f"re.compile(r'{buendel.SKRIPT.pattern}')", _quelle(name))


class DateilisteWaechter(unittest.TestCase):
    """Die Liste bleibt dieselbe: webtext liest aus index.html genau, was buendel bündelt."""

    def test_gleiche_ausdruecke(self):
        self.assertEqual((webtext.SKRIPT.pattern, webtext.STIL.pattern), (buendel.SKRIPT.pattern, buendel.STIL.pattern))

    def test_gleiche_liste(self):
        html = _quelle("app/web/index.html")
        teile = buendel.bestandteile(html)
        self.assertEqual(teile[buendel.BUENDEL_JS], webtext.skripte())
        self.assertEqual(teile[buendel.BUENDEL_CSS], webtext.stile())


# ---- 27b: keine gemeinsame Hülle (Plan T7 nur A27 a, c, d); die Nahtstelle bleibt ----

class LaufHuelleWaechter(unittest.TestCase):
    """Die Nahtstelle LAUFEN in ablauf_pruefen bleibt (tests/test_ablauf_gate.py ersetzt sie durch eine Attrappe)."""

    def test_nahtstelle_bleibt(self):
        if not os.path.exists(os.path.join(WURZEL, "werkzeuge", "pruefen", "ablauf_pruefen.py")):
            self.skipTest("nur im Quellprojekt")
        from werkzeuge.pruefen import ablauf_pruefen
        self.assertTrue(callable(ablauf_pruefen.LAUFEN))
        self.assertTrue(callable(ablauf_pruefen.laufen))


# ---- 27c: laufende Uhr in Zu tun und Daten prüfen ----

class LaufendeUhrWaechter(unittest.TestCase):
    """Zu tun und Daten prüfen finden dieselben Tage; Zu tun nimmt jetzt aus heute (mit Uhrzeit), Daten prüfen immer aus db.uhr. Muss so bleiben."""

    def setUp(self):
        """Frische Testdatenbank je Test."""
        self.db = frisch()

    def test_gleiche_tage_am_normalen_tag(self):
        mit_uhr(self.db, wand(12))
        buchen(self.db, TAG, 8 * 60, 10 * 60)
        self.db.stempel_setzen("ho", wand(9))
        self.assertEqual(tage_pruefen(self.db), [TAG.isoformat()])
        self.assertEqual(tage_zutun(self.db, wand(12)), [TAG.isoformat()])

    def test_zutun_nimmt_heute_mit_uhrzeit(self):
        """Eintrag 13:00–14:00, Uhr seit 09:00: db.uhr 12:00 sieht nichts, Zu tun mit heute 13:30 schon."""
        mit_uhr(self.db, wand(12))
        buchen(self.db, TAG, 13 * 60, 14 * 60)
        self.db.stempel_setzen("ho", wand(9))
        self.assertEqual(tage_pruefen(self.db), [])
        self.assertEqual(tage_zutun(self.db, wand(13, 30)), [TAG.isoformat()])

    def test_gegenprobe_db_uhr_spaeter(self):
        """Spiegel: db.uhr 13:30 findet den Tag, Zu tun mit heute 12:00 nicht."""
        mit_uhr(self.db, wand(13, 30))
        buchen(self.db, TAG, 13 * 60, 14 * 60)
        self.db.stempel_setzen("ho", wand(9))
        self.assertEqual(tage_pruefen(self.db), [TAG.isoformat()])
        self.assertEqual(tage_zutun(self.db, wand(12)), [])

    def test_zutun_mit_datum_nimmt_db_uhr(self):
        mit_uhr(self.db, wand(13, 30))
        buchen(self.db, TAG, 13 * 60, 14 * 60)
        self.db.stempel_setzen("ho", wand(9))
        self.assertEqual(tage_zutun(self.db, TAG), [TAG.isoformat()])

    def test_jahreswechsel(self):
        """Uhr seit Silvester 22:00, jetzt Neujahr 01:00: Einträge an beiden Tagen, beide Jahre."""
        neujahr = SILVESTER + timedelta(days=1)
        jetzt = wand(1, tag=neujahr)
        mit_uhr(self.db, jetzt)
        buchen(self.db, SILVESTER, 23 * 60, 23 * 60 + 30)
        buchen(self.db, neujahr, 0, 30)
        self.db.stempel_setzen("ho", wand(22, tag=SILVESTER))
        erwartet = [SILVESTER.isoformat(), neujahr.isoformat()]
        self.assertEqual(tage_pruefen(self.db), erwartet)
        self.assertEqual(tage_zutun(self.db, jetzt), erwartet)

    def test_schalttag(self):
        jetzt = wand(12, tag=SCHALTTAG)
        mit_uhr(self.db, jetzt)
        buchen(self.db, SCHALTTAG, 8 * 60, 10 * 60)
        self.db.stempel_setzen("ho", wand(9, tag=SCHALTTAG))
        self.assertEqual(tage_pruefen(self.db), [SCHALTTAG.isoformat()])
        self.assertEqual(tage_zutun(self.db, jetzt), [SCHALTTAG.isoformat()])

    def test_feiertag(self):
        jetzt = wand(12, tag=FEIERTAG)
        mit_uhr(self.db, jetzt)
        buchen(self.db, FEIERTAG, 8 * 60, 10 * 60)
        self.db.stempel_setzen("ho", wand(9, tag=FEIERTAG))
        self.assertEqual(tage_pruefen(self.db), [FEIERTAG.isoformat()])
        self.assertEqual(tage_zutun(self.db, jetzt), [FEIERTAG.isoformat()])

    def test_null_minuten_beide_gleich(self):
        """Eintrag 10:00–10:00 mitten in der Uhr: gemessen am Stand vor T7 melden beide den Tag (Punkt auf der Uhr zählt als Schnitt).
        T7 ändert kein Verhalten; ob ein Eintrag ohne Dauer ein Befund sein soll, ist eine eigene Frage."""
        mit_uhr(self.db, wand(12))
        buchen(self.db, TAG, 10 * 60, 10 * 60)
        self.db.stempel_setzen("ho", wand(9))
        self.assertEqual((tage_pruefen(self.db), tage_zutun(self.db, wand(12))), ([TAG.isoformat()], [TAG.isoformat()]))

    def test_beruehren_um_mitternacht_ist_kein_befund(self):
        """Vortag bis 24:00, Uhr seit 00:00: berührt nur."""
        vortag = TAG - timedelta(days=1)
        mit_uhr(self.db, wand(2))
        buchen(self.db, vortag, 22 * 60, 24 * 60)
        self.db.stempel_setzen("ho", wand(0))
        self.assertEqual((tage_pruefen(self.db), tage_zutun(self.db, wand(2))), ([], []))

    def test_ohne_modul_stempel(self):
        """Gemessen am Stand vor T7: Zu tun schweigt ohne Modul Stempeluhr, Daten prüfen meldet den Tag weiter."""
        mit_uhr(self.db, wand(12))
        buchen(self.db, TAG, 8 * 60, 10 * 60)
        self.db.stempel_setzen("ho", wand(9))
        konfig.setzen({"module_aus": ["stempel"]})
        self.addCleanup(konfig.laden, self.db)
        self.assertEqual(tage_zutun(self.db, wand(12)), [])
        self.assertEqual(tage_pruefen(self.db), [TAG.isoformat()])


# ---- 27d: ein Zuhörer für visibilitychange ----

class SichtbarkeitZiel(unittest.TestCase):
    """Ziel Abläufe 27d: genau ein visibilitychange-Zuhörer in der ganzen Oberfläche, in grundlage.js (Dispatcher)."""

    def test_genau_einer_in_grundlage(self):
        fundstellen = [(name, len(SICHTBAR.findall(webtext.lesen(name)))) for name in webtext.skripte()]
        fundstellen = [(n, z) for n, z in fundstellen if z]
        self.assertEqual(fundstellen, [("grundlage.js", 1)])


class SichtbarkeitWaechter(unittest.TestCase):
    """Alle bisherigen Aufgaben beim Zurückkommen bleiben angemeldet; die drei aus anlauf.js in ihrer Reihenfolge (nur Quelltext, nicht zur Laufzeit)."""
    AUFGABEN = ("stempelZurueck", "lokalesNetzPruefen", "updateErlaubnisPruefen")

    def _ohne_kommentar_und_definition(self) -> str:
        """Gesamtskript ohne //-Kommentare und Funktionsköpfe, damit nur Aufrufe zählen."""
        text = re.sub(r"(?m)(?<![:\"'])//.*$", "", webtext.lesen(webtext.GESAMT_SKRIPT))
        return re.sub(r"(?:async\s+)?function\s+\w+\s*\(", "", text)

    def test_aufgaben_angemeldet(self):
        text = self._ohne_kommentar_und_definition()
        for name in (*self.AUFGABEN, "quoteAmpelLaufend", "beimZurueckkommen", "githubSync", "versionPruefen", "netzSync"):
            with self.subTest(name=name):
                self.assertRegex(text, rf"\b{name}\b")

    def test_reihenfolge_aus_anlauf(self):
        text = self._ohne_kommentar_und_definition()
        stellen = [text.find(n) for n in self.AUFGABEN]
        self.assertNotIn(-1, stellen)
        self.assertEqual(stellen, sorted(stellen))


if __name__ == "__main__":
    unittest.main()
