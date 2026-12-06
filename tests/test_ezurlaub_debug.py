# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging 29.11.2026, ezurlaub: 1) Regel elternzeit_kuerzen „Urlaub bei Elternzeit kürzen (§ 17 BEEG)“, ab Werk aus, versioniert.
An: Erholungsurlaub je vollem Kalendermonat Elternzeit (Abschnitt Elternzeit mit 0 Std.) um 1/12 gekürzt, der Rest zugunsten der Person
auf ganze Tage aufgerundet (wie Zusatzurlaub), Elternteilzeit kürzt nicht, Zusatzurlaub wird nicht gekürzt. 2) Urlaub, angesparter Urlaub,
Gleittag und Familientag an einem Werktag in der Elternzeit (Soll 0) lehnt das Speichern ab; alte solche Tage bekommen einen Hinweis
(Feld ohne_stunden_urlaub) und zählen nicht (seit der Entscheidung des Entwicklers vom 29.11.2026). Grenzfälle: Beginn/Ende mitten im Monat, Jahreswechsel, Schaltjahr, Teilzeit davor.
Nur erfundene Tage, nie die echte Datenbank."""
import json
import os
import re
import shutil
import unittest
from datetime import date

from daten import demo, konfig, sync
from kern import bericht, planung, regeln
from kern import urlaub as ur
from kern.regeln import Abschnitt
from routen import routen_urlaub, routen_zeiten as rz
from routen.eingabe import Fehler
from tests.vorlage import frisch
from tests.test_gegen_tagleer_2911 import tag_seite, woche_seite
from tests.test_gegen_taglive import oberflaeche, KEINE_UHR

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app", "web")
SCHALTER = "elternzeit_kuerzen"
SPERRE = "In der Elternzeit wird kein Urlaub gebraucht."
HINWEIS_ALT = "Zählt nicht: Elternzeit (0 Std.). Bitte ändern oder leeren."     # Entscheidung des Entwicklers 29.11.2026: zählt nicht
MONTAG_EZ = date(2027, 4, 12)                  # Montag in der Elternzeit April bis Juni 2027


def lesen(name: str) -> str:
    """Quelltext einer Datei der Oberfläche."""
    with open(os.path.join(WEB, name), encoding="utf-8") as f:
        return f.read()


def ez(von: date, bis: date, stunden: float = 0, art: str = "elternzeit") -> Abschnitt:
    """Abschnitt Elternzeit (ab Werk 0 Std., keine Arbeitstage)."""
    return Abschnitt(von, bis, stunden, art, "")


class Basis(unittest.TestCase):
    """Regeln ab Werk vor und nach jedem Test."""

    def setUp(self):
        """Setzt die Voreinstellungen vor und nach dem Test zurück."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)

    def an(self, ab: str = None):
        """Schalter an, rückwirkend oder ab einem Datum."""
        konfig.aendern({SCHALTER: True}, "ab_datum" if ab else "rueckwirkend", ab)


