# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Die laufende Stempeluhr wandert beim Synchronisieren mit (Sync-Format 13, Entscheidung des Entwicklers 16.12.2026): Kommen, Gehen, Verwerfen,
Beginn korrigieren, Pause-Merker, Konfliktregel „früheres Kommen gilt“, Rückgängig, Wiederherstellen. Alle Daten sind erfunden."""
import json
import os
import re
import sqlite3
import sys
import tempfile
import threading
import unittest
from unittest import mock
from datetime import date, datetime, timedelta, timezone

from daten import konfig, sicherung, stempel, sync
from daten.db import Db
from kern import eintraege_pruefen, zutun
from routen import routen_zeiten
import server
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.vorlage import frisch  # noqa: E402
from tests.speicherziel import TestZiel  # noqa: E402
from tests.testhilfen import json_anfrage  # noqa: E402
from tests.vorlage import SERVER_TAKT  # noqa: E402
from webtext import lesen  # noqa: E402
from test_gegen_einhaendig_debug import node, zeile  # noqa: E402
from test_uebersicht_kacheln import MIT_NODE  # noqa: E402

MO = date(2033, 5, 2)
ACHT = datetime(2033, 5, 2, 8, 0)
UHR = ("meta", stempel.UHR_META)
PASSWORT = "ein-langes-test-passwort"


class ZweiGeraete(unittest.TestCase):
    """Zwei Datenbanken A und B mit eigener Kennung und einer gemeinsamen, stellbaren Uhr (Ortszeit ohne Versatz)."""

    def setUp(self):
        """Legt A und B an; die Zeit steht auf Montag 08:00."""
        self.t = tempfile.TemporaryDirectory()
        self.jetzt = ACHT
        self.a, self.b = (self.neu(n) for n in "ab")

    def tearDown(self):
        """Regeln zurück, Ordner weg."""
        konfig.zuruecksetzen()
        self.t.cleanup()

    def neu(self, name: str) -> Db:
        """Frische Datenbank mit Kennung name*16; die Änderungszeit folgt self.jetzt (in Weltzeit wie Db.uhr)."""
        db = frisch(os.path.join(self.t.name, name, "zeiterfassung.db"), name * 16)
        db.uhr = lambda: self.jetzt.astimezone(timezone.utc)
        return db

    def um(self, stunde: int, minute: int = 0) -> datetime:
        """Stellt die Uhr auf Montag hh:mm und gibt sie zurück."""
        self.jetzt = ACHT.replace(hour=stunde, minute=minute)
        return self.jetzt

    def holen(self, nach: Db, von: Db) -> dict:
        """„nach“ liest die Sync-Datei von „von“."""
        return sync.zusammenfuehren(nach, sync.paket_lesen(sync.paket(von)))

    def tauschen(self):
        """Beide Richtungen, wie zwei Läufe der Automatik."""
        self.holen(self.b, self.a)
        self.holen(self.a, self.b)
        self.holen(self.b, self.a)

    def uhr(self, db: Db):
        """(Ort, Beginn hh:mm) der laufenden Uhr oder None."""
        s = db.stempel_lesen()
        return (s["art"], s["start"].strftime("%H:%M")) if s else None


class UhrWandertMit(ZweiGeraete):
    """Kommen, Gehen, Verwerfen und Beginn korrigieren erreichen das andere Gerät."""

    def test_kommen_erscheint_auf_dem_anderen_geraet(self):
        stempel.start(self.a, "ho", self.um(8, 0))
        self.assertGreater(self.holen(self.b, self.a)["uebernommen"], 0)
        self.assertEqual(self.uhr(self.b), ("ho", "08:00"))

    def test_gehen_beendet_die_uhr_ueberall_und_der_tag_kommt_mit(self):
        stempel.start(self.a, "dst", self.um(8, 0))
        self.holen(self.b, self.a)
        stempel.stop(self.a, self.um(12, 0))
        self.holen(self.b, self.a)
        self.assertIsNone(self.uhr(self.b))
        tag = next(t for t in self.b.tage(2033) if t.datum == MO)
        self.assertEqual(tag.dst, 240)

    def test_verwerfen_beendet_die_uhr_ueberall(self):
        stempel.start(self.a, "ho", self.um(8, 0))
        self.holen(self.b, self.a)
        stempel.verwerfen(self.a, self.um(8, 30))
        self.holen(self.b, self.a)
        self.assertIsNone(self.uhr(self.b))
        self.assertEqual(self.b.tage(2033), [])

    def test_beginn_korrigieren_wandert(self):
        stempel.start(self.a, "ho", self.um(8, 30))
        self.holen(self.b, self.a)
        stempel.beginn_korrigieren(self.a, self.um(9, 0), "07:45")
        self.holen(self.b, self.a)
        self.assertEqual(self.uhr(self.b), ("ho", "07:45"))

    def test_gehen_auf_dem_anderen_geraet(self):
        stempel.start(self.a, "dst", self.um(8, 0))
        self.holen(self.b, self.a)
        stempel.stop(self.b, self.um(11, 0))
        self.holen(self.a, self.b)
        self.assertIsNone(self.uhr(self.a))
        self.assertEqual(next(t for t in self.a.tage(2033) if t.datum == MO).dst, 180)

    def test_mit_versatz_bleibt_der_beginn_gleich(self):
        beginn = datetime(2033, 5, 2, 8, 0, tzinfo=timezone(timedelta(hours=2)))
        self.a.stempel_setzen("ho", beginn)
        self.holen(self.b, self.a)
        self.assertEqual(self.b.stempel_lesen()["start"], beginn)

    def test_verwerfen_ohne_uhr_schreibt_keinen_stopp(self):
        stempel.verwerfen(self.a, self.um(8, 0))
        self.assertNotIn(UHR, self.a.saetze())
        stempel.start(self.a, "ho", self.um(8, 5))
        stempel.verwerfen(self.a, self.um(8, 10))
        vorher = self.a.saetze()[UHR]
        stempel.verwerfen(self.a, self.um(9, 0))                  # ein zweiter Stopp ohne Uhr beendete sonst eine fremde Uhr, die nach 08:10 begann
        self.assertEqual(self.a.saetze()[UHR], vorher)

    def test_ohne_aenderung_kein_neuer_stand(self):
        stempel.start(self.a, "ho", self.um(8, 0))
        self.holen(self.b, self.a)
        self.assertEqual(self.holen(self.b, self.a)["uebernommen"], 0)


class GehenAtomar(ZweiGeraete):
    """Gehen bucht den Tag und beendet die Uhr in einer Transaktion: Ein Sync-Paket, das zwischen zwei Schreibschritten entsteht, trägt nie den
    neu gebuchten Tag samt laufender Uhr (sonst meldete die Gegenseite kurz den Fund „laufende Uhr“). Gilt für jeden Weg zum Gehen."""

    TAG = ("tag", MO.isoformat())
    EINTRAEGE = ("meta", stempel.EINTRAEGE_META.format(MO.isoformat()))

    def pakete_beim_gehen(self, gehen) -> tuple:
        """Führt gehen() aus und nimmt nach jeder gespeicherten Transaktion von A das Sync-Paket auf, wie es ein Sync in diesem Augenblick läse.
        Rückgabe: (Paket vorher, Liste der Pakete danach)."""
        vorher = sync.paket_lesen(sync.paket(self.a))
        pakete, original, innen = [], self.a._c, [False]

        class Aufnehmen:
            """Verbindung wie Db._c; nach dem Speichern (Schloss frei) das Paket aufnehmen, ohne die eigenen Lesezugriffe mitzuzählen."""
            def __init__(self, db):
                """Öffnet die echte Verbindung von db."""
                self.db, self.ctx = db, original()

            def __enter__(self):
                """Wie Db._c: Schloss nehmen, Verbindung heraus."""
                return self.ctx.__enter__()

            def __exit__(self, typ, *rest):
                """Speichert wie Db._c und nimmt danach das Paket auf; Fehler werden nicht verschluckt."""
                self.ctx.__exit__(typ, *rest)
                if typ is None and not innen[0]:
                    innen[0] = True
                    try:
                        pakete.append(sync.paket_lesen(sync.paket(self.db)))
                    finally:
                        innen[0] = False
                return False
        with mock.patch.object(self.a, "_c", lambda: Aufnehmen(self.a)):
            gehen()
        return vorher, pakete

    def nie_tag_und_uhr(self, gehen) -> None:
        """Prüft: In keinem Paket läuft die Uhr, während Tag oder Einträge des Tages schon den neuen Stand tragen; am Ende ist gebucht."""
        vorher, pakete = self.pakete_beim_gehen(gehen)
        wert = lambda p, k: (p.get(k) or {}).get("wert")      # noqa: E731
        laeuft = lambda p: stempel.satz_lesen((wert(p, UHR) or {}).get("v"))[0]   # noqa: E731  der Stopp {beendet} ist ein Satz ohne Uhr
        for p in pakete:
            if laeuft(p):
                self.assertEqual((wert(p, self.TAG), wert(p, self.EINTRAEGE)), (wert(vorher, self.TAG), wert(vorher, self.EINTRAEGE)))
        self.assertIsNone(laeuft(pakete[-1]))
        self.assertNotEqual(wert(pakete[-1], self.TAG), wert(vorher, self.TAG))

    def test_gehen(self):
        stempel.start(self.a, "ho", self.um(8, 0))
        self.nie_tag_und_uhr(lambda: stempel.stop(self.a, self.um(9, 0)))

    def test_pause(self):
        stempel.start(self.a, "ho", self.um(8, 0))
        self.nie_tag_und_uhr(lambda: stempel.stop(self.a, self.um(10, 0), als_pause=True))

    def test_gehen_nach_pause_und_weiter(self):
        stempel.start(self.a, "dst", self.um(8, 0))
        stempel.stop(self.a, self.um(10, 0), als_pause=True)
        stempel.start(self.a, "dst", self.um(10, 30))
        self.nie_tag_und_uhr(lambda: stempel.stop(self.a, self.um(12, 0)))

    def test_gehen_vergessen_mit_ende_von_hand(self):
        stempel.start(self.a, "ho", self.um(8, 0))
        self.jetzt = ACHT + timedelta(days=1)
        self.nie_tag_und_uhr(lambda: stempel.stop(self.a, self.jetzt, "16:00"))

    def test_schnell_gehen_widget_und_kurzbefehl_ueber_den_dienst(self):
        """schnellGehen, Widget und Kurzbefehl der Android-Hülle buchen über POST /api/stempel „stop“ (ausbuchen samt Rückgängig)."""
        stempel.start(self.a, "dst", self.um(8, 0))
        self.nie_tag_und_uhr(lambda: routen_zeiten.ausbuchen(self.a, {"aktion": "stop", "art": "dst", "ende": "11:00", "pause": None},
                                                             self.um(11, 0)))


class Konfliktregel(ZweiGeraete):
    """Zwei Uhren vor dem Sync: das frühere Kommen gilt, die andere wird gemeldet; ein Stopp nach dem Beginn beendet die Uhr."""

    def test_frueheres_kommen_gilt_auf_beiden(self):
        stempel.start(self.a, "ho", self.um(8, 0))
        stempel.start(self.b, "dst", self.um(8, 10))
        self.tauschen()
        self.assertEqual(self.uhr(self.a), ("ho", "08:00"))
        self.assertEqual(self.uhr(self.b), ("ho", "08:00"))
        self.assertEqual(self.a.saetze()[UHR]["wert"], self.b.saetze()[UHR]["wert"])
        self.assertEqual(self.a.konflikte(), {})

    def test_frueheres_kommen_gilt_auch_andersherum(self):
        stempel.start(self.b, "dst", self.um(7, 50))
        stempel.start(self.a, "ho", self.um(8, 0))
        self.holen(self.a, self.b)
        self.holen(self.b, self.a)
        self.assertEqual(self.uhr(self.a), ("dst", "07:50"))
        self.assertEqual(self.uhr(self.b), ("dst", "07:50"))

    def test_verdraengte_uhr_wird_mit_uhrzeit_gemeldet(self):
        stempel.start(self.a, "ho", self.um(8, 0))
        stempel.start(self.b, "dst", self.um(8, 10))
        self.tauschen()
        for db in (self.a, self.b):
            funde = [f for f in eintraege_pruefen.funde(db) if f["id"] == eintraege_pruefen.UHR_VERWORFEN]
            self.assertEqual(len(funde), 1)
            self.assertIn("08:10", funde[0]["text"])
            karte = [e for e in zutun.eintraege(db, self.um(9, 0), {}) if e["id"] == eintraege_pruefen.UHR_VERWORFEN]
            self.assertEqual(len(karte), 1)
            self.assertIn("08:10", karte[0]["text"])

    def test_ignorierter_fund_verschwindet_aus_zu_tun(self):
        stempel.start(self.a, "ho", self.um(8, 0))
        stempel.start(self.b, "dst", self.um(8, 10))
        self.tauschen()
        fund = next(f for f in eintraege_pruefen.funde(self.a) if f["id"] == eintraege_pruefen.UHR_VERWORFEN)
        self.a.befund_ignorieren(fund["schluessel"], True)
        self.assertEqual([e for e in zutun.eintraege(self.a, self.um(9, 0), {}) if e["id"] == eintraege_pruefen.UHR_VERWORFEN], [])

    def verworfen(self, db) -> list:
        """Texte der Funde uhr-verworfen unter „Daten prüfen“."""
        return [f["text"] for f in eintraege_pruefen.funde(db) if f["id"] == eintraege_pruefen.UHR_VERWORFEN]

    def test_zwei_verdraengte_uhren_bleiben_beide_gemeldet(self):
        c = self.neu("c")
        stempel.start(self.a, "ho", self.um(8, 0))
        stempel.start(self.b, "dst", self.um(8, 10))
        stempel.start(c, "dst", self.um(8, 20))
        self.tauschen()
        self.holen(c, self.a)
        self.holen(self.a, c)
        self.holen(self.b, self.a)
        for db in (self.a, self.b, c):
            texte = self.verworfen(db)
            self.assertEqual(len(texte), 2, texte)
            self.assertTrue(any("08:10" in t for t in texte) and any("08:20" in t for t in texte), texte)

    def test_getrennt_verdraengte_uhren_werden_vereint(self):
        c, d = self.neu("c"), self.neu("d")
        stempel.start(self.a, "ho", self.um(8, 0))
        stempel.start(self.b, "dst", self.um(8, 10))
        stempel.start(c, "ho", self.um(7, 0))
        stempel.start(d, "dst", self.um(7, 30))
        self.holen(self.a, self.b)                                       # A merkt 08:10
        self.holen(c, d)                                                 # C merkt 07:30, ohne von A zu wissen
        self.holen(self.a, c)                                            # A: Uhr 07:00 gilt, 08:00 verdrängt, beide Merklisten vereint
        texte = self.verworfen(self.a)
        self.assertEqual(sorted(re.search(r"ab (\d\d:\d\d)", t).group(1) for t in texte), ["07:30", "08:00", "08:10"], texte)

    def gehen_nach_entscheidung_auf_drittem_geraet(self, a_holt_zuerst: bool) -> Db:
        """Vorab-Abnahme 16.12.2026: Zwei Uhren offline, B entscheidet für die frühere von A und schreibt ihren Satz neu; A geht, ohne das zu
        kennen, danach wandert alles über alle drei. a_holt_zuerst: A (mit Stopp und Buchung) liest zuerst die Entscheidung von B. -> C."""
        c = self.neu("c")
        stempel.start(self.a, "ho", self.um(8, 0))
        stempel.start(self.b, "dst", self.um(8, 10))
        self.um(8, 12)
        self.holen(self.b, self.a)                                       # B entscheidet: 08:00 gilt, 08:10 verdrängt
        self.holen(c, self.b)
        for db in (self.b, c):                                           # Gegenprobe: die wirklich verdrängte Uhr meldet
            self.assertEqual([re.search(r"ab (\d\d:\d\d)", t).group(1) for t in self.verworfen(db)], ["08:10"])
        stempel.stop(self.a, self.um(8, 30))                             # Gehen auf A, die Entscheidung von B unbekannt
        self.um(8, 31)
        if a_holt_zuerst:
            self.holen(self.a, c)
        self.holen(self.b, self.a)
        self.holen(c, self.b)
        self.holen(self.a, c)
        return c

    def test_gehen_der_geltenden_uhr_auf_drittem_geraet_meldet_sie_nicht(self):
        """Das Gehen bucht genau die geltende Uhr ab 08:00: kein Fund für sie, auf keinem Gerät und in beiden Reihenfolgen."""
        for a_holt_zuerst in (False, True):
            with self.subTest(a_holt_zuerst=a_holt_zuerst):
                self.setUp()
                c = self.gehen_nach_entscheidung_auf_drittem_geraet(a_holt_zuerst)
                for db in (self.a, self.b, c):
                    self.assertIsNone(self.uhr(db))
                    self.assertFalse(any("08:00" in t for t in self.verworfen(db)), db.geraet)
                    self.assertFalse(any("08:00" in e["text"] for e in zutun.eintraege(db, self.um(9, 0), {})
                                         if e["id"] == eintraege_pruefen.UHR_VERWORFEN), db.geraet)
                self.tearDown()

    def test_eintrag_ab_dem_beginn_vor_der_meldung(self):
        """Ein vor der Meldung gebuchter Eintrag erledigt den Fund nur, wenn er genau am Beginn und Ort der Uhr beginnt (deren Gehen);
        ein Eintrag ab derselben Minute im Büro oder ab einer Minute davor ist eine andere Uhr."""
        stempel.start(self.a, "dst", self.um(8, 0))
        stempel.stop(self.a, self.um(8, 30))
        gemeldet = self.um(9, 0).astimezone(timezone.utc)
        for art, minute, erwartet in (("dst", 0, True), ("ho", 0, False), ("dst", 1, False)):
            with self.subTest(art=art, minute=minute):
                uhr = {"art": art, "start": ACHT.replace(minute=minute), "gemeldet": gemeldet}
                self.assertIs(stempel.nachgetragen(self.a, uhr), erwartet)

    def test_nachgetragene_zeit_erledigt_den_fund(self):
        stempel.start(self.a, "ho", self.um(8, 0))
        stempel.start(self.b, "dst", self.um(8, 10))
        self.tauschen()
        self.um(10, 15)
        self.b.tag_setzen(MO, 0, 120, "", "", kommen=490, gehen=610)   # 08:10 bis 10:10 nachgetragen
        self.assertEqual(self.verworfen(self.b), [])
        self.assertEqual([e for e in zutun.eintraege(self.b, self.um(11, 0), {}) if e["id"] == eintraege_pruefen.UHR_VERWORFEN], [])
        self.assertEqual(len(self.verworfen(self.a)), 1)                 # A kennt den Tag noch nicht

    def test_zweite_verdraengung_weckt_erledigten_fund_nicht(self):
        """Jede Uhr der Liste trägt ihre eigene Meldezeit: Eine spätere Verdrängung schreibt die Liste neu, der erledigte Fund bleibt erledigt."""
        stempel.start(self.a, "ho", self.um(8, 0))
        stempel.start(self.b, "dst", self.um(8, 10))
        self.tauschen()
        self.um(10, 15)
        self.b.tag_setzen(MO, 0, 120, "", "", kommen=490, gehen=610)   # 08:10 bis 10:10 nachgetragen
        stempel.stop(self.a, self.um(10, 20))
        self.tauschen()
        stempel.start(self.a, "ho", self.um(13, 0))
        stempel.start(self.b, "dst", self.um(13, 10))
        self.tauschen()
        texte = self.verworfen(self.b)
        self.assertEqual(len(texte), 1, texte)
        self.assertIn("13:10", texte[0])

    def test_gleichzeitig_gemeldet_beide_geraete_gleich(self):
        """Beide Geräte merken dieselbe verdrängte Uhr zu verschiedenen Zeiten: Nach dem Tausch tragen beide dieselbe Liste (früheste Meldung),
        ein weiterer Tausch übernimmt nichts mehr."""
        stempel.start(self.a, "ho", self.um(8, 0))
        stempel.start(self.b, "dst", self.um(8, 10))
        von_a, von_b = sync.paket_lesen(sync.paket(self.a)), sync.paket_lesen(sync.paket(self.b))
        self.um(9, 0)
        sync.zusammenfuehren(self.a, von_b)
        self.um(9, 5)
        sync.zusammenfuehren(self.b, von_a)
        self.tauschen()
        self.assertEqual(self.a.meta_lesen(stempel.VERWORFEN_META), self.b.meta_lesen(stempel.VERWORFEN_META))
        frueheste = ACHT.replace(hour=9).astimezone(timezone.utc).isoformat(timespec="seconds")
        self.assertEqual(stempel.verworfen_aus_text(self.a.meta_lesen(stempel.VERWORFEN_META))[0]["gemeldet"].isoformat(), frueheste)
        self.assertEqual(self.holen(self.a, self.b)["uebernommen"], 0)
        self.assertEqual(self.holen(self.b, self.a)["uebernommen"], 0)

    def test_volle_liste_mit_versatz_ist_gueltig(self):
        """Zehn Einträge mit Versatz im Beginn passen in VERWORFEN_TEXT_MAX."""
        gemeldet = datetime(2033, 5, 2, 23, 59, 59, tzinfo=timezone.utc)
        liste = [{"art": "dst", "start": datetime(2033, 5, 2, 8, i, tzinfo=timezone(timedelta(hours=-11))), "gemeldet": gemeldet} for i in range(stempel.VERWORFEN_MAX)]
        self.assertEqual(len(stempel.verworfen_aus_text(stempel.verworfen_text(liste))), stempel.VERWORFEN_MAX)

    def test_schon_gebuchte_zeit_erledigt_den_fund_nicht(self):
        stempel.start(self.a, "dst", self.um(8, 5))
        self.holen(self.b, self.a)
        stempel.beginn_korrigieren(self.a, self.um(8, 7), "08:06")       # A ändert die Uhr, B kennt das nicht
        stempel.stop(self.b, self.um(8, 30))                             # B bucht dieselbe Uhr 08:05 bis 08:30, die Zeit von A danach fehlt
        self.um(9, 0)
        self.holen(self.a, self.b)
        self.assertIsNone(self.uhr(self.a))
        self.assertEqual(len(self.verworfen(self.a)), 1)                 # die Buchung kam vor der Meldung: kein Nachtrag

    def test_zeit_vor_dem_beginn_erledigt_nicht(self):
        stempel.start(self.a, "ho", self.um(8, 0))
        stempel.start(self.b, "dst", self.um(8, 10))
        self.tauschen()
        self.b.tag_setzen(MO, 0, 60, "", "", kommen=420, gehen=480)    # 07:00 bis 08:00: deckt 08:10 nicht
        self.assertEqual(len(self.verworfen(self.b)), 1)

    def test_stopp_nach_dem_beginn_beendet_dieselbe_uhr_und_meldet_sie(self):
        stempel.start(self.a, "ho", self.um(8, 0))
        self.holen(self.b, self.a)
        stempel.beginn_korrigieren(self.a, self.um(8, 5), "07:55")       # A ändert die Uhr, B kennt das noch nicht
        stempel.verwerfen(self.b, self.um(8, 10))                         # B beendet dieselbe Uhr danach
        self.tauschen()
        self.assertIsNone(self.uhr(self.a))
        self.assertIsNone(self.uhr(self.b))
        self.assertTrue(any("07:55" in f["text"] for f in eintraege_pruefen.funde(self.a) if f["id"] == eintraege_pruefen.UHR_VERWORFEN))

    def test_uhr_nach_einem_aelteren_stopp_laeuft_weiter(self):
        stempel.start(self.b, "dst", self.um(7, 0))
        stempel.verwerfen(self.b, self.um(7, 5))
        stempel.start(self.a, "ho", self.um(8, 0))
        self.tauschen()
        self.assertEqual(self.uhr(self.b), ("ho", "08:00"))
        self.assertEqual([f for f in eintraege_pruefen.funde(self.b) if f["id"] == eintraege_pruefen.UHR_VERWORFEN], [])

    def test_kommen_nach_dem_stopp_mit_frueherem_beginn_laeuft_weiter(self):
        stempel.start(self.b, "dst", self.um(8, 55))
        stempel.verwerfen(self.b, self.um(9, 0))
        stempel.start(self.a, "ho", self.um(9, 5), "08:00")              # nachgetragenes Kommen: nach dem Stopp, Beginn davor
        self.tauschen()
        self.assertEqual(self.uhr(self.a), ("ho", "08:00"))
        self.assertEqual(self.uhr(self.b), ("ho", "08:00"))
        self.assertEqual([f for f in eintraege_pruefen.funde(self.a) if f["id"] == eintraege_pruefen.UHR_VERWORFEN], [])

    def test_beginn_korrigiert_nach_dem_stopp_laeuft_weiter(self):
        stempel.start(self.a, "ho", self.um(8, 40))
        stempel.start(self.b, "dst", self.um(8, 55))
        stempel.verwerfen(self.b, self.um(9, 0))
        stempel.beginn_korrigieren(self.a, self.um(9, 10), "08:30")
        self.tauschen()
        self.assertEqual(self.uhr(self.a), ("ho", "08:30"))
        self.assertEqual(self.uhr(self.b), ("ho", "08:30"))

    def test_entscheidung_behaelt_die_zeit_des_stopps(self):
        c = self.neu("c")
        stempel.start(self.a, "ho", self.um(8, 0))
        self.holen(self.b, self.a)
        stempel.beginn_korrigieren(self.a, self.um(8, 5), "07:55")
        self.holen(c, self.a)
        stempel.verwerfen(self.b, self.um(8, 10))                         # B beendet dieselbe Uhr, ohne die Korrektur zu kennen
        stempel.beginn_korrigieren(c, self.um(8, 20), "07:50")           # C ändert dieselbe Uhr nach dem Stopp
        self.um(9, 0)
        self.holen(self.a, self.b)                                       # A entscheidet erst jetzt: der Stopp gilt, aber mit seiner Zeit 08:10
        self.assertIsNone(self.uhr(self.a))
        self.holen(c, self.a)
        self.assertEqual(self.uhr(c), ("ho", "07:50"))

    def test_entscheidung_behaelt_die_zeit_der_uhr(self):
        c = self.neu("c")
        stempel.start(self.a, "ho", self.um(8, 0))
        stempel.start(self.b, "dst", self.um(8, 10))
        self.holen(c, self.a)
        stempel.verwerfen(c, self.um(8, 30))                             # C beendet die Uhr von A
        self.um(9, 0)
        self.holen(self.b, self.a)                                       # B entscheidet erst jetzt: die Uhr von A gilt, mit ihrer Zeit 08:00
        self.holen(c, self.b)
        self.assertIsNone(self.uhr(c))

    def test_entscheidung_haengt_nicht_von_der_reihenfolge_ab(self):
        laeuft = {"wert": {"v": stempel.uhr_text({"art": "ho", "start": ACHT})}, "zeit": "2033-05-02T06:00:00+00:00"}
        frueher = {"wert": {"v": stempel.uhr_text({"art": "dst", "start": ACHT - timedelta(minutes=5)})}, "zeit": "2033-05-02T06:30:00+00:00"}
        stopp = {"wert": None, "zeit": "2033-05-02T07:00:00+00:00"}
        for x, y in ((laeuft, frueher), (laeuft, stopp), (frueher, stopp)):
            self.assertEqual(sync.uhr_entscheiden(x, y), sync.uhr_entscheiden(y, x))
        self.assertEqual(sync.uhr_entscheiden(laeuft, frueher)[0], frueher["wert"])

    def test_uhr_und_stopp_in_derselben_sekunde_die_uhr_gilt(self):
        uhr = {"wert": {"v": stempel.uhr_text({"art": "ho", "start": ACHT})}, "zeit": "2033-05-02T06:00:00+00:00"}
        stopp = {"wert": None, "zeit": "2033-05-02T06:00:00+00:00"}
        self.assertEqual(sync.uhr_entscheiden(uhr, stopp), (uhr["wert"], None))       # lieber weiterlaufen (Gehen holt es nach) als still enden
        self.assertEqual(sync.uhr_entscheiden(stopp, uhr), (uhr["wert"], None))

    def test_verschiedene_versaetze_zaehlen_als_zeitpunkt(self):
        sommer = {"wert": {"v": stempel.uhr_text({"art": "ho", "start": datetime(2033, 5, 2, 8, 0, tzinfo=timezone(timedelta(hours=2)))})}, "zeit": ""}   # 06:00 Weltzeit
        london = {"wert": {"v": stempel.uhr_text({"art": "dst", "start": datetime(2033, 5, 2, 7, 0, tzinfo=timezone.utc)})}, "zeit": ""}
        self.assertEqual(sync.uhr_entscheiden(sommer, london), (sommer["wert"], {"art": "dst", "start": datetime(2033, 5, 2, 7, 0, tzinfo=timezone.utc)}))
        self.assertEqual(sync.uhr_entscheiden(london, sommer), sync.uhr_entscheiden(sommer, london))


class StoppJeUhr(ZweiGeraete):
    """Ein Stopp gilt nur für die Uhr, die er beendet (Kennung je Uhr, Entscheidung der Leitung 16.12.2026): Wer offline die eigene,
    nie synchronisierte Uhr beendet, beendet damit nicht die Uhr eines anderen Geräts."""

    def kennung(self, db: Db):
        """Kennung im Sync-Satz der Uhr von db (laufende Uhr oder Stopp)."""
        d = json.loads(db.saetze()[UHR]["wert"]["v"])
        return d.get("kennung") or d.get("beendet")

    def funde(self, db) -> list:
        """Funde uhr-verworfen unter „Daten prüfen“."""
        return [f for f in eintraege_pruefen.funde(db) if f["id"] == eintraege_pruefen.UHR_VERWORFEN]

    def test_offline_verworfene_eigene_uhr_beendet_die_fremde_nicht(self):
        stempel.start(self.a, "ho", self.um(8, 0))
        stempel.start(self.b, "dst", self.um(8, 5))
        stempel.verwerfen(self.b, self.um(8, 10))
        self.tauschen()
        self.assertEqual(self.uhr(self.a), ("ho", "08:00"))
        self.assertEqual(self.uhr(self.b), ("ho", "08:00"))
        self.assertEqual((self.funde(self.a), self.funde(self.b)), ([], []))

    def test_gehen_einer_anderen_uhr_beendet_die_fremde_nicht(self):
        stempel.start(self.a, "ho", self.um(8, 0))
        stempel.start(self.b, "dst", self.um(8, 5))
        stempel.stop(self.b, self.um(8, 30))
        self.tauschen()
        self.assertEqual(self.uhr(self.a), ("ho", "08:00"))
        self.assertEqual(self.uhr(self.b), ("ho", "08:00"))
        self.assertEqual(next(t for t in self.a.tage(2033) if t.datum == MO).dst, 25)

    def test_gehen_auf_a_beendet_dieselbe_uhr_auf_b(self):
        stempel.start(self.a, "ho", self.um(8, 0))
        self.holen(self.b, self.a)
        stempel.beginn_korrigieren(self.b, self.um(8, 20), "07:50")       # B ändert dieselbe Uhr, A kennt das nicht
        stempel.stop(self.a, self.um(9, 0))
        self.tauschen()
        self.assertIsNone(self.uhr(self.a))
        self.assertIsNone(self.uhr(self.b))

    def test_kommen_bekommt_eine_kennung_die_beginn_korrigieren_behaelt(self):
        stempel.start(self.a, "ho", self.um(8, 0))
        k = self.kennung(self.a)
        self.assertRegex(k, r"\A[0-9a-f]{16}\Z")
        stempel.beginn_korrigieren(self.a, self.um(8, 10), "07:45")
        self.assertEqual(self.kennung(self.a), k)
        self.holen(self.b, self.a)
        stempel.verwerfen(self.b, self.um(8, 30))
        self.assertEqual(json.loads(self.b.saetze()[UHR]["wert"]["v"]), {"beendet": k})
        stempel.verwerfen(self.a, self.um(9, 5))
        stempel.start(self.a, "dst", self.um(9, 10))
        self.assertNotEqual(self.kennung(self.a), k)

    def test_kommen_in_derselben_minute_auf_beiden_geraeten(self):
        stempel.start(self.a, "ho", self.um(8, 0))
        stempel.start(self.b, "ho", self.um(8, 0))
        self.tauschen()
        self.assertEqual(self.a.saetze()[UHR]["wert"], self.b.saetze()[UHR]["wert"])
        self.assertEqual(self.uhr(self.b), ("ho", "08:00"))
        self.assertEqual((self.funde(self.a), self.funde(self.b)), ([], []))

    def test_frueheres_kommen_gilt_weiter(self):
        stempel.start(self.a, "ho", self.um(8, 0))
        stempel.start(self.b, "dst", self.um(7, 30))
        self.tauschen()
        self.assertEqual(self.uhr(self.a), ("dst", "07:30"))
        self.assertEqual(len(self.funde(self.a)), 1)

    def test_satz_ohne_kennung_wie_bisher(self):
        ohne = {"wert": {"v": stempel.uhr_text({"art": "ho", "start": ACHT})}, "zeit": "2033-05-02T06:00:00+00:00"}
        fremder_stopp = {"wert": {"v": json.dumps({"beendet": "0" * 16})}, "zeit": "2033-05-02T07:00:00+00:00"}
        self.assertEqual(sync.uhr_entscheiden(ohne, fremder_stopp)[0], fremder_stopp["wert"])
        self.assertEqual(sync.uhr_entscheiden(fremder_stopp, ohne), sync.uhr_entscheiden(ohne, fremder_stopp))

    def test_zwei_stopps_beide_geraete_gleich(self):
        x = {"wert": {"v": json.dumps({"beendet": "1" * 16})}, "zeit": "2033-05-02T07:00:00+00:00"}
        y = {"wert": {"v": json.dumps({"beendet": "2" * 16})}, "zeit": "2033-05-02T07:00:00+00:00"}
        self.assertEqual(sync.uhr_entscheiden(x, y), sync.uhr_entscheiden(y, x))
        self.assertIsNone(sync.uhr_entscheiden(x, y)[1])

class UeberschneidungUndPause(ZweiGeraete):
    """Die übernommene Uhr schneidet gebuchte Zeit (Fund laufende-uhr); „Weiter“ nach einer Pause erscheint auch auf dem anderen Gerät."""

    def test_uebernommene_uhr_ueber_gebuchter_zeit_wird_gemeldet(self):
        self.um(10, 0)
        self.b.tag_setzen(MO, 0, 120, "", "", kommen=480, gehen=600)    # von Hand gebucht, A kennt es noch nicht
        stempel.start(self.a, "ho", self.um(10, 30), "09:00")
        self.holen(self.b, self.a)
        self.assertEqual(self.uhr(self.b), ("ho", "09:00"))
        self.assertTrue(any(f["id"] == stempel.LAUFENDE_UHR_ID for f in eintraege_pruefen.funde(self.b)))

    def test_pause_merker_wandert_mit(self):
        stempel.start(self.a, "dst", self.um(8, 0))
        stempel.stop(self.a, self.um(12, 0), als_pause=True)
        self.holen(self.b, self.a)
        self.assertEqual(stempel.status(self.b, self.um(12, 15)).get("pause"), {"datum": MO.isoformat(), "seit": "12:00", "art": "dst"})


class RueckgaengigUndWiederherstellen(ZweiGeraete):
    """Rückgängig setzt auch den Satz der Uhr; das Wiederherstellen beendet die Uhr und schreibt den Satz passend."""

    def test_rueckgaengig_nach_gehen_laesst_die_uhr_ueberall_wieder_laufen(self):
        stempel.start(self.a, "dst", self.um(8, 0))
        self.holen(self.b, self.a)
        with self.a.aufnahme() as auf:
            stempel.stop(self.a, self.um(12, 0))
        self.holen(self.b, self.a)
        self.assertIsNone(self.uhr(self.b))
        self.a.zuruecksetzen(auf, stempel={"art": "dst", "start": ACHT})
        self.holen(self.b, self.a)
        self.assertEqual(self.uhr(self.b), ("dst", "08:00"))

    def test_rueckgaengig_nach_kommen_haelt_die_uhr_ueberall_an(self):
        stempel.start(self.a, "dst", self.um(8, 0))
        self.holen(self.b, self.a)
        self.a.zuruecksetzen({}, stempel_neu={"art": "dst", "start": ACHT})
        self.holen(self.b, self.a)
        self.assertIsNone(self.uhr(self.b))

    def test_rueckgaengig_nach_beginn_korrigieren_behaelt_die_kennung(self):
        """Dieselbe Uhr bleibt dieselbe: ein Stopp dieser Uhr auf einem anderen Gerät beendet sie weiter."""
        stempel.start(self.a, "dst", self.um(8, 0))
        vorher = json.loads(self.a.saetze()[UHR]["wert"]["v"])["kennung"]
        stempel.beginn_korrigieren(self.a, self.um(8, 10), "07:45")
        self.a.zuruecksetzen({}, stempel={"art": "dst", "start": ACHT}, stempel_neu={"art": "dst", "start": ACHT.replace(hour=7, minute=45)})
        self.assertEqual(self.uhr(self.a), ("dst", "08:00"))
        self.assertEqual(json.loads(self.a.saetze()[UHR]["wert"]["v"])["kennung"], vorher)

    def test_wiederherstellen_beendet_die_uhr_ueberall(self):
        stempel.start(self.a, "ho", self.um(7, 0))
        sicherung = os.path.join(self.t.name, "mit-uhr.db")
        self.a._kopieren(self.a.pfad, sicherung)                  # Sicherung mit laufender Uhr samt Satz
        self.holen(self.b, self.a)
        self.a.wiederherstellen(sicherung, os.path.join(self.t.name, "sicherung"), neuester_stand=True)
        self.assertIsNone(self.uhr(self.a))
        self.assertIsNone(self.a.meta_lesen(stempel.UHR_META))
        self.holen(self.b, self.a)
        self.assertIsNone(self.uhr(self.b))

    def test_wiederherstellen_ohne_neuesten_stand_ohne_loeschmarke(self):
        stempel.start(self.a, "ho", self.um(7, 0))
        sicherung = os.path.join(self.t.name, "mit-uhr.db")
        self.a._kopieren(self.a.pfad, sicherung)
        self.a.wiederherstellen(sicherung, os.path.join(self.t.name, "sicherung"))
        self.assertIsNone(self.uhr(self.a))
        self.assertIsNone(self.a.meta_lesen(stempel.UHR_META))
        self.assertNotIn(UHR, self.a.saetze())                    # keine neue Löschmarke: sie beendete sonst die Uhr der anderen Geräte

    def test_wiederherstellen_leert_die_ganze_tabelle_stempel(self):
        sicherung = os.path.join(self.t.name, "ohne-check.db")
        self.a._kopieren(self.a.pfad, sicherung)
        con = sqlite3.connect(sicherung)                          # alte oder fremde Form ohne CHECK (id = 1): besteht die Formprüfung (nur Teilmenge der Regeln)
        con.executescript("DROP TABLE stempel; CREATE TABLE stempel (id INTEGER PRIMARY KEY, art TEXT NOT NULL, start TEXT NOT NULL);"
                          "INSERT INTO stempel VALUES (2, 'ho', '2033-05-02T07:00:00');")
        con.commit()
        con.close()
        self.a.wiederherstellen(sicherung, os.path.join(self.t.name, "sicherung"))
        con = sqlite3.connect(self.a.pfad)
        zeilen = con.execute("SELECT COUNT(*) FROM stempel").fetchone()[0]
        con.close()
        self.assertEqual(zeilen, 0)

    def test_leeren_entfernt_uhr_und_satz(self):
        stempel.start(self.a, "ho", self.um(7, 0))
        self.a.leeren()
        self.assertIsNone(self.uhr(self.a))
        self.assertIsNone(self.a.meta_lesen(stempel.UHR_META))
        self.assertEqual(self.a.tage_alle(), [])

    def test_werkseinstellungen_lassen_die_uhr_der_anderen_laufen(self):
        """Werkseinstellungen (routen_sicherung._werkseinstellungen): letzte Datei mit laufender Uhr beim Abmelden, danach Wiederherstellen einer
        leeren Datenbank ohne neuester_stand. Das Gerät verlässt den Sync: Seine Uhr endet nur hier, kein Stopp geht hinaus; auf B läuft sie
        weiter, auch wenn A später wieder mitmacht (die Person beendet sie dort)."""
        stempel.start(self.a, "ho", self.um(8, 0))
        self.holen(self.b, self.a)                               # die letzte Datei von A beim Abmelden
        leer = os.path.join(self.t.name, "leer.db")
        Db(leer)
        self.a.wiederherstellen(leer, os.path.join(self.t.name, "sicherung"))
        self.assertIsNone(self.uhr(self.a))
        self.assertNotIn(UHR, self.a.saetze())
        self.holen(self.b, self.a)
        self.assertEqual(self.uhr(self.b), ("ho", "08:00"))

    def test_wiederherstellen_weckt_alte_funde_und_pause_nicht(self):
        """Merkliste verdrängter Uhren und Pause-Merker aus einer alten Sicherung gehören zur alten Uhr: weg auf allen Geräten."""
        stempel.start(self.a, "ho", self.um(8, 0))
        stempel.start(self.b, "dst", self.um(8, 10))
        self.tauschen()
        self.a.meta_setzen(stempel.PAUSE_META, "08:30")
        self.assertIsNotNone(self.a.meta_lesen(stempel.VERWORFEN_META))
        sicherung = os.path.join(self.t.name, "mit-fund.db")
        self.a._kopieren(self.a.pfad, sicherung)
        self.a.wiederherstellen(sicherung, os.path.join(self.t.name, "sicherung"), neuester_stand=True)
        for k in (stempel.VERWORFEN_META, stempel.PAUSE_META):
            self.assertIsNone(self.a.meta_lesen(k), k)
        self.holen(self.b, self.a)
        self.assertEqual([f for f in eintraege_pruefen.funde(self.b) if f["id"] == eintraege_pruefen.UHR_VERWORFEN], [])

    def uhr_vor_dem_update(self, beginn: datetime) -> Db:
        """Gerät A mit einer Uhr ab beginn ohne Sync-Satz (wie vor Format 13), danach neu geöffnet wie beim ersten Start nach dem Update."""
        with self.a._c() as c:
            c.execute("INSERT INTO stempel (id,art,start) VALUES (1,'ho',?)", (beginn.isoformat(timespec="seconds"),))
        return Db(self.a.pfad, self.a.geraet)

    def test_uhr_von_vor_dem_update_bekommt_ihren_satz(self):
        heute = datetime.now().replace(hour=0, minute=1, second=0, microsecond=0)
        neu = self.uhr_vor_dem_update(heute)
        self.assertIn(UHR, neu.saetze())
        self.holen(self.b, neu)
        self.assertEqual(self.uhr(self.b), ("ho", "00:01"))

    def test_vergessene_uhr_von_vor_dem_update_verdraengt_die_von_heute_nicht(self):
        """Eine Uhr von gestern lief vor dem Update nur auf diesem Gerät (vergessen, Zu tun mahnt sie). Sie bekommt keinen Sync-Satz, sonst gälte
        beim ersten Sync ihr früheres Kommen und beendete die echte Uhr von heute auf dem anderen Gerät."""
        heute = datetime.now().replace(second=0, microsecond=0)
        neu = self.uhr_vor_dem_update(heute - timedelta(days=1))
        self.assertNotIn(UHR, neu.saetze())
        stempel.start(self.b, "dst", heute)
        self.holen(neu, self.b)
        self.holen(self.b, neu)
        self.assertEqual(self.b.stempel_lesen()["start"], heute)
        self.assertEqual(neu.stempel_lesen()["start"], heute)
        self.assertEqual([u["start"] for u in stempel.verworfen_aus_text(neu.meta_lesen(stempel.VERWORFEN_META))], [heute - timedelta(days=1)])

    def test_vergessene_uhr_endet_mit_dem_stopp_eines_anderen_geraets_nicht_still(self):
        """Kommt statt einer Uhr ein Stopp, endet die vergessene Uhr hier auch, aber als Fund mit Uhrzeit, nie ohne Spur."""
        heute = datetime.now().replace(second=0, microsecond=0)
        neu = self.uhr_vor_dem_update(heute - timedelta(days=1))
        stempel.start(self.b, "dst", heute)
        stempel.stop(self.b, heute)
        self.holen(neu, self.b)
        self.assertIsNone(neu.stempel_lesen())
        self.assertEqual([u["start"] for u in stempel.verworfen_aus_text(neu.meta_lesen(stempel.VERWORFEN_META))], [heute - timedelta(days=1)])



class UeberDieAutomatik(unittest.TestCase):
    """Ende zu Ende über den echten Weg: zwei Datenordner mit Passwort, verschlüsselte Dateien in einem gemeinsamen Ziel, sync.automatik_schritt
    wie die Automatik von Server (Docker), Windows und Android (ein Blick je Minute). Misst den Takt: Die eigene Änderung geht beim nächsten Blick
    hinaus, das andere Gerät liest ohne eigene Änderung erst nach sync.AUTOMATIK_ABSTAND."""

    def setUp(self):
        """Zwei Geräte mit demselben Sync-Passwort und eingeschalteter Automatik, ein Ziel im Speicher; schnelle Schlüsselrunden."""
        runden = sicherung.RUNDEN
        sicherung.RUNDEN = sicherung.RUNDEN_MIN
        self.addCleanup(setattr, sicherung, "RUNDEN", runden)
        self.addCleanup(konfig.zuruecksetzen)
        self.ziel, self.geraete = TestZiel(), {}
        for n in "ab":
            t = tempfile.TemporaryDirectory()
            self.addCleanup(t.cleanup)
            sicherung.passwort_setzen(t.name, PASSWORT)
            sicherung.geraet_aendern(t.name, abgleich_auto=True)
            db = Db(os.path.join(t.name, "zeiterfassung.db"), sicherung.geraet_lesen(t.name)["geraet"])
            self.geraete[n] = [db, t.name, (-1, None)]

    def blick(self, n: str, jetzt: datetime):
        """Ein Blick der Automatik auf Gerät n; Rückgabe: Ergebnis oder None (nicht fällig)."""
        db, ordner, zustand = self.geraete[n]
        self.geraete[n][2], ergebnis = sync.automatik_schritt(db, ordner, self.ziel, jetzt, zustand)
        return ergebnis

    def uhr(self, n: str):
        """(Ort, Beginn hh:mm) der Uhr von Gerät n oder None."""
        s = self.geraete[n][0].stempel_lesen()
        return (s["art"], s["start"].strftime("%H:%M")) if s else None

    def test_kommen_und_gehen_erreichen_das_andere_geraet_im_takt(self):
        for n in "aba":                                                              # wie die Eingabe des Passworts auf jedem Gerät: liest die Datei des anderen
            sync.synchronisieren(*self.geraete[n][:2], self.ziel, PASSWORT)
        self.blick("a", ACHT), self.blick("b", ACHT)
        stempel.start(self.geraete["a"][0], "ho", ACHT)
        self.assertIsNotNone(self.blick("a", ACHT + timedelta(minutes=1)))          # eigene Änderung: gleich beim nächsten Blick hinaus
        self.assertIsNone(self.blick("b", ACHT + timedelta(minutes=1)))             # B ohne eigene Änderung: noch nicht fällig
        self.assertIsNone(self.uhr("b"))
        self.blick("b", ACHT + sync.AUTOMATIK_ABSTAND)
        self.assertEqual(self.uhr("b"), ("ho", "08:00"))
        stempel.stop(self.geraete["b"][0], ACHT.replace(hour=12))
        self.blick("b", ACHT.replace(hour=12, minute=1))
        self.blick("a", ACHT.replace(hour=12, minute=1) + sync.AUTOMATIK_ABSTAND)
        self.assertIsNone(self.uhr("a"))
        self.assertEqual(next(t for t in self.geraete["a"][0].tage(2033) if t.datum == MO).ho, 240)


    def test_server_ab_werk_mit_passwort_uebernimmt_die_uhr_in_einem_durchgang(self):
        """Server (Docker) ab Werk: Der Schalter steht auf aus, die Person hat ihn nie bedient. Die eigene Ablage gleicht trotzdem von selbst ab."""
        for n in "aba":                                                              # wie die Eingabe des Passworts auf jedem Gerät
            sync.synchronisieren(*self.geraete[n][:2], self.ziel, PASSWORT)
        sicherung.geraet_aendern(self.geraete["b"][1], abgleich_auto=False)
        stempel.start(self.geraete["a"][0], "ho", ACHT)
        self.blick("a", ACHT)
        with mock.patch.dict(os.environ, HO_PLATTFORM="server"):
            self.assertIsNotNone(self.blick("b", ACHT))
            self.assertTrue(sync.stand(self.geraete["b"][0], self.geraete["b"][1], self.ziel)["auto"])
        self.assertEqual(self.uhr("b"), ("ho", "08:00"))

    def test_server_ab_werk_ohne_passwort_bleibt_aus(self):
        """Server (Docker) ohne eingerichteten Sync: Die Automatik meldet aus und versucht nichts, sonst zeigte die Oberfläche einen Sync,
        der ohne Passwort nie gelingen kann (rote „Zu tun“-Einträge, keine Karte „Erster Start“)."""
        sicherung.geraet_aendern(self.geraete["b"][1], abgleich_auto=False, schluessel="")      # wie ab Werk, Passwort nie eingegeben
        with mock.patch.dict(os.environ, HO_PLATTFORM="server"):
            self.assertFalse(sync.stand(self.geraete["b"][0], self.geraete["b"][1], self.ziel)["auto"])
            self.assertIsNone(self.blick("b", ACHT))

    def test_server_mit_ausgeschalteter_automatik_bleibt_aus(self):
        """Hat die Person den Schalter selbst ausgeschaltet, bleibt er auch am Server aus."""
        sicherung.geraet_aendern(self.geraete["b"][1], abgleich_auto=False, sync_auto_gewaehlt=True)
        with mock.patch.dict(os.environ, HO_PLATTFORM="server"):
            self.assertIsNone(self.blick("b", ACHT))

    def test_handy_ab_werk_ohne_automatik_bleibt_aus(self):
        """Nur der Server gleicht ab Werk von selbst ab; Windows und Android erst mit dem Schalter."""
        sicherung.geraet_aendern(self.geraete["b"][1], abgleich_auto=False)
        with mock.patch.dict(os.environ, HO_PLATTFORM="android"):
            self.assertIsNone(self.blick("b", ACHT))


class OberflaecheZeichnetDieUhrNeu(unittest.TestCase):
    """Nach einem Sync, der etwas übernommen hat, holt die Oberfläche auch die Stempeluhr neu (Band, Karte, Erinnerung), in jeder Fassung."""

    def test_hilfe_nennt_die_bedingung_der_automatik(self):
        """Sofort beim Öffnen oder Zurückkehren nur mit „Automatisch synchronisieren“; ohne erst nach „Jetzt synchronisieren“."""
        hilfe = lesen(os.path.join("seiten", "hilfe.js"))
        self.assertIn("Mit „Automatisch synchronisieren“ wandert sie sofort beim Öffnen oder Zurückkehren, sonst spätestens nach {sync_takt_min} Minuten.", hilfe)
        self.assertIn("<li>Ohne die Automatik wandert sie erst nach „Jetzt synchronisieren“.</li>", hilfe)

    def test_jeder_sync_weg_nutzt_den_helfer(self):
        js = lesen("grundlage.js")
        self.assertNotRegex(js, r"uebernommen\)? ?\)? ?neuZeichnen\(\)")
        self.assertNotRegex(js, r"if \(neues\) neuZeichnen\(\)")
        self.assertGreaterEqual(js.count("uebernommenZeigen()"), 3)

    @MIT_NODE
    def test_helfer_frischt_die_uhr_auf_und_zeichnet_neu(self):
        js = lesen("grundlage.js")
        for modul_an in (True, False):
            with self.subTest(modul_an=modul_an):
                r = node("\n".join(["const aufrufe = [];", f"const modulAn = m => m === 'stempel' && {json.dumps(modul_an)};",
                                     "const stempelAuffrischen = () => aufrufe.push('uhr'); const neuZeichnen = () => { aufrufe.push('seite'); return true; };",
                                     zeile(js, "const uebernommenZeigen"), "const r = uebernommenZeigen();", "console.log(JSON.stringify({aufrufe, r}));"]))
                self.assertEqual(r, {"aufrufe": ["uhr", "seite"] if modul_an else ["seite"], "r": True})


class ZweiDiensteUeberDieAblage(unittest.TestCase):
    """Gesamt-Gegentest Ende zu Ende: zwei laufende Dienste (Server (Docker)) mit eigener Datenbank; die Person bedient die Uhr über
    POST /api/stempel und /api/rueckgaengig, die Dateien gehen verschlüsselt über die Ablage von B (PUT /api/ablage). Die Einzelfälle auf
    Datenbank-Ebene prüfen die Klassen oben; hier zählt der ganze Weg mit Routen, Ablage und Nachweis."""

    def setUp(self):
        """Startet A und B mit demselben Passwort; die Uhr der Dienste steht auf Montag 08:00 (stempel.jetzt und Db.uhr folgen self.jetzt)."""
        t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(t.cleanup)
        self.addCleanup(konfig.zuruecksetzen)
        self.jetzt = ACHT
        for patch in (mock.patch.dict(os.environ, HO_PLATTFORM="server"), mock.patch.object(sicherung, "RUNDEN", sicherung.RUNDEN_MIN),
                      mock.patch.object(stempel, "jetzt", lambda: self.jetzt)):
            patch.start()
            self.addCleanup(patch.stop)
        os.environ.pop("HO_SICHERUNG_ZIEL", None)
        self.dienste = {}
        for n in "ab":
            ordner = os.path.join(t.name, n)
            httpd, db = server.erstellen(ordner, 0)
            threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
            self.addCleanup(httpd.server_close)
            self.addCleanup(httpd.shutdown)
            db.uhr = lambda: self.jetzt.astimezone(timezone.utc)
            sicherung.passwort_setzen(ordner, PASSWORT)
            self.dienste[n] = (httpd, db, ordner)
        self.sync_lauf("b"), self.sync_lauf("a"), self.sync_lauf("b")   # wie die Eingabe des Passworts: jeder kennt die Datei des anderen

    def um(self, stunde: int, minute: int = 0) -> None:
        """Stellt die Uhr beider Dienste auf Montag hh:mm."""
        self.jetzt = ACHT.replace(hour=stunde, minute=minute)

    def stempeln(self, n: str, aktion: str, **werte) -> dict:
        """POST /api/stempel an Dienst n wie von der eigenen Seite; erwartet 200 und liefert die Antwort."""
        return self.senden(n, "/api/stempel", {"aktion": aktion, **werte})

    def senden(self, n: str, pfad: str, daten: dict) -> dict:
        """POST mit JSON-Kopf an Dienst n; erwartet 200."""
        status, antwort = json_anfrage(self.dienste[n][0].server_address[1], "POST", pfad, daten)
        self.assertEqual(status, 200, antwort)
        return antwort

    def sync_lauf(self, n: str) -> None:
        """Ein Lauf des Synchronisierens von Dienst n: B in seine eigene Ablage, A über PUT /api/ablage von B."""
        _, db, ordner = self.dienste[n]
        ziel = server.ablage_des_servers(ordner) if n == "b" else sicherung.NetzZiel(f"http://127.0.0.1:{self.dienste['b'][0].server_address[1]}")
        self.assertTrue(sync.synchronisieren(db, ordner, ziel, PASSWORT)["ok"])

    def von(self, quelle: str) -> None:
        """quelle legt ab, das andere Gerät liest."""
        self.sync_lauf(quelle)
        self.sync_lauf("b" if quelle == "a" else "a")

    def uhr(self, n: str):
        """(Ort, Beginn hh:mm) der laufenden Uhr von Dienst n oder None."""
        s = self.dienste[n][1].stempel_lesen()
        return (s["art"], s["start"].strftime("%H:%M")) if s else None

    def tag(self, n: str):
        """(HO, Büro) des Montags auf Dienst n oder None."""
        return next(((t.ho, t.dst) for t in self.dienste[n][1].tage(MO.year) if t.datum == MO), None)

    def test_ablauf_kommen_pause_weiter_gehen_rueckgaengig(self):
        self.stempeln("a", "start", art="ho")
        self.von("a")
        self.assertEqual(self.uhr("b"), ("ho", "08:00"))                                      # Kommen A -> B zeigt die Uhr
        self.um(12)
        self.stempeln("a", "stop", als_pause=True)
        self.von("a")
        self.assertIsNone(self.uhr("b"))
        self.assertEqual(stempel.status(self.dienste["b"][1], self.jetzt).get("pause", {}).get("seit"), "12:00")   # Pause A -> B
        self.um(12, 30)
        self.stempeln("b", "start", art="ho")                                                  # Weiter auf B
        self.von("b")
        self.assertEqual(self.uhr("a"), ("ho", "12:30"))
        self.assertNotIn("pause", stempel.status(self.dienste["a"][1], self.jetzt))
        self.um(16, 30)
        gehen = self.stempeln("a", "stop")
        self.von("a")
        self.assertIsNone(self.uhr("b"))                                                       # Gehen A -> B: keine Uhr, dafür der Tag
        self.assertEqual(self.tag("b"), self.tag("a"))
        self.assertEqual(self.tag("b")[0], 240 + 240)                                          # 08–12 und 12:30–16:30; die Pause füllt die Pflichtpause
        self.senden("a", "/api/rueckgaengig", {"id": gehen["rueckgaengig"]["id"]})
        self.von("a")
        self.assertEqual(self.uhr("b"), ("ho", "12:30"))                                       # Rückgängig: die Uhr läuft überall wieder
        self.assertEqual(self.tag("b"), self.tag("a"))
        self.assertEqual(self.tag("b")[0], 240)                                                # gebucht bleibt nur der Teil vor der Pause

    def test_beide_kommen_frueheres_gilt_mit_fund(self):
        self.stempeln("a", "start", art="ho")
        self.um(8, 10)
        self.stempeln("b", "start", art="dst")
        self.von("b"), self.von("a")
        for n in "ab":
            self.assertEqual(self.uhr(n), ("ho", "08:00"), n)                                  # das frühere Kommen gilt auf beiden
            funde = [f for f in eintraege_pruefen.funde(self.dienste[n][1]) if f["id"] == eintraege_pruefen.UHR_VERWORFEN]
            self.assertEqual(len(funde), 1, n)
            self.assertIn("08:10", funde[0]["text"])


class Format(unittest.TestCase):
    """Sync-Format 13: Dateien bis 12 ohne den Satz gelten weiter, ungültige Werte werden abgelehnt."""

    def satz(self, schluessel: str, v) -> dict:
        """Ein Satz aus einer fremden Datei."""
        return {"art": "meta", "schluessel": schluessel, "wert": {"v": v}, "zeit": "2033-05-02T06:00:00+00:00", "geraet": "b" * 16, "fassung": {"b" * 16: 1}}

    def test_datei_mit_format_12_ohne_uhr_gilt(self):
        roh = json.dumps({"format": 12, "geraet": "b" * 16, "saetze": []}).encode()
        self.assertEqual(sync.paket_lesen(roh), {})

    def test_gueltiger_satz(self):
        k, e = sync.satz_pruefen(self.satz(stempel.UHR_META, json.dumps({"art": "dst", "start": "2033-05-02T08:00+02:00"})))
        self.assertEqual(k, UHR)

    def test_ungueltige_werte_abgelehnt(self):
        for v in ("", "kein json", json.dumps({"art": "frei", "start": "2033-05-02T08:00"}), json.dumps({"art": "ho", "start": "2201-01-01T08:00"}),
                  json.dumps({"art": "ho", "start": "1969-12-31T08:00"}), json.dumps({"art": "ho", "start": "2033-05-02T08:00:30"}),
                  json.dumps({"art": "ho", "start": "2033-05-02T08:00", "x": 1}), json.dumps({"art": "ho"}), json.dumps(["ho", "2033-05-02T08:00"]),
                  json.dumps({"art": "ho", "start": 5}), "[" * 5000):
            with self.subTest(v=v[:40]), self.assertRaises(ValueError):
                sync.satz_pruefen(self.satz(stempel.UHR_META, v))

    def test_verdraengte_uhren_als_liste(self):
        uhr = {"art": "dst", "start": "2033-05-02T08:00", "gemeldet": "2033-05-02T06:10:00+00:00"}
        sync.satz_pruefen(self.satz(stempel.VERWORFEN_META, json.dumps([uhr, {**uhr, "start": "2033-05-02T09:00+02:00"}])))
        ohne_meldung = {"art": "dst", "start": "2033-05-02T08:00"}
        for v in (json.dumps(uhr), json.dumps([uhr] * (stempel.VERWORFEN_MAX + 1)), json.dumps([{**uhr, "art": "frei"}]), json.dumps([[uhr]]), "[" * 5000,
                  json.dumps([ohne_meldung]), json.dumps([{**uhr, "gemeldet": "2033-05-02T08:10:00+02:00"}]), json.dumps([{**uhr, "gemeldet": "1969-12-31T23:59:59+00:00"}]),
                  json.dumps([{**uhr, "gemeldet": "2033-05-02T06:10:00+00:00\u0000"}]), json.dumps([{**uhr, "gemeldet": 1}]), json.dumps([{**uhr, "mehr": 1}])):
            with self.subTest(v=v[:40]), self.assertRaises(ValueError):
                sync.satz_pruefen(self.satz(stempel.VERWORFEN_META, v))

    def test_pause_merker_geprueft(self):
        gut = json.dumps({"datum": "2033-05-02", "seit": "12:00", "art": "dst", "bis": 720})
        sync.satz_pruefen(self.satz(stempel.PAUSE_META, gut))
        for v in (json.dumps({"datum": "2033-05-02", "seit": "25:00", "art": "dst", "bis": 720}), json.dumps({"datum": "x", "seit": "12:00", "art": "dst", "bis": 720}),
                  json.dumps({"datum": "2033-05-02", "seit": "12:00", "art": "dst", "bis": "720"}), json.dumps({"datum": "2033-05-02", "seit": "12:00", "art": "dst", "bis": 99999})):
            with self.subTest(v=v), self.assertRaises(ValueError):
                sync.satz_pruefen(self.satz(stempel.PAUSE_META, v))

    def test_paket_mit_ungueltiger_uhr_wird_abgelehnt(self):
        roh = json.dumps({"format": 13, "geraet": "b" * 16, "saetze": [self.satz(stempel.UHR_META, json.dumps({"art": "<b>", "start": "2033-05-02T08:00"}))]}).encode()
        with self.assertRaises(sync.SyncFehler):
            sync.paket_lesen(roh)


if __name__ == "__main__":
    unittest.main()
