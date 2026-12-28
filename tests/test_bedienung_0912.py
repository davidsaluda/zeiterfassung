# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Kleine Bedienpunkte aus der Usability-Prüfung 09.12.2026 (Quelltext der Oberfläche, ohne Browser):
U12 Namen der beiden Papierkörbe und Link im Rückgängig-Hinweis, U14 Tastenkürzel im title/aria-keyshortcuts und in der Fußzeile,
U23 jede Rückfrage (frage()) trägt auf dem Knopf Verb und Gegenstand, nie „Ja“ oder „OK“."""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))                # tests/webtext.py
import webtext  # noqa: E402
from webtext import block, lesen  # noqa: E402

NIE_ALLEIN = {"ja", "ok", "okay", "weiter", "beenden", "löschen", "entfernen", "endgültig löschen", "trotzdem koppeln"}   # Knopf ohne Gegenstand
OHNE_GEGENSTAND = {"Abmelden"}   # sich abmelden: der Gegenstand ist die Person selbst


class Papierkorb(unittest.TestCase):
    """U12: „Gelöschte Tage (Papierkorb)“ unter Sicherung, „Gelöschte Personen“ unter Geräte und Anmeldung; Link nach dem Leeren."""

    def test_namen(self):
        self.assertIn('id="papierkorb-karte">Gelöschte Tage (Papierkorb)</h3>', lesen("seiten/sicherung.js"))   # seit U4 Abschnitt der Karte „Prüfen“
        self.assertIn('<h3 class="unter">Gelöschte Personen</h3>', lesen("seiten/einstellungen_geraete.js"))
        self.assertIn('const PERSONEN_KORB_LEER = "Keine gelöschten Personen."', lesen("seiten/einstellungen_geraete.js"))

    def test_link_im_rueckgaengig_hinweis(self):
        js = lesen("bausteine/rueckgaengig.js")
        self.assertIn('const RUECK_KORB = "Papierkorb öffnen"', js)
        zeigen = block(js, "function rueckgaengigZeigen(")
        self.assertIn('navWeg("sicherung")', zeigen)                          # nur mit Seite Sicherung
        self.assertIn("rueckKorbLink()", zeigen)
        self.assertIn('a.href = "#/sicherung"', block(js, "function rueckKorbLink("))

    def test_nur_beim_leeren_und_loeschen(self):
        tb = lesen("bausteine/tagblatt.js")
        self.assertIn('"Tag geleert.", $("#e-leer"), true)', tb)
        self.assertIn('senden(null, "Eintrag gelöscht.", true)', tb)
        self.assertIn('"Gespeichert.", knopf = $("#e-ok"), korb = false', tb)


class Tastenkuerzel(unittest.TestCase):
    """U14: Kürzel stehen nur in title und aria-keyshortcuts (der Name für Screenreader bleibt kurz) und passen zur Übersicht (KUERZEL_LISTE)."""

    def liste(self) -> dict:
        """Taste -> Wirkung aus KUERZEL_LISTE (stempeluhr.js)."""
        quelle = block(lesen("stempeluhr.js"), "const KUERZEL_LISTE =")
        return {t: w for t, w in re.findall(r'\["([^"]+)", "([^"]+)", (?:true|false)\]', quelle)}

    def test_knoepfe_tragen_ihr_kuerzel(self):
        liste = self.liste()
        self.assertIn(f'title="{liste["N"]} (N)" aria-keyshortcuts="N"', lesen("seiten/start.js"))
        grund = lesen("grundlage.js")
        self.assertIn(f'title="{liste["T"]} (${{a.kuerzel}})" aria-keyshortcuts="${{a.kuerzel}}"', grund)

    def test_heute_kuerzel_nur_wo_t_wirkt(self):
        """T wirkt auf Tag, Woche, Monat (zeitTaste) und im Spielraum (anlauf.js), nicht im Monatsnachweis."""
        grund = lesen("grundlage.js")
        for kopf in ("const KOPF_ZEIT =", "const KOPF_SPIELRAUM ="):
            self.assertIn('kuerzel: "T"', grund.split(kopf)[1].splitlines()[0])
        self.assertNotIn("kuerzel", block(lesen("seiten/monatsnachweis.js"), "const nachweisKopfAktionen ="))

    def test_hilfe_nennt_nur_knoepfe_mit_kuerzel(self):
        """Nur „Heute“ und „Heute eintragen“ tragen ein Kürzel im Hinweistext; die Hilfe sagt genau das."""
        self.assertIn("bei „Heute“ und „Heute eintragen“ steht das Kürzel im Hinweis am Knopf", lesen("seiten/hilfe.js"))

    def test_name_bleibt_kurz(self):
        self.assertIn('aria-keyshortcuts="N">Heute eintragen</button>', lesen("seiten/start.js"))
        self.assertIn('aria-keyshortcuts="${a.kuerzel}"` : ""}>Heute</button>', lesen("grundlage.js"))

    def test_link_in_der_fusszeile_nur_am_rechner(self):
        index = lesen("index.html")
        self.assertIn('<span class="fuss-kuerzel keindruck"><span class="fuss-strich"> · </span><button type="button" class="link" data-klick="kuerzelUebersicht">'
                      'Tastenkürzel</button></span>', index)
        self.assertIn("kuerzelUebersicht", lesen("anlauf.js").split("const AKTIONEN = {")[1].split("};")[0])
        self.assertIn("body[data-design=handy] .fuss-kuerzel{display:none}", lesen("grundlage.css"))

    def test_fusszeile_ohne_hilfe_ohne_verwaisten_strich(self):
        """Ist das Modul Hilfe aus, bleiben die Links davor weg; der Strich vor „Tastenkürzel“ darf dann nicht allein stehen."""
        self.assertIn('body[data-ohne~="hilfe"] .fuss-kuerzel .fuss-strich{display:none}', lesen("grundlage.css"))
        zustaende = open(os.path.join(os.path.dirname(__file__), "..", "werkzeuge", "pruefen", "zustaende", "hilfe.mjs"), encoding="utf-8").read()
        self.assertIn('"hilfe/fusszeile-ohne-hilfe"', zustaende)


def _argumente(text: str, ab: int) -> list:
    """Argumente eines Aufrufs ab der öffnenden Klammer (Index ab), auf oberster Ebene an Kommas geteilt; Zeichenketten und Vorlagen mit ${…} zählen nicht."""
    teile, tiefe, i, anfang, n = [], 0, ab + 1, ab + 1, len(text)
    while i < n:
        c = text[i]
        if c in "\"'":
            i = text.index(c, i + 1)
        elif c == "`":
            i += 1
            while text[i] != "`":
                if text.startswith("${", i):
                    zu = _argumente(text, i + 1)                               # ${ … } wie eine Klammer überspringen
                    i = zu[-1]
                i += 1
        elif c in "([{":
            tiefe += 1
        elif c in ")]}":
            if tiefe == 0:
                return teile + [text[anfang:i].strip(), i]
            tiefe -= 1
        elif c == "," and tiefe == 0:
            teile.append(text[anfang:i].strip())
            anfang = i + 1
        i += 1
    raise ValueError("Aufruf ohne Ende")


    def test_fusszeile_kuerzel_nur_wenn_an(self):
        """Das Kürzel „?“ am Link der Fußzeile (title, aria-keyshortcuts) setzt kuerzelLinkSetzen nur bei eingeschalteten Kürzeln; beim Start und beim Umschalten."""
        f = block(lesen("stempeluhr.js"), "function kuerzelLinkSetzen(")
        self.assertIn("kuerzelAn()", f)
        self.assertIn('"aria-keyshortcuts"', f)
        self.assertIn("removeAttribute", f)
        self.assertIn("kuerzelLinkSetzen()", block(lesen("seiten/einstellungen_aussehen.js"), "function kuerzelSchalten("))
        self.assertRegex(lesen("anlauf.js"), r"(?m)^kuerzelLinkSetzen\(\);")


class RueckfrageKnoepfe(unittest.TestCase):
    """U23: Knopf „ja“ jeder Rückfrage = Verb + Gegenstand (mindestens zwei Wörter), nie „Ja“, „OK“ oder ein Verb allein."""

    def knopftexte(self) -> list:
        """(Datei, Knopftexte) je Aufruf von frage( und vorAbmeldenFragen( in app/web; Konstanten aufgelöst, beide Zweige eines ?: einzeln."""
        alle = "\n".join(lesen(n) for n in webtext.skripte())
        konst = dict(re.findall(r'\b([A-Z][A-Z0-9_]+) = "([^"]*)"', alle))
        aus = []
        for name in webtext.skripte():
            text = webtext.ohne_kommentare(lesen(name))
            for m in re.finditer(r"(?<![\w.])(frage|vorAbmeldenFragen)\(", text):
                args = _argumente(text, m.end() - 1)[:-1]
                if len(args) < 2 or args[1] == "ja":                         # Definition oder Weitergabe in vorAbmeldenFragen
                    continue
                ja = args[1]
                texte = re.findall(r'[?:]\s*"([^"]*)"', ja) or re.findall(r'"([^"]*)"', ja) or [konst.get(ja, ja)]   # bei ?: nur die Zweige
                aus.append((name, texte))
        return aus

    def test_verb_und_gegenstand(self):
        gefunden = self.knopftexte()
        self.assertGreater(len(gefunden), 20)
        for name, texte in gefunden:
            for t in texte:
                with self.subTest(datei=name, knopf=t):
                    self.assertNotIn(t.strip().lower(), NIE_ALLEIN)
                    if t not in OHNE_GEGENSTAND:
                        self.assertGreaterEqual(len(t.split()), 2, t)


class RundgangAngebot(unittest.TestCase):
    """U23 dem Sinn nach: Das Angebot nach der Einrichtung (blatt, nicht frage) nennt auf dem Knopf, was er tut."""

    def test_knopf_rundgang_starten(self):
        f = block(lesen("seiten/start.js"), "function rundgangAngebot(")
        self.assertIn('${kl("rundgangStart")}>Rundgang starten</button>', f)
        self.assertNotIn(">Ja</button>", f)


STAMM = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
NUR_QUELLPROJEKT = unittest.skipUnless(os.path.isfile(os.path.join(STAMM, "WEITERGABE.md")), "nur im Quellprojekt")


def doku(name: str) -> str:
    """Inhalt einer Anleitung im Stammordner."""
    with open(os.path.join(STAMM, name), encoding="utf-8") as f:
        return f.read()


@NUR_QUELLPROJEKT
class DokuNachgezogen(unittest.TestCase):
    """Anleitungen nennen die Orte nach U11 (Neue Version unter Über die App) und keine Beispiele, die es im Code nicht gibt."""

    def test_entwickler_update_unter_ueber(self):
        zeile = next(z for z in doku("ENTWICKLER.md").splitlines() if z.startswith("- **Update:**"))
        self.assertIn("Einstellungen → Über die App (`app/web/seiten/einstellungen_ueber.js`", zeile)
        self.assertNotIn("einstellungen_geraete.js", zeile)

    def test_entwickler_rueckfrage_beispiele(self):
        zeile = next(z for z in doku("ENTWICKLER.md").splitlines() if z.startswith("- **Rückfragen"))
        self.assertIn("(„Startwerte löschen“, „Gerät trotzdem koppeln“)", zeile)

    def test_weitergabe_pages_regel_nicht_doppelt(self):
        zeile = next(z for z in doku("WEITERGABE.md").splitlines() if z.startswith("**Nur ein Pages-Projekt je Konto"))
        self.assertNotIn("eigene Domain", zeile)                  # der Ausweg steht schon im Hinweis davor

    def test_kommentare_nennen_ueber(self):
        self.assertNotIn("(Einstellungen › Geräte)", lesen("grundlage.js"))
        self.assertNotIn("wie Einstellungen → Geräte)", lesen("seiten/hilfe.js"))


@NUR_QUELLPROJEKT
class SicherungUndPauseBeschrieben(unittest.TestCase):
    """Nacharbeit T11: Hilfe und README nennen „App prüfen“, „Sichern“ und die Pause so, wie der Code sie baut."""

    def hilfe(self, schluessel: str) -> str:
        """Eintrag schluessel der Hilfe (eine Zeile in hilfe.js)."""
        return next(z for z in lesen("seiten/hilfe.js").splitlines() if z.lstrip().startswith(schluessel + ": {"))

    def readme(self, kopf: str) -> str:
        """Zeile der README, die mit kopf beginnt (eingerückt)."""
        return next(z for z in doku("README.md").splitlines() if z.lstrip().startswith(kopf))

    def test_app_pruefen_unter_erweitert(self):
        zeile = self.readme("- **Sicherung:**")
        self.assertIn("steht im Abschnitt „Prüfen“ hinter „Erweitert“", zeile)
        self.assertNotIn("Über die App", zeile)
        self.assertIn('<summary>Erweitert</summary><h3 class="unter">App prüfen</h3>', lesen("seiten/sicherung.js"))

    def test_sichern_je_fassung(self):
        for zeile in (self.hilfe("sicherung"), self.readme("- **Sicherung:**")):
            self.assertNotIn("Ziel, Rhythmus, Passwort, Jetzt sichern", zeile)
        self.assertIn("<b>Sichern</b> ([[am_rechner]]Sicherung herunterladen[[sonst]][[am_server]]Sicherung herunterladen[[sonst]]"
                      "verschlüsselte Sicherung mit Ziel und Passwort, dazu die Datenbank als Datei[[/]][[/]])", self.hilfe("sicherung"))

    def test_pause_nur_desselben_dienstes(self):
        self.assertNotIn("sobald es die Pause kennt", self.hilfe("pause"))
        self.assertNotIn("etwa die Web-App vom Server", self.hilfe("pause"))     # Nacharbeit R3: die hat eine eigene Datenbank, die Pause kommt seit 16.12.2026 per Sync mit (Format 13)
        for satz in ("„Weiter“ zeigt jede Oberfläche, die mit denselben Daten arbeitet. Das gilt auch für jedes Gerät, das mit dir synchronisiert.",
                     "Solche Oberflächen sind die Seite des Servers in einem anderen Browser oder die freigegebene Oberfläche der Windows-App.",
                     "„Pause nicht beendet“ meldet die App nur, wenn danach an diesem Tag noch nichts gebucht ist."):
            self.assertIn(satz, self.hilfe("pause"))
        zeile = self.readme("- **Pause und Weiter")
        self.assertIn("Meta `stempel_pause`, seit 16.12.2026 im Sync", zeile)
        self.assertIn("hält je Gerät nur noch „Nicht mehr zeigen“", zeile)
        self.assertNotIn("bleibt lokal", zeile)


if __name__ == "__main__":
    unittest.main()
