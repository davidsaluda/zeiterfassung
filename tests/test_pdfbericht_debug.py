# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging 29.11.2026, Team pdfbericht: Monats- und Jahres-PDF gegen die Zahlen der App (Prüfdatensatz A und B, Demo mit festem Samen).
Der Text wird aus dem fertigen PDF gelesen (Inhalte mit zlib entpackt), verglichen wird mit den Feldern des Rechenkerns, nie mit festen Texten."""
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
import zlib
from datetime import date

from ausgabe import dokument, pdf
from daten import demo, konfig
from daten.db import Db
from kern import bericht, planung, woche
import pruefdaten
from tests.test_webapp import js_auszug, lesen

HEUTE = date(2026, 11, 29)
DEMO_SAMEN = "pdfbericht"
TABELLEN_KOPF = ("Tag", "Monat")                         # erste Kopfzelle der Tabelle nach den Kennzahlen
KERN_EIN_ORT_WEG = ("HO-Stunden", "Büro-Stunden", "HO-Quote", "Tage HO", "Tage Büro")


def pdf_text(roh: bytes) -> list:
    """Alle Textstücke eines PDF der App in Reihenfolge (Operator Tj, Klammern entmaskiert, Windows-1252)."""
    stuecke = []
    for strom in re.findall(rb"stream\n(.*?)\nendstream", roh, re.S):
        inhalt = zlib.decompress(strom).decode("latin-1")
        for t in re.findall(r"\(((?:\\.|[^\\)])*)\) Tj", inhalt):
            stuecke.append(re.sub(r"\\(.)", r"\1", t).encode("latin-1").decode("cp1252"))
    return stuecke


def kennzahlen_aus_pdf(roh: bytes) -> dict:
    """Kennzahl-Tabelle aus dem PDF-Text (nach Titel und Datum): der Wert steht vor seiner Beschriftung (Kachel), bis zum Kopf der nächsten Tabelle."""
    t = pdf_text(roh)[2:]
    ende = next(i for i, x in enumerate(t) if x in TABELLEN_KOPF)
    return dict(zip(t[1:ende:2], t[0:ende:2]))


def kennzahlen(bl) -> dict:
    """Tabelle „Kennzahl/Wert“ eines Dokuments als Wörterbuch."""
    return dict(next(b[2] for b in bl if b[0] == "t" and b[1][0] == "Kennzahl"))


def datenbanken(ordner: str) -> list:
    """(Name, Db, Jahre) für Prüfdatensatz A, B und die Demo mit festem Samen, je in einer Wegwerf-Datenbank."""
    a, b, d = (Db(os.path.join(ordner, n)) for n in ("a.db", "b.db", "d.db"))
    pruefdaten.befuellen(a)
    pruefdaten.befuellen_b(b)
    demo.befuellen(d, HEUTE, DEMO_SAMEN)
    return [("A", a, (2023, 2024, 2025)), ("B", b, (2025,)), ("Demo", d, (2026,))]


class Basis(unittest.TestCase):
    """Grundlage der PDF-Tests: Testdatenbanken in einem Temp-Ordner mit Werkseinstellungen."""
    def setUp(self):
        """Setzt die Einstellungen zurück und legt die Testdatenbanken in einem Temp-Ordner an."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        self.dbs = datenbanken(ordner.name)


