# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Hilfe (Runde 2.7): Abschnitte nach Fassung und Modulen, Wege über weg(), geltende Regeln statt Werte ab Werk.

Die Seite „Hilfe“ läuft in Node mit erfundenen Regeln (nur Anzeige, keine Datenbank). Der Wege-Baustein (bausteine/bereiche.js) ist der echte,
damit ein Weg zu einer Seite, die es nicht gibt, auffällt."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))                # tests/webtext.py (bei „-m unittest tests.…“ nicht von selbst auf dem Pfad)
import webtext  # noqa: E402

# Schlüssel, die diese Runde neu oder neu geschrieben hat (Auftrag 2.7)
NEU = ("aufbau", "plus_taste", "tag_blatt", "monat_raster", "rueckgaengig", "startwerte", "sondertage", "monatsnachweis",
       "jahreswechsel", "zeitformat", "eigene_feiertage", "kurzbefehle", "daten_pruefen", "gleitzeit_verlauf", "update", "app_pruefen",
       "andere_rechner", "datenschutz", "anfang", "buchen", "zutun", "quote", "krank", "abschnitte", "feiertage", "sync", "anmeldedienst",
       "sicherung", "aussehen")
# Ketten mit „→“, die keine Wege der App sind: Schritte bei GitHub, das Teilen-Menü des Handys, das Blatt eines Tages (Titel ist das Datum), Werte vorher → nachher
WEGE_FREMD = ("+", "Profilbild", "Personal access tokens", "Permissions", "Teilen", "Tag bearbeiten", "${j.vor}", "Settings",
              "Android-App unter Daten")                                     # Weg in der App eines anderen Geräts (Meine Geräte am Server)
SEITE_MEHR = {"sync": ("darstellung.js",)}                                     # Karten der Synchronisierung zeichnet die Grundlage
TITEL_LANG = 5                                                                  # kürzere Titel („Wie funktioniert der Urlaub?“) dürfen sich in einem Wort gleichen
BOESE = '<img src=x onerror="alert(1)">'
KONFIG = {"ho_grenze": 80, "ho_modus": "grenze", "gleittage_max": 20, "familientage_max": 10, "fasching_std": 4, "bundesland": "BY",
          "heiligabend_frei": True, "silvester_frei": True, "wochenstunden": 39.5, "arbeitstage": "Mo,Di,Mi,Do,Fr", "zeitformat": "hhmm",
          "zutun_sicherung_tage": 60, "zutun_saldo_grenze": 40, "zutun_saldo_minus": 40, "pausen": [[360, 30]], "urlaub_tage": 30,
          "kind_krank_dienst": "gesetzlich", "himmelfahrt_frei": False,
          "gleitzeit_kappung": "dienst", "kappung_stichtag": "09-30", "kappung_grenze_min": 3000, "kappung_ab_jahr": 2027}                  # Werte wie ab Werk (konfig.STANDARD und Büro + Homeoffice)
# Einzeilige Definitionen aus der Grundlage, die die Hilfe so nutzt, wie die App sie hat (Modus, Wege, Module, Pausen, Dienstverhältnis)
ECHT = ("const esc =", "const kl =", "const komma =", "const modulAn =", "const hoModus =", "const mitGrenze =", "const einOrt =", "const navWeg =",
        "const SEITE_MODUL =", "const SONDERTAGE_MODULE =", "const MIT_SYNC =", "const HO_MODI =", "const pausenText =", "const KIND_KRANK_DIENSTE =", "const ZUTUN_RELEASE =",
        "const aufzaehlung =", "const kappungTag =", "const KAPPZEIT_AB =", "const REGELZEIT_VORGABE =", "const TAGESGRENZE_VORGABE =", "const kappRegeln =", "const ZEHN_STUNDEN_MIN =", "function freigabeGrenze(", "const WIKI =", "const wikiLink =", "const ISSUES =", "const QUELLTEXT =")


def _helfer() -> str:
    """Einzeilige Helfer der Grundlage (esc, kl, komma, modulAn …) aus dem Quelltext, nicht nachgebaut."""
    aus = [z for z in webtext.lesen(webtext.GESAMT_SKRIPT).splitlines() if z.startswith(ECHT)]
    return "\n".join(aus)


def hilfe(konfig: dict = None, plattform: str = "server", handy: bool = False, **mehr) -> dict:
    """Zeichnet die Seite in Node und gibt {html, schluessel, titel} zurück. mehr: PERSON, ADMIN, FERN, NETZ (Werte der Fassung)."""
    return in_node("\n".join([
        "(async () => { const html = await seiteHilfe(); const schluessel = [...html.matchAll(/data-abschnitt=\"(\\w+)\"/g)].map(m => m[1]);",
        "  const titel = [...html.matchAll(/<summary[^>]*>([^<]*)<\\/summary>/g)].map(m => m[1]);",
        "  console.log(JSON.stringify({html, schluessel, titel})); })();"]), konfig, plattform, handy, **mehr)


def hilfe_zahlen() -> list:
    """Die Zahlen aus grundlage.js, die die Hilfe als Platzhalter nennt (Sync-Passwort, Code und Zugang am Handy), wie im Bündel."""
    return [z for z in webtext.lesen("grundlage.js").splitlines() if z.startswith(("const SYNC_TAKT ", "const SYNC_WARTET_MS ", "const SYNC_PASSWORT_MIN ", "const HANDY_CODE_MINUTEN ", "const HANDY_TAGE ", "const HANDY_HOECHST_TAGE "))]


def in_node(schluss: str, konfig: dict = None, plattform: str = "server", handy: bool = False, **mehr):
    """Lädt die Seite „Hilfe“ in Node, führt danach schluss aus und gibt dessen Ausgabe (console.log, JSON) zurück.
    mehr: PERSON, ADMIN, FERN, NETZ, UPDATE (Antwort von GET /update; None: die API meldet einen Fehler), DEMO (Antwort von GET /demo),
    JAHR (angesehenes Jahr), HEUTE (Datum von heute), HOST (Rechnername der Seite, z. B. „konto.github.io“), HASH (Adresse, z. B. „#/hilfe/pause“), RUECK (Name der Seite, von der das „?“ kam)
    und KONFIG_ZEILE (eigene Zeile „let KONFIG = …;“ statt der Regeln aus konfig)."""
    glob = {"PERSON": "", "ADMIN": False, "FERN": False, "NETZ": False, "UPDATE": {"an": True}, "DEMO": None, "JAHR": 2026, "HEUTE": "2026-06-01",
            "HASH": "#/hilfe", "RUECK": "", "HOST": "localhost",
            "KONFIG_ZEILE": f"let KONFIG = {json.dumps({**KONFIG, **(konfig or {})})};", **mehr}
    prog = "\n".join([
        f"{glob['KONFIG_ZEILE']} let PLATTFORM = {json.dumps(plattform)}; let jahr = {glob['JAHR']}; const heute = new Date({json.dumps(glob['HEUTE'] + 'T12:00')});",
        f"let DEMO = {json.dumps(glob['DEMO'])};",
        f"let PERSON = {json.dumps(glob['PERSON'])}, ADMIN = {json.dumps(glob['ADMIN'])}, FERN = {json.dumps(glob['FERN'])}, NETZ = {json.dumps(glob['NETZ'])};",
        f"const document = {{body: {{dataset: {{design: {json.dumps('handy' if handy else 'web')}}}}}}}; let APP_VERSION = '20261120.0000'; const versionText = v => v;",
        f"const location = {{hostname: {json.dumps(glob['HOST'])}, pathname: '/', hash: {json.dumps(glob['HASH'])}}}, window = globalThis;",
        f"const history = {{state: {json.dumps({'hilfeVon': glob['RUECK']} if glob['RUECK'] else None)}, replaceState() {{}}}};",
        "const hashTeile = () => (location.hash.replace(/^#\\/?/, '') || 'start').split('/'), RUECK_MS = 15000, VERSION_TAKT = 900000;",
        "const SEITEN = {}, zeigen = () => {}; class ResizeObserver { observe() {} disconnect() {} }",
        "const BUNDESLAENDER = {BY: 'Bayern', NW: 'Nordrhein-Westfalen'};",
        "const zeitText =m => String(Math.floor(m / 60)).padStart(2, '0') + ':' + String(m % 60).padStart(2, '0');",
        "const zutunSicherungTage = k => k.zutun_sicherung_tage, zutunSaldoGrenze = k => k.zutun_saldo_grenze, zutunSaldoMinus = k => k.zutun_saldo_minus;",
        "const HANDY_NAV = ['start', 'zeit', 'homeoffice', 'abwesenheit'];",
        f"const UPDATE = {json.dumps(glob['UPDATE'])};",
        "const api = async (m, p) => { if (p === '/update') { if (!UPDATE) throw new Error('weg'); return UPDATE; } return {kind_krank_max: p === '/urlaub/' + heute.getFullYear() ? 15 : 10}; };",
        _helfer(), webtext.block(webtext.lesen("grundlage.js"), "function aufPages("), *hilfe_zahlen(),
        webtext.block(webtext.lesen("stempeluhr.js"), "function grenzeName("), webtext.block(webtext.lesen("bausteine/zeitnavi.js"), "function datumZuIso("), webtext.lesen("bausteine/bereiche.js"), webtext.lesen("bausteine/blatt.js"), webtext.lesen("seiten/hilfe.js"),
        schluss])
    with tempfile.TemporaryDirectory() as ordner:                              # das Programm ist länger als eine Befehlszeile erlaubt
        datei = os.path.join(ordner, "hilfe.js")
        with open(datei, "w", encoding="utf-8") as f:
            f.write(prog)
        try:
            lauf = subprocess.run(["node", datei], capture_output=True, text=True, encoding="utf-8", timeout=60)
        except subprocess.TimeoutExpired:
            raise AssertionError("Node hat die Seite Hilfe nicht binnen 60 s geladen (Endlosschleife in hilfe.js?)") from None
    if lauf.returncode:
        raise AssertionError(lauf.stderr)
    return json.loads(lauf.stdout)


def seiten_titel(quellen: dict, seite: str, unter: str) -> set:
    """Titel von Karten, Abschnitten und Knöpfen einer Seite (seiten/<seite>[_<unter>].js, dazu SEITE_MEHR); Knöpfe eines Segment-Umschalters
    stehen als [Wert, Text] in segHtml(…), Titel von karteMitTitel(id, Titel, …) als zweites Argument."""
    dateien = [f"seiten/{seite}{'_' + unter if unter else ''}.js", *SEITE_MEHR.get(seite, ())]
    funde = re.findall(r"<(?:h2|h3|summary)[^>]*>([^<$]+)|>([^<>$]+)</button>|aria-label=\"([^\"$]+)\"|\[\"\w+\", \"([^\"$<]+)\"\]|karteMitTitel\([\"`][\w${}-]+[\"`], [\"`]([^\"`$<]+)",
                       "".join(quellen.get(d, "") for d in dateien))
    return {t.strip() for gruppe in funde for t in gruppe if t.strip()}


def klartext(html: str) -> str:
    """HTML ohne Markierungen, Einträge der Listen und Absätze durch Punkte getrennt (für Satzzählung und Wortsuche)."""
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"</(?:li|p|summary)>", ". ", html)))


class Abschnitte(unittest.TestCase):
    """Welche Abschnitte die Hilfe je Fassung und Modul zeigt."""

    def test_kein_abschnitt_doppelt(self):
        """Mit allen Bedingungen erfüllt steht kein Schlüssel doppelt."""
        for plattform in ("server", "android"):
            n = hilfe(plattform=plattform, PERSON="x", ADMIN=True)
            with self.subTest(plattform):
                self.assertEqual(len(set(n["schluessel"])), len(n["schluessel"]))

    def test_neue_abschnitte_da(self):
        """Jeder neue Abschnitt steht da (unter Android, mit Anmeldung, mit allen Modulen)."""
        seite = hilfe(plattform="android", PERSON="x", ADMIN=True)
        self.assertEqual([k for k in NEU if k not in seite["schluessel"]], [])

    def test_bedingungen(self):
        """Kurzbefehle nur unter Android, Update nur in Windows und Android, Quote mit und ohne Grenze, Sondertage nur mit einem der Module."""
        self.assertNotIn("kurzbefehle", hilfe(plattform="desktop")["schluessel"])
        self.assertIn("kurzbefehle", hilfe(plattform="android")["schluessel"])
        self.assertNotIn("update", hilfe(plattform="browser")["schluessel"])
        self.assertIn("update", hilfe(plattform="desktop")["schluessel"])
        ohne = hilfe(konfig={"ho_modus": "ohne"})["schluessel"]
        self.assertIn("quote", ohne)                                           # Gegenprüfung 22.11.2026: ohne Grenze steht die Quote zur Info da
        self.assertNotIn("quote", hilfe(konfig={"ho_modus": "nur"})["schluessel"])
        self.assertIn("sondertage", ohne)
        self.assertNotIn("sondertage", hilfe(konfig={"module_aus": ["sonderurlaub", "kind_krank"]})["schluessel"])
        self.assertNotIn("zutun", hilfe(konfig={"module_aus": ["zutun"]})["schluessel"])
        aus = hilfe(konfig={"module_aus": ["dienstbefreiung"]})["schluessel"]
        self.assertEqual([k for k in ("dienstbefreiung", "dienstbefreiung_einsatz") if k in aus], [])   # Modul aus: auch die Einsatz-Frage weg (Prüfrunde 1)

    def test_angemeldete_geraete_nur_mit_anmeldung(self):
        """Prüfrunde Z5: Die Karte „Angemeldete Geräte“ gibt es nur hinter dem Anmeldedienst, auch ohne Synchronisieren; die Hilfe nennt ihren Weg."""
        self.assertNotIn("angemeldete_geraete", hilfe()["schluessel"])
        mit = hilfe(konfig={"module_aus": ["abgleich"]}, PERSON="x")
        self.assertIn("angemeldete_geraete", mit["schluessel"])
        abschnitt = mit["html"].split('data-abschnitt="angemeldete_geraete"')[1].split("</details>")[0]
        self.assertIn('class="hilfe-weg"', abschnitt)


