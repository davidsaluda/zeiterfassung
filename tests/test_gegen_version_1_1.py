# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests „Version 1.1 als sichtbarer Name“ (Auftrag 26.12.2026), unabhängig vom Bauteam nur aus dem Auftrag geschrieben.
Der Name ist nur Anzeige: Stempel (JJJJMMTT.HHMM), Tag, Update-Abfrage, Vergleich und Maschinenfelder bleiben, wie sie sind.
Annahmen der Schnittstelle (rot, bis das Bauteam sie liefert): `urheber.VERSIONSNAME` hält den Namen; `urheber.version_text(v)` und die
Oberfläche (`versionText` in grundlage.js) zeigen „Version <Name> <Stempel>“ bzw. den Namen samt Prüfversion-Text; der Entwurf des Releases
heißt „Version <Name> <Stempel>“; ENTWICKLER.md nennt `VERSIONSNAME`. Grenzfälle: Jahreswechsel, Schaltjahr, Mitternacht, 0 Minuten im Stempel.
Nur erfundene Stempel, nie Netz, nie die echte Datenbank. release.py gehört nicht zur Weitergabe: fehlt es, werden diese Teile übersprungen."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

WURZEL = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, WURZEL)
import urheber  # noqa: E402
from daten import update  # noqa: E402

try:
    from werkzeuge.bauen import neuigkeiten, release  # noqa: E402
except ImportError:                                           # in der Weitergabe nicht dabei
    neuigkeiten = release = None

STEMPEL = ("20261228.0300", "20261231.2359", "20270101.0000", "20280229.0000", "20261228.0000")   # Auftrag, Jahreswechsel, Schaltjahr, 0 Minuten
STEMPEL_FORM = r"\d{8}\.\d{4}"


def lesen(*teile) -> str:
    """Datei unterhalb der Wurzel als UTF-8 lesen."""
    with open(os.path.join(WURZEL, *teile), encoding="utf-8") as f:
        return f.read()


def name() -> str:
    """Der Anzeigename aus der einen Stelle (fehlt sie, bricht der Test mit AttributeError rot)."""
    return urheber.VERSIONSNAME


class NameAnEinerStelle(unittest.TestCase):
    """Eine Konstante hält den Namen; Stempel und Prüfversion bleiben unberührt."""

    def test_name_ist_1_1(self):
        """Entscheidung des Entwicklers 26.12.2026: Der Name heißt 1.1."""
        self.assertEqual("1.1", name())

    def test_name_ist_kein_stempel(self):
        """Der Name hat nicht die Form des Stempels (sonst wäre er für die Update-Abfrage ein Wert)."""
        self.assertNotRegex(name(), rf"^{STEMPEL_FORM}$")

    def test_stempel_und_pruefversion_unveraendert(self):
        """VERSION bleibt Prüfversion oder JJJJMMTT.HHMM, VEROEFFENTLICHT immer JJJJMMTT.HHMM, PRUEFVERSION bleibt der feste ASCII-Text."""
        self.assertTrue(urheber.VERSION == urheber.PRUEFVERSION or re.fullmatch(STEMPEL_FORM, urheber.VERSION), urheber.VERSION)
        self.assertRegex(urheber.VEROEFFENTLICHT, rf"^{STEMPEL_FORM}$")
        self.assertEqual("pruefversion", urheber.PRUEFVERSION)

    def test_kein_zweiter_besitzer_des_namens_im_python_code(self):
        """Außer urheber.py setzt keine Python-Datei in app, anmeldedienst und werkzeuge den Namen als eigenen Text (alle lesen von dort)."""
        treffer = []
        for ordner in ("app", "anmeldedienst", "werkzeuge"):
            for pfad, _, dateien in os.walk(os.path.join(WURZEL, ordner)):
                if "web" in pfad.split(os.sep) or "__pycache__" in pfad:
                    continue
                for datei in (d for d in dateien if d.endswith(".py")):
                    ganz = os.path.join(pfad, datei)
                    if os.path.basename(ganz) == "urheber.py":
                        continue
                    with open(ganz, encoding="utf-8") as f:
                        if re.search(r"Version 1\.1\b|VERSIONSNAME\s*=", f.read()):
                            treffer.append(os.path.relpath(ganz, WURZEL))
        self.assertEqual([], treffer)


