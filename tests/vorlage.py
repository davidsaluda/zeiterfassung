# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gemeinsame Vorlagen der Tests, damit der Lauf schneller wird, ohne weniger zu prüfen.
Datenbanken aus einer leeren Vorlage je Prozess: Kopieren kostet rund 0,007 s, Anlegen mit dem Schema rund 0,18 s (Hunderte Demos und
Geräte je Lauf). Das Anlegen selbst prüfen test_db, test_sicherung (GleichzeitigAnlegen) und die Umstellungstests."""
import functools
import os
import shutil
import tempfile

from daten.db import OHNE_GERAET, Db

SERVER_TAKT = {"poll_interval": 0.05}     # für serve_forever im Test-Faden: so oft prüft er auf shutdown(); der Standard 0,5 s kostete je Test-Dienst bis 0,5 s beim Beenden


@functools.cache
def _vorlage() -> str:
    """Pfad einer einmal je Prozess angelegten, leeren Datenbank."""
    pfad = os.path.join(tempfile.mkdtemp(), "vorlage.db")
    Db(pfad)
    return pfad


def frisch(pfad: str = None, geraet: str = OHNE_GERAET) -> Db:
    """Db unter pfad (ohne pfad: neuer Ordner). Eine noch nicht vorhandene Datei entsteht als Kopie der Vorlage; eine vorhandene
    bleibt, wie sie ist (Neustart der App im Test)."""
    pfad = pfad or os.path.join(tempfile.mkdtemp(), "t.db")
    if not os.path.exists(pfad):
        os.makedirs(os.path.dirname(pfad), exist_ok=True)
        shutil.copyfile(_vorlage(), pfad)
    return Db(pfad, geraet)
