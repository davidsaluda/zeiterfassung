# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Zeiterfassung-App: kleiner Webdienst (nur Standardbibliothek, keine Zusatzpakete, keine Verbindungen nach außen), SQLite in /data.
Läuft im Container auf Port 8000, am besten nur lokal gebunden und hinter einem Reverse-Proxy betrieben (keine Anmeldung in der App, nur im privaten Netz einsetzen).
Schutz: Schreibzugriffe (POST, PUT, DELETE) nur mit Content-Type application/json und nur von der eigenen Seite (Sec-Fetch-Site/Origin),
Anfragen höchstens 8 MB, Sicherheits-Kopfzeilen auf jeder Antwort, Fehlertexte ohne interne Details (die stehen im Protokoll des Dienstes).
Tempo: Antworten auf GET /api/... werden gemerkt, bis sich Daten, Regeln oder das Datum ändern.
Aufbau (seit Runde 1.4): Hier bleiben Schutz, Verteilung, Statik, Start und Automatik. Die Routen liegen je Bereich in
app/routen/routen_*.py (Mixin-Klassen des Handlers), gemeinsame Teile in app/routen/: eingabe.py, anschluesse.py, kopplung.py und ziele.py.
Schnittstelle (JSON, Fehler als {"fehler": "..."} mit Status 400/403/404/413/415/503):
  GET  /health
  GET  /api/monat/<jahr>/<monat>      Tage mit Summen, Quote, Feiertagen
  POST /api/tage                      {tage:[{datum, ho, dst, art, notiz}, …]}  (Sammel-Import in einer Transaktion)
  PUT  /api/tag                       {datum, ho, dst, art, notiz, konto?}  (ho/dst als "hh:mm")
  GET  /api/jahr/<jahr>[.pdf]         Jahresübersicht (12 Monate, Summen, Urlaub); .pdf = Jahresrückblick
  GET  /api/horest/<jahr>/<monat>     „noch möglich“ für Monat und Jahr
  GET  /api/urlaub/<jahr>   PUT /api/urlaub {jahr, anspruch? (Zahl, oder null = nach Regel), uebertrag? (Zahl, oder null = automatisch), konten:[{herkunft,tage}], eigene_frei:["JJJJ-MM-TT"]}
  GET  /api/krank/<jahr>   POST /api/krank/vorschau|/api/krank {von, bis, attest?}   (Krank über mehrere Tage am Stück, mit Rückgängig)
  GET  /api/abschnitte        alle Abschnitte;  POST /api/abschnitt {id?, von, bis, wochenstunden, art, arbeitstage};  DELETE /api/abschnitt/<id>
  GET  /api/steuer/<jahr>[.xlsx|.pdf]
  GET  /api/monat/<jahr>/<monat>[.pdf|.xlsx|.csv]
  GET  /api/export.json|.csv   (alle erfassten Tage; JSON für die Seite Export)
  GET  /api/planung   POST /api/planung/vorschau|/api/planung {art, von, bis, angespart}   DELETE /api/planung/<von>_<bis>_<art>   GET /api/planung/<von>_<bis>,….ics  (Urlaubsplanung)
  GET  /api/kalender[/<jahr>].ics[?arten=urlaub,krank][&ansehen=1]   (Urlaub, Gleittage, Krank usw. als Ganztagstermine; Arten wie in export.ICS_ARTEN)
  GET  /api/buero   PUT /api/buero (andere Methoden 405) {rate (0–5 oder leer = automatisch), zeitraum: monat|jahr}   (Annahme „Büro-Tage pro Woche“ der Prognose je Karte)
  GET  /api/sicherung/liste   POST /api/sicherung/wiederherstellen {bestaetigt: true, datei | daten (Base64)}   (ersetzt alle Daten, sichert vorher; {pruefen: true, …} prüft nur)
  POST /api/werkseinstellungen {bestaetigt: true}   (alles auf Anfang: leere Datenbank, Regeln Voreinstellung; sichert vorher)
  Nur in der Handy- und der Browser-Fassung (HO_PLATTFORM=android|browser), sonst 404; verschlüsselte Sicherung in den Cloud-Ordner des Geräts (sicherung.py):
  GET  /api/handysicherung   PUT /api/handysicherung {auto, rhythmus, behalten}   POST /api/handysicherung/passwort {passwort}
  POST /api/handysicherung/jetzt   POST /api/handysicherung/wiederherstellen {bestaetigt: true, datei | daten (Base64), passwort} ({pruefen: true, …} prüft nur den Kopf)
  GET  /api/handysicherung/datei/<Name>   (eine verschlüsselte Sicherung als Datei, Name aus der Liste)
  Nur in den lokalen Fassungen (HO_PLATTFORM=desktop|android|browser), sonst 404; Synchronisieren mit anderen Geräten über den Cloud-Ordner (sync.py):
  Nur im Browser (kein Cloud-Ordner): GET /api/abgleich/datei (eigene Sync-Datei)   POST /api/abgleich/einlesen {name, daten (Base64), passwort}
  GET  /api/abgleich   PUT /api/abgleich {auto, ordner (nur Desktop)}   POST /api/abgleich/passwort {passwort}   POST /api/abgleich/jetzt {passwort}
  GET  /api/profile   POST /api/profile {name, akzent}   POST /api/profile/loeschen {name}   POST /api/profile/schalten {name, aktiv}
     POST /api/profile/wahl {name} (Frage beim ersten Start)   POST /api/profile/import <Profil-Datei>   GET /api/profile/<nr>.json (Export)   (Vorbelegungen für die Regeln)
  POST /api/abgleich/koppeln (Code anzeigen)   POST /api/abgleich/koppeln/annehmen {code}   (nur Desktop und Handy-Apps)
  POST /api/abgleich/entscheiden {art, schluessel, wahl: hier|dort} oder {alle: hier|dort}
  PUT  /api/abgleich {oberflaeche: true|false}   (nur Desktop: Oberfläche auf Anschluss 8794 für das eigene Handy freigeben; Stand: oberflaeche {adresse, qr})
  POST /api/desktop/beenden   (nur HO_PLATTFORM=desktop: beendet die App)
  GET  /api/sicherung   (Datenbank)   GET /api/sicherung/info   (Stand der Nachtsicherung, Plattform, Stand vor dem letzten Wiederherstellen)
  GET  /api/sicherung/davor/<Name>   (den Stand vor einem Wiederherstellen herunterladen)
