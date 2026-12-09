# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Urlaubsplanung: künftige Urlaubs-, Gleit-, Familien- und Sonderurlaubstage vorab berechnen, eintragen, als Zeiträume auflisten und löschen.
Geplante Tage sind ganz normale Tageseinträge (Art urlaub, angespart, gleittag, familientag, sonderurlaub_tag); es gibt keinen zweiten Datenbestand.
Dazu „Krank eintragen“ (krank_vorschau): mehrere Kranktage am Stück mit derselben Tagesauswahl, aber kein Plan (nicht in PLAN_ARTEN)."""
from collections import Counter
from datetime import date, timedelta

from kern import bericht
from daten import konfig
from kern import regeln
from kern import urlaub as ur
from kern.zeit import fmt_tage, fmt_zahl

PLAN_ARTEN = {"urlaub": "Erholungsurlaub", "angespart": "Angesparter Urlaub", "gleittag": "Gleittag", "familientag": "Familientag",
              regeln.SONDERURLAUB: "Sonderurlaub"}                # „Kind krank“ ist nicht planbar
URLAUB_ARTEN = ("urlaub", "angespart")       # Arten, deren Vorschau zeigt, wie viel im gebuchten Konto danach bleibt („bleiben“)
AUFTEILBAR = "urlaub"                        # nur ein Antrag auf Erholungsurlaub kann seine ersten Tage als Angesparten Urlaub buchen (angespart=n)
KRANK_ART = "krank"
NUR_ARBEITSTAGE = (regeln.SONDERURLAUB, KRANK_ART)   # nur an Arbeitstagen laut Abschnitt und ohne Jahreslimit (R5, Kranktage); die anderen nach der Zählregel Werktag
ZEITRAUM_MAX = 400                           # Tage von „von“ bis „bis“ höchstens
KRANK_VORAUS = 7                             # so viele Tage nach heute lassen sich schon krank eintragen (Krankschreibung für die nächsten Tage)
KRANK_ZU_WEIT = f"Krank eintragen geht höchstens {KRANK_VORAUS} Tage im Voraus"
UHR_LAEUFT = "die Stempeluhr läuft an diesem Tag"           # Grund in „uebersprungen“: ein Kranktag unter der laufenden Uhr zählte doppelt
AUSWAHL_BEREICHE_MAX = 1000                  # Zeiträume je Kalender-Auswahl höchstens (die Seite Urlaub schickt die angehakten künftigen Zeiträume)
AUSWAHL_FEHLER = f"Auswahl: von_bis mit Datum JJJJ-MM-TT von {regeln.JAHR_MIN} bis {regeln.JAHR_MAX}, von nicht nach bis, höchstens {AUSWAHL_BEREICHE_MAX} Zeiträume"


class PlanFehler(Exception):
    """Fehler bei der Urlaubsplanung; die Meldung ist für die Person lesbar."""
    pass


def _eigene(db, cache, jahr):
    """Die eigenen freien Tage des Jahres als Menge; je Jahr nur einmal aus der Datenbank gelesen (cache)."""
    if jahr not in cache:
        cache[jahr] = db.eigene_frei_tage(jahr)
    return cache[jahr]


def _planbar(db, art: str):
    """Prüffunktion Tag -> bool, an welchen Tagen sich die Art planen lässt: Sonderurlaub und Krank an Arbeitstagen laut Abschnitt (regeln.ist_soll_tag),
    sonst an Werktagen (Mo–Fr, nicht frei; regeln.ist_werktag) außerhalb der Abschnitte ohne Stunden (regeln.ohne_stunden_eintrag, dort lehnt
    das Speichern ab)."""
    cache, abschnitte = {}, db.abschnitte()
    if art in NUR_ARBEITSTAGE:
        return lambda d: regeln.ist_soll_tag(d, _eigene(db, cache, d.year), abschnitte)
    return lambda d: regeln.ist_werktag(d, _eigene(db, cache, d.year)) and not regeln.ohne_stunden_eintrag(d, art, _eigene(db, cache, d.year), abschnitte)


def _plan_tage(db, art: str, von: date, bis: date) -> list:
    """Die Tage von „von“ bis „bis“, an denen sich die Art planen lässt (_planbar), als Liste von Daten."""
    planbar = _planbar(db, art)
    return [d for d in regeln.tage_im_zeitraum(von, bis) if planbar(d)]


def _zeitraum_pruefen(von, bis):
    """PlanFehler, wenn „von“ nach „bis“ liegt oder der Zeitraum mehr als ZEITRAUM_MAX Tage umfasst."""
    if von > bis:
        raise PlanFehler("„von“ liegt nach „bis“")
    if (bis - von).days > ZEITRAUM_MAX:
        raise PlanFehler("Zeitraum höchstens etwa ein Jahr")


def _pruefe(art, von, bis, heute, angespart=0):
    """Prüft Art, Zeitraum (von nicht nach bis, nicht vor heute, höchstens 400 Tage) und die Zahl der Tage Angesparter Urlaub
    (ganze Zahl von 0 bis zu den Tagen des Zeitraums, über 0 nur bei Erholungsurlaub); sonst PlanFehler."""
    if art not in PLAN_ARTEN:
        raise PlanFehler("Unbekannte Art. Möglich: " + ", ".join(PLAN_ARTEN))
    _zeitraum_pruefen(von, bis)
    if von < heute:
        raise PlanFehler("Geplant werden können nur heutige und künftige Tage")
    if angespart and art != AUFTEILBAR:
        raise PlanFehler(f"Davon {PLAN_ARTEN['angespart']} geht nur bei {PLAN_ARTEN[AUFTEILBAR]}")
    if not 0 <= angespart <= (bis - von).days + 1:
        raise PlanFehler(f"Davon {PLAN_ARTEN['angespart']}: 0 bis {(bis - von).days + 1} Tage")


class _MitPlan:
    """Der Datenstand, als wären die Plan-Tage schon eingetragen: liest aus der Datenbank und legt die Tage nur im Speicher darüber.
    Damit rechnet die Vorschau den Stand danach mit derselben Rechnung wie die Seite Urlaub nach dem Eintragen (bericht.urlaub_stand),
    samt Übertrag ins Folgejahr. Eingaben: Db, Plan-Tage (regeln.Tag, nur an Tagen ohne Eintrag). Schreibt nichts; nur zum Lesen weitergeben."""

    def __init__(self, db, plan):
        """Merkt die Datenbank und die Plan-Tage je Datum."""
        self._db, self._plan, self._gemerkt = db, {t.datum: t for t in plan}, {}

    def _merken(self, schluessel, laden):
        """Eigener Zwischenspeicher (bericht._gemerkt): Summen samt Plan-Tagen dürfen nie in den der Datenbank und umgekehrt."""
        if schluessel not in self._gemerkt:
            self._gemerkt[schluessel] = laden()
        return self._gemerkt[schluessel]

    def __getattr__(self, name):
        """Alles außer den Tagen kommt unverändert aus der Datenbank (bericht.angespart_genommen zählt über tage_alle, also samt Plan-Tagen)."""
        return getattr(self._db, name)

    def _mit_plan(self, tage, jahr=None):
        """Die Tage der Datenbank samt den Plan-Tagen (nur die des Jahres, ohne Jahr alle), nach Datum sortiert."""
        plan = [t for t in self._plan.values() if jahr in (None, t.datum.year)]
        return sorted([t for t in tage if t.datum not in self._plan] + plan, key=lambda t: t.datum)

    def tage(self, jahr: int):
        """Alle Tage des Jahres samt Plan-Tagen, nach Datum sortiert."""
        return self._mit_plan(self._db.tage(jahr), jahr)

    def tage_alle(self):
        """Alle Tage samt Plan-Tagen, nach Datum sortiert."""
        return self._mit_plan(self._db.tage_alle())


def _plan_eintraege(db, art: str, tage: list):
    """Die Tage als Einträge, wie das Eintragen sie anlegt, ohne zu schreiben. Angesparter Urlaub bucht je Tag vom ältesten Konto mit einem
    ganzen freien Tag (ur.buchbar, wie tag_speichern), frühere Tage des Plans zählen mit.
    Rückgabe: (Einträge als regeln.Tag, Tage ohne freies Konto). Keine Fehler."""
    if art != "angespart":
        return [regeln.Tag(d, art=art) for d in tage], []
    konten = bericht.konten(db, max(tage).year) if tage else []
    genommen, eintraege, ohne_konto = bericht.angespart_genommen(db), [], []
    for d in tage:
        konto = ur.naechstes_konto(ur.buchbar(konten, d, genommen))
        if konto is None:
            ohne_konto.append(d)
            continue
        genommen[konto] = genommen.get(konto, 0) + 1
        eintraege.append(regeln.Tag(d, art=art, konto=konto))
    return eintraege, ohne_konto


def _angespart_frei(db, tag: date) -> float:
    """Freie Tage angesparten Urlaubs am Tag: Summe der Reste der Konten, von denen sich dann buchen lässt (ur.buchbar über bericht.konten ohne
    heute, wie _plan_eintraege), also auch ein automatisches Konto, das erst nach heute entsteht; urlaub_stand kennt es noch nicht."""
    return sum(ur.buchbar(bericht.konten(db, tag.year), tag, bericht.angespart_genommen(db)).values())


def _herkunft(eintraege: list, jahr: int) -> str:
    """Aus welchen Konten der Angesparte Urlaub des Jahres kommt, ältestes zuerst: „15 aus 2024, 5 aus 2025“."""
    zahl = Counter(t.konto for t in eintraege if t.datum.year == jahr and t.konto)
    return ", ".join(f"{fmt_zahl(n)} aus {k}" for k, n in sorted(zahl.items()))


def _jahr_zeile(db, mit_plan, art: str, j: int, n: int, eintraege: list, ohne_konto: list) -> dict:
    """Stand eines Kontos im Jahr j vorher („vor“) und nach dem ganzen Plan („nach“) für n neue Tage der Art, dazu Warnung und Sperre.
    Erholungsurlaub und Angesparter Urlaub sind getrennte Konten: „bleiben“ ist nur das gebuchte Konto, Angesparter Urlaub nennt seine Herkunft.
    Fehler: PlanFehler, wenn Familientage im Jahr nicht aktiviert sind."""
    st, danach = bericht.urlaub_stand(db, j), bericht.urlaub_stand(mit_plan, j)
    nach = None
    if art == "urlaub":
        vor, nach, text, hart = st["rest"], danach["rest"], PLAN_ARTEN["urlaub"], False
    elif art == "gleittag":
        vor, text, hart = st["gleittage_rest"], "Gleittage", True
    elif art == "familientag":
        vor, text, hart = st["familientage_rest"], "Familientage", True
        if not st["familientage_aktiv"]:
            raise PlanFehler(f"Familientage sind für {j} nicht aktiviert (unter „{konfig.urlaub_seite()} → Erweitert“ einschalten)")
    else:
        fehlen = sum(1 for d in ohne_konto if d.year == j)
        letzter = max(d for d in [t.datum for t in eintraege if t.art == art] + ohne_konto if d.year == j)   # Stand, wenn der ganze Plan gebucht ist
        vor, nach, text, hart = _angespart_frei(db, letzter), -fehlen if fehlen else _angespart_frei(mit_plan, letzter), PLAN_ARTEN["angespart"], True
    if nach is None:                                 # Gleit- und Familientage: eigene Grenze je Jahr, der Stand der Seite fällt nie unter 0
        nach = vor - n
    warn = ""
    if nach < 0:
        warn = f"{text}: {fmt_tage(n)} geplant, nur {fmt_zahl(n + nach)} frei" if hart else f"{text}: {fmt_tage(-nach)} zu viel geplant"
    zeile = {"jahr": j, "neu": n, "bezeichnung": text, "vor": vor, "nach": nach, "warnung": warn, "gesperrt": bool(warn) and hart}
    if art in URLAUB_ARTEN:
        zeile["bleiben"] = nach
    if art == "angespart":
        zeile["aus_konten"] = _herkunft(eintraege, j)
    return zeile


def vorschau(db, art: str, von: date, bis: date, heute=None, angespart: int = 0) -> dict:
    """Welche Tage würden eingetragen, was ist danach noch übrig? Schreibt nichts.
    Eingaben: Db, Art aus PLAN_ARTEN, Zeitraum, heute (für Tests), angespart: bei Erholungsurlaub so viele der ersten neuen Tage als Angesparten
    Urlaub (0 = alle Erholungsurlaub). Rückgabe: neue Tage, übersprungene Tage und je Jahr und gebuchtem Konto der Stand vorher („vor“) und nach
    dem ganzen Plan („nach“, wie ihn die Seite Urlaub nach dem Eintragen zeigt, _jahr_zeile): Urlaubstage im alten Jahr senken auch den
    automatischen Übertrag ins neue, Angesparter Urlaub bucht in allen Jahren von denselben Konten. Bei Arten mit fester Grenze heißt ein
    negatives „nach“: so viele Tage fehlen, das Jahr ist gesperrt. Fehler: PlanFehler bei ungültiger Art, ungültigem Zeitraum, ungültiger Zahl
    angespart oder mehr Tagen Angesparter Urlaub als neue Tage im Zeitraum."""
    heute = heute or date.today()
    _pruefe(art, von, bis, heute, angespart)
    neu, schon, uebersprungen = _belegung(db, art, von, bis, heute, (art,))
    if angespart > len(neu):
        raise PlanFehler(f"Davon {PLAN_ARTEN['angespart']}: höchstens {fmt_tage(len(neu))} im Zeitraum")
    teile = [("angespart", neu[:angespart]), (art, neu[angespart:])] if angespart else [(art, neu)]
    eintraege, ohne_konto = [], []
    for teil_art, teil_tage in teile:
        e, o = _plan_eintraege(db, teil_art, teil_tage)
        eintraege, ohne_konto = eintraege + e, ohne_konto + o
    mit_plan, jahre = _MitPlan(db, eintraege), []
    for j in sorted({d.year for d in neu} if art not in NUR_ARBEITSTAGE else ()):     # Sonderurlaub hat kein Limit, also keinen Stand
        for teil_art, teil_tage in teile:
            n = sum(1 for d in teil_tage if d.year == j)
            if n:
                jahre.append(_jahr_zeile(db, mit_plan, teil_art, j, n, eintraege, ohne_konto))
    return {"art": art, "titel": PLAN_ARTEN[art], "von": von.isoformat(), "bis": bis.isoformat(), "neu": [d.isoformat() for d in neu],
            "schon": schon, "uebersprungen": uebersprungen, "jahre": jahre, "gesperrt": any(x["gesperrt"] for x in jahre)}


def _belegung(db, art: str, von: date, bis: date, heute: date, gleich: tuple, ab=None):
    """Teilt die Tage, an denen sich die Art eintragen lässt (_plan_tage), auf: neu (frei oder nur mit Notiz), schon (Art aus „gleich“) und
    übersprungen mit Grund (Arbeitszeit oder andere Art, die Tage der laufenden Stempeluhr vom Start bis heute, Tage vor „ab“).
    Rückgabe: (neu, schon, uebersprungen)."""
    vorhanden = {t.datum: t for t in db.tage_alle() if von <= t.datum <= bis}
    uhr = db.stempel_lesen()
    uhr_von = uhr["start"].date() if uhr else None      # läuft die Uhr über Mitternacht, schneidet sie jeden Tag vom Start bis heute
    neu, schon, uebersprungen = [], 0, []
    for d in _plan_tage(db, art, von, bis):
        t, grund = vorhanden.get(d), ""
        if t and t.art in gleich:
            schon += 1
            continue
        if t and (t.ho or t.dst or t.art or t.befreit):          # Planen überschriebe auch die stundenweise Dienstbefreiung
            grund = "schon eingetragen: " + (regeln.ARTEN.get(t.art) or "Arbeitszeit")
        elif uhr_von and uhr_von <= d <= max(uhr_von, heute):
            grund = UHR_LAEUFT
        elif ab and d < ab:
            grund = bericht.VOR_BEGINN
        if grund:
            uebersprungen.append({"datum": d.isoformat(), "grund": grund})
        else:
            neu.append(d)
    return neu, schon, uebersprungen


def krank_vorschau(db, von: date, bis: date, heute=None) -> dict:
    """Welche Tage „Krank eintragen“ schreiben würde; schreibt nichts. Nur Arbeitstage laut Abschnitt (regeln.ist_soll_tag: ohne Wochenende,
    Feiertage, freie Tage der Teilzeit, Elternzeit mit 0 h); Tage mit Arbeitszeit, Urlaub, „Krank im Dienst“ o. Ä., die Tage der laufenden Uhr (vom Start bis heute) und
    Tage vor „Erfassung gültig ab“ bleiben (übersprungen mit Grund), Krank und Krank mit Attest zählen als schon eingetragen.
    Eingaben: Db, Zeitraum (vergangene Tage erlaubt, bis höchstens heute + KRANK_VORAUS), heute (für Tests).
    Rückgabe: dieselbe Form wie vorschau (jahre leer, nie gesperrt). Fehler: PlanFehler bei ungültigem Zeitraum."""
    heute = heute or date.today()
    _zeitraum_pruefen(von, bis)
    if bis > heute + timedelta(days=KRANK_VORAUS):
        raise PlanFehler(KRANK_ZU_WEIT)
    sw = db.startwerte_lesen()
    neu, schon, uebersprungen = _belegung(db, KRANK_ART, von, bis, heute, regeln.KRANK, sw.ab if sw else None)
    return {"art": KRANK_ART, "titel": regeln.ARTEN[KRANK_ART], "von": von.isoformat(), "bis": bis.isoformat(), "neu": [d.isoformat() for d in neu],
            "schon": schon, "uebersprungen": uebersprungen, "jahre": [], "gesperrt": False}


def zeitraeume(db, heute=None) -> list:
    """Künftige Plan-Tage ab heute, zu Zeiträumen gleicher Art zusammengefasst (Tage, an denen sich die Art nicht planen lässt, unterbrechen nicht:
    Wochenenden und freie Tage, bei Sonderurlaub auch freie Wochentage der Teilzeit)."""
    heute = heute or date.today()
    tage = [t for t in db.tage_alle() if t.datum >= heute and t.art in PLAN_ARTEN]
    planbar, gruppen = {}, []
    for t in tage:
        if gruppen and gruppen[-1]["art"] == t.art:
            if t.art not in planbar:
                planbar[t.art] = _planbar(db, t.art)
            d = gruppen[-1]["_bis"] + timedelta(days=1)
            while d < t.datum and not planbar[t.art](d):
                d += timedelta(days=1)
            if d == t.datum:
                gruppen[-1]["_bis"] = t.datum
                gruppen[-1]["tage"] += 1
                continue
        gruppen.append({"art": t.art, "titel": PLAN_ARTEN[t.art], "_von": t.datum, "_bis": t.datum, "tage": 1})
    for g in gruppen:
        g["von"], g["bis"] = g.pop("_von").isoformat(), g.pop("_bis").isoformat()
    return gruppen


def auswahl_tage(db, z: str) -> list:
    """z = 'von_bis,von_bis,…' (ISO-Daten): die Plan-Tage dieser Zeiträume für den Kalender-Export. PlanFehler (AUSWAHL_FEHLER, ohne Echo) bei
    falscher Form, Datum außerhalb von 1970 bis 2200 (konfig._datum_im_bereich, die gemeinsame Datumsprüfung), von nach bis oder mehr als
    AUSWAHL_BEREICHE_MAX Zeiträumen."""
    teile = z.split(",")
    if len(teile) > AUSWAHL_BEREICHE_MAX:
        raise PlanFehler(AUSWAHL_FEHLER)
    bereiche = []
    for teil in teile:
        try:                                                # ValueError auch, wenn es nicht genau zwei Daten sind; KonfigFehler ist ein ValueError
            v, b = (konfig._datum_im_bereich(x, AUSWAHL_FEHLER) for x in teil.split("_"))
        except ValueError:
            raise PlanFehler(AUSWAHL_FEHLER)
        if v > b:
            raise PlanFehler(AUSWAHL_FEHLER)
        bereiche.append((v, b))
    return [t for t in db.tage_alle() if t.art in PLAN_ARTEN and any(v <= t.datum <= b for v, b in bereiche)]
