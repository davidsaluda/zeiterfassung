# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Wächter für den Aufbau nach dem Schnitt (Teamplan Runden 1.3, 1.4, 1.6 und 2.9).

Geprüft werden die Dateiliste (index.html und sw.js), die Skriptköpfe, eindeutige Namen, die Ladereihenfolge (R4), Anweisungen nur in der
Grundlage, Seiten ohne Zugriff aufeinander, keine Datei mit einem Namen der Anbindung, Routen ohne Import von server, die Schichten im
Python-Code und wartende Skips. Jede Prüfung nimmt einen Ordner und gibt ihre Befunde als Liste zurück (leer heißt: alles gilt).
Die Proben bauen kleine erfundene Bäume im Temp-Ordner und zeigen, dass jede Prüfung anschlägt und bei sauberem Stand schweigt.
Der JavaScript-Leser ist eine kleine Fassung des Lesers aus dem Schnitt-Werkzeug (Runde 1.4, nach Phase 2 gelöscht).
"""
import ast
import re
import sys
import tempfile
import unittest
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL))
from werkzeuge.bauen import web_bauen  # noqa: E402
import buendel  # noqa: E402

APP = WURZEL / "app"
WEB = APP / "web"
TESTS = WURZEL / "tests"

INDEX = "index.html"
DIENST_SKRIPT = "sw.js"                      # eigener Worker mit eigenem globalem Bereich: steht nicht in index.html
ENDUNGEN = (".js", ".css")
DIENST_LISTE = re.compile(r"\bDATEIEN\s*=\s*\[([^\]]*)\]")
TEXT = re.compile(r'"([^"]*)"')
STRENG = '"use strict";'
URHEBER = "Erstellt mit Unterstützung von KI (Claude, Anthropic)"
GRUNDLAGE = ("grundlage.js", "darstellung.js", "demo.js", "stempeluhr.js", "anlauf.js")   # Teamplan 0.1: nur hier laufen Anweisungen beim Laden
SEITEN_ORDNER = "seiten/"
SERVER = "server"
ROUTEN = "routen"
ROUTEN_DATEI = re.compile(r"routen_\w+|eingabe|anschluesse|kopplung|ziele")      # Teamplan 1.4; ab Runde 1.6 im Ordner app/routen/
KERN, DATEN, AUSGABE = "kern", "daten", "ausgabe"
SCHICHTEN = (KERN, DATEN, AUSGABE)
PAKETE = SCHICHTEN + (ROUTEN,)
NIE = {KERN: {SERVER, ROUTEN, AUSGABE}, DATEN: {SERVER, ROUTEN, AUSGABE}, AUSGABE: {SERVER, ROUTEN}}
EINSTELLUNGEN = "liest die Einstellungen"
ALLE_TAGE = "ALLES: Zeitraum über alle Tage"
# Kanten zwischen kern und daten (Modul -> Modul), Stand 19.11.2026 vor dem Umzug in die Ordner; jede neue Kante braucht hier einen Eintrag mit Grund.
MELDUNG = "konfig.Meldung: eigene Fehlerklasse, deren Text an den Browser darf"
ERLAUBTE_KANTEN = {
    ("bericht", "db"): ALLE_TAGE,
    ("woche", "db"): ALLE_TAGE,
    ("stempel", "woche"): "Feierabend der laufenden Uhr: Tagessoll und Saldo des Tages",
    ("bericht", "stempel"): "Tagesziel der Kachel Heute aus der Tagesrechnung der laufenden Uhr (Pause und Kappzeit wie beim Gehen)",
    ("bericht", "konfig"): EINSTELLUNGEN,
    ("feiertage", "konfig"): EINSTELLUNGEN,
    ("planung", "konfig"): EINSTELLUNGEN,
    ("regeln", "konfig"): EINSTELLUNGEN,
    ("woche", "konfig"): EINSTELLUNGEN,
    ("zutun", "konfig"): EINSTELLUNGEN,
    ("urlaub", "konfig"): MELDUNG,
    ("zeit", "konfig"): MELDUNG,
    ("eintraege_pruefen", "konfig"): MELDUNG,
    ("zutun", "sicherung"): "Hinweis auf eine fällige Sicherung",
    ("zutun", "update"): "Hinweis auf eine neuere Version",
    ("zutun", "stempel"): "Hinweis auf einen Tag neben der laufenden Stempeluhr (nach Synchronisieren, Plan 08.12.2026 A1)",
    ("zutun", "db_schema"): "Meta-Schlüssel und Kennungsform der Merker „Später“ und „Nicht mehr zeigen“, dieselben wie beim Prüfen der Sync-Sätze (16.12.2026)",
    ("eintraege_pruefen", "stempel"): "Befund: Tag neben der laufenden Stempeluhr (gemeinsame Prüfung stempel.uhr_schnitt)",
    ("rueckgaengig", "regeln"): "Tag des Stands davor für stempel.eintraege: Rückgängig prüft die Einträge, die nach dem Zurücksetzen gelten",
    ("db", "regeln"): "Arten und Prüfregeln beim Speichern",
    ("db_pruefung", "regeln"): "Arten und Grenzen beim Prüfen einer Sicherung (aus db.py geteilt, 16.12.2026)",
    ("db_schema", "regeln"): "Notizen beim Umstellen alter Daten bereinigen (aus db.py geteilt, 16.12.2026)",
    ("sync", "regeln"): "Arten und Prüfregeln für eingehende Einträge",       # heute sync.py, ab Runde 1.5 sync.py
    ("sync", "zeit"): "Minuten als HH:MM in Konflikttexten (fmt_hhmm statt eigener Kopie, Fund F16)",
    ("db", "urlaub"): "Urlaubskonto und Vorgabe",
    ("demo", "feiertage"): "Beispieltage nur an Arbeitstagen",
    ("demo", "regeln"): "Grenzen und Gleittage der Beispieltage nach den Regeln",
    ("demo", "urlaub"): "Urlaubsgrenze der Beispieltage mit dem Zusatzurlaub des Profils",
    ("stempel", "regeln"): "Regeln für gestempelte Zeiten",
    ("stempel", "zeit"): "Uhrzeiten lesen und schreiben",
}
WARTEND = re.compile(r"wartet auf Runde \d", re.IGNORECASE)
ERWARTET_ROT = "expectedFailure"

# ---- JavaScript lesen (Näherung ohne Parser) ----
ZEILENENDE = "\n"
OEFFNER, SCHLIESSER = "([{", ")]}"
DEKLARATIONEN = ("const", "let", "var")
ZEICHEN_VOR_REGEX = set("(,=:[!&|?{};+-*%<>~^")
WOERTER_VOR_REGEX = {"return", "typeof", "case", "do", "else", "in", "of", "new", "delete", "void", "throw", "instanceof", "yield", "await"}
SCHLUESSELWOERTER = WOERTER_VOR_REGEX | {"if", "for", "while", "switch", "catch", "function", "class", "const", "let", "var", "async",
                                         "try", "finally", "break", "continue", "this", "true", "false", "null", "undefined", "super"}
# Zeilen in Spalte 0, die die Anweisung davor fortsetzen: Mit diesen Zeichen und Wörtern beginnt keine Anweisung.
FORTSETZUNG_ZEICHEN = set(".?:*,=<>&|)]")
FORTSETZUNG_WOERTER = {"else", "catch", "finally"}
ASI_ZEICHEN = set("([+-/`")                  # beginnt damit eine Zeile ohne `;` davor, setzt sie die vorige fort
SOFORT_RUECKRUFE = {"map", "forEach", "filter", "reduce", "some", "every", "find", "findIndex", "flatMap", "sort"}
METHODEN_VORWORT = {"async", "get", "set", "static"}
GLOBALE_OBJEKTE = {"window", "globalThis", "self", "AKTIONEN"}     # über sie erreicht ein Skript Namen anderer Skripte
WORT = re.compile(r"(?:[^\W\d]|\$)[\w$]*|\d[\w.]*")
TOKEN = re.compile(r"(?:[^\W\d]|\$)[\w$]*|\d[\w.]*|=>|\.\.\.|\?\.(?!\d)|\S")


@dataclass
class Block:
    """Ein Block der obersten Ebene: erste Zeile (ab 1), deklarierte Namen (leer bei einer Anweisung), Wörter ohne Strings und Kommentare."""
    zeile: int
    namen: tuple
    woerter: tuple


def _regex_ende(text, i):
    """Ende eines Regex-Literals ab `/` an Stelle i (mit Zeichenklassen und Flags) oder None, wenn es keins ist."""
    j, klasse = i + 1, False
    while j < len(text) and text[j] != ZEILENENDE:
        if text[j] == "\\":
            j += 2
            continue
        if text[j] == "/" and not klasse:
            j += 1
            while j < len(text) and text[j].isalpha():
                j += 1
            return j
        if text[j] == "[":
            klasse = True
        elif text[j] == "]":
            klasse = False
        j += 1
    return None


def _string_ende(text, i):
    """Ende eines Strings in ' oder " ab Stelle i (mit Escapes); bricht am Zeilenende ab."""
    j = i + 1
    while j < len(text) and text[j] not in (text[i], ZEILENENDE):
        j += 2 if text[j] == "\\" else 1
    return min(j + 1, len(text))


