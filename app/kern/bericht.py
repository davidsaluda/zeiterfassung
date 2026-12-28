# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Auswertungen: Monat, Jahr, HO-Rest, Urlaub, Krank und Homeoffice-Übersicht (mit Export PDF und Excel)."""
import calendar
import copy
import threading
from collections import Counter
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from functools import partial

from kern import feiertage
from daten import konfig
from kern import regeln
from kern import urlaub as ur
from kern import woche as wo
from daten import stempel
from daten.db import ALLES, RESTURLAUB_BEHALTEN
from kern.feiertage import EIGENER_FREIER_TAG, freie_tage, ist_frei
from kern.regeln import WT, ARTEN, summe
from kern.zeit import fmt_dauer, fmt_hhmm, fmt_pause, fmt_prozent

_UEBERTRAG_SCHLOSS = threading.Lock()
MONATE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"]
MODUS_GRENZE = "grenze"                                     # HO-Modus mit Grenze: Ampel und Karte
MODI_MIT_QUOTE = (MODUS_GRENZE, "ohne")                     # zwei Orte: es gibt eine Quote (konfig.HO_MODI)


def de(d: date) -> str:
    """Datum als TT.MM.JJJJ."""
    return d.strftime("%d.%m.%Y")


def eigene_frei(db, jahre) -> set:
    """Die eigenen freien Tage mehrerer Jahre als eine Menge (für Rechnungen, die ins Nachbarjahr reichen). Eingaben: Db, Jahreszahlen. Keine Fehler."""
    return set().union(*(db.eigene_frei_tage(y) for y in jahre))




def tag_namen(db, jahre) -> dict:
    """Namen freier Tage mehrerer Jahre für Monat und Woche: {Datum: Name}. Ein gesetzlicher oder jährlicher Feiertag (freie_tage) geht vor,
    sonst der Name des einmaligen eigenen freien Tags (leer: EIGENER_FREIER_TAG). Eingaben: Db, Jahreszahlen. Keine Fehler."""
    r = {}
    for y in jahre:
        r.update({x["datum"]: x["name"] or EIGENER_FREIER_TAG for x in db.eigene_feiertage(y)})
        r.update(freie_tage(y))
    return r


def runden(x: float, stellen: int = 0) -> float:
    """Kaufmännisch runden (halbe Werte nach oben), anders als round, das auf die gerade Zahl rundet (6,5 → 6).
    Eingaben: Zahl ab 0, Nachkommastellen. Rückgabe: gerundete Zahl. Keine Fehler bei endlichen Zahlen."""
    f = 10 ** stellen
    return int(round(x * f, 9) + 0.5) / f          # round(…, 9) glättet Gleitkomma-Reste wie 1,15 × 10 = 11,4999…


def _kontext(db, jahr):
    """Holt die Daten eines Jahres: Tage, eigene freie Tage (Menge), Abschnitte (Teilzeit, Elternzeit) und die Jahreseinstellung."""
    ein = db.jahr_einstellung(jahr)
    return db.tage(jahr), db.eigene_frei_tage(jahr), db.abschnitte(jahr), ein


VOR_BEGINN = "vor Beginn der Erfassung"                     # Hinweis an Tagen und Monaten vor „Erfassung gültig ab“ (R6)
VOR_BEGINN_AB = VOR_BEGINN + " (ab {datum})"                # Zeile im Monatsexport eines Monats, der vor „ab“ endet


def _ab(db):
    """„Erfassung gültig ab“ (R6) oder None ohne Startwerte: Einträge und Tage davor zählen nirgends."""
    sw = db.startwerte_lesen()
    return sw.ab if sw else None


def _soll_ab(db):
    """Erster Tag mit Soll (summe soll_ab) für Monats- und Jahressummen und die Quote-Karte: Beginn des Gleitzeit-Kontos (woche.konto_beginn:
    „ab“ der Startwerte, sonst erster Eintrag, höchstens heute), damit Zähler und Exporte dasselbe Soll zeigen wie die Tageszeilen (_zeile)."""
    return wo.konto_beginn(db, date.today())


def _vor_erfassung_ab(db, ende: date) -> str:
    """Beginn der Erfassung (_soll_ab, woche.konto_beginn) als JJJJ-MM-TT, wenn der ganze Zeitraum bis ende (Jahr: 31.12., Monat: letzter Tag,
    Woche: Sonntag) davor liegt, sonst "". Die Seiten zeigen dann nur „Vor dem Erfassungsbeginn“ statt Zahlen und Konten (Abnahme und Entscheidung
    des Entwicklers 16.12.2026; Monat und Woche behalten ihre Tage zum Nachtragen); gerechnet wird wie bisher, ein Jahr davor erzeugt weder
    Übertrag noch Konto (_uebertrag zählt erst ab dem Jahr des Beginns). Ohne Eintrag und Startwerte gibt es keinen Beginn: "" (konto_beginn
    nähme heute, eine leere App zeigte sonst schon für das Vorjahr den Satz)."""
    beginn = _soll_ab(db)
    if ende >= beginn or (not db.startwerte_lesen() and not db.tage_alle()):   # die Probe auf eine leere App erst hier: Woche und Monat fragen oft
        return ""
    return beginn.isoformat()


def _vor_beginn(d: date, ab) -> bool:
    """True, wenn der Tag (oder das letzte Datum eines Zeitraums) vor „ab“ liegt."""
    return ab is not None and d < ab


def _gemerkt(db, schluessel: tuple, rechnen) -> dict:
    """Ergebnis von rechnen() (eine Summe), gemerkt bis zum nächsten Schreibzugriff (db._merken) und je Regelstand und Tag (summe plant ab heute).
    Rückgabe: eine eigene Kopie, damit kein Aufrufer den gemerkten Wert verändert."""
    return dict(db._merken((*schluessel, konfig.regelstand_nr(), date.today()), rechnen))


def _monat_summe(db, j: int, m: int) -> dict:
    """Summe eines Monats ab „ab“ (ohne Startwerte: die gelten nur für das ganze Jahr), Soll-Tage und -Minuten erst ab _soll_ab. Gemerkt (_gemerkt): Jahr, Urlaub und HO-Rest brauchen dieselben Monate."""
    def rechnen():
        """Die Monatssumme aus den Tagen des Jahres."""
        tage, eigene, abschnitte, _ = _kontext(db, j)
        return summe(tage, eigene, abschnitte, date(j, m, 1), date(j, m, calendar.monthrange(j, m)[1]), ab=_ab(db), soll_ab=_soll_ab(db))
    return _gemerkt(db, ("monat_summe", j, m), rechnen)


def jahr_summe(db, j: int) -> dict:
    """Zählregel Jahressumme mit Startwerten (R6): summe des Jahres j ab „ab“ (Soll-Tage und -Minuten erst ab _soll_ab), im Jahr von „ab“ mit dem Stand bis zum Vortag (Start-HO, -Büro,
    -Urlaub, -Gleittage, -Kranktage, -Kind krank). Eine Stelle für Jahr, HO-Rest, Urlaub, Krank, Übersicht, Übertrag und Zu tun.
    Eingaben: Db, Jahr. Rückgabe: Ergebnis von regeln.summe (mit start und krank_start), eine eigene Kopie. Keine Fehler.
    Gemerkt (_gemerkt): Die Übersicht fragt dasselbe Jahr mehrfach ab, der Übertrag jedes Vorjahr einmal."""
    def rechnen():
        """Die Jahressumme aus den Tagen des Jahres."""
        tage, eigene, abschnitte, _ = _kontext(db, j)
        return summe(tage, eigene, abschnitte, date(j, 1, 1), date(j, 12, 31), ab=_ab(db), start=db.startwerte_jahr(j), soll_ab=_soll_ab(db))
    return _gemerkt(db, ("jahr_summe", j), rechnen)


def angespart_genommen(db, ohne: date | None = None) -> dict:
    """Zählregel Konto angesparter Urlaub: genommene Tage je Herkunftsjahr {Herkunftsjahr: Anzahl}, gezählt wie in summe (regeln.zaehlt_werktag_art:
    ein später frei gewordener Tag und ein Tag in einem Abschnitt ohne Stunden kosten nichts); Einträge vor „ab“ zählen auch für die Konten nicht (R6). Eine
    Zählung für Bericht, Server und Zu tun. Eingaben: Db, ohne = ein Tag, der nicht mitzählt (der Tag, der gerade neu gespeichert wird). Keine Fehler."""
    ab = _ab(db)
    tage = [t for t in db.tage_alle() if t.art == "angespart" and t.datum != ohne and not _vor_beginn(t.datum, ab)]
    eigene = {y: db.eigene_frei_tage(y) for y in {t.datum.year for t in tage}}
    abschnitte = db.abschnitte()
    return dict(Counter(t.konto for t in tage if regeln.zaehlt_werktag_art(t.datum, eigene[t.datum.year], abschnitte)))


def _fmt(s: dict, zeitformat: str = "hhmm") -> dict:
    """Minuten und Anteile in Anzeigetexte umwandeln (Dauern im Zeitformat, zeit.fmt_dauer). „ist“ ist das Ist neben dem Soll (mit Auffüllung
    bei „Krank im Dienst“ und Dienstbefreiung), „ist_quote“ die Basis der Quote (HO + Büro), „aufgefuellt“ die aufgefüllte Zeit, „befreit“ die stundenweise Dienstbefreiung."""
    dauer = partial(fmt_dauer, zeitformat=zeitformat)
    return {
        "ho": dauer(s["ho_min"]), "dst": dauer(s["dst_min"]), "ist": dauer(s["ist_soll_min"]), "ist_quote": dauer(s["ist_min"]),
        "aufgefuellt": dauer(s["aufgefuellt_min"]), "befreit": dauer(s["befreit_min"]), "quote": fmt_prozent(s["quote"]),
        "soll": dauer(s["soll_min"]), "grenze80": dauer(s["grenze_min"]), "rest": dauer(s["ho_rest"]),
        "ueberschritten": dauer(s["ueberschritten"]),
    }


def _zahlen(s: dict) -> dict:
    """Summe ohne die Liste der Elternzeit-Tage (nur die Zahlen für die Antwort)."""
    return {k: v for k, v in s.items() if k != "elternzeit_liste"}


def monat(db, jahr: int, m: int, zeitformat: str = "hhmm") -> dict:
    """Auswertung eines Monats: eine Zeile je Tag, Summen, Anzeigetexte (Dauern im Zeitformat „hhmm“ oder „dezimal“), Prognose für Monat und Jahr. Mit Startwerten (R6): erfassung_ab,
    vor_beginn (Monat endet vor ab) und vor_beginn_text („vor Beginn der Erfassung (ab TT.MM.JJJJ)“ für die Exporte, sonst leer). Soll der Tage (soll, soll_zeit,
    soll_konto_min, saldo_konto_min) und der Summen (summe: soll_tage, soll_min) zählt erst ab woche.konto_beginn wie das Konto (_soll_ab).
    vor_erfassung_ab: Beginn der Erfassung, wenn der ganze Monat davor liegt (_vor_erfassung_ab), sonst ""."""
    tage, eigene, abschnitte, _ = _kontext(db, jahr)
    namen = tag_namen(db, (jahr,))
    letzter = date(jahr, m, calendar.monthrange(jahr, m)[1])
    im = {t.datum: t for t in tage}
    ab, konto_ab = _ab(db), wo.konto_beginn(db, date.today())
    zeilen = []
    for tag in range(1, letzter.day + 1):
        d = date(jahr, m, tag)
        zeilen.append(_zeile(d, im.get(d), eigene, abschnitte, namen, ab, zeitformat, konto_ab))
    s = _monat_summe(db, jahr, m)
    davor = _vor_beginn(letzter, ab)
    return {"jahr": jahr, "monat": m, "name": MONATE[m - 1], "tage": zeilen, "summe": _zahlen(s), "text": _fmt(s, zeitformat), "rot": s["quote_rot"],
            "erfassung_ab": ab.isoformat() if ab else "", "vor_beginn": davor, "vor_beginn_text": VOR_BEGINN_AB.format(datum=de(ab)) if davor else "",
            "jahr_prognose": prognose(db, jahr, zeitformat=zeitformat), "monat_prognose": prognose(db, jahr, m, zeitformat=zeitformat),
            "familientage_aktiv": familientage_aktiv(db, jahr), "vor_erfassung_ab": _vor_erfassung_ab(db, letzter)}


def zeilen_der_tage(db, tage: list) -> list:
    """Die Tageszeile (_zeile, wie in monat) je Tag der Liste, in derselben Reihenfolge: für Exporte, die nur wissen müssen, ob ein alter Eintrag
    zählt (kein_werktag, ohne_stunden_urlaub). Je Jahr einmal gelesen; ohne Feiertagsnamen. Eingaben: Db, Liste von Tagen (db.tage_alle). Keine Fehler."""
    ab, kontext, zeilen = _ab(db), {}, []
    for t in tage:
        if t.datum.year not in kontext:
            kontext[t.datum.year] = _kontext(db, t.datum.year)[1:3]
        eigene, abschnitte = kontext[t.datum.year]
        zeilen.append(_zeile(t.datum, t, eigene, abschnitte, {}, ab))
    return zeilen


def _befreit_gekappt(d: date, t, bef: int, eigene, abschnitte, ab) -> bool:
    """Zählt von der eingetragenen Dienstbefreiung weniger, als eingetragen ist, weil Arbeit und Befreiung zusammen über dem Tagessoll lägen?
    bef: gezählte Minuten (regeln.befreit_min). Freie Tage, ganztägige Arten und Tage vor ab zählen gar nicht; das meldet „Daten prüfen“, nicht die
    Tageszeile, darum dort False (die Probe ohne Arbeit ergibt 0). Keine Fehler."""
    return bool(t) and t.befreit > bef and regeln.befreit_min(d, replace(t, ho=0, dst=0), eigene, abschnitte, ab) > 0


