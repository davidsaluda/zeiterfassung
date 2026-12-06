# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging 29.11.2026, Team eingaben2: Update-Prüfung nach Fehlantwort, Bestand an freien Tagen, Tagessoll über 24 Stunden,
Gründe beim Sammel-Import, Hinweis bei Urlaub im Minus. Alle Werte sind erfunden; keine echte Datenbank, keine Anfrage ins Netz."""
import os
import sys
import tempfile
import unittest
from datetime import date, timedelta
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from daten import konfig, sicherung, update                                # noqa: E402
from kern import bericht, zutun                                             # noqa: E402
from routen import routen_einstellungen as rein                             # noqa: E402
from routen import routen_zeiten as rz                                      # noqa: E402
from routen.eingabe import Fehler                                          # noqa: E402
from tests.vorlage import frisch                                            # noqa: E402

SAMSTAG = date(2026, 11, 14)
NEUJAHR = date(2027, 1, 1)                      # Freitag, Feiertag (Jahreswechsel)
SCHALT_SA = date(2020, 2, 29)                   # Schaltjahr, Samstag


class UpdateNachFehlantwort(unittest.TestCase):
    """Eine Fehlantwort von GitHub (503, 404, 200 ohne gültigen tag_name) gilt nicht als Abfrage: Die App fragt am nächsten Tag wieder.
    Nur eine gültige Antwort setzt update_zuletzt und damit die 30 Tage (Entscheidung des Entwicklers 29.11.2026)."""

    HEUTE = date(2026, 12, 1)

    def setUp(self):
        """Legt einen Temp-Ordner für die Geräte-Datei an."""
        self.ordner = tempfile.mkdtemp()

    def _nach(self, status, roh=b""):
        """Fragt am Tag HEUTE mit einer Attrappe, die (status, roh) liefert; Rückgabe: geraet.json danach."""
        update.pruefen(self.ordner, self.HEUTE, anfrage=lambda _a: (status, roh))
        return sicherung.geraet_lesen(self.ordner)

    def test_503_erneut_am_naechsten_tag(self):
        g = self._nach(503)
        self.assertFalse(g.get("update_zuletzt"))
        self.assertFalse(update.faellig(g, self.HEUTE))
        self.assertTrue(update.faellig(g, self.HEUTE + timedelta(days=1)))

    def test_200_ohne_tag_erneut_am_naechsten_tag(self):
        g = self._nach(200, b'{"tag_name": "kaputt"}')
        self.assertTrue(update.faellig(g, self.HEUTE + timedelta(days=1)))

    def test_erfolg_setzt_30_tage(self):
        g = self._nach(200, b'{"tag_name": "v20990101.0000"}')
        self.assertEqual(g["update_zuletzt"], self.HEUTE.isoformat())
        self.assertFalse(update.faellig(g, self.HEUTE + timedelta(days=29)))
        self.assertTrue(update.faellig(g, self.HEUTE + timedelta(days=30)))

    def test_fehlantwort_behaelt_letzten_erfolg(self):
        """Ein Erfolg vor 40 Tagen bleibt nach einer Fehlantwort stehen; die bekannte neueste Version bleibt."""
        sicherung.geraet_aendern(self.ordner, update_zuletzt=(self.HEUTE - timedelta(days=40)).isoformat(), update_neueste="20990101.0000")
        g = self._nach(503)
        self.assertEqual(g["update_zuletzt"], (self.HEUTE - timedelta(days=40)).isoformat())
        self.assertEqual(g["update_neueste"], "20990101.0000")


class MitStand(unittest.TestCase):
    """Voreinstellungen und eine Wegwerf-Datenbank je Test frisch."""

    def setUp(self):
        """Öffnet einen eigenen Stand der Voreinstellungen und legt eine frische Datenbank an."""
        self._stand = konfig.eigener_stand()
        self._stand.__enter__()
        self.db = frisch()

    def tearDown(self):
        """Schließt den eigenen Stand der Voreinstellungen wieder."""
        self._stand.__exit__(None, None, None)


class BestandAnFreiemTag(MitStand):
    """Kernfix-Folge: Ein vor dem Kernfix gespeicherter Urlaubs- oder Gleittag an Wochenende oder Feiertag lässt sich mit derselben Art
    unverändert speichern (Bestand bleibt, zählt nicht, Hinweis bleibt). Neu eintragen und in eine andere Werktag-Art ändern bleibt abgelehnt."""

    def speichern(self, d: date, **p):
        """Speichert den Tag über tag_speichern mit leeren Feldern plus den Angaben aus p und liefert die Antwort."""
        return rz.tag_speichern(self.db, {"datum": d.isoformat(), "ho": "", "dst": "", "art": "", **p})

    def art_am(self, d: date):
        """Liefert die Art des gespeicherten Tages oder einen leeren Text."""
        return next((t.art for t in self.db.tage(d.year) if t.datum == d), "")

    def test_urlaub_samstag_unveraendert(self):
        self.db.tag_setzen(SAMSTAG, 0, 0, "urlaub", "")
        self.speichern(SAMSTAG, art="urlaub", notiz="alt")
        self.assertEqual(self.art_am(SAMSTAG), "urlaub")
        self.assertEqual(bericht.urlaub_stand(self.db, 2026)["genommen"], 0)

    def test_feiertag_jahreswechsel_und_schaltjahr(self):
        for d in (NEUJAHR, SCHALT_SA):
            with self.subTest(d):
                self.db.tag_setzen(d, 0, 0, "gleittag", "")
                self.speichern(d, art="gleittag")
                self.assertEqual(self.art_am(d), "gleittag")

    def test_gleittag_samstag_bei_erreichtem_limit(self):
        """Das Jahreslimit zählt den Samstag nicht; der Bestand bleibt speicherbar, auch wenn das Limit an Werktagen erreicht ist."""
        d, n = date(2026, 1, 5), 0
        while n < konfig.CFG["gleittage_max"]:
            if d.weekday() < 5 and d not in {date(2026, 1, 6)}:
                self.db.tag_setzen(d, 0, 0, "gleittag", "")
                n += 1
            d += timedelta(days=1)
        self.db.tag_setzen(SAMSTAG, 0, 0, "gleittag", "")
        self.speichern(SAMSTAG, art="gleittag")
        self.assertEqual(self.art_am(SAMSTAG), "gleittag")

    def test_angespart_samstag_behaelt_konto(self):
        self.db.tag_setzen(SAMSTAG, 0, 0, "angespart", "", konto=2025)
        self.speichern(SAMSTAG, art="angespart")
        self.assertEqual([(t.art, t.konto) for t in self.db.tage(2026) if t.datum == SAMSTAG], [("angespart", 2025)])

    def test_neu_eintragen_abgelehnt(self):
        with self.assertRaises(Fehler):
            self.speichern(SAMSTAG, art="urlaub")
        self.assertEqual(self.art_am(SAMSTAG), "")

    def test_andere_werktag_art_abgelehnt(self):
        self.db.tag_setzen(SAMSTAG, 0, 0, "urlaub", "")
        with self.assertRaises(Fehler):
            self.speichern(SAMSTAG, art="gleittag")
        self.assertEqual(self.art_am(SAMSTAG), "urlaub")

    def test_leeren_geht(self):
        self.db.tag_setzen(SAMSTAG, 0, 0, "urlaub", "")
        self.speichern(SAMSTAG)
        self.assertEqual(self.art_am(SAMSTAG), "")



class TagessollHoechstens24Stunden(MitStand):
    """Wochenstunden geteilt durch die Arbeitstage dürfen 24:00 je Tag nicht übersteigen (ein Tag hat nicht mehr; Grenze wie regeln.TAG_MIN).
    Die einstellbare Tagesgrenze (ab Werk 10:00) gilt nicht: Mit Freigabe zählt mehr, und 40 Std. auf drei Tage sind erlaubt.
    Gilt für Einstellungen (alle Modi), Einrichtung (Profil), Abschnitte und Profil-Import; die Meldung beginnt mit „Wochenstunden“ (Feld)."""

    def test_regeln_genau_grenze_erlaubt(self):
        konfig.aendern({"wochenstunden": 48, "arbeitstage": "Mo,Di"}, "rueckwirkend")
        self.assertEqual(konfig.CFG["wochenstunden"], 48)

    def test_regeln_ueber_grenze_abgelehnt(self):
        for werte in ({"wochenstunden": 60, "arbeitstage": "Mo,Di"}, {"wochenstunden": 48.5, "arbeitstage": "Mo,Di"}, {"wochenstunden": 25, "arbeitstage": "Mi"}):
            for modus in ("ab_heute", "rueckwirkend", "ueberall"):
                with self.subTest(werte=werte, modus=modus), self.assertRaisesRegex(konfig.KonfigFehler, "^Wochenstunden"):
                    konfig.aendern(werte, modus)
        self.assertEqual((konfig.CFG["wochenstunden"], konfig.CFG["arbeitstage"]), (40, "Mo,Di,Mi,Do,Fr"))

    def test_nur_arbeitstage_gegen_gespeicherte_wochenstunden(self):
        konfig.aendern({"wochenstunden": 50}, "rueckwirkend")
        with self.assertRaisesRegex(konfig.KonfigFehler, "^Wochenstunden"):
            konfig.aendern({"arbeitstage": "Mo,Di"}, "ab_heute")
        konfig.aendern({"arbeitstage": "Mo,Di,Mi"}, "ab_heute")
        self.assertEqual(konfig.CFG["arbeitstage"], "Mo,Di,Mi")

    def test_ab_datum_folgend_prueft_spaetere_version(self):
        konfig.aendern({"arbeitstage": "Mo,Di"}, "ab_datum", "2030-01-01")
        with self.assertRaisesRegex(konfig.KonfigFehler, "^Wochenstunden"):
            konfig.aendern({"wochenstunden": 50}, "ab_datum_folgend", "2029-01-01")

    def test_abschnitt_weg2(self):
        basis = {"von": "2027-01-01", "bis": "2027-06-30", "art": "teilzeit"}
        with self.assertRaisesRegex(Fehler, "^Wochenstunden"):
            rein.abschnitt_speichern(self.db, {**basis, "wochenstunden": 50, "arbeitstage": "Mo,Di"})
        self.assertTrue(rein.abschnitt_speichern(self.db, {**basis, "wochenstunden": 48, "arbeitstage": "Mo,Di"})["ok"])

    def test_abschnitt_weg1_gegen_regeltage(self):
        konfig.aendern({"wochenstunden": 20, "arbeitstage": "Mo"}, "rueckwirkend")
        with self.assertRaisesRegex(Fehler, "^Wochenstunden"):
            rein.abschnitt_speichern(self.db, {"von": "2027-01-01", "bis": "2027-06-30", "art": "teilzeit", "wochenstunden": 30})

    def test_abschnitt_0_stunden_und_elternzeit_erlaubt(self):
        for art, tage in (("elternzeit", ""), ("elternzeit", "Mo"), ("normal", "Mo")):
            with self.subTest(art=art, tage=tage):
                self.assertTrue(rein.abschnitt_speichern(self.db, {"von": "2027-01-01", "bis": "2027-01-31", "art": art, "wochenstunden": 0,
                                                                   "arbeitstage": tage})["ok"])

    def test_profil_import(self):
        datei = {"zeiterfassung_profil": konfig.PROFIL_DATEI_FORMAT, "name": "Zuviel", "werte": {"wochenstunden": 60, "arbeitstage": "Mo"}}
        with self.assertRaisesRegex(konfig.KonfigFehler, "^Wochenstunden"):
            konfig.profil_importieren(self.db, datei)

    def test_gespeicherte_regeln_bleiben_lesbar(self):
        """Alte Bestände (Sicherung, Sync) mit zu hohem Tagessoll laden weiter; geprüft wird nur beim Eingeben."""
        self.assertEqual(konfig._gespeicherte_werte({"wochenstunden": 60, "arbeitstage": "Mo"}), {"wochenstunden": 60.0, "arbeitstage": "Mo"})



class SammelImportGruende(MitStand):
    """POST /api/tage (tage_import): Alle Tage werden geprüft, je abgelehntem Tag steht der Grund in der Antwort; nichts gespeichert."""

    def test_gruende_je_tag(self):
        tage = [{"datum": "2026-11-16", "art": "", "dst": "08:00"}, {"datum": SAMSTAG.isoformat(), "art": "urlaub"},
                {"datum": NEUJAHR.isoformat(), "art": "gleittag"}]
        with self.assertRaises(Fehler) as f:
            rz.tage_import(self.db, {"tage": tage})
        z = f.exception.zusatz
        self.assertEqual(z["anzahl_abgelehnt"], 2)
        self.assertEqual([(g["nr"], g["datum"]) for g in z["abgelehnt"]], [(1, "2026-11-14"), (2, "2027-01-01")])
        self.assertIn("2 von 3 Tagen abgelehnt", str(f.exception))
        self.assertFalse(self.db.tage(2026))

    def test_ohne_fehler_wie_bisher(self):
        self.assertEqual(rz.tage_import(self.db, {"tage": [{"datum": "2026-11-16", "art": "", "dst": "08:00"}]}), {"ok": True, "tage": 1})


WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app", "web")
ARBEITSZEIT_ZIEL = "#/einstellungen/arbeitszeit"


def _web(pfad: str) -> str:
    """Quelltext einer Datei der Oberfläche (app/web/<pfad>)."""
    with open(os.path.join(WEB, pfad), encoding="utf-8") as f:
        return f.read()


class Runde2AbschnittWeg1(MitStand):
    """Runde 2: Abschnitt nur mit Wochenstunden (Weg 1) prüft jeden Tag gegen die an diesem Tag geltenden Arbeitstage, auch wenn die Regeln
    sich im Zeitraum ändern (Entscheidung des Entwicklers 29.11.2026; vorher nur gegen den Tag „von“)."""

    def test_regelwechsel_im_abschnitt_ueber_jahreswechsel(self):
        konfig.aendern({"wochenstunden": 20, "arbeitstage": "Mo"}, "ab_datum", "2028-01-01")
        with self.assertRaisesRegex(Fehler, "^Wochenstunden"):           # Dezember Mo–Fr (6:00), ab 01.01.2028 nur Mo: 30:00
            rein.abschnitt_speichern(self.db, {"von": "2027-12-01", "bis": "2028-01-31", "art": "teilzeit", "wochenstunden": 30})
        self.assertEqual(self.db.abschnitte(), [])

    def test_regelwechsel_nach_dem_abschnitt_zaehlt_nicht(self):
        konfig.aendern({"wochenstunden": 20, "arbeitstage": "Mo"}, "ab_datum", "2028-03-01")
        self.assertTrue(rein.abschnitt_speichern(self.db, {"von": "2027-12-01", "bis": "2028-02-29", "art": "teilzeit", "wochenstunden": 30})["ok"])

    def test_regelwechsel_genau_am_bis_zaehlt(self):
        konfig.aendern({"wochenstunden": 20, "arbeitstage": "Mo"}, "ab_datum", "2032-02-29")    # Schalttag
        with self.assertRaisesRegex(Fehler, "^Wochenstunden"):
            rein.abschnitt_speichern(self.db, {"von": "2032-02-01", "bis": "2032-02-29", "art": "teilzeit", "wochenstunden": 30})


class Runde2BestandUeber24(MitStand):
    """Runde 2: Regeln über 24:00 je Tag aus einer alten Sicherung oder dem Sync bleiben lesbar. Speichern unter Einstellungen geht weiter, wenn
    Wochenstunden und Arbeitstage gleich bleiben; eine Änderung daran muss gültig sein. „Zu tun“ meldet den Bestand (gelb, Knopf zu Arbeitszeit)."""

    HEUTE = date(2026, 12, 1)

    def setUp(self):
        """Setzt wie aus einer alten Sicherung 60 Wochenstunden an zwei Tagen, also über 24 Stunden je Tag, ohne die Prüfung des
        Tagessolls."""
        super().setUp()
        with mock.patch.object(konfig, "tagessoll_pruefen", lambda *_a: None):        # Bestand wie aus einer alten Sicherung
            konfig.aendern({"wochenstunden": 60, "arbeitstage": "Mo,Di"}, "rueckwirkend")

    def _eintrag(self):
        """Der Zu-tun-Eintrag „tagessoll“ am Tag HEUTE (Liste mit höchstens einem Eintrag)."""
        return [e for e in zutun.eintraege(self.db, self.HEUTE, {}) if e["id"] == "tagessoll"]

    def test_andere_felder_speichern_trotz_bestand(self):
        for modus in ("ab_heute", "rueckwirkend", "ueberall"):
            with self.subTest(modus=modus):
                konfig.aendern({"wochenstunden": 60, "arbeitstage": "Di,Mo", "urlaub_tage": 28}, modus)   # die Seite schickt alle Felder
        self.assertEqual((konfig.CFG["wochenstunden"], konfig.CFG["urlaub_tage"]), (60, 28))

    def test_nur_anderes_feld_ohne_wochenstunden(self):
        konfig.aendern({"urlaub_tage": 27}, "ab_heute")
        self.assertEqual(konfig.CFG["urlaub_tage"], 27)

    def test_aenderung_der_wochenstunden_muss_gueltig_sein(self):
        for werte in ({"wochenstunden": 59, "arbeitstage": "Mo,Di"}, {"wochenstunden": 60, "arbeitstage": "Mo"}, {"arbeitstage": "Mo"}):
            with self.subTest(werte=werte), self.assertRaisesRegex(konfig.KonfigFehler, "^Wochenstunden"):
                konfig.aendern(werte, "ab_heute")
        konfig.aendern({"wochenstunden": 48, "arbeitstage": "Mo,Di"}, "ab_heute")
        self.assertEqual(konfig.CFG["wochenstunden"], 48)

    def test_zutun_gelb_mit_knopf_zu_arbeitszeit(self):
        e = self._eintrag()
        self.assertEqual(len(e), 1)
        self.assertEqual((e[0]["stufe"], e[0]["ziel"]), ("gelb", ARBEITSZEIT_ZIEL))
        self.assertTrue(e[0]["text"].startswith("Wochenstunden passen nicht zu den Arbeitstagen"))

    def test_zutun_weg_wenn_gueltig(self):
        konfig.aendern({"wochenstunden": 48, "arbeitstage": "Mo,Di"}, "rueckwirkend")
        self.assertEqual(self._eintrag(), [])

    def test_zutun_genau_24_stunden_ohne_eintrag(self):
        konfig.aendern({"wochenstunden": 24, "arbeitstage": "Mo"}, "rueckwirkend")
        self.assertEqual(self._eintrag(), [])


class Runde2Texte(unittest.TestCase):
    """Runde 2: Hilfe (Datenschutz, update) nennt den zweiten Versuch; Tag-Blatt nutzt denselben Hinweis wie die Seite Urlaub."""

    def test_hilfe_update_und_datenschutz(self):
        hilfe = _web("seiten/hilfe.js")
        for eintrag in ("  update:", "  datenschutz:"):
            zeile = next(z for z in hilfe.splitlines() if z.startswith(eintrag + " {titel:"))
            with self.subTest(eintrag=eintrag):
                self.assertIn("alle 30 Tage (nach einer Fehlantwort am nächsten Tag erneut)", zeile.replace("Alle", "alle"))

    def test_minus_hinweis_eine_funktion_fuer_urlaub_und_tagblatt(self):
        self.assertIn("const minusHinweis", _web("darstellung.js"))
        self.assertNotIn("const minusHinweis", _web("seiten/urlaub.js"))
        tb = _web("bausteine/tagblatt.js")
        self.assertIn("minusHinweis(", tb)
        self.assertIn('id="ur-minus-zeile"', tb)


class Runde2DemoProfile(unittest.TestCase):
    """Runde 2: Kein mitgeliefertes Profil hat ein Tagessoll über 24:00 (die Demo baut aus den Profilen)."""

    def test_mitgelieferte_profile(self):
        for name, p in konfig.PROFILE_FEST.items():
            w = {**konfig.STANDARD, **p["werte"]}
            with self.subTest(profil=name):
                konfig.tagessoll_pruefen(w["wochenstunden"], w["arbeitstage"])


if __name__ == "__main__":
    unittest.main()
