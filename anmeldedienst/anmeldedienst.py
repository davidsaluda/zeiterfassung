# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Anmeldedienst der Zeiterfassung: ein Container für mehrere Personen.

Der Anmeldedienst lauscht auf HOST:PORT (Vorgabe 0.0.0.0:8000), meldet Personen an (Auswahl aus der Liste der Anzeigenamen und Passwort) und leitet
jede Anfrage mit gültiger Sitzung an den unveränderten Dienst dieser Person weiter (`python -u /app/server.py`, eigener Datenordner, nur 127.0.0.1).
Neue Personen legen sich auf der Anmeldeseite selbst an („Neu anlegen“); ihr Dienst startet sofort.
Nur Python-Standardbibliothek, keine Verbindungen nach außen außer zum SMTP-Server, den der Admin selbst einträgt (Bestätigung der Adresse beim
Neu anlegen, „Passwort vergessen“; ohne SMTP-Server werden keine E-Mails verschickt).

Befehle (im Container per `docker exec -it`):
  python anmeldedienst.py                                         Dienst starten
  python anmeldedienst.py person-anlegen <benutzer> [--anzeige "<Name>"] <datenordner> [--passwort-beim-ersten-login] [--intern <anschluss>] [--admin]
  python anmeldedienst.py passwort-setzen <id>
  python anmeldedienst.py einmal-code <id>                        neuer Einmal-Code (gilt 72 Stunden) für ein Konto ohne Passwort, nur hier angezeigt
  python anmeldedienst.py person-loeschen <id>                    löscht nur den Eintrag, nie Daten
  python anmeldedienst.py liste                                   ID, Benutzer, Anzeigename, Datenordner, interner Anschluss
  python anmeldedienst.py admin-setzen <id|benutzer>              Notausgang: macht zum Admin und hebt die Sperre auf
  python anmeldedienst.py uebernahme-freigeben <ordner>           Ordner einer gelöschten Person wieder für ANMELDEDIENST_UEBERNAHME freigeben
  python anmeldedienst.py umziehen <neuer datenordner> [--probe]  bei gestopptem Dienst: übernommene Ordner nach ANMELDEDIENST_PERSONEN/<id>, Liste als anmeldedienst.json

Umgebung: ANMELDEDIENST_DATEN (Ordner der Personenliste, Vorgabe /data), ANMELDEDIENST_APP (Vorgabe /app/server.py),
ANMELDEDIENST_PERSONEN (Datenordner neuer Personen, Vorgabe /ablage/personen), ANMELDEDIENST_PROFILE (Ordner mit Profilen *.json für neue Personen),
HOST, PORT, HO_HOSTS (erlaubte Host-Angaben wie bei der App; leer: nur IP-Adressen und localhost), ANMELDEDIENST_SICHER=1 (Cookie immer mit Secure),
ANMELDEDIENST_INTERN_HOST (Adresse der internen Anschlüsse, Vorgabe 127.0.0.1),
ANMELDEDIENST_INTERN_TOKEN (die internen Anschlüsse nehmen nur Anfragen mit „Authorization: Bearer <Token>“; ohne Wert erzeugt der Dienst beim Start
ein zufälliges nur im Speicher, dann bleiben sie zu),
ANMELDEDIENST_UEBERNAHME (beim Start anlegen: „benutzer=ordner[@anschluss][!admin],…“, Ordner unter /uebernahme oder ANMELDEDIENST_PERSONEN),
ANMELDEDIENST_PAPIERKORB (Daten gelöschter Personen, Vorgabe /ablage/papierkorb; auf demselben Mount wie ANMELDEDIENST_PERSONEN),
ANMELDEDIENST_PROXY (Adresse des eigenen Proxys: von ihm gilt der letzte Eintrag von X-Forwarded-For für Sperren),
Den E-Mail-Versand richtet nur die Verwaltung der App ein (Datei smtp.json im Datenordner, siehe smtp_speichern), nie die Umgebung.
"""
import base64
import concurrent.futures
import contextlib
import email.message
import email.utils
import errno
import filecmp
import functools
import getpass
import hashlib
import hmac
import importlib.util
import html
import http.client
import io
import ipaddress
import json
import os
import pathlib
import queue
import re
import secrets
import shutil
import signal
import smtplib
import socket
import sqlite3
import ssl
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
# Liste unter altem Namen (Bestand vor dem 23.11.2026): personen_datei benennt sie einmal um (Entscheidung des Entwicklers 14.12.2026, ohne Brücke).
# Einzige Stelle im Dienst mit dem alten Namen (tests/test_namen.py, UMSTELLUNG).
PERSONEN_DATEI_ALT = "pfoertner.json"
UMGEBUNG = "ANMELDEDIENST_"                                # Vorsilbe aller Umgebungsnamen des Dienstes
APP_VORGABE = "/app/server.py"
DATEN_VORGABE = "/data"
PERSONEN_VORGABE = "/ablage/personen"
SPERRE_ENDUNG = ".sperre"                                  # Sperrdatei neben der Liste: Dienst und Befehle ändern sie nie gleichzeitig
SPERRE_ALT = 30.0                                          # so alt: Rest eines abgestürzten Prozesses, wird entfernt
SPERRE_TAKT = 0.05
LISTE_ZUGRIFF_FRIST = 2.0                                  # Sekunden: so lange wiederholt Windows-Lesen/-Ersetzen der Liste bei PermissionError
UEBERNAHME_VORGABE = "/uebernahme"                         # bestehende Datenordner für ANMELDEDIENST_UEBERNAHME (nur dort oder unter ANMELDEDIENST_PERSONEN)
UMASK_NUR_BESITZER = 0o077                                 # D2: neue Dateien 0600, Ordner 0700 am Host (vorher 0644/0755); den Bestand stellt rechte_einschraenken beim Start einmal um
ORDNER_RECHTE = 0o700                                      # neue Ordner nur für den Besitzer, auch bei Aufrufen ohne main() (Tests, eingebunden); Zwischenordner deckt erst die umask aus main()
PROFIL_ORDNER = "profile"                                  # wie konfig.PROFIL_ORDNER der App
INTERN_HOST = "127.0.0.1"
INTERN_TOKEN_BYTES = 32                                    # 256 Bit für das selbst erzeugte Token der internen Anschlüsse
PORT_MAX = 65535
ERSTER_PORT = 8101                                         # Anschlüsse der Dienste: 8101, 8102, …
# So meldet app/server.py, dass es seinen Anschluss gebunden hat. Als Bytes, weil „läuft“ je nach Kodierung der Pipe anders ankommt.
START_ZEILE = re.compile(rb"Zeiterfassung-App \S+ auf Port \d+")
ANSCHLUSS_WIEDERVERWENDEN = os.name != "nt"                # wie Dienst.allow_reuse_address in app/server.py und Server: die Probe ergibt dasselbe wie sein Binden
MAX_PERSONEN = 20
# Neue IDs sind UUID4; das alte Format (p und 8 Hex-Zeichen) gilt für bestehende Einträge weiter.
ID_MUSTER = re.compile(r"p[0-9a-f]{8}|[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}")
PAPIERKORB_VORGABE = "/ablage/papierkorb"                  # gleicher Mount wie PERSONEN_VORGABE: Verschieben ist ein Umbenennen
TEIL_ENDUNG = ".teil"                                      # halb kopierter Eintrag (anderer Mount); zeigt der Papierkorb nie
SQLITE_KOPF = b"SQLite format 3\x00"                       # erste 16 Bytes jeder SQLite-Datenbank: nur diese prüft der Umzug mit integrity_check
PROBE = "--probe"
KORB_ZEIT = "%Y-%m-%d_%H%M"                                # Name im Papierkorb: <JJJJ-MM-TT_HHMM>_<id>
KORB_NAME = re.compile(r"(\d{4}-\d{2}-\d{2})_(\d{2})(\d{2})_(?:" + ID_MUSTER.pattern + ")")
ADMIN_ZUSATZ = "!admin"                                    # in ANMELDEDIENST_UEBERNAHME: dieser Eintrag wird Admin
BENUTZER_MIN, BENUTZER_MAX = 3, 80
EINGABE_MAX = 4 * BENUTZER_MAX                             # längere Eingaben im Anmeldefeld treffen niemanden: Normalform nur über kurzem Text
BENUTZER_NAME = re.compile(r"[a-z0-9._-]+")
BENUTZER_MAIL = re.compile(r"[a-z0-9._%+-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)+")
ANZEIGENAME_MAX = 80                                       # so lang wie ein Benutzername: der ist die Vorgabe für den Anzeigenamen
NAME_VERBOTEN = frozenset('<>&"\'')                         # die App setzt den Namen auch in Seiten und Kopfzeilen ein
NAME_MAX_BODY = 1024
# Z9 (Entscheidung des Entwicklers 14.12.2026): Regeln für neue Passwörter stellt der Admin ein; fehlende oder kaputte Werte gelten wie ab Werk
PASSWORT_REGELN_WERK = {"min": 12, "gross": True, "klein": True, "zahl": True, "sonder": True}
PASSWORT_LAENGE_MAX = 128                                  # höchste einstellbare Mindestlänge
PASSWORT_REGELN = "passwort_regeln"                        # Schlüssel in der Personenliste
PASSWORT_ZEICHENARTEN = {"gross": str.isupper, "klein": str.islower, "zahl": str.isdigit, "sonder": lambda z: not z.isalnum()}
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
MAIL_KOPF = "X-Zeiterfassung-Mail"                         # E-Mail-Adresse zum Anmelden (URL-codiert), nur wenn gesetzt: die App zeigt sie zum Ändern
ADMIN_KOPF = "X-Zeiterfassung-Admin"                       # "1", wenn die angemeldete Person Admin ist (die App zeigt dann die Verwaltung)
# Einmal-Code nach Zurücksetzen oder Wiederherstellen, nur für den Admin; als Kopf, weil der Körper dieser Wege {"ok": true} bleibt (Alt-Vertrag)
CODE_KOPF = "X-Zeiterfassung-Code"
CODE_FELD = "code"
CODE_BYTES = 12                                            # secrets.token_urlsafe: 16 Zeichen
CODE_DAUER = 72 * 3600                                     # so lange gilt ein Einmal-Code; danach gibt ein Admin oder der Befehl einmal-code einen neuen
# Auf jeder 401 des Dienstes beide mit demselben Wert: die App unterscheidet so Anmeldung und abgemeldetes Gerät; installierte Apps lesen nur den alten
# E-Mail (Entscheidung des Entwicklers 12.12.2026, N15): nur über den SMTP-Server des Admins, nur verschlüsselt, nur Bestätigung und Zurücksetzen
SMTP_ARTEN = {"ssl": 465, "starttls": 587}                     # Verschlüsselung -> Vorgabe-Anschluss; unverschlüsselt gibt es nicht
SMTP_PORTE = frozenset({25, 465, 587, 2525})                   # nur SMTP-Anschlüsse (N8): sonst taugte der Versand zum Abtasten anderer Dienste
SMTP_DATEI = "smtp.json"                                       # im Datenordner (N15c): Einrichtung aus der Verwaltung, Passwort nur verschlüsselt
SMTP_SCHLUESSEL_BYTES = 32                                     # AES-256
SMTP_SCHLUESSEL_DATEI = ".smtp_schluessel"                     # daneben, eigene Datei: AES-256-Schlüssel des Passworts (hex), nur für den Besitzer
SMTP_PASSWORT_MAX = 256
SMTP_KOPF_FELDER = ("host", "port", "art", "benutzer")         # das Passwort gilt nur zusammen mit diesen Angaben (geprüft beim Entschlüsseln)
AES_DATEI = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app", "daten", "aes.py")   # Repo: ../app, Container: /app
TESTMAIL_ABSTAND = 30.0                                        # Sekunden: höchstens eine Test-Mail je Admin in dieser Zeit
SMTP_HOST_MUSTER = re.compile(r"[A-Za-z0-9.:-]{1,253}")        # Name oder IP, nie Leerraum oder Zeilenumbruch
MAIL_ZEIT = 20                                                 # Sekunden je Schritt mit dem SMTP-Server
MAIL_WARTESCHLANGE = 100                                       # so viele Aufträge warten höchstens auf den Versand; mehr fallen weg (Flut)
LINK_BYTES = 32                                                # secrets.token_urlsafe(32): 43 Zeichen, Form wie GERAET_SCHLUESSEL
ZURUECKSETZEN_DAUER = 3600                                     # so lange gilt ein Link „Passwort vergessen“
VERGESSEN_GRENZE, VERGESSEN_DAUER = 3, 3600.0                  # höchstens 3 Anfragen je Adresse und je Person in einer Stunde
FELD_ZURUECKSETZEN = "zuruecksetzen"                           # in der Person: Liste von {"hash": sha256 des Links, "bis": Unix-Zeit} (alt: ein Objekt)
ZURUECKSETZEN_LINKS = 2                                        # so viele Links „Passwort vergessen“ gelten zugleich; ein neuer ersetzt keinen gültigen
WEG_ZURUECKSETZEN = "zuruecksetzen"
BESTAETIGEN_DAUER = 24 * 3600                                  # so lange gilt ein Link zum Bestätigen der Adresse
# SMTP-Vorlagen (N15b): mitgeliefert neben dieser Datei, eigene gleichnamig im Datenordner (ergänzen oder ersetzen per id)
SMTP_VORLAGEN_DATEI = "smtp_vorlagen.json"
SMTP_VORLAGEN_MITGELIEFERT = os.path.join(os.path.dirname(os.path.abspath(__file__)), SMTP_VORLAGEN_DATEI)
VORLAGE_ID_MUSTER = re.compile(r"[a-z0-9_-]{1,40}")
VORLAGE_NAME_MAX, VORLAGE_TEXT_MAX = 80, 300                    # Zeichen für name bzw. benutzer und hinweis (Fremdtext aus der eigenen Datei)
VORLAGE_FELDER = ("id", "name", "host", "port", "verschluesselung", "benutzer", "hinweis", "nutzbar")   # nur diese gehen an die Oberfläche
SMTP_EHLO_NAME = "localhost"                                   # EHLO ohne eigenen Rechnernamen: verrät keine interne Adresse, keine Namensauflösung ohne Zeitlimit
ERNEUT_NACH = 300                                              # frühestens dann geht an dieselbe Adresse ein neuer Bestätigungslink
AUSSTEHEND = "ausstehend"                                      # in der Liste: Anlagen, die auf ihre Bestätigung warten (keine Personen)
ANLAGEN_JE_ADRESSE = 3                                         # so viele Anlagen mit verschiedenen Angaben warten je Adresse (N4: keine fremde blockiert sie)
AUSSTEHEND_MAX = 2 * MAX_PERSONEN                              # so viele warten höchstens zugleich; sie verfallen nach BESTAETIGEN_DAUER, neue verdrängen keine
# A3: Bestätigungsmails beim Neu anlegen für den ganzen Dienst begrenzt, nicht nur je Quelle und Empfänger: sonst schickt, wer viele Adressen
# hat, beliebig viele Mails über das SMTP-Konto des Admins. Mehr neue Personen, als der Dienst aufnimmt, melden sich in einer Stunde nie an.
ANLAGE_MAILS_JE_STUNDE, ANLAGE_MAILS_DAUER = MAX_PERSONEN, 3600.0
AUFRAEUMEN_TAKT = 3600.0                                       # so oft räumt die Post abgelaufene Anlagen weg (auch wenn nichts zu senden ist)
FELD_LINK = "link"                                             # in einer ausstehenden Anlage: {"hash", "bis"} wie FELD_ZURUECKSETZEN
WEG_BESTAETIGEN = "bestaetigen"
FELD_MAIL_BESTAETIGT = "mail_bestaetigt"                       # in der Person: Merker, die Adresse ist per Link bestätigt (nur dorthin gehen Mails)
FELD_MAIL_NEU = "mail_neu"                                     # in der Person: neue Adresse bis zum Link {"adresse", "hash", "bis", "gesendet", "fehler"}
MAIL_NEU_FEHLER_MAX = 5                                        # so viele falsche Passwörter am Link einer neuen Adresse oder wartenden Anlage, dann ist sie verworfen
LINK_FELD = "t"                                                # Abfrage- und Formularfeld mit dem Token eines Links
KOPF_DIENST = "X-Zeiterfassung-Anmeldedienst"
EIGENE_KOEPFE = frozenset(k.lower() for k in (PERSON_KOPF, BENUTZER_KOPF, MAIL_KOPF, ADMIN_KOPF, CODE_KOPF, KOPF_DIENST))   # kommen nie vom Dienst
NICHT_WEITERGEBEN = EIGENE_KOEPFE | {"server"}                 # Server nennt sonst, was der Dienst dahinter ist (z. B. „BaseHTTP Python/3.15.2“)
SITZUNG_DAUER = 30 * 24 * 3600
SITZUNGEN_JE_PERSON = 20                                   # mehr Geräte hat niemand; die älteste Sitzung der Person fällt weg
SITZUNGEN_DATEI = "sitzungen.json"                         # neben der Liste: Anmeldungen überleben einen Neustart (nur sha256 der Cookie-Werte)
UMZUG_DATEIEN = (SITZUNGEN_DATEI, SMTP_DATEI, SMTP_SCHLUESSEL_DATEI)   # Dateien neben der Liste, die der Umzug mitnimmt (Versand geht danach weiter)
SPERREN_DATEI = "sperren.json"                             # daneben (seit 10.12.2026, S16): gesetzte Sperren gegen Raten überleben einen Neustart
SITZUNG_SCHLUESSEL = re.compile(r"[0-9a-f]{64}")           # sha256-hex eines Cookie-Werts
VERLAENGERN_NACH = 24 * 3600                               # gleitende Verlängerung höchstens einmal am Tag (so oft wird die Datei geschrieben)
SITZUNG_HOECHSTENS = 90 * 24 * 3600                        # auch mit Verlängerung nie länger als so lange nach der Anmeldung
GERAETE_MAX = 10                                           # Geräte-Schlüssel je Person; das älteste fällt weg
GERAET_NAME_MAX = 60
GERAET_ID = re.compile(r"[0-9a-f]{32}")
GERAET_SCHLUESSEL = re.compile(r"[A-Za-z0-9_-]{43}")       # secrets.token_urlsafe(32)
# Liste „Angemeldete Geräte“ (Z5, 14.12.2026): je Eintrag eine zufällige Kennung (secrets.token_hex, Form wie GERAET_ID), nie Hash oder Wert des Cookies
GERAET_ZULETZT_TAKT = 3600                                 # „zuletzt aktiv“ eines Geräts höchstens so oft in die Liste schreiben (sonst je Sync)
ZEIT_FORMAT = "%Y-%m-%dT%H:%M"                             # seit und zuletzt aktiv in der Antwort (Ortszeit des Servers)
SITZUNG_ANGABEN = ("id", "art", "zuletzt")                 # Zusatzfelder je Sitzung in sitzungen.json; ältere Dateien haben sie nicht
# Art grob aus dem User-Agent, genau wie sync.UA_BROWSER und UA_SYSTEM der App (der Dienst läuft eigenständig, ein Test prüft die Gleichheit).
# Gespeichert wird nur der Name aus diesen Listen, nie der User-Agent und nie die Adresse (Datenschutz, kein Fingerprinting).
UA_BROWSER = (("Edg/", "Edge"), ("OPR/", "Opera"), ("Firefox/", "Firefox"), ("FxiOS", "Firefox"), ("CriOS", "Chrome"), ("Chrome/", "Chrome"), ("Safari/", "Safari"))
UA_SYSTEM = (("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android"), ("Windows", "Windows"), ("CrOS", "ChromeOS"), ("Macintosh", "Mac"), ("Linux", "Linux"))
ART_BROWSER = "Browser"
ART_APP = {"android": "Android-App", "desktop": "Windows-App"}   # Feld „fassung“ der Geräte-Anmeldung (konfig.plattform der App)
ART_APP_SONST = "App"                                      # ältere Apps schicken keine Fassung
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
NAME_VORSATZ = "?"                                         # Vorsatz der Sperre über alle Adressen je eingegebenem Namen (nie gleich einer ID)
ABMELDEN_GRENZE = 20                                       # unbekannte Kennungen je Person beim Abmelden, dann Sperre (eine veraltete Liste bleibt weit darunter)
HASH_LAENGE = 64                                           # Zeichen von schluessel_hash (sha256 hex), Anfang des Sperrschlüssels je Name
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

# Anmelden und Geräte-Anmeldung: immer derselbe Text, ob es den Namen gibt, die Person gesperrt oder das Passwort falsch ist (keine Aufzählung)
TEXT_FALSCH = "Benutzername/E-Mail oder Passwort falsch."
TEXT_PASSWORT_FALSCH = "Das Passwort stimmt nicht."         # Bestätigung mit dem eigenen Passwort (angemeldet, der Name steht fest)
TEXT_KEINE_PERSON = "Gerade kann sich hier niemand anmelden."
TEXT_ERSTE_PERSON = "Erste Person anlegen: sie wird Admin."
TEXT_NEU_MAIL_GESTOERT = "E-Mail-Versand gestört – Passwort neu eintragen"
TEXT_MAIL_GESTOERT_AENDERN = "E-Mail-Versand gestört. Bitte später noch einmal versuchen."   # neue Adresse oder Benutzername mit @ bei gestörtem Versand
TEXT_NEU_ZU = "Neu anlegen ist gerade abgeschaltet. Bitte bei einer Person melden, die hier verwaltet."
TEXT_KEIN_ADMIN = "Das dürfen nur Admins."
TEXT_LETZTER_ADMIN = "Das ist der letzte Admin. Bitte vorher eine andere Person zum Admin machen."
TEXT_ID = "Diese ID gibt es nicht."
TEXT_KORB = "Diesen Eintrag gibt es im Papierkorb nicht."
TEXT_DATEN_BLEIBEN = "Daten bleiben in {ordner}"
TEXT_GESPERRT = "Zu viele Fehlversuche. Bitte später noch einmal versuchen (höchstens eine Stunde)."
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
# Härtung H4 (Entscheidung des Entwicklers 14.12.2026): alter Bestand einmalig auf nur Besitzer, erst nach geprüfter Sicherung jeder Datenbank
RECHTE_MERKER = ".rechte-nur-besitzer"                     # im Ordner der Personenliste: Umstellung erledigt, nie wieder
RECHTE_ORDNER, RECHTE_DATEI = 0o700, 0o600
RECHTE_POSIX = os.name == "posix"                          # Windows kennt keine Modusbits: dort bleibt alles
RECHTE_DATENBANKEN = ("zeiterfassung.db", "homeoffice.db")   # „homeoffice.db“: Name vor dem ersten Start einer neuen App-Fassung
RECHTE_SICHERUNG_ORDNER = "sicherung"                      # wie app/server.py SICHERUNG_ORDNER
RECHTE_TEIL = ".teil"                                      # Sicherung im Entstehen, erst nach der Prüfung umbenannt
RECHTE_SICHERUNG = "vor-rechten-{name}"                    # fester Name (kein Anwachsen bei jedem Start), passt nicht auf die Nachtsicherung (kein Aufräumen)
LOG_RECHTE_OHNE_SICHERUNG = ("Anmeldedienst: Rechte nicht auf nur Besitzer umgestellt, Sicherung der Datenbank von {ordner} fehlgeschlagen ({fehler}). "
                             "Nichts geändert, nächster Versuch beim nächsten Start.")
LOG_RECHTE_TEILWEISE = ("Anmeldedienst: Rechte auf nur Besitzer umgestellt, {anzahl} Datei(en) oder Ordner nicht ({fehler}). "
                        "Nächster Versuch beim nächsten Start.")
LOG_RECHTE_FERTIG = "Anmeldedienst: Datenordner, Datenbanken und Sicherungen nur noch für den Besitzer lesbar (Sicherung vorher geprüft)."
TEXT_HOSTS_LEER = ("Anmeldedienst: HO_HOSTS ist leer, die Seite antwortet nur unter IP-Adressen und localhost. "
                   "Wer sie unter einem Namen öffnet (z. B. über einen Proxy), trägt diesen in HO_HOSTS ein.")
TEXT_NICHT_GEFUNDEN = "Nicht gefunden"
TEXT_BENUTZER = (f"Der Benutzername braucht {BENUTZER_MIN} bis {BENUTZER_MAX} Zeichen: nur a\u2060–\u2060z, 0\u2060–\u20609, Punkt, Unterstrich und Bindestrich, "
                 "oder eine E-Mail-Adresse.")
TEXT_BENUTZER_MIT_VERSAND = (f"Der Benutzername braucht {BENUTZER_MIN} bis {BENUTZER_MAX} Zeichen: nur a\u2060–\u2060z, 0\u2060–\u20609, Punkt, Unterstrich "
                             "und Bindestrich. Deine E-Mail-Adresse kommt in das eigene Feld.")   # Neu anlegen mit Versand: kein @ (TEXT_BENUTZER_OHNE_AT)
LABEL_BENUTZER, LABEL_BENUTZER_MIT_VERSAND = "Benutzername oder E-Mail", "Benutzername"
TEXT_BENUTZER_DOPPELT = "Diesen Benutzernamen gibt es schon. Bitte einen anderen wählen."
# Neu anlegen ist ohne Anmeldung offen: dort nie sagen, dass ein Name vergeben ist (Benutzernamen können E-Mail-Adressen sein)
TEXT_BENUTZER_OHNE_AT = "Bitte einen Benutzernamen ohne @ wählen. Deine E-Mail-Adresse gehört in das Feld E-Mail."   # Neu anlegen mit Versand
TEXT_BENUTZER_NICHT_FREI = "Diesen Benutzernamen kann man nicht nehmen. Bitte einen anderen wählen."
TEXT_MAIL = f"Die E-Mail-Adresse braucht ein @ mit einem Namen davor und einer Domain mit Punkt dahinter, höchstens {BENUTZER_MAX} Zeichen."
TEXT_MAIL_DOPPELT = "Diese E-Mail-Adresse oder diesen Benutzernamen hat schon eine andere Person. Bitte eine andere Adresse wählen."
TEXT_MAIL_NICHT_FREI = "Diese E-Mail-Adresse kann man nicht nehmen. Bitte eine andere wählen."   # Neu anlegen: nie sagen, dass sie vergeben ist
TEXT_VOLL = "Es sind schon {anzahl} Personen angelegt, mehr geht nicht."
TEXT_NAME_DOPPELT = "Diesen Anzeigenamen gibt es schon. Bitte einen anderen wählen."
TEXT_NAME_LAENGE = f"Der Anzeigename braucht 1 bis {ANZEIGENAME_MAX} Zeichen."
TEXT_NAME_ZEICHEN = "Der Anzeigename darf keine Steuerzeichen und keines dieser Zeichen enthalten: < > & \" '"
TEXT_PASSWORT_REGELN = "Mindestens {min} Zeichen{mit}."
TEXT_PASSWORT_MIT = ", mit {arten}"
TEXT_PASSWORT_ARTEN = {"gross": "Großbuchstaben", "klein": "Kleinbuchstaben", "zahl": "Zahl", "sonder": "Sonderzeichen"}
TEXT_GROSS_UND_KLEIN = "Groß- und Kleinbuchstaben"
TEXT_PASSWORT_LAENGE = f"Die Mindestlänge braucht eine ganze Zahl von 1 bis {PASSWORT_LAENGE_MAX}."
TEXT_PASSWORT_UNGLEICH = "Die beiden Passwörter sind verschieden."
TEXT_CODE_HINWEIS = "Noch kein Passwort? Dann hier den Einmal-Code eingeben. Den bekommst du von einer Person, die hier verwaltet."
TEXT_JSON = "Content-Type application/json erwartet"
TEXT_UNGUELTIG = "Ungültige Anfrage"
TEXT_ZU_GROSS = "Anfrage zu groß (höchstens 8 MB)"
TEXT_NICHT_ERREICHBAR = "Der Dienst startet gerade. Bitte gleich noch einmal versuchen."
TEXT_BESCHAEFTIGT = "Gerade viel zu tun. Bitte gleich noch einmal versuchen."
TEXT_NUR_LESEN = "Hier geht nur Lesen."
TEXT_INTERN_TOKEN = "Für diesen Anschluss fehlt das Token (Authorization: Bearer, siehe ANMELDEDIENST_INTERN_TOKEN)."
TEXT_INTERN = "Interner Fehler"
LOG_SMTP_KAPUTT = "Anmeldedienst: E-Mail-Versand aus: {grund}"
LOG_SMTP_AUS = "Anmeldedienst: E-Mail-Versand ausgeschaltet"
LOG_VORLAGEN = "Anmeldedienst: SMTP-Vorlagen in {datei} nicht gelesen ({grund}), sie fehlen in der Auswahl."
TEXT_VORLAGE = "Vorlage ungültig: {feld}"
LOG_MAIL_AN = "Anmeldedienst: E-Mail-Versand eingerichtet ({art} zu {host}:{port})"
LOG_MAIL_FEHLER = "Anmeldedienst: E-Mail nicht verschickt ({fehler})"
LOG_AUSSTEHEND_VOLL = "Anmeldedienst: zu viele Anlagen warten auf ihre Bestätigung, neue Anlage ohne Mail verworfen"
LOG_ANLAGE_MAILS_VOLL = "Anmeldedienst: Grenze für Bestätigungsmails je Stunde erreicht, neue Anlage ohne Mail verworfen"
LOG_MAIL_VOLL = "Anmeldedienst: zu viele E-Mails auf einmal, ein Auftrag verworfen"
TEXT_SMTP_ART = "Die Verschlüsselung muss SSL/TLS oder STARTTLS sein."
TEXT_SMTP_HOST = "Der SMTP-Server braucht einen Namen oder eine IP-Adresse, ohne https://, Pfad und Leerzeichen."
TEXT_SMTP_PORT = f"Der Port muss {', '.join(map(str, sorted(SMTP_PORTE)[:-1]))} oder {max(SMTP_PORTE)} sein."
TEXT_SMTP_ZIEL = "Dieser SMTP-Server ist nicht erlaubt: nicht dieser Rechner, keine Link-Local- oder Multicast-Adresse."
TEXT_SMTP_BENUTZER = f"Der Benutzer darf höchstens {VORLAGE_TEXT_MAX} Zeichen haben, ohne Zeilenumbruch."
TEXT_SMTP_ABSENDER = "Absender fehlt oder ist keine E-Mail-Adresse (leer: der Benutzer, wenn er eine Adresse ist)."
TEXT_SMTP_PASSWORT = f"Das Passwort darf höchstens {SMTP_PASSWORT_MAX} Zeichen haben, ohne Zeilenumbruch."
TEXT_SMTP_PASSWORT_NEU = "Server, Port, Verschlüsselung oder Benutzer geändert: Bitte das Passwort neu eintragen."
TEXT_SMTP_PASSWORT_KAPUTT = "Das gespeicherte Passwort lässt sich nicht mehr lesen. Bitte das Passwort neu eintragen."
TEXT_SMTP_DATEI_KAPUTT = "Die gespeicherte Einrichtung ist nicht lesbar. Bitte die Angaben neu speichern."
TEXT_SMTP_OHNE_AES = "Auf diesem Server fehlt die Verschlüsselung (OpenSSL). Das Passwort lässt sich nicht sicher speichern."
TEXT_BASIS = "Die öffentliche Adresse muss mit https:// beginnen, ohne Pfad, Abfrage und Benutzer (z. B. https://zeit.example)."
TEXT_LINK_UNGUELTIG = "Dieser Link gilt nicht (mehr): abgelaufen, schon benutzt oder unvollständig."
TEXT_VERGESSEN_GESENDET = ("Wenn es zu dieser Angabe ein Konto mit bestätigter E-Mail-Adresse gibt, ist eine Mail mit einem Link unterwegs. "
                           f"Er gilt {ZURUECKSETZEN_DAUER // 60} Minuten. Bitte auch im Spam-Ordner nachsehen.")
TEXT_PASSWORT_GEAENDERT = "Dein Passwort ist geändert. Angemeldete Browser und Geräte müssen sich neu anmelden."
TITEL_VERGESSEN = "Passwort vergessen"
TITEL_BESTAETIGEN = "Konto bestätigen"
TEXT_BESTAETIGEN_KONTO = ("Fast fertig: Gib zur Sicherheit das Passwort ein, das du beim Neu anlegen gewählt hast. Dann ist dein Konto aktiv, "
                          "und du bist angemeldet.")
KNOPF_BESTAETIGEN_KONTO = "Konto bestätigen und anmelden"
TEXT_BESTAETIGEN_MAIL = "Gib zur Sicherheit dein Passwort ein. Dann gilt deine neue E-Mail-Adresse."
KNOPF_BESTAETIGEN_MAIL = "E-Mail-Adresse bestätigen"
TEXT_MAIL_BESTAETIGT = "Deine neue E-Mail-Adresse gilt jetzt, auch zum Anmelden."
TEXT_ERNEUT_WARTEN = f"Gerade ist schon ein Link unterwegs. Ein neuer geht frühestens nach {ERNEUT_NACH // 60} Minuten."
BETREFF_MAIL_NEU = "Zeiterfassung: neue E-Mail-Adresse bestätigen"
MAIL_NEU = string.Template("""Hallo,

