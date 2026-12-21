# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gemeinsame Grundlagen des Anmeldedienstes: Konstanten und Texte mehrerer Teile, Fehlerarten, Personenliste lesen und schreiben.

Teil des Anmeldedienstes (Einstieg: anmeldedienst.py); bindet nichts aus app/ ein."""
import contextlib
import json
import os
import re
import socket
import string
import tempfile
import threading
import time
import unicodedata


PERSONEN_DATEI = "anmeldedienst.json"                      # neue Installationen
# Liste unter altem Namen (Bestand vor dem 23.11.2026): personen_datei benennt sie einmal um (Entscheidung des Entwicklers 14.12.2026, ohne Brücke).
# Einzige Stelle im Dienst mit dem alten Namen (tests/test_namen.py, UMSTELLUNG).
PERSONEN_DATEI_ALT = "pfoertner.json"
SPERRE_ENDUNG = ".sperre"                                  # Sperrdatei neben der Liste: Dienst und Befehle ändern sie nie gleichzeitig
SPERRE_ALT = 30.0                                          # so alt: Rest eines abgestürzten Prozesses, wird entfernt
SPERRE_TAKT = 0.05
LISTE_ZUGRIFF_FRIST = 2.0                                  # Sekunden: so lange wiederholt Windows-Lesen/-Ersetzen der Liste bei PermissionError
ORDNER_RECHTE = 0o700                                      # neue Ordner nur für den Besitzer, auch bei Aufrufen ohne main() (Tests, eingebunden); Zwischenordner deckt erst die umask aus main()
ANSCHLUSS_WIEDERVERWENDEN = os.name != "nt"                # wie Dienst.allow_reuse_address in app/server.py und Server: die Probe ergibt dasselbe wie sein Binden
# Neue IDs sind UUID4; das alte Format (p und 8 Hex-Zeichen) gilt für bestehende Einträge weiter.
ID_MUSTER = re.compile(r"p[0-9a-f]{8}|[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}")
BENUTZER_MIN, BENUTZER_MAX = 3, 80
EINGABE_MAX = 4 * BENUTZER_MAX                             # längere Eingaben im Anmeldefeld treffen niemanden: Normalform nur über kurzem Text
ANZEIGENAME_MAX = 80                                       # so lang wie ein Benutzername: der ist die Vorgabe für den Anzeigenamen
NAME_VERBOTEN = frozenset('<>&"\'')                         # die App setzt den Namen auch in Seiten und Kopfzeilen ein
# Z9 (Entscheidung des Entwicklers 14.12.2026): Regeln für neue Passwörter stellt der Admin ein; fehlende oder kaputte Werte gelten wie ab Werk
PASSWORT_REGELN_WERK = {"min": 12, "gross": True, "klein": True, "zahl": True, "sonder": True}
RUNDEN = 600_000                                           # wie app/daten/sicherung.py
# Einmal-Code nach Zurücksetzen oder Wiederherstellen, nur für den Admin; als Kopf, weil der Körper dieser Wege {"ok": true} bleibt (Alt-Vertrag)
CODE_KOPF = "X-Zeiterfassung-Code"
CODE_FELD = "code"
CODE_DAUER = 72 * 3600                                     # so lange gilt ein Einmal-Code; danach gibt ein Admin oder der Befehl einmal-code einen neuen
SMTP_DATEI = "smtp.json"                                       # im Datenordner (N15c): Einrichtung aus der Verwaltung, Passwort nur verschlüsselt
SMTP_SCHLUESSEL_DATEI = ".smtp_schluessel"                     # daneben, eigene Datei: AES-256-Schlüssel des Passworts (hex), nur für den Besitzer
ZURUECKSETZEN_DAUER = 3600                                     # so lange gilt ein Link „Passwort vergessen“
FELD_ZURUECKSETZEN = "zuruecksetzen"                           # in der Person: Liste von {"hash": sha256 des Links, "bis": Unix-Zeit} (alt: ein Objekt)
WEG_ZURUECKSETZEN = "zuruecksetzen"
BESTAETIGEN_DAUER = 24 * 3600                                  # so lange gilt ein Link zum Bestätigen der Adresse
ERNEUT_NACH = 300                                              # frühestens dann geht an dieselbe Adresse ein neuer Bestätigungslink
AUSSTEHEND = "ausstehend"                                      # in der Liste: Anlagen, die auf ihre Bestätigung warten (keine Personen)
FELD_LINK = "link"                                             # in einer ausstehenden Anlage: {"hash", "bis"} wie FELD_ZURUECKSETZEN
WEG_BESTAETIGEN = "bestaetigen"
FELD_MAIL_BESTAETIGT = "mail_bestaetigt"                       # in der Person: Merker, die Adresse ist per Link bestätigt (nur dorthin gehen Mails)
FELD_MAIL_NEU = "mail_neu"                                     # in der Person: neue Adresse bis zum Link {"adresse", "hash", "bis", "gesendet", "fehler"}
MAIL_NEU_FEHLER_MAX = 5                                        # so viele falsche Passwörter am Link einer neuen Adresse oder wartenden Anlage, dann ist sie verworfen
SITZUNGEN_DATEI = "sitzungen.json"                         # neben der Liste: Anmeldungen überleben einen Neustart (nur sha256 der Cookie-Werte)
ZEIT_FORMAT = "%Y-%m-%dT%H:%M"                             # seit und zuletzt aktiv in der Antwort (Ortszeit des Servers)
SOCKET_ZEIT = 60                                           # Sekunden je Lese-/Schreibschritt: langsame Gegenstellen halten keinen Platz ewig
STUECK = 64 * 1024
SCHUTZ_KOPF = {"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
               "Cross-Origin-Resource-Policy": "same-origin", "Cross-Origin-Opener-Policy": "same-origin", "Cache-Control": "no-store",
               "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=(), serial=(), hid=(), bluetooth=(), midi=(), display-capture=()"}   # die Anmeldeseiten brauchen keine Gerätefunktion
TEXT_PASSWORT_FALSCH = "Das Passwort stimmt nicht."         # Bestätigung mit dem eigenen Passwort (angemeldet, der Name steht fest)
TEXT_KEINE_PERSON = "Gerade kann sich hier niemand anmelden."
TEXT_ERSTE_PERSON = "Erste Person anlegen: sie wird Admin."
TEXT_KEIN_ADMIN = "Das dürfen nur Admins."
TEXT_LETZTER_ADMIN = "Das ist der letzte Admin. Bitte vorher eine andere Person zum Admin machen."
TEXT_ID = "Diese ID gibt es nicht."
TEXT_GESPERRT = "Zu viele Fehlversuche. Bitte später noch einmal versuchen (höchstens eine Stunde)."
TEXT_KEINE_SITZUNG = "Bitte neu anmelden."
# Stil eingebettet (der Notdienst liefert keine Dateien aus), Farben wie anmeldedienst.css; die CSP erlaubt genau diesen Block per Hash (Fund 30.11.2026:
# mit default-src 'none' allein kam die Seite ohne Stil). viewport gibt die Breite am Handy. Gleich in App und Anmeldedienst (Test).
NOTDIENST_STIL = (":root{color-scheme:dark}*{box-sizing:border-box}body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;"
                  "padding:16px;background:#050608;color:#f5f5f7;font:17px/1.5 system-ui,-apple-system,\"Segoe UI\",Roboto,sans-serif}"
                  "main{width:100%;max-width:440px;background:#15171d;border-radius:26px;padding:24px}h1{margin:0 0 16px;font-size:1.4rem}p{margin:0}")
TEXT_NICHT_GEFUNDEN = "Nicht gefunden"
TEXT_BENUTZER = (f"Der Benutzername braucht {BENUTZER_MIN} bis {BENUTZER_MAX} Zeichen: nur a\u2060–\u2060z, 0\u2060–\u20609, Punkt, Unterstrich und Bindestrich, "
                 "oder eine E-Mail-Adresse.")
TEXT_BENUTZER_DOPPELT = "Diesen Benutzernamen gibt es schon. Bitte einen anderen wählen."
TEXT_BENUTZER_NICHT_FREI = "Diesen Benutzernamen kann man nicht nehmen. Bitte einen anderen wählen."
TEXT_MAIL = f"Die E-Mail-Adresse braucht ein @ mit einem Namen davor und einer Domain mit Punkt dahinter, höchstens {BENUTZER_MAX} Zeichen."
TEXT_MAIL_DOPPELT = "Diese E-Mail-Adresse oder diesen Benutzernamen hat schon eine andere Person. Bitte eine andere Adresse wählen."
TEXT_MAIL_NICHT_FREI = "Diese E-Mail-Adresse kann man nicht nehmen. Bitte eine andere wählen."   # Neu anlegen: nie sagen, dass sie vergeben ist
TEXT_NAME_DOPPELT = "Diesen Anzeigenamen gibt es schon. Bitte einen anderen wählen."
TEXT_NAME_LAENGE = f"Der Anzeigename braucht 1 bis {ANZEIGENAME_MAX} Zeichen."
TEXT_NAME_ZEICHEN = "Der Anzeigename darf keine Steuerzeichen und keines dieser Zeichen enthalten: < > & \" '"
TEXT_PASSWORT_UNGLEICH = "Die beiden Passwörter sind verschieden."
TEXT_JSON = "Content-Type application/json erwartet"
TEXT_UNGUELTIG = "Ungültige Anfrage"
LOG_MAIL_FEHLER = "Anmeldedienst: E-Mail nicht verschickt ({fehler})"
TEXT_LINK_UNGUELTIG = "Dieser Link gilt nicht (mehr): abgelaufen, schon benutzt oder unvollständig."
# Neu anlegen nur mit Einladung: ein Text für falsch, abgelaufen und schon benutzt (verrät nicht, welche Codes es gibt)
EINGELADEN = "eingeladen"                                  # Merker einer wartenden Anlage: mit eingelöstem Einladungs-Code angelegt
TEXT_EINLADUNG_FALSCH = "Dieser Einladungs-Code gilt nicht (falsch, abgelaufen oder schon benutzt). Bitte bei der Person nachfragen, die dich eingeladen hat."
TEXT_VERGESSEN_GESENDET = ("Wenn es zu dieser Angabe ein Konto mit bestätigter E-Mail-Adresse gibt, ist eine Mail mit einem Link unterwegs. "
                           f"Er gilt {ZURUECKSETZEN_DAUER // 60} Minuten. Bitte auch im Spam-Ordner nachsehen.")
TEXT_PASSWORT_GEAENDERT = "Dein Passwort ist geändert. Angemeldete Browser und Geräte müssen sich neu anmelden."
TEXT_MAIL_BESTAETIGT = "Deine neue E-Mail-Adresse gilt jetzt, auch zum Anmelden."
TEXT_ERNEUT_WARTEN = f"Gerade ist schon ein Link unterwegs. Ein neuer geht frühestens nach {ERNEUT_NACH // 60} Minuten."
TEXT_MAIL_PFLICHT = "Bitte eine E-Mail-Adresse eingeben: Dorthin kommt der Link, mit dem du dein Konto bestätigst."
TEXT_ZWEI_LISTEN = (f"Im Datenordner liegen {PERSONEN_DATEI} und {PERSONEN_DATEI_ALT}. Nur eine darf bleiben: "
                    "bitte die nicht benutzte beiseitelegen, dann neu starten.")
ZURUECK = '<p><a href="/anmelden">Zurück zur Anmeldung</a></p>'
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
# Feld, an dem eine Meldung beim Neu anlegen hängt (Fokus, aria-invalid); alle übrigen Meldungen betreffen den Benutzernamen.
# Neu anlegen ist ohne Anmeldung offen: dort heißt „vergeben“ nur „kann man nicht nehmen“ (keine Aufzählung von Namen und Adressen)
NICHT_FREI = {TEXT_BENUTZER_DOPPELT: TEXT_BENUTZER_NICHT_FREI, TEXT_MAIL_DOPPELT: TEXT_MAIL_NICHT_FREI}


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


class EinladungFalsch(Ungueltig):
    """Der Einladungs-Code beim Neu anlegen fehlt, stimmt nicht, ist abgelaufen oder schon benutzt (HTTP 403, zählt als Fehlversuch)."""


class PasswortGeaendert(Exception):
    """Passwort oder Sperre der Person haben sich zwischen Prüfung und Speichern geändert (Antwort wie ein falsches Passwort, 401)."""


class LetzterAdmin(Ungueltig):
    """Die Änderung nähme dem letzten nicht gesperrten Admin das Recht oder den Zugang (HTTP 409)."""


class KeinAdmin(Ungueltig):
    """Wer die Verwaltung ausführt, ist laut aktueller Liste kein Admin (mehr) oder gesperrt (HTTP 403)."""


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
    die ANMELDEDIENST_UEBERNAHME nicht wieder anlegt) und, wenn gesetzt, „neu_anlegen_offen“, „neu_anlegen_einladung“, „einladungen“ (nur Hashes) und „passwort_regeln“. Fehlt die Datei, ist sie leer."""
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


