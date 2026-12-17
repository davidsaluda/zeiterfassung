# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Rückfragen (Auftrag 05.12.2026): „Verwerfen“ hieß mal „dieses Fenster weg“, mal „Daten weg“; Nutzer verwarfen so Einträge.
Jede Rückfrage nennt jetzt den Gegenstand auf beiden Knöpfen, der sichere Knopf hat den Fokus und steht am Handy unten am Daumen,
der zerstörende Knopf nimmt kurz nach dem Öffnen keinen Tipp an (Doppeltipp), Schließen heißt immer nein. Die Logik in
bausteine/blatt.js rechnet Node mit dem Platzhalter-Verlauf aus test_bereiche."""
import os
import sys
import unittest
from datetime import datetime, timezone
from unittest import mock

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
sys.path.insert(0, os.path.join(os.path.dirname(HIER), "app"))
from test_bereiche import blatt_rechnen  # noqa: E402
from webtext import block, lesen  # noqa: E402

OFFEN = 'DOM["#blatt"].classList.contains("auf")'
HTML = 'DOM["#blatt-inh"].innerHTML'
WEG_ENDE = "\n    });"                                                    # Ende des Handlers von #s-weg in stempeluhr.js


class RueckfrageKnoepfe(unittest.TestCase):
    """frage(): beschriftete Knöpfe, Fokus auf dem sicheren Knopf, eigene Anordnung am Handy."""

    def test_sicherer_knopf_heisst_ab_werk_abbrechen(self):
        html = blatt_rechnen(f'frage("Konto löschen?", "Konto löschen", true); return {HTML};')
        self.assertIn('id="frage-nein">Abbrechen</button>', html)

    def test_sicherer_knopf_mit_eigenem_text(self):
        html = blatt_rechnen(f'frage("Änderungen verwerfen?", "Änderungen verwerfen", true, null, "Weiter bearbeiten"); return {HTML};')
        self.assertIn('id="frage-nein">Weiter bearbeiten</button>', html)
        self.assertIn('class="gef" id="frage-ja">Änderungen verwerfen</button>', html)

    def test_knopfreihe_der_rueckfrage_hat_eigene_klasse(self):
        html = blatt_rechnen(f'frage("Löschen?", "Löschen", true); return {HTML};')
        self.assertIn('class="knoepfe frage-knoepfe"', html)

    def test_am_handy_untereinander_sicherer_knopf_unten(self):
        # Daumen: das Blatt sitzt am Handy unten, der untere Knopf ist der nächste; zerstörend oben, sicher unten, beide volle Breite (≥ 44 px hoch über --h)
        css = lesen("grundlage.css")
        self.assertIn("body[data-design=handy] .frage-knoepfe{flex-direction:column}", css)
        self.assertIn("body[data-design=handy] .frage-knoepfe>button{width:100%}", css)

    def test_zurueck_einmal_als_konstante(self):
        # Rückfrage aus einem Blatt mit Eingaben: „Abbrechen“ läse sich wie „Bearbeiten abbrechen“
        self.assertIn('const FRAGE_ZURUECK = "Zurück";', lesen("bausteine/blatt.js"))
        self.assertNotIn('"Zurück"', lesen("stempeluhr.js") + lesen("seiten/einstellungen_arbeitszeit.js"))

    def test_fokus_auf_dem_sicheren_knopf(self):
        self.assertIn('$("#frage-nein").focus(', block(lesen("bausteine/blatt.js"), "function frage("))


class RueckfrageTippsperre(unittest.TestCase):
    """Der zerstörende Knopf nimmt kurz nach dem Öffnen keinen Tipp an (Doppeltipp, Durchtippen); Tastatur und Skript (detail 0) gehen sofort."""

    def test_tipp_gleich_nach_dem_oeffnen_bleibt_ohne_wirkung(self):
        self.assertTrue(blatt_rechnen(f'frage("Löschen?", "Löschen", true); DOM["#frage-ja"].onclick({{detail: 1}}); return {OFFEN};'))

    def test_tipp_nach_der_sperre_bestaetigt(self):
        self.assertFalse(blatt_rechnen(f'frage("Löschen?", "Löschen", true); const jetzt = Date.now(); Date.now = () => jetzt + 1000;'
                                       f' DOM["#frage-ja"].onclick({{detail: 1}}); return {OFFEN};'))

    def test_tastatur_ohne_sperre(self):
        self.assertFalse(blatt_rechnen(f'frage("Löschen?", "Löschen", true); DOM["#frage-ja"].onclick({{detail: 0}}); return {OFFEN};'))

    def test_harmlose_frage_ohne_sperre(self):
        self.assertFalse(blatt_rechnen(f'frage("Anwenden?", "Anwenden"); DOM["#frage-ja"].onclick({{detail: 1}}); return {OFFEN};'))

    def test_sperre_als_konstante(self):
        b = lesen("bausteine/blatt.js")
        self.assertRegex(b, r"const FRAGE_SPERRE_MS = (3[0-9]{2}|400);")


class SchliessenVerwirftNie(unittest.TestCase):
    """Schließen der Rückfrage (sicherer Knopf, Esc, Tipp daneben, Zurück) heißt nein; ein Blatt darunter bleibt samt Eingaben."""

    def ablauf(self, schliessen: str):
        """Öffnet ein Blatt, darüber eine Rückfrage, schließt sie per schliessen; Rückgabe [Antwort, Blatt offen, Inhalt zurück]."""
        return blatt_rechnen(f'let antwort = "offen"; blatt("<h3>Stempeluhr</h3>"); frage("Weg?", "Laufende Zeit verwerfen", true).then(a => antwort = a);'
                             f' {schliessen}; return [{OFFEN}, {HTML}];')

    def test_sicherer_knopf(self):
        self.assertEqual(self.ablauf('DOM["#frage-nein"].onclick()'), [True, "alt"])

    def test_esc_und_tipp_daneben(self):
        self.assertEqual(self.ablauf("blattZu()"), [True, "alt"])

    def test_zurueck(self):
        self.assertEqual(self.ablauf("history.back(); laufen()"), [True, "alt"])

    def test_gesperrter_tipp_schliesst_nichts(self):
        self.assertTrue(self.ablauf('DOM["#frage-ja"].onclick({detail: 2})')[0])


class NeuerInhaltBeendetRueckfrage(unittest.TestCase):
    """Barriere-Rundgang 06.12.2026, Seite Urlaub: Neuer Inhalt über einer offenen Rückfrage (Brückentage-Vorschlag, „Zeitraum löschen“) ließ
    deren aria-describedby („frage-text-0“) ohne Ziel stehen, und der Fokus fiel aus dem Blatt, weil blatt() bei offenem Blatt nicht fokussierte."""

    BESCHREIBUNG = 'DOM["#blatt-inh"].attr["aria-describedby"] ?? null'
    MIT_TEXT = 'frage("Änderungen verwerfen?\\n\\nSie sind noch nicht gespeichert.", "Verwerfen", true);'   # Rückfrage mit frage-text-0

    def test_frage_ueber_frage_ohne_alten_verweis(self):
        self.assertIsNone(blatt_rechnen(f'{self.MIT_TEXT} frage("Urlaub löschen?", "Zeitraum löschen", true); return {self.BESCHREIBUNG};'))

    def test_blatt_ueber_frage_beendet_sie(self):
        self.assertEqual(blatt_rechnen(f'{self.MIT_TEXT}'
                                       f' blatt("<h3>Urlaub planen</h3>"); return [DOM["#blatt-inh"].attr.role, {self.BESCHREIBUNG}, blattZuRueck === null];'),
                         ["dialog", None, True])

    def test_fokus_bleibt_im_neu_gezeichneten_blatt(self):
        """Der fokussierte Knopf (Monat blättern, Rückfrage) verschwindet mit dem alten Inhalt: der Fokus geht ins Blatt, nicht auf die Seite."""
        self.assertTrue(blatt_rechnen('blatt("<h3>Urlaub planen</h3>"); DOM["#frage-nein"].focus(); blatt("<h3>Urlaub planen</h3>");'
                                      ' return document.activeElement === DOM["#blatt-inh"];'))


class EindeutigeTexte(unittest.TestCase):
    """Die zerstörenden Rückfragen nennen den Gegenstand; die Texte stehen als Konstanten."""

    def test_aenderungen_verwerfen_ist_gefaehrlich_mit_weiter_bearbeiten(self):
        f = block(lesen("bausteine/zeitnavi.js"), "function zeitVerwerfenFrage(")
        self.assertIn("ZEIT_VERWERFEN_JA, true, null, ZEIT_VERWERFEN_NEIN)", f)
        navi = lesen("bausteine/zeitnavi.js")
        self.assertIn('ZEIT_VERWERFEN_JA = "Änderungen verwerfen"', navi)
        self.assertIn('ZEIT_VERWERFEN_NEIN = "Weiter bearbeiten"', navi)

    def test_kein_nacktes_verwerfen_als_knopf(self):
        alles = lesen("app.js")
        self.assertNotIn('"Verwerfen"', alles)
        self.assertNotIn(">Verwerfen</button>", alles)

    def test_stempeluhr_verwerfen_abgesetzt_unter_der_reihe(self):
        uhr = lesen("stempeluhr.js")
        reihe = next(z for z in uhr.splitlines() if 'id="s-stop"' in z)
        self.assertNotIn("s-weg", reihe)                                   # nicht in der Reihe der Hauptknöpfe
        self.assertIn('<button type="button" class="leise gef knopf-weg" id="s-weg">${STEMPEL_VERWERFEN}</button>', uhr)
        self.assertIn('STEMPEL_VERWERFEN = "Laufende Zeit verwerfen"', uhr)
        self.assertIn("frage(STEMPEL_VERWERFEN_FRAGE, STEMPEL_VERWERFEN, true, null, FRAGE_ZURUECK)", uhr)

    def test_stempel_verwerfen_zeigt_rueckgaengig(self):
        weg = lesen("stempeluhr.js").split('$("#s-weg").onclick', 1)[1].split(WEG_ENDE, 1)[0]
        self.assertIn("if (!rueckgaengigZeigen(r)) { rueckSchliessen(true); toast(STEMPEL_VERWORFEN); }", weg)   # ohne laufende Uhr nichts zu merken: das alte Rückgängig endet wie bisher

    def test_textknopf_gross_genug(self):
        self.assertIn(".knopf-weg{min-height:44px", lesen("grundlage.css"))


class ZerstoerendAbgesetzt(unittest.TestCase):
    """Nachrunde 05.12.2026: „Leeren“ (Tag) und „Löschen“ (Abschnitt) standen rot neben „Abbrechen“; ein Tipp daneben leerte den ganzen Tag.
    Beide stehen jetzt wie „Laufende Zeit verwerfen“ als Textknopf abgesetzt von der Reihe der Hauptknöpfe, mit Gegenstand im Text.
    Nacharbeit 06.12.2026: Im Blatt steht „Tag leeren“ über der Reihe; „Schließen“ liegt ganz unten, wo danach „Weiter bearbeiten“ steht,
    sonst lag der rote Knopf der Rückfrage fast genau dort, wo eben „Schließen“ getippt wurde."""

    def reihe(self, datei: str, knopf_id: str) -> str:
        """Zeile der Reihe der Hauptknöpfe (die mit knopf_id)."""
        return next(z for z in lesen(datei).splitlines() if f'id="{knopf_id}"' in z and 'class="knoepfe"' in z)

    def test_tag_leeren_im_blatt_ueber_der_reihe(self):
        tb = lesen("bausteine/tagblatt.js")
        self.assertNotIn("e-leer", self.reihe("bausteine/tagblatt.js", "e-ok"))
        self.assertIn('const leeren = `<button type="button" class="leise gef knopf-weg${ziel ? "" : " ueber"}" id="e-leer">${TAG_LEEREN}</button>`;', tb)
        self.assertIn('${ziel ? "" : leeren}<div class="knoepfe"><button class="prim" id="e-ok">', tb)   # Blatt: über der Reihe
        self.assertIn('</button></div>${ziel ? leeren : ""}`', tb)                                       # Spalte am Rechner: unter der festen Knopfleiste
        self.assertIn('TAG_LEEREN = "Tag leeren"', tb)

    def test_block_loeschen_als_gefahr(self):
        """Fund D10 (13.12.2026): „Löschen“ eines Blocks zerstört wie „Tag leeren“ und steht deshalb in der Gefahr-Schrift, nicht grau."""
        zeile = block(lesen("bausteine/tagblatt.js"), "function blockZeileHtml(")
        self.assertIn('<button type="button" class="leise gef" data-weg="${i}"', zeile)

    def test_leise_gef_ist_rot(self):
        """D10 nachgeprüft (Bild): button.leise steht nach button.gef und färbte jeden Gefahr-Textknopf grau. Die Kombination muss danach rot sein."""
        css = lesen("grundlage.css")
        rot = css.index("button.leise.gef,.btn.leise.gef{color:var(--rot-t)}")
        self.assertGreater(rot, css.index("button.leise,.btn.leise,button.text,.btn.text{"))

    def test_abstand_ueber_der_reihe(self):
        self.assertIn("#blatt .knopf-weg.ueber{margin:var(--a-5) 0 0;padding:0;border-top:1px solid var(--line)", lesen("grundlage.css"))   # Vorlage Blatt (D22): Abstand und Linie

    def test_abschnitt_loeschen_unter_der_reihe(self):
        az = lesen("seiten/einstellungen_arbeitszeit.js")
        self.assertNotIn("a-del", self.reihe("seiten/einstellungen_arbeitszeit.js", "a-ok"))
        self.assertIn('<button type="button" class="leise gef knopf-weg" id="a-del">${ABSCHNITT_LOESCHEN}</button>', az)
        self.assertIn('ABSCHNITT_LOESCHEN = "Abschnitt löschen"', az)
        self.assertIn("frage(`${ABSCHNITT_LOESCHEN}?`, ABSCHNITT_LOESCHEN, true, null, FRAGE_ZURUECK)", az)   # aus einem Blatt mit Eingaben: „Zurück“ statt „Abbrechen“

    def test_textknopf_auch_in_der_spalte(self):
        self.assertIn("#tag-daneben .knopf-weg", lesen("grundlage.css"))


class TagSchliessenVerwirftNie(unittest.TestCase):
    """Der dritte Knopf im Tag-Formular: in der Spalte am Rechner heißt er „Änderungen verwerfen“ und fragt bei Änderungen nach,
    im Blatt heißt er „Schließen“."""

    def test_knopftext_je_ort(self):
        tb = lesen("bausteine/tagblatt.js")
        self.assertIn('<button id="e-zu">${ziel ? ZEIT_VERWERFEN_JA : TAG_SCHLIESSEN}</button>', tb)
        self.assertIn('TAG_SCHLIESSEN = "Schließen"', tb)

    def test_eintrag_blatt_schliesst_wie_das_tag_blatt(self):
        self.assertIn('<button id="ei-zu">${TAG_SCHLIESSEN}</button>', lesen("bausteine/tagblatt.js"))

    def test_spalte_fragt_vor_dem_zuruecksetzen(self):
        zu = next(z for z in lesen("bausteine/tagblatt.js").splitlines() if '$("#e-zu").onclick' in z)
        self.assertIn("await zeitVerwerfenOk()", zu)
        self.assertLess(zu.index("zeitVerwerfenOk"), zu.index("tagBearbeiten(datum)"))


class BlattMitEingabenFragt(unittest.TestCase):
    """Am Handy steht der Tag im Blatt: „Schließen“, Esc, Tipp daneben und Zurück verwarfen Eingaben ohne Rückfrage, die Spalte am Rechner fragte.
    Ein Blatt mit Eingaben meldet sich jetzt mit blattWachen an; ab der ersten Eingabe fragt jeder Weg zu, nein lässt Blatt und Eingaben stehen."""

    WACHE = ('blatt("<h3>Tag</h3>"); blattWachen(() => frage("Änderungen verwerfen?", "Änderungen verwerfen", true, null, "Weiter bearbeiten"));'
             ' const fragt = () => DOM["#blatt-inh"].innerHTML.includes("Weiter bearbeiten");')
    EINGABE = 'DOM["#blatt-inh"].oninput();'

    def test_ohne_eingabe_schliesst_sofort(self):
        self.assertFalse(blatt_rechnen(f"{self.WACHE} blattZu(); return {OFFEN};"))

    def test_mit_eingabe_fragt_erst(self):
        self.assertEqual(blatt_rechnen(f"{self.WACHE} {self.EINGABE} blattZu(); return [{OFFEN}, fragt()];"), [True, True])

    def test_nein_laesst_eingaben_stehen_und_fragt_wieder(self):
        self.assertEqual(blatt_rechnen(f'{self.WACHE} {self.EINGABE} blattZu(); DOM["#frage-nein"].onclick(); const a = [{OFFEN}, {HTML}];'
                                       f' blattZu(); return [a, fragt()];'), [[True, "alt"], True])

    def test_ja_schliesst(self):
        self.assertFalse(blatt_rechnen(f'{self.WACHE} {self.EINGABE} blattZu(); DOM["#frage-ja"].onclick({{detail: 0}}); return {OFFEN};'))

    def test_zurueck_fragt_erst(self):
        self.assertEqual(blatt_rechnen(f"{self.WACHE} {self.EINGABE} history.back(); laufen(); return [{OFFEN}, fragt()];"), [True, True])

    def test_gespeichert_schliesst_ohne_frage(self):
        self.assertFalse(blatt_rechnen(f"{self.WACHE} {self.EINGABE} blattZuOhneFrage(); return {OFFEN};"))

    def test_neues_blatt_ohne_wache(self):
        self.assertFalse(blatt_rechnen(f'{self.WACHE} {self.EINGABE} blatt("<h3>Stempeluhr</h3>"); DOM["#blatt-inh"].oninput?.(); blattZu(); return {OFFEN};'))

    def test_tag_und_eintrag_im_blatt_wachen(self):
        tb = lesen("bausteine/tagblatt.js")
        self.assertIn("if (!ziel) { blatt(html); blattWachen(() => zeitVerwerfenFrage(datum)); return; }", tb)
        self.assertEqual(tb.count("blattWachen(() => zeitVerwerfenFrage(datum));"), 2)              # Tag und einzelner Eintrag
        self.assertNotIn("blattZu(); rueckgaengigZeigen", tb.replace("blattZuOhneFrage(); rueckgaengigZeigen", ""))   # Speichern fragt nicht
        self.assertIn("const geaendert = () => w.oninput?.();", tb)

    def test_abschnitt_blatt_wacht(self):
        az = lesen("seiten/einstellungen_arbeitszeit.js")
        self.assertIn("blattWachen(eingabenVerwerfenFrage);", block(az, "function abschnittBearbeiten("))
        self.assertIn("blattZuOhneFrage(); zeigen();", block(az, "async function abschnittSpeichern("))
        self.assertIn("const eingabenVerwerfenFrage = () => frage(EINGABEN_VERWERFEN_FRAGE, ZEIT_VERWERFEN_JA, true, null, ZEIT_VERWERFEN_NEIN);",
                      lesen("bausteine/zeitnavi.js"))

    def test_stempel_blaetter_wachen(self):
        su = lesen("stempeluhr.js")
        self.assertIn("blattWachen(eingabenVerwerfenFrage);", block(su, "function beginnKorrigieren("))
        self.assertIn("blattWachen(eingabenVerwerfenFrage);", block(su, "async function stempelBlatt("))
        self.assertIn("blattZuOhneFrage(); stempelAnzeige();", block(su, "function stempelUebernehmen("))
        self.assertIn("$(\"#s-hand\").onclick = () => { blattZuOhneFrage(); heuteEintragen(); };", su)

    def test_spalte_und_blatt_dieselbe_frage(self):
        self.assertIn("return frage(`Änderungen am", block(lesen("bausteine/zeitnavi.js"), "function zeitVerwerfenFrage("))
        self.assertIn("await zeitVerwerfenFrage(s.dataset.d)", block(lesen("bausteine/zeitnavi.js"), "async function zeitVerwerfenOk("))


class WeitereRueckfragen(unittest.TestCase):
    """Sync „alle Konflikte“ überschreibt Einträge: zerstörend; „Alles ersetzen“ einmal als Konstante."""

    def test_sync_alle_konflikte_ist_gefaehrlich(self):
        zeile = next(z for z in lesen("seiten/sync.js").splitlines() if "Bei allen Konflikten" in z)
        self.assertTrue(zeile.rstrip().endswith('"Einträge übernehmen", true))) return;'), zeile)

    def test_sicherung_ersetzen_als_konstante(self):
        s = lesen("seiten/sicherung.js")
        self.assertIn('const SICHERUNG_ERSETZEN_JA = "Alles ersetzen";', s)
        self.assertEqual(s.count('"Alles ersetzen"'), 1)
        self.assertEqual(s.count("SICHERUNG_ERSETZEN_JA, true)"), 3)

    def test_zugang_loeschen_als_konstante(self):
        g = lesen("seiten/einstellungen_geraete.js")
        self.assertIn('const ZUGANG_LOESCHEN = "Zugang löschen";', g)
        self.assertEqual(g.count('"Zugang löschen"'), 1)
        self.assertEqual(g.count("ZUGANG_LOESCHEN, true)"), 2)


class HilfeWieIstStand(unittest.TestCase):
    """Die Hilfe nennt das Rückgängig nach dem Verwerfen und den Knopf mit seinem neuen Namen."""

    def test_rueckgaengig_auch_nach_dem_verwerfen(self):
        self.assertIn("[[stempel]]<li>Es gilt auch für Kommen mit der Stempel-Taste, Gehen, Beginn korrigieren und <b>Laufende Zeit verwerfen</b>.</li>[[/]]", lesen("seiten/hilfe.js"))

    def test_tag_blatt_nennt_die_rueckfrage_beim_schliessen(self):
        self.assertIn("<p>Am Rechner steht der Tag rechts daneben.</p><ul><li>Enter springt zum nächsten Feld und speichert im letzten. Strg+Enter speichert immer.</li>"
                      "<li>Sind Eingaben noch nicht gespeichert, fragen <b>Schließen</b>, Esc, Tipp daneben und Zurück erst nach.</li>"
                      "<li>Am Rechner heißt der Knopf dafür <b>Änderungen verwerfen</b>.</li>", lesen("seiten/hilfe.js"))

    def test_kein_werktag_nennt_tag_leeren(self):
        h = lesen("seiten/hilfe.js")
        self.assertIn("Wähle eine andere Art (zum Beispiel Krank) oder <b>Tag leeren</b>.", h)
        self.assertNotIn("<b>Leeren</b>", h)


class VerwerfenMitRueckgaengig(unittest.TestCase):
    """POST /api/stempel „verwerfen“ merkt die alte Uhr: Rückgängig lässt sie mit demselben Beginn weiterlaufen."""

    def setUp(self):
        """Frische Datenbank, Regeln ab Werk."""
        from daten import konfig
        from tests.vorlage import frisch
        self.db = frisch()
        self.addCleanup(konfig.zuruecksetzen)

    def test_rueckgaengig_startet_die_uhr_wieder(self):
        from daten import rueckgaengig
        from routen.routen_zeiten import einbuchen, verwerfen_mit_rueckgaengig
        einbuchen(self.db, {"aktion": "start", "art": "ho", "beginn": "08:00"}, datetime(2030, 3, 5, 9, 0))
        uhr = self.db.stempel_lesen()
        r = verwerfen_mit_rueckgaengig(self.db, datetime(2030, 3, 5, 10, 0))
        self.assertFalse(r["laeuft"])
        self.assertIsNone(self.db.stempel_lesen())
        self.assertEqual(r["rueckgaengig"]["text"], "Laufende Zeit verworfen, nichts gebucht (Kommen um 08:00 Uhr).")
        rueckgaengig.anwenden(self.db, r["rueckgaengig"]["id"])
        self.assertEqual(self.db.stempel_lesen(), uhr)

    def verworfen_dann(self, schritt):
        """Bucht 08:00 Kommen, verwirft um 10:00, führt schritt(db) aus; Rückgabe (Kennung, Uhr und Tage des Jahres nach dem Schritt).
        Die Uhr von Rückgängig steht auf 10:10 desselben Tages, sonst läge „jetzt“ vor dem Beginn der alten Uhr und nichts schnitte sie."""
        from daten import rueckgaengig
        from routen.routen_zeiten import einbuchen, verwerfen_mit_rueckgaengig
        uhr = mock.patch.object(rueckgaengig, "_jetzt", return_value=datetime(2030, 3, 5, 10, 10).astimezone(timezone.utc))
        uhr.start()
        self.addCleanup(uhr.stop)
        einbuchen(self.db, {"aktion": "start", "art": "ho", "beginn": "08:00"}, datetime(2030, 3, 5, 9, 0))
        kennung = verwerfen_mit_rueckgaengig(self.db, datetime(2030, 3, 5, 10, 0))["rueckgaengig"]["id"]
        schritt(self.db)
        return kennung, (self.db.stempel_lesen(), self.db.tage(2030))

    def assert_abgelehnt(self, kennung, stand, status=409):
        """anwenden lehnt mit status ab und ändert weder Uhr noch Tage."""
        from daten import rueckgaengig
        with self.assertRaises(rueckgaengig.RueckgaengigFehler) as f:
            rueckgaengig.anwenden(self.db, kennung)
        self.assertEqual(f.exception.status, status)
        self.assertEqual((self.db.stempel_lesen(), self.db.tage(2030)), stand)

    def test_nach_neuem_kommen_abgelehnt(self):
        # Kommen merkt sein eigenes Rückgängig und ersetzt das des Verwerfens (nur eine Stufe): die alte Kennung ist verbraucht, 410
        from routen.routen_zeiten import einbuchen
        self.assert_abgelehnt(*self.verworfen_dann(lambda db: einbuchen(db, {"aktion": "start", "art": "dst", "beginn": "10:05"}, datetime(2030, 3, 5, 10, 5))), 410)

    def test_kommen_ohne_eigenes_rueckgaengig_abgelehnt(self):
        # stempel.start schreibt die Uhr, ohne Rückgängig zu merken: zuruecksetzen erkennt die geänderte Uhr, 409
        from daten import stempel
        self.assert_abgelehnt(*self.verworfen_dann(lambda db: stempel.start(db, "dst", datetime(2030, 3, 5, 10, 5))))

    def test_tag_schneidet_die_alte_uhr_abgelehnt(self):
        from routen.routen_zeiten import tag_speichern
        self.assert_abgelehnt(*self.verworfen_dann(lambda db: tag_speichern(db, {"datum": "2030-03-05", "kommen": "08:30", "gehen": "09:30", "ort": "ho"},
                                                                            jetzt=datetime(2030, 3, 5, 10, 5))))

    def test_ohne_laufende_uhr_nichts_zu_merken(self):
        from routen.routen_zeiten import verwerfen_mit_rueckgaengig
        self.assertIsNone(verwerfen_mit_rueckgaengig(self.db, datetime(2030, 3, 5, 10, 0))["rueckgaengig"])

    def test_route_nutzt_den_weg(self):
        with open(os.path.join(os.path.dirname(HIER), "app", "routen", "routen_zeiten.py"), encoding="utf-8") as f:
            self.assertIn("return verwerfen_mit_rueckgaengig(db, jetzt)", f.read())



class RueckfrageText(unittest.TestCase):
    """D38: Die Folgen einer Rückfrage sind ihr Haupttext: lesbar groß in --tx-2 (nicht Fußnote .hinweis), am Handy mittig wie der Titel."""

    def test_eigene_klasse_statt_hinweis(self):
        """frage() setzt den Text als p.frage-text; die Kennungen frage-text-n für aria-describedby bleiben."""
        js = block(lesen("bausteine/blatt.js"), "function frage(")
        self.assertIn('`<p class="frage-text" id="frage-text-${i}">', js)
        self.assertNotIn('<p class="hinweis" id="frage-text-', js)

    def test_groesse_farbe_und_handy_mittig(self):
        """Schrift --schrift-5 in --tx-2, am Handy text-align:center wie #blatt h3."""
        css = lesen("grundlage.css").replace(" ", "")
        self.assertIn("#blatt.frage-text{font-size:var(--schrift-5);color:var(--tx-2)", css)
        self.assertIn("body[data-design=handy]#blatt.frage-text{text-align:center}", css)


if __name__ == "__main__":
    unittest.main()
