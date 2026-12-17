# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Nacharbeit T12 (Prüfrunde 1): Hilfe, README und WEITERGABE sagen genau, was Einrichtung, „Zu tun“, Menü, Seite Monat und Suche tun;
die Leermeldung der Suche nennt keinen Zeitraum, wenn Von oder Bis leer ist."""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import webtext  # noqa: E402

STAMM = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")


def doku(name: str) -> str:
    """Liest eine Doku-Datei aus dem Stammordner; in der Weitergabe-Kopie (ohne WEITERGABE.md, eigene README) übersprungen."""
    if not os.path.isfile(os.path.join(STAMM, "WEITERGABE.md")):
        raise unittest.SkipTest("nur im Quellprojekt")
    with open(os.path.join(STAMM, name), encoding="utf-8") as f:
        return f.read()


def hilfe_text(schluessel: str) -> str:
    """Text eines Hilfe-Abschnitts aus HILFE_TEXTE (Zeile mit „<schluessel>: {titel:“)."""
    treffer = re.search(rf"^  {schluessel}: \{{titel:.*$", webtext.lesen("seiten/hilfe.js"), re.M)
    assert treffer, schluessel
    return treffer.group(0)


class HilfeUndDoku(unittest.TestCase):
    """Wortlaute nach den Befunden der Prüfrunde 1."""

    def test_anfang_startwerte_ueber_den_knopf(self):
        """Nicht „Seit Jahresbeginn“ springt zu den Startwerten, sondern der Knopf „Fertig, dann zu den Startwerten“."""
        text = hilfe_text("anfang")
        self.assertNotIn("„Seit Jahresbeginn“ springt", text)
        self.assertIn("Wählst du „Ab heute“, trägst du die Zeit davor als Startwerte ein. „Fertig, dann zu den Startwerten“ speichert und öffnet sie", text)
        self.assertIn("Bei „Seit Jahresbeginn“ trägst du die Tage seit dem 01.01. selbst nach", text)
        self.assertIn(">Fertig, dann zu den Startwerten</button>", webtext.lesen("seiten/start.js"))   # passt zu beiden Wahlen (Prüfrunde 2)

    def test_readme_einrichtung(self):
        """README nennt den Knopf als Weg zu den Startwerten."""
        readme = doku("README.md")
        self.assertNotIn("„Seit Jahresbeginn“ springt", readme)
        self.assertIn("„Fertig, dann zu den Startwerten“ speichert und springt zu Einstellungen › Person, Kachel Startwerte", readme)

    def test_zutun_monatsnachweis_je_monat_abhaken(self):
        """„Nicht mehr zeigen“ hakt beim Monatsnachweis nur den einen Monat ab; Hilfe, README und WEITERGABE sagen das."""
        self.assertIn("Beim Monatsnachweis hakt es nur den einen Monat ab", hilfe_text("zutun"))
        for name in ("README.md", "WEITERGABE.md"):
            with self.subTest(name):
                self.assertIn("der Monatsnachweis lässt sich je Monat abhaken, der Startwerte-Hinweis abschalten", doku(name))
        self.assertNotIn("beide über „Nicht mehr zeigen“ abschaltbar", doku("README.md"))

    def test_zutun_startwerte_nur_nach_ab_heute(self):
        """Der Startwerte-Hinweis kommt nur nach „Ab heute“; der Satz liest sich auch ohne Modul Monatsnachweis."""
        text = hilfe_text("zutun")
        self.assertIn("Je Eintrag führt ein Knopf zum Ziel.", text)
        self.assertIn("<li>Hast du bei der Einrichtung „Ab heute“ gewählt, erinnert sie dich im selben Jahr einmal an die Startwerte.</li>", text)
        self.assertNotIn("im Einrichtungsjahr einmal zu den Startwerten", text)

    def test_monat_knopf_unter_der_monatsuebersicht(self):
        """Der Knopf steht unter der Monatsübersicht (seit D5 in der Karte „Im Monat“ unter dem Monats-PDF im Kartenkopf), nicht im Kopf."""
        self.assertIn("Auf der Seite Monat öffnet ihn der Knopf „Monatsnachweis“ in der Kachel „Im Monat“ für den gezeigten Monat.",
                      hilfe_text("monatsnachweis"))   # Wortstellung (Prüfrunde 3); seit 16.12.2026 folgt der Vormonat über das Menü
        readme = doku("README.md")
        self.assertRegex(readme, r"im Kopf der Kachel „Im Monat“ \([^)]*\), darunter der Knopf „Monatsnachweis“")
        self.assertNotIn("Knopf „Monatsnachweis“ im Kopf", readme)

    def test_aufbau_oft_soweit_eingeschaltet(self):
        """„Oft“ zeigt nur eingeschaltete Wege; der Sicherungs-Hinweis nur in Web-App und am Handy."""
        for satz in ("über das Menü oben. Es zeigt zuerst „Oft“, danach „Mehr“.", "„Oft“ enthält Monatsnachweis, Sicherung und Synchronisieren, soweit eingeschaltet.",
                     "In der Web-App und in der Android-App steht bei Sicherung, wann du zuletzt gesichert hast.",
                     "Im Menü stehen auch Hell/Dunkel, „Zum heutigen Tag“ und die Hilfe zur gezeigten Seite.",
                     "Oben rechts stehen Suche, Synchronisieren, Hell/Dunkel und Heute.", "Die Bereiche stehen in der Seitenleiste.",
                     "Die Hilfe steht dort einmal, abgesetzt mit Daten und Einstellungen. Sie öffnet den Abschnitt zur gezeigten Seite."):
            self.assertIn(satz, hilfe_text("aufbau"))

    def test_suche_tage_bezug_auf_die_suche(self):
        """„sie“ zeigt nicht auf die Schnellwahl: Die Suche startet von selbst (Prüfrunde 2)."""
        self.assertIn("„Dieses Jahr“, „Letzte 12 Monate“ (ab Werk) oder „Alle Jahre“.</li><li>Die Suche startet nach kurzer Tipp-Pause "
                      "von selbst.</li><li>Findet sie nichts, nennt die Meldung den Zeitraum mit dem Knopf „In allen Jahren suchen“.", hilfe_text("suche_tage"))

    def test_zutun_monatsnachweis_nur_mit_eintraegen_im_vormonat(self):
        """Wie zutun.py: Monatsnachweis nur, wenn der Vormonat Einträge hat; Hilfe, README und WEITERGABE nennen das (Prüfrunde 2)."""
        self.assertIn("Ab dem ersten Arbeitstag erinnert sie an den Monatsnachweis für den Vormonat.</li><li>Das gilt, wenn der Vormonat Einträge hat "
                      "und Name oder Arbeitgeber in den Einstellungen stehen.",
                      hilfe_text("zutun"))
        for name in ("README.md", "WEITERGABE.md"):
            with self.subTest(name):
                self.assertIn("Einträgen im Vormonat", doku(name))

    def test_suche_start_nennt_suchen_nach_von_bis(self):
        """Von und Bis starten keine Suche; der Starttext sagt das in einfachem Deutsch (Prüfrunde 3)."""
        self.assertIn('const SUCHE_START = "Suchtext eingeben oder Filter wählen, die Suche startet von selbst. '
                      'Hast du Von oder Bis selbst geändert, tippe „Suchen“.";',
                      webtext.lesen("seiten/suche.js"))


def leer_text(wahl: dict) -> list:
    """Ruft sucheLeerText aus suche.js in Node auf (esc und de als einfache Stellvertreter)."""
    js = webtext.lesen("seiten/suche.js")
    konst = [z for z in js.splitlines() if re.match(r"const (SUCHE_LEER|SUCHE_LEER_ZEITRAUM|SUCHE_ZEITRAUM_VORGABE) =", z)]
    funk = re.search(r"function sucheLeerText\(.*?\n}\n", js, re.S).group(0)
    prog = "\n".join(["const esc = s => String(s), de = s => s.split('-').reverse().join('.');", *konst, funk,
                      f"console.log(JSON.stringify(sucheLeerText({json.dumps(wahl)})));"])
    lauf = subprocess.run(["node", "-e", prog], capture_output=True, text=True, encoding="utf-8")
    if lauf.returncode:
        raise AssertionError(lauf.stderr)
    return json.loads(lauf.stdout)


def startwerte_hinweis(module: list) -> str:
    """Ruft einrichtungSeitHtml aus start.js in Node auf; modulAn kennt nur die übergebenen Module, die übrigen Bausteine sind Stellvertreter."""
    js = webtext.lesen("seiten/start.js")
    konst = [z for z in js.splitlines() if re.match(r"const (EI_SEIT|EI_ZU_STARTWERTEN|EI_STARTWERTE_TEILE) =", z)]
    funk = [re.search(rf"function {n}\(.*?\n}}\n", js, re.S).group(0) for n in ("einrichtungStartwerteTeile", "einrichtungSeitHtml")]
    prog = "\n".join([f"const an = {json.dumps(module)}, modulAn = m => an.includes(m), esc = s => String(s), kl = () => '', "
                      "weg = () => 'Einstellungen › Person';", *konst, *funk, "console.log(einrichtungSeitHtml('heute'));"])
    lauf = subprocess.run(["node", "-e", prog], capture_output=True, text=True, encoding="utf-8")
    if lauf.returncode:
        raise AssertionError(lauf.stderr)
    return lauf.stdout


@MIT_NODE
class EinrichtungStartwerteHinweis(unittest.TestCase):
    """Schritt 6 nennt nur, was die Startwerte bei eingeschalteten Modulen erfassen (Prüfrunde 3)."""

    def test_alle_module(self):
        """Mit Urlaub und Krank: Zeiten, Urlaub, Kranktage."""
        self.assertIn("Ab heute: Deinen Stand dieses Jahres bis gestern (Zeiten, Urlaub, Kranktage) trägst du als Startwerte ein "
                      "(Einstellungen › Person). Seit Jahresbeginn: Du trägst die Tage seit dem 01.01. selbst nach.", startwerte_hinweis(["urlaub", "krank"]))

    def test_ohne_krank_und_urlaub(self):
        """Abgeschaltete Module fehlen in der Aufzählung."""
        self.assertIn("bis gestern (Zeiten) trägst du", startwerte_hinweis([]))
        self.assertIn("bis gestern (Zeiten, Urlaub) trägst du", startwerte_hinweis(["urlaub"]))

    def test_alter_wortlaut_weg(self):
        """Der grammatisch falsche Satz ist weg."""
        self.assertNotIn("krank warst", webtext.lesen("seiten/start.js"))


@MIT_NODE
class SucheLeermeldung(unittest.TestCase):
    """Leermeldung mit Zeitraum nur, wenn Von und Bis gesetzt sind; der Knopf „In allen Jahren suchen“ bleibt."""

    def test_mit_von_und_bis_nennt_zeitraum(self):
        """Gesetzter Zeitraum über den Jahreswechsel steht in der Meldung."""
        text, knopf = leer_text({"zeitraum": "", "von": "2031-12-01", "bis": "2032-01-31"})
        self.assertIn("01.12.2031–31.01.2032", text)
        self.assertTrue(knopf)

    def test_leeres_von_ohne_zeitraum_mit_knopf(self):
        """Leeres Von: allgemeine Leermeldung, Knopf bleibt."""
        text, knopf = leer_text({"zeitraum": "", "von": "", "bis": "2032-02-29"})
        self.assertNotIn("Keine Tage im Zeitraum", text)
        self.assertNotIn("..", text)
        self.assertTrue(knopf)

    def test_leeres_bis_ohne_zeitraum(self):
        """Leeres Bis: allgemeine Leermeldung."""
        text, _ = leer_text({"zeitraum": "zwoelf", "von": "2032-02-29", "bis": ""})
        self.assertNotIn("Keine Tage im Zeitraum", text)

    def test_alle_jahre_ohne_knopf(self):
        """„Alle Jahre“: allgemeine Leermeldung ohne Knopf."""
        self.assertFalse(leer_text({"zeitraum": "alle", "von": "1970-01-01", "bis": "2200-12-31"})[1:2] == [True])


if __name__ == "__main__":
    unittest.main()
