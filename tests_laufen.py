# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Testläufer der Zeiterfassung: Testdateien, Klassen oder einzelne Methoden, je in einem eigenen Prozess, parallel auf allen Kernen.

Aufruf im Projektordner:
  py -3.15 tests_laufen.py              alle Tests (vor dem Bau)
  py -3.15 tests_laufen.py --schnell    nur die Testdateien, die von geänderten Dateien betroffen sind (git gegen HEAD und neue Dateien; während der Arbeit)
  py -3.15 tests_laufen.py --seit <Stand>   wie --schnell, aber gegen den Abzweig (merge-base) von einem Stand (Zweig, Tag, Commit); geänderte
                                            Testdateien laufen danach auch in einer frisch gebauten Weitergabe-Kopie (Temp-Ordner)
  py -3.15 tests_laufen.py --abbrechen  beim ersten Teil, der auch einzeln rot ist, alles beenden (Kopie-Tests des Releases); kombinierbar
  (--geaendert ist der frühere Name von --schnell). Der volle Lauf bleibt Pflicht vor Merge, Bau und Release.
  Dateinamen nimmt der Testläufer nicht (Rückgabe 2); eine einzelne Datei: py -3.15 -m unittest tests.test_<name>

Dateien, die beim letzten Lauf länger als GRENZE_TEILEN brauchten, laufen als einzelne Testklassen (lange Klassen als einzelne Methoden) parallel; die längsten starten zuerst.
Die Laufzeiten stehen in tests/__pycache__ (nicht im Git). Eine Datei oder Klasse, die unter Last rot wird, läuft einzeln nach. Ist sie dann grün, steht sie als „FLACKERT“ im Bericht, der Lauf gilt als grün.
Ein Teil, der länger als ZEITLIMIT_S läuft, wird beendet und ist rot („Zeitüberschreitung“).
web_bauen.py, weitergabe_bauen.py und alles_bauen.py rufen vor_dem_bau() auf: alle Tests, außer der Stand ist schon grün getestet; rot bricht den Bau ab
(abschalten nur bewusst mit der Umgebungsvariable TESTS=aus).
"""
import ast
import collections
import concurrent.futures
import contextlib
import hashlib
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time

from werkzeuge import lauf_sperre

REPO = os.path.dirname(os.path.abspath(__file__))
TESTORDNER = "tests"
TEST_PRAEFIX = "test_"
WEB_ORDNER = "app/web/"
MODUL_ORDNER = ("app", "", "tests", "app/kern", "app/daten", "app/ausgabe", "app/routen", "werkzeuge", "werkzeuge/bauen", "werkzeuge/pruefen")                                          # dort liegen einbindbare Module (app/*.py und Skripte im Stammordner)
SICHERHEIT_TEILE = {"test_sicherheit_eingaben", "test_sicherheit_bau", "test_sicherheit_betrieb", "test_sicherheit_export", "test_sicherheit_wiederherstellen", "test_sicherheit_sync_dienst", "test_sicherheit_anmeldedienst"}                # aus test_sicherheit geteilt (16.12.2026): laufen wie vorher die ganze Datei
WEB_TESTS = {"test_webapp", "test_sicherheit", "test_waechter", "test_altstand"} | SICHERHEIT_TEILE   # Wächter und Altstand prüfen die Oberfläche, ohne eine Datei beim Namen zu nennen
WEB_HELFER = "webtext"                                               # tests/webtext.py: wer die Oberfläche darüber liest, läuft bei jeder Änderung unter app/web mit
WEB_FEST = "webtext:fest"                                            # Merker in den Modulen: liest über webtext nur fest benannte Dateien, läuft nur bei diesen mit
WEB_NAMEN_FEST = {"lesen", "roh"}                                    # Funktionen von webtext, deren erstes Argument eine Datei unter app/web ist
WEB_NAMEN_TEXT = {"block", "ohne_kommentare"}                        # Funktionen von webtext, die nur einen gelesenen Text zerlegen
WEB_GESAMT = {"app.js", "style.css"}                                 # webtext.GESAMT_SKRIPT und GESAMT_STIL: die ganze Oberfläche
WEB_ANDERE_MODULE = {"server", "buendel", "http"}                    # Dienst, Bündel, HTTP: erreichen jede Datei unter app/web, ohne sie zu nennen
WEB_ANDERE_AUFRUFE = {"walk", "listdir", "scandir", "glob", "iglob"} # Ordner durchlaufen: findet jede Datei, ohne sie zu nennen
WEB_ORDNER_TEXTE = {"web", "app/web", "app/web/"}                    # Pfad zum Ordner der Oberfläche (os.path.join(…, "web") oder "app/web")
HELFER_IN_WERKZEUGEN = {"webtext": {"fertige_apps", "pruef_windows_app"}}   # Werkzeuge, die ein Hilfsmodul aus tests/ einbinden: ihre Tests hängen mit daran
APP_MODUL_TESTS = {"test_bericht", "test_waechter"}                  # test_keine_verbindung_nach_aussen und der Wächter (Schichten) lesen jedes app/*.py
ALTSTAND_TESTS = {"test_altstand"}
ZUSTAENDE_ORDNER = "werkzeuge/pruefen/zustaende/"                                      # Zustände der Design-Prüfung je Seite (Team P)
ZUSTAENDE_TESTS = {"test_webapp", "test_pruef_design"}              # lesen zustaende/*.mjs über glob, ohne einen Dateinamen zu nennen
DESIGN_SKRIPT, DESIGN_MODUL = "werkzeuge/pruefen/pruef_design.mjs", "pruef_design"   # wer eines nutzt, liest die Zustände (--liste) ohne Dateinamen
ALTSTAND_MODULE = {"sync", "bericht", "woche", "export"}         # test_altstand prüft ihre Ergebnisse an Altdaten nur über HTTP und Dateien, ohne Import
SERVER = "app/server.py"
WIE_SERVER = ("app/routen/", "app/routen/eingabe.py", "app/routen/anschluesse.py", "app/routen/kopplung.py", "app/routen/ziele.py")   # seit dem Schnitt (Runde 1.4): Teile von server.py, die Tests binden server ein
ANMELDEDIENST = "anmeldedienst/anmeldedienst.py"
WIE_ANMELDEDIENST = "anmeldedienst/anmelde_"                # seit 16.12.2026: Teile des Anmeldedienstes, die Tests binden den Einstieg ein
IMMER_BEI_AENDERUNG = {"test_rechenwerte"}                           # CLAUDE.md: vor und nach jeder Änderung grün
KERN_ORDNER = "app/kern"
RECHENKERN = {"regeln", "urlaub", "woche", "bericht"}                # CLAUDE.md „Zählregeln“: besonders streng prüfen
RECHENKERN_TESTS = {"test_rechenwerte", "test_zaehlregeln", "test_regeln", "test_urlaub", "test_bericht", "test_altstand"}   # dazu jeder Test, der ein Kern-Modul einbindet
SCHNELL = ("--schnell", "--geaendert")                               # --geaendert: früherer Name
SEIT = "--seit"
ABBRECHEN = "--abbrechen"                                             # beim ersten Teil, der auch einzeln rot ist, alles beenden
ABBRUCH_TAKT_S = 0.2                                                 # so oft werden nach dem Abbruch noch startende Teile beendet
HILFE = ("--help", "-h")
NUR_IMPORTE = {"test_tests_laufen"}                                  # ihre Texte sind Beispielpfade, keine gelesenen Dateien
UMGEBUNG = {**os.environ, "PYTHONPATH": "app", "HO_OHNE_UPDATE": "1"}   # HO_OHNE_UPDATE: Tests fragen nie echt bei GitHub nach einer neuen Version
AUSGABE_ENDE = 3000                                                  # so viele Zeichen der Ausgabe einer roten Datei
ANZAHL_MUSTER = re.compile(r"Ran (\d+) test")
UEBERSPRUNGEN_MUSTER = re.compile(r"skipped=(\d+)")
GRENZE_TEILEN = 20.0                                                 # Sekunden; länger laufende Dateien werden in Klassen geteilt
DAUER_DATEI = os.path.join(REPO, TESTORDNER, "__pycache__", "tests_laufen_dauer.json")
LANGSAMSTE = 5
KEINE_TESTS = 5                                                      # Rückgabe von unittest bei „NO TESTS RAN“ (Basisklasse ohne eigene Tests)
UEBERSPRUNGEN_BEIM_LADEN = "unittest.case.SkipTest"                 # letzte Zeile, wenn eine Datei beim Laden SkipTest wirft
TESTCASE = "TestCase"
GEMEINSAMER_AUFBAU = "setUpClass"                                    # Methoden solcher Klassen teilen Zustand und bleiben zusammen
OHNE_TESTBEZUG = (".md", ".jpg", ".png")                             # Doku und Bilder, die kein Test liest: lösen keine Tests aus
REFERENZ_ORDNER = "doku/design/referenz/"                            # Referenzen der Design-Prüfung: Bilder ohne Testbezug
REFERENZ_TESTS = {"test_pruef_design"}                               # prüft alle Referenz-Texte über den Ordner auf Heimnetz-Angaben
VORLAGEN_ORDNER = ".claude/workflows/vorlagen/"                      # Workflow-Vorlagen
VORLAGEN_TESTS = {"test_workflow_neu", "test_ablauf_waechter"}       # lesen die Vorlagen über den Ordner, ohne jeden Dateinamen zu nennen
ZEITLIMIT_S = 900                                                    # Sekunden je Teil; ein hängender Test (wartet auf einen Anschluss) hält sonst alles auf
MERKER = os.path.join(REPO, "build", "tests-gruen.json")             # {"stand": Summe des letzten vollen grünen Laufs} für vor_dem_bau
STAND_ORDNER = ("app", TESTORDNER, "anmeldedienst", "mobil", "werkzeuge")             # was die Tests prüfen oder lesen; dazu die Werkzeuge im Stammordner
GLEICHZEITIG = max(2, (os.cpu_count() or 4) // 2)   # halbe Kernzahl: jeder Teil startet selbst Dienste, node und git; mit allen Kernen war der Rechner überlastet und Tests flackerten (Messung 19.11.2026)
STAND_DATEIEN = ("doku/design_pruefung.js",)                         # liest test_webapp
WERKZEUG_ENDUNGEN = (".py", ".mjs", ".yaml")                         # Skripte und compose.yaml (test_sicherheit, test_weitergabe_nas)
KOPIE_PRAEFIX = "tests-kopie-"                                       # Wegwerf-Ordner der Weitergabe-Kopie bei --seit (Plan 17), im Temp-Ordner
NICHT_IM_STAND = {"__pycache__", "build", ".gradle"}                 # Dauern des Läufers und Bauergebnisse (mobil/android: über 100 MB): kein Test hängt daran

Ergebnis = collections.namedtuple("Ergebnis", "modul ok anzahl ausgabe dauer uebersprungen", defaults=(0.0, 0))   # modul: Datei, Datei.Klasse oder Datei.Klasse.Methode


def testdateien():
    """Namen aller Testmodule in tests/ (ohne .py), sortiert."""
    ordner = os.path.join(REPO, TESTORDNER)
    return sorted(n[:-3] for n in os.listdir(ordner) if n.startswith(TEST_PRAEFIX) and n.endswith(".py"))


def bezuege(modul):
    """Was eine Testdatei braucht: (eingebundene Module, Texte im Quelltext). Texte decken gelesene Dateien wie „app.js“ ab.
    Bei NUR_IMPORTE zählen nur die Module."""
    with open(os.path.join(REPO, TESTORDNER, modul + ".py"), encoding="utf-8") as f:
        baum = ast.parse(f.read())
    module, texte = set(), set()
    for knoten in ast.walk(baum):
        if isinstance(knoten, ast.Import):
            module |= {a.name.split(".")[0] for a in knoten.names}
        elif isinstance(knoten, ast.ImportFrom) and knoten.module:
            module |= {knoten.module.split(".")[0], knoten.module.split(".")[-1]} | {a.name for a in knoten.names}
        elif isinstance(knoten, ast.Constant) and isinstance(knoten.value, str):
            texte.add(knoten.value.replace("\\", "/"))
    if webtext_fest(baum):
        module.add(WEB_FEST)
    return module, set() if modul in NUR_IMPORTE else texte


def webtext_namen(baum):
    """Wie eine Datei tests/webtext.py einbindet: (Modulnamen aus „import webtext [as w]“, {lokaler Name: Name in webtext} aus „from … import“)."""
    module, namen = set(), {}
    for knoten in ast.walk(baum):
        if isinstance(knoten, ast.Import):
            module |= {a.asname or a.name for a in knoten.names if a.name.split(".")[-1] == WEB_HELFER}   # „tests.webtext“ ohne Alias: nie ein Name, also nie fest
        elif isinstance(knoten, ast.ImportFrom) and (knoten.module or "").split(".")[-1] == WEB_HELFER:
            namen.update({a.asname or a.name: a.name for a in knoten.names})
        elif isinstance(knoten, ast.ImportFrom):
            module |= {a.asname or a.name for a in knoten.names if a.name == WEB_HELFER}
    return module, dict(namen)


def anderer_weg_zur_oberflaeche(baum):
    """True, wenn die Datei die Oberfläche auch ohne webtext erreichen kann: Dienst, Bündel oder HTTP eingebunden, ein Ordner durchlaufen
    (WEB_ANDERE_AUFRUFE) oder ein Text nennt den Ordner app/web."""
    for knoten in ast.walk(baum):
        if isinstance(knoten, ast.Import) and {a.name.split(".")[0] for a in knoten.names} & WEB_ANDERE_MODULE:
            return True
        if isinstance(knoten, ast.ImportFrom) and ({(knoten.module or "").split(".")[0], (knoten.module or "").split(".")[-1]} | {a.name for a in knoten.names}) & WEB_ANDERE_MODULE:
            return True
        if isinstance(knoten, ast.Attribute) and knoten.attr in WEB_ANDERE_AUFRUFE:
            return True
        if isinstance(knoten, ast.Constant) and isinstance(knoten.value, str) and knoten.value.replace("\\", "/") in WEB_ORDNER_TEXTE:
            return True
    return False


def webtext_fest(baum):
    """True, wenn die Datei webtext einbindet und darüber nur fest benannte Dateien liest: lesen/roh nur mit einem Text als erstem Argument
    (nicht app.js oder style.css, die stehen für die ganze Oberfläche), sonst nur block und ohne_kommentare. Alles andere (skripte, stile,
    GESAMT_*, WEB, berechnete Namen, lesen als Wert weitergereicht) gilt als „liest die ganze Oberfläche“; dann False, wie ohne webtext."""
    module, namen = webtext_namen(baum)
    if not module and not namen or anderer_weg_zur_oberflaeche(baum) or any("." in m for m in module):
        return False
    def webname(knoten):
        """Name in webtext, auf den knoten zeigt (webtext.x oder ein aus webtext eingebundener Name), sonst None."""
        if isinstance(knoten, ast.Attribute) and isinstance(knoten.value, ast.Name) and knoten.value.id in module:
            return knoten.attr
        return namen.get(knoten.id) if isinstance(knoten, ast.Name) else None
    erlaubt = set()                                                  # Knoten, die als Aufruf mit festem Namen geprüft sind
    for knoten in ast.walk(baum):
        if isinstance(knoten, ast.Call) and webname(knoten.func) in WEB_NAMEN_FEST:
            erstes = knoten.args[0] if knoten.args else None
            if not (isinstance(erstes, ast.Constant) and isinstance(erstes.value, str) and erstes.value not in WEB_GESAMT):
                return False
            erlaubt.add(id(knoten.func))
        elif isinstance(knoten, ast.Call) and webname(knoten.func) in WEB_NAMEN_TEXT:
            erlaubt.add(id(knoten.func))
    if any(n not in WEB_NAMEN_FEST | WEB_NAMEN_TEXT for n in namen.values()):
        return False
    return not any(webname(k) and id(k) not in erlaubt for k in ast.walk(baum) if isinstance(k, (ast.Attribute, ast.Name)))


_BEZUEGE_GEMERKT = {}


def bezuege_gemerkt(modul):
    """bezuege je Testdatei einmal je Prozess: Schlüssel Funktion, Name und Änderungszeit (Tests ersetzen bezuege per mock.patch,
    deren Ergebnisse dürfen nicht in den echten Aufruf wandern). Eine Datei mit Syntaxfehler wird nie gemerkt."""
    schluessel = (bezuege, modul, os.stat(os.path.join(REPO, TESTORDNER, modul + ".py")).st_mtime_ns)
    if schluessel not in _BEZUEGE_GEMERKT:
        _BEZUEGE_GEMERKT[schluessel] = bezuege(modul)
    return _BEZUEGE_GEMERKT[schluessel]


def klassen_der_datei(modul):
    """Syntaxbaum einer Testdatei und ihre Klassen auf oberster Ebene -> (Baum, [ClassDef])."""
    with open(os.path.join(REPO, TESTORDNER, modul + ".py"), encoding="utf-8") as f:
        baum = ast.parse(f.read())
    return baum, [k for k in baum.body if isinstance(k, ast.ClassDef)]


def ist_hilfsklasse(modul, klasse):
    """Ob die Klasse in dieser Testdatei steht, dort aber von keinem TestCase erbt (etwa eine verstellbare Uhr). Fehlt die Datei oder reicht sie
    die Klasse nur weiter, False: Lieber eine Klasse zu viel starten als einen Test auslassen."""
    if not os.path.isfile(os.path.join(REPO, TESTORDNER, modul + ".py")):
        return False
    return any(k.name == klasse for k in klassen_der_datei(modul)[1]) and klasse not in testklassen(modul)


def fremde_testbasen(baum, klassen):
    """Basisklassen (Schreibweise wie in der Datei) aus anderen Testdateien, die von TestCase erben; sonst fehlten ihre Erben beim Teilen.
    Hilfsmodule (tests.speicherziel) und Hilfsklassen anderer Testdateien liefern keine Tests."""
    # mit und ohne Paketnamen (from tests.test_x import Basis, from test_x import Basis), wie die meisten Testdateien importieren
    herkunft = {a.asname or a.name: (k.module.removeprefix(TESTORDNER + "."), a.name) for k in baum.body if isinstance(k, ast.ImportFrom)
                and (k.module or "").removeprefix(TESTORDNER + ".").startswith(TEST_PRAEFIX) for a in k.names}
    # ebenso über ein eingebundenes Testmodul (import test_x as ts oder from tests import test_x as ts; class K(ts.Basis))
    module = {a.asname or a.name: a.name for k in baum.body if isinstance(k, ast.Import) or isinstance(k, ast.ImportFrom) and k.module == TESTORDNER
              for a in k.names if a.name.startswith(TEST_PRAEFIX)}
    for b in (b for k in klassen for b in k.bases if isinstance(b, ast.Attribute) and isinstance(b.value, ast.Name) and b.value.id in module):
        herkunft[ast.unparse(b)] = (module[b.value.id], b.attr)
    basen = {ast.unparse(b) for k in klassen for b in k.bases}
    return {b for b in basen & herkunft.keys() if not ist_hilfsklasse(*herkunft[b])}


def testklassen(modul):
    """Testklassen einer Datei mit den Methoden, die einzeln laufen dürfen: Klassen auf oberster Ebene, die (auch über Klassen derselben oder
    einer anderen Testdatei) von einem TestCase erben. Einzeln nur bei Klassen direkt von TestCase ohne GEMEINSAMER_AUFBAU, sonst leer
    (geerbte Tests, geteilter Zustand)."""
    baum, klassen = klassen_der_datei(modul)
    tests = fremde_testbasen(baum, klassen)
    while True:
        neu = {k.name for k in klassen if any(ast.unparse(b).endswith(TESTCASE) or ast.unparse(b) in tests for b in k.bases)} - tests
        if not neu:
            return {k.name: einzeln_startbar(k) for k in klassen if k.name in tests}
        tests |= neu


def einzeln_startbar(klasse):
    """Testmethoden der Klasse, wenn jede für sich laufen kann, sonst leer."""
    namen = [f.name for f in klasse.body if isinstance(f, ast.FunctionDef)]
    nur_testcase = all(ast.unparse(b).endswith(TESTCASE) for b in klasse.bases)
    return [n for n in namen if n.startswith(TEST_PRAEFIX)] if nur_testcase and GEMEINSAMER_AUFBAU not in namen else []


def teilen(modul, dauer):
    """Teile einer Datei: über der Grenze ihre Klassen; eine lange oder noch ungemessene Klasse, deren Methoden einzeln laufen dürfen, in diese Methoden."""
    if dauer.get(modul, 0) <= GRENZE_TEILEN:
        return [modul]
    try:
        klassen = testklassen(modul)
    except SyntaxError:                                              # gerade in Arbeit: ganz starten, dann meldet sie sich rot
        return [modul]
    teile = []
    for klasse, methoden in klassen.items():
        name = f"{modul}.{klasse}"
        lang = dauer.get(name, GRENZE_TEILEN + 1) > GRENZE_TEILEN and methoden
        teile += [f"{name}.{m}" for m in methoden] if lang else [name]
    return teile or [modul]


def einheiten(module, dauer):
    """Was parallel startet (Datei, „Datei.Klasse“ oder „Datei.Klasse.Methode“), nach letzter Dauer absteigend."""
    def geschaetzt(einheit):
        """Gemerkte Dauer der Einheit, sonst die ihres nächsten gemessenen Ganzen."""
        teile = einheit.split(".")
        return next((dauer[".".join(teile[:i])] for i in range(len(teile), 0, -1) if ".".join(teile[:i]) in dauer), 0)
    return sorted((e for m in module for e in teilen(m, dauer)), key=lambda e: -geschaetzt(e))


def dauer_je_datei(ergebnisse):
    """Laufzeit je Einheit, dazu je Klasse und Datei die Summe ihrer Teile."""
    dauer = {}
    for e in ergebnisse:
        teile = e.modul.split(".")
        for i in range(1, len(teile) + 1):
            name = ".".join(teile[:i])
            dauer[name] = dauer.get(name, 0) + e.dauer
    return dauer


def dauer_lesen():
    """Gemerkte Laufzeiten des letzten Laufs (leer, wenn es keine gibt)."""
    try:
        with open(DAUER_DATEI, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def dauer_merken(dauer):
    """Ergänzt die gemerkten Laufzeiten um die neuen Werte."""
    os.makedirs(os.path.dirname(DAUER_DATEI), exist_ok=True)
    with open(DAUER_DATEI, "w", encoding="utf-8") as f:
        json.dump({**dauer_lesen(), **dauer}, f, indent=1, sort_keys=True)


def liest_datei(texte, pfad):
    """True, wenn ein Text der Testdatei den Dateinamen (mit Endung) oder den Pfad nennt."""
    name = os.path.basename(pfad)
    return any(t == name or t.endswith("/" + name) for t in texte)


def ist_modul(pfad):
    """True für einbindbare Python-Dateien (app/*.py und Skripte im Stammordner)."""
    return pfad.endswith(".py") and os.path.dirname(pfad) in MODUL_ORDNER


def treffer_fuer(pfad, bezug):
    """Testdateien, die zu einer geänderten Datei gehören (leer: unbekannt)."""
    stamm = os.path.basename(pfad)[:-3]
    treffer = {t for t, (module, texte) in bezug.items() if (ist_modul(pfad) and stamm in module) or liest_datei(texte, pfad)}
    if pfad.startswith(WEB_ORDNER):
        treffer |= WEB_TESTS | {t for t, (module, _) in bezug.items() if WEB_HELFER in module and WEB_FEST not in module}
    if os.path.dirname(pfad) == TESTORDNER:                           # Hilfsmodul in tests/: auch die Tests der Werkzeuge, die es einbinden
        treffer |= {t for t, (module, _) in bezug.items() if module & HELFER_IN_WERKZEUGEN.get(stamm, set())}
    if pfad.startswith(ZUSTAENDE_ORDNER):
        treffer |= ZUSTAENDE_TESTS | {t for t, (module, texte) in bezug.items() if DESIGN_MODUL in module or liest_datei(texte, DESIGN_SKRIPT)}
    if ist_modul(pfad) and os.path.dirname(pfad).split("/")[0] == "app":
        treffer |= APP_MODUL_TESTS | (ALTSTAND_TESTS if stamm in ALTSTAND_MODULE else set())
    if os.path.dirname(pfad) == KERN_ORDNER and stamm in RECHENKERN:   # die vier rufen einander: was eines einbindet, hängt an allen
        treffer |= RECHENKERN_TESTS | {t for t, (module, _) in bezug.items() if module & RECHENKERN}
    if pfad.startswith(WIE_SERVER):
        treffer |= treffer_fuer(SERVER, bezug)
    if pfad.startswith(WIE_ANMELDEDIENST):
        treffer |= treffer_fuer(ANMELDEDIENST, bezug)
    if pfad.startswith(VORLAGEN_ORDNER):
        treffer |= VORLAGEN_TESTS & set(bezug)
    if pfad.startswith(REFERENZ_ORDNER) and pfad.endswith(".txt"):
        treffer |= REFERENZ_TESTS & set(bezug)
    return treffer


_NENNER_GEMERKT = {}
NENNER_ENDUNGEN = (".py", ".js", ".mjs")                             # Dateien, die eine andere Datei beim Namen nennen können
NENNER_UNTEN = ("app", "werkzeuge", "anmeldedienst", "mobil")        # dazu die Dateien im Stammordner; nie tests/, doku/ und NICHT_IM_STAND


def nenner_texte():
    """(Pfad mit /, Text) aller Nenner-Dateien im Repo, einmal je Prozess und Wurzel gemerkt (das Lesen kostet; Tests ersetzen REPO)."""
    if REPO not in _NENNER_GEMERKT:
        liste = []
        for unten in ("",) + NENNER_UNTEN:
            for ordner, unter, dateien in os.walk(os.path.join(REPO, unten)):
                unter[:] = [] if not unten else [u for u in unter if u not in NICHT_IM_STAND and u != "node_modules"]
                for name in dateien:
                    if name.endswith(NENNER_ENDUNGEN):
                        voll = os.path.join(ordner, name)
                        with open(voll, encoding="utf-8", errors="replace") as f:
                            liste.append((os.path.relpath(voll, REPO).replace("\\", "/"), f.read()))
        _NENNER_GEMERKT[REPO] = liste
    return _NENNER_GEMERKT[REPO]


def nennende_dateien(pfad):
    """Pfade der Dateien im Repo, die den Dateinamen von pfad nennen (mit Endung; bei Python/JS auch als ganzes Wort ohne Endung), ohne pfad selbst.
    Andere Endungen nur mit Endung, sonst träfe ein Wort wie „unbekannt“ halb Repo."""
    name, stamm = os.path.basename(pfad), os.path.splitext(os.path.basename(pfad))[0]
    muster = re.compile(r"(?<![\w])" + re.escape(stamm) + r"(?![\w])") if pfad.endswith(NENNER_ENDUNGEN) else None
    return [p for p, text in nenner_texte() if p != pfad and (name in text or (muster and muster.search(text)))]


def betroffene_tests(geaendert, alle=None):
    """Testmodule zu den geänderten Pfaden (Schreibweise wie git, mit /).
    Eine geänderte Testdatei läuft selbst mit, eine gelöschte nicht, eine mit Syntaxfehler immer. Ist eine Datei keiner Testdatei zuzuordnen, gelten die Tests der Dateien, die sie
    beim Namen nennen (eine Stufe, nennende_dateien); bleibt auch das leer, laufen alle.
    shortcut: nur Bezüge über Import, Dateiname und eine Nenn-Stufe; was weiter durchschlägt, fängt der volle Lauf vor dem Bau."""
    alle = testdateien() if alle is None else alle
    bezug, kaputt = {}, set()
    for t in alle:
        try:
            bezug[t] = bezuege_gemerkt(t)
        except SyntaxError:                                          # gerade in Arbeit: läuft mit und meldet sich rot
            kaputt.add(t)
    wahl = set()
    for pfad in (p.replace("\\", "/") for p in geaendert):
        name = os.path.basename(pfad)
        if os.path.dirname(pfad) == TESTORDNER and name.startswith(TEST_PRAEFIX) and name.endswith(".py"):
            wahl |= {name[:-3]} & set(alle)
            continue
        treffer = treffer_fuer(pfad, bezug)
        if not treffer and not (pfad.endswith(OHNE_TESTBEZUG) or pfad.startswith(REFERENZ_ORDNER)):
            for nenner in nennende_dateien(pfad):
                treffer |= treffer_fuer(nenner, bezug)
        if not treffer:
            if pfad.endswith(OHNE_TESTBEZUG) or pfad.startswith(REFERENZ_ORDNER):
                continue
            return list(alle)
        wahl |= treffer | kaputt | (set() if pfad.endswith(OHNE_TESTBEZUG) else IMMER_BEI_AENDERUNG)   # Doku ist keine Änderung am Code
    return sorted(wahl & set(alle))


def git_liste(*argumente):
    """Pfadliste aus einem git-Befehl im Projektordner."""
    p = subprocess.run(["git", *argumente], cwd=REPO, capture_output=True, text=True, encoding="utf-8", check=True)
    return [z for z in p.stdout.splitlines() if z]


def geaenderte_dateien(seit=""):
    """Geänderte (Arbeitsbaum gegen den Abzweig von seit, ohne Angabe gegen HEAD, auch gelöschte) und neue, nicht ignorierte Dateien.
    Der Abzweig (merge-base), damit, was seit ihm nur in seit dazukam (main läuft weiter), nicht als eigene Änderung zählt.
    Fehler: subprocess.CalledProcessError, wenn git den Stand nicht kennt."""
    basis = git_liste("merge-base", seit, "HEAD")[0] if seit else "HEAD"
    return git_liste("diff", "--name-only", basis, "--") + git_liste("ls-files", "--others", "--exclude-standard")


def seit_wert(argumente):
    """Der Stand hinter --seit ("" ohne --seit). Fehler: ValueError ohne Wert oder mit einem Wert, der mit „-“ beginnt (wäre ein Schalter für git)."""
    if SEIT not in argumente:
        return ""
    i = argumente.index(SEIT) + 1
    if i >= len(argumente) or argumente[i].startswith("-"):
        raise ValueError(f"{SEIT} braucht einen Stand (Zweig, Tag oder Commit)")
    return argumente[i]


def dateinamen(argumente):
    """Argumente ohne Schalter, außer dem Stand hinter --seit: Der Testläufer nimmt keine Dateinamen. -> Liste (leer: keine)."""
    seit = argumente.index(SEIT) + 1 if SEIT in argumente else -1
    return [a for i, a in enumerate(argumente) if not a.startswith("-") and i != seit]


def auswahl(argumente):
    """Die Testdateien zum Aufruf: alle, mit --schnell oder --seit nur die betroffenen. -> (Testdateien, geänderte Pfade; leer ohne Schalter).
    Fehler: ValueError mit Meldung für die Person."""
    if not (SEIT in argumente or any(s in argumente for s in SCHNELL)):
        return testdateien(), []
    seit = seit_wert(argumente)
    try:
        geaendert = geaenderte_dateien(seit)
    except subprocess.CalledProcessError:
        raise ValueError(f"git kennt den Stand nicht: {seit or 'HEAD'}") from None
    return betroffene_tests(geaendert), geaendert


def geaenderte_testdateien(geaendert):
    """Testdateien unter den geänderten Pfaden, die es noch gibt (ohne .py), sortiert."""
    namen = {os.path.basename(p)[:-3] for p in (p.replace("\\", "/") for p in geaendert)
             if os.path.dirname(p) == TESTORDNER and os.path.basename(p).startswith(TEST_PRAEFIX) and p.endswith(".py")}
    return sorted(n for n in namen if os.path.isfile(os.path.join(REPO, TESTORDNER, n + ".py")))


def in_kopie(namen):
    """Plan 17: Die Testdateien namen in einer frisch gebauten Weitergabe-Kopie (release.kopie_zusammenstellen, wie die Probe des Releases) im
    Wegwerf-Ordner, parallel; nur die, die es in der Kopie gibt (weitergabe_bauen.OHNE_TESTS fehlen dort). Wie in der Suite läuft eine rote Datei
    einzeln nach und gilt grün dann als grün (nachlaufen). Der Ordner ist danach weg.
    -> Ergebnisse, None ohne die Bauwerkzeuge (etwa in der Weitergabe-Kopie selbst). Fehler: SystemExit oder OSError beim Zusammenstellen."""
    try:
        from werkzeuge.bauen import release
    except ImportError:
        return None
    with tempfile.TemporaryDirectory(prefix=KOPIE_PRAEFIX, ignore_cleanup_errors=True) as ordner:
        release.kopie_zusammenstellen(ordner)
        da = [n for n in namen if os.path.isfile(os.path.join(ordner, TESTORDNER, n + ".py"))]
        with concurrent.futures.ThreadPoolExecutor(max_workers=GLEICHZEITIG) as pool:
            ergebnisse = list(pool.map(lambda n: lauf(n, ordner), da))
        rot, flackernd = nachlaufen(ergebnisse, lambda n: lauf(n, ordner))
    return [e for e in ergebnisse if e.ok] + [e._replace(ok=True) for e in flackernd] + rot


def kopie_berichten(namen):
    """in_kopie(namen) mit Bericht in eigenen Worten (nie „rot: N,“ oder „übersprungen: N,“ wie die Zusammenfassung, die release.py liest).
    -> True, wenn grün oder nicht prüfbar."""
    try:
        ergebnisse = in_kopie(namen)
    except (SystemExit, OSError) as fehler:
        print(f"Kopie: nicht zusammengestellt ({fehler})")
        return False
    if ergebnisse is None:
        print("Kopie: nicht geprüft (die Bauwerkzeuge fehlen hier, etwa in der Weitergabe-Kopie)")
        return True
    falsch = [e for e in ergebnisse if not e.ok]
    for e in falsch:
        print(f"KOPIE ROT {e.modul}\n{e.ausgabe}\n")
    print(f"Kopie (Weitergabe): {len(ergebnisse)} geänderte Testdateien, " + (f"{len(falsch)} davon rot" if falsch else "alle grün"))
    return not falsch


def ist_gruen(rueckgabe):
    """True, wenn unittest ohne Fehler endete; eine Basisklasse ohne Tests zählt als grün."""
    return rueckgabe in (0, KEINE_TESTS)


def lauf(modul, ordner=None, laufend=None):
    """Startet ein Testmodul, eine Testklasse oder eine Testmethode (Datei.Klasse.Methode) in eigenem Prozess im Projekt ordner (Vorgabe: REPO)
    und liefert das Ergebnis mit Dauer. Nach ZEITLIMIT_S wird der Prozess samt allem, was er gestartet hat, beendet; das Ergebnis ist rot mit
    „Zeitüberschreitung“. laufend: Menge, in der der Prozess steht, solange er läuft (abbrechend beendet sie)."""
    start = time.perf_counter()
    with tempfile.TemporaryFile() as fehler:                         # Datei statt Pipe: ein weiterlaufender Enkelprozess (Dienst) hielte die Pipe offen
        p = subprocess.Popen([sys.executable, "-m", "unittest", f"{TESTORDNER}.{modul}"], cwd=ordner or REPO, env=UMGEBUNG,
                             stdout=subprocess.DEVNULL, stderr=fehler, start_new_session=os.name != "nt")
        if laufend is not None:
            laufend.add(p)
        try:
            rueckgabe = p.wait(timeout=ZEITLIMIT_S)
        except subprocess.TimeoutExpired:
            _baum_beenden(p)
            return Ergebnis(modul, False, 0, f"Zeitüberschreitung: nach {ZEITLIMIT_S} s beendet", time.perf_counter() - start)
        finally:
            if laufend is not None:
                laufend.discard(p)
        fehler.seek(0)
        ausgabe = fehler.read().decode("utf-8", errors="replace")
    if beim_laden_uebersprungen(rueckgabe, ausgabe):
        return Ergebnis(modul, True, 0, ausgabe[-AUSGABE_ENDE:], time.perf_counter() - start, 1)
    anzahl, uebersprungen = zahlen(ausgabe)
    return Ergebnis(modul, ist_gruen(rueckgabe), anzahl, ausgabe[-AUSGABE_ENDE:], time.perf_counter() - start, uebersprungen)


def beim_laden_uebersprungen(rueckgabe, ausgabe):
    """True, wenn die Datei beim Laden SkipTest warf (etwa fehlende Bauwerkzeuge in der Weitergabe-Kopie): `python -m unittest <Datei>`
    fängt das anders als discover nicht ab und endet rot mit dem SkipTest als letzter Zeile."""
    zeilen = ausgabe.rstrip().splitlines()
    return rueckgabe != 0 and bool(zeilen) and zeilen[-1].startswith(UEBERSPRUNGEN_BEIM_LADEN)


def zahlen(ausgabe):
    """Liest aus der Ausgabe von unittest (anzahl, uebersprungen); ein in setUpClass übersprungener Teil zählt 0 gelaufen, 1 übersprungen."""
    anzahl, uebersprungen = ANZAHL_MUSTER.search(ausgabe), UEBERSPRUNGEN_MUSTER.search(ausgabe)
    return int(anzahl[1]) if anzahl else 0, int(uebersprungen[1]) if uebersprungen else 0


def auffaellige_dateien(ergebnisse):
    """Dateien, in denen kein Test wirklich lief: (ganz übersprungen, ohne Tests), je sortierte Namen. Beides bleibt grün, wird aber genannt.
    shortcut: eine Datei mit einer in setUpClass übersprungenen Klasse und gleich vielen gelaufenen Tests gilt als ganz übersprungen (unittest zählt beides gleich)."""
    je_datei = collections.defaultdict(lambda: [0, 0])
    for e in (e for e in ergebnisse if e.ok):                       # rote Teile meldet berichten schon als ROT
        je_datei[e.modul.split(".")[0]][0] += e.anzahl
        je_datei[e.modul.split(".")[0]][1] += e.uebersprungen
    return (sorted(d for d, (n, s) in je_datei.items() if s and n <= s),
            sorted(d for d, (n, s) in je_datei.items() if not n and not s))


def _baum_beenden(p):
    """Beendet einen Testprozess samt allem, was er gestartet hat (Dienst, Chrome), und wartet auf sein Ende."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
    else:
        with contextlib.suppress(ProcessLookupError):                # schon von selbst beendet
            os.killpg(p.pid, signal.SIGKILL)
    p.wait()


def nachlaufen(ergebnisse, einzeln=lauf):
    """Lässt jede rote Datei einzeln nachlaufen. Rückgabe (rot, flackernd): rot mit dem Einzel-Ergebnis, flackernd mit dem Ergebnis unter Last."""
    rot, flackernd = [], []
    for e in ergebnisse:
        if not e.ok:
            nochmal = einzeln(e.modul)
            (flackernd if nochmal.ok else rot).append(e if nochmal.ok else nochmal)
    return rot, flackernd


def abbrechend(teile):
    """Wie der parallele Lauf mit nachlaufen, aber für --abbrechen: Eine rote Datei läuft sofort noch einmal (noch unter Last); ist sie auch dann
    rot, werden alle laufenden Teile beendet, und sie läuft ein drittes Mal allein. Erst allein rot zählt sie rot, und es startet nichts mehr;
    allein grün flackert sie, und die beendeten und übrigen Teile laufen danach weiter. -> (Ergebnisse der fertigen Teile, rot, flackernd)."""
    laufend, ergebnisse, flackernd, gelesen = set(), [], [], set()
    with concurrent.futures.ThreadPoolExecutor(max_workers=GLEICHZEITIG) as pool:
        offen = {pool.submit(lauf, teil, None, laufend): teil for teil in teile}
        for fertig in concurrent.futures.as_completed(offen):
            e = fertig.result()
            gelesen.add(fertig)
            ergebnisse.append(e)
            if e.ok:
                continue
            if lauf(e.modul).ok:
                flackernd.append(e)
                continue
            _alle_beenden(offen, laufend)
            break
        else:
            return ergebnisse, [], flackernd
    allein = lauf(e.modul)                                       # Pool beendet: kein anderer Teil läuft mehr
    if not allein.ok:
        return ergebnisse, [allein], flackernd
    mehr, rot, weiter_flackernd = abbrechend([t for f, t in offen.items() if f not in gelesen])
    return ergebnisse + mehr, rot, flackernd + [e] + weiter_flackernd


def _alle_beenden(offen, laufend):
    """Bricht nicht gestartete Teile ab und beendet laufende, bis alle Teile in offen fertig sind (auch solche, die gerade noch starteten)."""
    for f in offen:
        f.cancel()
    while not all(f.done() for f in offen):
        for p in list(laufend):
            _baum_beenden(p)
        time.sleep(ABBRUCH_TAKT_S)


def berichten(ergebnisse, rot, flackernd, dauer):
    """Gibt rote und flackernde Dateien mit Ausgabe aus, dann ganz übersprungene und leere Dateien, danach die Zusammenfassung.
    Die Zusammenfassung behält „rot: N,“ (Gate in release.py) und nennt „übersprungen: N“."""
    ganz_uebersprungen, ohne_tests = auffaellige_dateien(ergebnisse)
    for d in ganz_uebersprungen:
        print(f"ÜBERSPRUNGEN {d} (alle Tests übersprungen)")
    for d in ohne_tests:
        print(f"LEER {d} (ohne Tests: kein Test gelaufen)")
    for e in rot:
        print(f"ROT {e.modul} (unter Last rot, einzeln rot)\n{e.ausgabe}\n")
    for e in flackernd:
        print(f"FLACKERT {e.modul} (unter Last rot, einzeln grün)\n{e.ausgabe}\n")
    for e in sorted(ergebnisse, key=lambda e: -e.dauer)[:LANGSAMSTE]:
        print(f"  {e.dauer:6.1f} s  {e.modul}")
    print(f"{sum(e.anzahl for e in ergebnisse)} Tests in {len({e.modul.split(".")[0] for e in ergebnisse})} Dateien ({len(ergebnisse)} Teile), rot: {len(rot)}, flackert: {len(flackernd)}, übersprungen: {sum(e.uebersprungen for e in ergebnisse)}, Dauer {dauer:.1f} s")


def main(argumente):
    """Wählt die Testdateien, lässt sie parallel laufen und meldet das Ergebnis; mit --seit danach die geänderten Testdateien in einer frischen
    Weitergabe-Kopie (kopie_berichten). Rückgabe: 0 grün, 1 rot (auch in der Kopie), 2 falscher Aufruf.
    Der Lauf hält einen Platz der Lauf-Sperre (werkzeuge/lauf_sperre.py) und wartet, solange zwei andere schwere Läufe laufen.
    Ordner der Plätze: Umgebung LAUF_SPERRE_ORDNER (Vorgabe <Temp>/zeiterfassung-laeufe); abschalten mit LAUF_SPERRE=aus."""
    start = time.perf_counter()
    if any(a in HILFE for a in argumente):
        print(__doc__)
        return 0
    unbekannt = [a for a in argumente if a.startswith("-") and a not in (SEIT, ABBRECHEN, *SCHNELL)]
    if unbekannt:                                                    # sonst liefe bei einem Tippfehler still die volle Suite
        print(f"Unbekannter Schalter: {', '.join(unbekannt)} (Hilfe: --help)")
        return 2
    namen = dateinamen(argumente)
    if namen:                                                        # früher liefen dann still alle Tests
        print(f"Dateinamen filtern nicht: {', '.join(namen)}. Eine Datei: py -3.15 -m unittest tests.<name> (Hilfe: --help)")
        return 2
    try:
        module, geaendert = auswahl(argumente)
    except ValueError as e:
        print(e)
        return 2
    if not module:
        print("Keine betroffenen Testdateien.")
        return 0
    print(f"Alle {len(module)} Testdateien" if module == testdateien() else "Testdateien: " + ", ".join(module))
    with lauf_sperre.platz("tests_laufen"):                         # höchstens zwei schwere Läufe auf dem Rechner
        if ABBRECHEN in argumente:
            ergebnisse, rot, flackernd = abbrechend(einheiten(module, dauer_lesen()))
            if rot:
                print(f"Abgebrochen ({ABBRECHEN}): {rot[0].modul} auch einzeln rot, übrige Teile beendet")
        else:
            with concurrent.futures.ThreadPoolExecutor(max_workers=GLEICHZEITIG) as pool:
                ergebnisse = list(pool.map(lauf, einheiten(module, dauer_lesen())))
            rot, flackernd = nachlaufen(ergebnisse)
        abgebrochen = ABBRECHEN in argumente and bool(rot)
        if not abgebrochen:                                         # nach einem Abbruch fehlen Dauern: die alten bleiben
            dauer_merken(dauer_je_datei(ergebnisse))
        berichten(ergebnisse, rot, flackernd, time.perf_counter() - start)
        kopie = geaenderte_testdateien(geaendert) if SEIT in argumente and not abgebrochen else []   # abgebrochen: keine Kopie bauen
        kopie_gruen = kopie_berichten(kopie) if kopie else True     # startet selbst Testprozesse, daher noch im Platz
    return 1 if rot or not kopie_gruen else 0


def _stand():
    """Prüfsumme über alles, was die Tests prüfen oder lesen: STAND_ORDNER ohne NICHT_IM_STAND, STAND_DATEIEN und die Werkzeuge im Stammordner
    (WERKZEUG_ENDUNGEN). shortcut: Doku (*.md) und Bilder zählen nicht, obwohl einzelne Tests sie lesen; wer nur sie ändert, testet vor dem Bau
    von Hand (py -3.15 tests_laufen.py)."""
    dateien = [os.path.join(REPO, d) for d in STAND_DATEIEN if os.path.isfile(os.path.join(REPO, d))]
    dateien += [e.path for e in os.scandir(REPO) if e.is_file() and e.name.endswith(WERKZEUG_ENDUNGEN)]
    for ordner in STAND_ORDNER:
        for o, unter, ds in os.walk(os.path.join(REPO, ordner)):
            unter[:] = [u for u in unter if u not in NICHT_IM_STAND]
            dateien += [os.path.join(o, d) for d in ds]
    summe = hashlib.sha256()
    for datei in sorted(dateien):
        with open(datei, "rb") as f:
            summe.update(os.path.relpath(datei, REPO).replace(os.sep, "/").encode() + b"\0" + f.read() + b"\0")
    return summe.hexdigest()


def _gemerkt():
    """Summe des letzten vollen grünen Laufs, leer, wenn es keinen gibt."""
    try:
        with open(MERKER, encoding="utf-8") as f:
            return json.load(f).get("stand", "")
    except (OSError, ValueError, AttributeError):
        return ""


def vor_dem_bau():
    """Für die Bauskripte: alle Tests; rot bricht den Bau ab (SystemExit). Ein Stand, der schon vollständig grün getestet ist, läuft nicht noch einmal.
    Gemerkt wird nur, wenn sich während des Laufs nichts geändert hat. TESTS=aus schaltet die Tests bewusst ab."""
    if os.environ.get("TESTS", "").lower() == "aus":
        print("Tests: abgeschaltet (TESTS=aus).")
        return
    stand = _stand()
    if _gemerkt() == stand:
        print("Tests: dieser Stand ist schon grün getestet.")
        return
    if main([]):
        sys.exit("Abbruch: Tests rot (py -3.15 tests_laufen.py). Erst beheben, dann bauen.")
    if _stand() == stand:
        os.makedirs(os.path.dirname(MERKER), exist_ok=True)
        with open(MERKER, "w", encoding="utf-8") as f:
            json.dump({"stand": stand}, f)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
