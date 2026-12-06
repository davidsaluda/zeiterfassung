# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests (Black-Box) zu „Folgejahr zum Jahresende“ und „Fehler Kind krank“ (Entscheidung des Entwicklers vom 24.11.2026), nur aus der
Spezifikation geschrieben, ohne den Code des bauenden Zweigs. Bis die Funktion gebaut ist, dürfen sie rot sein.

Spezifikation kurz:
- planungsjahre(heute): reine Funktion im Kern und gleichlautend in der Oberfläche, Konstante PLAN_VORLAUF_MONAT = 11:
  [J], ab 1. November [J, J+1]. Nicht einstellbar.
- Urlaub-Seite: Karte „Brückentage <J>“ (seit 05.12.2026 nur das gezeigte Jahr; Server: GET /api/urlaub/<J> rechnet Brückentage für jedes J), Leertext ohne festes Jahr;
  Urlaub- und Sondertage-Seite bleiben seit 05.12.2026 im laufenden Jahr; Einstellungen › Arbeitszeit bekommt die Jahr-Leiste mit Hinweis „gilt ab 1.1.<Jahr>“.
- Zu tun im Dezember: „Urlaub <J+1> planen“ mit Link zur Planung, „Nicht mehr zeigen“ möglich (also nicht rot).
- Kind krank: GET /api/urlaub/<J> liefert die Tage je Vorgabe des Jahres (kind_krank_vorgaben, ohne „eigen“); beim Wechsel der Vorgabe folgen
  Zahlenfeld und Satz („… noch nicht gespeichert“).
- Toter Zweig seitePlanung(false) in urlaub.js ist weg.