class Wege(unittest.TestCase):
    """Wege stehen nur über weg(seite, unterseite): gültige Ziele, am Handy mit „Menü“ davor, nichts bleibt als Platzhalter stehen."""

    def test_keine_platzhalter_uebrig(self):
        """Nach dem Zeichnen steht in keiner Fassung ein {Name}, „undefined“ oder „null“."""
        html = hilfe(plattform="android", PERSON="x", ADMIN=True)["html"]
        self.assertEqual(re.findall(r"\{\w+\}", html), [])
        self.assertNotIn("undefined", html)
        self.assertNotIn(">null<", html)

    def test_kein_alter_wegtrenner(self):
        """Befund 161 (Debugging 29.11.2026): Wege nur über die Platzhalter mit „→“ (WEG_TRENNER), nie von Hand mit „›“ (Hilfe, Seite Woche)."""
        for datei in ("seiten/hilfe.js", "seiten/woche.js"):
            with self.subTest(datei=datei):
                self.assertNotIn(" › ", webtext.lesen(datei))
        woche = webtext.lesen("seiten/woche.js")
        self.assertIn('weg("einstellungen", "person")', woche)
        self.assertIn('weg("sondertage")', woche)

    def test_wege_gueltig(self):
        """Jeder Platzhalter {weg_<seite>[_<unterseite>]} nennt eine Seite aus BEREICHE und eine Unterseite aus UNTERSEITEN."""
        bereiche = webtext.lesen("bausteine/bereiche.js")
        seiten = set(re.findall(r'\["(\w+)", "[^"]+"\]', bereiche.split("const BEREICHE =")[1].split("];")[0]))
        unter = {("einstellungen", u) for u in re.findall(r'\["(\w+)", "[^"]+"\]', bereiche.split("const UNTERSEITEN =")[1].split(chr(10))[0])}
        for name in sorted(set(re.findall(r"\{weg_(\w+)\}", webtext.lesen("seiten/hilfe.js")))):
            seite, _, rest = name.partition("_")
            with self.subTest(weg=name):
                self.assertIn(seite, seiten)
                self.assertTrue(not rest or (seite, rest) in unter, name)

    def test_keine_alten_wege(self):
        """Die alten Wege („Einstellungen → Regeln“, „System →“, „Berichte →“) kommen nicht mehr vor; Einstellungen nur über die Unterseiten."""
        text = klartext(hilfe(plattform="android", PERSON="x", ADMIN=True)["html"])
        for alt in (r"Einstellungen → Regeln", r"System →", r"Berichte →", r"Einstellungen → Arbeitszeit-Abschnitte",
                    r"Einstellungen → Module(?! und)", r"Einstellungen → Meine Geräte", r"Einstellungen → Person(?! und)"):
            self.assertNotRegex(text, alt)

    def test_wege_nur_ueber_weg(self):
        """Jede Kette „A → B“ in Hilfe, Rundgang und Hinweisen beginnt mit weg() bzw. {weg_…} (richtig für Web und Handy);
        jedes Glied danach ist ein Titel (Karte, Abschnitt, Knopf) auf genau dieser Seite. Ausnahmen: Wege außerhalb der App (WEGE_FREMD)."""
        quellen = {name: re.sub(r"(?m)^\s*//.*$|\s//\s.*$", "", webtext.lesen(name)) for name in webtext.skripte()}
        falsch = []
        for name, text in quellen.items():
            text = re.sub(r"\$\{(?:esc\()?weg\(\"(\w+)\"(?:, \"(\w+)\")?\)\)?\}", r"WEG:\1:\2", text)
            text = re.sub(r"\{weg_([a-z]+)(?:_(\w+))?\}", r"WEG:\1:\2", text)
            for kopf, rest in re.findall(r"([^→<>„“\"`(;]*?)((?:\s→\s[^→<>„“\"`,.;]+)+)", text):
                kopf, glieder = kopf.strip(), [g.strip() for g in rest.split("→")[1:]]
                if not kopf or kopf.endswith(WEGE_FREMD):
                    continue
                ziel = re.search(r"WEG:(\w+):(\w*)$", kopf)
                titel = ziel and seiten_titel(quellen, *ziel.groups())
                if not ziel or not all(any(g == t or g.startswith(t + " ") for t in titel) for g in glieder):
                    falsch.append(f"{name}: {kopf[-30:]} → {' → '.join(glieder)}")
        self.assertEqual(falsch, [])

    def test_datenschutz_als_listen(self):
        """„Mit wem spricht die App?“: nach der Liste der Ausnahmen keine losen Absätze, sondern Zwischenüberschrift und Liste."""
        html = hilfe(plattform="browser")["html"]
        teil = html[html.index('data-abschnitt="datenschutz"'):]
        teil = teil[:teil.index("</details>")]
        self.assertNotRegex(teil[teil.index("</ul>"):], r"</p>\s*<p>(?!<b>)")
        self.assertIn("<p><b>Eingebaute Bibliotheken</b></p><ul>", teil)

    def test_update_schalter_nur_wo_es_ihn_gibt(self):
        """Den Schalter „Neue Version“ gibt es nur in der Windows- und der Android-App: Nur dort nennt die Hilfe den Weg (am Handy mit „Menü“),
        die Web-App sagt, dass sie nicht fragt."""
        weg = "Einstellungen → Über die App → Neue Version"     # U11 (09.12.2026): Karte steht unter „Über die App“
        web = klartext(hilfe(plattform="browser")["html"])
        self.assertNotIn(weg, web)
        self.assertIn("fragt nicht bei GitHub, nur bei ihrer eigenen Adresse", web)
        rechner = klartext(hilfe(plattform="desktop")["html"])
        self.assertIn(weg, rechner)
        self.assertNotIn("nur bei ihrer eigenen Adresse", abschnitt(hilfe(plattform="desktop")["html"], "datenschutz"))
        self.assertIn("Menü → " + weg, klartext(hilfe(plattform="android", handy=True)["html"]))

    def test_dienstbefreiung_beispiele_und_grenzen(self):
        """Dienstbefreiung nennt Feuerwehr, Ehrenamt und Behördengang, das Einsatz-Beispiel (Plan 09.12.2026, U16/U20) und dass frei frei bleibt."""
        html = hilfe(plattform="browser")["html"]
        text = klartext(abschnitt(html, "dienstbefreiung") + abschnitt(html, "dienstbefreiung_einsatz"))
        for teil in ("bezahlte Freistellung vom Dienst", "Feuerwehr", "Ehrenamt", "Behördengang", "Die Lücke von 3:00 Std. zählt als Pause", "nur 2:00 Std. bis zum Tagessoll",
                     "Frei bleibt frei", "Den Einsatz kannst du in der Notiz des Tages festhalten"):
            self.assertIn(teil, text)

    def test_absaetze_mit_abstand(self):
        """Absätze in einem Abschnitt stehen mit Abstand untereinander, nicht wie Zeilen mit <br>."""
        self.assertRegex(webtext.lesen("seiten/hilfe.css"), r"details\.faq>div p\+p,details\.faq>div :is\(ul,ol\)\+p\{margin-top:\d+px\}")

    def test_handy_mit_menue(self):
        """Am Handy beginnt ein Weg zu einem Bereich außerhalb der unteren Leiste mit „Menü →“, am Rechner nicht."""
        self.assertIn("Menü → Daten → Sicherung", klartext(hilfe(handy=True)["html"]))
        self.assertNotIn("Menü → Daten", klartext(hilfe()["html"]))
        self.assertIn("Daten → Sicherung", klartext(hilfe()["html"]))


class Inhalt(unittest.TestCase):
    """Pflichtinhalte aus CLAUDE.md und den Aufträgen."""

    def test_alte_woerter(self):
        """Kein „Linux“; „Dienststelle“ und „Abgleich“ nur in den erlaubten Sätzen (test_namen)."""
        text = klartext(hilfe(plattform="android", PERSON="x", ADMIN=True)["html"])
        self.assertNotRegex(text, r"Linux|Dienststelle(?! \.)(?<!früher: Dienststelle)(?<!hier Dienststelle)")
        self.assertLessEqual(len(re.findall(r"Abgleich|abgleich", text)), 2)

    def test_daten_pruefen_nennt_ignorieren(self):
        """Auftrag 01.12.2026: Die Hilfe zu „Daten prüfen“ erklärt „Nicht mehr anzeigen“, wo die ignorierten stehen, „Wieder anzeigen“,
        dass es auf allen Geräten gilt und dass ein geänderter Befund wieder erscheint."""
        text = abschnitt(hilfe()["html"], "daten_pruefen")
        for wort in ("Nicht mehr anzeigen", "ignoriert – anzeigen", "Wieder anzeigen", "Sicherung", "Zahl"):
            self.assertIn(wort, text)

    def test_daten_pruefen_nennt_alle_funde(self):
        """Dienstbefreiung, Angesparter Urlaub und zwei Fassungen nach dem Synchronisieren sind Funde von „Daten prüfen“ (eintraege_pruefen) und stehen in der Hilfe."""
        text = abschnitt(hilfe()["html"], "daten_pruefen")
        for wort in ("Angesparter Urlaub", "Dienstbefreiung", "zwei Fassungen"):
            self.assertIn(wort, text)

    def test_laufende_uhr(self):
        """Plan 08.12.2026 A1: Die Hilfe erklärt die Überschneidung mit der laufenden Stempeluhr: Import, Papierkorb und
        Rückgängig lehnen ab, Synchronisieren übernimmt und meldet den Tag hier und unter „Zu tun“."""
        text = abschnitt(hilfe()["html"], "laufende_uhr")
        for wort in ("laufenden Stempeluhr", "Daten prüfen", "Import", "Papierkorb", "Rückgängig", "Synchronisieren", "Zu tun"):
            self.assertIn(wort, text)
        self.assertIn("Wiederherstellen aus dem Papierkorb", text)
        # „neben“ der Uhr ist erlaubt (Berühren, Lücke); abgelehnt wird nur, was in ihre Zeit fällt
        self.assertIn("Warum lehnt die App einen Eintrag ab, der in die Zeit der laufenden Stempeluhr fällt?", text)
        self.assertIn("die laufende Stempeluhr schneiden (nach dem Synchronisieren)", abschnitt(hilfe()["html"], "daten_pruefen"))
        ohne = abschnitt(hilfe(konfig={"module_aus": ["stempel"]})["html"], "daten_pruefen")
        self.assertNotIn("laufende Stempeluhr", ohne)                     # wie der Eintrag laufende_uhr nur mit Modul Stempeluhr
        self.assertIn("doppelt belegte Tage. Arbeit an Feiertagen", ohne)

    def test_datenschutz_update(self):
        """Die Datenschutz-Aussage nennt die Update-Prüfung: alle 30 Tage, nur die Nummer, GitHub, abschaltbar unter Über die App (seit 09.12.2026, U11)."""
        html = hilfe(plattform="android")["html"]
        bereich = html.split('data-abschnitt="datenschutz"')[1].split("</details>")[0]
        self.assertRegex(bereich, "[Aa]lle 30 Tage")
        self.assertIn("GitHub", bereich)
        self.assertIn("Über die App → Neue Version", bereich)

    def test_datenschutz_pycryptodome(self):
        """Seit 22.11.2026: Die Datenschutz-Aussage nennt pycryptodome in der Web-App (Pyodide ohne OpenSSL) und dass es keine Verbindung aufbaut."""
        html = hilfe(plattform="browser")["html"]
        bereich = html.split('data-abschnitt="datenschutz"')[1].split("</details>")[0]
        self.assertIn("pycryptodome", bereich)
        self.assertRegex(bereich, "keine Verbindung")

    def test_kind_krank_gesetzesstand(self):
        """Kind krank nennt das Limit der Person, den Stand der Angaben und „keine Rechtsauskunft“; Paragrafen und Tabellen stehen im Wiki (23.11.2026)."""
        bereich = klartext(hilfe()["html"].split('data-abschnitt="sondertage"')[1].split("</details>")[0])
        for muss in ("19.11.2026", "ändern", "Bei dir", "keine Rechtsauskunft"):
            self.assertIn(muss, bereich)

    def test_kind_krank_zahl_aus_der_api(self):
        """Die Zahl „Bei dir“ kommt aus der Antwort der API, nicht fest im Text."""
        self.assertIn("Gesetzlich (§ 45 SGB V), also 15 Tage im Jahr 2026", klartext(hilfe()["html"]))

    def test_zaehlregeln(self):
        """Quote höchstens 80 % (genau 80 erlaubt), Tag mit Homeoffice und Büro = Büro-Tag, „Krank im Dienst“ füllt bis zum Soll auf."""
        t = klartext(hilfe()["html"])
        self.assertRegex(t, r"Genau 80 %")
        self.assertIn("Büro-Tag", t)
        self.assertRegex(t, r"Krank im Dienst")
        self.assertRegex(t, r"füll|auf(?:gefüllt|füllt)|ergänzt")

    def test_urheber_bleibt(self):
        """Die Seite trägt den Urheberhinweis mit „Erstellt mit Unterstützung von KI (Claude, Anthropic)“."""
        self.assertIn("Erstellt mit Unterstützung von KI (Claude, Anthropic)", hilfe()["html"])
        self.assertIn("Erstellt mit Unterstützung von KI (Claude, Anthropic)", hilfe()["html"])

    def test_google_sicherung_android_versionen(self):
        """Google-Gerätesicherung wie backup_rules.xml/data_extraction_rules.xml: ab Android 9 nur verschlüsselt, Android 7 und 8 ohne Bedingung."""
        text = klartext(hilfe(plattform="android")["html"])
        self.assertNotIn("Ab Android 12", text)
        self.assertIn("Android 9", text)
        self.assertIn("Android 7 und 8", text)
        self.assertIn("Android 7 und 8 sichern die App gar nicht, auch nicht beim Umzug per Kabel", text)   # allowBackup=false gilt auch für den Umzug
        # die Ausnahmen und das Abschalten gehören zur Google-Sicherung, nicht zum Umzug unter Android 7 und 8
        self.assertLess(text.index("Wer das nicht möchte"), text.index("Android 7 und 8 sichern"))

    def test_fehlerprotokoll_des_servers_eindeutig(self):
        """Der Datenschutz nennt, was das Protokoll des Servers von einem Fehler enthält, ohne das mehrdeutige „Ablauf“ (Frist oder Programmweg)."""
        text = klartext(hilfe()["html"])
        self.assertIn("nennt bei einem Fehler nur Art, Bereich der App (ohne Datum) und Stelle im Programm", text)
        self.assertNotIn("Adresse ohne Datum und Ablauf", text)

    def test_knopf_rundgang_in_der_hilfe(self):
        """„Wie fange ich an?“ hat den Knopf „Rundgang starten“ (Aktion rundgangStart) und sagt, dass er nach „Später“ jederzeit geht."""
        bereich = hilfe()["html"].split('data-abschnitt="anfang"')[1].split("</details>")[0]
        self.assertRegex(bereich, r'<button type="button" data-klick="rundgangStart">Rundgang starten</button>')
        self.assertIn("Nach „Später“ kannst du ihn hier jederzeit starten.", klartext(bereich))

    def test_knopf_rundgang_startet_ihn(self):
        """Ein Klick auf „Rundgang starten“ ruft rundgangStart auf (Aktion über data-klick wie jeder Knopf, kein onclick)."""
        aktion = in_node("(async () => { const html = await seiteHilfe();"
                         " const m = html.match(/data-klick=\"(\\w+)\">Rundgang starten</); console.log(JSON.stringify(m && m[1])); })();")
        self.assertEqual(aktion, "rundgangStart")
        self.assertRegex(webtext.lesen("anlauf.js"), r"const AKTIONEN = \{[^}]*\brundgangStart\b")

    def test_angespart_nur_mit_modul(self):
        """Seit 22.11.2026: Angesparter Urlaub hat einen eigenen Abschnitt, nur mit Modul; er nennt Beamte und den Weg zum Abschalten."""
        an, aus = hilfe(), hilfe(konfig={"module_aus": ["angespart"]})
        bereich = klartext(an["html"].split('data-abschnitt="angespart"')[1].split("</details>")[0])
        self.assertIn("nur für Beamte", bereich)
        self.assertIn("Einstellungen → Module", bereich)
        self.assertNotIn("angespart", aus["schluessel"])
        urlaub = aus["html"].split('data-abschnitt="urlaub"')[1].split("</details>")[0]
        self.assertNotRegex(urlaub, "(?i)angespart")

    def test_familientage_fuer_beamte(self):
        """Seit 22.11.2026: Familientage nennen wie angesparter Urlaub Beamte und den Weg zum Abschalten, nur mit Modul."""
        an, aus = hilfe(), hilfe(konfig={"module_aus": ["familientage"]})
        bereich = klartext(an["html"].split('data-abschnitt="familientage"')[1].split("</details>")[0])
        self.assertIn("vor allem für Beamte", bereich)
        self.assertIn("Einstellungen → Module", bereich)
        self.assertNotIn("familientage", aus["schluessel"])

    def test_datenbank_nur_unter_sicherung(self):
        """Die ganze Datenbank gibt es nur unter Sicherung („Sicherung herunterladen“), nicht im Export."""
        html = hilfe()["html"]
        bereich = klartext(html.split('data-abschnitt="export"')[1].split("</details>")[0])
        self.assertNotRegex(bereich, r"(komplette|ganze) Datenbank \(DB\)")
        self.assertIn("Sicherung herunterladen", bereich)


