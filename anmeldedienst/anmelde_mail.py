# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""E-Mail des Anmeldedienstes: SMTP-Einstellungen (Passwort nur verschlüsselt), Vorlagen, Versand, Grenzen gegen Missbrauch und die Seiten zu Links aus Mails.

Teil des Anmeldedienstes (Einstieg: anmeldedienst.py); bindet nichts aus app/ ein."""
import contextlib
import email.message
import email.utils
import functools
import importlib.util
import html
import ipaddress
import json
import os
import queue
import re
import secrets
import smtplib
import socket
import ssl
import string
import tempfile
import time
import urllib.parse

import anmelde_grund
import anmelde_sitzungen
import anmelde_personen
from anmelde_grund import (
    BENUTZER_MAX, PASSWORT_REGELN_WERK, SMTP_DATEI, SMTP_SCHLUESSEL_DATEI, ZURUECKSETZEN_DAUER, FELD_ZURUECKSETZEN, WEG_ZURUECKSETZEN, BESTAETIGEN_DAUER,
    erneut_zu_frueh, AUSSTEHEND, FELD_LINK, WEG_BESTAETIGEN, FELD_MAIL_BESTAETIGT, FELD_MAIL_NEU, TEXT_PASSWORT_FALSCH, TEXT_GESPERRT, TEXT_NICHT_GEFUNDEN,
    TEXT_MAIL, TEXT_UNGUELTIG, LOG_MAIL_FEHLER, TEXT_LINK_UNGUELTIG, TEXT_VERGESSEN_GESENDET, TEXT_PASSWORT_GEAENDERT, TEXT_MAIL_BESTAETIGT,
    TEXT_ERNEUT_WARTEN, ZURUECK, VERGESSEN_LINK, VERGESSEN, NICHT_FREI, Eingabefehler, Ungueltig, liste_sperre, _anmeldenamen, anmeldename, person_zum_namen,
    _still, _person, _aendern, _datei_stand, _steuerzeichen
)
from anmelde_sitzungen import (
    neues_passwort, link_neu, link_felder, gueltige_links, person_zum_link, _ausstehende, _ausstehend_fehlversuch, _meldung, _feld_extra, _passwortfelder
)
from anmelde_personen import mail_pruefen, mail_setzen, mail_neu_vormerken, mail_neu_fehlversuch, mail_frei, mail_neu_bestaetigen


# Auf jeder 401 des Dienstes beide mit demselben Wert: die App unterscheidet so Anmeldung und abgemeldetes Gerät; installierte Apps lesen nur den alten
# E-Mail (Entscheidung des Entwicklers 12.12.2026, N15): nur über den SMTP-Server des Admins, nur verschlüsselt, nur Bestätigung und Zurücksetzen
SMTP_ARTEN = {"ssl": 465, "starttls": 587}                     # Verschlüsselung -> Vorgabe-Anschluss; unverschlüsselt gibt es nicht
SMTP_PORTE = frozenset({25, 465, 587, 2525})                   # nur SMTP-Anschlüsse (N8): sonst taugte der Versand zum Abtasten anderer Dienste
SMTP_SCHLUESSEL_BYTES = 32                                     # AES-256
SMTP_PASSWORT_MAX = 256
SMTP_KOPF_FELDER = ("host", "port", "art", "benutzer")         # das Passwort gilt nur zusammen mit diesen Angaben (geprüft beim Entschlüsseln)
AES_DATEI = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app", "daten", "aes.py")   # Repo: ../app, Container: /app
TESTMAIL_ABSTAND = 30.0                                        # Sekunden: höchstens eine Test-Mail je Admin in dieser Zeit
SMTP_HOST_MUSTER = re.compile(r"[A-Za-z0-9.:-]{1,253}")        # Name oder IP, nie Leerraum oder Zeilenumbruch
MAIL_ZEIT = 20                                                 # Sekunden je Schritt mit dem SMTP-Server
ZURUECKSETZEN_LINKS = 2                                        # so viele Links „Passwort vergessen“ gelten zugleich; ein neuer ersetzt keinen gültigen
# SMTP-Vorlagen (N15b): mitgeliefert neben dieser Datei, eigene gleichnamig im Datenordner (ergänzen oder ersetzen per id)
SMTP_VORLAGEN_DATEI = "smtp_vorlagen.json"
SMTP_VORLAGEN_MITGELIEFERT = os.path.join(os.path.dirname(os.path.abspath(__file__)), SMTP_VORLAGEN_DATEI)
VORLAGE_ID_MUSTER = re.compile(r"[a-z0-9_-]{1,40}")
VORLAGE_NAME_MAX, VORLAGE_TEXT_MAX = 80, 300                    # Zeichen für name bzw. benutzer und hinweis (Fremdtext aus der eigenen Datei)
VORLAGE_FELDER = ("id", "name", "host", "port", "verschluesselung", "benutzer", "hinweis", "nutzbar")   # nur diese gehen an die Oberfläche
SMTP_EHLO_NAME = "localhost"                                   # EHLO ohne eigenen Rechnernamen: verrät keine interne Adresse, keine Namensauflösung ohne Zeitlimit
ANLAGEN_JE_ADRESSE = 3                                         # so viele Anlagen mit verschiedenen Angaben warten je Adresse (N4: keine fremde blockiert sie)
AUSSTEHEND_MAX = 2 * anmelde_personen.MAX_PERSONEN                              # so viele warten höchstens zugleich; sie verfallen nach BESTAETIGEN_DAUER, neue verdrängen keine
# A3: Bestätigungsmails beim Neu anlegen für den ganzen Dienst begrenzt, nicht nur je Quelle und Empfänger: sonst schickt, wer viele Adressen
# hat, beliebig viele Mails über das SMTP-Konto des Admins. Mehr neue Personen, als der Dienst aufnimmt, melden sich in einer Stunde nie an.
ANLAGE_MAILS_JE_STUNDE, ANLAGE_MAILS_DAUER = anmelde_personen.MAX_PERSONEN, 3600.0
AUFRAEUMEN_TAKT = 3600.0                                       # so oft räumt die Post abgelaufene Anlagen weg (auch wenn nichts zu senden ist)
LINK_FELD = "t"                                                # Abfrage- und Formularfeld mit dem Token eines Links
IPV6_PRAEFIX = 64                                          # ein IPv6-Anschluss hat meist ein ganzes /64: beliebig viele Adressen
TEXT_MAIL_GESTOERT_AENDERN = "E-Mail-Versand gestört. Bitte später noch einmal versuchen."   # neue Adresse oder Benutzername mit @ bei gestörtem Versand
LOG_SMTP_KAPUTT = "Anmeldedienst: E-Mail-Versand aus: {grund}"
LOG_SMTP_AUS = "Anmeldedienst: E-Mail-Versand ausgeschaltet"
LOG_VORLAGEN = "Anmeldedienst: SMTP-Vorlagen in {datei} nicht gelesen ({grund}), sie fehlen in der Auswahl."
TEXT_VORLAGE = "Vorlage ungültig: {feld}"
LOG_MAIL_AN = "Anmeldedienst: E-Mail-Versand eingerichtet ({art} zu {host}:{port})"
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
TITEL_VERGESSEN = "Passwort vergessen"
TITEL_BESTAETIGEN = "Konto bestätigen"
TEXT_BESTAETIGEN_KONTO = ("Fast fertig: Gib zur Sicherheit das Passwort ein, das du beim Neu anlegen gewählt hast. Dann ist dein Konto aktiv, "
                          "und du bist angemeldet.")
KNOPF_BESTAETIGEN_KONTO = "Konto bestätigen und anmelden"
TEXT_BESTAETIGEN_MAIL = "Gib zur Sicherheit dein Passwort ein. Dann gilt deine neue E-Mail-Adresse."
KNOPF_BESTAETIGEN_MAIL = "E-Mail-Adresse bestätigen"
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


def mail_ziel(person) -> bool:
    """Darf an die Person eine Mail gehen? Nur mit bestätigter Adresse (mail_bestaetigt) und nicht gesperrt."""
    return bool(person and person.get("mail") and person.get(FELD_MAIL_BESTAETIGT) and not person.get("gesperrt"))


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
        anmelde_grund.liste_schreiben(pfad, neu)
    print(LOG_MAIL_AN.format(art=neu["art"], host=neu["host"], port=neu["port"]), flush=True)


def smtp_passwort_entfernen(daten: str) -> None:
    """Entfernt das gespeicherte Passwort aus smtp.json; die übrigen Angaben bleiben. Ohne Einrichtung: nichts zu tun."""
    pfad = os.path.join(daten, SMTP_DATEI)
    with liste_sperre(pfad):
        alt = _smtp_datei_lesen(pfad)
        if isinstance(alt, dict) and "passwort" in alt:
            del alt["passwort"]
            anmelde_grund.liste_schreiben(pfad, alt)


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
        port = teile.port                                  # wirft ValueError bei einem kaputten Anschluss
    except ValueError:
        raise Ungueltig(TEXT_BASIS)
    if (teile.scheme != "https" or not teile.hostname or "@" in teile.netloc or teile.path not in ("", "/") or teile.query or teile.fragment
            or port == 0
            or "\\" in wert or any(z.isspace() for z in wert)):             # „\\“ liest der Browser wie „/“: Link ginge an einen anderen Host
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
        anmelde_grund.melden_gedrosselt(LOG_MAIL_FEHLER.format(fehler=type(e).__name__))
        return False
    return True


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


class MailTeil:
    """Teil von Anmeldedienst: SMTP-Einstellungen, Versand im Hintergrund, Links und ihre Grenzen."""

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

    def anlage_vormerken(self, benutzer: str, anzeige: str, mail: str, geheim: dict, passwort: str, einladung: bool = False) -> None:
        """Post „Neu anlegen“ mit E-Mail-Versand: Die Anlage (Namen, Adresse, fertiger Passwort-Hash) wartet unter AUSSTEHEND auf den Link, sie
        ist keine Person (kein Dienst, nicht anmeldbar). Gehört die Adresse schon einer Person, geschieht nichts. Wartet schon eine Anlage mit
        demselben Benutzernamen und Passwort (_anlage_gleich), bekommt sie frühestens nach ERNEUT_NACH einen neuen Link (der alte gilt nicht mehr).
        Andere Angaben ersetzen keine wartende Anlage (N4), sie warten daneben mit eigenem Link, höchstens ANLAGEN_JE_ADRESSE je Adresse; wer zuerst
        bestätigt, bekommt die Adresse (_ausstehend_einloesen). Der Knopf hinter dem Link verlangt das Passwort der Anlage: So bestätigt niemand ein
        Konto mit fremdem Passwort. Höchstens AUSSTEHEND_MAX warten zugleich und höchstens ANLAGE_MAILS_JE_STUNDE Mails gehen im ganzen Dienst
        hinaus (A3); darüber geschieht nichts (die Antwort ist schon gesendet), wartende Anlagen bleiben bis zum Ablauf.
        einladung: mit eingelöstem Einladungs-Code angelegt (Merker EINGELADEN; nur solche Anlagen gelten im Modus „nur mit Einladung“)."""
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
                    anmelde_grund.melden_gedrosselt(LOG_AUSSTEHEND_VOLL)
                    return None
                eintrag = {"benutzer": benutzer, "anzeigename": anzeige, "mail": mail, "geheim": geheim, "gesendet": 0}
                offen.append(eintrag)
            if erneut_zu_frueh(eintrag["gesendet"], jetzt):
                return None
            if einladung:
                eintrag[anmelde_grund.EINGELADEN] = True
            eintrag.update({"anzeigename": anzeige, FELD_LINK: link_felder(link_hash, BESTAETIGEN_DAUER), "gesendet": jetzt, "fehler": 0})
            self.anlage_mails.append(jetzt)
            return eintrag
        with self.liste_lock:
            eintrag = anmelde_grund._liste_aendern(self.liste, vormerken)
        if eintrag:
            text = MAIL_BESTAETIGEN.substitute(link=self.link(WEG_BESTAETIGEN, token), stunden=BESTAETIGEN_DAUER // 3600)
            self.versenden(mail, BETREFF_BESTAETIGEN, text)

    def _anlage_mail_frei(self, jetzt: float) -> bool:
        """Unter liste_lock: vergisst Bestätigungsmails älter als ANLAGE_MAILS_DAUER -> darf noch eine hinaus (A3)? Sonst steht es im Protokoll."""
        self.anlage_mails = [t for t in self.anlage_mails if 0 <= jetzt - t < ANLAGE_MAILS_DAUER]   # Zukunft: Uhr zurückgestellt
        if len(self.anlage_mails) < ANLAGE_MAILS_JE_STUNDE:
            return True
        anmelde_grund.melden_gedrosselt(LOG_ANLAGE_MAILS_VOLL)
        return False

    def mail_gestoert(self) -> bool:
        """Ist der Versand eingerichtet, aber unbrauchbar (smtp.json kaputt, Schlüssel fehlt oder falsch)? Dann bleibt Neu anlegen zu: ohne Mail
        gäbe es Konten ohne Bestätigung der Adresse. Ohne smtp.json (nie eingerichtet oder ausgeschaltet) nie gestört."""
        einst, fehler = self.smtp_gelesen()
        return einst is None and bool(fehler)

    def auftrag(self, arbeit) -> None:
        """Hängt arbeit (Aufruf ohne Argumente) an die Post im Hintergrund: Suchen, Link schreiben und Versand laufen nach der Antwort, so verrät
        ihre Dauer nichts. Ist die Warteschlange voll, fällt der Auftrag weg (Zeile im Protokoll)."""
        try:
            self.post.put_nowait(arbeit)
        except queue.Full:
            anmelde_grund.melden_gedrosselt(LOG_MAIL_VOLL)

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
            person = _person(anmelde_grund.personen_lesen(self.liste), von)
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
            person = person_zum_namen(anmelde_grund.personen_lesen(self.liste), anmeldename(eingabe))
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


class MailSeiten:
    """Teil von Handler: Passwort vergessen, Zurücksetzen und Bestätigen per Link, Adresse ändern."""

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
            neu = anmelde_sitzungen.passwort_hash(passwort)
        try:
            self.pf.passwort_neu_per_link(token, neu)
        except Ungueltig:
            return self._link_falsch(formular, TITEL_ZURUECKSETZEN)
        if formular:
            return self._seite(200, TITEL_ZURUECKSETZEN, PASSWORT_GEAENDERT)
        self._json(200, {"ok": True})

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
                richtig = anmelde_sitzungen.passwort_pruefen(wer["geheim"], passwort)
            if not richtig:
                self.pf.sperre_link.fehlversuch(self._adresse())
                with self.pf.liste_lock:
                    anmelde_grund._liste_aendern(self.pf.liste, lambda daten: _ausstehend_fehlversuch(daten, token))
            return 0 if richtig else 401
        ok = self._passwort_versuch(wer, wer["kennung"], wer["kennung"], passwort)
        if ok is None:
            return 429
        if not ok:
            with self.pf.liste_lock:
                mail_neu_fehlversuch(self.pf.liste, wer["kennung"])
        return 0 if ok else 401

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
