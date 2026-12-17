# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Weiterleitung des Anmeldedienstes an die Dienste der Personen (nur 127.0.0.1) samt Kopfzeilen und Körper.

Teil des Anmeldedienstes (Einstieg: anmeldedienst.py); bindet nichts aus app/ ein."""
import http.client
import io
import select
import socket
import time
import urllib.parse

import anmelde_grund
from anmelde_grund import CODE_KOPF, STUECK, Eingabefehler, _aktiver_admin
from anmelde_sitzungen import SITZUNG_COOKIE, SITZUNG_COOKIE_SICHER, PERSON_COOKIE, BEKANNT_COOKIE
from anmelde_betrieb import Tageszaehler


EIGENE_COOKIES = frozenset((SITZUNG_COOKIE, SITZUNG_COOKIE_SICHER, PERSON_COOKIE, BEKANNT_COOKIE))   # bleiben beim Anmeldedienst
PERSON_KOPF = "X-Zeiterfassung-Person"                     # Anzeigename (URL-codiert) auf Antworten mit Sitzung: die App zeigt dann „Abmelden“
BENUTZER_KOPF = "X-Zeiterfassung-Benutzer"                 # Benutzername (URL-codiert), damit die App ihn zum Ändern zeigen kann
MAIL_KOPF = "X-Zeiterfassung-Mail"                         # E-Mail-Adresse zum Anmelden (URL-codiert), nur wenn gesetzt: die App zeigt sie zum Ändern
ADMIN_KOPF = "X-Zeiterfassung-Admin"                       # "1", wenn die angemeldete Person Admin ist (die App zeigt dann die Verwaltung)
KOPF_DIENST = "X-Zeiterfassung-Anmeldedienst"
EIGENE_KOEPFE = frozenset(k.lower() for k in (PERSON_KOPF, BENUTZER_KOPF, MAIL_KOPF, ADMIN_KOPF, CODE_KOPF, KOPF_DIENST))   # kommen nie vom Dienst
NICHT_WEITERGEBEN = EIGENE_KOEPFE | {"server"}                 # Server nennt sonst, was der Dienst dahinter ist (z. B. „BaseHTTP Python/3.15.2“)
KOPF_GERAET_UNGUELTIG = "geraet-ungueltig"
WEITER_ZEIT = 300                                          # Sekunden für eine weitergeleitete Anfrage (große Exporte)
HOP_KOPF = frozenset({"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "proxy-connection", "te", "trailer",
                      "transfer-encoding", "upgrade"})
TEXT_NICHT_ERREICHBAR = "Der Dienst startet gerade. Bitte gleich noch einmal versuchen."
TEXT_GERAET_UNGUELTIG = "Dieses Gerät ist nicht mehr angemeldet. Bitte neu anmelden."
WARTE_PFADE = frozenset(("/api/stand/warten", "/api/ablage/warten"))   # Sofort-Sync: Der Dienst antwortet erst bei einer Änderung oder nach 25 s
LOG_ANTWORT_ABGEBROCHEN = "Anmeldedienst: Antwort der App abgebrochen ({fehler})"


def _ohne_hop(kopf: list) -> list:
    """Kopfzeilen ohne die hop-by-hop-Angaben (auch die, die Connection selbst nennt)."""
    weg = HOP_KOPF | {t.strip().lower() for n, w in kopf if n.lower() == "connection" for t in w.split(",")}
    return [(n, w) for n, w in kopf if n.lower() not in weg]


def getrennt(verbindung) -> bool:
    """Hat der Browser die Verbindung geschlossen? Lesbar mit 0 Bytes (Ende) oder ein Fehler (z. B. ConnectionResetError) gilt als getrennt,
    lesbare Daten nicht. Blockiert nie. Wie wecker.getrennt der App (der Anmeldedienst bindet nichts aus app/ ein). -> True, wenn getrennt."""
    try:
        lesbar, _, _ = select.select([verbindung], [], [], 0)
        return bool(lesbar) and verbindung.recv(1, socket.MSG_PEEK) == b""
    except (OSError, ValueError):
        return True


def dienst_koepfe(wert: str) -> dict:
    """Kopf des Dienstes mit dem Wert („anmeldung“ oder „geraet-ungueltig“) für eine 401."""
    return {KOPF_DIENST: wert}


def kopf_weitergeben(kopf: list, ohne_cookie: bool = False) -> list:
    """Kopfzeilen der Anfrage für den Unterprozess: Host, Origin und Co. unverändert (die Schutzprüfungen der App greifen so weiter),
    ohne hop-by-hop, ohne Content-Length (setzt der Anmeldedienst selbst), nie Authorization (Geräte-Schlüssel), nie EIGENE_KOEPFE (Person, Benutzer,
    Rolle, Code und Dienst meldet nur der Anmeldedienst selbst, _weiterleiten; ein Wert aus dem Browser wäre gefälscht) und ohne die Cookies des
    Anmeldedienstes. ohne_cookie: gar keine Cookies (Anfragen eines Geräts)."""
    aus = []
    for n, w in _ohne_hop(kopf):
        if n.lower() in ("content-length", "authorization") or n.lower() in EIGENE_KOEPFE or (ohne_cookie and n.lower() == "cookie"):
            continue
        if n.lower() == "cookie":
            w = "; ".join(c.strip() for c in w.split(";") if c.strip() and c.split("=", 1)[0].strip() not in EIGENE_COOKIES)
            if not w:
                continue
        aus.append((n, w))
    return aus


# Zugriffe der Geräte mit Geräte-Schlüssel auf /api/ablage, für alle Personen zusammen
GERAETE_ZAEHLER = Tageszaehler("Geräte-Ablage", ("abrufe", "schreibzugriffe", "abgewiesen"))


class _FristLeser(io.RawIOBase):
    """Liest für einen Handler vom Socket; solange sein Kopf noch nicht da ist, wartet jeder Schritt höchstens bis zur Frist
    (handler.kopf_ende), danach TimeoutError. Ein Wecker, der den Socket von außen schließt, weckt ein wartendes Lesen nicht auf jedem System."""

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


class WeiterleitungSeiten:
    """Teil von Handler: Weiterleitung an den Dienst der Person und an die Ablage der Geräte."""

    def _geraet_weiterleiten(self, person) -> None:
        """Anfrage eines Geräts: Host prüfen, ungültiger Schlüssel 401 (Kopf geraet-ungueltig, nie eine Sperre), sonst an den Dienst der Person
        ohne Authorization und Cookies und ohne Personen-Köpfe."""
        try:
            self._host_pruefen()
            if not person:
                raise Eingabefehler(TEXT_GERAET_UNGUELTIG, 401, dienst_koepfe(KOPF_GERAET_UNGUELTIG))
            self.pf.geraet_aktiv(person, self._bearer())
        except Exception:
            GERAETE_ZAEHLER.zaehlen("abgewiesen")
            raise
        GERAETE_ZAEHLER.zaehlen("abrufe" if self.command == "GET" else "schreibzugriffe")
        self._weiterleiten(person, geraet=True)

    def _weiterleiten(self, person: dict, mit_person: bool = False, geraet: bool = False) -> None:
        """Gibt die Anfrage an den Dienst der Person weiter und die Antwort Stück für Stück zurück (Status, Kopf ohne hop-by-hop, Körper).
        mit_person: Anzeigename, Benutzername und Admin-Merker als Kopf zurück (die App zeigt dann „Abmelden“ und die Verwaltung),
        dazu das Cookie einer verlängerten Sitzung; den Admin-Merker bekommt auch der Dienst (Update-Hinweis nur für Admins). geraet: Anfrage eines Geräts, keine Cookies an den Dienst."""
        if not self.pf.dienst_laeuft(person):
            raise Eingabefehler(TEXT_NICHT_ERREICHBAR, 502)
        pfad = self.path.split("?")[0]
        warte = pfad in WARTE_PFADE
        plaetze = self.server.warte_plaetze                  # einmal lesen: freigegeben wird, was belegt wurde
        platz = warte and plaetze.acquire(blocking=False)
        try:
            self._weiterleiten_an(person, mit_person, geraet, self.path if platz or not warte else pfad)
        finally:
            if platz:
                plaetze.release()

    def _weiterleiten_an(self, person: dict, mit_person: bool, geraet: bool, pfad: str) -> None:
        """Wie _weiterleiten, an pfad (Pfad samt Abfrage). Eine Warte-Anfrage über Server.warte_plaetze kommt ohne seit: Der Dienst antwortet
        dann sofort mit dem aktuellen Stand, die Verbindung schließt danach (HTTP/1.0) und hält keinen Platz."""
        koerper = self._koerper
        v = http.client.HTTPConnection("127.0.0.1", person["port"], timeout=WEITER_ZEIT)
        try:
            try:
                v.putrequest(self.command, pfad, skip_host=True, skip_accept_encoding=True)
                for n, w in kopf_weitergeben(self.headers.items(), ohne_cookie=geraet):
                    v.putheader(n, w)
                if mit_person:                                  # ausdrücklich auch "0": nur so nimmt der Dienst eine entzogene Rolle zurück
                    v.putheader(ADMIN_KOPF, "1" if _aktiver_admin(person) else "0")
                if koerper or self.command in ("POST", "PUT", "PATCH", "DELETE"):
                    v.putheader("Content-Length", str(len(koerper)))
                v.endheaders(koerper or None)
                abgebrochen = pfad.split("?")[0] in WARTE_PFADE and self._abbruch_vor_antwort(v.sock)
                r = None if abgebrochen else v.getresponse()
            except OSError:
                raise Eingabefehler(TEXT_NICHT_ERREICHBAR, 502)
            if abgebrochen:                                     # finally schließt die Verbindung zum Dienst: Er gibt seinen Platz sofort frei
                raise ConnectionAbortedError("Browser nicht mehr verbunden")
            self.send_response_only(r.status, r.reason)
            self.send_header("Server", self.version_string())   # eigener Name statt dem des Dienstes (NICHT_WEITERGEBEN)
            for n, w in _ohne_hop(r.getheaders()):
                if n.lower() not in NICHT_WEITERGEBEN:
                    self.send_header(n, w)
            if mit_person:
                self.send_header(PERSON_KOPF, urllib.parse.quote(person["anzeigename"]))
                self.send_header(BENUTZER_KOPF, urllib.parse.quote(person["benutzer"]))
                if isinstance(mail := person.get("mail"), str) and mail:   # von Hand eingetragenes Nicht-Text-Feld: Kopf weglassen statt Abbruch
                    self.send_header(MAIL_KOPF, urllib.parse.quote(mail))
                if _aktiver_admin(person):
                    self.send_header(ADMIN_KOPF, "1")
                for keks in self._verlaengerung().get("Set-Cookie", []):
                    self.send_header("Set-Cookie", keks)
            self.end_headers()
            self._koerper_weitergeben(r)
        finally:
            v.close()

    def _abbruch_vor_antwort(self, dienst) -> bool:
        """Wartet auf den Anfang der Antwort des Dienstes (Socket dienst) oder das Ende der Verbindung des Browsers, höchstens WEITER_ZEIT; ohne
        Takt, select weckt bei beidem. -> True, wenn der Browser zuerst geschlossen hat; schickt er Daten, wird er nicht weiter beobachtet."""
        try:
            lesbar, _, _ = select.select([dienst, self.connection], [], [], WEITER_ZEIT)
        except (OSError, ValueError):                       # Socket schon zu oder nicht beobachtbar: wie bisher auf die Antwort warten
            return False
        return dienst not in lesbar and self.connection in lesbar and getrennt(self.connection)

    def _koerper_weitergeben(self, r) -> None:
        """Reicht den Körper der Antwort Stück für Stück weiter. Bricht die App mittendrin ab (HTTPException, z. B. IncompleteRead), nur melden
        und die Verbindung schließen: Die Köpfe sind schon gesendet, eine zweite Antwort landete im Körper."""
        try:
            while self.command != "HEAD" and (stueck := r.read(STUECK)):
                self.wfile.write(stueck)
        except http.client.HTTPException as e:
            anmelde_grund.melden_gedrosselt(LOG_ANTWORT_ABGEBROCHEN.format(fehler=type(e).__name__))
            self.close_connection = True