def maskieren(text):
    """Ersetzt Strings, Template-Text (samt `${` und `}`), Regex-Literale und Kommentare durch Leerzeichen; Zeilenenden bleiben.

    Rückgabe: (Maske gleicher Länge, je Zeile True, wenn sie auf oberster Ebene beginnt: Tiefe 0, nicht in Template oder Kommentar).
    """
    maske, rahmen, neutral = list(text), [["code", 0]], [True]   # Rahmen: code / tpl (Template-Text) / ausdruck (Code in ${…}, offene {)
    tiefe, vorher, i = 0, "", 0

    def leeren(von, bis):
        """Maskiert text[von:bis]; ein Zeilenende darin beginnt eine Zeile, die nicht neutral ist."""
        for k in range(von, min(bis, len(text))):
            if text[k] == ZEILENENDE:
                neutral.append(False)
            elif text[k] != "\r":
                maske[k] = " "

    while i < len(text):
        zeichen, oben = text[i], rahmen[-1]
        ende = i + 1
        if oben[0] == "tpl":
            if zeichen == "`":
                rahmen.pop()
                vorher = "wert"
            elif text.startswith("${", i):
                rahmen.append(["ausdruck", 0])
                vorher, ende = "(", i + 2
            elif zeichen == "\\":
                ende = i + 2
            leeren(i, ende)
        elif zeichen == ZEILENENDE:
            neutral.append(len(rahmen) == 1 and tiefe == 0)
        elif zeichen in " \t\r":
            pass
        elif text.startswith(("++", "--"), i):
            vorher, ende = "wert", i + 2         # nach Postfix `i++` teilt `/`
        elif text.startswith("//", i):
            ende = text.find(ZEILENENDE, i)
            ende = len(text) if ende < 0 else ende
            leeren(i, ende)
        elif text.startswith("/*", i):
            ende = text.find("*/", i + 2)
            ende = len(text) if ende < 0 else ende + 2
            leeren(i, ende)
        elif zeichen in "\"'":
            ende = _string_ende(text, i)
            leeren(i, ende)
            vorher = "wert"
        elif zeichen == "`":
            rahmen.append(["tpl"])
            leeren(i, ende)
        elif zeichen == "/" and (vorher == "" or vorher in ZEICHEN_VOR_REGEX or vorher in WOERTER_VOR_REGEX) and _regex_ende(text, i):
            ende = _regex_ende(text, i)
            leeren(i, ende)
            vorher = "wert"
        elif zeichen == "}" and oben[0] == "ausdruck" and oben[1] == 0:
            rahmen.pop()
            leeren(i, ende)
        elif zeichen in OEFFNER or zeichen in SCHLIESSER:
            richtung = 1 if zeichen in OEFFNER else -1
            tiefe += richtung
            if zeichen in "{}":
                oben[1] += richtung
            vorher = zeichen
        else:
            wort = WORT.match(text, i)
            ende = wort.end() if wort else i + 1
            vorher = text[i:ende]
        i = ende
    return "".join(maske), neutral


def _setzt_fort(zeile, vorige_code):
    """True, wenn die Zeile (Spalte 0) die Anweisung davor fortsetzt; `vorige_code` ist die letzte Code-Zeile davor (maskiert)."""
    erstes = WORT.match(zeile)
    if zeile[0] in FORTSETZUNG_ZEICHEN or (erstes and erstes.group() in FORTSETZUNG_WOERTER):
        return True
    return zeile[0] in ASI_ZEICHEN and not vorige_code.endswith(";")


def _ist_blockanfang(zeile, neutral, vorige_code):
    """True, wenn mit der Zeile ein Block beginnt: Code in Spalte 0 auf oberster Ebene, kein Kommentar, kein "use strict", keine Fortsetzung."""
    return (neutral and zeile[:1] not in ("", " ", "\t", "\r") and not zeile.startswith(("//", "/*"))
            and zeile.rstrip() != STRENG and not _setzt_fort(zeile, vorige_code))


def bloecke(text):
    """Zerlegt JavaScript in Blöcke der obersten Ebene; was vor dem ersten Block steht (Kopf), gehört zu keinem."""
    maske, neutral = maskieren(text)
    zeilen, masken = text.split(ZEILENENDE), maske.split(ZEILENENDE)
    anfaenge, vorige = [], ""
    for nr, zeile in enumerate(zeilen):
        if _ist_blockanfang(zeile, neutral[nr], vorige):
            anfaenge.append(nr)
        vorige = masken[nr].rstrip() or vorige
    grenzen = anfaenge + [len(zeilen)]
    liste = []
    for von, bis in zip(grenzen, grenzen[1:]):
        woerter = tuple(w for m in masken[von:bis] for w in TOKEN.findall(m))
        liste.append(Block(von + 1, _deklariert(woerter), woerter))
    return liste


