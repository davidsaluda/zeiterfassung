# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Prüfung fremder Datenbank-Dateien vor dem Wiederherstellen (pruefe_sicherung) und die Gültigkeit einzelner Zeilen und Einstellungen."""
import functools
import json
import os
import re
import shutil
import sqlite3
import tempfile
from datetime import date, datetime

from kern.regeln import ABSCHNITT_ARTEN, ARTEN, befreit_gueltig, JAHR_MAX, JAHR_MIN, STEUERZEICHEN, URLAUB_MAX, WOCHENSTUNDEN_MAX, WT, notiz_bereinigen, tageszeit_gueltig, uhrzeiten_gueltig, zahl_gueltig
from daten import konfig, stempel
from daten.sicherung import MAX_KLAR, wegwerf_ordner
from daten.db_schema import (
    SCHEMA, ZAEHLER_AB, ZAEHLER_AB_FORM, ZAEHLER_AB_MAX, ABSCHNITTE, NACHWEIS_FELDER, NACHWEIS_WAHL, NACHWEIS_MAX, NACHWEIS_META, JAHRESWECHSEL_META,
    ERLEDIGT, ANSPAREN_AUTO_META, RESTURLAUB_BEHALTEN_META, KAPPUNG_UEBERNAHME_META, PRUEFEN_IGNORIERT_META, ZUTUN_AUS_META, ZUTUN_SPAETER_META, EINTRAEGE_SCHLUESSEL, SYNC_META,
    PROFILE_ALT, STAND_ARTEN)


ERLAUBTE_TABELLEN = set(re.findall(r"CREATE TABLE IF NOT EXISTS (\w+)", SCHEMA)) | {"sqlite_sequence"}   # alle Stände haben nur Tabellen aus SCHEMA (ältere mit weniger Spalten)
SQLITE_KOPF = b"SQLite format 3\x00"
SQLITE_VERSION_AN, SQLITE_VERSIONEN = 18, {1, 2}           # Schreib- und Lese-Version im Kopf (Byte 18 und 19): 1 Journal, 2 WAL
SICHERUNG_MAX = MAX_KLAR                                  # größte Sicherung (wie der größte entpackte Inhalt einer verschlüsselten Sicherung)
SICHERUNG_KEINE_DB = "Die Datei ist keine Datenbank-Sicherung dieser App (.db)"
SICHERUNG_FREMD = "Die Datei ist keine Sicherung dieser App"
SICHERUNG_BESCHAEDIGT = "Die Sicherung ist beschädigt"
SICHERUNG_UNLESBAR = "Die Sicherung ist beschädigt oder keine Datenbank"
SICHERUNG_ZU_GROSS = "Die Sicherung ist zu groß"


def _tag_gueltig(r: dict) -> bool:
    """Ein Tag aus einer Sicherung, wie ihn auch die Oberfläche speichern würde. Spalten, die alte Sicherungen noch nicht haben, dürfen fehlen;
    Länge und Zeichen der Notiz bleiben ungeprüft, damit keine alte Sicherung an einer Notiz scheitert."""
    konto, attest = r.get("konto", 0), r.get("attest", "")
    if r["art"] not in ARTEN or not tageszeit_gueltig(r["ho"], r["dst"], r["art"]) or not isinstance(r["notiz"], str):
        return False
    if isinstance(konto, bool) or not isinstance(konto, int) or not (konto == 0 or JAHR_MIN <= konto <= JAHR_MAX):
        return False
    if r.get("freigabe", 0) not in (0, 1) or not isinstance(attest, str) or not befreit_gueltig(r.get("befreit", 0)):
        return False
    if not uhrzeiten_gueltig(r.get("kommen", -1), r.get("gehen", -1), r.get("pause", 0)):
        return False
    if attest:
        _datum(attest)
    return True