def abschnitt(html: str, schluessel: str) -> str:
    """Klartext eines Abschnitts (Titel und Text) der gezeichneten Seite; leer, wenn er fehlt."""
    teile = html.split(f'data-abschnitt="{schluessel}"')
    return klartext(teile[1].split("</details>")[0]) if len(teile) > 1 else ""


# Eigene Regeln, die sich in jeder Zahl von den Werten ab Werk unterscheiden (Auftrag 22.11.2026: Hilfe nennt die geltenden Regeln)
EIGEN = {"ho_grenze": 60, "urlaub_tage": 28, "arbeitstage": "Mo,Di,Mi,Do", "wochenstunden": 32, "gleittage_max": 12, "pausen": [[540, 45]],
         "zutun_sicherung_tage": 21, "zutun_saldo_grenze": 25, "zutun_saldo_minus": 10, "bundesland": "NW", "fasching_std": None}
MODI = ("grenze", "ohne", "kein", "nur")


class GeltendeRegeln(unittest.TestCase):
    """Die Hilfe nennt die Regeln der Person, nicht die Werte ab Werk (80 %, 30 Urlaubstage, Mo–Fr, 06:00/00:30 …)."""

    def test_eigene_werte_statt_werk(self):
        """Mit eigenen Regeln stehen die eigenen Zahlen in den Abschnitten; die Werte ab Werk gelten dort nirgends."""
        html = hilfe(konfig=EIGEN)["html"]
        a = lambda s: abschnitt(html, s)
        self.assertIn("60 %", a("quote"))
        self.assertNotIn("80", a("quote"))
        self.assertIn("28", a("urlaub"))
        self.assertNotIn("30", a("urlaub"))
        self.assertIn("Mo, Di, Mi, Do", a("abschnitte"))
        self.assertIn("32", a("abschnitte"))
        self.assertIn("12", a("gleitzeit"))
        for zahl in ("09:00", "00:45", "09:25", "09:45"):
            self.assertIn(zahl, a("pause"))
        self.assertNotIn("06:00", a("pause"))
        for zahl in ("25", "10", "21"):
            self.assertIn(zahl, a("zutun"))
        self.assertIn("ist ein normaler Arbeitstag", a("feiertage"))
        self.assertNotIn("15.8.", a("feiertage"))                   # Mariä Himmelfahrt nur in Bayern
        self.assertIn("bei dir 28 Tage", a("profile"))

    def test_kein_homeoffice(self):
        """Modus „kein“: kein Spielraum und keine Quote in Aufbau, Zweck, Krank und Startwerten; Büro ist der einzige Ort."""
        html = hilfe(konfig={"ho_modus": "kein"})["html"]
        a = lambda s: abschnitt(html, s)
        self.assertNotIn("Spielraum,", a("aufbau"))
        self.assertIn("Jahr", a("aufbau"))
        self.assertNotIn("Quote", a("zweck"))
        self.assertNotIn("Homeoffice heißt", a("zweck"))
        self.assertNotIn("Homeoffice,", a("tag_blatt"))
        self.assertNotIn("Quote", a("krank"))
        self.assertIn("Büro", a("krank"))
        self.assertNotIn("Homeoffice", a("startwerte"))
        self.assertNotIn("Homeoffice oder Büro", a("plus_taste"))

    def test_pause_ohne_regel(self):
        """Ohne Pausenregel kein Beispiel mit Werksstufen, sondern der Satz, dass die App keine Pause bucht."""
        html = hilfe(konfig={"pausen": []})["html"]
        self.assertIn("keine Pausenregel", abschnitt(html, "pause"))
        self.assertNotIn("06:25", abschnitt(html, "pause"))

    def test_module_aus(self):
        """Abgeschaltete Module: Stempeluhr, Zu tun, Kind krank, angesparter Urlaub und Gleittage verschwinden aus den Sätzen."""
        aus = ["stempel", "zutun", "kind_krank", "angespart", "gleittage", "planung"]
        html = hilfe(konfig={"module_aus": aus})["html"]
        a = lambda s: abschnitt(html, s)
        self.assertIn("Stempeluhr ist bei dir aus", a("buchen"))
        self.assertIn("Stempeluhr ist bei dir aus", a("plus_taste"))
        self.assertIn("„Zu tun“ ist bei dir aus", a("sicherung"))
        self.assertNotIn("Kind krank", a("sondertage"))
        self.assertNotIn("Angesparter", a("urlaub"))
        self.assertNotIn("Gleittag", a("gleitzeit"))
        self.assertNotIn("Gleittag", a("tag_blatt"))
        self.assertNotIn("Stempel", a("rueckgaengig"))
        self.assertIn("„Zu tun“ ist bei dir aus", abschnitt(hilfe(konfig={"module_aus": aus})["html"], "gleitzeit_verlauf"))

    def test_kind_krank_dienst(self):
        """Das Dienstverhältnis steht in der Hilfe; beim eigenen Wert der Satz „selbst eingetragen“."""
        self.assertIn("Beamte Bayern (UrlMV)", abschnitt(hilfe(konfig={"kind_krank_dienst": "beamte_by"})["html"], "sondertage"))
        self.assertIn("selbst eingetragen", abschnitt(hilfe(konfig={"kind_krank_dienst": "eigen"})["html"], "sondertage"))

    def test_update_stand(self):
        """Datenschutz und Update nennen den Stand der Abfrage; ohne Antwort der API bleibt „ab Werk an“."""
        self.assertIn("Abfrage aus", abschnitt(hilfe(plattform="android", UPDATE={"an": False})["html"], "update"))
        self.assertIn("Abfrage an", abschnitt(hilfe(plattform="desktop")["html"], "datenschutz"))
        self.assertIn("ab Werk an", abschnitt(hilfe(plattform="desktop", UPDATE=None)["html"], "datenschutz"))

    def test_grenze_hinweis_nennt_den_modus(self):
        """Gegenprüfung 22.11.2026: Der Hinweis zur HO-Grenze nennt als Weg den Homeoffice-Modus, 0 und 100 % nur als Abkürzung (hoRegel)."""
        js = webtext.lesen("seiten/einstellungen_arbeitszeit.js")
        self.assertNotIn("0 % heißt kein Homeoffice", js)
        self.assertIn("wählst du oben bei „Homeoffice“ den Modus", js)

    def test_kind_krank_im_laufenden_jahr(self):
        """Gegenprüfung 22.11.2026: Limit und Jahr „Kind krank“ gelten für das laufende Jahr, nicht für das gerade angesehene."""
        text = abschnitt(hilfe(JAHR=2030, HEUTE="2026-06-01")["html"], "sondertage")
        self.assertIn("also 15 Tage im Jahr 2026", text)
        self.assertNotIn("2030", text)

    def test_quote_ohne_grenze(self):
        """Gegenprüfung 22.11.2026: Im Modus „ohne Grenze“ erklärt die Hilfe die Quote zur Info, ohne Grenze, Rot und Pfeil."""
        text = abschnitt(hilfe(konfig={"ho_modus": "ohne"})["html"], "quote")
        self.assertIn("nur zur Info", text)
        self.assertNotIn("Grenze liegt", text)
        self.assertNotIn("Pfeil", text)
        self.assertIn("Grenze liegt bei 80 %", abschnitt(hilfe()["html"], "quote"))

    def test_demo_satz(self):
        """Gegenprüfung 22.11.2026: Bei laufender Demo sagt die Hilfe oben, dass die Zahlen die Regeln der Demo sind."""
        satz = "Die Zahlen hier sind die Regeln der Demo."
        html = hilfe(DEMO={"aktiv": True})["html"]
        self.assertIn(satz, html)
        self.assertLess(html.index(satz), html.index("<details"))
        self.assertNotIn(satz, hilfe(DEMO={"aktiv": False})["html"])
        self.assertNotIn(satz, hilfe()["html"])
        # Prüfbefund 24.11.2026: in der Demo nicht zugleich „folgen deinen Einstellungen“ (doppelt und widersprüchlich)
        self.assertNotIn("folgen deinen Einstellungen", html)
        self.assertIn("folgen deinen Einstellungen", hilfe()["html"])

    def test_uebersicht_nach_modulen(self):
        """Gegenprüfung 22.11.2026: Die Homeoffice-Übersicht nennt Gleit- und Kranktage nur mit Modul, die Quote nur in einem Modus mit Quote."""
        voll = abschnitt(hilfe()["html"], "uebersicht")
        for wort in ("Gleittage", "Kranktage", "Quote", "Attest"):
            self.assertIn(wort, voll)
        ohne = abschnitt(hilfe(konfig={"ho_modus": "nur", "module_aus": ["gleittage", "krank"]})["html"], "uebersicht")
        for wort in ("Gleit", "Krank", "Quote", "Attest"):
            self.assertNotIn(wort, ohne)

    def test_export_nach_modulen(self):
        """Gegenprüfung 22.11.2026: Die Formate (seit 23.11.2026 eigener Abschnitt „exporte“) nennen nur eingeschaltete Module (ex_pdf, ex_office, ex_daten, ex_kalender).
        Seit 25.11.2026 nur noch PDF, Excel, CSV, Kalender und Word beim Monatsnachweis."""
        voll = abschnitt(hilfe()["html"], "exporte")
        for wort in ("PDF", "Word (nur Monatsnachweis)", "Excel", "CSV", "Kalender"):
            self.assertIn(wort, voll)
        for wort in ("ODT", "ODS", "Markdown", "JSON", "XML"):
            self.assertNotIn(wort, voll)
        ohne = abschnitt(hilfe(konfig={"module_aus": ["ex_office", "ex_kalender", "gleittage", "sicherung"]})["html"], "exporte")
        for wort in ("Word", "Excel", "Kalender", "Sicherung"):
            self.assertNotIn(wort, ohne)
        self.assertNotIn("Sicherung herunterladen", abschnitt(hilfe(konfig={"module_aus": ["sicherung"]})["html"], "export"))
        for wort in ("PDF", "CSV"):
            self.assertIn(wort, ohne)
        ohne_nachweis = abschnitt(hilfe(konfig={"module_aus": ["monatsnachweis"]})["html"], "exporte")
        self.assertIn("Excel", ohne_nachweis)
        self.assertNotIn("Word", ohne_nachweis)

    def test_offline_nichts_leer(self):
        """Gegenprüfung 22.11.2026: Mit dem Ersatz der Regeln aus grundlage.js (ohne Verbindung) bleibt kein Wert der Hilfe leer."""
        zeile = next(z for z in webtext.lesen("grundlage.js").splitlines() if z.startswith("let KONFIG = "))
        leer = in_node("(async () => { const w = await hilfeWerte(KONFIG);"
                       " console.log(JSON.stringify(Object.entries(w).filter(([, v]) => v === undefined || v === null || v === '' || Number.isNaN(v)).map(([n]) => n))); })();",
                       plattform="desktop", KONFIG_ZEILE=zeile)
        self.assertEqual(leer, [])

    def test_offline_wie_ab_werk(self):
        """Der Ersatz der Regeln in grundlage.js hat die Werte ab Werk (konfig.STANDARD, Sicherung mit der wirksamen Zahl und der Rot-Grenze)."""
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
        from daten import konfig
        zeile = next(z for z in webtext.lesen("grundlage.js").splitlines() if z.startswith("let KONFIG = "))
        ersatz = in_node("console.log(JSON.stringify(KONFIG));", KONFIG_ZEILE=zeile)
        werk = {**konfig.STANDARD, "zutun_sicherung_tage": konfig.sicherung_tage(konfig.STANDARD), konfig.SICHERUNG_ROT_FELD: konfig.sicherung_rot_tage(konfig.STANDARD)}
        self.assertEqual({n: v for n, v in ersatz.items() if werk.get(n) != v}, {})

    def test_bausteine_bekannt(self):
        """Jeder Baustein [[name]] nennt eine Bedingung aus HILFE_BEDINGUNG oder ein echtes Modul (sonst gälte er still als „an“)."""
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
        from daten import konfig
        eigene = set(re.findall(r"(\w+): (?:\(\)|w) =>", webtext.lesen("seiten/hilfe.js").split("const HILFE_BEDINGUNG = {")[1].split("};")[0]))
        code = "\n".join(z for z in webtext.lesen("seiten/hilfe.js").splitlines() if not z.lstrip().startswith("//"))   # Kommentare erklären die Form
        namen = {t.lstrip("!") for b in re.findall(r"\[\[(!?\w+(?:\+!?\w+)*)\]\]", code) for t in b.split("+")} - {"sonst"}
        self.assertEqual(sorted(n for n in namen if n not in eigene and n not in konfig.MODULE), [])

    def test_zwei_orte_mit_wahl(self):
        """Modus mit Grenze: Kommen bietet die Wahl Homeoffice oder Büro, die Schnellwahl nennt beide."""
        html = hilfe()["html"]
        self.assertIn("die Wahl Homeoffice oder Büro", abschnitt(html, "plus_taste"))
        self.assertIn("Homeoffice, Büro", abschnitt(html, "tag_blatt"))

    def test_tag_blatt_zwei_karten(self):
        """Tag-Blatt seit 26.11.2026: Karten „Art des Tages“ und „Zeiten“, ein Tipp füllt nur vor, „Mehr“ öffnet die Liste; kein Vermerk, keine Vorlagen."""
        html = hilfe()
        t = abschnitt(html["html"], "tag_blatt")
        for muss in ("Art des Tages", "Zeiten", "Tageserfassung", "Einzelerfassung", "„Mehr“", "„Speichern“", "Homeoffice, Büro und Krank"):
            self.assertIn(muss, t)
        for weg in ("Einzelheiten", "Vermerk", "Schnellwahl"):
            self.assertNotIn(weg, t)
        self.assertNotIn("Homeoffice, Büro, Urlaub", t)
        for schluessel in ("vermerk", "vorlagen"):
            self.assertNotIn(schluessel, html["schluessel"])

    def test_jede_einstellung_sauber(self):
        """Alle Modi mit und ohne Module: keine Platzhalter, Bausteine, leeren Listen, Absätze oder Wege."""
        for modus in MODI:
            for aus in ([], ["stempel", "zutun", "monat", "gleittage", "gleitzeit", "krank", "kind_krank", "urlaub", "angespart", "planung", "sonderurlaub"]):
                seite = hilfe(konfig={"ho_modus": modus, "module_aus": aus, "pausen": []}, plattform="android")
                with self.subTest(modus=modus, aus=bool(aus)):
                    self.assertNotRegex(seite["html"], r"\{\w+\}|\[\[|undefined|<(ul|ol|p)>\s*</\1>|<summary[^>]*></summary>|<b>\s*</b>")


