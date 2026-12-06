# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging 29.11.2026, brueckenez: Brückentage und Abschnitte ohne Stunden (Elternzeit, Altersteilzeit frei, Unbezahlter Urlaub,
Mutterschutz). Entscheidung des Entwicklers (Runde 2): Ein Vorschlag darf am Rand eines solchen Abschnitts liegen (Ostern direkt nach der
Elternzeit), „X Tage frei“ zählt aber nur Tage außerhalb, der freie Block endet an der Abschnittsgrenze, und kein Tag darin wird vorgeschlagen.
Urlaub und andere Werktag-Arten lehnt das Speichern in allen vier Arten ab, alte Einträge zählen nicht und tragen einen Hinweis.
Grenzfälle: Feiertag im Abschnitt, Grenze am Brückentag, Grenze am Wochenende, Jahreswechsel, Schaltjahr, Teilzeit (normal vorschlagen)."""
import json
import os
import re
import shutil
import tempfile
import unittest
from datetime import date, timedelta

from daten import demo, konfig, sync
from daten.db import Db
from kern import bericht, planung, regeln
from kern import urlaub as ur
from kern.regeln import Abschnitt
from routen import routen_einstellungen as re_einst
from routen import routen_zeiten as rz
from routen.eingabe import Fehler
from tests.vorlage import frisch

HEUTE = date(2026, 11, 26)
WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app", "web")
OHNE_STUNDEN = ("elternzeit", "altersteilzeit_frei", "sonderurlaub", "mutterschutz")
SPERRE = {"elternzeit": "In der Elternzeit wird kein Urlaub gebraucht.",
          "altersteilzeit_frei": "In der Altersteilzeit (frei) wird kein Urlaub gebraucht.",
          "sonderurlaub": "Im unbezahlten Urlaub wird kein Urlaub gebraucht.",
          "mutterschutz": "Im Mutterschutz wird kein Urlaub gebraucht."}
NAME = {art: regeln.ABSCHNITT_ART[art] for art in ("elternzeit", "altersteilzeit_frei", "sonderurlaub", "mutterschutz")}   # Grund = Auswahltext (Restliste 30.11.2026)
MONTAG = date(2027, 4, 12)                    # Montag im Abschnitt April bis Juni 2027
MIT_STUNDEN_AB_WERK = ("normal", "teilzeit", "elternteilzeit", "altersteilzeit", "pflegezeit")   # Arten, die erst mit 0 Std. ohne Stunden sind


def ohne(von: date, bis: date, art: str, stunden: float = 0.0) -> Abschnitt:
    """Abschnitt der Art art (ab Werk 0 Std., keine Arbeitstage)."""
    return Abschnitt(von, bis, stunden, art, "")


class KernRand(unittest.TestCase):
    """ur.brueckentage auf Tagesmustern (F frei, X frei mit Namen, W Arbeitstag, E Abschnitt ohne Stunden)."""

    START = date(2031, 3, 3)

    def kern(self, muster: str) -> list:
        """Vorschläge als (Indizes der Urlaubstage, von, bis)."""
        tage = [self.START + timedelta(days=i) for i in range(len(muster))]
        art = dict(zip(tage, muster))
        r = ur.brueckentage(tage, lambda d: {"W": True, "E": None}.get(art[d], False), {d: "Fest" for d in tage if art[d] == "X"},
                            lambda d: True, lambda d: False)
        return [([(d - self.START).days for d in url], (von - self.START).days, (bis - self.START).days) for url, von, bis in r]

    def test_beginn_direkt_nach_abschnitt_bleibt(self):
        """Freier Anfang direkt nach der Elternzeit: Vorschlag bleibt, frei zählt erst ab dem ersten Tag danach."""
        self.assertEqual(self.kern("EEXWFFW"), [([3], 2, 5)])

    def test_ende_direkt_vor_abschnitt_bleibt(self):
        """Freies Ende direkt vor der Elternzeit: Vorschlag bleibt, frei endet am letzten Tag davor."""
        self.assertEqual(self.kern("WXWFFEE"), [([2], 1, 4)])

    def test_arbeitstag_dazwischen_bleibt_vorschlag(self):
        """Ein Arbeitstag zwischen Elternzeit und Vorschlag: der Vorschlag bleibt."""
        self.assertEqual(self.kern("EWXWFFWE"), [([3], 2, 5)])

    def test_kein_tag_im_abschnitt(self):
        """Feiertag im Abschnitt: kein Vorschlag, der ihn als frei zählt oder durch ihn hindurch reicht."""
        self.assertEqual(self.kern("WEXEWFFW"), [])

    def test_grenze_am_wochenende_kein_freies_ende(self):
        """X W E E: Der Arbeitstag vor dem Abschnitt hat kein freies Ende außerhalb, also kein Vorschlag (der Block endet an der Grenze)."""
        self.assertEqual(self.kern("WXWEE"), [])


class BerichtOhneStunden(unittest.TestCase):
    """bericht.brueckentage mit Abschnitten ohne Stunden (Bayern ab Werk)."""

    def setUp(self):
        """Setzt die Voreinstellungen zurück und legt eine Temp-Datenbank an."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)
        self.db = Db(os.path.join(tempfile.mkdtemp(), "t.db"))

    def vorschlaege(self, j: int) -> list:
        """Vorschläge des Jahres j und Prüfung: kein Urlaubstag und kein freier Tag (von bis bis) im Abschnitt ohne Stunden."""
        abschnitte = self.db.abschnitte()

        def drin(d: date) -> bool:
            """Liefert, ob der Tag in einem Abschnitt ohne Stunden liegt."""
            a = regeln.abschnitt_fuer(d, abschnitte)
            return a is not None and a.wochenstunden <= 0

        r = bericht.brueckentage(self.db, j, HEUTE)
        for v in r:
            von, bis = date.fromisoformat(v["von"]), date.fromisoformat(v["bis"])
            with self.subTest(text=v["text"]):
                self.assertFalse([d for d in v["urlaub"] if drin(date.fromisoformat(d))])
                self.assertFalse([von + timedelta(days=i) for i in range((bis - von).days + 1) if drin(von + timedelta(days=i))])
        return r

    def test_feiertag_in_abschnitt_ohne_stunden(self):
        """Mai 2027 (1.5., Christi Himmelfahrt, Pfingstmontag, Fronleichnam) ganz ohne Stunden, alle vier Arten: kein Vorschlag im Mai."""
        for art in OHNE_STUNDEN:
            with self.subTest(art=art):
                self.setUp()
                self.db.abschnitt_speichern(ohne(date(2027, 5, 1), date(2027, 5, 31), art))
                r = self.vorschlaege(2027)
                self.assertTrue(r)
                self.assertFalse([v for v in r if v["von"] <= "2027-05-31" and v["bis"] >= "2027-05-01"])

    def test_grenze_am_brueckentag(self):
        """Elternzeit ab Mo 10.05.2027: Fr 07.05. nach Christi Himmelfahrt bleibt, frei Do 06.05. bis So 09.05. (4 Tage, endet an der Grenze);
        der Ostervorschlag (4 für 10 vor Ostern; 8 für 16 seit 06.12.2026 über 6 Urlaubstagen) bleibt."""
        self.db.abschnitt_speichern(ohne(date(2027, 5, 10), date(2027, 6, 30), "elternzeit"))
        r = self.vorschlaege(2027)
        v = next(v for v in r if v["urlaub"] == ["2027-05-07"])
        self.assertEqual((v["von"], v["bis"], v["frei"]), ("2027-05-06", "2027-05-09", 4))
        self.assertIn(("2027-03-22", "2027-03-25"), [(v["urlaub"][0], v["urlaub"][-1]) for v in r])

    def test_ostern_direkt_nach_der_elternzeit(self):
        """Elternzeit bis Fr 19.03.2027: Urlaub 22. bis 25.03. vor Ostern bleibt, frei ab Sa 20.03. (10 Tage; 22.03. bis 02.04. hat seit 06.12.2026
        mehr als 6 Urlaubstage)."""
        self.db.abschnitt_speichern(ohne(date(2027, 1, 4), date(2027, 3, 19), "elternzeit"))
        v = next(v for v in self.vorschlaege(2027) if v["urlaub"][:1] == ["2027-03-22"] and v["urlaub"][-1] == "2027-03-25")
        self.assertEqual((v["von"], v["bis"], v["frei"]), ("2027-03-20", "2027-03-29", 10))

    def test_jahreswechsel(self):
        """Elternzeit ab Mo 04.01.2027: Urlaub 28.–30.12.2026 bleibt, frei bis So 03.01. (endet an der Grenze); Urlaub 21.–23.12. bleibt.
        Im Folgejahr kein Urlaubstag in der Elternzeit."""
        self.db.abschnitt_speichern(ohne(date(2027, 1, 4), date(2027, 2, 28), "elternzeit"))
        r = self.vorschlaege(2026)
        self.assertIn(("2026-12-28", "2027-01-03"), [(v["urlaub"][0], v["bis"]) for v in r])
        self.assertIn(["2026-12-21", "2026-12-22", "2026-12-23"], [v["urlaub"] for v in r])
        self.assertFalse([v for v in self.vorschlaege(2027) if v["urlaub"][0] <= "2027-02-28"])

    def test_teilzeit_normal(self):
        """Teilzeit Mo–Do (32 Std.) im Mai 2027: Vorschläge wie sonst, nur an Arbeitstagen laut Abschnitt (Do 06.05. Feiertag, Fr frei)."""
        self.db.abschnitt_speichern(Abschnitt(date(2027, 5, 1), date(2027, 5, 31), 32.0, "teilzeit", "Mo,Di,Mi,Do"))
        r = self.vorschlaege(2027)
        mai = [v for v in r if v["von"] >= "2027-05-01" and v["bis"] <= "2027-05-31"]
        self.assertTrue(mai)
        self.assertFalse([d for v in mai for d in v["urlaub"] if date.fromisoformat(d).weekday() == 4])


