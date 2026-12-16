# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""U15 (Plan 09.12.2026): Vorschau einer rückwirkenden Regeländerung, POST /api/konfig/vorschau. Die Zahlen (betroffene Tage, Änderung des
Gleitzeit-Kontos) müssen genau das ergeben, was das Speichern danach bewirkt, und die Vorschau ändert nichts (Regeln, Datenbank).
Grenzfälle: Jahreswechsel (24.12./31.12.), Schaltjahr (ab 29.02.2024), Feiertag (Bundesland), Teilzeit-Abschnitt, Elternzeit, Startwerte,
Kappung der Gleitzeit, 0 Minuten (keine Änderung), leere Datenbank. Server je Test mit Wegwerf-Datenbank."""
import functools
import json
import os
import sys
import tempfile
import threading
import unittest
from datetime import date, timedelta
from unittest import mock

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
import server  # noqa: E402
import test_api as _api  # noqa: E402  (nur call/js)
from kern import woche  # noqa: E402
from tests.vorlage import SERVER_TAKT  # noqa: E402

VORSCHAU = "/api/konfig/vorschau"
TAG_MIN = 8 * 60                                            # Tagessoll ab Werk: 40 Std. an 5 Tagen


class RegelVorschau(unittest.TestCase):
    """Vorschau = Wirkung des Speicherns, ohne zu speichern."""

    def setUp(self):
        """Startet einen Server mit leerer Datenbank auf einem freien Port."""
        self.httpd, self.db = server.erstellen(tempfile.mkdtemp(), 0)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()

    def tearDown(self):
        """Stoppt den Server und setzt die Voreinstellungen zurück."""
        self.httpd.shutdown()
        self.httpd.server_close()
        server.konfig.zuruecksetzen()

    call, js = _api.T.call, _api.T.js

    def tag(self, iso, ho="8:00"):
        """Trägt einen Arbeitstag im Homeoffice ein."""
        s, r = self.js("PUT", "/api/tag", {"datum": iso, "ho": ho, "dst": ""})
        self.assertEqual(s, 200, r)

    def stand(self):
        """Gespeicherte Regeln, Versionen im Speicher und Schreibzähler der Datenbank (zum Vergleich vor und nach der Vorschau)."""
        return self.db.meta_lesen("konfig"), json.dumps(server.konfig.VERSIONEN, sort_keys=True), self.db.gen

    def vorschau_gleich_speichern(self, werte, modus="rueckwirkend", ab=""):
        """Vorschau holen, dann wirklich speichern: Die Änderung des Kontos muss genau der Vorschau entsprechen. Rückgabe: die Vorschau."""
        koerper = {"modus": modus, "ab": ab, "werte": werte}
        vorher = self.stand()
        s, v = self.js("POST", VORSCHAU, koerper)
        self.assertEqual(s, 200, v)
        self.assertEqual(self.stand(), vorher, "Vorschau hat etwas geändert")
        konto_vorher = woche.konto(self.db, date.today())
        s, r = self.js("PUT", "/api/konfig", koerper)
        self.assertEqual(s, 200, r)
        self.assertEqual(v["gleitzeit_min"], woche.konto(self.db, date.today()) - konto_vorher, v)
        self.assertEqual(v["gleitzeit"], woche.fmt_saldo(v["gleitzeit_min"]))
        return v

    def test_jahreswechsel_heiligabend_und_silvester_als_arbeitstag(self):
        # 24.12. und 31.12.2025 (beide Mittwoch) werden rückwirkend Arbeitstage ohne Eintrag: je ein volles Tagessoll fehlt
        self.tag("2025-12-22")
        tage = [d for d in (date(2025, 12, 24), date(2025, 12, 31), date(2026, 12, 24), date(2026, 12, 31)) if d <= date.today() and d.weekday() < 5]
        v = self.vorschau_gleich_speichern({"heiligabend_frei": False, "silvester_frei": False})
        self.assertEqual((v["tage"], v["gleitzeit_min"]), (len(tage), -TAG_MIN * len(tage)))

    def test_faschingsdienstag_ohne_kurzen_tag(self):
        # Faschingsdienstag ab Werk 4 Std.; leer = normaler Tag: je Faschingsdienstag 4 Std. mehr Soll
        self.tag("2025-01-02")
        tage = [d for d in (date(2025, 3, 4), date(2026, 2, 17), date(2027, 2, 9)) if d <= date.today()]
        v = self.vorschau_gleich_speichern({"fasching_std": None})
        self.assertEqual((v["tage"], v["gleitzeit_min"]), (len(tage), -4 * 60 * len(tage)))

    def test_gleiche_werte_null_minuten(self):
        self.tag("2025-06-02")
        v = self.vorschau_gleich_speichern({"wochenstunden": 40})
        self.assertEqual((v["tage"], v["gleitzeit_min"], v["gleitzeit"]), (0, 0, "+00:00"))

    def test_leere_datenbank(self):
        """Ohne Eintrag zählt im Konto nur das Soll von heute (woche._summe): höchstens dieser eine Tag ändert sich (am Wochenende keiner)."""
        v = self.vorschau_gleich_speichern({"wochenstunden": 30})
        self.assertLessEqual(v["tage"], 1)
        self.assertEqual(v["tage"] == 0, v["gleitzeit_min"] == 0)

    def test_schaltjahr_ab_29_februar(self):
        for iso in ("2024-02-26", "2024-02-29", "2024-03-01"):
            self.tag(iso)
        v = self.vorschau_gleich_speichern({"wochenstunden": 20}, "ab_datum", "2024-02-29")
        self.assertGreater(v["tage"], 0)
        self.assertGreater(v["gleitzeit_min"], 0)                    # weniger Soll: das Konto steigt

    def test_ab_datum_anderes_bundesland(self):
        # Bayern -> Berlin ab 2025: Heilige Drei Könige, Fronleichnam, Allerheiligen usw. werden Arbeitstage, Frauentag (08.03.) frei
        self.tag("2024-12-30")
        v = self.vorschau_gleich_speichern({"bundesland": "BE"}, "ab_datum", "2025-01-01")
        self.assertGreater(v["tage"], 0)

    def test_teilzeit_und_elternzeit_abschnitt_bleiben(self):
        self.tag("2025-01-06")
        for a in ({"von": "2025-02-01", "bis": "2025-06-30", "art": "teilzeit", "wochenstunden": 20, "arbeitstage": "Mo,Di,Mi,Do,Fr"},
                  {"von": "2025-07-01", "bis": "2025-09-30", "art": "elternzeit", "wochenstunden": 0, "arbeitstage": ""}):
            s, r = self.js("POST", "/api/abschnitt", {"id": 0, **a})
            self.assertEqual(s, 200, r)
        self.vorschau_gleich_speichern({"wochenstunden": 30})

    def test_mit_startwerten(self):
        s, r = self.js("PUT", "/api/startwerte", {"ab": "2025-06-16", "ho": "0:00", "dst": "0:00", "urlaub": 0, "gleittage": 0, "krank": 0, "kind_krank": 0, "gleitzeit": "+12:30"})
        self.assertEqual(s, 200, r)
        self.tag("2025-06-16")
        self.vorschau_gleich_speichern({"wochenstunden": 35})

    def test_kappung_der_gleitzeit(self):
        # Viel Plus, dann Kappung rückwirkend an: das Konto ändert sich ohne einen anderen Tagessaldo
        for t in range(1, 29):
            d = date(2025, 7, t)
            if d.weekday() < 5:
                self.tag(d.isoformat(), "10:00")
        v = self.vorschau_gleich_speichern({"gleitzeit_kappung": "an", "kappung_ab_jahr": 2025, "kappung_grenze_min": 60})
        self.assertEqual(v["tage"], 0)

    def test_fehler_wie_beim_speichern_und_nichts_geaendert(self):
        vorher = self.stand()
        s1, r1 = self.js("POST", VORSCHAU, {"modus": "rueckwirkend", "werte": {"wochenstunden": 99}})
        s2, r2 = self.js("PUT", "/api/konfig", {"modus": "rueckwirkend", "werte": {"wochenstunden": 99}})
        self.assertEqual((s1, r1), (s2, r2))
        self.assertEqual(s1, 400)
        self.assertEqual(self.stand(), vorher)

    def test_vorschau_behaelt_den_merker_des_kontos(self):
        """Prüfbefund 10.12.2026: Die Vorschau rechnet mit eigenem Regelstand; der Merker des Kontos bleibt, das nächste Konto rechnet keinen Tag neu."""
        self.tag("2025-06-02")
        heute = date.today()
        woche.konto(self.db, heute)
        s, v = self.js("POST", VORSCHAU, {"modus": "rueckwirkend", "ab": "", "werte": {"wochenstunden": 30}})
        self.assertEqual(s, 200, v)
        echt, gerechnet = woche.saldo_tag, []

        def zaehlend(*a):
            """saldo_tag, merkt sich jeden gerechneten Tag."""
            gerechnet.append(a[0])
            return echt(*a)
        with mock.patch.object(woche, "saldo_tag", functools.wraps(echt)(zaehlend)):
            woche.konto(self.db, heute)
        self.assertEqual(gerechnet, [])

    def test_tagessalden_wie_saldo_tag(self):
        """tagessalden je Tag genau saldo_tag, über den Jahreswechsel und kürzer als ein schon gemerktes Konto; leer vor dem Beginn."""
        for iso in ("2024-12-30", "2025-01-02"):
            self.tag(iso)
        beginn, bis = date(2024, 12, 30), date(2025, 1, 10)
        woche.konto(self.db, date(2025, 2, 1))
        self.assertEqual(woche.tagessalden(self.db, beginn - timedelta(days=1)), {})
        nach, abschnitte = {t.datum: t for t in self.db.tage_alle()}, self.db.abschnitte()
        tage = (beginn + timedelta(days=i) for i in range((bis - beginn).days + 1))
        erwartet = {d: woche.saldo_tag(d, nach.get(d), self.db.eigene_frei_tage(d.year), abschnitte) for d in tage}
        self.assertEqual(woche.tagessalden(self.db, bis), erwartet)
        self.assertEqual(sum(erwartet.values()), woche.konto(self.db, bis) - woche.startsaldo(self.db))

    def lock_gehalten(self) -> bool:
        """True, wenn ein anderer Thread db.lock gerade nicht bekommt (die Vorschau hält es)."""
        frei = []

        def versuchen():
            """Nimmt db.lock ohne zu warten und gibt es gleich wieder frei."""
            frei.append(self.db.lock.acquire(blocking=False))
            if frei[0]:
                self.db.lock.release()
        t = threading.Thread(target=versuchen)
        t.start()
        t.join()
        return not frei[0]

    def test_vorher_und_nachher_unter_einer_sperre(self):
        """Vorher- und Nachher-Werte entstehen unter db.lock: Speichert ein anderer Thread dazwischen, stünde dessen Änderung in der
        Differenz, und ein weggefallener Tag gäbe einen KeyError (500)."""
        self.tag("2025-01-02")
        gehalten = []

        def pruefend(echt):
            """Ruft echt auf und merkt sich, ob db.lock dabei gehalten wird."""
            def rufen(*a):
                """Merkt sich, ob db.lock gehalten wird, und ruft echt auf."""
                gehalten.append(self.lock_gehalten())
                return echt(*a)
            return functools.wraps(echt)(rufen)
        with mock.patch.object(woche, "tagessalden", pruefend(woche.tagessalden)), mock.patch.object(woche, "konto", pruefend(woche.konto)):
            s, v = self.js("POST", VORSCHAU, {"modus": "rueckwirkend", "ab": "", "werte": {"fasching_std": None}})
        self.assertEqual(s, 200, v)
        self.assertEqual(gehalten, [True] * 4)


if __name__ == "__main__":
    unittest.main()
