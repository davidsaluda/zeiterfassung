# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Datenformat der Datenbank: Tabellen (SCHEMA), Schlüssel und Spalten, dazu das Anlegen und Umstellen älterer Datenbanken (SchemaTeil).
Unterstes Modul der Datenbank: Es importiert nichts aus den anderen db-Modulen."""
import json
import os
import re
import sqlite3
import threading
from datetime import datetime

from kern.regeln import NOTIZ_MAX, STEUERZEICHEN, notiz_bereinigen
from daten import konfig, stempel


# anspruch leer = Regel „Urlaubstage pro Jahr“ (seit 26.12.2026, Sync-Format 14), ein Wert = von der Person eingetragen; vorher war er Pflicht
JAHR_TABELLE = "CREATE TABLE IF NOT EXISTS jahr (jahr INTEGER PRIMARY KEY, anspruch REAL, eigene_frei TEXT NOT NULL DEFAULT '[]', uebertrag REAL)"
SCHEMA = f"""
CREATE TABLE IF NOT EXISTS tag (datum TEXT PRIMARY KEY, ho INTEGER NOT NULL DEFAULT 0, dst INTEGER NOT NULL DEFAULT 0,
                                art TEXT NOT NULL DEFAULT '', notiz TEXT NOT NULL DEFAULT '', konto INTEGER NOT NULL DEFAULT 0);
{JAHR_TABELLE};
CREATE TABLE IF NOT EXISTS abschnitt (id INTEGER PRIMARY KEY AUTOINCREMENT, von TEXT NOT NULL, bis TEXT NOT NULL,
                                      wochenstunden REAL NOT NULL, art TEXT NOT NULL, arbeitstage TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS konto (herkunft INTEGER PRIMARY KEY, tage REAL NOT NULL);
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS stempel (id INTEGER PRIMARY KEY CHECK (id = 1), art TEXT NOT NULL, start TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS stand (art TEXT NOT NULL, schluessel TEXT NOT NULL, zeit TEXT NOT NULL, geraet TEXT NOT NULL, fassung TEXT NOT NULL,
                                  geloescht INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (art, schluessel));
CREATE TABLE IF NOT EXISTS konflikt (art TEXT NOT NULL, schluessel TEXT NOT NULL, fremd TEXT NOT NULL, PRIMARY KEY (art, schluessel));
CREATE TABLE IF NOT EXISTS papierkorb (id INTEGER PRIMARY KEY AUTOINCREMENT, datum TEXT NOT NULL, zeit TEXT NOT NULL, vorher TEXT NOT NULL,
                                       nachher TEXT NOT NULL, eintraege TEXT NOT NULL DEFAULT '[]');
"""
ALT = "alt"                                               # Fassung von Einträgen aus der Zeit vor dem Sync (auf allen Geräten gleich)
ZAEHLER_AB = "abgleich_zaehler_ab"                        # nur auf diesem Gerät (nicht in SYNC_META): höchster eigener Zähler vor dem letzten Wiederherstellen
ZAEHLER_AB_FORM = re.compile(r"[0-9]{1,9}")                # nur ASCII-Ziffern („²“ besteht isdigit(), aber nicht int())
ZAEHLER_AB_MAX = 10 ** 9 - 10 ** 6                         # höchste Untergrenze (= sync.FASSUNG_RAND): darüber gälte bald jede eigene Änderung beim Partner als ungültig
OHNE_GERAET = "unbekannt"
SICHERUNG_ORDNER_RECHTE = 0o700                            # D2: Ordner „sicherung“ nur für den Besitzer, auch bei offener umask (Server-App ohne Anmeldedienst)
ABSCHNITTE = ("abschnitte", "alle")                       # die Abschnitte synchronisiert die App als ein Ganzes (ihre Nummern gelten nur je Gerät)
ABSCHNITTE_MAX = 500                                       # mehr nimmt kein Empfänger an (sync._wert_abschnitte): schon beim Speichern ablehnen
ABSCHNITTE_ZU_VIELE = f"Höchstens {ABSCHNITTE_MAX} Abschnitte. Bitte alte Abschnitte zusammenfassen oder löschen."
# Kopf des Monatsnachweises (funktionen.md 3): je Feld ein Meta-Schlüssel „nachweis_<Feld>“, Text ohne Steuerzeichen, höchstens NACHWEIS_MAX Zeichen
# dazu die Unterschrift: Ort, Datumswahl (NACHWEIS_DATUM_WAHL), zweite Unterschrift an ("1") und Name der/des Vorgesetzten
NACHWEIS_FELDER = {"name": "Name", "arbeitgeber": "Arbeitgeber", "personalnummer": "Personalnummer", "ort": "Ort", "datum": "Datum der Unterschrift",
                   "zweite": "Zweite Unterschrift", "vorgesetzt": "Vorgesetzter/Vorgesetzte"}
# Gemerkt wird nur die Wahl; ein eigenes Datum gilt nur für einen Nachweis (Abfrage ?datum=, routen_export)
NACHWEIS_WAHL = {"datum": ("", "heute", "letzter"), "zweite": ("", "1")}
NACHWEIS_VORSILBE = "nachweis_"
NACHWEIS_MAX = 80
NACHWEIS_META = re.compile(NACHWEIS_VORSILBE + "(?:" + "|".join(NACHWEIS_FELDER) + ")")
# Jahreswechsel-Helfer (funktionen.md 4): je abgehaktem Schritt „jahreswechsel_<Vorjahr>_<Schritt>“ = "1". Ein Schlüssel je Schritt, weil der Sync
# keine Listen zusammenführt: Zwei Geräte, die offline verschiedene Schritte abhaken, ergeben so keinen Konflikt.
ANSPAREN = "ansparen"                                         # Schritt des früheren Ansparens von Hand: bleibt, damit alte Merker gültig sind
JAHRESWECHSEL_SCHRITTE = (ANSPAREN, "gleitzeit", "steuer", "sicherung", "aus")
JAHRESWECHSEL_VORSILBE = "jahreswechsel_"
JAHRESWECHSEL_META = re.compile(JAHRESWECHSEL_VORSILBE + "[0-9]{4}_(?:" + "|".join(JAHRESWECHSEL_SCHRITTE) + ")")
ERLEDIGT = "1"
# automatischer Übertrag beim früheren Ansparen von Hand „ansparen_auto_<Vorjahr>“, im Sync seit Format 5 (Geräte bis Format 4 lesen solche
# Dateien gar nicht); die App schreibt ihn nicht mehr (Frist statt Ansparen), alte Sicherungen und Sync-Dateien mit ihm bleiben lesbar
ANSPAREN_AUTO = "ansparen_auto_{}"
ANSPAREN_AUTO_META = re.compile(re.escape(ANSPAREN_AUTO.format("")) + "[0-9]{4}")
# „Resturlaub behalten“ je Urlaubsjahr (Angestellte: der Übertrag verfällt dann nicht am 31.03.), "1" oder "0"; im Sync seit Format 7
RESTURLAUB_BEHALTEN = "resturlaub_behalten_{}"
RESTURLAUB_BEHALTEN_META = re.compile(re.escape(RESTURLAUB_BEHALTEN.format("")) + "[0-9]{4}")
# Geführte Einrichtung beim ersten Start (funktionen.md 6.1): nur dieses Gerät, deshalb nicht in SYNC_META; fehlt = offen
EINRICHTUNG = "einrichtung"
EINRICHTUNG_STAENDE = ("fertig", "uebersprungen")
# Tag der Einrichtung „ab heute“ (U5, ISO-Datum, nur dieses Gerät): nur dann weist Zu tun im selben Jahr auf die Startwerte hin; „Seit Jahresbeginn“ merkt keinen
EINRICHTUNG_AB = "einrichtung_ab"
EINRICHTUNG_SEIT = ("heute", "jahresbeginn")
# genehmigte Übernahme bei der Kappung der Gleitzeit je Jahr, ganze Minuten 0 bis 999:59; im Sync seit Format 7
KAPPUNG_UEBERNAHME = "kappung_uebernahme_{}"
KAPPUNG_UEBERNAHME_META = re.compile(re.escape(KAPPUNG_UEBERNAHME.format("")) + "[0-9]{4}")
UEBERNAHME_FEHLER = "Genehmigte Übernahme: Jahr 1970 bis 2200, 0 bis 999:59 Stunden"
# „Daten prüfen“: je ignoriertem Befund „pruefen_ignoriert_<Schlüssel>“ = "1" (Schlüssel aus eintraege_pruefen, 16 Hex-Zeichen); ein Schlüssel je Befund,
# weil der Sync keine Listen zusammenführt. Im Sync seit Format 10.
PRUEFEN_IGNORIERT_VORSILBE = "pruefen_ignoriert_"
PRUEFEN_IGNORIERT_META = re.compile(PRUEFEN_IGNORIERT_VORSILBE + "[0-9a-f]{16}")
# „Zu tun“ › Ausblenden (Auftrag 16.12.2026): je Eintrag „zutun_aus_<Kennung>“ = "1" („Nicht mehr zeigen“) und „zutun_spaeter_<Kennung>“ = Datum bis
# („Später“, JJJJ-MM-TT); ein Schlüssel je Eintrag, weil der Sync keine Listen zusammenführt. Kennung wie in zutun (_eintrag). Im Sync seit Format 13.
ZUTUN_AUS_VORSILBE, ZUTUN_SPAETER_VORSILBE = "zutun_aus_", "zutun_spaeter_"
ZUTUN_KENNUNG = re.compile("[a-z0-9-]{1,60}")
ZUTUN_AUS_META = re.compile(ZUTUN_AUS_VORSILBE + ZUTUN_KENNUNG.pattern)
ZUTUN_SPAETER_META = re.compile(ZUTUN_SPAETER_VORSILBE + ZUTUN_KENNUNG.pattern)
EINTRAEGE_VORSILBE = stempel.EINTRAEGE_META.format("")                 # Schlüssel der Einträge je Tag (meta_lesen liest sie gesammelt)
# diese Einstellungen wandern mit; eigene Profile seit 18.11.2026 je Profil ein Satz „profil:<Name>“, damit Konflikte und Löschen nur dieses Profil treffen
EINTRAEGE_SCHLUESSEL = re.compile(re.escape(EINTRAEGE_VORSILBE) + r"\d{4}-\d{2}-\d{2}")    # Einträge je Tag, im Sync seit Format 8
UHR_SCHLUESSEL = (stempel.UHR_META, stempel.VERWORFEN_META, stempel.PAUSE_META)            # laufende Uhr, verdrängte Uhr, Pause-Merker: im Sync seit Format 13
SYNC_META = re.compile(r"buero_pro_woche(?:_monat)?|familientage_\d{4}|" + KAPPUNG_UEBERNAHME_META.pattern + "|" + EINTRAEGE_SCHLUESSEL.pattern + "|gleitzeit_start_min|freizeit_start_min|konfig|" + "|".join(UHR_SCHLUESSEL) + "|" + konfig.STARTWERTE + "|"
                           + NACHWEIS_META.pattern + "|" + JAHRESWECHSEL_META.pattern + "|" + ANSPAREN_AUTO_META.pattern + "|" + RESTURLAUB_BEHALTEN_META.pattern + "|" + PRUEFEN_IGNORIERT_META.pattern + "|" + ZUTUN_AUS_META.pattern + "|" + ZUTUN_SPAETER_META.pattern + "|" + re.escape(konfig.PROFIL_VORSILBE) + f"(?:{konfig.PROFIL_NAME.pattern})")
PROFILE_ALT = "profile"                                   # alle eigenen Profile in einem Satz (nur die Fassung vom 18.11.2026): wird beim Start umgestellt
PROFILE_UNLESBAR = "profile_unlesbar"                     # ein unlesbarer Sammelsatz bleibt hier liegen (nur auf diesem Gerät)
STAND_ARTEN = ("tag", "jahr", "konto", "meta", "abschnitte")
TAG_FELDER = ("ho", "dst", "art", "notiz", "konto", "attest", "freigabe", "kommen", "gehen", "pause", "befreit")   # Reihenfolge wie _tag_schreiben
# Spalten vermerk und geprueft alter Versionen (bis 26.11.2026) bleiben in der Datei, werden aber nicht mehr gelesen noch geschrieben
UHR_SPALTEN = (("kommen", "INTEGER NOT NULL DEFAULT -1"), ("gehen", "INTEGER NOT NULL DEFAULT -1"), ("pause", "INTEGER NOT NULL DEFAULT 0"))
ABSCHNITT_FELDER = ("von", "bis", "wochenstunden", "art", "arbeitstage", "tagesminuten")
ABSCHNITT_ORDNUNG = f"{', '.join(ABSCHNITT_FELDER)}, id"        # nach Inhalt: Die Nummer (id) ist je Gerät anders und entscheidet nie, welcher Abschnitt gilt
TAGESMINUTEN_SPALTE = ("tagesminuten", "TEXT NOT NULL DEFAULT ''")
BEFREIT_SPALTE = ("befreit", "INTEGER NOT NULL DEFAULT 0")     # Minuten stundenweise Dienstbefreiung (seit 09.12.2026)
# Spalten, die spätere Versionen alten Dateien anfügen; Kommen, Gehen, Pause seit 20261116 (alte Tage bleiben „ohne Uhrzeit“)
NEUE_SPALTEN = (("jahr", "uebertrag", "REAL"), ("tag", "konto", "INTEGER NOT NULL DEFAULT 0"), ("tag", "attest", "TEXT NOT NULL DEFAULT ''"),
                ("tag", "freigabe", "INTEGER NOT NULL DEFAULT 0"), *(("tag", name, typ) for name, typ in UHR_SPALTEN),
                ("tag", *BEFREIT_SPALTE))
WEG1_MELDUNG = "{} Abschnitte ohne Arbeitstage rechnen jetzt mit den Arbeitstagen der Regeln"     # Protokoll des Dienstes beim Umstellen (R4)
# eine Schema-Umstellung zur Zeit im ganzen Prozess: Jedes Db hat ein eigenes Schloss, und zwei Db derselben Datei (etwa gleichzeitige
# erste Demo-Anfragen) fügten sonst dieselbe Spalte zweimal an („duplicate column name“), denn SQLite schreibt ALTER TABLE sofort fest
_SCHEMA_SCHLOSS = threading.Lock()


class SchemaTeil:
    """Tabellen anlegen und alte Datenbanken umstellen (Teil von Db; nutzt self.lock, self._c, self._kopieren, self._meta_schreiben, self._stempeln)."""

    def _schema(self, sichern: bool = True):
        """Tabellen anlegen und ältere Datenbanken auf den heutigen Stand bringen (auch nach dem Wiederherstellen einer alten Sicherung).
        sichern: Vor der Umstellung einer Datenbank mit Einträgen wird eine Kopie in den Ordner „sicherung“ gelegt."""
        with self.lock, _SCHEMA_SCHLOSS:                   # Prüfen und Umstellen gehören zusammen, siehe _SCHEMA_SCHLOSS
            with self._c() as c:
                tabellen = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                mit_tagen = "tag" in tabellen and c.execute("SELECT 1 FROM tag LIMIT 1").fetchone() is not None
                spalten = {r[1] for r in c.execute("PRAGMA table_info(tag)")} if "tag" in tabellen else set()
                # Anmerkungen mit Steuerzeichen (Zeilenumbrüche aus dem Import): Andere Geräte lehnen sie im Sync ab, deshalb einmal bereinigen
                # dazu zu lange Anmerkungen (alte Sicherung): gekürzt statt abgelehnt
                unsauber = [(r[0], notiz_bereinigen(r[1])[:NOTIZ_MAX]) for r in c.execute("SELECT datum, notiz FROM tag WHERE notiz != ''")
                            if STEUERZEICHEN.search(r[1]) or len(r[1]) > NOTIZ_MAX] if mit_tagen else []
                profile_alt = "meta" in tabellen and c.execute("SELECT 1 FROM meta WHERE k=?", (PROFILE_ALT,)).fetchone() is not None
                umstellen = sichern and ((mit_tagen and ("stand" not in tabellen or any(n not in spalten for n, _ in (*UHR_SPALTEN, BEFREIT_SPALTE)) or bool(unsauber))) or profile_alt)
                umstellen = umstellen or (sichern and (_abschnitte_ohne_tagesminuten(c, tabellen) or ("jahr" in tabellen and bool(_frei_als_text(c)))))
                umstellen = umstellen or (sichern and mit_tagen and "papierkorb" not in tabellen)     # Papierkorb für Tage (A7, 25.11.2026)
                umstellen = umstellen or (sichern and _anspruch_pflicht(c) and (mit_tagen or c.execute("SELECT 1 FROM jahr LIMIT 1").fetchone() is not None))
                # Nachweis-Kopf und Namen freier Tage mit Zeichen, die erst seit der Härtung 14.12.2026 als Steuerzeichen gelten: wie die Anmerkungen bereinigen
                nachweis_unsauber = _nachweis_unsauber(c) if "meta" in tabellen else []
                umstellen = umstellen or (sichern and (bool(nachweis_unsauber) or ("jahr" in tabellen and bool(_frei_namen_unsauber(c)))))
                # Uhr-Sätze (Sync-Format 13, 16.12.2026): Satz einer laufenden Uhr nachtragen bzw. ungültige löschen ändert die Datei, also auch davor sichern
                uhr_satz = self._uhr_satz_faellig(c) if {"meta", "stempel"} <= tabellen else None
                uhr_unsauber = _uhr_saetze_unsauber(c) if "meta" in tabellen else []
                umstellen = umstellen or (sichern and (uhr_satz is not None or bool(uhr_unsauber)))
            if umstellen:
                ordner = os.path.join(os.path.dirname(os.path.abspath(self.pfad)), "sicherung")
                os.makedirs(ordner, mode=SICHERUNG_ORDNER_RECHTE, exist_ok=True)
                self._kopieren(self.pfad, os.path.join(ordner, f"vor-umstellung-{datetime.now():%Y-%m-%d_%H%M%S}.db"))
            with self._c() as c:
                c.executescript(SCHEMA)
                for tabelle, name, typ in NEUE_SPALTEN:
                    _spalte_ergaenzen(c, tabelle, name, typ)
                weg1 = _abschnitte_weg1(c)                       # vor dem Anlegen der Spalte: so kommt die Meldung genau einmal
                if _spalte_ergaenzen(c, "abschnitt", *TAGESMINUTEN_SPALTE) and weg1:
                    print(WEG1_MELDUNG.format(weg1), flush=True)
                _anspruch_darf_leer_sein(c)                      # nach allen neuen Spalten: übernimmt den Übertrag und hält ab hier die Schreibsperre
                for jahr, alt, neu in _frei_als_text(c):         # ohne Protokoll (wie _profile_umstellen): zwei Geräte mit denselben alten Daten bleiben gleich
                    c.execute("UPDATE jahr SET eigene_frei=? WHERE jahr=? AND eigene_frei=?", (neu, jahr, alt))
                for jahr, neu in _frei_namen_unsauber(c):         # nach _frei_als_text: das bereinigt dieselben Zeilen; vermerkt wie die Anmerkungen
                    c.execute("UPDATE jahr SET eigene_frei=? WHERE jahr=?", (neu, jahr))
                    self._stempeln(c, "jahr", str(jahr), True)
                for k, v in nachweis_unsauber:
                    c.execute("UPDATE meta SET v=? WHERE k=?", (v, k))
                    self._stempeln(c, "meta", k, True)
                for datum, notiz in unsauber:                      # als Änderung dieses Geräts vermerkt: Die anderen Geräte übernehmen die bereinigte Fassung
                    c.execute("UPDATE tag SET notiz=? WHERE datum=?", (notiz, datum))
                    self._stempeln(c, "tag", datum, True)
                if profile_alt:
                    self._profile_umstellen(c)
                for k in uhr_unsauber:
                    _satz_vergessen(c, k)
                if uhr_satz is not None:
                    self._meta_schreiben(c, stempel.UHR_META, uhr_satz)

    def _uhr_satz_faellig(self, c):
        """Sync-Satz, den eine Uhr bekommen muss, die schon vor Sync-Format 13 lief, sonst None (geschrieben wird er erst nach der Sicherung in _schema).
        Ohne Satz sähen die anderen Geräte die Uhr erst nach dem nächsten Kommen.
        Nur eine Uhr mit Beginn heute: Eine ältere ist vergessen (vor Format 13 beendete das Gehen eines anderen Geräts sie nie); mit Satz gälte
        beim ersten Sync ihr früheres Kommen und beendete die echte Uhr eines anderen Geräts (sync.uhr_entscheiden). Sie bleibt wie bisher nur hier.
        Eine unlesbare Uhr (alte Sicherung) bekommt keinen: Sie darf weder den Start noch die Sync-Datei verderben."""
        uhr = c.execute("SELECT art, start FROM stempel WHERE id=1").fetchone()
        satz = c.execute("SELECT v FROM meta WHERE k=?", (stempel.UHR_META,)).fetchone()
        if not uhr or (satz and stempel.satz_gueltig(satz[0])):            # ein ungültiger Satz fällt in _schema weg und wird ersetzt
            return None
        try:
            beginn = datetime.fromisoformat(uhr["start"])
            text = stempel.satz_text({"art": uhr["art"], "start": beginn}, stempel.neue_kennung())
        except (ValueError, TypeError):
            return None
        heute = self.uhr().astimezone().date()
        return text if stempel.satz_gueltig(text) and (beginn.astimezone() if beginn.tzinfo else beginn).date() == heute else None

    @staticmethod
    def _profile_umstellen(c) -> None:
        """Sammelsatz „profile“ (alle eigenen Profile in einem Satz) auf je Profil einen Satz „profil:<Name>“ umstellen.
        Die neuen Sätze tragen kein Protokoll (Fassung ALT): Zwei Geräte mit demselben alten Profil sind so gleich und kein Konflikt,
        verschiedene Profile werden vereint, und nur ein gleich benanntes Profil mit anderem Inhalt wird ein Konflikt.
        Ein unlesbarer Sammelsatz bleibt unter PROFILE_UNLESBAR erhalten (nur auf diesem Gerät)."""
        roh = c.execute("SELECT v FROM meta WHERE k=?", (PROFILE_ALT,)).fetchone()[0]
        try:
            profile = json.loads(roh)
            if not isinstance(profile, dict):
                raise ValueError("Profile")
        except (ValueError, RecursionError):                 # RecursionError: zu tief verschachtelt (sonst startet die App mit dieser Datei nie wieder)
            c.execute("INSERT OR REPLACE INTO meta (k,v) VALUES (?,?)", (PROFILE_UNLESBAR, roh))
            profile = {}
        for name, p in profile.items():
            if konfig.profil_name_gueltig(name) and isinstance(p, dict):
                c.execute("INSERT OR IGNORE INTO meta (k,v) VALUES (?,?)", (konfig.PROFIL_VORSILBE + name, konfig.profil_text(p)))
        c.execute("DELETE FROM meta WHERE k=?", (PROFILE_ALT,))
        c.execute("DELETE FROM stand WHERE art='meta' AND schluessel=?", (PROFILE_ALT,))
        c.execute("DELETE FROM konflikt WHERE art='meta' AND schluessel=?", (PROFILE_ALT,))


def _stempel_zeile(uhr: dict) -> tuple:
    """Die Stempeluhr {art, start} so, wie sie in der Tabelle stempel steht: (art, Beginn in der Minute; Sekunden fallen weg, Zählregel K4)."""
    return uhr["art"], uhr["start"].replace(second=0, microsecond=0).isoformat(timespec="seconds")


def _uhr_saetze_unsauber(c) -> list:
    """Schlüssel ungültiger Sätze der Stempeluhr (etwa aus einer eingespielten alten Sicherung); _schema löscht sie ohne Protokoll: Sonst ginge der
    Wert in die eigene Sync-Datei, und die anderen Geräte lehnten die ganze Datei ab (sync._wert_meta prüft sie streng, das Wiederherstellen nicht)."""
    saetze = ((stempel.UHR_META, stempel.satz_gueltig), (stempel.VERWORFEN_META, stempel.verworfen_text_gueltig), (stempel.PAUSE_META, stempel.pause_text_gueltig))
    return [k for k, gueltig in saetze if (r := c.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()) and not gueltig(r[0])]


def _satz_vergessen(c, k: str) -> None:
    """Einstellung k samt Eintrag im Protokoll in der Transaktion c entfernen, ohne Löschmarke: Das Löschen geht nicht an andere Geräte."""
    c.execute("DELETE FROM meta WHERE k=?", (k,))
    c.execute("DELETE FROM stand WHERE art='meta' AND schluessel=?", (k,))


def _uhr_tabelle(c, uhr) -> None:
    """Tabelle stempel in der Transaktion c auf die Uhr {art, start} setzen bzw. leeren (None), ohne Protokoll."""
    c.execute("DELETE FROM stempel")                         # ganz: eine alte oder fremde Tabelle ohne CHECK (id = 1) kann weitere Zeilen tragen
    if uhr:
        c.execute("INSERT INTO stempel (id,art,start) VALUES (1,?,?)", _stempel_zeile(uhr))


def _spalte_ergaenzen(c, tabelle: str, name: str, typ: str) -> bool:
    """Legt die Spalte an, wenn sie fehlt. Legt ein zweites Db-Objekt auf derselben Datei sie zur selben Zeit an,
    ist das kein Fehler (sonst bräche einer der beiden Starts mit „duplicate column name“ ab). Rückgabe: True, wenn dieser Aufruf sie angelegt hat."""
    if name in {r[1] for r in c.execute(f"PRAGMA table_info({tabelle})")}:
        return False
    try:
        c.execute(f"ALTER TABLE {tabelle} ADD COLUMN {name} {typ}")
    except sqlite3.OperationalError:
        if name not in {r[1] for r in c.execute(f"PRAGMA table_info({tabelle})")}:
            raise
        return False
    return True


def _anspruch_pflicht(c) -> bool:
    """True, wenn die Tabelle jahr noch einen Anspruch verlangt (Stand bis Sync-Format 13); ohne Tabelle False."""
    return any(name == "anspruch" and pflicht for _, name, _, pflicht, *_ in c.execute("PRAGMA table_info(jahr)"))


def _anspruch_darf_leer_sein(c) -> None:
    """Baut die Tabelle jahr alter Datenbanken neu auf, damit der Anspruch leer sein darf (SQLite kann NOT NULL nicht einzeln entfernen). Jede Zeile
    behält ihren Wert: Ob ihn die Person eingetragen hat, ist nicht mehr zu erkennen. Alles in einer Transaktion: Endet die App mittendrin, steht
    die alte Tabelle unverändert da. Geprüft wird darin noch einmal, falls ein zweiter Prozess schneller war."""
    if not _anspruch_pflicht(c):
        return
    c.execute("BEGIN IMMEDIATE")                             # sqlite3 öffnet für DROP und CREATE von selbst keine Transaktion
    if _anspruch_pflicht(c):
        zeilen = [tuple(r) for r in c.execute("SELECT jahr, anspruch, eigene_frei, uebertrag FROM jahr")]
        c.execute("DROP TABLE jahr")
        c.execute(JAHR_TABELLE)
        c.executemany("INSERT INTO jahr (jahr,anspruch,eigene_frei,uebertrag) VALUES (?,?,?,?)", zeilen)


def _abschnitte_weg1(c) -> int:
    """Zahl der Abschnitte mit Wochenstunden > 0 und ohne Arbeitstage: Früher Soll 0, seit R4 Weg 1 (Arbeitstage der Regeln)."""
    return c.execute("SELECT COUNT(*) FROM abschnitt WHERE wochenstunden > 0 AND arbeitstage = ''").fetchone()[0]


def _abschnitte_ohne_tagesminuten(c, tabellen: set) -> bool:
    """True, wenn es Abschnitte gibt und ihre Tabelle die Spalte tagesminuten noch nicht hat (dann vor der Umstellung sichern)."""
    return ("abschnitt" in tabellen and TAGESMINUTEN_SPALTE[0] not in {r[1] for r in c.execute("PRAGMA table_info(abschnitt)")}
            and c.execute("SELECT 1 FROM abschnitt LIMIT 1").fetchone() is not None)


def _frei_objekte(liste) -> list:
    """Eigene freie Tage als Objekte {"datum": "JJJJ-MM-TT", "name": Text} nach Datum; ein alter Eintrag (nur der Datumstext) bekommt den Namen ""."""
    return sorted(({"datum": x, "name": ""} if isinstance(x, str) else {"datum": x["datum"], "name": x["name"]} for x in liste), key=lambda x: x["datum"])


def _nachweis_unsauber(c) -> list:
    """Kopf des Monatsnachweises mit Steuerzeichen (aus Ständen vor der Härtung 14.12.2026, siehe konfig.STEUERZEICHEN_SEIT_1412):
    [(Schlüssel, bereinigter Text)]."""
    return [(k, notiz_bereinigen(v)) for k, v in c.execute("SELECT k, v FROM meta WHERE k LIKE ?", (NACHWEIS_VORSILBE + "%",))
            if NACHWEIS_META.fullmatch(k) and isinstance(v, str) and STEUERZEICHEN.search(v)]


def _frei_namen_unsauber(c) -> list:
    """Jahre, deren eigene freie Tage Namen mit Steuerzeichen tragen (aus Ständen vor der Härtung 14.12.2026): [(jahr, neuer Text mit bereinigten Namen)].
    Unlesbares bleibt, wie es ist (wie _frei_als_text)."""
    r = []
    for jahr, text in c.execute("SELECT jahr, eigene_frei FROM jahr"):
        try:
            liste = json.loads(text)
            if isinstance(liste, list) and any(isinstance(x, dict) and isinstance(x.get("name"), str) and STEUERZEICHEN.search(x["name"]) for x in liste):
                r.append((jahr, json.dumps([{**x, "name": notiz_bereinigen(x["name"])} if isinstance(x, dict) and isinstance(x.get("name"), str) else x
                                            for x in liste], ensure_ascii=False)))
        except (ValueError, TypeError, RecursionError):
            continue
    return r


def _frei_als_text(c) -> list:
    """Jahre, deren eigene freie Tage noch als Datumstexte gespeichert sind (vor Phase 2): [(jahr, alter Text, neuer Text mit Objekten)].
    Unlesbares bleibt, wie es ist: Der Start darf daran nicht scheitern (eine solche Sicherung lehnt pruefe_sicherung ab)."""
    r = []
    for jahr, text in c.execute("SELECT jahr, eigene_frei FROM jahr"):
        try:
            liste = json.loads(text)
            if isinstance(liste, list) and any(isinstance(x, str) for x in liste):
                r.append((jahr, text, json.dumps(_frei_objekte(liste), ensure_ascii=False)))
        except (ValueError, TypeError, KeyError, RecursionError):
            continue
    return r
