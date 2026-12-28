# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Oberfläche Runde 2.4, Bereich Zeit: Monats-Raster (M1), Tag-Blatt mit den Karten „Art des Tages“ und „Zeiten“, Auffüllung bei
„Krank im Dienst“, Gleitzeit-Verlauf, Rückgängig-Leiste mit Strg+Z, Leerzustand und Bewertung „An der 80-%-Grenze“.

Die reinen HTML-Bauer laufen in Node mit erfundenen Antworten (nur Anzeige, keine Datenbank); was am DOM hängt, prüfen Ausschnitte des Quelltexts."""
import json
import os
import re
import shutil
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import TAGFORMULAR_TEILE, block, lesen, tagformular  # noqa: E402
from test_ui_abwesenheit import ZEIT_HELFER, _helfer  # noqa: E402
from daten import konfig  # noqa: E402
from kern import regeln  # noqa: E402
from tests.testhilfen import node_json  # noqa: E402

TAGBLATT = "bausteine/tagblatt.js"
STUBS = "const saldoKlasse = m => m < 0 ? 'minus' : (m > 0 ? 'plus' : ''); const minuten = t => 0; const uhrText = z => '';"
# Grenzen der Tagesrechnung aus der Grundlage (für freigabeNoetig), aus dem Quelltext übernommen, nicht nachgebaut
STUBS += "\n" + "\n".join(z for z in lesen("darstellung.js").splitlines() if z.startswith(("const KAPPZEIT_AB =", "const REGELZEIT_VORGABE =", "const TAGESGRENZE_VORGABE =", "const kappRegeln =")))
MIT_TAGBLATT = STUBS + "\n" + lesen(TAGBLATT)
TAG_BEARBEITEN_ZEILEN = 176                  # F13: höchstens so viele Zeilen in tagBearbeiten nach dem Aufteilen (vorher 249, danach 172; 176 seit der Prüfung auf Seitenwechsel beim Speichern)


def node(seite: str, aufruf: str, konfig: dict = None, vorher: str = "") -> object:
    """Wie test_ui_abwesenheit.node (Helfer der Grundlage, dauer.js, die Seite), aber ohne API und mit dem Programm über stdin:
    Mit dem ganzen Tag-Blatt wäre die Befehlszeile unter Windows zu lang. Rückgabe: Ergebnis von aufruf als JSON."""
    prog = "\n".join([f"let KONFIG = {json.dumps({'ho_grenze': 80, 'ho_modus': 'grenze', **(konfig or {})})};",
                      "const window = globalThis; const hoModus = () => KONFIG.ho_modus; const einOrt = () => ({kein: 'dst', nur: 'ho'})[hoModus()] || '';",
                      "const sym = n => '';", _helfer(), lesen("bausteine/dauer.js"), vorher, lesen(seite),
                      f"(async () => console.log(JSON.stringify(await ({aufruf}))))();"])
    return node_json(prog)


def tag(datum: str, **mehr) -> dict:
    """Ein Tag wie in /api/monat und /api/woche (leer, Arbeitstag mit 08:00 Soll); mehr ersetzt Felder."""
    return {"datum": datum, "tag": int(datum[8:]), "wt": "Mo", "frei": False, "soll": True, "soll_zeit": "08:00", "tagessoll_zeit": "08:00", "ho": "", "dst": "", "art": "", "notiz": "",
            "feiertag": "", "ist_min": 0, "aufgefuellt": "", "aufgefuellt_min": 0, "ist_soll_min": 0, "soll_konto_min": 480,
            "saldo_konto_min": -480, "kommen": "", "gehen": "", "pause": "", "attest": "", "konto": 0, "freigabe": 0, **mehr}


def monat_antwort(tage: list) -> dict:
    """Antwort von /api/monat für November 2026 mit den gegebenen Tagen."""
    return {"jahr": 2026, "monat": 11, "name": "November", "tage": tage}


class TagblattGeschnitten(unittest.TestCase):
    """Fund F13: tagBearbeiten war 249 Zeilen lang (Formular-HTML, Blockliste, Rechnen, Senden in einer Funktion). Das HTML und die Blockliste
    stehen jetzt in eigenen, benannten Funktionen; tagBearbeiten bindet sie nur noch zusammen."""

    def test_teile_stehen_einzeln(self):
        tb = lesen(TAGBLATT)
        for kopf in TAGFORMULAR_TEILE:
            self.assertEqual(tb.count(kopf), 1, kopf)
        self.assertIn("function tagFormularHtml(z, datum, ziel, nachtrag) {", tb)
        self.assertIn("function blocklisteBinden($, w, datum, kg, geaendert) {", tb)

    def test_html_ohne_ereignisse(self):
        # das HTML ist rein: kein Zugriff aufs Dokument, keine Ereignisse, kein Dienst
        html = block(lesen(TAGBLATT), "function tagFormularHtml(")
        for verboten in ("$(", "querySelector", "onclick", "onblur", "addEventListener", "api("):
            self.assertNotIn(verboten, html)

    def test_tag_bearbeiten_kurz(self):
        tb = block(lesen(TAGBLATT), "async function tagBearbeiten(")
        self.assertLessEqual(tb.count("\n"), TAG_BEARBEITEN_ZEILEN)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class MonatRaster(unittest.TestCase):
    """M1: Tag als Knopf mit Tönung je Art und Buchstabe (nie nur Farbe), Legende, Stunden im Zeitformat."""

    def raster(self, tage, konfig_=None):
        """Liefert das HTML des Monatsrasters für die Tage."""
        return node("seiten/monat.js", f"rasterHtml({json.dumps(monat_antwort(tage))}, '2026-11-03')", konfig=konfig_, vorher=MIT_TAGBLATT)

    def test_jede_art_mit_buchstabe(self):
        """Jede Art des Kerns hat einen Buchstaben; ohne ihn sähe ein Tag nur über die Farbe anders aus."""
        js = lesen("seiten/monat.js")
        art_k = block(js, "const ART_K = {")
        for art in set(regeln.ARTEN) - {""}:
            self.assertRegex(art_k, rf"\b{art}: \"[A-Z]{{1,2}}\"", art)

    def test_raster_klasse_und_buchstabe(self):
        html = self.raster([tag("2026-11-02", ho="08:00", ist_min=480, ist_soll_min=480), tag("2026-11-03", art="urlaub", soll_konto_min=0),
                            tag("2026-11-04", ho="04:00", dst="04:00", ist_min=480, ist_soll_min=480), tag("2026-11-05", art="krank_dienst", dst="03:00",
                                                                                                        ist_min=180, aufgefuellt="05:00", aufgefuellt_min=300, ist_soll_min=480)])
        self.assertIn('class="kz t-ho"', html)
        self.assertRegex(html, r'class="kz t-urlaub heute" data-d="2026-11-03"')
        self.assertIn('<small class="art-k" aria-hidden="true">U</small>', html)
        self.assertIn('<small class="art-k" aria-hidden="true">H/B</small>', html)              # gemischter Tag zählt als Büro, beide Buchstaben
        self.assertIn('class="kz t-ds"', html)
        self.assertIn('<small class="art-k" aria-hidden="true">B</small>', html)              # Krank im Dienst mit Büro-Zeit: färbt als Büro
        self.assertIn("<small>08:00</small>", html)                                             # Stunden mit Auffüllung (ist_soll_min)
        self.assertIn('data-d="2026-11-02"', html)
        self.assertRegex(html, r'aria-label="Mo 3\. November, heute: Erholungsurlaub"')
        self.assertIn('class="legende"', html)
        self.assertIn("<b>U</b> Erholungsurlaub", html)

    def test_stunden_im_zeitformat(self):
        html = self.raster([tag("2026-11-02", ho="7,50", ist_min=450, ist_soll_min=450)], {"zeitformat": "dezimal"})
        self.assertIn("<small>7,50</small>", html)

    def test_tastatur_pfeile_und_enter(self):
        """Enter und Leertaste öffnen einen Tag (TIPPBAR, beschriften); Pfeile bewegen den Fokus im Raster, bevor sie den Monat blättern."""
        self.assertIn(".kz[data-d]", block(lesen("darstellung.js"), "const TIPPBAR ="))
        js = lesen(TAGBLATT)
        self.assertIn('const RASTER_SCHRITT = {"ArrowLeft": -1, "ArrowRight": 1, "ArrowUp": -7, "ArrowDown": 7};', js)
        taste = block(js, "function rasterTaste(")
        for teil in ("RASTER_SCHRITT[e.key]", ".focus()", "e.preventDefault()"):
            self.assertIn(teil, taste)
        anlauf = lesen("anlauf.js")
        self.assertLess(anlauf.index("if (rasterTaste(e)) return;"), anlauf.index("if (zeitTaste(e)) return;"))

    def test_schalter_raster_liste(self):
        monat = block(lesen("app.js"), "async function seiteMonat()")
        self.assertIn('segHtml([["kalender", "Raster"], ["liste", "Liste"]], ansicht', monat)        # Baustein seit 25.11.2026: Raster vor Liste
        self.assertNotIn('"Kalender"]', monat)
        self.assertIn('ansicht === "kalender" ? raster : liste', monat)
        self.assertIn('ansicht === "kalender" ? rasterHtml({...m, tage}, heuteIso)', block(lesen("app.js"), "function monatLive("))   # mit der laufenden Uhr (Auftrag 14.12.2026)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class MonatWerte(unittest.TestCase):
    """Tageszeile, Auffüllung und Bewertung im Monat nur aus Feldern des Kerns."""

    def test_keine_eigene_liste_abwesender_arten(self):
        js = lesen("app.js")
        self.assertNotIn("ABWESEND", js)
        self.assertIn("tagZeileHtml(z, heuteIso, saldoKlasse, false, true)", block(js, "function monatListeHtml("))   # Tageszeile der Woche, rechts das Soll (25.11.2026)
        self.assertIn("z.soll_konto_min > 0", block(js, "function tagZeileHtml("))
        self.assertIn("zeitText(z.ist_soll_min)", block(js, "function tagZeileHtml("))

    def test_bewertung_an_der_grenze(self):
        werte = node("seiten/monat.js", "[monatBewertung({quote: 80, an_grenze: true}, false), monatBewertung({quote: 81, an_grenze: false}, true), "
                     "monatBewertung({quote: 50, an_grenze: false}, false), monatBewertung({quote: null}, false)]", vorher=MIT_TAGBLATT)
        self.assertEqual(werte, ["An der 80-%-Grenze", "Über der 80-%-Grenze", "Unter der 80-%-Grenze", "Noch keine Zeiten"])

    def test_auffuellung_nur_ueber_null(self):
        werte = node("seiten/monat.js", "[auffuellZeile({summe: {aufgefuellt_min: 300}, text: {aufgefuellt: '05:00'}}), "
                     "auffuellZeile({summe: {aufgefuellt_min: 0}, text: {aufgefuellt: '00:00'}})]", vorher=MIT_TAGBLATT)
        self.assertEqual(werte, ["<br>davon Krank im Dienst aufgefüllt 05:00", ""])


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class Schnellwahl(unittest.TestCase):
    """Karte „Art des Tages“ (Entscheidung 26.11.2026): Knöpfe Homeoffice, Büro, Krank (nur, was Profil und Module kennen) und „Mehr“, das nur das
    Auswahlfeld mit allen Arten aufklappt. Ein Tipp belegt das Formular vor und speichert nichts; gespeichert wird nur mit „Speichern“."""

    def knoepfe(self, konfig_=None, offen="false"):
        """Liefert die Schnellwahl-Knöpfe und ihr HTML."""
        html = node(TAGBLATT, f"schnellwahlHtml({offen})", konfig=konfig_, vorher=STUBS)
        return re.findall(r'data-schnell="(\w+)"', html), html

    def test_drei_knoepfe_und_mehr(self):
        arten, html = self.knoepfe()
        self.assertEqual(arten, ["ho", "dst", "krank", "mehr"])
        self.assertIn('class="schnellwahl" role="group" aria-label="Art wählen"', html)
        self.assertIn('data-schnell="mehr" aria-expanded="false" aria-controls="e-mehr">Mehr</button>', html)
        self.assertIn('aria-expanded="true"', self.knoepfe(offen="true")[1])
        self.assertEqual(html.count('aria-pressed="false"'), 3)                                  # Homeoffice, Büro, Krank melden ihren Zustand

    def test_nur_was_profil_und_module_kennen(self):
        self.assertEqual(self.knoepfe({"ho_modus": "kein", "module_aus": ["krank"]})[0], ["dst", "mehr"])
        self.assertEqual(self.knoepfe({"ho_modus": "nur"})[0], ["ho", "krank", "mehr"])

    def werte(self, aufrufe, konfig_=None):
        """Liefert die Ergebnisse der Aufrufe im Tagesblatt."""
        return node(TAGBLATT, "[" + ", ".join(aufrufe) + "]", konfig=konfig_, vorher=STUBS)

    def test_ort_mit_tagessoll(self):
        # Teilzeit: Soll des Tages 07:30 (soll_konto_min 450); ohne Soll (freier Tag, Elternzeit) bleiben die Stunden leer
        werte = self.werte(["schnellVorbelegung('ho', {ho: '', dst: ''}, 450, '')", "schnellVorbelegung('dst', {ho: '', dst: ''}, 480, '')",
                            "schnellVorbelegung('ho', {ho: '', dst: ''}, 0, '')", "schnellVorbelegung('dst', {ho: '', dst: ''}, undefined, '')"])
        self.assertEqual(werte, [{"ho": "07:30", "dst": "", "art": ""}, {"ho": "", "dst": "08:00", "art": ""},
                                 {"ho": "", "dst": "", "art": ""}, {"ho": "", "dst": "", "art": ""}])

    def test_vorhandene_zeit_bleibt(self):
        # Stunden nur an einem Ort wechseln den Ort, ein gemischter Tag und Kommen–Gehen bleiben, wie sie sind (die Tagesrechnung folgt dem Ort)
        werte = self.werte(["schnellVorbelegung('dst', {ho: '06:00', dst: ''}, 480, '')", "schnellVorbelegung('ho', {ho: '06:00', dst: ''}, 480, '')",
                            "schnellVorbelegung('ho', {ho: '03:00', dst: '04:00'}, 480, '')",
                            "schnellVorbelegung('dst', {ho: '05:00', dst: '', uhr: true}, 480, '')"])
        self.assertEqual(werte, [{"ho": "", "dst": "06:00", "art": ""}, {"ho": "06:00", "dst": "", "art": ""},
                                 {"ho": "03:00", "dst": "04:00", "art": ""}, {"ho": "05:00", "dst": "", "art": ""}])

    def test_krank_ganzer_tag(self):
        werte = self.werte(["schnellVorbelegung('krank', {ho: '08:00', dst: ''}, 480, '')", "schnellVorbelegung('krank', {ho: '', dst: ''}, 480, '2026-11-20')"])
        self.assertEqual(werte, [{"ho": "", "dst": "", "art": "krank", "uhrLeeren": True}, {"ho": "", "dst": "", "art": "krank_attest", "uhrLeeren": True}])

    def test_gewaehlter_knopf(self):
        werte = self.werte(["schnellGewaehlt('krank', 'ho')", "schnellGewaehlt('krank_attest', '')", "schnellGewaehlt('', 'dst')",
                            "schnellGewaehlt('urlaub', 'ho')", "schnellGewaehlt('', '')"])
        self.assertEqual(werte, ["krank", "krank", "dst", "", ""])

    def test_mehr_offen_nur_mit_anderer_art(self):
        werte = self.werte(["mehrOffen('')", "mehrOffen('krank')", "mehrOffen('krank_attest')", "mehrOffen('urlaub')", "mehrOffen('gleittag')",
                            "mehrOffen('krank_dienst')"])
        self.assertEqual(werte, [False, False, False, True, True, True])

    def test_tipp_speichert_nicht(self):
        tb = block(lesen(TAGBLATT), "async function tagBearbeiten(")
        wahl = block(tb, "  const schnellWaehlen =")
        for verboten in ("senden(", "api(", "blattZu("):
            self.assertNotIn(verboten, wahl)
        self.assertNotIn("schnellEintrag", lesen(TAGBLATT))                                       # das Sofort-Speichern gibt es nicht mehr
        self.assertNotIn("schnellText", lesen(TAGBLATT))

    def test_freigabe_nur_wenn_noetig(self):
        # ab 26.11.2026 die Tagesgrenze der Regeln (ab Werk 10:00), davor 10 Stunden; abgeschaltet nur, wenn schon gesetzt
        werte = self.werte(["freigabeNoetig('2026-11-26', 600, false)", "freigabeNoetig('2026-11-26', 599, false)",
                            "freigabeNoetig('2026-11-26', 0, true)", "freigabeNoetig('2026-11-25', 600, false)", "freigabeNoetig('2026-11-25', 599, false)"])
        self.assertEqual(werte, [True, False, True, True, False])
        self.assertEqual(self.werte(["freigabeNoetig('2027-01-04', 540, false)", "freigabeNoetig('2027-01-04', 539, false)"], {"tagesgrenze_min": 540}), [True, False])
        self.assertEqual(self.werte(["freigabeNoetig('2027-01-04', 900, false)", "freigabeNoetig('2027-01-04', 900, true)"], {"tagesgrenze_an": False}), [False, True])

    def test_freigabe_text_nennt_die_grenze(self):
        # der Haken heißt nach der Tagesgrenze der Regeln; ab Werk und vor KAPPZEIT_AB wie überall „Über 10 Stunden freigegeben“, abgeschaltet ebenso
        self.assertEqual(self.werte(["freigabeText('2026-11-26')", "freigabeText('2026-11-25')"]), ["Über 10 Stunden freigegeben"] * 2)
        self.assertEqual(self.werte(["freigabeText('2027-01-04')"], {"tagesgrenze_min": 720}), ["Über 12 Stunden freigegeben"])
        self.assertEqual(self.werte(["freigabeText('2027-01-04')"], {"tagesgrenze_min": 570}), ["Über 9:30 Stunden freigegeben"])
        self.assertEqual(self.werte(["freigabeText('2027-01-04')"], {"tagesgrenze_an": False}), ["Über 10 Stunden freigegeben"])
        self.assertNotIn("Über 10 Stunden freigegeben", tagformular())                                         # Beschriftung und Name für Screenreader aus freigabeText

    def test_aufklapper_wie_ueberall(self):
        # Einheitlichkeit 26.11.2026: Tages- und Einzelerfassung nutzen den gemeinsamen Aufklapper details.auf, keinen eigenen Stil
        tb = lesen(TAGBLATT)
        self.assertNotIn('class="vb', tb)
        self.assertEqual(tb.count('<details class="auf'), 2)

    def test_jedes_label_kennt_sein_feld(self):
        # jedes Feld im Tag-Blatt hat ein verknüpftes Label; die Ortswahl ist eine Gruppe und nimmt ihr Label über aria-labelledby
        tb = tagformular()
        ohne = [l for l in re.findall(r"<label[^>]*>", tb) if "for=" not in l]
        self.assertEqual(ohne, ['<label id="e-ort-titel">'])
        self.assertIn('beschriftet: "e-ort-titel"', tb)

    def test_zwei_karten(self):
        tb = tagformular()
        for teil in ('<h4 id="e-art-titel">Art des Tages</h4>', '<h4 id="e-zeiten-titel">Zeiten</h4>', '<details class="auf e-tages" open><summary>Tageserfassung</summary>',
                     "<summary>Einzelerfassung</summary>", '<div id="e-mehr"', '<label for="e-art">Weitere Arten</label><select id="e-art">',
                     '<label for="e-notiz">Notiz</label><input id="e-notiz"', 'id="frei-zeile"'):
            self.assertIn(teil, tb)
        self.assertNotIn("Einzelheiten", lesen(TAGBLATT))
        zeiten = tb.index('id="e-zeiten-titel"')
        self.assertLess(tb.index("${schnellwahlHtml("), tb.index('<div id="e-mehr"'))
        self.assertLess(tb.index('<select id="e-art">'), zeiten)                                  # das Auswahlfeld steht in der Karte „Art des Tages“
        self.assertLess(tb.index('id="e-art-titel"'), tb.index('id="attest-zeile"'))
        self.assertLess(tb.index('id="konto-zeile"'), zeiten)
        self.assertLess(zeiten, tb.index("<summary>Tageserfassung</summary>"))
        self.assertLess(tb.index("<summary>Tageserfassung</summary>"), tb.index("<summary>Einzelerfassung</summary>"))
        self.assertLess(tb.index("<summary>Einzelerfassung</summary>"), tb.index('id="frei-zeile"'))
        self.assertLess(tb.index('id="frei-zeile"'), tb.index('id="e-notiz"'))

    def test_fehler_oeffnet_den_aufklapper(self):
        tb = block(lesen(TAGBLATT), "async function tagBearbeiten(")
        senden = block(tb, "  const senden = async")
        self.assertIn('formFehler($("#e-fehler"), e.message', senden)                                # Fehler im Formular, die Eingaben bleiben stehen
        self.assertIn("fehlerZeigen(e.message)", senden)
        self.assertIn('closest("details")', block(tb, "  const fehlerZeigen ="))
        self.assertNotIn("q-ho", tb)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class KrankImDienst(unittest.TestCase):
    """Fester Satz bei „Krank im Dienst“ und Wert der Auffüllung."""

    def test_formular(self):
        tb = lesen(TAGBLATT)
        for teil in ("Die fehlende Zeit bis zur Sollzeit des Tages füllt die App auf. Für die Quote zählt nur die gearbeitete Zeit.",
                     "${KD_AUFGEFUELLT} ${esc(z.aufgefuellt)} Std."):   # Wortwahl wie in Zeile und Kachel (Fund 05.12.2026)
            self.assertIn(teil, tb)

    def test_zeile_mit_auffuellung(self):
        html = node(TAGBLATT, "tagZeileHtml(" + json.dumps(tag("2026-11-02", art="krank_dienst", dst="03:00", ist="03:00",
                                                                              notiz="Kurs", aufgefuellt="05:00", aufgefuellt_min=300)) + ", '', saldoKlasse)", vorher=STUBS)
        self.assertIn('<div class="info">Kurs</div><div class="info kd-aufgefuellt">Krank im Dienst aufgefüllt 05:00</div>', html)   # eigene Zeile (Fund 05.12.2026)
        self.assertNotIn("vermerk", html)

    def test_tageskarte_mit_auffuellung(self):
        """U3a: Ist und Saldo der Tageskarte aus ist_soll_min; aufgefüllte Zeit zählt für Soll und Ist."""
        t = tag("2026-11-02", art="krank_dienst", dst="03:00", ist_min=180, aufgefuellt="05:00", aufgefuellt_min=300, ist_soll_min=480, soll_min=480, arbeit_min=480)
        html = node(TAGBLATT, "tagKarteHtml(" + json.dumps(t) + ", saldoKlasse, 'Heute')", vorher=STUBS)
        self.assertIn("<span>Ist</span><b>08:00</b>", html)
        self.assertIn(">00:00</b>", html)
        self.assertIn("davon Krank im Dienst aufgefüllt 05:00", html)

    def test_tageskarte_vor_dem_erfassungsbeginn(self):
        """Abnahme 16.12.2026: Ein Arbeitstag vor dem Beginn (vor_konto) heißt „Vor dem Erfassungsbeginn“, nicht „Freier Tag“; das Wochenende davor bleibt frei."""
        leer = dict(soll=False, soll_zeit="", soll_min=0, arbeit_min=0, vor_konto=True)
        werktag = node(TAGBLATT, "tagKarteHtml(" + json.dumps(tag("2026-12-15", **leer)) + ", saldoKlasse, 'Dienstag')", vorher=STUBS)
        self.assertIn("<span>Vor dem Erfassungsbeginn</span><b>kein Soll</b>", werktag)
        sonntag = node(TAGBLATT, "tagKarteHtml(" + json.dumps(tag("2026-12-13", frei=True, **leer)) + ", saldoKlasse, 'Sonntag')", vorher=STUBS)
        self.assertIn("<span>Freier Tag</span><b>kein Soll</b>", sonntag)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class GleitzeitVerlauf(unittest.TestCase):
    """Karte unter dem Gleitzeit-Konto: SVG aria-hidden, Satz in .sr, Grenzen gestrichelt mit Text, Werte als Tabelle (U11)."""
    PUNKTE = [{"datum": "2026-01-12", "saldo_min": -180}, {"datum": "2026-06-05", "saldo_min": 1200}, {"datum": "2026-11-20", "saldo_min": 750}]

    def karte(self, punkte, plus=2400, minus=600, konfig_=None, jahr=2026):
        """Liefert das HTML des Gleitzeit-Verlaufs für die Punkte."""
        v = {"jahr": jahr, "punkte": punkte, "plus_min": plus, "minus_min": minus}
        return node("bausteine/gleitzeit_verlauf.js", f"gleitzeitVerlaufHtml({json.dumps(v)})", konfig=konfig_, vorher=STUBS + ZEIT_HELFER)

    def test_kw_texte_stossen_nicht_aneinander(self):
        """30.11.2026 (Schätzung: „KW 51“ am rechten Rand nach innen ausgerichtet berührte „KW 41“ bei 360 Einheiten und 130 % bzw. 480 und 200 %):
        In jeder Zeile der KW-Achse liegen die Texte bei jeder Breite und Schrift mit Lücke nebeneinander und ganz im Bild, auch im Jahr mit KW 53.
        „KW 1“ prüft die Oberfläche nach dem Einfügen mit echter Breite (gzTexteEntzerren), weil erst das CSS seine Zeile festlegt."""
        em, luecke = node("bausteine/gleitzeit_verlauf.js", "[GZ_ZEICHEN_EM, GZ_LUECKE]", vorher=STUBS + ZEIT_HELFER)
        for jahr in (2026, 2027):
            v = {"jahr": jahr, "punkte": self.PUNKTE, "plus_min": 2400, "minus_min": 600}
            for breite in (360, 480, 600, 900):
                for schrift in (11, 12, 15.6, 24):
                    with self.subTest(jahr=jahr, breite=breite, schrift=schrift):
                        bild = node("bausteine/gleitzeit_verlauf.js", f"gzBildSvg({json.dumps(v)}, {breite}, {schrift})", vorher=STUBS + ZEIT_HELFER)
                        zeilen = {}
                        for x, y, anker, text in re.findall(r'<g class="kw[^"]*"><line x1="[\d.]+"[^>]*/><text x="([\d.]+)" y="([\d.]+)" text-anchor="(\w+)">([^<]*)</text>', bild):
                            w, x = len(text) * em * schrift, float(x)
                            l = x if anker == "start" else x - w if anker == "end" else x - w / 2
                            if text != "KW 1":       # „KW 1“ (Klasse erste) rückt am Handy bei großer Schrift per CSS in die zweite Zeile
                                zeilen.setdefault(y, []).append((l, l + w, text))
                        self.assertEqual(len(zeilen), 1)      # D20: eine Zeile, Text nur an den groben Marken (alle 10 KW)
                        self.assertIn(">KW 11</text>", bild)   # Runde 2: entfiel am Handy, obwohl „KW 1“ dort nicht mehr davor steht
                        for b in zeilen.values():
                            self.assertTrue(all(0 <= round(l, 6) and round(r, 6) <= breite for l, r, _ in b), b)   # round: Gleitkomma der Nachrechnung (480.00000000000006)
                            self.assertTrue(all(r + luecke <= l for (_, r, _), (l, _, _) in zip(b, b[1:])), b)

    def test_texte_entzerren_mit_echter_lage(self):
        """Runde 2 (30.11.2026): Nach dem Einfügen fällt ein KW-Text weg, der in seiner sichtbaren Zeile (echte Oberkante) an den vorigen stößt;
        Texte in anderer Zeile (z. B. „KW 1“ am Handy per CSS nach unten gerückt) und ausgeblendete (Breite 0) bleiben unberührt."""
        aufruf = ("(() => { const weg = [], t = (n, l, r, oben) => ({n, getBoundingClientRect: () => ({left: l, right: r, top: oben, width: r - l}),"
                  " remove() { weg.push(n); }});"
                  " const texte = [t('KW 1', 64, 122, 146), t('KW 6', 0, 0, 0), t('KW 11', 82, 154, 133), t('KW 21', 139, 211, 133), t('KW 41', 250, 322, 133),"
                  " t('KW 51', 300, 360, 133.4)];"
                  " gzTexteEntzerren({querySelectorAll: () => texte}); return weg; })()")
        self.assertEqual(node("bausteine/gleitzeit_verlauf.js", aufruf, vorher=STUBS + ZEIT_HELFER), ["KW 21", "KW 51"])

    def wochen(self, jahr, *tage):
        """Erste Spalte der Tabelle je Punkt als [sichtbarer Text, vorgelesener Text] (ohne bzw. mit den .sr-Teilen, ohne aria-hidden)."""
        html = self.karte([{"datum": d, "saldo_min": 0} for d in tage], jahr=jahr)
        zellen = re.findall(r"<tr><td>(.*?)</td><td>", html.split("<tbody>")[1])
        sichtbar = [re.sub(r"<[^>]+>", "", re.sub(r'<span class="sr">.*?</span>', "", z)) for z in zellen]
        gehoert = [re.sub(r"<[^>]+>", "", re.sub(r'<span aria-hidden="true">.*?</span>', "", z)) for z in zellen]
        return [list(p) for p in zip(sichtbar, gehoert)]

    def test_karte(self):
        html = self.karte(self.PUNKTE)
        self.assertIn('<h2 id="gz-verlauf-titel">Gleitzeit-Verlauf 2026</h2>', html)
        self.assertRegex(html, r'<svg class="gz-verlauf"[^>]*aria-hidden="true"')
        self.assertIn('<p class="sr">Gleitzeit-Konto 2026: Stand +12:30, höchster Stand +20:00 am 05.06.2026, niedrigster Stand −03:00 am 12.01.2026.</p>', html)
        self.assertEqual(html.count('class="grenze"'), 2)
        self.assertIn('stroke-dasharray', html)
        self.assertIn("Grenze +40:00", html)
        self.assertIn("Grenze −10:00", html)
        self.assertIn("<summary>Werte als Tabelle</summary>", html)
        self.assertIn("<th scope=\"col\">Woche</th><th scope=\"col\">Stand</th>", html)
        self.assertRegex(html, r"<td>KW 23.*?</td><td>\+20:00</td>")

    def test_woche_mit_jahr_ueber_den_jahreswechsel(self):
        """ISO-KW Montag bis Sonntag, beide Daten mit Jahr: KW 1 2026 beginnt Mo 29.12.2025; So 27.12.2026 ist KW 52, Do 31.12.2026 (Jahresende) KW 53."""
        self.assertEqual(self.wochen(2026, "2026-01-04", "2026-01-11", "2026-12-27", "2026-12-31"), [
            ["KW 1 · 29.12.2025–04.01.2026", "KW 1, 29.12.2025 bis 04.01.2026"],
            ["KW 2 · 05.01.2026–11.01.2026", "KW 2, 05.01.2026 bis 11.01.2026"],
            ["KW 52 · 21.12.2026–27.12.2026", "KW 52, 21.12.2026 bis 27.12.2026"],
            ["KW 53 · 28.12.2026–03.01.2027", "KW 53, 28.12.2026 bis 03.01.2027"]])

    def test_woche_kw53_und_laufende_woche(self):
        """2020 hat KW 53 (28.12.2020–03.01.2021); So 03.01.2027 gehört zu KW 53 von 2026; laufende Woche (heute Mi 18.11.2026): „bis“ ist der Sonntag."""
        self.assertEqual(self.wochen(2020, "2020-12-31")[0][0], "KW 53 · 28.12.2020–03.01.2021")
        self.assertEqual(self.wochen(2027, "2027-01-03")[0][0], "KW 53 · 28.12.2026–03.01.2027")
        self.assertEqual(self.wochen(2026, "2026-11-18")[0][0], "KW 47 · 16.11.2026–22.11.2026")

    def test_grenze_0_ohne_linie(self):
        """Grenze 0 (kein Hinweis, seit 23.11.2026): für diese Richtung keine gestrichelte Linie und kein Text."""
        html = self.karte(self.PUNKTE, plus=0, minus=600)
        self.assertEqual(html.count('class="grenze"'), 1)
        self.assertNotIn("Grenze +", html)
        self.assertIn("Grenze \u221210:00", html)
        self.assertEqual(self.karte(self.PUNKTE, plus=2400, minus=0).count('class="grenze"'), 1)
        self.assertNotIn('class="grenze"', self.karte(self.PUNKTE, plus=0, minus=0))

    def test_volle_kartenbreite(self):
        """Breite Karte (Prüfbefund 24.11.2026, bei 1280 px nur etwa 55 % genutzt): Das Bild füllt die Karte, die viewBox wächst mit der Breite,
        damit Schrift und KW-Abstand nicht kleiner bzw. enger werden als bei der schmalen Fassung (360 Einheiten auf 480 px).
        Das Grundbild (auch aus dem Zwischenspeicher ohne Verbindung) bleibt auf 480 px begrenzt, erst das eingepasste füllt die Karte."""
        v = {"jahr": 2026, "punkte": self.PUNKTE, "plus_min": 2400, "minus_min": 600}
        html = node("bausteine/gleitzeit_verlauf.js", f"gleitzeitVerlaufHtml({json.dumps(v)}, 640)", vorher=STUBS + ZEIT_HELFER)
        self.assertIn('<svg class="gz-verlauf eingepasst" viewBox="0 0 640 152"', html)
        self.assertRegex(html, r'<line class="grenze" x1="40" x2="640"')
        self.assertIn('<svg class="gz-verlauf" viewBox="0 0 360 152"', self.karte(self.PUNKTE))
        breite = lambda px: node("bausteine/gleitzeit_verlauf.js", f"gzBildBreite({px})", vorher=STUBS + ZEIT_HELFER)
        self.assertEqual([breite(0), breite(300), breite(480), breite(853)], [360, 360, 360, 640])
        css = lesen("bausteine/gleitzeit_verlauf.css")
        self.assertIn(".gz-verlauf{display:block;width:100%;max-width:480px;", css)
        self.assertIn(".gz-verlauf.eingepasst{max-width:none}", css)
        # Nach dem Einfügen wird am echten Bild ohne Grenze gemessen (Woche hat eine Spalte daneben, Jahr nicht): 853 px breit -> neu mit viewBox 640
        # Wächst nur die Schrift (Gerät auf 200 %), wird ebenfalls neu gezeichnet: Rand links und Datumstexte richten sich nach der echten Schrift
        einpassen = ("(() => { globalThis.getComputedStyle = () => ({fontSize: '%dpx'}); const svg = {getBoundingClientRect: () => ({width: %d}),"
                     " viewBox: {baseVal: {width: 360}}, dataset: {schrift: '12', pfeilSchrift: '12'}, querySelector: () => null, querySelectorAll: () => [], outerHTML: 'alt', klassen: [], classList: {add(k) { svg.klassen.push(k); }}};"
                     " gzEinpassen({isConnected: %s, querySelector: () => svg}, %s); return svg.outerHTML + svg.klassen; })()")
        lauf = lambda px, drin, schrift=12: node("bausteine/gleitzeit_verlauf.js", einpassen % (schrift, px, drin, json.dumps(v)), vorher=STUBS + ZEIT_HELFER)
        self.assertIn('viewBox="0 0 640 152"', lauf(853, "true"))
        self.assertEqual(lauf(400, "true"), "alteingepasst")
        self.assertEqual(lauf(853, "false"), "alt")
        self.assertRegex(lauf(400, "true", 24), r'viewBox="0 0 360 152"[^>]*data-schrift="24"')
        # Erst wenn die Seite im Dokument steht (window.nachher des Routers), nicht nach dem Abruf: Jahr holt /jahr und den Verlauf gleichzeitig
        self.assertIn("gzVerlaufEinpassen", block(lesen("seiten/jahr.js"), "async function seiteJahr()"))
        self.assertIn("gzVerlaufEinpassen", block(lesen("seiten/woche.js"), "async function seiteWoche()"))
        self.assertNotIn("requestAnimationFrame?.(() => gzEinpassenStarten", lesen("bausteine/gleitzeit_verlauf.js"))

    def test_dezimal(self):
        self.assertIn("Stand +12,50", self.karte(self.PUNKTE, konfig_={"zeitformat": "dezimal"}))

    def test_leer(self):
        html = self.karte([])
        self.assertIn("Noch keine Werte in 2026.", html)
        self.assertNotIn("<svg", html)

    def test_nur_zahlen_im_svg(self):
        html = self.karte([{"datum": "2026-01-04", "saldo_min": "<b>"}, *self.PUNKTE])
        self.assertNotIn("<b>", html.split("<svg")[1].split("</svg>")[0])

    def stufen(self, unten_h, oben_h):
        """Hilfslinien der Stundenachse für einen Bereich in Stunden: [Schritt in Stunden, Werte in Stunden]."""
        return node("bausteine/gleitzeit_verlauf.js", f"(s => [s.schritt, s.werte])(gzStufen({unten_h * 60}, {oben_h * 60}))", vorher=STUBS + ZEIT_HELFER)

    def test_stufen_je_bereich(self):
        """Schritt 1, 2, 5, 10, 20, 50 … Stunden, höchstens 5 Abschnitte; Bereich auf ganze Schritte erweitert (Wunsch 23.11.2026: 20 h → 0, 20 … 100)."""
        self.assertEqual(self.stufen(0, 100), [20, [0, 20, 40, 60, 80, 100]])
        self.assertEqual(self.stufen(-10, 40), [10, [-10, 0, 10, 20, 30, 40]])
        self.assertEqual(self.stufen(0, 5), [1, [0, 1, 2, 3, 4, 5]])
        self.assertEqual(self.stufen(0, 3.5), [1, [0, 1, 2, 3, 4]])

    def test_stufen_nur_minus(self):
        self.assertEqual(self.stufen(-30, 0), [10, [-30, -20, -10, 0]])
        self.assertEqual(self.stufen(-7, 0), [2, [-8, -6, -4, -2, 0]])

    def test_stufen_ueber_100_stunden(self):
        self.assertEqual(self.stufen(0, 130), [50, [0, 50, 100, 150]])
        self.assertEqual(self.stufen(-250, 260), [200, [-400, -200, 0, 200, 400]])

    def test_stufen_ohne_bereich(self):
        """Alles 0 (Konto nie bewegt, keine Grenzen): eine Stufe über 0, damit das Bild nicht durch 0 teilt."""
        self.assertEqual(self.stufen(0, 0), [1, [0, 1]])

    def test_stundenachse_im_bild(self):
        """Nulllinie deutlich, Hilfslinien je Stufe mit Text links („−10 h“ mit echtem Minus), Grenzen bleiben gestrichelt."""
        bild = self.karte(self.PUNKTE).split("<svg")[1].split("</svg>")[0]
        self.assertEqual(bild.count('class="null"'), 1)
        self.assertEqual(bild.count('class="raster"'), 5)        # −10, 10, 20, 30, 40 (0 ist die Nulllinie)
        texte = re.findall(r'<text class="stunde"[^>]*text-anchor="end"[^>]*>([^<]*)</text>', bild)
        self.assertEqual(texte, ["−10 h", "0 h", "10 h", "20 h", "30 h", "40 h"])
        self.assertEqual(bild.count('class="grenze"'), 2)
        self.assertNotIn('class="raster" stroke-dasharray', bild)

    def kw(self, jahr):
        """KW-Marken der x-Achse als [KW, Datum, grob (auch am Handy)]."""
        return node("bausteine/gleitzeit_verlauf.js", f"gzKwMarken({jahr}).map(k => [k.kw, k.datum, k.grob])", vorher=STUBS + ZEIT_HELFER)

    def test_kw_marken(self):
        """Alle 5 KW (Rechner), jede zweite davon grob (alle 10 KW, Handy); KW 1 2026 beginnt Mo 29.12.2025 und steht am 01.01."""
        m = self.kw(2026)
        self.assertEqual([k[0] for k in m], [1, 6, 11, 16, 21, 26, 31, 36, 41, 46, 51])
        self.assertEqual(m[0], [1, "2026-01-01", True])
        self.assertEqual(m[1], [6, "2026-02-02", False])
        self.assertEqual([k[0] for k in m if k[2]], [1, 11, 21, 31, 41, 51])

    def test_kw_marken_jahreswechsel(self):
        """01.01.2027 (Fr) gehört zu KW 53 von 2026: keine Marke dafür, KW 1 2027 beginnt Mo 04.01.; 2025 endet mit KW 1 von 2026 (ohne Marke)."""
        self.assertEqual(self.kw(2027)[0], [1, "2027-01-04", True])
        self.assertEqual(self.kw(2021)[0], [1, "2021-01-04", True])
        self.assertEqual(self.kw(2025)[-1][0], 51)
        self.assertEqual(self.kw(2024)[0], [1, "2024-01-01", True])   # Schaltjahr, beginnt am Montag

    def test_kw_achse_im_bild(self):
        """Senkrechte Hilfslinien mit „KW n“ statt 01.01./31.12.; nur die groben Marken sind am Handy zu sehen (Klasse grob)."""
        bild = self.karte(self.PUNKTE).split("<svg")[1].split("</svg>")[0]
        self.assertEqual(bild.count('<g class="kw">'), 5)
        self.assertEqual(bild.count('<g class="kw grob">'), 5)
        self.assertEqual(bild.count('<g class="kw grob erste">'), 1)   # „KW 1“ rückt bei großer Schrift am Handy in die zweite Zeile (25.11.2026)
        self.assertIn(">KW 1</text>", bild)
        self.assertIn(">KW 51</text>", bild)
        self.assertNotIn("01.01.", bild)
        self.assertNotIn("31.12.", bild)

    def test_unter_der_wochenkarte(self):
        woche = block(lesen("app.js"), "async function seiteWoche()")
        self.assertLess(woche.index('id="woche-karte"'), woche.index("${verlauf}"))   # Konten-Karten sind seit 26.11.2026 weg
        self.assertLess(woche.index("${zeilen}"), woche.index("${verlauf}"))   # UX-Prüfung 05.12.2026: Tage vor dem Verlauf
        holen = block(lesen("bausteine/gleitzeit_verlauf.js"), "async function gleitzeitVerlauf(")
        self.assertIn('if (!modulAn("gleitzeit")) return roh ? null : "";', holen)                     # Modul aus: keine Anfrage, keine Karte
        self.assertIn("/gleitzeit/verlauf/", holen)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class GleitzeitZeitraum(unittest.TestCase):
    """Karten „Gleitzeit-Verlauf“ der Seiten Tag (10 Tage), Woche (3 Wochen), Monat (3 Monate) und das Bild der Kachel „Gleitzeit“ (Wunsch 25.11.2026):
    Zeitraum bis zum gezeigten Tag bzw. Zeitraum, nie über heute; Bild wie die Karte der Seite Woche, Achse je Art."""
    PUNKTE = [{"datum": "2026-11-16", "saldo_min": 120}, {"datum": "2026-11-20", "saldo_min": -30}, {"datum": "2026-11-25", "saldo_min": 60}]

    def js(self, aufruf):
        """Ergebnis von aufruf im Baustein gleitzeit_verlauf.js."""
        return node("bausteine/gleitzeit_verlauf.js", aufruf, vorher=STUBS + ZEIT_HELFER + ";const laufendesKonto = () => 0;")   # ohne laufende Uhr

    def zeitraum(self, art, d, heute):
        """Liefert den Zeitraum des Gleitzeit-Verlaufs für Art, Datum und heute."""
        return self.js(f"gzZeitraum({json.dumps(art)}, {json.dumps(d)}, {json.dumps(heute)})")

    def test_zeitraeume(self):
        """Tag: 10 Tage bis zum Tag; Woche: Montag vor 2 Wochen bis Sonntag; Monat: 1. vor 2 Monaten bis Monatsende; bis höchstens heute."""
        self.assertEqual(self.zeitraum("tag", "2026-11-25", "2026-11-25"), ["2026-11-16", "2026-11-25"])
        self.assertEqual(self.zeitraum("woche", "2026-11-25", "2026-11-25"), ["2026-11-09", "2026-11-25"])
        self.assertEqual(self.zeitraum("monat", "2026-11-25", "2026-11-25"), ["2026-09-01", "2026-11-25"])
        self.assertEqual(self.zeitraum("monat", "2026-10-03", "2026-11-25"), ["2026-08-01", "2026-10-31"])

    def test_jahreswechsel_und_schaltjahr(self):
        self.assertEqual(self.zeitraum("tag", "2027-01-05", "2027-02-01"), ["2026-12-27", "2027-01-05"])
        self.assertEqual(self.zeitraum("woche", "2026-01-07", "2026-11-25"), ["2025-12-22", "2026-01-11"])
        self.assertEqual(self.zeitraum("monat", "2026-02-10", "2026-11-25"), ["2025-12-01", "2026-02-28"])
        self.assertEqual(self.zeitraum("tag", "2028-03-01", "2028-12-01"), ["2028-02-21", "2028-03-01"])
        self.assertEqual(self.zeitraum("monat", "2028-03-31", "2028-12-01"), ["2028-01-01", "2028-03-31"])

    def test_zukunft_leer(self):
        """Gezeigte Woche ganz nach heute: bis liegt vor von, die Seite fragt nichts ab und zeigt den Leerzustand."""
        von, bis = self.zeitraum("woche", "2027-01-20", "2026-11-25")
        self.assertLess(bis, von)
        holen = block(lesen("bausteine/gleitzeit_verlauf.js"), "async function gleitzeitVerlauf(")
        self.assertIn("/gleitzeit/verlauf?von=${von}&bis=${bis}", holen)

    def karte(self, art, punkte=None):
        """Liefert das HTML des Gleitzeit-Verlaufs für die Art."""
        v = {"von": "2026-11-16", "bis": "2026-11-25", "punkte": self.PUNKTE if punkte is None else punkte, "plus_min": 2400, "minus_min": 600}
        return self.js(f"gleitzeitVerlaufHtml({json.dumps({**v, 'art': art})})")

    def test_karte_tag(self):
        html = self.karte("tag")
        self.assertIn('<h2 id="gz-verlauf-titel">Gleitzeit-Verlauf</h2>', html)
        self.assertIn("Letzte 10 Tage: 16.11.2026 bis 25.11.2026", html)
        self.assertRegex(html, r'<svg class="gz-verlauf"[^>]*aria-hidden="true"')
        self.assertIn('<p class="sr">Gleitzeit-Konto vom 16.11.2026 bis 25.11.2026: Stand +01:00, höchster Stand +02:00 am 16.11.2026, '
                      'niedrigster Stand −00:30 am 20.11.2026. Grenze +40:00 und Grenze −10:00 weit entfernt.</p>', html)
        self.assertIn("<th scope=\"col\">Tag</th><th scope=\"col\">Stand</th>", html)
        self.assertIn("<tr><td>20.11.2026</td><td>−00:30</td></tr>", html)
        bild = html.split("<svg")[1].split("</svg>")[0]
        self.assertIn(">16.11.</text>", bild)
        self.assertNotIn("KW", bild)
        self.assertEqual(bild.count('class="grenze"'), 0)           # D4: Werte weit unter den Grenzen, die Achse folgt den Daten
        self.assertEqual(bild.count('class="grenze-pfeil"'), 2)     # die Grenzen stehen als Pfeil am Rand

    def test_achse_woche_und_monat(self):
        self.assertIn(">KW 47</text>", self.karte("woche").split("</svg>")[0])
        self.assertIn("Letzte 3 Wochen", self.karte("woche"))
        v = {"art": "monat", "von": "2026-09-01", "bis": "2026-11-25", "punkte": self.PUNKTE, "plus_min": 0, "minus_min": 0}
        bild = self.js(f"gleitzeitVerlaufHtml({json.dumps(v)})").split("</svg>")[0]
        self.assertEqual(re.findall(r'<g class="kw grob">.*?>([^<]*)</text>', bild), ["Sep", "Okt", "Nov"])

    def marken_bereiche(self, bild, schrift):
        """Geschätzte Bereiche [links, rechts] der Datumstexte (Breite wie gzBildSvg: Zeichen mal GZ_ZEICHEN_EM mal Schrift, Lage nach x und text-anchor des Texts)."""
        em = self.js("GZ_ZEICHEN_EM")
        bereiche = []
        for x, anker, text in re.findall(r'<g class="kw grob"><line [^>]*/><text x="([\d.]+)"[^>]*text-anchor="(\w+)">([^<]*)</text>', bild):
            breite, x = len(text) * em * schrift, float(x)
            links = x if anker == "start" else x - breite if anker == "end" else x - breite / 2
            bereiche.append((links, links + breite))
        return bereiche

    def test_marken_stossen_nicht_aneinander(self):
        """25.11.2026, Design-Prüfung „eng“: „09.11.“ (am linken Rand nach innen ausgerichtet) stieß an „10.11.“. Bei jeder Breite und
        Schriftgröße (11 und 12 px, 130 %, 200 %) liegen die Datumstexte mit Lücke nebeneinander, auch der erste, und ganz im Bild."""
        v = {"art": "tag", "von": "2026-11-16", "bis": "2026-11-25", "punkte": self.PUNKTE, "plus_min": 0, "minus_min": 0}
        for breite in (150, 360, 440, 480, 520, 600, 900):
            for schrift in (11, 12, 15.6, 24)[:3 if breite < 360 else 4]:   # 200 % nur ab 360 Einheiten: die Kachel steht dann allein in der Zeile
                with self.subTest(breite=breite, schrift=schrift):
                    b = self.marken_bereiche(self.js(f"gzBildSvg({json.dumps(v)}, {breite}, {schrift})"), schrift)
                    # Nur eine Marke, wenn zwei Texte nicht in die Fläche (ohne Rand links, mindestens GZ_LINKS) passen; jeder Text ganz im Bild
                    self.assertTrue(len(b) >= 2 or 2 * (b[0][1] - b[0][0]) > breite - self.js("GZ_LINKS"), b)
                    self.assertTrue(all(0 <= l and r <= breite for l, r in b), b)
                    self.assertTrue(all(r < l for (_, r), (l, _) in zip(b, b[1:])), b)

    def test_rand_waechst_mit_schrift(self):
        """25.11.2026 (Kachel bei 200 % Schrift ragte links hinaus): Die Stundentexte stehen ganz im Bild; der Rand links wächst mit der Schrift,
        bei 12 px bleibt er bei GZ_LINKS."""
        v = {"art": "woche", "von": "2026-11-09", "bis": "2026-11-25", "punkte": self.PUNKTE, "plus_min": 2400, "minus_min": 600}
        em, links = self.js("[GZ_ZIFFER_EM, GZ_LINKS]")
        for schrift in (12, 15.6, 24):
            with self.subTest(schrift=schrift):
                bild = self.js(f"gzBildSvg({json.dumps(v)}, 300, {schrift})")
                texte = re.findall(r'<text class="stunde" x="([\d.]+)"[^>]*>([^<]*)</text>', bild)
                self.assertTrue(texte)
                for x, text in texte:
                    self.assertGreaterEqual(float(x) - len(text) * em * schrift, 0, text)
                if schrift == 12:
                    self.assertIn(f'x1="{links}"', bild)

    def test_leer(self):
        html = self.karte("tag", [])
        self.assertIn("Noch keine Werte in diesem Zeitraum.", html)
        self.assertNotIn("<svg", html)

    def test_kachel_bild(self):
        """Kachel „Gleitzeit“ (Wunsch 25.11.2026): genau der Verlauf der Karte der Seite Woche (letzte 3 Wochen), eine Einheit je Pixel (lesbar bei etwa 165 px),
        KW-Marken mit Abstand; Satz wie die Karte."""
        v = {"art": "woche", "von": "2026-11-09", "bis": "2026-11-25", "punkte": self.PUNKTE, "plus_min": 2400, "minus_min": 600}
        bild, satz = self.js(f"gzKachelBild({json.dumps(v)})")
        self.assertRegex(bild, r'<svg class="gz-verlauf[^"]*"[^>]*data-gz="woche/2026-11-09/2026-11-25"[^>]*aria-hidden="true"')   # breiter gezeichnet (Rand links): Klasse „eingepasst“
        self.assertIn("Gleitzeit-Konto vom 09.11.2026 bis 25.11.2026: Stand +01:00", satz)
        schmal = self.js(f"gzBildSvg({json.dumps(v)}, gzBildBreite(165, GZ_KACHEL_BREITE, GZ_KACHEL_SKALA))")
        self.assertIn('viewBox="0 0 165 152"', schmal)
        self.assertEqual(re.findall(r'<g class="kw grob">.*?>([^<]*)</text>', schmal), ["KW 46", "KW 48"])   # „KW 46“ steht am Rand nach innen ausgerichtet; „KW 47“ läge darauf
        self.assertEqual(self.js("gzKachelBild({art: 'woche', punkte: []})"), ["", ""])

    def test_kachel_skala(self):
        """Auftrag 12.12.2026, N10 (ersetzt den Zuschnitt ohne Rand links vom 11.12.2026): Die Kachel zeigt Stunden links an oberster Stufe, Nulllinie
        und unterster Stufe (nicht jede Stufe), den Zeitraum unten als KW und ist ohne zweite KW-Zeile niedriger als die Karte."""
        v = {"art": "woche", "von": "2026-11-09", "bis": "2026-11-25", "punkte": self.PUNKTE, "plus_min": 600, "minus_min": 600}   # Grenzen als Pfeil
        karte, kachel = self.js(f"gzBildSvg({json.dumps(v)}, 165)"), self.js(f"gzKachelSvg({json.dumps(v)}, 165)")
        stunden = lambda bild: re.findall(r'<text class="stunde"[^>]*>([^<]*)</text>', bild)   # noqa: E731
        self.assertEqual(stunden(karte), ["−1 h", "0 h", "1 h", "2 h"])
        self.assertEqual(stunden(kachel), ["−1 h", "0 h", "2 h"])
        self.assertIn("KW 46", kachel)
        self.assertIn('viewBox="0 0 165 139" width="165" height="139"', kachel)

    def test_kachel_skala_grosse_schrift(self):
        """Große Schrift: oberste und unterste Stufe nur mit einer Zeile Abstand zur Nulllinie (Stufen etwa 33 Einheiten auseinander), sonst bleibt
        nur „0 h“ (nichts überlappt)."""
        v = {"art": "woche", "von": "2026-11-09", "bis": "2026-11-25", "punkte": self.PUNKTE, "plus_min": 0, "minus_min": 0}
        stunden = lambda s: re.findall(r'<text class="stunde"[^>]*>([^<]*)</text>', self.js(f"gzKachelSvg({json.dumps(v)}, 165, {s})"))   # noqa: E731
        self.assertEqual(stunden(12), ["−1 h", "0 h", "2 h"])
        self.assertEqual(stunden(40), ["0 h", "2 h"])
        self.assertEqual(stunden(70), ["0 h"])

    def test_seiten(self):
        """Tag, Woche, Monat holen ihren Zeitraum, Jahr das Jahr; jede Seite passt das Bild nach dem Zeichnen an (gzVerlaufEinpassen)."""
        for seite, funktion, aufruf in (("tag", "seiteTag", 'gleitzeitVerlauf("tag", d)'), ("woche", "seiteWoche", 'gleitzeitVerlauf("woche", d)'),
                                        ("monat", "seiteMonat", 'gleitzeitVerlauf("monat", d)'), ("jahr", "seiteJahr", 'gleitzeitVerlauf("jahr", jahr)')):
            with self.subTest(seite=seite):
                quelle = block(lesen(f"seiten/{seite}.js"), f"async function {funktion}()")
                self.assertIn(aufruf, quelle)
                self.assertIn("gzVerlaufEinpassen", quelle)


class Rueckgaengig(unittest.TestCase):
    """Leiste #rueck mit Knopf, 15 s mit Pause bei Fokus und Maus, höchstens 55 s, Strg+Z, Ende an den Dienst; Planen und Tag-Blatt nutzen sie."""

    def test_leiste(self):
        r = lesen("bausteine/rueckgaengig.js")
        for teil in ("function rueckgaengigZeigen(antwort, text", "if (!antwort?.rueckgaengig) return false;", 'api("POST", "/rueckgaengig", {id})',
                     'api("POST", "/rueckgaengig/ende", {id})', "Rückgängig mit Strg+Z möglich.", "Rückgängig ist abgelaufen.", "Rückgängig gemacht.",
                     ":hover, :focus-within", "RUECK_MS = 15000", "RUECK_NACH_MS = 5000", "RUECK_HOECHSTENS_MS = 55000", "textContent"):
            self.assertIn(teil, r)
        self.assertNotIn("innerHTML = `${", r)

    def test_strg_z(self):
        anlauf = lesen("anlauf.js")
        self.assertIn("rueckgaengig", block(anlauf, "const AKTIONEN = {"))
        self.assertIn("if (rueckTaste(e)) return;", anlauf)
        self.assertLess(anlauf.index("if (/INPUT|SELECT|TEXTAREA/"), anlauf.index("if (rueckTaste(e)) return;"))   # nie beim Tippen in ein Feld
        taste = block(lesen("bausteine/rueckgaengig.js"), "function rueckTaste(")
        for teil in ("e.ctrlKey || e.metaKey", '"z"', "e.preventDefault()"):
            self.assertIn(teil, taste)

    def test_blatt_verdeckt_die_leiste(self):
        """Fund 22.11.2026 (start/frage-verwerfen): Die Leiste lag über dem Titel der Rückfrage. Ein offenes Blatt verdeckt sie jetzt, ihre Uhr wartet
        bis höchstens 55 s (läuft auch verdeckt ab und meldet das Ende, sonst wartete die Synchronisierung), nach dem Schließen steht sie noch 15 s
        (Vorgabe 22.11.2026, vorher vorgeschlagen 5 s); Strg+Z stellt bei offenem Blatt nichts zurück; Verwerfen schließt das überholte Rückgängig."""
        r = lesen("bausteine/rueckgaengig.js")
        self.assertIn("RUECK_NACH_BLATT_MS = 15000", r)
        uhr = block(r, "function rueckWarten(")
        self.assertLess(uhr.index("if (Date.now() >= rueckEnde)"), uhr.index("if (blattOffen()) { rueckWarten(rueckEnde - Date.now()); return; }"))   # Ablauf auch verdeckt
        self.assertIn("rueckWarten(Math.min(RUECK_NACH_BLATT_MS, rueckEnde - Date.now()))", block(r, "function rueckNachBlatt("))
        self.assertIn("blattOffen()", block(r, "function rueckTaste("))
        zu = block(lesen("bausteine/blatt.js"), "function blattZu(")
        self.assertLess(zu.index('classList.remove("auf")'), zu.index("rueckNachBlatt();"))
        self.assertIn("body:has(#blatt.auf) #rueck{display:none}", lesen("style.css"))
        weg = lesen("stempeluhr.js").split('$("#s-weg").onclick', 1)[1].split("\n    });", 1)[0]
        self.assertIn("stempelUebernehmen(r, false); if (!rueckgaengigZeigen(r)) { rueckSchliessen(true);", weg)   # seit 05.12.2026: das Rückgängig des Verwerfens ersetzt das überholte
        # Fund 22.11.2026: blattZu() nach dem Bestätigen zeigte die überholte Leiste, solange die Anfrage lief; sie verschwindet vorher, das Ende erst nach Erfolg
        self.assertLess(weg.index('$("#rueck").hidden = true;'), weg.index('await api("POST", "/stempel"'))
        self.assertIn('$("#rueck").hidden = !rueckId;', weg.split("catch (e)", 1)[1])   # Fehler: Rückgängig des Einbuchens gilt weiter

    def test_planen_und_tag_zeigen_die_leiste(self):
        self.assertNotIn("typeof rueckgaengigZeigen", lesen("bausteine/planblatt.js"))
        self.assertIn("rueckgaengigZeigen(r)", lesen("bausteine/planblatt.js"))
        senden = block(block(lesen(TAGBLATT), "async function tagBearbeiten("), "  const senden = async")
        self.assertIn("rueckgaengigZeigen(r, text, korb) || toast(text)", senden)   # korb: Link „Papierkorb öffnen“ nach Leeren (U12)

    def test_stil(self):
        stil = lesen("style.css")
        self.assertIn("#rueck:not([hidden]){", stil)                                            # display:flex ohne :not([hidden]) schlüge hidden
        self.assertIn("prefers-reduced-motion", stil)


