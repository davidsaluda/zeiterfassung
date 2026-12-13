# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Quelltext der Web-Oberfläche für die Tests.

Die Oberfläche (app/web) besteht aus klassischen Skripten und Stilen; index.html nennt sie in der Ladereihenfolge (Festlegung B5: eine Liste
für alle Werkzeuge). Die Tests prüfen Texte, Zählungen und Reihenfolgen über die ganze Oberfläche, nicht je Datei: lesen("app.js") liefert alle
Skripte hintereinander, lesen("style.css") alle Stile, so wie der Browser sie lädt. Damit bleibt derselbe Test grün, ob die Oberfläche in einer
Datei steht oder in vielen (auch in Unterordnern)."""
import importlib.util
import os
import re

WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app", "web")


def _buendel():
    """app/buendel.py über den Dateipfad: Werkzeuge und Prüfläufe binden webtext auch nur mit tests/ im Suchpfad ein."""
    spec = importlib.util.spec_from_file_location("buendel", os.path.join(WEB, "..", "buendel.py"))
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


buendel = _buendel()
GESAMT_SKRIPT = "app.js"                                       # Name für „alle Skripte“; früher stand alles in dieser einen Datei
GESAMT_STIL = "style.css"                                      # Name für „alle Stile“
# Festlegung B5: der eine Ausdruck für die Liste in index.html (Quelltext, ohne ?v=) steht in app/buendel.py; Werkzeuge (fertige_apps.py,
# pruef_windows_app.py) binden diese Datei ein.
SKRIPT, STIL = buendel.SKRIPT, buendel.STIL
SKRIPT_JEDES = re.compile(r"<script\b(?![^>]*\bdata-vorab\b)[^>]*\bsrc=")   # jede Schreibweise (defer, type=module …) außer der Vorab-Prüfung (buendel.VORAB): zählt nach, ob SKRIPT alle erfasst
STIL_JEDES = re.compile(r'<link\b[^>]*\brel="stylesheet"')           # jede Reihenfolge der Merkmale
BLOCKENDE = re.compile(r"\n[})\]]+;?\n")                       # Zeile in Spalte 0 nur mit schließenden Klammern: Ende einer Funktion, eines Handlers, eines Objekts


def _pruefen(bedingung: bool, meldung: str) -> None:
    """AssertionError mit meldung, wenn bedingung nicht gilt; anders als assert auch unter python -O."""
    if not bedingung:
        raise AssertionError(meldung)


def _liste(muster: re.Pattern, jedes: re.Pattern, ordner: str) -> list:
    """Dateinamen, die index.html mit muster nennt, in Ladereihenfolge.
    AssertionError, wenn keiner genannt ist, eine Datei fehlt oder ein Eintrag anders geschrieben ist (jedes findet mehr als muster):
    Der fiele sonst still heraus, und kein Test prüfte diese Datei."""
    html = lesen("index.html", ordner)
    namen = muster.findall(html)
    _pruefen(bool(namen), f"index.html nennt nichts für {muster.pattern}")
    _pruefen(len(namen) == len(jedes.findall(html)), f"index.html nennt ein Skript oder einen Stil in anderer Schreibweise als {muster.pattern}")
    for name in namen:
        _pruefen(os.path.isfile(os.path.join(ordner, name)), f"index.html nennt {name}, die Datei fehlt")
    return namen


def skripte(ordner: str = WEB) -> list:
    """Skripte aus index.html in Ladereihenfolge, relativ zu ordner (z. B. „grundlage.js“ oder „seiten/monat.js“)."""
    return _liste(SKRIPT, SKRIPT_JEDES, ordner)


def stile(ordner: str = WEB) -> list:
    """Stylesheets aus index.html in Ladereihenfolge, relativ zu ordner."""
    return _liste(STIL, STIL_JEDES, ordner)


def roh(name: str, ordner: str = WEB) -> bytes:
    """Inhalt einer Datei als Bytes (Bilder, Vergleich mit gepackten Dateien)."""
    with open(os.path.join(ordner, name), "rb") as f:
        return f.read()


def lesen(name: str, ordner: str = WEB) -> str:
    """Text einer Datei (UTF-8). GESAMT_SKRIPT liefert alle Skripte, GESAMT_STIL alle Stile aus index.html in Ladereihenfolge, je durch eine Zeile getrennt."""
    if name == GESAMT_SKRIPT:
        namen = skripte(ordner)
    elif name == GESAMT_STIL:
        namen = stile(ordner)
    else:
        namen = [name]
    texte = []
    for n in namen:
        with open(os.path.join(ordner, n), encoding="utf-8") as f:
            texte.append(f.read())
    return "\n".join(texte)


def block(text: str, kopf: str) -> str:
    """Vom ersten Vorkommen von kopf bis zur ersten Zeile mit nur schließenden Klammern in Spalte 0 (Ende der Funktion, des Handlers, des Objekts).
    Ersetzt text[text.index(A):text.index(B)]: Der Ausschnitt würde leer oder riesig, sobald A und B in verschiedenen Dateien stehen.
    ValueError, wenn kopf oder das Blockende fehlt."""
    ab = text.index(kopf)
    ende = BLOCKENDE.search(text, ab)
    if not ende:
        raise ValueError(f"kein Blockende nach {kopf!r}")         # nie bis zum Textende ausdehnen: sonst bestehen assertNotIn-Prüfungen von selbst
    return text[ab:ende.end()]


# Das Tagesblatt ist in tagBearbeiten und benannte Teile geschnitten (Fund F13); Prüfungen am Formular lesen alle, sonst liefen sie nach dem Aufteilen leer.
TAGFORMULAR_TEILE = ("async function tagBearbeiten(", "function tagArtOptionen(", "function tagFormularHtml(", "function blocklisteBinden(")


def tagformular() -> str:
    """Quelltext des Tagesblatts: tagBearbeiten zuerst, danach seine Teilfunktionen (TAGFORMULAR_TEILE). ValueError, wenn ein Teil fehlt."""
    tb = lesen("bausteine/tagblatt.js")
    return "".join(block(tb, kopf) for kopf in TAGFORMULAR_TEILE)


ZEILENKOMMENTAR = re.compile(r"(^|\s)//.*$", re.M)             # nur nach Leerraum oder am Zeilenanfang: „https://“ in Texten bleibt
BLOCKKOMMENTAR = re.compile(r"/\*[\s\S]*?\*/")


def ohne_kommentare(text: str) -> str:
    """JS ohne Block- und Zeilenkommentare. Jahreszahlen in Kommentaren sind erlaubt (Entscheidung des Entwicklers 30.11.2026, die Kopfzeile nennt
    „© 2026“): Prüfungen auf ein festes Jahr sehen so nur den Code. Keine Fehler."""
    return ZEILENKOMMENTAR.sub(r"\1", BLOCKKOMMENTAR.sub("", text))