GRUPPEN_TITEL = ["Häufige Fragen", "Erste Schritte", "Zeiten buchen", "Abwesenheit", "Auswertung", "Daten & Sync", "Einstellungen", "Datenschutz"]
WIKI = "https://github.com/davidsaluda/zeiterfassung-app/wiki"
# Abkürzungen und Zahlen mit Punkt, die keinen Satz beenden (für die Satzzählung)
KEIN_SATZENDE = r"z\. B\.|u\. a\.|Std\.|Min\.|Abs\.|Nr\.|bzw\.|ca\.|\d{1,2}\.\d{1,2}\.(?:\d{4})?|\d+\.\d+"
HOECHSTENS_SAETZE = 4
LANG_ERLAUBT = ("datenschutz",)                                 # Pflichtaussage zum Datenschutz (CLAUDE.md: Update-Prüfung, pycryptodome, Google-Sicherung)


def tabellen() -> dict:
    """Gruppen, Reihenfolge, Wiki-Ziele, Texte und Ziele des „?“ aus hilfe.js und blatt.js, wie Node sie liest."""
    return in_node("console.log(JSON.stringify({gruppen: HILFE_GRUPPEN, reihe: HILFE_REIHE, wiki: HILFE_WIKI, texte: Object.keys(HILFE_TEXTE),"
                   " seite: HILFE_ZU_SEITE, ersatz: HILFE_ERSATZ}));")


def saetze(html_teil: str) -> int:
    """Zahl der Sätze im Fließtext eines Abschnitts (ohne Listen, Weg und Wiki-Link)."""
    text = re.sub(r"<(ul|ol)>.*?</\1>", " ", html_teil, flags=re.S)
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text))
    return len(re.findall(r"[.!?](?=\s|$)", re.sub(KEIN_SATZENDE, "x", text)))


class Gruppen(unittest.TestCase):
    """Gruppen zum Aufklappen, jeder Abschnitt in genau einer Gruppe, kurzer Text, Weg und Wiki-Link je Abschnitt."""

    @classmethod
    def setUpClass(cls):
        """Liest die Tabellen der Hilfe und die Hilfe-Seite für Android einmal für alle Tests."""
        cls.t = tabellen()
        cls.seite = hilfe(plattform="android", PERSON="x", ADMIN=True)

    def test_jeder_abschnitt_in_genau_einer_gruppe(self):
        """HILFE_REIHE ist die Folge der Gruppen; jeder Schlüssel steht genau einmal da und hat einen Text."""
        flach = [s for _, _, liste in self.t["gruppen"] for s in liste]
        self.assertEqual(flach, self.t["reihe"])
        self.assertEqual(len(set(flach)), len(flach))
        self.assertEqual(sorted(flach), sorted(self.t["texte"]))
        self.assertEqual([titel for _, titel, _ in self.t["gruppen"]], GRUPPEN_TITEL)

    def test_jeder_abschnitt_mit_wiki_ziel(self):
        """HILFE_WIKI kennt jeden Abschnitt als „Seite#anker“ (Anker klein, ohne Leerzeichen)."""
        self.assertEqual(sorted(self.t["wiki"]), sorted(self.t["reihe"]))
        for s, ziel in self.t["wiki"].items():
            with self.subTest(s):
                self.assertRegex(ziel, r"^[A-Za-z][\w-]*#[a-zäöüß0-9-]+$")

    def test_keine_zwei_fast_gleichen_titel(self):
        """Abnahme 30.11.2026 (Sync 6): Zwei Titel, die sich nur in einem Wort unterscheiden („neues“/„anderes“ Gerät), lassen beim Suchen raten,
        welcher Abschnitt der richtige ist."""
        titel = re.findall(r'^  \w+: \{titel: "([^"]+)"', webtext.lesen("seiten/hilfe.js"), re.M)
        self.assertGreater(len(titel), 20)
        for i, a in enumerate(titel):
            for b in titel[i + 1:]:
                wa, wb = a.split(), b.split()
                with self.subTest(a=a, b=b):
                    self.assertFalse(len(wa) == len(wb) >= TITEL_LANG and sum(x != y for x, y in zip(wa, wb)) <= 1)

    def test_gruppen_als_zwischenueberschriften(self):
        """Je Gruppe mit sichtbaren Abschnitten ein aufklappbares details, im summary die h3 in der festen Folge; „&“ maskiert."""
        titel = re.findall(r'<details class="hilfe-gruppe" data-gruppe="\w+"><summary><h3 id="hg-\w+">([^<]+)</h3>', self.seite["html"])
        self.assertEqual(titel, [t.replace("&", "&amp;") for t in GRUPPEN_TITEL])

    def test_source_available_in_allen_fassungen(self):
        """Über diese App nennt in jeder Fassung die Lizenz PolyForm Noncommercial und verlinkt den öffentlichen Quelltext (neues Fenster;
        Quelltext öffentlich seit 02.12.2026, „Source Available“ seit 05.12.2026)."""
        for plattform in ("server", "browser", "desktop", "android"):
            with self.subTest(plattform):
                ueber = hilfe(plattform=plattform)["html"].split("<h2>Über diese App</h2>")[1]
                self.assertIn("<b>Quelltext öffentlich (Source Available)</b><br>Die Zeiterfassung steht unter der Lizenz PolyForm Noncommercial 1.0.0: Nutzen, Ändern "
                              "und Weitergeben sind nur für nicht-gewerbliche Zwecke erlaubt. Den Quelltext findest du auf GitHub.", ueber)
                self.assertIn('<a href="https://github.com/davidsaluda/zeiterfassung" target="_blank" rel="noopener noreferrer">Quelltext auf GitHub</a>', ueber)
                self.assertLess(ueber.index("Source Available"), ueber.index("Fremde Bausteine und Lizenzen"))

    def test_wiki_link_in_jedem_abschnitt(self):
        """Jeder Abschnitt endet mit dem Link „Schritt für Schritt mit Bildern im Wiki“ auf sein Ziel (neues Fenster)."""
        for s in self.seite["schluessel"]:
            if s == "lizenzen":
                continue
            with self.subTest(s):
                teil = self.seite["html"].split(f'data-abschnitt="{s}"')[1].split("</details>")[0]
                self.assertIn(f'<p class="hilfe-wiki"><a href="{WIKI}/{self.t["wiki"][s]}" target="_blank" rel="noopener" aria-describedby="hf-{s}">'
                              "Schritt für Schritt mit Bildern im Wiki</a></p></div>", teil)

    def test_weg_in_eigener_zeile(self):
        """Der Weg in der App steht fett in einer eigenen Zeile vor dem Wiki-Link, wo der Abschnitt einen hat."""
        teil = self.seite["html"].split('data-abschnitt="pause"')[1].split("</details>")[0]
        self.assertIn('<p class="hilfe-weg"><b>Einstellungen → Arbeitszeit und Regeln</b></p><p class="hilfe-wiki">', teil)

    def test_kurz(self):
        """Jeder Abschnitt hat höchstens vier Sätze (Weg und Wiki-Link nicht mitgezählt); nur die Datenschutz-Aussage ist länger."""
        for plattform, mehr in (("android", {}), ("browser", {}), ("desktop", {"UPDATE": {"an": False}}), ("server", {})):
            seite = hilfe(plattform=plattform, PERSON="x", ADMIN=True, **mehr)
            for s in seite["schluessel"]:
                if s in LANG_ERLAUBT or s == "lizenzen":
                    continue
                teil = seite["html"].split(f'data-abschnitt="{s}"')[1].split("</summary><div>")[1].split('<p class="hilfe-')[0]
                with self.subTest(plattform=plattform, abschnitt=s):
                    self.assertLessEqual(saetze(teil), HOECHSTENS_SAETZE, klartext(teil))

    def test_neue_abschnitte(self):
        """Die neuen Abschnitte der Runde stehen da; „Neue Version“ nur in der Web-App (Browser und Server)."""
        for s in ("gehen_vergessen", "uebersicht_anordnen", "wochenziel", "jahresrueckblick", "brueckentage", "exporte", "unterschrift"):
            self.assertIn(s, self.seite["schluessel"])
        self.assertNotIn("neue_version", self.seite["schluessel"])
        self.assertIn("neue_version", hilfe(plattform="browser")["schluessel"])
        self.assertIn("neue_version", hilfe(plattform="server")["schluessel"])
        self.assertNotIn("unterschrift", hilfe(konfig={"module_aus": ["monatsnachweis"]})["schluessel"])

    def test_unterschrift_und_vorlagen_texte(self):
        """Unterschrift: zwei Spalten, Großbuchstaben, „Vorgesetzter/Vorgesetzte“, Datum ab Werk leer."""
        u = abschnitt(self.seite["html"], "unterschrift")
        for muss in ("zwei Spalten", "Großbuchstaben", "Vorgesetzter/Vorgesetzte", "ab Werk leer"):
            self.assertIn(muss, u)
        self.assertIn("15 Minuten", abschnitt(hilfe(plattform="browser")["html"], "neue_version"))
        self.assertIn("15 Sekunden", abschnitt(self.seite["html"], "rueckgaengig"))


class FehlerMelden(unittest.TestCase):
    """Wunsch des Entwicklers 02.12.2026: Nur die Android-Fassung sagt, dass sie nicht auf echten Geräten geprüft ist, und verlinkt die Issues (neues Fenster)."""
    LINK = '<a href="https://github.com/davidsaluda/zeiterfassung-app/issues" target="_blank" rel="noopener noreferrer">Issue auf GitHub melden</a>'

    def test_nur_android(self):
        self.assertIn("fehler_melden", hilfe(plattform="android")["schluessel"])
        for plattform in ("browser", "desktop", "server"):
            with self.subTest(plattform):
                self.assertNotIn("fehler_melden", hilfe(plattform=plattform)["schluessel"])

    def test_text_und_link(self):
        teil = hilfe(plattform="android")["html"].split('data-abschnitt="fehler_melden"')[1].split("</details>")[0]
        self.assertIn("Emulator", teil)
        self.assertIn(self.LINK, teil)


class Einklappen(unittest.TestCase):
    """Wunsch des Entwicklers 23.11.2026: jede Gruppe klappt selbst auf und zu, ab Werk sind alle zu (kurze Liste der Gruppen)."""

    def gruppen(self, html):
        """Je Gruppe (Schlüssel, offen?, Zahl im summary) in der Folge der Seite."""
        return [(g, bool(o), int(z)) for g, o, z in
                re.findall(r'<details class="hilfe-gruppe" data-gruppe="(\w+)"( open)?><summary><h3 id="hg-\w+">[^<]+</h3>'
                           r'<span class="hilfe-anzahl"><span aria-hidden="true">· </span>(\d+)<span class="sr"> Fragen?</span></span></summary>', html)]

    def test_ab_werk_alles_zu(self):
        """Ohne Ziel ist keine Gruppe und kein Abschnitt offen; die Zahl nennt die sichtbaren Abschnitte der Gruppe."""
        html = hilfe()["html"]
        gruppen = self.gruppen(html)
        self.assertEqual(len(gruppen), len(GRUPPEN_TITEL))
        self.assertFalse(any(offen for _, offen, _ in gruppen))
        self.assertNotRegex(html, r'data-abschnitt="\w+" open')
        liste = html.split('id="hilfe-liste"')[1].split('id="hilfe-leer"')[0]
        self.assertEqual(sum(z for _, _, z in gruppen), len(re.findall(r'<details class="faq" data-abschnitt=', liste)))

    def test_screenreader_zahl_mit_passendem_wort(self):
        """Auftrag 01.12.2026: Bei einem Abschnitt liest der Screenreader „1 Frage“, sonst „N Fragen“ (vorher „1 Fragen“)."""
        aus = in_node("console.log(JSON.stringify([1, 2].map(n => hilfeGruppe(['g', 'Titel', ['pause', 'urlaub'].slice(0, n)], {}, ''))));")
        self.assertIn('1<span class="sr"> Frage</span>', aus[0])
        self.assertIn('2<span class="sr"> Fragen</span>', aus[1])

    def test_sprungziel_oeffnet_seine_gruppe(self):
        """#/hilfe/pause: die Gruppe „Zeiten buchen“ und der Abschnitt sind offen, alle anderen Gruppen zu."""
        html = hilfe(HASH="#/hilfe/pause")["html"]
        self.assertEqual([g for g, offen, _ in self.gruppen(html) if offen], ["zeiten_buchen"])
        self.assertEqual(re.findall(r'data-abschnitt="(\w+)" open', html), ["pause"])

    def filtern(self, schritte):
        """Führt hilfeFiltern auf einer nachgebauten Liste aus (zwei Gruppen, je zwei Abschnitte), Wort für Wort aus schritte.
        Gibt je Schritt [[Gruppe offen, Gruppe versteckt, [[Abschnitt offen, versteckt] …]] …] zurück. Gruppe b ist vorher offen (Sprungziel)."""
        return in_node("\n".join([
            "const abschnitt = text => ({hidden: false, open: false, dataset: {abschnitt: text}, querySelectorAll: () => [{textContent: text}]});",
            "const gruppe = (offen, ...texte) => { const a = texte.map(abschnitt); return {hidden: false, open: offen, a, querySelectorAll: () => a}; };",
            "const g = [gruppe(false, 'Urlaub planen', 'Resturlaub'), gruppe(true, 'Pause', 'Gleitzeit')];",
            "const feld = {value: ''}, leer = {textContent: '', querySelectorAll: () => []};",   # leer steht auch für Trefferliste und Zahl
            "document.querySelectorAll = () => g; document.querySelector = s => s === '#hilfe-suche' ? feld : leer; const $ = s => document.querySelector(s);",
            f"const aus = {json.dumps(schritte)}.map(w => {{ feld.value = w; hilfeFiltern();",
            "  return g.map(x => [x.open, x.hidden, x.a.map(d => [d.open, d.hidden])]); });",
            "console.log(JSON.stringify(aus));"]))

    def test_erster_aufruf_laesst_sprungziel_offen(self):
        """Leeres Wort beim Zeichnen (vorher kein Wort): die offene Gruppe des Sprungziels bleibt offen."""
        (zustand,) = self.filtern([""])
        self.assertEqual([offen for offen, _, _ in zustand], [False, True])

    def test_suche_oeffnet_treffer_und_blendet_rest_aus(self):
        """„urlaub“: Gruppe a offen mit beiden Abschnitten, Gruppe b ausgeblendet."""
        (_, zustand) = self.filtern(["", "urlaub"])
        self.assertEqual(zustand[0], [True, False, [[True, False], [True, False]]])
        self.assertEqual(zustand[1][1], True)

    def test_suche_leeren_klappt_alles_zu(self):
        """Nach einem Wort und Leeren: alle Gruppen sichtbar und zu, alle Abschnitte sichtbar und zu."""
        zustand = self.filtern(["", "pause", ""])[-1]
        self.assertEqual(zustand, [[False, False, [[False, False], [False, False]]], [False, False, [[False, False], [False, False]]]])

    def test_satz_oben_und_css(self):
        """Hinweis oben nennt das Aufklappen der Bereiche; summary der Gruppe mindestens 44 px hoch, die Zahl nennt Screenreadern „Fragen“ (Klasse sr der Grundlage)."""
        self.assertIn("Wähle einen Bereich zum Aufklappen.", hilfe()["html"])
        css = webtext.lesen("seiten/hilfe.css")
        self.assertRegex(css, r"details\.hilfe-gruppe>summary\{[^}]*min-height:44px")