def _pruefe_tage(con) -> None:
    """Jeder Tag der Sicherung muss ein Datum und mögliche Werte tragen (sonst rechnet die App nach dem Wiederherstellen falsch oder gar nicht)."""
    spalten = [s[1] for s in con.execute("PRAGMA table_info(tag)")]
    for zeile in con.execute("SELECT * FROM tag"):
        r = dict(zip(spalten, zeile))
        try:
            d = _datum(r["datum"])                          # nur JJJJ-MM-TT von 1970 bis 2200: andere Schreibweisen stünden doppelt in der Liste
            gueltig = _tag_gueltig(r)
        except (TypeError, ValueError):
            raise konfig.Meldung("Die Sicherung enthält einen ungültigen Tag")
        if not gueltig:
            raise konfig.Meldung(f"Die Sicherung enthält einen ungültigen Tag ({d:%d.%m.%Y})")


STAND_GERAET = re.compile(r"[0-9a-z]{1,32}")             # Gerätekennung wie im Sync (sync.GERAET)
STAND_GERAETE_MAX, STAND_ZAEHLER_MAX = 64, 10 ** 9
STAND_ZEIT_MAX = 40
START_MIN_FORM = re.compile(r"-?[0-9]{1,10}", re.ASCII)  # so schreibt die App den Startstand eines Kontos (str(int)); keine Ziffern anderer Schriften, kein Leerraum
START_MIN_MAX = 10 ** 9                                   # Minuten: weit über jedem echten Konto (1970 bis 2200 mit 24 h je Tag wären rund 1,2 · 10^8), nur gegen Unsinn


def _stand_schluessel(art, schluessel) -> bool:
    """Schlüssel wie beim Synchronisieren (sync.satz_pruefen): Datum, Jahr, bekannte Einstellung oder die Abschnitte als Ganzes.
    Dazu der alte Sammelsatz der Profile: Sicherungen vom 18.11.2026 bleiben lesbar, _schema stellt sie nach dem Wiederherstellen um."""
    if not isinstance(schluessel, str):
        return False
    if art == "tag":
        _datum(schluessel)
        return True
    if art in ("jahr", "konto"):
        return schluessel.isascii() and schluessel.isdigit() and str(int(schluessel)) == schluessel and JAHR_MIN <= int(schluessel) <= JAHR_MAX
    return bool(art == "meta" and (SYNC_META.fullmatch(schluessel) or schluessel == PROFILE_ALT)) or (art, schluessel) == ABSCHNITTE


def _stand_gueltig(art, schluessel, geraet, fassung, zeit="") -> bool:
    """Ein Eintrag des Änderungsprotokolls aus einer Sicherung, wie ihn auch das Synchronisieren annimmt (sync.satz_pruefen)."""
    try:
        f = json.loads(fassung)
        if not _stand_schluessel(art, schluessel) or not isinstance(zeit, str) or len(zeit) > STAND_ZEIT_MAX:
            return False
        if zeit:
            datetime.fromisoformat(zeit)
    except (ValueError, TypeError):
        return False
    if art not in STAND_ARTEN or not isinstance(geraet, str) or (geraet and not STAND_GERAET.fullmatch(geraet)):
        return False
    if not isinstance(f, dict) or not 0 < len(f) <= STAND_GERAETE_MAX:
        return False
    return all(STAND_GERAET.fullmatch(k) and isinstance(n, int) and not isinstance(n, bool) and 0 < n <= STAND_ZAEHLER_MAX for k, n in f.items())


def _datum(text) -> date:
    """Ein Datum aus einer Sicherung in der Schreibweise der App (JJJJ-MM-TT, 1970 bis 2200); ValueError oder TypeError sonst."""
    d = date.fromisoformat(text)
    if d.isoformat() != text or not JAHR_MIN <= d.year <= JAHR_MAX:
        raise ValueError("Datum")
    return d


def _jahreszahl(w) -> bool:
    """True bei einer ganzen Zahl zwischen 1970 und 2200."""
    return isinstance(w, int) and zahl_gueltig(w, JAHR_MIN, JAHR_MAX)


