# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Weitere Anschlüsse einer lokalen App (aus server.py geschnitten, Runde 1.4): Dienst, Freigabe der Ablage auf FREIGABE_PORT (8793),
Freigabe der Oberfläche auf OBERFLAECHE_PORT (8794) und die eigenen Adressen. Tests binden die zwei Ports hier um:
Andere Dateien lesen sie nur als anschluesse.<Name>, nie über from-Import."""
import hashlib
import hmac
import io
import os
import secrets
import socket
import sys
import threading
import time
from collections import deque
from datetime import datetime
from http.server import ThreadingHTTPServer

from ausgabe import qr
from daten import sicherung
from routen.eingabe import MIT_ADRESSE, plattform

OBERFLAECHE_PORT = 8794                                    # Anschluss, auf dem die Desktop-Fassung ihre Oberfläche für das eigene Handy im selben Netz freigibt (nur mit Zugangsgeheimnis)
FREIGABE_PORT = sicherung.FREIGABE_PORT                    # 8793: Anschluss, auf dem eine lokale App als Speicherort für andere Geräte lauscht (nur die Ablage); Tests binden ihn hier um
KEIN_NETZ = "Dieses Gerät ist gerade in keinem Netz. Bitte WLAN oder VPN einschalten."   # Freigabe und Kopplung merken sich das Netz: ohne Netz abgelehnt
# Ohne Passwort nimmt die Ablage nichts an (ziele.schreiben_pruefen): 8793 öffnet darum nur mit Passwort (Nachprüfung 22.11.2026)
# Handys an 8794 (seit 10.12.2026, S5, Entscheidung des Entwicklers 09.12.2026): Der Code im QR gilt einmal und kurz; das Handy tauscht ihn gegen
# ein eigenes Cookie, in geraet.json steht nur dessen sha256. Gleitend: 7 Tage nach der letzten Nutzung, neu gesetzt höchstens einmal am Tag.
HANDY_CODE_DAUER = 10 * 60
HANDY_COOKIE_DAUER = 7 * 24 * 3600
HANDY_CODE_UNGUELTIG = "Dieser Code ist abgelaufen oder schon benutzt. Bitte am Rechner den neuen QR-Code scannen."
HANDY_VERLAENGERN = 24 * 3600
HANDY_HOECHSTDAUER = 30 * 24 * 3600                         # Fund 2 (16.12.2026): ab dem Einlösen („seit“) gilt ein Handy-Cookie höchstens so lange, auch gleitend; danach neu koppeln
HANDYS_MAX = 10                                            # mehr Handys hat niemand; das am längsten unbenutzte fällt weg
HANDY_NAMEN = (("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android-Handy"))   # aus dem User-Agent, nur grob (keine Kennung)
HANDY_NAME_SONST = "Browser"
HANDY_UNBEKANNT = "Dieses Handy ist nicht (mehr) verbunden"           # Entfernen eines Handys, das nicht (mehr) in der Liste steht
NETZE_MAX = 5                                              # so viele bestätigte Netze (zu Hause, VPN, Büro) merkt sich ein Gerät; das älteste fällt weg
_HANDY_SCHLOSS = threading.Lock()                          # Einlösen, Prüfen und Entfernen ändern dieselbe Liste
FREIGABE_OHNE_PASSWORT = "Erst ein Sync-Passwort festlegen. Ohne Passwort könnte jedes Gerät im Netz die Sync-Dateien ersetzen."


class Dienst(ThreadingHTTPServer):
    """HTTP-Server mit einem Thread je Verbindung."""
    daemon_threads = True
    request_queue_size = 128                               # Vorgabe wäre 5: Kommen mehr Anfragen im selben Augenblick, bricht Linux einzelne Verbindungen ab
    allow_reuse_address = os.name != "nt"                  # unter Windows dürften sich sonst zwei Programme denselben Port teilen (Anfragen landen dann beim falschen)

    def handle_error(self, request, client_address):
        """Trennt die Gegenseite eine wartende Verbindung, ist das kein Fehler des Dienstes: nichts ins Protokoll schreiben."""
        if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            super().handle_error(request, client_address)


ABLAGE_GLEICHZEITIG = 4                                    # 8793 ohne Zugangsgeheimnis: höchstens so viele Verbindungen zugleich (je bis 8 MB Körper, Fund 12)
ABLAGE_WARTEN = 5.0                                        # Sekunden, die eine weitere Verbindung auf einen Platz wartet (in der Warteschlange des Systems)
ABLAGE_ZEITLIMIT = 30                                      # Sekunden je Lesen auf 8793 (Socket-Zeitlimit): ein stummes Gerät hält einen Platz höchstens so lange
# Fund F1 (14.12.2026): Das Zeitlimit gilt je Lesen. Ein Gerät, das im Takt sendet (Keep-alive, Kopfzeilen tröpfchenweise), hielt Plätze sonst dauerhaft.
ABLAGE_FRIST = 120                                         # Sekunden je Verbindung insgesamt: 8 MB brauchen auch mit 1 Mbit/s nur rund 70 s, danach wird getrennt
ABLAGE_JE_GERAET = 2                                       # Plätze je Absender-Adresse: Ein Gerät allein belegt nie alle; ein Synchronisieren braucht nur eine Verbindung
ABLAGE_WARTEND_JE_GERAET = 32                              # weitere Verbindungen einer Adresse, die ohne Faden auf ihren Platz warten (viele gleichzeitige Anfragen eines Geräts); mehr: sofort zu
# 8794 (Fund 1, 16.12.2026): dieselben Plätze, Werte für die Oberfläche
OBERFLAECHE_GLEICHZEITIG = 32                              # Verbindungen zugleich (bis HANDYS_MAX Handys, je Seite einige Verbindungen)
OBERFLAECHE_JE_GERAET = 8                                  # je Adresse: ein Browser öffnet bis zu sechs Verbindungen, dazu Vorab-Verbindungen
OBERFLAECHE_WARTEND_JE_GERAET = 32                         # weitere Verbindungen einer Adresse, die ohne Faden warten
OBERFLAECHE_WARTEN = 5.0                                   # Sekunden, die eine weitere Verbindung auf einen Platz wartet
OBERFLAECHE_FRIST = None                                   # keine Frist je Verbindung: Keep-alive des eigenen Handys bleibt (Kopf-Frist und Zeitlimit genügen)
OBERFLAECHE_KOPF_FRIST = 10                                # Sekunden für Anfragezeile und Kopf der ersten Anfrage einer Verbindung zusammen
OBERFLAECHE_ZEITLIMIT_VORHER = 10                          # Sekunden je Lesen, bis ein gültiger Zugang da ist
OBERFLAECHE_ZEITLIMIT = 120                                # Sekunden je Lesen danach (wie die Oberfläche selbst)
_PLAETZE = threading.BoundedSemaphore                      # beim Laden gemerkt: Tests ersetzen „threading“ dieses Moduls
_SCHLOSS = threading.Lock
_WECKER = threading.Timer


class AblageDienst(Dienst):
    """Dienst für 8793: Jede Anfrage liest ihren Körper, bevor die Route den Ablage-Schlüssel prüft. Darum höchstens ABLAGE_GLEICHZEITIG Verbindungen
    zugleich, davon höchstens ABLAGE_JE_GERAET je Absender-Adresse. Weitere Verbindungen einer Adresse mit vollen Plätzen warten ohne Faden in ihrer
    eigenen Schlange (höchstens ABLAGE_WARTEND_JE_GERAET, je bis ABLAGE_WARTEN), damit die Annahme für andere Geräte nie auf sie wartet. Ist insgesamt
    kein Platz frei, wartet die Annahme bis ABLAGE_WARTEN und schließt die Verbindung sonst ohne Faden und ohne Lesen (ein Gerät im Netz kann so den
    Speicher nicht füllen, Debugging 08.12.2026). Jede Verbindung endet spätestens nach ABLAGE_FRIST und trägt nur eine Anfrage (_ablage_klasse)."""

    grenzen = "ABLAGE_"                                    # Vorsatz der Grenzen in diesem Modul (je Aufruf gelesen: Tests binden sie am Modul um)

    def _grenze(self, name: str):
        """Wert der Grenze name (z. B. „JE_GERAET“) für diesen Dienst aus den Konstanten mit dem Vorsatz grenzen."""
        return globals()[self.grenzen + name]

    def __init__(self, *a, **k):
        """Wie Dienst, dazu die Plätze, die belegten Plätze und die wartenden Verbindungen je Adresse."""
        super().__init__(*a, **k)
        self.plaetze = _PLAETZE(self._grenze("GLEICHZEITIG"))
        self.je_geraet = {}                                # Absender-Adresse -> belegte Plätze
        self.wartend = {}                                  # Absender-Adresse -> deque von (Verbindung, Absender, bis)
        self.geraete_schloss = _SCHLOSS()

    def process_request(self, request, client_address):
        """Volle Adresse: in ihre Schlange (oder zu, wenn die voll ist). Sonst mit freiem Platz insgesamt (höchstens ABLAGE_WARTEN gewartet) einen
        Faden starten, ohne Platz die Verbindung schließen."""
        adresse = client_address[0]
        with self.geraete_schloss:
            voll = self.je_geraet.get(adresse, 0) >= self._grenze("JE_GERAET")
            if voll:
                schlange = self.wartend.setdefault(adresse, deque())
                if len(schlange) < self._grenze("WARTEND_JE_GERAET"):
                    schlange.append((request, client_address, time.monotonic() + self._grenze("WARTEN")))
                    return
            else:
                self.je_geraet[adresse] = self.je_geraet.get(adresse, 0) + 1
        if voll:
            self.shutdown_request(request)
            return
        if not self.plaetze.acquire(timeout=self._grenze("WARTEN")):
            self._platz_abgeben(adresse)
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self.plaetze.release()
            self._platz_abgeben(adresse)
            raise

    def process_request_thread(self, request, client_address):
        """Wie ThreadingMixIn, je Verbindung mit Frist ABLAGE_FRIST. Danach übernimmt der Faden mit beiden Plätzen die nächste wartende Verbindung
        derselben Adresse; ohne eine gibt er die Plätze frei. Frist None (8794): ohne Wecker, Keep-alive bleibt offen."""
        try:
            while request is not None:
                frist = self._grenze("FRIST")
                wecker = _WECKER(frist, _trennen, (request,)) if frist else None
                if wecker:
                    wecker.daemon = True
                    wecker.start()
                try:
                    super().process_request_thread(request, client_address)
                finally:
                    if wecker:
                        wecker.cancel()
                request, client_address = self._naechste(client_address[0])
        finally:
            self.plaetze.release()

    def _naechste(self, adresse: str):
        """Die nächste noch nicht abgelaufene wartende Verbindung der Adresse (der Platz geht an sie über) -> (Verbindung, Absender); abgelaufene
        werden geschlossen. Ohne eine gibt sie den Platz der Adresse frei -> (None, None)."""
        weg, naechste = [], (None, None)
        with self.geraete_schloss:
            schlange = self.wartend.get(adresse) or deque()
            while schlange and naechste[0] is None:
                request, absender, bis = schlange.popleft()
                if bis < time.monotonic():
                    weg.append(request)
                else:
                    naechste = (request, absender)
            if not schlange:
                self.wartend.pop(adresse, None)
            if naechste[0] is None:                        # unter demselben Schloss: Sonst reihte die Annahme dazwischen eine Verbindung ein, die keiner übernimmt
                self._abziehen(adresse)
        for request in weg:
            self.shutdown_request(request)
        return naechste

    def _platz_abgeben(self, adresse: str) -> None:
        """Gibt einen Platz der Adresse frei (leere Einträge fallen weg, die Liste wächst nicht mit jedem Gerät). Ihre wartenden Verbindungen
        bleiben stehen, bis ein Faden dieser Adresse sie übernimmt oder service_actions sie nach ABLAGE_WARTEN schließt."""
        with self.geraete_schloss:
            self._abziehen(adresse)

    def _abziehen(self, adresse: str) -> None:
        """Zieht einen belegten Platz der Adresse ab; nur unter geraete_schloss."""
        rest = self.je_geraet.pop(adresse, 1) - 1
        if rest > 0:
            self.je_geraet[adresse] = rest

    def service_actions(self):
        """Je Runde der Annahme: wartende Verbindungen nach ABLAGE_WARTEN schließen, auch wenn ihre Adresse ihre Plätze lange hält."""
        jetzt, weg = time.monotonic(), []
        with self.geraete_schloss:
            for adresse, schlange in list(self.wartend.items()):
                while schlange and schlange[0][2] < jetzt:
                    weg.append(schlange.popleft()[0])
                if not schlange:
                    del self.wartend[adresse]
        for request in weg:
            self.shutdown_request(request)
        super().service_actions()

    def server_close(self):
        """Wie Dienst, schließt dazu die wartenden Verbindungen."""
        with self.geraete_schloss:
            weg = [eintrag[0] for schlange in self.wartend.values() for eintrag in schlange]
            self.wartend.clear()
        for request in weg:
            self.shutdown_request(request)
        super().server_close()


class OberflaecheDienst(AblageDienst):
    """Dienst für 8794 (Fund 1, 16.12.2026): Plätze gesamt und je Adresse wie 8793, aber mit den Grenzen OBERFLAECHE_* (ein Browser öffnet bis zu
    sechs Verbindungen) und ohne Frist je Verbindung (Keep-alive des eigenen Handys). Gegen tropfende Köpfe wirkt _OberflaecheZugang."""
    grenzen = "OBERFLAECHE_"


def _trennen(verbindung) -> None:
    """Frist um: beide Richtungen schließen; ein wartendes Lesen des Handlers endet damit sofort. Schon geschlossen: nichts zu tun."""
    try:
        verbindung.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass


class _EineAnfrage:
    """Für 8793: Jede Antwort trägt „Connection: close“, danach schließt der Handler die Verbindung (send_header merkt sich das).
    Keep-alive hielte sonst mit einer Anfrage je Zeitlimit einen Platz auf Dauer (Fund F1)."""

    def end_headers(self):
        """Hängt „Connection: close“ an, wenn die Antwort es nicht schon trägt (Fehler vor dem Körper), dann wie der Handler."""
        if not any(zeile.lower().startswith(b"connection:") for zeile in getattr(self, "_headers_buffer", [])):
            self.send_header("Connection", "close")
        self.close_connection = True
        super().end_headers()


class _FristLeser(io.RawIOBase):
    """Liest für einen Handler vom Socket; solange sein Kopf noch nicht da ist, wartet jeder Schritt höchstens bis zur Frist (handler.kopf_ende),
    danach TimeoutError (wie im Anmeldedienst). Ein Wecker, der den Socket von außen schließt, weckt ein wartendes Lesen nicht auf jedem System."""

    def __init__(self, handler):
        """Merkt den Handler (Socket und Frist)."""
        super().__init__()
        self.handler = handler

    def readable(self) -> bool:
        """Lesbar."""
        return True

    def readinto(self, puffer) -> int:
        """Liest höchstens len(puffer) Bytes -> Anzahl (0 am Ende). Nach der Frist für den Kopf TimeoutError."""
        frist = self.handler.kopf_ende
        if frist is not None:
            rest = frist - time.monotonic()
            if rest <= 0:
                raise TimeoutError("Kopf zu langsam")
            self.handler.connection.settimeout(min(rest, self.handler.timeout))
        return self.handler.connection.recv_into(puffer)


class _OberflaecheZugang:
    """Für 8794 (Fund 1): Die erste Anfrage einer Verbindung muss ihren Kopf binnen OBERFLAECHE_KOPF_FRIST schicken, und bis zu einem gültigen Zugang
    gilt je Lesen nur OBERFLAECHE_ZEITLIMIT_VORHER. Sonst hielte ein Gerät im Netz, das alle paar Sekunden ein Byte schickt, Fäden ohne Zugang fest."""
    timeout = None                                         # in _oberflaeche_bauen auf OBERFLAECHE_ZEITLIMIT_VORHER gesetzt
    kopf_ende = None                                       # Frist (monotonic) für Anfragezeile und Kopf; None, sobald der Kopf da ist

    def setup(self):
        """Wie üblich, aber gelesen wird über _FristLeser mit der Kopf-Frist."""
        super().setup()
        self.kopf_ende = time.monotonic() + OBERFLAECHE_KOPF_FRIST
        self.rfile = io.BufferedReader(_FristLeser(self))

    def parse_request(self):
        """Wie üblich; danach gilt das Zeitlimit je Lesen statt der Kopf-Frist."""
        ok = super().parse_request()
        self.kopf_ende = None
        self.connection.settimeout(self.timeout)
        return ok

    def _zugang_pruefen(self, methode: str, pfad: str) -> bool:
        """Wie üblich; mit gültigem Zugang gilt für diese Verbindung das Zeitlimit der Oberfläche (OBERFLAECHE_ZEITLIMIT)."""
        umgeleitet = super()._zugang_pruefen(methode, pfad)
        self.timeout = OBERFLAECHE_ZEITLIMIT
        self.connection.settimeout(self.timeout)
        return umgeleitet


_freigabe = {"dienst": None, "handler": None}               # handler: Klasse für 8793, gemerkt beim Einschalten (auch wenn der Anschluss zu bleibt), None nach dem Ausschalten
_FREIGABE_SCHLOSS = threading.Lock()                       # Schalter, Kopplung und Automatik öffnen und schließen 8793 aus verschiedenen Fäden


def freigabe_an(daten: str) -> bool:
    """True, wenn die Freigabe der Ablage (zweiter Anschluss) eingeschaltet ist und läuft."""
    return plattform() in MIT_ADRESSE and bool(sicherung.geraet_lesen(daten).get("freigabe")) and _freigabe["dienst"] is not None


def freigabe_schalten(h, an: bool, ausdruecklich: bool = False, adresse: str = "") -> None:
    """Zweiter Anschluss für die anderen Geräte im selben Netz (WLAN, VPN): Er kennt nur die Ablage der verschlüsselten Sync-Dateien,
    keine Oberfläche und keine Daten. Ohne Zugangsgeheimnis und ohne Adressliste, denn die anderen Geräte kennen beides nicht. OSError: Anschluss belegt.
    ausdruecklich: Die Person schaltet gerade ein (Schalter, Kopplung). Sonst (Start der App) öffnet der Anschluss nur in dem Netz, in dem sie ihn
    eingeschaltet hat: Ohne Anmeldung stünde er sonst in jedem Café- oder Hotel-WLAN offen. geraet.json „freigabe“: False (aus), die eigene Adresse
    beim Einschalten (an in diesem Netz) oder True (Netz unbekannt: nur aus einer älteren Fassung, denn ohne Netz lehnt das Einschalten ab (KEIN_NETZ)).
    True gilt als pausiert und wird nie still umgeschrieben: Der erste Start nach dem Update in einem fremden WLAN machte sonst dieses Netz zu
    „zu Hause“ (Entscheidung der Leitung, 19.11.2026). Erst das ausdrückliche Einschalten oder ein neues Koppeln merkt das Netz.
    Wechselt das Netz später, gleicht freigabe_angleichen den Anschluss an.
    adresse: beim ausdrücklichen Einschalten die eigene Adresse im Netz (netz_adresse, wird danach gemerkt); 8793 lauscht nur dort."""
    if an:
        _freigabe["handler"] = h
        if not ausdruecklich:
            g = sicherung.geraet_lesen(h.daten_ordner)
            adresse = _gemerkt_hier(g, _freigabe_gemerkt(g))
            if not adresse:
                return
    else:
        with _FREIGABE_SCHLOSS:                            # Ausschalten wirkt sofort: Ohne Handler öffnet auch die Automatik nicht mehr
            _freigabe["handler"] = None
    _dienst_schalten(an, adresse)


def freigabe_merken(daten: str, ip: str) -> None:
    """Gleich nach dem ausdrücklichen Schalten das Netz merken (ip, leer = aus) und als bestätigt eintragen, noch bevor ein späterer Teil der Anfrage scheitern kann:
    Offen beim alten Wert True folgte 8793 sonst dem Netz nicht mehr. OSError (geraet.json nicht schreibbar): 8793 wieder zu, Fehler weiter."""
    try:
        sicherung.geraet_aendern(daten, freigabe=ip or False)
        if ip:
            netz_bestaetigen(daten, ip)                     # ausdrücklich eingeschaltet: dieses Netz gilt als bestätigt
    except OSError:
        freigabe_schalten(None, False)
        raise


def freigabe_angleichen(daten: str) -> None:
    """Je Durchgang der Automatik: 8793 (Ablage) und 8794 (Oberfläche) offen genau dann, wenn dieses Gerät in dem Netz ist, in dem die Person
    die Freigabe eingeschaltet hat, und dann an genau dieser Adresse. So schließen sie bei laufender App im fremden Netz (Ruhezustand, Café)
    und öffnen zu Hause wieder, auch nach einem Start ohne Netz. geraet.json bleibt unverändert."""
    g = sicherung.geraet_lesen(daten)
    _angleichen(g, _freigabe_gemerkt(g), _freigabe, _dienst_schalten)
    _angleichen(g, g.get("oberflaeche"), _oberflaeche, lambda an, adresse: _oberflaeche_dienst(daten, an, adresse))


def _freigabe_gemerkt(g: dict):
    """Der gemerkte Wert der Freigabe (geraet.json „freigabe“), ohne Sync-Passwort aber False: Dann bleibt 8793 zu, der Merkwert bleibt stehen."""
    return g.get("freigabe") if g["schluessel"] else False


def _angleichen(g: dict, gemerkt, stand: dict, schalten) -> None:
    """Gleicht einen Anschluss (stand: _freigabe oder _oberflaeche) an das gemerkte Netz an; schalten(an, adresse) öffnet bzw. schließt ihn.
    Wert True (Netz unbekannt, ältere Fassung): nichts tun, pausiert bleibt zu, ein ausdrücklich geöffneter bleibt offen (Schalter und Kopplung
    öffnen erst und schreiben die Adresse danach, freigabe_merken). Lauscht er an einer anderen als der gemerkten Adresse, bindet er neu
    (Merkwert und Bindung gleich). Fiele das genau zwischen Öffnen und Merken, bindet der nächste Durchgang wieder an die neue Adresse.
    Belegter Anschluss: kein Fehler, der nächste Durchgang versucht es wieder."""
    if gemerkt is True or stand["handler"] is None:
        return
    soll = bool(_gemerkt_hier(g, gemerkt))
    try:
        schalten(soll, gemerkt)                            # tut nichts, wenn der Anschluss schon so steht
    except OSError:
        pass


def _dienst_schalten(an: bool, adresse: str = "") -> None:
    """Öffnet 8793 an der Adresse des Netzes mit dem gemerkten Handler (keiner: ausgeschaltet, bleibt zu) oder schließt ihn; unter Schloss,
    damit nie zwei Dienste entstehen und ein Ausschalten nicht überholt wird. Lauscht er schon an einer anderen Adresse, bindet er neu. Nur an dieser Adresse, nicht an allen: Über andere Adapter
    (VPN daneben, fremdes WLAN nach dem Aufwachen) ist er so nie erreichbar. OSError: Anschluss belegt oder Adresse nicht (mehr) da."""
    with _FREIGABE_SCHLOSS:
        _anschluss_schalten(_freigabe, an, adresse, lambda: AblageDienst((adresse, FREIGABE_PORT), _ablage_klasse(_freigabe["handler"])))


def _ablage_klasse(handler):
    """Handler für 8793: nur /api/ablage, eine Anfrage je Verbindung, ohne Hosts, ohne Zugangsgeheimnis, eigene gemerkte Antworten, kürzeres Zeitlimit ABLAGE_ZEITLIMIT
    (bei nur ABLAGE_GLEICHZEITIG Plätzen hielten stumme Verbindungen sonst bis zum Zeitlimit der Oberfläche alles zu)."""
    return type("A", (_EineAnfrage, handler), {"nur_ablage": True, "erlaubte_hosts": frozenset(), "zugang": "", "antworten": {}, "timeout": ABLAGE_ZEITLIMIT})


def _anschluss_schalten(stand: dict, an: bool, adresse: str, bauen) -> None:
    """Gemeinsamer Teil von 8793 und 8794, nur unter dem Schloss des Anschlusses: öffnet (bauen() -> neuer Dienst an adresse), schließt oder
    bindet neu, wenn er an einer anderen Adresse lauscht (Adresswechsel: sonst stünden gemerkte Adresse und Bindung auseinander, und die
    Person sperrte sich aus). Erst der neue, dann der alte zu: Scheitert der neue Bind, bleibt der alte offen. OSError: Anschluss belegt
    oder Adresse nicht (mehr) da."""
    alt = stand["dienst"]
    if an and stand["handler"] is not None and (alt is None or alt.server_address[0] != adresse):
        if not adresse:                                    # "" hieße für socket.bind alle Adressen
            raise OSError("Freigabe ohne Adresse im Netz")
        d = bauen()
        stand["dienst"] = d                                # erst eintragen, dann starten: _bearbeiten beantwortet nur Anfragen des eingetragenen Dienstes
        threading.Thread(target=d.serve_forever, daemon=True).start()
        _schliessen(alt)
    elif not an and alt is not None:
        stand["dienst"] = None
        _schliessen(alt)


def _schliessen(d) -> None:
    """Beendet einen Dienst (None: nichts zu tun)."""
    if d is not None:
        d.shutdown()
        d.server_close()


def _gemerkt_hier(g: dict, gemerkt) -> str:
    """Die gemerkte Adresse einer Freigabe (geraet.json „freigabe“ bzw. „oberflaeche“), wenn dieses Gerät gerade in dem Netz ist, in dem die
    Person sie eingeschaltet hat, und die Person dieses Netz bestätigt hat (_bestaetigt, seit 10.12.2026); sonst "". Wert True (Netz unbekannt)
    steht in keiner Adressliste, gilt also immer als anderes Netz (pausiert)."""
    return gemerkt if isinstance(gemerkt, str) and gemerkt in eigene_adressen() and _bestaetigt(g, gemerkt, router_kennung()) else ""


def _bestaetigt(g: dict, adresse: str, router: str) -> bool:
    """Hat die Person das Netz mit dieser eigenen Adresse und diesem Router bestätigt? Die Kennung muss gleich sein: Eine ohne Kennung bestätigte
    Adresse gilt nicht mehr, sobald die Kennung lesbar ist (die Karte fragt dann noch einmal und merkt sie), und eine mit Kennung bestätigte nicht,
    solange sie fehlt (Windows ohne ARP-Eintrag: lieber kurz zu als offen in einem fremden Netz)."""
    # shortcut: ohne Router-Kennung (Android) gilt nur die Adresse; ein fremdes Netz mit gleicher Adresse gilt dann als bestätigt.
    # Upgrade: Kennung auch dort, sobald ohne Zusatzrechte lesbar.
    return any(n.get("adresse") == adresse and (n.get("router") or "") == router
               for n in g.get("netze") or [] if isinstance(n, dict))


def router_kennung() -> str:
    """Kennung des Routers im aktuellen Netz (MAC des Gateways, 12 Hex-Zeichen), nur wo sie ohne Zusatzrechte lesbar ist: unter Windows aus der
    Routing- und ARP-Tabelle des Systems (iphlpapi per ctypes, es wird nichts gesendet). Sonst und bei jedem Fehler "": Dann zählt nur die Adresse."""
    if os.name != "nt":
        return ""
    try:
        return _router_kennung_windows()
    except (OSError, AttributeError, ValueError):
        return ""


def _router_kennung_windows() -> str:
    """Windows: Gateway der Route ins Netz (GetBestRoute, Zieladresse aus dem Dokumentationsbereich, nur nachgeschlagen) und dessen MAC aus der
    ARP-Tabelle (GetIpNetTable). "" ohne Gateway oder Eintrag."""
    import ctypes
    import struct

    class Route(ctypes.Structure):
        """MIB_IPFORWARDROW."""
        _fields_ = [(n, ctypes.c_ulong) for n in ("ziel", "maske", "regel", "gateway", "schnittstelle", "art", "herkunft", "alter", "as_nr", "m1", "m2", "m3", "m4", "m5")]

    class Nachbar(ctypes.Structure):
        """MIB_IPNETROW."""
        _fields_ = [("schnittstelle", ctypes.c_ulong), ("laenge", ctypes.c_ulong), ("mac", ctypes.c_ubyte * 8), ("adresse", ctypes.c_ulong), ("art", ctypes.c_ulong)]
    api, route = ctypes.windll.iphlpapi, Route()
    if api.GetBestRoute(struct.unpack("<I", socket.inet_aton("192.0.2.1"))[0], 0, ctypes.byref(route)) or not route.gateway:
        return ""
    groesse = ctypes.c_ulong(0)
    api.GetIpNetTable(None, ctypes.byref(groesse), False)
    puffer = ctypes.create_string_buffer(groesse.value)
    if groesse.value < 4 or api.GetIpNetTable(puffer, ctypes.byref(groesse), False):
        return ""
    anzahl = min(struct.unpack_from("<I", puffer, 0)[0], (groesse.value - 4) // ctypes.sizeof(Nachbar))
    treffer = [bytes(n.mac[:min(n.laenge, 8)]).hex() for n in (Nachbar * anzahl).from_buffer(puffer, 4) if n.adresse == route.gateway]
    return treffer[0] if treffer and len(treffer[0]) == 12 and treffer[0] != "0" * 12 else ""


def netz_frage(daten: str) -> bool:
    """Soll die Karte fragen „Ist das dein Heimnetz?“: Eine Freigabe (8793 oder 8794) ist für die Adresse eingeschaltet, die dieses Gerät gerade hat,
    aber das Netz ist nicht bestätigt (zum Beispiel ein fremdes WLAN mit derselben Adresse oder der erste Start nach dem Update)."""
    g = sicherung.geraet_lesen(daten)
    adressen = eigene_adressen()
    hier = [a for a in (_freigabe_gemerkt(g), g.get("oberflaeche")) if isinstance(a, str) and a in adressen]
    if not hier:
        return False                                       # der Router-Aufruf kostet unter Windows ≈ 20 ms: nur fragen, wenn eine Freigabe-Adresse passt
    router = router_kennung()
    return any(not _bestaetigt(g, a, router) for a in hier)


def netz_bestaetigen(daten: str, adresse: str = "") -> None:
    """Die Person bestätigt das aktuelle Netz (Antwort „Ja“ oder ausdrückliches Einschalten an adresse): Adresse und Router-Kennung merken,
    höchstens NETZE_MAX Netze (das älteste fällt weg). Ohne adresse die bevorzugte Adresse und jede gemerkte Freigabe-Adresse, die dieses Gerät
    gerade hat (wie netz_frage; mit VPN liegt die Freigabe sonst auf einer anderen Adresse als der bevorzugten). Ohne Netz: nichts."""
    g = sicherung.geraet_lesen(daten)
    vorhanden = eigene_adressen()
    kandidaten = [adresse] if adresse else [netz_adresse(), *(a for a in (_freigabe_gemerkt(g), g.get("oberflaeche")) if isinstance(a, str) and a in vorhanden)]
    router = router_kennung()
    neu = [{"adresse": a, "router": router} for a in dict.fromkeys(kandidaten) if a]
    if not neu:
        return
    alt = [n for n in g.get("netze") or [] if isinstance(n, dict) and n not in neu]
    sicherung.geraet_aendern(daten, netze=(alt + neu)[-NETZE_MAX:])


def freigabe_adressen() -> list:
    """Die Adresse, unter der die anderen Geräte 8793 gerade erreichen (nur die gebundene), leer, wenn er zu ist."""
    d = _freigabe["dienst"]
    return [f"http://{d.server_address[0]}:{FREIGABE_PORT}"] if d is not None else []


_oberflaeche = {"dienst": None, "handler": None}           # handler: wie bei 8793, damit die Automatik zu Hause wieder öffnen kann
_OBERFLAECHE_SCHLOSS = threading.Lock()                    # Schalter und Automatik öffnen und schließen 8794 aus verschiedenen Fäden


def oberflaeche_schalten(h, daten: str, an: bool, adresse: str = "") -> None:
    """Dritter Anschluss, nur Desktop-Fassung: die ganze Oberfläche für das eigene Handy im selben Netz (WLAN, VPN). Gedacht für iPhone und iPad:
    Safari lässt die Web-App nicht mit einem Rechner im Netz synchronisieren, kann seine Oberfläche aber öffnen. Zugang nur mit dem Geheimnis aus dem
    QR-Code (128 Bit, bleibt über Neustarts gleich, bis die Freigabe aus- und wieder eingeschaltet wird). Kein „App beenden“ und keine Einrichtung
    des Synchronisierens von dort. Die Verbindung ist nicht verschlüsselt, deshalb nur im eigenen Netz und nur an dessen Adresse.
    adresse: beim Einschalten durch die Person die eigene Adresse im Netz (die Route merkt sie in geraet.json „oberflaeche“). Leer (Start):
    die gemerkte, nur wenn das Gerät gerade in diesem Netz ist; sonst bleibt 8794 zu, bis freigabe_angleichen ihn dort öffnet.
    Wert True (ältere Fassung, Netz unbekannt): pausiert wie bei 8793, bis die Person neu einschaltet. OSError: Anschluss belegt."""
    if an:
        _oberflaeche["handler"] = h
        g = sicherung.geraet_lesen(daten)
        adresse = adresse or _gemerkt_hier(g, g.get("oberflaeche"))
        if not adresse:
            return
    else:
        with _OBERFLAECHE_SCHLOSS:                         # Ausschalten wirkt sofort: Ohne Handler öffnet auch die Automatik nicht mehr
            _oberflaeche["handler"] = None
    _oberflaeche_dienst(daten, an, adresse)


def handler_zurueckgeben(h, daten: str, gemerkt: dict) -> None:
    """Nach einem zurückgenommenen Schließen (Route gescheitert): 8793 und 8794 bekommen ihren Handler zurück, wenn gemerkt (geraet.json-Felder
    „freigabe“, „oberflaeche“ von vorher) sie eingeschaltet zeigt. Das Schließen nahm ihn weg, und die Automatik öffnete sonst erst nach einem
    Neustart der App wieder. Ohne Adresse: Sie öffnen nur im gemerkten Netz, wie beim Start. Ein belegter Anschluss bleibt still (nächster Durchgang)."""
    for name, schalten in (("freigabe", lambda: freigabe_schalten(h, True)), ("oberflaeche", lambda: oberflaeche_schalten(h, daten, True))):
        if gemerkt.get(name):
            try:
                schalten()
            except OSError:
                pass


def _oberflaeche_dienst(daten: str, an: bool, adresse: str = "") -> None:
    """Öffnet 8794 an der Adresse des Netzes mit dem gemerkten Handler (keiner: ausgeschaltet, bleibt zu), bindet neu oder schließt ihn;
    unter Schloss wie bei 8793. OSError: Anschluss belegt oder Adresse nicht (mehr) da."""
    with _OBERFLAECHE_SCHLOSS:
        _anschluss_schalten(_oberflaeche, an, adresse, lambda: _oberflaeche_bauen(daten, adresse))


def _oberflaeche_bauen(daten: str, adresse: str) -> Dienst:
    """Neuer Dienst für 8794 an der Adresse, mit Plätzen (OberflaecheDienst) und Kopf-Frist (_OberflaecheZugang). Den Zugang prüft der Handler über die
    Handys in geraet.json (handy_pruefen, handy_einloesen)."""
    return OberflaecheDienst((adresse, OBERFLAECHE_PORT), type("O", (_OberflaecheZugang, _oberflaeche["handler"]), {
        "fern": True, "erlaubte_hosts": frozenset(), "zugang": "handy", "antworten": {}, "timeout": OBERFLAECHE_ZEITLIMIT_VORHER}))


def oberflaeche_stand(daten: str):
    """-> None (aus) oder Adresse und QR-Code für das Handy und die Liste „Verbundene Handys“ (ohne Hash). Die Adresse enthält den Einmal-Code
    (handy_code): Nur die Desktop-Fassung selbst zeigt sie. Es ist die Adresse, an der 8794 lauscht, nicht die, die das System gerade vorzöge."""
    g, d = sicherung.geraet_lesen(daten), _oberflaeche["dienst"]
    if d is None or not g.get("oberflaeche"):
        return None
    ip, port = d.server_address[:2]
    adresse = f"http://{ip}:{port}/?z={handy_code(daten)}"
    return {"adresse": adresse, "qr": qr.svg(adresse, bezeichnung="QR-Code: diese Zeiterfassung am Handy öffnen"), "handys": handys(daten),
            "code_minuten": HANDY_CODE_DAUER // 60, "tage": HANDY_COOKIE_DAUER // 86400}


def _handy_hash(wert: str) -> str:
    """sha256 eines Handy-Cookies als Hex (nur das steht in geraet.json)."""
    return hashlib.sha256(wert.encode()).hexdigest()


def _handys_gelesen(g: dict) -> list:
    """Die gemerkten Handys aus geraet.json, deren Cookie noch gilt (zuletzt benutzt vor höchstens HANDY_COOKIE_DAUER Sekunden und eingelöst vor
    höchstens HANDY_HOECHSTDAUER, _seit_gilt); fehlt die Liste, passt ein Eintrag nicht oder ist er abgelaufen, fällt er weg (aus der Datei beim
    nächsten Schreiben der Liste)."""
    liste, jetzt = g.get("oberflaeche_handys"), time.time()
    if not isinstance(liste, list):
        return []
    felder = {"id": str, "hash": str, "name": str, "seit": str, "zuletzt": (int, float), "host": str}
    return [h for h in liste if isinstance(h, dict) and all(isinstance(h.get(k), t) for k, t in felder.items()) and jetzt - h["zuletzt"] <= HANDY_COOKIE_DAUER
            and _seit_gilt(h["seit"], jetzt)]


def _seit_gilt(seit: str, jetzt: float) -> bool:
    """Liegt das Einlösen („seit“, Ortszeit auf Minuten) höchstens HANDY_HOECHSTDAUER zurück und höchstens HANDY_VERLAENGERN in der Zukunft (Zeitumstellung,
    nicht verstellte Uhr)? Unlesbar: nein (das Handy koppelt neu)."""
    try:
        return -HANDY_VERLAENGERN <= jetzt - datetime.fromisoformat(seit).timestamp() <= HANDY_HOECHSTDAUER
    except (ValueError, OverflowError, OSError):
        return False


def handy_code(daten: str) -> str:
    """Der Einmal-Code für den QR: der gemerkte, solange er gilt, sonst ein neuer (gilt HANDY_CODE_DAUER Sekunden, steht in geraet.json
    „oberflaeche_zugang“ und „oberflaeche_code_bis“; die Datei liest nur der Besitzer)."""
    with _HANDY_SCHLOSS:
        g = sicherung.geraet_lesen(daten)
        if g.get("oberflaeche_zugang") and g.get("oberflaeche_code_bis", 0) > time.time():
            return g["oberflaeche_zugang"]
        code = secrets.token_hex(16)
        sicherung.geraet_aendern(daten, oberflaeche_zugang=code, oberflaeche_code_bis=time.time() + HANDY_CODE_DAUER)
        return code


def handy_einloesen(daten: str, code: str, host: str, user_agent: str = ""):
    """Tauscht den Einmal-Code gegen ein neues Handy-Cookie, gebunden an host (Adresse und Anschluss, über die das Einlösen ankam; handy_pruefen
    verlangt denselben). Der Code gilt danach nicht mehr. -> Cookie-Wert oder None (falsch, abgelaufen, schon benutzt). Höchstens HANDYS_MAX
    Handys; darüber fällt das am längsten unbenutzte weg."""
    with _HANDY_SCHLOSS:
        g = sicherung.geraet_lesen(daten)
        gemerkt, jetzt = g.get("oberflaeche_zugang") or "", time.time()
        if not (gemerkt and g.get("oberflaeche_code_bis", 0) > jetzt and isinstance(code, str) and code.isascii() and hmac.compare_digest(code, gemerkt)):
            return None
        wert = secrets.token_urlsafe(32)
        name = next((n for merkmal, n in HANDY_NAMEN if merkmal in user_agent), HANDY_NAME_SONST)
        neu = {"id": secrets.token_hex(4), "hash": _handy_hash(wert), "name": name, "seit": datetime.now().isoformat(timespec="minutes"), "zuletzt": jetzt,
               "host": host}
        liste = sorted(_handys_gelesen(g), key=lambda h: h["zuletzt"], reverse=True)[:HANDYS_MAX - 1] + [neu]
        sicherung.geraet_aendern(daten, oberflaeche_zugang="", oberflaeche_code_bis=0, oberflaeche_handys=liste)
        return wert


def handy_pruefen(daten: str, wert: str, host: str):
    """Gehört das Cookie zu einem verbundenen Handy, das es an diesem host eingelöst und in den letzten HANDY_COOKIE_DAUER Sekunden benutzt hat?
    Der Host bindet es an die Adresse: Bekommt ein anderes Gerät später die alte Adresse des Rechners, nützt ihm das mitgeschickte Cookie an der
    neuen nichts. -> None (nein), False (ja) oder
    True (ja, und das Cookie ist neu zu setzen: letzte Verlängerung länger als HANDY_VERLAENGERN her; „zuletzt“ ist dann jetzt)."""
    if not wert:
        return None
    gesucht, jetzt = _handy_hash(wert), time.time()
    with _HANDY_SCHLOSS:
        liste = _handys_gelesen(sicherung.geraet_lesen(daten))
        handy = next((h for h in liste if hmac.compare_digest(h["hash"], gesucht)), None)
        if handy is None or not hmac.compare_digest(handy["host"], host) or jetzt - handy["zuletzt"] > HANDY_COOKIE_DAUER:
            return None
        if jetzt - handy["zuletzt"] <= HANDY_VERLAENGERN:
            return False
        handy["zuletzt"] = jetzt
        sicherung.geraet_aendern(daten, oberflaeche_handys=liste)
        return True


def handys(daten: str) -> list:
    """Die verbundenen Handys für die Karte am Rechner: id, Name, seit, zuletzt (ISO); nie der Hash."""
    return [{"id": h["id"], "name": h["name"], "seit": h["seit"], "zuletzt": datetime.fromtimestamp(h["zuletzt"]).isoformat(timespec="minutes")}
            for h in _handys_gelesen(sicherung.geraet_lesen(daten))]


def handy_entfernen(daten: str, kennung) -> bool:
    """Nimmt ein Handy aus der Liste; sein Cookie gilt sofort nicht mehr. -> False, wenn es die Kennung nicht gibt."""
    with _HANDY_SCHLOSS:
        liste = _handys_gelesen(sicherung.geraet_lesen(daten))
        rest = [h for h in liste if h["id"] != kennung]
        if len(rest) == len(liste):
            return False
        sicherung.geraet_aendern(daten, oberflaeche_handys=rest)
        return True


def handys_vergessen(daten: str) -> None:
    """Neu einschalten: alle Handys und der Code fallen weg (ein alter QR-Code oder ein altes Cookie gilt nicht mehr)."""
    with _HANDY_SCHLOSS:
        sicherung.geraet_aendern(daten, oberflaeche_zugang="", oberflaeche_code_bis=0, oberflaeche_handys=[])


def netz_adresse() -> str:
    """Die Adresse, über die dieses Gerät gerade im Netz erreichbar ist; "" ohne Netz. Es wird nichts gesendet."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))                        # UDP ohne Senden: Das System nennt nur die Adresse, die es dafür nähme
            return s.getsockname()[0]
    except OSError:
        return ""


def eigene_adressen() -> list:
    """Die Adressen dieses Geräts im Netz (für die Anzeige, damit die anderen Geräte sie eintragen können). Es wird nichts gesendet."""
    gefunden = [netz_adresse()]
    if gefunden[0]:
        try:
            gefunden += [a[4][0] for a in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)]
        except OSError:
            pass
    return sorted({ip for ip in gefunden if ip and not ip.startswith("127.")})