def _deklariert(woerter):
    """Namen, die ein Block auf oberster Ebene deklariert; leer, wenn er eine Anweisung ist."""
    if woerter and woerter[0] in DEKLARATIONEN:
        return tuple(_deklarator_namen(woerter, 0))
    for art in (("async", "function"), ("function",), ("class",)):
        if woerter[:len(art)] == art:
            k = len(art) + (woerter[len(art):len(art) + 1] == ("*",))
            return (woerter[k],)
    return ()


def _ist_name(wort):
    """True für einen Bezeichner (kein Zeichen, keine Zahl)."""
    return bool(WORT.fullmatch(wort)) and not wort[0].isdigit()


def _gruppe_ende(woerter, k):
    """Index hinter der Klammergruppe, die bei woerter[k] öffnet (k selbst, wenn dort keine öffnet)."""
    if k >= len(woerter) or woerter[k] not in OEFFNER:
        return k
    tiefe = 0
    for j in range(k, len(woerter)):
        tiefe += (woerter[j] in OEFFNER) - (woerter[j] in SCHLIESSER)
        if tiefe == 0:
            return j + 1
    return len(woerter)


def _ausdruck_ende(woerter, k):
    """Index des ersten `,`, `;` oder einer schließenden Klammer auf Tiefe 0 ab k (Ende eines Ausdrucks)."""
    tiefe = 0
    while k < len(woerter):
        if tiefe == 0 and (woerter[k] in SCHLIESSER or woerter[k] in (",", ";")):
            return k
        tiefe += (woerter[k] in OEFFNER) - (woerter[k] in SCHLIESSER)
        k += 1
    return k


def _deklarator_namen(woerter, k):
    """Namen einer const/let/var-Deklaration, deren Schlüsselwort bei k steht (auch `const a = 1, b = 2` und `const {a, b} = …`)."""
    namen, k = [], k + 1
    while k < len(woerter):
        if woerter[k] in ("[", "{"):
            ende = _gruppe_ende(woerter, k)
            namen += sorted(_klammer_namen(woerter, k))
            k = ende
        else:
            namen += [woerter[k]] if _ist_name(woerter[k]) else []
            k += 1
        if k < len(woerter) and woerter[k] == "=":
            k = _ausdruck_ende(woerter, k + 1)
        if k >= len(woerter) or woerter[k] != ",":
            return namen
        k += 1
    return namen


def _klammer_namen(woerter, k):
    """Namen, die die Klammergruppe ab k (Parameterliste) bindet; Schlüssel vor `:` und Standardwerte nach `=` zählen nicht."""
    ende, namen, j = _gruppe_ende(woerter, k), set(), k + 1
    while j < ende - 1:
        if woerter[j] == "=":
            j = _ausdruck_ende(woerter, j + 1)
            continue
        if _ist_name(woerter[j]) and woerter[j + 1] != ":":
            namen.add(woerter[j])
        j += 1
    return namen


def _pfeil_parameter(woerter, k):
    """Parameter der Pfeilfunktion, deren `=>` bei k steht."""
    if k and woerter[k - 1] == ")":
        tiefe = 0
        for j in range(k - 1, -1, -1):
            tiefe += (woerter[j] in SCHLIESSER) - (woerter[j] in OEFFNER)
            if tiefe == 0:
                return _klammer_namen(woerter, j)
        return set()
    return {woerter[k - 1]} if k and _ist_name(woerter[k - 1]) else set()


def _ist_methode(woerter, k, davor):
    """True, wenn bei k eine Methode in Kurzschreibweise beginnt: `{ name(…) {` oder `, name(…) {`."""
    wort = woerter[k]
    if not _ist_name(wort) or wort in SCHLUESSELWOERTER or davor not in ("{", ",") and davor not in METHODEN_VORWORT:
        return False
    ende = _gruppe_ende(woerter, k + 1)
    return k + 1 < len(woerter) and woerter[k + 1] == "(" and ende < len(woerter) and woerter[ende] == "{"


def _lokale_namen(woerter, eigene):
    """Namen, die ein Block innen bindet (Parameter, innere const/let/var, catch, innere Funktionen), ohne die eigenen Namen.

    shortcut: gilt für den ganzen Block statt je Gültigkeitsbereich; reicht, solange kein Block einen globalen Namen innen verdeckt
    und an anderer Stelle desselben Blocks global meint (dann echte Bereiche verfolgen).
    """
    lokal = set()
    for k, wort in enumerate(woerter):
        if wort in DEKLARATIONEN:
            lokal.update(_deklarator_namen(woerter, k))
        elif wort == "function":
            j = k + 1 + (woerter[k + 1:k + 2] == ("*",))
            if j < len(woerter) and _ist_name(woerter[j]):
                lokal.add(woerter[j])
                j += 1
            lokal.update(_klammer_namen(woerter, j))
        elif wort == "=>":
            lokal.update(_pfeil_parameter(woerter, k))
        elif wort == "catch" or _ist_methode(woerter, k, woerter[k - 1] if k else ""):
            lokal.update(_klammer_namen(woerter, k + 1))
    return lokal - set(eigene)


def _parameter_entfernen(aus):
    """Nimmt die Parameter einer Pfeilfunktion (und ein `async` davor) vom Ende der Ausgabe."""
    if aus and aus[-1] == ")":
        tiefe = 0
        while aus:
            tiefe += (aus[-1] in SCHLIESSER) - (aus[-1] in OEFFNER)
            aus.pop()
            if tiefe == 0:
                break
    elif aus and _ist_name(aus[-1]):
        aus.pop()
    if aus and aus[-1] == "async":
        aus.pop()


def _laeuft_sofort(aus, woerter, ende):
    """True, wenn eine Funktion gleich läuft: Rückruf von map/forEach & Co., Ausführer von `new Promise(…)` oder sofort aufgerufen `(…)()`.

    `aus` endet vor der Funktion (ohne ihre Parameter), `ende` ist der Index hinter ihrem Rumpf.
    """
    if not aus or aus[-1] != "(":
        return False
    davor, vorvor = (aus[-2] if len(aus) > 1 else ""), (aus[-3] if len(aus) > 2 else "")
    if davor in SOFORT_RUECKRUFE and vorvor in (".", "?.") or (davor, vorvor) == ("Promise", "new"):
        return True
    aufruf_klammer = (_ist_name(davor) and davor not in WOERTER_VOR_REGEX) or (davor != "" and davor in SCHLIESSER)
    return not aufruf_klammer and tuple(woerter[ende:ende + 2]) == (")", "(")


