# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zum Auftrag 14.12.2026 (T1, T2, T2b: Quote, Monat und Jahr live mit der Uhr), unabhängig vom bauenden Team geschrieben.
Vertrag (tasks/plan.md, Phase 1): GET /api/quote/ampel liefert zusätzlich „karte“ oben (Monat) und unter „jahr“ (Jahr) mit quote, quote_text, rot,
zeilen_ho, zeilen_dst, rest, mit der heute gestarteten Uhr gerechnet. Das Bauteam liefert die Karte in der Form der Quellen (Monat: summe, text,
rot, monat_block, monat_prognose; Jahr: gesamt, text, rot, jahr_prognose); _vertrag bildet sie auf die sechs Felder ab, live gleich gebucht
vergleicht die ganze Karte. Zwei Invarianten über alle Grenzfälle:
1) gestoppt: die Karte zeigt dieselben Werte wie bericht.monat, bericht.horest und bericht.jahr (Quellen von /api/monat, /api/horest, /api/jahr);
2) live gleich gebucht: die Karte bei laufender Uhr ist dieselbe wie nach „Gehen“ zur selben Minute.
Dazu von Hand gerechnete Werte (Standardregeln: Bayern, Mo–Fr, 40 h, Pause 30 min ab 6 h, Regelarbeitszeit 06:00–20:00, Grenze 80 %).
Die Form von „rest“ legt der Vertrag nicht fest: geprüft wird nur, dass der Text der Quelle darin steht. Rest und Prognose der Quellen rechnen mit dem
echten Heute (date.today), darum vergleicht die Invariante 1 sie nur zum echten Jetzt (GegenKarteJetzt); in den Fällen mit festem Tag deckt sie
die Invariante 2 (live gleich gebucht) ab."""
import http.client
import json
import os
import re
import unittest
from datetime import date, datetime

from daten import konfig
from daten import stempel
from kern import bericht
from kern.regeln import Abschnitt
from tests.vorlage import standard_db as _db  # noqa: E402
from tests import vorlage  # noqa: E402

HIER = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HIER, "..", "app", "web")
TAG = 480
KARTE = "karte"
FELDER = ("quote", "quote_text", "rot", "zeilen_ho", "zeilen_dst", "rest")
MAERZ_2037_VOR_16 = list(range(2, 7)) + list(range(9, 14))        # Mo 02.–Fr 13.03.2037: 10 Arbeitstage HO = 4800
DEZEMBER_2037 = [1, 2, 3, 4, 7, 8, 9, 10, 11, 14, 15, 16, 17, 18, 21, 22, 23, 28, 29, 30]
STARTWERTE = {"ab": "2037-07-01", "ho_min": 6000, "dst_min": 1000, "urlaub": 0, "gleittage": 0, "krank": 0, "kind_krank": 0,
              "gleitzeit_min": 0, "freizeit_min": 0}


def _tage(db, jahr, monat, tage, ho=TAG, dst=0):
    """Trägt an den Tagen „tage“ des Monats je ho und dst Minuten ein."""
    for t in tage:
        db.tag_setzen(date(jahr, monat, t), ho, dst, "", "")


def _vertrag(karte: dict) -> dict:
    """Die sechs Felder des Vertrags aus einer Karte (Monat mit monat_block, Jahr mit gesamt und jahr_prognose)."""
    text = karte["text"]
    if "monat_block" in karte:
        quote, rest = karte["monat_block"]["quote_zahl"], karte["monat_block"]["rest"]
    else:
        quote, rest = karte["gesamt"]["quote"], (karte["jahr_prognose"] or {}).get("reserve", "")
    return {"quote": quote, "quote_text": text["quote"], "rot": karte["rot"], "zeilen_ho": text["ho"], "zeilen_dst": text["dst"], "rest": rest}


def _roh(db, jetzt, **zeitraum) -> tuple:
    """(Karte Monat, Karte Jahr) aus bericht.quote_ampel zum Zeitpunkt jetzt, ganz."""
    a = bericht.quote_ampel(db, jetzt, **zeitraum)
    return a[KARTE], a["jahr"][KARTE]


def _karten(db, jetzt, **zeitraum) -> tuple:
    """(Karte Monat, Karte Jahr) zum Zeitpunkt jetzt, abgebildet auf die Felder des Vertrags."""
    return tuple(_vertrag(k) for k in _roh(db, jetzt, **zeitraum))


def _quellen(db, j: int, m: int, zeitformat: str = "hhmm") -> tuple:
    """Erwartete Werte der Karten (Monat, Jahr) aus den Quellen der Seiten: bericht.monat, bericht.horest, bericht.jahr."""
    mo, ho, ja = bericht.monat(db, j, m, zeitformat), bericht.horest(db, j, m, zeitformat), bericht.jahr(db, j, zeitformat)
    monat = {"quote": ho["monat_block"]["quote_zahl"], "quote_text": mo["text"]["quote"], "rot": mo["rot"],
             "zeilen_ho": mo["text"]["ho"], "zeilen_dst": mo["text"]["dst"], "rest": ho["monat_block"]["rest"]}
    jahr = {"quote": ho["jahr_block"]["quote_zahl"], "quote_text": ja["text"]["quote"], "rot": ja["rot"],
            "zeilen_ho": ja["text"]["ho"], "zeilen_dst": ja["text"]["dst"], "rest": (ja["jahr_prognose"] or {}).get("reserve", "")}
    return monat, jahr


class _Vergleich(unittest.TestCase):
    """Gemeinsame Prüfungen: Karte gegen Quellen, live gegen gebucht."""

    def _wie_quelle(self, karte: dict, soll: dict, rest: bool = False) -> None:
        """Zahl, Text und rot genau; HO und Büro (mit rest=True auch der Rest) als Text der Quelle in der Zeile (die Zeilenform legt der Vertrag nicht fest)."""
        self.assertEqual({k: karte[k] for k in ("quote", "quote_text", "rot")}, {k: soll[k] for k in ("quote", "quote_text", "rot")})
        for feld in ("zeilen_ho", "zeilen_dst") + (("rest",) if rest else ()):
            if soll[feld]:
                self.assertIn(soll[feld], json.dumps(karte[feld], ensure_ascii=False), feld)

    def _live_gleich_gebucht(self, db, art, beginn, jetzt, **zeitraum) -> tuple:
        """Uhr art ab beginn: Karten live zu jetzt, dann „Gehen“ zu jetzt; beide gleich und gleich den Quellen. Gibt die Karten (Monat, Jahr) zurück."""
        stempel.start(db, art, beginn)
        live = _roh(db, jetzt, **zeitraum)
        stempel.stop(db, jetzt)
        gebucht = _roh(db, jetzt, **zeitraum)
        self.assertEqual(live, gebucht)
        live, gebucht = tuple(_vertrag(k) for k in live), tuple(_vertrag(k) for k in gebucht)
        j, m = (zeitraum["jahr"], zeitraum["monat"]) if zeitraum else (jetzt.year, jetzt.month)
        soll_monat, soll_jahr = _quellen(db, j, m)
        self._wie_quelle(gebucht[0], soll_monat)
        self._wie_quelle(gebucht[1], soll_jahr)
        return live


class GegenKarteForm(_Vergleich):
    """Form der Antwort: karte je Zeitraum mit allen Feldern, alte Felder bleiben (additiv), Modi ohne/kein/nur."""

    def test_karte_oben_und_im_jahr_mit_allen_feldern(self):
        a = bericht.quote_ampel(_db(self), datetime(2037, 3, 16, 9, 0))
        for k in (a[KARTE], a["jahr"][KARTE]):
            self.assertTrue(set(FELDER) <= set(_vertrag(k)), sorted(k))

    def test_alte_felder_bleiben(self):
        """Additiv: Stufe, nötig, geplant, Quote, jetzt rot, Grenze, laeuft wie bisher (Werte von Hand wie test_quote_ampel: 2112 nötig)."""
        db = _db(self)
        _tage(db, 2037, 3, MAERZ_2037_VOR_16)
        a = bericht.quote_ampel(db, datetime(2037, 3, 16, 8, 0))
        self.assertEqual((a["stufe"], a["noetig_min"], a["noetig"], a["grenze"], a["laeuft"]), ("gelb", 2112, "35:12", 80, False))
        self.assertIn(KARTE, a)

    def test_gestoppt_gleich_den_quellen(self):
        """Ohne Uhr: Karten Monat und Jahr gleich /api/monat, /api/horest, /api/jahr."""
        db = _db(self)
        _tage(db, 2037, 3, MAERZ_2037_VOR_16)
        _tage(db, 2037, 3, [16], ho=0, dst=TAG)
        monat, jahr = _karten(db, datetime(2037, 3, 17, 8, 0))
        soll_monat, soll_jahr = _quellen(db, 2037, 3)
        self._wie_quelle(monat, soll_monat)
        self._wie_quelle(jahr, soll_jahr)

    def test_zeitformat_dezimal_wie_die_quellen(self):
        db = _db(self)
        _tage(db, 2037, 3, MAERZ_2037_VOR_16)
        a = bericht.quote_ampel(db, datetime(2037, 3, 16, 9, 0), "dezimal")
        soll_monat, soll_jahr = _quellen(db, 2037, 3, "dezimal")
        self._wie_quelle(_vertrag(a[KARTE]), soll_monat)
        self._wie_quelle(_vertrag(a["jahr"][KARTE]), soll_jahr)
        self.assertIn("80,00", json.dumps(_vertrag(a[KARTE])["zeilen_ho"]))

    def test_modus_ohne_grenze_zahlen_ohne_stufe(self):
        """Modus „ohne“ (zwei Orte): Karte mit Zahlen, aber keine Ampel-Stufe."""
        db = _db(self)
        konfig.setzen({"ho_modus": "ohne"})
        _tage(db, 2037, 3, MAERZ_2037_VOR_16)
        a = bericht.quote_ampel(db, datetime(2037, 3, 16, 9, 0))
        self.assertEqual(a.get("stufe", ""), "")
        self.assertEqual((_vertrag(a[KARTE])["quote_text"], _vertrag(a["jahr"][KARTE])["quote_text"]), ("100,00 %", "100,00 %"))

    def test_modi_kein_und_nur_nichts_neues(self):
        for modus in ("kein", "nur"):
            with self.subTest(modus=modus):
                db = _db(self)
                konfig.setzen({"ho_modus": modus})
                self.assertEqual(bericht.quote_ampel(db, datetime(2037, 3, 16, 9, 0)), {"stufe": ""})


class GegenKarteLive(_Vergleich):
    """Laufende Uhr: Werte von Hand, live gleich gebucht, gleich den Quellen nach „Gehen“. Stichtag Mo 16.03.2037 nach 10 Tagen HO (4800)."""

    def setUp(self):
        """Leere Datenbank mit 10 Tagen HO im März 2037."""
        self.db = _db(self)
        _tage(self.db, 2037, 3, MAERZ_2037_VOR_16)

    def test_uhr_ho_mit_pflichtpause(self):
        """HO 07:00–14:00 = 420 − 30 Pause = 390: HO 5190 = 86:30, Büro 0, Quote 100,00 %."""
        monat, jahr = self._live_gleich_gebucht(self.db, "ho", datetime(2037, 3, 16, 7, 0), datetime(2037, 3, 16, 14, 0))
        self.assertEqual(monat["quote_text"], "100,00 %")
        self.assertIn("86:30", json.dumps(monat["zeilen_ho"]))
        self.assertIn("86:30", json.dumps(jahr["zeilen_ho"]))

    def test_uhr_buero(self):
        """Büro 08:00–12:00 = 240: HO 4800, Büro 240, Quote 4800 / 5040 = 95,24 %."""
        monat, jahr = self._live_gleich_gebucht(self.db, "dst", datetime(2037, 3, 16, 8, 0), datetime(2037, 3, 16, 12, 0))
        self.assertEqual((monat["quote_text"], jahr["quote_text"]), ("95,24 %", "95,24 %"))
        self.assertIn("04:00", json.dumps(monat["zeilen_dst"]))

    def test_ho_und_buero_am_selben_tag(self):
        """Büro 08:00–10:00 gebucht, HO-Uhr 10:00–12:00: Tag zählt als Büro-Tag, Minuten bleiben je Ort: HO 4920, Büro 120, 4920 / 5040 = 97,62 %."""
        stempel.start(self.db, "dst", datetime(2037, 3, 16, 8, 0))
        stempel.stop(self.db, datetime(2037, 3, 16, 10, 0))
        monat, _ = self._live_gleich_gebucht(self.db, "ho", datetime(2037, 3, 16, 10, 0), datetime(2037, 3, 16, 12, 0))
        self.assertEqual(monat["quote_text"], "97,62 %")
        self.assertIn("82:00", json.dumps(monat["zeilen_ho"]))
        self.assertIn("02:00", json.dumps(monat["zeilen_dst"]))

    def test_kappzeit_vor_regelarbeitszeit(self):
        """Büro-Uhr seit 05:00, jetzt 07:00: nur 06:00–07:00 zählt = 60; Quote 4800 / 4860 = 98,77 % (ohne Kappzeit 97,56 %)."""
        monat, _ = self._live_gleich_gebucht(self.db, "dst", datetime(2037, 3, 16, 5, 0), datetime(2037, 3, 16, 7, 0))
        self.assertEqual(monat["quote_text"], "98,77 %")

    def test_tagesgrenze_zehn_stunden_ohne_freigabe(self):
        """HO-Uhr 06:00–18:00 = 720 − 30 Pause = 690, über 10:00 ohne Freigabe Kappzeit: zählt 600; HO 5400 = 90:00 (live, wie „Gehen“ rechnen würde)."""
        stempel.start(self.db, "ho", datetime(2037, 3, 16, 6, 0))
        monat, jahr = _karten(self.db, datetime(2037, 3, 16, 18, 0))
        self.assertIn("90:00", json.dumps(monat["zeilen_ho"]))
        self.assertIn("90:00", json.dumps(jahr["zeilen_ho"]))

    def test_null_minuten_kommen_und_jetzt_in_derselben_minute(self):
        """Uhr seit 09:00, jetzt 09:00:40: 0 Minuten, Karten wie ohne Uhr."""
        ohne = _roh(self.db, datetime(2037, 3, 16, 9, 0, 40))
        stempel.start(self.db, "ho", datetime(2037, 3, 16, 9, 0))
        self.assertEqual(_roh(self.db, datetime(2037, 3, 16, 9, 0, 40)), ohne)

    def test_uhr_seit_gestern_ueber_mitternacht_zaehlt_nicht(self):
        """Uhr seit Fr 13.03.2037 22:00, jetzt Mo 16.03.2037 01:00: bucht auf jenen Tag, heute zählt sie nicht; Karten wie ohne Uhr."""
        ohne = _roh(self.db, datetime(2037, 3, 16, 1, 0))
        stempel.start(self.db, "ho", datetime(2037, 3, 13, 22, 0))
        self.assertEqual(_roh(self.db, datetime(2037, 3, 16, 1, 0)), ohne)

    def test_merker_der_quellen_verdecken_die_uhr_nicht(self):
        """Erst die Seiten Monat, HO-Rest und Jahr abfragen (gemerkt), dann Uhr: die Karte zählt sie mit; die Seiten danach weiter ohne Uhr."""
        vorher = _quellen(self.db, 2037, 3)
        stempel.start(self.db, "dst", datetime(2037, 3, 16, 8, 0))
        monat, _ = _karten(self.db, datetime(2037, 3, 16, 12, 0))
        self.assertEqual(monat["quote_text"], "95,24 %")
        self.assertEqual(_quellen(self.db, 2037, 3), vorher)

    def test_anderer_zeitraum_bleibt_ruhig(self):
        """Uhr läuft im März; die Karte des vergangenen Februars (falls es sie gibt) und die des künftigen Dezembers bleiben wie die Quellen."""
        stempel.start(self.db, "ho", datetime(2037, 3, 16, 8, 0))
        jetzt = datetime(2037, 3, 16, 12, 0)
        for m in (2, 12):
            with self.subTest(monat=m):
                a = bericht.quote_ampel(self.db, jetzt, jahr=2037, monat=m)
                if KARTE in a:
                    self._wie_quelle(_vertrag(a[KARTE]), _quellen(self.db, 2037, m)[0])

    def test_teilzeit_abschnitt(self):
        """Teilzeit 20 h ab 16.03.2037, HO-Uhr 08:00–12:00 = 240 (keine Pause unter 6 h): HO 5040 = 84:00."""
        self.db.abschnitt_speichern(Abschnitt(date(2037, 3, 16), date(2037, 12, 31), 20.0, "teilzeit"))
        monat, _ = self._live_gleich_gebucht(self.db, "ho", datetime(2037, 3, 16, 8, 0), datetime(2037, 3, 16, 12, 0))
        self.assertIn("84:00", json.dumps(monat["zeilen_ho"]))

    def test_elternzeit_abschnitt(self):
        """Elternzeit 0 h ab 16.03.2037, Büro-Uhr 08:00–10:00: live gleich gebucht gleich den Quellen."""
        self.db.abschnitt_speichern(Abschnitt(date(2037, 3, 16), date(2037, 12, 31), 0.0, "elternzeit"))
        self._live_gleich_gebucht(self.db, "dst", datetime(2037, 3, 16, 8, 0), datetime(2037, 3, 16, 10, 0))


class GegenKarteKalender(_Vergleich):
    """Kalender-Grenzfälle: Monats- und Jahreswechsel, Schaltjahr, Feiertag, Startwerte."""

    def test_monatswechsel(self):
        """Mi 01.04.2037 HO-Uhr 08:00–12:00 nach 10 Tagen HO im März: Monat April nur 04:00 HO, Jahr 84:00 HO."""
        db = _db(self)
        _tage(db, 2037, 3, MAERZ_2037_VOR_16)
        monat, jahr = self._live_gleich_gebucht(db, "ho", datetime(2037, 4, 1, 8, 0), datetime(2037, 4, 1, 12, 0))
        self.assertIn("04:00", json.dumps(monat["zeilen_ho"]))
        self.assertNotIn("84:00", json.dumps(monat["zeilen_ho"]))
        self.assertIn("84:00", json.dumps(jahr["zeilen_ho"]))

    def test_jahreswechsel(self):
        """Mo 04.01.2038 Büro-Uhr 08:00–12:00 nach 20 Tagen HO im Dezember 2037: Jahr 2038 nur Büro 04:00, Quote 0,00 %."""
        db = _db(self)
        _tage(db, 2037, 12, DEZEMBER_2037)
        monat, jahr = self._live_gleich_gebucht(db, "dst", datetime(2038, 1, 4, 8, 0), datetime(2038, 1, 4, 12, 0))
        self.assertEqual((monat["quote_text"], jahr["quote_text"]), ("0,00 %", "0,00 %"))
        self.assertIn("04:00", json.dumps(jahr["zeilen_dst"]))

    def test_schalttag(self):
        """Mi 29.02.2040 Büro-Uhr 08:00–12:00: Februar 2040 Büro 04:00, gleich den Quellen."""
        monat, _ = self._live_gleich_gebucht(_db(self), "dst", datetime(2040, 2, 29, 8, 0), datetime(2040, 2, 29, 12, 0))
        self.assertIn("04:00", json.dumps(monat["zeilen_dst"]))

    def test_feiertag(self):
        """Fr 01.05.2037 (Tag der Arbeit) HO-Uhr 08:00–11:00: live gleich gebucht gleich den Quellen."""
        self._live_gleich_gebucht(_db(self), "ho", datetime(2037, 5, 1, 8, 0), datetime(2037, 5, 1, 11, 0))

    def test_jahr_mit_startwerten_und_ab(self):
        """Ab 01.07.2037, Start HO 6000, Büro 1000; HO 07.–08.09. (960); HO-Uhr Di 15.09. 08:00–12:00 (240): Jahr HO 7200 = 120:00,
        Büro 1000 = 16:40, Quote 7200 / 8200 = 87,80 %; Monat September HO 1200 = 20:00."""
        db = _db(self)
        db.startwerte_setzen(STARTWERTE, sichern=False)
        _tage(db, 2037, 9, [7, 8])
        monat, jahr = self._live_gleich_gebucht(db, "ho", datetime(2037, 9, 15, 8, 0), datetime(2037, 9, 15, 12, 0))
        self.assertEqual(jahr["quote_text"], "87,80 %")
        self.assertIn("120:00", json.dumps(jahr["zeilen_ho"]))
        self.assertIn("16:40", json.dumps(jahr["zeilen_dst"]))
        self.assertIn("20:00", json.dumps(monat["zeilen_ho"]))

    def test_leerer_monat_ohne_quote(self):
        """So 01.03.2037, nichts erfasst: Quote ohne Wert (None, „–“), nicht rot."""
        monat, _ = _karten(_db(self), datetime(2037, 3, 1, 9, 0))
        self.assertEqual((monat["quote"], monat["quote_text"], monat["rot"]), (None, "–", False))


class GegenKarteJetzt(_Vergleich):
    """Zum echten Jetzt ohne Uhr (gleicher Stichtag wie die Quellen): Karten samt HO-Rest des Monats und Jahres-Luft gleich den Quellen."""

    def test_heute_samt_rest_gleich_den_quellen(self):
        db = _db(self)
        jetzt = datetime.now().replace(second=0, microsecond=0)
        _tage(db, jetzt.year, jetzt.month, [1], ho=300, dst=180)
        monat, jahr = _karten(db, jetzt)
        soll_monat, soll_jahr = _quellen(db, jetzt.year, jetzt.month)
        self._wie_quelle(monat, soll_monat, rest=True)
        self._wie_quelle(jahr, soll_jahr, rest=True)


class GegenKarteRoute(unittest.TestCase):
    """GET /api/quote/ampel mit Karte: nur lesen, Schreibmethoden abgewiesen, Fehler ohne Echo und ohne Interna. Zahlen mit Uhr nicht (Minutengrenze)."""

    def setUp(self):
        """Server als Plattform mit leerer Datenbank."""
        vorlage.server_als_plattform_starten(self)
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)

    def tearDown(self):
        """Server stoppen, Umgebung zurück."""
        self.httpd.shutdown()
        self.httpd.server_close()
        self.umgebung.stop()

    def _anfrage(self, pfad, methode="GET", kopf=None, koerper=None):
        """Rohe Anfrage: (Status, Körper als Text)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request(methode, pfad, body=koerper, headers=kopf or {})
            r = c.getresponse()
            return r.status, r.read().decode("utf-8")
        finally:
            c.close()

    def test_karte_nur_im_laufenden_zeitraum(self):
        """Laufender Monat: Karte oben und im Jahr mit allen Feldern; künftiger Zeitraum: keine Karte (ändert sich mit der Uhr nicht)."""
        s, t = self._anfrage("/api/quote/ampel")
        a = json.loads(t)
        self.assertEqual(s, 200)
        self.assertTrue(set(FELDER) <= set(_vertrag(a[KARTE])) and set(FELDER) <= set(_vertrag(a["jahr"][KARTE])))
        s, t = self._anfrage("/api/quote/ampel/2199/5")
        a = json.loads(t)
        self.assertEqual(s, 200)
        self.assertNotIn(KARTE, a)
        self.assertNotIn(KARTE, a["jahr"])

    def test_modus_kein_ohne_karte(self):
        konfig.setzen({"ho_modus": "kein"})
        s, t = self._anfrage("/api/quote/ampel/2199/5")
        self.assertEqual((s, json.loads(t)), (200, {"stufe": ""}))

    def test_schreibmethoden_abgewiesen_auch_mit_json_und_eigener_seite(self):
        """POST, PUT, DELETE mit JSON-Kopf und eigener Herkunft: abgewiesen, ohne Interna; die Route bleibt nur lesend."""
        kopf = {"Content-Type": "application/json", "Sec-Fetch-Site": "same-origin", "Origin": f"http://127.0.0.1:{self.port}"}
        for m in ("POST", "PUT", "DELETE"):
            with self.subTest(methode=m):
                s, t = self._anfrage("/api/quote/ampel", m, kopf, json.dumps({"karte": {"quote": 0}}))
                self.assertGreaterEqual(s, 400)
                for wort in ("Traceback", "File \"", ".py", "sqlite", "karte"):
                    self.assertNotIn(wort, t)

    def test_schreiben_von_fremder_seite_abgewiesen(self):
        s, _ = self._anfrage("/api/quote/ampel", "POST", {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site",
                                                          "Origin": "http://fremd.example"}, "{}")
        self.assertGreaterEqual(s, 400)

    def test_falscher_monat_ohne_echo(self):
        s, t = self._anfrage("/api/quote/ampel/2037/13")
        self.assertGreaterEqual(s, 400)
        self.assertNotIn("13", t)


