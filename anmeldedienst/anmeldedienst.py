# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Anmeldedienst der Zeiterfassung: ein Container für mehrere Personen.

Der Anmeldedienst lauscht auf HOST:PORT (Vorgabe 0.0.0.0:8000), meldet Personen an (Auswahl aus der Liste der Anzeigenamen und Passwort) und leitet
jede Anfrage mit gültiger Sitzung an den unveränderten Dienst dieser Person weiter (`python -u /app/server.py`, eigener Datenordner, nur 127.0.0.1).
Neue Personen legen sich auf der Anmeldeseite selbst an („Neu anlegen“); ihr Dienst startet sofort.
Nur Python-Standardbibliothek, keine Verbindungen nach außen, es werden keine E-Mails verschickt.

Befehle (im Container per `docker exec -it`):
  python anmeldedienst.py                                         Dienst starten
  python anmeldedienst.py person-anlegen <benutzer> [--anzeige "<Name>"] <datenordner> [--passwort-beim-ersten-login] [--intern <anschluss>] [--admin]
  python anmeldedienst.py passwort-setzen <id>
  python anmeldedienst.py einmal-code <id>                        neuer Einmal-Code (gilt 72 Stunden) für ein Konto ohne Passwort, nur hier angezeigt
  python anmeldedienst.py person-loeschen <id>                    löscht nur den Eintrag, nie Daten
  python anmeldedienst.py liste                                   ID, Benutzer, Anzeigename, Datenordner, interner Anschluss
  python anmeldedienst.py admin-setzen <id|benutzer>              Notausgang: macht zum Admin und hebt die Sperre auf
  python anmeldedienst.py uebernahme-freigeben <ordner>           Ordner einer gelöschten Person wieder für PFOERTNER_UEBERNAHME freigeben
  python anmeldedienst.py umziehen <neuer datenordner> [--probe]  bei gestopptem Dienst: übernommene Ordner nach PFOERTNER_PERSONEN/<id>, Liste als anmeldedienst.json

Umgebung: PFOERTNER_DATEN (Ordner der Personenliste, Vorgabe /data), PFOERTNER_APP (Vorgabe /app/server.py),
PFOERTNER_PERSONEN (Datenordner neuer Personen, Vorgabe /ablage/personen), PFOERTNER_PROFILE (Ordner mit Profilen *.json für neue Personen),
HOST, PORT, HO_HOSTS (erlaubte Host-Angaben wie bei der App; leer: nur IP-Adressen und localhost), PFOERTNER_SICHER=1 (Cookie immer mit Secure),
PFOERTNER_INTERN_HOST (Adresse der internen Anschlüsse, Vorgabe 127.0.0.1),
PFOERTNER_INTERN_TOKEN (optional: die internen Anschlüsse nehmen dann nur Anfragen mit „Authorization: Bearer <Token>“),
PFOERTNER_UEBERNAHME (beim Start anlegen: „benutzer=ordner[@anschluss][!admin],…“, Ordner unter /uebernahme oder PFOERTNER_PERSONEN),
PFOERTNER_PAPIERKORB (Daten gelöschter Personen, Vorgabe /ablage/papierkorb; auf demselben Mount wie PFOERTNER_PERSONEN),
PFOERTNER_PROXY (Adresse des eigenen Proxys: von ihm gilt der letzte Eintrag von X-Forwarded-For für Sperren).
Jeder PFOERTNER_-Name gilt auch als ANMELDEDIENST_<gleiche Endung>; ist dieser gesetzt, gewinnt er.
"""
import base64
import concurrent.futures
import contextlib
import errno
import filecmp
import getpass
import hashlib
import hmac
import html
import http.client
import io
import ipaddress
import json
import os
import pathlib
import re
import secrets
import shutil
import signal
import socket
import sqlite3
import stat
import string
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import urllib.parse
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PERSONEN_DATEI = "anmeldedienst.json"                      # neue Installationen
PERSONEN_DATEI_ALT = "pfoertner.json"                      # Bestand: wird weiter gelesen und geschrieben; „umziehen“ schreibt eine neue Liste in einen anderen Ordner, diese bleibt (Rückweg)
UMGEBUNG_NEU, UMGEBUNG_ALT = "ANMELDEDIENST_", "PFOERTNER_"   # Vorsilben der Umgebung; die alte gilt weiter (Compose-Dateien im Bestand)
APP_VORGABE = "/app/server.py"
DATEN_VORGABE = "/data"
PERSONEN_VORGABE = "/ablage/personen"
SPERRE_ENDUNG = ".sperre"                                  # Sperrdatei neben der Liste: Dienst und Befehle ändern sie nie gleichzeitig
SPERRE_ALT = 30.0                                          # so alt: Rest eines abgestürzten Prozesses, wird entfernt
SPERRE_TAKT = 0.05
UEBERNAHME_VORGABE = "/uebernahme"                         # bestehende Datenordner für PFOERTNER_UEBERNAHME (nur dort oder unter PFOERTNER_PERSONEN)
PROFIL_ORDNER = "profile"                                  # wie konfig.PROFIL_ORDNER der App
INTERN_HOST = "127.0.0.1"
PORT_MAX = 65535
ERSTER_PORT = 8101                                         # Anschlüsse der Dienste: 8101, 8102, …
# So meldet app/server.py, dass es seinen Anschluss gebunden hat. Als Bytes, weil „läuft“ je nach Kodierung der Pipe anders ankommt.
START_ZEILE = re.compile(rb"Zeiterfassung-App \S+ auf Port \d+")
ANSCHLUSS_WIEDERVERWENDEN = os.name != "nt"                # wie Dienst.allow_reuse_address in app/server.py: die Probe ergibt dasselbe wie sein Binden
MAX_PERSONEN = 20
# Neue IDs sind UUID4; das alte Format (p und 8 Hex-Zeichen) gilt für bestehende Einträge weiter.
ID_MUSTER = re.compile(r"p[0-9a-f]{8}|[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}")
PAPIERKORB_VORGABE = "/ablage/papierkorb"                  # gleicher Mount wie PERSONEN_VORGABE: Verschieben ist ein Umbenennen
TEIL_ENDUNG = ".teil"                                      # halb kopierter Eintrag (anderer Mount); zeigt der Papierkorb nie
SQLITE_KOPF = b"SQLite format 3\x00"                       # erste 16 Bytes jeder SQLite-Datenbank: nur diese prüft der Umzug mit integrity_check
PROBE = "--probe"
KORB_ZEIT = "%Y-%m-%d_%H%M"                                # Name im Papierkorb: <JJJJ-MM-TT_HHMM>_<id>
KORB_NAME = re.compile(r"(\d{4}-\d{2}-\d{2})_(\d{2})(\d{2})_(?:" + ID_MUSTER.pattern + ")")
ADMIN_ZUSATZ = "!admin"                                    # in PFOERTNER_UEBERNAHME: dieser Eintrag wird Admin
BENUTZER_MIN, BENUTZER_MAX = 3, 80
BENUTZER_NAME = re.compile(r"[a-z0-9._-]+")
BENUTZER_MAIL = re.compile(r"[a-z0-9._%+-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)+")
ANZEIGENAME_MAX = 80                                       # so lang wie ein Benutzername: der ist die Vorgabe für den Anzeigenamen
NAME_VERBOTEN = frozenset('<>&"\'')                         # die App setzt den Namen auch in Seiten und Kopfzeilen ein
NAME_MAX_BODY = 1024
PASSWORT_MIN = 8
RUNDEN = 600_000                                           # wie app/daten/sicherung.py
SALZ_BYTES = 16
SITZUNG_COOKIE = "ho_sitzung"
# unter HTTPS: ein Cookie mit __Host- setzt nur dieser Host selbst (Secure, ohne Domain), kein Nachbar-Host im selben Namensraum (Cookie-Tossing)
SITZUNG_COOKIE_SICHER = "__Host-" + SITZUNG_COOKIE
# Vorsatz der unter HTTPS ausgestellten Sitzungen (Punkt: nie in token_urlsafe). Sie gelten nie unter dem alten Namen; ältere ohne Vorsatz
# gelten dort bis zu ihrem Ablauf weiter (Alt-Vertrag: installierte Apps und offene Seiten bleiben angemeldet).
SITZUNG_VORSATZ = "h."
PERSON_COOKIE = "ho_person"                                # nur die ID, kein Geheimnis: die App erkennt daran einen Wechsel der Person
BEKANNT_COOKIE = "ho_bekannt"                              # Marke „bekannter Browser“: öffnet nur die Sperre über alle Adressen (sperre_gesamt)
EIGENE_COOKIES = frozenset((SITZUNG_COOKIE, SITZUNG_COOKIE_SICHER, PERSON_COOKIE, BEKANNT_COOKIE))   # bleiben beim Anmeldedienst
BEKANNT_MARKE_DAUER = 90 * 24 * 3600                       # Inhaber-Token ohne Widerruf: nicht länger als eine Sitzung mit Verlängerung (SITZUNG_HOECHSTENS)
BEKANNT_MARKE = re.compile(r"([0-9]{1,12})\.([0-9a-f]{64})")
PERSON_KOPF = "X-Zeiterfassung-Person"                     # Anzeigename (URL-codiert) auf Antworten mit Sitzung: die App zeigt dann „Abmelden“
BENUTZER_KOPF = "X-Zeiterfassung-Benutzer"                 # Benutzername (URL-codiert), damit die App ihn zum Ändern zeigen kann
ADMIN_KOPF = "X-Zeiterfassung-Admin"                       # "1", wenn die angemeldete Person Admin ist (die App zeigt dann die Verwaltung)
# Einmal-Code nach Zurücksetzen oder Wiederherstellen, nur für den Admin; als Kopf, weil der Körper dieser Wege {"ok": true} bleibt (Alt-Vertrag)
CODE_KOPF = "X-Zeiterfassung-Code"
CODE_FELD = "code"
CODE_BYTES = 12                                            # secrets.token_urlsafe: 16 Zeichen
CODE_DAUER = 72 * 3600                                     # so lange gilt ein Einmal-Code; danach gibt ein Admin oder der Befehl einmal-code einen neuen
# Auf jeder 401 des Dienstes beide mit demselben Wert: die App unterscheidet so Anmeldung und abgemeldetes Gerät; installierte Apps lesen nur den alten
KOPF_DIENST = "X-Zeiterfassung-Anmeldedienst"
KOPF_DIENST_ALT = "X-Zeiterfassung-Pfoertner"
EIGENE_KOEPFE = frozenset(k.lower() for k in (PERSON_KOPF, BENUTZER_KOPF, ADMIN_KOPF, CODE_KOPF, KOPF_DIENST, KOPF_DIENST_ALT))   # kommen nie vom Dienst
NICHT_WEITERGEBEN = EIGENE_KOEPFE | {"server"}                 # Server nennt sonst, was der Dienst dahinter ist (z. B. „BaseHTTP Python/3.15.2“)
SITZUNG_DAUER = 30 * 24 * 3600
SITZUNGEN_JE_PERSON = 20                                   # mehr Geräte hat niemand; die älteste Sitzung der Person fällt weg
SITZUNGEN_DATEI = "sitzungen.json"                         # neben der Liste: Anmeldungen überleben einen Neustart (nur sha256 der Cookie-Werte)
SPERREN_DATEI = "sperren.json"                             # daneben (seit 10.12.2026, S16): gesetzte Sperren gegen Raten überleben einen Neustart
SITZUNG_SCHLUESSEL = re.compile(r"[0-9a-f]{64}")           # sha256-hex eines Cookie-Werts
VERLAENGERN_NACH = 24 * 3600                               # gleitende Verlängerung höchstens einmal am Tag (so oft wird die Datei geschrieben)
SITZUNG_HOECHSTENS = 90 * 24 * 3600                        # auch mit Verlängerung nie länger als so lange nach der Anmeldung
GERAETE_MAX = 10                                           # Geräte-Schlüssel je Person; das älteste fällt weg
GERAET_NAME_MAX = 60
GERAET_ID = re.compile(r"[0-9a-f]{32}")
GERAET_SCHLUESSEL = re.compile(r"[A-Za-z0-9_-]{43}")       # secrets.token_urlsafe(32)
BEARER = "Bearer "
ABLAGE_LISTE = "/api/ablage"
ABLAGE_DATEI = re.compile(r"/api/ablage/abgleich-([0-9a-f]{16})\.zsich")   # genau wie sicherung.SYNC_NAME der App (Test prüft das)
KOPF_ANMELDUNG = "anmeldung"
KOPF_GERAET_UNGUELTIG = "geraet-ungueltig"
MAX_BODY = 8 * 1024 * 1024                                 # wie app/server.py
OHNE_SITZUNG_MAX = 64 * 1024                               # Körper ohne Sitzung (Anmeldung); wird trotzdem gelesen, sonst bricht die Antwort ab (RST)
NACHLESEN_HOECHSTENS = MAX_BODY                            # nach einer Ablehnung vor dem Lesen: so viel vom ungelesenen Körper noch abholen und verwerfen
NACHLESEN_FRIST = 1.0                                      # Sekunden, gesamt; danach schließt die Verbindung auch, wenn noch Daten kommen
FORMULAR_FELDER = 10
MAX_VERBINDUNGEN = 64                                      # Threads je Anschluss; darüber schließt der Anmeldedienst neue Verbindungen sofort
SOCKET_ZEIT = 60                                           # Sekunden je Lese-/Schreibschritt: langsame Gegenstellen halten keinen Platz ewig
KOPF_ZEIT = 10                                             # Sekunden für Anfragezeile und Kopf zusammen: SOCKET_ZEIT gilt nur je Schritt
KOERPER_ZEIT = 30.0                                        # Sekunden für einen ganzen Körper bis OHNE_SITZUNG_MAX (Anmeldung, Verwaltung)
KOERPER_ZEIT_GROSS = 300.0                                 # größere Körper (Wiederherstellen bis 8 MB auch über eine langsame Handy-Verbindung)
GROSS_GLEICHZEITIG = 2                                     # so viele Körper über OHNE_SITZUNG_MAX zugleich im Speicher (je bis 8 MB)
GROSS_WARTEN = 30.0                                        # so lange wartet ein großer Körper auf einen Platz, dann 503
LESEN = frozenset({"GET", "HEAD"})                         # der interne Anschluss liest nur (Home Assistant fragt /api/heute)
INTERN_WEGE = frozenset({"/health", "/api/heute", "/api/version"})   # nur diese ohne Anmeldung: nie Datenbank oder Exporte
HOST_ANGABE = re.compile(r"\[([^\]]+)\](?::[0-9]{1,5})?|([^:\[\]]+)(?::[0-9]{1,5})?")   # wie in app/server.py: [IPv6]:Anschluss oder Name/IPv4:Anschluss
GLEICHZEITIG_RECHNEN = 2                                   # so viele Passwort-Hashes zugleich: Raten soll den Dienst nicht lahmlegen
ADRESSE_GRENZE = 30                                        # hinter dem Proxy teilen sich alle eine Adresse: Grenze weit über der je Person
UNBEKANNT = "?"                                            # Sperrschlüssel für Versuche ohne passende Person
ANLAGE_GRENZE = 5                                          # so viele neue Personen je Adresse, dann Sperre (gegen Massenanlage)
ANLAGE_BASIS = 3600.0
ANLAGE_HOECHSTENS = 24 * 3600.0
GESAMT_GRENZE = 50                                         # Fehlversuche je Person über alle Adressen: danach nur noch von bekannten Adressen
BEKANNT_DAUER = 30 * 24 * 3600.0                           # so lange gilt eine Adresse nach einer Anmeldung der Person als bekannt
BEKANNT_MAX = 10000
IPV6_PRAEFIX = 64                                          # ein IPv6-Anschluss hat meist ein ganzes /64: beliebig viele Adressen
JE_GEGENSTELLE = 8                                         # so viele Verbindungen je Gegenstelle, sobald nur noch die Reserve frei ist
RESERVE = 16                                               # freie Plätze, die keine einzelne Gegenstelle allein belegen darf
WEITER_ZEIT = 300                                          # Sekunden für eine weitergeleitete Anfrage (große Exporte)
GESUND_ZEIT = 3
GESUND_MERKEN = 3.0                                        # so lange gilt ein gutes /health (gegen viele Aufrufe ohne Anmeldung)
GESUND_SCHLECHT_MERKEN = 0.5                               # so lange gilt ein schlechtes (bremst das Start-Polling kaum)
START_WARTEN = 30.0                                        # so lange wartet das Anlegen, bis der neue Dienst antwortet
START_TAKT = 0.2
STUECK = 64 * 1024
NEUSTART_PAUSE = 1.0
HOECHSTE_PAUSE = 60.0
HEALTH_MAX = 4096                                          # mehr liest der Anmeldedienst von /health eines Dienstes nicht
VERSION_MUSTER = re.compile(r"\d{8}\.\d{4}")             # Format von urheber.VERSION
HEALTH_ALTER_MAX_STUNDEN = 10**6                           # endliche Obergrenze: Infinity aus json.loads ergäbe ungültiges JSON in /health
HEALTH_OFFEN = ("ok", "version")                          # /health ohne Anmeldung: nur Status und Version (die braucht das Ausrollen)
PROXY_KOEPFE = ("X-Forwarded-For", "Forwarded", "X-Real-IP")   # trägt eine Anfrage einen davon, kam sie über einen Proxy
STABIL = 60.0                                              # so lange lief ein Unterprozess ohne Absturz: Pause beginnt wieder klein
ENDE_WARTEN = 10
HOP_KOPF = frozenset({"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "proxy-connection", "te", "trailer",
                      "transfer-encoding", "upgrade"})
SCHUTZ_KOPF = {"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
               "Cross-Origin-Resource-Policy": "same-origin", "Cross-Origin-Opener-Policy": "same-origin", "Cache-Control": "no-store",
               "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=(), serial=(), hid=(), bluetooth=(), midi=(), display-capture=()"}   # die Anmeldeseiten brauchen keine Gerätefunktion
HSTS = "max-age=31536000"                                  # ohne includeSubDomains: unter demselben Namen laufen auch andere Dienste
CSP = "default-src 'none'; style-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"
CSS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "anmeldedienst.css")

TEXT_FALSCH = "Das Passwort stimmt nicht."
TEXT_KEINE_PERSON = "Gerade kann sich hier niemand anmelden."
TEXT_ERSTE_PERSON = "Erste Person anlegen: sie wird Admin."
TEXT_NEU_ZU = "Neu anlegen ist gerade abgeschaltet. Bitte bei einer Person melden, die hier verwaltet."
TEXT_KEIN_ADMIN = "Das dürfen nur Admins."
TEXT_LETZTER_ADMIN = "Das ist der letzte Admin. Bitte vorher eine andere Person zum Admin machen."
TEXT_ID = "Diese ID gibt es nicht."
TEXT_KORB = "Diesen Eintrag gibt es im Papierkorb nicht."
TEXT_DATEN_BLEIBEN = "Daten bleiben in {ordner}"
TEXT_GESPERRT = "Zu viele Fehlversuche. Bitte in einigen Minuten noch einmal versuchen."
TEXT_ZU_VIELE_ANLAGEN = "Von hier wurden gerade zu viele Personen angelegt. Bitte später noch einmal versuchen."
TEXT_FESTLEGEN = "Für diese Person ist noch kein Passwort festgelegt. Bitte auf der Anmeldeseite festlegen."
TEXT_KEINE_SITZUNG = "Bitte neu anmelden."
TEXT_FREMD = "Anfrage von einer fremden Seite abgelehnt"
TEXT_HOST = "Unbekannte Adresse. Bitte den Namen dieser Seite in HO_HOSTS eintragen und den Anmeldedienst neu starten."
# gleicher Text wie app/server.py (der Anmeldedienst läuft ohne die App im Suchpfad): /data gehört noch root, seit 29.11.2026 läuft der Container ohne Root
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
LOG_DATEN_GESPERRT = ("Anmeldedienst: Ordner {ordner} nicht beschreibbar (Benutzer {benutzer}): Ordner und Dateien diesem Benutzer geben "
                      "(sudo chown -R {benutzer} <Ordner am Server>), dann neu starten. Anleitung „Server (Docker)“, Abschnitt „Ordner dem Benutzer geben“.")
# ohne os.getuid (Windows) gibt es weder uid noch chown: dann nur, wem der Ordner Schreibrechte geben muss (Fund 30.11.2026, vorher „Benutzer ?“)
LOG_DATEN_GESPERRT_OHNE_UID = ("Anmeldedienst: Ordner {ordner} nicht beschreibbar: dem Benutzer, unter dem die App läuft, Schreibrechte auf den Ordner "
                               "und seine Dateien geben (Windows: Eigenschaften, Sicherheit), dann neu starten.")
TEXT_HOSTS_LEER = ("Anmeldedienst: HO_HOSTS ist leer, die Seite antwortet nur unter IP-Adressen und localhost. "
                   "Wer sie unter einem Namen öffnet (z. B. über einen Proxy), trägt diesen in HO_HOSTS ein.")
TEXT_NICHT_GEFUNDEN = "Nicht gefunden"
TEXT_BENUTZER = (f"Der Benutzername braucht {BENUTZER_MIN} bis {BENUTZER_MAX} Zeichen: nur a\u2060–\u2060z, 0\u2060–\u20609, Punkt, Unterstrich und Bindestrich, "
                 "oder eine E-Mail-Adresse.")
TEXT_BENUTZER_DOPPELT = "Diesen Benutzernamen gibt es schon. Bitte einen anderen wählen."
# Neu anlegen ist ohne Anmeldung offen: dort nie sagen, dass ein Name vergeben ist (Benutzernamen können E-Mail-Adressen sein)
TEXT_BENUTZER_NICHT_FREI = "Diesen Benutzernamen kann man nicht nehmen. Bitte einen anderen wählen."
TEXT_VOLL = "Es sind schon {anzahl} Personen angelegt, mehr geht nicht."
TEXT_NAME_DOPPELT = "Diesen Anzeigenamen gibt es schon. Bitte einen anderen wählen."
TEXT_NAME_LAENGE = f"Der Anzeigename braucht 1 bis {ANZEIGENAME_MAX} Zeichen."
TEXT_NAME_ZEICHEN = "Der Anzeigename darf keine Steuerzeichen und keines dieser Zeichen enthalten: < > & \" '"
TEXT_PASSWORT_KURZ = f"Das Passwort braucht mindestens {PASSWORT_MIN} Zeichen."
TEXT_PASSWORT_UNGLEICH = "Die beiden Passwörter sind verschieden."
TEXT_CODE_HINWEIS = "Noch kein Passwort? Dann hier den Einmal-Code eingeben. Den bekommst du von einer Person, die hier verwaltet."
TEXT_JSON = "Content-Type application/json erwartet"
TEXT_UNGUELTIG = "Ungültige Anfrage"
TEXT_ZU_GROSS = "Anfrage zu groß (höchstens 8 MB)"
TEXT_NICHT_ERREICHBAR = "Der Dienst startet gerade. Bitte gleich noch einmal versuchen."
TEXT_BESCHAEFTIGT = "Gerade viel zu tun. Bitte gleich noch einmal versuchen."
TEXT_NUR_LESEN = "Hier geht nur Lesen."
TEXT_INTERN_TOKEN = "Für diesen Anschluss fehlt das Token (Authorization: Bearer, siehe PFOERTNER_INTERN_TOKEN)."
TEXT_INTERN = "Interner Fehler"
TEXT_PROXY_LEER = ("Anmeldedienst: PFOERTNER_PROXY ist nicht gesetzt. Steht ein Proxy davor, seine Adresse eintragen: sonst zählen Sperren "
                   "für alle zusammen und /health nennt auch von innen nur Status und Version.")
TEXT_PROXY_FEHLT = ("Anmeldedienst: Anfragen kommen über einen Proxy, PFOERTNER_PROXY ist aber nicht gesetzt. "
                    "Sperren zählen dann für alle zusammen.")
TEXT_UEBERNAHME = "Erwartet: benutzer=ordner[@anschluss], Ordner absolut, ohne .., unter {wurzeln}."
# Der Code selbst steht nie im Protokoll des Dienstes (Docker-Log, lange lesbar): nur der Befehl, der ihn auf seiner eigenen Konsole zeigt
TEXT_UEBERNOMMEN = "Anmeldedienst: „{benutzer}“ übernommen."            # den Befehl einmal-code nennt danach codes_nachtragen, einmal je Person
TEXT_CODE_NACHGETRAGEN = ("Anmeldedienst: „{benutzer}“ hat noch kein Passwort. Einmal-Code zum ersten Festlegen des Passworts: "
                          "docker exec <Container> python /anmeldedienst/anmeldedienst.py einmal-code {kennung}")
TEXT_EINMAL_CODE = "Einmal-Code für „{benutzer}“ (gilt {stunden} Stunden, nur beim ersten Festlegen des Passworts): {code}"
TEXT_HAT_PASSWORT = "Diese Person hat schon ein Passwort. Ein neues setzt der Befehl passwort-setzen oder ein Admin mit „Passwort zurücksetzen“."
TEXT_UEBERNAHME_GELOESCHT = ("Anmeldedienst: Übernahme „{eintrag}“ übersprungen: Der Ordner gehörte einer gelöschten Person. "
                             "Wieder freigeben: anmeldedienst.py uebernahme-freigeben {ordner}")
TEXT_NICHT_GELOESCHT = "Dieser Ordner gehört zu keiner gelöschten Person."
TEXT_PERSON_GESPERRT = "Diese Person ist gesperrt. Bitte bei einer Person melden, die hier verwaltet."
TEXT_GERAET_NAME = f"Der Gerätename braucht 1 bis {GERAET_NAME_MAX} Zeichen, ohne Steuerzeichen und ohne < > & \" '"
TEXT_GERAET_UNBEKANNT = "Dieses Gerät gibt es nicht."
TEXT_GERAET_UNGUELTIG = "Dieses Gerät ist nicht mehr angemeldet. Bitte neu anmelden."
TEXT_ZWEI_LISTEN = (f"Im Datenordner liegen {PERSONEN_DATEI} und {PERSONEN_DATEI_ALT}. Nur eine darf bleiben: "
                    "bitte die nicht benutzte beiseitelegen, dann neu starten.")
TEXT_UMGEBUNG_DOPPELT = "Hinweis: {neu} und {alt} sind verschieden gesetzt; es gilt {neu}."
TEXT_UMZUG_FERTIG = "Umzug fertig: {liste} ist da. Nichts mehr zu tun."
TEXT_UMZUG_PROBE = "Probe: Es wird nichts geändert. Ohne --probe würde der Umzug:"
TEXT_UMZUG_PERSON = "{benutzer} ({kennung}): {alt} -> {neu} kopieren ({dateien} Dateien, {bytes} Bytes), alter Ordner bleibt"
TEXT_UMZUG_LISTE = "Personenliste mit den neuen Ordnern schreiben: {liste} (die alte bleibt liegen)"
TEXT_UMZUG_ZIEL = f"Der neue Datenordner muss ein anderer sein als der jetzige (neben {PERSONEN_DATEI_ALT} darf keine {PERSONEN_DATEI} liegen)."
TEXT_UMZUG_LAEUFT = "Der Anmeldedienst läuft noch (Anschluss {ports} belegt). Erst den Container stoppen."
LOG_INTERN_BELEGT = "Anmeldedienst: interner Anschluss {anschluss} von {kennung} nicht frei ({fehler}), interner Zugang aus"
LOG_SPERREN_NICHT_GESCHRIEBEN = "Anmeldedienst: Sperren nicht gespeichert ({fehler}); sie gelten bis zum nächsten Neustart"
LOG_ANTWORT_ABGEBROCHEN = "Anmeldedienst: Antwort der App abgebrochen ({fehler})"
LOG_SITZUNG_NICHT_GESCHRIEBEN = "Anmeldedienst: Sitzungsdatei nicht geschrieben ({fehler}), Verlängerung später"
TEXT_UMZUG_ID = "Eine ID in der Personenliste hat nicht die Form einer ID. Kein Umzug."
TEXT_UMZUG_ORDNER = "Datenordner {ordner} fehlt, ist ein Verweis oder liegt im Ziel. Kein Umzug."
TEXT_UMZUG_DA = "{ordner} gibt es schon. Kein Umzug; bitte nachsehen, was dort liegt."
TEXT_UMZUG_VERWEIS = "{pfad} ist ein Verweis oder keine normale Datei. Kein Umzug."
TEXT_UMZUG_KOPIE = "Die Kopie von {ordner} weicht ab oder die Datenbank ist beschädigt. Kein Umzug, nichts geändert."
TEXT_UMZUG_GEAENDERT = "Die Personenliste hat sich während des Kopierens geändert. Kein Umzug, nichts geändert."
TEXT_UMZUG_ABBRUCH = "Umzug abgebrochen, nichts geändert"
TEXT_UMZUG_DANACH = "Umzug fertig ({liste} ist geschrieben), danach ein Fehler: {grund}. Rechte der Liste prüfen (nur für den Besitzer lesbar)."
TEXT_UMZUG_PLATZ = "Zu wenig Platz: Der Umzug braucht {noetig} Bytes, frei sind {frei}. Kein Umzug."
TEXT_UMZUG_JOURNAL = ("{pfad} ist der Rest eines Absturzes. Erst die App einmal mit der alten Einstellung starten und wieder stoppen, "
                      "dann umziehen. Kein Umzug.")
UMZUG_RESERVE = 256 * 1024 * 1024                              # Bytes, die nach dem Kopieren frei bleiben müssen (andere Container schreiben weiter)
JOURNAL_ENDUNGEN = ("-journal", "-wal")                        # SQLite-Reste: die nur lesend geöffnete Kopie kann sie nicht zurückspielen

SEITE = string.Template("""<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>Zeiterfassung – $titel</title>
<link rel="stylesheet" href="/anmeldedienst.css">
</head>
<body>
<main>
<h1>Zeiterfassung</h1>
$inhalt
</main>
</body>
</html>
""")
ANMELDEN = string.Template("""$meldung<form method="post" action="/anmelden">
<fieldset>
<legend>Wer bist du?</legend>
$namen</fieldset>
<label for="passwort">Passwort</label>
<p class="hinweis" id="$hinweis_id">$hinweis</p>
<input id="passwort" name="passwort" type="password" autocomplete="current-password"$passwort_extra>
<button type="submit">Anmelden</button>
</form>
$neu_link""")
NEU_LINK = '<p><a href="/neu">Neu anlegen</a></p>'
NIEMAND = f"<p>{TEXT_KEINE_PERSON}</p>\n"
NIEMAND_NEU = '<p><a class="knopf" href="/neu">Neu anlegen</a></p>'
NEU_ZU = f"""<p>{TEXT_NEU_ZU}</p>
<p><a href="/anmelden">Zurück zur Anmeldung</a></p>"""
ERSTE = f'<p class="hinweis-gross">{TEXT_ERSTE_PERSON}</p>\n'
NAME = string.Template('<label class="person"><input type="radio" name="kennung" value="$kennung"$gewaehlt required> $name</label>\n')
PASSWOERTER = string.Template("""<label for="passwort">Passwort (mindestens $min Zeichen)</label>
<input id="passwort" name="passwort" type="password" autocomplete="new-password" minlength="$min" required$passwort_extra>
<label for="passwort2">Passwort wiederholen</label>
<input id="passwort2" name="passwort2" type="password" autocomplete="new-password" minlength="$min" required>
""")
FESTLEGEN = string.Template("""$meldung<p>Für $name ist noch kein Passwort festgelegt. Bitte jetzt eines festlegen.</p>
<form method="post" action="/anmelden">
<input type="hidden" name="kennung" value="$kennung">
<input type="hidden" name="code" value="$code">
$passwoerter<button type="submit">Passwort festlegen und anmelden</button>
</form>
<p><a href="/anmelden">Andere Person wählen</a></p>""")
NEU = string.Template("""$erste$meldung<form method="post" action="/neu">
<label for="benutzer">Benutzername oder E-Mail</label>
<p class="hinweis" id="$hinweis_id">$hinweis</p>
<input id="benutzer" name="benutzer" value="$benutzer" autocomplete="username" autocapitalize="none"
 spellcheck="false" maxlength="$max" required$benutzer_extra>
