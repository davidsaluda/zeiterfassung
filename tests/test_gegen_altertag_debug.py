# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Debugging 29.11.2026, altertag (unabhängig vom Team geschrieben): alte Tage mit Urlaub, angespartem Urlaub, Gleittag
oder Familientag an einem Tag, der kein Werktag (mehr) ist. Geprüft wird von außen: Rechenkern (regeln.kein_werktag_eintrag), Feld
kein_werktag in den Tageszeilen von Woche und Monat, „zählt nirgends“, Leeren/Ändern über tag_speichern und die Oberfläche (Seite Tag,
Woche, Monat-Raster, Formular). Grenzfälle: Jahreswechsel (KW 53), Schaltjahr, Feiertage je Bundesland, 24./31.12. per Einstellung,
Teilzeit und Elternzeit, 0 Minuten, Sonntag vor Mitternacht/Montag danach. Nur erfundene Tage, nie die echte Datenbank."""
import json
import os
import re
import shutil
import sys
import unittest
from datetime import date, datetime

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
sys.path.insert(0, os.path.join(HIER, "..", "app"))
from tests.vorlage import frisch                                            # noqa: E402
from tests.test_gegen_tagleer_2911 import tag_seite, woche_seite, kw_von     # noqa: E402
from tests.test_gegen_taglive import oberflaeche, KEINE_UHR                 # noqa: E402
from daten import konfig                                                    # noqa: E402
from kern import bericht, regeln                                            # noqa: E402
from kern.regeln import Abschnitt                                           # noqa: E402
from routen import routen_zeiten as rz                                      # noqa: E402
from routen.eingabe import Fehler                                          # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
HINWEIS = "Zählt nicht: kein Werktag. Bitte ändern oder leeren."
JETZT = datetime(2026, 11, 23, 10, 0)
FEST = "2026-11-23T10:00:00"
SAMSTAG, SONNTAG, MONTAG = date(2026, 11, 14), date(2026, 11, 15), date(2026, 11, 16)
HEILIGABEND, SILVESTER = date(2026, 12, 24), date(2026, 12, 31)       # beide Donnerstag
NEUJAHR = date(2027, 1, 1)                                             # Freitag, Feiertag, ISO-KW 53/2026
DREIKOENIG = date(2027, 1, 6)                                          # Mittwoch, Feiertag in BY, nicht in NW
SCHALT_SO = date(2032, 2, 29)                                          # Schaltjahr, Sonntag
SCHALT_MO = date(2044, 2, 29)                                          # Schaltjahr, Montag


def alt(db, d: date, art: str, ho: int = 0, dst: int = 0):
    """Tag am Speichern vorbei in die Datenbank schreiben, wie er vor dem Kernfix gespeichert werden konnte."""
    db.tag_setzen(d, ho, dst, art, "")


def zeile(antwort: dict, d: date) -> dict:
    """Tageszeile für d aus einer Wochen- oder Monatsantwort."""
    return next(z for z in antwort["tage"] if z["datum"] == d.isoformat())


def woche_von(db, d: date) -> dict:
    """GET /api/woche der ISO-Woche von d (zum festen Zeitpunkt JETZT)."""
    j, k = kw_von(d.isoformat())
    return bericht.woche(db, j, k, jetzt=JETZT)


class MitStand(unittest.TestCase):
    """Regeln ab Werk je Test frisch, eigene Datenbank je Test."""

    def setUp(self):
        """Öffnet einen eigenen Stand der Voreinstellungen und legt eine frische Datenbank an."""
        self._stand = konfig.eigener_stand()
        self._stand.__enter__()
        self.db = frisch()

    def tearDown(self):
        """Schließt den eigenen Stand der Voreinstellungen wieder."""
        self._stand.__exit__(None, None, None)


class ErkennungGrenzfaelle(MitStand):
    """regeln.kein_werktag_eintrag folgt den Regeln, die gerade gelten (Einstellungen, Bundesland), nicht dem Stand beim Speichern."""

    def test_heiligabend_wird_durch_einstellung_frei(self):
        konfig.setzen({"heiligabend_frei": False})
        self.assertFalse(regeln.kein_werktag_eintrag(HEILIGABEND, "urlaub", set()))
        konfig.setzen({"heiligabend_frei": True})
        self.assertTrue(regeln.kein_werktag_eintrag(HEILIGABEND, "urlaub", set()))

    def test_silvester_wird_durch_einstellung_frei(self):
        konfig.setzen({"silvester_frei": False})
        self.assertFalse(regeln.kein_werktag_eintrag(SILVESTER, "gleittag", set()))
        konfig.setzen({"silvester_frei": True})
        self.assertTrue(regeln.kein_werktag_eintrag(SILVESTER, "gleittag", set()))

    def test_feiertag_nach_bundesland(self):
        konfig.setzen({"bundesland": "NW"})
        self.assertFalse(regeln.kein_werktag_eintrag(DREIKOENIG, "familientag", set()))
        konfig.setzen({"bundesland": "BY"})
        self.assertTrue(regeln.kein_werktag_eintrag(DREIKOENIG, "familientag", set()))

    def test_schaltjahr_sonntag_und_montag(self):
        self.assertTrue(regeln.kein_werktag_eintrag(SCHALT_SO, "urlaub", set()))
        self.assertFalse(regeln.kein_werktag_eintrag(SCHALT_MO, "urlaub", set()))

    def test_sonntag_vor_mitternacht_montag_danach(self):
        self.assertTrue(regeln.kein_werktag_eintrag(SONNTAG, "angespart", set()))
        self.assertFalse(regeln.kein_werktag_eintrag(MONTAG, "angespart", set()))

    def test_unbekannte_oder_leere_art_nie(self):
        for art in ("", "unbekannt", "URLAUB", " urlaub"):
            self.assertFalse(regeln.kein_werktag_eintrag(SAMSTAG, art, set()), repr(art))


class FeldInDenZeilen(MitStand):
    """Jede Tageszeile trägt kein_werktag als echten Wahrheitswert; nur der alte Tag ist markiert."""

    def test_jede_zeile_hat_bool(self):
        alt(self.db, SAMSTAG, "urlaub")
        for antwort in (woche_von(self.db, SAMSTAG), bericht.monat(self.db, 2026, 11)):
            for z in antwort["tage"]:
                self.assertIs(type(z["kein_werktag"]), bool, z["datum"])

    def test_jahreswechsel_kw53(self):
        alt(self.db, NEUJAHR, "gleittag")
        w = woche_von(self.db, NEUJAHR)
        self.assertEqual([z["datum"] for z in w["tage"] if z["kein_werktag"]], [NEUJAHR.isoformat()])
        self.assertTrue(zeile(bericht.monat(self.db, 2027, 1), NEUJAHR)["kein_werktag"])
        self.assertFalse(zeile(bericht.monat(self.db, 2026, 12), date(2026, 12, 30))["kein_werktag"])

    def test_null_minuten_und_mit_minuten(self):
        """Ganzer Tag ohne Minuten wie mit Minuten (alter Urlaub mit HO-Zeit am Sonntag): beide markiert."""
        alt(self.db, SAMSTAG, "urlaub")
        alt(self.db, SONNTAG, "urlaub", ho=120)
        m = bericht.monat(self.db, 2026, 11)
        self.assertTrue(zeile(m, SAMSTAG)["kein_werktag"])
        self.assertTrue(zeile(m, SONNTAG)["kein_werktag"])

    def test_leerer_tag_am_wochenende_nicht(self):
        self.assertFalse(zeile(bericht.monat(self.db, 2026, 11), SAMSTAG)["kein_werktag"])

    def test_heiligabend_nach_regelwechsel_in_der_zeile(self):
        konfig.setzen({"heiligabend_frei": False})
        rz.tag_speichern(self.db, {"datum": HEILIGABEND.isoformat(), "art": "urlaub", "ho": "", "dst": ""})
        self.assertFalse(zeile(bericht.monat(self.db, 2026, 12), HEILIGABEND)["kein_werktag"])
        konfig.setzen({"heiligabend_frei": True})
        self.assertTrue(zeile(bericht.monat(self.db, 2026, 12), HEILIGABEND)["kein_werktag"])

    def test_elternzeit_abschnitt_aendert_den_werktag_nicht(self):
        """Werktag ist Mo–Fr ohne frei, unabhängig vom Abschnitt: Urlaub am Montag in Elternzeit ist nicht markiert, am Samstag schon."""
        self.db.abschnitt_speichern(Abschnitt(date(2026, 11, 1), date(2026, 11, 30), 0, "elternzeit", ""))
        alt(self.db, MONTAG, "urlaub")
        alt(self.db, SAMSTAG, "urlaub")
        m = bericht.monat(self.db, 2026, 11)
        self.assertFalse(zeile(m, MONTAG)["kein_werktag"])
        self.assertTrue(zeile(m, SAMSTAG)["kein_werktag"])

    def test_teilzeit_freier_mittwoch_bleibt_werktag(self):
        self.db.abschnitt_speichern(Abschnitt(date(2026, 1, 1), date(2026, 12, 31), 24, "teilzeit", "Mo,Di,Do"))
        mittwoch = date(2026, 11, 18)
        alt(self.db, mittwoch, "gleittag")
        self.assertFalse(zeile(bericht.monat(self.db, 2026, 11), mittwoch)["kein_werktag"])


class ZaehltNirgends(MitStand):
    """Ein markierter Tag zählt weder als Urlaub/Gleittag noch fürs Gleitzeit-Konto."""

    def test_summe_zaehlt_ihn_nicht(self):
        alt(self.db, SAMSTAG, "urlaub")
        alt(self.db, NEUJAHR, "gleittag")
        alt(self.db, SONNTAG, "angespart")
        s26 = regeln.summe(self.db.tage(2026), set(), [], date(2026, 1, 1), date(2026, 12, 31))
        s27 = regeln.summe(self.db.tage(2027), set(), [], date(2027, 1, 1), date(2027, 12, 31))
        self.assertEqual((s26["urlaub"], s26["angespart"], s27["gleittage"]), (0, 0, 0))

    def test_gleittag_am_feiertag_bucht_kein_soll_ab(self):
        alt(self.db, NEUJAHR, "gleittag")
        z = zeile(woche_von(self.db, NEUJAHR), NEUJAHR)
        self.assertEqual((z["soll_konto_min"], z["saldo_konto_min"]), (0, 0))

    def test_urlaub_am_samstag_ohne_saldo(self):
        alt(self.db, SAMSTAG, "urlaub")
        z = zeile(woche_von(self.db, SAMSTAG), SAMSTAG)
        self.assertEqual((z["soll_konto_min"], z["saldo_konto_min"]), (0, 0))


class AendernLeerenAblehnen(MitStand):
    """Weg zum Ändern: Leeren und andere Arten gehen; jede Werktag-Art wird abgelehnt, ohne den alten Tag anzutasten."""

    def setUp(self):
        """Legt einen alten Urlaubstag an Neujahr an."""
        super().setUp()
        alt(self.db, NEUJAHR, "urlaub")

    def speichern(self, **p):
        """Speichert Neujahr über tag_speichern mit leeren Feldern plus den Angaben aus p und liefert die Antwort."""
        return rz.tag_speichern(self.db, {"datum": NEUJAHR.isoformat(), "ho": "", "dst": "", "art": "", **p})

    def art_in_db(self) -> str:
        """Liefert die gespeicherte Art an Neujahr oder None."""
        return next((t.art for t in self.db.tage(2027) if t.datum == NEUJAHR), None)

    def test_andere_werktag_art_abgelehnt_alter_tag_bleibt(self):
        """Dieselbe Art (Urlaub) speichert den Bestand unverändert (Entscheidung des Entwicklers, Debugging 29.11. eingaben2)."""
        for art in [a for a in regeln.WERKTAG_ARTEN if a != "urlaub"]:
            with self.subTest(art=art), self.assertRaises(Fehler):
                self.speichern(art=art)
        self.assertEqual(self.art_in_db(), "urlaub")

    def test_ablehnung_ohne_echo_der_eingabe(self):
        with self.assertRaises(Fehler) as f:
            self.speichern(art="gleittag", notiz="<script>alert(1)</script>")
        self.assertNotIn("<script>", str(f.exception))
        self.assertIn("Werktag", str(f.exception))

    def test_in_krank_mit_attest(self):
        self.speichern(art="krank_attest")
        self.assertFalse(zeile(bericht.monat(self.db, 2027, 1), NEUJAHR)["kein_werktag"])

    def test_leeren_entfernt_markierung(self):
        self.speichern()
        self.assertFalse(zeile(bericht.monat(self.db, 2027, 1), NEUJAHR)["kein_werktag"])
        self.assertIn(self.art_in_db(), (None, ""))


@MIT_NODE
class Oberflaeche(MitStand):
    """Hinweis in der Oberfläche: Seite Tag (Karte mit Knopf), Woche (Zeile), Monat-Raster (Zeichen, Legende), Formular (Hinweis, Leeren, Krank)."""

    def test_seite_tag_kw53_karte_mit_knopf(self):
        alt(self.db, NEUJAHR, "gleittag")
        r = tag_seite(self.db, NEUJAHR.isoformat())
        self.assertEqual(r["seite"].count(HINWEIS), 1, r["seite"])     # Karte, nicht zusätzlich in der Zeile
        self.assertTrue([k for k in r["knoepfe"] if k["klick"] == "zeitBearbeitenOeffnen" and NEUJAHR.isoformat() in k["arg"]   # öffnet und rollt ins Bild (Fehler 09.12.2026)
                         and k["text"] == "Ändern oder leeren"], r["knoepfe"])

    def test_seite_tag_nach_leeren_ohne_hinweis(self):
        alt(self.db, NEUJAHR, "gleittag")
        rz.tag_speichern(self.db, {"datum": NEUJAHR.isoformat(), "ho": "", "dst": "", "art": ""})
        self.assertNotIn(HINWEIS, tag_seite(self.db, NEUJAHR.isoformat())["seite"])

    def test_woche_kw53_nur_neujahr(self):
        alt(self.db, NEUJAHR, "urlaub")
        alt(self.db, date(2026, 12, 30), "urlaub")                    # Mittwoch, regulär
        r = woche_seite(self.db, NEUJAHR.isoformat())
        mit = [d for d, texte in r["zeilen"].items() if HINWEIS in " ".join(texte)]
        self.assertEqual(mit, [NEUJAHR.isoformat()])

    def raster(self, jahr: int, monat: int) -> str:
        """Rendert das Monatsraster des Monats aus der Datenbank und liefert das HTML."""
        m = json.loads(json.dumps(bericht.monat(self.db, jahr, monat)))
        return oberflaeche(f"return rasterHtml({json.dumps(m)}, '2026-11-23');", FEST, f"#/monat/{jahr}/{monat}", KEINE_UHR, {})

    def test_raster_zeichen_fuer_alle_vier_arten(self):
        """Jede Werktag-Art bekommt das Zeichen hinter ihrem Buchstaben (nicht nur Farbe), die Legende erklärt es einmal."""
        tage = dict(zip(regeln.WERKTAG_ARTEN, (date(2026, 11, 1), date(2026, 11, 7), date(2026, 11, 8), date(2026, 11, 14))))
        for art, d in tage.items():
            alt(self.db, d, art)
        html = self.raster(2026, 11)
        for art, d in tage.items():
            zelle = re.search(rf'<div class="([^"]*)" data-d="{d.isoformat()}"[^>]*>(.*?)</div>', html)
            self.assertIn("kein-werktag", zelle.group(1), art)
            self.assertRegex(zelle.group(2), r'class="art-k"[^>]*>[^<]*!<', art)
        self.assertEqual(html.count("zählt nicht: kein Werktag"), 1)

    def test_raster_ohne_alten_tag_ohne_legende(self):
        alt(self.db, MONTAG, "urlaub")
        html = self.raster(2026, 11)
        self.assertNotIn("kein-werktag", html)
        self.assertNotIn("zählt nicht", html)

    def test_formular_hinweis_leeren_und_krank(self):
        alt(self.db, SAMSTAG, "familientag")
        m = json.loads(json.dumps(bericht.monat(self.db, 2026, 11)))
        r = oberflaeche(f"""globalThis.getComputedStyle = () => __leer();
          blatt = html => baue(html, BODY.querySelector("#blatt-inh"));   // Blatt ohne Sperre und Beschriften: das Ersatz-DOM kennt weder TreeWalker noch children
          baue('<div id="blatt"><div id="blatt-inh"></div></div>', BODY); document.body.setAttribute("data-seite", "monat"); window.monatDaten = {json.dumps(m)};
          await tagBearbeiten('{SAMSTAG.isoformat()}');
          return {{fehler: BODY.querySelectorAll('#blatt-inh .fehler').map(text),
                   arten: BODY.querySelectorAll('#e-art option').map(o => o.attrs.value),
                   knoepfe: BODY.querySelectorAll('#blatt-inh button').map(b => b.attrs.id || '')}};""",
                        FEST, "#/monat/2026/11", KEINE_UHR, {"GET /stempel": KEINE_UHR})
        self.assertIn(HINWEIS, r["fehler"])
        self.assertIn("e-leer", r["knoepfe"])
        self.assertIn("krank", r["arten"])
        self.assertIn("familientag", r["arten"])                       # alte Art bleibt wählbar sichtbar, sonst wäre sie still verloren


if __name__ == "__main__":
    unittest.main()
