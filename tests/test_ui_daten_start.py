# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Oberfläche Runde 2.6, Daten und Start: Daten prüfen, geführte Synchronisierung (M6), Hinweise Pausiert, Rückfrage bei 409 und übersprungene
Sätze, Einrichtung und Rundgang, Jahreswechsel-Karte, Zu-tun-Ziele, Ladezeilen und Rückgängig nach „Gehen“.

Die reinen HTML-Bauer laufen in Node mit erfundenen Antworten (nur Anzeige, keine Datenbank); was am DOM hängt, prüfen Ausschnitte des Quelltexts."""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import WEB, block, lesen  # noqa: E402
from test_ui_abwesenheit import node  # noqa: E402
from test_einheitlich_p1 import grundlage_konstanten  # noqa: E402

PRUEFEN = os.path.join(WEB, "..", "..", "werkzeuge", "pruefen")
MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")


def zustaende(datei: str) -> str:
    """Quelltext einer Datei zustaende/<datei>.mjs der Design-Prüfung."""
    with open(os.path.join(PRUEFEN, "zustaende", datei), encoding="utf-8") as f:
        return f.read()


class GehenRueckgaengig(unittest.TestCase):
    """Übergabe aus UI-Zeit (10.5): „Gehen“ zeigt die Rückgängig-Leiste statt der Meldung, solange der Dienst Rückgängig anbietet."""

    def test_schnell_gehen_zeigt_rueckgaengig(self):
        rumpf = block(lesen("stempeluhr.js"), "async function schnellGehen(")
        self.assertIn("rueckgaengigZeigen(r, ", rumpf)
        self.assertLess(rumpf.index("stempelUebernehmen(r, true)"), rumpf.index("rueckgaengigZeigen("))   # erst Blatt zu, dann die Leiste
        self.assertIn("|| meldungOben(", rumpf)                                                          # ohne Rückgängig bleibt die Meldung

    def test_gehen_im_blatt_zeigt_rueckgaengig(self):
        rumpf = block(lesen("stempeluhr.js"), "async function stempelBlatt(")
        self.assertIn("gehenSenden(", rumpf[rumpf.index('$("#s-stop").onclick'):rumpf.index('$("#s-weg").onclick')])
        stopp = block(lesen("stempeluhr.js"), "async function gehenSenden(")
        self.assertIn("rueckgaengigZeigen(r, ", stopp)
        self.assertLess(stopp.index("stempelUebernehmen(r, true)"), stopp.index("rueckgaengigZeigen("))
        self.assertIn("|| toast(", stopp)

    def test_kurzbefehl_geruest_entfernt(self):
        """Der Kurzbefehl steht in stempeluhr.js; das leere Gerüst aus Runde 2.0 ist weg, auch aus index.html und dem Offline-Speicher."""
        self.assertFalse(os.path.exists(os.path.join(WEB, "bausteine", "kurzbefehl.js")))
        self.assertNotIn("kurzbefehl.js", lesen("index.html"))
        self.assertNotIn("kurzbefehl.js", lesen("sw.js"))
        self.assertIn("async function kurzbefehl(kennung) {", lesen("stempeluhr.js"))

    def test_zustand_gehen_rueckgaengig(self):
        self.assertIn('"start/gehen-rueckgaengig"', zustaende("start.mjs"))


class KommenRueckgaengig(unittest.TestCase):
    """Wunsch vom 22.11.2026: Nach „Kommen“ (Stempel-Taste, Schnellwahl, Kurzbefehl, Stempel-Blatt) erscheint die Rückgängig-Leiste."""

    def test_kommen_mit_zeigt_rueckgaengig(self):
        rumpf = block(lesen("stempeluhr.js"), "async function kommenMit(")
        self.assertIn("rueckgaengigZeigen(r, ", rumpf)
        self.assertLess(rumpf.index("stempelUebernehmen(r, false)"), rumpf.index("rueckgaengigZeigen("))
        self.assertIn("|| meldungOben(", rumpf)

    def test_kommen_im_blatt_zeigt_rueckgaengig(self):
        rumpf = block(lesen("stempeluhr.js"), "async function stempelBlatt(")
        start = rumpf[rumpf.index('$("#s-start").onclick'):rumpf.index("} else {")]
        self.assertIn("rueckgaengigZeigen(r)", start)                                                     # Text des Dienstes: nennt den eingetragenen Beginn
        self.assertIn("|| toast(", start)

    def test_kurzbefehl_kommt_ueber_kommen_mit(self):
        self.assertIn("return kommenMit(ort);", block(lesen("stempeluhr.js"), "async function kurzbefehl("))

    def test_nach_rueckgaengig_stand_der_uhr_neu(self):
        """Die Übersicht holt die Uhr in zeigen() selbst; auf anderen Seiten bliebe sonst „Gehen“ an der Taste und das Banner stehen."""
        rumpf = block(lesen("bausteine/rueckgaengig.js"), "async function rueckgaengig(")
        self.assertIn('if (seitenName() !== "start") await stempelLaden();', rumpf)

    def test_zustand_kommen_rueckgaengig(self):
        self.assertIn('"start/kommen-rueckgaengig"', zustaende("start.mjs"))

    def test_hilfe_nennt_kommen(self):
        self.assertIn("Kommen mit der Stempel-Taste", lesen("seiten/hilfe.js"))
        self.assertNotIn("Kommen, Regeln", lesen("seiten/hilfe.js"))


PAUSIERT = ("Pausiert: Der Speicherort ist gerade zu. Im Netz, in dem du ihn eingeschaltet hast, öffnet er meist von selbst wieder. Bist du schon dort "
            "(zum Beispiel nach einem Update der App oder wenn das Gerät eine neue Adresse bekommen hat), schalte ihn hier einmal neu ein. "
            "Dann gilt ab jetzt dieses Netz.")
IM_NETZ = "Nach dem Koppeln bleibt dieses Gerät Speicherort, aber nur in diesem Netz und ohne Anmeldung. In einem anderen Netz schließt er, zu Hause öffnet er wieder."


class SyncHinweise(unittest.TestCase):
    """Sammlung 6.3 bis 6.6: Pausiert (U24), Satz zum Netz nach dem Koppeln (6.4), übersprungene Änderungen (U1), Status in api() (U25)."""

    @MIT_NODE
    def test_uebersprungen_einzahl_und_mehrzahl(self):
        eins, zwei = node("seiten/sync.js", "[uebersprungenText(1), uebersprungenText(2)]")
        self.assertEqual(eins, "Beim Synchronisieren hat dieses Gerät 1 Änderung eines anderen Geräts nicht übernommen. Sie passt nicht zum Stand "
                               "dieses Geräts. Vergleiche im Zweifel deine Tage auf beiden Geräten.")
        self.assertEqual(zwei, "Beim Synchronisieren hat dieses Gerät 2 Änderungen eines anderen Geräts nicht übernommen. Sie passen nicht zum Stand "
                               "dieses Geräts. Vergleiche im Zweifel deine Tage auf beiden Geräten.")

    @MIT_NODE
    def test_feste_texte(self):
        self.assertEqual(node("seiten/sync.js", "[SYNC_PAUSIERT, SYNC_IM_NETZ]"), [PAUSIERT, IM_NETZ])

    def test_karte_zeigt_die_hinweise(self):
        js = lesen("darstellung.js")
        netz, koppeln = block(js, "function syncNetzKarte("), block(js, "function syncKoppelnKarte(")   # eigene Karten seit 26.11.2026
        self.assertIn("s.freigabe_pausiert && !s.netz_frage ? `<p class=\"hinweis\">${SYNC_PAUSIERT}</p>`", netz)   # seit 10.12.2026: nicht neben der Frage nach dem Netz
        self.assertEqual((netz + koppeln).count("${SYNC_IM_NETZ}"), 2)                    # Kopplungskarte und Hinweis bei eingeschalteter Freigabe
        self.assertIn('<p class="hinweis" id="sync-uebersprungen">${uebersprungenText(l.uebersprungen)}', block(js, "async function syncKarte("))   # Kennung: Wiki-Ausschnitt sync-uebersprungen

    def test_api_gibt_status_mit(self):
        rumpf = block(lesen("grundlage.js"), "async function api(")
        self.assertIn('const e = new Error(d.fehler || ("Fehler " + r.status)); e.status = r.status;', rumpf)

    def test_zustaende(self):
        mjs = zustaende("sync.mjs")
        for name in ("leer/sync-freigabe-pausiert", "leer/sync-freigabe-an", "leer/sync-koppeln-rueckfrage", "leer/sync-uebersprungen"):
            self.assertIn(f'"{name}"', mjs)


FUNDE = {"funde": [
    {"id": "gehen-vor-kommen", "datum": "2026-11-18", "text": "18.11.2026: Gehen (07:00) liegt vor Kommen (16:00).", "ziel": "#/tag/2026-11-18", "schwere": "fehler", "schluessel": "a" * 16},
    {"id": "doppelt", "datum": "2026-11-03", "text": "03.11.2026: zwei Fassungen <img src=x onerror=alert(1)>.", "ziel": "#/sync", "schwere": "fehler", "schluessel": "b" * 16},
    {"id": "zeit-an-feiertag", "datum": "2026-05-01", "text": "01.05.2026 (Tag der Arbeit): 4:00 Stunden Arbeitszeit.", "ziel": "#/tag/2026-05-01", "schwere": "hinweis", "schluessel": "c" * 16},
    {"id": "urlaub-ueber-anspruch", "datum": "2026-12-31", "text": "2026: 2 Urlaubstage mehr eingetragen.", "ziel": "javascript:alert(1)", "schwere": "fehler", "schluessel": "d" * 16}],
    "ignoriert": [], "tage": 1234, "mehr": 37}
# Ein ignorierter Befund (Auftrag 01.12.2026): Schlüssel mit Zeichen für HTML, damit das Maskieren im Attribut sichtbar wird
IGNORIERT = {"id": "urlaub-ueber-anspruch", "datum": "2020-12-31", "text": "2020: 1 Urlaubstag mehr eingetragen als Anspruch und Übertrag.", "ziel": "#/urlaub",
             "schwere": "fehler", "schluessel": 'e"><b>'}
VORHER_LISTE = r"const ZUTUN_ZIEL = /^#\/[\w\/-]*$/;"
# Seite ohne Browser: Ergebnis-Box als Objekt, Toast und Nacharbeit leer
VORHER_KNOPF = VORHER_LISTE + r""" const box = {innerHTML: "", querySelector: () => null, focus() {}};
const F = {"#pruefen-ergebnis": box}; const $ = s => F[s]; const beschriften = () => {}; const toast = () => {};"""


@MIT_NODE
class DatenPruefen(unittest.TestCase):
    """Funktionen 10: Karte „Daten prüfen“ als erste Karte der Sicherung; Liste mit Sprung zum Tag, ändert nichts (nur GET)."""

    def liste(self, antwort):
        """Liefert das HTML der Prüfliste für die Antwort."""
        return node("seiten/sicherung.js", f"pruefenListeHtml({json.dumps(antwort)})", vorher=r"const ZUTUN_ZIEL = /^#\/[\w\/-]*$/;")

    def test_funde_als_links_mit_zeichen(self):
        html = self.liste(FUNDE)
        self.assertIn('<a href="#/tag/2026-11-18">', html)
        self.assertIn('<a href="#/sync">', html)
        self.assertNotIn("javascript:", html)                                    # fremdes Ziel: Zeile ohne Link
        self.assertIn("2026: 2 Urlaubstage mehr eingetragen.", html)
        self.assertNotIn("<img", html)
        self.assertIn("&lt;img", html)
        self.assertEqual(html.count('<span class="sr">Fehler: </span>'), 3)     # Schwere als Text, nicht nur Farbe
        self.assertEqual(html.count('<span class="sr">Hinweis: </span>'), 1)
        self.assertIn("und 37 weitere", html)

    def test_leer(self):
        self.assertIn("Keine Auffälligkeiten in 1.234 Tagen.", self.liste({"funde": [], "ignoriert": [], "tage": 1234, "mehr": 0}))
        self.assertIn("Keine Auffälligkeiten in 1 Tag.", self.liste({"funde": [], "ignoriert": [], "tage": 1, "mehr": 0}))

    def test_jeder_befund_hat_nicht_mehr_anzeigen(self):
        """Auftrag 01.12.2026: je Befund ein eigener Knopf neben dem Sprung (nicht im Link), mit Schlüssel und Text des Befunds für den Screenreader."""
        html = self.liste(FUNDE)
        self.assertEqual(html.count(">Nicht mehr anzeigen</button>"), 4)
        self.assertIn('<button type="button" class="leise pf-knopf" data-befund="aaaaaaaaaaaaaaaa" data-an="1" '
                      'aria-label="Nicht mehr anzeigen: 18.11.2026: Gehen (07:00) liegt vor Kommen (16:00).">', html)
        for link in re.findall(r"<a .*?</a>", html):
            self.assertNotIn("<button", link)
        self.assertIn('aria-label="Nicht mehr anzeigen: 03.11.2026: zwei Fassungen &lt;img', html)
        self.assertNotIn("ignoriert", html)                                       # ohne ignorierte Befunde kein Hinweis

    def test_ignorierte_unter_der_liste_einblendbar(self):
        """Unter der Liste „N ignoriert – anzeigen“ (aufklappbar, per Tastatur); darin je Befund „Wieder anzeigen“. Schlüssel maskiert."""
        html = self.liste({**FUNDE, "ignoriert": [IGNORIERT, {**IGNORIERT, "schluessel": "f" * 16}]})
        self.assertLess(html.index("und 37 weitere"), html.index("<details"))
        self.assertIn("<summary>2 ignoriert – anzeigen</summary>", html)
        teil = html[html.index("<details"):]
        self.assertEqual(teil.count(">Wieder anzeigen</button>"), 2)
        self.assertIn('data-befund="ffffffffffffffff" data-an="0"', teil)
        self.assertIn('data-befund="e&quot;&gt;&lt;b&gt;"', teil)
        self.assertNotIn("<b>", html)
        self.assertIn('<details class="auf pf-ignoriert">', html)
        offen = node("seiten/sicherung.js", f"pruefenListeHtml({json.dumps({**FUNDE, 'ignoriert': [IGNORIERT]})}, true)", vorher=VORHER_LISTE)
        self.assertIn('<details class="auf pf-ignoriert" open>', offen)

    def test_alle_ignoriert_sagt_es_verstaendlich(self):
        html = self.liste({"funde": [], "ignoriert": [IGNORIERT], "tage": 1234, "mehr": 0})
        self.assertIn("Keine offenen Auffälligkeiten in 1.234 Tagen. 1 Befund ist ausgeblendet.", html)
        self.assertNotIn("Keine Auffälligkeiten in", html)
        self.assertIn("<summary>1 ignoriert – anzeigen</summary>", html)
        zwei = self.liste({"funde": [], "ignoriert": [IGNORIERT, IGNORIERT], "tage": 1, "mehr": 0})
        self.assertIn("Keine offenen Auffälligkeiten in 1 Tag. 2 Befunde sind ausgeblendet.", zwei)

    def test_knopf_schreibt_mit_post_und_zeigt_neu(self):
        """Der Knopf schickt POST /pruefen/ignorieren {schluessel, ignorieren}; die Antwort ersetzt die Liste. Nach „Wieder anzeigen“ bleiben die
        ignorierten aufgeklappt, nach „Nicht mehr anzeigen“ nur, wenn sie es vorher waren."""
        vorher = VORHER_KNOPF + r""" const SPUR = [];