Uhr: Der echte Tag (24.11.2026) liegt selbst im November-Fenster. Deshalb frieren die Tests „heute“ in anderen Jahren ein (heute_ist), damit
eine Fassung, die die echte Uhr statt des übergebenen Tags nimmt, auffällt."""
import json
import os
import pathlib
import re
import shutil
import subprocess
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import date, timedelta
from importlib import import_module

import server
from daten import konfig
from kern import bericht
from kern import zutun
from tests.test_gegen_resturlaub import heute_ist
from tests.vorlage import SERVER_TAKT, frisch
from tests.webtext import ohne_kommentare as code_ohne_kommentare

# ---------------------------------------------------------------- an den Bau anpassen (Namen, die die Spezifikation nur andeutet)
KERN_MODULE = ("kern.planung", "kern.urlaub", "kern.regeln", "kern.zutun", "kern.bericht", "kern.woche")   # hier wird planungsjahre gesucht
FUNKTION, KONSTANTE = "planungsjahre", "PLAN_VORLAUF_MONAT"
VORGABEN_FELD = "kind_krank_vorgaben"          # Feld in GET /api/urlaub/<J> (Entscheidung nennt es „z. B.“)
PLANEN_TEXT = "Urlaub {j} planen"              # Text des Zu-tun-Eintrags (Entscheidung wörtlich)
JS_AUFRUF = "datum"                            # wie die Oberfläche planungsjahre aufruft: "datum" = Date-Objekt, "iso" = Text JJJJ-MM-TT
WURZEL = pathlib.Path(__file__).resolve().parent.parent
WEB = WURZEL / "app" / "web"
URLAUB_JS = WEB / "seiten" / "urlaub.js"
GRUNDLAGE_JS = WEB / "grundlage.js"
ARBEITSZEIT_JS = WEB / "seiten" / "einstellungen_arbeitszeit.js"
ZUTUN_PY = WURZEL / "app" / "kern" / "zutun.py"
NODE = shutil.which("node")
# --------------------------------------------------------------------------------------------------------------------

ERWARTET_VORLAUF = 11                          # Entscheidung: ab Werk November, nicht einstellbar


def kern_funktion(test: unittest.TestCase, name: str):
    """Sucht name in den Kern-Modulen (KERN_MODULE); fehlt sie, schlägt der Test mit „fehlt noch“ fehl statt die ganze Datei zu brechen."""
    for m in KERN_MODULE:
        try:
            mod = import_module(m)
        except ImportError:
            continue
        if hasattr(mod, name):
            return getattr(mod, name)
    test.fail(f"{name} fehlt noch im Kern ({', '.join(KERN_MODULE)})")


def kern_jahre(test, heute: date) -> list:
    """planungsjahre des Kerns als Liste."""
    return list(kern_funktion(test, FUNKTION)(heute))


def soll_jahre(heute: date) -> list:
    """Von Hand aus der Entscheidung: [J], ab dem 1. November [J, J+1]."""
    return [heute.year] if heute.month < ERWARTET_VORLAUF else [heute.year, heute.year + 1]


def js_dateien() -> list:
    """Alle Skripte der Oberfläche."""
    return sorted(WEB.rglob("*.js"))


def js_definition(name: str):
    """(Datei, Quelltext der Definition) von name in der Oberfläche: „function name(…) {…}“ oder „const name = …;“ (Klammern gezählt); sonst None."""
    muster = re.compile(rf"^(?:async\s+)?(?:function\s+{name}\s*\(|(?:const|let|var)\s+{name}\s*=)", re.M)
    for datei in js_dateien():
        text = datei.read_text(encoding="utf-8")
        m = muster.search(text)
        if not m:
            continue
        tiefe, i, gesehen = 0, m.start(), False
        while i < len(text):
            c = text[i]
            if c in "({[":
                tiefe, gesehen = tiefe + 1, True
            elif c in ")}]":
                tiefe -= 1
            elif (c == "\n" or c == ";") and tiefe == 0 and (gesehen or c == ";"):
                if text[m.start():i].rstrip().endswith(("=>", "=", "?", ":", "&&", "||", ",")):
                    i += 1
                    continue
                return datei, text[m.start():i + 1]
            i += 1
        return datei, text[m.start():]
    return None


def js_jahre(test, tage: list) -> list:
    """planungsjahre der Oberfläche für jeden Tag (node). Datum aus Bestandteilen (Ortszeit 12 Uhr), nicht aus ISO-Text: kein UTC-Versatz."""
    fkt, kon = js_definition(FUNKTION), js_definition(KONSTANTE)
    if not fkt or not kon:
        test.fail(f"{FUNKTION} oder {KONSTANTE} fehlt noch in app/web")
    argument = ("new Date(t[0], t[1] - 1, t[2], 12)" if JS_AUFRUF == "datum"
                else "`${t[0]}-${String(t[1]).padStart(2, '0')}-${String(t[2]).padStart(2, '0')}`")
    skript = (f"{kon[1]}\n{fkt[1]}\nconst tage = {json.dumps([[d.year, d.month, d.day] for d in tage])};\n"
              f"console.log(JSON.stringify(tage.map(t => Array.from({FUNKTION}({argument})))));")
    # Skript per stdin: 2191 Tage sprengen unter Windows die Länge der Befehlszeile (WinError 206).
    lauf = subprocess.run([NODE, "-"], input=skript, capture_output=True, text=True, encoding="utf-8", timeout=60)
    test.assertEqual(lauf.returncode, 0, lauf.stderr)
    return json.loads(lauf.stdout)


def js_konstante(test) -> int:
    """Wert von PLAN_VORLAUF_MONAT in der Oberfläche."""
    kon = js_definition(KONSTANTE)
    if not kon:
        test.fail(f"{KONSTANTE} fehlt noch in app/web")
    m = re.search(rf"{KONSTANTE}\s*=\s*(\d+)", kon[1])
    test.assertIsNotNone(m, kon[1])
    return int(m[1])


class Basis(unittest.TestCase):
    """Regeln ab Werk vor und nach jedem Test."""

    def setUp(self):
        """Setzt die Voreinstellungen vor und nach dem Test zurück."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)


