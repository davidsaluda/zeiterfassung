# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Auftrag 29.11.2026, Nachlauf N3: Auf der Seite Woche zeigt die Zeile von heute bei laufender Uhr die Angabe „läuft“ (Ort, seit, bisher)
wie die Seite Tag, kein „noch nichts eingetragen“; ein Tipp darauf öffnet die Stempeluhr.

Gezeichnet werden die echten Seiten (Antworten von bericht.woche aus einer frischen Datenbank, Ersatz-DOM aus test_gegen_taglive).
Feste Tage (nur erfundene Werte): heute Mo 23.11.2026, 10:00 (KW 48)."""
import os
import shutil
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import json  # noqa: E402
import re  # noqa: E402
from datetime import date, datetime  # noqa: E402
from tests.test_gegen_tagleer_2911 import FEST, HEUTE, JETZT, LEER_SATZ, ROUTE, kw_von, leere_db, tag_seite, verlauf, woche_seite  # noqa: E402
from tests.test_gegen_taglive import KEINE_UHR, oberflaeche, uhr  # noqa: E402
from daten import konfig, stempel  # noqa: E402
from kern import bericht  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
LAEUFT_SEIT_8 = uhr(HEUTE, "08:00", 2 * 3600)                     # seit 08:00 im Homeoffice, um 10:00 also 2 Stunden
LAEUFT_SEIT_GESTERN = uhr("2026-11-22", "23:00", 11 * 3600)       # über Mitternacht: die Zeit gehört zu gestern


def laufend_knoepfe(r: dict) -> list:
    """Knöpfe der Seite, die die Stempeluhr öffnen und „läuft“ sagen (die Zeile der laufenden Uhr)."""
    return [k for k in r["knoepfe"] if k["klick"] == "stempelBlatt" and "läuft" in k["text"]]


@MIT_NODE
class WocheHeuteLaeuft(unittest.TestCase):
    """Zeile von heute auf der Seite Woche mit und ohne laufende Uhr."""

    @classmethod
    def setUpClass(cls):
        """Legt eine leere Datenbank für alle Tests der Klasse an."""
        cls.db = leere_db()

    @classmethod
    def tearDownClass(cls):
        """Setzt die Einstellungen auf den Werkszustand zurück."""
        konfig.zuruecksetzen()

    def test_laufende_uhr_statt_noch_nichts(self):
        r = woche_seite(self.db, HEUTE, uhr_=LAEUFT_SEIT_8)
        self.assertNotIn(LEER_SATZ, " ".join(r["zeilen"][HEUTE]))
        zeile = laufend_knoepfe(r)
        self.assertEqual(len(zeile), 1, r["knoepfe"])
        self.assertIn("HO seit 08:00", zeile[0]["text"])
        self.assertIn("2:00", zeile[0]["text"])                    # bisher, dieselben Minuten wie auf Tag (laufendeMinuten)

    def test_ohne_uhr_bleibt_der_hinweis(self):
        r = woche_seite(self.db, HEUTE)
        self.assertIn(LEER_SATZ, " ".join(r["zeilen"][HEUTE]))
        self.assertEqual(laufend_knoepfe(r), [])

    def test_uhr_seit_gestern_zaehlt_nicht_fuer_heute(self):
        r = woche_seite(self.db, HEUTE, uhr_=LAEUFT_SEIT_GESTERN)
        self.assertEqual(laufend_knoepfe(r), [])
        self.assertIn(LEER_SATZ, " ".join(r["zeilen"][HEUTE]))

    def test_andere_woche_ohne_laufende_zeile(self):
        r = woche_seite(self.db, "2026-11-16", uhr_=LAEUFT_SEIT_8)
        self.assertEqual(laufend_knoepfe(r), [])

    def test_uhr_kommt_nach_dem_zeichnen(self):
        """Stand der Uhr erst nach dem Zeichnen da (Neuladen, GET /stempel langsamer als /woche): der nächste Takt setzt „läuft“ unter heute
        und nimmt den Satz aus der Zeile von heute."""
        w = ROUTE(self.db, bericht.woche(self.db, 2026, 48, "hhmm", jetzt=JETZT))
        r = oberflaeche(f"""globalThis.getComputedStyle = () => __leer(); globalThis.scrollY = 0; globalThis.innerHeight = 800;
          El.prototype.remove = function () {{ const p = this.parentElement; if (p) p.kinder = p.kinder.filter(k => k !== this); }};   // Ersatz-DOM entfernt sonst nichts
          await seiteZeichnen(seiteWoche); const vorher = text(BODY.querySelector('#inhalt .tag[data-d="{HEUTE}"]'));
          stempelDaten = {json.dumps(LAEUFT_SEIT_8)}; stempelDaten.t0 = Date.now(); takt(1);
          const lauf = BODY.querySelector("#inhalt #tag-laufend .laufend");
          return {{vorher, heute: text(BODY.querySelector('#inhalt .tag[data-d="{HEUTE}"]')), lauf: lauf ? text(lauf) : ""}};""",
                        FEST, "#/woche/2026/48", KEINE_UHR, {"GET /woche/2026/48": w, "GET /gleitzeit/verlauf/2026": verlauf(2026), "GET /stempel": KEINE_UHR})
        self.assertIn(LEER_SATZ, r["vorher"])
        self.assertNotIn(LEER_SATZ, r["heute"])
        self.assertIn("HO seit 08:00", r["lauf"])


@MIT_NODE
class TagHeuteLaeuft(unittest.TestCase):
    """Seite Tag: die Tageszeile von heute sagt bei laufender Uhr auch nicht „noch nichts eingetragen“ (gleicher Baustein)."""

    @classmethod
    def setUpClass(cls):
        """Legt eine leere Datenbank für alle Tests der Klasse an."""
        cls.db = leere_db()

    @classmethod
    def tearDownClass(cls):
        """Setzt die Einstellungen auf den Werkszustand zurück."""
        konfig.zuruecksetzen()

    def test_tageszeile_ohne_hinweis(self):
        r = tag_seite(self.db, HEUTE, uhr_=LAEUFT_SEIT_8)
        self.assertNotIn(LEER_SATZ, r["seite"])
        self.assertEqual(len(laufend_knoepfe(r)), 1, r["knoepfe"])


# ---- Runde 2: Ist, Saldo und Balken der Karte „Diese Woche“ zählen die laufende Uhr mit wie die Seite Tag ----------------------------
def minuten(t: str) -> int:
    """„−32:00“ / „+01:05“ / „08:00“ in Minuten."""
    m = re.fullmatch(r"([+−-]?)(\d+):(\d\d)", t)
    return (-1 if m.group(1) in ("−", "-") else 1) * (int(m.group(2)) * 60 + int(m.group(3)))


def wert(karte: str, name: str) -> int:
    """Minuten hinter name („Ist“, „Saldo der Woche“) im Text der Karte."""
    return minuten(re.search(re.escape(name) + r"\s*([+−-]?\d+:\d\d)", karte).group(1))


def woche_karte(db, tag: str, uhr_: dict, kw: tuple = None, sek: int = 0) -> dict:
    """Seite Woche (Woche kw, sonst die von tag) um 10:00 an tag mit Uhr uhr_; nach dem Zeichnen sek Sekunden Takt.
    Rückgabe: Antwort der Route (w), Text der Karte und Wert des Balkens."""
    j, k = kw or kw_von(tag)
    w = ROUTE(db, bericht.woche(db, j, k, "hhmm", jetzt=datetime.fromisoformat(f"{tag}T10:00:00")))
    r = oberflaeche(f"""globalThis.getComputedStyle = () => __leer(); globalThis.scrollY = 0; globalThis.innerHeight = 800;
      await seiteZeichnen(seiteWoche); if ({sek}) takt({sek});
      const k = BODY.querySelector("#inhalt #woche-karte"), wz = k && k.querySelector(".wz");
      return {{karte: text(k), balken: wz ? +wz.attrs["aria-valuenow"] : -1}};""",
                    f"{tag}T10:00:00", f"#/woche/{j}/{k}", uhr_,
                    {f"GET /woche/{j}/{k}": w, f"GET /gleitzeit/verlauf/{j}": verlauf(j), f"GET /gleitzeit/verlauf/{tag[:4]}": verlauf(int(tag[:4])), "GET /stempel": uhr_})
    return {**r, "w": w}


@MIT_NODE
class WocheIstMitLaufenderUhr(unittest.TestCase):
    """Karte „Diese Woche“: Ist und Saldo = gebucht + laufendeMinuten(), Balken dazu; nur laufende Woche, nur Uhr seit heute."""

    def setUp(self):
        """Legt eine leere Datenbank an."""
        self.db = leere_db()

    def tearDown(self):
        """Setzt die Einstellungen auf den Werkszustand zurück."""
        konfig.zuruecksetzen()

    def assertMitUhr(self, r: dict, plus: int):
        """Ist und Saldo der Karte liegen plus Minuten über den gebuchten Werten der Route."""
        w = r["w"]
        self.assertEqual(wert(r["karte"], "Ist"), w["ist_soll_min"] + plus, r["karte"])
        self.assertEqual(wert(r["karte"], "Saldo der ganzen Woche"), w["saldo_woche_min"] + plus, r["karte"])

    def test_leere_woche_zaehlt_die_uhr(self):
        r = woche_karte(self.db, HEUTE, LAEUFT_SEIT_8)
        self.assertMitUhr(r, 120)
        self.assertEqual(r["balken"], 5)                            # 120 von 2400 Minuten

    def test_gebucht_plus_laufend(self):
        """Mo 6 Stunden gebucht, Mi seit 08:00 im Büro: Ist der Woche 08:00."""
        self.db.tag_setzen(date(2026, 11, 23), 360, 0, "", "")
        r = woche_karte(self.db, "2026-11-25", uhr("2026-11-25", "08:00", 2 * 3600, art="dst"))
        self.assertEqual(r["w"]["ist_soll_min"], 360)
        self.assertMitUhr(r, 120)
        self.assertEqual(wert(r["karte"], "Ist"), 480)
        self.assertIn("08:00 von 40:00", r["karte"])               # Text des Balkens wächst mit
        self.assertEqual(r["balken"], 20)

    def test_takt_wie_tag(self):
        """Eine Minute später zählt die Karte eine Minute mehr (Sekundentakt wie auf Tag)."""
        r = woche_karte(self.db, HEUTE, LAEUFT_SEIT_8, sek=60)
        self.assertMitUhr(r, 121)

    def test_uhr_seit_vortag_bleibt_gebucht(self):
        """Uhr seit Mo 23:00, heute Di: ihre Zeit gehört zu Montag und zählt erst nach „Gehen“ (wie Tag und Übersicht)."""
        r = woche_karte(self.db, "2026-11-24", uhr("2026-11-23", "23:00", 11 * 3600))
        self.assertMitUhr(r, 0)

    def test_andere_woche_unveraendert(self):
        r = woche_karte(self.db, HEUTE, LAEUFT_SEIT_8, kw=(2026, 47))
        self.assertMitUhr(r, 0)
        self.assertNotIn("Diese Woche", r["karte"])

    def test_ohne_uhr_unveraendert(self):
        self.assertMitUhr(woche_karte(self.db, HEUTE, KEINE_UHR), 0)

    def test_jahreswechsel_kw53(self):
        """Mi 30.12.2026 (Arbeitstag in KW 53/2026), Uhr seit 08:00: die Woche 53 zählt 2 Stunden mehr."""
        r = woche_karte(self.db, "2026-12-30", uhr("2026-12-30", "08:00", 2 * 3600))
        self.assertEqual(r["w"]["kw"], 53)
        self.assertMitUhr(r, 120)

    def test_feiertag_und_wochenende_zaehlen_nicht(self):
        """Neujahr (KW 53) und Samstag: Arbeit dort geht ins Freizeitkonto, nicht in Ist und Saldo der Woche (wie nach „Gehen“)."""
        self.assertMitUhr(woche_karte(self.db, "2027-01-01", uhr("2027-01-01", "08:00", 2 * 3600)), 0)
        self.assertMitUhr(woche_karte(self.db, "2026-11-28", uhr("2026-11-28", "08:00", 2 * 3600)), 0)

    def test_schalttag(self):
        r = woche_karte(self.db, "2028-02-29", uhr("2028-02-29", "08:15", 105 * 60))
        self.assertMitUhr(r, 105)



@MIT_NODE
class WocheMitUhrWieNachGehen(unittest.TestCase):
    """Die Karte mit laufender Uhr zeigt, was die Woche nach „Gehen“ jetzt zeigen würde (echte Stempeluhr, echte Buchung)."""

    def tearDown(self):
        """Setzt die Einstellungen auf den Werkszustand zurück."""
        konfig.zuruecksetzen()

    def vergleichen(self, tag: str, beginn: str = "08:00"):
        """Uhr seit beginn an tag, Karte um 10:00 zeichnen, dann „Gehen“ um 10:00: Ist, Saldo und Balken der Karte = gebuchte Woche."""
        db, jetzt = leere_db(), datetime.fromisoformat(f"{tag}T10:00:00")
        stempel.start(db, "ho", datetime.fromisoformat(f"{tag}T{beginn}:00"))
        r = woche_karte(db, tag, json.loads(json.dumps(stempel.status(db, jetzt))))
        stempel.stop(db, jetzt)
        j, k, _ = jetzt.isocalendar()
        nach = bericht.woche(db, j, k, "hhmm", jetzt=jetzt)
        self.assertEqual(wert(r["karte"], "Ist"), nach["ist_soll_min"], r["karte"])
        self.assertEqual(wert(r["karte"], "Saldo der ganzen Woche"), nach["saldo_woche_min"], r["karte"])
        self.assertEqual(r["balken"], nach["wochenziel"]["prozent"] if nach["wochenziel"]["soll_min"] else -1)   # ohne Soll kein Balken (Konto beginnt mit dem freien Tag)

    def test_arbeitstag(self):
        self.vergleichen("2026-11-25")

    def test_ueber_der_pflichtpause(self):
        """Seit 05:00 (fünf Stunden, Regelarbeitszeit ab 06:00: eine Stunde Kappzeit)."""
        self.vergleichen("2026-11-25", "05:00")

    def test_samstag(self):
        self.vergleichen("2026-11-28")

    def test_neujahr_kw53(self):
        self.vergleichen("2027-01-01")

    def test_arbeitstag_kw53(self):
        self.vergleichen("2026-12-30")


if __name__ == "__main__":
    unittest.main()