api = async (m, p, b) => { SPUR.push([m, p, b]); return {funde: [], ignoriert: [{id: "doppelt", datum: "2026-01-01", text: "T", ziel: "#/sync", schwere: "fehler", schluessel: "a"}], tage: 3, mehr: 0}; };"""
        spur, html = node("seiten/sicherung.js", "befundSetzen('abc', true, {disabled: false}).then(() => [SPUR, box.innerHTML])", vorher=vorher)
        self.assertEqual(spur, [["POST", "/pruefen/ignorieren", {"schluessel": "abc", "ignorieren": True}]])
        self.assertIn('<details class="auf pf-ignoriert">', html)
        self.assertIn("1 Befund ist ausgeblendet.", html)
        spur, html = node("seiten/sicherung.js", "befundSetzen('abc', false, {disabled: false}).then(() => [SPUR, box.innerHTML])", vorher=vorher)
        self.assertEqual(spur[0][2], {"schluessel": "abc", "ignorieren": False})
        self.assertIn('<details class="auf pf-ignoriert" open>', html)

    def test_fehler_beim_ignorieren_behaelt_die_liste(self):
        """Lehnt der Dienst ab, steht die Meldung über der bisherigen Liste; nichts geht verloren."""
        vorher = VORHER_KNOPF + ' api = async () => { throw new Error("Diesen Befund gibt es nicht mehr."); };'
        html = node("seiten/sicherung.js", f"(pruefenStand = {json.dumps(FUNDE)}, befundSetzen('aaaaaaaaaaaaaaaa', true, {{disabled: false}}).then(() => box.innerHTML))",
                    vorher=vorher)
        self.assertIn("Diesen Befund gibt es nicht mehr.", html)
        self.assertLess(html.index("Diesen Befund"), html.index('<ul class="pruef-liste"'))
        self.assertEqual(html.count(">Nicht mehr anzeigen</button>"), 4)

    def test_prueft_nur_lesend(self):
        """Laden sperrt den Knopf und zeigt „Prüfe …“; gefragt wird nur mit GET; ein Fehler steht als Meldung, die Liste bleibt leer."""
        vorher = r"""const ZUTUN_ZIEL = /^#\/[\w\/-]*$/; const F = {"#pruefen-ergebnis": {innerHTML: ""}, "#pruefen-knopf": {disabled: false}};