class GegenOberflaecheQuelltext(unittest.TestCase):
    """T2 und T2b als Quelltext-Wächter (dünn: das Verhalten prüfen die Zustände der Design-Prüfung): Karte vom Dienst, keine Quote-Rechnung in JS,
    kein aria-live, Seiten Monat und Jahr mit laufendeMinuten."""

    @staticmethod
    def _lesen(teil: str) -> str:
        """Quelltext einer Datei unter app/web."""
        with open(os.path.join(WEB, teil), encoding="utf-8") as f:
            return f.read()

    def test_takt_liest_die_karte_vom_dienst(self):
        self.assertIn(".karte", self._lesen("bausteine/quote_ampel.js"))

    def test_kein_aria_live_im_takt(self):
        self.assertNotRegex(self._lesen("bausteine/quote_ampel.js"), r"aria-live\s*=|ariaLive|\"aria-live\"")

    def test_keine_quote_rechnung_in_js(self):
        """Keine Division von HO durch Ist in den Bausteinen der Quote-Karte (Zählregel nur im Dienst)."""
        for teil in ("bausteine/quote_ampel.js", "seiten/start.js", "seiten/monat.js", "seiten/jahr.js"):
            with self.subTest(datei=teil):
                self.assertIsNone(re.search(r"ho_min\s*/|\.ho\s*/\s*\w*ist", self._lesen(teil)))

    def test_monat_und_jahr_gehen_mit_der_uhr(self):
        for teil in ("seiten/monat.js", "seiten/jahr.js"):
            with self.subTest(datei=teil):
                self.assertIn("laufendeMinuten", self._lesen(teil))


if __name__ == "__main__":
    unittest.main()