class LeerUndSpalte(unittest.TestCase):
    """Prüft Leerzustand, Spalte bei offenem Tag und die Tönung je Art."""
    def test_leerzustand(self):
        tb = lesen(TAGBLATT)
        leer = block(tb, "function zeitLeerHtml(")
        # Auftrag 29.11.2026 (test_tagleer_2911): der Knopf öffnet genau den gezeigten Tag, der Monat hat keine Leerkarte mehr
        for teil in ('class="card leer zeit-leer"', "Noch nichts eingetragen.", 'kl("eintragNeu", d)', "LEER_HEUTE"):
            self.assertIn(teil, leer)
        for kopf in ("async function seiteTag()", "async function seiteWoche()"):
            self.assertIn("zeitLeerHtml(", block(lesen("app.js"), kopf), kopf)

    def test_spalte_nur_bei_offenem_tag(self):
        """Ohne offenen Tag (Laden, Fehler) bleibt rechts keine leere Spalte von 340 bis 400 px."""
        self.assertRegex(lesen("style.css"), r"#huelle:has\(#tag-daneben\[hidden\]\)\{grid-template-columns:minmax\(0,1fr\)\}")

    def test_toenung_je_art(self):
        stil = lesen("style.css")
        for art in ["ho", "ds", *sorted(set(regeln.ARTEN) - {""})]:
            self.assertRegex(stil, rf"\.kz\.t-{art}\b[^{{]*\{{", art)