<label for="anzeige">Anzeigename (freiwillig)</label>
<input id="anzeige" name="anzeige" value="$anzeige" autocomplete="nickname" maxlength="$max"$anzeige_extra>
$passwoerter<button type="submit">Anlegen und anmelden</button>
</form>
$zurueck""")
ZURUECK = '<p><a href="/anmelden">Zurück zur Anmeldung</a></p>'

GEMEINSAM_FELD = "gemeinsam"                               # Häkchen beim Abmelden: auch die Marke „bekannter Browser“ löschen
SPEICHER_LOESCHEN = '"storage"'                            # Clear-Site-Data beim Abmelden am gemeinsamen Rechner (nur unter HTTPS wirksam), auch für andere Personen in diesem Browser
ABMELDEN = string.Template(f"""<p>Angemeldet als $name.</p>
<form method="post" action="/abmelden">
<label class="person"><input type="checkbox" name="{GEMEINSAM_FELD}" value="1"> Gemeinsamer Rechner: diesen Browser vergessen</label>
<button type="submit">Abmelden</button>
</form>
<p><a href="/">Zurück zur Zeiterfassung</a></p>""")
MELDUNG_ID = "meldung"
MELDUNG = string.Template(f'<p class="meldung" role="alert" id="{MELDUNG_ID}">$text</p>\n')
BENUTZER_HINWEIS_ID = "benutzer-hinweis"
PASSWORT_HINWEIS_ID = "passwort-hinweis"
# Feld, an dem eine Meldung beim Neu anlegen hängt (Fokus, aria-invalid); alle übrigen Meldungen betreffen den Benutzernamen.
FEHLER_FELD = {TEXT_PASSWORT_KURZ: "passwort", TEXT_PASSWORT_UNGLEICH: "passwort",
               TEXT_NAME_DOPPELT: "anzeige", TEXT_NAME_LAENGE: "anzeige", TEXT_NAME_ZEICHEN: "anzeige"}


class Eingabefehler(Exception):
    """Fehler mit Status und kurzer Meldung für den Browser."""

    def __init__(self, text: str, status: int = 400, kopf: dict = None):
        """Meldung, HTTP-Status und zusätzliche Kopfzeilen der Antwort."""
        super().__init__(text)
        self.status, self.kopf = status, kopf


class Ungueltig(ValueError):
    """Eine Eingabe verletzt eine Regel; der Text ist für Menschen gedacht und darf so angezeigt werden."""


class CodeFalsch(Ungueltig):
    """Der Einmal-Code beim Festlegen fehlt oder stimmt nicht (Antwort wie ein falsches Passwort, HTTP 401)."""


class PasswortGeaendert(Exception):
    """Passwort oder Sperre der Person haben sich zwischen Prüfung und Speichern geändert (Antwort wie ein falsches Passwort, 401)."""


class LetzterAdmin(Ungueltig):
    """Die Änderung nähme dem letzten nicht gesperrten Admin das Recht oder den Zugang (HTTP 409)."""


class KeinAdmin(Ungueltig):
    """Wer die Verwaltung ausführt, ist laut aktueller Liste kein Admin (mehr) oder gesperrt (HTTP 403)."""


# --- Personenliste -------------------------------------------------------------------------------------------------------------

def personen_datei(daten: str) -> str:
    """Pfad der Personenliste im Ordner daten: anmeldedienst.json, sonst eine vorhandene pfoertner.json (Bestand; „umziehen“ lässt sie liegen), sonst die neue.
    Dienst und Befehle nutzen nur diese Funktion, damit sie dieselbe Datei wählen. Ungueltig, wenn beide da sind: Raten könnte Personen verlieren."""
    neu, alt = os.path.join(daten, PERSONEN_DATEI), os.path.join(daten, PERSONEN_DATEI_ALT)
    if os.path.exists(neu) and os.path.exists(alt):
        raise Ungueltig(TEXT_ZWEI_LISTEN)
    return alt if os.path.exists(alt) else neu


def liste_lesen(pfad: str) -> dict:
    """Die ganze Liste: „personen“, „geloescht“ (IDs, die nie wieder vergeben werden), „geloescht_ordner“ (Datenordner gelöschter Personen,
    die PFOERTNER_UEBERNAHME nicht wieder anlegt) und, wenn gesetzt, „neu_anlegen_offen“. Fehlt die Datei, ist sie leer."""
    try:
        with open(pfad, encoding="utf-8") as f:
            daten = json.load(f)
    except FileNotFoundError:
        daten = {}
    for feld in ("personen", "geloescht", "geloescht_ordner"):
        daten.setdefault(feld, [])
    return daten


@contextlib.contextmanager
def liste_sperre(pfad: str):
    """Sperrdatei <pfad>.sperre um Lesen-Ändern-Schreiben der Liste, auch zwischen Prozessen (Dienst und Befehle per docker exec).
    Wartet, bis sie frei ist; eine Sperre älter als SPERRE_ALT entfernt sie (Rest eines abgestürzten Prozesses). Nie verschachteln:
    Der Thread würde auf sich selbst warten. Fehler: OSError, wenn die Sperre nicht anzulegen ist."""
    sperre = pfad + SPERRE_ENDUNG
    os.makedirs(os.path.dirname(os.path.abspath(pfad)), exist_ok=True)
    ende = time.monotonic() + 2 * SPERRE_ALT
    while True:
        try:
            os.close(os.open(sperre, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
            break
        except (FileExistsError, PermissionError):             # Windows meldet PermissionError, solange ein anderer sie gerade löscht
            if time.monotonic() > ende:
                raise
            _veraltete_sperre_entfernen(sperre)
            time.sleep(SPERRE_TAKT)
    try:
        yield
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.remove(sperre)


def _veraltete_sperre_entfernen(sperre: str) -> None:
    """Entfernt die Sperrdatei, wenn sie älter als SPERRE_ALT ist.
    shortcut: Prüfen und Entfernen sind nicht atomar; zwei Wartende können dabei eine frische Sperre treffen. Reicht für seltene Befehle neben dem Dienst."""
    with contextlib.suppress(OSError):
        if time.time() - os.path.getmtime(sperre) > SPERRE_ALT:
            os.remove(sperre)


def _liste_aendern(pfad: str, aenderung):
    """Unter der Sperrdatei: Liste lesen, aenderung(daten) anwenden, atomar schreiben. Scheitert aenderung, bleibt die Datei, wie sie war.
    -> was aenderung zurückgibt."""
    with liste_sperre(pfad):
        daten = liste_lesen(pfad)
        ergebnis = aenderung(daten)
        liste_schreiben(pfad, daten)
        return ergebnis


def personen_lesen(pfad: str) -> list:
    """Die Personen aus der Liste; fehlt die Datei, ist die Liste leer."""
    return liste_lesen(pfad)["personen"]


def liste_schreiben(pfad: str, daten: dict) -> None:
    """Schreibt die Liste atomar (erst Temp-Datei im selben Ordner, dann umbenennen), nur für den Besitzer lesbar."""
    ordner = os.path.dirname(os.path.abspath(pfad))
    os.makedirs(ordner, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=ordner, prefix="." + os.path.splitext(os.path.basename(pfad))[0] + "-")   # .anmeldedienst-…, .pfoertner-… bzw. .sitzungen-…
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(daten, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, pfad)
    except BaseException:
        if os.path.exists(temp):
            os.unlink(temp)
        raise
    os.chmod(pfad, 0o600)


def passwort_hash(passwort: str, runden: int = RUNDEN) -> dict:
    """Salz, Hash und Rundenzahl für ein Passwort (PBKDF2-SHA256, eigenes Salz)."""
    salz = secrets.token_bytes(SALZ_BYTES)
    return {"salz": salz.hex(), "hash": _ableiten(passwort, salz, runden).hex(), "runden": runden}


def _ableiten(passwort: str, salz: bytes, runden: int) -> bytes:
    """PBKDF2-SHA256 über das Passwort in NFC (gleiche Eingabe auf allen Geräten ergibt denselben Hash)."""
    return hashlib.pbkdf2_hmac("sha256", unicodedata.normalize("NFC", passwort).encode("utf-8"), salz, runden)


ATTRAPPE = {"salz": "00" * SALZ_BYTES, "hash": "00" * 32, "runden": RUNDEN}


def passwort_pruefen(person, passwort: str) -> bool:
    """Prüft das Passwort. Ohne Person oder ohne festgelegtes Passwort wird gegen eine Attrappe gerechnet und abgelehnt
    (gleiche Dauer für unbekannte ID und falsches Passwort)."""
    p = person if person and "hash" in person else ATTRAPPE
    passt = hmac.compare_digest(_ableiten(passwort, bytes.fromhex(p["salz"]), p["runden"]), bytes.fromhex(p["hash"]))
    return passt and p is person


def passwort_gueltig(passwort: str) -> None:
    """Mindestlänge des Passworts, sonst Ungueltig."""
    if len(passwort) < PASSWORT_MIN:
        raise Ungueltig(TEXT_PASSWORT_KURZ)


def neues_passwort(eins: str, zwei: str) -> str:
    """Zweimal eingegebenes neues Passwort: gleich und lang genug, sonst Ungueltig. -> das Passwort."""
    if eins != zwei:
        raise Ungueltig(TEXT_PASSWORT_UNGLEICH)
    passwort_gueltig(eins)
    return eins


def benutzer_pruefen(benutzer) -> str:
    """Der Anmeldename klein geschrieben: 3 bis 80 Zeichen, a-z 0-9 . _ - oder eine E-Mail-Adresse, aber nie in der Form einer ID
    (sonst träfe admin-setzen oder die Geräte-Anmeldung mit dieser ID die falsche Person). Sonst Ungueltig."""
    benutzer = benutzer.strip().lower() if isinstance(benutzer, str) else ""
    if (not BENUTZER_MIN <= len(benutzer) <= BENUTZER_MAX or not (BENUTZER_NAME.fullmatch(benutzer) or BENUTZER_MAIL.fullmatch(benutzer))
            or ID_MUSTER.fullmatch(benutzer)):
        raise Ungueltig(TEXT_BENUTZER)
    return benutzer


def name_pruefen(name) -> str:
    """Der bereinigte Anzeigename: 1 bis 80 Zeichen, keine Steuer- oder Formatzeichen, keines von < > & " '. Sonst Ungueltig."""
    if not isinstance(name, str):
        raise Ungueltig(TEXT_NAME_LAENGE)
    name = name.strip()
    if not 1 <= len(name) <= ANZEIGENAME_MAX:
        raise Ungueltig(TEXT_NAME_LAENGE)
    if any(z in NAME_VERBOTEN or unicodedata.category(z).startswith("C") for z in name):
        raise Ungueltig(TEXT_NAME_ZEICHEN)
    return name


def _name_frei(personen: list, name: str, ausser: str = "") -> None:
    """Die Anmeldeseite zeigt die Anzeigenamen zur Auswahl: keiner darf doppelt vorkommen (auch nicht in anderer Schreibweise). ausser: ID der Person selbst."""
    if any(_vergleichbar(p["anzeigename"]) == _vergleichbar(name) and p["kennung"] != ausser for p in personen):
        raise Ungueltig(TEXT_NAME_DOPPELT)


def _vergleichbar(name: str) -> str:
    """Name zum Vergleichen: Unicode-Normalform NFKC und ohne Groß/klein (Vollbreite, ß/ss und zusammengesetzte Umlaute sehen gleich aus)."""
    return unicodedata.normalize("NFKC", unicodedata.normalize("NFKC", name).casefold())


def neue_id(personen: list, geloescht=()) -> str:
    """Neue zufällige ID (UUID4), die weder eine Person hat noch je eine gelöschte hatte."""
    vergeben = {p["kennung"] for p in personen} | set(geloescht)
    while (kennung := str(uuid.uuid4())) in vergeben:
        pass
    return kennung


def neue_namen(personen: list, benutzer, anzeige: str) -> tuple:
    """Benutzer- und Anzeigename einer neuen Person: gültig (benutzer_pruefen, name_pruefen; Anzeigename Vorgabe = Benutzername) und noch frei.
    -> (Benutzername, Anzeigename); Ungueltig bei Regelverstoß."""
    name = benutzer_pruefen(benutzer)
    if any(p["benutzer"] == name for p in personen):
        raise Ungueltig(TEXT_BENUTZER_DOPPELT)
    anzeigename = name_pruefen(anzeige.strip() or name)
    _name_frei(personen, anzeigename)
    return name, anzeigename


def person_anlegen(pfad: str, benutzer: str, ordner: str, passwort, anzeige: str = "", port: int = None, runden: int = RUNDEN,
                   intern: int = None, kennung: str = None, belegt: frozenset = frozenset(), admin: bool = None, einmal_hash: str = None) -> dict:
    """Legt eine Person an (ID im Feld „kennung“, neu erzeugt, wenn nicht gegeben). Benutzername eindeutig, Anzeigename Vorgabe = ganzer Benutzername,
    Datenordner absolut und noch keiner anderen Person zugeordnet, höchstens MAX_PERSONEN. passwort None: erst beim ersten Anmelden festlegen.
    intern: optionaler Anschluss ohne Anmeldung (z. B. für Home Assistant), darf keinen anderen Anschluss doppeln.
    belegt: weitere Anschlüsse, die nicht in der Liste stehen (laufende Dienste schon gelöschter Personen).
    admin: True/False ausdrücklich; None = Admin nur, wenn es die erste Person ist (sonst gäbe es niemanden, der verwaltet).
    einmal_hash: nur mit passwort None, sha256 des Einmal-Codes, ohne den sich das Passwort nicht festlegen lässt (Wiederherstellen).
    -> die neue Person; Ungueltig bei Regelverstoß."""
    if passwort is not None:
        passwort_gueltig(passwort)
    geheim = passwort_hash(passwort, runden) if passwort is not None else {"passwort_offen": True}   # rechnen vor der Sperre: sie hält nur kurz
    if passwort is None and einmal_hash:
        geheim.update(code_felder(einmal_hash))

    def anlegen(liste):
        """Unter der Sperrdatei: prüft Grenzen, Namen, Ordner und Anschlüsse auf der frisch gelesenen Liste und hängt die Person an. -> die neue Person; Ungueltig bei Regelverstoß."""
        personen = liste["personen"]
        if not personen:                                    # neue Einrichtung: nach der ersten Person (Admin) ist „Neu anlegen“ zu, bis ein Admin es öffnet
            liste.setdefault("neu_anlegen_offen", False)
        if len(personen) >= MAX_PERSONEN:
            raise Ungueltig(TEXT_VOLL.format(anzahl=MAX_PERSONEN))
        name, anzeigename = neue_namen(personen, benutzer, anzeige)
        if not os.path.isabs(ordner):
            raise Ungueltig("Der Datenordner muss ein absoluter Pfad sein.")
        if any(os.path.normpath(p["ordner"]) == os.path.normpath(ordner) for p in personen):
            raise Ungueltig("Dieser Datenordner gehört schon einer anderen Person (zwei Dienste auf einer Datenbank gehen nicht).")
        alle = _belegte_ports(personen) | set(belegt)
        anschluss = port or next(n for n in range(ERSTER_PORT, PORT_MAX + 1) if n not in alle and n != intern)
        if intern is not None and (not 1 <= intern <= PORT_MAX or intern in alle | {anschluss}):
            raise Ungueltig("Der interne Anschluss ist ungültig oder schon belegt.")
        person = {"kennung": kennung or neue_id(personen, liste["geloescht"]), "benutzer": name, "anzeigename": anzeigename, "ordner": ordner,
                  "port": anschluss, **geheim}
        if intern is not None:
            person["intern"] = intern
        if admin or (admin is None and not personen):
            person["admin"] = True
        personen.append(person)
        return person
    return _liste_aendern(pfad, anlegen)