class Suche(unittest.TestCase):
    """Suchfeld oben: filtert beim Tippen über Titel und Text (reiner DOM-Filter, kein innerHTML)."""

    def trifft(self, text, wort):
        """Liefert, ob hilfeTrifft den Text für das Suchwort findet."""
        return in_node(f"console.log(JSON.stringify(hilfeTrifft({json.dumps(text)}, {json.dumps(wort)})));")

    def test_treffer(self):
        """Groß und klein egal, jedes Wort muss vorkommen, leeres Suchwort trifft alles."""
        self.assertTrue(self.trifft("Urlaub planen", "URLAUB"))
        self.assertTrue(self.trifft("Kacheln anpassen", "kacheln anp"))
        self.assertFalse(self.trifft("Urlaub planen", "urlaub krank"))
        self.assertTrue(self.trifft("Urlaub", "  "))

    def test_feld_oben_mit_beschriftung(self):
        """Feld type=search mit Beschriftung vor der ersten Gruppe, „Nichts gefunden“ als Statuszeile, 44 px hoch."""
        html = hilfe()["html"]
        self.assertRegex(html, r'<label for="hilfe-suche">[^<]+</label><input type="search" id="hilfe-suche"')
        self.assertLess(html.index('id="hilfe-suche"'), html.index('class="hilfe-gruppe"'))
        self.assertIn('<p id="hilfe-leer" class="leer" role="status"></p>', html)
        self.assertRegex(webtext.lesen("seiten/hilfe.css"), r"#hilfe-suche\{[^}]*min-height:44px")

    def test_escape_leert(self):
        """Escape im Feld leert die Suche (eigene Taste, sonst schlösse das Escape der Seite nur ein Blatt)."""
        taste = webtext.block(webtext.lesen("seiten/hilfe.js"), "function hilfeSuchTaste(")
        self.assertIn('e.key === "Escape"', taste)
        self.assertIn('value = ""', taste)
        self.assertIn("hilfeFiltern()", taste)


class FrageKnopf(unittest.TestCase):
    """„?“ neben dem Seitentitel: Ziel je Seite, Ersatz bei ausgeblendetem Abschnitt, Rückweg zur Ausgangsseite."""

    def ziel(self, seite, unter="", **konfig):
        """Liefert das Hilfe-Ziel für Seite und Unterseite bei den gegebenen Regeln."""
        return in_node(f"console.log(JSON.stringify(hilfeZiel({json.dumps(seite)}, {json.dumps(unter)})));", konfig=konfig)

    def test_ziel_je_seite(self):
        self.assertEqual(self.ziel("woche"), "buchen")
        self.assertEqual(self.ziel("einstellungen", "aussehen"), "aussehen")
        self.assertEqual(self.ziel("einstellungen", "gibtsnicht"), "gueltigkeit")
        self.assertEqual(self.ziel("export"), "exporte")

    def test_update_unter_ueber_die_app(self):
        """U11 (09.12.2026): „Neue Version“ steht unter „Über die App“; dort führt „?“ zur Update-Hilfe, unter „Geräte und Anmeldung“ nicht mehr."""
        ziel = lambda unter: in_node(f"console.log(JSON.stringify(hilfeZiel('einstellungen', '{unter}')));", plattform="desktop")
        self.assertEqual(ziel("ueber"), "update")
        self.assertNotEqual(ziel("geraete"), "update")
        self.assertEqual(self.ziel("einstellungen", "ueber"), "fehlerprotokoll")        # Web-App: ohne Schalter das Fehlerprotokoll

    def test_ersatz_wenn_ausgeblendet(self):
        """Steuer ohne Homeoffice-Übersicht: Quote; ohne Quote die Grundlage „aufbau“."""
        self.assertEqual(self.ziel("steuer", module_aus=["nachweis"]), "quote")
        self.assertEqual(self.ziel("steuer", ho_modus="kein"), "aufbau")

    def test_jede_seite_hat_ein_ziel(self):
        """Jede Seite außer der Hilfe hat einen Abschnitt in HILFE_ZU_SEITE."""
        seiten = re.findall(r"(\w+): (?:seite\w+|async)", webtext.lesen("anlauf.js").split("const SEITEN = {")[1].split("};")[0])
        self.assertEqual(sorted(s for s in seiten if s not in tabellen()["seite"]), ["hilfe"])

    def test_ziel_offen_und_andere_zu(self):
        """#/hilfe/pause: genau dieser Abschnitt ist aufgeklappt."""
        html = hilfe(HASH="#/hilfe/pause")["html"]
        self.assertEqual(re.findall(r'data-abschnitt="(\w+)" open', html), ["pause"])

    def test_zurueck_knopf_nur_ueber_frage(self):
        """Kam man über „?“, steht oben „Zurück zu <Seite>“ (Aktion hilfeZurueck), sonst nicht."""
        mit = hilfe(RUECK="Woche")["html"]
        self.assertRegex(mit, r'<button type="button" data-klick="hilfeZurueck">[^<]*Zurück zu Woche</button>')
        self.assertLess(mit.index("hilfeZurueck"), mit.index('class="hilfe-gruppe"'))
        self.assertNotIn("hilfeZurueck", hilfe()["html"])

    def test_knopf_in_der_symbolleiste(self):
        """index.html: das „?“ steht als rundes Symbol in der Kopfleiste vor der Lupe (Auftrag 23.11.2026); sichtbar nur, wenn das Token --kopf-hilfe
        es zeigt (seit D12, Plan 09.12.2026: am Handy im Menü, am Rechner Hilfe nur in der Navigation). anlauf.js kennt beide Aktionen, zeigen() setzt es je Seite."""
        index = webtext.lesen("index.html")
        self.assertIn('<h1 id="titel" tabindex="-1">Zeiterfassung</h1>', index)
        self.assertNotIn("titel-zeile", index)
        self.assertRegex(index, r'<button id="titel-hilfe" class="rund leiste" type="button" data-klick="hilfeZuSeite" aria-label="Hilfe" title="Hilfe" hidden>\?</button>'
                                r'\s*<button id="suche-knopf"')
        self.assertIn('$("#titel-hilfe").click()', webtext.block(webtext.lesen("darstellung.js"), "function menueBlatt("))
        aktionen = webtext.lesen("anlauf.js").split("const AKTIONEN = {")[1].split("};")[0]
        for name in ("hilfeZuSeite", "hilfeZurueck"):
            self.assertRegex(aktionen, rf"\b{name}\b")
        self.assertIn("hilfeKnopfSetzen(name);", webtext.block(webtext.lesen("grundlage.js"), "async function zeigen("))
        self.assertIn('"Hilfe zu " + fensterTitel(seite)', webtext.lesen("bausteine/blatt.js"))


class Sicherheit(unittest.TestCase):
    """Werte aus den Regeln gehen nur maskiert in die Seite (kein HTML aus Daten)."""

    def test_regelwerte_maskiert(self):
        """Ein Wert mit Markierung in den Regeln steht nur als Text auf der Seite."""
        html = hilfe(konfig={"arbeitstage": BOESE, "bundesland": BOESE}, plattform="android")["html"]
        self.assertNotIn("<img", html)

    def test_kein_innerhtml_und_eval(self):
        """Die Hilfe enthält weder innerHTML noch eval."""
        self.assertNotRegex(webtext.lesen("seiten/hilfe.js"), r"innerHTML|\beval\(|new Function")


# Wendungen über frühere Fassungen, Umstiege und Umbenennungen: die App ist noch nicht ausgeliefert, solche Sätze verwirren nur.
# Bewusst eng gefasst, damit echte Wortbedeutungen bleiben („früher als Kommen“, „frühere Jahre“, „wie bisher im Schnitt“, „bisherigen Stand“).
ALTLAST = (r"gibt es nicht mehr", r"\bbisher (?:eine|genutzt)", r"\bfrüher (?:eine|genutzt|hieß)", r"\(früher\b", r"früherer name",
           r"(?:ältere|frühere)n? (?:fassung|app)", r"\b(?:seit|bis) version", r"\balten? app\b", r"aktualisiere darum alle", r"alte lesezeichen")
REPO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SEITEN_FUER_ALLE = ("mobil/web/APP-REPO.md", "fertige-apps/LIESMICH.md", "fertige-apps/android/README.md", "fertige-apps/iphone/README.md",
                    "fertige-apps/nas/README.md", "fertige-apps/windows/README.md")   # öffentliche Seite und Download-Texte


class DatenschutzSeiteInDerHilfe(unittest.TestCase):
    """Auftrag 23.11.2026: Der Abschnitt Datenschutz verlinkt die Datenschutzerklärung nur in der Web-App ohne Server auf GitHub Pages."""

    def abschnitt(self, plattform: str, host: str) -> str:
        """HTML des Abschnitts „datenschutz“ der Fassung plattform auf dem Rechner host."""
        html = hilfe(plattform=plattform, HOST=host)["html"]
        return html[html.index('data-abschnitt="datenschutz"'):][:12000]

    def test_link_nur_auf_github_pages(self):
        link = '<a href="datenschutz.html">Datenschutzerklärung dieser Seite</a>'
        self.assertIn(link, self.abschnitt("browser", "konto.github.io"))
        for plattform, host in (("browser", "zeit.example.org"), ("browser", "localhost"), ("server", "konto.github.io"), ("android", "localhost")):
            with self.subTest(plattform=plattform, host=host):
                self.assertNotIn("datenschutz.html", self.abschnitt(plattform, host))

    def test_kontakt_und_widerspruch_nur_auf_github_pages(self):
        """01.12.2026: wie die Datenschutzerklärung (mobil/web/datenschutz.html) Kontakt per E-Mail und Widerspruch gegen die Logs bei GitHub;
        nur auf GitHub Pages, weil nur dort der Entwickler für die Seite verantwortlich ist."""
        adresse = "zeiterfassung.app" + "@" + "icloud.com"
        pages = self.abschnitt("browser", "konto.github.io").split("</details>")[0]
        self.assertIn(f'<a href="mailto:{adresse}">{adresse}</a>', pages)
        self.assertIn("widersprechen", pages)
        self.assertIn("Dort steht auch, an wen du dich wendest, wenn du den Protokollen bei GitHub widersprechen willst (Art. 21 DSGVO).", pages)
        self.assertNotIn("Server-Logs", pages)   # die Datenschutzerklärung sagt „Protokolle“ und erklärt kein „Wie“
        for plattform, host in (("browser", "localhost"), ("server", "konto.github.io"), ("desktop", "localhost"), ("android", "localhost")):
            with self.subTest(plattform=plattform, host=host):
                self.assertNotIn(adresse, self.abschnitt(plattform, host).split("</details>")[0])

class KeineAltlast(unittest.TestCase):
    """Hilfe und öffentliche Texte erwähnen keine früheren Fassungen, Umstiege oder Umbenennungen."""

    def test_hilfe_ohne_altlast(self):
        """Jede Fassung: keine Wendung aus ALTLAST."""
        for plattform in ("server", "android", "desktop", "browser"):
            text = klartext(hilfe(plattform=plattform, PERSON="x", ADMIN=True)["html"])
            with self.subTest(plattform=plattform):
                self.assertEqual([m for m in ALTLAST if re.search(m, text, re.I)], [])

    def test_oeffentliche_texte_ohne_altlast(self):
        """Seite des App-Repos und Download-Texte: keine Wendung aus ALTLAST."""
        for datei in SEITEN_FUER_ALLE:
            with open(os.path.join(REPO, datei), encoding="utf-8") as f:
                text = f.read()
            with self.subTest(datei=datei):
                self.assertEqual([m for m in ALTLAST if re.search(m, text, re.I)], [])



def startwerte_karte(modus: str) -> str:
    """Karte „Erfassung gültig ab“ (einstellungen_person.js) im Homeoffice-Modus modus, in Node gezeichnet."""
    person = webtext.lesen("seiten/einstellungen_person.js")
    untergrenze = [z for z in person.splitlines() if z.startswith("const STARTWERTE_FRUEHESTENS ")]
    return in_node("\n".join(["const md = n => ` data-modul=\"${n}\"`, zeitHeuteIso = () => datumZuIso(heute);", *untergrenze, webtext.block(person, "const startwertFeld"), webtext.block(person, "function startwerteKarte("),
                              "console.log(JSON.stringify(startwerteKarte({ab: '', stand_bis: '', ho: '', dst: '', urlaub: 0, gleittage: 0, krank: 0, kind_krank: 0, gleitzeit: ''})));"]),
                   konfig={"ho_modus": modus})