du möchtest diese E-Mail-Adresse für die Zeiterfassung nutzen. Bitte bestätige sie über diesen Link:

$link

Der Link gilt $stunden Stunden und nur einmal. Warst du das nicht, ignoriere diese Mail; dann bleibt alles, wie es ist.
""")
TEXT_KEIN_VERSAND = "Der E-Mail-Versand ist nicht eingerichtet."
TEXT_TESTMAIL_WARTEN = f"Gerade ist eine Test-Mail unterwegs. Die nächste geht nach {int(TESTMAIL_ABSTAND)} Sekunden."
TEXT_TESTMAIL_OHNE_ADRESSE = "Für die Test-Mail braucht dein Konto eine bestätigte E-Mail-Adresse."
TEXT_TESTMAIL_FEHLER = "Der SMTP-Server hat die Test-Mail nicht angenommen. Einzelheiten stehen im Protokoll des Containers."
BETREFF_TESTMAIL = "Zeiterfassung: Test-Mail"
MAIL_TEST = string.Template("""Hallo $name,

das ist die Test-Mail aus der Verwaltung der Zeiterfassung. Der E-Mail-Versand funktioniert.
""")
TEXT_MAIL_PFLICHT = "Bitte eine E-Mail-Adresse eingeben: Dorthin kommt der Link, mit dem du dein Konto bestätigst."
TEXT_NEU_GESENDET = ("Fast geschafft: Wir haben eine Mail an {mail} geschickt, falls die Adresse noch nicht verwendet wird. Bitte den Link darin "
                     f"innerhalb von {BESTAETIGEN_DAUER // 3600} Stunden öffnen; erst dann ist dein Konto aktiv. Bitte auch im Spam-Ordner nachsehen.")
BETREFF_BESTAETIGEN = "Zeiterfassung: E-Mail-Adresse bestätigen"
MAIL_BESTAETIGEN = string.Template("""Hallo,

bitte bestätige deine E-Mail-Adresse für die Zeiterfassung. Erst danach ist dein Konto aktiv:

$link

Der Link gilt $stunden Stunden und nur einmal. Hast du dich nicht angemeldet, ignoriere diese Mail; dann entsteht kein Konto.
""")
TITEL_ZURUECKSETZEN = "Neues Passwort"
BETREFF_ZURUECKSETZEN = "Zeiterfassung: Passwort zurücksetzen"
MAIL_ZURUECKSETZEN = string.Template("""Hallo $name,

für dein Konto bei der Zeiterfassung wurde ein neues Passwort angefordert. Über diesen Link legst du es fest:

$link

Der Link gilt $minuten Minuten und nur einmal. Hast du nichts angefordert, ignoriere diese Mail; dein Passwort bleibt dann, wie es ist.
""")
TEXT_PROXY_LEER = ("Anmeldedienst: ANMELDEDIENST_PROXY ist nicht gesetzt. Steht ein Proxy davor, seine Adresse eintragen: sonst zählen Sperren "
                   "für alle zusammen und /health nennt auch von innen nur Status und Version.")
TEXT_PROXY_FEHLT = ("Anmeldedienst: Anfragen kommen über einen Proxy, ANMELDEDIENST_PROXY ist aber nicht gesetzt. "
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
TEXT_SITZUNG_UNBEKANNT = "Diese Anmeldung gibt es nicht mehr."
LOG_GERAET_ZULETZT = "Anmeldedienst: „zuletzt aktiv“ eines Geräts nicht geschrieben ({fehler})"
TEXT_GERAET_UNGUELTIG = "Dieses Gerät ist nicht mehr angemeldet. Bitte neu anmelden."
TEXT_ZWEI_LISTEN = (f"Im Datenordner liegen {PERSONEN_DATEI} und {PERSONEN_DATEI_ALT}. Nur eine darf bleiben: "
                    "bitte die nicht benutzte beiseitelegen, dann neu starten.")
TEXT_UMZUG_FERTIG = "Umzug fertig: {liste} ist da. Nichts mehr zu tun."
TEXT_UMZUG_PROBE = "Probe: Es wird nichts geändert. Ohne --probe würde der Umzug:"
TEXT_UMZUG_PERSON = "{benutzer} ({kennung}): {alt} -> {neu} kopieren ({dateien} Dateien, {bytes} Bytes), alter Ordner bleibt"
TEXT_UMZUG_LISTE = "Personenliste mit den neuen Ordnern schreiben: {liste} (die alte bleibt liegen)"
TEXT_UMZUG_ZIEL = f"Der neue Datenordner muss ein anderer sein als der jetzige (neben {PERSONEN_DATEI_ALT} darf keine {PERSONEN_DATEI} liegen)."
TEXT_UMZUG_LAEUFT = "Der Anmeldedienst läuft noch (Anschluss {ports} belegt). Erst den Container stoppen."
LOG_INTERN_BELEGT = "Anmeldedienst: interner Anschluss {anschluss} von {kennung} nicht frei ({fehler}), interner Zugang aus"
LOG_SPERREN_NICHT_GESCHRIEBEN = "Anmeldedienst: Sperren nicht gespeichert ({fehler}); sie gelten bis zum nächsten Neustart"
LOG_ANTWORT_ABGEBROCHEN = "Anmeldedienst: Antwort der App abgebrochen ({fehler})"
LOG_ANMELDESPERRE_AUF = "Anmeldedienst: Anmeldesperre von {kennung} aufgehoben (Admin {von})"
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
<label for="benutzer">Benutzername oder E-Mail</label>
<input id="benutzer" name="benutzer" value="$benutzer" autocomplete="username" autocapitalize="none"
 spellcheck="false" maxlength="$max" required$benutzer_extra>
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
PASSWOERTER = string.Template("""<label for="passwort">Passwort</label>
<p class="hinweis" id="$regeln_id">$regeln</p>
<input id="passwort" name="passwort" type="password" autocomplete="new-password" minlength="$min" required$passwort_extra>
<label for="passwort2">Passwort wiederholen</label>
<input id="passwort2" name="passwort2" type="password" autocomplete="new-password" minlength="$min" required>
""")
FESTLEGEN = string.Template("""$meldung<p>Für $name ist noch kein Passwort festgelegt. Bitte jetzt eines festlegen.</p>
<form method="post" action="/anmelden">
<input type="hidden" name="benutzer" value="$benutzer">
<input type="hidden" name="code" value="$code">
$passwoerter<button type="submit">Passwort festlegen und anmelden</button>
</form>
<p><a href="/anmelden">Zurück zur Anmeldung</a></p>""")
NEU = string.Template("""$erste$meldung<form method="post" action="/neu">
<label for="benutzer">$benutzer_label</label>
<p class="hinweis" id="$hinweis_id">$hinweis</p>
<input id="benutzer" name="benutzer" value="$benutzer" autocomplete="username" autocapitalize="none"
 spellcheck="false" maxlength="$max" required$benutzer_extra>
<label for="anzeige">Anzeigename (freiwillig)</label>
<input id="anzeige" name="anzeige" value="$anzeige" autocomplete="nickname" maxlength="$max"$anzeige_extra>
<label for="mail">$mail_label</label>
<input id="mail" name="mail" type="email" value="$mail" autocomplete="email" autocapitalize="none"
 spellcheck="false" maxlength="$max"$mail_extra>
$passwoerter<button type="submit">$knopf</button>
</form>
$zurueck""")
ZURUECK = '<p><a href="/anmelden">Zurück zur Anmeldung</a></p>'
MAIL_FREIWILLIG = "E-Mail-Adresse (freiwillig, zum Anmelden)"
MAIL_PFLICHT = "E-Mail-Adresse (dorthin kommt der Link zum Bestätigen)"
KNOPF_NEU, KNOPF_NEU_MAIL = "Anlegen und anmelden", "Anlegen und Link schicken"
VERGESSEN_LINK = '<p><a href="/passwort-vergessen">Passwort vergessen?</a></p>\n'
VERGESSEN = string.Template("""$meldung<p>Gib deinen Benutzernamen oder deine E-Mail-Adresse ein. Hat dein Konto eine bestätigte E-Mail-Adresse,
schicken wir dorthin einen Link für ein neues Passwort.</p>
<form method="post" action="/passwort-vergessen">
<label for="benutzer">Benutzername oder E-Mail</label>
<input id="benutzer" name="benutzer" value="$benutzer" autocomplete="username" autocapitalize="none"
 spellcheck="false" maxlength="$max" required$benutzer_extra>