def _uebernahme_eintrag(eintrag: str, wurzeln: list) -> tuple:
    """Ein Eintrag von PFOERTNER_UEBERNAHME „benutzer=ordner[@anschluss][!admin]“ -> (benutzer, ordner, interner Anschluss oder None, admin).
    Der Ordner muss absolut sein, ohne .., und echt unter einer der Wurzeln liegen; sonst Ungueltig."""
    admin = eintrag.endswith(ADMIN_ZUSATZ)
    benutzer, gleich, ordner = eintrag.removesuffix(ADMIN_ZUSATZ).partition("=")
    intern = None
    if "@" in ordner:
        ordner, _, anschluss = ordner.rpartition("@")
        if not anschluss.isdigit():
            raise Ungueltig(TEXT_UEBERNAHME.format(wurzeln=", ".join(wurzeln)))
        intern = int(anschluss)
    teile = ordner.replace("\\", "/").split("/")
    if not gleich or not os.path.isabs(ordner) or ".." in teile or not any(_echt_unter(ordner, w) for w in wurzeln):
        raise Ungueltig(TEXT_UEBERNAHME.format(wurzeln=", ".join(wurzeln)))
    return benutzer_pruefen(benutzer), os.path.normpath(ordner), intern, admin


def _echt_unter(ordner: str, wurzel: str) -> bool:
    """Liegt ordner unter wurzel (nicht die Wurzel selbst)?"""
    ordner, wurzel = os.path.normpath(ordner), os.path.normpath(wurzel)
    try:
        return ordner != wurzel and os.path.commonpath([ordner, wurzel]) == wurzel
    except ValueError:                                     # anderes Laufwerk
        return False


def uebernehmen(pfad: str, eintraege: str, wurzeln: list, profile: str = "") -> list:
    """PFOERTNER_UEBERNAHME beim Start: legt jeden Benutzer, den es noch nicht gibt, wie „person-anlegen … --passwort-beim-ersten-login“ an
    (Anzeigename = Benutzername). Vorhandene bleiben unverändert, auch Ordner und interner Anschluss; nur wenn es keinen nicht gesperrten Admin gibt,
    macht „!admin“ auch einen vorhandenen mit genau diesem Ordner zum Admin und hebt seine Sperre auf. Nennt kein Eintrag „!admin“, wird wie überall die erste Person Admin.
    Ordner gelöschter Personen („geloescht_ordner“) legt sie nicht wieder an, sonst käme eine gelöschte Person mit jedem Neustart zurück.
    Jede neue Person ist offen ohne Code; das Protokoll nennt den Befehl einmal-code (über codes_nachtragen), nie einen Code.
    -> Meldungen fürs Protokoll: abgelehnte, übersprungene und übernommene Einträge."""
    meldungen, liste = [], [e.strip() for e in (eintraege or "").split(",") if e.strip()]
    admin_genannt = any(e.endswith(ADMIN_ZUSATZ) for e in liste)
    for eintrag in liste:
        try:
            benutzer, ordner, intern, admin = _uebernahme_eintrag(eintrag, wurzeln)
            daten = liste_lesen(pfad)
            vorhanden = next((p for p in daten["personen"] if p["benutzer"] == benutzer), None)
            if vorhanden:
                # nur mit diesem Ordner: den Benutzernamen kann jede Person ändern, also auch den eines umbenannten Admins übernehmen
                if admin and os.path.normpath(vorhanden["ordner"]) == ordner and not any(_aktiver_admin(p) for p in daten["personen"]):
                    admin_setzen(pfad, vorhanden["kennung"])
                continue
            if ordner in daten["geloescht_ordner"]:
                meldungen.append(TEXT_UEBERNAHME_GELOESCHT.format(eintrag=eintrag, ordner=ordner))
                continue
            person_anlegen(pfad, benutzer, ordner, None, intern=intern, admin=admin or (False if admin_genannt else None))
            profile_kopieren(profile, ordner)
            meldungen.append(TEXT_UEBERNOMMEN.format(benutzer=benutzer))
        except ValueError as e:
            meldungen.append(f"Anmeldedienst: Übernahme „{eintrag}“ abgelehnt: {e}")
    return meldungen


def _belegte_ports(personen: list) -> set:
    """Alle Anschlüsse, die Personen schon nutzen (Dienst und interner Anschluss)."""
    return {p["port"] for p in personen} | {p["intern"] for p in personen if "intern" in p}


def profile_kopieren(vorlage: str, ordner: str) -> None:
    """Kopiert alle *.json aus dem Vorlagen-Ordner nach <ordner>/profile/ (dort liest die App weitere Profile). Vorhandene Dateien bleiben."""
    if not vorlage or not os.path.isdir(vorlage):
        return
    ziel = os.path.join(ordner, PROFIL_ORDNER)
    os.makedirs(ziel, exist_ok=True)
    for name in sorted(os.listdir(vorlage)):
        quelle = os.path.join(vorlage, name)
        if name.endswith(".json") and os.path.isfile(quelle) and not os.path.exists(os.path.join(ziel, name)):
            shutil.copyfile(quelle, os.path.join(ziel, name))


def name_setzen(pfad: str, kennung: str, name: str) -> str:
    """Ändert den Anzeigenamen der Person (geprüft wie beim Anlegen, nicht doppelt) und schreibt die Liste atomar. -> der gespeicherte Name."""
    name = name_pruefen(name)

    def aendern(person, personen):
        """Setzt den Anzeigenamen, wenn ihn keine andere Person trägt."""
        _name_frei(personen, name, ausser=kennung)
        person["anzeigename"] = name
    _aendern(pfad, kennung, aendern)
    return name


def passwort_setzen(pfad: str, kennung: str, passwort: str, runden: int = RUNDEN, nur_offen: bool = False, code: str = "") -> dict:
    """Neues Passwort mit neuem Salz; bestehende Sitzungen der Person werden damit ungültig, offener Merker und Einmal-Code fallen weg.
    nur_offen: nur, wenn noch kein Passwort festgelegt ist (erstes Anmelden), sonst Ungueltig; hat die Person einen Einmal-Code, muss code
    passen (geprüft auf der frisch gelesenen Liste, sonst CodeFalsch). -> die geänderte Person."""
    passwort_gueltig(passwort)
    return passwort_eintragen(pfad, kennung, passwort_hash(passwort, runden), nur_offen, code)


def passwort_eintragen(pfad: str, kennung: str, neu: dict, nur_offen: bool = False, code: str = "") -> dict:
    """Trägt den fertigen Hash (passwort_hash) ein, ohne selbst zu rechnen: Wer eine Sperre hält, hält sie so nur kurz.
    nur_offen und code wie bei passwort_setzen, geprüft auf der frisch gelesenen Liste. -> die geänderte Person."""
    def aendern(person, _personen):
        """Trägt den Hash ein; bei nur_offen erst Freigabe und Einmal-Code prüfen (sonst Ungueltig)."""
        if nur_offen and not person.get("passwort_offen"):
            raise Ungueltig(TEXT_FALSCH)
        if nur_offen:
            code_pruefen(person, code)
        person.pop("passwort_offen", None)
        person.pop("einmal_hash", None)
        person.pop("einmal_bis", None)
        person.update(neu)
    return _aendern(pfad, kennung, aendern)


def code_passt(person: dict, code) -> bool:
    """Passt code zum Einmal-Code der Person (einmal_hash, sha256, zeitkonstant verglichen) und gilt er noch (einmal_bis)? Ohne einmal_hash nie
    (sonst gehörte das Konto dem, der die Anmeldeseite zuerst erreicht), ohne Frist oder nach ihr auch nicht. Billig: läuft vor jedem Passwort-Hash."""
    return (isinstance(code, str) and "einmal_hash" in person and person.get("einmal_bis", 0) > time.time()
            and hmac.compare_digest(person["einmal_hash"], schluessel_hash(code.strip())))


def code_pruefen(person: dict, code: str) -> None:
    """Wie code_passt, aber CodeFalsch (Text wie ein falsches Passwort), wenn der Code nicht passt."""
    if not code_passt(person, code):
        raise CodeFalsch(TEXT_FALSCH)


def codes_nachtragen(pfad: str) -> list:
    """Beim Start: Ein Einmal-Code älterer Fassungen ohne Frist verfällt (er kann in alten Logs stehen; ein Admin setzt neu zurück). Für jedes
    offene Konto ohne gültigen Code eine Meldung mit dem Befehl einmal-code, nie mit einem Code (das Protokoll des Dienstes lesen mehr als die
    Admins). -> Meldungen fürs Protokoll."""
    meldungen = []
    for person in personen_lesen(pfad):
        if not person.get("passwort_offen"):
            continue
        if "einmal_hash" in person and "einmal_bis" not in person:
            _aendern(pfad, person["kennung"], _alten_code_verwerfen)
        elif person.get("einmal_bis", 0) > time.time():     # gültiger Code; ein abgelaufener sperrt sonst ohne Hinweis
            continue
        meldungen.append(TEXT_CODE_NACHGETRAGEN.format(benutzer=person["benutzer"], kennung=person["kennung"]))
    return meldungen


def _alten_code_verwerfen(person: dict, _personen) -> None:
    """Unter der Sperrdatei: einen Einmal-Code ohne Frist (ältere Fassung) löschen; einer mit Frist bleibt."""
    if "einmal_bis" not in person:
        person.pop("einmal_hash", None)


def code_felder(einmal_hash: str) -> dict:
    """Felder eines neuen Einmal-Codes in der Liste: sein sha256 und die Frist (jetzt plus CODE_DAUER, Sekunden seit 1970)."""
    return {"einmal_hash": einmal_hash, "einmal_bis": int(time.time()) + CODE_DAUER}


def einmal_code_geben(pfad: str, kennung: str) -> tuple:
    """Befehl einmal-code: neuer Einmal-Code für ein Konto ohne Passwort (der alte gilt nicht mehr). -> (Code, Person); Ungueltig mit Passwort."""
    code, einmal_hash = einmal_code()

    def setzen(person, _personen):
        """Unter der Sperrdatei: nur ein offenes Konto bekommt den Code."""
        if not person.get("passwort_offen"):
            raise Ungueltig(TEXT_HAT_PASSWORT)
        person.update(code_felder(einmal_hash))
    return code, _aendern(pfad, kennung, setzen)


def einmal_code() -> tuple:
    """Neuer Einmal-Code für das erste Festlegen des Passworts (Zurücksetzen, Wiederherstellen, Übernahme, Anlegen ohne Passwort)
    -> (Code für den Admin, sha256 für die Liste)."""
    code = secrets.token_urlsafe(CODE_BYTES)
    return code, schluessel_hash(code)


def person_loeschen(pfad: str, kennung: str, letzten_pruefen: bool = False) -> dict:
    """Entfernt nur den Eintrag (der Datenordner bleibt unberührt); die ID kommt nach „geloescht“ und wird nie wieder vergeben,
    der Datenordner (normalisiert) nach „geloescht_ordner“. letzten_pruefen: den letzten Admin nicht löschen (LetzterAdmin). -> die gelöschte Person."""
    def loeschen(daten):
        """Unter der Sperrdatei: Eintrag entfernen, ID und Ordner als gelöscht merken. -> die gelöschte Person."""
        person = _person(daten["personen"], kennung)
        if letzten_pruefen:
            _nicht_letzter_admin(daten["personen"], kennung)
        daten["personen"] = [p for p in daten["personen"] if p["kennung"] != kennung]
        daten["geloescht"].append(kennung)
        ordner = os.path.normpath(person["ordner"])
        if ordner not in daten["geloescht_ordner"]:
            daten["geloescht_ordner"].append(ordner)
        return person
    return _liste_aendern(pfad, loeschen)


def uebernahme_freigeben(pfad: str, ordner: str) -> None:
    """Notausgang: nimmt einen Ordner aus „geloescht_ordner“, damit PFOERTNER_UEBERNAHME ihn wieder anlegt. Ungueltig, wenn er dort nicht steht."""
    ordner = os.path.normpath(ordner)

    def freigeben(daten):
        """Unter der Sperrdatei: Ordner aus „geloescht_ordner“ nehmen; Ungueltig, wenn er dort nicht steht."""
        if ordner not in daten["geloescht_ordner"]:
            raise Ungueltig(TEXT_NICHT_GELOESCHT)
        daten["geloescht_ordner"].remove(ordner)
    _liste_aendern(pfad, freigeben)


def _person(personen: list, kennung) -> dict:
    """Die Person mit dieser ID, sonst Ungueltig."""
    for p in personen:
        if p["kennung"] == kennung:
            return p
    raise Ungueltig(TEXT_ID)


def _aendern(pfad: str, kennung: str, aenderung) -> dict:
    """Unter der Sperrdatei: wendet aenderung(person, personen) auf die Person an und schreibt atomar. -> die geänderte Person."""
    def aendern(daten):
        """Unter der Sperrdatei: Person suchen und aenderung anwenden. -> die geänderte Person."""
        person = _person(daten["personen"], kennung)
        aenderung(person, daten["personen"])
        return person
    return _liste_aendern(pfad, aendern)


def _aktiver_admin(person) -> bool:
    """Darf die Person verwalten? Admin und nicht gesperrt (ein gesperrter Admin meldet sich nicht an und zählt nicht)."""
    return bool(person and person.get("admin") and not person.get("gesperrt"))


def _nicht_letzter_admin(personen: list, kennung: str) -> None:
    """LetzterAdmin, wenn diese Person der einzige nicht gesperrte Admin ist: sonst könnte niemand mehr verwalten."""
    if _aktiver_admin(_person(personen, kennung)) and not any(_aktiver_admin(p) for p in personen if p["kennung"] != kennung):
        raise LetzterAdmin(TEXT_LETZTER_ADMIN)


def _merker(person: dict, feld: str, an: bool) -> None:
    """Setzt einen Merker (admin, gesperrt) auf True oder entfernt ihn; in der Datei steht nur, was gilt."""
    if an:
        person[feld] = True
    else:
        person.pop(feld, None)


def benutzer_setzen(pfad: str, kennung: str, benutzer) -> dict:
    """Neuer Benutzername (Regeln wie beim Anlegen, eindeutig). War der Anzeigename die Vorgabe (= alter Benutzername), wandert er mit
    und darf dann keinem anderen Anzeigenamen gleichen. -> die geänderte Person."""
    benutzer = benutzer_pruefen(benutzer)

    def aendern(person, personen):
        """Setzt den Benutzernamen (nicht doppelt); war der Anzeigename gleich, zieht er mit."""
        if any(p["benutzer"] == benutzer and p["kennung"] != kennung for p in personen):
            raise Ungueltig(TEXT_BENUTZER_DOPPELT)
        if person["anzeigename"] == person["benutzer"]:
            _name_frei(personen, benutzer, ausser=kennung)
            person["anzeigename"] = benutzer
        person["benutzer"] = benutzer
    return _aendern(pfad, kennung, aendern)


def admin_setzen(pfad: str, wer: str) -> dict:
    """Notausgang (Befehl admin-setzen, Übernahme mit „!admin“): macht die Person (ID oder Benutzername) zum Admin und hebt ihre Sperre auf.
    Die ID gewinnt vor einem gleich lautenden Benutzernamen. -> die geänderte Person; Ungueltig, wenn es sie nicht gibt."""
    wer = wer.strip().lower()

    def setzen(daten):
        """Unter der Sperrdatei: Person nach ID oder Benutzername suchen, Admin und nicht gesperrt setzen. -> die Person; Ungueltig, wenn es sie nicht gibt."""
        personen = daten["personen"]
        person = next((p for p in personen if p["kennung"] == wer), None) or next((p for p in personen if p["benutzer"] == wer), None)
        if person is None:
            raise Ungueltig(TEXT_ID)
        _merker(person, "admin", True)
        _merker(person, "gesperrt", False)
        return person
    return _liste_aendern(pfad, setzen)


def rolle_setzen(pfad: str, kennung: str, admin: bool, letzten_pruefen: bool = True) -> dict:
    """Macht die Person zum Admin oder nimmt ihr das Recht; dem letzten nicht gesperrten Admin nie (LetzterAdmin), außer letzten_pruefen ist aus."""
    def aendern(person, personen):
        """Setzt oder nimmt das Admin-Recht; den letzten Admin nicht (LetzterAdmin), außer letzten_pruefen ist aus."""
        if not admin and letzten_pruefen:
            _nicht_letzter_admin(personen, kennung)
        _merker(person, "admin", admin)
    return _aendern(pfad, kennung, aendern)


def sperre_setzen(pfad: str, kennung: str, gesperrt: bool) -> dict:
    """Sperrt die Person (sie kann sich nicht anmelden, ihr Dienst läuft nicht) oder hebt die Sperre auf; den letzten nicht gesperrten Admin nie."""
    def aendern(person, personen):
        """Setzt oder hebt die Sperre auf; beim Sperren nie den letzten Admin und ohne alte Geräte-Schlüssel."""
        if gesperrt:
            _nicht_letzter_admin(personen, kennung)
            person.pop("geraete", None)                         # wie Sitzungen: nach dem Entsperren gilt kein alter Geräte-Schlüssel wieder
        _merker(person, "gesperrt", gesperrt)
    return _aendern(pfad, kennung, aendern)


def schluessel_hash(wert: str) -> str:
    """sha256 (hex) eines Geheimnisses (Geräte-Schlüssel, Cookie-Wert): gespeichert wird nur er, nie der Wert."""
    return hashlib.sha256(wert.encode()).hexdigest()


def gueltige_geraete(person: dict) -> list:
    """Die Geräte der Person, deren Schlüssel noch gilt: ausgegeben mit dem aktuellen Salz (neues Passwort = alle ungültig)."""
    salz = person.get("salz")
    return [g for g in person.get("geraete", []) if salz and g.get("salz") == salz]


def geraet_name_pruefen(name) -> str:
    """Der bereinigte Gerätename: Regeln wie beim Anzeigenamen, höchstens GERAET_NAME_MAX Zeichen. Sonst Ungueltig."""
    try:
        name = name_pruefen(name)
    except Ungueltig:
        raise Ungueltig(TEXT_GERAET_NAME)
    if len(name) > GERAET_NAME_MAX:
        raise Ungueltig(TEXT_GERAET_NAME)
    return name


def geraet_anlegen(pfad: str, kennung: str, name: str, salz: str) -> tuple:
    """Neuer Geräte-Schlüssel für die Person, gebunden an ihr Salz bei der Prüfung des Passworts. Gespeichert wird nur sein sha256;
    höchstens GERAETE_MAX je Person (das älteste fällt weg). PasswortGeaendert, wenn sich Passwort oder Sperre seit der Prüfung geändert haben.
    -> (Schlüssel, Geräte-ID)."""
    schluessel = secrets.token_urlsafe(32)
    neu = {"id": uuid.uuid4().hex, "name": name, "hash": schluessel_hash(schluessel), "salz": salz, "seit": time.strftime("%Y-%m-%d")}

    def aendern(person, _personen):
        """Hängt das neue Gerät an (höchstens GERAETE_MAX); gesperrt oder Passwort inzwischen geändert: PasswortGeaendert."""
        if person.get("gesperrt") or person.get("salz") != salz:
            raise PasswortGeaendert(TEXT_FALSCH)
        person["geraete"] = (gueltige_geraete(person) + [neu])[-GERAETE_MAX:]
    _aendern(pfad, kennung, aendern)
    return schluessel, neu["id"]


def geraet_entfernen(pfad: str, kennung: str, geraet_id: str) -> None:
    """Entfernt ein Gerät der Person; sein Schlüssel gilt sofort nicht mehr. Ungueltig, wenn die Person dieses Gerät nicht hat."""
    def aendern(person, _personen):
        """Nimmt das Gerät aus der Liste; Ungueltig, wenn die Person es nicht hat."""
        geraete = person.get("geraete", [])
        if not any(g["id"] == geraet_id for g in geraete):
            raise Ungueltig(TEXT_GERAET_UNBEKANNT)
        person["geraete"] = [g for g in geraete if g["id"] != geraet_id]
    _aendern(pfad, kennung, aendern)


def bekannt_marke(person: dict, ablauf: int) -> str:
    """Marke „bekannter Browser“ für die Person bis ablauf (Unix-Zeit): HMAC über ID und Ablauf mit dem Passwort-Hash als Schlüssel.
    So braucht sie keine Datei, überlebt einen Neustart und gilt nach einem neuen Passwort nicht mehr."""
    nachricht = f"{BEKANNT_COOKIE}.{person['kennung']}.{ablauf}".encode()
    return f"{ablauf}.{hmac.new(bytes.fromhex(person['hash']), nachricht, hashlib.sha256).hexdigest()}"


def bekannt_marke_gueltig(person, wert: str) -> bool:
    """Passt die Marke wert zur Person (mit Passwort), ist sie noch nicht abgelaufen und läuft sie nicht später ab als BEKANNT_MARKE_DAUER ab jetzt
    (früher ausgegebene Marken mit längerer Laufzeit gelten so nicht mehr)?"""
    teile = BEKANNT_MARKE.fullmatch(wert or "")
    if not person or "hash" not in person or not teile or not time.time() < int(teile[1]) <= time.time() + BEKANNT_MARKE_DAUER:
        return False
    return hmac.compare_digest(bekannt_marke(person, int(teile[1])), wert)


def sitzungen_laden(pfad: str) -> dict:
    """Sitzungen aus der Datei: {sha256: (kennung, salz, ablauf, beginn)}, ohne abgelaufene und ohne ungültige Einträge,
    je Person höchstens SITZUNGEN_JE_PERSON (die neuesten). Fehlt die Datei oder ist sie kaputt: leer (kein Absturz)."""
    try:
        with open(pfad, encoding="utf-8") as f:
            daten = json.load(f)
    except (OSError, ValueError):
        return {}
    if not isinstance(daten, dict):
        return {}
    jetzt = time.time()
    sitzungen = {k: (s["kennung"], s["salz"], s["ablauf"], s["beginn"]) for k, s in daten.items()
                 if SITZUNG_SCHLUESSEL.fullmatch(k) and _sitzung_eintrag_gueltig(s) and s["ablauf"] > jetzt}
    return _je_person_begrenzen(sitzungen)


def _sitzung_eintrag_gueltig(eintrag) -> bool:
    """Hat ein Eintrag der Sitzungsdatei die richtige Form (kennung und salz als Text, ablauf und beginn als Zahl)?"""
    zahl = (int, float)
    return (isinstance(eintrag, dict) and all(isinstance(eintrag.get(f), str) for f in ("kennung", "salz"))
            and all(isinstance(eintrag.get(f), zahl) and not isinstance(eintrag.get(f), bool) for f in ("ablauf", "beginn")))


def _je_person_begrenzen(sitzungen: dict) -> dict:
    """Behält je Person die SITZUNGEN_JE_PERSON Sitzungen mit dem spätesten Ablauf."""
    behalten, anzahl = {}, {}
    for k, s in sorted(sitzungen.items(), key=lambda e: e[1][2], reverse=True):
        if anzahl.get(s[0], 0) < SITZUNGEN_JE_PERSON:
            behalten[k], anzahl[s[0]] = s, anzahl.get(s[0], 0) + 1
    return behalten


def sitzungen_schreiben(pfad: str, sitzungen: dict) -> None:
    """Schreibt die Sitzungen atomar und nur für den Besitzer lesbar (wie die Liste)."""
    liste_schreiben(pfad, {k: {"kennung": s[0], "salz": s[1], "ablauf": s[2], "beginn": s[3]} for k, s in sitzungen.items()})


