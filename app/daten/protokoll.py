# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Meldungen ins Protokoll der App (stdout, im Container das Docker-Log), gedrosselt: Ein Fehler, der bei jeder Anfrage oder jedem
Synchronisieren wieder auftritt, füllte sonst das Log ohne Ende. Fehler kommen ohne ihren Meldungstext hinein (fehler_text): Der trägt oft
Eingaben wie eine Notiz oder ein Datum, und das Log lebt länger und hat mehr Leser als die Datenbank."""
import os
import threading
import time
import traceback

MELDUNG_FRIST = 60.0                                       # Sekunden: dieselbe Meldung höchstens einmal je Frist
UNTERDRUECKT = " ({anzahl} gleiche Meldungen seit der letzten unterdrückt)"

DEBUG_SCHALTER = "HO_DEBUG"                                # "1": Meldungstexte und volle Pfade ins Protokoll (nur zur Fehlersuche)
TRACEBACK_KOPF = "Traceback (most recent call last):\n"
STAPEL_ZEILE = '  File "{datei}", line {s.lineno}, in {s.name}\n'     # nur der Dateiname: der volle Pfad trüge das Benutzerverzeichnis
KETTE = "\nAusgelöst durch: "                              # vor dem Fehler, aus dem der vorige entstand (__cause__ oder __context__)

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


def ausfuehrlich() -> bool:
    """True, wenn HO_DEBUG=1 gesetzt ist: dann darf das Protokoll Meldungstexte und volle Pfade enthalten."""
    return os.environ.get(DEBUG_SCHALTER) == "1"


def fehler_text(e: BaseException) -> str:
    """Fehler fürs Protokoll: Art und Traceback (Dateiname, Zeile, Funktion) samt verketteter Fehler, aber ohne Meldungstext; voll nur mit
    HO_DEBUG=1."""
    if ausfuehrlich():
        return "".join(traceback.format_exception(e)).rstrip()
    teile, gesehen = [], set()
    while e is not None and id(e) not in gesehen:          # gesehen: eine Kette, die auf sich zeigt, endet trotzdem
        gesehen.add(id(e))
        teile.append(_ein_fehler(e))
        e = e.__cause__ or (None if e.__suppress_context__ else e.__context__)
    return KETTE.join(teile)


def _ein_fehler(e: BaseException) -> str:
    """Art und Stapel (Dateiname, Zeile, Funktion) eines einzelnen Fehlers, ohne Meldungstext und Quelltextzeilen (auch die tragen Werte)."""
    stapel = "".join(STAPEL_ZEILE.format(datei=os.path.basename(s.filename), s=s) for s in traceback.extract_tb(e.__traceback__))
    return type(e).__name__ + ("\n" + TRACEBACK_KOPF + stapel.rstrip() if stapel else "")


def zuruecksetzen() -> None:
    """Vergisst alle Stände (für Tests)."""
    with _SCHLOSS:
        _STAND.clear()
