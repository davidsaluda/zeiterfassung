# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Durchgang 10b (27.12.2026) zur Android-Fassung mit laufender Oberfläche.

Kein Gerät. (1) Update: Eine Uhr und eine alte Sicherung der veröffentlichten Fassung (Commit `VEROEFFENTLICHT`, per `git archive`) laufen mit
dem heutigen Rechenkern weiter. (3) Vorlesen: Knöpfe, die nur ein Zeichen zeigen, haben in der Oberfläche einen Namen, Blätter sind Dialoge,
Zeitangaben-Felder tragen einen Namen. (2) Tablet und Falten: Die Oberfläche setzt keine feste Mindestbreite. Alle Daten sind erfunden.
Ohne git oder ohne den Commit (Weitergabe-Kopie) gilt (1) als nicht geprüft (übersprungen)."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import date, datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from daten import stempel  # noqa: E402
from daten.db import Db  # noqa: E402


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


def git_ausfuehren(*argumente: str):
    """Ruft git im Projektordner auf; Rückgabe: fertiger Prozess (Ausgabe als Bytes), Fehler beim Aufruf als None."""
    try:
        return subprocess.run(["git", "-C", WURZEL, *argumente], capture_output=True, timeout=FRIST_SEKUNDEN)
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
            "konten": db.konten(),
            "frei": sorted(db.eigene_frei_tage(2025)), "uhr": db.stempel_lesen(), "meta": db.meta_lesen("test_einstellung")}


WEB = os.path.join(WURZEL, "app", "web")
GEHEN_UM = datetime(2026, 12, 27, 16, 0)
PAUSE_VON_HAND = 30
KOMMEN_MIN = 8 * 60 + 15                                              # ANGELEGT_UHR, 08:15
NETTO_MINUTEN = 16 * 60 - KOMMEN_MIN - PAUSE_VON_HAND                 # 08:15 bis 16:00 minus 30 Minuten
NUR_ZEICHEN_KNOPF = re.compile(r"<button\b([^>]*)>\s*([^<\s\w$][^<\w$]{0,3})</button>")
MIN_BREITE = re.compile(r"(?<!\()min-width:\s*(\d{4,}|[4-9]\d\d)px")        # feste Mindestbreite ab 400 px sperrt Handy und Falten


def web_dateien():
    """Alle JavaScript-, CSS- und HTML-Dateien der Oberfläche (auch die Themen-Ordner)."""
    for ordner, _, dateien in os.walk(WEB):
        for name in dateien:
            if name.endswith((".js", ".css", ".html")):
                yield os.path.join(ordner, name)