# ======================================================================= planungsjahre (Kern)
class PlanungsjahreKern(Basis):
    """Grenzen von Hand: 31.10. → [J]; 1.11. → [J, J+1]; 31.12. → [J, J+1]; 1.1. → [J] (neues Jahr, Vorlauf beginnt neu)."""

    def test_konstante_november(self):
        self.assertEqual(kern_funktion(self, KONSTANTE), ERWARTET_VORLAUF)

    def test_grenzen_2026(self):
        self.assertEqual(kern_jahre(self, date(2026, 10, 31)), [2026])
        self.assertEqual(kern_jahre(self, date(2026, 11, 1)), [2026, 2027])
        self.assertEqual(kern_jahre(self, date(2026, 12, 31)), [2026, 2027])
        self.assertEqual(kern_jahre(self, date(2027, 1, 1)), [2027])

    def test_schaltjahr_2028(self):
        """29.02.2028 liegt vor dem Vorlauf; 01.11.2028 → [2028, 2029]; 31.12.2028 (Tag 366) noch [2028, 2029]."""
        self.assertEqual(kern_jahre(self, date(2028, 2, 29)), [2028])
        self.assertEqual(kern_jahre(self, date(2028, 11, 1)), [2028, 2029])
        self.assertEqual(kern_jahre(self, date(2028, 12, 31)), [2028, 2029])

    def test_jeder_tag_2026_bis_2031(self):
        d, falsch = date(2026, 1, 1), []
        while d <= date(2031, 12, 31):
            if kern_jahre(self, d) != soll_jahre(d):
                falsch.append(d.isoformat())
            d += timedelta(days=1)
        self.assertEqual(falsch, [])

    def test_rein_ohne_uhr(self):
        """Reine Funktion: der übergebene Tag zählt, nicht die Uhr (eingefroren auf den 15.06.2029)."""
        with heute_ist(date(2029, 6, 15)):
            self.assertEqual(kern_jahre(self, date(2026, 11, 2)), [2026, 2027])
        with heute_ist(date(2029, 11, 15)):
            self.assertEqual(kern_jahre(self, date(2026, 6, 2)), [2026])


# ======================================================================= planungsjahre (Oberfläche, gleichlautend)
@unittest.skipUnless(NODE, "node fehlt")
class PlanungsjahreOberflaeche(Basis):
    """Dieselbe Regel in der Oberfläche: Konstante 11 und jedes Ergebnis 2026 bis 2031 wie im Kern (und wie von Hand)."""

    def test_konstante_gleich(self):
        self.assertEqual(js_konstante(self), ERWARTET_VORLAUF)

    def test_grenzen(self):
        tage = [date(2026, 10, 31), date(2026, 11, 1), date(2026, 12, 31), date(2027, 1, 1), date(2028, 2, 29), date(2028, 11, 1)]
        self.assertEqual(js_jahre(self, tage), [[2026], [2026, 2027], [2026, 2027], [2027], [2028], [2028, 2029]])

    def test_gleich_wie_kern_jeden_tag(self):
        tage = [date(2026, 1, 1) + timedelta(days=i) for i in range((date(2031, 12, 31) - date(2026, 1, 1)).days + 1)]
        self.assertEqual(js_jahre(self, tage), [kern_jahre(self, d) for d in tage])

    def test_nur_eine_definition(self):
        """Gleichlautend heißt: eine Definition in der Oberfläche, keine zweite Fassung je Seite."""
        n = sum(len(re.findall(rf"(?:function\s+{FUNKTION}\s*\(|(?:const|let|var)\s+{FUNKTION}\s*=)", f.read_text(encoding="utf-8")))
                for f in js_dateien())
        self.assertEqual(n, 1)


# ======================================================================= Server: Brückentage im Folgejahr
class MitServer(Basis):
    """Eigener Dienst je Test (vor dem Einfrieren gestartet, damit alle Module geladen sind; heute_ist patcht auch für den Dienst-Faden)."""

    def setUp(self):
        """Startet einen Server mit leerer Datenbank auf einem freien Port und stoppt ihn nach dem Test."""
        super().setUp()
        self.httpd, self.db = server.erstellen(tempfile.mkdtemp(), 0)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)

    def js(self, methode: str, pfad: str, daten=None) -> tuple:
        """(Status, JSON) einer Anfrage an den Dienst."""
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{pfad}", method=methode,
                                     data=json.dumps(daten).encode() if daten is not None else None,
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def urlaub(self, jahr: int, heute: date) -> dict:
        """GET /api/urlaub/<jahr> am eingefrorenen Tag heute."""
        with heute_ist(heute):
            s, r = self.js("GET", f"/api/urlaub/{jahr}")
        self.assertEqual(s, 200, r)
        return r