class Regel(Basis):
    """Die Regel selbst: ab Werk aus, nur Wahrheitswerte, alte Regeln ohne den Schlüssel gelten als aus."""

    def test_ab_werk_aus(self):
        self.assertIs(konfig.STANDARD[SCHALTER], False)
        self.assertIs(konfig.fuer(date(2027, 1, 1))[SCHALTER], False)

    def test_nur_wahrheitswert(self):
        with self.assertRaises(konfig.KonfigFehler):
            konfig.pruefen({SCHALTER: "ja"})
        self.assertIs(konfig.pruefen({SCHALTER: True})[SCHALTER], True)

    def test_alte_regel_ohne_schluessel_ist_aus(self):
        """Gespeicherte Regeln einer älteren Fassung (ohne den Schlüssel) werden mit STANDARD aufgefüllt."""
        self.assertIs(konfig._aufgefuellt({"urlaub_tage": 28})[SCHALTER], False)

    def test_sync_format_springt(self):
        """Neuer Regelwert, der Rechenwerte ändert: Format 9, ältere Geräte melden „bitte aktualisieren“ statt still ungekürzt zu rechnen.
        Seit 01.12.2026 Format 10 (ignorierte Befunde von „Daten prüfen“); der Sprung von 9 bleibt."""
        self.assertGreaterEqual(sync.FORMAT, 9)

    def test_regel_wandert_in_der_sync_datei(self):
        a, b = frisch(geraet="a" * 16), frisch(geraet="b" * 16)
        self.an()
        konfig.speichern(a)
        paket = sync.paket(a)
        self.assertIn(SCHALTER, paket.decode("utf-8"))
        konfig.zuruecksetzen()
        sync.zusammenfuehren(b, sync.paket_lesen(paket))
        self.assertIs(konfig.fuer(date(2027, 1, 1))[SCHALTER], True)

    def test_demo_baut_neu_wenn_die_regel_wechselt(self):
        """Ändert sich die Regel, passt die Demo nicht mehr (ihr Urlaubslimit hängt am gekürzten Anspruch); mit der Regel an baut sie ohne Fehler."""
        db = frisch()
        demo.zuruecksetzen(db, samen=1)
        self.assertTrue(demo.passt(db))
        self.an()
        self.assertFalse(demo.passt(db))
        demo.zuruecksetzen(db, samen=1)
        self.assertTrue(demo.passt(db))


class Monate(Basis):
    """ur.elternzeit_monate: volle Kalendermonate Elternzeit mit 0 Std., in denen die Regel gilt."""

    def test_aus_zaehlt_nichts(self):
        self.assertEqual(ur.elternzeit_monate(2027, [ez(date(2027, 1, 1), date(2027, 12, 31))]), 0)

    def test_ganze_monate(self):
        self.an()
        self.assertEqual(ur.elternzeit_monate(2027, [ez(date(2027, 3, 1), date(2027, 5, 31))]), 3)
        self.assertEqual(ur.elternzeit_monate(2027, [ez(date(2027, 1, 1), date(2027, 12, 31))]), 12)

    def test_beginn_und_ende_mitten_im_monat(self):
        self.an()
        self.assertEqual(ur.elternzeit_monate(2027, [ez(date(2027, 3, 15), date(2027, 5, 31))]), 2)
        self.assertEqual(ur.elternzeit_monate(2027, [ez(date(2027, 3, 1), date(2027, 5, 30))]), 2)
        self.assertEqual(ur.elternzeit_monate(2027, [ez(date(2027, 3, 2), date(2027, 3, 31))]), 0)

    def test_ueber_den_jahreswechsel(self):
        self.an()
        a = [ez(date(2026, 11, 1), date(2027, 2, 28))]
        self.assertEqual(ur.elternzeit_monate(2026, a), 2)
        self.assertEqual(ur.elternzeit_monate(2027, a), 2)

    def test_schaltjahr_februar(self):
        self.an()
        self.assertEqual(ur.elternzeit_monate(2028, [ez(date(2028, 2, 1), date(2028, 2, 28))]), 0)
        self.assertEqual(ur.elternzeit_monate(2028, [ez(date(2028, 2, 1), date(2028, 2, 29))]), 1)
        self.assertEqual(ur.elternzeit_monate(2027, [ez(date(2027, 2, 1), date(2027, 2, 28))]), 1)

    def test_elternteilzeit_kuerzt_nicht(self):
        self.an()
        self.assertEqual(ur.elternzeit_monate(2027, [ez(date(2027, 1, 1), date(2027, 12, 31), 20, "elternteilzeit")]), 0)
        self.assertEqual(ur.elternzeit_monate(2027, [ez(date(2027, 1, 1), date(2027, 12, 31), 20)]), 0)

    def test_teilzeit_davor_und_drumherum(self):
        """Ein späterer Abschnitt gilt (abschnitt_fuer): Elternzeit Juni bis August in einem Teilzeit-Jahr ergibt 3 Monate."""
        self.an()
        a = [Abschnitt(date(2027, 1, 1), date(2027, 12, 31), 20, "teilzeit", "Mo,Di,Mi"), ez(date(2027, 6, 1), date(2027, 8, 31))]
        self.assertEqual(ur.elternzeit_monate(2027, a), 3)

    def test_elternteilzeit_mitten_im_monat_bricht_ihn(self):
        self.an()
        a = [ez(date(2027, 3, 1), date(2027, 5, 31)), ez(date(2027, 4, 10), date(2027, 4, 20), 15, "elternteilzeit")]
        self.assertEqual(ur.elternzeit_monate(2027, a), 2)

    def test_zwei_anschliessende_abschnitte(self):
        self.an()
        a = [ez(date(2027, 3, 1), date(2027, 3, 15)), ez(date(2027, 3, 16), date(2027, 4, 30))]
        self.assertEqual(ur.elternzeit_monate(2027, a), 2)

    def test_versioniert_gilt_am_ersten_und_letzten_des_monats(self):
        """Schalter ab 01.04.: März zählt nicht; Schalter ab 15.04.: April auch nicht (nicht den ganzen Monat an)."""
        self.an("2027-04-01")
        self.assertEqual(ur.elternzeit_monate(2027, [ez(date(2027, 3, 1), date(2027, 5, 31))]), 2)
        konfig.zuruecksetzen()
        self.an("2027-04-15")
        self.assertEqual(ur.elternzeit_monate(2027, [ez(date(2027, 3, 1), date(2027, 5, 31))]), 1)