def _ohne_rumpf(woerter):
    """Die Wörter, die beim Laden laufen: ohne Rümpfe und Parameter von Funktionen, Pfeilfunktionen und Methoden, die nicht sofort laufen."""
    aus, k = [], 0
    while k < len(woerter):
        wort = woerter[k]
        if wort == "function":
            if aus and aus[-1] == "async":
                aus.pop()
            k += 1 + (woerter[k + 1:k + 2] == ("*",))
            k += k < len(woerter) and _ist_name(woerter[k])
            rumpf = _gruppe_ende(woerter, k)
            ende = _gruppe_ende(woerter, rumpf)
            k = rumpf if _laeuft_sofort(aus, woerter, ende) else ende
        elif wort == "=>":
            _parameter_entfernen(aus)
            k += 1
            ende = _gruppe_ende(woerter, k) if woerter[k:k + 1] == ("{",) else _ausdruck_ende(woerter, k)
            if not _laeuft_sofort(aus, woerter, ende):
                k = ende
        elif _ist_methode(woerter, k, woerter[k - 1] if k else ""):
            if aus and aus[-1] in METHODEN_VORWORT:
                aus.pop()
            k = _gruppe_ende(woerter, _gruppe_ende(woerter, k + 1))
        else:
            aus.append(wort)
            k += 1
    return aus


def _genutzt(woerter, bekannt):
    """Bekannte Namen, die als Bezeichner vorkommen; Eigenschaften nach `.` und Objekt-Schlüssel vor `:` zählen nicht."""
    genutzt = set()
    for k, wort in enumerate(woerter):
        davor = woerter[k - 1] if k else ""
        danach = woerter[k + 1] if k + 1 < len(woerter) else ""
        if wort in bekannt and davor not in (".", "?.") and not (davor in ("{", ",") and danach == ":"):
            genutzt.add(wort)
    return genutzt


def _ueber_objekt(woerter, bekannt):
    """Bekannte Namen als Eigenschaft eines globalen Objekts (`window.name`, `AKTIONEN?.name`); lokale Namen verdecken sie nicht."""
    return {woerter[k + 2] for k in range(len(woerter) - 2)
            if woerter[k] in GLOBALE_OBJEKTE and woerter[k + 1] in (".", "?.") and woerter[k + 2] in bekannt
            and (k == 0 or woerter[k - 1] not in (".", "?."))}


def nutzung(block, bekannt):
    """Namen aus `bekannt`, die der Block irgendwo nutzt (auch in Rümpfen und über globale Objekte), ohne eigene und innen gebundene."""
    direkt = _genutzt(block.woerter, bekannt) - set(block.namen) - _lokale_namen(block.woerter, block.namen)
    return direkt | _ueber_objekt(block.woerter, bekannt)


def ladezeit_nutzung(block, bekannt):
    """Namen aus `bekannt`, die der Block beim Laden braucht (ohne Funktionsrümpfe, die erst später laufen)."""
    return _genutzt(_ohne_rumpf(block.woerter), bekannt) - set(block.namen) - _lokale_namen(block.woerter, block.namen)


# ---- Dateien der Oberfläche ----

def liste(web):
    """Skripte und Stil-Dateien aus index.html in Ladereihenfolge, mit demselben Ausdruck wie der Bau (eine Dateiliste, Teamplan B5)."""
    html = Path(web, INDEX).read_text(encoding="utf-8")
    return web_bauen.SKRIPT.findall(html), web_bauen.STIL.findall(html)


def dienst_liste(web):
    """Die feste Liste DATEIEN aus sw.js (sw.js kann index.html nicht lesen)."""
    treffer = DIENST_LISTE.search(Path(web, DIENST_SKRIPT).read_text(encoding="utf-8"))
    return TEXT.findall(treffer.group(1)) if treffer else []


def skripte_lesen(web):
    """Text je vorhandenem Skript aus index.html, in Ladereihenfolge."""
    return {d: Path(web, d).read_text(encoding="utf-8") for d in liste(web)[0] if Path(web, d).is_file()}


def seite_von(datei):
    """Seite einer Datei unter seiten/: Stamm vor dem ersten Unterstrich (seiten/hilfe_texte.js -> hilfe); sonst None."""
    return Path(datei).stem.split("_")[0] if datei.startswith(SEITEN_ORDNER) else None


def _namen_orte(dateien):
    """Je Name seine Deklarationen (Stelle in der Ladereihenfolge, Block-Nr, Datei, Zeile) und die Blöcke je Datei."""
    orte, je_datei = defaultdict(list), {}
    for rang, (datei, text) in enumerate(dateien.items()):
        je_datei[datei] = bloecke(text)
        for nr, block in enumerate(je_datei[datei]):
            for name in block.namen:
                orte[name].append((rang, nr, datei, block.zeile))
    return orte, je_datei


def befunde_listen(web):
    """index.html nennt mindestens ein Skript, jedes nur einmal, und jede Datei gibt es; sw.js hält die zwei Bündel bereit (der Dienst baut sie
    aus der Liste in index.html) und außer der Vorab-Prüfung keine Einzeldatei, die sonst beim Einrichten jede für sich geladen würde."""
    skripte, stile = liste(web)
    index = skripte + stile
    dienst = {d for d in dienst_liste(web) if d.endswith(ENDUNGEN)}
    befunde = [] if skripte else ["index.html nennt kein Skript"]
    befunde += [f"doppelt in index.html: {d}" for d in sorted(set(index)) if index.count(d) > 1]
    befunde += [f"fehlt im Ordner: {d}" for d in sorted(set(index)) if not Path(web, d).is_file()]
    befunde += [f"Bündel fehlt in sw.js: {d}" for d in buendel.NAMEN if d not in dienst]
    erlaubt = set(buendel.NAMEN) | {buendel.VORAB_DATEI}            # die Vorab-Prüfung steht absichtlich außerhalb des Bündels und offline mit
    return befunde + [f"Einzeldatei in sw.js statt im Bündel: {d}" for d in sorted(dienst - erlaubt)]


def befunde_ungelistet(web):
    """Jede .js und .css unter web (rekursiv, außer dem Dienst-Skript) steht in index.html und damit im Bündel; die Vorab-Prüfung steht dort außerhalb davon."""
    skripte, stile = liste(web)
    index = set(skripte + stile + [web_bauen.buendel.VORAB_DATEI])
    dateien = sorted(p.relative_to(web).as_posix() for p in Path(web).rglob("*") if p.suffix in ENDUNGEN and p.is_file())
    befunde = []
    for datei in (d for d in dateien if d != DIENST_SKRIPT):
        befunde += [f"nicht in index.html: {datei}"] if datei not in index else []
    return befunde


def befunde_kopf(web):
    """Jedes Skript aus index.html und das Dienst-Skript beginnen mit "use strict"; und der Urheberzeile darunter."""
    befunde = []
    for datei in liste(web)[0] + [DIENST_SKRIPT]:
        if Path(web, datei).is_file():
            zeilen = Path(web, datei).read_text(encoding="utf-8").splitlines()[:2] + ["", ""]
            if zeilen[0] != STRENG or URHEBER not in zeilen[1]:
                befunde.append(f"{datei}: Zeile 1 muss {STRENG} sein, Zeile 2 den Urheberhinweis „{URHEBER}“ tragen")
    return befunde