def _jahr_gueltig(r: dict) -> bool:
    """Prüft eine Zeile der Tabelle jahr aus einer Sicherung (Jahr, Anspruch oder leer = Regel, freie Tage, Übertrag)."""
    frei, uebertrag = json.loads(r["eigene_frei"]), r.get("uebertrag")     # die Spalte „uebertrag“ fehlt in alten Sicherungen
    return (_jahreszahl(r["jahr"]) and (r["anspruch"] is None or zahl_gueltig(r["anspruch"], 0, URLAUB_MAX)) and isinstance(frei, list) and len(frei) <= 366
            and all(_frei_eintrag_gueltig(x) for x in frei) and (uebertrag is None or zahl_gueltig(uebertrag, -URLAUB_MAX, URLAUB_MAX)))


def _frei_eintrag_gueltig(x) -> bool:
    """Ein eigener freier Tag aus einer Sicherung: Datumstext (vor Phase 2) oder {datum, name} mit einem Namen bis konfig.FEIERTAG_NAME_MAX Zeichen
    ohne Steuerzeichen ("" bei umgestellten alten Daten); Zeichen, die erst seit 14.12.2026 als Steuerzeichen gelten, bereinigt _schema nach dem
    Einspielen, statt die Sicherung abzulehnen (konfig.steuerzeichen_alt_bereinigen). ValueError oder TypeError bei einem ungültigen Datum."""
    if isinstance(x, str):
        return bool(_datum(x))
    return (isinstance(x, dict) and set(x) == {"datum", "name"} and isinstance(x["name"], str)
            and not STEUERZEICHEN.search(name := konfig.steuerzeichen_alt_bereinigen(x["name"])) and len(name) <= konfig.FEIERTAG_NAME_MAX
            and bool(_datum(x["datum"])))


def _konto_gueltig(r: dict) -> bool:
    """Prüft eine Zeile der Tabelle konto aus einer Sicherung (Herkunftsjahr, Tage)."""
    return _jahreszahl(r["herkunft"]) and zahl_gueltig(r["tage"], 0, URLAUB_MAX)


def _abschnitt_gueltig(r: dict) -> bool:
    """Prüft eine Zeile der Tabelle abschnitt aus einer Sicherung (Datumsfolge, Wochenstunden, Art, Arbeitstage, Stunden je Tag)."""
    tage = r["arbeitstage"]
    if not isinstance(tage, str):
        return False
    konfig.tagesminuten_pruefen(r.get("tagesminuten", ""), tage)   # ValueError; alte Sicherungen haben die Spalte nicht
    return (_datum(r["von"]) <= _datum(r["bis"]) and zahl_gueltig(r["wochenstunden"], 0, WOCHENSTUNDEN_MAX) and r["art"] in ABSCHNITT_ARTEN
            and isinstance(tage, str) and all(t in WT[:5] for t in tage.split(",") if t))


def _meta_gueltig(r: dict) -> bool:
    """Nur was die App beim Lesen nicht selbst abfängt: Text, die Startstände als ganze Minuten, die Startwerte (konfig.startwerte_lesen),
    eigene Profile (Name und Inhalt wie beim Synchronisieren), das Ein/Aus der Profile als JSON, Kopf des Monatsnachweises und Jahreswechsel-Merker
    (meta_eintrag_gueltig, sonst lehnten die anderen Geräte sie beim Synchronisieren ab). Unbekannte Einstellungen stören nicht.
    Zeichen im Kopf des Monatsnachweises, die erst seit 14.12.2026 als Steuerzeichen gelten, bereinigt _schema nach dem Einspielen, statt die
    Sicherung abzulehnen (konfig.steuerzeichen_alt_bereinigen).
    Zu tief Verschachteltes wirft RecursionError (= ungültig)."""
    k, v = r["k"], r["v"]
    if not isinstance(k, str) or not isinstance(v, str):
        return False
    if not meta_eintrag_gueltig(k, konfig.steuerzeichen_alt_bereinigen(v) if NACHWEIS_META.fullmatch(k) else v):
        return False
    if k == konfig.STARTWERTE:
        konfig.startwerte_lesen(v)
    elif k.startswith(konfig.PROFIL_VORSILBE):
        if not SYNC_META.fullmatch(k) or not konfig.profil_name_gueltig(k[len(konfig.PROFIL_VORSILBE):]) or len(v) > konfig.PROFIL_DATEI_MAX:
            return False
        konfig.profil_lesen(v)
    elif k == konfig.SCHALTER:
        json.loads(v)
    elif k == ZAEHLER_AB:
        return _zaehler_ab_gueltig(v)
    return True


