# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zur Fehlersuche 26.12.2026, Durchgang 8 (unabhängig vom Bauteam geschrieben): Vier erfundene Personen benutzen die App Tag für Tag über
die Schnittstelle, vom 04.01.2027 über Jahreswechsel und Schalttag hinaus, mit verstellter Uhr. Nach jedem Monat stehen alle Zahlen der App gegen den
Zweitrechner aus test_gegen_dbg3_2612_kern (Tagesrechnung, Summen), hier ergänzt um Urlaub, Konten, Kappung und Freizeitkonto. Nur Wegwerf-Datenbanken."""
import calendar
import contextlib
import csv
import http.client
import io
import json
import math
import random
import sys
import unittest
from datetime import date, datetime, timedelta
from unittest import mock

from daten import konfig, stempel
from tests import test_gegen_dbg3_2612_kern as g3  # als Modul: sonst liefen seine Testklassen hier doppelt
from tests import test_gegen_jahreswechsel_debug as jw
from tests.test_gegen_resturlaub import EIGENE_PAKETE
from tests.vorlage import SERVER_TAKT, server_starten

START = date(2027, 1, 4)                                  # Mo, erster Eintrag; davor zählt kein Soll
MO_FR = g3.WOCHENTAGE[:5]
NIE = (date(2027, 1, 2), date(2027, 1, 1), {})            # leerer Zeitraum: g3.zweit_summe erwartet die Elternzeit an Stelle 1
SOMMERZEIT = {**jw.SOMMERZEIT, 2029: (datetime(2029, 3, 25, 2), datetime(2029, 10, 28, 3))}
ZAEHLER = ("ho_min", "dst_min", "ho_tage", "dst_tage", "soll_tage", "soll_min", "aufgefuellt_min", "befreit_min", "geplant_min", "krank_dienst",
           "urlaub", "angespart", "gleittage", "familientage", "krank", "sonderurlaub", "kind_krank", "dienstbefreiung")
SALDO_GRENZE_MIN = 40 * 60                                # „Zu tun“ ab Werk: Hinweis über 40 Stunden
LUECKE_TAGE = 31                                          # so weit zurück nennt „Zu tun“ Arbeitstage ohne Eintrag
UMSTELLUNG = {date(2027, 3, 28): -60, date(2027, 10, 31): 60, date(2028, 3, 26): -60, date(2028, 10, 29): 60}


# ---- verstellte Uhr

class _Echt(type):
    """isinstance gegen die Ersatzklasse gilt auch für echte date- und datetime-Werte."""
    def __instancecheck__(cls, x):
        """Wie die ersetzte Klasse."""
        return isinstance(x, cls.__mro__[1])


@contextlib.contextmanager
def verstellte_uhr(uhr: dict):
    """„Jetzt“ ist in allen App-Modulen uhr["jetzt"] (Wanduhr), einmal eingesetzt statt je Tag."""
    class Tag(date, metaclass=_Echt):
        """date mit verstelltem today()."""
        @classmethod
        def today(cls):
            """Der Tag der verstellten Uhr."""
            return uhr["jetzt"].date()

    class Zeit(datetime, metaclass=_Echt):
        """datetime mit verstelltem now()."""
        @classmethod
        def now(cls, tz=None):
            """Die verstellte Uhr, mit tz in dieser Zone."""
            return jw.deutsche_ortszeit(uhr["jetzt"]).astimezone(tz) if tz else uhr["jetzt"]

    with contextlib.ExitStack() as st:
        st.enter_context(mock.patch.object(jw, "SOMMERZEIT", SOMMERZEIT))
        st.enter_context(mock.patch.object(stempel, "_ortszeit", jw.deutsche_ortszeit))
        for name, mod in list(sys.modules.items()):
            if mod is not None and name.split(".")[0] in EIGENE_PAKETE:
                for attribut, echt, ersatz in (("date", date, Tag), ("datetime", datetime, Zeit)):
                    if getattr(mod, attribut, None) is echt:
                        st.enter_context(mock.patch.object(mod, attribut, ersatz))
        yield


def hhmm(m: int) -> str:
    """Minuten als hh:mm."""
    return f"{m // 60:02d}:{m % 60:02d}"


def minuten(text: str) -> int:
    """hh:mm als Minuten, leer 0."""
    return int(text[:-3]) * 60 + int(text[-2:]) if text else 0


def monatsende(d: date) -> date:
    """Letzter Tag des Monats."""
    return date(d.year, d.month, calendar.monthrange(d.year, d.month)[1])


def werktage(von: date, n: int) -> list:
    """Die ersten n Tage Mo–Fr ohne freie Tage ab von."""
    r, d = [], von
    while len(r) < n:
        if not g3.zweit_frei(d):
            r.append(d)
        d += timedelta(days=1)
    return r


class Zweit:
    """Der Zweitrechner einer Person: Einträge je Tag und alles, was sich daraus ergibt, nur nach dem Text der Zählregeln. Kein Code aus app/."""

    def __init__(self, profil: dict):
        """profil: siehe PROFILE."""
        self.p, self.eintraege, self.angaben, self.tage, self.kontotage = profil, {}, {}, {}, {}
        self.regeln = []                                  # schon eingetragene Versionen; eine geplante Änderung kennt die App vorher nicht

    def regel(self, d: date) -> dict:
        """Regeln am Tag d."""
        r = {"pausen": [[360, 30]], "ho_grenze": 80, "urlaub_tage": 30}
        for ab, werte in self.regeln:
            r.update(werte if d >= ab else {})
        return r

    def setzen(self, d: date, eintraege=None, **angaben) -> None:
        """Einträge (Ort, Kommen, Gehen, Pause von Hand) auf der Achse des Tages und Angaben (art, befreit, freigabe) setzen und den Tag neu rechnen."""
        if eintraege is not None:
            self.eintraege[d] = sorted(eintraege, key=lambda e: e[1])
        self.angaben[d] = a = {**self.angaben.get(d, {}), **angaben}
        liste = self.eintraege.get(d, [])
        versatz = UMSTELLUNG.get(d, 0)
        netto = g3.zweit_tag(liste, (360 + versatz, 1200 + versatz), self.regel(d)["pausen"], 600, a.get("freigabe", 0))[0] if liste else []
        ho, dst = (sum(n for e, n in zip(liste, netto) if e[0] == ort) for ort in ("ho", "dst"))
        self.tage[d] = g3.Tag(d, ho, dst, a.get("art", ""), befreit=a.get("befreit", 0))

    def leeren(self, d: date) -> None:
        """Der Tag ist nicht mehr da."""
        for x in (self.eintraege, self.angaben, self.tage, self.kontotage):
            x.pop(d, None)

    def summe(self, von: date, bis: date, heute: date) -> dict:
        """Summen des Zeitraums ab dem ersten Eintrag."""
        return g3.zweit_summe(self.tage, max(von, START), bis, heute)

    def grenze(self, von: date, bis: date, heute: date) -> int:
        """HO-Grenze des Zeitraums: vergangen vom letzten Tag, laufend von heute, künftig vom ersten Tag."""
        return self.regel(bis if bis < heute else von if von > heute else heute)["ho_grenze"]

    def konto(self, bis: date) -> tuple:
        """(Gleitzeit am Ende von bis, {Stichtag: verfallene Minuten})."""
        weg = {}
        for j in range(START.year, bis.year + 1):
            stichtag = date(j, 9, 30)
            if self.p.get("kappung") and stichtag <= bis:
                stand = self.summe(START, stichtag, bis)["konto"] - sum(weg.values())
                weg[stichtag] = max(0, stand - self.p["kappung"] - self.p["uebernahme"].get(j, 0))
        return self.summe(START, bis, bis)["konto"] - sum(weg.values()), weg

    def freizeit(self, bis: date) -> int:
        """Freizeitkonto: Arbeit an freien Tagen minus Tagessoll je Freizeitausgleich."""
        r = 0
        for d, t in self.tage.items():
            if d <= bis:
                r += t.ho + t.dst if g3.zweit_frei(d) else 0
                r -= (g3.zweit_soll(d) or 0) if t.art == "freizeit" else 0
        return r

    # ---- Urlaub
    def anspruch(self, j: int, heute: date) -> float:
        """Erholungsurlaub des Jahres: fest gespeichert oder Regel (vergangen Jahresende, laufend heute, künftig Jahresanfang), minus Zwölftel Elternzeit."""
        ref = heute if j == heute.year else date(j, 12, 31) if j < heute.year else date(j, 1, 1)
        tage = 30 if self.p["uebertrag"] is not None and j == START.year else self.regel(ref)["urlaub_tage"]
        ez_von, ez_bis, _ = self.p["plan"][1]
        voll = sum(1 for m in range(1, 13) if ez_von <= date(j, m, 1) and monatsende(date(j, m, 1)) <= ez_bis)
        return math.ceil(tage * (12 - voll) / 12)

    def frist(self, j: int) -> date:
        """Letzter Tag des Resturlaubs aus j − 1."""
        return date(j, *self.p["frist"])

    def urlaub(self, j: int, heute: date) -> dict:
        """Übertrag, offen an der Frist, angespart, genommen und Rest am Ende des Jahres j."""
        if j < START.year:
            return dict.fromkeys(("uebertrag", "offen", "angespart", "genommen", "rest_ende"), 0)
        ueb = (self.p["uebertrag"] or 0) if j == START.year else max(0, self.urlaub(j - 1, heute)["rest_ende"])
        genommen = self.summe(date(j, 1, 1), date(j, 12, 31), heute)["urlaub"]
        offen = max(0, ueb - self.summe(date(j, 1, 1), self.frist(j), heute)["urlaub"])
        grenze = math.floor(min(15, self.anspruch(j - 1, heute) / 2)) - self.p["konten"].get(j - 1, 0)
        # nur ganze Tage lassen sich buchen: ein halber verfällt an der Frist
        angespart = max(0, math.floor(min(offen, grenze))) if self.p["ansparen"] else 0
        return {"uebertrag": ueb, "offen": offen, "angespart": angespart, "genommen": genommen, "rest_ende": self.anspruch(j, heute) + ueb - offen - genommen}

    def konten_rest(self, heute: date) -> dict:
        """Nutzbarer Angesparter Urlaub je Herkunftsjahr: von Hand, dazu das nach der Frist Angesparte; drei Folgejahre, dann verfallen."""
        konten = dict(self.p["konten"])
        for j in range(START.year, heute.year + 1):
            zu = self.urlaub(j, heute)["angespart"]
            if heute > self.frist(j):
                konten[j - 1] = konten.get(j - 1, 0) + zu
        genommen = list(self.kontotage.values())
        rest = {y: n - genommen.count(y) for y, n in konten.items() if heute.year - y <= 3}
        return {y: n for y, n in rest.items() if n > 0}

    def fehlend(self, heute: date) -> list:
        """Soll-Tage der letzten LUECKE_TAGE Tage bis gestern ohne Eintrag."""
        tage = (heute - timedelta(days=n) for n in range(LUECKE_TAGE, 0, -1))
        return [d.isoformat() for d in tage if d >= START and g3.zweit_soll(d) is not None and d not in self.tage]


# ---- vier erfundene Personen. plan: Sollzeit je Wochentag, Stelle 1 ist die Elternzeit; regeln: Versionen (ab, neues Tagessoll, Werte); konten: von Hand
PROFILE = {
    "Vollzeit": {
        "plan": (NIE, NIE), "abschnitte": [], "regeln": [], "frist": (6, 30), "ansparen": True, "uebertrag": 12.5,
        "konten": {2024: 7, 2025: 5}, "kappung": 600, "uebernahme": {2027: 330, 2028: 90}, "kind_krank": 8, "mehr": 60, "mitternacht": True, "bis": date(2029, 1, 10),
        "start_regeln": {"dienstverhaeltnis": "beamte_by", "kind_krank_dienst": "beamte_by", "kappung_grenze_min": 600, "stempel_mitternacht": True}},
    "Teilzeit mit Wechseln": {
        "plan": ((date(2027, 1, 1), date(2027, 4, 30), {"Mo": 454, "Di": 454, "Mi": 454, "Do": 453}), NIE,
                 (date(2027, 5, 1), date(2027, 9, 30), {"Mo": 480, "Di": 361, "Fr": 300}),
                 (date(2027, 10, 1), date(2028, 2, 28), {"Mo": 500, "Di": 500, "Mi": 500})),   # ab dem Schalttag wieder Vollzeit
        "abschnitte": [{"von": "2027-01-01", "bis": "2027-04-30", "art": "teilzeit", "arbeitstage": "Mo,Di,Mi,Do", "wochenstunden": 30.25},
                       {"von": "2027-05-01", "bis": "2027-09-30", "art": "teilzeit", "arbeitstage": "Mo,Di,Fr", "stunden_je_tag": {"Mo": "8:00", "Di": "6:01", "Fr": "5:00"}},
                       {"von": "2027-10-01", "bis": "2028-02-28", "art": "teilzeit", "arbeitstage": "Mo,Di,Mi", "wochenstunden": 25}],
        "regeln": [], "frist": (3, 31), "ansparen": False, "uebertrag": 9.5, "konten": {2024: 3, 2025: 2}, "kind_krank": 10, "mehr": 0, "bis": date(2028, 4, 10),
        "start_regeln": {}},
    "Elternzeit mit Rückkehr": {
        "plan": ((date(2027, 9, 1), date(2028, 3, 31), dict.fromkeys(MO_FR, 240)), (date(2027, 2, 15), date(2027, 8, 31), {})),
        "abschnitte": [{"von": "2027-02-15", "bis": "2027-08-31", "art": "elternzeit", "arbeitstage": "", "wochenstunden": 0},
                       {"von": "2027-09-01", "bis": "2028-03-31", "art": "elternteilzeit", "arbeitstage": "Mo,Di,Mi,Do,Fr", "wochenstunden": 20}],
        "regeln": [], "frist": (5, 31), "ansparen": True, "uebertrag": 11, "konten": {2024: 3, 2025: 2, 2026: 10}, "kind_krank": 10, "mehr": 5, "bis": date(2028, 6, 10), "ohne": {"sonderurlaub_tag"},
        "start_regeln": {"dienstverhaeltnis": "eigen", "resturlaub_frist": "05-31", "resturlaub_ansparen": True, "elternzeit_kuerzen": True}},
    "Regeländerung ab Datum": {
        "plan": (NIE, NIE),
        "abschnitte": [], "frist": (3, 31), "ansparen": False, "uebertrag": None, "konten": {}, "kind_krank": 10, "mehr": -3, "bis": date(2028, 4, 10),
        "regeln": [(date(2027, 7, 1), 420, {"wochenstunden": 35.0, "ho_grenze": 60, "urlaub_tage": 28, "pausen": [[360, 30], [540, 45]]}),
                   (date(2028, 1, 1), 462, {"wochenstunden": 38.5, "ho_grenze": 50, "urlaub_tage": 29})],
        "start_regeln": {}},
}

# Abwesenheiten (Art, erster Tag, Zahl der Werktage): Ist die Art an einem der Tage nicht möglich, prüft der Test die Ablehnung
ABWESEND = (("kind_krank", date(2027, 1, 11), 5), ("urlaub", date(2027, 2, 1), 4), ("kind_krank", date(2027, 3, 1), 7), ("krank", date(2027, 4, 13), 2),
            ("gleittag", date(2027, 5, 7), 1), ("sonderurlaub_tag", date(2027, 5, 10), 2), ("urlaub", date(2027, 6, 1), 2), ("angespart", date(2027, 7, 5), 2),
            ("dienstbefreiung_tag", date(2027, 9, 6), 2), ("angespart", date(2027, 9, 13), 3), ("freizeit", date(2027, 10, 4), 1), ("gleittag", date(2027, 10, 15), 2),
            ("krank", date(2027, 11, 8), 4), ("urlaub", date(2027, 12, 27), 2), ("krank", date(2027, 12, 30), 4), ("urlaub", date(2028, 2, 28), 3),
            ("kind_krank", date(2028, 3, 13), 2), ("angespart", date(2028, 4, 3), 4), ("angespart", date(2028, 7, 3), 3))
KRANK_IM_DIENST = (date(2027, 1, 20), date(2027, 11, 23), date(2028, 2, 15))
PLANUNG = (date(2027, 8, 2), date(2027, 8, 13))           # im Januar geplant, ab GESTRICHEN_AB wieder gestrichen
GESTRICHEN_AB = date(2027, 8, 11)
MIT_ATTEST = (date(2027, 10, 19), date(2027, 10, 24))     # Di bis So am Stück über die Seite Krank; am Montag davor liegt ein Gleittag
SILVESTER = date(2027, 12, 31)
RUECKWIRKEND_AM = date(2028, 1, 20)


class Person(unittest.TestCase):
    """Vier Personen, je ein Test, mit einem Dienst mit leerer Datenbank, verstellter Uhr und Anfragen wie die Oberfläche."""

    def aufbauen(self, name: str, samen: int = 8) -> None:
        """Startet den Dienst und richtet die Person am Sonntag vor dem ersten Arbeitstag ein."""
        self.p, self.z, self.uhr = PROFILE[name], random.Random(samen), {"jetzt": datetime(2027, 1, 3, 12, 0)}
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)
        server_starten(self, SERVER_TAKT)
        self.con = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        self.addCleanup(self.con.close)
        self.enterContext(verstellte_uhr(self.uhr))
        self.enterContext(mock.patch.multiple(g3, TEILZEIT=self.p["plan"], EIGENE_FREI=None))
        # Live-Stücke rechnen je Anfrage jede Minute des Tages durch (rund 0,2 s); hier zählt nur das Gebuchte, live prüfen andere Tests
        self.enterContext(mock.patch.object(stempel, "_live", lambda *_: {}))
        self.soll = Zweit(self.p)
        self.offen, self.gelaufen = [], set()             # Nachzutragendes; ausgeführte Sonderfälle, damit keiner still ausfällt
        if self.p["start_regeln"]:
            self.gut("PUT", "/api/konfig", {"werte": self.p["start_regeln"], "modus": "rueckwirkend"})
        for a in self.p["abschnitte"]:
            self.gut("POST", "/api/abschnitt", a)
        if self.p["uebertrag"] is not None:
            konten = [{"herkunft": y, "tage": n} for y, n in self.p["konten"].items()]
            self.gut("PUT", "/api/urlaub", {"jahr": 2027, "anspruch": 30, "uebertrag": self.p["uebertrag"], "konten": konten})
        for j, m in self.p.get("uebernahme", {}).items():
            self.gut("PUT", f"/api/kappung/{j}", {"uebernahme": hhmm(m)})

    @property
    def heute(self) -> date:
        """Der Tag der verstellten Uhr."""
        return self.uhr["jetzt"].date()

    def um(self, d: date, m: int) -> None:
        """Stellt die Uhr auf Minute m (Wanduhr) des Tages d, auch über Mitternacht."""
        self.uhr["jetzt"] = datetime(d.year, d.month, d.day) + timedelta(minutes=m)

    def anfrage(self, methode: str, pfad: str, daten=None, kopf=None) -> tuple:
        """(Status, Antwort: JSON gelesen oder Bytes)."""
        koerper = None if daten is None else json.dumps(daten)
        self.con.request(methode, pfad, koerper, {"Content-Type": "application/json"} if kopf is None else kopf)
        r = self.con.getresponse()
        roh = r.read()
        return r.status, json.loads(roh) if "json" in (r.getheader("Content-Type") or "") else roh

    def gut(self, methode: str, pfad: str, daten=None):
        """Antwort einer Anfrage, die gelingen muss."""
        status, r = self.anfrage(methode, pfad, daten)
        self.assertEqual(status, 200, (str(self.uhr["jetzt"]), methode, pfad, daten, r))
        return r

    def abgelehnt(self, methode: str, pfad: str, daten, text: str) -> None:
        """Die Anfrage muss mit 400 und einem Grund scheitern, der text enthält."""
        status, r = self.anfrage(methode, pfad, daten)
        self.assertEqual(status, 400, (str(self.uhr["jetzt"]), daten, r))
        self.assertIn(text, r["fehler"])

    # ---- Handgriffe der Person; jeder ändert App und Zweitrechner
    def tag_schicken(self, d: date, eintraege=(), **angaben) -> dict:
        """PUT /api/tag wie das Bearbeiten-Formular (Pause von Hand: leer = Regel, 0:00 = keine) und derselbe Stand im Zweitrechner."""
        a = {"art": "", "befreit": 0, "freigabe": 0, **angaben}
        zeiten = {"ho": "", "dst": ""}
        if eintraege:
            zeiten = {"eintraege": [{"art": o, "kommen": hhmm(k), "gehen": hhmm(g), "pause": hhmm(max(0, h)) if h else ""} for o, k, g, h in eintraege]}
        r = self.gut("PUT", "/api/tag", {"datum": d.isoformat(), **a, "befreit": hhmm(a["befreit"]) if a["befreit"] else "", **zeiten})
        self.soll.leeren(d)
        if eintraege or a["art"] or a["befreit"]:
            self.soll.setzen(d, list(eintraege), **a)
        return r

    def uhr_an(self, d: date, m: int, ort: str) -> None:
        """„Kommen“ oder „Weiter“ zur Minute m."""
        self.um(d, m)
        self.gut("POST", "/api/stempel", {"aktion": "start", "art": ort})

    def stempeln(self, d: date, eintraege: list) -> None:
        """Kommen, Pause, Weiter, Gehen an einem Tag ohne Zeitumstellung."""
        for i, (ort, k, g, hand) in enumerate(eintraege):
            self.uhr_an(d, k, ort)
            if i == 0 and self.z.random() < 0.03:
                self.um(d, k + 1)                        # Beginn korrigieren: zehn Minuten früher da gewesen
                k -= 10
                self.gut("POST", "/api/stempel", {"aktion": "beginn", "beginn": hhmm(k)})
                self.gelaufen.add("beginn")
            self.um(d, g)
            pause = {"pause": max(0, hand)} if hand else {}
            r = self.gut("POST", "/api/stempel", {"aktion": "stop", "als_pause": i + 1 < len(eintraege), **pause})
            vorher = self.soll.tage.get(d) or g3.Tag(d)
            self.soll.setzen(d, self.soll.eintraege.get(d, []) + [(ort, k, g, hand)])
            t = self.soll.tage[d]
            self.assertEqual(r["gebucht_min"], t.ho + t.dst - vorher.ho - vorher.dst, (d, self.soll.eintraege[d]))

    def arbeitstag(self, soll: int) -> list:
        """Ein zufälliger Arbeitstag um das Tagessoll: ein bis drei Stücke, manchmal vor 06:00, nach 20:00 oder über 10 Stunden."""
        z = self.z
        ort = z.choice(("ho", "ho", "dst"))
        lang = max(20, soll + self.p["mehr"] + z.randrange(-40, 41) + (z.randrange(120, 220) if z.random() < 0.05 else 0))
        k = z.choice((300, 335, 780)) if z.random() < 0.08 else z.randrange(375, 570)
        r, teile = [], z.choice((1, 1, 2, 2, 3))
        for _ in range(teile):
            stueck = lang // teile + (30 if teile == 1 and lang > 360 else 0)
            hand = z.choice((g3.AUS, 45, 20)) if z.random() < 0.08 and stueck > 60 else 0
            r.append((ort, k, k + stueck, hand))
            k += stueck + z.choice((1, 10, 30, 45))
            ort = {"ho": "dst", "dst": "ho"}[ort] if z.random() < 0.15 else ort
        return [e for e in r if e[2] <= 1430]

    def arbeiten(self, d: date, soll: int) -> None:
        """Ein Arbeitstag: meist gestempelt, manchmal erst später nachgetragen, Gehen vergessen oder stundenweise befreit."""
        z, eintraege = self.z, self.arbeitstag(soll)
        art = z.random()
        if art < 0.07:
            self.offen.append((d, eintraege))
        elif art < 0.10:
            self.stempeln(d, eintraege[:-1])
            ort, k, g, _ = eintraege[-1]
            self.uhr_an(d, k, ort)
            self.um(d + timedelta(days=1), 350)          # am nächsten Morgen gemerkt: ohne Uhrzeit lehnt die App ab
            self.abgelehnt("POST", "/api/stempel", {"aktion": "stop"}, "Die Zeit läuft seit dem")
            self.gut("POST", "/api/stempel", {"aktion": "stop", "ende": hhmm(g)})
            self.soll.setzen(d, self.soll.eintraege.get(d, []) + [(ort, k, g, 0)])
            self.gelaufen.add("gehen_vergessen")
        elif art < 0.15:
            befreit = z.choice((1, 60, 120))
            self.tag_schicken(d, [("dst", 480, 480 + max(1, soll - befreit - z.randrange(0, 30)), g3.AUS)], befreit=befreit)
            self.gelaufen.add("befreit")
        elif art < 0.17:
            self.uhr_an(d, 480, "ho")                    # Kommen und Gehen in derselben Minute bucht nichts, danach normal
            self.assertTrue(self.gut("POST", "/api/stempel", {"aktion": "stop"})["leer"])
            self.tag_schicken(d, eintraege)
            self.gelaufen.add("null_minuten")
        else:
            self.stempeln(d, eintraege)

    def nacharbeiten(self, d: date) -> None:
        """Abends: Offenes nachtragen, alte Tage ändern, löschen und das Löschen zurücknehmen."""
        z = self.z
        self.um(d, 1435)
        if self.offen and z.random() < 0.6:
            self.tag_schicken(*self.offen.pop(0))
        alte = [x for x, liste in self.soll.eintraege.items() if liste and 0 < (d - x).days < 40 and x not in (*UMSTELLUNG, SILVESTER)]
        if not alte or z.random() > 0.12:
            return
        x, was = z.choice(alte), z.random()
        alt_e, alt_a = self.soll.eintraege[x], self.soll.angaben[x]
        if was < 0.4:
            self.tag_schicken(x, self.arbeitstag(g3.zweit_soll(x) or 120), art=alt_a.get("art", ""), freigabe=z.randrange(2))
            self.gelaufen.add("geaendert")
            return
        r = self.tag_schicken(x)
        if was < 0.8:
            self.gut("POST", "/api/rueckgaengig", {"id": r["rueckgaengig"]["id"]})
            self.soll.setzen(x, alt_e, **alt_a)
        self.gelaufen.add("rueckgaengig" if was < 0.8 else "geloescht")

    def ablehnung(self, d: date, art: str) -> str:
        """Grund, aus dem die App die Art am Tag d ablehnen muss, sonst "": kein Arbeitstag, Elternzeit, Jahreslimit, kein angesparter Tag."""
        von, bis, _ = self.p["plan"][1]
        if art in g3.WERKTAGS and von <= d <= bis:
            return "In der Elternzeit wird kein Urlaub gebraucht."
        if art not in (*g3.WERKTAGS, "krank") and g3.zweit_soll(d) is None:
            return "nur an Arbeitstagen"
        if art == "kind_krank" and self.soll.summe(date(d.year, 1, 1), date(d.year, 12, 31), d)["kind_krank"] >= self.p["kind_krank"]:
            return f"Höchstens {self.p['kind_krank']} Tage „Kind krank“ pro Jahr"
        return "Kein angesparter Urlaub verfügbar" if art == "angespart" and not self.soll.konten_rest(d) else ""

    def abwesend(self, d: date, art: str) -> None:
        """Ganztägige Abwesenheit oder ihre Ablehnung; Angesparter Urlaub geht vom ältesten nutzbaren Konto ab."""
        self.um(d, 420)
        grund = self.ablehnung(d, art)
        if grund:
            self.abgelehnt("PUT", "/api/tag", {"datum": d.isoformat(), "art": art}, grund)
            self.gelaufen.add(grund)
            return
        konto = min(self.soll.konten_rest(d)) if art == "angespart" else 0
        self.assertEqual(self.tag_schicken(d, art=art)["konto"], konto, d)
        self.gelaufen.add(art)
        if konto:
            self.soll.kontotage[d] = konto

    def umstellungssonntag(self, d: date) -> None:
        """Uhr von 01:30 bis 08:00 über die Zeitumstellung; auf der Achse des Tages liegt 08:00 eine Stunde früher oder später."""
        self.uhr_an(d, 90, "ho")
        self.um(d, 480)
        self.gut("POST", "/api/stempel", {"aktion": "stop"})
        self.soll.setzen(d, [("ho", 90, 480 + UMSTELLUNG[d], 0)])
        self.assertEqual(self.soll.tage[d].ho, 120)       # von Hand: nur 06:00 bis 08:00 zählt, unter 6 Stunden ohne Pause
        self.gelaufen.add("zeitumstellung")

    def silvester(self, d: date) -> None:
        """Die Uhr läuft über den Jahreswechsel: gebucht auf Silvester (frei, Freizeitkonto), nichts im neuen Jahr."""
        self.uhr_an(d, 1110, "ho")
        self.um(d, 1440 + 25)
        self.assertTrue(self.gut("GET", "/api/stempel")["laeuft"])
        ende, daten = 1440 + 25, {}
        if not self.p.get("mitternacht"):
            self.abgelehnt("POST", "/api/stempel", {"aktion": "stop"}, "Die Zeit läuft seit dem 31.12.2027")
            ende, daten = 1290, {"ende": "21:30"}
        r = self.gut("POST", "/api/stempel", {"aktion": "stop", **daten})
        self.assertEqual((r["gebucht_min"], r["gebucht_datum"]), (90, "2027-12-31"))   # von Hand: 18:30 bis 20:00, danach Kappzeit
        self.soll.setzen(d, [("ho", 1110, ende, 0)])
        self.gelaufen.add("silvester")

    def rueckwirkend(self) -> None:
        """Im Januar das Vorjahr ändern: ein Arbeitstag wird Urlaub (Übertrag sinkt um 1), einer fällt weg, einer wird länger."""
        self.um(RUECKWIRKEND_AM, 1436)
        tage = [d for d in sorted(self.soll.eintraege) if date(2027, 11, 15) <= d < date(2027, 12, 24) and not g3.zweit_frei(d) and not self.soll.tage[d].art]
        vorher = self.gut("GET", "/api/urlaub/2028")["uebertrag"]
        self.tag_schicken(tage[0], art="urlaub")
        self.assertEqual(self.gut("GET", "/api/urlaub/2028")["uebertrag"], vorher - 1)
        self.tag_schicken(tage[1])
        self.tag_schicken(tage[2], [("dst", 420, 1140, 0)], freigabe=1)
        self.gelaufen.add("rueckwirkend")

    # ---- Vergleiche
    def zeitraum_pruefen(self, s: dict, von: date, bis: date) -> None:
        """Alle Zähler, Quote, Grenze und HO-Rest eines Zeitraums."""
        e = self.soll.summe(von, bis, self.heute)
        self.assertEqual({k: s[k] for k in ZAEHLER}, {k: e[k] for k in ZAEHLER}, (von, bis, self.heute))
        ho, ist, grenze = e["ho_min"], e["ho_min"] + e["dst_min"], self.soll.grenze(von, bis, self.heute)
        erlaubt = (ist + e["geplant_min"]) * grenze // 100
        self.assertEqual((s["quote"], s["quote_rot"], s["ist_min"], s["ist_soll_min"], s["grenze_min"], s["ho_rest"], s["ueberschritten"]),
                         (ho / ist if ist else None, ho * 100 > grenze * ist, ist, ist + e["aufgefuellt_min"] + e["befreit_min"], erlaubt,
                          max(0, erlaubt - ho), max(0, ho - erlaubt)), (von, bis, self.heute))

    def csv_summe(self, pfad: str, *spalten) -> list:
        """Summen der Spalten (hh:mm oder Minuten) einer CSV-Datei."""
        zeilen = list(csv.DictReader(io.StringIO(self.gut("GET", pfad).decode("utf-8-sig")), delimiter=";"))
        return [sum(minuten(z[s]) if ":" in z[s] else int(z[s] or 0) for z in zeilen) for s in spalten]

    def monat_pruefen(self, j: int, m: int) -> dict:
        """Monat, seine Tageszeilen und die CSV zeigen dieselben Zahlen. Rückgabe: die Summe des Monats."""
        von, bis = date(j, m, 1), monatsende(date(j, m, 1))
        r, e = self.gut("GET", f"/api/monat/{j}/{m}"), self.soll.summe(von, bis, self.heute)
        self.zeitraum_pruefen(r["summe"], von, bis)
        zeilen = [z for z in r["tage"] if z["datum"] <= self.heute.isoformat()]
        self.assertEqual(sum(z["saldo_konto_min"] for z in zeilen), self.soll.summe(von, min(bis, self.heute), self.heute)["konto"], bis)
        self.assertEqual(self.csv_summe(f"/api/monat/{j}/{m}.csv", "ho", "buero", "aufgefuellt"), [e["ho_min"], e["dst_min"], e["aufgefuellt_min"]], bis)
        return r["summe"]

    def urlaub_pruefen(self, j: int) -> None:
        """Resturlaub mit Frist, Angesparter Urlaub je Konto und die Zähler der Seite Urlaub."""
        u, e, heute, frist = self.gut("GET", f"/api/urlaub/{j}"), self.soll.urlaub(j, self.heute), self.heute, self.soll.frist(j)
        rest = self.soll.anspruch(j, heute) + e["uebertrag"] - e["genommen"] - (e["offen"] if heute > frist else 0)
        self.assertEqual((u["uebertrag"], u["frist"], u["frist_offen"], u["frist_angespart"], u["frist_verfallen"], u["genommen"], u["rest"]),
                         (e["uebertrag"], frist.isoformat(), e["offen"], e["angespart"], e["offen"] - e["angespart"], e["genommen"], rest), (j, heute))
        self.assertEqual(u["verlauf"][-1]["rest_nach"], rest)
        if j == heute.year:
            konten = self.soll.konten_rest(heute)
            self.assertEqual({k["herkunft"]: k["rest"] for k in u["konten"] if k["nutzbar"]}, konten, heute)
            self.assertEqual(u["naechstes_konto"], min(konten, default=None))
        s = self.soll.summe(date(j, 1, 1), date(j, 12, 31), heute)
        self.assertEqual((u["gleittage_rest"], u["kind_krank_rest"], u["sonderurlaub"], u["dienstbefreiung"], u["befreit_min"]),
                         (20 - s["gleittage"], self.p["kind_krank"] - s["kind_krank"], s["sonderurlaub"], s["dienstbefreiung"], s["befreit_min"]))

    def konten_pruefen(self) -> None:
        """Gleitzeit mit Kappung und Freizeitkonto auf Übersicht, Woche und in „Zu tun“."""
        heute, (konto, weg) = self.heute, self.soll.konto(self.heute)
        g = self.gut("GET", "/api/gleitzeit")
        self.assertEqual((g["konto_min"], g["freizeit_min"]), (konto, self.soll.freizeit(heute)), heute)
        j, kw, tag = heute.isocalendar()
        w = self.gut("GET", f"/api/woche/{j}/{kw}")
        self.assertEqual((w["konto_min"], w["saldo_min"]), (konto, self.soll.summe(heute - timedelta(days=tag - 1), heute, heute)["konto"]), heute)
        verfallen = {d.isoformat(): m for d, m in weg.items() if m and d.year == heute.year}
        self.assertEqual({k["datum"]: k["verfallen_min"] for k in self.gut("GET", f"/api/gleitzeit/verlauf/{heute.year}")["kappungen"]}, verfallen)
        if verfallen:
            self.gelaufen.add(f"gekappt {heute.year}")
        zutun = {e["id"] for e in self.gut("GET", "/api/zutun")["eintraege"]}
        self.assertEqual("saldo-grenze" in zutun, abs(konto) > SALDO_GRENZE_MIN, (heute, konto))
        if heute.month == 12:                            # im letzten Monat vor dem Verfall mahnt die Karte das Konto von vor drei Jahren
            verfaellt = heute.year - 3 in self.soll.konten_rest(heute)
            self.assertEqual(f"urlaub-verfaellt-{heute.year - 3}" in zutun, verfaellt, heute)
            self.gelaufen |= {f"verfall {heute.year}"} if verfaellt else set()
        self.assertEqual(self.gut("GET", "/api/zutun/fehlend")["tage"], self.soll.fehlend(heute), heute)

    def prognose_pruefen(self, p, von: date, bis: date) -> None:
        """Prognose eines Zeitraums: nichts mehr geplant = keine; sonst stimmen Summe, Grenze und beide Ränder, und mehr Büro hebt nie die Quote."""
        e = self.soll.summe(von, bis, self.heute)
        if not e["geplant_min"]:
            self.gelaufen.add("prognose_leer")
            self.assertIsNone(p, (von, bis, self.heute))
            return
        gesamt = e["ho_min"] + e["dst_min"] + e["geplant_min"]
        self.assertEqual((minuten(p["gesamt"]), minuten(p["geplant"]), p["grenze"]), (gesamt, e["geplant_min"], self.soll.grenze(von, bis, self.heute)), (von, bis, self.heute))
        quoten = [float(v["quote"].replace("%", "").replace(",", ".")) for v in p["varianten"]]
        self.assertEqual(quoten, sorted(quoten, reverse=True))
        self.assertAlmostEqual(quoten[0], 100 * (e["ho_min"] + e["geplant_min"]) / gesamt, delta=0.0051)      # ohne Büro
        self.assertGreaterEqual(quoten[-1] + 0.0051, 100 * e["ho_min"] / gesamt)                              # nie unter „nur noch Büro“

    def prognosen_pruefen(self) -> None:
        """Prognose für den laufenden Monat und das laufende Jahr."""
        d = self.heute
        r = self.gut("GET", f"/api/horest/{d.year}/{d.month}")
        self.prognose_pruefen(r["monat_prognose"], d.replace(day=1), monatsende(d))
        self.prognose_pruefen(r["jahr_prognose"], date(d.year, 1, 1), date(d.year, 12, 31))

    def jahr_pruefen(self, j: int, monate) -> None:
        """Das Jahr, seine Monate und die Seiten Krank und Urlaub."""
        jahr, s = self.gut("GET", f"/api/jahr/{j}"), self.soll.summe(date(j, 1, 1), date(j, 12, 31), self.heute)
        self.zeitraum_pruefen(jahr["gesamt"], date(j, 1, 1), date(j, 12, 31))
        for feld in ZAEHLER:
            self.assertEqual(sum(m["summe"][feld] for m in jahr["monate"]), jahr["gesamt"][feld], (j, feld))
        for m in monate:
            self.assertEqual(jahr["monate"][m - 1]["summe"], self.monat_pruefen(j, m), (j, m))
        krank = self.gut("GET", f"/api/krank/{j}")
        attest = sum(t.art == "krank_attest" and g3.zweit_soll(d) is not None for d, t in self.soll.tage.items() if d.year == j)
        self.assertEqual((krank["kranktage"], krank["attest"], krank["im_dienst"]), (s["krank"], attest, s["krank_dienst"]), (j, self.heute))
        self.urlaub_pruefen(j)

    def abend_pruefen(self, monate: dict) -> None:
        """Vergleich am Abend. monate: {Jahr: Monate}, dazu Konten, Prognose und die CSV aller Tage."""
        for j, m in monate.items():
            self.jahr_pruefen(j, m)
        ganz = self.soll.summe(START, date(2029, 12, 31), self.heute)
        self.assertEqual(self.csv_summe("/api/export.csv", "ho_minuten", "buero_minuten"), [ganz["ho_min"], ganz["dst_min"]], self.heute)
        self.konten_pruefen()
        self.prognosen_pruefen()

    # ---- der Ablauf
    def regel_aendern(self, d: date, ab: date, soll: int, werte: dict) -> None:
        """Gut zwei Wochen vorher eingetragen, gilt erst ab dem Datum ab bis zur nächsten Änderung."""
        self.um(d, 200)
        self.gut("PUT", "/api/konfig", {"werte": werte, "modus": "ab_datum", "ab": ab.isoformat()})
        self.soll.regeln.append((ab, werte))
        g3.TEILZEIT = (*((von, min(bis, ab - timedelta(days=1)), plan) for von, bis, plan in g3.TEILZEIT), (ab, date.max, dict.fromkeys(MO_FR, soll)))

    def planen(self) -> None:
        """Am ersten Tag den Sommerurlaub planen (Wochenenden und Elternzeit fallen heraus)."""
        von, bis, _ = self.p["plan"][1]
        tage = [x for x in werktage(PLANUNG[0], 10) if not von <= x <= bis]
        r = self.gut("POST", "/api/planung", {"art": "urlaub", "von": PLANUNG[0].isoformat(), "bis": PLANUNG[1].isoformat()})
        self.assertEqual(r["eingetragen"], len(tage))
        for x in tage:
            self.soll.setzen(x, [], art="urlaub")

    def streichen(self, d: date) -> None:
        """Im Urlaub die letzten drei geplanten Tage streichen."""
        self.um(d, 700)
        self.assertEqual(self.gut("DELETE", f"/api/planung/{GESTRICHEN_AB}_{PLANUNG[1]}_urlaub", {})["geloescht"], 3)
        for x in werktage(GESTRICHEN_AB, 3):
            self.soll.leeren(x)
        self.gelaufen.add("gestrichen")

    def krank_mit_attest(self, d: date) -> None:
        """Krank von Dienstag bis Sonntag über die Seite Krank: eingetragen sind genau die Arbeitstage."""
        self.um(d, 480)
        self.gut("POST", "/api/krank", {"von": d.isoformat(), "bis": MIT_ATTEST[1].isoformat(), "attest": "2027-10-20"})
        neu = [x["iso"] for x in self.gut("GET", "/api/krank/2027")["liste"] if d.isoformat() <= x["iso"] <= MIT_ATTEST[1].isoformat()]
        tage = [x for x in (d + timedelta(days=n) for n in range((MIT_ATTEST[1] - d).days + 1)) if g3.zweit_soll(x) is not None]
        self.assertEqual(sorted(neu), [x.isoformat() for x in tage])
        for x in tage:
            self.soll.setzen(x, [], art="krank_attest")
        self.gelaufen.add("krank_mit_attest")

    def tag_erleben(self, d: date, vorhaben: dict) -> None:
        """Alles, was die Person am Tag d macht."""
        soll = g3.zweit_soll(d)
        if d == START:
            self.stempeln(d, [("dst", 480, 990, 0)])
            self.planen()
        elif d in self.soll.tage:
            pass                                          # geplanter Urlaub oder krank
        elif d in vorhaben:
            self.abwesend(d, vorhaben[d])
        elif d == MIT_ATTEST[0]:
            self.krank_mit_attest(d)
        elif d in KRANK_IM_DIENST and soll is not None:   # zwei Stunden da, dann nach Hause: der Rest bis zum Tagessoll wird aufgefüllt
            self.stempeln(d, [("dst", 480, 600, 0)])
            self.tag_schicken(d, self.soll.eintraege[d], art="krank_dienst")
        elif d in UMSTELLUNG:
            self.umstellungssonntag(d)
        elif d == SILVESTER:
            self.silvester(d)
        elif soll is not None:
            self.arbeiten(d, soll)
        elif g3.zweit_frei(d) and self.z.random() < (0.12 if d.weekday() > 4 else 0.4):
            self.stempeln(d, [("ho", 540, 700, 0)])      # Arbeit am Wochenende oder Feiertag: Freizeitkonto
            self.gelaufen.add("feiertagsarbeit")

    def durchspielen(self, name: str) -> None:
        """Tag für Tag bis zum Ende des Profils, mit Vergleich an jedem Monatsende, nach der rückwirkenden Änderung und am letzten Tag."""
        self.aufbauen(name)
        vorhaben, d = {x: art for art, von, n in ABWESEND for x in werktage(von, n)}, START
        while d <= self.p["bis"]:
            if d.day == 1:
                self.um(d, 200)
                self.prognosen_pruefen()
            for ab, soll, werte in self.p["regeln"]:
                if d == ab - timedelta(days=16):
                    self.regel_aendern(d, ab, soll, werte)
            self.tag_erleben(d, vorhaben)
            if d == date(2027, 8, 6) and GESTRICHEN_AB in self.soll.tage:
                self.streichen(d)
            self.nacharbeiten(d)
            if d == RUECKWIRKEND_AM:
                self.rueckwirkend()
                self.abend_pruefen({2027: range(1, 13), 2028: (1,)})
            elif d == SILVESTER:
                self.abend_pruefen({2027: range(1, 13)})
            elif d in (monatsende(d), self.p["bis"]):
                self.abend_pruefen({d.year: (d.month,)})
            d += timedelta(days=1)
        self.assertLessEqual({"silvester", "rueckwirkend", "zeitumstellung", "geaendert", "geloescht", "rueckgaengig", "gehen_vergessen", "befreit", "prognose_leer",
                              "krank", "krank_mit_attest", "sonderurlaub_tag", "gleittag", "freizeit"} - self.p.get("ohne", set()), self.gelaufen)

    def test_vollzeit(self):
        """Beamte Bayern in Vollzeit bis Januar 2029, mit Kappung, zwei Konten und Kind-krank-Limit."""
        self.durchspielen("Vollzeit")
        self.assertLessEqual({"angespart", "Höchstens 8 Tage „Kind krank“ pro Jahr", "gekappt 2028", "verfall 2027", "gestrichen", "beginn", "null_minuten", "feiertagsarbeit"}, self.gelaufen)

    def test_teilzeit_mit_wechselnden_abschnitten(self):
        """Drei Teilzeit-Abschnitte mit anderen Arbeitstagen und Stunden, am Schalttag 2028 zurück in Vollzeit."""
        self.durchspielen("Teilzeit mit Wechseln")
        self.assertLessEqual({"angespart", "nur an Arbeitstagen", "gestrichen"}, self.gelaufen)

    def test_elternzeit_mit_rueckkehr(self):
        """Elternzeit mit 0 Stunden, danach Elternteilzeit und ab April 2028 Vollzeit, mit eigener Frist und drei Konten."""
        self.durchspielen("Elternzeit mit Rückkehr")
        self.assertLessEqual({"angespart", "In der Elternzeit wird kein Urlaub gebraucht."}, self.gelaufen)

    def test_regelaenderung_ab_datum(self):
        """Wochenstunden, HO-Grenze, Urlaubstage und Pausen ändern sich ab 01.07.2027 und ab 01.01.2028."""
        self.durchspielen("Regeländerung ab Datum")
        self.assertLessEqual({"Kein angesparter Urlaub verfügbar", "Höchstens 10 Tage „Kind krank“ pro Jahr", "gestrichen"}, self.gelaufen)

    def test_abgewiesene_anfragen_aendern_nichts(self):
        """Ohne JSON-Kopf, von einer fremden Seite oder mit unmöglichem Datum ändert sich keine Zahl; die Antwort wiederholt die Eingabe nicht."""
        self.aufbauen("Vollzeit")
        self.stempeln(START, [("dst", 480, 990, 0)])
        tag, kopf_json = {"datum": "2027-01-05", "art": "urlaub"}, {"Content-Type": "application/json"}
        faelle = ((tag, {"Content-Type": "text/plain"}), (tag, {**kopf_json, "Origin": "https://fremd.example"}), (tag, {**kopf_json, "Sec-Fetch-Site": "cross-site"}),
                  ({**tag, "datum": "2027-02-29"}, kopf_json), ({**tag, "datum": "2201-01-01"}, kopf_json), ({**tag, "art": "<b>echo</b>"}, kopf_json))
        for daten, kopf in faelle:
            with self.subTest(daten=daten, kopf=kopf):
                status, r = self.anfrage("PUT", "/api/tag", daten, kopf)
                self.assertIn(status, (400, 403, 415))
                self.assertNotIn("<b>", str(r))
                self.con.close()                          # abgewiesen, bevor der Körper gelesen ist: neue Verbindung
        self.assertEqual(self.gut("GET", "/api/jahr/2027")["gesamt"]["urlaub"], 0)
        self.monat_pruefen(2027, 1)


if __name__ == "__main__":
    unittest.main()
