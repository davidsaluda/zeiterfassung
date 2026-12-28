# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Kleine Hilfen, die viele Tests brauchen (vorher je Datei kopiert): Dateien des Repos lesen, JavaScript in Node ausführen, freien Anschluss holen."""
import contextlib
import functools
import hashlib
import http.client
import json
import os
import random
import socket
import sqlite3
import subprocess
import time
import urllib.error
import urllib.request

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WANDUHR_OHNE_VERSATZ = "function wanduhr(jetzt = new Date()) { return jetzt; }"     # für Node-Auszüge: Wanduhr des Dienstes = Uhr des Geräts, kein Versatz bekannt
WEB = ("app", "web")


def quelle_lesen(*teile: str) -> str:
    """Text (UTF-8) einer Datei; teile relativ zum Stammordner des Repos (auch „ordner/datei“ in einem Teil)."""
    with open(os.path.join(WURZEL, *teile), encoding="utf-8") as f:
        return f.read()


def web_lesen(*teile: str) -> str:
    """Text (UTF-8) einer Datei unter app/web, ohne das Zusammenfassen von webtext.lesen („app.js“ ist hier nur die eine Datei)."""
    return quelle_lesen(*WEB, *teile)


def node_json(programm: str, letzte_zeile: bool = False):
    """Führt programm in Node aus (über stdin: Windows begrenzt die Befehlszeile auf 32767 Zeichen) und liest die Ausgabe als JSON.
    letzte_zeile: nur die letzte Zeile lesen (davor darf das Programm anderes ausgeben); sonst muss die ganze Ausgabe ein JSON-Wert sein.
    AssertionError mit der Fehlerausgabe von Node, wenn Node scheitert."""
    lauf = subprocess.run(["node", "-"], input=programm, capture_output=True, text=True, encoding="utf-8")
    if lauf.returncode:
        raise AssertionError(lauf.stderr)
    return json.loads(lauf.stdout.strip().splitlines()[-1] if letzte_zeile else lauf.stdout)


ANSCHLUSS_BELEGT = 10048                  # WSAEADDRINUSE beim Verbinden: Windows hat keinen freien kurzlebigen Anschluss (viele TIME_WAIT aus parallelen Läufen)
VERBINDEN_VERSUCHE = 40
VERBINDEN_PAUSE = 0.25                    # s; zusammen bis 10 s, so lange werden laufend alte TIME_WAIT frei


def _mit_neuversuch(verbinden):
    """Hüllt HTTPConnection.connect: Nur bei WinError 10048 bis VERBINDEN_VERSUCHE mal mit Pause erneut, danach der letzte Fehler;
    jeder andere Fehler geht sofort durch. Merkmal neuversuch verhindert doppeltes Einbauen (testhilfen und tests.testhilfen im selben Prozess)."""
    @functools.wraps(verbinden)
    def neu(self):
        """connect mit Neuversuch bei belegtem Anschluss."""
        for _ in range(VERBINDEN_VERSUCHE - 1):
            try:
                return verbinden(self)
            except OSError as fehler:
                if getattr(fehler, "winerror", None) != ANSCHLUSS_BELEGT:
                    raise
            time.sleep(VERBINDEN_PAUSE)
        return verbinden(self)
    neu.neuversuch = True
    return neu


def neuversuch_einbauen() -> None:
    """Baut den Neuversuch einmal je Prozess in http.client ein; gilt damit auch für urllib und HTTPS."""
    if not getattr(http.client.HTTPConnection.connect, "neuversuch", False):
        http.client.HTTPConnection.connect = _mit_neuversuch(http.client.HTTPConnection.connect)


neuversuch_einbauen()


