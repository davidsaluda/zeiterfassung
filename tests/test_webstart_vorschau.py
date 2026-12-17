# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Z11: Die Web-App zeigt beim Start die zuletzt gesehene Seite sofort aus dem Seitenspeicher, solange der Rechenkern lädt.

Die Vorschau gilt nur am selben Kalendertag, trägt das Band „Wird aktualisiert“, ist nicht bedienbar (inert) und lässt keinen Schreibzugriff durch,
bis die Seite mit echten Werten neu gezeichnet ist. Die Funktionen laufen in Node mit Attrappen (wie test_abfragen_0812)."""
import os
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import block, lesen  # noqa: E402
from test_uebersicht_anordnen import MIT_NODE  # noqa: E402
from test_abfragen_0812 import SPEICHER, _node  # noqa: E402

MOBIL = os.path.join(os.path.dirname(HIER), "mobil", "web")


def _grundlage_teile(g: str) -> list:
    """Speicher, Konstanten des Seitenspeichers, seitenCacheLeeren, seiteMerken und vorschauHolen aus grundlage.js."""
    return [block(g, "const speicher = {"), *[z for z in g.splitlines() if z.startswith("const SEITEN_MERKER")],
            next(z for z in g.splitlines() if z.startswith("function seitenCacheLeeren(")), block(g, "function seiteMerken("),
            block(g, "function vorschauHolen(")]


@MIT_NODE
class VorschauNurAmSelbenTag(unittest.TestCase):
    """vorschauHolen liefert die gemerkte Seite mit ihrem Stand nur am selben Kalendertag, sonst null (nie ein Stand vom Vortag)."""

    def _lauf(self, gemerkt: str, jetzt: str, roh: str = "") -> object:
        """Merkt den Live-Stand zum Zeitpunkt gemerkt (ISO, Ortszeit) und fragt zum Zeitpunkt jetzt; roh ersetzt den gemerkten Text."""
        g = lesen("grundlage.js")
        merken = f"localStorage['ho_seite_'] = {roh!r};" if roh else "seiteMerken('ho_seite_', '<div class=card>Live-Stand</div>');"
        return _node(SPEICHER, "const EIGEN = '';", *_grundlage_teile(g),
                     f"Date.now = () => new Date('{gemerkt}').getTime();", merken,
                     f"const v = vorschauHolen('ho_seite_', new Date('{jetzt}'));",
                     "aus(v && {html: v.html, stand: v.stand.getHours() + ':' + v.stand.getMinutes()});")

    def test_selber_tag(self):
        r = self._lauf("2026-12-14T08:05:00", "2026-12-14T09:00:00")
        self.assertIn("Live-Stand", r["html"])
        self.assertEqual(r["stand"], "8:5")

    def test_nach_mitternacht_nicht(self):
        self.assertIsNone(self._lauf("2026-12-13T23:59:00", "2026-12-14T00:01:00"))

    def test_jahreswechsel_nicht(self):
        self.assertIsNone(self._lauf("2026-12-31T18:00:00", "2027-01-01T08:00:00"))

    def test_schalttag_nicht_am_folgetag(self):
        self.assertIsNone(self._lauf("2028-02-29T12:00:00", "2028-03-01T07:00:00"))

    def test_ohne_stand_nicht(self):
        """Seiten einer früheren Fassung tragen keinen Stand: nicht als Vorschau zeigen."""
        self.assertIsNone(self._lauf("2026-12-14T08:00:00", "2026-12-14T09:00:00", roh="<div class=card>alt</div>"))

    def test_kaputter_stand_nicht(self):
        self.assertIsNone(self._lauf("2026-12-14T08:00:00", "2026-12-14T09:00:00", roh="<!--stand abc--><div>x</div>"))


# Attrappen für api(): zählt fetch-Aufrufe; die Antwort ist ein leeres JSON mit Status 200.
API_UMGEBUNG = ("let ABRUFE = 0; const fetch = async () => { ABRUFE++; return {ok: true, status: 200, headers: {get: () => null}, json: async () => ({})}; };"
                "let SCHREIBEN_OFFEN = 0, GELADEN = '', NEUE_VERSION = false; const SERVERFEHLER_AB = 500, NICHT_BEREIT_STATUS = 503;"
                "const RUECKGAENGIG_ENDE = '/x', VORSCHAU_ENDE = '/y', KEINE_VERBINDUNG = 'k', KEINE_VERBINDUNG_LADEN = 'l';"
                "const abmeldenKnopf = () => {}, syncBald = () => {}, eingabeGespeichert = () => {}, fehlerMerken = () => {};")


@MIT_NODE
class KeinSchreibenWaehrendDerVorschau(unittest.TestCase):
    """Solange die Vorschau steht, lehnt api() jeden Schreibzugriff ab, ohne ihn zu senden (das Dienst-Skript reihte ihn sonst bis zum Rechenkern ein
    und er träfe einen Stand, den die Person nicht gesehen hat). Lesen geht durch."""

    def _lauf(self, vorschau: bool, methode: str) -> dict:
        """Ruft api(methode, '/tag/2026-12-14') mit oder ohne Vorschau; Rückgabe {abrufe, fehler}."""
        g = lesen("grundlage.js")
        konst = "\n".join(z for z in g.splitlines() if z.startswith(("const VORSCHAU_SPERRE", "let EIGENE_AENDERUNG_BIS", "const EIGENE_GILT_MS")))
        daten = "{vorschau: ''}" if vorschau else "{}"
        return _node(API_UMGEBUNG, f"globalThis.document = {{body: {{dataset: {daten}}}}};", konst, block(g, "async function api("),
                     f"let fehler = ''; try {{ await api('{methode}', '/tag/2026-12-14', {{}}); }} catch (e) {{ fehler = e.message; }}",
                     "aus({abrufe: ABRUFE, fehler, sperre: VORSCHAU_SPERRE, offen: SCHREIBEN_OFFEN});")

    def test_schreiben_abgelehnt(self):
        for methode in ("PUT", "POST", "DELETE"):
            with self.subTest(methode=methode):
                r = self._lauf(True, methode)
                self.assertEqual(r["abrufe"], 0)
                self.assertEqual(r["fehler"], r["sperre"])
                self.assertEqual(r["offen"], 0)

    def test_lesen_geht_durch(self):
        r = self._lauf(True, "GET")
        self.assertEqual((r["abrufe"], r["fehler"]), (1, ""))

    def test_ohne_vorschau_wie_bisher(self):
        r = self._lauf(False, "PUT")
        self.assertEqual((r["abrufe"], r["fehler"]), (1, ""))


class VorschauVerdrahtet(unittest.TestCase):
    """Die Vorschau entsteht nur, solange der Rechenkern der Web-App lädt, und endet mit jeder echten Zeichnung (Erfolg oder Fehler)."""

    def test_zeigen_nimmt_vorschau_nur_beim_laden(self):
        z = block(lesen("grundlage.js"), "async function zeigen(")
        self.assertIn("kernLaedt() ? vorschauHolen(merk)", z)
        self.assertIn("vorschauBand(", z)
        self.assertIn("if (nurVorschau) return;", z)
        self.assertEqual(z.count("vorschauEnde();"), 2, "Erfolg und Fehler beenden die Vorschau")

    def test_beim_laden_nie_eine_alte_seite_ohne_band(self):
        """Wechselt die Person während des Ladens die Seite, kommt die gemerkte nur als Vorschau von heute (mit Band, gesperrt), sonst der Platzhalter;
        nie eine gemerkte Seite beliebigen Alters ohne Kennzeichnung."""
        z = block(lesen("grundlage.js"), "async function zeigen(")
        self.assertIn('const alt = kernLaedt() ? vorschau?.html : name !== "start" || OHNE_NETZ ? speicher.l(merk, "") : "";', z)

    def test_vorschau_nicht_bedienbar(self):
        g = lesen("grundlage.js")
        s = block(g, "function vorschauSperren(")
        self.assertIn("inert = true", s)
        self.assertIn("dataset.vorschau", s)
        self.assertIn("delete document.body.dataset.vorschau", block(g, "function vorschauEnde("))

    def test_band_beschriftet(self):
        b = block(lesen("grundlage.js"), "function vorschauBand(")
        self.assertIn('role="status"', b)
        self.assertIn("Wird aktualisiert", b)
        # Die Uhrzeit steht außerhalb von band-lang: Das Handy-Design blendet band-lang nur für Screenreader ein (grundlage.css).
        self.assertLess(b.index("<span>Stand von ${zeit}</span>"), b.index('class="band-lang"'))

    def test_hilfe_ohne_ungemessene_dauer(self):
        """Eigener kurzer Abschnitt vorschau_start erklärt Band, „Stand von“ und Sperre, ohne eine auf iPhone und iPad ungemessene Dauer;
        web_ohne_server bleibt wie vor der Vorschau (kein Kettensatz)."""
        h = lesen(os.path.join("seiten", "hilfe.js"))
        self.assertNotIn("meist eine Sekunde", h)
        self.assertIn('  vorschau_start: {titel: "Was heißt „Wird aktualisiert …“?", weg: "", text: `<p>Beim Start zeigt die Web-App sofort die geöffnete Seite '
                      'so, wie du sie heute zuletzt gesehen hast. Darüber steht das Band <b>Wird aktualisiert …</b> mit der Uhrzeit dieses Stands.</p>'
                      '<ul><li>Hast du die Seite heute noch nicht gesehen, erscheint sie erst, wenn der Rechenkern bereit ist.</li><li>Bis das Band '
                      'verschwindet, siehst du die Werte von damals. Meist dauert das wenige Sekunden.</li><li>Eingaben gehen erst, wenn der Rechenkern '
                      'bereit ist.</li></ul>`},', h)
        ohne_server = next(z for z in h.splitlines() if z.startswith("  web_ohne_server: {"))
        self.assertNotIn("Beim Start zeigt", ohne_server)
        self.assertIn("Hängt der Start, erscheint nach kurzer Zeit „Neu laden“.", ohne_server)

    def test_anlauf_zeigt_vorschau_nach_person_und_version(self):
        a = lesen("anlauf.js")
        vorschau = a.index("if (kernLaedt()) zeigen(true)")
        self.assertLess(a.index("personPruefen("), vorschau)
        self.assertLess(a.index("seitenCacheLeeren(); speicher.s(\"ho_appv\", v)"), vorschau)

    def test_tipp_auf_vorschau_sagt_warum(self):
        """Ein Tipp auf die gesperrte Vorschau (inert: der Klick landet an #inhalt) geht nicht still verloren, sondern meldet VORSCHAU_SPERRE."""
        self.assertIn('$("#inhalt").addEventListener("click", vorschauMeldet);', lesen("anlauf.js"))
        m = block(lesen("grundlage.js"), "function vorschauMeldet(")
        self.assertIn("toast(VORSCHAU_SPERRE)", m)

    def test_stempeln_meldet_sofort(self):
        """Stempelknopf der Leiste (plusTaste) und Kürzel K/G/P (über stempelBlatt) sagen während der Vorschau sofort, warum nichts geht."""
        s = lesen("stempeluhr.js")
        self.assertIn("if (vorschauMeldet()) return;", block(s, "async function stempelBlatt("))
        self.assertIn("if (vorschauMeldet()) return;", block(s, "function plusTaste("))
        for name in ("async function kommenMit(", "async function schnellGehen("):   # Kurzbefehle der Hülle; der Fehlerzweig bräuchte das Blatt
            self.assertIn("if (vorschauMeldet()) return;", block(s, name), name)
        self.assertIn("body[data-vorschau] #inhalt{cursor:progress}", lesen("grundlage.css"))

    def test_server_ohne_merker_unveraendert(self):
        """Nur die Web-App setzt den Merker data-kern (start.js); Server, Desktop und Android zeichnen wie bisher."""
        self.assertIn("document.documentElement.dataset.kern === KERN_LAEDT", lesen("grundlage.js"))


class StarttafelWeicht(unittest.TestCase):
    """start.js: Merker data-kern vor der Oberfläche setzen, die Tafel nur bei gezeichneter Vorschau ausblenden (nie entfernen, solange der Kern lädt),
    einen Fehler auf der Tafel wieder sichtbar machen und den Merker erst mit „bereit“ löschen."""

    def setUp(self):
        """Liest mobil/web/start.js."""
        with open(os.path.join(MOBIL, "start.js"), encoding="utf-8") as f:
            self.s = f.read()

    def test_merker_vor_der_oberflaeche(self):
        self.assertLess(self.s.index("dataset.kern = KERN_LAEDT"), self.s.index("const frueh = selbsttest ? null : oberflaecheLaden()"))

    def test_tafel_weicht_nur_der_vorschau(self):
        self.assertIn("document.body.dataset.vorschau !== undefined", self.s)
        self.assertIn('classList.add(TAFEL_AUS)', self.s)

    def test_fehler_zeigt_tafel_wieder(self):
        self.assertIn("tafel.classList.remove(TAFEL_AUS)", self.s[self.s.index("function halt("):self.s.index("function knopfSetzen(")])

    def test_waechter_beim_ersten_start_zeigt_tafel(self):
        """Hängt der erste Start über einer gemerkten Seite, muss „Neu laden“ sichtbar werden (sonst gesperrte Vorschau ohne Ausweg)."""
        w = self.s[self.s.index("waechter = setTimeout("):self.s.index("}, START_WAECHTER_MS);")]
        self.assertIn("tafel.classList.remove(TAFEL_AUS)", w)

    def test_merker_weg_wenn_bereit(self):
        self.assertLess(self.s.index("const kernMs = await bereit;"), self.s.index("delete document.documentElement.dataset.kern"))

    def test_tafel_aus_im_stil(self):
        with open(os.path.join(MOBIL, "start.css"), encoding="utf-8") as f:
            self.assertIn("#start.aus", f.read())


class VorschauDokumentiert(unittest.TestCase):
    """ENTWICKLER.md beschreibt den Aufbau der Vorschau, die Anleitung der Web-App sagt es den Nutzern."""

    def _text(self, *teile: str) -> str:
        """Liest eine Datei relativ zum Stammordner (UTF-8)."""
        with open(os.path.join(os.path.dirname(HIER), *teile), encoding="utf-8") as f:
            return f.read()

    def test_entwickler(self):
        e = self._text("ENTWICKLER.md")
        self.assertIn("Web-App: Vorschau beim Start (seit 14.12.2026)", e)
        for wort in ("data-kern", "inert", "VORSCHAU_SPERRE", "vorschauHolen"):
            self.assertIn(wort, e)

    def test_anleitung_web_app(self):
        self.assertIn("Beim Start zeigt die Web-App sofort die geöffnete Seite so, wie du sie heute zuletzt gesehen hast", self._text("mobil", "web", "README.md"))


if __name__ == "__main__":
    unittest.main()
