# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Dienstbefreiung (Entscheidung des Entwicklers 09.12.2026): ganzer Tag wie Sonderurlaub (Soll entfällt, eigener Zähler, kein Abzug vom Urlaub),
stundenweise als gutgeschriebene Minuten (Tag.befreit) für Soll/Ist und Gleitzeit, nie in der Quote, nie Arbeitszeit für Pause und Kappzeit."""
import os
import sqlite3
import sys
import tempfile
import unittest
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
from daten import konfig  # noqa: E402
from kern import regeln, woche  # noqa: E402
from kern.regeln import Abschnitt, Tag  # noqa: E402
from kern import bericht  # noqa: E402
from daten import sync  # noqa: E402
from daten.db import Db  # noqa: E402
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from tests.vorlage import standard_db  # noqa: E402

DB = regeln.DIENSTBEFREIUNG
MI = date(2025, 6, 4)                     # Mittwoch, Arbeitstag, Soll 8:00 (40 h Mo–Fr)
SA = date(2025, 6, 7)
FEIERTAG = date(2025, 5, 1)
TEILZEIT = [Abschnitt(date(2025, 6, 1), date(2025, 6, 30), 20.0, "teilzeit", "Mo,Di,Mi,Do,Fr")]   # Soll 4:00 je Tag


def summe(tage, von=MI, bis=MI, abschnitte=()):
    """Auswertung mit Stichtag weit in der Zukunft (keine geplante Zeit)."""
    return regeln.summe(tage, [], list(abschnitte), von, bis, stichtag=date(2099, 1, 1))


class GanzerTag(unittest.TestCase):
    """Ganzer Tag Dienstbefreiung: Soll entfällt wie bei Sonderurlaub, eigener Zähler, nur an Soll-Tagen."""

    def test_art_bekannt_und_abwesend(self):
        self.assertEqual(regeln.ARTEN[DB], "Dienstbefreiung")
        self.assertIn(DB, regeln.ABWESEND)
        self.assertIn(DB, regeln.GANZE_TAGE)
        self.assertIn(DB, woche.ENTFALLEN)

    def test_soll_entfaellt_und_zaehler(self):
        s = summe([Tag(MI, art=DB)])
        self.assertEqual((s["soll_min"], s["dienstbefreiung"], s["urlaub"], s["sonderurlaub"]), (0, 1, 0, 0))
        self.assertEqual(woche.saldo_tag(MI, Tag(MI, art=DB), [], []), 0)

    def test_am_wochenende_und_feiertag_kein_zaehler(self):
        s = summe([Tag(SA, art=DB), Tag(FEIERTAG, art=DB)], FEIERTAG, SA)
        self.assertEqual(s["dienstbefreiung"], 0)

    def test_eingabe_nur_an_soll_tagen_ohne_minuten(self):
        for d in (SA, FEIERTAG):
            with self.assertRaises(konfig.Meldung):
                regeln.ganzen_tag_pruefen(d, DB, 0, [], [], {})
        with self.assertRaises(konfig.Meldung):
            regeln.ganzen_tag_pruefen(MI, DB, 60, [], [], {})
        regeln.ganzen_tag_pruefen(MI, DB, 0, [], [], {})          # kein Jahreslimit
        regeln.ganzen_tag_pruefen(MI, DB, 0, [], [], {date(2025, 6, x): DB for x in range(1, 31)})


class Stundenweise(unittest.TestCase):
    """Stundenweise Dienstbefreiung: Minuten zählen für Soll/Ist und Gleitzeit, nicht für die Quote."""

    def test_ist_und_gleitzeit_ohne_quote(self):
        t = Tag(MI, ho=240, dst=120, befreit=120)
        s = summe([t])
        self.assertEqual((s["ist_min"], s["ist_soll_min"], s["befreit_min"], s["ho_min"], s["dst_min"]), (360, 480, 120, 240, 120))
        self.assertAlmostEqual(s["quote"], 240 / 360)
        self.assertEqual(s["dst_tage"], 1)                       # Tag mit Büro bleibt Büro-Tag
        self.assertEqual(woche.saldo_tag(MI, t, [], []), 0)

    def test_ohne_arbeit_nur_befreiung(self):
        s = summe([Tag(MI, befreit=120)])
        self.assertEqual((s["ist_min"], s["ist_soll_min"], s["ho_tage"], s["dst_tage"], s["quote"]), (0, 120, 0, 0, None))

    def test_zaehler_stunden(self):
        s = summe([Tag(MI, befreit=90), Tag(date(2025, 6, 5), ho=300, befreit=30)], MI, date(2025, 6, 5))
        self.assertEqual((s["befreit_min"], s["befreit_tage"]), (120, 2))

    def test_am_freien_tag_nichts_gutgeschrieben(self):
        for d in (SA, FEIERTAG):
            with self.subTest(d=d):
                self.assertEqual(regeln.befreit_min(d, Tag(d, befreit=60), [], []), 0)

    def test_vor_beginn_nichts(self):
        self.assertEqual(regeln.befreit_min(MI, Tag(MI, befreit=60), [], [], ab=date(2025, 7, 1)), 0)

    def test_teilzeit_abschnitt(self):
        t = Tag(MI, dst=120, befreit=120)
        self.assertEqual(woche.saldo_tag(MI, t, [], TEILZEIT), 0)

    def test_krank_im_dienst_fuellt_nur_den_rest(self):
        t = Tag(MI, dst=180, art=regeln.KRANK_IM_DIENST, befreit=120)
        self.assertEqual(regeln.aufgefuellt_min(MI, t, [], []), 180)
        self.assertEqual(woche.saldo_tag(MI, t, [], []), 0)

    def test_geplant_nur_der_rest(self):
        s = regeln.summe([Tag(MI, befreit=120)], [], [], MI, MI, stichtag=MI)
        self.assertEqual(s["geplant_min"], 360)

    def test_hoechstens_bis_zum_tagessoll(self):
        """Gutgeschrieben wird höchstens Tagessoll minus Gearbeitetes, auch wenn mehr gespeichert ist (Stempeluhr nach Dienstbefreiung, Sync, Import)."""
        voll = Tag(MI, ho=480, befreit=120)                     # vorab 2:00 eingetragen, dann den vollen Tag gestempelt
        self.assertEqual(regeln.befreit_min(MI, voll, [], []), 0)
        self.assertEqual(woche.saldo_tag(MI, voll, [], []), 0)
        self.assertEqual(summe([voll])["ist_soll_min"], 480)
        self.assertEqual(regeln.befreit_min(MI, Tag(MI, ho=420, befreit=120), [], []), 60)
        self.assertEqual(woche.saldo_tag(MI, Tag(MI, ho=540, befreit=60), [], []), 60)    # über dem Soll: nur die Arbeit zählt
        self.assertEqual(regeln.befreit_min(MI, Tag(MI, dst=180, befreit=120), [], TEILZEIT), 60)
        self.assertEqual(regeln.befreit_min(MI, Tag(MI, befreit=0), [], []), 0)

    def test_krank_im_dienst_mit_zu_viel_befreiung(self):
        t = Tag(MI, dst=420, art=regeln.KRANK_IM_DIENST, befreit=120)
        self.assertEqual((regeln.befreit_min(MI, t, [], []), regeln.aufgefuellt_min(MI, t, [], [])), (60, 0))
        self.assertEqual(woche.saldo_tag(MI, t, [], []), 0)

    def test_jahreswechsel(self):
        """31.12. ist ab Werk frei: dort nichts gutgeschrieben."""
        tage = [Tag(date(2025, 12, 30), befreit=60), Tag(date(2025, 12, 31), befreit=60), Tag(date(2026, 1, 2), befreit=30)]
        self.assertEqual(summe(tage, date(2025, 1, 1), date(2025, 12, 31))["befreit_min"], 60)
        self.assertEqual(summe(tage, date(2026, 1, 1), date(2026, 12, 31))["befreit_min"], 30)


class EinsatzMittenAmTag(unittest.TestCase):
    """Beispiel der Hilfe (U20): Alarm um 10:30, zurück um 13:30. Die Lücke zählt auf die Pflichtpause an, die Einsatzzeit kommt als
    Dienstbefreiung dazu; mit 5:00 Arbeit und 3:00 Dienstbefreiung ist ein Tagessoll von 8:00 erfüllt."""

    TAG = date(2030, 3, 6)                                   # Mittwoch nach regeln.KAPPZEIT_AB, Soll 8:00

    def setUp(self):
        """Eigener Stand der Voreinstellungen (06:00–20:00, über 6:00 30 Minuten Pause)."""
        self._stand = konfig.eigener_stand()
        self._stand.__enter__()

    def tearDown(self):
        """Schließt den eigenen Stand wieder."""
        self._stand.__exit__(None, None, None)

    def test_luecke_zaehlt_als_pause(self):
        liste = [["dst", 8 * 60, 10 * 60 + 30, 0, 0], ["dst", 13 * 60 + 30, 16 * 60, 0, 0]]
        netto, kapp = regeln.tag_rechnen(liste, self.TAG, False)
        self.assertEqual([x[4] for x in netto], [150, 150])                  # keine Pflichtpause abgezogen
        self.assertEqual(kapp, {"vor": 0, "nach": 0, "ueber": 0})
        self.assertEqual(regeln.pausen_aufschluesseln(liste, self.TAG, False)["pflicht"], 0)

    def test_einsatz_fuellt_bis_zum_tagessoll(self):
        regeln.befreit_pruefen(self.TAG, 180, 300, "", [], [])
        t = Tag(self.TAG, dst=300, befreit=180)
        self.assertEqual(regeln.befreit_min(self.TAG, t, [], []), 180)
        self.assertEqual(woche.saldo_tag(self.TAG, t, [], []), 0)

    def test_mehr_als_der_rest_wird_abgewiesen(self):
        """Bis 17:00 sind es 6:00 Arbeit: dann fehlen nur 2:00, 3:00 Dienstbefreiung lehnt die Eingabe ab."""
        with self.assertRaises(konfig.Meldung):
            regeln.befreit_pruefen(self.TAG, 180, 360, "", [], [])


class Gekappt(unittest.TestCase):
    """U19: Die Tageszeile (bericht._zeile) meldet befreit_gekappt, wenn weniger zählt als eingetragen, weil der Tag schon (fast) voll ist
    (Sync, Import, nachträgliche Arbeit); freie Tage, ganze Abwesenheit und Tage vor Beginn nicht, die meldet „Daten prüfen“."""

    def zeile(self, d, t, abschnitte=(), ab=None):
        """Tageszeile wie Monat, Woche und Tag."""
        return bericht._zeile(d, t, [], list(abschnitte), {}, ab)

    def test_durch_arbeit_gekappt(self):
        z = self.zeile(MI, Tag(MI, ho=420, befreit=120))
        self.assertEqual((z["befreit_min"], z["befreit_eingetragen"], z["befreit_gekappt"]), (60, 120, True))

    def test_voller_tag_zaehlt_nichts(self):
        z = self.zeile(MI, Tag(MI, ho=480, befreit=120))
        self.assertEqual((z["befreit_min"], z["befreit_gekappt"]), (0, True))

    def test_ueber_dem_tagessoll_ohne_arbeit(self):
        self.assertTrue(self.zeile(MI, Tag(MI, befreit=600))["befreit_gekappt"])

    def test_teilzeit(self):
        z = self.zeile(MI, Tag(MI, dst=180, befreit=120), TEILZEIT)
        self.assertEqual((z["befreit_min"], z["befreit_gekappt"]), (60, True))

    def test_nicht_gekappt(self):
        for t in (Tag(MI, ho=240, befreit=120), Tag(MI, ho=480), None):
            with self.subTest(t=t):
                self.assertFalse(self.zeile(MI, t)["befreit_gekappt"])

    def test_andere_gruende_nicht(self):
        """Freier Tag, Feiertag, Jahreswechsel (31.12. frei), ganzer Tag Urlaub und Tage vor Beginn: dort zählt nichts, ohne Kappung."""
        silvester = date(2025, 12, 31)
        for d, t, ab in ((SA, Tag(SA, befreit=60), None), (FEIERTAG, Tag(FEIERTAG, befreit=60), None), (silvester, Tag(silvester, befreit=60), None),
                         (MI, Tag(MI, art="urlaub", befreit=60), None), (MI, Tag(MI, befreit=60), date(2025, 7, 1))):
            with self.subTest(d=d, art=t.art):
                self.assertFalse(self.zeile(d, t, ab=ab)["befreit_gekappt"])

    def test_meldung_nennt_den_rest(self):
        with self.assertRaises(konfig.Meldung) as m:
            regeln.befreit_pruefen(MI, 180, 360, "", [], [])
        self.assertEqual(str(m.exception), "Stunden Dienstbefreiung höchstens 02:00 (Tagessoll minus gearbeitete Zeit). Der Rest zählt nicht.")


class Eingabe(unittest.TestCase):
    """befreit_pruefen: nur an Soll-Tagen, 1 Minute bis Tagessoll minus Gearbeitetes, nicht mit ganzen Tagen."""

    def test_gueltig(self):
        regeln.befreit_pruefen(MI, 120, 360, "", [], [])
        regeln.befreit_pruefen(MI, 480, 0, "", [], [])

    def test_ungueltig(self):
        faelle = [(MI, 0, 0, ""), (MI, -5, 0, ""), (MI, 121, 360, ""), (MI, 481, 0, ""), (SA, 60, 0, ""), (FEIERTAG, 60, 0, ""),
                  (MI, 60, 0, "urlaub"), (MI, 60, 0, DB), (MI, True, 0, ""), (MI, "60", 0, "")]
        for d, befreit, gearbeitet, art in faelle:
            with self.subTest(d=d, befreit=befreit, art=art), self.assertRaises(konfig.Meldung):
                regeln.befreit_pruefen(d, befreit, gearbeitet, art, [], [])

    def test_teilzeit_grenze(self):
        regeln.befreit_pruefen(MI, 240, 0, "", [], TEILZEIT)
        with self.assertRaises(konfig.Meldung):
            regeln.befreit_pruefen(MI, 241, 0, "", [], TEILZEIT)

    def test_sync_gueltig(self):
        self.assertTrue(regeln.befreit_gueltig(0))
        self.assertTrue(regeln.befreit_gueltig(regeln.TAG_MIN))
        for w in (-1, regeln.TAG_MIN + 1, True, 1.5, "60", None):
            self.assertFalse(regeln.befreit_gueltig(w), w)


class Speichern(unittest.TestCase):
    """Spalte befreit am Tag: speichern, lesen, ein Tag nur mit Dienstbefreiung bleibt, alte Datenbanken werden mit Sicherung umgestellt."""

    def test_roundtrip_und_nicht_leer(self):
        db = standard_db(self)
        db.tag_setzen(MI, 0, 0, "", "", befreit=120)
        self.assertEqual(db.tage(2025)[0].befreit, 120)
        db.tag_setzen(MI, 0, 0, "", "")
        self.assertEqual(db.tage(2025), [])

    def test_alte_datenbank_umstellen_mit_sicherung(self):
        """Datenbank von heute ohne Spalte befreit (Stand vor 09.12.2026): Spalte kommt dazu, vorher eine Sicherung."""
        pfad = standard_db(self).pfad
        con = sqlite3.connect(pfad)
        if "befreit" in {r[1] for r in con.execute("PRAGMA table_info(tag)")}:
            con.execute("ALTER TABLE tag DROP COLUMN befreit")
        con.execute("INSERT INTO tag (datum, ho) VALUES ('2025-06-04', 480)")
        con.commit()
        con.close()
        sicherung = os.path.join(os.path.dirname(pfad), "sicherung")
        db = Db(pfad)
        self.assertEqual((db.tage(2025)[0].ho, db.tage(2025)[0].befreit), (480, 0))
        self.assertTrue(os.path.isdir(sicherung) and os.listdir(sicherung))
        con = sqlite3.connect(pfad)
        self.assertIn("befreit", {r[1] for r in con.execute("PRAGMA table_info(tag)")})
        con.close()

    def test_sync_alt_ohne_feld_und_neu(self):
        alt = {"ho": 0, "dst": 0, "art": "", "notiz": "", "konto": 0, "attest": "", "freigabe": 0, "kommen": -1, "gehen": -1, "pause": 0}
        self.assertEqual(sync._wert_tag("2025-06-04", alt)["befreit"], 0)
        self.assertEqual(sync._wert_tag("2025-06-04", {**alt, "befreit": 90})["befreit"], 90)
        self.assertEqual(sync._wert_tag("2025-06-04", {**alt, "art": DB})["art"], DB)
        self.assertGreaterEqual(sync.FORMAT, 12)

    def test_konfliktliste_nennt_befreit(self):
        """Zwei Stände, die sich nur in der Dienstbefreiung unterscheiden, zeigen in der Konfliktliste verschiedene Texte."""
        wert = {"ho": 0, "dst": 360, "art": "", "notiz": "", "befreit": 0}
        self.assertEqual(sync.inhalt_text("tag", "2025-06-04", {**wert, "befreit": 90}), "Büro 06:00, Dienstbefreiung 01:30")
        self.assertEqual(sync.inhalt_text("tag", "2025-06-04", wert), "Büro 06:00")
        del wert["befreit"]                                      # Format 11 ohne das Feld
        self.assertEqual(sync.inhalt_text("tag", "2025-06-04", wert), "Büro 06:00")


class Auswertung(unittest.TestCase):
    """Tageszeile, Monat, Jahr und Übersicht tragen die Dienstbefreiung."""

    def setUp(self):
        """Datenbank mit einem Tag stundenweise und einem ganzen Tag Dienstbefreiung."""
        self.db = standard_db(self)
        self.db.tag_setzen(MI, 240, 120, "", "", befreit=120)
        self.db.tag_setzen(date(2025, 6, 5), 0, 0, DB, "")

    def test_tageszeile(self):
        z = bericht.monat(self.db, 2025, 6)["tage"][3]
        self.assertEqual((z["befreit_min"], z["befreit"], z["ist_min"], z["ist_soll_min"], z["saldo_konto_min"]), (120, "02:00", 360, 480, 0))

    def test_tageszeile_traegt_gespeicherten_wert(self):
        """Gezählt wird gekappt (befreit_min), vorbelegt wird mit dem gespeicherten Wert (befreit_eingetragen), sonst schriebe Speichern still den Rest fest."""
        self.db.tag_setzen(MI, 240, 180, "", "", befreit=120)          # später mehr gearbeitet: nur noch 1:00 bis zum Soll
        z = bericht.monat(self.db, 2025, 6)["tage"][3]
        self.assertEqual((z["befreit_min"], z["befreit_eingetragen"]), (60, 120))
        self.assertEqual(bericht.monat(self.db, 2025, 6)["tage"][0]["befreit_eingetragen"], 0)

    def test_jahr_und_uebersicht(self):
        u = bericht.urlaub_stand(self.db, 2025)
        self.assertEqual((u["dienstbefreiung"], u["befreit_min"], u["befreit_tage"]), (1, 120, 1))
        st = bericht.steuer(self.db, 2025)
        self.assertEqual((st["dienstbefreiung"], st["befreit_stunden"], st["befreit_tage"]), (1, "02:00", 1))
        self.assertEqual(bericht.monat(self.db, 2025, 6)["text"]["befreit"], "02:00")

    def test_uebersicht_zeilen(self):
        z = bericht.uebersicht_zeilen(bericht.steuer(self.db, 2025))
        self.assertIn(["Dienstbefreiung (Tage)", 1], z)
        self.assertIn(["Dienstbefreiung stundenweise (Tage)", 1], z)
        self.assertIn(["Dienstbefreiung stundenweise (Stunden)", "02:00"], z)

    def test_uebersicht_ohne_dienstbefreiung_keine_zeile(self):
        self.db.tag_setzen(MI, 240, 120, "", "")
        self.db.tag_setzen(date(2025, 6, 5), 0, 0, "", "")
        self.assertNotIn("Dienstbefreiung", str(bericht.uebersicht_zeilen(bericht.steuer(self.db, 2025))))

    def test_woche_trennt_auffuellung(self):
        w = bericht.woche(self.db, 2025, 23)
        self.assertEqual((w["aufgefuellt_min"], w["befreit_min"]), (0, 120))


class TagSpeichern(unittest.TestCase):
    """PUT /api/tag (routen_zeiten.tag_speichern): Feld befreit (hh:mm) und Art dienstbefreiung_tag werden geprüft."""

    def setUp(self):
        """Routen-Modul und leere Datenbank."""
        from routen import routen_zeiten
        self.rz = routen_zeiten
        self.db = standard_db(self)

    def speichern(self, **p):
        """Speichert einen Tag (Vorgabe: Mittwoch MI ohne Art) und liefert ihn gelesen zurück."""
        self.rz.tag_speichern(self.db, {"datum": MI.isoformat(), "art": "", **p})
        return next(t for t in self.db.tage_alle() if t.datum.isoformat() == p.get("datum", MI.isoformat()))

    def test_stundenweise_speichern(self):
        t = self.speichern(dst="06:00", befreit="02:00")
        self.assertEqual((t.dst, t.befreit), (360, 120))

    def test_ganzer_tag_speichern(self):
        self.assertEqual(self.speichern(art=DB).art, DB)

    def test_abgelehnt(self):
        faelle = [dict(befreit="00:00"), dict(dst="06:00", befreit="02:01"), dict(datum=SA.isoformat(), befreit="01:00"),
                  dict(art="urlaub", befreit="01:00"), dict(art=DB, dst="01:00"), dict(art=DB, datum=SA.isoformat()), dict(befreit="x")]
        for p in faelle:
            with self.subTest(p=p), self.assertRaises(self.rz.Fehler):
                self.rz.tag_speichern(self.db, {"datum": MI.isoformat(), "art": "", **p})
        self.assertEqual(self.db.tage_alle(), [])

    def test_unveraendert_speichern_behaelt_wert(self):
        """Speichern ohne Änderung (Formular schickt befreit_eingetragen) lässt t.befreit gleich, auch wenn der Tag kein Soll-Tag mehr ist."""
        self.db.tag_setzen(MI, 0, 420, "", "", befreit=120)
        self.assertEqual(self.speichern(dst="07:00", befreit="02:00").befreit, 120)
        self.db.jahr_setzen(MI.year, 30, [MI])                         # Tag nachträglich eigener freier Tag
        self.assertEqual(self.speichern(dst="07:00", befreit="02:00", notiz="neu").befreit, 120)
        with self.assertRaises(self.rz.Fehler):                        # eine Änderung wird weiter geprüft
            self.speichern(dst="07:00", befreit="02:30")

    def test_tag_mit_mitternacht(self):
        """Gearbeitet 18:00 bis 01:00 (vor der Kappzeit-Regel): die Grenze ist Tagessoll minus Arbeitszeit des Tages."""
        konfig.setzen({"stempel_mitternacht": True})              # über Mitternacht nur mit der Regel (ab Werk aus)
        t = self.speichern(kommen="18:00", gehen="25:00", pause="00:30", ort="dst", befreit="01:30")
        self.assertEqual((t.dst, t.befreit), (390, 90))
        with self.assertRaises(self.rz.Fehler):
            self.rz.tag_speichern(self.db, {"datum": MI.isoformat(), "art": "", "kommen": "18:00", "gehen": "25:00", "pause": "00:30", "ort": "dst", "befreit": "01:31"})

    def test_pause_und_kappzeit_unberuehrt(self):
        """Dienstbefreiung ist keine Arbeitszeit für Pflichtpause, Kappzeit und Tagesgrenze: gleiche Uhrzeiten ergeben gleiche Minuten und Pause."""
        d = date(2026, 12, 2)
        ohne = self.speichern(datum=d.isoformat(), kommen="05:00", gehen="12:30", ort="dst")
        mit = self.speichern(datum=d.isoformat(), kommen="05:00", gehen="12:30", ort="dst", befreit="01:00")
        self.assertEqual((mit.dst, mit.pause, mit.kommen, mit.gehen, mit.befreit), (ohne.dst, ohne.pause, ohne.kommen, ohne.gehen, 60))

    def test_zeitumstellung_ist_sonntag(self):
        """Die Umstellungstage (letzter Sonntag im März und Oktober) haben kein Soll: Dienstbefreiung wird abgelehnt."""
        for d in (date(2026, 3, 29), date(2026, 10, 25)):
            for p in ({"befreit": "01:00"}, {"art": DB}):
                with self.subTest(d=d, p=p), self.assertRaises(self.rz.Fehler):
                    self.rz.tag_speichern(self.db, {"datum": d.isoformat(), "art": "", **p})

    def test_attest_behaelt_befreit(self):
        """Attest für eine Krankheitsphase setzen (attest_fuer_phase) lässt gespeicherte Stunden Dienstbefreiung eines Kranktags (etwa beim Synchronisieren) stehen."""
        self.db.tag_setzen(MI, 0, 0, "krank", "", befreit=90)
        self.rz.attest_fuer_phase(self.db, MI, "2025-06-10")
        t = self.db.tage(2025)[0]
        self.assertEqual((t.attest, t.befreit), ("2025-06-10", 90))

    def test_leer_heisst_keine(self):
        self.assertEqual(self.speichern(dst="08:00", befreit="").befreit, 0)

    def test_unveraendert_bei_laengerer_arbeit(self):
        """Das Eintrag-Blatt schickt die Dienstbefreiung unverändert mit: ein längerer Block scheitert nicht an der Grenze, gezählt wird gekappt."""
        self.speichern(dst="06:00", befreit="02:00")
        t = self.speichern(dst="07:00", befreit="02:00")
        self.assertEqual((t.dst, t.befreit, regeln.befreit_min(MI, t, [], [])), (420, 120, 60))
        self.assertEqual(self.speichern(dst="07:00", befreit="01:00").befreit, 60)     # kleiner geht immer
        with self.assertRaises(self.rz.Fehler):
            self.rz.tag_speichern(self.db, {"datum": MI.isoformat(), "art": "", "dst": "07:00", "befreit": "01:01"})   # mehr nur bis zur Grenze


class Exporte(unittest.TestCase):
    """CSV (alle Tage, Monat), Monatsbericht, Monatsnachweis, Kalender und Sammel-Import kennen die Dienstbefreiung."""

    def setUp(self):
        """Datenbank mit einem Tag stundenweise und einem ganzen Tag Dienstbefreiung."""
        self.db = standard_db(self)
        self.db.tag_setzen(MI, 0, 360, "", "", befreit=120)
        self.db.tag_setzen(date(2025, 6, 5), 0, 0, DB, "")

    def test_csv_alle_tage(self):
        from ausgabe import export
        text = export.tage_csv(export.alle_tage(self.db)).decode("utf-8")
        self.assertIn("dienstbefreiung", text.splitlines()[0])
        self.assertIn("02:00;120", text)

    def test_csv_ohne_dienstbefreiung_wie_bisher(self):
        from ausgabe import export
        self.db.tag_setzen(MI, 0, 360, "", "")
        self.assertNotIn("dienstbefreiung", export.tage_csv(export.alle_tage(self.db)).decode("utf-8").splitlines()[0])

    def test_csv_monat(self):
        from ausgabe import export
        zeilen = export.monat_zeilen(bericht.monat(self.db, 2025, 6))
        text = export.tage_csv_monat(zeilen).decode("utf-8")
        self.assertIn("dienstbefreiung", text.splitlines()[0])
        self.assertIn("dienstbefreiung_tag", text)

    def test_monatsbericht(self):
        from ausgabe import dokument
        bl = dokument.monat_dokument(self.db, 2025, 6)
        self.assertIn(["davon Dienstbefreiung", "02:00"], bl[2][2])
        self.assertIn("Dienstbefreiung 02:00", str(bl[3][2]))

    def test_monatsnachweis(self):
        from ausgabe import dokument
        n = dokument.nachweis_daten(self.db, 2025, 6)
        self.assertEqual(n["tage"][3]["anmerkung"], "Dienstbefreiung 02:00")
        self.assertEqual(n["tage"][4]["anmerkung"], "Dienstbefreiung")
        self.assertEqual((n["summe"]["dienstbefreiung"], n["summe"]["befreit"]), (1, "02:00"))
        summen = dokument.nachweis_dokument(n)[4]
        self.assertIn("Dienstbefreiung (Tage)", summen[1])
        self.assertIn("Dienstbefreiung stundenweise (Stunden)", summen[1])

    def test_monatsnachweis_krank_im_dienst(self):
        """Ein Tag „Krank im Dienst“ mit Stunden Dienstbefreiung nennt sie in der Anmerkung (ohne Art und Notiz), wie sie in der Summe zählen."""
        from ausgabe import dokument
        self.db.tag_setzen(MI, 0, 180, "krank_dienst", "privat", befreit=120)
        n = dokument.nachweis_daten(self.db, 2025, 6)
        self.assertEqual(n["tage"][3]["anmerkung"], "Dienstbefreiung 02:00")
        self.assertEqual(n["summe"]["befreit"], "02:00")

    def test_kalender(self):
        from ausgabe import export
        self.assertEqual(export.ICS_ARTEN[DB], "Dienstbefreiung")

    def test_sammel_import(self):
        from routen import routen_zeiten
        db = standard_db(self)
        routen_zeiten.tage_import(db, {"tage": [{"datum": MI.isoformat(), "art": "", "dst": "06:00", "befreit": "02:00"}]})
        self.assertEqual(db.tage(2025)[0].befreit, 120)
        with self.assertRaises(routen_zeiten.Fehler):
            routen_zeiten.tage_import(db, {"tage": [{"datum": SA.isoformat(), "art": "", "befreit": "02:00"}]})


class DatenPruefen(unittest.TestCase):
    """„Daten prüfen“: Dienstbefreiung an einem freien Tag oder neben einer Abwesenheit ist ein Befund."""

    def funde(self, *tage):
        """Funde von „Daten prüfen“ für eine Datenbank nur mit diesen Tagen (Zeilen wie db.tage_setzen)."""
        from kern import eintraege_pruefen
        db = standard_db(self)
        db.tage_setzen(tage)
        return eintraege_pruefen.funde(db)

    def test_am_freien_tag(self):
        for d in (SA, FEIERTAG):
            for zeile in ((d, 0, 0, DB, "", 0), (d, 0, 0, "", "", 0, "", 0, -1, -1, 0, 60)):
                with self.subTest(d=d, zeile=zeile):
                    f = self.funde(zeile)
                    self.assertEqual([x["id"] for x in f], ["dienstbefreiung-frei"])
                    self.assertIn("Dienstbefreiung zählt an freien Tagen nicht", f[0]["text"])

    def test_neben_abwesenheit(self):
        f = self.funde((MI, 0, 0, "urlaub", "", 0, "", 0, -1, -1, 0, 120))
        self.assertEqual([x["id"] for x in f], ["doppelt"])
        self.assertIn("Erholungsurlaub und 02:00 Stunden Dienstbefreiung", f[0]["text"])

    def test_am_arbeitstag_kein_befund(self):
        self.assertEqual(self.funde((MI, 0, 360, "", "", 0, "", 0, -1, -1, 0, 120), (date(2025, 6, 5), 0, 0, DB, "", 0)), [])

    def test_mehr_als_bis_zum_tagessoll(self):
        f = self.funde((MI, 0, 480, "", "", 0, "", 0, -1, -1, 0, 120))
        self.assertEqual([(x["id"], x["schwere"]) for x in f], [("dienstbefreiung-zuviel", "hinweis")])
        self.assertIn("Von 02:00 Stunden Dienstbefreiung zählen nur 00:00", f[0]["text"])


class Demo(unittest.TestCase):
    """Demo: der ganze Tag Dienstbefreiung ersetzt mit Homeoffice nur einen Tag ohne Büro; weniger Büro höbe die Monatsquote über die Grenze der Demo."""

    class Zufall:
        """Zieht immer: random 0, erster Tag, kürzeste Dienstbefreiung."""
        random = staticmethod(lambda: 0)
        randrange = staticmethod(lambda n: 0)
        choice = staticmethod(lambda folge: folge[0])

    def test_ganzer_tag_nicht_an_einem_tag_mit_buero(self):
        from daten import demo
        db = standard_db(self)
        db.tage_setzen([(MI, 240, 240, "", "", 0), (date(2025, 6, 5), 480, 0, "", "", 0)])
        demo._dienstbefreiung(db, self.Zufall)                 # gezogen wird MI (Homeoffice und Büro): kein ganzer Tag, dafür Stunden
        tage = {t.datum: t for t in db.tage_alle()}
        self.assertEqual((tage[MI].art, tage[MI].dst, tage[MI].befreit), ("", 240, 60))
        self.assertEqual((tage[date(2025, 6, 5)].art, tage[date(2025, 6, 5)].ho), ("", 480))
        db.tage_setzen([(MI, 480, 0, "", "", 0)])
        demo._dienstbefreiung(db, self.Zufall)                 # nur Homeoffice: ganzer Tag
        self.assertEqual(next(t for t in db.tage_alle() if t.datum == MI).art, DB)


class Suche(unittest.TestCase):
    """Die Art „Dienstbefreiung“ in der Suche findet ganze Tage und Tage mit stundenweiser Dienstbefreiung."""

    def test_findet_beide(self):
        from kern import suche
        tage = [Tag(MI, dst=360, befreit=120), Tag(date(2025, 6, 5), art=DB), Tag(date(2025, 6, 6), dst=480)]
        r = suche.suchen(tage, text="", arten=[DB], ort="", von=date(2025, 1, 1), bis=date(2025, 12, 31), zeitformat="hhmm")
        self.assertEqual([z["datum"] for z in r["treffer"]], ["2025-06-05", "2025-06-04"])
        self.assertEqual((r["treffer"][1]["befreit"], r["treffer"][1]["befreit_min"]), ("02:00", 120))
        self.assertEqual(r["treffer"][0]["befreit_min"], 0)

    def test_treffer_zeigt_kennzeichen(self):
        """Ein Treffer nur über stundenweise Dienstbefreiung zeigt das Kennzeichen, damit man sieht, warum er gefunden wurde."""
        import json
        import shutil
        if not shutil.which("node"):
            self.skipTest("node fehlt")
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from test_ui_abwesenheit import node as seite_node
        from test_ui_zeit import MIT_TAGBLATT
        treffer = [{"datum": "2025-06-04", "datum_text": "Mi 04.06.2025", "art": "", "ho": "", "dst": "06:00", "gesamt": "06:00", "gesamt_min": 360,
                    "befreit": "02:00", "befreit_min": 120, "notiz": ""},
                   {"datum": "2025-06-03", "datum_text": "Di 03.06.2025", "art": "", "ho": "", "dst": "08:00", "gesamt": "08:00", "gesamt_min": 480,
                    "befreit": "<i>x", "befreit_min": 120, "notiz": ""},
                   {"datum": "2025-06-02", "datum_text": "Mo 02.06.2025", "art": "", "ho": "", "dst": "08:00", "gesamt": "08:00", "gesamt_min": 480,
                    "befreit": "01:00", "befreit_min": "60", "notiz": ""}]
        html = seite_node("seiten/suche.js", f"sucheErgebnisHtml({json.dumps({'treffer': treffer, 'anzahl': 3, 'mehr': False})})", vorher=MIT_TAGBLATT)
        self.assertIn('<span class="chip art a-dienstbefreiung_tag">Dienstbefreiung 02:00</span>', html)
        self.assertIn("Dienstbefreiung &lt;i&gt;x", html)                    # Text maskiert
        self.assertNotIn("<i>", html)
        self.assertNotIn("Dienstbefreiung 01:00", html)                      # befreit_min nur als ganze Zahl


class Oberflaeche(unittest.TestCase):
    """Tageszeile der Oberfläche: Kennzeichen „Dienstbefreiung hh:mm“ neben HO und Büro."""

    def test_tageszeile(self):
        import json
        import shutil
        if not shutil.which("node"):
            self.skipTest("node fehlt")
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from test_ui_zeit import STUBS, TAGBLATT, node, tag
        t = tag("2026-12-02", wt="Mi", dst="06:00", befreit="02:00", befreit_min=120, ist_min=360, ist_soll_min=480, saldo="+00:00", saldo_min=0)
        html = node(TAGBLATT, f"tagZeileHtml({json.dumps(t)}, '2026-12-05', saldoKlasse, true)", vorher=STUBS)
        self.assertIn('<span class="chip art a-dienstbefreiung_tag">Dienstbefreiung 02:00</span>', html)


    def test_eintrag_blatt_schickt_gespeicherten_wert(self):
        """Ändern eines Eintrags auf der Seite Tag schickt die gespeicherte Dienstbefreiung (befreit_eingetragen), nicht den gekappten Zählwert."""
        import json
        import shutil
        if not shutil.which("node"):
            self.skipTest("node fehlt")
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from test_ui_zeit import STUBS, TAGBLATT, node, tag
        z = tag("2025-06-04", wt="Mi", dst="07:00", ist_min=420, befreit="01:00", befreit_min=60, befreit_eingetragen=120)
        daten = node(TAGBLATT, f"eintragDaten({json.dumps(z)}, 0, null)", vorher=STUBS)
        self.assertEqual(daten["befreit"], "02:00")
        daten = node(TAGBLATT, f"eintragDaten({json.dumps({**z, 'befreit_eingetragen': 0})}, 0, null)", vorher=STUBS)
        self.assertEqual(daten["befreit"], "")

    def test_etikett_nennt_quote_nur_mit_quote(self):
        """„nicht in der Quote“ steht am Feld nur, wenn es eine Quote gibt (Bedingung wie [[quote]] in der Hilfe)."""
        import shutil
        if not shutil.which("node"):
            self.skipTest("node fehlt")
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from test_ui_zeit import STUBS, TAGBLATT, node
        for modus, mit in (("grenze", True), ("ohne", True), ("kein", False), ("nur", False)):
            with self.subTest(modus=modus):
                text = node(TAGBLATT, "befreitEtikett()", {"ho_modus": modus}, vorher=STUBS)
                self.assertTrue(text.startswith("(Stunden frei vom Dienst; zählen im Ist"))
                self.assertEqual("nicht in der Quote" in text, mit)

    def test_hilfe_nennt_sondertage_mit_eigenem_modul(self):
        """Dienstbefreiung ist ein eigenes Modul (Entscheidung des Entwicklers 09.12.2026): Mit ihm gibt es den Reiter Sondertage immer, auch ohne
        Sonderurlaub, Kind krank und Freizeitkonto; der Satz „nur im Monatsnachweis“ entfällt. Modul aus: kein Abschnitt."""
        import shutil
        if not shutil.which("node"):
            self.skipTest("node fehlt")
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from test_hilfe import abschnitt, hilfe
        nur = abschnitt(hilfe(konfig={"module_aus": ["sonderurlaub", "kind_krank", "freizeit"]})["html"], "dienstbefreiung")
        self.assertIn("Sondertage", nur)
        self.assertIn("kein Limit", nur)
        self.assertNotIn("Monatsnachweis", nur)
        self.assertEqual(abschnitt(hilfe(konfig={"module_aus": ["dienstbefreiung"]})["html"], "dienstbefreiung"), "")

    def test_chip_in_der_farbe_des_rasters(self):
        """Chip und Rasterzelle haben eine Farbfamilie wie bei Sonderurlaub (Urlaub): Dienstbefreiung wie Gleittag (Raster --c-gleit)."""
        import re
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from webtext import lesen
        css = lesen("grundlage.css")

        def farbe(art):
            """Hintergrund der letzten (geltenden) Regel für den Chip der Art."""
            return re.findall(r"\.chip\.a-" + art + r"(?![\w-])[^{]*\{background:([^;}]+)", css)[-1]
        self.assertEqual(farbe("dienstbefreiung_tag"), farbe("gleittag"))
        self.assertEqual(farbe("sonderurlaub_tag"), farbe("urlaub"))
        self.assertIn(".kz.t-dienstbefreiung_tag{--t:var(--c-gleit)}", lesen("seiten/monat.css"))

class TagNurMitBefreiung(unittest.TestCase):
    """Ein Tag nur mit stundenweiser Dienstbefreiung ist eingetragen (nicht „fehlend“), neben einer Abwesenheit zählt sie nicht."""

    def test_nicht_fehlend(self):
        from kern import zutun
        db = standard_db(self)
        db.tage_setzen([(date(2025, 6, 2), 480, 0, "", "", 0), (MI, 0, 0, "", "", 0, "", 0, -1, -1, 0, 120)])
        self.assertNotIn(MI, zutun.fehlende_tage(db, date(2025, 6, 5)))
        self.assertTrue(bericht.heute(db, MI)["eingetragen"])

    def test_neben_abwesenheit_nichts(self):
        self.assertEqual(regeln.befreit_min(MI, Tag(MI, art="urlaub", befreit=60), [], []), 0)

    def test_oberflaeche_kennzeichen_und_raster(self):
        import json
        import shutil
        if not shutil.which("node"):
            self.skipTest("node fehlt")
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from test_ui_zeit import STUBS, TAGBLATT, node, tag
        t = tag("2026-12-02", wt="Mi", befreit="02:00", befreit_min=120, ist_min=0, ist_soll_min=120, saldo="-06:00", saldo_min=-360)
        html = node(TAGBLATT, f"tagZeileHtml({json.dumps(t)}, '2026-12-05', saldoKlasse, true)", vorher=STUBS)
        self.assertIn("Dienstbefreiung 02:00", html)
        self.assertNotIn("noch nichts eingetragen", html)

    def test_gespeichert_ohne_zaehlwert_ist_eintrag(self):
        """Gespeicherte Dienstbefreiung, die nicht mehr zählt (befreit_min 0, befreit_eingetragen > 0), ist ein Eintrag wie in zutun und bericht.heute:
        kein „noch nichts eingetragen“, kein Leerzustand; der Chip zeigt weiter nur den gezählten Wert."""
        import json
        import shutil
        if not shutil.which("node"):
            self.skipTest("node fehlt")
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from test_ui_zeit import STUBS, TAGBLATT, node, tag
        t = tag("2026-12-02", wt="Mi", befreit_min=0, befreit_eingetragen=120)
        self.assertTrue(node(TAGBLATT, f"tagHatEintrag({json.dumps(t)})", vorher=STUBS))
        html = node(TAGBLATT, f"tagZeileHtml({json.dumps(t)}, '2026-12-03', saldoKlasse, true)", vorher=STUBS)
        self.assertNotIn("noch nichts eingetragen", html)
        self.assertNotIn("a-dienstbefreiung_tag", html)

    def test_raster_nennt_gespeicherten_wert(self):
        """Monats-Raster: ein später freier Tag mit gespeicherter Dienstbefreiung heißt für den Screenreader nicht „kein Eintrag“."""
        import json
        import re
        import shutil
        if not shutil.which("node"):
            self.skipTest("node fehlt")
        from tests.test_gegen_taglive import oberflaeche, KEINE_UHR
        db = standard_db(self)
        mi = date(2026, 11, 18)
        db.tag_setzen(mi, 0, 0, "", "", befreit=120)
        db.jahr_setzen(2026, 30, [mi])                                 # Tag nachträglich eigener freier Tag: zählt nicht mehr
        m = json.loads(json.dumps(bericht.monat(db, 2026, 11)))
        html = oberflaeche(f"return rasterHtml({json.dumps(m)}, '2026-11-23');", "2026-11-23T10:00:00", "#/monat/2026/11", KEINE_UHR, {})
        name = dict(re.findall(r'data-d="([^"]+)"[^>]*aria-label="([^"]*)"', html))[mi.isoformat()]
        self.assertIn("Dienstbefreiung", name)
        self.assertNotIn("kein Eintrag", name)


class Modul(unittest.TestCase):
    """Eigenes Modul „dienstbefreiung“ wie Sonderurlaub und Kind krank (Entscheidung des Entwicklers 09.12.2026): ab Werk an, aus blendet
    Art, Feld, Karte und Zeilen aus; gespeicherte Werte zählen weiter."""

    def tearDown(self):
        """Setzt die Einstellungen auf den Werkszustand zurück."""
        konfig.zuruecksetzen()

    def test_modul_ab_werk_an(self):
        self.assertIn("dienstbefreiung", konfig.MODULE)
        self.assertNotIn("dienstbefreiung", konfig.STANDARD["module_aus"])

    def test_zeilen_der_auswertungen_haengen_am_modul(self):
        for feld, wert in (("dienstbefreiung", 1), ("befreit_tage", 1), ("befreit", 60)):
            self.assertTrue(bericht.zutreffend(feld, wert), feld)
        konfig.aendern({"module_aus": ["dienstbefreiung"]}, "rueckwirkend")
        for feld, wert in (("dienstbefreiung", 1), ("befreit_tage", 1), ("befreit", 60)):
            self.assertFalse(bericht.zutreffend(feld, wert), feld)

    def test_uebersicht_ohne_stunden_bei_modul_aus(self):
        db = standard_db(self)
        db.tag_setzen(MI, 0, 360, "", "", befreit=120)
        konfig.aendern({"module_aus": ["dienstbefreiung"]}, "rueckwirkend")
        s = bericht.steuer(db, 2025)
        self.assertEqual(s["befreit_min"], 120)                          # gezählt wird weiter
        self.assertNotIn(bericht.BEFREIT_STUNDEN_ZEILE, [z[0] for z in bericht.uebersicht_zeilen(s)])


@unittest.skipUnless(__import__("shutil").which("node"), "node fehlt")
class ModulOberflaeche(unittest.TestCase):
    """Oberfläche des Moduls (Reiter: test_ui_abwesenheit.Sondertage): Karte (auch mit 0), Art und Feld im Tag-Blatt, Zeilen in Steuer und Monatsnachweis."""

    def setUp(self):
        """tests/ auf den Pfad (Helfer test_ui_abwesenheit, test_ui_zeit, webtext)."""
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

    def sondertage(self, aus):
        """HTML der Karten des Reiters Sondertage mit den Modulen aus (Dienstbefreiung im Jahr: 0)."""
        from test_ui_abwesenheit import node, urlaub_antwort
        return node("seiten/sondertage.js", "seiteSondertage()", {"GET /urlaub/2026": urlaub_antwort()}, {"module_aus": aus})

    def test_karte_immer_auch_mit_0(self):
        html = self.sondertage(["freizeit"])
        self.assertIn("Dienstbefreiung 2026", html)
        self.assertIn(' data-modul="dienstbefreiung"', html)
        self.assertNotIn("Dienstbefreiung 2026", self.sondertage(["freizeit", "dienstbefreiung"]))

    def test_art_und_feld_im_tagblatt(self):
        from test_ui_zeit import STUBS, TAGBLATT, node
        self.assertTrue(node(TAGBLATT, "artAn('dienstbefreiung_tag')", vorher=STUBS))
        self.assertFalse(node(TAGBLATT, "artAn('dienstbefreiung_tag')", {"module_aus": ["dienstbefreiung"]}, vorher=STUBS))
        self.assertIn(' data-modul="dienstbefreiung"', node(TAGBLATT, "befreitZeileHtml({})", {"module_aus": ["dienstbefreiung"]}, vorher=STUBS))
        self.assertNotIn(' data-modul="dienstbefreiung"', node(TAGBLATT, "befreitZeileHtml({befreit_eingetragen: 60})", vorher=STUBS))   # gespeichert: bleibt änderbar

    def test_steuer_und_nachweis_ohne_stunden_bei_modul_aus(self):
        import webtext
        self.assertIn('modulAn("dienstbefreiung")', webtext.block(webtext.lesen("seiten/monatsnachweis.js"), "function nachweisVorschau("))
        self.assertIn('befreit_tage: "dienstbefreiung"', webtext.lesen("seiten/steuer.js"))
        self.assertIn('dienstbefreiung_tag: "dienstbefreiung"', webtext.lesen("grundlage.js"))

    def test_steuer_zeilen_haengen_am_modul(self):
        """Seite Steuer: Zeilen der Dienstbefreiung (Tage, stundenweise Tage und Stunden) fehlen mit Modul aus, sind sonst da."""
        from test_ui_auswertung import STEUER, node
        api = {"GET /steuer/2026": {**STEUER, "dienstbefreiung": 2, "befreit_tage": 1, "befreit_min": 120, "befreit_stunden": "02:00"}}
        an = node("seiten/steuer.js", "seiteSteuer()", api)
        aus = node("seiten/steuer.js", "seiteSteuer()", api, {"module_aus": ["dienstbefreiung"]})
        for text in ("Dienstbefreiung (Tage)", "Dienstbefreiung stundenweise (Tage)", "Dienstbefreiung stundenweise (Stunden)"):
            self.assertIn(text, an, text)
            self.assertNotIn(text, aus, text)

    def test_nachweis_vorschau_zeilen_haengen_am_modul(self):
        """Vorschau des Monatsnachweises: Summen der Dienstbefreiung (Tage, Stunden) fehlen mit Modul aus, sind sonst da."""
        from test_ui_auswertung import nachweis_antwort, nachweis_api, node
        summe = {"stunden": "7:45", "urlaub": 0, "gleittage": 0, "freizeit": 0, "dienstbefreiung": 1, "befreit": "02:00", "befreit_min": 120}
        api = nachweis_api(summe=summe)
        an = node("seiten/monatsnachweis.js", "seiteMonatsnachweis()", api, None, "#/monatsnachweis")
        aus = node("seiten/monatsnachweis.js", "seiteMonatsnachweis()", api, {"module_aus": ["dienstbefreiung"]}, "#/monatsnachweis")
        for text in ("Dienstbefreiung (Tage)", "Dienstbefreiung stundenweise (Stunden)"):
            self.assertIn(text, an, text)
            self.assertNotIn(text, aus, text)
        self.assertIn("Arbeitsstunden gesamt", aus)


class ModulNurAnzeige(unittest.TestCase):
    """Das Modul blendet nur aus: Dokumente zeigen die Summen nicht mehr, gerechnet wird mit den gespeicherten Werten weiter wie vorher."""

    def tearDown(self):
        """Setzt die Einstellungen auf den Werkszustand zurück."""
        konfig.zuruecksetzen()

    def _db(self):
        """Juni 2025 mit einem ganzen Tag Dienstbefreiung (Do 5.) und einem Tag mit 2 Stunden stundenweise (Mi 4., 6 Stunden gearbeitet)."""
        db = standard_db(self)
        db.tag_setzen(MI, 0, 360, "", "", befreit=120)
        db.tag_setzen(date(2025, 6, 5), 0, 0, DB, "")
        return db

    def _werte(self, db):
        """Ist, Gleitzeit-Verlauf, Freizeitkonto und Summen des Monats für den Vergleich."""
        m = bericht.monat(db, 2025, 6)
        return (m["summe"], woche.verlauf(db, 2025, heute=date(2025, 6, 30)), woche.freizeit_konto(db, date(2025, 6, 30)))

    def test_rechnung_mit_modul_aus_unveraendert(self):
        db = self._db()
        an = self._werte(db)
        self.assertGreater(an[0]["befreit_min"], 0)
        self.assertGreater(an[0]["dienstbefreiung"], 0)
        konfig.aendern({"module_aus": ["dienstbefreiung"]}, "rueckwirkend")
        self.assertEqual(self._werte(db), an)

    def test_nachweis_dokument_summen_haengen_am_modul(self):
        """PDF/Excel/Word-Inhalt (dokument.nachweis_dokument): Summen der Dienstbefreiung nur mit Modul an."""
        from ausgabe import dokument
        db = self._db()
        an = dokument.nachweis_dokument(dokument.nachweis_daten(db, 2025, 6))[4][1]
        self.assertIn("Dienstbefreiung (Tage)", an)
        self.assertIn("Dienstbefreiung stundenweise (Stunden)", an)
        konfig.aendern({"module_aus": ["dienstbefreiung"]}, "rueckwirkend")
        aus = dokument.nachweis_dokument(dokument.nachweis_daten(db, 2025, 6))[4][1]
        self.assertEqual(aus, ["Arbeitsstunden gesamt"])


if __name__ == "__main__":
    unittest.main()
