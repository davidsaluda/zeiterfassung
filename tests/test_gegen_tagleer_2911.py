# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zum Auftrag 29.11.2026, Team tagleer (P1, P5, P7, P8, P9), unabhängig vom Bau geschrieben.

Die Seiten Tag, Woche und Monat werden ganz gezeichnet: echte Antworten von bericht.woche/bericht.monat aus einer frischen Datenbank
(Regeln ab Werk, 40 Std./5 Tage), dazu alle Skripte im Ersatz-DOM aus test_gegen_taglive mit fester Uhrzeit. Geprüft wird, was man sieht
(Leerkarte, Satz „noch nichts eingetragen“, Knopf und für welchen Tag er öffnet), nicht wie der Bau es macht.

Feste Tage (nur erfundene Werte): heute Mo 23.11.2026 (KW 48). KW 45 = 02.–08.11.2026. Jahreswechsel: Fr 01.01.2027 liegt in KW 53/2026
(28.12.2026–03.01.2027), Neujahr ist Feiertag. Schaltjahr: Di 29.02.2028 (KW 9/2028). Über Mitternacht: Di 17.11.2026 22:30 bis Mi 00:40
zählt auf Dienstag (Tag des Beginns), Mittwoch bleibt leer."""
import json
import os
import re
import shutil
import sys
import unittest
from datetime import datetime

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import block, lesen  # noqa: E402
from tests.vorlage import frisch  # noqa: E402
from tests.test_gegen_taglive import oberflaeche, uhr, KEINE_UHR  # noqa: E402  (nur Hilfsfunktionen)
from daten import konfig, stempel  # noqa: E402
from kern import bericht  # noqa: E402
from routen.routen_zeiten import tag_speichern  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
HEUTE = "2026-11-23"
FEST = "2026-11-23T10:00:00"
JETZT = datetime(2026, 11, 23, 10, 0)
LEER_SATZ = "noch nichts eingetragen"
KNOPF_HEUTE, KNOPF_TAG = "Heute eintragen", "Für diesen Tag eintragen"
ROUTE = lambda db, antwort: json.loads(json.dumps(stempel.mit_eintraegen(db, antwort, "hhmm")))  # noqa: E731  wie hinter /api/woche, /api/monat


def verlauf(jahr: int) -> dict:
    """Leerer Gleitzeit-Verlauf eines Jahres (GET /gleitzeit/verlauf/<jahr>)."""
    return {"jahr": jahr, "punkte": [], "plus_min": 0, "minus_min": 0}


def leere_db():
    """Frische Datenbank mit Regeln ab Werk, ohne einen Tag."""
    konfig.zuruecksetzen()
    return frisch()


def kw_von(datum: str) -> tuple:
    """(KW-Jahr, KW) nach ISO 8601."""
    j, k, _ = datetime.fromisoformat(datum).isocalendar()
    return j, k


AUSWERTEN = r"""
  const inh = BODY.querySelector("#inhalt");
  const leer = [...BODY.querySelectorAll("#inhalt .zeit-leer")];
  const knoepfe = [...BODY.querySelectorAll("#inhalt button")].map(b => ({text: text(b), klick: b.attrs["data-klick"] || "", arg: b.attrs["data-arg"] || ""}));
  const zeilen = {}; for (const e of BODY.querySelectorAll("#inhalt .tag[data-d]")) (zeilen[e.attrs["data-d"]] ||= []).push(text(e));
  return {seite: text(inh), leerkarten: leer.map(text), knoepfe, zeilen};
