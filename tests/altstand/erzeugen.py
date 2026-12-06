# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Erzeugt die Testdaten in tests/altstand/ (Sicherungsnetz N2) und liefert dem Test die Testwerte und werte_rechnen; deshalb bleibt das Skript
im Repo, auch wenn sich die Teile „alt“ und „abgemeldet“ nach dem Release nicht mehr ausführen lassen.

NACH DEM RELEASE NICHT WIEDERHOLBAR: Beim Release wird die Git-Geschichte ohne Sicherungskopie neu aufgebaut, danach gibt es den Commit
fb9a58a (Version 20261118.1825, der letzte veröffentlichte Stand) nicht mehr. Die Testdaten nie neu erzeugen; ändert sich etwas gewollt,
gehört die Abweichung mit Grund in den Test (test_altstand.py), nicht in neue Testdaten.

Teil „alt“ läuft mit dem Code von fb9a58a, nur lesend aus dem Git geholt (nie checkout, nie worktree im Repo):
    git archive --format=tar -o <scratch>/altstand-quelle.tar fb9a58a app pfoertner
    (auspacken nach <scratch>/altstand-quelle)
    PYTHONPATH=<scratch>/altstand-quelle/app py -3.15 tests/altstand/erzeugen.py alt <scratch>/altstand-quelle
Teil „abgemeldet“ (Sync-Datei eines abgemeldeten Geräts) genauso, nach „alt“ (liest dessen Sync-Datei für das gemeinsame Salz):
    PYTHONPATH=<scratch>/altstand-quelle/app py -3.15 tests/altstand/erzeugen.py abgemeldet <scratch>/altstand-quelle
Teil „bezug“ (Golden Master) läuft mit dem Code des Bezugs-Commits (6ce06b3, Zusammenführen strang/kern; vorher bb2cee9), genauso geholt:
    git archive --format=tar -o <scratch>/bezug.tar 6ce06b3 app
    PYTHONPATH=<scratch>/bezug/app py -3.15 tests/altstand/erzeugen.py bezug <scratch>/bezug