class Endpruefung(unittest.TestCase):
    """Befunde der Endprüfung 23.11.2026: Hilfe, Rundgang und Seiten sagen dasselbe wie der Code."""

    @classmethod
    def setUpClass(cls):
        """Rendert die volle Hilfe für Android einmal für alle Tests."""
        cls.voll = hilfe(plattform="android", PERSON="x", ADMIN=True)["html"]

    def a(self, s, html=None):
        """Klartext des Abschnitts s der vollen Seite (Android, mit Anmeldung) oder von html."""
        return abschnitt(html or self.voll, s)

    def test_startwerte_felder_nach_modus(self):
        """Ohne Homeoffice ist das Feld HO-Zeit versteckt, bei „Nur Homeoffice“ die Büro-Zeit; die Eingabe bleibt im Formular."""
        kein, nur, beide = startwerte_karte("kein"), startwerte_karte("nur"), startwerte_karte("grenze")
        self.assertRegex(kein, r'<div hidden><label for="sw-ho">')
        self.assertNotRegex(kein, r'<div hidden><label for="sw-dst">')
        self.assertRegex(nur, r'<div hidden><label for="sw-dst">')
        self.assertNotIn("hidden", beide)
        t = self.a("startwerte")
        for name in ("HO-Zeit", "Büro-Zeit", "Gleitzeit-Saldo", "Startwerte speichern"):
            self.assertIn(name, t)

    def test_startwerte_genommene_tage(self):
        """Startwerte: „schon genommene Tage (…)“ statt „schon genommene Urlaub, …“; die Aufzählung sagt „Tage“ nicht doppelt (Sichtung 16.12.2026)."""
        t = self.a("startwerte")
        self.assertIn("schon genommene Tage (Urlaub, Gleittage, Kranktage und „Kind krank“)", t)
        self.assertNotIn("genommene Urlaub", t)
        ohne = abschnitt(hilfe(konfig={"module_aus": ["gleittage", "krank", "kind_krank"]})["html"], "startwerte")
        self.assertIn("schon genommene Tage (Urlaub)", ohne)

    def test_anfang_nennt_die_grenze(self):
        """Die Einrichtung fragt im Modus „mit Grenze“ nach der Homeoffice-Grenze, sonst nicht."""
        self.assertIn("Homeoffice-Grenze", self.a("anfang"))
        self.assertNotIn("Homeoffice-Grenze", abschnitt(hilfe(konfig={"ho_modus": "ohne"})["html"], "anfang"))

    def test_uebersicht_karten(self):
        """Eigener Abschnitt zu den Karten der Übersicht; das „?“ der Übersicht springt dorthin."""
        t = self.a("uebersicht_karten")
        for wort in ("Heute", "Diese Woche", "Spitze für deine Grenze", "Prognose", "Kachel", "Heute eintragen", "Am Handy stehen Heute und Woche nebeneinander"):
            self.assertIn(wort, t)
        self.assertNotIn("am Handy untereinander", t)   # schmal stehen Heute und Woche zu zweit (--start-kennzahlen:2)
        ohne_uhr = abschnitt(hilfe(konfig={"module_aus": ["stempel", "freizeit"]})["html"], "uebersicht_karten")
        self.assertIn("Ihr Hauptknopf heißt Heute eintragen.", ohne_uhr)
        self.assertIn("Urlaub und Krank bilden eine Kachel", ohne_uhr)   # die Kontenkachel gibt es auch ohne Freizeitkonto
        self.assertIn("Gleitzeit-Verlauf.. Folge und Auswahl", t)   # Skala und Mitzählen stehen unter uebersicht_heute (höchstens 4 Sätze, keine Strichpunkt-Kette)
        self.assertNotIn("laufender Uhr läuft sie", t)
        self.assertNotIn("laufender Uhr", ohne_uhr)   # ohne Stempeluhr läuft die Gleitzeit-Kachel nicht mit
        self.assertNotIn("außen am Ring ist die Grenze", self.a("quote_ampel"))   # nicht dasselbe Wort wie das Dreieck der gelben Stufe
        self.assertIn("Spitze außen am Ring", self.a("quote_ampel"))
        ohne = abschnitt(hilfe(konfig={"ho_modus": "kein"})["html"], "uebersicht_karten")
        self.assertNotIn("Ring", ohne)
        self.assertEqual(tabellen()["seite"]["start"], "uebersicht_karten")
        aus = abschnitt(hilfe(konfig={"module_aus": ["woche", "gleitzeit", "urlaub", "freizeit", "krank"]})["html"], "uebersicht_karten")
        self.assertNotIn("Diese Woche", aus)
        self.assertNotIn("Freizeitkonto", aus)   # die Kachel Heute bleibt immer
        self.assertNotIn("bilden eine Karte", aus)   # ohne Urlaub und Krank keine Kontenkarte
        ordnen = abschnitt(hilfe(konfig={"module_aus": ["urlaub", "krank"]})["html"], "uebersicht_anordnen")
        self.assertNotIn("Urlaub, Krank", ordnen)   # Module aus: die Kontenkarte nennt nur uebersicht_karten, mit ihrer Bedingung
        self.assertRegex(webtext.lesen("grundlage.css"), r"\.reihe>div\[hidden\]\{display:none!important\}")   # sonst schlägt .reihe>div{display:flex} das hidden

    def test_stempel_taste_nur_am_handy(self):
        """Die Stempel-Taste gibt es nur am Handy; läuft die Uhr seit einem früheren Tag, öffnet sie das Blatt."""
        t = self.a("plus_taste")
        self.assertIn("Am Handy", t)
        self.assertIn("Kommen und Gehen in der Hauptkachel", t)
        self.assertIn("früheren Tag", t)

    def test_stempel_taste_karte_heute_klar(self):
        """Der Satz zur Hauptkachel nennt sie ausdrücklich (kein „die hat …, ihr Knopf …“); „Pause“ nur bei laufender Uhr."""
        t = self.a("plus_taste")
        self.assertNotIn("die hat", t)
        self.assertNotIn("ihr Knopf", t)
        self.assertIn("macht die Taste Weiter wie die Hauptkachel.. In der Hauptkachel öffnet „Gehen“ das Blatt der Stempeluhr. Die Stempel-Taste bucht sofort aus.. "
                      "Bei laufender Uhr hat die Hauptkachel dazu einen Knopf Pause", t)
        self.assertNotIn("; dort öffnet", t)

    def test_tag_blatt_neuer_eintrag_auch_bei_laufender_uhr(self):
        """„+ neuer Eintrag“ erscheint mit Eintrag oder laufender Stempeluhr; „Bearbeiten“ gibt es am Rechner nie, darum nicht im selben Satz."""
        self.assertNotIn("„Bearbeiten“ erscheinen erst", self.a("tag_blatt"))
        self.assertIn("„+ neuer Eintrag“ erscheint erst, wenn der Tag einen Eintrag hat oder die Stempeluhr läuft.", self.a("tag_blatt"))
        ohne = abschnitt(hilfe(konfig={"module_aus": ["stempel"]})["html"], "tag_blatt")
        self.assertIn("„+ neuer Eintrag“ erscheint erst, wenn der Tag einen Eintrag hat.", ohne)

    def test_tag_blatt_bearbeiten_nur_am_handy(self):
        """Den Knopf „Bearbeiten“ gibt es nur am Handy (am Rechner steht der Tag daneben): jede Nennung sagt das."""
        t = self.a("tag_blatt")
        self.assertIn("dasselbe Formular wie Bearbeiten am Handy", t)
        self.assertIn("Bearbeiten öffnet am Handy den ganzen Tag", t)
        self.assertEqual(t.count("Bearbeiten"), 2)

    def test_zutun_spaeter_auch_rot(self):
        """„Später“ gilt auch für rote Einträge, nur „Nicht mehr zeigen“ nicht."""
        self.assertNotIn("rote bleiben stehen", self.a("zutun"))
        self.assertIn("nicht für rote", self.a("zutun"))

    def test_gleitzeit_grenze_0_kein_hinweis(self):
        """Grenze 0 = kein Hinweis (23.11.2026): Die Hilfe nennt nur die Richtung mit Grenze; beide 0: kein Satz über Grenzen und Hinweis."""
        nur_minus = hilfe(konfig={"zutun_saldo_grenze": 0, "zutun_saldo_minus": 10})["html"]
        self.assertIn("über 10 Std. im Minus, meldet", abschnitt(nur_minus, "zutun"))
        self.assertNotIn("im Plus", abschnitt(nur_minus, "zutun"))
        self.assertIn("Grenzlinien stehen bei 10 Std. im Minus.", abschnitt(nur_minus, "gleitzeit_verlauf"))
        aus = hilfe(konfig={"zutun_saldo_grenze": 0, "zutun_saldo_minus": 0})["html"]
        self.assertNotIn("meldet sie das", abschnitt(aus, "zutun"))
        self.assertNotIn("Grenzlinien", abschnitt(aus, "gleitzeit_verlauf"))
        self.assertNotIn("Liegt das Konto darüber", abschnitt(aus, "gleitzeit_verlauf"))
        self.assertIn("0 heißt kein Hinweis", abschnitt(aus, "gleitzeit_verlauf"))
        self.assertIn("über 40 Std. im Plus oder 40 Std. im Minus, meldet", self.a("zutun"))
        self.assertIn("Grenzlinien stehen bei 40 Std. im Plus und 40 Std. im Minus.", self.a("gleitzeit_verlauf"))   # beide Linien zugleich: „und“, nicht „oder“

    def test_gleitzeit_grenzen_nur_mit_zutun(self):
        """Die Felder der Grenzen gibt es nur mit dem Modul Zu tun."""
        self.assertNotIn("Regeln", abschnitt(hilfe(konfig={"module_aus": ["zutun"]})["html"], "gleitzeit_verlauf"))
        self.assertIn("Regeln", self.a("gleitzeit_verlauf"))

    def test_urlaub_wege(self):
        """Angesparter Urlaub unter „Erweitert“; Planung über „Urlaub planen“ mit Raster, auch Sonderurlaub; ohne Seite Urlaub keine Planung."""
        self.assertIn("Abwesenheit → Urlaub → Erweitert", self.a("angespart"))
        planung = self.a("planung")
        self.assertIn("Abwesenheit → Urlaub → Urlaub planen", planung)
        self.assertNotIn("Von und Bis", planung)
        self.assertIn("Eintragen", planung)
        self.assertIn("Sonderurlaub", planung)
        self.assertNotIn("Sonderurlaub", abschnitt(hilfe(konfig={"module_aus": ["sonderurlaub"]})["html"], "planung"))
        self.assertNotIn("planung", hilfe(konfig={"module_aus": ["urlaub"]})["schluessel"])

    def test_brueckentage(self):
        """Bis zu 25 Vorschläge mit bis zu 6 Urlaubstagen (Entscheidung des Entwicklers 06.12.2026), mindestens doppelt so viele freie Tage (Regel vom 26.11.2026); eingetragen wird erst im Blatt mit „Eintragen“."""
        t = self.a("brueckentage")
        for muss in ("bis zu 25 je Jahr", "bis zu 6 Urlaubstage", "doppelt so viele freie Tage", "die 3 besten", "je Feiertag nur einen", "nach Monat",
                     "„Alle 12 Vorschläge“", "Tage am Stück", "geschenkt", "Wochenende", "freien Teilzeit-Tag",
                     "3 Sterne bei mindestens einem geschenkten Tag je Urlaubstag, 2 bei einem je zwei Urlaubstage, sonst 1", "mehr als dein Rest an Erholungsurlaub (ohne Angesparten Urlaub)",
                     "planen kannst du trotzdem", "ohne Stunden", "schon etwas eingetragen, auch geplanter Urlaub", "verschwindet der Vorschlag"):   # Status der Karte; belegte fehlen (06.12.2026)
            self.assertIn(muss, t)
        self.assertNotIn("teilweise eingetragen", t)
        self.assertNotIn("Haken", t)
        self.assertNotIn("ein oder zwei", t)
        self.assertNotIn("möglichst ohne Überschneidung", t)                               # seit 13.12.2026 je Feiertag einer
        self.assertNotIn("4 freien Tagen", t)
        self.assertNotIn("Folgejahr", t)                                                   # nur noch das gezeigte Jahr
        self.assertIn("„Eintragen“", t)

    def test_brueckentage_aufklappen(self):
        """Eingeklappt ist nur „Alle N Vorschläge“ (mit Zahl, etwa 12) unter den 3 besten (Entscheidung des Entwicklers 05.12.2026), nicht die Überschrift der Karte."""
        t = self.a("brueckentage")
        self.assertIn("eingeklappt unter „Alle N Vorschläge“ (N ist ihre Zahl, etwa „Alle 12 Vorschläge“)", t)
        self.assertNotIn("auf die Überschrift", t)

    def test_unterschrift_spalten(self):
        """Ab Werk Ort, Datum und Unterschrift; die Spalte für Vorgesetzte nur mit „Zweite Unterschrift“."""
        t = self.a("unterschrift")
        for muss in ("Ort, Datum", "Zweite Unterschrift", "leer (von Hand)"):
            self.assertIn(muss, t)

    def test_excel_auch_ohne_homeoffice_uebersicht(self):
        """Excel gibt es seit 25.11.2026 auch beim Monat, also auch ohne Homeoffice-Übersicht; der Kalender nennt alle Abwesenheiten."""
        self.assertIn("Excel", self.a("exporte"))
        for konfig in ({"module_aus": ["nachweis"]}, {"ho_modus": "kein"}):
            with self.subTest(konfig):
                self.assertIn("Excel", abschnitt(hilfe(konfig=konfig)["html"], "exporte"))
        self.assertIn("Abwesenheiten", self.a("exporte"))

    def test_sicherung_je_fassung(self):
        """Server: Nachtsicherung um 03:10; Web-App: Speicher des Browsers; sonst beim ersten Start im Datenordner."""
        self.assertIn("03:10", abschnitt(hilfe(plattform="server")["html"], "sicherung"))
        self.assertIn("Speicher des Browsers", abschnitt(hilfe(plattform="browser")["html"], "sicherung"))
        self.assertIn("Datenordner", abschnitt(hilfe(plattform="desktop")["html"], "sicherung"))

    def test_handy_sicherung_nur_android_und_browser(self):
        """Die verschlüsselte Sicherung gibt es in der Android-App und der Web-App ohne Server."""
        for plattform, da in (("android", True), ("browser", True), ("desktop", False), ("server", False)):
            with self.subTest(plattform):
                self.assertEqual("handy_sicherung" in hilfe(plattform=plattform)["schluessel"], da)
        self.assertIn("Sicherung erstellen", abschnitt(hilfe(plattform="browser")["html"], "handy_sicherung"))
        self.assertNotIn("Nur in der Android-App", self.a("handy_sicherung"))

    def test_vorschau_start_nur_in_der_web_app(self):
        """Die Vorschau beim Start gibt es nur in der Web-App ohne Server (Merker data-kern aus start.js), darum nur dort der Abschnitt."""
        for plattform, da in (("browser", True), ("server", False), ("desktop", False), ("android", False)):
            with self.subTest(plattform):
                self.assertEqual("vorschau_start" in hilfe(plattform=plattform)["schluessel"], da)
        self.assertIn("Wird aktualisiert", abschnitt(hilfe(plattform="browser")["html"], "vorschau_start"))

    def test_daten_und_sync_texte(self):
        """Neue Version beim Zurückkehren; dieses Gerät als Speicherort; die Seite heißt Synchronisierung."""
        self.assertIn("Zurückkehren", abschnitt(hilfe(plattform="browser")["html"], "neue_version"))
        self.assertIn("dieses Gerät als Speicherort", self.a("sync"))
        self.assertIn("Seite Synchronisieren", self.a("sync_aus"))

    def test_einstellungen_texte(self):
        """Aussehen nur auf diesem Gerät, Zeitformat „07:30“, Profile wahlweise mit Darstellung, OpenSSL ohne „weiter“."""
        self.assertIn("Akzentfarbe gelten nur auf diesem Gerät", self.a("aussehen"))
        rechner = abschnitt(hilfe(plattform="desktop")["html"], "aussehen")
        self.assertIn("eigenes Fenster", rechner)                           # Browser-Wahl nur, wenn das eigene Fenster nicht geht
        self.assertNotIn("eigenes Fenster", self.a("aussehen"))
        self.assertIn("07:30", self.a("zeitformat"))
        self.assertNotRegex(self.a("zeitformat"), r"(?<!0)7:30")
        self.assertIn("wahlweise", self.a("profile"))

    def test_druck(self):
        """Druck (30.11.2026): schlicht und hell, ohne Menü, Leisten und Knöpfe; vom Monatsnachweis nur die Vorschau (keindruck in monatsnachweis.js)."""
        text = self.a("aussehen")
        self.assertIn("ohne Menü, Leisten und Knöpfe", text)
        self.assertIn("vom Monatsnachweis nur die Vorschau", text)
        self.assertNotIn("weiter OpenSSL", self.a("datenschutz"))

    def test_werkseinstellungen(self):
        """Abschnitt „Alles zurücksetzen“ mit Weg, nicht in der Demo und nicht über die freigegebene Oberfläche."""
        t = self.a("zuruecksetzen")
        self.assertIn("Einstellungen → Module und Profile → Werkseinstellungen", t)
        self.assertIn("anderen Geräte behalten", t)
        self.assertIn("Vorher meldet sich die App vom Synchronisieren ab", t)          # Entscheidung der Leitung 16.12.2026: nur dieses Gerät
        self.assertIn("läuft dort weiter", t)
        self.assertNotIn("zuruecksetzen", hilfe(DEMO={"aktiv": True})["schluessel"])
        self.assertNotIn("zuruecksetzen", hilfe(FERN=True)["schluessel"])

    def test_weg_ohne_homeoffice(self):
        """Ohne Homeoffice hat der Bereich „Jahr“ nur einen Reiter: Der Weg heißt „Jahr“, nicht „Jahr → Jahr“."""
        self.assertEqual(in_node('console.log(JSON.stringify(weg("jahr")));', konfig={"ho_modus": "kein"}), "Jahr")
        self.assertEqual(in_node('console.log(JSON.stringify(weg("jahr")));'), "Homeoffice → Jahr")