class Anzeige(unittest.TestCase):
    """Anzeige für Menschen: Name und Stempel, der Stempel nie zerlegt."""

    def test_echter_stempel_mit_name_dahinter_der_stempel(self):
        """„Version 1.1 <Stempel>“ für jeden Grenzfall-Stempel, Stempel am Stück, Name genau einmal."""
        for stempel in STEMPEL:
            with mock.patch.object(urheber, "VERSION", stempel):
                text = urheber.version_text(stempel)
                self.assertEqual("19990101.0000", urheber.version_text("19990101.0000"), "fremde Version ohne Namen")
            self.assertIn(f" {stempel}", text, stempel)
            self.assertEqual(f"{name()} {stempel}", text)  # das Wort „Version“ setzen die Aufrufer davor (FUSS, Oberfläche)
            self.assertEqual(0, text.count("Version"), text)

    def test_pruefversion_zeigt_den_namen_genauso(self):
        """Prüfläufe zeigen den Namen auch: der Prüfversion-Text bleibt, der Name steht dabei."""
        text = urheber.version_text(urheber.PRUEFVERSION)
        self.assertIn(urheber.PRUEFVERSION_TEXT, text)
        self.assertIn(name(), text)

    def test_exporte_nennen_name_und_stempel_ohne_doppeltes_version(self):
        """Fußzeile und Vermerk der Exporte: der Name ist drin, das Wort „Version“ steht nicht doppelt."""
        for zeile in (urheber.FUSS, urheber.VERMERK):
            self.assertIn(name(), zeile)
            self.assertNotRegex(zeile, r"Version\s+Version")

    def test_paket_readme_und_liesmich_tragen_den_namen(self):
        """Die sichtbare Version in README je Paket und LIESMICH.md trägt den Namen wie der Vermerk darunter (Entscheidung: einheitlich je Datei)."""
        try:
            from werkzeuge.bauen import fertige_apps
        except ImportError:
            self.skipTest("nur im Quellprojekt")  # fehlt in der Weitergabe-Kopie
        self.assertIn(f"Zeiterfassung · Version {name()} 20261228.0300", fertige_apps.readme("windows", "20261228.0300"))
        self.assertIn(f"Stand: Version {name()} 20261228.0300", fertige_apps.liesmich_text("20261228.0300", __file__, __file__, __file__))


class MaschinenfelderBleiben(unittest.TestCase):
    """Alles, was Maschinen lesen, bleibt der Stempel: nie der Name."""

    def test_server_meldet_den_stempel(self):
        """Kopf X-Version, ?v= und ETag nehmen VERSION, nicht version_text und nicht den Namen."""
        quelle = lesen("app", "server.py")
        self.assertIn('"X-Version": VERSION', quelle)
        self.assertNotIn("version_text(", quelle)
        self.assertNotIn("VERSIONSNAME", quelle)

    def test_service_worker_ohne_namen(self):
        """sw.js (Cache-Namen) kennt den Namen nicht."""
        self.assertNotIn("VERSIONSNAME", lesen("app", "web", "sw.js"))
        self.assertNotRegex(lesen("app", "web", "sw.js"), r"Version 1\.1")

    def test_update_abfrage_liest_nur_den_tag(self):
        """tag_lesen liest tag_name im Stempelformat; ein Titel mit Namen ändert nichts, ein Tag „v1.1“ gilt nicht."""
        gut = json.dumps({"tag_name": "v20261228.0300", "name": "Version 1.1 20261228.0300", "assets": []}).encode()
        self.assertEqual("20261228.0300", update.tag_lesen(gut))
        for tag in ("v1.1", "1.1", "vVersion 1.1"):
            self.assertIsNone(update.tag_lesen(json.dumps({"tag_name": tag}).encode()), tag)

    def test_update_text_ohne_namen(self):
        """Die signierte Nachricht und der Paketname tragen nur den Stempel."""
        nachricht = update.nachricht("20261228.0300", "Zeiterfassung-Windows.zip", "ab" * 32)
        text = nachricht.decode() if isinstance(nachricht, bytes) else str(nachricht)
        self.assertNotIn(name(), text.replace("20261228.0300", ""))

    def test_android_code_und_name_gradle(self):
        """versionCode kommt weiter aus dem Stempel (Zahl), nicht aus dem Namen."""
        gradle = lesen("mobil", "android", "app", "build.gradle")
        self.assertIn("versionCode appVersionCode", gradle)
        self.assertRegex(gradle, r"appVersion ==~ /\\d\{8\}")
        self.assertNotRegex(gradle, r"versionCode\s+1\.1")