class BrueckentageFolgejahr(MitServer):
    """Anker von Hand, unabhängig von der Feiertagsrechnung der App: Ostern 2027 = 28.03., 2029 = 01.04. (Gauß/Ostertabelle).
    Christi Himmelfahrt = Ostern + 39 Tage = Do 06.05.2027 bzw. Do 10.05.2029 → Brückentag Fr 07.05.2027 / Fr 11.05.2029:
    1 Urlaubstag, frei Do bis So = 4 Tage."""

    def tage(self, r: dict) -> list:
        """Alle vorgeschlagenen Urlaubstage."""
        return [d for b in r["brueckentage"] for d in b["urlaub"]]

    def test_uhr_reicht_bis_zum_dienst(self):
        """Selbstprüfung der Uhr: Am 15.06.2029 nennt /api/urlaub/2029 keinen Tag vor heute (11.05. ist vorbei), am 01.01.2029 schon."""
        self.assertNotIn("2029-05-11", self.tage(self.urlaub(2029, date(2029, 6, 15))))
        self.assertIn("2029-05-11", self.tage(self.urlaub(2029, date(2029, 1, 1))))
        self.assertTrue(all(d >= "2029-06-15" for d in self.tage(self.urlaub(2029, date(2029, 6, 15)))))

    def test_folgejahr_ab_november(self):
        r = self.urlaub(2029, date(2028, 11, 15))
        self.assertIn("2029-05-11", self.tage(r))
        b = next(b for b in r["brueckentage"] if b["urlaub"] == ["2029-05-11"])
        self.assertEqual((b["von"], b["bis"], b["tage"], b["frei"]), ("2029-05-10", "2029-05-13", 1, 4))
        self.assertTrue(all(d.startswith("2029-") for d in self.tage(r)))

    def test_folgejahr_2027_ab_1_november_2026(self):
        r = self.urlaub(2027, date(2026, 11, 1))
        self.assertIn("2027-05-07", self.tage(r))
        self.assertTrue(all(d.startswith("2027-") for d in self.tage(r)))

    def test_folgejahr_unabhaengig_vom_tag_im_vorjahr(self):
        """Ganzes Folgejahr liegt nach heute: am 15.11. dieselben Vorschläge wie am 01.01. des Folgejahrs."""
        self.assertEqual(self.urlaub(2029, date(2028, 11, 15))["brueckentage"], self.urlaub(2029, date(2029, 1, 1))["brueckentage"])

    def test_laufendes_jahr_nur_rest(self):
        """Karte „Brückentage 2028“ am 15.11.2028: nur Tage ab heute (der Rest), alle in 2028."""
        r = self.urlaub(2028, date(2028, 11, 15))
        self.assertTrue(all(d.startswith("2028-") and d >= "2028-11-15" for d in self.tage(r)))
        self.assertNotIn("2028-05-26", self.tage(r))           # Fr nach Himmelfahrt (Ostern 16.04.2028 + 39 = Do 25.05.) ist vorbei


# ======================================================================= Kind krank: Vorgaben je Jahr
class KindKrankVorgaben(MitServer):
    """Werte von Hand aus der Quelle in konfig (§ 45 SGB V; UrlMV Bayern): gesetzlich 2024–2026 15, sonst 10; Beamte Bayern 2024–2026 12, sonst 8.
    „eigen“ hat keine Vorgabe (die Zahl gilt), steht also nicht in der Liste."""

    def vorgaben(self, jahr: int, heute: date = date(2026, 6, 15)) -> dict:
        """Feld VORGABEN_FELD aus GET /api/urlaub/<jahr>."""
        r = self.urlaub(jahr, heute)
        if VORGABEN_FELD not in r:
            self.fail(f"{VORGABEN_FELD} fehlt noch in GET /api/urlaub/<J>")
        return r[VORGABEN_FELD]

    def test_2026(self):
        self.assertEqual(self.vorgaben(2026), {"gesetzlich": 15, "beamte_by": 12})

    def test_2027_nach_der_befristung(self):
        self.assertEqual(self.vorgaben(2027), {"gesetzlich": 10, "beamte_by": 8})

    def test_schaltjahr_2028_und_2031(self):
        self.assertEqual([self.vorgaben(j) for j in (2028, 2031)], [{"gesetzlich": 10, "beamte_by": 8}] * 2)

    def test_folgejahr_im_november_nach_dem_jahr_nicht_nach_heute(self):
        """Am 15.11.2026 gilt für 2027 schon die Grundregel; die Liste folgt dem Jahr in der Adresse, nicht dem heutigen Tag."""
        self.assertEqual(self.vorgaben(2027, date(2026, 11, 15)), {"gesetzlich": 10, "beamte_by": 8})
        self.assertEqual(self.vorgaben(2026, date(2026, 11, 15)), {"gesetzlich": 15, "beamte_by": 12})

    def test_alle_dienste_ausser_eigen(self):
        self.assertEqual(set(self.vorgaben(2026)), set(konfig.KIND_KRANK_DIENSTE) - {konfig.KIND_KRANK_EIGEN})

    def test_eigen_gilt_die_zahl_vorgaben_bleiben(self):
        with heute_ist(date(2026, 6, 15)):
            s, r = self.js("PUT", "/api/konfig", {"modus": "rueckwirkend", "werte": {"kind_krank_dienst": "eigen", "kind_krank_max": 20}})
        self.assertEqual(s, 200, r)
        for j in (2026, 2027):
            r = self.urlaub(j, date(2026, 6, 15))
            self.assertEqual((r["kind_krank_dienst"], r["kind_krank_max"]), ("eigen", 20))
        self.assertEqual(self.vorgaben(2026), {"gesetzlich": 15, "beamte_by": 12})

    def test_beamte_limit_je_jahr(self):
        with heute_ist(date(2026, 6, 15)):
            s, r = self.js("PUT", "/api/konfig", {"modus": "rueckwirkend", "werte": {"kind_krank_dienst": "beamte_by"}})
        self.assertEqual(s, 200, r)
        self.assertEqual([self.urlaub(j, date(2026, 6, 15))["kind_krank_max"] for j in (2026, 2027)], [12, 8])