const $ = s => F[s]; const SPUR = []; const beschriften = () => {};   // DOM-Nacharbeit (Zahl vor %) braucht hier keinen Browser
api = async (m, p) => { SPUR.push([m, p, F["#pruefen-knopf"].disabled, F["#pruefen-ergebnis"].innerHTML]); throw new Error("Keine Verbindung"); };"""
        spur, html, frei = node("seiten/sicherung.js", "datenPruefen().then(() => [SPUR, F['#pruefen-ergebnis'].innerHTML, !F['#pruefen-knopf'].disabled])", vorher=vorher)
        self.assertEqual(spur[0][:3], ["GET", "/pruefen", True])
        self.assertIn("Prüfe …", spur[0][3])
        self.assertIn('role="alert"', html)
        self.assertNotIn("<li", html)
        self.assertTrue(frei)

    def test_erste_karte_der_sicherung(self):
        """U4 (10.12.2026): Sichern zuerst, Daten prüfen in der Karte „Prüfen“ danach (vorher stand Daten prüfen oben)."""
        seite = node("seiten/sicherung.js", "seiteSicherung()", vorher="const FERN = false, PLATTFORM = 'server';")
        self.assertLess(seite.index("Sicherung herunterladen"), seite.index("Daten prüfen"))
        self.assertIn('data-klick="datenPruefen"', seite)

    def test_text_daten_pruefen_nennt_laufende_uhr_nur_mit_stempeluhr(self):
        """Plan 08.12.2026 A1: Die Karte „Daten prüfen“ nennt Einträge in der Zeit der laufenden Stempeluhr nur mit Modul Stempeluhr."""
        teil = "Einträge in der Zeit der laufenden Stempeluhr, "
        an = node("seiten/sicherung.js", "seiteSicherung()", vorher="const FERN = false, PLATTFORM = 'server';")
        aus = node("seiten/sicherung.js", "seiteSicherung()", konfig={"module_aus": ["stempel"]}, vorher="const FERN = false, PLATTFORM = 'server';")
        self.assertIn("Urlaub und Arbeitszeit am selben Tag, " + teil + "Arbeitszeit an Feiertagen", an)
        self.assertNotIn(teil, aus)
        self.assertIn("Urlaub und Arbeitszeit am selben Tag, Arbeitszeit an Feiertagen", aus)


class Ladezeilen(unittest.TestCase):
    """W1: Wiederherstellen und Passwort der Handy-Sicherung warten bis zu 45 s auf eine laufende Synchronisierung; solange steht eine Ladezeile."""

    def test_ladezeile_vor_der_anfrage(self):
        js = lesen("seiten/sicherung.js")
        self.assertIn('const SICHERUNG_WARTEN = "Bitte warten. Synchronisiert die App gerade, kann das bis zu 45 Sekunden dauern.";', js)
        for kopf in ("async function wiederherstellen(", "async function handyWieder(", "async function handyWiederDatei(", "async function handyPasswort("):
            rumpf = block(js, kopf)
            self.assertLess(rumpf.index("wartenZeigen("), rumpf.index('api("POST"'), kopf)

    def test_zustaende(self):
        mjs = zustaende("sicherung.mjs")
        for name in ("sicherung/pruefen-leer", "sicherung/pruefen-funde", "sicherung/pruefen-laedt", "sicherung/pruefen-ignoriert",
                     "sicherung/pruefen-alle-ignoriert", "sicherung/pruefen-ignorierte-offen", "sicherung/wiederherstellen-laedt",
                     "sicherung/handy-passwort-laedt", "sicherung/reiter-breite"):
            self.assertIn(f'"{name}"', mjs)


JAHRESWECHSEL = {"jahr": 2026, "schritte": [
    {"id": "gleitzeit", "text": "Gleitzeit-Konto am 31.12.2026: +12:30 Stunden. Es läuft im neuen Jahr weiter.", "erledigt": False, "knopf": "Stimmt", "ziel": "#/einstellungen"},
    {"id": "steuer", "text": "Homeoffice-Übersicht 2026 für die Steuer herunterladen", "erledigt": False, "knopf": "Herunterladen", "ziel": "api/steuer/2026.pdf"},
    {"id": "sicherung", "text": "Sicherung anlegen", "erledigt": True, "knopf": "Jetzt sichern", "ziel": "#/sicherung"}]}
VORHER_START = r"const ZUTUN_ZIEL = /^#\/[\w\/-]*$/;"


@MIT_NODE
class Jahreswechsel(unittest.TestCase):
    """Funktionen 4, Sammlung 1.6: Karte im Januar unter „Zu tun“; ohne Ansparen von Hand, Steuer-Link nur zur eigenen Datei, Ausblenden."""

    def karte(self, jw):
        """Liefert das HTML der Jahreswechsel-Karte."""
        return node("seiten/start.js", f"jahreswechselKarte({json.dumps(jw)})", vorher=VORHER_START)

    def test_ohne_karte(self):
        self.assertEqual(self.karte(None), "")

    def test_schritte(self):
        html = self.karte(JAHRESWECHSEL)
        self.assertNotIn("ansparen", html.lower())                               # Frist statt Ansparen von Hand
        self.assertIn('data-arg="[&quot;gleitzeit&quot;]"', html)                  # „Stimmt“ hakt ab
        self.assertIn('href="#/einstellungen"', html)                              # „Stand ändern“
        self.assertIn('href="api/steuer/2026.pdf"', html)
        self.assertIn('<span class="sr">Erledigt: </span>', html)
        self.assertIn('data-arg="[&quot;aus&quot;]"', html)                        # Ausblenden

    def test_steuer_nur_eigene_datei(self):
        fremd = {**JAHRESWECHSEL, "schritte": [{**JAHRESWECHSEL["schritte"][1], "ziel": "https://example.org/x.pdf"}]}
        self.assertNotIn("example.org", self.karte(fremd))

    def test_ort_unter_zu_tun(self):
        start = block(lesen("seiten/start.js"), "async function seiteStart(")
        self.assertIn('api("GET", "/jahreswechsel").catch(() => null)', start)
        self.assertLess(start.index("zutun: zutunKarte(hinweise, "), start.index("jahreswechsel: jahreswechselKarte(jwAntwort)"))


class ZuTunZiele(unittest.TestCase):
    """Sammlung 1.5: #/start/stempel öffnet das Blatt der Stempeluhr; die Warnung zur Quote steht nicht doppelt, wenn „Zu tun“ sie nennt."""

    def test_start_stempel_oeffnet_blatt(self):
        start = block(lesen("seiten/start.js"), "async function seiteStart(")
        self.assertIn('hashTeile()[1] === "stempel"', start)
        self.assertIn('history.replaceState(history.state, "", "#/start"); stempelBlatt();', start)

    def test_quote_in_karte(self):
        start = block(lesen("seiten/start.js"), "async function seiteStart(")
        self.assertNotIn('ZUTUN_IDS.includes("quote-grenze")', start)   # keine Warnkarte mehr neben „Zu tun“ (Auftrag 29.11.2026)

    def test_zustaende(self):
        mjs = zustaende("start.mjs")
        for name in ("start/stempel-aus-zutun", "start/jahreswechsel", "start/jahreswechsel-teilweise"):
            self.assertIn(f'"{name}"', mjs)


