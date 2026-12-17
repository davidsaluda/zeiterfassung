# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Golden Master der Routen: startet die App als eigenen Prozess mit fester Uhr und fester Demo und stellt ihr eine Liste von Anfragen.

Zwei Rollen in einer Datei, damit Erzeuger (erzeugen.py) und Test (test_altstand.py) genau dieselbe Abfrage benutzen:
- als Skript (`python dienst.py <datenordner> <plattform>`): die App auf einem freien Anschluss, Prüfdatensatz in der Datenbank,
  erste Zeile der Ausgabe ist der Anschluss. Welche App, bestimmt PYTHONPATH (heute `app`, beim Erzeugen der alte Stand).
- als Modul: abfragen(anfragen) startet je Plattform einen solchen Prozess und gibt Status und Form jeder Antwort zurück.
Die Uhr steht fest, weil Prognosen, Demo und Dateinamen sonst vom Tag des Laufs abhängen; die Version zählt nie mit."""
import concurrent.futures
import http.client
import json
import os
import subprocess
import sys
import tempfile
import threading

FEST = (2026, 11, 18, 10, 30)                           # feste Uhrzeit (wie pruef_design.py), ein Mittwoch
DEMO_SAMEN = "altstand"
GERAET = "00000000000000b1"                             # feste Gerätekennung des Test-Servers (sonst zufällig)
FREMDE_SEITE = "http://fremd.example"
ZU_GROSS = 9 * 1024 * 1024                              # über server.MAX_BODY (8 MB): angekündigt, nie gesendet
WERT_GRENZE = 450                                       # kleinere JSON-Antworten werden mit Wert festgehalten, größere nur mit ihrer Form
START_WARTEN = 60                                       # Sekunden bis der Prozess seinen Anschluss meldet
ANFRAGE_WARTEN = 60
PLATTFORMEN = ("server", "desktop", "android", "browser")
NUR_STATUS, OHNE_WERT = "status", "form"                # Feld „vergleich“ einer Anfrage
WOLKE = "wolke"                                         # Unterordner des Datenordners: Cloud-Ordner der Hülle (Android, Web-App) bzw. gewählter Ordner (Desktop)
WOLKE_ART = {"android": "drive", "browser": "browser"}  # HO_SICHERUNG_ART, wie die Hüllen sie setzen
FREMDE_UMGEBUNG = ("HO_SICHERUNG_ZIEL", "HO_SICHERUNG_ART", "HO_FENSTER", "HO_DATEN")   # aus dem Testprozess geerbt, verändern sonst die Antworten


def uhr_festhalten() -> None:
    """Ersetzt date.today, datetime.now und time.time durch FEST, bevor die App geladen wird (Vorbild: pruef_design.dienst)."""
    import datetime as d
    import time

    class Datum(d.date):
        """date mit fester Uhr."""
        @classmethod
        def today(cls):
            """Der feste Tag."""
            return cls(*FEST[:3])

    class Zeit(d.datetime):
        """datetime mit fester Uhr."""
        @classmethod
        def now(cls, tz=None):
            """Die feste Zeit, mit Zeitzone umgerechnet."""
            jetzt = cls(*FEST)
            return jetzt if tz is None else jetzt.astimezone(tz)

        @classmethod
        def today(cls):
            """Die feste Zeit."""
            return cls(*FEST)

    fest = d.datetime(*FEST).timestamp()
    d.date, d.datetime, time.time = Datum, Zeit, lambda: fest


def starten(daten: str, plattform: str) -> None:
    """Die App mit Prüfdatensatz starten, wie ihre Hülle es tut (Cloud-Ordner, „App beenden“, Tagessicherung), und den Anschluss als erste Zeile
    ausgeben. Läuft, bis der Prozess beendet wird."""
    wolke = os.path.join(daten, WOLKE)
    os.makedirs(wolke)
    for name in FREMDE_UMGEBUNG:
        os.environ.pop(name, None)
    os.environ.update(HO_PLATTFORM=plattform, HO_DEMO_SAMEN=DEMO_SAMEN)
    if plattform in WOLKE_ART:
        os.environ.update(HO_SICHERUNG_ZIEL=wolke, HO_SICHERUNG_ART=WOLKE_ART[plattform])
    uhr_festhalten()
    with open(os.path.join(daten, "geraet.json"), "w", encoding="utf-8") as f:
        json.dump({"geraet": GERAET, **({"ziel_ordner": wolke} if plattform == "desktop" else {})}, f)
    import pruefdaten
    import server
    ausgabe, sys.stdout = sys.stdout, open(os.devnull, "w")  # Protokoll der App (etwa „Nachtsicherung geschrieben“) nicht vor dem Anschluss
    httpd, db = server.erstellen(daten, 0)
    if plattform == "desktop":
        httpd.RequestHandlerClass.beenden = threading.Event().set     # wie desktop.py, ohne den Prozess zu beenden
    pruefdaten.befuellen(db)
    server.tagessicherung(db, daten)
    print(httpd.server_address[1], file=ausgabe, flush=True)   # die Leitung liest danach niemand, das Protokoll bleibt umgeleitet
    httpd.serve_forever()


# ---- Abfragen (läuft im Test oder im Erzeuger)

def form(w):
    """Die Form eines JSON-Werts: Objekte mit ihren Schlüsseln, Listen als Liste der verschiedenen Formen ihrer Einträge, sonst der Typname."""
    if isinstance(w, dict):
        return {k: form(v) for k, v in w.items()}
    if isinstance(w, list):
        formen = []
        for x in w:
            f = form(x)
            if f not in formen:
                formen.append(f)
        return formen
    return {bool: "bool", int: "int", float: "float", str: "str", type(None): "null"}[type(w)]


def _kopf(anfrage: dict) -> dict:
    """Kopfzeilen einer Anfrage nach ihrer Art: Demo-Cookie, fremde Seite, falscher Content-Type."""
    kopf = {"Content-Type": "text/plain" if anfrage.get("art") == "ohne-json" else "application/json"}
    if anfrage.get("art") == "demo":
        kopf["Cookie"] = "ho_demo=1"
    if anfrage.get("art") == "fremd":
        kopf["Origin"] = FREMDE_SEITE
    return kopf


def _koerper(anfrage: dict) -> bytes:
    """Der Anfragekörper: GET ohne, kaputtes JSON bei Art „kaputt“, sonst der Körper der Liste (Vorgabe {})."""
    if anfrage["methode"] == "GET":
        return b""
    if anfrage.get("art") == "kaputt":
        return b"{kaputt"
    return json.dumps(anfrage.get("koerper", {})).encode("utf-8")


def _senden(port: int, anfrage: dict) -> tuple:
    """Eine Anfrage an die App -> (Status, Kopfzeilen, Körper). Art „gross“ kündigt einen zu großen Körper an, ohne ihn zu senden."""
    verbindung = http.client.HTTPConnection("127.0.0.1", port, timeout=ANFRAGE_WARTEN)
    try:
        verbindung.putrequest(anfrage["methode"], anfrage["weg"])
        koerper = _koerper(anfrage)
        for k, v in _kopf(anfrage).items():
            verbindung.putheader(k, v)
        verbindung.putheader("Content-Length", str(ZU_GROSS if anfrage.get("art") == "gross" else len(koerper)))
        verbindung.endheaders(None if anfrage.get("art") == "gross" else koerper)
        r = verbindung.getresponse()
        return r.status, r.headers, r.read()
    finally:
        verbindung.close()


def ergebnis(status: int, kopf, roh: bytes, version: str, vergleich: str = "") -> dict:
    """Was festgehalten wird: Status, Content-Type, Content-Disposition, bei JSON die Form und bei kleinen Antworten ohne Version der Wert.
    vergleich: NUR_STATUS (Antwort hängt vom Rechner ab, z. B. installierte Browser), OHNE_WERT (Werte hängen an Dateizeiten), leer = alles."""
    e = {"status": status}
    if vergleich == NUR_STATUS:
        return e
    e.update(typ=kopf.get("Content-Type", ""), anhang=kopf.get("Content-Disposition", ""))
    if e["typ"].startswith("application/json"):
        w = json.loads(roh)
        e["form"] = form(w)
        if len(roh) <= WERT_GRENZE and version.encode() not in roh and vergleich != OHNE_WERT:
            e["wert"] = w
    return e


def _plattform_abfragen(plattform: str, anfragen: list) -> list:
    """Startet die App für eine Plattform in einem leeren Datenordner und stellt ihr die Anfragen nacheinander (Reihenfolge zählt: manche schreiben)."""
    skript = os.path.abspath(__file__)
    with tempfile.TemporaryDirectory() as daten, tempfile.TemporaryFile() as fehler:
        prozess = subprocess.Popen([sys.executable, skript, daten, plattform], stdout=subprocess.PIPE, stderr=fehler, text=True)
        try:
            wache = threading.Timer(START_WARTEN, prozess.kill)       # hängt die App vor der ersten Zeile, liefert readline nach dem Abbruch ""
            wache.start()
            zeile = prozess.stdout.readline()
            while zeile and not zeile.strip().isdigit():         # Meldungen der App vor dem Anschluss (etwa die Nachtsicherung) übergehen
                zeile = prozess.stdout.readline()
            wache.cancel()
            if not zeile.strip().isdigit():
                fehler.seek(0)
                raise RuntimeError(f"App ({plattform}) startet nicht: {fehler.read().decode(errors='replace')[-2000:]}")
            port = int(zeile)
            version = _senden(port, {"methode": "GET", "weg": "/api/version"})
            version = json.loads(version[2])["version"]
            return [ergebnis(*_senden(port, a), version, a.get("vergleich", "")) for a in anfragen]
        finally:
            prozess.kill()
            prozess.wait()
            prozess.stdout.close()


def abfragen(anfragen: list) -> list:
    """Alle Anfragen der Liste (je mit „plattform“) -> Ergebnisse in derselben Reihenfolge. Die Plattformen laufen gleichzeitig, je in eigenem Prozess."""
    je = {p: [a for a in anfragen if a["plattform"] == p] for p in PLATTFORMEN}
    with concurrent.futures.ThreadPoolExecutor(len(PLATTFORMEN)) as pool:
        fertig = {p: pool.submit(_plattform_abfragen, p, liste) for p, liste in je.items() if liste}
        antworten = {p: iter(f.result()) for p, f in fertig.items()}
    return [next(antworten[a["plattform"]]) for a in anfragen]


if __name__ == "__main__":
    starten(sys.argv[1], sys.argv[2])
