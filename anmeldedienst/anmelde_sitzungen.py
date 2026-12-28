# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Anmeldung des Anmeldedienstes: Passwörter, Einmal-Codes, Links, Geräte-Schlüssel, Sitzungen, Sperren nach Fehlversuchen und die Anmeldeseiten.

Teil des Anmeldedienstes (Einstieg: anmeldedienst.py); bindet nichts aus app/ ein."""
import hashlib
import hmac
import html
import json
import re
import secrets
import string
import threading
import time
import unicodedata
import uuid

import anmelde_grund
from anmelde_grund import (
    ID_MUSTER, BENUTZER_MAX, BENUTZER_MIN, PASSWORT_REGELN_WERK, RUNDEN, CODE_FELD, FELD_ZURUECKSETZEN, AUSSTEHEND, FELD_LINK, MAIL_NEU_FEHLER_MAX,
    ZEIT_FORMAT, TEXT_KEINE_PERSON, TEXT_ERSTE_PERSON, TEXT_KEIN_ADMIN, TEXT_ID, TEXT_GESPERRT, TEXT_KEINE_SITZUNG, TEXT_BENUTZER, TEXT_MAIL,
    TEXT_MAIL_NICHT_FREI, TEXT_NAME_DOPPELT, TEXT_NAME_LAENGE, TEXT_NAME_ZEICHEN, TEXT_PASSWORT_UNGLEICH, TEXT_JSON, TEXT_UNGUELTIG, TEXT_LINK_UNGUELTIG,
    TEXT_MAIL_PFLICHT, TEXT_EINLADUNG_FALSCH, ZURUECK, VERGESSEN_LINK, VERGESSEN, Eingabefehler, Ungueltig, CodeFalsch, PasswortGeaendert, name_pruefen, _anmeldenamen, anmeldename,
    person_zum_namen, _person, _aendern, _aktiver_admin, zeit_text
)


PASSWORT_LAENGE_MAX = 128                                  # höchste einstellbare Mindestlänge
PASSWORT_REGELN = "passwort_regeln"                        # Schlüssel in der Personenliste
PASSWORT_ZEICHENARTEN = {"gross": str.isupper, "klein": str.islower, "zahl": str.isdigit, "sonder": lambda z: not z.isalnum()}
SALZ_BYTES = 16
SITZUNG_COOKIE = "ho_sitzung"
# unter HTTPS: ein Cookie mit __Host- setzt nur dieser Host selbst (Secure, ohne Domain), kein Nachbar-Host im selben Namensraum (Cookie-Tossing)
SITZUNG_COOKIE_SICHER = "__Host-" + SITZUNG_COOKIE
# Vorsatz der unter HTTPS ausgestellten Sitzungen (Punkt: nie in token_urlsafe). Sie gelten nie unter dem alten Namen; ältere ohne Vorsatz
# gelten dort bis zu ihrem Ablauf weiter (Alt-Vertrag: installierte Apps und offene Seiten bleiben angemeldet).
SITZUNG_VORSATZ = "h."
PERSON_COOKIE = "ho_person"                                # nur die ID, kein Geheimnis: die App erkennt daran einen Wechsel der Person
BEKANNT_COOKIE = "ho_bekannt"                              # Marke „bekannter Browser“: öffnet nur die Sperre über alle Adressen (sperre_gesamt)
BEKANNT_MARKE_DAUER = 90 * 24 * 3600                       # Inhaber-Token ohne Widerruf: nicht länger als eine Sitzung mit Verlängerung (SITZUNG_HOECHSTENS)
BEKANNT_MARKE = re.compile(r"([0-9]{1,12})\.([0-9a-f]{64})")
CODE_BYTES = 12                                            # secrets.token_urlsafe: 16 Zeichen
LINK_BYTES = 32                                                # secrets.token_urlsafe(32): 43 Zeichen, Form wie GERAET_SCHLUESSEL
SITZUNG_DAUER = 30 * 24 * 3600
SITZUNGEN_JE_PERSON = 20                                   # mehr Geräte hat niemand; die älteste Sitzung der Person fällt weg
SITZUNG_SCHLUESSEL = re.compile(r"[0-9a-f]{64}")           # sha256-hex eines Cookie-Werts
VERLAENGERN_NACH = 24 * 3600                               # gleitende Verlängerung höchstens einmal am Tag (so oft wird die Datei geschrieben)
SITZUNG_HOECHSTENS = 90 * 24 * 3600                        # auch mit Verlängerung nie länger als so lange nach der Anmeldung
GERAETE_MAX = 10                                           # Geräte-Schlüssel je Person; das älteste fällt weg
GERAET_NAME_MAX = 60
GERAET_ID = re.compile(r"[0-9a-f]{32}")
GERAET_SCHLUESSEL = re.compile(r"[A-Za-z0-9_-]{43}")       # secrets.token_urlsafe(32)
# Liste „Angemeldete Geräte“ (Z5, 14.12.2026): je Eintrag eine zufällige Kennung (secrets.token_hex, Form wie GERAET_ID), nie Hash oder Wert des Cookies
GERAET_ZULETZT_TAKT = 3600                                 # „zuletzt aktiv“ eines Geräts höchstens so oft in die Liste schreiben (sonst je Sync)
SITZUNG_ANGABEN = ("id", "art", "zuletzt")                 # Zusatzfelder je Sitzung in sitzungen.json; ältere Dateien haben sie nicht
# Art grob aus dem User-Agent, genau wie sync.UA_BROWSER und UA_SYSTEM der App (der Dienst läuft eigenständig, ein Test prüft die Gleichheit).
# Gespeichert wird nur der Name aus diesen Listen, nie der User-Agent und nie die Adresse (Datenschutz, kein Fingerprinting).
UA_BROWSER = (("Edg/", "Edge"), ("EdgA/", "Edge"), ("EdgiOS/", "Edge"), ("OPR/", "Opera"), ("Firefox/", "Firefox"), ("FxiOS", "Firefox"), ("CriOS", "Chrome"), ("Chrome/", "Chrome"), ("Safari/", "Safari"))
UA_SYSTEM = (("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android"), ("Windows", "Windows"), ("CrOS", "ChromeOS"), ("Macintosh", "Mac"), ("Linux", "Linux"))
ART_BROWSER = "Browser"
ART_APP = {"android": "Android-App", "desktop": "Windows-App"}   # Feld „fassung“ der Geräte-Anmeldung (konfig.plattform der App)
ART_APP_SONST = "App"                                      # ältere Apps schicken keine Fassung
NAME_VORSATZ = "?"                                         # Vorsatz der Sperre über alle Adressen je eingegebenem Namen (nie gleich einer ID)
HASH_LAENGE = 64                                           # Zeichen von schluessel_hash (sha256 hex), Anfang des Sperrschlüssels je Name
BEKANNT_DAUER = 30 * 24 * 3600.0                           # so lange gilt eine Adresse nach einer Anmeldung der Person als bekannt
BEKANNT_MAX = 10000
# Anmelden und Geräte-Anmeldung: immer derselbe Text, ob es den Namen gibt, die Person gesperrt oder das Passwort falsch ist (keine Aufzählung)
TEXT_FALSCH = "Benutzername/E-Mail oder Passwort falsch."
TEXT_FESTLEGEN = "Für diese Person ist noch kein Passwort festgelegt. Bitte auf der Anmeldeseite festlegen."
TEXT_BENUTZER_MIT_VERSAND = (f"Der Benutzername braucht {BENUTZER_MIN} bis {BENUTZER_MAX} Zeichen: nur a\u2060–\u2060z, 0\u2060–\u20609, Punkt, Unterstrich "
                             "und Bindestrich. Deine E-Mail-Adresse kommt in das eigene Feld.")   # Neu anlegen mit Versand: kein @ (TEXT_BENUTZER_OHNE_AT)
LABEL_BENUTZER, LABEL_BENUTZER_MIT_VERSAND = "Benutzername oder E-Mail", "Benutzername"
TEXT_PASSWORT_REGELN = "Mindestens {min} Zeichen{mit}."
TEXT_PASSWORT_MIT = ", mit {arten}"
TEXT_PASSWORT_ARTEN = {"gross": "Großbuchstaben", "klein": "Kleinbuchstaben", "zahl": "Zahl", "sonder": "Sonderzeichen"}
TEXT_GROSS_UND_KLEIN = "Groß- und Kleinbuchstaben"
TEXT_PASSWORT_LAENGE = f"Die Mindestlänge braucht eine ganze Zahl von 1 bis {PASSWORT_LAENGE_MAX}."
TEXT_CODE_HINWEIS = "Noch kein Passwort? Dann hier den Einmal-Code eingeben. Den bekommst du von einer Person, die hier verwaltet."
TEXT_CODE_NACHGETRAGEN = ("Anmeldedienst: „{benutzer}“ hat noch kein Passwort. Einmal-Code zum ersten Festlegen des Passworts: "
                          "docker exec <Container> python /anmeldedienst/anmeldedienst.py einmal-code {kennung}")
TEXT_HAT_PASSWORT = "Diese Person hat schon ein Passwort. Ein neues setzt der Befehl passwort-setzen oder ein Admin mit „Passwort zurücksetzen“."
TEXT_PERSON_GESPERRT = "Diese Person ist gesperrt. Bitte bei einer Person melden, die hier verwaltet."
TEXT_GERAET_NAME = f"Der Gerätename braucht 1 bis {GERAET_NAME_MAX} Zeichen, ohne Steuerzeichen und ohne < > & \" '"
TEXT_GERAET_UNBEKANNT = "Dieses Gerät gibt es nicht."
TEXT_SITZUNG_UNBEKANNT = "Diese Anmeldung gibt es nicht mehr."
LOG_GERAET_ZULETZT = "Anmeldedienst: „zuletzt aktiv“ eines Geräts nicht geschrieben ({fehler})"
LOG_SPERREN_NICHT_GESCHRIEBEN = "Anmeldedienst: Sperren nicht gespeichert ({fehler}); sie gelten bis zum nächsten Neustart"
LOG_ANMELDESPERRE_AUF = "Anmeldedienst: Anmeldesperre von {kennung} aufgehoben (Admin {von})"
LOG_SITZUNG_NICHT_GESCHRIEBEN = "Anmeldedienst: Sitzungsdatei nicht geschrieben ({fehler}), Verlängerung später"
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
ERSTE = f'<p class="hinweis-gross">{TEXT_ERSTE_PERSON}</p>\n'
PASSWOERTER = string.Template("""<label for="passwort">Passwort</label>
<p class="hinweis" id="$regeln_id">$regeln</p>
<input id="passwort" name="passwort" type="password" autocomplete="new-password" minlength="$min" required$passwort_extra>
<label for="passwort2">Passwort wiederholen</label>
<input id="passwort2" name="passwort2" type="password" autocomplete="new-password" minlength="$min" required>
""")
FESTLEGEN = string.Template("""$meldung<p>Für $name ist noch kein Passwort festgelegt. Bitte jetzt eines festlegen.</p>
<form method="post" action="/anmelden">
<input type="text" name="benutzer" value="$benutzer" autocomplete="username" readonly hidden>
<input type="hidden" name="code" value="$code">
$passwoerter<button type="submit">Passwort festlegen und anmelden</button>
</form>
<p><a href="/anmelden">Zurück zur Anmeldung</a></p>""")
NEU = string.Template("""$erste$meldung<form method="post" action="/neu">
$einladung<label for="benutzer">$benutzer_label</label>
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
TEXT_EINLADUNG_HINWEIS = "Den Code bekommst du von einer Person, die hier verwaltet."
EINLADUNG_HINWEIS_ID = "einladung-hinweis"
EINLADUNG_FELD = string.Template("""<label for="einladung">Einladungs-Code</label>
<p class="hinweis" id="$hinweis_id">$hinweis</p>
<input id="einladung" name="einladung" autocomplete="off" autocapitalize="none" spellcheck="false" maxlength="$max" required$extra>
""")
MAIL_FREIWILLIG = "E-Mail-Adresse (freiwillig, zum Anmelden)"
MAIL_PFLICHT = "E-Mail-Adresse (dorthin kommt der Link zum Bestätigen)"
KNOPF_NEU, KNOPF_NEU_MAIL = "Anlegen und anmelden", "Anlegen und Link schicken"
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
FEHLER_FELD = {TEXT_PASSWORT_UNGLEICH: "passwort",
               TEXT_NAME_DOPPELT: "anzeige", TEXT_NAME_LAENGE: "anzeige", TEXT_NAME_ZEICHEN: "anzeige",
               TEXT_MAIL: "mail", TEXT_MAIL_NICHT_FREI: "mail", TEXT_MAIL_PFLICHT: "mail", TEXT_EINLADUNG_FALSCH: "einladung"}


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


