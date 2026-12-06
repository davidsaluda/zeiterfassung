# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging 29.11.2026, altertag: alte Tage mit Urlaub, angespartem Urlaub, Gleittag oder Familientag an einem Tag, der kein Werktag
(mehr) ist. Sie bleiben gespeichert, zählen aber nirgends; der Rechenkern erkennt sie (regeln.kein_werktag_eintrag), die Tageszeile
trägt das Feld kein_werktag, die Oberfläche zeigt einen Hinweis mit Weg zum Ändern oder Leeren. Leeren und Ändern in eine andere Art
(auch Krank) gehen, Speichern mit derselben Art lässt den Bestand stehen. Die Demo erzeugt solche Tage nie. Nur erfundene Tage."""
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
from webtext import lesen                                                   # noqa: E402
from tests.vorlage import frisch                                            # noqa: E402
from tests.test_gegen_tagleer_2911 import tag_seite, woche_seite, monat_seite, kw_von  # noqa: E402
from tests.test_gegen_taglive import oberflaeche, KEINE_UHR                 # noqa: E402
from daten import demo, konfig                                              # noqa: E402
from kern import bericht, regeln                                            # noqa: E402
from kern.regeln import Abschnitt                                           # noqa: E402
from routen import routen_zeiten as rz                                      # noqa: E402
from routen.eingabe import Fehler                                          # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
SAMSTAG = date(2026, 11, 14)
MONTAG = date(2026, 11, 16)
DIENSTAG = date(2026, 11, 17)
NEUJAHR = date(2027, 1, 1)                      # Freitag, Feiertag, liegt in KW 53/2026 (Jahreswechsel)
SCHALT_DI = date(2028, 2, 29)                   # Schaltjahr, Dienstag
SCHALT_SA = date(2020, 2, 29)                   # Schaltjahr, Samstag
HINWEIS = "Zählt nicht: kein Werktag. Bitte ändern oder leeren."
JETZT = datetime(2026, 11, 23, 10, 0)
TEILZEIT_TAGE = "Mo,Di,Mi,Do"


def mit_tag(db, d: date, art: str, ho: int = 0, dst: int = 0):
    """Tag direkt in die Datenbank schreiben wie vor dem Kernfix (am Speichern vorbei, der heute ablehnt)."""
    db.tag_setzen(d, ho, dst, art, "")


def zeile(antwort: dict, d: date) -> dict:
    """Tageszeile für d aus einer Wochen- oder Monatsantwort."""
    return next(z for z in antwort["tage"] if z["datum"] == d.isoformat())


class MitStand(unittest.TestCase):
    """Voreinstellungen je Test frisch."""

    def setUp(self):
        """Öffnet einen eigenen Stand der Voreinstellungen für diesen Test."""
        self._stand = konfig.eigener_stand()
        self._stand.__enter__()

    def tearDown(self):
        """Schließt den eigenen Stand der Voreinstellungen wieder."""
        self._stand.__exit__(None, None, None)


class Erkennung(MitStand):
    """regeln.kein_werktag_eintrag: nur die vier Werktag-Arten an einem Tag, der kein Werktag ist."""

    def test_werktag_arten_am_samstag(self):
        for art in regeln.WERKTAG_ARTEN:
            self.assertTrue(regeln.kein_werktag_eintrag(SAMSTAG, art, set()), art)

    def test_werktag_arten_am_werktag(self):
        for art in regeln.WERKTAG_ARTEN:
            self.assertFalse(regeln.kein_werktag_eintrag(MONTAG, art, set()), art)

    def test_feiertag_am_jahreswechsel(self):
        self.assertTrue(regeln.kein_werktag_eintrag(NEUJAHR, "urlaub", set()))

    def test_eigener_freier_tag(self):
        self.assertTrue(regeln.kein_werktag_eintrag(DIENSTAG, "gleittag", {DIENSTAG}))
        self.assertFalse(regeln.kein_werktag_eintrag(MONTAG, "gleittag", {DIENSTAG}))

    def test_schaltjahr(self):
        self.assertFalse(regeln.kein_werktag_eintrag(SCHALT_DI, "angespart", set()))
        self.assertTrue(regeln.kein_werktag_eintrag(SCHALT_SA, "angespart", set()))

    def test_andere_arten_nie(self):
        for art in ("", "krank", "krank_attest", "krank_dienst", regeln.SONDERURLAUB, regeln.KIND_KRANK, "freizeit", "elternzeit"):
            self.assertFalse(regeln.kein_werktag_eintrag(SAMSTAG, art, set()), art)

    def test_gleicht_der_pruefung_beim_speichern(self):
        """Eine Regel für beides: was die Eingabeprüfung ablehnt, meldet die Erkennung, und umgekehrt."""
        for d in (SAMSTAG, MONTAG, NEUJAHR, SCHALT_DI, SCHALT_SA):
            for art in regeln.WERKTAG_ARTEN:
                try:
                    regeln.ganzen_tag_pruefen(d, art, 0, set(), [], {})
                    abgelehnt = False
                except konfig.Meldung as e:
                    abgelehnt = "Werktag" in str(e)
                self.assertEqual(abgelehnt, regeln.kein_werktag_eintrag(d, art, set()), (d, art))


class Tageszeile(MitStand):
    """Feld kein_werktag in den Tageszeilen von Woche und Monat (bericht._zeile)."""

    def setUp(self):
        """Legt eine frische Datenbank an."""
        super().setUp()
        self.db = frisch()

    def test_woche_samstag_urlaub(self):
        mit_tag(self.db, SAMSTAG, "urlaub")
        w = bericht.woche(self.db, *kw_von(SAMSTAG.isoformat())[:2], jetzt=JETZT)
        self.assertTrue(zeile(w, SAMSTAG)["kein_werktag"])
        self.assertEqual([z["datum"] for z in w["tage"] if z["kein_werktag"]], [SAMSTAG.isoformat()])

    def test_monat_feiertag_gleittag(self):
        mit_tag(self.db, NEUJAHR, "gleittag")
        self.assertTrue(zeile(bericht.monat(self.db, 2027, 1), NEUJAHR)["kein_werktag"])

    def test_werktag_spaeter_frei_geworden(self):
        """Urlaub am Werktag regulär gespeichert, danach als eigener freier Tag eingetragen: zählt nicht mehr."""
        rz.tag_speichern(self.db, {"datum": DIENSTAG.isoformat(), "art": "urlaub", "ho": "", "dst": ""})
        self.assertFalse(zeile(bericht.monat(self.db, 2026, 11), DIENSTAG)["kein_werktag"])
        e = self.db.jahr_einstellung(2026)
        self.db.jahr_setzen(2026, e["anspruch"], [DIENSTAG])
        self.assertTrue(zeile(bericht.monat(self.db, 2026, 11), DIENSTAG)["kein_werktag"])
        self.assertEqual(regeln.summe(self.db.tage(2026), set(self.db.jahr_einstellung(2026)["eigene_frei"]), [], date(2026, 1, 1), date(2026, 12, 31))["urlaub"], 0)

    def test_teilzeit_freier_wochentag_ist_werktag(self):
        """Teilzeit ohne Freitag: Urlaub am Freitag ist ein Werktag (Zählregel Werktag kennt keine Teilzeit-Arbeitstage)."""
        self.db.abschnitt_speichern(Abschnitt(date(2026, 1, 1), date(2026, 12, 31), 32, "teilzeit", TEILZEIT_TAGE))
        freitag = date(2026, 11, 20)
        mit_tag(self.db, freitag, "urlaub")
        self.assertFalse(zeile(bericht.monat(self.db, 2026, 11), freitag)["kein_werktag"])

    def test_wochenende_ohne_art_oder_krank(self):
        mit_tag(self.db, SAMSTAG, "", ho=0, dst=240)
        mit_tag(self.db, date(2026, 11, 15), "krank")
        m = bericht.monat(self.db, 2026, 11)
        self.assertFalse(zeile(m, SAMSTAG)["kein_werktag"])
        self.assertFalse(zeile(m, date(2026, 11, 15))["kein_werktag"])


class AendernUndLeeren(MitStand):
    """Der alte Tag lässt sich leeren, in eine andere Art ändern und mit derselben Art unverändert speichern."""

    def setUp(self):
        """Legt eine frische Datenbank mit Urlaub am Samstag an."""
        super().setUp()
        self.db = frisch()
        mit_tag(self.db, SAMSTAG, "urlaub")

    def speichern(self, **p):
        """Speichert den Samstag über tag_speichern mit leeren Feldern plus den Angaben aus p und liefert die Antwort."""
        return rz.tag_speichern(self.db, {"datum": SAMSTAG.isoformat(), "ho": "", "dst": "", "art": "", **p})

    def test_leeren(self):
        self.speichern()
        self.assertNotIn(SAMSTAG, {t.datum for t in self.db.tage(2026) if t.art})

    def test_in_krank(self):
        self.speichern(art="krank")
        self.assertFalse(zeile(bericht.monat(self.db, 2026, 11), SAMSTAG)["kein_werktag"])

    def test_in_arbeitszeit(self):
        self.speichern(dst="04:00")
        z = zeile(bericht.monat(self.db, 2026, 11), SAMSTAG)
        self.assertEqual((z["art"], z["kein_werktag"]), ("", False))

    def test_gleiche_art_bleibt(self):
        """Unverändert speichern geht (Entscheidung des Entwicklers, Debugging 29.11. eingaben2): Bestand bleibt, zählt nicht."""
        self.speichern(art="urlaub")
        self.assertTrue(zeile(bericht.monat(self.db, 2026, 11), SAMSTAG)["kein_werktag"])


class DemoOhne(unittest.TestCase):
    """Die Demo erzeugt nie einen Tag, der nicht zählt (Schutztest)."""

    def test_mehrere_samen(self):
        for samen in range(6):
            db = frisch()
            demo.befuellen(db, date(2031, 6, 18), samen)
            for t in db.tage_alle():
                eigene = set(db.jahr_einstellung(t.datum.year)["eigene_frei"])
                self.assertFalse(regeln.kein_werktag_eintrag(t.datum, t.art, eigene), (samen, t.datum, t.art))


@MIT_NODE
class Oberflaeche(MitStand):
    """Hinweis auf den Seiten Tag, Woche, Monat (Liste und Raster) und im Formular des Tages."""

    def setUp(self):
        """Legt eine frische Datenbank mit Urlaub am Samstag an."""
        super().setUp()
        self.db = frisch()
        mit_tag(self.db, SAMSTAG, "urlaub")

    def test_seite_tag_hinweis_und_knopf(self):
        r = tag_seite(self.db, SAMSTAG.isoformat())
        self.assertIn(HINWEIS, r["seite"])
        knoepfe = [k for k in r["knoepfe"] if k["klick"] == "tagBearbeiten" and SAMSTAG.isoformat() in k["arg"]]
        self.assertTrue(knoepfe, r["knoepfe"])

    def test_seite_tag_werktag_ohne_hinweis(self):
        mit_tag(self.db, MONTAG, "urlaub")
        self.assertNotIn(HINWEIS, tag_seite(self.db, MONTAG.isoformat())["seite"])

    def test_woche_zeile(self):
        r = woche_seite(self.db, SAMSTAG.isoformat())
        self.assertIn(HINWEIS, " ".join(r["zeilen"][SAMSTAG.isoformat()]))
        self.assertNotIn(HINWEIS, " ".join(r["zeilen"]["2026-11-13"]))   # Freitag derselben Woche

    def test_monat_liste_zeile(self):
        m = json.loads(json.dumps(bericht.monat(self.db, 2026, 11)))
        html = oberflaeche(f"return tagZeileHtml({json.dumps(zeile(m, SAMSTAG))}, '2026-11-23', saldoKlasse, false, true);",
                           "2026-11-23T10:00:00", "#/monat/2026/11", KEINE_UHR, {})
        self.assertIn(HINWEIS, html)

    def test_monat_raster_zeichen_und_name(self):
        m = json.loads(json.dumps(bericht.monat(self.db, 2026, 11)))
        html = oberflaeche(f"return rasterHtml({json.dumps(m)}, '2026-11-23');", "2026-11-23T10:00:00", "#/monat/2026/11", KEINE_UHR, {})
        zellen = {d: (k, n) for k, d, n in re.findall(r'<div class="([^"]*)" data-d="([^"]+)"[^>]*aria-label="([^"]*)"', html)}
        klasse, name = zellen[SAMSTAG.isoformat()]
        self.assertIn(HINWEIS, name)
        self.assertIn("kein-werktag", klasse)
        self.assertNotIn(HINWEIS, zellen[MONTAG.isoformat()][1])
        self.assertNotIn("kein-werktag", zellen[MONTAG.isoformat()][0])

    def test_formular_zeigt_hinweis(self):
        self.assertIn("alterTagHinweis(z)", lesen("bausteine/tagblatt.js").split("async function tagBearbeiten(")[1].split("\n}\n")[0])


class HilfeEintrag(unittest.TestCase):
    """Kurzer Hilfe-Eintrag zum Hinweis."""

    def test_hilfe_nennt_hinweis(self):
        self.assertIn("Zählt nicht: kein Werktag", lesen("seiten/hilfe.js"))


if __name__ == "__main__":
    unittest.main()
