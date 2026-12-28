# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Freizeitkonto mit laufender Stempeluhr an freien Tagen (Auftrag 14.12.2026, T3).

Dienst: GET /api/stempel liefert die Stücke „freizeit_live“: um wie viel „Gehen“ in Minute i nach dem Beginn das Freizeitkonto ändert
(woche.freizeit_zuwachs). An Wochenenden und Feiertagen ist das der Zuwachs des Tagesist (Pflichtpause und Kappzeit über die Tagesrechnung),
an Arbeitstagen und vor „ab“ 0. Gegenprobe je Fall: Konto vorher plus Stück-Wert ist genau das Freizeitkonto nach „Gehen“.
Oberfläche: laufendeFreizeit() zählt die Stücke nur bei einer Uhr seit heute mit (in Node mit den echten Funktionen)."""
import json
import os
import shutil
import sys
import unittest
from datetime import date, datetime

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
sys.path.insert(0, os.path.join(HIER, "..", "app"))
from webtext import block, lesen  # noqa: E402
from tests.testhilfen import WANDUHR_OHNE_VERSATZ, node_json  # noqa: E402
from daten import stempel  # noqa: E402
from kern import woche  # noqa: E402
from kern.regeln import Abschnitt  # noqa: E402
from tests.vorlage import standard_db  # noqa: E402
from test_gleitzeit_kachel_live import stueck_wert  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
SAMSTAG = date(2026, 12, 5)
SONNTAG = date(2026, 12, 6)
MITTWOCH = date(2026, 12, 2)                               # Arbeitstag mit Soll, nach regeln.KAPPZEIT_AB
NEUJAHR = date(2027, 1, 1)                                 # Feiertag am Jahreswechsel
SCHALTTAG = date(2032, 2, 29)                              # Sonntag
ACHT_STUNDEN = 480


def startwerte_ab(db, ab: str):
    """Startwerte mit „Erfassung gültig ab“ ab, alle Konten 0."""
    db.startwerte_setzen({"ab": ab, "ho_min": 0, "dst_min": 0, "urlaub": 0, "gleittage": 0, "krank": 0, "kind_krank": 0,
                          "gleitzeit_min": 0, "freizeit_min": 0}, sichern=False)


class FreizeitLive(unittest.TestCase):
    """freizeit_live von GET /api/stempel: Freizeitkonto vorher plus Stück-Wert = Freizeitkonto nach „Gehen“ zur selben Minute."""

    def setUp(self):
        """Frische Prüf-Datenbank mit Standardprofil und einem Eintrag am Montag davor (die Konten beginnen vor den Prüftagen)."""
        self.db = standard_db(self)
        self.db.tag_setzen(date(2026, 11, 30), ACHT_STUNDEN, 0, "", "")

    def pruefen(self, tag: date, beginn: str, ende: str, art: str = "ho") -> int:
        """Uhr seit beginn am tag, „Gehen“ um ende; prüft die Gleichung und gibt die Änderung des Freizeitkontos zurück."""
        b, jetzt = datetime.fromisoformat(f"{tag}T{beginn}"), datetime.fromisoformat(f"{tag}T{ende}")
        stempel.start(self.db, art, b, beginn)
        st, vorher = stempel.status(self.db, jetzt), woche.freizeit_konto(self.db, tag)
        i = int((jetzt - b).total_seconds() // 60)
        stempel.stop(self.db, jetzt)
        nachher = woche.freizeit_konto(self.db, tag)
        self.assertEqual(vorher + stueck_wert(st["freizeit_live"], i), nachher)
        return nachher - vorher

    def test_samstag(self):
        self.assertEqual(self.pruefen(SAMSTAG, "10:00", "11:00"), 60)

    def test_buero_am_sonntag(self):
        self.assertEqual(self.pruefen(SONNTAG, "09:00", "11:30", "dst"), 150)

    def test_feiertag_am_jahreswechsel(self):
        self.assertEqual(self.pruefen(NEUJAHR, "08:00", "10:00"), 120)

    def test_schalttag_sonntag(self):
        self.db.tag_setzen(date(2032, 2, 27), ACHT_STUNDEN, 0, "", "")
        self.assertEqual(self.pruefen(SCHALTTAG, "08:00", "10:00"), 120)

    def test_arbeitstag_aendert_nichts(self):
        self.assertEqual(self.pruefen(MITTWOCH, "08:00", "10:30"), 0)

    def test_null_minuten(self):
        self.assertEqual(self.pruefen(SAMSTAG, "10:00", "10:00"), 0)

    def test_pflichtpause(self):
        self.assertLess(self.pruefen(SAMSTAG, "07:00", "16:15"), 9 * 60 + 15)   # Pflichtpause geht ab wie beim Gehen

    def test_kappzeit_nach_regelarbeitszeit(self):
        self.assertEqual(self.pruefen(SAMSTAG, "19:00", "21:30"), 60)

    def test_mitternacht_ende_23_59(self):
        self.pruefen(SAMSTAG, "18:00", "23:59")

    def test_zweiter_eintrag_am_samstag(self):
        self.db.tag_setzen(SAMSTAG, 60, 0, "", "")
        self.assertEqual(self.pruefen(SAMSTAG, "14:00", "15:00"), 60)

    def test_vor_ab_zaehlt_nicht(self):
        """Startwerte ab Montag: Der Samstag davor zählt in kein Konto (bericht.woche, vor_beginn)."""
        startwerte_ab(self.db, "2026-12-07")
        self.assertEqual(self.pruefen(SAMSTAG, "10:00", "11:00"), 0)

    def test_erster_eintrag_ueberhaupt(self):
        """Ohne Startwerte und Einträge beginnt das Konto mit „Gehen“ am Samstag."""
        self.db = standard_db(self)
        self.assertEqual(self.pruefen(SAMSTAG, "10:00", "11:00"), 60)

    def test_teilzeit_freier_werktag(self):
        """Teilzeit Mo bis Do: Der Freitag ist kein Soll-Tag, aber auch kein freier Tag im Sinne des Freizeitkontos (woche.freizeit_tag)."""
        self.db.abschnitt_speichern(Abschnitt(date(2026, 11, 1), date(2026, 12, 31), 20.0, "teilzeit", "Mo,Di,Mi,Do"))
        self.assertEqual(self.pruefen(date(2026, 12, 4), "08:00", "10:00"), 0)

    def test_eigener_freier_tag(self):
        """Eigener freier Tag an einem Mittwoch (wie im Design-Zustand start/freizeit-laeuft): „Gehen“ bucht ins Freizeitkonto."""
        self.db.jahr_setzen(2026, 30, [MITTWOCH])
        self.assertEqual(self.pruefen(MITTWOCH, "08:00", "10:30"), 150)

    def test_elternzeit_samstag(self):
        self.db.abschnitt_speichern(Abschnitt(date(2026, 12, 1), date(2026, 12, 31), 0.0, "elternzeit", ""))
        self.assertEqual(self.pruefen(SAMSTAG, "08:00", "10:00"), 120)

    def test_kein_zweites_lesen(self):
        """GET /api/stempel mit laufender Uhr: konto_zuwachs und freizeit_zuwachs bekommen Tag, eigene freie Tage und Abschnitte von stempel._live
        und lesen sie nicht noch einmal (sonst je Anfrage ein Jahr mehr gelesen)."""
        stempel.start(self.db, "ho", datetime.fromisoformat(f"{SAMSTAG}T08:00"), "08:00")
        stempel.status(self.db, datetime.fromisoformat(f"{SAMSTAG}T09:00"))      # Merker warm
        gelesen, innen = [], {}
        for name in ("tage", "eigene_frei_tage", "abschnitte"):
            echt = getattr(self.db, name)
            setattr(self.db, name, lambda *a, n=name, e=echt: gelesen.append(n) or e(*a))
        for name in ("konto_zuwachs", "freizeit_zuwachs"):
            echt = getattr(woche, name)

            def zaehlen(*a, n=name, e=echt, **k):
                """Ruft e und merkt die Lesezugriffe darin."""
                vorher = len(gelesen)
                r = e(*a, **k)
                innen[n] = gelesen[vorher:]
                return r
            self.addCleanup(setattr, woche, name, echt)
            setattr(woche, name, zaehlen)
        stempel.status(self.db, datetime.fromisoformat(f"{SAMSTAG}T09:30"))
        self.assertEqual(innen, {"konto_zuwachs": [], "freizeit_zuwachs": []})


def freizeit_js(st: dict, jetzt: datetime) -> int:
    """laufendeFreizeit() in Node mit fester Uhr jetzt; st: Stand von GET /stempel."""
    uhr, navi, darst = lesen("stempeluhr.js"), lesen("bausteine/zeitnavi.js"), lesen("darstellung.js")
    prog = "\n".join([
        f"const FEST = new Date({jetzt.year}, {jetzt.month - 1}, {jetzt.day}, {jetzt.hour}, {jetzt.minute}).getTime(), D = Date;",
        "Date = class extends D { constructor(...a) { a.length ? super(...a) : super(FEST); } static now() { return FEST; } }; const heute = new Date();",
        f"let stempelDaten = {json.dumps(st)}; stempelDaten.t0 = Date.now();",
        *[z for z in darst.splitlines() if z.startswith(("const pad ", "const iso "))],
        block(navi, "function zeitHeuteIso("), block(navi, "function datumZuIso("),
        WANDUHR_OHNE_VERSATZ, block(uhr, "function stempelFrueher("), *[z for z in uhr.splitlines() if z.startswith(("const stempelHeute ", "function stempelSekunden(", "const stempelMinuten ",
                                                                                              "const laufendeFreizeit "))],
        block(uhr, "function stueckWert("),
        "console.log(JSON.stringify(laufendeFreizeit()));"])
    return node_json(prog)


ANZEIGE_JS = r"""
const e = {dataset: {}, schreiben: 0, className: "", _t: "", get textContent() { return this._t; }, set textContent(v) { this._t = v; this.schreiben++; }};
const $ = () => e, html = freizeitStand(MIN, "Dienst");
e.dataset = {min: String(MIN), gezeigt: /data-gezeigt="(-?\d+)"/.exec(html)[1]};
const schritte = []; freizeitLaufend(); schritte.push(e.schreiben); freizeitLaufend(); schritte.push(e.schreiben);
stempelDaten.t0 -= 60000; freizeitLaufend(); schritte.push(e.schreiben); freizeitLaufend(); schritte.push(e.schreiben);
console.log(JSON.stringify({text: /">([^<]*)<\/span>/.exec(html)[1], schritte, danach: e._t, klasse: e.className}));
"""


def anzeige_js(st: dict, jetzt: datetime, min_: int, zeitformat: str) -> dict:
    """freizeitStand(min_) und drei Takte freizeitLaufend (zweimal in derselben Minute, dann eine Minute später) in Node mit fester Uhr jetzt;
    Rückgabe {text, schritte (Zahl der Schreibvorgänge nach jedem Takt), danach, klasse}."""
    uhr, navi, darst, grund = lesen("stempeluhr.js"), lesen("bausteine/zeitnavi.js"), lesen("darstellung.js"), lesen("grundlage.js")
    prog = "\n".join([
        f"const FEST = new Date({jetzt.year}, {jetzt.month - 1}, {jetzt.day}, {jetzt.hour}, {jetzt.minute}).getTime(), D = Date;",
        "Date = class extends D { constructor(...a) { a.length ? super(...a) : super(FEST); } static now() { return FEST; } }; const heute = new Date();",
        f"let stempelDaten = {json.dumps(st)}; stempelDaten.t0 = Date.now(); const KONFIG = {{zeitformat: {json.dumps(zeitformat)}}}, MIN = {min_};",
        *[z for z in darst.splitlines() if z.startswith(("const pad ", "const iso ", "const saldoKlasse ", "const hhmm "))],
        *[z for z in grund.splitlines() if z.startswith("const esc ")],
        *[z for z in lesen("bausteine/dauer.js").splitlines() if z.startswith(("const ZEITFORMAT_DEZIMAL", "const MINUTEN_JE_STUNDE", "const HUNDERTSTEL"))],
        block(lesen("bausteine/dauer.js"), "function zeitText("),
        *[z for z in lesen("bausteine/gleitzeit_verlauf.js").splitlines() if z.startswith("const gzSaldo ")],
        block(navi, "function zeitHeuteIso("), block(navi, "function datumZuIso("),
        WANDUHR_OHNE_VERSATZ, block(uhr, "function stempelFrueher("), *[z for z in uhr.splitlines() if z.startswith(("const stempelHeute ", "function stempelSekunden(", "const stempelMinuten ",
                                                                                              "const laufendeFreizeit "))],
        block(uhr, "function stueckWert("), block(uhr, "function freizeitStand("), block(uhr, "function saldoLaufend("), block(uhr, "function freizeitLaufend("), ANZEIGE_JS])
    return node_json(prog)


@MIT_NODE
class FreizeitAnzeige(unittest.TestCase):
    """Stand der Kachel bzw. der Karte Sondertage: Text wie der Dienst nach „Gehen“ (woche.fmt_saldo), geschrieben nur bei neuem Stand."""

    def pruefen(self, start_min: int, zeitformat: str) -> dict:
        """Samstag, Uhr seit 10:00, Blick um 11:00 mit Freizeitkonto-Startsaldo start_min; prüft den Text gegen den Dienst nach „Gehen“."""
        db = standard_db(self)
        db.tag_setzen(date(2026, 11, 30), ACHT_STUNDEN, 0, "", "")
        woche.freizeit_stand_setzen(db, start_min, date(2026, 11, 30))
        stempel.start(db, "ho", datetime(2026, 12, 5, 10, 0), "10:00")
        jetzt = datetime(2026, 12, 5, 11, 0)
        vorher = woche.freizeit_konto(db, SAMSTAG)
        r = anzeige_js(stempel.status(db, jetzt), jetzt, vorher, zeitformat)
        stempel.stop(db, jetzt)
        nachher = woche.freizeit_konto(db, SAMSTAG)
        self.assertEqual(r["text"], woche.fmt_saldo(nachher, zeitformat))
        self.assertEqual(r["danach"], woche.fmt_saldo(nachher + 1, zeitformat))
        self.assertEqual(r["schritte"], [0, 0, 1, 1])                     # gleiche Minute: nichts; nächste Minute: genau einmal
        return r

    def test_plus_hhmm(self):
        self.assertEqual(self.pruefen(30, "hhmm")["klasse"], "saldo plus")

    def test_minus_dezimal(self):
        self.assertEqual(self.pruefen(-300, "dezimal")["klasse"], "saldo minus")

    def test_minus_auf_null(self):
        """Startsaldo −01:01 plus eine Stunde: −00:01, eine Minute später +00:00 (neutral)."""
        self.assertEqual(self.pruefen(-61, "hhmm")["klasse"], "saldo ")


@MIT_NODE
class FreizeitKachelNachGehen(unittest.TestCase):
    """Oberfläche: Freizeitkonto plus laufendeFreizeit() ist nach „Gehen“ genau der Stand des Dienstes."""

    def pruefen(self, tag: date, beginn: str, ende: str) -> int:
        """Uhr seit beginn, Blick der Kachel um ende, dann „Gehen“ um ende; Rückgabe laufendeFreizeit()."""
        db = standard_db(self)
        db.tag_setzen(date(2026, 11, 30), ACHT_STUNDEN, 0, "", "")
        stempel.start(db, "ho", datetime.fromisoformat(f"{tag}T{beginn}"), beginn)
        jetzt = datetime.fromisoformat(f"{tag}T{ende}")
        vorher, m = woche.freizeit_konto(db, tag), freizeit_js(stempel.status(db, jetzt), jetzt)
        stempel.stop(db, jetzt)
        self.assertEqual(vorher + m, woche.freizeit_konto(db, tag))
        return m

    def test_samstag(self):
        self.assertEqual(self.pruefen(SAMSTAG, "10:00", "11:00"), 60)

    def test_feiertag(self):
        self.assertEqual(self.pruefen(NEUJAHR, "08:00", "10:00"), 120)

    def test_arbeitstag(self):
        self.assertEqual(self.pruefen(MITTWOCH, "08:00", "10:30"), 0)

    def test_null_minuten(self):
        self.assertEqual(self.pruefen(SAMSTAG, "10:00", "10:00"), 0)

    def test_uhr_seit_gestern_zaehlt_nicht(self):
        """Uhr seit Samstag 22:00, jetzt Sonntag 00:30: Die Zeit gehört zum Samstag, die Kachel von heute zählt nichts (wie „Heute“)."""
        db = standard_db(self)
        stempel.start(db, "ho", datetime(2026, 12, 5, 22, 0), "22:00")
        jetzt = datetime(2026, 12, 6, 0, 30)
        self.assertEqual(freizeit_js(stempel.status(db, jetzt), jetzt), 0)

    def test_ohne_freizeit_live_zaehlt_nichts(self):
        """Antwort ohne „freizeit_live“ (älterer Dienst): das Konto läuft nicht mit, statt jede Minute als +1 zu zählen."""
        db = standard_db(self)
        stempel.start(db, "ho", datetime.fromisoformat(f"{SAMSTAG}T08:00"), "08:00")
        jetzt = datetime.fromisoformat(f"{SAMSTAG}T10:30")
        st = stempel.status(db, jetzt)
        st.pop("freizeit_live", None)
        self.assertEqual(freizeit_js(st, jetzt), 0)


# Die README der Weitergabe-Kopie ist eine andere; WEITERGABE.md liegt nur im Quellprojekt.
NUR_QUELLPROJEKT = unittest.skipUnless(os.path.isfile(os.path.join(HIER, "..", "WEITERGABE.md")), "nur im Quellprojekt")


class FreizeitLiveTexte(unittest.TestCase):
    """Hilfe und README nennen beide Stellen, an denen das Freizeitkonto mitläuft, mit dem Namen „Live-Stand“ wie der Rest der Hilfe (Umbenennung 14.12.2026)."""

    def test_hilfe_nennt_live_stand_und_sondertage(self):
        """Der Satz zur laufenden Uhr sagt „auf dem Live-Stand und unter {weg_sondertage}“, nicht „Startseite“ oder „Übersicht“."""
        satz = next(z for z in lesen("seiten/hilfe.js").splitlines() if z.startswith("  freizeitkonto: {titel:"))
        self.assertIn("zählt das Freizeitkonto auf dem Live-Stand und unter {weg_sondertage} mit", satz)
        self.assertNotIn("Startseite", satz)

    def test_hilfe_satz_nur_mit_stempeluhr(self):
        """Der Satz zur laufenden Uhr steht in [[stempel]]…[[/]], sonst ist er bei abgeschalteter Stempeluhr falsch."""
        satz = next(z for z in lesen("seiten/hilfe.js").splitlines() if z.startswith("  freizeitkonto: {titel:"))
        self.assertIn("[[stempel]]<li>Läuft die Stempeluhr an so einem freien Tag", satz)
        self.assertIn("Die Gleitzeit bleibt stehen.</li>[[/]]", satz)

    @NUR_QUELLPROJEKT
    def test_readme_nennt_verfuegbar_heute(self):
        """Die README nennt neben der Kachel auch „Verfügbar (heute)“ auf der Seite Sondertage."""
        with open(os.path.join(HIER, "..", "README.md"), encoding="utf-8") as f:
            zeile = next(z for z in f if "Freizeitkonto live an freien Tagen" in z)
        self.assertIn("„Verfügbar (heute)“ auf der Seite Sondertage", zeile)

    @NUR_QUELLPROJEKT
    def test_readme_vor_ab_zaehlt_nicht(self):
        """Die README zählt „vor ab“ nicht zu den Fällen mit Gutschrift (woche.freizeit_zuwachs liefert dort 0)."""
        with open(os.path.join(HIER, "..", "README.md"), encoding="utf-8") as f:
            zeile = next(z for z in f if "Freizeitkonto live an freien Tagen" in z)
        self.assertIn("(Wochenende, Feiertag, eigener freier Tag;", zeile)
        self.assertIn("an Arbeitstagen und vor „ab“ der Startwerte 0.", zeile)


if __name__ == "__main__":
    unittest.main()
