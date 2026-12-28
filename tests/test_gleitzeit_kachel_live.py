# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Kachel „Gleitzeit“ der Übersicht mit laufender Stempeluhr (Auftrag 12.12.2026, N1).

Dienst: GET /api/stempel liefert neben „live“ (Zuwachs des Tagesist) die Stücke „konto_live“: um wie viel „Gehen“ in Minute i nach dem Beginn das
Gleitzeit-Konto ändert (woche.konto_zuwachs). Das ist nicht dasselbe wie das Ist: An freien Tagen geht die Zeit ins Freizeitkonto, „Krank im Dienst“
füllt ohnehin auf, die stundenweise Dienstbefreiung ist auf Tagessoll minus Arbeit begrenzt, vor dem Beginn des Kontos zählt nichts, am Stichtag
kappt „Gehen“ mit. Gegenprobe je Fall: Konto vorher plus Stück-Wert ist genau das Konto nach „Gehen“.
Oberfläche: Konto und letzter Punkt des Verlaufs zählen laufendesKonto() mit (in Node mit den echten Funktionen)."""
import json
import os
import shutil
import sys
import unittest
from datetime import date, datetime, timedelta
from unittest import mock

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
sys.path.insert(0, os.path.join(HIER, "..", "app"))
from webtext import block, lesen  # noqa: E402
from tests.testhilfen import WANDUHR_OHNE_VERSATZ, node_json  # noqa: E402
from daten import konfig, stempel  # noqa: E402
from kern import woche  # noqa: E402
from kern.regeln import Abschnitt  # noqa: E402
from tests.vorlage import standard_db  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
HEUTE = date(2026, 12, 2)                                   # Mittwoch, Arbeitstag mit Soll (480), nach regeln.KAPPZEIT_AB
VORTAG = date(2026, 12, 1)
ACHT_STUNDEN = 480


def stueck_wert(stuecke: list, i: int) -> int:
    """Wert der Stücke [Minute, Wert, Steigung] in Minute i, wie laufendeMinuten() im Browser."""
    von, wert, steigung = next((x for x in reversed(stuecke) if x[0] <= i), [0, 0, 1])
    return wert + steigung * (i - von)


def heute_fest(test, heute: date):
    """„Heute“ des Kerns fest (woche.date.today) bis zum Ende des Tests: ohne Eintrag beginnt das Konto heute (woche._ohne_beginn)."""
    test.enterContext(mock.patch.object(woche, "date", type("HeuteFest", (date,), {"today": classmethod(lambda c: heute)})))


class KontoLive(unittest.TestCase):
    """konto_live von GET /api/stempel: Konto vorher plus Stück-Wert = Konto nach „Gehen“ zur selben Minute."""

    def setUp(self):
        """Frische Prüf-Datenbank mit Standardprofil, heute = HEUTE."""
        self.db = standard_db(self)
        heute_fest(self, HEUTE)

    def pruefen(self, tag: date, beginn: str, ende: str, art: str = "ho") -> int:
        """Uhr seit beginn am tag, „Gehen“ um ende; prüft die Gleichung und gibt die Konto-Änderung zurück."""
        b, jetzt = datetime.fromisoformat(f"{tag}T{beginn}"), datetime.fromisoformat(f"{tag}T{ende}")
        stempel.start(self.db, art, b, beginn)
        st, vorher = stempel.status(self.db, jetzt), woche.konto(self.db, tag)
        i = int((jetzt - b).total_seconds() // 60)
        stempel.stop(self.db, jetzt)
        nachher = woche.konto(self.db, tag)
        self.assertEqual(vorher + stueck_wert(st["konto_live"], i), nachher)
        return nachher - vorher

    def vortag(self):
        """Vortag mit 8 Stunden: Das Konto beginnt vor heute."""
        self.db.tag_setzen(VORTAG, ACHT_STUNDEN, 0, "", "")

    def test_arbeitstag(self):
        self.vortag()
        self.assertEqual(self.pruefen(HEUTE, "08:00", "10:30"), 150)

    def test_null_minuten(self):
        self.vortag()
        self.assertEqual(self.pruefen(HEUTE, "08:00", "08:00"), 0)

    def test_pflichtpause(self):
        self.vortag()
        self.assertLess(self.pruefen(HEUTE, "07:00", "16:15"), 9 * 60 + 15)   # Pflichtpause geht ab wie beim Gehen

    def test_kappzeit_nach_regelarbeitszeit(self):
        self.vortag()
        self.assertEqual(self.pruefen(HEUTE, "19:00", "21:30"), 60)

    def test_ueber_der_tagesgrenze(self):
        self.vortag()
        self.assertEqual(self.pruefen(HEUTE, "06:00", "19:30"), 600)

    def test_mitternacht_ende_23_59(self):
        self.vortag()
        self.pruefen(HEUTE, "18:00", "23:59")

    def test_krank_im_dienst_fuellt_auf(self):
        """Krank im Dienst mit 01:00, aufgefüllt bis 08:00: eine weitere Stunde ändert das Konto nicht."""
        self.vortag()
        self.db.tag_setzen(HEUTE, 60, 0, "krank_dienst", "")
        self.assertEqual(self.pruefen(HEUTE, "10:00", "11:00"), 0)

    def test_samstag_freizeitkonto(self):
        self.vortag()
        self.assertEqual(self.pruefen(date(2026, 12, 5), "10:00", "11:00"), 0)

    def test_feiertag_neujahr(self):
        self.db.tag_setzen(date(2026, 12, 28), ACHT_STUNDEN, 0, "", "")
        self.assertEqual(self.pruefen(date(2027, 1, 1), "08:00", "10:00"), 0)

    def test_dienstbefreiung_bis_zum_soll(self):
        """02:00 Dienstbefreiung, 06:00 gearbeitet: zwei weitere Stunden ersetzen nur die Befreiung, die dritte zählt."""
        self.vortag()
        self.db.tag_setzen(HEUTE, 360, 0, "", "", befreit=120)
        self.assertEqual(self.pruefen(HEUTE, "16:00", "19:00"), 60)

    def test_vor_beginn_des_kontos(self):
        """Startwerte ab morgen: heute zählt nicht ins Konto."""
        self.db.startwerte_setzen({"ab": "2026-12-03", "ho_min": 0, "dst_min": 0, "urlaub": 0, "gleittage": 0, "krank": 0, "kind_krank": 0,
                                   "gleitzeit_min": 0, "freizeit_min": 0}, sichern=False)
        self.assertEqual(self.pruefen(HEUTE, "08:00", "10:00"), 0)

    def test_erster_eintrag_ueberhaupt(self):
        """Ohne Einträge beginnt das Konto heute (vorher −Tagessoll, wie die Woche); „Gehen“ bringt die gearbeiteten 02:00."""
        self.assertEqual(self.pruefen(HEUTE, "08:00", "10:00"), 120)

    def test_nur_ein_eintrag_in_der_zukunft(self):
        """Ohne Startwerte, einziger Eintrag ist Urlaub nächste Woche: Nach „Gehen“ beginnt das Konto heute (Einträge rechnen wie bisher)."""
        self.db.tag_setzen(date(2026, 12, 9), 0, 0, "urlaub", "")
        self.assertEqual(self.pruefen(HEUTE, "08:00", "10:00"), 120 - ACHT_STUNDEN)

    def test_erster_eintrag_null_minuten(self):
        self.assertEqual(self.pruefen(HEUTE, "08:00", "08:00"), 0)

    def test_teilzeit_abschnitt(self):
        self.db.abschnitt_speichern(Abschnitt(date(2026, 11, 1), date(2026, 12, 31), 20.0, "teilzeit", "Mo,Di,Mi,Do,Fr"))
        self.vortag()
        self.assertEqual(self.pruefen(HEUTE, "08:00", "10:00"), 120)

    def test_elternzeit_abschnitt(self):
        self.vortag()
        self.db.abschnitt_speichern(Abschnitt(VORTAG, date(2026, 12, 31), 0.0, "elternzeit", ""))
        self.assertEqual(self.pruefen(HEUTE, "08:00", "10:00"), 120)

    def test_schaltjahr_29_februar(self):
        self.db.tag_setzen(date(2028, 2, 28), ACHT_STUNDEN, 0, "", "")
        self.assertEqual(self.pruefen(date(2028, 2, 29), "08:00", "10:00"), 120)

    def kappen(self, stichtag: str, grenze_h: int):
        """Kappung an mit Stichtag MM-TT und Grenze in Stunden."""
        konfig.setzen({"gleitzeit_kappung": "an", "kappung_stichtag": stichtag, "kappung_ab_jahr": 2026, "kappung_grenze_min": grenze_h * 60})

    def test_stichtag_unter_der_grenze(self):
        """Stichtag heute, Konto weit unter der Grenze: „Gehen“ zählt voll."""
        self.kappen("12-02", 10)
        self.vortag()
        self.assertEqual(self.pruefen(HEUTE, "08:00", "10:00"), 120)

    def test_stichtag_ueber_die_grenze(self):
        """Stichtag heute, Grenze 01:00, Konto vor „Gehen“ +00:00 (Vortag 8 h, heute 8 h): von 3 Stunden über dem Soll bleibt nur bis zur Grenze."""
        self.kappen("12-02", 1)
        self.vortag()
        self.db.tag_setzen(HEUTE, ACHT_STUNDEN, 0, "", "")
        self.assertEqual(self.pruefen(HEUTE, "16:00", "19:00"), 60)

    def test_beginn_aus_dem_merker(self):
        """Bei warmem Merker liest konto_zuwachs nicht noch einmal alle Tage (jede Anfrage von GET /api/stempel mit laufender Uhr)."""
        self.vortag()
        woche.konto(self.db, HEUTE)
        echt, aufrufe = self.db.tage_alle, []
        self.db.tage_alle = lambda: aufrufe.append(1) or echt()
        self.assertEqual(woche.konto_zuwachs(self.db, HEUTE, [0, 60]), [0, 60])
        self.assertEqual(aufrufe, [])


def kachel_js(st: dict, jetzt: datetime, v: dict) -> list:
    """[laufendesKonto(), Saldo des letzten Punkts von gzMitLaufend(v)] in Node mit fester Uhr jetzt; st: Stand von GET /stempel."""
    uhr, navi, darst = lesen("stempeluhr.js"), lesen("bausteine/zeitnavi.js"), lesen("darstellung.js")
    prog = "\n".join([
        f"const FEST = new Date({jetzt.year}, {jetzt.month - 1}, {jetzt.day}, {jetzt.hour}, {jetzt.minute}).getTime(), D = Date;",
        "Date = class extends D { constructor(...a) { a.length ? super(...a) : super(FEST); } static now() { return FEST; } }; const heute = new Date();",
        f"let stempelDaten = {json.dumps(st)}; stempelDaten.t0 = Date.now();",
        *[z for z in darst.splitlines() if z.startswith(("const pad ", "const iso "))],
        block(navi, "function zeitHeuteIso("), block(navi, "function datumZuIso("),
        WANDUHR_OHNE_VERSATZ, block(uhr, "function stempelFrueher("), *[z for z in uhr.splitlines() if z.startswith(("const stempelHeute ", "function stempelSekunden(", "const stempelMinuten ",
                                                                                              "const laufendesKonto "))],
        block(uhr, "function stueckWert("), block(lesen("bausteine/gleitzeit_verlauf.js"), "function gzMitLaufend("),
        f"const m = laufendesKonto(); console.log(JSON.stringify([m, gzMitLaufend({json.dumps(v)}).punkte.at(-1).saldo_min]));"])
    return node_json(prog)


@MIT_NODE
class KachelNachGehen(unittest.TestCase):
    """Oberfläche: Konto plus laufendesKonto() und der angehobene letzte Punkt sind nach „Gehen“ genau der Stand des Dienstes."""

    def pruefen(self, tag: date, beginn: str, ende: str, vorbereiten=None) -> int:
        """Uhr seit beginn, Blick der Kachel um ende, dann „Gehen“ um ende; Rückgabe laufendesKonto()."""
        db = standard_db(self)
        db.tag_setzen(tag.fromordinal(tag.toordinal() - 1), ACHT_STUNDEN, 0, "", "")
        if vorbereiten:
            vorbereiten(db)
        stempel.start(db, "ho", datetime.fromisoformat(f"{tag}T{beginn}"), beginn)
        jetzt = datetime.fromisoformat(f"{tag}T{ende}")
        von = tag.fromordinal(tag.toordinal() - 7)
        v = {"art": "woche", "von": von.isoformat(), "bis": tag.isoformat(), "punkte": woche.verlauf(db, heute=tag, von=von, bis=tag)}
        vorher, (m, punkt) = woche.konto(db, tag), kachel_js(stempel.status(db, jetzt), jetzt, v)
        stempel.stop(db, jetzt)
        nachher = woche.konto(db, tag)
        self.assertEqual(vorher + m, nachher)
        self.assertEqual(punkt, nachher)
        self.assertEqual(woche.verlauf(db, heute=tag, von=von, bis=tag)[-1]["saldo_min"], nachher)
        return m

    def test_arbeitstag(self):
        self.assertEqual(self.pruefen(HEUTE, "08:00", "10:30"), 150)

    def test_null_minuten(self):
        self.assertEqual(self.pruefen(HEUTE, "08:00", "08:00"), 0)

    def test_krank_im_dienst(self):
        self.assertEqual(self.pruefen(HEUTE, "10:00", "11:00", lambda db: db.tag_setzen(HEUTE, 60, 0, "krank_dienst", "")), 0)

    def test_samstag(self):
        self.assertEqual(self.pruefen(date(2026, 12, 5), "10:00", "11:00"), 0)

    def test_jahreswechsel(self):
        self.assertEqual(self.pruefen(date(2027, 1, 4), "08:00", "10:00"), 120)

    def test_uhr_seit_gestern_zaehlt_nicht(self):
        """Uhr seit gestern 22:00, jetzt 00:30: die Zeit gehört zu gestern, die Kachel zählt nichts (wie „Heute“)."""
        db = standard_db(self)
        db.tag_setzen(date(2026, 11, 30), ACHT_STUNDEN, 0, "", "")
        stempel.start(db, "ho", datetime(2026, 12, 1, 22, 0), "22:00")
        jetzt = datetime(2026, 12, 2, 0, 30)
        v = {"art": "woche", "von": "2026-11-30", "bis": "2026-12-02", "punkte": woche.verlauf(db, heute=HEUTE, von=date(2026, 11, 30), bis=HEUTE)}
        m, punkt = kachel_js(stempel.status(db, jetzt), jetzt, v)
        self.assertEqual(m, 0)
        self.assertEqual(punkt, v["punkte"][-1]["saldo_min"])

    def test_ohne_konto_live_zaehlt_nichts(self):
        """Antwort ohne „konto_live“ (älterer Dienst): das Konto läuft nicht mit, statt jede Minute als +1 zu zählen."""
        db = standard_db(self)
        db.tag_setzen(date(2026, 12, 1), ACHT_STUNDEN, 0, "", "")
        stempel.start(db, "ho", datetime.fromisoformat(f"{HEUTE}T08:00"), "08:00")
        jetzt = datetime.fromisoformat(f"{HEUTE}T10:30")
        st = stempel.status(db, jetzt)
        st.pop("konto_live", None)
        v = {"art": "woche", "von": "2026-11-30", "bis": HEUTE.isoformat(), "punkte": woche.verlauf(db, heute=HEUTE, von=date(2026, 11, 30), bis=HEUTE)}
        self.assertEqual(kachel_js(st, jetzt, v)[0], 0)


class ErsteWocheGleich(unittest.TestCase):
    """Fund Probe-Bau 15.12.2026 (Einrichtung „Ab heute“, noch kein Eintrag): „Saldo dieser Woche“ zeigte −08:00, die Kachel Gleitzeit +00:00.
    Ohne Startwerte und Einträge beginnen Woche (woche.konto_beginn) und Konto (woche._ohne_beginn) beide heute; in jeder Lage dieselbe Zahl,
    mit laufender Uhr: Konto plus konto_live in der Minute der Uhr gleich Saldo der Woche."""

    def setUp(self):
        """Frische Prüf-Datenbank mit Standardprofil."""
        self.db = standard_db(self)

    def gleich(self, heute: date, jetzt: datetime, beginn: datetime = None) -> int:
        """Prüft Konto (+ laufende Uhr seit beginn) = Saldo der Woche von heute zur Uhrzeit jetzt und gibt den Wert zurück."""
        from kern import bericht
        heute_fest(self, heute)
        if beginn:
            stempel.start(self.db, "ho", beginn, f"{beginn:%H:%M}")
        st = stempel.status(self.db, jetzt)
        i = int((jetzt - beginn).total_seconds() // 60) if beginn and beginn.date() == heute else None
        konto_plus, woche_plus = (stueck_wert(st["konto_live"], i), stueck_wert(st["live"], i)) if i is not None else (0, 0)
        j, kw, _ = heute.isocalendar()
        saldo_woche = bericht.woche(self.db, j, kw, jetzt=jetzt)["saldo_min"] + woche_plus     # Kachel Woche zählt die Uhr mit (saldoLive)
        self.assertEqual(woche.konto(self.db, heute) + konto_plus, saldo_woche)
        return saldo_woche

    def test_kein_eintrag(self):
        self.assertEqual(self.gleich(HEUTE, datetime(2026, 12, 2, 7, 0)), -ACHT_STUNDEN)

    def test_uhr_seit_null_minuten(self):
        self.assertEqual(self.gleich(HEUTE, datetime(2026, 12, 2, 8, 0), datetime(2026, 12, 2, 8, 0)), -ACHT_STUNDEN)

    def test_uhr_seit_einer_minute(self):
        self.assertEqual(self.gleich(HEUTE, datetime(2026, 12, 2, 8, 1), datetime(2026, 12, 2, 8, 0)), 1 - ACHT_STUNDEN)

    def test_uhr_seit_gestern(self):
        """Uhr seit gestern 22:00 (noch kein Eintrag): die Zeit gehört zu gestern, heute zählt nur das Soll."""
        self.assertEqual(self.gleich(HEUTE, datetime(2026, 12, 2, 0, 30), datetime(2026, 12, 1, 22, 0)), -ACHT_STUNDEN)

    def test_startwerte_ab_heute(self):
        self.db.startwerte_setzen({"ab": HEUTE.isoformat(), "ho_min": 0, "dst_min": 0, "urlaub": 0, "gleittage": 0, "krank": 0, "kind_krank": 0,
                                   "gleitzeit_min": 0, "freizeit_min": 0}, sichern=False)
        self.assertEqual(self.gleich(HEUTE, datetime(2026, 12, 2, 7, 0)), -ACHT_STUNDEN)

    def test_leer_bis_gestern_heute_uebermorgen(self):
        """Leere Datenbank, heute Mi 02.12.: bis gestern 0, bis heute −Soll von heute, bis Fr 04.12. die Summe von drei Tagen."""
        heute_fest(self, HEUTE)
        self.assertEqual([woche.konto(self.db, HEUTE + timedelta(days=n)) for n in (-1, 0, 2)], [0, -ACHT_STUNDEN, -3 * ACHT_STUNDEN])
        self.assertEqual(woche.tagessalden(self.db, VORTAG), {})

    def test_verlauf_ohne_beginn(self):
        """Verlauf der leeren Datenbank bleibt leer („Noch keine Werte“, Design-Lauf 15.12.2026: ein Diagramm mit einem einzigen Punkt
        sagte in einer neuen App nichts); die Zahl der Kachel zählt trotzdem das Soll von heute."""
        heute_fest(self, HEUTE)
        self.assertEqual(woche.verlauf(self.db, heute=HEUTE, von=date(2026, 11, 25), bis=HEUTE), [])
        self.assertEqual(woche.verlauf(self.db, heute=HEUTE, von=date(2026, 11, 1), bis=VORTAG), [])

    def test_feiertag_heute(self):
        self.assertEqual(self.gleich(date(2026, 12, 25), datetime(2026, 12, 25, 9, 0)), 0)

    def test_jahreswechsel_schaltjahr(self):
        """Erster Tag 29.02.2028 (Schaltjahr, Faschingsdienstag: halber Tag im Standardprofil) und 01.01.2027 (Neujahr, frei) ohne Eintrag."""
        self.assertEqual(self.gleich(date(2028, 2, 29), datetime(2028, 2, 29, 7, 0)), -ACHT_STUNDEN // 2)
        self.assertEqual(self.gleich(date(2027, 1, 1), datetime(2027, 1, 1, 7, 0)), 0)



if __name__ == "__main__":
    unittest.main()
