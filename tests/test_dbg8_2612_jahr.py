# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Tests zur Fehlersuche 26.12.2026, Durchgang 8: Personen benutzen die App Tag für Tag über den Testdienst, ein Jahr und länger, mit
verstellter Uhr (Kommen, Pause, Weiter, Gehen, Nachtragen, Ändern, Löschen, Rückgängig, Papierkorb, Planen, Krank). Ein Buch daneben hält fest, was
sie tun; der Zweitrechner aus test_gegen_dbg3_2612_kern rechnet daraus alle Zahlen ohne Code aus app/kern. Verglichen wird nach jedem Monat.
Nur erfundene Tage in Wegwerf-Datenbanken."""
import calendar
import csv
import http.client
import io
import json
import random
import sys
import unittest
from collections import Counter
from datetime import date, datetime, timedelta
from fractions import Fraction
from unittest import mock

import server  # noqa: F401  lädt alle Module der App, bevor die Uhr verstellt wird
from daten import konfig, stempel
from kern.regeln import Tag
from tests import test_gegen_dbg3_2612_kern as z2          # als Modul: sonst liefen seine Testklassen hier doppelt
from tests import test_gegen_jahreswechsel_debug as jw
from tests.test_gegen_resturlaub import EIGENE_PAKETE
from tests.vorlage import SERVER_TAKT, server_starten

REGELZEIT, TAGESGRENZE, AUS = (360, 1200), 600, z2.AUS
KEINE_ELTERNZEIT = (date(2000, 1, 1), date(2000, 1, 1), {})  # der Zweitrechner erwartet die Elternzeit an zweiter Stelle
OSTERN = {**z2.OSTERN, 2026: date(2026, 4, 5), 2030: date(2030, 4, 21), 2031: date(2031, 4, 13)}
WOCHE = z2.WOCHENTAGE[:5]
SOMMERZEIT = {**jw.SOMMERZEIT, 2029: (datetime(2029, 3, 25, 2), datetime(2029, 10, 28, 3)), 2030: (datetime(2030, 3, 31, 2), datetime(2030, 10, 27, 3)),
              2031: (datetime(2031, 3, 30, 2), datetime(2031, 10, 26, 3))}
UMSTELLUNG = (date(2027, 3, 28), date(2027, 10, 31), date(2028, 3, 26), date(2028, 10, 29), date(2029, 3, 25))
KAPPUNG_GRENZE, GESPART_MAX, NUTZBAR_JAHRE, GLEITTAGE_MAX, KIND_KRANK_MAX, SALDO_GRENZE = 3000, 15, 3, 20, 10, 2400
EINTRAG_FEHLT_TAGE = 31                                    # so weit zurück zählt „Zu tun“ fehlende Tage
JSON_KOPF = {"Content-Type": "application/json"}


class Stelluhr(jw.Wanduhr):
    """datetime mit verstellbarer Wanduhr (wand), auch für today()."""

    @classmethod
    def today(cls):
        """Wie now() ohne Zeitzone."""
        return cls.now()


class Stelltag(date):
    """date, dessen today() der Tag der verstellbaren Wanduhr ist."""

    @classmethod
    def today(cls):
        """Der Tag auf der Wanduhr."""
        w = jw.Wanduhr.wand
        return cls(w.year, w.month, w.day)


def uhr_stellbar(test) -> None:
    """Alle Module der App lesen bis zum Ende des Tests die Wanduhr jw.Wanduhr.wand, die Ortszeit ist die deutsche."""
    flicken = [mock.patch.object(stempel, "_ortszeit", jw.deutsche_ortszeit), mock.patch.object(jw.Wanduhr, "wand", jw.Wanduhr.wand), mock.patch.object(jw, "SOMMERZEIT", SOMMERZEIT)]
    for name, mod in list(sys.modules.items()):
        if mod is not None and name.split(".")[0] in EIGENE_PAKETE:
            flicken += [mock.patch.object(mod, "date", Stelltag)] if getattr(mod, "date", None) is date else []
            flicken += [mock.patch.object(mod, "datetime", Stelluhr)] if getattr(mod, "datetime", None) is datetime else []
    for f in flicken:
        f.start()
        test.addCleanup(f.stop)


def hhmm(minuten: int) -> str:
    """Minuten als hh:mm."""
    return f"{minuten // 60:02d}:{minuten % 60:02d}"


def minuten(text: str) -> int:
    """hh:mm (leer = 0) als Minuten."""
    return int(text[:-3]) * 60 + int(text[-2:]) if text else 0


def tage_von(von: date, bis: date) -> list:
    """Alle Tage von von bis bis."""
    return [von + timedelta(days=n) for n in range((bis - von).days + 1)]


class Person:
    """Eine Person mit ihrer App (Testdienst) und dem Buch: tage {Datum: Tag}, kapp {Datum: Minuten Kappzeit}. Regeln, die sich im Lauf ändern
    können (Teilzeit im Zweitrechner, HO-Grenze, Pausen je Tag, Anspruch, Dienst), sind Felder."""

    def __init__(self, test, samen: int, teilzeit: tuple = (), elternzeit: tuple = KEINE_ELTERNZEIT, regeln: dict = None, dienst: str = "angestellt", frei: date = date(2027, 6, 18)):
        """Startet den Dienst, stellt die Uhr auf Neujahr 2027 und trägt Regeln und Abschnitte über die Schnittstelle ein."""
        self.t, self.z, self.dienst = test, random.Random(samen), dienst
        self.tage, self.kapp, self.konten_hand, self.uebertrag_hand, self.uebernahme = {}, {}, {}, {}, {}
        self.grenzen, self.anspruch, self.pausen, self.beginn = [(date.min, 80)], 30, [(date.min, [[360, 30]])], date(2027, 1, 4)
        self.elternmonate, self.abgelehnt, self.start = 0, 0, 0
        leer = teilzeit[:1] or (KEINE_ELTERNZEIT,)
        for name, wert in (("TEILZEIT", (*leer, elternzeit, *teilzeit[1:])), ("EIGENE_FREI", frei), ("OSTERN", OSTERN)):
            f = mock.patch.object(z2, name, wert)
            f.start()
            test.addCleanup(f.stop)
        konfig.zuruecksetzen()
        test.addCleanup(konfig.zuruecksetzen)
        uhr_stellbar(test)
        self.stellen(date(2027, 1, 1), 600)
        server_starten(test, SERVER_TAKT)
        self.c = http.client.HTTPConnection("127.0.0.1", test.port, timeout=30)
        test.addCleanup(self.c.close)
        self.rufen("PUT", "/api/konfig", {"werte": {"dienstverhaeltnis": dienst, **(regeln or {})}, "modus": "ueberall"})
        if frei:
            self.rufen("PUT", "/api/urlaub", {"jahr": frei.year, "eigene_frei": [frei.isoformat()]})

    # ---- Schnittstelle
    def stellen(self, d: date, minute: int, sekunde: int = 0) -> None:
        """Stellt die Wanduhr auf d um minute."""
        jw.Wanduhr.wand = datetime(d.year, d.month, d.day, minute // 60, minute % 60, sekunde)

    def rufen(self, methode: str, pfad: str, daten=None, status: int = 200):
        """Anfrage an den Dienst; Rückgabe JSON oder Bytes. Ein anderer Status als erwartet bricht den Test ab."""
        self.c.request(methode, pfad, body=None if daten is None else json.dumps(daten), headers=JSON_KOPF)
        r = self.c.getresponse()
        roh = r.read()
        self.t.assertEqual(r.status, status, f"{methode} {pfad} {daten} am {jw.Wanduhr.wand}: {roh[:300].decode('utf-8', 'replace')}")
        return json.loads(roh) if "json" in r.headers.get("Content-Type", "") else roh

    def holen(self, pfad: str):
        """GET pfad."""
        return self.rufen("GET", pfad)

    # ---- Buch
    def eintraege_buchen(self, d: date, eintraege: list, art: str = "", befreit: int = 0, freigabe: bool = False) -> None:
        """Schreibt die Einträge (Ort, Kommen, Gehen, Pause von Hand) ins Buch, gerechnet vom Zweitrechner."""
        stufen = [s for ab, s in self.pausen if ab <= d][-1]
        netto, kapp = z2.zweit_tag(eintraege, REGELZEIT, stufen, TAGESGRENZE, freigabe) if eintraege else ([], {})
        je = {o: sum(n for e, n in zip(eintraege, netto) if e[0] == o) for o in ("ho", "dst")}
        self.kapp[d] = sum(kapp.values())
        self.tage[d] = Tag(d, je["ho"], je["dst"], art, befreit=befreit)
        if not (je["ho"] or je["dst"] or art or befreit):
            del self.tage[d]

    def ganzer_tag(self, d: date, art: str, konto: int = 0) -> None:
        """Ganzer Tag einer Art ins Buch."""
        self.tage[d], self.kapp[d] = Tag(d, art=art, konto=konto), 0

    def grenze(self, von: date, bis: date, heute: date) -> int:
        """HO-Grenze eines Zeitraums in Prozent: vergangen die vom letzten Tag, laufend die von heute, künftig die vom ersten Tag."""
        tag = min(max(von, heute), bis)
        return [g for ab, g in self.grenzen if ab <= tag][-1]

    def frei(self, d: date) -> bool:
        """Ist am Tag d noch nichts im Buch?"""
        return d not in self.tage

    def zahl(self, art: str, j: int, bis: date = date.max) -> int:
        """Gezählte Tage einer Art im Jahr j bis bis."""
        return z2.zweit_summe(self.tage, date(j, 1, 1), min(bis, date(j, 12, 31)))[z2.ZAEHLER[art]]

    # ---- Zweitrechner für Konten
    def staende(self, bis: date) -> dict:
        """{Tag: Gleitzeit-Konto am Ende des Tages} bis bis, an jedem 30.09. gekappt (nur Beamte Bayern)."""
        k, r = self.start, {}
        for d in tage_von(self.beginn, bis):
            k += z2.zweit_summe(self.tage, d, d)["konto"]
            if (d.month, d.day) == (9, 30) and self.dienst == "beamte_by":
                k = min(k, KAPPUNG_GRENZE + self.uebernahme.get(d.year, 0))
            r[d] = k
        return r

    def freizeit(self, bis: date) -> int:
        """Freizeitkonto am Ende von bis: Arbeit an freien Tagen minus Freizeitausgleich an Soll-Tagen."""
        r = 0
        for d, t in self.tage.items():
            if d <= bis:
                r += t.ho + t.dst if z2.zweit_frei(d) else -(z2.zweit_soll(d) or 0) if t.art == "freizeit" else 0
        return r

    def urlaub(self, j: int) -> dict:
        """Anspruch, Übertrag und an der Frist offene, angesparte und verfallene Tage des Jahres j, vom ersten Jahr an."""
        eingang = 0
        for y in range(2027, j + 1):
            uebertrag = self.uebertrag_hand.get(y, eingang)
            anspruch = self.anspruch - (self.anspruch * self.elternmonate // 12 if y == 2027 else 0)
            frist = date(y, 6, 30) if self.dienst == "beamte_by" else date(y, 3, 31)
            offen = max(0, uebertrag - self.zahl("urlaub", y, frist))
            gespart = int(min(GESPART_MAX, offen)) if self.dienst == "beamte_by" else 0   # nur ganze Tage, ein halber verfällt
            genommen = self.zahl("urlaub", y)
            eingang = max(0, anspruch + uebertrag - offen - genommen)
        return {"anspruch": anspruch, "uebertrag": uebertrag, "frist": frist, "offen": offen, "gespart": gespart, "genommen": genommen}

    def rest(self, j: int, heute: date) -> float:
        """Resturlaub des Jahres j am Tag heute (nach der Frist ohne den offenen Übertrag)."""
        u = self.urlaub(j)
        return u["anspruch"] + u["uebertrag"] - u["genommen"] - (u["offen"] if heute > u["frist"] else 0)

    def konten(self, heute: date) -> dict:
        """{Herkunftsjahr: Rest} der Konten Angesparter Urlaub, die es am Tag heute gibt."""
        r = dict(self.konten_hand)
        for y in range(2027, heute.year + 1):
            u = self.urlaub(y)
            if u["gespart"] and heute > u["frist"]:
                r[y - 1] = r.get(y - 1, 0) + u["gespart"]
        for d, t in self.tage.items():
            if t.art == "angespart":
                r[t.konto] -= 1
        return r

    def bestes_konto(self, d: date):
        """Ältestes am Tag d nutzbares Konto mit einem ganzen freien Tag, sonst None."""
        return min((y for y, rest in self.konten(d).items() if rest >= 1 and d.year - y <= NUTZBAR_JAHRE), default=None)

    # ---- ein Tag
    def arbeiten(self, d: date) -> None:
        """Ein Arbeitstag mit der Stempeluhr: ein bis drei Einträge mit Pausen, manchmal Kommen oder Gehen zurückgenommen."""
        eintraege, uhr = [], self.z.choice((330, 355, 420, 480, 495, 540)) + self.z.randrange(20)
        teile = self.z.choice((1, 1, 1, 2, 2, 3))
        for n in range(teile):
            ort, dauer = self.z.choice(("ho", "ho", "dst")), self.z.randrange(150, 260) if teile > 1 else self.z.choice((300, 361, 480, 510, 540, 660, 740)) + self.z.randrange(30)
            self.stellen(d, uhr, self.z.randrange(60))
            r = self.rufen("POST", "/api/stempel", {"aktion": "start", "art": ort})
            if self.z.random() < 0.05:
                self.rufen("POST", "/api/rueckgaengig", {"id": r["rueckgaengig"]["id"]})
                self.rufen("POST", "/api/stempel", {"aktion": "start", "art": ort})
            ende = uhr + dauer
            self.stellen(d, ende, self.z.randrange(60))
            letzter, hand = n == teile - 1, self.z.choice((None,) * 8 + (0, 20, 45))
            freigabe = letzter and self.z.random() < 0.1
            stop = {"aktion": "stop", "als_pause": not letzter, "pause": hand, "freigabe": freigabe}
            r = self.rufen("POST", "/api/stempel", stop)
            if self.z.random() < 0.05:
                self.rufen("POST", "/api/rueckgaengig", {"id": r["rueckgaengig"]["id"]})
                ende += 7
                self.stellen(d, ende)
                self.rufen("POST", "/api/stempel", stop)
            eintraege.append((ort, uhr, ende, AUS if hand == 0 else hand or 0))
            uhr = ende + self.z.choice((1, 10, 30, 45, 70))
        self.eintraege_buchen(d, eintraege, freigabe=freigabe)

    def eintragen(self, d: date, art: str = "", befreit: int = 0, laenge: int = 480) -> dict:
        """Der Tag über das Formular (PUT /api/tag mit einem oder zwei Einträgen); ersetzt, was dort stand."""
        kommen = self.z.randrange(360, 560)
        eintraege = [(self.z.choice(("ho", "dst")), kommen, kommen + laenge // 2, 0), (self.z.choice(("ho", "dst")), kommen + laenge // 2 + self.z.choice((0, 15, 40)), kommen + laenge + 40, self.z.choice((0, 0, AUS, 25)))]
        eintraege = eintraege[:self.z.choice((1, 2))]
        r = self.rufen("PUT", "/api/tag", {"datum": d.isoformat(), "art": art, **({"befreit": hhmm(befreit)} if befreit else {}),
                                           "eintraege": [{"art": o, "kommen": hhmm(k), "gehen": hhmm(g), "pause": "0:00" if p == AUS else hhmm(p) if p else ""} for o, k, g, p in eintraege]})
        self.eintraege_buchen(d, eintraege, art, befreit)
        return r

    def art_eintragen(self, d: date, art: str) -> None:
        """Ein ganzer Tag einer Art über das Formular."""
        self.rufen("PUT", "/api/tag", {"datum": d.isoformat(), "art": art})
        self.ganzer_tag(d, art)

    def krank(self, d: date, laenge: int, attest: bool) -> None:
        """Krank über mehrere Tage am Stück; nur freie Soll-Tage bekommen den Eintrag, das Attest gilt für die ganze Phase."""
        tage = tage_von(d, d + timedelta(days=laenge - 1))
        self.rufen("POST", "/api/krank", {"von": d.isoformat(), "bis": tage[-1].isoformat(), **({"attest": d.isoformat()} if attest else {})})
        for x in tage:
            if z2.zweit_soll(x) is not None and self.frei(x):
                self.ganzer_tag(x, "krank_attest" if attest else "krank")
        for start, schritt in ((d, -1), (tage[-1], 1)) if attest else ():
            x = start + timedelta(days=schritt)
            while z2.zweit_soll(x) is None or (x in self.tage and self.tage[x].art in ("krank", "krank_attest")):
                if x in self.tage and self.tage[x].art == "krank":
                    self.ganzer_tag(x, "krank_attest")
                x += timedelta(days=schritt)

    def urlaub_planen(self, heute: date) -> None:
        """Plant einen Zeitraum in den nächsten Wochen, vorn oft Angesparten Urlaub, und streicht manchmal die hintere Hälfte wieder."""
        von = heute + timedelta(days=self.z.randrange(3, 40))
        bis = von + timedelta(days=self.z.randrange(0, 12))
        neu = [x for x in tage_von(von, bis) if not z2.zweit_frei(x) and self.frei(x) and not z2.TEILZEIT[1][0] <= x <= z2.TEILZEIT[1][1]]
        if not neu or any(self.rest(j, date(j, 12, 31)) < len(neu) for j in {x.year for x in neu}):
            return
        davon, gebucht = 0, []
        while davon < len(neu) and self.z.random() < 0.5:
            konto = self.bestes_konto(neu[davon])
            if konto is None:
                break
            self.ganzer_tag(neu[davon], "angespart", konto)
            gebucht.append(konto)
            davon += 1
        for x in neu[davon:]:
            self.ganzer_tag(x, "urlaub")
        plan = {"art": "urlaub", "von": von.isoformat(), "bis": bis.isoformat(), "angespart": davon}
        v = self.rufen("POST", "/api/planung/vorschau", plan)
        self.t.assertEqual(v["neu"], [x.isoformat() for x in neu])
        r = self.rufen("POST", "/api/planung", plan)
        if self.z.random() < 0.15:                           # doch nicht: gleich zurückgenommen
            self.rufen("POST", "/api/rueckgaengig", {"id": r["rueckgaengig"]["id"]})
            for x in neu:
                del self.tage[x]
            return
        for j in {x.year for x in neu[davon:]}:              # die Vorschau nannte schon den Stand, den die Seite Urlaub jetzt zeigt
            self.t.assertEqual(next(x["nach"] for x in v["jahre"] if x["jahr"] == j and x["bezeichnung"] == "Erholungsurlaub"),
                               self.holen(f"/api/urlaub/{j}")["rest"], (heute, plan))
        if len(neu) > 3 and self.z.random() < 0.4:
            haelfte = neu[len(neu) // 2]
            for art in ("urlaub", "angespart"):
                self.rufen("DELETE", f"/api/planung/{haelfte.isoformat()}_{bis.isoformat()}_{art}")
            for x in tage_von(haelfte, bis):                 # auch schon früher geplante Tage im Zeitraum
                if x in self.tage and self.tage[x].art in ("urlaub", "angespart"):
                    del self.tage[x]

    def nachbessern(self, heute: date, d: date) -> None:
        """Ändert oder löscht den vergangenen Tag d; gelöschte Tage kommen oft über Rückgängig oder den Papierkorb zurück."""
        if self.z.random() < 0.5:
            self.eintragen(d, laenge=self.z.choice((200, 480, 600)))
            return
        self.rufen("PUT", "/api/tag", {"datum": d.isoformat(), "art": "", "eintraege": []}, status=400)      # eine leere Liste ist kein Löschen
        r = self.rufen("PUT", "/api/tag", {"datum": d.isoformat(), "art": ""})
        zurueck = self.z.random()
        if zurueck < 0.4:
            self.rufen("POST", "/api/rueckgaengig", {"id": r["rueckgaengig"]["id"]})
        elif zurueck < 0.8:
            nr = next(e["id"] for e in self.holen("/api/papierkorb")["eintraege"] if e["datum"] == d.isoformat())
            self.rufen("POST", "/api/papierkorb/wiederherstellen", {"id": nr})
        else:
            del self.tage[d]

    def kind_krank(self, d: date) -> None:
        """Kind krank bis zum Jahreslimit; darüber lehnt die App ab, der Tag wird dann gearbeitet."""
        if self.zahl("kind_krank", d.year) < KIND_KRANK_MAX:
            self.art_eintragen(d, "kind_krank")
            return
        self.rufen("PUT", "/api/tag", {"datum": d.isoformat(), "art": "kind_krank"}, status=400)
        self.abgelehnt += 1
        self.eintragen(d)

    def tag(self, d: date) -> None:
        """Alles, was die Person am Tag d tut."""
        self.stellen(d, 300)
        letzter = (d + timedelta(days=1)).day == 1
        if d.day == 1 or letzter:
            self.prognose_gleich(d)
        if d.day in (1, 15) or letzter:
            self.urlaub_planen(d)
        if d in UMSTELLUNG:                                  # Nachtdienst über die Umstellung: 06:00 bis 09:00 zählen, davor ist Kappzeit
            self.stellen(d, 30)
            self.rufen("POST", "/api/stempel", {"aktion": "start", "art": "dst"})
            self.stellen(d, 540)
            self.rufen("POST", "/api/stempel", {"aktion": "stop"})
            self.eintraege_buchen(d, [("dst", 30, 540, 0)])
            self.kapp[d] += 60 if d.month == 10 else -60     # echte Minuten vor 06:00
            return
        soll, w = z2.zweit_soll(d), self.z.random()
        if self.frei(d):
            if soll is None:
                if w < 0.08:
                    self.arbeiten(d)
            elif w < 0.76 or d == self.beginn:
                self.arbeiten(d)
            elif w < 0.80:                                   # vergessen; oft am nächsten Tag nachgetragen
                if self.z.random() < 0.7:
                    self.stellen(d + timedelta(days=1), 420)
                    self.eintragen(d)
            elif w < 0.84:
                self.krank(d, self.z.choice((1, 2, 6)), self.z.random() < 0.5)
            elif w < 0.87:
                self.stellen(d, 1200)
                self.eintragen(d, "krank_dienst", laenge=self.z.choice((120, 240, 500)))
            elif w < 0.91:
                self.kind_krank(d)
            elif w < 0.92:
                self.art_eintragen(d, "sonderurlaub_tag")
            elif w < 0.93:
                self.art_eintragen(d, "dienstbefreiung_tag")
            elif w < 0.95:
                self.stellen(d, 1200)
                self.eintragen(d, befreit=60, laenge=120)
            elif w < 0.98 and self.zahl("gleittag", d.year) < GLEITTAGE_MAX:
                self.art_eintragen(d, "gleittag")
            else:
                self.art_eintragen(d, "freizeit")
        self.stellen(d, 1380)
        gearbeitet = [x for x in tage_von(max(self.beginn, d - timedelta(days=20)), d) if x in self.tage and not self.tage[x].art and x not in UMSTELLUNG]
        if gearbeitet and self.z.random() < 0.08:
            self.nachbessern(d, self.z.choice(gearbeitet))

    def leben(self, von: date, bis: date, sonst=None) -> None:
        """Tag für Tag von von bis bis, nach jedem Monat der Vergleich. sonst(d): Ereignisse des Tests am Morgen."""
        for d in tage_von(von, bis):
            self.stellen(d, 240)
            if sonst:
                sonst(d)
            self.tag(d)
            if (d + timedelta(days=1)).day == 1:
                self.vergleichen(d)

    # ---- Vergleich
    def gleich(self, was: str, ist, soll) -> None:
        """Vergleich mit Zeitpunkt und Namen der Zahl."""
        self.t.assertEqual(ist, soll, f"{was}, Stand {jw.Wanduhr.wand}")

    def summe_gleich(self, was: str, s: dict, von: date, bis: date, heute: date) -> None:
        """Alle Zähler, Quote und Überschreitung eines Zeitraums gegen den Zweitrechner."""
        e = z2.zweit_summe(self.tage, von, bis, heute)
        self.gleich(was, {k: s[k] for k in e if k != "konto"}, {k: w for k, w in e.items() if k != "konto"})
        ist = e["ho_min"] + e["dst_min"]
        self.gleich(was + " Ist und Quote", (s["ist_min"], s["ist_soll_min"], s["quote"], s["quote_rot"]),
                    (ist, ist + e["aufgefuellt_min"] + e["befreit_min"], e["ho_min"] / ist if ist else None, 100 * e["ho_min"] > self.grenze(von, bis, heute) * ist))

    def vergleichen(self, heute: date) -> None:
        """Alle Seiten am Tag heute: Monate, Jahr, Wochen, CSV, Gleitzeit, Urlaub, Zu tun."""
        self.jahr_gleich(heute.year, heute)
        if heute.month <= 3 and heute.year > 2027:
            self.jahr_gleich(heute.year - 1, heute)
        self.monat_gleich(heute)
        self.wochen_gleich(heute)
        self.konten_gleich(heute)
        self.zutun_gleich(heute)

    def jahr_gleich(self, j: int, heute: date) -> None:
        """Seite Jahr mit allen Monaten und Seite Urlaub des Jahres j."""
        r = self.holen(f"/api/jahr/{j}")
        self.summe_gleich(f"Jahr {j}", r["gesamt"], date(j, 1, 1), date(j, 12, 31), heute)
        for m, x in enumerate(r["monate"], 1):
            self.summe_gleich(f"Jahr {j}, Monat {m}", x["summe"], date(j, m, 1), date(j, m, calendar.monthrange(j, m)[1]), heute)
        self.urlaub_gleich(j, heute, r["urlaub"])

    def urlaub_gleich(self, j: int, heute: date, u: dict) -> None:
        """Urlaub, Frist, Zähler mit Limits und Konten des Jahres j."""
        seite = self.holen(f"/api/urlaub/{j}")
        self.gleich(f"Urlaub {j}", u, {k: seite[k] for k in u})
        e = self.urlaub(j)
        self.gleich(f"Urlaub {j}", [u[k] for k in ("anspruch", "uebertrag", "genommen", "frist", "frist_offen", "frist_angespart", "frist_verfallen", "rest")],
                    [e["anspruch"], e["uebertrag"], e["genommen"], e["frist"].isoformat(), e["offen"], e["gespart"], e["offen"] - e["gespart"], self.rest(j, heute)])
        self.gleich(f"Verlauf {j}", u["verlauf"][-1]["rest_nach"], u["rest"])
        self.gleich(f"Zähler {j}", (u["gleittage_rest"], u["kind_krank_rest"]), (GLEITTAGE_MAX - self.zahl("gleittag", j), KIND_KRANK_MAX - self.zahl("kind_krank", j)))
        if j == heute.year:
            konten = self.konten(heute)
            self.gleich("Konten", {k["herkunft"]: k["rest"] for k in u["konten"]}, konten)
            self.gleich("nutzbar", {k["herkunft"] for k in u["konten"] if k["nutzbar"]}, {y for y, rest in konten.items() if rest > 0 and j - y <= NUTZBAR_JAHRE})

    def monat_gleich(self, heute: date) -> None:
        """Seite Monat, Spielraum, Quote-Karte und beide CSV-Dateien untereinander und gegen das Buch."""
        j, m, erster = heute.year, heute.month, heute.replace(day=1)
        r = self.holen(f"/api/monat/{j}/{m}")
        ende = date(j, m, calendar.monthrange(j, m)[1])
        self.summe_gleich("Monat", r["summe"], erster, ende, heute)
        for zeile in r["tage"]:
            d = date.fromisoformat(zeile["datum"])
            t = self.tage.get(d) or Tag(d)
            self.gleich(f"Zeile {d}", (minuten(zeile["ho"]), minuten(zeile["dst"]), zeile["art"], minuten(zeile.get("kappzeit") or "")), (t.ho, t.dst, t.art, self.kapp.get(d, 0) if d in self.tage else 0))
            self.gleich(f"Saldo {d}", zeile["saldo_konto_min"], z2.zweit_summe(self.tage, d, d)["konto"])
        h = self.holen(f"/api/horest/{j}/{m}")
        karte = self.holen("/api/quote/ampel")
        self.gleich("Spielraum", (h["monat_block"]["quote_zahl"], karte["karte"]["summe"], karte["karte"]["monat_block"]), (r["summe"]["quote"], r["summe"], h["monat_block"]))
        self.gleich("Prognose", (karte["karte"]["monat_prognose"], h["jahr_prognose"]), (r["monat_prognose"], karte["jahr"]["karte"]["jahr_prognose"]))
        zeilen = list(csv.DictReader(io.StringIO(self.holen(f"/api/monat/{j}/{m}.csv").decode("utf-8-sig")), delimiter=";"))
        self.gleich("CSV Monat", [sum(minuten(x[k]) for x in zeilen) for k in ("ho", "buero", "soll", "kappzeit")],
                    [r["summe"]["ho_min"], r["summe"]["dst_min"], sum(minuten(x["soll_zeit"]) for x in r["tage"]), sum(self.kapp[d] for d in tage_von(erster, ende) if d in self.tage)])
        alle = list(csv.DictReader(io.StringIO(self.holen("/api/export.csv").decode("utf-8-sig")), delimiter=";"))
        self.gleich("CSV alle", [(x["datum"], int(x["ho_minuten"]), int(x["buero_minuten"])) for x in alle], [(d.isoformat(), t.ho, t.dst) for d, t in sorted(self.tage.items())])

    def zweit_prognose(self, von: date, bis: date, heute: date):
        """Ausblick auf das Ende des Zeitraums: Büro-Tage je Woche wie bisher (Anteil mal übliche Arbeitstage, eine Stelle), kurze Wochen anteilig,
        eingetragene Büro-Tage der Woche abgezogen. None ohne geplante Zeit."""
        plan = lambda d: next((w for a, b, w in z2.TEILZEIT if a <= d <= b), WOCHE)     # noqa: E731
        weg = lambda d: d in self.tage and (self.tage[d].art in z2.GANZ_WEG)              # noqa: E731
        offen = lambda d: max(0, z2.zweit_soll(d) - (self.tage[d].befreit if d in self.tage else 0))     # noqa: E731
        s, rest = z2.zweit_summe(self.tage, von, bis, heute), {}
        for d in tage_von(max(von, heute), bis):
            t = self.tage.get(d)
            if z2.zweit_soll(d) is not None and not (t and (t.ho or t.dst or t.art == "krank_dienst" or weg(d))):
                rest.setdefault(d.isocalendar()[:2], []).append(d)
        if not s["geplant_min"]:
            return None
        basis = s if s["ho_tage"] + s["dst_tage"] else z2.zweit_summe(self.tage, date(von.year, 1, 1), heute)
        gearbeitet = basis["ho_tage"] + basis["dst_tage"]
        zahl = Counter(len(plan(d)) for tage in rest.values() for d in tage)
        ueblich = max(zahl, key=lambda n: (zahl[n], n))
        rate = Fraction(int(Fraction(basis["dst_tage"], gearbeitet) * ueblich * 10 + Fraction(1, 2)), 10) if gearbeitet else None
        ist, grenze, buero = s["ho_min"] + s["dst_min"], self.grenze(von, bis, heute), 0
        gesamt = ist + s["geplant_min"]
        ergebnis = {"rest_tage": sum(map(len, rest.values())), "restwochen": len(rest), "geplant": hhmm(s["geplant_min"]), "gesamt": hhmm(gesamt),
                    "grenze": grenze, "buero_reicht_nicht": 100 * s["ho_min"] > grenze * gesamt, "ohne_daten": rate is None}
        if rate is None:                                     # Neujahr: noch kein Tempo
            return ergebnis
        for (j, kw), tage in rest.items():
            woche = [d for d in (date.fromisocalendar(j, kw, n) for n in range(1, 8)) if von <= d <= bis and z2.zweit_soll(d) is not None]
            ziel = sum(min(1, rate / len(plan(d))) for d in woche if not weg(d)) - sum(1 for d in woche if d in self.tage and self.tage[d].dst)
            buero += min(len(tage), max(0, ziel)) * Fraction(sum(offen(d) for d in tage), len(tage))
        ho_ende = s["ho_min"] + s["geplant_min"] - min(s["geplant_min"], int(buero + Fraction(1, 2)))
        return {**ergebnis, "rate_auto": float(rate), "auto_rot": 100 * ho_ende > grenze * gesamt, "reserve_min": grenze * gesamt // 100 - ho_ende}

    def prognose_gleich(self, heute: date) -> None:
        """Prognose für den Monat, das Jahr und (am 31.12.) für Januar und Jahr des nächsten Jahres am Morgen von heute."""
        if heute < self.beginn:
            return
        for erster in [heute.replace(day=1)] + ([date(heute.year + 1, 1, 1)] if (heute.month, heute.day) == (12, 31) else []):
            j, m = erster.year, erster.month
            r = self.holen(f"/api/horest/{j}/{m}")
            for name, von, bis in (("monat_prognose", erster, date(j, m, calendar.monthrange(j, m)[1])), ("jahr_prognose", date(j, 1, 1), date(j, 12, 31))):
                e = self.zweit_prognose(von, bis, heute)
                self.gleich(f"{name} {j}", r[name] and {k: r[name][k] for k in e or {}}, e)

    def wochen_gleich(self, heute: date) -> None:
        """Alle Wochen des Monats: Saldo je Tag und das Konto am Ende der Woche."""
        staende = self.staende(heute)
        for d in tage_von(heute.replace(day=1), heute)[::7] + [heute]:
            j, kw, _ = d.isocalendar()
            r = self.holen(f"/api/woche/{j}/{kw}")
            montag = date.fromisoformat(r["von"])
            for n, zeile in enumerate(r["tage"]):
                x = montag + timedelta(days=n)
                self.gleich(f"Woche {x}", zeile["saldo_min"], z2.zweit_summe(self.tage, x, x)["konto"] if x >= self.beginn else 0)
            self.gleich(f"Konto der Woche {kw}", r["konto_min"], staende.get(min(montag + timedelta(days=6), heute), self.start))

    def konten_gleich(self, heute: date) -> None:
        """Gleitzeit, Freizeitkonto und Verlauf des Jahres."""
        g = self.holen("/api/gleitzeit")
        self.gleich("Konten", (g["konto_min"], g["freizeit_min"]), (self.staende(heute)[heute], self.freizeit(heute)))
        self.gleich("Verlauf", self.holen(f"/api/gleitzeit/verlauf/{heute.year}")["punkte"][-1], {"datum": heute.isoformat(), "saldo_min": g["konto_min"]})

    def zutun_gleich(self, heute: date) -> None:
        """Zu tun nennt genau die fehlenden Tage, das Konto über der Grenze und die Quote nur, wenn sie wirklich nicht zu halten ist."""
        fehlt = [d.isoformat() for d in tage_von(max(self.beginn, heute - timedelta(days=EINTRAG_FEHLT_TAGE)), heute - timedelta(days=1)) if z2.zweit_soll(d) is not None and self.frei(d)]
        self.gleich("fehlende Tage", self.holen("/api/zutun/fehlend")["tage"], fehlt)
        eintraege = {e["id"]: e for e in self.holen("/api/zutun")["eintraege"]}
        self.gleich("Hinweis Konto", "saldo-grenze" in eintraege, abs(self.staende(heute)[heute]) > SALDO_GRENZE)
        e = z2.zweit_summe(self.tage, date(heute.year, 1, 1), date(heute.year, 12, 31), heute)
        rot = 100 * e["ho_min"] > self.grenze(heute, heute, heute) * (e["ho_min"] + e["dst_min"] + e["geplant_min"])
        self.gleich("Hinweis Quote", eintraege.get("quote-grenze", {}).get("stufe") == "rot", rot)
        verfall = [f"urlaub-verfaellt-{y}" for y, rest in self.konten(heute).items() if rest > 0 and heute.year - y == NUTZBAR_JAHRE and heute.month >= 10]
        self.gleich("Hinweis Verfall", [k for k in eintraege if k.startswith("urlaub-verfaellt")], verfall)


class JahrTagFuerTag(unittest.TestCase):
    """Vier Personen von Januar 2027 bis über den Jahreswechsel und den Schalttag 2028."""

    ENDE = date(2028, 3, 31)

    def rueckwirkend(self, p: Person, d: date) -> None:
        """Im neuen Jahr ändert die Person mehrmals Tage des Vorjahres: neue Zeiten, auch an Urlaubs- und Kranktagen, und vergessener Urlaub."""
        if (d.month, d.day) not in ((1, 10), (2, 10), (3, 10)) or d.year == p.beginn.year:
            return
        alle = [x for x in p.tage if x.year == d.year - 1 and x not in UMSTELLUNG and z2.zweit_soll(x) is not None]
        for x in p.z.sample(alle, 8):
            p.eintragen(x)
        for x in p.z.sample([x for x in alle if not p.tage[x].art], 2):
            p.art_eintragen(x, "urlaub")

    def test_vollzeit_beamte_mit_konten_und_kappung(self):
        """Übertrag mit halbem Tag, zwei Konten Angesparter Urlaub, von denen eins 2027 verfällt, 200 Stunden Gleitzeit von früher, Kappung mit Übernahme."""
        p = Person(self, 1, dienst="beamte_by")
        p.konten_hand, p.uebertrag_hand, p.uebernahme = {2024: 4, 2025: 6}, {2027: 6.5}, {2027: 330}
        p.rufen("PUT", "/api/urlaub", {"jahr": 2027, "uebertrag": 6.5, "konten": [{"herkunft": 2024, "tage": 4}, {"herkunft": 2025, "tage": 6}]})
        p.rufen("PUT", "/api/kappung/2027", {"uebernahme": "5:30"})
        p.start = 200 * 60
        p.rufen("PUT", "/api/gleitzeit", {"stand": "200:00", "datum": "2027-01-01"})
        p.leben(p.beginn, self.ENDE, lambda d: self.rueckwirkend(p, d))
        self.assertIsNotNone(p.holen("/api/gleitzeit")["kappung"], "ohne Verfall prüfte der Lauf die Kappung nicht")

    def test_teilzeit_mit_wechselnden_abschnitten(self):
        """30 Std. Mo bis Do, ab April 25 Std. Mo bis Mi, ab Oktober eigene Stunden je Tag am Mo, Do und Fr."""
        p = Person(self, 2, ((date(2027, 1, 1), date(2027, 3, 31), dict.fromkeys(WOCHE[:4], 450)), (date(2027, 4, 1), date(2027, 9, 30), dict.fromkeys(WOCHE[:3], 500)),
                             (date(2027, 10, 1), date(2028, 12, 31), {"Mo": 480, "Do": 361, "Fr": 300})))
        for von, bis, tage, stunden in (("2027-01-01", "2027-03-31", "Mo,Di,Mi,Do", {"wochenstunden": 30}), ("2027-04-01", "2027-09-30", "Mo,Di,Mi", {"wochenstunden": 25}),
                                        ("2027-10-01", "2028-12-31", "Mo,Do,Fr", {"stunden_je_tag": {"Mo": "8:00", "Do": "6:01", "Fr": "5:00"}})):
            p.rufen("POST", "/api/abschnitt", {"von": von, "bis": bis, "art": "teilzeit", "arbeitstage": tage, **stunden})
        p.leben(p.beginn, self.ENDE, lambda d: self.rueckwirkend(p, d))

    def test_elternzeit_mit_rueckkehr(self):
        """Elternzeit März bis August (Urlaub um 6/12 gekürzt), zurück in Vollzeit, ab November 32 Std. Mo bis Do."""
        p = Person(self, 3, (KEINE_ELTERNZEIT, (date(2027, 11, 1), date(2028, 12, 31), dict.fromkeys(WOCHE[:4], 480))), (date(2027, 3, 1), date(2027, 8, 31), {}), {"elternzeit_kuerzen": True})
        p.elternmonate = 6
        p.rufen("POST", "/api/abschnitt", {"von": "2027-03-01", "bis": "2027-08-31", "art": "elternzeit", "arbeitstage": "", "wochenstunden": 0})
        p.rufen("POST", "/api/abschnitt", {"von": "2027-11-01", "bis": "2028-12-31", "art": "teilzeit", "arbeitstage": "Mo,Di,Mi,Do", "wochenstunden": 32})
        p.leben(p.beginn, self.ENDE, lambda d: self.rueckwirkend(p, d))

    def test_regeln_aendern_sich_ab_einem_datum(self):
        """Im Juni ab 01.07. eingetragen: 35 Std., 60 % HO, 28 Urlaubstage, zweite Pausenstufe. Im Oktober rückwirkend ab 01.09. 70 % HO. Im Januar rückwirkend
        ab Dezember 38,5 Std.; die Vorschau nennt vorher die Änderung des Kontos."""
        p = Person(self, 4, frei=None)                       # ein eigener freier Tag speichert den Anspruch des Jahres mit, dann gälte die neue Regel nicht

        def morgens(d: date) -> None:
            """Trägt die Regeln ein und zieht das Buch nach."""
            self.rueckwirkend(p, d)
            if d == date(2027, 6, 15):
                p.rufen("PUT", "/api/konfig", {"modus": "ab_datum", "ab": "2027-07-01", "werte": {"wochenstunden": 35, "ho_grenze": 60, "urlaub_tage": 28, "pausen": [[360, 30], [540, 45]]}})
                p.grenzen.append((date(2027, 7, 1), 60))
                p.pausen.append((date(2027, 7, 1), [[360, 30], [540, 45]]))
                z2.TEILZEIT = (*z2.TEILZEIT, (date(2027, 7, 1), date(2029, 12, 31), dict.fromkeys(WOCHE, 420)))
            if d == date(2027, 7, 1):
                p.anspruch = 28
            if d == date(2027, 10, 5):
                p.rufen("PUT", "/api/konfig", {"modus": "ab_datum", "ab": "2027-09-01", "werte": {"ho_grenze": 70}})
                p.grenzen.append((date(2027, 9, 1), 70))
            if d == date(2028, 1, 5):
                neu = {"modus": "ab_datum", "ab": "2027-12-01", "werte": {"wochenstunden": 38.5}}
                vorschau, vorher = p.rufen("POST", "/api/konfig/vorschau", neu)["gleitzeit_min"], p.staende(d)[d]
                p.rufen("PUT", "/api/konfig", neu)
                z2.TEILZEIT = (*z2.TEILZEIT[:2], (date(2027, 7, 1), date(2027, 11, 30), dict.fromkeys(WOCHE, 420)), (date(2027, 12, 1), date(2029, 12, 31), dict.fromkeys(WOCHE, 462)))
                p.gleich("Vorschau der Regel", vorschau, p.staende(d)[d] - vorher)
                p.vergleichen(d)
        p.leben(p.beginn, self.ENDE, morgens)


class Jahreswechsel(unittest.TestCase):
    """Einzelne Abläufe über den Jahreswechsel, von Hand gerechnet und gegen den Zweitrechner."""

    def test_uhr_laeuft_ueber_silvester(self):
        """Kommen Fr 31.12.2027 18:00, am 01.01. fällt es auf: Ende 19:30 bucht 1:30 aufs Freizeitkonto von Silvester, 2028 bleibt leer."""
        p = Person(self, 1, dienst="beamte_by")
        p.stellen(p.beginn, 1300)
        p.eintragen(p.beginn)
        p.stellen(date(2027, 12, 31), 1080)
        p.rufen("POST", "/api/stempel", {"aktion": "start", "art": "dst"})
        for d, minute in ((date(2027, 12, 31), 1439), (date(2028, 1, 1), 0), (date(2028, 1, 1), 480)):
            p.stellen(d, minute)
            with self.subTest(uhr=jw.Wanduhr.wand):
                p.jahr_gleich(2027, d)
                p.jahr_gleich(2028, d)
                p.konten_gleich(d)
                self.assertTrue(p.holen("/api/stempel")["laeuft"])
        self.assertIn("stempel-offen", [e["id"] for e in p.holen("/api/zutun")["eintraege"]])
        self.assertIn(p.holen("/api/gleitzeit")["konto"], p.holen("/api/jahreswechsel")["schritte"][0]["text"])
        p.rufen("POST", "/api/stempel", {"aktion": "stop"}, status=400)
        r = p.rufen("POST", "/api/stempel", {"aktion": "stop", "ende": "19:30"})
        self.assertEqual((r["gebucht_min"], r["gebucht_datum"]), (90, "2027-12-31"))
        p.eintraege_buchen(date(2027, 12, 31), [("dst", 1080, 1170, 0)])
        p.vergleichen(date(2028, 1, 1))
        self.assertEqual((p.holen("/api/gleitzeit")["freizeit_min"], p.holen("/api/jahr/2028")["gesamt"]["ist_min"]), (90, 0))

    def test_kind_krank_limit_je_jahr(self):
        """Zehn Tage im Dezember 2027, der elfte wird abgelehnt; am ersten Arbeitstag 2028 geht wieder einer."""
        p = Person(self, 1)
        tage = [d for d in tage_von(date(2027, 12, 1), date(2027, 12, 20)) if z2.zweit_soll(d) is not None][:KIND_KRANK_MAX + 1]
        p.stellen(p.beginn, 1300)
        p.eintragen(p.beginn)
        for d in tage + [date(2028, 1, 3)]:
            p.stellen(d, 480)
            p.kind_krank(d)
        self.assertEqual((p.abgelehnt, p.zahl("kind_krank", 2027), p.zahl("kind_krank", 2028)), (1, 10, 1))
        for j in (2027, 2028):
            p.jahr_gleich(j, date(2028, 1, 3))

    def test_angesparter_urlaub_bis_zum_verfall(self):
        """2027 bleiben 12 von 30 Tagen übrig. Bis 30.06.2028 zwei genommen: 10 Tage Konto 2027 ab 01.07.2028, nutzbar bis 31.12.2030. Danach eine
        rückwirkende Änderung 2027: Ein gestrichener Urlaubstag macht 11 daraus, auch noch, wenn das Konto verfallen ist."""
        p = Person(self, 1, dienst="beamte_by")

        def werktage(von: date, n: int) -> list:
            """Die ersten n freien Werktage ab von."""
            return [d for d in tage_von(von, von + timedelta(days=90)) if not z2.zweit_frei(d) and p.frei(d)][:n]

        def nehmen(heute: date, von: date, n: int, art: str = "urlaub", konto: int = 0) -> None:
            """Trägt n Tage der Art einzeln ein; Angesparter Urlaub muss vom Konto konto kommen."""
            p.stellen(heute, 600)
            for d in werktage(von, n):
                r = p.rufen("PUT", "/api/tag", {"datum": d.isoformat(), "art": art})
                self.assertEqual(r["konto"], konto, d)
                p.ganzer_tag(d, art, konto)

        def stand(heute: date) -> dict:
            """Vergleicht Vorjahr und Jahr mit dem Zweitrechner; Rückgabe {Konto: (Rest, nutzbar)}."""
            p.stellen(heute, 600)
            for j in (heute.year - 1, heute.year):
                p.urlaub_gleich(j, heute, p.holen(f"/api/jahr/{j}")["urlaub"])
            return {k["herkunft"]: (k["rest"], k["nutzbar"]) for k in p.holen(f"/api/urlaub/{heute.year}")["konten"]}

        nehmen(date(2027, 7, 1), date(2027, 7, 1), 18)
        nehmen(date(2028, 3, 1), date(2028, 3, 1), 2)
        p.rufen("PUT", "/api/tag", {"datum": "2028-06-30", "art": "angespart"}, status=400)      # das Konto entsteht erst am 01.07.
        self.assertEqual((stand(date(2028, 6, 30)), stand(date(2028, 7, 1))), ({}, {2027: (10, True)}))
        nehmen(date(2028, 7, 3), date(2028, 7, 3), 25)
        nehmen(date(2029, 7, 2), date(2029, 7, 2), 30)
        self.assertEqual(stand(date(2029, 7, 2)), {2027: (10, True), 2028: (5, True)})
        nehmen(date(2029, 9, 3), date(2029, 9, 3), 3, "angespart", 2027)
        nehmen(date(2030, 9, 2), date(2030, 9, 2), 2, "angespart", 2027)
        self.assertEqual(stand(date(2030, 12, 31)), {2027: (5, True), 2028: (5, True)})
        self.assertIn(("urlaub-verfaellt-2027", "rot"), [(e["id"], e["stufe"]) for e in p.holen("/api/zutun")["eintraege"]])
        # Neujahr 2031: 2027 ist verfallen, 2030 brachte nichts (30 Tage Rest gehen als Übertrag nach 2031)
        self.assertEqual(stand(date(2031, 1, 1)), {2027: (5, False), 2028: (5, True)})
        nehmen(date(2031, 1, 7), date(2031, 1, 7), 1, "angespart", 2028)
        p.rufen("PUT", "/api/tag", {"datum": "2027-07-01", "art": ""})
        del p.tage[date(2027, 7, 1)]
        self.assertEqual(stand(date(2031, 1, 8)), {2027: (6, False), 2028: (4, True)})
        self.assertEqual(stand(date(2031, 7, 1)), {2027: (6, False), 2028: (4, True), 2030: (15, True)})


if __name__ == "__main__":
    unittest.main()