def befunde_doppelte_namen(web):
    """Jeder Name auf oberster Ebene ist über alle Skripte nur einmal deklariert (klassische Skripte teilen sich den globalen Bereich)."""
    orte, _je_datei = _namen_orte(skripte_lesen(web))
    return [f"doppelt: {name} in {', '.join(f'{d} Zeile {z}' for _r, _n, d, z in stellen)}"
            for name, stellen in sorted(orte.items()) if len(stellen) > 1]


def befunde_anweisungen(web):
    """Außerhalb der Grundlage stehen auf oberster Ebene nur Deklarationen, keine Anweisung, die beim Laden läuft."""
    return [f"{datei} Zeile {block.zeile}: Anweisung beim Laden außerhalb der Grundlage"
            for datei, text in skripte_lesen(web).items() if datei not in GRUNDLAGE
            for block in bloecke(text) if not block.namen]


def befunde_ladereihenfolge(web):
    """R4: Was beim Laden läuft, nutzt nur Namen aus früher geladenen Skripten oder aus derselben Datei weiter oben.

    shortcut: prüft nur direkt genutzte Namen, nicht was eine beim Laden aufgerufene Funktion in ihrem Rumpf nutzt;
    den Rest sieht die Design-Prüfung im Browser als Konsolenfehler.
    """
    orte, je_datei = _namen_orte(skripte_lesen(web))
    befunde = []
    for rang, (datei, bloecke_) in enumerate(je_datei.items()):
        for nr, block in enumerate(bloecke_):
            for name in sorted(ladezeit_nutzung(block, orte)):
                rang_dort, nr_dort, ort, zeile = orte[name][0]
                if (rang_dort, nr_dort) > (rang, nr):
                    befunde.append(f"R4 {datei} Zeile {block.zeile}: nutzt beim Laden {name}, deklariert erst in {ort} Zeile {zeile}")
    return befunde


def befunde_seiten(web):
    """Keine Seite nutzt einen Namen, den eine andere Seite deklariert (Seite = Stamm vor dem ersten `_`); Grundlage und bausteine/ sind frei.

    shortcut: dynamische Namen (globalThis[…]) und Bezüge über Zeichenketten (kl("…"), data-klick) sieht der Wächter nicht,
    bei Bedarf Laufzeitprüfung im Browser.
    """
    if not any(seite_von(d) for d in liste(web)[0]):
        return ["index.html nennt keine Seite unter seiten/"]
    orte, je_datei = _namen_orte(skripte_lesen(web))
    befunde = []
    for datei in (d for d in je_datei if seite_von(d)):
        for block in je_datei[datei]:
            for name in sorted(nutzung(block, orte)):
                fremd = sorted({ort for _r, _n, ort, _z in orte[name] if seite_von(ort) not in (None, seite_von(datei))})
                befunde += [f"Seite {datei} Zeile {block.zeile}: nutzt {name} aus {ort}" for ort in fremd]
    return befunde


def befunde_anbindung(web, anbindung=web_bauen.ANBINDUNG):
    """Kein Pfad direkt unter web trägt den Namen einer Datei der Anbindung; der Bau legt sie flach daneben (seiten/start.js ist erlaubt)."""
    return [f"{name} hat den Namen einer Datei der Anbindung (web_bauen.ANBINDUNG)" for name in anbindung if Path(web, name).exists()]


# ---- Python-Code ----

def importe(pfad, paket):
    """Ziel-Module aller Importe einer Python-Datei, auch in Funktionen; relative Importe gegen `paket` aufgelöst ("" = flach in app/)."""
    ziele = []
    for knoten in ast.walk(ast.parse(Path(pfad).read_text(encoding="utf-8"))):
        if isinstance(knoten, ast.Import):
            ziele += [a.name for a in knoten.names]
        elif isinstance(knoten, ast.ImportFrom):
            basis = paket.split(".")[:len(paket.split(".")) - knoten.level + 1] if paket and knoten.level else []
            modul = ".".join(basis + ([knoten.module] if knoten.module else []))
            ziele += [f"{modul}.{a.name}".lstrip(".") for a in knoten.names] if modul in ("",) + PAKETE else [modul]
    return ziele


def _paket(pfad, app):
    """Paket einer Datei unter app (Ordner mit Punkten), "" für Dateien direkt in app."""
    return ".".join(Path(pfad).relative_to(app).parent.parts)


def befunde_routen(app):
    """Keine Routen-Datei (routen_*, eingabe, anschluesse, kopplung, ziele oder alles in app/routen/) importiert server.

    shortcut: sieht nur import-Anweisungen, nicht importlib.import_module("server") oder sys.modules["server"]; bei solchen Funden erweitern.
    """
    dateien = [p for p in sorted(Path(app).rglob("*.py")) if p.parent.name == ROUTEN or ROUTEN_DATEI.fullmatch(p.stem)]
    if not dateien:
        return ["keine Routen-Datei gefunden"]
    return sorted(f"{p.relative_to(app).as_posix()} importiert {SERVER}" for p in dateien
                  if any(z.split(".")[0] == SERVER for z in importe(p, _paket(p, app))))


def _schicht_befunde(pfad, app, schicht):
    """Verbotene Importe einer Datei der Schicht und Kanten zwischen kern und daten, die nicht in ERLAUBTE_KANTEN stehen."""
    name = pfad.relative_to(app).as_posix()
    befunde = []
    for ziel in sorted(set(importe(pfad, _paket(pfad, app)))):
        teile = ziel.split(".")
        if teile[0] in NIE[schicht]:
            befunde.append(f"{name} importiert {ziel}")
        elif {schicht, teile[0]} == {KERN, DATEN} and (pfad.stem, teile[-1]) not in ERLAUBTE_KANTEN:
            befunde.append(f"{name} importiert {ziel}: neue Kante {pfad.stem} -> {teile[-1]}, in ERLAUBTE_KANTEN mit Grund eintragen")
    return befunde


def befunde_schichten(app):
    """kern, daten und ausgabe importieren nie routen oder server, kern und daten nie ausgabe; kern <-> daten nur über ERLAUBTE_KANTEN."""
    befunde = [f"Ordner fehlt: {s}" for s in SCHICHTEN if not Path(app, s).is_dir()]
    for schicht in (s for s in SCHICHTEN if Path(app, s).is_dir()):
        for pfad in sorted(Path(app, schicht).rglob("*.py")):
            befunde += _schicht_befunde(pfad, Path(app), schicht)
    return sorted(befunde)