def passwort_setzen(pfad: str, kennung: str, passwort: str, runden: int = RUNDEN, nur_offen: bool = False, code: str = "") -> dict:
    """Neues Passwort mit neuem Salz; bestehende Sitzungen der Person werden damit ungültig, offener Merker und Einmal-Code fallen weg.
    nur_offen: nur, wenn noch kein Passwort festgelegt ist (erstes Anmelden), sonst Ungueltig; hat die Person einen Einmal-Code, muss code
    passen (geprüft auf der frisch gelesenen Liste, sonst CodeFalsch). -> die geänderte Person."""
    passwort_gueltig(passwort, passwort_regeln(anmelde_grund.liste_lesen(pfad)))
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
    return anmelde_grund._liste_aendern(pfad, aendern)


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
    for person in anmelde_grund.personen_lesen(pfad):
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
    return {"einmal_hash": einmal_hash, "einmal_bis": int(time.time()) + anmelde_grund.CODE_DAUER}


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
    anmelde_grund.liste_schreiben(pfad, {k: {"kennung": s[0], "salz": s[1], "ablauf": s[2], "beginn": s[3], **angaben.get(k, {})} for k, s in sitzungen.items()})


def passwort_oeffnen(pfad: str, kennung: str, einmal_hash: str) -> dict:
    """Passwort zurücksetzen: Hash und Salz fallen weg, die Person legt beim nächsten Anmelden ein neues fest, aber nur mit dem Einmal-Code
    zu einmal_hash (sonst könnte das jeder, der die Anmeldeseite erreicht). Alte Sitzungen gelten damit nicht mehr."""
    def aendern(person, _personen):
        """Löscht Hash, Salz, Runden und die Geräte (ihre Schlüssel gelten ohne Salz nicht mehr) und merkt den Einmal-Code für das neue Passwort."""
        for feld in ("salz", "hash", "runden", FELD_ZURUECKSETZEN, "geraete"):
            person.pop(feld, None)
        person.update(passwort_offen=True, **code_felder(einmal_hash))
    return _aendern(pfad, kennung, aendern)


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
        jetzt = self.uhr()
        return jetzt < self.gesperrt_bis(schluessel) <= jetzt + self.hoechstens     # weiter weg gibt es nur nach zurückgestellter Uhr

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