class ZustaendeDerRunde(unittest.TestCase):
    """Zustände der Design-Prüfung, zuerst angelegt (rot), dann gebaut."""
    ORT = os.path.join(HIER, "..", "werkzeuge", "pruefen", "zustaende")

    def test_zustaende_angelegt(self):
        soll = {"monat.mjs": ["monat/raster", "monat/raster-fokus", "monat/liste", "monat/tag-krank-im-dienst"],
                "woche.mjs": ["woche/krank-im-dienst", "woche/gleitzeit-verlauf", "woche/gleitzeit-verlauf-nur-minus"],
                "tag.mjs": ["tag/blatt-schnellwahl", "tag/blatt-mehr", "tag/blatt-zeiten", "tag/blatt-freigabe", "tag/gespeichert-rueckgaengig"]}
        for datei, namen in soll.items():
            with open(os.path.join(self.ORT, datei), encoding="utf-8") as f:
                text = f.read()
            for n in namen:
                self.assertIn(f'["{n}", ', text, n)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class WochenzielOhneSollBisHeute(unittest.TestCase):
    """Auftrag vom 26.11.2026: Unter dem Balken steht keine Zeile „Soll bis heute“ mehr; Marke und Text für den Screenreader bleiben."""

    ZIEL = {"soll_min": 2400, "ist_min": 1679, "soll": "40:00", "ist": "27:59", "soll_heute_min": 1920, "soll_heute": "32:00", "prozent": 69, "marke": 80}

    def test_laufende_woche(self):
        html = node("bausteine/tagblatt.js", f"wochenzielHtml({json.dumps(self.ZIEL)}, true)", vorher=STUBS)
        sichtbar = re.sub(r'aria-valuetext="[^"]*"', "", html)
        self.assertIn('class="wz-marke"', html)
        self.assertIn("27:59 von 40:00", sichtbar)
        self.assertIn("69 %", sichtbar)
        self.assertIn("Soll bis heute 32:00", html)                 # nur noch im aria-valuetext, damit die Marke nicht stumm ist
        self.assertNotIn("Soll bis heute", sichtbar)
        self.assertNotIn("wz-heute", html)

    def test_vergangene_woche_ohne_marke(self):
        html = node("bausteine/tagblatt.js", f"wochenzielHtml({json.dumps(self.ZIEL)}, false)", vorher=STUBS)
        self.assertNotIn("wz-marke", html)
        self.assertNotIn("Soll bis heute", html)