class Basis(unittest.TestCase):
    """Regeln ab Werk und eine frische Wegwerf-Datenbank."""

    def setUp(self):
        """Setzt die Voreinstellungen zurück und legt eine frische Datenbank an."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)
        self.db = frisch()


class SperreAlleOhneStunden(Basis):
    """Urlaub, angesparter Urlaub, Gleittag und Familientag an einem Werktag in den vier Arten ab Werk mit 0 Std. (jede andere Art mit 0 Std.:
    JederAbschnittOhneStunden): Speichern lehnt ab (gleicher Text
    je Art wie bei der Elternzeit), alte Einträge bleiben stehen, zählen nicht und nennen die Art."""

    def test_konstante(self):
        self.assertEqual(tuple(regeln.ABSCHNITT_OHNE_STUNDEN), OHNE_STUNDEN)

    def test_konstante_gleich_in_der_oberflaeche(self):
        with open(os.path.join(WEB, "seiten", "einstellungen_arbeitszeit.js"), encoding="utf-8") as f:
            js = json.loads(re.search(r"const ABSCHNITT_OHNE_STUNDEN = (\[.*?\]);", f.read()).group(1))
        self.assertEqual(js, list(regeln.ABSCHNITT_OHNE_STUNDEN))

    def test_kern_lehnt_ab(self):
        for art in OHNE_STUNDEN:
            for tagart in regeln.WERKTAG_ARTEN:
                with self.subTest(art=art, tagart=tagart), self.assertRaises(konfig.Meldung) as f:
                    regeln.ganzen_tag_pruefen(MONTAG, tagart, 0, set(), [ohne(date(2027, 4, 1), date(2027, 6, 30), art)], {})
                self.assertEqual(str(f.exception), SPERRE[art])

    def test_tag_speichern_und_import_lehnen_ab(self):
        self.db.abschnitt_speichern(ohne(date(2027, 4, 1), date(2027, 6, 30), "sonderurlaub"))
        with self.assertRaises(Fehler) as f:
            rz.tag_speichern(self.db, {"datum": MONTAG.isoformat(), "art": "urlaub", "ho": "", "dst": ""})
        self.assertEqual(str(f.exception), SPERRE["sonderurlaub"])
        with self.assertRaises(Fehler) as f:
            rz.tage_import(self.db, {"tage": [{"datum": MONTAG.isoformat(), "art": "gleittag", "ho": "", "dst": ""}]})
        self.assertIn(SPERRE["sonderurlaub"], str(f.exception))  # Import nennt seit eingaben2 Zahl und ersten Grund
        self.assertEqual(self.db.tage_alle(), [])

    def test_mit_stunden_erlaubt(self):
        """Dieselbe Art mit Stunden (z. B. 5 Std. Altersteilzeit) und der Tag direkt davor und danach: Urlaub geht."""
        regeln.ganzen_tag_pruefen(MONTAG, "urlaub", 0, set(), [ohne(date(2027, 4, 1), date(2027, 6, 30), "altersteilzeit_frei", 5)], {})
        mu = [ohne(date(2027, 4, 1), date(2027, 6, 30), "mutterschutz")]
        regeln.ganzen_tag_pruefen(date(2027, 3, 31), "urlaub", 0, set(), mu, {})
        regeln.ganzen_tag_pruefen(date(2027, 7, 1), "urlaub", 0, set(), mu, {})

    def test_andere_arten_bleiben(self):
        """Krank im Mutterschutz lehnt die Sperre nicht ab."""
        regeln.ganzen_tag_pruefen(MONTAG, "krank", 0, set(), [ohne(date(2027, 4, 1), date(2027, 6, 30), "mutterschutz")], {})

    def test_planen_laesst_abschnitt_aus(self):
        """Geplanter Urlaub über den Beginn des Mutterschutzes trägt nur die Werktage davor ein."""
        self.db.abschnitt_speichern(ohne(date(2027, 4, 1), date(2027, 6, 30), "mutterschutz"))
        v = planung.vorschau(self.db, "urlaub", date(2027, 3, 29), date(2027, 4, 2), date(2027, 3, 1))    # 29.03.2027 Ostermontag
        self.assertEqual(v["neu"], ["2027-03-30", "2027-03-31"])

    def test_alter_tag_zaehlt_nicht_und_nennt_die_art(self):
        for art in OHNE_STUNDEN:
            with self.subTest(art=art):
                self.setUp()
                self.db.abschnitt_speichern(ohne(date(2027, 4, 1), date(2027, 6, 30), art))
                self.db.tag_setzen(MONTAG, 0, 0, "urlaub", "")
                self.db.tag_setzen(date(2027, 4, 13), 0, 0, "gleittag", "")
                z = {z["datum"]: z for z in bericht.monat(self.db, 2027, 4)["tage"]}
                self.assertEqual(z[MONTAG.isoformat()]["ohne_stunden_urlaub"], NAME[art])
                self.assertEqual(z["2027-04-14"]["ohne_stunden_urlaub"], "")
                self.assertFalse(z[MONTAG.isoformat()]["kein_werktag"])
                s = bericht.jahr_summe(self.db, 2027)
                self.assertEqual((s["urlaub"], s["gleittage"]), (0, 0))
                self.assertEqual(bericht.urlaub_stand(self.db, 2027)["genommen"], 0)

    def test_jahreswechsel_und_schaltjahr(self):
        """Unbezahlter Urlaub 01.12.2027 bis 31.03.2028: Urlaub am 30.12.2027 und am 29.02.2028 zählt nicht, am 03.04.2028 wieder."""
        self.db.abschnitt_speichern(ohne(date(2027, 12, 1), date(2028, 3, 31), "sonderurlaub"))
        for d in (date(2027, 12, 30), date(2028, 2, 29), date(2028, 4, 3)):
            self.db.tag_setzen(d, 0, 0, "urlaub", "")
        self.assertEqual(bericht.jahr_summe(self.db, 2027)["urlaub"], 0)
        self.assertEqual(bericht.jahr_summe(self.db, 2028)["urlaub"], 1)

    def test_sync_bringt_alten_tag_mit(self):
        """Ein Gerät ohne die Sperre schickt Urlaub im Mutterschutz: kommt an, bleibt lesbar, zählt nicht."""
        a, b = frisch(geraet="a" * 16), frisch(geraet="b" * 16)
        a.abschnitt_speichern(ohne(date(2027, 4, 1), date(2027, 6, 30), "mutterschutz"))
        a.tag_setzen(MONTAG, 0, 0, "urlaub", "")
        sync.zusammenfuehren(b, sync.paket_lesen(sync.paket(a)))
        self.assertEqual([(t.datum, t.art) for t in b.tage_alle()], [(MONTAG, "urlaub")])
        self.assertEqual(bericht.jahr_summe(b, 2027)["urlaub"], 0)

    def test_wiederherstellen_bleibt_lesbar(self):
        """Sicherung mit Urlaub in Altersteilzeit (frei): Wiederherstellen spielt sie ein, der Tag zählt nicht."""
        quelle = frisch()
        quelle.abschnitt_speichern(ohne(date(2027, 4, 1), date(2027, 6, 30), "altersteilzeit_frei"))
        quelle.tag_setzen(MONTAG, 0, 0, "urlaub", "")
        ordner = tempfile.mkdtemp()
        datei = os.path.join(ordner, "s.db")
        with open(datei, "wb") as f:
            f.write(quelle.sicherung_bytes())
        self.db.wiederherstellen(datei, os.path.join(ordner, "sicherung"))
        self.assertEqual([t.datum for t in self.db.tage_alle()], [MONTAG])
        self.assertEqual(bericht.jahr_summe(self.db, 2027)["urlaub"], 0)

    def test_demo_traegt_nichts_in_abschnitte_ohne_stunden(self):
        """Die Demo legt keine Abschnitte an; jeder Demo-Tag mit Urlaub o. Ä. zählt."""
        demo.zuruecksetzen(self.db, HEUTE, samen=1)
        ab = self.db.abschnitte()
        self.assertFalse([t for t in self.db.tage_alle() if t.art in regeln.WERKTAG_ARTEN and not regeln.zaehlt_werktag_art(t.datum, set(), ab)])


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class HinweisAlterTag(Basis):
    """Alter Urlaub im Unbezahlten Urlaub: Hinweis mit der Art auf der Seite Tag; in der Elternzeit unverändert."""

    def test_seite_tag(self):
        from tests.test_gegen_tagleer_2911 import tag_seite
        self.db.abschnitt_speichern(ohne(date(2026, 11, 1), date(2026, 11, 30), "sonderurlaub"))
        self.db.tag_setzen(date(2026, 11, 16), 0, 0, "urlaub", "")
        self.assertIn("Zählt nicht: Unbezahlter Urlaub (0 Std.). Bitte ändern oder leeren.", tag_seite(self.db, "2026-11-16")["seite"])

    def test_elternzeit_unveraendert(self):
        from tests.test_gegen_tagleer_2911 import tag_seite
        self.db.abschnitt_speichern(ohne(date(2026, 11, 1), date(2026, 11, 30), "elternzeit"))
        self.db.tag_setzen(date(2026, 11, 16), 0, 0, "urlaub", "")
        self.assertIn("Zählt nicht: Elternzeit (0 Std.). Bitte ändern oder leeren.", tag_seite(self.db, "2026-11-16")["seite"])





class JederAbschnittOhneStunden(Basis):
    """Entscheidung des Entwicklers (00:10, Merge rest-runde): Jeder Abschnitt mit 0 Std., auch Teilzeit mit 0 Std., gilt als „ohne Stunden“:
    gleiche Regel für Sperre, Zählung und Brückentage (regeln.ohne_stunden_art). Dieselbe Art mit Stunden zählt normal."""

    def test_kern_lehnt_jede_art_mit_null_ab(self):
        for art in MIT_STUNDEN_AB_WERK:
            with self.subTest(art=art), self.assertRaisesRegex(konfig.Meldung, r"wird kein Urlaub gebraucht\.$"):
                regeln.ganzen_tag_pruefen(MONTAG, "urlaub", 0, set(), [ohne(date(2027, 4, 1), date(2027, 6, 30), art)], {})

    def test_text_teilzeit(self):
        with self.assertRaises(konfig.Meldung) as f:
            regeln.ganzen_tag_pruefen(MONTAG, "gleittag", 0, set(), [ohne(date(2027, 4, 1), date(2027, 6, 30), "teilzeit")], {})
        self.assertEqual(str(f.exception), "In der Teilzeit mit 0 Std. wird kein Urlaub gebraucht.")

    def test_mit_stunden_erlaubt(self):
        for art in MIT_STUNDEN_AB_WERK:
            with self.subTest(art=art):
                regeln.ganzen_tag_pruefen(MONTAG, "urlaub", 0, set(), [ohne(date(2027, 4, 1), date(2027, 6, 30), art, 20)], {})

    def test_alter_tag_nennt_die_art_und_zaehlt_nicht(self):
        ab = [ohne(date(2027, 4, 1), date(2027, 6, 30), "teilzeit")]
        self.assertEqual(regeln.ohne_stunden_eintrag(MONTAG, "urlaub", set(), ab), "Teilzeit (0 Std.)")
        self.assertFalse(regeln.zaehlt_werktag_art(MONTAG, set(), ab))
        self.assertEqual(regeln.ohne_stunden_eintrag(date(2027, 4, 10), "urlaub", set(), ab), "")     # Samstag: kein Werktag, eigener Hinweis

    def test_jahreswechsel_und_schaltjahr(self):
        """Teilzeit 0 Std. 01.12.2027 bis 31.03.2028: Urlaub am 30.12.2027 und am 29.02.2028 zählt nicht, am 03.04.2028 wieder."""
        self.db.abschnitt_speichern(ohne(date(2027, 12, 1), date(2028, 3, 31), "teilzeit"))
        for d in (date(2027, 12, 30), date(2028, 2, 29), date(2028, 4, 3)):
            self.db.tag_setzen(d, 0, 0, "urlaub", "")
        self.assertEqual(bericht.jahr_summe(self.db, 2027)["urlaub"], 0)
        self.assertEqual(bericht.jahr_summe(self.db, 2028)["urlaub"], 1)
        z = {z["datum"]: z for z in bericht.monat(self.db, 2028, 2)["tage"]}
        self.assertEqual(z["2028-02-29"]["ohne_stunden_urlaub"], "Teilzeit (0 Std.)")

    def test_brueckentage_gleiche_regel(self):
        """Brückentage (bericht._bruecke_arbeitet: None = ohne Stunden) und Sperre sagen für jeden Werktag dasselbe."""
        for art in regeln.ABSCHNITT_ARTEN:
            for stunden in (0, 20):
                ab = [ohne(date(2027, 4, 1), date(2027, 6, 30), art, stunden)]
                with self.subTest(art=art, stunden=stunden):
                    self.assertEqual(bericht._bruecke_arbeitet(MONTAG, set(), ab) is None, bool(regeln.ohne_stunden_art(MONTAG, set(), ab)))

    def test_weg3_stunden_je_tag_sind_stunden(self):
        """Wächter: Teilzeit mit Stunden je Tag (Weg 3) speichert die Summe als Wochenstunden, ist also nicht ohne Stunden."""
        re_einst.abschnitt_speichern(self.db, {"von": "2027-04-01", "bis": "2027-06-30", "art": "teilzeit", "arbeitstage": "Mo,Di",
                                               "stunden_je_tag": {"Mo": "6", "Di": "6"}})
        ab = self.db.abschnitte()
        self.assertFalse(regeln.ohne_stunden(regeln.abschnitt_fuer(MONTAG, ab)))
        regeln.ganzen_tag_pruefen(MONTAG, "urlaub", 0, set(), ab, {})

    def test_jede_art_hat_einen_namen(self):
        self.assertEqual(sorted(regeln.ABSCHNITT_ART), sorted(regeln.ABSCHNITT_ARTEN))
        self.assertEqual(sorted(regeln.ABSCHNITT_IM), sorted(regeln.ABSCHNITT_ARTEN))



class BestandOhneStunden(Basis):
    """Entscheidung des Entwicklers (Merge rest-runde): Ein alter Urlaubs- oder Gleittag in einem Abschnitt ohne Stunden lässt sich mit derselben
    Art unverändert speichern (wie der Bestand an einem freien Tag, eine gemeinsame Prüfung); neu eintragen und eine andere Art bleiben
    abgelehnt, Leeren geht."""

    def speichern(self, d: date, **p):
        """Speichert den Tag über tag_speichern mit leeren Feldern plus den Angaben aus p und liefert die Antwort."""
        return rz.tag_speichern(self.db, {"datum": d.isoformat(), "ho": "", "dst": "", "art": "", **p})

    def art_am(self, d: date):
        """Liefert die Art des gespeicherten Tages oder einen leeren Text."""
        return next((t.art for t in self.db.tage(d.year) if t.datum == d), "")

    def test_bestand_bleibt_speicherbar(self):
        for art in ("elternzeit", "teilzeit"):
            with self.subTest(art=art):
                self.setUp()
                self.db.abschnitt_speichern(ohne(date(2027, 4, 1), date(2027, 6, 30), art))
                self.db.tag_setzen(MONTAG, 0, 0, "urlaub", "")
                self.speichern(MONTAG, art="urlaub", notiz="alt")
                self.assertEqual(self.art_am(MONTAG), "urlaub")
                self.assertEqual(bericht.jahr_summe(self.db, 2027)["urlaub"], 0)

    def test_gleittag_bestand(self):
        self.db.abschnitt_speichern(ohne(date(2027, 4, 1), date(2027, 6, 30), "mutterschutz"))
        self.db.tag_setzen(MONTAG, 0, 0, "gleittag", "")
        self.speichern(MONTAG, art="gleittag")
        self.assertEqual(self.art_am(MONTAG), "gleittag")

    def test_neu_und_andere_art_abgelehnt(self):
        self.db.abschnitt_speichern(ohne(date(2027, 4, 1), date(2027, 6, 30), "elternzeit"))
        self.db.tag_setzen(MONTAG, 0, 0, "urlaub", "")
        with self.assertRaises(Fehler):
            self.speichern(date(2027, 4, 13), art="urlaub")
        with self.assertRaises(Fehler):
            self.speichern(MONTAG, art="gleittag")
        self.assertEqual(self.art_am(MONTAG), "urlaub")

    def test_leeren_geht(self):
        self.db.abschnitt_speichern(ohne(date(2027, 4, 1), date(2027, 6, 30), "elternzeit"))
        self.db.tag_setzen(MONTAG, 0, 0, "urlaub", "")
        self.speichern(MONTAG, art="")
        self.assertEqual(self.art_am(MONTAG), "")


if __name__ == "__main__":
    unittest.main()
