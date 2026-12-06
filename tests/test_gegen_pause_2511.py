# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Pause und Kappzeit (Zweig pause-2511, Vorgabe pause-regel.md Fassung 22:01, Entscheidungen K4, K4b, K4c, K5d, K5e, K6).
Unabhängig von tests/test_kappzeit.py: Jedes Beispiel ist hier von Hand nachgerechnet und läuft über die Wege, die die Person benutzt
(Stempeluhr mit Sekunden, Blatt „Tag bearbeiten“ über tag_speichern, PUT /api/tag), dazu Grenzfälle aus CLAUDE.md
(Jahreswechsel, Schaltjahr, Feiertag, Teilzeit, 0 Minuten, Mitternacht) und der Schutz der Route."""
import http.client
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from datetime import date, datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from daten import konfig, stempel  # noqa: E402
from kern import regeln  # noqa: E402
from kern.zeit import parse_hhmm  # noqa: E402
from routen.routen_zeiten import tag_speichern  # noqa: E402
from tests.vorlage import SERVER_TAKT, frisch  # noqa: E402

DI = date(2030, 3, 12)                      # Dienstag (nicht Faschingsdienstag 05.03.) nach regeln.KAPPZEIT_AB, Tagessoll 8:00 bei 40 Wochenstunden
NULL = {"vor": 0, "nach": 0, "ueber": 0}


def kapp(vor=0, nach=0, ueber=0):
    """Kappzeit je Grund in Minuten."""
    return {"vor": vor, "nach": nach, "ueber": ueber}


def roh(art, kommen, gehen, hand=0):
    """Roh-Eintrag der Tagesrechnung aus hh:mm."""
    return [art, parse_hhmm(kommen), parse_hhmm(gehen, 47), hand, 0]


class Regeln(unittest.TestCase):
    """Jeder Test mit eigenen Regeln (Voreinstellung: 06:00–20:00, Tagesgrenze 10:00, über 6:00 30 Minuten) und frischer Datenbank."""

    def setUp(self):
        """Öffnet einen eigenen Stand der Voreinstellungen und legt eine frische Datenbank an."""
        self._stand = konfig.eigener_stand()
        self._stand.__enter__()
        self.db = frisch()

    def tearDown(self):
        """Schließt den eigenen Stand der Voreinstellungen wieder."""
        self._stand.__exit__(None, None, None)

    def tag(self, d=DI):
        """Liefert den gespeicherten Tag zum Datum (ab Werk Dienstag)."""
        return stempel._tag_von(self.db, d)

    def blatt(self, *bloecke, d=DI, freigabe=0):
        """Speichert den Tag d über das Blatt mit Blöcken (art, kommen, gehen[, Pause von Hand hh:mm]); Rückgabe der gespeicherte Tag."""
        eintraege = [{"art": b[0], "kommen": b[1], "gehen": b[2], "pause": b[3] if len(b) > 3 else ""} for b in bloecke]
        tag_speichern(self.db, {"datum": d.isoformat(), "freigabe": freigabe, "eintraege": eintraege})
        return self.tag(d)

    def stempeln(self, art, von, bis, d=DI, **kw):
        """Kommen und Gehen an der Stempeluhr (von/bis als (Stunde, Minute, Sekunde)); Rückgabe der Antwort von stop."""
        stempel.start(self.db, art, datetime(d.year, d.month, d.day, *von))
        return stempel.stop(self.db, datetime(d.year, d.month, d.day, *bis), **kw)

    def ist(self, d=DI):
        """Liefert die Ist-Zeit des Tages als (HO, Büro) in Minuten."""
        t = self.tag(d)
        return (t.ho, t.dst)


class Reihe1ImBlatt(Regeln):
    """Pausenregel Reihe 1 (Kommen 06:00, letztes Gehen 14:30) über das Blatt; Ist und Ort nach Abzug, keine Kappzeit."""

    def pruefe(self, bloecke, ho, dst):
        """Speichert die Blöcke über das Blatt und prüft HO, Büro und dass keine Kappzeit entsteht."""
        t = self.blatt(*bloecke)
        self.assertEqual((t.ho, t.dst), (ho, dst))
        self.assertEqual(stempel.kappzeit(self.db, t), NULL)

    def test_a(self):
        self.pruefe([("dst", "06:00", "14:30")], 0, 480)

    def test_b_hand_0_hebt_die_pflicht_auf(self):
        self.pruefe([("dst", "06:00", "14:30", "00:00")], 0, 510)      # Entscheidung des Entwicklers 02.12.2026, vorher 480

    def test_c_hand_15_rest_15(self):
        self.pruefe([("dst", "06:00", "14:30", "00:15")], 0, 480)

    def test_d_hand_45_ersetzt(self):
        self.pruefe([("dst", "06:00", "14:30", "00:45")], 0, 465)

    def test_e_luecke_10(self):
        self.pruefe([("dst", "06:00", "10:00"), ("dst", "10:10", "14:30")], 0, 480)

    def test_f_luecke_30(self):
        self.pruefe([("dst", "06:00", "10:00"), ("dst", "10:30", "14:30")], 0, 480)

    def test_g_luecke_45(self):
        self.pruefe([("dst", "06:00", "10:00"), ("dst", "10:45", "14:30")], 0, 465)

    def test_h_luecke_10_hand_10(self):
        self.pruefe([("dst", "06:00", "10:00"), ("dst", "10:10", "14:30", "00:10")], 0, 480)

    def test_i_rest_vom_buero(self):
        self.pruefe([("ho", "06:00", "10:00"), ("dst", "10:10", "14:30")], 240, 240)

    def test_j_rest_wandert_rueckwaerts(self):
        self.pruefe([("dst", "06:00", "14:20"), ("ho", "14:20", "14:30")], 0, 480)

    def test_e_bis_j_tag_pause_ist_lueckeplusabzug(self):
        """Die Pause des Tages (Kommen 06:00, Gehen 14:30, Ist 8:00) ist 30 Minuten, egal wie sie aus Lücke, Hand und Abzug entsteht."""
        for bloecke in ([("dst", "06:00", "10:00"), ("dst", "10:10", "14:30")], [("dst", "06:00", "14:30", "00:15")],
                        [("ho", "06:00", "10:00"), ("dst", "10:10", "14:30")]):
            with self.subTest(bloecke=bloecke):
                t = self.blatt(*bloecke)
                self.assertEqual((t.kommen, t.gehen, t.pause), (360, 870, 30))


class Reihe2AnDerStempeluhr(Regeln):
    """Schwelle: Büro ab 06:00 ohne Pause an der Stempeluhr; Sekunden fallen weg (K4)."""

    def test_schwelle(self):
        for gehen, ist in (((12, 0), 360), ((12, 20), 360), ((12, 30), 360), ((13, 0), 390), ((16, 0), 570)):
            with self.subTest(gehen=gehen):
                db = self.db = frisch()
                r = self.stempeln("dst", (6, 0, 59), (*gehen, 59))
                self.assertEqual((self.tag().dst, r["gebucht_min"]), (ist, ist))
                del db

    def test_sekunden_abschneiden(self):
        """K4: 08:00:50 bis 12:00:10 = 240 Minuten, 08:00:00 bis 12:00:40 = 240 Minuten."""
        self.assertEqual(self.stempeln("ho", (8, 0, 50), (12, 0, 10))["gebucht_min"], 240)
        self.db = frisch()
        self.assertEqual(self.stempeln("ho", (8, 0, 0), (12, 0, 40))["gebucht_min"], 240)

    def test_hand_0_an_der_stempeluhr(self):
        self.stempeln("dst", (6, 0, 0), (14, 30, 0), pause_min=0)
        self.assertEqual(self.tag().dst, 510)                           # ausdrücklich 0: keine Pflichtpause (02.12.2026, vorher 480)


class KnopfPauseUndWeiter(Regeln):
    """Pause = Gehen, Weiter = Kommen; der Rest der Pflichtpause wandert mit und wird nie doppelt abgezogen."""

    def test_wandert_mit_bis_wie_e(self):
        self.stempeln("dst", (6, 0, 0), (10, 0, 0))                  # Pause
        self.assertEqual(self.ist(), (0, 240))
        stempel.start(self.db, "dst", datetime(2030, 3, 12, 10, 10, 0))   # Weiter
        _, lauf12, _ = stempel.tagesziel(self.db, datetime(2030, 3, 12, 12, 0, 30), DI)
        _, lauf13, _ = stempel.tagesziel(self.db, datetime(2030, 3, 12, 13, 0, 30), DI)
        self.assertEqual((240 + lauf12, 240 + lauf13), (350, 390))     # live 5:50 und 6:30
        stempel.stop(self.db, datetime(2030, 3, 12, 14, 30, 0))
        self.assertEqual(self.ist(), (0, 480))

    def test_weiter_mit_anderem_ort_j(self):
        """Weiter in derselben Minute (Lücke 0) im Homeoffice: der Rest geht erst vom HO-Eintrag, dann vom Büro ab."""
        self.stempeln("dst", (6, 0, 0), (14, 20, 30))
        self.stempeln("ho", (14, 20, 40), (14, 30, 0))
        self.assertEqual(self.ist(), (0, 480))

    def test_rest_groesser_als_letzter_eintrag(self):
        self.stempeln("dst", (6, 0, 0), (14, 20, 0))
        self.stempeln("ho", (14, 20, 0), (14, 25, 0))
        self.assertEqual(self.ist(), (0, 475))

    def test_null_minuten(self):
        """Kommen und Gehen in derselben Minute bucht 0 Minuten und ändert einen gebuchten Tag nicht."""
        self.stempeln("dst", (6, 0, 0), (10, 0, 0))
        r = self.stempeln("dst", (10, 5, 1), (10, 5, 59))
        self.assertEqual((r["gebucht_min"], self.ist()), (0, (0, 240)))

    def test_grenze_10h_um_und_soll(self):
        """Feierabend: Kommen 06:00 ohne Pause -> Soll 8:00 um 14:30, Tagesgrenze um 16:30; mit Lücke 45 beides 15 Minuten später."""
        s = stempel.start(self.db, "dst", datetime(2030, 3, 12, 6, 0, 20))
        self.assertEqual((s["soll_erreicht_um"][11:16], s["grenze_10h_um"][11:16]), ("14:30", "16:30"))
        stempel.stop(self.db, datetime(2030, 3, 12, 10, 0, 0))
        s = stempel.start(self.db, "dst", datetime(2030, 3, 12, 10, 45, 0))
        self.assertEqual((s["soll_erreicht_um"][11:16], s["grenze_10h_um"][11:16]), ("14:45", "16:45"))

    def test_grenze_10h_um_nie_nach_dem_ende_der_regelarbeitszeit(self):
        s = stempel.start(self.db, "dst", datetime(2030, 3, 12, 12, 0, 0))
        self.assertTrue(s["grenze_10h_um"] == "" or s["grenze_10h_um"][11:16] <= "20:00", s["grenze_10h_um"])

    def test_live_nach_20_uhr_waechst_nicht(self):
        stempel.start(self.db, "dst", datetime(2030, 3, 12, 13, 0, 0))
        a = stempel.tagesziel(self.db, datetime(2030, 3, 12, 20, 0, 0), DI)[1]
        b = stempel.tagesziel(self.db, datetime(2030, 3, 12, 21, 30, 0), DI)[1]
        self.assertEqual((a, b), (390, 390))                          # 13:00–20:00 = 7:00 minus 30


class KappzeitBeispiele(Regeln):
    """K1–K7 über das Blatt; Kappzeit aus dem gespeicherten Tag (stempel.kappzeit)."""

    def pruefe(self, bloecke, ho, dst, k, freigabe=0):
        """Speichert die Blöcke über das Blatt, mit Freigabe nach Wahl, und prüft HO, Büro und Kappzeit."""
        t = self.blatt(*bloecke, freigabe=freigabe)
        self.assertEqual((t.ho, t.dst, stempel.kappzeit(self.db, t)), (ho, dst, k))

    def test_k1(self):
        self.pruefe([("dst", "05:00", "13:00")], 0, 390, kapp(vor=60))

    def test_k2(self):
        self.pruefe([("dst", "06:00", "16:30")], 0, 600, NULL)

    def test_k3(self):
        self.pruefe([("dst", "06:00", "17:00")], 0, 600, kapp(ueber=30))

    def test_k4(self):
        self.pruefe([("dst", "06:00", "17:00")], 0, 630, NULL, freigabe=1)

    def test_k5(self):
        self.pruefe([("dst", "06:00", "21:00", "00:30")], 0, 810, kapp(nach=60), freigabe=1)

    def test_k6(self):
        self.pruefe([("dst", "06:00", "21:00", "00:30")], 0, 600, kapp(nach=60, ueber=210))

    def test_k7(self):
        self.pruefe([("ho", "06:00", "10:00"), ("dst", "10:30", "17:30")], 240, 360, kapp(ueber=60))

    def test_k3_an_der_stempeluhr_ohne_fehler(self):
        r = self.stempeln("dst", (6, 0, 10), (17, 0, 50))
        self.assertEqual((r["gebucht_min"], stempel.kappzeit(self.db, self.tag())), (600, kapp(ueber=30)))

    def test_k6_an_der_stempeluhr(self):
        self.stempeln("dst", (6, 0, 0), (21, 0, 0), pause_min=30)
        self.assertEqual((self.tag().dst, stempel.kappzeit(self.db, self.tag())), (600, kapp(nach=60, ueber=210)))


class Reihenfolge(Regeln):
    """Kappzeit außerhalb -> Pflichtpause -> Tagesgrenze; Zeit außerhalb zählt nicht auf die Pause an."""

    def test_luecke_vor_6_zaehlt_nicht_auf_die_pause(self):
        liste, k = regeln.tag_rechnen([roh("dst", "05:00", "05:30"), roh("dst", "06:00", "14:30")], DI, False)
        self.assertEqual(([e[4] for e in liste], k), ([0, 480], kapp(vor=30)))

    def test_luecke_ueber_6_uhr_zaehlt_nur_innen(self):
        """Der Eintrag ganz vor 06:00 hat keine Zeit innerhalb: die Pflichtpause rechnet ab 06:10, 06:00–06:10 ist keine Lücke (Debugging 29.11.2026)."""
        liste, k = regeln.tag_rechnen([roh("dst", "05:00", "05:50"), roh("dst", "06:10", "14:40")], DI, False)
        self.assertEqual(([e[4] for e in liste], k), ([0, 480], kapp(vor=50)))

    def test_pause_von_hand_vor_6_zaehlt_nicht_auf_die_pflicht(self):
        """Pause von Hand in einem Eintrag ganz vor 06:00 liegt außerhalb der Regelarbeitszeit: 06:00–14:30 braucht trotzdem 30 Minuten."""
        liste, k = regeln.tag_rechnen([roh("dst", "04:00", "05:30", 30), roh("dst", "06:00", "14:30")], DI, False)
        self.assertEqual(sum(e[4] for e in liste), 480)

    def test_pause_von_hand_vor_6_im_blatt(self):
        """Derselbe Fall über das Blatt (Weg der Person): Büro 04:00–05:30 mit Pause 0:30, Büro 06:00–14:30 -> Ist 8:00, Kappzeit 1:30 vor 06:00."""
        t = self.blatt(("dst", "04:00", "05:30", "00:30"), ("dst", "06:00", "14:30"))
        self.assertEqual((t.dst, stempel.kappzeit(self.db, t)), (480, kapp(vor=90)))

    def test_tagesgrenze_rueckwaerts_ueber_zwei_eintraege(self):
        liste, k = regeln.tag_rechnen([roh("dst", "06:00", "16:10"), roh("ho", "16:40", "17:00")], DI, False)
        self.assertEqual(([e[4] for e in liste], k), ([600, 0], kapp(ueber=30)))

    def test_20_uhr_einschliesslich_und_eine_minute_danach(self):
        self.assertEqual(regeln.tag_rechnen([roh("ho", "14:00", "20:00")], DI, False)[1], NULL)
        self.assertEqual(regeln.tag_rechnen([roh("ho", "14:00", "20:01")], DI, False)[1], kapp(nach=1))

    def test_ganz_nach_20_uhr_auch_mit_genehmigung(self):
        liste, k = regeln.tag_rechnen([roh("ho", "20:30", "22:00")], DI, True)
        self.assertEqual((liste[0][4], k), (0, kapp(nach=90)))

    def test_stunden_ohne_uhrzeit_nicht_in_der_schwelle(self):
        liste, k = regeln.tag_rechnen([["ho", regeln.OHNE_UHRZEIT, regeln.OHNE_UHRZEIT, 0, 120], roh("dst", "06:00", "12:00")], DI, False)
        self.assertEqual(sum(e[4] for e in liste), 480)


class Kalender(Regeln):
    """Jahreswechsel, Schaltjahr, Feiertag, Teilzeit, Stichtag."""

    def test_stichtag_k4c(self):
        """Vor regeln.KAPPZEIT_AB (25.11.2026) bleibt es beim Fehler über 10 Stunden, ab dem 26.11.2026 wird gekappt."""
        self.assertEqual(regeln.KAPPZEIT_AB, date(2026, 11, 26))
        with self.assertRaises(stempel.StempelFehler):
            self.stempeln("dst", (6, 0, 0), (17, 0, 0), d=date(2026, 11, 25))
        stempel.verwerfen(self.db, datetime(2026, 11, 25, 17, 0, 0))   # die Uhr läuft nach dem Fehler weiter
        self.assertEqual(self.stempeln("dst", (6, 0, 0), (17, 0, 0), d=date(2026, 11, 26))["gebucht_min"], 600)

    def test_alter_tag_vor_6_ohne_kappzeit(self):
        self.stempeln("dst", (5, 0, 0), (13, 0, 0), d=date(2026, 11, 24))
        self.assertEqual(self.ist(date(2026, 11, 24)), (0, 450))

    def test_schaltjahr(self):
        d = date(2028, 2, 29)
        t = self.blatt(("dst", "05:30", "17:00"), d=d)
        self.assertEqual((t.dst, stempel.kappzeit(self.db, t)), (600, kapp(vor=30, ueber=30)))

    def test_feiertag(self):
        """Am 25.12. (kein Soll) gilt dieselbe Rechnung; „Soll erreicht um“ bleibt leer."""
        d = date(2030, 12, 25)
        s = stempel.start(self.db, "dst", datetime(2030, 12, 25, 6, 0, 0))
        self.assertEqual(s["soll_erreicht_um"], "")
        stempel.stop(self.db, datetime(2030, 12, 25, 17, 0, 0))
        self.assertEqual((self.tag(d).dst, stempel.kappzeit(self.db, self.tag(d))), (600, kapp(ueber=30)))

    def test_jahreswechsel_gilt_ab(self):
        """Eigene Tagesgrenze 8:00 ab 01.01.2031: der 31.12.2030 kappt bei 10:00, der 02.01.2031 bei 8:00."""
        konfig.aendern({"tagesgrenze_min": 480}, "ab_datum", "2031-01-01")
        alt = self.blatt(("dst", "06:00", "17:00"), d=date(2030, 12, 31))
        neu = self.blatt(("dst", "06:00", "17:00"), d=date(2031, 1, 2))
        self.assertEqual((alt.dst, neu.dst), (600, 480))
        self.assertEqual(stempel.kappzeit(self.db, neu), kapp(ueber=150))

    def test_regelzeit_gilt_ab(self):
        konfig.aendern({"regelzeit": ["07:00", "18:00"]}, "ab_datum", "2031-01-01")
        alt = self.blatt(("ho", "06:00", "12:00"), d=date(2030, 12, 31))
        neu = self.blatt(("ho", "06:00", "12:00"), d=date(2031, 1, 2))
        self.assertEqual((alt.ho, neu.ho), (360, 300))

    def test_teilzeit_aendert_die_tagesgrenze_nicht(self):
        konfig.setzen({"wochenstunden": 20})
        self.assertEqual(self.blatt(("dst", "06:00", "17:00")).dst, 600)

    def test_eigene_zweite_stufe_anteilig(self):
        konfig.setzen({"pausen": [[360, 30], [540, 45]]})
        self.assertEqual(self.blatt(("dst", "06:00", "15:10")).dst, 510)      # Gesamt 9:10 -> 40 Pause


class Einstellungen(Regeln):
    """Aus, eigene Werte, Mitternacht."""

    def test_alles_aus(self):
        konfig.setzen({"regelzeit_an": False, "tagesgrenze_an": False})
        t = self.blatt(("dst", "05:00", "21:00"))
        self.assertEqual((t.dst, stempel.kappzeit(self.db, t)), (930, NULL))

    def test_nur_regelzeit_aus(self):
        konfig.setzen({"regelzeit_an": False})
        t = self.blatt(("dst", "05:00", "17:00"))
        self.assertEqual((t.dst, stempel.kappzeit(self.db, t)), (600, kapp(ueber=90)))

    def test_nur_tagesgrenze_aus(self):
        konfig.setzen({"tagesgrenze_an": False})
        t = self.blatt(("dst", "05:00", "21:00"))
        self.assertEqual((t.dst, stempel.kappzeit(self.db, t)), (810, kapp(vor=60, nach=60)))

    def test_mitternacht_ohne_regelzeit(self):
        konfig.setzen({konfig.MITTERNACHT_REGEL: True, "regelzeit_an": False})
        stempel.start(self.db, "ho", datetime(2030, 3, 12, 22, 0, 0))
        stempel.stop(self.db, datetime(2030, 3, 13, 2, 0, 0))
        self.assertEqual((self.ist(), stempel.kappzeit(self.db, self.tag())), ((240, 0), NULL))

    def test_mitternacht_mit_regelzeit_bis_24_uhr(self):
        """Regelarbeitszeit bis 24:00 und Stempeln über Mitternacht: Ist plus Kappzeit ergeben die ganze Zeit, Kappzeit nur „nach“."""
        konfig.setzen({konfig.MITTERNACHT_REGEL: True, "regelzeit": ["00:00", "24:00"]})
        stempel.start(self.db, "ho", datetime(2030, 3, 12, 22, 0, 0))
        stempel.stop(self.db, datetime(2030, 3, 13, 2, 0, 0))
        k = stempel.kappzeit(self.db, self.tag())
        self.assertEqual((self.tag().ho + sum(k.values()), k["vor"], k["ueber"]), (240, 0, 0))

    def test_falsche_werte_ohne_echo(self):
        for falsch in ({"regelzeit": ["<script>", "20:00"]}, {"regelzeit": ["12:00", "12:00"]}, {"regelzeit": ["00:00", "24:00", "x"]},
                       {"tagesgrenze_min": -5}, {"tagesgrenze_min": None}):
            with self.subTest(falsch=falsch):
                with self.assertRaises(konfig.KonfigFehler) as f:
                    konfig.aendern(falsch)
                self.assertNotIn("<script>", str(f.exception))
        self.assertEqual((konfig.fuer(DI)["regelzeit"], konfig.fuer(DI)["tagesgrenze_min"]), ([360, 1200], 600))


class RouteTag(unittest.TestCase):
    """PUT /api/tag mit Blöcken: Kappzeit statt Fehler; Schutz (JSON-Kopf, eigene Seite, Grenzen, Meldung ohne Echo)."""

    @classmethod
    def setUpClass(cls):
        """Startet einen Server mit leerer Datenbank in einem Wegwerf-Ordner."""
        import server
        cls.ordner = tempfile.mkdtemp()
        cls.httpd, cls.db = server.erstellen(cls.ordner, 0)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        """Stoppt den Server und räumt den Wegwerf-Ordner weg."""
        cls.httpd.shutdown()
        cls.httpd.server_close()
        shutil.rmtree(cls.ordner, ignore_errors=True)

    def put(self, daten, kopf=None):
        """Schickt die Daten per PUT /api/tag (ab Werk mit JSON-Kopf) und liefert (Status, Körper als Text)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request("PUT", "/api/tag", body=json.dumps(daten).encode(), headers=kopf or {"Content-Type": "application/json"})
            r = c.getresponse()
            return r.status, r.read().decode("utf-8", "replace")
        finally:
            c.close()

    def tag(self, d):
        """Liefert den gespeicherten Tag zum Datum."""
        return stempel._tag_von(self.db, d)

    def test_k6_ueber_die_route(self):
        s, _ = self.put({"datum": "2030-03-07", "eintraege": [{"art": "dst", "kommen": "06:00", "gehen": "21:00", "pause": "00:30"}]})
        self.assertEqual((s, self.tag(date(2030, 3, 7)).dst), (200, 600))

    def test_fremde_seite_und_ohne_json_schreiben_nicht(self):
        tag = {"datum": "2030-03-08", "eintraege": [{"art": "dst", "kommen": "06:00", "gehen": "17:00"}]}
        for kopf in ({"Content-Type": "text/plain"}, {"Content-Type": "application/json", "Origin": "https://boese.example"},
                     {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"}):
            with self.subTest(kopf=kopf):
                self.assertNotEqual(self.put(tag, kopf)[0], 200)
        self.assertIsNone(self.tag(date(2030, 3, 8)))

    def test_falsche_bloecke_400_ohne_echo(self):
        for bloecke in ([{"art": "dst", "kommen": "<b>x</b>", "gehen": "17:00"}], [{"art": "dst", "kommen": "06:00", "gehen": "17:00", "pause": "<script>"}],
                        [{"art": "<i>", "kommen": "06:00", "gehen": "17:00"}], [{"art": "dst", "kommen": "17:00", "gehen": "06:00"}],
                        [{"art": "dst", "kommen": "06:00", "gehen": "25:00"}], [{"art": "dst", "kommen": "06:00", "gehen": "12:00"},
                                                                                {"art": "ho", "kommen": "11:00", "gehen": "13:00"}]):
            with self.subTest(bloecke=bloecke):
                s, text = self.put({"datum": "2030-03-11", "eintraege": bloecke})
                self.assertEqual(s, 400)
                # Die Meldung zu einer falschen Uhrzeit nennt die Eingabe schon vor diesem Zweig (kern.zeit.parse_hhmm); geprüft wird nur, dass nichts Internes durchkommt.
                self.assertNotIn("Traceback", text)
                self.assertNotIn("File \"", text)
        self.assertIsNone(self.tag(date(2030, 3, 11)))

    def test_datum_ausserhalb_1970_2200(self):
        for d in ("1969-12-31", "2201-01-01"):
            with self.subTest(d=d):
                self.assertEqual(self.put({"datum": d, "eintraege": [{"art": "dst", "kommen": "06:00", "gehen": "12:00"}]})[0], 400)


if __name__ == "__main__":
    unittest.main()
