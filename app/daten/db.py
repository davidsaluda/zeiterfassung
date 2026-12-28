# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""SQLite-Speicher für die Zeiterfassung-App. Eine Verbindung je Aufruf, alle Zugriffe unter einem Schloss.

Für das Synchronisieren zwischen Geräten merkt sich die Tabelle „stand“ zu jedem Tag und jeder Einstellung, wann und auf welchem Gerät sie zuletzt
geändert wurde, dazu die Fassung (je Gerät ein Zähler). Gelöschtes bleibt dort als Markierung stehen. Die Regeln des Zusammenführens stehen in sync.py."""
import contextlib
import json
import os
import sqlite3
import tempfile
import threading
from datetime import date, datetime, timezone

from kern.regeln import JAHR_MAX, JAHR_MIN, URLAUB_MAX, Tag, Abschnitt, gleittage_max, ist_werktag, kind_krank_max, notiz_bereinigen, zahl_gueltig
from daten import konfig, stempel, wecker
from kern.urlaub import Konto, ERHOLUNG_VORGABE

# Schnittstelle: Alles aus den Teilmodulen bleibt über daten.db erreichbar (Importe anderer Module laufen unverändert)
from daten.db_schema import (
    SCHEMA, ALT, ZAEHLER_AB, ZAEHLER_AB_FORM, ZAEHLER_AB_MAX, OHNE_GERAET, SICHERUNG_ORDNER_RECHTE, ABSCHNITTE, ABSCHNITTE_MAX, ABSCHNITTE_ZU_VIELE, NACHWEIS_FELDER, NACHWEIS_WAHL,
    NACHWEIS_VORSILBE, NACHWEIS_MAX, NACHWEIS_META, ANSPAREN, JAHRESWECHSEL_SCHRITTE, JAHRESWECHSEL_VORSILBE, JAHRESWECHSEL_META, ERLEDIGT,
    ANSPAREN_AUTO, ANSPAREN_AUTO_META, RESTURLAUB_BEHALTEN, RESTURLAUB_BEHALTEN_META, EINRICHTUNG, EINRICHTUNG_STAENDE, EINRICHTUNG_AB,
    EINRICHTUNG_SEIT, KAPPUNG_UEBERNAHME, KAPPUNG_UEBERNAHME_META, UEBERNAHME_FEHLER, PRUEFEN_IGNORIERT_VORSILBE, PRUEFEN_IGNORIERT_META,
    ZUTUN_AUS_VORSILBE, ZUTUN_SPAETER_VORSILBE, ZUTUN_KENNUNG, ZUTUN_AUS_META, ZUTUN_SPAETER_META,
    EINTRAEGE_VORSILBE, EINTRAEGE_SCHLUESSEL, UHR_SCHLUESSEL, SYNC_META, PROFILE_ALT, PROFILE_UNLESBAR, STAND_ARTEN, TAG_FELDER, UHR_SPALTEN,
    ABSCHNITT_FELDER, ABSCHNITT_ORDNUNG, TAGESMINUTEN_SPALTE, BEFREIT_SPALTE, NEUE_SPALTEN, WEG1_MELDUNG, _SCHEMA_SCHLOSS, SchemaTeil, _stempel_zeile,
    _satz_vergessen, _uhr_tabelle, _spalte_ergaenzen, _abschnitte_weg1, _abschnitte_ohne_tagesminuten, _frei_objekte,
    _nachweis_unsauber, _frei_namen_unsauber, _frei_als_text, _uhr_saetze_unsauber, JAHR_TABELLE, _anspruch_pflicht, _anspruch_darf_leer_sein)  # noqa: F401
from daten.db_pruefung import (
    ERLAUBTE_TABELLEN, SQLITE_KOPF, SQLITE_VERSION_AN, SQLITE_VERSIONEN, SICHERUNG_MAX, SICHERUNG_KEINE_DB, SICHERUNG_FREMD, SICHERUNG_BESCHAEDIGT,
    SICHERUNG_UNLESBAR, SICHERUNG_ZU_GROSS, _tag_gueltig, _pruefe_tage, STAND_GERAET, STAND_GERAETE_MAX, STAND_ZAEHLER_MAX, STAND_ZEIT_MAX,
    _stand_schluessel, _stand_gueltig, _datum, _jahreszahl, _jahr_gueltig, _frei_eintrag_gueltig, _konto_gueltig, _abschnitt_gueltig, _meta_gueltig,
    meta_eintrag_gueltig, _nachweis_pruefen, _zaehler_ab_gueltig, ZEILEN_PRUEFEN, _pruefe_zeilen, _wegwerf_kopie, _frische_db, _heutige_spalten,
    _heutige_indizes, _pruefe_aufbau, PRUEFREGEL, PRUEFWORT, _schluessel, ZUSATZ_HINTER_KLAMMER, AFFINITAETEN, _affinitaet, _spaltentypen,
    _zusatz_aus_pragma, _zusatz_aus_text, _zusatz_oder_kommentar, _typ_fremd, _pruefregeln, _heutige_form, _form_fremd, _pruefe_form,
    pruefe_sicherung, START_MIN_FORM, START_MIN_MAX)  # noqa: F401
from daten.db_sync import SAMMEL, SyncTeil, fassung_kuerzen, vereinen, _abschnitte_uebernehmen, _ortszeit  # noqa: F401
from daten.db_sicherung import (
    KOPIEN_BEHALTEN, VOR_WIEDERHERSTELLUNG, SicherungTeil, alte_kopien_loeschen, _neue_datei, sicherung_liste, VERDICHTEN_AB_SEITEN,
    VERDICHTEN_WARTEN_S, SICHERUNG_TEIL, NACHTSICHERUNG, nachtsicherungen, sicherung_stand, _NACHT_VERSUCHE, _PROBEN, _ergebnis_merken, _ergebnis,
    _fehler_zeit, nacht_versuch_merken, nacht_versuch, nacht_fehler, probe_merken, letzte_probe, probe_fehler, SQLITE_VOLL)  # noqa: F401
from daten.sicherung import wegwerf_ordner

LEEREN_TABELLEN = ("tag", "jahr", "abschnitt", "konto", "meta")   # Db.leeren (Demo); die Uhr leert _uhr_tabelle
LEERER_TAG = {"ho": 0, "dst": 0, "art": "", "notiz": ""}      # so geschrieben, wird ein Tag gelöscht
# Startstände der Konten (R6): mit „Erfassung gültig ab“ im JSON der Startwerte, sonst im eigenen Meta-Schlüssel wie bisher
KONTEN = {"gleitzeit": ("gleitzeit_min", "gleitzeit_start_min"), "freizeit": ("freizeit_min", "freizeit_start_min")}


ALLES, KEIN_TAG = date.min, date.max                      # Grenzfälle für „geändert ab“
AENDERUNGEN_MERKEN = 500


class Db(SchemaTeil, SyncTeil, SicherungTeil):
    """Datenbank der App (SQLite): Tage, Urlaubsjahre, Konten, Abschnitte, Stempeluhr, Einstellungen und das Änderungsprotokoll für das Synchronisieren."""
    def __init__(self, pfad: str, geraet: str = OHNE_GERAET):
        """Öffnet die Datenbank unter „pfad“ (legt Ordner und Datei an) und stellt das Schema her. geraet: Kennung dieses Geräts im Änderungsprotokoll."""
        self.pfad = pfad
        self.geraet = geraet                               # Kennung dieses Geräts für das Änderungsprotokoll
        self.uhr = lambda: datetime.now(timezone.utc)      # Änderungszeit in Weltzeit (Geräte in verschiedenen Zeitzonen bleiben vergleichbar)
        self.lock = threading.RLock()
        self.gen = 0                                       # zählt Schreibzugriffe (Schlüssel für alle Zwischenspeicher)
        self._aenderungen = []                             # (gen, frühester betroffener Tag) der letzten Schreibzugriffe, siehe geaendert_seit
        self._cache = {}                                   # gelesene Daten bis zum nächsten Schreibzugriff
        self._aufnahme = None                              # {iso: (vorher, nachher)} während aufnahme() läuft, sonst None
        self._offen = None                                 # Verbindung der Transaktion, während aufnahme() läuft, sonst None
        self._rueckgaengig = None                          # das gemerkte Rückgängig (rueckgaengig.py), nur im Speicher: nach Neustart nichts zurückzunehmen
        self.paket_gemerkt = None                          # (Schlüssel, Paket, Abdruck) der zuletzt gebauten eigenen Sync-Datei (sync._eigenes_paket)
        self.lebende = None                                # Kennungen der Geräte mit frischer Sync-Datei (setzt sync), None = unbekannt (fassung_kuerzen)
        os.makedirs(os.path.dirname(os.path.abspath(pfad)), exist_ok=True)
        self._schema()

    def _c(self):
        """Neue Verbindung zur Datei als Kontext: Schloss halten, bei Erfolg speichern (commit), bei Fehler zurückrollen, am Ende schließen.
        Während aufnahme() läuft: deren Verbindung; dann speichert oder verwirft erst die Aufnahme."""
        with self.lock:                                     # andere Fäden warten hier, bis die Aufnahme fertig ist, und sehen ihre Verbindung nie
            if self._offen is not None:
                return _Ctx(self._offen, self.lock, in_aufnahme=True)
        con = sqlite3.connect(self.pfad, timeout=10)
        con.row_factory = sqlite3.Row
        return _Ctx(con, self.lock)

    def _tag_schreiben(self, c, datum: date, ho, dst, art, notiz, konto=0, attest="", freigabe=0, kommen=-1, gehen=-1, pause=0, befreit=0) -> None:
        """Tag in der Transaktion „c“ schreiben; ein ganz leerer Tag (keine Zeit, Art, Anmerkung und kein Kommen) wird gelöscht. Vermerkt die Änderung im Protokoll
        und, während aufnahme() läuft, den Stand vor dem ersten und nach dem letzten Schreiben des Tages."""
        iso = datum.isoformat()
        auf = self._aufnahme
        vorher = _tag_zeile(c, iso) if auf is not None and iso not in auf else None
        vorhanden = c.execute("SELECT 1 FROM tag WHERE datum=?", (iso,)).fetchone() is not None
        # Mit Uhrzeit bleibt der Tag auch mit 0 Minuten: ganz gekappte Arbeit (regeln.tag_rechnen) behält Kommen, Gehen und Kappzeit
        leer = not ho and not dst and not art and not notiz and kommen < 0 and not befreit
        if leer:
            c.execute("DELETE FROM tag WHERE datum=?", (iso,))
        else:
            c.execute("INSERT OR REPLACE INTO tag (datum,ho,dst,art,notiz,konto,attest,freigabe,kommen,gehen,pause,befreit) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                      (iso, ho or 0, dst or 0, art or "", notiz or "", konto or 0, attest or "", 1 if freigabe else 0, kommen, gehen, pause or 0, befreit or 0))
        self._stempeln(c, "tag", iso, vorhanden, leer)
        if auf is not None:
            auf[iso] = (auf[iso][0] if iso in auf else vorher, _tag_zeile(c, iso))

    def _geaendert(self, ab: date = ALLES):
        """ab: frühester Tag, dessen Tageswerte sich geändert haben können (ALLES = unbekannt, KEIN_TAG = keine Tageswerte betroffen)."""
        with self.lock:
            self.gen += 1
            self._cache.clear()
            self._aenderungen.append((self.gen, ab))
            del self._aenderungen[:-AENDERUNGEN_MERKEN]
        wecker.melden()                                     # offene Seiten (GET /api/stand/warten) und die Automatik erfahren es sofort

    def geaendert_seit(self, gen: int) -> date:
        """Frühester Tag, dessen Tageswerte sich seit dem Stand „gen“ geändert haben können. Laufende Summen bleiben bis zum Tag davor gültig.
        KEIN_TAG: nichts an Tageswerten geändert. ALLES: unbekannt (zu lange her oder eine Änderung ohne Tagesbezug)."""
        with self.lock:
            if gen == self.gen:
                return KEIN_TAG
            if not self._aenderungen or self._aenderungen[0][0] > gen + 1:
                return ALLES
            return min(ab for g, ab in self._aenderungen if g > gen)

    def _merken(self, schluessel, laden):
        """Ergebnis von „laden()“ unter dem Schlüssel merken, bis der nächste Schreibzugriff den Zwischenspeicher leert."""
        with self.lock:
            if schluessel not in self._cache:
                self._cache[schluessel] = laden()
            return self._cache[schluessel]

    # Tage
    def tag_setzen(self, datum: date, ho: int, dst: int, art: str, notiz: str, konto: int = 0, attest: str = "", freigabe: int = 0,
                   kommen: int = -1, gehen: int = -1, pause: int = 0, meta: tuple = None, befreit: int = 0, uhr_beenden: bool = False):
        """Einen Tag speichern (ho/dst in Minuten, Art, Anmerkung, Konto, Attest, Freigabe, Kommen/Gehen in Minuten ab Mitternacht, Pause,
        Minuten stundenweise Dienstbefreiung);
        ein leerer Tag wird gelöscht.
        meta: (Schlüssel, Text) einer Einstellung, die in derselben Transaktion mitgeschrieben (Text None: gelöscht) wird (Einträge der Stempeluhr), sonst None.
        uhr_beenden: die laufende Uhr in derselben Transaktion beenden (Gehen), damit kein Sync den gebuchten Tag samt laufender Uhr sieht."""
        with self._c() as c:
            self._tag_schreiben(c, datum, ho, dst, art, notiz, konto, attest, freigabe, kommen, gehen, pause, befreit)
            if meta:
                self._meta_schreiben(c, *meta)
            if uhr_beenden:
                self._uhr_schreiben(c, None)
        self._geaendert(datum)

    def tage_setzen(self, zeilen):
        """Mehrere Tage in einer Transaktion schreiben (leere Tage werden gelöscht)."""
        with self._c() as c:
            for zeile in zeilen:                          # (datum, ho, dst, art, notiz, konto[, attest, freigabe, kommen, gehen, pause, befreit])
                self._tag_schreiben(c, *zeile)
        self._geaendert(min((z[0] for z in zeilen), default=KEIN_TAG))

    @contextlib.contextmanager
    def aufnahme(self):
        """Rekorder für Rückgängig (funktionen.md 1). Liefert {iso: (vorher, nachher)}: je Tag, den die Aktion schreibt, alle TAG_FELDER vor dem ersten
        und nach dem letzten Schreiben (None = kein Eintrag). Hält die ganze Zeit das Schloss, damit kein anderer Faden in die Aufnahme schreibt.
        Alles darin ist eine Transaktion: Endet die App mittendrin oder schlägt die Aktion fehl, ist nichts geschrieben (ein geleerter Tag ohne seinen
        Papierkorb-Eintrag wäre verloren). Bei einem Fehler steht Zurückgerolltes trotzdem in der Aufnahme: dann nicht merken. Nicht verschachteln."""
        with self.lock:
            gen = self.gen
            try:
                with self._c() as c:
                    self._aufnahme, self._offen = {}, c
                    try:
                        yield self._aufnahme
                    finally:
                        self._aufnahme = self._offen = None
            except BaseException:
                if self.gen != gen:                          # der Zwischenspeicher kann Zurückgerolltes enthalten
                    self._geaendert()
                raise

    def zuruecksetzen(self, aenderungen: dict, stempel: dict = None, stempel_neu: dict = None, meta: dict = None) -> int:
        """Rückgängig in einer Transaktion: jeden Tag aus „aenderungen“ ({iso: (vorher, nachher)} aus aufnahme) auf „vorher“ setzen und, falls gegeben,
        die Stempeluhr {art, start} wieder laufen lassen (nach Gehen) bzw. die gestartete Uhr stempel_neu anhalten (nach Kommen); beide zusammen setzen
        die Uhr von stempel_neu auf stempel zurück (nach „Beginn korrigieren“). Nur wenn jeder Tag noch genau „nachher“ ist und keine bzw. genau die
        Uhr stempel_neu läuft, sonst InzwischenGeaendert und nichts geändert. meta ({Schlüssel: Text oder None}): Einstellungen, die in derselben
        Transaktion auf den Stand davor gehen (die Einträge der Stempeluhr eines Tages, None = gelöscht). Die Tage sind eine
        neue Änderung (Fassung steigt, andere Geräte übernehmen sie), ebenso die Uhr (Sync-Satz stempel.UHR_META). Rückgabe: Zahl der Tage."""
        with self._c() as c:
            if any(_tag_zeile(c, iso) != nachher for iso, (_, nachher) in aenderungen.items()):
                raise InzwischenGeaendert("Tag")
            uhr = c.execute("SELECT art, start FROM stempel WHERE id=1").fetchone()
            if (stempel and uhr and not stempel_neu) or (stempel_neu and (not uhr or (uhr["art"], uhr["start"]) != _stempel_zeile(stempel_neu))):
                raise InzwischenGeaendert("Stempeluhr")
            if stempel_neu and not stempel:                  # mit stempel ersetzt die Uhr unten dieselbe Uhr und behält ihre Kennung
                self._uhr_schreiben(c, None)
            for iso, (vorher, _) in aenderungen.items():
                self._tag_schreiben(c, date.fromisoformat(iso), **(vorher or LEERER_TAG))
            for k, v in (meta or {}).items():
                self._meta_schreiben(c, k, v)
            if stempel:
                self._uhr_schreiben(c, stempel)
        self._geaendert(min((date.fromisoformat(iso) for iso in aenderungen), default=KEIN_TAG))
        return len(aenderungen)

    @staticmethod
    def _tag(r):
        """Zeile der Tabelle tag als Tag."""
        return Tag(date.fromisoformat(r["datum"]), **{f: r[f] for f in TAG_FELDER})

    def tage(self, jahr: int):
        """Alle Tage des Jahres, nach Datum sortiert."""
        def laden():
            """Liest die Tage des Jahres aus der Datei."""
            with self._c() as c:
                return [self._tag(r) for r in c.execute("SELECT * FROM tag WHERE datum BETWEEN ? AND ? ORDER BY datum", (f"{jahr}-01-01", f"{jahr}-12-31"))]
        return list(self._merken(("tage", jahr), laden))

    def tage_alle(self):
        """Alle Tage der Datenbank, nach Datum sortiert."""
        def laden():
            """Liest alle Tage aus der Datei."""
            with self._c() as c:
                return [self._tag(r) for r in c.execute("SELECT * FROM tag ORDER BY datum")]
        return list(self._merken("tage_alle", laden))

    def hat_tage(self) -> bool:
        """True, wenn die Datenbank mindestens einen Tag hat: die eine Bedingung für Nachtsicherung (server.sichern_wenn_tage) und ihr Alter in /health."""
        with self._c() as c:                                  # eine Zeile genügt: /health fragt oft, alle Tage zu laden wäre unnötig teuer
            return c.execute("SELECT 1 FROM tag LIMIT 1").fetchone() is not None

    # Jahre
    def _jahr_lesen(self, jahr: int) -> dict:
        """Zeile des Jahres (gemerkt): anspruch (None = Regel), frei [{datum: date, name}] nach Datum, uebertrag. Ohne Zeile: nichts davon."""
        def laden():
            """Liest die Zeile des Jahres; ohne Zeile: kein Anspruch, keine freien Tage, kein Übertrag."""
            with self._c() as c:
                r = c.execute("SELECT * FROM jahr WHERE jahr=?", (jahr,)).fetchone()
            if not r:
                return {"anspruch": None, "frei": [], "uebertrag": None}
            frei = [{"datum": date.fromisoformat(x["datum"]), "name": x["name"]} for x in _frei_objekte(json.loads(r["eigene_frei"]))]
            return {"anspruch": r["anspruch"], "frei": frei, "uebertrag": r["uebertrag"]}
        return self._merken(("jahr", jahr), laden)

    def jahr_einstellung(self, jahr: int) -> dict:
        """Einstellung eines Jahres: anspruch (Urlaubstage; ohne eigenen Wert anspruch_regel), eigene_frei (Liste von Daten, ohne Namen)
        und uebertrag (Tage oder None = automatisch berechnet). Die Namen der eigenen freien Tage liefert eigene_feiertage."""
        e = self._jahr_lesen(jahr)
        anspruch = e["anspruch"] if e["anspruch"] is not None else self.anspruch_regel(jahr)
        return {"anspruch": anspruch, "eigene_frei": [x["datum"] for x in e["frei"]], "uebertrag": e["uebertrag"]}

    @staticmethod
    def anspruch_regel(jahr: int) -> float:
        """Anspruch des Jahres nach der Regel „Urlaubstage pro Jahr“ (ohne Kürzung und Zusatzurlaub)."""
        return float(konfig.fuer_jahr(jahr).get("urlaub_tage", ERHOLUNG_VORGABE))

    def eigener_anspruch(self, jahr: int):
        """Der von der Person für dieses Jahr eingetragene Anspruch in Tagen; None = das Jahr folgt der Regel."""
        return self._jahr_lesen(jahr)["anspruch"]

    def anspruch_zurueck(self, jahr: int, wert: float) -> None:
        """Rückgängig nach „Wieder nach Regel“: trägt den eigenen Anspruch wieder ein, freie Tage und Übertrag bleiben. Wurde inzwischen ein anderer
        eingetragen (hier oder beim Synchronisieren), InzwischenGeaendert und nichts geändert."""
        with self.lock:
            if self.eigener_anspruch(jahr) is not None:
                raise InzwischenGeaendert("Anspruch")
            self.jahr_setzen(jahr, wert, self.eigene_frei_tage(jahr))

    def eigene_feiertage(self, jahr: int) -> list:
        """Einmalige eigene freie Tage des Jahres mit Namen: [{"datum": date, "name": Text}] nach Datum ("" = ohne Namen, z. B. alte Daten)."""
        return [dict(x) for x in self._jahr_lesen(jahr)["frei"]]

    def eigene_frei_tage(self, jahr: int) -> set:
        """Die einmaligen eigenen freien Tage des Jahres als Menge von Daten (für Rechnungen, die nur „frei oder nicht“ brauchen)."""
        return {x["datum"] for x in self._jahr_lesen(jahr)["frei"]}

    def uebertrag_setzen(self, jahr: int, wert):
        """Resturlaub aus dem Vorjahr von Hand festlegen; None = wieder automatisch berechnen."""
        with self._c() as c:
            self._uebertrag_schreiben(c, jahr, wert)
        self._geaendert(date(jahr, 1, 1))

    def kappung_uebernahme(self, jahr: int) -> int:
        """Genehmigte Übernahme bei der Kappung der Gleitzeit am Stichtag des Jahres in Minuten (0 ohne Eintrag). Gespeicherte Werte sind beim
        Schreiben, im Sync und beim Wiederherstellen geprüft (meta_eintrag_gueltig)."""
        return int(self.meta_lesen(KAPPUNG_UEBERNAHME.format(jahr), "0"))

    def kappung_uebernahme_setzen(self, jahr: int, stunden) -> None:
        """Genehmigte Übernahme eines Jahres in Stunden speichern (gespeichert als ganze Minuten, gerundet). Eingaben: Jahr JAHR_MIN bis JAHR_MAX,
        Stunden als Zahl 0 bis 999:59. Fehler: konfig.KonfigFehler mit UEBERNAHME_FEHLER."""
        zahl = isinstance(stunden, (int, float)) and not isinstance(stunden, bool) and isinstance(jahr, int) and not isinstance(jahr, bool)
        if not zahl or not JAHR_MIN <= jahr <= JAHR_MAX or not zahl_gueltig(stunden * 60, 0, konfig.STARTWERTE_KONTO_MAX):
            raise konfig.KonfigFehler(UEBERNAHME_FEHLER)
        self.meta_setzen(KAPPUNG_UEBERNAHME.format(jahr), round(stunden * 60))

    def _uebertrag_schreiben(self, c, jahr: int, wert) -> None:
        """Übertrag des Jahres in der Transaktion „c“ schreiben (None = automatisch) und im Protokoll vermerken. Der Anspruch bleibt, wie er ist;
        ein neues Jahr folgt der Regel."""
        vorhanden = c.execute("SELECT 1 FROM jahr WHERE jahr=?", (jahr,)).fetchone() is not None
        c.execute("INSERT INTO jahr (jahr,eigene_frei,uebertrag) VALUES (?,'[]',?) ON CONFLICT(jahr) DO UPDATE SET uebertrag=excluded.uebertrag",
                  (jahr, None if wert is None else float(wert)))
        self._stempeln(c, "jahr", str(jahr), vorhanden)

    def jahr_setzen(self, jahr: int, anspruch, eigene_frei, namen: dict = None):
        """Anspruch (Tage; None = nach Regel, nie den Wert der Regel übergeben, sonst folgt das Jahr ihr nicht mehr) und eigene freie Tage (Daten)
        des Jahres speichern; ein vorhandener Übertrag bleibt.
        namen: {Datum: Name} der eigenen freien Tage; None = die gespeicherten Namen bleibender Tage behalten (Aufrufer ohne Namen löschen sie nicht)."""
        if namen is None:
            namen = {x["datum"]: x["name"] for x in self._jahr_lesen(jahr)["frei"]}
        frei = [{"datum": d.isoformat(), "name": namen.get(d, "")} for d in sorted(set(eigene_frei))]
        with self._c() as c:
            vorhanden = c.execute("SELECT 1 FROM jahr WHERE jahr=?", (jahr,)).fetchone() is not None
            c.execute("INSERT INTO jahr (jahr,anspruch,eigene_frei) VALUES (?,?,?) ON CONFLICT(jahr) DO UPDATE SET anspruch=excluded.anspruch, eigene_frei=excluded.eigene_frei",
                      (jahr, None if anspruch is None else float(anspruch), json.dumps(frei, ensure_ascii=False)))
            self._stempeln(c, "jahr", str(jahr), vorhanden)
        self._geaendert(date(jahr, 1, 1))

    # Abschnitte
    @staticmethod
    def _abschnitt(r):
        """Zeile der Tabelle abschnitt als Abschnitt (mit tagesminuten, Stunden je Tag wie „Mo:480,Di:360“, "" = keine)."""
        return Abschnitt(date.fromisoformat(r["von"]), date.fromisoformat(r["bis"]), r["wochenstunden"], r["art"], r["arbeitstage"], r["id"], tagesminuten=r["tagesminuten"])

    def abschnitte(self, jahr=None):
        """Abschnitte nach Beginn, Ende und übrigem Inhalt sortiert (ABSCHNITT_ORDNUNG, wie db_sync.saetze: Es gilt auf jedem Gerät derselbe, regeln.abschnitt_fuer);
        mit „jahr“ nur die, die sich mit diesem Jahr überschneiden."""
        def laden():
            """Liest die Abschnitte aus der Datei."""
            with self._c() as c:
                if jahr is None:
                    rows = c.execute(f"SELECT * FROM abschnitt ORDER BY {ABSCHNITT_ORDNUNG}")
                else:
                    rows = c.execute(f"SELECT * FROM abschnitt WHERE von<=? AND bis>=? ORDER BY {ABSCHNITT_ORDNUNG}", (f"{jahr}-12-31", f"{jahr}-01-01"))
                return [self._abschnitt(r) for r in rows]
        return list(self._merken(("abschnitte", jahr), laden))

    def abschnitt_speichern(self, a: Abschnitt) -> int:
        """Abschnitt neu anlegen (id 0) oder ändern; gibt die Nummer (id) zurück. Die Abschnitte zählen beim Synchronisieren als ein Ganzes.
        Ohne Stunden je Tag (tagesminuten "") gilt Weg 1 oder 2. Fehler: ValueError, wenn die Stunden je Tag nicht zu den Arbeitstagen passen
        (konfig.tagesminuten_pruefen) oder ein Arbeitstag doppelt steht; InzwischenGeaendert, wenn es die Nummer nicht (mehr) gibt
        (das Synchronisieren legt die Abschnitte mit neuen Nummern an); dann ist nichts gespeichert."""
        konfig.tagesminuten_pruefen(a.tagesminuten, a.arbeitstage)
        konfig.arbeitstage_lesen(a.arbeitstage)            # KonfigFehler (ValueError) bei „Mo,Mo“: halbierte das Tagessoll (Wochenstunden geteilt durch die Zahl der Tage)
        with self._c() as c:
            if not a.id and c.execute("SELECT COUNT(*) FROM abschnitt").fetchone()[0] >= ABSCHNITTE_MAX:
                raise konfig.KonfigFehler(ABSCHNITTE_ZU_VIELE)
            self._stempeln(c, *ABSCHNITTE, c.execute("SELECT 1 FROM abschnitt LIMIT 1").fetchone() is not None)
            if a.id:
                if not c.execute("UPDATE abschnitt SET von=?,bis=?,wochenstunden=?,art=?,arbeitstage=?,tagesminuten=? WHERE id=?",
                                 (a.von.isoformat(), a.bis.isoformat(), a.wochenstunden, a.art, a.arbeitstage, a.tagesminuten, a.id)).rowcount:
                    raise InzwischenGeaendert(ABSCHNITTE[0])   # rollt auch den Stempel zurück: keine Scheinänderung für andere Geräte
                aid = a.id
            else:
                aid = c.execute("INSERT INTO abschnitt (von,bis,wochenstunden,art,arbeitstage,tagesminuten) VALUES (?,?,?,?,?,?)",
                                (a.von.isoformat(), a.bis.isoformat(), a.wochenstunden, a.art, a.arbeitstage, a.tagesminuten)).lastrowid
        self._geaendert()
        return aid

    def abschnitt_loeschen(self, aid: int):
        """Löscht den Abschnitt mit der Nummer „aid“. Fehler: InzwischenGeaendert, wenn es ihn nicht (mehr) gibt (z. B. nach dem Synchronisieren); dann bleibt alles, wie es war."""
        with self._c() as c:
            self._stempeln(c, *ABSCHNITTE, True)
            if not c.execute("DELETE FROM abschnitt WHERE id=?", (aid,)).rowcount:
                raise InzwischenGeaendert(ABSCHNITTE[0])
        self._geaendert()

    # Konten (angesparter Urlaub)
    def konten(self):
        """Alle Konten angesparten Urlaubs, nach Herkunftsjahr sortiert."""
        def laden():
            """Liest die Konten aus der Datei."""
            with self._c() as c:
                return [Konto(r["herkunft"], r["tage"]) for r in c.execute("SELECT * FROM konto ORDER BY herkunft")]
        return list(self._merken("konten", laden))

    def konto_setzen(self, herkunft: int, tage: float):
        """Tage des Kontos für ein Herkunftsjahr setzen; 0 Tage löscht das Konto."""
        with self._c() as c:
            self._konto_schreiben(c, herkunft, tage)
        self._geaendert()

    def _konto_schreiben(self, c, herkunft: int, tage: float) -> None:
        """Konto des Herkunftsjahrs in der Transaktion „c“ schreiben (0 Tage = löschen) und im Protokoll vermerken."""
        vorhanden = c.execute("SELECT 1 FROM konto WHERE herkunft=?", (herkunft,)).fetchone() is not None
        if tage:
            c.execute("INSERT OR REPLACE INTO konto (herkunft,tage) VALUES (?,?)", (herkunft, float(tage)))
        else:
            c.execute("DELETE FROM konto WHERE herkunft=?", (herkunft,))
        self._stempeln(c, "konto", str(herkunft), vorhanden, not tage)

    # Stempeluhr (eine laufende Zeit)
    def stempel_lesen(self):
        """Die laufende Zeit {art, start} oder None, wenn keine läuft. start ohne Sekunden, auch bei einer Uhr, die vor dem 25.11.2026
        mit Sekunden gespeichert wurde (Zählregel K4: die Minute des Beginns gilt)."""
        with self._c() as c:
            r = c.execute("SELECT art, start FROM stempel WHERE id=1").fetchone()
        return {"art": r["art"], "start": datetime.fromisoformat(r["start"]).replace(second=0)} if r else None

    def stempel_setzen(self, art: str, start: datetime):
        """Startet die laufende Zeit (ersetzt eine vorhandene); der Sync-Satz der Uhr kommt in derselben Transaktion mit."""
        with self._c() as c:
            self._uhr_schreiben(c, {"art": art, "start": start})
        self._geaendert(KEIN_TAG)

    def stempel_loeschen(self):
        """Beendet die laufende Zeit, ohne zu buchen; der Sync-Satz der Uhr bekommt eine Löschmarke (beendet sie auf den anderen Geräten)."""
        with self._c() as c:
            self._uhr_schreiben(c, None)
        self._geaendert(KEIN_TAG)

    def _uhr_schreiben(self, c, uhr) -> None:
        """Die Uhr {art, start} oder None (keine) in der Transaktion c: Tabelle stempel und Sync-Satz stempel.UHR_META samt Protokoll.
        Eine neue Uhr bekommt eine neue Kennung, eine ersetzte laufende (Beginn korrigieren) behält ihre; der Stopp trägt die Kennung der Uhr,
        die er beendet, und beendet auf den anderen Geräten nur sie (sync.uhr_entscheiden). Eine Uhr ohne Kennung (Satz vom 16.12.2026) endet
        mit einer Löschmarke wie bisher. Ohne laufende Uhr im Satz kein neuer Stopp."""
        r = c.execute("SELECT v FROM meta WHERE k=?", (stempel.UHR_META,)).fetchone()
        lief, kennung = stempel.satz_lesen(r["v"]) if r else (None, None)
        _uhr_tabelle(c, uhr)
        if uhr:
            self._meta_schreiben(c, stempel.UHR_META, stempel.satz_text(uhr, kennung if lief and kennung else stempel.neue_kennung()))
        elif lief:
            self._meta_schreiben(c, stempel.UHR_META, stempel.satz_text(None, kennung) if kennung else None)

    def leeren(self) -> None:
        """Tage, Urlaubsjahre, Abschnitte, Konten, Einstellungen und die Uhr in einer Transaktion löschen, ohne Protokoll (nur für die Demo)."""
        with self._c() as c:
            for tabelle in LEEREN_TABELLEN:
                c.execute(f"DELETE FROM {tabelle}")
            _uhr_tabelle(c, None)
        self._geaendert()

    # Einstellungen (Zahl in Minuten usw.)
    def meta_lesen(self, k: str, standard=None):
        """Einstellung (Text) unter dem Schlüssel „k“; fehlt sie, kommt „standard“ zurück."""
        def laden():
            """Liest den Wert aus der Datei (None, wenn es ihn nicht gibt)."""
            with self._c() as c:
                r = c.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
            return r["v"] if r else None
        if k.startswith(EINTRAEGE_VORSILBE):              # Einträge je Tag: alle mit einer Abfrage statt einer Verbindung je Tag (Export aller Tage)
            v = self._meta_vorsilbe(EINTRAEGE_VORSILBE).get(k)
        else:
            v = self._merken(("meta", k), laden)
        return standard if v is None else v

    def pruefen(self) -> None:
        """Liest direkt aus der Datei (ohne Zwischenspeicher): wirft einen sqlite3-Fehler, wenn die Datenbank nicht lesbar ist."""
        with self._c() as c:
            c.execute("SELECT COUNT(*) FROM meta").fetchone()

    def meta_setzen(self, k: str, v):
        """Einstellung speichern; nur die Schlüssel, die mit anderen Geräten synchronisiert werden, kommen ins Änderungsprotokoll."""
        with self._c() as c:
            self._meta_schreiben(c, k, str(v))
        self._geaendert(KEIN_TAG)                           # Startstände und Regeln lesen die Auswertungen bei jeder Abfrage neu

    def _meta_schreiben(self, c, k: str, v) -> None:
        """Einstellung in der Transaktion „c“ schreiben (Text) oder löschen (None). Synchronisierte Schlüssel kommen ins Protokoll, gelöschte mit Löschmarke."""
        vorhanden = c.execute("SELECT 1 FROM meta WHERE k=?", (k,)).fetchone() is not None
        if v is None:
            c.execute("DELETE FROM meta WHERE k=?", (k,))
        else:
            c.execute("INSERT OR REPLACE INTO meta (k,v) VALUES (?,?)", (k, v))
        if SYNC_META.fullmatch(k):
            self._stempeln(c, "meta", k, vorhanden, geloescht=v is None)

    def meta_mit(self, vorsilbe: str) -> dict:
        """Alle Einstellungen, deren Schlüssel mit „vorsilbe“ beginnt: {Schlüssel: Text} (eine Kopie)."""
        return dict(self._meta_vorsilbe(vorsilbe))

    def _meta_vorsilbe(self, vorsilbe: str) -> dict:
        """Wie meta_mit, aber der gemerkte Wert selbst (nur lesen), bis zum nächsten Schreibzugriff."""
        def laden():
            """Liest alle Einstellungen und behält die mit der Vorsilbe (in Python, damit _ und % keine Platzhalter sind)."""
            with self._c() as c:
                return {r["k"]: r["v"] for r in c.execute("SELECT k, v FROM meta") if r["k"].startswith(vorsilbe)}
        return self._merken(("meta_mit", vorsilbe), laden)

    def meta_loeschen(self, k: str) -> None:
        """Einstellung löschen; bei synchronisierten Schlüsseln bleibt eine Löschmarke im Protokoll, damit die Löschung auf alle Geräte wandert."""
        with self._c() as c:
            self._meta_schreiben(c, k, None)
        self._geaendert(KEIN_TAG)

    def befunde_ignoriert(self) -> set:
        """Schlüssel der ignorierten Befunde von „Daten prüfen“ (nur Merker mit dem Wert ERLEDIGT zählen)."""
        return {k[len(PRUEFEN_IGNORIERT_VORSILBE):] for k, v in self.meta_mit(PRUEFEN_IGNORIERT_VORSILBE).items() if v == ERLEDIGT}

    def befund_ignorieren(self, schluessel: str, an: bool) -> None:
        """Befund von „Daten prüfen“ ignorieren (an True: Merker setzen) oder wieder anzeigen (Merker löschen; die Löschmarke wandert im Sync mit).
        Den Schlüssel prüft der Aufrufer (eintraege_pruefen.ignorieren nimmt nur Schlüssel heutiger bzw. gemerkter Befunde)."""
        if an:
            self.meta_setzen(PRUEFEN_IGNORIERT_VORSILBE + schluessel, ERLEDIGT)
        else:
            self.meta_loeschen(PRUEFEN_IGNORIERT_VORSILBE + schluessel)

    # Kopf des Monatsnachweises, Jahreswechsel-Helfer und Einrichtung (funktionen.md 3, 4, 6)
    def nachweis_kopf(self) -> dict:
        """Kopf und Unterschrift des Monatsnachweises (NACHWEIS_FELDER), "" = leer. Beim Lesen erneut bereinigt und auf NACHWEIS_MAX
        Zeichen gekürzt, weil die Werte aus älteren Ständen in die Datei gekommen sein können."""
        return {f: notiz_bereinigen(self.meta_lesen(NACHWEIS_VORSILBE + f, ""))[:NACHWEIS_MAX] for f in NACHWEIS_FELDER}

    def nachweis_kopf_setzen(self, werte) -> dict:
        """Kopf des Monatsnachweises setzen. Eingabe: Wörterbuch mit einem Teil von NACHWEIS_FELDER (Text; datum nur "", "heute", "letzter", zweite nur "", "1"; fehlende Felder
        bleiben, wie sie sind). Steuerzeichen werden zu Leerzeichen, Rand-Leerzeichen fallen weg (notiz_bereinigen). Nur geänderte Felder werden
        geschrieben (sonst entstünden unnötige Konflikte beim Synchronisieren), alle in einer Transaktion. Rückgabe: der ganze Kopf wie nachweis_kopf.
        Fehler: KonfigFehler bei unbekanntem Feld, anderem Typ als Text, mehr als NACHWEIS_MAX Zeichen oder unbekannter Wahl; dann ist nichts geschrieben."""
        neu = {NACHWEIS_VORSILBE + f: v for f, v in _nachweis_pruefen(werte).items()}
        geaendert = {k: v for k, v in neu.items() if self.meta_lesen(k, "") != v}
        if geaendert:
            with self._c() as c:
                for k, v in geaendert.items():
                    self._meta_schreiben(c, k, v)
            self._geaendert(KEIN_TAG)
        return self.nachweis_kopf()

    def jahreswechsel_erledigt(self, jahr: int) -> set:
        """Die Schritte des Jahreswechsels (JAHRESWECHSEL_SCHRITTE), die für das Vorjahr „jahr“ abgehakt sind. Nur der Wert "1" zählt."""
        vorsilbe = f"{JAHRESWECHSEL_VORSILBE}{jahr}_"
        return {k[len(vorsilbe):] for k, v in self.meta_mit(vorsilbe).items() if v == ERLEDIGT and k[len(vorsilbe):] in JAHRESWECHSEL_SCHRITTE}

    def jahreswechsel_abhaken(self, jahr: int, schritt: str) -> None:
        """Einen Schritt des Jahreswechsels für das Vorjahr „jahr“ als erledigt merken (wandert beim Synchronisieren mit). Schon abgehakt: nichts geschrieben.
        Fehler: KonfigFehler, wenn jahr keine ganze Zahl von 1970 bis 2200 oder schritt kein Wert aus JAHRESWECHSEL_SCHRITTE ist."""
        with self._c() as c:
            geschrieben = self._abhaken_schreiben(c, jahr, schritt)
        if geschrieben:
            self._geaendert(KEIN_TAG)

    def _abhaken_schreiben(self, c, jahr: int, schritt: str) -> bool:
        """Schritt des Jahreswechsels in der Transaktion „c“ abhaken. Rückgabe: True, wenn etwas geschrieben wurde (vorher nicht abgehakt).
        Fehler: KonfigFehler bei ungültigem Jahr oder Schritt (wie jahreswechsel_abhaken)."""
        if not _jahreszahl(jahr) or not isinstance(schritt, str) or schritt not in JAHRESWECHSEL_SCHRITTE:
            raise konfig.KonfigFehler("Jahreswechsel: unbekannter Schritt oder ungültiges Jahr")
        k = f"{JAHRESWECHSEL_VORSILBE}{jahr}_{schritt}"
        r = c.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
        if r is not None and r["v"] == ERLEDIGT:
            return False
        self._meta_schreiben(c, k, ERLEDIGT)
        return True

    def einrichtung_stand(self) -> str:
        """Stand der Einrichtung beim ersten Start auf diesem Gerät: "fertig", "uebersprungen" oder "" (offen; auch bei einem unbekannten Wert)."""
        v = self.meta_lesen(EINRICHTUNG, "")
        return v if v in EINRICHTUNG_STAENDE else ""

    def einrichtung_setzen(self, stand, seit=None, heute: date = None) -> None:
        """Einrichtung als „fertig“ oder „uebersprungen“ merken (nur dieses Gerät), dazu seit „heute“ den Tag heute (ohne Angabe: date.today())
        als EINRICHTUNG_AB, seit „jahresbeginn“ oder ohne Antwort (None, etwa beim Überspringen) keinen. KonfigFehler bei jedem anderen Wert;
        dann ist nichts geschrieben."""
        if not isinstance(stand, str) or stand not in EINRICHTUNG_STAENDE:
            raise konfig.KonfigFehler("Einrichtung: fertig oder übersprungen")
        if seit is not None and (not isinstance(seit, str) or seit not in EINRICHTUNG_SEIT):
            raise konfig.KonfigFehler("Einrichtung: seit heute oder seit Jahresbeginn")
        self.meta_setzen(EINRICHTUNG, stand)
        if seit == EINRICHTUNG_SEIT[0]:
            self.meta_setzen(EINRICHTUNG_AB, (heute or date.today()).isoformat())
        else:
            self.meta_loeschen(EINRICHTUNG_AB)

    def einrichtung_ab(self):
        """Tag der Einrichtung „ab heute“ (date) oder None: ohne Merker, seit Jahresbeginn oder bei unlesbarem Wert."""
        try:
            return date.fromisoformat(self.meta_lesen(EINRICHTUNG_AB, ""))
        except ValueError:
            return None

    # Startwerte „Erfassung gültig ab“ (R6)
    def startwerte_lesen(self):
        """Die gespeicherten Startwerte (konfig.Startwerte) oder None: ohne Schlüssel und bei unlesbarem Text (dann rechnet alles wie ohne)."""
        def laden():
            """Liest und prüft den Text des Meta-Schlüssels."""
            text = self.meta_lesen(konfig.STARTWERTE)
            try:
                return None if text is None else konfig.startwerte_lesen(text)
            except konfig.KonfigFehler:
                return None
        return self._merken(konfig.STARTWERTE, laden)

    def startwerte_jahr(self, jahr: int):
        """Die Startwerte, wenn sie im Jahr gelten (nur im Kalenderjahr von „ab“), sonst None. Für Jahressummen: Urlaub, Krank, HO, Büro usw."""
        sw = self.startwerte_lesen()
        return sw if sw and sw.gilt_im_jahr(jahr) else None

    def startwerte_setzen(self, werte, heute: date = None, uebertrag: tuple = None, konten: dict = None, sichern: bool = True) -> None:
        """Startwerte setzen oder ändern (werte: die neun Felder wie konfig.startwerte_pruefen) oder löschen (werte None).
        heute: bei einer Eingabe der Person das heutige Datum; dann zusätzlich: ab nicht nach heute, Urlaub + Gleittage + Krank + Kind krank höchstens
        die Werktage vor ab (regeln.ist_werktag mit den eigenen freien Tagen), Gleittage und Kind krank höchstens die Grenze des Jahres. Ohne heute
        (Synchronisieren, Rechnung) nur die Prüfung von konfig. uebertrag: (Jahr, Tage), als Übertrag von Hand festschreiben. konten: {gleitzeit_start_min,
        freizeit_start_min} in ganzen Minuten, z. B. beim Löschen der Stand der Konten ohne ab. Die Werte der Konten rechnet der Aufrufer (woche), db rechnet nicht.
        Vorher eine Kopie vor-startwerte-<Zeit>.db im Ordner „sicherung“ (sichern, die letzten KOPIEN_BEHALTEN bleiben), dann alles in einer Transaktion. Fehler: KonfigFehler, nichts geschrieben."""
        sw = None if werte is None else konfig.startwerte_pruefen(werte)
        if sw and heute is not None:
            self._startwerte_plausibel(sw, heute)
        konten = _konten_pruefen(konten or {})
        if uebertrag is not None and not (_jahreszahl(uebertrag[0]) and zahl_gueltig(uebertrag[1], -URLAUB_MAX, URLAUB_MAX)):
            raise konfig.KonfigFehler("Übertrag: Jahr und Tage")
        if sichern:
            self._kopie("vor-startwerte")
        with self._c() as c:
            self._meta_schreiben(c, konfig.STARTWERTE, sw.text() if sw else None)
            for k, v in konten.items():
                self._meta_schreiben(c, k, str(v))
            if uebertrag is not None:
                self._uebertrag_schreiben(c, *uebertrag)
        self._geaendert()                                   # ALLES: „ab“ ändert, was in jeder gemerkten Summe zählt

    def _startwerte_plausibel(self, sw, heute: date) -> None:
        """Prüfung einer Eingabe gegen heute und die Regeln des Jahres von „ab“ (siehe startwerte_setzen). KonfigFehler mit der Grenze im Text."""
        if sw.ab > heute:
            raise konfig.KonfigFehler(konfig.STARTWERTE_ZUKUNFT)
        j = sw.ab.year
        eigene = self.eigene_frei_tage(j)
        werktage = sum(ist_werktag(date.fromordinal(n), eigene) for n in range(date(j, 1, 1).toordinal(), sw.ab.toordinal()))
        if sw.urlaub + sw.gleittage + sw.krank + sw.kind_krank > werktage:
            raise konfig.KonfigFehler(f"Urlaub, Gleittage, Kranktage und Kind krank zusammen höchstens {werktage} Tage (Werktage vor dem {sw.ab:%d.%m.%Y})")
        if sw.gleittage > gleittage_max(j):
            raise konfig.KonfigFehler(f"Gleittage: höchstens {gleittage_max(j)} im Jahr {j}")
        grenze = kind_krank_max(j)
        if sw.kind_krank > grenze:
            raise konfig.KonfigFehler(f"Kind krank: höchstens {grenze} Tage im Jahr {j}")

    def startkonto(self, feld: str) -> int:
        """Startstand eines Kontos („gleitzeit“ oder „freizeit“, KeyError sonst) in Minuten: mit Startwerten deren Wert, sonst der Meta-Schlüssel (fehlt: 0)."""
        im_json, schluessel = KONTEN[feld]
        sw = self.startwerte_lesen()
        return getattr(sw, im_json) if sw else int(self.meta_lesen(schluessel, 0))

    def startkonto_setzen(self, feld: str, wert: int) -> None:
        """Startstand eines Kontos setzen (für woche.stand_setzen): mit Startwerten im JSON (Grenze ±999:59, KonfigFehler), sonst im Meta-Schlüssel."""
        im_json, schluessel = KONTEN[feld]
        sw = self.startwerte_lesen()
        if sw:
            self.startwerte_setzen({**sw.werte(), im_json: wert}, sichern=False)
        else:
            self.meta_setzen(schluessel, wert)

    def ist_neu(self) -> bool:
        """Wirklich neue Datenbank: keine Tage, keine Abschnitte, keine gespeicherten Regeln und nichts im Änderungsprotokoll (auch keine Löschmarke)."""
        with self._c() as c:
            return not any(c.execute(sql).fetchone() for sql in ("SELECT 1 FROM tag LIMIT 1", "SELECT 1 FROM abschnitt LIMIT 1",
                                                                 "SELECT 1 FROM meta WHERE k='konfig'", "SELECT 1 FROM stand LIMIT 1"))


class Vormerkung(list):
    """Vorgemerkte Tage (Sammel-Import, Planen, Prüfung vor dem Papierkorb, routen_zeiten.tag_speichern) in der Form von Db.tage_setzen. Merkt dazu je Jahr {Datum: Art}
    der vorgemerkten Tage, damit die Prüfung je Tag nicht die ganze Liste durchläuft (der Sammel-Import wuchs sonst quadratisch, Funde 08.12.2026)."""

    def __init__(self):
        """Leere Vormerkung."""
        super().__init__()
        self.arten = {}

    def append(self, x: tuple) -> None:
        """Merkt den Tag x (Datum an Stelle 0, Art an Stelle 3); ein späterer Eintrag für dasselbe Datum ersetzt die Art."""
        super().append(x)
        self.arten.setdefault(x[0].year, {})[x[0]] = x[3]


class InzwischenGeaendert(ValueError):
    """Rückgängig oder Ändern geht nicht: Ein betroffener Tag, die Stempeluhr oder ein Abschnitt wurde inzwischen geändert (z. B. durch das Synchronisieren)."""


def _tag_zeile(c, iso: str):
    """Alle Spalten (TAG_FELDER) eines Tages in der Transaktion „c“ als Wörterbuch, None ohne Eintrag (direkt aus der Datei, ohne Zwischenspeicher)."""
    r = c.execute(f"SELECT {','.join(TAG_FELDER)} FROM tag WHERE datum=?", (iso,)).fetchone()
    return dict(r) if r else None


def _konten_pruefen(konten: dict) -> dict:
    """Startstände für startwerte_setzen: nur gleitzeit_start_min und freizeit_start_min, ganze Minuten. KonfigFehler sonst."""
    erlaubt = {schluessel for _, schluessel in KONTEN.values()}
    if not set(konten) <= erlaubt or any(isinstance(v, bool) or not isinstance(v, int) for v in konten.values()):
        raise konfig.KonfigFehler("Startstand der Konten: ganze Minuten")
    return konten


PROBE_DATEI = "probe.db"
PROBE_ABWEICHUNG = "Nach dem Einspielen fehlen Tage der Sicherung"


def _tage_zahl(pfad: str) -> int:
    """Zahl der Tage (Zeilen in tag) in der Datenbank pfad, einer geprüften Kopie. Nur tag: Jede Sicherung hat sie (pruefe_sicherung), und das Einspielen
    ändert sie nie; andere Tabellen fehlen in alten Sicherungen oder füllt die Umstellung bzw. leert das Einspielen (stempel, konflikt, papierkorb)."""
    con = sqlite3.connect(pfad)
    try:
        con.execute("PRAGMA trusted_schema=OFF")
        return con.execute("SELECT COUNT(*) FROM tag").fetchone()[0]
    finally:
        con.close()


def wiederherstell_probe(sicherung: str) -> None:
    """Spielt die Sicherungsdatei „sicherung“ wie „Wiederherstellen“ in eine Wegwerf-Datenbank im Temp-Ordner ein (pruefe_sicherung und Db._einspielen: integrity_check,
    _pruefe_aufbau, Umstellung) und vergleicht danach die Zahl der Tage mit der Sicherung. Die echte Datenbank und der Ordner der Sicherung
    bleiben unberührt; die Wegwerf-Dateien sind danach gelöscht. Fehler: konfig.Meldung (beschädigt, fremd, PROBE_ABWEICHUNG) oder OSError/sqlite3.Error."""
    with tempfile.TemporaryDirectory(dir=wegwerf_ordner(), ignore_cleanup_errors=True) as t:
        quelle = os.path.join(t, "quelle.db")
        _wegwerf_kopie(sicherung, quelle)                   # gezählt wird diese Kopie: die Sicherung selbst öffnet die Probe nie
        pruefe_sicherung(quelle)                             # Weg von Db.wiederherstellen, ohne dessen zweite Kopie
        tage = _tage_zahl(quelle)                           # vor dem Einspielen: das stellt „quelle“ selbst um
        wegwerf = Db(os.path.join(t, PROBE_DATEI))
        wegwerf._einspielen(quelle, t, probe=True)          # der Stand davor landet im Temp-Ordner, nie im Ordner „sicherung“
        if tage != _tage_zahl(wegwerf.pfad):
            raise konfig.Meldung(PROBE_ABWEICHUNG)


class _Ctx:
    """Kontext für eine Datenbankverbindung: hält das Schloss, speichert oder rollt zurück und schließt die Verbindung."""
    def __init__(self, con, lock, in_aufnahme: bool = False):
        """Merkt sich Verbindung und Schloss. in_aufnahme: Die Verbindung gehört Db.aufnahme, hier wird sie weder gespeichert noch geschlossen."""
        self.con, self.lock, self.in_aufnahme = con, lock, in_aufnahme

    def __enter__(self):
        """Nimmt das Schloss und gibt die Verbindung heraus."""
        self.lock.acquire()
        return self.con

    def __exit__(self, typ, wert, tb):
        """Speichert (kein Fehler) oder rollt zurück, schließt die Verbindung und gibt das Schloss frei. Fehler werden nicht verschluckt."""
        if self.in_aufnahme:
            self.lock.release()
            return False
        try:
            if typ is None:
                self.con.commit()
            else:
                self.con.rollback()
        finally:
            self.con.close()
            self.lock.release()
        return False
