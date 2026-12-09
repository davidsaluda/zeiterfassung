# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Maschinenweite Lauf-Sperre: höchstens PLAETZE schwere Läufe gleichzeitig (Testsuite, Design-Prüfung, Android-Bau), egal aus welcher Arbeitskopie.

Je Platz eine Datei platz-<n>.txt im Ordner LAUF_SPERRE_ORDNER (Vorgabe: <Temp>/zeiterfassung-laeufe) mit PID, Startzeit und Name, exklusiv angelegt.
Ein Platz, dessen Prozess nicht mehr läuft oder der älter als PLATZ_FRIST_S ist, ist verwaist und wird frei. Wer keinen Platz bekommt, wartet in der
Reihe (Datei warte-<Ankunft>-<PID>.txt): wer früher kam, greift zuerst.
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
WARTE_PRAEFIX = "warte-"                                             # Datei je wartendem Lauf (_anstellen): die Reihe nach Ankunft
WARTE_FRIST_S = 60                                                   # ein Wartender erneuert seine Datei alle WARTEN_S; älter ist sie liegengeblieben
UHR = time.monotonic                                                 # misst die Wartezeit der Meldung; in Tests ersetzbar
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


def _anstellen(name: str) -> str:
    """Stellt diesen Lauf in die Warte-Reihe: Datei WARTE_PRAEFIX<Startzeit in ns>-<PID>.txt (der Name sortiert nach Ankunft), Inhalt wie ein Platz.
    -> Pfad der Datei."""
    pfad = os.path.join(ordner(), f"{WARTE_PRAEFIX}{time.time_ns():020d}-{os.getpid()}.txt")
    with open(pfad, "w", encoding="utf-8") as f:
        f.write(f"{os.getpid()}\n{time.time()}\n{name}\n")
    return pfad


def _wartet(pfad: str, inhalt: str) -> bool:
    """Ob der Wartende dieser Datei noch wartet: Er hält sie frisch (jünger als WARTE_FRIST_S) und sein Prozess läuft. Eine frische leere Datei
    wird gerade geschrieben. Ein hart beendeter Wartender (Zeitlimit) fällt so nach WARTE_FRIST_S heraus, auch wenn seine PID neu vergeben ist."""
    try:
        if time.time() - os.path.getmtime(pfad) >= WARTE_FRIST_S:
            return False
    except OSError:
        return False
    try:
        return not inhalt or laeuft(int(inhalt.split("\n")[0]))
    except ValueError:
        return False


def _vor_mir(eigene: str) -> int:
    """Zahl der Wartenden (_wartet), die vor eigene (Pfad aus _anstellen) angekommen sind. Die anderen Wartedateien werden entfernt, damit ein
    abgestürzter Lauf niemanden aufhält."""
    vor = 0
    for datei in sorted(os.listdir(ordner())):
        pfad = os.path.join(ordner(), datei)
        if not datei.startswith(WARTE_PRAEFIX) or datei >= os.path.basename(eigene):
            continue
        inhalt = _lesen(pfad)
        if inhalt is not None and _wartet(pfad, inhalt):
            vor += 1
        elif inhalt is not None:
            with contextlib.suppress(OSError):
                os.remove(pfad)
    return vor


def _belegte() -> list:
    """Wer die Plätze hält (je „name PID n seit hh:mm“); verwaiste Plätze werden dabei freigegeben (_verwaist_freigeben)."""
    belegt = []
    for nr in range(1, PLAETZE + 1):
        pfad = os.path.join(ordner(), f"platz-{nr}.txt")
        inhalt = _lesen(pfad)
        wer = "" if inhalt is None else _belegt_von(inhalt, pfad)
        if wer:
            belegt.append(wer)
        elif inhalt is not None:
            _verwaist_freigeben(pfad, inhalt)
    return belegt


def _greifen(name: str):
    """Versucht, einen freien Platz exklusiv anzulegen. -> Pfad oder None."""
    for nr in range(1, PLAETZE + 1):
        pfad = os.path.join(ordner(), f"platz-{nr}.txt")
        if _anlegen(pfad, name):
            return pfad
    return None


def _belegen(name: str, warten, melden) -> str:
    """Wartet in der Reihe (wer früher kam, greift zuerst), bis ein Platz frei ist, und belegt ihn. Solange gewartet wird, kommt die Meldung bei
    jeder Änderung und mindestens je Minute (die Wartezeit steht darin), damit ein Wartender nicht wie ein Hänger aussieht. -> Pfad der Platz-Datei."""
    os.makedirs(ordner(), exist_ok=True)
    reihe, beginn, letzte = _anstellen(name), UHR(), ""
    try:
        while True:
            belegt, vor = _belegte(), _vor_mir(reihe)
            pfad = _greifen(name) if vor < PLAETZE - len(belegt) else None
            if pfad:
                return pfad
            meldung = (f"warte auf Lauf-Platz ({len(belegt)} belegt: {', '.join(belegt)}; {vor} vor diesem Lauf in der Reihe, "
                       f"gewartet {int(UHR() - beginn) // 60} min)")
            if meldung != letzte:                                    # nicht alle WARTEN_S dieselbe Zeile, aber je Minute eine
                melden(meldung)
                letzte = meldung
            with contextlib.suppress(OSError):
                os.utime(reihe)                                      # frisch halten (_wartet), sonst gälte dieser Lauf als liegengeblieben
            warten(WARTEN_S)
    finally:
        with contextlib.suppress(OSError):
            os.remove(reihe)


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