Nur erfundene Daten: Prüfdatensatz (app/pruefdaten.py), Testpasswörter und Testschlüssel aus diesem Skript, Namen Anna Beispiel, Ben Muster, Clara Test."""
import base64
import contextlib
import dataclasses
import importlib.util
import json
import os
import posixpath
import re
import shutil
import sys
import tempfile
from datetime import date, datetime, timezone

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
import dienst  # noqa: E402

VERSION_ALT = "20261118.1825"
COMMIT_ALT, COMMIT_BEZUG = "fb9a58a", "6ce06b3"
ALTSTAND_PASSWORT = "altstand-passwort-1"                     # Testwert, kein Geheimnis
GERAET_A1 = "00000000000000a1"
GERAET_A2 = "00000000000000a2"                                # hat sich abgemeldet: Modul „Abgleich“ aus, danach der letzte Abgleich
TAG_A2 = (date(2026, 11, 17), 0, 420)                         # sein einziger Tag: Datum, HO- und Büro-Minuten
STAND = datetime(2026, 11, 18, 18, 25, 0)                     # Zeitpunkt der Sicherung und der Sync-Datei
SATZ_ZEIT = datetime(2026, 11, 18, 17, 0, 0, tzinfo=timezone.utc)   # feste Änderungszeit aller Sätze (Db.uhr)
MODULE_AUS = ["gleittage"]                                    # „abgleich“ landet auf keinem echten Weg in der DB (namen.md S7)
ABLAGE_TEST = {"ablage_adresse": "https://zeiterfassung.example", "ablage_schluessel": "altstand-ablage-schluessel-000000000000000000",
               "ablage_geraet": "altstand-geraet-1", "github_repo": "beispiel/zeiterfassung-daten", "github_token": "altstand_test_token_0000000000"}
PERSONEN = (("anna", "Anna Beispiel", "anna-passwort-1"), ("ben", "Ben Muster", "ben-passwort-1"), ("clara", "Clara Test", "clara-passwort-1"))
GERAET_SCHLUESSEL = "altstand-geraet-schluessel-0000000000000000"   # Testwert im Muster eines Geräte-Schlüssels (43 Zeichen)
SITZUNG_COOKIE = "altstand-sitzung-1"
SITZUNG_ABLAUF, SITZUNG_BEGINN = 7258118400, 1795000000       # 01.01.2200 und 17.11.2026: die Sitzung läuft nie ab
PERSONEN_ORDNER = "/ablage/personen"                          # wie im Container (PERSONEN_VORGABE)
JAHRE = (2023, 2024, 2025)
STICHTAGE = ("2023-12-31", "2024-12-31", "2025-12-31")

# Anfragen des Golden Masters. Schreibende Anfragen nur mit Wirkung im Datenordner des Test-Servers; nie Freigabe, Kopplung am Gerät, Netz oder GitHub.
ALLE = dienst.PLATTFORMEN
MIT_KENNUNG = dienst.OHNE_WERT                               # Antwort trägt „rueckgaengig“ mit zufälliger Kennung: Status und Form zählen, der Wert nicht
MIT_SYNC_ORDNER = ("desktop",)                               # „Modul aus“ nur hier: der Zweig ist für alle Plattformen derselbe, die Antwort ist groß
OHNE_KOPPELN = ("server", "browser")                         # POST …/koppeln öffnet auf Desktop und Android den Anschluss 8793
DOKUMENTE = ("", ".json", ".xml", ".csv", ".pdf", ".docx", ".odt", ".ods", ".md", ".txt")
STEUER = ("", ".csv", ".xlsx", ".pdf", ".json", ".xml", ".docx", ".odt", ".ods", ".md", ".txt")
TAG = {"datum": "2026-11-16", "ho": "8:00", "dst": "", "art": "", "notiz": ""}
PLAN = {"art": "urlaub", "von": "2026-12-07", "bis": "2026-12-08"}
ABSCHNITT = {"von": "2027-01-01", "bis": "2027-12-31", "wochenstunden": 20, "arbeitstage": "Mo,Di,Mi"}
PROFIL = {"name": "Altstand"}
MODUL_SYNC_AUS = {"modus": "ueberall", "werte": {"module_aus": ["abgleich"]}}
GOLDEN_PASSWORT = {"passwort": "golden-passwort-1"}           # Testwert für Sicherung und Sync des Test-Servers
TAGESSICHERUNG = "zeiterfassung-2026-11-18.db"                 # legt server.tagessicherung beim Start an (feste Uhr)
DAVOR = "vor-wiederherstellung-2026-11-18_103000.db"
HANDYSICHERUNG = f"zeiterfassung-2026-11-18_103000-{dienst.GERAET[:6]}.zsich"


def _a(methode: str, weg: str, koerper=None, art: str = "", plattformen=("server",), vergleich: str = "") -> list:
    """Eine Anfrage je Plattform. vergleich: dienst.NUR_STATUS oder dienst.OHNE_WERT für Antworten, die vom Rechner oder von Dateizeiten abhängen."""
    eintrag = {"methode": methode, "weg": weg, **({"koerper": koerper} if koerper is not None else {}), **({"art": art} if art else {}),
               **({"vergleich": vergleich} if vergleich else {})}
    return [{"plattform": p, **eintrag} for p in plattformen]


def anfragen() -> list:
    """Die Liste aller Anfragen (Routen aus phase1/server-routen.md 2.1 und 2.2, jede Methode, auch falsche, Demo, schiefe Eingaben)."""
    liste = []
    for weg in ("/health", "/api/zeitraeume", "/api/heute", "/api/zutun", "/api/stempel", "/api/gleitzeit", "/api/freizeit", "/api/buero",
                "/api/abschnitte", "/api/demo", "/api/profile", "/api/planung", "/api/woche/2023/1", "/api/woche/2023/60", "/api/jahr/2023",
                "/api/jahr/2026", "/api/horest/2023/1", "/api/horest/2023/13", "/api/urlaub/2023", "/api/krank/2023", "/api/monat/2023/13",
                "/api/monat/1969/1", "/api/profile/0.json", "/api/profile/999.json", "/api/kalender.ics", "/api/kalender/2023.ics",
                "/api/kalender/2023/1.ics", "/api/kalender.ics?arten=urlaub", "/api/kalender.ics?arten=gibtsnicht", "/api/export.json",
                "/api/export.xml", "/api/export.csv", "/api/gibtsnicht", "/", "/sw.js", "/../server.py"):
        liste += _a("GET", weg)
    liste += [x for e in DOKUMENTE for x in _a("GET", f"/api/monat/2023/1{e}")]
    liste += [x for e in STEUER for x in _a("GET", f"/api/steuer/2023{e}")]
    liste += (_a("POST", "/api/stempel", {"aktion": "unbekannt"}) + _a("POST", "/api/stempel", {"aktion": "start", "art": "ho"})
              + _a("GET", "/api/stempel") + _a("POST", "/api/stempel", {"aktion": "verwerfen"})
              + _a("PUT", "/api/gleitzeit", {"stand": "x"}) + _a("PUT", "/api/freizeit", {"stand": "x"})
              + _a("PUT", "/api/familientage", {"jahr": 2026, "aktiv": True}) + _a("PUT", "/api/buero", {"rate": "9"})
              + _a("PUT", "/api/buero", {"rate": "2"}) + _a("PUT", "/api/tag", TAG, vergleich=MIT_KENNUNG) + _a("PUT", "/api/tag", {"datum": "morgen"})
              + _a("POST", "/api/tage", {"tage": [{**TAG, "datum": "2026-11-17", "ho": "", "dst": "7:00"}]}) + _a("PUT", "/api/urlaub", {})
              + _a("POST", "/api/abschnitt", {}) + _a("DELETE", "/api/abschnitt/999999") + _a("DELETE", "/api/tag")
              + _a("PUT", "/api/konfig", {"werte": {"unbekannt": 1}}) + _a("DELETE", "/api/konfig/2023-01-01")
              + _a("POST", "/api/profile/wahl", {"name": "gibtsnicht"}) + _a("POST", "/api/profile/loeschen", {})
              + _a("POST", "/api/profile/schalten", {}) + _a("POST", "/api/profile/import", {}) + _a("DELETE", "/api/profile")
              + _a("POST", "/api/planung/vorschau", PLAN) + _a("POST", "/api/planung", PLAN, vergleich=MIT_KENNUNG)
              + _a("GET", "/api/planung/2026-12-07_2026-12-08.ics") + _a("DELETE", "/api/planung/2026-12-07_2026-12-08_urlaub", vergleich=MIT_KENNUNG)
              + _a("POST", "/api/demo", {}))
    liste += (_a("GET", "/api/demo", art="demo") + _a("GET", "/api/monat/2026/11", art="demo") + _a("PUT", "/api/tag", TAG, art="demo", vergleich=MIT_KENNUNG)
              + _a("PUT", "/api/konfig", {"werte": {}}, art="demo") + _a("POST", "/api/profile", {"name": "x"}, art="demo")
              + _a("GET", "/api/abgleich", art="demo", plattformen=ALLE) + _a("POST", "/api/abgleich/jetzt", {}, art="demo", plattformen=ALLE)
              + _a("POST", "/api/handysicherung/jetzt", {}, art="demo", plattformen=ALLE))
    liste += (_a("PUT", "/api/tag", TAG, art="ohne-json") + _a("PUT", "/api/tag", TAG, art="fremd") + _a("PUT", "/api/tag", art="kaputt")
              + _a("PUT", "/api/tag", art="gross"))
    liste += (_a("GET", "/api/version", plattformen=ALLE) + _a("GET", "/api/konfig", plattformen=ALLE)
              + _a("GET", "/api/desktop/browser", plattformen=ALLE, vergleich=dienst.NUR_STATUS) + _a("PUT", "/api/desktop/browser", {"wahl": "gibtsnicht"}, plattformen=ALLE)
              + _a("POST", "/api/desktop/beenden", {}, plattformen=ALLE))
    liste += (_a("GET", "/api/handysicherung", plattformen=ALLE) + _a("PUT", "/api/handysicherung", {"auto": "ja"}, plattformen=ALLE)
              + _a("POST", "/api/handysicherung/passwort", {"passwort": "kurz"}, plattformen=ALLE)
              + _a("POST", "/api/handysicherung/jetzt", {}, plattformen=ALLE) + _a("POST", "/api/handysicherung/wiederherstellen", {}, plattformen=ALLE)
              + _a("GET", "/api/handysicherung/datei/gibtsnicht.zsich", plattformen=ALLE))
    liste += (_a("GET", "/api/abgleich", plattformen=ALLE) + _a("PUT", "/api/abgleich", {"auto": "ja"}, plattformen=ALLE)
              + _a("PUT", "/api/abgleich", {"auto": False}, plattformen=ALLE) + _a("POST", "/api/abgleich/passwort", {"passwort": "kurz"}, plattformen=ALLE)
              + _a("POST", "/api/abgleich/jetzt", {}, plattformen=ALLE) + _a("POST", "/api/abgleich/entscheiden", {"alle": "gibtsnicht"}, plattformen=ALLE)
              + _a("POST", "/api/abgleich/einlesen", {"name": "x"}, plattformen=ALLE) + _a("GET", "/api/abgleich/datei", plattformen=ALLE)
              + _a("POST", "/api/abgleich/abmelden", {}, plattformen=ALLE) + _a("POST", "/api/abgleich/server-abmelden", {}, plattformen=ALLE)
              + _a("POST", "/api/abgleich/koppeln/annehmen", {"code": "falsch"}, plattformen=ALLE)
              + _a("POST", "/api/abgleich/koppeln", {}, plattformen=OHNE_KOPPELN) + _a("DELETE", "/api/abgleich", plattformen=ALLE))
    liste += (_a("GET", "/api/ablage", plattformen=ALLE) + _a("GET", "/api/ablage/abgleich-00000000000000c1.zsich", plattformen=ALLE)
              + _a("PUT", "/api/ablage/abgleich-00000000000000c1.zsich", {"daten": "eA=="}, plattformen=ALLE)
              + _a("PUT", f"/api/ablage/abgleich-{dienst.GERAET}.zsich", {"daten": "eA=="}, plattformen=ALLE)
              + _a("GET", "/api/ablage/koppeln", plattformen=ALLE) + _a("GET", "/api/ablage/falsch.txt", plattformen=ALLE))
    liste += (_a("POST", "/api/abgleich/passwort", GOLDEN_PASSWORT, plattformen=ALLE) + _a("POST", "/api/abgleich/jetzt", {}, plattformen=ALLE)
              + _a("GET", "/api/abgleich", plattformen=ALLE) + _a("GET", "/api/abgleich/datei", plattformen=ALLE)
              + _a("POST", "/api/handysicherung/passwort", GOLDEN_PASSWORT, plattformen=ALLE) + _a("POST", "/api/handysicherung/jetzt", {}, plattformen=ALLE)
              + _a("GET", f"/api/handysicherung/datei/{HANDYSICHERUNG}", plattformen=ALLE)
              + _a("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "datei": TAGESSICHERUNG}, plattformen=ALLE)
              + _a("GET", f"/api/sicherung/davor/{DAVOR}", plattformen=ALLE) + _a("GET", "/api/kalender/2023.ics?ansehen=1"))
    liste += (_a("GET", "/api/sicherung/info", plattformen=ALLE, vergleich=dienst.OHNE_WERT) + _a("GET", "/api/sicherung/liste", plattformen=ALLE, vergleich=dienst.OHNE_WERT)
              + _a("POST", "/api/sicherung/wiederherstellen", {}, plattformen=ALLE) + _a("POST", "/api/werkseinstellungen", {}, plattformen=ALLE)
              + _a("GET", "/api/sicherung/davor/gibtsnicht.db", plattformen=ALLE) + _a("GET", "/api/sicherung", plattformen=ALLE))
    return liste + _gueltig_und_rest()


def _gueltig_und_rest() -> list:
    """Gültige Aufrufe schreibender Wege (sonst wären nur ihre Fehler erfasst), statische Dateien und die Zweige „sonst 404“ und „Modul aus“.
    Am Ende der Liste, weil sie Daten und Regeln ändern: Die Antworten davor bleiben so, wie sie der Golden Master von 1825 kennt."""
    liste = [x for weg in ("/grundlage.js", "/grundlage.css", "/manifest.webmanifest", "/icon.svg") for x in _a("GET", weg)]
    liste += (_a("POST", "/api/stempel", {"aktion": "start", "art": "ho"}) + _a("POST", "/api/stempel", {"aktion": "stop"}, vergleich=MIT_KENNUNG)
              + _a("PUT", "/api/gleitzeit", {"stand": "10:00", "datum": "2023-01-02"}) + _a("PUT", "/api/freizeit", {"stand": "1:30", "datum": "2023-01-02"})
              + _a("PUT", "/api/urlaub", {"jahr": 2026, "anspruch": 30}) + _a("POST", "/api/abschnitt", ABSCHNITT)
              + _a("POST", "/api/profile", PROFIL) + _a("POST", "/api/profile/wahl", PROFIL) + _a("POST", "/api/profile/schalten", {**PROFIL, "aktiv": False})
              + _a("POST", "/api/profile/loeschen", PROFIL) + _a("POST", "/api/buero", {}) + _a("DELETE", "/api/buero"))
    liste += (_a("PUT", "/api/abgleich", {"ordner": "gibtsnicht"}, plattformen=ALLE) + _a("GET", "/api/abgleich/gibtsnicht", plattformen=ALLE)
              + _a("GET", "/api/handysicherung/gibtsnicht", plattformen=ALLE) + _a("PUT", "/api/ablage/koppeln", {}, plattformen=ALLE))
    liste += (_a("PUT", "/api/konfig", MODUL_SYNC_AUS, plattformen=MIT_SYNC_ORDNER) + _a("POST", "/api/abgleich/jetzt", {}, plattformen=MIT_SYNC_ORDNER)
              + _a("GET", "/api/abgleich", plattformen=MIT_SYNC_ORDNER) + _a("PUT", "/api/abgleich", {"auto": True}, plattformen=MIT_SYNC_ORDNER))
    return liste + _a("POST", "/api/werkseinstellungen", {"bestaetigt": True}, plattformen=ALLE, vergleich=dienst.OHNE_WERT)


# ---- Hilfen

def _json(name: str, daten) -> None:
    """Schreibt eine Testdatei als JSON (lesbar, UTF-8)."""
    with open(os.path.join(HIER, name), "w", encoding="utf-8", newline="\n") as f:
        json.dump(daten, f, ensure_ascii=False, indent=1)
        f.write("\n")


def _json_zeilen(name: str, liste: list) -> None:
    """Schreibt eine lange Liste als JSON mit einem Eintrag je Zeile (klein, und ein Unterschied zeigt sich in einer Zeile)."""
    with open(os.path.join(HIER, name), "w", encoding="utf-8", newline="\n") as f:
        f.write("[\n" + ",\n".join(json.dumps(e, ensure_ascii=False, separators=(",", ":")) for e in liste) + "\n]\n")


def _b64(name: str, roh: bytes) -> None:
    """Schreibt eine Binärdatei als Base64-Text: Die Weitergabe nimmt keine .zsich-Dateien an (weitergabe_bauen.ARCHIVE), Base64 prüft sie wie Text."""
    with open(os.path.join(HIER, name + ".b64"), "w", encoding="ascii", newline="\n") as f:
        f.write(base64.encodebytes(roh).decode("ascii"))


def _wert(w):
    """Ein Rechenwert JSON-fähig (Tupel als Listen, Datum als Text)."""
    return json.loads(json.dumps(w, default=str))


def _module_laden(name: str, pfad: str):
    """Ein Modul aus einer Datei laden (der alte Pförtner liegt nicht auf dem Pfad)."""
    spec = importlib.util.spec_from_file_location(name, pfad)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


@contextlib.contextmanager
def _posix_pfade():
    """Der alte Pförtner prüft Datenordner mit os.path.isabs; unter Windows ab Python 3.13 ist „/ablage/…“ nicht absolut, im Container schon."""
    alt = os.path.isabs
    os.path.isabs = posixpath.isabs
    try:
        yield
    finally:
        os.path.isabs = alt


# ---- Teil „alt“ (Code von fb9a58a)

def werte_rechnen(db) -> dict:
    """Rechenwerte des Stands: alle Werte des Prüfdatensatzes und je Monat, Jahr und Stichtag die Kernzahlen der Berichte."""
    try:
        from kern import bericht, woche                      # heutiger Stand (Pakete, Runde 1.6)
    except ImportError:
        import bericht, woche                                # Code von fb9a58a (flach)
    import pruefdaten
    werte = {"pruefdaten": {name: _wert(rechnen(db)) for name, rechnen, _ in pruefdaten.ERWARTET}}
    for j in JAHRE:
        for m in range(1, 13):
            r = bericht.monat(db, j, m)
            werte[f"monat/{j}/{m}"] = _wert({"summe": r["summe"], "text": r["text"], "rot": r["rot"]})
        r = bericht.jahr(db, j)
        werte[f"jahr/{j}"] = _wert({"gesamt": r["gesamt"], "text": r["text"], "rot": r["rot"], "urlaub": bericht.urlaub_stand(db, j),
                                    "krank": bericht.krank(db, j), "steuer": bericht.steuer(db, j)})
    for tag in STICHTAGE:
        d = date.fromisoformat(tag)
        werte[f"konto/{tag}"] = [woche.konto(db, d), woche.freizeit_konto(db, d)]
    return werte


def _tage(db) -> list:
    """Alle Tage der Datenbank mit allen Feldern (Datum als Text)."""
    return [_wert(dataclasses.asdict(t)) for t in db.tage_alle()]


def _anmeldedienst_alt(quelle: str, ordner: str) -> None:
    """pfoertner-1825.json und sitzungen-1825.json mit dem alten Pförtner: drei Personen, Ben mit einem Geräte-Schlüssel, Clara gesperrt."""
    pf = _module_laden("pfoertner_1825", os.path.join(quelle, "pfoertner", "pfoertner.py"))
    liste = os.path.join(ordner, pf.PERSONEN_DATEI)
    with _posix_pfade():
        personen = [pf.person_anlegen(liste, benutzer, f"{PERSONEN_ORDNER}/{benutzer}", passwort, anzeige)
                    for benutzer, anzeige, passwort in PERSONEN]
    ben = personen[1]
    alt_token = pf.secrets.token_urlsafe
    pf.secrets.token_urlsafe = lambda n: GERAET_SCHLUESSEL       # fester Testwert statt Zufall: der Test muss den Schlüssel kennen
    try:
        pf.geraet_anlegen(liste, ben["kennung"], "Handy von Ben", ben["salz"])
    finally:
        pf.secrets.token_urlsafe = alt_token
    pf.sperre_setzen(liste, personen[2]["kennung"], True)
    sitzungen = os.path.join(ordner, pf.SITZUNGEN_DATEI)
    pf.sitzungen_schreiben(sitzungen, {pf.schluessel_hash(SITZUNG_COOKIE): (personen[0]["kennung"], personen[0]["salz"], SITZUNG_ABLAUF, SITZUNG_BEGINN)})
    shutil.copy(liste, os.path.join(HIER, "pfoertner-1825.json"))
    shutil.copy(sitzungen, os.path.join(HIER, "sitzungen-1825.json"))


def _app_wege(quelle: str) -> list:
    """Alle API-Aufrufe der alten Oberfläche (app.js): [Methode, Pfad], Platzhalter ${…} bleiben stehen."""
    with open(os.path.join(quelle, "app", "web", "app.js"), encoding="utf-8") as f:
        text = f.read()
    teil = r'(?:\$\{[^}]*\}|[^"`$])'                            # Platzhalter ${…} dürfen selbst Anführungszeichen enthalten
    wege = {(m, "/api" + p) for m, p in re.findall(rf'api\("([A-Z]+)",\s*["`](/{teil}*)["`]', text)}
    wege |= {("GET", "/" + p) for p in re.findall(rf'["`](api/{teil}+)["`]', text)}
    return sorted([m, w] for m, w in wege)


def alt(quelle: str) -> None:
    """Alle Testdaten vom Stand 1825."""
    import abgleich
    import konfig
    import pruefdaten
    import sicherung
    from db import Db
    from urheber import VERSION
    if VERSION != VERSION_ALT:
        sys.exit(f"Falscher Stand: {VERSION}, erwartet {VERSION_ALT} ({COMMIT_ALT})")
    konfig.zuruecksetzen()
    with tempfile.TemporaryDirectory() as t:
        daten, ablage, sync = (os.path.join(t, n) for n in ("daten", "ablage", "sync"))
        for o in (daten, ablage, sync):
            os.makedirs(o)
        sicherung.geraet_aendern(daten, geraet=GERAET_A1)
        db = Db(os.path.join(daten, "zeiterfassung.db"), GERAET_A1)
        db.uhr = lambda: SATZ_ZEIT
        pruefdaten.befuellen(db)
        konfig.aendern({"module_aus": MODULE_AUS}, "ueberall")
        konfig.speichern(db)
        sicherung.passwort_setzen(daten, ALTSTAND_PASSWORT)
        name = sicherung.sichern(db, daten, sicherung.OrdnerZiel(ablage, "lokal"), jetzt=STAND)["datei"]
        with open(os.path.join(ablage, name), "rb") as f:
            _b64(name, f.read())
        abgleich.abgleichen(db, daten, sicherung.OrdnerZiel(sync, "lokal"), jetzt=STAND)
        with open(os.path.join(sync, sicherung.abgleich_name(GERAET_A1)), "rb") as f:
            _b64(sicherung.abgleich_name(GERAET_A1), f.read())
        _json("tage-1825.json", _tage(db))
        _json("werte-1825.json", werte_rechnen(db))
        sicherung.geraet_aendern(daten, abgleich_aus=True, abgleich_abgemeldet=True, abgleich_partner=True, **ABLAGE_TEST)
        shutil.copy(os.path.join(daten, sicherung.GERAET_DATEI), os.path.join(HIER, "geraet-1825.json"))
        _anmeldedienst_alt(quelle, t)
    _json("app-wege-1825.json", _app_wege(quelle))
    liste = anfragen()
    _json_zeilen("routen-1825.json", [{**a, "status": e["status"], **({"schluessel": sorted(e["form"])} if isinstance(e.get("form"), dict) else {})}
                               for a, e in zip(liste, dienst.abfragen(liste))])


def abgemeldet(quelle: str) -> None:
    """Sync-Datei von Gerät a2, das sich 1825 abgemeldet hat: Modul aus, dann der letzte Abgleich (der Weg der Person). Gleiches Passwort und
    Salz wie a1, damit ein Gerät, das a1 schon öffnen kann, auch a2 öffnet."""
    import abgleich
    import sicherung
    from db import Db
    from urheber import VERSION
    if VERSION != VERSION_ALT:
        sys.exit(f"Falscher Stand: {VERSION}, erwartet {VERSION_ALT} ({COMMIT_ALT})")
    with open(os.path.join(HIER, sicherung.abgleich_name(GERAET_A1) + ".b64"), encoding="ascii") as f:
        kopf = sicherung.kopf_lesen(base64.b64decode(f.read()))
    with tempfile.TemporaryDirectory() as t:
        daten, sync = os.path.join(t, "daten"), os.path.join(t, "sync")
        for o in (daten, sync):
            os.makedirs(o)
        sicherung.geraet_aendern(daten, geraet=GERAET_A2, salz=kopf["salz"].hex(), runden=kopf["runden"], abgleich_aus=True,
                                 schluessel=sicherung.schluessel_ableiten(ALTSTAND_PASSWORT, kopf["salz"], kopf["runden"]).hex())
        db = Db(os.path.join(daten, "zeiterfassung.db"), GERAET_A2)
        db.uhr = lambda: SATZ_ZEIT
        db.tag_setzen(*TAG_A2, "", "")
        abgleich.abgleichen(db, daten, sicherung.OrdnerZiel(sync, "lokal"), jetzt=STAND)
        with open(os.path.join(sync, sicherung.abgleich_name(GERAET_A2)), "rb") as f:
            _b64(sicherung.abgleich_name(GERAET_A2), f.read())


# ---- Teil „bezug“ (Code des Bezugs-Commits)

def bezug(quelle: str) -> None:
    """Golden Master der Routen und der Klartext zweier Sync-Dateien (Gerät aktiv, Gerät abgemeldet), mit dem Code des Bezugs-Commits."""
    sys.path.insert(0, os.path.dirname(HIER))
    import test_altstand
    liste = anfragen()
    _json_zeilen("routen.json", [{**a, **e} for a, e in zip(liste, dienst.abfragen(liste))])
    for name, abmelden in ((test_altstand.SYNC_KLARTEXT, False), (test_altstand.SYNC_KLARTEXT_ABGEMELDET, True)):
        with open(os.path.join(HIER, name), "wb") as f:
            f.write(test_altstand.sync_klartext(abmelden))


if __name__ == "__main__":
    {"alt": alt, "abgemeldet": abgemeldet, "bezug": bezug}[sys.argv[1]](sys.argv[2])
