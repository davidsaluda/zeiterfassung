# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zum Auftrag 29.11.2026, Nachlauf N3 (unabhängig vom Team geschrieben): Seite Woche zeigt bei laufender Uhr unter der Zeile
von heute „<Ort> seit … · läuft“ mit der bisherigen Zeit wie die Seite Tag, kein „noch nichts eingetragen“; ein Tipp öffnet die Stempeluhr.

Grenzfälle: andere Tage derselben Woche, Büro statt HO, 0 Minuten, Wochenende, Feiertag am Jahreswechsel (KW 53), Schaltjahr,
Uhr hält nach dem Zeichnen an, Bedienbarkeit (Knopf mit Screenreader-Text). Nur erfundene Tage, frische Datenbank."""
import os
import shutil
import sys
import unittest
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.test_gegen_tagleer_2911 import FEST, HEUTE, JETZT, LEER_SATZ, ROUTE, leere_db, verlauf, woche_seite  # noqa: E402
from tests.test_gegen_taglive import KEINE_UHR, oberflaeche, uhr  # noqa: E402
from daten import konfig  # noqa: E402
from kern import bericht  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
STEMPEL_AKTION = "stempelBlatt"


def lauf_zeilen(r: dict) -> list:
    """Knöpfe der Seite, die die Stempeluhr öffnen und „läuft“ sagen."""
    return [k for k in r["knoepfe"] if k["klick"] == STEMPEL_AKTION and "läuft" in k["text"]]


def woche_am(db, tag: str, uhr_: dict) -> dict:
    """Seite Woche, wenn heute = tag um 10:00 ist."""
    return woche_seite(db, tag, jetzt=datetime.fromisoformat(f"{tag}T10:00:00"), fest=f"{tag}T10:00:00", uhr_=uhr_)


@MIT_NODE
class GegenWocheLaeuftHeute(unittest.TestCase):
    """Zeile „läuft“ unter heute auf der Seite Woche, Grenzfälle."""

    @classmethod
    def setUpClass(cls):
        """Legt eine leere Datenbank für alle Tests an."""
        cls.db = leere_db()

    @classmethod
    def tearDownClass(cls):
        """Setzt die Voreinstellungen zurück."""
        konfig.zuruecksetzen()

    def test_nur_heute_verliert_den_satz_fruehere_tage_behalten_ihn(self):
        """Mittwoch 25.11.: Mo und Di (leer, vergangen) sagen weiter „noch nichts eingetragen“, nur heute nicht."""
        r = woche_am(self.db, "2026-11-25", uhr("2026-11-25", "08:00", 2 * 3600))
        self.assertIn(LEER_SATZ, " ".join(r["zeilen"]["2026-11-23"]))
        self.assertIn(LEER_SATZ, " ".join(r["zeilen"]["2026-11-24"]))
        self.assertNotIn(LEER_SATZ, " ".join(r["zeilen"]["2026-11-25"]))
        self.assertEqual(len(lauf_zeilen(r)), 1)

    def test_buero_zeigt_buero_seit(self):
        r = woche_seite(self.db, HEUTE, uhr_=uhr(HEUTE, "07:30", 150 * 60, art="dst"))
        z = lauf_zeilen(r)
        self.assertEqual(len(z), 1, r["knoepfe"])
        self.assertIn("Büro seit 07:30", z[0]["text"])
        self.assertNotIn("HO seit", z[0]["text"])

    def test_null_minuten_gerade_gekommen(self):
        """Kommen genau jetzt (0 Minuten bisher): Zeile „läuft“ ist schon da, der Satz weg."""
        r = woche_seite(self.db, HEUTE, uhr_=uhr(HEUTE, "10:00", 0))
        z = lauf_zeilen(r)
        self.assertEqual(len(z), 1, r["knoepfe"])
        self.assertIn("HO seit 10:00", z[0]["text"])
        self.assertIn("0:00", z[0]["text"])
        self.assertNotIn(LEER_SATZ, " ".join(r["zeilen"][HEUTE]))

    def test_wochenende_ohne_soll_zeigt_laeuft(self):
        """Samstag 28.11. (kein Soll, nie „noch nichts eingetragen“): die laufende Uhr steht trotzdem unter heute."""
        r = woche_am(self.db, "2026-11-28", uhr("2026-11-28", "09:00", 3600))
        z = lauf_zeilen(r)
        self.assertEqual(len(z), 1, r["knoepfe"])
        self.assertIn("HO seit 09:00", z[0]["text"])

    def test_feiertag_am_jahreswechsel_kw53(self):
        """Neujahr 01.01.2027 (Feiertag) liegt in KW 53/2026: Zeile „läuft“ unter dem 01.01.2027, sonst nirgends."""
        r = woche_am(self.db, "2027-01-01", uhr("2027-01-01", "08:00", 2 * 3600))
        self.assertIn("2027-01-01", r["zeilen"])
        z = lauf_zeilen(r)
        self.assertEqual(len(z), 1, r["knoepfe"])
        self.assertIn("HO seit 08:00", z[0]["text"])
        self.assertIn("2:00", z[0]["text"])

    def test_uhr_seit_silvester_ueber_mitternacht_nicht_unter_neujahr(self):
        """Uhr seit 31.12.2026 23:00 (über Mitternacht und Jahreswechsel): ihre Zeit gehört zu Silvester, keine Zeile unter heute."""
        r = woche_am(self.db, "2027-01-01", uhr("2026-12-31", "23:00", 11 * 3600))
        self.assertEqual(lauf_zeilen(r), [])

    def test_schalttag(self):
        r = woche_am(self.db, "2028-02-29", uhr("2028-02-29", "08:15", 105 * 60))
        self.assertNotIn(LEER_SATZ, " ".join(r["zeilen"]["2028-02-29"]))
        z = lauf_zeilen(r)
        self.assertEqual(len(z), 1, r["knoepfe"])
        self.assertIn("HO seit 08:15", z[0]["text"])
        self.assertIn("1:45", z[0]["text"])

    def test_knopf_mit_screenreader_text(self):
        """Bedienbar: echter Knopf (Tastatur), Text nennt „Stempeluhr öffnen“ für Screenreader."""
        r = woche_seite(self.db, HEUTE, uhr_=uhr(HEUTE, "08:00", 2 * 3600))
        self.assertIn("Stempeluhr öffnen", lauf_zeilen(r)[0]["text"])

    def test_uhr_haelt_nach_dem_zeichnen_an(self):
        """Gehen woanders (neu geholter Stand der Uhr: läuft nicht mehr): stempelAnzeige nimmt die Zeile „läuft“ unter heute weg
        (der Sekundentakt steht ohne laufende Uhr still, Web-Fund 4)."""
        lauf = uhr(HEUTE, "08:00", 2 * 3600)
        w = ROUTE(self.db, bericht.woche(self.db, 2026, 48, "hhmm", jetzt=JETZT))
        r = oberflaeche(f"""globalThis.getComputedStyle = () => __leer(); globalThis.scrollY = 0; globalThis.innerHeight = 800;
          El.prototype.remove = function () {{ const p = this.parentElement; if (p) p.kinder = p.kinder.filter(k => k !== this); }};
          await seiteZeichnen(seiteWoche); const vorher = BODY.querySelector("#inhalt #tag-laufend .laufend");
          await stempelAuffrischen();
          return {{vorher: vorher ? text(vorher) : "", nachher: BODY.querySelector("#inhalt #tag-laufend .laufend") ? "da" : ""}};""",
                        FEST, "#/woche/2026/48", lauf, {"GET /woche/2026/48": w, "GET /gleitzeit/verlauf/2026": verlauf(2026), "GET /stempel": KEINE_UHR})
        self.assertIn("läuft", r["vorher"])
        self.assertEqual(r["nachher"], "")


if __name__ == "__main__":
    unittest.main()