def passwort_oeffnen(pfad: str, kennung: str, einmal_hash: str) -> dict:
    """Passwort zurücksetzen: Hash und Salz fallen weg, die Person legt beim nächsten Anmelden ein neues fest, aber nur mit dem Einmal-Code
    zu einmal_hash (sonst könnte das jeder, der die Anmeldeseite erreicht). Alte Sitzungen gelten damit nicht mehr."""
    def aendern(person, _personen):
        """Löscht Hash, Salz und Runden und merkt den Einmal-Code für das neue Passwort."""
        for feld in ("salz", "hash", "runden"):
            person.pop(feld, None)
        person.update(passwort_offen=True, **code_felder(einmal_hash))
    return _aendern(pfad, kennung, aendern)


# --- Weiterleitung -------------------------------------------------------------------------------------------------------------

def _ohne_hop(kopf: list) -> list:
    """Kopfzeilen ohne die hop-by-hop-Angaben (auch die, die Connection selbst nennt)."""
    weg = HOP_KOPF | {t.strip().lower() for n, w in kopf if n.lower() == "connection" for t in w.split(",")}
    return [(n, w) for n, w in kopf if n.lower() not in weg]


def dienst_koepfe(wert: str) -> dict:
    """Beide Köpfe des Dienstes (neu und alt) mit demselben Wert („anmeldung“ oder „geraet-ungueltig“) für eine 401."""
    return {KOPF_DIENST: wert, KOPF_DIENST_ALT: wert}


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


def umgebung(person: dict, hosts: str, aussen_port: int) -> dict:
    """Umgebung für den Dienst einer Person. Eine leere Host-Liste bleibt leer (der Anmeldedienst lässt dann selbst nur IP-Adressen und localhost
    durch, auch am internen Anschluss); sonst kommen der Anschluss des Dienstes
    (Gesundheitsprüfung des Anmeldedienstes) und, wenn eingetragen, der interne Anschluss ohne Anmeldung dazu. HO_PLATTFORM fällt weg: Der Dienst läuft als „server“ (auch /mobil/).
    HO_ANMELDEDIENST=1: Der Dienst glaubt den Admin-Kopf nur dann (Update-Hinweis nur für Admins, routen.eingabe.ANMELDEDIENST)."""
    env = dict(os.environ)
    env.pop("HO_PLATTFORM", None)
    liste = _hosts(hosts, aussen_port)
    if liste:
        liste.append(f"127.0.0.1:{person['port']}")
        if "intern" in person:
            liste.append(f"127.0.0.1:{person['intern']}")
    env.update(HO_DATEN=person["ordner"], HOST="127.0.0.1", PORT=str(person["port"]), HO_HOSTS=",".join(liste), HO_ANMELDEDIENST="1")
    return env


# --- Sperre nach Fehlversuchen und Massenanlage ---------------------------------------------------------------------------------------

def adresse_kuerzen(wert: str) -> str:
    """Schlüssel einer Gegenstelle für Sperren und Grenzen: IPv6 als sein /64 (sonst gäbe ein Anschluss beliebig viele frische Adressen),
    IPv4 in IPv6 als IPv4, IPv4 unverändert. Unlesbares (kaputter X-Forwarded-For) bleibt roh, statt die Anfrage abzulehnen."""
    try:
        ip = ipaddress.ip_address(wert)
    except ValueError:
        return wert
    if ip.version == 4:
        return wert
    if ip.ipv4_mapped:
        return str(ip.ipv4_mapped)
    return str(ipaddress.IPv6Network((int(ip), IPV6_PRAEFIX), strict=False))