class EndpruefungSeiten(unittest.TestCase):
    """Befunde der Endprüfung 23.11.2026 an den Seiten (Quelltext)."""

    def test_pausenregel_mit_echtem_weg(self):
        """Der Hinweis zur Pausenregel nennt den echten Weg, keine Seite „Regeln“."""
        for datei in ("stempeluhr.js", "bausteine/tagblatt.js"):
            with self.subTest(datei):
                js = webtext.lesen(datei)
                self.assertNotIn("unter „Regeln“ einstellbar", js)
                self.assertIn('weg("einstellungen", "arbeitszeit")', js)

    def test_sync_hinweise(self):
        """Passwort der Sicherung steht auf der Seite Sicherung; Seite und Schalter heißen wie in der App."""
        self.assertNotIn("Erst oben unter „Passwort der Sicherung“", webtext.lesen("darstellung.js"))
        self.assertNotIn("Desktop- oder Android-App", webtext.lesen("seiten/einstellungen_geraete.js"))
        self.assertNotIn("„Synchronisierung“ aus", webtext.lesen("seiten/einstellungen_module.js"))

    def test_steuer_und_export_nach_modulen(self):
        """Steuer: Knöpfe über exportKnoepfe (Format-Module) mit allen Formaten; Export: Homeoffice-Übersicht nur mit Homeoffice."""
        steuer = webtext.lesen("seiten/steuer.js")
        self.assertNotIn("STEUER_FORMATE", steuer)
        self.assertIn("exportKnoepfe(FORMATE_UEBERSICHT", steuer)
        self.assertIn('modulAn("nachweis") && hoModus() !== "kein"', webtext.block(webtext.lesen("seiten/export.js"), "async function seiteExport("))

    def test_koppeln_mit_qr_in_der_fuehrung(self):
        """Android: Schritt „Per Code“ der Einrichtung bietet „QR-Code scannen“ samt Kamerabild."""
        sync = webtext.lesen("seiten/sync.js")
        self.assertIn('id="sync-video"', webtext.block(sync, "function syncAngabenHtml("))
        self.assertIn('kl("syncScannen")', webtext.block(sync, "function syncSchrittInhalt("))

    def test_modulnamen_wie_reiter(self):
        """Die Modul-Schalter heißen wie die Reiter der Navigation."""
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
        from daten import konfig
        for modul, name in (("urlaub", "Urlaub"), ("export", "Export"), ("jahr", "Jahr"), ("abgleich", "Synchronisieren")):
            self.assertEqual(konfig.MODULE[modul], name)
        self.assertTrue(konfig.MODULE["horest"].startswith("Spielraum"))     # „Krankmeldungen“ und „Homeoffice-Übersicht“ bleiben (Vorgaben 18.11.2026, test_webapp)


class Satzzeichen(unittest.TestCase):
    """Prüfbefund 24.11.2026: „Rechtsauskunft.; die Vorgabe …“ (Hilfe) und „gilt bis 31.03.. Danach …“ (Urlaub): kein doppeltes Satzzeichen."""

    def test_hilfe_ohne_punkt_vor_semikolon(self):
        self.assertNotIn(".;", webtext.lesen("seiten/hilfe.js"))

    def test_frist_ohne_doppelten_punkt(self):
        quelle = webtext.lesen("seiten/urlaub.js")
        anfang = quelle.index("function fristHinweis")
        frist = quelle[anfang:quelle.index("\n}", anfang)]
        self.assertNotIn("${bis}.", frist)   # bis („31.03.“) endet schon mit dem Punkt


class Dienstbefreiung0912(unittest.TestCase):
    """Dienstbefreiung (Entscheidung des Entwicklers 09.12.2026): Die Hilfe nennt mehr Anlässe als den Arzttermin (U16) und rechnet das Beispiel
    „Einsatz mitten am Tag“ vor (U20, belegt in test_dienstbefreiung.EinsatzMittenAmTag)."""

    def test_anlaesse(self):
        text = abschnitt(hilfe()["html"], "dienstbefreiung")
        for wort in ("Feuerwehreinsatz", "Ehrenamt", "Schöffe", "Behördengang"):   # Stilblatt 17.12.2026: Beispiel Feuerwehreinsatz, kein Arzttermin
            self.assertIn(wort, text)
        self.assertNotIn("Arzttermin", text)

    def test_beispiel_einsatz_mitten_am_tag(self):
        text = abschnitt(hilfe()["html"], "dienstbefreiung")
        for teil in ("08:00", "10:30", "13:30", "16:00", "3:00", "Pause"):
            self.assertIn(teil, text)

    def test_sondertage_karte_nennt_anlaesse(self):
        quelle = webtext.lesen("seiten/sondertage.js")
        self.assertIn("Feuerwehreinsatz, Ehrenamt", quelle)   # Stilblatt 17.12.2026: kein Arzttermin
        self.assertNotIn("Arzttermin", quelle)


class HilfeAngleichen1212(unittest.TestCase):
    """Funde H8, H9, H25, H28, H29, H30 (Hilfe-Abgleich 12.12.2026): die Hilfe nennt, was die Oberfläche zeigt."""

    def test_h8_kein_urlaubstipp_in_der_uebersicht(self):
        """Entscheidung des Entwicklers 13.12.2026: die Übersicht zeigt keinen Urlaubstipp, die Hilfe nennt auch keinen."""
        for konfig in ({}, {"module_aus": ["krank"]}):
            self.assertNotIn("welchen Urlaubstagen", abschnitt(hilfe(konfig=konfig)["html"], "uebersicht_karten"))

    def test_h9_monat_nennt_monatsuebersicht(self):
        self.assertIn("Monatsübersicht", abschnitt(hilfe()["html"], "monat_raster"))

    def test_h25_uebersicht_nennt_alle_tage(self):
        text = abschnitt(hilfe()["html"], "uebersicht")
        for wort in ("Sonderurlaub", "Kind krank", "Dienstbefreiung", "Krank im Dienst"):
            self.assertIn(wort, text)
        ohne = abschnitt(hilfe(konfig={"module_aus": ["sonderurlaub", "kind_krank", "dienstbefreiung", "krank"]})["html"], "uebersicht")
        for wort in ("Sonderurlaub", "Kind krank", "Dienstbefreiung", "Krank im Dienst"):
            self.assertNotIn(wort, ohne)

    def test_h28_datenschutz_benutzername_oder_mail(self):
        self.assertIn("mit Benutzername oder E-Mail-Adresse und Passwort", abschnitt(hilfe()["html"], "datenschutz"))

    def test_h29_wiederherstellen_grenze(self):
        self.assertIn("höchstens 5&nbsp;MB", abschnitt(hilfe()["html"], "wiederherstellen"))

    def test_h30_sync_gefuehrte_einrichtung(self):
        for plattform in ("desktop", "android"):
            text = abschnitt(hilfe(plattform=plattform)["html"], "sync")
            self.assertIn("Alle Einstellungen zeigen", text)
            self.assertIn("Einrichten", text)
        self.assertNotIn("Alle Einstellungen zeigen", abschnitt(hilfe(plattform="server")["html"], "sync"))

class Endstand1712(unittest.TestCase):
    """Doku-Abgleich 17.12.2026 (Endstand Hilfe, beide Hälften): Sätze passen zur App und zum Stilblatt (Datum TT.MM., Dauer „Std.“)."""

    def setUp(self):
        """Quelltext der Hilfe einmal je Test lesen."""
        self.js = webtext.lesen("seiten/hilfe.js")

    def test_neue_saetze(self):
        for satz in ("Ein Tipp auf einen Tag öffnet ihn auf der Seite Tag. Im breiten Fenster steht er dort gleich zum Eintragen rechts daneben.",
                     "Die App braucht kein Konto beim Hersteller der App und keine fremde Cloud.",
                     "Fehlen weitere Arbeitstage ohne Eintrag, speichert <b>Speichern und weiter (noch 3)</b> und öffnet den nächsten.",
                     "Bei „Eigene Frist“ ist die Kappung der Gleitzeit ab Werk aus.",
                     "Es gilt ab 01.01. des Jahres.", "Der 15.08. (Mariä Himmelfahrt)",
                     "Ein solcher Tag gilt als erfüllt wie Urlaub. Vom Erholungsurlaub geht nichts ab.",
                     "</ul><p>Der Haken für die Freigabe heißt wie die Grenze",
                     "zum Beispiel in Bayern. Du tauschst 10 %",
                     "steht im Menü, im breiten Fenster in der Seitenleiste und unter <b>{weg_einstellungen_geraete}</b>.",
                     "nimmt die App es nicht an und nennt den Höchstwert.",
                     "Die Kamera nutzt die App nur zum Scannen des QR-Codes beim Koppeln.",
                     "Unter <b>Büro pro Woche</b> nimmst du",
                     "(beim Start[[am_server]] und nachts[[/]])",
                     "[[zutun]]<li>Klappt das Installieren nicht",
                     "Dienstbefreiung 3:00 Std.", "Mit 5:00 Std. Arbeit und 3:00 Std. Dienstbefreiung",
                     "An einem freien Tag nimmt die App keine Stunden Dienstbefreiung an.",
                     "<b>Öffentliche Adresse dieses Servers</b>",
                     'pausenleiste: "Bedienung-Zeiten-und-Stempeluhr#pausen-auf-einen-blick"',
                     'stand_geraete: "Synchronisieren#stand-der-geräte"', 'sync_symbol: "Synchronisieren#wann-synchronisiert-wird"'):
            self.assertIn(satz, self.js)

    def test_alte_saetze_weg(self):
        for alt in ("ohne Benutzerkonto", "Öffnest du den Tag über „Zu tun“", "ist dabei ab Werk aus", "ab 1.1.", "15.8.",
                    "Er gilt als erfüllt wie Urlaub", "unter 700 px", "<b>Jahres-Prognose</b>", "ist ein PDF[[ex_office]]", "Ab 1.11.",
                    "erfasst die App keinen Einsatz", "Mail-Anbieter"):
            self.assertNotIn(alt, self.js)


class NachPruefung1712(unittest.TestCase):
    """Nachprüfung der Hilfe 17.12.2026: Woche und Monat springen zur Seite Tag (zeitTagSprung), die Lupe steht immer im Kopf, klare Sätze."""

    def setUp(self):
        """Quelltext der Hilfe einmal je Test lesen."""
        self.js = webtext.lesen("seiten/hilfe.js")

    def test_neue_saetze(self):
        for satz in ("<p>Ein Tipp auf einen Tag in Woche oder Monat öffnet die Seite Tag. Am Rechner steht der Tag dort rechts daneben, am Handy öffnet ein Tipp auf den Tag das Blatt.</p>",
                     "<p>Tippe oben auf die <b>Lupe</b> oder wähle {weg_suche}.</p>",
                     "Die CSV des Monats hat feste Spalten. Kappzeit und Hinweis stehen hinten, leer, wenn nichts. So passen mehrere Monate untereinander.",
                     "ist eine Datei[[ex_pdf]] als PDF[[/]][[ex_pdf+ex_office]] oder[[/]][[ex_office]] für Word[[/]]."):
            self.assertIn(satz, self.js)

    def test_alte_saetze_weg(self):
        for alt in ("öffnet ihn zum Eintragen: am Handy als Blatt", "in Woche oder Monat öffnet ihn.", "fehlt die Lupe", "kein Konto beim Anbieter",
                    "immer dieselben Spalten", "als Word-Datei"):
            self.assertNotIn(alt, self.js)


if __name__ == "__main__":
    unittest.main()


