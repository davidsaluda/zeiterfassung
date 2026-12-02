# Zeiterfassung. © 2026 David Saluda. Lizenz: MIT (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Routen der Zeiten (aus server.py geschnitten, Runde 1.4): GET und POST /api/stempel, GET /api/woche/<jahr>/<kw>,
GET und PUT /api/gleitzeit und /api/freizeit, GET /api/freizeit/verlauf, PUT /api/tag, POST /api/tage, GET /api/planung, POST /api/planung/vorschau
und /api/planung, DELETE /api/planung/<von>_<bis>_<art>, POST /api/rueckgaengig und /api/rueckgaengig/ende, GET /api/papierkorb und POST /api/papierkorb/wiederherstellen;
dazu tag_speichern, tage_import, krank_phase, attest_fuer_phase.
Mixin der Klasse server.Handler: Der Einstieg gibt ein dict (wird JSON), None (Antwort schon gesendet) oder NICHT_ZUSTAENDIG zurück.
Importiert nie server (beim Start als Skript entstünde eine zweite Kopie mit eigenem Fehler). Hängt eine neue Route von der Uhr oder
von Dateien ab, gehört ihr Pfad in server.NICHT_MERKEN."""
import functools
from collections import Counter
import json
import re
from datetime import date, datetime

from kern import bericht
from daten import konfig
from kern import notiz as notizen
from kern import planung
from kern import regeln
from kern import suche
from daten import papierkorb
from daten import rueckgaengig
from daten import stempel
from kern import urlaub as ur
from kern import woche
from daten.db import Db
from routen.eingabe import Fehler, NICHT_ZUSTAENDIG, _datum, _ganze_zahl, _text
from kern.regeln import ARTEN, notiz_bereinigen
from kern.zeit import fmt_hhmm, parse_hhmm

ERST_AB = "Angesparter Urlaub aus {herkunft} ist erst ab {ab} nutzbar (bis zur Frist gilt der Resturlaub)"
UEBER_GRENZE = "Mehr als {grenze} Stunden an einem Tag gehen nur mit Freigabe („Über {grenze} Stunden freigegeben“ ankreuzen). Eingetragen wären {ist}."

ORTE = ("ho", "dst", "beides")
# Texte der Rückgängig-Leiste (funktionen.md 1)
GESPEICHERT, GELEERT, GELOESCHT = "Gespeichert.", "Tag geleert.", "Zeitraum gelöscht."
EINGETRAGEN = "{teile} eingetragen."
EINGETRAGEN_TEIL = "{n} {tage} {art}"
AUSGEBUCHT = "Gehen um {zeit:%H:%M} Uhr gebucht · {gebucht} Std."
# Nach „Pause“ an der Stempeluhr (als_pause): ohne Zusatz der Pause des Tages, wie gehenText(r, STEMPEL_PAUSE) in stempeluhr.js
PAUSE_GEBUCHT = "Pause um {zeit:%H:%M} Uhr gebucht · {gebucht} Std."
AUSGEBUCHT_PAUSE = " (Pause {pause})."
NICHTS_GEBUCHT = "Nichts gebucht: Kommen und Gehen in derselben Minute."    # wie STEMPEL_NICHTS in stempeluhr.js; „gebucht · 00:00 Std.“ stimmte nicht
EINGEBUCHT = "Kommen um {start} Uhr gebucht · {ort}."
BEGINN_KORRIGIERT = "Beginn auf {start} Uhr korrigiert · {ort}."
ORT_TEXT = {"ho": "Homeoffice", "dst": "Büro"}
# Suche (GET /api/suche, Auftrag A6): Meldungen ohne Echo der Eingabe
SUCHE_FELDER = ("text", "art", "ort", "von", "bis")
SUCHE_ANFRAGE_FEHLER = "Suche: unbekannte oder doppelte Angabe"
SUCHE_DATUM_FEHLER = "Suche: „{}“ als Datum JJJJ-MM-TT von 1970 bis 2200"
SUCHE_ZEITRAUM_FEHLER = "Suche: „von“ liegt nach „bis“"
SUCHE_TEXT_FEHLER = f"Suchtext: höchstens {suche.TEXT_MAX} Zeichen"
SUCHE_ART_FEHLER = "Suche: unbekannte Art"
SUCHE_ORT_FEHLER = "Suche: Ort Homeoffice, Büro oder leer"
ISO_DATUM = re.compile(r"\d{4}-\d{2}-\d{2}")


# Sammel-Import (Debugging 29.11.2026): Gründe je abgelehntem Tag statt nur der erste Fehler
IMPORT_GRUENDE_MAX = 50                                     # so viele Gründe in der Antwort, die Zahl nennt alle
IMPORT_GRUND_MAX = 200                                      # Zeichen je Grund
IMPORT_KENNUNG = "tage_abgelehnt"
IMPORT_ABGELEHNT = "{n} von {alle} Tagen abgelehnt, nichts gespeichert. Erster Grund: {erster}"
IMPORT_GRUND_OHNE_ECHO = (("Ungültiges Datum", "Ungültiges Datum (erwartet JJJJ-MM-TT, 1970 bis 2200)"), ("Unbekannte Art", "Unbekannte Art"))


def _kommen_gehen(p: dict, ho, dst, d, freigabe, sammel: bool = False) -> tuple:
    """(kommen, gehen, pause, ho, dst, liste): Mit Kommen und Gehen ergibt sich die Arbeitszeit aus der Tagesrechnung (regeln.tag_rechnen: Kappzeit,
    Pflichtpause, Pause = Pause von Hand, leer = Regel, 0 = keine Pflichtpause; freigabe = Genehmigung über der Tagesgrenze) und geht je nach „ort“ ins Homeoffice, ins Büro
    oder geteilt („beides“: ho = HO-Anteil, der Rest Büro). liste: der Eintrag auf der Achse, wenn die Tageszeile ihn nicht tragen kann (Zeitumstellung
    dazwischen, stempel.tageszeiten ohne Uhrzeit) oder eine Pause von Hand eingetragen ist (auch 0, sonst rät stempel._hand_aus_dem_tag), sonst None. Ohne Uhrzeit wie bisher. Gehen nach 23:59 nur mit der Regel stempel_mitternacht wie
    bei den Blöcken; der Sammel-Import (sammel) prüft sie nicht, damit alte Exporte lesbar bleiben. Fehler 400 bei ungültigen Angaben."""
    try:
        kommen, gehen = parse_hhmm(p.get("kommen")), parse_hhmm(p.get("gehen"), 47)
        pause = parse_hhmm(p.get("pause"))
    except konfig.Meldung as e:
        raise Fehler(str(e))
    if kommen is None and gehen is None:
        return regeln.OHNE_UHRZEIT, regeln.OHNE_UHRZEIT, 0, ho, dst, None
    if kommen is None or gehen is None:
        raise Fehler("Kommen und Gehen bitte zusammen eintragen")
    if not sammel and not stempel.gehen_erlaubt(gehen, d):
        raise Fehler(stempel.GEHEN_NACH_MITTERNACHT)
    try:
        regeln.arbeitszeit(kommen, gehen, pause or 0, d)
    except konfig.Meldung as e:
        raise Fehler(str(e))
    ort = p.get("ort") or "ho"
    if ort not in ORTE:
        raise Fehler("Ort: Homeoffice, Büro oder beides")
    liste, kapp = regeln.tag_rechnen([[ort, stempel.auf_achse(d, kommen), stempel.auf_achse(d, gehen), stempel.hand_eintrag(pause), 0]], d, freigabe, stempel.achse_von(d))
    kommen, gehen, pause = stempel.tageszeiten(liste, kapp, tag=d)
    arbeit = liste[0][4]
    if ort == "beides":
        if (ho or 0) > arbeit:
            raise Fehler(f"Mehr Homeoffice ({fmt_hhmm(ho)}) als Arbeitszeit ({fmt_hhmm(arbeit)})")
        return kommen, gehen, pause, ho or 0, arbeit - (ho or 0), None
    # über die Zeitumstellung stehen die Uhrzeiten nur im Eintrag; eine eingetragene Pause von Hand (auch 0) trägt die Tageszeile nicht von der Pflichtpause unterscheidbar
    eintrag = liste if (kommen < 0 and stempel.achse_von(d)) or liste[0][3] else None
    return kommen, gehen, pause, (arbeit if ort == "ho" else 0), (arbeit if ort == "dst" else 0), eintrag


def _arten_im_jahr(db: Db, d: date, buendel=None) -> dict:
    """{Datum: Art} der Tage im Jahr von d; beim Sammel-Import (buendel) zählen die Tage davor im selben Zug mit und ersetzen denselben Tag aus der Datenbank."""
    arten = {t.datum: t.art for t in db.tage(d.year)}
    if buendel is not None:
        arten.update({x[0]: x[3] for x in buendel if x[0].year == d.year})
    return arten


def _suche_datum(werte: dict, name: str) -> date:
    """Datum „name“ der Suche; Fehler 400 ohne Echo bei falschem Format, ungültigem Tag oder Jahr außerhalb von 1970 bis 2200."""
    text = werte.get(name, "")
    if not ISO_DATUM.fullmatch(text):
        raise Fehler(SUCHE_DATUM_FEHLER.format(name))
    try:
        return _datum(text)
    except Fehler:
        raise Fehler(SUCHE_DATUM_FEHLER.format(name))


def _suche_arten(text: str) -> tuple:
    """Art-Liste der Suche („urlaub,arbeitstag“), leer = alle; Fehler 400 bei einer unbekannten Art oder mehr Namen, als es Arten gibt."""
    if not text:
        return ()
    erlaubt = {suche.ARBEITSTAG, *(a for a in ARTEN if a)}
    arten = tuple(text.split(","))
    if len(arten) > len(erlaubt) or not set(arten) <= erlaubt:
        raise Fehler(SUCHE_ART_FEHLER)
    return arten


def _prozent_dekodieren(text: str) -> str:
    """Wert aus der Abfrage dekodieren wie ein Formular („+“ = Leerzeichen, %XX = Byte, UTF-8), ohne urllib (test_keine_verbindung_nach_aussen).
    Fehler 400 ohne Echo, wenn die Bytes kein gültiges UTF-8 sind."""
    roh = re.sub(rb"%([0-9A-Fa-f]{2})", lambda t: bytes.fromhex(t[1].decode("ascii")), text.replace("+", " ").encode("utf-8"))
    try:
        return roh.decode("utf-8")
    except UnicodeDecodeError:
        raise Fehler(SUCHE_ANFRAGE_FEHLER)


def _suche_kriterien(abfrage: str) -> dict:
    """Kriterien von GET /api/suche?text=&art=&ort=&von=&bis= (von und bis Pflicht). Nur bekannte Angaben, jede höchstens einmal;
    Fehler 400 ohne Echo der Eingabe. Rückgabe: Schlüsselwörter für suche.suchen ohne zeitformat."""
    werte = {}
    for teil in filter(None, abfrage.split("&")):
        name, _, wert = teil.partition("=")
        name = _prozent_dekodieren(name)
        if name not in SUCHE_FELDER or name in werte:
            raise Fehler(SUCHE_ANFRAGE_FEHLER)
        werte[name] = _prozent_dekodieren(wert)
    von, bis = _suche_datum(werte, "von"), _suche_datum(werte, "bis")
    if von > bis:
        raise Fehler(SUCHE_ZEITRAUM_FEHLER)
    text = werte.get("text", "").strip()
    if len(text) > suche.TEXT_MAX:
        raise Fehler(SUCHE_TEXT_FEHLER)
    ort = werte.get("ort", "")
    if ort and ort not in suche.ORTE:
        raise Fehler(SUCHE_ORT_FEHLER)
    return {"text": text, "arten": _suche_arten(werte.get("art", "")), "ort": ort, "von": von, "bis": bis}


def _stunden_text(minuten: int) -> str:
    """Tagesgrenze in Minuten als Stunden für die Meldung: ganze Stunden ohne Minuten („10“), sonst Stunden und Minuten („9:30“), wie der Haken der Freigabe."""
    return f"{minuten // 60}:{minuten % 60:02d}" if minuten % 60 else str(minuten // 60)


def _bestand_zaehlt_nicht(db: Db, d: date, art: str, alt) -> bool:
    """True, wenn ein schon gespeicherter Tag einer Werktag-Art, der nicht zählt (kein Werktag mehr oder in einem Abschnitt ohne Stunden),
    mit derselben Art wieder gespeichert wird. Entscheidung des Entwicklers: Der Bestand bleibt (zählt nicht, Hinweis am Tag), nichts wird
    automatisch geändert; neu eintragen lehnt regeln.ganzen_tag_pruefen weiter ab. Eingaben: Db, Tag, Art der Anfrage, gespeicherter Tag
    oder None. Keine Fehler."""
    if alt is None or alt.art != art:
        return False
    eigene = set(db.jahr_einstellung(d.year)["eigene_frei"])
    return regeln.kein_werktag_eintrag(d, art, eigene) or bool(regeln.ohne_stunden_eintrag(d, art, eigene, db.abschnitte()))


def tag_speichern(db: Db, p: dict, buendel=None, jetzt: datetime = None) -> dict:
    """Prüft die Angaben eines Tages (Datum, Art, Zeiten, Attest, Gleittage, Familientage, Sonderurlaub, Kind krank, angesparter Urlaub)
        und speichert ihn. Mit „eintraege“ (Blöcke des Bearbeiten-Formulars, stempel.bloecke) ergeben sich Stunden und Uhrzeiten aus den Blöcken, die als
        Einträge des Tages gemerkt werden (nicht beim Sammel-Import). Mit „buendel“ wird nur vorgemerkt (Sammel-Import, Planen), sonst sofort geschrieben.
        Keine Uhrzeit darf die laufende Stempeluhr bis jetzt (Vorgabe: Uhrzeit des Rechners) schneiden (stempel.neben_der_uhr), auch nicht vorgemerkt.
        Fehler 400 bei ungültigen Angaben."""
    d = _datum(p.get("datum"))
    art = _text(p.get("art"), "Art")
    if art not in ARTEN:
        raise Fehler(f"Unbekannte Art „{art}“")
    try:
        ho, dst = parse_hhmm(p.get("ho")), parse_hhmm(p.get("dst"))
    except konfig.Meldung as e:
        raise Fehler(str(e))
    freigabe = 1 if p.get("freigabe") else 0
    alt = next((t for t in db.tage(d.year) if t.datum == d), None)
    if "eintraege" in p:                                         # Blöcke aus dem Bearbeiten-Formular ersetzen Stunden, Kommen, Gehen und Pause
        try:
            kommen, gehen, pause, ho, dst, liste = stempel.bloecke(p["eintraege"], d, freigabe, stempel.spanne_beides(alt), stempel.einzeln(db, alt))
        except konfig.Meldung as e:
            raise Fehler(str(e))
    else:
        kommen, gehen, pause, ho, dst, liste = _kommen_gehen(p, ho, dst, d, freigabe, buendel is not None)
    notiz = notiz_bereinigen(str(p.get("notiz", "") or ""))[:regeln.NOTIZ_MAX]      # Steuerzeichen machen Word- und Excel-Dateien ungültig
    if notizen.ueberfluessig(art, notiz):
        notiz = ""
    attest = str(p.get("attest", "") or "")
    if attest:
        _datum(attest)
        if art not in regeln.KRANK:
            attest = ""
    konto = 0
    if art == "freizeit":
        if not regeln.ist_soll_tag(d, set(db.jahr_einstellung(d.year)["eigene_frei"]), db.abschnitte()):
            raise Fehler("Freizeitausgleich nur an Arbeitstagen (nicht am Wochenende, an Feiertagen oder freien Tagen)")
    if art == "familientag" and not bericht.familientage_aktiv(db, d.year):
        raise Fehler(f"Familientage sind für {d.year} nicht aktiviert (unter „{konfig.urlaub_seite()} → Erweitert“ einschalten)")
    bestand = _bestand_zaehlt_nicht(db, d, art, alt)
    if art in regeln.WERKTAG_ARTEN + regeln.GANZE_TAGE and not bestand:
        try:
            regeln.ganzen_tag_pruefen(d, art, (ho or 0) + (dst or 0), set(db.jahr_einstellung(d.year)["eigene_frei"]), db.abschnitte(),
                                      _arten_im_jahr(db, d, buendel), db.startwerte_lesen())
        except konfig.Meldung as e:
            raise Fehler(str(e))
    if art == "angespart" and bestand:
        konto = alt.konto                               # der alte Tag behält sein Konto; er zählt nicht (regeln.zaehlt_werktag_art)
    elif art == "angespart":
        genommen = bericht.angespart_genommen(db, ohne=d)
        for x in buendel or ():                         # Planen in einem Zug: die Tage davor zählen mit, sonst bekäme jeder Tag dasselbe Konto
            if x[3] == "angespart" and x[5]:
                genommen[x[5]] = genommen.get(x[5], 0) + 1
        alle = bericht.konten(db, d.year)
        verf = ur.buchbar(alle, d, genommen)
        spaeter = ur.erst_ab(alle, d, genommen)
        try:
            wunsch = int(p.get("konto") or 0)
        except (TypeError, ValueError):
            raise Fehler("Konto: Herkunftsjahr als Zahl")
        if wunsch:
            if wunsch not in verf:
                if spaeter and spaeter.herkunft == wunsch:
                    raise Fehler(ERST_AB.format(herkunft=wunsch, ab=spaeter.zuschlag_ab.strftime("%d.%m.%Y")))
                raise Fehler(f"Konto {wunsch} hat keinen freien Tag für {d.year}")
            konto = wunsch
        else:
            konto = ur.naechstes_konto(verf)
            if konto is None and spaeter:
                raise Fehler(ERST_AB.format(herkunft=spaeter.herkunft, ab=spaeter.zuschlag_ab.strftime("%d.%m.%Y")))
            if konto is None:
                raise Fehler(f"Kein angesparter Urlaub verfügbar (unter „{konfig.urlaub_seite()} → Erweitert“ ein Konto anlegen)")
    if (ho or 0) + (dst or 0) > regeln.TAG_MIN:
        raise Fehler(f"{regeln.TAG_VOLL}; eingetragen wären {fmt_hhmm((ho or 0) + (dst or 0))} am {d.strftime('%d.%m.%Y')}")
    if regeln.zehn_stunden_fehler(d, (ho or 0) + (dst or 0), freigabe):
        raise Fehler(UEBER_GRENZE.format(grenze=_stunden_text(regeln.tagesgrenze(d)), ist=fmt_hhmm((ho or 0) + (dst or 0))))
    try:
        stempel.neben_der_uhr(db, d, stempel.spannen(liste, kommen, gehen, d), jetzt or datetime.now())
    except konfig.Meldung as e:
        raise Fehler(str(e))
    if buendel is not None:
        buendel.append((d, ho or 0, dst or 0, art, notiz, konto, attest, freigabe, kommen, gehen, pause))
        return {"ok": True}
    # Ohne Uhrzeit prüft stempel.eintraege nur die Minuten je Ort; von Hand gespeichert beschreibt die gemerkte Liste den Tag dann nicht mehr sicher
    schluessel = stempel.EINTRAEGE_META.format(d.isoformat())
    meta = (schluessel, stempel.liste_text(d, liste)) if liste else (schluessel, None) if kommen < 0 else None
    db.tag_setzen(d, ho or 0, dst or 0, art, notiz, konto, attest, freigabe, kommen, gehen, pause, meta=meta)
    if art in regeln.KRANK and (attest or (alt and alt.attest)):
        attest_fuer_phase(db, d, attest)       # Attest gilt für alle zusammenhängenden Kranktage; Löschen räumt die ganze Phase
    return {"ok": True, "konto": konto}


def _papierkorb_pruefen(db: Db, iso: str, vorher: dict) -> None:
    """Zählregel-Prüfung vor dem Wiederherstellen aus dem Papierkorb: prüft den abgelegten Stand wie tag_speichern im Vormerk-Modus, also ohne zu
    schreiben. Uhrzeiten bleiben weg, sie waren beim Ablegen schon geprüft; Art, Minuten und Konto zählen. Fehler: PapierkorbFehler 400 mit dem Text des Speicherns."""
    p = {f: vorher[f] for f in ("art", "notiz", "konto", "attest", "freigabe")}
    try:
        tag_speichern(db, {**p, "datum": iso, "ho": fmt_hhmm(vorher["ho"]), "dst": fmt_hhmm(vorher["dst"])}, buendel=[])
    except Fehler as e:
        raise papierkorb.PapierkorbFehler(str(e), 400)


papierkorb.pruefung_anmelden(_papierkorb_pruefen)


def aus_papierkorb(db: Db, nr) -> dict:
    """POST /api/papierkorb/wiederherstellen: holt den Tag zurück (papierkorb.wiederherstellen) und setzt bei einem Kranktag mit Attest das Attest
    wieder für die ganze Krankheitsphase, wie beim Speichern (attest_fuer_phase). Rückgabe und Fehler wie papierkorb.wiederherstellen."""
    with db.lock:                                          # Wiederherstellen und Attest der Phase am Stück
        r = papierkorb.wiederherstellen(db, nr)
        t = _tag_von(db, date.fromisoformat(r["datum"]))
        if t and t.art in regeln.KRANK and t.attest:
            attest_fuer_phase(db, t.datum, t.attest)
    return r


def krank_phase(db: Db, d: date) -> list:
    """Alle Krank-Tage (ohne „Krank im Dienst“) in einer Folge mit d, getrennt wie die Zeiträume der Übersicht (regeln.unterbricht_krank):
    ein Arbeitstag laut Abschnitt oder ein Werktag in Elternzeit mit 0 h ohne Krank-Eintrag trennt; Wochenenden, freie Tage und der freie Tag
    bei Teilzeit nicht. Eingaben: Db, Tag d. Rückgabe: sortierte Tage der Phase, mindestens [d]. Gesucht wird im Vorjahr, im Jahr und im Folgejahr von d.
    Keine Fehler."""
    jahre = (d.year - 1, d.year, d.year + 1)
    krank = {t.datum for j in jahre for t in db.tage(j) if t.art in regeln.KRANK} | {d}
    trenner = functools.partial(regeln.unterbricht_krank, eigene=bericht.eigene_frei(db, jahre), abschnitte=db.abschnitte())
    gruppen = regeln.zeitraeume_bilden(sorted(krank), trenner)
    return next(g for g in gruppen if d in g)


def attest_fuer_phase(db: Db, d: date, attest: str) -> None:
    """Setzt oder entfernt das Attest für alle Tage der Krankheitsphase, zu der der Tag „d“ gehört."""
    jahre = (d.year - 1, d.year, d.year + 1)
    tage = {t.datum: t for j in jahre for t in db.tage(j)}
    for x in krank_phase(db, d):
        t = tage[x]
        db.tag_setzen(x, t.ho, t.dst, regeln.KRANK_ATTEST if attest else "krank", t.notiz, t.konto, attest, t.freigabe, t.kommen, t.gehen, t.pause)


def _import_grund(nr: int, t: dict, e: Fehler) -> dict:
    """Ein abgelehnter Tag des Sammel-Imports für die Antwort: Nummer in der Liste, Datum nur geprüft (JJJJ-MM-TT, sonst ohne), Grund ohne Echo
    der Eingabe (Meldungen, die Eingaben zitieren, werden durch feste Texte ersetzt) und höchstens IMPORT_GRUND_MAX Zeichen. Keine Fehler."""
    r = {"nr": nr}
    try:
        r["datum"] = _datum(t.get("datum")).isoformat()
    except Fehler:
        pass
    text = str(e)
    r["grund"] = next((ersatz for anfang, ersatz in IMPORT_GRUND_OHNE_ECHO if text.startswith(anfang)), text)[:IMPORT_GRUND_MAX]
    return r


def tage_import(db: Db, p: dict, jetzt: datetime = None) -> dict:
    """Viele Tage in einem Zug speichern (Sammel-Import). Prüft alle Tage zuerst (wie tag_speichern, auch gegen die laufende Stempeluhr bis jetzt),
    schreibt erst dann in einer Transaktion. Fehler 400: Form der Liste falsch, oder ein Tag ist abgelehnt; dann ist nichts gespeichert, die Antwort
    nennt die Zahl („anzahl_abgelehnt“) und je Tag den Grund („abgelehnt“, höchstens IMPORT_GRUENDE_MAX, _import_grund)."""
    liste = p.get("tage")
    if not isinstance(liste, list) or len(liste) > 20000:
        raise Fehler("tage: Liste mit höchstens 20000 Einträgen erwartet")
    buendel, abgelehnt = [], []
    for nr, t in enumerate(liste):
        if not isinstance(t, dict):
            raise Fehler("tage: jeder Eintrag muss ein Objekt sein")
        if (t.get("art") or "") == "angespart":
            raise Fehler("Beim Sammel-Import ist „Angesparter Urlaub“ nicht erlaubt")
        try:
            tag_speichern(db, t, buendel, jetzt)
        except Fehler as e:
            abgelehnt.append((nr, t, e))
    if abgelehnt:
        gruende = [_import_grund(*a) for a in abgelehnt[:IMPORT_GRUENDE_MAX]]
        raise Fehler(IMPORT_ABGELEHNT.format(n=len(abgelehnt), alle=len(liste), erster=gruende[0]["grund"]), kennung=IMPORT_KENNUNG,
                     zusatz={"anzahl_abgelehnt": len(abgelehnt), "abgelehnt": gruende})
    db.tage_setzen(buendel)
    return {"ok": True, "tage": len(buendel)}


def _merken(db: Db, text: str, aufnahme: dict, stempel_alt: dict = None):
    """Merkt das Rückgängig einer Aktion (rueckgaengig.merken), ohne die Tage, die sie geschrieben, aber nicht verändert hat.
    Eingaben: Text der Leiste, {iso: (vorher, nachher)} aus db.aufnahme(), beim Gehen die alte Stempeluhr. Rückgabe: {"id", "text"} oder None."""
    return rueckgaengig.merken(db, text, {iso: paar for iso, paar in aufnahme.items() if paar[0] != paar[1]}, stempel_alt)


def _tag_von(db: Db, d: date):
    """Der gespeicherte Tag d oder None."""
    return next((t for t in db.tage(d.year) if t.datum == d), None)


def tag_mit_rueckgaengig(db: Db, p: dict) -> dict:
    """PUT /api/tag: speichert den Tag wie tag_speichern und merkt das Rückgängig, auch für die Tage der Krank-Phase, deren Attest mitgeändert wurde.
    Hat das Speichern den Tag geleert oder einen Eintrag entfernt, kommt der Stand davor in den Papierkorb (papierkorb.ablegen).
    Rückgabe: wie tag_speichern, dazu "rueckgaengig" ({"id", "text"} oder None). Fehler 400 wie tag_speichern; dann ist nichts gemerkt."""
    d = _datum(p.get("datum"))
    with db.aufnahme() as aufnahme:
        eintraege = stempel.eintraege(db, _tag_von(db, d))
        r = tag_speichern(db, p)
        vorher, nachher = aufnahme.get(d.isoformat(), (None, None))
        papierkorb.ablegen(db, d.isoformat(), vorher, nachher, eintraege, len(stempel.eintraege(db, _tag_von(db, d))))
    return {**r, "rueckgaengig": _merken(db, GESPEICHERT if nachher else GELEERT, aufnahme)}


def planen(db: Db, art: str, vorschau: dict, angespart: int = 0) -> dict:
    """POST /api/planung: trägt die Tage der Vorschau in einer Transaktion ein (scheitert ein Tag, ist nichts geschrieben) und merkt ein Rückgängig
    für alle. Die ersten „angespart“ Tage werden Angesparter Urlaub (Konto wie in der Vorschau: tag_speichern bucht das älteste freie), der Rest die Art.
    Rückgabe: {"ok", "eingetragen", "uebersprungen", "rueckgaengig"}. Fehler 400 aus tag_speichern."""
    buendel, notiz = [], {t.datum.isoformat(): t.notiz for t in db.tage_alle() if t.notiz}     # Plan-Tage tragen höchstens eine Notiz, die bleibt
    arten = ["angespart" if i < angespart else art for i in range(len(vorschau["neu"]))]
    with db.aufnahme() as aufnahme:
        for iso, tag_art in zip(vorschau["neu"], arten):
            tag_speichern(db, {"datum": iso, "art": tag_art, "notiz": notiz.get(iso, "")}, buendel)
        if buendel:
            db.tage_setzen(buendel)
    teile = [EINGETRAGEN_TEIL.format(n=n, tage="Tag" if n == 1 else "Tage", art=planung.PLAN_ARTEN[a]) for a, n in Counter(arten).items()]
    text = EINGETRAGEN.format(teile=" und ".join(teile) or EINGETRAGEN_TEIL.format(n=0, tage="Tage", art=planung.PLAN_ARTEN[art]))
    return {"ok": True, "eingetragen": len(buendel), "uebersprungen": vorschau["uebersprungen"], "rueckgaengig": _merken(db, text, aufnahme)}


def zeitraum_loeschen(db: Db, von: date, bis: date, art: str) -> dict:
    """DELETE /api/planung/…: löscht die Tage der Art im Zeitraum in einer Transaktion und merkt das Rückgängig. Die Notiz bleibt,
    ein Tag mit Notiz bleibt also ohne Art stehen. Geleerte Tage kommen wie bei PUT /api/tag in den Papierkorb (papierkorb.ablegen),
    ein Tag mit Notiz ebenso (art_weg): Wiederherstellen setzt seine Art zurück, sonst hülfe nur das Rückgängig der letzten Minute.
    Rückgabe: {"ok", "geloescht", "rueckgaengig"}."""
    ohne = regeln.OHNE_UHRZEIT
    tage = [t for t in db.tage_alle() if von <= t.datum <= bis and t.art == art]
    zeilen = [(t.datum, 0, 0, "", t.notiz, 0, "", 0, ohne, ohne, 0) for t in tage]
    with db.aufnahme() as aufnahme:
        if zeilen:
            db.tage_setzen(zeilen)
        eintraege = {t.datum.isoformat(): stempel.eintraege(db, t) for t in tage}
        danach = {t.datum.isoformat(): t for t in db.tage_alle() if von <= t.datum <= bis}
        for iso, (vorher, nachher) in aufnahme.items():
            papierkorb.ablegen(db, iso, vorher, nachher, eintraege.get(iso, []), len(stempel.eintraege(db, danach.get(iso))), art_weg=True)
    return {"ok": True, "geloescht": len(zeilen), "rueckgaengig": _merken(db, GELOESCHT, aufnahme)}


def ausbuchen(db: Db, b: dict, jetzt: datetime) -> dict:
    """POST /api/stempel mit „stop“: bucht die laufende Zeit (stempel.stop) und merkt das Rückgängig samt der alten Stempeluhr.
    Rückgabe: wie stempel.stop, dazu "rueckgaengig". Fehler: StempelFehler, ValueError (die Route meldet sie als 400)."""
    uhr = db.stempel_lesen()
    pause = None if b.get("pause") in (None, "") else _ganze_zahl(b["pause"], "Pause (Minuten)")
    with db.aufnahme() as aufnahme:
        r = stempel.stop(db, jetzt, str(b.get("ende") or ""), pause, b.get("art") or "", bool(b.get("freigabe")), b.get("ende_min"))
    return {**r, "rueckgaengig": _merken(db, gehen_text(r, b.get("als_pause") is True), aufnahme, uhr)}


def gehen_text(r: dict, als_pause: bool = False) -> str:
    """Text nach „Gehen“ aus der Antwort von stempel.stop: gebuchtes Ende (nicht die Uhr beim Absenden), gebuchte Zeit und, falls es eine gibt,
    die Pause des Tages, z. B. „Gehen um 16:05 Uhr gebucht · 08:05 Std. (Pause 00:30).“ als_pause (Knopf „Pause“): „Pause um …“ ohne Zusatz.
    Kommen und Gehen in derselben Minute (r["leer"]): NICHTS_GEBUCHT. Muss gleich lauten wie gehenText in stempeluhr.js."""
    if r.get("leer"):
        return NICHTS_GEBUCHT
    zeit = datetime.fromisoformat(r["ende"])
    if als_pause:
        return PAUSE_GEBUCHT.format(zeit=zeit, gebucht=r["gebucht"])
    text = AUSGEBUCHT.format(zeit=zeit, gebucht=r["gebucht"])
    return text + (AUSGEBUCHT_PAUSE.format(pause=fmt_hhmm(r["pause_min"])) if r["pause_min"] else "")


def einbuchen(db: Db, b: dict, jetzt: datetime) -> dict:
    """POST /api/stempel mit „start“: startet die Uhr (stempel.start) und merkt das Rückgängig, das sie wieder anhält; die Tage bleiben, wie sie sind.
    Rückgabe: wie stempel.start, dazu "rueckgaengig". Fehler: StempelFehler (die Route meldet sie als 400); dann bleibt ein offenes Rückgängig stehen."""
    r = stempel.start(db, b.get("art") or "ho", jetzt, str(b.get("beginn") or ""))
    text = EINGEBUCHT.format(start=r["start_text"], ort=ORT_TEXT[r["art"]])
    return {**r, "rueckgaengig": rueckgaengig.merken(db, text, {}, stempel_neu=db.stempel_lesen())}


def beginn_korrigieren(db: Db, b: dict, jetzt: datetime) -> dict:
    """POST /api/stempel mit „beginn“: setzt nur den Beginn der laufenden Uhr (stempel.beginn_korrigieren) und merkt das Rückgängig, das den alten
    Beginn wiederherstellt. Rückgabe: wie stempel.start, dazu "rueckgaengig". Fehler: StempelFehler (die Route meldet sie als 400; die Uhr bleibt)."""
    with db.lock:                                           # Lesen, Prüfen und Schreiben am Stück: ein „Gehen“ dazwischen startete die Uhr sonst neu
        alt = db.stempel_lesen()
        r = stempel.beginn_korrigieren(db, jetzt, b.get("beginn"))
        neu = db.stempel_lesen()
    text = BEGINN_KORRIGIERT.format(start=r["start_text"], ort=ORT_TEXT[r["art"]])
    return {**r, "rueckgaengig": rueckgaengig.merken(db, text, {}, alt, stempel_neu=neu)}


class ZeitenRouten:
    """Routen für Stempeluhr, Woche, Gleitzeit, Freizeit, Tage, Planung und Rückgängig; Teil der Klasse Handler (Mixin)."""

    def _routen_zeiten(self, m, p, db, demo_an):
        """Bedient Methode „m“ und Pfad „p“, wenn er zu diesem Bereich gehört; sonst NICHT_ZUSTAENDIG."""
        if m == "GET" and p == "/api/suche":
            return suche.suchen(db.tage_alle(), **_suche_kriterien(self.path.partition("?")[2]), zeitformat=konfig.CFG["zeitformat"])
        # Stempeluhr
        if p == "/api/stempel":
            jetzt = stempel.jetzt()                         # mit Versatz: „Gehen“ zählt über die Zeitumstellung echte Minuten
            if m == "GET":
                return stempel.status(db, jetzt)
            if m == "POST":
                b = self._body()
                aktion = b.get("aktion")
                try:
                    if aktion == "start":
                        return einbuchen(db, b, jetzt)
                    if aktion == "stop":
                        return ausbuchen(db, b, jetzt)
                    if aktion == "beginn":
                        return beginn_korrigieren(db, b, jetzt)
                    if aktion == "verwerfen":
                        return stempel.verwerfen(db, jetzt)
                except konfig.Meldung as e:                 # StempelFehler und Meldungen des Rechenkerns
                    raise Fehler(str(e))
                raise Fehler("Unbekannte Aktion der Stempeluhr. Möglich: start, stop, beginn, verwerfen")
        # Wochenansicht und Gleitzeit-Konto
        g = re.fullmatch(r"/api/woche/(\d{4})/(\d{1,2})", p)
        if m == "GET" and g:
            try:
                return stempel.mit_eintraegen(db, bericht.woche(db, int(g[1]), int(g[2]), konfig.CFG["zeitformat"]), konfig.CFG["zeitformat"], seite_tag=True,
                                             jetzt=stempel.jetzt())   # Seite Tag: jeder Eintrag für sich; laufende Uhr wie „Gehen“ jetzt
            except konfig.Meldung as e:
                raise Fehler(str(e))
        if p == "/api/gleitzeit":
            if m == "GET":
                return bericht.gleitzeit(db, konfig.CFG["zeitformat"])
            if m == "PUT":
                b = self._body()
                mm = re.fullmatch(r"([+\-−]?)\s*(\d{1,3}):([0-5]\d)", str(b.get("stand", "")).strip())
                if not mm:
                    raise Fehler("Stand: Format hh:mm, zum Beispiel 57:40 oder -03:15")
                stand, vorz = int(mm[2]) * 60 + int(mm[3]), (-1 if mm[1] in ("-", "−") else 1)
                try:
                    woche.stand_setzen(db, vorz * stand, _datum(b.get("datum") or date.today().isoformat()))
                except konfig.KonfigFehler as e:            # Datum vor „Erfassung gültig ab“, Konto über der Grenze; andere Fehler ohne Text (500)
                    raise Fehler(str(e))
                return bericht.gleitzeit(db, konfig.CFG["zeitformat"])
        if m == "PUT" and p == "/api/tag":
            return tag_mit_rueckgaengig(db, self._body())
        if m == "POST" and p == "/api/tage":
            return tage_import(db, self._body())
        if p == "/api/freizeit":
            if m == "GET":
                return bericht.gleitzeit(db, konfig.CFG["zeitformat"])
            if m == "PUT":
                b = self._body()
                mm = re.fullmatch(r"([+\-−]?)\s*(\d{1,3}):([0-5]\d)", str(b.get("stand", "")).strip())
                if not mm:
                    raise Fehler("Stand: Format hh:mm, zum Beispiel 12:30 oder -02:00")
                try:
                    woche.freizeit_stand_setzen(db, (-1 if mm[1] in ("-", "−") else 1) * (int(mm[2]) * 60 + int(mm[3])), _datum(b.get("datum") or date.today().isoformat()))
                except konfig.KonfigFehler as e:            # Datum vor „Erfassung gültig ab“, Konto über der Grenze; andere Fehler ohne Text (500)
                    raise Fehler(str(e))
                return bericht.gleitzeit(db, konfig.CFG["zeitformat"])
        if m == "GET" and p == "/api/freizeit/verlauf":        # Karte Freizeitkonto der Seite Sondertage, nur lesend
            return woche.freizeit_verlauf(db, date.today(), konfig.CFG["zeitformat"])
        # Urlaubsplanung: künftige Urlaubs-/Gleit-/Familientage (normale Tageseinträge)
        if m == "GET" and p == "/api/planung":
            return {"zeitraeume": planung.zeitraeume(db)}
        if m == "POST" and p in ("/api/planung/vorschau", "/api/planung"):
            b = self._body()
            art, von, bis = _text(b.get("art"), "Art"), _datum(b.get("von")), _datum(b.get("bis") or b.get("von"))
            angespart = _ganze_zahl(0 if b.get("angespart") is None else b["angespart"], "Davon Angesparter Urlaub")
            try:
                v = planung.vorschau(db, art, von, bis, angespart=angespart)
            except planung.PlanFehler as e:
                raise Fehler(str(e))
            if p.endswith("vorschau"):
                return v
            if v["gesperrt"]:
                raise Fehler(next(x["warnung"] for x in v["jahre"] if x["gesperrt"]))
            return planen(db, art, v, angespart)
        g = re.fullmatch(r"/api/planung/(\d{4}-\d{2}-\d{2})_(\d{4}-\d{2}-\d{2})_(\w+)", p)
        if m == "DELETE" and g:
            von, bis, art = _datum(g[1]), _datum(g[2]), g[3]
            if art not in planung.PLAN_ARTEN or von < date.today():
                raise Fehler("Nur künftige Plan-Tage können gelöscht werden")
            return zeitraum_loeschen(db, von, bis, art)
        # Rückgängig der letzten Aktion (eine Stufe, nur im Speicher des Dienstes)
        if m == "POST" and p == "/api/rueckgaengig":
            try:
                return rueckgaengig.anwenden(db, self._body().get("id"))
            except rueckgaengig.RueckgaengigFehler as e:
                raise Fehler(str(e), e.status)
        if m == "POST" and p == "/api/rueckgaengig/ende":
            rueckgaengig.ende(db, self._body().get("id"))
            return {"ok": True}
        if m == "GET" and p == "/api/papierkorb":
            return {"eintraege": papierkorb.liste(db)}
        if m == "POST" and p == "/api/papierkorb/wiederherstellen":
            try:
                return aus_papierkorb(db, self._body().get("id"))
            except papierkorb.PapierkorbFehler as e:
                raise Fehler(str(e), e.status)
        return NICHT_ZUSTAENDIG