def meta_eintrag_gueltig(k: str, v) -> bool:
    """Eine Regel für Wiederherstellen und Synchronisieren. Kopf des Monatsnachweises: Text bis NACHWEIS_MAX Zeichen ohne Steuerzeichen.
    Jahreswechsel-Merker, ignorierte Befunde von „Daten prüfen“ und „Zu tun“ › „Nicht mehr zeigen“: genau "1". „Zu tun“ › „Später“: Datum 1970 bis 2200. „Resturlaub behalten“: "0" oder "1". Gemerkter automatischer Übertrag: endliche Zahl in ±URLAUB_MAX.
    Startstand eines Kontos (…_start_min): ganze Minuten in ASCII-Ziffern, höchstens ±START_MIN_MAX.
    Genehmigte Übernahme der Kappung: ganze Minuten als Ziffern, 0 bis STARTWERTE_KONTO_MAX.
    Einträge eines Tages: gültiges Datum 1970 bis 2200 im Schlüssel, Text bis stempel.EINTRAEGE_TEXT_MAX (den Inhalt prüft stempel.eintraege beim Lesen).
    Andere Schlüssel: True (die prüfen _meta_gueltig bzw. das Synchronisieren selbst)."""
    if EINTRAEGE_SCHLUESSEL.fullmatch(k):
        try:
            _datum(k[len(stempel.EINTRAEGE_META.format("")):])
        except (ValueError, TypeError):
            return False
        return stempel.liste_text_gueltig(v)
    if NACHWEIS_META.fullmatch(k):
        return isinstance(v, str) and len(v) <= NACHWEIS_MAX and not STEUERZEICHEN.search(v)
    if k.endswith("_start_min"):
        return isinstance(v, str) and bool(START_MIN_FORM.fullmatch(v)) and abs(int(v)) <= START_MIN_MAX
    if JAHRESWECHSEL_META.fullmatch(k) or PRUEFEN_IGNORIERT_META.fullmatch(k) or ZUTUN_AUS_META.fullmatch(k):
        return v == ERLEDIGT
    if ZUTUN_SPAETER_META.fullmatch(k):
        try:
            return bool(_datum(v))
        except (ValueError, TypeError):
            return False
    if RESTURLAUB_BEHALTEN_META.fullmatch(k):
        return v in ("0", "1")
    if ANSPAREN_AUTO_META.fullmatch(k):
        try:
            return zahl_gueltig(float(v), -URLAUB_MAX, URLAUB_MAX)         # nan und inf bestehen float(), aber nicht die Grenzen
        except (TypeError, ValueError):
            return False
    if KAPPUNG_UEBERNAHME_META.fullmatch(k):
        return isinstance(v, str) and v.isascii() and v.isdigit() and int(v) <= konfig.STARTWERTE_KONTO_MAX
    return True