class SitzungenTeil:
    """Teil von Anmeldedienst: Sitzungen, Geräte, Anmeldesperren und Passwort-Regeln."""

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
        personen = anmelde_grund.personen_lesen(self.liste)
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
            person = _person(anmelde_grund.personen_lesen(self.liste), kennung)
        namen = {schluessel_hash(anmeldename(n)) for n in _anmeldenamen(person) | {kennung}}
        self.sperre_person.aufheben(lambda k: k == kennung or k[:HASH_LAENGE] in namen)
        self.sperre_gesamt.aufheben(lambda k: k == kennung or k.removeprefix(NAME_VORSATZ) in namen)   # wie anmeldesperren zuordnet (gesperrte Person, Name vor dem Anlegen)
        print(LOG_ANMELDESPERRE_AUF.format(kennung=kennung, von=von), flush=True)

    def _sperren_speichern(self) -> None:
        """Schreibt alle gesetzten Sperren atomar nach SPERREN_DATEI (nur für den Besitzer lesbar). Ein Schreibfehler hält keine Anmeldung auf:
        die Sperre gilt im Speicher weiter, nur ein Neustart vergäße sie."""
        with self.sperren_lock:
            try:
                anmelde_grund.liste_schreiben(self.sperren_datei, {name: s.gesetzte() for name, s in self._gemerkte_sperren().items()})
            except OSError as e:
                print(LOG_SPERREN_NICHT_GESCHRIEBEN.format(fehler=type(e).__name__), flush=True)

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
            anmelde_grund._liste_aendern(self.liste, lambda liste: liste.update({PASSWORT_REGELN: regeln}))
        return regeln

    def passwort_zuruecksetzen(self, kennung: str, von=None) -> str:
        """Die Person legt beim nächsten Anmelden mit dem Einmal-Code ein neues Passwort fest; ihre Sitzungen enden. -> der Code für den Admin."""
        code, einmal_hash = einmal_code()
        with self.liste_lock:
            self._admin_pruefen(von)
            passwort_oeffnen(self.liste, kennung, einmal_hash)
        self.sitzungen_beenden(kennung)
        return code

    def passwort_neu_per_link(self, token: str, neu: dict) -> dict:
        """Neues Passwort über den Link (passwort_per_link) und alle Sitzungen der Person beenden. -> die Person; Ungueltig, wenn der Link nicht gilt."""
        with self.liste_lock:
            person = passwort_per_link(self.liste, token, neu)
        self.sitzungen_beenden(person["kennung"])
        return person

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
                anmelde_grund.melden_gedrosselt(LOG_SITZUNG_NICHT_GESCHRIEBEN.format(fehler=type(e).__name__))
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
            person = _person(anmelde_grund.personen_lesen(self.liste), kennung)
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
            anmelde_grund.melden_gedrosselt(LOG_GERAET_ZULETZT.format(fehler=type(e).__name__))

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


