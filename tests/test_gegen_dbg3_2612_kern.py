# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zur Fehlersuche 26.12.2026, Durchgang 3 (unabhängig vom Bauteam geschrieben): ein Zweitrechner, nur nach dem Text der Zählregeln in
CLAUDE.md geschrieben und ohne Code aus app/kern, gegen Tagesrechnung, Monats- und Jahressummen, Gleitzeit und Urlaub mit Zufallstagen (fester
Samen); Zufallsfolgen mit drei Geräten; gemerkte Konflikte alter Fassungen; Regeln speichern; Sammel-Import. Nur Wegwerf-Datenbanken."""
import calendar
import contextlib
import http.client
import json
import os
import random
import sys
import threading
import unittest
from datetime import date, timedelta
from unittest import mock

from daten import konfig, papierkorb, rueckgaengig, stempel, sync
from kern import bericht, regeln, woche
from kern.regeln import Abschnitt, Tag
from routen import routen_zeiten as rz
from routen.eingabe import Fehler
from routen.routen_einstellungen import EinstellungenRouten
from tests import test_gegen_dbg_2512_kern as g1  # als Modul: sonst liefen seine Testklassen hier doppelt
from tests.test_gegen_jahreswechsel_debug import deutsche_ortszeit
from tests.test_gegen_resturlaub import heute_ist
from tests.vorlage import server_starten, standard_db

TAG, FOLGETAG = g1.TAG, g1.FOLGETAG                       # Di 02.03.2027 ohne Feiertag und der Mittwoch danach
TAGE_JE_REGEL = 700                                       # Zufallstage je Regelsatz der Tagesrechnung
FOLGEN, SCHRITTE = 6, 45                                  # Zufallsfolgen mit drei Geräten und Schritte je Folge
WARTEN_S = 10
AUS = -1                                                  # Pause von Hand ausdrücklich 0


# ---- Zweitrechner: zählt jede Minute einzeln, nur nach dem Text der Zählregeln

def zweit_pause(spanne: int, stufen: list) -> int:
    """Pflichtpause: Minute für Minute wächst sie um eine Minute, solange die geltende Stufe noch nicht erreicht ist."""
    pause = 0
    for minute in range(1, spanne + 1):
        ziel = max((p for ab, p in stufen if minute > ab), default=0)
        pause += pause < ziel
    return pause


def zweit_abziehen(netto: dict, reihe: list, minuten: int) -> None:
    """Nimmt minuten einzeln vom letzten Eintrag der Reihe, der noch Zeit hat."""
    for _ in range(minuten):
        voll = [i for i in reihe if netto[i] > 0]
        if not voll:
            return
        netto[voll[-1]] -= 1


def zweit_tag(eintraege: list, regelzeit, stufen: list, grenze, freigabe) -> tuple:
    """Tagesrechnung. eintraege: (Ort, Kommen, Gehen, Pause von Hand); Rückgabe (netto je Eintrag, {"vor", "nach", "ueber"})."""
    # Die gemeinsame Zeit gehört dem früheren Kommen, dann dem längeren Eintrag, dann der größeren Pause von Hand
    reihe = sorted(range(len(eintraege)), key=lambda i: (eintraege[i][1], -eintraege[i][2], -eintraege[i][3], eintraege[i][0]))
    beginn, ende = regelzeit or (-10 ** 6, 10 ** 6)
    innen, kapp, belegt = dict.fromkeys(reihe, 0), {"vor": 0, "nach": 0, "ueber": 0}, set()
    for m in range(min(e[1] for e in eintraege), max(e[2] for e in eintraege)):
        besitzer = next((i for i in reihe if eintraege[i][1] <= m < eintraege[i][2]), None)
        if besitzer is None:
            continue
        if m < beginn:
            kapp["vor"] += 1
        elif m >= ende:
            kapp["nach"] += 1
        else:
            innen[besitzer] += 1
            belegt.add(m)
    hand = {i: min(max(0, eintraege[i][3]), innen[i]) for i in reihe}
    netto = {i: innen[i] - hand[i] for i in reihe}
    mit_pflicht = [i for i in reihe if eintraege[i][3] != AUS]
    beteiligt = [i for i in reihe if max(eintraege[i][1], beginn) < min(eintraege[i][2], ende)]
    if belegt and any(i in mit_pflicht for i in beteiligt):
        spanne = max(belegt) + 1 - min(belegt)
        zweit_abziehen(netto, mit_pflicht, max(0, zweit_pause(spanne, stufen) - (spanne - len(belegt)) - sum(hand.values())))
    if grenze and not freigabe:
        kapp["ueber"] = max(0, sum(netto.values()) - grenze)
        zweit_abziehen(netto, reihe, kapp["ueber"])
    return [netto[i] for i in range(len(eintraege))], kapp


# Ostersonntage aus dem Kalender abgelesen, damit auch die Feiertage unabhängig sind
OSTERN = {2027: date(2027, 3, 28), 2028: date(2028, 4, 16), 2029: date(2029, 4, 1)}
FEST_BAYERN = ((1, 1), (1, 6), (5, 1), (10, 3), (11, 1), (12, 24), (12, 25), (12, 26), (12, 31))
NACH_OSTERN = (-2, 1, 39, 50, 60)
WOCHENTAGE = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")
FASCHING_MIN = 240
# (von, bis, {Wochentag: Minuten}): 25 Std. an drei Tagen = 8:20; Elternzeit bis vor den Schalttag; 30:15 Std. auf fünf Tage = 6:03; Stunden je Tag
TEILZEIT = ((date(2027, 3, 17), date(2027, 8, 31), {"Mo": 500, "Di": 500, "Mi": 500}),
            (date(2027, 9, 1), date(2028, 2, 28), {}),
            (date(2028, 2, 29), date(2028, 12, 31), dict.fromkeys(WOCHENTAGE[:5], 363)),
            (date(2029, 5, 2), date(2029, 7, 31), {"Mo": 480, "Do": 361, "Fr": 300}))
ABSCHNITTE = (Abschnitt(TEILZEIT[0][0], TEILZEIT[0][1], 25.0, "teilzeit", "Mo,Di,Mi"),
              Abschnitt(TEILZEIT[1][0], TEILZEIT[1][1], 0.0, regeln.ELTERNZEIT, ""),
              Abschnitt(TEILZEIT[2][0], TEILZEIT[2][1], 30.25, "teilzeit", "Mo,Di,Mi,Do,Fr"),
              Abschnitt(TEILZEIT[3][0], TEILZEIT[3][1], 19.02, "teilzeit", "Mo,Do,Fr", tagesminuten="Mo:480,Do:361,Fr:300"))
EIGENE_FREI = date(2028, 5, 12)
GANZ_WEG = ("urlaub", "angespart", "gleittag", "krank", "krank_attest", "familientag", "freizeit", "sonderurlaub_tag", "kind_krank", "dienstbefreiung_tag", "elternzeit")
ZAEHLER = {"urlaub": "urlaub", "angespart": "angespart", "gleittag": "gleittage", "familientag": "familientage", "krank": "krank", "krank_attest": "krank",
           "sonderurlaub_tag": "sonderurlaub", "kind_krank": "kind_krank", "dienstbefreiung_tag": "dienstbefreiung"}
WERKTAGS = ("urlaub", "angespart", "gleittag", "familientag")


def zweit_frei(d: date) -> bool:
    """Wochenende, Feiertag in Bayern, Heiligabend, Silvester oder der eigene freie Tag."""
    return d.weekday() >= 5 or (d.month, d.day) in FEST_BAYERN or (d - OSTERN[d.year]).days in NACH_OSTERN or d == EIGENE_FREI


def zweit_soll(d: date):
    """Tagessoll in Minuten an einem Arbeitstag, sonst None."""
    plan = next((p for von, bis, p in TEILZEIT if von <= d <= bis), dict.fromkeys(WOCHENTAGE[:5], 480))
    soll = plan.get(WOCHENTAGE[d.weekday()])
    if soll is None or zweit_frei(d):
        return None
    return min(soll, FASCHING_MIN) if (OSTERN[d.year] - d).days == 47 else soll


def zweit_summe(tage: dict, von: date, bis: date, heute: date = date.max) -> dict:
    """Summen eines Zeitraums; Soll-Tage ohne Arbeit ab heute sind geplant (Vorgabe: alles ist vergangen). „konto“ ist die Änderung des Gleitzeit-Kontos (der Gleittag kostet sein Soll, freie Tage zählen nicht)."""
    r = dict.fromkeys(("ho_min", "dst_min", "ho_tage", "dst_tage", "soll_tage", "soll_min", "aufgefuellt_min", "befreit_min", "geplant_min", "krank_dienst", "konto", *ZAEHLER.values()), 0)
    for n in range((bis - von).days + 1):
        d = von + timedelta(days=n)
        t, soll = tage.get(d) or Tag(d), zweit_soll(d)
        r["ho_min"] += t.ho
        r["dst_min"] += t.dst
        r["dst_tage"] += t.dst > 0
        r["ho_tage"] += t.ho > 0 and not t.dst
        in_elternzeit = TEILZEIT[1][0] <= d <= TEILZEIT[1][1]
        if t.art in ZAEHLER and (not zweit_frei(d) and not in_elternzeit if t.art in WERKTAGS else soll is not None):
            r[ZAEHLER[t.art]] += 1
        dazu = 0
        if soll is not None:
            r["soll_tage"] += 1
            if t.art not in GANZ_WEG:
                fehlt = max(0, soll - t.ho - t.dst)
                befreit = min(t.befreit, fehlt)
                aufgefuellt = fehlt - befreit if t.art == "krank_dienst" else 0
                r["befreit_min"] += befreit
                r["aufgefuellt_min"] += aufgefuellt
                r["krank_dienst"] += t.art == "krank_dienst"
                r["soll_min"] += soll
                if d >= heute and not t.ho + t.dst and t.art != "krank_dienst":
                    r["geplant_min"] += soll - befreit
                dazu = befreit + aufgefuellt
            if t.art not in GANZ_WEG or t.art == "gleittag":
                r["konto"] -= soll
        if not zweit_frei(d):
            r["konto"] += t.ho + t.dst + dazu
    return r


def zufallseintraege(z: random.Random) -> list:
    """Ein bis vier Einträge, oft überlappend, mit gleichem Kommen, ohne Lücke, vor 06:00 oder über Mitternacht."""
    liste = []
    for _ in range(z.choice((1, 1, 2, 2, 3, 4))):
        kommen = z.choice((z.randrange(0, 1439), z.randrange(330, 900), 360, 480, liste[-1][2] if liste and liste[-1][2] < 1440 else 420))
        gehen = min(2880, kommen + z.choice((1, z.randrange(1, 90), z.randrange(60, 400), z.randrange(300, 900), 360, 390)))
        liste.append((z.choice(("ho", "dst")), kommen, gehen, z.choice((0, 0, 0, AUS, z.randrange(1, 60), 30, 200))))
    return liste


class ZweitrechnerTag(unittest.TestCase):
    """regeln.tag_rechnen gegen den Zweitrechner."""

    REGELN = ({}, {"regelzeit_an": False}, {"tagesgrenze_an": False}, {"pausen": [[360, 30], [540, 45]]}, {"pausen": []},
              {"regelzeit": [420, 1140], "tagesgrenze_min": 480, "pausen": [[240, 15], [360, 30], [540, 60]]})

    def setUp(self):
        """Eingebaute Regeln vor und nach dem Test."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)

    def vergleichen(self, eintraege: list, d: date, freigabe: int, achse=None, regelzeit=None) -> None:
        """Beide Rechner mit denselben Einträgen, dazu die App mit umgekehrter Reihenfolge."""
        w = konfig.fuer(d)
        if regelzeit is None and w["regelzeit_an"]:
            regelzeit = w["regelzeit"]
        netto, erwartet = zweit_tag(eintraege, regelzeit, w["pausen"], w["tagesgrenze_min"] if w["tagesgrenze_an"] else None, freigabe)
        for reihenfolge in (eintraege, eintraege[::-1]):
            liste, kapp = regeln.tag_rechnen([[*e, 0] for e in reihenfolge], d, freigabe, achse)
            # sortiert, weil ganz gleiche Einträge nicht zu unterscheiden sind
            self.assertEqual((sorted(map(tuple, liste)), kapp), (sorted((*e, n) for e, n in zip(eintraege, netto)), erwartet), f"{d} Freigabe {freigabe}")

    def test_zufallstage(self):
        for nr, werte in enumerate(self.REGELN):
            konfig.zuruecksetzen()
            konfig.setzen(werte)
            z = random.Random(2612 + nr)
            with self.subTest(regeln=werte):
                for _ in range(TAGE_JE_REGEL):
                    self.vergleichen(zufallseintraege(z), TAG, z.randrange(2))

    def test_zeitumstellung(self):
        """Regelarbeitszeit 01:00 bis 20:00 enthält den Sprung. Im Herbst liegt 20:00 eine echte Stunde später, im Frühjahr eine früher."""
        konfig.setzen({"regelzeit": [60, 1200]})
        with mock.patch.object(stempel, "_ortszeit", deutsche_ortszeit):
            for d, ende in ((date(2027, 10, 31), 1260), (date(2028, 3, 26), 1140), (date(2028, 10, 29), 1260)):
                z = random.Random(d.toordinal())
                with self.subTest(d=d):
                    for _ in range(TAGE_JE_REGEL // 2):
                        self.vergleichen(zufallseintraege(z), d, z.randrange(2), stempel.achse_von(d), (60, ende))

    def test_erster_tag_mit_kappzeit(self):
        """05:00 bis 21:00 am 25.11.2026: nur die Pause geht ab (15:30). Am 26.11.2026 zählt 06:00 bis 20:00 minus 0:30, gekappt auf 10:00."""
        for d, minuten, kapp in ((date(2026, 11, 25), 930, (0, 0, 0)), (date(2026, 11, 26), 600, (60, 60, 210))):
            with self.subTest(d=d):
                liste, k = regeln.tag_rechnen([["dst", 300, 1260, 0, 0]], d, 0)
                self.assertEqual((liste[0][4], k["vor"], k["nach"], k["ueber"]), (minuten, *kapp))


class ZweitrechnerSummen(unittest.TestCase):
    """Monats- und Jahressummen, Quote und Gleitzeit 2027 bis 2029 (Schaltjahr, Teilzeitwechsel, Elternzeit) gegen den Zweitrechner."""

    JAHRE = (2027, 2028, 2029)

    def zufallstage(self, z: random.Random) -> dict:
        """Je Kalendertag mit 75 % ein Eintrag beliebiger Art; der erste Tag immer, damit das Konto dort beginnt."""
        tage, d = {date(2027, 1, 1): Tag(date(2027, 1, 1), 1)}, date(2027, 1, 2)
        while d.year in self.JAHRE:
            if z.random() < 0.75:
                art = z.choice(("",) * 12 + GANZ_WEG[:-1] + ("krank_dienst",) * 4)
                arbeitet = art in ("", "krank_dienst")
                ho, dst = (z.choice((0, 0, z.randrange(1, 300), 240, 480)) for _ in "ab") if arbeitet or z.random() < 0.1 else (0, 0)
                befreit = z.choice((0, 0, 1, 120, 600)) if arbeitet else 0
                if ho or dst or art or befreit:
                    tage[d] = Tag(d, ho, dst, art, befreit=befreit)
            d += timedelta(days=1)
        return tage

    def pruefen(self, s: dict, erwartet: dict) -> None:
        """Alle Zähler, Quote und Überschreitung (80 %, genau darauf erlaubt)."""
        erwartet = {k: w for k, w in erwartet.items() if k != "konto"}
        self.assertEqual({k: s[k] for k in erwartet}, erwartet)
        ho, ist = erwartet["ho_min"], erwartet["ho_min"] + erwartet["dst_min"]
        self.assertEqual((s["ist_min"], s["ist_soll_min"]), (ist, ist + erwartet["aufgefuellt_min"] + erwartet["befreit_min"]))
        self.assertEqual((s["quote"], s["quote_rot"]), (ho / ist if ist else None, ist > 0 and 5 * ho > 4 * ist))

    def test_drei_jahre(self):
        for samen in range(10):
            db = standard_db(self)
            for a in ABSCHNITTE:
                db.abschnitt_speichern(a)
            db.jahr_setzen(2028, 30, [EIGENE_FREI])
            tage = self.zufallstage(random.Random(samen))
            db.tage_setzen([(t.datum, t.ho, t.dst, t.art, "", 0, "", 0, -1, -1, 0, t.befreit) for t in tage.values()])
            konto = 0
            with self.subTest(samen=samen), heute_ist(date(2030, 1, 2)):
                for j in self.JAHRE:
                    self.pruefen(bericht.jahr_summe(db, j), zweit_summe(tage, date(j, 1, 1), date(j, 12, 31)))
                    for m in range(1, 13):
                        ende = date(j, m, calendar.monthrange(j, m)[1])
                        erwartet = zweit_summe(tage, date(j, m, 1), ende)
                        self.pruefen(bericht._monat_summe(db, j, m), erwartet)
                        konto += erwartet["konto"]
                        self.assertEqual(woche.konto(db, ende), konto, ende)

    def test_laufender_zeitraum_und_tagessalden(self):
        """Heute liegt mitten in den drei Jahren: geplante Minuten je Monat und Jahr, dazu der Saldo jedes einzelnen Tages."""
        for samen in range(3):
            z = random.Random(samen)
            tage, heute = self.zufallstage(z), date(2027, 1, 1) + timedelta(days=z.randrange(1096))
            monate = [(date(j, m, 1), date(j, m, calendar.monthrange(j, m)[1])) for j in self.JAHRE for m in range(1, 13)]
            for von, bis in monate + [(date(j, 1, 1), date(j, 12, 31)) for j in self.JAHRE]:
                with self.subTest(samen=samen, heute=heute, von=von, bis=bis):
                    self.pruefen(regeln.summe(tage.values(), {EIGENE_FREI}, ABSCHNITTE, von, bis, heute), zweit_summe(tage, von, bis, heute))
            for d in (date(2027, 1, 1) + timedelta(days=n) for n in range(1096)):
                with self.subTest(samen=samen, tag=tage.get(d, d)):
                    self.assertEqual(woche.saldo_tag(d, tage.get(d), {EIGENE_FREI}, ABSCHNITTE), zweit_summe(tage, d, d)["konto"])


class ZweitrechnerUrlaub(unittest.TestCase):
    """Beamte Bayern: 30 Tage, Rest bis 30.06., danach höchstens 15 angespart, drei Jahre nutzbar, ältestes Konto zuerst."""

    JAHRE = range(2027, 2033)

    def werktage(self, von: date, bis: date) -> list:
        """Montag bis Freitag ohne freie Tage (auch in Jahren ohne Osterliste, darum aus der App)."""
        return [d for d in regeln.tage_im_zeitraum(von, bis) if regeln.ist_werktag(d, set())]

    def test_zufaellige_jahre(self):
        for samen in range(4):
            z = random.Random(samen)
            db = standard_db(self)
            konfig.setzen({"dienstverhaeltnis": "beamte_by"})
            uebertrag, konten = 0, {}
            db.tag_setzen(date(2027, 1, 4), 480, 0, "", "")
            for j in self.JAHRE:
                davor, danach = z.randrange(0, 25), z.randrange(0, 18)
                for d in z.sample(self.werktage(date(j, 1, 7), date(j, 6, 30)), davor) + z.sample(self.werktage(date(j, 7, 1), date(j, 12, 30)), danach):
                    db.tag_setzen(d, 0, 0, "urlaub", "")
                offen = max(0, uebertrag - davor)
                gespart = min(15, offen)
                if gespart:
                    konten[j - 1] = gespart
                rest = 30 + uebertrag - offen - davor - danach
                with self.subTest(samen=samen, jahr=j), heute_ist(date(j, 12, 31)):
                    u = bericht.urlaub_stand(db, j)
                    self.assertEqual((u["uebertrag"], u["frist_offen"], u["frist_angespart"], u["frist_verfallen"], u["rest"]),
                                     (uebertrag, offen, gespart, offen - gespart, rest))
                    self.angespart_buchen(db, j, konten, z)
                uebertrag = max(0, rest)

    def angespart_buchen(self, db, j: int, konten: dict, z: random.Random) -> None:
        """Bucht im Herbst bis zu acht freie Tage Angesparten Urlaub; ohne nutzbares Konto lehnt die App ab."""
        belegt = {t.datum for t in db.tage(j)}
        for d in [d for d in self.werktage(date(j, 9, 1), date(j, 11, 30)) if d not in belegt][:z.randrange(9)]:
            alt = min((y for y, rest in konten.items() if rest > 0 and j - y <= 3), default=None)
            if alt is None:
                with self.assertRaises(Fehler):
                    rz.tag_speichern(db, {"datum": d.isoformat(), "art": "angespart"})
                return
            self.assertEqual(rz.tag_speichern(db, {"datum": d.isoformat(), "art": "angespart"})["konto"], alt)
            konten[alt] -= 1


# ---- Synchronisieren

class DreiGeraete(g1.Geraete):
    """Grundlage: Geräte a, b und c mit gemeinsamem Ziel."""

    def setUp(self):
        """Wie g1.Geraete, dazu c."""
        super().setUp()
        self.o["c"], self.jetzt["c"] = os.path.join(self.t.name, "c"), self.jetzt["a"]
        self.db["c"] = self.neu("c")

    def neu_aufsetzen(self) -> None:
        """Frische Geräte für die nächste Folge."""
        self.tearDown()
        self.setUp()

    def stand(self, db) -> list:
        """Alle Tage samt gezeigten Einträgen."""
        return [(t.datum, t.ho, t.dst, t.art, t.notiz, t.kommen, t.gehen, stempel.eintraege(db, t)) for t in db.tage_alle()]

    def entscheiden_bis_ruhe(self, z: random.Random) -> None:
        """Löst offene Konflikte an zufälligen Geräten mit zufälliger Wahl, bis keins mehr einen hat."""
        for _ in range(8):
            self.spaeter()
            self.alle_runden()
            offen = [n for n, db in self.db.items() if db.konflikte()]
            if not offen:
                return
            sync.alle_entscheiden(self.db[z.choice(offen)], z.choice((sync.HIER, sync.DORT)))
        self.fail("Konflikte enden nicht")

    def alle_gleich(self) -> None:
        """Alle drei Geräte zeigen denselben Stand ohne Konflikt."""
        self.assertEqual(self.stand(self.db["a"]), self.stand(self.db["b"]))
        self.assertEqual(self.stand(self.db["a"]), self.stand(self.db["c"]))
        self.assertFalse(any(db.konflikte() for db in self.db.values()))


class ZufallMitDreiGeraeten(DreiGeraete):
    """Zufallsfolgen: Am Ende sind alle Geräte gleich, und kein Eintrag fehlt still."""

    TAGE = (TAG, date(2028, 2, 29))

    def bloecke(self, z: random.Random) -> list:
        """Einer von drei Vorräten: Nur wenn Geräte oft dieselben Zeiten mit anderer Anmerkung eintragen, laufen die Fassungen von Tag und
        Eintragsliste auseinander (Gegenprobe mit 40 Folgen: ohne sync._mit_eintraegen rot)."""
        return z.choice((g1.ZWEI_BLOECKE, g1.ANDERE_BLOECKE, [g1.block("ho", "08:00", "10:00")]))

    def schritt(self, z: random.Random, i: int, merker: dict) -> None:
        """Eine zufällige Aktion auf einem zufälligen Gerät. merker: {"eintraege": Notiz -> Einträge beim Speichern, "sicherung", "rueck"}."""
        n, d, notiz = z.choice("abc"), z.choice(self.TAGE), f"n{i}"
        db, op = self.db[n], z.randrange(14)
        if op < 4:
            r = g1.speichern(db, d, self.bloecke(z), notiz=notiz)
            merker["eintraege"][notiz], merker["rueck"][n] = g1.eintraege_am(db, d), r["rueckgaengig"]
        elif op == 4:
            merker["rueck"][n] = g1.speichern(db, d)["rueckgaengig"]
        elif op == 5:
            r = g1.speichern(db, d, art="urlaub", notiz=notiz)
            merker["eintraege"][notiz], merker["rueck"][n] = [], r["rueckgaengig"]
        elif op == 6 and papierkorb.liste(db):
            rz.aus_papierkorb(db, z.choice(papierkorb.liste(db))["id"])
        elif op == 7 and merker["rueck"].get(n):
            rueckgaengig.anwenden(db, merker["rueck"].pop(n)["id"])
        elif op == 8:
            tag = {"datum": d.isoformat(), "notiz": notiz, "ort": "dst"}
            rz.tage_import(db, {"tage": [{**tag, "ho": "4:00"}, {**tag, "kommen": "08:00", "gehen": "12:00"}][:z.randrange(1, 3)]})
            merker["eintraege"][notiz] = g1.eintraege_am(db, d)
        elif op == 9:
            merker["sicherung"][n] = db.sicherung_bytes()
        elif op == 10 and n in merker["sicherung"]:
            quelle = os.path.join(self.t.name, "quelle.db")
            with open(quelle, "wb") as f:
                f.write(merker["sicherung"][n])
            db.wiederherstellen(quelle, os.path.join(self.t.name, "davor" + n), neuester_stand=True)
        elif op == 11 and db.konflikte():
            sync.alle_entscheiden(db, z.choice((sync.HIER, sync.DORT)))
        else:
            rueckgaengig.verwerfen(db)
            self.lauf(n)

    def test_alle_aktionen(self):
        """Jeder Tag zeigt am Ende genau die Einträge, mit denen er unter seiner Anmerkung gespeichert wurde."""
        for samen in range(FOLGEN):
            self.neu_aufsetzen()
            z, merker = random.Random(samen), {"eintraege": {}, "sicherung": {}, "rueck": {}}
            for i in range(SCHRITTE):
                self.jetzt = {n: t + timedelta(minutes=z.randrange(4)) for n, t in self.jetzt.items()}
                with contextlib.suppress(Fehler, papierkorb.PapierkorbFehler, rueckgaengig.RueckgaengigFehler):
                    self.schritt(z, i, merker)
            for db in self.db.values():
                rueckgaengig.verwerfen(db)
            with self.subTest(samen=samen):
                self.entscheiden_bis_ruhe(z)
                self.alle_gleich()
                for t in self.db["a"].tage_alle():
                    self.assertEqual(g1.eintraege_am(self.db["a"], t.datum), merker["eintraege"][t.notiz], t)

    def test_nie_still_ueberschrieben(self):
        """Nur Eintragen, Synchronisieren und Entscheiden: Verschwindet der Stand X eines Tages hinter Y, kannte Y ihn (auf demselben Gerät
        danach eingetragen) oder eine Wahl hat X verworfen. Sonst ist X still verloren."""
        for samen in range(FOLGEN):
            self.neu_aufsetzen()
            with self.subTest(samen=samen):
                self.folge_mit_herkunft(random.Random(100 + samen))
                self.alle_gleich()

    def notiz(self, n: str, d: date) -> str:
        """Anmerkung des Tages d auf Gerät n, "" ohne Tag."""
        t = g1.tag_am(self.db[n], d)
        return t.notiz if t else ""

    def folge_mit_herkunft(self, z: random.Random) -> None:
        """Eine Folge für test_nie_still_ueberschrieben, bis kein Konflikt mehr offen ist."""
        davor = {}                                           # Notiz -> alle Stände, die sie ersetzt

        def ersetzt(neu: str, alt: str) -> None:
            """neu ersetzt alt samt allem, was alt ersetzt hat."""
            davor.setdefault(neu, set()).update({alt} | davor.get(alt, set()))

        def synchronisieren(n: str) -> None:
            """Ein Lauf; jeder Wechsel eines Tages muss bekannt sein."""
            vorher = {d: self.notiz(n, d) for d in self.TAGE}
            self.lauf(n)
            for d, alt in vorher.items():
                neu = self.notiz(n, d)
                if neu != alt and alt:
                    self.assertIn(alt, davor.get(neu, set()), f"Gerät {n}, {d}: {alt} still durch {neu or 'nichts'} ersetzt")

        def entscheiden(n: str) -> None:
            """Löst alle Konflikte auf n; die Wahl ersetzt den anderen Stand."""
            wahl = z.choice((sync.HIER, sync.DORT))
            paare = [(self.notiz(n, date.fromisoformat(k[1])), f["wert"]["notiz"]) for k, f in self.db[n].konflikte().items() if k[0] == "tag"]
            sync.alle_entscheiden(self.db[n], wahl)
            for hier, dort in paare:
                ersetzt(*((hier, dort) if wahl == sync.HIER else (dort, hier)))

        for i in range(SCHRITTE):
            n, d, op = z.choice("abc"), z.choice(self.TAGE), z.randrange(6)
            self.spaeter(z.randrange(3))
            if op < 2:
                ersetzt(f"n{i}", self.notiz(n, d))
                g1.speichern(self.db[n], d, self.bloecke(z), notiz=f"n{i}")
            elif op == 2 and self.db[n].konflikte():
                entscheiden(n)
            else:
                synchronisieren(n)
        for _ in range(10):
            self.spaeter()
            for n in "abcabc":
                synchronisieren(n)
            offen = [n for n in "abc" if self.db[n].konflikte()]
            if not offen:
                return
            entscheiden(z.choice(offen))
        self.fail("Konflikte enden nicht")


class GemerkteKonflikte(DreiGeraete):
    """Offene Konflikte aus der Fassung 20261224.1434 (ohne das Feld „eintraege“), gelöschte Tage und Größe."""

    def konflikt(self, aendern_b) -> None:
        """a und b kennen den Tag mit zwei Einträgen; a ändert die Einträge, b macht aendern_b; danach steht der Konflikt auf beiden."""
        g1.speichern(self.a, TAG, g1.ZWEI_BLOECKE, notiz="alt")
        self.alle_runden()
        self.spaeter()
        g1.speichern(self.a, TAG, g1.ANDERE_BLOECKE, notiz="von a")
        aendern_b()
        for n in "abab":
            self.lauf(n)
        for db in (self.a, self.b):
            self.assertIn(("tag", TAG.isoformat()), db.konflikte())

    def alt_machen(self, db) -> None:
        """Nimmt das neue Feld aus den gemerkten Konflikten, wie sie die Vorfassung gespeichert hat."""
        db.konflikte_aendern({k: {f: w for f, w in s.items() if f != sync.KONFLIKT_EINTRAEGE} for k, s in db.konflikte().items()})

    def test_alte_konflikte_ohne_feld(self):
        """Nach dem Update entscheiden: Tag und Einträge gehören auf allen Geräten zusammen, gleich ob vorher noch einmal synchronisiert wird."""
        for wahl, notiz, erwartet in ((sync.HIER, "von a", g1.ANDERE_EINTRAEGE), (sync.DORT, "von b", g1.ZWEI_EINTRAEGE)):
            for erst_sync in (False, True):
                self.neu_aufsetzen()
                self.konflikt(lambda: g1.speichern(self.b, TAG, g1.ZWEI_BLOECKE, notiz="von b"))
                self.alt_machen(self.a)
                self.alt_machen(self.b)
                if erst_sync:
                    self.lauf("a")
                self.spaeter()
                sync.alle_entscheiden(self.a, wahl)
                self.alle_runden()
                with self.subTest(wahl=wahl, erst_sync=erst_sync):
                    self.alle_gleich()
                    self.assertEqual((g1.tag_am(self.b, TAG).notiz, g1.eintraege_am(self.b, TAG)), (notiz, erwartet))

    def test_geloeschter_tag(self):
        """b leert den Tag, a ändert ihn. Jede Wahl gilt überall ganz: der Tag samt Einträgen oder gar nichts, auch keine Liste ohne Tag."""
        for wahl in (sync.HIER, sync.DORT):
            for alt in (False, True):
                self.neu_aufsetzen()
                self.konflikt(lambda: g1.speichern(self.b, TAG))
                if alt:
                    self.alt_machen(self.a)
                self.spaeter()
                sync.alle_entscheiden(self.a, wahl)
                self.alle_runden()
                with self.subTest(wahl=wahl, alt=alt):
                    self.alle_gleich()
                    for db in self.db.values():
                        if wahl == sync.HIER:
                            self.assertEqual(g1.eintraege_am(db, TAG), g1.ANDERE_EINTRAEGE)
                        else:
                            self.assertIsNone(g1.tag_am(db, TAG))
                            self.assertIsNone(db.meta_lesen(stempel.EINTRAEGE_META.format(TAG.isoformat())))

    def test_konflikt_ueber_die_eintraege_entscheiden(self):
        """Wählt die Person den Satz der Einträge statt des Tags, folgt der Tag mit."""
        self.konflikt(lambda: g1.speichern(self.b, TAG, [g1.block("ho", "08:00", "09:00")], notiz="von b"))
        self.spaeter()
        sync.entscheiden(self.a, "meta", stempel.EINTRAEGE_META.format(TAG.isoformat()), sync.DORT)
        self.alle_runden()
        self.alle_gleich()
        self.assertEqual((g1.tag_am(self.a, TAG).notiz, g1.eintraege_am(self.a, TAG)), ("von b", [["ho", 480, 540, 0, 60]]))

    def test_wiederholtes_lesen_waechst_nicht(self):
        """Der gemerkte Konflikt bleibt gleich groß, das neue Feld geht nie in die Sync-Datei."""
        self.konflikt(lambda: g1.speichern(self.b, TAG, g1.ZWEI_BLOECKE, notiz="von b"))
        groesse = len(json.dumps(list(self.a.konflikte().values())))
        for i in range(6):
            self.spaeter()
            g1.speichern(self.b, FOLGETAG, g1.ZWEI_BLOECKE, notiz=f"n{i}")
            self.alle_runden()
        self.assertEqual(len(json.dumps(list(self.a.konflikte().values()))), groesse)
        for s in json.loads(sync.paket(self.a))["saetze"]:
            self.assertEqual(set(s), {"art", "schluessel", "wert", "zeit", "geraet", "fassung"})

    def test_drittes_geraet_mit_eigenem_stand(self):
        """Alle drei ändern denselben Tag; in jeder Reihenfolge der Läufe gewinnt am Ende ein ganzer Stand."""
        staende = {"von a": ([g1.block("ho", "08:00", "09:00")], [["ho", 480, 540, 0, 60]]), "von b": (g1.ZWEI_BLOECKE, g1.ZWEI_EINTRAEGE),
                   "von c": (g1.ANDERE_BLOECKE, g1.ANDERE_EINTRAEGE)}
        for samen in range(5):
            self.neu_aufsetzen()
            z = random.Random(samen)
            for n in "abc":
                g1.speichern(self.db[n], TAG, staende["von " + n][0], notiz="von " + n)
            for n in z.choices("abc", k=7):
                self.lauf(n)
            with self.subTest(samen=samen):
                self.entscheiden_bis_ruhe(z)
                self.alle_gleich()
                self.assertEqual(g1.eintraege_am(self.a, TAG), staende[g1.tag_am(self.a, TAG).notiz][1])


class AbschnitteNebenAlterFassung(DreiGeraete):
    """Ein Gerät der Fassung 20261224.1434 schickt Abschnitte mit gleichem Zeitraum in der Reihenfolge der Eingabe."""

    def test_alte_reihenfolge(self):
        """Die neue Fassung ordnet beim Lesen nach Inhalt; ein zweites Lesen derselben Datei bringt keinen Konflikt, und es gilt überall 20 h."""
        for stunden in (30.0, 20.0):
            self.a.abschnitt_speichern(Abschnitt(date(2027, 1, 1), date(2027, 6, 30), stunden, "teilzeit", "Mo,Di,Mi,Do,Fr"))
        d = json.loads(sync.paket(self.a))
        satz = next(s for s in d["saetze"] if s["art"] == "abschnitte")
        satz["wert"]["liste"].sort(key=lambda a: -a["wochenstunden"])     # so schickte es die Vorfassung: 30 h zuerst eingetragen
        alt = json.dumps(d).encode()
        for db in (self.b, self.a, self.b):
            r = sync.zusammenfuehren(db, sync.paket_lesen(alt))
            self.assertEqual((r["konflikte"], db.konflikte()), (0, {}))
            self.assertEqual([a.wochenstunden for a in db.abschnitte()], [20.0, 30.0])
            self.assertEqual(regeln.tagessoll_min(TAG, db.abschnitte()), 240)


# ---- Regeln speichern

class RegelnOhneAenderung(DreiGeraete):
    """Regeln „ab heute“ speichern, ohne etwas zu ändern (etwa „Anwenden“ beim schon geltenden Profil)."""

    def speichern(self, db, werte: dict, modus: str = "ab_heute", ab=None) -> None:
        """PUT /api/konfig auf dem Gerät db (die Regeln stehen je Prozess einmal, darum vorher laden)."""
        konfig.laden(db)
        EinstellungenRouten()._konfig_speichern(db, werte, {"modus": modus, "ab": ab})

    def test_legt_keine_gleiche_version_an(self):
        self.speichern(self.a, {"ho_grenze": 80})
        self.assertEqual([v["ab"] for v in konfig.VERSIONEN], [konfig.BEGINN])

    def test_haelt_eine_spaetere_aenderung_nicht_auf(self):
        """Heute ohne Änderung gespeichert, danach 35 Std. ab gestern eingestellt: Sie gelten auch heute noch, nicht nur gestern."""
        heute = date(2027, 3, 3)
        with heute_ist(heute):
            self.speichern(self.a, {"wochenstunden": 40.0})
            self.speichern(self.a, {"wochenstunden": 35.0}, "ab_datum", "2027-03-02")
            self.assertEqual([konfig.fuer(d)["wochenstunden"] for d in (heute - timedelta(days=1), heute)], [35.0, 35.0])

    def test_kein_konflikt_beim_synchronisieren(self):
        """a speichert ohne Änderung, b stellt 70 % ein: Es gibt nichts zu entscheiden, überall gelten 70 %."""
        self.speichern(self.a, {"ho_grenze": 80}, "rueckwirkend")
        self.alle_runden()
        self.spaeter()
        self.speichern(self.a, {"ho_grenze": 80})
        self.speichern(self.b, {"ho_grenze": 70})
        self.alle_runden()
        self.assertEqual([len(db.konflikte()) for db in self.db.values()], [0, 0, 0])


class LesenNebenDemWechsel(unittest.TestCase):
    """GET-Anfragen halten kein Schloss: Ein Faden, der liest, während ein anderer die Regeln übernimmt oder lädt, sieht den alten oder den neuen
    Stand, nie einen leeren und nie die eingebauten Regeln dazwischen. Sehr kurze Fadenwechsel machen die Lücke sicher sichtbar."""

    WECHSEL_S, RUNDEN = 1e-6, 300

    def setUp(self):
        """Gespeicherte Regeln mit 35 Std. und kurze Fadenwechsel."""
        self.db = standard_db(self)
        konfig.aendern({"wochenstunden": 35.0}, "rueckwirkend")
        konfig.speichern(self.db)
        self.addCleanup(sys.setswitchinterval, sys.getswitchinterval())
        sys.setswitchinterval(self.WECHSEL_S)

    def gesehen(self, lesen, wechseln) -> set:
        """Alles, was zwei Fäden mit lesen() sehen (Wert oder Name des Fehlers), während wechseln() RUNDEN Mal läuft."""
        werte, fertig = set(), threading.Event()

        def leser():
            """Liest ohne Pause bis zum Ende."""
            while not fertig.is_set():
                try:
                    werte.add(lesen())
                except Exception as e:                       # jeder Fehler wäre in der App ein 500
                    werte.add(type(e).__name__)
        faeden = [threading.Thread(target=leser) for _ in range(2)]
        for f in faeden:
            f.start()
        for _ in range(self.RUNDEN):
            wechseln()
        fertig.set()
        for f in faeden:
            f.join(WARTEN_S)
        return werte

    def uebernehmen(self) -> None:
        """Speichert eine andere HO-Grenze wie PUT /api/konfig."""
        with konfig.eigener_stand(kopie=True) as neu:
            konfig.aendern({"ho_grenze": 60}, "rueckwirkend")
        konfig.stand_uebernehmen(neu)

    def test_regeln_uebernehmen(self):
        self.assertEqual(self.gesehen(lambda: konfig.CFG["wochenstunden"], self.uebernehmen), {35.0})

    def test_uebersicht_beim_uebernehmen(self):
        """GET /api/konfig."""
        self.assertEqual(self.gesehen(lambda: konfig.uebersicht()["werte"]["wochenstunden"], self.uebernehmen), {35.0})

    def test_regeln_laden(self):
        """Nach jedem Synchronisieren mit Änderungen lädt die App die Regeln neu."""
        self.assertEqual(self.gesehen(lambda: konfig.fuer(TAG)["wochenstunden"], lambda: konfig.laden(self.db)), {35.0})


class RegelnNebenAnderenFaeden(unittest.TestCase):
    """PUT /api/konfig: gleichzeitige Anfragen, JSON-Kopf, fremde Seite, Grenzen, Fehler ohne Echo."""

    def setUp(self):
        """Dienst mit leerer Datenbank."""
        server_starten(self)
        self.addCleanup(konfig.zuruecksetzen)

    def senden(self, methode: str, koerper=None, **koepfe) -> tuple:
        """/api/konfig mit JSON-Kopf. Rückgabe: (Status, Text)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=WARTEN_S)
        try:
            c.request(methode, "/api/konfig", json.dumps(koerper) if koerper is not None else None, {"Content-Type": "application/json", **koepfe})
            r = c.getresponse()
            return r.status, r.read().decode("utf-8")
        finally:
            c.close()

    def test_gleichzeitig_verschiedene_felder(self):
        """Keine der gleichzeitigen Änderungen geht verloren, Lesen daneben endet nie mit einem Fehler."""
        felder = {"urlaub_tage": 28, "ho_grenze": 60, "gleittage_max": 12, "fasching_std": 5, "wochenstunden": 38.5, "familientage_max": 7}
        status = []
        faeden = [threading.Thread(target=lambda k=k, w=w: status.append(self.senden("PUT", {"werte": {k: w}, "modus": "ab_heute"})[0])) for k, w in felder.items()]
        faeden += [threading.Thread(target=lambda: status.append(self.senden("GET")[0])) for _ in range(12)]
        for f in faeden:
            f.start()
        for f in faeden:
            f.join(WARTEN_S)
        self.assertEqual(status, [200] * len(faeden))
        for stelle in ("Speicher", "Datenbank"):
            with self.subTest(stelle=stelle):
                self.assertEqual({k: konfig.CFG[k] for k in felder}, felder)
            konfig.laden(self.db)

    def test_kopf_herkunft_grenzen_und_kein_echo(self):
        vorher = json.dumps(konfig.VERSIONEN)
        for koepfe in ({"Content-Type": "text/plain"}, {"Origin": "https://fremd.example"}, {"Sec-Fetch-Site": "cross-site"}):
            with self.subTest(koepfe=koepfe):
                self.assertIn(self.senden("PUT", {"werte": {"ho_grenze": 60}, "modus": "ab_heute"}, **koepfe)[0], (400, 403, 415))
        for schlecht in ({"werte": {"ho_grenze": 101}}, {"werte": {"wochenstunden": 61}}, {"werte": {"bundesland": "<b>echo</b>"}}, {"werte": "echo"},
                         {"werte": {}, "modus": "echo"}, {"werte": {}, "modus": "ab_datum", "ab": "2027-02-29"}, {"werte": {}, "modus": "ab_datum", "ab": "2201-01-01"}):
            with self.subTest(schlecht=schlecht):
                status, text = self.senden("PUT", {"modus": "ab_heute", **schlecht})
                self.assertEqual(status, 400)
                self.assertNotIn("echo", text)
        self.assertEqual(json.dumps(konfig.VERSIONEN), vorher)


# ---- Sammel-Import und Prognose

class ImportGemischt(unittest.TestCase):
    """Doppeltes Datum, mit und ohne Uhrzeit gemischt: Es gilt die letzte Zeile, ohne Reste der alten Einträge."""

    MIT, OHNE = {"kommen": "08:00", "gehen": "12:00", "ort": "ho"}, {"ho": "4:00"}

    def test_reihenfolge(self):
        """Der Tag hatte 07:00–09:00 und 10:00–12:00 (4:00 Homeoffice), genauso viel wie jede Zeile des Imports."""
        for zeilen, uhrzeiten in (((self.MIT, self.OHNE), []), ((self.OHNE, self.MIT), [(480, 720)]), ((self.OHNE,), []), ((self.MIT,), [(480, 720)])):
            db = standard_db(self)
            g1.speichern(db, TAG, [g1.block("ho", "07:00", "09:00"), g1.block("ho", "10:00", "12:00")])
            r = rz.tage_import(db, {"tage": [{"datum": TAG.isoformat(), **zeile} for zeile in zeilen]})
            with self.subTest(zeilen=zeilen):
                self.assertEqual((r["tage"], g1.tag_am(db, TAG).ho), (1, 240))
                self.assertEqual([(e[1], e[2]) for e in stempel.einzeln(db, g1.tag_am(db, TAG))], uhrzeiten)

    def test_letzte_zeile_leert_den_tag(self):
        """0 Minuten ohne Art löschen den Tag; danach steht auch seine Eintragsliste nicht mehr da."""
        db = standard_db(self)
        g1.speichern(db, TAG, g1.ZWEI_BLOECKE)
        rz.tage_import(db, {"tage": [{"datum": TAG.isoformat(), **self.MIT}, {"datum": TAG.isoformat(), "ho": "0:00"}]})
        self.assertIsNone(g1.tag_am(db, TAG))
        self.assertIsNone(db.meta_lesen(stempel.EINTRAEGE_META.format(TAG.isoformat())))


class PrognoseMitBefreiung(unittest.TestCase):
    """Rest-Tage der Prognose mit stundenweiser Dienstbefreiung; heute Mo 27.12.2027, bis Jahresende bleiben Mo bis Do (Silvester frei)."""

    HEUTE = date(2027, 12, 27)

    def setUp(self):
        """Zwei gearbeitete Tage davor: 8:00 Homeoffice und 8:00 Büro."""
        self.db = standard_db(self)
        self.db.tag_setzen(date(2027, 12, 22), 480, 0, "", "")
        self.db.tag_setzen(date(2027, 12, 23), 0, 480, "", "")

    def rest(self):
        """(Rest-Tage, geplante Zeit) der Prognose für Dezember; None ohne Rest."""
        p = bericht.prognose(self.db, 2027, 12, heute=self.HEUTE)
        return p and (p["rest_tage"], p["geplant"])

    def test_befreiung(self):
        """2:00 befreit: 6:00 am Montag. Ganz befreit (8:00, auch mehr nach einem Teilzeitwechsel): kein Rest-Tag."""
        for befreit, erwartet in ((0, (4, "32:00")), (120, (4, "30:00")), (479, (4, "24:01")), (480, (3, "24:00")), (600, (3, "24:00"))):
            with self.subTest(befreit=befreit):
                self.db.tag_setzen(self.HEUTE, 0, 0, "", "Arzt", befreit=befreit)
                self.assertEqual(self.rest(), erwartet)

    def test_alles_befreit(self):
        for n in range(4):
            self.db.tag_setzen(self.HEUTE + timedelta(days=n), 0, 0, "", "", befreit=480)
        self.assertIsNone(self.rest())


if __name__ == "__main__":
    unittest.main()