def _nachweis_pruefen(werte) -> dict:
    """Eingabe für den Kopf des Monatsnachweises prüfen und bereinigen (siehe Db.nachweis_kopf_setzen). Rückgabe: {Feld: Text}. KonfigFehler sonst."""
    if not isinstance(werte, dict) or not set(werte) <= set(NACHWEIS_FELDER):
        raise konfig.KonfigFehler("Monatsnachweis: unbekannte Angabe")
    r = {}
    for f, v in werte.items():
        if not isinstance(v, str):
            raise konfig.KonfigFehler(f"{NACHWEIS_FELDER[f]}: Text erwartet")
        r[f] = notiz_bereinigen(v)
        if len(r[f]) > NACHWEIS_MAX:
            raise konfig.KonfigFehler(f"{NACHWEIS_FELDER[f]}: höchstens {NACHWEIS_MAX} Zeichen")
        if f in NACHWEIS_WAHL and r[f] not in NACHWEIS_WAHL[f]:
            raise konfig.KonfigFehler(f"{NACHWEIS_FELDER[f]}: unbekannte Wahl")
    return r


def _zaehler_ab_gueltig(v: str) -> bool:
    """True, wenn v eine Untergrenze für den eigenen Sync-Zähler sein kann: ganze Zahl in ASCII-Ziffern bis ZAEHLER_AB_MAX."""
    return bool(ZAEHLER_AB_FORM.fullmatch(v)) and int(v) <= ZAEHLER_AB_MAX


ZEILEN_PRUEFEN = (("jahr", _jahr_gueltig, "ein ungültiges Urlaubsjahr"), ("konto", _konto_gueltig, "ein ungültiges Urlaubskonto"),
                  ("abschnitt", _abschnitt_gueltig, "einen ungültigen Abschnitt"), ("meta", _meta_gueltig, "eine ungültige Einstellung"))


def _pruefe_zeilen(con, tabellen: set) -> None:
    """Urlaubsjahre, Konten, Abschnitte und Einstellungen der Sicherung müssen lesbar sein (sonst rechnet die App nach dem Wiederherstellen nicht mehr).
    Tabellen, die alte Sicherungen noch nicht haben, dürfen fehlen."""
    for tabelle, gueltig, was in ZEILEN_PRUEFEN:
        if tabelle not in tabellen:
            continue
        spalten = [s[1] for s in con.execute(f"PRAGMA table_info({tabelle})")]
        for zeile in con.execute(f"SELECT * FROM {tabelle}"):
            try:
                in_ordnung = gueltig(dict(zip(spalten, zeile)))
            except (TypeError, ValueError, KeyError, RecursionError):
                in_ordnung = False
            if not in_ordnung:
                raise konfig.Meldung(f"Die Sicherung enthält {was}")


def _wegwerf_kopie(quelle: str, kopie: str) -> None:
    """Fremde Datei byteweise nach „kopie“ (ohne -wal/-journal daneben), nur wenn Größe und Kopf stimmen. konfig.Meldung sonst."""
    try:
        if os.path.getsize(quelle) > SICHERUNG_MAX:
            raise konfig.Meldung(SICHERUNG_ZU_GROSS)
        with open(quelle, "rb") as f:
            if f.read(len(SQLITE_KOPF)) != SQLITE_KOPF:
                raise konfig.Meldung(SICHERUNG_KEINE_DB)
        shutil.copyfile(quelle, kopie)
    except OSError:
        raise konfig.Meldung(SICHERUNG_UNLESBAR)


def _frische_db(pfad: str):
    """Frisch angelegte Datenbank der App unter pfad: das Maß für die Prüfungen (_heutige_spalten, _heutige_indizes, _heutige_form)."""
    from daten.db import Db                                 # erst hier: db importiert dieses Modul
    return Db(pfad)


@functools.cache
def _heutige_spalten() -> frozenset:
    """{(Tabelle, Spalte)} einer frisch angelegten Datenbank: So viel hat jede eingespielte Datei nach der Umstellung mindestens
    (aus einer frischen Datei, nicht aus dem Bestand, der aus einer alten Umstellung eine Spalte mehr haben kann)."""
    with tempfile.TemporaryDirectory(dir=wegwerf_ordner()) as t:
        return frozenset(_frische_db(os.path.join(t, "soll.db"))._spalten())


