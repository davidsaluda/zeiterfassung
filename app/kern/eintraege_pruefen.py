# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Daten prüfen: sucht im ganzen Datenbestand nach Auffälligkeiten und liefert verständliche Hinweise mit Sprung zum Tag.
Die Prüfung liest nur (über die Lese-Funktionen von Db, regeln, feiertage und bericht), keine Verbindung nach außen. Schreiben kann nur
„ignorieren“: Es merkt einen Befund als Einstellung (Db.befund_ignorieren), damit er nicht mehr in der Liste steht.
Gedacht für Einträge, die die Eingabe heute verhindert, die aber über Synchronisieren, Import oder alte Sicherungen in der Datenbank stehen."""
import hashlib
from datetime import date

from daten import konfig, stempel
from kern import bericht
from kern import feiertage
from kern import regeln
from kern.zeit import fmt_hhmm

SCHLUESSEL_LAENGE = 16                                      # Hex-Zeichen des Schlüssels eines Funds (muss zu db.PRUEFEN_IGNORIERT_META passen)
FUNDE_MAX = 500                                             # mehr zeigt die Liste nicht, der Rest steht als Zahl in „mehr“
GEHEN_VOR_KOMMEN, DOPPELT, FEIERTAG, URLAUB = "gehen-vor-kommen", "doppelt", "zeit-an-feiertag", "urlaub-ueber-anspruch"
BEFREIT_FREI = "dienstbefreiung-frei"                       # Dienstbefreiung an einem Tag ohne Soll zählt nicht (09.12.2026)
BEFREIT_ZUVIEL = "dienstbefreiung-zuviel"                   # mehr Dienstbefreiung als bis zum Tagessoll fehlt: zählt nur bis dahin
LAUFENDE_UHR_ID = stempel.LAUFENDE_UHR_ID                 # nach Synchronisieren oder Wiederherstellen (Entscheidung des Entwicklers 08.12.2026)
UHR_VERWORFEN = "uhr-verworfen"                            # Uhr, die beim Synchronisieren der Konfliktregel weichen musste (Entscheidung des Entwicklers 16.12.2026)
FEHLER, HINWEIS = "fehler", "hinweis"
SCHWERE = {GEHEN_VOR_KOMMEN: FEHLER, DOPPELT: FEHLER, FEIERTAG: HINWEIS, URLAUB: FEHLER, LAUFENDE_UHR_ID: FEHLER, UHR_VERWORFEN: FEHLER, BEFREIT_FREI: HINWEIS, BEFREIT_ZUVIEL: HINWEIS}   # Arbeit am Feiertag kann gewollt sein
ZIEL_TAG = "#/tag/{}"
ZIEL_URLAUB = "#/urlaub"
ZIEL_SYNC = "#/sync"
GANZER_TAG = regeln.ABWESEND                                # ganztägige Arten; „Krank im Dienst“ gehört nicht dazu
NICHT_AM_FEIERTAG = regeln.WERKTAG_ARTEN                    # zählen an freien Tagen nicht (regeln.summe)
EIGENER_FREIER_TAG = "eigener freier Tag"
TEXT_HALB = "nur Kommen oder nur Gehen eingetragen"
TEXT_GEHEN = "Gehen ({gehen}) liegt nicht nach Kommen ({kommen})"
TEXT_KOMMEN = "Kommen liegt nicht zwischen 00:00 und 23:59"
TEXT_GEHEN_MAX = "Gehen liegt nach " + fmt_hhmm(regeln.GEHEN_MAX_MIN)
TEXT_PAUSE = f"Pause liegt nicht zwischen 0 und {regeln.PAUSE_HAND_MAX_MIN // 60} Stunden"
TEXT_PAUSE_LANG = "Die Pause ist länger als die Zeit von Kommen bis Gehen"
MINUTEN_TAG = 1440
TEXT_DOPPELT = "{art} und {zeit} Stunden Arbeitszeit am selben Tag"
TEXT_KONFLIKT = "zwei Fassungen nach dem Synchronisieren"
TEXT_UHR_VERWORFEN = ("Stempeluhr ab {beginn} Uhr ({ort}) beim Synchronisieren beendet, nicht gebucht: Auf einem anderen Gerät lief schon "
                      "eine Uhr oder sie wurde dort beendet. Bitte die Zeit nachtragen")
TEXT_FEIERTAG_ZEIT = "{zeit} Stunden Arbeitszeit"
TEXT_FEIERTAG_ART = "{art} zählt an freien Tagen nicht"
TEXT_BEFREIT_FREI = "Dienstbefreiung zählt an freien Tagen nicht"
TEXT_BEFREIT_DOPPELT = "{art} und {zeit} Stunden Dienstbefreiung am selben Tag"
TEXT_BEFREIT_ZUVIEL = "Von {zeit} Stunden Dienstbefreiung zählen nur {zaehlt} (Tagessoll minus gearbeitete Zeit)"
TEXT_OHNE_STUNDEN = "{art} zählt in {grund} nicht"
TEXT_JAHR = "{jahr}: {tage} mehr eingetragen als Anspruch und Übertrag."
TEXT_LAUFENDE_UHR = "Eintrag {von}–{bis} überschneidet sich mit der laufenden Stempeluhr (seit {beginn} Uhr). Bitte den Tag ändern, sonst wird „Gehen“ abgelehnt."
TEXT_KONTO = "Angesparter Urlaub aus {herkunft}: {tage} mehr genommen als angespart."


IGNORIEREN_FEHLER = "Diesen Befund gibt es nicht mehr. Bitte Daten prüfen neu starten."
WAHL_FEHLER = "ignorieren: true oder false erwartet"


def pruefen(db) -> dict:
    """Ergebnis für GET /api/pruefen: {"funde": höchstens FUNDE_MAX sichtbare Funde nach Datum, "ignoriert": höchstens FUNDE_MAX ignorierte Funde,
    "tage": Anzahl Tage der Datenbank, "mehr": weggelassene sichtbare Funde}. Ignoriert ist ein Fund, dessen Schlüssel als Einstellung gemerkt ist.
    Die ignorierten kommen ungekürzt: Jeder kam einzeln per Knopf dazu, die Zahl darunter soll stimmen."""
    return _ergebnis(db, funde(db))


def _ergebnis(db, alle: list) -> dict:
    """Ergebnis wie pruefen aus schon gerechneten Funden „alle“ (ignorieren rechnet sie so nur einmal)."""
    ignoriert = db.befunde_ignoriert()
    sichtbar = [f for f in alle if f["schluessel"] not in ignoriert]
    weg = [f for f in alle if f["schluessel"] in ignoriert]
    return {"funde": sichtbar[:FUNDE_MAX], "ignoriert": weg, "tage": len(db.tage_alle()), "mehr": max(0, len(sichtbar) - FUNDE_MAX)}


def ignorieren(db, schluessel, an) -> dict:
    """Fund mit „schluessel“ ignorieren (an True) oder wieder anzeigen (an False); gemerkt als Einstellung (wandert mit Sync und Sicherung).
    Ignorieren nimmt nur Schlüssel heutiger Funde an, damit die Einstellungen nicht ohne Grenze wachsen; Wieder anzeigen nur gemerkte.
    Rückgabe: das neue Ergebnis wie pruefen. Fehler: KonfigFehler bei unbekanntem Schlüssel oder an nicht true/false; dann ist nichts geschrieben."""
    if not isinstance(an, bool):
        raise konfig.KonfigFehler(WAHL_FEHLER)
    alle = funde(db)
    erlaubt = {f["schluessel"] for f in alle} if an else db.befunde_ignoriert()
    if not isinstance(schluessel, str) or schluessel not in erlaubt:
        raise konfig.KonfigFehler(IGNORIEREN_FEHLER)
    db.befund_ignorieren(schluessel, an)
    return _ergebnis(db, alle)


def funde(db) -> list:
    """Alle Funde nach Datum sortiert; je Fund {"id", "datum" (JJJJ-MM-TT), "text", "ziel", "schwere" (fehler|hinweis)}."""
    tage = db.tage_alle()
    jahre = sorted({t.datum.year for t in tage})
    frei = {j: _freie_tage(db, j) for j in jahre}
    eigene, abschnitte = {j: db.eigene_frei_tage(j) for j in jahre}, db.abschnitte()
    r = []
    for t in tage:
        r += _gehen_vor_kommen(t) + _doppelt(t) + _feiertag(t, frei[t.datum.year])
        r += _ohne_stunden(t, eigene[t.datum.year], abschnitte) + _dienstbefreiung(t, eigene[t.datum.year], abschnitte)
    r += _konflikte(db) + _urlaub(db, jahre, tage) + _laufende_uhr(db) + uhr_verworfen(db)
    return sorted(r, key=lambda f: f["datum"])


def _fund(kennung: str, d: date, text: str, ziel: str = "") -> dict:
    """Ein Fund; ohne Ziel springt er zum Tag. Sein Schlüssel kommt aus Art und Text (Jahr oder Tag und Zahl stehen im Text), nicht aus dem Datum:
    Der Urlaubs-Fund trägt den letzten Urlaubstag, der sich bei gleicher Zahl verschieben kann. Ändert sich die Zahl, ändert sich der Schlüssel."""
    return {"id": kennung, "datum": d.isoformat(), "text": text, "ziel": ziel or ZIEL_TAG.format(d.isoformat()), "schwere": SCHWERE[kennung],
            "schluessel": hashlib.sha256(f"{kennung}|{text}".encode()).hexdigest()[:SCHLUESSEL_LAENGE]}


def _am_tag(kennung: str, d: date, text: str, ziel: str = "", name: str = "") -> list:
    """Ein Fund mit Datum (und Namen des Feiertags) vor dem Text, als Liste."""
    kopf = f"{bericht.de(d)} ({name})" if name else bericht.de(d)
    return [_fund(kennung, d, f"{kopf}: {text}.", ziel)]


def _arbeitszeit(t) -> int:
    """Arbeitszeit des Tages in Minuten (Homeoffice und Büro)."""
    return t.ho + t.dst


def _gehen_vor_kommen(t) -> list:
    """Halbe oder unmögliche Uhrzeiten (Grenzen wie regeln.arbeitszeit), je Fall ein eigener Text.
    Gehen nach Mitternacht (bis 48:00) ist erlaubt."""
    text = _uhrzeit_fehler(t.kommen, t.gehen, t.pause)
    return _am_tag(GEHEN_VOR_KOMMEN, t.datum, text) if text else []


def _uhrzeit_fehler(kommen: int, gehen: int, pause: int) -> str:
    """Text zur ersten unmöglichen Angabe, leer wenn alles möglich ist oder der Tag keine Uhrzeit hat."""
    if kommen == gehen == regeln.OHNE_UHRZEIT:
        return ""
    if regeln.OHNE_UHRZEIT in (kommen, gehen):
        return TEXT_HALB
    if gehen <= kommen:
        return TEXT_GEHEN.format(gehen=fmt_hhmm(gehen), kommen=fmt_hhmm(kommen))
    try:
        regeln.arbeitszeit(kommen, gehen, pause)             # die Grenzen gelten nur dort; hier nur der passende Text
        return ""
    except ValueError:
        pass
    if not 0 <= kommen < MINUTEN_TAG:
        return TEXT_KOMMEN
    if gehen > regeln.GEHEN_MAX_MIN:
        return TEXT_GEHEN_MAX
    return TEXT_PAUSE if not 0 <= pause <= regeln.PAUSE_HAND_MAX_MIN else TEXT_PAUSE_LANG


def _doppelt(t) -> list:
    """Ganztägige Art (Urlaub, Krank …) und Arbeitszeit am selben Tag."""
    if t.art not in GANZER_TAG or not _arbeitszeit(t):
        return []
    return _am_tag(DOPPELT, t.datum, TEXT_DOPPELT.format(art=regeln.ARTEN[t.art], zeit=fmt_hhmm(_arbeitszeit(t))))


def _konflikte(db) -> list:
    """Offene Konflikte des Synchronisierens an Tagen (zwei Fassungen desselben Tages)."""
    return [f for art, schluessel in db.konflikte() if art == "tag"
            for f in _am_tag(DOPPELT, date.fromisoformat(schluessel), TEXT_KONFLIKT, ZIEL_SYNC)]


def _laufende_uhr(db) -> list:
    """Tage, deren Einträge die laufende Stempeluhr bis jetzt (db.uhr) schneiden (stempel.tage_an_der_uhr): Synchronisieren
    übernimmt sie, „Gehen“ lehnt dann die doppelte Zeit ab. Der Text nennt nie jetzt: So bleibt der Schlüssel gleich, solange die Uhr läuft."""
    return [f for d, treffer in stempel.tage_an_der_uhr(db, db.uhr()) for f in _am_tag(LAUFENDE_UHR_ID, d, TEXT_LAUFENDE_UHR.format(**treffer))]


def uhr_verworfen(db) -> list:
    """Die Uhren, die beim Synchronisieren weichen mussten (stempel.VERWORFEN_META, sync.uhr_entscheiden), je eine als Fund mit Datum und Uhrzeit
    ihres Beginns. Ist die Zeit ab dem Beginn nach der Meldung nachgetragen (stempel.nachgetragen), ist der Fund erledigt."""
    return [f for uhr in stempel.verworfen_aus_text(db.meta_lesen(stempel.VERWORFEN_META)) if not stempel.nachgetragen(db, uhr)
            for f in _am_tag(UHR_VERWORFEN, uhr["start"].date(), TEXT_UHR_VERWORFEN.format(beginn=uhr["start"].strftime("%H:%M"),
                                                                                         ort=stempel.ORT_NAMEN[uhr["art"]]))]


def _freie_tage(db, jahr: int) -> dict:
    """Freie Tage des Jahres: {Datum: Name}. Gesetzliche Feiertage immer; Heiligabend, Silvester und eigene freie Tage
    nur an Werktagen, denn sie geben nur einen Werktag frei (am Wochenende ist Arbeit dort gewollte Wochenendarbeit)."""
    frei = dict.fromkeys(db.jahr_einstellung(jahr)["eigene_frei"], EIGENER_FREIER_TAG)
    frei.update(feiertage.freie_tage(jahr))
    gesetzlich = feiertage.feiertage(jahr)
    return {d: name for d, name in frei.items() if d in gesetzlich or d.weekday() < 5}


def _feiertag(t, frei: dict) -> list:
    """Arbeitszeit oder eine Werktag-Art (Urlaub, Gleittag, Familientag) an einem freien Tag aus _freie_tage; ein gewöhnliches Wochenende ist gewollt und zählt nicht."""
    name = frei.get(t.datum)
    if not name:
        return []
    if _arbeitszeit(t):
        return _am_tag(FEIERTAG, t.datum, TEXT_FEIERTAG_ZEIT.format(zeit=fmt_hhmm(_arbeitszeit(t))), name=name)
    if t.art in NICHT_AM_FEIERTAG:
        return _am_tag(FEIERTAG, t.datum, TEXT_FEIERTAG_ART.format(art=regeln.ARTEN[t.art]), name=name)
    return []


def _dienstbefreiung(t, eigene, abschnitte) -> list:
    """Dienstbefreiung (ganzer Tag oder stundenweise) an einem Tag ohne Soll (Wochenende, Feiertag, freier Tag, Abschnitt): zählt nicht;
    stundenweise neben einer ganztägigen Art: doppelt; mehr Stunden als bis zum Tagessoll fehlen (etwa gestempelt nach der Eintragung): zählt nur
    bis dahin (regeln.befreit_min). Die Eingabe verhindert die ersten beiden, Sync, Import und alte Sicherungen nicht."""
    if t.befreit and t.art in GANZER_TAG:
        return _am_tag(DOPPELT, t.datum, TEXT_BEFREIT_DOPPELT.format(art=regeln.ARTEN[t.art], zeit=fmt_hhmm(t.befreit)))
    if (t.befreit or t.art == regeln.DIENSTBEFREIUNG) and not regeln.ist_soll_tag(t.datum, eigene, abschnitte):
        return _am_tag(BEFREIT_FREI, t.datum, TEXT_BEFREIT_FREI)
    zaehlt = regeln.befreit_min(t.datum, t, eigene, abschnitte)
    if t.befreit > zaehlt:
        return _am_tag(BEFREIT_ZUVIEL, t.datum, TEXT_BEFREIT_ZUVIEL.format(zeit=fmt_hhmm(t.befreit), zaehlt=fmt_hhmm(zaehlt)))
    return []


def _ohne_stunden(t, eigene, abschnitte) -> list:
    """Urlaub, Gleittag oder Familientag an einem Werktag in einem Abschnitt ohne Stunden (regeln.ohne_stunden_eintrag): zählt nicht."""
    grund = regeln.ohne_stunden_eintrag(t.datum, t.art, eigene, abschnitte)
    return _am_tag(FEIERTAG, t.datum, TEXT_OHNE_STUNDEN.format(art=regeln.ARTEN[t.art], grund=grund)) if grund else []


def _anzahl(n: float, einzahl: str, mehrzahl: str) -> str:
    """Anzahl mit Komma und passendem Wort („1 Tag“, „2 Tage“, „0,5 Tage“)."""
    return f"{n:g}".replace(".", ",") + " " + (einzahl if n == 1 else mehrzahl)


def _urlaub(db, jahre: list, tage: list) -> list:
    """Urlaub über Anspruch und Übertrag je Jahr (bericht.urlaub_stand) und überzogene angesparte Konten (einmal, sie gelten für alle Jahre).
    Datum des Funds: der letzte Urlaubstag des Jahres bzw. der letzte Tag aus dem Konto."""
    r = []
    for j in jahre:
        rest = bericht.urlaub_stand(db, j)["rest"]
        if rest < 0:
            d = max((t.datum for t in tage if t.datum.year == j and t.art == "urlaub"), default=date(j, 12, 31))
            r.append(_fund(URLAUB, d, TEXT_JAHR.format(jahr=j, tage=_anzahl(-rest, "Urlaubstag", "Urlaubstage")), ZIEL_URLAUB))
    konten = bericht.urlaub_stand(db, jahre[-1])["konten"] if jahre else []
    for k in konten:
        if k["rest"] < 0:
            d = max(t.datum for t in tage if t.art == "angespart" and t.konto == k["herkunft"])
            r.append(_fund(URLAUB, d, TEXT_KONTO.format(herkunft=k["herkunft"], tage=_anzahl(-k["rest"], "Tag", "Tage")), ZIEL_URLAUB))
    return r