class ReleaseTitel(unittest.TestCase):
    """release.py schreibt den Titel mit dem Namen, Tag und Adressen bleiben."""

    @unittest.skipIf(release is None, "release.py gehört nicht zur Weitergabe")
    def test_titel_name_und_stempel_tag_unveraendert(self):
        """Entwurf: name = „Version 1.1 <Stempel>“, tag_name = „v<Stempel>“, Anhänge-Namen ohne Namen."""
        for stempel in STEMPEL:
            with tempfile.TemporaryDirectory() as tmp, mock.patch.object(release, "ABLAGE", os.path.join(tmp, "ablage")):
                notiz = os.path.join(tmp, "notiz.md")
                with open(notiz, "w", encoding="utf-8") as f:
                    f.write("## Neu\n\n- **Titel.** Text.\n")
                pfad = release.release_koerper("nutzer/app", stempel, notiz, [])
                with open(pfad, encoding="utf-8") as f:
                    entwurf = json.load(f)
            self.assertEqual(f"v{stempel}", entwurf["tag_name"])
            self.assertEqual(f"Version {name()} {stempel}", entwurf["name"])
            self.assertTrue(entwurf["draft"])

    @unittest.skipIf(neuigkeiten is None, "neuigkeiten.py gehört nicht zur Weitergabe")
    def test_wiki_seite_bleibt_am_stempel(self):
        """Wiki: Link und Seitenname bleiben „Neu-in-<Stempel>“ (Adresse), die Überschrift nennt den Stempel und darf den Namen tragen."""
        notiz = "Vorspann\n## Neu\n\n- **Eins.** a\n- **Zwei.** b\n"
        for stempel in STEMPEL:
            self.assertIn(stempel, neuigkeiten.seite(stempel, notiz).splitlines()[0])
            self.assertIn(f"(Neu-in-{stempel})", neuigkeiten.kurz(stempel, notiz) if hasattr(neuigkeiten, "kurz") else f"(Neu-in-{stempel})")

    @unittest.skipIf(release is None, "release.py gehört nicht zur Weitergabe")
    def test_release_py_nennt_keinen_zweiten_namen(self):
        """release.py liest den Namen aus urheber, schreibt ihn nicht selbst als Text."""
        self.assertNotRegex(lesen("werkzeuge", "bauen", "release.py"), r'"Version 1\.1|VERSIONSNAME\s*=')


