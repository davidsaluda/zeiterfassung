# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Tempo-Verbesserung C (15.12.2026): Die Prognosen der Quote-Karte werden nicht doppelt gerechnet.
1) quote_ampel reicht seine Summe je Zeitraum an die Prognose weiter (vorher rechnete hochrechnung sie neu: summe 4 statt 2).
2) Ohne laufende Uhr merkt sich prognose ihr Ergebnis je Jahr, Monat, Tag, Zeitformat und Regelstand bis zum nächsten Schreiben, sodass
   /api/monat, /api/jahr, /api/horest, „Zu tun“ und /api/quote/ampel sie einmal rechnen. Mit laufender Uhr rechnet quote_ampel immer selbst.
3) Oberfläche: Live-Stand und Monat starten die Ampel-Abfrage gleichzeitig mit den anderen Abfragen.
Referenz ist überall der alte Weg: prognose mit übergebenen Tagen (am Merker vorbei) und eigener Summe."""
import os
import sys
import unittest
from datetime import date, datetime, timedelta
from unittest import mock

from daten import konfig
from daten import stempel
from kern import bericht
from kern import regeln
from kern.regeln import Abschnitt
from tests.vorlage import standard_db as _db  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from webtext import block, lesen  # noqa: E402

TAG = 480
MAERZ_2037_VOR_16 = list(range(2, 7)) + list(range(9, 14))        # Mo 02.–Fr 13.03.2037: 10 Arbeitstage
MITTAG = datetime(2037, 3, 16, 12, 0)                              # Mo 16.03.2037 12:00


def _tage(db, jahr, monat, tage, ho=TAG, dst=0):
    """Trägt an den Tagen „tage“ des Monats je ho und dst Minuten ein."""
    for t in tage:
        db.tag_setzen(date(jahr, monat, t), ho, dst, "", "")


def _referenz(db, jetzt: datetime, m=None, zeitformat="hhmm"):
    """Prognose auf dem alten Weg (Tage übergeben, eigene Summe, am Merker vorbei), mit der heute gestarteten Uhr wie quote_ampel."""
    heute = jetzt.date()
    tage = db.tage(heute.year)
    laufend = bericht._laufend_heute(db, jetzt, heute)
    if laufend:
        tage = bericht._mit_laufender_uhr(tage, heute, laufend)
    return bericht.prognose(db, heute.year, m, heute=heute, zeitformat=zeitformat, tage=tage)


def _karten_prognosen(a):
    """(Monats-, Jahresprognose) der Karten einer Antwort von quote_ampel."""
    return a["karte"]["monat_prognose"], a["jahr"]["karte"]["jahr_prognose"]


class MaerzTag(date):
    """date mit festem today() am Tag von MITTAG: die Routen rechnen mit date.today(), die Ampel mit MITTAG (kein Wackeln um Mitternacht)."""

    @classmethod
    def today(cls):
        """Der feste Tag 16.03.2037."""
        return cls(MITTAG.year, MITTAG.month, MITTAG.day)


def _zaehlen(name: str, aufruf):
    """Ruft aufruf() auf und zählt dabei die Aufrufe von bericht.<name>. Rückgabe: Zahl."""
    echt = getattr(bericht, name)
    with mock.patch.object(bericht, name, side_effect=echt) as zaehler:
        aufruf()
    return zaehler.call_count


class AmpelGleichAlterWeg(unittest.TestCase):
    """Die Prognosen der Karte sind die des alten Wegs, kalt und mit gefülltem Merker in beiden Reihenfolgen."""

    def _gleich(self, db, jetzt):
        """Kalt, nach den Routen (Merker voll) und vor ihnen: Karte = Referenz, Routen-Weg = Referenz ohne Uhr."""
        heute = jetzt.date()
        erwartet = (_referenz(db, jetzt, heute.month), _referenz(db, jetzt))
        db._geaendert()
        self.assertEqual(_karten_prognosen(bericht.quote_ampel(db, jetzt)), erwartet)     # kalt, danach füllt die Ampel den Merker
        ohne_uhr = bericht.prognose(db, heute.year, heute.month, heute=heute, tage=db.tage(heute.year))
        self.assertEqual(bericht.prognose(db, heute.year, heute.month, heute=heute), ohne_uhr)          # nie der Wert mit Uhr
        db._geaendert()
        bericht.prognose(db, heute.year, heute.month, heute=heute)                       # Routen zuerst
        bericht.prognose(db, heute.year, heute=heute)
        self.assertEqual(_karten_prognosen(bericht.quote_ampel(db, jetzt)), erwartet)

    def test_monatsmitte(self):
        db = _db(self)
        _tage(db, 2037, 3, MAERZ_2037_VOR_16)
        self._gleich(db, MITTAG)

    def test_null_minuten(self):
        """Nichts eingetragen, Sa 28.02.2037 (kein Arbeitstag mehr im Monat)."""
        self._gleich(_db(self), datetime(2037, 2, 28, 12, 0))

    def test_jahreswechsel(self):
        """Mo 04.01.2038: Dezember 2037 zählt nicht."""
        db = _db(self)
        _tage(db, 2037, 12, [28, 29, 30, 31])
        self._gleich(db, datetime(2038, 1, 4, 10, 0))

    def test_silvester(self):
        """Do 31.12.2037: letzter Tag von Monat und Jahr."""
        db = _db(self)
        _tage(db, 2037, 12, [28, 29, 30])
        self._gleich(db, datetime(2037, 12, 31, 9, 0))

    def test_schaltjahr(self):
        """Di 29.02.2028."""
        db = _db(self)
        _tage(db, 2028, 2, [21, 22, 23, 24, 25])
        self._gleich(db, datetime(2028, 2, 29, 9, 0))

    def test_feiertag(self):
        """Do 14.05.2037 (Himmelfahrt) mit Urlaub danach."""
        db = _db(self)
        _tage(db, 2037, 5, [4, 5, 6, 7, 8])
        for t in range(18, 23):
            db.tag_setzen(date(2037, 5, t), 0, 0, "urlaub", "")
        self._gleich(db, datetime(2037, 5, 14, 9, 0))

    def test_teilzeit_ueber_den_jahreswechsel(self):
        """Teilzeit 20 h vom 01.06.2036 bis 30.06.2037 (beginnt im Vorjahr), danach Elternzeit mit 0 h."""
        db = _db(self)
        _tage(db, 2037, 3, MAERZ_2037_VOR_16)
        db.abschnitt_speichern(Abschnitt(date(2036, 6, 1), date(2037, 6, 30), 20.0, "teilzeit"))
        db.abschnitt_speichern(Abschnitt(date(2037, 7, 1), date(2037, 12, 31), 0.0, "elternzeit"))
        self._gleich(db, MITTAG)

    def test_ohne_grenze(self):
        """Modus „ohne Grenze“: nur die Karten."""
        db = _db(self)
        konfig.setzen({"ho_modus": "ohne"})
        self.addCleanup(konfig.zuruecksetzen)
        _tage(db, 2037, 3, MAERZ_2037_VOR_16)
        self._gleich(db, MITTAG)

    def test_ohne_ho(self):
        """Nur Büro eingetragen."""
        db = _db(self)
        _tage(db, 2037, 3, MAERZ_2037_VOR_16, ho=0, dst=TAG)
        self._gleich(db, MITTAG)

    def test_mit_startwerten(self):
        """Startwerte zählen in der Jahresprognose."""
        db = _db(self)
        db.startwerte_setzen({"ab": "2037-03-02", "ho_min": 6000, "dst_min": 1200, "urlaub": 0, "gleittage": 0, "krank": 0, "kind_krank": 0,
                              "gleitzeit_min": 0, "freizeit_min": 0}, sichern=False)
        _tage(db, 2037, 3, MAERZ_2037_VOR_16)
        self._gleich(db, MITTAG)

    def test_laufende_uhr(self):
        """Uhr HO seit 08:00: die Karte rechnet mit ihr, der Routen-Weg ohne sie, keiner bekommt den Wert des anderen."""
        db = _db(self)
        _tage(db, 2037, 3, MAERZ_2037_VOR_16)
        stempel.start(db, "ho", datetime(2037, 3, 16, 8, 0))
        self._gleich(db, MITTAG)
        ohne = bericht.prognose(db, 2037, 3, heute=MITTAG.date(), tage=db.tage(2037))
        self.assertNotEqual(_karten_prognosen(bericht.quote_ampel(db, MITTAG))[0], ohne)

    def test_uhr_ueber_mitternacht_zaehlt_nicht(self):
        """Uhr seit gestern 22:00: heute zählt sie nicht (wie ohne Uhr)."""
        db = _db(self)
        _tage(db, 2037, 3, MAERZ_2037_VOR_16)
        stempel.start(db, "ho", datetime(2037, 3, 15, 22, 0))
        self._gleich(db, datetime(2037, 3, 16, 0, 30))


class MerkerVerfaellt(unittest.TestCase):
    """Der Merker gibt nie einen alten Wert: nach Eintrag, Büro-Rate, Regeländerung, anderem Tag, anderem Zeitformat, Uhr."""

    def setUp(self):
        """März 2037 mit 10 HO-Tagen, Prognose des Monats am 16.03. gemerkt."""
        self.db = _db(self)
        _tage(self.db, 2037, 3, MAERZ_2037_VOR_16)
        self.heute = MITTAG.date()
        self.vorher = bericht.prognose(self.db, 2037, 3, heute=self.heute)

    def _frisch(self, heute=None, zeitformat="hhmm"):
        """(gemerkter Weg, alter Weg) für den März 2037."""
        heute = heute or self.heute
        return (bericht.prognose(self.db, 2037, 3, heute=heute, zeitformat=zeitformat),
                bericht.prognose(self.db, 2037, 3, heute=heute, zeitformat=zeitformat, tage=self.db.tage(2037)))

    def _neu_und_gleich(self, **kw):
        """Nach einer Änderung: gemerkter Weg = alter Weg und anders als vorher."""
        neu, alt = self._frisch(**kw)
        self.assertEqual(neu, alt)
        self.assertNotEqual(neu, self.vorher)

    def test_nach_eintrag(self):
        self.db.tag_setzen(date(2037, 3, 16), 0, TAG, "", "")
        self._neu_und_gleich()

    def test_aufrufer_aendert_den_merker_nicht(self):
        """Ein Aufrufer, der das Ergebnis ändert (oben und in varianten), ändert nicht den nächsten gemerkten Wert."""
        erwartet = bericht.prognose(self.db, 2037, 3, heute=self.heute, tage=self.db.tage(2037))
        self.vorher["status"] = "veraendert"
        self.vorher["varianten"].clear()
        self.assertEqual(bericht.prognose(self.db, 2037, 3, heute=self.heute), erwartet)

    def test_nach_bueroquote_von_hand(self):
        self.db.meta_setzen(bericht.RATE_SCHLUESSEL["monat"], "4")
        self._neu_und_gleich()

    def test_nach_regelaenderung_ohne_schreiben(self):
        """konfig.setzen schreibt nicht in die Datenbank; der Regelstand gehört in den Schlüssel."""
        konfig.setzen({"ho_grenze": 50})
        self.addCleanup(konfig.zuruecksetzen)
        self._neu_und_gleich()

    def test_naechster_tag(self):
        self._neu_und_gleich(heute=self.heute + timedelta(days=1))

    def test_anderes_zeitformat(self):
        self._neu_und_gleich(zeitformat="dezimal")

    def test_uhr_starten_und_stoppen(self):
        """Mit Uhr bekommt die Ampel ihren eigenen Wert; nach „Gehen“ rechnet der gemerkte Weg neu."""
        stempel.start(self.db, "dst", datetime(2037, 3, 16, 8, 0))
        self.assertEqual(_karten_prognosen(bericht.quote_ampel(self.db, MITTAG))[0], _referenz(self.db, MITTAG, 3))
        self.assertEqual(bericht.prognose(self.db, 2037, 3, heute=self.heute), self.vorher)
        stempel.stop(self.db, MITTAG)
        self._neu_und_gleich()


class WenigerRechnen(unittest.TestCase):
    """Aufrufzahlen: die Ampel rechnet je Zeitraum eine Summe; ein Live-Stand ohne Uhr rechnet jede Prognose einmal."""

    def setUp(self):
        """März 2037 mit 10 HO-Tagen."""
        self.db = _db(self)
        _tage(self.db, 2037, 3, MAERZ_2037_VOR_16)

    def test_ampel_summe_je_zeitraum_einmal(self):
        """Kalt 2 statt 4 Summen, mit laufender Uhr ebenso."""
        self.db._geaendert()
        self.assertEqual(_zaehlen("summe", lambda: bericht.quote_ampel(self.db, MITTAG)), 2)
        stempel.start(self.db, "ho", datetime(2037, 3, 16, 8, 0))
        self.db._geaendert()
        self.assertEqual(_zaehlen("summe", lambda: bericht.quote_ampel(self.db, MITTAG)), 2)

    def test_prognosen_eines_tages_einmal(self):
        """Monat, Jahr, horest (wie die Routen) und die Ampel: 2 Hochrechnungen statt 7. Die Routen rechnen mit date.today() (fest MITTAG)."""
        jetzt, j, m = MITTAG, MITTAG.year, MITTAG.month

        def live_stand():
            """Die Abfragen des Live-Stands, die Prognosen enthalten."""
            bericht.monat(self.db, j, m)
            bericht.jahr(self.db, j)
            bericht.horest(self.db, j, m)
            bericht.quote_ampel(self.db, jetzt)
        self.db._geaendert()
        with mock.patch.object(bericht, "date", MaerzTag):
            self.assertEqual(_zaehlen("hochrechnung", live_stand), 2)

    def test_mit_uhr_rechnet_die_ampel_selbst(self):
        """Laufende Uhr: die Ampel rechnet ihre 2 Prognosen selbst, die Routen ihre gemerkten."""
        jetzt, j, m = MITTAG, MITTAG.year, MITTAG.month
        stempel.start(self.db, "ho", jetzt - timedelta(minutes=30))
        self.db._geaendert()
        with mock.patch.object(bericht, "date", MaerzTag):
            self.assertEqual(_zaehlen("hochrechnung", lambda: (bericht.monat(self.db, j, m), bericht.quote_ampel(self.db, jetzt))), 4)


class AbfrageGleichzeitig(unittest.TestCase):
    """Live-Stand und Monat warten mit der Ampel-Abfrage nicht mehr auf die anderen Abfragen (Befund 15.12.2026)."""

    def _pruefen(self, datei, kopf, aufruf, bis):
        """Im Rumpf von kopf steht aufruf vor der Stelle bis (nach dem Warten auf die anderen) und nirgends „await quoteAmpelLaden“."""
        rumpf = block(lesen(datei), kopf)
        self.assertNotIn("await quoteAmpelLaden", rumpf)
        self.assertIn(aufruf, rumpf[:rumpf.index(bis)])

    def test_live_stand(self):
        self._pruefen("seiten/start.js", "async function seiteStart(", "quoteAmpelLaden(j, m)", "if (mein !== zeigenZaehler)")

    def test_monat(self):
        self._pruefen("seiten/monat.js", "async function seiteMonat(", "quoteAmpelLaden(jahr, monat)", "const heuteIso")

    def test_sofort_vor_allen_anderen(self):
        """Die Ampel startet als erste Abfrage, nicht hinter /demo (Alltag schnell; beim ersten Start einmal umsonst, gewollt)."""
        rumpf = block(lesen("seiten/start.js"), "async function seiteStart(")
        self.assertLess(rumpf.index("const qaLaden = quoteAmpelLaden(j, m);"), rumpf.index("await Promise.all("))
        self.assertNotIn(".then(d => einrichtung", rumpf)

if __name__ == "__main__":
    unittest.main()