class Kuerzung(unittest.TestCase):
    """ur.erholung_gekuerzt: 1/12 je Monat, Rest auf ganze Tage aufgerundet (zugunsten der Person), ohne Monat unverändert, nie mehr als vorher."""

    def test_rundung(self):
        for anspruch, monate, erwartet in ((30, 0, 30), (30, 6, 15), (30, 1, 28), (30, 3, 23), (30, 12, 0), (25, 5, 15),
                                           (28.5, 0, 28.5), (0, 4, 0), (24, 6, 12), (30, 11, 3), (5.5, 1, 5.5), (0.5, 1, 0.5), (0.5, 12, 0)):
            with self.subTest(anspruch=anspruch, monate=monate):
                self.assertEqual(ur.erholung_gekuerzt(anspruch, monate), erwartet)


class Stand(Basis):
    """bericht.urlaub_stand: gekürzter Anspruch, Feld elternzeit_kuerzung, gespeicherter Erholungsurlaub bleibt, Übertrag rechnet neu."""

    def setUp(self):
        """Legt eine frische Datenbank mit Elternzeit April bis Juni 2027 an."""
        super().setUp()
        self.db = frisch()
        self.db.abschnitt_speichern(ez(date(2027, 4, 1), date(2027, 6, 30)))

    def test_aus_unveraendert(self):
        u = bericht.urlaub_stand(self.db, 2027)
        self.assertEqual((u["anspruch"], u["erholung"], u["elternzeit_kuerzung"]), (30, 30, 0))

    def test_an_gekuerzt(self):
        """3 Monate: 30 · 9/12 = 22,5 → 23, gekürzt um 7; der gespeicherte Erholungsurlaub bleibt 30 (sonst kürzte jedes Speichern noch einmal)."""
        self.an()
        u = bericht.urlaub_stand(self.db, 2027)
        self.assertEqual((u["anspruch"], u["erholung"], u["elternzeit_kuerzung"], u["rest"]), (23, 30, 7, 23))

    def test_zusatzurlaub_bleibt_ungekuerzt(self):
        self.an()
        konfig.aendern({"zusatzurlaub_art": konfig.ZUSATZ_EIGEN, "zusatzurlaub_tage": 4}, "rueckwirkend")
        u = bericht.urlaub_stand(self.db, 2027)
        self.assertEqual((u["anspruch"], u["zusatzurlaub"], u["elternzeit_kuerzung"]), (27, 4, 7))

    def test_speichern_kuerzt_nicht_doppelt(self):
        self.an()
        routen_urlaub.urlaub_speichern(self.db, {"jahr": 2027, "anspruch": bericht.urlaub_stand(self.db, 2027)["erholung"], "eigene_frei": []})
        self.assertEqual(self.db.jahr_einstellung(2027)["anspruch"], 30)
        self.assertEqual(bericht.urlaub_stand(self.db, 2027)["anspruch"], 23)

    def test_uebertrag_ins_folgejahr_rechnet_neu(self):
        """Übertrag 2027 → 2028 mit gekürztem Anspruch; Schalter und Abschnitt ändern ihn sofort (gemerkte Reste verfallen)."""
        self.db.tag_setzen(date(2026, 1, 5), 0, 480, "", "")      # Beginn der Erfassung vor 2027, damit ein Übertrag entsteht
        ohne = bericht.urlaub_stand(self.db, 2028)["uebertrag"]
        self.an()
        mit = bericht.urlaub_stand(self.db, 2028)["uebertrag"]
        self.assertEqual(ohne - mit, 7)
        self.db.abschnitt_speichern(ez(date(2027, 7, 1), date(2027, 7, 31)))
        self.assertEqual(ohne - bericht.urlaub_stand(self.db, 2028)["uebertrag"], 10)   # 4 Monate: 30 · 8/12 = 20

    def test_demo_limit_nutzt_den_gekuerzten_anspruch(self):
        self.an()
        self.assertEqual(demo._jahreslimit(self.db, "urlaub", 2027), 23)


