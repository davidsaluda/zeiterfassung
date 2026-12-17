# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Wecker für den Sofort-Sync (Entscheidung des Entwicklers 16.12.2026): Jede Änderung der Datenbank (Db._geaendert) und jede Datei, die in einer
Ablage landet oder verschwindet (OrdnerZiel), meldet sich hier. Darauf warten die Routen GET /api/stand/warten und /api/ablage/warten (eine offene
Seite erfährt eine Änderung sofort statt nach SEITE_TAKT) und die Automatik (ruhen: synchronisiert kurz nach einer Änderung statt nach ihrem Takt).
Gilt je Prozess, also je Person (der Anmeldedienst startet für jede Person einen eigenen Dienst). Bindet nichts aus der App ein.
Bricht eine Seite ihre Warte-Anfrage ab, merkt warten das binnen VERBINDUNG_TAKT (getrennt) und gibt den Platz sofort frei."""
import collections
import threading
import time

WARTE_FRIST = 25.0                                         # Sekunden, die eine Warte-Anfrage höchstens offen bleibt (unter den Fristen von Browser und Proxy)
WARTE_PLAETZE = 4                                          # gleichzeitig wartende Anfragen je Prozess (je Person): mehrere Tabs und Geräte, aber keine Faden-Flut
MISSBRAUCH_GRENZE = 60                                     # Warte-Anfragen je MISSBRAUCH_FENSTER, darüber 429. Eine Seite fragt höchstens alle 2 s (5 je
                                                           # Fenster); bei mehr Seiten als Plätzen kreist das Verdrängen in diesem Takt: 60 lässt 12 Seiten zu
MISSBRAUCH_FENSTER = 10.0                                  # Sekunden
AUFWACHEN_NACH = 5.5                                       # Sekunden nach der letzten Meldung: bündelt Änderungen, länger als sync.EINGANG_BUENDELN
VERBINDUNG_TAKT = 0.5                                      # Sekunden: so oft sieht eine Warte-Anfrage nach, ob die Seite noch verbunden ist
BLICK = 1.0                                                # so oft sieht ruhen nach Halt und Meldung (die Automatik wartet auf ein threading.Event)

_BEDINGUNG = threading.Condition()
_zahl = 0                                                  # Meldungen seit dem Start
_wartende = []                                             # je wartender Anfrage ein Event „verdrängt“, die älteste zuerst
_anfragen = collections.deque()                            # Zeitpunkte der Warte-Anfragen im MISSBRAUCH_FENSTER


def melden() -> None:
    """Etwas hat sich geändert (Datenbank oder Ablage): weckt alle Wartenden."""
    global _zahl
    with _BEDINGUNG:
        _zahl += 1
        _BEDINGUNG.notify_all()


def zahl() -> int:
    """Anzahl der Meldungen seit dem Start (steigt mit jeder Meldung)."""
    return _zahl


def _platz_nehmen():
    """Unter _BEDINGUNG: Platz für eine neue Warte-Anfrage. Sind alle WARTE_PLAETZE belegt, endet die älteste sofort (verdrängt) und gibt ihren
    Platz ab; so wartet nie mehr als die Grenze und niemand bekommt einen Fehler. -> Event „verdrängt“ der neuen, oder None über
    MISSBRAUCH_GRENZE Anfragen im MISSBRAUCH_FENSTER (dann wird niemand verdrängt)."""
    jetzt = time.monotonic()
    while _anfragen and _anfragen[0] <= jetzt - MISSBRAUCH_FENSTER:
        _anfragen.popleft()
    if len(_anfragen) >= MISSBRAUCH_GRENZE:
        return None
    _anfragen.append(jetzt)
    if len(_wartende) >= WARTE_PLAETZE:
        _wartende.pop(0).set()
        _BEDINGUNG.notify_all()
    platz = threading.Event()
    _wartende.append(platz)
    return platz


def getrennt(verbindung) -> bool:
    """Hat die Gegenstelle die Verbindung geschlossen? Lesbar mit 0 Bytes (Ende) oder ein Fehler (z. B. ConnectionResetError, von außen
    geschlossener Socket) gilt als getrennt; lesbare Daten nicht. Schließt ein Client nur seine Schreibrichtung, gilt er ebenfalls als weg.
    verbindung: Socket ohne TLS (MSG_PEEK). Blockiert nie. -> True, wenn getrennt."""
    import select                                          # erst hier: Der Rechenkern der Web-App (Pyodide) lädt dieses Modul über db.py mit
    import socket
    try:
        lesbar, _, _ = select.select([verbindung], [], [], 0)
        return bool(lesbar) and verbindung.recv(1, socket.MSG_PEEK) == b""
    except (OSError, ValueError):
        return True


def warten(kennzeichen, seit, weg=None):
    """Wartet, bis kennzeichen() nicht mehr seit ist, höchstens WARTE_FRIST Sekunden; endet sofort mit dem aktuellen Stand, wenn eine neue Anfrage
    sie bei vollen Plätzen verdrängt. kennzeichen: liest den aktuellen Stand (ohne Schloss der Datenbank, wird nach jeder Meldung neu gelesen).
    weg: None oder Prüfung „Seite nicht mehr verbunden?“, alle VERBINDUNG_TAKT Sekunden (liest das Kennzeichen dabei nicht neu).
    -> aktueller Stand, oder None bei Missbrauch (mehr als MISSBRAUCH_GRENZE Anfragen im MISSBRAUCH_FENSTER, dann sofort).
    Fehler: ConnectionAbortedError, wenn weg() gilt; der Platz ist dann schon frei, eine Antwort hätte niemanden mehr."""
    with _BEDINGUNG:
        platz = _platz_nehmen()
    if platz is None:
        return None
    try:
        ende = time.monotonic() + WARTE_FRIST
        while True:
            gesehen = _zahl                                # vor dem Lesen merken: Eine Meldung währenddessen geht nicht verloren
            jetzt = kennzeichen()
            if jetzt != seit or ende <= time.monotonic() or platz.is_set():
                return jetzt
            _schlafen(gesehen, platz, ende, weg)
    finally:
        with _BEDINGUNG:
            if platz in _wartende:                         # verdrängt: Der Platz ist schon abgegeben
                _wartende.remove(platz)


def _schlafen(gesehen: int, platz: threading.Event, ende: float, weg) -> None:
    """Schläft bis zur nächsten Meldung, zur Verdrängung oder bis ende; mit weg im VERBINDUNG_TAKT, dazwischen ein Blick auf die Verbindung.
    Fehler: ConnectionAbortedError, wenn weg() gilt."""
    while True:
        with _BEDINGUNG:
            rest = ende - time.monotonic()
            if _zahl != gesehen or platz.is_set() or rest <= 0:   # verdrängt oder gemeldet während des Lesens: nicht mehr schlafen
                return
            _BEDINGUNG.wait(rest if weg is None else min(rest, VERBINDUNG_TAKT))
            if weg is None or _zahl != gesehen or platz.is_set():
                return
        if weg():
            raise ConnectionAbortedError("Seite nicht mehr verbunden")


def ruhen(halt: threading.Event, abstand: float, gesehen: int = None) -> bool:
    """Schlaf der Automatik: höchstens abstand Sekunden, nach einer Meldung nur noch bis AUFWACHEN_NACH nach der letzten. gesehen: zahl() zu Beginn
    des letzten Durchgangs (None: jetzt); was sich währenddessen gemeldet hat, weckt gleich. -> True, wenn halt gesetzt ist."""
    ende = time.monotonic() + abstand
    if gesehen is None:
        gesehen = _zahl
    elif gesehen != _zahl:
        gesehen, ende = _zahl, min(ende, time.monotonic() + AUFWACHEN_NACH)
    while not halt.wait(max(0.0, min(ende - time.monotonic(), BLICK))):
        if _zahl != gesehen:
            gesehen = _zahl
            ende = min(ende, time.monotonic() + AUFWACHEN_NACH)
        if time.monotonic() >= ende:
            return False
    return True
