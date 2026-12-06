# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging 30.11.2026, Restliste (Entscheidungen des Entwicklers): Grund „Zählt nicht“ = Auswahltext der Abschnitts-Art, Exporte ohne
Aufforderung, Regelwechsel gegen bestehende Abschnitte (Weg 1) und Zu tun, toter CSS-Rest und Rand-Kontrast. Alle Werte sind erfunden."""
import json
import os
import re
import shutil
import sys
import unittest
from datetime import date
from unittest import mock

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HIER))
from ausgabe import dokument                                                # noqa: E402
from daten import konfig                                                    # noqa: E402
from kern import regeln, zutun                                              # noqa: E402
from kern.regeln import Abschnitt                                           # noqa: E402
from routen import routen_einstellungen as rein                             # noqa: E402
from tests.test_akzentfarben import (AKZENTE, SCHRIFT_DUNKEL, SCHRIFT_DUNKEL_AB, farbmix, knopf_farbe,  # noqa: E402
                                   kontrast, leuchtdichte)
from tests.vorlage import frisch                                            # noqa: E402

WEB = os.path.join(HIER, "..", "app", "web")
MONTAG = date(2027, 4, 12)
TEILZEIT_NULL = "Teilzeit (0 Std.)"
# Runde 2 (Entscheidung des Entwicklers): Auswahltext und „0 Std.“, wenn er es nicht schon nennt; in einer Klammer als „, 0 Std.“
NAME_NULL = {"normal": TEILZEIT_NULL, "teilzeit": TEILZEIT_NULL, "elternzeit": "Elternzeit (0 Std.)", "elternteilzeit": "Elternteilzeit (0 Std.)",
             "altersteilzeit": "Altersteilzeit (Arbeitsphase, 0 Std.)", "altersteilzeit_frei": "Altersteilzeit (frei, 0 Std.)",
             "pflegezeit": "Pflegezeit / Familienpflegezeit (0 Std.)", "sonderurlaub": "Unbezahlter Urlaub (0 Std.)", "mutterschutz": "Mutterschutz (0 Std.)"}
AUFFORDERUNG = " Bitte ändern oder leeren."


def lesen(*teile) -> str:
    """Inhalt einer Datei unter app/web."""
    with open(os.path.join(WEB, *teile), encoding="utf-8") as f:
        return f.read()


def js_abschnitt_art() -> dict:
    """ABSCHNITT_ART aus einstellungen_arbeitszeit.js (Schlüssel -> Auswahltext)."""
    return dict(re.findall(r'(\w+): "([^"]*)"', re.search(r"const ABSCHNITT_ART = (\{.*?\});", lesen("seiten", "einstellungen_arbeitszeit.js")).group(1)))


class GrundIstAuswahltext(unittest.TestCase):
    """Der Grund im Hinweis ist der Auswahltext der Art aus der Oberfläche; normal und Teilzeit mit 0 Std. heißen „Teilzeit (0 Std.)“."""

    def test_eine_liste_wie_oberflaeche(self):
        self.assertEqual(regeln.ABSCHNITT_ART, js_abschnitt_art())

    def test_grund_je_art(self):
        for art in regeln.ABSCHNITT_ARTEN:
            erwartet = NAME_NULL[art]
            with self.subTest(art=art):
                ab = [Abschnitt(date(2027, 4, 1), date(2027, 6, 30), 0, art, "")]
                self.assertEqual(regeln.ohne_stunden_eintrag(MONTAG, "urlaub", set(), ab), erwartet)

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_oberflaeche_gleiche_funktion(self):
        """ohneStundenName in einstellungen_arbeitszeit.js liefert dieselben Namen wie regeln.ohne_stunden_name."""
        from tests.test_ui_abwesenheit import node
        js = node("seiten/einstellungen_arbeitszeit.js", f"{json.dumps(list(regeln.ABSCHNITT_ARTEN))}.map(ohneStundenName)")
        self.assertEqual(js, [NAME_NULL[a] for a in regeln.ABSCHNITT_ARTEN])

    def test_mit_stunden_kein_grund(self):
        ab = [Abschnitt(date(2027, 4, 1), date(2027, 6, 30), 20, "teilzeit", "")]
        self.assertEqual(regeln.ohne_stunden_eintrag(MONTAG, "urlaub", set(), ab), "")


class ExportOhneAufforderung(unittest.TestCase):
    """Exporte (CSV-Spalte hinweis, Monatsnachweis) tragen nur „Zählt nicht: <Art>.“; die Oberfläche behält den ganzen Satz."""

    def test_satzteil(self):
        self.assertEqual(dokument.zaehlt_nicht({"ohne_stunden_urlaub": "Elternzeit (0 Std.)", "kein_werktag": False}), "Zählt nicht: Elternzeit (0 Std.).")
        self.assertEqual(dokument.HINWEIS_KEIN_WERKTAG, "Zählt nicht: kein Werktag.")

    def test_oberflaeche_nutzt_denselben_satzteil(self):
        js = lesen("bausteine", "tagblatt.js")
        satz = re.search(r"const zaehltNichtSatz = grund => `([^`]*)`;", js).group(1)
        self.assertEqual(satz.replace("${grund}", "{}"), dokument.HINWEIS_ZAEHLT_NICHT)
        self.assertIn("const zaehltNichtHinweis = grund => `${zaehltNichtSatz(grund)}" + AUFFORDERUNG + "`;", js)

    def test_monatsnachweis_anmerkung(self):
        z = {"feiertag": "", "frei": False, "art": "urlaub", "kein_werktag": False, "ohne_stunden_urlaub": "Elternzeit (0 Std.)", "notiz": ""}
        self.assertEqual(dokument._anmerkung(z), "Erholungsurlaub · Zählt nicht: Elternzeit (0 Std.).")


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class SeiteTagGanzerSatz(unittest.TestCase):
    """Die Seite Tag zeigt den Grund aus der Oberfläche mit der Aufforderung."""

    def setUp(self):
        """Öffnet einen eigenen Einstellungsstand und legt eine frische Testdatenbank an."""
        self._stand = konfig.eigener_stand()
        self._stand.__enter__()
        self.db = frisch()

    def tearDown(self):
        """Schließt den eigenen Einstellungsstand."""
        self._stand.__exit__(None, None, None)

    def test_teilzeit_null(self):
        from tests.test_gegen_tagleer_2911 import tag_seite
        self.db.tag_setzen(date(2026, 11, 16), 0, 0, "urlaub", "")
        self.db.abschnitt_speichern(Abschnitt(date(2026, 11, 1), date(2026, 11, 30), 0, "teilzeit", ""))
        self.assertIn(f"Zählt nicht: {TEILZEIT_NULL}.{AUFFORDERUNG}", tag_seite(self.db, "2026-11-16")["seite"])


class RegelwechselGegenAbschnitte(unittest.TestCase):
    """Ein Abschnitt nur mit Wochenstunden (Weg 1) nutzt die Arbeitstage der Regeln. Eine neue Regel, die ihn über 24:00 je Arbeitstag brächte,
    wird abgelehnt (Meldung nennt den Abschnitt, beginnt mit „Arbeitstage“); nichts wird geändert. Abschnitte mit eigenen Tagen und 0 Std. stört das nicht."""

    def setUp(self):
        """Öffnet einen eigenen Einstellungsstand, legt eine frische Testdatenbank an und setzt 20 Wochenstunden."""
        self._stand = konfig.eigener_stand()
        self._stand.__enter__()
        self.db = frisch()
        konfig.aendern({"wochenstunden": 20}, "rueckwirkend")

    def tearDown(self):
        """Schließt den eigenen Einstellungsstand."""
        self._stand.__exit__(None, None, None)

    def _abschnitt(self, von, bis, stunden=30, art="teilzeit", tage=""):
        """Speichert einen Abschnitt über den Weg der Oberfläche."""
        rein.abschnitt_speichern(self.db, {"von": von, "bis": bis, "art": art, "wochenstunden": stunden, "arbeitstage": tage})

    def _nur_montag(self, modus, ab=None):
        """Regel „nur Montag“ (20 Std. passen, 30 Std. des Abschnitts nicht) mit den Abschnitten der Datenbank."""
        konfig.aendern({"arbeitstage": "Mo"}, modus, ab, self.db.abschnitte())

    def test_wechsel_im_abschnitt_abgelehnt(self):
        self._abschnitt("2027-01-01", "2027-06-30")
        with self.assertRaisesRegex(konfig.KonfigFehler, r"^Arbeitstage: .*01\.01\.2027 bis 30\.06\.2027"):
            self._nur_montag("ab_datum", "2027-03-01")
        self.assertEqual(konfig.fuer(date(2027, 3, 1))["arbeitstage"], "Mo,Di,Mi,Do,Fr")

    def test_wechsel_am_bis_abgelehnt_am_tag_danach_erlaubt(self):
        self._abschnitt("2027-01-01", "2027-06-30")
        with self.assertRaises(konfig.KonfigFehler):
            self._nur_montag("ab_datum", "2027-06-30")
        self._nur_montag("ab_datum", "2027-07-01")
        self.assertEqual(konfig.fuer(date(2027, 7, 1))["arbeitstage"], "Mo")

    def test_jahreswechsel_und_schalttag(self):
        for von, bis, ab in (("2026-12-01", "2027-01-31", "2027-01-01"), ("2028-02-01", "2028-02-29", "2028-02-29")):
            with self.subTest(ab=ab):
                self.db = frisch()
                self._abschnitt(von, bis)
                with self.assertRaises(konfig.KonfigFehler):
                    self._nur_montag("ab_datum", ab)

    def test_rueckwirkend_und_ueberall(self):
        self._abschnitt("2027-01-01", "2027-06-30")
        for modus in ("rueckwirkend", "ueberall"):
            with self.subTest(modus=modus), self.assertRaises(konfig.KonfigFehler):
                self._nur_montag(modus)
        self.assertEqual(konfig.fuer(date(2027, 3, 1))["arbeitstage"], "Mo,Di,Mi,Do,Fr")

    def test_eigene_tage_und_null_stunden_unberuehrt(self):
        self._abschnitt("2027-01-01", "2027-03-31", 40, "teilzeit", "Mo,Di")
        self._abschnitt("2027-04-01", "2027-06-30", 0, "elternzeit")
        self._nur_montag("rueckwirkend")
        self.assertEqual(konfig.fuer(date(2027, 3, 1))["arbeitstage"], "Mo")

    def test_abschnitt_davor_unberuehrt(self):
        self._abschnitt("2027-01-01", "2027-06-30")
        self._nur_montag("ab_datum", "2028-01-01")
        self.assertEqual(konfig.fuer(date(2028, 1, 1))["arbeitstage"], "Mo")

    def test_alter_bestand_sperrt_nichts(self):
        """Ein Abschnitt, der schon vorher über 24:00 lag (alte Sicherung), sperrt das Speichern der Regeln nicht."""
        with mock.patch.object(konfig, "tagessoll_pruefen", lambda *_a: None):
            konfig.aendern({"arbeitstage": "Mo"}, "rueckwirkend")
            self._abschnitt("2027-01-01", "2027-06-30")
        konfig.aendern({"urlaub_tage": 28}, "ab_heute", None, self.db.abschnitte())
        konfig.aendern({"arbeitstage": "Mo,Di"}, "rueckwirkend", None, self.db.abschnitte())
        self.assertEqual(konfig.CFG["arbeitstage"], "Mo,Di")


class LoeschenGegenAbschnitte(RegelwechselGegenAbschnitte):
    """Runde 2: Eine Regel-Version löschen (DELETE /api/konfig/<Datum>, konfig.loeschen) prüft die Abschnitte wie aendern."""

    def test_loeschen_abgelehnt_und_unveraendert(self):
        konfig.aendern({"arbeitstage": "Mo"}, "rueckwirkend")
        konfig.aendern({"arbeitstage": "Mo,Di,Mi,Do,Fr"}, "ab_datum", "2027-01-01")
        self._abschnitt("2027-01-01", "2027-06-30")
        with self.assertRaisesRegex(konfig.KonfigFehler, r"^Arbeitstage: .*01\.01\.2027 bis 30\.06\.2027"):
            konfig.loeschen("2027-01-01", self.db.abschnitte())
        self.assertEqual(konfig.fuer(date(2027, 3, 1))["arbeitstage"], "Mo,Di,Mi,Do,Fr")

    def test_loeschen_ohne_folgen_erlaubt(self):
        konfig.aendern({"urlaub_tage": 28}, "ab_datum", "2027-01-01")
        self._abschnitt("2027-01-01", "2027-06-30")
        konfig.loeschen("2027-01-01", self.db.abschnitte())
        self.assertEqual(konfig.fuer(date(2027, 3, 1))["urlaub_tage"], 30)


class ZuTunPrueftAbschnitte(unittest.TestCase):
    """Zu tun „tagessoll“ meldet auch einen Abschnitt (Weg 1), der heute oder später gilt und über 24:00 je Arbeitstag liegt; ein beendeter nicht."""

    HEUTE = date(2027, 3, 1)

    def setUp(self):
        """Öffnet einen eigenen Einstellungsstand, legt eine frische Testdatenbank an und setzt 20 Wochenstunden nur am Montag."""
        self._stand = konfig.eigener_stand()
        self._stand.__enter__()
        self.db = frisch()
        konfig.aendern({"wochenstunden": 20, "arbeitstage": "Mo"}, "rueckwirkend")

    def tearDown(self):
        """Schließt den eigenen Einstellungsstand."""
        self._stand.__exit__(None, None, None)

    def _eintrag(self):
        """Der Zu-tun-Eintrag „tagessoll“ am Tag HEUTE."""
        return [e for e in zutun.eintraege(self.db, self.HEUTE, {}) if e["id"] == "tagessoll"]

    def _bestand(self, von, bis):
        """Abschnitt mit 30 Std. auf den Arbeitstagen der Regeln (nur Montag), wie aus einer alten Sicherung."""
        self.db.abschnitt_speichern(Abschnitt(date.fromisoformat(von), date.fromisoformat(bis), 30, "teilzeit", ""))

    def test_laufender_abschnitt_gemeldet(self):
        self._bestand("2027-01-01", "2027-06-30")
        e = self._eintrag()
        self.assertEqual(len(e), 1)
        self.assertIn("01.01.2027 bis 30.06.2027", e[0]["text"])

    def test_beendeter_abschnitt_nicht(self):
        self._bestand("2026-01-01", "2026-06-30")
        self.assertEqual(self._eintrag(), [])


class CssRest(unittest.TestCase):
    """Toter Rest `.kz[...].gew` ist weg (Klasse gew gibt es nur auf der Seite Tag, das Raster steht nur auf der Seite Monat);
    der rote Rand alter Tage hat gegen jede Fläche darunter mindestens 3:1 (Hell und Dunkel)."""

    def test_kein_gew_im_monat(self):
        self.assertNotIn(".gew", lesen("seiten", "monat.css"))

    def _token(self, block: str, name: str) -> str:
        """Wert eines Tokens im Block als #rrggbb (#fff wird #ffffff)."""
        wert = re.search(rf"--{name}:#([0-9a-f]{{6}}|[0-9a-f]{{3}})[;}}]", block).group(1)
        return "#" + (wert if len(wert) == 6 else "".join(c * 2 for c in wert))

    def test_rand_kontrast(self):
        css = lesen("grundlage.css")
        hell = css[:css.index("@media screen{:root[data-theme=dark]")]
        dunkel = css[css.index("@media screen{:root[data-theme=dark]"):]
        for name, block in (("hell", hell), ("dunkel", dunkel)):
            rot, karte = self._token(block, "rot-t"), self._token(block, "card-fest")
            flaechen = {"karte": karte, "zeitraum": farbmix(karte, self._token(hell, "acc"), .14)}
            for art in ("c-urlaub", "c-gleit", "c-fam"):                   # Tönung 18 % der Werktag-Arten im Monatsraster
                flaechen[art] = farbmix(karte, self._token(block, art), .18)
            for f, farbe in flaechen.items():
                with self.subTest(modus=name, flaeche=f):
                    self.assertGreaterEqual(kontrast(rot, farbe), 3)

    def test_gewaehlter_alter_tag_rand_in_schriftfarbe(self):
        """Auf der Knopffarbe (gewählter Tag in Urlaub planen) reicht Rot nicht: dort ist der Rand --acc-t (zur Knopffarbe immer 4,5:1)."""
        self.assertIn(".plan-raster button.kein-werktag.gewaehlt{box-shadow:inset 0 0 0 2px var(--acc-t)}", lesen("bausteine", "planblatt.css"))

    def test_knopffarbe_rot_zu_schwach_schriftfarbe_reicht(self):
        """Gemessen je Akzent: Rot (--rot-t hell und dunkel) erreicht auf --acc-k nicht durchweg 3:1, --acc-t (Schrift auf dem Knopf) immer."""
        css = lesen("grundlage.css")
        rot = set(re.findall(r"--rot-t:(#[0-9a-f]{6})", css))
        rot_min = min(kontrast(r, knopf_farbe(c)) for r in rot for c in AKZENTE.values())
        self.assertLess(rot_min, 3)
        for name, c in AKZENTE.items():
            schrift = SCHRIFT_DUNKEL if leuchtdichte(c) > SCHRIFT_DUNKEL_AB else "#ffffff"
            with self.subTest(akzent=name):
                self.assertGreaterEqual(kontrast(schrift, knopf_farbe(c)), 3)


if __name__ == "__main__":
    unittest.main()
