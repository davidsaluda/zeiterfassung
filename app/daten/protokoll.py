# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Meldungen ins Protokoll der App (stdout, im Container das Docker-Log), gedrosselt: Ein Fehler, der bei jeder Anfrage oder jedem
Synchronisieren wieder auftritt, füllte sonst das Log ohne Ende."""
import threading
import time

MELDUNG_FRIST = 60.0                                       # Sekunden: dieselbe Meldung höchstens einmal je Frist
UNTERDRUECKT = " ({anzahl} gleiche Meldungen seit der letzten unterdrückt)"

_SCHLOSS = threading.Lock()
_STAND = {}                                                # Schlüssel -> [Zeit der letzten Ausgabe, unterdrückte seitdem]


def melden(schluessel: str, text: str, jetzt: float = None) -> None:
    """Schreibt text, wenn zum Schlüssel in den letzten MELDUNG_FRIST Sekunden nichts geschrieben wurde; sonst nur mitzählen.
    Die nächste Ausgabe nennt die Zahl der unterdrückten. jetzt: Uhr für Tests (sonst time.monotonic())."""
    jetzt = time.monotonic() if jetzt is None else jetzt
    with _SCHLOSS:
        stand = _STAND.get(schluessel)
        if stand and jetzt - stand[0] < MELDUNG_FRIST:
            stand[1] += 1
            return
        anzahl = stand[1] if stand else 0
        _STAND[schluessel] = [jetzt, 0]
    print(text + (UNTERDRUECKT.format(anzahl=anzahl) if anzahl else ""), flush=True)


def zuruecksetzen() -> None:
    """Vergisst alle Stände (für Tests)."""
    with _SCHLOSS:
        _STAND.clear()