def befunde_wartende_skips(tests):
    """Kein Text „wartet auf Runde <Nummer>“ mehr in den Tests (Skip-Grund oder Konstante, Teamplan 0.3) und kein expectedFailure."""
    funde = []
    for pfad in sorted(Path(tests).rglob("*.py")):
        for knoten in ast.walk(ast.parse(pfad.read_text(encoding="utf-8"))):
            if isinstance(knoten, ast.Constant) and isinstance(knoten.value, str) and WARTEND.match(knoten.value):
                funde.append((pfad.relative_to(tests).as_posix(), knoten.lineno, knoten.value))
            elif ERWARTET_ROT in (getattr(knoten, "attr", None), getattr(knoten, "id", None)):
                funde.append((pfad.relative_to(tests).as_posix(), knoten.lineno, ERWARTET_ROT))
    return [f"{datei} Zeile {zeile}: {text}" for datei, zeile, text in sorted(funde)]


# ---- Proben: erfundene Mini-Bäume ----

KOPF = '"use strict";\n// Probe. Erstellt mit Unterstützung von KI (Claude, Anthropic).\n'
MINI_INDEX = """<!doctype html>
<link rel="manifest" href="manifest.webmanifest">
<link rel="stylesheet" href="grundlage.css">
<link rel="stylesheet" href="seiten/monat.css">
<script src="grundlage.js"></script>
<script src="bausteine/blatt.js"></script>
<script src="seiten/start.js"></script>
<script src="seiten/monat.js"></script>
<script src="seiten/hilfe_texte.js"></script>
<script src="seiten/hilfe.js"></script>
<script src="anlauf.js"></script>
"""
MINI_LISTE = '"", "buendel.js", "buendel.css", "icon.svg"'
MINI_WEB = {
    "index.html": MINI_INDEX,
    "sw.js": KOPF + f"const DATEIEN = [{MINI_LISTE}];\nconst LAGER = \"probe\";\n",
    "grundlage.css": "body{}\n",
    "seiten/monat.css": ".monat{}\n",
    "grundlage.js": KOPF + ("const SEITEN = {};\n"
                            "function esc(t) { return String(t); }\n"
                            "const LISTE = [1, 2].map(x => esc(x));\n"
                            "function zeigen(s) {\n  return (SEITEN[s] || seiteHilfe)();\n}\n"),
    "bausteine/blatt.js": KOPF + "function blatt(html) {\n  return esc(html);\n}\n",
    "seiten/start.js": KOPF + "function seiteStart() {\n  return blatt(\"Start\");\n}\n",
    "seiten/monat.js": KOPF + ("// Seite Monat\n"
                               "const MONAT_TITEL = \"seiteHilfe ist hier nur ein Wort\";\n"
                               "function seiteMonat() {\n  return `<p>${blatt(esc(MONAT_TITEL))}</p>`;\n}\n"),
    "seiten/hilfe_texte.js": KOPF + "const TEXT = \"einfach\";\n",
    "seiten/hilfe.js": KOPF + "function seiteHilfe() {\n  return blatt(TEXT);\n}\n",
    "anlauf.js": KOPF + "SEITEN.start = seiteStart;\nSEITEN.monat = seiteMonat;\nSEITEN.hilfe = seiteHilfe;\nzeigen(\"start\");\n",
}

MINI_APP = {
    "server.py": "import routen_zeiten\nfrom kern import bericht\n",
    "routen_zeiten.py": "import eingabe\nfrom kern import regeln\n",
    "eingabe.py": "import json\n",
    "routen/__init__.py": "",
    "routen/routen_bericht.py": "from kern import bericht\nfrom ausgabe import pdf\n",
    "kern/__init__.py": "",
    "kern/regeln.py": "from daten import konfig\n",
    "kern/urlaub.py": "from . import regeln\n",
    "kern/bericht.py": "from daten import db\nfrom .regeln import WT\n",
    "daten/__init__.py": "",
    "daten/konfig.py": "import json\n",
    "daten/db.py": "from kern import regeln, urlaub\nfrom . import konfig\n",
    "ausgabe/__init__.py": "",
    "ausgabe/pdf.py": "from kern import bericht\nfrom daten import db\n",
}

MINI_TESTS = {
    "test_a.py": ('import unittest\n\n\nclass A(unittest.TestCase):\n    @unittest.skip("ohne Netz")\n    def test_a(self):\n'
                  '        self.skipTest("wartet auf Runde")\n'),
}


def baum(ordner, dateien):
    """Legt die Dateien (Pfad mit / -> Text) im Ordner an und gibt den Ordner zurück."""
    for name, text in dateien.items():
        pfad = Path(ordner, *name.split("/"))
        pfad.parent.mkdir(parents=True, exist_ok=True)
        pfad.write_text(text, encoding="utf-8", newline="\n")
    return ordner


def mit(grund, **aenderungen):
    """Kopie eines Mini-Baums mit geänderten Dateien; Schlüssel mit __ statt / und _js statt .js (seiten__monat_js), None löscht."""
    neu = dict(grund)
    for schluessel, text in aenderungen.items():
        stamm, endung = schluessel.rsplit("_", 1)
        name = stamm.replace("__", "/") + "." + endung
        if text is None:
            neu.pop(name)
        else:
            neu[name] = text
    return neu


class Probe(unittest.TestCase):
    """Rahmen für die Proben: jede Prüfung läuft auf einem frischen Mini-Baum im Temp-Ordner."""

    def befunde(self, pruefung, dateien):
        """Befunde der Prüfung auf dem Mini-Baum `dateien`."""
        with tempfile.TemporaryDirectory() as ordner:
            return pruefung(baum(ordner, dateien))