class UhrUndSicherungNachDemUpdate(unittest.TestCase):
    """Die Person aktualisiert bei laufender Uhr und hat noch Sicherungen der alten Fassung."""

    @classmethod
    def setUpClass(cls):
        """Legt mit der veröffentlichten Fassung einen Bestand samt laufender Uhr an (Unterprozess)."""
        cls.ordner = tempfile.mkdtemp()
        cls.alt_app = veroeffentlichte_app(cls.ordner)
        cls.pfad = os.path.join(cls.ordner, "daten", "zeiterfassung.db")
        os.makedirs(os.path.dirname(cls.pfad))
        cls.fehler = None
        if cls.alt_app:
            umgebung = {**os.environ, "PYTHONPATH": cls.alt_app, "PYTHONDONTWRITEBYTECODE": "1"}
            lauf = subprocess.run([sys.executable, "-c", BESTAND_SKRIPT, cls.pfad, ANGELEGT_UHR], capture_output=True, text=True,
                                  timeout=FRIST_SEKUNDEN, env=umgebung, cwd=cls.ordner)
            cls.fehler = lauf.stderr[-600:] if lauf.returncode else None

    @classmethod
    def tearDownClass(cls):
        """Räumt den Wegwerf-Ordner weg."""
        shutil.rmtree(cls.ordner, ignore_errors=True)

    def setUp(self):
        """Eigene Kopie je Test; ohne veröffentlichte Fassung nicht geprüft."""
        if self.alt_app is None:
            self.skipTest("veröffentlichte Fassung nicht im Git: nicht geprüft")
        self.assertIsNone(self.fehler, "Bestand mit der alten Fassung nicht anlegbar")
        self.kopie = os.path.join(tempfile.mkdtemp(), "zeiterfassung.db")
        self.addCleanup(shutil.rmtree, os.path.dirname(self.kopie), ignore_errors=True)
        shutil.copy(self.pfad, self.kopie)

    def test_uhr_der_alten_fassung_wird_mit_der_neuen_gebucht(self):
        """Gehen nach dem Update bucht die vor dem Update gestartete Uhr minutengenau (08:15 bis 16:00, 30 Minuten Pause von Hand)."""
        db = Db(self.kopie)
        stempel.stop(db, GEHEN_UM, pause_min=PAUSE_VON_HAND)
        tag = {t.datum: t for t in db.tage_alle()}[date(2026, 12, 27)]
        self.assertEqual(tag.ho + tag.dst, NETTO_MINUTEN)
        self.assertEqual((tag.kommen, tag.gehen, tag.pause), (KOMMEN_MIN, 16 * 60, PAUSE_VON_HAND))
        self.assertIsNone(db.stempel_lesen())

    def test_uhr_ohne_dauer_bucht_keine_zeit_und_loescht_sie_nicht_still(self):
        """Gehen in derselben Minute wie Kommen (0 Minuten) lässt weder eine negative Zeit noch einen Absturz zu; die Zahlen der anderen Tage bleiben."""
        db = Db(self.kopie)
        vorher = inhalt(db)["tage"]
        stempel.stop(db, datetime.fromisoformat(ANGELEGT_UHR), pause_min=0)
        for t in db.tage_alle():
            self.assertGreaterEqual(t.ho, 0)
            self.assertGreaterEqual(t.dst, 0)
        self.assertEqual([x for x in inhalt(db)["tage"] if x[0] != date(2026, 12, 27)], vorher)

    def test_alte_sicherungsdatei_laesst_sich_einspielen(self):
        """Eine Kopie der Datenbank der veröffentlichten Fassung (alte Sicherung) wird in die heutige App eingespielt: gleiche Tage, Abschnitt, freier Tag."""
        ziel_ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ziel_ordner, ignore_errors=True)
        ziel = Db(os.path.join(ziel_ordner, "zeiterfassung.db"))
        quelle = os.path.join(ziel_ordner, "alt.db")
        shutil.copy(self.pfad, quelle)
        ziel.wiederherstellen(quelle, os.path.join(ziel_ordner, "davor"), neuester_stand=True)
        erwartet = inhalt(Db(self.kopie))
        gelesen = inhalt(ziel)
        self.assertEqual(gelesen["tage"], erwartet["tage"])
        self.assertEqual(gelesen["frei"], erwartet["frei"])
        self.assertEqual(len(gelesen["abschnitte"]), 1)
        self.assertIsNone(ziel.stempel_lesen())                       # Wiederherstellen beendet die Uhr, ohne zu buchen (CLAUDE.md)


class VorlesenInDerOberflaeche(unittest.TestCase):
    """TalkBack und Vorlesen: Was nur ein Zeichen zeigt, braucht einen Namen; Blätter sind Dialoge."""

    def test_knoepfe_mit_nur_einem_zeichen_haben_einen_namen(self):
        """Jeder Knopf mit nur einem Symbol (‹ › ✕ ? ☰ + −) trägt aria-label oder title."""
        gefunden = 0
        for pfad in web_dateien():
            if not pfad.endswith((".js", ".html")):
                continue
            with open(pfad, encoding="utf-8") as f:
                text = f.read()
            for treffer in NUR_ZEICHEN_KNOPF.finditer(text):
                gefunden += 1
                self.assertRegex(treffer.group(1), r'(aria-label|title)="[^"]+', f"{os.path.basename(pfad)}: {treffer.group(0)[:90]}")
        self.assertGreater(gefunden, 10)

    def test_namen_der_knoepfe_sind_deutsch_und_nicht_leer(self):
        """aria-label-Werte ohne Platzhalter sind nicht leer und nennen keine englischen Standardwörter (Close, Back, Menu, Button)."""
        englisch = re.compile(r'aria-label="(Close|Back|Menu|Button|Next|Previous|Delete|Settings)"')
        for pfad in web_dateien():
            if not pfad.endswith((".js", ".html")):
                continue
            with open(pfad, encoding="utf-8") as f:
                text = f.read()
            self.assertNotRegex(text, r'<button\b[^>]*aria-label=""', os.path.basename(pfad))
            self.assertIsNone(englisch.search(text), os.path.basename(pfad))

    def test_blatt_ist_ein_dialog_mit_fokus(self):
        """Das Tag-Blatt ist role=dialog, aria-modal und fokussierbar (tabindex), damit der Vorleser beim Öffnen hineinspringt."""
        with open(os.path.join(WEB, "index.html"), encoding="utf-8") as f:
            html = f.read()
        blatt = re.search(r'<div class="inh" id="blatt-inh"([^>]*)>', html).group(1)
        for merkmal in ('role="dialog"', 'aria-modal="true"', 'tabindex="-1"'):
            self.assertIn(merkmal, blatt)

    def test_seitensprache_deutsch(self):
        """Die Seite sagt dem Vorleser, dass sie deutsch ist (sonst liest er mit der Systemstimme in falscher Sprache)."""
        with open(os.path.join(WEB, "index.html"), encoding="utf-8") as f:
            self.assertRegex(f.read(), r"<html[^>]*\blang=\"de\"")