def festlegeformular(person: dict, meldung: str = "", code: str = "", benutzer: str = "", regeln: dict = PASSWORT_REGELN_WERK) -> str:
    """Formular „Passwort festlegen“ für eine Person, die noch keines hat, erst nach dem gültigen Einmal-Code (code, geht verdeckt mit, ebenso
    der eingegebene Name benutzer); mit Weg zurück zur Anmeldung. Fokus am ersten Passwortfeld, bei einer Meldung dort markiert."""
    return FESTLEGEN.substitute(meldung=_meldung(meldung), name=html.escape(person["anzeigename"]), benutzer=html.escape(benutzer.strip()[:BENUTZER_MAX]),
                                code=html.escape(code), passwoerter=_passwortfelder(regeln, fokus=True, fehler=bool(meldung)))


def neuformular(meldung: str = "", benutzer: str = "", anzeige: str = "", erste: bool = False, mail: str = "", pflicht: bool = False,
                regeln: dict = PASSWORT_REGELN_WERK, einladung: bool = False) -> str:
    """Formular „Neu anlegen“; Benutzername, Anzeigename und E-Mail-Adresse bleiben bei Fehlern stehen, Passwörter und Einladungs-Code nie. Fokus und Markierung am Feld mit dem Fehler.
    einladung: „Neu anlegen nur mit Einladung“, Pflichtfeld für den Einladungs-Code zuerst.
    erste: noch niemand angelegt, Hinweis, dass diese Person Admin wird, und kein Weg zurück (die Anmeldeseite führte wieder hierher).
    pflicht: mit E-Mail-Versand ist die Adresse Pflicht (required, eigene Beschriftung), der Benutzername ohne E-Mail-Adresse (Beschriftung, Hinweis)."""
    feld = "passwort" if meldung == passwort_regeln_text(regeln) else FEHLER_FELD.get(meldung, "einladung" if einladung and not meldung else "benutzer")
    feld_einladung = EINLADUNG_FELD.substitute(hinweis=html.escape(TEXT_EINLADUNG_HINWEIS), hinweis_id=EINLADUNG_HINWEIS_ID, max=BENUTZER_MAX,
                                               extra=_feld_extra(feld == "einladung", bool(meldung) and feld == "einladung", EINLADUNG_HINWEIS_ID)) if einladung else ""
    return NEU.substitute(einladung=feld_einladung, erste=ERSTE if erste else "", zurueck="" if erste else ZURUECK, meldung=_meldung(meldung), benutzer=html.escape(benutzer), anzeige=html.escape(anzeige), max=BENUTZER_MAX,
                          hinweis=html.escape(TEXT_BENUTZER_MIT_VERSAND if pflicht else TEXT_BENUTZER), hinweis_id=BENUTZER_HINWEIS_ID,
                          benutzer_label=LABEL_BENUTZER_MIT_VERSAND if pflicht else LABEL_BENUTZER,
                          benutzer_extra=_feld_extra(feld == "benutzer", bool(meldung) and feld == "benutzer", BENUTZER_HINWEIS_ID),
                          anzeige_extra=_feld_extra(feld == "anzeige", feld == "anzeige"),
                          mail=html.escape(mail), mail_extra=_feld_extra(feld == "mail", feld == "mail") + (" required" if pflicht else ""),
                          mail_label=MAIL_PFLICHT if pflicht else MAIL_FREIWILLIG, knopf=KNOPF_NEU_MAIL if pflicht else KNOPF_NEU,
                          passwoerter=_passwortfelder(regeln, feld == "passwort", feld == "passwort"))