class ProbenOberflaeche(Probe):
    """Jede Prüfung der Oberfläche schweigt beim sauberen Mini-Baum und meldet genau den eingebauten Verstoß."""

    def test_sauberer_baum_ohne_befund(self):
        """Jede Prüfung der Oberfläche meldet beim sauberen Mini-Baum nichts."""
        for pruefung in (befunde_listen, befunde_ungelistet, befunde_kopf, befunde_doppelte_namen, befunde_anweisungen,
                         befunde_ladereihenfolge, befunde_seiten, befunde_anbindung):
            with self.subTest(pruefung=pruefung.__name__):
                self.assertEqual(self.befunde(pruefung, MINI_WEB), [])

    def test_listen_weichen_ab(self):
        """sw.js nennt eine Einzeldatei statt eines Bündels: je Abweichung ein Befund."""
        sw = MINI_WEB["sw.js"].replace(', "buendel.css"', ', "seiten/monat.css"')
        self.assertEqual(self.befunde(befunde_listen, mit(MINI_WEB, sw_js=sw)),
                         ["Bündel fehlt in sw.js: buendel.css", "Einzeldatei in sw.js statt im Bündel: seiten/monat.css"])

    def test_liste_nennt_fehlende_oder_doppelte_datei(self):
        """Eine Datei steht doppelt in index.html, eine andere fehlt im Ordner: je ein Befund."""
        index = MINI_INDEX + '<script src="seiten/monat.js"></script>\n'
        self.assertEqual(self.befunde(befunde_listen, mit(MINI_WEB, index_html=index, seiten__start_js=None)),
                         ["doppelt in index.html: seiten/monat.js", "fehlt im Ordner: seiten/start.js"])

    def test_liste_ohne_skript_ist_ein_befund(self):
        """index.html ohne Skript ist ein Befund, damit die Prüfung nicht leer durchläuft."""
        index = "\n".join(z for z in MINI_INDEX.splitlines() if "<script" not in z)
        self.assertIn("index.html nennt kein Skript", self.befunde(befunde_listen, mit(MINI_WEB, index_html=index)))

    def test_datei_fehlt_in_beiden_listen(self):
        """Eine .js und eine .css im Unterordner stehen nicht in index.html: je Datei ein Befund."""
        self.assertEqual(self.befunde(befunde_ungelistet, mit(MINI_WEB, seiten__woche_js=KOPF, bausteine__blatt_css="a{}\n")),
                         ["nicht in index.html: bausteine/blatt.css", "nicht in index.html: seiten/woche.js"])

    def test_kopf_fehlt(self):
        """Ohne "use strict" oder ohne Urheberhinweis meldet die Prüfung die Datei."""
        ohne_streng = MINI_WEB["seiten/monat.js"].replace('"use strict";\n', "")
        ohne_urheber = MINI_WEB["sw.js"].replace("Erstellt mit Unterstützung von KI (Claude, Anthropic)", "Claude")
        regel = 'Zeile 1 muss "use strict"; sein, Zeile 2 den Urheberhinweis „Erstellt mit Unterstützung von KI (Claude, Anthropic)“ tragen'
        self.assertEqual(self.befunde(befunde_kopf, mit(MINI_WEB, seiten__monat_js=ohne_streng, sw_js=ohne_urheber)),
                         [f"seiten/monat.js: {regel}", f"sw.js: {regel}"])

    def test_name_doppelt(self):
        """Ein Name ist in zwei Skripten deklariert: ein Befund mit beiden Stellen."""
        hilfe = MINI_WEB["seiten/hilfe.js"] + "let LISTE = 1;\n"
        self.assertEqual(self.befunde(befunde_doppelte_namen, mit(MINI_WEB, seiten__hilfe_js=hilfe)),
                         ["doppelt: LISTE in grundlage.js Zeile 5, seiten/hilfe.js Zeile 6"])

    def test_anweisung_ausserhalb_der_grundlage(self):
        """Eine Anweisung auf oberster Ebene in bausteine/ ist ein Befund."""
        blatt = MINI_WEB["bausteine/blatt.js"] + "SEITEN.blatt = blatt;\n"
        self.assertEqual(self.befunde(befunde_anweisungen, mit(MINI_WEB, bausteine__blatt_js=blatt)),
                         ["bausteine/blatt.js Zeile 6: Anweisung beim Laden außerhalb der Grundlage"])

    def test_nutzung_vor_der_deklaration(self):
        """Die Grundlage nutzt beim Laden Namen aus später geladenen Skripten, auch im sofort laufenden Rückruf: je ein Befund."""
        grundlage = MINI_WEB["grundlage.js"] + "const START = seiteStart;\nconst VORHER = [1].map(x => blatt(x));\n"
        self.assertEqual(self.befunde(befunde_ladereihenfolge, mit(MINI_WEB, grundlage_js=grundlage)),
                         ["R4 grundlage.js Zeile 9: nutzt beim Laden seiteStart, deklariert erst in seiten/start.js Zeile 3",
                          "R4 grundlage.js Zeile 10: nutzt beim Laden blatt, deklariert erst in bausteine/blatt.js Zeile 3"])

    def test_nutzung_weiter_unten_in_derselben_datei(self):
        """Ein Name wird beim Laden vor seiner Deklaration in derselben Datei genutzt: ein Befund."""
        anlauf = KOPF + "const ZUERST = DANACH;\nconst DANACH = 1;\n"
        self.assertEqual(self.befunde(befunde_ladereihenfolge, mit(MINI_WEB, anlauf_js=anlauf)),
                         ["R4 anlauf.js Zeile 3: nutzt beim Laden DANACH, deklariert erst in anlauf.js Zeile 4"])

    def test_seite_greift_auf_andere_seite_zu(self):
        """Eine Seite ruft eine Funktion einer anderen Seite direkt auf: genau ein Befund."""
        monat = MINI_WEB["seiten/monat.js"] + "function weiter() {\n  return seiteHilfe();\n}\n"
        self.assertEqual(self.befunde(befunde_seiten, mit(MINI_WEB, seiten__monat_js=monat)),
                         ["Seite seiten/monat.js Zeile 8: nutzt seiteHilfe aus seiten/hilfe.js"])

    def test_seite_im_standardwert(self):
        """Ein Standardwert eines Parameters nennt eine Funktion einer anderen Seite: genau ein Befund, der Parameter selbst bleibt lokal."""
        monat = MINI_WEB["seiten/monat.js"] + "function weiter(f = seiteHilfe, { g = TEXT } = {}) {\n  return f(g);\n}\n"
        self.assertEqual(self.befunde(befunde_seiten, mit(MINI_WEB, seiten__monat_js=monat)),
                         ["Seite seiten/monat.js Zeile 8: nutzt TEXT aus seiten/hilfe_texte.js",
                          "Seite seiten/monat.js Zeile 8: nutzt seiteHilfe aus seiten/hilfe.js"])

    def test_seite_im_standardwert_einer_zerlegung(self):
        """Ein Standardwert in einer inneren Zerlegung (`const { a = … } = …`) nennt eine fremde Seite: genau ein Befund."""
        monat = MINI_WEB["seiten/monat.js"] + "function weiter(o) {\n  const { a = 1 || seiteHilfe } = o;\n  return a;\n}\n"
        self.assertEqual(self.befunde(befunde_seiten, mit(MINI_WEB, seiten__monat_js=monat)),
                         ["Seite seiten/monat.js Zeile 8: nutzt seiteHilfe aus seiten/hilfe.js"])

    def test_seite_ueber_globales_objekt(self):
        """Eine Seite erreicht eine fremde Seite über window, globalThis, self oder AKTIONEN: je Name ein Befund; Namen der Grundlage sind frei."""
        monat = MINI_WEB["seiten/monat.js"] + ("function weiter() {\n  window.seiteHilfe();\n  return AKTIONEN?.TEXT + globalThis.LISTE"
                                               " + self . seiteStart;\n}\n")
        self.assertEqual(self.befunde(befunde_seiten, mit(MINI_WEB, seiten__monat_js=monat)),
                         ["Seite seiten/monat.js Zeile 8: nutzt TEXT aus seiten/hilfe_texte.js",
                          "Seite seiten/monat.js Zeile 8: nutzt seiteHilfe aus seiten/hilfe.js",
                          "Seite seiten/monat.js Zeile 8: nutzt seiteStart aus seiten/start.js"])

    def test_ohne_seiten_ist_ein_befund(self):
        """index.html ohne Seite unter seiten/ ist ein Befund, damit die Prüfung nicht leer durchläuft."""
        index = "\n".join(z for z in MINI_INDEX.splitlines() if "<script" not in z or "seiten/" not in z)
        self.assertEqual(self.befunde(befunde_seiten, mit(MINI_WEB, index_html=index)), ["index.html nennt keine Seite unter seiten/"])

    def test_name_der_anbindung(self):
        """Dateien mit dem Namen einer Datei der Anbindung direkt unter web: je ein Befund."""
        self.assertEqual(self.befunde(befunde_anbindung, mit(MINI_WEB, start_js=KOPF, kern_js=KOPF)),
                         ["start.js hat den Namen einer Datei der Anbindung (web_bauen.ANBINDUNG)",
                          "kern.js hat den Namen einer Datei der Anbindung (web_bauen.ANBINDUNG)"])