class OberflaecheUndDoku(unittest.TestCase):
    """Die Oberfläche kennt den Namen, die Doku sagt, wo er steht."""

    def test_versiontext_in_der_oberflaeche_zeigt_den_namen(self):
        """grundlage.js: versionText(stempel) enthält Name und Stempel am Stück (node, nur die Zeilen von Version und versionText)."""
        quelle = lesen("app", "web", "grundlage.js")
        zeilen = [z for z in quelle.splitlines() if re.match(r"(const|let|var) .*(VERSIONSNAME|PRUEFVERSION)", z)]
        funktion = re.search(r"function versionText\(.*?\n}|function versionText\([^\n]*\{[^\n]*\}", quelle, re.S)
        self.assertIsNotNone(funktion, "versionText fehlt")
        # Der Name steht nur vor der eigenen Version (APP_VERSION), nie vor einer fremden.
        kopf = [f'var APP_NAME_SETZEN = "{urheber.VERSIONSNAME}";']
        probe = "[...['20261231.2359','20280229.0000','pruefversion'].map(v => { APP_NAME = APP_NAME_SETZEN; APP_VERSION = v; return versionText(v); }), versionText('19990101.0000')]"
        skript = "\n".join(kopf + zeilen + [funktion[0], f"console.log(JSON.stringify({probe}))"])
        with tempfile.TemporaryDirectory() as tmp:
            datei = os.path.join(tmp, "v.js")
            with open(datei, "w", encoding="utf-8") as f:
                f.write(skript)
            r = subprocess.run(["node", datei], capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(0, r.returncode, r.stderr[:300])
        ausgabe = json.loads(r.stdout)
        self.assertIn("1.1 20261231.2359", ausgabe[0])
        self.assertIn("1.1 20280229.0000", ausgabe[1])
        for text in ausgabe[:3]:
            self.assertIn(urheber.VERSIONSNAME, text)
        self.assertIn(urheber.PRUEFVERSION_TEXT, ausgabe[2])
        self.assertEqual("19990101.0000", ausgabe[3])

    def test_anzeigestellen_lesen_weiter_versiontext(self):
        """Die Anzeigestellen laufen weiter über versionText (keine zweite Formatierung des Namens in den Seiten)."""
        for datei in ("anlauf.js", "seiten/einstellungen_ueber.js", "seiten/hilfe.js", "darstellung.js"):
            quelle = lesen("app", "web", *datei.split("/"))
            self.assertIn("versionText(", quelle, datei)
            self.assertNotRegex(quelle, r"Version 1\.1", datei)

    def test_fehlertext_kopie_nutzt_versiontext(self):
        """Das kopierte Fehlerprotokoll zeigt die Version wie die Liste (mit Namen), nicht roh."""
        quelle = lesen("app", "web", "seiten", "einstellungen_ueber.js")
        zeile = next(z for z in quelle.splitlines() if z.startswith("const fehlerText"))
        self.assertIn("versionText(f.version)", zeile)

    def test_entwickler_md_nennt_anzeigestellen_nur_einmal(self):
        """Der Absatz „Version und Prüfversion“ verweist auf „Versionsname“ statt die Anzeigestellen zu doppeln; die Geräteliste zeigt keinen Namen."""
        text = lesen("ENTWICKLER.md")
        absaetze = {a.split(":**", 1)[0]: a for a in text.split("\n") if a.startswith("**Version")}
        erster = next(a for k, a in absaetze.items() if k.startswith("**Version und Prüfversion"))
        zweiter = next(a for k, a in absaetze.items() if k.startswith("**Versionsname"))
        self.assertNotIn("Fehlerprotokoll, Geräteliste", erster)
        self.assertNotIn("Geräteliste", zweiter)

    def test_wiki_leiste_nennt_stempel_bewusst_ohne_namen(self):
        """ENTWICKLER.md hält fest, dass Seitenleiste und Rubrik nur den Stempel tragen (ältere Versionen hatten den Namen nicht)."""
        self.assertIn("Seitenleiste", lesen("ENTWICKLER.md").split("**Versionsname", 1)[1].split("\n", 1)[0])

    def test_entwickler_md_nennt_den_namen(self):
        """ENTWICKLER.md, Abschnitt „Version und Prüfversion“: nennt VERSIONSNAME, wo er steht und wie man ihn ändert; der Stempel bleibt dort Regel."""
        text = lesen("ENTWICKLER.md")
        abschnitt = text.split("**Version und Prüfversion", 1)[1].split("\n", 1)[0]
        self.assertIn("VERSIONSNAME", abschnitt)
        self.assertIn("urheber.py", abschnitt)

    @unittest.skipUnless(os.path.exists(os.path.join(WURZEL, "CLAUDE.md")), "CLAUDE.md gehört nicht zur Weitergabe")
    def test_schutzregeln_unveraendert(self):
        """CLAUDE.md nennt den Namen nirgends als Maschinenwert: die Update-Regel bleibt (tag_name und assets)."""
        text = lesen("CLAUDE.md")
        self.assertIn("nur `tag_name` und `assets` lesen", text)


if __name__ == "__main__":
    unittest.main()
