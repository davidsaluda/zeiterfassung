# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Auftrag 14.12.2026 (Plan E1, T4): Die Seite start heißt sichtbar „Live-Stand“ statt „Übersicht“.

Interner Name start, Adresse #/start, API und Speicher-Schlüssel (uebersicht…) bleiben. Der Name steht einmal als Konstante NAME_START
(grundlage.js); BEREICHE bleibt als JSON lesbar und trägt denselben Text. Der Wächter sucht im Code ohne Kommentare
der Oberfläche und der Hüllen das Wort „Übersicht“ allein; „Jahresübersicht“ und „Homeoffice-Übersicht“ sind andere Seiten und zählen nicht.
Andere Übersichten (Download der Homeoffice-Übersicht, Suchwort der Hilfe) stehen mit Anzahl in ERLAUBT.
Bewusste Ausnahme von NAME_START: Fließtext mit Artikel oder Fallendung („der Live-Stand“, „auf dem Live-Stand“, „des Live-Stands“)
in Hilfe und Einstellungen schreibt den Namen als Text; ein späterer Namenswechsel findet ihn über die Suche nach dem dann alten Namen."""
import json
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import webtext  # noqa: E402

WURZEL = Path(__file__).resolve().parent.parent
NAME = "Live-Stand"
ALT = re.compile(r"(?<![\w-])Übersicht(?!\w)")          # das Wort allein, nicht in Jahresübersicht oder Homeoffice-Übersicht
SUCHE = ("app/web/**/*.js", "app/web/index.html", "mobil/android/app/src/main/java/**/*.java", "mobil/web/*.js", "mobil/web/*.html")
# Kommentare, die nicht zählen: ganze Zeile, am Zeilenende nach zwei Leerzeichen (Stil des Projekts), HTML
KOMMENTAR = re.compile(r"^[ \t]*//.*$|[ \t]{2,}//\s.*$|<!--[\s\S]*?-->", re.M)
# Übersichten, die nicht die Seite start meinen: Datei -> (Muster, Anzahl)
ERLAUBT = {
    "app/web/seiten/steuer.js": (r"`Übersicht \$\{jahr\} herunterladen`", 1),   # „Übersicht 2026 herunterladen“ (Homeoffice-Übersicht)
    "app/web/seiten/hilfe.js": (r'suchwort: "Übersicht"', 1),                    # unsichtbares Suchwort: die Hilfe-Suche findet die Seite unter dem alten Namen
}
# Dateien, deren Kommentare die Seite start ebenfalls Live-Stand nennen
KOMMENTARE_NEU = ("app/web/grundlage.js", "app/web/bausteine/bereiche.js", "app/web/anlauf.js", "app/web/bausteine/blatt.js",
                  "app/web/bausteine/rueckgaengig.js", "app/web/bausteine/tagblatt.js", "app/web/bausteine/gleitzeit_verlauf.js",
                  "app/web/seiten/woche.js", "app/web/seiten/start.css", "app/web/grundlage.css", "app/web/seiten/start.js",
                  "app/web/stempeluhr.js", "app/web/bausteine/quote_ampel.js", "app/web/seiten/monat.js")
BLOCK_VERWEISE = ("ENTWICKLER.md", "app/web/seiten/start.js", "tests/test_design_start_0912.py", "tests/test_uebersicht_anordnen.py")
HERKUNFT = ("vorher „Übersicht“", "„Übersicht anordnen“")   # alte Namen als Herkunftshinweis (NAME_START, Kacheln anpassen)


def treffer():
    """Codezeilen (ohne Kommentare) mit dem alten Namen je Datei: {Datei: [Zeile, …]}."""
    gefunden = {}
    for muster in SUCHE:
        for p in sorted(WURZEL.glob(muster)):
            name, text = p.relative_to(WURZEL).as_posix(), p.read_text(encoding="utf-8")
            zeilen = KOMMENTAR.sub("", text).splitlines()
            if alt := [z.strip() for z in zeilen if ALT.search(z)]:
                gefunden[name] = alt
    return gefunden


class KuerzelListe(unittest.TestCase):
    """Fund 25 (Entscheidung des Entwicklers 15.12.2026): Taste ? heißt „Liste der Kürzel“, nicht „Übersicht“ (neben dem alten Seitennamen missverständlich)."""

    def test_einstellungen_nennen_die_liste(self):
        """Karte Tastenkürzel: „Liste der Kürzel (?)“."""
        self.assertIn("Pause oder Weiter (P), Liste der Kürzel (?)", webtext.lesen("seiten/einstellungen_aussehen.js"))

    def test_kuerzel_blatt_nennt_die_liste(self):
        """Zeile „?“ im Blatt der Tastenkürzel: „Diese Liste“."""
        self.assertIn('["?", "Diese Liste", false]', webtext.lesen("stempeluhr.js"))


class NameLiveStand(unittest.TestCase):
    """Sichtbar heißt die Seite start überall „Live-Stand“."""

    @classmethod
    def setUpClass(cls):
        """Liest die Skripte der Oberfläche einmal."""
        cls.grundlage = webtext.lesen("grundlage.js")
        cls.bereiche = webtext.lesen("bausteine/bereiche.js")

    def test_eine_konstante(self):
        """NAME_START steht einmal in grundlage.js, NAMEN nutzt sie."""
        self.assertIn(f'const NAME_START = "{NAME}";', self.grundlage)
        self.assertRegex(self.grundlage, r"const NAMEN = \{start: NAME_START,")

    def test_bereiche_gleich_der_konstante(self):
        """BEREICHE bleibt JSON (Tests und Hilfe lesen es so) und nennt Bereich und Reiter start wie NAME_START."""
        bereiche = json.loads(re.search(r"const BEREICHE = (\[.*?\]\]\]);", self.bereiche, re.S).group(1))
        self.assertEqual(bereiche[0], ["start", NAME, [["start", NAME]]])

    def test_modul_gruppe_gleich_der_konstante(self):
        """MODUL_GRUPPEN bleibt JSON (Tests lesen es so); die erste Gruppe heißt wie NAME_START."""
        gruppen = json.loads(webtext.lesen("seiten/einstellungen_module.js").split("const MODUL_GRUPPEN = ")[1].split(";")[0])
        self.assertEqual(gruppen[0], [NAME, ["zutun"]])

    def test_zum_live_stand(self):
        """Fehlerseite: Knopf „Zum Live-Stand“ aus der Konstante."""
        self.assertIn('href="#/start">Zum ${NAME_START}</a>', self.grundlage)

    def test_kein_alter_name_sichtbar(self):
        """Keine Codezeile nennt die Seite start noch „Übersicht“; andere Übersichten nur mit Anzahl aus ERLAUBT."""
        befunde = []
        for datei, texte in treffer().items():
            muster, anzahl = ERLAUBT.get(datei, (None, 0))
            erlaubt = [t for t in texte if muster and re.search(muster, t)]
            befunde += [f"{datei}: {t[:80]}" for t in texte if t not in erlaubt]
            if len(erlaubt) != anzahl:
                befunde.append(f"{datei}: erlaubt {anzahl}, gefunden {len(erlaubt)}")
        for datei, (_m, anzahl) in ERLAUBT.items():
            if anzahl and datei not in treffer():
                befunde.append(f"{datei}: erlaubte Stelle fehlt")
        self.assertEqual(befunde, [])

    def test_hilfe_auf_dem_live_stand(self):
        """Die Hilfe sagt einheitlich „auf dem Live-Stand“ (die Seite), nie „im Live-Stand“."""
        self.assertNotIn("im Live-Stand", webtext.lesen("seiten/hilfe.js"))

    def test_hilfe_suche_findet_alten_namen(self):
        """Die Hilfe-Suche kennt keine Synonyme; das unsichtbare Suchwort am Abschnitt lässt „Übersicht“ (auch umschrieben) die Seite finden,
        ohne den alten Namen zu zeigen (ALTLAST in test_hilfe verbietet „(früher …)“)."""
        hilfe = webtext.lesen("seiten/hilfe.js")
        self.assertRegex(hilfe, r'uebersicht_karten: \{titel: "Was zeigt der Live-Stand\?", suchwort: "Übersicht",')
        self.assertIn('data-suchwort="${esc(suchwort)}"', hilfe)
        teile = [re.search(rf"const {n} = .*?;\n", hilfe, re.S).group(0) for n in ("HILFE_UMLAUTE", "HILFE_FALTUNGEN", "hilfeFalten", "hilfeSuchText")]
        rumpf = re.search(r"function hilfeTrifft\b.*?\n\}", hilfe, re.S).group(0)
        abschnitt = '{dataset: {suchwort: "Übersicht"}, querySelectorAll: () => [{textContent: "Was zeigt der Live-Stand?"}]}'
        prog = "\n".join([*teile, rumpf, f"const d = {abschnitt};",
                          "console.log(JSON.stringify(['Übersicht', 'uebersicht', 'ubersicht'].map(w => hilfeTrifft(hilfeSuchText(d), w))));"])
        lauf = subprocess.run(["node"], input=prog, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(lauf.returncode, 0, lauf.stderr.strip()[-300:])
        self.assertEqual(json.loads(lauf.stdout), [True, True, True])

    def test_wachter_trifft_andere_uebersichten_nicht(self):
        """Jahresübersicht und Homeoffice-Übersicht sind andere Seiten; das Wort allein trifft."""
        self.assertIsNone(ALT.search("Jahresübersicht"))
        self.assertIsNone(ALT.search("Homeoffice-Übersicht"))
        self.assertIsNotNone(ALT.search("Zur Übersicht"))

    def test_kommentare_nennen_live_stand(self):
        """Auch Kommentare nennen die Seite start Live-Stand; nur Herkunftshinweise nennen alte Namen."""
        for name in KOMMENTARE_NEU:
            muster = "|".join(HERKUNFT + ((ERLAUBT[name][0],) if name in ERLAUBT else ()))   # andere Übersichten wie im Code
            text = re.sub(muster, "", (WURZEL / name).read_text(encoding="utf-8"))
            with self.subTest(datei=name):
                self.assertEqual([z.strip()[:80] for z in text.splitlines() if ALT.search(z)], [])

    @unittest.skipUnless((WURZEL / "doku/design/referenz").is_dir(), "nur im Quellprojekt (die Weitergabe hat keine Referenzbilder)")
    def test_zustand_tab_name_hat_referenz_je_kombi(self):
        """Design-Zustand start/tab-name-einzeilig läuft nur in Kombis mit Referenzbild, sonst meldet der Lauf „Referenz fehlt“."""
        zeile = re.search(r'\["start/tab-name-einzeilig"[\s\S]*?kombi: /(.+?)/',
                          (WURZEL / "werkzeuge/pruefen/zustaende/start.mjs").read_text(encoding="utf-8"))
        kombi = re.compile(zeile.group(1))
        bilder = [p.name for p in (WURZEL / "doku/design/referenz").glob("*.jpg")]
        kombis = {n.split("--")[0] for n in bilder if kombi.search(n.split("--")[0])}
        self.assertTrue(kombis)
        for k in kombis:
            with self.subTest(kombi=k):
                self.assertIn(f"{k}--start-tab-name-einzeilig.jpg", bilder)

    def test_verweise_auf_den_layout_block(self):
        """Verweise auf den Token-Block in start.css nennen ihn wie dort: „Layout des Live-Stands“ (Zeilenumbruch im Kommentar erlaubt)."""
        alt = re.compile(r"Layout\s+(?://\s*)?der\s+(?://\s*)?Übersicht")
        for name in BLOCK_VERWEISE:
            with self.subTest(datei=name):
                self.assertIsNone(alt.search((WURZEL / name).read_text(encoding="utf-8")))

    @unittest.skipUnless((WURZEL / "WEITERGABE.md").is_file(), "nur im Quellprojekt (die Weitergabe trägt WEITERGABE.md als README)")
    def test_doku_nennt_live_stand_wie_die_app(self):
        """README, WEITERGABE und ENTWICKLER sagen es wie Hilfe und Code: „auf dem Live-Stand“, Live-Stand, Tag und Einstellungen bleiben immer."""
        immer = "Nur „Live-Stand“, „Tag“ und „Einstellungen“ bleiben immer."
        readme, weitergabe = ((WURZEL / n).read_text(encoding="utf-8") for n in ("README.md", "WEITERGABE.md"))
        self.assertIn(immer, readme)
        self.assertIn(immer, weitergabe)
        self.assertIn("Die Konten stehen auf dem Live-Stand und unter Einstellungen › Person", readme)
        self.assertIn("Fließtext in Hilfe und Einstellungen („der Live-Stand“, „auf dem Live-Stand“) schreibt den Namen als Text",
                      (WURZEL / "ENTWICKLER.md").read_text(encoding="utf-8"))

    def test_tab_bricht_nicht_um(self):
        """Der Bindestrich im Tab bricht nicht um (Name in Tab- und Seitenleiste ohne Umbruch)."""
        self.assertRegex(webtext.lesen("style.css"), r"\.nav-lang\{[^}]*white-space:nowrap")


if __name__ == "__main__":
    unittest.main()