class ProbenPython(Probe):
    """Routen, Schichten und wartende Skips: sauberer Mini-Baum ohne Befund, jeder eingebaute Verstoß wird gemeldet."""

    def test_sauberer_baum_ohne_befund(self):
        """Routen, Schichten und wartende Skips melden beim sauberen Mini-Baum nichts."""
        self.assertEqual(self.befunde(befunde_routen, MINI_APP), [])
        self.assertEqual(self.befunde(befunde_schichten, MINI_APP), [])
        self.assertEqual(self.befunde(befunde_wartende_skips, MINI_TESTS), [])

    def test_routen_importieren_server(self):
        """Routen-Dateien importieren server absolut, mit from und relativ: je ein Befund."""
        dateien = mit(MINI_APP, routen_zeiten_py="import server\n", routen__routen_bericht_py="from server import Handler\n",
                      routen__kopplung_py="from .. import server\n")
        self.assertEqual(self.befunde(befunde_routen, dateien),
                         ["routen/kopplung.py importiert server", "routen/routen_bericht.py importiert server", "routen_zeiten.py importiert server"])

    def test_ohne_routen_ist_ein_befund(self):
        """Ohne Routen-Datei ist das ein Befund, damit die Prüfung nicht leer durchläuft."""
        dateien = {n: t for n, t in MINI_APP.items() if "routen" not in n and n != "eingabe.py"}
        self.assertEqual(self.befunde(befunde_routen, dateien), ["keine Routen-Datei gefunden"])

    def test_schicht_verstoesse(self):
        """Verbotene Importe (auch in einer Funktion) und eine neue Kante kern -> daten: je ein Befund."""
        dateien = mit(MINI_APP, kern__bericht_py="from daten import db\n\n\ndef pdf_bauen():\n    from ausgabe import pdf\n",
                      daten__konfig_py="import server\n", ausgabe__pdf_py="from ..routen import routen_bericht\n",
                      kern__zeit_py="from daten import db\n")
        self.assertEqual(self.befunde(befunde_schichten, dateien),
                         ["ausgabe/pdf.py importiert routen.routen_bericht", "daten/konfig.py importiert server",
                          "kern/bericht.py importiert ausgabe.pdf",
                          "kern/zeit.py importiert daten.db: neue Kante zeit -> db, in ERLAUBTE_KANTEN mit Grund eintragen"])

    def test_ohne_schicht_ist_ein_befund(self):
        """Fehlt ein Schicht-Ordner, ist das ein Befund."""
        dateien = {n: t for n, t in MINI_APP.items() if not n.startswith("ausgabe/")}
        self.assertEqual(self.befunde(befunde_schichten, dateien), ["Ordner fehlt: ausgabe"])

    def test_wartende_skips(self):
        """Wartende Skip-Gründe (auch groß geschrieben), Konstanten und expectedFailure: je ein Befund."""
        dateien = mit(MINI_TESTS, test_b_py=('import unittest\nWARTET = "wartet auf Runde 2.5, Thema Y"\n\n\n'
                                             'class B(unittest.TestCase):\n    @unittest.skip("wartet auf Runde 2.4, Thema X")\n'
                                             '    def test_b(self):\n        pass\n\n'
                                             '    @unittest.skip("Wartet auf Runde 2.6")\n    def test_c(self):\n        pass\n\n'
                                             '    @unittest.expectedFailure\n    def test_d(self):\n        pass\n'))
        self.assertEqual(self.befunde(befunde_wartende_skips, dateien),
                         ["test_b.py Zeile 2: wartet auf Runde 2.5, Thema Y", "test_b.py Zeile 6: wartet auf Runde 2.4, Thema X",
                          "test_b.py Zeile 10: Wartet auf Runde 2.6", "test_b.py Zeile 14: expectedFailure"])


# ---- Wächter auf dem echten Stand ----

class WaechterOberflaeche(unittest.TestCase):
    """Der echte Stand unter app/web."""

    def test_index_und_dienst_skript_nennen_dieselben_dateien(self):
        """Auf dem echten Stand ist die Liste in index.html vollständig, und sw.js hält die Bündel bereit."""
        self.assertEqual(befunde_listen(WEB), [])

    def test_jedes_skript_hat_den_kopf(self):
        """Auf dem echten Stand beginnt jedes Skript mit "use strict" und dem Urheberhinweis."""
        self.assertEqual(befunde_kopf(WEB), [])

    def test_namen_auf_oberster_ebene_eindeutig(self):
        """Auf dem echten Stand ist jeder Name auf oberster Ebene nur einmal deklariert."""
        self.assertEqual(befunde_doppelte_namen(WEB), [])

    def test_kein_name_der_anbindung(self):
        """Auf dem echten Stand trägt keine Datei unter app/web den Namen einer Datei der Anbindung."""
        self.assertEqual(befunde_anbindung(WEB), [])

    def test_jede_datei_steht_in_index_und_dienst_skript(self):
        """Auf dem echten Stand steht jede .js und .css unter app/web in index.html."""
        self.assertEqual(befunde_ungelistet(WEB), [])

    def test_ladereihenfolge(self):
        """Auf dem echten Stand nutzt nichts beim Laden einen später deklarierten Namen (R4)."""
        self.assertEqual(befunde_ladereihenfolge(WEB), [])

    def test_anweisungen_nur_in_der_grundlage(self):
        """Auf dem echten Stand laufen Anweisungen beim Laden nur in der Grundlage."""
        self.assertEqual(befunde_anweisungen(WEB), [])

    def test_seiten_greifen_nicht_aufeinander_zu(self):
        """Auf dem echten Stand nutzt keine Seite einen Namen einer anderen Seite."""
        self.assertEqual(befunde_seiten(WEB), [])


class WaechterPython(unittest.TestCase):
    """Der echte Stand unter app und tests."""

    def test_routen_importieren_nie_server(self):
        """Auf dem echten Stand importiert keine Routen-Datei server."""
        self.assertEqual(befunde_routen(APP), [])

    def test_schichten(self):
        """Auf dem echten Stand halten kern, daten und ausgabe die Schichtregeln ein."""
        self.assertEqual(befunde_schichten(APP), [])

    def test_keine_wartenden_skips(self):
        """Nach Runde 2.9 wartet kein Test mehr auf eine Runde."""
        self.assertEqual(befunde_wartende_skips(TESTS), [])


if __name__ == "__main__":
    unittest.main()