def _zeile(d: date, t, eigene, abschnitte, namen, ab=None, zeitformat: str = "hhmm", konto_ab=None) -> dict:
    """Eine Tageszeile für Monat und Woche: Datum, Feiertag, Soll, HO, Büro, Art und Notiz (Dauern im Zeitformat),
    Kommen/Gehen/Pause (Uhrzeiten, immer hh:mm),
    dazu ist_min (HO + Büro), aufgefuellt (Text, leer bei 0) und aufgefuellt_min, befreit und befreit_min (stundenweise Dienstbefreiung, gezählt, also
    höchstens bis zum Tagessoll), befreit_eingetragen (gespeicherte Minuten, zum Vorbelegen der Eingabe), befreit_gekappt (an einem Tag, an dem
    Dienstbefreiung zählt, ist mehr eingetragen als gezählt, weil das Tagessoll mit der Arbeit erreicht ist; U19),
    ist_soll_min (Ist mit Auffüllung und Dienstbefreiung), soll_konto_min
    (Soll fürs Gleitzeit-Konto wie woche.soll_tag) und saldo_konto_min (Gleitzeit-Saldo wie woche.saldo_tag, an freien Tagen 0, weil die Arbeit
    dort zum Freizeitkonto zählt), damit die Oberfläche nur summiert und nicht selbst zählt oder filtert.
    Ein Tag vor ab (R6) zeigt seine Einträge, hat aber vor_beginn True, keine Auffüllung, kein Soll (auch nicht in soll, soll_zeit) und keinen Saldo fürs Konto.
    konto_ab (woche.konto_beginn, nur Monat und Woche): ein Tag davor hat vor_konto True, kein Soll (soll, soll_zeit, die auch Monats-PDF, -XLSX und -CSV
    zeigen) und keinen Saldo fürs Konto (soll_konto_min, saldo_konto_min 0). tagessoll_zeit: Tagessoll eines Soll-Tags ab ab, auch vor konto_ab
    (Vorbelegung beim Nachtragen des Tages davor).
    kein_werktag: der Tag trägt eine Werktag-Art an einem Tag, der kein Werktag ist (regeln.kein_werktag_eintrag), zählt also nirgends.
    ohne_stunden_urlaub: Grund (regeln.ohne_stunden_name, Auswahltext der Art), wenn der Tag eine Werktag-Art in einem Abschnitt ohne Stunden trägt (regeln.ohne_stunden_eintrag),
    sonst ""; so ein Tag zählt nirgends (regeln.zaehlt_werktag_art)."""
    a = regeln.abschnitt_fuer(d, abschnitte)
    vor = _vor_beginn(d, ab)
    ohne_konto = vor or _vor_beginn(d, konto_ab)
    soll_tag = not vor and regeln.ist_soll_tag(d, eigene, abschnitte)
    soll = soll_tag and not ohne_konto
    ist = (t.ho + t.dst) if t else 0
    auf = regeln.aufgefuellt_min(d, t, eigene, abschnitte, ab)
    bef = regeln.befreit_min(d, t, eigene, abschnitte, ab)
    return {
        "datum": d.isoformat(), "tag": d.day, "wt": WT[d.weekday()],
        "feiertag": namen.get(d, "") or (f"Faschingsdienstag · Soll {format(konfig.fuer(d)['fasching_std'], 'g').replace('.', ',')} Std." if feiertage.ist_faschingsdienstag(d) and soll else ""),
        "frei": ist_frei(d, eigene), "wochenende": d.weekday() >= 5, "soll": soll, "abschnitt": a.art if a else "",
        "soll_zeit": fmt_dauer(regeln.tagessoll_min(d, abschnitte), zeitformat) if soll else "",
        "tagessoll_zeit": fmt_dauer(regeln.tagessoll_min(d, abschnitte), zeitformat) if soll_tag else "",
        "ho": fmt_dauer(t.ho, zeitformat) if t and t.ho else "", "dst": fmt_dauer(t.dst, zeitformat) if t and t.dst else "",
        "art": t.art if t else "", "notiz": t.notiz if t else "", "konto": t.konto if t else 0, "attest": t.attest if t else "", "freigabe": t.freigabe if t else 0,
        "ist_min": ist, "aufgefuellt": fmt_dauer(auf, zeitformat) if auf else "", "aufgefuellt_min": auf, "ist_soll_min": ist + auf + bef,
        "befreit": fmt_dauer(bef, zeitformat) if bef else "", "befreit_min": bef, "befreit_eingetragen": t.befreit if t else 0,
        "befreit_gekappt": _befreit_gekappt(d, t, bef, eigene, abschnitte, ab),
        "soll_konto_min": 0 if ohne_konto else wo.soll_tag(d, t, eigene, abschnitte), "saldo_konto_min": 0 if ohne_konto else wo.saldo_tag(d, t, eigene, abschnitte),
        "vor_beginn": vor, "vor_konto": ohne_konto, "kein_werktag": regeln.kein_werktag_eintrag(d, t.art if t else "", eigene),
        "ohne_stunden_urlaub": regeln.ohne_stunden_eintrag(d, t.art if t else "", eigene, abschnitte),
        **({"kommen": fmt_hhmm(t.kommen), "gehen": fmt_hhmm(t.gehen), "pause": fmt_pause(t.pause)} if t and t.kommen >= 0
           else {"kommen": "", "gehen": "", "pause": ""}),
    }


def tag_min(s: dict, von, bis, eigene, abschnitte) -> int:
    """Übliches Tagessoll der Arbeitstage im Zeitraum (sonst 8:00): Länge eines „Tages“ für Umrechnungen."""
    laengen = Counter(regeln.tagessoll_min(d, abschnitte) for d in (von + timedelta(n) for n in range((bis - von).days + 1))
                      if regeln.ist_soll_tag(d, eigene, abschnitte))
    return (laengen.most_common(1)[0][0] if laengen else 0) or 480


RATE_SCHLUESSEL = {"jahr": "buero_pro_woche", "monat": "buero_pro_woche_monat"}   # gemerkte Annahme je Karte (Monat, Jahr)
ZEITRAUM_FEHLER = "Zeitraum: monat oder jahr"
RATE_OHNE_DATEN = 1.0                                       # weder im Zeitraum noch im Jahr bis heute ein Tag gearbeitet: „Automatisch“ rechnet 1 Büro-Tag pro Woche


def buero_rate(db, zeitraum="jahr"):
    """Büro-Tage pro Woche für die Prognose des Zeitraums („monat“ oder „jahr“): von Hand gesetzt (meta) oder None = automatisch."""
    w = db.meta_lesen(RATE_SCHLUESSEL[zeitraum], "")
    try:
        return max(0.0, min(float(regeln.BUERO_TAGE_MAX), float(w))) if str(w) != "" else None
    except ValueError:
        return None


@dataclass
class RestWoche:
    """Eine Kalenderwoche mit noch geplanten Soll-Tagen. rest: geplante Minuten je Rest-Tag (_rest_min); n_rest: Arbeitstage je Woche je Rest-Tag;
    n: Arbeitstage je Woche für jeden Soll-Tag der Woche im Zeitraum ohne Abwesenheit (auch vergangene und schon gearbeitete);
    schon: Büro-Tage dieser Woche im Zeitraum, die schon eingetragen sind."""
    rest: list
    n_rest: list
    n: list
    schon: int

    def dst_tage(self, r) -> float:
        """Büro-Tage der Restzeit dieser Woche bei r Tagen je Woche: Ziel ist die Summe von min(1, r / n) über die Soll-Tage der Woche im Zeitraum
        (Wochen mit Feiertag, Urlaub oder am Rand des Zeitraums zählen so anteilig), ohne die schon eingetragenen, höchstens die Rest-Tage."""
        ziel = sum(min(1.0, r / n) for n in self.n)
        return min(len(self.rest), max(0.0, ziel - self.schon))

    def dst_min(self, r) -> float:
        """Büro-Minuten der Restzeit dieser Woche bei r Tagen je Woche (mit dem mittleren Tagessoll der Rest-Tage, ungerundet)."""
        return self.dst_tage(r) * sum(self.rest) / len(self.rest)


def _rest_min(d: date, t, abschnitte) -> int:
    """Noch geplante Minuten eines Rest-Tags: Tagessoll minus stundenweise Dienstbefreiung, wie geplant_min in summe (t: Eintrag oder None)."""
    return max(0, regeln.tagessoll_min(d, abschnitte) - (t.befreit if t else 0))


def _ganz_weg(d: date, t, abschnitte) -> bool:
    """Ist der Soll-Tag d ohne Arbeit eingetragen: ganztägige Abwesenheit oder ohne Zeit und ganz mit stundenweiser Dienstbefreiung gefüllt?"""
    return bool(t) and (t.art in regeln.ABWESEND or not (t.ho or t.dst or _rest_min(d, t, abschnitte)))


def _rest_wochen(tage, eigene, abschnitte, von, bis, heute) -> list:
    """Kalenderwochen (RestWoche) mit noch nicht gearbeiteten Soll-Tagen ab heute bis „bis“ (Teilzeit, Feiertage, Fasching beachtet);
    Urlaub, Krank und andere Abwesenheiten, „Krank im Dienst“ sowie Tage mit Zeiteintrag oder ganz mit stundenweiser
    Dienstbefreiung gefüllte sind keine Rest-Tage (dieselben Tage wie geplant_min in summe)."""
    im = {t.datum: t for t in tage}
    je_woche = {}
    for d in regeln.tage_im_zeitraum(max(heute, von), bis):
        t = im.get(d)
        if regeln.ist_soll_tag(d, eigene, abschnitte) and not (t and (_ganz_weg(d, t, abschnitte) or t.art == regeln.KRANK_IM_DIENST or t.ho or t.dst)):
            je_woche.setdefault(d.isocalendar()[:2], []).append(d)
    return [_rest_woche(kw, rest, im, eigene, abschnitte, von, bis) for kw, rest in je_woche.items()]


def _rest_woche(kw, rest, im, eigene, abschnitte, von, bis) -> RestWoche:
    """Eine Woche der Restzeit: ihre Soll-Tage im Zeitraum ohne Abwesenheit (für das Wochenziel) und die schon eingetragenen Büro-Tage.
    Tage der Woche außerhalb von von bis (Nachbarmonat, Nachbarjahr) zählen nicht."""
    woche = [d for d in (date.fromisocalendar(*kw, n) for n in range(1, 8)) if von <= d <= bis and regeln.ist_soll_tag(d, eigene, abschnitte)]
    da = [d for d in woche if not _ganz_weg(d, im.get(d), abschnitte)]
    schon = sum(1 for d in woche if im.get(d) and im[d].dst > 0)
    return RestWoche([_rest_min(d, im.get(d), abschnitte) for d in rest], [regeln.arbeitstage_je_woche(d, abschnitte) for d in rest],
                     [regeln.arbeitstage_je_woche(d, abschnitte) for d in da], schon)


def _ueblich(werte) -> int:
    """Der häufigste Wert, bei Gleichstand der größere (z. B. die übliche Zahl der Arbeitstage je Woche)."""
    zahl = Counter(werte)
    return max(zahl, key=lambda w: (zahl[w], w))


def _tempo(s: dict, tage, eigene, abschnitte, von: date, heute: date, ab) -> tuple:
    """Büro-Tage und gearbeitete Tage (Tag mit HO und Büro zählt als Büro-Tag) für „Automatisch“: aus der Summe s des Zeitraums, ohne gearbeiteten
    Tag dort (Monatsanfang) aus dem Jahr von „von“ bis heute (Entscheidung der Leitung 17.12.2026), damit der Monat das bisherige Tempo nimmt
    statt der Annahme RATE_OHNE_DATEN. Tage vor ab und nach heute zählen nicht, Startwerte nie (sie haben keine Tage). Rückgabe (büro, gearbeitet)."""
    if s["ho_tage"] + s["dst_tage"]:
        return s["dst_tage"], s["ho_tage"] + s["dst_tage"]
    j = summe(tage, eigene, abschnitte, date(von.year, 1, 1), min(heute, date(von.year, 12, 31)), stichtag=heute, ab=ab)
    return j["dst_tage"], j["ho_tage"] + j["dst_tage"]