@functools.cache
def _heutige_indizes() -> frozenset:
    """{(Name, Tabelle, SQL)} der Indizes einer frisch angelegten Datenbank (nur die automatischen der Primärschlüssel, SQL leer):
    das Maß für _pruefe_aufbau. Ältere Stände haben dieselben oder weniger, weil der Primärschlüssel jeder Tabelle gleich geblieben ist."""
    with tempfile.TemporaryDirectory(dir=wegwerf_ordner()) as t:
        pfad = os.path.join(t, "soll.db")
        _frische_db(pfad)
        con = sqlite3.connect(pfad)
        try:
            return frozenset(con.execute("SELECT name, tbl_name, sql FROM sqlite_master WHERE type='index'"))
        finally:
            con.close()


def _pruefe_aufbau(con) -> set:
    """Nur Tabellen und Indizes, die die App selbst anlegt: keine Trigger, Sichten, virtuellen oder fremden Tabellen, keine eigenen Indizes
    (Name, Tabelle und SQL wie in einer frischen Datei). Rückgabe: Tabellennamen. Fehler: konfig.Meldung(SICHERUNG_FREMD)."""
    objekte = con.execute("SELECT type, name, tbl_name, sql FROM sqlite_master").fetchall()
    for typ, name, tabelle, sql in objekte:
        if not all(isinstance(x, str) for x in (typ, name, tabelle, sql or "")):     # ein BLOB im Schema (kaputte oder untergeschobene Datei)
            raise konfig.Meldung(SICHERUNG_FREMD)
        virtuell = "virtual" in (sql or "").lower()           # auch „CREATE/**/VIRTUAL“: das eigene Schema enthält das Wort nie
        if typ not in ("table", "index") or virtuell or (typ == "table" and name not in ERLAUBTE_TABELLEN):
            raise konfig.Meldung(SICHERUNG_FREMD)
        if typ == "index" and (name, tabelle, sql) not in _heutige_indizes():
            raise konfig.Meldung(SICHERUNG_FREMD)
    return {n for t, n, _, _ in objekte if t == "table"}


PRUEFREGEL = re.compile(r"\bcheck\s*\(([^()]*)\)")
PRUEFWORT = re.compile(r"\bcheck\b")


def _schluessel(con, tabelle: str) -> tuple:
    """Spalten des Primärschlüssels einer Tabelle mit Typ, in Schlüsselreihenfolge (leer ohne Schlüssel)."""
    spalten = [r for r in con.execute("SELECT name, type, pk FROM pragma_table_info(?)", (tabelle,)) if r[2]]
    return tuple((name, typ.upper()) for name, typ, _ in sorted(spalten, key=lambda r: r[2]))


# Regeln der Typ-Affinität von SQLite (Abschnitt 3.1 „Determination Of Column Affinity“), in dieser Reihenfolge
ZUSATZ_HINTER_KLAMMER = re.compile(r"\b(?:without\s+rowid|strict)\b", re.I)   # Zusätze nach CREATE TABLE (…), die das eigene Schema nie hat
AFFINITAETEN = (("INTEGER", ("INT",)), ("TEXT", ("CHAR", "CLOB", "TEXT")), ("BLOB", ("BLOB",)), ("REAL", ("REAL", "FLOA", "DOUB")))


def _affinitaet(typ: str) -> str:
    """Typ-Affinität eines angegebenen Spaltentyps (INT und INTEGER sind gleich, ohne Typ BLOB, sonst NUMERIC)."""
    typ = typ.upper()
    if not typ:
        return "BLOB"
    return next((a for a, teile in AFFINITAETEN if any(t in typ for t in teile)), "NUMERIC")


def _spaltentypen(con, tabelle: str) -> dict:
    """{Spalte: Typ-Affinität} einer Tabelle, auch versteckte Spalten."""
    return {name: _affinitaet(typ) for name, typ in con.execute("SELECT name, type FROM pragma_table_xinfo(?)", (tabelle,))}