"""


def zeichnen(seite: str, hash_: str, antworten: dict, fest: str = FEST, uhr_: dict = None) -> dict:
    """Zeichnet seiteTag/seiteWoche/seiteMonat; liefert Seitentext, Leerkarten, Knöpfe (Text, Aktion, Argument) und Tageszeilen je Datum."""
    uhr_ = uhr_ or KEINE_UHR
    return oberflaeche(f"""globalThis.getComputedStyle = () => __leer(); globalThis.scrollY = 0; globalThis.innerHeight = 800;
      await seiteZeichnen({seite}); {AUSWERTEN}""", fest, hash_, uhr_, {**antworten, "GET /stempel": uhr_})


def woche_seite(db, datum: str, jetzt: datetime = JETZT, fest: str = FEST, uhr_: dict = None) -> dict:
    """Seite Woche mit der Woche von datum, wie GET /api/woche sie zum Zeitpunkt jetzt liefert."""
    j, k = kw_von(datum)
    w = ROUTE(db, bericht.woche(db, j, k, "hhmm", jetzt=jetzt))
    return zeichnen("seiteWoche", f"#/woche/{j}/{k}", {f"GET /woche/{j}/{k}": w, f"GET /gleitzeit/verlauf/{j}": verlauf(j),
                                                       f"GET /gleitzeit/verlauf/{datum[:4]}": verlauf(int(datum[:4]))}, fest, uhr_)


def tag_seite(db, datum: str, jetzt: datetime = JETZT, fest: str = FEST, uhr_: dict = None) -> dict:
    """Seite Tag für datum (Werte aus GET /api/woche seiner Woche)."""
    j, k = kw_von(datum)
    w = ROUTE(db, bericht.woche(db, j, k, "hhmm", jetzt=jetzt))
    return zeichnen("seiteTag", f"#/tag/{datum}", {f"GET /woche/{j}/{k}": w, f"GET /gleitzeit/verlauf/{j}": verlauf(j),
                                                   f"GET /gleitzeit/verlauf/{datum[:4]}": verlauf(int(datum[:4]))}, fest, uhr_)


def monat_seite(db, jahr: int, monat: int, fest: str = FEST) -> dict:
    """Seite Monat jahr/monat (Werte aus GET /api/monat)."""
    m = ROUTE(db, bericht.monat(db, jahr, monat, "hhmm"))
    return zeichnen("seiteMonat", f"#/monat/{jahr}/{monat}", {f"GET /monat/{jahr}/{monat}": m, f"GET /gleitzeit/verlauf/{jahr}": verlauf(jahr)}, fest)


def knopf(r: dict, text_: str) -> list:
    """Alle Knöpfe der Seite mit genau diesem Text."""
    return [k for k in r["knoepfe"] if k["text"] == text_]


def arg(k: dict) -> list:
    """Argumente eines Knopfs (data-arg ist JSON)."""
    return json.loads(k["arg"]) if k["arg"] else []


# ---- P8 Seite Tag ------------------------------------------------------------------------------------------------------------------
@MIT_NODE
class TagLeer(unittest.TestCase):
    """P8: Ein leerer Tag zeigt „Für diesen Tag eintragen“ (heute „Heute eintragen“), der Knopf öffnet genau diesen Tag."""

    @classmethod
    def setUpClass(cls):
        """Legt eine leere Datenbank für alle Tests an."""
        cls.db = leere_db()

    @classmethod
    def tearDownClass(cls):
        """Setzt die Voreinstellungen zurück."""
        konfig.zuruecksetzen()

    def leerkarte(self, r: dict, text_: str, datum: str):
        """Genau eine Leerkarte mit genau einem Knopf text_, der den Eintrag für datum öffnet."""
        self.assertEqual(len(r["leerkarten"]), 1, r["seite"])
        self.assertIn(text_, r["leerkarten"][0])
        k = knopf(r, text_)
        self.assertEqual(len(k), 1, r["knoepfe"])
        self.assertIn(datum, arg(k[0]), k[0])
        self.assertNotEqual(k[0]["klick"], "heuteEintragen", "der Knopf darf nicht immer heute öffnen")

    def test_heute_heisst_heute_eintragen(self):
        r = tag_seite(self.db, HEUTE)
        self.leerkarte(r, KNOPF_HEUTE, HEUTE)
        self.assertNotIn(KNOPF_TAG, r["seite"])

    def test_gestern_rueckwirkend(self):
        r = tag_seite(self.db, "2026-11-20")
        self.leerkarte(r, KNOPF_TAG, "2026-11-20")
        self.assertEqual(knopf(r, KNOPF_HEUTE), [])

    def test_morgen_vorab(self):
        r = tag_seite(self.db, "2026-11-24")
        self.leerkarte(r, KNOPF_TAG, "2026-11-24")

    def test_vorab_im_neuen_jahr(self):
        r = tag_seite(self.db, "2027-01-04")
        self.leerkarte(r, KNOPF_TAG, "2027-01-04")

    def test_schalttag(self):
        r = tag_seite(self.db, "2028-02-29")
        self.leerkarte(r, KNOPF_TAG, "2028-02-29")

    def test_heute_am_jahreswechsel(self):
        # heute ist Do 31.12.2026: der 31.12. heißt „Heute eintragen“, der 01.01.2027 (neues Jahr, gleiche KW 53) „Für diesen Tag eintragen“
        fest, jetzt = "2026-12-31T10:00:00", datetime(2026, 12, 31, 10, 0)
        self.leerkarte(tag_seite(self.db, "2026-12-31", jetzt, fest), KNOPF_HEUTE, "2026-12-31")
        r = tag_seite(self.db, "2027-01-01", jetzt, fest)
        self.assertEqual(knopf(r, KNOPF_HEUTE), [], r["seite"])


@MIT_NODE
class TagMitEintrag(unittest.TestCase):
    """Ein Tag mit Eintrag (auch nur Art oder Anmerkung, auch über Mitternacht) hat keine Leerkarte; der Folgetag nach Mitternacht bleibt leer."""

    @classmethod
    def setUpClass(cls):
        """Legt eine Datenbank mit Tagen an, die nur Stunden, nur eine Art, nur eine Anmerkung oder Stempeln über Mitternacht tragen."""
        cls.db = leere_db()
        tag_speichern(cls.db, {"datum": "2026-11-16", "art": "", "ho": "04:00", "dst": ""}, jetzt=JETZT)
        tag_speichern(cls.db, {"datum": "2026-11-19", "art": "urlaub", "ho": "", "dst": ""}, jetzt=JETZT)
        tag_speichern(cls.db, {"datum": "2026-11-20", "art": "", "ho": "", "dst": "", "notiz": "Arzt"}, jetzt=JETZT)
        konfig.setzen({"stempel_mitternacht": True})   # über Mitternacht nur mit der Regel (ab Werk aus)
        stempel.start(cls.db, "ho", datetime(2026, 11, 17, 22, 30))
        stempel.stop(cls.db, datetime(2026, 11, 18, 0, 40), pause_min=0)

    @classmethod
    def tearDownClass(cls):
        """Setzt die Voreinstellungen zurück."""
        konfig.zuruecksetzen()

    def test_keine_leerkarte(self):
        for d in ("2026-11-16", "2026-11-17", "2026-11-19", "2026-11-20"):
            r = tag_seite(self.db, d)
            self.assertEqual(r["leerkarten"], [], d)
            self.assertNotIn(KNOPF_TAG, r["seite"], d)

    def test_tag_nach_mitternacht_bleibt_leer(self):
        r = tag_seite(self.db, "2026-11-18")
        self.assertEqual(len(r["leerkarten"]), 1, r["seite"])
        self.assertIn("2026-11-18", arg(knopf(r, KNOPF_TAG)[0]))

    def test_neuer_eintrag_fuer_den_tag(self):
        # P5: der Knopf heißt „+ neuer Eintrag“ und gehört zu genau dem gezeigten Tag
        r = tag_seite(self.db, "2026-11-16")
        k = knopf(r, "+ neuer Eintrag")
        self.assertEqual(len(k), 1, r["knoepfe"])
        self.assertIn("2026-11-16", arg(k[0]))
        self.assertEqual(knopf(r, "+ Eintrag"), [])


@MIT_NODE
class TagLaufendeUhr(unittest.TestCase):
    """Die laufende Stempeluhr: seit heute ist der heutige Tag nicht leer."""

    def test_uhr_seit_heute(self):
        db = leere_db()
        r = tag_seite(db, HEUTE, uhr_=uhr(HEUTE, "08:00", 7200))
        self.assertEqual(r["leerkarten"], [], r["seite"])
        self.assertEqual(knopf(r, KNOPF_HEUTE), [])
        konfig.zuruecksetzen()

    def test_uhr_seit_heute_anderer_tag_bleibt_leer(self):
        db = leere_db()
        r = tag_seite(db, "2026-11-20", uhr_=uhr(HEUTE, "08:00", 7200))
        self.assertEqual(len(r["leerkarten"]), 1, r["seite"])
        konfig.zuruecksetzen()


# ---- P7 Seite Woche ----------------------------------------------------------------------------------------------------------------
@MIT_NODE
class WocheLeer(unittest.TestCase):
    """P7: Leerkarte und „noch nichts eingetragen“ nur in der laufenden Woche; andere Wochen ohne Satz, Tage bleiben als Zeilen da."""

    @classmethod
    def setUpClass(cls):
        """Legt eine leere Datenbank für alle Tests an."""
        cls.db = leere_db()

    @classmethod
    def tearDownClass(cls):
        """Setzt die Voreinstellungen zurück."""
        konfig.zuruecksetzen()

    def ohne_hinweis(self, r: dict):
        """Prüft, dass die gerenderte Woche weder Leerkarte noch Leer-Satz noch Knöpfe zum Eintragen zeigt."""
        self.assertEqual(r["leerkarten"], [], r["seite"])
        self.assertNotIn(LEER_SATZ, r["seite"])
        self.assertNotIn(KNOPF_HEUTE, r["seite"])
        self.assertNotIn(KNOPF_TAG, r["seite"])

    def test_laufende_woche(self):
        r = woche_seite(self.db, HEUTE)
        self.assertEqual(len(r["leerkarten"]), 1, r["seite"])
        k = knopf(r, KNOPF_HEUTE)
        self.assertEqual(len(k), 1, r["knoepfe"])
        self.assertIn(HEUTE, arg(k[0]))
        self.assertIn(LEER_SATZ, " ".join(r["zeilen"][HEUTE]))

    def test_vergangene_woche(self):
        r = woche_seite(self.db, "2026-11-02")
        self.ohne_hinweis(r)
        self.assertEqual(sorted(r["zeilen"]), [f"2026-11-0{i}" for i in range(2, 8)])   # alle Werktage bleiben, erkennbar ohne Zeit; Sa und So leer als eine Zeile (D19, ab Samstag)

    def test_vorwoche(self):
        self.ohne_hinweis(woche_seite(self.db, "2026-11-16"))

    def test_kuenftige_woche(self):
        self.ohne_hinweis(woche_seite(self.db, "2026-11-30"))

    def test_gleiche_kw_im_vorjahr(self):
        # KW 48/2025 hat dieselbe Nummer wie die laufende KW 48/2026
        self.ohne_hinweis(woche_seite(self.db, "2025-11-24"))

    def test_jahreswechsel_kw53(self):
        # heute Fr 01.01.2027 (Neujahr, KW 53/2026): Montag 28.12.2026 aus dem alten Jahr ist laufende Woche
        fest, jetzt = "2027-01-01T10:00:00", datetime(2027, 1, 1, 10, 0)
        r = woche_seite(self.db, "2027-01-01", jetzt, fest)
        self.assertEqual(len(r["leerkarten"]), 1, r["seite"])
        self.assertIn(LEER_SATZ, " ".join(r["zeilen"]["2026-12-28"]))
        self.assertNotIn(LEER_SATZ, " ".join(r["zeilen"]["2027-01-01"]))   # Feiertag: kein Soll, kein Satz
        self.ohne_hinweis(woche_seite(self.db, "2026-12-21", jetzt, fest))   # KW 52/2026 ist schon vorbei

    def test_schaltjahr(self):
        fest, jetzt = "2028-02-29T10:00:00", datetime(2028, 2, 29, 10, 0)
        r = woche_seite(self.db, "2028-02-29", jetzt, fest)
        self.assertIn(LEER_SATZ, " ".join(r["zeilen"]["2028-02-28"]))
        self.ohne_hinweis(woche_seite(self.db, "2028-02-27", jetzt, fest))   # Sonntag davor: KW 8

    def test_laufende_woche_mit_eintrag_ohne_leerkarte(self):
        db = leere_db()
        tag_speichern(db, {"datum": "2026-11-24", "art": "urlaub", "ho": "", "dst": ""}, jetzt=JETZT)   # vorab geplant reicht
        r = woche_seite(db, HEUTE)
        self.assertEqual(r["leerkarten"], [], r["seite"])
        self.assertIn(LEER_SATZ, " ".join(r["zeilen"][HEUTE]))              # der leere heutige Tag behält seinen Satz

    def test_laufende_uhr_seit_heute(self):
        # die seit heute laufende Stempeluhr zählt als Eintrag: keine Leerkarte auf der laufenden Woche
        r = woche_seite(leere_db(), HEUTE, uhr_=uhr(HEUTE, "08:00", 7200))
        self.assertEqual(r["leerkarten"], [], r["seite"])
        konfig.zuruecksetzen()

    def test_teilzeit_tag_ohne_soll(self):
        # 4-Tage-Woche: Freitag hat kein Soll und damit keinen Satz, auch in der laufenden Woche
        db = leere_db()
        konfig.setzen({"wochenstunden": 32, "arbeitstage": "Mo,Di,Mi,Do"})
        try:
            r = woche_seite(db, "2026-11-27", datetime(2026, 11, 27, 10, 0), "2026-11-27T10:00:00")
            self.assertIn(LEER_SATZ, " ".join(r["zeilen"]["2026-11-23"]))
            self.assertNotIn(LEER_SATZ, " ".join(r["zeilen"]["2026-11-27"]))
        finally:
            konfig.zuruecksetzen()


@MIT_NODE
class TagZeileNurLaufendeWoche(unittest.TestCase):
    """P7 auf der Seite Tag: die Tageszeile nennt „noch nichts eingetragen“ nur in der laufenden Woche."""

    @classmethod
    def setUpClass(cls):
        """Legt eine leere Datenbank für alle Tests an."""
        cls.db = leere_db()

    def test_laufende_woche(self):
        # Auftrag 29.11. sichtfix: am leeren Tag sagt es die Leerkarte; die Zeile darunter wiederholt den Satz nicht mehr (stand sonst doppelt da)
        r = tag_seite(self.db, "2026-11-23")
        self.assertEqual(len(r["leerkarten"]), 1, r["seite"])
        self.assertNotIn(LEER_SATZ, " ".join(r["zeilen"].get("2026-11-23", [])))   # D18 (Plan 09.12.2026): ohne Eintrag gar keine Tageszeile

    def test_vorwoche(self):
        self.assertNotIn(LEER_SATZ, " ".join(tag_seite(self.db, "2026-11-20")["zeilen"].get("2026-11-20", [])))


# ---- P9 Seite Monat ----------------------------------------------------------------------------------------------------------------
@MIT_NODE
class MonatOhneLeerkarte(unittest.TestCase):
    """P9: Der Monat hat nie eine Leerkarte und keinen Knopf „Heute eintragen“, auch nicht im laufenden Monat."""

    @classmethod
    def setUpClass(cls):
        """Legt eine leere Datenbank für alle Tests an."""
        cls.db = leere_db()

    @classmethod
    def tearDownClass(cls):
        """Setzt die Voreinstellungen zurück."""
        konfig.zuruecksetzen()

    def pruefen(self, r: dict):
        """Prüft, dass der gerenderte Monat weder Leerkarte noch Leer-Satz noch einen Knopf zum Eintragen zeigt."""
        self.assertEqual(r["leerkarten"], [], r["seite"])
        self.assertNotIn("Noch nichts eingetragen", r["seite"])
        self.assertEqual(knopf(r, KNOPF_HEUTE), [])
        self.assertEqual(knopf(r, KNOPF_TAG), [])
        self.assertFalse([k for k in r["knoepfe"] if k["klick"] == "heuteEintragen"], r["knoepfe"])

    def test_maerz_2027_leer(self):
        r = monat_seite(self.db, 2027, 3)
        self.pruefen(r)
        self.assertTrue(r["zeilen"], "der Kalender fehlt")

    def test_laufender_monat_leer(self):
        r = monat_seite(self.db, 2026, 11)
        self.pruefen(r)
        self.assertTrue(knopf(r, "Stempeluhr"), r["knoepfe"])              # die übrige Knopfreihe bleibt

    def test_februar_schaltjahr(self):
        self.pruefen(monat_seite(self.db, 2028, 2))


class AktionHeuteEintragenBleibt(unittest.TestCase):
    """P9: Die Aktion heuteEintragen bleibt für die Übersicht und die Taste N."""

    def test_taste_n(self):
        taste = next(z for z in lesen("anlauf.js").splitlines() if 'e.key === "n"' in z)
        self.assertIn("heuteEintragen()", taste)

    def test_uebersicht(self):
        self.assertIn('kl("heuteEintragen")', lesen("seiten/start.js"))

    def test_als_aktion_registriert(self):
        aktionen = block(lesen("anlauf.js"), "const AKTIONEN = {")
        for a in ("heuteEintragen", "eintragNeu", "tagBearbeiten"):
            self.assertRegex(aktionen, rf"\b{a}\b", a)


# ---- P5 Formular -------------------------------------------------------------------------------------------------------------------
@MIT_NODE
class NeuerEintragFormular(unittest.TestCase):
    """P5: „+ neuer Eintrag“ öffnet dasselbe Formular wie „Bearbeiten“ (gleiche Felder und Knöpfe), mit einem leeren Block dazu."""

    # Das Ersatz-DOM kann das Formular nicht bedienen (Felder, Klicks); verglichen wird darum das HTML, das beide Wege an blatt() übergeben.
    FORMULAR = r"""
      globalThis.getComputedStyle = () => __leer(); globalThis.scrollY = 0; globalThis.innerHeight = 800;
      const GEFANGEN = []; blatt = h => { GEFANGEN.push(h); throw new Error("__blatt__"); };
      const fang = async f => { const n = GEFANGEN.length; try { await f(); } catch (e) { if (e.message !== "__blatt__") throw e; } return GEFANGEN.length > n ? GEFANGEN.at(-1) : null; };
      document.body.setAttribute("data-seite", "tag"); await seiteZeichnen(seiteTag); baue('<div id="tag-daneben"></div>', BODY);   // die Spalte steht in index.html immer da (zeitVerwerfenOk)
      const bearbeiten = await fang(() => tagBearbeiten(__D__));
      const neu = await fang(() => eintragNeu(__D__));
      return {bearbeiten, neu};
    """

    def formulare(self, db, d: str) -> dict:
        """Öffnet auf der Seite Tag beide Formulare für den Tag d und liefert ihre Felder und Knöpfe."""
        j, k = kw_von(d)
        w = ROUTE(db, bericht.woche(db, j, k, "hhmm", jetzt=JETZT))
        return oberflaeche(self.FORMULAR.replace("__D__", json.dumps(d)), FEST, f"#/tag/{d}", KEINE_UHR,
                           {f"GET /woche/{j}/{k}": w, f"GET /gleitzeit/verlauf/{j}": verlauf(j), "GET /stempel": KEINE_UHR})

    def pruefen(self, r: dict):
        """Beide Wege öffnen ein Formular, und es ist dasselbe (Titel, Felder, Anordnung, Knöpfe)."""
        self.assertIsNotNone(r["bearbeiten"], "„Bearbeiten“ öffnet kein Formular")
        self.assertIsNotNone(r["neu"], "„+ neuer Eintrag“ öffnet kein Formular")
        self.assertEqual(r["neu"], r["bearbeiten"])
        self.assertIn('id="e-einzel"', r["neu"])
        self.assertNotIn("Neuer Eintrag", r["neu"])

    def test_tag_mit_zeit(self):
        db = leere_db()
        tag_speichern(db, {"datum": "2026-11-20", "art": "", "notiz": "", "ho": "", "dst": "04:00", "kommen": "08:00", "gehen": "12:00", "pause": "", "ort": "dst"}, jetzt=JETZT)
        r = self.formulare(db, "2026-11-20")
        konfig.zuruecksetzen()
        self.pruefen(r)

    def test_leerer_tag(self):
        r = self.formulare(leere_db(), "2026-11-20")
        konfig.zuruecksetzen()
        self.pruefen(r)

    def test_vorab_im_schaltjahr(self):
        r = self.formulare(leere_db(), "2028-02-29")
        konfig.zuruecksetzen()
        self.pruefen(r)
        self.assertIn("29.02", r["neu"].replace("29.2.", "29.02"))

    def test_leerer_block_kommt_dazu(self):
        # nach dem Formular legt „neu“ an einem Tag mit Zeit einen leeren Block an (wie „+ Block“); das Ersatz-DOM kann nicht klicken, darum am Quelltext
        f = block(lesen("bausteine/tagblatt.js"), "async function tagBearbeiten(")
        self.assertRegex(f, r"if \(neu && [^)]*\)[^\n]*#e-plus[^\n]*click\(\)")


class KeinZweitesBlatt(unittest.TestCase):
    """P5: Das eigene Blatt „Neuer Eintrag“ gibt es nicht mehr, nirgends im Code der Oberfläche."""

    def test_kein_titel_neuer_eintrag(self):
        for datei in ("bausteine/tagblatt.js", "seiten/tag.js"):
            self.assertNotIn("Neuer Eintrag ·", lesen(datei), datei)
            self.assertNotIn('data-eintrag="-1"', lesen(datei), datei)


# ---- P1 Abstand ----------------------------------------------------------------------------------------------------------------------
class AbstandUnterKnoepfen(unittest.TestCase):
    """P1: Unter den Knöpfen der Seite Tag derselbe Abstand wie zwischen Karten, mit dem Token der Abstände (keine erfundene Zahl).
    Die Knöpfe gibt es nur im Handy-Design (am Rechner steht das Formular daneben); dort gilt für jede Karte
    body[data-design] .card{margin:0 0 var(--karte-luecke)} mit body[data-design=handy]{--karte-luecke:var(--a-4)}, nicht die 14 px der
    Grundregel .card ohne Design."""

    @staticmethod
    def css() -> str:
        """Liefert alle Stile der Oberfläche als einen Text."""
        teile = []
        for wurzel, _, dateien in os.walk(os.path.join(HIER, "..", "app", "web")):
            for n in sorted(dateien):
                if n.endswith(".css"):
                    with open(os.path.join(wurzel, n), encoding="utf-8") as f:
                        teile.append(f.read())
        return "\n".join(teile)

    @staticmethod
    def aufloesen(wert: str, css: str) -> str:
        """Löst var(--x) über die Handy-Werte und :root auf (Handy zuerst), bis eine Zahl bleibt."""
        for _ in range(5):
            m = re.fullmatch(r"var\((--[\w-]+)\)", wert.strip())
            if not m:
                return wert.strip()
            name = re.escape(m.group(1))
            treffer = re.search(r"body\[data-design=handy\]\{[^}]*" + name + r":([^;}]+)", css) or re.search(name + r":([^;}]+)", css)
            wert = treffer.group(1)
        return wert.strip()

    def test_wie_karte_im_handy_design(self):
        css = self.css()
        karte = re.search(r"body\[data-design\] \.card\{[^}]*margin:0 0 ([^;}]+)", css).group(1)
        knoepfe = re.findall(r"#tag-knoepfe\{[^}]*margin-bottom:([^;}]+)", css)
        self.assertTrue(knoepfe, "keine Regel für #tag-knoepfe")
        self.assertEqual(self.aufloesen(knoepfe[-1], css), self.aufloesen(karte, css),
                         f"#tag-knoepfe hat unten {knoepfe[-1]}, eine Karte im Handy-Design {karte}")

    def test_token_statt_zahl(self):
        # Auftrag P1: „Token/Klasse der Abstände nutzen, keine Zahl erfinden“
        for wert in re.findall(r"#tag-knoepfe\{[^}]*margin-bottom:([^;}]+)", self.css()):
            self.assertRegex(wert.strip(), r"^var\(--", wert)

    def test_designpruefung_misst_wirklich(self):
        # Zustand tag/gleitzeit-verlauf-abstand: die Prüfung des Abstands darf nicht hinter einem Kommentar stehen
        tag = lesen(os.path.join("..", "..", "werkzeuge", "pruefen", "zustaende", "tag.mjs"))
        zustand = tag[tag.index('["tag/gleitzeit-verlauf-abstand"'):]
        zustand = zustand[:zustand.index("}],") if "}]," in zustand else len(zustand)]
        ohne_kommentar = "\n".join(z.split("//")[0] for z in zustand.splitlines())
        self.assertIn("throw new Error(\"Abstand", ohne_kommentar)

    def test_css_geladen(self):
        # die Regel steht in gleitzeit_verlauf.css: die Datei muss in jeder Fassung eingebunden sein
        self.assertIn("gleitzeit_verlauf.css", lesen("index.html"))


class DesignZustaende(unittest.TestCase):
    """Die sechs Zustände aus dem Auftrag stehen in der Design-Prüfung; „tag/eintrag-neu“ (eigenes Blatt) ist weg."""

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_liste(self):
        import subprocess
        aus = subprocess.run([shutil.which("node"), os.path.join(HIER, "..", "werkzeuge", "pruefen", "pruef_design.mjs"), "--liste"],
                             capture_output=True, text=True, encoding="utf-8")
        z = json.loads(aus.stdout)["zustaende"]
        for name, seite in (("tag-leer-heute", "tag"), ("tag-leer-anderer-tag", "tag"), ("tag-neuer-eintrag", "tag"), ("woche-andere-woche-leer", "woche"),
                            ("monat-leer-zukunft", "monat"), ("tag-gleitzeit-verlauf-abstand", "tag")):
            self.assertEqual(z.get(name), seite, name)
        self.assertNotIn("tag-eintrag-neu", z)


# ---- Hilfe -------------------------------------------------------------------------------------------------------------------------
class HilfeOhneHeuteEintragenAufWocheMonat(unittest.TestCase):
    """Die Hilfe beschreibt „Heute eintragen“ nicht mehr als Knopf auf Woche oder Monat, und nennt „+ Eintrag“ nicht mehr."""

    def test_leerer_tag_in_der_hilfe(self):
        self.assertIn("„Für diesen Tag eintragen“", lesen("seiten/hilfe.js"))

    def test_kein_heute_eintragen_auf_woche_oder_monat(self):
        # Wächter (war schon vorher grün): kein Hilfe-Satz verortet „Heute eintragen“ auf Woche oder Monat
        for satz in re.split(r"(?<=[.;])\s", lesen("seiten/hilfe.js") + "\n" + lesen("darstellung.js")):
            if "Heute eintragen" in satz:
                self.assertNotRegex(satz, r"\b(Woche|Monat)\b", satz[:200])

    def test_alter_knopfname_weg(self):
        self.assertNotIn("„+ Eintrag“", lesen("seiten/hilfe.js"))


if __name__ == "__main__":
    unittest.main()
