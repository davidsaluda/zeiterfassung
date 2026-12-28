# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Routen des Urlaubs (aus server.py geschnitten, Runde 1.4): GET /api/urlaub/<jahr>, PUT /api/urlaub, PUT /api/familientage,
GET /api/jahreswechsel, POST /api/jahreswechsel/erledigt;
dazu urlaub_speichern.
Mixin der Klasse server.Handler: Der Einstieg gibt ein dict (wird JSON), None (Antwort schon gesendet) oder NICHT_ZUSTAENDIG zurück.
Importiert nie server (beim Start als Skript entstünde eine zweite Kopie mit eigenem Fehler). Hängt eine neue Route von der Uhr oder
von Dateien ab, gehört ihr Pfad in server.NICHT_MERKEN."""
import re
from datetime import date

from daten import konfig, rueckgaengig
from kern import bericht
from kern import regeln
from kern import urlaub as ur
from kern import zutun
from daten.db import Db, RESTURLAUB_BEHALTEN
from routen.eingabe import Fehler, NICHT_ZUSTAENDIG, _datum, _jahr, _zahl

JAHRESWECHSEL_ERLEDIGT = "/api/jahreswechsel/erledigt"
WIEDER_NACH_REGEL = "Jahresanspruch {jahr} folgt wieder der Regel."
EIGENE_FREI_MAX = 366                                        # Einträge in eigene_frei (ein Jahr)
EIGENE_FREI_FORM = "eigene_frei: Liste mit höchstens 366 Tagen, je Tag ein Datum oder {datum, name}"
EIGENE_FREI_JAHR = "eigene_frei: Jeder freie Tag muss im gewählten Jahr liegen"
EIGENE_FREI_NAME = f"Name eines freien Tags: höchstens {konfig.FEIERTAG_NAME_MAX} Zeichen, ohne Steuerzeichen"


def _frei_eintrag(x) -> tuple:
    """Ein Eintrag aus eigene_frei: Datumstext -> (Datum, None = Name bleibt), {"datum", "name"} -> (Datum, Name ohne Rand). Fehler 400 sonst."""
    name = None
    if isinstance(x, dict):
        if set(x) != {"datum", "name"} or not isinstance(x["name"], str):
            raise Fehler(EIGENE_FREI_FORM)
        x, name = x["datum"], x["name"].strip()
        if len(name) > konfig.FEIERTAG_NAME_MAX or konfig.STEUERZEICHEN.search(name):
            raise Fehler(EIGENE_FREI_NAME)
    if not isinstance(x, str):                               # date.fromisoformat nähme auch die Zahl 20310509
        raise Fehler(EIGENE_FREI_FORM)
    return _datum(x), name


def _eigene_frei(db: Db, jahr: int, p: dict) -> tuple:
    """Einmalige eigene freie Tage der Anfrage (R4b): Liste aus Datumstexten oder {"datum", "name"} (Name bis konfig.FEIERTAG_NAME_MAX Zeichen,
    ohne Steuerzeichen, "" = ohne Namen), jeder Tag im Jahr „jahr“ (ein schon gespeicherter fremder Tag fällt still weg). Rückgabe (Daten, {Datum: Name}); ein Text behält den gespeicherten Namen. Fehlt „eigene_frei“,
    bleiben die gespeicherten Tage samt Namen (U18: PUT /api/urlaub ändert nur die Felder der Anfrage). Fehler 400 bei jeder anderen Form."""
    namen = {x["datum"]: x["name"] for x in db.eigene_feiertage(jahr)}
    if "eigene_frei" not in p:
        return list(namen), namen
    liste = p["eigene_frei"]
    if not isinstance(liste, list) or len(liste) > EIGENE_FREI_MAX:
        raise Fehler(EIGENE_FREI_FORM)
    frei = []
    for x in liste:
        datum, name = _frei_eintrag(x)
        if datum.year != jahr:                               # die Rechnungen lesen nur die Liste von datum.year: der Tag stünde da, zählte aber nie
            if datum in namen:                               # alte Daten von vor der Prüfung: die Oberfläche schickt sie zurück, sie fallen still weg
                continue
            raise Fehler(EIGENE_FREI_JAHR)
        frei.append(datum)
        if name is not None:
            namen[datum] = name
    return frei, namen


def urlaub_speichern(db: Db, p: dict) -> dict:
    """Speichert die Urlaubsangaben eines Jahres (Anspruch, eigene freie Tage, Übertrag …), nur die Felder der Anfrage. anspruch null: Das Jahr folgt
    wieder der Regel „Urlaubstage pro Jahr“; stand ein eigener Wert da, trägt die Antwort {"rueckgaengig": {id, text}}. Prüft alles und schreibt in
    einer Transaktion (kein halb gespeicherter Stand); Fehler 400 bei ungültigen Werten."""
    jahr = _jahr(p.get("jahr"))
    anspruch = None if p.get("anspruch") is None else _zahl(p["anspruch"], "Anspruch")
    if anspruch is not None and not 0 <= anspruch <= regeln.ANSPRUCH_MAX:
        raise Fehler(f"Anspruch: 0 bis {regeln.ANSPRUCH_MAX} Tage")
    if "resturlaub_behalten" in p and not isinstance(p["resturlaub_behalten"], bool):
        raise Fehler("Resturlaub behalten: an oder aus")
    uebertrag = None
    if p.get("uebertrag") is not None:                   # "" (leeres Feld) ist ein Fehler, nur null heißt automatisch
        uebertrag = _zahl(p["uebertrag"], "Übertrag")
        if not 0 <= uebertrag <= regeln.UEBERTRAG_MAX:
            raise Fehler(f"Übertrag: 0 bis {regeln.UEBERTRAG_MAX} Tage")
    konten = []
    if "konten" in p:
        if not isinstance(p["konten"], list) or len(p["konten"]) > 50:
            raise Fehler("konten: Liste erwartet")
        for k in p["konten"]:
            if not isinstance(k, dict):
                raise Fehler("konten: jeder Eintrag muss ein Objekt sein")
            herkunft, tage = _jahr(k.get("herkunft")), _zahl(k.get("tage"), "Tage")
            try:
                ur.pruefe_konto(herkunft, tage)
            except konfig.Meldung as e:
                raise Fehler(str(e))
            konten.append((herkunft, tage))
    with db.aufnahme():
        frei, namen = _eigene_frei(db, jahr, p)              # hier gelesen: Was ein Sync eben brachte, darf das Speichern nicht überschreiben
        eigener = db.eigener_anspruch(jahr)
        nach_regel = "anspruch" in p and anspruch is None and eigener is not None
        if "eigene_frei" in p or anspruch is not None or nach_regel:
            db.jahr_setzen(jahr, anspruch if "anspruch" in p else eigener, frei, namen)
        if "resturlaub_behalten" in p:
            db.meta_setzen(RESTURLAUB_BEHALTEN.format(jahr), "1" if p["resturlaub_behalten"] else "0")
        if "uebertrag" in p:
            db.uebertrag_setzen(jahr, uebertrag)
        for herkunft, tage in konten:
            db.konto_setzen(herkunft, tage)
    if nach_regel:
        return {"ok": True, "rueckgaengig": rueckgaengig.merken(db, WIEDER_NACH_REGEL.format(jahr=jahr), {}, anspruch=(jahr, eigener))}
    return {"ok": True}


class UrlaubRouten:
    """Routen für Urlaub und Familientage; Teil der Klasse Handler (Mixin)."""

    def _routen_urlaub(self, m, p, db, demo_an):
        """Bedient Methode „m“ und Pfad „p“, wenn er zu diesem Bereich gehört; sonst NICHT_ZUSTAENDIG."""
        if p == "/api/familientage" and m == "PUT":
            b = self._body()
            j = _jahr(b.get("jahr"))
            aktiv = bool(b.get("aktiv"))
            if not aktiv and any(t.art == "familientag" for t in db.tage(j)):
                raise Fehler(f"Für {j} sind noch Familientage eingetragen. Bitte erst diese Tage ändern.")
            db.meta_setzen(f"familientage_{j}", "1" if aktiv else "0")
            return {"jahr": j, "aktiv": aktiv}
        g = re.fullmatch(r"/api/urlaub/(\d{4})", p)
        if m == "GET" and g:
            j = int(g[1])
            stand = bericht.urlaub_stand(db, j)
            return {**stand, "brueckentage": bericht.brueckentage(db, j, rest=stand["rest"]), "kind_krank_vorgaben": konfig.kind_krank_vorgaben(j)}
        if m == "PUT" and p == "/api/urlaub":
            return urlaub_speichern(db, self._body())
        if p == "/api/jahreswechsel" or p.startswith("/api/jahreswechsel/"):
            return self._jahreswechsel(m, p, db, demo_an)
        return NICHT_ZUSTAENDIG

    def _jahreswechsel(self, m, p, db, demo_an):
        """Jahreswechsel-Helfer (funktionen.md 4): GET /api/jahreswechsel (Karte oder null; in der Demo immer null),
        POST /api/jahreswechsel/erledigt {"id": Schritt oder "aus"}. Fehler 400 bei falscher Eingabe."""
        if m == "GET" and p == "/api/jahreswechsel":
            heute = date.today()
            karte = None if demo_an or heute.month != zutun.JAHRESWECHSEL_MONAT else zutun.jahreswechsel(db, heute, self._zutun_stand())   # außerhalb Januar ist die Karte leer: Stand gar nicht erst bauen
            self._senden(200, karte)
            return None
        if m != "POST" or p != JAHRESWECHSEL_ERLEDIGT:
            return NICHT_ZUSTAENDIG
        b = self._body()
        try:
            db.jahreswechsel_abhaken(date.today().year - 1, b.get("id"))
        except konfig.Meldung as e:                           # KonfigFehler; andere ValueError: allgemeine Meldung (server)
            raise Fehler(str(e))
        return {"ok": True}