def _zusatz_aus_pragma(con, tabelle: str) -> bool:
    """True bei WITHOUT ROWID oder STRICT laut pragma_table_list. Fehler: sqlite3.OperationalError, wenn SQLite älter als 3.37 ist."""
    ohne_rowid, streng = con.execute("SELECT wr, strict FROM pragma_table_list(?)", (tabelle,)).fetchone()
    return bool(ohne_rowid or streng)


def _zusatz_aus_text(sql: str) -> bool:
    """True bei WITHOUT ROWID oder STRICT hinter der letzten Klammer des Schema-Texts (für SQLite vor 3.37). Nur für Text ohne Kommentar:
    Einen Kommentar lehnt _zusatz_oder_kommentar schon vorher ab, sonst könnte er hier eine Klammer vortäuschen."""
    return bool(ZUSATZ_HINTER_KLAMMER.search(sql[sql.rfind(")") + 1:]))


def _zusatz_oder_kommentar(con, tabelle: str, sql: str) -> bool:
    """True bei WITHOUT ROWID, STRICT oder einem Kommentar im Schema. Aus dem PRAGMA gelesen, weil ein Kommentar hinter dem Zusatz
    den Schema-Text wieder mit „)“ enden lässt; das eigene Schema enthält nie einen Kommentar, er könnte nur Regeln verstecken.
    Ohne pragma_table_list (alte SQLite in Pyodide oder Chaquopy) entscheidet der Schema-Text ohne Kommentare."""
    if "--" in sql or "/*" in sql:
        return True
    try:
        return _zusatz_aus_pragma(con, tabelle)
    except sqlite3.OperationalError:
        return _zusatz_aus_text(sql)


def _typ_fremd(con, tabelle: str, typen: dict) -> bool:
    """True, wenn eine bekannte Spalte eine andere Typ-Affinität hat: SQLite speicherte neue Zahlen sonst als Text, und jede Rechnung bräche ab.
    Unbekannte Altspalten bleiben erlaubt, ihr Typ ist egal."""
    return any(name in typen and typ != typen[name] for name, typ in _spaltentypen(con, tabelle).items())


def _pruefregeln(sql: str):
    """CHECK-Regeln aus CREATE TABLE ohne Leerraum als Menge; None, wenn das Wort öfter vorkommt, als sich Regeln lesen lassen (verschachtelt)."""
    sql = (sql or "").lower()
    regeln = PRUEFREGEL.findall(sql)
    return {re.sub(r"\s", "", r) for r in regeln} if len(regeln) == len(PRUEFWORT.findall(sql)) else None


@functools.cache
def _heutige_form() -> dict:
    """{Tabelle: (Primärschlüssel, CHECK-Regeln, {Spalte: Typ-Affinität})} einer frisch angelegten Datenbank: das Maß für _pruefe_form."""
    with tempfile.TemporaryDirectory(dir=wegwerf_ordner()) as t:
        pfad = os.path.join(t, "soll.db")
        _frische_db(pfad)
        con = sqlite3.connect(pfad)
        try:
            return {n: (_schluessel(con, n), _pruefregeln(sql), _spaltentypen(con, n))
                    for n, sql in con.execute("SELECT name, sql FROM sqlite_master WHERE type='table'") if n in ERLAUBTE_TABELLEN - {"sqlite_sequence"}}
        finally:
            con.close()


