# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Satz-Zugriff für das Synchronisieren: alle Einträge mit ihrem Stand lesen und schreiben, Fassungen (Zähler je Gerät), offene Konflikte
(SyncTeil). Die Regeln des Zusammenführens stehen in sync.py."""
import collections
import json
import sqlite3
from datetime import datetime

from daten import stempel
from daten.db_schema import ALT, ZAEHLER_AB, ABSCHNITTE, SYNC_META, TAG_FELDER, ABSCHNITT_FELDER, ABSCHNITT_ORDNUNG, BEFREIT_SPALTE, _uhr_tabelle, _frei_objekte
from daten.db_pruefung import STAND_GERAETE_MAX, _zaehler_ab_gueltig

# Kennung, unter der fassung_kuerzen die Zähler zusammengelegter Geräte führt (keine Gerätekennung: die sind Hex, „sammel“ nicht)
SAMMEL = "sammel"


def _ortszeit(zeit: str) -> str:
    """Ein Zeitpunkt des Protokolls als Ortszeit ohne Zone; einer ohne Zone (fremde Datei, ältere App) bleibt, wie er ist."""
    d = datetime.fromisoformat(zeit)
    return (d.astimezone().replace(tzinfo=None) if d.tzinfo else d).isoformat(timespec="seconds")


class SyncTeil:
    """Satz-Zugriff für das Synchronisieren (Teil von Db; nutzt self.lock, self._c, self.geraet, self.uhr, self._geaendert)."""

    def _stempeln(self, c, art: str, schluessel: str, vorhanden: bool, geloescht: bool = False) -> None:
        """Änderung im Protokoll vermerken (in derselben Transaktion wie die Änderung). vorhanden: Den Eintrag gab es vorher schon."""
        r = c.execute("SELECT fassung FROM stand WHERE art=? AND schluessel=?", (art, schluessel)).fetchone()
        if r is None and geloescht and not vorhanden:
            return                                         # nichts da und nie etwas da gewesen: keine Löschmarke nötig
        fassung = self.fassung_weiter(json.loads(r["fassung"]) if r else ({ALT: 1} if vorhanden else {}), c)
        c.execute("INSERT OR REPLACE INTO stand (art,schluessel,zeit,geraet,fassung,geloescht) VALUES (?,?,?,?,?,?)",
                  (art, schluessel, self.uhr().isoformat(timespec="seconds"), self.geraet, json.dumps(fassung, sort_keys=True), int(geloescht)))

    def _zaehler_ab(self, c) -> int:
        """Untergrenze für den eigenen Zähler (Verbindung c): der höchste Zähler vor dem letzten Wiederherstellen, sonst 0."""
        r = c.execute("SELECT v FROM meta WHERE k=?", (ZAEHLER_AB,)).fetchone()
        return int(r[0]) if r and _zaehler_ab_gueltig(str(r[0])) else 0

    def fassung_weiter(self, fassung: dict, c=None) -> dict:
        """Die Fassung einer neuen Änderung auf diesem Gerät: der eigene Zähler eins über dem bisherigen und über der Untergrenze.
        Nach dem Einspielen einer älteren Sicherung kennen die anderen Geräte höhere Zähler dieses Geräts; ohne Untergrenze hielten sie
        eine neue Eingabe für alt und sie ginge beim Synchronisieren still verloren. c: offene Verbindung (sonst eine eigene)."""
        if c is None:
            with self._c() as c:
                return self.fassung_weiter(fassung, c)
        return fassung_kuerzen({**fassung, self.geraet: max(fassung.get(self.geraet, 0), self._zaehler_ab(c)) + 1}, self.geraet, self.lebende)

    def _hoechster_zaehler(self) -> int:
        """Höchster Zähler dieses Geräts im Protokoll und in der Untergrenze (vor dem Ersetzen des Datenbestands)."""
        try:
            with self._c() as c:
                eigene = [json.loads(r[0]).get(self.geraet, 0) for r in c.execute("SELECT fassung FROM stand")]
                return max([self._zaehler_ab(c), *eigene])
        except (sqlite3.DatabaseError, ValueError, AttributeError):    # ein kaputter Stand darf das Wiederherstellen nicht verhindern
            return 0

    def _fassungen(self) -> dict:
        """{(art, schluessel): Fassung} des Bestands vor dem Ersetzen samt der fremden Fassungen offener Konflikte (sonst kehrt der Konflikt
        nach dem Ersetzen zurück); leer, wenn er unlesbar ist (das darf das Wiederherstellen nicht verhindern)."""
        try:
            fassungen = {k: s["fassung"] for k, s in self.saetze().items()}
            for k, fremd in self.konflikte().items():
                fassungen[k] = vereinen(fassungen.get(k, {}), fremd["fassung"])
            return fassungen
        except (sqlite3.DatabaseError, ValueError, AttributeError, KeyError, TypeError):
            return {}

    def _neu_stempeln(self, vorher: dict) -> None:
        """Alle Einträge des eingespielten Bestands und alle aus „vorher“ ({(art, schluessel): Fassung}) mit einer neuen eigenen Fassung
        über beidem vermerken; was nur vorher da war, als gelöscht."""
        jetzt, zeit = self.saetze(), self.uhr().isoformat(timespec="seconds")
        with self._c() as c:
            for (art, schluessel) in set(vorher) | set(jetzt):
                s = jetzt.get((art, schluessel))
                fassung = self.fassung_weiter(vereinen(vorher.get((art, schluessel), {}), s["fassung"] if s else {}), c)
                c.execute("INSERT OR REPLACE INTO stand (art,schluessel,zeit,geraet,fassung,geloescht) VALUES (?,?,?,?,?,?)",
                          (art, schluessel, zeit, self.geraet, json.dumps(fassung, sort_keys=True), int(s is None or s["geloescht"])))

    # Sync: alle Einträge mit ihrem Stand lesen und schreiben (die Regeln des Zusammenführens stehen in sync.py)
    def satz_zeit(self, art: str, schluessel: str):
        """Zeit der letzten Änderung des Satzes (art, schluessel) im Protokoll als datetime, None ohne Vermerk oder Zeit."""
        with self._c() as c:
            r = c.execute("SELECT zeit FROM stand WHERE art=? AND schluessel=?", (art, schluessel)).fetchone()
        return datetime.fromisoformat(r["zeit"]) if r and r["zeit"] else None

    def stand_zeiten(self) -> list:
        """Die Zeiten aller Änderungen im Protokoll in Ortszeit ohne Zone („JJJJ-MM-TTThh:mm:ss“ wie „erstellt“ im Kopf einer Sync-Datei), aufsteigend;
        ohne leere aus der Zeit vor dem Synchronisieren. Gestempelt wird in Weltzeit (self.uhr), verglichen in Ortszeit (sync.geraete_stand)."""
        with self._c() as c:
            zeiten = [r["zeit"] for r in c.execute("SELECT zeit FROM stand WHERE zeit != ''")]
        return sorted(_ortszeit(z) for z in zeiten)

    def saetze(self) -> dict:
        """{(art, schluessel): {"wert", "zeit", "geraet", "fassung", "geloescht"}} für Tage, Jahre, Konten, Einstellungen und die Abschnitte.
        Einträge ohne Vermerk im Protokoll (aus der Zeit vor dem Synchronisieren) tragen die Fassung {ALT: 1} und keine Zeit."""
        with self._c() as c:
            werte = {("tag", r["datum"]): {f: r[f] for f in TAG_FELDER} for r in c.execute("SELECT * FROM tag")}
            for r in c.execute("SELECT * FROM jahr"):
                werte[("jahr", str(r["jahr"]))] = {"anspruch": r["anspruch"], "eigene_frei": _frei_objekte(json.loads(r["eigene_frei"])), "uebertrag": r["uebertrag"]}
            for r in c.execute("SELECT * FROM konto"):
                werte[("konto", str(r["herkunft"]))] = {"tage": r["tage"]}
            for r in c.execute("SELECT * FROM meta"):
                if SYNC_META.fullmatch(r["k"]):
                    werte[("meta", r["k"])] = {"v": r["v"]}
            staende = {(r["art"], r["schluessel"]): r for r in c.execute("SELECT * FROM stand")}
            liste = [{f: r[f] for f in ABSCHNITT_FELDER} for r in c.execute(f"SELECT * FROM abschnitt ORDER BY {ABSCHNITT_ORDNUNG}")]
            if liste or ABSCHNITTE in staende:
                werte[ABSCHNITTE] = {"liste": liste}
        saetze, gelesen = {}, {}                           # gelesen: Fassungstext -> Wörterbuch; viele Einträge tragen dieselbe Fassung
        for k in set(werte) | set(staende):
            s, wert = staende.get(k), werte.get(k)
            if s and s["fassung"] not in gelesen:
                gelesen[s["fassung"]] = json.loads(s["fassung"])
            saetze[k] = {"wert": wert, "zeit": s["zeit"] if s else "", "geraet": s["geraet"] if s else "",
                         "fassung": dict(gelesen[s["fassung"]]) if s else {ALT: 1}, "geloescht": wert is None}   # Kopie: jeder Eintrag darf seine ändern
        return saetze

    def saetze_schreiben(self, saetze: dict) -> None:
        """Einträge samt Stand so übernehmen, wie sie sind (vom Synchronisieren geprüft), alle in einer Transaktion. wert None = gelöscht.
        Fehlende Felder seit Format 5 (Namen der freien Tage, Stunden je Tag) gelten als leer: Offene Konflikte aus der Zeit davor tragen sie nicht,
        und wer sich für den Eintrag des anderen Geräts entscheidet, nimmt ihn ganz. Vermerk und geprüft alter Konflikte fallen weg (TAG_FELDER)."""
        with self._c() as c:
            for (art, schluessel), s in saetze.items():
                w = s["wert"]
                if art == "tag":
                    c.execute("DELETE FROM tag WHERE datum=?", (schluessel,))
                    if w is not None:
                        c.execute(f"INSERT INTO tag (datum,{','.join(TAG_FELDER)}) VALUES (?{',?' * len(TAG_FELDER)})", (schluessel, *(w.get(f, 0) if f == BEFREIT_SPALTE[0] else w[f] for f in TAG_FELDER)))   # Konflikte vor Format 12 ohne befreit
                elif art == "jahr":
                    c.execute("DELETE FROM jahr WHERE jahr=?", (int(schluessel),))
                    if w is not None:
                        frei = _frei_objekte(w["eigene_frei"])
                        c.execute("INSERT INTO jahr (jahr,anspruch,eigene_frei,uebertrag) VALUES (?,?,?,?)", (int(schluessel), w["anspruch"], json.dumps(frei, ensure_ascii=False), w["uebertrag"]))
                elif art == "konto":
                    c.execute("DELETE FROM konto WHERE herkunft=?", (int(schluessel),))
                    if w is not None:
                        c.execute("INSERT INTO konto (herkunft,tage) VALUES (?,?)", (int(schluessel), w["tage"]))
                elif art == "meta":
                    c.execute("DELETE FROM meta WHERE k=?", (schluessel,))
                    if w is not None:
                        c.execute("INSERT INTO meta (k,v) VALUES (?,?)", (schluessel, w["v"]))
                    if schluessel == stempel.UHR_META:      # die Uhr eines anderen Geräts läuft hier weiter bzw. endet hier
                        _uhr_tabelle(c, stempel.satz_lesen(w["v"])[0] if w is not None else None)
                elif (art, schluessel) == ABSCHNITTE:
                    _abschnitte_uebernehmen(c, (w or {"liste": []})["liste"])
                else:
                    raise ValueError(f"unbekannte Art {art}")
                c.execute("INSERT OR REPLACE INTO stand (art,schluessel,zeit,geraet,fassung,geloescht) VALUES (?,?,?,?,?,?)",
                          (art, schluessel, s["zeit"], s["geraet"], json.dumps(s["fassung"], sort_keys=True), int(w is None)))
        if saetze:
            self._geaendert()

    def konflikte(self) -> dict:
        """Offene Konflikte: {(art, schluessel): Eintrag des anderen Geräts}. Der eigene Eintrag bleibt gültig, bis die Person entscheidet."""
        with self._c() as c:
            return {(r["art"], r["schluessel"]): json.loads(r["fremd"]) for r in c.execute("SELECT * FROM konflikt")}

    def konflikte_aendern(self, neu: dict, erledigt=()) -> None:
        """Offene Konflikte aktualisieren: die „erledigten“ (art, schluessel) löschen, die „neuen“ mit dem fremden Eintrag speichern."""
        with self._c() as c:
            for art, schluessel in erledigt:
                c.execute("DELETE FROM konflikt WHERE art=? AND schluessel=?", (art, schluessel))
            for (art, schluessel), fremd in neu.items():
                c.execute("INSERT OR REPLACE INTO konflikt (art,schluessel,fremd) VALUES (?,?,?)", (art, schluessel, json.dumps(fremd, ensure_ascii=False)))


def fassung_kuerzen(fassung: dict, eigenes: str, lebende: frozenset = None) -> dict:
    """Die Fassung höchstens STAND_GERAETE_MAX Kennungen lang, so viele nimmt jeder Empfänger an (sync.satz_pruefen); sonst lehnten alle Geräte
    die ganze Datei ab. lebende: Geräte mit frischer Sync-Datei (sync.lebende_kennungen). Über der Grenze gehen alle anderen (entfernt, abgemeldet,
    veraltet) mit ihrem höchsten Zähler in SAMMEL auf; nur so deckt SAMMEL sie beim Vergleich (sync._vorn), und jedes Gerät kürzt gleich. Reicht
    das nicht oder ist lebende unbekannt (None), folgen die übrigen mit den kleinsten Zählern (bei gleichem Zähler der größere Name); die deckt
    SAMMEL nicht, schlimmstenfalls entsteht ein Konflikt, nie ein stilles Überschreiben. Die eigene Kennung bleibt immer."""
    if len(fassung) <= STAND_GERAETE_MAX:
        return fassung
    lebend = (lambda g: True) if lebende is None else (lambda g: g in lebende)
    andere = sorted((g for g in fassung if g not in (eigenes, SAMMEL)), key=lambda g: (not lebend(g), -fassung[g], g))
    platz = min(STAND_GERAETE_MAX - 1 - (eigenes in fassung), sum(map(lebend, andere)))
    bleiben, weg = andere[:platz], andere[platz:]
    return {**{g: fassung[g] for g in bleiben}, **({eigenes: fassung[eigenes]} if eigenes in fassung else {}),
            SAMMEL: max([fassung.get(SAMMEL, 0), *(fassung[g] for g in weg)])}


def vereinen(a: dict, b: dict) -> dict:
    """Fassung, die alles kennt, was a oder b kennt (je Gerät der höhere Zähler)."""
    return {g: max(a.get(g, 0), b.get(g, 0)) for g in set(a) | set(b)}


def _abschnitte_uebernehmen(c, liste: list) -> None:
    """Setzt in der Transaktion „c“ die Abschnitte auf „liste“ (Abschnitte aus dem Synchronisieren, Felder ABSCHNITT_FELDER, tagesminuten darf fehlen).
    Unveränderte Abschnitte behalten ihre Nummer, damit ein offenes Formular gültig bleibt; nur die übrigen werden gelöscht bzw. neu angelegt."""
    rest = collections.Counter(tuple({"tagesminuten": "", **a}[f] for f in ABSCHNITT_FELDER) for a in liste)
    for r in c.execute(f"SELECT id,{','.join(ABSCHNITT_FELDER)} FROM abschnitt").fetchall():
        zeile = tuple(r[f] for f in ABSCHNITT_FELDER)
        if rest[zeile]:
            rest[zeile] -= 1
        else:
            c.execute("DELETE FROM abschnitt WHERE id=?", (r["id"],))
    for zeile in rest.elements():
        c.execute(f"INSERT INTO abschnitt ({','.join(ABSCHNITT_FELDER)}) VALUES (?{',?' * (len(ABSCHNITT_FELDER) - 1)})", zeile)
