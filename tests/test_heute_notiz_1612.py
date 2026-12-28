# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Notiz zum Tag in der Karte „Heute“ (Entscheidung des Entwicklers 16.12.2026): ein Textknopf „Notiz“ bzw. die erste Zeile der Anmerkung von heute,
ein Tipp öffnet ein Feld in der Karte. Gespeichert wird über PUT /tag wie im Tag-Blatt (eine Logik im Dienst); der Tag geht dafür unverändert mit,
nur die Anmerkung ändert sich. Ein Tag nur mit Anmerkung entsteht wie im Tag-Blatt."""
import json
import os
import sys
import unittest
from datetime import date, datetime

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "app"))
sys.path.insert(0, HIER)
from daten import stempel  # noqa: E402
from kern import bericht  # noqa: E402
from routen.routen_zeiten import tag_mit_rueckgaengig, tag_speichern  # noqa: E402
from tests.vorlage import frisch  # noqa: E402
from webtext import block, lesen  # noqa: E402
from test_uebersicht_kacheln import MIT_NODE, laeuft, node  # noqa: E402
import test_ui_zeit  # noqa: E402

TAG = date(2030, 3, 12)                      # Dienstag, KW 11 (der 5.3. ist Faschingsdienstag mit kürzerem Soll)
KW = (2030, 11)
# Die README der Weitergabe ist eine eigene Fassung; der Doku-Test gilt nur im Quellprojekt (wie test_design_seiten_0912)
NUR_QUELLPROJEKT = unittest.skipUnless(os.path.isfile(os.path.join(HIER, "..", "WEITERGABE.md")), "nur im Quellprojekt")
FELDER = ("ho", "dst", "art", "konto", "attest", "freigabe", "kommen", "gehen", "pause", "befreit")


def karte(t: dict, **kw) -> str:
    """HTML der Karte Heute für den Tag t (Uhr aus, Arbeitstag)."""
    return node(f"heuteKarte(stempelDaten || {{laeuft: false, heute: {{}}}}, {{soll_tag: 480}}, {json.dumps(t)}, 'Mittwoch'{kw.get('rest', '')})",
                stempel=kw.get("stempel"))


def start_zeilen(*anfaenge: str) -> str:
    """Einzeilige Festlegungen aus start.js, die mit einem der anfaenge beginnen."""
    return "\n".join(z for z in lesen("seiten/start.js").splitlines() if z.startswith(anfaenge))


def nutzlast(z: dict, notiz: str) -> dict:
    """Nutzlast, die die Karte Heute für den Tag z (GET /woche der Seite Tag) und die neue Anmerkung an PUT /tag schickt."""
    vorher = test_ui_zeit.STUBS + "\n" + block(lesen("seiten/start.js"), "function heuteNotizDaten(")
    return test_ui_zeit.node(test_ui_zeit.TAGBLATT, f"heuteNotizDaten({json.dumps(z)}, {json.dumps(notiz)})", vorher=vorher)


def nur_im_blatt(z: dict) -> bool:
    """Ob die Notiz des Tages z nur über das Tag-Blatt geht (notizNurImBlatt)."""
    return test_ui_zeit.node(test_ui_zeit.TAGBLATT, f"notizNurImBlatt({json.dumps(z)})",
                             vorher=test_ui_zeit.STUBS + "\n" + start_zeilen("const notizNurImBlatt "))


@MIT_NODE
class KnopfInDerKarte(unittest.TestCase):
    """Textknopf und Feld in der Karte Heute."""

    def test_ohne_anmerkung_heisst_er_notiz(self):
        html = karte({"datum": "2026-11-18"})
        self.assertRegex(html, r'<button type="button" class="leise" id="hk-notiz-knopf" aria-label="Notiz zu heute schreiben"><svg[^>]*aria-hidden="true">.*?</svg><span>Notiz</span></button>')
        self.assertIn('<label for="hk-notiz-text"', html)
        self.assertRegex(html, r'<div id="hk-notiz-form"[^>]* hidden>')                     # erst ein Tipp öffnet das Feld

    def test_mit_anmerkung_zeigt_er_sie_maskiert(self):
        html = karte({"datum": "2026-11-18", "notiz": "Arzt <b>10</b> & \"Zahn\""})
        self.assertIn("<span>Arzt &lt;b&gt;10&lt;/b&gt; &amp; &quot;Zahn&quot;</span></button>", html)
        self.assertIn('aria-label="Notiz zu heute: Arzt &lt;b&gt;10&lt;/b&gt; &amp; &quot;Zahn&quot;. Ändern"', html)
        self.assertIn('value="Arzt &lt;b&gt;10&lt;/b&gt; &amp; &quot;Zahn&quot;"', html)
        self.assertNotIn("<b>10", html)

    def test_nur_erste_zeile(self):
        html = karte({"datum": "2026-11-18", "notiz": "Erste\nZweite"})
        self.assertIn("<span>Erste</span></button>", html)

    def test_tag_nur_fuers_blatt(self):
        """Zeit ohne einzelne Einträge (Homeoffice und Büro in einem Kommen–Gehen): der Knopf öffnet das Tag-Blatt statt des Felds."""
        self.assertIn('id="hk-notiz-knopf" data-blatt', karte({"datum": "2026-11-18", "ist_min": 480}))
        self.assertNotIn("data-blatt", karte({"datum": "2026-11-18", "ist_min": 480, "eintraege": [{"art": "ho", "kommen": "08:00"}]}))

    def test_auch_mit_laufender_uhr(self):
        self.assertIn('id="hk-notiz-knopf"', karte({"datum": "2026-11-18"}, stempel=laeuft()))

    def test_nicht_in_der_einrichtung(self):
        """Neben der Karte „Erster Start“ kein Knopf: Eine Notiz machte die App „nicht leer“, die Einrichtung verschwände."""
        self.assertNotIn("hk-notiz", karte({"datum": "2026-11-18"}, rest=", false, false"))

    def test_bedienung_gebunden(self):
        """Tipp, Speichern und Abbrechen werden nach dem Zeichnen gebunden (nachher des Live-Stands), Enter speichert, Escape verwirft."""
        js = lesen("seiten/start.js")
        self.assertRegex(js, r"const nachherSeite = \(\) => \{[^\n]*heuteNotizBinden\(\)")
        rumpf = js[js.index("function heuteNotizBinden("):]
        rumpf = rumpf[:rumpf.index("\n}\n")]
        for teil in ('"Enter"', '"Escape"', "#hk-notiz-ok", "#hk-notiz-zu", "gesperrt(heuteNotizSpeichern)"):
            self.assertIn(teil, rumpf)

    def test_speichern_holt_den_tag_frisch(self):
        """Gespeichert wird mit dem Stand von GET /woche beim Speichern (Kommen, Gehen oder Sync seit dem Zeichnen bleiben), über PUT /tag."""
        js = lesen("seiten/start.js")
        rumpf = js[js.index("async function heuteNotizSpeichern("):]
        rumpf = rumpf[:rumpf.index("\n}\n")]
        self.assertIn("await heuteWocheLaden(isoZuDatum(datum))", rumpf)
        self.assertIn('api("GET", `/woche/${kwJ}/${kw}`)', js[js.index("function heuteWocheLaden("):])
        self.assertRegex(rumpf, r'api\("PUT", "/tag", heuteNotizDaten\(')
        self.assertIn("rueckgaengigZeigen(", rumpf)
        self.assertIn("formFehler(", rumpf)


@MIT_NODE
class NurDieNotizAendertSich(unittest.TestCase):
    """Rundlauf: GET /woche (Seite Tag) → Nutzlast der Karte → PUT /tag. Alle Felder und die Einträge des Tages bleiben, nur die Anmerkung ist neu."""

    def setUp(self):
        """Frische Datenbank (Vorlage, keine echten Daten)."""
        self.db = frisch()

    def gespeichert(self):
        """Der Testtag als Feld-Tupel (FELDER) samt Anmerkung, None ohne Zeile."""
        t = next((t for t in self.db.tage(TAG.year) if t.datum == TAG), None)
        return t and ({f: getattr(t, f) for f in FELDER}, t.notiz)

    def eintraege(self):
        """Einzelne Einträge des Testtags, wie der Dienst sie liest (stempel.eintraege; Stunden ohne Uhrzeit stehen danach ausdrücklich in der Liste)."""
        return stempel.eintraege(self.db, next((t for t in self.db.tage(TAG.year) if t.datum == TAG), None))

    def tag(self, jetzt=None):
        """Der Testtag aus GET /woche, wie die Route ihn für die Seite Tag liefert (jetzt: laufende Uhr wie „Gehen“ zu dieser Zeit)."""
        w = stempel.mit_eintraegen(self.db, bericht.woche(self.db, *KW), "hhmm", seite_tag=True, jetzt=jetzt)
        return next(z for z in w["tage"] if z["datum"] == TAG.isoformat())

    def rundlauf(self, notiz="Zahnarzt 10 Uhr", jetzt=None):
        """Speichert die Notiz wie die Karte und prüft: Felder und Einträge unverändert, Anmerkung neu. jetzt: Uhrzeit bei laufender Uhr (dann
        tag_speichern mit dieser Zeit statt der Route, die die echte Uhr des Rechners nimmt)."""
        vorher, eintraege = self.gespeichert(), self.eintraege()
        z = self.tag(jetzt)
        self.assertFalse(nur_im_blatt(z))
        if jetzt:
            tag_speichern(self.db, nutzlast(z, notiz), jetzt=jetzt)
        else:
            self.assertTrue(tag_mit_rueckgaengig(self.db, nutzlast(z, notiz))["rueckgaengig"])
        felder, neu = self.gespeichert()
        self.assertEqual(neu, notiz)
        if vorher:
            self.assertEqual(felder, vorher[0])
        self.assertEqual(self.eintraege(), eintraege)

    def speichern(self, **p):
        """Legt den Testtag über PUT /tag an."""
        tag_speichern(self.db, {"datum": TAG.isoformat(), "art": "", **p})

    def test_leerer_tag_bekommt_nur_die_notiz(self):
        """Wie das Tag-Blatt bei nur Anmerkung: der Tag entsteht mit der Anmerkung, ohne Zeit."""
        self.rundlauf()
        felder, _ = self.gespeichert()
        self.assertEqual((felder["ho"], felder["dst"], felder["art"], felder["kommen"]), (0, 0, "", -1))

    def test_tag_nur_mit_notiz_aendern_und_leeren(self):
        self.speichern(notiz="alt")
        self.rundlauf("neu")
        r = tag_mit_rueckgaengig(self.db, nutzlast(self.tag(), ""))
        self.assertIsNone(self.gespeichert())                                         # leer wie im Tag-Blatt: der Tag ist weg (Papierkorb)
        self.assertTrue(r["rueckgaengig"])

    def test_ein_block(self):
        self.speichern(eintraege=[{"art": "ho", "kommen": "07:30", "gehen": "16:00", "pause": ""}])
        self.rundlauf()

    def test_zwei_bloecke_mit_pause_von_hand_und_null(self):
        self.speichern(eintraege=[{"art": "ho", "kommen": "07:00", "gehen": "11:00", "pause": "00:00"},
                                  {"art": "dst", "kommen": "12:00", "gehen": "16:30", "pause": "00:15"}])
        self.rundlauf()

    def test_stunden_ohne_uhrzeit(self):
        self.speichern(ho="03:00", dst="04:30")
        self.rundlauf()

    def test_krank_mit_attest(self):
        self.speichern(art="krank_attest", attest="2030-03-11")
        self.rundlauf()

    def test_freigabe_ueber_der_tagesgrenze(self):
        self.speichern(eintraege=[{"art": "dst", "kommen": "06:00", "gehen": "18:00", "pause": ""}], freigabe=True)
        self.rundlauf()

    def test_dienstbefreiung_stundenweise(self):
        self.speichern(eintraege=[{"art": "dst", "kommen": "07:00", "gehen": "12:00", "pause": ""}], befreit="02:00")
        self.rundlauf()

    def test_gestempelt_einmal_und_zweimal(self):
        stempel.start(self.db, "ho", datetime(2030, 3, 12, 7, 30))
        stempel.stop(self.db, datetime(2030, 3, 12, 11, 0))
        self.rundlauf("eins")
        stempel.start(self.db, "dst", datetime(2030, 3, 12, 12, 0))
        stempel.stop(self.db, datetime(2030, 3, 12, 16, 15))
        self.rundlauf("zwei")

    def test_formular_kommen_gehen(self):
        for pause in ("", "00:45", "00:00"):
            with self.subTest(pause=pause):
                self.speichern(kommen="07:00", gehen="15:30", ort="ho", pause=pause)
                self.rundlauf()

    def test_laufende_uhr_ohne_buchung(self):
        """Uhr läuft seit 08:00, sonst nichts: der Tag bekommt nur die Notiz, die Uhr läuft weiter; nach Gehen stehen Zeit und Notiz."""
        stempel.start(self.db, "ho", datetime(2030, 3, 12, 8, 0))
        uhr = self.db.stempel_lesen()
        self.rundlauf(jetzt=datetime(2030, 3, 12, 10, 0))
        self.assertEqual(self.db.stempel_lesen(), uhr)
        stempel.stop(self.db, datetime(2030, 3, 12, 12, 0))
        felder, notiz = self.gespeichert()
        self.assertEqual((felder["ho"], notiz), (240, "Zahnarzt 10 Uhr"))

    def test_laufende_uhr_nach_block_mit_pflichtpause(self):
        """Früherer Block mit abgezogener Pflichtpause, die Uhr läuft wieder: Felder und Einträge bleiben, keine Überschneidung mit der Uhr."""
        stempel.start(self.db, "dst", datetime(2030, 3, 12, 6, 0))
        stempel.stop(self.db, datetime(2030, 3, 12, 12, 30))
        stempel.start(self.db, "ho", datetime(2030, 3, 12, 13, 0))
        self.rundlauf(jetzt=datetime(2030, 3, 12, 14, 0))

    def test_urlaub(self):
        self.speichern(art="urlaub")
        self.rundlauf()

    def test_beides_in_einem_kommen_gehen_geht_ins_blatt(self):
        """HO und Büro in einem Kommen–Gehen hat keine einzelnen Einträge: die Pause ließe sich nicht verlustfrei zurückschreiben, also Tag-Blatt."""
        self.speichern(ho="03:00", kommen="07:00", gehen="15:30", ort="beides")
        z = self.tag()
        if z.get("eintraege"):
            self.rundlauf()
        else:
            self.assertTrue(nur_im_blatt(z))


class HilfeUndDoku(unittest.TestCase):
    """Hilfe (uebersicht_karten) und README nennen die Notiz in der Karte Heute."""

    def test_hilfe(self):
        hilfe = lesen("seiten/hilfe.js")
        zeile = next(z for z in hilfe.splitlines() if z.lstrip().startswith("uebersicht_karten: {"))
        self.assertRegex(zeile, r"<b>Notiz</b>")

    @NUR_QUELLPROJEKT
    def test_readme(self):
        """README nennt die Notiz in der Hauptkachel."""
        with open(os.path.join(HIER, "..", "README.md"), encoding="utf-8") as f:
            self.assertRegex(f.read(), r"Notiz[^\n]*Hauptkachel")


if __name__ == "__main__":
    unittest.main()
