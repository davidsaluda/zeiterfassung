# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Anmeldedienst der Zeiterfassung: ein Container für mehrere Personen.

Der Anmeldedienst lauscht auf HOST:PORT (Vorgabe 0.0.0.0:8000), meldet Personen an (Auswahl aus der Liste der Anzeigenamen und Passwort) und leitet
jede Anfrage mit gültiger Sitzung an den unveränderten Dienst dieser Person weiter (`python -u /app/server.py`, eigener Datenordner, nur 127.0.0.1).
Neue Personen legen sich auf der Anmeldeseite selbst an („Neu anlegen“); ihr Dienst startet sofort.
Nur Python-Standardbibliothek, keine Verbindungen nach außen außer zum SMTP-Server, den der Admin selbst einträgt (Bestätigung der Adresse beim
Neu anlegen, „Passwort vergessen“; ohne SMTP-Server werden keine E-Mails verschickt).

Befehle (im Container per `docker exec -it`):
  python anmeldedienst.py                                         Dienst starten
  python anmeldedienst.py gesund                                  Healthcheck: 0, wenn /health ok, Nachtsicherung höchstens 36 h alt, mindestens 10 % frei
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
ANMELDEDIENST_NUR_HTTPS=1 (Wege mit Passwort nur über HTTPS, also vom Proxy mit X-Forwarded-Proto https, oder von Loopback; sonst 400; Vorgabe aus),
Den E-Mail-Versand richtet nur die Verwaltung der App ein (Datei smtp.json im Datenordner, siehe smtp_speichern), nie die Umgebung.
"""
# Aufbau: Dieser Einstieg hält den HTTP-Dienst (Server, Anmeldedienst, Handler), den Start und die Befehle. Die Teile im selben Ordner,
# jeder bindet nur Teile weiter vorn ein: anmelde_grund (Konstanten mehrerer Teile, Fehlerarten, Personenliste lesen und schreiben),
# anmelde_sitzungen (Passwörter, Codes, Links, Geräte, Sitzungen, Sperren, Anmeldeseiten), anmelde_personen (Personen, Übernahme, Papierkorb,
# Umzug), anmelde_mail (SMTP, Vorlagen, Versand, Grenzen, Seiten zu Links aus Mails), anmelde_betrieb (Dienste der Personen, /health,
# Tageszähler, Rechte, Notdienst), anmelde_weiterleitung (an die Dienste der Personen), anmelde_verwaltung (Admin-Seiten und -Aktionen).
# Anmeldedienst und Handler setzen sich aus den Teil-Klassen der Teile zusammen (…Teil, …Seiten). Namen, die Tests ersetzen
# (mock.patch), gibt es nur einmal: andere Teile greifen über <teil>.<name> darauf zu.

import getpass
import hmac
import html
import http.client
import io
import ipaddress
import json
import os
import queue
import re
import secrets
import signal
import socket
import string
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import anmelde_grund
import anmelde_sitzungen
import anmelde_personen
import anmelde_betrieb
from anmelde_grund import (
    PERSONEN_DATEI, ANSCHLUSS_WIEDERVERWENDEN, WEG_ZURUECKSETZEN, WEG_BESTAETIGEN, SITZUNGEN_DATEI, SOCKET_ZEIT, STUECK, SCHUTZ_KOPF, TEXT_KEINE_SITZUNG,
    TEXT_NICHT_GEFUNDEN, TEXT_PASSWORT_UNGLEICH, TEXT_UNGUELTIG, Eingabefehler, Ungueltig, personen_datei
)
from anmelde_sitzungen import passwort_setzen, einmal_code_geben, sitzungen_laden, Sperre, SitzungenSeiten, SitzungenTeil
from anmelde_personen import person_anlegen, profile_kopieren, person_loeschen, uebernahme_freigeben, admin_setzen, umziehen, PersonenSeiten, PersonenTeil
from anmelde_mail import smtp_vorlagen, adresse_kuerzen, MailSeiten, MailTeil
from anmelde_betrieb import _hosts, ip_oder_localhost, gesund_urteil, BetriebSeiten, BetriebTeil
from anmelde_weiterleitung import dienst_koepfe, _FristLeser, WeiterleitungSeiten
from anmelde_verwaltung import VerwaltungSeiten

# Namen der Teile auch als anmeldedienst.<name> (Tests, Werkzeuge und Aufrufe von außen nutzen sie so).
import anmelde_mail  # noqa: F401
import anmelde_weiterleitung  # noqa: F401
import anmelde_verwaltung  # noqa: F401
from anmelde_grund import (  # noqa: F401
    PERSONEN_DATEI_ALT, SPERRE_ENDUNG, SPERRE_ALT, SPERRE_TAKT, LISTE_ZUGRIFF_FRIST, ORDNER_RECHTE, ID_MUSTER, BENUTZER_MAX, BENUTZER_MIN, EINGABE_MAX,
    ANZEIGENAME_MAX, NAME_VERBOTEN, PASSWORT_REGELN_WERK, RUNDEN, CODE_KOPF, CODE_FELD, CODE_DAUER, SMTP_DATEI, SMTP_SCHLUESSEL_DATEI, ZURUECKSETZEN_DAUER,
    FELD_ZURUECKSETZEN, BESTAETIGEN_DAUER, ERNEUT_NACH, AUSSTEHEND, FELD_LINK, FELD_MAIL_BESTAETIGT, FELD_MAIL_NEU, MAIL_NEU_FEHLER_MAX, ZEIT_FORMAT,
    TEXT_PASSWORT_FALSCH, TEXT_KEINE_PERSON, TEXT_ERSTE_PERSON, TEXT_KEIN_ADMIN, TEXT_LETZTER_ADMIN, TEXT_ID, TEXT_GESPERRT, NOTDIENST_STIL, TEXT_BENUTZER,
    TEXT_BENUTZER_DOPPELT, TEXT_BENUTZER_NICHT_FREI, TEXT_MAIL, TEXT_MAIL_DOPPELT, TEXT_MAIL_NICHT_FREI, TEXT_NAME_DOPPELT, TEXT_NAME_LAENGE,
    TEXT_NAME_ZEICHEN, TEXT_JSON, LOG_MAIL_FEHLER, TEXT_LINK_UNGUELTIG, TEXT_VERGESSEN_GESENDET, TEXT_PASSWORT_GEAENDERT, TEXT_MAIL_BESTAETIGT,
    TEXT_ERNEUT_WARTEN, TEXT_MAIL_PFLICHT, TEXT_ZWEI_LISTEN, TEXT_EINLADUNG_FALSCH, EinladungFalsch, ZURUECK, VERGESSEN_LINK, VERGESSEN, NICHT_FREI, CodeFalsch, PasswortGeaendert, LetzterAdmin,
    KeinAdmin, liste_lesen, _json_datei, _beharrlich, liste_sperre, _veraltete_sperre_entfernen, _liste_aendern, personen_lesen, liste_schreiben, name_pruefen,
    _vergleichbar, _anmeldenamen, anmeldename, person_zum_namen, _still, _person, _aendern, _aktiver_admin, _nicht_letzter_admin, _merker, zeit_text,
    _datei_stand, _steuerzeichen, _anschluss_frei, _freier_anschluss, MELDUNG_FRIST, _GEMELDET, _GEMELDET_SCHLOSS, melden_gedrosselt
)
from anmelde_sitzungen import (  # noqa: F401
    PASSWORT_LAENGE_MAX, PASSWORT_REGELN, PASSWORT_ZEICHENARTEN, SALZ_BYTES, SITZUNG_COOKIE, SITZUNG_COOKIE_SICHER, SITZUNG_VORSATZ, PERSON_COOKIE,
    BEKANNT_COOKIE, BEKANNT_MARKE_DAUER, BEKANNT_MARKE, CODE_BYTES, LINK_BYTES, SITZUNG_DAUER, SITZUNGEN_JE_PERSON, SITZUNG_SCHLUESSEL, VERLAENGERN_NACH,
    SITZUNG_HOECHSTENS, GERAETE_MAX, GERAET_NAME_MAX, GERAET_ID, GERAET_SCHLUESSEL, GERAET_ZULETZT_TAKT, SITZUNG_ANGABEN, UA_BROWSER, UA_SYSTEM, ART_BROWSER,
    ART_APP, ART_APP_SONST, NAME_VORSATZ, HASH_LAENGE, BEKANNT_DAUER, BEKANNT_MAX, TEXT_FALSCH, TEXT_FESTLEGEN, TEXT_BENUTZER_MIT_VERSAND, LABEL_BENUTZER,
    LABEL_BENUTZER_MIT_VERSAND, TEXT_PASSWORT_REGELN, TEXT_PASSWORT_MIT, TEXT_PASSWORT_ARTEN, TEXT_GROSS_UND_KLEIN, TEXT_PASSWORT_LAENGE, TEXT_CODE_HINWEIS,
    TEXT_CODE_NACHGETRAGEN, TEXT_HAT_PASSWORT, TEXT_PERSON_GESPERRT, TEXT_GERAET_NAME, TEXT_GERAET_UNBEKANNT, TEXT_SITZUNG_UNBEKANNT, LOG_GERAET_ZULETZT,
    LOG_SPERREN_NICHT_GESCHRIEBEN, LOG_ANMELDESPERRE_AUF, LOG_SITZUNG_NICHT_GESCHRIEBEN, ANMELDEN, NEU_LINK, NIEMAND, NIEMAND_NEU, ERSTE, PASSWOERTER,
    FESTLEGEN, NEU, TEXT_EINLADUNG_HINWEIS, EINLADUNG_HINWEIS_ID, EINLADUNG_FELD, MAIL_FREIWILLIG, MAIL_PFLICHT, KNOPF_NEU, KNOPF_NEU_MAIL, GEMEINSAM_FELD, SPEICHER_LOESCHEN, ABMELDEN, MELDUNG_ID, MELDUNG,
    BENUTZER_HINWEIS_ID, PASSWORT_HINWEIS_ID, PASSWORT_REGELN_ID, FEHLER_FELD, passwort_hash, _ableiten, ATTRAPPE, passwort_pruefen, passwort_regeln,
    _regelwert_gueltig, passwort_regeln_text, passwort_gueltig, neues_passwort, passwort_eintragen, _passwort_ersetzen, passwort_per_link, link_neu,
    link_felder, gueltige_links, person_zum_link, _ausstehende, _ausstehend_einloesen, _ausstehend_fehlversuch, code_passt, code_pruefen, codes_nachtragen,
    _alten_code_verwerfen, code_felder, einmal_code, schluessel_hash, gueltige_geraete, geraet_name_pruefen, geraet_anlegen, geraet_entfernen, geraete_leeren,
    geraet_zuletzt_setzen, art_aus_ua, bekannt_marke, bekannt_marke_gueltig, _sitzung_angaben_gueltig, _sitzung_eintrag_gueltig, _je_person_begrenzen,
    sitzungen_schreiben, passwort_oeffnen, _geraet_eintrag, _sitzung_frisch, _sitzung_passt, _meldung, _feld_extra, _passwortfelder, anmeldeformular,
    festlegeformular, neuformular
)
from anmelde_personen import (  # noqa: F401
    PROFIL_ORDNER, PORT_MAX, ERSTER_PORT, MAX_PERSONEN, TEIL_ENDUNG, SQLITE_KOPF, KORB_ZEIT, KORB_NAME, ADMIN_ZUSATZ, BENUTZER_NAME, BENUTZER_MAIL,
    UMZUG_DATEIEN, TEXT_NEU_ZU, TEXT_KORB, TEXT_DATEN_BLEIBEN, TEXT_ZU_VIELE_ANLAGEN, TEXT_BENUTZER_OHNE_AT, TEXT_VOLL, TEXT_NEU_GESENDET, TEXT_UEBERNAHME,
    TEXT_UEBERNOMMEN, TEXT_UEBERNAHME_GELOESCHT, TEXT_NICHT_GELOESCHT, TEXT_UMZUG_FERTIG, TEXT_UMZUG_PROBE, TEXT_UMZUG_PERSON, TEXT_UMZUG_LISTE,
    TEXT_UMZUG_ZIEL, TEXT_UMZUG_LAEUFT, TEXT_UMZUG_ID, TEXT_UMZUG_ORDNER, TEXT_UMZUG_DA, TEXT_UMZUG_VERWEIS, TEXT_UMZUG_KOPIE, TEXT_UMZUG_GEAENDERT,
    TEXT_UMZUG_PLATZ, TEXT_UMZUG_JOURNAL, UMZUG_RESERVE, JOURNAL_ENDUNGEN, NEU_EINLADUNG, EINLADUNGEN, EINLADUNG_DAUER, EINLADUNGEN_MAX, NEU_ZU, benutzer_pruefen, _name_frei, mail_pruefen, _anmeldename_frei, mail_pflicht,
    neue_mail, neue_id, neue_namen, _uebernahme_eintrag, _echt_unter, uebernehmen, _belegte_ports, name_setzen, benutzer_setzen, mail_setzen,
    mail_neu_vormerken, mail_neu_fehlversuch, mail_frei, mail_neu_bestaetigen, rolle_setzen, sperre_setzen, _verschieben, _groesse, _umzug_plan,
    _platz_pruefen, _verweis, _dateien, _kopie_pruefen, _sqlite_heil, _umzug_ausfuehren, _gueltige_einladungen, _einladung_zum_code
)
from anmelde_mail import (  # noqa: F401
    SMTP_ARTEN, SMTP_PORTE, SMTP_SCHLUESSEL_BYTES, SMTP_PASSWORT_MAX, SMTP_KOPF_FELDER, AES_DATEI, TESTMAIL_ABSTAND, SMTP_HOST_MUSTER, MAIL_ZEIT,
    ZURUECKSETZEN_LINKS, SMTP_VORLAGEN_DATEI, SMTP_VORLAGEN_MITGELIEFERT, VORLAGE_ID_MUSTER, VORLAGE_NAME_MAX, VORLAGE_TEXT_MAX, VORLAGE_FELDER,
    SMTP_EHLO_NAME, ANLAGEN_JE_ADRESSE, AUSSTEHEND_MAX, ANLAGE_MAILS_DAUER, ANLAGE_MAILS_JE_STUNDE, AUFRAEUMEN_TAKT, LINK_FELD, IPV6_PRAEFIX,
    TEXT_MAIL_GESTOERT_AENDERN, LOG_SMTP_KAPUTT, LOG_SMTP_AUS, LOG_VORLAGEN, TEXT_VORLAGE, LOG_MAIL_AN, LOG_AUSSTEHEND_VOLL, LOG_ANLAGE_MAILS_VOLL,
    LOG_MAIL_VOLL, TEXT_SMTP_ART, TEXT_SMTP_HOST, TEXT_SMTP_PORT, TEXT_SMTP_ZIEL, TEXT_SMTP_BENUTZER, TEXT_SMTP_ABSENDER, TEXT_SMTP_PASSWORT,
    TEXT_SMTP_PASSWORT_NEU, TEXT_SMTP_PASSWORT_KAPUTT, TEXT_SMTP_DATEI_KAPUTT, TEXT_SMTP_OHNE_AES, TEXT_BASIS, TITEL_VERGESSEN, TITEL_BESTAETIGEN,
    TEXT_BESTAETIGEN_KONTO, KNOPF_BESTAETIGEN_KONTO, TEXT_BESTAETIGEN_MAIL, KNOPF_BESTAETIGEN_MAIL, BETREFF_MAIL_NEU, MAIL_NEU, TEXT_KEIN_VERSAND,
    TEXT_TESTMAIL_WARTEN, TEXT_TESTMAIL_OHNE_ADRESSE, TEXT_TESTMAIL_FEHLER, BETREFF_TESTMAIL, MAIL_TEST, BETREFF_BESTAETIGEN, MAIL_BESTAETIGEN,
    TITEL_ZURUECKSETZEN, BETREFF_ZURUECKSETZEN, MAIL_ZURUECKSETZEN, VERGESSEN_GESENDET, ZURUECKSETZEN, BESTAETIGEN, MAIL_BESTAETIGT, PASSWORT_GEAENDERT,
    mail_ziel, smtp_speichern, smtp_passwort_entfernen, smtp_ausschalten, smtp_anzeige, smtp_laden, _smtp_datei_lesen, _smtp_angaben, _smtp_pruefen,
    _smtp_ip_erlaubt, _smtp_host_erlaubt, _aes, _smtp_kopf, _smtp_schluessel, _smtp_schluessel_lesen, _smtp_schluessel_anlegen, _smtp_verschluesseln,
    _smtp_entschluesseln, _absender, basis_pruefen, smtp_vorlage_pruefen, _vorlagen_lesen, _smtp_adressen, _smtp_ziel_pruefen, _smtp_oeffnen, mail_bauen,
    mail_senden, vergessenformular, zuruecksetzformular, bestaetigenformular, link_ungueltig_seite
)
from anmelde_betrieb import (  # noqa: F401
    START_ZEILE, HOST_ANGABE, GESUND_ZEIT, GESUND_MERKEN, GESUND_SCHLECHT_MERKEN, START_WARTEN, START_TAKT, HOECHSTE_PAUSE, HEALTH_MAX, VERSION_MUSTER,
    HEALTH_ALTER_MAX_STUNDEN, HEALTH_OFFEN, NACHTSICHERUNG_MAX_STUNDEN, PLATZ_MIN_PROZENT, UEBERSICHT, TAG_FORMAT, PROXY_KOEPFE, STABIL, ENDE_WARTEN, CSS,
    TEXT_DATEN_GESPERRT, NOTDIENST_CSP, NOTDIENST_KOERPER_MAX, NOTDIENST_SEITE, LOG_DATEN_GESPERRT, LOG_DATEN_GESPERRT_OHNE_UID, RECHTE_MERKER, RECHTE_DATEI,
    RECHTE_ORDNER, RECHTE_DATENBANKEN, RECHTE_SICHERUNG_ORDNER, RECHTE_TEIL, RECHTE_SICHERUNG, LOG_RECHTE_OHNE_SICHERUNG, LOG_RECHTE_TEILWEISE,
    LOG_RECHTE_FERTIG, umgebung, _prozesse_beenden, _ausgabe_weiterreichen, _gesund, _health_lesen, _zahl, health_zusammenfassen, health_ausfuehrlich,
    Tageszaehler, _datenbank_sichern, _datenbanken, _rechte_sichern, _rechte_setzen, rechte_einschraenken, ordner_beschreibbar, Notdienst, log_daten_gesperrt,
    notdienst_oder_none
)
from anmelde_weiterleitung import (  # noqa: F401
    EIGENE_COOKIES, PERSON_KOPF, BENUTZER_KOPF, MAIL_KOPF, ADMIN_KOPF, KOPF_DIENST, EIGENE_KOEPFE, NICHT_WEITERGEBEN, KOPF_GERAET_UNGUELTIG, WEITER_ZEIT,
    HOP_KOPF, TEXT_NICHT_ERREICHBAR, TEXT_GERAET_UNGUELTIG, LOG_ANTWORT_ABGEBROCHEN, _ohne_hop, kopf_weitergeben, GERAETE_ZAEHLER
)
from anmelde_verwaltung import NAME_MAX_BODY, TEXT_NEU_MAIL_GESTOERT


UMGEBUNG = "ANMELDEDIENST_"                                # Vorsilbe aller Umgebungsnamen des Dienstes
APP_VORGABE = "/app/server.py"
DATEN_VORGABE = "/data"
PERSONEN_VORGABE = "/ablage/personen"
UEBERNAHME_VORGABE = "/uebernahme"                         # bestehende Datenordner für ANMELDEDIENST_UEBERNAHME (nur dort oder unter ANMELDEDIENST_PERSONEN)
UMASK_NUR_BESITZER = 0o077                                 # D2: neue Dateien 0600, Ordner 0700 am Host (vorher 0644/0755); den Bestand stellt rechte_einschraenken beim Start einmal um
INTERN_HOST = "127.0.0.1"
INTERN_TOKEN_BYTES = 32                                    # 256 Bit für das selbst erzeugte Token der internen Anschlüsse
PAPIERKORB_VORGABE = "/ablage/papierkorb"                  # gleicher Mount wie PERSONEN_VORGABE: Verschieben ist ein Umbenennen
PROBE = "--probe"
MAIL_WARTESCHLANGE = 100                                       # so viele Aufträge warten höchstens auf den Versand; mehr fallen weg (Flut)
VERGESSEN_GRENZE, VERGESSEN_DAUER = 3, 3600.0                  # höchstens 3 Anfragen je Adresse und je Person in einer Stunde
SPERREN_DATEI = "sperren.json"                             # daneben (seit 10.12.2026, S16): gesetzte Sperren gegen Raten überleben einen Neustart
BEARER = "Bearer "
ABLAGE_LISTE = "/api/ablage"
ABLAGE_DATEI = re.compile(r"/api/ablage/abgleich-([0-9a-f]{16})\.zsich")   # genau wie sicherung.SYNC_NAME der App (Test prüft das)
KOPF_ANMELDUNG = "anmeldung"
MAX_BODY = 8 * 1024 * 1024                                 # wie app/server.py
OHNE_SITZUNG_MAX = 64 * 1024                               # Körper ohne Sitzung (Anmeldung); wird trotzdem gelesen, sonst bricht die Antwort ab (RST)
NACHLESEN_HOECHSTENS = MAX_BODY                            # nach einer Ablehnung vor dem Lesen: so viel vom ungelesenen Körper noch abholen und verwerfen
NACHLESEN_FRIST = 1.0                                      # Sekunden, gesamt; danach schließt die Verbindung auch, wenn noch Daten kommen
FORMULAR_FELDER = 10
MAX_VERBINDUNGEN = 64                                      # Threads je Anschluss; darüber schließt der Anmeldedienst neue Verbindungen sofort
KOPF_ZEIT = 10                                             # Sekunden für Anfragezeile und Kopf zusammen: SOCKET_ZEIT gilt nur je Schritt
KOERPER_ZEIT = 30.0                                        # Sekunden für einen ganzen Körper bis OHNE_SITZUNG_MAX (Anmeldung, Verwaltung)
KOERPER_ZEIT_GROSS = 300.0                                 # größere Körper (Wiederherstellen bis 8 MB auch über eine langsame Handy-Verbindung)
GROSS_GLEICHZEITIG = 2                                     # so viele Körper über OHNE_SITZUNG_MAX zugleich im Speicher (je bis 8 MB)
GROSS_WARTEN = 30.0                                        # so lange wartet ein großer Körper auf einen Platz, dann 503
LESEN = frozenset({"GET", "HEAD"})                         # der interne Anschluss liest nur (Home Assistant fragt /api/heute)
INTERN_WEGE = frozenset({"/health", "/api/heute", "/api/version"})   # nur diese ohne Anmeldung: nie Datenbank oder Exporte
GLEICHZEITIG_RECHNEN = 2                                   # so viele Passwort-Hashes zugleich: Raten soll den Dienst nicht lahmlegen
ADRESSE_GRENZE = 30                                        # hinter dem Proxy teilen sich alle eine Adresse: Grenze weit über der je Person
ABMELDEN_GRENZE = 20                                       # unbekannte Kennungen je Person beim Abmelden, dann Sperre (eine veraltete Liste bleibt weit darunter)
ANLAGE_GRENZE = 5                                          # so viele neue Personen je Adresse, dann Sperre (gegen Massenanlage)
ANLAGE_BASIS = 3600.0
ANLAGE_HOECHSTENS = 24 * 3600.0
GESAMT_GRENZE = 50                                         # Fehlversuche je Person über alle Adressen: danach nur noch von bekannten Adressen
JE_GEGENSTELLE = 8                                         # so viele Verbindungen je Gegenstelle, sobald nur noch die Reserve frei ist
RESERVE = 16                                               # freie Plätze, die keine einzelne Gegenstelle allein belegen darf
WARTE_GRENZE = MAX_VERBINDUNGEN - 2 * RESERVE                # offene Warte-Anfragen des Sofort-Syncs zugleich (32): unter der Grenze je Gegenstelle,
                                                           # damit auch ein Proxy ohne ANMELDEDIENST_PROXY Platz für normale Anfragen behält
NEUSTART_PAUSE = 1.0
HSTS = "max-age=31536000"                                  # ohne includeSubDomains: unter demselben Namen laufen auch andere Dienste
CSP = "default-src 'none'; style-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"
TEXT_FREMD = "Anfrage von einer fremden Seite abgelehnt"
TEXT_NUR_HTTPS = "Bitte über https anmelden. Passwörter nimmt dieser Server nur verschlüsselt an."
# Fund 4 (16.12.2026): POST-Wege, die ein Passwort tragen; mit ANMELDEDIENST_NUR_HTTPS=1 nur über HTTPS (Handler._transport_sicher)
NUR_HTTPS_WEGE = frozenset({"/anmelden", "/neu", "/anmeldedienst/geraet", "/anmeldedienst/selbst-loeschen", "/anmeldedienst/admin/smtp",
                            "/" + WEG_ZURUECKSETZEN, "/" + WEG_BESTAETIGEN})
TEXT_HOST = "Unbekannte Adresse. Bitte den Namen dieser Seite in HO_HOSTS eintragen und den Anmeldedienst neu starten."
RECHTE_POSIX = os.name == "posix"                          # Windows kennt keine Modusbits: dort bleibt alles
TEXT_HOSTS_LEER = ("Anmeldedienst: HO_HOSTS ist leer, die Seite antwortet nur unter IP-Adressen und localhost. "
                   "Wer sie unter einem Namen öffnet (z. B. über einen Proxy), trägt diesen in HO_HOSTS ein.")
TEXT_ZU_GROSS = "Anfrage zu groß (höchstens 8 MB)"
TEXT_BESCHAEFTIGT = "Gerade viel zu tun. Bitte gleich noch einmal versuchen."
TEXT_NUR_LESEN = "Hier geht nur Lesen."
TEXT_INTERN_TOKEN = "Für diesen Anschluss fehlt das Token (Authorization: Bearer, siehe ANMELDEDIENST_INTERN_TOKEN)."
TEXT_INTERN = "Interner Fehler"
TEXT_PROXY_LEER = ("Anmeldedienst: ANMELDEDIENST_PROXY ist nicht gesetzt. Steht ein Proxy davor, seine Adresse eintragen: sonst zählen Sperren "
                   "für alle zusammen und /health nennt auch von innen nur Status und Version.")
TEXT_PROXY_FEHLT = ("Anmeldedienst: Anfragen kommen über einen Proxy, ANMELDEDIENST_PROXY ist aber nicht gesetzt. "
                    "Sperren zählen dann für alle zusammen.")
TEXT_EINMAL_CODE = "Einmal-Code für „{benutzer}“ (gilt {stunden} Stunden, nur beim ersten Festlegen des Passworts): {code}"
LOG_INTERN_BELEGT = "Anmeldedienst: interner Anschluss {anschluss} von {kennung} nicht frei ({fehler}), interner Zugang aus"
TEXT_UMZUG_ABBRUCH = "Umzug abgebrochen, nichts geändert"
TEXT_UMZUG_DANACH = "Umzug fertig ({liste} ist geschrieben), danach ein Fehler: {grund}. Rechte der Liste prüfen (nur für den Besitzer lesbar)."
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


class Server(ThreadingHTTPServer):
    """ThreadingHTTPServer mit fester Zahl an Plätzen: Ist keiner frei, schließt er die neue Verbindung sofort, statt je Verbindung einen Thread zu starten."""
    daemon_threads = True
    allow_reuse_address = ANSCHLUSS_WIEDERVERWENDEN         # unter Windows könnte sonst ein anderes Programm den Anschluss mitbenutzen

    def __init__(self, adresse, handler, proxy: str = ""):
        """Wie ThreadingHTTPServer, dazu MAX_VERBINDUNGEN Plätze, davon höchstens WARTE_GRENZE für Warte-Anfragen, und die Zahl offener
        Verbindungen je Gegenstelle (adresse_kuerzen).
        proxy: Adresse des eigenen Proxys (ANMELDEDIENST_PROXY); über ihn kommen alle, für ihn gilt die Grenze je Gegenstelle nicht."""
        super().__init__(adresse, handler)
        self.plaetze = threading.BoundedSemaphore(MAX_VERBINDUNGEN)
        self.warte_plaetze = threading.BoundedSemaphore(WARTE_GRENZE)   # Warte-Anfragen (anmelde_weiterleitung.WARTE_PFADE), siehe _weiterleiten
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


class Anmeldedienst(SitzungenTeil, PersonenTeil, MailTeil, BetriebTeil):
    """Personenliste, Sitzungen, Unterprozesse und der HTTP-Dienst davor."""
    def __init__(self, daten: str, host: str = "0.0.0.0", port: int = 8000, hosts: str = "", app: str = APP_VORGABE, sicher: bool = False,
                 intern_host: str = INTERN_HOST, personen_ordner: str = PERSONEN_VORGABE, profile: str = "", proxy: str = "",
                 papierkorb: str = PAPIERKORB_VORGABE, intern_token: str = "", nur_https: bool = False):
        """Liest die Personenliste und belegt den Anschluss; Unterprozesse und interne Anschlüsse startet erst starten().
        E-Mail-Versand: self.smtp liest die Einrichtung aus daten/smtp.json bei jeder Änderung neu (wirkt ohne Neustart); die Post läuft immer im Hintergrund.
        proxy: Adresse des eigenen Proxys; nur von ihm gilt X-Forwarded-For für Sperren und Ratenbegrenzung.
        papierkorb: Ordner für die Daten gelöschter Personen. self.personen: Personen, deren Dienst läuft (gesperrte nicht).
        intern_token: das Token, das die internen Anschlüsse verlangen (ANMELDEDIENST_INTERN_TOKEN, S14); leer: zufällig erzeugt, nur im Speicher
        (D1: lauscht der interne Anschluss im Container auf 0.0.0.0, darf er nie ohne Token offen sein).
        nur_https: Passwort-Wege (NUR_HTTPS_WEGE) nur über HTTPS oder Loopback (ANMELDEDIENST_NUR_HTTPS)."""
        self.liste = personen_datei(daten)
        # per Befehl Angelegte und Gelöschte wirken nach einem Neustart
        self.personen = [p for p in anmelde_grund.personen_lesen(self.liste) if not p.get("gesperrt")]
        self.papierkorb = papierkorb
        self.app, self.sicher, self.neustart_pause, self.nur_https = app, sicher, NEUSTART_PAUSE, nur_https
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


class Handler(SitzungenSeiten, PersonenSeiten, MailSeiten, BetriebSeiten, WeiterleitungSeiten, VerwaltungSeiten, BaseHTTPRequestHandler):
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
            anmelde_grund.melden_gedrosselt(f"Anmeldedienst: ungültige Anfrage ({type(e).__name__})")
            self._json(400, {"fehler": TEXT_UNGUELTIG})
        except Exception as e:                                 # nie interne Details an den Browser, im Log nur der Typ
            anmelde_grund.melden_gedrosselt(f"Anmeldedienst: Fehler ({type(e).__name__})")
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
        laenge = self._laenge(MAX_BODY)
        gross = laenge > OHNE_SITZUNG_MAX
        if gross and not person:
            self._gross_ablehnen(geraet)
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

    def _gross_ablehnen(self, geraet: bool) -> None:
        """Großer Körper ohne gültige Sitzung und ohne gültigen Schlüssel: immer Eingabefehler, bevor etwas vom Körper gelesen ist. Auf Wegen der
        App 401 wie bei kleinen Anfragen (sonst hieße es beim Wiederherstellen nach Ablauf der Sitzung „zu groß“ statt „neu anmelden“), sonst 413."""
        if geraet:
            self._geraet_weiterleiten(None)
        self._host_pruefen()
        if self.path.startswith("/api/"):
            raise Eingabefehler(TEXT_KEINE_SITZUNG, 401)
        raise Eingabefehler(TEXT_ZU_GROSS, 413)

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
        if self.pf.nur_https and m == "POST" and pfad in NUR_HTTPS_WEGE and not self._transport_sicher():
            raise Eingabefehler(TEXT_NUR_HTTPS, 400)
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
    def _https(self) -> bool:
        """Kam die Anfrage über HTTPS (Einstellung oder X-Forwarded-Proto des eingetragenen Proxys; von anderen kann ihn jeder fälschen)?"""
        return self.pf.sicher or (self._vom_proxy() and (self.headers.get("X-Forwarded-Proto") or "").split(",")[0].strip().lower() == "https")
    def _transport_sicher(self) -> bool:
        """Kam die Anfrage wirklich verschlüsselt an (für ANMELDEDIENST_NUR_HTTPS)? Vom eingetragenen Proxy entscheidet sein X-Forwarded-Proto (auch auf
        Loopback), sonst nur eine Gegenstelle auf Loopback. ANMELDEDIENST_SICHER zählt hier nicht: Es sagt nur, wie Cookies gesetzt werden."""
        if self._vom_proxy():
            return (self.headers.get("X-Forwarded-Proto") or "").split(",")[0].strip().lower() == "https"
        try:
            return ipaddress.ip_address(self.client_address[0]).is_loopback
        except ValueError:
            return False
    def _vom_proxy(self) -> bool:
        """Kommt die Anfrage vom eingetragenen Proxy (ANMELDEDIENST_PROXY)? Nur dann gelten seine Weiterleitungs-Köpfe."""
        return bool(self.pf.proxy) and self.client_address[0] == self.pf.proxy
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


ADMIN_AKTIONEN = {"/anmeldedienst/admin/loeschen": "_admin_loeschen", "/anmeldedienst/admin/papierkorb/leeren": "_admin_korb_leeren",
                  "/anmeldedienst/admin/papierkorb/zurueck": "_admin_korb_zurueck", "/anmeldedienst/admin/passwort-zuruecksetzen": "_admin_passwort",
                  "/anmeldedienst/admin/sperren": "_admin_sperren", "/anmeldedienst/admin/neu-anlegen": "_admin_neu_anlegen",
                  "/anmeldedienst/admin/einladung": "_admin_einladung", "/anmeldedienst/admin/rolle": "_admin_rolle",
                  "/anmeldedienst/admin/mail": "_admin_mail", "/anmeldedienst/admin/test-mail": "_admin_test_mail", "/anmeldedienst/admin/smtp": "_admin_smtp",
                  "/anmeldedienst/admin/smtp/passwort-entfernen": "_admin_smtp_passwort_weg", "/anmeldedienst/admin/smtp/aus": "_admin_smtp_aus",
                  "/anmeldedienst/admin/sitzungen-beenden": "_admin_sitzungen_beenden",
                  "/anmeldedienst/admin/passwort-regeln": "_admin_passwort_regeln",
                  "/anmeldedienst/admin/anmeldesperre-aufheben": "_admin_anmeldesperre"}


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


def dienst(daten: str) -> None:
    """Startet den Anmeldedienst mit den Angaben aus der Umgebung und läuft bis SIGTERM oder Strg+C. Vorher die Übernahme aus ANMELDEDIENST_UEBERNAHME
    und fehlende Einmal-Codes offener Konten (codes_nachtragen).
    Sind /data oder der Personenordner nicht beschreibbar, läuft statt dessen der Notdienst."""
    personen_ordner, profile = umgebung_wert("PERSONEN", PERSONEN_VORGABE), umgebung_wert("PROFILE", "")
    if notdienst := anmelde_betrieb.notdienst_oder_none(daten, personen_ordner, int(os.environ.get("PORT", "8000")), os.environ.get("HOST", "0.0.0.0")):
        notdienst.serve_forever()
        return
    for meldung in anmelde_personen.uebernehmen(personen_datei(daten), umgebung_wert("UEBERNAHME", ""),
                               [UEBERNAHME_VORGABE, personen_ordner], profile):
        print(meldung, flush=True)
    for meldung in anmelde_sitzungen.codes_nachtragen(personen_datei(daten)):
        print(meldung, flush=True)
    papierkorb = umgebung_wert("PAPIERKORB", PAPIERKORB_VORGABE)
    wurzeln = [personen_ordner, papierkorb, *(p["ordner"] for p in anmelde_grund.personen_lesen(personen_datei(daten)))]
    for meldung in anmelde_betrieb.rechte_einschraenken(daten, wurzeln) if RECHTE_POSIX else []:
        print(meldung, flush=True)
    pf = Anmeldedienst(daten, os.environ.get("HOST", "0.0.0.0"), int(os.environ.get("PORT", "8000")), os.environ.get("HO_HOSTS", ""),
                   umgebung_wert("APP", APP_VORGABE), umgebung_wert("SICHER", "") == "1",
                   umgebung_wert("INTERN_HOST", INTERN_HOST), personen_ordner, profile, umgebung_wert("PROXY", ""),
                   papierkorb, intern_token=umgebung_wert("INTERN_TOKEN", ""), nur_https=umgebung_wert("NUR_HTTPS", "") == "1")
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
    """Befehlszeile: ohne Befehl der Dienst, gesund (Healthcheck: 0 gesund, 1 nicht), sonst person-anlegen, passwort-setzen, einmal-code, person-loeschen, liste, admin-setzen, uebernahme-freigeben, umziehen.
    -> Rückgabewert für exit (0 gut, 1 Regelverstoß, auch wenn beide Personenlisten da sind, 2 unbekannter Befehl). Setzt zuerst die umask UMASK_NUR_BESITZER."""
    os.umask(UMASK_NUR_BESITZER)      # D2: vor jedem Befehl (auch per docker exec): Zwischenordner von makedirs und kopierte Profile nur für den Besitzer; die Apps der Personen erben sie über Popen
    argv = sys.argv[1:] if argv is None else argv
    daten = daten or umgebung_wert("DATEN", DATEN_VORGABE)
    befehl, args = (argv[0], argv[1:]) if argv else ("dienst", [])
    try:
        pfad = personen_datei(daten)
        if befehl == "dienst" and not args:
            dienst(daten)
        elif befehl == "gesund" and not args:                 # Healthcheck in compose.yaml: von innen, darum mit Alter und Platz
            werte = anmelde_betrieb._health_lesen(int(os.environ.get("PORT", "8000")))
            return 0 if werte is not None and gesund_urteil(werte) else 1
        elif befehl == "person-anlegen":
            a = _anlegen_angaben(args)
            code, einmal_hash = anmelde_sitzungen.einmal_code() if a["offen"] else ("", None)
            p = person_anlegen(pfad, a["benutzer"], a["ordner"], None if a["offen"] else _passwort_abfragen(), anzeige=a["anzeige"], intern=a["intern"],
                               admin=a["admin"], einmal_hash=einmal_hash)
            profile_kopieren(umgebung_wert("PROFILE", ""), a["ordner"])
            print(f"Angelegt: ID {p['kennung']}, Benutzer {p['benutzer']} (Anschluss {p['port']}). Wirksam nach Neustart des Containers."
                  + (f" Das Passwort legt die Person beim ersten Anmelden fest, nur mit diesem Einmal-Code (gilt {anmelde_grund.CODE_DAUER // 3600} Stunden): {code}"
                     if a["offen"] else ""))
        elif befehl == "passwort-setzen" and len(args) == 1:
            passwort_setzen(pfad, args[0], _passwort_abfragen())
            print("Passwort gesetzt. Gilt sofort; offene Sitzungen dieser Person sind beendet.")
        elif befehl == "einmal-code" and len(args) == 1:
            code, p = einmal_code_geben(pfad, args[0])
            print(TEXT_EINMAL_CODE.format(benutzer=p["benutzer"], stunden=anmelde_grund.CODE_DAUER // 3600, code=code))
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
            for p in anmelde_grund.personen_lesen(pfad):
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