class MonatsPdfGegenApp(Basis):
    """Monats-PDF: Kennzahlen gleich den Werten der Seite Monat (bericht.monat)."""

    def test_kennzahlen_wie_der_kern(self):
        for name, db, jahre in self.dbs:
            for j in jahre:
                for m in range(1, 13):
                    with self.subTest(name=name, jahr=j, monat=m):
                        mo = bericht.monat(db, j, m)
                        k = kennzahlen_aus_pdf(dokument.monat_pdf(db, j, m))
                        t, s = mo["text"], mo["summe"]
                        self.assertEqual((k["HO-Stunden"], k["Büro-Stunden"], k["Ist-Zeit"], k["HO-Quote"]), (t["ho"], t["dst"], t["ist"], t["quote"]))
                        self.assertEqual((k["Tage HO"], k["Tage Büro"]), (str(s["ho_tage"]), str(s["dst_tage"])))

    def test_krank_im_dienst_aufgefuellt_wie_die_seite(self):
        """Die Seite Monat nennt unter Ist-Zeit „davon Krank im Dienst aufgefüllt“; ohne diese Zeile ging die Tagesspalte Ist nicht in der Ist-Zeit auf."""
        for name, db, j, m in (("A", self.dbs[0][1], 2023, 2), ("Demo", self.dbs[2][1], 2026, 11)):
            with self.subTest(name=name):
                mo = bericht.monat(db, j, m)
                self.assertGreater(mo["summe"]["aufgefuellt_min"], 0)
                k = kennzahlen_aus_pdf(dokument.monat_pdf(db, j, m))
                self.assertEqual(k[dokument.KRANK_IM_DIENST_AUFGEFUELLT], mo["text"]["aufgefuellt"])

    def test_ohne_krank_im_dienst_keine_zeile(self):
        db = self.dbs[0][1]
        self.assertEqual(bericht.monat(db, 2023, 1)["summe"]["aufgefuellt_min"], 0)
        self.assertNotIn(dokument.KRANK_IM_DIENST_AUFGEFUELLT, kennzahlen(dokument.monat_dokument(db, 2023, 1)))

    def test_ein_arbeitsort_ohne_ho_buero_und_quote(self):
        """Homeoffice-Modus „kein“ oder „nur“: Die Seite zeigt nur Ist-Zeit (einOrt), das PDF bisher HO, Büro und Quote."""
        db = self.dbs[2][1]
        for modus in dokument.EIN_ORT:
            with self.subTest(modus=modus):
                konfig.setzen({"ho_modus": modus})
                k = kennzahlen(dokument.monat_dokument(db, 2026, 10))
                self.assertEqual(k["Ist-Zeit"], bericht.monat(db, 2026, 10)["text"]["ist"])
                for weg in KERN_EIN_ORT_WEG:
                    self.assertNotIn(weg, k)
                self.assertNotIn("HO-Quote", pdf_text(dokument.monat_pdf(db, 2026, 10)))


class JahresPdfGegenApp(Basis):
    """Jahres-PDF: Kennzahlen gleich den Werten der Seite Jahr (bericht.jahr) und dem Gleitzeit-Verlauf (woche.verlauf)."""

    def test_kennzahlen_und_gleitzeit_wie_der_kern(self):
        for name, db, jahre in self.dbs:
            for j in jahre:
                with self.subTest(name=name, jahr=j):
                    d = bericht.jahr(db, j)
                    k = kennzahlen_aus_pdf(dokument.jahr_pdf(db, j, "hhmm", HEUTE))
                    t, g = d["text"], d["gesamt"]
                    self.assertEqual((k["Ist-Zeit"], k["HO-Stunden"], k["Büro-Stunden"], k["HO-Quote"]), (t["ist"], t["ho"], t["dst"], t["quote"]))
                    self.assertEqual((k["Erholungsurlaub"], k["Krank"]), (str(g["urlaub"]), str(g["krank"])))
                    punkte = woche.verlauf(db, j, HEUTE)
                    self.assertEqual(k["Gleitzeit-Konto"], pdf._klar(woche.fmt_saldo(punkte[-1]["saldo_min"], "hhmm")))   # „−“ wird in der PDF-Schrift zu „-“

    def test_minuszeichen_kommt_im_pdf_an(self):
        """Negativer Gleitzeit-Stand (U+2212) erscheint als „-“, nie als „?“ (Zeichensatz Windows-1252 der PDF-Schrift)."""
        db = self.dbs[0][1]
        self.assertLess(woche.verlauf(db, 2024, HEUTE)[-1]["saldo_min"], 0)
        self.assertNotIn("?", " ".join(pdf_text(dokument.jahr_pdf(db, 2024, "hhmm", HEUTE))))


