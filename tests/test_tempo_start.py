# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Startzeit (Auftrag tempo, 30.11.2026): Jahressummen (bericht.jahr_summe) werden je Datenstand gemerkt, export.json liest die Einträge
aller Tage mit einer Abfrage. Der Zwischenspeicher muss bei jeder Änderung ungültig werden: Tag, Regeln, Profil, Abschnitte, Import,
Synchronisieren, Wiederherstellen, Werkseinstellungen. Vergleich immer mit einer frisch geöffneten Datenbank auf derselben Datei."""
import base64
import os
import shutil
import tempfile
import threading
import unittest
from datetime import date, timedelta
from unittest import mock

import server
from ausgabe import export as exportformat
from daten import konfig, sicherung, sync
from daten.db import Db
from daten.profil_nur_buero import NAME as NUR_BUERO
from kern import bericht, feiertage
from tests.speicherziel import TestZiel  # noqa: E402
from tests import vorlage  # noqa: E402
from tests import testhilfen

J = 2024                                                     # Schaltjahr
PASSWORT = "Sync-Test-2024"                               # Form aus weitergabe_bauen.PRUEFWERTE: kein Fund der Sperrliste


PLAN_TAGE = 5                                                # Montag bis Freitag


def plan_woche(heute: date) -> tuple:
    """Erste ganze Woche Montag bis Freitag nach heute ohne freie Tage (Feiertage, 24.12./31.12.), alle Tage im selben Jahr.
    Rückgabe (von, bis) als date; die Planung nimmt nur heutige und künftige Tage an, darum nie ein festes Datum."""
    von = heute + timedelta(days=7 - heute.weekday())
    while True:
        tage = [von + timedelta(days=i) for i in range(PLAN_TAGE)]
        frei = feiertage.freie_tage(von.year)
        if tage[-1].year == von.year and not any(t in frei for t in tage):
            return von, tage[-1]
        von += timedelta(days=7)


def frisch(db, j: int = J) -> dict:
    """Jahressumme aus einer neu geöffneten Datenbank auf derselben Datei (ohne jeden Zwischenspeicher)."""
    return bericht.jahr_summe(Db(db.pfad), j)


class MitDienst(unittest.TestCase):
    """Je Test ein eigener Dienst im Temp-Ordner mit zwei Arbeitstagen im Schaltjahr (29.02.) und einem am 31.12."""

    def setUp(self):
        """Dienst starten, Tage speichern; beim Aufräumen beenden und die Regeln zurücksetzen."""
        self.ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.ordner, True)
        self.httpd, self.db = server.erstellen(self.ordner, 0)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, kwargs=vorlage.SERVER_TAKT, daemon=True).start()
        self.addCleanup(konfig.laden, vorlage.frisch())
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        for datum, ho in (("2024-02-29", "8:00"), ("2024-03-04", "6:00"), ("2024-12-31", "4:00")):
            self.assertEqual(200, self.js("PUT", "/api/tag", {"datum": datum, "ho": ho, "dst": "", "art": ""})[0])

    def js(self, methode, pfad, daten=None) -> tuple:
        """Anfrage mit JSON-Kopf von der eigenen Seite; Rückgabe (Status, Antwort als Objekt)."""
        return testhilfen.json_anfrage(self.port, methode, pfad, daten)

    def gilt_nach(self, aendern, j: int = J) -> None:
        """Jahressumme merken, aendern() ausführen: danach muss die gemerkte Summe neu sein und der frisch gerechneten gleichen."""
        vorher = bericht.jahr_summe(self.db, j)
        aendern()
        nachher = bericht.jahr_summe(self.db, j)
        self.assertNotEqual(vorher, nachher, "die Änderung muss die Jahressumme ändern, sonst prüft der Test nichts")
        self.assertEqual(frisch(self.db, j), nachher)


class JahressummeGemerkt(MitDienst):
    """Treffer: Dieselbe Jahressumme wird je Datenstand, Regelstand und Tag nur einmal gerechnet."""

    def test_zweiter_abruf_rechnet_nicht_neu(self):
        """Zweimal jahr_summe ohne Änderung: regeln.summe läuft nur einmal (Startseite fragt das Jahr mehrfach ab)."""
        bericht.jahr_summe(Db(self.db.pfad), J)              # Regeln und Datei einmal warm, damit nur das Merken zählt
        with mock.patch.object(bericht, "summe", wraps=bericht.summe) as gezaehlt:
            erste = bericht.jahr_summe(self.db, J)
            zweite = bericht.jahr_summe(self.db, J)
        self.assertEqual(1, gezaehlt.call_count)
        self.assertEqual(erste, zweite)

    def test_jahr_rechnet_jeden_monat_einmal(self):
        """Seite Jahr (Monate, Urlaubsstand, Prognose): jeder Monat und das Jahr laufen höchstens einmal durch summe, nicht je Teil neu."""
        bericht.jahr(Db(self.db.pfad), J)
        with mock.patch.object(bericht, "summe", wraps=bericht.summe) as gezaehlt:
            bericht.jahr(self.db, J)
        zeitraeume = [(a.args[3], a.args[4], a.kwargs.get("stichtag")) for a in gezaehlt.call_args_list]
        self.assertEqual(len(zeitraeume), len(set(zeitraeume)), "derselbe Zeitraum zweimal gerechnet")
        self.assertEqual(frisch(self.db), bericht.jahr_summe(self.db, J))

    def test_jahre_getrennt(self):
        """Jahreswechsel: J und J+1 haben eigene Einträge im Zwischenspeicher, beide wie frisch gerechnet."""
        self.assertEqual(frisch(self.db, J), bericht.jahr_summe(self.db, J))
        self.assertEqual(frisch(self.db, J + 1), bericht.jahr_summe(self.db, J + 1))
        self.assertNotEqual(bericht.jahr_summe(self.db, J), bericht.jahr_summe(self.db, J + 1))

    def test_rueckgabe_aendert_den_speicher_nicht(self):
        """Wer das Ergebnis verändert, verändert nicht den gemerkten Wert."""
        s = bericht.jahr_summe(self.db, J)
        s["ho_min"] = -1
        self.assertEqual(frisch(self.db), bericht.jahr_summe(self.db, J))

    def test_vorschau_der_planung_bleibt_getrennt(self):
        """Die Vorschau der Planung rechnet mit Plan-Tagen im Speicher (planung._MitPlan): Ihre Summen gelangen nie in den Zwischenspeicher der
        Datenbank, und die gemerkten Summen der Datenbank nie in die Vorschau."""
        von, bis = plan_woche(date.today())
        jetzt = von.year
        vorher = bericht.urlaub_stand(self.db, jetzt)["genommen"]
        plan = {"art": "urlaub", "von": von.isoformat(), "bis": bis.isoformat(), "angespart": 0}
        s, v = self.js("POST", "/api/planung/vorschau", plan)
        self.assertEqual(200, s, v)
        self.assertEqual(vorher, bericht.urlaub_stand(self.db, jetzt)["genommen"])
        self.assertEqual(frisch(self.db, jetzt), bericht.jahr_summe(self.db, jetzt))
        jahr = next(x for x in v["jahre"] if x["jahr"] == jetzt)
        self.assertEqual(5, jahr["vor"] - jahr["nach"], "die Vorschau zählt die fünf Plan-Tage")

    def test_plan_woche_liegt_in_der_zukunft_ohne_freie_tage(self):
        """Die Plan-Woche des Tests liegt nach heute, im selben Jahr und ohne Feiertag, auch kurz vor Weihnachten und zum Jahreswechsel."""
        for heute in (date(2026, 12, 15), date(2026, 12, 28), date(2026, 7, 15), date(2028, 2, 25)):
            von, bis = plan_woche(heute)
            frei = feiertage.freie_tage(von.year)
            with self.subTest(heute=heute):
                self.assertGreater(von, heute)
                self.assertEqual((0, von.year), (von.weekday(), bis.year))
                self.assertEqual(PLAN_TAGE - 1, (bis - von).days)
                self.assertFalse([von + timedelta(days=i) for i in range(PLAN_TAGE) if von + timedelta(days=i) in frei])

    def test_anderer_tag_rechnet_neu(self):
        """Das Datum gehört zum Schlüssel: summe plant ab heute (stichtag), am nächsten Tag gilt ein anderer Stand."""
        bericht.jahr_summe(self.db, J)
        morgen = date.today() + timedelta(days=1)
        with mock.patch.object(bericht, "date", wraps=date) as d, mock.patch.object(bericht, "summe", wraps=bericht.summe) as gezaehlt:
            d.today.return_value = morgen
            bericht.jahr_summe(self.db, J)
        self.assertEqual(1, gezaehlt.call_count)

    def test_anderer_regelstand_rechnet_neu(self):
        """Der Regelstand gehört zum Schlüssel: Regeln liegen im Modul konfig, nicht nur in der Datei (z. B. die Demo, die nicht schreibt)."""
        bericht.jahr_summe(self.db, J)
        with mock.patch.object(konfig, "regelstand_nr", return_value=konfig.regelstand_nr() + 1000), \
                mock.patch.object(bericht, "summe", wraps=bericht.summe) as gezaehlt:
            bericht.jahr_summe(self.db, J)
            bericht._monat_summe(self.db, J, 2)
        self.assertEqual(2, gezaehlt.call_count)


class JahressummeUngueltig(MitDienst):
    """Jede Art von Änderung macht die gemerkte Jahressumme ungültig."""

    def test_tag(self):
        """Ein weiterer Tag im Jahr."""
        self.gilt_nach(lambda: self.js("PUT", "/api/tag", {"datum": "2024-03-05", "ho": "7:00", "dst": "", "art": ""}))

    def test_tag_auf_0_minuten(self):
        """Grenzfall 0 Minuten: Der Tag 29.02. wird geleert (gelöscht)."""
        self.gilt_nach(lambda: self.js("PUT", "/api/tag", {"datum": "2024-02-29", "ho": "", "dst": "", "art": ""}))

    def test_tag_am_jahresende(self):
        """Jahreswechsel: Änderung am 31.12. gilt im Jahr, das Folgejahr bleibt gleich und stimmt."""
        folge = bericht.jahr_summe(self.db, J + 1)
        self.gilt_nach(lambda: self.js("PUT", "/api/tag", {"datum": "2024-12-31", "ho": "", "dst": "9:00", "art": ""}))
        self.assertEqual(folge, bericht.jahr_summe(self.db, J + 1))
        self.assertEqual(frisch(self.db, J + 1), bericht.jahr_summe(self.db, J + 1))

    def test_regeln(self):
        """Wochenstunden unter Einstellungen › Arbeitszeit (rückwirkend): das Soll des Jahres ändert sich."""
        self.gilt_nach(lambda: self.assertEqual(200, self.js("PUT", "/api/konfig", {"werte": {"wochenstunden": 20}, "modus": "rueckwirkend"})[0]))

    def test_profil(self):
        """Profil wählen (Nur Büro): andere Regeln ab heute, also im laufenden Jahr."""
        jetzt = date.today().year
        self.assertEqual(200, self.js("PUT", "/api/tag", {"datum": f"{jetzt}-01-02", "ho": "8:00", "dst": "", "art": ""})[0])
        self.gilt_nach(lambda: self.assertEqual(200, self.js("POST", "/api/profile/wahl", {"name": NUR_BUERO})[0]), jetzt)

    def test_abschnitt_teilzeit(self):
        """Abschnitt Teilzeit im Jahr."""
        abschnitt = {"von": "2024-01-01", "bis": "2024-12-31", "wochenstunden": 20, "art": "teilzeit", "arbeitstage": "Mo,Di,Mi,Do,Fr"}
        self.gilt_nach(lambda: self.assertEqual(200, self.js("POST", "/api/abschnitt", abschnitt)[0]))

    def test_abschnitt_elternzeit(self):
        """Abschnitt Elternzeit (0 Stunden) über den Jahreswechsel."""
        abschnitt = {"von": "2024-06-01", "bis": "2025-01-31", "wochenstunden": 0, "art": "elternzeit", "arbeitstage": ""}
        self.gilt_nach(lambda: self.assertEqual(200, self.js("POST", "/api/abschnitt", abschnitt)[0]))

    def test_import(self):
        """Import mehrerer Tage (POST /api/tage)."""
        tage = [{"datum": "2024-05-06", "ho": "", "dst": "7:00", "art": ""}, {"datum": "2024-05-07", "ho": "", "dst": "", "art": "urlaub"}]
        self.gilt_nach(lambda: self.assertEqual(200, self.js("POST", "/api/tage", {"tage": tage})[0]))

    def test_wiederherstellen(self):
        """Wiederherstellen aus einer Datei mit anderen Tagen."""
        andere = os.path.join(tempfile.mkdtemp(), "andere.db")
        Db(andere).tag_setzen(date(2024, 7, 1), 300, 0, "", "")
        with open(andere, "rb") as f:
            daten = base64.b64encode(f.read()).decode()
        self.gilt_nach(lambda: self.assertEqual(200, self.js("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "daten": daten})[0]))

    def test_werkseinstellungen(self):
        """Werkseinstellungen: danach leer."""
        self.gilt_nach(lambda: self.assertEqual(200, self.js("POST", "/api/werkseinstellungen", {"bestaetigt": True})[0]))

    def test_startwerte(self):
        """Startwerte (Erfassung gültig ab 01.03., Start-HO 10:00): Die Jahressumme rechnet ab „ab“ mit dem Stand bis zum Vortag (Prüferbefund
        Runde 1: dieser Schreibweg war nicht abgedeckt)."""
        werte = {"ab": "2024-03-01", "ho": "10:00", "dst": "0:00", "urlaub": 0, "gleittage": 0, "krank": 0, "kind_krank": 0}
        self.gilt_nach(lambda: self.assertEqual(200, self.js("PUT", "/api/startwerte", werte)[0]))

    def test_eigener_freier_tag(self):
        """Eigener freier Tag (Di 05.03.) unter Urlaub: Das Soll des Jahres sinkt."""
        self.gilt_nach(lambda: self.assertEqual(200, self.js("PUT", "/api/urlaub", {"jahr": J, "eigene_frei": ["2024-03-05"]})[0]))

    def test_papierkorb_wiederherstellen(self):
        """Tag 04.03. geleert (liegt im Papierkorb), dann zurückgeholt: Die Jahressumme hat den Tag wieder."""
        self.assertEqual(200, self.js("PUT", "/api/tag", {"datum": "2024-03-04", "ho": "", "dst": "", "art": ""})[0])
        nr = next(e["id"] for e in self.js("GET", "/api/papierkorb")[1]["eintraege"] if e["datum"] == "2024-03-04")
        self.gilt_nach(lambda: self.assertEqual(200, self.js("POST", "/api/papierkorb/wiederherstellen", {"id": nr})[0]))


class JahressummeNachSync(unittest.TestCase):
    """Synchronisieren: Ein Tag von einem anderen Gerät macht die gemerkte Jahressumme ungültig."""

    def setUp(self):
        """Zwei Geräte mit gleichem Passwort und gemeinsamem Ziel."""
        self.runden, sicherung.RUNDEN = sicherung.RUNDEN, sicherung.RUNDEN_MIN
        self.addCleanup(setattr, sicherung, "RUNDEN", self.runden)
        t = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, t, True)
        self.ziel = TestZiel("drive")
        self.oa, self.ob = os.path.join(t, "a"), os.path.join(t, "b")
        for o in (self.oa, self.ob):
            os.makedirs(o)
            sicherung.passwort_setzen(o, PASSWORT)
        self.a, self.b = (Db(os.path.join(o, "zeiterfassung.db"), sicherung.geraet_lesen(o)["geraet"]) for o in (self.oa, self.ob))

    def test_tag_vom_anderen_geraet(self):
        """B trägt einen Tag ein, A holt ihn per Sync: A rechnet die Jahressumme neu."""
        self.a.tag_setzen(date(2024, 2, 29), 480, 0, "", "")
        sync.synchronisieren(self.a, self.oa, self.ziel, PASSWORT)
        sync.synchronisieren(self.b, self.ob, self.ziel, PASSWORT)
        vorher = bericht.jahr_summe(self.a, J)
        self.b.tag_setzen(date(2024, 3, 1), 360, 0, "", "")
        sync.synchronisieren(self.b, self.ob, self.ziel, PASSWORT)
        sync.synchronisieren(self.a, self.oa, self.ziel, PASSWORT)
        nachher = bericht.jahr_summe(self.a, J)
        self.assertNotEqual(vorher, nachher)
        self.assertEqual(frisch(self.a), nachher)


class ExportEinmalLesen(unittest.TestCase):
    """export.json: Die gemerkten Einträge aller Tage kommen mit wenigen Abfragen, nicht mit einer Verbindung je Tag."""

    def test_wenige_verbindungen(self):
        """40 Tage mit Kommen und Gehen: höchstens eine Handvoll Verbindungen zur Datei."""
        db = vorlage.frisch()
        for n in range(40):
            db.tag_setzen(date(2024, 1, 1) + timedelta(days=n), 480, 0, "", "", kommen=8 * 60, gehen=16 * 60 + 30, pause=30)
        db.tage_alle()
        with mock.patch.object(Db, "_c", autospec=True, side_effect=Db._c) as verbindungen:
            zeilen = exportformat.alle_tage(db)
        self.assertEqual(40, len(zeilen))
        self.assertLessEqual(verbindungen.call_count, 5)

    def test_eintraege_nach_aenderung_frisch(self):
        """Ein geänderter Eintrag eines Tages gilt sofort (der gemeinsame Zwischenspeicher wird beim Schreiben geleert)."""
        db = vorlage.frisch()
        db.meta_setzen("eintraege_2024-01-02", "[1]")
        self.assertEqual("[1]", db.meta_lesen("eintraege_2024-01-02"))
        db.meta_setzen("eintraege_2024-01-02", "[2]")
        self.assertEqual("[2]", db.meta_lesen("eintraege_2024-01-02"))
        db.meta_loeschen("eintraege_2024-01-02")
        self.assertEqual("[]", db.meta_lesen("eintraege_2024-01-02", "[]"))


@unittest.skipUnless(os.path.isdir(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "werkzeuge", "pruefen", "tempo")),
                     "nur im Quellprojekt (die Mess-Skripte kommen nicht in die Weitergabe)")
class TempoSkripteGenannt(unittest.TestCase):
    """Jedes Mess-Skript in werkzeuge/pruefen/tempo nennt eine andere Datei (Test, Werkzeug, Doku oder Messwert in doku/): sonst ist es ein Rest
    einer Einmal-Messung ohne Anleitung (Werkzeug-Fund 9, 08.12.2026)."""

    def test_jedes_skript_genannt(self):
        """Kein Skript im Ordner tempo bleibt ohne Verweis von außerhalb des Ordners."""
        wurzel = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        tempo = os.path.join(wurzel, "werkzeuge", "pruefen", "tempo")
        texte = []
        for ordner in ("tests", "werkzeuge", "doku"):
            for stamm, unter, dateien in os.walk(os.path.join(wurzel, ordner)):
                unter[:] = [u for u in unter if u != "__pycache__"]
                if os.path.samefile(stamm, tempo):
                    continue
                for name in dateien:
                    if name.endswith((".py", ".mjs", ".md", ".json")):
                        with open(os.path.join(stamm, name), encoding="utf-8", errors="replace") as f:
                            texte.append(f.read())
        alles = "\n".join(texte)
        ohne = [n for n in os.listdir(tempo) if n.endswith((".py", ".mjs")) and n not in alles]
        self.assertEqual([], ohne)


if __name__ == "__main__":
    unittest.main()