<button type="submit">Link schicken</button>
</form>
""" + ZURUECK)
VERGESSEN_GESENDET = f'<p role="status">{TEXT_VERGESSEN_GESENDET}</p>\n' + ZURUECK
ZURUECKSETZEN = string.Template(f"""$meldung<p>Bitte ein neues Passwort festlegen.</p>
<form method="post" action="/{WEG_ZURUECKSETZEN}">
<input type="hidden" name="{LINK_FELD}" value="$token">
$passwoerter<button type="submit">Passwort speichern</button>
</form>
""" + ZURUECK)
BESTAETIGEN = string.Template(f"""$meldung<p>$text</p>
<form method="post" action="/{WEG_BESTAETIGEN}">
<input type="hidden" name="{LINK_FELD}" value="$token">
<label for="passwort">Passwort</label>
<input id="passwort" name="passwort" type="password" autocomplete="current-password" required$passwort_extra>
<button type="submit">$knopf</button>
</form>
""")
MAIL_BESTAETIGT = f'<p role="status">{TEXT_MAIL_BESTAETIGT}</p>\n<p><a class="knopf" href="/">Zur Zeiterfassung</a></p>'
PASSWORT_GEAENDERT = f'<p role="status">{TEXT_PASSWORT_GEAENDERT}</p>\n<p><a class="knopf" href="/anmelden">Zur Anmeldung</a></p>'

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
PASSWORT_REGELN_ID = "passwort-regeln"
# Feld, an dem eine Meldung beim Neu anlegen hängt (Fokus, aria-invalid); alle übrigen Meldungen betreffen den Benutzernamen.
# Neu anlegen ist ohne Anmeldung offen: dort heißt „vergeben“ nur „kann man nicht nehmen“ (keine Aufzählung von Namen und Adressen)
NICHT_FREI = {TEXT_BENUTZER_DOPPELT: TEXT_BENUTZER_NICHT_FREI, TEXT_MAIL_DOPPELT: TEXT_MAIL_NICHT_FREI}
FEHLER_FELD = {TEXT_PASSWORT_UNGLEICH: "passwort",
               TEXT_NAME_DOPPELT: "anzeige", TEXT_NAME_LAENGE: "anzeige", TEXT_NAME_ZEICHEN: "anzeige",
               TEXT_MAIL: "mail", TEXT_MAIL_NICHT_FREI: "mail", TEXT_MAIL_PFLICHT: "mail"}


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

def personen_datei(daten: str, umbenennen: bool = True) -> str:
    """Pfad der Personenliste im Ordner daten (anmeldedienst.json). Liegt dort nur die Liste unter altem Namen (PERSONEN_DATEI_ALT), heißt sie danach
    anmeldedienst.json (os.replace, Inhalt unverändert); lässt sich der Ordner nicht ändern, gilt die alte weiter, bis er es wieder ist.
    umbenennen=False (Probe): nur den Pfad bestimmen, nichts im Ordner ändern.
    Dienst und Befehle nutzen nur diese Funktion, damit sie dieselbe Datei wählen. Ungueltig, wenn beide da sind: Raten könnte Personen verlieren."""
    neu, alt = os.path.join(daten, PERSONEN_DATEI), os.path.join(daten, PERSONEN_DATEI_ALT)
    if not os.path.exists(alt):
        return neu
    if os.path.exists(neu):
        raise Ungueltig(TEXT_ZWEI_LISTEN)
    if not umbenennen:
        return alt
    try:
        os.replace(alt, neu)
    except OSError:         # schreibgeschützter Ordner: die alte Liste gilt weiter; hat ein zweiter Prozess gerade umbenannt, die neue
        return neu if os.path.exists(neu) else alt
    return neu


def liste_lesen(pfad: str) -> dict:
    """Die ganze Liste: „personen“, „geloescht“ (IDs, die nie wieder vergeben werden), „geloescht_ordner“ (Datenordner gelöschter Personen,
    die ANMELDEDIENST_UEBERNAHME nicht wieder anlegt) und, wenn gesetzt, „neu_anlegen_offen“ und „passwort_regeln“. Fehlt die Datei, ist sie leer."""
    try:
        daten = _beharrlich(lambda: _json_datei(pfad))
    except FileNotFoundError:
        daten = {}
    for feld in ("personen", "geloescht", "geloescht_ordner"):
        daten.setdefault(feld, [])
    return daten


def _json_datei(pfad: str):
    """Inhalt einer JSON-Datei."""
    with open(pfad, encoding="utf-8") as f:
        return json.load(f)


def _beharrlich(zugriff):
    """zugriff() mit Wiederholung bei PermissionError bis LISTE_ZUGRIFF_FRIST: Windows verweigert open und os.replace, solange ein anderer
    Faden die Liste gerade liest oder ersetzt (sonst ginge in der Post still eine Anlage samt Mail verloren). -> was zugriff liefert;
    PermissionError nach der Frist."""
    ende = time.monotonic() + LISTE_ZUGRIFF_FRIST
    while True:
        try:
            return zugriff()
        except PermissionError:
            if time.monotonic() > ende:
                raise
            time.sleep(SPERRE_TAKT)


@contextlib.contextmanager
def liste_sperre(pfad: str):
    """Sperrdatei <pfad>.sperre um Lesen-Ändern-Schreiben der Liste, auch zwischen Prozessen (Dienst und Befehle per docker exec).
    Wartet, bis sie frei ist; eine Sperre älter als SPERRE_ALT entfernt sie (Rest eines abgestürzten Prozesses). Nie verschachteln:
    Der Thread würde auf sich selbst warten. Fehler: OSError, wenn die Sperre nicht anzulegen ist."""
    sperre = pfad + SPERRE_ENDUNG
    os.makedirs(os.path.dirname(os.path.abspath(pfad)), mode=ORDNER_RECHTE, exist_ok=True)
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
    os.makedirs(ordner, mode=ORDNER_RECHTE, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=ordner, prefix="." + os.path.splitext(os.path.basename(pfad))[0] + "-")   # .anmeldedienst-… bzw. .sitzungen-…
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(daten, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())
        _beharrlich(lambda: os.replace(temp, pfad))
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


def passwort_regeln(liste: dict) -> dict:
    """Die geltenden Passwort-Regeln aus der Personenliste: je Wert der eingestellte, wenn gültig (min ganze Zahl 1 bis PASSWORT_LAENGE_MAX,
    Zeichenarten true/false), sonst der Wert ab Werk. -> {"min", "gross", "klein", "zahl", "sonder"}."""
    roh = liste.get(PASSWORT_REGELN)
    roh = roh if isinstance(roh, dict) else {}
    return {feld: roh[feld] if _regelwert_gueltig(feld, roh.get(feld)) else werk for feld, werk in PASSWORT_REGELN_WERK.items()}


def _regelwert_gueltig(feld: str, wert) -> bool:
    """Ist wert ein erlaubter Wert für die Regel feld? min: int (kein bool) von 1 bis PASSWORT_LAENGE_MAX, sonst genau true oder false."""
    if feld == "min":
        return type(wert) is int and 1 <= wert <= PASSWORT_LAENGE_MAX
    return isinstance(wert, bool)


def passwort_regeln_text(regeln: dict) -> str:
    """Die Regeln kurz und deutsch, etwa „Mindestens 12 Zeichen, mit Groß- und Kleinbuchstaben, Zahl und Sonderzeichen.“"""
    arten = [TEXT_PASSWORT_ARTEN[a] for a in PASSWORT_ZEICHENARTEN if regeln[a]]
    if regeln["gross"] and regeln["klein"]:
        arten[:2] = [TEXT_GROSS_UND_KLEIN]
    mit = TEXT_PASSWORT_MIT.format(arten=" und ".join(filter(None, (", ".join(arten[:-1]), arten[-1])))) if arten else ""
    return TEXT_PASSWORT_REGELN.format(min=regeln["min"], mit=mit)


def passwort_gueltig(passwort: str, regeln: dict = PASSWORT_REGELN_WERK) -> None:
    """Prüft ein neues Passwort gegen die Regeln (Länge, je eingeschaltete Zeichenart mindestens ein Zeichen; Sonderzeichen ist alles außer
    Buchstaben und Ziffern). Wiederholungen und angehängte Zahlen sind erlaubt. Gespeicherte Passwörter prüft es nie.
    Fehler: Ungueltig mit passwort_regeln_text."""
    if len(passwort) < regeln["min"] or not all(any(map(pruefe, passwort)) for art, pruefe in PASSWORT_ZEICHENARTEN.items() if regeln[art]):
        raise Ungueltig(passwort_regeln_text(regeln))


def neues_passwort(eins: str, zwei: str, regeln: dict = PASSWORT_REGELN_WERK) -> str:
    """Zweimal eingegebenes neues Passwort: gleich und nach den Regeln erlaubt (passwort_gueltig), sonst Ungueltig. -> das Passwort."""
    if eins != zwei:
        raise Ungueltig(TEXT_PASSWORT_UNGLEICH)
    passwort_gueltig(eins, regeln)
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
    """Anzeigenamen stehen in der Verwaltung und beim Abmelden: keiner darf doppelt vorkommen (auch nicht in anderer Schreibweise). ausser: ID der Person selbst."""
    if any(_vergleichbar(p["anzeigename"]) == _vergleichbar(name) and p["kennung"] != ausser for p in personen):
        raise Ungueltig(TEXT_NAME_DOPPELT)


def _vergleichbar(name: str) -> str:
    """Name zum Vergleichen: Unicode-Normalform NFKC und ohne Groß/klein (Vollbreite, ß/ss und zusammengesetzte Umlaute sehen gleich aus)."""
    return unicodedata.normalize("NFKC", unicodedata.normalize("NFKC", name).casefold())


def mail_pruefen(mail) -> str:
    """Freiwillige E-Mail-Adresse zum Anmelden, vergleichbar gemacht (_vergleichbar: klein, Vollbreite und andere Unicode-Varianten wie ASCII).
    Leer: keine Adresse. Sonst Form BENUTZER_MAIL, höchstens BENUTZER_MAX Zeichen, nie in Form einer ID. Kein Text oder Regelverstoß: Ungueltig."""
    if not isinstance(mail, str):
        raise Ungueltig(TEXT_MAIL)
    mail = _vergleichbar(mail.strip())
    if mail and (len(mail) > BENUTZER_MAX or not BENUTZER_MAIL.fullmatch(mail) or ID_MUSTER.fullmatch(mail)):
        raise Ungueltig(TEXT_MAIL)
    return mail


def _anmeldenamen(person: dict) -> set:
    """Die Namen, mit denen sich die Person anmeldet: Benutzername und, wenn gesetzt, E-Mail-Adresse (vergleichbar gemacht).
    Ein von Hand in die Liste geschriebenes mail, das kein Text ist, zählt nicht (sonst scheiterte jede Anmeldung aller Personen)."""
    mail = person.get("mail")
    return {person["benutzer"], _vergleichbar(mail) if isinstance(mail, str) and mail else person["benutzer"]}


def _anmeldename_frei(personen: list, namen: set, text: str, ausser: str = "") -> None:
    """Keiner der namen ist Benutzername oder E-Mail-Adresse einer anderen Person (sonst träfe eine Anmeldung zwei Personen).
    ausser: ID der Person selbst. Sonst Ungueltig(text)."""
    if any(namen & _anmeldenamen(p) for p in personen if p["kennung"] != ausser):
        raise Ungueltig(text)


def mail_pflicht(mail) -> str:
    """Adresse, die es geben muss (Neu anlegen mit E-Mail-Versand): gültig (mail_pruefen) und nicht leer, sonst Ungueltig(TEXT_MAIL_PFLICHT).
    Ob sie frei ist, prüft erst die Post (keine Aufzählung)."""
    adresse = mail_pruefen(mail)
    if not adresse:
        raise Ungueltig(TEXT_MAIL_PFLICHT)
    return adresse


def neue_mail(personen: list, mail, ausser: str = "") -> str:
    """E-Mail-Adresse einer Person: gültig (mail_pruefen) und frei (_anmeldename_frei). -> die Adresse, "" für keine; Ungueltig bei Regelverstoß."""
    mail = mail_pruefen(mail)
    if mail:
        _anmeldename_frei(personen, {mail}, TEXT_MAIL_DOPPELT, ausser)
    return mail


def anmeldename(eingabe) -> str:
    """Eingegebener Name (Benutzername, E-Mail-Adresse oder ID) zum Suchen und als Sperrschlüssel: ohne Leerraum am Rand, vergleichbar
    (_vergleichbar). Kein Text oder länger als EINGABE_MAX: "" (trifft niemanden, die Normalform rechnet nie über langen Eingaben)."""
    if not isinstance(eingabe, str) or len(eingabe) > EINGABE_MAX:
        return ""
    return _vergleichbar(eingabe.strip())


def person_zum_namen(personen: list, name: str):
    """Die Person zum Namen aus anmeldename: ID, Benutzername oder E-Mail-Adresse; None ohne Treffer. Die ID gewinnt: Ein alter Benutzername,
    der wie die ID einer anderen Person aussieht, trifft nie diese Person."""
    if not name:
        return None
    return (next((p for p in personen if p["kennung"] == name), None)
            or next((p for p in personen if name in _anmeldenamen(p)), None))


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
    _anmeldename_frei(personen, {name}, TEXT_BENUTZER_DOPPELT)
    anzeigename = name_pruefen(anzeige.strip() or name)
    _name_frei(personen, anzeigename)
    return name, anzeigename


def person_anlegen(pfad: str, benutzer: str, ordner: str, passwort, anzeige: str = "", port: int = None, runden: int = RUNDEN,
                   intern: int = None, kennung: str = None, belegt: frozenset = frozenset(), admin: bool = None, einmal_hash: str = None,
                   mail: str = "", bestaetigt: bool = False) -> dict:
    """Legt eine Person an (ID im Feld „kennung“, neu erzeugt, wenn nicht gegeben). Benutzername eindeutig, Anzeigename Vorgabe = ganzer Benutzername,
    Datenordner absolut und noch keiner anderen Person zugeordnet, höchstens MAX_PERSONEN. passwort None: erst beim ersten Anmelden festlegen.
    intern: optionaler Anschluss ohne Anmeldung (z. B. für Home Assistant), darf keinen anderen Anschluss doppeln.
    belegt: weitere Anschlüsse, die nicht in der Liste stehen (laufende Dienste schon gelöschter Personen).
    admin: True/False ausdrücklich; None = Admin nur, wenn es die erste Person ist (sonst gäbe es niemanden, der verwaltet).
    einmal_hash: nur mit passwort None, sha256 des Einmal-Codes, ohne den sich das Passwort nicht festlegen lässt (Wiederherstellen).
    mail: freiwillige E-Mail-Adresse zum Anmelden (neue_mail); bestaetigt: sie ist per Link bestätigt (mail_bestaetigt).
    passwort darf auch der fertige Hash sein (dict aus passwort_hash, aufbewahrt bis zur Bestätigung per Mail). -> die neue Person; Ungueltig bei Regelverstoß."""
    if isinstance(passwort, str):
        passwort_gueltig(passwort, passwort_regeln(liste_lesen(pfad)))
    geheim = ({"passwort_offen": True} if passwort is None else dict(passwort) if isinstance(passwort, dict)
              else passwort_hash(passwort, runden))       # rechnen vor der Sperre: sie hält nur kurz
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
        adresse = neue_mail(personen, mail)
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
        if adresse:
            person["mail"] = adresse
            _merker(person, FELD_MAIL_BESTAETIGT, bestaetigt)
        if admin or (admin is None and not personen):
            person["admin"] = True
        personen.append(person)
        return person
    return _liste_aendern(pfad, anlegen)


def _uebernahme_eintrag(eintrag: str, wurzeln: list) -> tuple:
    """Ein Eintrag von ANMELDEDIENST_UEBERNAHME „benutzer=ordner[@anschluss][!admin]“ -> (benutzer, ordner, interner Anschluss oder None, admin).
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
    """ANMELDEDIENST_UEBERNAHME beim Start: legt jeden Benutzer, den es noch nicht gibt, wie „person-anlegen … --passwort-beim-ersten-login“ an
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
    os.makedirs(ziel, mode=ORDNER_RECHTE, exist_ok=True)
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
    passwort_gueltig(passwort, passwort_regeln(liste_lesen(pfad)))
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
        _passwort_ersetzen(person, neu)
    return _aendern(pfad, kennung, aendern)


def _passwort_ersetzen(person: dict, neu: dict) -> None:
    """Trägt den fertigen Hash ein; offener Merker, Einmal-Code und ein Link „Passwort vergessen“ fallen weg (jedes neue Passwort entwertet ihn),
    ebenso die Geräte: ihre Schlüssel gelten mit dem neuen Salz ohnehin nicht mehr, Art und „zuletzt aktiv“ bleiben so nicht länger liegen."""
    for feld in ("passwort_offen", "einmal_hash", "einmal_bis", FELD_ZURUECKSETZEN, "geraete"):
        person.pop(feld, None)
    person.update(neu)


def passwort_per_link(pfad: str, token: str, neu: dict) -> dict:
    """Neues Passwort (fertiger Hash) über den Link „Passwort vergessen“: geprüft auf der frisch gelesenen Liste (person_zum_link, nicht gesperrt).
    Danach gilt der Link nicht mehr, das neue Salz beendet Sitzungen, Geräte-Schlüssel und die Marke „bekannter Browser“. -> die Person;
    Ungueltig(TEXT_LINK_UNGUELTIG), wenn der Link nicht (mehr) gilt."""
    def aendern(daten):
        """Unter der Sperrdatei: Person zum Link suchen und das Passwort ersetzen."""
        person = person_zum_link(daten["personen"], FELD_ZURUECKSETZEN, token)
        if person is None or person.get("gesperrt"):
            raise Ungueltig(TEXT_LINK_UNGUELTIG)
        _passwort_ersetzen(person, neu)
        return person
    return _liste_aendern(pfad, aendern)


def link_neu() -> tuple:
    """Neuer Link-Token (LINK_BYTES Zufall) -> (Token für die Mail, sha256 für die Liste). Gespeichert wird nur der Hash."""
    token = secrets.token_urlsafe(LINK_BYTES)
    return token, schluessel_hash(token)


def link_felder(link_hash: str, dauer: int) -> dict:
    """Eintrag eines Links in der Person: sha256 und Frist (jetzt plus dauer, Sekunden seit 1970)."""
    return {"hash": link_hash, "bis": int(time.time()) + dauer}


def gueltige_links(eintrag) -> list:
    """Die noch gültigen Links eines Feldes: ein Objekt {"hash", "bis"} (alte Listen, FELD_LINK, FELD_MAIL_NEU) oder eine Liste davon
    (FELD_ZURUECKSETZEN seit N5). Alles andere zählt nicht."""
    jetzt = time.time()
    return [link for link in (eintrag if isinstance(eintrag, list) else [eintrag])
            if isinstance(link, dict) and isinstance(link.get("hash"), str) and link.get("bis", 0) > jetzt]


def person_zum_link(personen: list, feld: str, token) -> dict:
    """Die Person, deren Link im Feld feld zum token passt und noch gilt (gueltige_links, zeitkonstant verglichen), sonst None. Ein token
    ohne die Form eines Links trifft nie (kein Hash über beliebige Eingaben)."""
    if not isinstance(token, str) or not GERAET_SCHLUESSEL.fullmatch(token):
        return None
    h = schluessel_hash(token)
    return next((p for p in personen if any(hmac.compare_digest(link["hash"], h) for link in gueltige_links(p.get(feld)))), None)


def _ausstehende(daten: dict) -> list:
    """Unter der Sperrdatei: die wartenden Anlagen, deren Link noch gilt; abgelaufene fallen aus daten weg. -> die Liste in daten."""
    jetzt = time.time()
    daten[AUSSTEHEND] = [a for a in daten.get(AUSSTEHEND, []) if a.get(FELD_LINK, {}).get("bis", 0) > jetzt]
    return daten[AUSSTEHEND]


def _ausstehend_einloesen(daten: dict, token: str):
    """Unter der Sperrdatei: nimmt die wartende Anlage zum Link heraus (gilt damit nur einmal), dazu alle anderen mit derselben Adresse
    (N4: wer zuerst bestätigt, bekommt sie). -> die Anlage oder None."""
    offen = _ausstehende(daten)
    eintrag = person_zum_link(offen, FELD_LINK, token)
    if eintrag is not None:
        offen[:] = [a for a in offen if a["mail"] != eintrag["mail"]]
    return eintrag


def _ausstehend_fehlversuch(daten: dict, token: str) -> None:
    """Unter der Sperrdatei: falsches Passwort am Link einer wartenden Anlage zählt in ihr mit; ab MAIL_NEU_FEHLER_MAX ist sie verworfen
    (sonst ließe sich ein abgefangener Link über viele Adressen hinweg gegen das Passwort durchprobieren, sperre_link zählt nur je Adresse)."""
    offen = _ausstehende(daten)
    eintrag = person_zum_link(offen, FELD_LINK, token)
    if eintrag is None:
        return
    eintrag["fehler"] = eintrag.get("fehler", 0) + 1
    if eintrag["fehler"] >= MAIL_NEU_FEHLER_MAX:
        offen.remove(eintrag)


def _still(arbeit) -> None:
    """Führt arbeit() in der Post aus; ein Fehler kommt nur als Art ins Protokoll (die Antwort ist längst gesendet, die Post läuft weiter)."""
    try:
        arbeit()
    except Exception as e:
        melden_gedrosselt(LOG_MAIL_FEHLER.format(fehler=type(e).__name__))


def mail_ziel(person) -> bool:
    """Darf an die Person eine Mail gehen? Nur mit bestätigter Adresse (mail_bestaetigt) und nicht gesperrt."""
    return bool(person and person.get("mail") and person.get(FELD_MAIL_BESTAETIGT) and not person.get("gesperrt"))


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
    """Notausgang: nimmt einen Ordner aus „geloescht_ordner“, damit ANMELDEDIENST_UEBERNAHME ihn wieder anlegt. Ungueltig, wenn er dort nicht steht."""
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
        _anmeldename_frei(personen, {benutzer}, TEXT_BENUTZER_DOPPELT, ausser=kennung)
        if person["anzeigename"] == person["benutzer"]:
            _name_frei(personen, benutzer, ausser=kennung)
            person["anzeigename"] = benutzer
        person["benutzer"] = benutzer
    return _aendern(pfad, kennung, aendern)


def mail_setzen(pfad: str, kennung: str, mail, bestaetigt: bool = False) -> dict:
    """Neue E-Mail-Adresse zum Anmelden (neue_mail: gültig, über alle Benutzernamen und Adressen eindeutig); leer nimmt sie weg.
    bestaetigt: Die Adresse gilt als bestätigt (Merker mail_bestaetigt, nur dorthin gehen Mails „Passwort vergessen“); sonst fällt der Merker weg.
    -> die geänderte Person; Ungueltig bei Regelverstoß oder unbekannter ID."""
    def aendern(person, personen):
        """Setzt oder entfernt das Feld mail und den Merker auf der frisch gelesenen Liste."""
        adresse = neue_mail(personen, mail, ausser=kennung)
        if adresse:
            person["mail"] = adresse
        else:
            person.pop("mail", None)
        _merker(person, FELD_MAIL_BESTAETIGT, bestaetigt and bool(adresse))
        person.pop(FELD_MAIL_NEU, None)                         # ein älterer Link an eine andere Adresse gilt nicht mehr
        person.pop(FELD_ZURUECKSETZEN, None)                    # ein Link „Passwort vergessen“ an die alte Adresse auch nicht
    return _aendern(pfad, kennung, aendern)


def mail_neu_vormerken(pfad: str, kennung: str, mail, link_hash: str) -> str:
    """Neue eigene Adresse mit E-Mail-Versand: nur die Form wird geprüft (mail_pruefen), ob sie frei ist, erst beim Versand (mail_frei) und beim
    Link (mail_neu_bestaetigen); so verrät die Antwort nicht, ob es die Adresse gibt. Gültig erst nach dem Link (FELD_MAIL_NEU, BESTAETIGEN_DAUER);
    bis dahin bleibt die alte. Ein neuer Link frühestens ERNEUT_NACH nach dem letzten, geprüft auf der frisch gelesenen Person (N1: sonst kämen
    gleichzeitige Anfragen alle durch). -> die neue Adresse; Ungueltig(TEXT_ERNEUT_WARTEN) zu früh, Ungueltig(TEXT_MAIL) ohne gültige Form."""
    def aendern(person, _personen):
        """Unter der Sperrdatei: Wartezeit und Form prüfen, dann die neue Adresse mit dem Link merken (ein älterer gilt nicht mehr)."""
        if (person.get(FELD_MAIL_NEU) or {}).get("gesendet", 0) + ERNEUT_NACH > time.time():
            raise Ungueltig(TEXT_ERNEUT_WARTEN)
        adresse = mail_pruefen(mail)
        if not adresse:
            raise Ungueltig(TEXT_MAIL)
        person[FELD_MAIL_NEU] = {"adresse": adresse, **link_felder(link_hash, BESTAETIGEN_DAUER), "gesendet": int(time.time())}
    return _aendern(pfad, kennung, aendern)[FELD_MAIL_NEU]["adresse"]


def mail_neu_fehlversuch(pfad: str, kennung: str) -> None:
    """Falsches Passwort am Link der neuen Adresse: zählt im Eintrag FELD_MAIL_NEU mit; ab MAIL_NEU_FEHLER_MAX ist die Adresse verworfen
    (sonst ließe sich ein abgefangener Link über viele Adressen hinweg gegen das Passwort durchprobieren)."""
    def aendern(person, _personen):
        """Unter der Sperrdatei: Zähler erhöhen, an der Grenze die vorgemerkte Adresse entfernen."""
        neu = person.get(FELD_MAIL_NEU)
        if not isinstance(neu, dict):
            return
        neu["fehler"] = neu.get("fehler", 0) + 1
        if neu["fehler"] >= MAIL_NEU_FEHLER_MAX:
            person.pop(FELD_MAIL_NEU)
    _aendern(pfad, kennung, aendern)


def mail_frei(pfad: str, mail: str, kennung: str) -> bool:
    """Gehört die Adresse noch keiner anderen Person als kennung (als Benutzername oder Adresse)? Nur für die Post vor dem Versand."""
    try:
        neue_mail(personen_lesen(pfad), mail, ausser=kennung)
    except Ungueltig:
        return False
    return True


def mail_neu_bestaetigen(pfad: str, token: str) -> dict:
    """Link an die neue Adresse: Sie wird die Adresse der Person (bestätigt), wenn sie noch frei ist. -> die Person;
    Ungueltig(TEXT_LINK_UNGUELTIG), wenn der Link nicht (mehr) gilt oder die Person gesperrt ist, sonst Ungueltig wie bei neue_mail."""
    def aendern(daten):
        """Unter der Sperrdatei: Person zum Link suchen, Adresse erneut prüfen und setzen."""
        person = person_zum_link(daten["personen"], FELD_MAIL_NEU, token)
        if person is None or person.get("gesperrt"):
            raise Ungueltig(TEXT_LINK_UNGUELTIG)
        person["mail"] = neue_mail(daten["personen"], person.pop(FELD_MAIL_NEU)["adresse"], ausser=person["kennung"])
        person[FELD_MAIL_BESTAETIGT] = True
        person.pop(FELD_ZURUECKSETZEN, None)                    # ein Link an die alte Adresse gilt nicht mehr
        return person
    return _liste_aendern(pfad, aendern)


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


def geraet_anlegen(pfad: str, kennung: str, name: str, salz: str, art: str = ART_APP_SONST) -> tuple:
    """Neuer Geräte-Schlüssel für die Person, gebunden an ihr Salz bei der Prüfung des Passworts. Gespeichert wird nur sein sha256;
    höchstens GERAETE_MAX je Person (das älteste fällt weg). PasswortGeaendert, wenn sich Passwort oder Sperre seit der Prüfung geändert haben.
    art: grobe Art (ART_APP). -> (Schlüssel, Geräte-ID)."""
    schluessel = secrets.token_urlsafe(32)
    neu = {"id": uuid.uuid4().hex, "name": name, "hash": schluessel_hash(schluessel), "salz": salz, "seit": time.strftime(ZEIT_FORMAT), "art": art}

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


def geraete_leeren(pfad: str, kennung: str) -> None:
    """Entfernt alle Geräte der Person; ihre Schlüssel gelten sofort nicht mehr. Ungueltig, wenn es die Person nicht gibt."""
    def aendern(person, _personen):
        """Nimmt die Geräteliste weg."""
        person.pop("geraete", None)
    _aendern(pfad, kennung, aendern)


def geraet_zuletzt_setzen(pfad: str, kennung: str, geraet_id: str, zeit: int) -> None:
    """Trägt „zuletzt aktiv“ (Unix-Zeit) beim Gerät ein; ist es inzwischen weg, bleibt alles, wie es ist."""
    def aendern(person, _personen):
        """Setzt das Feld beim Gerät mit dieser ID, falls es noch da ist."""
        for g in person.get("geraete", []):
            if g["id"] == geraet_id:
                g["zuletzt"] = zeit
    _aendern(pfad, kennung, aendern)


def art_aus_ua(ua: str) -> str:
    """Art einer Browser-Sitzung grob aus dem User-Agent, z. B. „Browser · Chrome · Windows“: nur Namen aus UA_BROWSER und UA_SYSTEM, nie der Rohtext."""
    teile = [next((name for merkmal, name in liste if merkmal in ua), "") for liste in (UA_BROWSER, UA_SYSTEM)]
    return " · ".join([ART_BROWSER, *filter(None, teile)])


def zeit_text(zeit: float) -> str:
    """Unix-Zeit als Text für die Liste „Angemeldete Geräte“ (ZEIT_FORMAT, Ortszeit)."""
    return time.strftime(ZEIT_FORMAT, time.localtime(zeit))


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


def sitzungen_laden(pfad: str, angaben: dict = None) -> dict:
    """Sitzungen aus der Datei: {sha256: (kennung, salz, ablauf, beginn)}, ohne abgelaufene und ohne ungültige Einträge,
    je Person höchstens SITZUNGEN_JE_PERSON (die neuesten). Fehlt die Datei oder ist sie kaputt: leer (kein Absturz).
    angaben: dict, das die gültigen Zusatzfelder (SITZUNG_ANGABEN) der behaltenen Sitzungen bekommt; ältere Dateien haben keine."""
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
    sitzungen = _je_person_begrenzen(sitzungen)
    if angaben is not None:
        angaben.update({k: {f: daten[k][f] for f in SITZUNG_ANGABEN} for k in sitzungen if _sitzung_angaben_gueltig(daten[k])})
    return sitzungen


def _sitzung_angaben_gueltig(eintrag: dict) -> bool:
    """Haben die Zusatzfelder einer Sitzung die richtige Form (id wie GERAET_ID, art kurzer Text, zuletzt Zahl)?"""
    zuletzt = eintrag.get("zuletzt")
    return (isinstance(eintrag.get("id"), str) and bool(GERAET_ID.fullmatch(eintrag["id"])) and isinstance(eintrag.get("art"), str)
            and len(eintrag["art"]) <= GERAET_NAME_MAX and isinstance(zuletzt, (int, float)) and not isinstance(zuletzt, bool))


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


def sitzungen_schreiben(pfad: str, sitzungen: dict, angaben: dict = None) -> None:
    """Schreibt die Sitzungen atomar und nur für den Besitzer lesbar (wie die Liste), mit ihren Zusatzfeldern aus angaben, soweit vorhanden."""
    angaben = angaben or {}
    liste_schreiben(pfad, {k: {"kennung": s[0], "salz": s[1], "ablauf": s[2], "beginn": s[3], **angaben.get(k, {})} for k, s in sitzungen.items()})


def passwort_oeffnen(pfad: str, kennung: str, einmal_hash: str) -> dict:
    """Passwort zurücksetzen: Hash und Salz fallen weg, die Person legt beim nächsten Anmelden ein neues fest, aber nur mit dem Einmal-Code
    zu einmal_hash (sonst könnte das jeder, der die Anmeldeseite erreicht). Alte Sitzungen gelten damit nicht mehr."""
    def aendern(person, _personen):
        """Löscht Hash, Salz, Runden und die Geräte (ihre Schlüssel gelten ohne Salz nicht mehr) und merkt den Einmal-Code für das neue Passwort."""
        for feld in ("salz", "hash", "runden", FELD_ZURUECKSETZEN, "geraete"):
            person.pop(feld, None)
        person.update(passwort_offen=True, **code_felder(einmal_hash))
    return _aendern(pfad, kennung, aendern)


# --- Weiterleitung -------------------------------------------------------------------------------------------------------------

def _ohne_hop(kopf: list) -> list:
    """Kopfzeilen ohne die hop-by-hop-Angaben (auch die, die Connection selbst nennt)."""
    weg = HOP_KOPF | {t.strip().lower() for n, w in kopf if n.lower() == "connection" for t in w.split(",")}
    return [(n, w) for n, w in kopf if n.lower() not in weg]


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


# --- E-Mail (N15) ---------------------------------------------------------------------------------------------------------------

def smtp_speichern(daten: str, eingabe) -> None:
    """Einrichtung aus der Verwaltung prüfen (_smtp_pruefen) und atomar nach daten/smtp.json schreiben (nur für den Besitzer lesbar).
    eingabe: {host, port, verschluesselung, benutzer, absender, basis, passwort}. Das Passwort steht dort nur verschlüsselt (_smtp_verschluesseln);
    leer behält das alte, aber nur, wenn Server, Port, Verschlüsselung und Benutzer gleich bleiben (sonst ginge es an einen anderen Server).
    Ungueltig mit dem Grund; dann bleibt die Datei, wie sie war."""
    if not isinstance(eingabe, dict):
        raise Ungueltig(TEXT_UNGUELTIG)
    neu = _smtp_pruefen({**eingabe, "art": eingabe.get("verschluesselung")})
    passwort = eingabe.get("passwort", "")
    if not isinstance(passwort, str) or len(passwort) > SMTP_PASSWORT_MAX or _steuerzeichen(passwort):
        raise Ungueltig(TEXT_SMTP_PASSWORT)
    pfad = os.path.join(daten, SMTP_DATEI)
    with liste_sperre(pfad):
        if passwort:
            neu["passwort"] = _smtp_verschluesseln(daten, passwort, neu)
        else:
            alt = _smtp_datei_lesen(pfad)
            if isinstance(alt, dict) and "passwort" in alt:
                if any(alt.get(k) != neu[k] for k in SMTP_KOPF_FELDER):
                    raise Ungueltig(TEXT_SMTP_PASSWORT_NEU)
                neu["passwort"] = alt["passwort"]
        liste_schreiben(pfad, neu)
    print(LOG_MAIL_AN.format(art=neu["art"], host=neu["host"], port=neu["port"]), flush=True)


def smtp_passwort_entfernen(daten: str) -> None:
    """Entfernt das gespeicherte Passwort aus smtp.json; die übrigen Angaben bleiben. Ohne Einrichtung: nichts zu tun."""
    pfad = os.path.join(daten, SMTP_DATEI)
    with liste_sperre(pfad):
        alt = _smtp_datei_lesen(pfad)
        if isinstance(alt, dict) and "passwort" in alt:
            del alt["passwort"]
            liste_schreiben(pfad, alt)


def smtp_ausschalten(daten: str) -> None:
    """E-Mail-Versand aus: löscht smtp.json und den Schlüssel; danach alles wie ohne SMTP. Fehlt etwas davon, ist das kein Fehler."""
    pfad = os.path.join(daten, SMTP_DATEI)
    with liste_sperre(pfad):
        for datei in (pfad, os.path.join(daten, SMTP_SCHLUESSEL_DATEI)):
            with contextlib.suppress(FileNotFoundError):
                os.remove(datei)
    print(LOG_SMTP_AUS, flush=True)


def smtp_anzeige(daten: str, gelesen: tuple = None) -> dict:
    """Was die Verwaltung zeigen darf: die Angaben, „Passwort gesetzt“ ja/nein und ein Fehlertext; nie Passwort, Einmalwert oder Chiffrat.
    gelesen: schon gelesenes Ergebnis von smtp_laden (sonst liest die Funktion selbst)."""
    einst, fehler = gelesen if gelesen is not None else smtp_laden(daten)
    angaben = _smtp_angaben(_smtp_datei_lesen(os.path.join(daten, SMTP_DATEI)))
    return {"eingerichtet": angaben is not None, "host": angaben["host"] if angaben else "", "port": angaben["port"] if angaben else 0,
            "verschluesselung": angaben["art"] if angaben else "", "benutzer": angaben["benutzer"] if angaben else "",
            "absender": angaben["absender"] if angaben else "", "basis": angaben["basis"] if angaben else "",
            "passwort_gesetzt": bool(angaben and angaben["passwort"]), "fehler": fehler}


def smtp_laden(daten: str) -> tuple:
    """Die Einrichtung für mail_senden -> (dict mit host, port, art, benutzer, passwort, absender, basis, ""); ohne smtp.json (None, "").
    Ist die Datei kaputt oder passt das Passwort nicht zum Schlüssel (fehlt, falsch, Angaben verändert): (None, Text für die Verwaltung),
    also kein Versand wie ohne SMTP."""
    roh = _smtp_datei_lesen(os.path.join(daten, SMTP_DATEI))
    if roh is None:
        return None, ""
    angaben = _smtp_angaben(roh)
    if angaben is None:
        return None, TEXT_SMTP_DATEI_KAPUTT
    if not angaben["passwort"]:
        return {**angaben, "passwort": ""}, ""
    try:
        return {**angaben, "passwort": _smtp_entschluesseln(daten, angaben["passwort"], angaben)}, ""
    except Ungueltig:
        return None, TEXT_SMTP_PASSWORT_KAPUTT


def _smtp_datei_lesen(pfad: str):
    """Inhalt von smtp.json: None ohne Datei, False bei unlesbarem JSON, sonst der gelesene Wert (ungeprüft)."""
    try:
        with open(pfad, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        return False


def _smtp_angaben(roh):
    """Gelesene smtp.json geprüft -> Angaben (passwort: das gespeicherte {einmal, geheim} oder None); None, wenn sie fehlt oder ungültig ist."""
    if not isinstance(roh, dict):
        return None
    try:
        angaben = _smtp_pruefen(roh)
    except Ungueltig:
        return None
    geheim = roh.get("passwort")
    if geheim is not None and not (isinstance(geheim, dict) and all(isinstance(geheim.get(k), str) for k in ("einmal", "geheim"))):
        return None
    return {**angaben, "passwort": geheim}


def _smtp_pruefen(d: dict) -> dict:
    """Prüft host, port, art, benutzer, absender, basis -> geprüfte Angaben (Basis ohne Schrägstrich am Ende); Ungueltig mit dem Grund.
    Host wie in den Vorlagen (ohne Schema, Pfad, Leerraum, nicht gesperrt: _smtp_host_erlaubt), Port aus SMTP_PORTE, Texte ohne Steuerzeichen
    (keine Kopfzeilen oder SMTP-Befehle aus Eingaben)."""
    host, port, art, benutzer = d.get("host"), d.get("port"), d.get("art"), d.get("benutzer", "")
    if not isinstance(host, str) or not SMTP_HOST_MUSTER.fullmatch(host):
        raise Ungueltig(TEXT_SMTP_HOST)
    if not _smtp_host_erlaubt(host):
        raise Ungueltig(TEXT_SMTP_ZIEL)
    if type(port) is not int or port not in SMTP_PORTE:
        raise Ungueltig(TEXT_SMTP_PORT)
    if art not in SMTP_ARTEN:
        raise Ungueltig(TEXT_SMTP_ART)
    if not isinstance(benutzer, str) or len(benutzer) > VORLAGE_TEXT_MAX or _steuerzeichen(benutzer):
        raise Ungueltig(TEXT_SMTP_BENUTZER)
    absender = d.get("absender", "")
    if not isinstance(absender, str) or not isinstance(d.get("basis"), str):
        raise Ungueltig(TEXT_SMTP_ABSENDER if not isinstance(absender, str) else TEXT_BASIS)
    return {"host": host, "port": port, "art": art, "benutzer": benutzer.strip(), "absender": _absender(absender.strip() or benutzer.strip()),
            "basis": basis_pruefen(d["basis"])}


def _smtp_ip_erlaubt(ip: str) -> bool:
    """Darf der Versand zu dieser IP gehen (N8, gegen SSRF)? Nicht zu diesem Rechner (Loopback), Link-Local (auch Cloud-Metadaten-Adresse),
    0.0.0.0/:: und Multicast, auch nicht in IPv6 verpackt; private LAN-Adressen ja (eigenes Relay im Heimnetz). Keine IP: nein."""
    try:
        adresse = ipaddress.ip_address(ip.split("%")[0])
    except ValueError:
        return False
    if adresse.version == 6 and adresse.ipv4_mapped:
        adresse = adresse.ipv4_mapped
    return not (adresse.is_loopback or adresse.is_link_local or adresse.is_unspecified or adresse.is_multicast)


def _smtp_host_erlaubt(host: str) -> bool:
    """Beim Speichern (ohne Namensauflösung): kein „localhost“ (auch *.localhost) und keine gesperrte IP (_smtp_ip_erlaubt). Namen prüft
    _smtp_oeffnen nach der Auflösung."""
    name = host.lower().rstrip(".")
    if name == "localhost" or name.endswith(".localhost"):
        return False
    try:
        ipaddress.ip_address(name)
    except ValueError:
        return True
    return _smtp_ip_erlaubt(name)


def _datei_stand(pfad: str):
    """Merkmal einer Datei für den Zwischenspeicher (Änderungszeit, Größe, Inode) oder None, wenn sie fehlt."""
    try:
        st = os.stat(pfad)
    except OSError:
        return None
    return st.st_mtime_ns, st.st_size, st.st_ino


def _steuerzeichen(text: str) -> bool:
    """Enthält text ein Steuerzeichen (Zeilenumbruch, NUL …)?"""
    return any(unicodedata.category(z) == "Cc" for z in text)


@functools.cache
def _aes():
    """Das AES-Modul der App (app/daten/aes.py, AES-256-GCM über OpenSSL der Python-Fassung) oder None, wenn es fehlt oder nicht rechnen kann.
    Geladen über den Pfad: Der Anmeldedienst hat die App neben sich (Repo ../app, Container /app), aber nicht auf seinem Suchpfad."""
    try:
        spec = importlib.util.spec_from_file_location("zeiterfassung_aes", AES_DATEI)
        modul = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modul)
    except (OSError, ImportError):
        return None
    return modul if modul.verfuegbar() else None


def _smtp_kopf(angaben: dict) -> bytes:
    """Zusatzdaten für AES-GCM: Das Passwort gilt nur zu genau diesem Server, Port, dieser Art und diesem Benutzer."""
    return json.dumps([angaben[k] for k in SMTP_KOPF_FELDER]).encode()


def _smtp_schluessel(daten: str, anlegen: bool) -> bytes:
    """AES-Schlüssel aus daten/.smtp_schluessel (64 Hex-Zeichen). anlegen (nur beim Speichern eines neuen Passworts): fehlt er oder ist er kaputt,
    einen neuen zufälligen atomar anlegen (_smtp_schluessel_anlegen); ein kaputter schützt ohnehin kein lesbares Passwort mehr (N6).
    Ungueltig, wenn er ohne anlegen fehlt oder kaputt ist; OSError, wenn das Anlegen scheitert."""
    pfad = os.path.join(daten, SMTP_SCHLUESSEL_DATEI)
    try:
        return _smtp_schluessel_lesen(pfad)
    except Ungueltig:
        if not anlegen:
            raise
    with contextlib.suppress(FileNotFoundError):
        os.remove(pfad)
    _smtp_schluessel_anlegen(pfad)
    return _smtp_schluessel_lesen(pfad)


def _smtp_schluessel_lesen(pfad: str) -> bytes:
    """Der Schlüssel aus der Datei -> SMTP_SCHLUESSEL_BYTES Bytes; Ungueltig(TEXT_SMTP_PASSWORT_KAPUTT), wenn sie fehlt, kein Hex ist oder
    die Länge nicht stimmt."""
    try:
        with open(pfad, encoding="utf-8") as f:
            schluessel = bytes.fromhex(f.read().strip())
    except (OSError, ValueError):
        raise Ungueltig(TEXT_SMTP_PASSWORT_KAPUTT)
    if len(schluessel) != SMTP_SCHLUESSEL_BYTES:
        raise Ungueltig(TEXT_SMTP_PASSWORT_KAPUTT)
    return schluessel


def _smtp_schluessel_anlegen(pfad: str) -> None:
    """Neuen zufälligen Schlüssel atomar anlegen (N6): erst ganz in eine Temp-Datei daneben (nur Besitzer, fsync), dann per os.link exklusiv
    unter dem echten Namen; so liegt nie ein halber Schlüssel da. Hat ihn inzwischen ein anderer angelegt, gilt dessen. Die Temp-Datei fällt
    immer weg. Fehler: OSError."""
    fd, temp = tempfile.mkstemp(dir=os.path.dirname(pfad), prefix=SMTP_SCHLUESSEL_DATEI + ".")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(secrets.token_bytes(SMTP_SCHLUESSEL_BYTES).hex())
            f.flush()
            os.fsync(f.fileno())
        with contextlib.suppress(FileExistsError):
            os.link(temp, pfad)
    finally:
        os.remove(temp)
    os.chmod(pfad, 0o600)


def _smtp_verschluesseln(daten: str, passwort: str, angaben: dict) -> dict:
    """Passwort mit AES-256-GCM, neuem Einmalwert und den Angaben als Zusatzdaten -> {"einmal", "geheim"} (hex, geheim mit Prüfmarke).
    Ungueltig(TEXT_SMTP_OHNE_AES) ohne AES: dann wird nie im Klartext gespeichert."""
    aes = _aes()
    if aes is None:
        raise Ungueltig(TEXT_SMTP_OHNE_AES)
    einmal = secrets.token_bytes(aes.EINMAL)
    geheim = aes.verschluesseln(_smtp_schluessel(daten, anlegen=True), einmal, passwort.encode("utf-8"), _smtp_kopf(angaben))
    return {"einmal": einmal.hex(), "geheim": geheim.hex()}


def _smtp_entschluesseln(daten: str, gespeichert: dict, angaben: dict) -> str:
    """Gegenstück zu _smtp_verschluesseln -> das Passwort; Ungueltig(TEXT_SMTP_PASSWORT_KAPUTT), wenn Schlüssel, Angaben oder Chiffrat nicht passen."""
    aes = _aes()
    if aes is None:
        raise Ungueltig(TEXT_SMTP_PASSWORT_KAPUTT)
    try:
        klar = aes.entschluesseln(_smtp_schluessel(daten, anlegen=False), bytes.fromhex(gespeichert["einmal"]), bytes.fromhex(gespeichert["geheim"]),
                                  _smtp_kopf(angaben))
        return klar.decode("utf-8")
    except (aes.Ungueltig, ValueError, RuntimeError):
        raise Ungueltig(TEXT_SMTP_PASSWORT_KAPUTT)


def _absender(wert: str) -> str:
    """Absender der Mails: eine gültige Adresse (mail_pruefen) ohne Leerraum am Rand, sonst Ungueltig(TEXT_SMTP_ABSENDER)."""
    try:
        adresse = mail_pruefen(wert)
    except Ungueltig:
        adresse = ""
    if not adresse:
        raise Ungueltig(TEXT_SMTP_ABSENDER)
    return adresse


def basis_pruefen(wert: str) -> str:
    """Öffentliche Adresse für die Links in den Mails: nur https, Host (mit Anschluss), ohne Benutzer, Pfad, Abfrage und Leerraum -> „https://host“.
    Die Links kommen nur von hier, nie aus dem Host-Kopf einer Anfrage (sonst schickte ein gefälschter Kopf den Link an eine fremde Seite)."""
    wert = wert.strip()
    try:
        teile = urllib.parse.urlsplit(wert)
        _ = teile.port                                     # wirft ValueError bei einem kaputten Anschluss
    except ValueError:
        raise Ungueltig(TEXT_BASIS)
    if (teile.scheme != "https" or not teile.hostname or "@" in teile.netloc or teile.path not in ("", "/") or teile.query or teile.fragment
            or any(z.isspace() for z in wert)):
        raise Ungueltig(TEXT_BASIS)
    return f"https://{teile.netloc}"


def smtp_vorlage_pruefen(v) -> dict:
    """Eine SMTP-Vorlage prüfen -> nur die Felder aus VORLAGE_FELDER (nutzbar ohne Angabe: True, Texte ohne Angabe: leer).
    Host wie in der Einrichtung (ohne Schema, Pfad, Leerraum, nicht gesperrt), nur ssl oder starttls, Port aus SMTP_PORTE, Texte begrenzt. Ungueltig mit dem Feld:
    Die Vorlagen kommen auch aus einer Datei des Admins und landen in der Oberfläche."""
    if not isinstance(v, dict):
        raise Ungueltig(TEXT_VORLAGE.format(feld="Eintrag"))
    pruefungen = {"id": lambda w: isinstance(w, str) and VORLAGE_ID_MUSTER.fullmatch(w),
                  "name": lambda w: isinstance(w, str) and 0 < len(w.strip()) and len(w) <= VORLAGE_NAME_MAX,
                  "host": lambda w: isinstance(w, str) and SMTP_HOST_MUSTER.fullmatch(w) and _smtp_host_erlaubt(w),
                  "port": lambda w: type(w) is int and w in SMTP_PORTE,
                  "verschluesselung": lambda w: w in SMTP_ARTEN,
                  "benutzer": lambda w: isinstance(w, str) and len(w) <= VORLAGE_TEXT_MAX,
                  "hinweis": lambda w: isinstance(w, str) and len(w) <= VORLAGE_TEXT_MAX,
                  "nutzbar": lambda w: isinstance(w, bool)}
    vorgaben = {"benutzer": "", "hinweis": "", "nutzbar": True}
    aus = {}
    for feld in VORLAGE_FELDER:
        wert = v.get(feld, vorgaben.get(feld))
        if not pruefungen[feld](wert):
            raise Ungueltig(TEXT_VORLAGE.format(feld=feld))
        aus[feld] = wert
    return aus


def _vorlagen_lesen(pfad: str) -> list:
    """Vorlagen einer Datei ({"vorlagen": [...]}) -> geprüfte Liste; fehlt die Datei: None. Ungueltig bei kaputtem JSON oder einem ungültigen Eintrag
    (dann gilt die ganze Datei nicht: eine halb gelesene wäre schwerer zu finden)."""
    try:
        with open(pfad, encoding="utf-8") as f:
            daten = json.load(f)
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        raise Ungueltig("kein lesbares JSON")
    if not isinstance(daten, dict) or not isinstance(daten.get("vorlagen"), list):
        raise Ungueltig("„vorlagen“ ist keine Liste")
    return [smtp_vorlage_pruefen(v) for v in daten["vorlagen"]]


def smtp_vorlagen(daten: str) -> list:
    """Alle SMTP-Vorlagen für die Einrichtung: die mitgelieferten, dann die eigenen aus daten/smtp_vorlagen.json (gleiche id ersetzt, neue hinten).
    Eine kaputte oder fehlende mitgelieferte Datei und eine kaputte eigene melden sich mit einer Zeile im Protokoll und fallen weg; der Start geht weiter."""
    vorlagen = {}
    for pfad, muss in ((SMTP_VORLAGEN_MITGELIEFERT, True), (os.path.join(daten, SMTP_VORLAGEN_DATEI), False)):
        try:
            liste = _vorlagen_lesen(pfad)
            if liste is None and muss:
                raise Ungueltig("Datei fehlt")
        except Ungueltig as e:
            print(LOG_VORLAGEN.format(datei=pfad, grund=e), flush=True)
            continue
        vorlagen.update({v["id"]: v for v in liste or ()})
    return list(vorlagen.values())


def _smtp_adressen(host: str, port: int) -> list:
    """Alle IP-Adressen, zu denen host für TCP aufgelöst wird (socket.getaddrinfo). Fehler: OSError."""
    return [info[4][0] for info in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)]


def _smtp_ziel_pruefen(adressen: list) -> None:
    """Ungueltig(TEXT_SMTP_ZIEL), wenn keine Adresse da ist oder eine davon gesperrt ist (_smtp_ip_erlaubt)."""
    if not adressen or not all(_smtp_ip_erlaubt(ip) for ip in adressen):
        raise Ungueltig(TEXT_SMTP_ZIEL)


def _smtp_oeffnen(einst: dict) -> smtplib.SMTP:
    """Verbindung zum SMTP-Server, nur verschlüsselt: SMTPS oder STARTTLS, beide mit ssl.create_default_context() (Zertifikat und Hostname geprüft).
    Vorher müssen alle Adressen aus der Namensauflösung erlaubt sein, nach dem Verbinden auch die Gegenstelle (N8: smtplib löst den Namen selbst
    noch einmal auf, DNS-Rebinding); erst danach geht EHLO hinaus, das nur SMTP_EHLO_NAME nennt (N3). Bietet der Server kein STARTTLS an, Fehler
    (SMTPNotSupportedError) statt Klartext. Fehler: Ungueltig (gesperrtes Ziel), OSError, smtplib.SMTPException."""
    _smtp_ziel_pruefen(_smtp_adressen(einst["host"], einst["port"]))
    kontext = ssl.create_default_context()
    if einst["art"] == "ssl":
        smtp = smtplib.SMTP_SSL(einst["host"], einst["port"], local_hostname=SMTP_EHLO_NAME, timeout=MAIL_ZEIT, context=kontext)
    else:
        smtp = smtplib.SMTP(einst["host"], einst["port"], local_hostname=SMTP_EHLO_NAME, timeout=MAIL_ZEIT)
    try:
        _smtp_ziel_pruefen([smtp.sock.getpeername()[0]])
        if einst["art"] != "ssl":
            smtp.starttls(context=kontext)
    except BaseException:
        smtp.close()
        raise
    return smtp


def mail_bauen(einst: dict, an, betreff: str, text: str) -> email.message.EmailMessage:
    """Text-Mail (kein HTML) vom Absender an genau eine Adresse. Die Adresse muss mail_pruefen bestehen und darf keinen Leerraum am Rand tragen
    (kein Zeilenumbruch, kein zweiter Empfänger: keine Kopfzeilen aus Eingaben). Sonst Ungueltig."""
    adresse = mail_pruefen(an) if isinstance(an, str) and an == an.strip() else ""
    if not adresse:
        raise Ungueltig(TEXT_MAIL)
    nachricht = email.message.EmailMessage()
    nachricht["From"], nachricht["To"], nachricht["Subject"] = einst["absender"], adresse, betreff
    nachricht["Date"] = email.utils.formatdate(localtime=True)
    nachricht["Message-ID"] = email.utils.make_msgid(domain=einst["absender"].rpartition("@")[2])
    nachricht["Auto-Submitted"] = "auto-generated"
    nachricht.set_content(text)
    return nachricht


def mail_senden(einst: dict, an, betreff: str, text: str) -> bool:
    """Schickt eine Text-Mail über den SMTP-Server (_smtp_oeffnen, Anmeldung nur mit Benutzer) -> True, wenn er sie angenommen hat. Fehler landen
    nur als Art im Protokoll (nie Adresse, Passwort oder Antwort des Servers)."""
    try:
        nachricht = mail_bauen(einst, an, betreff, text)
        with _smtp_oeffnen(einst) as smtp:
            if einst["benutzer"]:
                smtp.login(einst["benutzer"], einst["passwort"])
            smtp.send_message(nachricht)
    except (Ungueltig, OSError, smtplib.SMTPException, ValueError) as e:
        melden_gedrosselt(LOG_MAIL_FEHLER.format(fehler=type(e).__name__))
        return False
    return True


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

    def __init__(self, grenze: int = GRENZE, basis: float = BASIS, hoechstens: float = HOECHSTENS, gemerkt=None, vergessen: float = VERGESSEN):
        """Leere Liste; uhr ist austauschbar für Tests. gemerkt: Aufruf ohne Argumente, wenn eine Sperre neu gesetzt oder aufgehoben wurde (der
        Anmeldedienst schreibt dann SPERREN_DATEI); mit ihm gilt die Wanduhr, damit die Zeitpunkte einen Neustart überleben.
        vergessen: so viele Sekunden ohne Versuch, dann beginnt der Zähler neu."""
        self.grenze, self.basis, self.hoechstens, self.gemerkt, self.vergessen = grenze, basis, hoechstens, gemerkt, vergessen
        self.eintraege, self.lock, self.uhr = {}, threading.Lock(), time.time if gemerkt else time.monotonic

    def fehlversuch(self, schluessel: str) -> None:
        """Zählt einen Versuch und setzt ab der Grenze die Sperre. gemerkt nur, wenn eine Sperre neu beginnt: Versuche während einer laufenden
        (Gesamt-Sperre mit Ausnahme für bekannte Adressen) schrieben sonst jedes Mal die ganze Datei; ihre Verlängerung vergisst erst ein Neustart."""
        jetzt = self.uhr()
        with self.lock:
            anzahl, alt_bis, letzter = self.eintraege.get(schluessel, (0, 0.0, jetzt))
            anzahl = 1 if jetzt - letzter > self.vergessen else anzahl + 1
            bis = jetzt + min(self.basis * 2 ** min(anzahl - self.grenze, 20), self.hoechstens) if anzahl >= self.grenze else 0.0
            if len(self.eintraege) >= self.MAX_EINTRAEGE:
                self._aufraeumen(jetzt)
            self.eintraege[schluessel] = (anzahl, bis, jetzt)
        if bis and alt_bis <= jetzt and self.gemerkt:     # nur neu gesetzte Sperren: ein Zähler darunter darf nach einem Neustart neu beginnen
            self.gemerkt()

    def _aufraeumen(self, jetzt: float) -> None:
        """Unter lock bei voller Liste: Vergessenes fällt weg; ist sie dann noch voll, bleibt die Hälfte, gesperrte und Zähler mit den meisten
        Versuchen zuerst. So löscht eine Flut neuer Schlüssel keinen laufenden Zähler, und die Liste bleibt begrenzt."""
        frisch = {k: e for k, e in self.eintraege.items() if e[1] > jetzt or jetzt - e[2] <= self.vergessen}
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

    def aufheben(self, passt) -> None:
        """Entfernt Zähler und Sperre aller Schlüssel, für die passt(schluessel) gilt; war eine gesetzte Sperre dabei, gemerkt (sonst lüde ein
        Neustart sie aus SPERREN_DATEI wieder)."""
        jetzt = self.uhr()
        with self.lock:
            weg = [self.eintraege.pop(k) for k in [k for k in self.eintraege if passt(k)]]
        if any(e[1] > jetzt for e in weg) and self.gemerkt:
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
    allow_reuse_address = ANSCHLUSS_WIEDERVERWENDEN         # unter Windows könnte sonst ein anderes Programm den Anschluss mitbenutzen

    def __init__(self, adresse, handler, proxy: str = ""):
        """Wie ThreadingHTTPServer, dazu MAX_VERBINDUNGEN Plätze und die Zahl offener Verbindungen je Gegenstelle (adresse_kuerzen).
        proxy: Adresse des eigenen Proxys (ANMELDEDIENST_PROXY); über ihn kommen alle, für ihn gilt die Grenze je Gegenstelle nicht."""
        super().__init__(adresse, handler)
        self.plaetze = threading.BoundedSemaphore(MAX_VERBINDUNGEN)
        self.proxy, self.offen, self.offen_lock = proxy, {}, threading.Lock()

    def _zu_viele(self, gegenstelle: str, wer: str) -> bool:
        """Unter offen_lock: Sind nur noch RESERVE Plätze frei und hat wer schon JE_GEGENSTELLE? Erst dann greift die Grenze, damit eine
        Gegenstelle, die sofort neu verbindet, nicht alle Plätze belegt; ein Proxy ohne ANMELDEDIENST_PROXY behält bis dahin alle Plätze."""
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
        E-Mail-Versand: self.smtp liest die Einrichtung aus daten/smtp.json bei jeder Änderung neu (wirkt ohne Neustart); die Post läuft immer im Hintergrund.
        proxy: Adresse des eigenen Proxys; nur von ihm gilt X-Forwarded-For für Sperren und Ratenbegrenzung.
        papierkorb: Ordner für die Daten gelöschter Personen. self.personen: Personen, deren Dienst läuft (gesperrte nicht).
        intern_token: das Token, das die internen Anschlüsse verlangen (ANMELDEDIENST_INTERN_TOKEN, S14); leer: zufällig erzeugt, nur im Speicher
        (D1: lauscht der interne Anschluss im Container auf 0.0.0.0, darf er nie ohne Token offen sein)."""
        self.liste = personen_datei(daten)
        # per Befehl Angelegte und Gelöschte wirken nach einem Neustart
        self.personen = [p for p in personen_lesen(self.liste) if not p.get("gesperrt")]
        self.papierkorb = papierkorb
        self.app, self.sicher, self.neustart_pause = app, sicher, NEUSTART_PAUSE
        self.personen_ordner, self.profile = os.path.abspath(personen_ordner), profile
        self.sitzungen_datei = os.path.join(daten, SITZUNGEN_DATEI)
        # geraet_zuletzt trägt die Kennung mit: neues Passwort, Sperre und Löschen räumen so auch Geräte ab, die nicht mehr in der Liste stehen
        self.sitzung_angaben, self.geraet_zuletzt = {}, {}     # {sha256: {id, art, zuletzt}} je Sitzung, {Geräte-ID: (Kennung, Zeit)} (nur im Speicher)
        self.sitzungen, self.lock, self.liste_lock = sitzungen_laden(self.sitzungen_datei, self.sitzung_angaben), threading.Lock(), threading.Lock()
        self.liste_merker, self.liste_merker_lock = (None, None), threading.Lock()   # (Stand, Liste) für die Lesewege, siehe liste_gelesen
        self.geraete_index = (None, {})                     # (gelesene Liste, {sha256: kennung}): falsche Schlüssel lesen die Datei nicht
        self.gesund_merker = (0.0, None)                    # (Zeit, Werte) des letzten guten /health, siehe gesundheit
        self.sperren_datei, self.sperren_lock, self.intern_token = os.path.join(daten, SPERREN_DATEI), threading.Lock(), intern_token or secrets.token_urlsafe(INTERN_TOKEN_BYTES)
        self.sperre_person, self.sperre_adresse = Sperre(gemerkt=self._sperren_speichern), Sperre(ADRESSE_GRENZE, gemerkt=self._sperren_speichern)
        self.sperre_gesamt, self.bekannt, self.proxy_gemeldet = Sperre(GESAMT_GRENZE, gemerkt=self._sperren_speichern), {}, False
        self._sperren_laden()
        self.sperre_anlage = Sperre(ANLAGE_GRENZE, ANLAGE_BASIS, ANLAGE_HOECHSTENS)
        self.sperre_neu_fehler = Sperre(ADRESSE_GRENZE)                # Fehlanfragen beim Neu anlegen je Adresse, wie Anmeldeversuche
        self.rechnen = threading.BoundedSemaphore(GLEICHZEITIG_RECHNEN)
        # vergessen=VERGESSEN_DAUER: nach einer Stunde ohne Anfrage wieder 3 (sonst nach der ersten Sperre nur 1 je Stunde)
        self.sperre_vergessen_adresse = Sperre(VERGESSEN_GRENZE, VERGESSEN_DAUER, VERGESSEN_DAUER, vergessen=VERGESSEN_DAUER)
        self.sperre_vergessen_person = Sperre(VERGESSEN_GRENZE, VERGESSEN_DAUER, VERGESSEN_DAUER, vergessen=VERGESSEN_DAUER)
        self.sperre_link = Sperre(ADRESSE_GRENZE)                     # falsche Links je Adresse, wie Anmeldeversuche
        self.sperre_abmelden = Sperre(ABMELDEN_GRENZE)                # unbekannte Kennungen je Person beim Abmelden eines Eintrags
        self.daten, self.post = daten, queue.Queue(MAIL_WARTESCHLANGE)
        self.smtp_merker, self.smtp_lock, self.testmail_zeit = (None, (None, "")), threading.Lock(), {}
        self.anlage_mails = []                              # Zeitpunkte der Bestätigungsmails der letzten ANLAGE_MAILS_DAUER (A3), nur unter liste_lock
        self.smtp_vorlagen = smtp_vorlagen(daten)
        threading.Thread(target=self._post_arbeiten, daemon=True).start()
        self.gross, self.anlage_lock, self.proxy = threading.BoundedSemaphore(GROSS_GLEICHZEITIG), threading.Lock(), proxy
        self.prozesse, self.halt, self.intern, self.intern_host = {}, threading.Event(), {}, intern_host
        self.httpd = Server((host, port), type("H", (Handler,), {"pf": self}), proxy)
        self.hosts_roh = hosts
        self.hosts = frozenset(_hosts(hosts, self.httpd.server_address[1]))

    @property
    def smtp(self):
        """Die geltende SMTP-Einrichtung (smtp_laden) oder None: kein Versand, keine Mail-Wege. Neu gelesen, sobald sich smtp.json oder der Schlüssel
        ändert (Speichern in der Verwaltung wirkt sofort). Ein Fehler kommt einmal je Stand als Zeile ins Protokoll, ohne Interna."""
        return self.smtp_gelesen()[0]

    def smtp_gelesen(self) -> tuple:
        """(Einstellungen oder None, Fehlertext) wie smtp_laden, zwischengespeichert bis zur nächsten Änderung der beiden Dateien."""
        stand = tuple(_datei_stand(os.path.join(self.daten, n)) for n in (SMTP_DATEI, SMTP_SCHLUESSEL_DATEI))
        with self.smtp_lock:
            if self.smtp_merker[0] != stand:
                gelesen = smtp_laden(self.daten)
                if gelesen[1]:
                    print(LOG_SMTP_KAPUTT.format(grund=gelesen[1]), flush=True)
                self.smtp_merker = (stand, gelesen)
            return self.smtp_merker[1]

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

    def anmeldesperren(self) -> dict:
        """Laufende Anmeldesperren für die Verwaltung (Z10): {"namen": [{id, benutzer, anzeige, bis (Sekunden seit 1970), name, gesamt}],
        "unbekannt": Anzahl gesperrter Namen ohne Person, "adressen": Anzahl gesperrter Adressen}. name: Sperre je eingegebenem Namen und Adresse,
        gesamt: Sperre über alle Adressen. Nie Adressen, Schlüssel oder Hashes (Datenschutz); unbekannte Namen kennt der Dienst nur als Hash."""
        personen = personen_lesen(self.liste)
        zur_person = {schluessel_hash(anmeldename(n)): p["kennung"] for p in personen for n in _anmeldenamen(p) | {p["kennung"]}}
        zur_person.update({p["kennung"]: p["kennung"] for p in personen})
        treffer, unbekannt = {}, set()
        for art, sperre in (("name", self.sperre_person), ("gesamt", self.sperre_gesamt)):
            for schluessel, eintrag in sperre.gesetzte().items():
                name = schluessel if schluessel in zur_person else schluessel.removeprefix(NAME_VORSATZ)[:HASH_LAENGE]
                kennung = zur_person.get(name)
                if kennung is None:
                    unbekannt.add(name)
                    continue
                zeile = treffer.setdefault(kennung, {"bis": 0, "name": False, "gesamt": False})
                zeile["bis"], zeile[art] = max(zeile["bis"], -int(-eintrag[1] // 1)), True
        namen = [{"id": p["kennung"], "benutzer": p["benutzer"], "anzeige": p["anzeigename"], **treffer[p["kennung"]]} for p in personen if p["kennung"] in treffer]
        return {"namen": namen, "unbekannt": len(unbekannt), "adressen": len(self.sperre_adresse.gesetzte())}

    def anmeldesperre_aufheben(self, kennung: str, von=None) -> None:
        """Hebt die Sperren nach Fehlversuchen für alle Namen der Person auf (je Name und Adresse, Selbst-Löschen, über alle Adressen) und
        vermerkt es im Log. Sperren je Adresse bleiben. Ungueltig (TEXT_ID), wenn es die Person nicht gibt."""
        with self.liste_lock:
            self._admin_pruefen(von)
            person = _person(personen_lesen(self.liste), kennung)
        namen = {schluessel_hash(anmeldename(n)) for n in _anmeldenamen(person) | {kennung}}
        self.sperre_person.aufheben(lambda k: k == kennung or k[:HASH_LAENGE] in namen)
        self.sperre_gesamt.aufheben(lambda k: k == kennung or k.removeprefix(NAME_VORSATZ) in namen)   # wie anmeldesperren zuordnet (gesperrte Person, Name vor dem Anlegen)
        print(LOG_ANMELDESPERRE_AUF.format(kennung=kennung, von=von), flush=True)

    def _sperren_speichern(self) -> None:
        """Schreibt alle gesetzten Sperren atomar nach SPERREN_DATEI (nur für den Besitzer lesbar). Ein Schreibfehler hält keine Anmeldung auf:
        die Sperre gilt im Speicher weiter, nur ein Neustart vergäße sie."""
        with self.sperren_lock:
            try:
                liste_schreiben(self.sperren_datei, {name: s.gesetzte() for name, s in self._gemerkte_sperren().items()})
            except OSError as e:
                print(LOG_SPERREN_NICHT_GESCHRIEBEN.format(fehler=type(e).__name__), flush=True)

    def starten(self) -> None:
        """Räumt abgelaufene wartende Anlagen weg (danach erledigt das die Post stündlich) und startet die Dienste aller Personen aus der Liste."""
        self.aufraeumen()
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

    def _neue_person(self, benutzer: str, passwort, daten_holen, anzeige: str = "", von=None, einmal_hash: str = None, mail: str = "",
                     bestaetigt: bool = False) -> dict:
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
            person = person_anlegen(self.liste, benutzer, ordner, passwort, anzeige=anzeige, kennung=kennung, belegt=laufend, einmal_hash=einmal_hash,
                                    mail=mail, bestaetigt=bestaetigt)
            try:
                daten_holen(ordner)
            except (OSError, Ungueltig):
                person_loeschen(self.liste, kennung)
                raise
        self.dienst_starten(person)
        return person

    def person_neu(self, benutzer: str, anzeige: str, passwort, mail: str = "", bestaetigt: bool = False) -> dict:
        """Legt eine Person auf der Anmeldeseite an (mail: freiwillige E-Mail-Adresse, bestaetigt: per Link bestätigt; passwort auch als fertiger
        Hash): leerer Datenordner mit den Profilen aus der Vorlage, Dienst sofort starten (bereit() wartet auf ihn). -> die Person; Ungueltig bei Regelverstoß."""
        def ordner_anlegen(ordner):
            """Legt den Datenordner an und kopiert die Profile hinein (vor dem Start des Dienstes)."""
            os.makedirs(ordner, mode=ORDNER_RECHTE, exist_ok=True)
            profile_kopieren(self.profile, ordner)              # vor dem Start: die App liest Profile nur beim Start
        return self._neue_person(benutzer, passwort, ordner_anlegen, anzeige, mail=mail, bestaetigt=bestaetigt)

    def anlage_vormerken(self, benutzer: str, anzeige: str, mail: str, geheim: dict, passwort: str) -> None:
        """Post „Neu anlegen“ mit E-Mail-Versand: Die Anlage (Namen, Adresse, fertiger Passwort-Hash) wartet unter AUSSTEHEND auf den Link, sie
        ist keine Person (kein Dienst, nicht anmeldbar). Gehört die Adresse schon einer Person, geschieht nichts. Wartet schon eine Anlage mit
        demselben Benutzernamen und Passwort (_anlage_gleich), bekommt sie frühestens nach ERNEUT_NACH einen neuen Link (der alte gilt nicht mehr).
        Andere Angaben ersetzen keine wartende Anlage (N4), sie warten daneben mit eigenem Link, höchstens ANLAGEN_JE_ADRESSE je Adresse; wer zuerst
        bestätigt, bekommt die Adresse (_ausstehend_einloesen). Der Knopf hinter dem Link verlangt das Passwort der Anlage: So bestätigt niemand ein
        Konto mit fremdem Passwort. Höchstens AUSSTEHEND_MAX warten zugleich und höchstens ANLAGE_MAILS_JE_STUNDE Mails gehen im ganzen Dienst
        hinaus (A3); darüber geschieht nichts (die Antwort ist schon gesendet), wartende Anlagen bleiben bis zum Ablauf."""
        token, link_hash = link_neu()
        gleich = self._anlage_gleich(benutzer, mail, passwort)

        def vormerken(daten):
            """Unter der Sperrdatei: abgelaufene wegräumen, dann eintragen oder erneuern. -> die Anlage, an die die Mail geht, oder None."""
            jetzt, offen = time.time(), _ausstehende(daten)
            if any(mail in _anmeldenamen(p) for p in daten["personen"]) or not self._anlage_mail_frei(jetzt):
                return None
            gleiche_adresse = [a for a in offen if a["mail"] == mail]
            eintrag = next((a for a in gleiche_adresse if gleich is not None and a["geheim"] == gleich), None)
            if eintrag is None:
                if len(gleiche_adresse) >= ANLAGEN_JE_ADRESSE:
                    return None
                if len(offen) >= AUSSTEHEND_MAX:
                    melden_gedrosselt(LOG_AUSSTEHEND_VOLL)
                    return None
                eintrag = {"benutzer": benutzer, "anzeigename": anzeige, "mail": mail, "geheim": geheim, "gesendet": 0}
                offen.append(eintrag)
            if eintrag["gesendet"] + ERNEUT_NACH > jetzt:
                return None
            eintrag.update({"anzeigename": anzeige, FELD_LINK: link_felder(link_hash, BESTAETIGEN_DAUER), "gesendet": jetzt, "fehler": 0})
            self.anlage_mails.append(jetzt)
            return eintrag
        with self.liste_lock:
            eintrag = _liste_aendern(self.liste, vormerken)
        if eintrag:
            text = MAIL_BESTAETIGEN.substitute(link=self.link(WEG_BESTAETIGEN, token), stunden=BESTAETIGEN_DAUER // 3600)
            self.versenden(mail, BETREFF_BESTAETIGEN, text)

    def _anlage_mail_frei(self, jetzt: float) -> bool:
        """Unter liste_lock: vergisst Bestätigungsmails älter als ANLAGE_MAILS_DAUER -> darf noch eine hinaus (A3)? Sonst steht es im Protokoll."""
        self.anlage_mails = [t for t in self.anlage_mails if jetzt - t < ANLAGE_MAILS_DAUER]
        if len(self.anlage_mails) < ANLAGE_MAILS_JE_STUNDE:
            return True
        melden_gedrosselt(LOG_ANLAGE_MAILS_VOLL)
        return False

    def _anlage_gleich(self, benutzer: str, mail: str, passwort: str):
        """Wartet zu mail eine Anlage mit demselben Benutzernamen und Passwort? -> ihr Passwort-Hash, sonst None. Läuft in der Post vor der
        Sperrdatei (der Hash kostet Zeit, die Antwort ist schon gesendet); vormerken sucht unter der Sperre die Anlage mit diesem Hash."""
        for anlage in self.liste_gelesen().get(AUSSTEHEND, []):
            if anlage.get("mail") == mail and anlage.get("benutzer") == benutzer:
                with self.rechnen:
                    if passwort_pruefen(anlage["geheim"], passwort):
                        return anlage["geheim"]
        return None

    def konto_bestaetigen(self, token: str, geheim: dict) -> dict:
        """Knopf hinter dem Bestätigungslink, nach geprüftem Passwort: Die wartende Anlage zum Link wird eine Person (bestätigte Adresse, Passwort
        aus der Anlage, Dienst startet). geheim: der Hash, gegen den das Passwort geprüft wurde (wurde die Anlage inzwischen ersetzt, gilt der Link
        nicht). -> die Person; Ungueltig(TEXT_LINK_UNGUELTIG), wenn der Link nicht (mehr) gilt, Ungueltig(TEXT_NEU_ZU), wenn „Neu anlegen“
        inzwischen zu ist, sonst Ungueltig wie beim Anlegen (Name vergeben, voll)."""
        if person_zum_link(self.liste_gelesen().get(AUSSTEHEND, []), FELD_LINK, token) is None:   # falsche Links schreiben die Liste nicht
            raise Ungueltig(TEXT_LINK_UNGUELTIG)
        if not self.neu_offen():
            raise Ungueltig(TEXT_NEU_ZU)
        with self.liste_lock:
            eintrag = _liste_aendern(self.liste, lambda daten: _ausstehend_einloesen(daten, token))
        if eintrag is None or eintrag["geheim"] != geheim:
            raise Ungueltig(TEXT_LINK_UNGUELTIG)
        return self.person_neu(eintrag["benutzer"], eintrag["anzeigename"], eintrag["geheim"], mail=eintrag["mail"], bestaetigt=True)

    def aufraeumen(self) -> None:
        """Entfernt abgelaufene wartende Anlagen aus der Liste (nur wenn es welche gibt: sonst kein Schreiben)."""
        jetzt = time.time()
        if any(a.get(FELD_LINK, {}).get("bis", 0) <= jetzt for a in self.liste_gelesen().get(AUSSTEHEND, [])):
            with self.liste_lock:
                _liste_aendern(self.liste, _ausstehende)

    def neu_offen(self) -> bool:
        """Darf man sich gerade selbst anlegen? Ohne Personen immer (sonst käme niemand hinein), danach nach dem Schalter der Admins.
        Nie gesetzt (Listen von vor dem 21.11.2026): offen wie bisher; neue Einrichtungen setzen ihn mit der ersten Person auf zu (person_anlegen)."""
        liste = self.liste_gelesen()
        return not liste["personen"] or (liste.get("neu_anlegen_offen", True) and not self.mail_gestoert())

    def mail_gestoert(self) -> bool:
        """Ist der Versand eingerichtet, aber unbrauchbar (smtp.json kaputt, Schlüssel fehlt oder falsch)? Dann bleibt Neu anlegen zu: ohne Mail
        gäbe es Konten ohne Bestätigung der Adresse. Ohne smtp.json (nie eingerichtet oder ausgeschaltet) nie gestört."""
        einst, fehler = self.smtp_gelesen()
        return einst is None and bool(fehler)

    def passwort_regeln(self) -> dict:
        """Die geltenden Passwort-Regeln (passwort_regeln der Liste)."""
        return passwort_regeln(self.liste_gelesen())

    def passwort_regeln_setzen(self, neu: dict, von=None) -> dict:
        """Passwort-Regeln der Admins: alle Felder aus PASSWORT_REGELN_WERK mit gültigem Wert (_regelwert_gueltig), sonst Ungueltig.
        Gespeicherte Passwörter bleiben gültig. -> die neuen Regeln."""
        if not _regelwert_gueltig("min", neu.get("min")):
            raise Ungueltig(TEXT_PASSWORT_LAENGE)
        if not all(_regelwert_gueltig(feld, neu.get(feld)) for feld in PASSWORT_REGELN_WERK):
            raise Ungueltig(TEXT_UNGUELTIG)
        regeln = {feld: neu[feld] for feld in PASSWORT_REGELN_WERK}
        with self.liste_lock:
            self._admin_pruefen(von)
            _liste_aendern(self.liste, lambda liste: liste.update({PASSWORT_REGELN: regeln}))
        return regeln

    def neu_schalten(self, offen: bool, von=None) -> None:
        """Schalter „Neu anlegen“ der Admins."""
        with self.liste_lock:
            self._admin_pruefen(von)
            _liste_aendern(self.liste, lambda liste: liste.update(neu_anlegen_offen=offen))

    def loeschen(self, kennung: str, von=None) -> str:
        """Löscht eine Person: Dienst und Sitzungen enden, die ID kommt nach „geloescht“, nie den letzten Admin (LetzterAdmin).
        Ein Datenordner unter ANMELDEDIENST_PERSONEN wandert in den Papierkorb (<JJJJ-MM-TT_HHMM>_<id>); übernommene Ordner bleiben, wo sie sind.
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
        """Datenordner unter ANMELDEDIENST_PERSONEN in den Papierkorb; übernommene Ordner bleiben. -> Hinweis (nur der Ordnername) oder leer."""
        ordner = person["ordner"]
        if not _echt_unter(ordner, self.personen_ordner):
            return TEXT_DATEN_BLEIBEN.format(ordner=os.path.basename(os.path.normpath(ordner)))
        if os.path.isdir(ordner):
            os.makedirs(self.papierkorb, mode=ORDNER_RECHTE, exist_ok=True)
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

    def mail(self, kennung: str, mail, von=None) -> str:
        """E-Mail-Adresse einer Person setzen oder entfernen (mail_setzen). -> die Adresse, "" für keine."""
        with self.liste_lock:
            self._admin_pruefen(von)
            return mail_setzen(self.liste, kennung, mail, bestaetigt=True).get("mail", "")   # vom Admin gesetzt: gilt als bestätigt

    def rolle(self, kennung: str, admin: bool, von=None) -> None:
        """Admin-Recht geben oder nehmen (nie dem letzten nicht gesperrten Admin)."""
        with self.liste_lock:
            self._admin_pruefen(von)
            rolle_setzen(self.liste, kennung, admin)

    def auftrag(self, arbeit) -> None:
        """Hängt arbeit (Aufruf ohne Argumente) an die Post im Hintergrund: Suchen, Link schreiben und Versand laufen nach der Antwort, so verrät
        ihre Dauer nichts. Ist die Warteschlange voll, fällt der Auftrag weg (Zeile im Protokoll)."""
        try:
            self.post.put_nowait(arbeit)
        except queue.Full:
            melden_gedrosselt(LOG_MAIL_VOLL)

    def _post_arbeiten(self) -> None:
        """Thread der Post: erledigt die Aufträge nacheinander; ein Fehler kommt nur als Art ins Protokoll."""
        while True:
            try:
                arbeit = self.post.get(timeout=AUFRAEUMEN_TAKT)
            except queue.Empty:                                 # nichts zu tun: abgelaufene Anlagen wegräumen
                _still(self.aufraeumen)
                continue
            _still(arbeit)
            self.post.task_done()

    def link(self, weg: str, token: str) -> str:
        """Link für eine Mail: eingetragene Basis-Adresse, Weg und Token (nie aus dem Host-Kopf der Anfrage). Ungueltig, wenn der Versand
        inzwischen aus ist."""
        einst = self.smtp
        if not einst:
            raise Ungueltig(TEXT_KEIN_VERSAND)
        return f"{einst['basis']}/{weg}?{LINK_FELD}={token}"

    def versenden(self, an: str, betreff: str, text: str) -> bool:
        """Schickt eine Mail über den eingetragenen SMTP-Server (mail_senden) -> True, wenn er sie angenommen hat; False, wenn der Versand aus ist."""
        einst = self.smtp
        return bool(einst) and mail_senden(einst, an, betreff, text)

    def test_mail(self, von: str) -> None:
        """Test-Mail eines Admins an die eigene bestätigte Adresse, gleich (nicht über die Post: die Antwort sagt, ob es ging), höchstens eine je
        TESTMAIL_ABSTAND und Admin. Ungueltig ohne Versand oder ohne bestätigte Adresse, KeinAdmin ohne Recht, Eingabefehler 429 zu früh,
        502, wenn der Server sie nicht annimmt."""
        if not self.smtp:
            raise Ungueltig(TEXT_KEIN_VERSAND)
        with self.liste_lock:
            self._admin_pruefen(von)
            person = _person(personen_lesen(self.liste), von)
        if not mail_ziel(person):
            raise Ungueltig(TEXT_TESTMAIL_OHNE_ADRESSE)
        self._testmail_begrenzen(von)
        if not self.versenden(person["mail"], BETREFF_TESTMAIL, MAIL_TEST.substitute(name=person["anzeigename"])):
            raise Eingabefehler(TEXT_TESTMAIL_FEHLER, 502)

    def _testmail_begrenzen(self, von: str) -> None:
        """Merkt die Zeit der Test-Mail des Admins von; Eingabefehler 429, wenn die letzte weniger als TESTMAIL_ABSTAND zurückliegt."""
        jetzt = time.monotonic()
        with self.smtp_lock:
            if jetzt - self.testmail_zeit.get(von, -TESTMAIL_ABSTAND) < TESTMAIL_ABSTAND:
                raise Eingabefehler(TEXT_TESTMAIL_WARTEN, 429)
            self.testmail_zeit[von] = jetzt

    def smtp_einrichten(self, eingabe, von: str) -> dict:
        """Admin speichert die Einrichtung (smtp_speichern) -> Anzeige (smtp_anzeige). KeinAdmin ohne Recht, Ungueltig bei falscher Eingabe."""
        with self.liste_lock:
            self._admin_pruefen(von)
        smtp_speichern(self.daten, eingabe)
        return smtp_anzeige(self.daten, self.smtp_gelesen())

    def smtp_passwort_weg(self, von: str) -> dict:
        """Admin entfernt das gespeicherte SMTP-Passwort -> Anzeige."""
        with self.liste_lock:
            self._admin_pruefen(von)
        smtp_passwort_entfernen(self.daten)
        return smtp_anzeige(self.daten, self.smtp_gelesen())

    def smtp_aus(self, von: str) -> None:
        """Admin schaltet den E-Mail-Versand aus (smtp_ausschalten)."""
        with self.liste_lock:
            self._admin_pruefen(von)
        smtp_ausschalten(self.daten)

    def zuruecksetzen_schicken(self, eingabe) -> None:
        """Post „Passwort vergessen“: Zum eingegebenen Namen (Benutzername, E-Mail oder ID) und nur bei bestätigter Adresse und nicht gesperrt
        (mail_ziel) einen weiteren Link eintragen und schicken, höchstens VERGESSEN_GRENZE je Person und Stunde. Gültige Links bleiben (N5: sonst
        machte jede fremde Anfrage den Link der echten Person ungültig); gelten schon ZURUECKSETZEN_LINKS, geht keiner mehr hinaus.
        Sonst still nichts: Die Antwort ist schon gesendet und für jede Eingabe gleich."""
        token, link_hash = link_neu()

        def eintragen(p, _personen):
            """Unter der Sperrdatei: abgelaufene Links weg, den neuen dazu, wenn noch Platz ist."""
            links = gueltige_links(p.get(FELD_ZURUECKSETZEN))
            p[FELD_ZURUECKSETZEN] = links + [link_felder(link_hash, ZURUECKSETZEN_DAUER)] if len(links) < ZURUECKSETZEN_LINKS else links
        with self.liste_lock:
            person = person_zum_namen(personen_lesen(self.liste), anmeldename(eingabe))
            if not mail_ziel(person) or self._vergessen_begrenzt(person["kennung"]):
                return
            if link_hash not in (link["hash"] for link in _aendern(self.liste, person["kennung"], eintragen)[FELD_ZURUECKSETZEN]):
                return
        text = MAIL_ZURUECKSETZEN.substitute(name=person["anzeigename"], link=self.link(WEG_ZURUECKSETZEN, token), minuten=ZURUECKSETZEN_DAUER // 60)
        self.versenden(person["mail"], BETREFF_ZURUECKSETZEN, text)

    def _vergessen_begrenzt(self, kennung: str) -> bool:
        """Hat die Person ihre Grenze für „Passwort vergessen“ erreicht? Sonst zählt diese Anfrage mit."""
        if self.sperre_vergessen_person.gesperrt(kennung):
            return True
        self.sperre_vergessen_person.fehlversuch(kennung)
        return False

    def passwort_neu_per_link(self, token: str, neu: dict) -> dict:
        """Neues Passwort über den Link (passwort_per_link) und alle Sitzungen der Person beenden. -> die Person; Ungueltig, wenn der Link nicht gilt."""
        with self.liste_lock:
            person = passwort_per_link(self.liste, token, neu)
        self.sitzungen_beenden(person["kennung"])
        return person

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

    def person_zur_anmeldung(self, name: str):
        """Die anmeldbare Person (anmeldbar) zum Namen aus anmeldename, sonst None (unbekannt, gesperrt oder ohne laufenden Dienst: von außen gleich).
        Gesperrt zählt auch, solange ihr Dienst noch läuft (Liste von einem Befehl in einem anderen Prozess geändert)."""
        return person_zum_namen([p for p in self.anmeldbar() if not p.get("gesperrt")], name)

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

    def sitzung_neu(self, person: dict, sicher: bool = False, art: str = ART_BROWSER) -> str:
        """Neue Sitzung für die Person; gilt, bis sie abläuft, die Person abmeldet oder ein neues Passwort bekommt.
        Je Person höchstens SITZUNGEN_JE_PERSON: die älteste dieser Person fällt weg, nie die einer anderen.
        sicher: über HTTPS ausgestellt, dann mit SITZUNG_VORSATZ (gilt nur als SITZUNG_COOKIE_SICHER, siehe Handler._sitzung).
        art: grobe Art für die Liste „Angemeldete Geräte“ (art_aus_ua); dazu eine zufällige Kennung.
        Scheitert das Schreiben (OSError), geht der Fehler hoch und der Speicher bleibt wie die Datei."""
        wert = (SITZUNG_VORSATZ if sicher else "") + secrets.token_urlsafe(32)
        jetzt = time.time()
        with self.lock:
            neu = {k: s for k, s in self.sitzungen.items() if s[2] > jetzt}
            eigene = sorted((k for k, s in neu.items() if s[0] == person["kennung"]), key=lambda k: neu[k][3])
            for k in eigene[:max(0, len(eigene) - SITZUNGEN_JE_PERSON + 1)]:
                neu.pop(k)
            neu[schluessel_hash(wert)] = (person["kennung"], person["salz"], jetzt + SITZUNG_DAUER, jetzt)
            self.sitzung_angaben[schluessel_hash(wert)] = {"id": secrets.token_hex(16), "art": art, "zuletzt": jetzt}
            self._sitzungen_ersetzen(neu)
        return wert

    def sitzung_person(self, wert: str):
        """Die Person zur Sitzung, oder None (unbekannt, abgelaufen, älter als SITZUNG_HOECHSTENS, Person gelöscht, gesperrt oder neues Passwort)."""
        s = self.sitzungen.get(schluessel_hash(wert)) if wert else None
        person = self.person_aktuell(s[0]) if s and _sitzung_frisch(s, time.time()) else None
        return person if _sitzung_passt(s, person) else None

    def sitzung_verlaengern(self, wert: str) -> int:
        """Gleitende Verlängerung: Liegt die letzte über VERLAENGERN_NACH zurück, gilt die Sitzung wieder SITZUNG_DAUER ab jetzt
        (nie über SITZUNG_HOECHSTENS nach der Anmeldung) und die Datei wird geschrieben. -> neues Max-Age in Sekunden, 0 ohne Verlängerung
        (auch wenn das Schreiben scheitert; dann bleibt der alte Ablauf). Merkt dabei „zuletzt aktiv“ (nur im Speicher, in die Datei mit dem nächsten Schreiben)."""
        jetzt, schluessel = time.time(), schluessel_hash(wert)
        with self.lock:
            s = self.sitzungen.get(schluessel)
            if not s:
                return 0
            self._angaben(schluessel)["zuletzt"] = jetzt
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

    def sitzungen_beenden(self, kennung: str, ausser: str = "") -> int:
        """Löscht alle Sitzungen einer Person (auch in der Datei), außer der mit dem sha256 ausser. Schreibt nur, wenn eine wegfällt.
        Ohne ausser (neues Passwort, Zurücksetzen, Sperre, Löschen) vergisst es auch „zuletzt aktiv“ ihrer Geräte. -> Anzahl."""
        with self.lock:
            if not ausser:
                self.geraet_zuletzt = {g: z for g, z in self.geraet_zuletzt.items() if z[0] != kennung}
            rest = {k: s for k, s in self.sitzungen.items() if s[0] != kennung or k == ausser}
            weg = len(self.sitzungen) - len(rest)
            if weg:
                self._sitzungen_ersetzen(rest)
        return weg

    def _sitzungen_ersetzen(self, rest: dict) -> None:
        """Unter self.lock: erst die Datei schreiben, dann im Speicher ersetzen. Scheitert das Schreiben (OSError), gilt die Sitzung weiter,
        statt nur bis zum nächsten Neustart beendet zu sein. Zusatzangaben bleiben nur für Sitzungen, die es noch gibt."""
        sitzungen_schreiben(self.sitzungen_datei, rest, self.sitzung_angaben)
        self.sitzungen = rest
        self.sitzung_angaben = {k: a for k, a in self.sitzung_angaben.items() if k in rest}

    def _angaben(self, schluessel: str) -> dict:
        """Unter self.lock: Zusatzangaben der Sitzung; fehlen sie (Datei von vorher), eine neue zufällige Kennung, Art „Browser“, zuletzt = Beginn."""
        return self.sitzung_angaben.setdefault(schluessel, {"id": secrets.token_hex(16), "art": ART_BROWSER, "zuletzt": self.sitzungen[schluessel][3]})

    def angemeldet(self, person: dict, eigene: str) -> list:
        """Liste „Angemeldete Geräte“ der Person: gültige Browser-Sitzungen (wie sitzung_person) und Geräte (gueltige_geraete), je Eintrag
        {id, typ, art, name, seit, zuletzt, dieses}; nie Cookie-Wert, Schlüssel, Hash oder Salz. eigene: Cookie-Wert der Anfrage.
        Dieses Gerät zuerst, dann zuletzt aktiv absteigend."""
        jetzt, mein = time.time(), schluessel_hash(eigene)
        with self.lock:
            browser = [(k, s, dict(self._angaben(k))) for k, s in self.sitzungen.items()
                       if s[0] == person["kennung"] and _sitzung_frisch(s, jetzt) and _sitzung_passt(s, person)]
            zuletzt = dict(self.geraet_zuletzt)
        eintraege = [{"id": a["id"], "typ": "browser", "art": a["art"], "name": "", "seit": zeit_text(s[3]), "zuletzt": zeit_text(a["zuletzt"]),
                      "dieses": hmac.compare_digest(k, mein)} for k, s, a in browser]
        eintraege += [_geraet_eintrag(g, max(zuletzt.get(g["id"], ("", 0))[1], g.get("zuletzt", 0))) for g in gueltige_geraete(person)]
        eintraege.sort(key=lambda e: e["zuletzt"], reverse=True)
        return sorted(eintraege, key=lambda e: not e["dieses"])

    def abmelden_eintrag(self, person: dict, eintrag_id: str) -> None:
        """Meldet einen eigenen Eintrag der Liste ab: eine Browser-Sitzung (auch in der Datei) oder ein Gerät (sein Schlüssel gilt sofort nicht
        mehr, es muss sich mit Passwort neu anmelden). Ungueltig(TEXT_SITZUNG_UNBEKANNT), wenn die Person ihn nicht hat."""
        with self.lock:
            treffer = next((k for k, s in self.sitzungen.items() if s[0] == person["kennung"]
                            and hmac.compare_digest(self.sitzung_angaben.get(k, {}).get("id", ""), eintrag_id)), None)
            if treffer:
                return self._sitzungen_ersetzen({k: s for k, s in self.sitzungen.items() if k != treffer})
        if not any(g["id"] == eintrag_id for g in person.get("geraete", [])):     # ohne Treffer keine Sperrdatei und kein Lesen der Liste
            raise Ungueltig(TEXT_SITZUNG_UNBEKANNT)
        try:
            with self.liste_lock:
                geraet_entfernen(self.liste, person["kennung"], eintrag_id)
        except Ungueltig:
            raise Ungueltig(TEXT_SITZUNG_UNBEKANNT)
        self.geraet_zuletzt.pop(eintrag_id, None)

    def geraete_beenden(self, kennung: str, von=None) -> int:
        """Entfernt alle Geräte der Person (Schlüssel sofort ungültig); schreibt die Liste nur, wenn sie welche hat. von: Admin, der das tut
        (unter liste_lock geprüft, KeinAdmin). Ungueltig, wenn es die Person nicht gibt. -> Anzahl der bis dahin gültigen Geräte."""
        with self.liste_lock:
            if von:
                self._admin_pruefen(von)
            person = _person(personen_lesen(self.liste), kennung)
            if not person.get("geraete"):
                return 0
            anzahl = len(gueltige_geraete(person))
            geraete_leeren(self.liste, kennung)
        for g in person["geraete"]:
            self.geraet_zuletzt.pop(g["id"], None)
        return anzahl

    def geraet_aktiv(self, person: dict, schluessel: str) -> None:
        """Merkt „zuletzt aktiv“ des Geräts zum Schlüssel im Speicher; in die Liste höchstens alle GERAET_ZULETZT_TAKT (sonst schriebe jeder
        Sync die Datei). Scheitert das Schreiben, bleibt es beim Speicher (Meldung im Log, ohne Einzelheiten)."""
        h, jetzt = schluessel_hash(schluessel), time.time()
        g = next((g for g in gueltige_geraete(person) if hmac.compare_digest(g["hash"], h)), None)
        if not g:
            return
        self.geraet_zuletzt[g["id"]] = (person["kennung"], jetzt)
        if jetzt - g.get("zuletzt", 0) < GERAET_ZULETZT_TAKT:
            return
        try:
            with self.liste_lock:
                geraet_zuletzt_setzen(self.liste, person["kennung"], g["id"], int(jetzt))
        except (OSError, Ungueltig) as e:
            melden_gedrosselt(LOG_GERAET_ZULETZT.format(fehler=type(e).__name__))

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


def _geraet_eintrag(g: dict, zuletzt: float) -> dict:
    """Eintrag der Liste „Angemeldete Geräte“ für ein Gerät; ohne bekannte Aktivität gilt „zuletzt aktiv“ = angemeldet seit. Nie Hash oder Salz."""
    return {"id": g["id"], "typ": "app", "art": g.get("art", ART_APP_SONST), "name": g["name"], "seit": g["seit"],
            "zuletzt": zeit_text(zuletzt) if zuletzt else g["seit"], "dieses": False}


def _sitzung_frisch(s: tuple, jetzt: float) -> bool:
    """Ist die Sitzung (kennung, salz, ablauf, beginn) weder abgelaufen noch älter als SITZUNG_HOECHSTENS?"""
    return s[2] > jetzt and s[3] + SITZUNG_HOECHSTENS > jetzt


def _sitzung_passt(s, person) -> bool:
    """Gehört die Sitzung zum aktuellen Salz der Person (neues Passwort oder Zurücksetzen beenden sie)?"""
    return bool(s and person and "salz" in person and hmac.compare_digest(person["salz"], s[1]))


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


def _passwortfelder(regeln: dict, fokus: bool = False, fehler: bool = False) -> str:
    """Die beiden Felder für ein neues Passwort mit den geltenden Regeln als Hinweis; Fokus und Fehlermarkierung am ersten."""
    return PASSWOERTER.substitute(min=regeln["min"], regeln=html.escape(passwort_regeln_text(regeln)), regeln_id=PASSWORT_REGELN_ID,
                                  passwort_extra=_feld_extra(fokus or fehler, fehler, PASSWORT_REGELN_ID))


def anmeldeformular(personen: list, benutzer: str = "", meldung: str = "", neu_offen: bool = True, vergessen: bool = False) -> str:
    """Anmeldeformular: Benutzername oder E-Mail und Passwort. personen sagt nur, ob sich jemand anmelden kann; Namen stehen nie darin
    (eine Auswahl verriete, wer ein Konto hat). Nach einem Fehler bleibt der eingegebene Name stehen (maskiert, gekürzt), Fokus am Passwort.
    Ohne anmeldbare Personen nur der Hinweis (und der Weg zum Neu anlegen, wenn offen). vergessen: Link „Passwort vergessen?“ (nur mit E-Mail-Versand)."""
    if not personen:
        return _meldung(meldung) + NIEMAND + (NIEMAND_NEU if neu_offen else "")
    return ANMELDEN.substitute(meldung=_meldung(meldung), benutzer=html.escape(benutzer.strip()[:BENUTZER_MAX]), max=BENUTZER_MAX,
                               benutzer_extra=_feld_extra(not benutzer), passwort_extra=_feld_extra(bool(benutzer), bool(meldung), PASSWORT_HINWEIS_ID),
                               hinweis=html.escape(TEXT_CODE_HINWEIS), hinweis_id=PASSWORT_HINWEIS_ID,
                               neu_link=(VERGESSEN_LINK if vergessen else "") + (NEU_LINK if neu_offen else ""))


def vergessenformular(meldung: str = "", benutzer: str = "") -> str:
    """Formular „Passwort vergessen“: Benutzername oder E-Mail; nach einer Meldung bleibt die Eingabe stehen (maskiert, gekürzt)."""
    return VERGESSEN.substitute(meldung=_meldung(meldung), benutzer=html.escape(benutzer[:BENUTZER_MAX]), max=BENUTZER_MAX,
                                benutzer_extra=_feld_extra(True, bool(meldung)))


def zuruecksetzformular(token: str, meldung: str = "", regeln: dict = PASSWORT_REGELN_WERK) -> str:
    """Formular „Neues Passwort“ zum Link (token geht verdeckt mit, seine Form ist schon geprüft); Fokus und Markierung am ersten Passwortfeld."""
    return ZURUECKSETZEN.substitute(meldung=_meldung(meldung), token=html.escape(token), passwoerter=_passwortfelder(regeln, fokus=True, fehler=bool(meldung)))


def bestaetigenformular(art: str, token: str, meldung: str = "") -> str:
    """Seite hinter einem Bestätigungslink: Text und Knopf je nach art („konto“ oder „mail“), Passwortfeld (Fokus, bei einer Meldung markiert)."""
    text, knopf = (TEXT_BESTAETIGEN_KONTO, KNOPF_BESTAETIGEN_KONTO) if art == "konto" else (TEXT_BESTAETIGEN_MAIL, KNOPF_BESTAETIGEN_MAIL)
    return BESTAETIGEN.substitute(meldung=_meldung(meldung), text=text, token=html.escape(token), knopf=knopf,
                                  passwort_extra=_feld_extra(True, bool(meldung)))


def link_ungueltig_seite(vergessen: bool = False) -> str:
    """Seite für einen Link, der nicht (mehr) gilt; mit E-Mail-Versand dazu der Weg zu einem neuen Link."""
    return _meldung(TEXT_LINK_UNGUELTIG) + (VERGESSEN_LINK if vergessen else "") + ZURUECK


def festlegeformular(person: dict, meldung: str = "", code: str = "", benutzer: str = "", regeln: dict = PASSWORT_REGELN_WERK) -> str:
    """Formular „Passwort festlegen“ für eine Person, die noch keines hat, erst nach dem gültigen Einmal-Code (code, geht verdeckt mit, ebenso
    der eingegebene Name benutzer); mit Weg zurück zur Anmeldung. Fokus am ersten Passwortfeld, bei einer Meldung dort markiert."""
    return FESTLEGEN.substitute(meldung=_meldung(meldung), name=html.escape(person["anzeigename"]), benutzer=html.escape(benutzer.strip()[:BENUTZER_MAX]),
                                code=html.escape(code), passwoerter=_passwortfelder(regeln, fokus=True, fehler=bool(meldung)))


def neuformular(meldung: str = "", benutzer: str = "", anzeige: str = "", erste: bool = False, mail: str = "", pflicht: bool = False,
                regeln: dict = PASSWORT_REGELN_WERK) -> str:
    """Formular „Neu anlegen“; Benutzername, Anzeigename und E-Mail-Adresse bleiben bei Fehlern stehen, Passwörter nie. Fokus und Markierung am Feld mit dem Fehler.
    erste: noch niemand angelegt, Hinweis, dass diese Person Admin wird, und kein Weg zurück (die Anmeldeseite führte wieder hierher).
    pflicht: mit E-Mail-Versand ist die Adresse Pflicht (required, eigene Beschriftung), der Benutzername ohne E-Mail-Adresse (Beschriftung, Hinweis)."""
    feld = "passwort" if meldung == passwort_regeln_text(regeln) else FEHLER_FELD.get(meldung, "benutzer")
    return NEU.substitute(erste=ERSTE if erste else "", zurueck="" if erste else ZURUECK, meldung=_meldung(meldung), benutzer=html.escape(benutzer), anzeige=html.escape(anzeige), max=BENUTZER_MAX,
                          hinweis=html.escape(TEXT_BENUTZER_MIT_VERSAND if pflicht else TEXT_BENUTZER), hinweis_id=BENUTZER_HINWEIS_ID,
                          benutzer_label=LABEL_BENUTZER_MIT_VERSAND if pflicht else LABEL_BENUTZER,
                          benutzer_extra=_feld_extra(feld == "benutzer", bool(meldung) and feld == "benutzer", BENUTZER_HINWEIS_ID),
                          anzeige_extra=_feld_extra(feld == "anzeige", feld == "anzeige"),
                          mail=html.escape(mail), mail_extra=_feld_extra(feld == "mail", feld == "mail") + (" required" if pflicht else ""),
                          mail_label=MAIL_PFLICHT if pflicht else MAIL_FREIWILLIG, knopf=KNOPF_NEU_MAIL if pflicht else KNOPF_NEU,
                          passwoerter=_passwortfelder(regeln, feld == "passwort", feld == "passwort"))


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
    Container selbst: Gegenstelle Loopback, nicht weitergeleitet und ANMELDEDIENST_PROXY eingetragen. Ohne ihn kommt ein Proxy auf demselben
    Gerät (Host-Netz, ohne Docker) ebenfalls über Loopback und ist nicht sicher zu erkennen, dann lieber kurz.
    Eingaben: Adresse der Gegenstelle, ob die Anfrage über einen Proxy kam, Person der Sitzung (oder None), ob ANMELDEDIENST_PROXY gesetzt ist. Keine Fehler."""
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
        self.pf.geraet_aktiv(person, self._bearer())
        self._weiterleiten(person, geraet=True)

    def _verteilen(self, person):
        """Host prüfen, eigene Seiten bedienen, sonst mit Sitzung weiterleiten bzw. ohne Sitzung abweisen."""
        self._host_pruefen()
        pfad, m = self.path.split("?")[0], self.command
        eigen = {("GET", "/health"): self._health, ("GET", "/anmeldedienst.css"): self._css, ("GET", "/anmelden"): self._anmeldeseite,
                 ("POST", "/anmelden"): self._anmelden, ("GET", "/abmelden"): self._abmeldeseite, ("POST", "/abmelden"): self._abmelden,
                 ("GET", "/neu"): self._neuseite, ("POST", "/neu"): self._neu, ("POST", "/anmeldedienst/name"): self._name_aendern,
                 ("POST", "/anmeldedienst/benutzer"): self._benutzer_aendern, ("POST", "/anmeldedienst/mail"): self._mail_aendern, ("GET", "/anmeldedienst/personen"): self._admin_liste,
                 ("POST", "/anmeldedienst/selbst-loeschen"): self._selbst_loeschen, ("POST", "/anmeldedienst/geraet"): self._geraet_anmelden,
                 ("GET", "/anmeldedienst/geraete"): self._geraete_liste, ("POST", "/anmeldedienst/geraet-entfernen"): self._geraet_entfernen,
                 ("GET", "/anmeldedienst/sitzungen"): self._sitzungen_liste, ("POST", "/anmeldedienst/sitzung-beenden"): self._sitzung_beenden,
                 ("POST", "/anmeldedienst/sitzungen-beenden"): self._andere_beenden,
                 ("GET", "/passwort-vergessen"): self._vergessen_seite, ("POST", "/passwort-vergessen"): self._vergessen,
                 ("GET", "/" + WEG_ZURUECKSETZEN): self._zuruecksetzen_seite, ("POST", "/" + WEG_ZURUECKSETZEN): self._zuruecksetzen,
                 ("GET", "/" + WEG_BESTAETIGEN): self._bestaetigen_seite, ("POST", "/" + WEG_BESTAETIGEN): self._bestaetigen}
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
        """Kommt die Anfrage vom eingetragenen Proxy (ANMELDEDIENST_PROXY)? Nur dann gelten seine Weiterleitungs-Köpfe."""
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
        """Schlüssel der Gegenstelle für die Sperren. Kommt die Anfrage vom eingetragenen Proxy (ANMELDEDIENST_PROXY), gilt der letzte Eintrag
        von X-Forwarded-For über alle Kopfzeilen (den setzt der eigene Proxy, frühere kann jeder fälschen, auch als eigene Zeile); sonst die Gegenstelle selbst."""
        gegenstelle = self.client_address[0]
        weiter = ",".join(self.headers.get_all("X-Forwarded-For") or []).split(",")[-1].strip()
        if weiter and not self.pf.proxy:
            self._proxy_hinweis()
        return "@" + adresse_kuerzen(weiter if self._vom_proxy() and weiter else gegenstelle)

    def _proxy_hinweis(self) -> None:
        """Einmal je Lauf ins Protokoll: Anfragen tragen X-Forwarded-For, ANMELDEDIENST_PROXY ist aber leer (Sperren zählen dann für alle zusammen)."""
        if not self.pf.proxy_gemeldet:
            self.pf.proxy_gemeldet = True
            print(TEXT_PROXY_FEHLT, flush=True)

    def _versuch_schluessel(self, kennung: str) -> str:
        """Sperrschlüssel für Anmeldeversuche: wer (eingegebener Name als Hash, bei selbst-loeschen die ID) und Adresse zusammen. So sperren Fremde
        mit falschen Passwörtern nur sich selbst aus, nicht die Person an ihren eigenen Geräten; sperre_adresse begrenzt weiter alle Versuche einer Adresse."""
        return kennung + self._adresse()

    def _name_und_schluessel(self, eingabe, personen=None) -> tuple:
        """Zum eingegebenen Namen (anmeldename): die Person (aus personen, sonst die anmeldbaren), wer für die Sperre über alle Adressen
        und der Sperrschlüssel je Name und Adresse. wer gilt je eingegebenem Namen, für bekannte und unbekannte gleich: hinge er an der ID,
        verriete eine 429 auf einem nie probierten Namen (etwa der Mail), dass er zum selben Konto gehört (Sicherheitsfund A1, 14.12.2026).
        Benutzername, E-Mail und ID derselben Person zählen getrennt wie fremde Namen. Gespeichert wird nur der Hash des Namens.
        -> (Person oder None, wer, Sperrschlüssel)."""
        name = anmeldename(eingabe)
        person = person_zum_namen(personen, name) if personen is not None else self.pf.person_zur_anmeldung(name)
        name_hash = schluessel_hash(name)
        return person, NAME_VORSATZ + name_hash, self._versuch_schluessel(name_hash)

    def _einloggen(self, person: dict, formular: bool, schluessel: str = "") -> None:
        """Neue Sitzung und Cookies; Formular weiter zur App, JSON {"ok": true}. schluessel: Sperrschlüssel des Versuchs (siehe _erfolg)."""
        self._erfolg(person["kennung"], schluessel)
        kopf = self._cookies(self.pf.sitzung_neu(person, self._https(), art_aus_ua(self.headers.get("User-Agent") or "")), person["kennung"], SITZUNG_DAUER)
        if self._https():                                       # ohne TLS ginge die langlebige Marke im Klartext übers Netz
            kopf["Set-Cookie"].append(self._bekannt_keks(person))
        if formular:
            return self._umleiten("/", kopf)
        self._json(200, {"ok": True}, kopf)

    def _erfolg(self, kennung: str, schluessel: str = "") -> None:
        """Richtiges Passwort: Zähler des Sperrschlüssels (eingegebener Name an dieser Adresse) zurück, die Adresse gilt als bekannt. sperre_gesamt
        bleibt bewusst stehen: sonst bekäme ein Angreifer nach jeder echten Anmeldung wieder GESAMT_GRENZE Versuche."""
        if schluessel:
            self.pf.sperre_person.erfolg(schluessel)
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
        """Kam die Anfrage über einen Proxy: vom eingetragenen ANMELDEDIENST_PROXY oder mit einem Kopf aus PROXY_KOEPFE?"""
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
        self._seite(200, "Anmelden", anmeldeformular(self.pf.anmeldbar(), neu_offen=self.pf.neu_offen(), vergessen=bool(self.pf.smtp)))

    def _anmelden(self, _person) -> None:
        """Prüft Herkunft, Sperre und Passwort zum eingegebenen Namen (Feld „benutzer“: Benutzername oder E-Mail; ältere Apps und Formulare
        schicken die ID im Feld „kennung“). Unbekannt, gesperrt und falsch antworten gleich (TEXT_FALSCH, gleiche Rechenzeit über die Attrappe).
        Ein Konto ohne Passwort geht über _offen_anmelden (von außen nicht zu unterscheiden). Bei Erfolg neue Sitzung und weiter zur App."""
        self._herkunft_pruefen()
        formular, d = not self._ist_json(), self._felder()
        eingabe = d.get("benutzer", d.get("kennung", ""))        # _felder: nur Text
        person, wer, schluessel = self._name_und_schluessel(eingabe)
        if person and person.get("passwort_offen"):
            return self._offen_anmelden(person, d, formular, (schluessel, wer), eingabe)
        kennung = person["kennung"] if person else ""
        if self._gesperrt(schluessel, wer, kennung):
            return self._abgelehnt(formular, 429, TEXT_GESPERRT, eingabe)
        ok = self._passwort_versuch(person, schluessel, wer, d.get("passwort", ""), kennung)
        if ok is None:
            return self._abgelehnt(formular, 429, TEXT_GESPERRT, eingabe)
        if not ok:
            return self._abgelehnt(formular, 401, TEXT_FALSCH, eingabe)
        self._einloggen(person, formular, schluessel)

    def _gesperrt(self, schluessel: str, wer: str, kennung: str | None = None) -> bool:
        """Gesperrt? Der Sperrschlüssel (siehe _versuch_schluessel; bei selbst-loeschen die ID), die Adresse, oder wer (eingegebener Name,
        siehe _name_und_schluessel; bei Link und selbst-loeschen die ID) über alle Adressen zusammen, solange sich die Person kennung
        (ohne Angabe wer; "" für Unbekannte) weder von dieser Adresse zuletzt angemeldet hat noch der Browser ihre Marke „bekannter Browser“
        trägt (sonst sperrten Fremde sie für jede neue Adresse aus: Handy unterwegs, nach einem Neustart)."""
        adresse, kennung = self._adresse(), wer if kennung is None else kennung
        return (self.pf.sperre_person.gesperrt(schluessel) or self.pf.sperre_adresse.gesperrt(adresse)
                or (self.pf.sperre_gesamt.gesperrt(wer) and not self.pf.ist_bekannt(kennung, adresse) and not self._bekannter_browser(kennung)))

    def _bekannter_browser(self, wer: str) -> bool:
        """Trägt die Anfrage eine gültige Marke „bekannter Browser“ der Person wer? Unbekannte (wer ohne Person) nie."""
        marke = self._cookie(BEKANNT_COOKIE)
        return bool(marke) and bekannt_marke_gueltig(self.pf.person_aktuell(wer), marke)

    def _fehlversuch(self, schluessel: str, wer: str) -> None:
        """Zählt einen Fehlversuch für den Sperrschlüssel, die Adresse und wer über alle Adressen."""
        self.pf.sperre_person.fehlversuch(schluessel)
        self.pf.sperre_adresse.fehlversuch(self._adresse())
        self.pf.sperre_gesamt.fehlversuch(wer)

    def _passwort_versuch(self, person, schluessel: str, wer: str, passwort: str, kennung: str | None = None):
        """Prüft das Passwort unter der Sperre -> None (gesperrt), True oder False. Sperre prüfen, rechnen und Fehlversuch zählen geschehen
        zusammen unter `rechnen`: so können gleichzeitige Versuche die Sperre nicht überholen (höchstens GLEICHZEITIG_RECHNEN - 1 zu viel).
        kennung: Person für die Ausnahme bekannte Adresse und bekannter Browser (siehe _gesperrt)."""
        with self.pf.rechnen:
            if self._gesperrt(schluessel, wer, kennung):
                return None
            ok = passwort_pruefen(person, passwort)
            if not ok:
                self._fehlversuch(schluessel, wer)
        return ok

    def _abgelehnt(self, formular: bool, status: int, text: str, eingabe: str) -> None:
        """Abgelehnte Anmeldung: Formular mit Meldung (der eingegebene Name bleibt stehen) oder JSON-Fehler."""
        self._antwort_fuer(formular, status, text, "Anmelden", anmeldeformular(self.pf.anmeldbar(), eingabe, text, self.pf.neu_offen(), bool(self.pf.smtp)))

    def _offen_anmelden(self, person: dict, d: dict, formular: bool, schluessel_wer: tuple, eingabe: str) -> None:
        """Anmelden an einem Konto ohne Passwort (Entscheidung des Entwicklers 30.11.2026: der Zustand bleibt verborgen). Der Einmal-Code steht
        im Feld „passwort“ (erster Schritt) oder im Feld „code“ (Festlegen, mit „passwort2“). Passt er nicht, ist es ein falsches Passwort:
        Attrappe gegen die Rechenzeit, Fehlversuch, 429 bei Sperre, sonst 401, dieselbe Seite wie bei jedem Konto. Passt er, hält keine Sperre
        auf (96 Bit Zufall errät niemand; so verzögert kein Fremder das erste Anmelden): erst „Passwort festlegen“ (JSON 409), dann _festlegen."""
        schluessel, wer = schluessel_wer                                    # Sperrschlüssel und wer wie bei _anmelden
        code = d.get(CODE_FELD, "") if "passwort2" in d else d.get("passwort", "")
        passt = code_passt(person, code)
        if not passt and self._gesperrt(schluessel, wer, person["kennung"]):     # vor `rechnen` wie beim festen Konto: gleiche Wartezeit bei Sperre
            return self._abgelehnt(formular, 429, TEXT_GESPERRT, eingabe)
        if not passt:
            ok = self._passwort_versuch(None, schluessel, wer, code if isinstance(code, str) else "", person["kennung"])
            return self._abgelehnt(formular, *((429, TEXT_GESPERRT) if ok is None else (401, TEXT_FALSCH)), eingabe)
        if "passwort2" not in d:
            if not formular:
                raise Eingabefehler(TEXT_FESTLEGEN, 409)
            return self._seite(200, "Passwort festlegen", festlegeformular(person, code=code, benutzer=eingabe, regeln=self.pf.passwort_regeln()))
        self._festlegen(person, d, formular, code, (schluessel, eingabe))

    def _festlegen(self, person: dict, d: dict, formular: bool, code: str, versuch: tuple) -> None:
        """Nach gültigem Einmal-Code: das zweimal eingegebene Passwort speichern und anmelden. Ungleich oder zu kurz: 400 mit dem Formular
        (Code geht wieder verdeckt mit). Ist der Code inzwischen verbraucht oder ersetzt (Prüfung auf der frisch gelesenen Liste): wie falsch, 401.
        versuch: (Sperrschlüssel, eingegebener Name)."""
        schluessel, eingabe = versuch
        try:
            passwort = neues_passwort(d.get("passwort", ""), d["passwort2"], self.pf.passwort_regeln())
        except Ungueltig as e:
            return self._antwort_fuer(formular, 400, str(e), "Passwort festlegen", festlegeformular(person, str(e), code, eingabe, self.pf.passwort_regeln()))
        with self.pf.rechnen:                                    # nur der Hash; die Liste ändert passwort_eintragen danach kurz unter liste_lock
            neu = passwort_hash(passwort)
        try:
            with self.pf.liste_lock:
                person = passwort_eintragen(self.pf.liste, person["kennung"], neu, nur_offen=True, code=code)
        except Ungueltig:
            return self._abgelehnt(formular, 401, TEXT_FALSCH, eingabe)
        self._einloggen(person, formular, schluessel)

    # --- Mail-Wege (N15): nur mit E-Mail-Versand ---

    def _ohne_mail(self) -> bool:
        """Ohne E-Mail-Versand gibt es die Mail-Wege nicht: GET geht zur Anmeldung, sonst 404. -> True, wenn damit schon geantwortet ist."""
        if self.pf.smtp:
            return False
        if self.command != "GET":
            raise Eingabefehler(TEXT_NICHT_GEFUNDEN, 404)
        self._umleiten("/anmelden")
        return True

    def _link_token(self) -> str:
        """Der Token aus der Abfrage (?t=…) eines Links, leer ohne."""
        return urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get(LINK_FELD, [""])[0]

    def _link_gesperrt(self, formular: bool, titel: str) -> bool:
        """Zu viele falsche Links von dieser Adresse? Dann 429 (Seite oder JSON). -> True, wenn damit geantwortet ist."""
        if not self.pf.sperre_link.gesperrt(self._adresse()):
            return False
        self._antwort_fuer(formular, 429, TEXT_GESPERRT, titel, _meldung(TEXT_GESPERRT) + ZURUECK)
        return True

    def _link_falsch(self, formular: bool, titel: str) -> None:
        """Falscher oder abgelaufener Link: zählt je Adresse (gegen Durchprobieren), 400 mit der Seite „ungültig“."""
        self.pf.sperre_link.fehlversuch(self._adresse())
        self._antwort_fuer(formular, 400, TEXT_LINK_UNGUELTIG, titel, link_ungueltig_seite(vergessen=True))

    def _vergessen_seite(self, _person) -> None:
        """GET /passwort-vergessen: das Formular."""
        if not self._ohne_mail():
            self._seite(200, TITEL_VERGESSEN, vergessenformular())

    def _vergessen(self, _person) -> None:
        """POST /passwort-vergessen {benutzer}: von der eigenen Seite, höchstens VERGESSEN_GRENZE je Adresse und Stunde (sonst 429). Die Antwort ist
        für jede Eingabe gleich und kommt sofort; Suchen und Versand erledigt die Post (zuruecksetzen_schicken)."""
        if self._ohne_mail():
            return
        self._herkunft_pruefen()
        formular, d = not self._ist_json(), self._felder()
        eingabe, adresse = d.get("benutzer", ""), self._adresse()
        if self.pf.sperre_vergessen_adresse.gesperrt(adresse):
            return self._antwort_fuer(formular, 429, TEXT_GESPERRT, TITEL_VERGESSEN, vergessenformular(TEXT_GESPERRT, eingabe))
        self.pf.sperre_vergessen_adresse.fehlversuch(adresse)
        self.pf.auftrag(lambda: self.pf.zuruecksetzen_schicken(eingabe))
        if formular:
            return self._seite(200, TITEL_VERGESSEN, VERGESSEN_GESENDET)
        self._json(200, {"ok": True})

    def _zuruecksetzen_seite(self, _person) -> None:
        """GET /zuruecksetzen?t=…: gilt der Link, das Formular für das neue Passwort (der Link bleibt dabei gültig: Mail-Scanner rufen Links ab),
        sonst 400 „ungültig“; nach zu vielen falschen 429."""
        if self._ohne_mail() or self._link_gesperrt(True, TITEL_ZURUECKSETZEN):
            return
        token = self._link_token()
        person = person_zum_link(self.pf.liste_gelesen()["personen"], FELD_ZURUECKSETZEN, token)
        if person is None or person.get("gesperrt"):
            return self._link_falsch(True, TITEL_ZURUECKSETZEN)
        self._seite(200, TITEL_ZURUECKSETZEN, zuruecksetzformular(token, regeln=self.pf.passwort_regeln()))

    def _zuruecksetzen(self, _person) -> None:
        """POST /zuruecksetzen {t, passwort, passwort2}: von der eigenen Seite; erst den Link prüfen, dann die Passwortregeln (400 mit Formular),
        dann unter der Sperre der Liste speichern (passwort_neu_per_link: Link verbraucht, Sitzungen beendet). 200 „geändert“, sonst 400 „ungültig“."""
        if self._ohne_mail():
            return
        self._herkunft_pruefen()
        formular, d = not self._ist_json(), self._felder()
        if self._link_gesperrt(formular, TITEL_ZURUECKSETZEN):
            return
        token = d.get(LINK_FELD, "")
        if person_zum_link(self.pf.liste_gelesen()["personen"], FELD_ZURUECKSETZEN, token) is None:
            return self._link_falsch(formular, TITEL_ZURUECKSETZEN)
        try:
            passwort = neues_passwort(d.get("passwort", ""), d.get("passwort2", ""), self.pf.passwort_regeln())
        except Ungueltig as e:
            return self._antwort_fuer(formular, 400, str(e), TITEL_ZURUECKSETZEN, zuruecksetzformular(token, str(e), self.pf.passwort_regeln()))
        with self.pf.rechnen:
            neu = passwort_hash(passwort)
        try:
            self.pf.passwort_neu_per_link(token, neu)
        except Ungueltig:
            return self._link_falsch(formular, TITEL_ZURUECKSETZEN)
        if formular:
            return self._seite(200, TITEL_ZURUECKSETZEN, PASSWORT_GEAENDERT)
        self._json(200, {"ok": True})

    def _neuseite(self, person) -> None:
        """Formular „Neu anlegen“; angemeldet geht es gleich zur App."""
        if person:
            return self._umleiten("/")
        if not self.pf.neu_offen():
            return self._seite(200, "Neu anlegen", NEU_ZU)
        self._seite(200, "Neu anlegen", neuformular(erste=not personen_lesen(self.pf.liste), pflicht=bool(self.pf.smtp), regeln=self.pf.passwort_regeln()))

    def _neu(self, _person) -> None:
        """Neue Person von der Anmeldeseite (frei für alle, die sie erreichen): Herkunft, Ratenbegrenzung je Adresse, Regeln wie beim Befehl.
        Danach läuft ihr Dienst und sie ist angemeldet. Fehler: Formular mit Meldung (Eingaben außer Passwort bleiben) bzw. JSON {"fehler": …}.
        Mit E-Mail-Versand ist die Adresse Pflicht und die Anlage wartet auf den Link (anlage_vormerken in der Post, 200 bzw. JSON 202): Ob die
        Adresse frei ist, prüft erst die Post, die Antwort ist für jede Adresse gleich."""
        self._herkunft_pruefen()
        formular, d = not self._ist_json(), self._felder()
        benutzer, anzeige, mail = d.get("benutzer", ""), d.get("anzeige", ""), d.get("mail", "")
        with self.pf.anlage_lock:                                # prüfen, anlegen und zählen in einem Schritt: gleichzeitige Anfragen überholen die Grenze nicht
            if not self.pf.neu_offen():
                return self._antwort_fuer(formular, 403, TEXT_NEU_ZU, "Neu anlegen", NEU_ZU)
            if gesperrt := self._anlage_gesperrt():
                return self._antwort_fuer(formular, 429, gesperrt, "Neu anlegen", neuformular(gesperrt, benutzer, anzeige, mail=mail, pflicht=bool(self.pf.smtp), regeln=self.pf.passwort_regeln()))
            try:
                passwort = neues_passwort(d.get("passwort", ""), d.get("passwort2", ""), self.pf.passwort_regeln())
                if self.pf.smtp and isinstance(benutzer, str) and "@" in benutzer:
                    raise Ungueltig(TEXT_BENUTZER_OHNE_AT)        # sonst verriete „nicht frei“, ob eine Person diese Adresse hat
                personen = self.pf.liste_gelesen()["personen"]
                namen = neue_namen(personen, benutzer, anzeige)  # billig vor dem Hash; person_anlegen prüft unter der Sperre erneut
                if self.pf.smtp:
                    return self._neu_vormerken(formular, namen, mail_pflicht(mail), passwort)
                neue_mail(personen, mail)
                with self.pf.rechnen:                            # nur der Passwort-Hash, das Warten auf den Dienst danach
                    person = self.pf.person_neu(benutzer, anzeige, passwort, mail=mail)
            except Ungueltig as e:
                self.pf.sperre_neu_fehler.fehlversuch(self._adresse())   # jede Fehlanfrage zählt: sonst ließen sich vergebene Namen unbegrenzt raten
                text = NICHT_FREI.get(str(e), str(e))
                return self._antwort_fuer(formular, 400, text, "Neu anlegen", neuformular(text, benutzer, anzeige, mail=mail, pflicht=bool(self.pf.smtp), regeln=self.pf.passwort_regeln()))
            self.pf.sperre_anlage.fehlversuch(self._adresse())    # zählt Anlagen (Massenanlage); Fehler zählt sperre_neu_fehler
        self.pf.bereit(person)
        self._einloggen(person, formular)

    def _neu_vormerken(self, formular: bool, namen: tuple, mail: str, passwort: str) -> None:
        """Läuft in _neu unter anlage_lock: Passwort-Hash rechnen (auch bei vergebener Adresse, gleiche Laufzeit), als Anlage zählen, die Post vormerken lassen
        und antworten, dass eine Mail unterwegs ist, falls die Adresse frei ist."""
        with self.pf.rechnen:
            geheim = passwort_hash(passwort)
        self.pf.sperre_anlage.fehlversuch(self._adresse())
        self.pf.auftrag(lambda: self.pf.anlage_vormerken(*namen, mail, geheim, passwort))
        text = TEXT_NEU_GESENDET.format(mail=mail)
        if formular:
            return self._seite(200, "Neu anlegen", f'<p role="status">{html.escape(text)}</p>\n' + ZURUECK)
        self._json(202, {"ok": True, "hinweis": text})

    def _bestaetigen_seite(self, _person) -> None:
        """GET /bestaetigen?t=…: gilt der Link, eine Seite mit Knopf (erst der Knopf legt das Konto an: Mail-Scanner rufen Links ab); sonst 400."""
        if self._ohne_mail() or self._link_gesperrt(True, TITEL_BESTAETIGEN):
            return
        token = self._link_token()
        art, _ = self._bestaetigen_art(token)
        if art is None:
            return self._link_falsch(True, TITEL_BESTAETIGEN)
        self._seite(200, TITEL_BESTAETIGEN, bestaetigenformular(art, token))

    def _bestaetigen_art(self, token) -> tuple:
        """Wozu gehört der Link? -> ("konto", wartende Anlage), ("mail", nicht gesperrte Person mit neuer Adresse) oder (None, None)."""
        liste = self.pf.liste_gelesen()
        if (anlage := person_zum_link(liste.get(AUSSTEHEND, []), FELD_LINK, token)) is not None:
            return "konto", anlage
        if (person := person_zum_link(liste["personen"], FELD_MAIL_NEU, token)) is not None and not person.get("gesperrt"):
            return "mail", person
        return None, None

    def _bestaetigen(self, _person) -> None:
        """POST /bestaetigen {t, passwort}: von der eigenen Seite, mit dem Passwort der Anlage bzw. der Person (_bestaetigen_passwort: falsch 401, gesperrt 429).
        Link einer neuen Adresse: sie gilt (mail_neu_bestaetigen), 200. Sonst legt er die Person aus der wartenden Anlage an (konto_bestaetigen),
        wartet auf ihren Dienst und meldet sie an. Falscher oder abgelaufener Link 400; Name oder Adresse inzwischen vergeben, kein Platz mehr oder
        „Neu anlegen“ zu: 409 mit der Meldung."""
        if self._ohne_mail():
            return
        self._herkunft_pruefen()
        formular, d = not self._ist_json(), self._felder()
        if self._link_gesperrt(formular, TITEL_BESTAETIGEN):
            return
        token, passwort = d.get(LINK_FELD, ""), d.get("passwort", "")
        art, wer = self._bestaetigen_art(token)
        if art is None:
            return self._link_falsch(formular, TITEL_BESTAETIGEN)
        if status := self._bestaetigen_passwort(art, wer, passwort if isinstance(passwort, str) else "", token):
            text = TEXT_GESPERRT if status == 429 else TEXT_PASSWORT_FALSCH
            return self._antwort_fuer(formular, status, text, TITEL_BESTAETIGEN, bestaetigenformular(art, token, text))
        try:
            if art == "mail":
                with self.pf.liste_lock:
                    mail_neu_bestaetigen(self.pf.liste, token)
                return self._seite(200, TITEL_BESTAETIGEN, MAIL_BESTAETIGT) if formular else self._json(200, {"ok": True})
            person = self.pf.konto_bestaetigen(token, wer["geheim"])
        except Ungueltig as e:
            if str(e) == TEXT_LINK_UNGUELTIG:
                return self._link_falsch(formular, TITEL_BESTAETIGEN)
            text = NICHT_FREI.get(str(e), str(e))
            return self._antwort_fuer(formular, 409, text, TITEL_BESTAETIGEN, _meldung(text) + ZURUECK)
        self.pf.bereit(person)
        self._einloggen(person, formular)

    def _bestaetigen_passwort(self, art: str, wer: dict, passwort: str, token: str) -> int:
        """Passwort am Knopf hinter dem Link -> 0 (richtig), 401 (falsch) oder 429 (gesperrt). Wartende Anlage: zählt je Adresse (sperre_link)
        und je Link (_ausstehend_fehlversuch: nach MAIL_NEU_FEHLER_MAX falschen Passwörtern gilt der Link nicht mehr).
        Neue Adresse einer Person (M1): dieselbe Sperre wie beim Anmelden (_passwort_versuch, je Person über alle Adressen), dazu
        mail_neu_fehlversuch, damit der Link nach MAIL_NEU_FEHLER_MAX falschen Passwörtern nicht mehr gilt."""
        if art == "konto":
            with self.pf.rechnen:
                richtig = passwort_pruefen(wer["geheim"], passwort)
            if not richtig:
                self.pf.sperre_link.fehlversuch(self._adresse())
                with self.pf.liste_lock:
                    _liste_aendern(self.pf.liste, lambda daten: _ausstehend_fehlversuch(daten, token))
            return 0 if richtig else 401
        ok = self._passwort_versuch(wer, wer["kennung"], wer["kennung"], passwort)
        if ok is None:
            return 429
        if not ok:
            with self.pf.liste_lock:
                mail_neu_fehlversuch(self.pf.liste, wer["kennung"])
        return 0 if ok else 401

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

    def _gezaehlt(self, auftrag):
        """Eigenen Benutzernamen oder eigene Adresse setzen, mit Fehlerzählung je Adresse wie beim Neu anlegen (sperre_neu_fehler):
        sonst ließe sich über „hat schon eine andere Person“ unbegrenzt prüfen, welche Namen es gibt. Vergeben heißt wie dort nur „kann man nicht nehmen“.
        Gesperrt: 429, sonst wie _regeln."""
        if self.pf.sperre_neu_fehler.gesperrt(self._adresse()):
            raise Eingabefehler(TEXT_GESPERRT, 429)
        try:
            with self.pf.liste_lock:
                return self._regeln(auftrag)
        except Eingabefehler as e:
            self.pf.sperre_neu_fehler.fehlversuch(self._adresse())
            raise Eingabefehler(NICHT_FREI.get(str(e), str(e)), e.status, e.kopf) from None

    def _name_aendern(self, person) -> None:
        """POST /anmeldedienst/name {"name": …}: eigener Anzeigename, nur mit Sitzung und von der eigenen Seite (JSON Pflicht).
        200 {"ok": true, "name": …}; 400 bei ungültigem Namen, 401 ohne Sitzung, 403 fremde Seite, 415 ohne JSON. Geht nie an den Dienst."""
        daten = self._json_auftrag(person)
        with self.pf.liste_lock:
            name = self._regeln(lambda: name_setzen(self.pf.liste, person["kennung"], daten.get("name")))
        self._json(200, {"ok": True, "name": name})

    def _benutzer_aendern(self, person) -> None:
        """POST /anmeldedienst/benutzer {"benutzer": …}: eigener Benutzername (Regeln wie beim Anlegen), Antworten wie bei /anmeldedienst/name.
        Die Sitzung bleibt (sie hängt an der ID). 200 {"ok": true, "benutzer": …}. Mit E-Mail-Versand kein @ (N2, wie in _neu): sonst würde der
        Name zur Anmelde-Adresse ohne Bestätigung; bei gestörtem Versand 503 (_versand_heil_pruefen)."""
        daten = self._json_auftrag(person)
        benutzer = daten.get("benutzer")
        if isinstance(benutzer, str) and "@" in benutzer:
            self._versand_heil_pruefen()

        def setzen():
            """Unter liste_lock (_gezaehlt): @ ablehnen, sonst benutzer_setzen."""
            if self.pf.smtp and isinstance(benutzer, str) and "@" in benutzer:
                raise Ungueltig(TEXT_BENUTZER_OHNE_AT)
            return benutzer_setzen(self.pf.liste, person["kennung"], benutzer)
        neu = self._gezaehlt(setzen)
        self._json(200, {"ok": True, "benutzer": neu["benutzer"]})

    def _mail_aendern(self, person) -> None:
        """POST /anmeldedienst/mail {"mail": …}: eigene E-Mail-Adresse zum Anmelden (leer: keine), Antworten wie bei /anmeldedienst/name.
        200 {"ok": true, "mail": …}; 400 ungültig oder vergeben; 503 neue Adresse bei gestörtem Versand (_versand_heil_pruefen)."""
        daten = self._json_auftrag(person)
        if isinstance(daten.get("mail"), str) and daten["mail"].strip():
            self._versand_heil_pruefen()
            if self.pf.smtp:
                return self._mail_vormerken(person, daten["mail"])
        neu = self._gezaehlt(lambda: mail_setzen(self.pf.liste, person["kennung"], daten.get("mail")))
        self._json(200, {"ok": True, "mail": neu.get("mail", "")})

    def _versand_heil_pruefen(self) -> None:
        """A4: Ist der Versand eingetragen, aber gestört, gilt keine neue Anmelde-Adresse (Adresse oder Benutzername mit @), weil die Bestätigung
        fehlen würde. Fehler: Eingabefehler 503 mit TEXT_MAIL_GESTOERT_AENDERN. Ohne eingetragenen Versand nie (Adresse gilt dann sofort, unbestätigt)."""
        if self.pf.mail_gestoert():
            raise Eingabefehler(TEXT_MAIL_GESTOERT_AENDERN, 503)

    def _mail_vormerken(self, person: dict, mail: str) -> None:
        """Mit E-Mail-Versand: neue eigene Adresse erst nach dem Link (mail_neu_vormerken), Mail über die Post nur, wenn die Adresse frei ist (mail_frei).
        Ein neuer Link frühestens nach ERNEUT_NACH (sonst 429, geprüft unter der Sperre), auch nach einer vergebenen Adresse; die Mail geht erst danach
        in die Post. 200 {"ok", "mail" (die bisherige), "ausstehend" (die neue)}, gleich für freie und vergebene Adressen (keine Aufzählung);
        400 nur bei ungültiger Form."""
        token, link_hash = link_neu()
        try:
            with self.pf.liste_lock:
                adresse = mail_neu_vormerken(self.pf.liste, person["kennung"], mail, link_hash)
        except Ungueltig as e:
            raise Eingabefehler(str(e), 429 if str(e) == TEXT_ERNEUT_WARTEN else 400)
        text = MAIL_NEU.substitute(link=self.pf.link(WEG_BESTAETIGEN, token), stunden=BESTAETIGEN_DAUER // 3600)
        self.pf.auftrag(lambda: mail_frei(self.pf.liste, adresse, person["kennung"]) and self.pf.versenden(adresse, BETREFF_MAIL_NEU, text))
        self._json(200, {"ok": True, "mail": person.get("mail", ""), "ausstehend": adresse})

    def _admin_liste(self, person) -> None:
        """GET /anmeldedienst/personen (nur Admins, eigene Seite): {"personen": [{id, benutzer, mail ("" ohne), anzeige, admin, gesperrt, passwort_offen, geraete (Anzahl),
        mail_bestaetigt}], "neu_anlegen_offen": bool, "neu_anlegen_grund": "" oder Text, "papierkorb": [{name, datum, groesse}], "mail_versand": bool, "smtp_vorlagen": [smtp_vorlage_pruefen],
        "smtp": smtp_anzeige, "passwort_regeln": passwort_regeln,
        "anmeldesperren": Anmeldedienst.anmeldesperren}. Keine Pfade, Anschlüsse der Personen, Hashes und nie das SMTP-Passwort (nur „gesetzt“ ja/nein)."""
        if not person:
            raise Eingabefehler(TEXT_KEINE_SITZUNG, 401)
        self._herkunft_pruefen()
        if not _aktiver_admin(person):
            raise Eingabefehler(TEXT_KEIN_ADMIN, 403)
        personen = [{"id": p["kennung"], "benutzer": p["benutzer"], "mail": p["mail"] if isinstance(p.get("mail"), str) else "", "anzeige": p["anzeigename"], "admin": bool(p.get("admin")),
                     "gesperrt": bool(p.get("gesperrt")), "passwort_offen": bool(p.get("passwort_offen")), "geraete": len(gueltige_geraete(p)),
                     "mail_bestaetigt": bool(p.get(FELD_MAIL_BESTAETIGT))}
                    for p in personen_lesen(self.pf.liste)]
        gelesen = self.pf.smtp_gelesen()
        self._json(200, {"personen": personen, "neu_anlegen_offen": self.pf.neu_offen(),
                         "neu_anlegen_grund": TEXT_NEU_MAIL_GESTOERT if self.pf.mail_gestoert() else "", "papierkorb": self.pf.papierkorb_liste(),
                         "mail_versand": bool(gelesen[0]), "smtp_vorlagen": self.pf.smtp_vorlagen, "smtp": smtp_anzeige(self.pf.daten, gelesen),
                         "passwort_regeln": self.pf.passwort_regeln(),
                         "anmeldesperren": self.pf.anmeldesperren()})

    def _admin(self, person, aktion: str) -> None:
        """POST /anmeldedienst/admin/…: Sitzung, eigene Seite, JSON, Admin (sonst 401/403/415/403); dann die Aktion.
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

    def _admin_sitzungen_beenden(self, d: dict, von: str) -> dict:
        """{id}: alle Sitzungen und Geräte der Person beenden (sie muss sich überall neu anmelden) -> {"beendet": Anzahl}.
        Wählt der Admin sich selbst, bleibt die gerade benutzte Sitzung (sonst wäre er nach der Meldung abgemeldet)."""
        kennung = self._id(d)
        geraete = self.pf.geraete_beenden(kennung, von)
        ausser = schluessel_hash(self._sitzung()) if kennung == von else ""
        return {"beendet": self.pf.sitzungen_beenden(kennung, ausser=ausser) + geraete}

    def _admin_sperren(self, d: dict, von: str) -> None:
        """{id, gesperrt}: sperren oder entsperren."""
        self.pf.sperren(self._id(d), self._schalter(d, "gesperrt"), von)

    def _admin_anmeldesperre(self, d: dict, von: str) -> None:
        """{id}: Sperre nach Fehlversuchen für die Namen der Person aufheben (Z10)."""
        self.pf.anmeldesperre_aufheben(self._id(d), von)

    def _admin_neu_anlegen(self, d: dict, von: str) -> None:
        """{offen}: Schalter „Neu anlegen“."""
        self.pf.neu_schalten(self._schalter(d, "offen"), von)

    def _admin_passwort_regeln(self, d: dict, von: str) -> dict:
        """{min, gross, klein, zahl, sonder}: Passwort-Regeln -> {"passwort_regeln": …}."""
        return {"passwort_regeln": self.pf.passwort_regeln_setzen(d, von)}

    def _admin_mail(self, d: dict, von: str) -> dict:
        """{id, mail}: E-Mail-Adresse einer Person setzen oder entfernen (leer)."""
        return {"mail": self.pf.mail(self._id(d), d.get("mail"), von)}

    def _admin_test_mail(self, _d: dict, von: str) -> None:
        """{}: Test-Mail an die eigene bestätigte Adresse (test_mail)."""
        self.pf.test_mail(von)

    def _admin_smtp(self, d: dict, von: str) -> dict:
        """{host, port, verschluesselung, benutzer, absender, basis, passwort}: E-Mail-Versand einrichten -> {"smtp": smtp_anzeige}."""
        return {"smtp": self.pf.smtp_einrichten(d, von)}

    def _admin_smtp_passwort_weg(self, _d: dict, von: str) -> dict:
        """{}: gespeichertes SMTP-Passwort entfernen -> {"smtp": smtp_anzeige}."""
        return {"smtp": self.pf.smtp_passwort_weg(von)}

    def _admin_smtp_aus(self, _d: dict, von: str) -> None:
        """{}: E-Mail-Versand ausschalten."""
        self.pf.smtp_aus(von)

    def _admin_rolle(self, d: dict, von: str) -> None:
        """{id, admin}: Admin-Recht geben oder nehmen."""
        self.pf.rolle(self._id(d), self._schalter(d, "admin"), von)

    def _selbst_loeschen(self, person) -> None:
        """POST /anmeldedienst/selbst-loeschen {"passwort": …}: die eigene Person löschen (Passwort mit derselben Sperre wie beim Anmelden:
        falsch 403, gesperrt 429; letzter Admin 409). Daten wie beim Löschen durch einen Admin, danach abgemeldet. 200 {"ok": true[, "hinweis"]}."""
        daten = self._json_auftrag(person)
        ok = self._passwort_versuch(person, person["kennung"], person["kennung"],
                                    daten.get("passwort") if isinstance(daten.get("passwort"), str) else "")
        if ok is None:
            raise Eingabefehler(TEXT_GESPERRT, 429)
        if not ok:
            raise Eingabefehler(TEXT_PASSWORT_FALSCH, 403)
        hinweis = self._regeln(lambda: self.pf.loeschen(person["kennung"]))
        self._json(200, {"ok": True, **({"hinweis": hinweis} if hinweis else {})}, self._cookies("", "", 0))

    def _geraet_anmelden(self, _person) -> None:
        """POST /anmeldedienst/geraet {"benutzer" (Benutzername, E-Mail-Adresse oder ID), "passwort", "name"}: Geräte-Schlüssel für das Synchronisieren. Herkunft wie beim Anmelden,
        JSON Pflicht (415), Gerätename 400. Dieselben Sperren wie das Anmelden (429); unbekannt, falsch oder Passwort noch offen 401
        mit gleicher Rechenzeit, jeweils als Fehlversuch für Person, Adresse und gesamt; gesperrte Person 403 (erst nach richtigem Passwort). 200 {"schluessel", "id"}; gespeichert wird nur der Hash."""
        self._herkunft_pruefen()
        if not self._ist_json():
            raise Eingabefehler(TEXT_JSON, 415)
        d = self._felder()
        name = self._regeln(lambda: geraet_name_pruefen(d.get("name")))
        person, wer, schluessel = self._name_und_schluessel(d.get("benutzer", ""), personen_lesen(self.pf.liste))   # auch gesperrte: 403 erst nach dem Passwort
        kennung = person["kennung"] if person else ""
        if self._gesperrt(schluessel, wer, kennung):
            raise Eingabefehler(TEXT_GESPERRT, 429)
        # Offenes Konto wie falsches Passwort (gegen die Attrappe, zählt für Person, Adresse und gesamt): sonst verriete die fehlende Sperre
        # der Person, dass das Konto noch offen ist. Ein stehen gebliebener Hash gilt dort nie.
        offen = person and person.get("passwort_offen")
        ok = self._passwort_versuch(None if offen else person, schluessel, wer, d.get("passwort", ""), kennung)
        if ok is None:
            raise Eingabefehler(TEXT_GESPERRT, 429)
        if not ok:
            raise Eingabefehler(TEXT_FALSCH, 401)
        if person.get("gesperrt"):
            raise Eingabefehler(TEXT_PERSON_GESPERRT, 403)
        try:
            with self.pf.liste_lock:
                geraet_schluessel, geraet_id = geraet_anlegen(self.pf.liste, person["kennung"], name, person["salz"], ART_APP.get(d.get("fassung"), ART_APP_SONST))
        except PasswortGeaendert:
            raise Eingabefehler(TEXT_FALSCH, 401)
        self._erfolg(person["kennung"], schluessel)
        self._json(200, {"schluessel": geraet_schluessel, "id": geraet_id})

    def _geraete_liste(self, person) -> None:
        """GET /anmeldedienst/geraete (Sitzung, eigene Seite): {"geraete": [{"id", "name", "seit"}]} der eigenen gültigen Geräte, nie Hash oder Salz."""
        if not person:
            raise Eingabefehler(TEXT_KEINE_SITZUNG, 401)
        self._herkunft_pruefen()
        self._json(200, {"geraete": [{"id": g["id"], "name": g["name"], "seit": g["seit"]} for g in gueltige_geraete(person)]})

    def _geraet_entfernen(self, person) -> None:
        """POST /anmeldedienst/geraet-entfernen {"id"[, "kennung"]}: Regeln wie die übrigen JSON-Wege. Eigene Geräte immer; mit fremder „kennung“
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
        self.pf.geraet_zuletzt.pop(geraet_id, None)
        self._json(200, {"ok": True})

    def _sitzungen_liste(self, person) -> None:
        """GET /anmeldedienst/sitzungen (Sitzung, eigene Seite): {"sitzungen": [...]} der eigenen Browser-Sitzungen und Geräte (Anmeldedienst.angemeldet)."""
        if not person:
            raise Eingabefehler(TEXT_KEINE_SITZUNG, 401)
        self._herkunft_pruefen()
        self._json(200, {"sitzungen": self.pf.angemeldet(person, self._sitzung())})

    def _sitzung_beenden(self, person) -> None:
        """POST /anmeldedienst/sitzung-beenden {"id"}: Regeln wie die übrigen JSON-Wege; meldet einen eigenen Eintrag der Liste ab (Browser oder Gerät).
        Fremde oder unbekannte Kennung 400 (verrät nicht, ob es sie bei einer anderen Person gibt); nach ABMELDEN_GRENZE solchen je Person 429,
        damit niemand in schneller Folge Kennungen durchprobiert. 200 {"ok": true}."""
        eintrag_id = self._json_auftrag(person).get("id")
        if self.pf.sperre_abmelden.gesperrt(person["kennung"]):
            raise Eingabefehler(TEXT_GESPERRT, 429)
        try:
            if not isinstance(eintrag_id, str) or not GERAET_ID.fullmatch(eintrag_id):
                raise Eingabefehler(TEXT_SITZUNG_UNBEKANNT)
            self._regeln(lambda: self.pf.abmelden_eintrag(person, eintrag_id))
        except Eingabefehler:
            self.pf.sperre_abmelden.fehlversuch(person["kennung"])
            raise
        self._json(200, {"ok": True})

    def _andere_beenden(self, person) -> None:
        """POST /anmeldedienst/sitzungen-beenden {}: „Alle anderen Geräte abmelden“: alle eigenen Sitzungen außer dieser und alle eigenen Geräte.
        Regeln wie die übrigen JSON-Wege; schreibt nur, wenn etwas wegfällt. 200 {"ok": true, "beendet": Anzahl}."""
        self._json_auftrag(person)
        anzahl = self.pf.sitzungen_beenden(person["kennung"], ausser=schluessel_hash(self._sitzung())) + self.pf.geraete_beenden(person["kennung"])
        self._json(200, {"ok": True, "beendet": anzahl})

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

    def _koerper_weitergeben(self, r) -> None:
        """Reicht den Körper der Antwort Stück für Stück weiter. Bricht die App mittendrin ab (HTTPException, z. B. IncompleteRead), nur melden
        und die Verbindung schließen: Die Köpfe sind schon gesendet, eine zweite Antwort landete im Körper."""
        try:
            while self.command != "HEAD" and (stueck := r.read(STUECK)):
                self.wfile.write(stueck)
        except http.client.HTTPException as e:
            melden_gedrosselt(LOG_ANTWORT_ABGEBROCHEN.format(fehler=type(e).__name__))
            self.close_connection = True


ADMIN_AKTIONEN = {"/anmeldedienst/admin/loeschen": "_admin_loeschen", "/anmeldedienst/admin/papierkorb/leeren": "_admin_korb_leeren",
                  "/anmeldedienst/admin/papierkorb/zurueck": "_admin_korb_zurueck", "/anmeldedienst/admin/passwort-zuruecksetzen": "_admin_passwort",
                  "/anmeldedienst/admin/sperren": "_admin_sperren", "/anmeldedienst/admin/neu-anlegen": "_admin_neu_anlegen", "/anmeldedienst/admin/rolle": "_admin_rolle",
                  "/anmeldedienst/admin/mail": "_admin_mail", "/anmeldedienst/admin/test-mail": "_admin_test_mail", "/anmeldedienst/admin/smtp": "_admin_smtp",
                  "/anmeldedienst/admin/smtp/passwort-entfernen": "_admin_smtp_passwort_weg", "/anmeldedienst/admin/smtp/aus": "_admin_smtp_aus",
                  "/anmeldedienst/admin/sitzungen-beenden": "_admin_sitzungen_beenden",
                  "/anmeldedienst/admin/passwort-regeln": "_admin_passwort_regeln",
                  "/anmeldedienst/admin/anmeldesperre-aufheben": "_admin_anmeldesperre"}
# Neuer Name -> alter Weg. Genau diese Paare, keine Vorsilben-Regel: alles andere unter /anmeldedienst geht wie jeder fremde Weg an die App.


class InternHandler(Handler):
    """Interner Anschluss einer Person (Vorgabe nur 127.0.0.1, z. B. für Home Assistant): reicht GET und HEAD auf INTERN_WEGE ohne Anmeldung,
    aber nur mit Token (Authorization: Bearer) an ihren Dienst durch."""
    person: dict = None

    def _ablauf(self):
        """Host prüfen, das Token (ANMELDEDIENST_INTERN_TOKEN oder selbst erzeugt, sonst 401), nur GET und HEAD (sonst 405), nur INTERN_WEGE (sonst 404), dann unverändert weiterleiten. Mit HO_HOSTS prüft der
        Dienst der App den Host (dort steht 127.0.0.1:<intern>, siehe umgebung); ohne Liste prüft sie nichts, dann prüft der Anmeldedienst."""
        self._koerper = self._lesen(self._laenge(OHNE_SITZUNG_MAX))
        if not self.pf.hosts:
            self._host_pruefen()
        if not hmac.compare_digest((self.headers.get("Authorization") or "").encode(), f"Bearer {self.pf.intern_token}".encode()):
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
    quelle = personen_datei(daten, umbenennen=not probe)
    # neben der Liste unter altem Namen startete nichts mehr (TEXT_ZWEI_LISTEN); die Datei erkennt auch denselben Ordner unter anderem Namen oder Verweis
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
    """Erst alle Ordner nach <id>.teil kopieren und prüfen, dann unter der Sperre: Liste unverändert?, umbenennen, UMZUG_DATEIEN kopieren
    (Rechte 0600), zuletzt die neue Liste atomar schreiben. Scheitert etwas, fällt alles weg, was dieser Lauf angelegt hat; das Alte war nie berührt."""
    angelegt, ablage_neu = [], not os.path.isdir(ablage)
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
            for name in UMZUG_DATEIEN:
                if os.path.exists(alt_datei := os.path.join(os.path.dirname(quelle), name)):
                    os.makedirs(ziel, mode=ORDNER_RECHTE, exist_ok=True)
                    angelegt.append(neu_datei := os.path.join(ziel, name))
                    shutil.copyfile(alt_datei, neu_datei)
                    os.chmod(neu_datei, 0o600)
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
    eins, zwei = getpass.getpass("Passwort: "), getpass.getpass("Passwort wiederholen: ")
    if eins != zwei:
        raise Ungueltig(TEXT_PASSWORT_UNGLEICH)
    return eins                                            # die Regeln prüfen person_anlegen bzw. passwort_setzen mit denen der Liste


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
    """Wert der Umgebung ANMELDEDIENST_<endung>, sonst vorgabe; ein leerer Wert gilt als nicht gesetzt."""
    return os.environ.get(UMGEBUNG + endung) or vorgabe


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


def dienst(daten: str) -> None:
    """Startet den Anmeldedienst mit den Angaben aus der Umgebung und läuft bis SIGTERM oder Strg+C. Vorher die Übernahme aus ANMELDEDIENST_UEBERNAHME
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
    papierkorb = umgebung_wert("PAPIERKORB", PAPIERKORB_VORGABE)
    wurzeln = [personen_ordner, papierkorb, *(p["ordner"] for p in personen_lesen(personen_datei(daten)))]
    for meldung in rechte_einschraenken(daten, wurzeln) if RECHTE_POSIX else []:
        print(meldung, flush=True)
    pf = Anmeldedienst(daten, os.environ.get("HOST", "0.0.0.0"), int(os.environ.get("PORT", "8000")), os.environ.get("HO_HOSTS", ""),
                   umgebung_wert("APP", APP_VORGABE), umgebung_wert("SICHER", "") == "1",
                   umgebung_wert("INTERN_HOST", INTERN_HOST), personen_ordner, profile, umgebung_wert("PROXY", ""),
                   papierkorb, intern_token=umgebung_wert("INTERN_TOKEN", ""))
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
    -> Rückgabewert für exit (0 gut, 1 Regelverstoß, auch wenn beide Personenlisten da sind, 2 unbekannter Befehl). Setzt zuerst die umask UMASK_NUR_BESITZER."""
    os.umask(UMASK_NUR_BESITZER)      # D2: vor jedem Befehl (auch per docker exec): Zwischenordner von makedirs und kopierte Profile nur für den Besitzer; die Apps der Personen erben sie über Popen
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
            print("Ordner freigegeben: ANMELDEDIENST_UEBERNAHME legt ihn beim nächsten Start wieder an.")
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