class GehenNachRegelzeit(unittest.TestCase):
    """Gehen vergessen: Läuft die heute gestartete Uhr nach dem Ende der Regelarbeitszeit (ab Werk 20:00, Ende einschließlich), fragt die App
    „Gehen vergessen?“ wie nach 10 Stunden. Abschaltbar unter Einstellungen › Arbeitszeit (Regel gehen_hinweis_regelzeit, ab Werk an)."""
    JETZT_MS = 1_800_000_000_000                                        # fester Zeitpunkt (15.01.2027, nach KAPPZEIT_AB)

    def lauf(self, aufruf, start_text, sekunden, konfig_js="{}", frueher=False):
        """Führt aufruf mit node aus (Funktionen aus app.js, Uhr mit Beginn heute oder am Vortag). Rückgabe: Wert des Aufrufs."""
        teile = [js_auszug(lesen("app.js"), n) for n in ("pad", "iso", "minuten", "KAPPZEIT_AB", "REGELZEIT_VORGABE", "TAGESGRENZE_VORGABE", "kappRegeln", "STEMPEL_VERGESSEN_S", "GEHEN_HINWEIS_VORGABE_MIN", "gehenGrenzeS", "gehenStufe", "gehenSchluessel", "stempelFrueher", "beginnKuenftig", "zeitHeuteIso",
                                                          "stempelSekunden", "nachRegelzeit", "gehenVergessen")]
        prog = "\n".join([f"Date.now = () => {self.JETZT_MS};", "const heute = new Date();", "const wanduhr = (jetzt = new Date()) => jetzt;", f"let KONFIG = {konfig_js};", *teile,
                          f"""const h = new Date(); h.setDate(h.getDate() - {1 if frueher else 0});
let stempelDaten = {{laeuft: true, art: "dst", start_text: "{start_text}", start_datum: iso(h.getFullYear(), h.getMonth() + 1, h.getDate()), sekunden: {sekunden}, t0: {self.JETZT_MS}}};
console.log(JSON.stringify({aufruf}));"""])
        lauf = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, encoding="utf-8")
        if lauf.returncode:
            raise AssertionError(lauf.stderr)
        return json.loads(lauf.stdout)

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_nach_dem_ende_der_regelarbeitszeit(self):
        self.assertFalse(self.lauf("nachRegelzeit()", "19:00", 3600))             # 20:00 gehört noch dazu
        self.assertTrue(self.lauf("nachRegelzeit()", "19:00", 3660))              # 20:01
        self.assertTrue(self.lauf("gehenVergessen()", "19:00", 3660))             # Rückfrage wie nach 10 Stunden

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_ende_aus_den_regeln(self):
        self.assertTrue(self.lauf("nachRegelzeit()", "17:00", 3660 + 3600, '{"regelzeit": [360, 1140]}'))   # 19:01 nach 19:00
        self.assertFalse(self.lauf("nachRegelzeit()", "17:00", 3600 * 2, '{"regelzeit": [360, 1140]}'))     # 19:00

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_abschaltbar_und_ohne_regelarbeitszeit(self):
        self.assertFalse(self.lauf("nachRegelzeit()", "19:00", 3660, '{"gehen_hinweis_regelzeit": false}'))
        self.assertFalse(self.lauf("gehenVergessen()", "19:00", 3660, '{"gehen_hinweis_regelzeit": false}'))
        self.assertFalse(self.lauf("nachRegelzeit()", "19:00", 3660, '{"regelzeit_an": false}'))

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_frueherer_tag_bleibt_beim_alten_hinweis(self):
        """Seit einem früheren Tag fragt die App schon (stempelFrueher); die Uhrzeit des Beginns sagt dann nichts über heute Abend."""
        self.assertFalse(self.lauf("nachRegelzeit()", "19:00", 3660, frueher=True))
        self.assertTrue(self.lauf("gehenVergessen()", "19:00", 3660, frueher=True))


