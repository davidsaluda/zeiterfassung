# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Maschinenweite Lauf-Sperre: höchstens PLAETZE schwere Läufe gleichzeitig (Testsuite, Design-Prüfung, Android-Bau), egal aus welcher Arbeitskopie.

Je Platz eine Datei platz-<n>.txt im Ordner LAUF_SPERRE_ORDNER (Vorgabe: <Temp>/zeiterfassung-laeufe) mit PID, Startzeit und Name, exklusiv angelegt.
Ein Platz, dessen Prozess nicht mehr läuft oder der älter als PLATZ_FRIST_S ist, ist verwaist und wird frei. Wer keinen Platz bekommt, wartet.
Abschalten: LAUF_SPERRE=aus. Plätze nehmen nur die Blätter (tests_laufen.main, pruef_design.pruefen, Android-Bau in alles_bauen), nie ein Lauf,
der selbst einen dieser Läufe startet; sonst warteten zwei Bauten gegenseitig auf ihre eigenen Tests."""
import atexit
import contextlib
import os
import sys
import tempfile
import time

PLAETZE = 2
ORDNER_VARIABLE = "LAUF_SPERRE_ORDNER"
ORDNER_NAME = "zeiterfassung-laeufe"
SCHALTER = "LAUF_SPERRE"
AUS = "aus"
WARTEN_S = 5
PLATZ_FRIST_S = 6 * 60 * 60                                          # länger läuft kein Lauf; ein älterer Platz ist verwaist (Windows vergibt PIDs neu)
LOESCH_SPERRE = ".loesch"                                             # Endung der Lösch-Sperre je Platz (_verwaist_freigeben)
LOESCH_SPERRE_FRIST_S = 30                                           # so lange dauert kein Freigeben; eine ältere Lösch-Sperre ist verwaist
LEER_FRIST_S = 30                                                    # eine leere Platz-Datei, jünger als das, wird gerade beschrieben
NOCH_AKTIV = 259                                                     # Windows: Rückgabe von GetExitCodeProcess, solange der Prozess läuft (STILL_ACTIVE)
ABFRAGE_RECHT = 0x1000                                               # Windows: PROCESS_QUERY_LIMITED_INFORMATION, reicht zum Lesen des Endes
KEIN_ZUGRIFF = 5                                                     # Windows: ERROR_ACCESS_DENIED, der Prozess läuft unter anderem Konto


def laeuft(pid: int) -> bool:
    """Ob ein Prozess mit dieser Nummer läuft. Windows über OpenProcess und GetExitCodeProcess (os.kill(pid, 0) beendet dort Prozesse)."""
    if os.name == "nt":
        import ctypes

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        griff = kernel.OpenProcess(ABFRAGE_RECHT, False, pid)
        if not griff:
            return ctypes.get_last_error() == KEIN_ZUGRIFF
        try:
            ende = ctypes.c_ulong()
            return bool(kernel.GetExitCodeProcess(griff, ctypes.byref(ende))) and ende.value == NOCH_AKTIV
        finally:
            kernel.CloseHandle(griff)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def ordner() -> str:
    """Ordner der Platz-Dateien: LAUF_SPERRE_ORDNER oder <Temp>/zeiterfassung-laeufe."""
    return os.environ.get(ORDNER_VARIABLE) or os.path.join(tempfile.gettempdir(), ORDNER_NAME)


def _im_testlauf() -> bool:
    """Ob dieser Prozess unittest ist: Tests rufen die Läufer mit Attrappen im eigenen Prozess auf, das ist kein schwerer Lauf und darf nie warten."""
    spec = getattr(sys.modules.get("__main__"), "__spec__", None)
    return getattr(spec, "name", "") == "unittest.__main__"


def _lesen(pfad: str):
    """Inhalt einer Platz-Datei, None, wenn sie fehlt."""
    try:
        with open(pfad, encoding="utf-8") as f:
            return f.read()
    except FileNotFoundError:
        return None


def _belegt_von(inhalt: str, pfad: str) -> str:
    """Wer den Platz hält („name PID n seit hh:mm“), leer, wenn er verwaist ist (Prozess tot, älter als PLATZ_FRIST_S, unlesbar)."""
    teile = inhalt.split("\n")
    if not inhalt:
        with contextlib.suppress(OSError):
            if time.time() - os.path.getmtime(pfad) < LEER_FRIST_S:
                return "neuer Lauf"
        return ""
    try:
        pid, start, name = int(teile[0]), float(teile[1]), teile[2]
    except (ValueError, IndexError):
        return ""
    if time.time() - start > PLATZ_FRIST_S or not laeuft(pid):
        return ""
    return f"{name} PID {pid} seit {time.strftime('%H:%M', time.localtime(start))}"


def _verwaist_freigeben(pfad: str, inhalt: str) -> None:
    """Löscht einen verwaisten Platz. Nur wer die Lösch-Sperre <pfad>LOESCH_SPERRE exklusiv anlegt, liest den Platz noch einmal und löscht ihn,
    wenn er noch denselben Inhalt hat. So löscht von zwei Wartenden nur einer, und nie einen Platz, den inzwischen ein Lauf neu belegt hat.
    Der Platz wird nie umbenannt: In der Lücke könnte ein dritter Lauf ihn anlegen. Eine Lösch-Sperre älter als LOESCH_SPERRE_FRIST_S ist verwaist
    (Prozess mitten im Freigeben beendet) und wird entfernt; der nächste Durchgang löscht dann."""
    sperre = pfad + LOESCH_SPERRE
    try:
        os.close(os.open(sperre, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
    except FileExistsError:
        with contextlib.suppress(OSError):
            if time.time() - os.path.getmtime(sperre) > LOESCH_SPERRE_FRIST_S:
                os.remove(sperre)
        return
    except OSError:
        return
    try:
        if _lesen(pfad) == inhalt:
            with contextlib.suppress(OSError):
                os.remove(pfad)
    finally:
        with contextlib.suppress(OSError):
            os.remove(sperre)


def _anlegen(pfad: str, name: str) -> bool:
    """Legt den Platz exklusiv an und schreibt PID, Startzeit und Name hinein. -> True, wenn er jetzt diesem Prozess gehört."""
    try:
        datei = os.open(pfad, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        return False
    with os.fdopen(datei, "w", encoding="utf-8") as f:
        f.write(f"{os.getpid()}\n{time.time()}\n{name}\n")
    return True


def _freigeben(pfad: str) -> None:
    """Löscht den eigenen Platz, nie einen, den inzwischen ein anderer Lauf hält."""
    inhalt = _lesen(pfad)
    if inhalt is not None and inhalt.split("\n")[0] == str(os.getpid()):
        with contextlib.suppress(OSError):
            os.remove(pfad)


def _belegen(name: str, warten, melden) -> str:
    """Wartet, bis ein Platz frei ist, und belegt ihn. -> Pfad der Platz-Datei."""
    os.makedirs(ordner(), exist_ok=True)
    letzte = ""
    while True:
        belegt = []
        for nr in range(1, PLAETZE + 1):
            pfad = os.path.join(ordner(), f"platz-{nr}.txt")
            if _anlegen(pfad, name):
                return pfad
            inhalt = _lesen(pfad)
            wer = "" if inhalt is None else _belegt_von(inhalt, pfad)
            if wer:
                belegt.append(wer)
                continue
            if inhalt is not None:
                _verwaist_freigeben(pfad, inhalt)
            if _anlegen(pfad, name):
                return pfad
        meldung = f"warte auf Lauf-Platz ({len(belegt)} belegt: {', '.join(belegt)})"
        if meldung != letzte:                                        # nicht alle WARTEN_S dieselbe Zeile
            melden(meldung)
            letzte = meldung
        warten(WARTEN_S)


@contextlib.contextmanager
def platz(name: str, warten=time.sleep, melden=None):
    """Hält für die Dauer des with-Blocks einen von PLAETZE Lauf-Plätzen; wartet, bis einer frei ist. Freigabe auch bei Ausnahme und beim Beenden.
    name: wer läuft (steht in der Warte-Meldung anderer). warten, melden: für Tests ersetzbar (Vorgabe time.sleep, print mit flush).
    Ohne Platz bei LAUF_SPERRE=aus und unter unittest."""
    if os.environ.get(SCHALTER, "").lower() == AUS or _im_testlauf():
        yield
        return
    pfad = _belegen(name, warten, melden or (lambda text: print(text, flush=True)))
    beim_ende = lambda: _freigeben(pfad)                             # noqa: E731 – dasselbe Objekt muss wieder abgemeldet werden
    atexit.register(beim_ende)
    try:
        yield
    finally:
        _freigeben(pfad)
        atexit.unregister(beim_ende)
