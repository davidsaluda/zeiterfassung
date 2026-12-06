# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Monatsnachweis (Ausgabe-Teil): Inhalt je Tagesart, Summen von Hand gerechnet, Monatslängen, Jahreswechsel, Zeitformat,
Schutz gegen Formeln und Steuerzeichen, Umbruch langer Anmerkungen, Aufbau der PDF- und Word-Datei. Nur erfundene Tage."""
import io
import os
import re
import tempfile
import unittest
import zipfile
import zlib
import xml.etree.ElementTree as ET
from datetime import date

from ausgabe import dokument
from kern import zeit
from daten.db import Db
from kern.regeln import Abschnitt

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
NULL_START = {"ho_min": 0, "dst_min": 0, "urlaub": 0, "gleittage": 0, "krank": 0, "kind_krank": 0, "gleitzeit_min": 0, "freizeit_min": 0}
KOPF = {"name": "Erika Muster", "arbeitgeber": "Beispiel-Arbeitgeber", "personalnummer": "12345"}
VERBOTEN = re.compile(r"\b(krank\w*|quote|homeoffice|ho|büro|dienststelle)\b", re.I)


def neue_db() -> Db:
    """Leere Datenbank in einem eigenen Temp-Ordner (nie die echte)."""
    return Db(os.path.join(tempfile.mkdtemp(), "t.db"))


def januar_2027(db: Db) -> None:
    """Prüfmonat Januar 2027 (31 Tage, 1.1. Neujahr Fr, 6.1. Heilige Drei Könige Mi): je Tagesart ein Tag."""
    s = db.tag_setzen
    s(date(2027, 1, 4), 480, 0, "", "Projekt A")                       # HO 8:00
    s(date(2027, 1, 5), 0, 450, "", "")                                # Büro 7:30
    s(date(2027, 1, 7), 240, 225, "", "")                              # HO 4:00 + Büro 3:45 = 7:45
    s(date(2027, 1, 8), 0, 0, "urlaub", "Ostsee")
    s(date(2027, 1, 11), 0, 0, "angespart", "")
    s(date(2027, 1, 12), 0, 0, "gleittag", "")
    s(date(2027, 1, 13), 0, 0, "krank", "Grippe")
    s(date(2027, 1, 14), 0, 0, "krank_attest", "")
    s(date(2027, 1, 15), 180, 0, "krank_dienst", "Arzt")               # 3:00 gearbeitet, Rest aufgefüllt
    s(date(2027, 1, 18), 0, 0, "freizeit", "")
    s(date(2027, 1, 19), 240, 0, "", "", kommen=1320, gehen=1560, pause=0)   # 22:00 bis 02:00 am Folgetag
    s(date(2027, 1, 20), 0, 0, "", "Fortbildung geplant")             # 0 Minuten, nur Anmerkung
    s(date(2027, 1, 21), 0, 480, "", "", kommen=480, gehen=990, pause=30)    # 8:00 bis 16:30, 0:30 Pause
    s(date(2027, 1, 23), 0, 0, "freizeit", "")                         # Samstag: kein Soll-Tag, zählt nicht
    s(date(2027, 1, 24), 0, 0, "urlaub", "")                           # Sonntag: kein Werktag, zählt nicht
    s(date(2027, 1, 25), 0, 0, "familientag", "")
    s(date(2027, 1, 26), 0, 0, "elternzeit", "")


def docx_texte(daten: bytes) -> list:
    """Alle Texte (w:t) aus word/document.xml, geparst (hebt die XML-Maskierung auf)."""
    with zipfile.ZipFile(io.BytesIO(daten)) as z:
        wurzel = ET.fromstring(z.read("word/document.xml"))
    return [t.text or "" for t in wurzel.iter(W + "t")]


def pdf_seiten(daten: bytes) -> int:
    """Seitenzahl aus dem Seitenbaum des PDF."""
    return int(re.search(rb"/Type /Pages /Kids \[[^\]]*\] /Count (\d+)", daten).group(1))


def pdf_texte(daten: bytes) -> list:
    """Alle Textstücke (Tj) aller Seiten in Zeichenreihenfolge."""
    return [t for seite in pdf_seitentexte(daten) for t in seite]


def pdf_seitentexte(daten: bytes) -> list:
    """Textstücke (Tj) je Seite in Zeichenreihenfolge (Inhalte sind mit zlib gepackt; die Seiten stehen in ihrer Reihenfolge in der Datei)."""
    seiten = []
    for roh in re.findall(rb"stream\n(.*?)\nendstream", daten, re.S):
        inhalt = zlib.decompress(roh).decode("latin-1")
        seiten.append([t.replace("\\(", "(").replace("\\)", ")").replace("\\\\", "\\") for t in re.findall(r"\((.*?)(?<!\\)\) Tj", inhalt)])
    return seiten


class Inhalt(unittest.TestCase):
    """Inhalt je Tagesart und Summen im Januar 2027."""

    @classmethod
    def setUpClass(cls):
        """Einmal den Prüfmonat anlegen und auswerten."""
        cls.db = neue_db()
        januar_2027(cls.db)
        cls.d = dokument.nachweis_daten(cls.db, 2027, 1, KOPF)
        cls.tag = {z["datum"]: z for z in cls.d["tage"]}

    def zeile(self, tag: int) -> dict:
        """Tageszeile des Januar 2027."""
        return self.tag[date(2027, 1, tag).isoformat()]

    def pruefe(self, tag: int, stunden: str, anmerkung: str):
        """Stunden und Anmerkung eines Tages."""
        z = self.zeile(tag)
        self.assertEqual((z["stunden"], z["anmerkung"]), (stunden, anmerkung), tag)

    def test_alle_kalendertage(self):
        self.assertEqual(len(self.d["tage"]), 31)
        self.assertEqual((self.d["jahr"], self.d["monat"], self.d["name"]), (2027, 1, "Januar"))

    def test_arbeitstage(self):
        self.pruefe(4, "08:00", "Projekt A")
        self.pruefe(5, "07:30", "")
        self.pruefe(7, "07:45", "")                                    # HO und Büro zusammen, ohne Trennung

    def test_urlaub_gleittag_freizeit(self):
        self.pruefe(8, "", "Erholungsurlaub · Ostsee")
        self.pruefe(11, "", "Angesparter Urlaub")                      # nie mit Erholungsurlaub verwechseln (Entscheidung 29.11.2026)
        self.pruefe(12, "", "Gleittag (Überstundenabbau)")
        self.pruefe(18, "", "Freizeitausgleich (Überstundenabbau)")
        self.pruefe(25, "", "Familientag")
        self.pruefe(26, "", "Elternzeit")

    def test_kranktage_abwesend_ohne_notiz(self):
        self.pruefe(13, "", "abwesend")                                # „Grippe“ fehlt
        self.pruefe(14, "", "abwesend")
        self.pruefe(15, "03:00", "")                                   # Krank im Dienst: nur gearbeitete Zeit, ohne „Arzt“

    def test_feiertag_und_wochenende_grau(self):
        self.pruefe(1, "", "Neujahr")
        self.pruefe(6, "", "Heilige Drei Könige")
        self.assertTrue(self.zeile(1)["frei"])
        self.assertTrue(self.zeile(2)["frei"])                         # Samstag
        self.assertTrue(self.zeile(3)["frei"])                         # Sonntag
        self.assertFalse(self.zeile(4)["frei"])
        bl = dokument.nachweis_dokument(self.d)
        zeilen = bl[3][2]
        self.assertEqual([dokument._frei_zeile(z) for z in zeilen[:7]], [True, True, True, False, False, True, False])

    def test_tag_ohne_eintrag_leer(self):
        self.pruefe(22, "", "")
        self.assertEqual((self.zeile(22)["kommen"], self.zeile(22)["gehen"], self.zeile(22)["pause"]), ("", "", ""))

    def test_null_minuten(self):
        self.pruefe(20, "", "Fortbildung geplant")

    def test_mitternacht(self):
        z = self.zeile(19)
        self.assertEqual((z["kommen"], z["gehen"], z["pause"], z["stunden"]), ("22:00", "02:00 (+1)", "00:00", "04:00"))

    def test_beginn_und_ende(self):
        z = self.zeile(21)
        self.assertEqual((z["kommen"], z["gehen"], z["pause"], z["stunden"]), ("08:00", "16:30", "00:30", "08:00"))
        self.assertEqual((self.zeile(4)["kommen"], self.zeile(4)["gehen"]), ("", ""))   # Tag ohne Uhrzeit

    def test_gehen_nach_mitternacht_bleibt_zahlspalte(self):
        bl = dokument.nachweis_dokument(self.d, mit_zeiten=True)
        self.assertEqual(dokument._zahlspalten(bl[3][1], bl[3][2]), {1, 2, 3, 4})   # Kommen, Gehen (mit „(+1)“), Pause, Stunden

    def test_summen_von_hand(self):
        # Stunden: 480 + 450 + 465 + 180 + 240 + 480 = 2295 Minuten = 38:15
        # Urlaub: 8.1. (24.1. ist Sonntag) = 1; Angesparter Urlaub getrennt: 11.1. = 1; Gleittage: 12.1. = 1; Freizeitausgleich: 18.1. (23.1. ist Samstag) = 1
        self.assertEqual(self.d["summe"], {"stunden": "38:15", "urlaub": 1, "angespart": 1, "gleittage": 1, "freizeit": 1})

    def test_spalten_ohne_und_mit_zeiten(self):
        ohne = dokument.nachweis_dokument(self.d)
        mit = dokument.nachweis_dokument(self.d, mit_zeiten=True)
        self.assertEqual(ohne[3][1], ["Tag", "Stunden", "Anmerkung"])
        self.assertEqual(mit[3][1], ["Tag", "Kommen", "Gehen", "Pause", "Stunden", "Anmerkung"])
        self.assertEqual(list(ohne[3][2][18]), ["19. Di", "04:00", ""])
        self.assertEqual(list(mit[3][2][18]), ["19. Di", "22:00", "02:00 (+1)", "00:00", "04:00", ""])

    def test_aufbau_der_bloecke(self):
        bl = dokument.nachweis_dokument(self.d)
        self.assertEqual(bl[0], ("h", "Monatsnachweis Januar 2027"))
        self.assertEqual(bl[1], ("p", f"Erstellt am {date.today().strftime('%d.%m.%Y')}"))
        self.assertEqual(bl[2], ("t", ["Angabe", "Wert"], [["Name", "Erika Muster"], ["Arbeitgeber", "Beispiel-Arbeitgeber"], ["Personalnummer", "12345"]]))
        # Summen in einer Zeile: so bleibt Platz für 2,5 cm Unterschrift auf derselben Seite (31 Tage)
        self.assertEqual(bl[4], ("t", ["Arbeitsstunden gesamt", "Erholungsurlaub (Tage)", "Angesparter Urlaub (Tage)", "Gleittage", "Freizeitausgleich (Tage)"], [["38:15", "1", "1", "1", "1"]]))
        self.assertEqual(bl[5], ("u", [("", "Ort, Datum", ""), ("", "Unterschrift", "ERIKA MUSTER")], (1, 2)))
        self.assertEqual(len(bl), 6)

    def test_keine_krank_quote_buero_in_app_texten(self):
        db = neue_db()
        for tag, art in ((4, ""), (5, ""), (13, "krank"), (14, "krank_attest"), (15, "krank_dienst")):
            db.tag_setzen(date(2027, 1, tag), 240, 240 if tag == 5 else 0, art, "")   # alle Notizen leer
        bl = dokument.nachweis_dokument(dokument.nachweis_daten(db, 2027, 1, KOPF), mit_zeiten=True)
        texte = [b[1] for b in bl if b[0] in "hp"] + [str(x) for b in bl if b[0] == "t" for x in b[1] + [c for z in b[2] for c in z]]
        texte += [t for b in bl if b[0] == "u" for spalte in b[1] for t in spalte]
        texte += docx_texte(dokument.zu_docx(bl))
        self.assertEqual([t for t in texte if VERBOTEN.search(t)], [])


class Zeitformat(unittest.TestCase):
    """Stunden als 7:30 (Vorgabe) oder 7,50; Summe immer aus Minuten."""

    def test_dezimal_und_summe_aus_minuten(self):
        db = neue_db()
        for tag in (1, 2, 3):                                          # 1.–3.2.2027 Mo–Mi, je 7:20 = 440 Minuten
            db.tag_setzen(date(2027, 2, tag), 440, 0, "", "")
        db.tag_setzen(date(2027, 2, 4), 465, 0, "", "")                # 7:45
        d = dokument.nachweis_daten(db, 2027, 2, KOPF, zeitformat="dezimal")
        self.assertEqual([z["stunden"] for z in d["tage"][:4]], ["7,33", "7,33", "7,33", "7,75"])
        self.assertEqual(d["summe"]["stunden"], "29,75")              # 3 × 440 + 465 = 1785 Minuten = 29,75 (nicht 3 × 7,33 + 7,75 = 29,74)
        h = dokument.nachweis_daten(db, 2027, 2, KOPF)
        self.assertEqual([z["stunden"] for z in h["tage"][:4]], ["07:20", "07:20", "07:20", "07:45"])
        self.assertEqual(h["summe"]["stunden"], "29:45")

    def test_dezimal_kaufmaennisch(self):
        self.assertEqual([zeit.fmt_dauer(m, "dezimal") for m in (450, 1, 0, 3, 1320)], ["7,50", "0,02", "0,00", "0,05", "22,00"])

    def test_unbekanntes_format(self):
        with self.assertRaises(ValueError):
            dokument.nachweis_daten(neue_db(), 2027, 2, KOPF, zeitformat="minuten")


class Monatslaengen(unittest.TestCase):
    """28, 29, 30 und 31 Tage, Jahreswechsel, Teilzeit und Elternzeit, Beginn der Erfassung."""

    def test_laengen(self):
        db = neue_db()
        for j, m, n in ((2027, 2, 28), (2028, 2, 29), (2027, 4, 30), (2027, 1, 31), (2026, 12, 31)):
            self.assertEqual(len(dokument.nachweis_daten(db, j, m, KOPF)["tage"]), n, (j, m))

    def test_schaltjahr_faschingsdienstag_ohne_soll(self):
        db = neue_db()
        db.tag_setzen(date(2028, 2, 29), 240, 0, "", "")               # Faschingsdienstag 2028 am Schalttag
        d = dokument.nachweis_daten(db, 2028, 2, KOPF)
        z = d["tage"][28]
        self.assertEqual((z["datum"], z["stunden"], z["anmerkung"], z["frei"]), ("2028-02-29", "04:00", "", False))
        self.assertEqual(d["summe"]["stunden"], "04:00")

    def test_jahreswechsel(self):
        db = neue_db()
        db.tag_setzen(date(2026, 12, 30), 0, 0, "urlaub", "")
        db.tag_setzen(date(2026, 12, 31), 0, 0, "urlaub", "")          # Silvester ist frei: kein Urlaubstag
        db.tag_setzen(date(2026, 12, 29), 120, 0, "", "", kommen=1380, gehen=1500, pause=0)   # 23:00 bis 01:00
        db.tag_setzen(date(2027, 1, 4), 480, 0, "", "")
        dez = dokument.nachweis_daten(db, 2026, 12, KOPF)
        jan = dokument.nachweis_daten(db, 2027, 1, KOPF)
        self.assertEqual(dez["summe"], {"stunden": "02:00", "urlaub": 1, "angespart": 0, "gleittage": 0, "freizeit": 0})
        self.assertEqual(jan["summe"], {"stunden": "08:00", "urlaub": 0, "angespart": 0, "gleittage": 0, "freizeit": 0})
        self.assertEqual(dez["tage"][28]["gehen"], "01:00 (+1)")
        self.assertEqual((dez["tage"][23]["anmerkung"], dez["tage"][30]["anmerkung"]), ("Heiligabend", "Silvester · Erholungsurlaub · Zählt nicht: kein Werktag."))   # 31.12. frei: zählt nicht (exportkuerz)

    def test_teilzeit_stunden_unveraendert_ohne_soll(self):
        db = neue_db()
        db.abschnitt_speichern(Abschnitt(date(2027, 1, 1), date(2027, 1, 31), 16.0, "teilzeit", "Mo,Di"))
        db.tag_setzen(date(2027, 1, 4), 480, 0, "", "")                # Mo, Soll 8:00
        db.tag_setzen(date(2027, 1, 7), 300, 0, "", "")            # Do, kein Soll-Tag, trotzdem gearbeitet
        db.tag_setzen(date(2027, 1, 13), 0, 0, "freizeit", "")         # Mi, kein Soll-Tag: zählt nicht
        db.tag_setzen(date(2027, 1, 12), 0, 0, "freizeit", "")         # Di, Soll-Tag: zählt
        d = dokument.nachweis_daten(db, 2027, 1, KOPF)
        self.assertEqual((d["tage"][3]["stunden"], d["tage"][6]["stunden"]), ("08:00", "05:00"))
        self.assertEqual(d["summe"], {"stunden": "13:00", "urlaub": 0, "angespart": 0, "gleittage": 0, "freizeit": 1})
        bl = dokument.nachweis_dokument(d, mit_zeiten=True)
        self.assertFalse(any("Soll" in str(x) for b in bl for x in (b[1:] if b[0] != "t" else b[1] + [c for z in b[2] for c in z])))

    def test_teilzeit_freie_werktage_nicht_grau(self):
        """U23 ohne Antwort „Nein“: Werktage ohne Soll im Teilzeit-Abschnitt erscheinen nicht grau, nur Wochenenden und Feiertage."""
        db = neue_db()
        db.abschnitt_speichern(Abschnitt(date(2027, 1, 1), date(2027, 1, 31), 16.0, "teilzeit", "Mo,Di"))
        frei = {t["datum"]: t["frei"] for t in dokument.nachweis_daten(db, 2027, 1, KOPF)["tage"]}
        self.assertEqual((frei["2027-01-07"], frei["2027-01-08"]), (False, False))     # Do, Fr ohne Soll
        self.assertEqual((frei["2027-01-01"], frei["2027-01-02"]), (True, True))       # Neujahr, Samstag

    def test_elternzeit_ohne_stunden(self):
        db = neue_db()
        db.abschnitt_speichern(Abschnitt(date(2027, 1, 1), date(2027, 1, 31), 0.0, "elternzeit", "Mo,Di,Mi,Do,Fr"))
        db.tag_setzen(date(2027, 1, 4), 0, 0, "elternzeit", "")
        db.tag_setzen(date(2027, 1, 5), 0, 0, "freizeit", "")          # kein Soll-Tag in Elternzeit
        d = dokument.nachweis_daten(db, 2027, 1, KOPF)
        self.assertEqual((d["tage"][3]["stunden"], d["tage"][3]["anmerkung"]), ("", "Elternzeit"))
        self.assertEqual(d["summe"], {"stunden": "00:00", "urlaub": 0, "angespart": 0, "gleittage": 0, "freizeit": 0})

    def test_zeit_an_abwesenheitstagen_zaehlt(self):
        # Eingang und Oberfläche erlauben Zeit an Urlaubs- oder Elternzeittagen; bericht.monat zählt sie, also auch der Nachweis.
        # Nur Kranktage bleiben leer. Summe: 240 (1.3.) + 180 (2.3.) = 420 Minuten = 07:00; Urlaub 1.3. = 1.
        db = neue_db()
        db.tag_setzen(date(2027, 3, 1), 240, 0, "urlaub", "")
        db.tag_setzen(date(2027, 3, 2), 0, 180, "elternzeit", "")
        db.tag_setzen(date(2027, 3, 3), 120, 0, "krank", "")
        d = dokument.nachweis_daten(db, 2027, 3, KOPF)
        self.assertEqual([(t["stunden"], t["anmerkung"]) for t in d["tage"][:3]], [("04:00", "Erholungsurlaub"), ("03:00", "Elternzeit"), ("", "abwesend")])
        self.assertEqual(d["summe"], {"stunden": "07:00", "urlaub": 1, "angespart": 0, "gleittage": 0, "freizeit": 0})

    def test_leerer_monat(self):
        d = dokument.nachweis_daten(neue_db(), 2027, 4, KOPF)
        self.assertTrue(all(z["stunden"] == "" for z in d["tage"]))
        self.assertEqual(d["summe"], {"stunden": "00:00", "urlaub": 0, "angespart": 0, "gleittage": 0, "freizeit": 0})

    def test_vor_beginn_der_erfassung(self):
        db = neue_db()
        januar_2027(db)
        db.startwerte_setzen({**NULL_START, "ab": "2027-01-10"}, sichern=False)          # „Erfassung gültig ab“ kommt aus der Datenbank
        d = dokument.nachweis_daten(db, 2027, 1, KOPF)
        self.assertTrue(all(z["stunden"] == "" and z["anmerkung"] == "vor Beginn der Erfassung" for z in d["tage"][:9]))
        self.assertEqual(d["tage"][9]["anmerkung"], "")
        # ab 10.1.: 180 (15.) + 240 (19.) + 480 (21.) = 900 Minuten = 15:00; Urlaub keiner (8.1. liegt davor), Angesparter Urlaub 11.1.
        self.assertEqual(d["summe"], {"stunden": "15:00", "urlaub": 0, "angespart": 1, "gleittage": 1, "freizeit": 1})


class Schutz(unittest.TestCase):
    """Kopf und Anmerkung: Formeln bleiben Text, Steuerzeichen fliegen raus, leerer Kopf bleibt zum Ausfüllen."""

    def test_formel_bleibt_text(self):
        db = neue_db()
        db.tag_setzen(date(2027, 1, 4), 480, 0, "", "+1+1")
        db.tag_setzen(date(2027, 1, 5), 480, 0, "", "@SUM(1)")
        kopf = {"name": '=HYPERLINK("http://x")', "arbeitgeber": "-2+3", "personalnummer": "=1+1"}
        bl = dokument.nachweis_dokument(dokument.nachweis_daten(db, 2027, 1, kopf))
        daten = dokument.zu_docx(bl)
        texte = docx_texte(daten)
        for wert in ('=HYPERLINK("http://x")', "-2+3", "=1+1", "+1+1", "@SUM(1)"):
            self.assertIn(wert, texte)
        with zipfile.ZipFile(io.BytesIO(daten)) as z:
            xml = z.read("word/document.xml").decode("utf-8")
        self.assertNotIn("fldSimple", xml)
        self.assertNotIn("instrText", xml)

    def test_steuerzeichen_in_kopf_und_anmerkung(self):
        db = neue_db()
        db.tag_setzen(date(2027, 1, 4), 480, 0, "", "A\x07B\tC\x7fD")
        kopf = {"name": "Eri\x00ka\nMuster", "arbeitgeber": "\x1b[31mFirma", "personalnummer": "1\r2"}
        d = dokument.nachweis_daten(db, 2027, 1, kopf)
        self.assertEqual(d["kopf"], {"name": "Eri ka Muster", "arbeitgeber": "[31mFirma", "personalnummer": "1 2"})
        self.assertEqual(d["tage"][3]["anmerkung"], "A B C D")
        bl = dokument.nachweis_dokument(d)
        self.assertFalse(any(re.search("[\x00-\x1f\x7f]", t) for t in docx_texte(dokument.zu_docx(bl))))
        self.assertFalse(any(re.search("[\x00-\x1f\x7f]", t) for t in pdf_texte(dokument.nachweis_datei(d, "pdf"))))

    def test_kopf_hoechstens_80_zeichen(self):
        d = dokument.nachweis_daten(neue_db(), 2027, 1, {"name": "x" * 81, "arbeitgeber": "", "personalnummer": ""})
        self.assertEqual(d["kopf"]["name"], "x" * 80)

    def test_leerer_kopf(self):
        for kopf in (None, {}, {"name": "", "arbeitgeber": "", "personalnummer": ""}):
            d = dokument.nachweis_daten(neue_db(), 2027, 1, kopf)
            self.assertEqual(d["kopf"], {"name": "", "arbeitgeber": "", "personalnummer": ""})
            self.assertEqual(dokument.nachweis_dokument(d)[2][2], [["Name", ""], ["Arbeitgeber", ""], ["Personalnummer", ""]])


class Dateien(unittest.TestCase):
    """PDF und Word lassen sich öffnen; lange Anmerkungen werden umbrochen statt abgeschnitten."""

    def test_docx_ist_gueltiges_zip(self):
        db = neue_db()
        januar_2027(db)
        daten = dokument.nachweis_datei(dokument.nachweis_daten(db, 2027, 1, KOPF), "docx", mit_zeiten=True)
        with zipfile.ZipFile(io.BytesIO(daten)) as z:
            self.assertIsNone(z.testzip())
            self.assertIn("word/document.xml", z.namelist())
            ET.fromstring(z.read("word/document.xml"))
        texte = docx_texte(daten)
        self.assertIn("Monatsnachweis Januar 2027", texte)
        self.assertIn("02:00 (+1)", texte)

    def test_pdf_eine_seite(self):
        # Platz je Seite 841,89 − 36 − 46 = 759,89 pt. Titelband mit Unterzeile 58 + 12 = 70; Kopf 17 + 3 × 14,2 + 12 = 71,6;
        # 31 Tage 17 + 31 × 14,2 + 12 = 469,2; Summen in einer Zeile 17 + 14,2 + 12 = 43,2; Unterschrift 72 Luft + 28 = 100. Zusammen 754: eine Seite,
        # auch mit Vorgesetzter/Vorgesetzte, weil die dritte Spalte in derselben Reihe steht.
        db = neue_db()
        januar_2027(db)
        for kopf in (KOPF, {**KOPF, "zweite": "1", "vorgesetzt": "Anna Chefin", "ort": "Musterstadt", "datum": "letzter"}):
            daten = dokument.nachweis_datei(dokument.nachweis_daten(db, 2027, 1, kopf), "pdf", mit_zeiten=True)
            self.assertTrue(daten.startswith(b"%PDF-"))
            self.assertTrue(daten.rstrip().endswith(b"%%EOF"))
            self.assertEqual(pdf_seiten(daten), 1, kopf)

    def test_lange_anmerkung_umbrochen(self):
        db = neue_db()
        woerter = " ".join(f"Wort{n:03d}" for n in range(37))           # 37 × 8 − 1 = 295 Zeichen
        ohne_luecke = "X" * 290 + "ENDE"                                  # ein Wort ohne Leerzeichen
        db.tag_setzen(date(2027, 1, 4), 480, 0, "", woerter)
        db.tag_setzen(date(2027, 1, 5), 480, 0, "", ohne_luecke)
        d = dokument.nachweis_daten(db, 2027, 1, KOPF)
        self.assertEqual(d["tage"][3]["anmerkung"], woerter)
        texte = pdf_texte(dokument.nachweis_datei(d, "pdf"))
        alles = "".join(texte)
        self.assertNotIn("\x85", alles)                                   # kein „…“ (cp1252) = nichts gekürzt
        for n in range(37):
            self.assertIn(f"Wort{n:03d}", alles)
        self.assertIn(ohne_luecke, alles)
        self.assertGreater(sum(t.startswith("Wort") for t in texte), 1)  # mehrere Zeilen in der Zelle
        self.assertIn(woerter, docx_texte(dokument.nachweis_datei(d, "docx")))

    def test_viele_lange_anmerkungen_zwei_seiten(self):
        # 10 Tage mit je 295 Zeichen brauchen mehrere Zeilen je Zelle: die Tabelle wächst über die 27 pt Luft der einen Seite hinaus.
        db = neue_db()
        for tag in range(4, 16):
            db.tag_setzen(date(2027, 1, tag), 480, 0, "", " ".join(f"Wort{n:03d}" for n in range(37)))
        daten = dokument.nachweis_datei(dokument.nachweis_daten(db, 2027, 1, KOPF), "pdf")
        self.assertEqual(pdf_seiten(daten), 2)
        self.assertEqual(len(re.findall(r"Seite \d von 2", "".join(pdf_texte(daten)))), 2)

    def test_summen_und_unterschrift_auf_einer_seite(self):
        # 31 Tage füllen Seite 1 fast ganz (27 pt Luft, siehe test_pdf_eine_seite): schon wenige umbrochene Anmerkungen schoben früher
        # nur „Unterschrift“ oder den Rest der Summen auf Seite 2. Die Summen-Tabelle samt Datum und Unterschrift muss ganz auf einer Seite stehen.
        for anzahl in range(0, 13):
            for laenge in (120, 240):
                with self.subTest(anzahl=anzahl, laenge=laenge):
                    db = neue_db()
                    for tag in range(4, 4 + anzahl):
                        db.tag_setzen(date(2027, 1, tag), 480, 0, "", ("Notiz " * 60)[:laenge].strip())
                    seiten = pdf_seitentexte(dokument.nachweis_datei(dokument.nachweis_daten(db, 2027, 1, KOPF), "pdf"))
                    for text in ("Arbeitsstunden gesamt", "Ort, Datum", "Unterschrift", "ERIKA MUSTER"):     # ohne Freizeitausgleich: Summe 0 fällt weg (Auftrag 29.11.2026)
                        self.assertIn(text, seiten[-1])
                    self.assertTrue(all("Arbeitsstunden gesamt" not in s for s in seiten[:-1]))

    def test_unbekannte_endung(self):
        d = dokument.nachweis_daten(neue_db(), 2027, 1, KOPF)
        with self.assertRaises(ValueError):
            dokument.nachweis_datei(d, "csv")


class Anmerkung(unittest.TestCase):
    """Die Anmerkung im Nachweis ist nur noch die Notiz (Vermerk entfernt am 26.11.2026), an Kranktagen keine; neue Arten Kind krank und Sonderurlaub."""

    def test_nur_die_notiz(self):
        db = neue_db()
        db.tag_setzen(date(2027, 3, 1), 0, 480, "", "Dienstreise Kunde B")
        tag = {z["datum"]: z for z in dokument.nachweis_daten(db, 2027, 3, KOPF)["tage"]}
        self.assertEqual(tag["2027-03-01"]["anmerkung"], "Dienstreise Kunde B")

    def test_kranktag_ohne_notiz(self):
        db = neue_db()
        db.tag_setzen(date(2027, 3, 1), 180, 0, "krank_dienst", "Arzt")
        db.tag_setzen(date(2027, 3, 2), 0, 0, "krank", "")
        tag = {z["datum"]: z for z in dokument.nachweis_daten(db, 2027, 3, KOPF)["tage"]}
        self.assertEqual((tag["2027-03-01"]["stunden"], tag["2027-03-01"]["anmerkung"]), ("03:00", ""))
        self.assertEqual(tag["2027-03-02"]["anmerkung"], "abwesend")

    def test_kind_krank_und_sonderurlaub(self):
        db = neue_db()
        db.tag_setzen(date(2027, 3, 1), 0, 0, "kind_krank", "Windpocken")
        db.tag_setzen(date(2027, 3, 2), 0, 0, "sonderurlaub_tag", "Umzug")
        tag = {z["datum"]: z for z in dokument.nachweis_daten(db, 2027, 3, KOPF)["tage"]}
        self.assertEqual((tag["2027-03-01"]["stunden"], tag["2027-03-01"]["anmerkung"]), ("", "abwesend"))
        self.assertEqual(tag["2027-03-02"]["anmerkung"], "Sonderurlaub · Umzug")


def unterschrift(kopf, j=2027, m=1, db=None) -> dict:
    """Unterschrift-Angaben des Nachweises für Monat j/m (leere Datenbank, wenn keine angegeben)."""
    return dokument.nachweis_daten(db or neue_db(), j, m, kopf)["unterschrift"]


class Unterschrift(unittest.TestCase):
    """Unterschriftsbereich: Ort und Datum links, Unterschrift mit Name in Großbuchstaben rechts, auf Wunsch Vorgesetzter/Vorgesetzte."""

    def test_ab_werk_leer(self):
        self.assertEqual(unterschrift(KOPF), {"ort_datum": "", "name": "ERIKA MUSTER", "zweite": False, "vorgesetzt": ""})

    def test_ohne_personendaten_nur_linie(self):
        for kopf in (None, {}):
            self.assertEqual(unterschrift(kopf), {"ort_datum": "", "name": "", "zweite": False, "vorgesetzt": ""})
        bl = dokument.nachweis_dokument(dokument.nachweis_daten(neue_db(), 2027, 1, None))
        self.assertEqual(bl[-1], ("u", [("", "Ort, Datum", ""), ("", "Unterschrift", "")], (1, 2)))

    def test_grossbuchstaben(self):
        self.assertEqual(unterschrift({"name": "Jörg Weiß-Öztürk"})["name"], "JÖRG WEISS-ÖZTÜRK")

    def test_ort_mit_und_ohne_datum(self):
        self.assertEqual(unterschrift({"ort": "Musterstadt"})["ort_datum"], "Musterstadt,")
        self.assertEqual(unterschrift({"ort": "Musterstadt", "datum": "2027-02-01"})["ort_datum"], "Musterstadt, 01.02.2027")
        self.assertEqual(unterschrift({"datum": "2027-02-01"})["ort_datum"], "01.02.2027")

    def test_heute(self):
        self.assertEqual(unterschrift({"datum": "heute"})["ort_datum"], date.today().strftime("%d.%m.%Y"))

    def test_letzter_arbeitstag(self):
        # von Hand aus dem Kalender: 31.1.2027 So, 30. Sa -> Fr 29.1.; 28.2.2027 So, 27. Sa -> Fr 26.2.; 31.12.2026 Do Silvester (frei) -> Mi 30.12.;
        # 31.12.2027 Fr Silvester -> Do 30.12.2027; 31.3.2027 Mi (Ostermontag ist der 29.3.)
        for j, m, erwartet in ((2027, 1, "29.01.2027"), (2027, 2, "26.02.2027"), (2026, 12, "30.12.2026"), (2027, 12, "30.12.2027"), (2027, 3, "31.03.2027")):
            self.assertEqual(unterschrift({"datum": "letzter"}, j, m)["ort_datum"], erwartet, (j, m))

    def test_letzter_arbeitstag_feiertag_am_monatsende(self):
        # Ostern 2029 am 1.4.: Fronleichnam (Ostern + 60) ist Do 31.5.2029 -> letzter Arbeitstag Mi 30.5.2029
        self.assertEqual(unterschrift({"datum": "letzter"}, 2029, 5)["ort_datum"], "30.05.2029")

    def test_letzter_arbeitstag_schaltjahr(self):
        # Februar 2028 hat 29 Tage; der 29.2. (Di) ist Faschingsdienstag, kein Feiertag: ein Arbeitstag
        self.assertEqual(unterschrift({"datum": "letzter"}, 2028, 2)["ort_datum"], "29.02.2028")

    def test_letzter_arbeitstag_teilzeit_und_elternzeit(self):
        db = neue_db()
        db.abschnitt_speichern(Abschnitt(date(2027, 1, 1), date(2027, 1, 31), 16.0, "teilzeit", "Mo,Di"))
        self.assertEqual(unterschrift({"datum": "letzter"}, 2027, 1, db)["ort_datum"], "26.01.2027")     # Di 26.1., Mi bis Fr ohne Soll
        db = neue_db()
        db.abschnitt_speichern(Abschnitt(date(2027, 1, 1), date(2027, 1, 31), 0.0, "elternzeit", "Mo,Di,Mi,Do,Fr"))
        self.assertEqual(unterschrift({"datum": "letzter"}, 2027, 1, db)["ort_datum"], "29.01.2027")     # kein Soll-Tag: letzter Werktag

    def test_zweite_unterschrift(self):
        u = unterschrift({**KOPF, "zweite": "1", "vorgesetzt": "Anna Chefin"})
        self.assertEqual((u["zweite"], u["vorgesetzt"]), (True, "ANNA CHEFIN"))
        bl = dokument.nachweis_dokument(dokument.nachweis_daten(neue_db(), 2027, 1, {**KOPF, "zweite": "1"}))
        self.assertEqual(bl[-1], ("u", [("", "Ort, Datum", ""), ("", "Unterschrift", "ERIKA MUSTER"), ("", "Vorgesetzter/Vorgesetzte", "")], (1, 1, 1)))

    def test_unbekannte_werte_wie_ab_werk(self):
        # aus fremden Geräten oder alten Sicherungen: unbekannte Wahl = leer, Schalter nur bei "1", ohne Schalter kein Name
        self.assertEqual(unterschrift({"datum": "morgen", "zweite": "ja", "vorgesetzt": "X"}), {"ort_datum": "", "name": "", "zweite": False, "vorgesetzt": ""})
        self.assertEqual(unterschrift({"datum": "2027-02-30"})["ort_datum"], "")
        self.assertEqual(unterschrift({"datum": "1969-12-31"})["ort_datum"], "")

    def test_steuerzeichen_und_laenge(self):
        u = unterschrift({"name": "Eri\x07ka\u202e", "ort": "x" * 81, "zweite": "1", "vorgesetzt": "A\nB"})
        self.assertEqual((u["name"], u["ort_datum"], u["vorgesetzt"]), ("ERI KA", "x" * 80 + ",", "A B"))

    def test_pdf_aufbau(self):
        db = neue_db()
        januar_2027(db)
        kopf = {**KOPF, "ort": "Musterstadt", "datum": "letzter", "zweite": "1", "vorgesetzt": "Anna Chefin"}
        seiten = pdf_seitentexte(dokument.nachweis_datei(dokument.nachweis_daten(db, 2027, 1, kopf), "pdf"))
        for text in ("Musterstadt, 29.01.2027", "Ort, Datum", "Unterschrift", "ERIKA MUSTER", "Vorgesetzter/Vorgesetzte", "ANNA CHEFIN"):
            self.assertIn(text, seiten[-1])

    def test_pdf_luft_linien_und_langer_name(self):
        from ausgabe import design, pdf
        self.assertGreaterEqual(pdf.UNTERSCHRIFT_LUFT, 70)                 # 2,5 cm = 70,9 pt
        d = pdf._Dokument(design.Palette())
        oben = d.y
        pdf._block(d, ("u", [("", "Ort, Datum", ""), ("", "Unterschrift", "W" * 80)], (1, 2)), False)
        self.assertEqual(len([o for o in d.blatt.ops if o.endswith(" l S")]), 2)          # je Spalte eine Linie
        self.assertGreater(oben - d.y, pdf.UNTERSCHRIFT_LUFT)
        name = [o for o in d.blatt.ops if "(WWW" in o][0]
        self.assertIn("\x85", name)                                              # zu langer Name mit „…“ gekürzt, bleibt in seiner Spalte

    def test_word_ohne_rahmen_mit_linien(self):
        kopf = {**KOPF, "ort": "Musterstadt", "datum": "2027-02-01", "zweite": "1", "vorgesetzt": "Anna Chefin"}
        daten = dokument.nachweis_datei(dokument.nachweis_daten(neue_db(), 2027, 1, kopf), "docx")
        texte = docx_texte(daten)
        for text in ("Musterstadt, 01.02.2027", "Ort, Datum", "Unterschrift", "ERIKA MUSTER", "Vorgesetzter/Vorgesetzte", "ANNA CHEFIN"):
            self.assertIn(text, texte)
        with zipfile.ZipFile(io.BytesIO(daten)) as z:
            xml = z.read("word/document.xml").decode("utf-8")
        tabelle = xml[xml.rindex("<w:tbl>"):]
        self.assertIn('<w:tblBorders><w:top w:val="nil"/>', tabelle)          # Tabelle ohne Rahmen
        self.assertEqual(tabelle.count('<w:bottom w:val="single"'), 3)        # je Spalte eine Linie
        self.assertIn('w:before="1418"', tabelle)                            # 2,5 cm Platz zum Unterschreiben
        start = xml.rindex("<w:tbl>", 0, xml.index("Arbeitsstunden gesamt"))
        summen = xml[start:xml.rindex("<w:tbl>")]
        self.assertEqual(summen.count("<w:keepNext/>"), 3)                 # Summen (nur Arbeitsstunden: 1 Kopf-, 1 Wertzelle, Leerabsatz; Auftrag 29.11.2026) bleiben bei der Unterschrift
        tage = xml[:start]
        self.assertEqual(tage.count("<w:keepNext/>"), 1)                   # nur der Titel: die Tagestabelle darf umbrechen


class Bloecke(unittest.TestCase):
    """Mehrere Blöcke an einem Tag (Wunsch vom 24.11.2026): Mit Beginn und Ende steht jeder Block in einer eigenen Zeile ohne wiederholtes Datum,
    mit eigener Pause und eigenen Stunden; die Tagessumme steht in der letzten Blockzeile. Die Lücke zwischen den Blöcken ist keine Pause mehr."""

    def setUp(self):
        """Legt eine neue Datenbank an, erlaubt Blöcke über Mitternacht, schaltet die Regelarbeitszeit aus und stempelt Blöcke vom 02. bis 04.03.2027, darunter 22:00–01:00."""
        from datetime import datetime
        from daten import stempel
        from unittest import mock
        self.db = neue_db()
        an = mock.patch.object(stempel, "ueber_mitternacht", return_value=True)     # Block 22:00–01:00 nur mit der Regel stempel_mitternacht
        an.start()
        self.addCleanup(an.stop)
        from daten import konfig
        konfig.setzen({"regelzeit_an": False})               # Nachtblock 22:00–01:00: ohne Regelarbeitszeit (sonst Kappzeit nach 20:00, seit 25.11.2026)
        self.addCleanup(konfig.zuruecksetzen)
        for art, von, bis in (("ho", (2, 7, 0), (2, 9, 0)), ("dst", (2, 10, 0), (2, 12, 0)), ("ho", (2, 13, 0), (2, 15, 30)),
                              ("ho", (3, 8, 0), (3, 12, 0)), ("dst", (3, 22, 0), (4, 1, 0)), ("ho", (4, 7, 30), (4, 16, 0))):
            stempel.start(self.db, art, datetime(2027, 3, von[0], *von[1:]))
            stempel.stop(self.db, datetime(2027, 3, bis[0], *bis[1:]))
        self.db.tag_setzen(date(2027, 3, 2), 270, 120, "", "=SUMME(A1)", kommen=420, gehen=930, pause=120)   # Anmerkung dazu, Zeiten wie gestempelt

    def daten(self):
        """Liefert die Nachweisdaten für März 2027."""
        return dokument.nachweis_daten(self.db, 2027, 3, KOPF)

    def tage(self, mit_zeiten: bool):
        """Liefert die Tageszeilen des Nachweises, wahlweise mit Uhrzeiten."""
        return [list(z) for z in dokument.nachweis_dokument(self.daten(), mit_zeiten)[3][2]]

    def test_drei_bloecke_mit_zeiten(self):
        z = self.tage(True)
        self.assertEqual(z[1:4], [["2. Di", "07:00", "09:00", "", "02:00", "=SUMME(A1)"], ["", "10:00", "12:00", "", "02:00", ""],
                                  ["", "13:00", "15:30", "", "02:30", "Summe 06:30"]])
        self.assertEqual(z[4][0], "3. Mi")

    def test_block_ueber_mitternacht(self):
        z = self.tage(True)
        self.assertEqual(z[4:6], [["3. Mi", "08:00", "12:00", "", "04:00", ""], ["", "22:00", "01:00 (+1)", "", "03:00", "Summe 07:00"]])

    def test_ein_block_wie_bisher(self):
        self.assertEqual(self.tage(True)[6], ["4. Do", "07:30", "16:00", "00:30", "08:00", ""])

    def test_ohne_zeiten_eine_zeile_je_tag(self):
        z = self.tage(False)
        self.assertEqual(len(z), 31)
        self.assertEqual(z[1:4], [["2. Di", "06:30", "=SUMME(A1)"], ["3. Mi", "07:00", ""], ["4. Do", "08:00", ""]])

    def test_summe_zaehlt_jeden_tag_einmal(self):
        self.assertEqual(self.daten()["summe"]["stunden"], "21:30")

    def test_blockzeilen_grau_wie_ihr_tag(self):
        zeilen = dokument.nachweis_dokument(self.daten(), True)[3][2]
        self.assertEqual([z.frei for z in zeilen[1:4]], [False] * 3)

    def test_pdf_und_word(self):
        self.assertIn("Summe 06:30", docx_texte(dokument.nachweis_datei(self.daten(), "docx", True)))
        self.assertTrue(dokument.nachweis_datei(self.daten(), "pdf", True).startswith(b"%PDF"))

    def test_kranktag_ohne_bloecke(self):
        self.db.tag_setzen(date(2027, 3, 3), 240, 180, "krank", "")                       # Minuten wie die Blöcke: die Blöcke passen noch, bleiben aber weg
        self.assertEqual(self.tage(True)[4:6], [["3. Mi", "", "", "", "", "abwesend"], ["4. Do", "07:30", "16:00", "00:30", "08:00", ""]])

    def monat(self):
        """Liefert die Exportzeilen für März 2027 mit Einträgen im Format hh:mm."""
        from ausgabe import export
        from daten import stempel
        from kern import bericht
        return export.monat_zeilen(stempel.mit_eintraegen(self.db, bericht.monat(self.db, 2027, 3), "hhmm"))

    def test_json_und_xml_mit_bloecken(self):
        z = self.monat()
        self.assertEqual([(e["art"], e["kommen"], e["gehen"], e["dauer"]) for e in z[1]["eintraege"]],
                         [("ho", "07:00", "09:00", "02:00"), ("dst", "10:00", "12:00", "02:00"), ("ho", "13:00", "15:30", "02:30")])
        self.assertEqual(z[1]["pause"], "")                                               # Lücken 2:00 sind keine Pause
        self.assertEqual((z[1]["tagessumme"], z[2]["tagessumme"]), ("06:30", "07:00"))
        self.assertNotIn("eintraege", z[3])

    def test_csv_je_block_eine_zeile(self):
        from ausgabe import export
        zeilen = export.tage_csv_monat(self.monat()).decode("utf-8-sig").splitlines()
        tag2 = [z.split(";") for z in zeilen if z.startswith("2027-03-02")]
        self.assertEqual(len(tag2), 1)
        i = zeilen.index(";".join(tag2[0]))
        block = [z.split(";") for z in zeilen[i:i + 3]]
        kopf = zeilen[0].split(";")
        spalte = lambda zeile, name: zeile[kopf.index(name)]                         # noqa: E731
        self.assertEqual([(spalte(b, "datum"), spalte(b, "kommen"), spalte(b, "gehen"), spalte(b, "ho"), spalte(b, "buero")) for b in block],
                         [("2027-03-02", "07:00", "09:00", "02:00", ""), ("", "10:00", "12:00", "", "02:00"), ("", "13:00", "15:30", "02:30", "")])
        self.assertEqual(spalte(block[0], "notiz"), "'=SUMME(A1)")                     # gegen Formeln geschützt
        self.assertEqual([spalte(b, "notiz") for b in block[1:]], ["", "Summe 06:30"])        # Tagessumme in der letzten Blockzeile
        tag3 = zeilen.index(next(z for z in zeilen if z.startswith("2027-03-03")))
        self.assertEqual(spalte(zeilen[tag3 + 1].split(";"), "notiz"), "Summe 07:00")
        self.assertEqual(len(zeilen), 1 + 31 + 2 + 1)                                    # 31 Tage, 2 Blockzeilen mehr am 2., 1 am 3.

    def test_csv_ein_block_wie_bisher(self):
        from ausgabe import export
        zeilen = export.tage_csv_monat(self.monat()).decode("utf-8-sig").splitlines()
        z = next(x for x in zeilen if x.startswith("2027-03-04")).split(";")
        self.assertEqual(z[5:10], ["08:00", "", "07:30", "16:00", "00:30"])


class UnsichtbareTrennzeichen(unittest.TestCase):
    """Von einer Webseite kopierter Text mit weichen Trennzeichen (U+00AD) und anderen unsichtbaren Formatzeichen:
    im PDF kein sichtbarer Bindestrich, beim Speichern still entfernt (nicht abgelehnt), Altdaten beim Lesen bereinigt."""
    KOPIERT = "Lan\u00addes\u00adamt für Di\u200bgi\u2060ta\ufeffli\u00adsie\u00adrung"

    def test_pdf_ohne_bindestrich(self):
        daten = dokument.nachweis_datei(dokument.nachweis_daten(neue_db(), 2027, 1, {**KOPF, "arbeitgeber": self.KOPIERT}), "pdf")
        text = "".join(pdf_texte(daten))
        self.assertIn("Landesamt für Digitalisierung", text)
        self.assertNotIn("\u00ad", text)

    def test_pdf_klar_entfernt_unsichtbare_zeichen(self):
        from ausgabe import pdf
        self.assertEqual(pdf._klar("Lan\u00addes\u200bamt\ufeff"), "Landesamt")

    def test_pdf_fremder_text_ohne_bindestrich(self):
        """Auch Text, der nicht aus dem Nachweiskopf kommt (z. B. ein eigener Feiertagsname), verliert im PDF das weiche Trennzeichen."""
        from ausgabe import pdf
        daten = pdf.aus_bloecken([("h", "Fei\u00ader\u00adtage"), ("p", "Eige\u00adne Ta\u200bge"),
                                  ("t", ["Datum", "Name"], [["01.05.2027", "Lan\u00addes\u00adfest\u2060tag"]])])
        text = "".join(pdf_texte(daten))
        self.assertIn("Landesfesttag", text)
        self.assertNotIn("\u00ad", text)

    def test_speichern_entfernt_unsichtbare_zeichen(self):
        db = neue_db()
        db.nachweis_kopf_setzen({"arbeitgeber": self.KOPIERT, "name": "\u00ad\u200b\u2060\ufeff"})
        self.assertEqual(db.meta_lesen("nachweis_arbeitgeber"), "Landesamt für Digitalisierung")
        self.assertEqual(db.meta_lesen("nachweis_name", ""), "")                    # nur unsichtbare Zeichen: leer

    def test_altdaten_beim_lesen_bereinigt(self):
        db = neue_db()
        db.meta_setzen("nachweis_arbeitgeber", self.KOPIERT)                      # so steht es in Datenbanken älterer Stände
        self.assertEqual(db.nachweis_kopf()["arbeitgeber"], "Landesamt für Digitalisierung")

    def test_anmerkung_ohne_unsichtbare_zeichen(self):
        from kern.regeln import notiz_bereinigen
        self.assertEqual(notiz_bereinigen(" Fort\u00adbil\u00addung\u200b "), "Fortbildung")


if __name__ == "__main__":
    unittest.main()