# ======================================================================= Versionslogik: ab 1.1. Folgejahr gespeichert
class FolgejahrSpeichern(MitServer):
    """Wie die Seite (kindKrankSpeichern, dienstverhaeltnisSpeichern): PUT /api/konfig mit ab_datum_folgend ab dem 1.1. des gewählten Jahres.
    Am 15.11.2026 für 2027 gespeichert, darf 2026 nichts ändern; eine spätere Version (01.06.2027, Wochenstunden 30) übernimmt die Wahl
    und behält ihre eigenen Wochenstunden. Eine Version vom 01.12.2026 (vor dem 1.1.) bleibt unberührt."""

    HEUTE = date(2026, 11, 15)

    def setUp(self):
        """Setzt 39 Wochenstunden ab 01.12.2026 und 30 ab 01.06.2027."""
        super().setUp()
        with heute_ist(self.HEUTE):
            konfig.aendern({"wochenstunden": 39}, "ab_datum", "2026-12-01")
            konfig.aendern({"wochenstunden": 30}, "ab_datum", "2027-06-01")

    def speichern(self, werte: dict) -> None:
        """Speichert ab dem 01.01.2027 für alle folgenden Versionen."""
        with heute_ist(self.HEUTE):
            s, r = self.js("PUT", "/api/konfig", {"modus": "ab_datum_folgend", "ab": "2027-01-01", "werte": werte})
        self.assertEqual(s, 200, r)

    def regel(self, tag: date, name: str):
        """Wert der Regel am Tag."""
        with heute_ist(self.HEUTE):
            return konfig.fuer(tag)[name]

    def test_kind_krank_folgejahr(self):
        self.speichern({"kind_krank_dienst": "beamte_by", "kind_krank_max": 15})
        self.assertEqual([self.regel(date(2026, 12, 31), "kind_krank_dienst"), self.regel(date(2027, 1, 1), "kind_krank_dienst"),
                          self.regel(date(2027, 6, 1), "kind_krank_dienst")], ["gesetzlich", "beamte_by", "beamte_by"])
        a, b = self.urlaub(2026, self.HEUTE), self.urlaub(2027, self.HEUTE)
        self.assertEqual([(a["kind_krank_dienst"], a["kind_krank_max"]), (b["kind_krank_dienst"], b["kind_krank_max"])],
                         [("gesetzlich", 15), ("beamte_by", 8)])

    def test_dienstverhaeltnis_folgejahr(self):
        self.speichern({"dienstverhaeltnis": "beamte_by"})
        self.assertEqual([self.regel(date(2026, 12, 1), "dienstverhaeltnis"), self.regel(date(2027, 1, 1), "dienstverhaeltnis"),
                          self.regel(date(2027, 6, 1), "dienstverhaeltnis")], ["angestellt", "beamte_by", "beamte_by"])
        self.assertEqual([self.urlaub(j, self.HEUTE)["dienstverhaeltnis"] for j in (2026, 2027)], ["angestellt", "beamte_by"])

    def test_spaetere_version_behaelt_eigene_werte(self):
        self.speichern({"kind_krank_dienst": "beamte_by", "kind_krank_max": 15})
        self.assertEqual([self.regel(date(2026, 12, 1), "wochenstunden"), self.regel(date(2027, 1, 1), "wochenstunden"),
                          self.regel(date(2027, 6, 1), "wochenstunden")], [39, 39, 30])

    def test_heute_unveraendert(self):
        with heute_ist(self.HEUTE):
            vorher = dict(konfig.fuer(self.HEUTE))
        self.speichern({"kind_krank_dienst": "beamte_by", "dienstverhaeltnis": "beamte_by", "kind_krank_max": 15})
        with heute_ist(self.HEUTE):
            self.assertEqual(konfig.fuer(self.HEUTE), vorher)