class Sperre:
    """Versuche je Schlüssel (Person oder Adresse); ab der Grenze gesperrt, jede weitere Sperre doppelt so lang (bis höchstens)."""
    GRENZE = 5
    BASIS = 30.0
    HOECHSTENS = 3600.0
    VERGESSEN = 24 * 3600.0                                # so lange ohne Versuch: Zähler beginnt neu
    MAX_EINTRAEGE = 10000

    def __init__(self, grenze: int = GRENZE, basis: float = BASIS, hoechstens: float = HOECHSTENS, gemerkt=None):
        """Leere Liste; uhr ist austauschbar für Tests. gemerkt: Aufruf ohne Argumente, wenn eine Sperre neu gesetzt oder aufgehoben wurde (der
        Anmeldedienst schreibt dann SPERREN_DATEI); mit ihm gilt die Wanduhr, damit die Zeitpunkte einen Neustart überleben."""
        self.grenze, self.basis, self.hoechstens, self.gemerkt = grenze, basis, hoechstens, gemerkt
        self.eintraege, self.lock, self.uhr = {}, threading.Lock(), time.time if gemerkt else time.monotonic

    def fehlversuch(self, schluessel: str) -> None:
        """Zählt einen Versuch und setzt ab der Grenze die Sperre. gemerkt nur, wenn eine Sperre neu beginnt: Versuche während einer laufenden
        (Gesamt-Sperre mit Ausnahme für bekannte Adressen) schrieben sonst jedes Mal die ganze Datei; ihre Verlängerung vergisst erst ein Neustart."""
        jetzt = self.uhr()
        with self.lock:
            anzahl, alt_bis, letzter = self.eintraege.get(schluessel, (0, 0.0, jetzt))
            anzahl = 1 if jetzt - letzter > self.VERGESSEN else anzahl + 1
            bis = jetzt + min(self.basis * 2 ** min(anzahl - self.grenze, 20), self.hoechstens) if anzahl >= self.grenze else 0.0
            if len(self.eintraege) >= self.MAX_EINTRAEGE:
                self._aufraeumen(jetzt)
            self.eintraege[schluessel] = (anzahl, bis, jetzt)
        if bis and alt_bis <= jetzt and self.gemerkt:     # nur neu gesetzte Sperren: ein Zähler darunter darf nach einem Neustart neu beginnen
            self.gemerkt()

    def _aufraeumen(self, jetzt: float) -> None:
        """Unter lock bei voller Liste: Vergessenes fällt weg; ist sie dann noch voll, bleibt die Hälfte, gesperrte und Zähler mit den meisten
        Versuchen zuerst. So löscht eine Flut neuer Schlüssel keinen laufenden Zähler, und die Liste bleibt begrenzt."""
        frisch = {k: e for k, e in self.eintraege.items() if e[1] > jetzt or jetzt - e[2] <= self.VERGESSEN}
        if len(frisch) >= self.MAX_EINTRAEGE:
            rang = sorted(frisch, key=lambda k: (frisch[k][1] > jetzt, frisch[k][0], frisch[k][2]), reverse=True)
            frisch = {k: frisch[k] for k in rang[:self.MAX_EINTRAEGE // 2]}
        self.eintraege = frisch

    def gesperrt_bis(self, schluessel: str) -> float:
        """Zeitpunkt (Uhr der Sperre), bis zu dem der Schlüssel gesperrt ist; 0 ohne Sperre."""
        return self.eintraege.get(schluessel, (0, 0.0, 0.0))[1]

    def gesperrt(self, schluessel: str) -> bool:
        """Ist der Schlüssel gerade gesperrt?"""
        return self.uhr() < self.gesperrt_bis(schluessel)

    def erfolg(self, schluessel: str) -> None:
        """Erfolgreiche Anmeldung: Zähler zurücksetzen."""
        with self.lock:
            alt = self.eintraege.pop(schluessel, None)
        if alt and alt[1] and self.gemerkt:
            self.gemerkt()

    def gesetzte(self) -> dict:
        """Die gesetzten Sperren zum Speichern: {Schlüssel: [Anzahl, bis, letzter Versuch]} (Wanduhr), abgelaufene nicht."""
        jetzt = self.uhr()
        with self.lock:
            return {k: list(e) for k, e in self.eintraege.items() if e[1] > jetzt}

    def laden(self, gespeichert) -> None:
        """Übernimmt gespeicherte Sperren (gesetzte, siehe dort). Unpassende Einträge fallen weg; keine gilt länger als hoechstens ab jetzt
        (eine bearbeitete Datei sperrt niemanden für immer)."""
        jetzt = self.uhr()
        if not isinstance(gespeichert, dict):
            return
        for k, e in list(gespeichert.items())[:self.MAX_EINTRAEGE]:
            if (isinstance(k, str) and isinstance(e, list) and len(e) == 3 and type(e[0]) is int
                    and all(isinstance(w, (int, float)) and not isinstance(w, bool) for w in e[1:]) and e[1] > jetzt):
                self.eintraege[k] = (e[0], min(float(e[1]), jetzt + self.hoechstens), min(float(e[2]), jetzt))


# --- Dienst --------------------------------------------------------------------------------------------------------------------

class Server(ThreadingHTTPServer):
    """ThreadingHTTPServer mit fester Zahl an Plätzen: Ist keiner frei, schließt er die neue Verbindung sofort, statt je Verbindung einen Thread zu starten."""
    daemon_threads = True

    def __init__(self, adresse, handler, proxy: str = ""):
        """Wie ThreadingHTTPServer, dazu MAX_VERBINDUNGEN Plätze und die Zahl offener Verbindungen je Gegenstelle (adresse_kuerzen).
        proxy: Adresse des eigenen Proxys (PFOERTNER_PROXY); über ihn kommen alle, für ihn gilt die Grenze je Gegenstelle nicht."""
        super().__init__(adresse, handler)
        self.plaetze = threading.BoundedSemaphore(MAX_VERBINDUNGEN)
        self.proxy, self.offen, self.offen_lock = proxy, {}, threading.Lock()

    def _zu_viele(self, gegenstelle: str, wer: str) -> bool:
        """Unter offen_lock: Sind nur noch RESERVE Plätze frei und hat wer schon JE_GEGENSTELLE? Erst dann greift die Grenze, damit eine
        Gegenstelle, die sofort neu verbindet, nicht alle Plätze belegt; ein Proxy ohne PFOERTNER_PROXY behält bis dahin alle Plätze."""
        return (gegenstelle != self.proxy and self.offen.get(wer, 0) >= JE_GEGENSTELLE
                and sum(self.offen.values()) >= MAX_VERBINDUNGEN - RESERVE)

    def _belegen(self, client_address) -> bool:
        """Belegt einen Platz für die Gegenstelle -> False, wenn keiner frei ist oder sie schon zu viele hat."""
        wer = adresse_kuerzen(client_address[0])
        with self.offen_lock:
            if self._zu_viele(client_address[0], wer) or not self.plaetze.acquire(blocking=False):
                return False
            self.offen[wer] = self.offen.get(wer, 0) + 1
        return True

    def _freigeben(self, client_address) -> None:
        """Gibt den Platz der Gegenstelle wieder frei."""
        wer = adresse_kuerzen(client_address[0])
        with self.offen_lock:
            rest = self.offen.pop(wer) - 1
            if rest:
                self.offen[wer] = rest
        self.plaetze.release()

    def process_request(self, request, client_address):
        """Belegt einen Platz und startet den Thread; ohne freien Platz wird die Verbindung geschlossen."""
        if not self._belegen(client_address):
            return self.shutdown_request(request)
        try:
            super().process_request(request, client_address)
        except BaseException:
            self._freigeben(client_address)
            raise

    def process_request_thread(self, request, client_address):
        """Bearbeitet die Verbindung und gibt den Platz danach frei."""
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._freigeben(client_address)


class Anmeldedienst:
    """Personenliste, Sitzungen, Unterprozesse und der HTTP-Dienst davor."""

    def __init__(self, daten: str, host: str = "0.0.0.0", port: int = 8000, hosts: str = "", app: str = APP_VORGABE, sicher: bool = False,
                 intern_host: str = INTERN_HOST, personen_ordner: str = PERSONEN_VORGABE, profile: str = "", proxy: str = "",
                 papierkorb: str = PAPIERKORB_VORGABE, intern_token: str = ""):
        """Liest die Personenliste und belegt den Anschluss; Unterprozesse und interne Anschlüsse startet erst starten().
        proxy: Adresse des eigenen Proxys; nur von ihm gilt X-Forwarded-For für Sperren und Ratenbegrenzung.
        papierkorb: Ordner für die Daten gelöschter Personen. self.personen: Personen, deren Dienst läuft (gesperrte nicht).
        intern_token: leer oder das Token, das die internen Anschlüsse verlangen (PFOERTNER_INTERN_TOKEN, S14)."""
        self.liste = personen_datei(daten)
        # per Befehl Angelegte und Gelöschte wirken nach einem Neustart
        self.personen = [p for p in personen_lesen(self.liste) if not p.get("gesperrt")]
        self.papierkorb = papierkorb
        self.app, self.sicher, self.neustart_pause = app, sicher, NEUSTART_PAUSE
        self.personen_ordner, self.profile = os.path.abspath(personen_ordner), profile
        self.sitzungen_datei = os.path.join(daten, SITZUNGEN_DATEI)
        self.sitzungen, self.lock, self.liste_lock = sitzungen_laden(self.sitzungen_datei), threading.Lock(), threading.Lock()
        self.liste_merker, self.liste_merker_lock = (None, None), threading.Lock()   # (Stand, Liste) für die Lesewege, siehe liste_gelesen
        self.geraete_index = (None, {})                     # (gelesene Liste, {sha256: kennung}): falsche Schlüssel lesen die Datei nicht
        self.gesund_merker = (0.0, None)                    # (Zeit, Werte) des letzten guten /health, siehe gesundheit
        self.sperren_datei, self.sperren_lock, self.intern_token = os.path.join(daten, SPERREN_DATEI), threading.Lock(), intern_token
        self.sperre_person, self.sperre_adresse = Sperre(gemerkt=self._sperren_speichern), Sperre(ADRESSE_GRENZE, gemerkt=self._sperren_speichern)
        self.sperre_gesamt, self.bekannt, self.proxy_gemeldet = Sperre(GESAMT_GRENZE, gemerkt=self._sperren_speichern), {}, False
        self._sperren_laden()
        self.sperre_anlage = Sperre(ANLAGE_GRENZE, ANLAGE_BASIS, ANLAGE_HOECHSTENS)
        self.sperre_neu_fehler = Sperre(ADRESSE_GRENZE)                # Fehlanfragen beim Neu anlegen je Adresse, wie Anmeldeversuche
        self.rechnen = threading.BoundedSemaphore(GLEICHZEITIG_RECHNEN)
        self.gross, self.anlage_lock, self.proxy = threading.BoundedSemaphore(GROSS_GLEICHZEITIG), threading.Lock(), proxy
        self.prozesse, self.halt, self.intern, self.intern_host = {}, threading.Event(), {}, intern_host
        self.httpd = Server((host, port), type("H", (Handler,), {"pf": self}), proxy)
        self.hosts_roh = hosts
        self.hosts = frozenset(_hosts(hosts, self.httpd.server_address[1]))

    def _gemerkte_sperren(self) -> dict:
        """Die Sperren, die einen Neustart überleben: Name in SPERREN_DATEI -> Sperre."""
        return {"person": self.sperre_person, "adresse": self.sperre_adresse, "gesamt": self.sperre_gesamt}

    def _sperren_laden(self) -> None:
        """Liest SPERREN_DATEI beim Start; fehlt sie oder ist sie kaputt, beginnt jede Sperre leer (kein Absturz)."""
        try:
            with open(self.sperren_datei, encoding="utf-8") as f:
                daten = json.load(f)
        except (OSError, ValueError):
            return
        if isinstance(daten, dict):
            for name, sperre in self._gemerkte_sperren().items():
                sperre.laden(daten.get(name))

    def _sperren_speichern(self) -> None:
        """Schreibt alle gesetzten Sperren atomar nach SPERREN_DATEI (nur für den Besitzer lesbar). Ein Schreibfehler hält keine Anmeldung auf:
        die Sperre gilt im Speicher weiter, nur ein Neustart vergäße sie."""
        with self.sperren_lock:
            try:
                liste_schreiben(self.sperren_datei, {name: s.gesetzte() for name, s in self._gemerkte_sperren().items()})
            except OSError as e:
                print(LOG_SPERREN_NICHT_GESCHRIEBEN.format(fehler=type(e).__name__), flush=True)

    def starten(self) -> None:
        """Startet die Dienste aller Personen aus der Liste."""
        for person in list(self.personen):
            self._person_starten(person)

    def _person_starten(self, person: dict) -> None:
        """Startet den Dienst der Person mit einer Wache, die ihn nach einem Absturz neu startet, und den internen Anschluss, wenn eingetragen.
        Ist der interne Anschluss nicht frei (OSError), läuft der Dienst ohne ihn weiter; das Log sagt es."""
        self._starten(person, None)
        threading.Thread(target=self._wache, args=(person,), daemon=True).start()
        if "intern" in person:
            try:
                dienst = Server((self.intern_host, person["intern"]), type("I", (InternHandler,), {"pf": self, "person": person}))
            except OSError as e:                                # ein belegter interner Anschluss darf weder sie noch andere aufhalten
                print(LOG_INTERN_BELEGT.format(anschluss=person["intern"], kennung=person["kennung"], fehler=type(e).__name__), flush=True)
                return
            with self.lock:
                self.intern[person["kennung"]] = dienst
            threading.Thread(target=dienst.serve_forever, daemon=True).start()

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
        eintrag = _liste_aendern(self.liste, umstellen)
        if eintrag is not None:
            print(f"Anmeldedienst: Dienst von {person['kennung']} nutzt jetzt Anschluss {eintrag['port']} statt {person['port']}", flush=True)
            person["port"] = eintrag["port"]

    def _prozess(self, kennung: str):
        """Der Prozess, den dieser Anmeldedienst für die ID betreibt, oder None."""
        with self.lock:
            return self.prozesse.get(kennung)

    def _wache(self, person: dict) -> None:
        """Wartet auf das Ende des Unterprozesses und startet ihn neu; stürzt er schnell wieder ab, wird die Pause länger.
        Endet, sobald der Dienst gestoppt oder ersetzt ist."""
        kennung, pause = person["kennung"], self.neustart_pause
        while not self.halt.is_set() and (prozess := self._prozess(kennung)) is not None:
            beginn = time.monotonic()
            prozess.wait()
            if self.halt.is_set() or self._prozess(kennung) is not prozess:
                return
            pause = self.neustart_pause if time.monotonic() - beginn >= STABIL else min(pause * 2, HOECHSTE_PAUSE)
            print(f"Anmeldedienst: Dienst von {kennung} beendet, Neustart in {pause:g} s", flush=True)
            if self.halt.wait(pause):
                return
            self._starten(person, prozess, neu_waehlen=not prozess.gebunden.is_set())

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
        beendet ist, damit seine Dateien frei sind."""
        with self.lock:
            self.personen = [p for p in self.personen if p["kennung"] != kennung]
            prozess, intern = self.prozesse.pop(kennung, None), self.intern.pop(kennung, None)
        self.sitzungen_beenden(kennung)
        if intern:
            intern.shutdown()
            intern.server_close()
        if prozess:
            _prozesse_beenden([prozess])

    def _admin_pruefen(self, von) -> None:
        """Unter liste_lock auf frisch gelesener Liste: Ist der Ausführende (ID) noch Admin und nicht gesperrt? Sonst KeinAdmin.
        So gilt ein Entzug des Rechts auch für Anfragen, deren Körper schon unterwegs war. von None: kein Admin-Weg (Selbst-Löschen), keine Prüfung."""
        if von is not None and not _aktiver_admin(next((p for p in personen_lesen(self.liste) if p["kennung"] == von), None)):
            raise KeinAdmin(TEXT_KEIN_ADMIN)

    def _neue_person(self, benutzer: str, passwort, daten_holen, anzeige: str = "", von=None, einmal_hash: str = None) -> dict:
        """Neue Person mit neuer ID und Datenordner <personen_ordner>/<id> (nie woanders): Eintrag, dann daten_holen(ordner), dann Dienst starten.
        Scheitert daten_holen (OSError, Ungueltig), fällt der Eintrag wieder weg. von: ID des ausführenden Admins (siehe _admin_pruefen). einmal_hash: siehe person_anlegen.
        -> die Person; Ungueltig bei Regelverstoß."""
        with self.liste_lock:
            self._admin_pruefen(von)
            liste = liste_lesen(self.liste)
            kennung = neue_id(liste["personen"], liste["geloescht"])
            ordner = os.path.join(self.personen_ordner, kennung)
            with self.lock:
                laufend = _belegte_ports(self.personen)
            person = person_anlegen(self.liste, benutzer, ordner, passwort, anzeige=anzeige, kennung=kennung, belegt=laufend, einmal_hash=einmal_hash)
            try:
                daten_holen(ordner)
            except (OSError, Ungueltig):
                person_loeschen(self.liste, kennung)
                raise
        self.dienst_starten(person)
        return person

    def person_neu(self, benutzer: str, anzeige: str, passwort: str) -> dict:
        """Legt eine Person auf der Anmeldeseite an: leerer Datenordner mit den Profilen aus der Vorlage, Dienst sofort starten
        (bereit() wartet auf ihn). -> die Person; Ungueltig bei Regelverstoß."""
        def ordner_anlegen(ordner):
            """Legt den Datenordner an und kopiert die Profile hinein (vor dem Start des Dienstes)."""
            os.makedirs(ordner, exist_ok=True)
            profile_kopieren(self.profile, ordner)              # vor dem Start: die App liest Profile nur beim Start
        return self._neue_person(benutzer, passwort, ordner_anlegen, anzeige)

    def neu_offen(self) -> bool:
        """Darf man sich gerade selbst anlegen? Ohne Personen immer (sonst käme niemand hinein), danach nach dem Schalter der Admins.
        Nie gesetzt (Listen von vor dem 21.11.2026): offen wie bisher; neue Einrichtungen setzen ihn mit der ersten Person auf zu (person_anlegen)."""
        liste = self.liste_gelesen()
        return not liste["personen"] or liste.get("neu_anlegen_offen", True)

    def neu_schalten(self, offen: bool, von=None) -> None:
        """Schalter „Neu anlegen“ der Admins."""
        with self.liste_lock:
            self._admin_pruefen(von)
            _liste_aendern(self.liste, lambda liste: liste.update(neu_anlegen_offen=offen))

    def loeschen(self, kennung: str, von=None) -> str:
        """Löscht eine Person: Dienst und Sitzungen enden, die ID kommt nach „geloescht“, nie den letzten Admin (LetzterAdmin).
        Ein Datenordner unter PFOERTNER_PERSONEN wandert in den Papierkorb (<JJJJ-MM-TT_HHMM>_<id>); übernommene Ordner bleiben, wo sie sind.
        Erst die Daten verschieben, dann den Eintrag entfernen: Scheitert das Verschieben (OSError), bleibt die Person und ihr Dienst startet wieder.
        -> Hinweis für die Antwort (nur der Ordnername, nie ein Pfad) oder leer."""
        with self.liste_lock:
            self._admin_pruefen(von)
            personen = personen_lesen(self.liste)
            person = _person(personen, kennung)
            _nicht_letzter_admin(personen, kennung)
            self.dienst_stoppen(kennung)
            try:
                hinweis = self._daten_wegraeumen(person)
            except OSError:
                if not person.get("gesperrt"):
                    self.dienst_starten(person)
                raise
            person_loeschen(self.liste, kennung, letzten_pruefen=True)
        return hinweis

    def _daten_wegraeumen(self, person: dict) -> str:
        """Datenordner unter PFOERTNER_PERSONEN in den Papierkorb; übernommene Ordner bleiben. -> Hinweis (nur der Ordnername) oder leer."""
        ordner = person["ordner"]
        if not _echt_unter(ordner, self.personen_ordner):
            return TEXT_DATEN_BLEIBEN.format(ordner=os.path.basename(os.path.normpath(ordner)))
        if os.path.isdir(ordner):
            os.makedirs(self.papierkorb, exist_ok=True)
            _verschieben(ordner, os.path.join(self.papierkorb, f"{time.strftime(KORB_ZEIT)}_{person['kennung']}"))
        return ""

    def papierkorb_liste(self) -> list:
        """Einträge im Papierkorb: Name, Datum (JJJJ-MM-TTTHH:MM) und Größe in Bytes, nach Namen sortiert."""
        if not os.path.isdir(self.papierkorb):
            return []
        liste = []
        for name in sorted(os.listdir(self.papierkorb)):
            treffer = KORB_NAME.fullmatch(name)
            pfad = os.path.join(self.papierkorb, name)
            if treffer and os.path.isdir(pfad):
                liste.append({"name": name, "datum": f"{treffer[1]}T{treffer[2]}:{treffer[3]}", "groesse": _groesse(pfad)})
        return liste

    def _korb_pfad(self, name) -> str:
        """Pfad eines Eintrags im Papierkorb; der Name muss genau dem Muster entsprechen (kein .., kein Pfad), sonst Ungueltig."""
        if not isinstance(name, str) or not KORB_NAME.fullmatch(name) or not os.path.isdir(os.path.join(self.papierkorb, name)):
            raise Ungueltig(TEXT_KORB)
        return os.path.join(self.papierkorb, name)

    def korb_leeren(self, name, von=None) -> None:
        """Löscht einen Eintrag im Papierkorb endgültig (unter liste_lock: nie gleichzeitig mit Löschen oder Wiederherstellen)."""
        with self.liste_lock:
            self._admin_pruefen(von)
            shutil.rmtree(self._korb_pfad(name))

    def korb_zurueck(self, name, benutzer, von=None) -> str:
        """Stellt einen Eintrag als neue Person wieder her (neue ID, Passwort beim ersten Anmelden mit Einmal-Code); ihr Dienst startet sofort.
        Der Eintrag wird beim Verschieben unter liste_lock noch einmal geprüft: Leert ihn ein anderer Admin dazwischen, Ungueltig statt Fehler 500.
        -> der Einmal-Code für den Admin."""
        with self.liste_lock:
            self._admin_pruefen(von)
            self._korb_pfad(name)
        code, einmal_hash = einmal_code()
        self._neue_person(benutzer, None, lambda ordner: _verschieben(self._korb_pfad(name), ordner), von=von, einmal_hash=einmal_hash)
        return code

    def sperren(self, kennung: str, gesperrt: bool, von=None) -> None:
        """Sperrt (Dienst und Sitzungen enden) oder entsperrt (alte Sitzungen enden, Dienst startet) eine Person; den letzten nicht gesperrten Admin nie."""
        with self.liste_lock:
            self._admin_pruefen(von)
            person = sperre_setzen(self.liste, kennung, gesperrt)
            if gesperrt:                                        # unter liste_lock: Dienst folgt der Liste in derselben Reihenfolge
                self.dienst_stoppen(kennung)
            else:
                self.sitzungen_beenden(kennung)                 # Sitzungen von vor der Sperre gelten nicht wieder
                self.dienst_starten(person)

    def passwort_zuruecksetzen(self, kennung: str, von=None) -> str:
        """Die Person legt beim nächsten Anmelden mit dem Einmal-Code ein neues Passwort fest; ihre Sitzungen enden. -> der Code für den Admin."""
        code, einmal_hash = einmal_code()
        with self.liste_lock:
            self._admin_pruefen(von)
            passwort_oeffnen(self.liste, kennung, einmal_hash)
        self.sitzungen_beenden(kennung)
        return code

    def rolle(self, kennung: str, admin: bool, von=None) -> None:
        """Admin-Recht geben oder nehmen (nie dem letzten nicht gesperrten Admin)."""
        with self.liste_lock:
            self._admin_pruefen(von)
            rolle_setzen(self.liste, kennung, admin)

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

    def person_aktuell(self, kennung: str):
        """Die Person aus der aktuellen Liste, wenn ihr Dienst läuft, sonst None."""
        if kennung not in self._laufend():
            return None
        return next((dict(p) for p in self.liste_gelesen()["personen"] if p["kennung"] == kennung), None)

    def anmeldbar(self) -> list:
        """Personen, die sich anmelden können (ihr Dienst läuft, Eintrag noch vorhanden), in der Reihenfolge der Liste."""
        laufend = self._laufend()
        return [dict(p) for p in self.liste_gelesen()["personen"] if p["kennung"] in laufend]

    def liste_gelesen(self) -> dict:
        """Die Personenliste für die Lesewege jeder Anfrage (Sitzung, Gerät, Anmeldeseite): neu geparst nur, wenn sich ihr Stand (Inode, Zeit,
        Größe) geändert hat, auch durch Befehle. Der Inode gehört dazu, weil liste_schreiben jedes Mal eine neue Datei einsetzt: Ein neues Salz
        hat dieselbe Länge, und eine veraltete Liste ließe alte Sitzungen weiter gelten. Nur lesen, nie ändern (Schreiber lesen selbst frisch)."""
        try:
            st = os.stat(self.liste)
        except OSError:
            return liste_lesen(self.liste)
        stand = (st.st_ino, st.st_mtime_ns, st.st_size)
        with self.liste_merker_lock:
            if self.liste_merker[0] != stand:                    # nach stat gelesen: höchstens neuer als der Stand, dann liest der nächste Aufruf erneut
                self.liste_merker = (stand, liste_lesen(self.liste))
            return self.liste_merker[1]

    def bekannt_merken(self, kennung: str, adresse: str) -> None:
        """Merkt sich nach einer Anmeldung: Von dieser Adresse kam die Person (nur im Speicher). Abgelaufene fallen weg; ist die Liste
        dann noch voll, bleibt die neuere Hälfte."""
        jetzt = time.monotonic()
        with self.lock:
            if len(self.bekannt) >= BEKANNT_MAX:
                frisch = sorted((t, k) for k, t in self.bekannt.items() if jetzt - t <= BEKANNT_DAUER)
                self.bekannt = {k: t for t, k in frisch[-(BEKANNT_MAX // 2):]}
            self.bekannt[(kennung, adresse)] = jetzt

    def ist_bekannt(self, kennung: str, adresse: str) -> bool:
        """Hat sich die Person in den letzten BEKANNT_DAUER von dieser Adresse angemeldet?"""
        zeit = self.bekannt.get((kennung, adresse))
        return zeit is not None and time.monotonic() - zeit <= BEKANNT_DAUER

    def sitzung_neu(self, person: dict, sicher: bool = False) -> str:
        """Neue Sitzung für die Person; gilt, bis sie abläuft, die Person abmeldet oder ein neues Passwort bekommt.
        Je Person höchstens SITZUNGEN_JE_PERSON: die älteste dieser Person fällt weg, nie die einer anderen.
        sicher: über HTTPS ausgestellt, dann mit SITZUNG_VORSATZ (gilt nur als SITZUNG_COOKIE_SICHER, siehe Handler._sitzung).
        Scheitert das Schreiben (OSError), geht der Fehler hoch und der Speicher bleibt wie die Datei."""
        wert = (SITZUNG_VORSATZ if sicher else "") + secrets.token_urlsafe(32)
        jetzt = time.time()
        with self.lock:
            neu = {k: s for k, s in self.sitzungen.items() if s[2] > jetzt}
            eigene = sorted((k for k, s in neu.items() if s[0] == person["kennung"]), key=lambda k: neu[k][3])
            for k in eigene[:max(0, len(eigene) - SITZUNGEN_JE_PERSON + 1)]:
                neu.pop(k)
            neu[schluessel_hash(wert)] = (person["kennung"], person["salz"], jetzt + SITZUNG_DAUER, jetzt)
            self._sitzungen_ersetzen(neu)
        return wert

    def sitzung_person(self, wert: str):
        """Die Person zur Sitzung, oder None (unbekannt, abgelaufen, älter als SITZUNG_HOECHSTENS, Person gelöscht, gesperrt oder neues Passwort)."""
        s = self.sitzungen.get(schluessel_hash(wert)) if wert else None
        jetzt = time.time()
        if not s or s[2] <= jetzt or s[3] + SITZUNG_HOECHSTENS <= jetzt:
            return None
        person = self.person_aktuell(s[0])
        return person if person and "salz" in person and hmac.compare_digest(person["salz"], s[1]) else None

    def sitzung_verlaengern(self, wert: str) -> int:
        """Gleitende Verlängerung: Liegt die letzte über VERLAENGERN_NACH zurück, gilt die Sitzung wieder SITZUNG_DAUER ab jetzt
        (nie über SITZUNG_HOECHSTENS nach der Anmeldung) und die Datei wird geschrieben. -> neues Max-Age in Sekunden, 0 ohne Verlängerung
        (auch wenn das Schreiben scheitert; dann bleibt der alte Ablauf)."""
        jetzt, schluessel = time.time(), schluessel_hash(wert)
        with self.lock:
            s = self.sitzungen.get(schluessel)
            if not s:
                return 0
            grenze = s[3] + SITZUNG_HOECHSTENS
            if s[2] >= min(jetzt + SITZUNG_DAUER - VERLAENGERN_NACH, grenze):
                return 0
            neu = min(jetzt + SITZUNG_DAUER, grenze)
            try:
                self._sitzungen_ersetzen({**self.sitzungen, schluessel: (s[0], s[1], neu, s[3])})
            except OSError as e:                                # Datenträger voll oder gesperrt: Anfrage trotzdem bedienen, später neu versuchen
                melden_gedrosselt(LOG_SITZUNG_NICHT_GESCHRIEBEN.format(fehler=type(e).__name__))
                return 0
        return round(neu - jetzt)

    def sitzung_beenden(self, wert: str) -> None:
        """Löscht die Sitzung (auch in der Datei)."""
        schluessel = schluessel_hash(wert)
        with self.lock:
            if schluessel in self.sitzungen:
                self._sitzungen_ersetzen({k: s for k, s in self.sitzungen.items() if k != schluessel})

    def sitzungen_beenden(self, kennung: str) -> None:
        """Löscht alle Sitzungen einer Person (auch in der Datei)."""
        with self.lock:
            rest = {k: s for k, s in self.sitzungen.items() if s[0] != kennung}
            if len(rest) != len(self.sitzungen):
                self._sitzungen_ersetzen(rest)

    def _sitzungen_ersetzen(self, rest: dict) -> None:
        """Unter self.lock: erst die Datei schreiben, dann im Speicher ersetzen. Scheitert das Schreiben (OSError), gilt die Sitzung weiter,
        statt nur bis zum nächsten Neustart beendet zu sein."""
        sitzungen_schreiben(self.sitzungen_datei, rest)
        self.sitzungen = rest

    def _geraete_hashes(self) -> dict:
        """{sha256: kennung} aller gültigen Geräte-Schlüssel; neu gebaut nur, wenn sich die Liste geändert hat (liste_gelesen, auch durch Befehle)."""
        liste = self.liste_gelesen()
        with self.lock:
            if self.geraete_index[0] is not liste:
                self.geraete_index = (liste, {g["hash"]: p["kennung"] for p in liste["personen"] for g in gueltige_geraete(p)})
            return self.geraete_index[1]

    def geraet_person(self, schluessel) -> dict:
        """Die Person zum Geräte-Schlüssel, oder None. Gilt nur, wenn die Person in der aktuellen Liste steht, nicht gesperrt ist, ihr Dienst läuft
        und das Gerät mit ihrem aktuellen Salz ausgegeben wurde. Zählt nie in eine Sperre (256 Bit Zufall sind nicht zu raten)."""
        if not isinstance(schluessel, str) or not GERAET_SCHLUESSEL.fullmatch(schluessel):
            return None
        h = schluessel_hash(schluessel)
        kennung = next((k for g, k in self._geraete_hashes().items() if hmac.compare_digest(g, h)), None)
        person = self.person_aktuell(kennung) if kennung else None
        if person and not person.get("gesperrt") and any(hmac.compare_digest(g["hash"], h) for g in gueltige_geraete(person)):
            return person
        return None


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


def _verschieben(quelle: str, ziel: str) -> None:
    """Verschiebt einen Ordner. Erst umbenennen (atomar); geht das nicht (anderer Mount, EXDEV), nach <ziel>.teil kopieren, umbenennen,
    erst dann die Quelle löschen. So steht unter ziel nie ein halber Ordner. Scheitert das Kopieren, fällt <ziel>.teil weg, die Quelle bleibt (OSError)."""
    try:
        return os.replace(quelle, ziel)
    except OSError as e:
        if e.errno != errno.EXDEV:
            raise
    teil = ziel + TEIL_ENDUNG
    shutil.rmtree(teil, ignore_errors=True)
    try:
        shutil.copytree(quelle, teil, symlinks=True)
        os.replace(teil, ziel)
    except BaseException:
        shutil.rmtree(teil, ignore_errors=True)
        raise
    shutil.rmtree(quelle, ignore_errors=True)                  # die Daten stehen schon vollständig im Ziel; ein Rest der Quelle schadet nicht


def _groesse(ordner: str) -> int:
    """Summe der Dateigrößen unter dem Ordner in Bytes."""
    return sum(os.path.getsize(os.path.join(wurzel, n)) for wurzel, _, namen in os.walk(ordner) for n in namen)


def _meldung(text: str) -> str:
    """Fehlermeldung als HTML-Absatz (role=alert, id für aria-describedby), leer ohne Text."""
    return MELDUNG.substitute(text=html.escape(text)) if text else ""


def _feld_extra(fokus: bool, fehler: bool = False, hinweis: str = "") -> str:
    """Zusätze eines Eingabefelds: Fokus beim Laden; bei einem Fehler aria-invalid und Verweis auf die Meldung, damit ein Screenreader
    sie beim Fokus vorliest (role=alert allein liest er auf einer frisch geladenen Seite nicht sicher vor)."""
    beschreibung = " ".join(filter(None, (hinweis, MELDUNG_ID if fehler else "")))
    return ((" autofocus" if fokus else "") + (f' aria-describedby="{beschreibung}"' if beschreibung else "")
            + (' aria-invalid="true"' if fehler else ""))


def _passwortfelder(fokus: bool = False, fehler: bool = False) -> str:
    """Die beiden Felder für ein neues Passwort; Fokus und Fehlermarkierung am ersten."""
    return PASSWOERTER.substitute(min=PASSWORT_MIN, passwort_extra=_feld_extra(fokus or fehler, fehler))


def anmeldeformular(personen: list, gewaehlt: str = "", meldung: str = "", neu_offen: bool = True) -> str:
    """Anmeldeformular: Anzeigenamen als Auswahl (Wert ist die ID, der Benutzername steht nicht darin), danach das Passwort.
    Eine einzige Person ist vorausgewählt; nach einem Fehler bleibt die Auswahl stehen. Ohne anmeldbare Personen nur der Hinweis
    (und der Weg zum Neu anlegen, wenn offen)."""
    if not personen:
        return _meldung(meldung) + NIEMAND + (NIEMAND_NEU if neu_offen else "")
    if len(personen) == 1:
        gewaehlt = personen[0]["kennung"]
    namen = "".join(NAME.substitute(kennung=html.escape(p["kennung"]), name=html.escape(p["anzeigename"]),
                                    gewaehlt=" checked" if p["kennung"] == gewaehlt else "") for p in personen)
    return ANMELDEN.substitute(meldung=_meldung(meldung), namen=namen, passwort_extra=_feld_extra(bool(gewaehlt), bool(meldung), PASSWORT_HINWEIS_ID),
                               hinweis=html.escape(TEXT_CODE_HINWEIS), hinweis_id=PASSWORT_HINWEIS_ID, neu_link=NEU_LINK if neu_offen else "")


def festlegeformular(person: dict, meldung: str = "", code: str = "") -> str:
    """Formular „Passwort festlegen“ für eine Person, die noch keines hat, erst nach dem gültigen Einmal-Code (code, geht verdeckt mit);
    mit Weg zurück zur Auswahl. Fokus am ersten Passwortfeld, bei einer Meldung dort markiert."""
    return FESTLEGEN.substitute(meldung=_meldung(meldung), name=html.escape(person["anzeigename"]), kennung=html.escape(person["kennung"]),
                                code=html.escape(code), passwoerter=_passwortfelder(fokus=True, fehler=bool(meldung)))


def neuformular(meldung: str = "", benutzer: str = "", anzeige: str = "", erste: bool = False) -> str:
    """Formular „Neu anlegen“; Benutzername und Anzeigename bleiben bei Fehlern stehen, Passwörter nie. Fokus und Markierung am Feld mit dem Fehler.
    erste: noch niemand angelegt, Hinweis, dass diese Person Admin wird, und kein Weg zurück (die Anmeldeseite führte wieder hierher)."""
    feld = FEHLER_FELD.get(meldung, "benutzer")
    return NEU.substitute(erste=ERSTE if erste else "", zurueck="" if erste else ZURUECK, meldung=_meldung(meldung), benutzer=html.escape(benutzer), anzeige=html.escape(anzeige), max=BENUTZER_MAX,
                          hinweis=html.escape(TEXT_BENUTZER), hinweis_id=BENUTZER_HINWEIS_ID,
                          benutzer_extra=_feld_extra(feld == "benutzer", bool(meldung) and feld == "benutzer", BENUTZER_HINWEIS_ID),
                          anzeige_extra=_feld_extra(feld == "anzeige", feld == "anzeige"),
                          passwoerter=_passwortfelder(feld == "passwort", feld == "passwort"))


def _anschluss_frei(port: int) -> bool:
    """Ließe sich 127.0.0.1:port jetzt so binden, wie der Dienst es tut? Nur eine Probe: Ob der Dienst ihn bekommt, zeigt erst seine Startzeile."""
    with socket.socket() as s:
        if ANSCHLUSS_WIEDERVERWENDEN:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


def _freier_anschluss() -> int:
    """Ein Anschluss auf 127.0.0.1, den das System gerade frei vergibt (Port 0). Nicht der erste freie ab ERSTER_PORT: Den wählten mehrere
    Anmeldedienste auf einem Rechner gleichzeitig, solange keiner der neuen Dienste ihn gebunden hat."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _ausgabe_weiterreichen(prozess) -> None:
    """Reicht die Ausgabe des Dienstes ins eigene Protokoll weiter und setzt prozess.gebunden bei seiner Startzeile (START_ZEILE).
    Nur diese Zeile aus der eigenen Pipe zeigt sicher, dass der Anschluss ihm gehört: Ein anderer Prozess dort kann sie nicht schreiben."""
    with prozess.stdout:
        for zeile in prozess.stdout:
            if START_ZEILE.match(zeile):
                prozess.gebunden.set()
            with contextlib.suppress(OSError, ValueError):       # klemmt das eigene Protokoll, weiterlesen: sonst hinge der Dienst an der vollen Pipe
                print(zeile.decode("utf-8", "replace"), end="", flush=True)


MELDUNG_FRIST = 60.0                                       # wie protokoll.MELDUNG_FRIST der App: dieselbe Meldung höchstens einmal je Frist
_GEMELDET = {}                                             # Meldung -> Zeit der letzten Ausgabe
_GEMELDET_SCHLOSS = threading.Lock()


def melden_gedrosselt(text: str, jetzt: float = None) -> None:
    """Schreibt text ins Protokoll, wenn dieselbe Meldung in den letzten MELDUNG_FRIST Sekunden nicht kam: Ungültige Anfragen kann jeder
    beliebig oft schicken, das Log liefe sonst voll. jetzt: Uhr für Tests (sonst time.monotonic())."""
    jetzt = time.monotonic() if jetzt is None else jetzt
    with _GEMELDET_SCHLOSS:
        if jetzt - _GEMELDET.get(text, -MELDUNG_FRIST) < MELDUNG_FRIST:
            return
        _GEMELDET[text] = jetzt
    print(text, flush=True)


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
    Container selbst: Gegenstelle Loopback, nicht weitergeleitet und PFOERTNER_PROXY eingetragen. Ohne ihn kommt ein Proxy auf demselben
    Gerät (Host-Netz, ohne Docker) ebenfalls über Loopback und ist nicht sicher zu erkennen, dann lieber kurz.
    Eingaben: Adresse der Gegenstelle, ob die Anfrage über einen Proxy kam, Person der Sitzung (oder None), ob PFOERTNER_PROXY gesetzt ist. Keine Fehler."""
    if _aktiver_admin(person):
        return True
    try:
        return proxy_eingetragen and not weitergeleitet and ipaddress.ip_address(gegenstelle).is_loopback
    except ValueError:
        return False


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


class Handler(BaseHTTPRequestHandler):
    """Anmeldung, Neu anlegen, Abmeldung, /health und die Weiterleitung an den Dienst der angemeldeten Person."""
    pf: Anmeldedienst = None
    server_version = "Zeiterfassung"
    sys_version = ""
    timeout = SOCKET_ZEIT
    _verlaengert = (0, "")                                      # (neues Max-Age, ID), wenn diese Anfrage die Sitzung verlängert hat
    kopf_ende = None                                            # Frist (monotonic) für Anfragezeile und Kopf; None, sobald der Kopf da ist

    def setup(self):
        """Wie üblich, aber gelesen wird über _FristLeser: Anfragezeile und Kopf müssen binnen KOPF_ZEIT da sein. Sonst hielten Gegenstellen,
        die alle SOCKET_ZEIT ein Byte schicken, die MAX_VERBINDUNGEN Plätze beliebig lange (die Zeit je Schritt allein reicht nicht)."""
        super().setup()
        self.kopf_ende = time.monotonic() + KOPF_ZEIT
        self.rfile = io.BufferedReader(_FristLeser(self))

    def parse_request(self):
        """Wie üblich; danach gilt für den Körper die eigene Frist (_stuecke) statt der für den Kopf."""
        ok = super().parse_request()
        self.kopf_ende = None
        self.connection.settimeout(self.timeout)
        return ok

    def log_message(self, fmt, *args):
        """Schreibt kein Zugriffsprotokoll."""

    def end_headers(self):
        """Wie üblich; unter HTTPS trägt jede Antwort (eigene, weitergeleitete, Fehler) HSTS gegen SSL-Stripping beim ersten Aufruf über http."""
        if getattr(self, "headers", None) is not None and self._https():
            self.send_header("Strict-Transport-Security", HSTS)
        super().end_headers()

    def send_error(self, code, message=None, explain=None):
        """Fehler, die http.server selbst meldet (fremde Methode, kaputte Anfragezeile, zu lange Zeile, zu viele Kopfzeilen): wie die App kurzes
        JSON mit den Schutz-Kopfzeilen, statt der englischen HTML-Seite der Standardbibliothek, die auch die Methode zurückschreibt."""
        self.close_connection = True
        try:
            self._json(code, {"fehler": TEXT_UNGUELTIG}, {"Connection": "close"})
        except OSError:                                        # Gegenstelle ist schon weg
            return
        self._ungelesenes_verwerfen()                          # Rest einer zu langen Zeile: sonst RST statt Antwort

    def do_GET(self):
        """GET."""
        self._bearbeiten()

    do_HEAD = do_POST = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = do_GET

    def _bearbeiten(self):
        """Gemeinsamer Rahmen: Fehler als JSON im Format der App (_ablehnen), abgebrochene Verbindungen still, auch beim Senden des Fehlers."""
        self.close_connection, self._koerper = True, None
        try:
            try:
                if not self.path.startswith("/"):
                    raise Eingabefehler(TEXT_UNGUELTIG)
                self._ablauf()
            except Eingabefehler as e:
                self._ablehnen(e)
        except (ConnectionError, TimeoutError):
            pass
        except (ValueError, RecursionError, http.client.InvalidURL) as e:   # http.client lehnt den Pfad ab, zu tief verschachteltes JSON …
            melden_gedrosselt(f"Anmeldedienst: ungültige Anfrage ({type(e).__name__})")
            self._json(400, {"fehler": TEXT_UNGUELTIG})
        except Exception as e:                                 # nie interne Details an den Browser, im Log nur der Typ
            melden_gedrosselt(f"Anmeldedienst: Fehler ({type(e).__name__})")
            self._json(500, {"fehler": TEXT_INTERN})

    def _ablehnen(self, e: Eingabefehler) -> None:
        """Sendet den Fehler als JSON. Ist der Körper noch ungelesen, mit Connection: close und danach _ungelesenes_verwerfen: sonst sähe der
        Client statt der Antwort oft einen Verbindungsabbruch."""
        if self._koerper is not None:
            return self._json(e.status, {"fehler": str(e)}, e.kopf)
        self._json(e.status, {"fehler": str(e)}, {**(e.kopf or {}), "Connection": "close"})
        self._ungelesenes_verwerfen()

    def _ablauf(self):
        """Person bestimmen (Sitzung; ohne sie ein Geräte-Schlüssel, aber nur auf den Wegen der Ablage), dann den Körper lesen und die Person
        erneut prüfen. Geräte gehen nur an die Ablage ihres Dienstes, alles andere an _verteilen. Die Person steht vor der Längenprüfung fest:
        nur mit gültiger Sitzung oder gültigem Schlüssel gilt MAX_BODY (Sync-Dateien sind größer als OHNE_SITZUNG_MAX)."""
        self._verlaengert = (0, "")                             # gilt nur für diese Anfrage, auch wenn die Verbindung je offen bliebe
        person = self.pf.sitzung_person(self._sitzung())
        geraet = not person and self._bearer() is not None and self._ablage_weg()     # eine gültige Sitzung gewinnt, der Schlüssel zählt dann nicht
        if geraet:
            person = self.pf.geraet_person(self._bearer())
        laenge = self._laenge(MAX_BODY if person else OHNE_SITZUNG_MAX)
        gross = laenge > OHNE_SITZUNG_MAX
        if gross and not self.pf.gross.acquire(timeout=GROSS_WARTEN):
            self._verwerfen(laenge)
            raise Eingabefehler(TEXT_BESCHAEFTIGT, 503)
        try:
            # wie die App: erst den ganzen Körper abholen, dann prüfen (ungelesene Daten beim Schließen ergeben beim Client einen Abbruch statt der Antwort)
            self._koerper = self._lesen(laenge)
            if person:                                          # das Lesen kann dauern: Sperre, Löschen oder Entzug der Rechte gelten auch für diese Anfrage
                person = self.pf.geraet_person(self._bearer()) if geraet else self.pf.sitzung_person(self._sitzung())
            if geraet:
                return self._geraet_weiterleiten(person)
            if not person and self._bearer() is not None:      # ein Geräte-Schlüssel öffnet nichts außer der Ablage, auch keine Anmeldeseite
                raise Eingabefehler(TEXT_KEINE_SITZUNG, 401)
            if person:
                self._verlaengert = (self.pf.sitzung_verlaengern(self._sitzung()), person["kennung"])
            self._verteilen(person)
        finally:
            if gross:
                self.pf.gross.release()

    def _host_pruefen(self) -> None:
        """Gegen DNS-Rebinding, wie der Dienst der App: Mit HO_HOSTS gilt nur die Liste, ohne Liste nur IP-Adressen und localhost. Sonst 421."""
        host = (self.headers.get("Host") or "").strip().lower()
        if not (host in self.pf.hosts if self.pf.hosts else ip_oder_localhost(host)):
            raise Eingabefehler(TEXT_HOST, 421)

    def _bearer(self):
        """Der Geräte-Schlüssel aus „Authorization: Bearer …“; None ohne Authorization, "" bei anderer Form oder mehreren Zeilen."""
        werte = self.headers.get_all("Authorization") or []
        if not werte:
            return None
        return werte[0][len(BEARER):] if len(werte) == 1 and werte[0].startswith(BEARER) else ""

    def _ablage_weg(self) -> bool:
        """Gilt ein Geräte-Schlüssel hier? Nur GET /api/ablage sowie GET, PUT und DELETE /api/ablage/<Sync-Datei>, Pfad roh und genau.
        DELETE (seit 22.11.2026, Gerät entfernen) ist nicht stärker als ein PUT, der die Datei überschreibt: Die App prüft beide gleich (Name,
        Schreib-Nachweis, nie ihre eigene Datei)."""
        pfad = self.path.split("?")[0]
        return bool((self.command == "GET" and pfad == ABLAGE_LISTE) or (self.command in ("GET", "PUT", "DELETE") and ABLAGE_DATEI.fullmatch(pfad)))

    def _geraet_weiterleiten(self, person) -> None:
        """Anfrage eines Geräts: Host prüfen, ungültiger Schlüssel 401 (Kopf geraet-ungueltig, nie eine Sperre), sonst an den Dienst der Person
        ohne Authorization und Cookies und ohne Personen-Köpfe."""
        self._host_pruefen()
        if not person:
            raise Eingabefehler(TEXT_GERAET_UNGUELTIG, 401, dienst_koepfe(KOPF_GERAET_UNGUELTIG))
        self._weiterleiten(person, geraet=True)

    def _verteilen(self, person):
        """Host prüfen, eigene Seiten bedienen, sonst mit Sitzung weiterleiten bzw. ohne Sitzung abweisen."""
        self._host_pruefen()
        pfad, m = self.path.split("?")[0], self.command
        pfad = WEGE_NEU.get(pfad, pfad)
        eigen = {("GET", "/health"): self._health, ("GET", "/pfoertner.css"): self._css, ("GET", "/anmelden"): self._anmeldeseite,
                 ("POST", "/anmelden"): self._anmelden, ("GET", "/abmelden"): self._abmeldeseite, ("POST", "/abmelden"): self._abmelden,
                 ("GET", "/neu"): self._neuseite, ("POST", "/neu"): self._neu, ("POST", "/pfoertner/name"): self._name_aendern,
                 ("POST", "/pfoertner/benutzer"): self._benutzer_aendern, ("GET", "/pfoertner/personen"): self._admin_liste,
                 ("POST", "/pfoertner/selbst-loeschen"): self._selbst_loeschen, ("POST", "/pfoertner/geraet"): self._geraet_anmelden,
                 ("GET", "/pfoertner/geraete"): self._geraete_liste, ("POST", "/pfoertner/geraet-entfernen"): self._geraet_entfernen}
        if (m, pfad) in eigen:
            return eigen[(m, pfad)](person)
        if m == "POST" and pfad in ADMIN_AKTIONEN:
            return self._admin(person, ADMIN_AKTIONEN[pfad])
        if person:
            return self._weiterleiten(person, mit_person=True)
        if m == "GET" and pfad == "/":
            return self._anmeldeseite(None)
        if m in ("GET", "HEAD") and not pfad.startswith("/api/"):
            return self._umleiten("/anmelden")
        raise Eingabefehler(TEXT_KEINE_SITZUNG, 401)

    # --- Bausteine der Antwort ---

    def _antwort(self, status: int, daten: bytes, typ: str, kopf: dict = None) -> None:
        """Sendet eine eigene Antwort mit den Schutz-Kopfzeilen; jede 401 trägt beide Köpfe des Dienstes (Vorgabe „anmeldung“),
        eine verlängerte Sitzung ihr Cookie (außer die Antwort setzt selbst Cookies)."""
        kopf = {**(dienst_koepfe(KOPF_ANMELDUNG) if status == 401 else {}), **(kopf or {})}
        if "Set-Cookie" not in kopf:
            kopf.update(self._verlaengerung())
        self.send_response(status)
        self.send_header("Content-Type", typ)
        self.send_header("Content-Length", str(len(daten)))
        for k, v in {**SCHUTZ_KOPF, **kopf}.items():
            for w in v if isinstance(v, list) else [v]:          # Set-Cookie kann mehrfach vorkommen
                self.send_header(k, w)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(daten)

    def _json(self, status: int, daten: dict, kopf: dict = None) -> None:
        """JSON-Antwort im Format der App ({"fehler": …})."""
        self._antwort(status, json.dumps(daten, ensure_ascii=False).encode(), "application/json; charset=utf-8", kopf)

    def _seite(self, status: int, titel: str, inhalt: str, kopf: dict = None) -> None:
        """HTML-Seite mit strenger CSP."""
        text = SEITE.substitute(titel=html.escape(titel), inhalt=inhalt).encode()
        self._antwort(status, text, "text/html; charset=utf-8", {"Content-Security-Policy": CSP, **(kopf or {})})

    def _umleiten(self, ziel: str, kopf: dict = None) -> None:
        """303 auf eine eigene Adresse."""
        self._antwort(303, b"", "text/plain; charset=utf-8", {"Location": ziel, **(kopf or {})})

    def _antwort_fuer(self, formular: bool, status: int, text: str, titel: str, inhalt: str) -> None:
        """Abgelehnte Eingabe: als Formular die Seite mit Meldung (inhalt), sonst JSON {"fehler": text}."""
        if formular:
            return self._seite(status, titel, inhalt)
        self._json(status, {"fehler": text})

    def _sitzung(self) -> str:
        """Wert des Sitzungs-Cookies aus der Anfrage (leer ohne). Über http wie bisher SITZUNG_COOKIE. Unter HTTPS zuerst SITZUNG_COOKIE_SICHER,
        sonst SITZUNG_COOKIE nur ohne SITZUNG_VORSATZ: Eine unter HTTPS ausgestellte Sitzung kann ein Nachbar-Host so nie als altes Cookie
        unterschieben (Cookie-Tossing), ältere Sitzungen gelten bis zu ihrem Ablauf weiter."""
        if not self._https():
            return self._cookie(SITZUNG_COOKIE)
        alt = self._cookie(SITZUNG_COOKIE)
        return self._cookie(SITZUNG_COOKIE_SICHER) or ("" if alt.startswith(SITZUNG_VORSATZ) else alt)

    def _cookie(self, gesucht: str) -> str:
        """Wert des Cookies „gesucht“ aus der Anfrage (leer ohne)."""
        for c in (self.headers.get("Cookie") or "").split(";"):
            name, _, wert = c.strip().partition("=")
            if name == gesucht:
                return wert
        return ""

    def _https(self) -> bool:
        """Kam die Anfrage über HTTPS (Einstellung oder X-Forwarded-Proto des eingetragenen Proxys; von anderen kann ihn jeder fälschen)?"""
        return self.pf.sicher or (self._vom_proxy() and (self.headers.get("X-Forwarded-Proto") or "").split(",")[0].strip().lower() == "https")

    def _vom_proxy(self) -> bool:
        """Kommt die Anfrage vom eingetragenen Proxy (PFOERTNER_PROXY)? Nur dann gelten seine Weiterleitungs-Köpfe."""
        return bool(self.pf.proxy) and self.client_address[0] == self.pf.proxy

    def _bekannt_keks(self, person: dict) -> str:
        """Set-Cookie-Zeile mit der Marke „bekannter Browser“ (HttpOnly, Secure, gilt BEKANNT_MARKE_DAUER); nur für Anfragen über HTTPS."""
        marke = bekannt_marke(person, int(time.time()) + BEKANNT_MARKE_DAUER)
        return f"{BEKANNT_COOKIE}={marke}; Path=/; SameSite=Strict; Max-Age={BEKANNT_MARKE_DAUER}; HttpOnly; Secure"

    def _cookies(self, sitzung: str, kennung: str, dauer: int) -> dict:
        """Set-Cookie für die Sitzung (HttpOnly) und für die ID (für die App lesbar, kein Geheimnis); dauer 0 löscht beide.
        Unter HTTPS heißt die Sitzung SITZUNG_COOKIE_SICHER, und ein altes SITZUNG_COOKIE fällt weg (sonst gälte es nach dem Abmelden weiter)."""
        if not self._https():
            rest = f"; Path=/; SameSite=Strict; Max-Age={dauer}"
            return {"Set-Cookie": [f"{SITZUNG_COOKIE}={sitzung}{rest}; HttpOnly", f"{PERSON_COOKIE}={kennung}{rest}"]}
        rest = f"; Path=/; SameSite=Strict; Max-Age={dauer}; Secure"
        return {"Set-Cookie": [f"{SITZUNG_COOKIE_SICHER}={sitzung}{rest}; HttpOnly", f"{PERSON_COOKIE}={kennung}{rest}",
                               f"{SITZUNG_COOKIE}=; Path=/; SameSite=Strict; Max-Age=0; Secure; HttpOnly"]}

    def _verlaengerung(self) -> dict:
        """Set-Cookie mit neuem Max-Age, wenn diese Anfrage die Sitzung verlängert hat, sonst leer."""
        dauer, kennung = self._verlaengert
        return self._cookies(self._sitzung(), kennung, dauer) if dauer else {}

    def _ist_json(self) -> bool:
        """Schickt die Anfrage JSON (fetch der App) statt eines Formulars?"""
        return (self.headers.get("Content-Type") or "").split(";")[0].strip().lower() == "application/json"

    def _laenge(self, grenze: int) -> int:
        """Die angekündigte Länge des Körpers: kein Transfer-Encoding, genau eine Content-Length aus Ziffern, höchstens grenze. Sonst Eingabefehler."""
        if self.headers.get("Transfer-Encoding"):
            raise Eingabefehler(TEXT_UNGUELTIG)
        laengen = self.headers.get_all("Content-Length") or ["0"]
        laenge = laengen[0].strip(" \t")
        if len(laengen) > 1 or not re.fullmatch(r"[0-9]{1,9}", laenge):
            raise Eingabefehler(TEXT_UNGUELTIG)
        if int(laenge) > grenze:
            raise Eingabefehler(TEXT_ZU_GROSS, 413)
        return int(laenge)

    def _lesen(self, laenge: int) -> bytes:
        """Liest genau laenge Bytes; bricht die Gegenstelle vorher ab, ConnectionError; dauert es zu lange, TimeoutError."""
        return b"".join(self._stuecke(laenge))

    def _verwerfen(self, laenge: int) -> None:
        """Liest einen Körper stückweise und wirft ihn weg (sonst bricht die Antwort beim Client ab), ohne ihn im Speicher zu halten."""
        for _ in self._stuecke(laenge):
            pass

    def _ungelesenes_verwerfen(self) -> None:
        """Nach einer Ablehnung vor dem Lesen des Körpers (wie in app/server.py): Liegt der Körper noch ungelesen im Empfangspuffer, schickt das
        System beim Schließen ein RST, und die Gegenseite verliert die schon gesendete Antwort. Deshalb erst die Senderichtung schließen, dann
        höchstens NACHLESEN_HOECHSTENS Bytes in NACHLESEN_FRIST abholen und verwerfen, stückweise: kein Speicher, kein Platz länger als die Frist."""
        ende, gelesen = time.monotonic() + NACHLESEN_FRIST, 0
        try:
            self.connection.shutdown(socket.SHUT_WR)
            while gelesen < NACHLESEN_HOECHSTENS and (rest := ende - time.monotonic()) > 0:
                self.connection.settimeout(rest)
                stueck = self.connection.recv(min(STUECK, NACHLESEN_HOECHSTENS - gelesen))
                if not stueck:
                    break
                gelesen += len(stueck)
        except OSError:                                         # Gegenseite schon weg oder Frist um: nichts mehr zu retten
            pass

    def _stuecke(self, laenge: int):
        """Liefert den Körper Stück für Stück, insgesamt höchstens KOERPER_ZEIT (über OHNE_SITZUNG_MAX: KOERPER_ZEIT_GROSS), sonst TimeoutError.
        SOCKET_ZEIT gilt nur je Schritt: Wer Byte für Byte tröpfeln lässt, hielte sonst Platz und Thread beliebig lange. Vorzeitiges Ende: ConnectionError."""
        ende = time.monotonic() + (KOERPER_ZEIT_GROSS if laenge > OHNE_SITZUNG_MAX else KOERPER_ZEIT)
        try:
            while laenge > 0:
                rest = ende - time.monotonic()
                if rest <= 0:
                    raise TimeoutError("Anfrage zu langsam")
                self.connection.settimeout(rest)
                stueck = self.rfile.read1(min(laenge, STUECK))
                if not stueck:
                    raise ConnectionError("Anfrage unvollständig")
                laenge -= len(stueck)
                yield stueck
        finally:
            self.connection.settimeout(self.timeout)

    def _felder(self) -> dict:
        """Felder aus Formular oder JSON; alle Werte müssen Text sein, sonst 400."""
        try:
            if self._ist_json():
                d = json.loads(self._koerper or b"{}")
            else:
                d = {k: v[0] for k, v in urllib.parse.parse_qs(self._koerper.decode("utf-8"), keep_blank_values=True,
                                                               max_num_fields=FORMULAR_FELDER).items()}
        except (ValueError, UnicodeDecodeError, RecursionError):
            raise Eingabefehler(TEXT_UNGUELTIG)
        if not isinstance(d, dict) or not all(isinstance(w, str) for w in d.values()):
            raise Eingabefehler(TEXT_UNGUELTIG)
        return d

    def _herkunft_pruefen(self) -> None:
        """Wie die App (_herkunft_pruefen), aber ohne JSON-Pflicht, weil die Seiten Formulare schicken. Origin „null“ ist fremd."""
        sfs = (self.headers.get("Sec-Fetch-Site") or "").lower()
        if sfs:
            if sfs not in ("same-origin", "none"):
                raise Eingabefehler(TEXT_FREMD, 403)
            return
        herkunft = self.headers.get("Origin")
        if herkunft is not None:
            host = herkunft.split("://", 1)[-1].lower()
            eigene = {(self.headers.get(k) or "").split(",")[0].strip().lower() for k in ("Host", "X-Forwarded-Host")} - {""}
            if host not in eigene:
                raise Eingabefehler(TEXT_FREMD, 403)

    def _adresse(self) -> str:
        """Schlüssel der Gegenstelle für die Sperren. Kommt die Anfrage vom eingetragenen Proxy (PFOERTNER_PROXY), gilt der letzte Eintrag
        von X-Forwarded-For über alle Kopfzeilen (den setzt der eigene Proxy, frühere kann jeder fälschen, auch als eigene Zeile); sonst die Gegenstelle selbst."""
        gegenstelle = self.client_address[0]
        weiter = ",".join(self.headers.get_all("X-Forwarded-For") or []).split(",")[-1].strip()
        if weiter and not self.pf.proxy:
            self._proxy_hinweis()
        return "@" + adresse_kuerzen(weiter if self._vom_proxy() and weiter else gegenstelle)

    def _proxy_hinweis(self) -> None:
        """Einmal je Lauf ins Protokoll: Anfragen tragen X-Forwarded-For, PFOERTNER_PROXY ist aber leer (Sperren zählen dann für alle zusammen)."""
        if not self.pf.proxy_gemeldet:
            self.pf.proxy_gemeldet = True
            print(TEXT_PROXY_FEHLT, flush=True)

    def _versuch_schluessel(self, kennung: str) -> str:
        """Sperrschlüssel für Anmeldeversuche: Person und Adresse zusammen. So sperren Fremde mit falschen Passwörtern nur sich selbst aus,
        nicht die Person an ihren eigenen Geräten; sperre_adresse begrenzt weiter alle Versuche einer Adresse."""
        return kennung + self._adresse()

    def _einloggen(self, person: dict, formular: bool) -> None:
        """Neue Sitzung und Cookies; Formular weiter zur App, JSON {"ok": true}."""
        self._erfolg(person["kennung"])
        kopf = self._cookies(self.pf.sitzung_neu(person, self._https()), person["kennung"], SITZUNG_DAUER)
        if self._https():                                       # ohne TLS ginge die langlebige Marke im Klartext übers Netz
            kopf["Set-Cookie"].append(self._bekannt_keks(person))
        if formular:
            return self._umleiten("/", kopf)
        self._json(200, {"ok": True}, kopf)

    def _erfolg(self, kennung: str) -> None:
        """Richtiges Passwort: Zähler dieser Person an dieser Adresse zurück, die Adresse gilt als bekannt. sperre_gesamt bleibt bewusst
        stehen: sonst bekäme ein Angreifer nach jeder echten Anmeldung wieder GESAMT_GRENZE Versuche."""
        self.pf.sperre_person.erfolg(self._versuch_schluessel(kennung))
        self.pf.bekannt_merken(kennung, self._adresse())

    # --- eigene Seiten ---

    def _health(self, person) -> None:
        """200, wenn alle Unterprozesse antworten, sonst 503; dazu die Version. Alter der Nachtsicherung und freien Platz (health_zusammenfassen)
        nur, wenn health_ausfuehrlich es erlaubt (aus dem Container selbst oder angemeldeter Admin)."""
        werte = self.pf.gesundheit()
        if not health_ausfuehrlich(self.client_address[0], self._weitergeleitet(), person, bool(self.pf.proxy)):
            werte = {name: werte[name] for name in HEALTH_OFFEN}
        self._json(200 if werte["ok"] else 503, werte)

    def _weitergeleitet(self) -> bool:
        """Kam die Anfrage über einen Proxy: vom eingetragenen PFOERTNER_PROXY oder mit einem Kopf aus PROXY_KOEPFE?"""
        return self._vom_proxy() or any(self.headers.get(name) is not None for name in PROXY_KOEPFE)

    def _css(self, _person) -> None:
        """Die Gestaltung der eigenen Seiten."""
        with open(CSS, "rb") as f:
            self._antwort(200, f.read(), "text/css; charset=utf-8")

    def _anmeldeseite(self, person) -> None:
        """Das Anmeldeformular; angemeldet geht es gleich zur App."""
        if person:
            return self._umleiten("/")
        if not personen_lesen(self.pf.liste):
            return self._umleiten("/neu")
        self._seite(200, "Anmelden", anmeldeformular(self.pf.anmeldbar(), neu_offen=self.pf.neu_offen()))

    def _anmelden(self, _person) -> None:
        """Prüft Herkunft, Sperre und Passwort; ein Konto ohne Passwort geht über _offen_anmelden (von außen nicht zu unterscheiden).
        Bei Erfolg neue Sitzung und weiter zur App."""
        self._herkunft_pruefen()
        formular, d = not self._ist_json(), self._felder()
        kennung = d.get("kennung", "")
        kennung = kennung if ID_MUSTER.fullmatch(kennung) else ""
        person = self.pf.person_aktuell(kennung)
        wer = person["kennung"] if person else UNBEKANNT        # unbekannte IDs füllen die Sperrliste nicht
        schluessel = self._versuch_schluessel(wer)
        if person and person.get("passwort_offen"):
            return self._offen_anmelden(person, d, formular, schluessel)
        if self._gesperrt(schluessel, wer):
            return self._abgelehnt(formular, 429, TEXT_GESPERRT, kennung)
        ok = self._passwort_versuch(person, schluessel, wer, d.get("passwort", ""))
        if ok is None:
            return self._abgelehnt(formular, 429, TEXT_GESPERRT, kennung)
        if not ok:
            return self._abgelehnt(formular, 401, TEXT_FALSCH, kennung)
        self._einloggen(person, formular)

    def _gesperrt(self, schluessel: str, wer: str) -> bool:
        """Gesperrt? Der Sperrschlüssel (siehe _versuch_schluessel; bei selbst-loeschen die ID), die Adresse, oder wer (ID bzw. Schlüssel
        für Unbekannte) über alle Adressen zusammen, solange sich die Person weder von dieser Adresse zuletzt angemeldet hat noch der Browser
        ihre Marke „bekannter Browser“ trägt (sonst sperrten Fremde sie für jede neue Adresse aus: Handy unterwegs, nach einem Neustart)."""
        adresse = self._adresse()
        return (self.pf.sperre_person.gesperrt(schluessel) or self.pf.sperre_adresse.gesperrt(adresse)
                or (self.pf.sperre_gesamt.gesperrt(wer) and not self.pf.ist_bekannt(wer, adresse) and not self._bekannter_browser(wer)))

    def _bekannter_browser(self, wer: str) -> bool:
        """Trägt die Anfrage eine gültige Marke „bekannter Browser“ der Person wer? Unbekannte (wer ohne Person) nie."""
        marke = self._cookie(BEKANNT_COOKIE)
        return bool(marke) and bekannt_marke_gueltig(self.pf.person_aktuell(wer), marke)

    def _fehlversuch(self, schluessel: str, wer: str) -> None:
        """Zählt einen Fehlversuch für den Sperrschlüssel, die Adresse und wer über alle Adressen."""
        self.pf.sperre_person.fehlversuch(schluessel)
        self.pf.sperre_adresse.fehlversuch(self._adresse())
        self.pf.sperre_gesamt.fehlversuch(wer)

    def _passwort_versuch(self, person, schluessel: str, wer: str, passwort: str):
        """Prüft das Passwort unter der Sperre -> None (gesperrt), True oder False. Sperre prüfen, rechnen und Fehlversuch zählen geschehen
        zusammen unter `rechnen`: so können gleichzeitige Versuche die Sperre nicht überholen (höchstens GLEICHZEITIG_RECHNEN - 1 zu viel)."""
        with self.pf.rechnen:
            if self._gesperrt(schluessel, wer):
                return None
            ok = passwort_pruefen(person, passwort)
            if not ok:
                self._fehlversuch(schluessel, wer)
        return ok

    def _abgelehnt(self, formular: bool, status: int, text: str, kennung: str) -> None:
        """Abgelehnte Anmeldung: Formular mit Meldung (Auswahl bleibt stehen) oder JSON-Fehler."""
        self._antwort_fuer(formular, status, text, "Anmelden", anmeldeformular(self.pf.anmeldbar(), kennung, text, self.pf.neu_offen()))

    def _offen_anmelden(self, person: dict, d: dict, formular: bool, schluessel: str) -> None:
        """Anmelden an einem Konto ohne Passwort (Entscheidung des Entwicklers 30.11.2026: der Zustand bleibt verborgen). Der Einmal-Code steht
        im Feld „passwort“ (erster Schritt) oder im Feld „code“ (Festlegen, mit „passwort2“). Passt er nicht, ist es ein falsches Passwort:
        Attrappe gegen die Rechenzeit, Fehlversuch, 429 bei Sperre, sonst 401, dieselbe Seite wie bei jedem Konto. Passt er, hält keine Sperre
        auf (96 Bit Zufall errät niemand; so verzögert kein Fremder das erste Anmelden): erst „Passwort festlegen“ (JSON 409), dann _festlegen."""
        code = d.get(CODE_FELD, "") if "passwort2" in d else d.get("passwort", "")
        passt = code_passt(person, code)
        if not passt and self._gesperrt(schluessel, person["kennung"]):     # vor `rechnen` wie beim festen Konto: gleiche Wartezeit bei Sperre
            return self._abgelehnt(formular, 429, TEXT_GESPERRT, person["kennung"])
        if not passt:
            ok = self._passwort_versuch(None, schluessel, person["kennung"], code if isinstance(code, str) else "")
            return self._abgelehnt(formular, *((429, TEXT_GESPERRT) if ok is None else (401, TEXT_FALSCH)), person["kennung"])
        if "passwort2" not in d:
            if not formular:
                raise Eingabefehler(TEXT_FESTLEGEN, 409)
            return self._seite(200, "Passwort festlegen", festlegeformular(person, code=code))
        self._festlegen(person, d, formular, code)

    def _festlegen(self, person: dict, d: dict, formular: bool, code: str) -> None:
        """Nach gültigem Einmal-Code: das zweimal eingegebene Passwort speichern und anmelden. Ungleich oder zu kurz: 400 mit dem Formular
        (Code geht wieder verdeckt mit). Ist der Code inzwischen verbraucht oder ersetzt (Prüfung auf der frisch gelesenen Liste): wie falsch, 401."""
        try:
            passwort = neues_passwort(d.get("passwort", ""), d["passwort2"])
        except Ungueltig as e:
            return self._antwort_fuer(formular, 400, str(e), "Passwort festlegen", festlegeformular(person, str(e), code))
        with self.pf.rechnen:                                    # nur der Hash; die Liste ändert passwort_eintragen danach kurz unter liste_lock
            neu = passwort_hash(passwort)
        try:
            with self.pf.liste_lock:
                person = passwort_eintragen(self.pf.liste, person["kennung"], neu, nur_offen=True, code=code)
        except Ungueltig:
            return self._abgelehnt(formular, 401, TEXT_FALSCH, person["kennung"])
        self._einloggen(person, formular)

    def _neuseite(self, person) -> None:
        """Formular „Neu anlegen“; angemeldet geht es gleich zur App."""
        if person:
            return self._umleiten("/")
        if not self.pf.neu_offen():
            return self._seite(200, "Neu anlegen", NEU_ZU)
        self._seite(200, "Neu anlegen", neuformular(erste=not personen_lesen(self.pf.liste)))

    def _neu(self, _person) -> None:
        """Neue Person von der Anmeldeseite (frei für alle, die sie erreichen): Herkunft, Ratenbegrenzung je Adresse, Regeln wie beim Befehl.
        Danach läuft ihr Dienst und sie ist angemeldet. Fehler: Formular mit Meldung (Eingaben außer Passwort bleiben) bzw. JSON {"fehler": …}."""
        self._herkunft_pruefen()
        formular, d = not self._ist_json(), self._felder()
        benutzer, anzeige = d.get("benutzer", ""), d.get("anzeige", "")
        with self.pf.anlage_lock:                                # prüfen, anlegen und zählen in einem Schritt: gleichzeitige Anfragen überholen die Grenze nicht
            if not self.pf.neu_offen():
                return self._antwort_fuer(formular, 403, TEXT_NEU_ZU, "Neu anlegen", NEU_ZU)
            if gesperrt := self._anlage_gesperrt():
                return self._antwort_fuer(formular, 429, gesperrt, "Neu anlegen", neuformular(gesperrt, benutzer, anzeige))
            try:
                passwort = neues_passwort(d.get("passwort", ""), d.get("passwort2", ""))
                neue_namen(self.pf.liste_gelesen()["personen"], benutzer, anzeige)   # billig vor dem Hash; person_anlegen prüft unter der Sperre erneut
                with self.pf.rechnen:                            # nur der Passwort-Hash, das Warten auf den Dienst danach
                    person = self.pf.person_neu(benutzer, anzeige, passwort)
            except Ungueltig as e:
                self.pf.sperre_neu_fehler.fehlversuch(self._adresse())   # jede Fehlanfrage zählt: sonst ließen sich vergebene Namen unbegrenzt raten
                text = TEXT_BENUTZER_NICHT_FREI if str(e) == TEXT_BENUTZER_DOPPELT else str(e)
                return self._antwort_fuer(formular, 400, text, "Neu anlegen", neuformular(text, benutzer, anzeige))
            self.pf.sperre_anlage.fehlversuch(self._adresse())    # zählt Anlagen (Massenanlage); Fehler zählt sperre_neu_fehler
        self.pf.bereit(person)
        self._einloggen(person, formular)

    def _anlage_gesperrt(self) -> str:
        """Ist Neu anlegen für diese Adresse gesperrt? -> Meldung (zu viele Anlagen bzw. zu viele Fehlanfragen) oder leer."""
        if self.pf.sperre_anlage.gesperrt(self._adresse()):
            return TEXT_ZU_VIELE_ANLAGEN
        return TEXT_GESPERRT if self.pf.sperre_neu_fehler.gesperrt(self._adresse()) else ""

    def _abmeldeseite(self, person) -> None:
        """Seite mit Abmelde-Knopf."""
        if not person:
            return self._umleiten("/anmelden")
        self._seite(200, "Abmelden", ABMELDEN.substitute(name=html.escape(person["anzeigename"])))

    def _json_auftrag(self, person) -> dict:
        """Gemeinsame Prüfung der JSON-Wege des Anmeldedienstes: Sitzung (sonst 401), eigene Seite (403), JSON-Kopf (415), höchstens NAME_MAX_BODY,
        ein JSON-Objekt (400). -> die Daten."""
        if not person:
            raise Eingabefehler(TEXT_KEINE_SITZUNG, 401)
        self._herkunft_pruefen()
        if not self._ist_json():
            raise Eingabefehler(TEXT_JSON, 415)
        if len(self._koerper) > NAME_MAX_BODY:
            raise Eingabefehler(TEXT_UNGUELTIG)
        try:
            daten = json.loads(self._koerper or b"{}")
        except (ValueError, RecursionError):                   # kaputtes JSON
            raise Eingabefehler(TEXT_UNGUELTIG)
        if not isinstance(daten, dict):
            raise Eingabefehler(TEXT_UNGUELTIG)
        return daten

    @staticmethod
    def _regeln(auftrag):
        """Führt auftrag() aus; verletzte Regeln werden zur Antwort: KeinAdmin 403, LetzterAdmin 409, sonst 400, jeweils mit der deutschen Meldung."""
        try:
            return auftrag()
        except KeinAdmin as e:
            raise Eingabefehler(str(e), 403)
        except LetzterAdmin as e:
            raise Eingabefehler(str(e), 409)
        except Ungueltig as e:
            raise Eingabefehler(str(e))

    def _name_aendern(self, person) -> None:
        """POST /pfoertner/name {"name": …}: eigener Anzeigename, nur mit Sitzung und von der eigenen Seite (JSON Pflicht).
        200 {"ok": true, "name": …}; 400 bei ungültigem Namen, 401 ohne Sitzung, 403 fremde Seite, 415 ohne JSON. Geht nie an den Dienst."""
        daten = self._json_auftrag(person)
        with self.pf.liste_lock:
            name = self._regeln(lambda: name_setzen(self.pf.liste, person["kennung"], daten.get("name")))
        self._json(200, {"ok": True, "name": name})

    def _benutzer_aendern(self, person) -> None:
        """POST /pfoertner/benutzer {"benutzer": …}: eigener Benutzername (Regeln wie beim Anlegen), Antworten wie bei /pfoertner/name.
        Die Sitzung bleibt (sie hängt an der ID). 200 {"ok": true, "benutzer": …}."""
        daten = self._json_auftrag(person)
        with self.pf.liste_lock:
            neu = self._regeln(lambda: benutzer_setzen(self.pf.liste, person["kennung"], daten.get("benutzer")))
        self._json(200, {"ok": True, "benutzer": neu["benutzer"]})

    def _admin_liste(self, person) -> None:
        """GET /pfoertner/personen (nur Admins, eigene Seite): {"personen": [{id, benutzer, anzeige, admin, gesperrt, passwort_offen, geraete (Anzahl)}],
        "neu_anlegen_offen": bool, "papierkorb": [{name, datum, groesse}]}. Keine Pfade, Anschlüsse oder Hashes."""
        if not person:
            raise Eingabefehler(TEXT_KEINE_SITZUNG, 401)
        self._herkunft_pruefen()
        if not _aktiver_admin(person):
            raise Eingabefehler(TEXT_KEIN_ADMIN, 403)
        personen = [{"id": p["kennung"], "benutzer": p["benutzer"], "anzeige": p["anzeigename"], "admin": bool(p.get("admin")),
                     "gesperrt": bool(p.get("gesperrt")), "passwort_offen": bool(p.get("passwort_offen")), "geraete": len(gueltige_geraete(p))}
                    for p in personen_lesen(self.pf.liste)]
        self._json(200, {"personen": personen, "neu_anlegen_offen": self.pf.neu_offen(), "papierkorb": self.pf.papierkorb_liste()})

    def _admin(self, person, aktion: str) -> None:
        """POST /pfoertner/admin/…: Sitzung, eigene Seite, JSON, Admin (sonst 401/403/415/403); dann die Aktion.
        Die Aktion prüft unter liste_lock noch einmal, ob die Person Admin ist (von). 200 {"ok": true, …}, 400 bzw. 409 (letzter Admin) {"fehler": …}.
        Ein Einmal-Code der Aktion geht im Kopf CODE_KOPF zurück, nicht im Körper. Geht nie an den Dienst."""
        daten = self._json_auftrag(person)
        if not _aktiver_admin(person):
            raise Eingabefehler(TEXT_KEIN_ADMIN, 403)
        zusatz = dict(self._regeln(lambda: getattr(self, aktion)(daten, person["kennung"])) or {})
        code = zusatz.pop(CODE_FELD, None)
        self._json(200, {"ok": True, **zusatz}, {CODE_KOPF: code} if code else None)

    @staticmethod
    def _id(daten: dict) -> str:
        """Die ID aus den Daten („id“), im gültigen Format, sonst Ungueltig."""
        kennung = daten.get("id")
        if not isinstance(kennung, str) or not ID_MUSTER.fullmatch(kennung):
            raise Ungueltig(TEXT_ID)
        return kennung

    @staticmethod
    def _schalter(daten: dict, feld: str) -> bool:
        """Ein Wahrheitswert aus den Daten (genau true oder false), sonst Ungueltig."""
        if not isinstance(daten.get(feld), bool):
            raise Ungueltig(TEXT_UNGUELTIG)
        return daten[feld]

    def _admin_loeschen(self, d: dict, von: str) -> dict:
        """{id}: Person löschen; übernommene Ordner bleiben (Hinweis mit dem Ordnernamen). von: ID des Admins."""
        hinweis = self.pf.loeschen(self._id(d), von)
        return {"hinweis": hinweis} if hinweis else {}

    def _admin_korb_leeren(self, d: dict, von: str) -> None:
        """{name}: Eintrag im Papierkorb endgültig löschen."""
        self.pf.korb_leeren(d.get("name"), von)

    def _admin_korb_zurueck(self, d: dict, von: str) -> dict:
        """{name, benutzer}: Eintrag als neue Person wiederherstellen -> Einmal-Code."""
        return {CODE_FELD: self.pf.korb_zurueck(d.get("name"), d.get("benutzer"), von)}

    def _admin_passwort(self, d: dict, von: str) -> dict:
        """{id}: Passwort beim nächsten Anmelden mit Einmal-Code neu festlegen, Sitzungen enden -> Einmal-Code."""
        return {CODE_FELD: self.pf.passwort_zuruecksetzen(self._id(d), von)}

    def _admin_sperren(self, d: dict, von: str) -> None:
        """{id, gesperrt}: sperren oder entsperren."""
        self.pf.sperren(self._id(d), self._schalter(d, "gesperrt"), von)

    def _admin_neu_anlegen(self, d: dict, von: str) -> None:
        """{offen}: Schalter „Neu anlegen“."""
        self.pf.neu_schalten(self._schalter(d, "offen"), von)

    def _admin_rolle(self, d: dict, von: str) -> None:
        """{id, admin}: Admin-Recht geben oder nehmen."""
        self.pf.rolle(self._id(d), self._schalter(d, "admin"), von)

    def _selbst_loeschen(self, person) -> None:
        """POST /pfoertner/selbst-loeschen {"passwort": …}: die eigene Person löschen (Passwort mit derselben Sperre wie beim Anmelden:
        falsch 403, gesperrt 429; letzter Admin 409). Daten wie beim Löschen durch einen Admin, danach abgemeldet. 200 {"ok": true[, "hinweis"]}."""
        daten = self._json_auftrag(person)
        ok = self._passwort_versuch(person, person["kennung"], person["kennung"],
                                    daten.get("passwort") if isinstance(daten.get("passwort"), str) else "")
        if ok is None:
            raise Eingabefehler(TEXT_GESPERRT, 429)
        if not ok:
            raise Eingabefehler(TEXT_FALSCH, 403)
        hinweis = self._regeln(lambda: self.pf.loeschen(person["kennung"]))
        self._json(200, {"ok": True, **({"hinweis": hinweis} if hinweis else {})}, self._cookies("", "", 0))

    def _geraet_anmelden(self, _person) -> None:
        """POST /pfoertner/geraet {"benutzer" (Name oder ID), "passwort", "name"}: Geräte-Schlüssel für das Synchronisieren. Herkunft wie beim Anmelden,
        JSON Pflicht (415), Gerätename 400. Dieselben Sperren wie das Anmelden (429); unbekannt, falsch oder Passwort noch offen 401
        mit gleicher Rechenzeit, jeweils als Fehlversuch für Person, Adresse und gesamt; gesperrte Person 403 (erst nach richtigem Passwort). 200 {"schluessel", "id"}; gespeichert wird nur der Hash."""
        self._herkunft_pruefen()
        if not self._ist_json():
            raise Eingabefehler(TEXT_JSON, 415)
        d = self._felder()
        name = self._regeln(lambda: geraet_name_pruefen(d.get("name")))
        benutzer = d.get("benutzer", "").strip().lower()
        person = self._person_zum_namen(benutzer)
        # Ein unbekannter Name zählt unter eigenem Schlüssel wie ein bekannter: Ein gemeinsamer Schlüssel wäre nach GRENZE Versuchen gesperrt
        # und verriete so, welche Namen es gibt. Gespeichert wird nur sein Hash.
        wer = person["kennung"] if person else UNBEKANNT + schluessel_hash(benutzer)
        schluessel = self._versuch_schluessel(wer)
        if self._gesperrt(schluessel, wer):
            raise Eingabefehler(TEXT_GESPERRT, 429)
        # Offenes Konto wie falsches Passwort (gegen die Attrappe, zählt für Person, Adresse und gesamt): sonst verriete die fehlende Sperre
        # der Person, dass das Konto noch offen ist. Ein stehen gebliebener Hash gilt dort nie.
        offen = person and person.get("passwort_offen")
        ok = self._passwort_versuch(None if offen else person, schluessel, wer, d.get("passwort", ""))
        if ok is None:
            raise Eingabefehler(TEXT_GESPERRT, 429)
        if not ok:
            raise Eingabefehler(TEXT_FALSCH, 401)
        if person.get("gesperrt"):
            raise Eingabefehler(TEXT_PERSON_GESPERRT, 403)
        try:
            with self.pf.liste_lock:
                geraet_schluessel, geraet_id = geraet_anlegen(self.pf.liste, person["kennung"], name, person["salz"])
        except PasswortGeaendert:
            raise Eingabefehler(TEXT_FALSCH, 401)
        self._erfolg(person["kennung"])
        self._json(200, {"schluessel": geraet_schluessel, "id": geraet_id})

    def _person_zum_namen(self, name: str):
        """Die Person (auch gesperrt) zur ID oder zum Benutzernamen (klein geschrieben) aus der aktuellen Liste, None ohne Treffer.
        Die ID gewinnt: Ein alter Benutzername, der wie die ID einer anderen Person aussieht, trifft nie diese Person."""
        personen = personen_lesen(self.pf.liste)
        return (next((p for p in personen if p["kennung"] == name), None)
                or next((p for p in personen if name and p["benutzer"] == name), None))

    def _geraete_liste(self, person) -> None:
        """GET /pfoertner/geraete (Sitzung, eigene Seite): {"geraete": [{"id", "name", "seit"}]} der eigenen gültigen Geräte, nie Hash oder Salz."""
        if not person:
            raise Eingabefehler(TEXT_KEINE_SITZUNG, 401)
        self._herkunft_pruefen()
        self._json(200, {"geraete": [{"id": g["id"], "name": g["name"], "seit": g["seit"]} for g in gueltige_geraete(person)]})

    def _geraet_entfernen(self, person) -> None:
        """POST /pfoertner/geraet-entfernen {"id"[, "kennung"]}: Regeln wie die übrigen JSON-Wege. Eigene Geräte immer; mit fremder „kennung“
        nur als Admin (403, unter liste_lock erneut geprüft). Unbekanntes Gerät 400. 200 {"ok": true}; der Schlüssel gilt sofort nicht mehr."""
        daten = self._json_auftrag(person)
        geraet_id, kennung = daten.get("id"), daten.get("kennung", person["kennung"])
        if not isinstance(geraet_id, str) or not GERAET_ID.fullmatch(geraet_id):
            raise Eingabefehler(TEXT_GERAET_UNBEKANNT)
        if not isinstance(kennung, str) or not ID_MUSTER.fullmatch(kennung):
            raise Eingabefehler(TEXT_ID)
        fremd = kennung != person["kennung"]
        if fremd and not _aktiver_admin(person):
            raise Eingabefehler(TEXT_KEIN_ADMIN, 403)

        def entfernen():
            """Unter liste_lock: Admin-Recht noch einmal prüfen und das Gerät entfernen."""
            with self.pf.liste_lock:
                self.pf._admin_pruefen(person["kennung"] if fremd else None)
                geraet_entfernen(self.pf.liste, kennung, geraet_id)
        self._regeln(entfernen)
        self._json(200, {"ok": True})

    def _abmelden(self, _person) -> None:
        """Beendet die Sitzung und löscht die Cookies, mit dem Feld GEMEINSAM_FELD auch die Marke „bekannter Browser“ und den Speicher der Seite.
        Formular: Umleitung zur Anmeldung; fetch mit JSON (Menü der App): {"ok": true}."""
        self._herkunft_pruefen()
        gemeinsam = self._felder().get(GEMEINSAM_FELD)
        self.pf.sitzung_beenden(self._sitzung())
        kopf = self._cookies("", "", 0)
        if gemeinsam:
            kopf["Set-Cookie"].append(f"{BEKANNT_COOKIE}=; Path=/; SameSite=Strict; Max-Age=0; HttpOnly" + ("; Secure" if self._https() else ""))
            kopf["Clear-Site-Data"] = SPEICHER_LOESCHEN   # die Seite /abmelden läuft ohne Skript: so löscht der Browser die gemerkten Seiten der App
        if self._ist_json():
            return self._json(200, {"ok": True}, kopf)
        self._umleiten("/anmelden", kopf)

    # --- Weiterleitung ---

    def _weiterleiten(self, person: dict, mit_person: bool = False, geraet: bool = False) -> None:
        """Gibt die Anfrage an den Dienst der Person weiter und die Antwort Stück für Stück zurück (Status, Kopf ohne hop-by-hop, Körper).
        mit_person: Anzeigename, Benutzername und Admin-Merker als Kopf zurück (die App zeigt dann „Abmelden“ und die Verwaltung),
        dazu das Cookie einer verlängerten Sitzung; den Admin-Merker bekommt auch der Dienst (Update-Hinweis nur für Admins). geraet: Anfrage eines Geräts, keine Cookies an den Dienst."""
        if not self.pf.dienst_laeuft(person):
            raise Eingabefehler(TEXT_NICHT_ERREICHBAR, 502)
        koerper = self._koerper
        v = http.client.HTTPConnection("127.0.0.1", person["port"], timeout=WEITER_ZEIT)
        try:
            try:
                v.putrequest(self.command, self.path, skip_host=True, skip_accept_encoding=True)
                for n, w in kopf_weitergeben(self.headers.items(), ohne_cookie=geraet):
                    v.putheader(n, w)
                if mit_person:                                  # ausdrücklich auch "0": nur so nimmt der Dienst eine entzogene Rolle zurück
                    v.putheader(ADMIN_KOPF, "1" if _aktiver_admin(person) else "0")
                if koerper or self.command in ("POST", "PUT", "PATCH", "DELETE"):
                    v.putheader("Content-Length", str(len(koerper)))
                v.endheaders(koerper or None)
                r = v.getresponse()
            except OSError:
                raise Eingabefehler(TEXT_NICHT_ERREICHBAR, 502)
            self.send_response_only(r.status, r.reason)
            self.send_header("Server", self.version_string())   # eigener Name statt dem des Dienstes (NICHT_WEITERGEBEN)
            for n, w in _ohne_hop(r.getheaders()):
                if n.lower() not in NICHT_WEITERGEBEN:
                    self.send_header(n, w)
            if mit_person:
                self.send_header(PERSON_KOPF, urllib.parse.quote(person["anzeigename"]))
                self.send_header(BENUTZER_KOPF, urllib.parse.quote(person["benutzer"]))
                if _aktiver_admin(person):
                    self.send_header(ADMIN_KOPF, "1")
                for keks in self._verlaengerung().get("Set-Cookie", []):
                    self.send_header("Set-Cookie", keks)
            self.end_headers()
            self._koerper_weitergeben(r)
        finally:
            v.close()

    def _koerper_weitergeben(self, r) -> None:
        """Reicht den Körper der Antwort Stück für Stück weiter. Bricht die App mittendrin ab (HTTPException, z. B. IncompleteRead), nur melden
        und die Verbindung schließen: Die Köpfe sind schon gesendet, eine zweite Antwort landete im Körper."""
        try:
            while self.command != "HEAD" and (stueck := r.read(STUECK)):
                self.wfile.write(stueck)
        except http.client.HTTPException as e:
            melden_gedrosselt(LOG_ANTWORT_ABGEBROCHEN.format(fehler=type(e).__name__))
            self.close_connection = True


ADMIN_AKTIONEN = {"/pfoertner/admin/loeschen": "_admin_loeschen", "/pfoertner/admin/papierkorb/leeren": "_admin_korb_leeren",
                  "/pfoertner/admin/papierkorb/zurueck": "_admin_korb_zurueck", "/pfoertner/admin/passwort-zuruecksetzen": "_admin_passwort",
                  "/pfoertner/admin/sperren": "_admin_sperren", "/pfoertner/admin/neu-anlegen": "_admin_neu_anlegen", "/pfoertner/admin/rolle": "_admin_rolle"}
# Neuer Name -> alter Weg. Genau diese Paare, keine Vorsilben-Regel: alles andere unter /anmeldedienst geht wie jeder fremde Weg an die App.
# Die alten Wege bleiben ohne Frist: installierte Apps (POST /pfoertner/geraet) und offene Seiten mit altem app.js rufen sie auf.
WEGE_NEU = {"/anmeldedienst.css": "/pfoertner.css", "/anmeldedienst/name": "/pfoertner/name", "/anmeldedienst/benutzer": "/pfoertner/benutzer",
            "/anmeldedienst/personen": "/pfoertner/personen", "/anmeldedienst/selbst-loeschen": "/pfoertner/selbst-loeschen",
            "/anmeldedienst/geraet": "/pfoertner/geraet", "/anmeldedienst/geraete": "/pfoertner/geraete",
            "/anmeldedienst/geraet-entfernen": "/pfoertner/geraet-entfernen", "/anmeldedienst/admin/loeschen": "/pfoertner/admin/loeschen",
            "/anmeldedienst/admin/papierkorb/leeren": "/pfoertner/admin/papierkorb/leeren",
            "/anmeldedienst/admin/papierkorb/zurueck": "/pfoertner/admin/papierkorb/zurueck",
            "/anmeldedienst/admin/passwort-zuruecksetzen": "/pfoertner/admin/passwort-zuruecksetzen",
            "/anmeldedienst/admin/sperren": "/pfoertner/admin/sperren", "/anmeldedienst/admin/neu-anlegen": "/pfoertner/admin/neu-anlegen",
            "/anmeldedienst/admin/rolle": "/pfoertner/admin/rolle"}


class InternHandler(Handler):
    """Interner Anschluss einer Person (Vorgabe nur 127.0.0.1, z. B. für Home Assistant): reicht GET und HEAD auf INTERN_WEGE ohne Anmeldung
    an ihren Dienst durch."""
    person: dict = None

    def _ablauf(self):
        """Host prüfen, mit PFOERTNER_INTERN_TOKEN das Token (sonst 401), nur GET und HEAD (sonst 405), nur INTERN_WEGE (sonst 404), dann unverändert weiterleiten. Mit HO_HOSTS prüft der
        Dienst der App den Host (dort steht 127.0.0.1:<intern>, siehe umgebung); ohne Liste prüft sie nichts, dann prüft der Anmeldedienst."""
        self._koerper = self._lesen(self._laenge(OHNE_SITZUNG_MAX))
        if not self.pf.hosts:
            self._host_pruefen()
        if self.pf.intern_token and not hmac.compare_digest((self.headers.get("Authorization") or "").encode(), f"Bearer {self.pf.intern_token}".encode()):
            raise Eingabefehler(TEXT_INTERN_TOKEN, 401)               # S14: andere Container im selben Netz lesen ohne Token nichts
        if self.command not in LESEN:
            raise Eingabefehler(TEXT_NUR_LESEN, 405)
        if self.path.split("?")[0] not in INTERN_WEGE:
            raise Eingabefehler(TEXT_NICHT_GEFUNDEN, 404)
        self._weiterleiten(self.person)


# --- Umzug (Befehl umziehen) ---------------------------------------------------------------------------------------------------

def umziehen(daten: str, ziel: str, ablage: str, ports=(), probe: bool = False) -> list:
    """Befehl „umziehen“ bei gestopptem Dienst: macht aus einem Bestand mit übernommenen Ordnern den Aufbau einer neuen Installation.
    Jede Person, deren Datenordner nicht <ablage>/<id> ist, wird dorthin kopiert (über <id>.teil, Dateien, Größen und Bytes verglichen,
    SQLite-Dateien mit integrity_check); danach schreibt es die Liste mit den neuen Ordnern als <ziel>/anmeldedienst.json, dazu eine Kopie von sitzungen.json.
    Interner Anschluss, Admin, Passwörter, Geräte und IDs stehen schon in der Liste und bleiben. Nichts Altes wird geändert (Rückweg: alte Compose-Datei).
    ports: Anschluss des Anmeldedienstes; mit denen der Personen müssen alle frei sein (sonst läuft der Dienst noch).
    probe: nur prüfen und berichten, nichts anlegen. Steht in ziel schon eine anmeldedienst.json, ist nichts zu tun.
    -> Meldungen. Ungueltig (oder OSError) bei jedem Fehler; dann ist alles wie vorher, außer der Fehler kam nach dem Schreiben der neuen Liste
    (dann ist der Umzug fertig und bleibt)."""
    neue_liste = os.path.join(ziel, PERSONEN_DATEI)
    if os.path.exists(neue_liste):
        return [TEXT_UMZUG_FERTIG.format(liste=neue_liste)]
    quelle = personen_datei(daten)
    # neben pfoertner.json startete nichts mehr (TEXT_ZWEI_LISTEN); die Datei erkennt auch denselben Ordner unter anderem Namen oder Verweis
    if (os.path.normpath(os.path.abspath(ziel)) == os.path.normpath(os.path.abspath(daten))
            or os.path.lexists(os.path.join(ziel, PERSONEN_DATEI_ALT))):
        raise Ungueltig(TEXT_UMZUG_ZIEL)
    liste = liste_lesen(quelle)
    plan = _umzug_plan(liste["personen"], ablage, ziel)
    _platz_pruefen(ablage, sum(sum(dateien.values()) for *_, dateien in plan))
    belegt = [p for p in [*ports, *sorted(_belegte_ports(liste["personen"]))] if p and not _anschluss_frei(p)]
    if belegt:
        # shortcut: sieht nur Dienste im selben Netz; in „docker compose run“ (eigener Container) nie. Auf der NAS sichert das
        # „docker compose stop“ mit Prüfung per „docker compose ps“ in der Anleitung (README), nicht diese Probe.
        raise Ungueltig(TEXT_UMZUG_LAEUFT.format(ports=", ".join(map(str, belegt))))
    meldungen = [TEXT_UMZUG_PERSON.format(kennung=p["kennung"], benutzer=p["benutzer"], alt=alt, neu=neu, dateien=len(dateien),
                                          bytes=sum(dateien.values())) for p, alt, neu, dateien in plan]
    meldungen.append(TEXT_UMZUG_LISTE.format(liste=neue_liste))
    if probe:
        return [TEXT_UMZUG_PROBE, *meldungen]
    _umzug_ausfuehren(quelle, liste, plan, ablage, ziel, neue_liste)
    return [*meldungen, TEXT_UMZUG_FERTIG.format(liste=neue_liste)]


def _umzug_plan(personen: list, ablage: str, ziel: str) -> list:
    """Wer umzieht: (Person, alter Ordner, <ablage>/<id>, {Datei: Bytes}). Prüft vorher alles, was ohne Kopieren geht: ID-Form (nie ein Pfad),
    alter Ordner absolut, vorhanden, kein Symlink, ohne Symlinks und Sonderdateien; Ziel noch nicht da; nichts liegt im anderen. Sonst Ungueltig."""
    plan = []
    for person in personen:
        if not ID_MUSTER.fullmatch(str(person.get("kennung"))):
            raise Ungueltig(TEXT_UMZUG_ID)
        alt, neu = os.path.normpath(person["ordner"]), os.path.normpath(os.path.join(ablage, person["kennung"]))
        if alt == neu:
            continue
        if not os.path.isabs(alt) or _verweis(alt) or not os.path.isdir(alt):
            raise Ungueltig(TEXT_UMZUG_ORDNER.format(ordner=alt))
        if os.path.lexists(neu) or os.path.lexists(neu + TEIL_ENDUNG):
            raise Ungueltig(TEXT_UMZUG_DA.format(ordner=neu))
        if any(_echt_unter(a, b) or os.path.normpath(a) == b for a, b in ((neu, alt), (alt, neu), (ziel, alt))):
            raise Ungueltig(TEXT_UMZUG_ORDNER.format(ordner=alt))
        dateien = _dateien(alt)
        if rest := next((n for n in dateien if n.endswith(JOURNAL_ENDUNGEN)), None):
            raise Ungueltig(TEXT_UMZUG_JOURNAL.format(pfad=os.path.join(alt, rest)))
        plan.append((person, alt, neu, dateien))
    return plan


def _platz_pruefen(ablage: str, noetig: int) -> None:
    """Auf dem Laufwerk der Ablage (bzw. ihres nächsten vorhandenen Elternordners) ist Platz für noetig Bytes plus UMZUG_RESERVE. Sonst Ungueltig."""
    ort = os.path.abspath(ablage)
    while not os.path.isdir(ort) and os.path.dirname(ort) != ort:
        ort = os.path.dirname(ort)
    frei = shutil.disk_usage(ort).free
    if noetig and frei < noetig + UMZUG_RESERVE:
        raise Ungueltig(TEXT_UMZUG_PLATZ.format(noetig=noetig + UMZUG_RESERVE, frei=frei))


def _verweis(pfad: str) -> bool:
    """Symlink oder (Windows) Junction: Der Umzug folgt keinem Verweis, er könnte aus der Ablage hinaus zeigen."""
    return os.path.islink(pfad) or os.path.isjunction(pfad)


def _dateien(ordner: str) -> dict:
    """Alle Dateien unter ordner: {relativer Pfad: Bytes}. Ungueltig bei einem Symlink oder einer Sonderdatei (folgt nichts, kopiert nichts Halbes)."""
    dateien = {}
    for wurzel, unter, namen in os.walk(ordner):
        for name in unter + namen:
            pfad = os.path.join(wurzel, name)
            if _verweis(pfad) or not (os.path.isdir(pfad) or stat.S_ISREG(os.lstat(pfad).st_mode)):
                raise Ungueltig(TEXT_UMZUG_VERWEIS.format(pfad=pfad))
        for name in namen:
            dateien[os.path.relpath(os.path.join(wurzel, name), ordner)] = os.lstat(os.path.join(wurzel, name)).st_size
    return dateien


def _kopie_pruefen(alt: str, kopie: str, dateien: dict) -> None:
    """Die Kopie hat genau dieselben Dateien mit denselben Bytes; jede SQLite-Datei besteht integrity_check. Sonst Ungueltig."""
    if _dateien(kopie) != dateien:
        raise Ungueltig(TEXT_UMZUG_KOPIE.format(ordner=alt))
    for name in dateien:
        if not filecmp.cmp(os.path.join(alt, name), os.path.join(kopie, name), shallow=False) or not _sqlite_heil(os.path.join(kopie, name)):
            raise Ungueltig(TEXT_UMZUG_KOPIE.format(ordner=os.path.join(alt, name)))


def _sqlite_heil(pfad: str) -> bool:
    """Keine SQLite-Datei oder PRAGMA integrity_check meldet „ok“ (nur lesend geöffnet, die Kopie bleibt bitgleich)."""
    with open(pfad, "rb") as f:
        if f.read(len(SQLITE_KOPF)) != SQLITE_KOPF:
            return True
    try:
        with contextlib.closing(sqlite3.connect(pathlib.Path(pfad).absolute().as_uri() + "?mode=ro", uri=True)) as con:
            return con.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
    except sqlite3.DatabaseError:
        return False


def _umzug_ausfuehren(quelle: str, liste: dict, plan: list, ablage: str, ziel: str, neue_liste: str) -> None:
    """Erst alle Ordner nach <id>.teil kopieren und prüfen, dann unter der Sperre: Liste unverändert?, umbenennen, sitzungen.json kopieren,
    zuletzt die neue Liste atomar schreiben. Scheitert etwas, fällt alles weg, was dieser Lauf angelegt hat; das Alte war nie berührt."""
    angelegt, ablage_neu = [], not os.path.isdir(ablage)
    sitzungen_alt, sitzungen_neu = os.path.join(os.path.dirname(quelle), SITZUNGEN_DATEI), os.path.join(ziel, SITZUNGEN_DATEI)
    try:
        for _, alt, neu, dateien in plan:
            angelegt.append(neu + TEIL_ENDUNG)
            shutil.copytree(alt, neu + TEIL_ENDUNG, copy_function=shutil.copy2)
            _kopie_pruefen(alt, neu + TEIL_ENDUNG, dateien)
        with liste_sperre(quelle):
            if liste_lesen(quelle) != liste:
                raise Ungueltig(TEXT_UMZUG_GEAENDERT)
            for person, _, neu, _ in plan:
                os.replace(neu + TEIL_ENDUNG, neu)
                angelegt.append(neu)
                person["ordner"] = neu
            if os.path.exists(sitzungen_alt):
                os.makedirs(ziel, exist_ok=True)
                angelegt.append(sitzungen_neu)
                shutil.copyfile(sitzungen_alt, sitzungen_neu)
                os.chmod(sitzungen_neu, 0o600)
            liste_schreiben(neue_liste, liste)
    except BaseException:
        if os.path.exists(neue_liste):                         # festgeschrieben (Fehler danach, z. B. chmod oder Sperre): die Liste zeigt auf die neuen Ordner
            raise
        for pfad in reversed(angelegt):
            if os.path.isdir(pfad):
                shutil.rmtree(pfad, ignore_errors=True)
            else:
                with contextlib.suppress(FileNotFoundError):
                    os.remove(pfad)
        if ablage_neu:
            with contextlib.suppress(OSError):
                os.rmdir(ablage)
        raise


# --- Befehle -------------------------------------------------------------------------------------------------------------------

def _passwort_abfragen() -> str:
    """Fragt das Passwort zweimal ab (ohne Anzeige)."""
    return neues_passwort(getpass.getpass("Passwort: "), getpass.getpass("Passwort wiederholen: "))


def _anlegen_angaben(args: list) -> dict:
    """Angaben von person-anlegen: <benutzer> <datenordner> und die Optionen --anzeige, --intern, --passwort-beim-ersten-login, --admin. Sonst Ungueltig."""
    angaben, frei, rest = {"anzeige": "", "intern": None, "offen": False, "admin": None}, [], list(args)
    while rest:
        a = rest.pop(0)
        if a == "--passwort-beim-ersten-login":
            angaben["offen"] = True
        elif a == "--admin":
            angaben["admin"] = True
        elif a == "--anzeige" and rest:
            angaben["anzeige"] = rest.pop(0)
        elif a == "--intern" and rest:
            wert = rest.pop(0)
            if not wert.isdigit():
                raise Ungueltig("Erwartet: --intern <anschluss> (Zahl).")
            angaben["intern"] = int(wert)
        elif a.startswith("--"):
            raise Ungueltig(f"Unbekannte Angabe: {a}")
        else:
            frei.append(a)
    if len(frei) != 2:
        raise Ungueltig("Erwartet: person-anlegen <benutzer> [--anzeige \"<Name>\"] <datenordner> [--passwort-beim-ersten-login] [--intern <anschluss>] [--admin]")
    angaben["benutzer"], angaben["ordner"] = frei
    return angaben


def umgebung_wert(endung: str, vorgabe: str) -> str:
    """Wert der Umgebung ANMELDEDIENST_<endung>, sonst PFOERTNER_<endung>, sonst vorgabe. Ein leerer neuer Name gilt als nicht gesetzt,
    damit eine leere Platzhalter-Zeile keinen sicheren alten Wert aufhebt (SICHER, PROXY, INTERN_HOST).
    Sind beide verschieden gesetzt, meldet eine Zeile auf stderr nur die Namen, nie die Werte (Pfade, Adressen)."""
    neu, alt = UMGEBUNG_NEU + endung, UMGEBUNG_ALT + endung
    if not os.environ.get(neu):
        return os.environ.get(alt, vorgabe)
    if os.environ.get(alt, os.environ[neu]) != os.environ[neu]:
        print(TEXT_UMGEBUNG_DOPPELT.format(neu=neu, alt=alt), file=sys.stderr, flush=True)
    return os.environ[neu]


def ordner_beschreibbar(ordner: str) -> bool:
    """Echte Schreibprobe in ordner (legt ihn an, wenn er fehlt; vorhandene Personenlisten zum Anhängen öffnen). -> True oder False, nie ein Fehler."""
    try:
        os.makedirs(ordner, exist_ok=True)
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


def dienst(daten: str) -> None:
    """Startet den Anmeldedienst mit den Angaben aus der Umgebung und läuft bis SIGTERM oder Strg+C. Vorher die Übernahme aus PFOERTNER_UEBERNAHME
    und fehlende Einmal-Codes offener Konten (codes_nachtragen).
    Sind /data oder der Personenordner nicht beschreibbar, läuft statt dessen der Notdienst."""
    personen_ordner, profile = umgebung_wert("PERSONEN", PERSONEN_VORGABE), umgebung_wert("PROFILE", "")
    if notdienst := notdienst_oder_none(daten, personen_ordner, int(os.environ.get("PORT", "8000")), os.environ.get("HOST", "0.0.0.0")):
        notdienst.serve_forever()
        return
    for meldung in uebernehmen(personen_datei(daten), umgebung_wert("UEBERNAHME", ""),
                               [UEBERNAHME_VORGABE, personen_ordner], profile):
        print(meldung, flush=True)
    for meldung in codes_nachtragen(personen_datei(daten)):
        print(meldung, flush=True)
    pf = Anmeldedienst(daten, os.environ.get("HOST", "0.0.0.0"), int(os.environ.get("PORT", "8000")), os.environ.get("HO_HOSTS", ""),
                   umgebung_wert("APP", APP_VORGABE), umgebung_wert("SICHER", "") == "1",
                   umgebung_wert("INTERN_HOST", INTERN_HOST), personen_ordner, profile, umgebung_wert("PROXY", ""),
                   umgebung_wert("PAPIERKORB", PAPIERKORB_VORGABE), intern_token=umgebung_wert("INTERN_TOKEN", ""))
    pf.starten()
    if not pf.hosts:
        print(TEXT_HOSTS_LEER, flush=True)
    if not pf.proxy:
        print(TEXT_PROXY_LEER, flush=True)
    # shutdown() wartet auf serve_forever: deshalb aus einem eigenen Thread, der Prozess wartet auf ihn
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=pf.beenden).start())
    print(f"Anmeldedienst läuft auf Port {pf.httpd.server_address[1]} für {len(pf.personen)} Person(en)", flush=True)
    try:
        pf.httpd.serve_forever()
    except KeyboardInterrupt:
        threading.Thread(target=pf.beenden).start()


def main(argv=None, daten: str = None) -> int:
    """Befehlszeile: ohne Befehl der Dienst, sonst person-anlegen, passwort-setzen, einmal-code, person-loeschen, liste, admin-setzen, uebernahme-freigeben, umziehen.
    -> Rückgabewert für exit (0 gut, 1 Regelverstoß, auch wenn beide Personenlisten da sind, 2 unbekannter Befehl)."""
    argv = sys.argv[1:] if argv is None else argv
    daten = daten or umgebung_wert("DATEN", DATEN_VORGABE)
    befehl, args = (argv[0], argv[1:]) if argv else ("dienst", [])
    try:
        pfad = personen_datei(daten)
        if befehl == "dienst" and not args:
            dienst(daten)
        elif befehl == "person-anlegen":
            a = _anlegen_angaben(args)
            code, einmal_hash = einmal_code() if a["offen"] else ("", None)
            p = person_anlegen(pfad, a["benutzer"], a["ordner"], None if a["offen"] else _passwort_abfragen(), anzeige=a["anzeige"], intern=a["intern"],
                               admin=a["admin"], einmal_hash=einmal_hash)
            profile_kopieren(umgebung_wert("PROFILE", ""), a["ordner"])
            print(f"Angelegt: ID {p['kennung']}, Benutzer {p['benutzer']} (Anschluss {p['port']}). Wirksam nach Neustart des Containers."
                  + (f" Das Passwort legt die Person beim ersten Anmelden fest, nur mit diesem Einmal-Code (gilt {CODE_DAUER // 3600} Stunden): {code}"
                     if a["offen"] else ""))
        elif befehl == "passwort-setzen" and len(args) == 1:
            passwort_setzen(pfad, args[0], _passwort_abfragen())
            print("Passwort gesetzt. Gilt sofort; offene Sitzungen dieser Person sind beendet.")
        elif befehl == "einmal-code" and len(args) == 1:
            code, p = einmal_code_geben(pfad, args[0])
            print(TEXT_EINMAL_CODE.format(benutzer=p["benutzer"], stunden=CODE_DAUER // 3600, code=code))
        elif befehl == "person-loeschen" and len(args) == 1:
            person_loeschen(pfad, args[0])
            print("Eintrag gelöscht, Daten bleiben. Der Dienst der Person endet mit dem nächsten Neustart des Containers.")
        elif befehl == "admin-setzen" and len(args) == 1:
            p = admin_setzen(pfad, args[0])
            print(f"{p['benutzer']} ist Admin und nicht gesperrt. Wirksam nach Neustart des Containers.")
        elif befehl == "uebernahme-freigeben" and len(args) == 1:
            uebernahme_freigeben(pfad, args[0])
            print("Ordner freigegeben: PFOERTNER_UEBERNAHME legt ihn beim nächsten Start wieder an.")
        elif befehl == "liste" and not args:
            for p in personen_lesen(pfad):
                print(f"{p['kennung']}\t{p['benutzer']}\t{p['anzeigename']}\t{p['ordner']}\tintern {p.get('intern', '-')}")
        elif befehl == "umziehen" and len(ziel := [a for a in args if a != PROBE]) == 1:
            try:
                meldungen = umziehen(daten, ziel[0], umgebung_wert("PERSONEN", PERSONEN_VORGABE), [int(os.environ.get("PORT", "8000"))], PROBE in args)
            except OSError as e:                               # Platte voll, keine Rechte: schon aufgeräumt, nur den Grund nennen
                if os.path.exists(liste := os.path.join(ziel[0], PERSONEN_DATEI)):   # Fehler erst nach dem Festschreiben: nichts aufgeräumt
                    raise Ungueltig(TEXT_UMZUG_DANACH.format(liste=liste, grund=e.strerror or e)) from e
                raise Ungueltig(f"{TEXT_UMZUG_ABBRUCH} ({e.strerror or e})") from e
            print("\n".join(meldungen))
        else:
            print(__doc__, file=sys.stderr)
            return 2
    except ValueError as e:
        print(f"Fehler: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