class RegelzeitBeiOffenerApp(unittest.TestCase):
    """Nachbesserung: Bei offener App fragt der Sekundentakt nach dem Ende der Regelarbeitszeit, sobald die Rückfrage möglich ist. Lag die Person
    gerade auf der Seite Stempeluhr, fragt die App nach dem Verlassen der Seite (vorher erst nach dem nächsten Öffnen); gefragt wird einmal je Uhr."""
    ATTRAPPEN = """let seite = "", blaetter = 0, offen = false, gehenGefragt = "", regelzeitPrueft = false;
const stempelDaten = {laeuft: true, start: "2026-11-30T12:00:00"}, sitzung = {l: () => null}, DEMO = {}, GEHEN_SPAETER = "x", MODUL_GEHEN = "gehen_vergessen";
const modulAn = () => true, gehenSchluessel = () => "k", gehenVergessen = () => true, nachRegelzeit = () => true, $ = () => null, hashTeile = () => ["", seite];
const blattOffen = () => offen, gehenSoll = async () => 480, gehenVergessenBlatt = () => { blaetter++; offen = true; }, pauseOffenPruefen = () => {};"""

    def lauf(self, seiten):
        """Führt regelzeitPruefen mit Attrappen aus, je Seite (Teil 2 der Adresse) ein Takt; ein offenes Blatt wird danach geschlossen.
        Rückgabe: Zahl der bisher geöffneten Blätter nach jedem Takt."""
        teile = [js_auszug(lesen("app.js"), n) for n in ("gehenVergessenPruefen", "regelzeitPruefen")]
        prog = "\n".join([self.ATTRAPPEN, *teile, f"""(async () => {{ const n = [];
for (const s of {json.dumps(seiten)}) {{ seite = s; await regelzeitPruefen(); n.push(blaetter); offen = false; }}
console.log(JSON.stringify(n)); }})();"""])
        lauf = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, encoding="utf-8")
        if lauf.returncode:
            raise AssertionError(lauf.stderr)
        return json.loads(lauf.stdout)

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_nach_der_seite_stempeluhr_wird_gefragt(self):
        self.assertEqual(self.lauf(["stempel", "stempel", "monat"]), [0, 0, 1])

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_einmal_je_uhr(self):
        self.assertEqual(self.lauf(["monat", "monat", "start"]), [1, 1, 1])


class RegelGehenHinweis(unittest.TestCase):
    """Regel gehen_hinweis_regelzeit: ja oder nein, ab Werk an; eine gespeicherte ungültige Angabe wird übersprungen."""

    def setUp(self):
        """Setzt die Einstellungen auf den Werkszustand zurück, auch nach dem Test."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()

    def test_ab_werk_an_und_abschaltbar(self):
        self.assertIs(konfig.fuer(HEUTE)[konfig.GEHEN_HINWEIS_REGELZEIT], True)
        konfig.setzen({konfig.GEHEN_HINWEIS_REGELZEIT: False})
        self.assertIs(konfig.fuer(HEUTE)[konfig.GEHEN_HINWEIS_REGELZEIT], False)

    def test_nur_ja_oder_nein(self):
        with self.assertRaises(konfig.KonfigFehler):
            konfig.setzen({konfig.GEHEN_HINWEIS_REGELZEIT: "nein"})


class RegelGehenHinweisDauer(unittest.TestCase):
    """Regel gehen_hinweis_min: nach wie vielen Minuten Laufzeit die App „Gehen vergessen?“ fragt (ab Werk 595 = 09:55, 1 bis 1440)."""

    def setUp(self):
        """Setzt die Einstellungen auf den Werkszustand zurück, auch nach dem Test."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()

    def test_ab_werk_0955_und_einstellbar(self):
        self.assertEqual(konfig.fuer(HEUTE)[konfig.GEHEN_HINWEIS_MIN], 595)
        konfig.setzen({konfig.GEHEN_HINWEIS_MIN: 120})
        self.assertEqual(konfig.fuer(HEUTE)[konfig.GEHEN_HINWEIS_MIN], 120)

    def test_grenzen_und_name(self):
        for falsch in (0, 1441, "x", True, 1.5):
            with self.assertRaises(konfig.KonfigFehler, msg=falsch):
                konfig.setzen({konfig.GEHEN_HINWEIS_MIN: falsch})
        self.assertIn(konfig.GEHEN_HINWEIS_MIN, konfig.EINSTELLUNG_NAMEN)

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_oberflaeche_fragt_nach_eingestellter_dauer(self):
        lauf = GehenNachRegelzeit().lauf
        mit = '{"gehen_hinweis_min": 120, "gehen_hinweis_regelzeit": false}'
        self.assertTrue(lauf("gehenVergessen()", "08:00", 2 * 3600 + 1, mit))
        self.assertFalse(lauf("gehenVergessen()", "08:00", 2 * 3600, mit))             # genau die Dauer: noch nicht
        ohne = '{"gehen_hinweis_regelzeit": false}'
        self.assertFalse(lauf("gehenVergessen()", "08:00", 5 * 3600, ohne))                                # ohne Wert: ab Werk 09:55
        self.assertFalse(lauf("gehenVergessen()", "08:00", 9 * 3600 + 55 * 60, ohne))
        self.assertTrue(lauf("gehenVergessen()", "08:00", 9 * 3600 + 55 * 60 + 1, ohne))
        self.assertEqual(lauf("gehenStufe()", "08:00", 9 * 3600 + 56 * 60, ohne), 1)               # erste Frage
        self.assertEqual(lauf("gehenStufe()", "08:00", 10 * 3600 + 1, ohne), 2)                    # letzte Frage um 10:00
        self.assertEqual(lauf("gehenStufe()", "08:00", 10 * 3600 + 1, '{"gehen_hinweis_min": 660}'), 1)   # Dauer über 10 Stunden: nur eine Stufe


