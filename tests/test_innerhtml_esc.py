# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Wächter gegen XSS in der Oberfläche (Sicherheitsprüfung 16.12.2026, Punkt 13): Jeder Wert, der in app/web/**/*.js in innerHTML,
outerHTML oder insertAdjacentHTML landet, muss nachweislich sicher sein: esc(…), eine Zahl, ein fester Text, eine Funktion aus
SICHERE_FUNKTIONEN oder ein Eintrag in ERLAUBT mit Grund. Vorlagen `…` werden in ihre Platzhalter ${…} zerlegt, Bedingungen
(a ? b : c, a && b) zählen nur mit ihren ausgegebenen Teilen, eine Variable wird einen Schritt bis zu ihrer Deklaration verfolgt;
jeder Eintrag in ERLAUBT gilt nur so oft, wie er festgehalten ist.
Grenze: Seiten-Vorlagen (SEITEN, seite…), Rümpfe der BAUSTEINE und HTML aus let-Variablen prüft der Wächter nur über die eingefrorene
Grundliste innerhtml_grundliste.json (je Datei die offenen Platzhalter aller Vorlagen mit Anzahl; darf nur schrumpfen, nach einer Korrektur neu
schreiben mit `py -3.15 tests/test_innerhtml_esc.py --grundliste`). Werte, die ohne Vorlage über Variablen laufen, prüft er nicht."""
import functools
import json
import os
import re
import sys
import unittest
from collections import Counter

WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app", "web")
GRUNDLISTE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "innerhtml_grundliste.json")
GRUNDLISTE_NEU = "--grundliste"                                   # Aufruf mit diesem Schalter schreibt die Grundliste neu
TEXT_KURZ = '"…"'                                               # steht im Schlüssel für ein festes Textliteral
TEXT_LITERAL = re.compile(r"\"(?:[^\"\\\n]|\\.)*\"|'(?:[^'\\\n]|\\.)*'")
VORLAGE_KURZ = "`…`"                                              # steht im Schlüssel für eine Vorlage, deren Platzhalter einzeln zählen
VOR_REGEX = set("(,=:[!&|?{};+-*%<>~^") | {""}                  # nach diesen Zeichen beginnt mit / ein Regex-Literal, keine Division
WOERTER_VOR_REGEX = re.compile(r"(?<![\w$])(return|typeof|case|in|of)$")
ZAHL = re.compile(r"-?\d+(\.\d+)?")
NAME_MIT_FELDERN = re.compile(r"[A-Za-z_$][\w$]*(\??\.[A-Za-z_$][\w$]*)*")
KONSTANTEN_NAME = re.compile(r"[A-Z][A-Z0-9_]*")
CONST = re.compile(r"\bconst\s+")
DEKLARATOR = re.compile(r"\s*([A-Za-z_$][\w$]*)\s*=(?![=>])\s*")         # name = (keine Zerlegung wie const {a, b} = …)
SENKE = re.compile(r"\.(?:innerHTML|outerHTML)\s*\+?=(?!=)|\.insertAdjacentHTML\s*\(")
OBERSTE_EBENE = re.compile(r"\n(?=(?:async )?function |const |let )")   # Beginn einer Funktion oder Deklaration auf oberster Ebene
FORTSETZUNG = "+-*?:|&=<>"                                         # Zeilenende oder -anfang damit: Ausdruck geht weiter

# Funktionen, deren Ergebnis kein fremdes HTML enthält (Name: Grund). Ihre Rümpfe prüft der Wächter selbst (test_sichere_funktionen_rumpf).
SICHERE_FUNKTIONEN = {
    "esc": "maskiert & < > \" ' (grundlage.js)",
    "meldung": "maskiert den Text über esc",
    "pad": "Zahl zweistellig",
    "hhmm": "Minuten als Zahlentext hh:mm",
    "uhr": "Sekunden als Zahlentext hh:mm:ss",
    "zeitText": "Minuten als Zahlentext",
    "zeitpunktText": "Datum und Uhrzeit über toLocaleString, sonst „noch nie“",
    "komma": "Zahl mit Dezimalkomma",
    "vorErfassungHtml": "fester Satz VOR_ERFASSUNG_SATZ mit dem Datum über de, alles über esc (grundlage.js)",
    "syncJetztKnopf": "fester Knopf, nur ein Wahrheitswert wählt die Form",
    "syncLaufText": "Zahlen mit festen Texten",
    "planMonateHtml": "Jahr über esc, Knöpfe aus planMonateKnoepfeHtml",
"planMonateKnoepfeHtml": "Monatsnamen aus MONATE, Kennung und Jahr über esc",
"planKeineNeuenHtml": "fester Satz, Bedingung nur über Wahrheitswerte",
    "planHerkunftHtml": "Konten über esc",
    "stempelOrt": "fest „HO“ oder „Büro“",
    "heuteNotizHtml": "Anmerkung über esc, sonst feste Texte (start.js)",
    "nachtragenHinweisHtml": "feste Sätze, Datum über esc (stempeluhr.js)",
    "feierabendHtml": "Teile über esc",
    "grenzeKachelHtml": "Teile über esc",
    "lokalesNetzHinweis": "fester Text",
    "syncDemoHinweis": "fester Text",
    "neueVersionBand": "festes Band",
    "vorschauBand": "Uhrzeit aus Zahlen",
    "blaetternHtml": "Knöpfe ‹ › aus Konstanten, Name, Kennung und Datum über esc",
    "uhrMeldungKarte": "Karte aus Konstante UHR_MELDUNG_NAME und einem Wahrheitswert",
    "erneutZeit": "Uhrzeit hh:mm aus Zahlen oder leer",
}
EINGEBAUT = {
    "encodeURIComponent": "kodiert < > \" & (nur in Attributen mit doppelten Anführungszeichen)",
    "Number": "liefert eine Zahl",
}
# Bausteine, deren Rumpf Parameter oder Daten vom Dienst einsetzt, die der Wächter nicht verfolgen kann: von Hand geprüft am 16.12.2026
# (Name: Grund). Neue offene Platzhalter in ihren Rümpfen fängt die Grundliste (test_vorlagen_wie_grundliste).
BAUSTEINE = {
    "baender": "feste Bänder; KONFLIKTE ist die Zahl der Konflikte (Länge einer Liste)",
    "alarmRechtHinweis": "feste Konstanten und ein fester Aktionsname, keine Daten",
    "kl": "Aktionsname ist fest im Code, Argumente laufen über esc",
    "sym": "festes SVG aus der Tabelle SYM",
    "gesichertText": "fester Satz mit einer Zahl",
    "anzahlText": "Zahl mit festem Einzahl- oder Mehrzahl-Text der Aufrufer",
    "anzahl": "Zahl mit festem Einzahl- oder Mehrzahl-Text der Aufrufer",
    "uebersprungenText": "Zahl mit festen Texten",
    "minusHinweis": "fester Satz mit einer Zahl",
    "planBleibenHtml": "Zahl, Bezeichnung über esc",
    "planDatum": "Teile eines ISO-Datums vom Dienst (geprüft 1970 bis 2200)",
    "pausenZeilen": "Werte über hhmm, sonst feste Texte und Laufnummern",
    "syncStatusHtml": "Zeichen und Wort aus der Konstante SYNC_AMPEL, Text über esc",
    "syncKoppelnKarte": "Code über esc; das QR-Bild erzeugt der eigene Dienst (qr.svg) aus dem Code",
    "syncKonflikteKarte": "Titel, Texte und Zeiten über esc, Seiten-Namen fest",
    "syncGeraeteHtml": "Gerätenamen, Kennungen und Zeiten über esc",
    "syncGesundheitHtml": "Sätze mit Gerätenamen über esc, sonst feste Sätze und Zeichen aus SYNC_AMPEL (16.12.2026)",
    "syncEinrichtenKarte": "Bausteine dieser Liste, Texte aus Konstanten",
    "wegeHtml": "Texte aus den Konstanten WEGE und WEGE_NICHT",
    "fehlerKnoepfe": "feste Knöpfe",
    "gzBildSvg": "Zahlen und Texte über esc",
    "gzKachelSvg": "gzBildSvg mit anderer Höhe",
    "navLink": "Bereich aus den Konstanten BEREICHE, Symbol über sym",
    "navHaelfte": "Liste aus navLink",
    "blockZeileHtml": "Zeiten über esc, sonst Laufnummern und feste Texte",
    "wocheKarteHtml": "Zahlen über zeitText, feste Bezeichnungen",
    "uebersichtKarte": "Namen der Karten aus der festen Liste (uebersichtListe)",
    "einrichtungKarte": "Titel und Felder aus festen Texten der Einrichtung, Profilnamen über esc",
    "seitePlanung": "Seite aus Bausteinen; Platzhalter mit Daten über esc",
    "artWahl": "Kennung fest, Frage fester Text, der Wert wird nur mit „ho“ und „dst“ verglichen, nie eingesetzt",
    "zutunKarte": "Kennung aus den Konstanten ZUTUN_ID und ZUTUN_HINWEISE_ID, Einträge über esc",
    "syncPwFeldFuehrung": "festes Passwortfeld in pwForm",
    "neuAnlegen": "Zustand aus der Konstante NEU_ANLEGEN_ZUSTAND über esc, Knöpfe aus neuAnlegenKnopf, Zahl der Codes über anzahl",
    "neuAnlegenKnopf": "Aktion über kl, fester Knopftext über esc",
}
# Hüllen: Sie setzen ihr erstes Argument unverändert ins HTML (Rest fest); geprüft wird dieses Argument wie eine Vorlage an Ort und Stelle.
HUELLEN = {"pwForm": "Formular um Passwortfelder (16.12.2026), Kontoname aus der Konstante PW_KONTO"}
MATH = re.compile(r"Math\.\w+\(")                                  # Math.* liefert Zahlen
ZAHL_FELD = re.compile(r".*\.length")                               # Längen sind Zahlen

# Platzhalter, die die Regeln oben nicht beweisen können, nach Datei (posix, ab app/web) und Ausdruck, mit Grund.
ERLAUBT: dict[tuple[str, str], tuple[int, str]] = {
    ("bausteine/blatt.js", "html"): (1, "fertiges HTML des Aufrufers von blatt(); die Bausteine maskieren ihre Daten selbst"),
    ("bausteine/quote_ampel.js", "html"): (2, "Ampel aus Zahlen und festen Texten (ampelHtml)"),
    ("bausteine/tagblatt.js", "html"): (1, "Formular aus tagFormularHtml (Felder über esc)"),
    ("bausteine/tagblatt.js", "karte"): (1, "Karte aus tagKarteHtml (Zahlen und feste Texte)"),
    ("bausteine/tagblatt.js", "zeile"): (1, "Zeile aus laufendZeileHtml (Minuten als Zahl)"),
    ("bausteine/tagblatt.js", "nachtragKnopf(rest)"): (1, "feste Texte (NACHTRAG_KNOPF, NACHTRAG_ZIEL) und die Zahl der übrigen Tage"),
    ("bausteine/tagblatt.js", "k.herkunft"): (2, "Jahr eines Urlaubskontos (Zahl vom Dienst)"),
    ("bausteine/planblatt.js", 'wertZeile("Im Zeitraum", anzahl(n, "Arbeitstag", "Arbeitstage"))'): (1, "fester Name, Anzahl als Zahl"),
    ("bausteine/planblatt.js", 'wertZeile("Neue Kranktage", anzahl(v.neu.length, "Tag", "Tage"))'): (1, "fester Name, Anzahl als Zahl"),
    ("bausteine/planblatt.js", 'wertZeile(`${esc(j.bezeichnung)} ${j.jahr}`, `${j.vor} → ${j.nach}`, j.nach < 0 ? "rot" : "")'):
        (1, "Bezeichnung über esc, Jahr und Tage sind Zahlen aus planung.vorschau"),
    ("bausteine/reiter.js", "s"): (1, "Seite aus den Konstanten BEREICHE"),
    ("bausteine/reiter.js", "text"): (1, "Reiter-Name aus den Konstanten BEREICHE"),
    ("darstellung.js", "o[1]"): (5, "Karten der Speicherorte aus syncOrte (Bausteine mit esc)"),
    ("darstellung.js", "s.geraete_aktiv"): (1, "Anzahl der Geräte (Zahl vom Dienst)"),
    ("grundlage.js", "navAbmeldenInhalt(text)"): (1, "text ist in abmeldenKnopf schon über esc maskiert"),
    ("grundlage.js", "reiterHuelle(alt || `<div class=\"lade\" role=\"status\" aria-busy=\"true\" aria-label=\"Lädt …\"></div>`)"):
        (1, "alt ist das zuvor gezeichnete HTML der Seite"),
    ("grundlage.js", "reiterHuelle(alt)"): (1, "alt ist das zuvor gezeichnete HTML der Seite"),
    ("grundlage.js", "html"): (1, "inhaltSetzen: baender() + reiterHuelle(Ergebnis der Seite, SEITEN); ihre Vorlagen prüft die Grundliste (seit 16.12.2026, vorher direkt in zeigen)"),
    ("grundlage.js", "reiterHuelle(fehlerTitel() + meldung(seitenFehlerText(e)) + fehlerKnoepfe(e, name))"): (1, "fester Titel, Meldung über esc, feste Knöpfe"),
    ("seiten/einstellungen_geraete.js", "navAbmeldenInhalt(esc(text))"): (1, "Name über esc"),
    ("seiten/einstellungen_ueber.js", "html"): (1, "Ergebnis der Update-Prüfung (updateGithubErgebnis, updateWebErgebnis) oder meldung(…)"),
    ("seiten/sicherung.js", "html"): (5, "Prüfliste, Selbsttest, Papierkorb und Sicherungsinfo; Texte vom Dienst über esc, Zeiten über zeitpunktText"),
    ("seiten/sicherung.js", "vorne"): (1, "meldung(…) oder leer"),
    ("seiten/suche.js", "html"): (1, "Treffer der Suche als Tageszeilen (tagZeileHtml), Monatsnamen aus MONATE"),
}


def lesen(pfad: str) -> str:
    """Inhalt einer JavaScript-Datei als Text."""
    with open(pfad, encoding="utf-8") as f:
        return f.read()


def _ende_text(q: str, i: int) -> int:
    """Index hinter dem String-Literal, das bei q[i] (' oder ") beginnt."""
    k = i + 1
    while q[k] != q[i]:
        k += 2 if q[k] == "\\" else 1
    return k + 1


def _ende_regex(q: str, i: int) -> int:
    """Index hinter dem Regex-Literal, das bei q[i] beginnt (Zeichenklassen [...] dürfen / enthalten)."""
    k, klasse = i + 1, False
    while klasse or q[k] != "/":
        if q[k] == "\\":
            k += 1
        elif q[k] == "[":
            klasse = True
        elif q[k] == "]":
            klasse = False
        k += 1
    k += 1
    while k < len(q) and q[k].isalpha():
        k += 1
    return k


def _regex_moeglich(q: str, i: int) -> bool:
    """Steht an q[i] ein / am Anfang eines Regex-Literals (nicht als Division)?"""
    davor = q[:i].rstrip()
    return (davor[-1:] in VOR_REGEX) or bool(WOERTER_VOR_REGEX.search(davor))


def code_zeichen(q: str, start: int = 0, bis_klammer: bool = False):
    """Läuft über den Code ab start und liefert (Index, Zeichen, Tiefe) jedes Code-Zeichens; Strings, Kommentare und Regex-Literale
    werden übersprungen, Vorlagen kommen als (Index, "`", Ende). Mit bis_klammer endet der Lauf an der } eines Platzhalters
    (geliefert als (Index, "}", -1))."""
    i, tiefe = start, 0
    while i < len(q):
        c = q[i]
        if c in "\"'":
            i = _ende_text(q, i)
            continue
        if q.startswith("//", i):
            i = q.find("\n", i) if "\n" in q[i:] else len(q)
            continue
        if q.startswith("/*", i):
            i = q.index("*/", i) + 2
            continue
        if c == "/" and _regex_moeglich(q, i):
            i = _ende_regex(q, i)
            continue
        if c == "`":
            ende = vorlage_ende(q, i)
            yield i, "`", ende
            i = ende
            continue
        if c in "([{":
            tiefe += 1
        elif c in ")]}":
            if c == "}" and tiefe == 0 and bis_klammer:
                yield i, "}", -1
                return
            tiefe -= 1
        yield i, c, tiefe
        i += 1


def platzhalter_ende(q: str, i: int) -> int:
    """Index der } zum Platzhalter, dessen Inhalt bei q[i] beginnt."""
    for k, c, tiefe in code_zeichen(q, i, bis_klammer=True):
        if c == "}" and tiefe == -1:
            return k
    raise ValueError(f"Platzhalter ohne Ende ab {i}")


def vorlage_ende(q: str, i: int) -> int:
    """Index hinter der Vorlage, die bei q[i] (Backtick) beginnt."""
    k = i + 1
    while q[k] != "`":
        if q[k] == "\\":
            k += 2
        elif q.startswith("${", k):
            k = platzhalter_ende(q, k + 2) + 1
        else:
            k += 1
    return k + 1


def platzhalter(vorlage: str) -> list[str]:
    """Ausdrücke der Platzhalter ${…} einer Vorlage `…` (nur die oberste Ebene)."""
    ausdruecke, k = [], 1
    while k < len(vorlage) - 1:
        if vorlage[k] == "\\":
            k += 2
        elif vorlage.startswith("${", k):
            ende = platzhalter_ende(vorlage, k + 2)
            ausdruecke.append(vorlage[k + 2:ende].strip())
            k = ende + 1
        else:
            k += 1
    return ausdruecke


@functools.cache                                                   # unsicher fragt denselben Ausdruck je Operator erneut
def _oben(a: str) -> tuple[tuple[int, str], ...]:
    """(Index, Zeichen) der Code-Zeichen von a auf oberster Klammerebene."""
    return tuple((i, c) for i, c, t in code_zeichen(a) if t == 0 and c not in ")]}")


def _teilen(a: str, op: str) -> list[str]:
    """Teilt a an jedem Operator op auf oberster Ebene."""
    teile, von = [], 0
    for i, c in _oben(a):
        if i >= von and c == op[0] and a.startswith(op, i) and not (op == "+" and a.startswith("++", i)):
            teile.append(a[von:i])
            von = i + len(op)
    return teile + [a[von:]]


def _bedingung(a: str) -> tuple[str, str] | None:
    """Zweige (dann, sonst) einer Bedingung a ? b : c auf oberster Ebene, sonst None."""
    oben, offen, frage = _oben(a), 0, None
    for i, c in oben:
        if c == "?" and a[i + 1:i + 2] not in (".", "?") and a[i - 1:i] != "?":
            offen += 1
            frage = i if frage is None else frage
        elif c == ":" and offen:
            offen -= 1
            if not offen:
                return a[frage + 1:i], a[i + 1:]
    return None


def _ganz(a: str, art: str) -> bool:
    """Ist a genau ein Literal der Art art (Text, Vorlage) oder ein Aufruf name(…) über den ganzen Ausdruck?"""
    if art == "text":
        return a[:1] in "\"'" and _ende_text(a, 0) == len(a)
    if art == "vorlage":
        return a[:1] == "`" and vorlage_ende(a, 0) == len(a)
    m = re.match(r"[\w$.]+\(", a)
    return bool(m) and a.endswith(")") and klammer_ende(a, m.end()) == len(a) - 1


def klammer_ende(a: str, i: int) -> int:
    """Index der ) zur ( vor a[i]."""
    for k, c, tiefe in code_zeichen(a, i):
        if c == ")" and tiefe == -1:
            return k
    return -1


def unsicher(ausdruck: str, konstanten: set[str], aufloesen=lambda name: None) -> list[str]:
    """Teile eines Ausdrucks, die nicht nachweislich sicher sind (leer: sicher). aufloesen(name) liefert den Startwert einer
    Variablen (oder None); er wird genau einen Schritt weit mitgeprüft."""
    a = ausdruck.strip().removeprefix("await ")
    while a.startswith("(") and klammer_ende(a, 1) == len(a) - 1:
        a = a[1:-1].strip()
    weiter = lambda t: unsicher(t, konstanten, aufloesen)
    zweige = _bedingung(a)
    if zweige:
        return weiter(zweige[0]) + weiter(zweige[1])
    for op in ("||", "??", "&&", "+"):
        teile = _teilen(a, op)
        if len(teile) > 1:
            ausgegeben = teile[-1:] if op == "&&" else teile        # a && b gibt b aus oder einen falschen Wert (false, 0, "")
            return [x for t in ausgegeben for x in weiter(t)]
    if not a or _ganz(a, "text") or ZAHL.fullmatch(a) or a in ("true", "false", "null", "undefined") or a in konstanten:
        return []
    if _ganz(a, "vorlage"):
        return [x for t in platzhalter(a) for x in weiter(t)]
    if _ganz(a, "aufruf") and a.split("(", 1)[0] in HUELLEN:
        return weiter(_teilen(a[a.index("(") + 1:-1], ",")[0])
    if _ganz(a, "aufruf") and (a.split("(", 1)[0] in SICHERE_FUNKTIONEN | EINGEBAUT | BAUSTEINE or MATH.match(a)):
        return []
    if NAME_MIT_FELDERN.fullmatch(a) and ZAHL_FELD.fullmatch(a):
        return []
    rumpf = map_rumpf(a)
    if rumpf is not None:
        return weiter(rumpf)
    start = aufloesen(a) if re.fullmatch(r"[A-Za-z_$][\w$]*", a) else None
    return [a] if start is None else unsicher(start, konstanten)


def map_rumpf(a: str) -> str | None:
    """Rumpf des Rückrufs bei liste.map(x => …).join(…) (das Ergebnis besteht nur aus diesen Rümpfen), sonst None."""
    m = re.search(r"\.join\((\"[^\"]*\"|'[^']*')?\)$", a)
    basis = a[:m.start()] if m else ""
    for k in (k.start() for k in re.finditer(r"\.map\(", basis)):
        if klammer_ende(basis, k + 5) == len(basis) - 1:
            pfeil = re.match(r"\s*(\([^)]*\)|[\w$]+)\s*=>", basis[k + 5:])
            return basis[k + 5 + pfeil.end():-1] if pfeil else None
    return None


def const_werte(q: str):
    """(Index, Name, Startwert) jeder Deklaration in einer const-Anweisung, auch in Listen (const a = 1, b = 2)."""
    for m in CONST.finditer(q):
        i = m.end() - 1
        while d := DEKLARATOR.match(q, i + 1):
            wert = anweisung(q, d.end())
            yield d.start(1), d.group(1), wert.strip()
            i = d.end() + len(wert)
            if q[i:i + 1] != ",":
                break


def konstanten_lesen(texte: list[str]) -> set[str]:
    """Namen aller const-Konstanten (GROSS geschrieben) mit festem Text, fester Zahl oder einer Vorlage, deren Platzhalter sicher sind.
    let und var zählen nie, auch wenn sie gross geschrieben sind (PERSON, MAIL tragen Daten der Person)."""
    sicher, vorlagen = set(), {}
    for q in texte:
        for _, name, wert in const_werte(q):
            if not KONSTANTEN_NAME.fullmatch(name):
                continue
            if _ganz(wert, "vorlage"):
                vorlagen[name] = wert
            elif _ganz(wert, "text") or ZAHL.fullmatch(wert):
                sicher.add(name)
    return sicher | {n for n, v in vorlagen.items() if not unsicher(v, sicher)}


def anweisung(q: str, i: int) -> str:
    """Ausdruck ab q[i] bis zum Ende der Anweisung: ; oder , auf oberster Ebene, schließende Klammer der Umgebung oder Zeilenende,
    wenn weder die Zeile mit einem Operator endet noch die nächste mit einem beginnt."""
    for k, c, tiefe in code_zeichen(q, i):
        if c == "`":
            continue
        if (c in ";," and tiefe == 0) or (c in ")]}" and tiefe == -1):
            return q[i:k]
        if c == "\n" and tiefe == 0 and q[i:k].strip():
            davor, danach = q[i:k].rstrip()[-1:], q[k:].lstrip()[:1]
            if davor not in FORTSETZUNG and danach not in FORTSETZUNG + ".":
                return q[i:k]
    return q[i:]


def deklaration(q: str, bis: int, name: str) -> str | None:
    """Startwert der letzten const-Deklaration von name vor q[bis] in derselben Funktion auf oberster Ebene der Datei (sie beginnt
    am Zeilenanfang), sonst None. let und var werden nicht verfolgt, weil sie später anderes HTML bekommen können."""
    von = max((m.end() for m in OBERSTE_EBENE.finditer(q, 0, bis)), default=0)
    treffer = [w for i, n, w in const_werte(q[von:bis]) if n == name]
    return treffer[-1] if treffer else None


def senken(q: str):
    """(Index, Ausdruck) jedes Werts, der im Code q in innerHTML, outerHTML oder insertAdjacentHTML landet (Kommentare zählen nicht)."""
    code = {i for i, _, _ in code_zeichen(q)}
    for m in SENKE.finditer(q):
        if m.start() not in code:
            continue
        i = m.end()
        if m.group().startswith(".insert"):
            i = next(k for k, c, t in code_zeichen(q, i) if c == "," and t == 0) + 1   # erstes Argument ist die Position
        yield m.start(), anweisung(q, i)


def funde(dateien: dict[str, str]) -> list[tuple[str, str]]:
    """Alle (Datei, Ausdruck) in Werten für innerHTML und Co., die der Wächter nicht als sicher erkennt, einmal je Vorkommen
    (ERLAUBT filtert erst der Test)."""
    konstanten = konstanten_lesen(list(dateien.values()))
    ergebnis = []
    for name, q in dateien.items():
        for pos, wert in senken(q):
            ergebnis += [(name, x) for x in unsicher(wert, konstanten, lambda n: deklaration(q, pos, n))]
    return sorted(ergebnis)


def erlaubt_abweichend(gefunden: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Schlüssel aus ERLAUBT, deren Anzahl im Code nicht genau der festgehaltenen entspricht (eine neue Senke mit demselben Namen
    wird so rot, eine weggefallene ebenso, damit die Liste nicht als Platzhalter für die ganze Datei wirkt)."""
    zahl = Counter(gefunden)
    return [k for k, (anzahl, _) in ERLAUBT.items() if zahl[k] != anzahl]


def _schluessel(a: str, konstanten: set[str], aufloesen) -> list[str]:
    """Offener Ausdruck a als Schlüssel für die Grundliste: Vorlagen darin werden zu `…` und feste Texte zu "…" gekürzt, die
    offenen Platzhalter der Vorlagen zählen als eigene Schlüssel. So ändert ein neuer Hilfetext keinen Schlüssel, ${roh} aber schon."""
    kopf, innen, von = [], [], 0
    for i, c, ende in code_zeichen(a):
        if c == "`":
            kopf.append(a[von:i] + VORLAGE_KURZ)
            innen += [s for x in unsicher(a[i:ende], konstanten, aufloesen) for s in _schluessel(x, konstanten, aufloesen)]
            von = ende
    return [" ".join(TEXT_LITERAL.sub(TEXT_KURZ, "".join(kopf) + a[von:]).split())] + innen


def vorlagen_funde(dateien: dict[str, str]) -> Counter:
    """Anzahl je (Datei, Schlüssel) aller offenen Platzhalter in allen Vorlagen jeder Datei, egal wohin die Vorlage geht: Seiten
    (SEITEN, seite…), Rümpfe der BAUSTEINE und HTML, das über let-Variablen in eine Senke läuft."""
    konstanten = konstanten_lesen(list(dateien.values()))
    zahl = Counter()
    for name, q in dateien.items():
        for i, c, ende in code_zeichen(q):
            if c == "`":
                aufloesen = lambda n, i=i, q=q: deklaration(q, i, n)
                zahl.update((name, s) for x in unsicher(q[i:ende], konstanten, aufloesen) for s in _schluessel(x, konstanten, aufloesen))
    return zahl


def grundliste_lesen() -> dict[str, dict[str, int]]:
    """Eingefrorene Grundliste: je Datei die offenen Platzhalter mit Anzahl (Stand 16.12.2026, darf nur schrumpfen)."""
    with open(GRUNDLISTE, encoding="utf-8") as f:
        return json.load(f)


def grundliste_schreiben() -> None:
    """Schreibt die Grundliste aus dem heutigen Code neu (nur nach einer Korrektur, die Einträge entfernt)."""
    liste: dict[str, dict[str, int]] = {}
    for (datei, schluessel), anzahl in sorted(vorlagen_funde(web_dateien()).items()):
        liste.setdefault(datei, {})[schluessel] = anzahl
    with open(GRUNDLISTE, "w", encoding="utf-8", newline="\n") as f:
        json.dump(liste, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write("\n")


def grundliste_abweichend(dateien: dict[str, str], grundliste: dict[str, dict[str, int]]) -> list[tuple[str, str, int, int]]:
    """(Datei, Schlüssel, im Code, in der Grundliste) jedes offenen Platzhalters, dessen Anzahl von der Grundliste abweicht. Auch
    weniger ist eine Abweichung: sonst bliebe nach einer Korrektur Spielraum für einen neuen offenen Platzhalter gleichen Namens."""
    im_code = vorlagen_funde(dateien)
    liste = Counter({(d, s): n for d, eintraege in grundliste.items() for s, n in eintraege.items()})
    return [(d, s, im_code[(d, s)], liste[(d, s)]) for d, s in sorted(set(im_code) | set(liste)) if im_code[(d, s)] != liste[(d, s)]]


def rumpf(q: str, name: str) -> str | None:
    """Quelltext der Funktion name auf oberster Ebene von q (function name( oder const name =) bis zur nächsten Definition, sonst None."""
    m = re.search(rf"^(?:async )?(?:function {name}\(|const {name} = )", q, re.M)
    if not m:
        return None
    ende = OBERSTE_EBENE.search(q, m.end())
    return q[m.start():ende.start() if ende else len(q)]


def rumpf_funde(dateien: dict[str, str], name: str, konstanten: set[str]) -> list[str] | None:
    """Unsichere Platzhalter in allen Vorlagen im Rumpf der Funktion name (None: nicht in app/web definiert)."""
    for q in dateien.values():
        r = rumpf(q, name)
        if r is not None:
            vorlagen = [r[i:e] for i, c, e in code_zeichen(r) if c == "`"]
            return sorted({x for v in vorlagen for x in unsicher(v, konstanten, lambda n: deklaration(r, len(r), n))})
    return None


def web_dateien() -> dict[str, str]:
    """Alle JavaScript-Dateien der Oberfläche, Name relativ zu app/web (posix)."""
    gefunden = {}
    for wurzel, _, namen in os.walk(WEB):
        for n in namen:
            if n.endswith(".js"):
                pfad = os.path.join(wurzel, n)
                gefunden[os.path.relpath(pfad, WEB).replace(os.sep, "/")] = lesen(pfad)
    return gefunden


class InnerHtmlNurMaskiert(unittest.TestCase):
    """Jeder Platzhalter in einer HTML-Vorlage der Oberfläche ist maskiert, fest oder mit Grund erlaubt."""

    def test_keine_unmaskierten_platzhalter(self):
        """Heute ist jeder Platzhalter sicher oder steht mit Grund in ERLAUBT."""
        offen = sorted({f for f in funde(web_dateien()) if f not in ERLAUBT})
        self.assertEqual(offen, [], "Platzhalter ohne esc(…) in HTML: esc ergänzen oder mit Grund in ERLAUBT")

    def test_erlaubt_ohne_tote_eintraege(self):
        """Jeder Eintrag in ERLAUBT trifft genau so viele Stellen wie festgehalten (keine toten Reste, keine neuen Senken)."""
        self.assertEqual(erlaubt_abweichend(funde(web_dateien())), [])

    def test_sichere_funktionen_rumpf(self):
        """Die Rümpfe aller SICHERE_FUNKTIONEN setzen nur Sicheres in ihre Vorlagen ein; BAUSTEINE sind wenigstens noch definiert."""
        dateien = web_dateien()
        konstanten = konstanten_lesen(list(dateien.values()))
        self.assertEqual({n: f for n in SICHERE_FUNKTIONEN if (f := rumpf_funde(dateien, n, konstanten))}, {})
        self.assertEqual([n for n in {**SICHERE_FUNKTIONEN, **BAUSTEINE} if rumpf_funde(dateien, n, konstanten) is None], [])

    def test_gegenprobe_let_ist_keine_konstante(self):
        """Gross geschriebene let-Variablen (Daten der Person) gelten nicht als feste Konstante und werden nicht aufgelöst."""
        js = {"probe.js": 'let A = "", MAIL = "";\ne.innerHTML = `<b>${MAIL}</b>`;\n'
                          'function f() { let h = ""; h += `<b>${roh}</b>`; e.innerHTML = h; }\n'}
        self.assertEqual(funde(js), [("probe.js", "MAIL"), ("probe.js", "h")])

    def test_gegenprobe_unmaskiert_ist_rot(self):
        """Eine neue unmaskierte Stelle fällt auf: direkt, über eine Variable, mehrzeilig, verkettet, mit += und in einer Bedingung."""
        js = {"probe.js": 'const h = `<b>${name}</b>`; e.innerHTML = h;\n'
                          'x.innerHTML = `<p>\n  ${a.b}</p>`;\n'
                          'y.innerHTML = `<i>${ok ? `<u>${roh}</u>` : ""}</i>`;\n'
                          'z.insertAdjacentHTML("beforeend", `<span>${esc(a) + b}</span>`);\n'
                          'w.innerHTML = `<i>x</i>`\n  + `<u>${weiter}</u>`;\n'
                          'v.innerHTML += anhang;\n'}
        self.assertEqual(funde(js), [("probe.js", x) for x in ("a.b", "anhang", "b", "name", "roh", "weiter")])

    def test_vorlagen_wie_grundliste(self):
        """Die offenen Platzhalter aller Vorlagen (Seiten, Bausteine, alle Rümpfe) entsprechen genau der eingefrorenen Grundliste."""
        self.assertEqual(grundliste_abweichend(web_dateien(), grundliste_lesen()), [],
                         "mehr: esc ergänzen (die Grundliste darf nur schrumpfen); weniger: neu schreiben mit "
                         f"py -3.15 tests/test_innerhtml_esc.py {GRUNDLISTE_NEU}")

    def test_gegenprobe_grundliste_mit_spielraum_ist_rot(self):
        """Eine Grundliste mit höherer Anzahl als im Code (Spielraum nach einer Korrektur) und ein toter Eintrag fallen auf."""
        grundliste = grundliste_lesen()
        datei, eintraege = next(iter(grundliste.items()))
        schluessel = next(iter(eintraege))
        eintraege[schluessel] += 1
        eintraege["probeTot"] = 1
        self.assertEqual([f[:2] for f in grundliste_abweichend(web_dateien(), grundliste)],
                         sorted([(datei, schluessel), (datei, "probeTot")]))

    def test_gegenprobe_neuer_platzhalter_ist_rot(self):
        """Ein neuer unmaskierter Platzhalter in einem Baustein oder einer Seite fällt trotz Grundliste auf."""
        dateien = web_dateien()
        kopf = "function syncGeraeteHtml(liste, tage, eigenes) {"
        dateien["darstellung.js"] = dateien["darstellung.js"].replace(kopf, kopf + "\n  const probe = `<b>${roh}</b>`;")
        dateien["seiten/sicherung.js"] += "\nfunction seiteProbe() { return `<p>${probeName}</p>`; }\n"
        self.assertEqual([f[:2] for f in grundliste_abweichend(dateien, grundliste_lesen())],
                         [("darstellung.js", "roh"), ("seiten/sicherung.js", "probeName")])

    def test_gegenprobe_neue_senke_mit_erlaubtem_namen_ist_rot(self):
        """Eine neue Senke mit einem Namen, der in ERLAUBT steht (html), fällt über die Anzahl auf."""
        dateien = web_dateien()
        dateien["seiten/sicherung.js"] += "\nfunction probe(html) { x.innerHTML = html; }\n"
        self.assertIn(("seiten/sicherung.js", "html"), erlaubt_abweichend(funde(dateien)))

    def test_gegenprobe_maskiert_ist_gruen(self):
        """Maskierte, feste und zählende Werte gelten als sicher; Kommentare und Regex-Literale stören nicht."""
        js = {"probe.js": 'const FEST = "x", r = /[`"\']/g; // e.innerHTML = `<b>${kommentar}</b>`;\n'
                          'e.innerHTML = `<b title="${esc(t)}">${FEST}${n.length}${kl("a", roh)}${an ? "ja" : `<i>${esc(x)}</i>`}</b>`;\n'
                          'f.innerHTML = ""; g.innerHTML = meldung(e.message);\n'
                          'const s = `<b>${esc(roh)}</b>`; h.outerHTML = s;\n'}
        self.assertEqual(funde(js), [])


if __name__ == "__main__":
    if GRUNDLISTE_NEU in sys.argv:
        grundliste_schreiben()
    else:
        unittest.main()