def _form_fremd(con, tabelle: str, sql: str) -> bool:
    """True, wenn eine Tabelle mit erlaubtem Namen anders gebaut ist als in jedem Stand der App: anderer Primärschlüssel (Tage stünden doppelt),
    eigene CHECK-, UNIQUE- oder Fremdschlüssel-Regeln, eigene Indizes, erzeugte Spalten, unbekannte Pflichtspalten ohne Vorgabe, Zusätze nach
    der Klammer (WITHOUT ROWID, STRICT), Kommentare, bekannte Spalten mit anderem Typ. Alle hielten das Schreiben nach dem Wiederherstellen an
    oder verfälschten die Zählung."""
    schluessel, regeln, typen = _heutige_form()[tabelle]
    eigene = _pruefregeln(sql)
    if _schluessel(con, tabelle) != schluessel or eigene is None or not eigene <= regeln or _zusatz_oder_kommentar(con, tabelle, sql):
        return True
    if _typ_fremd(con, tabelle, typen):
        return True
    if any(r[3] != "pk" for r in con.execute("SELECT * FROM pragma_index_list(?)", (tabelle,))):
        return True
    if con.execute("SELECT 1 FROM pragma_foreign_key_list(?)", (tabelle,)).fetchone():
        return True
    bekannt = {s for t, s in _heutige_spalten() if t == tabelle}
    return any(versteckt or (pflicht and vorgabe is None and name not in bekannt)
               for name, pflicht, vorgabe, versteckt in con.execute('SELECT name, "notnull", dflt_value, hidden FROM pragma_table_xinfo(?)', (tabelle,)))


def _pruefe_form(con, tabellen: set) -> None:
    """konfig.Meldung(SICHERUNG_FREMD), wenn eine Tabelle der Sicherung fremd gebaut ist (_form_fremd)."""
    for tabelle, sql in con.execute("SELECT name, sql FROM sqlite_master WHERE type='table'").fetchall():
        if tabelle in tabellen - {"sqlite_sequence"} and _form_fremd(con, tabelle, sql):
            raise konfig.Meldung(SICHERUNG_FREMD)


def pruefe_sicherung(pfad: str) -> None:
    """Nur eine unbeschädigte Datenbank dieser App wird angenommen (konfig.Meldung sonst). pfad: Wegwerf-Kopie (sie wird geöffnet).
    Schutz vor Lücken in SQLite, die virtuelle Tabellen oder untergeschobenes SQL brauchen: trusted_schema aus, dann erst der Aufbau
    aus sqlite_master, und integrity_check erst danach (er ruft sonst die Module virtueller Tabellen auf)."""
    with open(pfad, "rb") as f:
        kopf = f.read(SQLITE_VERSION_AN + 2)
    if kopf[:len(SQLITE_KOPF)] != SQLITE_KOPF:
        raise konfig.Meldung(SICHERUNG_KEINE_DB)
    if not set(kopf[SQLITE_VERSION_AN:]) <= SQLITE_VERSIONEN:     # andere Werte machen die Datei nur lesbar: Das Einspielen schlüge danach beim Schreiben fehl
        raise konfig.Meldung(SICHERUNG_BESCHAEDIGT)
    con = sqlite3.connect(pfad)
    try:
        con.execute("PRAGMA trusted_schema=OFF")
        tabellen = _pruefe_aufbau(con)
        _pruefe_form(con, tabellen)
        if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise konfig.Meldung(SICHERUNG_BESCHAEDIGT)
        spalten = {r[1] for r in con.execute("PRAGMA table_info(tag)")}
        if not {"datum", "ho", "dst", "art", "notiz"} <= spalten or "meta" not in tabellen:
            raise konfig.Meldung(SICHERUNG_FREMD)
        _pruefe_tage(con)
        _pruefe_zeilen(con, tabellen)
        if "stand" in tabellen:                             # Änderungsprotokoll: dieselben Regeln wie im Sync, sonst lehnen die anderen Geräte die Datei ab
            for art, schluessel, geraet, fassung, zeit in con.execute("SELECT art, schluessel, geraet, fassung, zeit FROM stand"):
                if not _stand_gueltig(art, schluessel, geraet, fassung, zeit):
                    raise konfig.Meldung(SICHERUNG_FREMD)
    except (sqlite3.DatabaseError, UnicodeDecodeError):             # UnicodeDecodeError: SQLite meldet ein kaputtes Schema mit den kaputten Bytes
        raise konfig.Meldung(SICHERUNG_UNLESBAR)
    finally:
        con.close()