PROFILE = {"gewaehlt": "", "profile": [
    {"name": "Nur Zeiterfassung", "fest": True, "aktiv": True, "beschreibung": "Arbeitszeit, Urlaub und Gleitzeit. Ohne Homeoffice-Grenze."},
    {"name": "Mit Homeoffice-Grenze", "fest": True, "aktiv": True, "beschreibung": "Wie oben, dazu eine Grenze <b>x</b>."},
    {"name": "Nur Büro", "fest": True, "aktiv": False, "beschreibung": "aus"}]}
VORHER_EINRICHTUNG = ("const BUNDESLAENDER = {BY: 'Bayern', BE: 'Berlin'}; KONFIG = {...KONFIG, bundesland: 'BY', wochenstunden: 40, arbeitstage: 'Mo,Di,Mi,Do,Fr', "
                      "urlaub_tage: 30}; const weg = (s, u) => 'Einstellungen → ' + {arbeitszeit: 'Arbeitszeit und Regeln', module: 'Module und Profile'}[u];")


@MIT_NODE
class Einrichtung(unittest.TestCase):
    """Funktionen 6.1, Sammlung 1.7: Karte „Erster Start“ statt eines sperrenden Dialogs, Schritt 0 bis 5, Zähler nur über die gezeigten Schritte."""

    def karte(self, schritt, konfig_=None, profile=PROFILE):
        """Liefert das HTML der Einrichtungs-Karte für den Schritt."""
        aufruf = f"(EINRICHTUNG = {{schritt: {schritt}, pr: {json.dumps(profile)}, werte: {{}}}}, einrichtungKarte())"
        return node("seiten/start.js", aufruf, konfig=konfig_, vorher=VORHER_EINRICHTUNG)

    def test_schritt_0_fragt_nach_anderem_geraet(self):
        html = self.karte(0)
        self.assertIn("Nutzt du die App schon auf einem anderen Gerät?", html)
        self.assertIn('data-klick="umzugBlatt"', html)                             # „Ja, Daten holen“ führt zum Umzug (Synchronisieren oder Sicherung, Debugging 29.11.2026)
        self.assertIn("Nein, neu beginnen", html)
        self.assertNotIn("Schritt 0", html)
        self.assertIn('data-klick="einrichtungUeberspringen"', html)

    def test_schritt_1_vorlagen_maskiert(self):
        html = self.karte(1)
        self.assertIn("Schritt 1 von 6", html)
        self.assertIn("Nur Zeiterfassung", html)
        self.assertIn("&lt;b&gt;x&lt;/b&gt;", html)
        self.assertNotIn("Nur Büro", html)                                          # ausgeschaltete Vorlagen erscheinen nicht

    def test_zaehler_ohne_grenze(self):
        """„Nur Zeiterfassung“ hat keine Grenze: Schritt 4 entfällt, die Urlaubstage sind „Schritt 4 von 5“ (Schritt 6 „Seit wann“ seit U5)."""
        self.assertIn("Schritt 4 von 5", self.karte(5, {"ho_modus": "ohne"}))
        self.assertIn("Schritt 5 von 6", self.karte(5))
        self.assertIn("Schritt 6 von 6", self.karte(6))

    def test_zaehler_ohne_vorlagen(self):
        """Weniger als zwei aktive Vorlagen: Schritt 1 entfällt, das Bundesland ist „Schritt 1 von 5“."""
        eine = {"gewaehlt": "", "profile": PROFILE["profile"][:1]}
        self.assertIn("Schritt 1 von 5", self.karte(2, profile=eine))

    def test_felder_je_schritt(self):
        self.assertIn('id="ei-bl"', self.karte(2))
        drei = self.karte(3)
        self.assertIn('id="ei-ws"', drei)
        self.assertIn("Teilzeit mit Stunden je Tag stellst du später unter Einstellungen → Arbeitszeit und Regeln ein.", drei)
        self.assertEqual(drei.count('type="checkbox"'), 5)
        self.assertIn('id="ei-grenze"', self.karte(4))
        self.assertIn('id="ei-ut"', self.karte(5))
        fertig = self.karte(6)                                                     # U5: „Seit wann erfasst du hier?“ ist der letzte Schritt
        self.assertEqual(re.findall(r'type="radio" name="ei-seit" value="(\w+)"( checked)?', fertig), [("heute", " checked"), ("jahresbeginn", "")])
        self.assertNotIn('href="#/einstellungen', fertig)                          # ein Link verließe die Einrichtung vor dem Speichern
        self.assertRegex(fertig, r'data-klick="einrichtungFertig" data-arg="[^"]*startwerte')
        self.assertIn('data-klick="einrichtungFertig"', fertig)
        self.assertIn('id="ei-titel" tabindex="-1"', fertig)                       # Fokus beim Schrittwechsel auf die Überschrift

    def test_kopf_und_knoepfe_wie_sync_einrichten(self):
        """D36 (Rest, 13.12.2026): Kopf und Knopfordnung wie „Synchronisieren einrichten“: Kartentitel, darunter „Schritt n von m“, die Frage als p
        (Titelstufe in --tx, start.css), Zurück und Überspringen als Textknöpfe, der Hauptknopf zuletzt (rechts)."""
        html = self.karte(2)
        self.assertRegex(html, r'<h2 id="ei-kopf">Erster Start</h2><p class="hinweis">Schritt \d von \d</p>\s*<div><p id="ei-titel" tabindex="-1">')
        self.assertNotIn('class="gross" id="ei-titel"', html)
        knoepfe = re.findall(r'<button([^>]*)>([^<]+)</button>', html.rsplit('<div class="knoepfe">', 1)[1])
        self.assertEqual([t for _, t in knoepfe], ["Zurück", "Überspringen", "Weiter"])
        self.assertEqual(['class="leise"' in a for a, _ in knoepfe], [True, True, False])
        self.assertIn('class="prim"', knoepfe[-1][0])
        letzter = self.karte(6).rsplit('<div class="knoepfe">', 1)[1]
        self.assertEqual(re.findall(r'<button[^>]*>([^<]+)</button>', letzter), ["Zurück", "Überspringen", "Fertig"])
        css = "".join(lesen("seiten/start.css").split())
        self.assertIn("#einrichtung#ei-titel{display:block;width:fit-content;margin:var(--a-3)0var(--a-1);font-size:var(--schrift-10);font-weight:600;color:var(--tx)", css)
        self.assertIn("#einrichtung>.knoepfe{justify-content:var(--karte-knoepfe-lage,normal)}", css)
        self.assertIn("#einrichtung>.knoepfe>.prim{flex:var(--karte-prim-flex,10auto);min-width:var(--karte-prim-min,0)}", css)

    def test_fertig_schreibt_einmal_rueckwirkend(self):
        vorher = VORHER_EINRICHTUNG + """ const F = {"#ei-ut": {value: "28"}, "#ei-fehler": {innerHTML: ""}}; const $ = s => F[s]; const SPUR = [];
api = async (m, p, b) => { SPUR.push([m, p, b]); return m === "PUT" && p === "/konfig" ? {werte: {}} : {}; };
const toast = () => {}; const zeigen = () => {}; const blatt = () => {}; const darstellung = () => {}; const seitenCacheLeeren = () => {}; let DEMO = {};"""
        spur = node("seiten/start.js", "(EINRICHTUNG = {schritt: 5, pr: null, werte: {bundesland: 'BE', wochenstunden: '30,5', arbeitstage: 'Mo,Di'}}, "
                    "einrichtungFertig()).then(() => SPUR.filter(x => x[0] === 'PUT'))", vorher=vorher)
        self.assertEqual(spur, [["PUT", "/konfig", {"werte": {"bundesland": "BE", "wochenstunden": "30,5", "arbeitstage": "Mo,Di", "urlaub_tage": 28},
                                                    "modus": "rueckwirkend"}],
                                ["PUT", "/einrichtung", {"stand": "fertig", "seit": "heute"}]])

    def test_fertig_und_startwerte_speichert_erst(self):
        """U5: „Fertig, dann zu den Startwerten“ schreibt Regeln und Einrichtung und öffnet erst danach Einstellungen › Person und Startwerte."""
        vorher = VORHER_EINRICHTUNG + """ const F = {"#ei-fehler": {innerHTML: ""}}; const $ = s => F[s]; const SPUR = []; globalThis.location = {hash: "#/start"};
api = async (m, p, b) => { SPUR.push([m, p, b, location.hash]); return m === "PUT" && p === "/konfig" ? {werte: {}} : {}; };
const toast = () => {}; const zeigen = () => {}; const blatt = () => {}; const darstellung = () => {}; const seitenCacheLeeren = () => {}; let DEMO = {};"""
        r = node("seiten/start.js", "(EINRICHTUNG = {schritt: 6, pr: null, werte: {}}, einrichtungFertig('startwerte')).then(() => [SPUR.map(x => x[1] + ' ' + x[3]), location.hash])", vorher=vorher)
        self.assertEqual(r, [["/konfig #/start", "/einrichtung #/start", "/demo #/start"], "#/einstellungen/person"])

    def test_fertig_seit_jahresbeginn(self):
        """U5: Die Wahl „Seit Jahresbeginn“ geht nur an PUT /einrichtung, nie als Regel an PUT /konfig."""
        vorher = VORHER_EINRICHTUNG + """ const F = {"#ei-seit": {}, "#ei-seit input:checked": {value: "jahresbeginn"}, "#ei-fehler": {innerHTML: ""}}; const $ = s => F[s]; const SPUR = [];
api = async (m, p, b) => { SPUR.push([m, p, b]); return m === "PUT" && p === "/konfig" ? {werte: {}} : {}; };
const toast = () => {}; const zeigen = () => {}; const blatt = () => {}; const darstellung = () => {}; const seitenCacheLeeren = () => {}; let DEMO = {};"""
        spur = node("seiten/start.js", "(EINRICHTUNG = {schritt: 6, pr: null, werte: {bundesland: 'BE'}}, einrichtungFertig()).then(() => SPUR.filter(x => x[0] === 'PUT'))", vorher=vorher)
        self.assertEqual(spur, [["PUT", "/konfig", {"werte": {"bundesland": "BE"}, "modus": "rueckwirkend"}], ["PUT", "/einrichtung", {"stand": "fertig", "seit": "jahresbeginn"}]])

    def fehler_bei(self, schritt, text, felder=("ei-ut",)):
        """Fertig mit einer Meldung text des Dienstes im Schritt schritt; Rückgabe: Schritt danach, Text im Kasten, Feld des Fehlers, Anfragen."""
        f = ", ".join(f'"#{n}": {{value: "1", id: "{n}"}}' for n in felder)
        vorher = VORHER_EINRICHTUNG + f""" const F = {{{f}, "#ei-fehler": {{innerHTML: ""}}}}; const $ = s => F[s]; const SPUR = []; let FELD = null; const document = {{querySelectorAll: () => []}};
const formFehler = (box, t, {{feld = null}} = {{}}) => {{ box.innerHTML = t; FELD = feld && feld.id; }};
api = async (m, p, b) => {{ SPUR.push([m, p]); const e = new Error({json.dumps(text)}); e.status = 400; throw e; }};"""
        return node("seiten/start.js", f"(EINRICHTUNG = {{schritt: {schritt}, pr: null, werte: {{wochenstunden: '99'}}}}, einrichtungFertig())"
                    ".then(() => [EINRICHTUNG.schritt, F['#ei-fehler'].innerHTML, FELD, SPUR])", vorher=vorher)

    def test_fehler_im_schritt_des_felds(self):
        """Prüfbefund 24.11.2026: „Wochenstunden: …“ stand in Schritt 5 unter den Urlaubstagen. Die Meldung erscheint im Schritt des Felds, das Feld ist markiert."""
        schritt, text, feld, _ = self.fehler_bei(5, "Wochenstunden: zwischen 1 und 60", ("ei-ut", "ei-ws"))
        self.assertEqual((schritt, text, feld), (3, "Wochenstunden: zwischen 1 und 60", "ei-ws"))
        self.assertEqual(self.fehler_bei(5, "HO-Grenze (% der Gesamtzeit): zwischen 1 und 100", ("ei-ut", "ei-grenze"))[::2], [4, "ei-grenze"])
        self.assertEqual(self.fehler_bei(5, "Bundesland unbekannt", ("ei-ut", "ei-bl"))[::2], [2, "ei-bl"])

    def test_fehler_ohne_feld_bleibt_im_schritt(self):
        schritt, text, feld, _ = self.fehler_bei(5, "Urlaub, Gleittage, Kranktage und Kind krank zusammen höchstens 2 Tage")
        self.assertEqual((schritt, feld), (5, None))
        self.assertTrue(text.startswith("Urlaub, Gleittage"))
        self.assertEqual(self.fehler_bei(5, "Urlaubstage pro Jahr: zwischen 0 und 60")[::2], [5, "ei-ut"])

    def test_fehler_bleibt_in_der_karte(self):
        _, html, _, spur = self.fehler_bei(5, "Wochenstunden: zwischen 1 und 60", ("ei-ut", "ei-ws"))
        self.assertIn("zwischen 1 und 60", html)
        self.assertEqual(spur, [["PUT", "/konfig"]])                              # ohne gültige Regeln bleibt die Einrichtung offen

    def test_nur_auf_leerer_app(self):
        js = lesen("seiten/start.js")
        rumpf = block(js, "async function einrichtungHtml(")
        self.assertIn("!DEMO?.leer || DEMO.aktiv", rumpf)
        self.assertIn("einrichtungOffen()", rumpf)                                         # dieselbe Frage wie die Zahl am Symbol (bereiche.js)
        offen = next(z for z in lesen("bausteine/bereiche.js").splitlines() if z.startswith("const einrichtungOffen ="))
        self.assertIn('api("GET", "/einrichtung")', offen)
        self.assertIn("e?.zeigen", offen)
        self.assertIn("dm?.angebot", block(js, "async function seiteStart("))         # Demo-Karte nur, wenn der Dienst sie anbietet (frische Antwort /demo)

    def test_ueberspringen(self):
        rumpf = block(lesen("seiten/start.js"), "async function einrichtungUeberspringen(")
        self.assertIn('api("PUT", "/einrichtung", {stand: "uebersprungen"})', rumpf)
        self.assertNotIn("/konfig", rumpf)

    def test_zustaende(self):
        """Die Namen entstehen in zustaende/start.mjs zum Teil in Schleifen; deshalb aus der Liste der Design-Prüfung (ohne Chrome)."""
        lauf = subprocess.run(["node", os.path.join(PRUEFEN, "pruef_design.mjs"), "--liste"], capture_output=True, text=True, encoding="utf-8", check=True)
        leer = json.loads(lauf.stdout)["phasen"]["leer"]
        for name in (*[f"leer/start-einrichtung-{n}" for n in range(6)], "leer/start-einrichtung-fehler", "leer/start-mit-sync",
                     *[f"leer/start-rundgang-{n}" for n in range(1, 6)]):
            self.assertIn(name, leer)
        self.assertNotIn("leer/start-profilwahl", leer)


