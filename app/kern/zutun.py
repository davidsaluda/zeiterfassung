# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Karte „Zu tun“ der Übersicht (Auftrag 18.11.2026): sammelt, was die Person erledigen sollte, aus dem Rechenkern
und dem Stand von Sicherung und Synchronisieren. Gleich in allen Fassungen; gerechnet wird nur mit vorhandenen Funktionen (Krank, Urlaub, Quote, Saldo).
Ein Eintrag: {"id", "stufe" (rot, gelb, info), "text", "knopf", "ziel" ("#/<seite>")}, ausgeblendet dazu "ausgeblendet" (markieren), bei tage-fehlen mit mehreren Tagen dazu "fehlend" (ISO-Daten). Abgeschaltete Module erzeugen keine Einträge."""
from datetime import date, datetime, timedelta

from kern import bericht
from kern import eintraege_pruefen
from daten import konfig
from daten.db_schema import ERLEDIGT, ZUTUN_AUS_VORSILBE, ZUTUN_KENNUNG, ZUTUN_SPAETER_VORSILBE
from kern import regeln
from daten import sicherung
from daten import stempel
from daten import update
import urheber
from kern import urlaub as ur
from kern import woche as wo
from kern.zeit import fmt_dauer, fmt_tage as _tage, fmt_zahl as _zahl

STUFEN = ("rot", "gelb", "info")                 # Reihenfolge in der Karte
UPDATE_PLATTFORMEN = ("desktop", "android")       # nur dort führt der Knopf zur Release-Seite; sonst lädt die Web-App neu bzw. aktualisiert die Verwaltung
JETZT_AKTUALISIEREN = "Jetzt aktualisieren"         # Knopf zur Datei des neuesten Release (update.DOWNLOAD)
SYNC_ALT_TAGE = 7
GERAET_HINKT = "{wer} seit dem {datum} hinterher: Eine Änderung dieses Geräts fehlt dort noch. Details unter Synchronisieren, Stand der Geräte."
NETZ_FRAGE_TEXT = "Die Freigabe für andere Geräte ist zu, bis du dieses Netz bestätigst (Synchronisieren → Ist das dein Heimnetz?)."
TEXT_NACHT_FEHLER = "Nachtsicherung am {datum} fehlgeschlagen. Ordner „sicherung“ im Datenordner prüfen (Rechte, freier Platz)."
TEXT_PROBE_FEHLER = "Probe der Sicherung am {datum} fehlgeschlagen: Die Sicherung ließ sich nicht fehlerfrei einspielen. Bitte „Daten prüfen“ starten. Die App probt erneut beim nächsten Start und nach der nächsten Nachtsicherung."
GERAET_KAPUTT_TAGE = 30                           # so lange meldet Zu tun eine neu angelegte Gerätedatei
GERAET_KAPUTT_TEXT = ("Die Gerätedatei war beschädigt und wurde am {datum} neu angelegt. Passwort, Synchronisieren und Anmeldungen bitte neu einrichten."
                      " Die alte Datei liegt als „geraet.json.kaputt-…“ im Datenordner.")
LUECKE_TAGE = 31                                  # so weit zurück sucht „Arbeitstage ohne Eintrag“
MODUL_GEHEN = "gehen_vergessen"                 # Frage „Gehen vergessen?“ samt Eintrag stempel-offen (eigenes Modul seit 24.12.2026)
WOCHENTAGE = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")
ZIEL_TAG = "#/tag/{}/bearbeiten"                  # öffnet den Tag zum Bearbeiten (oberflaeche-uebergaben 1.5, entschieden: „/bearbeiten“)
VERFALL_TAGE = 90                                 # so lange vor dem Verfall meldet Zu tun (gelb, ab FRIST_ROT_TAGE rot): Zeit genug, die Tage zu planen
VERFALL_TEXT = "{rest} angesparter Urlaub aus {herkunft} {verb} am {bis} ({wann})."
JAHRESWECHSEL_MONAT = 1
PLAN_VORLAUF_MONAT = 11                           # ab diesem Monat bieten Brückentage und Einstellungen auch das Folgejahr an (wie grundlage.js)
URLAUB_PLANEN_MONAT = 12                          # in diesem Monat erinnert Zu tun an die Planung des Folgejahres
URLAUB_PLANEN = "Urlaub {jahr} planen"
AUS_SCHRITT = "aus"
FRIST_WARNEN_TAGE = 42                            # so lange vor der Frist des Resturlaubs meldet Zu tun (gelb)
FRIST_ROT_TAGE = 14                               # ab hier rot (auch wenn alles angespart würde: der Resturlaub ist dann weg)
NACH_FRIST_TAGE = 42                              # so lange zeigt Zu tun nach der Frist mindestens, was angespart wurde und was verfallen ist
FRIST_TEXT = "Resturlaub {vorjahr}: noch {offen} bis {frist} {danach}"         # frist endet mit Punkt (TT.MM.)
DANACH_ANSPAREN = "Danach werden {angespart} angespart, {verfallen} verfallen."
DANACH_ALLES_ANGESPART = "Danach werden sie angespart."
DANACH_VERFALL = "Danach verfallen sie."
DANACH_VORAUSSICHTLICH = "Danach verfallen sie voraussichtlich."
NACH_ANGESPART = "{angespart} aus {vorjahr} angespart, {verfallen} verfallen."
NACH_ALLES_ANGESPART = "{angespart} aus {vorjahr} angespart."
NACH_VERFALLEN = "{verfallen} aus {vorjahr} verfallen."
NACH_VORAUSSICHTLICH = "{verfallen} aus {vorjahr} verfallen voraussichtlich (nur, wenn dein Arbeitgeber vorher auf den Verfall hingewiesen hat)."
ANMELDUNG_UNBEKANNT = "Das Synchronisieren mit dem Server braucht eine neue Anmeldung."
SYNC_FEHLER = "Das letzte Synchronisieren ist fehlgeschlagen."
SYNC_FEHLER_ZIEL = "Das letzte Synchronisieren mit {ziele} ist fehlgeschlagen."
EIGENE_ABLAGE = ("lokal", "browser")         # Ziel-Arten, die es ohne Zutun der Person gibt (sicherung.ZIEL_ARTEN ohne drive)
WEB_SPEICHER = "browser"                      # dort schützt dasselbe Passwort auch die Sicherung: Nur ein Synchronisieren zeigt, dass es begonnen ist
ZIEL_NAMEN = {"github": "GitHub", "netz": "dem eigenen Server", "ablage": "diesem Gerät als Speicherort", "drive": "Google Drive"}   # sonst: der Ordner
ZIEL_ORDNER = "dem Ordner"
LAUFENDE_UHR_ID = stempel.LAUFENDE_UHR_ID                 # dieselbe Kennung wie in Daten prüfen
LAUFENDE_UHR_TEXT = "Ein Eintrag am {datum} überschneidet sich mit der laufenden Stempeluhr. Bitte den Tag ändern, sonst wird „Gehen“ abgelehnt."
STEMPEL_MITTERNACHT = "Die Stempeluhr endet jetzt spätestens um 23:59. Einstellen unter Arbeitszeit."
TAGESSOLL_BESTAND = "Wochenstunden passen nicht zu den Arbeitstagen: mehr als 24 Stunden je Arbeitstag. Bitte unter Arbeitszeit ändern."
TAGESSOLL_ABSCHNITT = "Der Abschnitt vom {von} bis {bis} hat mehr als 24 Stunden je Arbeitstag. Bitte unter Arbeitszeit ändern."
ARBEITSZEIT_ZIEL = "#/einstellungen/arbeitszeit"
SPAETER_TAGE = 7                                  # „Später“ blendet so viele Tage aus
AUSBLENDEN = {"spaeter": ZUTUN_SPAETER_VORSILBE, "aus": ZUTUN_AUS_VORSILBE}   # Wahl unter „Ausblenden“ und ihr Meta-Satz
AUSBLENDEN_FEHLER = "Eintrag oder Wahl unbekannt."
BIS_FEHLER = "Später bis: Datum JJJJ-MM-TT von 1970 bis 2200"


def _eintrag(id_: str, stufe: str, text: str, knopf: str, ziel: str) -> dict:
    """Ein Eintrag der Karte in der festen Form."""
    return {"id": id_, "stufe": stufe, "text": text, "knopf": knopf, "ziel": ziel}


def _tagen(n) -> str:
    """Zahl mit „Tag“ oder „Tagen“ (Dativ: „vor 48 Tagen“)."""
    return f"{_zahl(n)} {'Tag' if n == 1 else 'Tagen'}"


def _datum(text):
    """Datum aus einem ISO-Text (Datum oder Zeitpunkt); None, wenn leer oder unlesbar."""
    try:
        return date.fromisoformat(str(text)[:10])
    except ValueError:
        return None


def eintraege(db, heute: date, stand: dict) -> list:
    """Alle Einträge der Karte, rot vor gelb vor info. heute: date oder datetime (mit Uhrzeit gilt für die Stempeluhr die Dauer gehen_hinweis_min, nicht die Tagesgrenze).
    stand: Stand von Synchronisieren und Sicherung (wie GET /api/abgleich, dazu plattform, letzte_sicherung, admin); fehlende Schlüssel melden nichts.
    Modul „zutun“ aus: leere Liste."""
    aus = set(konfig.fuer(_tag(heute))["module_aus"])
    if "zutun" in aus:
        return []
    an = aus.isdisjoint
    r = []
    if an({"sicherung"}):
        r += _nachtsicherung(stand) + _probe(stand) + _sicherung(db, _tag(heute), stand)
    if an({"abgleich"}) and not stand.get("modul_aus"):
        r += _sync(_tag(heute), stand)
    vergessen = vergessener_tag(db, _tag(heute)) if an({"stempel"}) else None
    if an({"monat"}):
        r += _luecken(db, _tag(heute), vergessen)
    if an({"stempel"}):
        uhr_heute = _wanduhr_der_uhr(db, heute)
        r += (_stempel(db, uhr_heute) if an({MODUL_GEHEN}) else []) + _uhr_kuenftig(db, _tag(uhr_heute)) + _laufende_uhr(db, heute) + _uhr_verworfen(db) + _vergessen(vergessen, _tag(heute)) + _stempel_mitternacht(db, _tag(heute))
    if an({"krank"}):
        r += _attest(db, _tag(heute))
    if an({"urlaub", "angespart"}):
        r += _verfall(db, _tag(heute))
    if an({"urlaub"}):
        r += _resturlaub(db, _tag(heute))
    if an({"urlaub", "planung"}):
        r += _urlaub_planen(_tag(heute))
    if an({"monatsnachweis"}):
        r += _monatsnachweis(db, _tag(heute))
    r += _startwerte(db, _tag(heute))
    r += _quote(db, _tag(heute), an({"horest"}))
    if an({"horest"}):
        r += _quote_monat(db, _tag(heute))
    if an({"gleitzeit"}):
        r += _saldo(db, _tag(heute)) + _kappung(db, _tag(heute))
    r += _geraet_kaputt(_tag(heute), stand) + _tagessoll(db, _tag(heute)) + _admin(stand.get("admin")) + _update(stand)
    return sorted(r, key=lambda e: STUFEN.index(e["stufe"]))


def ausblenden(db, kennung, art, heute: date, bis=None) -> None:
    """„Später“ (art "spaeter", bis heute + SPAETER_TAGE) oder „Nicht mehr zeigen“ (art "aus") für den Eintrag „kennung“, als Meta-Satz, der
    mit Synchronisieren und Sicherung wandert. Jede Kennung der richtigen Form, auch eines gerade nicht gemeldeten Eintrags (Übernahme alter
    Merker aus dem Browser-Speicher). bis (Text JJJJ-MM-TT, nur bei dieser Übernahme): ein alter Merker behält sein Datum, höchstens
    heute + SPAETER_TAGE; heute oder früher zeigt den Eintrag sofort wieder. Fehler: KonfigFehler bei ungültiger Kennung, Wahl oder bis;
    dann ist nichts geschrieben."""
    if not isinstance(kennung, str) or not ZUTUN_KENNUNG.fullmatch(kennung) or not isinstance(art, str) or art not in AUSBLENDEN:
        raise konfig.KonfigFehler(AUSBLENDEN_FEHLER)
    grenze = heute + timedelta(days=SPAETER_TAGE)
    if bis is not None:
        grenze = min(grenze, konfig._datum_im_bereich(bis, BIS_FEHLER))
    db.meta_setzen(AUSBLENDEN[art] + kennung, grenze.isoformat() if art == "spaeter" else ERLEDIGT)


def markieren(db, liste: list, heute: date) -> list:
    """Die Einträge aus „liste“, ausgeblendete mit "ausgeblendet": True (die Oberfläche zeigt sie nicht, zählt sie aber für das Band zur Sicherung).
    „Später“ gilt bis zum Tag vor seinem Datum und nur, wenn es höchstens SPAETER_TAGE voraus liegt (ein Wert aus einer fremden Datei versteckte
    sonst einen roten Eintrag für immer); „Nicht mehr zeigen“ nie für rote."""
    aus = {k[len(ZUTUN_AUS_VORSILBE):] for k, v in db.meta_mit(ZUTUN_AUS_VORSILBE).items() if v == ERLEDIGT}
    spaeter = {k[len(ZUTUN_SPAETER_VORSILBE):]: _datum(v) for k, v in db.meta_mit(ZUTUN_SPAETER_VORSILBE).items()}
    grenze = heute + timedelta(days=SPAETER_TAGE)

    def versteckt(e):
        """Ist der Eintrag ausgeblendet?"""
        bis = spaeter.get(e["id"])
        return (bis is not None and heute < bis <= grenze) or (e["stufe"] != "rot" and e["id"] in aus)
    return [{**e, "ausgeblendet": True} if versteckt(e) else e for e in liste]


def _tagessoll(db, heute: date) -> list:
    """tagessoll (gelb): Die heutigen Regeln oder ein Abschnitt nur mit Wochenstunden, der heute oder später gilt (konfig.abschnitte_ueber_tagessoll),
    haben mehr als 24:00 Soll je Arbeitstag. Eingeben lässt sich das nicht mehr, es kommt nur aus einer alten Sicherung oder dem Sync (dort bewusst
    lesbar); ein beendeter Abschnitt zählt nicht mehr. Der Knopf führt zu Einstellungen › Arbeitszeit."""
    w = konfig.fuer(heute)
    try:
        konfig.tagessoll_pruefen(w["wochenstunden"], w["arbeitstage"])
    except konfig.KonfigFehler:
        return [_eintrag("tagessoll", "gelb", TAGESSOLL_BESTAND, "Ändern", ARBEITSZEIT_ZIEL)]
    offen = [a for a in konfig.abschnitte_ueber_tagessoll(db.abschnitte()) if a.bis >= heute]
    if offen:
        return [_eintrag("tagessoll", "gelb", TAGESSOLL_ABSCHNITT.format(von=bericht.de(offen[0].von), bis=bericht.de(offen[0].bis)), "Ändern", ARBEITSZEIT_ZIEL)]
    return []


def _stempel_mitternacht(db, heute: date) -> list:
    """stempel-mitternacht (info, einmal nach dem Update; „Nicht mehr zeigen“ blendet ihn aus): Die Stempeluhr endet seit der Regel stempel_mitternacht
    (Entscheidung des Entwicklers vom 24.11.2026, ab Werk aus) spätestens um 23:59. Nur, solange die Regel aus ist und schon eine Uhr über
    Mitternacht lief (Gehen nach 24:00): Nur dann ändert sich für die Person etwas, neue Nutzer sehen ihn nicht."""
    if konfig.fuer(heute).get(konfig.MITTERNACHT_REGEL) or not any(t.gehen > regeln.TAG_MIN for t in db.tage_alle()):
        return []
    return [_eintrag("stempel-mitternacht", "info", STEMPEL_MITTERNACHT, "Einstellen", ARBEITSZEIT_ZIEL)]


def planungsjahre(heute) -> list:
    """Jahre, die Brückentage, Einstellungen und Zu tun am Tag heute (date oder datetime) zum Planen anbieten: [J], ab PLAN_VORLAUF_MONAT [J, J + 1].
    Gleich in der Oberfläche (grundlage.js planungsjahre)."""
    j = heute.year
    return [j, j + 1] if heute.month >= PLAN_VORLAUF_MONAT else [j]


def _urlaub_planen(heute: date) -> list:
    """urlaub-planen-<J+1> (info, „Nicht mehr zeigen“ hakt ab; die Kennung trägt das Jahr, damit es im nächsten Dezember wiederkommt):
    im URLAUB_PLANEN_MONAT die Erinnerung, den Urlaub des Folgejahres zu planen; das Ziel öffnet die Urlaub-Seite in diesem Jahr bei der Planung."""
    if heute.month != URLAUB_PLANEN_MONAT:
        return []
    folgejahr = planungsjahre(heute)[-1]
    return [_eintrag(f"urlaub-planen-{folgejahr}", "info", URLAUB_PLANEN.format(jahr=folgejahr), "Zur Planung", f"#/urlaub/{folgejahr}/planung")]


# ---- Monatsnachweis (Usability 09.12.2026, U2): Erinnerung an den Nachweis des Vormonats
MONATSNACHWEIS_TEXT = "Monatsnachweis für {monat} {jahr} erstellen"
MONATSNACHWEIS_KNOPF = "Zum Nachweis"
MONATSNACHWEIS_ZIEL = "#/monatsnachweis/{jahr}/{monat}"
MONATSNACHWEIS_KOPF = ("name", "arbeitgeber")    # einer davon gesetzt: Die Person gibt den Nachweis ab, sonst stört die Erinnerung nur


def _monatsnachweis(db, heute: date) -> list:
    """monatsnachweis-<J>-<MM> (info; die Kennung trägt den Vormonat, damit „Nicht mehr zeigen“ nur ihn abhakt): ab dem ersten Soll-Tag des Monats
    bis zu seinem Ende die Erinnerung an den Nachweis des Vormonats. Nur mit Name oder Arbeitgeber im Kopf des Nachweises und mit Einträgen im Vormonat."""
    kopf = db.nachweis_kopf()
    vormonat = heute.replace(day=1) - timedelta(days=1)
    if not any(kopf[f] for f in MONATSNACHWEIS_KOPF) or not _soll_tag_im_monat_bis(db, heute):
        return []
    if not any(t.datum.month == vormonat.month for t in db.tage(vormonat.year)):
        return []
    return [_eintrag(f"monatsnachweis-{vormonat:%Y-%m}", "info", MONATSNACHWEIS_TEXT.format(monat=bericht.MONATE[vormonat.month - 1], jahr=vormonat.year),
                     MONATSNACHWEIS_KNOPF, MONATSNACHWEIS_ZIEL.format(jahr=vormonat.year, monat=vormonat.month))]


def _soll_tag_im_monat_bis(db, heute: date) -> bool:
    """True, wenn im Monat von heute bis einschließlich heute schon ein Soll-Tag lag (Regeln, Feiertage, eigene freie Tage, Abschnitte)."""
    eigene, abschnitte = set(db.jahr_einstellung(heute.year)["eigene_frei"]), db.abschnitte()
    return any(regeln.ist_soll_tag(heute.replace(day=n), eigene, abschnitte) for n in range(1, heute.day + 1))


# ---- Startwerte nach der Einrichtung (Usability 09.12.2026, U5): wer mitten im Jahr „ab heute“ beginnt, braucht sie für Quote, Urlaub und Gleitzeit
STARTWERTE_TEXT = "Hast du dieses Jahr schon Zeiten außerhalb der App? Dann trag sie als Startwerte ein."
STARTWERTE_KNOPF = "Startwerte eintragen"
STARTWERTE_ZIEL = "#/einstellungen/person"


def startwerte_offen(db, heute: date):
    """Tag der Einrichtung „ab heute“ (Db.einrichtung_ab), solange dafür Startwerte fehlen: im selben Jahr, nach dem 1.1., noch keine gespeichert.
    Sonst None. Erinnerung in „Zu tun“ und Vorschlag für „Erfassung gültig ab“ (GET /api/startwerte) folgen derselben Regel."""
    ab = db.einrichtung_ab()
    if ab is None or ab.year != heute.year or ab == date(ab.year, 1, 1) or db.startwerte_lesen() is not None:
        return None
    return ab


def _startwerte(db, heute: date) -> list:
    """startwerte-<J> (info, eine Kennung je Jahr, also nach „Nicht mehr zeigen“ nie wieder): solange startwerte_offen einen Tag liefert."""
    ab = startwerte_offen(db, heute)
    if ab is None:
        return []
    return [_eintrag(f"startwerte-{ab.year}", "info", STARTWERTE_TEXT, STARTWERTE_KNOPF, STARTWERTE_ZIEL)]

def _tag(heute) -> date:
    """Nur das Datum, auch wenn ein Zeitpunkt übergeben wurde."""
    return heute.date() if isinstance(heute, datetime) else heute


def _sicherung_eintrag(kennung: str, alter: int, text: str, heute: date) -> list:
    """Eintrag zur Sicherung: gelb ab der Gelb-Grenze, rot ab der Rot-Grenze; darunter nichts. alter: Tage seit der letzten Sicherung bzw. dem ersten Eintrag."""
    werte = konfig.fuer(heute)
    if alter < konfig.sicherung_tage(werte):
        return []
    stufe = "rot" if alter >= konfig.sicherung_rot_tage(werte) else "gelb"
    return [_eintrag(kennung, stufe, text, "Jetzt sichern", "#/sicherung")]


def _sicherung(db, heute: date, stand: dict) -> list:
    """sicherung-nie (erster Eintrag mindestens Gelb-Grenze Tage alt, nie gesichert) oder sicherung-alt (letzte Sicherung zu alt), gelb, ab der Rot-Grenze rot.
    Nichts ohne Angabe im Stand und mit eingerichtetem Synchronisieren (dann warnen abgleich-fehler und abgleich-alt)."""
    if "letzte_sicherung" not in stand or _sync_eingerichtet(stand):
        return []
    letzte = stand["letzte_sicherung"]
    if not letzte:
        alle = db.tage_alle()
        if not alle:
            return []
        return _sicherung_eintrag("sicherung-nie", (heute - alle[0].datum).days, "Deine Daten sind noch nie gesichert.", heute)
    d = _datum(letzte)
    if d is None:
        return []
    alter = (heute - d).days
    return _sicherung_eintrag("sicherung-alt", alter, f"Letzte Sicherung am {bericht.de(d)}, vor {_tagen(alter)}.", heute)


def _nachtsicherung(stand: dict) -> list:
    """sicherung-nacht, rot und sofort (nicht erst nach der Frist): Die letzte Nachtsicherung ist gescheitert. stand["nachtsicherung_fehler"]:
    Zeitpunkt (ISO) des Versuchs; fehlt er oder ist er unlesbar, nichts. Auch mit Synchronisieren: die Sicherung im Datenordner fehlt trotzdem."""
    d = _datum(stand.get("nachtsicherung_fehler") or "")
    return [_eintrag("sicherung-nacht", "rot", TEXT_NACHT_FEHLER.format(datum=bericht.de(d)), "Zur Sicherung", "#/sicherung")] if d else []


def _probe(stand: dict) -> list:
    """sicherung-probe, rot und sofort: Die Wiederherstell-Probe der letzten Sicherung ist gescheitert (server._probe_versuchen). stand["probe_fehler"]:
    Zeitpunkt (ISO) der Probe; fehlt er oder ist er unlesbar, nichts."""
    d = _datum(stand.get("probe_fehler") or "")
    return [_eintrag("sicherung-probe", "rot", TEXT_PROBE_FEHLER.format(datum=bericht.de(d)), "Zur Sicherung", "#/sicherung")] if d else []


def _geraet_kaputt(heute: date, stand: dict) -> list:
    """geraet-kaputt, rot: Die Gerätedatei war unlesbar und wurde neu angelegt (sicherung.geraet_lesen); Passwort, Token und Anmeldungen fehlen seitdem.
    stand["geraet_kaputt"]: Zeitpunkt (ISO); fehlt er, ist er unlesbar oder älter als GERAET_KAPUTT_TAGE, nichts. Unabhängig von Modulen: Die Datei gilt für alles."""
    d = _datum(stand.get("geraet_kaputt") or "")
    if not d or (heute - d).days > GERAET_KAPUTT_TAGE:
        return []
    return [_eintrag("geraet-kaputt", "rot", GERAET_KAPUTT_TEXT.format(datum=bericht.de(d)), "Zum Synchronisieren", "#/sync")]


def _sync_eingerichtet(stand: dict) -> bool:
    """Ist ein Synchronisieren eingerichtet (Ordner, Server oder GitHub)? Die eigene Ablage (Art „lokal“, in der Web-App der Speicher der Seite „browser“)
    gibt es immer; sie zählt erst, wenn die Person das Synchronisieren begonnen hat (schon synchronisiert, außer in der Web-App auch Passwort gesetzt), sonst mahnte die Karte
    jeden ohne Synchronisieren und die Web-App hielte sich nie für frisch (keine Einrichtung, keine Demo, keine Mahnung zur Sicherung)."""
    ziel = stand.get("ziel") or {}
    art = ziel.get("art")
    begonnen = art not in EIGENE_ABLAGE or stand.get("letzter") or (art != WEB_SPEICHER and stand.get("passwort"))
    return bool((ziel.get("eingerichtet") and begonnen) or stand.get("server") or stand.get("github"))   # server: eingetragene Adresse (Desktop, Android)


def _sync(heute: date, stand: dict) -> list:
    """Netz nicht bestätigt (Freigabe zu), Passwort fehlt, Anmeldung am Server nötig, letztes Synchronisieren fehlgeschlagen, offene Konflikte, lange kein
    Synchronisieren. Das Netz auch ohne eingerichteten Sync: Die Freigabe der Oberfläche (8794) braucht keinen."""
    r = [_eintrag("netz-bestaetigen", "gelb", NETZ_FRAGE_TEXT, "Bestätigen", "#/sync")] if stand.get("netz_frage") else []
    if not _sync_eingerichtet(stand):
        return r
    if stand.get("passwort") is False:
        r.append(_eintrag("abgleich-passwort", "rot", "Zum Synchronisieren fehlt das Passwort.", "Passwort eingeben", "#/sync"))
    grund = (stand.get("server_anmeldung") or {}).get("fehler")
    if grund:
        r.append(_eintrag("abgleich-anmeldung", "rot", sicherung.ANMELDE_TEXTE.get(grund, ANMELDUNG_UNBEKANNT), "Anmelden", "#/sync"))
    letzter = stand.get("letzter") or {}
    fehler = sync_fehler_text(stand, letzter)
    if fehler:
        r.append(_eintrag("abgleich-fehler", "rot", fehler, "Ansehen", "#/sync"))     # der Fehlertext steht auf der Seite Synchronisieren
    n = len(stand.get("konflikte") or [])
    if n:
        r.append(_eintrag("abgleich-konflikte", "rot", f"{'Ein Konflikt' if n == 1 else f'{n} Konflikte'} nach dem Synchronisieren.", "Entscheiden", "#/sync"))
    zuletzt = _datum(letzter.get("zeit")) if letzter.get("ok") else None
    if zuletzt and (heute - zuletzt).days >= SYNC_ALT_TAGE:
        r.append(_eintrag("abgleich-alt", "gelb", f"Seit {_tagen((heute - zuletzt).days)} nicht synchronisiert (zuletzt am {bericht.de(zuletzt)}).", "Synchronisieren", "#/sync"))
    return r + _geraet_hinkt(heute, stand.get("andere_geraete") or [])


def _geraet_hinkt(heute: date, geraete: list) -> list:
    """Stand der Geräte (16.12.2026): Andere Geräte, die eine Änderung dieses Geräts seit mehr als SYNC_ALT_TAGE nicht haben (sync.geraete_stand,
    Feld hinkt_seit), als ein gelber Eintrag mit dem frühesten Datum. Abgemeldete zählen nicht; Werte von außen, Unlesbares meldet nichts."""
    seit = [d for g in geraete if isinstance(g, dict) and not g.get("abgemeldet") and (d := _datum(g.get("hinkt_seit"))) and (heute - d).days > SYNC_ALT_TAGE]
    if not seit:
        return []
    wer = "Ein anderes Gerät hinkt" if len(seit) == 1 else f"{len(seit)} andere Geräte hinken"
    return [_eintrag("abgleich-geraet-alt", "gelb", GERAET_HINKT.format(wer=wer, datum=bericht.de(min(seit))), "Ansehen", "#/sync")]


def sync_fehler_text(stand: dict, letzter: dict) -> str:
    """Text der Warnung abgleich-fehler, leer ohne Fehler. Mit Ergebnis je Ziel (fehler_ziele) nennt sie jedes Ziel, dessen letzter Sync fehlschlug, und
    bleibt bis zu dessen Erfolg; ohne (geraet.json einer älteren Fassung) gilt wie bisher der letzte Sync überhaupt."""
    ziele = stand.get("fehler_ziele")
    if ziele is None:
        return SYNC_FEHLER if letzter and not letzter.get("ok") else ""
    namen = list(dict.fromkeys(ZIEL_NAMEN.get(z.get("ziel"), ZIEL_ORDNER) for z in ziele if isinstance(z, dict)))
    return SYNC_FEHLER_ZIEL.format(ziele=" und ".join(namen)) if namen else ""


def fehlende_tage(db, heute: date) -> list:
    """Arbeitstage (Regeln, Feiertage, eigene freie Tage, Abschnitte) seit dem ersten Eintrag und nicht vor „Erfassung gültig ab“ (R6),
    höchstens LUECKE_TAGE zurück, bis gestern, an denen nichts eingetragen ist. Urlaub, Krank und jede andere Art zählen als eingetragen, eine Anmerkung allein nicht.
    Läuft die Stempeluhr seit einem früheren Tag, nur bis zum Tag vor ihrem Beginn (_letzter_ohne_uhr)."""
    alle = db.tage_alle()
    if not alle:
        return []
    eingetragen = {t.datum for t in alle if t.ho or t.dst or t.art or t.befreit}
    abschnitte, eigene = db.abschnitte(), {}
    sw = db.startwerte_lesen()
    von = max(alle[0].datum, heute - timedelta(days=LUECKE_TAGE), sw.ab if sw else date.min)
    r = []
    for d in regeln.tage_im_zeitraum(von, _letzter_ohne_uhr(db, heute)):
        if d.year not in eigene:
            eigene[d.year] = set(db.jahr_einstellung(d.year)["eigene_frei"])
        if d not in eingetragen and regeln.ist_soll_tag(d, eigene[d.year], abschnitte):
            r.append(d)
    return r


def _letzter_ohne_uhr(db, heute: date) -> date:
    """Gestern oder, wenn die Stempeluhr schon vorher begann, der Tag vor ihrem Beginn: Ab dann steht die Zeit in der Uhr, Nachtragen lehnt
    das Speichern ab (stempel.neben_der_uhr). Ohne Modul Stempeluhr immer gestern, sonst nennte kein Hinweis diese Tage."""
    s = db.stempel_lesen() if "stempel" not in konfig.fuer(heute)["module_aus"] else None
    return min(heute, s["start"].date() if s else heute) - timedelta(days=1)


def _luecken(db, heute: date, vergessen=None) -> list:
    """tage-fehlen: Arbeitstage ohne Eintrag, ohne den Tag, den stempel-vergessen schon meldet; der Knopf öffnet den ersten.
    Bei mehreren Tagen dazu „fehlend“ (ISO-Daten, ältester zuerst), damit die Karte je Tag einen Sprung zum Nachtragen zeigt."""
    fehlen = [d for d in fehlende_tage(db, heute) if d != vergessen]
    if not fehlen:
        return []
    n, erster = len(fehlen), fehlen[0]
    text = f"{n} {'Arbeitstag' if n == 1 else 'Arbeitstage'} ohne Eintrag (seit {erster:%d.%m.})"
    e = _eintrag("tage-fehlen", "gelb", text, "Nachtragen", ZIEL_TAG.format(erster.isoformat()))
    if n > 1:
        e["fehlend"] = [d.isoformat() for d in fehlen]
    return [e]


def _laufende_uhr(db, heute) -> list:
    """laufende-uhr (rot): Ein Tag schneidet die laufende Stempeluhr bis jetzt (stempel.tage_an_der_uhr; nach Synchronisieren).
    heute mit Uhrzeit gilt als jetzt, sonst die Uhr der Datenbank."""
    jetzt = heute if isinstance(heute, datetime) else db.uhr()
    return [_eintrag(LAUFENDE_UHR_ID, "rot", LAUFENDE_UHR_TEXT.format(datum=bericht.de(d)), "Tag ändern", ZIEL_TAG.format(d.isoformat()))
            for d, _ in stempel.tage_an_der_uhr(db, jetzt)]


def _uhr_verworfen(db) -> list:
    """uhr-verworfen (rot): Eine Uhr musste beim Synchronisieren weichen (eintraege_pruefen.uhr_verworfen); bleibt, bis ihre Zeit ab dem Beginn
    nachgetragen oder der Fund unter „Daten prüfen“ ignoriert ist (der Merker wandert mit)."""
    ignoriert = db.befunde_ignoriert()
    return [_eintrag(f["id"], "rot", f["text"], "Tag ändern", f["ziel"]) for f in eintraege_pruefen.uhr_verworfen(db) if f["schluessel"] not in ignoriert]


def _wanduhr_der_uhr(db, heute):
    """heute in der Wanduhr der laufenden Uhr (Reise: andere Zone als der Rechenkern), damit Beginn und heute dieselbe Uhrzeit meinen; ein reines Datum bleibt."""
    return stempel.jetzt_der_uhr(db, heute) if isinstance(heute, datetime) else heute


def _stempel(db, heute) -> list:
    """stempel-offen: Die Stempeluhr läuft seit einem Tag vor heute oder (mit Uhrzeit) länger als die Dauer „Gehen vergessen nach“ (gehen_hinweis_min,
    ab Werk 09:55, wie die Frage der Oberfläche; nach „Später“ steht der Hinweis so sofort hier). Wer über Mitternacht arbeitet, sieht ihn ab 00:00."""
    s = db.stempel_lesen()
    if not s:
        return []
    start = s["start"].replace(tzinfo=None)                 # Wanduhr wie heute; die Route speichert den Beginn mit Versatz
    offen = start.date() < _tag(heute) or (isinstance(heute, datetime) and heute - start > timedelta(minutes=konfig.fuer(_tag(heute))[konfig.GEHEN_HINWEIS_MIN]))
    if not offen:
        return []
    return [_eintrag("stempel-offen", "rot", f"Die Stempeluhr läuft seit {start:%d.%m.}, {start:%H:%M} Uhr: Gehen nachtragen.", "Gehen nachtragen",
                     "#/start/stempel")]


def _uhr_kuenftig(db, heute: date) -> list:
    """stempel-kuenftig (rot): Die Stempeluhr beginnt an einem Tag nach heute (Synchronisieren von einem Gerät mit falschem Datum). Sie steht dann auf 0
    und lässt sich nicht ausbuchen; der Knopf öffnet ihr Blatt mit „Beginn korrigieren“."""
    s = db.stempel_lesen()
    if not s or s["start"].date() <= heute:
        return []
    return [_eintrag("stempel-kuenftig", "rot", f"Die Stempeluhr beginnt erst am {s['start']:%d.%m.}, {s['start']:%H:%M} Uhr: Beginn korrigieren.",
                     "Beginn korrigieren", "#/start/stempel")]


def vergessener_tag(db, heute: date):
    """Der letzte Soll-Tag vor heute, wenn dort nichts eingetragen ist (fehlende_tage: ab erstem Eintrag und „Erfassung gültig ab“) und keine
    Stempeluhr läuft, die an oder vor ihm begann (auch das prüft fehlende_tage); sonst None."""
    fehlen = fehlende_tage(db, heute)
    return fehlen[-1] if fehlen and _soll_tag_davor(db, heute) == fehlen[-1] else None


def _soll_tag_davor(db, heute: date):
    """Der letzte Soll-Tag vor heute (Regeln, Feiertage, eigene freie Tage, Abschnitte), höchstens LUECKE_TAGE zurück; sonst None."""
    abschnitte = db.abschnitte()
    for n in range(1, LUECKE_TAGE + 1):
        d = heute - timedelta(days=n)
        if regeln.ist_soll_tag(d, set(db.jahr_einstellung(d.year)["eigene_frei"]), abschnitte):
            return d
    return None


def _vergessen(tag, heute: date) -> list:
    """stempel-vergessen: Am Tag „tag“ (vergessener_tag) ist nichts eingetragen; gestern mit kurzem Wochentag, sonst mit vollem."""
    if tag is None:
        return []
    if tag == heute - timedelta(days=1):
        wann = f"Gestern ({regeln.WT[tag.weekday()]}, {tag:%d.%m.})"
    else:
        wann = f"Am {WOCHENTAGE[tag.weekday()]}, {tag:%d.%m.}"
    return [_eintrag("stempel-vergessen", "gelb", f"{wann} ist nichts eingetragen. Stempeluhr vergessen?", "Nachtragen", ZIEL_TAG.format(tag.isoformat()))]


def _attest(db, heute: date) -> list:
    """attest-fehlt: dieselbe Zahl wie auf der Seite Krank (bericht.krank), für dieses Jahr und das Vorjahr zusammen.
    Das Vorjahr zählt mit, weil eine Dezember-Phase über den Jahreswechsel laufen kann; jedes Jahr zählt nur seine eigenen Einträge
    und nur in laufenden Phasen, daher nichts doppelt."""
    n = sum(bericht.krank(db, j, heute)["attest_fehlt"] for j in (heute.year - 1, heute.year))
    if not n:
        return []
    return [_eintrag("attest-fehlt", "rot", f"{_tage(n)} krank ohne Attest, länger als 3 Tage: Attest fehlt.", "Attest eintragen", "#/krank")]


def _verfall(db, heute: date) -> list:
    """urlaub-verfaellt-<Herkunftsjahr>: angesparter Urlaub mit Rest, der in höchstens VERFALL_TAGE Tagen verfällt (ältestes Konto zuerst),
    gelb, ab FRIST_ROT_TAGE rot. Das Jahr in der Kennung sorgt dafür, dass „Nicht mehr zeigen“ nicht auch das Konto des nächsten Jahres abhakt."""
    r = []
    for herkunft, rest in sorted(ur.angespart_verfuegbar(bericht.konten(db, heute.year, heute), heute.year, bericht.angespart_genommen(db)).items()):
        bis = ur.verfaellt_am(herkunft)
        noch = (bis - heute).days
        if noch <= VERFALL_TAGE:
            text = VERFALL_TEXT.format(rest=_tage(rest), herkunft=herkunft, verb="verfällt" if rest == 1 else "verfallen", bis=bericht.de(bis),
                                       wann=f"in {_tagen(noch)}" if noch else "heute")
            r.append(_eintrag(f"urlaub-verfaellt-{herkunft}", "rot" if noch <= FRIST_ROT_TAGE else "gelb", text, "Urlaub planen", "#/urlaub/planung"))
    return r[:1]


def _danach(fr: dict) -> str:
    """Satz, was nach der Frist mit dem offenen Resturlaub geschieht (ansparen, verfallen oder voraussichtlich verfallen)."""
    if not fr["sicher"]:
        return DANACH_VORAUSSICHTLICH
    if not fr["angespart"]:
        return DANACH_VERFALL
    return DANACH_ANSPAREN.format(angespart=_zahl(fr["angespart"]), verfallen=_zahl(fr["verfallen"])) if fr["verfallen"] else DANACH_ALLES_ANGESPART


def _nach_frist(fr: dict, vorjahr: int) -> str:
    """Satz nach der Frist: wie viel angespart wurde und wie viel verfallen ist (bei Angestellten voraussichtlich)."""
    angespart, verfallen = _tage(fr["angespart"]), _tage(fr["verfallen"])
    if not fr["sicher"]:
        return NACH_VORAUSSICHTLICH.format(verfallen=verfallen, vorjahr=vorjahr)
    if not fr["angespart"]:
        return NACH_VERFALLEN.format(verfallen=verfallen, vorjahr=vorjahr)
    if not fr["verfallen"]:
        return NACH_ALLES_ANGESPART.format(angespart=angespart, vorjahr=vorjahr)
    return NACH_ANGESPART.format(angespart=angespart, verfallen=_zahl(fr["verfallen"]), vorjahr=vorjahr)


def _resturlaub(db, heute: date) -> list:
    """resturlaub-frist-<Vorjahr>: offener Resturlaub des Vorjahres in höchstens FRIST_WARNEN_TAGE Tagen vor der Frist (bericht.frist_stand), gelb,
    ab FRIST_ROT_TAGE rot. resturlaub-<Vorjahr>: nach der Frist einmal, was angespart wurde und was verfallen ist
    (info, „Nicht mehr zeigen“ hakt ab; beide Kennungen tragen das Jahr, damit das Abhaken nicht für das nächste Jahr gilt).
    Eine eigene Frist kann am Jahresrand liegen: im Dezember zählt auch die Frist des nächsten Jahres (etwa 15.01.), im Januar und Februar
    die des Vorjahres (etwa 31.12.)."""
    jahre = [heute.year]
    if (heute - date(heute.year - 1, 12, 31)).days <= NACH_FRIST_TAGE:
        jahre.insert(0, heute.year - 1)
    if (date(heute.year + 1, 1, 1) - heute).days <= FRIST_WARNEN_TAGE:
        jahre.append(heute.year + 1)
    return [e for j in jahre for e in _resturlaub_jahr(db, heute, j)]


def _resturlaub_jahr(db, heute: date, j: int) -> list:
    """Eintrag zur Frist des Übertrags ins Jahr j (Rest des Jahres j − 1) am Tag heute: Warnung davor, Hinweis danach bis Jahresende,
    mindestens NACH_FRIST_TAGE lang (sonst sähe man ihn bei Frist 31.12. nie); sonst keiner."""
    fr = bericht.frist_stand(db, j)
    if not fr["frist"] or not fr["offen"]:
        return []
    vorjahr, noch = j - 1, (fr["frist"] - heute).days
    if noch < 0:
        if heute > max(date(j, 12, 31), fr["frist"] + timedelta(days=NACH_FRIST_TAGE)):
            return []
        return [_eintrag(f"resturlaub-{vorjahr}", "info", _nach_frist(fr, vorjahr), "Ansehen", "#/urlaub")]
    if noch > FRIST_WARNEN_TAGE:
        return []
    stufe = "rot" if noch <= FRIST_ROT_TAGE else "gelb"
    text = FRIST_TEXT.format(vorjahr=vorjahr, offen=_tage(fr["offen"]), frist=f"{fr['frist']:%d.%m.}", danach=_danach(fr))
    return [_eintrag(f"resturlaub-frist-{vorjahr}", stufe, text, "Urlaub planen", "#/urlaub/planung")]


def _quote(db, heute: date, horest_an: bool) -> list:
    """quote-grenze: nur im Homeoffice-Modus mit Grenze. Rot, wenn die Quote des Jahres (mit Startwerten) auch mit Büro in der ganzen Restzeit
    über der Grenze bliebe (bericht.jahr_nicht_zu_halten, wie die Quote-Ampel); gelb, wenn die Jahres-Prognose darüber liegt, außer sie
    hätte noch kein Tempo (ende_offen der Prognose, wie die Anzeige). Eine Quote über
    der Grenze, die noch zu halten ist (etwa nach dem ersten HO-Tag), ist so nur gelb."""
    regel = konfig.fuer(heute)
    if regel["ho_modus"] != "grenze":
        return []
    ziel = "#/horest" if horest_an else "#/jahr"
    j = heute.year
    if bericht.jahr_nicht_zu_halten(db, heute):
        return [_eintrag("quote-grenze", "rot", f"Homeoffice {j} über {regel['ho_grenze']} %.", "Ansehen", ziel)]
    p = bericht.prognose(db, j, heute=heute)
    if p and p["status"] == "ueber" and not p["ende_offen"]:
        return [_eintrag("quote-grenze", "gelb", f"Prognose {j} über {regel['ho_grenze']} % Homeoffice ({p['quote_ende']}).", "Ansehen", ziel)]
    return []


def _quote_monat(db, heute: date) -> list:
    """quote-monat: Die Prognose des laufenden Monats liegt über der Grenze und das Jahr ist nicht sicher (die Quote gilt fürs Jahr, funktionen.md 2a).
    Gelb mit den nötigen Büro-Tagen; rot, wenn auch nur noch Büro nicht reicht (die nötige Zeit ist auf die geplante begrenzt, deshalb zählt
    buero_reicht_nicht). Bei genau der Grenze kein Hinweis: Status „ueber“ gilt erst darüber. Ohne Tempo (ende_offen: kein gearbeiteter Tag im Jahr,
    keine Zahl von Hand) kein Hinweis, denn ohne Ist wären immer 20 % der geplanten Zeit Büro „nötig“."""
    regel = konfig.fuer(heute)
    if regel["ho_modus"] != "grenze":
        return []
    pm = bericht.prognose(db, heute.year, heute.month, heute)
    if not pm or pm["ende_offen"] or pm["status"] != "ueber" or pm["noetig_tage"] <= 0:
        return []
    pj = bericht.prognose(db, heute.year, heute=heute)
    if pj and pj["status"] == "sicher":
        return []
    monat, n, grenze = bericht.MONATE[heute.month - 1], pm["noetig_tage"], regel["ho_grenze"]
    if pm["buero_reicht_nicht"] or n > pm["rest_tage"]:
        return [_eintrag("quote-monat", "rot", f"Homeoffice im {monat} bleibt über {grenze} %, auch wenn du nur noch im Büro arbeitest.", "Ansehen", "#/horest")]
    text = f"Homeoffice im {monat} droht über {grenze} % zu kommen: noch {n} Büro-{'Tag' if n == 1 else 'Tage'} in diesem Monat nötig."
    return [_eintrag("quote-monat", "gelb", text, "Ansehen", "#/horest")]


KAPPUNG_VORLAUF_TAGE = 28                        # „Zu tun“ warnt ab 4 Wochen vor dem Stichtag (gelb), ab 7 Tagen rot
KAPPUNG_ROT_TAGE = 7
KAPPUNG_WARNUNG = "Gleitzeit {stand}, am {datum:%d.%m.} verfallen {verfallen}"
KAPPUNG_KNOPF = "Übernahme eintragen"
KAPPUNG_ZIEL = "#/einstellungen/arbeitszeit/{}"           # mit dem Jahr des Stichtags: die Übernahme gilt je Jahr


def _kappung(db, heute: date) -> list:
    """gleitzeit-kappung: am nächsten Stichtag mit Kappung (woche.kappungstage) in höchstens KAPPUNG_VORLAUF_TAGE Tagen liegt das Plus über
    Grenze plus genehmigter Übernahme. Stand: Konto heute, am Stichtag selbst vor der Kappung. Gelb, ab KAPPUNG_ROT_TAGE Tagen rot."""
    tage = wo.kappungstage(heute, heute + timedelta(days=KAPPUNG_VORLAUF_TAGE))
    if not tage:
        return []
    stichtag = tage[0]
    stand = wo.konto(db, heute) + sum(k["verfallen_min"] for k in wo.kappungen(db, heute) if k["datum"] == heute)
    grenze = konfig.fuer(stichtag)["kappung_grenze_min"] + db.kappung_uebernahme(stichtag.year)
    if stand <= grenze:
        return []
    zf = konfig.fuer(heute)["zeitformat"]
    stufe = "rot" if (stichtag - heute).days <= KAPPUNG_ROT_TAGE else "gelb"
    text = KAPPUNG_WARNUNG.format(stand=fmt_dauer(stand, zf), datum=stichtag, verfallen=fmt_dauer(stand - grenze, zf))
    return [_eintrag("gleitzeit-kappung", stufe, text, KAPPUNG_KNOPF, KAPPUNG_ZIEL.format(stichtag.year))]


def _saldo(db, heute: date) -> list:
    """saldo-grenze: Gleitzeit-Konto (Stand heute, wie die Übersicht) über zutun_saldo_grenze Stunden im Plus oder über zutun_saldo_minus
    Stunden im Minus. Grenze 0 heißt kein Hinweis in dieser Richtung (Entscheidung vom 23.11.2026)."""
    k, regel = wo.konto(db, heute), konfig.fuer(heute)
    plus, minus = wo.saldo_grenzen(regel)
    grenze = plus if k > 0 else minus
    if not grenze or abs(k) <= grenze:
        return []
    zf = regel["zeitformat"]
    return [_eintrag("saldo-grenze", "gelb", f"Gleitzeit-Konto {wo.fmt_saldo(k, zf)} Stunden, mehr als {fmt_dauer(grenze, zf)} Stunden {'im Plus' if k > 0 else 'im Minus'}.",
                     "Woche ansehen", "#/woche")]


def _admin(admin) -> list:
    """Hinweise für die Verwaltung (nur, wenn der Server sie übergibt): Konten ohne Passwort, gelöschte Personen."""
    if not isinstance(admin, dict):
        return []
    r = []
    n = admin.get("passwort_offen") or 0
    if n:
        r.append(_eintrag("admin-passwort-offen", "info", f"{n} {'Konto wartet' if n == 1 else 'Konten warten'} auf ein Passwort.", "Verwalten", "#/einstellungen/geraete"))
    n = admin.get("papierkorb") or 0
    if n:
        r.append(_eintrag("admin-papierkorb", "info", f"{n} {'gelöschte Person liegt' if n == 1 else 'gelöschte Personen liegen'} unter „Gelöschte Personen“.", "Verwalten", "#/einstellungen/geraete"))
    return r


def _neuere_version(wert):
    """Der Wert, wenn er eine gültige Versionsnummer (JJJJMMTT.HHMM) über der eigenen ist, sonst None. Prüft selbst, weil die Nummer
    eines anderen Geräts aus einer fremden Datei kommt."""
    return wert if isinstance(wert, str) and update.VERSION_FORM.fullmatch(wert) and wert > urheber.VERSION else None


def _update(stand: dict) -> list:
    """update-da (GitHub meldet eine neuere Version, stand["update_neueste"]) und update-anderes-geraet (ein Gerät im Sync nutzt eine neuere,
    stand["sync_app_neueste"]). In der Windows- und der Android-App „Jetzt aktualisieren“ mit der Datei der Fassung und kurzem Hinweis zur
    Installation (_update_knopf), ebenso update-da auf dem Server (Docker), den nur Admins bekommen; sonst die Release-Seite bzw. die Hilfe. "version": die neue Nummer (geprüft), daraus verlinkt die Oberfläche
    „Was ist neu?“ im Wiki. "auto": „Updates automatisch installieren“ (ab Werk an); nur dann zeigt die Android-App die Zeile zur Erlaubnis."""
    r = []
    auto = stand.get("update_auto") is not False
    neu = _neuere_version(stand.get("update_neueste"))
    if neu:
        knopf, ziel, hinweis = _update_knopf(stand, ("Zum Download", update.RELEASE_SEITE))
        r.append({**_eintrag("update-da", "info", f"Version {neu} ist erschienen. Du hast {urheber.version_text(urheber.VERSION)}.{hinweis}", knopf, ziel), "version": neu, "auto": auto})
    neu = _neuere_version(stand.get("sync_app_neueste"))
    if neu:
        sonst = ("Aktualisieren", update.RELEASE_SEITE if stand.get("plattform") in UPDATE_PLATTFORMEN else "#/hilfe")
        knopf, ziel, hinweis = _update_knopf(stand, sonst) if stand.get("plattform") in UPDATE_PLATTFORMEN else (*sonst, "")
        r.append({**_eintrag("update-anderes-geraet", "info", f"Ein anderes Gerät nutzt schon Version {neu}. Bitte auch hier aktualisieren.{hinweis}", knopf, ziel),
                  "version": neu, "auto": auto})
    return r


def _update_knopf(stand: dict, sonst: tuple) -> tuple:
    """(Knopf, Ziel, Hinweis) eines Update-Eintrags: in der Windows- und der Android-App und auf dem Server „Jetzt aktualisieren“ mit update.DOWNLOAD der Fassung und
    update.HINWEIS (mit führendem Leerzeichen). Am Handy über den Fern-Anschluss passt die Datei des Rechners nicht: dort wie sonst (Knopf, Ziel) ohne Hinweis."""
    plattform = stand.get("plattform")
    if plattform in update.DOWNLOAD and not stand.get("fern"):
        return JETZT_AKTUALISIEREN, update.DOWNLOAD[plattform], " " + update.HINWEIS[plattform]
    return (*sonst, "")


def _schritt(id_: str, text: str, erledigt, knopf: str, ziel: str) -> dict:
    """Ein Schritt der Jahreswechsel-Karte in der festen Form."""
    return {"id": id_, "text": text, "erledigt": bool(erledigt), "knopf": knopf, "ziel": ziel}


def jahreswechsel(db, heute: date, stand: dict):
    """Karte „Jahreswechsel“ (funktionen.md 4, GET /api/jahreswechsel): vom 1. bis 31. Januar, wenn das Vorjahr Einträge hat, die Karte nicht
    ausgeblendet ist und mindestens ein Schritt offen ist; sonst None. Schritte je eingeschaltetem Modul: gleitzeit, steuer, sicherung
    (Resturlaub: Frist statt Ansparen von Hand, bericht._frist).
    stand: wie bei eintraege (eine Sicherung ab dem 1. Januar erledigt den Schritt Sicherung).
    Rückgabe {jahr: Vorjahr, schritte: [{id, text, erledigt, knopf, ziel}]}."""
    vorjahr = heute.year - 1
    merker = db.jahreswechsel_erledigt(vorjahr)
    if heute.month != JAHRESWECHSEL_MONAT or AUS_SCHRITT in merker or not db.tage(vorjahr):
        return None
    regel = konfig.fuer(heute)
    an = set(regel["module_aus"]).isdisjoint
    schritte = []
    if an({"gleitzeit"}):
        k = wo.konto(db, date(vorjahr, 12, 31))
        schritte.append(_schritt("gleitzeit", f"Gleitzeit-Konto am 31.12.{vorjahr}: {wo.fmt_saldo(k, regel['zeitformat'])} Stunden. Es läuft im neuen Jahr weiter.",
                                 "gleitzeit" in merker, "Stimmt", "#/einstellungen/person"))
    if an({"nachweis"}) and regel["ho_modus"] != "kein":
        schritte.append(_schritt("steuer", f"Homeoffice-Übersicht {vorjahr} für die Steuer herunterladen", "steuer" in merker, "Herunterladen",
                                 f"api/steuer/{vorjahr}.pdf"))
    if an({"sicherung"}):
        gesichert = _datum(stand.get("letzte_sicherung"))
        schritte.append(_schritt("sicherung", "Sicherung anlegen", "sicherung" in merker or (gesichert and gesichert.year >= heute.year),
                                 "Jetzt sichern", "#/sicherung"))
    if all(s["erledigt"] for s in schritte):
        return None
    return {"jahr": vorjahr, "schritte": schritte}
