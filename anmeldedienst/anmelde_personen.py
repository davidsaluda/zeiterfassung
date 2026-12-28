# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Personenliste des Anmeldedienstes: Personen anlegen, ändern und löschen, Übernahme bestehender Ordner, Papierkorb und Umzug.

Teil des Anmeldedienstes (Einstieg: anmeldedienst.py); bindet nichts aus app/ ein."""
import contextlib
import errno
import filecmp
import hmac
import html
import os
import pathlib
import re
import shutil
import sqlite3
import stat
import time
import uuid

import anmelde_grund
import anmelde_sitzungen
from anmelde_grund import (
    PERSONEN_DATEI, PERSONEN_DATEI_ALT, ORDNER_RECHTE, ID_MUSTER, BENUTZER_MAX, BENUTZER_MIN, RUNDEN, SMTP_DATEI, SMTP_SCHLUESSEL_DATEI, FELD_ZURUECKSETZEN,
    BESTAETIGEN_DAUER, erneut_zu_frueh, AUSSTEHEND, FELD_LINK, FELD_MAIL_BESTAETIGT, FELD_MAIL_NEU, MAIL_NEU_FEHLER_MAX, SITZUNGEN_DATEI, TEXT_PASSWORT_FALSCH,
    TEXT_KEIN_ADMIN, TEXT_ID, TEXT_GESPERRT, TEXT_BENUTZER, TEXT_BENUTZER_DOPPELT, TEXT_MAIL, TEXT_MAIL_DOPPELT, TEXT_NAME_DOPPELT, TEXT_LINK_UNGUELTIG,
    TEXT_ERNEUT_WARTEN, TEXT_MAIL_PFLICHT, TEXT_EINLADUNG_FALSCH, ZURUECK, NICHT_FREI, Eingabefehler, Ungueltig, KeinAdmin, EinladungFalsch, personen_datei, liste_sperre, name_pruefen, _vergleichbar,
    _anmeldenamen, person_zum_namen, _person, _aendern, _aktiver_admin, _nicht_letzter_admin, _merker, _anschluss_frei
)
from anmelde_sitzungen import passwort_regeln, passwort_gueltig, neues_passwort, link_felder, person_zum_link, _ausstehend_einloesen, code_felder, neuformular


PROFIL_ORDNER = "profile"                                  # wie konfig.PROFIL_ORDNER der App
PORT_MAX = 65535
ERSTER_PORT = 8101                                         # Anschlüsse der Dienste: 8101, 8102, …
MAX_PERSONEN = 20
TEIL_ENDUNG = ".teil"                                      # halb kopierter Eintrag (anderer Mount); zeigt der Papierkorb nie
SQLITE_KOPF = b"SQLite format 3\x00"                       # erste 16 Bytes jeder SQLite-Datenbank: nur diese prüft der Umzug mit integrity_check
KORB_ZEIT = "%Y-%m-%d_%H%M"                                # Name im Papierkorb: <JJJJ-MM-TT_HHMM>_<id>
KORB_NAME = re.compile(r"(\d{4}-\d{2}-\d{2})_(\d{2})(\d{2})_(?:" + ID_MUSTER.pattern + ")")
ADMIN_ZUSATZ = "!admin"                                    # in ANMELDEDIENST_UEBERNAHME: dieser Eintrag wird Admin
BENUTZER_NAME = re.compile(r"[a-z0-9._-]+")
BENUTZER_MAIL = re.compile(r"[a-z0-9._%+-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)+")
UMZUG_DATEIEN = (SITZUNGEN_DATEI, SMTP_DATEI, SMTP_SCHLUESSEL_DATEI)   # Dateien neben der Liste, die der Umzug mitnimmt (Versand geht danach weiter)
TEXT_NEU_ZU = "Neu anlegen ist gerade abgeschaltet. Bitte bei einer Person melden, die hier verwaltet."
TEXT_KORB = "Diesen Eintrag gibt es im Papierkorb nicht."
TEXT_DATEN_BLEIBEN = "Daten bleiben in {ordner}"
TEXT_ZU_VIELE_ANLAGEN = "Von hier wurden gerade zu viele Personen angelegt. Bitte später noch einmal versuchen."
# Neu anlegen ist ohne Anmeldung offen: dort nie sagen, dass ein Name vergeben ist (Benutzernamen können E-Mail-Adressen sein)
TEXT_BENUTZER_OHNE_AT = "Bitte einen Benutzernamen ohne @ wählen. Deine E-Mail-Adresse gehört in das Feld E-Mail."   # Neu anlegen mit Versand
TEXT_VOLL = "Es sind schon {anzahl} Personen angelegt, mehr geht nicht."
TEXT_NEU_GESENDET = ("Fast geschafft: Wir haben eine Mail an {mail} geschickt, falls die Adresse noch nicht verwendet wird. Bitte den Link darin "
                     f"innerhalb von {BESTAETIGEN_DAUER // 3600} Stunden öffnen; erst dann ist dein Konto aktiv. Bitte auch im Spam-Ordner nachsehen.")
TEXT_UEBERNAHME = "Erwartet: benutzer=ordner[@anschluss], Ordner absolut, ohne .., unter {wurzeln}."
# Der Code selbst steht nie im Protokoll des Dienstes (Docker-Log, lange lesbar): nur der Befehl, der ihn auf seiner eigenen Konsole zeigt
TEXT_UEBERNOMMEN = "Anmeldedienst: „{benutzer}“ übernommen."            # den Befehl einmal-code nennt danach codes_nachtragen, einmal je Person
TEXT_UEBERNAHME_GELOESCHT = ("Anmeldedienst: Übernahme „{eintrag}“ übersprungen: Der Ordner gehörte einer gelöschten Person. "
                             "Wieder freigeben: anmeldedienst.py uebernahme-freigeben {ordner}")
TEXT_NICHT_GELOESCHT = "Dieser Ordner gehört zu keiner gelöschten Person."
TEXT_UMZUG_FERTIG = "Umzug fertig: {liste} ist da. Nichts mehr zu tun."
TEXT_UMZUG_PROBE = "Probe: Es wird nichts geändert. Ohne --probe würde der Umzug:"
TEXT_UMZUG_PERSON = "{benutzer} ({kennung}): {alt} -> {neu} kopieren ({dateien} Dateien, {bytes} Bytes), alter Ordner bleibt"
TEXT_UMZUG_LISTE = "Personenliste mit den neuen Ordnern schreiben: {liste} (die alte bleibt liegen)"
TEXT_UMZUG_ZIEL = f"Der neue Datenordner muss ein anderer sein als der jetzige (neben {PERSONEN_DATEI_ALT} darf keine {PERSONEN_DATEI} liegen)."
TEXT_UMZUG_LAEUFT = "Der Anmeldedienst läuft noch (Anschluss {ports} belegt). Erst den Container stoppen."
TEXT_UMZUG_ID = "Eine ID in der Personenliste hat nicht die Form einer ID. Kein Umzug."
TEXT_UMZUG_ORDNER = "Datenordner {ordner} fehlt, ist ein Verweis oder liegt im Ziel. Kein Umzug."
TEXT_UMZUG_DA = "{ordner} gibt es schon. Kein Umzug; bitte nachsehen, was dort liegt."
TEXT_UMZUG_VERWEIS = "{pfad} ist ein Verweis oder keine normale Datei. Kein Umzug."
TEXT_UMZUG_KOPIE = "Die Kopie von {ordner} weicht ab oder die Datenbank ist beschädigt. Kein Umzug, nichts geändert."
TEXT_UMZUG_GEAENDERT = "Die Personenliste hat sich während des Kopierens geändert. Kein Umzug, nichts geändert."
TEXT_UMZUG_PLATZ = "Zu wenig Platz: Der Umzug braucht {noetig} Bytes, frei sind {frei}. Kein Umzug."
TEXT_UMZUG_JOURNAL = ("{pfad} ist der Rest eines Absturzes. Erst die App einmal mit der alten Einstellung starten und wieder stoppen, "
                      "dann umziehen. Kein Umzug.")
UMZUG_RESERVE = 256 * 1024 * 1024                              # Bytes, die nach dem Kopieren frei bleiben müssen (andere Container schreiben weiter)
JOURNAL_ENDUNGEN = ("-journal", "-wal")                        # SQLite-Reste: die nur lesend geöffnete Kopie kann sie nicht zurückspielen
# „Neu anlegen nur mit Einladung“ (Sicherheit Punkt 14, Entscheidung der Leitung). Der Schalter steht neben neu_anlegen_offen = False:
# Eine ältere Fassung, die ihn nicht kennt, sieht „zu“ und legt nie jemanden ohne Code an.
NEU_EINLADUNG = "neu_anlegen_einladung"
EINLADUNGEN = "einladungen"                                # offene Codes in der Liste: [{"hash": sha256, "bis": Sekunden seit 1970}], nie der Code
EINLADUNG_DAUER = 7 * 24 * 3600
EINLADUNGEN_MAX = 50                                       # mehr offene Codes braucht niemand; darüber fällt der älteste weg
NEU_ZU = f"""<p>{TEXT_NEU_ZU}</p>
<p><a href="/anmelden">Zurück zur Anmeldung</a></p>"""


def benutzer_pruefen(benutzer) -> str:
    """Der Anmeldename klein geschrieben: 3 bis 80 Zeichen, a-z 0-9 . _ - oder eine E-Mail-Adresse, aber nie in der Form einer ID
    (sonst träfe admin-setzen oder die Geräte-Anmeldung mit dieser ID die falsche Person). Sonst Ungueltig."""
    benutzer = benutzer.strip().lower() if isinstance(benutzer, str) else ""
    if (not BENUTZER_MIN <= len(benutzer) <= BENUTZER_MAX or not (BENUTZER_NAME.fullmatch(benutzer) or BENUTZER_MAIL.fullmatch(benutzer))
            or ID_MUSTER.fullmatch(benutzer)):
        raise Ungueltig(TEXT_BENUTZER)
    return benutzer


def _name_frei(personen: list, name: str, ausser: str = "") -> None:
    """Anzeigenamen stehen in der Verwaltung und beim Abmelden: keiner darf doppelt vorkommen (auch nicht in anderer Schreibweise). ausser: ID der Person selbst."""
    if any(_vergleichbar(p["anzeigename"]) == _vergleichbar(name) and p["kennung"] != ausser for p in personen):
        raise Ungueltig(TEXT_NAME_DOPPELT)


def mail_pruefen(mail) -> str:
    """Freiwillige E-Mail-Adresse zum Anmelden, vergleichbar gemacht (_vergleichbar: klein, Vollbreite und andere Unicode-Varianten wie ASCII).
    Leer: keine Adresse. Sonst Form BENUTZER_MAIL, höchstens BENUTZER_MAX Zeichen, nie in Form einer ID. Kein Text oder Regelverstoß: Ungueltig."""
    if not isinstance(mail, str):
        raise Ungueltig(TEXT_MAIL)
    mail = _vergleichbar(mail.strip())
    if mail and (len(mail) > BENUTZER_MAX or not BENUTZER_MAIL.fullmatch(mail) or ID_MUSTER.fullmatch(mail)):
        raise Ungueltig(TEXT_MAIL)
    return mail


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


def _gueltige_einladungen(liste: dict) -> list:
    """Die noch nicht abgelaufenen Einladungen der Liste (abgelaufene fallen beim nächsten Schreiben weg)."""
    jetzt = time.time()
    return [e for e in liste.get(EINLADUNGEN, []) if isinstance(e, dict) and isinstance(e.get("bis"), (int, float)) and e["bis"] > jetzt]


def _einladung_zum_code(einladungen: list, code):
    """Die Einladung, deren Hash zum Code passt (zeitkonstant verglichen), sonst None (auch ohne Code oder bei einem anderen Typ)."""
    if not isinstance(code, str) or not code.strip():
        return None
    gesucht = anmelde_sitzungen.schluessel_hash(code.strip())
    return next((e for e in einladungen if hmac.compare_digest(str(e.get("hash", "")), gesucht)), None)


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
        passwort_gueltig(passwort, passwort_regeln(anmelde_grund.liste_lesen(pfad)))
    geheim = ({"passwort_offen": True} if passwort is None else dict(passwort) if isinstance(passwort, dict)
              else anmelde_sitzungen.passwort_hash(passwort, runden))       # rechnen vor der Sperre: sie hält nur kurz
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
    return anmelde_grund._liste_aendern(pfad, anlegen)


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
            daten = anmelde_grund.liste_lesen(pfad)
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
    return anmelde_grund._liste_aendern(pfad, loeschen)


def uebernahme_freigeben(pfad: str, ordner: str) -> None:
    """Notausgang: nimmt einen Ordner aus „geloescht_ordner“, damit ANMELDEDIENST_UEBERNAHME ihn wieder anlegt. Ungueltig, wenn er dort nicht steht."""
    ordner = os.path.normpath(ordner)

    def freigeben(daten):
        """Unter der Sperrdatei: Ordner aus „geloescht_ordner“ nehmen; Ungueltig, wenn er dort nicht steht."""
        if ordner not in daten["geloescht_ordner"]:
            raise Ungueltig(TEXT_NICHT_GELOESCHT)
        daten["geloescht_ordner"].remove(ordner)
    anmelde_grund._liste_aendern(pfad, freigeben)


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
        if erneut_zu_frueh((person.get(FELD_MAIL_NEU) or {}).get("gesendet", 0), time.time()):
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
        neue_mail(anmelde_grund.personen_lesen(pfad), mail, ausser=kennung)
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
    return anmelde_grund._liste_aendern(pfad, aendern)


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
    return anmelde_grund._liste_aendern(pfad, setzen)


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
        """Setzt oder hebt die Sperre auf; beim Sperren nie den letzten Admin, ohne alte Geräte-Schlüssel und ohne offene Links."""
        if gesperrt:
            _nicht_letzter_admin(personen, kennung)
            person.pop("geraete", None)                         # wie Sitzungen: nach dem Entsperren gilt kein alter Geräte-Schlüssel wieder
            person.pop(FELD_ZURUECKSETZEN, None)                # ebenso offene Links (Passwort vergessen, neue Adresse)
            person.pop(FELD_MAIL_NEU, None)
        _merker(person, "gesperrt", gesperrt)
    return _aendern(pfad, kennung, aendern)


class PersonenTeil:
    """Teil von Anmeldedienst: Personen anlegen, ändern, sperren und löschen, Papierkorb."""

    def _admin_pruefen(self, von) -> None:
        """Unter liste_lock auf frisch gelesener Liste: Ist der Ausführende (ID) noch Admin und nicht gesperrt? Sonst KeinAdmin.
        So gilt ein Entzug des Rechts auch für Anfragen, deren Körper schon unterwegs war. von None: kein Admin-Weg (Selbst-Löschen), keine Prüfung."""
        if von is not None and not _aktiver_admin(next((p for p in anmelde_grund.personen_lesen(self.liste) if p["kennung"] == von), None)):
            raise KeinAdmin(TEXT_KEIN_ADMIN)

    def _neue_person(self, benutzer: str, passwort, daten_holen, anzeige: str = "", von=None, einmal_hash: str = None, mail: str = "",
                     bestaetigt: bool = False) -> dict:
        """Neue Person mit neuer ID und Datenordner <personen_ordner>/<id> (nie woanders): Eintrag, dann daten_holen(ordner), dann Dienst starten.
        Scheitert daten_holen (OSError, Ungueltig), fällt der Eintrag wieder weg. von: ID des ausführenden Admins (siehe _admin_pruefen). einmal_hash: siehe person_anlegen.
        -> die Person; Ungueltig bei Regelverstoß."""
        with self.liste_lock:
            self._admin_pruefen(von)
            liste = anmelde_grund.liste_lesen(self.liste)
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

    def _anlage_gleich(self, benutzer: str, mail: str, passwort: str):
        """Wartet zu mail eine Anlage mit demselben Benutzernamen und Passwort? -> ihr Passwort-Hash, sonst None. Läuft in der Post vor der
        Sperrdatei (der Hash kostet Zeit, die Antwort ist schon gesendet); vormerken sucht unter der Sperre die Anlage mit diesem Hash."""
        for anlage in self.liste_gelesen().get(AUSSTEHEND, []):
            if anlage.get("mail") == mail and anlage.get("benutzer") == benutzer:
                with self.rechnen:
                    if anmelde_sitzungen.passwort_pruefen(anlage["geheim"], passwort):
                        return anlage["geheim"]
        return None

    def konto_bestaetigen(self, token: str, geheim: dict) -> dict:
        """Knopf hinter dem Bestätigungslink, nach geprüftem Passwort: Die wartende Anlage zum Link wird eine Person (bestätigte Adresse, Passwort
        aus der Anlage, Dienst startet). geheim: der Hash, gegen den das Passwort geprüft wurde (wurde die Anlage inzwischen ersetzt, gilt der Link
        nicht). -> die Person; Ungueltig(TEXT_LINK_UNGUELTIG), wenn der Link nicht (mehr) gilt, Ungueltig(TEXT_NEU_ZU), wenn „Neu anlegen“
        inzwischen zu ist (oder nur mit Einladung und die Anlage hatte keinen Code), sonst Ungueltig wie beim Anlegen (Name vergeben, voll)."""
        anlage = person_zum_link(self.liste_gelesen().get(AUSSTEHEND, []), FELD_LINK, token)
        if anlage is None:                                       # falsche Links schreiben die Liste nicht
            raise Ungueltig(TEXT_LINK_UNGUELTIG)
        # mit Einladung nur Anlagen, die ihren Code schon beim Formular eingelöst haben (keine aus der Zeit, als Neu anlegen offen war)
        if not self.neu_offen() and not (self.neu_einladung() and anlage.get(anmelde_grund.EINGELADEN)):
            raise Ungueltig(TEXT_NEU_ZU)
        with self.liste_lock:
            eintrag = anmelde_grund._liste_aendern(self.liste, lambda daten: _ausstehend_einloesen(daten, token))
        if eintrag is None or eintrag["geheim"] != geheim:
            raise Ungueltig(TEXT_LINK_UNGUELTIG)
        return self.person_neu(eintrag["benutzer"], eintrag["anzeigename"], eintrag["geheim"], mail=eintrag["mail"], bestaetigt=True)

    def neu_offen(self) -> bool:
        """Darf man sich gerade selbst anlegen? Ohne Personen immer (sonst käme niemand hinein), danach nach dem Schalter der Admins.
        Nie gesetzt (Listen von vor dem 21.11.2026): offen wie bisher; neue Einrichtungen setzen ihn mit der ersten Person auf zu (person_anlegen)."""
        liste = self.liste_gelesen()
        return not liste["personen"] or (liste.get("neu_anlegen_offen", True) and not self.mail_gestoert())

    def neu_einladung(self) -> bool:
        """Gilt „Neu anlegen nur mit Einladung“? Nur mit Personen (die erste legt sich ohne Code an), nur wenn Neu anlegen nicht offen ist
        und der Versand nicht gestört (wie neu_offen)."""
        liste = self.liste_gelesen()
        return bool(liste["personen"]) and liste.get(NEU_EINLADUNG) is True and not self.neu_offen() and not self.mail_gestoert()

    def neu_schalten(self, offen: bool, von=None, einladung: bool = False) -> None:
        """Schalter „Neu anlegen“ der Admins: offen für alle, sonst zu oder (einladung) nur mit Einladungs-Code."""
        with self.liste_lock:
            self._admin_pruefen(von)
            anmelde_grund._liste_aendern(self.liste, lambda liste: liste.update({"neu_anlegen_offen": offen, NEU_EINLADUNG: einladung and not offen}))

    def einladung_neu(self, von=None) -> tuple:
        """Neuer Einladungs-Code (zufällig wie ein Einmal-Code, EINLADUNG_DAUER gültig, einmalig); in die Liste kommt nur sein Hash.
        Höchstens EINLADUNGEN_MAX offene, darüber fällt der älteste weg. -> (Code für den Admin, Ablauf in Sekunden seit 1970)."""
        code, einladung_hash = anmelde_sitzungen.einmal_code()
        bis = int(time.time()) + EINLADUNG_DAUER

        def eintragen(liste):
            """Unter der Sperrdatei: abgelaufene wegräumen, den neuen Hash anhängen."""
            liste[EINLADUNGEN] = [*_gueltige_einladungen(liste), {"hash": einladung_hash, "bis": bis}][-EINLADUNGEN_MAX:]
        with self.liste_lock:
            self._admin_pruefen(von)
            anmelde_grund._liste_aendern(self.liste, eintragen)
        return code, bis

    def einladungen_offen(self) -> int:
        """Anzahl der gültigen, noch nicht benutzten Einladungs-Codes (für die Verwaltung, nie die Hashes)."""
        return len(_gueltige_einladungen(self.liste_gelesen()))

    def einladung_pruefen(self, code) -> None:
        """Gilt der Einladungs-Code (nur lesen, billig: läuft vor dem Passwort-Hash)? Sonst EinladungFalsch."""
        if _einladung_zum_code(_gueltige_einladungen(self.liste_gelesen()), code) is None:
            raise EinladungFalsch(TEXT_EINLADUNG_FALSCH)

    def einladung_einloesen(self, code) -> None:
        """Verbraucht den Einladungs-Code unter der Sperrdatei (danach gilt er nie wieder). EinladungFalsch, wenn er inzwischen nicht mehr gilt."""
        def einloesen(liste):
            """Unter der Sperrdatei: die passende gültige Einladung entfernen."""
            offen = _gueltige_einladungen(liste)
            treffer = _einladung_zum_code(offen, code)
            if treffer is None:
                raise EinladungFalsch(TEXT_EINLADUNG_FALSCH)
            offen.remove(treffer)
            liste[EINLADUNGEN] = offen
        with self.liste_lock:
            anmelde_grund._liste_aendern(self.liste, einloesen)

    def loeschen(self, kennung: str, von=None) -> str:
        """Löscht eine Person: Dienst und Sitzungen enden, die ID kommt nach „geloescht“, nie den letzten Admin (LetzterAdmin).
        Ein Datenordner unter ANMELDEDIENST_PERSONEN wandert in den Papierkorb (<JJJJ-MM-TT_HHMM>_<id>); übernommene Ordner bleiben, wo sie sind.
        Erst die Daten verschieben, dann den Eintrag entfernen: Scheitert das Beenden der Sitzungen oder das Verschieben (OSError), bleibt die Person
        und ihr Dienst startet wieder.
        -> Hinweis für die Antwort (nur der Ordnername, nie ein Pfad) oder leer."""
        with self.liste_lock:
            self._admin_pruefen(von)
            personen = anmelde_grund.personen_lesen(self.liste)
            person = _person(personen, kennung)
            _nicht_letzter_admin(personen, kennung)
            try:
                self.dienst_stoppen(kennung)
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
        code, einmal_hash = anmelde_sitzungen.einmal_code()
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
            return anmelde_grund.liste_lesen(self.liste)
        stand = (st.st_ino, st.st_mtime_ns, st.st_size)
        with self.liste_merker_lock:
            if self.liste_merker[0] != stand:                    # nach stat gelesen: höchstens neuer als der Stand, dann liest der nächste Aufruf erneut
                self.liste_merker = (stand, anmelde_grund.liste_lesen(self.liste))
            return self.liste_merker[1]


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


class PersonenSeiten:
    """Teil von Handler: Neu anlegen, Name und Benutzer ändern, Konto selbst löschen."""

    def _neuseite(self, person) -> None:
        """Formular „Neu anlegen“; angemeldet geht es gleich zur App."""
        if person:
            return self._umleiten("/")
        einladung = self.pf.neu_einladung()
        if not einladung and not self.pf.neu_offen():
            return self._seite(200, "Neu anlegen", NEU_ZU)
        self._seite(200, "Neu anlegen", neuformular(erste=not anmelde_grund.personen_lesen(self.pf.liste), pflicht=bool(self.pf.smtp), regeln=self.pf.passwort_regeln(),
                                                    einladung=einladung))

    def _neu(self, _person) -> None:
        """Neue Person von der Anmeldeseite (frei für alle, die sie erreichen): Herkunft, Ratenbegrenzung je Adresse, Regeln wie beim Befehl.
        Danach läuft ihr Dienst und sie ist angemeldet. Fehler: Formular mit Meldung (Eingaben außer Passwort bleiben) bzw. JSON {"fehler": …}.
        Mit E-Mail-Versand ist die Adresse Pflicht und die Anlage wartet auf den Link (anlage_vormerken in der Post, 200 bzw. JSON 202): Ob die
        Adresse frei ist, prüft erst die Post, die Antwort ist für jede Adresse gleich.
        Nur mit Einladung: Der Code wird zuerst geprüft (falsch 403 und Fehlversuch, vor jeder Namensprüfung) und erst nach allen Prüfungen
        eingelöst, auch mit Versand schon beim Formular (ein Code, eine Anlage)."""
        self._herkunft_pruefen()
        formular, d = not self._ist_json(), self._felder()
        benutzer, anzeige, mail = d.get("benutzer", ""), d.get("anzeige", ""), d.get("mail", "")
        with self.pf.anlage_lock:                                # prüfen, anlegen und zählen in einem Schritt: gleichzeitige Anfragen überholen die Grenze nicht
            einladung = self.pf.neu_einladung()
            if not einladung and not self.pf.neu_offen():
                return self._antwort_fuer(formular, 403, TEXT_NEU_ZU, "Neu anlegen", NEU_ZU)
            if gesperrt := self._anlage_gesperrt():
                return self._antwort_fuer(formular, 429, gesperrt, "Neu anlegen", neuformular(gesperrt, benutzer, anzeige, mail=mail, pflicht=bool(self.pf.smtp), regeln=self.pf.passwort_regeln(),
                                                                                            einladung=einladung))
            try:
                if einladung:
                    self.pf.einladung_pruefen(d.get("einladung"))
                passwort = neues_passwort(d.get("passwort", ""), d.get("passwort2", ""), self.pf.passwort_regeln())
                if self.pf.smtp and isinstance(benutzer, str) and "@" in benutzer:
                    raise Ungueltig(TEXT_BENUTZER_OHNE_AT)        # sonst verriete „nicht frei“, ob eine Person diese Adresse hat
                personen = self.pf.liste_gelesen()["personen"]
                namen = neue_namen(personen, benutzer, anzeige)  # billig vor dem Hash; person_anlegen prüft unter der Sperre erneut
                if self.pf.smtp:
                    adresse = mail_pflicht(mail)
                    if einladung:
                        self.pf.einladung_einloesen(d.get("einladung"))
                    return self._neu_vormerken(formular, namen, adresse, passwort, einladung)
                neue_mail(personen, mail)
                if len(personen) >= MAX_PERSONEN:                 # vor dem Einlösen: eine volle Liste verbraucht keinen Code
                    raise Ungueltig(TEXT_VOLL.format(anzahl=MAX_PERSONEN))
                if einladung:
                    self.pf.einladung_einloesen(d.get("einladung"))
                with self.pf.rechnen:                            # nur der Passwort-Hash, das Warten auf den Dienst danach
                    person = self.pf.person_neu(benutzer, anzeige, passwort, mail=mail)
            except Ungueltig as e:
                self.pf.sperre_neu_fehler.fehlversuch(self._adresse())   # jede Fehlanfrage zählt: sonst ließen sich vergebene Namen unbegrenzt raten
                text = NICHT_FREI.get(str(e), str(e))
                return self._antwort_fuer(formular, 403 if isinstance(e, EinladungFalsch) else 400, text, "Neu anlegen",
                                          neuformular(text, benutzer, anzeige, mail=mail, pflicht=bool(self.pf.smtp), regeln=self.pf.passwort_regeln(), einladung=einladung))
            self.pf.sperre_anlage.fehlversuch(self._adresse())    # zählt Anlagen (Massenanlage); Fehler zählt sperre_neu_fehler
        self.pf.bereit(person)
        self._einloggen(person, formular)

    def _neu_vormerken(self, formular: bool, namen: tuple, mail: str, passwort: str, einladung: bool = False) -> None:
        """Läuft in _neu unter anlage_lock: Passwort-Hash rechnen (auch bei vergebener Adresse, gleiche Laufzeit), als Anlage zählen, die Post vormerken lassen
        und antworten, dass eine Mail unterwegs ist, falls die Adresse frei ist. einladung: Code eingelöst (Merker der Anlage)."""
        with self.pf.rechnen:
            geheim = anmelde_sitzungen.passwort_hash(passwort)
        self.pf.sperre_anlage.fehlversuch(self._adresse())
        self.pf.auftrag(lambda: self.pf.anlage_vormerken(*namen, mail, geheim, passwort, einladung))
        text = TEXT_NEU_GESENDET.format(mail=mail)
        if formular:
            return self._seite(200, "Neu anlegen", f'<p role="status">{html.escape(text)}</p>\n' + ZURUECK)
        self._json(202, {"ok": True, "hinweis": text})

    def _anlage_gesperrt(self) -> str:
        """Ist Neu anlegen für diese Adresse gesperrt? -> Meldung (zu viele Anlagen bzw. zu viele Fehlanfragen) oder leer."""
        if self.pf.sperre_anlage.gesperrt(self._adresse()):
            return TEXT_ZU_VIELE_ANLAGEN
        return TEXT_GESPERRT if self.pf.sperre_neu_fehler.gesperrt(self._adresse()) else ""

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
    liste = anmelde_grund.liste_lesen(quelle)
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
            if anmelde_grund.liste_lesen(quelle) != liste:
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
            anmelde_grund.liste_schreiben(neue_liste, liste)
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