class Sperre(Basis):
    """Urlaub und andere Werktag-Arten an einem Werktag in der Elternzeit (Soll 0): Speichern lehnt ab, alte Tage bekommen einen Hinweis."""

    def setUp(self):
        """Legt eine frische Datenbank mit Elternzeit April bis Juni 2027 an."""
        super().setUp()
        self.db = frisch()
        self.db.abschnitt_speichern(ez(date(2027, 4, 1), date(2027, 6, 30)))

    def test_kern_lehnt_ab(self):
        for art in regeln.WERKTAG_ARTEN:
            with self.subTest(art=art), self.assertRaises(konfig.Meldung) as f:
                regeln.ganzen_tag_pruefen(MONTAG_EZ, art, 0, set(), self.db.abschnitte(), {})
            self.assertEqual(str(f.exception), SPERRE)

    def test_speichern_lehnt_ab_auch_ohne_schalter(self):
        for art in ("urlaub", "angespart", "gleittag"):
            with self.subTest(art=art), self.assertRaises(Fehler) as f:
                rz.tag_speichern(self.db, {"datum": MONTAG_EZ.isoformat(), "art": art, "ho": "", "dst": ""})
            self.assertEqual(str(f.exception), SPERRE)
        self.assertEqual(self.db.tage_alle(), [])

    def test_rand_der_elternzeit_und_elternteilzeit_erlaubt(self):
        """Am Tag vor und nach der Elternzeit und in der Elternteilzeit geht Urlaub."""
        regeln.ganzen_tag_pruefen(date(2027, 3, 31), "urlaub", 0, set(), self.db.abschnitte(), {})
        regeln.ganzen_tag_pruefen(date(2027, 7, 1), "urlaub", 0, set(), self.db.abschnitte(), {})
        etz = [ez(date(2027, 4, 1), date(2027, 6, 30), 20, "elternteilzeit")]
        regeln.ganzen_tag_pruefen(MONTAG_EZ, "urlaub", 0, set(), etz, {})

    def test_wochenende_meldet_weiter_kein_werktag(self):
        with self.assertRaises(konfig.Meldung) as f:
            regeln.ganzen_tag_pruefen(date(2027, 4, 10), "urlaub", 0, set(), self.db.abschnitte(), {})
        self.assertEqual(str(f.exception), regeln.NUR_WERKTAGE.format(name="Erholungsurlaub"))

    def test_andere_arten_bleiben(self):
        """Krank und Elternzeit als Tages-Art in der Elternzeit lehnt die Sperre nicht ab."""
        for art in ("krank", regeln.ELTERNZEIT):
            regeln.ganzen_tag_pruefen(MONTAG_EZ, art, 0, set(), self.db.abschnitte(), {})

    def test_alter_tag_hinweis_und_zaehlt_nicht(self):
        """Vorher gespeicherter Urlaub bleibt stehen, trägt ohne_stunden_urlaub und zählt nicht mehr (Entscheidung des Entwicklers 29.11.2026,
        wie ein alter Tag ohne Werktag): kein Abzug vom Urlaub."""
        self.db.tag_setzen(MONTAG_EZ, 0, 0, "urlaub", "")
        m = bericht.monat(self.db, 2027, 4)
        z = next(z for z in m["tage"] if z["datum"] == MONTAG_EZ.isoformat())
        self.assertEqual(z["ohne_stunden_urlaub"], "Elternzeit (0 Std.)")
        self.assertFalse(z["kein_werktag"])
        anderer = next(z for z in m["tage"] if z["datum"] == "2027-04-13")
        self.assertEqual(anderer["ohne_stunden_urlaub"], "")
        self.assertEqual(bericht.urlaub_stand(self.db, 2027)["genommen"], 0)
        self.assertEqual([t.datum for t in self.db.tage_alle()], [MONTAG_EZ])            # der Eintrag bleibt stehen

    def test_alte_werktag_arten_zaehlen_nirgends(self):
        """Gleittag, Familientag und angesparter Urlaub in der Elternzeit: kein Zähler, kein Abzug vom Konto, kein Jahreslimit;
        der erste Tag nach der Elternzeit (01.07.2027, Donnerstag) zählt wieder."""
        for d, art in ((date(2027, 4, 13), "gleittag"), (date(2027, 4, 14), "familientag"), (date(2027, 4, 15), "angespart"), (date(2027, 7, 1), "gleittag")):
            self.db.tag_setzen(d, 0, 0, art, "")
        s = bericht.jahr_summe(self.db, 2027)
        self.assertEqual((s["gleittage"], s["familientage"], s["angespart"]), (1, 0, 0))
        self.assertEqual(bericht.angespart_genommen(self.db), {})
        arten = {t.datum: t.art for t in self.db.tage_alle()}
        self.assertEqual(regeln.limit_bisher(date(2027, 7, 2), "gleittag", arten, set(), self.db.abschnitte()), 1)

    def test_schaltjahr_und_jahreswechsel(self):
        """Elternzeit 01.12.2027 bis 31.03.2028: Urlaub am 29.02.2028 und am 30.12.2027 zählt nicht, am 03.04.2028 wieder."""
        self.db.abschnitt_speichern(ez(date(2027, 12, 1), date(2028, 3, 31)))
        for d in (date(2027, 12, 30), date(2028, 2, 29), date(2028, 4, 3)):
            self.db.tag_setzen(d, 0, 0, "urlaub", "")
        self.assertEqual(bericht.jahr_summe(self.db, 2027)["urlaub"], 0)
        self.assertEqual(bericht.jahr_summe(self.db, 2028)["urlaub"], 1)

    def test_planen_ueber_die_elternzeit_laesst_sie_aus(self):
        """Ein geplanter Zeitraum über den Beginn der Elternzeit trägt nur die Werktage davor ein, statt am ersten Elternzeit-Tag abzubrechen."""
        heute = date(2027, 3, 1)
        v = planung.vorschau(self.db, "urlaub", date(2027, 3, 29), date(2027, 4, 2), heute)    # 29.03.2027 Ostermontag
        self.assertEqual(v["neu"], ["2027-03-30", "2027-03-31"])
        rz.planen(self.db, "urlaub", v)
        self.assertEqual([t.datum for t in self.db.tage_alle()], [date(2027, 3, 30), date(2027, 3, 31)])

    def test_kern_funktion(self):
        self.assertEqual("Elternzeit (0 Std.)", regeln.ohne_stunden_eintrag(MONTAG_EZ, "gleittag", set(), self.db.abschnitte()))
        self.assertFalse(regeln.ohne_stunden_eintrag(MONTAG_EZ, "krank", set(), self.db.abschnitte()))
        self.assertFalse(regeln.ohne_stunden_eintrag(date(2027, 4, 10), "urlaub", set(), self.db.abschnitte()))