"""
import base64
import gzip
import hashlib
import hmac
import functools
import ipaddress
import json
import mimetypes
import os
import re
import socket
import sqlite3
import sys
import tempfile
import threading
import time
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler

from daten import sync
from routen import anschluesse
from daten import demo
from daten import einmal
from ausgabe import design
from daten import konfig
from daten import papierkorb
from daten import protokoll
from daten import rueckgaengig
from daten import sicherung
from daten import update
from daten import wecker
from routen.anschluesse import Dienst, freigabe_an, freigabe_schalten, oberflaeche_schalten
from daten.db import Db, nacht_versuch_merken, probe_merken, sicherung_stand, wiederherstell_probe
from routen.eingabe import Fehler, MIT_ADRESSE, MIT_UPDATE_PRUEFUNG, NICHT_ZUSTAENDIG, SERVER_ADMIN, _jahr, plattform, update_gesperrt
from routen.routen_ablage import AblageRouten
from routen.routen_bericht import BerichtRouten
from routen.routen_einstellungen import EinstellungenRouten
from routen.routen_export import ExportRouten
from routen.routen_oberflaeche import OberflaecheRouten, _DEMO_SCHLOSS
from routen.routen_sicherung import SicherungRouten
from routen.routen_sync import SyncRouten
from routen.routen_urlaub import UrlaubRouten
from routen.routen_zeiten import ZeitenRouten
import urheber
from urheber import PRUEFVERSION, VERSION
import buendel
from routen.ziele import ablage_des_servers, eigene_ablage, github_ziel, netz_ziel
# Namen und Module, die Tests über server. erreichen oder patchen (liegen seit dem Schnitt anderswo); die Ports leitet _ServerModul weiter
from kern import bericht  # noqa: F401
from ausgabe import export as exportformat  # noqa: F401
from kern import regeln  # noqa: F401
from routen.anschluesse import _freigabe, _oberflaeche  # noqa: F401
from routen.kopplung import _kopplung, _KOPPEL_SCHLOSS, KOPPEL_VERSUCHE, KOPPEL_ABRUFE, _koppel_inhalt, _koppel_merken, koppeln_annehmen  # noqa: F401
from routen.routen_einstellungen import PROFIL_PFADE, DEMO_PROFILE  # noqa: F401
from routen.routen_zeiten import tag_speichern, tage_import, krank_phase, attest_fuer_phase  # noqa: F401
from routen.ziele import adresse_vervollstaendigen, _ablage_liste, _ablage_summe  # noqa: F401


class _ServerModul(type(sys)):
    """Leitet server.FREIGABE_PORT und server.OBERFLAECHE_PORT an anschluesse weiter: Tests binden die Ports über server. um, gelesen
    werden sie in anschluesse. Ein einfacher Re-Export bliebe wirkungslos, und die Tests öffneten die echten Anschlüsse 8793 und 8794.
    Nur mit einfacher Zuweisung umbinden, nie mit mock.patch: Die Eigenschaft hat keinen deleter, patch scheitert beim Zurücksetzen
    und ließe den Port in anschluesse verstellt.

    shortcut: nur für die Umbindungen in tests/test_ablage.py; sobald die auf anschluesse.<Port> zeigen, Klasse und Zuweisung entfernen.
    """
    FREIGABE_PORT = property(lambda self: anschluesse.FREIGABE_PORT, lambda self, wert: setattr(anschluesse, "FREIGABE_PORT", wert))
    OBERFLAECHE_PORT = property(lambda self: anschluesse.OBERFLAECHE_PORT, lambda self, wert: setattr(anschluesse, "OBERFLAECHE_PORT", wert))


sys.modules[__name__].__class__ = _ServerModul

# Die Dateien der Oberfläche liegen neben dem Programm; die Android-Hülle packt sie aus und nennt den Ort (HO_WEB).
WEB = os.path.abspath(os.environ.get("HO_WEB", "").strip() or os.path.join(os.path.dirname(os.path.abspath(__file__)), "web"))
WEBAPP = os.path.abspath(os.environ.get("HO_WEBAPP", "").strip() or os.path.join(os.path.dirname(WEB), "webapp"))   # die Web-App ohne Server (Bau von web_bauen.py), ausgeliefert unter /mobil/
# Liste der Dateien der Oberfläche neben dem Ordner web, vom Bau der Windows-App abgelegt (desktop_bauen.web_liste_schreiben). Entpackt jemand über
# einen alten Ordner, blieben dort alte Dateien liegen: Mit Liste liefert der Dienst nur, was der Bau mitbrachte. Ohne Liste (NAS, Quelltext) alles in web.
WEB_LISTE = "web-dateien.txt"
MAX_BODY = 8 * 1024 * 1024                                   # größte Anfrage (der Sammel-Import mit 20000 Tagen braucht rund 3 MB)
NACHLESEN_HOECHSTENS = MAX_BODY                              # nach einer Ablehnung vor dem Lesen: so viel vom ungelesenen Körper noch abholen und verwerfen (nie gespeichert)
NACHLESEN_FRIST = 1.0                                        # Sekunden, gesamt; danach schließt die Verbindung auch, wenn noch Daten kommen
INTERNER_FEHLER = "Interner Fehler (Details im Protokoll des Dienstes)"
UNGUELTIGE_EINGABE = konfig.UNGUELTIGE_EINGABE
SPEICHERFEHLER_LESEN = "Die Datenbank lässt sich gerade nicht lesen. Bitte später noch einmal versuchen. Hilft das nicht, eine Sicherung wiederherstellen."
SPEICHERFEHLER_SCHREIBEN = "Nicht gespeichert: Die Datenbank lässt sich gerade nicht schreiben (Speicher voll oder gesperrt). Die Eingabe bitte später wiederholen."
ZUGANG_COOKIE = "ho_zugang"
# Ändern geraet.json oder ersetzen die Datenbank: unter sync._SCHLOSS, sonst schreibt ein laufender Sync am Ende seinen alten Stand
# (gemerkte Schlüssel, Merklisten) zurück. Reihenfolge wie überall: erst _SCHLOSS, dann db.lock.
UNTER_SYNC_SCHLOSS = ("/api/sicherung/wiederherstellen", "/api/handysicherung/passwort", "/api/handysicherung/wiederherstellen")
# Nur unter _SCHLOSS: Netz-Zugriffe des Syncs. Die Werkseinstellungen melden sich vorher übers Netz ab und nehmen db.lock erst danach selbst.
NUR_SYNC_SCHLOSS = ("/api/werkseinstellungen",)
# Ohne db.lock: „App prüfen“ rechnet nur in Wegwerf-Datenbanken mit eigenem Regelstand und lehnt einen zweiten Lauf selbst ab (429).
# „Jetzt auf Update prüfen“ wartet bis zu update.ZEITLIMIT auf GitHub und darf Kommen und Gehen nicht aufhalten (wie die Automatik): Die Rate
# hat ein eigenes Schloss, geraet.json schreibt sicherung.geraet_aendern unter seinem Schloss.
EIGENES_SCHLOSS = ("/api/selbsttest", "/api/update/pruefen")
NICHT_MERKEN = ("/health", "/api/stempel", "/api/zutun", "/api/zutun/fehlend", "/api/heute", "/api/quote/ampel", "/api/version", "/api/demo", "/api/sicherung/info", "/api/handysicherung", "/api/abgleich", "/api/ablage", "/api/ablage/koppeln", "/api/desktop/browser", "/api/update",
                "/api/startwerte", "/api/jahreswechsel", "/api/einrichtung", "/api/pruefen", "/api/gleitzeit/verlauf", "/api/feiertage", "/api/suche", "/api/papierkorb", "/api/konfig", "/api/sicherung/liste", "/api/stand/warten", "/api/ablage/warten")   # hängen von der Uhrzeit, von Dateien oder (verlauf, startwerte, suche) von der Abfrage nach „?“ ab
NICHT_MERKEN_ANFANG = ("/api/feiertage/", "/api/gleitzeit/verlauf/", "/api/monatsnachweis/", "/api/jahreswechsel/",
                       "/api/woche/", "/api/monat/", "/api/quote/ampel/")   # dieselben Gründe, Pfade mit Jahr oder Unterpfad; /api/woche, /api/monat: rechnen mit der laufenden Uhr
# Skripte nur aus eigenen Dateien: keine eingebetteten Skripte und keine Inline-Handler (die Oberfläche bedient sich über data-klick, siehe anlauf.js).
# Auch Stile nur aus der eigenen Datei: Die Oberfläche schreibt keine style-Attribute, Maße und Farben setzt das Skript (data-stil, siehe darstellung.js).
CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data: blob:; connect-src 'self'; "
       "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'")
# Web-App unter /mobil/ am Server (seit 10.12.2026, S10): ihre Richtlinie aus dem Bau (web_bauen.CSP, als meta in der Seite) zusätzlich als Kopf, aber
# connect-src nur 'self' (der Ursprung ist der der Server-App, GitHub gehört nicht hinein) und mit Rahmenschutz, den meta nicht kennt.
WEBAPP_CSP = ("default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self'; img-src 'self' data: blob:; connect-src 'self'; worker-src 'self'; "
              "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'")
# Rechenkern (Worker) und Dienst-Skript unter /mobil/ übernehmen die Richtlinie der Seite nicht, ihre kommt aus dem Kopf ihrer eigenen Antwort. Dort nur
# connect-src: Der Rechenkern spricht mit dem Netz (kern.js lässt sonst auch GitHub zu); Pyodide braucht darin WebAssembly und Module, das bleibt frei.
WORKER_CSP = "connect-src 'self'"
WORKER_SKRIPTE = ("/kern.js", "/sw.js")                     # Pfad innerhalb von /mobil/
FREMDE_ANFRAGE = "Diese Anfrage versteht die App nicht"
UNBEKANNTE_ADRESSE = "Unbekannte Adresse"
NAME_EINTRAGEN = "Unbekannte Adresse. Bitte den Namen dieser Seite in HO_HOSTS eintragen und die App neu starten."
HOSTS_LEER = ("Host-Prüfung: HO_HOSTS ist leer, die App antwortet nur unter IP-Adressen und localhost. "
              "Wer sie unter einem Namen öffnet (z. B. über einen Proxy), trägt diesen in HO_HOSTS ein.")
# Server (Docker) läuft seit 29.11.2026 ohne Root: gehört der Datenordner (oder die Datenbank) noch root, sagt die App das, statt abzustürzen.
TEXT_DATEN_GESPERRT = ("Die App kann ihre Daten nicht speichern: Der Datenordner ist nicht beschreibbar. Die Ordner gehören nicht dem Benutzer, "
                       "als der die App läuft. Abhilfe (einmal sudo chown am Server) steht in der Anleitung „Server (Docker)“, "
                       "Abschnitt „Ordner dem Benutzer geben“.")
# Stil eingebettet (der Notdienst liefert keine Dateien aus), Farben wie anmeldedienst.css; die CSP erlaubt genau diesen Block per Hash (Fund 30.11.2026:
# mit default-src 'none' allein kam die Seite ohne Stil). viewport gibt die Breite am Handy. Gleich in App und Anmeldedienst (Test).
NOTDIENST_STIL = (":root{color-scheme:dark}*{box-sizing:border-box}body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;"
                  "padding:16px;background:#050608;color:#f5f5f7;font:17px/1.5 system-ui,-apple-system,\"Segoe UI\",Roboto,sans-serif}"
                  "main{width:100%;max-width:440px;background:#15171d;border-radius:26px;padding:24px}h1{margin:0 0 16px;font-size:1.4rem}p{margin:0}")
NOTDIENST_CSP = f"default-src 'none'; style-src 'sha256-{base64.b64encode(hashlib.sha256(NOTDIENST_STIL.encode('utf-8')).digest()).decode()}'"
NOTDIENST_KOERPER_MAX = 64 * 1024                         # so viel liest der Notdienst von einer Anfrage, bevor er antwortet
NOTDIENST_SEITE = ('<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
                   '<meta name="color-scheme" content="dark"><title>Zeiterfassung</title><style>' + NOTDIENST_STIL + '</style></head>'
                   '<body><main><h1>Zeiterfassung</h1><p role="alert">{text}</p></main></body></html>')
NOTDIENST_START = "Zeiterfassung-App gesperrt auf Port {port}"   # passt auf anmeldedienst.START_ZEILE: er reicht die Seite dann an die Person weiter
LOG_DATEN_GESPERRT = ("Datenordner {ordner} nicht beschreibbar (Benutzer {benutzer}): Ordner und Dateien diesem Benutzer geben (sudo chown -R {benutzer} <Ordner am Server>), "
                      "dann neu starten. Anleitung „Server (Docker)“, Abschnitt „Ordner dem Benutzer geben“.")
# ohne os.getuid (Windows) gibt es weder uid noch chown: dann nur, wem der Ordner Schreibrechte geben muss (Fund 30.11.2026, vorher „Benutzer ?“)
LOG_DATEN_GESPERRT_OHNE_UID = ("Datenordner {ordner} nicht beschreibbar: dem Benutzer, unter dem die App läuft, Schreibrechte auf den Ordner "
                               "und seine Dateien geben (Windows: Eigenschaften, Sicherheit), dann neu starten.")
SICHERUNG_ORDNER = "sicherung"                             # Nachtsicherungen im Datenordner
DATEN_DATEIEN = ("zeiterfassung.db", "zeiterfassung.db-wal", "zeiterfassung.db-shm", "geraet.json")   # Dateien, die die App beim Start und danach beschreibt
SCHUTZ_KOPF = {"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer", "Cross-Origin-Resource-Policy": "same-origin",
               "Cross-Origin-Opener-Policy": "same-origin"}             # fremde Fenster bekommen keinen Griff auf das Fenster der App
GERAETE_AUS = "geolocation=(), microphone=(), midi=(), display-capture=()"   # braucht keine Fassung
# Die WebView (geprüft 113, Emulator 30.11.2026) kennt diese Funktionen nicht und meldet sonst je „Unrecognized feature“ in der Konsole;
# die Schnittstellen fehlen ihr ganz, Abschalten ist dort unnötig. Browser am Rechner kennen sie, dort bleiben sie aus.
GERAETE_AUS_BROWSER = "payment=(), usb=(), serial=(), hid=(), bluetooth=()"


def schutz_kopf() -> dict:
    """Schutz-Kopfzeilen jeder Antwort: SCHUTZ_KOPF und die Gerätefunktionen. Die Kamera darf nur die Android-App (QR-Code beim Koppeln, sync.js);
    sie nennt nur Funktionen, die ihre WebView kennt."""
    if plattform() == "android":
        return {**SCHUTZ_KOPF, "Permissions-Policy": f"camera=(self), {GERAETE_AUS}"}
    return {**SCHUTZ_KOPF, "Permissions-Policy": f"camera=(), {GERAETE_AUS}, {GERAETE_AUS_BROWSER}"}


def _endliche_zahl(text: str) -> float:
    """JSON-Zahl lesen; Unendlich (z. B. 1e999) wird abgelehnt (ValueError)."""
    z = float(text)
    if z in (float("inf"), float("-inf")):
        raise ValueError("Zahl zu groß")
    return z


def _keine_konstante(name: str):
    """JSON-Konstanten wie NaN und Infinity werden abgelehnt (ValueError)."""
    raise ValueError(f"{name} ist keine Zahl")


@functools.lru_cache(maxsize=4)
def _liste_lesen(pfad: str, *_stand) -> frozenset:
    """Die Namen in der Liste pfad (je Zeile einer, „/“ getrennt); _stand (mtime, Größe) nur als Schlüssel des Merkers."""
    with open(pfad, encoding="utf-8") as f:
        return frozenset(zeile.strip() for zeile in f if zeile.strip())


def web_liste() -> frozenset | None:
    """-> die Dateien, die der Bau in den Ordner web gelegt hat (WEB_LISTE), oder None ohne Liste.
    Lässt sich eine vorhandene Liste nicht lesen, ist sie leer: lieber nichts ausliefern als Fremdes."""
    pfad = os.path.join(os.path.dirname(WEB), WEB_LISTE)
    try:
        st = os.stat(pfad)
    except FileNotFoundError:
        return None
    except OSError:
        return frozenset()
    try:
        return _liste_lesen(pfad, st.st_mtime_ns, st.st_size)
    except (OSError, ValueError):
        return frozenset()


def _datei_lesen(pfad: str) -> bytes:
    """Inhalt einer Datei als Bytes."""
    with open(pfad, "rb") as f:
        return f.read()


_BUENDEL_MERKER: dict = {}       # Bündelname -> (Stand, Bündel, ETag); Stand: VERSION, WEB und mtime/Größe von index.html und jeder Quelle


def _stand(datei: str) -> tuple:
    """(Name, mtime, Größe) einer Datei unter WEB, ohne sie zu lesen. Fehler: ValueError außerhalb der Oberfläche, OSError, wenn sie fehlt."""
    st = os.stat(os.path.join(WEB, buendel.sicherer_name(datei)))
    return datei, st.st_mtime_ns, st.st_size


def buendel_der_oberflaeche(name: str) -> tuple:
    """-> (Bündel name aus den Dateien, die index.html unter WEB nennt, ETag). Gebaut wird nur, wenn sich eine der Dateien geändert hat:
    Sonst kostete jeder Abruf (auch ein 304) das Lesen von rund 55 Dateien. Fehler: Fehler 404, wenn eine fehlt oder außerhalb liegt."""
    try:
        kopf = (VERSION, WEB, _stand("index.html"))
        liste = _BUENDEL_MERKER.get("index.html")
        if liste is None or liste[0] != kopf:
            liste = (kopf, buendel.bestandteile(_datei_lesen(os.path.join(WEB, "index.html")).decode("utf-8")))
            _BUENDEL_MERKER["index.html"] = liste
        dateien = liste[1][name]
        stand = (kopf, tuple(map(_stand, dateien)))
        gemerkt = _BUENDEL_MERKER.get(name)
        if gemerkt is None or gemerkt[0] != stand:
            daten = buendel.buendel(name, dateien, lambda datei: _datei_lesen(os.path.join(WEB, datei)))
            gemerkt = (stand, daten, f'"{VERSION}-{hashlib.sha256(daten).hexdigest()[:16]}"')
            _BUENDEL_MERKER[name] = gemerkt
        return gemerkt[1], gemerkt[2]
    except (OSError, ValueError):
        raise Fehler("Nicht gefunden", 404) from None


def mit_kennung(html: str) -> str:
    """Hängt an jede Datei der Liste in index.html (Skripte und Stile, auch in Unterordnern) die Versions-Kennung ?v=<VERSION>.
    Jede braucht sie: Nur mit Kennung darf der Browser die Datei behalten, und nur so lädt eine neue Version alle Dateien neu."""
    html = buendel.SKRIPT.sub(lambda treffer: f'<script src="{treffer[1]}?v={VERSION}"></script>', html)
    return buendel.STIL.sub(lambda treffer: f'<link rel="stylesheet" href="{treffer[1]}?v={VERSION}">', html)


class Handler(OberflaecheRouten, ExportRouten, BerichtRouten, ZeitenRouten, UrlaubRouten, SicherungRouten, SyncRouten, AblageRouten, EinstellungenRouten, BaseHTTPRequestHandler):
    """Verarbeitet die HTTP-Anfragen der App: Oberfläche, JSON-Schnittstelle und Ablage. Die Klassenwerte steuern die Fassung
        (z. B. „nur_ablage“, „fern“, erlaubte Hosts, Zugangsgeheimnis)."""
    db: Db = None
    demo_db: Db = None
    demo_pfad: str = "/tmp/zeiterfassung-demo.db"
    daten_ordner: str = ""
    nur_ablage: bool = False                               # True nur auf dem freigegebenen Anschluss (freigabe_schalten): Dort gibt es allein die Ablage
    _zugang_neu = None                                     # Set-Cookie der gleitenden Verlängerung am Handy (_handy_zugang), je Anfrage neu
    fern: bool = False                                     # True nur auf dem Anschluss der freigegebenen Oberfläche (oberflaeche_schalten): das eigene Handy bedient die Desktop-Fassung
    erlaubte_hosts: frozenset = frozenset()                # leer = nur IP-Adressen und localhost (siehe _host_pruefen)
    antworten: dict = {}                                   # gemerkte JSON-Antworten je Dienst (Schlüssel enthält Datenstand, Regelstand und Datum)
    gepackt: dict = {}                                     # gepackte Fassungen gemerkter Antworten und der Dateien der Oberfläche (gleiche Schlüssel)
    protocol_version = "HTTP/1.1"
    server_version = "Zeiterfassung"                       # keine Python-Version in der Server-Kopfzeile
    sys_version = ""
    timeout = 120                                          # hängende Verbindungen blockieren keinen Thread auf Dauer

    def log_message(self, fmt, *args):
        """Schreibt kein Zugriffsprotokoll."""
        pass

    def send_error(self, code, message=None, explain=None):
        """Fehler, die http.server selbst meldet (fremde Methode, kaputte Anfragezeile, zu lange Adresse): kurz, als JSON und mit den Schutz-Kopfzeilen
        statt der englischen HTML-Seite der Standardbibliothek."""
        daten = json.dumps({"fehler": FREMDE_ANFRAGE}).encode()
        self.close_connection = True
        try:
            self._kopf_senden(code, {"Content-Type": "application/json; charset=utf-8", "Content-Length": str(len(daten)), "Cache-Control": "no-store", "Connection": "close"})
            if self.command != "HEAD":
                self.wfile.write(daten)
        except OSError:                                        # Gegenstelle ist schon weg
            pass

    def _kopf_senden(self, status: int, kopf: dict, bild: bool = False):
        """Sendet Status, die Kopfzeilen „kopf“ und die Schutz-Kopfzeilen (für Antworten, die nicht über _senden gehen: Umleitung, 304, Fehler).
        bild: Ein App-Symbol darf eine andere Seite im eigenen Netz anzeigen (Cross-Origin-Resource-Policy „cross-origin“). Liest self.headers nicht."""
        self.send_response(status)
        if self._zugang_neu and "Set-Cookie" not in kopf:          # Handy an 8794: gleitende Verlängerung (_handy_zugang)
            kopf = {**kopf, "Set-Cookie": self._zugang_neu}
        for k, v in {**kopf, **schutz_kopf(), **({"Cross-Origin-Resource-Policy": "cross-origin"} if bild else {})}.items():
            self.send_header(k, v)
        self.end_headers()

    def _senden(self, status, daten, typ="application/json; charset=utf-8", kopf=None, merk=None):
        """merk: Schlüssel, unter dem die gepackte Fassung gemerkt wird (enthält den Stand der Daten bzw. der Datei, veraltet also nie)."""
        if not isinstance(daten, (bytes, bytearray)):
            daten = json.dumps(daten, ensure_ascii=False).encode("utf-8")
        kopf = dict(kopf or {})
        komprimierbar = typ.startswith(("text/", "application/json", "application/javascript", "image/svg", "application/manifest", "application/wasm")) or "javascript" in typ
        if komprimierbar and len(daten) > 800 and "gzip" in (self.headers.get("Accept-Encoding") or ""):
            gepackt = self.gepackt.get(merk) if merk is not None else None
            if gepackt is None:
                gepackt = gzip.compress(daten, 6, mtime=0)
                if merk is not None:
                    if len(self.gepackt) > 400:
                        self.gepackt.clear()
                    self.gepackt[merk] = gepackt
            daten = gepackt
            kopf["Content-Encoding"] = "gzip"
        ohne_csp = kopf.pop("ohne-csp", False)          # nur ein Merker für diese Stelle, keine Kopfzeile
        grund = {"Content-Type": typ, "Vary": "Accept-Encoding",
                 "X-Version": VERSION,                     # ein noch offener Tab erkennt daran, dass sein Skript veraltet ist
                 "Content-Length": str(len(daten)), "Cache-Control": kopf.pop("Cache-Control", "no-store"),
                 **({"Content-Security-Policy": CSP} if typ.startswith("text/html") and not ohne_csp else {})}
        # Das App-Symbol darf eine andere Seite im eigenen Netz anzeigen (z. B. eine Startseite); alles andere bleibt same-origin.
        self._kopf_senden(status, {**grund, **kopf}, bild=typ.startswith("image/") and status == 200)
        self.wfile.write(daten)

    def _demo_db(self):
        """Die Demo-Datenbank (gemeinsam für alle Anschlüsse); wird bei Bedarf angelegt oder neu befüllt."""
        h = next(k for k in type(self).__mro__ if "demo_pfad" in k.__dict__)      # die freigegebenen Anschlüsse teilen sich die Demo-Datenbank mit dem Hauptanschluss
        with _DEMO_SCHLOSS:
            if h.demo_db is None:
                h.demo_db = Db(h.demo_pfad)
            if not h.demo_db.tage_alle() or not demo.passt(h.demo_db):      # leer, oder die Regeln (Profil) haben sich seit dem Befüllen geändert
                demo.zuruecksetzen(h.demo_db)
            return h.demo_db

    def _koerper_lesen(self):
        """Den Anfragekörper ganz abholen, nach Pfad-, Host- und Zugangsprüfung und vor allem anderen. Zwei Gründe: Ein Rest in der Verbindung würde als nächste
        Anfrage gelesen, und ein langsamer oder abgebrochener Upload darf nicht innerhalb der Schreibsperre auf Daten warten.
        Erst nach den Prüfungen, damit ein Gerät ohne Zugang keine 8 MB in den Speicher schieben und keinen Thread warten lassen kann.
        Was sich nicht sauber abholen lässt (zu groß, in Stücken, unvollständig), beendet die Verbindung."""
        self.close_connection = True                         # gilt, bis der Körper vollständig gelesen ist
        if self.headers.get("Transfer-Encoding"):
            raise Fehler("Transfer-Encoding wird nicht unterstützt")
        laengen = self.headers.get_all("Content-Length") or ["0"]
        laenge = laengen[0].strip(" \t")
        if len(laengen) > 1 or not re.fullmatch(r"[0-9]{1,9}", laenge):   # zwei Angaben oder „+5“/„0_5“ (nähme int() an): ein Proxy davor sähe die Grenze der Anfrage anders
            raise Fehler("Ungültige Content-Length")
        n = int(laenge)
        if n > MAX_BODY:
            raise Fehler("Anfrage zu groß (höchstens 8 MB)", 413)
        koerper = self.rfile.read(n) if n else b""
        if len(koerper) < n:
            raise ConnectionError("Anfrage unvollständig")
        self._koerper = koerper
        self.close_connection = self._verbindung_schliessen

    def _ungelesenes_verwerfen(self):
        """Nach einer Ablehnung vor dem Lesen des Körpers (sanftes Schließen): Liegt der Körper noch ungelesen im Empfangspuffer, schickt das System beim
        Schließen ein RST (unter Windows sicher zu sehen), und die Gegenseite verliert die schon gesendete Antwort. Deshalb erst die Senderichtung schließen, dann höchstens
        NACHLESEN_HOECHSTENS Bytes in NACHLESEN_FRIST abholen und verwerfen, stückweise: Ein Gerät ohne Zugang hält so weder Speicher noch länger als die Frist einen Thread."""
        ende = time.monotonic() + NACHLESEN_FRIST
        gelesen = 0
        try:
            self.connection.shutdown(socket.SHUT_WR)
            while gelesen < NACHLESEN_HOECHSTENS and (rest := ende - time.monotonic()) > 0:
                self.connection.settimeout(rest)
                stueck = self.connection.recv(min(16384, NACHLESEN_HOECHSTENS - gelesen))
                if not stueck:
                    break
                gelesen += len(stueck)
        except OSError:                                      # Gegenseite schon weg oder Frist um: nichts mehr zu retten
            pass

    def _body(self):
        """Der Anfragekörper als JSON-Objekt. Fehler 400 bei ungültigem JSON, Nicht-Objekt oder unendlichen Zahlen."""
        try:                                                 # NaN, Infinity und 1e999 liest Python als Zahl; beim Umrechnen würde daraus ein interner Fehler
            d = json.loads(self._koerper or b"{}", parse_float=_endliche_zahl, parse_constant=_keine_konstante)
        except (ValueError, RecursionError):                 # RecursionError: zu tief verschachtelt
            raise Fehler("Ungültiges JSON")
        if not isinstance(d, dict):
            raise Fehler("JSON-Objekt erwartet")
        return d

    def _host_pruefen(self):
        """Gegen DNS-Rebinding: Eine fremde Seite, deren Name per DNS auf diesen Rechner zeigt, käme sonst als „eigene Seite“ an die Daten.
        Mit Liste (HO_HOSTS) gilt nur die Liste, ohne Liste nur IP-Adressen und localhost; Namen (z. B. des Proxys) gehören in die Liste.
        Ausnahme: Die Browser-Fassung hat keinen Anschluss im Netz. Fehler 421 sonst."""
        host = (self.headers.get("Host") or "").strip().lower()
        meldung = NAME_EINTRAGEN if plattform() == "server" else UNBEKANNTE_ADRESSE    # nur auf dem Server kann die Person HO_HOSTS selbst setzen
        if self.erlaubte_hosts and host not in self.erlaubte_hosts:
            raise Fehler(meldung, 421)
        if (self.nur_ablage or self.fern) and not _ist_ip(host):
            raise Fehler(UNBEKANNTE_ADRESSE, 421)
        if not self.erlaubte_hosts and plattform() != "browser" and not _ist_ip(host) and not _ist_localhost(host):
            raise Fehler(meldung, 421)
        if self.fern and host != self._eigene_adresse():     # das Zugangs-Cookie hängt am Host-Kopf: nur die Adresse, die diese Anfrage wirklich erreicht hat
            raise Fehler(UNBEKANNTE_ADRESSE, 421)

    def _eigene_adresse(self) -> str:
        """Adresse und Anschluss, über die diese Verbindung angekommen ist (IPv6 in eckigen Klammern)."""
        ip, port = self.connection.getsockname()[:2]
        return (f"[{ip}]" if ":" in ip else ip).lower() + f":{port}"

    def _zugang_pruefen(self, methode: str, pfad: str) -> bool:
        """Nur lokale Fassungen (Desktop, Handy): Der Dienst lauscht zwar nur im eigenen Gerät, dort erreicht ihn aber jedes Programm. Deshalb gilt
        je Start ein Zugangsgeheimnis: Die Hülle gibt es dem eigenen Fenster als Cookie mit; ohne das Cookie gibt es nichts, auch nicht die Oberfläche.
        Einstieg ohne Cookie: GET /?z=<Einmal-Token> (daten.einmal, so öffnet der Desktop-Starter sein Fenster, Fund 8) oder /?z=<Geheimnis>
        (Prüfwerkzeuge, die es aus laeuft.json kennen) setzt es und leitet auf / um. -> True, wenn umgeleitet wurde.
        Am Handy (8794) gilt _handy_zugang."""
        if not self.zugang:
            return False
        if self.fern:
            return self._handy_zugang(methode, pfad)
        if any(name == ZUGANG_COOKIE and hmac.compare_digest(wert.encode(), self.zugang.encode()) for name, wert in self._kekse):
            return False
        anfrage = self.path.partition("?")[2]
        if methode == "GET" and pfad == "/" and anfrage.startswith("z=") and (
                hmac.compare_digest(anfrage.encode(), ("z=" + self.zugang).encode()) or einmal.einmal_einloesen(self.zugang, anfrage[2:])):
            self._kopf_senden(303, {"Location": "/", "Set-Cookie": f"{ZUGANG_COOKIE}={self.zugang}; Path=/; HttpOnly; SameSite=Strict",
                                    "Cache-Control": "no-store", "Content-Length": "0"})
            return True
        raise Fehler("Kein Zugang", 403)

    def _handy_zugang(self, methode: str, pfad: str) -> bool:
        """Zugang am Handy (8794, seit 10.12.2026, S5): ein Cookie eines verbundenen Handys (anschluesse.handy_pruefen; einmal am Tag neu gesetzt,
        gleitend HANDY_COOKIE_DAUER) oder GET /?z=<Einmal-Code aus dem QR> (anschluesse.handy_einloesen). Sonst 403. -> True, wenn umgeleitet wurde.
        Das Cookie gilt nur an der Adresse und dem Anschluss, an denen es eingelöst wurde (in geraet.json gemerkt, nicht nur der Host-Kopf)."""
        for name, wert in self._kekse:
            if name == ZUGANG_COOKIE and (verlaengern := anschluesse.handy_pruefen(self.daten_ordner, wert, self._eigene_adresse())) is not None:
                self._zugang_neu = self._handy_keks(wert) if verlaengern else None
                return False
        anfrage = self.path.partition("?")[2]
        if methode == "GET" and pfad == "/" and anfrage.startswith("z="):
            wert = anschluesse.handy_einloesen(self.daten_ordner, anfrage[2:], self._eigene_adresse(), self.headers.get("User-Agent") or "")
            if wert:
                self._kopf_senden(303, {"Location": "/", "Set-Cookie": self._handy_keks(wert), "Cache-Control": "no-store", "Content-Length": "0"})
                return True
            raise Fehler(anschluesse.HANDY_CODE_UNGUELTIG, 403)
        raise Fehler("Kein Zugang", 403)

    @staticmethod
    def _handy_keks(wert: str) -> str:
        """Set-Cookie eines Handys an 8794: HANDY_COOKIE_DAUER, SameSite=Lax (der Aufruf kommt aus der Kamera-App)."""
        return f"{ZUGANG_COOKIE}={wert}; Path=/; HttpOnly; Max-Age={anschluesse.HANDY_COOKIE_DAUER}; SameSite=Lax"

    def _herkunft_pruefen(self):
        """Schreibzugriffe nur von der eigenen Seite. Eine fremde Webseite kann ohne Rückfrage des Browsers nur „einfache“ Anfragen schicken
        (kein application/json); der Browser meldet außerdem, ob die Anfrage von einer fremden Seite kommt (Sec-Fetch-Site, sonst Origin)."""
        if (self.headers.get("Content-Type") or "").split(";")[0].strip().lower() != "application/json":
            raise Fehler("Content-Type application/json erwartet", 415)
        sfs = (self.headers.get("Sec-Fetch-Site") or "").lower()
        if sfs:
            if sfs not in ("same-origin", "none"):
                raise Fehler("Anfrage von einer fremden Seite abgelehnt", 403)
            return
        herkunft = self.headers.get("Origin")
        if herkunft:
            host = herkunft.split("://", 1)[-1].lower()
            eigene = {(self.headers.get(k) or "").split(",")[0].strip().lower() for k in ("Host", "X-Forwarded-Host")} - {""}
            if host not in eigene:
                raise Fehler("Anfrage von einer fremden Seite abgelehnt", 403)

    def _bearbeiten(self, methode):
        """Gemeinsamer Ablauf für GET, PUT, POST und DELETE: Pfad, Host und Zugang prüfen, dann Körper lesen, Herkunft prüfen, Route ausführen, Antwort senden.
            Fehler werden als JSON gemeldet: Eingabefehler mit ihrem Status, Speicherfehler als 503, Unerwartetes als 500 (Details nur im Protokoll)."""
        pfad = self.path.split("?")[0]
        self._verbindung_schliessen = self.close_connection     # was die Anfrage selbst verlangt (Connection: close)
        self.close_connection = True                             # bis der Körper gelesen ist: Eine Ablehnung davor lässt ihn ungelesen, er darf nie als nächste Anfrage gelten
        self._koerper = None                                     # None = Körper dieser Anfrage noch nicht gelesen
        self._kekse = self._kekse_lesen()                        # je Anfrage neu: eine Keep-alive-Verbindung trägt mehrere Anfragen
        self._zugang_neu = None                                  # ebenso: ein verlängertes Handy-Cookie gilt nur für diese Antwort
        # Freigabe aus: Eine offene Keep-alive-Verbindung behält keinen Zugriff, auch nicht, solange shutdown() noch auf die Schleife des Dienstes wartet
        if (self.nur_ablage and self.server is not anschluesse._freigabe["dienst"]) or (self.fern and self.server is not anschluesse._oberflaeche["dienst"]):
            return
        try:
            if self.nur_ablage and pfad != "/api/ablage" and not pfad.startswith("/api/ablage/"):
                raise Fehler("Nicht gefunden", 404)
            self._host_pruefen()
            if self._zugang_pruefen(methode, pfad):
                return
            self._koerper_lesen()
            if methode == "GET" and not pfad.startswith("/api/") and pfad != "/health":
                return self._statisch(pfad)
            if methode != "GET":
                self._herkunft_pruefen()
            g = re.match(r"/api/(?:monat|monatsnachweis|woche|jahr|horest|urlaub|krank|steuer|kalender|feiertage|gleitzeit/verlauf|kappung)/(\d{4})", pfad)
            if g:
                _jahr(g[1])
            merk = None
            if methode == "GET" and pfad not in NICHT_MERKEN and not pfad.startswith(NICHT_MERKEN_ANFANG):
                h = self.__class__
                merk = (pfad, self._demo_an(), self.db.gen, h.demo_db.gen if h.demo_db else -1, konfig.regelstand_nr(), date.today())
                gemerkt = h.antworten.get(merk)                  # ein Zugriff: ein anderer Thread kann den Merker jederzeit leeren
                if gemerkt is not None:
                    return self._senden(200, gemerkt, merk=merk)
            r = self._route(methode, pfad) if methode == "GET" else self._schreiben(methode, pfad)
            if r is not None:
                daten = json.dumps(r, ensure_ascii=False).encode("utf-8")
                if merk and merk[2] == self.db.gen:
                    if len(self.antworten) > 400:
                        self.antworten.clear()
                    self.antworten[merk] = daten
                    return self._senden(200, daten, merk=merk)
                self._senden(200, daten)
        except Fehler as e:
            antwort = {**e.zusatz, "fehler": str(e), **({"kennung": e.kennung} if e.kennung else {})}
            if self._koerper is not None:
                return self._senden(e.status, antwort)
            self._senden(e.status, antwort, kopf={"Connection": "close"})     # die Gegenseite schickt auf dieser Verbindung nichts mehr nach
            self._ungelesenes_verwerfen()
        except (ConnectionError, TimeoutError):               # die Gegenseite hat die Verbindung beendet: nichts zu melden
            self.close_connection = True
        except (sqlite3.Error, OSError) as e:  # Datenbank beschädigt oder gesperrt, Speicher voll: klare Meldung, Details nur ins Protokoll
            protokoll.melden(f"speicher {methode} {_muster(pfad)} {type(e).__name__}", f"Speicherfehler bei {methode} {_ort(pfad)}: {protokoll.fehler_text(e)}")
            self.close_connection = True
            self._senden(503, {"fehler": SPEICHERFEHLER_LESEN if methode == "GET" else SPEICHERFEHLER_SCHREIBEN})
        except Exception as e:  # unerwartet: Details nur ins Protokoll, nicht an den Browser
            protokoll.melden(f"fehler {methode} {_muster(pfad)} {type(e).__name__}", f"Fehler bei {methode} {_ort(pfad)}: {protokoll.fehler_text(e)}")
            self.close_connection = True
            if methode != "GET" and isinstance(e, (ValueError, TypeError, KeyError)):
                self._senden(400, {"fehler": UNGUELTIGE_EINGABE})
            else:
                self._senden(500, {"fehler": INTERNER_FEHLER})

    def _schreiben(self, methode: str, pfad: str):
        """Schreibzugriffe nacheinander: Prüfen und Speichern gehören zusammen (z. B. Höchstzahl der Gleittage). Schlösser in der festen Reihenfolge
        erst sync._SCHLOSS, dann db.lock (wie die Automatik). Das Synchronisieren und die Werkseinstellungen (NUR_SYNC_SCHLOSS) nehmen hier nur _SCHLOSS:
        Ihre Netz-Zugriffe halten keine Lese- und Schreibzugriffe auf; die Werkseinstellungen nehmen db.lock danach selbst. EIGENES_SCHLOSS braucht kein db.lock (eigenes Schloss in der Route).
        Rückgabe wie _route."""
        if pfad == "/api/abgleich" or pfad.startswith("/api/abgleich/") or pfad in NUR_SYNC_SCHLOSS:
            with sync._SCHLOSS:
                return self._route(methode, pfad)
        if pfad in UNTER_SYNC_SCHLOSS or self._sync_modul_wechselt(methode, pfad):
            with sync._SCHLOSS, self.db.lock:
                return self._route(methode, pfad)
        if pfad in EIGENES_SCHLOSS:
            return self._route(methode, pfad)
        with self.db.lock:
            return self._route(methode, pfad)

    def _sync_modul_wechselt(self, methode: str, pfad: str) -> bool:
        """Schaltet diese Anfrage (PUT /api/konfig) das Modul „Sync“ dieses Geräts um? Nur dann gehört sie unter sync._SCHLOSS (Zurücksetzen
        von Zählstand und Partner, sync.modul_wechselt); jede andere Regeländerung wartet nicht auf einen laufenden Sync."""
        if methode != "PUT" or pfad != "/api/konfig":
            return False
        werte = self._body().get("werte")
        ab_aus = self._sync_modul_wahl(werte) if isinstance(werte, dict) else None
        return ab_aus is not None and sync.modul_wechselt(self.daten_ordner, ab_aus)

    def _kekse_lesen(self) -> list:
        """Zerlegt den Cookie-Kopf dieser Anfrage einmal -> Liste von (Name, Wert); gleiche Namen bleiben alle erhalten."""
        return [(name, wert) for name, gleich, wert in (c.strip().partition("=") for c in (self.headers.get("Cookie") or "").split(";")) if gleich]

    def _demo_an(self) -> bool:
        """Ist das Demo-Cookie dieser Anfrage gesetzt?"""
        return ("ho_demo", "1") in self._kekse

    def _route(self, m, p):
        """Die Schnittstelle: ordnet Methode „m“ und Pfad „p“ der passenden Aktion zu und gibt die JSON-Antwort zurück (None, wenn schon gesendet).
            Wählt die Demo-Datenbank, wenn das Demo-Cookie gesetzt ist (nicht auf dem Anschluss der Freigabe). Unbekannte Pfade ergeben Fehler 404."""
        oberflaeche = not self.nur_ablage                     # auf 8793 wirkt kein Cookie der Oberfläche: ein fremdes Gerät legte sonst die Demo-Datenbank an
        if oberflaeche:
            design.setze("#" + dict(self._kekse).get("ho_akzent_hex", "").lstrip("#"))      # Akzentfarbe der Oberfläche für die Exportdateien
        demo_an = oberflaeche and self._demo_an()
        db = self._demo_db() if demo_an else self.db
        for gruppe in (self._routen_oberflaeche, self._routen_export, self._routen_bericht, self._routen_zeiten, self._routen_urlaub,
                       self._routen_sicherung, self._routen_sync, self._routen_ablage, self._routen_einstellungen):
            r = gruppe(m, p, db, demo_an)
            if r is not NICHT_ZUSTAENDIG:
                return r
        raise Fehler("Nicht gefunden", 404)

    def _ziel(self):
        """Das Ziel für Sicherung und Synchronisieren: auf dem Server dessen eigene Ablage, sonst das Ziel des Handys oder aus der Umgebung."""
        if plattform() == "server" and not self.handy_ziel:   # der Server ist selbst die Ablage: Ordner „sync“ in seinen Daten
            return ablage_des_servers(self.daten_ordner)
        return self.handy_ziel or sicherung.ziel_aus_umgebung(self.daten_ordner)

    def _statisch(self, pfad):
        """Liefert eine Datei der Oberfläche (mit ETag und gepackt, wenn möglich). Pfade mit Nullzeichen oder Rückwärtsstrich und unbekannte Dateien ergeben 404."""
        if pfad in ("", "/"):
            pfad = "/index.html"
        if "\x00" in pfad or "\\" in pfad:
            raise Fehler("Nicht gefunden", 404)
        if pfad == "/mobil" and plattform() == "server":       # ohne den Schrägstrich am Ende stimmen die Adressen in der Seite nicht: umleiten
            self._kopf_senden(301, {"Location": "/mobil/", "Content-Length": "0"})
            return
        # /mobil/: die Web-App ohne Server (fürs iPhone), wenn ihr Bau neben der App liegt. Sie bringt ihre eigene Sicherheitsrichtlinie mit (Rechenkern als WebAssembly);
        # die Seite bekommt dazu WEBAPP_CSP als Kopf, Rechenkern und Dienst-Skript WORKER_CSP.
        mobil = pfad.startswith("/mobil/") and plattform() == "server"
        wurzel = WEBAPP if mobil else WEB
        if mobil:
            pfad = pfad[len("/mobil"):]
            if pfad == "/":
                pfad = "/index.html"
        daten = None
        if not mobil and pfad.lstrip("/") in buendel.NAMEN:            # entsteht im Speicher; der ETag folgt dem Inhalt, nicht einer Datei
            daten, etag = buendel_der_oberflaeche(pfad.lstrip("/"))
        else:
            voll = os.path.normpath(os.path.join(wurzel, pfad.lstrip("/")))
            if not voll.startswith(wurzel + os.sep) or not os.path.isfile(voll):    # bleibt immer im Ordner web (kein ../, keine absoluten Pfade)
                raise Fehler("Nicht gefunden", 404)
            liste = None if mobil else web_liste()
            if liste is not None and os.path.relpath(voll, wurzel).replace(os.sep, "/") not in liste:   # Rest eines alten Ordners oder abgelegt
                raise Fehler("Nicht gefunden", 404)
            if os.path.normcase(os.path.relpath(voll, wurzel)) == "index.html":       # /./index.html, /index.html/ (unter Windows auch /index.html.) sind dieselbe Seite: gebündelt, nicht roh
                pfad = "/index.html"
            st = os.stat(voll)
            etag = f'"{VERSION}-{st.st_mtime_ns:x}-{st.st_size:x}"'
        typ = mimetypes.guess_type(pfad)[0] or "application/octet-stream"
        if pfad.endswith(".webmanifest"):
            typ = "application/manifest+json"
        # Skript und Gestaltung ruft die Seite mit der Versions-Kennung auf: so darf der Browser sie behalten, ohne nachzufragen.
        # Eine neue Version hat eine neue Adresse. Die Seite selbst und alles ohne (oder mit fremder) Kennung wird immer geprüft, ebenso die
        # Prüfversion: Sie bleibt über viele Stände gleich (Plan 8a), behalten hieße alte Skripte.
        fest = not mobil and VERSION != PRUEFVERSION and pfad != "/index.html" and self.path.partition("?")[2] == f"v={VERSION}"
        behalten = "public, max-age=31536000, immutable" if fest else "no-cache"
        if self.headers.get("If-None-Match") == etag:                  # unverändert: nur 304, die Datei bleibt im Gerät
            self._kopf_senden(304, {"ETag": etag, "Cache-Control": behalten, "Content-Length": "0"}, bild=typ.startswith("image/"))
            return
        if daten is None:
            daten = _datei_lesen(voll)
        if pfad == "/index.html" and not mobil:
            daten = mit_kennung(buendel.mit_buendel(daten.decode("utf-8"))).encode("utf-8")
        richtlinie = _mobil_csp(pfad, typ) if mobil else ""
        kopf = {"ETag": etag, "Cache-Control": behalten, **({"ohne-csp": True} if mobil else {}), **({"Content-Security-Policy": richtlinie} if richtlinie else {})}
        self._senden(200, daten, typ + ("; charset=utf-8" if typ.startswith("text/") or typ.endswith("javascript") else ""), kopf, merk=("datei", mobil, pfad, etag))

    def do_GET(self):
        """GET-Anfrage."""
        self._bearbeiten("GET")

    def do_PUT(self):
        """PUT-Anfrage."""
        self._bearbeiten("PUT")

    def do_POST(self):
        """POST-Anfrage."""
        self._bearbeiten("POST")

    def do_DELETE(self):
        """DELETE-Anfrage."""
        self._bearbeiten("DELETE")


def _mobil_csp(pfad: str, typ: str) -> str:
    """Richtlinie als Kopf für eine Datei der Web-App unter /mobil/ (pfad ohne /mobil): WEBAPP_CSP für die Seite, WORKER_CSP für Rechenkern und Dienst-Skript, sonst leer."""
    return WEBAPP_CSP if typ == "text/html" else WORKER_CSP if pfad in WORKER_SKRIPTE else ""


def _hosts(liste: str, port: int) -> frozenset:
    """„127.0.0.1:{port},localhost:{port}“ -> Menge der erlaubten Host-Angaben; {port} steht für den wirklich belegten Port."""
    return frozenset(h.strip().lower().replace("{port}", str(port)) for h in (liste or "").split(",") if h.strip())


def _muster(pfad: str) -> str:
    """Routenmuster fürs Protokoll: die ersten beiden Teile des Pfads (/api/woche/2031/2 -> /api/woche), ohne Datum und Namen dahinter."""
    return "/".join(pfad.split("/")[:3])


def _ort(pfad: str) -> str:
    """Pfad im Text des Protokolls: nur das Routenmuster, voll nur mit HO_DEBUG=1."""
    return pfad if protokoll.ausfuehrlich() else _muster(pfad)


def handler_erstellen(daten: str, zugang: str = ""):
    """Datenbank öffnen und die Bearbeitung der Anfragen daran binden, noch ohne Anschluss ans Netz -> (Handler-Klasse, Datenbank).
    Die Browser-Fassung (mobil/web) benutzt sie direkt, alle anderen über erstellen()."""
    os.makedirs(daten, exist_ok=True)                        # erster Start: der Datenordner entsteht von selbst
    alt, neu = os.path.join(daten, "homeoffice.db"), os.path.join(daten, "zeiterfassung.db")
    if os.path.exists(alt) and not os.path.exists(neu):      # Umbenennung 15.11.2026 (Projekt homeoffice -> zeiterfassung)
        os.rename(alt, neu)
    g = sicherung.geraet_lesen(daten)
    db = Db(neu, g["geraet"])
    db.lebende = sync.lebende_kennungen(g)               # eigene Änderungen vor dem ersten Synchronisieren kürzen wie danach (db.fassung_kuerzen)
    sicherung.rechte_schuetzen(daten)                        # nach Db: eine eben angelegte Datenbank ist dabei
    konfig.profile_aus_ordner(os.path.join(daten, konfig.PROFIL_ORDNER))   # weitere feste Profile (z. B. private); vor laden(): das Voreinstellungs-Profil gibt die Grundregeln
    konfig.laden(db)
    papierkorb.aufraeumen(db)                                # beim Start, weil GET /api/papierkorb nie löscht
    h = type("H", (Handler,), {"db": db, "demo_db": None, "demo_pfad": os.path.join(daten, "demo.db"), "daten_ordner": daten, "antworten": {}, "gepackt": {}, "handy_ziel": None, "beenden": None, "zugang": zugang})
    return h, db


def erstellen(daten: str, port: int, host="127.0.0.1", hosts: str = "", zugang: str = "", ausweichen: bool = False):
    """hosts: erlaubte Host-Angaben (HO_HOSTS; Desktop und Handy nennen ihre eigene Adresse), leer = nur IP-Adressen und localhost.
    zugang: Zugangsgeheimnis der lokalen Fassungen (siehe Handler._zugang_pruefen), leer = keines (Server hinter dem eigenen Proxy).
    ausweichen: Ist port belegt (OSError beim Binden), auf einem freien Port starten; die Datenbank bleibt dieselbe, geöffnet wird sie nur einmal."""
    h, db = handler_erstellen(daten, zugang)
    try:
        httpd = Dienst((host, port), h)
    except OSError:
        if not ausweichen:
            raise
        httpd = Dienst((host, 0), h)
    h.erlaubte_hosts = _hosts(hosts, httpd.server_address[1])
    if plattform() in MIT_ADRESSE and sicherung.geraet_lesen(daten).get("freigabe"):   # war beim letzten Mal an: wieder freigeben
        try:
            freigabe_schalten(h, True)
        except OSError:
            print("Freigabe: Anschluss belegt", flush=True)
    if plattform() == "desktop" and sicherung.geraet_lesen(daten).get("oberflaeche"):
        try:
            oberflaeche_schalten(h, daten, True)
        except OSError:
            print("Freigabe der Oberfläche: Anschluss belegt", flush=True)
    return httpd, db


def daten_beschreibbar(daten: str) -> bool:
    """Kann die App in daten schreiben? Echte Probe (Datei anlegen in daten und im vorhandenen Ordner „sicherung“, vorhandene Datenbank
    zum Anhängen öffnen), weil os.access Rechte nicht so sieht wie das Schreiben selbst; ein gesperrter Ordner „sicherung“ ließe sonst jede
    Nachtsicherung still scheitern. Legt einen fehlenden Datenordner an, nie „sicherung“. -> True oder False, nie ein Fehler."""
    try:
        os.makedirs(daten, exist_ok=True)
        for ordner in (daten, os.path.join(daten, SICHERUNG_ORDNER)):
            if os.path.isdir(ordner):
                with tempfile.TemporaryFile(dir=ordner):
                    pass
        for name in DATEN_DATEIEN:
            if os.path.exists(pfad := os.path.join(daten, name)):
                with open(pfad, "ab"):
                    pass
    except OSError:
        return False
    return True


class Notdienst(BaseHTTPRequestHandler):
    """Antwort, solange der Datenordner gesperrt ist: jede Anfrage (auch /health) 503 mit festem Text, ohne Pfad und ohne Fehlerdetails."""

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
        for name, wert in {**schutz_kopf(), "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store",
                           "Content-Security-Policy": NOTDIENST_CSP, "Content-Length": str(len(inhalt))}.items():
            self.send_header(name, wert)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(inhalt)

    do_GET = do_HEAD = do_POST = do_PUT = do_DELETE = antworten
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


def notdienst_oder_none(daten: str, port: int, host: str):
    """Datenordner beschreibbar: None (normaler Start folgt). Sonst Meldung mit Ordner im Log und ein Notdienst auf host:port
    (läuft statt eines Absturzes, sonst startete Docker die App endlos neu)."""
    if daten_beschreibbar(daten):
        return None
    print(log_daten_gesperrt(daten), flush=True)
    httpd = Dienst((host, port), Notdienst)
    print(NOTDIENST_START.format(port=httpd.server_address[1]), flush=True)
    return httpd


SICHERUNG_UHRZEIT = (3, 10)                                 # Stunde, Minute der Nachtsicherung


def _sicherung_schleife(db: Db, daten: str, warten=time.sleep):
    """Jede Nacht eine Sicherung, nur wenn die Datenbank Tage hat. Beim Start wird die von heute nachgeholt, wenn sie fehlt: Ein Neustart um die Sicherungszeit herum
    (Update, Stromausfall) ließ sie sonst ausfallen, weil die Schleife danach bis zur nächsten Nacht wartet."""
    tagessicherung(db, daten)
    while True:
        jetzt = datetime.now()
        ziel = jetzt.replace(hour=SICHERUNG_UHRZEIT[0], minute=SICHERUNG_UHRZEIT[1], second=0, microsecond=0)
        if ziel <= jetzt:
            ziel += timedelta(days=1)
        warten((ziel - jetzt).total_seconds())
        ordner = os.path.join(daten, SICHERUNG_ORDNER)
        _sicherung_versuchen(ordner, lambda: sichern_wenn_tage(db, ordner))


SICHERUNG_ZEILE = "Nachtsicherung geschrieben: {datei}, {kb} kB, {dauer} ms"   # nur der Dateiname: der Pfad trüge den Datenordner


def sichern_wenn_tage(db: Db, ordner: str, nur_wenn_fehlt: bool = False) -> bool:
    """Die eine Bedingung für Nachtschleife und Start: sichert die Datenbank nach ordner, wenn sie Tage hat (eine leere verdrängte sonst nach
    sieben Nächten jede Sicherung mit Daten); nur_wenn_fehlt (Start): nur, wenn die Sicherung von heute fehlt. Ein Erfolg kommt mit Datei,
    Größe und Dauer ins Protokoll (SICHERUNG_ZEILE). -> True, wenn gesichert. Fehler von db.sicherung gehen weiter (_sicherung_versuchen)."""
    if not db.hat_tage():
        return False
    if nur_wenn_fehlt and (sicherung_stand(ordner) or {}).get("datei") == f"zeiterfassung-{date.today().isoformat()}.db":
        return False
    beginn = time.monotonic()
    ziel = db.sicherung(ordner)
    print(SICHERUNG_ZEILE.format(datei=os.path.basename(ziel), kb=os.path.getsize(ziel) // 1024, dauer=round((time.monotonic() - beginn) * 1000)),
          flush=True)
    return True


def _sicherung_versuchen(ordner: str, schritt):
    """Führt schritt (eine Sicherung nach ordner) aus und merkt Zeit und Ergebnis (nacht_versuch_merken), damit die Seite Sicherung und „Zu tun“
    einen Fehler sofort zeigen. Ein Fehler steht mit Art und Stapel, ohne Meldungstext im Log (protokoll.fehler) und geht nie weiter: Start und Nachtschleife laufen weiter.
    Gelingt er, probt _probe_starten die jüngste Sicherung im Hintergrund. Die Web-App ohne Server (browser) hat keine Nachtsicherung: dort wird nichts gemerkt.
    Rückgabe: der Faden der Probe oder None."""
    try:
        schritt()
        ok = True
    except Exception as e:                                   # jede Art (Rechte, voller Datenträger, kaputte Datei): nur sichtbar machen
        protokoll.fehler("Sicherung fehlgeschlagen", e)
        ok = False
    if plattform() == "browser":
        return None
    nacht_versuch_merken(ordner, ok)
    return _probe_starten(ordner) if ok else None


def _probe_starten(ordner: str) -> threading.Thread:
    """Startet _probe_versuchen in einem eigenen Faden: Die Probe hält weder den Start (Android sichert vor dem Dienst) noch Kommen und Gehen auf,
    sie nimmt das Schloss der echten Datenbank nie. Rückgabe: der Faden."""
    faden = threading.Thread(target=_probe_versuchen, args=(ordner,), daemon=True)
    faden.start()
    return faden


def _probe_versuchen(ordner: str) -> None:
    """Wiederherstell-Probe (db.wiederherstell_probe) der jüngsten Sicherung in ordner, auch einer, die beim Start schon da war (nach einem Neustart
    ist das gemerkte Ergebnis weg). Merkt Zeit und Ergebnis (probe_merken); ein Fehler steht mit Art und Stapel, ohne Meldungstext im Log (protokoll.fehler). Ohne Sicherung nichts."""
    stand = sicherung_stand(ordner)
    if not stand:
        return
    try:
        wiederherstell_probe(os.path.join(ordner, stand["datei"]))
        ok = True
    except Exception as e:                                   # jede Art: nur sichtbar machen, nie den Faden der Nachtsicherung beenden
        protokoll.fehler("Wiederherstell-Probe fehlgeschlagen", e)
        ok = False
    probe_merken(ordner, ok)


TAGESSICHERUNG_SCHLOSS = threading.Lock()                  # Start und Automatik können zugleich sichern; beide schrieben sonst dieselbe .teil-Datei


def tagessicherung(db: Db, daten: str):
    """Beim Start und (Windows, Android) am ersten Durchgang eines neuen Tages: Gibt es für heute noch keine Sicherung, die Datenbank jetzt in den Ordner „sicherung“ legen (die letzten sieben bleiben).
    Lokale Fassungen laufen nachts meist nicht; auf dem Server holt das eine Nachtsicherung nach, die wegen eines Neustarts ausfiel.
    Scheitert sie, merkt _sicherung_versuchen das, der Start geht weiter. Rückgabe: der Faden der Wiederherstell-Probe, None bei Fehler."""
    ordner = os.path.join(daten, SICHERUNG_ORDNER)
    with TAGESSICHERUNG_SCHLOSS:
        return _sicherung_versuchen(ordner, lambda: sichern_wenn_tage(db, ordner, nur_wenn_fehlt=True))


HOST_ANGABE = re.compile(r"\[([^\]]+)\](?::[0-9]{1,5})?|([^:\[\]]+)(?::[0-9]{1,5})?")   # [IPv6]:Anschluss oder Name/IPv4:Anschluss


def _ist_ip(host: str) -> bool:
    """Ist die Host-Angabe (mit oder ohne Anschluss) eine IP-Adresse? Ein Name kann per DNS auf eine fremde Seite zeigen (DNS-Rebinding), eine IP nicht."""
    teile = HOST_ANGABE.fullmatch(host)
    if not teile:
        return False
    try:
        ipaddress.ip_address(teile.group(1) or teile.group(2))
        return True
    except ValueError:
        return False


def _ist_localhost(host: str) -> bool:
    """Ist die Host-Angabe (mit oder ohne Anschluss) „localhost“? Der Name zeigt immer auf das eigene Gerät."""
    teile = HOST_ANGABE.fullmatch(host)
    return bool(teile) and teile.group(2) == "localhost"


def _update_pruefen(daten: str, heute: date) -> None:
    """Fragt in der Windows- und der Android-App nach einer neuen Version, wenn es fällig ist (update.pruefen: alle 30 Tage, mit Selbst-Update täglich,
    abschaltbar), und lädt dort ein neueres Paket (update.paket_laden, Schnittstelle U).
    Auf dem Server (Docker) nur im Dienst eines Admins hinter dem Anmeldedienst (SERVER_ADMIN, gesetzt von _update_erlaubt), in der Web-App nie.
    Nie in Prüfläufen (Umgebung OHNE_UPDATE) und mit Prüfversion nur gegen den lokalen Prüf-Spiegel (update.spiegel_aktiv): Ihre Nummer liegt sonst
    über jedem Release, ein Hinweis käme nie. Ein Fehler hält die Automatik nicht an; ins Protokoll kommen Art und Stapel, ohne Meldungstext.
    Rückgabe: der Faden des Downloads (_laden_starten) oder None."""
    if update_gesperrt():
        return None
    if plattform() not in MIT_UPDATE_PRUEFUNG and not (plattform() == "server" and SERVER_ADMIN.is_set()):
        return None
    try:
        update.pruefen(daten, heute)
    except Exception as e:
        protokoll.fehler("Update-Prüfung", e)
        return None
    return _laden_starten(daten, heute) if plattform() in update.SELBST else None


_UPDATE_LAEDT = threading.Lock()                           # höchstens ein Download des Selbst-Updates zugleich


def _laden_starten(daten: str, heute: date):
    """Startet update.paket_laden in einem eigenen Daemon-Faden: Ein Download (bis update.ZEITLIMIT_GESAMT) hält Synchronisieren, Sicherung und
    Freigabe-Angleich der Automatik nicht an. Läuft schon einer, nichts. -> der Faden oder None."""
    if not _UPDATE_LAEDT.acquire(blocking=False):
        return None
    art = plattform()

    def laden():
        """Lädt; ein Fehler kommt mit Art und Stapel, ohne Meldungstext ins Protokoll, der Merker wird immer frei."""
        try:
            update.paket_laden(daten, art, heute=heute)
        except Exception as e:
            protokoll.fehler("Update laden", e)
        finally:
            _UPDATE_LAEDT.release()
    try:
        faden = threading.Thread(target=laden, daemon=True)
        faden.start()
    except RuntimeError:                                     # kein Faden mehr möglich (Prozess endet): Merker frei, nächster Durchgang
        _UPDATE_LAEDT.release()
        return None
    return faden


def _update_jetzt(daten: str, heute: date) -> str:
    """Knopf „Jetzt auf Update prüfen“ (POST /api/update/pruefen, die Route hat Fassung, Anschluss, Rolle, Prüflauf und Rate schon geprüft):
    fragt sofort (update.jetzt_pruefen) und startet in der Windows- und der Android-App danach das Laden wie die Automatik (_laden_starten,
    paket_laden entscheidet wie dort). Ein unerwarteter Fehler der Verbindung kommt mit Art und Stapel, ohne Meldungstext ins Protokoll. -> update.ERGEBNIS_*."""
    try:
        ergebnis = update.jetzt_pruefen(daten, heute)
    except Exception as e:
        protokoll.fehler("Update-Prüfung", e)
        return update.ERGEBNIS_FEHLER
    if plattform() in update.SELBST:
        _laden_starten(daten, heute)
    return ergebnis


Handler.update_jetzt = staticmethod(_update_jetzt)          # sonst bekäme sie den Handler als erstes Argument


def _lokale_automatik(db: Db, daten: str, halt: threading.Event, abstand: float = 60.0, ziel_holen=None):
    """Sicherung (Handy), Update-Prüfung (nur Windows- und Android-App) und Synchronisieren im Hintergrund, alle „abstand“ Sekunden, bis halt gesetzt ist.
    Jeder Durchgang gleicht zuerst den Anschluss 8793 an das Netz an (anschluesse.freigabe_angleichen; im Container wirkungslos, dort gibt es
    keinen gemerkten Handler). Solange ein Rückgängig offen ist, wartet das Synchronisieren (nicht die Sicherung am Handy). Einmal am Tag räumt sie
    den Papierkorb auf und legt in der Windows- und Android-App die Tagessicherung im Datenordner nach (tagessicherung; die Nachtschleife gibt es nur im Server), auch ohne Sicherung: Ohne Tage sichert die Nacht nicht, Abgelaufenes bliebe sonst liegen (Befund 116).
    Den eigenen Server und das GitHub-Repo fragt sie jede Minute nach ihrer Liste (_sync_netz, _sync_github), damit Änderungen der anderen Geräte
    binnen etwa einer Minute ankommen.
    ziel_holen: liefert das Ziel für Sicherung und Synchronisieren (Vorgabe: Ordner aus der Umgebung bzw. aus geraet.json).
    Jeder Schritt läuft für sich (_versuchen): Wirft einer, etwa das Aufräumen des Papierkorbs bei voller Platte, laufen die folgenden trotzdem;
    sonst verhungerte das Synchronisieren still hinter einem Fehler, der sich jede Minute wiederholt."""
    gesichert, abgeglichen, netz, frei, github = -1, (-1, None), (-1, None), (-1, None), (-1, None)
    aufgeraeumt, netz_liste, github_liste = None, None, None
    gesichert_am = None                                  # Tag der letzten gelungenen Tagessicherung; der erste Durchgang fragt nach (tagessicherung legt nur an, was fehlt)
    ziel_holen = ziel_holen or (lambda: sicherung.ziel_aus_umgebung(daten))
    gesehen = wecker.zahl()
    while not wecker.ruhen(halt, abstand, gesehen):     # nach einer Änderung schon nach wecker.AUFWACHEN_NACH: die andere Seite sieht sie in Sekunden
        gesehen = wecker.zahl()                          # Meldungen während des Durchgangs wecken den nächsten (z. B. Ende von Rückgängig)
        try:
            _versuchen("Freigabe", lambda: anschluesse.freigabe_angleichen(daten))   # ohne Schloss: Netzwechsel bei laufender App (Ruhezustand, Café), Start vor dem WLAN
            ziel, jetzt = _versuchen("Ziel", ziel_holen, OHNE_ZIEL), datetime.now()
            ziel_gelesen, ziel = ziel is not OHNE_ZIEL, (None if ziel is OHNE_ZIEL else ziel)
            if aufgeraeumt != jetzt.date() and _versuchen("Papierkorb", lambda: db.papierkorb_aufraeumen() or True, False):
                aufgeraeumt = jetzt.date()
            if plattform() != "server" and gesichert_am != jetzt.date():
                # der Prozess der App lebt oft Tage; die Nachtschleife gibt es nur im Server (Fund 27.12.2026); None = gescheitert: nächster Durchgang versucht es erneut
                if _versuchen("Tagessicherung", lambda: tagessicherung(db, daten)) is not None:
                    gesichert_am = jetzt.date()
            if plattform() == "android":
                gesichert = _versuchen("Sicherung", lambda: sicherung.automatik_schritt(db, daten, ziel, jetzt, gesichert)[0], gesichert)
            _versuchen("Update", lambda: _update_pruefen(daten, jetzt.date()))
            if _versuchen("Rückgängig", lambda: rueckgaengig.offen(db), True):   # kein Stand geht hinaus, den die Person Sekunden später zurücknimmt
                continue
            # „Jetzt synchronisieren“ gescheitert: die Staffel beginnt auch dann
            abgeglichen, netz, github, frei = _versuchen("Staffel", lambda: tuple(sync.nach_hand(z, sicherung.geraet_lesen(daten), k) for z, k in (
                (abgeglichen, sync.ORDNER_SCHLUESSEL), (netz, "netz"), (github, "github"), (frei, "ablage"))), (abgeglichen, netz, github, frei))
            abgeglichen = _versuchen("Sync ordner", lambda: _sync_schritt(sync.ORDNER_SCHLUESSEL, db, daten, ziel, jetzt, abgeglichen), abgeglichen)
            # eigener Server (Desktop), wenn eingetragen und erreichbar; GitHub, wenn verbunden, eingeschaltet und erreichbar
            netz, netz_liste = _versuchen("Sync netz", lambda: _sync_netz(db, daten, jetzt, netz, netz_liste), (netz, netz_liste))
            github, github_liste = _versuchen("Sync github", lambda: _sync_github(db, daten, jetzt, github, github_liste), (github, github_liste))
            if _versuchen("Freigabe lesen", lambda: freigabe_an(daten), False):   # dieses Gerät ist selbst Speicherort: die Dateien der anderen lesen, die eigene hinlegen
                frei = _versuchen("Sync ablage", lambda: _sync_schritt("ablage", db, daten, eigene_ablage(daten), jetzt, frei), frei)
            if ziel_gelesen:                                         # ohne gelesenes Ziel fehlte der Ordner in der Liste: die Abmeldung gälte zu früh
                _versuchen("Abmelden", lambda: sync.abmelden_nach(daten, ziel))   # an jedem eingerichteten Ziel liegt das Abschalten jetzt vor
        except Exception as e:                           # Netz unter den Schritten: ein Fehler außerhalb von _versuchen beendete sonst den Faden
            protokoll.fehler("Automatik", e)


OHNE_ZIEL = object()                                       # ziel_holen warf: kein Ziel, und die Abmeldung wartet
SYNC_ZEILE = "Sync {ziel}: {ergebnis}, {uebernommen} übernommen, {geraete} Geräte, {dauer} ms"   # ohne Fehlertext, Pfad, Adresse oder Gerät
SYNC_ZAEHLER = protokoll.Tageszaehler("Sync", ("ruhig",))   # Läufe ohne Übernahme, eigenes Ablegen und Fehler: nur als Zahl je Tag


def _versuchen(art: str, schritt, sonst=None):
    """Ein Schritt der Automatik für sich: -> schritt(). Wirft er, kommt der Fehler gedrosselt mit Datei und Zeile ins Protokoll
    (protokoll.fehler, „Automatik <art>“) und die Rückgabe ist sonst; die Automatik darf die App nie anhalten."""
    try:
        return schritt()
    except Exception as e:
        protokoll.fehler(f"Automatik {art}", e)
        return sonst


def _sync_schritt(art: str, db: Db, daten: str, ziel, jetzt: datetime, zustand: tuple) -> tuple:
    """sync.automatik_schritt für das Ziel der Art art (ordner, netz, github, ablage); lief ein Synchronisieren, steht eine Zeile im Protokoll
    (SYNC_ZEILE: Art, ok oder Fehler, übernommene Sätze, Geräte, Dauer), aber nur mit übernommenen Sätzen, eigenem Ablegen oder Fehler; ruhige Läufe
    (je Ziel alle 10 Minuten, am eigenen Server auch nach einer geänderten Liste) zählt nur SYNC_ZAEHLER, sonst füllten sie das Protokoll. -> neuer Zustand."""
    beginn = time.monotonic()
    zustand, ergebnis = sync.automatik_schritt(db, daten, ziel, jetzt, zustand)
    if ergebnis is not None and ergebnis.get("ok") and not ergebnis.get("uebernommen") and not ergebnis.get(sync.ABGELEGT):
        SYNC_ZAEHLER.zaehlen("ruhig")
    elif ergebnis is not None:
        print(SYNC_ZEILE.format(ziel=art, ergebnis="ok" if ergebnis.get("ok") else "Fehler", uebernommen=ergebnis.get("uebernommen", 0),
                                geraete=ergebnis.get("geraete", 0), dauer=round((time.monotonic() - beginn) * 1000)), flush=True)
    return zustand


def _sync_wenn_erreichbar(art: str, db: Db, daten: str, ziel_finden, jetzt: datetime, zustand: tuple) -> tuple:
    """Wie _sync_schritt für ein Ziel im Netz, nur wenn es fällig ist (sync.faellig); erst dann sucht ziel_finden() es (Netzzugriff). Ist es nicht
    da (None), zählt ein Fehlversuch (sync.unerreicht: nach 1, 5, 15 Minuten wieder fragen)."""
    if not sync.faellig(zustand, db.gen, jetzt):
        return zustand
    erreichbar = ziel_finden()
    if erreichbar is None:
        return sync.unerreicht(zustand, db.gen, jetzt)
    return _sync_schritt(art, db, daten, erreichbar, jetzt, zustand)


def _sync_netz(db: Db, daten: str, jetzt: datetime, zustand: tuple, liste_vorher):
    """Eigener Server (Desktop, Android) wie _sync_wenn_erreichbar. Läuft die Sync-Automatik ohne Fehlversuch, holt jeder Durchgang (jede Minute)
    nur die Liste der Ablage (netz_ziel: Namen und Summen, keine Datei) und synchronisiert sofort, wenn sich eine Datei eines anderen Geräts geändert
    hat; sonst sähe das Gerät eine Änderung erst nach sync.AUTOMATIK_ABSTAND (Befund 3, 16.12.2026). Nach einem Fehlversuch gilt nur die Staffel
    (unterwegs keine Wartezeit jede Minute). -> (neuer Zustand, Summen der fremden Dateien laut Liste oder None)."""
    g = sicherung.geraet_lesen(daten)
    return _sync_mit_liste("netz", db, daten, jetzt, zustand, liste_vorher, lambda: netz_ziel(daten), lambda z: z.summen,
                           sync.automatisch(g) and bool(g["schluessel"]))


def _sync_github(db: Db, daten: str, jetzt: datetime, zustand: tuple, liste_vorher):
    """GitHub-Repo wie _sync_netz: Läuft die Automatik ohne Fehlversuch, holt jeder Durchgang (jede Minute) die Liste des Repos (mit ETag: unverändert
    eine kurze Antwort 304, keine Datei) und synchronisiert sofort, wenn sich die Kennung einer Datei eines anderen Geräts geändert hat; sonst sähe das
    Gerät eine Änderung erst nach sync.AUTOMATIK_ABSTAND (Fund 20.12.2026: iPhone und Server bis über 10 Minuten verschieden). Ohne „abgleich_auto“
    wird GitHub nicht gefragt; nach einem gescheiterten Lauf, der ein Eingreifen braucht (etwa Token abgelehnt, falsches Passwort), nur im normalen
    Takt, nicht jede Minute. -> (neuer Zustand, Kennungen der fremden Dateien laut Liste oder None)."""
    g = sicherung.geraet_lesen(daten)
    satz = g["sync_ziele"].get("github") if isinstance(g.get("sync_ziele"), dict) else None
    zuletzt_ok = not isinstance(satz, dict) or satz.get("ok", True) is not False   # Unbrauchbares aus einer beschädigten geraet.json zählt nicht
    return _sync_mit_liste("github", db, daten, jetzt, zustand, liste_vorher,
                           lambda: github_ziel(daten, pruefen=True) if sicherung.geraet_lesen(daten)["abgleich_auto"] else None,
                           lambda z: z.kennungen(), bool(g["abgleich_auto"] and g["schluessel"] and zuletzt_ok))


def _sync_mit_liste(art: str, db: Db, daten: str, jetzt: datetime, zustand: tuple, liste_vorher, ziel_finden, kennungen, automatik: bool):
    """Gemeinsamer Ablauf von _sync_netz und _sync_github: ziel_finden() holt das Ziel samt Liste (Netzzugriff), kennungen(ziel) -> Name -> Prüfsumme.
    Hat sich gegenüber liste_vorher eine fremde Datei geändert, ist der Sync sofort fällig. Nach einem Fehlversuch, ohne automatik oder mit
    abgeschaltetem Sync gilt nur _sync_wenn_erreichbar (Staffel und Takt). -> (neuer Zustand, fremde Kennungen oder None)."""
    if (zustand[2:] or (0,))[0] or not automatik or sync.aus(daten):
        return _sync_wenn_erreichbar(art, db, daten, ziel_finden, jetzt, zustand), None
    ziel = ziel_finden()
    if ziel is None:                                         # auch zwischen zwei Takten: ab jetzt die Staffel, nicht jede Minute die Wartezeit
        return sync.unerreicht(zustand, db.gen, jetzt), None
    eigene = sicherung.sync_name(sicherung.geraet_lesen(daten)["geraet"])
    liste = {n: s for n, s in kennungen(ziel).items() if n != eigene}
    if liste_vorher is not None and liste != liste_vorher:
        zustand = (zustand[0], None)                         # ohne Zeit des letzten Versuchs ist sync.faellig sofort wahr
    return _sync_wenn_erreichbar(art, db, daten, lambda: ziel, jetzt, zustand), liste


def dienst() -> None:
    """Startet die App mit den Angaben aus der Umgebung (HO_DATEN, PORT, HOST, HO_HOSTS) und läuft bis zum Ende des Prozesses.
    Ist der Datenordner nicht beschreibbar, läuft statt dessen nur der Notdienst; endet er, startet die App nicht im gesperrten Ordner."""
    daten = os.environ.get("HO_DATEN", "/data")
    port = int(os.environ.get("PORT", "8000"))
    if notdienst := notdienst_oder_none(daten, port, os.environ.get("HOST", "0.0.0.0")):
        notdienst.serve_forever()
        return
    httpd, db = erstellen(daten, port, os.environ.get("HOST", "0.0.0.0"), os.environ.get("HO_HOSTS", ""))
    if not httpd.RequestHandlerClass.erlaubte_hosts:
        print(HOSTS_LEER, flush=True)
    threading.Thread(target=_sicherung_schleife, args=(db, daten), daemon=True).start()
    # lokale Fassungen: Sync über den Cloud-Ordner, am Handy zusätzlich die verschlüsselte Sicherung. Server: Sync mit seiner eigenen Ablage.
    threading.Thread(target=_lokale_automatik, args=(db, daten, threading.Event()), kwargs={"ziel_holen": (lambda: ablage_des_servers(daten)) if plattform() == "server" else None}, daemon=True).start()
    print(f"Zeiterfassung-App läuft auf Port {port}, Daten in {daten}", flush=True)
    httpd.serve_forever()


if __name__ == "__main__":
    dienst()
