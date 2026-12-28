# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Prüfcode im Prozess der Android-App, nur in der Emulator-APK (Bau mit -Pemulator, EmulatorMessung.java): Er holt den Auftrag vom Rechner,
rechnet mit den Bibliotheken, die die App geladen hat (OpenSSL), und schickt das Ergebnis zurück. Befehl am Rechner: pruef_emulator.py openssl-voll.
Derselbe Code läuft auch am Rechner (Tests): dann prüft er dessen OpenSSL. Nur erfundene Daten, nie die Datenbank der App, keine Lockerung der
Zertifikatsprüfung: Die Test-CA steht nur im Kontext dieses Laufs und wird danach entfernt."""
import base64
import hashlib
import http.client
import json
import os
import re
import shutil
import ssl
import tempfile
import time
import urllib.error
import urllib.request
from datetime import date
from urllib.parse import urlsplit

from daten import aes, signatur, sicherung, sync
from daten.db import Db

AUFTRAG_PFAD, ERGEBNIS_PFAD = "/auftrag", "/ergebnis"      # beim Prüf-Dienst am Rechner (adb reverse), nur http auf 127.0.0.1
FRIST = 20.0                                               # Sekunden je Anfrage
ZERTIFIKAT_GRUND = "zertifikat"                            # AnmeldeFehler.grund der App bei einem nicht vertrauten Zertifikat
BIBLIOTHEKEN = ("libcrypto_python.so", "libssl_python.so")
PROZESS_KARTE = "/proc/self/maps"
KARTE_PFAD = re.compile(r"(/\S+/lib/[^/\s]+/(?:" + "|".join(re.escape(n) for n in BIBLIOTHEKEN) + r"))")
DIENST_FORM = re.compile(r"http://127\.0\.0\.1:\d{1,5}")  # der Prüf-Dienst liegt nur auf der eigenen Schleife (adb reverse), nie auf einer fremden Adresse


def _roh_senden(adresse: str, methode: str, koerper: bytes = None) -> bytes:
    """Eine einfache Anfrage an den Prüf-Dienst (http, 127.0.0.1) ohne die Regeln der App. Fehler: OSError."""
    teile = urlsplit(adresse)
    v = http.client.HTTPConnection(teile.hostname, teile.port, timeout=FRIST)
    try:
        v.request(methode, teile.path, body=koerper, headers={"Content-Type": "application/json"})
        antwort = v.getresponse()
        daten = antwort.read()
        if antwort.status != 200:
            raise OSError(f"Prüf-Dienst antwortet {antwort.status}")
        return daten
    finally:
        v.close()


def _hex(text: str) -> bytes:
    """Bytes aus Hex (Aufträge tragen Binäres als Hex)."""
    return bytes.fromhex(text)


def _befund(name: str, ok: bool, detail: str = "") -> dict:
    """Ein Ergebnis: Name, bestanden oder nicht, Messwert oder Grund."""
    return {"name": name, "ok": bool(ok), "detail": detail}


def pruefe_openssl(auftrag: dict) -> list:
    """Fassung von OpenSSL im Prozess (ssl.OPENSSL_VERSION), gegen die erwartete Fassung des Auftrags (leer: nur melden); dazu, ob die Bibliothek für AES
    und Ed25519 geladen ist (sonst bestünden „verändert“ und „fremd“ nur, weil nichts rechnet)."""
    erwartet = auftrag.get("erwartet_openssl", "")
    fassung = ssl.OPENSSL_VERSION
    return [_befund("openssl-fassung", not erwartet or f"OpenSSL {erwartet} " in fassung + " ", fassung),
            _befund("aes-bibliothek-geladen", aes._lib is not None, str(aes._lib)),
            _befund("ed25519-bibliothek-geladen", signatur.verfuegbar(), str(signatur._lib))]


def pruefe_pbkdf2(auftrag: dict) -> list:
    """PBKDF2-HMAC-SHA-256 (aes.ableiten) gegen bekannte Werte (RFC 7914, RFC 7677-Reihe) und gegen Werte des Rechners."""
    return [_befund(f"pbkdf2-{f['runden']}-runden-{f['laenge']}-byte", aes.ableiten(f["passwort"].encode(), _hex(f["salz"]), f["runden"], f["laenge"]).hex() == f["erwartet"])
            for f in auftrag["pbkdf2"]]


def pruefe_aesgcm(auftrag: dict) -> list:
    """AES-256-GCM: feste Eingaben ergeben genau die erwarteten Bytes (Prüfmarke am Ende); zurück entschlüsselt; ein verändertes Byte wird abgelehnt."""
    aus = []
    for f in auftrag["aesgcm"]:
        schluessel, einmal, klar, kopf, erwartet = (_hex(f[k]) for k in ("schluessel", "einmal", "klar", "kopf", "erwartet"))
        geheim = aes.verschluesseln(schluessel, einmal, klar, kopf)
        aus.append(_befund(f"aesgcm-{f['name']}-verschluesseln", geheim == erwartet))
        aus.append(_befund(f"aesgcm-{f['name']}-entschluesseln", aes.entschluesseln(schluessel, einmal, erwartet, kopf) == klar))
        kaputt = bytes([erwartet[0] ^ 1]) + erwartet[1:]
        try:
            aes.entschluesseln(schluessel, einmal, kaputt, kopf)
            aus.append(_befund(f"aesgcm-{f['name']}-verändert-abgelehnt", False, "nicht abgelehnt"))
        except aes.Ungueltig:
            aus.append(_befund(f"aesgcm-{f['name']}-verändert-abgelehnt", True))
    return aus


def pruefe_ed25519(auftrag: dict) -> list:
    """Ed25519 mit signatur.pruefen (samt Selbsttest davor): jeder Fall des Auftrags (gültig, verändert, fremd) hat sein erwartetes Ergebnis."""
    aus = [_befund("ed25519-selbsttest", signatur.selbsttest())]
    for f in auftrag["ed25519"]:
        ergebnis = signatur.pruefen(_hex(f["schluessel"]), _hex(f["sig"]), _hex(f["nachricht"]))
        aus.append(_befund(f"ed25519-{f['name']}", ergebnis == f["erwartet"], f"erwartet {f['erwartet']}, gerechnet {ergebnis}"))
    return aus


def _auspacken_fehler(roh: bytes, passwort: str) -> str:
    """Text des SicherungFehler beim Öffnen von roh mit passwort; „geöffnet“, wenn es (unerwartet) klappt."""
    try:
        sicherung.auspacken(roh, passwort)
    except sicherung.SicherungFehler as e:
        return str(e)
    return "geöffnet"


def pruefe_sicherung(auftrag: dict, ergebnis: dict) -> list:
    """Die vom Rechner erzeugte verschlüsselte Datei lesen (gleiche Daten, falsches Passwort und eine veränderte Datei werden abgelehnt) und aus den
    Nutzdaten des Auftrags eine eigene Datei erzeugen, die der Rechner liest (ergebnis["sicherung_datei"])."""
    s = auftrag["sicherung"]
    roh = base64.b64decode(s["datei"])
    kopf, nutz = sicherung.auspacken(roh, s["passwort"])
    kaputt = roh[:-1] + bytes([roh[-1] ^ 1])
    salz = os.urandom(16)
    ergebnis["sicherung_datei"] = base64.b64encode(sicherung.packen(base64.b64decode(s["nutzdaten"]), s["art"], sicherung.schluessel_ableiten(s["passwort"], salz), salz, geraet="emulator")).decode()
    return [_befund("sicherung-vom-rechner-gelesen", hashlib.sha256(nutz).hexdigest() == s["sha256"] and kopf["art"] == s["art"]),
            _befund("sicherung-falsches-passwort", _auspacken_fehler(roh, s["passwort"] + "x") == sicherung.FALSCHES_PASSWORT),
            _befund("sicherung-veraendert", _auspacken_fehler(kaputt, s["passwort"]) == sicherung.BESCHAEDIGT)]


def _grund_der_ablehnung(url: str, kontext) -> tuple:
    """Direkter Aufruf mit demselben Kontext wie die App ihn bekommt: -> (verify_code, Meldung) der Zertifikatsprüfung, oder (None, "angenommen" bzw. Fehlertext)."""
    try:
        with urllib.request.urlopen(url, timeout=FRIST, context=kontext):
            return None, "angenommen"
    except urllib.error.URLError as e:
        if isinstance(e.reason, ssl.SSLCertVerificationError):
            return e.reason.verify_code, e.reason.verify_message
        return None, f"{type(e.reason).__name__}: {e.reason}"


def _app_weg(url: str) -> str:
    """Derselbe Weg wie die App (NetzZiel._anfrage): „angenommen“, wenn die Ablage-Liste kam, „abgelehnt“ bei AnmeldeFehler(zertifikat), sonst die Fehlerart."""
    try:
        sicherung.NetzZiel(url, warten=FRIST).sync_namen()
        return "angenommen"
    except sicherung.AnmeldeFehler as e:
        return "abgelehnt" if e.grund == ZERTIFIKAT_GRUND else f"AnmeldeFehler {e.grund}"
    except OSError as e:
        return f"{type(e).__name__}: {e}"


def pruefe_tls(auftrag: dict) -> list:
    """TLS als Client auf dem Weg der App: Der Standard-Kontext von urllib (ssl._create_default_https_context) gilt nur in diesem Lauf mit der Test-CA
    des Auftrags zusätzlich. Je Fall: die App (NetzZiel) und der Grund der Prüfung (verify_code) müssen dem Auftrag entsprechen."""
    tls = auftrag["tls"]
    kontext = ssl.create_default_context(cadata=tls["ca"])
    ersetzt = ssl._create_default_https_context
    ssl._create_default_https_context = lambda: kontext
    try:
        aus = []
        for f in tls["faelle"]:
            weg, (code, meldung) = _app_weg(f["url"]), _grund_der_ablehnung(f["url"], kontext)
            aus.append(_befund(f"tls-{f['name']}", weg == f["erwartet"] and code in f["codes"], f"App: {weg}; verify_code {code}: {meldung}"))
        return aus
    finally:
        ssl._create_default_https_context = ersetzt


def _tag_zeile(daten: dict) -> tuple:
    """(Datum, Minuten Homeoffice, Minuten Büro, Art, Notiz) eines erfundenen Tages aus dem Auftrag."""
    return date.fromisoformat(daten["datum"]), daten["ho"], daten["dst"], "", daten["notiz"]


def pruefe_sync(auftrag: dict, ergebnis: dict) -> list:
    """Synchronisieren der App-Daten gegen die Ablage des Rechners mit erfundenen Tagen in einer Wegwerf-Datenbank (nicht der der App): Der Tag des
    Rechners kommt an, der eigene Tag geht hinaus (der Rechner prüft ihn danach)."""
    s = auftrag["sync"]
    ordner = tempfile.mkdtemp(prefix="emulator-sync-")
    try:
        db = Db(os.path.join(ordner, "zeiterfassung.db"), sicherung.geraet_lesen(ordner)["geraet"])
        sicherung.passwort_setzen(ordner, s["passwort"])
        db.tag_setzen(*_tag_zeile(s["tag_geraet"]))
        r = sync.synchronisieren(db, ordner, sicherung.NetzZiel(s["adresse"], warten=FRIST), s["passwort"])
        fremd = s["tag_rechner"]
        gesehen = {t.datum.isoformat(): (t.ho, t.dst, t.notiz) for t in db.tage_alle()}
        ergebnis["sync"] = {"ok": bool(r.get("ok")), "fehler": r.get("fehler", "")}
        return [_befund("sync-ok", r.get("ok"), str(r.get("fehler") or "")),
                _befund("sync-tag-des-rechners-angekommen", gesehen.get(fremd["datum"]) == (fremd["ho"], fremd["dst"], fremd["notiz"]), str(gesehen))]
    finally:
        shutil.rmtree(ordner, ignore_errors=True)


def geladene_bibliotheken() -> dict:
    """Die OpenSSL-Bibliotheken dieses Prozesses (aus /proc/self/maps): {Name: {"pfad", "sha256"}}. Leer, wo es die Datei nicht gibt (Rechner)."""
    try:
        with open(PROZESS_KARTE, encoding="utf-8") as f:
            pfade = {os.path.basename(p): p for p in KARTE_PFAD.findall(f.read())}
    except OSError:
        return {}
    return {n: {"pfad": p, "sha256": hashlib.sha256(open(p, "rb").read()).hexdigest()} for n, p in pfade.items()}


def _sicher(name: str, pruefung, *args) -> list:
    """Führt eine Prüfung aus; ein Fehler (auch ein Absturz in der Bibliothek, der Python noch erreicht) wird zum Befund statt zum Abbruch."""
    try:
        return pruefung(*args)
    except Exception as e:                                  # der Lauf soll alle Prüfungen zeigen, nicht bei der ersten enden
        return [_befund(name, False, f"{type(e).__name__}: {e}")]


def ausfuehren(auftrag: dict) -> dict:
    """Alle Prüfungen des Auftrags -> Ergebnis {"version", "bibliotheken", "pruefungen", "sicherung_datei", "sync", "sekunden"}."""
    start = time.monotonic()
    ergebnis = {"version": ssl.OPENSSL_VERSION, "bibliotheken": geladene_bibliotheken(), "pruefungen": []}
    for name, pruefung, args in (("openssl", pruefe_openssl, (auftrag,)), ("pbkdf2", pruefe_pbkdf2, (auftrag,)), ("aesgcm", pruefe_aesgcm, (auftrag,)),
                                 ("ed25519", pruefe_ed25519, (auftrag,)), ("sicherung", pruefe_sicherung, (auftrag, ergebnis)),
                                 ("tls", pruefe_tls, (auftrag,)), ("sync", pruefe_sync, (auftrag, ergebnis))):
        ergebnis["pruefungen"] += _sicher(name, pruefung, *args)
    ergebnis["sekunden"] = round(time.monotonic() - start, 1)
    return ergebnis


def laufen(dienst: str) -> str:
    """Einstieg der Emulator-APK: holt den Auftrag von http://127.0.0.1:<Anschluss> (dienst), prüft, schickt das Ergebnis zurück -> Kurzfassung für die
    Ausgabe von „am instrument“. Fehler (Dienst nicht erreichbar) kommen als Text zurück, damit der Lauf nie hängt."""
    if not DIENST_FORM.fullmatch(dienst):
        return f"FEHLER Dienst muss http://127.0.0.1:<Port> sein, nicht {dienst[:60]!r}"
    try:
        ergebnis = ausfuehren(json.loads(_roh_senden(dienst + AUFTRAG_PFAD, "GET")))
        _roh_senden(dienst + ERGEBNIS_PFAD, "POST", json.dumps(ergebnis).encode())
    except Exception as e:                                  # Rückgabe an den Aufrufer, kein Absturz der Instrumentation
        return f"FEHLER {type(e).__name__}: {e}"
    schlecht = [p["name"] for p in ergebnis["pruefungen"] if not p["ok"]]
    return f"{len(ergebnis['pruefungen'])} Prüfungen, {len(schlecht)} Befunde {schlecht}, {ergebnis['version']}"
