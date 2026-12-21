# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gemeinsame Bausteine der Routen (aus server.py geschnitten, Runde 1.4): Fehler mit Status, Plattform der Fassung, Prüfung von
Datum, Jahr, Zahl und Text, dazu der Merker NICHT_ZUSTAENDIG. Enthält keine Routen; server.py und alle routen_*.py binden es ein."""
import base64
import binascii
import os
import re
import threading
from datetime import date

import urheber
from daten import update
from daten.konfig import plattform  # noqa: F401  seit 01.12.2026 in konfig (auch sync.py braucht sie), hier für die Routen
from kern.regeln import JAHR_MAX, JAHR_MIN

MIT_ADRESSE = ("desktop", "android")                       # Fassungen, die den eigenen Server direkt ansprechen (auch über IP und Port ohne https, z. B. im VPN)
MIT_UPDATE_PRUEFUNG = ("desktop", "android")               # die Windows- und die Android-App fragen nach einer neuen Version (CLAUDE.md, Ausnahme „Update-Prüfung“), der Server nur für Admins
ADMIN_KOPF = "X-Zeiterfassung-Admin"                        # "1": die Person ist Admin; setzt nur der Anmeldedienst (wie anmeldedienst.ADMIN_KOPF), aus dem Browser verwirft er ihn
ANMELDEDIENST = "HO_ANMELDEDIENST"                          # Umgebung "1": dieser Dienst gehört einer Person hinter dem Anmeldedienst (anmeldedienst.umgebung)
SERVER_ADMIN = threading.Event()                            # Server: der Anmeldedienst hat diesen Dienst als Admin gemeldet; nur dann fragt die Automatik
OHNE_UPDATE = "HO_OHNE_UPDATE"                              # Umgebung "1": Prüflauf (Tests, Design-Prüfung, Testserver, Ablauf-Prüfung), nie bei GitHub fragen
NUR_AM_RECHNER = "Das stellst du am Rechner ein, in der App dort."     # Meldung an der freigegebenen Oberfläche (8794)
NICHT_ADMIN = "Das darf nur ein Admin."                                  # Server: Update-Prüfung schalten


DATUM_FORM = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")   # nur ASCII-Ziffern


class Fehler(Exception):
    """Eingabefehler mit Status (Vorgabe 400); der Text geht als Meldung an die Person. kennung: feste Kennung neben dem Text („kennung“ in der
    Antwort), an der ein Gerät den Fall erkennt, ohne den Wortlaut zu vergleichen (leer: keine). zusatz: weitere Felder der Antwort, nur geprüfte
    Werte und feste Texte, nie Eingaben (None: keine)."""
    def __init__(self, text, status=400, kennung="", zusatz=None):
        """Merkt sich den Meldetext, den HTTP-Status, die Kennung und die weiteren Felder."""
        super().__init__(text)
        self.status, self.kennung, self.zusatz = status, kennung, zusatz or {}


def _datum(text):
    """Wandelt JJJJ-MM-TT in ein Datum; Fehler 400 bei falschem Format (auch 20260101, Wochendatum oder eine Zahl: fromisoformat nähme sie an,
    die Meldung verspricht JJJJ-MM-TT) oder Jahr außerhalb des erlaubten Bereichs."""
    try:
        if not isinstance(text, str) or not DATUM_FORM.fullmatch(text):
            raise ValueError
        d = date.fromisoformat(text)
    except ValueError:
        raise Fehler("Ungültiges Datum (erwartet JJJJ-MM-TT)")
    if not JAHR_MIN <= d.year <= JAHR_MAX:
        raise Fehler(f"Datum außerhalb von {JAHR_MIN} bis {JAHR_MAX}")
    return d


def _jahr(wert):
    """Wandelt den Wert in ein Jahr im erlaubten Bereich; Fehler 400 sonst."""
    try:
        j = int(wert)
    except (TypeError, ValueError):
        raise Fehler("Jahr fehlt oder ist keine Zahl")
    if not JAHR_MIN <= j <= JAHR_MAX:
        raise Fehler(f"Jahr {JAHR_MIN} bis {JAHR_MAX}")
    return j


def _zahl(text, name):
    """Liest eine Kommazahl (auch mit Komma); Fehler 400, wenn es keine endliche Zahl ist. „name“ steht in der Meldung."""
    try:
        z = float(str(text).replace(",", "."))
    except ValueError:
        raise Fehler(f"{name}: keine Zahl")
    if z != z or z in (float("inf"), float("-inf")):
        raise Fehler(f"{name}: keine Zahl")
    return z


def _ganze_zahl(wert, name: str) -> int:
    """Eine ganze Zahl der Anfrage (auch als Text); Kommazahlen, ja/nein, Listen und Objekte sind Eingabefehler."""
    if isinstance(wert, float) and wert.is_integer():
        wert = int(wert)
    if isinstance(wert, bool) or not isinstance(wert, (int, str)):
        raise Fehler(f"{name}: ganze Zahl erwartet")
    try:
        return int(wert)
    except ValueError:
        raise Fehler(f"{name}: ganze Zahl erwartet")


def _text(wert, name: str) -> str:
    """Ein Textfeld der Anfrage: fehlend oder null gilt als leer, alles andere als Text ist ein Eingabefehler (kein interner Fehler)."""
    if wert is None:
        return ""
    if not isinstance(wert, str):
        raise Fehler(f"{name}: Text erwartet")
    return wert


def base64_lesen(wert, name: str) -> bytes:
    """Ein Base64-Feld der Anfrage (Datei) -> Bytes; fehlend gilt als leer. Fehler 400 „<name>: Datei als Base64 erwartet“ bei Nicht-Text oder kaputtem Base64."""
    try:
        return base64.b64decode(_text(wert, name), validate=True)
    except (binascii.Error, ValueError, Fehler):
        raise Fehler(f"{name}: Datei als Base64 erwartet")


NICHT_ZUSTAENDIG = object()                 # Antwort einer Routen-Gruppe „gehört nicht zu mir“; None heißt „schon gesendet“


def update_gesperrt() -> bool:
    """Darf diese Fassung gerade nicht bei GitHub fragen? Prüfläufe (Umgebung OHNE_UPDATE "1") nie, die Prüfversion nur gegen den lokalen
    Prüf-Spiegel (update.spiegel_aktiv): Ihre Nummer liegt sonst über jedem Release, ein Hinweis käme nie. Gilt für die Automatik und den Knopf."""
    return os.environ.get(OHNE_UPDATE) == "1" or (urheber.VERSION == urheber.PRUEFVERSION and not update.spiegel_aktiv())