@MIT_NODE
class Rundgang(unittest.TestCase):
    """Funktionen 6.2: Blatt mit fünf Seiten, Zurück/Weiter/Beenden; Homeoffice entfällt ohne Homeoffice, abgeschaltete Module erscheinen nicht."""

    def seiten(self, konfig_=None, handy=False):
        """Seiten des Rundgangs [{titel, text}] mit den Regeln konfig_, in der Darstellung Handy oder Web."""
        prog = "\n".join([next(z for z in lesen("grundlage.js").splitlines() if z.startswith("const NAME_START = ")),
                          f"let KONFIG = {json.dumps(konfig_ or {})}; const modulAn = n => !(KONFIG.module_aus || []).includes(n);",
                          f"const document = {{body: {{dataset: {{design: {json.dumps('handy' if handy else 'web')}}}}}}};",
                          "const hoModus = () => KONFIG.ho_modus || 'grenze'; const sym = () => '';",
                          block(lesen("darstellung.js"), "const aufzaehlung"), block(lesen("darstellung.js"), "function rundgangStempeln("), block(lesen("darstellung.js"), "function rundgangSeiten("),
                          "console.log(JSON.stringify(rundgangSeiten()));"])
        lauf = subprocess.run(["node", "-e", prog], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        return json.loads(lauf.stdout)

    def test_fuenf_seiten(self):
        seiten = self.seiten()
        self.assertEqual(len(seiten), 5)
        self.assertTrue(all(2 <= len(re.findall(r"[.!?](\s|$)", s["text"])) <= 3 for s in seiten), seiten)

    def test_ohne_homeoffice(self):
        self.assertEqual(len(self.seiten({"ho_modus": "kein"})), 4)

    def test_abgeschaltete_module(self):
        text = json.dumps(self.seiten({"module_aus": ["abgleich", "stempel"]}), ensure_ascii=False)
        self.assertNotIn("Synchronisierung", text)
        self.assertNotIn("Stempeluhr", text)

    def test_geltende_regeln(self):
        """Auftrag 22.11.2026: Der Rundgang nennt die eigene Grenze und zählt nur eingeschaltete Module auf; „nur“ ohne Quote."""
        text = json.dumps(self.seiten({"ho_grenze": 60, "module_aus": ["gleitzeit", "zutun", "planung", "export"]}), ensure_ascii=False)
        self.assertIn("60 %", text)
        self.assertNotIn("80 %", text)
        for weg in ("Gleitzeit", "was zu tun ist", "planst du", "Export"):
            self.assertNotIn(weg, text)
        self.assertNotIn("Quote", self.seiten({"ho_modus": "nur"})[2]["text"])

    def test_abwesenheit_nur_mit_modul(self):
        """Gegenprüfung 22.11.2026: Seite „Abwesenheit“ nennt Urlaub nur mit Modul Urlaub, Krankheit nur mit Modul Krank (auch bei Planung an)."""
        ohne_urlaub = self.seiten({"module_aus": ["urlaub"]})[3]["text"]
        self.assertNotIn("Urlaub", ohne_urlaub)
        self.assertIn("Krankheit", ohne_urlaub)
        ohne_krank = self.seiten({"module_aus": ["krank", "planung"]})[3]["text"]
        self.assertIn("trägst du Urlaub ein", ohne_krank)
        self.assertNotIn("Krankheit", ohne_krank)
        self.assertNotIn("Unter Abwesenheit", self.seiten({"module_aus": ["urlaub", "krank"]})[3]["text"])

    def test_stempeln_je_darstellung(self):
        """Endprüfung 23.11.2026: Die Stempel-Taste gibt es nur am Handy; am Rechner stempelt man mit Kommen und Gehen in der Karte Heute."""
        rechner, handy = self.seiten()[0], self.seiten(handy=True)[0]
        self.assertNotIn("Stempel-Taste", rechner["titel"] + rechner["text"])
        self.assertIn("Kommen", rechner["text"])
        self.assertIn("Stempel-Taste", handy["text"])
        self.assertIn("Heute eintragen", self.seiten({"module_aus": ["stempel"]})[0]["text"])

    def test_neue_version_2911(self):
        """Auftrag 29.11.2026 (P21): Rundgang nennt die zwei Ampeln (nur mit Grenze), „Für diesen Tag eintragen“, „Heute“ oben, die Lupe und das Freizeitkonto (nur mit Modul)."""
        seiten = self.seiten()
        self.assertIn("zwei Ampeln", seiten[0]["text"])
        self.assertIn("Für diesen Tag eintragen", seiten[1]["text"])
        self.assertIn("„Heute“ oben", seiten[1]["text"])
        self.assertIn("Freizeitkonto", seiten[3]["text"])
        self.assertIn("Lupe", seiten[-1]["text"])
        self.assertNotIn("Ampel", json.dumps(self.seiten({"ho_modus": "ohne"}), ensure_ascii=False))
        self.assertNotIn("Freizeitkonto", self.seiten({"module_aus": ["freizeit"]})[3]["text"])

    def test_hilfe_kurz_wiki_ausfuehrlich(self):
        """Endprüfung 23.11.2026: Die letzte Seite sagt nicht, die Hilfe erkläre alles ausführlich (sie ist kurz, das Ausführliche steht im Wiki)."""
        text = self.seiten()[-1]["text"]
        self.assertNotIn("ausführlich", text)
        self.assertIn("Wiki", text)

    def test_angebot_ohne_feste_zahl(self):
        """Endprüfung 23.11.2026: Ohne Homeoffice hat der Rundgang vier Seiten, das Angebot nennt darum keine feste Zahl."""
        self.assertNotIn("In fünf kurzen Seiten", block(lesen("seiten/start.js"), "function rundgangAngebot("))

    def test_blatt_und_merker(self):
        js = lesen("darstellung.js")
        self.assertIn("rundgangBlatt(", block(js, "function rundgang("))                 # dasselbe Blatt wie „Neu in dieser Version“
        for teil in ("Zurück", "Beenden", 'kl("blattZu")'):
            self.assertIn(teil, block(js, "function rundgangBlatt("))
        self.assertNotIn("ho_rundgang", js)                                    # Merker wurde nie gelesen; der Rundgang geht jederzeit aus der Hilfe
        for name in ("rundgangStart", "rundgang", "einrichtungWeiter", "einrichtungZurueck", "einrichtungFertig", "einrichtungUeberspringen"):
            self.assertRegex(lesen("anlauf.js"), rf"const AKTIONEN = \{{[^}}]*\b{name}\b")


NICHT_EINGERICHTET = {"plattform": "desktop", "fern": False, "ziel": {"eingerichtet": False, "art": ""}, "server": "", "freigabe": False, "github": None,
                      "passwort": False, "letzter": None, "ordner": "", "konflikte": []}
VORHER_SYNC = "const syncEingerichtet = s => !!(s.ziel?.eingerichtet || s.server || s.freigabe || s.github); let PERSON = '', DEMO = null;" + "\n".join(grundlage_konstanten())


@MIT_NODE
class SyncGefuehrt(unittest.TestCase):
    """M6 (Sammlung 6.7): Wer noch nichts eingerichtet hat, wird in vier Schritten geführt (Speicherort, Angaben, Sync-Passwort, erster Lauf);
    nur Wege, die die Fassung kann. Eingerichtete sehen die heutigen Karten."""

    def lauf(self, aufruf, stand=None, konfig_=None):
        """Führt den Aufruf in sync.js mit dem gegebenen Sync-Stand aus und liefert das Ergebnis."""
        return node("seiten/sync.js", f"(() => {{ const s = {json.dumps({**NICHT_EINGERICHTET, **(stand or {})})}; return {aufruf}; }})()",
                    konfig=konfig_, vorher=VORHER_SYNC)

    def test_demo_hinweis_gleich_beim_oeffnen(self):
        """Abnahme 30.11.2026 (Sync 5): Im Demo-Modus sagt schon der Leerzustand und jeder Schritt, dass nichts synchronisiert wird."""
        for aufruf in ("syncEinrichtenKarte(s)", "(SYNC_SCHRITT = 1, syncEinrichtenKarte(s))"):
            self.assertIn("Im Demo-Modus wird nichts synchronisiert", self.lauf(f"(DEMO = {{aktiv: true}}, {aufruf})"), aufruf)
            self.assertNotIn("Demo-Modus", self.lauf(f"(DEMO = null, {aufruf})"), aufruf)

    def test_nur_lokale_fassungen_ohne_einrichtung(self):
        self.assertTrue(self.lauf("syncFuehren(s)"))
        self.assertTrue(self.lauf("syncFuehren(s)", {"plattform": "android"}))
        for anders in ({"plattform": "server"}, {"plattform": "browser"}, {"fern": True}, {"server": "https://zeit.example.org"},
                       {"letzter": {"ok": True, "zeit": "2026-11-18T10:00:00"}}):
            self.assertFalse(self.lauf("syncFuehren(s)", anders), anders)

    def test_leerzustand(self):
        html = self.lauf("syncEinrichtenKarte(s)")
        self.assertIn("Noch kein Gerät verbunden.", html)
        self.assertIn('data-klick="syncEinrichten"', html)

    def test_schritt_1_nur_wege_der_fassung(self):
        html = self.lauf("(SYNC_SCHRITT = 1, syncEinrichtenKarte(s))")
        self.assertIn("Schritt 1 von 4", html)
        self.assertIn('id="sync-schritt-titel" tabindex="-1"', html)
        # D36: Kopf wie bei „Erster Start“: Kartentitel = Name des Assistenten, darunter der Zähler, dann die Frage als Titelstufe
        self.assertIn('<h2>Synchronisieren einrichten</h2><p class="hinweis">Schritt 1 von 4</p>', html)
        self.assertIn('<p id="sync-schritt-titel" tabindex="-1">', html)
        self.assertRegex(html, r'<button class="leise"[^>]*syncAbbrechen[^>]*>Abbrechen</button>')   # Nebenweg ohne Gewicht wie „Überspringen“
        for weg in ("ordner", "server", "github", "koppeln", "freigabe"):
            self.assertIn(f'data-arg="[&quot;{weg}&quot;]"', html)
        ohne = self.lauf("(SYNC_SCHRITT = 1, syncEinrichtenKarte(s))", konfig_={"module_aus": ["github", "koppeln"]})
        self.assertNotIn("&quot;github&quot;", ohne)
        self.assertNotIn("&quot;koppeln&quot;", ohne)

    def test_schritt_2_angaben_je_weg(self):
        self.assertIn('id="sync-ordner"', self.lauf("(SYNC_SCHRITT = 2, SYNC_WEG = 'ordner', syncEinrichtenKarte(s))"))
        self.assertIn('href="zeiterfassung://ordner"', self.lauf("(SYNC_SCHRITT = 2, SYNC_WEG = 'ordner', syncEinrichtenKarte(s))", {"plattform": "android"}))
        server = self.lauf("(SYNC_SCHRITT = 2, SYNC_WEG = 'server', syncEinrichtenKarte(s))")
        self.assertIn('id="sync-server"', server)
        self.assertIn('id="sync-s-passwort"', server)
        self.assertIn('id="sync-gh-token"', self.lauf("(SYNC_SCHRITT = 2, SYNC_WEG = 'github', syncEinrichtenKarte(s))"))
        koppeln = self.lauf("(SYNC_SCHRITT = 2, SYNC_WEG = 'koppeln', syncEinrichtenKarte(s))")
        self.assertIn('id="sync-code"', koppeln)
        self.assertIn("nur in diesem Netz", koppeln)

    def test_schritt_3_und_4(self):
        self.assertIn('id="sync-pw1"', self.lauf("(SYNC_SCHRITT = 3, SYNC_WEG = 'server', syncEinrichtenKarte(s))"))
        mit_pw = self.lauf("(SYNC_SCHRITT = 3, SYNC_WEG = 'server', syncEinrichtenKarte(s))", {"passwort": True})
        self.assertIn("Schritt 4 von 4", mit_pw)                                    # Passwort schon da: Schritt 3 entfällt
        vier = self.lauf("(SYNC_SCHRITT = 4, SYNC_WEG = 'server', syncEinrichtenKarte(s))", {"passwort": True, "server": "https://zeit.example.org"})
        self.assertIn('data-klick="syncJetzt"', vier)
        self.assertIn('data-klick="syncFertig"', vier)
        for schritt in (2, 3, 4):
            self.assertRegex(self.lauf(f"(SYNC_SCHRITT = {schritt}, SYNC_WEG = 'server', syncEinrichtenKarte(s))"),
                             r'<button class="leise" data-klick="syncZurueck">Zurück</button>')   # wie „Erster Start“: Textknopf

    def test_karte_fuehrt_vor_den_heutigen_karten(self):
        karte = block(lesen("darstellung.js"), "async function syncKarte(")
        self.assertLess(karte.index("syncFuehren(s)"), karte.index("Mit anderen Geräten synchronisieren</h2>\n"))

    def test_zustaende(self):
        mjs = zustaende("sync.mjs")
        self.assertIn('"leer/sync-noch-kein-geraet"', mjs)
        self.assertIn("leer/sync-einrichten-", mjs)


class DemoAngebotFrisch(unittest.TestCase):
    """Abnahme 30.11.2026: Die Karte „Erst einmal ausprobieren?“ blieb nach dem ersten Eintrag bis zum Neuladen stehen, weil DEMO nur einmal je
    Start geladen wurde. Die Übersicht fragt /demo bei jedem Zeichnen mit (parallel, ohne DEMO je auf null zu setzen); der Zustand
    leer/start-erster-eintrag der Design-Prüfung belegt es im Browser."""

    def test_uebersicht_fragt_demo_bei_jedem_zeichnen(self):
        start = block(lesen("seiten/start.js"), "async function seiteStart(")
        alle = start[:start.index("]);")]
        self.assertIn('api("GET", "/demo").catch(() => DEMO)', alle)
        self.assertRegex(start, r"\bDEMO = dm\b")
        self.assertLess(start.index("DEMO = dm"), start.index("einrichtungHtml()"))
        self.assertIn("if (mein !== zeigenZaehler) return", start)              # eine überholte Anforderung überschreibt DEMO nicht
        self.assertIn("const angebot = dm?.angebot", start)                       # die Karte liest die eigene Antwort, nicht das globale DEMO

    def test_zustand_in_der_design_pruefung(self):
        self.assertIn('"leer/start-erster-eintrag"', zustaende("start.mjs"))


if __name__ == "__main__":
    unittest.main()