def freier_anschluss() -> int:
    """Ein gerade freier Anschluss auf 127.0.0.1, nur ein Vorschlag: Bis zum Binden kann ihn ein anderer Prozess nehmen."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


JSON_KOPF = {"Content-Type": "application/json"}
ROH_LESEN = 64 * 1024


def json_anfrage(port: int, methode: str, pfad: str, daten=None, kopf: dict = None, timeout: int = 30) -> tuple:
    """Anfrage mit JSON-Kopf (kopf ergänzt Kopfzeilen) an 127.0.0.1:port; Rückgabe (Status, Antwort als Objekt)."""
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        c.request(methode, pfad, body=json.dumps(daten).encode() if daten is not None else None, headers={**JSON_KOPF, **(kopf or {})})
        r = c.getresponse()
        return r.status, json.loads(r.read())
    finally:
        c.close()


def json_aufruf(port: int, methode: str, pfad: str, daten=None) -> tuple:
    """Anfrage mit JSON-Kopf an 127.0.0.1:port; Rückgabe (Status, Kopfzeilen, Körper), auch bei HTTP-Fehlern."""
    req = urllib.request.Request(f"http://127.0.0.1:{port}{pfad}", method=methode,
                                 data=json.dumps(daten).encode() if daten is not None else None, headers=JSON_KOPF)
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()


def roh_senden(port: int, anfrage: bytes) -> bytes:
    """Schickt eine rohe Anfrage an 127.0.0.1:port und liest alles bis zum Schließen der Verbindung."""
    with socket.create_connection(("127.0.0.1", port), timeout=30) as s:
        s.sendall(anfrage)
        teile = []
        while chunk := s.recv(ROH_LESEN):
            teile.append(chunk)
    return b"".join(teile)


def geraet_anlegen(basis: str, name: str, passwort: str, dateiname: str) -> tuple:
    """Legt unter basis/name den Datenordner eines Geräts mit Datenbank dateiname und Sync-Passwort an; Rückgabe (Datenbank, Ordner)."""
    from daten import sicherung
    from daten.db import Db
    ordner = os.path.join(basis, name)
    os.makedirs(ordner)
    db = Db(os.path.join(ordner, dateiname), sicherung.geraet_lesen(ordner)["geraet"])
    sicherung.passwort_setzen(ordner, passwort)
    return db, ordner


def pruefsumme(db) -> str:
    """Prüfsumme aller Tabellen der Datenbank (Zeilen in fester Reihenfolge, unabhängig von der Ablage), um „Bestand unverändert“ zu belegen."""
    h = hashlib.sha256()
    with contextlib.closing(sqlite3.connect(db.pfad)) as c:
        for (name,) in c.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name").fetchall():
            h.update(name.encode())
            h.update(repr(sorted(c.execute(f'SELECT * FROM "{name}"').fetchall(), key=repr)).encode())
    return h.hexdigest()


def mutieren(rng: random.Random, roh: bytes) -> bytes:
    """Eine wiederholbare Beschädigung: Bits kippen, abschneiden, Zufallsbytes einfügen, Bereich nullen, Stück doppeln, Teile vertauschen."""
    n = len(roh)
    art = rng.randrange(7)
    if art == 0:
        b = bytearray(roh)
        for _ in range(rng.randint(1, 8)):
            b[rng.randrange(n)] ^= 1 << rng.randrange(8)
        return bytes(b)
    if art == 1:
        return roh[:rng.randrange(n)]
    if art == 2:
        k = rng.randrange(n)
        return roh[:k] + rng.randbytes(rng.randint(1, 200)) + roh[k:]
    if art == 3:
        k = rng.randrange(n)
        return roh[:k] + b"\x00" * rng.randint(1, 4096) + roh[k + rng.randint(0, 64):]
    if art == 4:
        k = rng.randrange(n)
        return roh[:k] + roh[k:k + rng.randint(1, 512)] * rng.randint(2, 20) + roh[k:]
    if art == 5:
        k, m = sorted((rng.randrange(n), rng.randrange(n)))
        return roh[:k] + roh[m:] + roh[k:m]
    return roh[:rng.randrange(n)] + rng.randbytes(rng.randint(0, 64))
