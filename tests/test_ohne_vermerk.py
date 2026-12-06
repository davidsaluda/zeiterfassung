# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Vermerk (Dienstreise, Fortbildung) und Vorlagen für Anmerkungen sind entfernt (Entscheidung 26.11.2026: „dafür gibt es die Anmerkungen“).
Alte Daten mit diesen Feldern (Datenbank, Sicherung, Synchronisierung mit Geräten alter Version, Papierkorb, Anfragen alter Oberflächen) gehen still durch:
kein Fehler, das alte Feld wird nicht gelesen, nicht gezeigt und nicht mehr geschrieben. Vorhandene Vermerke fallen weg, sie wandern nicht in die Anmerkung."""
import json
import os
import sqlite3
import tempfile
import unittest
from datetime import date, datetime, timezone

from daten import konfig, papierkorb, sync
from daten import db as dbmod
from kern import regeln
from routen import routen_zeiten
from tests.vorlage import frisch

TAG = date(2028, 2, 29)                      # Dienstag im Schaltjahr
ALT_TAG = {"ho": 480, "dst": 0, "art": "", "notiz": "Akte", "konto": 0, "attest": "", "freigabe": 0, "kommen": -1, "gehen": -1, "pause": 0,
           "vermerk": "dienstreise", "geprueft": 1}     # Tag eines Geräts alter Version (Format 5 bis 8)


def alte_spalten(pfad: str, vermerk: str, geprueft) -> None:
    """Macht die Datei zu einer alter Version: Spalten vermerk und geprueft (bis 26.11.2026) mit diesen Werten an allen Tagen."""
    with sqlite3.connect(pfad) as con:
        con.execute("ALTER TABLE tag ADD COLUMN vermerk TEXT NOT NULL DEFAULT ''")
        con.execute("ALTER TABLE tag ADD COLUMN geprueft INTEGER NOT NULL DEFAULT 0")
        con.execute("UPDATE tag SET vermerk=?, geprueft=?", (vermerk, geprueft))


def tag(db, d: date = TAG):
    """Der gespeicherte Tag d oder None."""
    return next((t for t in db.tage(d.year) if t.datum == d), None)


class DatenOhneVermerk(unittest.TestCase):
    """Prüft, dass Tage keinen Vermerk mehr haben und alte Daten und Sicherungen mit Vermerk lesbar bleiben."""
    def test_tag_hat_keinen_vermerk_mehr(self):
        self.assertNotIn("vermerk", dbmod.TAG_FELDER)
        self.assertNotIn("geprueft", dbmod.TAG_FELDER)
        self.assertFalse(hasattr(regeln.Tag(TAG), "vermerk"))
        self.assertFalse(hasattr(konfig, "VERMERKE"))

    def test_alte_spalte_mit_vermerk_wird_nicht_gelesen(self):
        # Datenbank einer alten Version: Spalte vermerk ist belegt. Der Tag liest sich ohne Vermerk; die Spalte darf bleiben.
        db = frisch()
        db.tag_setzen(TAG, 480, 0, "", "Akte")
        alte_spalten(db.pfad, "dienstreise", 1)
        db._geaendert()
        t = tag(db)
        self.assertEqual((t.ho, t.notiz), (480, "Akte"))           # nicht in die Anmerkung übernommen
        db.tag_setzen(TAG, 420, 0, "", "Akte")                     # Schreiben setzt die alte Spalte auf leer zurück
        with sqlite3.connect(db.pfad) as con:
            self.assertEqual(con.execute("SELECT vermerk, geprueft FROM tag").fetchone(), ("", 0))

    def test_sicherung_mit_vermerk_laesst_sich_wiederherstellen(self):
        # alte Sicherung mit Vermerk, auch mit einem Wert, den die alte Version nie geschrieben hätte: still ignoriert
        for vermerk, geprueft in (("fortbildung", 1), ("quatsch", 7)):
            with self.subTest(vermerk=vermerk):
                quelle = frisch()
                quelle.tag_setzen(TAG, 0, 420, "", "")
                alte_spalten(quelle.pfad, vermerk, geprueft)
                ziel = frisch()
                ziel.wiederherstellen(quelle.pfad, os.path.join(tempfile.mkdtemp(), "sicherung"))
                self.assertEqual(tag(ziel).dst, 420)


class SyncMitAltenGeraeten(unittest.TestCase):
    """Prüft die Synchronisierung mit alten Geräten, die noch einen Vermerk senden."""
    def test_alter_tag_mit_vermerk_wird_angenommen_ohne_vermerk(self):
        for vermerk, geprueft in (("dienstreise", 1), ("fortbildung", 0), ("", 0), ("unbekannt", 2)):
            with self.subTest(vermerk=vermerk):
                w = sync._wert_tag("2028-02-29", {**ALT_TAG, "vermerk": vermerk, "geprueft": geprueft})
                self.assertEqual(set(w), set(dbmod.TAG_FELDER))
                self.assertEqual((w["ho"], w["notiz"]), (480, "Akte"))

    def test_tag_ohne_vermerk_wird_angenommen(self):
        w = {k: v for k, v in ALT_TAG.items() if k not in ("vermerk", "geprueft")}
        self.assertEqual(sync._wert_tag("2028-02-29", w)["ho"], 480)

    def test_unbekannte_felder_bleiben_ein_fehler(self):
        with self.assertRaises(ValueError):
            sync._wert_tag("2028-02-29", {**ALT_TAG, "fremd": 1})

    def test_zusammenfuehren_mit_altem_geraet_ohne_dauerkonflikt(self):
        # Gerät „alt“ schickt einen Tag mit Vermerk: übernommen ohne Vermerk; ein zweiter Lauf mit derselben Datei ändert nichts mehr.
        db = frisch(geraet="neu0000000000001")
        roh = {"art": "tag", "schluessel": TAG.isoformat(), "wert": dict(ALT_TAG), "zeit": "2028-02-29T10:00:00+00:00", "geraet": "alt0000000000001",
               "fassung": {"alt0000000000001": 1}}
        fremd = dict([sync.satz_pruefen(roh)])
        sync.zusammenfuehren(db, fremd)
        self.assertEqual((tag(db).ho, tag(db).notiz), (480, "Akte"))
        self.assertNotIn("vermerk", db.saetze()[("tag", TAG.isoformat())]["wert"])
        r = sync.zusammenfuehren(db, dict([sync.satz_pruefen(roh)]))
        self.assertEqual(r["uebernommen"], 0)
        self.assertEqual(db.konflikte(), {})

    def test_offener_konflikt_mit_vermerk_laesst_sich_uebernehmen(self):
        db = frisch()
        db.saetze_schreiben({("tag", TAG.isoformat()): {"wert": dict(ALT_TAG), "zeit": "", "geraet": "", "fassung": {"alt0000000000001": 1}}})
        self.assertEqual(tag(db).ho, 480)


class AlteAnfragen(unittest.TestCase):
    """Eine Oberfläche alter Version schickt weiter vermerk und geprueft: kein Fehler, nichts davon gespeichert."""

    def test_put_tag_mit_vermerk_wird_still_ignoriert(self):
        db = frisch()
        for p in ({"vermerk": "dienstreise", "geprueft": 1}, {"vermerk": "x" * 5000, "geprueft": {"a": 1}}, {"vermerk": None}):
            with self.subTest(p=str(p)[:40]):
                routen_zeiten.tag_mit_rueckgaengig(db, {"datum": TAG.isoformat(), "ho": "8:00", **p})
                self.assertEqual(tag(db).ho, 480)

    def test_dienstreise_als_anmerkung_bleibt_stehen(self):
        # früher galt „Dienstreise“ neben dem Vermerk als überflüssige Anmerkung; ohne Vermerk ist sie die einzige Angabe
        db = frisch()
        routen_zeiten.tag_mit_rueckgaengig(db, {"datum": TAG.isoformat(), "ho": "8:00", "notiz": "Dienstreise", "vermerk": "dienstreise"})
        self.assertEqual(tag(db).notiz, "Dienstreise")


class PapierkorbAlterStand(unittest.TestCase):
    """Prüft, dass ein abgelegter Tag mit Vermerk im Papierkorb wiederherstellbar ist."""
    def test_abgelegter_tag_mit_vermerk_laesst_sich_wiederherstellen(self):
        # Papierkorb-Eintrag einer alten Version: vorher und nachher tragen noch vermerk und geprueft
        db = frisch()
        db.uhr = lambda: datetime(2028, 3, 1, 9, 0, tzinfo=timezone.utc)
        with db._c() as c:
            c.execute("INSERT INTO papierkorb (datum, zeit, vorher, nachher, eintraege) VALUES (?,?,?,?,?)",
                      (TAG.isoformat(), "2028-03-01T08:00:00+00:00", json.dumps(ALT_TAG), "null", "[]"))
        nr = papierkorb.liste(db)[0]["id"]
        self.assertEqual(papierkorb.wiederherstellen(db, nr), {"ok": True, "datum": TAG.isoformat()})
        self.assertEqual((tag(db).ho, tag(db).notiz), (480, "Akte"))


class OhneVorlagen(unittest.TestCase):
    """Regel notiz_vorlagen gibt es nicht mehr; gespeicherte Listen (Datenbank, Synchronisierung, Sicherung) stören nicht."""

    def setUp(self):
        """Setzt die Einstellungen auf den Werkszustand zurück, auch nach dem Test."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)

    def test_keine_regel_mehr(self):
        self.assertNotIn("notiz_vorlagen", konfig.STANDARD)
        for name in ("NOTIZ_VORLAGEN_MAX", "NOTIZ_VORLAGE_LAENGE", "NOTIZ_VORLAGEN_FEHLER", "_notiz_vorlagen"):
            self.assertFalse(hasattr(konfig, name), name)

    def test_gespeicherte_vorlagen_werden_still_uebersprungen(self):
        for liste in (["Dienstreise", "Arzt"], "kaputt", [1, 2], ["x" * 500]):
            with self.subTest(liste=liste):
                self.assertEqual(konfig.pruefen({"notiz_vorlagen": liste, "wochenstunden": 39}, gespeichert=True), {"wochenstunden": 39.0})

    def test_eingabe_einer_alten_oberflaeche_still_uebersprungen(self):
        # PUT /konfig einer noch offenen Seite alter Version (oder eine Profil-Datei): kein 400, die übrigen Werte gelten
        for liste in (["Arzt"], "x" * 5000, [1]):
            with self.subTest(liste=str(liste)[:20]):
                self.assertEqual(konfig.pruefen({"notiz_vorlagen": liste, "wochenstunden": 39}), {"wochenstunden": 39.0})
        with self.assertRaises(konfig.KonfigFehler):
            konfig.pruefen({"unbekannt": 1})                                           # andere unbekannte Eingaben bleiben ein Fehler

    def test_datenbank_mit_vorlagen_laedt_die_uebrigen_regeln(self):
        db = frisch()
        db.meta_setzen("konfig", json.dumps({"wochenstunden": 30, "notiz_vorlagen": ["Schulung"]}))
        konfig.laden(db)
        self.assertEqual(konfig.CFG["wochenstunden"], 30.0)
        self.assertNotIn("notiz_vorlagen", konfig.CFG)
        konfig.speichern(db)
        self.assertIn("Schulung", db.meta_lesen("konfig"))                     # unverändert weitergereicht: Geräte alter Version behalten ihre Vorlagen



class OberflaecheOhne(unittest.TestCase):
    """Die Oberfläche (alle Skripte und Stile unter app/web) kennt weder Vermerk noch Vorlagen für Anmerkungen."""

    def test_keine_reste(self):
        web = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app", "web")
        funde = []
        for ordner, _, dateien in os.walk(web):
            for name in dateien:
                if name.endswith((".js", ".css", ".html")):
                    with open(os.path.join(ordner, name), encoding="utf-8") as f:
                        text = f.read()
                    funde += [f"{name}: {w}" for w in ("vermerk", "Vermerk", "VERMERK", "notiz_vorlagen", "notizVorlagen", "data-vorlage") if w in text]
        self.assertEqual(funde, [])

if __name__ == "__main__":
    unittest.main()