class SitzungenSeiten:
    """Teil von Handler: Anmelden, Festlegen, Abmelden, Geräte und Sitzungen der angemeldeten Person."""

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

    def _anmeldeseite(self, person) -> None:
        """Das Anmeldeformular; angemeldet geht es gleich zur App."""
        if person:
            return self._umleiten("/")
        if not anmelde_grund.personen_lesen(self.pf.liste):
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

    def _abmeldeseite(self, person) -> None:
        """Seite mit Abmelde-Knopf."""
        if not person:
            return self._umleiten("/anmelden")
        self._seite(200, "Abmelden", ABMELDEN.substitute(name=html.escape(person["anzeigename"])))

    def _geraet_anmelden(self, _person) -> None:
        """POST /anmeldedienst/geraet {"benutzer" (Benutzername, E-Mail-Adresse oder ID), "passwort", "name"}: Geräte-Schlüssel für das Synchronisieren. Herkunft wie beim Anmelden,
        JSON Pflicht (415), Gerätename 400. Dieselben Sperren wie das Anmelden (429); unbekannt, falsch oder Passwort noch offen 401
        mit gleicher Rechenzeit, jeweils als Fehlversuch für Person, Adresse und gesamt; gesperrte Person 403 (erst nach richtigem Passwort). 200 {"schluessel", "id"}; gespeichert wird nur der Hash."""
        self._herkunft_pruefen()
        if not self._ist_json():
            raise Eingabefehler(TEXT_JSON, 415)
        d = self._felder()
        name = self._regeln(lambda: geraet_name_pruefen(d.get("name")))
        person, wer, schluessel = self._name_und_schluessel(d.get("benutzer", ""), anmelde_grund.personen_lesen(self.pf.liste))   # auch gesperrte: 403 erst nach dem Passwort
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