# ======================================================================= Zu tun: „Urlaub <J+1> planen“ im Dezember
class ZutunUrlaubPlanen(Basis):
    """Nur im Dezember (30.11. nein, 01.12. ja, 31.12. ja, 01.01. nein); nicht rot, damit „Nicht mehr zeigen“ angeboten wird (start.js);
    die Kennung trägt das Jahr, sonst blendete ein „Nicht mehr zeigen“ von 2026 den Eintrag 2027 für immer aus."""

    def setUp(self):
        """Legt eine frische Datenbank mit einem Büro-Tag an, damit sie nicht leer ist."""
        super().setUp()
        self.db = frisch()
        self.db.tag_setzen(date(2026, 6, 1), 0, 480, "", "")         # ein Eintrag: keine leere Datenbank

    def planen(self, heute: date) -> list:
        """Einträge, deren Text „Urlaub <J+1> planen“ nennt (J = Jahr von heute)."""
        with heute_ist(heute) as h:
            r = zutun.eintraege(self.db, h, {})
        return [e for e in r if PLANEN_TEXT.format(j=heute.year + 1) in e["text"]]

    def test_nur_im_dezember(self):
        self.assertEqual([len(self.planen(d)) for d in (date(2026, 11, 30), date(2026, 12, 1), date(2026, 12, 31), date(2027, 1, 1))], [0, 1, 1, 0])

    def test_nicht_schon_im_november(self):
        """Der Vorlauf der Seiten (1.11.) gilt nicht für den Hinweis: erst ab Dezember."""
        self.assertEqual(self.planen(date(2028, 11, 1)), [])

    def test_form_link_zur_planung_nicht_rot(self):
        e = self.planen(date(2028, 12, 10))
        self.assertEqual(len(e), 1)
        e = e[0]
        self.assertEqual(set(e), {"id", "stufe", "text", "knopf", "ziel"})
        self.assertIn(e["stufe"], ("gelb", "info"))
        self.assertRegex(e["ziel"], r"^#/[\w/-]*$")                    # ZUTUN_ZIEL in grundlage.js, sonst zeigt die Karte keinen Knopf
        self.assertTrue(e["ziel"].startswith("#/urlaub"), e["ziel"])
        self.assertIn("planung", e["ziel"])

    def test_kennung_je_jahr(self):
        a, b = self.planen(date(2026, 12, 5)), self.planen(date(2027, 12, 5))
        self.assertEqual((len(a), len(b)), (1, 1))
        self.assertNotEqual(a[0]["id"], b[0]["id"])
        self.assertIn("2027", a[0]["id"])
        self.assertIn("2028", b[0]["id"])

    def test_schaltjahr_31_12_2028(self):
        self.assertEqual(len(self.planen(date(2028, 12, 31))), 1)

    def test_modul_urlaub_aus(self):
        konfig.aendern({"module_aus": ["urlaub"]}, "rueckwirkend")
        self.assertEqual(self.planen(date(2026, 12, 10)), [])

    def test_modul_planung_aus(self):
        """Annahme (nicht in der Entscheidung): ohne Modul „planung“ führt der Link ins Leere, also kein Eintrag."""
        konfig.aendern({"module_aus": ["planung"]}, "rueckwirkend")
        self.assertEqual(self.planen(date(2026, 12, 10)), [])


