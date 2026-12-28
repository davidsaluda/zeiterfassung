# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Betrieb des Anmeldedienstes: Dienste der Personen starten und überwachen, /health, Tageszähler, Rechte der Datenordner, Notdienst.

Teil des Anmeldedienstes (Einstieg: anmeldedienst.py); bindet nichts aus app/ ein."""
import base64
import concurrent.futures
import contextlib
import hashlib
import http.client
import ipaddress
import json
import os
import pathlib
import re
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import anmelde_grund
from anmelde_grund import (
    PERSONEN_DATEI, PERSONEN_DATEI_ALT, ORDNER_RECHTE, AUSSTEHEND, FELD_LINK, SOCKET_ZEIT, SCHUTZ_KOPF, NOTDIENST_STIL, _aktiver_admin, _anschluss_frei,
    _freier_anschluss
)
from anmelde_sitzungen import _ausstehende
from anmelde_personen import _belegte_ports


# So meldet app/server.py, dass es seinen Anschluss gebunden hat. Als Bytes, weil „läuft“ je nach Kodierung der Pipe anders ankommt.
START_ZEILE = re.compile(rb"Zeiterfassung-App \S+ auf Port \d+")
HOST_ANGABE = re.compile(r"\[([^\]]+)\](?::[0-9]{1,5})?|([^:\[\]]+)(?::[0-9]{1,5})?")   # wie in app/server.py: [IPv6]:Anschluss oder Name/IPv4:Anschluss
GESUND_ZEIT = 3
GESUND_MERKEN = 3.0                                        # so lange gilt ein gutes /health (gegen viele Aufrufe ohne Anmeldung)
GESUND_SCHLECHT_MERKEN = 0.5                               # so lange gilt ein schlechtes (bremst das Start-Polling kaum)
START_WARTEN = 30.0                                        # so lange wartet das Anlegen, bis der neue Dienst antwortet
START_TAKT = 0.2
HOECHSTE_PAUSE = 60.0
HEALTH_MAX = 4096                                          # mehr liest der Anmeldedienst von /health eines Dienstes nicht
VERSION_MUSTER = re.compile(r"\d{8}\.\d{4}")             # Format von urheber.VERSION
HEALTH_ALTER_MAX_STUNDEN = 10**6                           # endliche Obergrenze: Infinity aus json.loads ergäbe ungültiges JSON in /health
HEALTH_OFFEN = ("ok", "version")                          # /health ohne Anmeldung: nur Status und Version (die braucht das Ausrollen)
NACHTSICHERUNG_MAX_STUNDEN = 36                            # Healthcheck (Befehl gesund): ältere Nachtsicherung = eine Nacht ausgefallen
PLATZ_MIN_PROZENT = 10                                     # Healthcheck: weniger freier Platz im Datenordner = unhealthy
UEBERSICHT = "{name} am {tag}: {zahlen}"                     # Tagesübersicht eines Tageszaehlers, nur Zahlen (wie app/daten/protokoll.py)
TAG_FORMAT = "%d.%m.%Y"
PROXY_KOEPFE = ("X-Forwarded-For", "Forwarded", "X-Real-IP")   # trägt eine Anfrage einen davon, kam sie über einen Proxy
STABIL = 60.0                                              # so lange lief ein Unterprozess ohne Absturz: Pause beginnt wieder klein
ENDE_WARTEN = 10
CSS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "anmeldedienst.css")
# gleicher Text wie app/server.py (der Anmeldedienst läuft ohne die App im Suchpfad): /data gehört noch root, seit 29.11.2026 läuft der Container ohne Root
TEXT_DATEN_GESPERRT = ("Die App kann ihre Daten nicht speichern: Der Datenordner ist nicht beschreibbar. Die Ordner gehören nicht dem Benutzer, "
                       "als der die App läuft. Abhilfe (einmal sudo chown am Server) steht in der Anleitung „Server (Docker)“, "
                       "Abschnitt „Ordner dem Benutzer geben“.")
NOTDIENST_CSP = f"default-src 'none'; style-src 'sha256-{base64.b64encode(hashlib.sha256(NOTDIENST_STIL.encode('utf-8')).digest()).decode()}'"
NOTDIENST_KOERPER_MAX = 64 * 1024                         # so viel liest der Notdienst von einer Anfrage, bevor er antwortet
NOTDIENST_SEITE = ('<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
                   '<meta name="color-scheme" content="dark"><title>Zeiterfassung</title><style>' + NOTDIENST_STIL + '</style></head>'
                   '<body><main><h1>Zeiterfassung</h1><p role="alert">{text}</p></main></body></html>')
LOG_DATEN_GESPERRT = ("Anmeldedienst: Ordner {ordner} nicht beschreibbar (Benutzer {benutzer}): Ordner und Dateien diesem Benutzer geben "
                      "(sudo chown -R {benutzer} <Ordner am Server>), dann neu starten. Anleitung „Server (Docker)“, Abschnitt „Ordner dem Benutzer geben“.")
# ohne os.getuid (Windows) gibt es weder uid noch chown: dann nur, wem der Ordner Schreibrechte geben muss (Fund 30.11.2026, vorher „Benutzer ?“)
LOG_DATEN_GESPERRT_OHNE_UID = ("Anmeldedienst: Ordner {ordner} nicht beschreibbar: dem Benutzer, unter dem die App läuft, Schreibrechte auf den Ordner "
                               "und seine Dateien geben (Windows: Eigenschaften, Sicherheit), dann neu starten.")
# Härtung H4 (Entscheidung des Entwicklers 14.12.2026): alter Bestand einmalig auf nur Besitzer, erst nach geprüfter Sicherung jeder Datenbank
RECHTE_MERKER = ".rechte-nur-besitzer"                     # im Ordner der Personenliste: Umstellung erledigt, nie wieder
RECHTE_ORDNER, RECHTE_DATEI = 0o700, 0o600
RECHTE_DATENBANKEN = ("zeiterfassung.db", "homeoffice.db")   # „homeoffice.db“: Name vor dem ersten Start einer neuen App-Fassung
RECHTE_SICHERUNG_ORDNER = "sicherung"                      # wie app/server.py SICHERUNG_ORDNER
RECHTE_TEIL = ".teil"                                      # Sicherung im Entstehen, erst nach der Prüfung umbenannt
RECHTE_SICHERUNG = "vor-rechten-{name}"                    # fester Name (kein Anwachsen bei jedem Start), passt nicht auf die Nachtsicherung (kein Aufräumen)
LOG_RECHTE_OHNE_SICHERUNG = ("Anmeldedienst: Rechte nicht auf nur Besitzer umgestellt, Sicherung der Datenbank von {ordner} fehlgeschlagen ({fehler}). "
                             "Nichts geändert, nächster Versuch beim nächsten Start.")
LOG_RECHTE_TEILWEISE = ("Anmeldedienst: Rechte auf nur Besitzer umgestellt, {anzahl} Datei(en) oder Ordner nicht ({fehler}). "
                        "Nächster Versuch beim nächsten Start.")
LOG_NEUSTART_FEHLER = "Anmeldedienst: Neustart des Dienstes von {kennung} fehlgeschlagen ({fehler}), nächster Versuch folgt"
LOG_RECHTE_FERTIG = "Anmeldedienst: Datenordner, Datenbanken und Sicherungen nur noch für den Besitzer lesbar (Sicherung vorher geprüft)."


def _hosts(liste: str, port: int) -> list:
    """„name.example,127.0.0.1:{port}“ -> Liste der Host-Angaben; {port} ist der äußere Anschluss des Anmeldedienstes."""
    return [h.strip().lower().replace("{port}", str(port)) for h in (liste or "").split(",") if h.strip()]


def ip_oder_localhost(host: str) -> bool:
    """Ist die Host-Angabe (mit oder ohne Anschluss) eine IP-Adresse oder „localhost“? Ein anderer Name kann per DNS auf eine fremde Seite
    zeigen (DNS-Rebinding), eine IP und localhost nicht. Wie _ist_ip und _ist_localhost in app/server.py."""
    teile = HOST_ANGABE.fullmatch(host)
    if not teile:
        return False
    if teile.group(2) == "localhost":
        return True
    try:
        ipaddress.ip_address(teile.group(1) or teile.group(2))
        return True
    except ValueError:
        return False


# Umgebung, die die Dienste der Personen erben: HO_* (Einstellungen der App), Python, Sprache, Zeitzone, Suchpfad und was Python unter Windows zum Start braucht
KIND_UMGEBUNG = frozenset({"PATH", "TZ", "LANG", "LANGUAGE", "HOME", "TMPDIR", "TEMP", "TMP", "SYSTEMROOT", "WINDIR", "SSL_CERT_FILE", "SSL_CERT_DIR"})
KIND_UMGEBUNG_VORSATZ = ("HO_", "PYTHON", "LC_")


def umgebung(person: dict, hosts: str, aussen_port: int) -> dict:
    """Umgebung für den Dienst einer Person. Eine leere Host-Liste bleibt leer (der Anmeldedienst lässt dann selbst nur IP-Adressen und localhost
    durch, auch am internen Anschluss); sonst kommen der Anschluss des Dienstes
    (Gesundheitsprüfung des Anmeldedienstes) und, wenn eingetragen, der interne Anschluss ohne Anmeldung dazu. HO_PLATTFORM fällt weg: Der Dienst läuft als „server“ (auch /mobil/).
    HO_ANMELDEDIENST=1: Der Dienst glaubt den Admin-Kopf nur dann (Update-Hinweis nur für Admins, routen.eingabe.ANMELDEDIENST).
    Aus der eigenen Umgebung geht nur die Positivliste KIND_UMGEBUNG weiter (Fund 5, 16.12.2026): nie ANMELDEDIENST_INTERN_TOKEN oder andere Werte des Dienstes."""
    env = {k: v for k, v in os.environ.items() if k in KIND_UMGEBUNG or k.startswith(KIND_UMGEBUNG_VORSATZ)}
    env.pop("HO_PLATTFORM", None)
    liste = _hosts(hosts, aussen_port)
    if liste:
        liste.append(f"127.0.0.1:{person['port']}")
        if "intern" in person:
            liste.append(f"127.0.0.1:{person['intern']}")
    env.update(HO_DATEN=person["ordner"], HOST="127.0.0.1", PORT=str(person["port"]), HO_HOSTS=",".join(liste), HO_ANMELDEDIENST="1")
    return env


class BetriebTeil:
    """Teil von Anmeldedienst: Dienste der Personen starten, überwachen und beenden, Gesundheit."""

    def starten(self) -> None:
        """Räumt abgelaufene wartende Anlagen weg (danach erledigt das die Post stündlich) und startet die Dienste aller Personen aus der Liste."""
        self.aufraeumen()
        for person in list(self.personen):
            self._person_starten(person)

    def _starten(self, person: dict, vorher, neu_waehlen: bool = False) -> None:
        """Startet den unveränderten Dienst der Person, aber nur, wenn noch der Prozess vorher eingetragen ist (None: noch keiner).
        So startet eine Wache nichts neu, was inzwischen gestoppt (gesperrt, gelöscht) oder ersetzt wurde; nach dem Ende des Anmeldedienstes nie.
        Vorher bekommt die Person einen freien Anschluss, wenn ihrer belegt ist oder neu_waehlen gilt (der Dienst davor endete, bevor er sich
        meldete). Seine Ausgabe läuft über den Anmeldedienst (_ausgabe_weiterreichen)."""
        self._anschluss_sichern(person, neu_waehlen)
        with self.lock:
            if not self.halt.is_set() and self.prozesse.get(person["kennung"]) is vorher:
                env = umgebung(person, self.hosts_roh, self.httpd.server_address[1])
                prozess = subprocess.Popen([sys.executable, "-u", self.app], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                prozess.anschluss, prozess.gebunden = person["port"], threading.Event()
                self.prozesse[person["kennung"]] = prozess
                threading.Thread(target=_ausgabe_weiterreichen, args=(prozess,), daemon=True).start()

    def _anschluss_sichern(self, person: dict, neu_waehlen: bool = False) -> None:
        """Ist der Anschluss der Person belegt (ein anderer Anmeldedienst, ein fremdes Programm) oder gilt neu_waehlen, bekommt sie einen, den das
        System gerade frei vergibt, in der Liste und im Speicher. neu_waehlen auch bei freiem Anschluss: Endete der Dienst davor, bevor er sich
        meldete, streitet vielleicht ein anderer Anmeldedienst um denselben Anschluss. Steht sie nicht mehr in der Liste, bleibt er (ihr Dienst bekommt
        ihn dann nicht und erhält nichts). Ohne self.lock, weil das Ändern der Liste auf die Sperrdatei wartet."""
        if not neu_waehlen and _anschluss_frei(person["port"]):
            return
        with self.lock:
            laufend = _belegte_ports(self.personen)

        def umstellen(liste):
            """Gibt dem Eintrag der Person einen freien Anschluss, den keine andere Person nutzt -> der Eintrag oder None."""
            eintrag = next((p for p in liste["personen"] if p["kennung"] == person["kennung"]), None)
            if eintrag is not None:
                alle = _belegte_ports(liste["personen"]) | laufend
                neu = _freier_anschluss()
                while neu in alle:
                    neu = _freier_anschluss()
                eintrag["port"] = neu
            return eintrag
        eintrag = anmelde_grund._liste_aendern(self.liste, umstellen)
        if eintrag is not None:
            print(f"Anmeldedienst: Dienst von {person['kennung']} nutzt jetzt Anschluss {eintrag['port']} statt {person['port']}", flush=True)
            person["port"] = eintrag["port"]

    def _prozess(self, kennung: str):
        """Der Prozess, den dieser Anmeldedienst für die ID betreibt, oder None."""
        with self.lock:
            return self.prozesse.get(kennung)

    def _wache(self, person: dict) -> None:
        """Wartet auf das Ende des Unterprozesses und startet ihn neu; stürzt er schnell wieder ab, wird die Pause länger.
        Endet, sobald der Dienst gestoppt oder ersetzt ist, auch während der Pause. Scheitert ein Neustart (OSError, z. B. Datenträger voll),
        folgt nach der nächsten Pause ein neuer Versuch."""
        kennung, pause = person["kennung"], self.neustart_pause
        while not self.halt.is_set() and (prozess := self._prozess(kennung)) is not None:
            beginn = time.monotonic()
            prozess.wait()
            if self.halt.is_set() or self._prozess(kennung) is not prozess:
                return
            pause = self.neustart_pause if time.monotonic() - beginn >= STABIL else min(pause * 2, HOECHSTE_PAUSE)
            print(f"Anmeldedienst: Dienst von {kennung} beendet, Neustart in {pause:g} s", flush=True)
            # nach der Pause erneut prüfen: den Anschluss eines inzwischen neu gestarteten Dienstes hielte _anschluss_sichern für fremd belegt
            if self.halt.wait(pause) or self._prozess(kennung) is not prozess:
                return
            try:
                self._starten(person, prozess, neu_waehlen=not prozess.gebunden.is_set())
            except OSError as e:
                print(LOG_NEUSTART_FEHLER.format(kennung=kennung, fehler=type(e).__name__), flush=True)

    def dienst_starten(self, person: dict) -> None:
        """Nimmt die Person zu den laufenden und startet ihren Dienst (neu angelegt, wiederhergestellt, entsperrt); läuft er schon, nichts.
        self.personen ist der einzige Merker, geprüft und gesetzt in einem Zug: Zwei gleichzeitige Aufrufe starten nie zwei Dienste.
        Scheitert der Start, fällt die Person wieder heraus, damit ein späterer Versuch sie startet."""
        with self.lock:
            if any(p["kennung"] == person["kennung"] for p in self.personen):
                return
            self.personen.append(person)
        try:
            self._person_starten(person)
        except BaseException:
            with self.lock:
                self.personen = [p for p in self.personen if p is not person]
            raise

    def dienst_stoppen(self, kennung: str) -> None:
        """Stoppt den Dienst und den internen Anschluss der Person und beendet ihre Sitzungen (gesperrt, gelöscht). Wartet, bis der Prozess
        beendet ist, damit seine Dateien frei sind. Lässt sich die Sitzungsdatei nicht schreiben (OSError), enden Dienst und Anschluss trotzdem:
        Aus prozesse ist er schon heraus, niemand beendete ihn sonst noch."""
        with self.lock:
            self.personen = [p for p in self.personen if p["kennung"] != kennung]
            prozess, intern = self.prozesse.pop(kennung, None), self.intern.pop(kennung, None)
        try:
            self.sitzungen_beenden(kennung)
        finally:
            if intern:
                intern.shutdown()
                intern.server_close()
            if prozess:
                _prozesse_beenden([prozess])

    def aufraeumen(self) -> None:
        """Entfernt abgelaufene wartende Anlagen aus der Liste (nur wenn es welche gibt: sonst kein Schreiben)."""
        jetzt = time.time()
        if any(a.get(FELD_LINK, {}).get("bis", 0) <= jetzt for a in self.liste_gelesen().get(AUSSTEHEND, [])):
            with self.liste_lock:
                anmelde_grund._liste_aendern(self.liste, _ausstehende)

    def bereit(self, person: dict) -> None:
        """Wartet höchstens START_WARTEN, bis der eigene Dienst der Person erreichbar ist (_erreichbar)."""
        ende = time.monotonic() + START_WARTEN
        while not self._erreichbar(person) and time.monotonic() < ende and not self.halt.wait(START_TAKT):
            pass

    def beenden(self) -> None:
        """Nimmt keine Anfragen mehr an und beendet alle Unterprozesse (erst freundlich, dann hart)."""
        self.halt.set()
        with self.lock:
            dienste, prozesse = [self.httpd, *self.intern.values()], list(self.prozesse.values())
        for dienst in dienste:
            dienst.shutdown()
            dienst.server_close()
        _prozesse_beenden(prozesse)

    def dienst_laeuft(self, person: dict) -> bool:
        """Läuft der Dienst, den dieser Anmeldedienst für genau diese Person gestartet hat, und hat er ihren jetzigen Anschluss selbst gebunden
        (Startzeile in seiner eigenen Ausgabe)? Sonst geht nichts an den Anschluss: Dort könnte ein anderer Prozess lauschen, der ihn
        zwischen Probe und Start nahm; ein noch startender Dienst merkt das erst beim Binden."""
        with self.lock:
            prozess = self.prozesse.get(person["kennung"])
        return prozess is not None and prozess.poll() is None and prozess.gebunden.is_set() and prozess.anschluss == person["port"]

    def _erreichbar(self, person: dict) -> bool:
        """Hat der eigene Dienst der Person ihren Anschluss gebunden und antwortet er dort auf /health?"""
        return self.dienst_laeuft(person) and _gesund(person["port"])

    def gesundheit(self) -> dict:
        """/health aller laufenden Dienste, zusammengefasst (health_zusammenfassen): ok nur, wenn jeder erreichbar ist. /health ist ohne
        Anmeldung offen, darum fragt es alle Dienste gleichzeitig (höchstens GESUND_ZEIT, auch wenn mehrere hängen) und merkt sich ein gutes
        Ergebnis GESUND_MERKEN, ein schlechtes nur GESUND_SCHLECHT_MERKEN Sekunden (ein gerade startender Dienst ist bald sichtbar).
        Ohne Lock: im schlimmsten Fall fragen zwei Aufrufe gleichzeitig."""
        zeit, werte = self.gesund_merker
        if werte is not None and time.monotonic() - zeit < (GESUND_MERKEN if werte["ok"] else GESUND_SCHLECHT_MERKEN):
            return werte
        personen = list(self.personen)
        laufend = [p["port"] for p in personen if self.dienst_laeuft(p)]
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, len(laufend))) as pool:
            antworten = list(pool.map(_health_lesen, laufend))
        werte = health_zusammenfassen(antworten + [None] * (len(personen) - len(laufend)))
        self.gesund_merker = (time.monotonic(), werte)
        return werte

    def _laufend(self) -> set:
        """IDs der Personen, deren Dienst dieser Anmeldedienst betreibt."""
        with self.lock:
            return {p["kennung"] for p in self.personen}


def _prozesse_beenden(prozesse: list) -> None:
    """Beendet Unterprozesse erst freundlich, nach ENDE_WARTEN hart, und wartet auf ihr Ende."""
    for p in prozesse:
        p.terminate()
    for p in prozesse:
        try:
            p.wait(ENDE_WARTEN)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()


def _ausgabe_weiterreichen(prozess) -> None:
    """Reicht die Ausgabe des Dienstes ins eigene Protokoll weiter und setzt prozess.gebunden bei seiner Startzeile (START_ZEILE).
    Nur diese Zeile aus der eigenen Pipe zeigt sicher, dass der Anschluss ihm gehört: Ein anderer Prozess dort kann sie nicht schreiben."""
    with prozess.stdout:
        for zeile in prozess.stdout:
            if START_ZEILE.match(zeile):
                prozess.gebunden.set()
            with contextlib.suppress(OSError, ValueError):       # klemmt das eigene Protokoll, weiterlesen: sonst hinge der Dienst an der vollen Pipe
                print(zeile.decode("utf-8", "replace"), end="", flush=True)


def _gesund(port: int) -> bool:
    """Antwortet der Dienst auf diesem Anschluss mit 200 auf /health?"""
    return _health_lesen(port) is not None


def _health_lesen(port: int):
    """Antwort des Dienstes auf diesem Anschluss auf /health: bei 200 das JSON-Objekt (leer, wenn es keins ist), sonst None."""
    v = http.client.HTTPConnection("127.0.0.1", port, timeout=GESUND_ZEIT)
    try:
        v.request("GET", "/health")
        r = v.getresponse()
        if r.status != 200:
            return None
        try:
            d = json.loads(r.read(HEALTH_MAX))
        except ValueError:
            return {}
        return d if isinstance(d, dict) else {}
    except (OSError, http.client.HTTPException):         # auch ein fremder Dienst ohne gültiges HTTP gilt als nicht erreichbar
        return None
    finally:
        v.close()


def _zahl(wert, kleinste: float, groesste: float):
    """wert, wenn es eine Zahl (kein Wahrheitswert) zwischen kleinste und groesste ist, sonst None (auch NaN: jeder Vergleich ist falsch)."""
    return wert if isinstance(wert, (int, float)) and not isinstance(wert, bool) and kleinste <= wert <= groesste else None


def health_zusammenfassen(antworten: list) -> dict:
    """Fasst die /health-Antworten der Dienste (None = nicht erreichbar) zu einer zusammen, nie je Person: ok nur, wenn alle antworten;
    Version (nur im Format JJJJMMTT.HHMM), ältestes Alter der Nachtsicherung, kleinster freier Platz. Andere Felder und fremde Werte fallen weg:
    Am Anschluss könnte ein anderer Prozess antworten, und /health ist ohne Anmeldung lesbar."""
    da = [a for a in antworten if a is not None]
    versionen = [a.get("version") for a in da if isinstance(a.get("version"), str) and VERSION_MUSTER.fullmatch(a["version"])]
    alter = [x for a in da if (x := _zahl(a.get("alter_nachtsicherung_stunden"), 0, HEALTH_ALTER_MAX_STUNDEN)) is not None]
    platz = [x for a in da if (x := _zahl(a.get("platz_frei_prozent"), 0, 100)) is not None]
    return {"ok": len(da) == len(antworten), "version": versionen[0] if versionen else None,
            "alter_nachtsicherung_stunden": max(alter) if alter else None, "platz_frei_prozent": min(platz) if platz else None}


def health_ausfuehrlich(gegenstelle: str, weitergeleitet: bool, person, proxy_eingetragen: bool) -> bool:
    """Darf /health Alter der Nachtsicherung und freien Platz nennen? Ja für angemeldete, nicht gesperrte Admins und für Anfragen aus dem
    Container selbst: Gegenstelle Loopback, nicht weitergeleitet und ANMELDEDIENST_PROXY eingetragen. Ohne ihn kommt ein Proxy auf demselben
    Gerät (Host-Netz, ohne Docker) ebenfalls über Loopback und ist nicht sicher zu erkennen, dann lieber kurz.
    Eingaben: Adresse der Gegenstelle, ob die Anfrage über einen Proxy kam, Person der Sitzung (oder None), ob ANMELDEDIENST_PROXY gesetzt ist. Keine Fehler."""
    if _aktiver_admin(person):
        return True
    try:
        return proxy_eingetragen and not weitergeleitet and ipaddress.ip_address(gegenstelle).is_loopback
    except ValueError:
        return False


def gesund_urteil(werte: dict) -> bool:
    """Healthcheck des Containers (Befehl gesund) über die Antwort von /health: gesund, wenn alle Dienste antworten (ok), die Nachtsicherung
    höchstens NACHTSICHERUNG_MAX_STUNDEN alt ist und mindestens PLATZ_MIN_PROZENT frei sind. Fehlt ein Wert (None: noch keine Sicherung, weil
    keine Tage; Platz unlesbar; kurze Antwort), zählt er als gut: Eine neue Einrichtung bliebe sonst für immer unhealthy."""
    alter, platz = werte.get("alter_nachtsicherung_stunden"), werte.get("platz_frei_prozent")
    return bool(werte.get("ok")) and (alter is None or alter <= NACHTSICHERUNG_MAX_STUNDEN) and (platz is None or platz >= PLATZ_MIN_PROZENT)


class Tageszaehler:
    """Zählt Ereignisse je Art und schreibt beim ersten Ereignis eines neuen Tages eine Zeile mit den Zahlen des Vortags (UEBERSICHT), nie je
    Person, ohne Namen, Kennungen oder Pfade. Gleich wie protokoll.Tageszaehler der App (der Anmeldedienst importiert nichts aus app; Test prüft es)."""

    def __init__(self, name: str, arten: tuple):
        """name: Kopf der Zeile; arten: die gezählten Arten in der Reihenfolge der Zeile."""
        self.name, self.arten, self.tag, self.zahlen = name, arten, None, dict.fromkeys(arten, 0)
        self.schloss = threading.Lock()

    def zaehlen(self, art: str, heute=None) -> None:
        """Zählt ein Ereignis der Art art (eine aus arten) am Tag heute (ein datetime.date, Vorgabe: heute; ohne Import von datetime, den
        der Wächter der Importe nicht vorsieht). shortcut: die Übersicht des letzten Tages erscheint erst mit dem nächsten Ereignis; ein
        Zeitgeber lohnt erst, wenn das stört."""
        heute = heute.strftime(TAG_FORMAT) if heute else time.strftime(TAG_FORMAT)
        with self.schloss:
            if self.tag != heute:
                if self.tag is not None:
                    zahlen = ", ".join(f"{self.zahlen[a]} {a}" for a in self.arten)
                    print(UEBERSICHT.format(name=self.name, tag=self.tag, zahlen=zahlen), flush=True)
                self.tag, self.zahlen = heute, dict.fromkeys(self.arten, 0)
            self.zahlen[art] += 1


class BetriebSeiten:
    """Teil von Handler: /health und das Stylesheet der Anmeldeseiten."""

    def _health(self, person) -> None:
        """200, wenn alle Unterprozesse antworten, sonst 503; dazu die Version. Alter der Nachtsicherung und freien Platz (health_zusammenfassen)
        nur, wenn health_ausfuehrlich es erlaubt (aus dem Container selbst oder angemeldeter Admin)."""
        werte = self.pf.gesundheit()
        if not health_ausfuehrlich(self.client_address[0], self._weitergeleitet(), person, bool(self.pf.proxy)):
            werte = {name: werte[name] for name in HEALTH_OFFEN}
        self._json(200 if werte["ok"] else 503, werte)

    def _weitergeleitet(self) -> bool:
        """Kam die Anfrage über einen Proxy: vom eingetragenen ANMELDEDIENST_PROXY oder mit einem Kopf aus PROXY_KOEPFE?"""
        return self._vom_proxy() or any(self.headers.get(name) is not None for name in PROXY_KOEPFE)

    def _css(self, _person) -> None:
        """Die Gestaltung der eigenen Seiten."""
        with open(CSS, "rb") as f:
            self._antwort(200, f.read(), "text/css; charset=utf-8")


def _datenbank_sichern(db: str, ziel: str) -> None:
    """Kopiert db per SQLite-Backup (Quelle nur lesend geöffnet) erst nach ziel + RECHTE_TEIL, prüft die Kopie mit integrity_check
    und benennt sie dann um; nur für den Besitzer lesbar. Fehler (sqlite3.Error, OSError, Prüfung nicht ok) fliegen weiter, die halbe Kopie ist dann weg."""
    teil = ziel + RECHTE_TEIL
    try:
        quelle = sqlite3.connect(pathlib.Path(db).absolute().as_uri() + "?mode=ro", uri=True)
        try:
            kopie = sqlite3.connect(teil)
            try:
                quelle.backup(kopie)
                if kopie.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise sqlite3.DatabaseError("integrity_check")
            finally:
                kopie.close()
        finally:
            quelle.close()
        os.chmod(teil, RECHTE_DATEI)
        os.replace(teil, ziel)
    except BaseException:
        with contextlib.suppress(OSError):
            os.remove(teil)
        raise


def _datenbanken(wurzel: str):
    """Alle Datenbanken (Namen aus RECHTE_DATENBANKEN) unter wurzel, auch im Papierkorb; Links werden nicht verfolgt. -> Pfade."""
    for ort, _, dateien in os.walk(wurzel):
        yield from (os.path.join(ort, n) for n in dateien if n in RECHTE_DATENBANKEN and not os.path.islink(os.path.join(ort, n)))


def _rechte_sichern(wurzeln: list) -> "str | None":
    """Sichert jede Datenbank unter den Wurzeln nach <ihr Ordner>/sicherung/vor-rechten-<Name>. -> None, wenn alle gesichert und geprüft sind,
    sonst die Meldung für das Log (nur Ordnername und Fehlerart, kein Pfad)."""
    for wurzel in wurzeln:
        for db in _datenbanken(wurzel):
            ordner = os.path.dirname(db)
            try:
                os.makedirs(ziel := os.path.join(ordner, RECHTE_SICHERUNG_ORDNER), exist_ok=True)
                _datenbank_sichern(db, os.path.join(ziel, RECHTE_SICHERUNG.format(name=os.path.basename(db))))
            except (OSError, sqlite3.Error) as e:
                return LOG_RECHTE_OHNE_SICHERUNG.format(ordner=os.path.basename(ordner), fehler=type(e).__name__)
    return None


def _rechte_setzen(wurzel: str) -> list:
    """Stellt wurzel und alles darunter auf RECHTE_ORDNER bzw. RECHTE_DATEI, Inhalte bleiben. Links werden nie verfolgt (sonst träfe es Dateien
    außerhalb). -> Fehlerarten der Einträge, die sich nicht umstellen oder lesen ließen."""
    fehler = []
    for ort, _, dateien in os.walk(wurzel, onerror=lambda e: fehler.append(type(e).__name__)):   # Links auf Ordner betritt os.walk nicht
        for pfad, modus in [(ort, RECHTE_ORDNER)] + [(os.path.join(ort, n), RECHTE_DATEI) for n in dateien]:
            if os.path.islink(pfad):
                continue
            try:
                os.chmod(pfad, modus)
            except OSError as e:
                fehler.append(type(e).__name__)
    return fehler


def rechte_einschraenken(daten: str, wurzeln: list) -> list:
    """Härtung H4: stellt den Ordner der Personenliste (daten) und die Wurzeln (Personenordner, ihr gemeinsamer Ordner, Papierkorb) einmalig
    auf nur Besitzer (Ordner 0700, Dateien 0600). Vorher wird jede Datenbank darunter gesichert und geprüft; scheitert das, bleibt alles, wie es ist.
    Merker RECHTE_MERKER erst, wenn alles umgestellt ist. Nur unter POSIX aufrufen (dienst). -> Meldungen für das Log ohne Pfade; leer, wenn schon erledigt."""
    merker = os.path.join(daten, RECHTE_MERKER)
    if os.path.exists(merker):
        return []
    vorhanden = list(dict.fromkeys(os.path.normpath(w) for w in [daten, *wurzeln] if os.path.isdir(w)))
    if meldung := _rechte_sichern(vorhanden):
        return [meldung]
    if fehler := [f for wurzel in vorhanden for f in _rechte_setzen(wurzel)]:
        return [LOG_RECHTE_TEILWEISE.format(anzahl=len(fehler), fehler=", ".join(sorted(set(fehler))))]
    with open(merker, "w", encoding="utf-8"):
        pass
    os.chmod(merker, RECHTE_DATEI)
    return [LOG_RECHTE_FERTIG]


def ordner_beschreibbar(ordner: str) -> bool:
    """Echte Schreibprobe in ordner (legt ihn an, wenn er fehlt; vorhandene Personenlisten zum Anhängen öffnen). -> True oder False, nie ein Fehler."""
    try:
        os.makedirs(ordner, mode=ORDNER_RECHTE, exist_ok=True)
        with tempfile.TemporaryFile(dir=ordner):
            pass
        for name in (PERSONEN_DATEI, PERSONEN_DATEI_ALT):
            if os.path.exists(liste := os.path.join(ordner, name)):
                with open(liste, "ab"):
                    pass
    except OSError:
        return False
    return True


class Notdienst(BaseHTTPRequestHandler):
    """Antwort, solange ein Datenordner gesperrt ist: jede Anfrage (auch /health) 503 mit festem Text, ohne Pfad und ohne Fehlerdetails."""

    def antworten(self) -> None:
        """503 mit TEXT_DATEN_GESPERRT als kleine HTML-Seite. Einen kleinen Körper erst lesen: Ungelesene Daten ließen Windows die Verbindung
        hart abbrechen, bevor die Antwort ankommt. Ein großer oder kaputter bleibt ungelesen, die Verbindung endet danach."""
        try:
            kopf = getattr(self, "headers", None)           # fehlt bei einer kaputten Anfragezeile
            laenge = int(kopf.get("Content-Length") or 0) if kopf else 0
        except ValueError:
            laenge = -1
        if 0 < laenge <= NOTDIENST_KOERPER_MAX:
            self.rfile.read(laenge)
        elif laenge:
            self.close_connection = True
        inhalt = NOTDIENST_SEITE.replace("{text}", TEXT_DATEN_GESPERRT).encode("utf-8")   # replace statt format: der Stil enthält Klammern
        self.send_response(503)
        for name, wert in {**SCHUTZ_KOPF, "Content-Type": "text/html; charset=utf-8", "Content-Security-Policy": NOTDIENST_CSP,
                           "Content-Length": str(len(inhalt))}.items():
            self.send_header(name, wert)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(inhalt)

    do_GET = do_HEAD = do_POST = do_PUT = do_DELETE = antworten
    timeout = SOCKET_ZEIT                                  # eine langsame Verbindung hält keinen Thread beliebig lange
    server_version = "Zeiterfassung"                       # keine Python-Version in der Server-Kopfzeile
    sys_version = ""

    def send_error(self, code, message=None, explain=None) -> None:
        """Fremde Methoden (OPTIONS, PATCH, TRACE …) und kaputte Anfragezeilen: dieselbe Antwort statt der HTML-Seite von http.server."""
        self.close_connection = True
        self.antworten()

    def log_message(self, *a) -> None:
        """Kein Eintrag je Anfrage: die Meldung beim Start genügt."""


def log_daten_gesperrt(ordner: str) -> str:
    """Log-Zeile für den nicht beschreibbaren Ordner ordner: mit uid:gid und chown-Hinweis (Linux, Docker), ohne os.getuid der Satz zu den
    Schreibrechten. Der Pfad steht nur im Log, nie auf der Seite."""
    if getattr(os, "getuid", None) is None:
        return LOG_DATEN_GESPERRT_OHNE_UID.format(ordner=ordner)
    return LOG_DATEN_GESPERRT.format(ordner=ordner, benutzer=f"{os.getuid()}:{os.getgid()}")


def notdienst_oder_none(*ordner_und_anschluss) -> "ThreadingHTTPServer | None":
    """notdienst_oder_none(ordner…, port, host): alle Ordner beschreibbar -> None. Sonst je gesperrtem Ordner eine Meldung im Log
    und ein Notdienst auf host:port (statt eines Absturzes, sonst startete Docker den Container endlos neu)."""
    *ordner, port, host = ordner_und_anschluss
    gesperrt = [o for o in ordner if not ordner_beschreibbar(o)]
    if not gesperrt:
        return None
    for o in gesperrt:
        print(log_daten_gesperrt(o), flush=True)
    return ThreadingHTTPServer((host, port), Notdienst)
