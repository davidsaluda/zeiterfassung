# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""U4 (Plan 09.12.2026): Seite „Sicherung“ in der Reihenfolge der Tätigkeit: Sichern (eine Karte: Ziel, Automatik, Passwort, Jetzt sichern),
Wiederherstellen (eine Karte, eine Dateiwahl für .db und .zsich, Auswahl aus dem Ziel), Prüfen (Daten prüfen, Papierkorb, „App prüfen“ hinter
„Erweitert“). Texte und Rückfragen zum Wiederherstellen bleiben gleich, nur die Ordnung ändert sich."""
import os
import pathlib
import re
import shutil
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from webtext import block, lesen  # noqa: E402
from test_ui_abwesenheit import node  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
FRAGE = "Alle Einträge und Einstellungen ersetzen?\\n\\nDatei: „${dateiNameAmStueck(datei.name)}“\\n\\n${WIEDERHERSTELLEN_FOLGEN}"


def seite(fern: bool = False) -> str:
    """HTML von seiteSicherung() (Rechner oder Fernbedienung)."""
    return node("seiten/sicherung.js", "seiteSicherung()", vorher=f"const FERN = {'true' if fern else 'false'}, PLATTFORM = 'server';")


@MIT_NODE
class ReihenfolgeDerTaetigkeit(unittest.TestCase):
    """Drei Karten: Sichern, Wiederherstellen, Prüfen; „App prüfen“ hinter „Erweitert“."""

    def test_drei_karten_in_reihenfolge(self):
        h = seite()
        self.assertLess(h.index("<h2>Sichern</h2>"), h.index("<h2>Wiederherstellen</h2>"))
        self.assertLess(h.index("<h2>Wiederherstellen</h2>"), h.index("<h2>Prüfen</h2>"))
        self.assertEqual(h.count("<h2>"), 3)

    def test_pruefen_mit_daten_papierkorb_und_erweitert(self):
        h = seite()
        pruefen = h[h.index("<h2>Prüfen</h2>"):]
        self.assertLess(pruefen.index("Daten prüfen"), pruefen.index("Gelöschte Tage (Papierkorb)"))
        self.assertLess(pruefen.index("Gelöschte Tage (Papierkorb)"), pruefen.index("<summary>Erweitert</summary>"))
        self.assertLess(pruefen.index("<summary>Erweitert</summary>"), pruefen.index('id="app-pruefen-knopf"'))

    def test_sichern_traegt_die_verschluesselte_sicherung(self):
        h = seite()
        sichern = h[h.index("<h2>Sichern</h2>"):h.index("<h2>Wiederherstellen</h2>")]
        self.assertIn('id="sich-db"', sichern)                     # davor setzt handySicherung die verschlüsselte Sicherung
        self.assertIn('id="sich-dl"', sichern)

    def test_eine_dateiwahl(self):
        h = seite()
        self.assertEqual(h.count('type="file"'), 1)
        wieder = h[h.index("<h2>Wiederherstellen</h2>"):h.index("<h2>Prüfen</h2>")]
        for teil in ('id="wh-datei"', 'id="wh-pw"', 'id="wh-davor"'):
            self.assertIn(teil, wieder)

    def test_fern_ohne_dateiwahl(self):
        h = seite(fern=True)
        self.assertNotIn('type="file"', h)
        self.assertIn("Wiederherstellen geht nur am Rechner, in der App dort.", h)

    def test_fern_ohne_download(self):
        """Sicherheit Welle 2, Fund 3: Am Handy (8794) gibt es keinen Download der Datenbank, nur den Hinweis."""
        h = seite(fern=True)
        self.assertNotIn('href="api/sicherung"', h)
        self.assertNotIn('id="sich-dl"', h)
        self.assertIn("Sicherungsdateien gibt es nur am Rechner, in der App dort.", h)


class HandyTeileAnIhremPlatz(unittest.TestCase):
    """Die verschlüsselte Sicherung ist eine Karte ohne eigene Karten darin; das Wiederherstellen aus dem Ziel steht unter „Wiederherstellen“."""

    def setUp(self):
        """Quelltext von handySicherung und seinen Bauern."""
        js = lesen("seiten/sicherung.js")
        self.js = "".join(block(js, k) for k in ("async function handySicherung(", "function handySichernHtml(", "function handyZielHtml("))

    def test_keine_eigenen_karten(self):
        self.assertNotIn('class="card"', self.js)
        self.assertNotIn("gitter paar", self.js)

    def test_keine_zweite_dateiwahl(self):
        self.assertNotIn('type="file"', self.js)

    def test_auswahl_aus_dem_ziel_unter_wiederherstellen(self):
        self.assertIn('teilSetzen($("#wh-davor"), "ziel", handyZielHtml(s))', self.js)
        self.assertIn('teilSetzen($("#sich-db"), "handy", handySichernHtml(s, hinweis))', self.js)

    def test_reihenfolge_ziel_auto_passwort_jetzt(self):
        for a, b in (("<span>Ziel</span>", "Automatisch sichern"), ("Automatisch sichern", "Passwort der Sicherung"), ("Passwort der Sicherung", 'kl("handyJetzt")')):
            self.assertLess(self.js.index(a), self.js.index(b), (a, b))


class TexteUnveraendert(unittest.TestCase):
    """Rückfragen und Grenzen des Wiederherstellens bleiben gleich (nur neu geordnet)."""

    def setUp(self):
        """Quelltext von sicherung.js."""
        self.js = lesen("seiten/sicherung.js")

    def test_rueckfragen(self):
        self.assertIn(FRAGE, block(self.js, "async function wiederherstellen("))
        self.assertIn(FRAGE, block(self.js, "async function handyWiederDatei("))
        self.assertIn("Alle Einträge und Einstellungen durch die Sicherung vom ${text} ersetzen?", block(self.js, "async function handyWieder("))
        self.assertIn('const WIEDERHERSTELLEN_FOLGEN = "Der jetzige Stand wird vorher gesichert. Mit Synchronisieren gilt dieser Stand danach auf allen Geräten.";', self.js)

    def test_grenze_5_mb_beide_wege(self):
        for kopf in ("async function wiederherstellen(", "async function handyWiederDatei("):
            self.assertIn("datei.size > 5 * 1024 * 1024", block(self.js, kopf), kopf)

    def test_zsich_hinweis_bleibt(self):
        self.assertIn("die gespeicherte Datei (.zsich) wählen und das Passwort eingeben.", self.js)


# Attrappe der Seite für das Wiederherstellen: Felder nach Kennung, Rückfrage sagt Ja, Datei als Base64 „QUJD“.
SEITE_ATTRAPPE = """const FELDER = {"#wh-fehler": {innerHTML: ""}, "#wh-pw": {value: "pruef-passwort-1"}, "#wh-datei": {files: [], accept: ".db,.zsich,application/octet-stream"}};
const $ = s => FELDER[s]; let FRAGEN = []; const frage = async t => { FRAGEN.push(t); return true; };
const dateiBase64 = async () => "QUJD", seitenCacheLeeren = () => {}, nachDemLaden = () => {};
const datei = name => { FELDER["#wh-datei"].files = [{name, size: 10}]; };"""
# dateiNameAmStueck liegt in grundlage.js (lädt vor den Seiten); die echte Zeile übernehmen statt nachbauen.
SEITE_ATTRAPPE += "\n" + next(z for z in lesen("grundlage.js").splitlines() if z.startswith("const dateiNameAmStueck ="))


@MIT_NODE
class EineDateiwahlZweiWege(unittest.TestCase):
    """wiederherstellen() schickt eine .db an /sicherung/wiederherstellen, eine .zsich mit Passwort an /handysicherung/wiederherstellen."""

    ANTWORT = {"POST /sicherung/wiederherstellen": {"tage": 3}, "POST /handysicherung/wiederherstellen": {"tage": 3}}

    def lauf(self, name: str) -> list:
        """Gesendete Anfragen nach wiederherstellen() mit der Datei name."""
        return node("seiten/sicherung.js", f"(datei({name!r}), wiederherstellen()).then(() => GESENDET)", api=self.ANTWORT,
                    vorher="const FERN = false;\n" + SEITE_ATTRAPPE)

    def test_db(self):
        """Erst die Prüfung der Datei (pruefen, Debugging 16.12.2026), nach der Rückfrage das Ersetzen mit denselben Daten."""
        pruefung, ersetzen = self.lauf("sicherung-2026-11-18.db")
        self.assertEqual(pruefung, ["POST", "/sicherung/wiederherstellen", {"pruefen": True, "daten": "QUJD"}])
        self.assertEqual(ersetzen, ["POST", "/sicherung/wiederherstellen", {"bestaetigt": True, "daten": "QUJD"}])

    def test_zsich_mit_passwort(self):
        pruefung, ersetzen = self.lauf("zeiterfassung-2026-11-18.zsich")
        self.assertEqual(pruefung, ["POST", "/handysicherung/wiederherstellen", {"pruefen": True, "daten": "QUJD", "passwort": "pruef-passwort-1"}])
        self.assertEqual(ersetzen, ["POST", "/handysicherung/wiederherstellen", {"bestaetigt": True, "daten": "QUJD", "passwort": "pruef-passwort-1"}])

    def test_zsich_gross_geschrieben(self):
        _, (_, p, _) = self.lauf("SICHERUNG.ZSICH")
        self.assertEqual(p, "/handysicherung/wiederherstellen")

    def test_zsich_ohne_freigabe_geht_den_weg_der_db(self):
        """Windows, Android, Server: Die Dateiwahl nimmt nur .db; eine .zsich geht dann wie jede Datei an /sicherung/wiederherstellen (ohne Passwort)."""
        _, (_, p, b) = node("seiten/sicherung.js", "(datei('x.zsich'), FELDER['#wh-datei'].accept = '.db,application/octet-stream', wiederherstellen()).then(() => GESENDET)",
                          api=self.ANTWORT, vorher="const FERN = false;\n" + SEITE_ATTRAPPE)
        self.assertEqual(p, "/sicherung/wiederherstellen")
        self.assertNotIn("passwort", b)

    def test_ohne_datei_nichts_gesendet(self):
        self.assertEqual(node("seiten/sicherung.js", "wiederherstellen().then(() => [GESENDET, FELDER['#wh-fehler'].innerHTML])", api=self.ANTWORT,
                              vorher="const FERN = false;\n" + SEITE_ATTRAPPE)[0], [])


if __name__ == "__main__":
    unittest.main()


class NachArbeitRunde2(unittest.TestCase):
    """Nacharbeit Runde 2: keine toten Namen im Rundgang der Design-Prüfung, keine doppelte Liste der .zsich-Fassungen, Abschnittsname in Anführung."""

    def test_klick_aus_nennt_nur_aktionen(self):
        mjs = pathlib.Path(__file__).resolve().parent.parent.joinpath("werkzeuge", "pruefen", "pruef_design.mjs").read_text(encoding="utf-8")
        namen = re.search(r"const KLICK_AUS = /\^\((.*?)\)\$/", mjs).group(1).split("|")
        aktionen = block(lesen("anlauf.js"), "const AKTIONEN = {")
        tot = [n for n in namen if n.isalnum() and not re.search(rf"\b{n}\b", aktionen)]
        self.assertEqual(tot, [])

    def test_zsich_fassungen_nur_einmal_aufgezaehlt(self):
        self.assertEqual(lesen("seiten/sicherung.js").count('["android", "browser"]'), 1)

    def test_hilfe_abschnitt_pruefen_in_anfuehrung(self):
        self.assertIn("Im Abschnitt „Prüfen“ sucht <b>Daten prüfen</b>", lesen("seiten/hilfe.js"))
