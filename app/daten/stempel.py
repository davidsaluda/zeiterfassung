# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Stempeluhr: „Kommen“ startet eine laufende Zeit (HO oder Büro), „Gehen“ addiert sie zum Tag. Vergessenes lässt sich nachtragen:
Beginn und Ende können von Hand angegeben werden (Uhrzeit hh:mm), der Beginn der laufenden Uhr lässt sich korrigieren (beginn_korrigieren).
Gebucht wird immer auf den Tag des Beginns. Über Mitternacht nur mit der Regel „stempel_mitternacht“ (ab Werk aus, Entscheidung des Entwicklers vom
24.11.2026): Dann sind 22:00 bis 1:00 drei Stunden am ersten Tag, ein Ende von Hand vor dem Beginn liegt am Tag danach, und „Gehen“ braucht das Ende
von Hand erst, wenn die Zeit seit einem früheren Tag länger als 10 Stunden läuft („Gehen“ vergessen). Ohne die Regel endet die Uhr spätestens um 23:59
am Tag des Beginns; läuft sie seit einem früheren Tag, braucht „Gehen“ immer das Ende von Hand. Die Pause wird automatisch abgezogen: über 6 Stunden anteilig, höchstens 30 Minuten
(6:25 -> 25 Minuten); eine von Hand angegebene Pause ersetzt das. Mehr als 10 Stunden Arbeitszeit pro Tag nur mit Freigabe.
Kommt „jetzt“ mit Zeitzonen-Versatz (die Route nimmt jetzt()), rechnet die Uhr echte Minuten, auch über die Zeitumstellung (Frühjahr 1:30 bis 3:30 = 1 Stunde);
Am Tag einer Zeitumstellung stehen Kommen und Gehen in echten Minuten ab Mitternacht (Achse, _achse), gespeichert mit dem Merkmal ECHT (auch am Tag davor,
dessen Einträge über Mitternacht reichen können: liste_text); gezeigt wird die Wanduhr (_wand), die Grenzen der Regelarbeitszeit (Wanduhr)
bildet achse_von auf die Achse ab. Wo die Zone die Uhr umstellt, sagt nur _ortszeit."""
import dataclasses
import hashlib
import json
import re
import secrets
import time
from functools import lru_cache
from datetime import date, datetime, timedelta, timezone

from daten import konfig
from kern import regeln
from kern.zeit import parse_hhmm, fmt_dauer, fmt_hhmm

# Einträge je Tag (Wunsch vom 23.11.2026): [art, kommen, gehen, pause, minuten] je „Gehen“, als JSON in meta. Seit 25.11.2026 beim Synchronisieren (db.SYNC_META,
# Sync-Format 8), sonst zeigte ein anderes Gerät den Tag zusammengefasst. Der Tag selbst bleibt die eine Wahrheit (siehe eintraege).
EINTRAEGE_META = "eintraege_{}"
# Pause an der Stempeluhr (U21, 10.12.2026): {datum, seit, art, bis} des letzten „Pause“; bis = Ende des Eintrags auf der Achse. Seit 16.12.2026 im Sync
# (db.SYNC_META, Sync-Format 13), damit „Weiter“ auf jedem Gerät erscheint. Gilt nur, solange der Tag danach nichts gebucht hat.
PAUSE_META = "stempel_pause"
PAUSE_FELDER = {"datum", "seit", "art", "bis"}
# Die laufende Uhr als Sync-Satz (Sync-Format 13, Entscheidung des Entwicklers 16.12.2026): {art, start, kennung} mit start als ISO ohne Sekunden,
# der Stopp {beendet: kennung} (fehlt = keine Uhr). Die Kennung (Zufall je Kommen) sorgt dafür, dass ein Stopp nur die Uhr beendet, die er meint
# (Entscheidung der Leitung 16.12.2026, sync.uhr_entscheiden); Sätze ohne Kennung (Arbeitsstände vom 16.12.2026) gelten wie bisher.
# Die Tabelle stempel bleibt die Wahrheit auf dem Gerät; Db schreibt beides in einer Transaktion.
UHR_META = "stempel_laufend"
KENNUNG_FELD, BEENDET_FELD = "kennung", "beendet"
KENNUNG_BYTES = 8                                          # 16 Hexzeichen: zwei Geräte ziehen praktisch nie dieselbe
KENNUNG_TEXT = re.compile(r"[0-9a-f]{16}", re.ASCII)
SATZ_TEXT_MAX = 128                                        # Uhr mit Versatz und Kennung: knapp 80 Zeichen, mit Luft
# Die Uhren, die beim Synchronisieren der Konfliktregel weichen mussten (sync.uhr_entscheiden): JSON-Liste aus {art, start, gemeldet}, höchstens
# VERWORFEN_MAX (die jüngsten); gemeldet = erste Meldung in Weltzeit, je Uhr, damit eine spätere Verdrängung erledigte Funde nicht weckt.
# Daten prüfen und Zu tun melden jede, bis ihre Zeit ab dem Beginn nach der Meldung nachgetragen oder der Fund ignoriert ist.
VERWORFEN_META = "stempel_verworfen"
VERWORFEN_MAX = 10                                         # je Sync weicht höchstens eine Uhr; zehn offene reichen weit
UHR_FELDER = {"art", "start"}
VERWORFEN_FELDER = UHR_FELDER | {"gemeldet"}
GEMELDET_TEXT = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+00:00", re.ASCII)   # Weltzeit auf die Sekunde, wie die Zeit im Protokoll
ORT_NAMEN = {"ho": "Homeoffice", "dst": "Büro"}
UHR_TEXT_MAX = 64
VERWORFEN_TEXT_MAX = VERWORFEN_MAX * 2 * UHR_TEXT_MAX          # je Eintrag Uhr und Meldezeit
PAUSE_TEXT_MAX = 128                                       # Pause-Merker {datum, seit, art, bis}: knapp 70 Zeichen, mit Luft
PAUSE_BIS_MAX = regeln.GEHEN_MAX_MIN + 60                  # Ende auf der Achse: am Tag der Herbst-Umstellung eine Stunde mehr (_gehen_grenze)
# fromisoformat nimmt mehr an (etwa ein Nullzeichen am Ende): Beginn und Datum der Sätze nur in genau dieser Form
UHR_START = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?:[+-]\d{2}:\d{2})?", re.ASCII)
DATUM_TEXT = re.compile(r"\d{4}-\d{2}-\d{2}", re.ASCII)
UHRZEIT_TEXT = re.compile(r"(?:[01]\d|2[0-3]):[0-5]\d", re.ASCII)   # der Merker kann aus einer eingespielten .db kommen: nur echte Uhrzeiten, nur ASCII-Ziffern
STAND_LAENGE = 16                                          # Zeichen des Fingerabdrucks eines Tages (tag_stand)
EINTRAEGE_MAX = 48                                         # mehr Kommen und Gehen an einem Tag gilt als kaputter Wert
EINTRAEGE_TEXT_MAX = 4096                                  # 48 Einträge brauchen rund 1600 Zeichen; Längeres nehmen Synchronisieren und Wiederherstellen nicht an
# Stunden ohne Uhrzeit als eigener Eintrag [Ort, OHNE, OHNE, 0, Minuten] (seit 25.11.2026): sonst verschmolz „Gehen“ nach von Hand gebuchten Stunden alles zu einer Zeile
OHNE = regeln.OHNE_UHRZEIT
BLOCK_DAUER = "Block {n}: Stunden ohne Uhrzeit von 00:01 bis 23:59 (hh:mm), ohne Kommen und Gehen"
ORTE = ("ho", "dst")
VERSATZ_VORAUS_H = 48                                   # so weit schaut versatz_angaben auf die nächste Zeitumstellung
MINUTEN_JE_STUNDE = 60
ZUKUNFT_TOLERANZ = timedelta(minutes=3)                 # Uhren von Handy und Server weichen ab; so weit voraus gilt eine Uhrzeit als „jetzt“
ZEIT_TEXT_MAX = 5                                       # „hh:mm“; Längeres wird ohne Echo der Eingabe abgelehnt
ECHT = 1                                                # 6. Feld eines gespeicherten Eintrags: Kommen und Gehen in echten Minuten ab Mitternacht (Tag einer Zeitumstellung und Tag davor)
ENDE_AM_STARTTAG = "Die Stempeluhr endet spätestens um 23:59 am Tag des Beginns. Über Mitternacht unter Einstellungen → Arbeitszeit und Regeln erlauben."
NUR_HEUTE = "Den Beginn kannst du nur korrigieren, wenn die Uhr heute gestartet wurde. Bitte erst „Gehen“ nachtragen."
BEGINN_FEHLT = "Bitte den Beginn als Uhrzeit eintragen (hh:mm)"
BEGINN_KUENFTIG = "Der Beginn liegt am {tag}, also in der Zukunft. Bitte den Beginn korrigieren."       # gleich im Blatt der Stempeluhr (nachtragenHinweisHtml)
BEGINN_FORMAT = "Beginn: Uhrzeit hh:mm, zum Beispiel 07:30"
UEBERSCHNEIDUNG = "Der Beginn überschneidet sich mit schon gebuchter Zeit ({von} bis {bis} Uhr)"
GEHEN_UEBERSCHNEIDUNG = ("Die laufende Zeit überschneidet sich mit schon gebuchter Zeit ({von} bis {bis} Uhr). Bitte Beginn oder Ende korrigieren "
                         "oder den Eintrag auf der Seite Tag ändern. Die Uhr läuft weiter.")
LAUFENDE_UHR = "Der Eintrag {von}–{bis} überschneidet sich mit der laufenden Stempeluhr (seit {beginn} Uhr). Bitte die Zeiten ändern oder erst „Gehen“ buchen."
LAUFENDE_UHR_ID = "laufende-uhr"                           # Kennung des Funds in Zu tun und Daten prüfen (Tag nach Synchronisieren oder Wiederherstellen)
BLOECKE_LISTE = f"Blöcke: Liste mit 1 bis {EINTRAEGE_MAX} Einträgen erwartet"
BLOCK_ORT = "Block {n}: Ort Homeoffice oder Büro"
BLOCK_FEHLER = "Block {n}: {text}"
BLOCK_UEBERSCHNEIDUNG = "Die Blöcke {a}–{b} und {c}–{d} überschneiden sich."
GEHEN_NACH_MITTERNACHT = "Gehen spätestens um 23:59 am Tag des Kommens. Über Mitternacht unter Einstellungen → Arbeitszeit und Regeln erlauben."
BLOCK_NACH_MITTERNACHT = "Block {n}: " + GEHEN_NACH_MITTERNACHT
PAUSE_ZU_LANG = "Die Pause ist länger als die Zeit"
UEBER_GRENZE = "Mehr als {grenze} Stunden an einem Tag gehen nur mit Freigabe („Über {grenze} Stunden freigegeben“ ankreuzen). Eingetragen wären {ist}."


class StempelFehler(konfig.Meldung):
    """Fehler bei der Stempeluhr; die Meldung ist für die Person lesbar."""
    pass


def _ortszeit(wand: datetime) -> datetime:
    """Wanduhrzeit ohne Versatz -> derselbe Zeitpunkt mit dem Versatz der Ortszeit (Sommer- oder Winterzeit laut Betriebssystem).
    Ohne zoneinfo, weil das unter Windows und Android Zusatzdaten (tzdata) bräuchte."""
    return wand.astimezone()


def _im_ort(t: datetime) -> datetime:
    """Der Zeitpunkt t (mit Versatz) in der Ortszeit des Betriebssystems."""
    return t.astimezone()


def _minuten(versatz: timedelta) -> int:
    """Versatz zur Weltzeit in ganzen Minuten."""
    return int(versatz.total_seconds() // 60)


def _fremd(t: datetime) -> bool:
    """Hat t einen Versatz, den die Ortszeit des Betriebssystems zu diesem Zeitpunkt nicht hat (Reise, Uhr von einem anderen Gerät)? Sommer- und Winterzeit der eigenen Zone nicht."""
    return bool(t.tzinfo) and _im_ort(t).utcoffset() != t.utcoffset()


def _zone_der_uhr(db):
    """Zone (fester Versatz), in der die laufende Uhr gebucht wurde, wenn sie von der Ortszeit des Betriebssystems zu dieser Zeit abweicht (Reise in eine andere
    Zeitzone, Uhr von einem anderen Gerät); sonst None. Die Sommer- und Winterzeit der eigenen Zone zählt nicht als Abweichung (_im_ort kennt sie)."""
    s = db.stempel_lesen() if db else None
    return s["start"].tzinfo if s and _fremd(s["start"]) else None


def jetzt() -> datetime:
    """Jetzt als Ortszeit mit Versatz, ohne Mikrosekunden: für die Route der Stempeluhr, damit „Gehen“ über die Zeitumstellung echte Minuten zählt
    (in der doppelten Herbststunde unterscheidet datetime.now sie über fold). Keine Fehler."""
    return _ortszeit(datetime.now().replace(microsecond=0))


def _start_zu(start: datetime, jetzt) -> datetime:
    """Beginn der Uhr in der Form von jetzt, wenn die Uhr in einer anderen Zone gebucht wurde (jetzt kommt dann aus jetzt_der_uhr: ihre Wanduhr ohne Versatz);
    sonst der Beginn, wie er ist (Verhalten wie vor der Reise-Regelung, auch an Tagen der Zeitumstellung)."""
    return _angleichen(start, jetzt) if jetzt is not None and _fremd(start) else start


def jetzt_der_uhr(db, echt: datetime) -> datetime:
    """Der Zeitpunkt echt (aus jetzt; ohne Versatz gilt die Ortszeit des Betriebssystems) für die Rechnung mit der laufenden Uhr: Wurde sie in einer anderen Zone gebucht (Reise), die Wanduhr dieser Zone
    ohne Versatz, die Uhr zeigt und rechnet dann überall mit der Uhrzeit ihrer Buchung (Entscheidung des Entwicklers 27.12.2026); die Minuten bleiben
    echt. Sonst echt selbst. Shortcut: Eine Umstellung der Sommerzeit in der Zone der Buchung mitten in der Uhr zählt nicht mit, ein fester Versatz kennt sie nicht."""
    zone = _zone_der_uhr(db)
    if zone is None:
        return echt
    return (echt if echt.tzinfo else _ortszeit(echt)).astimezone(zone).replace(tzinfo=None)


def versatz_angaben(db, echt: datetime) -> dict:
    """Wanduhr, die die Seite zeigen soll, für die Antworten der Stempeluhr: versatz_min = Versatz zur Weltzeit in Minuten (die der laufenden Uhr, wenn sie in
    einer anderen Zone gebucht wurde, sonst die Zone des Rechenkerns), dazu versatz_wechsel = [Zeitpunkt in ms seit 1970, neuer Versatz in Minuten] der nächsten
    Zeitumstellung in VERSATZ_VORAUS_H Stunden (nur bei der Zone des Rechenkerns, damit die Seite zwischen zwei Antworten mitzieht). echt: jetzt als Zeitpunkt."""
    zone = _zone_der_uhr(db)
    if zone is not None:
        return {"versatz_min": _minuten(zone.utcoffset(None))}
    ort = _im_ort(echt)
    jetzt_min = _minuten(ort.utcoffset())
    for stunde in range(1, VERSATZ_VORAUS_H + 1):
        if _minuten(_im_ort(echt + timedelta(hours=stunde)).utcoffset()) == jetzt_min:
            continue
        for minute in range(1, MINUTEN_JE_STUNDE + 1):                      # die Minute des Wechsels innerhalb dieser Stunde
            t = echt + timedelta(hours=stunde - 1, minutes=minute)
            neu = _minuten(_im_ort(t).utcoffset())
            if neu != jetzt_min:
                return {"versatz_min": jetzt_min, "versatz_wechsel": [int(t.timestamp() * 1000), neu]}
    return {"versatz_min": jetzt_min}


def _angleichen(t: datetime, bezug: datetime) -> datetime:
    """t in der Form des Bezugs, damit beide vergleichbar sind: Hat der Bezug keinen Versatz, zählt die Wanduhrzeit (wie bisher);
    hat er einen, bekommt ein t ohne Versatz (Start aus älteren Fassungen, Uhrzeit von Hand) den der Ortszeit."""
    if bezug.tzinfo is None:
        return t.replace(tzinfo=None)
    return t if t.tzinfo else _ortszeit(t)


def _spaeter(b: datetime, minuten: int) -> datetime:
    """Zeitpunkt minuten echte Minuten nach b: mit Versatz im Versatz der Ortszeit zu diesem Zeitpunkt (über die Zeitumstellung), ohne Versatz die
    Wanduhr wie bisher. Die Ortszeit kommt aus _ortszeit über die Wanduhr im Versatz von b (beide Durchläufe der doppelten Herbststunde, fold);
    ist es dort ein anderer Zeitpunkt, gilt der Versatz der Ortszeit."""
    t = b + timedelta(minutes=minuten)
    if b.tzinfo is None:
        return t
    wand = t.replace(tzinfo=None)
    orte = [_ortszeit(wand.replace(fold=f)) for f in (0, 1)]
    return next((o for o in orte if o == t), None) or t.astimezone(orte[0].tzinfo)   # o: derselbe Zeitpunkt im Versatz der Ortszeit (auch in der Frühjahrslücke)


def _uhrzeit(text, bezug: datetime, jetzt: datetime = None) -> datetime:
    """„7:45“ -> 7:45 Ortszeit am Datum des Bezugs (mit Versatz, wenn der Bezug einen hat); leer -> None. Gibt es die Uhrzeit zweimal (doppelte
    Stunde im Herbst), gilt die zuletzt vergangene: der zweite Durchlauf, wenn er bis jetzt (samt ZUKUNFT_TOLERANZ) schon war, sonst der erste.
    So meint „Kommen 02:45“ nach einem Eintrag bis 02:30 Winterzeit die Minute danach, nicht eine Stunde davor."""
    m = parse_hhmm(text)
    if m is None:
        return None
    wand = bezug.replace(hour=m // 60, minute=m % 60, second=0, microsecond=0, tzinfo=None)
    t = _angleichen(wand, bezug)
    if jetzt is None or t.tzinfo is None:
        return t
    zweiter = _ortszeit(wand.replace(fold=1))
    return zweiter if t < zweiter <= _angleichen(jetzt, t) + ZUKUNFT_TOLERANZ else t


def _null(tag: date) -> datetime:
    """Mitternacht (Wanduhr ohne Versatz) zu Beginn des Tages tag."""
    return datetime.combine(tag, datetime.min.time())


def _achse(tag: date, t: datetime) -> int:
    """Echte Minuten von Mitternacht (Ortszeit) des Tages tag bis t, über 1440 am Folgetag; t ohne Versatz gilt als Ortszeit (erster Durchlauf).
    An Tagen ohne Zeitumstellung gleich der Wanduhr-Minute. Sekunden fallen weg (K4). Keine Fehler."""
    return int(((t if t.tzinfo else _ortszeit(t)) - _ortszeit(_null(tag))).total_seconds() // 60)


def _wand(tag: date, m: int) -> int:
    """Wanduhr-Minute ab Mitternacht des Tages tag (über 1440 am Folgetag) zur echten Minute m der Achse (_achse); ohne Umstellung m selbst."""
    o = _spaeter(_ortszeit(_null(tag)), m)
    return (o.date() - tag).days * regeln.TAG_MIN + o.hour * 60 + o.minute


@lru_cache(maxsize=16384)
def _auf_achse_gemerkt(tag: date, w: int, zweiter: bool, zone: tuple) -> int:
    """Rechnet auf_achse für einen Tag; zone (_zone_stand) macht den Wert je Ortszeit-Regel eindeutig (Messwert doku/messwerte.md, „Leistung Dauer 6“)."""
    return _achse(tag, _ortszeit((_null(tag) + timedelta(minutes=w)).replace(fold=int(zweiter))))


def auf_achse(tag: date, w: int, zweiter: bool = False) -> int:
    """Echte Minute (_achse) zur Wanduhr-Minute w des Tages tag; in der doppelten Stunde der erste Durchlauf, mit zweiter der zweite (fold).
    OHNE bleibt OHNE. An einem Tag ohne Zeitumstellung (tageslaenge 1440) ist die Achse die Wanduhr selbst: keine Ortszeit-Rechnung je Minute.
    Sonst gemerkt je Tag, Minute, Durchlauf und Ortszeit-Regel: Berichte und Exporte fragen es je Eintrag mehrfach."""
    if w == OHNE or (0 <= w < regeln.TAG_MIN and tageslaenge(tag) == regeln.TAG_MIN):
        return w
    return _auf_achse_gemerkt(tag, w, bool(zweiter), _zone_stand())


def _zone_stand() -> tuple:
    """Schlüssel für gemerkte Tagesachsen: die Ortszeit-Regel (_ortszeit, auch ein Ersatz im Test) und die Zeitzone des Betriebssystems.
    Ändert sich eins davon, trifft ein Aufruf nie den gemerkten Wert der alten Regel."""
    return _ortszeit, time.timezone, time.altzone, time.tzname


@lru_cache(maxsize=4096)
def _tageslaenge_gemerkt(tag: date, zone: tuple) -> int:
    """Rechnet tageslaenge für tag; zone (_zone_stand) macht den Wert je Ortszeit-Regel eindeutig."""
    return _achse(tag, _ortszeit(_null(tag + timedelta(days=1))))


def tageslaenge(tag: date) -> int:
    """Echte Minuten des Tages tag: 1440, an Tagen einer Zeitumstellung mehr oder weniger (laut _ortszeit). Gemerkt je Tag und Ortszeit-Regel:
    Monat, Woche und Jahr fragen es je Tag mehrfach (Messwert doku/messwerte.md, Abschnitt „Tagesachse gemerkt“)."""
    return _tageslaenge_gemerkt(tag, _zone_stand())


def achse_von(tag: date):
    """Für regeln.tag_rechnen am Tag tag: Abbildung Wanduhr-Minute -> echte Minute (auf_achse), an Tagen ohne Zeitumstellung None.
    Grenzen der Regelarbeitszeit in der doppelten Stunde meinen den ersten Durchlauf: Die Regel ist eine Uhrzeit des Tages, ihr erster
    Durchlauf ist ihre erste Gültigkeit, und so liest die App auch jede Uhrzeit ohne weitere Angabe (auf_achse)."""
    return None if tageslaenge(tag) == regeln.TAG_MIN else (lambda w: auf_achse(tag, w))


def status(db, jetzt: datetime) -> dict:
    """Zustand der Stempeluhr zum Zeitpunkt „jetzt“: laeuft, bei laufender Zeit Art, Beginn, vergangene Sekunden, die Feierabend-Angaben
    und die Live-Minuten (_live), dazu die schon gebuchte HO- und Büro-Zeit des heutigen Tages als hh:mm. Beginn und Zeitpunkte in der Wanduhr
    ohne Versatz (Form der Antwort wie vor der Zeitumstellung mit Versatz), die Sekunden echt; springt die Wanduhr bis zum spätesten Gehen (Zeitumstellung),
    dazu sprung (_sprung)."""
    s = db.stempel_lesen()
    tag = _tag_von(db, jetzt.date())
    heute = {"ho": fmt_hhmm(tag.ho) if tag and tag.ho else "", "dst": fmt_hhmm(tag.dst) if tag and tag.dst else ""}
    if not s:
        return {"laeuft": False, "heute": heute, "letzter_ort": letzter_ort(db, jetzt.date()), **_pause_offen(db)}
    b = _angleichen(s["start"], jetzt)
    sek = max(0, int((jetzt - b).total_seconds()))
    wand, sprung = b.replace(tzinfo=None), _sprung(b)
    return {"laeuft": True, "art": s["art"], "start": wand.isoformat(timespec="seconds"), "start_text": wand.strftime("%H:%M"),
            "start_datum": wand.date().isoformat(), "sekunden": sek, "heute": heute, **({"sprung": sprung} if sprung else {}), **_live(db, b, s["art"])}


def letzter_ort(db, bis: date) -> str:
    """Ort („ho“ oder „dst“) des zuletzt gebuchten Eintrags bis zum Tag bis, für die Vorbelegung beim Kommen (Bedienung 16.12.2026); gesucht im Jahr
    von bis und im Vorjahr (Jahreswechsel). Mit Einträgen der Stempeluhr zählt der letzte, sonst gilt ein Tag mit HO und Büro als Büro-Tag. Ohne Arbeit ""."""
    for jahr in (bis.year, bis.year - 1):
        tage = [t for t in db.tage(jahr) if t.datum <= bis and (t.ho or t.dst)]
        if tage:
            t = max(tage, key=lambda x: x.datum)
            liste = eintraege(db, t)
            return max(liste, key=lambda e: e[2])[0] if liste else ("dst" if t.dst else "ho")
    return ""


def wandsprung(tag: date) -> list:
    """[Wanduhr-Minute, Minuten]: ab dieser Wanduhr-Minute des Tages tag (bis regeln.GEHEN_MAX_MIN, also auch über Mitternacht) liegt die Achse
    so viele Minuten neben der Wanduhr (auf_achse, erster Durchlauf; Herbst in Mitteleuropa [180, 60]); ohne Umstellung []. Für die Vorschau der
    Oberfläche (tagRechnen), die so dieselbe Achse wie der Dienst nimmt. Höchstens eine Umstellung in diesen 48 Stunden.
    Gemerkt je Tag und Ortszeit-Regel (_zone_stand); jeder Aufruf bekommt eine eigene Liste."""
    return list(_wandsprung_gemerkt(tag, _zone_stand()))


@lru_cache(maxsize=4096)
def _wandsprung_gemerkt(tag: date, zone: tuple) -> tuple:
    """Rechnet wandsprung für tag als Tupel (unveränderlich, damit der gemerkte Wert niemandem unter den Händen wegändert)."""
    abstand = lambda w: auf_achse(tag, w) - w            # noqa: E731
    lo, hi = 0, regeln.GEHEN_MAX_MIN
    if abstand(hi) == 0:
        return ()
    while hi - lo > 1:                                      # erste Wanduhr-Minute mit Abstand, binär gesucht (der Abstand ändert sich nur einmal)
        mitte = (lo + hi) // 2
        lo, hi = (mitte, hi) if abstand(mitte) == 0 else (lo, mitte)
    return (hi, abstand(hi))


def _lage(tag: date, m: int) -> int:
    """Abstand Wanduhr minus echte Minute zur Minute m der Achse des Tages tag (0 ohne Umstellung, im Herbst danach -60)."""
    return _wand(tag, m) - m


def _sprung(b: datetime) -> list:
    """[echte Minute nach dem Beginn b, ab der die Wanduhr springt, Sprung in Minuten] bis zum spätesten Gehen (Tag danach 23:59), sonst [].
    Für die Oberfläche (gehenVorschlag): Wanduhr = Beginn + Minute + Sprung ab dieser Minute. Höchstens eine Umstellung in diesem Zeitraum."""
    tag = b.date()
    k = _achse(tag, b)
    lo, hi = 0, _achse(tag, _ortszeit(_null(tag) + timedelta(minutes=regeln.GEHEN_MAX_MIN))) - k
    vorher = _lage(tag, k)
    if hi <= 0 or _lage(tag, k + hi) == vorher:
        return []
    while hi - lo > 1:                                      # erste Minute mit anderer Lage, binär gesucht (die Lage ändert sich nur einmal)
        mitte = (lo + hi) // 2
        lo, hi = (mitte, hi) if _lage(tag, k + mitte) == vorher else (lo, mitte)
    return [hi, _lage(tag, k + hi) - vorher]


def _tag_von(db, d: date):
    """Der gespeicherte Tag d oder None."""
    return next((x for x in db.tage(d.year) if x.datum == d), None)


def _zuwachs(db, b: datetime, art: str) -> tuple:
    """([Zuwachs des Tagesist, wenn „Gehen“ in Minute i nach dem Beginn bucht] bis zum letzten möglichen Gehen, gebuchtes Ist des Tages).
    Gerechnet mit der Tagesrechnung (regeln.tag_rechnen) über alle Einträge des Tages wie stop; schneidet die Uhr schon gebuchte Zeit, zählen nur
    die freien Minuten (_laufend), wo stop ablehnt.
    Gemerkt bis zum nächsten Schreiben (db._merken) je Regelstand: Jede Abfrage mit laufender Uhr (Stempeluhr, Woche, Kommen) brauchte sonst je
    Gehen-Minute eine Tagesrechnung. Schlüssel ist die echte Minute k statt b, weil b in der doppelten Herbststunde je Aufrufer verschieden aussieht."""
    tag = b.date()
    k = _achse(tag, b)
    zuwachs, gebucht = db._merken(("zuwachs", tag, k, art, konfig.regelstand_nr()), lambda: _zuwachs_rechnen(db, tag, k, art))
    return list(zuwachs), gebucht


def _zuwachs_rechnen(db, tag: date, k: int, art: str) -> tuple:
    """_zuwachs ohne Merken: Uhr seit der echten Minute k des Tages tag."""
    alt = _tag_von(db, tag)
    bisher, frei = _bisher(db, alt), bool(alt and alt.freigabe)
    gebucht = alt.ho + alt.dst if alt else 0
    achse = achse_von(tag)
    ende = _letztes_gehen(tag, k)
    belegt = _gebucht_um(db, tag)
    return [sum(e[4] for e in regeln.tag_rechnen(bisher + _laufend(belegt, art, k, g), tag, frei, achse)[0]) - gebucht for g in range(k, ende + 1)], gebucht


def _letztes_gehen(tag: date, k: int) -> int:
    """Letzte Minute (Achse des Tages tag), in der „Gehen“ die seit Minute k laufende Uhr bucht: 23:59, mit Regel über Mitternacht am Tag danach."""
    return max(k, auf_achse(tag, regeln.GEHEN_MAX_MIN - 1 if ueber_mitternacht(tag) else regeln.TAG_MIN - 1))


def _erste(pruefen, von: int, bis: int):
    """Kleinste Minute g in von..bis mit pruefen(g), binär gesucht (pruefen wächst mit g: einmal wahr, bleibt wahr); None, wenn keine."""
    if not pruefen(bis):
        return None
    while von < bis:
        mitte = (von + bis) // 2
        von, bis = (von, mitte) if pruefen(mitte) else (mitte + 1, bis)
    return von


def _pflicht_stufen(db, b: datetime, art: str) -> list:
    """Hinweis der laufenden Uhr (Pausen sichtbar, 05.12.2026): je Stufe der Pausenregel des Tages {"ab", "pause", "abzug", "min"}, gerechnet mit der
    Tagesrechnung wie „Gehen“ (regeln.pausen_aufschluesseln über alle Einträge des Tages und die Uhr): abzug = Minuten der Stufe, die nach Lücken und
    Pausen von Hand noch abgehen, 0 wenn die Stufe bis zum Ende der Regelarbeitszeit nie erreicht wird; min = echte Minuten ab Beginn der Uhr, ab denen
    jede weitere Minute dafür abgeht, None bei abzug 0. Echte Minuten statt Uhrzeit, weil die Wanduhr in der doppelten Herbststunde nicht eindeutig ist.
    Vor regeln.KAPPZEIT_AB []. Keine Fehler."""
    tag = b.date()
    alt = _tag_von(db, tag)
    bisher, frei, belegt = _bisher(db, alt), bool(alt and alt.freigabe), _gebucht_um(db, tag)
    k, achse = _achse(tag, b), achse_von(tag)
    ende = _letztes_gehen(tag, k)
    info = lambda g: regeln.pausen_aufschluesseln(bisher + _laufend(belegt, art, k, g), tag, frei, achse)   # noqa: E731
    letzte = info(ende)
    if letzte is None:
        return []
    angerechnet, stufen, vorher = letzte["luecke"] + letzte["hand"], [], 0
    for ab, pause in letzte["stufen"]:
        abzug, schwelle = max(0, pause - angerechnet), max(0, vorher - angerechnet)
        g = _erste(lambda g: info(g)["pflicht"] > schwelle, k, ende) if abzug else None
        abzug = abzug if g is not None else 0
        stufen.append({"min": None if g is None else max(k, g - 1) - k, "ab": ab, "pause": pause, "abzug": abzug})
        vorher = pause
    return stufen


def _laufend(belegt: list, art: str, k: int, g: int) -> list:
    """Einträge der laufenden Uhr von k bis g für die Live-Werte, ohne die Minuten, die schon gebucht sind (belegt: [(kommen, gehen)]). Ein Eintrag,
    den das Synchronisieren von einem anderen Gerät brachte, kann die Uhr schneiden; sonst zählte die Zeit doppelt („Gehen“ lehnt sie dann ab)."""
    if _schnitt(belegt, k, g) is None:
        return [[art, k, g, 0, 0]]
    stuecke, a = [], k
    for von, bis in sorted(belegt):
        if a < von < g:
            stuecke.append([art, a, von, 0, 0])
        if von < g:
            a = max(a, bis)
    return stuecke + ([[art, a, g, 0, 0]] if a < g else [])


def _live(db, b: datetime, art: str) -> dict:
    """Live-Angaben der laufenden Uhr mit Beginn b (mit oder ohne Versatz; Pausenregel Punkt 7): live = Stücke [echte Minute ab Beginn, Zuwachs, Steigung 0 oder 1], aus denen
    die Oberfläche den Zuwachs des Tagesist für jede Minute abliest (was „Gehen“ jetzt buchen würde); konto_live = Stücke ebenso für die Änderung des
    Gleitzeit-Kontos (woche.konto_zuwachs, Kachel „Gleitzeit“ der Übersicht), freizeit_live ebenso für das Freizeitkonto (woche.freizeit_zuwachs:
    an freien Tagen wie das Ist, sonst Steigung 0); soll_erreicht_um (Tagessoll des Tages des
    Beginns mit Auffüllung „Krank im Dienst“, leer an Tagen ohne Soll) und grenze_10h_um (netto an der Tagesgrenze, vor regeln.KAPPZEIT_AB
    10 Stunden) als ISO-Zeitpunkt der Wanduhr ohne Versatz; schon erreicht = Beginn, leer, wenn nicht mehr erreichbar (Ende der Regelarbeitszeit, 23:59 ohne Regel
    stempel_mitternacht, Tagesgrenze aus). Keine Fehler."""
    from kern import woche                                  # erst hier: woche lädt db, db lädt stempel (Zirkel beim Import)
    tag = b.date()
    zuwachs, gebucht = _zuwachs(db, b, art)
    t = _tag_von(db, tag)
    eigene, abschnitte = db.eigene_frei_tage(tag.year), db.abschnitte()
    grenze = regeln.tagesgrenze(tag)
    soll = woche.soll_tag(tag, t, eigene, abschnitte) > 0
    daten = (t or regeln.Tag(tag), eigene, abschnitte)                    # schon gelesen: woche.tag_daten nicht noch einmal je Anfrage
    return {"live": _stuecke(zuwachs), "konto_live": _stuecke(woche.konto_zuwachs(db, tag, zuwachs, daten)),
            "freizeit_live": _stuecke(woche.freizeit_zuwachs(db, tag, zuwachs, daten)), "soll_erreicht_um": _erreicht_um(b, zuwachs, -woche.saldo_tag(tag, t, eigene, abschnitte)) if soll else "",
            "grenze_10h_um": _erreicht_um(b, zuwachs, grenze - gebucht) if grenze else "", "pflichtpause": _pflicht_stufen(db, b, art)}


def tagesziel(db, jetzt, tag: date) -> tuple:
    """Für das Tagesziel der Kachel „Heute“ am Tag tag: (Beginn der heute gestarteten Uhr oder None, Zuwachs des Ist, wenn „Gehen“ jetzt bucht,
    Uhrzeit hh:mm, zu der das Tagessoll erreicht ist, oder ""), gerechnet wie _live. Ohne Uhr oder bei einer Uhr seit einem früheren Tag
    (None, 0, ""). jetzt None: Uhrzeit des Rechners (Wanduhr wie die Stempeluhr). Keine Fehler."""
    s = db.stempel_lesen()
    b = s["start"].replace(tzinfo=None) if s else None
    if b is None or b.date() != tag:
        return None, 0, ""
    start = _start_zu(s["start"], jetzt)
    jetzt = _angleichen(jetzt or datetime.combine(tag, datetime.now().time()), start)
    live = _live(db, start, s["art"])
    i = max(0, int((jetzt.replace(second=0, microsecond=0) - start.replace(second=0, microsecond=0)).total_seconds() // 60))   # echte Minuten wie die Oberfläche
    von, wert, steigung = next(x for x in reversed(live["live"]) if x[0] <= i)
    return b, wert + steigung * (i - von), live["soll_erreicht_um"][11:16]


def gehen_jetzt(db, jetzt: datetime, tag: date):
    """(HO, Büro) des Tages tag in Minuten, wenn „Gehen“ jetzt die heute gestartete Uhr bucht: Tagesrechnung über alle Einträge wie stop, ohne schon gebuchte Minuten (_laufend)
    (die Pflichtpause kann auch frühere Einträge kürzen); ohne Uhr oder bei einer Uhr seit einem früheren Tag None. Sekunden fallen weg (K4). Keine Fehler."""
    s = db.stempel_lesen()
    if not s or s["start"].date() != tag:
        return None
    start = _start_zu(s["start"], jetzt)
    alt, (k, g) = _tag_von(db, tag), _am_tag(tag, start, _angleichen(jetzt, start))   # wie stop, auch über die Zeitumstellung
    g = max(k, g)
    liste, _ = regeln.tag_rechnen(_bisher(db, alt) + _laufend(_gebucht_um(db, tag), s["art"], k, g), tag, bool(alt and alt.freigabe), achse_von(tag))
    return _je_ort(liste)


def _stuecke(zuwachs: list) -> list:
    """Zuwachs je Minute als Stücke [Minute, Zuwachs, Steigung]: ein neues Stück, wo sich die Steigung ändert (Pause, Kappzeit)."""
    stuecke = []
    for i, z in enumerate(zuwachs):
        s = zuwachs[i + 1] - z if i + 1 < len(zuwachs) else 0
        if not stuecke or stuecke[-1][2] != s:              # gleiche Steigung heißt: z liegt schon auf dem Stück (Steigung des Vorgängers = z - Vorgänger)
            stuecke.append([i, z, s])
    return stuecke


def _erreicht_um(b: datetime, zuwachs: list, fehlt: int) -> str:
    """Erster Zeitpunkt (ISO, volle Minute, Wanduhr ohne Versatz) ab b, an dem der Zuwachs fehlt erreicht (Index von zuwachs = echte Minuten nach b,
    _spaeter); b, wenn nichts fehlt; leer, wenn nie."""
    if fehlt <= 0:
        return b.replace(tzinfo=None).isoformat(timespec="seconds")
    i = next((i for i, z in enumerate(zuwachs) if z >= fehlt), None)
    return "" if i is None else _spaeter(b.replace(second=0, microsecond=0), i).replace(tzinfo=None).isoformat(timespec="seconds")


def start(db, art: str, jetzt: datetime, beginn: str = "") -> dict:
    """Startet die Uhr (art: „ho“ oder „dst“), wenn keine läuft. Ein Beginn von Hand (hh:mm) darf höchstens 3 Minuten in der Zukunft liegen,
    Beginn bis jetzt keine gebuchte Zeit schneiden (sonst zählte „Gehen“ sie doppelt). Gibt den neuen Zustand zurück; sonst StempelFehler."""
    if art not in ("ho", "dst"):
        raise StempelFehler("Art muss „ho“ oder „dst“ sein")
    if db.stempel_lesen():
        raise StempelFehler("Es läuft schon eine Zeit – erst „Gehen“")
    beginn = (beginn or "").strip()
    try:
        b = _uhrzeit(beginn, jetzt, jetzt) if beginn else jetzt.replace(microsecond=0)
    except konfig.Meldung as e:
        raise StempelFehler(str(e))
    b = _nicht_in_der_zukunft(b, jetzt)
    ohne_ueberschneidung(db, b.date(), b, jetzt)
    db.stempel_setzen(art, b)
    return status(db, jetzt)


def _nicht_in_der_zukunft(b: datetime, jetzt: datetime) -> datetime:
    """Beginn b, höchstens jetzt: bis ZUKUNFT_TOLERANZ voraus gilt jetzt, weiter voraus StempelFehler."""
    if b <= jetzt:
        return b
    if b - jetzt > ZUKUNFT_TOLERANZ:
        raise StempelFehler("Der Beginn liegt in der Zukunft")
    return jetzt.replace(microsecond=0)


def ueber_mitternacht(tag: date) -> bool:
    """Darf die Stempeluhr über Mitternacht laufen? Regel stempel_mitternacht am Tag „tag“. Die laufende Uhr fragt den heutigen Tag, damit eine eben
    „ab heute“ eingeschaltete Regel schon für die Uhr von gestern gilt; das Bearbeiten-Formular fragt den bearbeiteten Tag (gehen_erlaubt),
    die Feierabend-Angaben (_live) den Tag des Beginns."""
    return bool(konfig.fuer(tag).get(konfig.MITTERNACHT_REGEL))


def gehen_erlaubt(gehen: int, tag: date) -> bool:
    """Darf ein Eintrag am Tag „tag“ mit Gehen „gehen“ (Minuten ab 0 Uhr des Tages) enden? Nach 23:59 nur mit der Regel stempel_mitternacht an diesem Tag,
    gleich für die Blockliste und das einzelne Kommen–Gehen des Formulars."""
    return gehen < regeln.TAG_MIN or ueber_mitternacht(tag)


def beginn_korrigieren(db, jetzt: datetime, beginn) -> dict:
    """Setzt nur den Beginn der laufenden Uhr auf die Uhrzeit „beginn“ (hh:mm) am Tag ihres Beginns, früher oder später; der Ort bleibt.
    Nur, wenn die Uhr heute gestartet wurde, außer die Regel stempel_mitternacht ist an; ein Beginn an einem künftigen Tag (Uhr von einem Gerät mit
    falschem Datum) kommt auf heute. Nie in der Zukunft (bis ZUKUNFT_TOLERANZ gilt jetzt),
    nie überschneidend mit schon gebuchter Zeit des Tages. Rückgabe: neuer Zustand wie status. Fehler: StempelFehler (die Uhr bleibt, wie sie war)."""
    s = db.stempel_lesen()
    if not s:
        raise StempelFehler("Es läuft keine Zeit")
    alt = _angleichen(s["start"], jetzt)
    if alt.date() < jetzt.date() and not ueber_mitternacht(jetzt.date()):
        raise StempelFehler(NUR_HEUTE)
    if beginn is None or (isinstance(beginn, str) and not beginn.strip()):
        raise StempelFehler(BEGINN_FEHLT)
    if not isinstance(beginn, str) or len(beginn.strip()) > ZEIT_TEXT_MAX:
        raise StempelFehler(BEGINN_FORMAT)
    try:
        b = _uhrzeit(beginn, alt, jetzt)
        if alt.date() > jetzt.date() and b - jetzt > ZUKUNFT_TOLERANZ:      # kurz vor Mitternacht meint „00:01“ gleich, nicht den Anfang von heute
            b = _uhrzeit(beginn, jetzt, jetzt)
        b = _nicht_in_der_zukunft(b, jetzt)
    except konfig.Meldung as e:
        raise StempelFehler(str(e))
    ohne_ueberschneidung(db, b.date(), b, jetzt)
    if b.tzinfo is None and s["start"].tzinfo:              # Wanduhr der Zone, in der die Uhr gebucht wurde (jetzt): die Uhr behält ihre Zone
        b = b.replace(tzinfo=s["start"].tzinfo)
    db.stempel_setzen(s["art"], b)
    return status(db, jetzt)


def _gebucht(db, tag: date) -> list:
    """Schon gebuchte Spannen des Tages als [(kommen, gehen)] in Minuten ab Mitternacht: die gemerkten Einträge mit Uhrzeit, dazu Kommen und Gehen
    des Tages, wenn er keine gemerkten Einträge hat oder Stunden ohne Uhrzeit darin (HO und Büro in einer Spanne: wo sie liegen, ist offen);
    ein Tag ohne Uhrzeit hat keine Spanne."""
    t = _tag_von(db, tag)
    liste = eintraege(db, t)
    mit = [(e[1], e[2]) for e in liste if e[1] != OHNE]
    spanne = t is not None and t.kommen >= 0 and (not liste or len(mit) < len(liste))
    return mit + [_tag_spanne(t)] if spanne else mit


def _tag_spanne(t) -> tuple:
    """(Kommen, Gehen) des gespeicherten Tages t (Wanduhr) auf der Achse: der erste Durchlauf (auf_achse); Gehen im zweiten, wenn erst er zur
    Arbeitszeit samt Pause passt (Tageszeile über die Herbst-Umstellung, _in_wanduhr) oder der erste nicht nach dem Kommen läge."""
    k, g = auf_achse(t.datum, t.kommen), auf_achse(t.datum, t.gehen)
    zweiter = auf_achse(t.datum, t.gehen, zweiter=True)
    if zweiter != g and (g <= k or (g - k - t.pause != t.ho + t.dst and zweiter - k - t.pause == t.ho + t.dst)):
        return k, zweiter
    return k, g


def _gebucht_um(db, tag: date) -> list:
    """Gebuchte Spannen des Tages und der Nachbartage (über Mitternacht reichende Einträge), in echten Minuten ab Mitternacht des Tages."""
    versatz = {-1: -tageslaenge(tag - timedelta(days=1)), 0: 0, 1: tageslaenge(tag)}
    return [(k + versatz[v], g + versatz[v]) for v in (-1, 0, 1) for k, g in _gebucht(db, tag + timedelta(days=v))]


def _schnitt(spannen: list, von: int, bis: int):
    """Erste Spanne (kommen, gehen), die von–bis schneidet (Berühren an der Kante zählt nicht), sonst None."""
    return next(((k, g) for k, g in spannen if k < bis and von < g), None)


def _uhr_text(tag: date, m: int) -> str:
    """Echte Minute m der Achse des Tages tag (auch im Nachbartag) als Uhrzeit hh:mm der Wanduhr."""
    return fmt_hhmm(_wand(tag, m) % regeln.TAG_MIN)


def _frei_von_gebuchtem(db, tag: date, von: int, bis: int, meldung: str) -> None:
    """StempelFehler mit meldung (Platzhalter von, bis), wenn von–bis (Minuten ab Mitternacht des Tages) gebuchte Zeit schneidet."""
    treffer = _schnitt(_gebucht_um(db, tag), von, bis)
    if treffer:
        raise StempelFehler(meldung.format(von=_uhr_text(tag, treffer[0]), bis=_uhr_text(tag, treffer[1])))


def ohne_ueberschneidung(db, tag: date, beginn: datetime, jetzt: datetime) -> None:
    """StempelFehler, wenn die laufende Zeit von beginn bis jetzt eine gebuchte Spanne des Tages schneidet (Berühren ist erlaubt)."""
    _frei_von_gebuchtem(db, tag, *_am_tag(tag, beginn, _angleichen(jetzt, beginn)), UEBERSCHNEIDUNG)


def spannen(liste, kommen: int, gehen: int, tag: date) -> list:
    """Spannen [(kommen, gehen)] eines Tagesstands des Tages tag für neben_der_uhr, auf der Achse: die Einträge mit Uhrzeit (wie eintraege sie
    liefert), ohne Einträge Kommen bis Gehen des Tages (Wanduhr), ohne Uhrzeit keine."""
    if liste:
        return [(e[1], e[2]) for e in liste if e[1] != OHNE]
    return [(auf_achse(tag, kommen), auf_achse(tag, gehen))] if kommen >= 0 else []


def neben_der_uhr(db, tag: date, spannen: list, jetzt: datetime) -> None:
    """Für jeden Weg, der einen Tag schreibt (Speichern, Sammel-Import, Papierkorb, Rückgängig): StempelFehler (LAUFENDE_UHR), wenn eine Spanne
    [(kommen, gehen)] des Tages tag die laufende Uhr von ihrem Beginn bis jetzt schneidet (sonst zählte „Gehen“ die Zeit doppelt); Berühren ist
    erlaubt. jetzt mit oder ohne Versatz. Ohne laufende Uhr nichts."""
    treffer = uhr_schnitt(db, tag, spannen, jetzt)
    if treffer:
        raise StempelFehler(LAUFENDE_UHR.format(**treffer))


def uhr_schnitt(db, tag: date, spannen: list, jetzt: datetime) -> dict:
    """Gemeinsame Prüfung aller Wege (Speichern, Import, Papierkorb, Rückgängig, Daten prüfen, Zu tun): die erste Spanne [(kommen, gehen)] des
    Tages tag, die die laufende Uhr von ihrem Beginn bis jetzt schneidet, als {"von", "bis", "beginn"} (hh:mm der Wanduhr, Platzhalter von
    LAUFENDE_UHR); leer ohne Uhr oder ohne Schnitt (Berühren ist erlaubt). jetzt mit oder ohne Versatz."""
    s = db.stempel_lesen()
    if not s:
        return {}
    jetzt = jetzt_der_uhr(db, jetzt) if _fremd(s["start"]) else jetzt      # die Wege ohne Route (Speichern, Papierkorb …) geben die Ortszeit oder die Weltzeit
    beginn = _angleichen(s["start"], jetzt)
    von, bis = _am_tag(tag, beginn, _angleichen(jetzt, beginn))   # jetzt kann in Weltzeit kommen (Rückgängig): die Achse zählt den Zeitpunkt
    treffer = _schnitt(spannen, von, bis)
    if not treffer:
        return {}
    return {"von": _uhr_text(tag, treffer[0]), "bis": _uhr_text(tag, treffer[1]), "beginn": beginn.strftime("%H:%M")}


def _ortstag(t: datetime) -> date:
    """Kalendertag von t in Ortszeit (mit Versatz umgerechnet, ohne Versatz wie er ist)."""
    return (t.astimezone() if t.tzinfo else t).date()


def tage_an_der_uhr(db, jetzt: datetime) -> list:
    """Gespeicherte Tage, deren Einträge die laufende Uhr bis jetzt schneiden (Synchronisieren übernimmt sie, Entscheidung des Entwicklers
    08.12.2026): [(Datum, Treffer aus uhr_schnitt)] nach Datum. Geprüft werden der Tag vor dem Beginn (Gehen nach Mitternacht) bis zum Tag von jetzt
    in Ortszeit (Db.uhr liefert Weltzeit) oder in der Wanduhr der Uhr, wenn die dem Rechenkern voraus ist (Uhr aus einer östlichen Zone). Ohne laufende Uhr leer."""
    s = db.stempel_lesen()
    if not s:
        return []
    jetzt = jetzt.astimezone() if jetzt.tzinfo else jetzt
    erster = _ortstag(s["start"]) - timedelta(days=1)
    letzter = max(erster, _ortstag(jetzt), jetzt_der_uhr(db, jetzt).date())
    tage = {t.datum: t for j in range(erster.year, letzter.year + 1) for t in db.tage(j)}
    r = []
    for n in range((letzter - erster).days + 1):
        t = tage.get(erster + timedelta(days=n))
        treffer = t and uhr_schnitt(db, t.datum, spannen(eintraege(db, t), t.kommen, t.gehen, t.datum), jetzt)
        if treffer:
            r.append((t.datum, treffer))
    return r


def _am_tag(tag: date, beginn: datetime, ende: datetime) -> tuple:
    """(kommen, gehen) als echte Minuten ab Mitternacht des Tages tag (_achse; Gehen nach Mitternacht über der Tageslänge). An Tagen ohne
    Zeitumstellung die Wanduhr-Minuten; über die Umstellung bleibt jeder Zeitpunkt, wo er war (Herbst 00:30 Sommerzeit = 30, 02:30 Winterzeit = 210),
    die Regelarbeitszeit kommt über achse_von auf dieselbe Achse. Sekunden fallen weg (K4)."""
    return _achse(tag, beginn), _achse(tag, ende)


def tageszeiten(liste: list, kapp: dict, spanne: tuple = (), tag: date = None) -> tuple:
    """(Kommen, Gehen, Pause) des Tages aus den gerechneten Einträgen: frühestes Kommen, spätestes Gehen; Pause = was dazwischen weder Arbeit
    noch Kappzeit ist (Lücken, Pausen von Hand, Pflichtpause). spanne (Kommen, Gehen, Wanduhr) eines Tages mit Uhrzeit, dessen Stunden ohne Uhrzeit in der
    Liste stehen (Homeoffice und Büro in einer Spanne), zählt mit. Sonst mit Stunden ohne Uhrzeit oder einer unmöglichen Angabe (Lücke als Pause
    zu lang): ohne Uhrzeit. Mit tag stehen die Einträge auf der Achse des Tages, Kommen und Gehen kommen in der Wanduhr zurück (_in_wanduhr)."""
    mit = [e for e in liste if e[1] != OHNE]
    ohne = len(mit) < len(liste)
    if not liste or (ohne and not spanne):
        return OHNE, OHNE, 0
    rand = ([auf_achse(tag, m) for m in spanne] if tag else list(spanne)) if ohne else []
    k, g = min([e[1] for e in mit] + rand[:1]), max([e[2] for e in mit] + rand[1:])
    pause = g - k - sum(e[4] for e in liste) - sum(kapp.values())
    if not regeln.uhrzeiten_gueltig(k, g, pause):
        return OHNE, OHNE, 0
    return _in_wanduhr(tag, k, g, pause) if tag else (k, g, pause)


def _in_wanduhr(tag: date, k: int, g: int, pause: int) -> tuple:
    """(Kommen, Gehen, Pause) des Tages von der Achse in die Wanduhr (_wand), die Pause in echten Minuten (Herbst 00:30–02:30 mit 180 Minuten
    Arbeit: Pause 0). Ohne Uhrzeit nur, wenn die Wanduhr dabei rückwärts liefe (Gehen nicht nach Kommen, etwa 02:45 Sommerzeit bis 02:15
    Winterzeit): Das kann die Tageszeile auf keinem Gerät tragen (regeln.uhrzeiten_gueltig, auch im Synchronisieren); die Einträge zeigen es."""
    wk, wg = _wand(tag, k), _wand(tag, g)
    return (wk, wg, pause) if regeln.uhrzeiten_gueltig(wk, wg, pause) else (OHNE, OHNE, 0)


def spanne_beides(alt) -> tuple:
    """(Kommen, Gehen) eines Tages mit Homeoffice und Büro in einer Spanne (tageszeiten, Argument spanne), sonst (); ein Tag mit Uhrzeit an nur
    einem Ort bleibt ohne (K4 streng: passt er nicht als Eintrag, ist er Stunden ohne Uhrzeit)."""
    return (alt.kommen, alt.gehen) if alt and alt.kommen >= 0 and alt.ho and alt.dst else ()


def _bisher(db, alt) -> list:
    """Einträge des Tages alt, an die „Gehen“ anhängt (bestand); ein Tag mit Uhrzeit an beiden Orten ohne gemerkte Liste zählt je Ort als
    Stunden ohne Uhrzeit."""
    return bestand(db, alt) or ([[o, OHNE, OHNE, 0, m] for o, m in zip(ORTE, (alt.ho, alt.dst)) if m] if alt else [])


def _je_ort(liste: list) -> tuple:
    """(HO-Minuten, Büro-Minuten) der Einträge."""
    return tuple(sum(e[4] for e in liste if e[0] == o) for o in ORTE)


def tag_pruefen(tag: date, minuten: int, freigabe) -> None:
    """Grenzen eines Tages nach der Tagesrechnung: höchstens 24 Stunden, über der Grenze ohne Freigabe nur, was die Kappzeit nicht kürzt
    (regeln.zehn_stunden_fehler). Fehler: StempelFehler."""
    if minuten > regeln.TAG_MIN:
        raise StempelFehler(f"{regeln.TAG_VOLL}; das wären {fmt_hhmm(minuten)}. Ende oder Pause korrigieren.")
    if regeln.zehn_stunden_fehler(tag, minuten, freigabe):
        raise StempelFehler(ueber_grenze_text(tag, minuten))


def ueber_grenze_text(tag: date, minuten: int) -> str:
    """Meldung für minuten über der Tagesgrenze am Tag tag ohne Freigabe; Grenze und Haken wie die Einstellung des Tages
    (ganze Stunden „9“, sonst „9:30“, wie der Haken der Freigabe)."""
    grenze = regeln.tagesgrenze(tag)
    stunden = f"{grenze // 60}:{grenze % 60:02d}" if grenze % 60 else str(grenze // 60)
    return UEBER_GRENZE.format(grenze=stunden, ist=fmt_hhmm(minuten))


def _uhr_voraus(beginn: datetime, jetzt: datetime, ende: str) -> bool:
    """Beginnt die Uhr bis ZUKUNFT_TOLERANZ nach jetzt (die Uhren zweier Geräte weichen ab), und ist ende leer oder eine Uhrzeit höchstens so weit
    vor dem Beginn? Die Knöpfe „Gehen“ und „Pause“ schicken die Uhrzeit ihres Geräts immer mit. Um Mitternacht zählt ende am Tag von jetzt oder
    des Beginns. Fehler: konfig.Meldung bei unlesbarem ende."""
    null = timedelta(0)
    if not null < beginn - jetzt <= ZUKUNFT_TOLERANZ:
        return False
    return not ende or any(null <= beginn - _uhrzeit(ende, tag, jetzt) <= ZUKUNFT_TOLERANZ for tag in (jetzt, beginn))


def stop(db, jetzt: datetime, ende: str = "", pause_min=None, art: str = "", freigabe: bool = False, ende_min=None, als_pause: bool = False) -> dict:
    """Beendet die Uhr und bucht die Zeit auf den Tag des Beginns (Ende, Pause von Hand in Minuten, Art und Freigabe sind optional); „Pause“ an
    der Stempeluhr ist dasselbe Gehen. pause_min None = Pflichtpause nach Regel, 0 = keine Pflichtpause für diesen Eintrag (hand_eintrag). Der ganze Tag wird neu gerechnet (regeln.tag_rechnen: Kappzeit, Pflichtpause vom letzten Eintrag rückwärts).
    Gibt den Zustand mit dem Zuwachs des Tagesist (gebucht_min), der Pause des Tages (pause_min), dem gebuchten Ende (ende, ISO) und „leer“ (Kommen
    und Gehen in derselben Minute oder Beginn bis ZUKUNFT_TOLERANZ nach jetzt: nichts gebucht) zurück; StempelFehler
    bei Beginn an einem künftigen Tag, Ende in der Zukunft, negativer Zeit, mehr als 24 Stunden am Tag oder über der Grenze ohne Freigabe (tag_pruefen). ende_min (echte Minuten nach dem Beginn, vom
    Vorschlag „Gehen vergessen?“) wählt bei einer doppelten Uhrzeit den Durchlauf, nur wenn er genau die Uhrzeit ende ergibt (_ende_genau).
    als_pause (Knopf „Pause“): merkt die Pause für „Weiter“ (pause_merken); gebucht wird dasselbe."""
    s = db.stempel_lesen()
    if not s:
        raise StempelFehler("Es läuft keine Zeit")
    ende = (ende or "").strip()
    beginn = _angleichen(s["start"], jetzt)
    frueher = beginn.date() != jetzt.date()
    mitternacht = ueber_mitternacht(jetzt.date())
    try:
        voraus = _uhr_voraus(beginn, jetzt, ende)
    except konfig.Meldung as ex:
        raise StempelFehler(str(ex))
    if beginn.date() > jetzt.date() and beginn - jetzt > ZUKUNFT_TOLERANZ:     # hier hilft kein Ende, nur ein anderer Beginn
        raise StempelFehler(BEGINN_KUENFTIG.format(tag=beginn.strftime("%d.%m.%Y")))
    if voraus:
        ende = ""                                   # Gehen gilt dann zur Minute des Beginns
    if not ende and frueher and not voraus and (not mitternacht or jetzt - beginn > timedelta(minutes=regeln.MAX_TAG_MIN)):     # „Gehen“ vergessen: nie die Nacht mitbuchen
        raise StempelFehler(f"Die Zeit läuft seit dem {beginn.strftime('%d.%m.%Y, %H:%M')} Uhr. Bitte das Ende als Uhrzeit eintragen oder die Zeit verwerfen.")
    try:
        e = _uhrzeit(ende, beginn, jetzt) if ende else beginn if voraus else jetzt.replace(second=0, microsecond=0)   # Minute des Gehens (K4); ein Ende von Hand gilt für den Tag des Beginns …
        if ende and e < beginn and frueher:
            if not mitternacht:
                raise StempelFehler(ENDE_AM_STARTTAG)
            e = _uhrzeit(ende, beginn + timedelta(days=1), jetzt)      # … oder, nach Mitternacht, für den Tag danach (Versatz dieses Tages)
    except konfig.Meldung as ex:
        raise StempelFehler(str(ex))
    if ende:
        e = _ende_genau(beginn, e, ende_min) or e
    if e - jetzt > ZUKUNFT_TOLERANZ:                # bis 3 Minuten voraus gilt das Ende so, wie es im Feld steht (Uhren weichen ab, „gleich 12:00“)
        raise StempelFehler("Das Ende liegt in der Zukunft")
    if e < beginn:
        raise StempelFehler("Das Ende liegt vor dem Beginn")
    hand = pause_min or 0
    if not 0 <= hand <= regeln.PAUSE_HAND_MAX_MIN:
        raise StempelFehler(f"Pause: 0 bis {regeln.PAUSE_HAND_MAX_MIN} Minuten")
    tag = beginn.date()
    k, g = _am_tag(tag, beginn, e)
    if hand > g - k:
        raise StempelFehler(PAUSE_ZU_LANG)
    art = art or s["art"]
    if art not in ORTE:
        raise StempelFehler("Art muss „ho“ oder „dst“ sein")
    if k == g:
        return _nichts_gebucht(db, jetzt, tag, e)
    _frei_von_gebuchtem(db, tag, k, g, GEHEN_UEBERSCHNEIDUNG)     # sonst zählte die Zeit doppelt (Endprüfung 26.11.2026)
    alt = _tag_von(db, tag)
    frei = bool(freigabe or (alt and alt.freigabe))
    liste, kapp = regeln.tag_rechnen(_bisher(db, alt) + [[art, k, g, hand_eintrag(pause_min), 0]], tag, frei, achse_von(tag))
    ho, dst = _je_ort(liste)
    tag_pruefen(tag, ho + dst, frei)
    kommen, gehen, pause = tageszeiten(liste, kapp, spanne_beides(alt), tag)
    db.tag_setzen(tag, ho, dst, alt.art if alt else "", alt.notiz if alt else "", alt.konto if alt else 0, alt.attest if alt else "", 1 if frei else 0,
                  kommen, gehen, pause, meta=(EINTRAEGE_META.format(tag.isoformat()), liste_text(tag, liste)), befreit=alt.befreit if alt else 0, uhr_beenden=True)
    if als_pause:
        pause_merken(db, tag, e, art, liste)
    r = status(db, jetzt)
    zuwachs = ho + dst - (alt.ho + alt.dst if alt else 0)
    r.update({"pause_min": pause, "gebucht_min": zuwachs, "gebucht": fmt_hhmm(zuwachs), "gebucht_datum": tag.isoformat(),
              "ende": e.isoformat(timespec="seconds"), "leer": False})
    return r


def pause_merken(db, tag: date, e: datetime, art: str, liste: list) -> None:
    """Merkt die eben gebuchte Pause (Tag des Beginns, Wanduhr des Endes e, Ort) mit dem spätesten Ende der Einträge des Tages; ersetzt eine ältere."""
    bis = max(x[2] for x in liste)
    db.meta_setzen(PAUSE_META, json.dumps({"datum": tag.isoformat(), "seit": e.strftime("%H:%M"), "art": art, "bis": bis}))


def _pause_offen(db) -> dict:
    """{"pause": {datum, seit, art}} für GET /api/stempel ohne laufende Uhr, wenn die gemerkte Pause noch offen ist: Das späteste Ende der Einträge
    ihres Tages ist noch ihr Ende (nichts danach gebucht, kein Rückgängig, keine Änderung von Hand). Sonst und bei kaputtem Merker {}; nie ein Fehler."""
    try:
        p = json.loads(db.meta_lesen(PAUSE_META, "") or "null")
        d = date.fromisoformat(p["datum"])
    except (ValueError, RecursionError, TypeError, KeyError):
        return {}
    if p.get("art") not in ORTE or type(p.get("bis")) is not int or not isinstance(p.get("seit"), str) or not UHRZEIT_TEXT.fullmatch(p["seit"]):
        return {}
    liste = eintraege(db, _tag_von(db, d))
    if not liste or max(x[2] for x in liste) != p["bis"]:
        return {}
    return {"pause": {"datum": d.isoformat(), "seit": p["seit"], "art": p["art"]}}


def hand_eintrag(pause) -> int:
    """Pause von Hand eines Eintrags aus einer Eingabe in Minuten (geprüft): None (leer) = 0, die Pflichtpause gilt; ausdrücklich 0 = regeln.PAUSE_AUS
    (Entscheidung des Entwicklers 02.12.2026)."""
    return regeln.PAUSE_AUS if pause == 0 else pause or 0


def _nichts_gebucht(db, jetzt: datetime, tag: date, e: datetime) -> dict:
    """Kommen und Gehen in derselben Minute (Abnahme 30.11.2026): hält die Uhr an, ohne den Tag anzufassen (kein leerer Eintrag von–bis gleich).
    Rückgabe wie stop mit gebucht_min 0 und „leer“ True. Eine gemerkte Pause gilt mit diesem Gehen als beendet (sonst fragt die Stempeluhr
    später „Pause nicht beendet“)."""
    db.stempel_loeschen()
    db.meta_loeschen(PAUSE_META)
    r = status(db, jetzt)
    r.update({"pause_min": 0, "gebucht_min": 0, "gebucht": fmt_hhmm(0), "gebucht_datum": tag.isoformat(),
              "ende": e.isoformat(timespec="seconds"), "leer": True})
    return r


def _ende_genau(beginn: datetime, e: datetime, ende_min):
    """Zeitpunkt ende_min echte Minuten nach dem Beginn, wenn er in der Wanduhr (Datum und Uhrzeit) genau das Ende e zeigt, das aus der Uhrzeit
    von Hand gelesen ist; sonst None (dann gilt e). So bucht der Vorschlag den Durchlauf der doppelten Stunde, den er meint, und nie einen
    anderen Tag. ende_min nur als ganze Zahl 0 bis regeln.GEHEN_MAX_MIN."""
    if beginn.tzinfo is None or type(ende_min) is not int or not 0 <= ende_min <= regeln.GEHEN_MAX_MIN:
        return None
    t = _spaeter(beginn.replace(second=0, microsecond=0), ende_min)
    return t if t.replace(tzinfo=None) == e.replace(tzinfo=None, fold=0) else None


def verwerfen(db, jetzt: datetime) -> dict:
    """Wirft die laufende Zeit weg, ohne zu buchen, und gibt den Zustand zurück."""
    db.stempel_loeschen()
    return status(db, jetzt)


def _eintrag_gueltig(e, grenze: int = regeln.GEHEN_MAX_MIN) -> bool:
    """Ein Eintrag auf der Achse [art, kommen, gehen, pause, minuten] (gelesen): Ort HO oder Büro, ganze Minuten in den Grenzen des Tages
    (Gehen bis grenze: regeln.GEHEN_MAX_MIN auf der Achse des Tages, _gehen_grenze); ohne Uhrzeit genau [Ort, OHNE, OHNE, 0, Minuten] mit
    1 bis regeln.TAG_MIN Minuten. Pause von Hand 0 bis regeln.PAUSE_HAND_MAX_MIN oder regeln.PAUSE_AUS (nur mit Uhrzeit)."""
    if not (isinstance(e, list) and len(e) == 5 and e[0] in ORTE and all(type(x) is int for x in e[1:])):
        return False
    if e[1] == OHNE:
        return e[2] == OHNE and e[3] == 0 and 0 < e[4] <= regeln.TAG_MIN
    hand_ok = e[3] == regeln.PAUSE_AUS or 0 <= e[3] <= regeln.PAUSE_HAND_MAX_MIN
    return 0 <= e[1] <= e[2] <= grenze and hand_ok and 0 <= e[4] <= e[2] - e[1] + 1


def _gehen_grenze(tag: date) -> int:
    """Spätestes Gehen (regeln.GEHEN_MAX_MIN, Wanduhr) auf der Achse des Tages tag (Zeitumstellung am Tag oder am Tag danach)."""
    return auf_achse(tag, regeln.GEHEN_MAX_MIN)


def _eintrag_gelesen(tag: date, e):
    """Gespeicherter Eintrag des Tages tag -> Eintrag auf der Achse: mit 6. Feld ECHT schon in echten Minuten, sonst (alte Fassungen, fünf Felder)
    in der Wanduhr, die doppelte Stunde im ersten Durchlauf (auf_achse). Ein Wert anderer Form bleibt, wie er ist (_eintrag_gueltig lehnt ihn ab)."""
    if not (isinstance(e, list) and len(e) in (5, 6) and all(type(x) is int for x in e[1:])):
        return e
    if len(e) == 6:
        return e[:5] if e[5] == ECHT else e
    return e if e[1] == OHNE else [e[0], auf_achse(tag, e[1]), auf_achse(tag, e[2]), *e[3:]]


def gelesen(tag: date, liste: list) -> list:
    """Gespeicherte Einträge des Tages tag (Liste aus meta, Papierkorb oder Synchronisieren) auf der Achse (_eintrag_gelesen)."""
    return [_eintrag_gelesen(tag, e) for e in liste]


def liste_text(tag: date, liste: list) -> str:
    """Einträge des Tages tag auf der Achse als gespeicherter Text: springt die Wanduhr bis zum spätesten Gehen (wandsprung: Tag der Zeitumstellung
    und Tag davor, dessen Einträge über Mitternacht in echten Minuten stehen) mit dem Merkmal ECHT je Eintrag mit Uhrzeit, sonst wie alte Fassungen
    (fünf Felder, Wanduhr = Achse); so lesen ältere Geräte jeden anderen Tag unverändert."""
    if not wandsprung(tag):
        return json.dumps(liste)
    return json.dumps([list(e[:5]) + [ECHT] if e[1] != OHNE else e for e in liste])


def _passt(liste: list, t) -> bool:
    """Ergeben die Einträge genau den gespeicherten Tag t (frühestes Kommen, spätestes Gehen, Minuten je Ort)? Ohne Uhrzeit (Lücke als Pause
    zu lang, etwa über Mitternacht, oder Stunden ohne Uhrzeit dabei) zählen nur die Minuten je Ort."""
    grenze = _gehen_grenze(t.datum)
    return (bool(liste) and all(_eintrag_gueltig(e, grenze) for e in liste)
            and (t.kommen < 0 or _in_der_spanne(liste, _tag_spanne(t)) or _in_der_wanduhr(liste, t))
            and all(sum(e[4] for e in liste if e[0] == o) == m for o, m in zip(ORTE, (t.ho, t.dst))))


def _in_der_wanduhr(liste: list, t) -> bool:
    """Zeigen frühestes Kommen und spätestes Gehen der Einträge (alle mit Uhrzeit, Achse) in der Wanduhr genau Kommen–Gehen des Tages t?
    So passt die Tageszeile, die tageszeiten über die Zeitumstellung schreibt, auch dort, wo die Wanduhr allein mehrdeutig ist."""
    mit = [e for e in liste if e[1] != OHNE]
    return bool(mit) and len(mit) == len(liste) and (_wand(t.datum, min(e[1] for e in mit)), _wand(t.datum, max(e[2] for e in mit))) == (t.kommen, t.gehen)


def _in_der_spanne(liste: list, spanne: tuple) -> bool:
    """Passen die Einträge zu Kommen–Gehen spanne des Tages (auf der Achse, _tag_spanne)? Ohne Stunden ohne Uhrzeit genau (frühestes Kommen,
    spätestes Gehen); mit ihnen (Homeoffice und Büro in einer Spanne, danach gestempelt) liegt mindestens ein Eintrag mit Uhrzeit darin, und alle
    mit Uhrzeit liegen in Kommen–Gehen."""
    mit = [e for e in liste if e[1] != OHNE]
    kommen, gehen = spanne
    if len(mit) == len(liste):
        return (min(e[1] for e in mit), max(e[2] for e in mit)) == (kommen, gehen)
    return bool(mit) and kommen <= min(e[1] for e in mit) and max(e[2] for e in mit) <= gehen


def eintraege(db, t) -> list:
    """Die gemerkten Einträge des Tages t (regeln.Tag oder None), soweit sie zu ihm passen: der längste passende Anfang der Liste.
    So fällt nach Rückgängig des letzten „Gehen“ nur dieser Eintrag weg; nach einer Änderung von Hand, einem Sync oder bei einem kaputten
    Wert passt nichts mehr, und der Tag hat keine Einträge (die Seite zeigt dann die eine Zeile wie bisher). Nie ein Fehler."""
    if t is None:
        return []
    try:
        liste = json.loads(db.meta_lesen(EINTRAEGE_META.format(t.datum.isoformat()), "[]"))
    except (ValueError, RecursionError):
        return []
    if not isinstance(liste, list) or len(liste) > EINTRAEGE_MAX:
        return []
    liste = gelesen(t.datum, liste)
    return next((liste[:n] for n in range(len(liste), 0, -1) if _passt(liste[:n], t)), [])


def _aus_dem_tag(t) -> list:
    """Ein Tag mit Kommen–Gehen an genau einem Ort (von Hand gespeichert, ohne gemerkte Liste) als ein Eintrag [art, kommen, gehen, pause, minuten].
    Ohne Uhrzeit, mit Homeoffice und Büro in einer Spanne oder mit Werten, die kein gültiger Eintrag sind (Pause samt Lücke alter Fassungen): keiner.
    Pause −1 eines Tages vor regeln.KAPPZEIT_AB (gerundete Minute alter Fassungen) gilt als 0 (K4c), danach ist sie ungültig (kein regeln.PAUSE_AUS).
    Die Pause von Hand des Eintrags kommt aus _hand_aus_dem_tag."""
    if t is None or t.kommen < 0 or (t.ho and t.dst) or not t.ho + t.dst:
        return []
    alt_gerundet = t.pause == -1 and t.datum < regeln.KAPPZEIT_AB       # K4c: alte Fassungen rundeten auf Minuten, Pause −1 war geduldet; ab KAPPZEIT_AB streng (K4)
    if t.pause < 0 and not alt_gerundet:
        return []
    e = [ORTE[0] if t.ho else ORTE[1], *_tag_spanne(t), 0 if alt_gerundet else t.pause, t.ho + t.dst]
    if not _eintrag_gueltig(e, _gehen_grenze(t.datum)):
        return []
    e[3] = _hand_aus_dem_tag(t, e)
    return [e]


def _hand_aus_dem_tag(t, e: list) -> int:
    """Pause von Hand des Eintrags e eines Tages t ohne gemerkte Liste; die Tageszeile trägt nur die ganze Pause. Ergibt die Tagesrechnung mit leerer
    Pause genau die Minuten des Tages, war sie die Pflichtpause: 0 (sonst würde sie beim nächsten Gehen zur Pause von Hand, und die Lücke dazwischen
    zählte nicht an). Eine 0 ist ausdrücklich (regeln.PAUSE_AUS), wenn die Minuten genau ohne Pflichtpause herauskommen; sonst (Minuten von Hand,
    Import, alte Fassungen) bleibt jeder Wert, wie er ist."""
    netto = lambda hand: regeln.tag_rechnen([[*e[:3], hand, 0]], t.datum, t.freigabe, achse_von(t.datum))[0][0][4]   # noqa: E731
    if netto(0) == t.ho + t.dst:
        return 0
    return regeln.PAUSE_AUS if e[3] == 0 and netto(regeln.PAUSE_AUS) == t.ho + t.dst else e[3]


def einzeln(db, t) -> list:
    """Die Einträge des Tages t: die gemerkten (eintraege), sonst der Tag selbst als ein Eintrag (_aus_dem_tag). So hängt „Gehen“ an ein von Hand
    gespeichertes Kommen–Gehen einen zweiten Eintrag an, statt beide zu verschmelzen (Meldung vom 25.11.2026)."""
    return eintraege(db, t) or _aus_dem_tag(t)


def _ohne_uhrzeit(t) -> list:
    """Stunden eines Tages ohne Uhrzeit als Einträge ohne Uhrzeit, je Ort einer; ein Tag mit Uhrzeit oder ohne Stunden: keiner."""
    if t is None or t.kommen >= 0:
        return []
    return [[o, OHNE, OHNE, 0, m] for o, m in zip(ORTE, (t.ho, t.dst)) if m]


def bestand(db, t) -> list:
    """Alle Einträge des Tages t, an die „Gehen“ anhängt und die die Seite Tag einzeln zeigt: einzeln, sonst die Stunden ohne Uhrzeit (_ohne_uhrzeit)."""
    return einzeln(db, t) or _ohne_uhrzeit(t)


def liste_text_gueltig(v) -> bool:
    """Wert der Einträge eines Tages aus Synchronisieren oder Sicherung: Text bis EINTRAEGE_TEXT_MAX Zeichen. Den Inhalt prüft eintraege beim Lesen
    (ein kaputter Wert gibt dort keine Einträge), damit ein Gerät mit einem alten, ungültigen Wert das Synchronisieren der anderen nicht blockiert."""
    return isinstance(v, str) and len(v) <= EINTRAEGE_TEXT_MAX


def uhr_text(uhr: dict) -> str:
    """Die Uhr {art, start} als Wert des Sync-Satzes UHR_META bzw. VERWORFEN_META: JSON, Beginn ISO ohne Sekunden (mit Versatz, wenn er einen hat)."""
    return json.dumps({"art": uhr["art"], "start": uhr["start"].replace(second=0, microsecond=0).isoformat(timespec="minutes")}, sort_keys=True)


def neue_kennung() -> str:
    """Zufällige Kennung einer neuen Uhr (beim Kommen), KENNUNG_BYTES als Kleinbuchstaben-Hex."""
    return secrets.token_hex(KENNUNG_BYTES)


def satz_text(uhr, kennung: str) -> str:
    """Wert des Sync-Satzes UHR_META: die Uhr {art, start} mit ihrer Kennung, ohne Uhr (None) der Stopp {beendet: kennung} für die Uhr mit dieser Kennung."""
    if uhr is None:
        return json.dumps({BEENDET_FELD: kennung})
    return json.dumps({**json.loads(uhr_text(uhr)), KENNUNG_FELD: kennung}, sort_keys=True)


def satz_lesen(v) -> tuple:
    """Wert von UHR_META -> (Uhr {art, start} oder None, Kennung oder None). Ein Stopp gibt (None, Kennung), eine Uhr ohne Kennung (Uhr, None),
    ein fehlender oder ungültiger Wert (satz_gueltig) (None, None)."""
    if not satz_gueltig(v):
        return None, None
    d = json.loads(v)
    if BEENDET_FELD in d:
        return None, d[BEENDET_FELD]
    return {"art": d["art"], "start": datetime.fromisoformat(d["start"])}, d.get(KENNUNG_FELD)


def satz_gueltig(v) -> bool:
    """Wert von UHR_META aus dem Synchronisieren: Uhr wie uhr_text_gueltig, mit Kennung genau {art, start, kennung}, oder Stopp genau {beendet};
    Kennung genau 16 Hexzeichen in Kleinbuchstaben. Keine weiteren Felder, höchstens SATZ_TEXT_MAX Zeichen."""
    try:
        d = json.loads(v) if isinstance(v, str) and len(v) <= SATZ_TEXT_MAX else None
    except (ValueError, RecursionError):
        return False
    if not isinstance(d, dict):
        return False
    if d.keys() == {BEENDET_FELD}:
        return _kennung_gueltig(d[BEENDET_FELD])
    if d.keys() == UHR_FELDER | {KENNUNG_FELD}:
        return _kennung_gueltig(d[KENNUNG_FELD]) and uhr_text_gueltig(json.dumps({k: d[k] for k in UHR_FELDER}))
    return uhr_text_gueltig(v)


def _kennung_gueltig(k) -> bool:
    """Ist k eine Kennung wie neue_kennung (Text, genau 16 Hexzeichen in Kleinbuchstaben)?"""
    return isinstance(k, str) and KENNUNG_TEXT.fullmatch(k) is not None


def uhr_text_gueltig(v) -> bool:
    """Wert einer Uhr aus dem Synchronisieren: JSON genau {art, start}, Ort HO oder Büro, Beginn „JJJJ-MM-TTThh:mm“ (mit oder ohne Versatz) 1970 bis 2200."""
    try:
        d = json.loads(v) if isinstance(v, str) and len(v) <= UHR_TEXT_MAX else None
        if not isinstance(d, dict) or d.keys() != UHR_FELDER or d["art"] not in ORTE or not isinstance(d["start"], str) or not UHR_START.fullmatch(d["start"]):
            return False
        b = datetime.fromisoformat(d["start"])
    except (ValueError, RecursionError):
        return False
    return regeln.JAHR_MIN <= b.year <= regeln.JAHR_MAX


def verworfen_text(uhren: list) -> str:
    """Verdrängte Uhren [{art, start, gemeldet}] als Wert von VERWORFEN_META: ohne Doppelte (dieselbe Uhr behält die früheste Meldung, damit
    beide Geräte gleich vereinen), nach Beginn, höchstens VERWORFEN_MAX (die jüngsten)."""
    eindeutig = {}
    for u in sorted(uhren, key=lambda u: u["gemeldet"], reverse=True):
        eindeutig[uhr_text(u)] = u
    texte = sorted(eindeutig, key=lambda t: (zeitpunkt(eindeutig[t]["start"]), t))[-VERWORFEN_MAX:]
    return "[" + ",".join(_verworfen_eintrag(eindeutig[t]) for t in texte) + "]"


def _verworfen_eintrag(u: dict) -> str:
    """Eine verdrängte Uhr {art, start, gemeldet} als JSON wie uhr_text, dazu die Meldezeit in Weltzeit auf die Sekunde."""
    return json.dumps({**json.loads(uhr_text(u)), "gemeldet": u["gemeldet"].astimezone(timezone.utc).isoformat(timespec="seconds")}, sort_keys=True)


def verworfen_aus_text(v) -> list:
    """Wert von VERWORFEN_META -> [{art, start, gemeldet}], leer, wenn er fehlt oder ungültig ist (verworfen_text_gueltig)."""
    if not verworfen_text_gueltig(v):
        return []
    return [{"art": d["art"], "start": datetime.fromisoformat(d["start"]), "gemeldet": datetime.fromisoformat(d["gemeldet"])} for d in json.loads(v)]


def verworfen_text_gueltig(v) -> bool:
    """Wert von VERWORFEN_META aus dem Synchronisieren: JSON-Liste aus höchstens VERWORFEN_MAX Einträgen, je genau {art, start, gemeldet}:
    Uhr wie uhr_text_gueltig, gemeldet Weltzeit „JJJJ-MM-TTThh:mm:ss+00:00“ 1970 bis 2200."""
    try:
        liste = json.loads(v) if isinstance(v, str) and len(v) <= VERWORFEN_TEXT_MAX else None
    except (ValueError, RecursionError):
        return False
    return isinstance(liste, list) and len(liste) <= VERWORFEN_MAX and all(_verworfen_eintrag_gueltig(d) for d in liste)


def _verworfen_eintrag_gueltig(d) -> bool:
    """Ein Eintrag der Liste VERWORFEN_META: genau VERWORFEN_FELDER, Uhr gültig, Meldezeit in genau dieser Form und im erlaubten Jahr."""
    if not isinstance(d, dict) or d.keys() != VERWORFEN_FELDER or not isinstance(d["gemeldet"], str) or not GEMELDET_TEXT.fullmatch(d["gemeldet"]):
        return False
    try:
        jahr = datetime.fromisoformat(d["gemeldet"]).year
    except ValueError:
        return False
    return regeln.JAHR_MIN <= jahr <= regeln.JAHR_MAX and uhr_text_gueltig(json.dumps({k: d[k] for k in UHR_FELDER}))


def nachgetragen(db, uhr: dict) -> bool:
    """Ist die Zeit der verdrängten Uhr {art, start, gemeldet} nachgetragen? Ja, wenn ein Eintrag genau an ihrem Beginn und Ort beginnt: Dann hat
    ein anderes Gerät genau diese Uhr per Gehen gebucht, auch vor der Meldung (Vorab-Abnahme 16.12.2026: Gehen der Uhr, für die ein drittes Gerät
    gerade entschieden hatte). Sonst muss der Tag des Beginns einen Eintrag haben, der die Minute des Beginns deckt (spannen), und darf nicht vor
    ihrer Meldung zuletzt geändert sein: Eine Buchung von vorher (etwa das Gehen, das die Uhr verdrängt hat) deckt nur den Anfang."""
    tag = _ortstag(uhr["start"])
    t = next((t for t in db.tage(tag.year) if t.datum == tag), None)
    if t is None:
        return False
    m = _achse(tag, uhr["start"])
    if any(e[0] == uhr["art"] and e[1] == m for e in eintraege(db, t) or _aus_dem_tag(t)):
        return True
    geaendert = db.satz_zeit("tag", tag.isoformat())
    if geaendert is None or zeitpunkt(geaendert) < uhr["gemeldet"]:
        return False
    return any(k <= m < g for k, g in spannen(eintraege(db, t), t.kommen, t.gehen, t.datum))


def zeitpunkt(t: datetime) -> datetime:
    """Zeitpunkt zum Vergleichen: ohne Versatz gilt die Ortszeit."""
    return t if t.tzinfo else t.astimezone()


def pause_text_gueltig(v) -> bool:
    """Wert des Pause-Merkers PAUSE_META aus dem Synchronisieren: JSON genau {datum, seit, art, bis}, Datum 1970 bis 2200, seit hh:mm,
    Ort HO oder Büro, bis ganze Minuten 0 bis PAUSE_BIS_MAX."""
    try:
        d = json.loads(v) if isinstance(v, str) and len(v) <= PAUSE_TEXT_MAX else None
        if not isinstance(d, dict) or d.keys() != PAUSE_FELDER or not isinstance(d["datum"], str) or not DATUM_TEXT.fullmatch(d["datum"]):
            return False
        tag = date.fromisoformat(d["datum"])
    except (ValueError, RecursionError):
        return False
    return (regeln.JAHR_MIN <= tag.year <= regeln.JAHR_MAX and isinstance(d["seit"], str) and bool(UHRZEIT_TEXT.fullmatch(d["seit"]))
            and d["art"] in ORTE and type(d["bis"]) is int and 0 <= d["bis"] <= PAUSE_BIS_MAX)


def _block_ohne_uhrzeit(n: int, b: dict) -> list:
    """Block n (ab 1) mit Stunden ohne Uhrzeit {art, dauer hh:mm} -> [art, OHNE, OHNE, 0, Minuten]; StempelFehler mit Blocknummer
    (auch mit Kommen, Gehen oder Pause daneben)."""
    try:
        m = parse_hhmm(b["dauer"]) if isinstance(b["dauer"], str) and not {"kommen", "gehen", "pause"} & b.keys() else None
    except konfig.Meldung:
        m = None
    if not m:
        raise StempelFehler(BLOCK_DAUER.format(n=n))
    return [b["art"], OHNE, OHNE, 0, m]


def _block_lesen(n: int, b, tag: date, frei: list) -> list:
    """Block n (ab 1) des Formulars {art, kommen, gehen, pause} -> Roh-Eintrag auf der Achse [art, kommen, gehen, Pause von Hand (hand_eintrag), 0]
    (_block_auf_achse, frei = noch nicht zugeordnete gespeicherte Einträge); StempelFehler mit Blocknummer. Geprüft wird die echte Dauer ab dem
    Kommen der Wanduhr. Gehen nach Mitternacht (über 23:59) nur mit der Regel stempel_mitternacht, wie bei der Stempeluhr.
    {art, dauer}: Stunden ohne Uhrzeit (_block_ohne_uhrzeit)."""
    if not isinstance(b, dict) or b.get("art") not in ORTE:
        raise StempelFehler(BLOCK_ORT.format(n=n))
    if "dauer" in b:
        return _block_ohne_uhrzeit(n, b)
    try:
        k, g, p = parse_hhmm(b.get("kommen")), parse_hhmm(b.get("gehen"), 47), parse_hhmm(b.get("pause"))
        if k is None or g is None:
            raise konfig.Meldung("Kommen und Gehen bitte zusammen eintragen")
        ka, ga = _block_auf_achse(tag, k, g, frei)
        regeln.arbeitszeit(k, k + ga - ka, p or 0, tag)
    except konfig.Meldung as e:
        raise StempelFehler(BLOCK_FEHLER.format(n=n, text=e))
    if not gehen_erlaubt(g, tag):
        raise StempelFehler(BLOCK_NACH_MITTERNACHT.format(n=n))
    return [b["art"], ka, ga, hand_eintrag(p), 0]


def bloecke(roh, tag: date, freigabe=False, spanne: tuple = (), bisher: list = ()) -> tuple:
    """Blöcke eines Tages aus dem Bearbeiten-Formular und der Seite Tag (PUT /api/tag mit „eintraege“: [{art „ho“/„dst“, kommen, gehen bis 23:59
    (mit Regel stempel_mitternacht bis 47:59), pause = Pause von Hand, leer = 0}] oder für Stunden ohne Uhrzeit {art, dauer}).
    Prüft wie die Stempeluhr: Format, Gehen nach Kommen, keine Überschneidung, höchstens EINTRAEGE_MAX Blöcke (Grenzen des Tages prüft tag_pruefen).
    Gerechnet wird der ganze Tag mit regeln.tag_rechnen und der Genehmigung freigabe (Stunden ohne Uhrzeit sind reine Arbeitszeit). spanne
    (spanne_beides des gespeicherten Tages) hält Kommen–Gehen eines Tages mit Homeoffice und Büro in einer Spanne, solange Blöcke mit Uhrzeit dabei sind.
    Uhrzeiten (Wanduhr) kommen auf die Achse des Tages (_block_auf_achse; bisher = gespeicherte Einträge, einzeln).
    Rückgabe (kommen, gehen, pause, ho, dst, liste): Kommen, Gehen und Pause des Tages wie tageszeiten, liste = gemerkte Einträge auf der Achse
    [art, kommen, gehen, Pause von Hand, Minuten], die ohne Uhrzeit zuerst, dann nach Beginn sortiert. Fehler: StempelFehler mit lesbarer Meldung."""
    if not isinstance(roh, list) or not 1 <= len(roh) <= EINTRAEGE_MAX:
        raise StempelFehler(BLOECKE_LISTE)
    frei = [e for e in bisher if e[1] != OHNE]
    liste = sorted((_block_lesen(n, b, tag, frei) for n, b in enumerate(roh, 1)), key=lambda e: e[1])
    mit = [e for e in liste if e[1] != OHNE]
    for a, b in zip(mit, mit[1:]):
        if b[1] < a[2]:
            raise StempelFehler(BLOCK_UEBERSCHNEIDUNG.format(a=_uhr(tag, a[1]), b=_uhr(tag, a[2]), c=_uhr(tag, b[1]), d=_uhr(tag, b[2])))
    liste, kapp = regeln.tag_rechnen(liste, tag, freigabe, achse_von(tag))
    return (*tageszeiten(liste, kapp, spanne if mit else (), tag), *_je_ort(liste), liste)


def _block_auf_achse(tag: date, kommen: int, gehen: int, frei: list) -> tuple:
    """(kommen, gehen) eines Blocks (Wanduhr) auf der Achse des Tages tag: Zeigt ein gespeicherter Eintrag (frei, Achse) dieselben Uhrzeiten,
    gelten seine echten Minuten, und er ist vergeben (unverändert gespeichert bleibt unverändert, auch im zweiten Durchlauf der doppelten
    Stunde); sonst der erste Durchlauf, Gehen im zweiten, wenn der erste nicht nach dem Kommen läge (auf_achse)."""
    gleich = next((x for x in frei if (_wand(tag, x[1]), _wand(tag, x[2])) == (kommen, gehen)), None)
    if gleich:
        frei.remove(gleich)
        return gleich[1], gleich[2]
    k, g = auf_achse(tag, kommen), auf_achse(tag, gehen)
    return k, g if g > k else auf_achse(tag, gehen, zweiter=True)


def kappzeit(db, t) -> dict:
    """Kappzeit des gespeicherten Tages t (regeln.Tag oder None) je Grund {"vor", "nach", "ueber"} in Minuten, neu gerechnet aus den Einträgen
    (gemerkte Liste mit der Pause von Hand je Eintrag, sonst Kommen–Gehen des Tages mit seiner Pause) nach den Regeln des Tages; ohne Uhrzeit oder wenn die gespeicherten Minuten nicht zur Rechnung passen 0.
    shortcut: der Grund folgt den heutigen Regeln für dieses Datum; ändert jemand die Regel später rückwirkend, bleiben die gebuchten Minuten."""
    if t is None:
        return dict.fromkeys(regeln.KAPP_GRUENDE, 0)
    liste = einzeln(db, t) or ([[ORTE[1], *_tag_spanne(t), t.pause, 0]] if t.kommen >= 0 else [])
    gerechnet, kapp = regeln.tag_rechnen(liste, t.datum, t.freigabe, achse_von(t.datum))
    # Ein Tag, dessen Minuten nicht aus dieser Rechnung stammen (von Hand, Import, Synchronisieren), hat nichts verloren: keine Kappzeit erfinden
    if sum(e[4] for e in gerechnet) != t.ho + t.dst:
        return dict.fromkeys(regeln.KAPP_GRUENDE, 0)
    return kapp


def _uhr(tag: date, m: int) -> str:
    """Kommen oder Gehen eines Eintrags des Tages tag (Achse) als hh:mm der Wanduhr; ohne Uhrzeit (OHNE) leer."""
    return "" if m == OHNE else fmt_hhmm(_wand(tag, m))


KAPP_TEXTE = {"vor": "vor {beginn}", "nach": "nach {ende}", "ueber": "über {grenze} Std."}    # Grund der Kappzeit, Uhrzeiten der Regeln des Tages


def kappzeit_grund(kapp: dict, d: date) -> str:
    """Gründe der Kappzeit kapp ({"vor", "nach", "ueber"}) am Tag d als Text, z. B. „vor 06:00 · über 10:00 Std.“; leer ohne Kappzeit."""
    regelzeit, grenze = regeln.kappzeit_regeln(d)
    beginn, ende = regelzeit or (0, 0)
    werte = {"beginn": fmt_hhmm(beginn), "ende": fmt_hhmm(ende), "grenze": fmt_hhmm(grenze or 0)}
    return " · ".join(KAPP_TEXTE[g].format(**werte) for g in regeln.KAPP_GRUENDE if kapp[g])


# Pausen sichtbar (Entscheidung des Entwicklers 05.12.2026): Text und Leiste der Aufschlüsselung (regeln.pausen_aufschluesseln) für die Seite Tag
PAUSE_TEXT = "Pause {summe} = Lücke {luecke} + Pause von Hand {hand} + Pflichtpause {pflicht} · Regel {regel}: {befund}"
PAUSE_STUFE = "{pause} min über {ab} Std."
PAUSE_OHNE_REGEL = "keine Pflichtpause"
PAUSE_KEINE = {regeln.KEINE_AUS: "keine Pflichtpause (Pause von Hand 0)", regeln.KEINE_AUSSERHALB: "keine Pflichtpause (kein Eintrag in der Regelarbeitszeit)"}
PAUSE_NICHT_ERREICHT = "nicht erreicht (Spanne {spanne} Std.)"
PAUSE_ABGEZOGEN = ("{minuten} vom Eintrag {bloecke} abgezogen", "{minuten} von den Einträgen {bloecke} abgezogen")
PAUSE_ERFUELLT = {(True, False): "durch Lücke erfüllt", (False, True): "durch Pause von Hand erfüllt", (True, True): "durch Lücke und Pause von Hand erfüllt"}
PAUSE_ERFUELLT_SONST = "erfüllt"
PAUSE_KAPPZEIT = " · Kappzeit {summe} ({grund})"
STUECK_PFLICHT, STUECK_KAPP = "pflicht", "kapp"             # Teile der Leiste neben dem Ort des Eintrags („ho“, „dst“)
STUNDE = 60
MARKEN_ABSTAND = 2                                       # Stunden zwischen den Marken der Leiste (14 Stunden passen so auch bei 375 px)


def _std(minuten: int) -> str:
    """Schwelle der Pausenregel kurz: 360 ergibt „6“, 570 „9:30“."""
    return f"{minuten // STUNDE}" + (f":{minuten % STUNDE:02d}" if minuten % STUNDE else "")


def _pause_befund(tag: date, info: dict) -> str:
    """Was die Pausenregel am Tag tag ergab (Teil hinter „Regel …:“ in pausen_text)."""
    if info["keine"]:
        return PAUSE_KEINE[info["keine"]]
    if not info["soll"]:
        return PAUSE_NICHT_ERREICHT.format(spanne=fmt_hhmm(info["spanne"]))
    if info["pflicht"]:
        bloecke = [f"{_uhr(tag, b['von'])}–{_uhr(tag, b['bis'])}" for b in info["bloecke"] if b["pflicht"]]
        return PAUSE_ABGEZOGEN[len(bloecke) > 1].format(minuten=fmt_hhmm(info["pflicht"]), bloecke=" und ".join(bloecke))
    return PAUSE_ERFUELLT.get((info["luecke"] > 0, info["hand"] > 0), PAUSE_ERFUELLT_SONST)


def pausen_text(tag: date, info: dict) -> str:
    """Aufschlüsselung als ein Satz, z. B. „Pause 00:45 = Lücke 00:45 + Pause von Hand 00:00 + Pflichtpause 00:00 · Regel 30 min über 6 Std.: durch Lücke erfüllt“,
    mit Kappzeit dahinter. Textalternative der Leiste (nicht nur Farbe und Muster)."""
    regel = ", ".join(PAUSE_STUFE.format(pause=p, ab=_std(ab)) for ab, p in info["stufen"]) or PAUSE_OHNE_REGEL
    text = PAUSE_TEXT.format(summe=fmt_hhmm(info["luecke"] + info["hand"] + info["pflicht"]), luecke=fmt_hhmm(info["luecke"]), hand=fmt_hhmm(info["hand"]), pflicht=fmt_hhmm(info["pflicht"]), regel=regel,
                             befund=_pause_befund(tag, info))
    kapp = sum(info["kapp"].values())
    return text + (PAUSE_KAPPZEIT.format(summe=fmt_hhmm(kapp), grund=kappzeit_grund(info["kapp"], tag)) if kapp else "")


def _stuecke_des_eintrags(b: dict, beginn: int, ende: int) -> list:
    """Teile [von, bis, Art] eines Eintrags der Aufschlüsselung für die Leiste: außerhalb der Regelarbeitszeit Kappzeit, am Ende der Zeit innerhalb
    die abgezogene Pflichtpause und davor die Kappzeit über der Tagesgrenze (so zieht die Tagesrechnung sie ab), sonst der Ort. Leere Teile fallen weg."""
    innen_von, innen_bis = max(b["von"], beginn), min(b["bis"], ende)
    if innen_bis <= innen_von:
        return [[b["von"], b["bis"], STUECK_KAPP]] if b["bis"] > b["von"] else []
    pflicht_von = innen_bis - b["pflicht"]
    ueber_von = pflicht_von - b["ueber"]
    teile = [[b["von"], innen_von, STUECK_KAPP], [innen_von, ueber_von, b["art"]], [ueber_von, pflicht_von, STUECK_KAPP],
             [pflicht_von, innen_bis, STUECK_PFLICHT], [innen_bis, b["bis"], STUECK_KAPP]]
    return [t for t in teile if t[1] > t[0]]


def pausenleiste(tag: date, info: dict) -> dict:
    """Leiste der Seite Tag aus der Aufschlüsselung info (regeln.pausen_aufschluesseln) am Tag tag: {"von", "bis" (Achse, auf volle Stunden der
    Wanduhr gerundet, mindestens die Regelarbeitszeit), "marken" ([Minute, „hh“] alle MARKEN_ABSTAND Stunden ab einer geraden), "luecken", "bloecke" ([{"art",
    "stuecke"}]), "text" (pausen_text)}. Alle Minuten auf der Achse des Tages (stempel._achse), beschriftet in der Wanduhr. Keine Fehler."""
    bloecke = info["bloecke"]
    rz = info["regelzeit"] or []
    beginn, ende = rz or (0, regeln.GEHEN_MAX_MIN)
    erstes, letztes = min(rz[:1] + [bloecke[0]["von"]]), max(rz[1:] + [b["bis"] for b in bloecke])
    von_w = _wand(tag, erstes) // STUNDE * STUNDE
    bis_w = max(-(-_wand(tag, letztes) // STUNDE) * STUNDE, von_w + STUNDE)
    erste = -(-von_w // (STUNDE * MARKEN_ABSTAND)) * MARKEN_ABSTAND       # gerade Stunden, damit auch das Ende der Regelarbeitszeit (20 Uhr) eine Marke hat
    marken = [[auf_achse(tag, h * STUNDE), f"{h % 24:02d}"] for h in range(erste, bis_w // STUNDE + 1, MARKEN_ABSTAND)]
    return {"von": auf_achse(tag, von_w), "bis": auf_achse(tag, bis_w), "marken": marken, "luecken": info["luecken"],
            "bloecke": [{"art": b["art"], "stuecke": _stuecke_des_eintrags(b, beginn, ende)} for b in bloecke], "text": pausen_text(tag, info)}


def _mit_kappzeit(db, z: dict, t, zeitformat: str) -> dict:
    """Tageszeile z mit „kappzeit“ (Summe im Zeitformat), „kappzeit_min“ und „kappzeit_grund“, wenn der Tag t Kappzeit hat; sonst unverändert."""
    kapp = kappzeit(db, t)
    summe = sum(kapp.values())
    if not summe:
        return z
    return {**z, "kappzeit": fmt_dauer(summe, zeitformat), "kappzeit_min": summe, "kappzeit_grund": kappzeit_grund(kapp, t.datum)}


def ueber_umstellung(t, sprung: list) -> bool:
    """Liegt die Zeit des Tages t (regeln.Tag oder None, Kommen–Gehen in der Wanduhr) über einer Zeitumstellung? sprung: wandsprung des Tages.
    Ja am Tag der Umstellung (Tageslänge nicht 1440) mit Uhrzeit und am Tag davor, wenn sein Gehen nach dem Sprung liegt (über die Nacht).
    Dort ergibt Kommen bis Gehen minus Pause in der Wanduhr nicht die Stunden, deshalb vermerken die Exporte es."""
    return bool(t and sprung and t.kommen >= 0) and (tageslaenge(t.datum) != regeln.TAG_MIN or t.gehen > sprung[0])


def tag_stand(db, datum: date, t) -> str:
    """Fingerabdruck des Tages datum (gespeichert als t oder None): alle Felder des Tages und die gemerkte Liste seiner Einträge. Die Oberfläche merkt ihn
    beim Öffnen des Tag-Blatts und schickt ihn beim Speichern zurück (PUT /api/tag, Feld „stand“); der Dienst lehnt ab, wenn der Tag inzwischen
    ein anderer ist (Synchronisieren, anderes Fenster). Ein Tag ohne Eintrag hat auch einen. Keine Fehler."""
    felder = dataclasses.astuple(t) if t else None   # alle Felder des Tages, auch künftige
    roh = json.dumps([datum.isoformat(), felder, db.meta_lesen(EINTRAEGE_META.format(datum.isoformat()), "")], ensure_ascii=False, default=str)
    return hashlib.sha256(roh.encode("utf-8")).hexdigest()[:STAND_LAENGE]


def mit_eintraegen(db, antwort: dict, zeitformat: str, seite_tag: bool = False, jetzt: datetime = None) -> dict:
    """Antwort von bericht.woche oder bericht.monat, je Tag mit mindestens zwei Einträgen (einzeln; Monat, Nachweis und Exporte) bzw. mit seite_tag
    (GET /woche für die Seite Tag, Woche zeigt nur die Tageszeile) ab einem Eintrag samt Stunden ohne Uhrzeit (bestand) ergänzt um „eintraege“ ([{art, kommen, gehen, dauer, pause, hand}],
    Uhrzeiten hh:mm, ohne Uhrzeit leer, Dauer im Zeitformat, Pause = Pause von Hand plus Pflichtpause dieses Eintrags, hand = nur die Pause von Hand, beide leer bei 0), „eintraege_pause“
    (Summe dieser Pausen, ohne die Lücken; leer bei 0) und „eintraege_summe“ (Arbeitszeit aller Blöcke im Zeitformat, die Tagessumme der letzten
    Blockzeile im Nachweis und in der CSV). Jeder Tag mit Kappzeit bekommt dazu kappzeit, kappzeit_min und kappzeit_grund (_mit_kappzeit), jeder Tag mit
    Uhrzeit über eine Zeitumstellung „zeitumstellung“: True (ueber_umstellung). hand „00:00“ = ausdrücklich 0 (regeln.PAUSE_AUS).
    jetzt (nur die Ansichten, nicht Exporte und Nachweis): Läuft die Uhr seit diesem Tag, rechnen Einträge und Pause wie „Gehen“ jetzt (_mit_uhr):
    Was die Lücke bis zum Kommen den gebuchten Einträgen an Pflichtpause zurückgibt, steht in deren Dauer, die Tageszeile bekommt es als
    „laufend_ausgleich_min“ (die laufende Zeit der Oberfläche enthält es schon) und ihre Pause um so viel kleiner; die gebuchte Pause bleibt als
    „pause_gebucht“ für das Bearbeiten-Formular (sonst würde die kleinere Pause dort zur Pause von Hand, Nachbesserung 02.12.2026).
    Mit seite_tag bekommt jeder Tag mit Uhrzeit ab regeln.KAPPZEIT_AB dazu „pausen“ (pausenleiste: Leiste und Text der Aufschlüsselung, mit laufender Uhr wie jetzt;
    ohne laufende Uhr nur, wenn die Rechnung die gespeicherten Stunden ergibt, _wie_gespeichert).
    Andere Tage bleiben, wie sie sind. Die Antwort selbst wird nicht verändert (sie kann aus dem Zwischenspeicher kommen)."""
    tage = {t.datum: t for j in {int(z["datum"][:4]) for z in antwort["tage"]} for t in db.tage(j)}
    uhr, neu = db.stempel_lesen() if jetzt else None, []        # einmal für alle Tage
    for z in antwort["tage"]:
        tag = date.fromisoformat(z["datum"])
        t, sprung = tage.get(tag), wandsprung(tag)
        z = {**z, "achse": sprung} if sprung else z
        z = {**z, "zeitumstellung": True} if ueber_umstellung(t, sprung) else z
        z = {**z, "stand": tag_stand(db, tag, t)}
        liste = bestand(db, t) if seite_tag else einzeln(db, t)
        liste, pausen, ausgleich, gerechnet = _mit_uhr(db, tag, t, liste, uhr, jetzt)
        # gerechnet ist nur mit laufender Uhr eine neue Liste; ohne Uhr prüfen, ob die Rechnung zum gespeicherten Tag passt
        zeigen = seite_tag and gerechnet and (gerechnet is not liste or _wie_gespeichert(t, liste))
        info = regeln.pausen_aufschluesseln(gerechnet, tag, bool(t and t.freigabe), achse_von(tag)) if zeigen else None
        z = {**z, "pausen": pausenleiste(tag, info)} if info else z
        if ausgleich:
            gekuerzt = {"pause": fmt_hhmm(t.pause - ausgleich), "pause_gebucht": fmt_hhmm(t.pause)} if t.kommen >= 0 and t.pause >= ausgleich else {}
            z = {**z, "laufend_ausgleich_min": ausgleich, **gekuerzt}
        if len(liste) >= (1 if seite_tag else 2):
            z = {**z, "eintraege_pause": fmt_hhmm(sum(pausen)) if sum(pausen) else "", "eintraege_summe": fmt_dauer(sum(e[4] for e in liste), zeitformat),
                 "eintraege": [{"art": a, "kommen": _uhr(t.datum, k), "gehen": _uhr(t.datum, g), "dauer": fmt_dauer(m, zeitformat), "pause": fmt_hhmm(p) if p else "",
                                "hand": fmt_hhmm(max(0, h)) if h else "", **({"echt": [k, g]} if sprung and k != OHNE else {})} for (a, k, g, h, m), p in zip(liste, pausen)]}
        neu.append(_mit_kappzeit(db, z, t, zeitformat) if t else z)
    return {**antwort, "tage": neu}


def _wie_gespeichert(t, liste: list) -> bool:
    """Ergibt die Tagesrechnung mit den heutigen Regeln für den Tag t aus seinen Einträgen liste die gespeicherten Stunden (ho + dst)? Nein, wenn der
    Tag mit anderen Regeln gespeichert oder per Synchronisieren übernommen wurde; dann zeigte die Leiste eine zweite, abweichende Rechnung."""
    return sum(e[4] for e in regeln.tag_rechnen(liste, t.datum, bool(t.freigabe), achse_von(t.datum))[0]) == t.ho + t.dst


def _mit_uhr(db, tag: date, t, liste: list, s, jetzt) -> tuple:
    """(Einträge mit Minuten netto, Pause je Eintrag, Ausgleich, gerechnete Einträge samt laufender Uhr für pausen_aufschluesseln) des Tages tag
    (gespeichert als t oder None) mit den Einträgen liste. Läuft die Uhr s (db.stempel_lesen) seit dem Tag tag und kommt jetzt mit, gerechnet wie
    gehen_jetzt (live = gebucht): Die Lücke bis zum Kommen zählt dann schon auf die Pflichtpause an (Fund 02.12.2026); Ausgleich = Minuten, die die
    gebuchten Einträge dadurch mehr haben. Die laufende Uhr selbst steht nicht in der Rückgabe. Ohne Einträge gilt das nur, wenn am Tag keine Zeit
    gebucht ist (morgens läuft nur die Uhr); sonst fehlte der Leiste die gebuchte Zeit. Sonst die Liste, wie sie ist, mit regeln.pausen_je_eintrag
    und Ausgleich 0. Keine Fehler."""
    achse, frei = achse_von(tag), bool(t and t.freigabe)
    nur_uhr = not liste and not (t and t.ho + t.dst)
    if not (s and jetzt and (liste or nur_uhr)) or s["start"].date() != tag:
        return liste, regeln.pausen_je_eintrag(liste, tag, frei, achse) if liste else [], 0, liste
    start = _start_zu(s["start"], jetzt)
    k, g = _am_tag(tag, start, _angleichen(jetzt, start))
    n, mit = len(liste), liste + _laufend(_gebucht_um(db, tag), s["art"], k, max(k, g))
    gerechnet, pausen = regeln.tag_rechnen(mit, tag, frei, achse)[0], regeln.pausen_je_eintrag(mit, tag, frei, achse)
    return gerechnet[:n], pausen[:n], sum(e[4] for e in gerechnet[:n]) - sum(e[4] for e in liste), mit