class TabletUndFalten(unittest.TestCase):
    """Bei 800 dp Breite (Tablet quer, Falten) und 370 dp (Handy) darf keine feste Mindestbreite die Oberfläche abschneiden."""

    def test_keine_feste_mindestbreite_ab_400_pixel(self):
        """Weder CSS noch Stilangaben in JavaScript setzen min-width von 400 px oder mehr (Medienabfragen wie `(min-width: 900px)` zählen nicht)."""
        for pfad in web_dateien():
            with open(pfad, encoding="utf-8") as f:
                text = f.read()
            treffer = MIN_BREITE.search(re.sub(r"@media[^{]*\{", "", text))
            self.assertIsNone(treffer, f"{os.path.basename(pfad)}: {treffer and treffer.group(0)}")


CSS_GRUNDLAGE = os.path.join(WEB, "grundlage.css")


def seitenregeln():
    """Alle Regeln der Seitenleiste `body[data-design=web] #seite{…}` aus grundlage.css (nur die mit padding)."""
    with open(CSS_GRUNDLAGE, encoding="utf-8") as datei:
        text = datei.read()
    return [r for r in re.findall(r"body\[data-design=web\] #seite\{([^}]*)\}", text) if "padding" in r]


class SeitenleisteUnterStatusleiste(unittest.TestCase):
    """Fund am Gerät (Tablet quer, Design web): Die Seitenleiste hält oben den Abstand der Statusleiste, in der Normalhöhe wie in der niedrigen.
    Die Messung im Browser steht im Zustand `start/seitenleiste-statusleiste` der Design-Prüfung."""

    def test_jede_oberkante_kennt_den_rand_der_huelle(self):
        """Beide `#seite`-Regeln (Normalhöhe, min-width:700px) setzen den Rand oben mit `var(--sicher-oben)`."""
        regeln = seitenregeln()
        self.assertEqual(len(regeln), 2, "Normalhöhe und Höhen-Anpassung (min-width:700px) erwartet")
        for regel in regeln:
            oben = re.search(r"padding(?:-top)?:([^;]*)", regel).group(1)
            self.assertIn("var(--sicher-oben)", oben.split(" var(--leiste-innen)")[0], regel)


class TableisteBeiSchrift200(unittest.TestCase):
    """Fund am Gerät (Schrift 200 %, 411 dp): Die Tableiste passte nicht, „Abwesenheit“ ragte über den Rand. Die Messung im Browser steht im Zustand
    `start/tableiste-schrift-200` der Design-Prüfung; hier die Verdrahtung."""

    def test_zu_breite_tableiste_zeigt_nur_symbole_mit_namen_fuer_den_vorleser(self):
        """navPasst misst die Leiste, setzt `nur-symbole` und gibt jedem Link seinen Namen als aria-label; CSS blendet die Namen aus."""
        with open(os.path.join(WEB, "bausteine", "bereiche.js"), encoding="utf-8") as f:
            js = f.read()
        self.assertRegex(js, r"function navPasst\(\)[^}]*nav\.scrollWidth > nav\.clientWidth")
        self.assertRegex(js, r"function navVorlesername\(a\)[^}]*setAttribute\(\"aria-label\", bereichName")
        with open(CSS_GRUNDLAGE, encoding="utf-8") as f:
            css = f.read()
        self.assertRegex(css, r"#nav\.nur-symbole[^{]*\.nav-lang[^{]*\{display:none\}")

    def test_navpasst_laeuft_nach_navanpassen_und_bei_groessenaenderung(self):
        """Ohne Aufruf bliebe die Klasse stehen oder käme nie."""
        for datei, muster in (("grundlage.js", r"navBeschriften\(a\); \}\);\s*navPasst\(\);"), ("anlauf.js", r'addEventListener\("resize", navPasst\)')):
            with open(os.path.join(WEB, datei), encoding="utf-8") as f:
                self.assertRegex(f.read(), muster, datei)


    def test_schriftwechsel_zur_laufzeit_meldet_der_seite_eine_groessenaenderung(self):
        """Fund am Gerät: Bei laufender App ändert sich der Textzoom ohne `resize` (Fenster gleich groß), die Tableiste blieb bei 200 % ohne
        `nur-symbole` (scrollWidth 474 > clientWidth 384) und nach 1,0 bei nur Symbolen. Die Hülle schickt der Seite nach setTextZoom ein `resize`."""
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "mobil", "android", "app", "src", "main", "java", "de", "zeiterfassung", "app", "MainActivity.java"), encoding="utf-8") as f:
            java = f.read()
        self.assertRegex(java, r"setTextZoom\(Math\.round\(neu\.fontScale \* PROZENT\)\);\s*web\.evaluateJavascript\(\"dispatchEvent\(new Event\('resize'\)\)\", null\);")


if __name__ == "__main__":
    unittest.main()
