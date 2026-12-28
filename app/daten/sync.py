# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Synchronisieren zwischen Geräten (Handy, Desktop) ohne eigenen Server: Jedes Gerät legt seinen ganzen Stand verschlüsselt als eine Datei
„abgleich-<Gerätekennung>.zsich“ in den gemeinsamen Cloud-Ordner und liest die Dateien der anderen Geräte. Umschlag und Ziele: sicherung.py.

Zusammenführen (je Tag und je Einstellung, Speicher: Db.saetze):
- Jeder Eintrag trägt Änderungszeit, Gerät und eine Fassung (je Gerät ein Zähler, der bei jeder Änderung auf diesem Gerät steigt).
- Kennt ein Eintrag alle Änderungen des anderen (seine Fassung ist überall mindestens so hoch), ist er der neuere und gewinnt.
- Haben beide Geräte denselben Eintrag geändert, ohne die Änderung des anderen zu kennen, ist das ein Konflikt: Der eigene Eintrag bleibt,
  der fremde kommt in die Konfliktliste, die Person entscheidet. Nichts wird still überschrieben. Die Uhrzeit dient nur als Vorschlag („neuer“).
- Gleicher Inhalt auf beiden Seiten ist nie ein Konflikt. Gelöschtes bleibt als Markierung erhalten und wird wie eine Änderung behandelt.
- Übertragen werden nur Eingaben. Alle Rechenwerte (Quote, Konten, Gleitzeit) rechnet jedes Gerät nach dem Synchronisieren neu."""
import bisect
import hashlib
import json
import os
import re
import sqlite3
import sys
import threading
import time
from datetime import date, datetime, timedelta, timezone

from daten import konfig
from daten import protokoll
from daten import sicherung
from daten import stempel
from daten import update
import urheber
from daten.db import ABSCHNITTE_MAX, SAMMEL, STAND_GERAETE_MAX, fassung_kuerzen, KOPIEN_BEHALTEN, SICHERUNG_ORDNER_RECHTE, alte_kopien_loeschen, SYNC_META, ABSCHNITT_FELDER, ABSCHNITTE, EINTRAEGE_SCHLUESSEL, ANSPAREN_AUTO_META, JAHRESWECHSEL_META, KAPPUNG_UEBERNAHME_META, PRUEFEN_IGNORIERT_META, RESTURLAUB_BEHALTEN_META, ZUTUN_AUS_META, ZUTUN_SPAETER_META, NACHWEIS_FELDER, NACHWEIS_META, NACHWEIS_VORSILBE, PROFILE_ALT, TAG_FELDER, ZAEHLER_AB_MAX, meta_eintrag_gueltig, vereinen
from kern.regeln import ABSCHNITT_ARTEN, ARTEN, befreit_gueltig, DIENSTBEFREIUNG, BUERO_TAGE_MAX, JAHR_MAX, JAHR_MIN, NOTIZ_MAX, STEUERZEICHEN, URLAUB_MAX, WOCHENSTUNDEN_MAX, WT, notiz_bereinigen, tageszeit_gueltig, uhrzeiten_gueltig, zahl_gueltig
from kern.zeit import fmt_hhmm as _hhmm

VERMERK_ALT = ("vermerk", "geprueft")                         # Felder am Tag bis 26.11.2026 (Format 5 bis 8), heute ohne Bedeutung
PROFIL_TEXT_MAX = konfig.PROFIL_DATEI_MAX                     # ein eigenes Profil als Text: höchstens so lang wie eine Profil-Datei
# 2 seit 18.11.2026: eigene Profile wandern mit (Sammelsatz); 3 seit dem Review am selben Tag: je Profil ein Satz. Ältere Geräte melden „bitte aktualisieren“.
# Format 4 seit 18.11.2026: Annahme für den Monat (buero_pro_woche_monat).
# Bei jedem neuen erlaubten Regelwert hochzählen: Ältere Geräte reichen ihn zwar weiter (konfig.UNBEKANNT), zeigen und rechnen aber mit der Voreinstellung.
# 5: Tag-Arten sonderurlaub_tag und kind_krank, Abschnitt-Feld tagesminuten, Namen der eigenen freien Tage, Einstellung startwerte, Regeln kind_krank_max, feiertage_eigen, feiertage_aus
# (dazu Vermerk und geprüft am Tag, der beim Ansparen gemerkte automatische Übertrag ansparen_auto_<Vorjahr>). Dateien bis Format 4 ohne die neuen Felder gelten weiter: fehlende Felder sind leer.
# 6 seit 23.11.2026: Unterschrift des Monatsnachweises (nachweis_ort, _datum, _zweite, _vorgesetzt). Release v20261122.1619 schreibt Format 5 und würde
# die ganze Datei wegen der unbekannten Schlüssel als ungültig ablehnen; mit 6 meldet es „bitte aktualisieren“.
# 7 seit 23.11.2026 (ein Release, mehrere Neuerungen): „Resturlaub behalten“ je Jahr (resturlaub_behalten_<Jahr>) und Kappung der Gleitzeit (Regeln gleitzeit_kappung, kappung_stichtag, kappung_grenze_min, kappung_ab_jahr; Übernahme kappung_uebernahme_<Jahr>); Zusatzurlaub (Regeln zusatzurlaub_art, zusatzurlaub_tage); Dienstverhältnis „Eigene Frist“ (Wert eigen, Regeln resturlaub_frist, resturlaub_ansparen); Format 6 lehnte die unbekannten Schlüssel ab. Dazu (im selben,
# noch nicht veröffentlichten Format 7) Hinweis-Grenzen 0 = kein Hinweis mit der Kennung zutun_saldo_null_aus: Ältere Geräte meinten mit Minus 0 „wie Plus“,
# konfig._saldo_minus_alt stellt ihre Regeln beim Lesen um; Format 6 und älter lesen keine Datei mit Format 7, sehen also nie eine neue 0.
# Bewusst ohne Formatsprung (24.11.2026): Regel stempel_mitternacht. Ältere Geräte reichen sie weiter und prüfen die Stempeluhr wie bisher (über Mitternacht);
# betrifft nur die Prüfung beim Gehen, keine Rechenwerte.
# Ebenso ohne Formatsprung (29.11.2026): Regel gehen_hinweis_regelzeit; ältere Geräte reichen sie weiter und fragen nur nicht nach dem Ende der Regelarbeitszeit.
# Ebenso ohne Formatsprung (24.12.2026): Modul gehen_vergessen in module_aus; ältere Geräte übergehen den unbekannten Namen still (konfig._module_aus) und fragen weiter.
# Ebenso ohne Formatsprung (16.12.2026): Kennung modul_monatsnachweis_nur_buero (konfig.MONATSNACHWEIS_UMGESTELLT); ältere Geräte reichen sie weiter, nur die Sichtbarkeit des Moduls hängt daran.
# Regeln eines älteren Geräts ohne die Kennung bekommen beim Zusammenführen Kennung und Schalter aus den eigenen (konfig.umstellung_uebernehmen).
# 8 seit 25.11.2026: Einträge je Tag (eintraege_<Datum>, Kommen–Gehen-Blöcke der Stempeluhr und des Formulars). Release 20261125.0025 (Format 7) lehnte
# den unbekannten Schlüssel ab; mit 8 meldet es „bitte aktualisieren“. Ältere Dateien ohne die Einträge gelten weiter (die Tage zeigen dann eine Zeile).
# 9 seit 29.11.2026: Regel elternzeit_kuerzen (Urlaub bei Elternzeit kürzen). Sie ändert den Urlaubsanspruch; ein Gerät mit Format 8 rechnete still
# ungekürzt weiter, mit 9 meldet es „bitte aktualisieren“.
# Bewusst ohne Formatsprung (01.12.2026): Feld „angaben“ neben „saetze“ (eigener Name, Fassung, Gerät grob für die Liste der Geräte). Es ändert keine
# Rechenwerte; paket_lesen bis Format 9 liest nur „format“ und „saetze“ und übersieht es. Dateien ohne das Feld zeigen „Gerät mit älterer App-Version“.
# 10 seit 01.12.2026: ignorierte Befunde von „Daten prüfen“ (pruefen_ignoriert_<Schlüssel>). Format 9 lehnte den unbekannten Schlüssel ab;
# mit 10 meldet es „bitte aktualisieren“.
# 11 seit 02.12.2026: Pause von Hand ausdrücklich 0 in den Einträgen je Tag (regeln.PAUSE_AUS = −1, keine Pflichtpause für diesen Eintrag). Format 10
# verwarf solche Einträge still, zeigte den Tag als eine Zeile und rechnete beim nächsten „Gehen“ die Pflichtpause wieder ein; mit 11 meldet es
# „bitte aktualisieren“. Gespeicherte 0 bleibt „leer = Regel“, alte Daten brauchen keine Umstellung.
# 12 seit 09.12.2026: Dienstbefreiung (Tag-Art dienstbefreiung_tag, Tag-Feld befreit = Minuten stundenweise). Format 11 lehnte die unbekannte Art
# und das Feld ab; mit 12 meldet es „bitte aktualisieren“. Dateien bis Format 11 ohne das Feld gelten weiter (befreit 0).
# 13 seit 16.12.2026: die laufende Stempeluhr (stempel_laufend), die beim Zusammenführen verdrängte Uhr (stempel_verworfen) und der Pause-Merker
# (stempel_pause). Vorher wanderte die Uhr nie, erst nach „Gehen“ der gebuchte Tag. Format 12 lehnte die unbekannten Schlüssel ab; mit 13 meldet es
# „bitte aktualisieren“. Dateien bis Format 12 ohne die Sätze gelten weiter (keine Uhr von dort). Im selben, noch nicht veröffentlichten Format 13
# „Zu tun“ › Ausblenden (zutun_aus_<Kennung> = "1", zutun_spaeter_<Kennung> = Datum bis); vorher lag beides nur im Browser-Speicher eines Geräts.
# Die Uhr trägt eine Kennung je Kommen, der Stopp die Kennung der Uhr, die er beendet ({beendet}); Sätze ohne Kennung bleiben lesbar.
# 14 seit 26.12.2026: Der Anspruch eines Jahres darf leer sein (null = Regel „Urlaubstage pro Jahr“). Format 13 lehnte die ganze Datei als ungültig
# ab; mit 14 meldet es „bitte aktualisieren“. Nur eine Datei mit einem leeren Anspruch trägt die 14 (_dateiformat): Alle anderen gleichen Format 13,
# und ältere Geräte warten nur, wenn es nötig ist.
FORMAT = 14
FORMAT_OHNE_LEEREN_ANSPRUCH = 13
MAX_SAETZE = 200_000
KONFIG_MAX = konfig.KONFIG_TEXT_MAX                         # Zeichen der Regeln; dieselbe Grenze prüft schon konfig.speichern
FASSUNG_MAX = 10 ** 9                                       # höchster Zähler in einer fremden Datei
FASSUNG_RAND = ZAEHLER_AB_MAX                              # eigener Zähler darüber: nicht übernehmen, sonst zählt dieses Gerät über FASSUNG_MAX und seine Datei gilt überall als ungültig
GERAET = re.compile(r"[0-9a-z]{1,32}")
HIER, DORT = "hier", "dort"
SICHERUNG_LOKAL = ("Die Sicherung vor dem Synchronisieren ließ sich auf diesem Gerät nicht anlegen (Speicher voll oder keine Schreibrechte "
                   "im Ordner „sicherung“). Es wurde nichts übernommen.")
UNGUELTIG = "Die Sync-Datei eines anderen Geräts ist ungültig und wurde nicht übernommen."
ZU_NEU = "Ein anderes Gerät benutzt eine neuere Version der App. Bitte die App auf diesem Gerät aktualisieren."
GERAET_UNBEKANNT = "Dieses Gerät ist beim Synchronisieren nicht (mehr) dabei."
EIGENES_GERAET = "Dieses Gerät selbst lässt sich nicht entfernen. Zum Aufhören das Synchronisieren unter Module abschalten."
HINKT_AB = timedelta(days=1)                                # so lange hält dieses Gerät eine Änderung, die ein anderes nicht hat: „hinkt hinterher“ (Karte „Stand der Geräte“)
VERALTET_TAGE = 30                                          # so lange nichts geschrieben: Vorschlag, das Gerät zu entfernen (Neuinstallation, verloren)
ZEIT_FORM = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")    # Zeitpunkt im Kopf einer Sync-Datei (packen, „erstellt“)
GERAET_NAME_MAX = 40                                        # Zeichen für eigenen Namen und Gerät grob in der Liste der Geräte
FASSUNGEN = ("android", "desktop", "browser", "server")     # Wert „fassung“ in den Angaben (konfig.plattform); die Oberfläche nennt sie Android-App usw.
WINDOWS = "Windows"                                         # Gerät grob der Windows-App
NAME_ZU_LANG = f"Der Name darf höchstens {GERAET_NAME_MAX} Zeichen haben."
NAME_ZEICHEN = "Der Name darf keine Steuerzeichen oder Zeilenumbrüche enthalten."
# Browser und System grob aus dem User-Agent der Web-App: erster Treffer gilt (Edge und Opera tragen auch „Chrome“, Chrome auch „Safari“)
UA_BROWSER = (("Edg/", "Edge"), ("EdgA/", "Edge"), ("EdgiOS/", "Edge"), ("OPR/", "Opera"), ("Firefox/", "Firefox"), ("FxiOS", "Firefox"), ("CriOS", "Chrome"), ("Chrome/", "Chrome"), ("Safari/", "Safari"))
# shortcut: Ein iPad mit Desktop-Ansicht meldet „Macintosh“ und erscheint als Mac; genauer nur mit navigator.maxTouchPoints, das der Kern-Worker nicht hat.
UA_SYSTEM = (("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android"), ("Windows", "Windows"), ("CrOS", "ChromeOS"), ("Macintosh", "Mac"), ("Linux", "Linux"))
PASSWORT_FALSCH = "Das Passwort passt nicht zur Sync-Datei eines anderen Geräts. Bitte das Passwort eingeben, das dort festgelegt ist."


class SyncFehler(konfig.Meldung):
    """Fehler mit einem Text für die Oberfläche."""


SYNC_FEHLER = "Das Synchronisieren ist fehlgeschlagen (Details im Protokoll der App)."


def fehlertext(e: ValueError) -> str:
    """Text für den Stand des Synchronisierens (Oberfläche): eine eigene Meldung unverändert, sonst SYNC_FEHLER; Einzelheiten nur ins Protokoll."""
    if isinstance(e, konfig.Meldung):
        return str(e)
    protokoll.melden("sync " + type(e).__name__, f"Synchronisieren: {protokoll.fehler_text(e)}")
    return SYNC_FEHLER


class ProfilUngueltig(ValueError):
    """Ein eigenes Profil aus der Datei eines anderen Geräts passt nicht (z. B. ein Wert, den erst eine neuere Version kennt).
    Nur dieses Profil wird übersprungen, der Rest der Datei gilt."""


# ---- Fassungen vergleichen

def vergleichen(a: dict, b: dict, lebende: frozenset = None) -> str:
    """„gleich“, „a“ (a kennt alles aus b und mehr), „b“ oder „getrennt“ (beide haben Änderungen, die der andere nicht kennt).
    lebende: Kennungen der Geräte mit frischer Sync-Datei samt diesem (None = unbekannt); nur die anderen deckt SAMMEL (_vorn)."""
    a_vorn, b_vorn = _vorn(a, b, lebende), _vorn(b, a, lebende)
    return "getrennt" if a_vorn and b_vorn else "a" if a_vorn else "b" if b_vorn else "gleich"


def _vorn(x: dict, y: dict, lebende) -> bool:
    """Kennt x eine Änderung, die y nicht kennt? Fehlt in y die Kennung eines Geräts ohne frische Sync-Datei (entfernt, abgemeldet, veraltet),
    deckt sie SAMMEL in y bis zu seinem Zähler (db.fassung_kuerzen hat sie dort zusammengelegt); sonst hielte jedes Gerät, das sie noch einzeln
    trägt, jede spätere Änderung für einen Konflikt. Lebende Geräte deckt SAMMEL nie, ohne Wissen über sie (None) gar keins.
    shortcut: Ein Gerät, das nur an einem Ziel synchronisiert, das dieses Gerät nicht nutzt, gilt hier als nicht lebend: Liegt sein Zähler unter
    SAMMEL, gilt seine Änderung an einem Eintrag mit über 64 Kennungen als bekannt. Erst ändern, wenn das auffällt."""
    if lebende is None:
        return any(n > y.get(g, 0) for g, n in x.items())
    sammel = y.get(SAMMEL, 0)
    return any(n > y.get(g, 0) and not (g not in lebende and g not in y and g != SAMMEL and n <= sammel) for g, n in x.items())


def _inhalt(s: dict):
    """Vergleichstext des Werts eines Eintrags (None bei gelöscht); zwei Einträge mit gleichem Inhalt sind nie ein Konflikt."""
    return None if s["wert"] is None else json.dumps(s["wert"], sort_keys=True)


# ---- Prüfen, was von einem anderen Gerät kommt (die Datei ist verschlüsselt und geprüft, ihr Inhalt wird trotzdem nicht blind übernommen)

def _tag(text) -> str:
    """Prüft ein Datum „JJJJ-MM-TT“ (Jahr im erlaubten Bereich, genau diese Schreibweise). ValueError, sonst Rückgabe des Texts."""
    d = date.fromisoformat(text)
    if not isinstance(text, str) or not JAHR_MIN <= d.year <= JAHR_MAX or d.isoformat() != text:
        raise ValueError("Datum")
    return text


def _jahr(text) -> str:
    """Prüft ein Jahr als Text aus Ziffern im erlaubten Bereich. ValueError, sonst Rückgabe des Texts."""
    if not isinstance(text, str) or not text.isascii() or not text.isdigit() or not JAHR_MIN <= int(text) <= JAHR_MAX or str(int(text)) != text:
        raise ValueError("Jahr")
    return text


def _zahl(w, von, bis, leer=False):
    """Prüft eine Zahl zwischen von und bis (mit leer=True ist None erlaubt). ValueError, sonst Rückgabe."""
    if w is None and leer:
        return None
    if not zahl_gueltig(w, von, bis):
        raise ValueError("Zahl")
    return w


def _ganz(w, von, bis) -> int:
    """Prüft eine ganze Zahl (kein bool) zwischen von und bis. ValueError, sonst Rückgabe."""
    if isinstance(w, bool) or not isinstance(w, int) or not von <= w <= bis:
        raise ValueError("ganze Zahl")
    return w


def _text(w, laenge) -> str:
    """Prüft einen Text (höchstens laenge Zeichen, keine Steuerzeichen). ValueError, sonst Rückgabe."""
    if not isinstance(w, str) or len(w) > laenge or STEUERZEICHEN.search(w):
        raise ValueError("Text")
    return w


def _felder(w, namen) -> dict:
    """Prüft, dass w ein Wörterbuch mit genau diesen Feldnamen ist. ValueError, sonst Rückgabe."""
    if not isinstance(w, dict) or set(w) != set(namen):
        raise ValueError("Felder")
    return w


def _wert_tag(schluessel, w):
    """Prüft und bereinigt den Wert eines Tages aus einer fremden Datei. Alte Fassungen ohne Kommen/Gehen/Pause werden ergänzt. ValueError bei Verstößen."""
    _tag(schluessel)
    if isinstance(w, dict) and not {"kommen", "gehen", "pause"} & set(w):
        w = {**w, "kommen": -1, "gehen": -1, "pause": 0}       # Gerät mit einer Fassung vor Kommen/Gehen/Pause
    if isinstance(w, dict):
        w = {k: v for k, v in w.items() if k not in VERMERK_ALT}   # Gerät mit Format 5 bis 8: Vermerk und geprüft fallen still weg
        w = {"befreit": 0, **w}                                   # Gerät mit Format bis 11: ohne stundenweise Dienstbefreiung
    _felder(w, TAG_FELDER)
    if w["art"] not in ARTEN or (w["konto"] and not JAHR_MIN <= _ganz(w["konto"], 0, JAHR_MAX)):
        raise ValueError("Tag")
    if w["attest"] != "":
        _tag(w["attest"])
    if not tageszeit_gueltig(w["ho"], w["dst"], w["art"]) or not uhrzeiten_gueltig(w["kommen"], w["gehen"], w["pause"]) or not befreit_gueltig(w["befreit"]):
        raise ValueError("Tag")
    notiz = notiz_bereinigen(w["notiz"]) if isinstance(w["notiz"], str) else w["notiz"]   # alte Anmerkungen aus dem Import mit Zeilenumbruch: bereinigen statt die Datei abzulehnen
    return {"ho": w["ho"], "dst": w["dst"], "art": w["art"], "notiz": _text(notiz, NOTIZ_MAX), "konto": _ganz(w["konto"], 0, JAHR_MAX),
            "attest": w["attest"], "freigabe": _ganz(w["freigabe"], 0, 1), "kommen": w["kommen"], "gehen": w["gehen"], "pause": w["pause"],
            "befreit": w["befreit"]}


def _wert_jahr(schluessel, w):
    """Prüft und bereinigt den Urlaubs-Eintrag eines Jahres (Anspruch, None = Regel, eigene freie Tage, Übertrag). ValueError bei Verstößen.
    Eigene freie Tage: Texte (bis Format 4, Name "") oder {datum, name}; Ergebnis immer Objekte nach Datum (R4b)."""
    _jahr(schluessel)
    _felder(w, ("anspruch", "eigene_frei", "uebertrag"))
    if not isinstance(w["eigene_frei"], list) or len(w["eigene_frei"]) > 366:
        raise ValueError("freie Tage")
    return {"anspruch": None if w["anspruch"] is None else float(_zahl(w["anspruch"], 0, URLAUB_MAX)), "eigene_frei": sorted((_frei_tag(x) for x in w["eigene_frei"]), key=lambda x: x["datum"]),
            "uebertrag": None if w["uebertrag"] is None else float(_zahl(w["uebertrag"], -URLAUB_MAX, URLAUB_MAX))}


def _frei_tag(x) -> dict:
    """Ein eigener freier Tag: Datumstext oder {datum, name} (Name bis konfig.FEIERTAG_NAME_MAX Zeichen, ohne Steuerzeichen; Zeichen, die erst seit
    14.12.2026 als Steuerzeichen gelten, werden bereinigt: alte Stände konnten sie speichern). ValueError sonst."""
    if isinstance(x, str):
        return {"datum": _tag(x), "name": ""}
    _felder(x, ("datum", "name"))
    name = konfig.steuerzeichen_alt_bereinigen(x["name"]) if isinstance(x["name"], str) else x["name"]
    return {"datum": _tag(x["datum"]), "name": _text(name, konfig.FEIERTAG_NAME_MAX)}


def _wert_konto(schluessel, w):
    """Prüft und bereinigt ein Konto für angesparten Urlaub (Tage). ValueError bei Verstößen."""
    _jahr(schluessel)
    return {"tage": float(_zahl(_felder(w, ("tage",))["tage"], 0, URLAUB_MAX))}


def _profil_pruefen(v) -> None:
    """Ein eigenes Profil aus der Datei eines anderen Geräts (Text wie konfig.profil_text): geprüft wie beim Lesen. ProfilUngueltig bei Verstößen."""
    try:
        if not isinstance(v, str) or len(v) > PROFIL_TEXT_MAX:
            raise ValueError("Profil")
        konfig.profil_lesen(v)                               # KonfigFehler ist ein ValueError
    except (ValueError, TypeError, RecursionError):
        raise ProfilUngueltig("Profil")


# Sätze der Stempeluhr (Format 13): nur hier geprüft, nicht beim Wiederherstellen (dort beendet _eingespielt_umstellen die Uhr, ein alter Pause-Merker
# liest _pause_offen ohnehin vorsichtig); sonst lehnte ein kaputter Merker die ganze Sicherung ab
UHR_PRUEFEN = {stempel.UHR_META: stempel.satz_gueltig, stempel.VERWORFEN_META: stempel.verworfen_text_gueltig, stempel.PAUSE_META: stempel.pause_text_gueltig}


def _wert_meta(schluessel, w):
    """Prüft und bereinigt eine Einstellung (Regeln, Startstände, Familientage, Büro-Tage). ValueError bei Verstößen."""
    if not isinstance(schluessel, str) or not SYNC_META.fullmatch(schluessel):
        raise ValueError("Einstellung")
    v = _felder(w, ("v",))["v"]
    if schluessel == "konfig":
        if not isinstance(v, str) or len(v) > KONFIG_MAX or not isinstance(json.loads(v), dict):
            raise ValueError("Regeln")
        return {"v": v}
    if schluessel.startswith(konfig.PROFIL_VORSILBE):
        _profil_pruefen(v)
        return {"v": v}                                      # unverändert: Felder einer neueren Version gehen nicht verloren
    if schluessel == konfig.STARTWERTE:                      # vor _text(v, 40): der JSON-Text ist länger
        konfig.startwerte_lesen(v)                           # KonfigFehler ist ein ValueError
        return {"v": v}
    if NACHWEIS_META.fullmatch(schluessel) and isinstance(v, str):
        v = konfig.steuerzeichen_alt_bereinigen(v)           # alte Stände konnten diese Zeichen speichern: bereinigen statt dauerhaft ablehnen
    if not meta_eintrag_gueltig(schluessel, v):              # Kopf des Monatsnachweises und Jahreswechsel-Merker: dieselbe Regel wie beim Wiederherstellen
        raise ValueError("Einstellung")
    if NACHWEIS_META.fullmatch(schluessel) or EINTRAEGE_SCHLUESSEL.fullmatch(schluessel):   # vor _text(v, 40): Kopf und Einträge sind länger
        return {"v": v}
    if schluessel in UHR_PRUEFEN:                            # vor _text(v, 40): die Sätze der Stempeluhr sind länger
        if not UHR_PRUEFEN[schluessel](v):
            raise ValueError("Stempeluhr")
        return {"v": v}
    _text(v, 40)
    if schluessel.startswith("familientage_") and v not in ("0", "1"):
        raise ValueError("Familientage")
    elif schluessel.startswith("buero_pro_woche") and v != "" and not 0 <= float(v) <= BUERO_TAGE_MAX:
        raise ValueError("Büro-Tage")
    return {"v": v}


def _wert_abschnitte(schluessel, w):
    """Prüft und bereinigt die Liste der Abschnitte (Teilzeit, Elternzeit) und sortiert sie nach Inhalt (wie ABSCHNITT_ORDNUNG). ValueError bei Verstößen."""
    if ("abschnitte", schluessel) != ABSCHNITTE:
        raise ValueError("Abschnitte")
    liste = _felder(w, ("liste",))["liste"]
    if not isinstance(liste, list) or len(liste) > ABSCHNITTE_MAX:
        raise ValueError("Abschnitte")
    geprueft = []
    for a in liste:
        if isinstance(a, dict) and "tagesminuten" not in a:
            a = {**a, "tagesminuten": ""}                       # Gerät mit Format bis 4 (vor Stunden je Tag): Weg 1 oder 2
        _felder(a, ABSCHNITT_FELDER)
        tage = konfig.arbeitstage_lesen(_text(a["arbeitstage"], 20), doppelte_entfernen=True)   # alte Bestände mit „Mo,Mo“ bleiben syncbar
        if _tag(a["von"]) > _tag(a["bis"]) or a["art"] not in ABSCHNITT_ARTEN or any(t not in WT[:5] for t in tage):
            raise ValueError("Abschnitt")
        a = {**a, "arbeitstage": ",".join(tage)}
        konfig.tagesminuten_pruefen(a["tagesminuten"], a["arbeitstage"])   # ValueError; wie beim Speichern und in der Sicherung
        geprueft.append({**a, "wochenstunden": float(_zahl(a["wochenstunden"], 0, WOCHENSTUNDEN_MAX))})
    return {"liste": sorted(geprueft, key=lambda a: tuple(a[f] for f in ABSCHNITT_FELDER))}


WERT_PRUEFEN = {"tag": _wert_tag, "jahr": _wert_jahr, "konto": _wert_konto, "meta": _wert_meta, "abschnitte": _wert_abschnitte}


def satz_pruefen(roh) -> tuple:
    """Ein Eintrag aus der Datei eines anderen Geräts -> ((art, schluessel), Eintrag). ValueError, wenn er nicht den Regeln der App entspricht."""
    _felder(roh, ("art", "schluessel", "wert", "zeit", "geraet", "fassung"))
    art, schluessel, fassung = roh["art"], roh["schluessel"], roh["fassung"]
    if art not in WERT_PRUEFEN or not isinstance(schluessel, str):
        raise ValueError("Art")
    if not isinstance(fassung, dict) or not fassung or len(fassung) > STAND_GERAETE_MAX:
        raise ValueError("Fassung")
    for g, n in fassung.items():
        if not GERAET.fullmatch(g):
            raise ValueError("Fassung")
        _ganz(n, 1, FASSUNG_MAX)
    zeit = _text(roh["zeit"], 40)
    if zeit:
        datetime.fromisoformat(zeit)
    if roh["geraet"] != "" and not GERAET.fullmatch(_text(roh["geraet"], 32)):
        raise ValueError("Gerät")
    if roh["wert"] is None:                                 # gelöscht: nur der Schlüssel muss stimmen
        if art == "tag":
            _tag(schluessel)
        elif art in ("jahr", "konto"):
            _jahr(schluessel)
        elif not (art == "meta" and SYNC_META.fullmatch(schluessel)) and (art, schluessel) != ABSCHNITTE:
            raise ValueError("Schlüssel")
        wert = None
    else:
        wert = WERT_PRUEFEN[art](schluessel, roh["wert"])
    return (art, schluessel), {"wert": wert, "zeit": zeit, "geraet": roh["geraet"], "fassung": fassung, "geloescht": wert is None}


def _sammel_profile(roh) -> bool:
    """Der Sammelsatz „profile“ eines Geräts mit der Fassung vom 18.11.2026: wird ausgelassen (dieses Gerät stellt beim nächsten Start selbst um)."""
    return isinstance(roh, dict) and roh.get("art") == "meta" and roh.get("schluessel") == PROFILE_ALT


# ---- Datei des eigenen Stands

def _dateiformat(saetze: list) -> int:
    """Format der eigenen Datei: FORMAT, wenn ein Jahr der Regel folgt (leerer Anspruch), sonst FORMAT_OHNE_LEEREN_ANSPRUCH, das ältere Geräte lesen."""
    leer = any(s["art"] == "jahr" and s["wert"] and s["wert"]["anspruch"] is None for s in saetze)
    return FORMAT if leer else FORMAT_OHNE_LEEREN_ANSPRUCH


def paket(db, abgemeldet: bool = False, angaben: dict = None) -> bytes:
    """Der eigene Stand als JSON in Bytes (alle Einträge samt Zeit, Gerät und Fassung). abgemeldet=True markiert, dass sich dieses Gerät vom Synchronisieren abgemeldet hat.
    angaben: Name, Fassung und Gerät grob für die Liste der anderen (eigene_angaben); ohne sie die dieses Geräts ohne eigenen Namen. Keine Zeit darin:
    Sonst wäre jede Datei neu und jedes Synchronisieren ein Upload."""
    # gekürzt: ein Satz, der vor dem 16.12.2026 über die Grenze wuchs, machte sonst die ganze Datei für alle Empfänger ungültig
    saetze = [{"art": a, "schluessel": k, "wert": s["wert"], "zeit": s["zeit"], "geraet": s["geraet"], "fassung": fassung_kuerzen(s["fassung"], db.geraet, db.lebende)}
              for (a, k), s in sorted(db.saetze().items())]
    return json.dumps({"format": _dateiformat(saetze), "geraet": db.geraet, "saetze": saetze, "angaben": angaben or eigene_angaben(),
                       **({"abgemeldet": True} if abgemeldet else {})}, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def eigene_angaben(g: dict = None) -> dict:
    """Angaben dieses Geräts für seine Sync-Datei: eigener Name aus der Gerätedatei g (leer ohne g oder ohne Namen), Fassung und Gerät grob."""
    return {"name": _angabe((g or {}).get("geraet_name")), "fassung": konfig.plattform(), "modell": eigenes_modell()}


def eigenes_modell() -> str:
    """Gerät grob: aus HO_GERAET (Android: Hersteller und Modell, Web-App: Browser und System, gesetzt beim Start), bereinigt und gekürzt;
    die Windows-App unter Windows „Windows“, sonst leer (Server). Nie Seriennummer oder Adresse."""
    modell = notiz_bereinigen(os.environ.get("HO_GERAET", ""))[:GERAET_NAME_MAX].strip()
    return modell or (WINDOWS if konfig.plattform() == "desktop" and sys.platform == "win32" else "")


def geraet_aus_ua(ua: str) -> str:
    """Browser und System grob aus dem User-Agent der Web-App, zum Beispiel „Safari · iPhone“; Unbekanntes fällt weg, ohne beides leer."""
    teile = [next((name for merkmal, name in liste if merkmal in ua), "") for liste in (UA_BROWSER, UA_SYSTEM)]
    return " · ".join(t for t in teile if t)


def _angabe(w) -> str:
    """Ein Text der Angaben (eigener Name, Gerät grob): ohne unsichtbare Zeichen und Ränder; kein Text, Steuerzeichen oder zu lang ergibt leer."""
    if not isinstance(w, str) or STEUERZEICHEN.search(w):
        return ""
    w = konfig.UNSICHTBAR.sub("", w).strip()
    return w if len(w) <= GERAET_NAME_MAX else ""


def geraet_name_pruefen(name) -> str:
    """Eingabe des eigenen Namens dieses Geräts: ohne unsichtbare Zeichen und Ränder; leer heißt Vorgabe „<Fassung> · <Gerät>“.
    SyncFehler (Text für die Oberfläche) bei keinem Text, Steuerzeichen oder mehr als GERAET_NAME_MAX Zeichen."""
    if not isinstance(name, str) or STEUERZEICHEN.search(name):
        raise SyncFehler(NAME_ZEICHEN)
    name = konfig.UNSICHTBAR.sub("", name).strip()
    if len(name) > GERAET_NAME_MAX:
        raise SyncFehler(NAME_ZU_LANG)
    return name


def paket_lesen(roh: bytes) -> dict:
    """-> {(art, schluessel): Eintrag}. SyncFehler, wenn die Datei nicht passt; dann wird nichts übernommen.
    Ausnahme: Ein eigenes Profil mit ungültigem Inhalt fehlt nur selbst (ProfilUngueltig), ebenso der alte Sammelsatz „profile“."""
    return _paket_lesen(roh)[0]


def _paket_lesen(roh: bytes, bestand: dict = None) -> tuple:
    """Wie paket_lesen -> (Sätze, Zahl der übersprungenen eigenen Profile). bestand: die eigenen Sätze (db.saetze()); ein Satz, der einem davon
    genau gleicht (_wie_bestand), fehlt im Ergebnis, ohne geprüft zu werden (Leistung: eine geänderte Datei bringt meist nur wenige neue Sätze).
    Er ist schon geprüft (oder hier entstanden) und brächte beim Zusammenführen nichts. Nur die gleiche
    Eintragsliste eines Tages, der selbst im Ergebnis steht, bleibt darin: Tag und Einträge gehören zusammen (KONFLIKT_EINTRAEGE). Jeder andere Satz geht durch satz_pruefen."""
    bestand = bestand or {}
    try:
        d = json.loads(roh.decode("utf-8"))
        if not isinstance(d, dict) or not isinstance(d.get("format"), int) or isinstance(d.get("format"), bool):
            raise ValueError("Format")
        if d["format"] > FORMAT:
            raise SyncFehler(ZU_NEU)
        if d["format"] < 1 or not isinstance(d.get("saetze"), list) or len(d["saetze"]) > MAX_SAETZE:
            raise ValueError("Format")
        saetze, gleiche, schluessel, profile_fehlen = {}, {}, set(), 0
        for s in d["saetze"]:
            if _sammel_profile(s):
                continue
            k = (s.get("art"), s.get("schluessel")) if isinstance(s, dict) else None
            if k in schluessel:
                raise ValueError("doppelter Eintrag")
            schluessel.add(k)
            if k in bestand and _wie_bestand(s, bestand[k]):
                gleiche[k] = bestand[k]
                continue
            try:
                k, e = satz_pruefen(s)
            except ProfilUngueltig:
                profile_fehlen += 1
                continue
            saetze[k] = e
        listen = [_partner(*k) for k in saetze if k[0] == "tag"]
        saetze.update({p: gleiche[p] for p in listen if p in gleiche})
        return saetze, profile_fehlen
    except SyncFehler:
        raise
    except (ValueError, TypeError, KeyError, RecursionError):
        raise SyncFehler(UNGUELTIG)


SATZ_FELDER = {"art", "schluessel", "wert", "zeit", "geraet", "fassung"}   # genau diese Felder hat ein Satz der Sync-Datei (satz_pruefen)


def _wie_bestand(roh: dict, eigener: dict) -> bool:
    """Gleicht ein Satz aus einer fremden Datei (Schlüssel schon verglichen) dem eigenen genau: dieselben Felder, Wert, Zeit, Gerät und Fassung
    mit denselben Typen (_genau_gleich)."""
    return roh.keys() == SATZ_FELDER and all(_genau_gleich(roh[f], eigener[f]) for f in ("zeit", "geraet", "fassung", "wert"))


def _genau_gleich(a, b) -> bool:
    """Gleich samt Typ, auch verschachtelt: anders als == ist true nicht 1 und 1.0 nicht 1 (satz_pruefen ließe nicht jeden davon durch)."""
    if type(a) is not type(b):
        return False
    if type(a) is dict:
        return a.keys() == b.keys() and all(_genau_gleich(v, b[k]) for k, v in a.items())
    if type(a) is list:
        return len(a) == len(b) and all(map(_genau_gleich, a, b))
    return a == b


# ---- Zusammenführen

def zusammenfuehren(db, fremd: dict, vorher=None) -> dict:
    """Die Einträge eines anderen Geräts mit den eigenen zusammenführen. vorher() läuft nur, wenn sich hier etwas ändert, unmittelbar vor dem
    Schreiben (die Sicherung vor dem Synchronisieren, vor_sync_sichern); wirft es, bleibt alles unverändert. -> {"uebernommen", "konflikte" (aus dieser Datei), "gleich",
    "uebersprungen" (Sätze mit einem Zähler dieses Geräts, den es nie vergeben hat: nicht übernommen, U1), nur bei einer neu übernommenen Uhr eines anderen Geräts "fremde_uhr" (_fremde_uhr)}."""
    with db.lock:
        eigene, offen = db.saetze(), db.konflikte()
        nehmen, neu, aeltere, gleich, uebersprungen, verworfen = {}, {}, {}, 0, set(), None
        with db._c() as c:
            untergrenze = db._zaehler_ab(c)
        pruefen = untergrenze > 0 or not db.ist_neu()      # eine neu angelegte Datenbank (Kennung geblieben) holt ihre früheren Einträge zurück
        lebende = None if db.lebende is None else db.lebende | {db.geraet}
        for k, f in fremd.items():
            if f["fassung"].get(db.geraet, 0) > FASSUNG_RAND or (pruefen and _zaehler_unbekannt(db, eigene.get(k), f, untergrenze)):
                uebersprungen.add(k)                         # so viele Änderungen macht kein Gerät bzw. diesen Zähler hat es nie vergeben: kein ehrliches Gerät
                continue
            e = eigene.get(k)
            lage = "b" if e is None else vergleichen(e["fassung"], f["fassung"], lebende)
            if e is not None and _inhalt(e) == _inhalt(f):   # gleicher Inhalt: nie ein Konflikt, nur die Fassungen zusammenlegen
                gleich += 1
                if lage in ("b", "getrennt"):                # bei „a“ kennt der eigene Eintrag schon alles: nichts zu schreiben
                    neuer = f if lage == "b" or (lage == "getrennt" and _satz_zeit(f) > _satz_zeit(e)) else e
                    zusammen = {**e, "zeit": neuer["zeit"], "geraet": neuer["geraet"], "fassung": fassung_kuerzen(vereinen(e["fassung"], f["fassung"]), db.geraet, db.lebende)}
                    if zusammen != e:                        # gekürzt kann „getrennt“ bleiben: dann ist nichts mehr zu schreiben (kein Hin und Her)
                        nehmen[k] = zusammen
            elif lage == "b":
                wert = _fremder_wert(k, e, f)
                nehmen[k] = f if wert is f["wert"] else _entschieden(db, wert, e, f)   # angepasst: neuer Satz, damit beide Geräte gleich sind
            elif lage != "a" and k in UHR_SAETZE:            # „getrennt“ bei der Uhr: kein Konflikt zum Entscheiden, die Regel entscheidet gleich
                wert, verdraengt = UHR_REGEL.get(k, _neuerer)(e, f)
                quelle = next((s for s in (e, f) if s["wert"] == wert), {})   # vereinte Liste: neuer Wert, neue Zeit
                nehmen[k] = _entschieden(db, wert, e, f, quelle.get("zeit"))
                verworfen = verdraengt or verworfen
            elif lage != "a":                                # „getrennt“, oder beide noch ohne Protokoll und verschieden
                neu[k] = f
            else:
                aeltere[k] = f
        nehmen.update(_eintraege_mit_tag(db, eigene, fremd, nehmen, neu, aeltere))
        for k in _eintraege_im_konflikt(eigene, {**aeltere, **nehmen}, neu):
            nehmen.pop(k, None)
            neu[k] = fremd[k]
        for k in [k for k in neu if k[0] == "tag" and _partner(*k) not in uebersprungen]:
            neu[k] = {**neu[k], KONFLIKT_EINTRAEGE: fremd.get(_partner(*k)) or KEIN_SATZ}
        if UHR_SATZ in nehmen and UHR_SATZ not in eigene:
            verworfen = verworfen or _uhr_ohne_satz(db, nehmen[UHR_SATZ])
        if verworfen:                                        # die verdrängte Uhr zu den gemerkten (Daten prüfen, Zu tun), auf allen Geräten gleich
            liste = _verworfene(nehmen.get(VERWORFEN_SATZ) or eigene.get(VERWORFEN_SATZ)) + _verworfene(fremd.get(VERWORFEN_SATZ)) + [{**verworfen, "gemeldet": db.uhr()}]
            nehmen[VERWORFEN_SATZ] = _entschieden(db, {"v": stempel.verworfen_text(liste)}, eigene.get(VERWORFEN_SATZ), fremd.get(VERWORFEN_SATZ))
            neu.pop(VERWORFEN_SATZ, None)
        # Ältere offene Konflikte (auch die mit einem dritten Gerät) bleiben, bis der eigene Eintrag den fremden kennt oder beide gleich sind.
        jetzt = {**eigene, **nehmen}
        erledigt = [k for k in offen if k not in neu and _konflikt_erledigt(k, offen, neu, jetzt, lebende)]
        if vorher and (nehmen or neu or erledigt):
            vorher()
        db.saetze_schreiben(nehmen)
        db.konflikte_aendern(neu, erledigt)
        if nehmen:
            konfig.laden(db)
        fremde_uhr = _fremde_uhr(eigene.get(UHR_SATZ), nehmen.get(UHR_SATZ), fremd.get(UHR_SATZ))
        return {"uebernommen": sum(1 for k, s in nehmen.items() if k not in eigene or _inhalt(s) != _inhalt(eigene[k])), "konflikte": len(neu), "gleich": gleich,
                "uebersprungen": len(uebersprungen), **({"fremde_uhr": fremde_uhr} if fremde_uhr else {})}


KONFIG_SATZ = ("meta", "konfig")
KEIN_SATZ = {"wert": None, "fassung": {}}
KONFLIKT_EINTRAEGE = "eintraege"                          # im gemerkten Konflikt eines Tages: die Eintragsliste derselben Datei (fehlt in Konflikten vor dem 26.12.2026)
UHR_SATZ, VERWORFEN_SATZ = ("meta", stempel.UHR_META), ("meta", stempel.VERWORFEN_META)
FREMDE_UHR = "sync_fremde_uhr"                            # geraet.json: zuletzt übernommene Uhr eines anderen Geräts {kennung, name}, nur auf diesem Gerät
UHR_SAETZE = {UHR_SATZ, VERWORFEN_SATZ, ("meta", stempel.PAUSE_META)}
NIE = datetime.min.replace(tzinfo=timezone.utc)            # Satz ohne Zeit (vor dem Protokoll): älter als alles


def uhr_entscheiden(a: dict, b: dict) -> tuple:
    """Konfliktregel der laufenden Uhr (Entscheidung des Entwicklers 16.12.2026) für zwei getrennte Sätze stempel_laufend {wert, zeit}:
    Laufen zwei Uhren, gilt das frühere Kommen (bei gleichem Beginn der kleinere Ort), die andere ist verdrängt. Gegen einen Stopp (wert None)
    gilt die Uhr, wenn ihr Satz nicht älter ist (Kommen oder „Beginn korrigieren“ nach dem Stopp, auch mit früherem Beginn); sonst endet sie und
    ist verdrängt. Ein Stopp gilt nur für die Uhr, die er beendet (Entscheidung der Leitung 16.12.2026): Tragen Stopp und Uhr verschiedene Kennungen,
    läuft die Uhr weiter (etwa nach dem Verwerfen einer eigenen, nie synchronisierten Uhr auf einem anderen Gerät). Ohne Kennung wie bisher.
    Zwei Uhren mit gleichem Ort und Beginn: eine gilt (nach Inhalt), keine ist verdrängt. Symmetrisch, damit beide Geräte gleich entscheiden.
    -> (gültiger Wert, verdrängte Uhr {art, start} oder None)."""
    (uhr_a, k_a), (uhr_b, k_b) = (stempel.satz_lesen(s["wert"]["v"]) if s["wert"] else (None, None) for s in (a, b))
    if uhr_a and uhr_b:
        sieger, verlierer = sorted(((a, uhr_a), (b, uhr_b)), key=lambda x: (stempel.zeitpunkt(x[1]["start"]), x[1]["art"], _inhalt(x[0])))
        return sieger[0]["wert"], None if stempel.uhr_text(uhr_a) == stempel.uhr_text(uhr_b) else verlierer[1]
    if not (uhr_a or uhr_b):
        return _neuerer(a, b)
    (lauf, uhr, k_uhr), (stopp, k_stopp) = ((a, uhr_a, k_a), (b, k_b)) if uhr_a else ((b, uhr_b, k_b), (a, k_a))
    if k_uhr and k_stopp and k_uhr != k_stopp:
        return lauf["wert"], None
    return (lauf["wert"], None) if _satz_zeit(lauf) >= _satz_zeit(stopp) else (stopp["wert"], uhr)   # gleiche Sekunde: weiterlaufen, Gehen holt es nach


def _fremde_uhr(vorher, nachher, fremder):
    """Die laufende Uhr, die dieses Zusammenführen neu von einem anderen Gerät übernimmt (Hinweis „die Uhr läuft auch hier“, Entscheidung des
    Entwicklers 16.12.2026): nachher (übernommener Uhr-Satz oder None) eine Uhr mit Kennung, die nicht die Kennung des Satzes vorher ist. Fremd heißt
    andere Kennung, nicht anderes Gerät am Satz: Beginn korrigieren auf einem anderen Gerät behält die Kennung, und _entschieden schreibt das eigene
    Gerät auch an eine fremde Uhr. Ohne Kennung (Stände vom 16.12.2026) keine Meldung, „einmal je Uhr“ ließe sich nicht halten.
    -> {kennung, geraet (wer den fremden Satz zuletzt schrieb, für den Namen)} oder None."""
    if not nachher or not nachher["wert"]:
        return None
    uhr, kennung = stempel.satz_lesen(nachher["wert"]["v"])
    bisher = stempel.satz_lesen(vorher["wert"]["v"])[1] if vorher and vorher["wert"] else None
    if not uhr or not kennung or kennung == bisher:
        return None
    return {"kennung": kennung, "geraet": fremder["geraet"]}


def fremde_uhr(db, daten_ordner: str) -> dict:
    """Für GET /api/stempel: {"fremd": {kennung, name}} mit der zuletzt übernommenen Uhr eines anderen Geräts (FREMDE_UHR in geraet.json), solange
    genau sie hier läuft; sonst {} (auch ohne Datenordner oder mit beschädigtem Merker). Der Name ist geprüft wie in der Liste der Geräte.
    Ist die Gerätedatei gerade nicht lesbar (OSError, etwa kurz gesperrt), fehlt nur der Hinweis, die Anzeige der Uhr bleibt."""
    try:
        f = sicherung.geraet_lesen(daten_ordner).get(FREMDE_UHR) if daten_ordner else None
    except OSError:
        return {}
    if not (isinstance(f, dict) and isinstance(f.get("kennung"), str) and isinstance(f.get("name"), str)):
        return {}
    uhr, kennung = stempel.satz_lesen(db.meta_lesen(stempel.UHR_META))
    return {"fremd": {"kennung": kennung, "name": _angabe(f["name"])}} if uhr and kennung == f["kennung"] else {}


def _uhr_ohne_satz(db, satz: dict):
    """Eine Uhr nur in der Tabelle (vor Format 13 gestartet und nicht von heute, Db._uhr_satz_faellig), die der übernommene Uhr-Satz
    ersetzt oder beendet: verdrängt wie nach der Konfliktregel, damit ihre Zeit als Fund bleibt. -> {art, start} oder None."""
    hier = db.stempel_lesen()
    neu = stempel.satz_lesen(satz["wert"]["v"])[0] if satz["wert"] else None
    if hier is None or (neu and stempel.uhr_text(neu) == stempel.uhr_text(hier)):
        return None
    return {"art": hier["art"], "start": hier["start"]}


def _verworfene(satz) -> list:
    """Die verdrängten Uhren eines Satzes VERWORFEN_SATZ (oder None) als Liste [{art, start, gemeldet}]."""
    return stempel.verworfen_aus_text(satz["wert"]["v"]) if satz and satz.get("wert") else []


def _verworfen_vereinen(a: dict, b: dict) -> tuple:
    """Zwei getrennte Merklisten verdrängter Uhren: beide zusammen, sonst ginge eine Meldung still verloren. -> (Wert, None)."""
    return {"v": stempel.verworfen_text(_verworfene(a) + _verworfene(b))}, None


UHR_REGEL = {UHR_SATZ: uhr_entscheiden, VERWORFEN_SATZ: _verworfen_vereinen}   # getrennte Sätze der Uhr; sonst gilt der neuere (_neuerer)


def _neuerer(a: dict, b: dict) -> tuple:
    """Für den Pause-Merker: der neuere gilt (bei gleicher Zeit der größere Inhalt). -> (Wert, None)."""
    return max((a, b), key=lambda s: (_satz_zeit(s), _inhalt(s) or ""))["wert"], None


def _satz_zeit(s: dict) -> datetime:
    """Zeit der Änderung eines Satzes (Weltzeit), ohne Zeit NIE."""
    return stempel.zeitpunkt(datetime.fromisoformat(s["zeit"])) if s.get("zeit") else NIE


def _entschieden(db, wert, eigener, fremder, zeit=None) -> dict:
    """Neuer Satz dieses Geräts mit „wert“, der beide Fassungen kennt: Er setzt sich beim nächsten Synchronisieren überall durch (wie entscheiden).
    zeit: Zeit des Satzes, der gewonnen hat (Sätze der Uhr). Mit jetzt gälte ein Stopp oder eine Uhr danach als jünger, als sie ist, und
    entschiede gegen ein drittes Gerät falsch (uhr_entscheiden vergleicht Satz-Zeiten). Ohne zeit gilt jetzt."""
    fassung = vereinen((eigener or {}).get("fassung", {}), (fremder or {}).get("fassung", {}))
    return {"wert": wert, "zeit": zeit or db.uhr().isoformat(timespec="seconds"), "geraet": db.geraet, "fassung": db.fassung_weiter(fassung)}


def _fremder_wert(schluessel: tuple, eigener, fremder: dict):
    """Der Wert, der hier für einen fremden Satz gilt: bei den Regeln (meta konfig) mit der eigenen Umstellung des Monatsnachweises
    (konfig.umstellung_uebernehmen), sonst und ohne Anpassung genau der fremde Wert (dasselbe Objekt)."""
    if schluessel != KONFIG_SATZ or not eigener or not eigener["wert"] or not fremder["wert"]:
        return fremder["wert"]
    v = konfig.umstellung_uebernehmen(eigener["wert"]["v"], fremder["wert"]["v"])
    return fremder["wert"] if v == fremder["wert"]["v"] else {"v": v}


def _zaehler_unbekannt(db, eigener, fremder: dict, untergrenze: int) -> bool:
    """Trägt der fremde Eintrag einen Zähler dieses Geräts, den es für diesen Eintrag nie vergeben hat? Ein ehrliches Gerät kennt höchstens den
    eigenen Stand oder den vor dem letzten Wiederherstellen (untergrenze). Höher kommt er nur von einem Gerät mit einem alten Schlüssel
    (etwa einem verlorenen); er sollte sonst jede spätere Änderung hier übertrumpfen. Eine ganz leere Datenbank ohne Untergrenze prüft das nicht
    (Aufrufer), sonst bekäme sie nach dem Neuanlegen ihre früheren Einträge nie zurück."""
    bekannt = eigener["fassung"].get(db.geraet, 0) if eigener else 0
    return fremder["fassung"].get(db.geraet, 0) > max(bekannt, untergrenze)


def entscheiden(db, art: str, schluessel: str, wahl: str) -> None:
    """Einen Konflikt auflösen: HIER = der Eintrag dieses Geräts gilt, DORT = der des anderen. Die Entscheidung ist eine neue Änderung,
    die beide alten Fassungen kennt; sie setzt sich beim nächsten Synchronisieren auf allen Geräten durch. SyncFehler bei falscher Wahl
    oder wenn es den Konflikt nicht mehr gibt."""
    _aufloesen(db, [(art, schluessel)], wahl)


def alle_entscheiden(db, wahl: str) -> int:
    """Löst alle offenen Konflikte mit derselben Wahl (HIER oder DORT) auf und gibt ihre Anzahl zurück. Ohne offene Konflikte ist nichts zu tun."""
    with db.lock:
        offen = list(db.konflikte())
        if offen:
            _aufloesen(db, offen, wahl)
    return len(offen)


def _aufloesen(db, schluessel: list, wahl: str) -> None:
    """Löst die Konflikte (art, schluessel) mit derselben Wahl: Konflikte und Sätze einmal lesen, alles zusammen schreiben, Regeln einmal laden.
    Sonst wüchse das Entscheiden vieler Konflikte (erster Sync zweier gefüllter Geräte) quadratisch. SyncFehler wie bei entscheiden."""
    if wahl not in (HIER, DORT):
        raise SyncFehler("Bitte wählen: dieses Gerät oder anderes Gerät")
    with db.lock:
        saetze, neu = db.saetze(), {}
        konflikte = _mit_eintraegen(db.konflikte(), saetze)
        schluessel = _mit_partnern(schluessel, konflikte)
        for k in schluessel:
            fremd = konflikte.get(k)
            if fremd is None:
                raise SyncFehler("Diesen Konflikt gibt es nicht mehr")
            eigener = saetze.get(k) or KEIN_SATZ
            wert = _fremder_wert(k, eigener, fremd) if wahl == DORT else eigener["wert"]
            neu[k] = {"wert": wert, "zeit": db.uhr().isoformat(timespec="seconds"), "geraet": db.geraet,
                      "fassung": db.fassung_weiter(vereinen(eigener["fassung"], fremd["fassung"]))}
        db.saetze_schreiben(neu)
        db.konflikte_aendern({}, schluessel)
        konfig.laden(db)


def _partner(art: str, schluessel: str):
    """Der zweite Konflikt desselben Tags: zum Tag seine Eintragsliste (meta eintraege_<datum>) und umgekehrt, sonst None."""
    if art == "tag":
        return ("meta", stempel.EINTRAEGE_META.format(schluessel))
    if art == "meta" and EINTRAEGE_SCHLUESSEL.fullmatch(schluessel):
        return ("tag", schluessel.removeprefix(stempel.EINTRAEGE_META.format("")))
    return None


def _eintraege_im_konflikt(eigene: dict, fremde: dict, neu: dict) -> list:
    """Die Eintragslisten aus „fremde“ (neuere und ältere als die eigenen), deren Tag in „neu“ (Konflikt) steht und deren Inhalt hier anders ist: Sie
    warten mit dem Tag auf die Wahl. Eine neuere still übernommen passte nicht zum eigenen Tag, und die nächste Eingabe hier löschte sie auch auf dem
    anderen Gerät; eine ältere still verworfen fehlte, wenn der Tag des anderen Geräts gewinnt."""
    return [k for k, s in fremde.items() if k[0] == "meta" and _partner(*k) in neu and _inhalt(eigene.get(k) or KEIN_SATZ) != _inhalt(s)]


def _eintraege_mit_tag(db, eigene: dict, fremd: dict, nehmen: dict, neu: dict, aeltere: dict) -> dict:
    """Entscheidet der Vergleich den Tag ohne Konflikt, folgt ihm seine Eintragsliste, auch wenn deren Fassungen anders stehen: Gleiche Listen zweier
    Geräte legen ihre Fassungen zusammen, danach gilt die Liste des neueren Tags als „getrennt“ und bliebe neben dem falschen Tag liegen.
    Nimmt solche Listen aus neu und gibt {Schlüssel: neuer Satz} zurück; Listen, die schon zum Tag passen, fehlen darin."""
    folgen = {}
    for k in [k for k in {**neu, **aeltere, **nehmen} if k[0] == "meta" and k in eigene and _inhalt(eigene[k]) != _inhalt(fremd.get(k) or eigene[k])]:
        tag = _partner(*k)
        if tag in aeltere and k not in aeltere:             # der eigene Tag ist neuer: seine Liste bleibt
            folgen[k] = _entschieden(db, eigene[k]["wert"], eigene[k], fremd[k])
        elif tag in nehmen and _inhalt(eigene.get(tag) or KEIN_SATZ) != _inhalt(nehmen[tag]) and (k in neu or k in aeltere):
            folgen[k] = _entschieden(db, fremd[k]["wert"], eigene[k], fremd[k])
    for k in folgen:
        neu.pop(k, None)
    return folgen


def _mit_eintraegen(konflikte: dict, saetze: dict) -> dict:
    """Die offenen Konflikte, je Tag ergänzt um seine gemerkte Eintragsliste (KONFLIKT_EINTRAEGE), wenn sie hier anders ist: Die Wahl gilt für beide,
    auch wenn die Listen beim Synchronisieren gleich waren und erst danach hier geändert wurden."""
    alle = dict(konflikte)
    for k, f in konflikte.items():
        liste, p = f.get(KONFLIKT_EINTRAEGE), _partner(*k)
        if liste and (p in konflikte or _inhalt(liste) != _inhalt(saetze.get(p) or KEIN_SATZ)):
            alle[p] = {**liste, "fassung": vereinen(liste["fassung"], konflikte.get(p, KEIN_SATZ)["fassung"])}
    return alle


def _konflikt_erledigt(k: tuple, offen: dict, neu: dict, jetzt: dict, lebende) -> bool:
    """Ob der offene Konflikt k, den die gelesene Datei nicht erneut meldet, wegfällt: gleicher Inhalt, oder der eigene Satz (jetzt) kennt den fremden.
    Eine Eintragsliste richtet sich nach ihrem Tag: Bringt die Datei einen neuen Konflikt am Tag, gehört die gemerkte Liste zu einem anderen Stand
    und fällt weg; ist der Tag noch offen, bleibt sie für die Wahl."""
    tag = _partner(*k) if k[0] == "meta" else None
    if tag in neu:
        return True
    if k not in jetzt:
        return False
    if _inhalt(jetzt[k]) == _inhalt(offen[k]):
        return True
    return vergleichen(jetzt[k]["fassung"], offen[k]["fassung"], lebende) == "a" and (tag not in offen or _konflikt_erledigt(tag, offen, neu, jetzt, lebende))


def _mit_partnern(schluessel: list, konflikte: dict) -> list:
    """Die Konflikte samt offenem Partner desselben Tags, jeder einmal. Sonst bliebe nach der Wahl für den Tag die andere Eintragsliste stehen und
    ginge weiter in den Sync, obwohl sie nicht mehr zum Tag passt (Abnahme 16.12.2026)."""
    alle = list(dict.fromkeys(schluessel))
    for k in list(alle):
        p = _partner(*k)
        if p in konflikte and p not in alle:
            alle.append(p)
    return alle


# ---- Konflikte für die Oberfläche beschreiben

META_NAMEN = {"konfig": "Regeln (Arbeitszeit, Grenzen)", "gleitzeit_start_min": "Startstand Gleitzeit", "freizeit_start_min": "Startstand Freizeitausgleich",
              "buero_pro_woche": "Büro-Tage pro Woche (Jahr)", "buero_pro_woche_monat": "Büro-Tage pro Woche (Monat)",
              "startwerte": "Startwerte (Erfassung gültig ab)",
              **{NACHWEIS_VORSILBE + feld: "Monatsnachweis: " + name for feld, name in NACHWEIS_FELDER.items()}}

NACHWEIS_WAHL_TEXT = {(NACHWEIS_VORSILBE + "datum", "heute"): "heute", (NACHWEIS_VORSILBE + "datum", "letzter"): "letzter Arbeitstag",
                      (NACHWEIS_VORSILBE + "zweite", "1"): "an", (NACHWEIS_VORSILBE + "zweite", ""): "aus"}


def titel(art: str, schluessel: str) -> str:
    """Überschrift eines Eintrags für die Konfliktliste, z. B. Wochentag und Datum bei einem Tag."""
    if art == "tag":
        d = date.fromisoformat(schluessel)
        return f"{WT[d.weekday()]} {d:%d.%m.%Y}"
    if art == "jahr":
        return f"Urlaub {schluessel} (Anspruch, Übertrag, freie Tage)"
    if art == "konto":
        return f"Angesparter Urlaub aus {schluessel}"
    if art == "meta":
        if schluessel.startswith(konfig.PROFIL_VORSILBE):
            return "Profil " + schluessel[len(konfig.PROFIL_VORSILBE):]
        if JAHRESWECHSEL_META.fullmatch(schluessel):
            return "Jahreswechsel " + schluessel.split("_")[1]
        if ANSPAREN_AUTO_META.fullmatch(schluessel):
            return "Übertrag beim Ansparen " + schluessel.rpartition("_")[2]
        if RESTURLAUB_BEHALTEN_META.fullmatch(schluessel):
            return "Resturlaub behalten " + schluessel.rpartition("_")[2]
        if KAPPUNG_UEBERNAHME_META.fullmatch(schluessel):
            return "Gleitzeit: genehmigte Übernahme " + schluessel.rpartition("_")[2]
        if EINTRAEGE_SCHLUESSEL.fullmatch(schluessel):
            return "Einträge " + titel("tag", schluessel.rpartition("_")[2])
        if ZUTUN_AUS_META.fullmatch(schluessel) or ZUTUN_SPAETER_META.fullmatch(schluessel):
            return TITEL_ZUTUN
        if PRUEFEN_IGNORIERT_META.fullmatch(schluessel):
            return TITEL_PRUEFEN_IGNORIERT
        return META_NAMEN.get(schluessel) or "Familientage " + schluessel.rpartition("_")[2]
    return "Abschnitte (Teilzeit, Elternzeit)"


TITEL_ZUTUN = "Zu tun: ausgeblendet / später"
TITEL_PRUEFEN_IGNORIERT = "Daten prüfen: ignorierter Befund"
TEXT_NICHT_MEHR_ZEIGEN = "Nicht mehr zeigen"
TEXT_IGNORIERT = "ignoriert"
TEXT_FREIGABE = "über 10 Std. freigegeben"                 # die Grenze selbst steht in den Regeln; hier nur der Hinweis auf die Freigabe
EINTRAEGE_UNLESBAR = "keine lesbaren Einträge"
EINTRAEGE_ZEIGEN = 3                                       # mehr Einträge eines Tages sprengen die Zeile der Konfliktliste
ORT_NAMEN = stempel.ORT_NAMEN


def _eintrag_kurz(tag: date, e: list) -> str:
    """Ein geprüfter Eintrag auf der Achse als „Homeoffice 08:00–12:00“ (Wanduhr, nach Mitternacht die Uhrzeit des Folgetags), ohne Uhrzeit mit Dauer."""
    if e[1] == stempel.OHNE:
        return f"{ORT_NAMEN[e[0]]} {_hhmm(e[4])}"
    return f"{ORT_NAMEN[e[0]]} {stempel._uhr_text(tag, e[1])}–{stempel._uhr_text(tag, e[2])}"


def _eintraege_kurz(schluessel: str, v: str) -> str:
    """Einträge eines Tages (JSON-Liste aus Sync, Schlüssel mit Datum) für die Konfliktliste, z. B. „2 Einträge: Homeoffice 08:00–12:00, Büro 13:00–15:00“,
    höchstens EINTRAEGE_ZEIGEN mit Uhrzeit. Der Wert kommt vom anderen Gerät: Ein kaputter Wert oder Eintrag ergibt EINTRAEGE_UNLESBAR, nie einen Fehler."""
    try:
        tag = date.fromisoformat(schluessel.rpartition("_")[2])
        liste = stempel.gelesen(tag, json.loads(v))
    except (ValueError, RecursionError, TypeError):
        return EINTRAEGE_UNLESBAR
    if not isinstance(liste, list) or not all(stempel._eintrag_gueltig(e) for e in liste):
        return EINTRAEGE_UNLESBAR
    zeiten = [_eintrag_kurz(tag, e) for e in liste[:EINTRAEGE_ZEIGEN]] + (["…"] if len(liste) > EINTRAEGE_ZEIGEN else [])
    return f"{len(liste)} {'Eintrag' if len(liste) == 1 else 'Einträge'}" + (": " + ", ".join(zeiten) if zeiten else "")


def _datum_deutsch(text: str) -> str:
    """Ein ISO-Datum als TT.MM.JJJJ; ein Text, der keines ist (fremde Datei), bleibt roh."""
    try:
        return f"{date.fromisoformat(text):%d.%m.%Y}"
    except (ValueError, TypeError):
        return str(text)


def _tag_zusatz(schluessel: str, wert: dict) -> list:
    """Felder eines Tages, die die Konfliktzeile sonst nicht zeigt: Uhrzeiten, Pause von Hand, Freigabe, Attest-Datum. Nur belegte Felder."""
    teile = []
    if wert.get("kommen", stempel.OHNE) != stempel.OHNE or wert.get("gehen", stempel.OHNE) != stempel.OHNE:
        tag = date.fromisoformat(schluessel)
        teile.append("Kommen " + (stempel._uhr_text(tag, wert["kommen"]) if wert["kommen"] != stempel.OHNE else "–")
                     + ", Gehen " + (stempel._uhr_text(tag, wert["gehen"]) if wert["gehen"] != stempel.OHNE else "–"))
    teile += [f"Pause {_hhmm(wert['pause'])}"] if wert.get("pause") else []
    teile += [TEXT_FREIGABE] if wert.get("freigabe") else []
    teile += ["Attest " + _datum_deutsch(wert["attest"])] if wert.get("attest") else []
    return teile


def inhalt_text(art: str, schluessel: str, wert) -> str:
    """Der Inhalt eines Eintrags als kurzer deutscher Text für die Konfliktliste; bei gelöschten Einträgen „kein Eintrag (gelöscht)“."""
    if wert is None:
        return "kein Eintrag (gelöscht)"
    if art == "tag":
        teile = [f"Homeoffice {_hhmm(wert['ho'])}"] if wert["ho"] else []
        teile += [f"Büro {_hhmm(wert['dst'])}"] if wert["dst"] else []
        teile += [f"{ARTEN[DIENSTBEFREIUNG]} {_hhmm(wert['befreit'])}"] if wert.get("befreit") else []   # fehlt bis Format 11
        teile += [ARTEN[wert["art"]]] if wert["art"] else []
        teile += [f"Notiz „{wert['notiz']}“"] if wert["notiz"] else []
        teile += _tag_zusatz(schluessel, wert)
        return ", ".join(teile) or "leer"
    if art == "jahr":
        ueb = "automatisch" if wert["uebertrag"] is None else f"{wert['uebertrag']:g}"
        anspruch = "nach Regel" if wert["anspruch"] is None else f"{wert['anspruch']:g} Tage"
        return f"Anspruch {anspruch}, Übertrag {ueb}, {len(wert['eigene_frei'])} eigene freie Tage"
    if art == "konto":
        return f"{wert['tage']:g} Tage"
    if art == "meta":
        if schluessel == "konfig":
            return "geänderte Regeln"
        if schluessel.startswith(konfig.PROFIL_VORSILBE):
            return _profil_kurz(wert["v"])
        if schluessel.endswith("_start_min") or KAPPUNG_UEBERNAHME_META.fullmatch(schluessel):
            m = int(wert["v"])
            return ("-" if m < 0 else "") + _hhmm(abs(m))
        if EINTRAEGE_SCHLUESSEL.fullmatch(schluessel):
            return _eintraege_kurz(schluessel, wert["v"])
        if NACHWEIS_META.fullmatch(schluessel):
            return NACHWEIS_WAHL_TEXT.get((schluessel, wert["v"])) or wert["v"] or "leer"
        if schluessel == konfig.STARTWERTE:
            return _startwerte_kurz(wert["v"])
        if ZUTUN_AUS_META.fullmatch(schluessel):
            return TEXT_NICHT_MEHR_ZEIGEN
        if ZUTUN_SPAETER_META.fullmatch(schluessel):
            return "später ab " + _datum_deutsch(wert["v"])
        if PRUEFEN_IGNORIERT_META.fullmatch(schluessel):
            return TEXT_IGNORIERT
        if JAHRESWECHSEL_META.fullmatch(schluessel):
            return "Schritt erledigt"
        if ANSPAREN_AUTO_META.fullmatch(schluessel):
            n = float(wert["v"])
            return f"automatisch {n:g} {'Tag' if n == 1 else 'Tage'}".replace(".", ",")
        return {"": "automatisch", "0": "aus", "1": "an"}.get(wert["v"], wert["v"]) if not schluessel.startswith("buero_pro_woche") else (wert["v"] or "automatisch")
    return f"{len(wert['liste'])} Abschnitte" if len(wert["liste"]) != 1 else "1 Abschnitt"


PROFIL_UNLESBAR = "Profil (nicht lesbar)"
STARTWERTE_UNLESBAR = "Startwerte (nicht lesbar)"


def _startwerte_kurz(text: str) -> str:
    """Startwerte für die Konfliktliste (R6, OB 6.10), z. B. „ab 16.06.2025: HO 300:00, Büro 240:00, Urlaub 12, Gleittage 3, Krank 4, Kind krank 0,
    Gleitzeit +12:30“; ein Text, den konfig.startwerte_lesen ablehnt, ergibt STARTWERTE_UNLESBAR."""
    try:
        w = konfig.startwerte_lesen(text)
    except (ValueError, TypeError, RecursionError):
        return STARTWERTE_UNLESBAR
    saldo = ("-" if w.gleitzeit_min < 0 else "+") + _hhmm(abs(w.gleitzeit_min))
    return (f"ab {w.ab.strftime('%d.%m.%Y')}: HO {_hhmm(w.ho_min)}, Büro {_hhmm(w.dst_min)}, Urlaub {w.urlaub}, Gleittage {w.gleittage}, "
            f"Krank {w.krank}, Kind krank {w.kind_krank}, Gleitzeit {saldo}")
PROFIL_HO = {"grenze": "Homeoffice bis {} %", "ohne": "Homeoffice ohne Grenze", "kein": "kein Homeoffice", "nur": "nur Homeoffice"}   # Schlüssel wie konfig.HO_MODI


def _profil_kurz(text: str) -> str:
    """Ein eigenes Profil in Kurzform für die Konfliktliste, z. B. „40 Std./Woche, Mo,Di,Mi,Do,Fr, Bayern, Homeoffice bis 80 %“."""
    try:
        w = konfig.profil_lesen(text)["werte"]
    except (ValueError, TypeError, RecursionError):
        return PROFIL_UNLESBAR
    ho = PROFIL_HO[w["ho_modus"]].format(w["ho_grenze"])
    stunden = f"{w['wochenstunden']:g}".replace(".", ",")
    return f"{stunden} Std./Woche, {w['arbeitstage']}, {konfig.BUNDESLAENDER[w['bundesland']]}, {ho}"


def konfliktliste(db) -> list:
    """Die offenen Konflikte für die Oberfläche: je Eintrag Titel, Text und Zeit hier und dort, und welche Seite neuer ist („neuer“, nur ein Vorschlag)."""
    offen = db.konflikte()
    if not offen:                                         # der Normalfall: nicht alle Sätze lesen (Übersicht und Sync-Seite fragen bei jedem Aufruf)
        return []
    eigene, r = db.saetze(), []
    for (art, schluessel), fremd in sorted(offen.items()):
        e = eigene.get((art, schluessel)) or {"wert": None, "zeit": ""}
        r.append({"art": art, "schluessel": schluessel, "titel": titel(art, schluessel),
                  "hier": {"text": inhalt_text(art, schluessel, e["wert"]), "zeit": e["zeit"]},
                  "dort": {"text": inhalt_text(art, schluessel, fremd["wert"]), "zeit": fremd["zeit"]},
                  "neuer": "" if not e["zeit"] or not fremd["zeit"] or _satz_zeit(e) == _satz_zeit(fremd) else HIER if _satz_zeit(e) > _satz_zeit(fremd) else DORT})
    return r


# ---- Ablauf: Dateien der anderen lesen, zusammenführen, eigenen Stand ablegen

ABLEITUNGEN_FEHL_MAX = 3                                   # PBKDF2-Rechnungen je Lauf, deren Probe scheitert (fremde Dateien mit je eigenem Salz)


def _schluessel_fuer(g: dict, kopf: dict, passwort, abgeleitet: dict = None, begrenzt: bool = False):
    """Der Schlüssel zur Datei eines anderen Geräts: der eigene (gleiches Salz), ein früher gemerkter oder aus dem Passwort abgeleitet. None = Passwort nötig.
    abgeleitet: (Salz, Runden) -> [Schlüssel aus dem Passwort, Probe einmal bestanden], schon in diesem Lauf gerechnet (N4, 22.11.2026): Eine fremde
    Ablage mit vielen Dateien gleichen Salzes und falscher Probe erzwingt so nur einmal PBKDF2 (bis RUNDEN_MAX Runden), nicht je Datei. Die Probe prüft
    weiter jede Datei. begrenzt (Dateien der Ablage): Nach ABLEITUNGEN_FEHL_MAX Ableitungen ohne bestandene Probe rechnet der Lauf für kein
    weiteres unbekanntes Salz mehr (Server-Fund 08.12.2026 Nr. 17: je Datei ein eigenes Salz); diese Dateien gelten als gesperrt."""
    salz = kopf["salz"].hex()
    if salz == g["salz"]:
        return bytes.fromhex(g["schluessel"]), False
    if salz in g["fremde"]:
        return bytes.fromhex(g["fremde"][salz]), False
    if passwort:
        abgeleitet = {} if abgeleitet is None else abgeleitet
        stand = (kopf["salz"], kopf["runden"])
        if stand not in abgeleitet:
            if begrenzt and sum(not bestanden for _, bestanden in abgeleitet.values()) >= ABLEITUNGEN_FEHL_MAX:
                return None, False
            try:
                abgeleitet[stand] = [sicherung.schluessel_ableiten(passwort, *stand), False]
            except UnicodeError:
                return None, False
        eintrag = abgeleitet[stand]
        if kopf.get("probe") is None:                     # Ankündigung einer Ablage ohne Probe (seit 10.12.2026): prüft erst die Ablage beim Abruf, also nicht merken
            return eintrag[0], False
        if sicherung.probe_stimmt(eintrag[0], kopf):
            eintrag[1] = True
            return eintrag[0], True
    return None, False


def schreib_schluessel_setzen(daten_ordner: str, ziel, passwort, abgeleitet: dict = None) -> None:
    """Kündigt die Ablage ihr Salz an (NetzZiel.ankuendigung), den Schlüssel dazu für den Schreib-Nachweis suchen: eigener, gemerkter oder aus dem
    eingegebenen Passwort (dann gemerkt). Frisch gelesen, weil der Lauf eben Schlüssel dazugelernt haben kann. Ohne Schlüssel bleibt er None.
    NachweisFehler(ABLAGE_ZU_SCHWACH), wenn aus dem Passwort mit weniger als RUNDEN Runden abzuleiten wäre: Der Nachweis taugte einer fremden
    Gegenstelle sonst als Orakel zum Raten des Passworts (Fund S1, 14.12.2026)."""
    kopf = getattr(ziel, "ankuendigung", None)
    if not kopf:
        return
    g = sicherung.geraet_lesen(daten_ordner)
    if passwort and kopf["runden"] < sicherung.RUNDEN and kopf["salz"].hex() != g["salz"] and kopf["salz"].hex() not in g["fremde"]:
        raise sicherung.NachweisFehler(sicherung.ABLAGE_ZU_SCHWACH)
    k, neu = _schluessel_fuer(g, kopf, passwort, abgeleitet)
    if neu:
        sicherung.fremden_schluessel_merken(daten_ordner, kopf["salz"].hex(), k.hex())
    elif k is not None and kopf["salz"].hex() != g["salz"] and kopf["salz"].hex() not in g["fremde"]:
        ziel.schluessel_offen = (kopf["salz"].hex(), k.hex())   # Ablage ohne Probe (seit 10.12.2026): merken erst, wenn sie den Nachweis angenommen hat
    ziel.schreib_schluessel = k


def offenen_schluessel_merken(daten_ordner: str, ziel) -> None:
    """Merkt den aus dem Passwort abgeleiteten Schlüssel einer Ablage ohne Probe, sobald sie einen Nachweis damit angenommen hat (NetzZiel.bestaetigt).
    Ein falsches Passwort wird so nie gemerkt; sonst fragte das Gerät danach nie wieder und bliebe gesperrt."""
    offen = getattr(ziel, "schluessel_offen", None)
    if offen and getattr(ziel, "bestaetigt", False):
        sicherung.fremden_schluessel_merken(daten_ordner, *offen)
        ziel.schluessel_offen = None


VOR_SYNC = "vor-abgleich-"
MERKER = ("netz:", "ablage:", "github:")                   # Vorsilben der Merklisten je Ziel; ohne Vorsilbe: der Cloud-Ordner


def vor_sync_sichern(db, daten_ordner: str, behalten: int = KOPIEN_BEHALTEN) -> None:
    """Kopie der Datenbank im Ordner „sicherung“, bevor ein Synchronisieren Einträge eines anderen Geräts einspielt. Jedes Gerät sichert so sich selbst;
    die Kopie steht unter „Wiederherstellen“ zur Wahl. Die letzten fünf bleiben. Scheitert die Sicherung, findet das Synchronisieren nicht statt."""
    ordner = os.path.join(daten_ordner, "sicherung")
    os.makedirs(ordner, mode=SICHERUNG_ORDNER_RECHTE, exist_ok=True)
    stamm, nr = os.path.join(ordner, f"{VOR_SYNC}{datetime.now():%Y-%m-%d_%H%M%S}"), 1
    pfad = stamm + ".db"
    while os.path.exists(pfad):                              # „Jetzt synchronisieren“ läuft je Ziel einmal, oft in derselben Sekunde: nie den Stand davor überschreiben
        nr += 1
        pfad = f"{stamm}-{nr}.db"
    db.papierkorb_aufraeumen()                              # wie jede Sicherung: Abgelaufenes aus dem Papierkorb nicht mitnehmen
    db._kopieren(db.pfad, pfad)
    alte_kopien_loeschen(ordner, VOR_SYNC, pfad, behalten)


ABGEMELDET = "abgemeldet"                                  # in sync_ziele: die Abmeldung (Modul aus) ist an diesem Ziel angekommen
ABGESCHALTET = "Das Synchronisieren ist abgeschaltet (Einstellungen → Module und Profile)."


def modul_setzen(daten_ordner: str, aus_: bool) -> None:
    """Modul „Synchronisieren“ dieses Geräts ein- oder ausschalten. Die Wahl gilt nur hier und wird nicht synchronisiert:
    Schaltet eines von drei Geräten ab, synchronisieren die beiden anderen weiter (Wunsch vom 17.11.2026)."""
    if modul_wechselt(daten_ordner, aus_):
        ziele = {k: ({f: w for f, w in v.items() if f != ABGEMELDET} if isinstance(v, dict) else v)        # eine Abmeldung von früher gilt nicht für das nächste Abschalten
                 for k, v in sicherung.geraet_lesen(daten_ordner)["sync_ziele"].items()}
        sicherung.geraet_aendern(daten_ordner, **{"abgleich_aus": bool(aus_), "abgleich_abgemeldet": False, "abgleich_allein": False, "abgleich_partner": False,
                                                 "abgleich_zaehlung": {}, "sync_ziele": ziele})



def modul_wechselt(daten_ordner: str, aus_: bool) -> bool:
    """Schaltet aus_ das Modul „Synchronisieren“ dieses Geräts um (anderer Wert als in geraet.json)? Dann setzt modul_setzen Zählstand und
    Partner zurück, und das gehört unter _SCHLOSS: Ein laufender Sync schriebe sonst am Ende seinen alten Stand darüber."""
    return bool(sicherung.geraet_lesen(daten_ordner)["abgleich_aus"]) != bool(aus_)

def aus(daten_ordner: str) -> bool:
    """Modul „Synchronisieren“ abgeschaltet: Dann findet auf diesem Gerät kein Synchronisieren mehr statt, weder von Hand noch automatisch noch als Speicherort.
    Vorher geht genau ein letztes Synchronisieren hinaus (letzter_offen): Darin meldet sich das Gerät ab, damit die anderen richtig zählen."""
    if not daten_ordner:
        return False
    g = sicherung.geraet_lesen(daten_ordner)
    return bool(g["abgleich_aus"]) and (bool(g["abgleich_abgemeldet"]) or not g["schluessel"])   # ohne Passwort war nie ein Sync eingerichtet: nichts zu melden


def letzter_offen(daten_ordner: str) -> bool:
    """Ist das Modul abgeschaltet, aber das letzte Synchronisieren (zum Abmelden) noch nicht gelaufen?"""
    return bool(daten_ordner) and bool(sicherung.geraet_lesen(daten_ordner)["abgleich_aus"]) and not aus(daten_ordner)


def abmelden_nach(daten_ordner: str, ziel) -> None:
    """Nach den Läufen eines Durchgangs (ziel: der Ordner oder None): abmelden, wenn das letzte Synchronisieren offen war und die Abmeldung an jedem
    eingerichteten Ziel angekommen ist (sync_ziele, ABGEMELDET). Sonst bleibt es offen, und die Automatik versucht die übrigen Ziele weiter:
    Ein Ziel, das gerade nicht dran oder nicht erreichbar war, zählte das Gerät sonst für immer als aktiv."""
    if not letzter_offen(daten_ordner):
        return
    g = sicherung.geraet_lesen(daten_ordner)
    ziele = [k for k, ja in _eingerichtet(g, ziel).items() if ja and k in g["sync_ziele"]]   # ein Ziel, das nie lief (Freigabe ohne Dienst), kennt das Gerät nicht
    angekommen = lambda k: isinstance(s := g["sync_ziele"].get(k), dict) and s.get(ABGEMELDET) is True
    if ziele and all(angekommen(k) for k in ziele):
        abmelden(daten_ordner)


def abmelden(daten_ordner: str) -> None:
    """Das letzte Synchronisieren ist durch: ab jetzt keiner mehr."""
    if sicherung.geraet_lesen(daten_ordner)["abgleich_aus"]:
        sicherung.geraet_aendern(daten_ordner, **{"abgleich_abgemeldet": True})


ABMELDEN_WARTEN = 3.0                                      # Sekunden je Anfrage an Server und GitHub beim Abmelden vor den Werkseinstellungen
ABMELDEN_GESAMT = 15.0                                     # Sekunden für die ganze Abmeldung: danach kein weiteres Ziel (ein Sync stellt viele Anfragen)
ABMELDEN_FEHLER = "Werkseinstellungen: Abmelden"


def abmelden_versuchen(db, daten_ordner: str, ziele_holen) -> None:
    """Werkseinstellungen: ein letztes Synchronisieren mit abgemeldet=True an jedes eingetragene Ziel (ziele_holen(warten) -> Liste), damit die anderen
    Geräte dieses nicht weiter zählen. Nur ein Versuch: Jeder Fehler wird geschluckt und mit Art und Stapel, ohne Meldungstext protokolliert (Pfade und Adressen
    gehören nicht ins Protokoll); das Zurücksetzen danach läuft immer. Ohne eingerichtetes Synchronisieren (kein Passwort, schon abgemeldet) kein Versuch.
    Nach ABMELDEN_GESAMT Sekunden kein weiteres Ziel; in der Web-App ohne Server (Pyodide) nur Ordner-Ziele."""
    if aus(daten_ordner) or not sicherung.geraet_lesen(daten_ordner)["schluessel"]:
        return
    frist = time.monotonic() + ABMELDEN_GESAMT
    try:
        ziele = ziele_holen(ABMELDEN_WARTEN)
        sicherung.geraet_aendern(daten_ordner, **{"abgleich_aus": True})          # wie „Modul aus“: der folgende Sync trägt abgemeldet=True
    except Exception as e:
        protokoll.fehler(ABMELDEN_FEHLER, e, drosseln=False)
        return
    if sys.platform == "emscripten":                         # die Anfrage im Browser hat keine Zeitgrenze: ein hängender Server hielte das Zurücksetzen auf
        ziele = [z for z in ziele if not isinstance(z, (sicherung.NetzZiel, sicherung.GitHubZiel))]
    for ziel in ziele:
        if time.monotonic() > frist:
            print(f"{ABMELDEN_FEHLER}: Frist abgelaufen", flush=True)
            return
        try:
            synchronisieren(db, daten_ordner, ziel)
        except Exception as e:                               # ein Ziel, das nicht antwortet, hält die anderen und das Zurücksetzen nicht auf
            protokoll.fehler(ABMELDEN_FEHLER, e, drosseln=False)


def _abgemeldet(inhalt: bytes) -> bool:
    """Steht in der Datei eines Geräts, dass es sich abgemeldet hat? Bei unlesbarem Inhalt False."""
    return _oben(inhalt).get("abgemeldet") is True


def _oben(inhalt: bytes) -> dict:
    """Die oberste Ebene des Inhalts einer Sync-Datei; bei unlesbarem Inhalt {}."""
    try:
        d = json.loads(inhalt.decode("utf-8"))
    except (ValueError, AttributeError, RecursionError):
        return {}
    return d if isinstance(d, dict) else {}


def _zaehlung(g: dict) -> dict:
    """Die gemerkte Zählung je Ziel aus der Gerätedatei; ein falscher Typ (beschädigte geraet.json) gilt wie keine Zählung."""
    z = g.get("abgleich_zaehlung")
    return z if isinstance(z, dict) else {}


def _geraete(eintrag, feld: str) -> set:
    """Die Gerätenamen unter „feld“ eines Zählungseintrags; Unbrauchbares (kein Objekt, keine Liste, kein Text) zählt nicht."""
    namen = eintrag.get(feld) if isinstance(eintrag, dict) else None
    return {n for n in namen if isinstance(n, str)} if isinstance(namen, list) else set()


def zaehlen(g: dict) -> tuple:
    """-> (Geräte, die außer diesem noch synchronisieren; Geräte, die sich abgemeldet haben), über alle Ziele, jedes Gerät einmal.
    Eine beschädigte Zählung in der Gerätedatei zählt wie keine, damit die Seite „Synchronisieren“ nicht dauerhaft mit 500 scheitert."""
    z = _zaehlung(g).values()
    aktiv = set().union(*(_geraete(v, "aktiv") for v in z))
    weg = set().union(*(_geraete(v, "weg") for v in z)) - aktiv
    return aktiv, weg


# Ein Sync zur Zeit: Automatik, Zurückkehren in die App und „Jetzt synchronisieren“ teilen sich Stand und Dateien.
# Reihenfolge der Schlösser, überall gleich: erst _SCHLOSS, dann db.lock, dann sicherung._schloss. Wer db.lock hält, wartet nie auf _SCHLOSS
# (sonst Verklemmung mit der Automatik). RLock: Die Routen /api/abgleich* halten es und rufen darin synchronisieren.
_SCHLOSS = threading.RLock()
# Gesamtfrist eines Laufs: Er hält _SCHLOSS, und jede Datei eines anderen Geräts ist eine eigene Anfrage (GitHub bis 15 s Aufbau plus 3 × 15 s Lesen,
# also bis 60 s je Datei). Nach SYNC_GESAMT Sekunden wird keine weitere Datei gelesen; so warten Passwortwechsel, Wiederherstellen und „Jetzt
# synchronisieren“ höchstens die Frist plus eine Datei. 90 s: Eine Datei im schlechtesten Fall passt ganz hinein; ohne Netz dauerte ein
# Lauf mit 10 Dateien zu je 200 Tagen 1,7 s, unverändert 0,01 s (gemessen 09.12.2026 unter Volllast), die Frist trifft also nur ein langsames Ziel. Das bis dahin Gelesene wird zusammengeführt und gemerkt, nur die eigene Datei nicht abgelegt:
# So kommt auch bei dauerhaft langsamem Ziel jeder Lauf ein Stück weiter.
SYNC_GESAMT = 90.0
UEBERNOMMEN_HINWEIS = " Änderungen der anderen Geräte sind übernommen, deine eigenen gehen hinaus, sobald das Synchronisieren wieder gelingt."   # statt „Daten unverändert“, wenn erst das Hochladen scheitert
SYNC_FRIST = "Das Synchronisieren dauert zu lange. Der Rest folgt beim nächsten Synchronisieren."   # nicht ZIEL_WEG: Gelesenes ist schon übernommen
STAND = "stand"                                            # in der Rückgabe von synchronisieren: Datenstand (db.gen), den die eigene Datei enthält (für die Automatik)


def synchronisieren(db, daten_ordner: str, ziel, passwort: str = None, jetzt: datetime = None) -> dict:
    """Nacheinander, nie gleichzeitig (sonst überschreibt ein Lauf die Merkliste des anderen, GitHub meldet 409, unter Windows scheitert os.replace)."""
    with _SCHLOSS:
        return _synchronisieren(db, daten_ordner, ziel, passwort, jetzt)


def _hoehere_version(bisher: str, fremd) -> str:
    """Die höhere von zwei App-Versionen (funktionen.md 8.3). „fremd“ kommt aus dem Kopf einer fremden Datei und zählt nur in der Form
    JJJJMMTT.HHMM (update.VERSION_FORM, gleich lang, also als Text vergleichbar); sonst bleibt „bisher“."""
    if isinstance(fremd, str) and update.VERSION_FORM.fullmatch(fremd) and fremd > (bisher or ""):
        return fremd
    return bisher


BIS_UPDATE = "@"                                           # Merkwert „Abdruck@App-Version“: Datei gilt nur mit dieser App-Version als gelesen


def _merkwert(abdruck: str, ganz: bool) -> str:
    """Wert der Merkliste für eine fremde Datei. ganz False (Profil, das erst eine neuere App kennt): mit der eigenen App-Version, damit die
    Datei bis zum Update als gelesen gilt (keine Kopie vor dem Synchronisieren je Lauf) und nach dem Update neu gelesen wird."""
    return abdruck if ganz else f"{abdruck}{BIS_UPDATE}{urheber.VERSION}"


def _uebersprungen_gemerkt(g: dict) -> dict:
    """Die gemerkten Zähler übersprungener Sätze je Datei (geraet.json sync_uebersprungen, U1). Unbrauchbares (beschädigte Datei) fällt weg:
    Ein Zähler gilt nur mit Abdruck als Text und einer ganzen Zahl von 1 bis MAX_SAETZE (mehr Sätze hat keine Datei)."""
    z = g.get("sync_uebersprungen")
    if not isinstance(z, dict):
        return {}
    return {k: v for k, v in z.items() if isinstance(v, dict) and isinstance(v.get("abdruck"), str) and type(v.get("zahl")) is int and 0 < v["zahl"] <= MAX_SAETZE}


class _SyncLauf:
    """Zustand eines Laufs von _synchronisieren, den die Schritte (holen, vergleichen, übernehmen, hochladen, melden) gemeinsam lesen und ändern.
    g ist der Stand des Geräts (geraet.json); er kann sich im Lauf ändern (fremden_schluessel_merken), deshalb lesen ihn alle Schritte über lauf.g."""

    def __init__(self, db, daten_ordner: str, ziel, passwort: str | None, g: dict, zeit: str, frist: float):
        """Legt den Ausgangszustand an. Fehler: ValueError, wenn Schlüssel oder Salz in g kein Hex sind."""
        self.db, self.daten_ordner, self.ziel, self.passwort, self.g, self.zeit, self.frist = db, daten_ordner, ziel, passwort, g, zeit, frist
        self.eigener, self.salz, self.runden = bytes.fromhex(g["schluessel"]), bytes.fromhex(g["salz"]), g["runden"]   # zusammen festhalten: g kann sich im Lauf ändern
        self.ergebnis = {"zeit": zeit, "ok": True, "fehler": "", "geraete": 0, "uebernommen": 0, "gesperrt": 0, "uebersprungen": 0}
        self.merk = getattr(ziel, "merk", "")                # zweites Ziel (eigener Server): eigene Merkliste, damit sich Ordner und Server nicht gegenseitig vergessen
        self.fehler, self.eigene_datei = "", sicherung.sync_name(g["geraet"])
        self.gesichert = False
        self.eigener_stand = getattr(ziel, "eigener_stand", False)
        self.gelesen = {k: v for k, v in g["abgleich_gelesen"].items() if not self.dieses_ziel(k)}   # die Merkliste der anderen Ziele bleibt
        self.uebersprungen_alt = _uebersprungen_gemerkt(g)
        self.uebersprungen = {k: v for k, v in self.uebersprungen_alt.items() if not self.dieses_ziel(k)}   # ebenso; die dieses Ziels entstehen je Lauf neu
        self.abgeleitet = {}                                  # (Salz, Runden) -> [Schlüssel aus dem Passwort, Probe bestanden], je Lauf einmal gerechnet (_schluessel_fuer)
        self.gepruefte, self.zu_neu, self.verschwunden, self.abgebrochen = [], False, False, False   # Durchgang 1: (Name, Abdruck, Sätze, merken) jeder neuen Datei, die sich lesen lässt
        self.nachweis_falsch = False                          # die Ablage hat den Lese-Nachweis abgewiesen: derselbe Schlüssel fiele bei jeder weiteren Datei durch
        self.aktiv, self.weg = set(), set()                   # Geräte an diesem Ziel: synchronisieren noch / haben sich abgemeldet
        self.neueste_app = g["sync_app_neueste"]              # Dateien im Zweig „unverändert“ werden nicht geöffnet: deshalb nie zurücksetzen, nur erhöhen
        self.geraete = _gemerkte_geraete(g)                   # Stand und App-Version der anderen Geräte für die Liste der Karte
        self.staende = _gemerkte_staende(g)                   # je Ziel: neuester gelesener Stand jeder Datei (wieder eingespielte ältere Dateien)
        self.namen = []
        self.bestand = None                                   # die eigenen Sätze (db.saetze), erst bei der ersten geänderten Datei gelesen
        self.abgelegt = False                                 # die eigene Datei ging in diesem Lauf hinaus (für die Protokollzeile)

    def dieses_ziel(self, k: str) -> bool:
        """Ob ein Schlüssel der Merkliste zu diesem Ziel gehört (eigene Vorsilbe merk; ohne merk alle ohne Vorsilbe MERKER)."""
        return k.startswith(self.merk) if self.merk else not k.startswith(MERKER)


def _synchronisieren(db, daten_ordner: str, ziel, passwort: str = None, jetzt: datetime = None) -> dict:
    """Ein Synchronisieren in zwei Durchgängen (funktionen.md 8.3): erst alle Dateien der anderen Geräte lesen und prüfen, dann zusammenführen.
    Kommt eine Datei aus einer neueren App (ZU_NEU), wird nichts zusammengeführt und die eigene Datei nicht abgelegt; andere Fehler gelten je Datei.
    Nach SYNC_GESAMT kommt nur das schon Gelesene herein (gemerkt), dann SicherungFehler mit wiederholen.
    Schreibt das Ergebnis in den Stand des Geräts (auch bei Fehlern) und gibt es zurück. SicherungFehler/SyncFehler mit Text für die Oberfläche.
    Schritte: _holen (mit _vergleichen je Datei), _uebernehmen, bei Fristablauf _abbruch_merken, sonst _hochladen, dann _melden."""
    if aus(daten_ordner):
        raise SyncFehler(ABGESCHALTET)
    zeit = (jetzt or datetime.now()).isoformat(timespec="seconds")
    frist = time.monotonic() + SYNC_GESAMT
    g = sicherung.geraet_lesen(daten_ordner)
    try:
        if not g["schluessel"]:
            raise sicherung.SicherungFehler(sicherung.KEIN_PASSWORT)
        if ziel is None:
            raise sicherung.SicherungFehler(sicherung.KEIN_ZIEL)
        lauf = _SyncLauf(db, daten_ordner, ziel, passwort, g, zeit, frist)
        try:
            _holen(lauf)
            db.lebende = lebende_kennungen({**lauf.g, "sync_geraete": lauf.geraete}, lauf.aktiv - lauf.weg, lauf.weg)
            if lauf.zu_neu:                                   # nichts zusammenführen, ablegen oder als gelesen merken: Nach dem Update liest der nächste Lauf alles neu
                lauf.ergebnis.update(ok=False, fehler=ZU_NEU)
                sicherung.geraet_aendern(daten_ordner, **{"abgleich": lauf.ergebnis, "sync_app_neueste": lauf.neueste_app})
                return lauf.ergebnis
            _uebernehmen(lauf)
            if lauf.abgebrochen:                              # Zählung, Abmelden und eigene Datei erst, wenn ein Lauf alle Dateien gesehen hat
                _abbruch_merken(lauf)
            ergebnis_merken, abmeldung, stand = _hochladen(lauf)
        except OSError as e:
            f = sicherung.SicherungFehler(_hochladen_text(sicherung.ziel_fehler(e), lauf.ergebnis["uebernommen"]))
            f.wiederholen, f.uebernommen = sicherung.voruebergehend(e), lauf.ergebnis["uebernommen"]
            raise f
    except ValueError as e:
        sicherung.geraet_aendern(daten_ordner, **{"abgleich": {"zeit": zeit, "ok": False, "fehler": fehlertext(e), "geraete": 0, "uebernommen": getattr(e, "uebernommen", 0), "gesperrt": 0, "uebersprungen": 0}},
                                 **_ziel_merken(daten_ordner, ziel, zeit, False, getattr(e, "wiederholen", False)))
        raise
    return _melden(lauf, ergebnis_merken, abmeldung, stand)


def _hochladen_text(text: str, uebernommen: int) -> str:
    """Meldung eines Zielfehlers beim Synchronisieren: Ist schon etwas übernommen (uebernommen > 0), steht statt „Daten unverändert“ UEBERNOMMEN_HINWEIS."""
    return text.removesuffix(sicherung.UNVERAENDERT) + UEBERNOMMEN_HINWEIS if uebernommen else text


def uebernommen_nachtragen(fehler: ValueError, uebernommen: int) -> None:
    """Trägt die übernommene Zahl aller Ziele eines Laufs in den ersten Fehler ein und ergänzt seine Meldung, wenn sie sie noch nicht nennt
    (das Ziel, das scheiterte, hatte selbst nichts übernommen, ein früheres Ziel schon)."""
    if uebernommen and not getattr(fehler, "uebernommen", 0):
        fehler.args = (_hochladen_text(str(fehler), uebernommen),)
    fehler.uebernommen = uebernommen


def _holen(lauf: _SyncLauf) -> None:
    """Durchgang 1: Liste des Ziels holen und jede fremde Datei lesen und prüfen (_datei_holen), noch nie gelesene zuerst.
    Bricht bei SYNC_GESAMT ab (lauf.abgebrochen). Fehler: OSError des Ziels (Liste, Lesen, Nachweis), ValueError aus dem Schlüssel."""
    lauf.namen = sorted(lauf.ziel.sync_namen())
    schreib_schluessel_setzen(lauf.daten_ordner, lauf.ziel, lauf.passwort, lauf.abgeleitet)   # auch zum Lesen: die Ablage gibt Dateien nur mit Nachweis heraus (seit 10.12.2026)
    # noch nie gelesene Dateien zuerst: Bricht die Frist einen Lauf ab, kommt der nächste trotzdem weiter
    # shortcut: eine geänderte, schon gemerkte Datei hinter vielen anderen kann bei dauerhaft langsamem Ziel liegen bleiben; dann reihum lesen
    for name in sorted(lauf.namen, key=lambda n: (lauf.merk + n in lauf.g["abgleich_gelesen"], n)):
        if name == lauf.eigene_datei:
            continue
        if lauf.nachweis_falsch:                              # nicht mehr fragen: Auf 8793 zählte jede Datei gegen die Lese-Sperre (ziele.LESE_VERSUCHE)
            lauf.ergebnis["gesperrt"] += 1
            lauf.aktiv.add(name)
            continue
        if time.monotonic() > lauf.frist:                     # das schon Gelesene kommt noch herein (siehe SYNC_GESAMT)
            lauf.abgebrochen = True
            break
        if not _laut_liste_unveraendert(lauf, name):
            _datei_holen(lauf, name)
    offenen_schluessel_merken(lauf.daten_ordner, lauf.ziel)


# (Datenordner, Merkname) -> (Kennung, Abdruck) der zuletzt gelesenen fremden Datei, nur im Speicher: Nach einem Neustart lädt der erste Lauf
# an GitHub jede Datei einmal (der eigene Server braucht die Merkliste nicht, siehe _laut_liste_unveraendert). Kennung: die Prüfsumme, die die Liste des Ziels nennt (Ablage SHA-256, GitHub Blob-sha), aus dem gelesenen Inhalt gerechnet
_GELADEN = {}


def _laut_liste_unveraendert(lauf: _SyncLauf, name: str) -> bool:
    """Nennt die Liste des Ziels für die Datei dieselbe Kennung wie beim letzten Lesen, und gilt sie seitdem als gelesen: ohne Laden wie
    unverändert zählen (Leistung: je Lauf eine Anfrage je Gerät weniger). Ohne Kennung in der Liste (Ordner) oder ohne gemerkte Angaben: False."""
    kennung = getattr(lauf.ziel, "kennung", lambda _: None)(name)
    # am eigenen Server ist die Kennung die SHA-256 der Datei, also schon der Abdruck: gilt auch nach einem Neustart
    gemerkt = (kennung, kennung) if getattr(lauf.ziel, "summe_vergleichen", False) else _GELADEN.get((lauf.daten_ordner, lauf.merk + name))
    if not kennung or not gemerkt or gemerkt[0] != kennung or "angaben" not in lauf.geraete.get(name, {}):
        return False
    if lauf.g["abgleich_gelesen"].get(lauf.merk + name) not in (gemerkt[1], _merkwert(gemerkt[1], False)):
        return False
    _unveraendert_zaehlen(lauf, name, None, gemerkt[1])
    return True


def _datei_holen(lauf: _SyncLauf, name: str) -> None:
    """Eine fremde Datei lesen und vergleichen. Fehler je Datei landen in lauf (verschwunden, gesperrt, fehler, zu_neu), die anderen Dateien gehen weiter.
    Fehler: OSError des Ziels außer DateiFehlt, FileNotFoundError und NachweisFehler."""
    try:
        _vergleichen(lauf, name, lauf.ziel.lesen(name))
    except (sicherung.DateiFehlt, FileNotFoundError):         # zwischen Liste und Lesen verschwunden (Gerät eben entfernt): ohne sie weiter
        lauf.verschwunden = True
    except sicherung.NachweisFehler as e:                     # die Ablage gibt die Datei ohne passenden Schlüssel nicht heraus: wie gesperrt, Passwortfrage
        lauf.ergebnis["gesperrt"] += 1
        lauf.aktiv.add(name)
        lauf.fehler, lauf.nachweis_falsch = str(e), True
    except (sicherung.SicherungFehler, SyncFehler) as e:      # eine kaputte Datei hält die anderen nicht auf
        lauf.fehler = str(e) if isinstance(e, SyncFehler) else UNGUELTIG
        lauf.zu_neu = lauf.zu_neu or lauf.fehler == ZU_NEU


def _vergleichen(lauf: _SyncLauf, name: str, roh: bytes) -> None:
    """Eine gelesene Datei mit der Merkliste vergleichen: unverändert nur zählen (_unveraendert_zaehlen), ohne passenden Schlüssel als gesperrt zählen,
    sonst öffnen und prüfen (_neue_datei_pruefen). Fehler: SicherungFehler/SyncFehler bei einer kaputten oder fremden Datei."""
    abdruck = hashlib.sha256(roh).hexdigest()
    if hasattr(lauf.ziel, "kennung_von"):                     # gilt erst, wenn der Abdruck als gelesen gemerkt ist (_laut_liste_unveraendert)
        _GELADEN[(lauf.daten_ordner, lauf.merk + name)] = (lauf.ziel.kennung_von(roh), abdruck)
    if lauf.g["abgleich_gelesen"].get(lauf.merk + name) in (abdruck, _merkwert(abdruck, False)):   # unverändert seit dem letzten Sync: nichts Neues darin
        _unveraendert_zaehlen(lauf, name, roh, abdruck)
        return
    k, neu = _schluessel_fuer(lauf.g, sicherung.kopf_lesen(roh), lauf.passwort, lauf.abgeleitet, begrenzt=True)
    if k is None:
        lauf.ergebnis["gesperrt"] += 1
        lauf.aktiv.add(name)
        return
    _neue_datei_pruefen(lauf, name, roh, abdruck, k, neu)


def _unveraendert_zaehlen(lauf: _SyncLauf, name: str, roh: bytes, abdruck: str) -> None:
    """Datei unverändert seit dem letzten Sync: Merkwert, Gerät, Zustand (aktiv/abgemeldet) und den Hinweis auf übersprungene Sätze übernehmen.
    roh None: nicht geladen (_laut_liste_unveraendert), die Angaben sind dann schon gemerkt."""
    merk_name = lauf.merk + name
    lauf.gelesen[merk_name] = lauf.g["abgleich_gelesen"][merk_name]
    lauf.ergebnis["geraete"] += 1
    (lauf.weg if merk_name in lauf.g["abgleich_weg"] else lauf.aktiv).add(name)
    alt = lauf.uebersprungen_alt.get(merk_name)
    if alt and alt["abdruck"] == abdruck:                                  # U1: der Hinweis bleibt, solange die Datei gleich ist
        lauf.uebersprungen[merk_name] = alt
        lauf.ergebnis["uebersprungen"] += alt["zahl"]
    # gelesen vor dieser Liste oder mit einer App ohne Angaben (vor 01.12.2026): Angaben einmal nachholen; _merkbar schreibt „angaben“ immer
    if roh is not None and "angaben" not in lauf.geraete.get(name, {}) and (datei := _datei_ansehen(lauf.g, roh)):
        lauf.geraete[name] = _merkbar(*datei)


def _neue_datei_pruefen(lauf: _SyncLauf, name: str, roh: bytes, abdruck: str, k: bytes, neu: bool) -> None:
    """Eine neue oder geänderte Datei mit Schlüssel k öffnen und prüfen; ihre Sätze kommen in lauf.gepruefte für Durchgang 2.
    neu: Der Schlüssel kam eben aus dem Passwort und wird gemerkt. Fehler: SyncFehler(UNGUELTIG) bei falscher Art oder umbenannter Datei,
    SicherungFehler/SyncFehler aus dem Auspacken und Lesen des Pakets."""
    kopf, inhalt = sicherung.auspacken(roh, schluessel=k)
    if neu:                                                   # das Passwort passt: Schlüssel gleich merken, auch wenn der Inhalt danach scheitert
        lauf.g = sicherung.fremden_schluessel_merken(lauf.daten_ordner, sicherung.kopf_lesen(roh)["salz"].hex(), k.hex())
    if kopf["art"] != "abgleich" or name != sicherung.sync_name(kopf.get("geraet", "")):   # umbenannt (Betreiber des Speicherorts)
        raise SyncFehler(UNGUELTIG)
    lauf.neueste_app = _hoehere_version(lauf.neueste_app, kopf.get("app"))
    erstellt = _geraet_angaben(kopf)["erstellt"]
    # shortcut: „erstellt“ ist Ortszeit ohne Zone; in der doppelten Herbststunde oder nach Zurückstellen der Uhr gilt eine neuere
    # Datei als älter, ihr Abmelden oder Wiederkommen wirkt erst, wenn die Uhr den gemerkten Stand überholt (Inhalte zählen je Eintrag
    # weiter). Erst ändern, wenn das Format eine Zeit mit Zone oder einen Zähler trägt.
    aelter = erstellt < lauf.staende.get(lauf.merk + name, "")
    if not aelter:
        lauf.staende[lauf.merk + name] = erstellt
    if erstellt >= _geraet_angaben(lauf.geraete.get(name, {}))["erstellt"]:   # die Liste zeigt den neuesten Stand über alle Ziele
        lauf.geraete[name] = _merkbar(kopf, inhalt)
    if lauf.bestand is None:                                  # einmal je Lauf: Durchgang 1 ändert die eigenen Sätze nicht
        lauf.bestand = lauf.db.saetze()
    saetze, profile_fehlen = _paket_lesen(inhalt, lauf.bestand)
    # Profile, die erst eine neuere App kennt: nur bis zum Update als gelesen merken, damit sie danach hereinkommen (Hinweis über sync_app_neueste)
    merken = not (profile_fehlen and _hoehere_version(urheber.VERSION, kopf.get("app")) != urheber.VERSION)
    lauf.gepruefte.append((name, abdruck, saetze, merken))
    # eine wieder eingespielte ältere Datei ändert den Zustand des Geräts nicht (abgemeldet oder aktiv), nur ihre Inhalte zählen je Eintrag
    abgemeldet = lauf.merk + name in lauf.g["abgleich_weg"] if aelter else _abgemeldet(inhalt)
    (lauf.weg if abgemeldet else lauf.aktiv).add(name)


def _vor_dem_einspielen_sichern(lauf: _SyncLauf) -> None:
    """Bevor fremde Einträge hereinkommen: den Stand dieses Geräts sichern, je Lauf einmal und nur, wenn wirklich etwas eingespielt wird.
    Fehler: SyncFehler(SICHERUNG_LOKAL), wenn die eigene Platte oder die Rechte die Kopie verhindern."""
    if not lauf.gesichert:
        try:
            vor_sync_sichern(lauf.db, lauf.daten_ordner)
        except (OSError, sqlite3.Error):          # eigene Platte oder Rechte (sqlite3 meldet beides als OperationalError), nicht das Ziel: eigener Text, kein stilles Wiederholen
            raise SyncFehler(SICHERUNG_LOKAL)
        lauf.gesichert = True


def _uebernehmen(lauf: _SyncLauf) -> None:
    """Durchgang 2: die Sätze jeder geprüften Datei zusammenführen, als gelesen merken und zählen (übernommen, übersprungen)."""
    for name, abdruck, fremd, merken in lauf.gepruefte:
        r = zusammenfuehren(lauf.db, fremd, lambda: _vor_dem_einspielen_sichern(lauf))
        lauf.gelesen[lauf.merk + name] = _merkwert(abdruck, merken)
        lauf.ergebnis["geraete"] += 1
        lauf.ergebnis["uebernommen"] += r["uebernommen"]
        if r["uebersprungen"]:
            lauf.uebersprungen[lauf.merk + name] = {"abdruck": abdruck, "zahl": r["uebersprungen"]}
            lauf.ergebnis["uebersprungen"] += r["uebersprungen"]
        if "fremde_uhr" in r:
            lauf.ergebnis["fremde_uhr"] = _fremde_uhr_merken(lauf, r["fremde_uhr"])


def _fremde_uhr_merken(lauf: _SyncLauf, uhr: dict) -> dict:
    """Die neu übernommene Uhr eines anderen Geräts mit dessen Namen aus der Liste der Geräte (sonst leer) in geraet.json merken (FREMDE_UHR):
    Mit mehreren Zielen überschreibt jeder Lauf das Ergebnis, und die Oberfläche zeigt den Hinweis erst beim nächsten Zeichnen. -> {kennung, name}."""
    gemerkt = {"kennung": uhr["kennung"], "name": _geraet_angaben(lauf.geraete.get(sicherung.sync_name(uhr["geraet"]), {}))["eigener_name"]}
    sicherung.geraet_aendern(lauf.daten_ordner, **{FREMDE_UHR: gemerkt})
    return gemerkt


def _abbruch_merken(lauf: _SyncLauf) -> None:
    """Nach SYNC_GESAMT: das schon Zusammengeführte merken, dann abbrechen. Fehler: immer SicherungFehler(SYNC_FRIST) mit wiederholen."""
    # nicht erreichte Dateien und die eigene behalten ihren Merkwert: sonst führte der nächste Lauf sie neu zusammen und legte neu ab
    # weg der zusammengeführten Dateien nachführen: Der nächste Lauf öffnet sie als „unverändert“ nicht und nimmt weg aus der Merkliste
    g, merk = lauf.g, lauf.merk
    zusammengefuehrt = {merk + n for n, *_ in lauf.gepruefte}
    weg_liste = [k for k in g["abgleich_weg"] if k not in zusammengefuehrt] + [merk + n for n, *_ in lauf.gepruefte if n in lauf.weg]
    sicherung.geraet_aendern(lauf.daten_ordner, **{"abgleich_gelesen": {**g["abgleich_gelesen"], **lauf.gelesen}, "abgleich_weg": weg_liste,
                                                   "sync_uebersprungen": {**{k: v for k, v in lauf.uebersprungen_alt.items() if k not in lauf.gelesen}, **lauf.uebersprungen},
                                                   "sync_geraete": lauf.geraete, "sync_stand": lauf.staende, "sync_app_neueste": lauf.neueste_app})
    frist_fehler = sicherung.SicherungFehler(SYNC_FRIST)
    frist_fehler.wiederholen = True
    raise frist_fehler


def _abmelden_pruefen(lauf: _SyncLauf) -> tuple[dict, set, bool, bool]:
    """Zählung der Geräte je Ziel und ob dieses Gerät sich mit diesem Lauf abmeldet. -> (zaehlung, alle_aktiv, allein, abmeldung)"""
    g = lauf.g
    zaehlung = {**{k: v for k, v in _zaehlung(g).items() if isinstance(v, dict)}, lauf.merk: {"aktiv": sorted(lauf.aktiv), "weg": sorted(lauf.weg)}}
    alle_aktiv, alle_weg = zaehlen({"abgleich_zaehlung": zaehlung})
    # Allein übrig: Alle anderen haben sich abgemeldet. Dann hört auch dieses Gerät auf und meldet sich mit diesem Sync selbst ab.
    # Nur wer seit dem Einschalten schon einen Partner hatte: Sonst schaltete sich das erste Gerät, das wieder einschaltet, sofort wieder ab.
    allein = not g["abgleich_aus"] and g["abgleich_partner"] and not alle_aktiv and bool(alle_weg) and not lauf.fehler and not lauf.verschwunden
    return zaehlung, alle_aktiv, allein, bool(g["abgleich_aus"]) or allein


def _hochladen(lauf: _SyncLauf) -> tuple[dict, bool, int]:
    """Abmeldung prüfen, die eigene Datei packen und ablegen, wenn sich ihr Inhalt geändert hat oder sie am Ziel fehlt; Merkliste für geraet.json bauen.
    -> (ergebnis_merken, abmeldung, stand). Fehler: OSError des Ziels (NachweisFehler beim Ablegen landet in lauf.fehler)."""
    g, merk, ziel = lauf.g, lauf.merk, lauf.ziel
    zaehlung, alle_aktiv, allein, abmeldung = _abmelden_pruefen(lauf)
    stand = lauf.db.gen                                       # stand vor dem Paket: was danach gespeichert wird, ist nicht darin
    eigenes, abdruck = _eigenes_paket(lauf.db, stand, abmeldung, eigene_angaben(g))
    veraltet = g["abgleich_format"] != sicherung.FORMAT and not lauf.eigener_stand   # die eigene Datei liegt noch im alten Format im Ordner (Stand vor einem Update)
    # Was dort liegt, steht in der Merkliste dieses Ziels (ein anderes Ziel ändert daran nichts). Das alte gemeinsame abgleich_inhalt
    # (bis 29.11.2026) wird nicht mehr gelesen: Es sagt nicht, in welchem Ziel die Datei lag; ohne Eintrag legt jedes Ziel einmal neu ab.
    merkwert = _eigener_merkwert(ziel, abdruck, getattr(ziel, "summen", {}).get(lauf.eigene_datei, ""))
    schreiben = merkwert != g["abgleich_gelesen"].get(merk + lauf.eigene_datei) or lauf.eigene_datei not in lauf.namen or veraltet
    schreiben = schreiben or _eigene_datei_kaputt(lauf)
    abgewiesen = False
    if schreiben:                                                         # sonst nicht schreiben (jede Datei kostet einen Upload)
        schreib_schluessel_setzen(lauf.daten_ordner, ziel, lauf.passwort, lauf.abgeleitet)
        gepackt = sicherung.packen(eigenes, "abgleich", lauf.eigener, lauf.salz, lauf.runden, g["geraet"], lauf.zeit)
        try:
            ziel.ablegen(lauf.eigene_datei, gepackt)
            lauf.abgelegt = True
            offenen_schluessel_merken(lauf.daten_ordner, ziel)
            merkwert = _eigener_merkwert(ziel, abdruck, hashlib.sha256(gepackt).hexdigest())
        except sicherung.NachweisFehler as e:                          # die Ablage kennt dieses Gerät nicht: melden, „gesperrt“ bleibt (Passwortfrage)
            lauf.fehler, abgewiesen = str(e), True
    ergebnis_merken = {"abgleich_gelesen": lauf.gelesen}
    if not abgewiesen:                                                    # abgewiesen liegt dort der alte Stand: der nächste Lauf schreibt neu
        lauf.gelesen[merk + lauf.eigene_datei] = merkwert
        ergebnis_merken.update({} if lauf.eigener_stand else {"abgleich_format": sicherung.FORMAT})
    weg_liste = [k for k in g["abgleich_weg"] if not lauf.dieses_ziel(k)] + [merk + n for n in sorted(lauf.weg)]
    ergebnis_merken.update(**{"abgleich_zaehlung": zaehlung, "abgleich_weg": weg_liste, "sync_app_neueste": lauf.neueste_app,
                              "sync_uebersprungen": lauf.uebersprungen, "sync_geraete": lauf.geraete, "sync_stand": lauf.staende},
                           **({"abgleich_partner": True} if alle_aktiv else {}),
                           **({"abgleich_aus": True, "abgleich_allein": True} if allein else {}))
    return ergebnis_merken, abmeldung, stand


def _eigene_datei_kaputt(lauf: _SyncLauf) -> bool:
    """Ob die eigene Datei im Ziel nicht mehr zu lesen ist (halber Upload, beschädigt): Dann legt der Lauf sie neu ab, auch ohne eigene Änderung.
    Nur bei Zielen ohne Kennung der Datei in der Liste (Ordner, Drive); Server und GitHub melden Änderungen selbst, dort kein zusätzliches Lesen."""
    ziel = lauf.ziel
    if lauf.eigene_datei not in lauf.namen or hasattr(ziel, "kennung") or getattr(ziel, "summe_vergleichen", False):
        return False
    try:
        roh = ziel.lesen(lauf.eigene_datei)
        kopf = sicherung.kopf_lesen(roh)
        if not sicherung.probe_stimmt(lauf.eigener, kopf):
            return True
        sicherung._entschluesseln(roh, kopf, lauf.eigener)                # nur die Prüfsumme des Pakets, ohne es zu entpacken
    except sicherung.SicherungFehler:                                     # auch DateiFehlt: beschädigt oder verschwunden
        return True
    except OSError:                                                       # Ziel gestört: ablegen scheiterte ebenso, der nächste Lauf versucht es wieder
        return False
    return False


def _eigenes_paket(db, stand: int, abmeldung: bool, angaben: dict) -> tuple:
    """Die eigene Datei (paket) und ihr Abdruck „Format:SHA-256“ (mit Format: nach einem Formatwechsel legt jedes Ziel neu ab). Bei gleichem
    Datenstand (db.gen steigt mit jedem Schreiben, auch beim Übernehmen), gleichen lebenden Geräten (paket kürzt die Fassungen danach) und
    gleichen Angaben die gemerkte, statt alle Sätze neu zu lesen. Die App-Version gehört in Schlüssel und Abdruck: Nach einem Update legt jedes
    Gerät einmal neu ab, sonst trägt seine Datei die alte Version und die Karte „Stand der Geräte“ meldet fälschlich „ältere App-Version“."""
    schluessel = (stand, db.geraet, db.lebende, abmeldung, json.dumps(angaben, sort_keys=True), FORMAT, sicherung.FORMAT, urheber.VERSION)
    gemerkt = db.paket_gemerkt
    if gemerkt is None or gemerkt[0] != schluessel:
        eigenes = paket(db, abgemeldet=abmeldung, angaben=angaben)
        gemerkt = db.paket_gemerkt = (schluessel, eigenes, f"{sicherung.FORMAT}:{urheber.VERSION}:{hashlib.sha256(eigenes).hexdigest()}")
    return gemerkt[1], gemerkt[2]


ABGELEGT = "abgelegt"                                      # in der Rückgabe von synchronisieren: die eigene Datei ging hinaus (nur für die Protokollzeile)


def _melden(lauf: _SyncLauf, ergebnis_merken: dict, abmeldung: bool, stand: int) -> dict:
    """Ergebnis und Merkliste in den Stand des Geräts schreiben -> Ergebnis mit STAND. Ein eingegebenes Passwort, das keine fremde Datei öffnet,
    wird als PASSWORT_FALSCH gemeldet statt still zu warten."""
    if lauf.passwort and lauf.ergebnis["gesperrt"] and not lauf.fehler:
        lauf.fehler = PASSWORT_FALSCH
    if lauf.fehler:
        lauf.ergebnis.update(ok=False, fehler=lauf.fehler)
    ok = lauf.ergebnis["ok"]
    sicherung.geraet_aendern(lauf.daten_ordner, **{"abgleich": lauf.ergebnis}, **ergebnis_merken, **_ziel_merken(lauf.daten_ordner, lauf.ziel, lauf.zeit, ok, False, ok and abmeldung))
    return {**lauf.ergebnis, STAND: stand, ABGELEGT: lauf.abgelegt}


def _eigener_merkwert(ziel, abdruck: str, summe: str) -> str:
    """Merkwert der eigenen Datei in einem Ziel: der Abdruck des Inhalts; am eigenen Server (summe_vergleichen) dazu die SHA-256 der Datei dort.
    Die Datei am Server kann ersetzt werden (etwa durch eine ältere): Dann passt die Summe aus der Liste nicht mehr, und das Gerät legt neu ab.
    Sonst nicht: packen würfelt jedes Mal einen neuen Einmalwert, und die anderen Geräte läsen eine unveränderte Datei jedes Mal neu."""
    return f"{abdruck}@{summe}" if getattr(ziel, "summe_vergleichen", False) else abdruck


ORDNER_SCHLUESSEL = "ordner"                               # Ziel ohne eigene Merkliste: der Ordner (Cloud-Ordner, Google Drive, Speicher der Seite)


def ziel_schluessel(ziel) -> str:
    """Kennung eines Ziels im Ergebnis je Ziel (sync_ziele): github, netz, ablage oder ordner."""
    return getattr(ziel, "merk", "").rstrip(":") or ORDNER_SCHLUESSEL


def _ziel_merken(daten_ordner: str, ziel, zeit: str, ok: bool, wiederholen: bool, abgemeldet: bool = False) -> dict:
    """Ergebnis dieses Ziels für geraet.json (sync_ziele), die der anderen Ziele bleiben: Ein Erfolg am Ordner löscht den Fehler bei GitHub nicht.
    Ohne Ziel ({}) nichts. Gemerkt werden nur Zeit, ok, ob es von selbst vergeht, welches Ziel (art des Ordners) und ob die Abmeldung
    angekommen ist (ABGEMELDET, für abmelden_nach), kein Fehlertext und keine Adresse."""
    if ziel is None:
        return {}
    schluessel = ziel_schluessel(ziel)
    art = ziel.art if schluessel == ORDNER_SCHLUESSEL else schluessel
    alle = sicherung.geraet_lesen(daten_ordner)["sync_ziele"]
    return {"sync_ziele": {**alle, schluessel: {"ziel": art, "zeit": zeit, "ok": ok, "wiederholen": wiederholen, **({ABGEMELDET: True} if abgemeldet else {})}}}


AUTOMATIK_ABSTAND = timedelta(minutes=10)                  # so oft sieht die Automatik nach Änderungen der anderen Geräte (Entscheidung des Entwicklers 20.12.2026, vorher 15; web/grundlage.js SYNC_TAKT gleich; eigener Server und GitHub: jede Minute die Liste, server._sync_netz/_sync_github);
                                                           # eigene Änderungen gehen sofort hinaus, beim Zurückkehren in die App synchronisiert die Oberfläche selbst
WIEDERHOLEN_NACH = (timedelta(minutes=1), timedelta(minutes=5), timedelta(minutes=15))   # nach einem Fehlschlag, der von selbst vergeht; danach der normale Takt


def faellig(zustand: tuple, gen: int, jetzt: datetime) -> bool:
    """Ob die Automatik ein Ziel wieder fragt. zustand = (Datenstand beim letzten Versuch, Zeit des letzten Versuchs[, Fehlversuche in Folge]).
    Fällig nach einer Änderung hier, beim ersten Mal, nach einem Fehlschlag nach WIEDERHOLEN_NACH (1, 5, 15 Minuten), sonst alle AUTOMATIK_ABSTAND."""
    gesehen, zuletzt, *rest = zustand
    if gen != gesehen or zuletzt is None:
        return True
    fehlversuche = rest[0] if rest else 0
    abstand = WIEDERHOLEN_NACH[fehlversuche - 1] if 0 < fehlversuche <= len(WIEDERHOLEN_NACH) else AUTOMATIK_ABSTAND
    return jetzt < zuletzt or jetzt - zuletzt >= abstand       # zuletzt in der Zukunft (Uhr zurückgestellt): nicht bis dahin warten


def unerreicht(zustand: tuple, gen: int, jetzt: datetime) -> tuple:
    """Neuer Zustand, wenn ein Ziel gerade nicht erreichbar war (unterwegs ohne Netz, Server aus): ein Fehlversuch mehr."""
    return gen, jetzt, (zustand[2] if len(zustand) > 2 else 0) + 1


def nach_hand(zustand: tuple, g: dict, schluessel: str) -> tuple:
    """Zustand der Automatik für ein Ziel (siehe faellig) mit einem Fehlschlag von Hand („Jetzt synchronisieren“): Scheiterte er nach dem letzten Blick der
    Automatik an etwas, das von selbst vergeht, zählt er als Fehlversuch zu seiner Zeit, die Staffel beginnt also auch dann. Gelang er nach dem letzten
    Blick der Automatik, endet die Staffel: keine Fehlversuche mehr (sonst fragte die Automatik die Liste nicht mehr jede Minute, und der nächste
    Fehlschlag wartete den normalen Takt). Sonst bleibt der Zustand."""
    satz = g["sync_ziele"].get(schluessel) if isinstance(g.get("sync_ziele"), dict) else None
    if not isinstance(satz, dict) or not (satz.get("ok") or satz.get("wiederholen")):
        return zustand
    try:
        zeit = datetime.fromisoformat(satz["zeit"])
    except (KeyError, TypeError, ValueError):
        return zustand
    if zustand[1] is not None and zeit <= zustand[1]:      # der eigene Lauf der Automatik ist schon gezählt
        return zustand
    if satz.get("ok"):
        return (zustand[0], zeit, 0) if len(zustand) > 2 and zustand[2] else zustand
    return unerreicht(zustand, zustand[0], zeit)


EINGANG_BUENDELN = 5.0                                     # Sekunden nach der letzten angenommenen Datei: legen mehrere Geräte kurz nacheinander ab, ein Lauf
_EINGANG = {}                                              # (Datenordner, ziel_schluessel) -> time.monotonic() der letzten an der Ablage angenommenen Datei


def eingang_melden(daten_ordner: str, ziel) -> None:
    """Die Ablage (Server oder Speicherort 8793) hat eben eine fremde Datei angenommen: Die Automatik übernimmt sie beim nächsten Blick
    (höchstens ihr Takt, 60 s), frühestens nach EINGANG_BUENDELN, statt erst nach AUTOMATIK_ABSTAND."""
    _EINGANG[(daten_ordner, ziel_schluessel(ziel))] = time.monotonic()


def _eingang_nehmen(daten_ordner: str, ziel) -> bool:
    """Wartet eine angenommene Datei für dieses Ziel seit mindestens EINGANG_BUENDELN? Dann gilt sie als abgearbeitet (der Lauf folgt gleich)."""
    schluessel = (daten_ordner, ziel_schluessel(ziel))
    seit = _EINGANG.get(schluessel)
    if seit is None or time.monotonic() - seit < EINGANG_BUENDELN:
        return False
    _EINGANG.pop(schluessel, None)
    return True


def automatisch(g: dict) -> bool:
    """Ob die Automatik synchronisiert. Server (Docker): ab Werk an, sobald der Sync eingerichtet ist (Passwort gesetzt; das Ziel ist dort die eigene
    Ablage), weil er sonst die Uhr der anderen Geräte erst nach „Jetzt synchronisieren“ sähe (Notfall 16.12.2026); ohne Passwort aus, sonst meldete
    die Oberfläche einen Sync, der nie gelingen kann. Aus nur, wenn die Person den Schalter selbst bedient hat. Andere Fassungen: nur mit dem Schalter."""
    if konfig.plattform() == "server" and not g["sync_auto_gewaehlt"]:
        return bool(g["schluessel"])
    return bool(g["abgleich_auto"])


def automatik_schritt(db, daten_ordner: str, ziel, jetzt: datetime, zustand: tuple):
    """Ein Blick der Automatik. zustand: siehe faellig. -> (neuer Zustand, Ergebnis oder None).
    Synchronisiert wird, wenn faellig oder eine Datei an der Ablage eingegangen ist (eingang_melden). Scheitert es an etwas, das von selbst vergeht (SicherungFehler.wiederholen), zählt es als Fehlversuch;
    sonst (Erfolg oder ein Fehler, der ein Eingreifen braucht) gilt wieder der normale Takt. Fehler stehen im Stand und erscheinen in der Oberfläche."""
    if aus(daten_ordner):
        return zustand, None
    g = sicherung.geraet_lesen(daten_ordner)
    if ziel is None or not automatisch(g) or not g["schluessel"]:
        return zustand, None
    vorher = db.gen
    if not faellig(zustand, vorher, jetzt) and not _eingang_nehmen(daten_ordner, ziel):
        return zustand, None
    try:
        ergebnis = synchronisieren(db, daten_ordner, ziel, jetzt=jetzt)
    except ValueError as e:
        ergebnis = {"ok": False, "fehler": fehlertext(e)}
        if getattr(e, "wiederholen", False):
            return unerreicht(zustand, db.gen, jetzt), ergebnis
    # gesehen ist nur, was in der eigenen Datei steckt (STAND, samt eigener Übernahmen); was die Person währenddessen speichert, bleibt fällig
    return (ergebnis.get(STAND, vorher), jetzt, 0), ergebnis


def _eingerichtet(g: dict, ziel) -> dict:
    """Je Ziel-Kennung (wie sync_ziele), ob dieses Ziel auf dem Gerät eingerichtet ist; ziel: der Ordner oder None."""
    return {"github": bool(g["github_repo"]), "netz": bool(g["ablage_adresse"]), "ablage": bool(g["freigabe"]), ORDNER_SCHLUESSEL: ziel is not None}


def fehler_ziele(g: dict, ziel) -> list:
    """Ziele, deren letzter Sync fehlschlug und die noch eingerichtet sind (ein getrenntes GitHub mahnt nicht weiter), für Warnung und Oberfläche:
    je {"ziel", "zeit", "wiederholen"}, ohne Fehlertext, Pfad, Repo oder Token."""
    eingerichtet = _eingerichtet(g, ziel)
    return [{"ziel": str(s.get("ziel", "")), "zeit": str(s.get("zeit", "")), "wiederholen": bool(s.get("wiederholen"))}
            for k, s in sorted(g["sync_ziele"].items()) if isinstance(s, dict) and not s.get("ok") and eingerichtet.get(k)]


def stand(db, daten_ordner: str, ziel) -> dict:
    """Für die Oberfläche: keine Pfade, kein Schlüssel."""
    g = sicherung.geraet_lesen(daten_ordner)
    return {"ziel": {"eingerichtet": ziel is not None, "art": ziel.art if ziel is not None else ""}, "passwort": bool(g["schluessel"]),
            "auto": automatisch(g), "letzter": g["abgleich"], "konflikte": konfliktliste(db),
            "modul_aus": bool(g["abgleich_aus"]), "letzter_offen": letzter_offen(daten_ordner), "allein": bool(g["abgleich_allein"]),
            "geraete_aktiv": len(zaehlen(g)[0]) + (0 if g["abgleich_aus"] else 1), "geraete_weg": len(zaehlen(g)[1]),
            "andere_geraete": geraete_stand(andere_geraete(g), db.stand_zeiten(), _uebersprungene_dateien(g), datetime.now()),
            "veraltet_tage": VERALTET_TAGE, "wiederholen": [int(t.total_seconds()) for t in WIEDERHOLEN_NACH],
            **({"fehler_ziele": fehler_ziele(g, ziel)} if g["sync_ziele"] else {})}                    # die Oberfläche nennt die Grenze nur von hier


def _gemerkte_geraete(g: dict) -> dict:
    """Die gemerkten Angaben der anderen Geräte (Name der Sync-Datei -> {"erstellt", "app"}); Unbrauchbares aus einer beschädigten geraet.json fällt weg."""
    z = g.get("sync_geraete")
    return {n: v for n, v in z.items() if isinstance(v, dict)} if isinstance(z, dict) else {}


def _geraet_angaben(eintrag: dict) -> dict:
    """Für die Liste: Stand („erstellt“) und App-Version aus dem Kopf einer fremden Sync-Datei bzw. dem gemerkten Eintrag, jeweils nur in gültiger
    Form, sonst leer; dazu eigener Name, Fassung und Gerät grob aus „angaben“ (geprüft) und „alt“, wenn die Datei keine Angaben hatte (ältere App)."""
    erstellt, app = eintrag.get("erstellt"), eintrag.get("app")
    a = _angaben_pruefen(eintrag.get("angaben"))
    return {"erstellt": erstellt if isinstance(erstellt, str) and ZEIT_FORM.fullmatch(erstellt) else "",
            "app": app if isinstance(app, str) and update.VERSION_FORM.fullmatch(app) else "",
            "eigener_name": a["name"] if a else "", "fassung": a["fassung"] if a else "", "modell": a["modell"] if a else "",
            "alt": a is None and "angaben" in eintrag}   # ohne gemerkten Eintrag (Datei nie gelesen, z. B. anderes Passwort) ist das Alter unbekannt


def _angaben_pruefen(a):
    """Die Angaben aus der Datei eines anderen Geräts, jedes Feld geprüft (Ungültiges wird leer, die Datei gilt trotzdem); None ohne Angaben."""
    if not isinstance(a, dict):
        return None
    fassung = a.get("fassung")
    return {"name": _angabe(a.get("name")), "fassung": fassung if isinstance(fassung, str) and fassung in FASSUNGEN else "", "modell": _angabe(a.get("modell"))}


def _gemerkte_staende(g: dict) -> dict:
    """Je Ziel und Sync-Datei der Stand („erstellt“) der neuesten gelesenen Datei; Unbrauchbares aus einer beschädigten geraet.json fällt weg."""
    z = g.get("sync_stand")
    return {k: v for k, v in z.items() if isinstance(k, str) and isinstance(v, str) and ZEIT_FORM.fullmatch(v)} if isinstance(z, dict) else {}


def _merkbar(kopf: dict, inhalt: bytes) -> dict:
    """Was sich die Gerätedatei (sync_geraete) von einer fremden Sync-Datei merkt: Stand, App-Version und die geprüften Angaben."""
    a = _geraet_angaben(kopf)
    return {"erstellt": a["erstellt"], "app": a["app"], "angaben": _angaben_pruefen(_oben(inhalt).get("angaben"))}


def _datei_ansehen(g: dict, roh: bytes):
    """(Innerer Kopf, Inhalt) einer fremden Datei, wenn ein schon bekannter Schlüssel sie öffnet (ohne Passwort, ohne Ableitung); sonst None."""
    try:
        k, _ = _schluessel_fuer(g, sicherung.kopf_lesen(roh), None)
        return sicherung.auspacken(roh, schluessel=k) if k else None
    except sicherung.SicherungFehler:
        return None


def lebende_kennungen(g: dict, aktiv: set = frozenset(), weg: set = frozenset()):
    """Kennungen der anderen Geräte mit frischer Sync-Datei an einem Ziel (nicht abgemeldet, nicht seit VERALTET_TAGE ohne neue Datei, wie die
    Liste der Geräte, andere_geraete); alle übrigen legt db.fassung_kuerzen zuerst zusammen. aktiv, weg: Dateinamen dieses Laufs, sie gelten
    zusätzlich zur gemerkten Zählung. None, solange dieses Gerät noch nie gezählt hat (dann deckt SAMMEL nichts, sync._vorn)."""
    if not _zaehlung(g) and not aktiv and not weg:
        return None
    alle = andere_geraete({**g, "abgleich_zaehlung": {**_zaehlung(g), "lauf": {"aktiv": sorted(aktiv), "weg": sorted(weg)}}})
    return frozenset(sicherung.SYNC_NAME.fullmatch(d["name"])[1] for d in alle if not (d["abgemeldet"] or d["veraltet"]))


def andere_geraete(g: dict) -> list:
    """Die anderen Geräte beim Synchronisieren für die Karte: Name der Sync-Datei, Kennung kurz, letzter Stand, App-Version, eigener Name, Fassung, Gerät grob, alt, abgemeldet,
    veraltet (seit VERALTET_TAGE nichts geschrieben: Vorschlag zum Entfernen). Ohne Pfade und Schlüssel."""
    aktiv, weg = zaehlen(g)
    angaben = _gemerkte_geraete(g)
    grenze = (datetime.now() - timedelta(days=VERALTET_TAGE)).isoformat(timespec="seconds")
    liste = []
    for name in sorted(aktiv | weg):
        treffer = sicherung.SYNC_NAME.fullmatch(name)
        if treffer:
            a = _geraet_angaben(angaben.get(name, {}))
            liste.append({"name": name, "kurz": treffer[1][:6], **a, "abgemeldet": name in weg, "veraltet": bool(a["erstellt"]) and a["erstellt"] < grenze})
    return liste


def _uebersprungene_dateien(g: dict) -> set:
    """Namen der Sync-Dateien, aus denen der letzte Lauf Sätze nicht übernommen hat (Schlüssel der Merkliste: Vorsilbe des Ziels und Name)."""
    return {m[0] for k in _uebersprungen_gemerkt(g) if (m := sicherung.SYNC_NAME.search(k))}


def geraete_stand(liste: list, zeiten: list, uebersprungen: set, jetzt: datetime) -> list:
    """Karte „Stand der Geräte“ (Entscheidung des Entwicklers 16.12.2026): ergänzt jeden Eintrag von andere_geraete um
    gleich (True: hat jede Änderung dieses Geräts und keine übersprungenen Sätze; None: unbekannt, nie gelesen oder abgemeldet),
    hinkt_seit (Zeit der ersten Änderung dieses Geräts nach seiner letzten Datei, wenn sie mindestens HINKT_AB zurückliegt, sonst "") und
    alte_version (ältere App als diese, auch eine Datei ohne Angaben). zeiten: db.stand_zeiten (aufsteigend); uebersprungen: Dateinamen.
    Ein Gerät legt nur bei geändertem Inhalt eine neue Datei ab: Eine alte Datei allein heißt deshalb nicht „hinkt“.
    shortcut: vergleicht die Ortszeit zweier Uhren; ein Versatz zwischen den Geräten verschiebt die Grenze, erst mit Zeit samt Zone im Format genauer."""
    eigene = urheber.VERSION if update.VERSION_FORM.fullmatch(urheber.VERSION) else ""
    grenze = (jetzt - HINKT_AB).isoformat(timespec="seconds")
    r = []
    for g in liste:
        bekannt = bool(g["erstellt"]) and not g["abgemeldet"]
        i = bisect.bisect_right(zeiten, g["erstellt"]) if bekannt else len(zeiten)
        verpasst = zeiten[i][:19] if i < len(zeiten) else ""
        r.append({**g, "gleich": (not verpasst and g["name"] not in uebersprungen) if bekannt else None,
                  "hinkt_seit": verpasst if verpasst and verpasst <= grenze else "",
                  "alte_version": bool(eigene) and (g["alt"] or bool(g["app"]) and g["app"] < eigene)})
    return r


def entfernen(daten_ordner: str, ziele: list, name, passwort: str = None) -> int:
    """Nimmt ein anderes Gerät aus dem Synchronisieren (seit 22.11.2026, z. B. nach einer Neuinstallation): löscht nur seine Sync-Datei in jedem Ziel
    und vergisst es in der Gerätedatei. Einträge bleiben auf allen Geräten. Nur Dateien im Format dieser App; geprüft wird in allen Zielen, bevor
    eins gelöscht wird. Rückgabe: Zahl der gelöschten Dateien. SyncFehler für das eigene oder ein unbekanntes Gerät, SicherungFehler für eine
    fremde Datei oder ein abgewiesenes Löschen (mit Grund), OSError, wenn ein Ziel beim Lesen nicht erreichbar ist. Schreibt das Gerät später wieder, ist es wieder dabei."""
    with _SCHLOSS:
        g = sicherung.geraet_lesen(daten_ordner)
        if not isinstance(name, str) or not sicherung.SYNC_NAME.fullmatch(name):
            raise SyncFehler(GERAET_UNBEKANNT)
        if name == sicherung.sync_name(g["geraet"]):
            raise SyncFehler(EIGENES_GERAET)
        mit_datei = [z for z in ziele if name in z.sync_namen()]
        aktiv, weg = zaehlen(g)
        if not mit_datei and name not in aktiv | weg:
            raise SyncFehler(GERAET_UNBEKANNT)
        try:
            for ziel in mit_datei:
                schreib_schluessel_setzen(daten_ordner, ziel, passwort)   # vor dem Lesen: die Ablage gibt Dateien nur mit Nachweis heraus
                sicherung.kopf_lesen(ziel.lesen(name))           # keine Datei dieser App: nichts löschen
        except sicherung.NachweisFehler as e:                    # Passwort fehlt: den Grund nennen statt „nicht erreichbar“
            raise sicherung.SicherungFehler(str(e)) from None
        try:
            for ziel in mit_datei:                               # Schlüssel der Ablage schon vor dem Lesen gesetzt
                ziel.loeschen(name)
        except OSError as e:                                     # GitHub, Anmeldung, Nachweis: den Grund nennen statt „nicht erreichbar“
            raise sicherung.SicherungFehler(sicherung.ziel_fehler(e))
        _vergessen(daten_ordner, name)
        return len(mit_datei)


def _vergessen(daten_ordner: str, name: str) -> None:
    """Streicht ein entferntes Gerät aus Zählung und Merklisten der Gerätedatei (Schlüssel der Merklisten: Vorsilbe des Ziels und Name)."""
    g = sicherung.geraet_lesen(daten_ordner)
    sicherung.geraet_aendern(daten_ordner, **{
        "abgleich_zaehlung": {k: {f: sorted(_geraete(v, f) - {name}) for f in ("aktiv", "weg")} for k, v in _zaehlung(g).items() if isinstance(v, dict)},
        "abgleich_gelesen": {k: v for k, v in g["abgleich_gelesen"].items() if not k.endswith(name)},
        "abgleich_weg": [k for k in g["abgleich_weg"] if not k.endswith(name)],
        "sync_uebersprungen": {k: v for k, v in _uebersprungen_gemerkt(g).items() if not k.endswith(name)},
        "sync_geraete": {k: v for k, v in _gemerkte_geraete(g).items() if k != name},
        "sync_stand": {k: v for k, v in _gemerkte_staende(g).items() if not k.endswith(name)}})
