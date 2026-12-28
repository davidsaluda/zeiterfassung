# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Auftrag 08.12.2026, Thema A1 (unabhängig vom Bauteam geschrieben): Überschneidung mit der laufenden Stempeluhr bei Import,
Papierkorb, Rückgängig, Synchronisieren und Wiederherstellen (Entscheidung des Entwicklers E5).

Festgelegt:
- Sammel-Import, Papierkorb (Zurückholen), Rückgängig lehnen ab wie „Tag speichern“: dieselbe Meldung, 400, nichts geschrieben, die Eingabe
  (Papierkorb-Eintrag, Rückgängig-Kennung) bleibt.
- Synchronisieren und Wiederherstellen übernehmen den Tag, „Daten prüfen“ meldet ihn als neuen Befund, „Zu tun“ als neuen Eintrag.
- Berühren ist erlaubt; ohne laufende Uhr nichts.
Die Kennung des neuen Befunds und des Zu-tun-Eintrags legt das Bauteam fest; die Tests vergleichen deshalb mit einer Kontroll-Datenbank, die sich nur
in der Überschneidung unterscheidet (gleiche Stunden, ein Tag berührt die Uhr nur). Für Befunde startet die Uhr in der Vergangenheit, weil
„Daten prüfen“ kein erfundenes Jetzt kennt. Erfundene Tage, nur Wegwerf-Datenbanken."""
import base64
import http.client
import json
import shutil
import tempfile
import unittest
from datetime import date, datetime, timedelta
from unittest import mock

from daten import konfig, papierkorb, rueckgaengig, stempel, sync
from kern import eintraege_pruefen, regeln, zutun
from routen import routen_zeiten
from routen.eingabe import Fehler
from tests.test_gegen_jahreswechsel_debug import MESZ, MEZ, deutsche_ortszeit
from tests.vorlage import frisch
from tests import vorlage

TAG = date(2030, 3, 5)                                       # ein Dienstag
SCHALTTAG = date(2028, 2, 29)
WERKTAG = date(2024, 2, 27)                                  # Dienstag ohne Feiertag; „vorgestern“ wäre am 26.12. Heiligabend und selbst ein Befund
FEIERTAG = date(2030, 12, 25)
HERBST = date(2026, 10, 25)                                  # Sommerzeit endet 03:00 MESZ
HEUTIGE_FUNDE = {eintraege_pruefen.GEHEN_VOR_KOMMEN, eintraege_pruefen.DOPPELT, eintraege_pruefen.FEIERTAG, eintraege_pruefen.URLAUB}
LAUFENDE_UHR_ANFANG = stempel.LAUFENDE_UHR.split("{")[0]     # „Der Eintrag “
MARKE = "<script>marke-0812</script>"


def wand(stunde: int, minute: int = 0, tag: date = TAG) -> datetime:
    """Wanduhrzeit ohne Versatz (so rechnen Stempeluhr und PUT /api/tag)."""
    return datetime.combine(tag, datetime.min.time()).replace(hour=stunde, minute=minute)


def mit_versatz(stunde: int, minute: int = 0, tag: date = TAG) -> datetime:
    """Derselbe Zeitpunkt mit dem Versatz der Ortszeit (so rechnen Papierkorb und Rückgängig)."""
    return wand(stunde, minute, tag).astimezone()


def tag_von(db, d: date = TAG):
    """Der gespeicherte Tag d oder None."""
    return next((t for t in db.tage(d.year) if t.datum == d), None)


def eintrag(d: date, kommen: str, gehen: str, ort: str = "ho") -> dict:
    """Ein Tag mit Uhrzeit, wie Oberfläche und Import ihn schicken."""
    return {"datum": d.isoformat(), "kommen": kommen, "gehen": gehen, "ort": ort}


def meldung_beim_speichern(db, tag: dict, jetzt: datetime) -> str:
    """Die Meldung, mit der „Tag speichern“ denselben Tag gegen die laufende Uhr ablehnt (Maßstab für „gleiche Meldung“)."""
    with mock.patch.object(db, "tag_setzen", side_effect=AssertionError("darf nicht schreiben")):
        try:
            routen_zeiten.tag_speichern(db, dict(tag), jetzt=jetzt)
        except Fehler as e:
            return str(e)
    raise AssertionError("Tag speichern lehnt nicht ab")


def minuten(text: str) -> int:
    """hh:mm als Minuten ab Mitternacht (24:45 = 1485)."""
    h, m = text.split(":")
    return int(h) * 60 + int(m)


def mit_tag(db, d: date, kommen: str, gehen: str) -> None:
    """Schreibt einen Tag Homeoffice von kommen bis gehen direkt (so schreibt ihn auch das Synchronisieren)."""
    von, bis = minuten(kommen), minuten(gehen)
    db.tag_setzen(d, bis - von, 0, "", "", 0, "", 0, von, bis, 0)


def funde(db) -> set:
    """Alle Befunde von „Daten prüfen“ als {(Kennung, Datum)}, ignorierte eingeschlossen."""
    return {(f["id"], f["datum"]) for f in eintraege_pruefen.funde(db)}


def zutun_kennungen(db) -> set:
    """Kennungen der Einträge von „Zu tun“ jetzt (Stand ohne Synchronisieren und Sicherung)."""
    return {e["id"] for e in zutun.eintraege(db, datetime.now(), {})}


# ---------------------------------------------------------------- ablehnen: Sammel-Import

class ImportWieSpeichern(unittest.TestCase):
    """Der Sammel-Import lehnt wie „Tag speichern“ ab: gleiche Meldung, nichts geschrieben; Berühren und ohne Uhr gehen."""
    def setUp(self):
        """Frische Datenbank."""
        self.db = frisch()

    def abgelehnt(self, tag: dict, jetzt: datetime) -> Fehler:
        """Import des einen Tages; erwartet die Ablehnung und gibt den Fehler zurück."""
        with self.assertRaises(Fehler) as f:
            routen_zeiten.tage_import(self.db, {"tage": [tag]}, jetzt=jetzt)
        return f.exception

    def test_gleiche_meldung_wie_speichern(self):
        self.db.stempel_setzen("ho", wand(9))
        tag = eintrag(TAG, "08:00", "10:00")
        f = self.abgelehnt(tag, wand(12))
        self.assertEqual(f.zusatz["abgelehnt"][0]["grund"], meldung_beim_speichern(self.db, tag, wand(12)))
        self.assertEqual(f.status, 400)
        self.assertIsNone(tag_von(self.db))

    def test_beruehren_am_ende_der_uhr_geht(self):
        """Uhr 09:00 bis jetzt 10:00; ein Eintrag ab 10:00 berührt nur."""
        self.db.stempel_setzen("ho", wand(9))
        self.assertEqual(routen_zeiten.tage_import(self.db, {"tage": [eintrag(TAG, "10:00", "11:00")]}, jetzt=wand(10))["tage"], 1)

    def test_ohne_laufende_uhr_geht(self):
        self.assertEqual(routen_zeiten.tage_import(self.db, {"tage": [eintrag(TAG, "08:00", "10:00")]}, jetzt=wand(12))["tage"], 1)

    def test_uhr_null_minuten_beruehren_geht(self):
        """Die Uhr läuft seit dieser Minute (0 Minuten); ein Eintrag bis zum Beginn berührt nur."""
        self.db.stempel_setzen("ho", wand(12))
        self.assertEqual(routen_zeiten.tage_import(self.db, {"tage": [eintrag(TAG, "11:00", "12:00")]}, jetzt=wand(12))["tage"], 1)

    def test_schalttag(self):
        self.db.stempel_setzen("ho", wand(9, 0, SCHALTTAG))
        self.abgelehnt(eintrag(SCHALTTAG, "08:00", "09:01"), wand(12, 0, SCHALTTAG))
        self.assertIsNone(tag_von(self.db, SCHALTTAG))

    def test_feiertag(self):
        self.db.stempel_setzen("ho", wand(9, 0, FEIERTAG))
        f = self.abgelehnt(eintrag(FEIERTAG, "08:00", "10:00"), wand(12, 0, FEIERTAG))
        self.assertTrue(f.zusatz["abgelehnt"][0]["grund"].startswith(LAUFENDE_UHR_ANFANG))

    def test_teilzeit_abschnitt(self):
        """Ein Teilzeit-Abschnitt (Mo–Mi) ändert nichts an der Prüfung gegen die Uhr."""
        self.db.abschnitt_speichern(regeln.Abschnitt(date(2030, 1, 1), date(2030, 12, 31), 20, "teilzeit", "Mo,Di,Mi"))
        self.db.stempel_setzen("ho", wand(9))
        self.abgelehnt(eintrag(TAG, "08:00", "10:00"), wand(12))
        self.assertIsNone(tag_von(self.db))

    def test_jahreswechsel_silvester_bis_ueber_mitternacht(self):
        """Uhr seit Neujahr 00:15; ein Silvester-Eintrag bis 24:45 schneidet sie."""
        neujahr = date(2031, 1, 1)
        self.db.stempel_setzen("ho", wand(0, 15, neujahr))
        self.abgelehnt(eintrag(date(2030, 12, 31), "22:00", "24:45"), wand(1, 0, neujahr))
        self.assertIsNone(tag_von(self.db, date(2030, 12, 31)))

    def test_ein_abgelehnter_tag_haelt_alle_an(self):
        self.db.stempel_setzen("ho", wand(9))
        tage = [{"datum": (TAG - timedelta(days=1)).isoformat(), "ho": "8:00"}, eintrag(TAG, "08:00", "10:00")]
        with self.assertRaises(Fehler):
            routen_zeiten.tage_import(self.db, {"tage": tage}, jetzt=wand(12))
        self.assertEqual(self.db.tage(TAG.year), [])


class ImportHerbstnacht(unittest.TestCase):
    """In der Herbstnacht zählt die Achse echte Minuten (stempel._achse); deutsche Ortszeit erfunden."""
    def setUp(self):
        """Frische Datenbank, deutsche Ortszeit unabhängig vom Rechner."""
        self.db = frisch()
        p = mock.patch.object(stempel, "_ortszeit", deutsche_ortszeit)
        p.start()
        self.addCleanup(p.stop)

    def test_uhr_in_der_zweiten_stunde_schneidet_eintrag_danach(self):
        """Uhr seit 02:15 MEZ (zweites Mal 02:15), jetzt 04:00 MEZ; ein Eintrag 03:00–04:00 liegt in der Uhr."""
        self.db.stempel_setzen("ho", datetime(2026, 10, 25, 2, 15, tzinfo=MEZ))
        with self.assertRaises(Fehler):
            routen_zeiten.tage_import(self.db, {"tage": [eintrag(HERBST, "03:00", "04:00")]}, jetzt=datetime(2026, 10, 25, 4, 0, tzinfo=MEZ))
        self.assertIsNone(tag_von(self.db, HERBST))

    def test_eintrag_vor_der_doppelten_stunde_geht(self):
        """Uhr seit 02:15 MEZ; ein Eintrag 00:00–01:30 (Sommerzeit) liegt davor."""
        self.db.stempel_setzen("ho", datetime(2026, 10, 25, 2, 15, tzinfo=MEZ))
        r = routen_zeiten.tage_import(self.db, {"tage": [eintrag(HERBST, "00:00", "01:30")]}, jetzt=datetime(2026, 10, 25, 4, 0, tzinfo=MEZ))
        self.assertEqual(r["tage"], 1)

    def test_uhr_in_der_ersten_stunde(self):
        """Uhr seit 02:15 MESZ (erstes Mal), jetzt 03:30 MEZ; ein Eintrag 03:00–04:00 schneidet sie."""
        self.db.stempel_setzen("ho", datetime(2026, 10, 25, 2, 15, tzinfo=MESZ))
        with self.assertRaises(Fehler):
            routen_zeiten.tage_import(self.db, {"tage": [eintrag(HERBST, "03:00", "04:00")]}, jetzt=datetime(2026, 10, 25, 3, 30, tzinfo=MEZ))


# ---------------------------------------------------------------- ablehnen: Papierkorb

class PapierkorbWieSpeichern(unittest.TestCase):
    """Zurückholen aus dem Papierkorb lehnt ab wie „Tag speichern“; der Eintrag bleibt im Papierkorb."""
    def ablegen(self, d: date, kommen: str, gehen: str) -> int:
        """Speichert den Tag, leert ihn und gibt die Nummer des Papierkorb-Eintrags zurück."""
        routen_zeiten.tag_mit_rueckgaengig(self.db, eintrag(d, kommen, gehen))
        routen_zeiten.tag_mit_rueckgaengig(self.db, {"datum": d.isoformat()})
        return next(e["id"] for e in papierkorb.liste(self.db) if e["datum"] == d.isoformat())

    def setUp(self):
        """Datenbank mit Uhr des Papierkorbs auf TAG 12:00 (Ortszeit)."""
        self.db = frisch()
        self.db.uhr = lambda: mit_versatz(12)

    def test_gleiche_meldung_wie_speichern_400_und_eintrag_bleibt(self):
        nr = self.ablegen(TAG, "08:00", "10:00")
        self.db.stempel_setzen("ho", wand(9))
        with self.assertRaises(papierkorb.PapierkorbFehler) as f:
            papierkorb.wiederherstellen(self.db, nr, mit_versatz(12))
        self.assertEqual((f.exception.status, str(f.exception)), (400, meldung_beim_speichern(self.db, eintrag(TAG, "08:00", "10:00"), wand(12))))
        self.assertIsNone(tag_von(self.db))
        self.assertIn(nr, [e["id"] for e in papierkorb.liste(self.db)])

    def test_beruehren_geht(self):
        nr = self.ablegen(TAG, "08:00", "09:00")
        self.db.stempel_setzen("ho", wand(9))
        self.assertTrue(papierkorb.wiederherstellen(self.db, nr, mit_versatz(12))["ok"])

    def test_ohne_uhr_geht(self):
        nr = self.ablegen(TAG, "08:00", "10:00")
        self.assertTrue(papierkorb.wiederherstellen(self.db, nr, mit_versatz(12))["ok"])

    def test_vortag_ueber_mitternacht(self):
        """Ein abgelegter Vortag bis 24:45 (Regel „über Mitternacht“ an) schneidet eine Uhr seit 00:15."""
        konfig.setzen({konfig.MITTERNACHT_REGEL: True})
        self.addCleanup(konfig.zuruecksetzen)
        vortag = TAG - timedelta(days=1)
        nr = self.ablegen(vortag, "22:00", "24:45")
        self.db.stempel_setzen("ho", wand(0, 15))
        with self.assertRaises(papierkorb.PapierkorbFehler) as f:
            papierkorb.wiederherstellen(self.db, nr, mit_versatz(1))
        self.assertEqual(f.exception.status, 400)
        self.assertIsNone(tag_von(self.db, vortag))

    def test_nach_dem_gehen_geht_es_wieder(self):
        """Die Eingabe bleibt: Ist die Uhr gestoppt, lässt sich derselbe Eintrag zurückholen."""
        nr = self.ablegen(TAG, "08:00", "10:00")
        self.db.stempel_setzen("ho", wand(9))
        with self.assertRaises(papierkorb.PapierkorbFehler):
            papierkorb.wiederherstellen(self.db, nr, mit_versatz(12))
        self.db.stempel_loeschen()
        self.assertTrue(papierkorb.wiederherstellen(self.db, nr, mit_versatz(12))["ok"])
        self.assertEqual(tag_von(self.db).kommen, 8 * 60)


# ---------------------------------------------------------------- ablehnen: Rückgängig

class RueckgaengigWieSpeichern(unittest.TestCase):
    """Rückgängig lehnt ab wie „Tag speichern“ (gleiche Meldung, 400) und die Kennung bleibt nutzbar."""
    def setUp(self):
        """Frische Datenbank."""
        self.db = frisch()

    def kennung(self, r: dict) -> str:
        """Kennung des Rückgängig, gültig bis kurz nach dem erfundenen Jetzt (12:00)."""
        self.db._rueckgaengig["bis"] = mit_versatz(12, 1)
        return r["rueckgaengig"]["id"]

    def gekuerzt(self) -> str:
        """Tag 08:00–10:00 speichern, dann auf 08:00–09:00 kürzen; Kennung des Rückgängig (zurück auf 08:00–10:00)."""
        routen_zeiten.tag_mit_rueckgaengig(self.db, eintrag(TAG, "08:00", "10:00"))
        return self.kennung(routen_zeiten.tag_mit_rueckgaengig(self.db, eintrag(TAG, "08:00", "09:00")))

    def test_gleiche_meldung_wie_speichern(self):
        kennung = self.gekuerzt()
        self.db.stempel_setzen("ho", wand(9))
        with self.assertRaises(rueckgaengig.RueckgaengigFehler) as f:
            rueckgaengig.anwenden(self.db, kennung, mit_versatz(12))
        self.assertEqual(str(f.exception), meldung_beim_speichern(self.db, eintrag(TAG, "08:00", "10:00"), wand(12)))
        self.assertEqual(tag_von(self.db).gehen, 9 * 60)

    def test_status_409_wie_jeder_konflikt_beim_rueckgaengig(self):
        """Plan A1 verlangt Ablehnen mit derselben Meldung, keinen Status; Rückgängig meldet jeden Konflikt mit dem Stand als 409 (wie test_restapp_2911)."""
        kennung = self.gekuerzt()
        self.db.stempel_setzen("ho", wand(9))
        with self.assertRaises(rueckgaengig.RueckgaengigFehler) as f:
            rueckgaengig.anwenden(self.db, kennung, mit_versatz(12))
        self.assertEqual(f.exception.status, 409)

    def test_kennung_bleibt_nach_der_ablehnung(self):
        kennung = self.gekuerzt()
        self.db.stempel_setzen("ho", wand(9))
        with self.assertRaises(rueckgaengig.RueckgaengigFehler):
            rueckgaengig.anwenden(self.db, kennung, mit_versatz(12))
        self.db.stempel_loeschen()
        self.assertTrue(rueckgaengig.anwenden(self.db, kennung, mit_versatz(12))["ok"])
        self.assertEqual(tag_von(self.db).gehen, 10 * 60)

    def test_beruehren_geht(self):
        kennung = self.gekuerzt()
        self.db.stempel_setzen("ho", wand(10))
        self.assertTrue(rueckgaengig.anwenden(self.db, kennung, mit_versatz(12))["ok"])

    def test_ohne_uhr_geht(self):
        self.assertTrue(rueckgaengig.anwenden(self.db, self.gekuerzt(), mit_versatz(12))["ok"])

    def test_uhr_in_der_luecke_zwischen_eintraegen_geht(self):
        """Wie beim Speichern zählen die Einträge, nicht Kommen bis Gehen: Die Uhr seit 09:30 liegt in der Lücke 09:00–11:00 des Stands davor."""
        bloecke = [{"art": "ho", "kommen": "08:00", "gehen": "09:00", "pause": ""},
                   {"art": "ho", "kommen": "11:00", "gehen": "12:00", "pause": ""}]
        routen_zeiten.tag_mit_rueckgaengig(self.db, {"datum": TAG.isoformat(), "art": "", "eintraege": bloecke})
        kennung = self.kennung(routen_zeiten.tag_mit_rueckgaengig(self.db, eintrag(TAG, "08:00", "09:00")))
        self.db.stempel_setzen("ho", wand(9, 30))
        self.db._rueckgaengig["bis"] = mit_versatz(10, 31)
        try:
            self.assertTrue(rueckgaengig.anwenden(self.db, kennung, mit_versatz(10, 30))["ok"])
        except rueckgaengig.RueckgaengigFehler as e:
            self.fail(f"Rückgängig lehnt ab, obwohl kein Eintrag die Uhr schneidet: {e}")


# ---------------------------------------------------------------- übernehmen und melden: Synchronisieren

class SyncMeldetUeberschneidung(unittest.TestCase):
    """Ein anderes Gerät bucht Zeit, die hier in der laufenden Uhr liegt: Das Synchronisieren übernimmt den Tag, „Daten prüfen“ und „Zu tun“
    melden ihn. Die Uhr startet zwei Tage vor heute (Daten prüfen rechnet bis jetzt)."""
    def holen(self, d: date, kommen: str, gehen: str, uhr: datetime = None):
        """Gerät B mit laufender Uhr seit „uhr“ holt den Tag d (kommen–gehen) von Gerät A; gibt B zurück."""
        a, b = frisch(geraet="a" * 16), frisch(geraet="b" * 16)
        mit_tag(a, d, kommen, gehen)
        if uhr:
            b.stempel_setzen("ho", uhr)
        sync.zusammenfuehren(b, sync.paket_lesen(sync.paket(a)))
        self.assertIsNotNone(tag_von(b, d), "der fremde Tag wird übernommen")
        return b

    def neue_funde(self, d: date, ueber: tuple, kontrolle: tuple, uhr: datetime) -> set:
        """Befunde, die nur die überschneidende Fassung hat (gegen die Kontrolle mit gleich langer, nur berührender Zeit)."""
        return funde(self.holen(d, *ueber, uhr=uhr)) - funde(self.holen(d, *kontrolle, uhr=uhr))

    def pruefe_ein_neuer_befund(self, neu: set, tage: set) -> None:
        """Genau ein neuer Befund, an einem der Tage, mit neuer Kennung."""
        self.assertEqual(len(neu), 1, neu)
        kennung, datum = next(iter(neu))
        self.assertIn(datum, {t.isoformat() for t in tage})
        self.assertNotIn(kennung, HEUTIGE_FUNDE)

    def test_befund_nach_dem_synchronisieren(self):
        vor = date.today() - timedelta(days=2)
        self.pruefe_ein_neuer_befund(self.neue_funde(vor, ("09:00", "11:00"), ("08:00", "10:00"), wand(10, 0, vor)), {vor})

    def test_befund_in_der_liste_von_daten_pruefen(self):
        vor = date.today() - timedelta(days=2)
        b = self.holen(vor, "09:00", "11:00", wand(10, 0, vor))
        sichtbar = [f for f in eintraege_pruefen.pruefen(b)["funde"] if f["datum"] == vor.isoformat()]
        self.assertTrue(sichtbar, "Daten prüfen zeigt den Tag")
        self.assertIn(vor.isoformat(), sichtbar[0]["ziel"])
        self.assertNotIn("<", sichtbar[0]["text"])

    def test_zu_tun_meldet_den_tag(self):
        vor = date.today() - timedelta(days=2)
        ueber = self.holen(vor, "09:00", "11:00", wand(10, 0, vor))
        kontrolle = self.holen(vor, "08:00", "10:00", wand(10, 0, vor))
        self.assertTrue(zutun_kennungen(ueber) - zutun_kennungen(kontrolle), "Zu tun meldet die Überschneidung")

    def test_ohne_laufende_uhr_kein_befund(self):
        self.assertEqual(funde(self.holen(WERKTAG, "09:00", "11:00")), set())

    def test_beruehren_kein_befund(self):
        self.assertEqual(funde(self.holen(WERKTAG, "08:00", "10:00", wand(10, 0, WERKTAG))), set())

    def test_mitternacht_vortag_bis_nach_null_uhr(self):
        """Uhr seit 00:15; der Vortag kam mit Gehen 24:45."""
        tag = date.today() - timedelta(days=2)
        vortag = tag - timedelta(days=1)
        self.pruefe_ein_neuer_befund(self.neue_funde(vortag, ("22:00", "24:45"), ("21:30", "24:15"), wand(0, 15, tag)), {vortag, tag})

    def test_schalttag(self):
        self.pruefe_ein_neuer_befund(self.neue_funde(date(2024, 2, 29), ("09:00", "11:00"), ("08:00", "10:00"), wand(10, 0, date(2024, 2, 29))),
                                     {date(2024, 2, 29)})

    def test_jahreswechsel(self):
        """Uhr seit Silvester 23:30; Neujahr 00:00–01:00 kam per Synchronisieren."""
        neujahr = date(2026, 1, 1)
        b = self.holen(neujahr, "00:00", "01:00", wand(23, 30, date(2025, 12, 31)))
        ohne = self.holen(neujahr, "00:00", "01:00")
        self.pruefe_ein_neuer_befund(funde(b) - funde(ohne), {neujahr})

    def test_feiertag_neben_dem_feiertags_hinweis(self):
        """Am 1. Weihnachtstag gibt es schon den Hinweis „Arbeitszeit am Feiertag“; die Überschneidung kommt dazu."""
        weihnachten = date(2025, 12, 25)
        self.pruefe_ein_neuer_befund(self.neue_funde(weihnachten, ("09:00", "11:00"), ("08:00", "10:00"), wand(10, 0, weihnachten)),
                                     {weihnachten})

    def test_konflikt_entscheiden_meldet_ebenso(self):
        """Ein Konflikt, zugunsten des fremden Tags entschieden, schreibt den Tag wie das Synchronisieren."""
        vor = date.today() - timedelta(days=2)
        a, b = frisch(geraet="a" * 16), frisch(geraet="b" * 16)
        mit_tag(a, vor, "09:00", "11:00")
        mit_tag(b, vor, "06:00", "07:00")
        b.stempel_setzen("ho", wand(10, 0, vor))
        vorher = funde(b)
        sync.zusammenfuehren(b, sync.paket_lesen(sync.paket(a)))
        konflikte = [(art, s) for art, s in b.konflikte() if art == "tag"]
        self.assertTrue(konflikte, "beide Geräte haben den Tag getrennt geändert")
        sync.entscheiden(b, "tag", konflikte[0][1], sync.DORT)
        self.assertEqual(tag_von(b, vor).kommen, 9 * 60)
        neu = {f for f in funde(b) - vorher if f[0] not in HEUTIGE_FUNDE}
        self.assertEqual({d for _, d in neu}, {vor.isoformat()})


# ---------------------------------------------------------------- übernehmen und melden: Wiederherstellen

class WiederherstellenMeldetUeberschneidung(unittest.TestCase):
    """Die laufende Uhr dieses Geräts und eine Sicherung mit einem Tag, der sie schneidet: Wiederherstellen übernimmt den Tag ohne Ablehnung.
    Danach darf die Zeit nicht unbemerkt doppelt zählen: Entweder ist die Uhr angehalten (heute: db._eingespielt_umstellen löscht sie), oder
    „Daten prüfen“ meldet den Tag (E5)."""
    def eingespielt(self, kommen: str, gehen: str):
        """Lokale Uhr seit 10:00 vor zwei Tagen; spielt eine Sicherung mit dem Tag kommen–gehen desselben Tages ein. -> (db, Tag)."""
        vor = date.today() - timedelta(days=2)
        quelle = frisch()
        mit_tag(quelle, vor, kommen, gehen)
        db = frisch()
        db.stempel_setzen("ho", wand(10, 0, vor))
        ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ordner, True)
        db.wiederherstellen(quelle.pfad, ordner)
        self.assertEqual(tag_von(db, vor).kommen, minuten(kommen), "der Tag kommt mit")
        return db, vor

    def test_tag_kommt_mit_und_zaehlt_nicht_unbemerkt_doppelt(self):
        ueber, vor = self.eingespielt("09:00", "11:00")
        kontrolle, _ = self.eingespielt("08:00", "10:00")
        neu = {(k, d) for k, d in funde(ueber) - funde(kontrolle) if k not in HEUTIGE_FUNDE}
        self.assertTrue(ueber.stempel_lesen() is None or {d for _, d in neu} == {vor.isoformat()},
                        "Uhr läuft weiter, aber kein Befund unter Daten prüfen")

    def test_laeuft_die_uhr_weiter_meldet_zu_tun(self):
        ueber, _ = self.eingespielt("09:00", "11:00")
        kontrolle, _ = self.eingespielt("08:00", "10:00")
        self.assertTrue(ueber.stempel_lesen() is None or zutun_kennungen(ueber) - zutun_kennungen(kontrolle))


# ---------------------------------------------------------------- über HTTP: Schutz, Meldung, Befund

class UeberHttp(unittest.TestCase):
    """Die Wege über den laufenden Server: nur JSON und eigene Seite, Antwort nur {"fehler": …} ohne Echo und ohne Interna; Wiederherstellen
    über die Route meldet den Tag unter „Daten prüfen“."""
    @classmethod
    def setUpClass(cls):
        """Server mit leerem Datenordner auf einem freien Anschluss im Hintergrund."""
        vorlage.server_klasse_starten(cls)

    @classmethod
    def tearDownClass(cls):
        """Hält den Server an, schließt ihn und räumt den Datenordner weg."""
        cls.httpd.shutdown()
        cls.httpd.server_close()
        shutil.rmtree(cls.ordner, True)

    def setUp(self):
        """Tag vor zwei Tagen, ohne laufende Uhr danach."""
        self.vor = date.today() - timedelta(days=2)
        self.addCleanup(self.db.stempel_loeschen)

    def roh(self, methode: str, pfad: str, daten=None, kopf: dict = None) -> tuple:
        """Anfrage (ab Werk mit JSON-Kopf) -> (Status, roher Inhalt)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        try:
            c.request(methode, pfad, body=json.dumps(daten).encode() if daten is not None else None,
                      headers=kopf if kopf is not None else {"Content-Type": "application/json"})
            r = c.getresponse()
            return r.status, r.read()
        finally:
            c.close()

    def js(self, methode: str, pfad: str, daten=None, kopf: dict = None) -> tuple:
        """Wie roh, Inhalt als JSON gelesen."""
        s, b = self.roh(methode, pfad, daten, kopf)
        return s, json.loads(b)

    def uhr_um_zehn(self) -> None:
        """Startet die Uhr am Tag vor zwei Tagen um 10:00."""
        self.db.stempel_setzen("ho", wand(10, 0, self.vor))

    def test_schreibwege_nur_mit_json_und_von_der_eigenen_seite(self):
        frei = self.vor - timedelta(days=5)                       # ein Tag, den kein anderer Test der Klasse schreibt
        wege = {"/api/tage": {"tage": [eintrag(frei, "09:00", "11:00")]}, "/api/papierkorb/wiederherstellen": {"id": 1},
                "/api/rueckgaengig": {"id": "0" * 16},
                "/api/sicherung/wiederherstellen": {"bestaetigt": True, "daten": base64.b64encode(b"x").decode()}}
        for pfad, daten in wege.items():
            for kopf in ({"Content-Type": "text/plain"}, {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"},
                         {"Content-Type": "application/json", "Origin": "https://boese.example"}):
                with self.subTest(pfad=pfad, kopf=kopf):
                    self.assertIn(self.roh("POST", pfad, daten, kopf)[0], (403, 415))
        self.assertFalse(any(t.datum == frei for t in self.db.tage(frei.year)))

    def test_import_meldung_ohne_echo_und_ohne_interna(self):
        self.uhr_um_zehn()
        tag = {**eintrag(self.vor, "09:00", "11:00"), "notiz": MARKE}
        s, b = self.roh("POST", "/api/tage", {"tage": [tag]})
        self.assertEqual(s, 400)
        self.assertNotIn(b"marke-0812", b)
        self.assertNotIn(b"Traceback", b)
        meldung = stempel.LAUFENDE_UHR.format(von="09:00", bis="11:00", beginn="10:00")
        self.assertEqual(json.loads(b)["abgelehnt"], [{"nr": 0, "datum": self.vor.isoformat(), "grund": meldung}])

    def test_import_grenzen_ohne_absturz(self):
        self.uhr_um_zehn()
        for falsch in ({"tage": "x"}, {"tage": [1]}, {"tage": [{**eintrag(self.vor, "09:00", "11:00"), "datum": "2201-01-01"}]},
                       {"tage": [{**eintrag(self.vor, "09:00", "11:00"), "datum": "1969-12-31"}]}):
            with self.subTest(falsch=falsch):
                s, d = self.js("POST", "/api/tage", falsch)
                self.assertEqual(s, 400)
                self.assertIn("fehler", d)

    def test_rueckgaengig_meldung_wie_speichern(self):
        """Plan A1: Rückgängig lehnt mit genau der Meldung von „Tag speichern“ ab (Status 409 wie jeder Konflikt beim Rückgängig)."""
        self.assertEqual(self.js("PUT", "/api/tag", eintrag(self.vor, "09:00", "11:00"))[0], 200)
        s, r = self.js("PUT", "/api/tag", eintrag(self.vor, "09:00", "10:00"))
        self.assertEqual(s, 200)
        self.uhr_um_zehn()
        meldung = stempel.LAUFENDE_UHR.format(von="09:00", bis="11:00", beginn="10:00")
        self.assertEqual(self.js("POST", "/api/rueckgaengig", {"id": r["rueckgaengig"]["id"]}), (409, {"fehler": meldung}))
        self.assertEqual(tag_von(self.db, self.vor).gehen, 10 * 60)

    def test_wiederherstellen_ueber_die_route_uebernimmt_den_tag(self):
        """Lokale Uhr seit 10:00, Sicherung mit 09:00–11:00: 200, der Tag kommt mit; läuft die Uhr weiter, nennt GET /api/pruefen den Tag."""
        quelle = frisch()
        mit_tag(quelle, self.vor, "09:00", "11:00")
        daten = base64.b64encode(quelle.sicherung_bytes()).decode()
        self.uhr_um_zehn()
        s, r = self.js("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "daten": daten})
        self.assertEqual(s, 200, r)
        self.assertEqual(tag_von(self.db, self.vor).kommen, 9 * 60)
        if self.db.stempel_lesen() is not None:
            p = self.js("GET", "/api/pruefen")[1]
            self.assertTrue([f for f in p["funde"] if f["datum"] == self.vor.isoformat() and f["id"] not in HEUTIGE_FUNDE], p["funde"])


if __name__ == "__main__":
    unittest.main()
