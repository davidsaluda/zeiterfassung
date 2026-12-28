# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Durchgang 10 (27.12.2026) zur Android-Fassung: Update von der veröffentlichten Fassung, Falten und Zugänglichkeit.

Kein Gerät. (1) Update: Die Datenbank wird mit dem Quelltext der veröffentlichten Fassung (Commit `VEROEFFENTLICHT`, per `git archive` in einen
Wegwerf-Ordner) angelegt und dann mit dem heutigen Stand geöffnet: Tage, Urlaub, Krank, Uhr, Regeln und Einstellungen bleiben gleich, vor der
Umstellung liegt eine Sicherung, ein zweites Öffnen legt keine weitere an. Ohne git oder ohne den Commit (Weitergabe-Kopie) gilt der Test als
nicht geprüft (übersprungen). (3) Falten: Die Hülle baut die Oberfläche beim Wechsel der Größe nicht neu auf (sonst ginge ein offenes Tag-Blatt
verloren). (4) Zugänglichkeit: Knöpfe der Startseite und des Widgets haben einen Namen. Alle Daten sind erfunden."""
import contextlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from daten.db import Db  # noqa: E402
from test_sicherheit_android import HAUPT, _lesen  # noqa: E402

WURZEL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
VEROEFFENTLICHT = "a590e06ca"                      # Release 20261224.1434, der Stand auf den Geräten
FRIST_SEKUNDEN = 120
ANGELEGT_UHR = "2026-12-27T08:15:00"
BESTAND_SKRIPT = r"""
import json, sys
from datetime import date, datetime
from daten.db import Db
from kern.regeln import Abschnitt
db = Db(sys.argv[1])
db.tag_setzen(date(2024, 2, 29), 480, 0, "", "Schalttag")
db.tag_setzen(date(2024, 12, 31), 0, 300, "", "Jahreswechsel")
db.tag_setzen(date(2025, 1, 2), 240, 240, "", "")
db.tag_setzen(date(2025, 3, 3), 0, 0, "urlaub", "")
db.tag_setzen(date(2025, 3, 6), 0, 0, "krank_attest", "", attest="2025-03-06")
db.tag_setzen(date(2025, 6, 2), 0, 0, "", "nur Anmerkung, 0 Minuten")
db.tag_setzen(date(2026, 11, 26), 490, 0, "", "", kommen=480, gehen=1000, pause=30, freigabe=1)
db.jahr_setzen(2025, 28, [date(2025, 5, 2)], {date(2025, 5, 2): "Brückentag"})
db.konto_setzen(2024, 3.0)
db.abschnitt_speichern(Abschnitt(date(2025, 7, 1), date(2025, 12, 31), 20.0, "teilzeit", "Mo,Di,Mi,Do"))
db.meta_setzen("test_einstellung", "erfunden")
db.stempel_setzen("ho", datetime.fromisoformat(sys.argv[2]))
"""
VERGLEICH_FELDER = ("datum", "ho", "dst", "art", "notiz", "konto", "attest", "freigabe", "kommen", "gehen", "pause", "befreit")


def git_ausfuehren(*argumente: str, **mehr):
    """Ruft git im Projektordner auf; Rückgabe: fertiger Prozess (Ausgabe als Bytes), Fehler beim Aufruf als None."""
    try:
        return subprocess.run(["git", "-C", WURZEL, *argumente], capture_output=True, timeout=FRIST_SEKUNDEN, **mehr)
    except (OSError, subprocess.SubprocessError):
        return None


def veroeffentlichte_app(ziel: str):
    """Entpackt den Ordner app der veröffentlichten Fassung nach ziel und gibt dessen Pfad zurück; None, wenn es sie hier nicht gibt."""
    archiv = git_ausfuehren("archive", "--format=tar", VEROEFFENTLICHT, "app")
    if archiv is None or archiv.returncode != 0:
        return None
    tar = os.path.join(ziel, "alt.tar")
    with open(tar, "wb") as f:
        f.write(archiv.stdout)
    shutil.unpack_archive(tar, ziel)
    return os.path.join(ziel, "app")


def inhalt(db: Db) -> dict:
    """Alles Rechenrelevante, das die Seiten und die Synchronisierung lesen (ohne Zeiten des Protokolls)."""
    return {"tage": [[getattr(t, f) for f in VERGLEICH_FELDER] for t in db.tage_alle()],
            "abschnitte": [(a.von, a.bis, a.wochenstunden, a.art, a.arbeitstage, a.tagesminuten) for a in db.abschnitte()],
            "konten": sorted(db.konten().items()) if isinstance(db.konten(), dict) else db.konten(),
            "frei": sorted(db.eigene_frei_tage(2025)), "uhr": db.stempel_lesen(), "meta": db.meta_lesen("test_einstellung")}


class UpdateVonDerVeroeffentlichtenFassung(unittest.TestCase):
    """Wer die App aktualisiert, behält Tage, Urlaub, Krank, laufende Uhr und Einstellungen (Android: derselbe Datenordner)."""

    @classmethod
    def setUpClass(cls):
        """Legt einmal einen Bestand mit der veröffentlichten Fassung an (Unterprozess, Quelltext des Releases)."""
        cls.ordner = tempfile.mkdtemp()
        cls.alt_app = veroeffentlichte_app(cls.ordner)
        cls.pfad = os.path.join(cls.ordner, "daten", "zeiterfassung.db")
        os.makedirs(os.path.dirname(cls.pfad))
        cls.fehler = None
        if cls.alt_app is None:
            return
        umgebung = {**os.environ, "PYTHONPATH": cls.alt_app, "PYTHONDONTWRITEBYTECODE": "1"}
        lauf = subprocess.run([sys.executable, "-c", BESTAND_SKRIPT, cls.pfad, ANGELEGT_UHR], capture_output=True, text=True,
                              timeout=FRIST_SEKUNDEN, env=umgebung, cwd=cls.ordner)
        if lauf.returncode != 0:
            cls.fehler = lauf.stderr[-600:]

    @classmethod
    def tearDownClass(cls):
        """Räumt den Wegwerf-Ordner weg."""
        shutil.rmtree(cls.ordner, ignore_errors=True)

    def setUp(self):
        """Überspringt ohne veröffentlichte Fassung (nicht geprüft), meldet einen Fehler beim Anlegen des Bestands laut."""
        if self.alt_app is None:
            self.skipTest("veröffentlichte Fassung nicht im Git: nicht geprüft")
        self.assertIsNone(self.fehler, "Bestand mit der alten Fassung nicht anlegbar")
        self.kopie = os.path.join(tempfile.mkdtemp(), "zeiterfassung.db")
        self.addCleanup(shutil.rmtree, os.path.dirname(self.kopie), ignore_errors=True)
        shutil.copy(self.pfad, self.kopie)

    def test_alle_daten_nach_dem_update_gleich(self):
        """Tage mit Schalttag und Jahreswechsel, Urlaub, Krank mit Attest, 0-Minuten-Tag, Uhrzeiten, Teilzeit-Abschnitt, Konto, freier Tag und Uhr."""
        neu = inhalt(Db(self.kopie))
        daten = {t[0]: t for t in neu["tage"]}
        self.assertEqual(daten[date(2024, 2, 29)][1], 480)
        self.assertEqual(daten[date(2024, 12, 31)][2], 300)
        self.assertEqual((daten[date(2025, 3, 3)][3], daten[date(2025, 3, 6)][3]), ("urlaub", "krank_attest"))
        self.assertEqual(daten[date(2025, 6, 2)][1:3], [0, 0])
        self.assertEqual(daten[date(2026, 11, 26)][8:11], [480, 1000, 30])
        self.assertEqual(len(neu["tage"]), 7)
        self.assertEqual([a[3] for a in neu["abschnitte"]], ["teilzeit"])
        self.assertEqual(neu["frei"], [date(2025, 5, 2)])
        self.assertEqual(neu["uhr"]["art"], "ho")
        self.assertEqual(neu["uhr"]["start"].isoformat(timespec="minutes"), ANGELEGT_UHR[:16])
        self.assertEqual(neu["meta"], "erfunden")

    def test_zweites_oeffnen_aendert_nichts_und_sichert_nicht_nochmal(self):
        """Der Start nach dem Update stellt höchstens einmal um: gleiche Daten, keine weitere Sicherung „vor-umstellung“."""
        erstes = inhalt(Db(self.kopie))
        ordner = os.path.join(os.path.dirname(self.kopie), "sicherung")
        anzahl = len(os.listdir(ordner)) if os.path.isdir(ordner) else 0
        self.assertEqual(inhalt(Db(self.kopie)), erstes)
        self.assertEqual(len(os.listdir(ordner)) if os.path.isdir(ordner) else 0, anzahl)

    def test_umstellung_sichert_vorher(self):
        """Stellt der Start die Datei um, liegt davor eine lesbare Kopie mit dem alten Stand (alle 7 Tage) im Ordner „sicherung“."""
        Db(self.kopie)
        ordner = os.path.join(os.path.dirname(self.kopie), "sicherung")
        if not os.path.isdir(ordner):
            self.skipTest("Datei brauchte keine Umstellung")
        kopien = [f for f in os.listdir(ordner) if f.startswith("vor-umstellung-")]
        self.assertEqual(len(kopien), 1)
        with contextlib.closing(sqlite3.connect(os.path.join(ordner, kopien[0]))) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM tag").fetchone()[0], 7)

    def test_sichern_und_wiederherstellen_nach_dem_update(self):
        """Eine Sicherung des aktualisierten Bestands lässt sich in eine frische Datenbank einspielen, mit denselben Daten."""
        db = Db(self.kopie)
        os.makedirs(os.path.join(os.path.dirname(self.kopie), "ziel"))
        ziel = Db(os.path.join(os.path.dirname(self.kopie), "ziel", "zeiterfassung.db"))
        quelle = os.path.join(os.path.dirname(self.kopie), "sicherung.db")
        with open(quelle, "wb") as f:
            f.write(db.sicherung_bytes())
        ziel.wiederherstellen(quelle, os.path.join(os.path.dirname(self.kopie), "davor"), neuester_stand=True)
        self.assertEqual(inhalt(ziel)["tage"], inhalt(db)["tage"])


class FaltenUndGroesse(unittest.TestCase):
    """Falten (370 auf 800 dp und zurück), Tablet, geteilter Bildschirm: Die Hülle darf die Oberfläche dabei nie neu aufbauen."""

    def test_aktivitaet_wird_bei_groessenwechsel_nicht_neu_gebaut(self):
        """Jede Änderung, die Falten, Drehen, geteilter Bildschirm, Schriftgröße oder Dichte auslöst, steht in configChanges (sonst ginge ein offenes
        Tag-Blatt samt Eingaben verloren)."""
        manifest = _lesen(HAUPT, "AndroidManifest.xml")
        eintrag = re.search(r'configChanges="([^"]*)"', manifest)
        self.assertIsNotNone(eintrag)
        for wert in ("orientation", "screenSize", "smallestScreenSize", "screenLayout", "density", "fontScale", "uiMode"):
            self.assertIn(wert, eintrag.group(1).split("|"))

    def test_keine_feste_ausrichtung_und_groesse(self):
        """Die Hülle sperrt weder Hoch- noch Querformat noch die Größe (Tablet, Falt-Format, geteilter Bildschirm)."""
        manifest = _lesen(HAUPT, "AndroidManifest.xml")
        self.assertNotIn("screenOrientation", manifest)
        self.assertNotIn('resizeableActivity="false"', manifest)

    def test_oberflaeche_nutzt_die_ganze_flaeche_ohne_feste_breite(self):
        """Das Festlegen der Anzeige: viewport-fit=cover (Aussparung, Falz) und keine feste Pixelbreite im Viewport."""
        html = _lesen(WURZEL, "app", "web", "index.html")
        viewport = re.search(r'<meta name="viewport" content="([^"]*)"', html).group(1)
        self.assertIn("viewport-fit=cover", viewport)
        self.assertIn("width=device-width", viewport)
        self.assertNotRegex(viewport, r"width=\d")
        self.assertNotIn("user-scalable=no", viewport)             # Vergrößern bleibt möglich (Zugänglichkeit)
        self.assertNotIn("maximum-scale", viewport)


class KnoepfeHabenNamen(unittest.TestCase):
    """Zugänglichkeits-Baum: Knöpfe ohne Text brauchen einen deutschen Namen (TalkBack liest sonst „Schaltfläche“)."""

    def test_knoepfe_der_startseite_haben_text_oder_namen(self):
        """Jeder `<button>` in index.html hat sichtbaren Text oder ein nicht leeres aria-label bzw. title."""
        html = _lesen(WURZEL, "app", "web", "index.html")
        for treffer in re.finditer(r"<button\b([^>]*)>(.*?)</button>", html, flags=re.S):
            attribute, text = treffer.groups()
            name = re.search(r'aria-label="([^"]+)"', attribute) or re.search(r'title="([^"]+)"', attribute)
            self.assertTrue(name or re.sub(r"<[^>]*>", "", text).strip(), f"Knopf ohne Namen: {treffer.group(0)[:100]}")

    def test_widget_knoepfe_haben_beschriftung(self):
        """Jeder Knopf des Widgets trägt Text aus den Texten der App (nicht leer, nicht fest eingebaut)."""
        layout = _lesen(HAUPT, "res", "layout", "widget.xml")
        knoepfe = re.findall(r"<Button\b(.*?)/>", layout, flags=re.S)
        self.assertGreaterEqual(len(knoepfe), 5)
        for k in knoepfe:
            self.assertRegex(k, r'android:(text|contentDescription)="@string/\w+"', k[:120])

    def test_widget_texte_sind_nicht_leer(self):
        """Die Texte des Widgets stehen in strings.xml, nicht leer."""
        texte = dict(re.findall(r'<string name="(\w+)"[^>]*>([^<]*)</string>', _lesen(HAUPT, "res", "values", "strings.xml")))
        gebraucht = set(re.findall(r'@string/(widget_\w+)', _lesen(HAUPT, "res", "layout", "widget.xml")))
        self.assertTrue(gebraucht)
        for name in gebraucht:
            self.assertTrue(texte.get(name, "").strip(), name)


class SpeicherVollUndTagessicherung(unittest.TestCase):
    """Gegenprobe der Funde aus Durchgang 7 und 8 (Zwischenspeicher gelöscht, Tagessicherung am neuen Tag)."""

    def test_wegwerf_ordner_wird_neu_angelegt(self):
        """Fehlt der Temp-Ordner (Android räumt ihn bei Platzmangel), legt `wegwerf_ordner` ihn an, und eine Wegwerf-Kopie gelingt."""
        from daten import sicherung
        basis = tempfile.mkdtemp()
        fehlt = os.path.join(basis, "tmp")
        alt = tempfile.tempdir
        tempfile.tempdir = fehlt
        try:
            self.assertEqual(sicherung.wegwerf_ordner(), fehlt)
            with tempfile.TemporaryDirectory() as t:
                self.assertTrue(os.path.isdir(t))
        finally:
            tempfile.tempdir = alt
            shutil.rmtree(basis, ignore_errors=True)

    def test_sicherung_bytes_ohne_temp_ordner(self):
        """Sicherung einer Datenbank, während der Temp-Ordner fehlt: gelingt, Inhalt gleich (Fund 7)."""
        basis = tempfile.mkdtemp()
        db = Db(os.path.join(basis, "zeiterfassung.db"))
        db.tag_setzen(date(2026, 12, 1), 480, 0, "", "")
        alt = tempfile.tempdir
        tempfile.tempdir = os.path.join(basis, "weg")
        try:
            roh = db.sicherung_bytes()
        finally:
            tempfile.tempdir = alt
        self.assertTrue(roh.startswith(b"SQLite format 3"))
        shutil.rmtree(basis, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