class UrlaubVorschauBleiben(unittest.TestCase):
    """Urlaubsplanung: Die Vorschau nennt je Jahr, wie viele Tage danach bleiben (Resturlaub und nutzbarer angesparter Urlaub) und davon angespart.
    Feiertage, 24.12./31.12. und Wochenenden kosten keinen Tag; über den Jahreswechsel je Jahr ein eigener Stand."""
    HEUTE = date(2030, 1, 10)

    def setUp(self):
        """Setzt die Einstellungen zurück und legt eine Datenbank mit Urlaubskonto 2029 an."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        self.db = Db(os.path.join(ordner.name, "u.db"))
        self.db.konto_setzen(2029, 3)

    def jahre(self, art, von, bis):
        """Je Jahr der Eintrag der Vorschau."""
        return {j["jahr"]: j for j in planung.vorschau(self.db, art, date.fromisoformat(von), date.fromisoformat(bis), self.HEUTE)["jahre"]}

    def test_urlaub_bleiben_nur_erholungsurlaub(self):
        """Erholungsurlaub und Angesparter Urlaub sind getrennte Konten (Debugging 29.11.2026, urlaubsantrag): bleiben zählt das Konto 2029 nicht mit."""
        j = self.jahre("urlaub", "2030-03-04", "2030-03-08")[2030]                # Mo–Fr: 5 Tage
        self.assertEqual((j["neu"], j["vor"], j["nach"]), (5, 30, 25))
        self.assertEqual(j["bleiben"], 25)

    def test_angespart_bleibt_im_eigenen_konto(self):
        j = self.jahre("angespart", "2030-03-04", "2030-03-05")[2030]
        self.assertEqual((j["bleiben"], j["aus_konten"]), (1, "2 aus 2029"))     # 1 Tag im Konto 2029, der Erholungsurlaub zählt nicht mit

    def test_feiertage_und_jahreswechsel(self):
        """23.12.2030 bis 03.01.2031: 24.–26.12., 31.12. und 01.01. frei, dazu das Wochenende; 2030 drei Tage (23., 27., 30.), 2031 zwei (02., 03.)."""
        jahre = self.jahre("urlaub", "2030-12-23", "2031-01-03")
        self.assertEqual((jahre[2030]["neu"], jahre[2031]["neu"]), (3, 2))
        for j in jahre.values():
            self.assertEqual(j["bleiben"], j["nach"])

    def test_gleittag_ohne_urlaubsstand(self):
        j = self.jahre("gleittag", "2030-03-04", "2030-03-04")[2030]
        self.assertNotIn("bleiben", j)


if __name__ == "__main__":
    unittest.main()
