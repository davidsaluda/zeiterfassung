# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Bildfunde der Runde 2.9-d4d (Team bfb): Homeoffice, Sync, Krank, Übersicht und Seitenleiste.

Eigene Datei, weil andere Teams parallel an test_design.py und test_design_d4*.py anfügen."""
import os
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from test_design import alle_stile, bloecke, norm, seiten_css  # noqa: E402

WEB = "body[data-design=web]"


def regel(css: str, kopf: str) -> str:
    """Alle Inhalte der Regeln mit genau diesem Kopf, zusammengefügt."""
    return "".join(bloecke(css, kopf))


class HilfeKnopfAmHandy(unittest.TestCase):
    """Funde 3/4: Am Handy stand das „?“ ohne runden Chip 20 bis 60 px hinter dem Label, bei umbrochenem Label fast am Wert."""

    def test_chip_sichtbar_tippflaeche_44(self):
        """Die Tippfläche bleibt 44 px; sichtbar ist nur der innere runde Chip (28 px), die negativen Ränder halten die Zeile so hoch wie am Web.
        Seit Sichtung 08.12.2026 gilt die Regel in beiden Designs (body[data-design]), also auch am Handy."""
        knopf = regel(alle_stile(), "body[data-design].hilfe-knopf")
        for teil in ("width:44px", "height:44px", "padding:8px", "background-clip:content-box", "margin:-8px-8px-8px-2px"):
            with self.subTest(teil=teil):
                self.assertIn(teil, knopf)
        self.assertNotIn("background:transparent", knopf)

    def test_fragezeichen_folgt_dem_letzten_wort(self):
        """Das Label fließt als Text, das „?“ steht direkt hinter dem letzten Wort, auch wenn das Label umbricht."""
        css = norm(seiten_css(["horest"]))
        self.assertIn("display:block", regel(css, ".zeile>.mit-hilfe"))
        self.assertIn("vertical-align:middle", regel(css, ".mit-hilfe.hilfe-knopf"))


class SyncAbstaende(unittest.TestCase):
    """Funde 5 und 7: Am Web klebten Schrittzeile und Fehlerkasten an Überschrift und Knopf, am Handy nicht."""

    def setUp(self):
        """Liest die Stile der Seite Sync."""
        self.css = norm(seiten_css(["sync"]))

    def test_schrittzeile_mit_luft_ueber_der_ueberschrift(self):
        """D36: Zwischen Schrittzeile und Schrittfrage liegt der obere Rand der Frage (--a-3)."""
        self.assertIn("margin:var(--a-3)0var(--a-1)", regel(self.css, "#sync-schritt-titel"))

    def test_fehler_mit_luft_unter_dem_knopf(self):
        """Seit 17.12.2026 gilt die gemeinsame Regel aus grundlage.css (FehlerkastenAbstand), keine eigene Regel je Kasten."""
        self.assertNotIn(".knoepfe+#sync-meldung>.fehler", self.css)


# Fehlerkasten hinter irgendeinem Element, oder als erstes in seinem Meldungs-Kasten dahinter (formFehler, innerHTML = meldung(...));
# nicht in einer .zeile (Flex mit gap, sonst doppelter Abstand wie beim Gerätenamen in Sync), nicht als erstes in einer Karte
# (eigener Innenrand, Suche) und nicht hinter einer Überschrift nur für Bildschirmleser (.sr, Fehlerseite)
FEHLER_NACH_ELEMENT = (":not(.zeile)>:not(.sr)+.fehler,"
                       ":not(.zeile)>:not(.sr)+div:not(.card)>.fehler:first-child")
# Abstand zwischen Feldern: oberer Rand von label (grundlage.css), gleich dem unteren Rand von .fehler
FELD_ABSTAND = "12px"
# Kasten im Tag (#e-fehler) vor „Tag leeren“ (Blatt) oder der Knopfzeile (Spalte am Rechner)
FEHLER_VOR_TAG_FUSS = ":is(#blatt,#tag-daneben)#e-fehler:has(>.fehler)+:is(.knopf-weg,.knoepfe)"
# Höhe der festen Knopfleiste der Spalte ohne ihre zwei Knöpfe: Linie 1 + Polster 14 und 16 + Lücke 8 (grundlage.css)
LEISTE_OHNE_KNOEPFE = "39px"
# Gemessene Höhe der festen Knopfleiste der Spalte (tagblatt.js, an der Karte)
LEISTE_HOEHE = "--leiste-hoehe"
# Höhe von „Tag leeren“ (.knopf-weg, grundlage.css)
KNOPF_WEG_HOEHE = "44px"


class FehlerkastenAbstand(unittest.TestCase):
    """Bildprüfung 17.12.2026: Der rote Kasten klebte am Passwortfeld (Sync, Eigener Server: Anmeldung und Adresse) und am Web
    am Knopf Wiederherstellen; .fehler hat nur einen unteren Rand. Zweite Bildprüfung 17.12.2026 13:18: auch unter einem
    aufgeklappten summary (E-Mail-Versand), unter Trennlinien (Sync-Status) und unter dem Notizfeld im Tag-Blatt. Eine Regel
    für jeden Vorgänger, beide Designs, ganzer Pixel."""

    def test_eine_regel_fuer_jeden_vorgaenger(self):
        """Gilt hinter jedem Element, nicht nur hinter Feld, Passwort-Formular und Knopfzeile; ohne Design-Schalter."""
        self.assertIn("margin-top:" + FELD_ABSTAND, regel(alle_stile(), FEHLER_NACH_ELEMENT))

    def test_oben_wie_unten(self):
        """Ausgewogen: oben derselbe Abstand wie unten am Kasten und wie zwischen Feldern (label oben)."""
        stile = alle_stile()
        self.assertIn("margin-bottom:" + FELD_ABSTAND, regel(stile, ".fehler"))
        self.assertIn("margin:" + FELD_ABSTAND + "04px", regel(stile, "label"))

    def test_alte_aufzaehlung_der_vorgaenger_weg(self):
        """Die Liste input, select, .pw-form, .knoepfe ließ summary, Trennlinien und das Tag-Blatt aus."""
        self.assertNotIn(":is(input,select,.pw-form,.knoepfe)+.fehler", alle_stile())

    def test_keine_eigenen_regeln_je_kasten(self):
        """Die früheren Regeln nur für #sync-meldung und #app-pruefen-ergebnis am Web sind in der gemeinsamen aufgegangen."""
        stile = alle_stile()
        for alt in (WEB + ".knoepfe+#sync-meldung>.fehler", WEB + ".knoepfe+#app-pruefen-ergebnis>.fehler"):
            with self.subTest(alt=alt):
                self.assertNotIn(alt, stile)

    def test_im_tag_unten_wie_oben(self):
        """Runde 2: Unter dem Kasten im Tag klebte „Tag leeren“ mit 20 px (Blatt) bzw. die Knopfzeile mit 14 px (Spalte, eine Spalte)
        am Kasten; dahinter gilt derselbe Abstand wie oben (--a-3)."""
        stile = alle_stile()
        self.assertIn("--a-3:" + FELD_ABSTAND, stile)
        self.assertIn("margin-top:var(--a-3)", regel(stile, FEHLER_VOR_TAG_FUSS))

    def test_blatt_rollt_tag_leeren_ganz_ins_bild(self):
        """Runde 2: Am Handy lag die Linie über „Tag leeren“ nach dem Rollen 3 px über der Linie des festen Fußes (zwei Linien).
        formFehler rollt den Kasten so, dass „Tag leeren“ (44 px) samt Abstand darüber ganz über dem Fuß steht."""
        self.assertIn("scroll-margin-bottom:calc(var(--a-3)+" + KNOPF_WEG_HOEHE + ")", regel(alle_stile(), "#blatt#e-fehler"))
        self.assertIn("min-height:" + KNOPF_WEG_HOEHE, regel(alle_stile(), "#blatt.knopf-weg,#tag-daneben.knopf-weg"))

    def test_spalte_rollt_kasten_mit_abstand_ueber_die_leiste(self):
        """Runde 2: Am Web (feste Knopfleiste der Spalte) rollte formFehler den Kasten nur 9 px über die Leiste: scroll-padding-bottom
        war 2 Knöpfe + 48 px, die Leiste ist 2 Knöpfe + 39 px (Linie 1, Polster 14 und 16, Lücke 8) hoch; dazu kommt der Abstand --a-3."""
        spalte = regel(alle_stile(), WEB + "#tag-daneben:not([hidden])>.card")
        self.assertIn("scroll-padding-bottom:calc(var(" + LEISTE_HOEHE + ",calc(2*var(--h)+" + LEISTE_OHNE_KNOEPFE + "))+var(--a-3))", spalte)


    def test_spalte_misst_die_hoehe_der_leiste(self):
        """Folgepunkte Tag-Spalte (19.12.2026): Die feste Rechnung (2 Knöpfe + 39 px) reichte nur bis Schrift 130 %; ab rund 200 % bricht ein Knopf
        um, mit „Speichern und weiter“ sind es drei Knöpfe. tagblatt.js beobachtet die Leiste der Spalte (ResizeObserver) und schreibt ihre Höhe
        auf ganze Pixel aufgerundet als Variable an die Karte; die feste Rechnung bleibt nur der Wert bis zur ersten Messung."""
        js = open(os.path.join(HIER, "..", "app", "web", "bausteine", "tagblatt.js"), encoding="utf-8").read()
        self.assertIn("new ResizeObserver(", js)
        self.assertIn('setProperty("' + LEISTE_HOEHE + '"', js)
        self.assertIn("Math.ceil(", js)
        zeile = next(z for z in open(os.path.join(HIER, "..", "app", "web", "grundlage.css"), encoding="utf-8")
                     if z.startswith(WEB + " #tag-daneben:not([hidden])>.card{"))
        self.assertNotIn("Gilt bis Schrift 130 %", zeile)

    def test_fokus_messung_kennt_rollende_vorfahren(self):
        """Folgepunkte Tag-Spalte (17.12.2026, Punkt 1): Die Design-Prüfung maß das Feld mit Fokus nur gegen das Fenster; in der rollenden Karte der
        Spalte lag es nach einer Meldung darüber, ohne Befund. Die Messung schneidet den sichtbaren Bereich mit jedem rollenden Vorfahren."""
        zeile = next(z for z in open(os.path.join(HIER, "..", "doku", "design_pruefung.js"), encoding="utf-8") if "f.fokus.push(" in z)
        self.assertIn("rollFenster(akt)", zeile)
        quelle = open(os.path.join(HIER, "..", "doku", "design_pruefung.js"), encoding="utf-8").read()
        self.assertIn("overflowY", quelle[quelle.index("const rollFenster"):quelle.index("const rollFenster") + 600])