class Oberflaeche(unittest.TestCase):
    """Schalter in den Regeln, Zeile „gekürzt (Elternzeit)“ auf der Seite Urlaub, Hinweis an alten Tagen, Hilfe."""

    def test_schalter_in_den_regeln(self):
        js = lesen("seiten/einstellungen_arbeitszeit.js")
        self.assertIn('id="r-ek"', js)
        self.assertIn("Urlaub bei Elternzeit kürzen (§ 17 BEEG)", js)
        self.assertIn('elternzeit_kuerzen: $("#r-ek").checked', js)
        self.assertIn('$("#r-ek").checked = s.elternzeit_kuerzen', js)

    def test_zeile_auf_der_seite_urlaub(self):
        js = lesen("seiten/urlaub.js")
        self.assertIn("elternzeit_kuerzung", js)

    def test_hilfe(self):
        self.assertIn("§ 17 BEEG", lesen("seiten/hilfe.js"))

    def test_hinweis_im_formular(self):
        self.assertIn("alterTagHinweis(z)", lesen("bausteine/tagblatt.js").split("async function tagBearbeiten(")[1].split("\n}\n")[0])


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class HinweisAlterTag(Basis):
    """Alter Urlaub in der Elternzeit: Hinweis auf der Seite Tag (mit Knopf), in der Zeile der Woche und im Monatsraster; der Werktag daneben ohne."""

    def setUp(self):
        """Legt eine frische Datenbank mit Elternzeit im November 2026 und einem alten Urlaubstag am 16.11.2026 an."""
        super().setUp()
        self.db = frisch()
        self.db.abschnitt_speichern(ez(date(2026, 11, 1), date(2026, 11, 30)))
        self.db.tag_setzen(date(2026, 11, 16), 0, 0, "urlaub", "")

    def test_seite_tag(self):
        r = tag_seite(self.db, "2026-11-16")
        self.assertIn(HINWEIS_ALT, r["seite"])
        self.assertNotIn("kein Werktag", r["seite"])
        self.assertNotIn(HINWEIS_ALT, tag_seite(self.db, "2026-11-17")["seite"])

    def test_woche_zeile(self):
        r = woche_seite(self.db, "2026-11-16")
        self.assertIn(HINWEIS_ALT, " ".join(r["zeilen"]["2026-11-16"]))
        self.assertNotIn(HINWEIS_ALT, " ".join(r["zeilen"]["2026-11-17"]))

    def test_monat_raster_name_und_zeichen(self):
        """Im Raster mit Namen, Rand und Zeichen „!“ wie ein Tag ohne Werktag: der Tag zählt nicht (Entscheidung des Entwicklers 29.11.2026, ezhinweis)."""
        m = json.loads(json.dumps(bericht.monat(self.db, 2026, 11)))
        html = oberflaeche(f"return rasterHtml({json.dumps(m)}, '2026-11-23');", "2026-11-23T10:00:00", "#/monat/2026/11", KEINE_UHR, {})
        zellen = {d: (k, n) for k, d, n in re.findall(r'<div class="([^"]*)" data-d="([^"]+)"[^>]*aria-label="([^"]*)"', html)}
        klasse, name = zellen["2026-11-16"]
        self.assertIn(HINWEIS_ALT, name)
        self.assertIn("kein-werktag", klasse)


if __name__ == "__main__":
    unittest.main()
