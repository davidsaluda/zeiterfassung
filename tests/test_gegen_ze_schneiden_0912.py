# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests „Code schneiden“ (Plan T14, Ablauf 26): sync._synchronisieren, konfig.pruefen und desktop.lauf werden in kleine Funktionen
geteilt, ohne jede Änderung des Verhaltens. Die Klassen ohne „Struktur“ im Namen halten das heutige Verhalten an den Einstiegen fest
(Charakterisierung, auf der Basis grün, nach dem Schnitt grün). Nur die Klasse Struktur prüft den Schnitt selbst und ist rot, bis er da ist.
Alle Daten sind erfunden, die Passwörter stehen nur für diese Tests hier."""
import ast
import errno
import http.client
import json
import os
import socket
import sys
import tempfile
import threading
import unittest
from datetime import date, datetime
from unittest import mock

from daten import konfig, sicherung, sync
from daten.db import Db
from kern.regeln import Abschnitt
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests import vorlage  # noqa: E402
from tests.speicherziel import TestZiel  # noqa: E402

APP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app")
PASSWORT = "schnitt-passwort-2032"
ANDERES_PASSWORT = "anderes-passwort-2032"
JETZT = datetime(2033, 1, 2, 9, 30)
SILVESTER, NEUJAHR, SCHALTTAG = date(2032, 12, 31), date(2033, 1, 1), date(2032, 2, 29)
ERGEBNIS_FELDER = {"zeit", "ok", "fehler", "geraete", "uebernommen", "gesperrt", "uebersprungen", sync.STAND}
WARTEN = 20                                                                      # Sekunden höchstens je Faden und Start im Test


# ---------------------------------------------------------------- konfig.pruefen

# Grenzen der ganzzahligen Regeln mit dem Text der Meldung, von Hand aus dem heutigen Stand abgeschrieben (nicht aus konfig.GRENZEN gelesen:
# genau diese Tabelle soll der Schnitt umbauen, der Test muss unabhängig davon bleiben).
GANZZAHL_GRENZEN = {
    "urlaub_tage": (0, 60, "Urlaubstage pro Jahr: zwischen 0 und 60"),
    "gleittage_max": (0, 60, "Gleittage pro Jahr: zwischen 0 und 60"),
    "familientage_max": (0, 30, "Familientage pro Jahr: zwischen 0 und 30"),
    "ho_grenze": (1, 100, "HO-Grenze (% der Gesamtzeit): zwischen 1 und 100"),
    "zutun_sicherung_tage": (0, 365, "Erinnerung an Sicherung nach … Tagen: zwischen 0 und 365"),
    "zutun_saldo_grenze": (0, 999, "Hinweis ab Plus (Stunden): zwischen 0 und 999"),
    "zutun_saldo_minus": (0, 999, "Hinweis ab Minus (Stunden): zwischen 0 und 999"),
    "kind_krank_max": (0, 70, "Kind krank (Tage pro Jahr): zwischen 0 und 70"),
    "zusatzurlaub_tage": (0, 30, "Zusatzurlaub (Tage pro Jahr): zwischen 0 und 30"),
    "kappung_grenze_min": (0, 59_999, "Grenze (Stunden): zwischen 0 und 999:59"),
    "kappung_ab_jahr": (1970, 2200, "Erste Kappung im Jahr: zwischen 1970 und 2200"),
    "tagesgrenze_min": (1, 1440, "Tagesgrenze (Stunden netto): zwischen 0:01 und 24:00"),
}
# Schalter (ja/nein): gespeichert überspringt nur ein Teil davon still, die anderen werfen auch aus der Datenbank
SCHALTER_UEBERSPRINGEN = ("resturlaub_ansparen", "stempel_mitternacht", "regelzeit_an", "tagesgrenze_an", "gehen_hinweis_regelzeit")
SCHALTER_WERFEN = {"heiligabend_frei": "24.12. (Heiligabend) ist frei: ja oder nein",
                   "silvester_frei": "31.12. (Silvester) ist frei: ja oder nein",
                   "himmelfahrt_frei": "15.8. (Mariä Himmelfahrt) ist Feiertag: ja oder nein",
                   "elternzeit_kuerzen": "Urlaub bei Elternzeit kürzen (§ 17 BEEG): ja oder nein"}
# Auswahlfelder, die gespeichert einen unbekannten Wert (neuere Version) überspringen, live mit genau diesem Text abweisen
AUSWAHL_UEBERSPRINGEN = {
    "zeitformat": "Zeitformat: Stunden und Minuten oder Dezimalzahl",
    "kind_krank_dienst": "Kind krank: Dienstverhältnis ",
    "zusatzurlaub_art": "Zusatzurlaub: Keiner, Schwerbehinderung, Eigener Wert",
    "dienstverhaeltnis": "Dienstverhältnis unbekannt",
    "gleitzeit_kappung": "Kappung der Gleitzeit: nach Dienstverhältnis, an, aus",
}


class KonfigGanzeZahlen(unittest.TestCase):
    """Ganzzahlige Regeln: Grenzen einschließlich, Text der Meldung, Umwandlung aus Text und Kommazahl, auch gespeichert keine Ausnahme."""

    def test_grenzen_einschliesslich_und_meldung(self):
        for k, (von, bis, text) in GANZZAHL_GRENZEN.items():
            for gespeichert in (False, True):
                with self.subTest(k=k, gespeichert=gespeichert):
                    self.assertEqual(konfig.pruefen({k: von}, gespeichert), {k: von})
                    self.assertEqual(konfig.pruefen({k: bis}, gespeichert), {k: bis})
                    for falsch in (von - 1, bis + 1):
                        with self.assertRaises(konfig.KonfigFehler) as f:
                            konfig.pruefen({k: falsch}, gespeichert)
                        self.assertEqual(str(f.exception), text)

    def test_keine_zahl_meldet_ganze_zahl(self):
        for falsch in ("abc", None, [3], float("inf"), 1e400, ""):
            for gespeichert in (False, True):
                with self.subTest(falsch=falsch, gespeichert=gespeichert), self.assertRaises(konfig.KonfigFehler) as f:
                    konfig.pruefen({"urlaub_tage": falsch}, gespeichert)
                self.assertEqual(str(f.exception), "Urlaubstage pro Jahr: ganze Zahl")

    def test_umwandlung_wie_int(self):
        """Text wird Zahl, eine Kommazahl und ein Wahrheitswert werden abgelehnt statt still abgeschnitten (Dauer-Debug 21.12.2026, wie routen/eingabe)."""
        self.assertEqual(konfig.pruefen({"urlaub_tage": "28"}), {"urlaub_tage": 28})
        self.assertEqual(konfig.pruefen({"urlaub_tage": 30.0}), {"urlaub_tage": 30})
        with self.assertRaises(konfig.KonfigFehler):
            konfig.pruefen({"urlaub_tage": 29.9})
        with self.assertRaises(konfig.KonfigFehler):                                           # ein Wahrheitswert ist keine Zahl (Dauer-Debug 21.12.2026)
            konfig.pruefen({"ho_grenze": True})
        self.assertEqual(konfig.pruefen({"kappung_grenze_min": 0}), {"kappung_grenze_min": 0})   # 0 Minuten ist erlaubt
        with self.assertRaises(konfig.KonfigFehler):
            konfig.pruefen({"tagesgrenze_min": 0})                                             # 0 Minuten Tagesgrenze nicht


class KonfigSchalter(unittest.TestCase):
    """Schalter: nur echte Wahrheitswerte; gespeichert überspringt nur die neueren Schalter, die älteren werfen weiter."""

    def test_wahrheitswerte_gehen_durch(self):
        for k in (*SCHALTER_UEBERSPRINGEN, *SCHALTER_WERFEN):
            for w in (True, False):
                with self.subTest(k=k, w=w):
                    self.assertEqual(konfig.pruefen({k: w}), {k: w})

    def test_live_wirft_jeder_schalter(self):
        for k in (*SCHALTER_UEBERSPRINGEN, *SCHALTER_WERFEN):
            for falsch in (1, 0, "ja", None):
                with self.subTest(k=k, falsch=falsch), self.assertRaises(konfig.KonfigFehler) as f:
                    konfig.pruefen({k: falsch})
                self.assertTrue(str(f.exception).endswith(": ja oder nein"))

    def test_gespeichert_ueberspringt_nur_die_neueren(self):
        for k in SCHALTER_UEBERSPRINGEN:
            with self.subTest(k=k):
                self.assertEqual(konfig.pruefen({k: "ja", "urlaub_tage": 30}, gespeichert=True), {"urlaub_tage": 30})
        for k, text in SCHALTER_WERFEN.items():
            with self.subTest(k=k), self.assertRaises(konfig.KonfigFehler) as f:
                konfig.pruefen({k: "ja"}, gespeichert=True)
            self.assertEqual(str(f.exception), text)

    def test_saldo_kennung_nur_true(self):
        k = konfig.SALDO_NULL_AUS
        self.assertEqual(konfig.pruefen({k: True}), {k: True})
        for falsch in (False, 1, "true"):
            with self.subTest(falsch=falsch):
                with self.assertRaises(konfig.KonfigFehler) as f:
                    konfig.pruefen({k: falsch})
                self.assertEqual(str(f.exception), "Hinweis-Grenzen: Kennung ungültig")
                self.assertEqual(konfig.pruefen({k: falsch}, gespeichert=True), {})


class KonfigAuswahl(unittest.TestCase):
    """Auswahlfelder: bekannter Wert geht durch; unbekannter wirft live, gespeichert teils übersprungen, Bundesland und HO-Modus immer Fehler."""

    def test_bundesland_und_homeoffice_werfen_immer(self):
        for gespeichert in (False, True):
            with self.subTest(gespeichert=gespeichert):
                for falsch in ("XX", ["BY"], None):
                    with self.assertRaises(konfig.KonfigFehler) as f:
                        konfig.pruefen({"bundesland": falsch}, gespeichert)
                    self.assertEqual(str(f.exception), "Bundesland unbekannt")
                    with self.assertRaises(konfig.KonfigFehler) as f:
                        konfig.pruefen({"ho_modus": falsch}, gespeichert)
                    self.assertEqual(str(f.exception), "Homeoffice: mit Grenze, ohne Grenze, kein Homeoffice oder nur Homeoffice")
        self.assertEqual(konfig.pruefen({"bundesland": "BE", "ho_modus": "nur"}), {"bundesland": "BE", "ho_modus": "nur"})

    def test_unbekannte_auswahl_live_fehler_gespeichert_uebersprungen(self):
        for k, text in AUSWAHL_UEBERSPRINGEN.items():
            with self.subTest(k=k):
                with self.assertRaises(konfig.KonfigFehler) as f:
                    konfig.pruefen({k: "gibt-es-nicht"})
                self.assertTrue(str(f.exception).startswith(text), str(f.exception))
                self.assertEqual(konfig.pruefen({k: "gibt-es-nicht"}, gespeichert=True), {})
                self.assertEqual(konfig.pruefen({k: ["x"]}, gespeichert=True), {})            # Liste aus einer Datei: kein TypeError

    def test_gleitzeit_kappung_schalter_wird_text(self):
        self.assertEqual(konfig.pruefen({"gleitzeit_kappung": True}), {"gleitzeit_kappung": "an"})
        self.assertEqual(konfig.pruefen({"gleitzeit_kappung": False}), {"gleitzeit_kappung": "aus"})
        self.assertEqual(konfig.pruefen({"gleitzeit_kappung": "dienst"}), {"gleitzeit_kappung": "dienst"})


class KonfigListenUndTage(unittest.TestCase):
    """Module, Arbeitstage, Fristen (Schaltjahr), Pausen, Regelzeit, Feiertage: Normalisierung und Fehler wie heute."""

    def test_module_in_fester_reihenfolge_ohne_entfallene(self):
        ordnung = list(konfig.MODULE)
        zwei = [ordnung[5], ordnung[1]]
        self.assertEqual(konfig.pruefen({"module_aus": zwei + ["ex_text"]}), {"module_aus": [ordnung[1], ordnung[5]]})
        self.assertEqual(konfig.pruefen({"module_aus": []}), {"module_aus": []})

    def test_module_unbekannt(self):
        for falsch in (["gibt-es-nicht"], [["monat"]], "monat", None):
            with self.subTest(falsch=falsch), self.assertRaises(konfig.KonfigFehler) as f:
                konfig.pruefen({"module_aus": falsch})
            self.assertEqual(str(f.exception), "Module: unbekannter Name")
        self.assertEqual(konfig.pruefen({"module_aus": ["jahr", "neu-2099", 7, "monat"]}, gespeichert=True), {"module_aus": ["monat", "jahr"]})
        self.assertEqual(konfig.pruefen({"module_aus": "monat"}, gespeichert=True), {"module_aus": []})

    def test_arbeitstage_sortiert_und_fehler_auch_gespeichert(self):
        self.assertEqual(konfig.pruefen({"arbeitstage": "Fr,Mo"}), {"arbeitstage": "Mo,Fr"})          # Teilzeit an zwei Tagen
        for falsch in ("", "Sa", "So,Mo"):
            for gespeichert in (False, True):
                with self.subTest(falsch=falsch, gespeichert=gespeichert), self.assertRaises(konfig.KonfigFehler) as f:
                    konfig.pruefen({"arbeitstage": falsch}, gespeichert)
                self.assertEqual(str(f.exception), "Arbeitstage: Montag bis Freitag, mindestens einer")

    def test_resturlaub_frist_ohne_schalttag(self):
        self.assertEqual(konfig.pruefen({"resturlaub_frist": "12-31"}), {"resturlaub_frist": "12-31"})   # Jahreswechsel
        for falsch in ("02-29", "13-01", "02-30", "3-31", 331):
            with self.subTest(falsch=falsch):
                with self.assertRaises(konfig.KonfigFehler) as f:
                    konfig.pruefen({"resturlaub_frist": falsch})
                self.assertEqual(str(f.exception), "Frist für den Resturlaub: Tag und Monat (TT.MM.), nicht der 29.02.")
                self.assertEqual(konfig.pruefen({"resturlaub_frist": falsch}, gespeichert=True), {})

    def test_kappung_stichtag_mit_schalttag(self):
        """Anders als die Frist des Resturlaubs ist der Stichtag am 29.02. erlaubt (Prüfjahr ist ein Schaltjahr)."""
        self.assertEqual(konfig.pruefen({"kappung_stichtag": "02-29"}), {"kappung_stichtag": "02-29"})
        with self.assertRaises(konfig.KonfigFehler) as f:
            konfig.pruefen({"kappung_stichtag": "02-30"})
        self.assertEqual(str(f.exception), "Kappung der Gleitzeit: Stichtag als Tag und Monat")
        self.assertEqual(konfig.pruefen({"kappung_stichtag": "02-30"}, gespeichert=True), {})

    def test_wochenstunden_und_fasching(self):
        self.assertEqual(konfig.pruefen({"wochenstunden": "38,5"}), {"wochenstunden": 38.5})           # Teilzeit mit Komma
        self.assertEqual(konfig.pruefen({"wochenstunden": 1}), {"wochenstunden": 1.0})
        self.assertEqual(konfig.pruefen({"wochenstunden": 60}), {"wochenstunden": 60.0})
        self.assertEqual(konfig.pruefen({"wochenstunden": 19.999}), {"wochenstunden": 20.0})          # auf zwei Stellen gerundet
        for falsch in (0, 0.99, 60.01, "1e400"):
            for gespeichert in (False, True):
                with self.subTest(falsch=falsch, gespeichert=gespeichert), self.assertRaises(konfig.KonfigFehler) as f:
                    konfig.pruefen({"wochenstunden": falsch}, gespeichert)
                self.assertEqual(str(f.exception), "Wochenstunden: zwischen 1 und 60")
        with self.assertRaises(konfig.KonfigFehler) as f:
            konfig.pruefen({"wochenstunden": "vierzig"})
        self.assertEqual(str(f.exception), "Wochenstunden: Zahl")
        for leer in (None, "", 0, 0.0):                                               # 0 Stunden: kein verkürzter Faschingsdienstag
            with self.subTest(leer=leer):
                self.assertEqual(konfig.pruefen({"fasching_std": leer}), {"fasching_std": None})
        self.assertEqual(konfig.pruefen({"fasching_std": "12"}), {"fasching_std": 12.0})
        for falsch in (-1, 12.01):
            with self.subTest(falsch=falsch), self.assertRaises(konfig.KonfigFehler) as f:
                konfig.pruefen({"fasching_std": falsch})
            self.assertEqual(str(f.exception), "Faschingsdienstag: zwischen 0 und 12 Stunden")

    def test_pausen_regelzeit_feiertage(self):
        self.assertEqual(konfig.pruefen({"pausen": [["06:00", "00:30"], [540, 45]]}), {"pausen": [[360, 30], [540, 45]]})
        self.assertEqual(konfig.pruefen({"pausen": []}), {"pausen": []})
        for gespeichert in (False, True):                                             # Pausen werfen auch gespeichert
            with self.subTest(gespeichert=gespeichert), self.assertRaises(konfig.KonfigFehler):
                konfig.pruefen({"pausen": [[540, 45], [360, 30]]}, gespeichert)
        self.assertEqual(konfig.pruefen({"regelzeit": ["00:00", "24:00"]}), {"regelzeit": [0, 1440]})   # ganzer Tag bis Mitternacht
        with self.assertRaises(konfig.KonfigFehler) as f:
            konfig.pruefen({"regelzeit": [1200, 360]})
        self.assertEqual(str(f.exception), konfig.REGELZEIT_FEHLER)
        self.assertEqual(konfig.pruefen({"regelzeit": [1200, 360]}, gespeichert=True), {})
        self.assertEqual(konfig.pruefen({"feiertage_eigen": [["12-31", "Silvester"], ["02-29", "Schalttag"]]}),
                         {"feiertage_eigen": [["02-29", "Schalttag"], ["12-31", "Silvester"]]})
        self.assertEqual(konfig.pruefen({"feiertage_aus": ["2. Weihnachtstag", "Neujahr"]}), {"feiertage_aus": ["Neujahr", "2. Weihnachtstag"]})
        with self.assertRaises(konfig.KonfigFehler):
            konfig.pruefen({"feiertage_aus": ["Erfundener Tag"]})
        self.assertEqual(konfig.pruefen({"feiertage_aus": ["Erfundener Tag", "Neujahr"]}, gespeichert=True), {"feiertage_aus": ["Neujahr"]})


class KonfigRahmen(unittest.TestCase):
    """Rahmen von pruefen: unbekannte und entfallene Regeln, Reihenfolge der Rückgabe, die eingebauten Regeln gehen unverändert durch."""

    def test_unbekannt_live_fehler_gespeichert_still(self):
        with self.assertRaises(konfig.KonfigFehler) as f:
            konfig.pruefen({"gibt_es_nicht": 1})
        self.assertEqual(str(f.exception), "Unbekannte Einstellung")
        self.assertEqual(konfig.pruefen({"gibt_es_nicht": 1, "urlaub_tage": 30}, gespeichert=True), {"urlaub_tage": 30})

    def test_entfallene_regel_still_in_beiden_wegen(self):
        for gespeichert in (False, True):
            with self.subTest(gespeichert=gespeichert):
                self.assertEqual(konfig.pruefen({"notiz_vorlagen": ["x"], "ho_grenze": 80}, gespeichert), {"ho_grenze": 80})

    def test_reihenfolge_wie_eingabe(self):
        werte = {"zeitformat": "hhmm", "urlaub_tage": 30, "bundesland": "BY", "wochenstunden": 40}
        self.assertEqual(list(konfig.pruefen(werte)), list(werte))
        self.assertEqual(list(konfig.pruefen(dict(reversed(werte.items())))), list(reversed(werte)))

    def test_eingebaute_regeln_unveraendert(self):
        for gespeichert in (False, True):
            with self.subTest(gespeichert=gespeichert):
                self.assertEqual(konfig.pruefen(dict(konfig.STANDARD), gespeichert), konfig.STANDARD)

    def test_erster_fehler_bricht_ab(self):
        """Ein Fehler in einem Feld meldet genau dieses Feld, auch wenn spätere Felder ebenfalls falsch sind."""
        with self.assertRaises(konfig.KonfigFehler) as f:
            konfig.pruefen({"urlaub_tage": 30, "ho_grenze": 0, "bundesland": "XX"})
        self.assertEqual(str(f.exception), "HO-Grenze (% der Gesamtzeit): zwischen 1 und 100")


class KonfigRoute(unittest.TestCase):
    """PUT /api/konfig über pruefen: nur JSON von der eigenen Seite, Fehlertext ohne Echo der Eingabe und ohne Interna."""

    def setUp(self):
        """Dienst mit leerer Datenbank; nach dem Test gelten wieder die Standardregeln."""
        vorlage.server_starten(self, vorlage.SERVER_TAKT)
        self.addCleanup(konfig.zuruecksetzen)

    def senden(self, daten, kopf=None):
        """PUT /api/konfig. -> (Status, Antworttext)"""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request("PUT", "/api/konfig", body=json.dumps(daten).encode(), headers=kopf if kopf is not None else {"Content-Type": "application/json"})
            r = c.getresponse()
            return r.status, r.read().decode("utf-8")
        finally:
            c.close()

    def test_fremde_seite_und_falscher_kopf(self):
        for kopf in ({"Content-Type": "text/plain"}, {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"},
                     {"Content-Type": "application/json", "Origin": "https://boese.example"}):
            with self.subTest(kopf=kopf):
                self.assertIn(self.senden({"werte": {"urlaub_tage": 12}}, kopf)[0], (403, 415))
        self.assertNotEqual(konfig.fuer(date.today())["urlaub_tage"], 12)

    def test_fehler_ohne_echo(self):
        boese = "<script>x</script>" + "Z" * 300
        for werte in ({"urlaub_tage": boese}, {boese: 1}, {"bundesland": boese}, {"urlaub_tage": 61}):
            with self.subTest(werte=list(werte)):
                s, text = self.senden({"werte": werte})
                self.assertEqual(s, 400)
                self.assertNotIn("<script>", text)
                self.assertNotIn("ZZZ", text)
                self.assertNotRegex(text, r"Traceback|KonfigFehler|\.py|ValueError")

    def test_grenzwert_geht_durch(self):
        s, _ = self.senden({"werte": {"urlaub_tage": 60}})
        self.assertEqual(s, 200)


# ---------------------------------------------------------------- sync._synchronisieren

class ZaehlZiel(TestZiel):
    """Ziel im Speicher, das Lesen und Ablegen zählt (wie oft und welche Dateien)."""

    def __init__(self, art: str = "drive"):
        """Leeres Ziel mit leeren Zählern."""
        super().__init__(art)
        self.gelesen, self.abgelegt = [], []

    def lesen(self, name: str) -> bytes:
        """Wie TestZiel.lesen, merkt den Namen."""
        self.gelesen.append(name)
        return super().lesen(name)

    def ablegen(self, name: str, daten: bytes) -> None:
        """Wie TestZiel.ablegen, merkt den Namen (nur wenn es klappt)."""
        super().ablegen(name, daten)
        self.abgelegt.append(name)


class SyncGrundlage(unittest.TestCase):
    """Zwei Geräte a und b mit eigenem Datenordner, gleichem Passwort und eigenem Salz an einem Ziel im Speicher."""

    def setUp(self):
        """Senkt die Schlüssel-Runden (nur für die Laufzeit des Tests) und legt die Geräte an."""
        self.addCleanup(setattr, sicherung, "RUNDEN", sicherung.RUNDEN)
        sicherung.RUNDEN = sicherung.RUNDEN_MIN
        self.addCleanup(konfig.zuruecksetzen)
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.t = t.name
        self.ziel = ZaehlZiel()
        self.a, self.oa = self.geraet("a", PASSWORT)
        self.b, self.ob = self.geraet("b", PASSWORT)

    def geraet(self, name: str, passwort: str = None):
        """Neues Gerät mit Datenordner und (wenn angegeben) Passwort. -> (Db, Datenordner)"""
        ordner = os.path.join(self.t, name)
        os.makedirs(ordner)
        db = Db(os.path.join(ordner, "zeiterfassung.db"), sicherung.geraet_lesen(ordner)["geraet"])
        if passwort:
            sicherung.passwort_setzen(ordner, passwort)
        return db, ordner

    def lauf(self, db, ordner, passwort=PASSWORT, ziel=None):
        """Ein synchronisieren mit fester Uhrzeit, ab Werk mit dem gemeinsamen Passwort (öffnet die Dateien der anderen Geräte)."""
        return sync.synchronisieren(db, ordner, self.ziel if ziel is None else ziel, passwort, JETZT)

    def stand(self, ordner) -> dict:
        """Das gemerkte Ergebnis des letzten Laufs in geraet.json."""
        return sicherung.geraet_lesen(ordner)["abgleich"]

    def tag(self, db, d):
        """Der Tag zum Datum oder None."""
        return next((x for x in db.tage(d.year) if x.datum == d), None)


class SyncErgebnis(SyncGrundlage):
    """Form und Zahlen der Rückgabe, Grenzfälle der Inhalte (Jahreswechsel, Schalttag, Elternzeit, gelöschter Tag)."""

    def test_erster_lauf_legt_ab_zweiter_nicht(self):
        r = self.lauf(self.a, self.oa)
        self.assertEqual(set(r), ERGEBNIS_FELDER | {sync.ABGELEGT})                    # abgelegt nur in der Rückgabe (Protokollzeile), nicht im Stand
        self.assertTrue(r[sync.ABGELEGT])
        self.assertEqual({k: r[k] for k in ERGEBNIS_FELDER - {sync.STAND}},
                         {"zeit": "2033-01-02T09:30:00", "ok": True, "fehler": "", "geraete": 0, "uebernommen": 0, "gesperrt": 0, "uebersprungen": 0})
        self.assertEqual(r[sync.STAND], self.a.gen)
        eigene = sicherung.sync_name(sicherung.geraet_lesen(self.oa)["geraet"])
        self.assertEqual(self.ziel.abgelegt, [eigene])
        self.assertEqual(self.stand(self.oa), {k: r[k] for k in ERGEBNIS_FELDER - {sync.STAND}})
        self.ziel.abgelegt.clear()
        self.lauf(self.a, self.oa)
        self.assertEqual(self.ziel.abgelegt, [])                                       # unverändert: kein zweiter Upload
        self.a.tag_setzen(NEUJAHR, 0, 0, "urlaub", "")
        self.lauf(self.a, self.oa)
        self.assertEqual(self.ziel.abgelegt, [eigene])                                 # geändert: neu ablegen

    def test_grenzfaelle_kommen_an_und_zaehlen(self):
        self.a.tag_setzen(SILVESTER, 240, 0, "", "Jahreswechsel")
        self.a.tag_setzen(NEUJAHR, 0, 180, "", "Dienst am Feiertag")
        self.a.tag_setzen(SCHALTTAG, 0, 480, "", "Schalttag", kommen=8 * 60, gehen=16 * 60 + 30, pause=30)
        self.a.tag_setzen(date(2032, 3, 1), 0, 120, "", "bis Mitternacht", kommen=22 * 60, gehen=24 * 60)
        self.a.abschnitt_speichern(Abschnitt(date(2032, 6, 1), date(2033, 5, 31), 0.0, "elternzeit", "Mo,Di,Mi,Do,Fr"))
        self.a.tag_setzen(date(2032, 5, 3), 480, 0, "", "")
        self.a.tag_setzen(date(2032, 5, 3), 0, 0, "", "")                             # 0 Minuten: gelöscht, bleibt als Markierung
        self.lauf(self.a, self.oa)
        r = self.lauf(self.b, self.ob)
        self.assertEqual((r["ok"], r["geraete"], r["gesperrt"], r["uebersprungen"]), (True, 1, 0, 0))
        self.assertEqual(r["uebernommen"], len(self.a.saetze()))
        self.assertEqual(self.tag(self.b, SILVESTER).ho, 240)
        self.assertEqual(self.tag(self.b, NEUJAHR).dst, 180)
        self.assertEqual((self.tag(self.b, SCHALTTAG).kommen, self.tag(self.b, SCHALTTAG).gehen), (480, 990))
        self.assertEqual(self.tag(self.b, date(2032, 3, 1)).gehen, 24 * 60)
        self.assertIsNone(self.tag(self.b, date(2032, 5, 3)))
        self.assertEqual([(x.von, x.bis, x.art) for x in self.b.abschnitte()], [(date(2032, 6, 1), date(2033, 5, 31), "elternzeit")])
        r2 = self.lauf(self.b, self.ob)
        self.assertEqual((r2["ok"], r2["geraete"], r2["uebernommen"]), (True, 1, 0))  # unverändert: gezählt, nichts übernommen

    def test_gemerkte_felder_nach_dem_lauf(self):
        """Die Schlüssel, die ein Lauf in geraet.json schreibt (Format der Gerätedatei bleibt gleich)."""
        self.lauf(self.a, self.oa)
        self.lauf(self.b, self.ob)
        g = sicherung.geraet_lesen(self.ob)
        eigene, fremde = (sicherung.sync_name(sicherung.geraet_lesen(o)["geraet"]) for o in (self.ob, self.oa))
        self.assertEqual(set(g["abgleich_gelesen"]), {eigene, fremde})
        self.assertEqual(g["abgleich_zaehlung"][""], {"aktiv": [fremde], "weg": []})
        self.assertEqual(g["abgleich_weg"], [])
        self.assertTrue(g["abgleich_partner"])
        self.assertEqual(g["abgleich_format"], sync.sicherung.FORMAT)
        self.assertIn(fremde, g["sync_geraete"])


class SyncFehlerwege(SyncGrundlage):
    """Fehler vor, während und nach dem Lesen: Text, wiederholen, was gemerkt und was abgelegt wird."""

    def test_abgeschaltet_schreibt_nichts(self):
        sync.modul_setzen(self.oa, True)
        sync.abmelden(self.oa)
        vorher = sicherung.geraet_lesen(self.oa).get("abgleich")
        with self.assertRaises(sync.SyncFehler) as f:
            self.lauf(self.a, self.oa)
        self.assertEqual(str(f.exception), sync.ABGESCHALTET)
        self.assertEqual(sicherung.geraet_lesen(self.oa).get("abgleich"), vorher)
        self.assertEqual((self.ziel.gelesen, self.ziel.abgelegt), ([], []))

    def test_ohne_passwort_und_ohne_ziel(self):
        c, oc = self.geraet("c")
        for db, ordner, ziel, text in ((c, oc, self.ziel, sicherung.KEIN_PASSWORT), (self.a, self.oa, None, sicherung.KEIN_ZIEL)):
            with self.subTest(text=text):
                with self.assertRaises(sicherung.SicherungFehler) as f:
                    sync.synchronisieren(db, ordner, ziel, None, JETZT)
                self.assertEqual(str(f.exception), text)
                self.assertEqual(self.stand(ordner), {"zeit": "2033-01-02T09:30:00", "ok": False, "fehler": text, "geraete": 0,
                                                      "uebernommen": 0, "gesperrt": 0, "uebersprungen": 0})
        self.assertEqual(self.ziel.abgelegt, [])

    def test_ziel_weg_und_voll(self):
        for stoerung, text, wiederholen in (("weg", sicherung.ZIEL_WEG, True), ("voll", sicherung.ZIEL_VOLL, False)):
            with self.subTest(stoerung=stoerung):
                self.ziel.stoerung = stoerung
                with self.assertRaises(sicherung.SicherungFehler) as f:
                    self.lauf(self.a, self.oa)
                self.assertEqual((str(f.exception), getattr(f.exception, "wiederholen", False)), (text, wiederholen))
                self.assertEqual((self.stand(self.oa)["ok"], self.stand(self.oa)["fehler"]), (False, text))
        self.ziel.stoerung = None
        self.assertTrue(self.lauf(self.a, self.oa)["ok"])

    def test_fehler_ohne_interna(self):
        """Ein OSError mit Pfad im Text erreicht die Person nur als fester Text."""
        def kaputt(*a):
            """Scheitert mit einem Text, der nicht nach außen darf."""
            raise OSError(errno.EACCES, r"C:\INTERN\geheim.txt")
        with mock.patch.object(self.ziel, "sync_namen", kaputt), self.assertRaises(sicherung.SicherungFehler) as f:
            self.lauf(self.a, self.oa)
        self.assertNotIn("INTERN", str(f.exception))
        self.assertNotIn("INTERN", json.dumps(sicherung.geraet_lesen(self.oa), ensure_ascii=False))

    def test_frist_uebernimmt_gelesenes_legt_aber_nicht_ab(self):
        self.lauf(self.a, self.oa)
        self.a.tag_setzen(SILVESTER, 300, 0, "", "")
        self.lauf(self.a, self.oa)
        self.ziel.abgelegt.clear()
        with mock.patch.object(sync, "SYNC_GESAMT", -1.0), self.assertRaises(sicherung.SicherungFehler) as f:
            self.lauf(self.b, self.ob)
        self.assertEqual((str(f.exception), f.exception.wiederholen), (sync.SYNC_FRIST, True))
        self.assertEqual(self.ziel.abgelegt, [])                                       # die eigene Datei nicht
        self.assertIsNone(self.tag(self.b, SILVESTER))                                 # Frist vor der ersten Datei: nichts gelesen
        r = self.lauf(self.b, self.ob)
        self.assertEqual((r["ok"], r["geraete"]), (True, 1))
        self.assertEqual(self.tag(self.b, SILVESTER).ho, 300)

    def test_fremdes_passwort_gesperrt_und_mit_passwort_falsch(self):
        c, oc = self.geraet("c", ANDERES_PASSWORT)
        self.lauf(c, oc)
        r = self.lauf(self.a, self.oa, None)
        self.assertEqual((r["ok"], r["gesperrt"], r["fehler"]), (True, 1, ""))       # ohne Eingabe: still gesperrt
        r = self.lauf(self.a, self.oa, PASSWORT)
        self.assertEqual((r["ok"], r["gesperrt"], r["fehler"]), (False, 1, sync.PASSWORT_FALSCH))
        self.assertEqual(self.stand(self.oa)["fehler"], sync.PASSWORT_FALSCH)

    def test_kaputte_datei_haelt_die_anderen_nicht_auf(self):
        self.a.tag_setzen(NEUJAHR, 0, 0, "urlaub", "")
        self.lauf(self.a, self.oa)
        self.ziel.dateien[sicherung.sync_name("f" * 16)] = b"keine Sync-Datei"
        r = self.lauf(self.b, self.ob)
        self.assertEqual((r["ok"], r["fehler"], r["geraete"]), (False, sync.UNGUELTIG, 1))
        self.assertEqual(self.tag(self.b, NEUJAHR).art, "urlaub")

    def test_verschwundene_datei_laesst_den_lauf_weiter(self):
        self.lauf(self.a, self.oa)
        fremde = sicherung.sync_name(sicherung.geraet_lesen(self.oa)["geraet"])
        echt = self.ziel.lesen

        def weg(name):
            """Die Datei von a verschwindet zwischen Liste und Lesen."""
            if name == fremde:
                raise sicherung.DateiFehlt()
            return echt(name)
        with mock.patch.object(self.ziel, "lesen", weg):
            r = self.lauf(self.b, self.ob)
        self.assertEqual((r["ok"], r["fehler"], r["geraete"]), (True, "", 0))
        self.assertFalse(sicherung.geraet_lesen(self.ob)["abgleich_aus"])

    def test_neuere_app_nichts_zusammengefuehrt_rueckgabe_ohne_stand(self):
        """ZU_NEU: nichts zusammenführen, nichts ablegen, nichts als gelesen merken; die Rückgabe trägt hier (heute) keinen Datenstand."""
        self.a.tag_setzen(NEUJAHR, 0, 0, "urlaub", "")
        with mock.patch.multiple(sync, FORMAT=sync.FORMAT + 1, FORMAT_OHNE_LEEREN_ANSPRUCH=sync.FORMAT + 1):                    # a legt eine Datei im Format einer neueren App ab
            self.lauf(self.a, self.oa)
        self.ziel.abgelegt.clear()
        vorher = sicherung.geraet_lesen(self.ob)["abgleich_gelesen"]
        r = self.lauf(self.b, self.ob)
        self.assertEqual((r["ok"], r["fehler"]), (False, sync.ZU_NEU))
        self.assertNotIn(sync.STAND, r)
        self.assertEqual(self.ziel.abgelegt, [])
        self.assertIsNone(self.tag(self.b, NEUJAHR))
        self.assertEqual(sicherung.geraet_lesen(self.ob)["abgleich_gelesen"], vorher)
        self.assertEqual(self.stand(self.ob)["fehler"], sync.ZU_NEU)


# ---------------------------------------------------------------- desktop.lauf

@unittest.skipUnless(os.name == "nt", "Die Desktop-Fassung gibt es nur für Windows")
class DesktopAufraeumen(unittest.TestCase):
    """Die finally-Folge von lauf: Dienst beendet, Port zu, laeuft.json weg, Sperre frei, Installieren erst danach; auch bei Fehlern."""

    def setUp(self):
        """Eigener Datenordner; HO_PLATTFORM und HO_FENSTER und die Regeln danach wie vorher."""
        import desktop
        self.desktop = desktop
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.daten = os.path.join(t.name, "daten")
        umgebung = mock.patch.dict(os.environ)                                # lauf setzt HO_PLATTFORM und HO_FENSTER
        umgebung.start()
        self.addCleanup(umgebung.stop)
        self.addCleanup(konfig.zuruecksetzen)
        import server
        echt, self.erstellt = server.erstellen, []

        def erstellen(*a):
            """Wie server.erstellen, merkt den Dienst (port_zu prüft ihn)."""
            httpd, db = echt(*a)
            self.erstellt.append(httpd)
            return httpd, db
        erstellen_merken = mock.patch.object(server, "erstellen", erstellen)
        erstellen_merken.start()
        self.addCleanup(erstellen_merken.stop)

    def sperre_frei(self) -> bool:
        """True, wenn ein neuer Start die Sperre bekäme (danach gleich wieder frei)."""
        s = self.desktop.Sperre(self.daten)
        frei = s.bekommen()
        if frei:
            s.freigeben()
        return frei

    def port_zu(self, port: int) -> bool:
        """True, wenn der eigene Dienst auf dem Port geschlossen ist (server_close). Nicht per Verbindungsversuch: Den festen Port
        DESKTOP_ANSCHLUSS kann gleich danach ein paralleler Testlauf oder eine laufende App belegen (Wackel-Test W2)."""
        dienste = [d for d in self.erstellt if d.server_address[1] == port]
        return bool(dienste) and all(d.socket.fileno() == -1 for d in dienste)

    def im_faden(self, ziel):
        """Führt ziel in einem Faden aus und wartet höchstens WARTEN Sekunden. -> {"code": …} oder {"fehler": …}"""
        e = {}

        def los():
            """Ruft ziel auf und merkt Rückgabe oder Fehler."""
            try:
                e["code"] = ziel()
            except BaseException as f:                                        # noqa: BLE001  der Test prüft den Fehler selbst
                e["fehler"] = f
        faden = threading.Thread(target=los, daemon=True)
        faden.start()
        faden.join(WARTEN)
        self.assertFalse(faden.is_alive(), "lauf hängt")
        return e

    def test_normales_ende_raeumt_alles_auf(self):
        halt, gesehen = threading.Event(), {}

        def bereit(port, zugang):
            """Merkt den Port und beendet die App gleich wieder."""
            gesehen["port"] = port
            gesehen["laeuft"] = os.path.exists(os.path.join(self.daten, self.desktop.LAEUFT))
            halt.set()
        e = self.im_faden(lambda: self.desktop.lauf(self.daten, lambda *a: None, halt, bereit))
        self.assertEqual(e, {"code": 0})
        self.assertTrue(gesehen["laeuft"])
        self.assertTrue(self.port_zu(gesehen["port"]))
        self.assertFalse(os.path.exists(os.path.join(self.daten, self.desktop.LAEUFT)))
        self.assertTrue(self.sperre_frei())

    def test_fremder_dienst_danach_auf_dem_port_stoert_nicht(self):
        """Wackel-Test W2: Der feste Port DESKTOP_ANSCHLUSS teilen sich parallele Testläufe (und eine laufende App). Nimmt ein anderer
        ihn gleich nach dem Aufräumen, darf das Aufräumen trotzdem als gelungen gelten; geprüft wird der eigene Dienst, nicht der Port."""
        halt, gesehen = threading.Event(), {}

        def bereit(port, zugang):
            """Merkt den Port und beendet die App gleich wieder."""
            gesehen["port"] = port
            halt.set()
        e = self.im_faden(lambda: self.desktop.lauf(self.daten, lambda *a: None, halt, bereit))
        self.assertEqual(e, {"code": 0})
        fremd = socket.socket()
        self.addCleanup(fremd.close)
        try:
            fremd.bind(("127.0.0.1", gesehen["port"]))
            fremd.listen()
        except OSError:                                                         # schon ein anderer Lauf auf dem Port: dieselbe Lage
            pass
        self.assertTrue(self.port_zu(gesehen["port"]))

    def test_fenster_scheitert_nach_dem_start(self):
        gesehen = {}

        def fenster(adresse, daten):
            """Das Fenster lässt sich nicht öffnen (nachdem der Dienst schon läuft)."""
            raise RuntimeError("Fenster kaputt")
        e = self.im_faden(lambda: self.desktop.lauf(self.daten, fenster, threading.Event(), lambda port, zugang: gesehen.update(port=port)))
        self.assertIsInstance(e.get("fehler"), RuntimeError)
        self.assertTrue(self.port_zu(gesehen["port"]))
        self.assertFalse(os.path.exists(os.path.join(self.daten, self.desktop.LAEUFT)))
        self.assertTrue(self.sperre_frei())

    def test_laufdatei_scheitert_nach_erstellen(self):
        """Der Dienst ist erstellt, läuft aber noch nicht: Aufräumen schließt ihn ohne shutdown (das wartete ewig), der Fehler kommt durch."""
        with mock.patch.object(self.desktop, "_laeuft_schreiben", side_effect=OSError(errno.EACCES, "kein Zugriff")):
            e = self.im_faden(lambda: self.desktop.lauf(self.daten, lambda *a: None, threading.Event()))
        self.assertIsInstance(e.get("fehler"), OSError)
        self.assertEqual(self.erstellt[0].socket.fileno(), -1)                          # server_close: der Anschluss ist wieder frei
        self.assertTrue(self.sperre_frei())
        self.assertFalse(os.path.exists(os.path.join(self.daten, self.desktop.LAEUFT)))

    def test_update_beim_start_startet_keinen_dienst(self):
        import server
        with mock.patch.object(self.desktop, "update_beim_start", return_value=True), mock.patch.object(server, "erstellen") as erstellen:
            e = self.im_faden(lambda: self.desktop.lauf(self.daten, lambda *a: None, threading.Event()))
        self.assertEqual(e, {"code": 0})
        erstellen.assert_not_called()
        self.assertTrue(self.sperre_frei())

    def test_installieren_erst_nach_dem_aufraeumen(self):
        halt, gesehen = threading.Event(), {}

        def bereit(port, zugang):
            """Merkt Port und Zugangsgeheimnis für das Schein-Fenster (die Adresse trägt nur ein Einmal-Token)."""
            gesehen.update(port=port, zugang=zugang)

        def installieren(daten, app):
            """Ersatz für jetzt_installieren: hält fest, was beim Aufruf schon aufgeräumt ist."""
            gesehen["beim_installieren"] = (self.port_zu(gesehen["port"]), os.path.exists(os.path.join(daten, self.desktop.LAEUFT)), self.sperre_frei())

        def fenster(adresse, daten):
            """Ruft die Route POST /api/update/installieren über den laufenden Dienst auf (wie die Seite)."""
            zugang = gesehen["zugang"]
            c = http.client.HTTPConnection("127.0.0.1", gesehen["port"], timeout=10)
            try:
                c.request("POST", "/api/update/installieren", body=b"{}", headers={"Content-Type": "application/json", "Cookie": "ho_zugang=" + zugang})
                gesehen["status"] = c.getresponse().status
            finally:
                c.close()
                if gesehen.get("status") != 200:
                    halt.set()                                                 # roter Test: lauf trotzdem beenden
        from daten import update
        app = os.path.join(os.path.dirname(self.daten), "Programme", "Zeiterfassung")
        os.makedirs(app)
        with (mock.patch.object(self.desktop, "jetzt_installieren", installieren), mock.patch.object(update, "app_ordner", return_value=app),
              mock.patch.object(update, "bereit", return_value={"version": "20990101.0000"})):
            e = self.im_faden(lambda: self.desktop.lauf(self.daten, fenster, halt, bereit))
        self.assertEqual(e, {"code": 0})
        self.assertEqual(gesehen.get("status"), 200)
        self.assertEqual(gesehen.get("beim_installieren"), (True, False, True))


# ---------------------------------------------------------------- Struktur (Schnitt T14)

ZEILEN_MAX = 60                                                                 # eigene Messlatte der Gegentests (nicht im Auftrag): „kleine Funktion“ samt Docstring


def _funktionen(datei: str) -> dict:
    """Alle Funktionen (auch verschachtelte und Methoden) der Datei: Name -> Knoten (bei gleichem Namen der letzte)."""
    with open(os.path.join(APP, datei), encoding="utf-8") as f:
        baum = ast.parse(f.read())
    return {n.name: n for n in ast.walk(baum) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}


class Struktur(unittest.TestCase):
    """Der Schnitt selbst (Auftrag T14): die drei langen Funktionen sind klein, die genannten Teile von lauf gibt es, alles mit Docstring.
    Auf der Basis waren Länge und Teile von lauf rot; der Docstring-Test war schon grün."""

    def test_lange_funktionen_sind_kurz(self):
        for datei, name in (("daten/sync.py", "_synchronisieren"), ("daten/konfig.py", "pruefen"), ("desktop.py", "lauf")):
            with self.subTest(name=name):
                n = _funktionen(datei)[name]
                self.assertLessEqual(n.end_lineno - n.lineno + 1, ZEILEN_MAX, f"{name}: Messlatte der Gegentests, höchstens {ZEILEN_MAX} Zeilen")

    def test_lauf_hat_dienst_starten_und_aufraeumen(self):
        """Beide Teile stehen auf Modulebene (getrennt testbar), nicht verschachtelt in lauf."""
        with open(os.path.join(APP, "desktop.py"), encoding="utf-8") as f:
            funktionen = {n.name: n for n in ast.parse(f.read()).body if isinstance(n, ast.FunctionDef)}
        for name in ("_dienst_starten", "_aufraeumen"):
            with self.subTest(name=name):
                self.assertIn(name, sorted(funktionen))
                self.assertTrue(ast.get_docstring(funktionen[name]))

    def test_jede_funktion_mit_docstring(self):
        for datei in ("daten/sync.py", "daten/konfig.py", "desktop.py"):
            for name, n in _funktionen(datei).items():
                with self.subTest(datei=datei, name=name):
                    self.assertTrue(ast.get_docstring(n), f"{datei}: {name} ohne Docstring")


if __name__ == "__main__":
    unittest.main()
