# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Wochenansicht und Gleitzeit-Konto (Ist minus Soll, laufend aufsummiert).
Soll zählt an Arbeitstagen (laut Abschnitt) außer bei Urlaub, angespartem Urlaub, Krank, Sonderurlaub, Kind krank und Elternzeit; ein Gleittag bleibt Soll-Tag und bucht das Tagessoll vom Konto ab.
„Krank im Dienst“ füllt die fehlende Zeit bis zum Tagessoll auf (regeln.aufgefuellt_min), damit kein Minus entsteht.
Tage ohne Eintrag zählen mit ihrem Soll (fehlende Zeit). Arbeit an Wochenenden und freien Tagen (Feiertage, eigene freie Tage) zählt NICHT zur Gleitzeit,
sondern zum Freizeitkonto; dieses wird mit der Art „Freizeitausgleich“ (Tagessoll) abgebaut. Ein Startsaldo (Korrektur) synchronisiert Altwerte je Konto.
Beide Konten beginnen an „Erfassung gültig ab“ (R6, Startwerte), sonst am ersten Eintrag; Tage davor zählen nicht.
Kappung (23.11.2026): Mit Ablauf jedes Stichtags verfällt das Plus über Grenze plus genehmigter Übernahme. Nur das Gleitzeit-Konto, nie das
Freizeitkonto: das ist eine eigene Summe (freizeit_tag) und wird nirgends mit der Gleitzeit verrechnet."""
import calendar
import threading
from dataclasses import replace
from kern.feiertage import ist_frei
from datetime import date, timedelta

from daten import konfig
from kern import regeln
from kern.zeit import fmt_dauer
from daten.db import ALLES, KONTEN

_SCHLOSS = threading.Lock()

ENTFALLEN = tuple(a for a in regeln.ABWESEND if a != "gleittag")      # kein Soll an diesen Tagen; der Gleittag kostet sein Soll


def soll_tag(d: date, t, eigene, abschnitte) -> int:
    """Sollzeit des Tages in Minuten für das Gleitzeit-Konto: 0 bei den Arten in ENTFALLEN (Urlaub, Krank, Familientag, Freizeitausgleich, Sonderurlaub, Kind krank, Elternzeit)
    und an Tagen ohne Soll; ein Gleittag behält das Soll."""
    if t is not None and t.art in ENTFALLEN:
        return 0
    if not regeln.ist_soll_tag(d, eigene, abschnitte):
        return 0
    return regeln.tagessoll_min(d, abschnitte)


def saldo_tag(d: date, t, eigene, abschnitte) -> int:
    """Gleitzeit-Saldo des Tages: Ist (mit Auffüllung bei „Krank im Dienst“ und stundenweiser Dienstbefreiung) minus Soll. Zeit an freien Tagen (Wochenende, Feiertag) gehört zum Freizeitkonto."""
    ist = 0 if ist_frei(d, eigene) else ((t.ho + t.dst) if t else 0) + regeln.aufgefuellt_min(d, t, eigene, abschnitte) + regeln.befreit_min(d, t, eigene, abschnitte)
    return ist - soll_tag(d, t, eigene, abschnitte)


def freizeit_tag(d: date, t, eigene, abschnitte) -> int:
    """Veränderung des Freizeitkontos an diesem Tag: Arbeitszeit an freien Tagen plus, Freizeitausgleich = Tagessoll minus,
    aber nur an Soll-Tagen (ein Tag, den ein Abschnitt frei macht, kostet nichts, wie im Monatsnachweis)."""
    if t is None:
        return 0
    if ist_frei(d, eigene):
        return t.ho + t.dst
    if t.art == "freizeit" and regeln.ist_soll_tag(d, eigene, abschnitte):
        return -regeln.tagessoll_min(d, abschnitte)
    return 0


def _beginn(db, alle, ohne_ab: bool = False):
    """Erster Tag der Konten: „ab“ der Startwerte (R6), sonst (oder mit ohne_ab) der erste Eintrag aus alle; None ohne beides."""
    sw = None if ohne_ab else db.startwerte_lesen()
    return sw.ab if sw else (alle[0].datum if alle else None)


def konto_beginn(db, heute: date) -> date:
    """Erster Tag, ab dem Soll und Saldo der Gleitzeit zählen (Woche, Wochenzeilen im Monat): Beginn der Konten (_beginn), höchstens heute,
    damit vor dem ersten „Gehen“ schon das Soll von heute zählt, nicht aber die Tage davor (Einrichtung „Ab heute“ schreibt keine Startwerte)."""
    beginn = _beginn(db, db.tage_alle())
    if db.startwerte_lesen():
        return beginn
    return min(beginn, heute) if beginn else heute


def _laufend(db, bis: date, fn, ohne_ab: bool = False) -> tuple:
    """Beginn der Konten (_beginn) und die laufenden Summen der Tageswerte fn ab dort, mindestens bis „bis“ (Eintrag i = Summe bis Beginn + i);
    (Beginn, []) ohne Beginn oder wenn „bis“ davor liegt. Die Summen werden gemerkt, solange sich Daten und Regeln nicht ändern (eine Wochenansicht
    fragt das Konto mehrfach ab; ohne Merken wird jedes Mal ab dem ersten Jahr neu gerechnet). Die Liste nur lesen: Sie wächst später weiter.
    ohne_ab: so, als gäbe es keine Startwerte (für das Löschen von „ab“), mit eigenem Merker. Ein eigener Regelstand des Threads (Vorschau einer
    Regeländerung) hat einen eigenen Merker, sonst rechnete die nächste normale Anfrage wieder ab dem ersten Tag."""
    regelstand = (konfig.regelstand_nr(), date.today())
    with db.lock, _SCHLOSS:                                 # erst die Datenbank, dann der Merker: dieselbe Reihenfolge wie Schreiber unter db.lock
        memo = db.__dict__.setdefault("_summen", {})
        schluessel = (fn.__name__, ohne_ab, konfig.eigener_stand_aktiv())
        m = memo.get(schluessel)
        if m is None or m["gen"] != db.gen or m["regelstand"] != regelstand:
            gen = db.gen                                     # vor dem Lesen festhalten: Wird währenddessen gespeichert, gilt der Merker als veraltet
            alle = db.tage_alle()
            start = _beginn(db, alle, ohne_ab)
            seit = db.geaendert_seit(m["gen"]) if m and m["regelstand"] == regelstand else ALLES
            # Die Summe bis zum Tag vor der Änderung bleibt gültig, wenn der Beginn derselbe ist; sonst alles neu.
            kum = m["kum"][:max(0, (seit - start).days)] if m and start and start == m["start"] and seit > start else []
            m = {"gen": gen, "regelstand": regelstand, "nach": {t.datum: t for t in alle}, "start": start, "kum": kum, "eigene": {}, "abschnitte": db.abschnitte()}
            memo[schluessel] = m
        if m["start"] is None or bis < m["start"]:
            return m["start"], []
        n, kum = (bis - m["start"]).days + 1, m["kum"]
        while len(kum) < n:
            d = m["start"] + timedelta(days=len(kum))
            if d.year not in m["eigene"]:
                m["eigene"][d.year] = db.eigene_frei_tage(d.year)
            kum.append((kum[-1] if kum else 0) + fn(d, m["nach"].get(d), m["eigene"][d.year], m["abschnitte"]))
        return m["start"], kum


def _summe(db, bis: date, fn, ohne_ab: bool = False) -> int:
    """Summe der Tageswerte fn vom Beginn der Konten bis „bis“, 0 davor (gemerkt, siehe _laufend); ohne Beginn ab heute (_ohne_beginn)."""
    start, kum = _laufend(db, bis, fn, ohne_ab)
    if start is None:
        return sum(_ohne_beginn(db, bis, fn).values())
    return kum[(bis - start).days] if kum else 0


def _ohne_beginn(db, bis: date, fn) -> dict:
    """Tageswerte fn ohne Beginn der Konten (kein Eintrag, keine Startwerte) von heute bis „bis“: {Datum: Wert}, leer, wenn „bis“ vor heute liegt.
    Beginn heute wie die Woche (konto_beginn), damit das Konto vor dem ersten „Gehen“ schon das Soll von heute zählt (Fund 15.12.2026: Woche
    −08:00, Kachel Gleitzeit +00:00). Daten mit Einträgen oder Startwerten rechnen unverändert über _laufend."""
    abschnitte, eigene = db.abschnitte(), {}
    return {d: fn(d, None, eigene.setdefault(d.year, db.eigene_frei_tage(d.year)), abschnitte) for d in regeln.tage_im_zeitraum(date.today(), bis)}


def tagessalden(db, bis: date) -> dict:
    """Gleitzeit-Saldo je Tag (saldo_tag) vom Beginn der Konten bis „bis“: {Datum: Minuten}; ohne Beginn ab heute (_ohne_beginn). Für die Vorschau einer
    Regeländerung (welche Tage ändern sich); aus denselben laufenden Summen wie das Konto (_laufend)."""
    start, kum = _laufend(db, bis, saldo_tag)
    if start is None:
        return _ohne_beginn(db, bis, saldo_tag)
    n = (bis - start).days + 1 if kum else 0
    return {start + timedelta(days=i): kum[i] - (kum[i - 1] if i else 0) for i in range(n)}


def startsaldo(db) -> int:
    """Startsaldo des Gleitzeit-Kontos in Minuten: mit Startwerten deren Gleitzeit-Saldo (Stand am Ende von ab − 1), sonst der Korrekturwert (Vorgabe 0)."""
    return db.startkonto("gleitzeit")


def konto(db, bis: date) -> int:
    """Gleitzeit-Konto in Minuten am Ende des Tages „bis“: Startsaldo plus alle Tagessalden (Ist minus Soll) ab dem Beginn, abzüglich der
    Minuten, die an Stichtagen bis einschließlich „bis“ verfallen sind (kappungen); davor der Startsaldo."""
    return _konto(db, bis, startsaldo(db))


def _konto(db, bis: date, start: int, ohne_ab: bool = False) -> int:
    """Konto am Ende von „bis“ mit dem Startsaldo „start“ (für konto und die Suche in _start_fuer)."""
    return start + _summe(db, bis, saldo_tag, ohne_ab) - sum(k["verfallen_min"] for k in _kappungen(db, bis, start, ohne_ab))


def tag_daten(db, d: date) -> tuple:
    """(gespeicherter Tag d oder leerer regeln.Tag(d), eigene freie Tage des Jahres von d, Abschnitte): was konto_zuwachs und freizeit_zuwachs
    für den Tag d lesen. Keine Fehler."""
    t = next((x for x in db.tage(d.year) if x.datum == d), None) or regeln.Tag(d)
    return t, db.eigene_frei_tage(d.year), db.abschnitte()


def konto_zuwachs(db, d: date, zuwachs: list, daten: tuple = None) -> list:
    """Zählregel Gleitzeit mit laufender Uhr (Auftrag 12.12.2026, N1): je Eintrag z von zuwachs (Minuten, um die „Gehen“ das Ist des Tages d erhöht,
    stempel._zuwachs) die Änderung des Kontos am Ende von d. Gerechnet wie konto: Tagessaldo (saldo_tag, mit Auffüllung „Krank im Dienst“, Dienstbefreiung,
    freie Tage ins Freizeitkonto) mit Ist + z minus ohne; vor „ab“ der Startwerte 0; beginnt das Konto erst nach d, beginnt es mit „Gehen“; an einem Stichtag gekappt wie
    _kappungen (Stand höchstens Grenze plus Übernahme). daten: schon gelesene tag_daten(db, d) (stempel._live), sonst gelesen. Keine Fehler."""
    sw = db.startwerte_lesen()
    if sw and d < sw.ab:
        return [0] * len(zuwachs)
    beginn = _laufend(db, d, saldo_tag)[0]                                 # gemerkt: kein Lesen aller Tage je Anfrage der Stempeluhr
    laeuft = (beginn or date.today()) <= d                                # ohne Eintrag ab heute (_ohne_beginn); sonst beginnt das Konto erst mit „Gehen“
    t, eigene, abschnitte = daten or tag_daten(db, d)
    jetzt = saldo_tag(d, t, eigene, abschnitte) if laeuft else 0
    saldo = {z: saldo_tag(d, replace(t, ho=t.ho + z), eigene, abschnitte) - jetzt if laeuft or z else 0 for z in set(zuwachs)}
    kappung = next((k for k in _kappungen(db, d, startsaldo(db)) if k["datum"] == d), None) if kappungstage(d, d) else None
    if kappung:
        stand, grenze = kappung["stand_min"], kappung["grenze_min"] + kappung["uebernahme_min"]
        saldo = {z: min(stand + s, grenze) - min(stand, grenze) for z, s in saldo.items()}
    return [saldo[z] for z in zuwachs]


def freizeit_zuwachs(db, d: date, zuwachs: list, daten: tuple = None) -> list:
    """Zählregel Freizeitkonto mit laufender Uhr (Auftrag 14.12.2026, T3): je Eintrag z von zuwachs (Minuten, um die „Gehen“ das Ist des Tages d
    erhöht, stempel._zuwachs) die Änderung des Freizeitkontos, gerechnet wie freizeit_konto (freizeit_tag mit Ist + z minus ohne): an freien Tagen
    (Wochenende, Feiertag, eigene freie Tage) z, sonst 0; vor „ab“ der Startwerte 0. daten wie bei konto_zuwachs. Keine Fehler."""
    sw = db.startwerte_lesen()
    if sw and d < sw.ab:
        return [0] * len(zuwachs)
    t, eigene, abschnitte = daten or tag_daten(db, d)
    jetzt = freizeit_tag(d, t, eigene, abschnitte)
    aenderung = {z: freizeit_tag(d, replace(t, ho=t.ho + z), eigene, abschnitte) - jetzt for z in set(zuwachs)}
    return [aenderung[z] for z in zuwachs]


KAPPUNG_TEXT = "gekappt am {datum:%d.%m.}: {verfallen} Std. verfallen"
KAPPUNG_STAND_FEHLER = "Nach der Kappung am {datum:%d.%m.%Y} geht höchstens {stand} (Grenze, genehmigte Übernahme und Saldo seitdem)"
SUCHE_MAX = 10 ** 6                                        # Minuten: so weit sucht _start_fuer über die lineare Schätzung hinaus


def stichtag_im_jahr(jahr: int, monatstag: str) -> date:
    """Stichtag „MM-TT“ im Jahr; der 29.02. ist außerhalb von Schaltjahren der 28.02. (letzter Tag des Februars)."""
    monat, tag = int(monatstag[:2]), int(monatstag[3:])
    return date(jahr, monat, min(tag, calendar.monthrange(jahr, monat)[1]))


def kappungstage(von: date, bis: date) -> list:
    """Zählregel Kappung: die Stichtage von „von“ bis „bis“, an denen gekappt wird. Ein Tag zählt, wenn die Regeln genau dieses Tages
    (konfig.fuer, also zeitabhängig wie jede Regel) ihn als Stichtag nennen, die Kappung an ist (konfig.kappung_an) und sein Jahr nicht vor
    kappung_ab_jahr liegt. Rückgabe: sortierte Liste. Keine Fehler."""
    stichtage = {v["werte"]["kappung_stichtag"] for v in konfig.VERSIONEN}
    r = set()
    for jahr in range(von.year, bis.year + 1):
        for monatstag in stichtage:
            d = stichtag_im_jahr(jahr, monatstag)
            w = konfig.fuer(d)
            if von <= d <= bis and w["kappung_stichtag"] == monatstag and konfig.kappung_an(w) and jahr >= w["kappung_ab_jahr"]:
                r.add(d)
    return sorted(r)


def _kappungen(db, bis: date, start: int, ohne_ab: bool = False) -> list:
    """Die Kappungen vom Beginn des Kontos bis „bis“ der Reihe nach: Stand am Ende des Stichtags (mit früheren Kappungen), Grenze, Übernahme,
    verfallen = max(0, Stand − Grenze − Übernahme). Ein Minus und ein Plus bis zur Grenze bleiben (verfallen 0)."""
    beginn = _beginn(db, db.tage_alle(), ohne_ab)
    if beginn is None or bis < beginn:
        return []
    r, weg = [], 0
    for d in kappungstage(beginn, bis):
        stand = start + _summe(db, d, saldo_tag, ohne_ab) - weg
        grenze, dazu = konfig.fuer(d)["kappung_grenze_min"], db.kappung_uebernahme(d.year)
        verfallen = max(0, stand - grenze - dazu)
        weg += verfallen
        r.append({"datum": d, "stand_min": stand, "verfallen_min": verfallen, "grenze_min": grenze, "uebernahme_min": dazu})
    return r


def kappungen(db, bis: date) -> list:
    """Kappungen des Gleitzeit-Kontos bis einschließlich „bis“: [{datum, stand_min (vor der Kappung), verfallen_min, grenze_min, uebernahme_min}]."""
    return _kappungen(db, bis, startsaldo(db))


def kappung_text(k: dict, zeitformat: str = "hhmm") -> str:
    """„gekappt am 30.09.: 07:30 Std. verfallen“ zu einer Kappung."""
    return KAPPUNG_TEXT.format(datum=k["datum"], verfallen=fmt_dauer(k["verfallen_min"], zeitformat))


def _start_fuer(db, ziel: int, datum: date, ohne_ab: bool = False) -> int:
    """Startsaldo, mit dem das Konto am Ende von „datum“ genau „ziel“ zeigt. Ohne Kappung linear (ziel − Tagessalden); mit Kappung steigt das
    Konto mit dem Startsaldo um 0 oder 1 je Minute, deshalb der kleinste passende Wert per Halbierung ab der linearen Schätzung.
    Fehler: konfig.KonfigFehler, wenn eine Kappung den Stand nach oben begrenzt."""
    lo = ziel - _summe(db, datum, saldo_tag, ohne_ab)                  # verfallen ist nie negativ: hier ist das Konto höchstens ziel
    if _konto(db, datum, lo, ohne_ab) == ziel:
        return lo
    hi = lo + SUCHE_MAX
    if _konto(db, datum, hi, ohne_ab) < ziel:
        letzte = _kappungen(db, datum, hi, ohne_ab)[-1]["datum"]
        raise konfig.KonfigFehler(KAPPUNG_STAND_FEHLER.format(datum=letzte, stand=fmt_saldo(_konto(db, datum, hi, ohne_ab))))
    while hi - lo > 1:
        mitte = (lo + hi) // 2
        lo, hi = (mitte, hi) if _konto(db, datum, mitte, ohne_ab) < ziel else (lo, mitte)
    return hi


VOR_BEGINN_FEHLER = "Datum vor Beginn der Erfassung ({:%d.%m.%Y})"


def _nicht_vor_beginn(db, datum: date) -> None:
    """Ein Stand lässt sich nur ab „Erfassung gültig ab“ setzen (davor gibt es kein Konto). Fehler: konfig.KonfigFehler mit dem Datum von ab."""
    sw = db.startwerte_lesen()
    if sw and datum < sw.ab:
        raise konfig.KonfigFehler(VOR_BEGINN_FEHLER.format(sw.ab))


def stand_setzen(db, stand_min: int, datum: date):
    """Das Konto soll am Ende von „datum“ genau „stand_min“ zeigen: Startsaldo entsprechend einstellen (mit Startwerten in deren Gleitzeit-Saldo).
    Fehler: konfig.KonfigFehler bei einem Datum vor ab oder einem Startsaldo über ±999:59 (nur mit Startwerten)."""
    _nicht_vor_beginn(db, datum)
    db.startkonto_setzen("gleitzeit", _start_fuer(db, stand_min, datum))


def freizeit_start(db) -> int:
    """Startsaldo des Freizeitkontos in Minuten: mit Startwerten deren eingefrorener Stand, sonst der Korrekturwert (Vorgabe 0)."""
    return db.startkonto("freizeit")


def freizeit_konto(db, bis: date) -> int:
    """Freizeitkonto in Minuten am Ende des Tages „bis“: Startsaldo plus Arbeit an freien Tagen minus Freizeitausgleich ab dem Beginn."""
    return freizeit_start(db) + _summe(db, bis, freizeit_tag)


def freizeit_stand_setzen(db, stand_min: int, datum: date):
    """Das Freizeitkonto soll am Ende von „datum“ genau „stand_min“ zeigen: Startsaldo entsprechend einstellen. Fehler wie stand_setzen."""
    _nicht_vor_beginn(db, datum)
    db.startkonto_setzen("freizeit", stand_min - _summe(db, datum, freizeit_tag))


FREIZEIT_MODUL = "freizeit"


def freizeit_tage(db, heute: date) -> list:
    """Tage mit Veränderung des Freizeitkontos (freizeit_tag ungleich 0) vom Beginn der Konten bis heute, neueste zuerst: [(Datum, Minuten)],
    plus für Arbeit an freien Tagen, minus für Freizeitausgleich. Dieselbe Quelle wie freizeit_konto: Start + Summe = Stand heute."""
    alle = db.tage_alle()
    beginn = _beginn(db, alle)
    if beginn is None:
        return []
    abschnitte = db.abschnitte()
    tage = [(t.datum, freizeit_tag(t.datum, t, db.eigene_frei_tage(t.datum.year), abschnitte)) for t in alle if beginn <= t.datum <= heute]
    return sorted(((d, m) for d, m in tage if m), reverse=True)


def _freizeit_zeile(d: date, minuten: int, zeitformat: str) -> dict:
    """Eine Zeile der Karte Freizeitkonto: Datum (ISO und „Sa, 08.03.2025“), Minuten und Dauer im Zeitformat."""
    return {"datum": d.isoformat(), "text": f"{regeln.WT[d.weekday()]}, {d:%d.%m.%Y}", "min": minuten, "dauer": fmt_dauer(minuten, zeitformat)}


def freizeit_verlauf(db, heute: date, zeitformat: str = "hhmm") -> dict:
    """Karte „Freizeitkonto“ (Seite Sondertage, Auftrag 29.11.2026): Stand heute (freizeit_konto), Startsaldo und die Listen „Geleistet“
    (Arbeit an freien Tagen) und „Genommen“ (Freizeitausgleich, Dauer = Tagessoll) seit Beginn der Konten bis heute, neueste zuerst, mit Summen.
    Mit abgeschaltetem Modul Freizeitkonto: an False und leere Listen. Rückgabe: dict (Minuten als *_min, Texte im Zeitformat). Keine Fehler."""
    an = FREIZEIT_MODUL not in (konfig.CFG.get("module_aus") or [])
    tage = freizeit_tage(db, heute) if an else []
    geleistet = [_freizeit_zeile(d, m, zeitformat) for d, m in tage if m > 0]
    genommen = [_freizeit_zeile(d, -m, zeitformat) for d, m in tage if m < 0]
    summe = {"geleistet": sum(z["min"] for z in geleistet), "genommen": sum(z["min"] for z in genommen)}
    stand, start = freizeit_konto(db, heute), freizeit_start(db)
    return {"an": an, "verfuegbar": fmt_saldo(stand, zeitformat), "verfuegbar_min": stand, "start": fmt_saldo(start, zeitformat), "start_min": start,
            "geleistet": geleistet, "genommen": genommen, **{f"{k}_min": m for k, m in summe.items()},
            **{f"{k}_summe": fmt_dauer(m, zeitformat) for k, m in summe.items()}}


def konten_ohne_startwerte(db, heute: date) -> dict:
    """Startstände beider Konten für das Löschen von „ab“ (R6, keine stillen Sprünge): so gewählt, dass Gleitzeit- und Freizeitkonto am Ende von heute
    ohne Startwerte denselben Stand zeigen wie jetzt mit. Rückgabe {gleitzeit_start_min, freizeit_start_min} für Db.startwerte_setzen(None, konten=…)."""
    return {KONTEN["gleitzeit"][1]: _start_fuer(db, konto(db, heute), heute, ohne_ab=True),
            KONTEN["freizeit"][1]: freizeit_konto(db, heute) - _summe(db, heute, freizeit_tag, ohne_ab=True)}


def _zwischen(db, von: date, bis: date, fn) -> int:
    """Summe der Tageswerte von „von“ bis „bis“ ohne Rücksicht auf den Beginn der Konten und ohne Merker (selten: nur beim Vorverlegen von „ab“);
    0, wenn „von“ nach „bis“ liegt."""
    nach = {t.datum: t for t in db.tage_alle()}
    abschnitte = db.abschnitte()
    return sum(fn(d, nach.get(d), db.eigene_frei_tage(d.year), abschnitte) for d in regeln.tage_im_zeitraum(von, bis))


def konten_am_vortag(db, ab: date) -> dict:
    """Zählregel Vorbelegung der Startwerte (R6, keine stillen Sprünge): Stand beider Konten am Ende von ab − 1 mit den jetzt geltenden Einstellungen.
    Liegt ab vor dem bisherigen „ab“, zählen die Tage von ab bis zum bisherigen ab − 1 neu; ihre Tageswerte werden abgezogen, damit beide Konten
    ab dem bisherigen „ab“ denselben Stand zeigen wie vorher. Ohne bisheriges „ab“ bleibt es beim Konto am Vortag (fehlende Tage ab „ab“ zählen
    dann als Minus). Eingaben: Db, neues „ab“. Rückgabe: {gleitzeit_min, freizeit_min} in Minuten. Keine Fehler."""
    vortag = ab - timedelta(days=1)
    sw = db.startwerte_lesen()
    bisher = sw.ab - timedelta(days=1) if sw else vortag            # ohne bisheriges „ab“ ist der Bereich leer
    return {KONTEN["gleitzeit"][0]: konto(db, vortag) - _zwischen(db, ab, bisher, saldo_tag),
            KONTEN["freizeit"][0]: freizeit_konto(db, vortag) - _zwischen(db, ab, bisher, freizeit_tag)}


SONNTAG = 6                                                # date.weekday()


VERLAUF_TAEGLICH_TAGE = 100                                # bis zu so vielen Tagen ein Punkt je Tag (Seiten Tag, Woche, Monat), darüber je Sonntag (Jahr)


def _verlauf_zeitraum(jahr, von, bis) -> tuple:
    """Zeitraum des Verlaufs: das Jahr (01.01. bis 31.12.) oder von/bis."""
    return (date(jahr, 1, 1), date(jahr, 12, 31)) if jahr is not None else (von, bis)


def verlauf(db, jahr: int = None, heute: date = None, von: date = None, bis: date = None, taeglich: bool = None) -> list:
    """Gleitzeit-Verlauf (funktionen.md 11) eines Jahres oder des Zeitraums von/bis (Karten der Seiten Tag, Woche, Monat; Wunsch vom 25.11.2026):
    Stand des Kontos (konto) ab dem Beginn des Kontos (ab bzw. erster Eintrag) bis min(heute, Ende), nie in der Zukunft. Bis VERLAUF_TAEGLICH_TAGE Tage
    (oder mit taeglich=True) an jedem Tag, sonst an jedem Sonntag und am letzten Tag (laufendes Jahr: heute, vergangenes: 31.12.); an einem Stichtag
    mit verfallenen Minuten zwei Punkte (vor und nach der Kappung).
    Eingaben: Db, Jahr oder von/bis, heute (Vorgabe: heute), taeglich (Vorgabe: nach der Länge). Rückgabe: [{"datum": JJJJ-MM-TT, "saldo_min": Minuten}],
    leer ohne Beginn und für Zeiträume ganz vor dem Beginn oder nach heute. Keine Fehler (Datum und Länge prüft die Route)."""
    heute = heute or date.today()
    von, bis = _verlauf_zeitraum(jahr, von, bis)
    beginn = _beginn(db, db.tage_alle())
    ende = min(heute, bis)
    if beginn is None:                                         # ohne Eintrag kein Verlauf („Noch keine Werte“); die Kachel zählt trotzdem _ohne_beginn
        return []
    erster = max(beginn, von)
    if erster > ende:
        return []
    alle = list(regeln.tage_im_zeitraum(erster, ende))
    if taeglich is None:
        taeglich = (bis - von).days < VERLAUF_TAEGLICH_TAGE
    tage = set(alle if taeglich else alle[SONNTAG - erster.weekday()::7] + [ende])
    vorher = {k["datum"]: k["stand_min"] for k in kappungen(db, ende) if k["datum"] >= erster and k["verfallen_min"]}
    punkte = []
    for d in sorted(tage | set(vorher)):
        if d in vorher:                                    # Sprung: Stand am Stichtag vor der Kappung, danach derselbe Tag gekappt
            punkte.append({"datum": d.isoformat(), "saldo_min": vorher[d]})
        punkte.append({"datum": d.isoformat(), "saldo_min": konto(db, d)})
    return punkte


def verlauf_spitzen(db, jahr: int, heute: date = None) -> dict:
    """Höchster und niedrigster Stand des Gleitzeit-Kontos im Jahr über alle Tage (der Jahresverlauf hat nur einen Punkt je Sonntag und nennte sonst
    den Sonntag statt des Tages, an dem der Stand erreicht wurde): je der erste Punkt des täglichen Verlaufs mit dem Höchst- bzw. Tiefstwert, auch
    der Stand vor einer Kappung. Rückgabe: {"hoch": {datum, saldo_min}, "tief": {…}}, leer ohne Punkte. Keine Fehler."""
    punkte = verlauf(db, jahr, heute, taeglich=True)
    if not punkte:
        return {}
    return {"hoch": max(punkte, key=lambda p: p["saldo_min"]), "tief": min(punkte, key=lambda p: p["saldo_min"])}


def verlauf_kappungen(db, jahr: int = None, heute: date = None, zeitformat: str = "hhmm", von: date = None, bis: date = None) -> list:
    """Kappungen eines Jahres oder des Zeitraums von/bis bis höchstens heute mit verfallenen Minuten: [{datum, verfallen_min, text}] (Text wie kappung_text)."""
    von, bis = _verlauf_zeitraum(jahr, von, bis)
    ende = min(heute or date.today(), bis)
    return [{"datum": k["datum"].isoformat(), "verfallen_min": k["verfallen_min"], "text": kappung_text(k, zeitformat)}
            for k in kappungen(db, ende) if k["datum"] >= von and k["verfallen_min"]]


def fmt_saldo(min_: int, zeitformat: str = "hhmm") -> str:
    """Minuten als Saldo mit Vorzeichen im Zeitformat (zeit.fmt_dauer): +hh:mm oder −hh:mm, dezimal +7,50 oder −1,70 (0 ergibt +00:00 bzw. +0,00).
    Fehler: ValueError bei einem unbekannten Zeitformat."""
    return ("" if min_ < 0 else "+") + fmt_dauer(min_, zeitformat)


MINUTEN_JE_STUNDE = 60


def saldo_grenzen(regeln_tag: dict) -> tuple:
    """Grenzen des Gleitzeit-Kontos in Minuten (funktionen.md 11) aus den Regeln eines Tages: (Plus, Minus). 0 heißt kein Hinweis und keine
    Grenzlinie in dieser Richtung (seit 23.11.2026); Minus fehlend gilt wie Plus (alte Regeln mit Minus 0 stellt konfig._saldo_minus_alt um). Eingabe: Regeln mit zutun_saldo_grenze (Stunden). Rückgabe: zwei ganze Zahlen ab 0. Keine Fehler."""
    plus = regeln_tag["zutun_saldo_grenze"]
    return plus * MINUTEN_JE_STUNDE, regeln_tag.get("zutun_saldo_minus", plus) * MINUTEN_JE_STUNDE


PROZENT = 100
ZIEL_OFFEN = "Bis {gehen} für dein Tagessoll"                    # ohne Punkt wie die anderen Zeilen der Kachel (Entscheidung 24.11.2026)
ZIEL_ERREICHT = "Tagessoll erreicht ({plus})"
ZIEL_NOCH = "Noch {fehlt} bis Tagessoll"


def _anteil(teil: int, ganz: int) -> int:
    """teil von ganz in Prozent, abgerundet, 0 bis 100; 0 bei ganz 0."""
    return min(PROZENT, max(0, teil) * PROZENT // ganz) if ganz > 0 else 0


def wochenziel_balken(soll_min: int, ist_min: int, soll_heute_min: int, zeitformat: str = "hhmm") -> dict:
    """Balken des Wochenziels (Wunsch 22.11.2026): Ist gegen das Soll der ganzen Woche (ohne Urlaub, Krank, Gleittage), dazu die Marke
    „Soll bis heute“ (Montag bis einschließlich heute; vergangene Woche = ganzes Soll, künftige = 0). Rückgabe: soll_min, ist_min, soll, ist,
    soll_heute_min, soll_heute (Zeitformat), prozent und marke (0–100, abgerundet). Keine Fehler."""
    return {"soll_min": soll_min, "ist_min": ist_min, "soll": fmt_dauer(soll_min, zeitformat), "ist": fmt_dauer(ist_min, zeitformat),
            "soll_heute_min": soll_heute_min, "soll_heute": fmt_dauer(soll_heute_min, zeitformat),
            "prozent": _anteil(ist_min, soll_min), "marke": _anteil(soll_heute_min, soll_min)}


def tagesziel_satz(fehlt_min: int, lauf_min: int, gehen: str, zeitformat: str = "hhmm") -> dict:
    """Satz der Kachel „Heute“ (Entscheidung des Entwicklers vom 24.11.2026): bis wann man bei laufender Uhr bleibt, damit das Tagessoll erreicht ist.
    Eingaben: fehlt_min (Tagessoll minus gebuchtes Ist des Tages, mit Auffüllung „Krank im Dienst“; negativ = Plus), lauf_min (was „Gehen“ jetzt
    dazubuchen würde, sonst 0) und gehen (hh:mm, zu der die laufende Uhr das Soll erreicht, aus der Tagesrechnung von daten.stempel.tagesziel;
    leer ohne Uhr oder wenn es heute nicht mehr erreichbar ist, etwa nach dem Ende der Regelarbeitszeit oder über der Tagesgrenze).
    Rückgabe: satz und gehen (hh:mm nur, wenn heute erreichbar und noch offen). Keine Fehler."""
    rest = fehlt_min - lauf_min
    if rest <= 0:
        return {"satz": ZIEL_ERREICHT.format(plus=fmt_saldo(-rest, zeitformat)), "gehen": ""}
    if not gehen:
        return {"satz": ZIEL_NOCH.format(fehlt=fmt_dauer(rest, zeitformat)), "gehen": ""}
    return {"satz": ZIEL_OFFEN.format(gehen=gehen), "gehen": gehen}
