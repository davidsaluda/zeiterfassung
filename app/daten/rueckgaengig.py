# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Rückgängig nach Speichern, Löschen, Planen, Kommen, Gehen und „Wieder nach Regel“ (Urlaub) (funktionen.md 1): eine Stufe je Datenbank-Objekt, nur im Speicher des Dienstes.

Ablauf: Die Route schreibt unter db.aufnahme(), merkt das Ergebnis mit merken() und gibt {"id", "text"} an die Oberfläche. anwenden() setzt alle
betroffenen Tage in einer Transaktion zurück (db.zuruecksetzen). Solange offen() gilt, wartet das Synchronisieren, damit kein Stand hinausgeht,
der Sekunden später zurückgenommen wird. Nach Neustart, Demo-Wechsel oder auf einem anderen Gerät gibt es nichts zurückzunehmen (410)."""
import re
import secrets
from datetime import date, datetime, timedelta, timezone

from daten import papierkorb, stempel, wecker
from daten.db import InzwischenGeaendert
from kern.regeln import Tag

GRENZE = timedelta(seconds=60)                               # so lange nimmt der Dienst Rückgängig an (die Leiste schließt nach spätestens 55 s)
KENNUNG = re.compile(r"[0-9a-f]{16}")
ABGELAUFEN = "Rückgängig ist abgelaufen."
ANSPRUCH_GEAENDERT = "Rückgängig geht nicht mehr: Der Jahresanspruch wurde inzwischen geändert."
GEAENDERT = "Rückgängig geht nicht mehr: Ein Tag wurde inzwischen geändert (zum Beispiel beim Synchronisieren)."
UNGUELTIG = "Rückgängig: ungültige Kennung"


class RueckgaengigFehler(Exception):
    """Rückgängig geht nicht. status: 400 (Kennung ungültig), 409 (inzwischen geändert), 410 (abgelaufen oder unbekannt); der Text geht an die Person."""
    def __init__(self, text: str, status: int):
        """Merkt sich Meldetext und HTTP-Status."""
        super().__init__(text)
        self.status = status


def _jetzt() -> datetime:
    """Jetzt in Weltzeit (Vorgabe für alle Funktionen hier; Tests geben die Zeit selbst vor)."""
    return datetime.now(timezone.utc)


def merken(db, text: str, aenderungen: dict, stempel: dict = None, jetzt: datetime = None, stempel_neu: dict = None, meta: dict = None, anspruch: tuple = None):
    """Merkt das Rückgängig der eben ausgeführten Aktion und ersetzt ein älteres (nur eine Stufe).
    Eingaben: Meldetext für die Leiste, {iso: (vorher, nachher)} aus db.aufnahme(), beim Gehen die alte Stempeluhr {art, start},
    beim Kommen die eben gestartete (stempel_neu, Rückgängig hält sie wieder an), meta: {Schlüssel: Text oder None} vor der Aktion (die Einträge
    eines gespeicherten Tages; sonst passten sie nach dem Zurücksetzen nicht mehr und gingen verloren), anspruch: (Jahr, Tage) eines eigenen
    Urlaubsanspruchs, der nach „Wieder nach Regel“ weg ist.
    Rückgabe: {"id": 16 Hex-Zeichen, "text"} für die Antwort der Route, None wenn die Aktion nichts geändert hat."""
    verwerfen(db)
    if not aenderungen and not stempel and not stempel_neu and not anspruch:
        return None
    kennung = secrets.token_hex(8)
    db._rueckgaengig = {"id": kennung, "aenderungen": dict(aenderungen), "stempel": stempel, "stempel_neu": stempel_neu, "meta": meta, "anspruch": anspruch, "bis": (jetzt or _jetzt()) + GRENZE}
    return {"id": kennung, "text": text}


def _gemerkt(db, jetzt: datetime = None):
    """Das gemerkte Rückgängig, solange es gilt (sonst None)."""
    m = db._rueckgaengig
    return m if m and (jetzt or _jetzt()) <= m["bis"] else None


def offen(db, jetzt: datetime = None) -> bool:
    """True, solange ein Rückgängig angenommen wird (bis ende(), verwerfen() oder GRENZE). Solange wartet das Synchronisieren."""
    return _gemerkt(db, jetzt) is not None


def anwenden(db, kennung, jetzt: datetime = None) -> dict:
    """Nimmt die gemerkte Aktion zurück. Eingabe: Kennung aus merken(). Rückgabe: {"ok": True, "tage": Zahl}.
    Fehler: RueckgaengigFehler mit 400 (Kennung nicht 16 Hex-Zeichen), 410 (abgelaufen, schon verbraucht, fremde Kennung),
    409 (ein Tag, der Jahresanspruch oder die Stempeluhr wurde inzwischen geändert, ein Tag schnitte die laufende Stempeluhr oder die wieder laufende Uhr
    gebuchte Zeit; dann ist nichts geändert). Danach räumt es den Papierkorb auf (papierkorb.aufraeumen)."""
    if not isinstance(kennung, str) or not KENNUNG.fullmatch(kennung):
        raise RueckgaengigFehler(UNGUELTIG, 400)
    with db.lock:
        m = _gemerkt(db, jetzt)
        if not m or not secrets.compare_digest(m["id"], kennung):
            raise RueckgaengigFehler(ABGELAUFEN, 410)
        if m["anspruch"]:
            return _anspruch_zurueck(db, m["anspruch"])
        if not m["stempel_neu"]:                              # nach „Kommen“ hält Rückgängig genau diese Uhr an
            _neben_der_uhr(db, m["aenderungen"], jetzt or _jetzt())
        if m["stempel"]:
            _uhr_neben_gebuchtem(db, m["stempel"], m["aenderungen"], jetzt or _jetzt())
        try:
            tage = db.zuruecksetzen(m["aenderungen"], m["stempel"], m["stempel_neu"], m["meta"])
        except InzwischenGeaendert:
            raise RueckgaengigFehler(GEAENDERT, 409)
        verwerfen(db)
        papierkorb.aufraeumen(db)                          # ein zurückgeholter Tag steht wieder wie vor dem Löschen: sein Eintrag ist erledigt
    return {"ok": True, "tage": tage}


def _anspruch_zurueck(db, anspruch: tuple) -> dict:
    """Trägt den eigenen Urlaubsanspruch (Jahr, Tage) wieder ein. Rückgabe wie anwenden; RueckgaengigFehler 409, wenn inzwischen ein anderer gilt."""
    try:
        db.anspruch_zurueck(*anspruch)
    except InzwischenGeaendert:
        raise RueckgaengigFehler(ANSPRUCH_GEAENDERT, 409)
    verwerfen(db)
    return {"ok": True, "tage": 0}


def _neben_der_uhr(db, aenderungen: dict, jetzt: datetime) -> None:
    """RueckgaengigFehler 409 (stempel.LAUFENDE_UHR), wenn ein Tag im Stand davor die laufende Stempeluhr bis jetzt schneidet. Geprüft werden die
    Einträge, die jetzt gemerkt sind, soweit sie zum Stand davor passen (stempel.eintraege), wie beim Speichern: eine Uhr in der Lücke zwischen zwei
    Einträgen ist erlaubt. Setzt Rückgängig die Liste selbst zurück (meta), gilt bis dahin die ganze Spanne Kommen–Gehen (strenger, nie doppelt)."""
    try:
        for iso, (vorher, _) in aenderungen.items():
            if vorher:
                tag = date.fromisoformat(iso)
                liste = stempel.eintraege(db, Tag(tag, **vorher))
                stempel.neben_der_uhr(db, tag, stempel.spannen(liste, vorher["kommen"], vorher["gehen"], tag), jetzt)
    except stempel.StempelFehler as e:
        raise RueckgaengigFehler(str(e), 409)


def _uhr_neben_gebuchtem(db, uhr: dict, aenderungen: dict, jetzt: datetime) -> None:
    """RueckgaengigFehler 409 (stempel.UEBERSCHNEIDUNG), wenn die Uhr {art, start}, die Rückgängig wieder laufen lässt (nach Gehen oder
    „Beginn korrigieren“), von ihrem Beginn bis jetzt gebuchte Zeit schneidet. Steht ihr Tag in aenderungen, schreibt Rückgängig ihn selbst zurück
    und zuruecksetzen prüft, dass er seit der Aktion unverändert ist; dann nichts zu prüfen."""
    beginn = uhr["start"]
    if beginn.date().isoformat() in aenderungen:
        return
    try:
        stempel.ohne_ueberschneidung(db, beginn.date(), beginn, jetzt)
    except stempel.StempelFehler as e:
        raise RueckgaengigFehler(str(e), 409)


def ende(db, kennung) -> None:
    """Die Oberfläche hat die Leiste geschlossen (POST /api/rueckgaengig/ende): Rückgängig mit dieser Kennung verfällt, das Synchronisieren muss nicht warten."""
    m = db._rueckgaengig
    if m and isinstance(kennung, str) and KENNUNG.fullmatch(kennung) and secrets.compare_digest(m["id"], kennung):
        verwerfen(db)


def tag_vergessen(db, iso: str, nachher) -> None:
    """Vergisst das gemerkte Rückgängig, wenn es genau das Löschen zurücknähme, das einen Papierkorb-Eintrag des Tages iso mit dem Stand
    danach nachher (TAG_FELDER oder None) abgelegt hat: Tag geleert, Art per Zeitraum löschen weg oder ein Stempel-Eintrag entfernt (N13: nach
    dem endgültigen Löschen soll der Stand nicht über die Leiste zurückkommen). Dann verfällt es ganz, auch für andere Tage darin und auch,
    wenn es zu einem anderen Korb-Eintrag desselben Datums mit gleichem Stand danach gehört (der bleibt im Papierkorb).
    Ein Rückgängig ohne diesen Tag oder für ein späteres Belegen oder Ändern desselben Tages (anderer Stand danach) bleibt."""
    m = _gemerkt(db)
    if m and iso in m["aenderungen"] and m["aenderungen"][iso][1] == nachher:
        verwerfen(db)


def verwerfen(db) -> None:
    """Vergisst das gemerkte Rückgängig (neue Aktion, „Jetzt synchronisieren“) und weckt die Automatik: Sie hat den Sync solange zurückgehalten."""
    db._rueckgaengig = None
    wecker.melden()