class StempeluhrEinheitlich(unittest.TestCase):
    """Blätter der Stempeluhr nach dem Muster-Katalog: zentrierte Hinweise über die Klasse, Aktionen in einer Reihe (prim, sekundär, Abbrechen)."""

    def test_zentriert_ueber_klasse(self):
        su = lesen("stempeluhr.js")
        self.assertNotIn('data-stil="text-align', su)
        self.assertEqual(su.count('class="hinweis mitte"'), 4)

    def test_aktionen_in_einer_reihe(self):
        su = lesen("stempeluhr.js")
        blatt_kommen = block(su, "async function stempelBlatt(").split("if (!d.laeuft) {", 1)[1].split("artBinden(", 1)[0]
        self.assertEqual(blatt_kommen.count('<div class="knoepfe">'), 1)
        self.assertIn('<button class="prim" id="s-start">${STEMPEL_KOMMEN}</button><button id="s-hand">', blatt_kommen)
        vergessen = block(su, "function gehenVergessenBlatt(")
        self.assertEqual(vergessen.count('<div class="knoepfe">'), 1)
        reihe = vergessen.split('<div class="knoepfe">', 1)[1].split("</div>", 1)[0]
        self.assertLess(reihe.index('id="gv-buchen"'), reihe.index('id="gv-mehr"'))
        self.assertLess(reihe.index('id="gv-mehr"'), reihe.index('id="gv-spaeter"'))
        # 375 px: drei Knöpfe passen nur mit kurzer Beschriftung in eine Zeile; „Später“ ist die leise Abbrechen-Rolle
        self.assertIn('<button id="gv-mehr">Mehr</button><button class="leise" id="gv-spaeter">Später</button>', reihe)


    def test_felder_der_stempeluhr_mit_label_for(self):
        """Muster-Katalog: jedes Feld hat ein Label mit for; der Name folgt dem Label auch, wenn sich „(am …)“ ändert."""
        su = lesen("stempeluhr.js")
        self.assertEqual(re.findall(r"<label>", su), [])
        for feld in ("s-beginn", "s-ende", "s-pause", "gv-ende", "bk-beginn"):
            self.assertIn(f'<label for="{feld}">', su)
        self.assertNotIn('setAttribute("aria-label", `${GEHEN_UM}', su)


if __name__ == "__main__":
    unittest.main()