def _vergleichbar(name: str) -> str:
    """Name zum Vergleichen: Unicode-Normalform NFKC und ohne Groß/klein (Vollbreite, ß/ss und zusammengesetzte Umlaute sehen gleich aus)."""
    return unicodedata.normalize("NFKC", unicodedata.normalize("NFKC", name).casefold())


def _anmeldenamen(person: dict) -> set:
    """Die Namen, mit denen sich die Person anmeldet: Benutzername und, wenn gesetzt, E-Mail-Adresse (vergleichbar gemacht).
    Ein von Hand in die Liste geschriebenes mail, das kein Text ist, zählt nicht (sonst scheiterte jede Anmeldung aller Personen)."""
    mail = person.get("mail")
    return {person["benutzer"], _vergleichbar(mail) if isinstance(mail, str) and mail else person["benutzer"]}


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


def erneut_zu_frueh(gesendet, jetzt: float) -> bool:
    """Liegt der letzte Versand (Sekunden seit 1970) weniger als ERNEUT_NACH zurück? Ein Zeitpunkt in der Zukunft (Uhr zurückgestellt) zählt
    nicht, sonst sperrte er den nächsten Link um die ganze Zeitspanne des Sprungs."""
    return 0 <= jetzt - gesendet < ERNEUT_NACH


def _still(arbeit) -> None:
    """Führt arbeit() in der Post aus; ein Fehler kommt nur als Art ins Protokoll (die Antwort ist längst gesendet, die Post läuft weiter)."""
    try:
        arbeit()
    except Exception as e:
        melden_gedrosselt(LOG_MAIL_FEHLER.format(fehler=type(e).__name__))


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


def zeit_text(zeit: float) -> str:
    """Unix-Zeit als Text für die Liste „Angemeldete Geräte“ (ZEIT_FORMAT, Ortszeit)."""
    return time.strftime(ZEIT_FORMAT, time.localtime(zeit))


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
