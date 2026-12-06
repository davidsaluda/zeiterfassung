# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Eigenschaftstests des Rechenkerns mit Zufallsdaten (Debugging 29.11.2026, Team zufallstests), nur Standardbibliothek.
Fester Samen je Test (SAMEN, über ZUFALL_SAMEN änderbar), je Test einige tausend Fälle (Tests mit Datenbank weniger). Ein roter Fall nennt Samen
und Eingabe, damit er sich nachstellen lässt. Geprüft werden Eigenschaften, die für jede Eingabe gelten müssen, keine nachgebaute Rechnung:
Tagesrechnung (regeln.tag_rechnen), Quote, Jahreslimits mit Startwerten, angesparter Urlaub, Summen über Tage, Wochen, Monate und Jahre.
Zwei behobene Fehler (Funde des Debuggings 29.11.2026: Pflichtpause mit Eintrag ganz außerhalb, Jahreslimit Gleittage mit Startwerten) haben
eigene Tests mit festen Beispielen; die Zufallsgeneratoren lassen ihren Auslöser weiter weg."""
import os
import random
import unittest
from datetime import date, timedelta

from daten import konfig
from kern import regeln, urlaub, woche
from kern.regeln import OHNE_UHRZEIT, Abschnitt, Tag
from routen import routen_zeiten
from tests.vorlage import frisch

SAMEN = int(os.environ.get("ZUFALL_SAMEN", "20261129"))
FAELLE_TAG = 3000                         # Fälle je Eigenschaft der Tagesrechnung (reine Rechnung, schnell)
FAELLE_QUOTE = 3000
FAELLE_JAHR = 12                          # Jahressummen mit Zerlegung in Monate und Wochen (je rund 400 Summen)
FAELLE_LIMIT = 300                        # Jahreslimit im Rechenkern (ganzen_tag_pruefen)
FAELLE_DB = 8                             # Jahreslimit über tag_speichern (Datenbank)
FAELLE_KONTO = 2000                       # angesparter Urlaub
GEHEN_BIS = 30 * 60                       # Einträge enden höchstens 06:00 am Folgetag (Tag mit Mitternacht)
EINTRAEGE_MAX = 4
ORTE = ("ho", "dst")
JAHRE_53_KW = (2026, 2032)                # Jahre mit KW 53
SCHALTJAHRE = (2028, 2032)
REGELN_VARIANTEN = (                      # Regeln, unter denen die Tagesrechnung gelten muss (ab Werk zuerst)
    {},
    {"pausen": [[360, 30], [540, 45]], "regelzeit": [7 * 60, 19 * 60], "tagesgrenze_min": 9 * 60},
    {"regelzeit_an": False},
    {"tagesgrenze_an": False, "pausen": [[240, 15], [480, 60]]},
)
SUMMEN_FELDER = ("ho_min", "dst_min", "ho_tage", "dst_tage", "urlaub", "angespart", "gleittage", "krank", "krank_attest", "krank_dienst",
                 "familientage", "sonderurlaub", "kind_krank", "elternzeit_tage", "soll_tage", "soll_min", "geplant_min", "aufgefuellt_min")
ARTEN_ZUFALL = ("", "", "", "", "urlaub", "angespart", "gleittag", "krank", regeln.KRANK_ATTEST, regeln.KRANK_IM_DIENST, "familientag",
                "freizeit", regeln.SONDERURLAUB, regeln.KIND_KRANK, regeln.ELTERNZEIT)
OHNE_MINUTEN = set(regeln.ABWESEND)       # Arten ganzer Tage ohne Arbeitszeit


class MitRegeln(unittest.TestCase):
    """Jeder Test mit eigenem Regelstand (ab Werk), damit kein anderer Test die Regeln verändert."""

    def setUp(self):
        """Eigener Regelstand und Zufall mit festem Samen je Testmethode."""
        self._stand = konfig.eigener_stand()
        self._stand.__enter__()
        konfig.zuruecksetzen()
        self.z = random.Random(f"{SAMEN}:{self.id()}")

    def tearDown(self):
        """Regelstand wieder freigeben."""
        self._stand.__exit__(None, None, None)

    def regeln(self, variante: dict) -> None:
        """Setzt eine Regel-Variante rückwirkend für alle Tage."""
        konfig.zuruecksetzen()
        if variante:
            konfig.setzen(variante)


# ---------- Tagesrechnung ----------

def regelzeit_am(d: date) -> tuple:
    """(Beginn, Ende) der Regelarbeitszeit am Tag d; ohne Regelzeit (abgeschaltet oder vor KAPPZEIT_AB) der ganze Tag mit Mitternacht."""
    rz, _ = regeln.kappzeit_regeln(d)
    return rz or (0, regeln.GEHEN_MAX_MIN)


def innen(e, rz) -> int:
    """Minuten eines Eintrags mit Uhrzeit innerhalb der Regelarbeitszeit."""
    return max(0, min(e[2], rz[1]) - max(e[1], rz[0]))


def eintraege(z: random.Random, rz) -> list:
    """Zufällige Einträge eines Tages: 1 bis EINTRAEGE_MAX Einträge mit Uhrzeit, ohne Überschneidung (die Rechnung zählt Überschneidungen
    doppelt, die Eingabe lehnt sie ab), jeder mit Zeit innerhalb der Regelarbeitszeit (ein Eintrag ganz außerhalb hat
    einen eigenen Test); manchmal dazu ein Eintrag ohne Uhrzeit. Pause von Hand 0 bis zur Dauer des Eintrags."""
    while True:
        n = z.randint(1, EINTRAEGE_MAX)
        punkte = sorted(z.sample(range(0, GEHEN_BIS + 1), 2 * n))
        liste = [[z.choice(ORTE), punkte[2 * i], punkte[2 * i + 1], 0, 0] for i in range(n)]
        if all(e[1] < regeln.TAG_MIN and innen(e, rz) > 0 for e in liste):
            break
    for e in liste:
        if z.random() < 0.3:
            e[3] = z.randint(0, min(regeln.PAUSE_HAND_MAX_MIN, e[2] - e[1]))
    if z.random() < 0.2:
        liste.insert(z.randrange(len(liste) + 1), [z.choice(ORTE), OHNE_UHRZEIT, OHNE_UHRZEIT, 0, z.randint(0, 600)])
    return liste


def tag_nach(z: random.Random) -> date:
    """Ein Tag ab KAPPZEIT_AB bis Ende 2032 (Jahreswechsel, Schaltjahr und KW 53 liegen darin)."""
    return regeln.KAPPZEIT_AB + timedelta(days=z.randint(0, (date(2032, 12, 31) - regeln.KAPPZEIT_AB).days))


def mit_uhrzeit(liste) -> list:
    """Nur die Einträge mit Uhrzeit."""
    return [e for e in liste if e[1] != OHNE_UHRZEIT]


class Tagesrechnung(MitRegeln):
    """Eigenschaften von regeln.tag_rechnen über alle Regel-Varianten, Tage ab KAPPZEIT_AB, Einträge mit und ohne Uhrzeit."""

    def faelle(self, vor_kappzeit=False):
        """Liefert (Tag, Einträge, Freigabe) für jede Regel-Variante, je FAELLE_TAG / Zahl der Varianten Fälle."""
        for variante in REGELN_VARIANTEN:
            self.regeln(variante)
            for _ in range(FAELLE_TAG // len(REGELN_VARIANTEN)):
                d = (regeln.KAPPZEIT_AB - timedelta(days=self.z.randint(1, 3000))) if vor_kappzeit else tag_nach(self.z)
                yield d, eintraege(self.z, regelzeit_am(d)), self.z.random() < 0.3

    def test_netto_nie_negativ_ganze_minuten_hoechstens_zeit_innerhalb(self):
        """Netto je Eintrag ist eine ganze Zahl ab 0 und höchstens die Zeit innerhalb der Regelarbeitszeit minus Pause von Hand;
        ein Eintrag ohne Uhrzeit behält seine Minuten bis auf die Kappung über der Tagesgrenze."""
        for d, liste, freigabe in self.faelle():
            rz = regelzeit_am(d)
            aus, _ = regeln.tag_rechnen(liste, d, freigabe)
            for e, n in zip(liste, aus):
                fall = f"Samen {SAMEN}, {d}, {liste}, Freigabe {freigabe}: {aus}"
                self.assertIsInstance(n[4], int, fall)
                self.assertGreaterEqual(n[4], 0, fall)
                grenze = e[4] if e[1] == OHNE_UHRZEIT else max(0, innen(e, rz) - e[3])
                self.assertLessEqual(n[4], grenze, fall)

    def test_pflichtpause_nach_pausenregel(self):
        """Mit Freigabe (ohne Kappung über der Tagesgrenze): Netto aller Einträge mit Uhrzeit = Anwesenheit innerhalb (erstes Kommen bis
        letztes Gehen) minus der größeren von Pflichtpause (pause_auto) und tatsächlicher Pause (Lücken plus Pause von Hand innerhalb), nie unter 0.
        Ein Eintrag ohne Uhrzeit bleibt unverändert."""
        for d, liste, _ in self.faelle():
            rz = regelzeit_am(d)
            mit = mit_uhrzeit(liste)
            von, bis = max(min(e[1] for e in mit), rz[0]), min(max(e[2] for e in mit), rz[1])
            anwesend = bis - von
            luecken = anwesend - sum(innen(e, rz) for e in mit)
            pause = luecken + sum(min(e[3], innen(e, rz)) for e in mit)
            erwartet = max(0, anwesend - max(regeln.pause_auto(anwesend, d), pause))
            aus, kapp = regeln.tag_rechnen(liste, d, True)
            fall = f"Samen {SAMEN}, {d}, {liste}: {aus}"
            self.assertEqual(sum(e[4] for e in mit_uhrzeit(aus)), erwartet, fall)
            self.assertEqual([e[4] for e in aus if e[1] == OHNE_UHRZEIT], [e[4] for e in liste if e[1] == OHNE_UHRZEIT], fall)
            self.assertEqual(kapp["ueber"], 0, fall)

    def test_kappzeit_ausserhalb_und_ueber_der_tagesgrenze(self):
        """Kappzeit „vor“ und „nach“ = Zeit der Einträge vor dem Beginn bzw. nach dem Ende der Regelarbeitszeit (auch mit Freigabe);
        „ueber“ = was netto über der Tagesgrenze liegt, höchstens die Zeit der Einträge mit Uhrzeit, mit Freigabe 0. Danach liegt der Tag
        höchstens auf der Grenze, außer die Einträge ohne Uhrzeit allein liegen schon darüber."""
        for d, liste, freigabe in self.faelle():
            rz = regelzeit_am(d)
            mit = mit_uhrzeit(liste)
            aus, kapp = regeln.tag_rechnen(liste, d, freigabe)
            fall = f"Samen {SAMEN}, {d}, {liste}, Freigabe {freigabe}: {aus} {kapp}"
            self.assertEqual(kapp["vor"], sum(max(0, min(e[2], rz[0]) - e[1]) for e in mit), fall)
            self.assertEqual(kapp["nach"], sum(max(0, e[2] - max(e[1], rz[1])) for e in mit), fall)
            ohne_grenze, _ = regeln.tag_rechnen(liste, d, True)
            vorher, vorher_mit = sum(e[4] for e in ohne_grenze), sum(e[4] for e in mit_uhrzeit(ohne_grenze))
            grenze = regeln.tagesgrenze(d)
            erwartet = 0 if freigabe or not grenze else min(vorher_mit, max(0, vorher - grenze))
            self.assertEqual(kapp["ueber"], erwartet, fall)
            self.assertEqual(sum(e[4] for e in aus), vorher - kapp["ueber"], fall)
            if grenze and not freigabe:
                self.assertLessEqual(sum(e[4] for e in aus), max(grenze, sum(e[4] for e in liste if e[1] == OHNE_UHRZEIT)), fall)

    def test_reihenfolge_der_eintraege_egal(self):
        """Dieselben Einträge in anderer Reihenfolge ergeben dieselbe Kappzeit und je Eintrag dieselben Minuten netto und dieselbe Pause."""
        for d, liste, freigabe in self.faelle():
            gemischt = [list(e) for e in liste]
            self.z.shuffle(gemischt)
            je_eintrag = {}
            for fassung in (liste, gemischt):
                aus, kapp = regeln.tag_rechnen(fassung, d, freigabe)
                pausen = regeln.pausen_je_eintrag(fassung, d, freigabe)
                je_eintrag.setdefault("kapp", []).append(kapp)
                je_eintrag.setdefault("netto", []).append(sorted((tuple(e[:4]), n[4], p) for e, n, p in zip(fassung, aus, pausen)))
            fall = f"Samen {SAMEN}, {d}, {liste} / {gemischt}"
            self.assertEqual(*je_eintrag["kapp"], fall)
            self.assertEqual(*je_eintrag["netto"], fall)

    def test_tage_vor_kappzeit_ab_ohne_kappzeit(self):
        """Vor KAPPZEIT_AB gibt es keine Kappzeit (auch über 10 Stunden und außerhalb 06:00–20:00); die Pflichtpause gilt über den ganzen Tag."""
        for d, liste, freigabe in self.faelle(vor_kappzeit=True):
            aus, kapp = regeln.tag_rechnen(liste, d, freigabe)
            fall = f"Samen {SAMEN}, {d}, {liste}: {aus} {kapp}"
            self.assertEqual(kapp, dict.fromkeys(regeln.KAPP_GRUENDE, 0), fall)
            mit = mit_uhrzeit(liste)
            anwesend = max(e[2] for e in mit) - min(e[1] for e in mit)
            pause = anwesend - sum(e[2] - e[1] for e in mit) + sum(e[3] for e in mit)
            self.assertEqual(sum(e[4] for e in mit_uhrzeit(aus)), max(0, anwesend - max(regeln.pause_auto(anwesend, d), pause)), fall)

    def test_bekannt_pflichtpause_mit_eintrag_ganz_ausserhalb(self):
        """Behobener Fehler (Fund „Pflichtpause zählt Lücke zu Einträgen ganz außerhalb der Regelarbeitszeit als Pause“, regeln._pflichtpause):
        05:00–05:30 plus 08:00–16:00 ergibt 450 Minuten netto (8 Stunden innerhalb, 30 Minuten Pflichtpause), ebenso 08:00–16:00 plus 21:00–22:00.
        Vor der Korrektur 480 (die Zeit 06:00–08:00 bzw. 16:00–20:00 galt als Lücke)."""
        d = date(2030, 3, 12)
        for liste in ([["dst", 300, 330, 0, 0], ["dst", 480, 960, 0, 0]], [["dst", 480, 960, 0, 0], ["ho", 1260, 1320, 0, 0]]):
            aus, _ = regeln.tag_rechnen(liste, d, False)
            self.assertEqual(sum(e[4] for e in aus), 450, liste)


# ---------- Quote ----------

def tage_zufall(z: random.Random, von: date, bis: date, dichte: float = 0.7) -> list:
    """Zufällige Tage zwischen von und bis: Arbeitstage mit HO und/oder Büro, ganze Tage ohne Minuten, „Krank im Dienst“ mit Teilzeit, auch 0 Minuten."""
    tage = []
    for d in regeln.tage_im_zeitraum(von, bis):
        if z.random() > dichte:
            continue
        art = z.choice(ARTEN_ZUFALL)
        ho = dst = 0
        if art not in OHNE_MINUTEN:
            ho = z.choice((0, 0, z.randint(0, 600)))
            dst = z.choice((0, z.randint(0, 600)))
        tage.append(Tag(d, ho=ho, dst=dst, art=art))
    return tage


def abschnitte_zufall(z: random.Random, jahr: int) -> list:
    """0 bis 2 Abschnitte im Jahr: Teilzeit mit gewählten Tagen, Stunden je Tag oder Elternzeit mit 0 h."""
    liste = []
    for _ in range(z.randint(0, 2)):
        von = date(jahr, 1, 1) + timedelta(days=z.randint(-20, 340))
        bis = von + timedelta(days=z.randint(0, 120))
        wahl = z.randrange(3)
        if wahl == 0:
            liste.append(Abschnitt(von, bis, wochenstunden=z.choice((20.0, 30.5, 32.0)), art="teilzeit", arbeitstage=z.choice(("Mo,Di,Mi,Do", "Di,Do", ""))))
        elif wahl == 1:
            liste.append(Abschnitt(von, bis, wochenstunden=24.0, art="teilzeit", arbeitstage="", tagesminuten="Mo:480,Mi:480,Fr:480"))
        else:
            liste.append(Abschnitt(von, bis, wochenstunden=0.0, art="elternzeit", arbeitstage=""))
    return liste


class Quote(MitRegeln):
    """Quote = HO / Ist (HO + Büro) minutengenau, rot erst über der Grenze (ab Werk 80 %), Auffüllung „Krank im Dienst“ nie in der Quote."""

    def test_quote_aus_summe(self):
        """summe: quote = ho_min / ist_min, ist_min = HO + Büro ohne Auffüllung, ist_soll_min mit Auffüllung, rot genau dann, wenn HO × 100 > Grenze × Ist."""
        for _ in range(FAELLE_QUOTE // 10):
            jahr = self.z.choice((2024, 2026, 2027, 2028, 2032))
            von = date(jahr, self.z.randint(1, 12), 1)
            bis = von + timedelta(days=self.z.randint(0, 40))
            tage, abschnitte = tage_zufall(self.z, von, bis), abschnitte_zufall(self.z, jahr)
            r = regeln.summe(tage, set(), abschnitte, von, bis, stichtag=date(jahr, 7, 1))
            grenze = regeln.ho_grenze(min(bis, date.today()))
            fall = f"Samen {SAMEN}, {von}–{bis}, {tage}"
            ho = sum(t.ho for t in tage)
            ist = ho + sum(t.dst for t in tage)
            self.assertEqual((r["ho_min"], r["ist_min"], r["ist_soll_min"]), (ho, ist, ist + r["aufgefuellt_min"]), fall)
            self.assertEqual(r["quote"], ho / ist if ist else None, fall)
            self.assertEqual(r["quote_rot"], ist > 0 and grenze < 100 and ho * 100 > grenze * ist, fall)
            self.assertEqual(r["an_grenze"], ist > 0 and grenze < 100 and ho * 100 == grenze * ist, fall)

    def test_grenze_genau_80_prozent_erlaubt(self):
        """Genau 80 % ist nicht rot, eine Minute HO mehr (bei gleichem Büro) ist rot."""
        for _ in range(FAELLE_QUOTE):
            buero = self.z.randint(1, 5000)
            ho = 4 * buero                                   # HO / (HO + Büro) = 80 %
            self.assertFalse(regeln.ueber_grenze(ho, ho + buero, 80), (ho, buero))
            self.assertTrue(regeln.an_grenze(ho, ho + buero, 80), (ho, buero))
            self.assertTrue(regeln.ueber_grenze(ho + 1, ho + 1 + buero, 80), (ho, buero))

    def test_buero_noetig_reicht_und_ist_kleinstmoeglich(self):
        """buero_noetig: Mit so viel Büro (Rest der geplanten Zeit HO) liegt die Quote am Ende nicht über der Grenze, wenn das überhaupt geht;
        eine Minute weniger reicht nicht. quote_ampel passt dazu (rot: nicht zu halten, gelb: Büro nötig, grün: keins nötig)."""
        for _ in range(FAELLE_QUOTE):
            ist = self.z.randint(0, 20000)
            ho = self.z.randint(0, ist)
            geplant = self.z.choice((0, self.z.randint(0, 20000)))
            grenze = self.z.choice((80, 80, 50, 100, 1))      # Regeln erlauben 1 bis 100 (konfig.GRENZEN)
            b = regeln.buero_noetig(ho, ist, geplant, grenze)
            ampel = regeln.quote_ampel(ho, ist, geplant, grenze)
            ende = ist + geplant
            fall = (ho, ist, geplant, grenze, b, ampel)
            self.assertTrue(0 <= b <= geplant, fall)
            haltbar = not regeln.ueber_grenze(ho, ende, grenze)          # mit Büro in der ganzen geplanten Zeit
            if haltbar:
                self.assertLessEqual((ho + geplant - b) * 100, grenze * ende, fall)
            if b > 0 and haltbar:
                self.assertGreater((ho + geplant - b + 1) * 100, grenze * ende, fall)
            self.assertEqual(ampel, regeln.AMPEL_ROT if not haltbar else (regeln.AMPEL_GELB if b else regeln.AMPEL_GRUEN), fall)


# ---------- Jahreslimits und angesparter Urlaub ----------

def startwerte_zufall(z: random.Random, jahr: int, art: str):
    """Startwerte „ab“ im Jahr (oder keine) mit einem Startwert der Art bis zum Limit."""
    if z.random() < 0.25:
        return None
    ab = date(jahr, 1, 2) + timedelta(days=z.randint(0, 360))
    grenze = regeln.gleittage_max(jahr) if art == "gleittag" else regeln.kind_krank_max(jahr)
    wert = z.randint(0, grenze)
    return konfig.Startwerte(ab=ab, ho_min=0, dst_min=0, urlaub=0, gleittage=wert if art == "gleittag" else 0, krank=0,
                             kind_krank=wert if art == regeln.KIND_KRANK else 0, gleitzeit_min=0, freizeit_min=0)


class Jahreslimit(MitRegeln):
    """Gleittage und Kind krank liegen im Jahr nie über dem Limit, Startwerte eingerechnet, so wie summe sie zählt."""

    ZAEHLER = {"gleittag": "gleittage", regeln.KIND_KRANK: "kind_krank"}

    def test_eingabepruefung_haelt_das_limit(self):
        """Tage in zufälliger Reihenfolge über ganzen_tag_pruefen eintragen (abgelehnte bleiben weg): summe zählt danach höchstens das Limit,
        auch mit Startwerten, Teilzeit, Elternzeit, eigenen freien Tagen und Feiertagen; Tage, die das Limit ablehnt, wären der Tag über dem Limit."""
        for _ in range(FAELLE_LIMIT):
            jahr = self.z.choice((2024, 2026, 2027, 2028))
            art = self.z.choice(tuple(self.ZAEHLER))
            sw = startwerte_zufall(self.z, jahr, art)
            abschnitte = abschnitte_zufall(self.z, jahr)
            eigene = {date(jahr, 1, 1) + timedelta(days=self.z.randint(0, 364)) for _ in range(self.z.randint(0, 3))}
            tage = list(regeln.tage_im_zeitraum(date(jahr, 1, 1), date(jahr, 12, 31)))
            arten = {}
            for d in self.z.sample(tage, 40):
                try:
                    regeln.ganzen_tag_pruefen(d, art, 0, eigene, abschnitte, arten, sw)
                except konfig.Meldung:
                    continue
                arten[d] = art
            grenze = regeln.gleittage_max(jahr) if art == "gleittag" else regeln.kind_krank_max(jahr)
            r = regeln.summe([Tag(d, art=a) for d, a in arten.items()], eigene, abschnitte, date(jahr, 1, 1), date(jahr, 12, 31),
                             stichtag=date(jahr, 12, 31), ab=sw.ab if sw else None, start=sw)
            self.assertLessEqual(r[self.ZAEHLER[art]], grenze, f"Samen {SAMEN}, {art}, {sw}, {sorted(arten)}")

    def speichern_bis_abgelehnt(self, db, art: str, jahr: int, werktage: list) -> None:
        """Trägt die Art über tag_speichern an den Tagen ein; abgelehnte Tage bleiben weg."""
        for d in werktage:
            try:
                routen_zeiten.tag_speichern(db, {"datum": d.isoformat(), "art": art, "ho": "", "dst": ""})
            except routen_zeiten.Fehler:
                pass

    def zaehler_nach_speichern(self, art: str) -> list:
        """(Zähler, Limit, Fall) je Fall: Startwerte setzen, an zufälligen Werktagen nach „ab“ über tag_speichern eintragen, summe mit Startwerten."""
        ergebnis = []
        for _ in range(FAELLE_DB):
            db = frisch()
            jahr = self.z.choice((2027, 2028, 2032, 2037))
            grenze = regeln.gleittage_max(jahr) if art == "gleittag" else regeln.kind_krank_max(jahr)
            ab = date(jahr, self.z.randint(3, 9), 1)              # ab März: genug Werktage vor ab für bis zu 20 Start-Gleittage
            start = self.z.randint(max(0, grenze - 3), grenze)
            werte = {"ab": ab.isoformat(), "ho_min": 0, "dst_min": 0, "urlaub": 0, "gleittage": start if art == "gleittag" else 0, "krank": 0,
                     "kind_krank": start if art == regeln.KIND_KRANK else 0, "gleitzeit_min": 0, "freizeit_min": 0}
            db.startwerte_setzen(werte, sichern=False)
            werktage = [d for d in regeln.tage_im_zeitraum(ab, ab + timedelta(days=40)) if regeln.ist_soll_tag(d, set(), [])]
            self.speichern_bis_abgelehnt(db, art, jahr, self.z.sample(werktage, 8))
            sw = db.startwerte_lesen()
            r = regeln.summe(db.tage(jahr), set(), [], date(jahr, 1, 1), date(jahr, 12, 31), stichtag=date(jahr, 12, 31), ab=sw.ab, start=sw)
            ergebnis.append((r[self.ZAEHLER[art]], grenze, f"Samen {SAMEN}, {art}, Start {start} ab {ab}"))
        return ergebnis

    def test_kind_krank_speichern_haelt_das_limit_mit_startwerten(self):
        """Über tag_speichern (Weg der Oberfläche): Kind krank bleibt mit Startwerten im Limit."""
        for zahl, grenze, fall in self.zaehler_nach_speichern(regeln.KIND_KRANK):
            self.assertLessEqual(zahl, grenze, fall)

    def test_bekannt_gleittage_speichern_ignoriert_startwerte(self):
        """Behobener Fehler (Fund „Jahreslimit Gleittage und Familientage beim Speichern ignoriert Startwerte, ab und Werktag“,
        routen_zeiten.tag_speichern zählte selbst statt regeln.ganzen_tag_pruefen): Start-Gleittage plus gespeicherte bleiben im Limit."""
        for zahl, grenze, fall in self.zaehler_nach_speichern("gleittag"):
            self.assertLessEqual(zahl, grenze, fall)


class AngesparterUrlaub(MitRegeln):
    """Angesparter Urlaub: je Herkunftsjahr höchstens ANSPAR_MAX Tage, nutzbar ANSPAR_JAHRE Jahre, ältestes Konto zuerst, nie mehr genommen als da ist."""

    def test_buchen_bis_leer(self):
        """Tage nacheinander buchen, immer vom nächsten Konto (naechstes_konto über buchbar): je Konto nie mehr als seine Tage, nur im
        Herkunftsjahr bis drei Jahre danach, immer das älteste buchbare Konto, ein Zuschlag erst ab zuschlag_ab."""
        for _ in range(FAELLE_KONTO):
            jahr = self.z.randint(2024, 2032)
            konten = []
            for herkunft in self.z.sample(range(jahr - 5, jahr + 1), self.z.randint(0, 4)):
                tage = self.z.choice((0, 0.5, 1, 2.5, self.z.randint(0, urlaub.ANSPAR_MAX)))
                urlaub.pruefe_konto(herkunft, tage)
                zuschlag = self.z.choice((0, 0, min(tage, 2)))
                konten.append(urlaub.Konto(herkunft, tage, zuschlag, date(jahr, 4, 1) if zuschlag else None))
            genommen = {}
            for d in sorted(self.z.sample(list(regeln.tage_im_zeitraum(date(jahr, 1, 1), date(jahr, 12, 31))), 25)):
                verf = urlaub.buchbar(konten, d, genommen)
                k = urlaub.naechstes_konto(verf)
                if k is None:
                    continue
                fall = f"Samen {SAMEN}, {d}, {konten}, {genommen}"
                self.assertEqual(k, min(verf), fall)
                self.assertLessEqual(d, urlaub.verfaellt_am(k), fall)
                self.assertGreaterEqual(d.year, k, fall)
                genommen[k] = genommen.get(k, 0) + 1
                kt = next(x for x in konten if x.herkunft == k)
                frei = kt.tage - (kt.zuschlag if kt.zuschlag_ab and d < kt.zuschlag_ab else 0)
                self.assertLessEqual(genommen[k], frei, fall)


# ---------- Summen über Zeiträume ----------

def iso_wochen(jahr: int) -> list:
    """(von, bis) jeder Kalenderwoche, die das Jahr berührt, auf das Jahr beschnitten (KW 1 und KW 52/53 über den Jahreswechsel)."""
    anfang, ende = date(jahr, 1, 1), date(jahr, 12, 31)
    d, liste = anfang - timedelta(days=anfang.weekday()), []
    while d <= ende:
        liste.append((max(d, anfang), min(d + timedelta(days=6), ende)))
        d += timedelta(days=7)
    return liste


def monate(jahr: int) -> list:
    """(von, bis) der zwölf Monate (Februar im Schaltjahr mit 29 Tagen)."""
    return [(date(jahr, m, 1), (date(jahr + (m == 12), m % 12 + 1, 1) - timedelta(days=1))) for m in range(1, 13)]


class Summen(MitRegeln):
    """Summen über Tage, Wochen, Monate und Jahre passen zusammen (Jahreswechsel, Schaltjahr, KW 53, Teilzeit, Elternzeit, Feiertage)."""

    def summen(self, tage, eigene, abschnitte, teile, stichtag) -> dict:
        """Summe der zählbaren Felder über die Teilzeiträume."""
        gesamt = dict.fromkeys(SUMMEN_FELDER, 0)
        for von, bis in teile:
            r = regeln.summe(tage, eigene, abschnitte, von, bis, stichtag=stichtag)
            for f in SUMMEN_FELDER:
                gesamt[f] += r[f]
        return gesamt

    def test_jahr_gleich_monate_gleich_wochen_gleich_tage(self):
        """Jahressumme = Summe der Monate = Summe der Kalenderwochen (beschnitten) = Summe der einzelnen Tage, je zählbarem Feld."""
        jahre = JAHRE_53_KW + SCHALTJAHRE + (2027,)
        for i in range(FAELLE_JAHR):
            jahr = jahre[i % len(jahre)]
            tage, abschnitte = tage_zufall(self.z, date(jahr, 1, 1), date(jahr, 12, 31)), abschnitte_zufall(self.z, jahr)
            eigene = {date(jahr, 1, 1) + timedelta(days=self.z.randint(0, 364)) for _ in range(self.z.randint(0, 3))}
            stichtag = date(jahr, 1, 1) + timedelta(days=self.z.randint(0, 364))
            r = regeln.summe(tage, eigene, abschnitte, date(jahr, 1, 1), date(jahr, 12, 31), stichtag=stichtag)
            jahr_werte = {f: r[f] for f in SUMMEN_FELDER}
            fall = f"Samen {SAMEN}, Jahr {jahr}, Stichtag {stichtag}, {abschnitte}"
            self.assertEqual(self.summen(tage, eigene, abschnitte, monate(jahr), stichtag), jahr_werte, fall)
            self.assertEqual(self.summen(tage, eigene, abschnitte, iso_wochen(jahr), stichtag), jahr_werte, fall)
            einzeln = [(d, d) for d in regeln.tage_im_zeitraum(date(jahr, 1, 1), date(jahr, 12, 31))]
            self.assertEqual(self.summen(tage, eigene, abschnitte, einzeln, stichtag), jahr_werte, fall)

    def test_kw_53_und_jahreswechsel(self):
        """Die Kalenderwoche über den Jahreswechsel zählt gleich, ob am Stück oder in die beiden Jahre geteilt; 2026 und 2032 haben 53 Wochen."""
        for jahr in JAHRE_53_KW:
            self.assertEqual(date(jahr, 12, 28).isocalendar()[1], 53)
        for _ in range(FAELLE_JAHR * 10):
            jahr = self.z.choice(JAHRE_53_KW + (2027, 2028))
            silvester = date(jahr, 12, 31)
            von, bis = silvester - timedelta(days=silvester.weekday()), silvester - timedelta(days=silvester.weekday()) + timedelta(days=6)
            tage = tage_zufall(self.z, von, bis, 0.9)
            abschnitte = abschnitte_zufall(self.z, jahr)
            stichtag = von + timedelta(days=self.z.randint(0, 6))
            am_stueck = self.summen(tage, set(), abschnitte, [(von, bis)], stichtag)
            geteilt = self.summen(tage, set(), abschnitte, [(von, silvester), (silvester + timedelta(days=1), bis)], stichtag)
            self.assertEqual(am_stueck, geteilt, f"Samen {SAMEN}, {von}–{bis}, {tage}")

    def test_gleitzeit_saldo_passt_zur_summe(self):
        """woche: Soll der Tage (soll_tag) = Soll aus summe plus das Tagessoll der Gleittage (die behalten ihr Soll fürs Konto);
        Saldo der Tage (saldo_tag) = Ist an Tagen, die nicht frei sind, plus Auffüllung minus dieses Soll."""
        for _ in range(FAELLE_JAHR * 2):
            jahr = self.z.choice(JAHRE_53_KW + SCHALTJAHRE + (2027,))
            von = date(jahr, self.z.randint(1, 12), 1)
            bis = von + timedelta(days=self.z.randint(0, 60))
            tage, abschnitte = tage_zufall(self.z, von, bis), abschnitte_zufall(self.z, jahr)
            im = {t.datum: t for t in tage}
            r = regeln.summe(tage, set(), abschnitte, von, bis, stichtag=bis)
            tage_liste = list(regeln.tage_im_zeitraum(von, bis))
            gleit_soll = sum(regeln.tagessoll_min(d, abschnitte) for d in tage_liste
                             if d in im and im[d].art == "gleittag" and regeln.ist_soll_tag(d, set(), abschnitte))
            soll = sum(woche.soll_tag(d, im.get(d), set(), abschnitte) for d in tage_liste)
            fall = f"Samen {SAMEN}, {von}–{bis}, {abschnitte}"
            self.assertEqual(soll, r["soll_min"] + gleit_soll, fall)
            ist_werktags = sum(im[d].ho + im[d].dst for d in tage_liste if d in im and not regeln.ist_frei(d, set()))
            saldo = sum(woche.saldo_tag(d, im.get(d), set(), abschnitte) for d in tage_liste)
            self.assertEqual(saldo, ist_werktags + r["aufgefuellt_min"] - soll, fall)


if __name__ == "__main__":
    unittest.main()
