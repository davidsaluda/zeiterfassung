# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gemeinsame Bausteine der Oberfläche (Release 25.11.2026, Abschnitt J und K7): Kopf ‹ Titel ›, Quote-Kopf, Segment-Umschalter, Wert-Zeile,
Leer-Zustand und die Tageszeile des Monats. Die Bausteine laufen in Node; dass die Seiten sie nutzen und keine eigene Kopie mehr haben, prüfen
Ausschnitte des Quelltexts."""
import json
import os
import re
import shutil
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import lesen  # noqa: E402
from test_ui_zeit import STUBS, TAGBLATT, node, tag  # noqa: E402

RING = "const ring = (q, t, rot) => `<i class=\"ring${rot ? \" rot\" : \"\"}\">${t}</i>`;"
SEITEN = ("seiten/monat.js", "seiten/jahr.js", "seiten/start.js", "seiten/woche.js", "seiten/tag.js", "seiten/horest.js")


def monat_zeile(t: dict, heute: str = "2026-11-18") -> str:
    """HTML der Tageszeile im Monat (rechts Soll statt Saldo) für den Tag t, heute wie angegeben."""
    return node(TAGBLATT, f"tagZeileHtml({json.dumps(t)}, {json.dumps(heute)}, saldoKlasse, false, true)", vorher=STUBS)


def baustein(aufruf: str, konfig: dict = None) -> object:
    """Ergebnis eines Bausteins der Grundlage (die Helfer kommen über HELFER aus dem Quelltext)."""
    return node(TAGBLATT, aufruf, konfig=konfig, vorher=STUBS + RING)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class MonatsZeile(unittest.TestCase):
    """J6: Der Monat nutzt die Tageszeile der Woche; rechts steht das Soll statt des Saldos. Einzige sichtbare Änderung: ein leerer Tag nach heute
    zeigt blass „Soll hh:mm“ statt „noch nichts eingetragen“ (das Soll steht dann nicht noch einmal rechts)."""

    def test_spaeterer_leerer_tag_zeigt_soll_einmal(self):
        html = monat_zeile(tag("2026-11-19"))
        self.assertIn('<span class="leer-tag soll-spaeter">Soll 08:00</span>', html)
        self.assertNotIn("noch nichts eingetragen", html)
        self.assertEqual(html.count("Soll 08:00"), 1)

    def test_heute_und_frueher_bleibt_der_hinweis(self):
        for d in ("2026-11-18", "2026-11-02"):
            html = monat_zeile(tag(d))
            self.assertIn("noch nichts eingetragen", html, d)
            self.assertIn("<small>Soll 08:00</small>", html, d)

    def test_mit_eintrag_rechts_ist_und_soll_ohne_saldo(self):
        html = monat_zeile(tag("2026-11-02", ho="07:30", ist_min=450, ist_soll_min=450, saldo="−00:30", saldo_min=-30))
        self.assertIn("07:30<small>Soll 08:00</small>", html)
        self.assertNotIn('class="saldo', html)

    def test_geplanter_urlaub_spaeter_mit_soll_rechts(self):
        """Ein späterer Tag mit Eintrag zeigt seine Art; rechts bleibt das Soll fürs Konto (wie bisher)."""
        html = monat_zeile(tag("2026-11-30", art="urlaub", soll_konto_min=0))
        self.assertIn("a-urlaub", html)
        self.assertNotIn("Soll", html)

    def test_elternzeit_null_minuten_und_freie_tage_leer(self):
        """Elternzeit mit 0 Stunden (kein Soll-Tag), Wochenende und Feiertag am Jahreswechsel: weder Hinweis noch Soll."""
        for t in (tag("2026-12-29", soll=False, soll_konto_min=0), tag("2026-12-27", frei=True, soll=False, soll_konto_min=0),
                  tag("2027-01-01", frei=True, soll=False, soll_konto_min=0, feiertag="Neujahr")):
            html = monat_zeile(t, heute="2026-12-20")
            self.assertNotIn("noch nichts eingetragen", html, t["datum"])
            self.assertNotIn("Soll", html, t["datum"])

    def test_schaltjahr_letzter_februar_spaeter(self):
        html = monat_zeile(tag("2028-02-29", soll_konto_min=240), heute="2028-02-28")
        self.assertIn("Soll 04:00", html)
        self.assertEqual(html.count("Soll 04:00"), 1)

    def test_woche_unveraendert(self):
        """Ohne den neuen Schalter bleibt die Zeile der Woche wie bisher (rechts der Saldo)."""
        t = tag("2026-11-02", ho="08:30", ist_min=510, ist_soll_min=510, saldo="+00:30", saldo_min=30)
        html = node(TAGBLATT, f"tagZeileHtml({json.dumps(t)}, '2026-11-18', saldoKlasse)", vorher=STUBS)
        self.assertIn('<small class="saldo plus">+00:30</small>', html)
        self.assertNotIn("Soll", html)

    def test_monat_hat_keine_eigene_zeile_mehr(self):
        js = lesen("seiten/monat.js")
        self.assertIn("tagZeileHtml(", js)
        self.assertNotIn("noch nichts eingetragen", js)
        self.assertNotIn('<div class="dat">', js)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class QuoteKopf(unittest.TestCase):
    """K7/K7b/J2: ein Quote-Kopf (Ring links, Titel und Werte rechts daneben) für Monat, Jahr und die Kacheln „Quote Monat“ und „Quote Jahr“."""

    def test_ring_links_text_rechts(self):
        html = baustein("quoteKopfHtml(0.5, '50 %', false, '<b>November</b>', '<span>Ist</span>', '<span class=\"chip\">x</span>')")
        self.assertEqual(html, '<div class="hero"><i class="ring">50 %</i><div class="txt"><b>November</b><span>Ist</span><span class="chip">x</span></div></div>')

    def test_ohne_ring(self):
        """Ein Ort (ohne Quote) oder Jahr ohne Prognose: nur der Text."""
        html = baustein("quoteKopfHtml(0.5, '50 %', true, '<b>2026</b>', '<span>Ist</span>', '', false)")
        self.assertEqual(html, '<div class="hero"><div class="txt"><b>2026</b><span>Ist</span></div></div>')

    def test_alle_vier_stellen_nutzen_ihn(self):
        self.assertIn("quoteKopfHtml(", lesen("seiten/monat.js"))
        self.assertIn("quoteKopfHtml(", lesen("seiten/jahr.js"))
        start = lesen("seiten/start.js")
        self.assertEqual(start.count("quoteKopfHtml("), 1)   # eine Quote-Karte je Zeitraum über quoteKarte (Plan 09.12.2026)
        self.assertNotIn("ring-klein", start)
        for s in SEITEN:
            self.assertNotIn('<div class="hero">', lesen(s), s)

    def test_monat_bricht_am_handy_nicht_mehr_unter_den_ring(self):
        """Der Text durfte nicht schmaler werden als sein längstes Stück (min-content); mit der Marke am Stück rückte er bei 375 px unter den Ring."""
        css = lesen("seiten/monat.css")
        self.assertNotIn("body[data-seite=monat] .hero .txt{min-width:min-content}", css)
        self.assertNotIn(".dash .ring-klein", lesen("seiten/start.css"))


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class KopfUndAuswahl(unittest.TestCase):
    """J1 Kopf ‹ Titel › mit Kalender und „Heute“, J3 Segment-Umschalter, J4 Wert-Zeile, J7 Leer-Zustand."""

    def test_kopf_zeit(self):
        html = baustein("kopfHtml('woche', '<span>KW 47</span>', 'w-kal', '2026-11-18')")
        for teil in ('data-klick="zeitBlaettern" data-arg="[-1]" aria-label="Vorherige Woche"', "<h2 class=\"kw-kopf\"><span>KW 47</span></h2>",
                     'data-klick="zeitKalender" data-arg="[&quot;#w-kal&quot;]" aria-label="Woche im Kalender wählen"',
                     'id="w-kal" type="date" value="2026-11-18" min="1970-01-01" max="2200-12-31" data-wechsel="zeitKalenderDatum"',
                     'class="heute-knopf" data-klick="zeitHeute"', 'aria-label="Nächste Woche"'):
            self.assertIn(teil, html)

    def test_kopf_spielraum_mit_eigener_kalender_id(self):
        html = baustein("kopfHtml('monat', 'November 2026', 'h-kal', '2026-11-01', KOPF_SPIELRAUM)")
        for teil in ('data-klick="monatBlaettern" data-arg="[-1,false]"', 'data-klick="zeitKalender" data-arg="[&quot;#h-kal&quot;]"',
                     'id="h-kal"', 'data-wechsel="monatDatum"', 'data-klick="zuHeute"'):
            self.assertIn(teil, html)

    def test_kopf_eine_quelle(self):
        for s in ("seiten/tag.js", "seiten/woche.js", "seiten/monat.js", "seiten/horest.js"):
            js = lesen(s)
            self.assertIn("kopfHtml(", js, s)
            self.assertNotIn("kal-wahl", js, s)
        self.assertNotIn("function monatKalender", lesen("grundlage.js"))

    def test_segment_mit_aria(self):
        html = baustein("segHtml([['a', 'Eins'], ['b', 'Zwei']], 'b', {label: 'Ansicht', klick: 'monatAnsicht'})")
        self.assertEqual(html, '<div class="seg" role="group" aria-label="Ansicht"><button type="button" class="" aria-pressed="false" data-klick="monatAnsicht" data-arg="[&quot;a&quot;]">Eins</button>'
                               '<button type="button" class="on" aria-pressed="true" data-klick="monatAnsicht" data-arg="[&quot;b&quot;]">Zwei</button></div>')

    def test_segment_mit_data_v_und_id(self):
        html = baustein("segHtml([['ho', 'Homeoffice']], 'ho', {id: 'e-ort'})")
        self.assertEqual(html, '<div class="seg" id="e-ort" role="group"><button type="button" class="on" aria-pressed="true" data-v="ho">Homeoffice</button></div>')

    def test_wert_zeile(self):
        self.assertEqual(baustein("wertZeile('Ist', '08:00')"), '<div class="zeile gr"><span>Ist</span><b>08:00</b></div>')
        self.assertEqual(baustein("wertZeile('Saldo', '+00:30', 'saldo plus')"), '<div class="zeile gr"><span>Saldo</span><b class="saldo plus">+00:30</b></div>')

    def test_leer_zustand(self):
        self.assertEqual(baustein("leerHtml('Keine.')"), '<div class="leer">Keine.</div>')
        self.assertEqual(baustein("leerHtml('Nichts', 'p')"), '<p class="leer">Nichts</p>')

    def test_keine_eigenen_kopien_mehr(self):
        """Die bisherigen Einzel-Helfer der Seiten sind weg."""
        self.assertNotIn("const z = (t, v", lesen("seiten/sondertage.js"))
        self.assertNotIn("const z = (t, v", lesen("seiten/urlaub.js"))
        for s in ("seiten/monat.js", "seiten/urlaub.js"):
            self.assertNotIn('<div class="seg', lesen(s), s)
        alle = "".join(lesen(s) for s in ("seiten/steuer.js", "seiten/krank.js", "seiten/export.js", "seiten/monatsnachweis.js", "seiten/urlaub.js",
                                         "seiten/einstellungen_arbeitszeit.js"))
        self.assertIsNone(re.search(r'<div class="leer">', alle))


class ZeitformatOhneNeuzeichnen(unittest.TestCase):
    """K (Rest): Die Wahl des Zeitformats zeichnet die Seite nicht neu (wie die Akzentfarbe, A4): kein Sprung, der Fokus bleibt."""

    def test_setzen_ohne_zeigen(self):
        js = lesen("seiten/einstellungen_aussehen.js")
        start = js.index("async function zeitformatSetzen")
        rumpf = js[start:js.index("\n}", start)]
        self.assertNotIn("zeigen()", rumpf)
        self.assertIn("wahlZeigen(", rumpf)
        self.assertIn("seitenCacheLeeren()", rumpf)


if __name__ == "__main__":
    unittest.main()
