# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Wächter: In die Tabellen stempel, meta, stand und tag schreibt die App nur über die Zentralwege der Datenbank (Quelltext-Suche).
Sonst könnte ein neuer Weg das Änderungsprotokoll oder den Sync-Satz der Uhr umgehen (Fund 16.12.2026: Rückgängig schrieb die Uhr ohne Satz)."""
import ast
import os
import re
import unittest

APP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app")
BEWACHT = {"stempel", "meta", "stand", "tag"}
DYNAMISCH = "{"                                             # Tabellenname aus einem f-String: zählt für alle bewachten Tabellen
SCHREIB_SQL = re.compile(r"\b(?:INSERT(?:\s+OR\s+\w+)?\s+INTO|UPDATE|DELETE\s+FROM)\s+(\w+|\{)", re.I)
DB_MODULE = re.compile(r"daten/db(?:_\w+)?\.py")

# Funktion -> (Tabellen, die sie direkt schreiben darf, Grund); gilt nur in den Modulen der Datenbank (DB_MODULE)
ERLAUBT = {
    "_tag_schreiben": ({"tag"}, "Schreibweg der Tage samt Protokoll"),
    "_meta_schreiben": ({"meta"}, "Schreibweg der Einstellungen samt Protokoll"),
    "_stempeln": ({"stand"}, "Protokoll einer Änderung dieses Geräts"),
    "_uhr_tabelle": ({"stempel"}, "einzige Schreibstelle der Tabelle stempel (Db._uhr_schreiben, Sync, Wiederherstellen, Demo)"),
    "_satz_vergessen": ({"meta", "stand"}, "Satz ohne Löschmarke entfernen (kaputter Uhr-Satz, Uhr nach dem Wiederherstellen)"),
    "saetze_schreiben": ({"tag", "meta", "stand"}, "Sync übernimmt geprüfte Sätze samt Stand des anderen Geräts"),
    "_neu_stempeln": ({"stand"}, "Wiederherstellen als neuester Stand: neue eigene Fassung für alles"),
    "_schema": ({"tag", "meta"}, "Umstellung alter Daten (bereinigte Anmerkungen und Nachweis-Kopf, vermerkt über _stempeln)"),
    "_profile_umstellen": ({"meta", "stand"}, "Umstellung des alten Profil-Sammelsatzes ohne Protokoll (Fassung ALT)"),
    "leeren": ({DYNAMISCH}, "Demo: Bestand leeren ohne Protokoll (Tabellen aus db.LEEREN_TABELLEN)"),
}


def schreibstellen() -> list:
    """[(Datei relativ zu app, Funktion, Tabelle)] jeder Schreib-SQL auf eine bewachte Tabelle (oder mit Tabellenname aus einem f-String)."""
    funde = []
    for ordner, unter, dateien in os.walk(APP):
        unter[:] = [u for u in unter if u not in ("__pycache__", "web")]
        for name in (n for n in dateien if n.endswith(".py")):
            pfad = os.path.join(ordner, name)
            with open(pfad, encoding="utf-8") as f:
                baum = ast.parse(f.read())
            rel = os.path.relpath(pfad, APP).replace(os.sep, "/")
            for funktion in (k for k in ast.walk(baum) if isinstance(k, (ast.FunctionDef, ast.AsyncFunctionDef))):
                for text in _texte(funktion):
                    funde += [(rel, funktion.name, t) for t in SCHREIB_SQL.findall(text) if t.lower() in BEWACHT or t == DYNAMISCH]
    return funde


def _texte(funktion) -> list:
    """Alle Zeichenketten direkt in der Funktion (ohne innere Funktionen); f-Strings mit {…} an der Stelle der Ausdrücke."""
    texte, offen = [], list(ast.iter_child_nodes(funktion))
    while offen:
        k = offen.pop()
        if isinstance(k, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            continue
        if isinstance(k, ast.JoinedStr):
            texte.append("".join(w.value if isinstance(w, ast.Constant) else "{" for w in k.values))
            continue
        if isinstance(k, ast.Constant) and isinstance(k.value, str):
            texte.append(k.value)
        offen += ast.iter_child_nodes(k)
    return texte


class NurZentraleSchreibwege(unittest.TestCase):
    """Direkte Schreib-SQL auf stempel, meta, stand und tag nur in ERLAUBT (Funktion und Tabelle) und nur in den Modulen der Datenbank."""

    def test_keine_schreibstelle_ausserhalb_der_liste(self):
        fremd = [(d, f, t) for d, f, t in schreibstellen()
                 if not DB_MODULE.fullmatch(d) or f not in ERLAUBT or t.lower() not in ERLAUBT[f][0]]
        self.assertEqual(fremd, [])

    def test_liste_ohne_tote_eintraege(self):
        gefunden = {f for _, f, _ in schreibstellen()}
        self.assertEqual(set(ERLAUBT) - gefunden, set())

    def test_wachter_findet_eine_umgehung(self):
        baum = ast.parse('def f(c):\n    c.execute(f"DELETE FROM {t}")\n    c.execute("INSERT OR REPLACE INTO stempel (id) VALUES (1)")\n')
        self.assertEqual(sorted(sum((SCHREIB_SQL.findall(t) for t in _texte(baum.body[0])), [])), ["stempel", "{"])

    def test_demo_greift_nicht_privat_in_die_datenbank(self):
        with open(os.path.join(APP, "daten", "demo.py"), encoding="utf-8") as f:
            self.assertNotRegex(f.read(), r"\bdb\._c\(")


if __name__ == "__main__":
    unittest.main()