# ======================================================================= Oberfläche: Struktur und Texte
class OberflaecheStruktur(unittest.TestCase):
    """Struktur-/Texttests wie in tests/ üblich (die Klick-Zustände gehören der Design-Prüfung)."""

    def lesen(self, pfad: pathlib.Path) -> str:
        """Quelltext einer Datei."""
        return pfad.read_text(encoding="utf-8")

    def test_alle_stellen_nutzen_planungsjahre(self):
        """Startjahr und Jahr-Leiste rechnen mit planungsjahre; die Brückentage zeigen seit 05.12.2026 nur das gezeigte Jahr (urlaub.js nicht mehr)."""
        for pfad in (GRUNDLAGE_JS, ARBEITSZEIT_JS):
            with self.subTest(datei=pfad.name):
                self.assertIn(f"{FUNKTION}(", code_ohne_kommentare(self.lesen(pfad)))

    def test_zutun_ohne_feste_jahreszahl(self):
        """Der Eintrag im Dezember rechnet sein Jahr: keine Jahreszahl 20xx als Text im Code von zutun.py (außer Kommentaren und Docstrings)."""
        code = "\n".join(z.split("#")[0] for z in self.lesen(ZUTUN_PY).splitlines()[1:])
        self.assertNotRegex(re.sub(r'"""[\s\S]*?"""', "", code), r'["\'][^"\'\n]*\b20\d\d\b[^"\'\n]*["\']')

    def test_kein_festes_jahr_in_den_seiten(self):
        """Keine feste Jahreszahl an den neuen Stellen (Karten, Leertext, Hinweis, Vergleich mit einem Jahr); Stand-Texte mit Datum dürfen bleiben."""
        muster = r"(Brückentage( mehr in)?|[Gg]ilt( ab 1\.1\.)?|planen) 20\d\d|(jahr|getFullYear\(\))\s*[<>=!]=*\s*20\d\d"
        for pfad in (URLAUB_JS, ARBEITSZEIT_JS, GRUNDLAGE_JS):
            with self.subTest(datei=pfad.name):
                self.assertNotRegex(code_ohne_kommentare(self.lesen(pfad)), muster)

    def test_brueckenkarte_und_leertext_mit_jahr_der_karte(self):
        """Überschrift und Leertext nennen das Jahr der Karte, nicht das gewählte Jahr der Seite: „Brückentage ${jahr}“ allein reicht nicht mehr."""
        code = code_ohne_kommentare(self.lesen(URLAUB_JS))
        self.assertIn("Brückentage ", code)
        self.assertNotIn("Keine Brückentage mehr in ${jahr}", code)
        self.assertNotIn("<h2>Brückentage ${jahr}</h2>", code)

    def test_toter_zweig_seite_planung_weg(self):
        code = code_ohne_kommentare(self.lesen(URLAUB_JS))
        self.assertNotIn("seitePlanung(false)", code)
        self.assertNotIn("eingebettet", code)

    def test_jahr_leiste_auf_arbeitszeit(self):
        """grundlage.js blendete die Jahr-Leiste außer auf JAHRESSEITEN aus; jetzt auch auf Einstellungen › Arbeitszeit."""
        code = code_ohne_kommentare(self.lesen(GRUNDLAGE_JS))
        zeile = next((z for z in code.splitlines() if '.jahr").style.display' in z or ".jahr').style.display" in z), "")
        self.assertIn("arbeitszeit", zeile + code[code.find("JAHRESSEITEN"):code.find("JAHRESSEITEN") + 400])

    def test_hinweis_gilt_ab_1_1(self):
        self.assertIn("gilt ab 1.1.", code_ohne_kommentare(self.lesen(ARBEITSZEIT_JS)))

    def test_kind_krank_wechsel_hat_handler(self):
        code = code_ohne_kommentare(self.lesen(ARBEITSZEIT_JS))
        self.assertRegex(code, r'"kk-dienst"\s*:\s*\[\s*"change"')
        self.assertIn(VORGABEN_FELD, code)
        self.assertIn("noch nicht gespeichert", code)

    def test_zahl_eintippen_waehlt_weiter_eigen(self):
        code = code_ohne_kommentare(self.lesen(ARBEITSZEIT_JS))
        self.assertRegex(code, r'"kk-max"\s*:\s*\[\s*"input"')
        self.assertIn('"eigen"', code)


if __name__ == "__main__":
    unittest.main()
