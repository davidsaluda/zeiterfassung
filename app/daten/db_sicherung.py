# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Sicherung und Wiederherstellen: Kopien der Datenbank, Einspielen einer geprüften Sicherung, Nachtsicherung und Verdichten (SicherungTeil),
dazu der Stand der Nachtsicherungen und Wiederherstell-Proben."""
import contextlib
import copy
import errno
import os
import re
import sqlite3
import tempfile
from datetime import datetime

from daten import konfig, protokoll, stempel
from daten.sicherung import nur_besitzer, wegwerf_ordner
from daten.db_schema import ZAEHLER_AB, SICHERUNG_ORDNER_RECHTE, _satz_vergessen, _uhr_tabelle
from daten.db_pruefung import ERLAUBTE_TABELLEN, SICHERUNG_FREMD, _wegwerf_kopie, _heutige_spalten, pruefe_sicherung


KOPIEN_BEHALTEN = 5                                        # so viele Kopien je Art (vor Wiederherstellen, Startwerten, Sync) bleiben im Ordner „sicherung“
VOR_WIEDERHERSTELLUNG = "vor-wiederherstellung-"
SQLITE_VOLL = "disk is full"                               # Teil der SQLite-Meldung „database or disk is full“


class SicherungTeil:
    """Sicherung und Wiederherstellen (Teil von Db; nutzt self.lock, self._c, self.pfad, self._schema, self.saetze, self._geaendert)."""

    def _kopieren(self, von: str, nach: str) -> None:
        """Konsistente Kopie der Datenbank „von“ nach „nach“ mit dem SQLite-Backup; „nach“ ist unter POSIX nur für den Besitzer (nur_besitzer).
        Fehler: OSError mit ENOSPC bei vollem Speicher."""
        with self.lock:
            with contextlib.closing(sqlite3.connect(von)) as a, contextlib.closing(sqlite3.connect(nach)) as b:   # scheitert das zweite Öffnen, schließt das erste trotzdem
                nur_besitzer(nach)                             # vor dem Kopieren: SQLite legt die Datei mit der umask an (Server-App: 0644)
                try:
                    a.backup(b)
                except sqlite3.OperationalError as e:
                    if SQLITE_VOLL in str(e):              # sqlite3 meldet vollen Speicher nicht als OSError: so greift die klare Meldung „kein Speicherplatz“
                        raise OSError(errno.ENOSPC, str(e)) from e
                    raise

    def _kopie(self, vorsilbe: str) -> str:
        """Kopie der Datenbank als <vorsilbe>-<Zeit>.db im Ordner „sicherung“ neben der Datei (nie eine vorhandene überschrieben); von dieser Art bleiben
        die letzten KOPIEN_BEHALTEN (alte_kopien_loeschen). Gibt den Pfad zurück."""
        ordner = os.path.join(os.path.dirname(os.path.abspath(self.pfad)), "sicherung")
        os.makedirs(ordner, mode=SICHERUNG_ORDNER_RECHTE, exist_ok=True)
        ziel = _neue_datei(ordner, f"{vorsilbe}-{datetime.now():%Y-%m-%d_%H%M%S}")
        self._kopieren(self.pfad, ziel)
        alte_kopien_loeschen(ordner, f"{vorsilbe}-", ziel)
        return ziel

    def sicherung_bytes(self) -> bytes:
        """Konsistente Kopie der Datenbank (für den Download). Räumt vorher den Papierkorb auf (papierkorb_aufraeumen)."""
        self.papierkorb_aufraeumen()
        with tempfile.TemporaryDirectory(dir=wegwerf_ordner()) as t:
            ziel = os.path.join(t, "k.db")
            self._kopieren(self.pfad, ziel)
            with open(ziel, "rb") as f:
                return f.read()

    def wiederherstellen(self, quelle: str, ordner: str, neuester_stand: bool = False) -> dict:
        """Den ganzen Datenbestand durch die Sicherung „quelle“ ersetzen. Vorher wird die Sicherung geprüft und der aktuelle Stand gesichert
        (Datei vor-wiederherstellung-…db im Sicherungsordner, die letzten KOPIEN_BEHALTEN bleiben). neuester_stand: Jeder Eintrag (auch einer, den es
        nur vorher gab, als gelöscht) bekommt eine neue eigene Fassung über allem Bekannten, damit das Synchronisieren ihn an die anderen Geräte gibt,
        statt ihren älteren Stand zurückzuholen. Nicht für Werkseinstellungen: sonst gingen Löschmarken für alles hinaus.
        Rückgabe {"tage", "davor", "uhr_beendet"}: Beginn einer Uhr, die vor dem Ersetzen lief (ISO, sonst ""; _laufende_uhr)."""
        with tempfile.TemporaryDirectory(dir=wegwerf_ordner()) as t:              # geprüft und eingespielt wird dieselbe Kopie: die Quelle kann sich dazwischen nicht ändern
            kopie = os.path.join(t, "pruefung.db")
            _wegwerf_kopie(quelle, kopie)
            pruefe_sicherung(kopie)
            return self._einspielen(kopie, ordner, neuester_stand)

    @staticmethod
    def sicherung_pruefen(quelle: str) -> None:
        """Prüft die Sicherung „quelle“ wie wiederherstellen (Wegwerf-Kopie, pruefe_sicherung), ersetzt aber nichts: Die Oberfläche fragt erst danach
        „Alles ersetzen?“. Fehler: konfig.Meldung bei einer fremden, beschädigten oder zu großen Datei."""
        with tempfile.TemporaryDirectory(dir=wegwerf_ordner()) as t:
            kopie = os.path.join(t, "pruefung.db")
            _wegwerf_kopie(quelle, kopie)
            pruefe_sicherung(kopie)

    def _einspielen(self, quelle: str, ordner: str, neuester_stand: bool = False, probe: bool = False) -> dict:
        """Die geprüfte Datei „quelle“ als Datenbestand übernehmen (siehe wiederherstellen); der Stand davor kommt nach „ordner“.
        Umgestellt und neu gestempelt wird „quelle“ selbst (eine Wegwerf-Kopie), erst dann ersetzt eine einzige Kopie den Bestand: Endet der Prozess
        mittendrin, ist der Bestand ganz der alte oder ganz der neue. Ein eingespielter Stand ohne neue Fassungen verlöre beim nächsten Sync.
        probe: Einspielen in die Wegwerf-Datenbank der Wiederherstell-Probe; dann schreibt es nichts ins Log (das meldet der Aufrufer)."""
        os.makedirs(ordner, mode=SICHERUNG_ORDNER_RECHTE, exist_ok=True)
        with self.lock:
            zaehler, soll = self._hoechster_zaehler(), _heutige_spalten()
            vorher = self._fassungen() if neuester_stand else None
            uhr = self._laufende_uhr()
            neu = copy.copy(self)                            # dasselbe Gerät mit derselben Uhr, aber auf der Datei „quelle“
            neu.pfad, neu._cache = quelle, {}
            try:
                n = neu._eingespielt_umstellen(zaehler, soll)
                if vorher is not None:
                    neu._neu_stempeln(vorher)
            except Exception as e:                           # Umstellung gescheitert (z. B. Spaltenname mit gekipptem Bit): der Bestand ist noch unberührt
                if not probe:                                # sonst klänge die Probe wie ein abgelehntes echtes Wiederherstellen
                    print(f"Wiederherstellen abgelehnt: {protokoll.fehler_text(e)}", flush=True)
                raise konfig.Meldung(SICHERUNG_FREMD)
            davor = _neue_datei(ordner, f"{VOR_WIEDERHERSTELLUNG}{datetime.now():%Y-%m-%d_%H%M%S}")
            self._kopieren(self.pfad, davor)
            self._kopieren(quelle, self.pfad)
            self._rueckgaengig = None                        # sonst schriebe ein offenes Rückgängig alte Tage in den eingespielten Bestand (Fund F20)
            self._geaendert()
        alte_kopien_loeschen(ordner, VOR_WIEDERHERSTELLUNG, davor)
        return {"tage": n, "davor": os.path.basename(davor), "uhr_beendet": uhr}

    def _laufende_uhr(self) -> str:
        """Beginn der laufenden Uhr vor dem Ersetzen (ISO, ohne Sekunden) oder "": Das Ersetzen beendet sie ohne zu buchen, die Antwort nennt sie,
        damit die Person die Zeit nachträgt. Ein unlesbarer Bestand darf das Wiederherstellen nicht verhindern (wie _fassungen)."""
        try:
            uhr = self.stempel_lesen()
        except (sqlite3.DatabaseError, ValueError, TypeError):
            return ""
        return uhr["start"].isoformat(timespec="seconds") if uhr else ""

    def _spalten(self) -> set:
        """{(Tabelle, Spalte)} aller Tabellen aus SCHEMA in der Datenbank."""
        with self._c() as c:
            return {(t, r[0]) for t in sorted(ERLAUBTE_TABELLEN - {"sqlite_sequence"}) for r in c.execute("SELECT name FROM pragma_table_info(?)", (t,))}

    def _eingespielt_umstellen(self, zaehler: int, soll: set) -> int:
        """Die eben eingespielte Datei auf den heutigen Stand bringen, Zähler weiterführen, Stempeluhr, Konflikte und Papierkorb leeren. Rückgabe: Zahl der Tage.
        ValueError, wenn danach eine Spalte des Stands davor („soll“) fehlt (z. B. ein Spaltenname mit gekipptem Bit, den keine Umstellung ergänzt)."""
        self._schema(sichern=False)                          # die eingespielte Datei ist selbst die Sicherung
        fehlt = soll - self._spalten()
        if fehlt:
            raise ValueError(f"Spalten fehlen: {sorted(fehlt)}")
        with self._c() as c:
            self._meta_schreiben(c, ZAEHLER_AB, str(max(zaehler, self._zaehler_ab(c))))
            _uhr_tabelle(c, None)                            # eine laufende Uhr aus einer alten Sicherung wäre sinnlos
            for k in (stempel.UHR_META, stempel.PAUSE_META, stempel.VERWORFEN_META):   # Uhr, Pause-Merker und alte Funde samt Sync-Satz;
                _satz_vergessen(c, k)                                                # mit neuester_stand geht die Löschmarke hinaus (_neu_stempeln)
            c.execute("DELETE FROM konflikt")                # offene Konflikte gehören zum alten Stand; der nächste Sync findet sie neu
            c.execute("DELETE FROM papierkorb")              # der Papierkorb gehört zu diesem Gerät (papierkorb.py), nie aus einer Datei
            return c.execute("SELECT COUNT(*) FROM tag").fetchone()[0]

    # Sicherung
    def papierkorb_aufraeumen(self) -> None:
        """Löscht abgelaufene Papierkorb-Einträge (papierkorb.aufraeumen): vor jeder Sicherung, damit die Hilfe stimmt (höchstens 30 Tage,
        so lange auch in Sicherungen), und einmal am Tag aus der Automatik (server._lokale_automatik). Keine Rückgabe."""
        from daten import papierkorb                         # erst hier: papierkorb importiert db
        papierkorb.aufraeumen(self)

    def sicherung(self, ordner: str, behalten: int = 7):
        """Tagessicherung zeiterfassung-JJJJ-MM-TT.db im Ordner anlegen und ältere löschen, sodass nur die jüngsten „behalten“ übrig bleiben. Räumt vorher den
        Papierkorb auf (papierkorb_aufraeumen) und verdichtet danach die Datei (verdichten). Kopiert erst nach „<name>.teil“ und benennt danach um.
        Gibt den Pfad zurück."""
        self.papierkorb_aufraeumen()
        os.makedirs(ordner, mode=SICHERUNG_ORDNER_RECHTE, exist_ok=True)
        ziel = os.path.join(ordner, f"zeiterfassung-{datetime.now():%Y-%m-%d}.db")
        teil = ziel + SICHERUNG_TEIL                         # erst vollständig, dann umbenannt: Endet der Prozess beim Kopieren, fehlt die Sicherung von heute und wird nachgeholt
        for rest in (teil, teil + "-journal"):               # Reste eines abgebrochenen Versuchs
            with contextlib.suppress(FileNotFoundError):
                os.remove(rest)
        self._kopieren(self.pfad, teil)
        os.replace(teil, ziel)
        for f in nachtsicherungen(ordner)[:-behalten]:
            os.remove(os.path.join(ordner, f))
        self.verdichten()                                    # erst nach der gelungenen Kopie: scheitert sie, bleibt die Datei, wie sie war
        return ziel

    def verdichten(self) -> bool:
        """VACUUM, wenn mehr als VERDICHTEN_AB_SEITEN Seiten frei sind (gelöschte Tage, aufgeräumter Papierkorb): Die Datei schrumpft wieder.
        Hält das Schloss, damit kein Schreibzugriff dieser App dazwischenkommt; ein fremder Schreibzugriff (Sperre der Datei) lässt es nach
        VERDICHTEN_WARTEN_S ausfallen. Fehler fängt es ab und nennt nur ihre Art: Die Sicherung davor gilt trotzdem.
        Rückgabe: True, wenn verdichtet."""
        with self.lock:
            try:
                con = sqlite3.connect(self.pfad, timeout=VERDICHTEN_WARTEN_S)
                try:
                    if con.execute("PRAGMA freelist_count").fetchone()[0] <= VERDICHTEN_AB_SEITEN:
                        return False
                    con.execute("VACUUM")
                    return True
                finally:
                    con.close()
            except (sqlite3.Error, OSError) as e:
                protokoll.fehler("Verdichten ausgelassen", e)
                return False


def alte_kopien_loeschen(ordner: str, vorsilbe: str, neu: str, behalten: int = KOPIEN_BEHALTEN) -> None:
    """Von den Kopien <vorsilbe>…db im Ordner bleiben die jüngsten „behalten“ (mit „neu“, der eben angelegten), ältere werden gelöscht.
    Sortiert nach Alter, nicht nach Namen: Stand die Uhr einmal in der Zukunft, bliebe sonst die neue nie. „neu“ wird nie gelöscht."""
    alter = {}
    for f in os.listdir(ordner):
        p = os.path.join(ordner, f)
        if f.startswith(vorsilbe) and f.endswith(".db") and os.path.abspath(p) != os.path.abspath(neu):
            with contextlib.suppress(FileNotFoundError):   # gleichzeitig gelöscht: nichts mehr aufzuräumen, das Einspielen davor gilt
                alter[p] = os.path.getmtime(p)
    alte = sorted(alter, key=lambda p: (alter[p], p))
    for alt in alte[:max(len(alte) - behalten + 1, 0)]:
        try:
            os.remove(alt)
        except OSError:                                     # gerade offen (Windows) oder schon weg: die neue Kopie gilt trotzdem, nächstes Mal wieder
            pass


def _neue_datei(ordner: str, stamm: str) -> str:
    """Pfad <stamm>.db im Ordner, bei gleichem Namen <stamm>-2.db usw.: nie eine vorhandene Sicherung überschreiben."""
    pfad, nr = os.path.join(ordner, stamm + ".db"), 1
    while os.path.exists(pfad):
        nr += 1
        pfad = os.path.join(ordner, f"{stamm}-{nr}.db")
    return pfad


def sicherung_liste(ordner: str) -> list:
    """Sicherungen im Ordner, neueste zuerst (für die Auswahl beim Wiederherstellen)."""
    try:
        namen = [f for f in os.listdir(ordner) if f.endswith(".db")]
    except OSError:
        return []
    r = []
    for f in namen:
        try:
            st = os.stat(os.path.join(ordner, f))
        except FileNotFoundError:                           # eben gelöscht (Aufräumen der Nachtsicherung oder vor dem Sync): fehlt nur selbst
            continue
        r.append((st.st_mtime_ns, {"name": f, "zeit": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="minutes"), "bytes": st.st_size}))
    return [x for _, x in sorted(r, key=lambda e: e[0], reverse=True)]      # genau nach Alter: „zeit“ ist nur minutengenau, die neueste zuerst


VERDICHTEN_AB_SEITEN = 256                                 # so viele freie Seiten (rund 1 MB) lohnen ein VACUUM nach der Nachtsicherung
VERDICHTEN_WARTEN_S = 1                                    # so lange wartet VACUUM auf eine fremde Sperre, sonst fällt es für diese Nacht aus
SICHERUNG_TEIL = ".teil"                                     # Tagessicherung im Entstehen (NACHTSICHERUNG passt nicht darauf)
NACHTSICHERUNG = re.compile(r"(?:zeiterfassung|homeoffice)-(\d{4}-\d{2}-\d{2})\.db")      # „homeoffice-“: Name der App bis 15.11.2026


def nachtsicherungen(ordner: str) -> list:
    """Die Tagessicherungen im Ordner, älteste zuerst. Andere Dateien dort (von Hand abgelegte Kopien, Stände vor einem Wiederherstellen)
    zählen nicht: Sie dürfen weder die jüngste Sicherung verdecken noch beim Aufräumen gelöscht werden."""
    return sorted((f for f in os.listdir(ordner) if NACHTSICHERUNG.fullmatch(f)), key=lambda f: NACHTSICHERUNG.fullmatch(f)[1])


def sicherung_stand(ordner: str):
    """Name und Zeit der jüngsten Sicherung im Ordner (None, wenn es keine gibt)."""
    try:
        alt = nachtsicherungen(ordner)
    except OSError:
        return None
    for datei in reversed(alt):
        try:
            st = os.stat(os.path.join(ordner, datei))
        except FileNotFoundError:                           # eben gelöscht (Aufräumen): die nächstjüngere gilt
            continue
        return {"datei": datei, "zeit": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="minutes"), "anzahl": len(alt), "bytes": st.st_size}
    return None


_NACHT_VERSUCHE: dict = {}                                   # letzter Versuch je Sicherungsordner; nur im Speicher, weil jeder Start sofort neu versucht (tagessicherung)
_PROBEN: dict = {}                                           # letzte Wiederherstell-Probe je Sicherungsordner; nur im Speicher, jeder Start probt neu


def _ergebnis_merken(speicher: dict, ordner: str, ok: bool) -> None:
    """Merkt in speicher Zeitpunkt (auf die Minute) und Ergebnis für ordner, ohne Fehlerdetails."""
    speicher[os.path.abspath(ordner)] = {"zeit": datetime.now().isoformat(timespec="minutes"), "ok": ok}


def _ergebnis(speicher: dict, ordner: str):
    """Gemerktes Ergebnis für ordner ({"zeit", "ok"}, Kopie) oder None, wenn es in diesem Lauf keines gab."""
    v = speicher.get(os.path.abspath(ordner))
    return dict(v) if v else None


def _fehler_zeit(speicher: dict, ordner: str):
    """Zeitpunkt (ISO, Minuten) des gemerkten Ergebnisses für ordner, wenn es ein Fehler war; sonst None."""
    v = _ergebnis(speicher, ordner)
    return v["zeit"] if v and not v["ok"] else None


def nacht_versuch_merken(ordner: str, ok: bool) -> None:
    """Merkt Zeitpunkt und Ergebnis des letzten Sicherungsversuchs in ordner, ohne Fehlerdetails."""
    _ergebnis_merken(_NACHT_VERSUCHE, ordner, ok)


def nacht_versuch(ordner: str):
    """Letzter gemerkter Sicherungsversuch in ordner ({"zeit", "ok"}, Kopie) oder None, wenn es in diesem Lauf keinen gab."""
    return _ergebnis(_NACHT_VERSUCHE, ordner)


def nacht_fehler(ordner: str):
    """Zeitpunkt (ISO, Minuten) des letzten Sicherungsversuchs in ordner, wenn er gescheitert ist; sonst None."""
    return _fehler_zeit(_NACHT_VERSUCHE, ordner)


def probe_merken(ordner: str, ok: bool) -> None:
    """Merkt Zeitpunkt und Ergebnis der letzten Wiederherstell-Probe einer Sicherung in ordner, ohne Fehlerdetails."""
    _ergebnis_merken(_PROBEN, ordner, ok)


def letzte_probe(ordner: str):
    """Letzte Wiederherstell-Probe in ordner ({"zeit", "ok"}, Kopie) oder None, wenn es in diesem Lauf keine gab."""
    return _ergebnis(_PROBEN, ordner)


def probe_fehler(ordner: str):
    """Zeitpunkt (ISO, Minuten) der letzten Wiederherstell-Probe in ordner, wenn sie gescheitert ist; sonst None."""
    return _fehler_zeit(_PROBEN, ordner)