class KrankLeertext(unittest.TestCase):
    """Fund 6: Der Leertext im Raster .phasen belegte am Web nur die erste Spalte."""

    def test_leertext_ueber_alle_spalten(self):
        self.assertIn("grid-column:1/-1", regel(norm(seiten_css(["krank"])), ".phasen>.leer"))


class ZutunKnoepfeEinheitlich(unittest.TestCase):
    """Fund 14 (Hauptknopf gleich breit) ist durch Design-Fund D1 (12.12.2026) abgelöst: auch der eine Hauptknopf bleibt in Textbreite, kein Balken
    (die allgemeine Regel .knoepfe .prim{flex:1 0 auto} streckte ihn am Web über die ganze Zeile)."""

    def test_kein_balken_fuer_den_hauptknopf(self):
        self.assertIn("flex:01auto", regel(norm(seiten_css(["start"])), ".dash.zutun.knoepfe>.prim"))


class ZahlAnDerSymbolecke(unittest.TestCase):
    """Fund 15: Die Zahl am Symbol der Seitenleiste deckte das Dach des Hauses ab; sie sitzt jetzt über der rechten oberen Ecke."""

    def test_zahl_ueber_der_ecke(self):
        zahl = regel(alle_stile(), "#seitennav.zahl")
        self.assertIn("top:calc(50%-var(--symbol)/2-14px)", zahl)
        self.assertIn("left:calc(var(--nav-polster)+var(--symbol)+8px)", zahl)


if __name__ == "__main__":
    unittest.main()