class Endpruefung2611(unittest.TestCase):
    """Befunde der Endprüfung 26.11.2026: Begriff Tagesgrenze, einstellbare Grenze, Spalte Kappzeit nur in Dateien (nicht auf der Seite Monat)."""

    @classmethod
    def setUpClass(cls):
        """Rendert die volle Hilfe für Android einmal für alle Tests."""
        cls.voll = hilfe(plattform="android", PERSON="x", ADMIN=True)["html"]

    def test_pause_heisst_tagesgrenze(self):
        self.assertIn("Pause und Tagesgrenze", abschnitt(self.voll, "pause"))

    def test_grenze_folgt_der_einstellung(self):
        self.assertIn("Die Pause ist eingerechnet, höchstens bis zur 10-Stunden-Grenze.", abschnitt(self.voll, "wochenziel"))

    def test_spalte_kappzeit_in_den_dateien(self):
        for satz in ("mit dem Grund.. Die Monatsdatei (PDF, Excel), der Monatsnachweis mit Zeiten und die CSV „Alle Tage“ haben dann eine Spalte Kappzeit.",
                     "Die CSV des Monats hat die Spalte immer, leer an Tagen ohne."):
            self.assertIn(satz, abschnitt(self.voll, "kappzeit"))


class GrenzeNameNachEinstellung(unittest.TestCase):
    """A2 (08.12.2026): Die Kachel Heute nennt die Tagesgrenze wie die Einstellung von heute (grenzeName), abgeschaltet fehlt der Teil zur laufenden Uhr."""
    HEUTE = "2027-01-05"                                 # nach KAPPZEIT_AB; davor gilt fest 10 Stunden

    def kachel(self, **konfig) -> str:
        """Text des Abschnitts „Kachel Heute“ mit den Regeln konfig, heute = HEUTE."""
        return abschnitt(hilfe(konfig=konfig, HEUTE=self.HEUTE)["html"], "uebersicht_heute")

    def test_ab_werk(self):
        text = self.kachel()
        self.assertIn("Bei laufender Uhr steht dort auch die 10-Stunden-Grenze . Pause und gebuchte Zeit sind eingerechnet.", text)
        self.assertIn("„Soll erreicht um 16:30 · 10-Stunden-Grenze um 18:30“", text)

    def test_ganze_und_halbe_stunden(self):
        for minuten, name in ((540, "9-Stunden-Grenze"), (570, "Tagesgrenze 9:30 h")):
            with self.subTest(name):
                text = self.kachel(tagesgrenze_min=minuten)
                self.assertIn(f"Soll erreicht um 16:30 · {name} um 18:30", text)
                self.assertNotIn("10-Stunden-Grenze", text)

    def test_vor_dem_stichtag_zehn_stunden(self):
        text = abschnitt(hilfe(konfig={"tagesgrenze_min": 540}, HEUTE="2026-11-25")["html"], "uebersicht_heute")
        self.assertIn("10-Stunden-Grenze um 18:30", text)

    def test_gleitzeit_kachel_zaehlt_mit(self):
        """Die Kachel Gleitzeit hat eine eigene Skala und zählt bei laufender Uhr mit (nur mit Stempeluhr); „wie auf der Seite Woche“ stimmt nicht mehr."""
        text = self.kachel()
        self.assertIn("Gleitzeit-Verlauf der letzten 3 Wochen.. Links stehen Stunden: Nulllinie, oberste und unterste Stufe, wo Platz ist.. "
                      "Unten steht der Zeitraum.. Läuft die Uhr, zählt die Kachel mit.", text)
        self.assertNotIn("wie auf der Seite Woche", text)
        ohne_uhr = self.kachel(module_aus=["stempel"])
        self.assertIn("Unten steht der Zeitraum.", ohne_uhr)
        self.assertNotIn("zählt die Kachel mit", ohne_uhr)

    def test_abgeschaltet_ohne_teil_zur_uhr(self):
        text = self.kachel(tagesgrenze_an=False)
        self.assertNotIn("bei laufender Uhr", text)
        self.assertNotIn("Grenze", text)

    def wochenziel(self, **konfig) -> str:
        """Text des Abschnitts „Wochenziel“ mit den Regeln konfig, heute = HEUTE."""
        return abschnitt(hilfe(konfig=konfig, HEUTE=self.HEUTE)["html"], "wochenziel")

    def test_wochenziel_nennt_die_grenze_der_einstellung(self):
        self.assertIn("Die Pause ist eingerechnet, höchstens bis zur Tagesgrenze 9:30 h.",
                      self.wochenziel(tagesgrenze_min=570))

    def test_wochenziel_abgeschaltet_ohne_grenze(self):
        text = self.wochenziel(tagesgrenze_an=False)
        self.assertIn("„Bis 16:12 für dein Tagessoll“.. Die Pause ist eingerechnet.", text)
        self.assertNotIn("höchstens", text)

    def test_tag_blatt_haken_wie_in_kappzeit(self):
        """Der Haken heißt in „tag_blatt“ wie in „kappzeit“ nach der Tagesgrenze, mit dem Namen ab Werk als Beispiel."""
        self.assertIn("Der Haken „Über … Stunden freigegeben“ erscheint erst an der Tagesgrenze und heißt wie sie. Ab Werk heißt er „Über 10 Stunden freigegeben“.",
                      abschnitt(hilfe(HEUTE=self.HEUTE)["html"], "tag_blatt"))


class Abschluss0112(unittest.TestCase):
    """Befunde der Abschlussprüfung 01.12.2026: Jahr der ersten Resturlaub-Frist aus der Konstante, Python-Kern der Web-App im Datenschutz."""

    @classmethod
    def setUpClass(cls):
        """Rendert die volle Hilfe für Android einmal für alle Tests."""
        cls.voll = hilfe(plattform="android", PERSON="x", ADMIN=True)["html"]

    def test_frist_jahre_ueberall_aus_der_konstante(self):
        from kern import urlaub as ur
        satz = f"Resturlaub aus {ur.FRIST_AB_HERKUNFT} und späteren Jahren gilt nur bis zu einer Frist (erste Frist {ur.FRIST_AB_HERKUNFT + 1})"
        self.assertIn(satz, klartext(abschnitt(self.voll, "resturlaub")))
        for datei in ("README.md", "WEITERGABE.md"):
            pfad = os.path.join(REPO, datei)
            if not os.path.isfile(pfad):                       # Weitergabe-Kopie: WEITERGABE.md steht dort als README.md
                continue
            with self.subTest(datei), open(pfad, encoding="utf-8") as f:
                self.assertIn(satz, f.read())

    def test_datenschutz_nennt_den_python_kern(self):
        sys.path.insert(0, REPO)
        from werkzeuge.bauen import web_bauen
        text = klartext(abschnitt(self.voll, "datenschutz"))
        self.assertIn(f"Python-Kern (Web-App ohne Server) ist ein eigener Bau von Pyodide mit einer neueren Datenbank (SQLite {web_bauen.SQLITE}). "
                      "Er baut keine Verbindung auf und lädt nichts nach.", text)


class LizenzBlattKopf(unittest.TestCase):
    """Titel im Kopf des Lizenz-Blatts liegt auf ganzen Pixeln (Plan Abläufe, Punkt 21): 17 px mit Zeilenhöhe 1,2 sind 20,4 px, und Chrome rastert den
    klebenden Kopf dann je Lauf um 1 px anders. Die Höhe rundet das CSS, der Prüf-Zustand braucht keine Umgehung."""

    def lesen(self, *teile):
        """Liefert den Inhalt einer Datei relativ zum Stammordner des Projekts."""
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", *teile), encoding="utf-8") as f:
            return f.read()

    def test_zeilenhoehe_des_titels_ist_ganze_pixel(self):
        css = self.lesen("app", "web", "seiten", "hilfe.css")
        self.assertRegex(css, r"\.lizenz-oben h3\{[^}]*line-height:round\(up, ?1\.2em, ?1px\)")

    def test_pruef_zustand_ohne_umgehung(self):
        zustand = self.lesen("werkzeuge", "pruefen", "zustaende", "hilfe.mjs")
        self.assertNotIn("titel.style.height", zustand)
        self.assertIn('if (knopf.top % 1 || kopf.bottom % 1)', zustand)           # die Prüfung auf ganze Pixel bleibt


class SyncSaetze1612(unittest.TestCase):
    """Sätze aus der Prüfung des Synchronisierens (16.12.2026): N2 „Zu tun“ blendet seit dem Sync der Merker auf allen Geräten aus, N3 die Web-App vom eigenen Server
    synchronisiert nur mit dem Server (Bedingung vom_server: PLATTFORM browser mit NETZ)."""
    N2 = "Beides gilt auch auf deinen anderen Geräten, sobald sie synchronisieren"
    N3 = "Die Web-App vom eigenen Server synchronisiert nur mit dem Server. GitHub erreicht sie über den Server."

    def test_zutun_ausblenden_auf_allen_geraeten(self):
        for plattform in ("server", "browser", "desktop", "android"):
            with self.subTest(plattform):
                self.assertIn(self.N2, abschnitt(hilfe(plattform=plattform)["html"], "zutun"))

    def test_web_app_vom_server_nur_ueber_den_server(self):
        self.assertIn(self.N3, abschnitt(hilfe(plattform="browser", NETZ=True)["html"], "sync"))

    def test_github_abschnitt_passt_zu_n3(self):
        github = abschnitt(hilfe(plattform="browser", NETZ=True)["html"], "github")
        self.assertIn("synchronisiert nur mit diesem Server. GitHub erreicht sie über den Server.", github)
        self.assertNotIn("nicht über GitHub", github)

    def test_satz_vom_server_nur_dort(self):
        for plattform, netz in (("browser", False), ("server", True), ("server", False), ("desktop", False), ("android", False)):
            with self.subTest(plattform=plattform, netz=netz):
                sync = abschnitt(hilfe(plattform=plattform, NETZ=netz)["html"], "sync")
                self.assertTrue(sync, "Abschnitt sync fehlt")
                self.assertNotIn("GitHub erreicht sie über den Server", sync)


class KurzeSaetze1612(unittest.TestCase):
    """Abnahme 16.12.2026 (docker/exporte klein): „Wie sichere ich meine Daten?“ und „Export und Teilen“ ohne Strichpunkt-Ketten (höchstens vier Sätze,
    Gruppen.test_kurz; Aufzählungen als Liste); „Mein Gleitzeit-Stand … plötzlich anders“ sagt, ab wann das Gleitzeit-Konto ohne Startwerte zählt (woche.konto_beginn)."""

    PLATTFORMEN = ("server", "android", "desktop", "browser")

    def test_sicherung_und_export_ohne_strichpunkt(self):
        """In keiner Fassung, mit und ohne „Zu tun“, steht im Klartext ein Strichpunkt oder ein Komma vor dem Punkt (Rest aus den Zweigen)."""
        for plattform in self.PLATTFORMEN:
            for konfig in (None, {"module_aus": ["zutun"]}):
                html = hilfe(konfig=konfig, plattform=plattform)["html"]
                for s in ("sicherung", "export"):
                    t = abschnitt(html, s)
                    with self.subTest(plattform=plattform, konfig=konfig, abschnitt=s):
                        self.assertTrue(t)
                        self.assertNotIn(";", t)
                        self.assertNotIn(",.", t)

    def test_sicherung_saetze_je_fassung(self):
        """Kurze Sätze: Server Nachtsicherung um 03:10 (server.SICHERUNG_UHRZEIT) und Nachholen beim Start, sonst Tagessicherung beim ersten Start;
        sieben bleiben (db.sicherung); die Probe als Liste; vor dem Wiederherstellen sichert die App den alten Stand."""
        self.assertIn("Sobald Tage eingetragen sind, sichert der Server jede Nacht um 03:10 Uhr in seinen Datenordner. "
                      "Fällt eine Sicherung aus, holt er sie beim Start nach. Er behält die letzten sieben Sicherungen.",
                      abschnitt(hilfe(plattform="server")["html"], "sicherung"))
        self.assertIn("Sobald Tage eingetragen sind, sichert die App beim ersten Start eines Tages in den Datenordner. Bleibt sie über Mitternacht offen, sichert sie am neuen Tag. Sie behält die letzten sieben Sicherungen.",
                      abschnitt(hilfe(plattform="desktop")["html"], "sicherung"))
        self.assertIn("Sobald Tage eingetragen sind, sichert die Web-App beim ersten Start eines Tages in den Speicher des Browsers. Sie behält die letzten sieben Sicherungen.",
                      abschnitt(hilfe(plattform="browser")["html"], "sicherung"))
        for plattform in self.PLATTFORMEN:
            t = abschnitt(hilfe(plattform=plattform)["html"], "sicherung")
            with self.subTest(plattform=plattform):
                self.assertIn("Hier spielst du eine Sicherung wieder ein. Vorher sichert die App den alten Stand.", t)
                self.assertNotIn(", und scheitert", t)
        desktop = abschnitt(hilfe(plattform="desktop")["html"], "sicherung")
        self.assertIn("Die Seite nennt die letzte Probe.", desktop)
        self.assertIn("Scheitert eine Sicherung oder ihre Probe, zeigt die Seite das in Rot, und „Zu tun“ meldet es sofort.", desktop)

    def test_export_saetze(self):
        """Freie Tage, „Zählt nicht“ und die Spalten der Monats-CSV stehen als Liste in kurzen Sätzen."""
        t = abschnitt(hilfe()["html"], "export")
        for satz in ("Freie Tage und Abwesenheiten stehen in den Dateien nur, wenn es sie im Zeitraum gibt.",
                     "Ein älterer Eintrag, der nicht zählt, steht mit „Zählt nicht“ darin. In der CSV steht das in der Spalte „hinweis“.",
                     "Im Kalender steht so ein Eintrag gar nicht.",
                     "Die CSV des Monats hat feste Spalten. Kappzeit und Hinweis stehen hinten, leer, wenn nichts. So passen mehrere Monate untereinander.",
                     "Hat ein Tag stundenweise Dienstbefreiung, kommen dahinter zwei Spalten dazu."):
            self.assertIn(satz, t)

    def test_konto_beginn_ohne_startwerte(self):
        """Ohne Startwerte beginnt das Gleitzeit-Konto am ersten Eintrag; ein früher nachgetragener Tag verschiebt den Beginn (woche.konto_beginn)."""
        self.assertIn("Ohne Startwerte beginnt das Gleitzeit-Konto am Tag deines ersten Eintrags, Tage davor haben dort kein Soll. "
                      "Trägst du einen früheren Tag nach, beginnt das Konto ab diesem Tag.", abschnitt(hilfe()["html"], "stand_anders"))

    def test_anmeldedienst_readme_erststart(self):
        """Anmeldedienst-README nennt die Reihenfolge der Einrichtung wie start.js: zuerst die Frage nach einem anderen Gerät, danach „Wie arbeitest du?“."""
        with open(os.path.join(REPO, "anmeldedienst", "README.md"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn("beim ersten Start fragt die App zuerst, ob du sie schon auf einem anderen Gerät nutzt, und danach „Wie arbeitest du?“", text)
