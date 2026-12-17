# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Karte „Stand der Geräte“ (Entscheidung des Entwicklers 16.12.2026): je anderes Gerät, ob sein Stand mit diesem übereinstimmt, seit wann es
hinterherhinkt und ob es eine ältere App-Version benutzt. Ein Gerät legt nur bei geändertem Inhalt eine neue Datei ab; „hinkt“ heißt deshalb:
Dieses Gerät hält eine Änderung, die nach der letzten Datei des anderen entstand, und das seit mindestens einem Tag."""
import os
import shutil
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from unittest import mock

from daten import demo
from daten import sicherung
from daten import sync
import urheber
from tests.speicherziel import TestZiel  # noqa: E402
from tests import testhilfen

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_einheitlich_p1 import sync_html  # noqa: E402

JETZT = datetime(2026, 12, 16, 12, 0, 0)
VERSION = "20261216.0028"
PASSWORT = "gesundheit-probe-wort"


def geraet(name="abgleich-aaaaaaaaaaaaaaaa.zsich", erstellt="2026-12-10T08:00:00", app=VERSION, **mehr):
    """Ein Eintrag in der Form von sync.andere_geraete."""
    return {"name": name, "kurz": name[9:15], "erstellt": erstellt, "app": app, "eigener_name": "", "fassung": "android", "modell": "",
            "alt": False, "abgemeldet": False, "veraltet": False, **mehr}


def stand(liste, zeiten=(), uebersprungen=frozenset()):
    """Ruft sync.geraete_stand mit fester Uhr und fester eigener Version."""
    with mock.patch.object(urheber, "VERSION", VERSION):
        return sync.geraete_stand(liste, sorted(zeiten), uebersprungen, JETZT)


class StandJeGeraet(unittest.TestCase):
    """Prüft die Felder gleich, hinkt_seit und alte_version je Gerät."""

    def test_lange_ruhe_ueberall_ist_gleich(self):
        """14 Tage keine Änderung auf keinem Gerät: Die alte Datei ist kein Hinterherhinken."""
        g = stand([geraet(erstellt="2026-12-02T08:00:00")], zeiten=["2026-12-01T09:00:00"])[0]
        self.assertEqual((g["gleich"], g["hinkt_seit"], g["alte_version"]), (True, "", False))

    def test_eigene_aenderung_eben_noch_nicht_gelb(self):
        g = stand([geraet(erstellt="2026-12-13T08:00:00")], zeiten=["2026-12-16T11:00:00"])[0]
        self.assertEqual((g["gleich"], g["hinkt_seit"]), (False, ""))

    def test_hinkt_seit_der_ersten_verpassten_aenderung(self):
        zeiten = ["2026-12-01T09:00:00", "2026-12-14T10:00:00", "2026-12-15T07:00:00"]
        g = stand([geraet(erstellt="2026-12-10T08:00:00")], zeiten=zeiten)[0]
        self.assertEqual((g["gleich"], g["hinkt_seit"]), (False, "2026-12-14T10:00:00"))

    def test_genau_ein_tag_ist_gelb(self):
        g = stand([geraet(erstellt="2026-12-10T08:00:00")], zeiten=["2026-12-15T12:00:00"])[0]
        self.assertEqual(g["hinkt_seit"], "2026-12-15T12:00:00")

    def test_hinkt_ueber_den_jahreswechsel(self):
        with mock.patch.object(urheber, "VERSION", VERSION):
            g = sync.geraete_stand([geraet(erstellt="2026-12-30T08:00:00")], ["2026-12-31T23:59:00"], frozenset(), datetime(2027, 1, 2))[0]
        self.assertEqual(g["hinkt_seit"], "2026-12-31T23:59:00")

    def test_uebersprungene_saetze_sind_nicht_gleich_aber_kein_hinken(self):
        g = stand([geraet()], uebersprungen={"abgleich-aaaaaaaaaaaaaaaa.zsich"})[0]
        self.assertEqual((g["gleich"], g["hinkt_seit"]), (False, ""))

    def test_nie_gelesen_ist_unbekannt(self):
        g = stand([geraet(erstellt="", app="")], zeiten=["2026-12-01T09:00:00"])[0]
        self.assertEqual((g["gleich"], g["hinkt_seit"], g["alte_version"]), (None, "", False))

    def test_aeltere_app_version(self):
        self.assertTrue(stand([geraet(app="20261201.1200")])[0]["alte_version"])
        self.assertFalse(stand([geraet(app="20261217.0900")])[0]["alte_version"])
        self.assertTrue(stand([geraet(app="", alt=True)])[0]["alte_version"])   # Datei ohne Angaben: App vor dem 01.12.2026

    def test_pruefversion_vergleicht_nicht(self):
        """Ohne echte eigene Version (Prüfversion außerhalb der Form) ist kein anderes Gerät „älter“."""
        with mock.patch.object(urheber, "VERSION", urheber.PRUEFVERSION):
            g = sync.geraete_stand([geraet(app="20261201.1200")], [], frozenset(), JETZT)[0]
        self.assertFalse(g["alte_version"])

    def test_abgemeldet_zaehlt_nicht(self):
        g = stand([geraet(erstellt="2026-12-01T08:00:00", abgemeldet=True)], zeiten=["2026-12-05T09:00:00"])[0]
        self.assertEqual((g["gleich"], g["hinkt_seit"]), (None, ""))

    def test_kein_anderes_geraet(self):
        self.assertEqual(stand([]), [])

    def test_demo_geraete_tragen_die_felder(self):
        import random
        for g in demo.beispiel_geraete(random.Random(1), "desktop", JETZT.date()):
            self.assertEqual((g["gleich"], g["hinkt_seit"], g["alte_version"]), (True, "", False))


class StandUeberDenSync(unittest.TestCase):
    """Zwei echte Geräte an einem Ziel: Der Stand der Sync-Antwort trägt die neuen Felder."""

    def setUp(self):
        """Legt zwei Geräte an einem gemeinsamen Ziel im Speicher an."""
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.ziel = TestZiel("lokal")
        self.a, self.ordner_a = testhilfen.geraet_anlegen(self.t.name, "a", PASSWORT, "zeiterfassung.db")
        self.b, self.ordner_b = testhilfen.geraet_anlegen(self.t.name, "b", PASSWORT, "zeiterfassung.db")

    def lauf(self, db, ordner, ortszeit):
        """Ein Sync mit Uhr der Datenbank und Zeit der Datei zur selben Ortszeit (die Datenbank stempelt in Weltzeit, die Datei in Ortszeit)."""
        db.uhr = lambda: ortszeit.astimezone(timezone.utc)
        return sync.synchronisieren(db, ordner, self.ziel, PASSWORT, jetzt=ortszeit)

    def a_bei_b(self, jetzt):
        """Gerät a aus Sicht von b zur Ortszeit jetzt."""
        b = sicherung.geraet_lesen(self.ordner_b)
        return sync.geraete_stand(sync.andere_geraete(b), self.b.stand_zeiten(), set(), jetzt)[0]

    def test_aenderung_auf_b_dann_gleich_nach_dem_sync_von_a(self):
        t0 = datetime(2026, 12, 14, 9, 0, 0)
        self.lauf(self.a, self.ordner_a, t0)
        self.lauf(self.b, self.ordner_b, t0 + timedelta(minutes=5))
        self.b.uhr = lambda: (t0 + timedelta(minutes=30)).astimezone(timezone.utc)      # b ändert eine halbe Stunde nach der Datei von a
        self.b.tag_setzen(date(2026, 12, 14), 240, 0, "", "")
        self.lauf(self.b, self.ordner_b, t0 + timedelta(minutes=31))
        g = self.a_bei_b(t0 + timedelta(hours=1))
        self.assertEqual((g["gleich"], g["hinkt_seit"]), (False, ""))
        self.assertEqual(self.a_bei_b(t0 + timedelta(days=2))["hinkt_seit"], "2026-12-14T09:30:00")   # Ortszeit, nicht Weltzeit
        self.lauf(self.a, self.ordner_a, t0 + timedelta(hours=2))                        # a übernimmt und legt neu ab
        self.lauf(self.b, self.ordner_b, t0 + timedelta(hours=3))
        g = self.a_bei_b(t0 + timedelta(days=2))
        self.assertEqual((g["gleich"], g["hinkt_seit"], g["alte_version"]), (True, "", False))


MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")


def satz(liste) -> str:
    """Abschnitt „Stand der Geräte“ der Seite Synchronisieren (Windows-App, eingerichtet) für diese anderen Geräte; "" ohne Abschnitt."""
    h = sync_html({"plattform": "desktop", "andere_geraete": [{**g, "app": ""} for g in liste]})   # versionText (grundlage.js) fehlt in den Stubs
    if 'id="sync-gesundheit"' not in h:
        return ""
    s = h[h.index('id="sync-gesundheit"'):]
    return s[:s.index("</div>")]


@MIT_NODE
class KarteStandDerGeraete(unittest.TestCase):
    """Der Satz oben: grün „Alle Geräte auf demselben Stand“, gelb „… hinkt seit … hinterher“ und „… benutzt eine ältere App-Version“."""

    def test_alle_gleich_gruen(self):
        h = satz([stand([geraet()])[0]])
        self.assertIn("Alle Geräte auf demselben Stand", h)
        self.assertIn("sync-ampel ok", h)

    def test_hinkt_gelb_mit_name_und_datum(self):
        g = {**geraet(eigener_name="Diensthandy"), "gleich": False, "hinkt_seit": "2026-12-14T10:00:00", "alte_version": False}
        h = satz([g])
        self.assertIn("Diensthandy hinkt seit 14.12.2026 hinterher", h)
        self.assertIn("sync-ampel alt", h)

    def test_alte_version_gelb(self):
        g = {**geraet(eigener_name="Tablet"), "gleich": True, "hinkt_seit": "", "alte_version": True}
        h = satz([g])
        self.assertIn("Tablet benutzt eine ältere App-Version", h)
        self.assertIn("sync-ampel alt", h)

    def test_unbekanntes_geraet_ist_nicht_gruen(self):
        """Ein gesperrtes, nie gelesenes Gerät neben einem gleichen: kein „Alle Geräte auf demselben Stand“."""
        unbekannt = {**geraet(name="abgleich-bbbbbbbbbbbbbbbb.zsich", erstellt=""), "gleich": None, "hinkt_seit": "", "alte_version": False}
        h = satz([stand([geraet()])[0], unbekannt])
        self.assertNotIn("Alle Geräte auf demselben Stand", h)
        self.assertNotIn("sync-ampel ok", h)

    def test_noch_nicht_gleich_ohne_gelb(self):
        g = {**geraet(), "gleich": False, "hinkt_seit": "", "alte_version": False}
        h = satz([g])
        self.assertIn("Noch nicht alle Geräte auf demselben Stand", h)
        self.assertNotIn("sync-ampel alt", h)

    def test_name_wird_maskiert(self):
        g = {**geraet(eigener_name="<img src=x onerror=alert(1)>"), "gleich": False, "hinkt_seit": "2026-12-14T10:00:00", "alte_version": True}
        h = satz([g])
        self.assertNotIn("<img", h)
        self.assertIn("&lt;img", h)

    def test_ohne_felder_oder_nur_abgemeldet_kein_abschnitt(self):
        self.assertEqual(satz([geraet()]), "")                                   # Kern ohne Stand der Geräte (ältere Antwort)
        self.assertEqual(satz([{**geraet(abgemeldet=True), "gleich": None, "hinkt_seit": "", "alte_version": False}]), "")


if __name__ == "__main__":
    unittest.main()