def hochrechnung(tage, eigene, abschnitte, von, bis, rate_hand=None, heute=None, ab=None, start=None, zeitformat="hhmm", s=None):
    """Ausblick auf das Ende des Zeitraums von bis (Monat oder Jahr). Rückgabe None, wenn keine Soll-Zeit mehr geplant ist; keine Fehler.
    Eingaben: Tage, eigene freie Tage und Abschnitte, Zeitraum, rate_hand (0 bis BUERO_TAGE_MAX
    oder None = Automatisch), heute (Standard: heute; ab diesem Tag zählt die Restzeit), ab und start (R6): Tage vor ab zählen weder im Ist noch
    im Wochenziel, die Rest-Tage beginnen bei max(heute, von, ab); start (Startwerte, nur Jahresprognose im Jahr von ab) zählt in HO und Ist,
    nicht in den Anteil der Büro-Tage für Automatisch (der kommt nur aus erfassten Tagen).
    Eine Rechnung für die Kacheln 0–5, „Automatisch“ und „Bei diesem Tempo“ (R7, Entscheidung der Leitung 19.11.2026): je Kalenderwoche
    r Büro-Tage, je Soll-Tag der Woche im Zeitraum min(1, r / Arbeitstage je Woche laut Abschnitt), sodass kurze Wochen anteilig zählen;
    schon eingetragene Büro-Tage der Woche werden abgezogen, höchstens die Rest-Tage der Woche; Minuten mit dem Tagessoll der Rest-Tage,
    daher gilt immer gesamt = Ist + geplant. Automatisch ist dieselbe Rechnung mit rate_auto: bisheriger Anteil der Büro-Tage (Tag mit HO
    und Büro zählt als Büro-Tag, ohne gearbeiteten Tag im Zeitraum der Anteil im Jahr bis heute, _tempo) mal die übliche Zahl der Arbeitstage
    je Woche, auf eine Stelle gerundet, damit Text und Zahl zusammenpassen; ohne gearbeiteten Tag auch im Jahr RATE_OHNE_DATEN und ohne_daten True,
    dazu ende_offen (ohne_daten und kein rate_hand): die Quote am Ende käme nur aus der Annahme, Anzeige und „Zu tun“ lesen nur dieses Feld.
    auto_quote, auto_rot und auto_buero_tage kommen immer mit, auch bei rate_hand.
    buero_reicht_nicht: auch mit Büro an allen Rest-Tagen (HO am Ende = bisherige HO-Zeit) bleibt die Quote über der Grenze, gleich bei
    jeder Zahl der Arbeitstage je Woche. Quote minutengenau gegen die Grenze des Profils (regeln.ueber_grenze, genau auf der Grenze nicht rot).
    Dauern als Text im Zeitformat („hhmm“ oder „dezimal“); Antwort-Form wie bisher (test_altstand), darum keine neuen *_min-Felder.
    s: summe mit genau diesen Eingaben, wenn der Aufrufer sie schon hat (quote_ampel), sonst None."""
    dauer = partial(fmt_dauer, zeitformat=zeitformat)
    heute = heute or date.today()
    if s is None:
        s = summe(tage, eigene, abschnitte, von, bis, stichtag=heute, ab=ab, start=start)
    g, h, ist = s["geplant_min"], s["ho_min"], s["ist_min"]
    if g <= 0:
        return None
    anfang = max(von, ab) if ab else von
    gesamt = ist + g
    gr = regeln.ho_grenze_zeitraum(von, bis, heute)
    grenze = regeln.grenze_min(gesamt, gr)
    tag = tag_min(s, anfang, bis, eigene, abschnitte)
    wochen = _rest_wochen(tage, eigene, abschnitte, anfang, bis, heute)
    buero_tage_bisher, gearbeitet = _tempo(s, tage, eigene, abschnitte, von, heute, ab)
    rate_auto = runden(buero_tage_bisher / gearbeitet * _ueblich(n for w in wochen for n in w.n_rest), 1) if gearbeitet else RATE_OHNE_DATEN

    def variante(r):
        """Bei r Büro-Tagen je Woche: (HO-Minuten am Ende, Büro-Minuten und -Tage der Restzeit)."""
        dst = min(g, int(runden(sum(w.dst_min(r) for w in wochen))))   # kaufmännisch wie die Büro-Tage der Antwort (round rundet 242,5 auf 242)
        return h + g - dst, dst, sum(w.dst_tage(r) for w in wochen)

    ho_ende, buero_min, buero_tage = variante(rate_auto if rate_hand is None else rate_hand)
    ho_auto, _, auto_tage = variante(rate_auto)
    reserve = grenze - ho_ende                              # >0: so viel HO-Zeit bleibt unter der Grenze, <0: so viel zu viel
    noetig = regeln.buero_noetig(h, ist, g, gr)              # Büro-Zeit, die noch kommen muss; mehr als die geplante Zeit geht nicht
    noetig_tage = -(-noetig // tag)
    varianten = []
    for r in range(regeln.BUERO_TAGE_MAX + 1):
        ho_r = variante(r)[0]
        varianten.append({"rate": r, "quote": fmt_prozent(ho_r / gesamt), "rot": regeln.ueber_grenze(ho_r, gesamt, gr)})
    ist_monat = von.month == bis.month
    return {"jahr": von.year, "monat": von.month if ist_monat else None, "zeitraum": "monat" if ist_monat else "jahr",
            "rate": rate_auto if rate_hand is None else rate_hand, "rate_auto": rate_auto, "rate_hand": rate_hand is not None,
            "restwochen": len(wochen), "rest_tage": sum(len(w.rest) for w in wochen), "buero_tage": int(runden(buero_tage)), "buero": dauer(buero_min),
            "quote_ende": fmt_prozent(ho_ende / gesamt),
            "auto_quote": fmt_prozent(ho_auto / gesamt), "auto_rot": regeln.ueber_grenze(ho_auto, gesamt, gr), "auto_buero_tage": int(runden(auto_tage)),
            "ohne_daten": not gearbeitet, "ende_offen": not gearbeitet and rate_hand is None, "buero_reicht_nicht": regeln.ueber_grenze(h, gesamt, gr),
            "status": "ueber" if reserve < 0 else ("knapp" if reserve < tag else "sicher"),
            "reserve": dauer(abs(reserve)), "reserve_tage": abs(reserve) // tag, "reserve_min": reserve,
            "noetig": dauer(noetig), "noetig_tage": noetig_tage, "noetig_je_woche": runden(noetig_tage / len(wochen), 1),
            "tag_laenge": dauer(tag), "geplant": dauer(g), "gesamt": dauer(gesamt), "grenze80": dauer(grenze), "grenze": gr, "varianten": varianten}


def prognose(db, j: int, m=None, heute=None, zeitformat: str = "hhmm", tage=None, s=None):
    """Prognose zum Monatsende (m gesetzt) oder Jahresende (m None) mit der gemerkten Annahme der Karte; ab „ab“, im Jahr die Startwerte (R6);
    Dauern im Zeitformat („hhmm“ oder „dezimal“). tage: die Tage des Jahres (ohne Angabe aus der Datenbank; quote_ampel gibt sie mit der laufenden Uhr).
    s: die Summe des Zeitraums, wenn der Aufrufer sie schon hat (quote_ampel), sonst None.
    Ohne tage gemerkt bis zum nächsten Schreiben, je Tag, Zeitformat und Regelstand (Tempo C, 15.12.2026): Monat, Jahr, HO-Rest, „Zu tun“ und
    die Quote-Ampel ohne laufende Uhr brauchen dieselben Prognosen. Rückgabe: eine eigene tiefe Kopie (mit varianten), damit kein Aufrufer den gemerkten Wert verändert."""
    if tage is not None:
        return _prognose_rechnen(db, j, m, heute, zeitformat, tage, s)
    heute = heute or date.today()
    return copy.deepcopy(db._merken(("prognose", j, m, heute, zeitformat, konfig.regelstand_nr()), lambda: _prognose_rechnen(db, j, m, heute, zeitformat, db.tage(j), s)))


def _prognose_rechnen(db, j: int, m, heute, zeitformat: str, tage, s):
    """Rechnet die Prognose von prognose ohne Merker."""
    eigene = eigene_frei(db, (j,))
    von, bis = (date(j, m, 1), date(j, m, calendar.monthrange(j, m)[1])) if m else (date(j, 1, 1), date(j, 12, 31))
    return hochrechnung(tage, eigene, db.abschnitte(), von, bis, buero_rate(db, "monat" if m else "jahr"), heute,
                        ab=_ab(db), start=None if m else db.startwerte_jahr(j), zeitformat=zeitformat, s=s)


def jahr(db, j: int, zeitformat: str = "hhmm") -> dict:
    """Auswertung eines Jahres: je Monat und gesamt die Summen (Texte im Zeitformat „hhmm“ oder „dezimal“), dazu Urlaubsstand und Jahresprognose,
    vor_erfassung_ab (_vor_erfassung_ab: Beginn, wenn das ganze Jahr davor liegt, sonst "")."""
    ab = _ab(db)
    monate = []
    for m in range(1, 13):
        s = _monat_summe(db, j, m)
        monate.append({"monat": m, "name": MONATE[m - 1], "summe": _zahlen(s), "text": _fmt(s, zeitformat), "rot": s["quote_rot"],
                       "vor_beginn": _vor_beginn(date(j, m, calendar.monthrange(j, m)[1]), ab)})
    g = jahr_summe(db, j)
    return {"jahr": j, "monate": monate, "gesamt": _zahlen(g), "text": _fmt(g, zeitformat), "rot": g["quote_rot"], "urlaub": urlaub_stand(db, j), "jahr_prognose": prognose(db, j, zeitformat=zeitformat),
            "vor_erfassung_ab": _vor_erfassung_ab(db, date(j, 12, 31))}


def _in_tagen(s: dict, von, bis, eigene, abschnitte, zeitformat: str = "hhmm") -> dict:
    """„noch möglich“ und „überschritten“ zusätzlich als ganze Tage plus Reststunden (im Zeitformat); ein Tag = das übliche Tagessoll der Arbeitstage
    im Zeitraum (sonst 8:00)."""
    tag = tag_min(s, von, bis, eigene, abschnitte)
    return {"tag_laenge": fmt_dauer(tag, zeitformat), "rest_tage": s["ho_rest"] // tag, "rest_tage_std": fmt_dauer(s["ho_rest"] % tag, zeitformat),
            "ueber_tage": s["ueberschritten"] // tag, "ueber_tage_std": fmt_dauer(s["ueberschritten"] % tag, zeitformat)}


def _rest_block(s, von, bis, titel, eigene, abschnitte, zeitformat: str = "hhmm") -> dict:
    """Ein Block des HO-Rests (Monat oder Jahr) mit Summen s und Resttexten für den Zeitraum von bis; für horest und die Quote-Karte (quote_ampel)."""
    dauer = partial(fmt_dauer, zeitformat=zeitformat)
    return {"titel": titel, "soll": dauer(s["soll_min"]), "ist": dauer(s["ist_min"]), "geplant": dauer(s["geplant_min"]),
            "gesamt": dauer(s["plan_min"]), "grenze80": dauer(s["grenze_min"]), "ho": dauer(s["ho_min"]), "dst": dauer(s["dst_min"]),
            "rest": dauer(s["ho_rest"]), "ueberschritten": dauer(s["ueberschritten"]) if s["ueberschritten"] else "",
            "rest_min": s["ho_rest"], "ueberschritten_min": s["ueberschritten"], "quote": fmt_prozent(s["quote"]), "quote_zahl": s["quote"],
            "rot": s["quote_rot"], **_in_tagen(s, von, bis, eigene, abschnitte, zeitformat)}


def horest(db, j: int, m: int, zeitformat: str = "hhmm") -> dict:
    """Rest der Homeoffice-Zeit für einen Monat und das Jahr: zwei Blöcke mit Soll, Ist, Grenze, HO, Büro (dst), Rest (Dauern im Zeitformat) und Quote
    (Text und quote_zahl als Anteil 0–1 oder None für den Ring), dazu die Prognosen für Monat und Jahr."""
    _, eigene, abschnitte, _ = _kontext(db, j)
    block = partial(_rest_block, eigene=eigene, abschnitte=abschnitte, zeitformat=zeitformat)
    return {"jahr": j, "monat": m, "jahr_prognose": prognose(db, j, zeitformat=zeitformat), "monat_prognose": prognose(db, j, m, zeitformat=zeitformat),
            "monat_block": block(_monat_summe(db, j, m), date(j, m, 1), date(j, m, calendar.monthrange(j, m)[1]), f"{MONATE[m - 1]} {j}"),
            "jahr_block": block(jahr_summe(db, j), date(j, 1, 1), date(j, 12, 31), f"Jahr {j}")}


def quote_ampel(db, jetzt: datetime, zeitformat: str = "hhmm", jahr: int | None = None, monat: int | None = None) -> dict:
    """Quote-Ampeln (A6, Jahr seit Auftrag 29.11.2026): Büro-Zeit, die bis Monatsende bzw. bis 31.12. noch nötig ist, damit die Quote die Grenze
    einhält (regeln.buero_noetig, regeln.quote_ampel). Restzeit = geplant_min aus summe ab heute (Urlaub, Feiertage, Abschnitte wie dort), ab „ab“ (R6),
    im Jahr mit den Startwerten wie die Quote im Jahr (jahr_summe). Die heute gestartete Stempeluhr zählt so, wie „Gehen“ jetzt buchen würde
    (Pause nach Regel); seit einem früheren Tag zählt sie nicht.
    Eingaben: Db, jetzt (Uhrzeit ohne Versatz), Zeitformat, jahr und monat (ohne Angabe der laufende Monat). Rückgabe: oben die Ampel des Monats
    (stufe, noetig(_min), geplant(_min), quote, jetzt_rot, grenze, laeuft), unter „jahr“ die des Jahres (ohne laeuft); ein vergangener Zeitraum
    hat nichts mehr zu steuern: {"stufe": ""}. Dazu je Zeitraum, der heute enthält, „karte“ (Auftrag 14.12.2026, E2): alles, was die Quote-Karte
    zeigt, mit derselben Uhr gerechnet (_karte_monat, _karte_jahr); bei gestoppter Uhr gleich /api/monat, /api/horest und /api/jahr. Vergangene
    und künftige Zeiträume ändern sich mit der Uhr nicht und bekommen keine. Im Modus „ohne Grenze“ nur die Karten, Stufe leer (ohne laufendes Jahr
    nur {"stufe": ""}); in den Modi mit einem Ort (keine Quote) nur {"stufe": ""}. Keine Fehler (jahr und monat prüft die Route)."""
    heute = jetzt.date()
    modus = konfig.fuer(heute)["ho_modus"]
    if modus not in MODI_MIT_QUOTE:
        return {"stufe": ""}
    jahr, monat = jahr or heute.year, monat or heute.month
    tage, eigene, abschnitte, _ = _kontext(db, jahr)
    laufend = _laufend_heute(db, jetzt, heute)
    if laufend:
        tage = _mit_laufender_uhr(tage, heute, laufend)
    ab, start, soll_ab = _ab(db), db.startwerte_jahr(jahr), _soll_ab(db)
    von = date(jahr, monat, 1)
    bis = date(jahr, monat, calendar.monthrange(jahr, monat)[1])
    j_von, j_bis = date(jahr, 1, 1), date(jahr, 12, 31)
    s_monat = summe(tage, eigene, abschnitte, von, bis, stichtag=heute, ab=ab, soll_ab=soll_ab)                  # eine Summe je Zeitraum für Ampel und Karte
    s_jahr = summe(tage, eigene, abschnitte, j_von, j_bis, stichtag=heute, ab=ab, start=start, soll_ab=soll_ab)
    tage_prognose = tage if laufend else None                                                  # ohne Uhr die gemerkten Prognosen der Routen
    karte = {"karte": _karte_monat(db, s_monat, tage_prognose, (eigene, abschnitte), heute, zeitformat, von, bis)} if von <= heute <= bis else {}
    karte_jahr = {"karte": _karte_jahr(db, s_jahr, tage_prognose, heute, zeitformat, jahr)} if jahr == heute.year else {}
    if modus != MODUS_GRENZE:
        return {"stufe": "", **karte, "jahr": {"stufe": "", **karte_jahr}} if karte_jahr else {"stufe": ""}
    m = _ampel_aus(s_monat, heute, zeitformat, von, bis)
    if m["stufe"]:
        m["laeuft"] = bool(laufend) and von <= heute <= bis
    return {**m, **karte, "jahr": {**_ampel_aus(s_jahr, heute, zeitformat, j_von, j_bis), **karte_jahr}}


def _karte_monat(db, s: dict, tage, frei_abschnitte: tuple, heute: date, zeitformat: str, von: date, bis: date) -> dict:
    """Zahlen der Quote-Karte des Monats von bis wie /api/monat (summe, text, rot, monat_prognose) und /api/horest (monat_block) aus der
    Monatssumme s (wie _monat_summe, aber mit laufender Uhr, wenn quote_ampel sie eingesetzt hat), den Tagen tage für die Prognose (dieselbe Uhr; None ohne Uhr) und
    frei_abschnitte (eigene freie Tage und Abschnitte wie _kontext). Keine Fehler."""
    eigene, abschnitte = frei_abschnitte
    return {"summe": _zahlen(s), "text": _fmt(s, zeitformat), "rot": s["quote_rot"],
            "monat_block": _rest_block(s, von, bis, f"{MONATE[von.month - 1]} {von.year}", eigene, abschnitte, zeitformat),
            "monat_prognose": prognose(db, von.year, von.month, heute=heute, zeitformat=zeitformat, tage=tage, s=s)}


def _karte_jahr(db, g: dict, tage, heute: date, zeitformat: str, j: int) -> dict:
    """Zahlen der Quote-Karte des Jahres j wie /api/jahr (gesamt, text, rot, jahr_prognose) aus der Jahressumme g (wie jahr_summe,
    aber mit laufender Uhr) und den Tagen tage für die Prognose (dieselbe Uhr; None ohne Uhr). Keine Fehler."""
    return {"gesamt": _zahlen(g), "text": _fmt(g, zeitformat), "rot": g["quote_rot"],
            "jahr_prognose": prognose(db, j, heute=heute, zeitformat=zeitformat, tage=tage, s=g)}


def jahr_nicht_zu_halten(db, heute: date) -> bool:
    """Zählregel Quote rot in „Zu tun“ (Abnahme 30.11.2026): True, wenn die Quote des Jahres von heute auch mit Büro in der ganzen geplanten
    Restzeit über der Grenze bliebe (Quote-Ampel des Jahres AMPEL_ROT, mit Startwerten wie jahr_summe, ohne laufende Uhr). Ein erster HO-Tag allein
    ist so noch kein Verstoß. Eingaben: Db, Stichtag. Keine Fehler."""
    j = heute.year
    tage, eigene, abschnitte, _ = _kontext(db, j)
    a = _ampel(tage, eigene, abschnitte, heute, _ab(db), "hhmm", date(j, 1, 1), date(j, 12, 31), db.startwerte_jahr(j))
    return a["stufe"] == regeln.AMPEL_ROT


def _ampel(tage, eigene, abschnitte, heute: date, ab, zeitformat: str, von: date, bis: date, start=None) -> dict:
    """Eine Quote-Ampel für den Zeitraum von bis mit Stichtag heute (Grenze, die heute bzw. ab Beginn eines künftigen Zeitraums gilt);
    vor heute zu Ende: {"stufe": ""}."""
    return _ampel_aus(summe(tage, eigene, abschnitte, von, bis, stichtag=heute, ab=ab, start=start), heute, zeitformat, von, bis)


def _ampel_aus(s: dict, heute: date, zeitformat: str, von: date, bis: date) -> dict:
    """Die Quote-Ampel des Zeitraums von bis aus seiner Summe s (Stichtag heute); vor heute zu Ende: {"stufe": ""}. Keine Fehler."""
    if bis < heute:
        return {"stufe": ""}
    h, ist, g, gr = s["ho_min"], s["ist_min"], s["geplant_min"], regeln.ho_grenze_zeitraum(von, bis, heute)
    noetig = regeln.buero_noetig(h, ist, g, gr)
    dauer = partial(fmt_dauer, zeitformat=zeitformat)
    return {"stufe": regeln.quote_ampel(h, ist, g, gr), "noetig_min": noetig, "noetig": dauer(noetig), "geplant_min": g, "geplant": dauer(g),
            "quote": fmt_prozent(s["quote"]), "jetzt_rot": regeln.ueber_grenze(h, ist, gr), "grenze": gr}


def _laufend_heute(db, jetzt: datetime, heute_: date):
    """(HO, Büro) des heutigen Tages in Minuten, wie stempel.stop die heute gestartete Uhr jetzt buchen würde (Tagesrechnung mit Pflichtpause
    und Kappzeit über alle Einträge, stempel.gehen_jetzt); sonst None. Minuten ohne Runden (K4)."""
    return stempel.gehen_jetzt(db, jetzt, heute_)


def _mit_laufender_uhr(tage, heute_: date, je_ort: tuple) -> list:
    """Tage mit dem heutigen Tag samt laufender Zeit (je_ort: HO und Büro des Tages nach „Gehen“): so zählt summe ihn wie nach „Gehen“."""
    alt = next((t for t in tage if t.datum == heute_), None) or regeln.Tag(heute_)
    return [t for t in tage if t.datum != heute_] + [replace(alt, ho=je_ort[0], dst=je_ort[1])]


def _uebertrag(db, j: int):
    """Resturlaub aus dem Vorjahr: (Wert, automatisch berechneter Wert, von Hand festgelegt?).
    Automatisch = Rest des Vorjahres (Anspruch + dessen Übertrag - nach der Frist weggefallener Übertrag (_frist) - genommen), nie unter 0; ab dem ersten Jahr mit Einträgen gerechnet,
    mit Startwerten ab dem Jahr von „ab“ (R6: davor zählt nichts, dort zählt der Start-Urlaub als genommen).
    Die Reste der Vorjahre sind je Datenstand, Regelstand und Tag gemerkt (im laufenden Jahr gilt die Regel von heute, konfig.fuer_jahr): sonst rechnet jede Abfrage alle Jahre ab dem ersten neu durch."""
    alle = db.tage_alle()
    sw = db.startwerte_lesen()
    erstes = sw.ab.year if sw else (alle[0].datum.year if alle else j)
    hand, regelstand = db.jahr_einstellung(j)["uebertrag"], (konfig.regelstand_nr(), date.today())
    if j <= erstes:
        return (0.0 if hand is None else hand), 0.0, hand is not None
    with db.lock, _UEBERTRAG_SCHLOSS:                     # Reihenfolge wie woche._summe: erst die Datenbank, dann der Merker (keine Verklemmung)
        m = db.__dict__.get("_reste")
        if m is None or m["gen"] != db.gen or m["regelstand"] != regelstand:
            # Startwerte kommen über den Sync auch ohne „geändert ab“: ändern sie sich, gilt kein gemerkter Rest mehr
            # „Resturlaub behalten“ ist eine Einstellung ohne Tagesbezug (geaendert_seit meldet sie nicht): ändert sie sich, alles neu
            behalten = db.meta_mit(RESTURLAUB_BEHALTEN.format(""))
            weiter = m and m["regelstand"] == regelstand and m["erstes"] == erstes and m["startwerte"] == sw and m["behalten"] == behalten
            seit = db.geaendert_seit(m["gen"]) if weiter else ALLES
            gueltig = {y: r for y, r in m["rest"].items() if y < seit.year} if seit.year > erstes else {}     # Reste der Jahre vor der Änderung bleiben
            naechstes = erstes + len(gueltig)
            m = db.__dict__["_reste"] = {"gen": db.gen, "regelstand": regelstand, "erstes": erstes, "startwerte": sw, "behalten": behalten,
                                         "rest": gueltig, "eingang": gueltig[naechstes - 1] if gueltig else 0.0, "naechstes": naechstes}
        while m["naechstes"] < j:                        # Rest am Ende jedes Jahres bis zum Vorjahr von j
            y = m["naechstes"]
            ein = db.jahr_einstellung(y)
            eingang = m["eingang"] if ein["uebertrag"] is None else ein["uebertrag"]
            genommen = jahr_summe(db, y)["urlaub"]
            m["rest"][y] = m["eingang"] = max(0.0, erholung(db, y) + zusatzurlaub(db, y) + eingang - _frist(db, y, eingang)["offen"] - genommen)
            m["naechstes"] = y + 1
        auto = m["rest"][j - 1]
    return (auto if hand is None else hand), auto, hand is not None


def zusatzurlaub(db, j: int) -> int:
    """Zusatzurlaub des Jahres j in Tagen (ur.zusatzurlaub mit den Abschnitten): zählt zum Jahresanspruch, nicht zum gespeicherten Erholungsurlaub."""
    return ur.zusatzurlaub(j, db.abschnitte())


def erholung(db, j: int) -> float:
    """Erholungsurlaub des Jahres j zum Rechnen: der Anspruch (db.jahr_einstellung), mit der Regel elternzeit_kuerzen um 1/12 je
    vollem Monat Elternzeit gekürzt (ur.erholung_gekuerzt). Gespeichert wird nie der gekürzte Wert, sonst kürzte jedes Speichern noch einmal."""
    return ur.erholung_im_jahr(db.jahr_einstellung(j)["anspruch"], j, db.abschnitte())


def zusatz_im_uebertrag(db, j: int, uebertrag: float) -> float:
    """Anteil Zusatzurlaub am Übertrag „uebertrag“ aus j − 1 ins Jahr j (ur.zusatz_im_rest). Für die Frist: dieser Teil wird nicht
    angespart (ur.frist_offen_teilen). Keine Fehler."""
    return ur.zusatz_im_rest(uebertrag, erholung(db, j - 1), zusatzurlaub(db, j - 1))

def resturlaub_behalten(db, j: int) -> bool:
    """„Resturlaub behalten“ für das Urlaubsjahr j (Angestellte): der Übertrag aus j − 1 hat dann keine Frist."""
    return db.meta_lesen(RESTURLAUB_BEHALTEN.format(j), "0") == "1"


def _dienst(j: int) -> str:
    """Dienstverhältnis im Urlaubsjahr j (Regel dienstverhaeltnis am 01.01.)."""
    return konfig.fuer(date(j, 1, 1))["dienstverhaeltnis"]


def _behalten_moeglich(j: int) -> bool:
    """„Resturlaub behalten“ gibt es nur, wo der Übertrag ins Jahr j eine Frist mit Verfall „voraussichtlich“ hat (Angestellte und andere)."""
    return j - 1 >= ur.FRIST_AB_HERKUNFT and _dienst(j) == ur.DIENST_ANGESTELLT


def _frist_regel(db, j: int):
    """Frist für den Übertrag ins Urlaubsjahr j: (Frist, ansparen?, sicher?) oder None (Herkunft vor ur.FRIST_AB_HERKUNFT oder
    „Resturlaub behalten“). Beamte Bayern: bis 30.06., Ansparen, wenn das Modul „angespart“ zur Frist an ist, Verfall sicher.
    Eigene Frist: Tag aus resturlaub_frist, Ansparen wie Beamte Bayern nur mit resturlaub_ansparen, Verfall sicher (beide Regeln am 01.01. wie das Dienstverhältnis).
    Angestellte und andere: bis 31.03., ohne Ansparen, Verfall nur voraussichtlich (der Arbeitgeber muss vorher hingewiesen haben)."""
    if j - 1 < ur.FRIST_AB_HERKUNFT:
        return None
    w = konfig.fuer(date(j, 1, 1))
    dienst = w["dienstverhaeltnis"]
    if dienst == ur.DIENST_ANGESTELLT and resturlaub_behalten(db, j):
        return None
    if dienst == ur.DIENST_EIGEN:
        f, ansparen = date(j, *map(int, w["resturlaub_frist"].split("-"))), w["resturlaub_ansparen"]
    else:
        f, ansparen = ur.frist(j, dienst == ur.DIENST_BEAMTE_BY), dienst == ur.DIENST_BEAMTE_BY
    return f, ansparen and "angespart" not in konfig.fuer(f)["module_aus"], dienst != ur.DIENST_ANGESTELLT


KEINE_FRIST = {"frist": None, "offen": 0.0, "angespart": 0.0, "verfallen": 0.0, "sicher": False, "ansparen": False}


def _frist(db, j: int, uebertrag: float) -> dict:
    """Zählregel Resturlaub-Frist (ur.frist_verfall) für den Übertrag „uebertrag“ ins Jahr j: {frist (date oder None), offen (nach der Frist
    aus dem Jahr weggefallen), angespart, verfallen, sicher, ansparen}. Urlaub bis zur Frist zählt ab „ab“; die Start-Urlaubstage (R6) zählen
    für die Person günstig vor der Frist. Ein Konto von Hand des Vorjahres zählt auf den Höchstwert. Angespart wird nur der Teil aus Erholungsurlaub
    (ur.frist_offen_teilen), Zusatzurlaub im Übertrag verfällt. Ohne Frist: KEINE_FRIST. Keine Fehler."""
    regel = _frist_regel(db, j)
    if regel is None:
        return KEINE_FRIST
    f, ansparen, sicher = regel
    tage, eigene, abschnitte, _ = _kontext(db, j)
    bis_frist = summe(tage, eigene, abschnitte, date(j, 1, 1), f, ab=_ab(db), start=db.startwerte_jahr(j))["urlaub"]
    hand = next((k.tage for k in db.konten() if k.herkunft == j - 1), 0)
    aus_erholung, _ = ur.frist_offen_teilen(uebertrag, zusatz_im_uebertrag(db, j, uebertrag), bis_frist)
    # Angespart wird nur Erholungsurlaub (Höchstgrenze: Hälfte des Erholungsurlaubs ohne Zusatz); ein Rest an Zusatzurlaub verfällt an der Frist
    _, angespart, _ = ur.frist_verfall(aus_erholung, 0, erholung(db, j - 1), hand, ansparen)
    offen = max(0.0, float(uebertrag - bis_frist))
    verfallen = offen - angespart
    return {"frist": f, "offen": offen, "angespart": angespart, "verfallen": verfallen, "sicher": sicher, "ansparen": ansparen}


def frist_stand(db, j: int) -> dict:
    """Frist des geltenden Übertrags ins Jahr j (wie _frist); für Konten und Zu tun."""
    return _frist(db, j, _uebertrag(db, j)[0])


def konten(db, bis_jahr: int, heute: date | None = None) -> list:
    """Konten angesparten Urlaubs (ur.Konto): die gespeicherten (von Hand) und für die Herkunftsjahre ab ur.FRIST_AB_HERKUNFT bis bis_jahr − 1
    der automatisch angesparte Zuschlag (_frist), buchbar ab dem Tag nach der Frist. Mit heute nur Zuschläge, deren Frist vor heute liegt
    (Anzeige: das Konto entsteht erst am Tag nach der Frist); ohne heute auch künftige (Buchen und Planen prüfen zuschlag_ab).
    Abgeleitet, nie gespeichert: zwei Geräte und alte Sicherungen zählen nichts doppelt. Nach Herkunftsjahr sortiert. Keine Fehler."""
    alle = {k.herkunft: k for k in db.konten()}
    for y in range(ur.FRIST_AB_HERKUNFT, bis_jahr):
        fr = frist_stand(db, y + 1)
        if fr["angespart"] and (heute is None or heute > fr["frist"]):
            hand = alle[y].tage if y in alle else 0
            alle[y] = ur.Konto(y, hand + fr["angespart"], fr["angespart"], fr["frist"] + timedelta(days=1))
    return [alle[y] for y in sorted(alle)]


def familientage_aktiv(db, j: int) -> bool:
    """Familientage (10 zusätzliche Tage gegen 10 %) sind je Jahr abschaltbar und standardmäßig aus."""
    return str(db.meta_lesen(f"familientage_{j}", "0")) == "1"


def urlaub_stand(db, j: int) -> dict:
    """Stand des Urlaubs eines Jahres: Anspruch (inkl. Zusatzurlaub; erholung = Erholungsurlaub ungekürzt, anspruch_hand = von der Person eingetragen statt nach Regel, anspruch_regel = Wert der Regel, zusatzurlaub = davon Zusatz, elternzeit_kuerzung = Kürzung wegen Elternzeit, schon abgezogen), Übertrag, genommen, Rest (nach der Frist ohne den weggefallenen Übertrag; heute = date.today()), Frist des Übertrags
    (frist ISO oder "", frist_vorbei, frist_offen, frist_angespart, frist_verfallen, frist_sicher, frist_ansparen, resturlaub_behalten, behalten_moeglich; Regeln dienstverhaeltnis, resturlaub_frist, resturlaub_ansparen am 01.01.), Gleittage, Familientage, angesparte Konten und Monatsverlauf,
    dazu die Zähler Sonderurlaub, Dienstbefreiung (ganze Tage, stundenweise Minuten und Tage; ohne Limit) und Kind krank mit Jahreslimit, Rest und Dienstverhältnis des Jahres (R5, N5; beide ziehen nichts vom Urlaub ab). Mit Startwerten (R6) zählen
    Start-Urlaub, -Gleittage und -Kind krank im Jahr von ab mit (Felder *_start); im Verlauf zieht der Monat von ab den Start-Urlaub ab.
    vor_erfassung_ab: Beginn der Erfassung, wenn das ganze Jahr davor liegt (_vor_erfassung_ab), sonst ""."""
    ein = db.jahr_einstellung(j)
    uebertrag, uebertrag_auto, uebertrag_hand = _uebertrag(db, j)
    s = jahr_summe(db, j)
    sw, ab = db.startwerte_jahr(j), _ab(db)
    heute = date.today()                                    # erst zur Laufzeit: die Frist ist ein Stichtag (vorher zählt der Übertrag ganz)
    alle_konten = konten(db, j, heute)
    genommen = angespart_genommen(db)
    verf = ur.angespart_verfuegbar(alle_konten, j, genommen)
    liste = [{"herkunft": k.herkunft, "tage": k.tage, "genommen": genommen.get(k.herkunft, 0), "rest": k.tage - genommen.get(k.herkunft, 0),
              "nutzbar": k.herkunft in verf, "automatisch": k.zuschlag, "von_hand": k.tage - k.zuschlag,
              "automatisch_ab": k.zuschlag_ab.isoformat() if k.zuschlag_ab else ""} for k in alle_konten]
    fr = _frist(db, j, uebertrag)
    vorbei = bool(fr["frist"]) and heute > fr["frist"]
    weg = fr["offen"] if vorbei else 0                      # erst nach der Frist sinkt der Rest wirklich
    # Monatsweise Stand des Erholungsurlaubs (wie Blatt „Urlaub“ der Excel-Datei); nach der Frist fällt im Monat der Frist der offene Übertrag weg
    zusatz = zusatzurlaub(db, j)
    gekuerzt = erholung(db, j)
    anspruch = gekuerzt + zusatz                         # Jahresanspruch inkl. Zusatzurlaub, Elternzeit gekürzt; ein["anspruch"] bleibt der Erholungsurlaub (Eingabe)
    rest, verlauf = anspruch + uebertrag, []
    for m in range(1, 13):
        sm = _monat_summe(db, j, m)
        start = sw.urlaub if sw and sw.ab.month == m else 0
        rest -= sm["urlaub"] + start + (weg if vorbei and fr["frist"].month == m else 0)
        verlauf.append({"monat": MONATE[m - 1], "genommen": sm["urlaub"], "angespart": sm["angespart"], "gleittage": sm["gleittage"], "rest_nach": rest,
                        "start": start, "vor_beginn": _vor_beginn(date(j, m, calendar.monthrange(j, m)[1]), ab)})
    return {"jahr": j, "anspruch": anspruch, "erholung": ein["anspruch"], "anspruch_hand": db.eigener_anspruch(j) is not None, "anspruch_regel": db.anspruch_regel(j), "zusatzurlaub": zusatz, "elternzeit_kuerzung": ein["anspruch"] - gekuerzt,
            "genommen": s["urlaub"], "uebertrag": uebertrag, "uebertrag_auto": uebertrag_auto, "uebertrag_hand": uebertrag_hand,
            "rest": ur.erholung_rest(anspruch + uebertrag - weg, s["urlaub"]),
            "frist": fr["frist"].isoformat() if fr["frist"] else "", "frist_vorbei": vorbei, "frist_offen": fr["offen"], "frist_angespart": fr["angespart"],
            "frist_verfallen": fr["verfallen"], "frist_sicher": fr["sicher"], "frist_ansparen": fr["ansparen"],
            "resturlaub_behalten": resturlaub_behalten(db, j), "behalten_moeglich": _behalten_moeglich(j),
            "gleittage": s["gleittage"], "gleittage_max": regeln.gleittage_max(j), "gleittage_rest": max(0, regeln.gleittage_max(j) - s["gleittage"]),
            "familientage_aktiv": familientage_aktiv(db, j), "familientage": s["familientage"], "familientage_max": regeln.familientage_max(j),
            "familientage_rest": max(0, regeln.familientage_max(j) - s["familientage"]),
            "sonderurlaub": s["sonderurlaub"], "dienstbefreiung": s["dienstbefreiung"], "befreit_min": s["befreit_min"], "befreit_tage": s["befreit_tage"],
            "kind_krank": s["kind_krank"], "kind_krank_max": regeln.kind_krank_max(j), "kind_krank_dienst": konfig.fuer_jahr(j)["kind_krank_dienst"], **{k: konfig.fuer(date(j, 1, 1))[k] for k in ("dienstverhaeltnis", *konfig.RESTURLAUB_FRIST_EIGEN)},
            "kind_krank_rest": max(0, regeln.kind_krank_max(j) - s["kind_krank"]),
            "urlaub_start": sw.urlaub if sw else 0, "gleittage_start": sw.gleittage if sw else 0, "kind_krank_start": sw.kind_krank if sw else 0,
            "angespart_genommen_jahr": s["angespart"], "konten": liste,
            "naechstes_konto": ur.naechstes_konto(verf), "verlauf": verlauf, "eigene_frei": [d.isoformat() for d in sorted(ein["eigene_frei"])],
            "vor_erfassung_ab": _vor_erfassung_ab(db, date(j, 12, 31))}


BRUECKE_RAND = timedelta(days=14)                          # so weit über das Jahr hinaus zählen freie Tage einer Brücke (Jahreswechsel)
BRUECKE_TEXT = "Mit {n} Urlaubstag{e} {tage} hast du {frei} Tage frei ({von} bis {bis}{anlass})"
BRUECKE_EINZELN = 2                                        # bis zu so vielen Urlaubstagen nennt der Satz jeden Tag („am Fr 07.05. und …“)
BRUECKE_UEBER_REST, BRUECKE_OFFEN = "ueber_rest", "offen"   # Status, wie BRUECKE_STATUS in urlaub.js
BRUECKE_GESCHENKT_EIN = "+1 Tag geschenkt durch {tag} ({name})"   # Zeile der Karte: was der Feiertag gegenüber einer normalen Woche dazugibt
BRUECKE_GESCHENKT = "+{n} Tage geschenkt ({namen})"


def _wt_tag(d: date) -> str:
    """Tag als „Fr 15.05.“."""
    return f"{WT[d.weekday()]} {d:%d.%m.}"


def brueckentage(db, j: int, heute: date = None, rest=None) -> list:
    """Brückentage-Vorschlag der Seite Urlaub (ur.brueckentage) für das Jahr j: Urlaubstage nur im Jahr j, ab heute (Vorgabe date.today()),
    nur an Tagen ohne Eintrag: jeder Eintrag sperrt den Tag, auch schon eingetragener oder geplanter Urlaub (geplante Tage sind normale Einträge),
    ein Vorschlag mit einem solchen Tag erscheint gar nicht (Entscheidung des Entwicklers 06.12.2026). Frei ist, wer am Tag kein Soll hat
    (regeln.ist_soll_tag: Feiertage, 24./31.12., eigene freie Tage, Teilzeit und Elternzeit). Ausgewählt werden die besten (ur.brueckentage,
    höchstens ur.BRUECKE_ANZAHL), angezeigt nach Datum (von, bis, erster Urlaubstag), damit die Liste sich wie ein Kalender liest; rang behält
    die Güte (0 = bester). rest: Rest des Erholungsurlaubs wie auf der Urlaubskarte, None = selbst aus urlaub_stand rechnen
    (die Route reicht ihn durch). Leer, wenn das Modul Urlaub aus ist.
    geschenkt = Feiertage an Soll-Tagen im freien Block (namen ist darauf schon beschränkt), beste = bester Vorschlag je Feiertag (_bruecke_beste).
    Rückgabe: [{"urlaub": [JJJJ-MM-TT], "von", "bis", "tage", "frei", "anlass", "text", "name", "zeitraum", "sterne", "geschenkt", "geschenkt_text",
    "rang", "status", "beste"}]. Keine Fehler."""
    if "urlaub" in (konfig.CFG.get("module_aus") or []):
        return []
    heute = heute or date.today()
    rest = urlaub_stand(db, j)["rest"] if rest is None else rest
    jahre = (j - 1, j, j + 1)
    eigene, abschnitte = eigene_frei(db, jahre), db.abschnitte()
    # Anlass ist nur ein benannter Tag, der sonst ein Soll-Tag wäre: am Wochenende (auch bei Samstag als Arbeitstag, Soll gibt es nur Mo–Fr)
    # oder am freien Teilzeit-Tag bringt er nichts
    namen = {d: n for d, n in tag_namen(db, jahre).items() if d.weekday() < 5 and regeln.ist_planmaessiger_arbeitstag(d, abschnitte)}
    arten = {t.datum: t.art for y in jahre for t in db.tage(y)}
    start, ende = date(j, 1, 1) - BRUECKE_RAND, date(j, 12, 31) + BRUECKE_RAND
    tage = [start + timedelta(days=i) for i in range((ende - start).days + 1)]
    vorschlaege = ur.brueckentage(tage, partial(_bruecke_arbeitet, eigene=eigene, abschnitte=abschnitte), namen,
                                  lambda d: d.year == j and d >= heute and d not in arten, lambda d: regeln.ist_werktag(d, eigene))
    vergeben = set()
    r = [{**_bruecke(url, von, bis, namen), "rang": rang, "status": _bruecke_status(url, rest), "beste": _bruecke_beste(von, bis, namen, vergeben)}
         for rang, (url, von, bis) in enumerate(vorschlaege)]
    return sorted(r, key=lambda v: (v["von"], v["bis"], v["urlaub"][0]))


def _bruecke_beste(von: date, bis: date, namen: dict, vergeben: set) -> bool:
    """True für den besten Vorschlag je Feiertag: keiner seiner geschenkten Tage gehört schon einem besseren (Aufruf in der Reihenfolge rang).
    Nach Datum statt Namen, damit Neujahr j und j + 1 (BRUECKE_RAND) getrennt bleiben; über Tage statt Hauptnamen, damit Ostern vor und nach
    den Feiertagen nur einmal oben steht (Entscheidung des Entwicklers 13.12.2026). Merkt die Tage des besten in vergeben."""
    tage = {d for d in namen if von <= d <= bis}
    if tage & vergeben:
        return False
    vergeben |= tage
    return True


def _bruecke_status(url: list, rest) -> str:
    """Status eines Vorschlags: „ueber_rest“ (mehr Urlaubstage als rest, nur Erholungsurlaub; angesparter Urlaub zählt nie dazu) oder „offen“."""
    return BRUECKE_UEBER_REST if len(url) > rest else BRUECKE_OFFEN


def _bruecke_arbeitet(d: date, eigene, abschnitte):
    """Zustand eines Tags für ur.brueckentage: True = Soll-Tag, False = frei, None = im Abschnitt ohne Stunden (Elternzeit, zählt nicht als gewonnen)."""
    if regeln.ohne_stunden(regeln.abschnitt_fuer(d, abschnitte)):
        return None
    return regeln.ist_soll_tag(d, eigene, abschnitte)


def _bruecke(url: list, von: date, bis: date, namen: dict) -> dict:
    """Ein Vorschlag als Antwort mit Satz für die Karte; anlass = die Namen der freien Tage im Zeitraum, name = der Tag, den die Brücke spart
    (_bruecke_hauptname), zeitraum = die Urlaubstage mit Wochentag, geschenkt = die benannten Tage im Zeitraum mit Zeile _bruecke_geschenkt,
    sterne = ur.bruecke_sterne nach geschenkten Tagen."""
    tage = [d for d in sorted(namen) if von <= d <= bis]
    benannt = list(dict.fromkeys(namen[d] for d in tage))
    anlass = ", ".join(benannt)
    frei = (bis - von).days + 1
    text = BRUECKE_TEXT.format(n=len(url), e="en" if len(url) > 1 else "", tage=_bruecke_tage(url), frei=frei,
                               von=_wt_tag(von), bis=_wt_tag(bis), anlass=f", {anlass}" if anlass else "")
    return {"urlaub": [d.isoformat() for d in url], "von": von.isoformat(), "bis": bis.isoformat(), "tage": len(url), "frei": frei, "anlass": anlass,
            "text": text, "name": namen[_bruecke_hauptname(tage, url)] if tage else "", "zeitraum": _bruecke_zeitraum(url),
            "sterne": ur.bruecke_sterne(len(url), len(tage)), "geschenkt": len(tage), "geschenkt_text": _bruecke_geschenkt(tage, namen, anlass)}


def _bruecke_geschenkt(tage: list, namen: dict, anlass: str) -> str:
    """Zeile „+1 Tag geschenkt durch Mo 01.11. (Allerheiligen)“ bzw. „+2 Tage geschenkt (Karfreitag, Ostermontag)“; leer ohne geschenkten Tag."""
    if len(tage) == 1:
        return BRUECKE_GESCHENKT_EIN.format(tag=_wt_tag(tage[0]), name=namen[tage[0]])
    return BRUECKE_GESCHENKT.format(n=len(tage), namen=anlass) if tage else ""


def _bruecke_hauptname(benannt: list, url: list) -> date:
    """Der benannte Tag, den die Brücke spart: einer zwischen erstem und letztem Urlaubstag vor einem außerhalb, dann der mit dem kleinsten
    Abstand zu einem Urlaubstag, bei Gleichstand der spätere. Am Jahreswechsel hieße der Vorschlag Mo 04.–Di 05.01.2027 sonst nach dem
    ersten Tag „Silvester“, gespart wird aber der 06.01. Eingaben: benannte Tage (nicht leer), Urlaubstage (nicht leer). Keine Fehler."""
    return min(benannt, key=lambda d: (not url[0] <= d <= url[-1], min(abs((d - u).days) for u in url), -d.toordinal()))


def _bruecke_tage(url: list) -> str:
    """Die Urlaubstage für den Satz: bis BRUECKE_EINZELN „am Fr 07.05. und Mo 10.05.“, ein Stück „von Mo 25.10. bis Do 28.10.“,
    mehrere Teilstücke „(Mo 22.–Do 25.03. und Di 30.03.–Fr 02.04.)“."""
    if len(url) <= BRUECKE_EINZELN:
        return "am " + _bruecke_zeitraum(url)
    if len(_stuecke(url)) == 1:
        return f"von {_wt_tag(url[0])} bis {_wt_tag(url[-1])}"
    return f"({_bruecke_zeitraum(url)})"


def _bruecke_zeitraum(url: list) -> str:
    """Die Urlaubstage kurz für die Karte: bis BRUECKE_EINZELN „Fr 07.05. und Mo 10.05.“, ein Stück „Mo 25.10.–Do 28.10.“,
    mehrere Teilstücke „Mo 22.–Do 25.03. und Di 30.03.–Fr 02.04.“."""
    if len(url) <= BRUECKE_EINZELN:
        return " und ".join(map(_wt_tag, url))
    teile = list(map(_stueck, _stuecke(url)))
    if len(teile) == 1:
        return f"{_wt_tag(url[0])}–{_wt_tag(url[-1])}"
    return f"{', '.join(teile[:-1])} und {teile[-1]}"


def _stuecke(url: list) -> list:
    """Die Urlaubstage als Teilstücke aufeinanderfolgender Tage."""
    stuecke = [[url[0]]]
    for d in url[1:]:
        if (d - stuecke[-1][-1]).days == 1:
            stuecke[-1].append(d)
        else:
            stuecke.append([d])
    return stuecke


def _stueck(tage: list) -> str:
    """Ein Teilstück als „Fr 07.05.“, „Mo 22.–Do 25.03.“ (ein Monat) oder „Di 30.03.–Fr 02.04.“."""
    a, b = tage[0], tage[-1]
    if a == b:
        return _wt_tag(a)
    return f"{WT[a.weekday()]} {a:%d.}–{_wt_tag(b)}" if a.month == b.month else f"{_wt_tag(a)}–{_wt_tag(b)}"


ATTEST_AB_TAG = 4                                           # ab diesem Kranktag einer Phase ist ein Attest nötig
ATTEST_FEHLT = f"Attest fehlt (ab Tag {ATTEST_AB_TAG})"
KRANK_STATUS = ("attest", "ohne", "fehlt", "dienst", "frei")  # Status einer Krankphase; die Oberfläche braucht für jeden einen Text


def krank(db, j: int, heute: date = None) -> dict:
    """Kranktage eines Jahres als Liste und in Phasen (Tage in Folge), mit Hinweis „Attest fehlt“ ab dem 4. Tag ohne Attest.
    Mit Startwerten (R6): Kranktage = Startwert (krank_start) + gezählte Tage; Einträge vor ab bleiben in der Liste (zaehlt False, vor_beginn,
    Hinweis VOR_BEGINN), bilden aber keine Phase und zählen nicht in ohne_attest (der Startwert auch nicht: er hat keine einzelnen Tage).
    Phasen werden wie in _zeitraeume über den Jahreswechsel verfolgt (Einträge aus j − 1 bis j + 1), damit ab dem 4. Tag einer Phase vom
    Dezember das Attest auch im Januar fehlt; gezeigt werden Phasen mit einem Tag im Jahr j, im Jahr gekappt; Liste und Kennzahlen bleiben beim Jahr j.
    heute (Vorgabe date.today()) entscheidet, ob eine Phase noch läuft (_laeuft_noch). vor_erfassung_ab: Beginn der Erfassung, wenn das ganze Jahr
    davor liegt (_vor_erfassung_ab), sonst ""."""
    jahre = (j - 1, j, j + 1)
    tage = [t for y in jahre for t in db.tage(y)]
    eigene, abschnitte = eigene_frei(db, jahre), db.abschnitte()
    s = jahr_summe(db, j)
    ab = _ab(db)
    liste = {}
    for t in tage:
        if t.art in regeln.KRANK or t.art == regeln.KRANK_IM_DIENST:
            vor = _vor_beginn(t.datum, ab)
            liste[t.datum] = {"datum": de(t.datum), "iso": t.datum.isoformat(), "wt": WT[t.datum.weekday()], "art": ARTEN[t.art],
                              "zaehlt": not vor and regeln.zaehlt_als_krank(t.datum, t.art, eigene, abschnitte), "vor_beginn": vor, "notiz": t.notiz,
                              "attest": de(date.fromisoformat(t.attest)) if t.attest else "", **({"hinweis": VOR_BEGINN} if vor else {})}
    # Phasen trennen wie die Zeiträume der Übersicht (regeln.unterbricht_krank); „Krank im Dienst“ gehört zur Phase
    trenner = partial(regeln.unterbricht_krank, eigene=eigene, abschnitte=abschnitte)
    gruppen = regeln.zeitraeume_bilden(sorted(d for d in liste if not _vor_beginn(d, ab)), trenner)
    heute = heute or date.today()
    phasen = [_krank_phase([liste[d] for d in g], j, _laeuft_noch(g[-1], heute, trenner)) for g in gruppen if any(d.year == j for d in g)]
    liste = [e for d, e in sorted(liste.items()) if d.year == j]
    fehlt_n = sum(1 for e in liste if e.get("hinweis") == ATTEST_FEHLT)
    return {"jahr": j, "kranktage": s["krank"], "krank_start": s["krank_start"], "attest": s["krank_attest"], "im_dienst": s["krank_dienst"],
            "attest_fehlt": fehlt_n, "liste": liste, "phasen": list(reversed(phasen)), "ohne_attest": s["krank"] - s["krank_start"] - s["krank_attest"],
            "vor_erfassung_ab": _vor_erfassung_ab(db, date(j, 12, 31))}


def _laeuft_noch(bis: date, heute: date, trenner) -> bool:
    """True, wenn eine Krankphase mit letztem Tag bis am Tag heute noch läuft: Von bis (ausschließlich) bis heute (einschließlich) liegt
    kein Tag, der Phasen trennt (regeln.unterbricht_krank). Wochenenden, Feiertage und freie Tage der Teilzeit verlängern sie also. Keine Fehler."""
    return not any(trenner(bis + timedelta(days=n)) for n in range(1, (heute - bis).days + 1))


def _krank_phase(phase: list, jahr: int = None, laeuft: bool = True) -> dict:
    """Eine Krankphase (Einträge der Liste in Folge) mit Status und Tagen. Ohne Attest sind bis zu 3 Kranktage in Folge erlaubt; ab dem 4. gezählten Tag
    ohne Attest bekommt der Eintrag den Hinweis „Attest fehlt“, nur solange die Phase noch läuft (laeuft; vergangene: ein nötiges Attest war da).
    Eingaben: Einträge der Krank-Liste (mit zaehlt, attest, art, notiz). Rückgabe: Angaben der Phase (Von, Bis, gezählte Tage, Status aus
    KRANK_STATUS: attest (Abgabedatum oder Art „Krank mit Attest“), ohne oder fehlt mit gezählten Tagen; ohne gezählten Tag dienst, wenn „Krank im Dienst“ dabei ist, sonst frei).
    Mit jahr: Attest und Status aus der ganzen Phase (auch über den Jahreswechsel), Von, Bis, Tage und Liste nur aus den Einträgen dieses Jahres
    (gekappt wie die Zeiträume der Übersicht, damit die Summe der Phasen die Kranktage des Jahres ist). Setzt „hinweis“ in den Einträgen. Keine Fehler."""
    zaehl = [e for e in phase if e["zaehlt"]]
    attest = next((e["attest"] for e in phase if e["attest"]), "")
    # Das Abgabedatum ist freiwillig: die Art „Krank mit Attest“ allein belegt das Attest (wie _attest in der Übersicht)
    mit_attest = bool(attest) or any(e["art"] == ARTEN[regeln.KRANK_ATTEST] for e in phase)
    fehlt = laeuft and len(zaehl) > ATTEST_AB_TAG - 1 and not mit_attest
    if fehlt:
        for e in zaehl[ATTEST_AB_TAG - 1:]:
            e["hinweis"] = ATTEST_FEHLT
    dienst = ARTEN[regeln.KRANK_IM_DIENST]
    ohne_tag = "dienst" if any(e["art"] == dienst for e in phase) else "frei"
    status = ohne_tag if not zaehl else ("attest" if mit_attest else ("fehlt" if fehlt else "ohne"))
    phase = [e for e in phase if jahr is None or e["iso"][:4] == str(jahr)]
    noten = []
    for e in phase:
        if e["notiz"] and e["notiz"] not in noten:
            noten.append(e["notiz"])
    return {"von": phase[0]["iso"], "bis": phase[-1]["iso"], "von_text": phase[0]["datum"], "bis_text": phase[-1]["datum"], "tage": sum(e["zaehlt"] for e in phase),
            "im_dienst": sum(1 for e in phase if e["art"] == dienst), "attest": attest, "status": status, "notiz": " · ".join(noten),
            "tage_liste": [{"wt": e["wt"], "datum": e["datum"][:6], "zaehlt": e["zaehlt"], "dienst": e["art"] == dienst} for e in phase]}


def steuer(db, j: int, zeitformat: str = "hhmm") -> dict:
    """Zahlen für die Homeoffice-Übersicht eines Jahres: Tage je Art, HO- und Büro-Stunden, Quote, Zeiträume für Krank und Elternzeit.
    Mit Startwerten im Jahr von ab (R6): Zahlen mit dem Stand bis zum Vortag, start (Wörterbuch: ab und die Zählwerte regeln.START_FELDER) und
    stand_bis (TT.MM.JJJJ, sonst leer); Zeiträume nur aus Tagen ab ab. Stunden im Zeitformat (Minuten in jahr_summe). vor_erfassung_ab: Beginn der
    Erfassung, wenn das ganze Jahr davor liegt (_vor_erfassung_ab), sonst ""."""
    s = jahr_summe(db, j)
    ab = _ab(db)
    start = s["start"] and {k: s["start"][k] for k in ("ab",) + regeln.START_FELDER}      # ohne Gleitzeit- und Freizeitkonto: die Übersicht kann an Dritte gehen
    return {"jahr": j, "start": start, "stand_bis": de(ab - timedelta(days=1)) if start else "", "urlaub": s["urlaub"], "angespart": s["angespart"], "gleittage": s["gleittage"], "krank": s["krank"], "krank_attest": s["krank_attest"],
            "krank_dienst": s["krank_dienst"], "familientage": s["familientage"], "sonderurlaub": s["sonderurlaub"], "kind_krank": s["kind_krank"],
            "dienstbefreiung": s["dienstbefreiung"], "befreit_tage": s["befreit_tage"], "befreit_stunden": fmt_dauer(s["befreit_min"], zeitformat), "befreit_min": s["befreit_min"], "ho_tage": s["ho_tage"], "dst_tage": s["dst_tage"], "elternzeit_tage": s["elternzeit_tage"],
            "ho_stunden": fmt_dauer(s["ho_min"], zeitformat), "dst_stunden": fmt_dauer(s["dst_min"], zeitformat), "quote": fmt_prozent(s["quote"]),
            "vor_erfassung_ab": _vor_erfassung_ab(db, date(j, 12, 31)), **_zeitraeume(db, j)}


def _zeitraeume(db, j: int) -> dict:
    """Elternzeit und Kranktage des Jahres als Zeiträume (Von–Bis, Anzahl Tage), über die Jahresgrenze verfolgt, im Jahr gekappt und gekennzeichnet.
    „Krank im Dienst“ zählt nicht als Krank und trennt (es ist ein Arbeitstag). Nur Tage ab „ab“ bilden Zeiträume (R6)."""
    # shortcut: nur die Nachbarjahre werden geladen; eine Lücke ohne Arbeitstag über mehr als ein Jahr gibt es praktisch nicht
    jahre = (j - 1, j, j + 1)
    im = {t.datum: t for y in jahre for t in db.tage(y)}
    eigene = eigene_frei(db, jahre)
    abschnitte = db.abschnitte()
    ab = _ab(db)
    alle = regeln.tage_im_zeitraum(max(date(j - 1, 1, 1), ab or date.min), date(j + 1, 12, 31))
    eltern = [d for d in alle if regeln.zaehlt_als_elternzeit(d, getattr(im.get(d), "art", ""), eigene, abschnitte)]
    krank = [d for d in sorted(im) if not _vor_beginn(d, ab) and regeln.zaehlt_als_krank(d, im[d].art, eigene, abschnitte)]
    werktag = partial(regeln.ist_werktag, eigene=eigene)
    trenner = partial(regeln.unterbricht_krank, eigene=eigene, abschnitte=abschnitte)
    return {"elternzeit_zeitraeume": [z for z, _ in _im_jahr(regeln.zeitraeume_bilden(eltern, werktag), j)],
            "krank_zeitraeume": [{**z, **_attest(im, tage)} for z, tage in _im_jahr(regeln.zeitraeume_bilden(krank, trenner), j)]}


ZEITRAUM_VORHER = "begann vor {jahr}"                       # Hinweis an einem Zeitraum über die Jahresgrenze
ZEITRAUM_WEITER = "geht {jahr} weiter"


def _im_jahr(gruppen, j: int):
    """Je Zeitraum aus gezählten Tagen, der ins Jahr j fällt: (Angaben, Tage im Jahr). Von und Bis sind der erste und letzte gezählte Tag im Jahr;
    ein Zeitraum über die Jahresgrenze wird aufs Jahr gekappt und gekennzeichnet.
    Eingaben: Zeiträume aus regeln.zeitraeume_bilden, Jahr. Rückgabe: Paare (Angaben mit von, bis, tage, ab_vorjahr, ins_folgejahr, hinweis; Tage im Jahr).
    Zeiträume ohne Tag im Jahr fallen weg. Keine Fehler."""
    for g in gruppen:
        tage = [d for d in g if d.year == j]
        if not tage:
            continue
        vor, nach = g[0].year < j, g[-1].year > j
        hinweis = ", ".join(x for x in (ZEITRAUM_VORHER.format(jahr=j) if vor else "", ZEITRAUM_WEITER.format(jahr=j + 1) if nach else "") if x)
        yield {"von": de(tage[0]), "bis": de(tage[-1]), "tage": len(tage), "ab_vorjahr": vor, "ins_folgejahr": nach, "hinweis": hinweis}, tage


ATTEST_MIT, ATTEST_OHNE = "mit Attest", "ohne Attest"       # Attest-Text eines Krank-Zeitraums (in allen Exporten)
ATTEST_TEILWEISE = "teilweise mit Attest ({mit} von {alle} Tagen)"


def _attest(im, tage) -> dict:
    """Attest-Angaben eines Krank-Zeitraums: mit, ohne oder teilweise (n von m Tagen) und die Abgabe-Daten.
    Eingaben: Einträge nach Datum, gezählte Kranktage des Zeitraums (alle in im). Rückgabe: attest_tage, attest_text, attest_datum (TT.MM.JJJJ, mit Komma). Keine Fehler."""
    mit = [d for d in tage if regeln.mit_attest(im[d])]
    daten = sorted({im[d].attest for d in tage if im[d].attest})
    text = ATTEST_MIT if mit and len(mit) == len(tage) else (ATTEST_TEILWEISE.format(mit=len(mit), alle=len(tage)) if mit else ATTEST_OHNE)
    return {"attest_tage": len(mit), "attest_text": text, "attest_datum": ", ".join(de(date.fromisoformat(x)) for x in daten)}


BEFREIT_TAGE_ZEILE, BEFREIT_STUNDEN_ZEILE = "Dienstbefreiung stundenweise (Tage)", "Dienstbefreiung stundenweise (Stunden)"
_ZEILEN = [("Erholungsurlaub (Tage)", "urlaub"), ("Angesparter Urlaub (Tage)", "angespart"), ("Gleittage", "gleittage"),
           ("Kranktage (ohne „Krank im Dienst“)", "krank"), ("davon mit Attest", "krank_attest"),
           ("Tage im Homeoffice (nur HO, ohne Büro)", "ho_tage"), ("Tage im Büro (auch mit HO am selben Tag)", "dst_tage"),
           ("Tage in Elternzeit", "elternzeit_tage"), ("Krank im Dienst (kein Kranktag, Fehlzeit aufgefüllt)", "krank_dienst"),
           ("Sonderurlaub (Tage)", "sonderurlaub"), ("Kind krank (Tage)", "kind_krank"), ("Dienstbefreiung (Tage)", "dienstbefreiung"),
           (BEFREIT_TAGE_ZEILE, "befreit_tage")]
# Auftrag 29.11.2026: Auswertungen zeigen nur, was zutrifft. Pflichtzeilen der Übersicht stehen immer da (auch bei 0), alle anderen nur mit Wert über 0
# und eingeschaltetem Modul. Das Modul einer Zeile heißt wie ihr Feld, außer bei ZEILE_MODUL; Felder ohne Modul (Elternzeit) prüft nur der Wert.
UEBERSICHT_PFLICHT = ("ho_tage", "dst_tage", "ho_min", "dst_min")
MODUL_KRANK, MODUL_BEFREIT = "krank", "dienstbefreiung"
ZEILE_MODUL = {"krank_attest": MODUL_KRANK, "krank_dienst": MODUL_KRANK, "befreit_tage": MODUL_BEFREIT, "befreit": MODUL_BEFREIT}
STAND_BIS = "Stand bis {datum} (Startwerte)"                # Block der Startwerte in der Übersicht (R8, nur im Jahr von „ab“)
KRANK_VOR_BEGINN = "davon " + VOR_BEGINN


def uebersicht_zeilen(s: dict, zeitformat: str = "hhmm") -> list:
    """Zeilen der Homeoffice-Übersicht [Angabe, Wert] für Excel und PDF (R8), Tage als Zahl: die Zählungen, „davon vor Beginn der
    Erfassung“ unter den Kranktagen, Stunden und Quote, mit Startwerten am Ende der Block „Stand bis …“. Texte fest im Code (keine Eingaben).
    zeitformat: wie bei steuer (die Stunden der Startwerte liegen in s nur als Minuten vor). Fehler: ValueError bei unbekanntem Zeitformat."""
    z = []
    for text, k in _ZEILEN:
        if not zutreffend(k, s[k]):
            continue
        z.append([text, s[k]])
        if k == "krank" and s["start"] and s["start"]["krank"]:     # 0 vor Beginn: keine Zeile (Fehler 23.11.2026)
            z.append([KRANK_VOR_BEGINN, s["start"]["krank"]])
    if zutreffend("befreit", s["befreit_min"]):
        z.append([BEFREIT_STUNDEN_ZEILE, s["befreit_stunden"]])
    z += [["HO-Stunden", s["ho_stunden"]], ["Büro-Stunden", s["dst_stunden"]], ["HO-Quote", s["quote"]]]
    return z + _start_zeilen(s, zeitformat)


_START_ZEILEN = [("HO-Stunden", "ho_min"), ("Büro-Stunden", "dst_min"), ("Erholungsurlaub (Tage)", "urlaub"), ("Gleittage", "gleittage"), ("Kranktage", "krank"),
                 ("Kind krank (Tage)", "kind_krank")]


def zutreffend(feld: str, wert) -> bool:
    """Ob eine Zeile einer Auswertung (Übersicht, Monatsnachweis, Monat) gezeigt wird (Auftrag 29.11.2026): Pflichtzeilen (UEBERSICHT_PFLICHT) immer,
    sonst nur mit Wert über 0 und eingeschaltetem Modul (ZEILE_MODUL, sonst gleichnamig). Eingaben: Feldname, Zahl. Nur Anzeige, keine Rechnung."""
    return feld in UEBERSICHT_PFLICHT or (wert > 0 and _modul_an(ZEILE_MODUL.get(feld, feld)))


def _modul_an(modul: str) -> bool:
    """Ob das Modul in den geltenden Regeln eingeschaltet ist (wie modulAn in der Oberfläche)."""
    return modul not in (konfig.CFG.get("module_aus") or [])


def _start_zeilen(s: dict, zeitformat: str) -> list:
    """Block „Stand bis TT.MM.JJJJ (Startwerte)“ der Übersicht, Stunden im Zeitformat (immer), Tage nur, wenn sie zutreffen; leer ohne Startwerte im Jahr."""
    st = s["start"]
    if not st:
        return []
    werte = {k: fmt_dauer(st[k], zeitformat) if k in ("ho_min", "dst_min") else st[k] for _, k in _START_ZEILEN}
    return [[STAND_BIS.format(datum=s["stand_bis"]), ""]] + [[text, werte[k]] for text, k in _START_ZEILEN if zutreffend(k, st[k])]


UEBERSICHT = "Homeoffice-Übersicht"                          # Titel der Jahresübersicht (informativ, kein Steuer-Nachweis)
UEBERSICHT_DATEI = "Homeoffice-Uebersicht"                   # derselbe Titel im Dateinamen (nur ASCII)


ELTERNZEIT_TITEL, KRANK_TITEL = "Elternzeit", "Kranktage"
ELTERNZEIT_KOPF = ["Von", "Bis", "Tage", "Hinweis"]
KRANK_KOPF = ["Von", "Bis", "Tage", "Attest", "Attest abgegeben am", "Hinweis"]


def elternzeit_zeilen(s: dict) -> list:
    """Zeilen der Elternzeit-Zeiträume für Tabellen (alle Exporte); Tage als Zahl."""
    return [[e["von"], e["bis"], e["tage"], e["hinweis"]] for e in s["elternzeit_zeitraeume"]]


def krank_zeilen(s: dict) -> list:
    """Zeilen der Krank-Zeiträume für Tabellen (alle Exporte); Tage als Zahl. Mit abgeschaltetem Modul Krank keine (Auftrag 29.11.2026)."""
    return [] if not _modul_an(MODUL_KRANK) else [[k["von"], k["bis"], k["tage"], k["attest_text"], k["attest_datum"], k["hinweis"]] for k in s["krank_zeitraeume"]]


def zeitraum_tabellen(s: dict) -> list:
    """Die Tabellen Elternzeit und Kranktage als (Titel, Kopf, Zeilen) für PDF und Excel."""
    return [(ELTERNZEIT_TITEL, ELTERNZEIT_KOPF, elternzeit_zeilen(s)), (KRANK_TITEL, KRANK_KOPF, krank_zeilen(s))]


def woche(db, j: int, kw: int, zeitformat: str = "hhmm", jetzt: datetime = None) -> dict:
    """Eine ISO-Kalenderwoche (Mo–So) mit Tageswerten, Wochensaldo und Gleitzeit-Konto (Dauern und Salden im Zeitformat „hhmm“ oder „dezimal“). ist_min: HO + Büro an Arbeitstagen bis heute (ohne
    Arbeit an freien Tagen, die zählt zum Freizeitkonto); ist_soll_min das Ist mit Auffüllung bei „Krank im Dienst“; Text „ist“ und Saldo
    rechnen mit ist_soll_min. Künftige Tage zählen nur mit ihren
    gearbeiteten Minuten, weil ihr Soll im Saldo noch fehlt (sonst ergäbe die Auffüllung ein Plus ohne Arbeit). wochenziel: woche.wochenziel_balken
    (Ist gegen Soll der ganzen Woche, Marke Soll bis heute); tagesziel: der heutige Tag der laufenden Woche (_tagesziel, sonst TAGESZIEL_LEER);
    kappung: Text der Kappung, wenn ein Stichtag bis heute in der Woche liegt (sonst ""). Tage vor dem Beginn des Gleitzeit-Kontos (woche.konto_beginn: Startwerte
    „ab“, sonst erster Eintrag, höchstens heute) zählen kein Soll und keinen Saldo, wie im Konto (Entscheidung des Entwicklers 15.12.2026).
    vor_erfassung_ab: Beginn der Erfassung, wenn die ganze Woche davor liegt (_vor_erfassung_ab), sonst "".
    jetzt (Vorgabe: Uhrzeit des Rechners) setzen nur Tests."""
    try:
        montag = date.fromisocalendar(j, kw, 1)
    except ValueError:
        raise konfig.Meldung("Ungültige Kalenderwoche")
    sonntag = montag + timedelta(days=6)
    heute_ = jetzt.date() if jetzt else date.today()
    abschnitte = db.abschnitte()
    ab, konto_ab = _ab(db), wo.konto_beginn(db, heute_)
    jahre = sorted({montag.year, sonntag.year})
    tage, eigene, namen = {}, eigene_frei(db, jahre), tag_namen(db, jahre)
    for y in jahre:
        for t in db.tage(y):
            tage[t.datum] = t
    zeilen, ist_soll_s, ist_s, soll_s, soll_woche, soll_konto, fz_s, bef_s = [], 0, 0, 0, 0, 0, 0, 0
    soll_bis_heute, heute_zeile = 0, None                    # für das Wochenziel: Montag bis einschließlich heute
    for n in range(7):
        d = montag + timedelta(days=n)
        t = tage.get(d)
        z = _zeile(d, t, eigene, abschnitte, namen, ab, zeitformat, konto_ab)
        ist, ist_soll = z["ist_min"], z["ist_soll_min"]
        vor_konto = z["vor_konto"]                                # vor dem Beginn des Kontos (auch ohne Startwerte) weder Soll noch Saldo
        soll = wo.soll_tag(d, t, eigene, abschnitte)
        fz = 0 if vor_konto else wo.freizeit_tag(d, t, eigene, abschnitte)      # vor „ab“ (R6) auch nicht im Freizeitkonto
        if d == heute_:
            heute_zeile = (z, ist_frei(d, eigene) and not z["vor_beginn"])   # z wird unten noch ergänzt; Arbeit an freien Tagen geht ins Freizeitkonto
        if vor_konto or ist_frei(d, eigene):                      # ohne Soll und Saldo: Tag vor dem Beginn (bleibt sichtbar); Arbeit an Wochenende/Feiertag geht aufs Freizeitkonto statt in die Gleitzeit
            z.update({"monat": d.month, "jahr": d.year, "ist": fmt_dauer(ist, zeitformat) if ist else "", "soll_min": 0, "arbeit_min": 0, "saldo": "", "saldo_min": 0, "zukunft": d > heute_,
                      "freizeit": wo.fmt_saldo(fz, zeitformat) if fz else "", "freizeit_min": fz})
            zeilen.append(z)
            fz_s += fz if d <= heute_ else 0
            continue
        z.update({"freizeit": wo.fmt_saldo(fz, zeitformat) if fz else "", "freizeit_min": fz})
        fz_s += fz if d <= heute_ else 0
        arbeit = 0 if t is not None and t.art == "gleittag" else soll      # am Gleittag bleibt das Soll fürs Konto stehen, gearbeitet wird nicht
        z.update({"monat": d.month, "jahr": d.year, "ist": fmt_dauer(ist_soll, zeitformat) if ist_soll else "", "soll_min": soll, "arbeit_min": arbeit,
                  "saldo": wo.fmt_saldo(ist_soll - soll, zeitformat) if (ist_soll or soll) else "", "saldo_min": ist_soll - soll, "zukunft": d > heute_})
        zeilen.append(z)
        if d <= heute_:
            soll_bis_heute += arbeit
        soll_woche += arbeit                                      # zu arbeitende Zeit der ganzen Woche (ohne Urlaub, Krank, Gleittage); „soll“ zählt für den Saldo nur bis heute
        soll_konto += soll                                        # Soll der ganzen Woche wie im Konto (mit Gleittag)
        if d <= heute_ or ist:
            ist_s += ist
            ist_soll_s += ist_soll if d <= heute_ else ist
            bef_s += z["befreit_min"] if d <= heute_ else 0
            soll_s += soll if d <= heute_ else 0
    ende = min(sonntag, heute_)
    konto = wo.konto(db, ende)
    vor, nach = montag - timedelta(days=7), montag + timedelta(days=7)
    return {"jahr": j, "kw": kw, "von": montag.isoformat(), "bis": sonntag.isoformat(), "tage": zeilen,
            "ist": fmt_dauer(ist_soll_s, zeitformat), "ist_min": ist_s, "ist_soll_min": ist_soll_s, "aufgefuellt_min": ist_soll_s - ist_s - bef_s, "befreit_min": bef_s, "soll": fmt_dauer(soll_s, zeitformat), "soll_woche": fmt_dauer(soll_woche, zeitformat), "soll_woche_min": soll_woche,
            "saldo_woche_min": ist_soll_s - soll_konto,   # Ist minus Soll der ganzen Woche wie im Konto (negativ: es fehlt noch Zeit)
            "saldo": wo.fmt_saldo(ist_soll_s - soll_s, zeitformat), "saldo_min": ist_soll_s - soll_s,
            "konto": wo.fmt_saldo(konto, zeitformat), "konto_min": konto,
            "freizeit_woche_min": fz_s,   # Stand des Freizeitkontos seit 26.11.2026 nur in GET /api/gleitzeit (Seite Woche ohne Konten-Karten)
            "wochenziel": wo.wochenziel_balken(soll_woche, ist_soll_s, soll_bis_heute, zeitformat),
            "tagesziel": _tagesziel(db, *heute_zeile, jetzt, zeitformat) if heute_zeile else dict(TAGESZIEL_LEER),
            "kappung": " · ".join(wo.kappung_text(k, zeitformat) for k in wo.kappungen(db, ende) if montag <= k["datum"] and k["verfallen_min"]),
            "familientage_aktiv": familientage_aktiv(db, j), "heute_in_woche": montag <= heute_ <= sonntag, "vor": list(vor.isocalendar()[:2]), "nach": list(nach.isocalendar()[:2]),
            "vor_erfassung_ab": _vor_erfassung_ab(db, sonntag)}


TAGESZIEL_LEER = {"satz": "", "gehen": "", "saldo_heute": "", "saldo_heute_min": 0, "soll_tag": "", "soll_tag_min": 0, "freizeit": False,
                  "naechster": None, "abwesend_bis": ""}
NAECHSTER_TAGE_MAX = 400                                   # so weit sucht die Kachel „Heute“ den nächsten Arbeitstag (Elternzeit ohne Stunden: keiner)


def _tagesziel(db, z: dict, frei: bool, jetzt, zeitformat: str) -> dict:
    """Feld „tagesziel“ von woche für den heutigen Tag (Zeile z der Woche, frei: Wochenende, Feiertag oder eigener freier Tag): Satz und Gehen-Zeit
    von woche.tagesziel_satz (nur mit Tagessoll), Saldo des Tages ohne die laufende Uhr (die Oberfläche rechnet sie live dazu), Tagessoll und
    freizeit (an einem freien Tag gearbeitet oder die Uhr läuft dort seit heute: zählt zum Freizeitkonto). Keine Fehler."""
    beginn, lauf, gehen = stempel.tagesziel(db, jetzt, date.fromisoformat(z["datum"]))
    soll = z["arbeit_min"]
    ziel = wo.tagesziel_satz(soll - z["ist_soll_min"], lauf, gehen, zeitformat) if soll > 0 else TAGESZIEL_LEER
    ohne_arbeit = _ohne_arbeit(db, date.fromisoformat(z["datum"]), zeitformat) if soll <= 0 else {"naechster": None, "abwesend_bis": ""}
    return {"satz": ziel["satz"], "gehen": ziel["gehen"], "saldo_heute": z["saldo"], "saldo_heute_min": z["saldo_min"],
            "soll_tag": fmt_dauer(soll, zeitformat), "soll_tag_min": soll, "freizeit": frei and (z["freizeit_min"] > 0 or beginn is not None), **ohne_arbeit}


def _ohne_arbeit(db, d: date, zeitformat: str) -> dict:
    """Felder des Tagesziels an einem Tag ohne zu arbeitende Zeit (frei, Teilzeit, Abwesenheit; N17 a): naechster = der nächste Tag nach d mit
    Tagessoll und ohne ganztägige Abwesenheit als {"tag": "Mo 14.12.", "datum", "soll" (Zeitformat), "soll_min"} oder None (keiner innerhalb
    NAECHSTER_TAGE_MAX Tagen); abwesend_bis = letzter Tag der Abwesenheit von heute als „Fr 18.12.“, freie Tage ohne Eintrag dazwischen gehören
    dazu, eine andere Art beendet sie; leer ohne Abwesenheit oder wenn sie heute endet. Keine Fehler."""
    jahre = range(d.year, (d + timedelta(days=NAECHSTER_TAGE_MAX)).year + 1)
    eigene, abschnitte = eigene_frei(db, jahre), db.abschnitte()
    tage = {t.datum: t for y in jahre for t in db.tage(y)}
    art = getattr(tage.get(d), "art", "")
    bis, naechster, offen = d, None, art in regeln.ABWESEND
    for x in (d + timedelta(days=i) for i in range(1, NAECHSTER_TAGE_MAX + 1)):
        t = tage.get(x)
        x_art = t.art if t else ""
        if offen and x_art == art:
            bis = x
        elif offen and (x_art or regeln.ist_soll_tag(x, eigene, abschnitte)):
            offen = False
        soll = 0 if x_art in regeln.ABWESEND else wo.soll_tag(x, t, eigene, abschnitte)
        if soll > 0:
            naechster = {"tag": _wt_tag(x), "datum": x.isoformat(), "soll": fmt_dauer(soll, zeitformat), "soll_min": soll}
            break
    return {"naechster": naechster, "abwesend_bis": _wt_tag(bis) if bis > d else ""}


def gleitzeit(db, zeitformat: str = "hhmm") -> dict:
    """Stand des Gleitzeit-Kontos und des Freizeitkontos heute, jeweils mit Startwert (Texte als Saldo im Zeitformat);
    kappung: Hinweis auf die letzte Kappung (kappung_hinweis) oder None."""
    k = wo.konto(db, date.today())
    f = wo.freizeit_konto(db, date.today())
    start, f_start = wo.startsaldo(db), wo.freizeit_start(db)
    saldo = partial(wo.fmt_saldo, zeitformat=zeitformat)
    return {"konto": saldo(k), "konto_min": k, "start": saldo(start), "start_min": start,
            "freizeit": saldo(f), "freizeit_min": f, "freizeit_start": saldo(f_start), "freizeit_start_min": f_start,
            "kappung": kappung_hinweis(db, date.today(), zeitformat)}


KAPPUNG_HINWEIS_TAGE = 365                                 # so lange nach dem Stichtag steht „gekappt am …“ an der Gleitzeit


def kappung_hinweis(db, heute: date, zeitformat: str = "hhmm"):
    """Letzte Kappung mit verfallenen Minuten am Stichtag oder bis KAPPUNG_HINWEIS_TAGE danach: {datum, verfallen_min, text}; sonst None."""
    ks = [k for k in wo.kappungen(db, heute) if k["verfallen_min"] and (heute - k["datum"]).days < KAPPUNG_HINWEIS_TAGE]
    if not ks:
        return None
    k = ks[-1]
    return {"datum": k["datum"].isoformat(), "verfallen_min": k["verfallen_min"], "text": wo.kappung_text(k, zeitformat)}


def kappung_jahr(db, jahr: int, zeitformat: str = "hhmm") -> dict:
    """Kappung im Jahr für die Einstellungen (GET /api/kappung/<J>): Stichtag, ob dort gekappt wird, Grenze und genehmigte Übernahme.
    Stichtag und an kommen aus woche.kappungstage (Regel am Stichtag selbst, wie gerechnet wird); ohne Kappung im Jahr der Stichtag der Jahresregel."""
    tage = wo.kappungstage(date(jahr, 1, 1), date(jahr, 12, 31))
    stichtag = tage[-1] if tage else wo.stichtag_im_jahr(jahr, konfig.fuer_jahr(jahr)["kappung_stichtag"])
    u = db.kappung_uebernahme(jahr)
    return {"jahr": jahr, "stichtag": stichtag.isoformat(), "an": bool(tage), "grenze_min": konfig.fuer(stichtag)["kappung_grenze_min"],
            "uebernahme_min": u, "uebernahme": fmt_dauer(u, zeitformat)}


# Meldung, wenn ein vorbelegtes Konto über der Grenze liegt: Die Person hat den Wert nicht eingegeben, also Stand und Weg nennen
VORTAG_FEHLER = {"gleitzeit_min": "Gleitzeit-Konto am Vortag: {stand}. Bitte einen Stand bis ±{grenze} eintragen.",
                 "freizeit_min": "Freizeitkonto am Vortag: {stand}. Bitte zuerst dessen Stand auf höchstens ±{grenze} setzen."}
UEBERTRAG_UEBERNOMMEN = "Übertrag {jahr}: {tage} Tage von Hand übernommen"


def startwerte_stand(db, ab: date = None, heute: date = None) -> dict:
    """Startwerte für die Karte „Erfassung gültig ab“ (R6, GET /api/startwerte): die neun Felder wie gespeichert (ohne Startwerte ab "" und 0),
    dazu ho, dst (hh:mm), gleitzeit (±hh:mm) und stand_bis (TT.MM.JJJJ des Vortags von ab, sonst leer). Mit ab: Vorbelegung für dieses Datum,
    gleitzeit_min wie woche.konten_am_vortag (Konto am Ende von ab − 1; beim Vorverlegen von ab so, dass der Stand bleibt). Schreibt nichts.
    Fehler: KonfigFehler (ein ValueError), wenn ab nach heute liegt (Vorgabe: heute)."""
    sw = db.startwerte_lesen()
    werte = sw.werte() if sw else {"ab": "", **{f: 0 for f in konfig.STARTWERTE_NAMEN}}
    if ab is not None:
        if ab > (heute or date.today()):
            raise konfig.KonfigFehler(konfig.STARTWERTE_ZUKUNFT)
        werte.update(ab=ab.isoformat(), gleitzeit_min=wo.konten_am_vortag(db, ab)["gleitzeit_min"])
    beginn = date.fromisoformat(werte["ab"]) if werte["ab"] else None
    return {**werte, "ho": fmt_hhmm(werte["ho_min"]), "dst": fmt_hhmm(werte["dst_min"]), "gleitzeit": wo.fmt_saldo(werte["gleitzeit_min"]),
            "stand_bis": de(beginn - timedelta(days=1)) if beginn else ""}


def startwerte_speichern(db, werte: dict, heute: date) -> list:
    """Startwerte setzen, ändern oder löschen ohne stille Sprünge (R6, PUT /api/startwerte). Rechnen und Schreiben laufen unter db.lock (RLock),
    damit kein anderer Schreibzugriff dazwischenkommt; die Merker in woche und _uebertrag nehmen das Schloss in derselben Reihenfolge.
    Eingabe werte: ab ("" löscht) und ho_min, dst_min, urlaub, gleittage, krank, kind_krank als ganze Zahlen, gleitzeit_min optional.
    Setzen/Ändern: Gleitzeit ohne Angabe = Konto am Ende von ab − 1 mit den jetzt geltenden Einstellungen, Freizeitkonto eingefroren auf seinen
    Stand am Ende von ab − 1 (woche.konten_am_vortag: auch beim Vorverlegen von ab bleibt der Stand beider Konten); ein automatischer
    Urlaubsübertrag > 0 ins Jahr von ab ohne Wert von Hand wird als Wert von Hand festgeschrieben.
    Löschen: Startstände so, dass beide Konten heute denselben Stand zeigen; ohne Startwerte geschieht nichts. Db.startwerte_setzen sichert vorher
    und prüft gegen heute. Rückgabe: Hinweise für die Antwort (z. B. der festgeschriebene Übertrag).
    Fehler: KonfigFehler (ValueError) mit Feld und Grenze, bei einem vorbelegten Konto über ±999:59 mit dessen Stand; nichts geschrieben."""
    with db.lock:
        return _startwerte_speichern(db, werte, heute)


def _startwerte_speichern(db, werte: dict, heute: date) -> list:
    """startwerte_speichern ohne Schloss (siehe dort)."""
    if not werte.get("ab"):
        if db.startwerte_lesen() is not None:                    # sonst gäbe es eine Kopie und zwei Sätze für den Sync ohne jede Änderung
            db.startwerte_setzen(None, konten=wo.konten_ohne_startwerte(db, heute))
        return []
    eingabe = {f: werte.get(f) for f in ("ab",) + konfig.STARTWERTE_ZEITEN + konfig.STARTWERTE_TAGE}
    hand = werte.get("gleitzeit_min")
    ab = konfig.startwerte_pruefen({**eingabe, "gleitzeit_min": 0 if hand is None else hand, "freizeit_min": 0}).ab
    konten = _konten_vorbelegt(db, ab, hand)
    auto = _uebertrag(db, ab.year)[1]
    uebertrag = (ab.year, auto) if db.jahr_einstellung(ab.year)["uebertrag"] is None and auto > 0 else None
    db.startwerte_setzen({**eingabe, **konten}, heute=heute, uebertrag=uebertrag)
    return [UEBERTRAG_UEBERNOMMEN.format(jahr=ab.year, tage=f"{auto:g}".replace(".", ","))] if uebertrag else []


def _konten_vorbelegt(db, ab: date, hand) -> dict:
    """Konten der Startwerte beim Setzen und Ändern: die Vorbelegung (woche.konten_am_vortag), Gleitzeit mit dem Wert der Person (hand), wenn sie
    einen schickt. Rückgabe: {gleitzeit_min, freizeit_min}. Fehler: KonfigFehler mit dem Stand, wenn ein vorbelegter Wert über ±999:59 liegt."""
    konten = wo.konten_am_vortag(db, ab)
    if hand is not None:
        konten["gleitzeit_min"] = hand                           # schon von konfig.startwerte_pruefen gegen die Grenze geprüft
    for feld, meldung in VORTAG_FEHLER.items():
        if abs(konten[feld]) > konfig.STARTWERTE_KONTO_MAX:
            raise konfig.KonfigFehler(meldung.format(stand=wo.fmt_saldo(konten[feld]), grenze=fmt_hhmm(konfig.STARTWERTE_KONTO_MAX)))
    return konten


def heute(db, d: date) -> dict:
    """Für die Abend-Erinnerung: ist heute ein Arbeitstag, für den noch nichts eingetragen ist?"""
    abschnitte = db.abschnitte()
    eigene = db.eigene_frei_tage(d.year)
    t = next((x for x in db.tage(d.year) if x.datum == d), None)
    soll = regeln.ist_soll_tag(d, eigene, abschnitte)
    eingetragen = bool(t and (t.ho or t.dst or t.art or t.befreit))
    laeuft = db.stempel_lesen() is not None
    return {"datum": d.isoformat(), "soll_tag": soll, "eingetragen": eingetragen, "stempel_laeuft": laeuft,
            "erinnern": bool(soll and not eingetragen and not laeuft)}
