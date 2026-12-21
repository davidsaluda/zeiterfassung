# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gemeinsamer Chrome-Lauf für Mess-Tests: `--dump-dom` mit frischem Profil je Versuch, Wiederholung bei leerer Ausgabe, Fehlerursache im Text.

Unter Last (volle Suite neben Design-Lauf) endet Chrome gelegentlich ohne Ausgabe (Start zu langsam, Absturz). Die Prüfung bleibt voll, sie wird nur
wiederholt und nennt dann Rückgabecode und Fehlerausgabe statt nur „fehlt“."""
import functools
import re
import subprocess
import time

ERGEBNIS = re.compile(r'<pre id="aus">(.+?)</pre>', re.S)
RUHE = ["--disable-component-update", "--disable-background-networking", "--disable-extensions", "--disable-sync", "--metrics-recording-only"]
VERSUCHE = 3          # Chrome-Starts je Messung, bis eine Ausgabe da ist
PAUSE = 5             # s vor dem nächsten Start (Last abklingen lassen)


def dump_dom(browser, seite_uri, ordner, *schalter, timeout=600, versuche=VERSUCHE, pause=PAUSE, starten=subprocess.run, schlafen=time.sleep):
    """Startet Chrome mit `--dump-dom` auf seite_uri (Profil unter ordner, je Versuch neu) und gibt den Lauf mit nicht leerem Ergebnis-`<pre id="aus">` zurück.

    Eingaben: Programm, Adresse, Arbeitsordner, weitere Schalter. Bleibt die Ausgabe nach allen Versuchen leer oder läuft Chrome in die Zeitgrenze,
    wird der letzte Lauf zurückgegeben (Aufrufer prüft), bzw. AssertionError mit Rückgabecode und Fehlerausgabe geworfen (Zeitgrenze)."""
    letzter, grund = None, ""
    for n in range(versuche):
        if n:
            schlafen(pause)
        befehl = [browser, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={ordner}/profil{n}", *RUHE, *schalter, "--dump-dom", seite_uri]
        try:
            letzter = starten(befehl, capture_output=True, text=True, encoding="utf-8", timeout=timeout)
        except subprocess.TimeoutExpired:
            grund = f"Chrome nach {timeout} s abgebrochen (Versuch {n + 1})"
            continue
        if ERGEBNIS.search(letzter.stdout or ""):
            return letzter
        grund = f"Chrome ohne Ergebnis (Versuch {n + 1}, Rückgabecode {letzter.returncode}): {(letzter.stderr or '')[-300:]}"
    if letzter is None:
        raise AssertionError(grund)
    letzter.stderr = f"{grund} | {letzter.stderr or ''}"
    return letzter


def einmal_messen(messen_einmal):
    """Wie functools.lru_cache für eine Messfunktion ohne Argumente, merkt sich aber auch den Fehler.

    Sonst misst jeder der Dutzenden Tests einer Datei nach einem Fehlschlag erneut (bis 4 Chrome-Läufe je Test) und verschärft die Last."""
    ergebnis = []

    @functools.wraps(messen_einmal)
    def messen():
        """Ergebnis der ersten Messung (oder deren Fehler) für alle weiteren Aufrufe."""
        if not ergebnis:
            try:
                ergebnis.append((True, messen_einmal()))
            except Exception as fehler:  # noqa: BLE001 - jeder Fehler gilt für alle Tests der Datei (Strg+C nicht)
                ergebnis.append((False, fehler))
        ok, wert = ergebnis[0]
        if ok:
            return wert
        raise wert
    return messen
