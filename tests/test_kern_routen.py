# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Die Server-Teile des Strangs Kern in den Routen-Dateien (Übergaben K1 und K2, funktionen.md 1 und 8): ganze Tage (Sonderurlaub, Kind krank),
Vermerk und „geprüft“, Stunden je Tag am Abschnitt, Rückgängig und die Update-Prüfung. Alles über HTTP gegen einen Dienst im Temp-Ordner."""
import http.client
import json
import os
import tempfile
import threading
import time
import unittest
from datetime import date, datetime, timedelta
from unittest import mock

from daten import sync
from daten.db import Db
from daten import konfig
from kern import planung
from daten import rueckgaengig
import server
from daten import sicherung
from daten import stempel
from daten import update
from tests import vorlage
from tests import testhilfen

LAUFZEIT_S = 0.5                                             # so lange läuft die Automatik im Test (Abstand 0,01 s: viele Durchgänge)


# Fester Zeitpunkt der Stempeluhr für Tests mit festen Uhrzeiten kurz nach Mitternacht (Dienstag, kein Tag der Zeitumstellung)
UHR_MITTAGS = datetime(2026, 12, 1, 12, 0)
MITTAG = timedelta(hours=12)                                 # Abstand von Mitternacht für die Uhr auf heute mittag


def uhr_anhalten(test: unittest.TestCase, wann: datetime = UHR_MITTAGS) -> None:
    """Hält stempel.jetzt (die Uhr der Route /api/stempel) für die Dauer des Tests auf wann (Ortszeit). Warum: Tests, die 00:00 bis 00:10 buchen,
    hingen von der Wanduhr ab; lief die Suite kurz nach Mitternacht, lag ein Ende in der Zukunft oder ein Beginn schnitt die laufende Uhr
    (rot 02.12.2026 gegen 00:05, nachgestellt mit der Uhr auf 00:01:30 und 00:04:30)."""
    fest = stempel._ortszeit(wann)
    p = mock.patch.object(stempel, "jetzt", lambda: fest)
    p.start()
    test.addCleanup(p.stop)


UHR_SATZ = ("meta", "stempel_laufend")                     # Satz der laufenden Uhr im Sync (seit Format 13)


class MitDienst(unittest.TestCase):
    """Grundlage: je Test ein eigener Dienst mit leerer Datenbank."""

    def setUp(self):
        """Dienst im Temp-Ordner starten."""
        vorlage.server_starten(self)

    def js(self, methode, pfad, daten=None):
        """Anfrage mit JSON-Kopf von der eigenen Seite; Rückgabe (Status, Antwort als Objekt)."""
        return testhilfen.json_anfrage(self.port, methode, pfad, daten, timeout=10)

    def gut(self, methode, pfad, daten=None) -> dict:
        """Wie js, erwartet aber 200 und gibt nur die Antwort zurück."""
        s, r = self.js(methode, pfad, daten)
        self.assertEqual(s, 200, r)
        return r

    def tage(self) -> dict:
        """{iso: Tag} aller gespeicherten Tage."""
        return {t.datum.isoformat(): t for t in self.db.tage_alle()}

    def automatik(self, plattform: str, fehler=None) -> tuple:
        """Lässt server._lokale_automatik kurz laufen -> (Aufrufe von sync.automatik_schritt, Aufrufe von update.pruefen).
        fehler: Ausnahme, mit der update.pruefen scheitert."""
        halt = threading.Event()
        eigene = {"schritt": 0, "pruefen": 0}                 # nur Aufrufe aus dem Faden der Probe (Grund: Docstring von test_fremde_automatik_zaehlt_nicht)
        faden = threading.Thread(target=server._lokale_automatik, args=(self.db, self.ordner, halt, 0.01), daemon=True)

        def zaehlen(name, antwort, ausnahme=None):
            """Ersatz-Funktion: zählt den Aufruf nur aus dem Faden der Probe, wirft ausnahme oder gibt antwort zurück."""
            if threading.current_thread() is faden:
                eigene[name] += 1
            if ausnahme:
                raise ausnahme
            return antwort

        with mock.patch.dict(os.environ, HO_PLATTFORM=plattform, HO_OHNE_UPDATE=""), mock.patch("urheber.VERSION", "20261201.1742"), \
                mock.patch.object(update, "pruefen", side_effect=lambda *a, **k: zaehlen("pruefen", None, fehler)), \
                mock.patch.object(sync, "automatik_schritt", side_effect=lambda *a, **k: zaehlen("schritt", ((0, None), None))), \
                mock.patch.object(sicherung, "automatik_schritt", return_value=(0, None)):
            faden.start()
            time.sleep(LAUFZEIT_S)
            halt.set()
            faden.join(10)
            return eigene["schritt"], eigene["pruefen"]


class GanzeTage(MitDienst):
    """R5 über HTTP: Sonderurlaub und Kind krank nur an Arbeitstagen, ohne Arbeitszeit, Kind krank bis zum Jahreslimit."""

    def test_kind_krank_nur_an_arbeitstagen(self):
        s, r = self.js("PUT", "/api/tag", {"datum": "2027-02-06", "art": "kind_krank"})      # Samstag
        self.assertEqual((s, r["fehler"]), (400, "Kind krank nur an Arbeitstagen"))
        self.assertEqual(self.tage(), {})

    def test_feiertag_und_schaltjahr(self):
        self.assertEqual(self.js("PUT", "/api/tag", {"datum": "2027-01-01", "art": "sonderurlaub_tag"})[0], 400)   # Neujahr
        self.gut("PUT", "/api/tag", {"datum": "2028-02-29", "art": "sonderurlaub_tag"})      # Dienstag im Schaltjahr

    def test_mit_minuten_fehler(self):
        s, r = self.js("PUT", "/api/tag", {"datum": "2027-02-08", "art": "kind_krank", "ho": "1:00"})
        self.assertEqual(s, 400)
        self.assertIn("ohne Arbeitszeit", r["fehler"])

    def test_jahreslimit_einzeln_und_ueber_den_jahreswechsel(self):
        grenze = konfig.fuer("2027-01-01")["kind_krank_max"]
        tag, n = date(2027, 3, 1), 0
        while n < grenze:                                    # Werktage im März 2027 bis zum Limit
            if tag.weekday() < 5:
                self.gut("PUT", "/api/tag", {"datum": tag.isoformat(), "art": "kind_krank"})
                n += 1
            tag += timedelta(1)
        s, r = self.js("PUT", "/api/tag", {"datum": "2027-12-30", "art": "kind_krank"})
        self.assertEqual(s, 400)
        self.assertIn(f"Höchstens {grenze} Tage", r["fehler"])
        self.gut("PUT", "/api/tag", {"datum": "2028-01-03", "art": "kind_krank"})            # neues Jahr, neuer Zähler

    def test_sammel_import_limit_schreibt_nichts(self):
        grenze = konfig.fuer("2027-01-01")["kind_krank_max"]
        werktage = [d for d in (date(2027, 3, 1) + timedelta(i) for i in range(31)) if d.weekday() < 5][:grenze + 1]
        s, r = self.js("POST", "/api/tage", {"tage": [{"datum": d.isoformat(), "art": "kind_krank"} for d in werktage]})
        self.assertEqual(s, 400, r)
        self.assertEqual(self.tage(), {})


class OhneVermerk(MitDienst):
    """Vermerk und „geprüft“ am Tag gibt es seit 26.11.2026 nicht mehr: Eine Oberfläche alter Version schickt sie weiter, jeder Wert geht still durch
    (kein 400, nichts davon gespeichert), und eine Anmerkung wie „Außentermin“ bleibt stehen."""

    def test_alte_felder_still_ignoriert(self):
        for feld, wert in (("vermerk", "dienstreise"), ("vermerk", "urlaub"), ("vermerk", ["dienstreise"]), ("vermerk", None), ("geprueft", 2),
                           ("geprueft", True), ("geprueft", "1"), ("geprueft", [1]), ("geprueft", 0.5)):
            with self.subTest(feld=feld, wert=wert):
                self.gut("PUT", "/api/tag", {"datum": "2027-02-08", "ho": "8:00", feld: wert})
                self.assertEqual(self.tage()["2027-02-08"].ho, 480)

    def test_tag_nur_mit_vermerk_ist_leer(self):
        self.gut("PUT", "/api/tag", {"datum": "2027-02-09", "vermerk": "fortbildung", "geprueft": 1})
        self.assertEqual(self.tage(), {})

    def test_anmerkung_bleibt(self):
        self.gut("PUT", "/api/tag", {"datum": "2027-02-08", "ho": "8:00", "vermerk": "dienstreise", "notiz": "Außentermin"})
        self.assertEqual(self.tage()["2027-02-08"].notiz, "Außentermin")


class StundenJeTag(MitDienst):
    """R4 über HTTP: Stunden je Tag am Abschnitt; ungültig gibt 400 mit Meldung, nichts gespeichert."""
    GRUND = {"von": "2027-01-01", "bis": "2027-12-31", "wochenstunden": "14,5", "art": "teilzeit"}

    def test_gueltig_wird_gespeichert_und_gelesen(self):
        self.gut("POST", "/api/abschnitt", {**self.GRUND, "arbeitstage": "Mo,Di", "stunden_je_tag": {"Mo": "8:00", "Di": "6:30"}})
        a = self.gut("GET", "/api/abschnitte")["abschnitte"][0]
        self.assertEqual((a["arbeitstage"], a["stunden_je_tag"]), ("Mo,Di", {"Mo": 480, "Di": 390}))
        self.assertEqual(self.db.abschnitte()[0].tagesminuten, "Mo:480,Di:390")

    def test_ohne_feld_bleibt_weg_1_oder_2(self):
        self.gut("POST", "/api/abschnitt", {**self.GRUND, "arbeitstage": "Mo,Di", "stunden_je_tag": {}})
        self.assertEqual(self.gut("GET", "/api/abschnitte")["abschnitte"][0]["stunden_je_tag"], {})

    def test_ungueltig_400_nichts_gespeichert(self):
        faelle = {"nicht gewählter Tag": {"Mo": "8:00", "Mi": "4:00"}, "teilweise": {"Mo": "8:00"}, "null Stunden": {"Mo": "0:00", "Di": "6:00"},
                  "über 10 Stunden": {"Mo": "10:01", "Di": "6:00"}, "Samstag": {"Mo": "8:00", "Sa": "4:00"}, "Liste": ["8:00"], "Text": "Mo:480",
                  "verschachtelt": {"Mo": {"x": 1}, "Di": "6:00"}, "Bool": {"Mo": True, "Di": "6:00"}, "Unsinn": {"Mo": "25:99", "Di": "6:00"},
                  "negativ": {"Mo": "-1:00", "Di": "6:00"}, "sechs Schlüssel": {t: "1:00" for t in ("Mo", "Di", "Mi", "Do", "Fr", "Sa")},
                  "langer Text": {"Mo": "8" * 30, "Di": "6:00"}, "leerer Wert": {"Mo": "", "Di": "6:00"}}
        for fall, stunden in faelle.items():
            with self.subTest(fall=fall):
                s, r = self.js("POST", "/api/abschnitt", {**self.GRUND, "arbeitstage": "Mo,Di", "stunden_je_tag": stunden})
                self.assertEqual(s, 400, r)
                self.assertNotIn("Traceback", r["fehler"])
        self.assertEqual(self.db.abschnitte(), [])

    def test_doppelter_arbeitstag_abgelehnt(self):
        """Fund der Demo-Prüfung: „Mo,Mo“ halbierte das Tagessoll (Wochenstunden geteilt durch zwei Arbeitstage)."""
        for tage in ("Mo,Mo", "Mo,Di,Mo", "Fr, Fr"):
            with self.subTest(tage=tage):
                s, r = self.js("POST", "/api/abschnitt", {**self.GRUND, "arbeitstage": tage})
                self.assertEqual(s, 400, r)
                self.assertIn("höchstens einmal", r["fehler"])
        self.assertEqual(self.db.abschnitte(), [])


class DoppelterArbeitstag(unittest.TestCase):
    """Db.abschnitt_speichern lehnt einen doppelten Arbeitstag ab (alle Wege, auch Import-Skripte), lässt gültige Abschnitte aber durch."""

    def test_speichern(self):
        from daten.db import Db
        from kern.regeln import Abschnitt
        with tempfile.TemporaryDirectory() as ordner:
            db = Db(os.path.join(ordner, "t.db"))
            for tage in ("Mo,Mo", "Mo,Di,Mi,Do,Fr,Fr"):
                with self.subTest(tage=tage), self.assertRaises(ValueError):
                    db.abschnitt_speichern(Abschnitt(date(2027, 1, 1), date(2027, 12, 31), 20, "teilzeit", tage))
            self.assertEqual(db.abschnitte(), [])
            for tage, stunden in (("Mo,Di", 16), ("", 20), ("", 0)):                        # Weg 2, Weg 1, Elternzeit ohne Arbeit
                db.abschnitt_speichern(Abschnitt(date(2027, 1, 1), date(2027, 12, 31), stunden, "teilzeit", tage))
            self.assertEqual(len(db.abschnitte()), 3)


class Rueckgaengig(MitDienst):
    """funktionen.md 1 über HTTP: eine Stufe Rückgängig nach Speichern, Leeren, Planen, Zeitraum löschen, Kommen und Gehen."""

    def setUp(self):
        """Dienst starten und die Stempeluhr auf heute 12:00 anhalten. Warum heute: die Tests buchen auf date.today() um 00:00 bis 00:02;
        mit der echten Uhr kurz nach Mitternacht kappte die Route das Kommen auf jetzt (rot 02.12.2026 mit der Uhr auf 00:00:30 und 00:01:30)."""
        super().setUp()
        uhr_anhalten(self, datetime.combine(date.today(), datetime.min.time()) + MITTAG)

    def zurueck(self, antwort: dict) -> dict:
        """Nimmt die Aktion der Antwort zurück."""
        return self.gut("POST", "/api/rueckgaengig", {"id": antwort["rueckgaengig"]["id"]})

    def test_speichern_aendern_leeren_und_zurueck(self):
        r = self.gut("PUT", "/api/tag", {"datum": "2027-02-08", "kommen": "8:00", "gehen": "16:30", "pause": "0:30"})
        self.assertEqual(r["rueckgaengig"]["text"], "Gespeichert.")
        self.assertRegex(r["rueckgaengig"]["id"], r"^[0-9a-f]{16}$")
        vorher = self.tage()["2027-02-08"]
        self.gut("PUT", "/api/tag", {"datum": "2027-02-08", "ho": "1:00"})
        r = self.gut("PUT", "/api/tag", {"datum": "2027-02-08"})
        self.assertEqual(r["rueckgaengig"]["text"], "Tag geleert.")
        self.assertEqual(self.tage(), {})
        self.assertEqual(self.zurueck(r), {"ok": True, "tage": 1})
        self.assertEqual(self.tage()["2027-02-08"].ho, 60)                                     # nur eine Stufe: der Stand vor dem Leeren
        self.assertNotEqual(self.tage()["2027-02-08"], vorher)
        self.assertEqual(self.js("POST", "/api/rueckgaengig", {"id": r["rueckgaengig"]["id"]})[0], 410)   # verbraucht

    def test_neuer_tag_und_zurueck(self):
        r = self.gut("PUT", "/api/tag", {"datum": "2028-02-29", "ho": "8:00"})                # Schaltjahr
        self.zurueck(r)
        self.assertEqual(self.tage(), {})

    def test_unveraendert_ohne_rueckgaengig(self):
        self.assertIsNone(self.gut("PUT", "/api/tag", {"datum": "2027-02-08"})["rueckgaengig"])   # leerer Tag bleibt leer: nichts zurückzunehmen

    def test_kennung_ungueltig_fremd_abgelaufen(self):
        r = self.gut("PUT", "/api/tag", {"datum": "2027-02-08", "ho": "8:00"})
        for kennung in ("x", "", None, 1, ["a"], {"id": 1}, "A" * 16, "0" * 17, "../../etc/passwd"):
            with self.subTest(kennung=kennung):
                s, antwort = self.js("POST", "/api/rueckgaengig", {"id": kennung})
                self.assertEqual((s, antwort["fehler"]), (400, rueckgaengig.UNGUELTIG))
        self.assertEqual(self.js("POST", "/api/rueckgaengig", {"id": "0" * 16})[0], 410)        # fremde Kennung
        self.db._rueckgaengig["bis"] = datetime.now().astimezone() - timedelta(seconds=1)       # Uhr vorgestellt
        s, antwort = self.js("POST", "/api/rueckgaengig", {"id": r["rueckgaengig"]["id"]})
        self.assertEqual((s, antwort["fehler"]), (410, rueckgaengig.ABGELAUFEN))
        self.assertEqual(self.tage()["2027-02-08"].ho, 480)

    def test_inzwischen_geaendert_409(self):
        r = self.gut("PUT", "/api/tag", {"datum": "2027-02-08", "ho": "8:00"})
        self.db.tag_setzen(date(2027, 2, 8), 60, 0, "", "")                                    # wie eine Änderung durch die Synchronisierung
        s, antwort = self.js("POST", "/api/rueckgaengig", {"id": r["rueckgaengig"]["id"]})
        self.assertEqual((s, antwort["fehler"]), (409, rueckgaengig.GEAENDERT))
        self.assertEqual(self.tage()["2027-02-08"].ho, 60)

    def test_attest_phase_wird_mit_zurueckgenommen(self):
        for tag in ("2027-02-08", "2027-02-09", "2027-02-10"):
            self.gut("PUT", "/api/tag", {"datum": tag, "art": "krank"})
        r = self.gut("PUT", "/api/tag", {"datum": "2027-02-09", "art": "krank", "attest": "2027-02-09"})
        self.assertEqual({t.art for t in self.tage().values()}, {"krank_attest"})
        self.assertEqual(self.zurueck(r)["tage"], 3)
        self.assertEqual({(t.art, t.attest) for t in self.tage().values()}, {("krank", "")})

    def test_planen_ueber_den_jahreswechsel_eine_transaktion_und_zurueck(self):
        gen = self.db.gen
        r = self.gut("POST", "/api/planung", {"art": "urlaub", "von": "2027-12-30", "bis": "2028-01-04"})
        self.assertEqual(self.db.gen, gen + 1)
        self.assertEqual(sorted(self.tage()), ["2027-12-30", "2028-01-03", "2028-01-04"])      # Silvester, Neujahr und das Wochenende sind frei
        self.assertEqual((r["eingetragen"], r["rueckgaengig"]["text"]), (3, "3 Tage Erholungsurlaub eingetragen."))
        self.assertEqual(self.zurueck(r)["tage"], 3)
        self.assertEqual(self.tage(), {})

    def test_planen_ein_tag_einzahl(self):
        r = self.gut("POST", "/api/planung", {"art": "gleittag", "von": "2027-02-08", "bis": "2027-02-08"})
        self.assertEqual(r["rueckgaengig"]["text"], "1 Tag Gleittag eingetragen.")

    def test_planen_fehler_schreibt_nichts(self):
        self.gut("PUT", "/api/urlaub", {"jahr": 2027, "anspruch": 30, "eigene_frei": ["2027-02-10"]})   # eigener freier Tag: Sonderurlaub scheitert am 3. Tag
        with mock.patch.object(planung, "vorschau", return_value={"gesperrt": False, "jahre": [], "uebersprungen": [],
                                                                         "neu": ["2027-02-08", "2027-02-09", "2027-02-10"]}):
            s, r = self.js("POST", "/api/planung", {"art": "sonderurlaub_tag", "von": "2027-02-08", "bis": "2027-02-10"})
        self.assertEqual(s, 400, r)
        self.assertEqual(self.tage(), {})
        self.assertFalse(rueckgaengig.offen(self.db))

    def test_planen_angespart_ueber_zwei_konten(self):
        self.db.konto_setzen(2025, 1)
        self.db.konto_setzen(2026, 5)
        self.gut("POST", "/api/planung", {"art": "angespart", "von": "2027-02-08", "bis": "2027-02-10"})
        self.assertEqual([self.tage()[t].konto for t in ("2027-02-08", "2027-02-09", "2027-02-10")], [2025, 2026, 2026])

    def test_zeitraum_loeschen_eine_transaktion_und_zurueck(self):
        self.gut("POST", "/api/planung", {"art": "urlaub", "von": "2027-02-08", "bis": "2027-02-10"})
        self.db.tag_setzen(date(2027, 2, 9), 0, 0, "urlaub", "Reise")
        gen = self.db.gen
        r = self.gut("DELETE", "/api/planung/2027-02-08_2027-02-10_urlaub")
        self.assertEqual((self.db.gen, r["geloescht"], r["rueckgaengig"]["text"]), (gen + 1, 3, "Zeitraum gelöscht."))
        self.assertEqual(self.zurueck(r)["tage"], 3)
        t = self.tage()["2027-02-09"]
        self.assertEqual((t.art, t.notiz), ("urlaub", "Reise"))

    def test_gehen_und_zurueck(self):
        konfig.setzen({"regelzeit_an": False})                  # 00:00–00:01 läge sonst ab regeln.KAPPZEIT_AB vor der Regelarbeitszeit (Kappzeit)
        self.addCleanup(konfig.zuruecksetzen)
        heute = date.today().isoformat()
        self.gut("PUT", "/api/tag", {"datum": heute, "notiz": "vorher"})
        self.gut("POST", "/api/stempel", {"aktion": "start", "art": "dst", "beginn": "00:00"})
        alt = self.db.stempel_lesen()
        r = self.gut("POST", "/api/stempel", {"aktion": "stop", "ende": "00:01", "pause": 0})
        self.assertRegex(r["rueckgaengig"]["text"], r"^Gehen um \d\d:\d\d Uhr gebucht · 00:01 Std\.$")
        self.assertEqual(self.tage()[heute].dst, 1)
        self.zurueck(r)
        t = self.tage()[heute]
        self.assertEqual((t.dst, t.kommen, t.notiz), (0, -1, "vorher"))
        self.assertEqual(self.db.stempel_lesen(), alt)                                          # die Uhr läuft mit altem Start und alter Art weiter

    def test_gehen_zurueck_neue_uhr_laeuft_409(self):
        self.gut("POST", "/api/stempel", {"aktion": "start", "art": "ho", "beginn": "00:00"})
        r = self.gut("POST", "/api/stempel", {"aktion": "stop", "ende": "00:01", "pause": 0})
        self.db.stempel_setzen("ho", datetime.combine(date.today(), datetime.min.time()))     # Uhr ohne neues Rückgängig (wie von einem anderen Faden)
        self.assertEqual(self.js("POST", "/api/rueckgaengig", {"id": r["rueckgaengig"]["id"]})[0], 409)

    def test_kommen_und_zurueck_tag_wie_vorher(self):
        heute = date.today().isoformat()
        self.gut("PUT", "/api/tag", {"datum": heute, "kommen": "00:00", "gehen": "00:01", "pause": "0:00", "notiz": "vorher"})
        vorher, saetze = self.tage()[heute], self.db.saetze()
        r = self.gut("POST", "/api/stempel", {"aktion": "start", "art": "dst", "beginn": "00:02"})
        self.assertRegex(r["rueckgaengig"]["text"], r"^Kommen um 00:02 Uhr gebucht · Büro\.$")
        self.assertEqual(self.zurueck(r), {"ok": True, "tage": 0})
        self.assertIsNone(self.db.stempel_lesen())                                              # kein offener Stempel
        self.assertEqual(self.tage()[heute], vorher)
        ohne_uhr = lambda s: {k: v for k, v in s.items() if k != UHR_SATZ}                    # seit Sync-Format 13 wandert die Uhr: nur ihr Satz ändert sich
        self.assertEqual(ohne_uhr(self.db.saetze()), ohne_uhr(saetze))
        self.assertEqual(json.loads(self.db.saetze()[UHR_SATZ]["wert"]["v"]).keys(), {"beendet"})   # Kommen und zurück: Stopp dieser Uhr, sie steht überall still
        self.assertFalse(self.gut("GET", "/api/stempel")["laeuft"])

    def test_kommen_zurueck_leerer_tag_bleibt_leer(self):
        r = self.gut("POST", "/api/stempel", {"aktion": "start", "art": "ho", "beginn": "00:00"})
        self.assertEqual(r["rueckgaengig"]["text"], "Kommen um 00:00 Uhr gebucht · Homeoffice.")
        self.zurueck(r)
        self.assertEqual((self.tage(), self.db.stempel_lesen()), ({}, None))

    def test_kommen_zurueck_uhr_inzwischen_anders_409(self):
        r = self.gut("POST", "/api/stempel", {"aktion": "start", "art": "ho", "beginn": "00:00"})
        self.db.stempel_setzen("dst", datetime.combine(date.today(), datetime.min.time()))     # gleicher Beginn, anderer Ort
        self.assertEqual(self.js("POST", "/api/rueckgaengig", {"id": r["rueckgaengig"]["id"]})[0], 409)
        self.assertEqual(self.db.stempel_lesen()["art"], "dst")
        self.gut("POST", "/api/stempel", {"aktion": "verwerfen"})
        r = self.gut("POST", "/api/stempel", {"aktion": "start", "art": "ho", "beginn": "00:00"})
        self.db.stempel_loeschen()                                                              # inzwischen verworfen
        self.assertEqual(self.js("POST", "/api/rueckgaengig", {"id": r["rueckgaengig"]["id"]})[0], 409)

    def test_kommen_ersetzt_gehen_und_fehler_laesst_es_stehen(self):
        self.gut("POST", "/api/stempel", {"aktion": "start", "art": "ho", "beginn": "00:00"})
        gehen = self.gut("POST", "/api/stempel", {"aktion": "stop", "ende": "00:01", "pause": 0})
        kommen = self.gut("POST", "/api/stempel", {"aktion": "start", "art": "ho", "beginn": "00:02"})
        self.assertEqual(self.js("POST", "/api/rueckgaengig", {"id": gehen["rueckgaengig"]["id"]})[0], 410)   # eine Stufe
        self.assertEqual(self.js("POST", "/api/stempel", {"aktion": "start", "art": "ho"})[0], 400)          # läuft schon: nichts gemerkt
        self.zurueck(kommen)
        self.assertIsNone(self.db.stempel_lesen())

    def test_kommen_zurueck_kein_geist_auf_anderem_geraet(self):
        """Kommen und Rückgängig: Das andere Gerät sieht danach keine Uhr und keinen Konflikt; seit Sync-Format 13 geht nur der Satz der Uhr
        (Löschmarke) hinaus, die Tage bleiben, wie sie waren."""
        from daten.db import Db
        heute = date.today()
        anderes = Db(os.path.join(self.ordner, "anderes.db"), "b" * 16)
        self.gut("PUT", "/api/tag", {"datum": heute.isoformat(), "ho": "1:00"})
        sync.zusammenfuehren(anderes, self.db.saetze())
        saetze = self.db.saetze()
        r = self.gut("POST", "/api/stempel", {"aktion": "start", "art": "ho", "beginn": "00:00"})
        self.zurueck(r)
        self.assertEqual({k: v for k, v in self.db.saetze().items() if k != UHR_SATZ}, saetze)
        self.assertEqual(sync.zusammenfuehren(anderes, self.db.saetze())["konflikte"], 0)
        self.assertIsNone(anderes.stempel_lesen())
        self.assertEqual([t.ho for t in anderes.tage_alle()], [60])

    def test_ende_schliesst_das_fenster(self):
        r = self.gut("PUT", "/api/tag", {"datum": "2027-02-08", "ho": "8:00"})
        self.assertTrue(rueckgaengig.offen(self.db))
        self.assertEqual(self.gut("POST", "/api/rueckgaengig/ende", {"id": "0" * 16}), {"ok": True})    # fremde Kennung schließt nichts
        self.assertTrue(rueckgaengig.offen(self.db))
        self.gut("POST", "/api/rueckgaengig/ende", {"id": r["rueckgaengig"]["id"]})
        self.assertFalse(rueckgaengig.offen(self.db))

    def test_sammel_import_ohne_rueckgaengig(self):
        r = self.gut("POST", "/api/tage", {"tage": [{"datum": "2027-02-09", "ho": "8:00"}]})
        self.assertNotIn("rueckgaengig", r)

    def test_jetzt_synchronisieren_schliesst_das_fenster_die_rueckkehr_wartet(self):
        self.gut("PUT", "/api/tag", {"datum": "2027-02-08", "ho": "8:00"})
        with mock.patch.object(sync, "synchronisieren") as lauf:
            self.js("POST", "/api/abgleich/jetzt", {"automatik": True})                        # Rückkehr in die App: wartet wie die Automatik
            self.assertEqual(lauf.call_count, 0)
            self.assertTrue(rueckgaengig.offen(self.db))
            self.js("POST", "/api/abgleich/jetzt", {})                                         # Tipp der Person: Fenster zu, dann synchronisieren
            self.assertEqual(lauf.call_count, 1)
        self.assertFalse(rueckgaengig.offen(self.db))

    def test_automatik_wartet_auf_rueckgaengig(self):
        self.gut("PUT", "/api/tag", {"datum": "2027-02-08", "ho": "8:00"})
        self.assertEqual(self.automatik("desktop")[0], 0)
        rueckgaengig.verwerfen(self.db)
        self.assertGreater(self.automatik("desktop")[0], 0)

    def test_fremde_automatik_zaehlt_nicht(self):
        """Eine nie angehaltene Automatik eines anderen Tests (anderer Faden, andere Datenbank) darf die Zählung nicht verfälschen: sonst war
        „wartet auf Rückgängig“ unter Last rot (1 != 0), weil der Ersatz von sync.automatik_schritt für den ganzen Prozess gilt."""
        self.gut("PUT", "/api/tag", {"datum": "2027-02-08", "ho": "8:00"})
        fremd = threading.Event()
        andere = tempfile.mkdtemp()
        fremder = threading.Thread(target=server._lokale_automatik, args=(Db(os.path.join(andere, "x.db")), andere, fremd, 0.01), daemon=True)
        self.addCleanup(fremd.set)
        with mock.patch.dict(os.environ, HO_PLATTFORM="desktop", HO_OHNE_UPDATE="1"):
            fremder.start()
            self.assertEqual(self.automatik("desktop")[0], 0)


class UpdatePruefung(MitDienst):
    """funktionen.md 8.1: GET und PUT /api/update und der Aufruf in der Automatik. Die Antwort nennt aus geraet.json nur die Update-Felder."""
    FELDER = {"verfuegbar", "an", "zuletzt", "neueste", "eigene", "neuer", "auto", "bereit", "fehler", "installiert", "art"}   # seit 08.12.2026 mit Selbst-Update

    def test_lesen_und_schalten(self):
        r = self.gut("GET", "/api/update")
        self.assertEqual(set(r), self.FELDER)
        self.assertEqual((r["verfuegbar"], r["an"], r["neuer"]), (False, True, False))          # Plattform server ohne Anmeldedienst: fragt nie
        self.assertEqual(self.js("PUT", "/api/update", {"an": False})[0], 403)                 # und schaltet nichts (Sicherheitsprüfung N2)
        with mock.patch.dict(os.environ, HO_PLATTFORM="desktop"):
            r = self.gut("PUT", "/api/update", {"an": False})
        self.assertEqual((set(r), r["an"]), (self.FELDER, False))
        self.assertIs(sicherung.geraet_lesen(self.ordner)["update_pruefen"], False)
        self.assertIs(self.gut("GET", "/api/update")["an"], False)                             # nicht aus dem Antwort-Merker

    def test_verfuegbar_nur_windows_und_android(self):
        for plattform, erwartet in (("desktop", True), ("android", True), ("browser", False)):
            with self.subTest(plattform=plattform), mock.patch.dict(os.environ, HO_PLATTFORM=plattform):
                self.assertIs(self.gut("GET", "/api/update")["verfuegbar"], erwartet)

    def admin(self, methode, pfad, daten=None, admin=True):
        """Anfrage wie hinter dem Anmeldedienst (Plattform server, HO_ANMELDEDIENST=1) mit dessen Admin-Kopf: True "1", False "0" (Person ohne
        Admin-Recht), None ohne Kopf (z. B. der interne Anschluss) -> (Status, Antwort)."""
        from routen import eingabe
        self.addCleanup(eingabe.SERVER_ADMIN.clear)                                     # der Merker gilt für den ganzen Prozess
        kopf = {"Content-Type": "application/json", **({} if admin is None else {"X-Zeiterfassung-Admin": "1" if admin else "0"})}
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            with mock.patch.dict(os.environ, HO_PLATTFORM="server", HO_ANMELDEDIENST="1"):
                c.request(methode, pfad, body=json.dumps(daten).encode() if daten is not None else None, headers=kopf)
                r = c.getresponse()
                return r.status, json.loads(r.read())
        finally:
            c.close()

    def test_server_nur_fuer_admins_hinter_dem_anmeldedienst(self):
        """Entscheidung des Entwicklers 06.12.2026: Server (Docker) fragt wie Windows und Android, aber nur für Admins. Die Rolle meldet nur der
        Anmeldedienst (Kopf X-Zeiterfassung-Admin, den er aus dem Browser verwirft); ohne ihn (HO_ANMELDEDIENST) gilt der Kopf nicht."""
        self.assertIs(self.admin("GET", "/api/update")[1]["verfuegbar"], True)
        self.assertEqual(self.admin("GET", "/api/update", admin=False)[1]["verfuegbar"], False)
        self.assertEqual(self.admin("PUT", "/api/update", {"an": False}, admin=False)[0], 403)
        self.assertIs(sicherung.geraet_lesen(self.ordner)["update_pruefen"], True)
        self.assertEqual(self.admin("PUT", "/api/update", {"an": False}), (200, {**self.admin("GET", "/api/update")[1], "an": False}))
        self.assertIs(sicherung.geraet_lesen(self.ordner)["update_pruefen"], False)
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)              # ohne Anmeldedienst zählt der Kopf nicht
        c.request("GET", "/api/update", headers={"X-Zeiterfassung-Admin": "1"})
        self.assertIs(json.loads(c.getresponse().read())["verfuegbar"], False)
        c.close()

    def test_server_hinweis_in_zu_tun_nur_fuer_admins(self):
        """update-da mit „Jetzt aktualisieren“ zur Zip des Servers nur für Admins; andere Personen sehen ihn nicht."""
        sicherung.geraet_aendern(self.ordner, update_neueste="29991231.2359")
        ids = lambda admin: {e["id"]: e for e in self.admin("GET", "/api/zutun", admin=admin)[1]["eintraege"]}
        with mock.patch("urheber.VERSION", "20261201.1742"), mock.patch.object(update, "VERSION", "20261201.1742"):
            e = ids(True)["update-da"]
            self.assertEqual((e["knopf"], e["ziel"]), ("Jetzt aktualisieren", update.DOWNLOAD["server"]))
            self.assertNotIn("update-da", ids(False))
            self.assertNotIn("update-da", {e["id"] for e in self.gut("GET", "/api/zutun")["eintraege"]})   # Server ohne Anmeldedienst

    def test_server_automatik_fragt_nur_nach_einem_admin_und_abschalten_wirkt(self):
        """Die Abfrage läuft im Hintergrund des Dienstes der Person. Auf dem Server erst, wenn eine Anfrage des Admins kam; aus = keine Anfrage an GitHub."""
        self.admin("GET", "/api/update", admin=False)
        self.assertEqual(self.automatik("server")[1], 0)
        self.admin("GET", "/api/update")
        self.assertGreater(self.automatik("server")[1], 0)
        self.assertIs(self.admin("GET", "/api/update", admin=None)[1]["verfuegbar"], False)   # ohne Kopf: kein Admin, aber die Automatik pausiert nicht
        self.assertGreater(self.automatik("server")[1], 0)
        gefragt = []
        with mock.patch.object(update.pruefen, "__defaults__", (lambda a: gefragt.append(a) or (200, b'{"tag_name": "v20261201.1742"}'),)), \
                mock.patch.dict(os.environ, HO_PLATTFORM="server", HO_ANMELDEDIENST="1", HO_OHNE_UPDATE=""), mock.patch("urheber.VERSION", "20261201.1742"):
            sicherung.geraet_aendern(self.ordner, update_pruefen=False)
            server._update_pruefen(self.ordner, date(2026, 12, 6))
            self.assertEqual(gefragt, [])
            sicherung.geraet_aendern(self.ordner, update_pruefen=True)
            server._update_pruefen(self.ordner, date(2026, 12, 6))
            self.assertEqual(gefragt, [update.RELEASE_API])
        self.admin("GET", "/api/update", admin=False)                                    # Rolle entzogen („0“ vom Anmeldedienst): wieder still
        self.assertEqual(self.automatik("server")[1], 0)

    def test_schalten_nur_an_oder_aus(self):
        for wert in ("ja", 1, 0, None, [True], {"an": True}):
            with self.subTest(wert=wert):
                self.assertEqual(self.admin("PUT", "/api/update", {"an": wert})[0], 400)
        self.assertIs(sicherung.geraet_lesen(self.ordner)["update_pruefen"], True)

    def test_nicht_ueber_den_fern_anschluss(self):
        klasse = self.httpd.RequestHandlerClass
        with mock.patch.object(klasse, "fern", True), mock.patch.object(klasse, "_zugang_pruefen", return_value=False), \
                mock.patch.dict(server.anschluesse._oberflaeche, dienst=self.httpd), mock.patch.dict(os.environ, HO_PLATTFORM="desktop"):
            self.assertEqual(self.js("PUT", "/api/update", {"an": False})[0], 403)
            self.assertIs(self.gut("GET", "/api/update")["verfuegbar"], False)
        self.assertIs(sicherung.geraet_lesen(self.ordner)["update_pruefen"], True)

    def test_automatik_fragt_nur_auf_windows_und_android(self):
        for plattform, erwartet in (("desktop", True), ("android", True), ("server", False), ("browser", False)):
            with self.subTest(plattform=plattform):
                self.assertEqual(self.automatik(plattform)[1] > 0, erwartet)

    def test_pruefstaende_fragen_nie(self):
        """Tests, Design-Prüfung, Testserver und Ablauf-Prüfung fragen nie echt bei GitHub (Auftrag 06.12.2026): Die Prüf-Starter setzen
        HO_OHNE_UPDATE=1, und ein Stand mit Prüfversion fragt ohnehin nicht (seine Nummer liegt über jedem Release, der Hinweis käme nie)."""
        self.admin("GET", "/api/update")                                                  # der Dienst des Admins hinter dem Anmeldedienst
        gefragt = []
        with mock.patch.object(update.pruefen, "__defaults__", (lambda a: gefragt.append(a) or (200, b"{}"),)):
            for umgebung, version in (({"HO_OHNE_UPDATE": "1"}, "20261201.1742"), ({"HO_OHNE_UPDATE": ""}, server.urheber.PRUEFVERSION)):
                with self.subTest(umgebung=umgebung, version=version), mock.patch("urheber.VERSION", version), \
                        mock.patch.dict(os.environ, HO_PLATTFORM="server", HO_ANMELDEDIENST="1", **umgebung):
                    self.assertTrue(server.SERVER_ADMIN.is_set())
                    server._update_pruefen(self.ordner, date(2026, 12, 6))
            self.assertEqual(gefragt, [])

    def test_pruef_starter_setzen_den_schalter(self):
        """Jeder Starter von Prüfläufen setzt HO_OHNE_UPDATE=1 für alles, was er startet (auch den Anmeldedienst und seine Dienste)."""
        wurzel = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
        for datei in ("tests_laufen.py", "pruef_design.py", "werkzeuge/pruefen/testserver.py", "werkzeuge/pruefen/ablauf_pruefen.py",
                      "werkzeuge/pruefen/pruef_windows_app.py"):
            with self.subTest(datei=datei):
                if not os.path.isfile(os.path.join(wurzel, datei)):
                    self.skipTest("fehlt in der Weitergabe-Kopie")
                with open(os.path.join(wurzel, datei), encoding="utf-8") as f:
                    self.assertIn('"HO_OHNE_UPDATE": "1"', f.read())

    def test_fehler_der_pruefung_haelt_die_automatik_nicht_an(self):
        schritte, gefragt = self.automatik("desktop", RuntimeError("kaputt"))
        self.assertGreater(gefragt, 0)
        self.assertGreater(schritte, 0)


class Nachweiskopf(MitDienst):
    """GET und PUT /api/nachweiskopf (funktionen.md 3): drei Texte je höchstens 80 Zeichen, Fehler 400 ohne Schreiben."""
    LEER = {"name": "", "arbeitgeber": "", "personalnummer": "", "ort": "", "datum": "", "zweite": "", "vorgesetzt": ""}

    def test_lesen_und_setzen(self):
        self.assertEqual(self.gut("GET", "/api/nachweiskopf"), self.LEER)
        self.assertEqual(self.gut("PUT", "/api/nachweiskopf", {"name": " Erika Muster ", "personalnummer": "4711"}),
                         {**self.LEER, "name": "Erika Muster", "personalnummer": "4711"})
        self.assertEqual(self.gut("PUT", "/api/nachweiskopf", {"arbeitgeber": "Beispiel GmbH"})["name"], "Erika Muster")   # fehlende Felder bleiben
        self.assertEqual(self.gut("GET", "/api/nachweiskopf")["arbeitgeber"], "Beispiel GmbH")

    def test_ungueltig_400_nichts_geschrieben(self):
        for daten in ({"name": "x" * 81}, {"name": 5}, {"name": None}, {"x": "a"}, ["name"], {"name": "a", "personalnummer": ["1"]}):
            with self.subTest(daten=str(daten)[:40]):
                self.assertEqual(self.js("PUT", "/api/nachweiskopf", daten)[0], 400)
        self.assertEqual(self.gut("GET", "/api/nachweiskopf"), self.LEER)
        self.assertEqual(self.gut("PUT", "/api/nachweiskopf", {"name": "x" * 80})["name"], "x" * 80)       # Grenze selbst geht


class Einrichtung(MitDienst):
    """GET und PUT /api/einrichtung (funktionen.md 6.1): zeigen nur bei leerer Datenbank ohne Synchronisierung und ohne gemerkten Stand."""

    def zeigen(self) -> bool:
        """Antwort von GET /api/einrichtung."""
        return self.gut("GET", "/api/einrichtung")["zeigen"]

    def test_erster_start_zeigt(self):
        self.assertIs(self.zeigen(), True)

    def test_fertig_und_uebersprungen(self):
        for stand in ("fertig", "uebersprungen"):
            with self.subTest(stand=stand):
                self.gut("PUT", "/api/einrichtung", {"stand": stand})
                self.assertIs(self.zeigen(), False)
                self.assertEqual(self.db.einrichtung_stand(), stand)

    def test_unbekannter_stand_400(self):
        for daten in ({"stand": ""}, {"stand": "offen"}, {"stand": True}, {}, ["fertig"]):
            with self.subTest(daten=daten):
                self.assertEqual(self.js("PUT", "/api/einrichtung", daten)[0], 400)
        self.assertIs(self.zeigen(), True)

    def test_mit_tagen_oder_sync_nicht(self):
        self.gut("PUT", "/api/tag", {"datum": "2031-02-03", "ho": "8:00"})
        self.assertIs(self.zeigen(), False)
        self.gut("PUT", "/api/tag", {"datum": "2031-02-03", "ho": ""})
        self.assertIs(self.zeigen(), True)                                   # nicht gemerkt: hängt an der Datenbank und an geraet.json
        sicherung.geraet_aendern(self.ordner, github_repo="nutzer/zeiten")
        self.assertIs(self.zeigen(), False)

    def test_werkseinstellungen_zeigen_wieder(self):
        self.gut("PUT", "/api/einrichtung", {"stand": "fertig"})
        self.gut("POST", "/api/werkseinstellungen", {"bestaetigt": True})
        self.assertIs(self.zeigen(), True)

    def test_nicht_im_sync(self):
        self.gut("PUT", "/api/einrichtung", {"stand": "fertig"})
        self.assertNotIn(("meta", "einrichtung"), self.db.saetze())          # gilt je Gerät


class WerkseinstellungenMitUhr(MitDienst):
    """Uhr-Sync (Auftrag 16.12.2026, Punkt 5): Nach den Werkseinstellungen bleibt keine laufende Uhr und kein Satz der Uhr (laufend, verdrängt,
    Pause), sonst ginge er beim nächsten Synchronisieren wieder hinaus. Nachweis-Test: Das Zurücksetzen spielt eine leere Datenbank ein."""

    def test_keine_uhr_und_keine_saetze(self):
        jetzt = datetime(2033, 5, 2, 8, 0).astimezone()
        stempel.start(self.db, "ho", jetzt)
        stempel.stop(self.db, jetzt + timedelta(hours=2), als_pause=True)
        stempel.start(self.db, "ho", jetzt + timedelta(hours=3))
        self.db.meta_setzen(stempel.VERWORFEN_META, stempel.verworfen_text([{"art": "dst", "start": jetzt, "gemeldet": jetzt}]))
        self.assertTrue({UHR_SATZ, ("meta", stempel.PAUSE_META), ("meta", stempel.VERWORFEN_META)} <= set(self.db.saetze()))
        self.gut("POST", "/api/werkseinstellungen", {"bestaetigt": True})
        self.assertIsNone(self.db.stempel_lesen())
        self.assertEqual({k for k in self.db.saetze() if k[1] in (stempel.UHR_META, stempel.PAUSE_META, stempel.VERWORFEN_META)}, set())
        self.assertEqual([self.db.meta_lesen(k) for k in (stempel.UHR_META, stempel.PAUSE_META, stempel.VERWORFEN_META)], [None] * 3)


class DemoAngebot(MitDienst):
    """GET /api/demo mit „angebot“ (funktionen.md 6.1 und 6.4): leere App, keine Synchronisierung, Vorlage gewählt oder Einrichtung übersprungen."""

    def angebot(self) -> bool:
        """Feld angebot von GET /api/demo."""
        return self.gut("GET", "/api/demo")["angebot"]

    def test_erst_nach_vorlage(self):
        self.assertIs(self.angebot(), False)
        self.gut("POST", "/api/profile/wahl", {"name": next(iter(konfig.PROFILE_FEST))})
        self.assertIs(self.angebot(), True)

    def test_nach_ueberspringen(self):
        self.gut("PUT", "/api/einrichtung", {"stand": "uebersprungen"})
        self.assertIs(self.angebot(), True)

    def test_nicht_mit_tagen_oder_sync(self):
        self.gut("PUT", "/api/einrichtung", {"stand": "uebersprungen"})
        self.gut("PUT", "/api/tag", {"datum": "2031-02-03", "ho": "8:00"})
        self.assertIs(self.angebot(), False)
        self.gut("PUT", "/api/tag", {"datum": "2031-02-03", "ho": ""})
        sicherung.geraet_aendern(self.ordner, github_repo="nutzer/zeiten")
        self.assertIs(self.angebot(), False)


class FeiertageJahr(MitDienst):
    """GET /api/feiertage/<J> (R4b): gesetzliche, jährliche eigene, einmalige und abgewählte Tage mit Quelle, nach Datum."""

    def liste(self, jahr: int) -> dict:
        """{Datum: (Name, Quelle, frei)} der Antwort; prüft dabei die Felder und die Reihenfolge."""
        r = self.gut("GET", f"/api/feiertage/{jahr}")
        self.assertEqual([x["datum"] for x in r], sorted(x["datum"] for x in r))
        self.assertTrue(all(set(x) == {"datum", "name", "quelle", "frei"} for x in r))
        return {x["datum"]: (x["name"], x["quelle"], x["frei"]) for x in r}

    def test_gesetzlich(self):
        r = self.liste(2027)
        self.assertEqual(r["2027-01-01"], ("Neujahr", "gesetzlich", True))
        self.assertEqual(r["2027-05-27"], ("Fronleichnam", "gesetzlich", True))
        self.assertNotIn("2027-12-24", r)                                    # Heiligabend ist ein freier Tag, kein Feiertag

    def test_eigene_und_abgewaehlte_ab_jahreswechsel(self):
        self.gut("PUT", "/api/konfig", {"werte": {"feiertage_eigen": [["12-30", "Betriebsruhe"], ["02-29", "Schalttag"]], "feiertage_aus": ["Fronleichnam"]},
                                       "modus": "ab_datum_folgend", "ab": "2027-01-01"})
        r26, r27, r28 = self.liste(2026), self.liste(2027), self.liste(2028)
        self.assertEqual(r26["2026-06-04"], ("Fronleichnam", "gesetzlich", True))
        self.assertNotIn("2026-12-30", r26)
        self.assertEqual(r27["2027-05-27"], ("Fronleichnam", "abgewaehlt", False))
        self.assertEqual(r27["2027-12-30"], ("Betriebsruhe", "jaehrlich", True))
        self.assertFalse([d for d in r27 if d.startswith("2027-02-2") or d.startswith("2027-03-01")])   # 29.02. ohne Ersatztag
        self.assertEqual(r28["2028-02-29"], ("Schalttag", "jaehrlich", True))

    def test_einmalig(self):
        self.db.jahr_setzen(2027, 30, [date(2027, 11, 2), date(2027, 11, 3)], namen={date(2027, 11, 2): "Brückentag"})
        r = self.liste(2027)
        self.assertEqual((r["2027-11-02"], r["2027-11-03"]), (("Brückentag", "einmalig", True), ("Eigener freier Tag", "einmalig", True)))   # ohne Namen wie in feiertage.liste (k1)

    def test_jahr_ausserhalb_400(self):
        for jahr in (1969, 2201):
            with self.subTest(jahr=jahr):
                self.assertEqual(self.js("GET", f"/api/feiertage/{jahr}")[0], 400)
        self.assertEqual(self.js("GET", "/api/feiertage/27")[0], 404)


START = {"ab": "2025-06-16", "ho": "300:00", "dst": "240:00", "urlaub": 12, "gleittage": 3, "krank": 4, "kind_krank": 0, "gleitzeit": "+12:30"}


class Startwerte(MitDienst):
    """GET und PUT /api/startwerte (R6, Datensatz B): Felder, Vorbelegung mit ?ab=, Löschen, Fehler 400 ohne Schreiben."""

    def test_ohne_startwerte(self):
        r = self.gut("GET", "/api/startwerte")
        self.assertEqual((r["ab"], r["ho_min"], r["gleitzeit"], r["stand_bis"]), ("", 0, "+00:00", ""))

    def test_setzen_lesen_loeschen(self):
        self.assertEqual(self.gut("PUT", "/api/startwerte", START), {"ok": True, "hinweise": []})
        r = self.gut("GET", "/api/startwerte")
        self.assertEqual((r["ab"], r["ho_min"], r["dst_min"], r["ho"], r["urlaub"], r["gleittage"], r["krank"], r["gleitzeit_min"], r["stand_bis"]),
                         ("2025-06-16", 18000, 14400, "300:00", 12, 3, 4, 750, "15.06.2025"))
        self.assertEqual(self.gut("PUT", "/api/startwerte", {"ab": ""}), {"ok": True, "hinweise": []})
        self.assertEqual(self.gut("GET", "/api/startwerte")["ab"], "")

    def test_minus_und_ohne_gleitzeit(self):
        self.gut("PUT", "/api/startwerte", {**START, "gleitzeit": "−03:15"})
        self.assertEqual(self.db.startwerte_lesen().gleitzeit_min, -195)
        self.gut("PUT", "/api/startwerte", {k: v for k, v in START.items() if k != "gleitzeit"})
        self.assertEqual(self.db.startwerte_lesen().gleitzeit_min, -195)    # ohne Feld: Konto am Vortag, also der Stand von eben

    def test_vorbelegung_schreibt_nichts_und_wird_nicht_gemerkt(self):
        self.gut("PUT", "/api/startwerte", START)
        self.assertEqual(self.gut("GET", "/api/startwerte?ab=2025-07-01")["ab"], "2025-07-01")
        self.assertEqual(self.gut("GET", "/api/startwerte")["ab"], "2025-06-16")
        self.assertEqual(self.gut("GET", "/api/startwerte?ab=2025-07-02")["ab"], "2025-07-02")

    def test_vorbelegung_ungueltig_400(self):
        morgen = (date.today() + timedelta(days=1)).isoformat()
        for ab in ("1969-12-31", "2201-01-01", "unsinn", morgen, ""):
            with self.subTest(ab=ab):
                self.assertEqual(self.js("GET", f"/api/startwerte?ab={ab}")[0], 400)

    def test_ungueltig_400_nichts_geschrieben(self):
        faelle = {"Bool": {"urlaub": True}, "Liste": {"urlaub": [1]}, "NaN": {"urlaub": float("nan")}, "1e9": {"urlaub": 1e9}, "negativ": {"krank": -1},
                  "25:99": {"ho": "25:99"}, "Text": {"dst": "8,123"}, "1969": {"ab": "1969-12-31"}, "2201": {"ab": "2201-01-01"},
                  "lang": {"ho": "1" * 500}, "Zukunft": {"ab": (date.today() + timedelta(days=1)).isoformat()}, "Gleitzeit Unsinn": {"gleitzeit": "12"},
                  "Gleitzeit zu groß": {"gleitzeit": "1000:00"}, "ohne Objekt": None,
                  "SQL": {"ab": "2031'; DROP TABLE tag;--"}, "Tag als Text": {"urlaub": "12; DROP TABLE tag"}, "ab false": {"ab": False}}
        for fall, daten in faelle.items():
            with self.subTest(fall=fall):
                s, r = self.js("PUT", "/api/startwerte", [START] if daten is None else {**START, **daten})
                self.assertEqual(s, 400, r)
                self.assertNotIn("Traceback", r["fehler"])
        self.assertIsNone(self.db.startwerte_lesen())

    def test_loeschen_nur_mit_leerem_ab(self):
        self.gut("PUT", "/api/startwerte", START)
        for daten in ({}, {"ab": False}, {"ab": None}, {"ab": 0}):
            with self.subTest(daten=daten):
                self.assertEqual(self.js("PUT", "/api/startwerte", daten)[0], 400)
        self.assertEqual(self.db.startwerte_lesen().ab, date(2025, 6, 16))

    def test_stand_vor_beginn_400_mit_meldung(self):
        self.gut("PUT", "/api/startwerte", START)
        for pfad in ("/api/gleitzeit", "/api/freizeit"):
            with self.subTest(pfad=pfad):
                s, r = self.js("PUT", pfad, {"stand": "1:00", "datum": "2025-06-15"})
                self.assertEqual((s, r["fehler"]), (400, "Datum vor Beginn der Erfassung (16.06.2025)"))


if __name__ == "__main__":
    unittest.main()
