# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests „Pausen sichtbar: Zeitleiste und Aufschlüsselung“ (Entscheidung des Entwicklers 05.12.2026): Der Rechenkern liefert die
Aufschlüsselung, die regeln.tag_rechnen ohnehin rechnet (Lücken, Pause von Hand je Eintrag, abgezogene Pflichtpause je Eintrag samt Lage am
Ende des Blocks, Kappzeit je Grund, angewandte Regel), nur als Daten; die Werte der Tagesrechnung ändern sich nicht.

Zwei Teile:
- Wächter (grün vor und nach dem Bau): Werte von tag_rechnen und pausen_je_eintrag für jeden Fall, alte Felder von GET /woche, Exportzeilen.
- Aufschlüsselung (rot, bis das Bauteam sie liefert): Erwartungen von Hand gerechnet, nicht aus regeln._rechnen abgeleitet.
Die Namen der neuen Schnittstelle sind vorab nicht festgelegt; sie stehen nur in den Helfern aufschluesselung() und tag_aufschluesselung()."""
import os
import sys
import unittest
from datetime import date, datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from ausgabe import export  # noqa: E402
from daten import konfig, stempel  # noqa: E402
from kern import bericht, regeln  # noqa: E402
from kern.zeit import parse_hhmm  # noqa: E402
from routen.routen_zeiten import tag_speichern  # noqa: E402
from tests.vorlage import frisch  # noqa: E402

DI = date(2030, 3, 12)                  # Dienstag nach regeln.KAPPZEIT_AB, kein Feiertag
VOR_STICHTAG = date(2026, 11, 20)       # vor regeln.KAPPZEIT_AB: keine Kappzeit
HERBST = date(2027, 10, 31)             # Zeitumstellung Herbst nach regeln.KAPPZEIT_AB (doppelte Stunde 02:00–03:00)
NULL = {"vor": 0, "nach": 0, "ueber": 0}
AUS = regeln.PAUSE_AUS

# Namen der Schnittstelle des Bauteams (regeln.pausen_aufschluesseln, Feld „pausen“ der Seite Tag)
KERN_NAMEN = ("pausen_aufschluesseln",)
TAG_SCHLUESSEL = ("pausen",)
OHNE_AUFSCHLUESSELUNG = {"vor_stichtag"}  # Tage vor regeln.KAPPZEIT_AB bekommen keine Aufschlüsselung (Entscheidung des Bauteams, eigener Test)
ALTE_EINTRAG_FELDER = {"art", "kommen", "gehen", "dauer", "pause", "hand", "echt"}


def roh(art, kommen, gehen, hand=0):
    """Roh-Eintrag der Tagesrechnung [Ort, Kommen, Gehen, Pause von Hand, 0] aus hh:mm (Gehen bis 47:59)."""
    return [art, parse_hhmm(kommen), parse_hhmm(gehen, 47), hand, 0]


def ohne_uhrzeit(art, minuten):
    """Roh-Eintrag ohne Uhrzeit (nur Stunden)."""
    return [art, regeln.OHNE_UHRZEIT, regeln.OHNE_UHRZEIT, 0, minuten]


def netto(liste, d=DI, freigabe=False, achse=None):
    """(Minuten netto je Eintrag, Kappzeit je Grund) aus regeln.tag_rechnen."""
    gerechnet, kapp = regeln.tag_rechnen([list(e) for e in liste], d, freigabe, achse)
    return [e[4] for e in gerechnet], kapp


def _minuten(x):
    """Minuten aus einer Angabe der Aufschlüsselung (Zahl oder „hh:mm“)."""
    return parse_hhmm(x, 47) if isinstance(x, str) else x


def _luecke(x):
    """(von, bis, Minuten) einer Lücke aus dict oder Folge."""
    if isinstance(x, dict):
        return tuple(_minuten(x.get(k)) for k in ("von", "bis")) + (_minuten(x.get("min", x.get("minuten"))),)
    return tuple(_minuten(w) for w in x)


def _lage(i, b, regelzeit) -> list:
    """Lage der abgezogenen Pflichtpause des Eintrags i (Block b der Aufschlüsselung) wie in der Leiste: [{eintrag, von, bis, min}]."""
    beginn, ende = regelzeit or (0, regeln.GEHEN_MAX_MIN)
    return [{"eintrag": i, "von": v, "bis": bis, "min": bis - v} for v, bis, art in stempel._stuecke_des_eintrags(b, beginn, ende)
            if art == stempel.STUECK_PFLICHT]


def _je_eintrag(werte, n, feld):
    """Liste je Eintrag (Länge n) aus einer Liste von Zahlen oder von dicts {eintrag, min/minuten, ...}."""
    if all(not isinstance(w, dict) for w in werte):
        return [_minuten(w) for w in werte]
    aus = [0] * n
    for w in werte:
        aus[w["eintrag"]] += _minuten(w.get("min", w.get("minuten", w.get(feld, 0))))
    return aus


def aufschluesselung(test, liste, d=DI, freigabe=False, achse=None) -> dict:
    """Aufschlüsselung des Kerns in einheitlicher Form {luecken [(von, bis, min)], hand [je Eintrag], pflicht [je Eintrag], lage [roh],
    kappzeit {vor, nach, ueber}, regel}. Fehlt die Funktion, schlägt der Test mit Hinweis fehl (nicht der Import der Datei)."""
    f = next((getattr(regeln, n) for n in KERN_NAMEN if hasattr(regeln, n)), None)
    if f is None:
        test.fail("Schnittstelle fehlt: regeln.<aufschluesselung>(liste, d, freigabe, achse) (Bauteam)")
    r = f([list(e) for e in liste], d, freigabe, achse)
    n = len(liste)
    aus = {"luecken": [], "hand": [0] * n, "pflicht": [0] * n, "lage": [], "kappzeit": dict(NULL), "regel": []}
    if r is None:       # ohne Eintrag mit Uhrzeit und vor KAPPZEIT_AB
        return aus
    # Blöcke sind die Einträge mit Uhrzeit nach Kommen; zurück auf die Reihenfolge der Eingabe
    mit_uhr = sorted((i for i, e in enumerate(liste) if e[1] != regeln.OHNE_UHRZEIT), key=lambda i: liste[i][1])
    for i, b in zip(mit_uhr, r["bloecke"]):
        aus["hand"][i], aus["pflicht"][i] = max(0, b["hand"]), b["pflicht"]
        aus["lage"] += _lage(i, b, r["regelzeit"])
    return {**aus, "luecken": [_luecke(x) + (x[1] - x[0],) for x in r["luecken"]], "kappzeit": r["kapp"], "regel": r["stufen"]}


def tag_aufschluesselung(z: dict):
    """Aufschlüsselung in einer Tageszeile von GET /woche (Seite Tag), sonst None."""
    return next((z[k] for k in TAG_SCHLUESSEL if k in z), None)


class Regeln(unittest.TestCase):
    """Jeder Test mit eigenem Stand der Voreinstellungen (06:00–20:00, Tagesgrenze 10:00, über 6:00 30 Minuten)."""

    def setUp(self):
        """Öffnet einen eigenen Stand der Voreinstellungen."""
        self._stand = konfig.eigener_stand()
        self._stand.__enter__()

    def tearDown(self):
        """Schließt den eigenen Stand wieder."""
        self._stand.__exit__(None, None, None)


# Fälle: (Name, Einträge, Tag, Freigabe, erwartet netto, Kappzeit, Lücken, Hand, Pflicht) – alles von Hand gerechnet
FAELLE = {
    # 08–12 und 13–17: Lücke 60 deckt 30 Pflichtpause
    "luecke_erfuellt": ([roh("ho", "08:00", "12:00"), roh("ho", "13:00", "17:00")], DI, False,
                        [240, 240], NULL, [(720, 780, 60)], [0, 0], [0, 0]),
    # Gesamt 8:10, Lücke 10: es fehlen 20, vom letzten Eintrag
    "rest_vom_letzten": ([roh("ho", "08:00", "12:00"), roh("dst", "12:10", "16:10")], DI, False,
                         [240, 220], NULL, [(720, 730, 10)], [0, 0], [0, 20]),
    # Gesamt 6:41 -> 30, Lücke 1, es fehlen 29: der letzte Eintrag hat nur 10, die übrigen 19 vom Eintrag davor
    "rest_reicht_nicht": ([roh("dst", "08:00", "14:30"), roh("dst", "14:31", "14:41")], DI, False,
                          [371, 0], NULL, [(870, 871, 1)], [0, 0], [19, 10]),
    # Pause von Hand 10 im ersten Eintrag zählt an: es fehlen 10, vom letzten
    "hand_zaehlt_an": ([roh("ho", "08:00", "12:00", 10), roh("ho", "12:10", "16:10")], DI, False,
                       [230, 230], NULL, [(720, 730, 10)], [10, 0], [0, 10]),
    # Letzter Eintrag mit Pause von Hand ausdrücklich 0: die fehlenden 20 gehen vom ersten ab
    "hand_aus_beim_letzten": ([roh("ho", "08:00", "12:00"), roh("ho", "12:10", "16:10", AUS)], DI, False,
                              [220, 240], NULL, [(720, 730, 10)], [0, 0], [20, 0]),
    # Alle Einträge ausdrücklich 0: keine Pflichtpause
    "alle_aus": ([roh("dst", "06:00", "14:30", AUS)], DI, False, [510], NULL, [], [0], [0]),
    # Pause von Hand 60 bei nur 30 Minuten innerhalb (K1): zählt nur 30 an; Gesamt 7:00, Lücke 0 -> nichts fehlt
    "hand_laenger_als_innen": ([roh("ho", "05:00", "06:30", 60), roh("ho", "06:30", "13:00")], DI, False,
                               [0, 390], {"vor": 60, "nach": 0, "ueber": 0}, [], [60, 0], [0, 0]),
    # Überlappende Einträge sind keine negative Lücke und zählen ihre gemeinsame Stunde einmal (K4); Gesamt 5:00 -> keine Pflichtpause
    "ueberlappend": ([roh("ho", "08:00", "12:00"), roh("ho", "11:00", "13:00")], DI, False,
                     [240, 60], NULL, [], [0, 0], [0, 0]),
    # Ganz außerhalb der Regelarbeitszeit: alles Kappzeit, keine Pflichtpause
    "kein_eintrag_in_regelzeit": ([roh("dst", "20:30", "22:00")], DI, False, [0], {"vor": 0, "nach": 90, "ueber": 0}, [], [0], [0]),
    # 05:00–17:00: 60 vor der Regelzeit, 30 Pflichtpause, 6:30+4:00 = 10:30 -> 30 über der Tagesgrenze
    "kappzeit_alle_gruende": ([roh("dst", "05:00", "17:00")], DI, False, [600], {"vor": 60, "nach": 0, "ueber": 30}, [], [0], [30]),
    "kappzeit_mit_freigabe": ([roh("dst", "05:00", "17:00")], DI, True, [630], {"vor": 60, "nach": 0, "ueber": 0}, [], [0], [30]),
    # Laufende Uhr in der Minute des Kommens (0 Minuten): Lücke 30 deckt die Pflichtpause für Gesamt 6:30
    "null_minuten": ([roh("ho", "06:00", "12:00"), roh("ho", "12:30", "12:30")], DI, False, [360, 0], NULL, [(720, 750, 30)], [0, 0], [0, 0]),
    "nur_null_minuten": ([roh("ho", "08:00", "08:00")], DI, False, [0], NULL, [], [0], [0]),
    # Mitternacht: 18:00–02:00 (26:00), nur 2 h innerhalb der Regelzeit -> keine Pflichtpause, 6 h Kappzeit nach
    "mitternacht": ([roh("ho", "18:00", "26:00")], DI, False, [120], {"vor": 0, "nach": 360, "ueber": 0}, [], [0], [0]),
    # Vor dem Stichtag: keine Kappzeit, Pflichtpause wie immer
    "vor_stichtag": ([roh("dst", "05:00", "17:00")], VOR_STICHTAG, False, [690], NULL, [], [0], [30]),
    # Schaltjahr und Feiertag rechnen gleich
    "schaltjahr": ([roh("dst", "05:30", "17:00")], date(2028, 2, 29), False, [600], {"vor": 30, "nach": 0, "ueber": 30}, [], [0], [30]),
    "feiertag": ([roh("dst", "06:00", "17:00")], date(2030, 12, 25), False, [600], {"vor": 0, "nach": 0, "ueber": 30}, [], [0], [30]),
    # Stunden ohne Uhrzeit: keine Lücken, keine Pflichtpause
    "ohne_uhrzeit": ([ohne_uhrzeit("ho", 300)], DI, False, [300], NULL, [], [0], [0]),
}


class WaechterTagesrechnung(Regeln):
    """Wächter: Die Tagesrechnung liefert für jeden Fall die von Hand gerechneten Werte (grün vor und nach dem Bau)."""

    def test_netto_und_kappzeit(self):
        for name, (liste, d, frei, soll, kapp, *_rest) in FAELLE.items():
            with self.subTest(name):
                self.assertEqual(netto(liste, d, frei), (soll, kapp))

    def test_pause_je_eintrag_ist_hand_plus_pflicht(self):
        # Pause von Hand länger als die Zeit innerhalb zählt in der Pause nur bis dahin (K5): 05:00–06:30 mit 60 hat innerhalb nur 30
        gekappt = {"hand_laenger_als_innen": [30, 0]}
        for name, (liste, d, frei, *_m, hand, pflicht) in FAELLE.items():
            with self.subTest(name):
                erwartet = gekappt.get(name, [h + p for h, p in zip(hand, pflicht)])
                self.assertEqual(regeln.pausen_je_eintrag([list(e) for e in liste], d, frei), erwartet)

    def test_herbstnacht(self):
        """01:00–07:00 Wanduhr am Tag der Herbst-Umstellung sind 7 echte Stunden; 01:00–06:00 (6 echte) sind Kappzeit vor."""
        achse = stempel.achse_von(HERBST)
        self.assertIsNotNone(achse, "Testdatum ohne Zeitumstellung")
        liste = [["ho", achse(60), achse(420), 0, 0]]
        self.assertEqual(netto(liste, HERBST, achse=achse), ([60], {"vor": 360, "nach": 0, "ueber": 0}))


class Aufschluesselung(Regeln):
    """Aufschlüsselung des Kerns: dieselben Fälle, je Teil getrennt (rot, bis das Bauteam sie liefert)."""

    def test_luecken(self):
        for name, (liste, d, frei, _s, _k, luecken, *_r) in FAELLE.items():
            if name in OHNE_AUFSCHLUESSELUNG:
                continue
            with self.subTest(name):
                self.assertEqual(aufschluesselung(self, liste, d, frei)["luecken"], luecken)

    def test_pause_von_hand_je_eintrag(self):
        for name, (liste, d, frei, _s, _k, _l, hand, _p) in FAELLE.items():
            if name in OHNE_AUFSCHLUESSELUNG:
                continue
            with self.subTest(name):
                self.assertEqual(aufschluesselung(self, liste, d, frei)["hand"], hand)

    def test_pflichtpause_je_eintrag(self):
        for name, (liste, d, frei, *_m, pflicht) in FAELLE.items():
            if name in OHNE_AUFSCHLUESSELUNG:
                continue
            with self.subTest(name):
                self.assertEqual(aufschluesselung(self, liste, d, frei)["pflicht"], pflicht)

    def test_kappzeit_wie_tagesrechnung(self):
        for name, (liste, d, frei, _s, kapp, *_r) in FAELLE.items():
            if name in OHNE_AUFSCHLUESSELUNG:
                continue
            with self.subTest(name):
                self.assertEqual(aufschluesselung(self, liste, d, frei)["kappzeit"], kapp)

    def test_vor_dem_stichtag_keine_aufschluesselung(self):
        """Tage vor regeln.KAPPZEIT_AB rechnen beim Ändern anders, darum keine Aufschlüsselung (None)."""
        self.assertIsNone(regeln.pausen_aufschluesseln([roh("dst", "05:00", "17:00")], VOR_STICHTAG, False))

    def test_pflichtpause_liegt_am_ende_des_blocks(self):
        """20 Minuten vom Eintrag 12:10–16:10 liegen 15:50–16:10."""
        a = aufschluesselung(self, FAELLE["rest_vom_letzten"][0])
        lage = [x for x in a["lage"] if isinstance(x, dict) and _minuten(x.get("min", x.get("minuten", 0)))]
        self.assertEqual([(x["eintrag"], _minuten(x["von"]), _minuten(x["bis"])) for x in lage], [(1, 950, 970)])

    def test_pflichtpause_am_ende_der_regelzeit_wenn_danach_kappzeit(self):
        """05:00–17:00 mit Regelzeit bis 15:00: Kappzeit ab 15:00, die Pflichtpause liegt am Ende des Teils innerhalb (14:30–15:00)."""
        konfig.setzen({"regelzeit": ["06:00", "15:00"]})
        a = aufschluesselung(self, [roh("dst", "05:00", "17:00")])
        lage = [x for x in a["lage"] if isinstance(x, dict)]
        self.assertEqual([(_minuten(x["von"]), _minuten(x["bis"])) for x in lage], [(870, 900)])
        self.assertEqual(a["kappzeit"], {"vor": 60, "nach": 120, "ueber": 0})

    def test_herbstnacht_kappzeit(self):
        achse = stempel.achse_von(HERBST)
        a = aufschluesselung(self, [["ho", achse(60), achse(420), 0, 0]], HERBST, achse=achse)
        self.assertEqual((a["kappzeit"], a["pflicht"]), ({"vor": 360, "nach": 0, "ueber": 0}, [0]))

    def test_regel_zwei_stufen(self):
        konfig.setzen({"pausen": [[360, 30], [540, 45]]})
        self.assertEqual(aufschluesselung(self, FAELLE["luecke_erfuellt"][0])["regel"], [[360, 30], [540, 45]])
        text = stempel.pausen_text(DI, regeln.pausen_aufschluesseln(FAELLE["luecke_erfuellt"][0], DI, False))
        for teil in ("30 min über 6 Std.", "45 min über 9 Std."):
            self.assertIn(teil, text)

    def test_zwei_stufen_anteilig(self):
        """Gesamt 9:10 bei Stufen 6:00/0:30 und 9:00/0:45: 40 Minuten Pflichtpause (anteilig), vom einzigen Eintrag."""
        konfig.setzen({"pausen": [[360, 30], [540, 45]]})
        self.assertEqual(aufschluesselung(self, [roh("dst", "06:00", "15:10")])["pflicht"], [40])

    def test_regel_des_tages_beim_jahreswechsel(self):
        """Ab 01.01.2031 gilt eine eigene Regel (45 ab 8 h): 31.12.2030 zieht 30 ab, 02.01.2031 bei 7 h nichts; der Regeltext folgt dem Tag."""
        konfig.aendern({"pausen": [[480, 45]]}, "ab_datum", "2031-01-01")
        alt = aufschluesselung(self, [roh("dst", "08:00", "15:00")], date(2030, 12, 31))
        neu = aufschluesselung(self, [roh("dst", "08:00", "15:00")], date(2031, 1, 2))
        self.assertEqual((alt["pflicht"], neu["pflicht"]), ([30], [0]))
        self.assertEqual((alt["regel"], neu["regel"]), ([[360, 30]], [[480, 45]]))

    def test_teilzeit_aendert_nichts(self):
        konfig.setzen({"wochenstunden": 20})
        a = aufschluesselung(self, [roh("dst", "06:00", "17:00")])
        self.assertEqual((a["pflicht"], a["kappzeit"]), ([30], {"vor": 0, "nach": 0, "ueber": 30}))

    def test_aufschluesselung_aendert_die_liste_nicht(self):
        liste = [roh("ho", "08:00", "12:00"), roh("dst", "12:10", "16:10")]
        kopie = [list(e) for e in liste]
        f = next((getattr(regeln, n) for n in KERN_NAMEN if hasattr(regeln, n)), None)
        if f is None:
            self.fail("Schnittstelle fehlt (Bauteam)")
        f(liste, DI, False)
        self.assertEqual(liste, kopie)


class TagRoute(Regeln):
    """GET /woche für die Seite Tag (stempel.mit_eintraegen mit seite_tag) und die Exporte."""

    def setUp(self):
        """Frische Datenbank mit eigenem Stand der Voreinstellungen."""
        super().setUp()
        self.db = frisch()

    def speichern(self, *bloecke, d=DI):
        """Speichert den Tag d über das Blatt mit Blöcken (art, kommen, gehen[, Pause von Hand hh:mm])."""
        eintraege = [{"art": b[0], "kommen": b[1], "gehen": b[2], "pause": b[3] if len(b) > 3 else ""} for b in bloecke]
        tag_speichern(self.db, {"datum": d.isoformat(), "eintraege": eintraege})

    def zeile(self, seite_tag=True, d=DI):
        """Tageszeile zu d aus GET /woche (seite_tag) bzw. wie für Monat und Exporte."""
        kw = d.isocalendar()
        antwort = stempel.mit_eintraegen(self.db, bericht.woche(self.db, kw[0], kw[1]), "hhmm", seite_tag=seite_tag)
        return next(z for z in antwort["tage"] if z["datum"] == d.isoformat())

    def test_alte_felder_bleiben(self):
        """Wächter: Lücke ist keine Pause, Einträge wie bisher (rückwärts verträglich)."""
        self.speichern(("ho", "08:00", "12:00"), ("dst", "12:10", "16:10"))
        z = self.zeile()
        self.assertEqual(z["eintraege_pause"], "00:20")
        self.assertEqual(z["eintraege_summe"], "07:40")
        self.assertEqual([(e["kommen"], e["gehen"], e["dauer"], e["pause"]) for e in z["eintraege"]],
                         [("08:00", "12:00", "04:00", ""), ("12:10", "16:10", "03:40", "00:20")])

    def test_export_ohne_neue_felder_je_eintrag(self):
        """Wächter: Die Exportzeilen (CSV, JSON) bekommen keine Felder der Leiste je Eintrag (export._mit_bloecken kopiert die Einträge)."""
        self.speichern(("ho", "08:00", "12:00"), ("dst", "12:10", "16:10"))
        zeilen = export.monat_zeilen(stempel.mit_eintraegen(self.db, bericht.monat(self.db, DI.year, DI.month), "hhmm"))
        z = next(x for x in zeilen if x["datum"] == DI.isoformat())
        self.assertTrue(all(set(e) <= ALTE_EINTRAG_FELDER for e in z["eintraege"]), z["eintraege"])
        self.assertFalse(set(TAG_SCHLUESSEL) & set(z))

    def test_tag_liefert_aufschluesselung(self):
        self.speichern(("ho", "08:00", "12:00"), ("dst", "12:10", "16:10"))
        self.assertIsNotNone(tag_aufschluesselung(self.zeile()), "GET /woche (Seite Tag) ohne Aufschlüsselung (Bauteam)")

    def test_tag_mit_einem_eintrag_liefert_aufschluesselung(self):
        self.speichern(("dst", "05:00", "17:00"))
        self.assertIsNotNone(tag_aufschluesselung(self.zeile()))

    def test_tag_ohne_uhrzeit_ohne_leiste(self):
        """Stunden ohne Uhrzeit: keine Leiste, also keine Aufschlüsselung oder eine ohne Lücken und ohne Pflichtpause."""
        tag_speichern(self.db, {"datum": DI.isoformat(), "ho": "05:00", "dst": "00:00", "art": ""})
        a = tag_aufschluesselung(self.zeile())
        if a is not None:
            self.assertFalse(a.get("luecken"))
            self.assertFalse(any(_je_eintrag(a.get("pflicht", []), 1, "pflicht")))


class LaufendeUhr(Regeln):
    """Hinweis zur Pflichtpause an der laufenden Stempeluhr (Werte aus der Regel des Tages)."""

    def setUp(self):
        """Frische Datenbank mit eigenem Stand der Voreinstellungen."""
        super().setUp()
        self.db = frisch()

    def pflicht_felder(self, jetzt):
        """Felder der Antwort von stempel.status, deren Name „pflicht“ oder „pause“ enthält (Hinweis der Karte)."""
        s = stempel.status(self.db, jetzt)
        return {k: v for k, v in s.items() if "pflicht" in k or "pausen_hinweis" in k}

    def test_vor_der_schwelle(self):
        stempel.start(self.db, "ho", datetime(2030, 3, 12, 8, 0))
        self.assertTrue(self.pflicht_felder(datetime(2030, 3, 12, 13, 18)), "Hinweis zur Pflichtpause fehlt in status (Bauteam)")

    def test_nach_der_schwelle(self):
        stempel.start(self.db, "ho", datetime(2030, 3, 12, 8, 0))
        self.assertTrue(self.pflicht_felder(datetime(2030, 3, 12, 14, 30)), "Hinweis zur Pflichtpause fehlt in status (Bauteam)")

    def test_ohne_laufende_uhr_kein_hinweis(self):
        self.assertFalse(self.pflicht_felder(datetime(2030, 3, 12, 13, 0)))


if __name__ == "__main__":
    unittest.main()
