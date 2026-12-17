# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Bildprüfung als Workflow: werkzeuge/pruefen/bildpakete.py teilt die abweichenden Bilder eines Design-Laufs in Pakete je Zustand,
werkzeuge/pruefen/bildpruefung.workflow.js bekommt sie über args."""
import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

try:
    from werkzeuge.pruefen import bildpakete
except ImportError:                                                # fehlt in der Weitergabe-Kopie
    bildpakete = None

WURZEL = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
VORLAGE = os.path.join(WURZEL, "werkzeuge", "pruefen", "bildpruefung.workflow.js")


def _schreiben(pfad, inhalt):
    """Schreibt den Inhalt in die Datei und legt fehlende Ordner an."""
    os.makedirs(os.path.dirname(pfad), exist_ok=True)
    with open(pfad, "w", encoding="utf-8") as f:
        f.write(inhalt)


@unittest.skipIf(bildpakete is None, "nur im Quellprojekt")
class Pakete(unittest.TestCase):
    """Pakete: jedes Bild genau einmal, höchstens PAKET_GROESSE je Paket, ein Zustand bleibt zusammen, gleiche Eingabe gleiche Teilung."""

    def namen(self, zustand, zahl):
        """Liefert zahl erfundene Bildnamen für den Zustand."""
        return [f"k{i:02}--{zustand}.jpg" for i in range(zahl)]

    def test_zustand_bleibt_zusammen(self):
        namen = self.namen("start", 6) + self.namen("monat", 20) + self.namen("urlaub", 3)
        pakete = bildpakete.pakete(list(reversed(namen)))
        self.assertEqual(sorted(n for p in pakete for n in p), sorted(namen))
        self.assertTrue(all(len(p) <= bildpakete.PAKET_GROESSE for p in pakete))
        for zustand in ("start", "monat", "urlaub"):
            self.assertEqual(sum(any(n.endswith(f"--{zustand}.jpg") for n in p) for p in pakete), 1, zustand)
        self.assertEqual(pakete, bildpakete.pakete(namen))

    def test_grosser_zustand_wird_geteilt(self):
        namen = self.namen("tag", 50)
        pakete = bildpakete.pakete(namen)
        self.assertEqual([len(p) for p in pakete], [22, 22, 6])
        self.assertEqual(bildpakete.pakete([]), [])

    def test_zustand_mit_unterordner_im_namen(self):
        self.assertEqual(bildpakete.zustand("handy-375-dunkel--leer-sync-blatt.jpg"), "leer-sync-blatt")

    def test_kacheln_gehoeren_zum_zustand(self):
        """Kacheln einer hohen Seite (<Name>--teil<N>.jpg, 09.12.2026) zählen zu ihrem Zustand und bleiben im selben Paket."""
        self.assertEqual(bildpakete.zustand("handy-390-hell--hilfe-aufgeklappt--teil2.jpg"), "hilfe-aufgeklappt")
        namen = [f"k--hilfe-aufgeklappt--teil{i}.jpg" for i in (1, 2, 3)] + self.namen("start", 20)
        self.assertEqual(sum(any("--teil" in n for n in p) for p in bildpakete.pakete(namen)), 1)


class Ablage(unittest.TestCase):
    """Erfundene Läufe r1 (Bezug) und r2 unter build/design-runde, Aufruf von main mit HIER auf dem Testordner."""

    def setUp(self):
        """Legt zwei erfundene Läufe r1 und r2 mit gleichen, geänderten, neuen und weggefallenen Bildern in einem Temp-Ordner an."""
        self.hier = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.hier, True)
        self.runden = os.path.join(self.hier, "build", "design-runde")
        for name, alt, neu in (("a--gleich.jpg", "1", "1"), ("a--anders.jpg", "1", "2"), ("a--neu.jpg", None, "3"), ("a--weg.jpg", "4", None),
                               ("a--anders.txt", "x", "y")):
            if alt is not None:
                _schreiben(os.path.join(self.runden, "r1", name), alt)
            if neu is not None:
                _schreiben(os.path.join(self.runden, "r2", name), neu)
        _schreiben(os.path.join(self.runden, "r2", "geaendert.txt"), "a--neu.jpg\n\n")

    def starten(self, *argumente):
        """Ruft bildpakete.main mit den Argumenten im Temp-Ordner auf und liefert (Rückgabe, JSON der Ausgabe oder None, Fehlertext)."""
        with mock.patch.object(bildpakete, "HIER", self.hier), contextlib.redirect_stdout(io.StringIO()) as aus, \
                contextlib.redirect_stderr(io.StringIO()) as fehler:
            code = bildpakete.main(list(argumente))
        return code, (json.loads(aus.getvalue()) if aus.getvalue() else None), fehler.getvalue()


@unittest.skipIf(bildpakete is None, "nur im Quellprojekt")
class Abweichend(Ablage):
    """Welche Bilder angesehen werden: gegen einen Bezug bytegleich verglichen, ohne Bezug die Liste geaendert.txt des Laufs."""

    def test_gegen_bezug(self):
        """Anders oder nur im Lauf: ansehen; gleich: nicht; nur im Bezug: eigene Liste; Texte zählen nicht."""
        code, daten, _ = self.starten("r2", "--bezug", "r1", "--absicht", "Knopf rund")
        self.assertEqual(code, 0)
        self.assertEqual(daten["pakete"], [["a--anders.jpg", "a--neu.jpg"]])
        self.assertEqual(daten["nur_im_bezug"], ["a--weg.jpg"])
        self.assertEqual((daten["neu"], daten["alt"], daten["absicht"]),
                         (os.path.join(self.runden, "r2").replace(os.sep, "/"), os.path.join(self.runden, "r1").replace(os.sep, "/"), "Knopf rund"))

    def test_bezug_ist_der_letzte_gruene(self):
        _schreiben(os.path.join(self.runden, "letzter_gruener.txt"), "r1\n")
        code, daten, _ = self.starten(os.path.join(self.runden, "r2"))
        self.assertEqual((code, daten["pakete"]), (0, [["a--anders.jpg", "a--neu.jpg"]]))

    def test_gemerkter_bezug_fehlt(self):
        """Gibt es den gemerkten grünen Lauf nicht mehr: zurück auf geaendert.txt (ein genannter --bezug, der fehlt, bleibt ein Fehler)."""
        _schreiben(os.path.join(self.runden, "letzter_gruener.txt"), "weg"+chr(10))
        code, daten, _ = self.starten("r2")
        self.assertEqual((code, daten["pakete"]), (0, [["a--neu.jpg"]]))

    def test_gemerkter_name_ungueltig(self):
        """Ein gemerkter Name, der kein Ordnername nach pruef_design.RUNDE_NAME ist (etwa ein Pfad aus der Ablage hinaus), zählt nicht: zurück auf geaendert.txt."""
        _schreiben(os.path.join(self.runden, "letzter_gruener.txt"), "../design-runde/r1" + chr(10))
        code, daten, _ = self.starten("r2")
        self.assertEqual((code, daten["pakete"]), (0, [["a--neu.jpg"]]))

    def test_ohne_bezug_die_liste_des_laufs(self):
        """Ohne Bezug: geaendert.txt (gegen doku/design/referenz), alt ist dann der Referenz-Ordner."""
        code, daten, _ = self.starten("r2")
        self.assertEqual((code, daten["pakete"]), (0, [["a--neu.jpg"]]))
        self.assertTrue(daten["alt"].endswith("doku/design/referenz"))

    def test_lauf_fehlt(self):
        for argumente in (("gibts-nicht",), ("r2", "--bezug", "gibts-nicht"), ()):
            code, daten, fehler = self.starten(*argumente)
            self.assertEqual((code, daten), (2, None), argumente)
            self.assertTrue(fehler, argumente)


class Vorlage(unittest.TestCase):
    """Die Workflow-Vorlage nimmt Ordner, Absicht und Pakete aus args, enthält keinen festen Pfad und trägt den Urheberhinweis."""

    @unittest.skipUnless(os.path.isfile(VORLAGE), "nur im Quellprojekt")
    def test_vorlage(self):
        with open(VORLAGE, encoding="utf-8") as f:
            text = f.read()
        for teil in ("args.neu", "args.alt", "args.absicht", "args.pakete", "args.ordner", "args.anzusehen", "args.gruppen", "Grund", "Erstellt mit Unterstützung von KI (Claude, Anthropic)", "export const meta"):
            self.assertIn(teil, text)
        self.assertNotRegex(text, r"[A-Za-z]:[/\\]")


MJS = os.path.join(WURZEL, "werkzeuge", "pruefen", "pruef_design.mjs")
OBEN_375 = [0, 0, 375, 40, 375, 800, 375, 800]                  # Kasten x0, y0, x1, y1, Breite und Höhe alt, Breite und Höhe neu


@unittest.skipIf(bildpakete is None, "nur im Quellprojekt")
class Gruppen(unittest.TestCase):
    """Gruppen nach Ursache (erfundene Lauf-Daten): erst gleiche Textänderung, dann gleiche Stelle (Kasten aus dem Lauf, relativ zur Seite,
    mit Höhenänderung), sonst gleicher Zustand. Jedes Bild in genau einer Gruppe, kein Verketten."""

    def setUp(self):
        """Legt Temp-Ordner für neue und alte Bilder und eine leere Sammlung der Kästen an."""
        self.hier = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.hier, True)
        self.neu, self.alt = os.path.join(self.hier, "neu"), os.path.join(self.hier, "alt")
        self.kaesten = {}

    def bild(self, name, text_alt="a", text_neu="a", kasten=None):
        """Ein abweichendes Bild, Text neben dem Bild in beiden Ablagen (None: fehlt), kasten wie OBEN_375 (gegen den Bezug)."""
        _schreiben(os.path.join(self.alt, name), "alt")
        _schreiben(os.path.join(self.neu, name), "neu")
        for ordner, text in ((self.alt, text_alt), (self.neu, text_neu)):
            if text is not None:
                _schreiben(os.path.join(ordner, name[:-4] + ".txt"), text)
        if kasten:
            self.kaesten[name] = {"bezug": kasten, "referenz": None}
        return name

    def kasten_datei(self, bezug="alt"):
        """kaesten-1.json wie von pruef_design.mjs: Name des Bezugs (Ordnername von self.alt) und Kasten je Bild."""
        _schreiben(os.path.join(self.neu, "kaesten-1.json"), json.dumps({"bezug": bezug, "bilder": self.kaesten}))

    def gruppen(self, namen):
        """Schreibt die Kasten-Datei und liefert die Gruppen für die Namen."""
        self.kasten_datei()
        return bildpakete.gruppieren(namen, self.neu, self.alt, "bezug")

    def test_merkmale_der_kombination(self):
        self.assertEqual(bildpakete.merkmale("web-768-stil-klar-dunkel--tag.jpg"), ("web", 768, "klar", "dunkel"))
        self.assertEqual(bildpakete.merkmale("handy-375-hell--leer-sync-blatt.jpg"), ("handy", 375, "", "hell"))

    def test_gleicher_zustand_ohne_kasten(self):
        """Alter Lauf ohne Kasten-Datei, Text gleich: je Zustand eine Gruppe über alle Kombinationen."""
        namen = [self.bild(f"{k}--tag.jpg") for k in ("handy-375-hell", "web-1280-dunkel")] + [self.bild("handy-375-hell--monat.jpg")]
        gruppen = bildpakete.gruppieren(namen, self.neu, self.alt, "bezug")
        self.assertEqual(sorted(g["mitglieder"] for g in gruppen),
                         [["handy-375-hell--monat.jpg"], ["handy-375-hell--tag.jpg", "web-1280-dunkel--tag.jpg"]])
        self.assertEqual({g["grund"] for g in gruppen}, {"zustand"})

    def test_gleiche_textaenderung_ueber_zustaende(self):
        namen = [self.bild(f"handy-375-hell--{z}.jpg", "Bis 31.03.\nRest", "Bis 31.03..\nRest") for z in ("tag", "monat")]
        namen.append(self.bild("handy-375-hell--jahr.jpg", "x", "y"))
        gruppen = self.gruppen(namen)
        self.assertEqual(sorted(len(g["mitglieder"]) for g in gruppen), [1, 2])
        self.assertEqual({g["grund"] for g in gruppen}, {"text"})

    def test_schrift_abdruck_zaehlt_nicht_als_textaenderung(self):
        """Der Abschnitt ‹Schrift› (Text-Maske, Lage je Textknoten) unterscheidet sich je Seite; nur der Text davor gruppiert, sonst fiele dieselbe
        Textänderung auf zwei Seiten in zwei Gruppen."""
        namen = [self.bild(f"handy-375-hell--{z}.jpg", f"Bis 31.03.\n‹Schrift›\n{n} 10 16px", f"Bis 31.03..\n‹Schrift›\n{n} 11 16px")
                 for z, n in (("tag", 1), ("monat", 2))]
        gruppen = self.gruppen(namen)
        self.assertEqual([len(g["mitglieder"]) for g in gruppen], [2])
        self.assertEqual(bildpakete.textaenderung(self.neu, self.alt, namen[0]), ("-Bis 31.03.", "+Bis 31.03.."))

    def test_gleiche_stelle_relativ_zur_seite(self):
        """Gleiche Stelle bei anderer Breite (relativ) und anderem Zustand: eine Gruppe; andere Stelle oder geänderte Höhe: eigene Gruppe."""
        oben = [self.bild("handy-375-hell--tag.jpg", kasten=OBEN_375), self.bild("handy-768-hell--monat.jpg", kasten=[0, 0, 768, 40, 768, 800, 768, 800])]
        unten = self.bild("handy-375-hell--jahr.jpg", kasten=[0, 760, 375, 800, 375, 800, 375, 800])
        laenger = self.bild("handy-375-hell--woche.jpg", kasten=[0, 0, 375, 40, 375, 800, 375, 900])
        gruppen = self.gruppen(oben + [unten, laenger])
        self.assertEqual(sorted(g["mitglieder"] for g in gruppen), sorted([oben, [unten], [laenger]]))
        self.assertEqual({g["grund"] for g in gruppen}, {"stelle"})

    def test_web_und_handy_getrennt(self):
        namen = [self.bild("handy-375-hell--tag.jpg", kasten=OBEN_375), self.bild("web-1280-hell--monat.jpg", kasten=[0, 0, 1280, 40, 1280, 800, 1280, 800])]
        self.assertEqual(len(self.gruppen(namen)), 2)

    def test_rangfolge_text_vor_stelle_kein_verketten(self):
        """B teilt Text und Stelle mit A, die Stelle auch mit C: B gehört zur Textgruppe, A und C werden nicht über B verkettet."""
        a = self.bild("handy-375-hell--a.jpg", "x", "y", kasten=OBEN_375)
        b = self.bild("handy-375-hell--b.jpg", "x", "y", kasten=OBEN_375)
        c = self.bild("handy-375-hell--c.jpg", kasten=OBEN_375)
        gruppen = self.gruppen([a, b, c])
        self.assertEqual(sorted((g["grund"], g["mitglieder"]) for g in gruppen), [("stelle", [c]), ("text", [a, b])])

    def test_gleicher_text_an_anderer_stelle_getrennt(self):
        """Gleiche Textänderung, Kasten oben und unten: zwei Textgruppen; Bilder ohne Kasten bilden eine eigene Textgruppe (kein Anhängen an eine Stelle)."""
        oben = self.bild("handy-375-hell--a.jpg", "x", "y", kasten=OBEN_375)
        unten = self.bild("handy-375-hell--b.jpg", "x", "y", kasten=[0, 760, 375, 800, 375, 800, 375, 800])
        ohne = [self.bild(f"handy-375-hell--{z}.jpg", "x", "y") for z in ("c", "d")]
        gruppen = self.gruppen([oben, unten] + ohne)
        self.assertEqual(sorted((g["grund"], g["mitglieder"]) for g in gruppen), [("text", [oben]), ("text", [unten]), ("text", ohne)])

    def test_kasten_gegen_anderen_bezug_verworfen(self):
        """Lief der Lauf gegen einen anderen Bezug als hier: Warnung, der Kasten „bezug“ zählt nicht (der Kasten „referenz“ bleibt)."""
        namen = [self.bild(f"handy-375-hell--{z}.jpg", kasten=OBEN_375) for z in ("a", "b")]
        self.kaesten[namen[0]]["referenz"] = OBEN_375
        self.kasten_datei(bezug="anderer")
        with contextlib.redirect_stderr(io.StringIO()) as fehler:
            gruppen = bildpakete.gruppieren(namen, self.neu, self.alt, "bezug")
        self.assertEqual(sorted(g["grund"] for g in gruppen), ["zustand", "zustand"])
        self.assertIn("anderer", fehler.getvalue())
        with contextlib.redirect_stderr(io.StringIO()) as fehler:
            self.assertEqual([g["grund"] for g in bildpakete.gruppieren(namen[:1], self.neu, self.alt, "referenz")], ["stelle"])
        self.assertEqual(fehler.getvalue(), "")

    def test_kasten_datei_ohne_bezugsname(self):
        """Datei ohne Bezugsname (Format vor dem Bezugsnamen): gegen einen Bezug verworfen mit Warnung, kein Absturz."""
        n = self.bild("handy-375-hell--tag.jpg", kasten=OBEN_375)
        _schreiben(os.path.join(self.neu, "kaesten-1.json"), json.dumps(self.kaesten))
        with contextlib.redirect_stderr(io.StringIO()) as fehler:
            self.assertEqual([g["grund"] for g in bildpakete.gruppieren([n], self.neu, self.alt, "bezug")], ["zustand"])
        self.assertIn("kaesten-1.json", fehler.getvalue())

    def test_kasten_nur_gegen_den_passenden_vergleich(self):
        """Ohne Bezug zählt der Kasten gegen die Referenz; fehlt er dort, entscheidet der Zustand."""
        n = self.bild("handy-375-hell--tag.jpg", kasten=OBEN_375)
        self.kasten_datei()
        self.assertEqual([g["grund"] for g in bildpakete.gruppieren([n], self.neu, self.alt, "referenz")], ["zustand"])

    def test_text_fehlt(self):
        """Ohne .txt in einer Ablage keine Textänderung: dann Stelle oder Zustand."""
        n = self.bild("handy-375-hell--tag.jpg", text_alt=None, text_neu="neu")
        self.assertEqual([g["grund"] for g in self.gruppen([n])], ["zustand"])

    def test_vertreter_und_randfaelle(self):
        """Vertreter plus kleinste und größte Breite (als Zahl), hell und dunkel, je abweichendem Stil ein Bild; weniger als alle."""
        kombis = ["handy-375-hell", "handy-375-dunkel", "handy-390-hell", "handy-1920-hell", "handy-360-dunkel", "handy-375-stil-klar-hell",
                  "handy-375-stil-klar-dunkel", "handy-375-stil-terminal-hell", "handy-430-hell", "handy-768-dunkel"]
        namen = sorted(self.bild(f"{k}--tag.jpg") for k in kombis)
        [gruppe] = self.gruppen(namen)
        ansehen = gruppe["ansehen"]
        self.assertTrue(set(ansehen) <= set(namen))
        self.assertIn(namen[0], ansehen)
        for k in ("handy-360-dunkel", "handy-1920-hell"):
            self.assertIn(f"{k}--tag.jpg", ansehen)
        self.assertEqual({bildpakete.merkmale(n)[3] for n in ansehen}, {"hell", "dunkel"})
        self.assertEqual({bildpakete.merkmale(n)[2] for n in ansehen} - {""}, {"klar", "terminal"})
        self.assertLess(len(ansehen), len(namen))
        self.assertEqual(ansehen, sorted(set(ansehen)))

    def test_je_zustand_ein_bild_ansehen(self):
        """Eine Gruppe über mehrere Zustände (gleicher Text): aus jedem Zustand mindestens ein Bild ansehen."""
        namen = [self.bild(f"{k}--{z}.jpg", "x", "y") for z in ("a", "b", "c") for k in ("handy-375-hell", "handy-390-hell", "handy-430-hell")]
        [gruppe] = self.gruppen(namen)
        self.assertEqual({bildpakete.zustand(n) for n in gruppe["ansehen"]}, {"a", "b", "c"})

    def test_fast_ganze_seite_ist_keine_stelle(self):
        """Ein Kasten über mehr als STELLE_ANTEIL der Seite (etwa eine globale Änderung) ist keine Stelle: dann entscheidet der Zustand."""
        namen = [self.bild(f"handy-375-hell--{z}.jpg", kasten=[0, 0, 375, 800, 375, 800, 375, 800]) for z in ("a", "b")]
        self.assertEqual(sorted(g["grund"] for g in self.gruppen(namen)), ["zustand", "zustand"])

    def test_zaehlpruefung(self):
        """Fehlt ein Bild, steht eins doppelt (auch bei gleicher Summe) oder ist eins zu viel: Abbruch."""
        namen = ["a--x.jpg", "b--x.jpg"]
        bildpakete.zaehlen([["a--x.jpg"], ["b--x.jpg"]], namen)
        for falsch in ([["a--x.jpg"]], [["a--x.jpg", "a--x.jpg"]], [["a--x.jpg", "b--x.jpg", "c--x.jpg"]]):
            with self.assertRaises(bildpakete.Zaehlfehler, msg=falsch):
                bildpakete.zaehlen(falsch, namen)


@unittest.skipIf(bildpakete is None, "nur im Quellprojekt")
class GruppenAusgabe(Ablage):
    """--gruppen: Dateien im Unterordner der Ablage (Liste je Gruppe, Pakete zum Ansehen je höchstens 30, Übersicht), auf stdout Zahlen, Ordner und
    die Pakete zum Ansehen als args für die Workflow-Vorlage. Die Zählprüfung liest die geschriebenen Listen zurück."""

    def setUp(self):
        """Legt 40 geänderte Bilder in r1 und r2 an und merkt den Ordner der Gruppen."""
        super().setUp()
        for i in range(40):
            for lauf, inhalt in (("r1", "1"), ("r2", "2")):
                _schreiben(os.path.join(self.runden, lauf, f"handy-{360 + i}-hell--z{i % 2}.jpg"), inhalt)
        self.ziel = os.path.join(self.runden, "r2", bildpakete.GRUPPEN_ORDNER)

    def zeilen(self, datei):
        """Liefert die nicht leeren Zeilen einer Datei im Ordner der Gruppen."""
        with open(os.path.join(self.ziel, datei), encoding="utf-8") as f:
            return [z.strip() for z in f if z.strip()]

    def paket(self, datei):
        """Zeilen einer Paketdatei als (Bild, Gruppenliste, Mitglieder der Gruppe, Grund)."""
        return [tuple(z.split("\t")) for z in self.zeilen(datei)]

    def test_dateien_und_zahlen(self):
        _schreiben(os.path.join(self.ziel, "gruppe-999.txt"), "alt\n")      # Rest eines früheren Aufrufs
        code, daten, _ = self.starten("r2", "--bezug", "r1", "--gruppen")
        self.assertEqual(code, 0)
        listen = sorted(n for n in os.listdir(self.ziel) if n.startswith("gruppe-"))
        self.assertNotIn("gruppe-999.txt", listen)
        mitglieder = [m for n in listen for m in self.zeilen(n)]
        self.assertEqual(sorted(mitglieder), sorted(["a--anders.jpg", "a--neu.jpg"] + [f"handy-{360 + i}-hell--z{i % 2}.jpg" for i in range(40)]))
        self.assertEqual((daten["abweichend"], daten["gruppen"], daten["ordner"]), (42, len(listen), self.ziel.replace(os.sep, "/")))
        dateien = sorted(n for n in os.listdir(self.ziel) if n.startswith("paket-"))
        self.assertEqual(daten["pakete"], [f"{daten['ordner']}/{n}" for n in dateien])
        pakete = [self.paket(n) for n in dateien]
        self.assertTrue(all(0 < len(p) <= 30 for p in pakete))
        self.assertEqual(daten["anzusehen"], sum(map(len, pakete)))
        self.assertLess(daten["anzusehen"], daten["abweichend"])
        with open(os.path.join(self.ziel, bildpakete.UEBERSICHT), encoding="utf-8") as f:
            uebersicht = json.load(f)
        self.assertEqual(sum(g["mitglieder"] for g in uebersicht), 42)
        je_liste = {g["liste"]: (str(g["mitglieder"]), g["grund"]) for g in uebersicht}
        for bild, liste, zahl, grund in (z for p in pakete for z in p):
            self.assertEqual(je_liste[liste], (zahl, grund), bild)
            self.assertIn(bild, self.zeilen(liste))

    def test_stdout_ohne_bildnamen(self):
        """Mit --gruppen nur Ordner, Zahlen und Paketdateien auf stdout; Bilder nur im Bezug als Zahl, die Namen in einer Datei."""
        with mock.patch.object(bildpakete, "HIER", self.hier), contextlib.redirect_stdout(io.StringIO()) as aus, \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(bildpakete.main(["r2", "--bezug", "r1", "--gruppen"]), 0)
        self.assertNotIn(".jpg", aus.getvalue())
        self.assertEqual(json.loads(aus.getvalue())["nur_im_bezug"], 1)
        self.assertEqual(self.zeilen(bildpakete.NUR_IM_BEZUG), ["a--weg.jpg"])

    def test_fehlende_gruppenliste_zaehlt_leer(self):
        """Fehlt eine geschriebene Gruppenliste beim Zurücklesen: Zählprüfung scheitert sauber mit Rückgabe 3, kein Absturz."""
        echt = bildpakete._liste_schreiben
        ohne_erste = lambda pfad, namen: None if pfad.endswith("gruppe-001.txt") else echt(pfad, namen)
        with mock.patch.object(bildpakete, "_liste_schreiben", ohne_erste):
            code, daten, fehler = self.starten("r2", "--bezug", "r1", "--gruppen")
        self.assertEqual((code, daten), (3, None))
        self.assertIn("Zählprüfung", fehler)
        self.assertFalse(os.path.exists(self.ziel))

    def test_zaehlfehler_bricht_ab(self):
        echt = bildpakete.gruppieren
        with mock.patch.object(bildpakete, "gruppieren", lambda *a: echt(*a)[1:]):
            code, daten, fehler = self.starten("r2", "--bezug", "r1", "--gruppen")
        self.assertEqual((code, daten), (3, None))
        self.assertIn("Zählprüfung", fehler)
        self.assertFalse(os.path.exists(self.ziel))                  # keine halben Listen als Schnittstelle liegen lassen

    def test_ohne_option_wie_bisher(self):
        code, daten, _ = self.starten("r2", "--bezug", "r1")
        self.assertEqual(code, 0)
        self.assertNotIn("gruppen", daten)
        self.assertFalse(os.path.exists(self.ziel))


class KastenAblage(unittest.TestCase):
    """pruef_design.mjs legt je Teil den Kasten der Abweichung (gegen Referenz und Bezug) als kaesten-<Teil>.json in die Ablage der Runde."""

    @unittest.skipUnless(os.path.isfile(MJS), "nur im Quellprojekt")
    def test_mjs_schreibt_kaesten(self):
        with open(MJS, encoding="utf-8") as f:
            text = f.read()
        self.assertIn("kaesten-${TEIL}.json", text)
        self.assertIn("kaesten.push([name, {referenz: kastenVon(v), bezug: kastenVon(vRunde)}])", text)
        self.assertIn("JSON.stringify({bezug: BEZUG_NAME, bilder: Object.fromEntries(kaesten)})", text)   # bildpakete verwirft Kästen gegen einen anderen Bezug
        self.assertRegex(text, r"const ergebnisListen = \(\) => \[[^\]]*geaendert, kaesten")   # verworfene Versuche nehmen ihren Kasten mit zurück
        self.assertTrue(bildpakete is None or bildpakete.KASTEN_DATEIEN == "kaesten-*.json")


PRUEF_DESIGN = os.path.join(WURZEL, "pruef_design.py")


class AblageKommentare(unittest.TestCase):
    """Die Kommentare zur Ablage in pruef_design.py nennen auch die Kasten-Dateien (kaesten-*.json, bleiben für bildpakete --gruppen)."""

    @unittest.skipUnless(os.path.isfile(PRUEF_DESIGN), "nur im Quellprojekt")
    def test_kommentare_nennen_kaesten(self):
        with open(PRUEF_DESIGN, encoding="utf-8") as f:
            zeilen = f.read().splitlines()
        for anfang in ("RUNDEN = ", "GEAENDERT_TEIL = "):
            [zeile] = [z for z in zeilen if z.startswith(anfang)]
            self.assertIn("kaesten-*.json", zeile, anfang)


if __name__ == "__main__":
    unittest.main()
