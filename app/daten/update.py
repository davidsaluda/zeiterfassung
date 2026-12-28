# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Update-Prüfung und Selbst-Update (funktionen.md 8.1; Ausnahme in CLAUDE.md „Selbst-Update“, Entscheidung des Entwicklers 08.12.2026, E1, E2, E4;
Schnittstelle U in tasks/schnittstelle-update.md).

Abfrage: Windows- und Android-App (seit 06.12.2026 auch der Server (Docker) für Admins) fragen RELEASE_API (nur GET, ohne Token, ohne Weiterleitung),
alle 30 Tage, mit Selbst-Update täglich. Gelesen werden tag_name und die Anhänge der eigenen Fassung.
Selbst-Update (nur Windows- und Android-App, ab Werk an, abschaltbar): paket_laden lädt die Datei der eigenen Fassung und ihre Signatur nach
<daten>/update/, nur von DOWNLOAD_HOSTS (jede Weiterleitung geprüft, höchstens MAX_WEITER, nur https), mit Größen- und Zeitgrenze. Gültig ist ein Paket
nur mit Ed25519-Signatur (signatur.py) eines Schlüssels aus release_schluessel() über nachricht(version, datei, sha256[, gueltig_bis]) und nur, wenn seine Version über der eigenen und der zuletzt installierten
liegt. Installiert wird beim nächsten Start (Windows: desktop.tauschen, Android: Hülle). Server (Docker) und Web-App: nur der Link.
Prüf-Spiegel: HO_UPDATE_SPIEGEL wirkt nur in der Prüfversion (VERSION == PRUEFVERSION) und nur auf 127.0.0.1 (Android-Emulator über adb reverse)."""
import base64
import hashlib
import json
import os
import re
import shutil
import stat
import sys
import tempfile
import time
import zipfile
from datetime import date, timedelta
from urllib.parse import urlsplit

from daten import konfig
from daten import sicherung
from daten import signatur
from urheber import PRUEFVERSION, VERSION

API_PFAD = "/repos/davidsaluda/zeiterfassung-app/releases/latest"
RELEASE_API = "https://api.github.com/repos/davidsaluda/zeiterfassung-app/releases/latest"
RELEASE_SEITE = "https://github.com/davidsaluda/zeiterfassung-app/releases/latest"     # nur als Link für die Person, die App ruft sie nie auf
DATEIEN = {"desktop": "Zeiterfassung-Windows.zip", "android": "Zeiterfassung-Android.apk",
           "server": "Zeiterfassung-Server-Docker.zip"}       # Namen der Release-Anhänge je Fassung (fertige_apps und weitergabe_bauen übernehmen sie)
SELBST = ("desktop", "android")                              # nur diese Fassungen installieren selbst
# „Jetzt aktualisieren“ (Entscheidung des Entwicklers 06.12.2026): nur ein Link auf die Datei des neuesten Release, die App lädt und installiert nichts
DOWNLOAD = {plattform: f"{RELEASE_SEITE}/download/{datei}" for plattform, datei in DATEIEN.items()}
HINWEIS = {"desktop": "App beenden, die Zip in einen neuen Ordner entpacken und dort Zeiterfassung.exe starten. Deine Daten bleiben.",
           "android": "Datei öffnen und Installieren tippen, nicht vorher deinstallieren. Deine Daten bleiben.",
           "server": "Vorher data/ und ablage/ sichern, dann app/ und anmeldedienst/ ersetzen. Anleitung im Wiki: „Server (Docker)“, Abschnitt „Neue Version installieren“."}   # wie die Anleitung im Wiki
ABSTAND = timedelta(days=30)                                 # Auftrag 19.11.2026: alle 30 statt 7 Tage
ABSTAND_AUTO = timedelta(days=1)                             # mit Selbst-Update täglich (E4)
VERSION_FORM = re.compile(r"\d{8}\.\d{4}", re.ASCII)          # wie urheber.VERSION (JJJJMMTT.HHMM): gleich lang, also als Text vergleichbar; ASCII: andere Ziffern lägen als Text über jeder Version
SHA256_FORM = re.compile(r"[0-9a-f]{64}", re.ASCII)            # SHA-256 als Text, wie _sha256 sie schreibt
TAG = re.compile(r"v?(" + VERSION_FORM.pattern + ")", re.ASCII)   # Form der Release-Tags (git: v20261118.1825)
MAX_ANTWORT = 256 * 1024                                     # längere Antworten gelten als unlesbar
ZEITLIMIT = 10                                               # Sekunden
ERGEBNIS_NEU, ERGEBNIS_AKTUELL, ERGEBNIS_FEHLER = "neu", "aktuell", "fehler"   # Antwort von jetzt_pruefen (Feld „ergebnis“ von POST /api/update/pruefen)
KOPF = {"Accept": "application/vnd.github+json", "User-Agent": "Zeiterfassung"}     # neutral: ohne Version, ohne Gerätekennung
KOPF_LADEN = {"Accept": "application/octet-stream", "User-Agent": "Zeiterfassung"}

# Grenzen des Selbst-Updates (Schnittstelle U, gemessen 08.12.2026: github.com leitet auf release-assets.githubusercontent.com weiter)
DOWNLOAD_HOSTS = frozenset({"github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"})
START_HOST = "github.com"                                    # browser_download_url aus der API
DOWNLOAD_PFAD = re.compile(r"/davidsaluda/zeiterfassung-app/releases/download/v(\d{8}\.\d{4})/([A-Za-z0-9.-]+)", re.ASCII)
MAX_WEITER = 3
MAX_PAKET = 64 * 1024 * 1024
MAX_SIG = 1024
MAX_URL = 2048
ZEITLIMIT_LESEN, ZEITLIMIT_GESAMT = 30, 600                  # Sekunden je Lesen, Sekunden je Datei
STUECK = 1 << 16
MAX_EINTRAEGE, MAX_ENTPACKT = 2000, 512 * 1024 * 1024         # Windows-Zip: Einträge, Bytes entpackt
ZIP_KOPF, ZIP_EXE = "Zeiterfassung/", "Zeiterfassung/Zeiterfassung.exe"
ORDNER, LEBENSZEICHEN, TEIL, SIG = "update", "lebenszeichen.json", ".teil", ".sig"
# Öffentlicher Schlüssel der Release-Signatur (werkzeuge/bauen/signieren.py anlegen). Leer: Das Schlüsselpaar ist noch nicht angelegt, dann
# installiert die App nichts selbst (nur Link) und release.py bricht beim Signieren ab.
OEFFENTLICH = bytes.fromhex("39bb2e3acaaa85cbfcf63086b0d285479af4cd8cefd0b0b0f84c48adf694be39")
# Notfall-Schlüssel für einen Schlüsselwechsel (Sicherheitsbericht 16.12., Punkt 12; Runbook ENTWICKLER „Schlüsselwechsel“). Vom Entwickler am
# 16.12.2026 angelegt, der private Teil liegt nur offline. Leer hieße: keiner eingetragen, es gälte nur OEFFENTLICH. Nie 32 Nullbytes als
# Platzhalter: ein Punkt kleiner Ordnung ließe Fälschungen zu.
NOTFALL = bytes.fromhex("29a39c4e96e5716909f07e94c678ea7607038945f7bfaeec2829afbc591647a9")
DATUM_FORM = re.compile(r"\d{4}-\d{2}-\d{2}", re.ASCII)       # „gültig bis“ nur als JJJJ-MM-TT (fromisoformat nähme auch Wochendaten)
GUELTIG_BIS = "gueltig-bis"                                  # optionale letzte Zeile der Nachricht und zweite Zeile der .sig: Signatur gilt bis einschließlich Tag
PRUEF_OEFFENTLICH = bytes.fromhex("d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a")   # RFC 8032 Testfall 1, öffentlich bekannt: nur Prüf-Spiegel
SPIEGEL, EIGENE, ANDROID_API = "HO_UPDATE_SPIEGEL", "HO_UPDATE_EIGENE", "HO_ANDROID_API"
SPIEGEL_HOSTS = frozenset({"127.0.0.1"})                   # nur der Rechner selbst; der Android-Emulator erreicht ihn über „adb reverse“ (keine Netzadressen im Quelltext)
STILL_AB_API = 31                                            # Android 12: setRequireUserAction (Beleg doku/update-beleg-0812)
FEHLER = {"netz": "Download nicht vollständig. Die App versucht es morgen wieder.", "groesse": "Das Paket ist zu groß.", "host": "Unerwartete Download-Adresse.",
          "signatur": "Die Signatur des Pakets passt nicht. Nicht installiert.",
          "zip": "Das Paket ist beschädigt.", "ordner": "Der Ordner der App ist nicht beschreibbar.", "start": "Die neue Version startete nicht. Die alte läuft wieder.",
          "abgebrochen": "Installation abgebrochen.", "android": "Android hat die Installation abgelehnt.",
          "tausch": "Installieren gescheitert. Die App versucht es morgen wieder.",
          "daten": "Die Daten liegen im Ordner der App. Bitte von Hand aktualisieren."}


class UpdateFehler(Exception):
    """Selbst-Update gescheitert. art: Schlüssel aus FEHLER, text: fester Text für die Oberfläche (keine internen Details)."""

    def __init__(self, art: str):
        """Merkt Art und Text."""
        super().__init__(art)
        self.art, self.text = art, FEHLER[art]


def _quelle() -> dict:
    """Woher die App fragt und lädt: GitHub, oder in der Prüfversion der lokale Spiegel aus HO_UPDATE_SPIEGEL (nur http auf SPIEGEL_HOSTS, ohne Pfad).
    Rückgabe: api, hosts, schemata, start_host, port_frei, schluessel (Tupel der öffentlichen Schlüssel der Signatur), spiegel (bool)."""
    spiegel = os.environ.get(SPIEGEL, "").strip().rstrip("/")
    if VERSION == PRUEFVERSION and spiegel:
        try:
            t = urlsplit(spiegel)
            lokal = t.scheme == "http" and t.hostname in SPIEGEL_HOSTS and t.port is not None and not t.path and not t.username and "@" not in t.netloc
        except ValueError:
            lokal = False
        if lokal:
            return {"api": spiegel + API_PFAD, "hosts": SPIEGEL_HOSTS, "schemata": {"http"}, "start_host": t.hostname, "port_frei": True,
                    "schluessel": (PRUEF_OEFFENTLICH,), "spiegel": True}
    return {"api": RELEASE_API, "hosts": DOWNLOAD_HOSTS, "schemata": {"https"}, "start_host": START_HOST, "port_frei": False,
            "schluessel": release_schluessel(), "spiegel": False}


def release_schluessel() -> tuple:
    """Die öffentlichen Release-Schlüssel, mit denen ein Paket signiert sein darf: OEFFENTLICH und, falls eingetragen, NOTFALL (nur volle 32 Byte)."""
    return tuple(k for k in (OEFFENTLICH, NOTFALL) if len(k) == signatur.LAENGE_SCHLUESSEL)


def spiegel_aktiv() -> bool:
    """Läuft diese Prüfversion gegen den lokalen Prüf-Spiegel?"""
    return _quelle()["spiegel"]


def eigene() -> str:
    """Die Version dieser App. Nur am Prüf-Spiegel aus HO_UPDATE_EIGENE (zwei Prüf-Fassungen haben sonst dieselbe Prüfversion)."""
    wert = os.environ.get(EIGENE, "")
    return wert if spiegel_aktiv() and VERSION_FORM.fullmatch(wert) else VERSION


def _anfrage(adresse: str) -> tuple:
    """Ein GET an „adresse“ ohne Weiterleitung, Kopf nur KOPF, höchstens MAX_ANTWORT + 1 Bytes gelesen. Rückgabe: (HTTP-Status, Bytes).
    Eine HTTP-Antwort mit Fehler (auch 3xx, weil nicht weitergeleitet wird) ergibt (Status, b""). Fehler: OSError, wenn keine Verbindung zustande kam."""
    import urllib.error
    import urllib.request                                    # nur hier gebraucht; die Browser-Fassung (Pyodide) lädt das Modul so nie

    class _KeinWeiter(urllib.request.HTTPRedirectHandler):
        """Folgt keiner Weiterleitung: urllib meldet die 3xx-Antwort dann als HTTPError."""
        def redirect_request(self, *a, **k):
            """Keine neue Anfrage an eine andere Adresse."""
            return None
    try:
        with urllib.request.build_opener(_KeinWeiter).open(urllib.request.Request(adresse, headers=KOPF, method="GET"), timeout=ZEITLIMIT) as antwort:
            return getattr(antwort, "status", 200), antwort.read(MAX_ANTWORT + 1)
    except urllib.error.HTTPError as e:                      # vor OSError: eine Fehlantwort kommt als Status zurück, pruefen versucht es morgen wieder
        return e.code, b""


def _json(roh: bytes):
    """Die Antwort von GitHub als dict oder None (zu lang, kein JSON, kein Objekt)."""
    if len(roh) > MAX_ANTWORT:
        return None
    try:
        d = json.loads(roh.decode("utf-8"))
    except (ValueError, RecursionError):                     # UnicodeDecodeError ist ein ValueError
        return None
    return d if isinstance(d, dict) else None


def tag_lesen(roh: bytes):
    """Die Versionsnummer aus der Antwort von GitHub: nur das Feld tag_name, Form TAG. Rückgabe: „JJJJMMTT.HHMM“ oder None (zu lang, kein JSON, anderes Format)."""
    d = _json(roh)
    tag = d.get("tag_name") if d else None
    m = TAG.fullmatch(tag) if isinstance(tag, str) else None
    return m[1] if m else None


def _anhang(assets, name: str):
    """Der Anhang „name“ aus assets mit gültiger Größe und Adresse, sonst None."""
    for a in assets if isinstance(assets, list) else ():
        if isinstance(a, dict) and a.get("name") == name:
            groesse, url = a.get("size"), a.get("browser_download_url")
            if isinstance(groesse, int) and not isinstance(groesse, bool) and groesse > 0 and isinstance(url, str) and len(url) <= MAX_URL:
                return a
    return None


def paket_aus(roh: bytes, version: str, plattform: str):
    """Paket der eigenen Fassung aus der Antwort: {"version", "datei", "groesse", "url", "sig_url", "sig_groesse", "sha256"} oder None
    (Server, Web-App, Anhang oder Signatur fehlt). Die Adressen werden erst beim Laden geprüft."""
    d, datei = _json(roh), DATEIEN.get(plattform) if plattform in SELBST else None
    paket, sig = (_anhang(d.get("assets"), datei), _anhang(d.get("assets"), datei + SIG)) if d and datei else (None, None)
    if not paket or not sig:
        return None
    digest = paket.get("digest") if isinstance(paket.get("digest"), str) else ""
    sha = digest[len("sha256:"):] if re.fullmatch(r"sha256:[0-9a-f]{64}", digest) else ""
    return {"version": version, "datei": datei, "groesse": paket["size"], "url": paket["browser_download_url"], "sig_url": sig["browser_download_url"],
            "sig_groesse": sig["size"], "sha256": sha}


def _datum(text):
    """Ein gespeichertes Datum (JJJJ-MM-TT) oder None, wenn es fehlt oder unlesbar ist."""
    try:
        return date.fromisoformat(text)
    except (TypeError, ValueError):
        return None


def faellig(g: dict, heute: date) -> bool:
    """True, wenn die Abfrage heute dran ist: eingeschaltet, heute noch kein Versuch, und die letzte gültige Antwort fehlt,
    ist mindestens ABSTAND (mit Selbst-Update ABSTAND_AUTO) alt oder liegt in der Zukunft (Uhr verstellt)."""
    if not g.get("update_pruefen", True) or g.get("update_versuch") == heute.isoformat():
        return False
    zuletzt = _datum(g.get("update_zuletzt"))
    abstand = ABSTAND_AUTO if g.get("update_auto") and art() != "link" else ABSTAND
    return zuletzt is None or zuletzt > heute or heute - zuletzt >= abstand


def pruefen(daten: str, heute: date, anfrage=_anfrage):
    """Fragt GitHub, wenn fällig, und merkt das Ergebnis in geraet.json. update_versuch = heute steht schon vor der Anfrage: Endet sie mit
    irgendeinem Fehler (OSError ohne Verbindung, aber auch http.client.IncompleteRead), fragt die App erst morgen wieder; der Fehler geht an den Aufrufer.
    Nur eine Antwort 200 mit gültigem tag_name setzt update_zuletzt, update_neueste und update_paket (Anhang der eigenen Fassung); nach einer
    Fehlantwort (503 o. ä.) fragt die App am nächsten Tag wieder (Debugging 29.11.2026). Rückgabe: hinweis() danach."""
    g = sicherung.geraet_lesen(daten)
    if not faellig(g, heute):
        return hinweis(g)
    _fragen(daten, heute, anfrage)
    return hinweis(sicherung.geraet_lesen(daten))


def jetzt_pruefen(daten: str, heute: date, anfrage=_anfrage) -> str:
    """Knopf „Jetzt auf Update prüfen“: fragt sofort, ohne Prüfabstand und auch bei ausgeschalteter Automatik (ein ausdrücklicher Wunsch der Person),
    dieselbe Adresse wie pruefen und merkt das Ergebnis genauso. Rückgabe: ERGEBNIS_NEU (GitHub meldet eine höhere als die eigene Version),
    ERGEBNIS_AKTUELL (auch eine schon installierte oder abgelehnte Version, wie stand().neuer) oder ERGEBNIS_FEHLER (keine Verbindung,
    Fehlantwort, unlesbarer Tag). Andere Fehler der Verbindung gehen an den Aufrufer."""
    tag = _fragen(daten, heute, anfrage)
    return ERGEBNIS_FEHLER if not tag else ERGEBNIS_NEU if _neuer(tag, sicherung.geraet_lesen(daten)) else ERGEBNIS_AKTUELL


def _fragen(daten: str, heute: date, anfrage):
    """Eine Abfrage an _quelle()["api"]: update_versuch = heute steht schon vorher, eine Antwort 200 mit gültigem tag_name setzt update_zuletzt,
    update_neueste und update_paket. Rückgabe: die gemeldete Version oder None (OSError ohne Verbindung, Fehlantwort, unlesbar)."""
    sicherung.geraet_aendern(daten, update_versuch=heute.isoformat())
    try:
        status, roh = anfrage(_quelle()["api"])
    except OSError:
        return None
    tag = tag_lesen(roh) if status == 200 else None
    if tag:
        sicherung.geraet_aendern(daten, update_zuletzt=heute.isoformat(), update_neueste=tag, update_paket=paket_aus(roh, tag, konfig.plattform()))
    return tag


def hinweis(g: dict):
    """Die neuere Version („JJJJMMTT.HHMM“), wenn die Prüfung an ist und GitHub eine neuere gemeldet hat, die nicht schon installiert oder
    abgelehnt ist (_neuer, wie der Knopf), sonst None."""
    neueste = g.get("update_neueste") or ""
    return neueste if g.get("update_pruefen", True) and _neuer(neueste, g) else None


def schalten(daten: str, an) -> dict:
    """Schalter „Nach einer neuen Version fragen“: nur True oder False (konfig.Meldung sonst). Die gemerkte neueste Version bleibt stehen,
    damit der Hinweis nach Aus und An gleich wieder erscheint (hinweis() blendet ihn bei Aus aus). Aus: Ein geladenes Paket wird verworfen
    (aus heißt auch: nichts installieren)."""
    if not isinstance(an, bool):
        raise konfig.Meldung("Update-Prüfung: an oder aus")
    if not an:
        _aufraeumen(daten)
        return sicherung.geraet_aendern(daten, update_pruefen=False, update_bereit=None)
    return sicherung.geraet_aendern(daten, update_pruefen=True)


def schalten_auto(daten: str, an) -> dict:
    """Schalter „Updates automatisch installieren“: nur True oder False (konfig.Meldung sonst). Aus: Ein geladenes Paket wird verworfen."""
    if not isinstance(an, bool):
        raise konfig.Meldung("Updates automatisch installieren: an oder aus")
    if not an:
        _aufraeumen(daten)
        return sicherung.geraet_aendern(daten, update_auto=False, update_bereit=None, update_fehler="")
    return sicherung.geraet_aendern(daten, update_auto=True)


def gemeldet(daten: str, version) -> dict:
    """Die Oberfläche hat „Neue Version installiert“ für diese Version gezeigt (konfig.Meldung bei anderer Form)."""
    if not isinstance(version, str) or not VERSION_FORM.fullmatch(version):
        raise konfig.Meldung("Version: JJJJMMTT.HHMM")
    return sicherung.geraet_aendern(daten, update_gemeldet=version)


def app_ordner():
    """Der Ordner der gebauten Windows-App (dort liegt Zeiterfassung.exe) oder None beim Arbeiten am Quelltext."""
    return os.path.dirname(os.path.abspath(sys.executable)) if getattr(sys, "frozen", False) else None


def kann_selbst() -> bool:
    """Kann diese App Pakete prüfen? OpenSSL mit Ed25519 da und ein öffentlicher Schlüssel eingetragen."""
    return signatur.verfuegbar() and bool(_quelle()["schluessel"])


def art() -> str:
    """Wie diese Fassung aktualisiert: "still" (Windows; Android ab API 31), "dialog" (Android darunter) oder "link" (Server, Web-App, Quelltext, ohne OpenSSL)."""
    plattform = konfig.plattform()
    if plattform not in SELBST or not kann_selbst() or (plattform == "desktop" and not app_ordner()):
        return "link"
    if plattform == "desktop":
        return "still"
    api = os.environ.get(ANDROID_API, "")
    return "still" if api.isdigit() and int(api) >= STILL_AB_API else "dialog"


def nachricht(version: str, datei: str, sha256hex: str, gueltig_bis: str = "") -> bytes:
    """Die signierte Nachricht: bindet Version, Dateiname und Inhalt (sonst ließe sich ein altes signiertes Paket unter neuem Tag ausliefern).
    gueltig_bis (JJJJ-MM-TT) hängt eine Zeile an, so lässt sich das Datum nicht abstreifen; ohne Datum bleibt sie byte-gleich zu alten Releases."""
    zusatz = f"{GUELTIG_BIS} {gueltig_bis}\n" if gueltig_bis else ""
    return f"zeiterfassung-update/1\n{version}\n{datei}\n{sha256hex}\n{zusatz}".encode("ascii")


def datum_bis(text):
    """„gültig bis“ als date, nur in der Form JJJJ-MM-TT mit ASCII-Ziffern und als echter Tag; sonst None."""
    return _datum(text) if isinstance(text, str) and DATUM_FORM.fullmatch(text) else None


def signatur_gilt(sig: bytes, version: str, datei: str, sha256hex: str, gueltig_bis="", heute: date = None) -> bool:
    """Gilt sig für dieses Paket? Ein Schlüssel der Quelle genügt (aktueller oder Notfall-Schlüssel). gueltig_bis: "" (alte Releases, gilt weiter)
    oder JJJJ-MM-TT, dann nur bis einschließlich diesem Tag (heute, Vorgabe date.today()). False bei unlesbarem Datum oder ohne passenden Schlüssel."""
    if gueltig_bis != "":
        bis = datum_bis(gueltig_bis)
        if bis is None or (heute or date.today()) > bis:
            return False
    text = nachricht(version, datei, sha256hex, gueltig_bis)
    return any(signatur.pruefen(k, sig, text) for k in _quelle()["schluessel"])


def _adresse_erlaubt(url: str, quelle: dict) -> bool:
    """Darf die App von dieser Adresse laden? Nur Schemata und Hosts der Quelle, ohne Benutzerangabe, bei GitHub ohne eigenen Anschluss."""
    if not isinstance(url, str) or len(url) > MAX_URL or any(z in url for z in "\\ \t\r\n"):
        return False
    try:
        t = urlsplit(url)
        anschluss = t.port
    except ValueError:
        return False
    return t.scheme in quelle["schemata"] and t.hostname in quelle["hosts"] and "@" not in t.netloc and (quelle["port_frei"] or anschluss is None)


def _download_erlaubt(url: str, version: str, quelle: dict, datei: str = None) -> bool:
    """Ist url die Adresse eines Anhangs genau dieser Version (Host START_HOST bzw. Spiegel, Pfad DOWNLOAD_PFAD, ohne Abfrage)? datei: erwarteter Name."""
    if not _adresse_erlaubt(url, quelle):
        return False
    t = urlsplit(url)
    m = DOWNLOAD_PFAD.fullmatch(t.path)
    return t.hostname == quelle["start_host"] and not t.query and not t.fragment and bool(m) and m[1] == version and (datei is None or m[2] == datei)


def _weiter_pruefen(ziel: str, zahl: int, quelle: dict) -> None:
    """Prüft die zahl-te Weiterleitung auf ziel. Fehler: UpdateFehler("host") bei mehr als MAX_WEITER oder nicht erlaubter Adresse."""
    if zahl > MAX_WEITER or not _adresse_erlaubt(ziel, quelle):
        raise UpdateFehler("host")


def _holen(url: str, ziel: str, groesse: int) -> None:
    """Lädt url nach ziel: erst „ziel.teil“, Länge genau groesse, erst danach umbenannt. Jede Weiterleitung geprüft (_weiter_pruefen).
    Fehler: UpdateFehler (host, groesse, netz); „.teil“ ist dann gelöscht."""
    import http.client
    import urllib.error
    import urllib.request
    quelle, teil = _quelle(), ziel + TEIL
    if not _adresse_erlaubt(url, quelle):                    # auch die Startadresse, nicht nur Weiterleitungen: vor jeder Verbindung
        raise UpdateFehler("host")

    class _Weiter(urllib.request.HTTPRedirectHandler):
        """Folgt Weiterleitungen nur auf erlaubte Adressen."""
        def redirect_request(self, anfrage, fp, code, msg, kopf, neu):
            """Prüft das Ziel, bevor urllib es anfragt; zählt die Weiterleitungen."""
            zahl = getattr(anfrage, "weiter", 0) + 1
            _weiter_pruefen(neu, zahl, quelle)
            weiter = super().redirect_request(anfrage, fp, code, msg, kopf, neu)
            if weiter is not None:
                weiter.weiter = zahl
            return weiter
    try:
        ende = time.monotonic() + ZEITLIMIT_GESAMT
        with urllib.request.build_opener(_Weiter).open(urllib.request.Request(url, headers=KOPF_LADEN), timeout=ZEITLIMIT_LESEN) as antwort, open(teil, "wb") as f:
            angekuendigt = antwort.headers.get("Content-Length")
            if angekuendigt is not None and angekuendigt.strip() != str(groesse):
                raise UpdateFehler(_laenge_fehler(angekuendigt, groesse))
            gelesen = 0
            while stueck := antwort.read1(min(STUECK, groesse + 1 - gelesen)):   # read1 liefert, was da ist: sonst wartete read auf volle Stücke, und die Gesamtfrist käme bei tröpfelnder Antwort nie dran
                gelesen += len(stueck)
                if gelesen > groesse:
                    raise UpdateFehler("groesse")
                if time.monotonic() > ende:
                    raise UpdateFehler("netz")
                f.write(stueck)
            if gelesen != groesse:
                raise UpdateFehler("netz")
        os.replace(teil, ziel)
    except UpdateFehler:
        _weg(teil)
        raise
    except (OSError, http.client.HTTPException, ValueError):  # urllib.error.URLError und Zeitüberschreitung sind OSError; abgebrochene Antwort: IncompleteRead
        _weg(teil)
        raise UpdateFehler("netz") from None


def _laenge_fehler(angekuendigt: str, groesse: int) -> str:
    """Fehlerart, wenn Content-Length nicht der Größe aus der API entspricht: länger "groesse", kürzer oder unlesbar "netz" (Fehlertabelle der Schnittstelle)."""
    wert = angekuendigt.strip()
    return "groesse" if wert.isascii() and wert.isdigit() and int(wert) > groesse else "netz"


def _weg(pfad: str) -> None:
    """Löscht eine Datei, wenn es sie gibt."""
    try:
        os.remove(pfad)
    except FileNotFoundError:
        pass


def _ordner(daten: str) -> str:
    """Der Zwischenordner <daten>/update."""
    return os.path.join(daten, ORDNER)


def _aufraeumen(daten: str) -> None:
    """Leert den Zwischenordner bis auf das Lebenszeichen. Eine gesperrte Datei (ein laufender Download hält sie unter Windows offen) bleibt stehen;
    der nächste Download räumt sie weg, und ohne update_bereit installiert nichts daraus."""
    ordner = _ordner(daten)
    for name in os.listdir(ordner) if os.path.isdir(ordner) else ():
        if name != LEBENSZEICHEN:
            pfad = os.path.join(ordner, name)
            try:
                shutil.rmtree(pfad, ignore_errors=True) if os.path.isdir(pfad) else _weg(pfad)
            except OSError:
                pass


def _sha256(pfad: str) -> str:
    """SHA-256 einer Datei als 64 Kleinbuchstaben."""
    h = hashlib.sha256()
    with open(pfad, "rb") as f:
        for stueck in iter(lambda: f.read(1 << 20), b""):
            h.update(stueck)
    return h.hexdigest()


def _sig_lesen(roh: bytes):
    """Aus einer .sig-Datei: (64 Byte Signatur, gueltig_bis) oder None. Erste Zeile Base64, optional zweite Zeile „gueltig-bis JJJJ-MM-TT“
    (alte Apps lehnen so eine Datei ab, weil die Zeile kein Base64 ist)."""
    if not isinstance(roh, bytes) or len(roh) > MAX_SIG:
        return None
    zeilen, bis = roh.strip().split(b"\n"), ""
    if len(zeilen) == 2:
        teile = zeilen[1].strip().split(b" ")
        bis = teile[1].decode("ascii", "replace") if len(teile) == 2 and teile[0] == GUELTIG_BIS.encode() else None
        if bis is None or datum_bis(bis) is None:
            return None
    elif len(zeilen) != 1:
        return None
    try:
        sig = base64.b64decode(zeilen[0].strip(), validate=True)
    except ValueError:                                       # binascii.Error ist ein ValueError
        return None
    return (sig, bis) if len(sig) == signatur.LAENGE_SIG else None


def _beschreibbar(ordner: str) -> bool:
    """Lässt sich im Ordner etwas anlegen (Elternordner der App: dort entstehen .neu und .alt)?"""
    try:
        os.rmdir(tempfile.mkdtemp(prefix=".zeiterfassung-", dir=ordner))
        return True
    except OSError:
        return False


def daten_im_app_ordner(app: str, daten: str) -> bool:
    """Liegt der Datenordner in <App> (Ordner „daten“ neben der .exe, HO_DATEN darunter)? Dann zöge der Tausch die Daten mit nach <App>.alt,
    und die neue Fassung startete mit leerer Datenbank: Diese Fassung installiert nichts selbst."""
    a, d = (os.path.normcase(os.path.realpath(p)) for p in (app, daten))
    try:
        return os.path.commonpath([a, d]) == a
    except ValueError:                                       # anderes Laufwerk
        return False


def _neuer(version: str, g: dict) -> bool:
    """Liegt version über der eigenen und der zuletzt installierten, und wurde sie nicht abgelehnt (Rückweg, Abbruch auf Android)?"""
    return (isinstance(version, str) and bool(VERSION_FORM.fullmatch(version)) and version > eigene() and version > (g.get("update_installiert") or "")
            and version != g.get("update_abgelehnt"))


def _darf_laden(g: dict, plattform: str, app) -> bool:
    """Darf diese Fassung jetzt selbst laden? Prüfung und Selbst-Update an, Fassung mit Selbst-Update, Signatur prüfbar, Windows nur mit App-Ordner."""
    return bool(g.get("update_pruefen") and g.get("update_auto") and plattform in SELBST and kann_selbst() and (plattform != "desktop" or app))


def paket_laden(daten: str, plattform: str, holen=None, app=None, heute: date = None):
    """Lädt das gemerkte Paket der eigenen Fassung (update_paket aus pruefen), höchstens einmal am Tag, und setzt update_bereit.
    app: Ordner der Windows-App (Vorgabe app_ordner()). Rückgabe: update_bereit oder None. Ein Fehler steht danach als fester Text in update_fehler,
    der Zwischenordner ist leer; der nächste Versuch kommt am nächsten Tag."""
    holen, app, heute = holen or _holen, app or app_ordner(), heute or date.today()
    g = sicherung.geraet_lesen(daten)
    if not _darf_laden(g, plattform, app):
        return None
    vorhanden, paket = bereit(daten, mit_summe=False), g.get("update_paket")
    if not isinstance(paket, dict) or not _neuer(paket.get("version"), g) or (vorhanden and vorhanden["version"] == paket["version"]):
        return vorhanden
    if g.get("update_ladeversuch") == heute.isoformat():
        return vorhanden
    sicherung.geraet_aendern(daten, update_ladeversuch=heute.isoformat(), update_bereit=None)   # ein älteres bereites Paket: sonst räumte bereit() den Download weg
    try:
        b = _laden(daten, paket, plattform, app, holen)
    except (UpdateFehler, OSError) as e:                     # OSError: Datei schreiben oder lesen scheiterte; nie eine halbe Datei liegen lassen
        _aufraeumen(daten)
        sicherung.geraet_aendern(daten, update_bereit=None, update_fehler=(e if isinstance(e, UpdateFehler) else UpdateFehler("netz")).text)
        return None
    if not _darf_laden(sicherung.geraet_lesen(daten), plattform, app):   # während des Downloads ausgeschaltet: nichts bereitlegen
        _aufraeumen(daten)
        return None
    sicherung.geraet_aendern(daten, update_bereit=b, update_fehler="")
    return b


def _paket_pruefen(paket: dict, plattform: str, quelle: dict) -> None:
    """Prüft das gemerkte Paket vor dem Laden: Name der Fassung, Adressen genau dieses Release, Größen. Fehler: UpdateFehler."""
    datei, version = paket.get("datei"), paket.get("version")
    if datei != DATEIEN[plattform] or not _download_erlaubt(paket.get("url"), version, quelle, datei) \
            or not _download_erlaubt(paket.get("sig_url"), version, quelle, f"{datei}{SIG}"):
        raise UpdateFehler("host")
    groesse, sig_groesse = paket.get("groesse"), paket.get("sig_groesse")
    if not isinstance(groesse, int) or isinstance(groesse, bool) or not 0 < groesse <= MAX_PAKET:
        raise UpdateFehler("groesse")
    if not isinstance(sig_groesse, int) or isinstance(sig_groesse, bool) or not 0 < sig_groesse <= MAX_SIG:
        raise UpdateFehler("signatur")


def _laden(daten: str, paket: dict, plattform: str, app, holen) -> dict:
    """Lädt Signatur und Paket, prüft SHA-256 (wenn GitHub ihn nennt), Signatur und beim Windows-Paket die Zip. -> update_bereit. Fehler: UpdateFehler."""
    quelle = _quelle()
    _paket_pruefen(paket, plattform, quelle)
    if plattform == "desktop" and not _beschreibbar(os.path.dirname(os.path.abspath(app))):
        raise UpdateFehler("ordner")
    if plattform == "desktop" and daten_im_app_ordner(app, daten):
        raise UpdateFehler("daten")
    _aufraeumen(daten)
    os.makedirs(_ordner(daten), exist_ok=True)
    ziel = os.path.join(_ordner(daten), paket["datei"])
    holen(paket["sig_url"], ziel + SIG, paket["sig_groesse"])
    with open(ziel + SIG, "rb") as f:
        gelesen = _sig_lesen(f.read(MAX_SIG + 1))
    _weg(ziel + SIG)
    if gelesen is None:
        raise UpdateFehler("signatur")
    sig, bis = gelesen
    holen(paket["url"], ziel, paket["groesse"])
    sha = _sha256(ziel)
    if paket.get("sha256") and sha != paket["sha256"]:
        raise UpdateFehler("zip")
    if not signatur_gilt(sig, paket["version"], paket["datei"], sha, bis):
        raise UpdateFehler("signatur")
    if plattform == "desktop":
        zip_pruefen(ziel)
    return {"version": paket["version"], "datei": paket["datei"], "sha256": sha, "groesse": paket["groesse"], "sig": base64.b64encode(sig).decode(),
            **({"gueltig_bis": bis} if bis else {})}       # ohne Datum wie bisher


def bereit(daten: str, mit_summe: bool = True):
    """update_bereit, wenn die Datei da ist, Größe und SHA-256 stimmen und die Version über der eigenen liegt; sonst None (Zwischenordner geleert).
    mit_summe=False: ohne SHA-256 (bis 64 MiB lesen), nur für Anzeige und Automatik; vor dem Installieren immer mit."""
    g = sicherung.geraet_lesen(daten)
    b = g.get("update_bereit")
    if not isinstance(b, dict):
        return None
    pfad = os.path.join(_ordner(daten), b.get("datei")) if b.get("datei") in DATEIEN.values() else ""
    if pfad and os.path.isfile(pfad) and os.path.getsize(pfad) == b.get("groesse") and _neuer(b.get("version"), {**g, "update_abgelehnt": ""}) \
            and (not mit_summe or _sha256(pfad) == b.get("sha256")):
        return b
    _aufraeumen(daten)
    sicherung.geraet_aendern(daten, update_bereit=None)
    return None


def gepruefter_inhalt(daten: str, b: dict) -> bytes:
    """Direkt vor dem Entpacken (Windows): liest das bereite Paket b einmal in den Speicher und prüft genau diese Bytes erneut: Größe, SHA-256 und
    die Ed25519-Signatur aus update_bereit. Wer nur in den Datenordner schreiben kann, bringt so kein eigenes Paket ins App-Verzeichnis, und ein
    Tausch der Datei nach der Prüfung wirkt nicht. -> Inhalt. Fehler: UpdateFehler("zip") bei geänderter Datei, ("signatur") ohne gültige Signatur,
    ("tausch") ohne Feld „sig“: von einer älteren Fassung geladen, also neu laden statt die Version zu sperren."""
    if not isinstance(b.get("sig"), str):
        raise UpdateFehler("tausch")
    with open(os.path.join(_ordner(daten), b["datei"]), "rb") as f:
        inhalt = f.read(MAX_PAKET + 1)
    sha = hashlib.sha256(inhalt).hexdigest()
    if len(inhalt) != b["groesse"] or sha != b["sha256"]:
        raise UpdateFehler("zip")
    gelesen = _sig_lesen(b["sig"].encode("ascii", "replace"))
    if gelesen is None or not signatur_gilt(gelesen[0], b["version"], b["datei"], sha, b.get("gueltig_bis", "")):
        raise UpdateFehler("signatur")
    return inhalt


def signiert(daten: str, sha256hex) -> list:
    """Für die Android-Hülle direkt vor dem Commit: Trägt das bereite Paket mit der SHA-256 sha256hex (von der Hülle über genau die Bytes
    gerechnet, die sie in die Session schreibt) eine gültige Ed25519-Signatur? Bindet so die Prüfung an die übergebenen Bytes; ein Tausch der Datei
    nach bereit() wirkt nicht. -> [version, datei, signatur (hex), gueltig_bis ("" ohne)], damit die Hülle ab API 33 selbst nachprüft; sonst None
    (kein Paket, keine oder falsche Signatur, Summe nicht in der Form 64 Kleinbuchstaben-Hex)."""
    b = sicherung.geraet_lesen(daten).get("update_bereit")
    if not isinstance(sha256hex, str) or not SHA256_FORM.fullmatch(sha256hex) or not isinstance(b, dict) or not isinstance(b.get("sig"), str) \
            or not isinstance(b.get("version"), str) or not VERSION_FORM.fullmatch(b["version"]) or b.get("datei") not in DATEIEN.values():
        return None
    gelesen, bis = _sig_lesen(b["sig"].encode("ascii", "replace")), b.get("gueltig_bis", "")
    if gelesen is None or not signatur_gilt(gelesen[0], b["version"], b["datei"], sha256hex, bis):
        return None
    return [b["version"], b["datei"], gelesen[0].hex(), bis]    # nur Texte: die Hülle braucht so keine Umwandlung von bytes


def paket_pfad(daten: str) -> str:
    """Pfad des bereiten Pakets (geprüft über bereit) oder ""."""
    b = bereit(daten)
    return os.path.join(_ordner(daten), b["datei"]) if b else ""


def installiert_melden(daten: str):
    """Beim Start: Ist diese App die Version aus update_bereit, war das Selbst-Update erfolgreich. Merkt update_installiert, leert den
    Zwischenordner. Rückgabe: die Version oder None."""
    b = sicherung.geraet_lesen(daten).get("update_bereit")
    if not isinstance(b, dict) or b.get("version") != eigene():
        return None
    _aufraeumen(daten)
    sicherung.geraet_aendern(daten, update_installiert=eigene(), update_bereit=None, update_fehler="")
    return eigene()


def ablehnen(daten: str, version: str, fehler: str) -> None:
    """Diese Version nicht erneut laden (Rückweg nach einem gescheiterten Start, Abbruch auf Android). fehler: Schlüssel aus FEHLER."""
    _aufraeumen(daten)
    sicherung.geraet_aendern(daten, update_abgelehnt=version, update_bereit=None, update_fehler=FEHLER[fehler])


def scheitern(daten: str, fehler: str, heute: date = None) -> None:
    """Installieren gescheitert, aber nur vorübergehend (Sicherung, gesperrte Datei, Platte voll): Die Version bleibt erlaubt, update_bereit und der
    Zwischenordner werden geleert (sonst versuchte es jeder Start erneut), der nächste Ladeversuch kommt morgen. Der Merker des Tauschversuchs wird
    leer, sonst lehnte der nächste Tausch dieselbe Version ab (desktop.tausch_starten). fehler: Schlüssel aus FEHLER."""
    _aufraeumen(daten)
    sicherung.geraet_aendern(daten, update_bereit=None, update_fehler=FEHLER[fehler], update_ladeversuch=(heute or date.today()).isoformat(),
                             update_tauschversuch="")


def lebenszeichen(daten: str) -> None:
    """Die neue Fassung antwortet: <daten>/update/lebenszeichen.json mit der eigenen Version (das Hilfsprogramm des Tauschs wartet darauf)."""
    os.makedirs(_ordner(daten), exist_ok=True)
    pfad = os.path.join(_ordner(daten), LEBENSZEICHEN)
    with open(pfad + TEIL, "w", encoding="utf-8") as f:
        json.dump({"version": eigene()}, f)
    os.replace(pfad + TEIL, pfad)


def lebenszeichen_lesen(daten: str):
    """Die Version aus dem Lebenszeichen oder None."""
    try:
        with open(os.path.join(_ordner(daten), LEBENSZEICHEN), encoding="utf-8") as f:
            v = json.load(f).get("version")
        return v if isinstance(v, str) else None
    except (OSError, ValueError, AttributeError):
        return None


def lebenszeichen_loeschen(daten: str) -> None:
    """Löscht ein altes Lebenszeichen (vor dem Start der neuen Fassung)."""
    _weg(os.path.join(_ordner(daten), LEBENSZEICHEN))


def _zip_namen(z: zipfile.ZipFile) -> list:
    """Die Einträge der Windows-Zip nach den Regeln von zip_pruefen. Fehler: UpdateFehler("zip")."""
    infos = z.infolist()
    if len(infos) > MAX_EINTRAEGE or sum(i.file_size for i in infos) > MAX_ENTPACKT:
        raise UpdateFehler("zip")
    for i in infos:
        name = i.filename
        teile = name.replace("\\", "/").split("/")
        if "\\" in name or name.startswith("/") or ":" in name or "\0" in name or ".." in teile or not name.startswith(ZIP_KOPF) \
                or stat.S_ISLNK(i.external_attr >> 16):
            raise UpdateFehler("zip")
    if ZIP_EXE not in {i.filename for i in infos}:
        raise UpdateFehler("zip")
    return infos


def zip_pruefen(pfad: str) -> None:
    """Prüft das Windows-Paket: keine absoluten Pfade, kein Laufwerk, kein „..“, keine Symlinks, höchstens MAX_EINTRAEGE Einträge und MAX_ENTPACKT Bytes,
    alles unter „Zeiterfassung/“, Zeiterfassung.exe vorhanden. Fehler: UpdateFehler("zip")."""
    try:
        with zipfile.ZipFile(pfad) as z:
            _zip_namen(z)
    except (zipfile.BadZipFile, OSError, ValueError):
        raise UpdateFehler("zip") from None


def entpacken(zip_pfad, ziel: str) -> None:
    """Entpackt das geprüfte Windows-Paket (Pfad oder Datei-Objekt, etwa io.BytesIO aus gepruefter_inhalt) nach ziel (ohne den Kopfordner „Zeiterfassung/“). ziel darf nicht existieren.
    Fehler: UpdateFehler("zip") bei beschädigtem Inhalt; OSError bei einem Dateifehler (ziel gibt es schon, Platte voll), der vorübergehend sein kann.
    ziel ist danach entfernt, außer es gab ihn schon."""
    if os.path.lexists(ziel):
        raise FileExistsError(ziel)                         # ein gesperrter Rest von .neu: vorübergehend, nie überschreiben
    wurzel = os.path.abspath(ziel)
    try:
        with zipfile.ZipFile(zip_pfad) as z:
            for i in _zip_namen(z):
                rest = i.filename[len(ZIP_KOPF):]
                pfad = os.path.abspath(os.path.join(wurzel, *rest.split("/")))
                if rest and os.path.commonpath([wurzel, pfad]) != wurzel:
                    raise UpdateFehler("zip")
                if not rest or i.is_dir():
                    os.makedirs(pfad, exist_ok=True)
                    continue
                os.makedirs(os.path.dirname(pfad), exist_ok=True)
                with z.open(i) as quelle, open(pfad, "xb") as f:
                    shutil.copyfileobj(quelle, f, STUECK)
    except (UpdateFehler, zipfile.BadZipFile, OSError, ValueError) as e:
        shutil.rmtree(ziel, ignore_errors=True)
        raise e if isinstance(e, (UpdateFehler, OSError)) else UpdateFehler("zip") from None


def stand(daten: str, verfuegbar: bool) -> dict:
    """Antwort für GET /api/update. verfuegbar: Diese Anfrage darf die Prüfung sehen (Windows- oder Android-App, nicht über den Fern-Anschluss; Server nur Admins).
    Ohne Pfade, Adressen oder Schlüssel: bereit und installiert nur als Versionsnummer, fehler nur als fester Text aus FEHLER."""
    g = sicherung.geraet_lesen(daten)
    b = bereit(daten, mit_summe=False) if verfuegbar else None
    installiert = g["update_installiert"] if g["update_installiert"] != g["update_gemeldet"] else ""
    return {"verfuegbar": verfuegbar, "an": g["update_pruefen"], "zuletzt": g["update_zuletzt"], "neueste": g["update_neueste"], "eigene": eigene(),
            "neuer": hinweis(g) is not None, "auto": g["update_auto"], "bereit": b["version"] if b else None,
            "fehler": g["update_fehler"] if g["update_fehler"] in FEHLER.values() else "", "installiert": installiert, "art": art()}
