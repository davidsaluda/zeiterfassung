# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Ziele des Synchronisierens (aus server.py geschnitten, Runde 1.4): eigenes GitHub-Repo, Server hinter dem Anmeldedienst (Anmeldung mit
Benutzername und Passwort, nur der Geräte-Schlüssel wird gemerkt), eigene Ablage und Ablage-Ordner mit Prüfsummen."""
import hashlib
import hmac
import json
import os
import re
import secrets
import socket
import threading
import time

from daten import protokoll, sicherung
from routen.eingabe import Fehler, MIT_ADRESSE, plattform

ABLAGE_GERAETE = 20                                          # so viele Sync-Dateien nimmt die Ablage des Servers höchstens an
# Obergrenzen gegen ein Füllen des Speichers (Entscheidung des Entwicklers 30.11.2026), gewählt: je Gerät 4 MB, so kommt die Datei als Base64 in
# JSON noch durch server.MAX_BODY (8 MB) und das Gerät bekommt die eigene Meldung statt „Anfrage zu groß“; die Sync-Datei eines Geräts mit Jahren
# an Einträgen ist nur ein Bruchteil davon. Alle zusammen so viel, wie die App als Inhalt höchstens liest.
ABLAGE_JE_GERAET = 4 * 1024 * 1024
ABLAGE_GESAMT = sicherung.MAX_KLAR
# Nachweise, mit denen schon eine Datei unter einem freien Namen abgelegt wurde (nach dem Entfernen eines Geräts sonst wieder einspielbar);
# liegt im Datenordner (nicht in der Ablage, die nur Sync-Dateien hält) und überlebt so einen Neustart. Die jüngsten ERSTE_NACHWEISE_MAX
# genügen: Jedes Gerät legt nur beim ersten Mal und nach dem Entfernen unter einem freien Namen ab.
ERSTE_NACHWEISE = "erste-nachweise.json"
ERSTE_NACHWEISE_MAX = 1000
# Adresse des eigenen Servers für den Sync (Desktop); Port nur mit ASCII-Ziffern (\d nähme auch „８０“) und 1 bis 65535
ADRESSE = re.compile(r"https?://[A-Za-z0-9.\-]+(?::(?!0)(?:[0-5]?[0-9]{1,4}|6[0-4][0-9]{3}|65[0-4][0-9]{2}|655[0-2][0-9]|6553[0-5]))?/?")
ANMELDE_MAX = 200                                         # längster Benutzername für die Anmeldung am Anmeldedienst
# Zufallszahl der Liste für den Lese-Nachweis (seit 10.12.2026, S2): ohne Speicher, mit Zeit und Prüfwert aus einem Geheimnis je Start.
# So kann keine Flut von Listen-Abrufen die Zufallszahl eines echten Geräts verdrängen. Nach einem Neustart holt das Gerät einfach eine neue Liste.
LESE_VERSUCHE = 20                                          # falsche Lese-Nachweise je Absender im LESE_FENSTER, danach 429 (Raten bremsen)
LESE_FENSTER = 600                                          # Sekunden
_lese_fehler: dict = {}                                     # Absender -> (Zahl, seit) der falschen Lese-Nachweise
_LESE_SCHLOSS = threading.Lock()
ZUFALL_FRIST = 300                                          # Sekunden, so lange gilt eine Zufallszahl (ein Lauf liest alle Dateien damit)
_ZUFALL_GEHEIM = secrets.token_bytes(32)
GITHUB_FEIN = "github_pat_"                                 # nur fein abgestufte Tokens (seit 10.12.2026, S7): ein klassisches ghp_ deckt alle Repos ab
GITHUB_NUR_FEIN = ("GitHub: Bitte ein fein abgestuftes Token nehmen (beginnt mit github_pat_), nur für dieses Repo mit „Contents: Read and write“. "
                   "Ein klassisches Token (ghp_…) nimmt die App nicht an: Es dürfte in alle Repos des Kontos.")
GITHUB_OEFFENTLICH = ("Dieses Repo ist öffentlich. Bitte das Repo bei GitHub auf privat stellen und dann noch einmal verbinden: "
                      "Sonst kann jeder die verschlüsselten Sync-Dateien holen.")
NICHT_ERREICHBAR = "Unter dieser Adresse antwortet die Zeiterfassung nicht. Bitte Adresse und Verbindung prüfen."


def _github_angaben(w) -> tuple:
    """Repo und Token, wenn beide wie bei GitHub aussehen (sonst ValueError). Geprüft wird die ganze Zeichenkette: nichts, was Adresse oder Kopfzeile verändert."""
    if not isinstance(w, dict) or not isinstance(w.get("repo"), str) or not isinstance(w.get("token"), str):
        raise ValueError
    repo, token = w["repo"].strip(), w["token"].strip()
    if not sicherung.GITHUB_REPO.fullmatch(repo) or not sicherung.GITHUB_TOKEN.fullmatch(token):
        raise ValueError
    return repo, token


def github_verbinden(w) -> dict:
    """Die Angaben für geraet.json: verbinden (nach einer Probe bei GitHub) oder trennen (None). Seit 10.12.2026 (S7) nur mit fein abgestuftem Token
    (GITHUB_NUR_FEIN, vor jeder Anfrage) und privatem Repo (GITHUB_OEFFENTLICH); schon verbundene Geräte bleiben verbunden."""
    if w is None:
        return {"github_repo": "", "github_token": "", "github_privat": True}
    try:
        repo, token = _github_angaben(w)
    except ValueError:
        raise Fehler("GitHub: das Repo als konto/name angeben (zum Beispiel ich/zeiterfassung-daten) und das Token ganz einfügen")
    if not token.startswith(GITHUB_FEIN):
        raise Fehler(GITHUB_NUR_FEIN)
    try:
        probe = sicherung.GitHubZiel(repo, token).pruefen()
    except FileNotFoundError:
        raise Fehler("Dieses Repo gibt es bei GitHub nicht, oder das Token darf es nicht sehen.")
    except OSError:
        raise Fehler("GitHub ist nicht erreichbar oder lehnt das Token ab. Bitte Verbindung und Token prüfen.")
    if not probe["schreiben"]:
        raise Fehler("Das Token darf in dieses Repo nicht schreiben. Es braucht für dieses Repo die Berechtigung „Contents: Read and write“.")
    if not probe["privat"]:
        raise Fehler(GITHUB_OEFFENTLICH)
    return {"github_repo": repo, "github_token": token, "github_privat": probe["privat"], "abgleich_auto": True}     # verbunden heißt: synchronisiert von selbst


def github_ziel(daten: str, pruefen: bool = False, warten: float = None):
    """GitHub als Speicherort, wenn ein Repo verbunden ist. pruefen (Automatik): None, solange es an etwas scheitert, das von selbst vergeht (unterwegs ohne
    Netz, GitHub gestört: kein Fehler, die Staffel fragt wieder); ein abgelehntes Token kommt als Ziel zurück, damit der Sync den Grund sofort meldet.
    warten: kürzere Zeitgrenze je Anfrage in Sekunden (Abmelden vor den Werkseinstellungen), sonst die Vorgabe des Ziels."""
    g = sicherung.geraet_lesen(daten)
    if not g["github_repo"] or not g["github_token"]:
        return None
    ziel = sicherung.GitHubZiel(g["github_repo"], g["github_token"])
    ziel.warten = warten or ziel.warten
    if pruefen:
        try:
            ziel.sync_namen()
        except OSError as e:
            if sicherung.voruebergehend(e):
                return None
    return ziel


_summen = {}                                               # (Ordner, Name, Datei, Zeit, Größe) -> SHA-256


def _ablage_liste(ziel, namen) -> list:
    """Liste der Ablage mit Prüfsummen. Eine Datei, die währenddessen verschwindet (ein Gerät meldet sich ab), fehlt nur selbst in der Liste."""
    liste = []
    for n in namen:
        try:
            liste.append({"name": n, "summe": _ablage_summe(ziel, n)})
        except (FileNotFoundError, sicherung.SicherungFehler):     # OrdnerZiel.lesen meldet eine verschwundene Datei als SicherungFehler
            continue
    return liste


def _ablage_summe(ziel, name: str) -> str:
    """Prüfsumme einer Datei der Ablage, gemerkt je Stand der Datei: Die Liste soll nicht bei jedem Abruf alle Dateien (bis 8 MB je Gerät) lesen."""
    st = os.stat(os.path.join(ziel.ordner, name))
    stand = (ziel.ordner, name, st.st_ino, st.st_mtime_ns, st.st_size)
    summe = _summen.get(stand)                              # lokal halten: ein anderer Faden kann den Merker dazwischen leeren
    if summe is None:
        if len(_summen) > 4 * ABLAGE_GERAETE:
            _summen.clear()
        summe = _summen[stand] = hashlib.sha256(ziel.lesen(name)).hexdigest()
    return summe


def schreiben_pruefen(daten: str, ziel, name: str, roh: bytes, nachweis, absender: str = ""):
    """Darf diese Datei unter diesem Namen in die Ablage (seit 21.11.2026, Befund klein 5)? Ja, wenn der Nachweis mit dem Schlüssel dieses Hosts
    stimmt (der Schreiber kennt das Passwort). Seit 22.11.2026 (Entscheidung) kein anderer Weg mehr, auch nicht für ältere Geräte ohne Feld „nachweis“: Gekoppelte kennen den Schlüssel des Hosts, alle anderen
    fragen nach dem Passwort. Fehler(ABLAGE_NACHWEIS, 403) sonst; dann bleibt alles, wie es war.
    Ohne Schlüssel auf dem Host nimmt die Ablage nichts an: auf 8793 seit 30.11.2026, auf dem Server seit 09.12.2026 (Entscheidungen des Entwicklers,
    Server-Fund 16), mit Text ABLAGE_OHNE_PASSWORT (die Web-App zeigt den Text des Servers; NetzZiel erkennt den Fall an der fehlenden Ankündigung).
    Rückgabe: der Nachweis, wenn er an „keine Datei“ gebunden ist (nach dem Ablegen mit erstes_ablegen_merken vermerken), sonst None.
    Ein schon so verbrauchter Nachweis gilt nicht noch einmal (Fehler 403 wie oben).
    absender (seit 10.12.2026; leer: nicht zählen): falsche Nachweise zählen wie beim Lesen (lesen_pruefen) je Absender, danach 429 mit
    sicherung.LESE_GESPERRT; sonst wäre das Schreiben das ungebremste Orakel zum Raten des Passworts."""
    if absender and _lese_gesperrt(absender):
        raise Fehler(sicherung.LESE_GESPERRT, 429, sicherung.LESE_SPERRE_KENNUNG)
    g = sicherung.geraet_lesen(daten)
    if not g["schluessel"]:
        raise Fehler(sicherung.ABLAGE_OHNE_PASSWORT, 403, sicherung.NACHWEIS_KENNUNG)
    vorher = _vorhanden(ziel, name)
    summe = hashlib.sha256(vorher).hexdigest() if vorher is not None else ""
    erwartet = sicherung.schreib_nachweis(bytes.fromhex(g["schluessel"]), bytes.fromhex(g["salz"]), name, roh, summe)
    if isinstance(nachweis, str) and nachweis.isascii() and hmac.compare_digest(erwartet, nachweis):   # compare_digest nimmt nur ASCII-Text
        if vorher is None and nachweis in _erste_nachweise(daten):
            raise Fehler(sicherung.ABLAGE_NACHWEIS, 403, sicherung.NACHWEIS_KENNUNG)
        return nachweis if vorher is None else None
    if absender and nachweis:                                # ohne Nachweis (Gerät ohne Passwort) ist es kein Rateversuch
        _lese_fehler_zaehlen(absender)
    raise Fehler(sicherung.ABLAGE_NACHWEIS, 403, sicherung.NACHWEIS_KENNUNG)


def _zufall_pruefwert(zeit_zufall: str) -> str:
    """Prüfwert der Ablage zu „Zeit-Zufall“ (HMAC mit dem Geheimnis dieses Starts, 16 Byte als Hex)."""
    return hmac.digest(_ZUFALL_GEHEIM, zeit_zufall.encode(), "sha256")[:16].hex()


def zufall_neu(jetzt: float = None) -> str:
    """Frische Zufallszahl für die Liste der Ablage: „<Zeit hex>-<8 Byte Zufall>-<Prüfwert>“ (Form sicherung.ZUFALL). jetzt: nur für Tests."""
    zeit_zufall = f"{int(time.time() if jetzt is None else jetzt):x}-{secrets.token_hex(8)}"
    return f"{zeit_zufall}-{_zufall_pruefwert(zeit_zufall)}"


def _zufall_gilt(zufall) -> bool:
    """Stammt die Zufallszahl von dieser Ablage (Prüfwert) und ist sie jünger als ZUFALL_FRIST?"""
    if not isinstance(zufall, str) or not sicherung.ZUFALL.fullmatch(zufall):
        return False
    zeit, zufall_teil, pruefwert = zufall.split("-")
    alter = time.time() - int(zeit, 16)
    return hmac.compare_digest(_zufall_pruefwert(f"{zeit}-{zufall_teil}"), pruefwert) and -ZUFALL_FRIST <= alter <= ZUFALL_FRIST


def _lese_gesperrt(absender: str) -> bool:
    """Hat der Absender LESE_VERSUCHE falsche Lese-Nachweise im laufenden LESE_FENSTER verbraucht? Abgelaufene Einträge fallen dabei weg."""
    with _LESE_SCHLOSS:
        jetzt = time.time()
        for alt in [a for a, (_, seit) in _lese_fehler.items() if jetzt - seit > LESE_FENSTER]:
            del _lese_fehler[alt]
        return _lese_fehler.get(absender, (0, 0))[0] >= LESE_VERSUCHE


def _lese_fehler_zaehlen(absender: str) -> None:
    """Zählt einen falschen Lese-Nachweis des Absenders; das Fenster beginnt mit dem ersten."""
    with _LESE_SCHLOSS:
        zahl, seit = _lese_fehler.get(absender, (0, time.time()))
        _lese_fehler[absender] = (zahl + 1, seit)


def lesen_pruefen(daten: str, name: str, zufall, nachweis, absender: str = "") -> None:
    """Darf diese Datei der Ablage gelesen werden (seit 10.12.2026, S2, Entscheidung des Entwicklers 09.12.2026)? Ja, wenn die Zufallszahl von dieser
    Ablage stammt und noch gilt und der Nachweis (sicherung.lese_nachweis) mit dem Schlüssel dieses Hosts stimmt. Sonst Fehler 403 mit
    NACHWEIS_KENNUNG: ohne Nachweis (ältere Fassung) mit ABLAGE_LESEN_ALT, mit falschem mit ABLAGE_NACHWEIS; ohne Passwort auf dem Host
    ABLAGE_OHNE_PASSWORT wie beim Schreiben (schreiben_pruefen). absender (nur 8793, ohne Anmeldung; leer: nicht zählen): falsche Nachweise
    zählen je Absender, nach LESE_VERSUCHE im LESE_FENSTER Fehler 429 mit sicherung.LESE_GESPERRT, sonst ließe sich das Passwort online ungebremst raten."""
    if absender and _lese_gesperrt(absender):
        raise Fehler(sicherung.LESE_GESPERRT, 429, sicherung.LESE_SPERRE_KENNUNG)
    g = sicherung.geraet_lesen(daten)
    if not g["schluessel"]:
        raise Fehler(sicherung.ABLAGE_OHNE_PASSWORT, 403, sicherung.NACHWEIS_KENNUNG)
    if not nachweis and not zufall:
        raise Fehler(sicherung.ABLAGE_LESEN_ALT, 403, sicherung.NACHWEIS_KENNUNG)
    if _zufall_gilt(zufall) and isinstance(nachweis, str) and nachweis.isascii():
        erwartet = sicherung.lese_nachweis(bytes.fromhex(g["schluessel"]), bytes.fromhex(g["salz"]), zufall, name)
        if hmac.compare_digest(erwartet, nachweis):
            return
    if absender and nachweis:                                # ohne Nachweis (Web-App ohne Passwort) ist es kein Rateversuch
        _lese_fehler_zaehlen(absender)
    raise Fehler(sicherung.ABLAGE_NACHWEIS, 403, sicherung.NACHWEIS_KENNUNG)


def _erste_nachweise(daten: str) -> list:
    """Die vermerkten Nachweise des Ablegens unter einem freien Namen (ERSTE_NACHWEISE); fehlt die Datei oder ist sie unlesbar: leer."""
    try:
        with open(os.path.join(daten, ERSTE_NACHWEISE), encoding="utf-8") as f:
            verbraucht = json.load(f)
    except (OSError, ValueError):
        return []
    return [n for n in verbraucht if isinstance(n, str)] if isinstance(verbraucht, list) else []


def erstes_ablegen_merken(daten: str, nachweis: str) -> None:
    """Nach dem Ablegen unter einem freien Namen: den Nachweis als verbraucht vermerken (atomar, die jüngsten ERSTE_NACHWEISE_MAX), sonst spielte
    ein Mitschnitt nach dem Entfernen des Geräts dessen alten Stand wieder ein. Läuft unter db.lock wie jedes PUT der Ablage."""
    pfad = os.path.join(daten, ERSTE_NACHWEISE)
    with open(pfad + ".teil", "w", encoding="utf-8") as f:
        json.dump((_erste_nachweise(daten) + [nachweis])[-ERSTE_NACHWEISE_MAX:], f)
    os.replace(pfad + ".teil", pfad)


def platz_pruefen(ziel, name: str, roh: bytes, namen: list) -> None:
    """Passt die Datei unter die Obergrenzen der Ablage? Je Gerät höchstens ABLAGE_JE_GERAET (sonst 413), alle Dateien zusammen höchstens
    ABLAGE_GESAMT; eine Datei, die ersetzt wird, zählt nicht mit (sonst 507). Beide Fehler mit sicherung.ABLAGE_VOLL und PLATZ_KENNUNG.
    Erst nach dem Nachweis aufrufen: Fremde sollen nichts über die Belegung erfahren."""
    if len(roh) > ABLAGE_JE_GERAET:
        raise Fehler(sicherung.ABLAGE_VOLL, 413, sicherung.PLATZ_KENNUNG)
    belegt = 0
    for n in namen:
        if n != name:
            try:
                belegt += os.path.getsize(os.path.join(ziel.ordner, n))
            except FileNotFoundError:                          # ein Gerät meldet sich gerade ab
                continue
    if belegt + len(roh) > ABLAGE_GESAMT:
        raise Fehler(sicherung.ABLAGE_VOLL, 507, sicherung.PLATZ_KENNUNG)


def _vorhanden(ziel, name: str):
    """Die Datei, die unter diesem Namen schon in der Ablage liegt (frisch gelesen, nicht aus dem Merker der Liste), sonst None."""
    try:
        return ziel.lesen(name)
    except ValueError:                                     # noch keine Datei unter diesem Namen (SicherungFehler)
        return None


def eigene_ablage(daten: str):
    """Die Ablage einer lokalen App, die sich als Speicherort freigibt (derselbe Ordner wie auf dem Server)."""
    ziel = ablage_des_servers(daten)
    ziel.merk = "ablage:"
    return ziel


def ablage_des_servers(daten: str):
    """Der Ordner, in dem der Server die Sync-Dateien aller Geräte hält (und seine eigene)."""
    ordner = os.path.join(daten, "abgleich")
    os.makedirs(ordner, exist_ok=True)
    return sicherung.OrdnerZiel(ordner, "lokal")


def ordner_einrichten(g: dict, pfad: str) -> dict:
    """Felder für geraet.json zum Ordner pfad (g: Gerätedatei vorher). Ein neu eingetragener Ordner schaltet „Automatisch synchronisieren“ ein
    wie Server und GitHub (eingetragen heißt: synchronisiert von selbst; Abnahme 16.12.2026); hat die Person den Schalter schon selbst bedient
    (sync_auto_gewaehlt), gilt ihre Wahl. Derselbe oder ein leerer Ordner lässt die Automatik, wie sie ist."""
    neu = pfad and pfad != g["ziel_ordner"] and not g["sync_auto_gewaehlt"]
    return {"ziel_ordner": pfad, **({"abgleich_auto": True} if neu else {})}


ORDNER_BESTAND_MERKER = "ordner_auto_umgestellt"   # geraet.json: die Einmal-Regel für den Bestand ist gelaufen


def ordner_bestand_umstellen(daten: str, ordner: str | None = None) -> None:
    """Beim ersten Start nach der Regel aus ordner_einrichten: Ein schon vorher gewählter Ordner (ordner; None: ziel_ordner aus geraet.json wie am
    Desktop; Android gibt den Übergabe-Ordner der Hülle oder "") schaltet „Automatisch synchronisieren“ einmal ein wie eine neue Wahl; bewusst bedient bleibt aus.
    Der Merker gilt danach immer, auch ohne Ordner, sonst zählte ein neues Gerät später als Bestand. Fehler beim Lesen oder Schreiben halten
    den Start nicht auf; dann läuft die Regel beim nächsten Start."""
    try:
        g = sicherung.geraet_lesen(daten)
        if g[ORDNER_BESTAND_MERKER]:
            return
        auto = ordner_einrichten({**g, "ziel_ordner": ""}, g["ziel_ordner"] if ordner is None else ordner).get("abgleich_auto")
        sicherung.geraet_aendern(daten, **{ORDNER_BESTAND_MERKER: True}, **({"abgleich_auto": True} if auto else {}))
    except OSError as e:
        protokoll.melden("ordner_bestand " + type(e).__name__, f"Automatik für den Ordner-Bestand: {protokoll.fehler_text(e)}")


def adresse_vervollstaendigen(adresse: str) -> str:
    """Server-Adresse ohne Schrägstrich am Ende; ohne Schema (nur Name oder IP) gilt https, weil Anmeldung und Schlüssel nur dort erlaubt sind."""
    adresse = adresse.strip().rstrip("/")
    return adresse if not adresse or "://" in adresse else "https://" + adresse


# Gleich beim Speichern der Adresse statt erst als Fehler des nächsten Laufs (Abnahme 16.12.2026): Die Liste des Servers kündigt ohne Passwort nichts an
SERVER_OHNE_SYNC_PASSWORT = ("Gespeichert. Auf dem Server ist aber noch kein Sync-Passwort festgelegt: Bitte dort in der Zeiterfassung unter "
                             "Synchronisieren dasselbe Passwort festlegen wie hier.")


def ablage_einrichten(daten: str, adresse: str, benutzer: str = "", passwort: str = "") -> tuple:
    """Prüft die Server-Adresse -> (Felder für geraet.json, Hinweis für die Antwort). Verlangt der Anmeldedienst davor eine Anmeldung, meldet sich
    dieses Gerät mit Benutzername oder E-Mail und Passwort an (POST /anmeldedienst/geraet) und merkt sich nur den Geräte-Schlüssel; das Passwort
    wird verworfen. Ein gültiger Schlüssel für dieselbe Adresse bleibt. Eine neue Adresse schaltet „Automatisch synchronisieren“ ein wie GitHub
    (eingetragen heißt: synchronisiert von selbst); dieselbe Adresse noch einmal lässt die Wahl der Person. Hinweis SERVER_OHNE_SYNC_PASSWORT, wenn
    die Liste des Servers kein Sync-Passwort ankündigt, sonst "". Fehler: Fehler mit Text für die Person (nie Schlüssel oder Passwort)."""
    adresse = adresse_vervollstaendigen(adresse)
    if not adresse:
        return {"ablage_adresse": ""}, ""
    g = sicherung.geraet_lesen(daten)
    felder, hinweis = _ablage_anmelden(g, adresse, benutzer, passwort)
    return {**felder, **({"abgleich_auto": True} if adresse != g["ablage_adresse"] else {})}, hinweis


def _ablage_anmelden(g: dict, adresse: str, benutzer: str, passwort: str) -> tuple:
    """Prüft die Server-Adresse (g: Gerätedatei) und meldet das Gerät wenn nötig am Anmeldedienst an. -> (Felder der Ablage für geraet.json,
    Hinweis). Fehler wie ablage_einrichten."""
    alt = g["ablage_schluessel"] if g["ablage_adresse"] == adresse else ""
    ziel = sicherung.NetzZiel(adresse, schluessel=alt)
    try:                                                     # jetzt prüfen: Später gilt „nicht erreichbar“ als „unterwegs“ und bleibt stumm
        try:
            ziel.sync_namen()
            felder = {"ablage_adresse": adresse, "ablage_schluessel": alt, "ablage_geraet": g["ablage_geraet"] if alt else "", "ablage_fehler": ""}
        except sicherung.AnmeldeFehler as e:
            if e.grund not in sicherung.ANMELDUNG_RUHT or not (benutzer and passwort):
                raise
            if not sicherung.bearer_erlaubt(adresse):
                raise Fehler(sicherung.NUR_HTTPS)
            name = f"{plattform()} {socket.gethostname()}"[:sicherung.GERAETE_NAME_MAX]
            ziel.schluessel = ziel.anmelden(benutzer, passwort, name)
            ziel.sync_namen()
            felder = {"ablage_adresse": adresse, "ablage_schluessel": ziel.schluessel, "ablage_geraet": name, "ablage_fehler": ""}
    except (sicherung.NurIpFehler, sicherung.AnmeldeFehler) as e:
        raise Fehler(str(e))
    except OSError:
        raise Fehler(NICHT_ERREICHBAR)
    return felder, "" if ziel.ankuendigung else SERVER_OHNE_SYNC_PASSWORT


def netz_ziel(daten: str, warten: float = None, melden: bool = False):
    """Desktop und Handy: der eigene Server als zweite Speicherort, wenn eine Adresse eingetragen und er gerade erreichbar ist (unterwegs ist er
    das nicht: kein Fehler). Lässt der Anmeldedienst das Gerät nicht herein, steht der Grund in ablage_fehler (Wolke rot); nach „anmeldung“ oder
    „geraet-ungueltig“ fragt die Automatik den Server erst nach einer neuen Anmeldung wieder. warten: kürzere Zeitgrenze je Anfrage in Sekunden.
    melden („Jetzt synchronisieren“, Koppeln): mit Adresse immer das Ziel, auch wenn der Server gerade nicht antwortet oder abweist; dann nennt
    der Sync den Grund (nicht erreichbar oder Anmeldung) statt „kein Sicherungsziel“."""
    g = sicherung.geraet_lesen(daten)
    adresse = g["ablage_adresse"] if plattform() in MIT_ADRESSE else ""
    if not adresse or (g["ablage_fehler"] in sicherung.ANMELDUNG_RUHT and not melden):
        return None
    ziel = sicherung.NetzZiel(adresse, schluessel=g["ablage_schluessel"])
    ziel.warten = warten or ziel.warten
    try:
        ziel.sync_namen()
    except sicherung.AnmeldeFehler as e:
        sicherung.geraet_aendern(daten, ablage_fehler=e.grund)
        return ziel if melden else None
    except OSError:
        return ziel if melden else None
    if g["ablage_fehler"]:
        sicherung.geraet_aendern(daten, ablage_fehler="")
    return ziel
