# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Jahre vor dem Erfassungsbeginn (Abnahme 16.12.2026, Entscheidung des Entwicklers): Jahr 2010 zeigte Soll-Tage, Urlaub 2007 Resturlaub 30 und die
Konten 2016–2025 „noch nicht nutzbar“, obwohl die Erfassung erst 2016 begann. /api/jahr und /api/urlaub tragen dafür vor_erfassung_ab (Beginn der
Erfassung woche.konto_beginn als ISO-Datum, wenn das ganze Jahr davor liegt, sonst ""); die Seiten Jahr und Urlaub zeigen dann nur den Satz
„Vor dem Erfassungsbeginn (TT.MM.JJJJ) – hier gibt es noch nichts zu zählen.“. Der Rechenkern bleibt: Jahre davor erzeugen keinen Übertrag und
kein Konto Angesparter Urlaub (Beleg unten)."""
import os
import shutil
import sys
import unittest
from datetime import date, timedelta

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
sys.path.insert(0, os.path.join(HIER, "..", "app"))
import webtext  # noqa: E402
from kern import bericht  # noqa: E402
from test_soll_vor_beginn_1612 import STARTWERTE_NULL  # noqa: E402
from test_ui_abwesenheit import ZEIT_HELFER, jahr_antwort, node, urlaub_antwort  # noqa: E402
from tests.vorlage import frisch, standard_db  # noqa: E402

BEGINN = date(2016, 1, 4)                                     # erster Eintrag wie in der Abnahme (10 Jahre Testdaten)
SATZ = "Vor dem Erfassungsbeginn (04.01.2016) – hier gibt es noch nichts zu zählen."


def _vor(db, j: int) -> tuple:
    """vor_erfassung_ab von /api/jahr und /api/urlaub für das Jahr j (beide müssen gleich sein)."""
    return bericht.jahr(db, j)["vor_erfassung_ab"], bericht.urlaub_stand(db, j)["vor_erfassung_ab"]


class VorErfassung(unittest.TestCase):
    """vor_erfassung_ab je Jahr: nur ein Jahr ganz vor dem Beginn trägt das Datum, das Jahr des Beginns (auch teilweise) zählt normal."""

    def setUp(self):
        """Leere Datenbank mit den Standardregeln."""
        self.db = standard_db(self)

    def test_ohne_startwerte_erster_eintrag(self):
        self.db.tag_setzen(BEGINN, 240, 240, "", "")
        for j in (2007, 2010, 2015):                            # 2015: Jahreswechsel, der 31.12. liegt direkt vor dem Beginn
            with self.subTest(jahr=j):
                self.assertEqual(_vor(self.db, j), (BEGINN.isoformat(),) * 2)
        for j in (2016, 2017):
            with self.subTest(jahr=j):
                self.assertEqual(_vor(self.db, j), ("", ""))

    def test_beginn_am_ersten_januar(self):
        self.db.tag_setzen(date(2016, 1, 1), 0, 0, "", "Neujahr nachgetragen")      # Feiertag, 0 Minuten: trotzdem der Beginn
        self.assertEqual(_vor(self.db, 2015), ("2016-01-01",) * 2)
        self.assertEqual(_vor(self.db, 2016), ("", ""))

    def test_schaltjahr_und_beginn_am_jahresende(self):
        self.db.tag_setzen(date(2024, 2, 29), 240, 0, "", "")
        self.assertEqual(_vor(self.db, 2023), ("2024-02-29",) * 2)
        self.assertEqual(_vor(self.db, 2024), ("", ""))

    def test_mit_startwerten_zaehlt_ab(self):
        """Mit Startwerten beginnt die Erfassung bei „ab“: Einträge davor (2024) zählen nicht und machen ihr Jahr nicht zum normalen Jahr."""
        self.db.tag_setzen(date(2024, 5, 2), 240, 0, "", "")
        self.db.startwerte_setzen({"ab": "2026-03-01", **STARTWERTE_NULL}, sichern=False)
        self.assertEqual(_vor(self.db, 2024), ("2026-03-01",) * 2)
        self.assertEqual(_vor(self.db, 2025), ("2026-03-01",) * 2)
        self.assertEqual(_vor(self.db, 2026), ("", ""))

    def test_leere_datenbank_ohne_beginn(self):
        """Ohne Eintrag und Startwerte gibt es keinen Beginn (konto_beginn nähme heute): kein Jahr zeigt den Satz, auch ein früheres nicht."""
        heute = date.today()
        self.assertEqual(_vor(self.db, heute.year), ("", ""))
        self.assertEqual(_vor(self.db, heute.year - 1), ("", ""))

    def test_nur_geplanter_tag_beginnt_heute(self):
        """Nur ein künftiger Eintrag (geplanter Urlaub): Beginn ist heute wie beim Konto, Jahre davor zeigen den Satz."""
        heute = date.today()
        self.db.tag_setzen(heute + timedelta(days=30), 0, 0, "urlaub", "")
        self.assertEqual(_vor(self.db, heute.year - 1), (heute.isoformat(),) * 2)

    def test_demo_beginnt_mit_ihren_startwerten(self):
        """Demo (Startwerte ab dem ersten Beispieltag): das Jahr davor ist vor dem Beginn, das Jahr der Demo nicht."""
        from daten import demo, konfig
        self.addCleanup(konfig.zuruecksetzen)
        db = frisch()
        demo.befuellen(db, date(2031, 6, 18), 1)
        ab = db.startwerte_lesen().ab
        self.assertEqual(_vor(db, ab.year - 1), (ab.isoformat(),) * 2)
        self.assertEqual(_vor(db, ab.year), ("", ""))


def _vor_zeitraum(db, j: int, m: int, kw: int, kw_jahr: int = None) -> dict:
    """vor_erfassung_ab von /api/monat (j, m), /api/woche (kw_jahr oder j, kw), /api/krank und /api/steuer (j)."""
    return {"monat": bericht.monat(db, j, m)["vor_erfassung_ab"], "woche": bericht.woche(db, kw_jahr or j, kw)["vor_erfassung_ab"],
            "krank": bericht.krank(db, j)["vor_erfassung_ab"], "steuer": bericht.steuer(db, j)["vor_erfassung_ab"]}


class VorErfassungZeitraeume(unittest.TestCase):
    """vor_erfassung_ab auch für Monat (letzter Tag), Woche (Sonntag), Krank und Steuer (31.12.): nur ein Zeitraum ganz vor dem Beginn trägt das
    Datum (Entscheidung des Entwicklers 16.12.2026); der Zeitraum des Beginns zählt normal, auch wenn er nur teilweise danach liegt."""

    def setUp(self):
        """Leere Datenbank mit den Standardregeln."""
        self.db = standard_db(self)

    def test_monat_davor_und_monat_des_beginns(self):
        self.db.tag_setzen(date(2016, 3, 15), 240, 240, "", "")
        self.assertEqual(bericht.monat(self.db, 2016, 2)["vor_erfassung_ab"], "2016-03-15")       # Schaltjahr: 29.02. liegt davor
        self.assertEqual(bericht.monat(self.db, 2016, 3)["vor_erfassung_ab"], "")                 # teilweise: normal
        self.assertEqual(bericht.monat(self.db, 2016, 4)["vor_erfassung_ab"], "")

    def test_monat_jahreswechsel(self):
        self.db.tag_setzen(BEGINN, 240, 240, "", "")
        self.assertEqual(bericht.monat(self.db, 2015, 12)["vor_erfassung_ab"], BEGINN.isoformat())
        self.assertEqual(bericht.monat(self.db, 2016, 1)["vor_erfassung_ab"], "")

    def test_woche_sonntag_entscheidet(self):
        self.db.tag_setzen(date(2016, 3, 1), 240, 240, "", "")                               # Dienstag, KW 9 geht über die Monatsgrenze (29.02.–06.03.)
        self.assertEqual(bericht.woche(self.db, 2016, 8)["vor_erfassung_ab"], "2016-03-01")   # Sonntag 28.02. davor
        self.assertEqual(bericht.woche(self.db, 2016, 9)["vor_erfassung_ab"], "")             # Montag davor, Rest danach: normal

    def test_woche_ueber_den_jahreswechsel(self):
        self.db.tag_setzen(BEGINN, 240, 240, "", "")                                          # Mo 04.01.2016: KW 53/2015 endet So 03.01.2016
        self.assertEqual(bericht.woche(self.db, 2015, 53)["vor_erfassung_ab"], BEGINN.isoformat())
        self.assertEqual(bericht.woche(self.db, 2016, 1)["vor_erfassung_ab"], "")

    def test_krank_und_steuer_je_jahr(self):
        self.db.tag_setzen(BEGINN, 240, 240, "", "")
        for j, erwartet in ((2015, BEGINN.isoformat()), (2016, "")):
            with self.subTest(jahr=j):
                self.assertEqual(bericht.krank(self.db, j)["vor_erfassung_ab"], erwartet)
                self.assertEqual(bericht.steuer(self.db, j)["vor_erfassung_ab"], erwartet)

    def test_mit_startwerten_zaehlt_ab(self):
        self.db.tag_setzen(date(2024, 5, 2), 240, 0, "", "")
        self.db.startwerte_setzen({"ab": "2026-03-01", **STARTWERTE_NULL}, sichern=False)
        self.assertEqual(_vor_zeitraum(self.db, 2026, 2, 8), dict.fromkeys(("monat", "woche"), "2026-03-01") | {"krank": "", "steuer": ""})
        self.assertEqual(_vor_zeitraum(self.db, 2025, 2, 8), dict.fromkeys(("monat", "woche", "krank", "steuer"), "2026-03-01"))
        self.assertEqual(_vor_zeitraum(self.db, 2026, 3, 9), dict.fromkeys(("monat", "woche", "krank", "steuer"), ""))   # KW 9: So 01.03.

    def test_leere_datenbank_ohne_beginn(self):
        alt = date.today().year - 3
        self.assertEqual(_vor_zeitraum(self.db, alt, 1, 2), dict.fromkeys(("monat", "woche", "krank", "steuer"), ""))

    def test_demo_beginnt_mit_ihren_startwerten(self):
        from daten import demo, konfig
        self.addCleanup(konfig.zuruecksetzen)
        db = frisch()
        demo.befuellen(db, date(2031, 6, 18), 1)
        ab = db.startwerte_lesen().ab
        davor = ab - timedelta(days=ab.weekday() + 1)                                        # Sonntag vor der Woche des Beginns
        self.assertEqual(_vor_zeitraum(db, davor.year, davor.month, davor.isocalendar()[1], davor.isocalendar()[0])["woche"], ab.isoformat())
        self.assertEqual(_vor_zeitraum(db, ab.year - 1, 12, 1, ab.year)["monat"], ab.isoformat())
        self.assertEqual(_vor_zeitraum(db, ab.year, ab.month, ab.isocalendar()[1], ab.isocalendar()[0]),
                         dict.fromkeys(("monat", "woche", "krank", "steuer"), ""))


class UrlaubVorDemBeginnZaehltNicht(unittest.TestCase):
    """Beleg „nur Anzeige“: Der Anspruch eines Jahres vor dem Beginn (Rest 30 in der Anzeige) geht in keinen Übertrag und in kein Konto ein."""

    def setUp(self):
        """Leere Datenbank mit den Standardregeln."""
        self.db = standard_db(self)

    def test_kein_uebertrag_aus_den_jahren_davor(self):
        self.db.tag_setzen(BEGINN, 240, 240, "", "")
        self.db.tag_setzen(BEGINN + timedelta(days=1), 0, 0, "urlaub", "")
        self.assertEqual(bericht.urlaub_stand(self.db, 2016)["uebertrag"], 0)
        self.assertEqual(bericht.urlaub_stand(self.db, 2017)["uebertrag"], 29)        # nur der Rest aus 2016

    def test_startwerte_mitten_im_jahr(self):
        self.db.startwerte_setzen({"ab": "2026-03-01", **STARTWERTE_NULL, "urlaub": 5}, sichern=False)
        self.db.tag_setzen(date(2026, 3, 2), 0, 0, "urlaub", "")
        self.assertEqual(bericht.urlaub_stand(self.db, 2026)["uebertrag"], 0)
        self.assertEqual(bericht.urlaub_stand(self.db, 2027)["uebertrag"], 24)        # 30 − 5 Start − 1 genommen

    def test_kein_automatisches_konto_vor_dem_beginn(self):
        self.db.tag_setzen(date(2027, 1, 4), 240, 0, "", "")
        self.assertEqual(bericht.konten(self.db, 2029), [])
        self.assertEqual(bericht.urlaub_stand(self.db, 2028)["konten"], [])


MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
JAHR_DAZU = ZEIT_HELFER + webtext.lesen("bausteine/gleitzeit_verlauf.js") + webtext.lesen("bausteine/formate.js")
# Konten wie in der Abnahme: 2016–2025, im Jahr 2007 alle „noch nicht nutzbar“
KONTEN = [{"herkunft": y, "tage": 10, "genommen": 0, "rest": 10, "nutzbar": False, "automatisch": 0, "von_hand": 10, "automatisch_ab": ""} for y in range(2016, 2026)]


@MIT_NODE
class SeitenVorErfassung(unittest.TestCase):
    """Seiten Jahr und Urlaub: vor dem Beginn nur der Satz, keine Zahlen, keine Konten; mit leerem Feld wie bisher."""

    def jahr(self, vor: str) -> str:
        """HTML der Seite Jahr 2026 mit vor_erfassung_ab = vor."""
        return node("seiten/jahr.js", "seiteJahr()", {"GET /jahr/2026": {**jahr_antwort(), "vor_erfassung_ab": vor}}, {"module_aus": ["gleitzeit"]}, JAHR_DAZU)

    def urlaub(self, vor: str, ansicht: str, aufruf: str = "urlaubKarten()", aus: tuple = ("planung",)) -> str:
        """HTML der Urlaub-Seite (Ansicht einfach oder erweitert, Module aus) mit Konten 2016–2025 und vor_erfassung_ab = vor."""
        return node("seiten/urlaub.js", aufruf, {"GET /urlaub/2026": urlaub_antwort(konten=KONTEN, vor_erfassung_ab=vor)},
                    {"module_aus": list(aus)}, f"speicher.l = () => '{ansicht}';")

    def test_jahr_vor_dem_beginn_nur_der_satz(self):
        html = self.jahr(BEGINN.isoformat())
        self.assertIn(SATZ, html)
        self.assertIn('class="leer"', html)
        for weg in ("Soll", "<table", "Jahres-PDF", "Erholungsurlaub"):
            self.assertNotIn(weg, html)

    def test_jahr_normal_ohne_datum(self):
        html = self.jahr("")
        self.assertNotIn("Erfassungsbeginn", html)
        self.assertIn("Soll", html)

    def test_urlaub_vor_dem_beginn_ohne_konten_und_rest(self):
        for ansicht in ("einfach", "erweitert"):
            with self.subTest(ansicht=ansicht):
                html = self.urlaub(BEGINN.isoformat(), ansicht)
                self.assertIn(SATZ, html)
                for weg in ("noch nicht nutzbar", "Verfügbar", "Resturlaub", "Konto speichern", "aus 2016"):
                    self.assertNotIn(weg, html)

    def test_urlaub_seite_ohne_planung_vor_dem_beginn(self):
        """Die ganze Seite endet nach dem Satz: kein Abschnitt Urlaubsplanung, der weiter lädt."""
        html = self.urlaub(BEGINN.isoformat(), "einfach", "seiteUrlaub()", aus=())
        self.assertIn(SATZ, html)
        self.assertNotIn('id="planung"', html)

    def sondertage(self, vor: str) -> str:
        """HTML des Reiters Sondertage (Freizeitkonto aus) mit vor_erfassung_ab = vor."""
        return node("seiten/sondertage.js", "seiteSondertage()", {"GET /urlaub/2026": urlaub_antwort(vor_erfassung_ab=vor)}, {"module_aus": ["freizeit"]})

    def test_sondertage_vor_dem_beginn_ohne_zaehler(self):
        """Kind krank „noch 9 von 10“ wäre vor dem Beginn so irreführend wie der Resturlaub 30."""
        html = self.sondertage(BEGINN.isoformat())
        self.assertIn(SATZ, html)
        for weg in ("Kind krank", "Sonderurlaub", "von"):
            self.assertNotIn(weg, html)
        self.assertIn("noch 9", self.sondertage(""))

    def test_sondertage_nur_freizeitkonto_ohne_satz(self):
        """Nur das Freizeitkonto an: ohne Zähler gibt es nichts zu ersetzen, also kein Satz über dem Konto (Prüfer-Befund 16.12.2026)."""
        from test_freizeit_2911 import FREIZEIT_STAND, SALDO_KLASSE, freizeit_antwort
        html = node("seiten/sondertage.js", "seiteSondertage()",
                    {"GET /urlaub/2026": urlaub_antwort(vor_erfassung_ab=BEGINN.isoformat()), "GET /freizeit/verlauf": freizeit_antwort()},
                    {"module_aus": ["sonderurlaub", "kind_krank", "dienstbefreiung"]}, SALDO_KLASSE + "\n" + FREIZEIT_STAND)
        self.assertNotIn("Erfassungsbeginn", html)
        self.assertIn("Freizeitkonto", html)

    def test_urlaub_normal_ohne_datum(self):
        html = self.urlaub("", "erweitert")
        self.assertNotIn("Erfassungsbeginn", html)
        self.assertIn("nicht mehr nutzbar", html)


@MIT_NODE
class SeitenZeitraumVorErfassung(unittest.TestCase):
    """Monat und Woche ganz vor dem Beginn: der Satz oben, die Tage bleiben zum Nachtragen, Kennzahlen fehlen. Krank und Steuer: nur der Satz
    (Entscheidung des Entwicklers 16.12.2026)."""

    @classmethod
    def setUpClass(cls):
        """Antworten aus dem Rechenkern: erster Eintrag am 04.01.2016, Dezember 2015 und KW 53/2015 liegen davor."""
        import json
        from daten import stempel
        from test_gegen_taglive import KEINE_UHR, oberflaeche
        db = frisch()
        db.tag_setzen(BEGINN, 240, 240, "", "")
        antwort = {"GET /monat/2015/12": stempel.mit_eintraegen(db, bericht.monat(db, 2015, 12), "hhmm"),
                   "GET /monat/2016/1": stempel.mit_eintraegen(db, bericht.monat(db, 2016, 1), "hhmm"),
                   "GET /woche/2015/53": stempel.mit_eintraegen(db, bericht.woche(db, 2015, 53), "hhmm"),
                   "GET /woche/2016/1": stempel.mit_eintraegen(db, bericht.woche(db, 2016, 1), "hhmm"), "GET /stempel": KEINE_UHR}
        antwort = json.loads(json.dumps(antwort, default=str))
        seite = lambda fn, hash_: oberflaeche(f"globalThis.getComputedStyle = () => __leer(); return await {fn}();", "2016-02-10T12:00:00", hash_, KEINE_UHR, antwort)
        cls.monat_vor, cls.monat_normal = seite("seiteMonat", "#/monat/2015/12"), seite("seiteMonat", "#/monat/2016/1")
        cls.woche_vor, cls.woche_normal = seite("seiteWoche", "#/woche/2015/53"), seite("seiteWoche", "#/woche/2016/1")

    def test_monat_satz_oben_tage_bleiben(self):
        html = self.monat_vor
        self.assertIn(SATZ, html)
        self.assertIn('data-d="2015-12-01"', html)                                  # Tage zum Nachtragen
        self.assertLess(html.index(SATZ), html.index('data-d="2015-12-01"'))
        for weg in ("Monatsübersicht", "monat-zaehler", "Arbeitstage (Soll)", "gz-verlauf"):
            self.assertNotIn(weg, html)

    def test_monat_normal_ohne_satz(self):
        self.assertNotIn("Erfassungsbeginn (", self.monat_normal)
        self.assertIn("Monatsübersicht", self.monat_normal)

    def test_woche_satz_oben_tage_bleiben(self):
        html = self.woche_vor
        self.assertIn(SATZ, html)
        self.assertIn('data-d="2015-12-28"', html)
        self.assertLess(html.index(SATZ), html.index('data-d="2015-12-28"'))
        for weg in ('id="woche-karte"', "gz-verlauf"):
            self.assertNotIn(weg, html)
        self.assertIn("KW 53", html)                                                # Titel bleibt

    def test_woche_normal_ohne_satz(self):
        self.assertNotIn("Erfassungsbeginn (", self.woche_normal)
        self.assertIn('id="woche-karte"', self.woche_normal)

    def test_krank_nur_der_satz(self):
        from test_ui_abwesenheit import VOR_BEGINN, krank_antwort
        vor = node("seiten/krank.js", "seiteKrank()", {"GET /krank/2026": krank_antwort(kranktage=2, liste=[VOR_BEGINN], vor_erfassung_ab=BEGINN.isoformat())})
        self.assertIn(SATZ, vor)
        self.assertIn("Kranktage 2026", vor)                                        # Titel des Zeitraums bleibt
        for weg in ("Krankheitsphasen", "Krank eintragen", "mit Attest", "vor-beginn"):
            self.assertNotIn(weg, vor)
        self.assertIn("Krankheitsphasen", node("seiten/krank.js", "seiteKrank()", {"GET /krank/2026": krank_antwort(vor_erfassung_ab="")}))

    def test_steuer_nur_der_satz(self):
        from test_ui_auswertung import STEUER, node as node_auswertung
        vor = node_auswertung("seiten/steuer.js", "seiteSteuer()", {"GET /steuer/2026": {**STEUER, "vor_erfassung_ab": BEGINN.isoformat()}})
        self.assertIn(SATZ, vor)
        self.assertIn("Homeoffice 2026", vor)
        for weg in ("73,2", "herunterladen", "api/steuer/2026"):
            self.assertNotIn(weg, vor)
        self.assertIn("73,2", node_auswertung("seiten/steuer.js", "seiteSteuer()", {"GET /steuer/2026": {**STEUER, "vor_erfassung_ab": ""}}))


    def test_hilfe_nennt_alle_seiten(self):
        """Der Abschnitt „startwerte“ der Hilfe nennt jede Seite mit dem Satz (Monat und Woche: über den Tagen)."""
        text = webtext.block(webtext.lesen("seiten/hilfe.js"), "  startwerte: {")
        for seite in ("Jahr, Urlaub, Sondertage, Krank und Steuer", "Monat und Woche"):
            self.assertIn(seite, text)

if __name__ == "__main__":
    unittest.main()
