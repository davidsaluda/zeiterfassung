# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Ziel im Arbeitsspeicher für die Tests (vorher in app/daten/sicherung.py, das jede Fassung mitbaut)."""
import errno

from daten.sicherung import NAME, SYNC_NAME, DateiFehlt


class TestZiel:
    """Ziel im Arbeitsspeicher für die Tests. „stoerung“: "weg" (nicht erreichbar), "voll" (kein Platz), "halb" (Datei kommt abgeschnitten an)."""

    def __init__(self, art: str = "lokal"):
        """Leeres Ziel im Speicher mit der gegebenen Art und ohne Störung."""
        self.art, self.dateien, self.stoerung = art, {}, None

    def _pruefen(self):
        """Wirft einen OSError, wenn die Störung „weg“ eingestellt ist."""
        if self.stoerung == "weg":
            raise OSError(errno.ENOENT, "Ziel nicht erreichbar")

    def ablegen(self, name: str, daten: bytes) -> None:
        """Legt die Datei im Speicher ab; bei „voll“ OSError, bei „halb“ nur die erste Hälfte."""
        self._pruefen()
        if self.stoerung == "voll":
            raise OSError(errno.ENOSPC, "kein Platz")
        self.dateien[name] = daten[:len(daten) // 2] if self.stoerung == "halb" else daten

    def namen(self) -> list:
        """Namen der Sicherungs-Dateien."""
        self._pruefen()
        return [n for n in self.dateien if NAME.fullmatch(n)]

    def sync_namen(self) -> list:
        """Namen der Sync-Dateien."""
        self._pruefen()
        return [n for n in self.dateien if SYNC_NAME.fullmatch(n)]

    def groesse(self, name: str) -> int:
        """Größe der Datei in Byte."""
        return len(self.dateien[name])

    def lesen(self, name: str) -> bytes:
        """Inhalt der Datei; DateiFehlt, wenn es sie nicht gibt."""
        self._pruefen()
        if name not in self.dateien:
            raise DateiFehlt()
        return self.dateien[name]

    def loeschen(self, name: str) -> None:
        """Entfernt die Datei, falls vorhanden."""
        self._pruefen()
        self.dateien.pop(name, None)
