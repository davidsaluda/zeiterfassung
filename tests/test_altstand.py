# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Sicherungsnetz N2 (Pflichtenheft namen.md 9.1 und 9.3): Daten vom Stand 1825 und die Schnittstellen bleiben gültig, auch wenn Namen im Code
und Ordner umziehen (Abgleich -> Sync, alter Name des Anmeldedienstes -> Anmeldedienst) und die Git-Geschichte beim Release neu aufgebaut wird.

Testdaten in tests/altstand/, erzeugt von tests/altstand/erzeugen.py mit dem Code von fb9a58a (Version 20261118.1825) bzw. des Bezugs-Commits
6ce06b3 (Golden Master, vorher bb2cee9). Nie neu erzeugen: Eine gewollte Abweichung steht einzeln mit Grund in GEWOLLT_WERTE bzw. GEWOLLT_FELDER.
Die Tests sprechen die App über ihre Schnittstellen an (HTTP, Dateien), damit sie die Umbenennung im Code unverändert überstehen."""
import ast
import base64
import collections
import copy
import contextlib
import dataclasses
import functools
import glob
import importlib.util
import json
import os
import re
import shutil
import sqlite3
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from unittest import mock

from daten import konfig
import pruefdaten
import server
from daten import sicherung
from routen.routen_einstellungen import ABSCHNITT_INZWISCHEN
from tests.vorlage import SERVER_TAKT

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ALTSTAND = os.path.join(WURZEL, "tests", "altstand")
APP = os.path.dirname(os.path.abspath(server.__file__))        # die App, gegen die der Test läuft (PYTHONPATH)
ANMELDEDIENST = os.path.join(WURZEL, "anmeldedienst", "anmeldedienst.py")   # seit N1 S4; vorher unter altem Namen


def modul_laden(name: str, pfad: str):
    """Ein Modul aus einer Datei laden, ohne den Suchpfad zu ändern."""
    spec = importlib.util.spec_from_file_location(name, pfad)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


dienst = modul_laden("altstand_dienst", os.path.join(ALTSTAND, "dienst.py"))
erzeugen = modul_laden("altstand_erzeugen", os.path.join(ALTSTAND, "erzeugen.py"))   # Testwerte und Rechnung der Werte wie beim Erzeugen

ALTSTAND_PASSWORT, GERAET_A1, SATZ_ZEIT = erzeugen.ALTSTAND_PASSWORT, erzeugen.GERAET_A1, erzeugen.SATZ_ZEIT   # Testwerte, keine Geheimnisse
EIGENES_PASSWORT = "eigenes-passwort-1"
FALSCHES_PASSWORT = "falsches-passwort-1"
EIGENES_SALZ = bytes(range(16))                                  # fester Testwert: der eigene Schlüssel wird je Lauf nur einmal abgeleitet (600 000 Runden)
SYNC_DATEI_1825 = f"abgleich-{GERAET_A1}.zsich"
SYNC_ABGEMELDET_1825 = f"abgleich-{erzeugen.GERAET_A2}.zsich"    # Gerät a2 hat sich 1825 abgemeldet (Modul aus, letzter Sync)
SICHERUNG_1825 = "zeiterfassung-2026-11-18_182500-000000.zsich"
SYNC_KLARTEXT = "sync-inhalt-vor-umbenennung.json"
SYNC_KLARTEXT_ABGEMELDET = "sync-inhalt-abgemeldet-vor-umbenennung.json"
# Einstellungen, die mitwandern (db.SYNC_META), über die Oberfläche gesetzt: Büro je Woche (Jahr, Monat), Familientage, Freizeit-Start, ein eigenes Profil
SYNC_EINSTELLUNGEN = (("PUT", "/api/buero", {"rate": "2"}), ("PUT", "/api/buero", {"rate": "3", "zeitraum": "monat"}),
                      ("PUT", "/api/familientage", {"jahr": 2026, "aktiv": True}), ("PUT", "/api/freizeit", {"stand": "1:30", "datum": "2023-01-02"}),
                      ("POST", "/api/profile", {"name": "Altstand"}))
SYNC_META = {"konfig", "buero_pro_woche", "buero_pro_woche_monat", "familientage_2026", "freizeit_start_min", "gleitzeit_start_min", "profil:Altstand"}
SYNC_NAME = re.compile(r"abgleich-[0-9a-f]{16}\.zsich")          # namen.md S3
KOPF_SCHLUESSEL = {"art", "erstellt", "app", "geraet"}           # S4
INHALT_SCHLUESSEL = {"format", "geraet", "saetze", "abgemeldet", "angaben"}  # S5; „angaben“ seit 01.12.2026 (GEWOLLT_SYNC_ANGABEN)
FORMAT_1825 = 3
GERAET_FELDER = ("abgleich", "abgleich_aus", "abgleich_abgemeldet", "abgleich_allein", "abgleich_auto", "abgleich_partner", "abgleich_zaehlung",
                 "abgleich_weg", "abgleich_gelesen", "abgleich_format", "ablage_adresse", "ablage_schluessel", "ablage_geraet",
                 "ablage_fehler", "github_repo", "github_token", "github_privat")   # S6; abgleich_inhalt seit 08.12.2026 nicht mehr geschrieben (Sync-Fund 17), alte Dateien lesbar
ZUTUN_IDS = ("abgleich-passwort", "abgleich-anmeldung", "abgleich-fehler", "abgleich-konflikte", "abgleich-alt")   # S8
BROWSER_SPEICHER = "ho_abgleich_auto"                            # S9
VOR_SYNC = "vor-abgleich-"                                       # S10
VOR_SYNC_BEHALTEN = 5
MODUL_SYNC = "abgleich"                                          # S7
PERSONEN = {benutzer: passwort for benutzer, _, passwort in erzeugen.PERSONEN}
# Schlüssel, die ein Test bewusst als unbekannt in geraet.json setzt; abgleich_inhalt: Gerätedatei vor dem 29.11.2026 (gestrichen 08.12.2026, Sync-Fund 17)
UNBEKANNT_ERLAUBT = {"abgleich_inhalt"}
GITHUB_TEST = {k: erzeugen.ABLAGE_TEST[k] for k in ("github_repo", "github_token")}

FEHLT = "<fehlt>"
# Gewollte Abweichungen der Rechenwerte gegenüber 1825: Muster (re.fullmatch) für den Pfad (Schlüssel in werte-1825.json, Punkte für Unterfelder) -> Grund.
KRANK_IM_DIENST_FUELLT_AUF = ("Zählregel R3 (Regel 18.11.2026, Strang Kern Stufe a): „Krank im Dienst“ füllt die fehlende Zeit bis zum Tagessoll auf. "
                              "Im Prüfdatensatz der 15.02.2023: Soll 480 − Büro 180 = 300 Minuten; Ist neben dem Soll und Gleitzeit-Konto steigen um 05:00, "
                              "Quote und Freizeitkonto bleiben")
ALTE_LISTEN_R8 = ("R8 (Strang Exportlücken N8) und Runde 2.6: Übersicht und Datei (JSON, XML) tragen nur die Zeiträume krank_zeitraeume (mit Attest) und "
                  "elternzeit_zeitraeume; die Seite „Steuer“ liest die alten Listen nicht mehr")
GEWOLLT_WERTE = {r"pruefdaten\.(Monat 2023-02|Jahr 2023|Woche 2023-07)(\.\d+)*": KRANK_IM_DIENST_FUELLT_AUF,
                 r"(monat/2023/2|jahr/2023)\.text\.ist": KRANK_IM_DIENST_FUELLT_AUF,
                 r"konto/20(23|24|25)-12-31(\.\d+)*": KRANK_IM_DIENST_FUELLT_AUF,
                 r"jahr/20(23|24|25)\.steuer\.(krank|elternzeit)_liste(\.\d+)*": ALTE_LISTEN_R8}
# Gewollte Abweichungen der Antwortfelder gegenüber 1825: (Methode, Weg) -> {weggefallenes Feld: Grund}.
PROGNOSE_0C = "Runde 0c (Entscheidung E-0c, R7-Kern): eine Prognose-Rechnung; Feld „prognose“ entfällt, es gelten „jahr_prognose“ und „monat_prognose“"
WOCHE_OHNE_KONTEN = "Auftrag 26.11.2026: Seite Woche ohne Karte Freizeitkonto; den Stand liefert GET /api/gleitzeit"
WOCHE_OHNE_KONTO_ANFANG = "Debug 20.12.2026: „konto_anfang“ las die Oberfläche seit 26.11.2026 nicht mehr (Seite Woche ohne „Saldo bis“), Feld entfällt"
GEWOLLT_FELDER = {("GET", "/api/abgleich"): {"andere_geraete": "Liste der Geräte 01.12.2026 (GERAETE_LISTE)"},
                  ("GET", "/api/monat/2023/1"): {"prognose": PROGNOSE_0C}, ("GET", "/api/monat/2026/11"): {"prognose": PROGNOSE_0C},
                  ("GET", "/api/steuer/2023"): {"krank_liste": ALTE_LISTEN_R8, "elternzeit_liste": ALTE_LISTEN_R8},
                  ("GET", "/api/woche/2023/1"): {**dict.fromkeys(("freizeit_woche", "freizeit_konto", "freizeit_konto_min"), WOCHE_OHNE_KONTEN), "konto_anfang": WOCHE_OHNE_KONTO_ANFANG}}
# Gewollte Textänderungen in Fehlermeldungen gegenüber dem Bezug: alter Text -> neuer Text (nur Wortlaut, Status und Form bleiben).
SYNC_DATEI = "Debugging 29.11.2026, texte2 (Entscheidung des Entwicklers): sichtbar überall „Sync-Datei“ statt „Synchronisierungsdatei“"
SYNCHRONISIEREN = "ab-wortwahl 01.12.2026 (Entscheidung des Entwicklers): sichtbar „Synchronisieren“ statt „Synchronisierung“"
OHNE_ECHO = "Debugging 05.12.2026: Fehlermeldungen nennen die Eingabe nicht mehr (Schutz vor Echo ungeprüfter Eingaben)"
ZWOELF_ZEICHEN = "Sicherheit S2 (Entscheidung des Entwicklers 09.12.2026): neue Sync-Passwörter mindestens 12 Zeichen, alte bleiben gültig"
WINDOWS_APP = "Debugging 29.11.2026, texte2 (Entscheidung des Entwicklers): das Programm am Rechner heißt sichtbar überall „Windows-App“"
GEWOLLT_TEXTE = {"Das ist keine Synchronisierungsdatei dieser App (erwartet: abgleich-….zsich)": ("Das ist keine Sync-Datei dieser App (erwartet: abgleich-….zsich)", SYNC_DATEI),
                 "Noch keine Synchronisierungsdatei. Erst „Jetzt synchronisieren“ wählen.": ("Noch keine Sync-Datei. Erst „Jetzt synchronisieren“ wählen.", SYNC_DATEI),
                 "Das ist die Synchronisierungsdatei des Servers selbst. Sie lässt sich nicht von außen ersetzen.":
                     ("Das ist die Sync-Datei des Servers selbst. Sie lässt sich nicht von außen ersetzen.", SYNC_DATEI),
                 "Die Kopplung per Code gibt es nur in der Desktop-Fassung und in den Handy-Apps":
                     ("Die Kopplung per Code gibt es nur in der Windows-App und in den Handy-Apps", WINDOWS_APP),
                 "Die Synchronisierung ist abgeschaltet (Einstellungen → Module und Profile).":
                     ("Das Synchronisieren ist abgeschaltet (Einstellungen → Module und Profile).", SYNCHRONISIEREN)}
# Gewollt geänderte Zahl in einer Fehlermeldung: alter Text -> neuer Text; nur die Zahl ist anders (kein Begriffstausch).
ZAHL_GEAENDERT = {"Das Passwort braucht mindestens 8 Zeichen (höchstens 200).": ("Das Passwort braucht mindestens 12 Zeichen (höchstens 200).", ZWOELF_ZEICHEN)}
# Fehlermeldungen ohne Eingabe-Echo: alter Text -> neuer Text; der neue Text ist der alte ohne den Eingabe-Teil (kein Begriffstausch).
ECHO_ENTFERNT = {"Ungültiges Datum „morgen“ (erwartet JJJJ-MM-TT)": ("Ungültiges Datum (erwartet JJJJ-MM-TT)", OHNE_ECHO),
                 "Ungültiges Datum „None“ (erwartet JJJJ-MM-TT)": ("Ungültiges Datum (erwartet JJJJ-MM-TT)", OHNE_ECHO),
                 "Unbekannte Einstellung: unbekannt": ("Unbekannte Einstellung", OHNE_ECHO)}
TEXTE_NEU = {**GEWOLLT_TEXTE, **ECHO_ENTFERNT, **ZAHL_GEAENDERT}
# Gewollt neue Regeln (Schlüssel in konfig.STANDARD): fallen vor dem Vergleich mit dem Golden Master aus Antworten und Sync-Datei heraus, alles andere bleibt Byte für Byte.
GEWOLLT_NEUE_REGELN = {**dict.fromkeys(("zusatzurlaub_art", "zusatzurlaub_tage"), "Zusatzurlaub (23.11.2026): neue Regel, ab Werk „keiner“ und 0 Tage, rechnet "
                                       "also wie bisher; ältere Geräte überspringen sie und reichen sie weiter"),
                       # keine Regeln, aber derselbe Weg: neue Felder im Urlaubsstand (bericht.urlaub_stand, auch GET /api/jahr → urlaub)
                       **dict.fromkeys(("erholung", "zusatzurlaub"), "Zusatzurlaub (23.11.2026): Urlaubsstand nennt Erholungsurlaub und Zusatzurlaub getrennt; "
                                       "ohne Zusatzurlaub bleibt anspruch gleich"),
                       "dienstverhaeltnis": "Dienstverhältnis für die Frist des Resturlaubs (23.11.2026, Prüfbefund 2 zu fix/ansparen): eigene Regel statt der "
                                            "Wahl bei Kind krank, auch im Urlaubsstand des Jahres; ältere Geräte überspringen sie und reichen sie weiter",
                       **dict.fromkeys(("resturlaub_frist", "resturlaub_ansparen"),
                                       "Eigene Frist (23.11.2026, andere Beamte): neue Regeln ab Werk 31.03. und nicht ansparen, wirken nur beim Dienstverhältnis "
                                       "„eigen“, auch im Urlaubsstand des Jahres; ältere Geräte überspringen sie und reichen sie weiter"),
                       **dict.fromkeys(("gleitzeit_kappung", "kappung_stichtag", "kappung_grenze_min", "kappung_ab_jahr"),
                                       "Kappung der Gleitzeit (23.11.2026): neue Regeln ab Werk (nach Dienstverhältnis, 30.09., 50:00, ab 2027), wandern im Satz „konfig“; "
                                       "ältere Geräte überspringen sie und reichen sie unverändert weiter"),
                       "zutun_saldo_null_aus": "Hinweis-Grenze 0 = kein Hinweis (Entscheidung vom 23.11.2026): Kennung umgestellter Regeln (konfig.SALDO_NULL_AUS)",
                       "stempel_mitternacht": "Stempeluhr über Mitternacht (Entscheidung des Entwicklers vom 24.11.2026): neue Regel ab Werk aus, wandert im Satz "
                                              "„konfig“; ältere Geräte überspringen sie und reichen sie weiter",
                       **dict.fromkeys(("regelzeit_an", "regelzeit", "tagesgrenze_an", "tagesgrenze_min"),
                                       "Kappzeit (Auftrag vom 25.11.2026): neue Regeln ab Werk an (06:00–20:00, 10:00), gelten erst für Tage ab "
                                       "regeln.KAPPZEIT_AB, wandern im Satz „konfig“; ältere Geräte überspringen sie und reichen sie weiter"),
                       "gehen_hinweis_regelzeit": "Gehen vergessen nach der Regelarbeitszeit (Debugging 29.11.2026): neue Regel ab Werk an, nur ein Hinweis "
                                                  "der Oberfläche, wandert im Satz „konfig“; ältere Geräte überspringen sie und reichen sie weiter",
                       "gehen_hinweis_min": "Gehen vergessen nach … (21.12.2026): neue Regel ab Werk 09:55, nur ein Hinweis der Oberfläche, wandert im Satz „konfig“; "
                                            "ältere Geräte überspringen sie und reichen sie weiter",
                       "elternzeit_kuerzen": "Kürzung bei Elternzeit (Debugging 29.11.2026): neue Regel ab Werk aus, rechnet also wie bisher; wandert im Satz "
                                             "„konfig“ (Sync-Format 9)",
                       **dict.fromkeys(("anspruch_hand", "anspruch_regel"), "Anspruch nach Regel (26.12.2026): Der Urlaubsstand nennt, ob der Anspruch "
                                       "eingetragen ist, und den Wert der Regel"),
                       "elternzeit_kuerzung": "Kürzung bei Elternzeit (Debugging 29.11.2026): Urlaubsstand nennt die Kürzung, ohne Regel 0",
                       konfig.MONATSNACHWEIS_UMGESTELLT: "Monatsnachweis ab Werk nur bei „Nur Büro“ (Entscheidung des Entwicklers 16.12.2026): Kennung umgestellter "
                                                         "Regeln, wandert im Satz „konfig“; ältere Geräte überspringen sie und reichen sie weiter"}
# Seit 16.12.2026 (Entscheidung des Entwicklers) ist das Modul Monatsnachweis in den eingebauten Regeln aus: Der Bezug kennt es in module_aus nicht.
GEWOLLT_MODUL_AUS = konfig.MONATSNACHWEIS


def ohne_neue_regeln(x):
    """Kopie von x (Form einer Antwort oder Werte) ohne die Schlüssel aus GEWOLLT_NEUE_REGELN und ohne GEWOLLT_MODUL_AUS in module_aus, in jeder Tiefe."""
    if isinstance(x, dict):
        return {k: [m for m in v if m != GEWOLLT_MODUL_AUS] if k == "module_aus" and isinstance(v, list) else ohne_neue_regeln(v)
                for k, v in x.items() if k not in GEWOLLT_NEUE_REGELN}
    return [ohne_neue_regeln(v) for v in x] if isinstance(x, list) else x


def module_aus_als_form(x):
    """Form x (wie dienst.form) mit jeder Liste module_aus als ["str"], Listen danach ohne doppelte Formen: Seit GEWOLLT_MODUL_AUS ist module_aus der
    eingebauten Regeln nicht mehr leer, die Form wechselt also von [] zu ["str"]. Auf Bezug und neue Antwort angewandt, alles andere bleibt geprüft."""
    if isinstance(x, dict):
        return {k: ["str"] if k == "module_aus" else module_aus_als_form(v) for k, v in x.items()}
    if not isinstance(x, list):
        return x
    r = []
    for f in map(module_aus_als_form, x):
        if f not in r:
            r.append(f)
    return r


def sync_ohne_neue_regeln(inhalt: bytes) -> bytes:
    """Klartext der Sync-Datei ohne die neuen Regeln in den Sätzen „konfig“ und „profil:<Name>“, geschrieben wie sync.paket und konfig.speichern.
    AssertionError, wenn die App anders schreibt (sonst verdeckte das Neuschreiben eine Änderung am Format)."""
    def schreiben(d) -> bytes:
        """Wie sync.paket."""
        return json.dumps(d, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    d = json.loads(inhalt)
    assert schreiben(d) == inhalt, "Sync-Datei anders geschrieben als sync.paket"
    for satz in d["saetze"]:
        if satz["art"] == "meta" and (satz["schluessel"] == "konfig" or satz["schluessel"].startswith("profil:")) and satz["wert"]:   # Profile tragen die Regeln mit (Kappung seit 23.11.2026)
            innen = json.loads(satz["wert"]["v"])
            assert json.dumps(innen, ensure_ascii=False) == satz["wert"]["v"], "Satz „konfig“ anders geschrieben als konfig.speichern"
            satz["wert"]["v"] = json.dumps(ohne_neue_regeln(innen), ensure_ascii=False)
        elif satz["art"] == "meta" and satz["schluessel"].startswith(konfig.PROFIL_VORSILBE) and satz["wert"]:   # eigenes Profil, wie konfig.profil_text
            innen = json.loads(satz["wert"]["v"])
            assert konfig.profil_text(innen) == satz["wert"]["v"], "Profil anders geschrieben als konfig.profil_text"
            satz["wert"]["v"] = konfig.profil_text(ohne_neue_regeln(innen))
    return schreiben(d)

# Gewollt neue Antwortfelder gegenüber routen.json: (Methode, Weg) -> {neues Feld: Grund}; die Form ohne sie muss dem Bezug gleichen.
BRUECKENTAGE = "Wunsch 22.11.2026: GET /api/urlaub/<J> trägt den Brückentage-Vorschlag (bericht.brueckentage) im Feld „brueckentage“"
TAGESZIEL = "Kachel „Heute“ (Entscheidung des Entwicklers vom 24.11.2026): GET /api/woche trägt das Tagesziel im Feld „tagesziel“"
KIND_KRANK_VORGABEN = "Fehler Kind krank (Entscheidung des Entwicklers vom 24.11.2026): GET /api/urlaub/<J> nennt die Tage je Vorgabe im Feld „kind_krank_vorgaben“"
KAPPUNG_HINWEIS = "Kappung der Gleitzeit (23.11.2026): Hinweis „gekappt am …“ an Gleitzeit (sonst null) und Woche (sonst leer)"
FEIERABEND = "Feierabend (Entscheidung des Entwicklers vom 25.11.2026): die laufende Stempeluhr nennt, ab wann Tagessoll und 10-Stunden-Grenze erreicht sind"
KAPPZEIT_LIVE = ("Pause und Kappzeit (Auftrag vom 25.11.2026): die laufende Stempeluhr liefert die Stücke der Tagesrechnung („live“), aus denen "
                 "die Oberfläche die laufenden Minuten liest")
KONTO_LIVE = ("Auftrag 12.12.2026 (N1): die laufende Stempeluhr liefert auch die Stücke für die Änderung des Gleitzeit-Kontos („konto_live“, "
              "woche.konto_zuwachs), damit die Kachel „Gleitzeit“ mitläuft")
FREIZEIT_LIVE = ("Auftrag 14.12.2026 (T3): die laufende Stempeluhr liefert die Stücke für die Änderung des Freizeitkontos („freizeit_live“, "
                 "woche.freizeit_zuwachs), damit das Freizeitkonto an freien Tagen mitläuft")
GEWOLLT_NEU = {("GET", "/api/urlaub/2023"): {"brueckentage": BRUECKENTAGE, "kind_krank_vorgaben": KIND_KRANK_VORGABEN}, **{(m, w): {"kappung": KAPPUNG_HINWEIS} for m, w in (("GET", "/api/gleitzeit"), ("PUT", "/api/gleitzeit"), ("PUT", "/api/freizeit"))}, ("GET", "/api/woche/2023/1"): {"kappung": KAPPUNG_HINWEIS, "tagesziel": TAGESZIEL},
               **{(m, "/api/stempel"): {**dict.fromkeys(("soll_erreicht_um", "grenze_10h_um"), FEIERABEND), "live": KAPPZEIT_LIVE, "konto_live": KONTO_LIVE, "freizeit_live": FREIZEIT_LIVE}
                  for m in ("GET", "POST")}}
# Auftrag 29.11.2026 geraete (P6, P19): der Stand der Synchronisierung nennt dieses Gerät, nur mit Kennung (Name der Sync-Datei, kurz), nie ein Schlüssel
DIESES_GERAET = "Auftrag 29.11.2026 (P6, P19): Geräte-ID dieses Geräts auf Synchronisieren und in Einstellungen › Geräte und Anmeldung"
SYNC_STAND_WEGE = {(m, "/api/abgleich" + w) for m, w in (("GET", ""), ("PUT", ""), ("POST", "/abmelden"), ("POST", "/entscheiden"), ("POST", "/jetzt"),
                                                           ("POST", "/passwort"), ("POST", "/server-abmelden"))}   # Antworten mit dem Stand der Synchronisierung
SYNC_EINGERICHTET = ("Entscheidung des Entwicklers 29.11.2026: Der Stand der Synchronisierung sagt, ob sie eingerichtet ist (zutun._sync_eingerichtet); "
                     "dann zeigt die Web-App ohne Server kein Band zur Sicherung")
GEWOLLT_NEU.update({weg: {"dieses_geraet": DIESES_GERAET, "sync_eingerichtet": SYNC_EINGERICHTET} for weg in SYNC_STAND_WEGE})
# Entscheidung des Entwicklers 01.12.2026 (Liste der Geräte): Die Demo zeigt in GET /api/abgleich Beispielgeräte (demo.geraete_fuer), die Einträge der Liste
# tragen dazu eigenen Namen, Fassung, Gerät grob und „alt“. Die Form der Liste fällt deshalb auf beiden Seiten aus dem Vergleich (die Prüfungen in test_sync_geraeteliste).
GERAETE_LISTE = "Entscheidung des Entwicklers 01.12.2026: Liste der Geräte mit Angaben aus der Sync-Datei, Beispielgeräte in der Demo"
GEWOLLT_NEU[("GET", "/api/abgleich")]["andere_geraete"] = GERAETE_LISTE
# Bedienung 16.12.2026: Kommen nimmt den Ort, an dem zuletzt gebucht wurde („ho“ oder „dst“), die Stempeluhr nennt ihn darum
LETZTER_ORT = "Bedienung 16.12.2026: Ort wie zuletzt gebucht für den Knopf Kommen"
for _m in ("GET", "POST"):
    GEWOLLT_NEU[(_m, "/api/stempel")]["letzter_ort"] = LETZTER_ORT
# Entscheidung des Entwicklers 26.12.2026: GET /api/version nennt den Anzeigenamen des Release (urheber.VERSIONSNAME); „version“ bleibt der Stempel
GEWOLLT_NEU[("GET", "/api/version")] = {"name": "Entscheidung des Entwicklers 26.12.2026: Anzeigename vor dem Stempel (Version 1.1)"}
# Debugging 29.11.2026 (fehlerprotokoll): /health nennt Alter der jüngsten Nachtsicherung und freien Platz, nur Zahlen, ohne Pfade und Namen
HEALTH_AUSFUEHRLICH = "Debugging 29.11.2026: /health ausführlich für die Überwachung (routen_oberflaeche.alter_nachtsicherung, platz_frei)"
GEWOLLT_NEU[("GET", "/health")] = dict.fromkeys(("alter_nachtsicherung_stunden", "platz_frei_prozent"), HEALTH_AUSFUEHRLICH)
# Prüfung 3 Runde 2 (30.11.2026): Zeitpunkt einer gescheiterten Nachtsicherung für die Fehlerzeile der Seite Sicherung (sonst None)
GEWOLLT_NEU[("GET", "/api/sicherung/info")] = {"nacht_fehler": "Prüfung 3, 30.11.2026: gescheiterte Nachtsicherung sichtbar (db.nacht_fehler)"}
# Betrieb B2 (Entscheidung des Entwicklers 14.12.2026): letzte Wiederherstell-Probe der Sicherung {zeit, ok} für die Zeile „Letzte Probe“ (sonst None)
GEWOLLT_NEU[("GET", "/api/sicherung/info")]["probe"] = "Betrieb B2, 14.12.2026: Wiederherstell-Probe nach der Sicherung (db.letzte_probe)"
# Debugging 29.11.2026 (oberflaeche2): „Gehen um … Uhr gebucht“ nennt das gebuchte Ende, nicht die Uhr beim Absenden
GEWOLLT_NEU[("POST", "/api/stempel")]["ende"] = "Debugging 29.11.2026: gebuchtes Ende nach „Gehen“ (ISO) für den Rückgängig-Text (routen_zeiten.gehen_text)"
# Pausen sichtbar (Entscheidung des Entwicklers 05.12.2026): die laufende Stempeluhr nennt je Stufe der Pausenregel, ab wann die Pflichtpause abgeht
for _m in ("GET", "POST"):
    GEWOLLT_NEU[(_m, "/api/stempel")]["pflichtpause"] = "Pausen sichtbar 05.12.2026: Hinweis zur Pflichtpause der laufenden Uhr (stempel._pflicht_stufen)"
# Zeitzone auf Reisen (Entscheidung des Entwicklers 27.12.2026): die Seite zeigt die Wanduhr des Rechenkerns oder der Uhr
for _m in ("GET", "POST"):
    GEWOLLT_NEU[(_m, "/api/stempel")].update(dict.fromkeys(("versatz_min", "versatz_wechsel"), "Zeitzone 27.12.2026: Versatz der Wanduhr (stempel.versatz_angaben)"))
GEWOLLT_NEU[("POST", "/api/stempel")]["leer"] = "Abnahme 30.11.2026: Kommen und Gehen in derselben Minute, nichts gebucht (routen_zeiten.NICHTS_GEBUCHT)"
# Fund 09.12.2026: Wiederherstellen (und Werkseinstellungen, gleicher Weg db.wiederherstellen) nennt den Beginn einer dabei beendeten Stempeluhr
UHR_BEENDET = "Fund 09.12.2026: Wiederherstellen nennt die beendete Stempeluhr (db._laufende_uhr), sonst ginge die Zeit still verloren"
for _weg in ("/api/sicherung/wiederherstellen", "/api/werkseinstellungen"):
    GEWOLLT_NEU[("POST", _weg)] = {"uhr_beendet": UHR_BEENDET}
# Neue Felder nur dort, wo die Antwort im Bezug sie nicht hatte (sonst verglichen wie bisher): POST /api/stempel „verwerfen“ ohne, „start“ und „stop“ mit Rückgängig
GEWOLLT_NEU_WO_FEHLT = {("POST", "/api/stempel"): {"rueckgaengig": "Auftrag 05.12.2026: „Laufende Zeit verwerfen“ merkt die alte Uhr (routen_zeiten.verwerfen_mit_rueckgaengig)"}}
# Auftrag 23.11.2026 „Resturlaub und Ansparen“: Frist des Übertrags und automatisch angesparter Teil der Konten (in jeder Tiefe, auch GET /api/jahr → urlaub)
RESTURLAUB_FRIST = "Auftrag 23.11.2026: Resturlaub des Vorjahres mit Frist (bericht.urlaub_stand)"
GEWOLLT_NEU_TIEF = dict.fromkeys(("frist", "frist_vorbei", "frist_offen", "frist_angespart", "frist_verfallen", "frist_sicher", "frist_ansparen",
                                  "resturlaub_behalten", "behalten_moeglich", "automatisch", "von_hand", "automatisch_ab"), RESTURLAUB_FRIST)
# Auftrag A7 25.11.2026 „Fehlende Tage“: tage-fehlen in GET /api/zutun nennt bei mehreren Tagen alle (ISO-Daten); ältere Oberflächen übergehen das Feld
# Debugging 29.11.2026 (syncwdh): Staffel nach einem Fehlschlag (Stand) und ob der letzte Fehler von selbst vergeht (letzter)
GEWOLLT_NEU_TIEF["wiederholen"] = "Debugging 29.11.2026 (syncwdh): Sync nach Fehlschlag nach 1, 5, 15 Minuten wiederholen (sync.WIEDERHOLEN_NACH)"
GEWOLLT_NEU_TIEF.update(dict.fromkeys(("fehler_ziele",), "Debugging 30.11.2026 (syncwdh Runde 2): Fehler je Sync-Ziel (sync.fehler_ziele), die Warnung nennt das Ziel"))
GEWOLLT_NEU_TIEF["sicherung_rot_tage"] = "Audit 2 Runde 2 (30.11.2026): Rot-Grenze der Sicherungs-Erinnerung in GET /api/konfig fürs Band der Web-App"
GEWOLLT_NEU_TIEF["alt_tage"] = "Nacharbeit R3 10.12.2026: Grenze der Lage „Länger nicht synchronisiert“ der Sync-Statuszeile (zutun.SYNC_ALT_TAGE)"
GEWOLLT_NEU_TIEF["fehler_text"] = "Audit 2 Runde 2 (30.11.2026): GET /api/abgleich nennt fehlgeschlagene Ziele als Text (zutun.sync_fehler_text)"
GEWOLLT_NEU_TIEF.update(dict.fromkeys(("dienstbefreiung", "befreit", "befreit_min", "befreit_tage", "befreit_stunden", "befreit_eingetragen"),
                                     "Entscheidung des Entwicklers 09.12.2026: Dienstbefreiung (ganzer Tag und stundenweise) mit eigenem Zähler"))
GEWOLLT_NEU_TIEF["befreit_gekappt"] = "U19 09.12.2026: Tageszeile meldet, wenn von der Dienstbefreiung weniger zählt als eingetragen (bericht._befreit_gekappt)"
GEWOLLT_NEU_TIEF.update(dict.fromkeys(("vor_konto", "tagessoll_zeit"), "Abnahme 16.12.2026: Tageszeile meldet den Tag vor dem Erfassungsbeginn "
                                     "(bericht._zeile, ohne Soll) und das Tagessoll für die Vorbelegung beim Nachtragen"))
GEWOLLT_NEU_TIEF["vor_erfassung_ab"] = "Abnahme 16.12.2026: GET /api/jahr/<J>, /api/urlaub/<J>, /api/krank/<J>, /api/steuer/<J>, /api/monat/<J>/<M> und /api/woche/<J>/<KW> nennen den Erfassungsbeginn, wenn der ganze Zeitraum davor liegt (bericht._vor_erfassung_ab)"
GEWOLLT_NEU_TIEF["gehen_vergessen"] = "24.12.2026: eigenes Modul „Gehen vergessen?“ (konfig.MODULE, Name in GET /api/konfig „module“)"
GEWOLLT_NEU_TIEF["fehlend"] = "Auftrag A7 25.11.2026: Liste der fehlenden Tage in „Zu tun“ (zutun._luecken)"
GEWOLLT_NEU_TIEF.update(dict.fromkeys(("bleiben", "aus_konten"), "Debugging 29.11.2026: Urlaubsvorschau nennt je Konto, was danach bleibt, und die Herkunft des Angesparten Urlaubs (planung._jahr_zeile)"))
GEWOLLT_NEU_TIEF["ende_offen"] = "Entscheidung der Leitung 17.12.2026: Prognose meldet, ob die Quote am Ende nur aus der Annahme käme (bericht.hochrechnung), eine Quelle für Anzeige und „Zu tun“"
# Seit 25.11.2026 (Wunsch): GET /api/woche liefert für die Seite Tag jeden Eintrag eines Tages einzeln, auch einen und Stunden ohne Uhrzeit.
# Nur in Tageszeilen (mit „datum“); „eintraege“ von /api/zutun ist etwas anderes und bleibt.
GEWOLLT_TAG_NEU = {**dict.fromkeys(("eintraege", "eintraege_pause", "eintraege_summe"), "Einträge einzeln auf der Seite Tag (25.11.2026)"),
                   "stand": "Fingerabdruck des Tages gegen stilles Überschreiben beim Speichern (Durchgang 10, 26.12.2026)",
                   "kein_werktag": "Hinweis an alten Tagen mit Urlaub o. Ä. ohne Werktag (29.11.2026)",
                   "ohne_stunden_urlaub": "Hinweis an alten Urlaubstagen in Abschnitten ohne Stunden (Debugging 29.11.2026, ezurlaub, brueckenez)"}
# Auftrag 26.11.2026: Die Karten des HO-Spielraums zeigen den Quote-Ring der Seite Monat; nur in den Blöcken von GET /api/horest (mit „rest_min“).
GEWOLLT_SPIELRAUM_NEU = dict.fromkeys(("quote_zahl", "dst"), "Quote-Ring und Büro-Zeit auf den Karten des HO-Spielraums (26.11.2026)")
# Fund K1 08.12.2026: Die Prognose (Form mit „varianten“) nennt die HO-Grenze ihres Zeitraums für Text und Ring; nur dort, „grenze“ der Ampel bleibt verglichen.
GEWOLLT_PROGNOSE_NEU = {"grenze": "HO-Grenze des Zeitraums in der Prognose (bericht.hochrechnung, Fund K1 08.12.2026)"}
# Gewollt andere Werte: (Methode, Weg) -> (Ersatz für jahre[0] im Bezug, Grund, Ersatz oben in der Antwort)
KONTEN_GETRENNT = ("Debugging 29.11.2026, urlaubsantrag: Erholungsurlaub und Angesparter Urlaub sind getrennte Konten und heißen sichtbar so "
                   "(planung.PLAN_ARTEN, Bezeichnung der Jahreszeile)")
GEWOLLT_WERT = {("POST", "/api/planung/vorschau"): ({"vor": 30.0, "nach": 28.0, "bezeichnung": "Erholungsurlaub"}, RESTURLAUB_FRIST + ": der Übertrag 39 aus 2025 bleibt "
                                                    "bis 31.03.2026 ungenutzt und verfällt voraussichtlich (Angestellte ab Werk), Rest 2026 also 69 → 30; " + KONTEN_GETRENNT,
                                                    {"titel": "Erholungsurlaub"})}

# Gewollt entfallene Wege: Export-Formate ODT, ODS, Markdown, Text, JSON, XML, Word außer beim Monatsnachweis und CSV der Übersicht (Entscheidung des
# Entwicklers vom 25.11.2026: nur noch nützliche Formate). Sie antworten heute 404; „${…}“ in den Wegen der Oberfläche von 1825 steht für eine Zahl.
# Gewollt ohne Anhang (Entscheidung des Entwicklers vom 25.11.2026, Export nur noch PDF, Excel, CSV, Kalender): /api/export.json sind nur noch die
# Daten der Seite Export (Vorschau, Kalender), kein Download mehr.
GEWOLLT_OHNE_ANHANG = {("GET", "/api/export.json")}
# Gewollt andere Antwort (Methode, Weg) -> (Felder, Grund). Sync-Fund 2 vom 08.12.2026: Löschen eines Abschnitts, den es nicht (mehr) gibt, meldete still ok.
GEWOLLT_ANTWORT = {("DELETE", "/api/abschnitt/999999"): ({"status": 409, "form": {"fehler": "str"}, "wert": {"fehler": ABSCHNITT_INZWISCHEN}},
                                                         "Sync-Fund 2: alte Abschnitt-Nummer nach dem Synchronisieren, 409 statt stillem ok")}
# Abnahme Android 16.12.2026: vorgeschlagene Dateinamen der Downloads einheitlich „Zeiterfassung-…“; gespeicherte Namen bleiben
GEWOLLT_ANTWORT.update({("GET", weg): ({"anhang": f'attachment; filename="{name}"'}, "einheitliche Dateinamen der Downloads") for weg, name in (
    ("/api/kalender.ics", "Zeiterfassung-Kalender-alle.ics"), ("/api/kalender.ics?arten=urlaub", "Zeiterfassung-Kalender-alle.ics"),
    ("/api/kalender/2023.ics", "Zeiterfassung-Kalender-2023.ics"), ("/api/export.csv", "Zeiterfassung-alle-Tage-2026-11-18.csv"),
    ("/api/planung/2026-12-07_2026-12-08.ics", "Zeiterfassung-Planung.ics"), ("/api/sicherung", "Zeiterfassung-2026-11-18.db"),
    ("/api/profile/0.json", "Zeiterfassung-Profil-Nur_Zeiterfassung.json"), ("/api/steuer/2023.pdf", "Zeiterfassung-Homeoffice-Uebersicht-2023.pdf"),
    ("/api/steuer/2023.xlsx", "Zeiterfassung-Homeoffice-Uebersicht-2023.xlsx"))})
GEWOLLT_ANTWORT[("GET", "/api/kalender/2023.ics?ansehen=1")] = ({"anhang": 'inline; filename="Zeiterfassung-Kalender-2023.ics"'}, "einheitliche Dateinamen der Downloads")
# Wie GEWOLLT_ANTWORT, aber nur für eine Fassung: (Plattform, Methode, Weg) -> (Antwortteile, Grund)
GEWOLLT_ANTWORT_FASSUNG = {("server", "GET", "/api/ablage/abgleich-00000000000000c1.zsich"): (
                       {"status": 403, "form": {"fehler": "str", "kennung": "str"}, "wert": {"fehler": sicherung.ABLAGE_OHNE_PASSWORT, "kennung": sicherung.NACHWEIS_KENNUNG}},
                       "Sicherheit S2 (Entscheidung des Entwicklers 09.12.2026): Dateien der Ablage nur mit Lese-Nachweis, ohne Passwort am Server nie, "
                       "auch nicht die Auskunft, ob es sie gibt")}
ENTFALLEN = re.compile(r"/api/(monat/[^/]+/[^/]+\.(docx|odt|ods|md|txt|json|xml)|steuer/[^/]+\.(docx|odt|ods|md|txt|json|xml|csv)|export\.xml|kalender/\d+/\d+\.ics)")   # Monatskalender: Debugging 29.11.2026 (werkzeug2), kein Knopf, kein Aufrufer
# Gewollt entfallen nur für eine Methode -> Status heute (Funde 08.12.2026): GET /api/freizeit war eine Kopie von GET /api/gleitzeit, die Oberfläche
# liest dort (Nr. 9); POST und DELETE auf /api/buero lieferten still den Stand, nur GET und PUT gelten (Nr. 10)
ENTFALLEN_METHODE = {("GET", "/api/freizeit"): 404, ("POST", "/api/buero"): 405, ("DELETE", "/api/buero"): 405}


def entfallen(methode: str, weg: str) -> bool:
    """True, wenn der Weg gewollt entfallen ist: ENTFALLEN für jede Methode (heute 404), ENTFALLEN_METHODE nur für diese Methode (heute der Status dort)."""
    return bool(ENTFALLEN.fullmatch(weg)) or (methode, weg) in ENTFALLEN_METHODE


def lesen(name: str):
    """Eine Testdatei als JSON."""
    with open(os.path.join(ALTSTAND, name), encoding="utf-8") as f:
        return json.load(f)


def binaer(name: str) -> bytes:
    """Eine Binärdatei aus ihrer Base64-Fassung (<name>.b64)."""
    with open(os.path.join(ALTSTAND, name + ".b64"), encoding="ascii") as f:
        return base64.b64decode(f.read())


@functools.cache
def entschluesselt(name: str) -> tuple:
    """Kopf und Inhalt einer verschlüsselten Testdatei von 1825 (einmal je Lauf gerechnet)."""
    return sicherung.auspacken(binaer(name), ALTSTAND_PASSWORT)


@functools.cache
def eigener_schluessel() -> bytes:
    """Der Schlüssel zu EIGENES_PASSWORT und EIGENES_SALZ, wie ihn sicherung.passwort_setzen ableitet."""
    return sicherung.schluessel_ableiten(EIGENES_PASSWORT, EIGENES_SALZ)


@functools.cache
def schluessel_1825() -> tuple:
    """(Salz, Schlüssel) der Sync-Datei von 1825 als Hex, wie ein Gerät sie sich nach der ersten Eingabe des Passworts merkt („fremde“)."""
    kopf = sicherung.kopf_lesen(binaer(SYNC_DATEI_1825))
    return kopf["salz"].hex(), sicherung.schluessel_ableiten(ALTSTAND_PASSWORT, kopf["salz"], kopf["runden"]).hex()


@contextlib.contextmanager
def regeln_unberuehrt():
    """Die Regeln (konfig ist Modulzustand) nach dem Block wiederherstellen: Andere Tests im selben Prozess rechnen sonst mit fremden Regeln."""
    vorher = copy.deepcopy(konfig.VERSIONEN)
    try:
        yield
    finally:
        konfig.VERSIONEN[:] = vorher
        konfig._neu_berechnen()


def tage(db) -> list:
    """Alle Tage der Datenbank als Dicts (Datum als Text)."""
    return json.loads(json.dumps([dataclasses.asdict(t) for t in db.tage_alle()], default=str))


def abweichungen(alt, neu, pfad: str = "") -> list:
    """Alle Pfade, an denen ein JSON-Wert von 1825 heute anders ist (Punkte trennen die Ebenen). Ein Schlüssel von 1825, der fehlt, zählt;
    neue Schlüssel nicht (dazukommen bricht keinen alten Leser), auch nicht in den Einträgen einer gleich langen Liste (Index als Ebene)."""
    if isinstance(alt, dict) and isinstance(neu, dict):
        return [p for k in alt for p in abweichungen(alt[k], neu.get(k, FEHLT), f"{pfad}.{k}" if pfad else k)]
    if isinstance(alt, list) and isinstance(neu, list) and len(alt) == len(neu):
        return [p for i, (a, n) in enumerate(zip(alt, neu)) for p in abweichungen(a, n, f"{pfad}.{i}")]
    return [] if alt == neu else [pfad]


@contextlib.contextmanager
def app(daten: str, plattform: str):
    """Die heutige App im eigenen Thread auf einem freien Anschluss -> (Aufruf, Datenbank). Aufruf(methode, weg, koerper) -> (Status, JSON oder Bytes)."""
    with mock.patch.dict(os.environ, HO_PLATTFORM=plattform):
        httpd, db = server.erstellen(daten, 0)
        threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()

        def aufruf(methode: str, weg: str, koerper=None):
            """Eine Anfrage mit JSON-Kopf von der eigenen Seite."""
            roh = json.dumps(koerper if koerper is not None else {}).encode() if methode != "GET" else None
            req = urllib.request.Request(f"http://127.0.0.1:{httpd.server_address[1]}{weg}", data=roh, method=methode,
                                         headers={"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req) as r:
                    status, typ, roh = r.status, r.headers.get("Content-Type", ""), r.read()
            except urllib.error.HTTPError as e:
                status, typ, roh = e.code, e.headers.get("Content-Type", ""), e.read()
            return status, json.loads(roh) if typ.startswith("application/json") else roh
        try:
            yield aufruf, db
        finally:
            httpd.shutdown()
            httpd.server_close()


def sync_klartext(abmelden: bool = False) -> bytes:
    """Golden Master 9.3: Klartext der eigenen Sync-Datei, die die App aus dem Prüfdatensatz schreibt (Gerät a1, feste Änderungszeit), mit allen
    Einstellungen, die mitwandern (SYNC_EINSTELLUNGEN, Regeln). Weg wie bei der Person: Einstellungen, Passwort, Ordner, „Jetzt abgleichen“;
    abmelden: vorher Modul „Abgleich“ aus, dann ist es der letzte Abgleich und die Datei meldet das Gerät ab.
    Geöffnet wird die Datei mit dem gespeicherten Schlüssel. -> Inhalt als Bytes. AssertionError, wenn Name oder Umschlag nicht mehr stimmen."""
    from daten.db import Db
    with regeln_unberuehrt():
        konfig.zuruecksetzen()
        with tempfile.TemporaryDirectory() as t:
            daten, ziel = os.path.join(t, "daten"), os.path.join(t, "ziel")
            os.makedirs(ziel)
            os.makedirs(daten)
            sicherung.geraet_aendern(daten, geraet=GERAET_A1)
            db = Db(os.path.join(daten, "zeiterfassung.db"), GERAET_A1)
            db.uhr = lambda: SATZ_ZEIT
            pruefdaten.befuellen(db)                     # vor dem Start: Eine neue Datenbank bekäme sonst Regeln mit der Uhrzeit des Laufs
            schritte = SYNC_EINSTELLUNGEN + (("POST", "/api/abgleich/passwort", {"passwort": EIGENES_PASSWORT}), ("PUT", "/api/abgleich", {"ordner": ziel}))
            schritte += (("PUT", "/api/konfig", {"modus": "ueberall", "werte": {"module_aus": [MODUL_SYNC]}}),) if abmelden else ()
            with app(daten, "desktop") as (aufruf, app_db):
                app_db.uhr = db.uhr
                konfig.speichern(app_db)                     # die Regeln wandern als Satz „konfig“ mit
                for methode, weg, koerper in schritte + (("POST", "/api/abgleich/jetzt", {}),):
                    status, antwort = aufruf(methode, weg, koerper)
                    assert status == 200, antwort
            namen = os.listdir(ziel)
            assert namen == [f"abgleich-{GERAET_A1}.zsich"], namen
            with open(os.path.join(ziel, namen[0]), "rb") as f:
                kopf, inhalt = sicherung.auspacken(f.read(), schluessel=bytes.fromhex(sicherung.geraet_lesen(daten)["schluessel"]))
            assert set(kopf) == KOPF_SCHLUESSEL and kopf["art"] == "abgleich" and kopf["geraet"] == GERAET_A1, kopf
            return sync_ohne_neue_regeln(inhalt)


class MitApp(unittest.TestCase):
    """Grundlage: Temp-Datenordner, die Regeln der laufenden Tests bleiben unberührt (konfig ist Modulzustand)."""

    def setUp(self):
        """Temp-Ordner anlegen und die Regeln merken."""
        self.enterContext(regeln_unberuehrt())
        self.ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.ordner, True)
        self.daten = os.path.join(self.ordner, "daten")

    def sync_ordner(self) -> str:
        """Ein Cloud-Ordner, in dem die Sync-Datei von 1825 liegt."""
        ziel = os.path.join(self.ordner, "ziel")
        os.makedirs(ziel)
        with open(os.path.join(ziel, SYNC_DATEI_1825), "wb") as f:
            f.write(binaer(SYNC_DATEI_1825))
        return ziel

    def sync_einrichten(self, aufruf, ziel: str, eingeben: bool = False, fremd_bekannt: bool = False) -> None:
        """Eigenes Passwort und Ordner setzen. eingeben: das Passwort über die Oberfläche (sonst der schon abgeleitete Schlüssel, spart Rechenzeit).
        fremd_bekannt: Das Gerät kennt den Schlüssel der Datei von 1825 schon (wie nach der ersten Eingabe ihres Passworts)."""
        if eingeben:
            self.assertEqual(aufruf("POST", "/api/abgleich/passwort", {"passwort": EIGENES_PASSWORT})[0], 200)
        else:
            sicherung.geraet_aendern(self.daten, salz=EIGENES_SALZ.hex(), schluessel=eigener_schluessel().hex(), runden=sicherung.RUNDEN)
        if fremd_bekannt:
            sicherung.geraet_aendern(self.daten, fremde=dict([schluessel_1825()]))
        self.assertEqual(aufruf("PUT", "/api/abgleich", {"ordner": ziel})[0], 200)

    def tage_wie_1825(self, db) -> None:
        """Die Datenbank hat dieselben Tage wie 1825, Feld für Feld; neue Felder eines Tags zählen nicht (wie bei abweichungen)."""
        alt, neu = lesen("tage-1825.json"), tage(db)
        self.assertEqual(len(neu), len(alt))
        self.assertEqual([p for a, n in zip(alt, neu) for p in abweichungen(a, n, a["datum"])], [])

    def werte_wie_1825(self, db) -> None:
        """Die heutige App rechnet aus den Daten von 1825 dieselben Werte wie der Stand 1825, bis auf GEWOLLT_WERTE."""
        alt, neu = lesen("werte-1825.json"), erzeugen.werte_rechnen(db)
        unerwartet = [p for p in abweichungen(alt, neu) if not any(re.fullmatch(muster, p) for muster in GEWOLLT_WERTE)]
        self.assertEqual(unerwartet, [], "Rechenwerte anders als 1825 (gewollte Abweichungen in GEWOLLT_WERTE mit Grund eintragen)")


class SyncDatei1825(MitApp):
    """Eine Sync-Datei von 1825 (Format 3) wird gelesen und übernommen; Name und Umschlag der Datei bleiben."""

    def test_wird_gelesen_und_zusammengefuehrt(self):
        ziel = self.sync_ordner()
        with app(self.daten, "desktop") as (aufruf, db):
            self.sync_einrichten(aufruf, ziel)
            status, r = aufruf("POST", "/api/abgleich/jetzt", {"passwort": ALTSTAND_PASSWORT})
            self.assertEqual((status, r["letzter"]["ok"], r["letzter"]["geraete"]), (200, True, 1), r)
            if r["konflikte"]:                               # die neue Datenbank hat schon Regeln (Voreinstellung): die von 1825 übernehmen
                self.assertEqual(aufruf("POST", "/api/abgleich/entscheiden", {"alle": "dort"})[0], 200)
            self.tage_wie_1825(db)
            stempel_tag = next(t for t in tage(db) if t["datum"] == "2025-03-10")
            self.assertEqual((stempel_tag["dst"], stempel_tag["art"]), (180, ""))
            self.werte_wie_1825(db)

    def test_name_und_umschlag_bleiben(self):
        kopf, inhalt = entschluesselt(SYNC_DATEI_1825)
        alt = json.loads(inhalt)
        self.assertEqual((set(kopf), kopf["art"], alt["format"], alt["geraet"]), (KOPF_SCHLUESSEL, "abgleich", FORMAT_1825, GERAET_A1))
        self.assertLessEqual(set(alt), INHALT_SCHLUESSEL)
        ziel = self.sync_ordner()
        with app(self.daten, "desktop") as (aufruf, _):
            self.sync_einrichten(aufruf, ziel, fremd_bekannt=True)
            self.assertEqual(aufruf("POST", "/api/abgleich/jetzt", {})[0], 200)
            eigener = sicherung.geraet_lesen(self.daten)["geraet"]
        self.assertEqual(sorted(os.listdir(ziel)), sorted([SYNC_DATEI_1825, f"abgleich-{eigener}.zsich"]))
        self.assertTrue(all(SYNC_NAME.fullmatch(n) for n in os.listdir(ziel)))
        with open(os.path.join(ziel, f"abgleich-{eigener}.zsich"), "rb") as f:
            kopf, inhalt = sicherung.auspacken(f.read(), schluessel=eigener_schluessel())
        self.assertEqual((set(kopf), kopf["art"], kopf["geraet"]), (KOPF_SCHLUESSEL, "abgleich", eigener))
        self.assertLessEqual(set(json.loads(inhalt)), INHALT_SCHLUESSEL)

    def test_abgemeldetes_geraet_wird_erkannt(self):
        ziel = self.sync_ordner()
        with open(os.path.join(ziel, SYNC_ABGEMELDET_1825), "wb") as f:
            f.write(binaer(SYNC_ABGEMELDET_1825))
        with app(self.daten, "desktop") as (aufruf, _):
            self.sync_einrichten(aufruf, ziel, fremd_bekannt=True)
            status, r = aufruf("POST", "/api/abgleich/jetzt", {})
        self.assertEqual((status, r["letzter"]["ok"], r["letzter"]["geraete"], r["geraete_aktiv"], r["geraete_weg"]), (200, True, 2, 2, 1), r)

    def test_falsches_passwort(self):
        ziel = self.sync_ordner()
        with app(self.daten, "desktop") as (aufruf, db):
            self.sync_einrichten(aufruf, ziel)
            status, r = aufruf("POST", "/api/abgleich/jetzt", {"passwort": FALSCHES_PASSWORT})
            self.assertEqual((status, r["letzter"]["ok"], r["letzter"]["gesperrt"], r["letzter"]["uebernommen"]), (200, False, 1, 0), r)
            self.assertTrue(r["letzter"]["fehler"])
            self.assertEqual(tage(db), [])


class Sicherung1825(MitApp):
    """Eine Sicherung von 1825 lässt sich wiederherstellen: verschlüsselt (Handy, Web-App) und als Datenbank (Server, Nachtsicherung)."""

    def test_wiederherstellen_verschluesselt(self):
        with app(self.daten, "android") as (aufruf, db):
            status, r = aufruf("POST", "/api/handysicherung/wiederherstellen",
                               {"bestaetigt": True, "passwort": ALTSTAND_PASSWORT, "daten": base64.b64encode(binaer(SICHERUNG_1825)).decode()})
            self.assertEqual(status, 200, r)
            self.tage_wie_1825(db)
            self.assertIn("gleittage", aufruf("GET", "/api/konfig")[1]["werte"]["module_aus"])
            self.werte_wie_1825(db)

    def test_wiederherstellen_datenbank(self):
        kopf, inhalt = entschluesselt(SICHERUNG_1825)
        self.assertEqual(kopf["art"], "sqlite")
        with app(self.daten, "server") as (aufruf, db):
            status, r = aufruf("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "daten": base64.b64encode(inhalt).decode()})
            self.assertEqual(status, 200, r)
            self.tage_wie_1825(db)
            self.assertIn("gleittage", aufruf("GET", "/api/konfig")[1]["werte"]["module_aus"])
            self.werte_wie_1825(db)

    def test_alte_db_mit_modul_sync(self):
        self.assertEqual(konfig.pruefen({"module_aus": [MODUL_SYNC]}, gespeichert=True), {"module_aus": [MODUL_SYNC]})


class Geraet1825(MitApp):
    """geraet.json von 1825 wird gelesen; die Kopien vor dem Synchronisieren heißen und verhalten sich wie damals."""

    def test_felder_werden_gelesen(self):
        alt = lesen("geraet-1825.json")
        self.assertLessEqual(set(GERAET_FELDER), set(alt))
        os.makedirs(self.daten)
        shutil.copy(os.path.join(ALTSTAND, "geraet-1825.json"), os.path.join(self.daten, sicherung.GERAET_DATEI))
        self.assertEqual({k: v for k, v in sicherung.geraet_lesen(self.daten).items() if k in alt}, alt)
        with app(self.daten, "desktop") as (aufruf, db):
            self.assertEqual(db.geraet, GERAET_A1)
            status, stand = aufruf("GET", "/api/abgleich")
            self.assertEqual((status, stand["modul_aus"], stand["passwort"]), (200, True, True))
            status, k = aufruf("GET", "/api/konfig")
            self.assertIn(MODUL_SYNC, k["werte"]["module_aus"])
            self.assertIn("abgleich_allein", k)

    def test_vor_sync_kopien_werden_aufgeraeumt(self):
        alte = os.path.join(self.daten, "sicherung")
        os.makedirs(alte)
        for n in range(VOR_SYNC_BEHALTEN + 1):
            open(os.path.join(alte, f"{VOR_SYNC}2020-01-0{n + 1}_000000.db"), "wb").close()
        ziel = self.sync_ordner()
        with app(self.daten, "desktop") as (aufruf, _):
            self.sync_einrichten(aufruf, ziel, fremd_bekannt=True)
            self.assertEqual(aufruf("POST", "/api/abgleich/jetzt", {})[0], 200)
        kopien = sorted(n for n in os.listdir(alte) if n.startswith(VOR_SYNC) and n.endswith(".db"))
        self.assertEqual(len(kopien), VOR_SYNC_BEHALTEN)
        self.assertNotIn(f"{VOR_SYNC}2020-01-01_000000.db", kopien)


class Ablage1825(MitApp):
    """Der Server reicht Sync-Dateien aus seinem Ordner <daten>/abgleich weiter (S2, S10)."""

    def test_ordner_sync(self):
        ordner = os.path.join(self.daten, "abgleich")
        os.makedirs(ordner)
        with open(os.path.join(ordner, SYNC_DATEI_1825), "wb") as f:
            f.write(binaer(SYNC_DATEI_1825))
        with app(self.daten, "server") as (aufruf, _):
            status, liste = aufruf("GET", "/api/ablage")
            self.assertEqual((status, [d["name"] for d in liste["dateien"]]), (200, [SYNC_DATEI_1825]))
            # seit 10.12.2026 (S2): ohne Passwort am Server keine Datei; mit Passwort nur mit Lese-Nachweis
            self.assertEqual(aufruf("GET", f"/api/ablage/{SYNC_DATEI_1825}")[0], 403)
            schluessel, salz = bytes.fromhex("11" * 64), bytes.fromhex("00" * 16)
            sicherung.geraet_aendern(self.daten, salz=salz.hex(), schluessel=schluessel.hex(), runden=sicherung.RUNDEN_MIN)
            zufall = aufruf("GET", "/api/ablage")[1]["nachweis"]["zufall"]
            nachweis = sicherung.lese_nachweis(schluessel, salz, zufall, SYNC_DATEI_1825)
            self.assertEqual(aufruf("GET", f"/api/ablage/{SYNC_DATEI_1825}?zufall={zufall}&nachweis={nachweis}"), (200, binaer(SYNC_DATEI_1825)))


class Anmeldedienst1825(unittest.TestCase):
    """Personenliste und sitzungen.json von 1825 gelten im heutigen Anmeldedienst (S15): Passwort, Geräte-Schlüssel, Sperre, Sitzung; die Liste
    unter ihrem alten Namen heißt beim ersten Zugriff anmeldedienst.json (seit 14.12.2026)."""

    def setUp(self):
        """Den heutigen Anmeldedienst laden (nach N1 S4 unter neuem Namen) und einen Temp-Ordner anlegen."""
        self.enterContext(mock.patch.object(sys, "path", [os.path.dirname(ANMELDEDIENST), *sys.path]))   # seine Teile liegen daneben (seit 16.12.2026)
        self.dienst = modul_laden("anmeldedienst_altstand", ANMELDEDIENST)
        self.ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.ordner, True)

    def test_liste_wird_gelesen(self):
        shutil.copy(os.path.join(ALTSTAND, "personen-1825.json"), os.path.join(self.ordner, self.dienst.PERSONEN_DATEI_ALT))
        pfad = self.dienst.personen_datei(self.ordner)
        self.assertEqual(os.listdir(self.ordner), [self.dienst.PERSONEN_DATEI])
        personen = {p["benutzer"]: p for p in self.dienst.liste_lesen(pfad)["personen"]}
        self.assertEqual(sorted(personen), sorted(PERSONEN))
        self.assertTrue(self.dienst.passwort_pruefen(personen["anna"], PERSONEN["anna"]))
        self.assertFalse(self.dienst.passwort_pruefen(personen["anna"], PERSONEN["ben"]))
        self.assertTrue(personen["anna"].get("admin"))
        self.assertTrue(personen["clara"].get("gesperrt"))
        geraete = self.dienst.gueltige_geraete(personen["ben"])
        self.assertEqual([g["hash"] for g in geraete], [self.dienst.schluessel_hash(erzeugen.GERAET_SCHLUESSEL)])

    def test_sitzungen_werden_gelesen(self):
        pfad = os.path.join(self.ordner, "sitzungen.json")
        shutil.copy(os.path.join(ALTSTAND, "sitzungen-1825.json"), pfad)
        anna = next(p for p in lesen("personen-1825.json")["personen"] if p["benutzer"] == "anna")
        sitzung = self.dienst.sitzungen_laden(pfad)[self.dienst.schluessel_hash(erzeugen.SITZUNG_COOKIE)]
        self.assertEqual(sitzung[:2], (anna["kennung"], anna["salz"]))


class GeraetSchluessel(MitApp):
    """Jedes Feld, das die App in geraet.json schreibt, kennt sicherung._vorgabe() (S6): Ein umbenannter Schlüssel fiele sonst still aus der Datei
    und ein älterer Stand fände ihn nicht mehr (geraet_aendern lehnt keinen Schlüssel ab).
    shortcut: Die statische Prüfung folgt einem Zwischen-Dict nur innerhalb einer Funktion und Rückgabewerten nur aus derselben Datei; reicht
    eine Funktion den Dict weiter oder baut ihn in einer Schleife, hilft nur test_voller_lauf. Erweitern, wenn ein solcher Weg dazukommt."""

    def _schluessel(self, knoten) -> set:
        """Schlüssel eines Dict-Literals, auch in **{…}, ** (… if … else …) und verschachtelt."""
        if isinstance(knoten, ast.Dict):
            return {k.value for k in knoten.keys if isinstance(k, ast.Constant)} | {s for k, v in zip(knoten.keys, knoten.values) if k is None for s in self._schluessel(v)}
        if isinstance(knoten, ast.IfExp):
            return self._schluessel(knoten.body) | self._schluessel(knoten.orelse)
        return set()

    @staticmethod
    def _aufgerufen(k) -> str:
        """Name der aufgerufenen Funktion oder Methode eines Aufrufs."""
        return k.func.attr if isinstance(k.func, ast.Attribute) else getattr(k.func, "id", "")

    def _argumente(self, k) -> set:
        """Schlüssel aus den Argumenten eines Aufrufs: name=…, **{…} und Dict-Literale."""
        return ({a.arg for a in k.keywords if a.arg} | {s for a in k.keywords if a.arg is None for s in self._schluessel(a.value)}
                | {s for a in k.args if isinstance(a, ast.Dict) for s in self._schluessel(a)})

    def _geschrieben(self, baum) -> set:
        """Alle Schlüssel, die eine Datei an geraet_aendern(…) gibt, direkt oder über einen Zwischen-Dict, der per **name hineingeht."""
        gefunden = {s for k in ast.walk(baum) if isinstance(k, ast.Call) and self._aufgerufen(k) == "geraet_aendern" for s in self._argumente(k)}
        funktionen = {f.name: f for f in ast.walk(baum) if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef))}
        for f in funktionen.values():
            gefunden |= self._ueber_zwischen_dict(f, funktionen)
        return gefunden

    def _ueber_zwischen_dict(self, funktion, funktionen: dict) -> set:
        """Schlüssel eines Dicts, das die Funktion per **name an geraet_aendern gibt: name = {…}, name["x"] = …, name.update(x=…, {…}) und
        name.update(f(…)) mit den Dict-Literalen, die f (aus derselben Datei) zurückgibt."""
        knoten = list(ast.walk(funktion))
        namen = {a.value.id for k in knoten if isinstance(k, ast.Call) and self._aufgerufen(k) == "geraet_aendern"
                 for a in k.keywords if a.arg is None and isinstance(a.value, ast.Name)}
        gefunden = set()
        for k in knoten:
            if isinstance(k, ast.Assign):
                for z in k.targets:
                    if getattr(z, "id", "") in namen:
                        gefunden |= self._schluessel(k.value)
                    elif isinstance(z, ast.Subscript) and getattr(z.value, "id", "") in namen and isinstance(z.slice, ast.Constant):
                        gefunden.add(z.slice.value)
            elif isinstance(k, ast.Call) and self._aufgerufen(k) == "update" and getattr(k.func.value, "id", "") in namen:
                gefunden |= self._argumente(k)
                for a in k.args:
                    if isinstance(a, ast.Call) and self._aufgerufen(a) in funktionen:
                        gefunden |= {s for r in ast.walk(funktionen[self._aufgerufen(a)]) if isinstance(r, ast.Return) for s in self._schluessel(r.value)}
        return gefunden

    def test_keyword_argumente_statisch(self):
        dateien = (glob.glob(os.path.join(APP, "**", "*.py"), recursive=True) + glob.glob(os.path.join(WURZEL, "mobil", "android", "app", "src", "main", "python", "*.py"))
                   + glob.glob(os.path.join(WURZEL, "tests", "*.py")))
        bekannt, funde = set(sicherung._vorgabe()), {}
        for pfad in dateien:
            with open(pfad, encoding="utf-8") as f:
                for s in self._geschrieben(ast.parse(f.read())) - bekannt - UNBEKANNT_ERLAUBT:
                    funde.setdefault(s, []).append(os.path.relpath(pfad, WURZEL))
        self.assertGreater(len(dateien), 10)
        self.assertEqual(funde, {})

    def test_voller_lauf(self):
        ziel = self.sync_ordner()
        with app(self.daten, "desktop") as (aufruf, _):
            self.sync_einrichten(aufruf, ziel, eingeben=True)
            self.assertEqual(aufruf("PUT", "/api/abgleich", {"auto": True})[0], 200)
            self.assertEqual(aufruf("POST", "/api/abgleich/jetzt", {"passwort": ALTSTAND_PASSWORT})[0], 200)
            self.assertEqual(aufruf("PUT", "/api/konfig", {"modus": "ueberall", "werte": {"module_aus": [MODUL_SYNC]}})[0], 200)
            status, r = aufruf("POST", "/api/abgleich/jetzt", {})
            self.assertEqual((status, r["modul_aus"], r["letzter_offen"]), (200, True, False), r)
        gekoppelt = os.path.join(self.ordner, "gekoppelt")
        os.makedirs(gekoppelt)
        fein = {**GITHUB_TEST, "github_token": "github_pat_" + GITHUB_TEST["github_token"]}      # Koppeln nimmt nur fein abgestufte Tokens mit (S7)
        server._koppel_merken(gekoppelt, server._koppel_inhalt({**sicherung.geraet_lesen(self.daten), **fein}), True)
        self.assertEqual(sicherung.geraet_lesen(gekoppelt)["github_repo"], GITHUB_TEST["github_repo"])
        for ordner in (self.daten, gekoppelt):
            with open(os.path.join(ordner, sicherung.GERAET_DATEI), encoding="utf-8") as f:
                felder = set(json.load(f))
            self.assertLessEqual(felder, set(sicherung._vorgabe()), ordner)
            self.assertLessEqual(set(GERAET_FELDER), felder, ordner)


class Browser1825(unittest.TestCase):
    """Schlüssel, die im Browser gespeichert sind (S8, S9), gibt es in der Oberfläche und im Rechenkern noch."""

    def _quelltext(self, muster: str) -> str:
        """Alle Dateien eines Musters unter app/ zusammen."""
        text = ""
        for pfad in glob.glob(os.path.join(APP, "**", muster), recursive=True):
            with open(pfad, encoding="utf-8") as f:
                text += f.read()
        return text

    def test_speicher_und_zutun_ids(self):
        self.assertIn(BROWSER_SPEICHER, self._quelltext("*.js"))
        python = self._quelltext("*.py")
        for kennung in ZUTUN_IDS:
            self.assertRegex(python, rf"[\"']{re.escape(kennung)}[\"']")


# Gewollt seit 23.11.2026: Sync-Format 6 (Unterschrift des Monatsnachweises, nachweis_ort usw.), damit Geräte mit Release v20261122.1619 (Format 5)
# „bitte aktualisieren“ melden statt die Datei als ungültig abzulehnen. Sonst bleibt jedes Byte gleich.
# Seit 23.11.2026 Format 7 („Resturlaub behalten“ je Jahr, resturlaub_behalten_<Jahr>; Kappung der Gleitzeit mit neuen Regeln und Übernahme
# kappung_uebernahme_<Jahr>; Zusatzurlaub mit Regeln zusatzurlaub_art und zusatzurlaub_tage): Format 6 lehnte die unbekannten Schlüssel ab.
# Seit 25.11.2026 Format 8 (Einträge je Tag, eintraege_<Datum>): Format 7 lehnte den unbekannten Schlüssel ab.
# Seit 29.11.2026 Format 9 (Regel elternzeit_kuerzen): ältere Geräte rechneten still ungekürzt; der Schlüssel selbst fällt über GEWOLLT_NEUE_REGELN weg.
# Seit 01.12.2026 Format 10 (ignorierte Befunde von „Daten prüfen“, pruefen_ignoriert_<Schlüssel>): Format 9 lehnte den unbekannten Schlüssel ab.
# Der Prüfdatensatz hat keinen ignorierten Befund, sonst bleibt jedes Byte gleich.
# Seit 02.12.2026 Format 11 (Pause von Hand 0 je Eintrag, regeln.PAUSE_AUS): Format 10 verwarf solche Einträge still.
# Seit 09.12.2026 Format 12 (Dienstbefreiung: Art dienstbefreiung_tag, Tag-Feld befreit): Format 11 lehnte beides ab.
# Seit 16.12.2026 Format 13 (laufende Stempeluhr stempel_laufend, Pause-Merker, verdrängte Uhr): Format 12 lehnte die unbekannten Schlüssel ab.
# Seit 26.12.2026 Format 14 (Anspruch eines Jahres leer = Regel, Entscheidung des Entwicklers): Der Prüfdatensatz trägt für 2025 nur einen Übertrag ein;
# bis Format 13 schrieb das den Wert der Regel als eigenen Anspruch fest. Das Jahr 2023 mit eingetragenem Anspruch bleibt Byte für Byte gleich.
GEWOLLT_SYNC_FORMAT = (b'{"format":5,', b'{"format":14,')
GEWOLLT_ANSPRUCH_NACH_REGEL = (b'"schluessel":"2025","wert":{"anspruch":30.0,', b'"schluessel":"2025","wert":{"anspruch":null,')
# Seit 09.12.2026 trägt jeder Tag das Feld befreit (Minuten stundenweise Dienstbefreiung); im Prüfdatensatz überall 0, sonst bleibt jedes Byte gleich.
GEWOLLT_SYNC_BEFREIT = "befreit"
# Seit 23.11.2026 (Hinweis-Grenze 0 = kein Hinweis, im selben Format 7): Der Bezug hat Minus 0 im alten Sinn „wie Plus“ (40); konfig._saldo_minus_alt
# stellt das beim Laden auf den Plus-Wert um, die Sync-Datei trägt daher 40 (in „konfig“ und im eigenen Profil).
GEWOLLT_SALDO_MINUS = (b'zutun_saldo_minus\\": 0,', b'zutun_saldo_minus\\": 40,')
# Seit 25.11.2026 wandern die Einträge je Tag mit (eintraege_<Datum>, Format 8): Der Prüfdatensatz hat gestempelte Tage, deren Sätze der Bezug nicht kennt.
# Ohne sie bleibt jedes Byte gleich (gleiche Schreibweise wie sync.paket).
GEWOLLT_SYNC_EINTRAEGE = re.compile(r"eintraege_\d{4}-\d{2}-\d{2}")
# Seit 16.12.2026 (Format 13) wandert die Stempeluhr mit: Der Prüfdatensatz stempelt, also steht die Löschmarke von stempel_laufend in der Datei.
GEWOLLT_SYNC_UHR = re.compile(r"stempel_(?:laufend|pause|verworfen)")
# Vermerk und „geprüft“ am Tag entfallen (Entscheidung 26.11.2026: „dafür gibt es die Anmerkungen“): Sie fehlen heute in den Tagen der Sync-Datei
# in den Tageszeilen von Woche und Monat und im Gesamtexport. Geräte alter Version (Format 5 bis 8) füllen fehlende Felder selbst mit "" und 0 (sync._wert_tag).
GEWOLLT_ENTFALLEN_TAG = ("vermerk", "geprueft")
GEWOLLT_SYNC_VERMERK = (b',"vermerk":"","geprueft":0}', b"}")
GEWOLLT_ENTFALLEN_WEGE = ("/api/woche/", "/api/monat/", "/api/export.json")


def ohne_entfallene_tagfelder(x):
    """Kopie von x (Form einer Antwort) ohne die Schlüssel aus GEWOLLT_ENTFALLEN_TAG, in jeder Tiefe."""
    if isinstance(x, dict):
        return {k: ohne_entfallene_tagfelder(v) for k, v in x.items() if k not in GEWOLLT_ENTFALLEN_TAG}
    return [ohne_entfallene_tagfelder(v) for v in x] if isinstance(x, list) else x


# Seit 01.12.2026 (Entscheidung des Entwicklers, Liste der Geräte) bewusst ohne Formatsprung: Feld „angaben“ (eigener Name, Fassung, Gerät grob) neben
# „saetze“; ältere Leser übersehen es (sync.paket_lesen liest nur „format“ und „saetze“). Sonst bleibt jedes Byte gleich.
GEWOLLT_SYNC_ANGABEN = "angaben"


def ohne_eintraege(roh: bytes) -> bytes:
    """Klartext einer Sync-Datei ohne die Sätze der Einträge je Tag (GEWOLLT_SYNC_EINTRAEGE) und der Stempeluhr (GEWOLLT_SYNC_UHR), ohne GEWOLLT_SYNC_ANGABEN und ohne befreit 0 an Tagen
    (GEWOLLT_SYNC_BEFREIT), sonst unverändert geschrieben."""
    d = json.loads(roh)
    d.pop(GEWOLLT_SYNC_ANGABEN, None)
    d["saetze"] = [s for s in d["saetze"] if not (s["art"] == "meta" and (GEWOLLT_SYNC_EINTRAEGE.fullmatch(s["schluessel"]) or GEWOLLT_SYNC_UHR.fullmatch(s["schluessel"])))]
    for s in d["saetze"]:
        if s["art"] == "tag" and isinstance(s.get("wert"), dict) and s["wert"].get(GEWOLLT_SYNC_BEFREIT) == 0:
            del s["wert"][GEWOLLT_SYNC_BEFREIT]
    return json.dumps(d, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


class SyncDatei(unittest.TestCase):
    """Golden Master 9.3: Die Umbenennung im Code ändert kein Byte am Inhalt der Sync-Datei (gilt von N2 bis Ende N4b)."""

    def _wie_im_bezug(self, name: str, neu: bytes) -> None:
        """Erst die obersten Schlüssel (lesbare Meldung), dann jedes Byte."""
        with open(os.path.join(ALTSTAND, name), "rb") as f:
            erwartet = f.read().replace(*GEWOLLT_SYNC_FORMAT, 1).replace(*GEWOLLT_SALDO_MINUS).replace(*GEWOLLT_SYNC_VERMERK).replace(*GEWOLLT_ANSPRUCH_NACH_REGEL)
        neu = ohne_eintraege(neu)
        self.assertEqual(sorted(json.loads(neu)), sorted(json.loads(erwartet)))
        self.assertEqual(neu, erwartet)

    def test_inhalt_unveraendert(self):
        neu = sync_klartext()
        self.assertTrue({s["schluessel"] for s in json.loads(neu)["saetze"] if s["art"] == "meta"} >= SYNC_META, "nicht alle Einstellungen im Golden Master")
        self._wie_im_bezug(SYNC_KLARTEXT, neu)

    def test_abgemeldet_unveraendert(self):
        neu = sync_klartext(abmelden=True)
        self.assertIs(json.loads(neu).get("abgemeldet"), True)
        self._wie_im_bezug(SYNC_KLARTEXT_ABGEMELDET, neu)


class Routen(unittest.TestCase):
    """Golden Master der Routen (gegen den Bezugs-Commit 6ce06b3) und die Wege von 1825. Gilt von N2 bis Ende N4b;
    danach ändern Phase-2-Teams Wege gewollt: routen.json neu erzeugen nur mit Grund in OPTIMIERUNG.md."""

    @classmethod
    def setUpClass(cls):
        """Die Anfragen der Liste einmal an die heutige App stellen (je Plattform ein Prozess)."""
        cls.bezug, cls.alt = lesen("routen.json"), lesen("routen-1825.json")
        cls.anfragen = [{k: a[k] for k in ("plattform", "methode", "weg", "koerper", "art", "vergleich") if k in a} for a in cls.bezug]
        cls.heute = dienst.abfragen(cls.anfragen)
        cls.heute_je = dict(zip(cls._schluessel(cls.anfragen), cls.heute))
        cls.alt_je = dict(zip(cls._schluessel(cls.alt), cls.alt))

    @staticmethod
    def _schluessel(liste: list) -> list:
        """Je Anfrage ein Schlüssel (Plattform, Methode, Weg, Art, Körper, Lauf-Nummer): ordnet die Anfragen von 1825 denen von heute zu, auch wenn
        die Liste wächst oder umsortiert wird. Die Lauf-Nummer trennt gleiche Anfragen (etwa GET /api/abgleich vor und nach dem Passwort)."""
        gezaehlt, schluessel = collections.Counter(), []
        for a in liste:
            k = (a["plattform"], a["methode"], a["weg"], a.get("art", ""), json.dumps(a.get("koerper"), sort_keys=True))
            schluessel.append((*k, gezaehlt[k]))
            gezaehlt[k] += 1
        return schluessel

    def _paare(self) -> list:
        """(Anfrage von 1825 mit ihrer Antwort damals, Antwort heute) für jede Anfrage von 1825, die es in routen.json noch gibt."""
        return [(a, self.heute_je[k]) for k, a in self.alt_je.items() if k in self.heute_je]

    def _anfrage(self, a: dict) -> str:
        """Kurzname einer Anfrage für Meldungen."""
        return f"{a['plattform']} {a['methode']} {a['weg']} {a.get('art', '')}".strip()

    @staticmethod
    def _ohne_neue(a: dict, e: dict) -> dict:
        """Antwort von heute ohne die gewollt neuen Felder aus GEWOLLT_NEU (in der Form und, wo der Bezug Werte hat, in den Werten; oberste Ebene)
        und GEWOLLT_NEU_TIEF (in jeder Tiefe), dazu GEWOLLT_NEU_WO_FEHLT, wenn die Form im Bezug das Feld nicht hat."""
        def tief(x):
            """Kopie von x ohne die Schlüssel aus GEWOLLT_NEU_TIEF."""
            if isinstance(x, dict):
                return {k: tief(v) for k, v in x.items() if k not in GEWOLLT_NEU_TIEF}
            return [tief(v) for v in x] if isinstance(x, list) else x
        def einmal(x):
            """Form ohne doppelte Listenglieder: die Form nennt jede Gestalt einmal; ohne ein neues Feld können zwei Gestalten gleich werden."""
            if isinstance(x, dict):
                return {k: einmal(v) for k, v in x.items()}
            return [v for i, v in enumerate(map(einmal, x)) if v not in [einmal(w) for w in x[:i]]] if isinstance(x, list) else x

        def tag_neu(x) -> set:
            """Die gewollt neuen Schlüssel einer Tageszeile (GEWOLLT_TAG_NEU), eines Spielraum-Blocks (GEWOLLT_SPIELRAUM_NEU) oder einer Prognose (GEWOLLT_PROGNOSE_NEU), sonst keine."""
            if not isinstance(x, dict):
                return set()
            return (GEWOLLT_TAG_NEU.keys() & x.keys() if "datum" in x else set()) | (GEWOLLT_SPIELRAUM_NEU.keys() & x.keys() if "rest_min" in x else set()) \
                | (GEWOLLT_PROGNOSE_NEU.keys() & x.keys() if "varianten" in x else set())

        def formen(x):
            """Form wie tief, dazu ohne GEWOLLT_TAG_NEU in Tageszeilen; Tagesformen, die nur durch sie verschieden waren, stehen einmal da."""
            if isinstance(x, dict):
                return {k: formen(v) for k, v in x.items() if k not in GEWOLLT_NEU_TIEF and k not in tag_neu(x)}
            if not isinstance(x, list):
                return x
            liste = [(formen(v), bool(tag_neu(v))) for v in x]
            mit_neuen = [v for v, neu in liste if neu]
            return [v for i, (v, _) in enumerate(liste) if not (v in mit_neuen and v in [w for w, _ in liste[:i]])]
        bezug_form = a.get("form") if isinstance(a.get("form"), dict) else {}
        neu = {**(GEWOLLT_NEU.get((a["methode"], a["weg"])) or {}),
               **{k: v for k, v in GEWOLLT_NEU_WO_FEHLT.get((a["methode"], a["weg"]), {}).items() if k not in bezug_form}}
        if not isinstance(e.get("form"), dict):
            return e
        ohne = lambda d: {k: v for k, v in d.items() if k not in neu} if isinstance(d, dict) else d
        return {**e, "form": einmal(formen(ohne(e["form"]))), **({"wert": tief(ohne(e["wert"]))} if "wert" in e else {})}

    @staticmethod
    def _ueber_der_grenze(a: dict, e: dict, k: str) -> bool:
        """Wert einer Antwort mit dem Stand der Synchronisierung, den heute nur das neue Feld dieses_geraet über dienst.WERT_GRENZE hebt (Auftrag 29.11.2026):
        Die Aufnahme hält dann nur noch die Form fest, und die wird weiter verglichen. Nur für SYNC_STAND_WEGE."""
        return k == "wert" and "wert" in a and "wert" not in e and (a["methode"], a["weg"]) in SYNC_STAND_WEGE

    @staticmethod
    def _bezug_gewollt(a: dict) -> dict:
        """Bezug mit den gewollt anderen Werten aus GEWOLLT_WERT (jahre[0] ersetzt), mit module_aus in der Form wie module_aus_als_form, ohne Vermerk und „geprüft“ in Woche, Monat und Gesamtexport (GEWOLLT_ENTFALLEN_TAG), ohne entfallene Module (konfig.MODULE_ENTFALLEN: Export
        Markdown und Text, Entscheidung des Entwicklers vom 25.11.2026) in der Form von GET/PUT /api/konfig, ohne die weggefallenen Felder aus GEWOLLT_FELDER in der Form; ohne Anhang bei GEWOLLT_OHNE_ANHANG; ganze Antwortteile aus GEWOLLT_ANTWORT; Fehlertexte aus GEWOLLT_TEXTE, ECHO_ENTFERNT und ZAHL_GEAENDERT neu."""
        a = {**a, **GEWOLLT_ANTWORT.get((a["methode"], a["weg"]), ({}, ""))[0], **GEWOLLT_ANTWORT_FASSUNG.get((a["plattform"], a["methode"], a["weg"]), ({}, ""))[0]}
        if "form" in a:
            a = {**a, "form": module_aus_als_form(a["form"])}
        if a["weg"].startswith(GEWOLLT_ENTFALLEN_WEGE) and "form" in a:
            a = {**a, "form": ohne_entfallene_tagfelder(a["form"])}
        form = a.get("form")
        if isinstance(form, dict) and isinstance(form.get("module"), dict):
            a = {**a, "form": {**form, "module": {k: v for k, v in form["module"].items() if k not in konfig.MODULE_ENTFALLEN}}}
        weg = GEWOLLT_FELDER.get((a["methode"], a["weg"]), {})
        if isinstance(form, dict) and weg.keys() & form.keys():
            a = {**a, "form": {k: v for k, v in form.items() if k not in weg}}
        if (a["methode"], a["weg"]) in GEWOLLT_OHNE_ANHANG:
            a = {**a, "anhang": ""}
        fehler = a.get("wert", {}).get("fehler") if isinstance(a.get("wert"), dict) else None
        if fehler in TEXTE_NEU:
            a = {**a, "wert": {**a["wert"], "fehler": TEXTE_NEU[fehler][0]}}
        ersatz = GEWOLLT_WERT.get((a["methode"], a["weg"]))
        if not ersatz or not isinstance(a.get("wert"), dict):
            return a
        wert = json.loads(json.dumps(a["wert"]))
        wert["jahre"][0].update(ersatz[0])
        wert.update(ersatz[2])
        return {**a, "wert": wert}

    def test_status_und_form_wie_im_bezug(self):
        felder = ("status", "typ", "anhang", "form", "wert")
        paare = [(a, e) for a, e in zip(self.bezug, self.heute) if not entfallen(a["methode"], a["weg"])]
        anders = [f"{self._anfrage(a)}: {k} {a.get(k)!r} -> {e.get(k)!r}"[:400] for a, e in ((self._bezug_gewollt(a), self._ohne_neue(a, e)) for a, e in paare)
                  for k in felder if a.get(k) != (module_aus_als_form(ohne_neue_regeln(e.get(k))) if k == "form" else e.get(k)) and not self._ueber_der_grenze(a, e, k)]
        self.assertEqual(anders, [])

    def test_entfallene_formate_404(self):
        """Jeder gewollt entfallene Weg (entfallen) antwortet heute 404 (ENTFALLEN_METHODE: der Status dort); die Liste trifft wirklich Anfragen des Bezugs."""
        weg = [(a, e) for a, e in zip(self.bezug, self.heute) if entfallen(a["methode"], a["weg"])]
        self.assertGreaterEqual(len(weg), 18)
        self.assertEqual([self._anfrage(a) for a, e in weg if e["status"] != ENTFALLEN_METHODE.get((a["methode"], a["weg"]), 404)], [])

    def test_jeder_alte_weg_lebt(self):
        self.assertEqual([self._anfrage(a) for k, a in self.alt_je.items() if k not in self.heute_je], [], "Anfragen von 1825 fehlen in routen.json")
        tot = [f"{self._anfrage(a)}: 1825 {a['status']}, heute {e['status']}" for a, e in self._paare()
               if a["status"] != 404 and e["status"] in (404, 500) and not entfallen(a["methode"], a["weg"])]
        self.assertEqual(tot, [])

    def test_felder_von_1825_gibt_es_noch(self):
        weg = []
        for a, e in self._paare():
            if "schluessel" in a and e["status"] == a["status"]:
                fehlt = set(a["schluessel"]) - set(e.get("form") or {}) - set(GEWOLLT_FELDER.get((a["methode"], a["weg"]), {}))
                weg += [f"{self._anfrage(a)}: {s}" for s in sorted(fehlt)]
        self.assertEqual(weg, [])

    def test_sync_stand_schluessel(self):
        alt, heute = next((a, e) for a, e in self._paare() if (a["plattform"], a["methode"], a["weg"], a.get("art")) == ("desktop", "GET", "/api/abgleich", None))
        self.assertLessEqual(set(alt["schluessel"]), set(heute["form"]))

    def test_app_wege_gibt_es_noch(self):
        """Jeder Aufruf der Oberfläche von 1825 trifft eine Anfrage der Liste, die heute auf mindestens einer Plattform nicht 404 ergibt."""
        ohne = []
        for methode, muster in lesen("app-wege-1825.json"):
            if entfallen(methode, muster):
                continue
            regel = re.compile("".join(".*?" if teil.startswith("${") else re.escape(teil) for teil in re.split(r"(\$\{[^}]*\})", muster)))
            treffer = [e["status"] for a, e in zip(self.anfragen, self.heute) if a["methode"] == methode and regel.fullmatch(a["weg"])]
            if not treffer or all(s == 404 for s in treffer):
                ohne.append(f"{methode} {muster}: {treffer}")
        self.assertEqual(ohne, [])


# Antwort von GET /api/abschnitte im Bezug, solange sie unter dienst.WERT_GRENZE lag (bis cd37efb~1); seit R4 ist sie größer und routen.json hält nur die Form.
ABSCHNITTE_ALT = [{"id": 1, "von": "2023-06-01", "bis": "2023-06-30", "wochenstunden": 0.0, "art": "elternzeit", "arbeitstage": "Mo,Di,Mi,Do,Fr", "stunden_je_tag": {}},
                  {"id": 2, "von": "2023-07-01", "bis": "2023-12-31", "wochenstunden": 21.0, "art": "elternteilzeit", "arbeitstage": "Mo,Di,Mi", "stunden_je_tag": {}}]


class AbschnitteAltwerte(unittest.TestCase):
    """Fund der Prüfung K2 Welle 1: Die neuen Felder (wochensoll_min, wochensoll, weg) machten die Antwort größer als dienst.WERT_GRENZE,
    seitdem prüfte der Golden Master nur noch Typen. Die alten Felder behalten ihre Werte (Prüfdatensatz wie im Dienst)."""

    def test_alte_felder_unveraendert(self):
        from daten.db import Db
        with regeln_unberuehrt(), tempfile.TemporaryDirectory() as t:
            konfig.zuruecksetzen()
            pruefdaten.befuellen(Db(os.path.join(t, "zeiterfassung.db")))
            with app(t, "server") as (aufruf, _):
                status, antwort = aufruf("GET", "/api/abschnitte")
        self.assertEqual(status, 200)
        self.assertEqual([{k: a[k] for k in ABSCHNITTE_ALT[0]} for a in antwort["abschnitte"]], ABSCHNITTE_ALT)


class Altstand(unittest.TestCase):
    """Die Testdaten enthalten keine Heimnetz-Angaben, auch nicht verschlüsselt, und passen in die Weitergabe."""

    def setUp(self):
        """Die Sperrliste der Weitergabe laden; in der Weitergabe-Kopie selbst fehlt sie."""
        try:
            from werkzeuge.bauen import weitergabe_bauen                               # fehlt in der Weitergabe-Kopie selbst
        except ImportError:
            self.skipTest("nur im Quellprojekt")
        self.wb = weitergabe_bauen

    def test_keine_verbotenen_namen(self):
        texte = []
        for name in sorted(os.listdir(ALTSTAND)):
            pfad = os.path.join(ALTSTAND, name)
            if os.path.isfile(pfad):
                with open(pfad, encoding="utf-8") as f:
                    texte.append((name, f.read()))
            if name.endswith(".zsich.b64"):
                kopf, inhalt = entschluesselt(name[:-4])
                texte.append((name + " (entschlüsselt)", json.dumps(kopf) + inhalt.decode("utf-8", "replace")))
                if kopf["art"] == "sqlite":
                    texte.append((name + " (Tabellen)", self._tabellen(inhalt)))
        self.assertEqual([n for n, t in texte if self.wb.VERBOTEN.search(t)], [])
        with tempfile.TemporaryDirectory() as t:
            kopie = os.path.join(t, "altstand")
            shutil.copytree(ALTSTAND, kopie, ignore=shutil.ignore_patterns("__pycache__"))
            self.assertEqual(self.wb.pruefen(kopie), [])

    @staticmethod
    def _tabellen(inhalt: bytes) -> str:
        """Alle Zeilen aller Tabellen einer SQLite-Datenbank als Text."""
        with tempfile.TemporaryDirectory() as t:
            pfad = os.path.join(t, "alt.db")
            with open(pfad, "wb") as f:
                f.write(inhalt)
            with contextlib.closing(sqlite3.connect(pfad)) as con:
                return "\n".join(repr(z) for (name,) in con.execute("SELECT name FROM sqlite_master WHERE type='table'")
                                 for z in con.execute(f'SELECT * FROM "{name}"'))

    def test_klein(self):
        groesse = sum(os.path.getsize(p) for p in glob.glob(os.path.join(ALTSTAND, "*")) if os.path.isfile(p))
        self.assertLess(groesse, 300 * 1024)


if __name__ == "__main__":
    unittest.main()
