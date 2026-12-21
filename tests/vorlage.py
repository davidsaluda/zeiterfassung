# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gemeinsame Vorlagen der Tests, damit der Lauf schneller wird, ohne weniger zu prüfen.
Datenbanken aus einer leeren Vorlage je Prozess: Kopieren kostet rund 0,007 s, Anlegen mit dem Schema rund 0,18 s (Hunderte Demos und
Geräte je Lauf). Das Anlegen selbst prüfen test_db, test_sicherung (GleichzeitigAnlegen) und die Umstellungstests."""
import atexit
import functools
import os
import shutil
import socket
import tempfile
import threading
from unittest import mock

from daten import konfig
from daten.db import OHNE_GERAET, Db
from tests import testhilfen  # noqa: F401  baut beim Laden den Neuversuch beim Verbinden ein

SERVER_TAKT = {"poll_interval": 0.05}     # für serve_forever im Test-Faden: so oft prüft er auf shutdown(); der Standard 0,5 s kostete je Test-Dienst bis 0,5 s beim Beenden


def _temp_ordner() -> str:
    """Neuer Temp-Ordner, der am Ende des Prozesses gelöscht wird (sonst bleibt je Aufruf einer liegen, im geteilten Temp-Ordner Millionen)."""
    ordner = tempfile.mkdtemp()
    atexit.register(shutil.rmtree, ordner, True)
    return ordner


@functools.cache
def _vorlage() -> str:
    """Pfad einer einmal je Prozess angelegten, leeren Datenbank."""
    pfad = os.path.join(_temp_ordner(), "vorlage.db")
    Db(pfad)
    return pfad


def frisch(pfad: str = None, geraet: str = OHNE_GERAET) -> Db:
    """Db unter pfad (ohne pfad: neuer Ordner). Eine noch nicht vorhandene Datei entsteht als Kopie der Vorlage; eine vorhandene
    bleibt, wie sie ist (Neustart der App im Test)."""
    pfad = pfad or os.path.join(_temp_ordner(), "t.db")
    if not os.path.exists(pfad):
        os.makedirs(os.path.dirname(pfad), exist_ok=True)
        shutil.copyfile(_vorlage(), pfad)
    return Db(pfad, geraet)


def standard_db(test) -> Db:
    """Leere Datenbank mit den eingebauten Regeln (konfig.STANDARD); nach dem Test gelten wieder die Standardregeln."""
    konfig.zuruecksetzen()
    test.addCleanup(konfig.zuruecksetzen)
    return frisch()


def _dienst_starten(ziel, ordner: str, takt: dict = None) -> None:
    """Startet einen Dienst auf freiem Anschluss im Hintergrund und setzt ordner, httpd, db und port an ziel (Klasse oder Test)."""
    import server  # erst hier: Tests ohne Dienst laden ihn nicht
    ziel.ordner = ordner
    ziel.httpd, ziel.db = server.erstellen(ordner, 0)
    ziel.port = ziel.httpd.server_address[1]
    threading.Thread(target=ziel.httpd.serve_forever, kwargs=takt, daemon=True).start()


def server_klasse_starten(cls, takt: dict = SERVER_TAKT) -> None:
    """Für setUpClass: Dienst mit leerer Datenbank in einem Wegwerf-Ordner; das Beenden macht die Klasse selbst (tearDownClass)."""
    _dienst_starten(cls, tempfile.mkdtemp(), takt)


def server_starten(test, takt: dict = None) -> None:
    """Für setUp: Dienst mit leerer Datenbank in einem Wegwerf-Ordner; nach dem Test wird er beendet."""
    _dienst_starten(test, tempfile.mkdtemp(), takt)
    test.addCleanup(test.httpd.server_close)
    test.addCleanup(test.httpd.shutdown)


def server_als_plattform_starten(test) -> None:
    """Für setUp: setzt HO_PLATTFORM=server (test.umgebung, das Beenden macht der Test) und startet einen Dienst mit leerer Datenbank (httpd, port)."""
    import server
    test.umgebung = mock.patch.dict(os.environ, {"HO_PLATTFORM": "server"})
    test.umgebung.start()
    test.httpd, _ = server.erstellen(tempfile.mkdtemp(), 0)
    threading.Thread(target=test.httpd.serve_forever, daemon=True).start()
    test.port = test.httpd.server_address[1]


def eigener_desktop_anschluss(test, desktop) -> None:
    """Für setUp der Tests, die desktop.lauf echt starten: DESKTOP_ANSCHLUSS gilt für diesen Test als ein eben freier Port statt 8796. Parallele
    Testläufe und Arbeitskopien teilen sich sonst den festen Port; belegt ihn einer zwischen zwei Starts, weicht der zweite aus (Neustart-Tests rot)."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    ersatz = mock.patch.object(desktop, "DESKTOP_ANSCHLUSS", port)
    ersatz.start()
    test.addCleanup(ersatz.stop)
