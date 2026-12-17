# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Quote-Karte live (Auftrag 14.12.2026, T1, Entscheidung E2): bericht.quote_ampel liefert je Zeitraum ein Feld „karte“ mit allem, was die
Quote-Karte zeigt, mit der heute gestarteten Uhr so gerechnet, wie „Gehen“ jetzt buchen würde. Ohne Uhr gleich den Werten von /api/monat,
/api/horest und /api/jahr. Modus „ohne Grenze“: Karte ohne Ampel-Stufe; „kein“ und „nur“ (ein Ort, keine Quote): nichts Neues."""
import unittest
from datetime import date, datetime, timedelta

from daten import konfig
from daten import stempel
from kern import bericht
from tests.vorlage import standard_db as _db  # noqa: E402

TAG = 480
MAERZ_2037_VOR_16 = list(range(2, 7)) + list(range(9, 14))        # Mo 02.–Fr 13.03.2037: 10 Arbeitstage


def _tage(db, jahr, monat, tage, ho=TAG, dst=0):
    """Trägt an den Tagen „tage“ des Monats je ho und dst Minuten ein."""
    for t in tage:
        db.tag_setzen(date(jahr, monat, t), ho, dst, "", "")


def _karten(a):
    """Die beiden Karten einer Antwort von quote_ampel: (Monat, Jahr)."""
    return a["karte"], a["jahr"]["karte"]


class KarteOhneUhrGleichRouten(unittest.TestCase):
    """Bei gestoppter Uhr sind die Zahlen der Karte genau die der Routen (heute echt, weil monat, horest und jahr mit date.today() rechnen)."""

    def _pruefen(self, db):
        """Vergleicht beide Karten mit bericht.monat, bericht.horest und bericht.jahr für heute."""
        heute = date.today()
        mo, ja = _karten(bericht.quote_ampel(db, datetime.now().replace(microsecond=0)))
        m = bericht.monat(db, heute.year, heute.month)
        h = bericht.horest(db, heute.year, heute.month)
        j = bericht.jahr(db, heute.year)
        self.assertEqual((mo["summe"], mo["text"], mo["rot"]), (m["summe"], m["text"], m["rot"]))
        self.assertEqual((mo["monat_block"], mo["monat_prognose"]), (h["monat_block"], m["monat_prognose"]))
        self.assertEqual((ja["gesamt"], ja["text"], ja["rot"], ja["jahr_prognose"]), (j["gesamt"], j["text"], j["rot"], j["jahr_prognose"]))

    def test_mit_grenze(self):
        """Mit Einträgen heute und am Monatsanfang, Modus „mit Grenze“."""
        db = _db(self)
        heute = date.today()
        db.tag_setzen(heute.replace(day=1), 300, 180, "", "")
        db.tag_setzen(heute, 240, 0, "", "")
        self._pruefen(db)

    def test_ohne_grenze(self):
        """Modus „ohne Grenze“ (zwei Orte): dieselben Zahlen, keine Ampel-Stufe."""
        db = _db(self)
        konfig.setzen({"ho_modus": "ohne"})
        self.addCleanup(konfig.zuruecksetzen)
        db.tag_setzen(date.today(), 120, 60, "", "")
        a = bericht.quote_ampel(db, datetime.now().replace(microsecond=0))
        self.assertEqual((a["stufe"], a["jahr"]["stufe"]), ("", ""))
        self._pruefen(db)

    def test_mit_startwerten(self):
        """Startwerte ab dem 1. des laufenden Monats: die Karte des Jahres bringt sie in „gesamt“ mit (Zeile „Startwerte bis …“ der Seite Jahr)."""
        db = _db(self)
        ab = date.today().replace(day=1)
        db.startwerte_setzen({"ab": ab.isoformat(), "ho_min": 6000, "dst_min": 1000, "urlaub": 2, "gleittage": 0, "krank": 1, "kind_krank": 0,
                              "gleitzeit_min": 0, "freizeit_min": 0}, sichern=False)
        db.tag_setzen(date.today(), 240, 0, "", "")
        _, ja = _karten(bericht.quote_ampel(db, datetime.now().replace(microsecond=0)))
        self.assertEqual(ja["gesamt"]["start"]["ab"], ab.isoformat())
        self._pruefen(db)


class EinOrtNichtsNeues(unittest.TestCase):
    """Modi „kein“ und „nur“: keine Quote, also keine Karte (Antwort wie bisher)."""

    def test_kein_und_nur(self):
        """Beide Modi antworten nur mit {"stufe": ""}."""
        db = _db(self)
        self.addCleanup(konfig.zuruecksetzen)
        for modus in ("kein", "nur"):
            konfig.setzen({"ho_modus": modus})
            self.assertEqual(bericht.quote_ampel(db, datetime(2037, 3, 16, 9, 0)), {"stufe": ""})


class KarteMitLaufenderUhr(unittest.TestCase):
    """Live = gebucht: die Karte bei laufender Uhr ist die Karte nach „Gehen“ zur selben Zeit (Pflichtpause, Kappzeit, Tag mit HO und Büro)."""

    def _live_gleich_gebucht(self, db, art, beginn, jetzt):
        """Startet die Uhr, liest die Karten, bucht mit „Gehen“ zur selben Zeit und vergleicht. Gibt (live Monat, live Jahr) zurück."""
        stempel.start(db, art, beginn)
        live = _karten(bericht.quote_ampel(db, jetzt))
        stempel.stop(db, jetzt)
        self.assertEqual(live, _karten(bericht.quote_ampel(db, jetzt)))
        return live

    def test_uhr_ho(self):
        """HO 08:00–12:00 = 240 (unter 6 h, keine Pflichtpause): HO 4800 + 240 = 5040, Ist 5040."""
        db = _db(self)
        _tage(db, 2037, 3, MAERZ_2037_VOR_16)
        mo, ja = self._live_gleich_gebucht(db, "ho", datetime(2037, 3, 16, 8, 0), datetime(2037, 3, 16, 12, 0))
        self.assertEqual((mo["summe"]["ho_min"], mo["summe"]["ist_min"], ja["gesamt"]["ho_min"]), (5040, 5040, 5040))

    def test_uhr_buero(self):
        """Büro 08:00–12:00 = 240: HO 4800, Büro 240, Quote 4800 / 5040 = 95,24 %, rot; Büro-Tage 1."""
        db = _db(self)
        _tage(db, 2037, 3, MAERZ_2037_VOR_16)
        mo, _ = self._live_gleich_gebucht(db, "dst", datetime(2037, 3, 16, 8, 0), datetime(2037, 3, 16, 12, 0))
        self.assertEqual((mo["summe"]["dst_min"], mo["text"]["quote"], mo["rot"], mo["summe"]["dst_tage"]), (240, "95,24 %", True, 1))

    def test_ho_und_buero_am_selben_tag_zaehlt_als_buero_tag(self):
        """Heute schon 120 Büro, dazu Uhr HO 10:00–12:00 = 120: der Tag zählt als Büro-Tag, nicht als HO-Tag."""
        db = _db(self)
        db.tag_setzen(date(2037, 3, 16), 0, 120, "", "")
        mo, _ = self._live_gleich_gebucht(db, "ho", datetime(2037, 3, 16, 10, 0), datetime(2037, 3, 16, 12, 0))
        self.assertEqual((mo["summe"]["ho_min"], mo["summe"]["dst_min"], mo["summe"]["dst_tage"], mo["summe"]["ho_tage"]), (120, 120, 1, 0))

    def test_pflichtpause(self):
        """HO 07:00–14:00 = 420 − Pflichtpause 30 = 390."""
        db = _db(self)
        mo, _ = self._live_gleich_gebucht(db, "ho", datetime(2037, 3, 16, 7, 0), datetime(2037, 3, 16, 14, 0))
        self.assertEqual(mo["summe"]["ho_min"], 390)

    def test_kappzeit(self):
        """HO 05:00–09:00: 05:00–06:00 liegt außerhalb der Regelarbeitszeit (Kappzeit), es zählen 180."""
        db = _db(self)
        mo, _ = self._live_gleich_gebucht(db, "ho", datetime(2037, 3, 16, 5, 0), datetime(2037, 3, 16, 9, 0))
        self.assertEqual(mo["summe"]["ho_min"], 180)

    def test_null_minuten(self):
        """Uhr eben gestartet: 0 Minuten, die Karte ist die ohne Uhr."""
        db = _db(self)
        _tage(db, 2037, 3, MAERZ_2037_VOR_16)
        jetzt = datetime(2037, 3, 16, 9, 0)
        ohne = _karten(bericht.quote_ampel(db, jetzt))
        stempel.start(db, "ho", jetzt)
        self.assertEqual(_karten(bericht.quote_ampel(db, jetzt)), ohne)

    def test_monatswechsel(self):
        """Mi 01.04.2037: die Uhr zählt im April, der März bleibt, wie er war."""
        db = _db(self)
        _tage(db, 2037, 3, MAERZ_2037_VOR_16)
        mo, ja = self._live_gleich_gebucht(db, "dst", datetime(2037, 4, 1, 8, 0), datetime(2037, 4, 1, 10, 0))
        self.assertEqual((mo["summe"]["dst_min"], mo["summe"]["ho_min"], ja["gesamt"]["ho_min"], ja["gesamt"]["dst_min"]), (120, 0, 4800, 120))

    def test_jahreswechsel(self):
        """Mo 04.01.2038: Dezember 2037 zählt weder im Monat noch im Jahr."""
        db = _db(self)
        _tage(db, 2037, 12, [28, 29, 30, 31])
        mo, ja = self._live_gleich_gebucht(db, "ho", datetime(2038, 1, 4, 8, 0), datetime(2038, 1, 4, 10, 0))
        self.assertEqual((mo["summe"]["ho_min"], ja["gesamt"]["ho_min"]), (120, 120))

    def test_uhr_seit_gestern_zaehlt_nicht(self):
        """Uhr läuft seit Fr 13.03.2037 20:00: Montag zählt sie nicht, die Karte ist die ohne Uhr."""
        db = _db(self)
        _tage(db, 2037, 3, MAERZ_2037_VOR_16)
        jetzt = datetime(2037, 3, 16, 9, 0)
        ohne = _karten(bericht.quote_ampel(db, jetzt))
        stempel.start(db, "dst", jetzt - timedelta(days=2, hours=13))
        self.assertEqual(_karten(bericht.quote_ampel(db, jetzt)), ohne)


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(__import__("shutil").which("node"), "node fehlt")
class LiveSummeInDerOberflaeche(unittest.TestCase):
    """quoteLiveSumme (bausteine/quote_ampel.js, T2b): Quote, HO und Büro aus der Karte des Dienstes, Ist aus dem Gebuchten plus der laufenden Uhr,
    nie doppelt (das Ist der Karte enthält die Uhr schon)."""

    BASIS = {"summe": {"ist_soll_min": 600, "quote": 0.4, "ho_min": 240}, "text": {"ist": "10:00", "quote": "40,00 %", "ho": "04:00"}, "rot": False, "name": "März"}
    KARTE = {"summe": {"ist_soll_min": 630, "quote": 0.5, "ho_min": 270}, "text": {"ist": "10:30", "quote": "50,00 %", "ho": "04:30"}, "rot": True}

    def _summe(self, karte, plus, feld="summe"):
        """Ergebnis von quoteLiveSumme in Node."""
        from tests.test_ui_abwesenheit import node
        import json
        basis = self.BASIS if feld == "summe" else {"gesamt": self.BASIS["summe"], "text": self.BASIS["text"], "rot": False}
        return node("seiten/jahr.js", f"quoteLiveSumme({json.dumps(basis)}, {json.dumps(karte)}, {plus}, {json.dumps(feld)})")

    def test_ist_einmal_gezaehlt(self):
        """Karte mit 30 Minuten der Uhr bis zur Abfrage, jetzt 45 Minuten: Ist 600 + 45, nicht 630 + 45; Quote, HO und rot aus der Karte."""
        r = self._summe(self.KARTE, 45)
        self.assertEqual((r["summe"]["ist_soll_min"], r["text"]["ist"], r["summe"]["quote"], r["text"]["ho"], r["rot"], r["name"]),
                         (645, "10:45", 0.5, "04:30", True, "März"))

    def test_ohne_karte_und_uhr_unveraendert(self):
        """Ohne Karte und ohne laufende Minuten genau die Werte der Seite."""
        self.assertEqual(self._summe(None, 0), self.BASIS)

    def test_jahr_mit_feld_gesamt(self):
        """Jahr: dasselbe mit dem Feld „gesamt“ wie /api/jahr."""
        r = self._summe({**self.KARTE, "gesamt": self.KARTE["summe"]}, 0, "gesamt")
        self.assertEqual((r["gesamt"]["ist_soll_min"], r["text"]["ist"], r["gesamt"]["quote"]), (600, "10:00", 0.5))


# Attrappe des DOM für liveSchreiben: Elemente mit Namen; BAU liefert zu jedem HTML die neuen Kinder (kein Parser nötig). Merkmal f: fokussierbar.
FAKE_DOM = r"""
const fokus = [];
class El {
  constructor(name, {d, f} = {}, kinder = []) { Object.assign(this, {name, dataset: d ? {d} : {}, f: !!f, kinder: []}); this.setzen(kinder); }
  setzen(k) { this.kinder = k; k.forEach(x => x.parentElement = this); }
  get children() { return this.kinder; }
  alle() { return this.kinder.flatMap(k => [k, ...k.alle()]); }
  querySelectorAll(s) { return this.alle().filter(e => s === "*" || (s === "[data-d]" ? "d" in e.dataset : e.f)); }
  contains(x) { for (; x; x = x.parentElement) if (x === this) return true; return false; }
  closest(s) { for (let x = this; x; x = x.parentElement) if ("d" in x.dataset) return x; return null; }
  set innerHTML(h) { this.setzen(BAU[h]()); }
  set outerHTML(h) { const p = this.parentElement, neu = BAU[h](); neu.forEach(x => x.parentElement = p); p.kinder.splice(p.kinder.indexOf(this), 1, ...neu); }
  focus(o) { fokus.push([this.name, !!(o && o.preventScroll)]); }
}
const beschriften = () => {};
const document = {activeElement: null};
"""


@unittest.skipUnless(__import__("shutil").which("node"), "node fehlt")
class FokusImLiveTakt(unittest.TestCase):
    """liveSchreiben findet den Fokus nach dem Schreiben über ein festes Merkmal wieder (Nacharbeit 14.12.2026): data-d der Tageszelle,
    sonst die Stelle unter den fokussierbaren Elementen im geschriebenen Teil; ändert sich davor die Zahl der übrigen Elemente, springt er nicht."""

    def lauf(self, aufbau: str, aufruf: str) -> list:
        """Baut mit aufbau die Seite, führt aufruf aus; Rückgabe: [Name, preventScroll] je focus()."""
        import json as _json
        import subprocess
        from tests.webtext import block, lesen
        js = lesen("bausteine/quote_ampel.js")
        prog = "\n".join([FAKE_DOM, js[js.index("const LIVE_FOKUS"):].split("\n")[0], block(js, "function liveSchreiben("), aufbau, aufruf,
                          "console.log(JSON.stringify(fokus));"])
        lauf = subprocess.run(["node", "-e", prog], capture_output=True, text=True, encoding="utf-8")
        if lauf.returncode:
            raise AssertionError(lauf.stderr)
        return _json.loads(lauf.stdout)

    def test_zeile_der_tabelle_bleibt_trotz_neuem_span_davor(self):
        """Jahrestabelle: Eine Zeile vor der fokussierten bekommt ein <span class="sr"> (über der Grenze); der Fokus bleibt auf derselben Zeile."""
        aufbau = "\n".join([
            "const BAU = {neu: () => [new El('jan', {f: 1}, [new El('jan-td'), new El('jan-sr')]), new El('feb-neu', {f: 1}, [new El('feb-td')])]};",
            "const feb = new El('feb', {f: 1}, [new El('feb-td')]), tbody = new El('tbody', {}, [new El('jan', {f: 1}, [new El('jan-td')]), feb]);",
            "new El('tabelle', {}, [tbody]); document.activeElement = feb;"])
        self.assertEqual(self.lauf(aufbau, "liveSchreiben(tbody, 'neu', false);"), [["feb-neu", True]])

    def test_zelle_von_heute_ueber_data_d(self):
        """Raster: Die Zelle von heute wird ersetzt und bekommt ein <small>; der Fokus geht auf die neue Zelle mit demselben Datum."""
        aufbau = "\n".join([
            "const BAU = {neu: () => [new El('heute-neu', {d: '2026-12-14', f: 1}, [new El('b'), new El('small')])]};",
            "const heute = new El('heute', {d: '2026-12-14', f: 1}, [new El('b')]);",
            "new El('raster', {}, [new El('gestern', {d: '2026-12-13', f: 1}), heute]); document.activeElement = heute;"])
        self.assertEqual(self.lauf(aufbau, "liveSchreiben(heute, 'neu', true);"), [["heute-neu", True]])

    def test_ohne_fokus_im_teil_kein_fokus(self):
        aufbau = "\n".join([
            "const BAU = {neu: () => [new El('x-neu')]}; const x = new El('x'), anderes = new El('anderes', {f: 1});",
            "new El('rahmen', {}, [x, anderes]); document.activeElement = anderes;"])
        self.assertEqual(self.lauf(aufbau, "liveSchreiben(x, 'neu', true);"), [])


class HilfeQuoteOhneGrenzeLive(unittest.TestCase):
    """Im Modus „ohne Grenze“ läuft die Quote-Karte auch mit der Uhr mit; die Hilfe sagt das im Abschnitt „quote“ (ohne quote_ampel)."""

    def test_ohne_grenze_nennt_den_takt(self):
        from tests.test_hilfe import abschnitt, hilfe
        self.assertIn("Läuft die Stempeluhr seit heute, rechnet die App die Quote jede Minute neu.", abschnitt(hilfe(konfig={"ho_modus": "ohne"})["html"], "quote"))

    def test_ampel_nennt_den_takt_in_kurzen_saetzen(self):
        """Mit Grenze: der Takt im Abschnitt quote_ampel als eigener Satz statt am Ende einer Kette mit Semikolons (Befund Runde 2, 14.12.2026;
        höchstens vier Sätze je Abschnitt, test_hilfe.Gruppen.test_kurz)."""
        from tests.test_hilfe import abschnitt, hilfe
        text = abschnitt(hilfe()["html"], "quote_ampel")
        for satz in ("Läuft die Stempeluhr seit heute, rechnet die App jede Minute neu, nach Kommen oder Gehen sofort.",   # Stilblatt 17.12.2026
                     "Das gilt für Ring, Prozent, Zahlen und Ampel des laufenden Monats und Jahres.",
                     "Auf den Seiten Monat und Jahr gilt es auch für die Summen.",
                     "Dort gilt es auch für die Zeile von heute bzw. des laufenden Monats."):
            self.assertIn(satz, text)

    def test_ohne_stempeluhr_kein_takt(self):
        from tests.test_hilfe import abschnitt, hilfe
        self.assertNotIn("Stempeluhr", abschnitt(hilfe(konfig={"ho_modus": "ohne", "module_aus": ["stempel"]})["html"], "quote"))


class ModiDerQuote(unittest.TestCase):
    """Wächter: Die Modi der Quote in bericht sind Schlüssel von konfig.HO_MODI (Tippfehler fielen sonst nicht auf)."""

    def test_modi_sind_echte_modi(self):
        self.assertLessEqual(set(bericht.MODI_MIT_QUOTE), set(konfig.HO_MODI))
        self.assertIn(bericht.MODUS_GRENZE, bericht.MODI_MIT_QUOTE)


class TaktErstNachDemEinsetzen(unittest.TestCase):
    """Befund Quote live (14.12.2026): Meldet eine Seite ihre Live-Teile (quoteLiveSetzen), bevor zeigen() ihr HTML einsetzt, kann der Sekundentakt
    noch ins alte DOM schreiben. Start, Monat und Jahr melden sie deshalb erst in window.nachher, das zeigen() nach dem Einsetzen aufruft."""

    SEITEN = (("seiten/start.js", "async function seiteStart("), ("seiten/monat.js", "async function seiteMonat("), ("seiten/jahr.js", "async function seiteJahr("))

    @staticmethod
    def _nachher(rumpf: str) -> str:
        """Rumpf der letzten Zuweisung window.nachher = () => { … } in rumpf (Klammern gezählt); leer, wenn es keine gibt."""
        kopf = "window.nachher = () => {"
        ab = rumpf.rfind(kopf)
        if ab < 0:
            return ""
        tiefe = 0
        for i in range(ab + len(kopf) - 1, len(rumpf)):
            tiefe += {"{": 1, "}": -1}.get(rumpf[i], 0)
            if not tiefe:
                return rumpf[ab:i + 1]
        return ""

    def test_quote_live_nur_in_nachher(self):
        from tests.webtext import block, lesen
        for datei, kopf in self.SEITEN:
            with self.subTest(datei):
                rumpf = block(lesen(datei), kopf)
                self.assertEqual(rumpf.count("quoteLiveSetzen("), 1)
                self.assertIn("quoteLiveSetzen(", self._nachher(rumpf))
