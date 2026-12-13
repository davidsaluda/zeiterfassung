# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Selbst-Update Windows (Schnittstelle U „Windows-Tausch“): Zip-Prüfung, Entpacken, Tausch der Ordner, Rückweg ohne Lebenszeichen, Aufräumen.
Mit Attrappen statt echter exe und statt echter Prozesse; alle Werte erfunden."""
import base64
import hashlib
import io
import os
import shutil
import sqlite3
import stat
import subprocess
import tempfile
import unittest
import zipfile
from datetime import date
from unittest import mock

import desktop
from daten import sicherung, update
from tests.test_gegen_ze_update_windows_0812 import RFC_GEHEIM, ed_signieren   # nicht werkzeuge/bauen/signieren: läuft auch in der Weitergabe

NEU, ALT = "20261208.1200", "20261201.0000"


def zip_bytes(eintraege) -> bytes:
    """Zip aus (Name, Inhalt) oder ZipInfo-Einträgen."""
    puffer = io.BytesIO()
    with zipfile.ZipFile(puffer, "w") as z:
        for name, inhalt in eintraege:
            z.writestr(name, inhalt)
    return puffer.getvalue()


GUT = (("Zeiterfassung/Zeiterfassung.exe", "neu"), ("Zeiterfassung/_internal/a.txt", "a"))


class ZipPruefen(unittest.TestCase):
    """update.zip_pruefen lehnt jede gefährliche oder fremde Zip ab."""

    def pruefen(self, roh: bytes):
        """Schreibt roh in eine Datei und prüft sie."""
        with tempfile.TemporaryDirectory() as t:
            pfad = os.path.join(t, "p.zip")
            with open(pfad, "wb") as f:
                f.write(roh)
            update.zip_pruefen(pfad)

    def abgelehnt(self, roh: bytes):
        """Erwartet UpdateFehler("zip")."""
        with self.assertRaises(update.UpdateFehler) as f:
            self.pruefen(roh)
        self.assertEqual(f.exception.art, "zip")

    def test_gut(self):
        self.pruefen(zip_bytes(GUT))

    def test_gefaehrliche_namen(self):
        for name in ("Zeiterfassung/../x", "../x", "/Zeiterfassung/x", "C:/Zeiterfassung/x", "Zeiterfassung\\..\\x", "Anders/x"):
            with self.subTest(name=name):
                self.abgelehnt(zip_bytes(GUT + ((name, "x"),)))

    def test_symlink(self):
        info = zipfile.ZipInfo("Zeiterfassung/link")
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        self.abgelehnt(zip_bytes(GUT + ((info, "/etc/passwd"),)))

    def test_ohne_exe(self):
        self.abgelehnt(zip_bytes((("Zeiterfassung/_internal/a.txt", "a"),)))

    def test_zu_viele_und_zu_gross(self):
        with mock.patch.object(update, "MAX_EINTRAEGE", 1):
            self.abgelehnt(zip_bytes(GUT))
        with mock.patch.object(update, "MAX_ENTPACKT", 3):
            self.abgelehnt(zip_bytes(GUT))

    def test_keine_zip(self):
        self.abgelehnt(b"kein zip")


class Entpacken(unittest.TestCase):
    """update.entpacken: ohne Kopfordner, Ziel darf nicht existieren."""

    def test_entpacken(self):
        with tempfile.TemporaryDirectory() as t:
            quelle, ziel = os.path.join(t, "p.zip"), os.path.join(t, "App.neu")
            with open(quelle, "wb") as f:
                f.write(zip_bytes(GUT))
            update.entpacken(quelle, ziel)
            with open(os.path.join(ziel, "Zeiterfassung.exe"), encoding="utf-8") as f:
                self.assertEqual(f.read(), "neu")
            self.assertTrue(os.path.isfile(os.path.join(ziel, "_internal", "a.txt")))
            with self.assertRaises(FileExistsError):              # vorhandenes Ziel: Dateifehler (vorübergehend), nie überschrieben
                update.entpacken(quelle, ziel)


class Prozess:
    """Attrappe eines gestarteten Programms."""

    def __init__(self, befehl, umgebung):
        """Merkt Befehl und Umgebung."""
        self.befehl, self.umgebung, self.beendet = befehl, umgebung, False

    def poll(self):
        """Läuft noch, bis terminate."""
        return 0 if self.beendet else None

    def terminate(self):
        """Beenden."""
        self.beendet = True

    def wait(self, timeout=None):
        """Sofort zurück."""
        return 0


class Tausch(unittest.TestCase):
    """desktop.tauschen: <App> -> <App>.alt, <App>.neu -> <App>, neue Fassung starten, auf das Lebenszeichen warten; sonst Rückweg."""

    def setUp(self):
        """Alter App-Ordner und <App>.neu mit Attrappen, Version N+1."""
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.app, self.daten = os.path.join(t.name, "Zeiterfassung"), os.path.join(t.name, "daten")
        for ordner, inhalt in ((self.app, "alt"), (self.app + desktop.NEU, "neu")):
            os.makedirs(os.path.join(ordner, "_internal"))
            with open(os.path.join(ordner, desktop.EXE), "w", encoding="utf-8") as f:
                f.write(inhalt)
        os.makedirs(self.daten)
        sicherung.geraet_aendern(self.daten, update_bereit={"version": NEU})   # wie echt: Die alte Fassung startet den Tausch nur mit bereitem Paket
        self.gestartet = []
        version = mock.patch.object(update, "VERSION", NEU)
        version.start()
        self.addCleanup(version.stop)

    def starten(self, lebt: bool):
        """Attrappe für das Starten: die neue Fassung schreibt (lebt) ein Lebenszeichen."""
        def start(befehl, umgebung=None):
            """Merkt den Aufruf; die neue Fassung meldet sich, wenn lebt."""
            p = Prozess(befehl, umgebung)
            self.gestartet.append(p)
            if lebt:
                update.lebenszeichen(self.daten)
            return p
        return start

    def inhalt(self, ordner: str) -> str:
        """Inhalt der exe im Ordner."""
        with open(os.path.join(ordner, desktop.EXE), encoding="utf-8") as f:
            return f.read()

    def tauschen(self, lebt=True, warten=lambda pid, frist: True):
        """Tausch mit Attrappen, kurze Frist."""
        return desktop.tauschen(self.app, 4242, self.daten, quelle=self.app + desktop.NEU, warten=warten, starten=self.starten(lebt), frist=0.3)

    def test_erfolg(self):
        self.assertEqual(self.tauschen(), 0)
        self.assertEqual((self.inhalt(self.app), self.inhalt(self.app + desktop.ALT)), ("neu", "alt"))
        self.assertEqual(len(self.gestartet), 1)
        self.assertEqual(self.gestartet[0].befehl, [os.path.join(self.app, desktop.EXE)])
        self.assertEqual(self.gestartet[0].umgebung[desktop.UPDATE_TAUSCH], "1")

    def test_altes_alt_wird_ersetzt(self):
        os.makedirs(self.app + desktop.ALT)
        self.assertEqual(self.tauschen(), 0)
        self.assertEqual(self.inhalt(self.app + desktop.ALT), "alt")

    def test_rueckweg_ohne_lebenszeichen(self):
        sicherung.geraet_aendern(self.daten, update_bereit={"version": NEU})
        self.assertEqual(self.tauschen(lebt=False), 1)
        self.assertEqual((self.inhalt(self.app), self.inhalt(self.app + desktop.KAPUTT)), ("alt", "neu"))
        self.assertEqual(len(self.gestartet), 2)                      # neue Fassung, dann wieder die alte
        self.assertTrue(self.gestartet[0].beendet)
        self.assertNotIn(desktop.UPDATE_TAUSCH, self.gestartet[1].umgebung)
        g = sicherung.geraet_lesen(self.daten)
        self.assertEqual((g["update_fehler"], g["update_abgelehnt"], g["update_bereit"]), (update.FEHLER["start"], NEU, None))

    def test_altes_lebenszeichen_zaehlt_nicht(self):
        update.lebenszeichen(self.daten)                              # liegt noch vom letzten Tausch da
        self.assertEqual(self.tauschen(lebt=False), 1)

    def test_umbenennen_scheitert_alte_startet_wieder(self):
        """Lässt sich <App> nicht umbenennen (Datei offen, Virenscanner): nichts verschoben, die alte Fassung startet wieder. Vorübergehend: Die Version
        bleibt erlaubt (nicht abgelehnt), update_bereit ist leer (sonst tauschte die alte Fassung sofort wieder), der nächste Ladeversuch kommt morgen."""
        with mock.patch.object(desktop, "_umbenennen", side_effect=PermissionError("gesperrt")):
            self.assertEqual(self.tauschen(), 1)
        self.assertEqual(self.inhalt(self.app), "alt")
        self.assertFalse(os.path.exists(self.app + desktop.ALT))
        self.assertEqual([p.befehl for p in self.gestartet], [[os.path.join(self.app, desktop.EXE)]])
        self.assertNotIn(desktop.UPDATE_TAUSCH, self.gestartet[0].umgebung)
        g = sicherung.geraet_lesen(self.daten)
        self.assertEqual((g["update_fehler"], g["update_abgelehnt"], g["update_bereit"], g["update_ladeversuch"]),
                         (update.FEHLER["tausch"], "", None, date.today().isoformat()))

    def vorlaeufig_zurueck(self) -> None:
        """Nach einem Datei- oder Startfehler beim Tausch: alte Fassung wieder in <App> und gestartet, Version nicht gesperrt, nächster Versuch morgen."""
        self.assertEqual(self.inhalt(self.app), "alt")
        self.assertEqual([p.befehl for p in self.gestartet][-1], [os.path.join(self.app, desktop.EXE)])
        self.assertNotIn(desktop.UPDATE_TAUSCH, self.gestartet[-1].umgebung)
        g = sicherung.geraet_lesen(self.daten)
        self.assertEqual((g["update_fehler"], g["update_abgelehnt"], g["update_bereit"], g["update_ladeversuch"], g["update_tauschversuch"]),
                         (update.FEHLER["tausch"], "", None, date.today().isoformat(), ""))

    def test_kopieren_scheitert_nicht_abgelehnt(self):
        """Scheitert das Kopieren nach <App> (Platte voll, Virenscanner): Die neue Fassung lief nie, also vorübergehend statt „startete nicht“."""
        with mock.patch.object(desktop.shutil, "copytree", side_effect=OSError(28, "Platte voll")), mock.patch("builtins.print"):
            self.assertEqual(self.tauschen(), 1)
        self.assertEqual(len(self.gestartet), 1)                      # nur die alte Fassung
        self.vorlaeufig_zurueck()

    def test_neue_startet_nicht_nicht_abgelehnt(self):
        """Lässt sich die kopierte neue Fassung nicht starten (OSError aus Popen): vorübergehend, die alte läuft wieder."""
        start = self.starten(False)
        def einmal_kaputt(befehl, umgebung=None):
            """Der erste Start (die neue Fassung) scheitert."""
            if desktop.UPDATE_TAUSCH in umgebung:
                raise PermissionError("gesperrt")
            return start(befehl, umgebung)
        with mock.patch("builtins.print"):
            r = desktop.tauschen(self.app, 4242, self.daten, quelle=self.app + desktop.NEU, warten=lambda pid, frist: True, starten=einmal_kaputt, frist=0.3)
        self.assertEqual(r, 1)
        self.assertEqual(self.inhalt(self.app + desktop.KAPUTT), "neu")
        self.vorlaeufig_zurueck()

    def test_umbenennen_und_merken_scheitern_alte_startet_trotzdem(self):
        """Scheitert nach dem Umbenennen auch das Merken des Fehlers (geraet.json gesperrt): Die alte Fassung startet trotzdem wieder, ohne Traceback."""
        with mock.patch.object(desktop, "_umbenennen", side_effect=PermissionError("gesperrt")), \
                mock.patch.object(update, "scheitern", side_effect=PermissionError("gesperrt")), mock.patch("builtins.print"):
            self.assertEqual(self.tauschen(), 1)
        self.assertEqual([p.befehl for p in self.gestartet], [[os.path.join(self.app, desktop.EXE)]])

    def test_programm_startet_im_eigenen_ordner(self):
        """Windows benennt keinen Ordner um, der das Arbeitsverzeichnis eines laufenden Prozesses ist: Jedes gestartete Programm arbeitet in
        seinem eigenen Ordner, nie im App-Ordner der alten Fassung."""
        with mock.patch.object(desktop.subprocess, "Popen") as popen:
            desktop._programm_starten([os.path.join(self.app + desktop.NEU, desktop.EXE), "--tauschen"], {})
        self.assertEqual(popen.call_args.kwargs["cwd"], self.app + desktop.NEU)

    def test_alte_app_endet_nicht(self):
        self.assertEqual(self.tauschen(warten=lambda pid, frist: False), 1)
        self.assertEqual(self.inhalt(self.app), "alt")
        self.assertFalse(os.path.exists(self.app + desktop.ALT))
        self.assertEqual(self.gestartet, [])
        g = sicherung.geraet_lesen(self.daten)                       # vorübergehend: nicht gesperrt, der Merker des Tauschversuchs ist leer
        self.assertEqual((g["update_fehler"], g["update_abgelehnt"], g["update_bereit"], g["update_tauschversuch"]), (update.FEHLER["tausch"], "", None, ""))

    def test_fremde_ordner_nie_angefasst(self):
        """--app muss der Ordner sein, aus dessen „.neu“ das Hilfsprogramm läuft, und Zeiterfassung.exe enthalten; sonst nichts löschen, umbenennen, starten."""
        fremd = os.path.join(os.path.dirname(self.app), "Fremd")
        os.makedirs(fremd)
        for app, quelle in ((fremd, self.app + desktop.NEU), (self.app, fremd)):
            with self.subTest(app=app, quelle=quelle):
                r = desktop.tauschen(app, 4242, self.daten, quelle=quelle, warten=lambda pid, frist: True, starten=self.starten(True), frist=0.3)
                self.assertEqual(r, 2)
        self.assertEqual(sorted(os.listdir(os.path.dirname(self.app))), ["Fremd", "Zeiterfassung", "Zeiterfassung" + desktop.NEU, "daten"])
        self.assertEqual(self.gestartet, [])

    def rueckweg_vorbereiten(self) -> None:
        """Stand mitten im Tausch: <App> ist die neue, kaputte Fassung, <App>.alt die alte; ein Paket ist gemerkt."""
        os.rename(self.app, self.app + desktop.ALT)
        os.rename(self.app + desktop.NEU, self.app)
        sicherung.geraet_aendern(self.daten, update_bereit={"version": NEU})

    def test_rueckweg_prozess_endet_nicht(self):
        """Endet die neue Fassung nach terminate nicht (wait läuft ab): kill, dann wie sonst zurück zur alten Fassung, ohne Traceback."""
        self.rueckweg_vorbereiten()
        prozess = mock.Mock()
        prozess.wait.side_effect = [subprocess.TimeoutExpired("exe", 10), 0]
        self.assertEqual(desktop._rueckweg(self.app, self.daten, NEU, prozess, self.starten(False)), 1)
        prozess.kill.assert_called_once_with()
        self.assertEqual(self.inhalt(self.app), "alt")
        self.assertEqual(len(self.gestartet), 1)
        self.assertEqual(sicherung.geraet_lesen(self.daten)["update_abgelehnt"], NEU)

    def test_rueckweg_umbenennen_scheitert(self):
        """Lässt sich <App>.alt nicht zurückbenennen: Version abgelehnt, .alt bleibt stehen, Meldung mit dem Ordnernamen statt Traceback, nichts gestartet."""
        self.rueckweg_vorbereiten()
        with mock.patch.object(desktop, "_umbenennen", side_effect=PermissionError("gesperrt")), \
                mock.patch.object(desktop, "startfehler_zeigen") as zeigen, mock.patch("builtins.print"):
            self.assertEqual(desktop._rueckweg(self.app, self.daten, NEU, Prozess([], {}), self.starten(False)), 1)
        self.assertTrue(os.path.isdir(self.app + desktop.ALT))
        self.assertEqual(self.gestartet, [])
        g = sicherung.geraet_lesen(self.daten)
        self.assertEqual((g["update_abgelehnt"], g["update_bereit"]), (NEU, None))
        [text] = zeigen.call_args.args
        self.assertIn(os.path.basename(self.app) + desktop.ALT, text)
        self.assertNotIn(os.path.dirname(self.app), text)

    def test_fremder_datenordner_nie_angefasst(self):
        """--daten muss der Datenordner sein, in dem genau diese Version als bereit gemerkt ist; sonst nichts schreiben, umbenennen, starten (Rückgabe 2)."""
        fremd = os.path.join(os.path.dirname(self.app), "Fremd")
        os.makedirs(fremd)
        anders = os.path.join(os.path.dirname(self.app), "Anders")
        os.makedirs(anders)
        sicherung.geraet_aendern(anders, update_bereit={"version": "20261207.0000"})
        for daten in (fremd, anders):
            with self.subTest(daten=daten):
                r = desktop.tauschen(self.app, 4242, daten, quelle=self.app + desktop.NEU, warten=lambda pid, frist: True, starten=self.starten(True), frist=0.3)
                self.assertEqual(r, 2)
        self.assertEqual(os.listdir(fremd), [])
        self.assertEqual(os.listdir(anders), ["geraet.json"])
        self.assertFalse(os.path.exists(self.app + desktop.ALT))
        self.assertEqual(self.gestartet, [])

    def test_daten_im_app_ordner_nie_getauscht(self):
        """Liegt --daten in <App>, zöge das Umbenennen die Daten mit nach <App>.alt und die neue Fassung startete leer: nichts tun (Rückgabe 2)."""
        daten = os.path.join(self.app, "daten")
        os.makedirs(daten)
        sicherung.geraet_aendern(daten, update_bereit={"version": NEU})
        vorher = sorted(os.listdir(daten))
        r = desktop.tauschen(self.app, 4242, daten, quelle=self.app + desktop.NEU, warten=lambda pid, frist: True, starten=self.starten(True), frist=0.3)
        self.assertEqual(r, 2)
        self.assertFalse(os.path.exists(self.app + desktop.ALT))
        self.assertEqual((sorted(os.listdir(daten)), self.gestartet), (vorher, []))

    def test_protokoll_des_hilfsprogramms(self):
        """Die gebaute App hat keine Konsole (sys.stdout None): Das Hilfsprogramm schreibt seine Zeilen „Rückweg: <Art>“ an tausch.txt im Datenordner an,
        nicht in protokoll.txt der neuen Fassung."""
        with mock.patch.object(desktop.sys, "stdout", None), mock.patch.object(desktop.sys, "stderr", None),                 mock.patch.object(desktop, "_beenden", side_effect=RuntimeError("haengt")):
            self.assertEqual(self.tauschen(lebt=False), 1)
            desktop.sys.stdout.close()
        with open(os.path.join(self.daten, desktop.PROTOKOLL_TAUSCH), encoding="utf-8") as f:
            self.assertIn("Rückweg: RuntimeError", f.read())
        self.assertFalse(os.path.exists(os.path.join(self.daten, desktop.PROTOKOLL)))

    def test_protokoll_gebaut_mit_devnull(self):
        """Nachweis am Bau: Das Hilfsprogramm läuft mit stdout auf DEVNULL (_programm_starten), sys.stdout ist dann nicht None. Gebaut schreibt es
        trotzdem nach tausch.txt."""
        with mock.patch.object(desktop.sys, "frozen", True, create=True), mock.patch.object(desktop.sys, "stdout", io.StringIO()),                 mock.patch.object(desktop.sys, "stderr", io.StringIO()), mock.patch.object(desktop, "_beenden", side_effect=RuntimeError("haengt")):
            self.assertEqual(self.tauschen(lebt=False), 1)
            desktop.sys.stdout.close()
        with open(os.path.join(self.daten, desktop.PROTOKOLL_TAUSCH), encoding="utf-8") as f:
            self.assertIn("Rückweg: RuntimeError", f.read())

    def test_protokoll_nicht_moeglich_tausch_trotzdem(self):
        """Lässt sich tausch.txt nicht öffnen (gesperrt, Ordner nur lesbar), tauscht das Hilfsprogramm trotzdem; sonst wäre die App lautlos weg."""
        with mock.patch.object(desktop, "_protokoll", side_effect=PermissionError("gesperrt")), mock.patch("builtins.print"):
            self.assertEqual(self.tauschen(), 0)

    def test_befehlszeile(self):
        self.assertEqual(desktop.tausch_argumente(["--tauschen", "--app", "C:/A", "--pid", "12", "--daten", "C:/D"]), {"app": "C:/A", "pid": 12, "daten": "C:/D"})
        for falsch in ([], ["--tauschen"], ["--tauschen", "--app", "A", "--pid", "x", "--daten", "D"], ["--app", "A", "--pid", "1", "--daten", "D"]):
            with self.subTest(falsch=falsch):
                self.assertIsNone(desktop.tausch_argumente(falsch))


class Vorbereiten(unittest.TestCase):
    """desktop.tausch_starten: Sicherung der Datenbank, Paket nach <App>.neu, Hilfsprogramm mit der stabilen Befehlszeile."""

    def setUp(self):
        """App-Ordner, Datenordner mit geprüftem Paket und Datenbank, eigene Version N."""
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.app, self.daten = os.path.join(t.name, "Programme", "Zeiterfassung"), os.path.join(t.name, "daten")
        os.makedirs(self.app)
        os.makedirs(os.path.join(self.daten, update.ORDNER))
        roh = zip_bytes(GUT)
        with open(os.path.join(self.daten, update.ORDNER, update.DATEIEN["desktop"]), "wb") as f:
            f.write(roh)
        sicherung.geraet_aendern(self.daten, update_bereit={"version": NEU, "datei": update.DATEIEN["desktop"], "sha256": hashlib.sha256(roh).hexdigest(),
                                                            "groesse": len(roh), "sig": self.sig(roh)})
        schluessel = mock.patch.object(update, "OEFFENTLICH", update.PRUEF_OEFFENTLICH)
        schluessel.start()
        self.addCleanup(schluessel.stop)
        sqlite3.connect(os.path.join(self.daten, desktop.DATENBANK)).close()
        version = mock.patch.object(update, "VERSION", ALT)
        version.start()
        self.addCleanup(version.stop)
        self.gestartet = []

    @staticmethod
    def sig(roh: bytes) -> str:
        """Signatur (Base64) wie in update_bereit über nachricht(NEU, Windows-Paket, sha256(roh)), mit dem Prüfschlüssel."""
        nachricht = update.nachricht(NEU, update.DATEIEN["desktop"], hashlib.sha256(roh).hexdigest())
        return base64.b64encode(ed_signieren(RFC_GEHEIM, nachricht)).decode()

    def bereit_aendern(self, **felder) -> None:
        """Ändert Felder von update_bereit."""
        sicherung.geraet_aendern(self.daten, update_bereit={**sicherung.geraet_lesen(self.daten)["update_bereit"], **felder})

    def test_ohne_gueltige_signatur_abgelehnt(self):
        """Sicherheit Nr. 4: Wer in den Datenordner schreiben kann, trägt SHA-256 und Version eines eigenen Pakets ein. Ohne gültige Signatur
        (für andere Bytes, unlesbar) entpackt tausch_starten nichts und lehnt die Version ab (ablehnen(…, "signatur"))."""
        for sig in (self.sig(b"anderes Paket"), "kaputt"):
            with self.subTest(sig=sig and sig[:8]):
                self.setUp()
                self.bereit_aendern(sig=sig)
                self.assertFalse(desktop.tausch_starten(self.daten, self.app, starten=self.start))
                g = sicherung.geraet_lesen(self.daten)
                self.assertEqual((g["update_abgelehnt"], g["update_fehler"]), (NEU, update.FEHLER["signatur"]))
                self.assertFalse(os.path.exists(self.app + desktop.NEU))
                self.assertEqual(self.gestartet, [])

    def test_ohne_feld_sig_neu_laden(self):
        """Ein update_bereit ohne Feld „sig“ (von einer älteren Fassung geladen) ist kein Signaturfehler: nichts entpackt, die Version bleibt
        erlaubt (scheitern(…, "tausch")), die App lädt das Paket samt Signatur neu."""
        for sig in ("fehlt", None):
            with self.subTest(sig=sig):
                self.setUp()
                b = sicherung.geraet_lesen(self.daten)["update_bereit"]
                b = {k: v for k, v in b.items() if k != "sig"} if sig == "fehlt" else {**b, "sig": None}
                sicherung.geraet_aendern(self.daten, update_bereit=b)
                self.assertFalse(desktop.tausch_starten(self.daten, self.app, starten=self.start))
                g = sicherung.geraet_lesen(self.daten)
                self.assertEqual((g["update_abgelehnt"], g["update_fehler"], g["update_bereit"]), ("", update.FEHLER["tausch"], None))
                self.assertTrue(update._neuer(NEU, g))
                self.assertFalse(os.path.exists(self.app + desktop.NEU))
                self.assertEqual(self.gestartet, [])

    def test_paket_nach_der_pruefung_getauscht(self):
        """Wird das Paket nach der letzten Prüfung des SHA-256 über die Datei getauscht (hier ab der zweiten), landet trotzdem nur das geprüfte in
        <App>.neu: Hash, Signatur und Entpacken gehen über denselben einmal gelesenen Inhalt."""
        boese = zip_bytes((("Zeiterfassung/Zeiterfassung.exe", "boese"),))
        echt, aufrufe = update._sha256, []

        def pruefen_dann_tauschen(pfad):
            """SHA-256 wie echt; ab dem zweiten Aufruf liegt danach ein anderes Paket an derselben Stelle."""
            sha = echt(pfad)
            aufrufe.append(pfad)
            if len(aufrufe) > 1:
                with open(pfad, "wb") as f:
                    f.write(boese)
            return sha
        with mock.patch.object(update, "_sha256", pruefen_dann_tauschen):
            desktop.tausch_starten(self.daten, self.app, starten=self.start)
        exe = os.path.join(self.app + desktop.NEU, desktop.EXE)
        if os.path.exists(exe):
            with open(exe, encoding="utf-8") as f:
                self.assertEqual(f.read(), "neu")

    def start(self, befehl, umgebung=None):
        """Merkt den Aufruf."""
        self.gestartet.append((befehl, umgebung))
        return Prozess(befehl, umgebung)

    def test_startet_hilfsprogramm(self):
        self.assertTrue(desktop.tausch_starten(self.daten, self.app, starten=self.start))
        neu = self.app + desktop.NEU
        self.assertTrue(os.path.isfile(os.path.join(neu, desktop.EXE)))
        befehl, umgebung = self.gestartet[0]
        self.assertEqual(befehl, [os.path.join(neu, desktop.EXE), "--tauschen", "--app", self.app, "--pid", str(os.getpid()), "--daten", self.daten])
        self.assertEqual(umgebung[update.EIGENE], NEU)
        sicherungen = os.listdir(os.path.join(self.daten, "sicherung"))
        self.assertTrue(any(n.startswith(desktop.VOR_UPDATE) for n in sicherungen), sicherungen)

    def test_altes_neu_wird_ersetzt(self):
        os.makedirs(os.path.join(self.app + desktop.NEU, "rest"))
        self.assertTrue(desktop.tausch_starten(self.daten, self.app, starten=self.start))
        self.assertFalse(os.path.exists(os.path.join(self.app + desktop.NEU, "rest")))

    def test_sicherung_scheitert_nicht_abgelehnt(self):
        """Vorübergehender Fehler (Sicherung, gesperrtes .neu, Platte voll): kein Hilfsprogramm, Version nicht gesperrt, eigener Text statt „ordner“."""
        with mock.patch.object(desktop, "_sichern_vor_update", side_effect=OSError("voll")):
            self.assertFalse(desktop.tausch_starten(self.daten, self.app, starten=self.start))
        self.assertEqual(self.gestartet, [])
        g = sicherung.geraet_lesen(self.daten)
        self.assertEqual((g["update_fehler"], g["update_abgelehnt"], g["update_bereit"]), (update.FEHLER["tausch"], "", None))
        self.assertTrue(update._neuer(NEU, g))

    def test_gesperrte_datenbank_vorher_nicht_abgelehnt(self):
        """Die Sicherung läuft über SQLite (Db._kopie): Auch deren Fehler (Datenbank gesperrt, Platte voll) gelten als vorübergehend."""
        with mock.patch.object(desktop, "_sichern_vor_update", side_effect=sqlite3.OperationalError("database is locked")):
            self.assertFalse(desktop.tausch_starten(self.daten, self.app, starten=self.start))
        g = sicherung.geraet_lesen(self.daten)
        self.assertEqual((g["update_fehler"], g["update_abgelehnt"], self.gestartet), (update.FEHLER["tausch"], "", []))

    def test_gesperrtes_neu_nicht_abgelehnt(self):
        """<App>.neu lässt sich nicht löschen (hier: eine Datei statt Ordner, wie ein gesperrter Rest): vorübergehend, nicht „zip“ oder „ordner“."""
        with open(self.app + desktop.NEU, "w") as f:
            f.write("rest")
        self.assertFalse(desktop.tausch_starten(self.daten, self.app, starten=self.start))
        g = sicherung.geraet_lesen(self.daten)
        self.assertEqual((g["update_fehler"], g["update_abgelehnt"], self.gestartet), (update.FEHLER["tausch"], "", []))

    def test_platte_voll_beim_entpacken_nicht_abgelehnt(self):
        """Ein Dateifehler beim Entpacken (Platte voll) ist kein beschädigtes Paket: .neu wieder weg, Version nicht gesperrt."""
        echt = open

        def oeffnen(pfad, modus="r", *a, **k):
            """Schreiben nach .neu scheitert wie bei voller Platte."""
            if "x" in modus:
                raise OSError(28, "No space left on device")
            return echt(pfad, modus, *a, **k)
        with mock.patch("builtins.open", oeffnen):
            self.assertFalse(desktop.tausch_starten(self.daten, self.app, starten=self.start))
        g = sicherung.geraet_lesen(self.daten)
        self.assertEqual((g["update_fehler"], g["update_abgelehnt"]), (update.FEHLER["tausch"], ""))
        self.assertFalse(os.path.exists(self.app + desktop.NEU))

    def test_kaputte_zip_abgelehnt(self):
        """Ein beschädigtes Paket bleibt gesperrt: Fehler „zip“, Version abgelehnt."""
        with mock.patch.object(update, "entpacken", side_effect=update.UpdateFehler("zip")):
            self.assertFalse(desktop.tausch_starten(self.daten, self.app, starten=self.start))
        g = sicherung.geraet_lesen(self.daten)
        self.assertEqual((g["update_fehler"], g["update_abgelehnt"]), (update.FEHLER["zip"], NEU))

    def test_daten_im_app_ordner_kein_hilfsprogramm(self):
        """Datenordner in <App> (Ordner „daten“ neben der .exe): kein .neu, kein Hilfsprogramm, Fehler „daten“."""
        daten = os.path.join(self.app, "daten")
        shutil.copytree(self.daten, daten)
        self.assertFalse(desktop.tausch_starten(daten, self.app, starten=self.start))
        self.assertEqual(self.gestartet, [])
        self.assertFalse(os.path.exists(self.app + desktop.NEU))
        self.assertEqual(sicherung.geraet_lesen(daten)["update_fehler"], update.FEHLER["daten"])

    def test_jetzt_installieren_scheitert_app_startet_neu(self):
        """„Jetzt installieren“ hat den Dienst schon beendet: Scheitert danach der Tausch, startet diese Fassung neu (ohne UPDATE_TAUSCH), statt lautlos weg zu sein."""
        with mock.patch.object(update, "entpacken", side_effect=OSError("gesperrt")), mock.patch.dict(os.environ, {desktop.UPDATE_TAUSCH: "1"}):
            desktop.jetzt_installieren(self.daten, self.app, starten=self.start)
        [(befehl, umgebung)] = self.gestartet
        self.assertEqual(befehl, [desktop.sys.executable])
        self.assertNotIn(desktop.UPDATE_TAUSCH, umgebung)

    def test_jetzt_installieren_startet_nur_hilfsprogramm(self):
        desktop.jetzt_installieren(self.daten, self.app, starten=self.start)
        self.assertEqual([b[0][1] for b in self.gestartet], [desktop.TAUSCHEN])

    def test_zweiter_tauschversuch_derselben_version_abgelehnt(self):
        """Das Hilfsprogramm tat nichts (Rückgabe 2, z. B. Version passt nicht zur exe): Die alte Fassung ist beendet, update_bereit steht noch.
        Der nächste Start tauscht nicht erneut (sonst öffnete sich die App nie mehr), sondern sperrt diese Version und startet normal."""
        self.assertTrue(desktop.tausch_starten(self.daten, self.app, starten=self.start))
        self.assertEqual(sicherung.geraet_lesen(self.daten)["update_tauschversuch"], NEU)
        self.assertFalse(desktop.tausch_starten(self.daten, self.app, starten=self.start))
        self.assertEqual(len(self.gestartet), 1)
        g = sicherung.geraet_lesen(self.daten)
        self.assertEqual((g["update_fehler"], g["update_abgelehnt"], g["update_bereit"]), (update.FEHLER["start"], NEU, None))
        self.assertEqual(update.paket_pfad(self.daten), "")                 # .neu räumt update_aufraeumen beim Start weg

    def test_tauschversuch_nach_vorlaeufigem_fehler_erneut(self):
        """Ein vorübergehender Fehler (update.scheitern) leert den Merker: Lädt die App dieselbe Version morgen wieder, tauscht sie erneut."""
        bereit = sicherung.geraet_lesen(self.daten)["update_bereit"]
        with open(update.paket_pfad(self.daten), "rb") as f:
            roh = f.read()
        self.assertTrue(desktop.tausch_starten(self.daten, self.app, starten=self.start))
        update.scheitern(self.daten, "tausch")
        self.assertEqual(sicherung.geraet_lesen(self.daten)["update_tauschversuch"], "")
        os.makedirs(os.path.join(self.daten, update.ORDNER), exist_ok=True)
        with open(os.path.join(self.daten, update.ORDNER, update.DATEIEN["desktop"]), "wb") as f:
            f.write(roh)
        sicherung.geraet_aendern(self.daten, update_bereit=bereit)
        self.assertTrue(desktop.tausch_starten(self.daten, self.app, starten=self.start))

    def test_update_fehler_verhindert_den_start_nie(self):
        """Wirft schon bereit() (Virenscanner sperrt das Paket) oder das Merken des Fehlers, startet die App trotzdem normal (False)."""
        with mock.patch.object(update, "art", return_value="still"), mock.patch.object(update, "bereit", side_effect=OSError("gesperrt")),                 mock.patch.dict(os.environ, {desktop.UPDATE_TAUSCH: ""}), mock.patch("builtins.print"):
            self.assertFalse(desktop.update_beim_start(self.daten, self.app))
        with mock.patch.object(update, "art", return_value="still"), mock.patch.object(update, "entpacken", side_effect=OSError("voll")),                 mock.patch.object(update, "scheitern", side_effect=OSError("geraet.json gesperrt")),                 mock.patch.dict(os.environ, {desktop.UPDATE_TAUSCH: ""}), mock.patch("builtins.print"):
            self.assertFalse(desktop.update_beim_start(self.daten, self.app))
        self.assertEqual(self.gestartet, [])

    def test_ohne_bereites_paket_nichts(self):
        sicherung.geraet_aendern(self.daten, update_bereit=None)
        self.assertFalse(desktop.tausch_starten(self.daten, self.app, starten=self.start))
        self.assertEqual(self.gestartet, [])
        self.assertFalse(os.path.exists(self.app + desktop.NEU))


class ErstNachDemLebenszeichen(unittest.TestCase):
    """Fund aus dem Nachweis am Prüf-Spiegel: Die vom Hilfsprogramm gestartete Fassung meldet „installiert“ erst, wenn ihr Dienst läuft
    (zusammen mit dem Lebenszeichen). Sonst stünde nach dem Rückweg „Neue Version installiert“ bei der alten Fassung."""

    def setUp(self):
        """Datenordner mit bereitem Paket, Version N+1, vom Hilfsprogramm gestartet."""
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.daten, self.app = os.path.join(t.name, "daten"), os.path.join(t.name, "Zeiterfassung")
        os.makedirs(self.app)
        os.makedirs(self.daten)
        sicherung.geraet_aendern(self.daten, update_bereit={"version": NEU})
        for patch in (mock.patch.object(update, "VERSION", NEU), mock.patch.dict(os.environ, {desktop.UPDATE_TAUSCH: "1"})):
            patch.start()
            self.addCleanup(patch.stop)

    def test_start_meldet_noch_nicht(self):
        self.assertFalse(desktop.update_beim_start(self.daten, self.app))
        self.assertEqual(sicherung.geraet_lesen(self.daten)["update_installiert"], "")

    def test_ohne_lebenszeichen_nicht_installiert(self):
        """Scheitert das Lebenszeichen, geht das Hilfsprogramm den Rückweg: Dann darf „installiert“ nicht schon gemerkt sein."""
        with mock.patch.object(update, "lebenszeichen", side_effect=OSError("voll")), mock.patch("builtins.print"):
            desktop._lebenszeichen(self.daten)
        self.assertEqual(sicherung.geraet_lesen(self.daten)["update_installiert"], "")

    def test_lebenszeichen_meldet(self):
        desktop._lebenszeichen(self.daten)
        g = sicherung.geraet_lesen(self.daten)
        self.assertEqual((g["update_installiert"], g["update_bereit"], update.lebenszeichen_lesen(self.daten)), (NEU, None, NEU))


class Aufraeumen(unittest.TestCase):
    """Beim Start: .neu und .kaputt weg, .alt bleibt; die vom Hilfsprogramm gestartete Fassung lässt .neu stehen (es läuft noch daraus)."""

    def test_aufraeumen(self):
        with tempfile.TemporaryDirectory() as t:
            app = os.path.join(t, "Zeiterfassung")
            for endung in ("", desktop.NEU, desktop.ALT, desktop.KAPUTT):
                os.makedirs(app + endung)
            with mock.patch.dict(os.environ, {desktop.UPDATE_TAUSCH: "1"}):
                desktop.update_aufraeumen(app)
            self.assertTrue(os.path.isdir(app + desktop.NEU))
            with mock.patch.dict(os.environ, {desktop.UPDATE_TAUSCH: ""}):
                desktop.update_aufraeumen(app)
            self.assertEqual(sorted(os.listdir(t)), ["Zeiterfassung", "Zeiterfassung" + desktop.ALT])


if __name__ == "__main__":
    unittest.main()
