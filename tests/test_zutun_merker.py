# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""„Zu tun“ › Ausblenden (Auftrag 16.12.2026): „Später“ und „Nicht mehr zeigen“ als Meta-Sätze (zutun_spaeter_<Kennung> = Datum bis,
zutun_aus_<Kennung> = "1"), die mit Synchronisieren und Sicherung wandern (Sync-Format 13). Grenzfälle: Ablauftag, Jahreswechsel,
Schaltjahr, rote Einträge, Werte aus fremden Dateien. Alle Daten erfunden."""
import os
import re
import sys
import unittest
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from daten import konfig, sync  # noqa: E402
from daten.db_pruefung import meta_eintrag_gueltig  # noqa: E402
from daten.db_schema import SYNC_META, ZUTUN_KENNUNG  # noqa: E402
from kern import eintraege_pruefen  # noqa: E402
from kern import zutun  # noqa: E402
from tests.test_sync import Geraete  # noqa: E402


def eintrag(kennung, stufe="gelb"):
    """Ein Eintrag der Karte in der Form von zutun.eintraege."""
    return {"id": kennung, "stufe": stufe, "text": "x", "knopf": "", "ziel": ""}


def sichtbar(db, liste, heute):
    """Die Einträge, die die Karte zeigt: ohne die von zutun.markieren als ausgeblendet markierten."""
    return [e for e in zutun.markieren(db, liste, heute) if not e.get("ausgeblendet")]


def kennungen(liste):
    """Nur die Kennungen der Einträge."""
    return [e["id"] for e in liste]


class MerkerWandern(Geraete):
    """Zwei Geräte: was A ausblendet, ist nach dem Synchronisieren auch auf B ausgeblendet, und umgekehrt."""

    def test_a_blendet_aus_b_sieht_es_nach_dem_sync(self):
        heute = date(2033, 5, 2)
        liste = [eintrag("saldo-grenze"), eintrag("monatsnachweis-2033-04", "info"), eintrag("sicherung-alt")]
        zutun.ausblenden(self.a, "saldo-grenze", "aus", heute)
        zutun.ausblenden(self.a, "monatsnachweis-2033-04", "spaeter", heute)
        self.assertEqual(kennungen(sichtbar(self.b, liste, heute)), ["saldo-grenze", "monatsnachweis-2033-04", "sicherung-alt"])
        self.holen(self.b, self.a)
        self.assertEqual(kennungen(sichtbar(self.b, liste, heute)), ["sicherung-alt"])
        zutun.ausblenden(self.b, "sicherung-alt", "aus", heute)
        self.weiter()
        self.holen(self.a, self.b)
        self.assertEqual(sichtbar(self.a, liste, heute), [])

    def test_merker_stehen_im_protokoll(self):
        """Der Merker ist ein Satz des Änderungsprotokolls (wandert wie jede Einstellung)."""
        heute = date(2033, 5, 2)
        zutun.ausblenden(self.a, "saldo-grenze", "aus", heute)
        self.assertEqual(self.a.meta_mit("zutun_aus_"), {"zutun_aus_saldo-grenze": "1"})
        self.assertEqual(self.inhalt(self.a)[("meta", "zutun_aus_saldo-grenze")], {"v": "1"})


class Sichtbar(Geraete):
    """Filter der Karte: „Später“ gilt bis zum Tag vor „bis“, höchstens SPAETER_TAGE; „Nicht mehr zeigen“ nie für rote Einträge."""

    def test_spaeter_ablauftag(self):
        tag = date(2033, 5, 2)
        zutun.ausblenden(self.a, "x", "spaeter", tag)
        self.assertEqual(self.a.meta_mit("zutun_spaeter_"), {"zutun_spaeter_x": "2033-05-09"})
        for heute, zu_sehen in ((tag, False), (date(2033, 5, 8), False), (date(2033, 5, 9), True)):
            with self.subTest(heute=heute):
                self.assertEqual(bool(sichtbar(self.a, [eintrag("x")], heute)), zu_sehen)

    def test_spaeter_ueber_jahreswechsel_und_schalttag(self):
        for tag, bis in ((date(2032, 12, 28), "2033-01-04"), (date(2032, 2, 25), "2032-03-03"), (date(2033, 2, 25), "2033-03-04")):
            with self.subTest(tag=tag):
                zutun.ausblenden(self.a, "y", "spaeter", tag)
                self.assertEqual(self.a.meta_mit("zutun_spaeter_")["zutun_spaeter_y"], bis)
                self.assertEqual(sichtbar(self.a, [eintrag("y")], date.fromisoformat(bis) - timedelta(days=1)), [])
                self.assertEqual(len(sichtbar(self.a, [eintrag("y")], date.fromisoformat(bis))), 1)

    def test_spaeter_gilt_auch_fuer_rot(self):
        zutun.ausblenden(self.a, "sicherung-nacht", "spaeter", date(2033, 5, 2))
        self.assertEqual(sichtbar(self.a, [eintrag("sicherung-nacht", "rot")], date(2033, 5, 3)), [])

    def test_nicht_mehr_zeigen_nie_fuer_rot(self):
        """Als gelb ausgeblendet, später rot: wieder sichtbar (die Stufe zählt beim Anzeigen, nicht beim Ausblenden)."""
        zutun.ausblenden(self.a, "urlaub-verfaellt-2031", "aus", date(2033, 5, 2))
        self.assertEqual(sichtbar(self.a, [eintrag("urlaub-verfaellt-2031")], date(2033, 5, 2)), [])
        self.assertEqual(len(sichtbar(self.a, [eintrag("urlaub-verfaellt-2031", "rot")], date(2033, 5, 2))), 1)

    def test_fremdes_bis_ueber_der_grenze_versteckt_nichts(self):
        """Ein Wert aus einer fremden Datei weit in der Zukunft würde einen roten Eintrag sonst dauerhaft verstecken."""
        self.a.meta_setzen("zutun_spaeter_z", "2200-01-01")
        self.assertEqual(len(sichtbar(self.a, [eintrag("z", "rot")], date(2033, 5, 2))), 1)

    def test_markiert_statt_weggelassen(self):
        """Ausgeblendete bleiben in der Antwort (das Band zur Sicherung fragt nach ihnen), nur markiert; die übrigen unverändert."""
        zutun.ausblenden(self.a, "sicherung-alt", "aus", date(2033, 5, 2))
        liste = [eintrag("sicherung-alt"), eintrag("b")]
        self.assertEqual(zutun.markieren(self.a, liste, date(2033, 5, 2)), [{**eintrag("sicherung-alt"), "ausgeblendet": True}, eintrag("b")])

    def test_ohne_merker_und_leer(self):
        self.assertEqual(sichtbar(self.a, [], date(2033, 5, 2)), [])
        self.assertEqual(kennungen(sichtbar(self.a, [eintrag("a"), eintrag("b", "rot")], date(2033, 5, 2))), ["a", "b"])


class SpaeterUebernahme(Geraete):
    """Alte Merker „Später“ aus dem Browser-Speicher behalten ihr Bis-Datum (update.md Befund 3): gespeichert wird min(bis, heute + SPAETER_TAGE),
    ein vergangenes Datum macht den Eintrag sofort sichtbar; ohne bis wie bisher heute + SPAETER_TAGE."""

    def test_altes_bis_bleibt(self):
        zutun.ausblenden(self.a, "x", "spaeter", date(2026, 12, 16), "2026-12-21")
        self.assertEqual(self.a.meta_mit("zutun_spaeter_"), {"zutun_spaeter_x": "2026-12-21"})
        self.assertEqual(sichtbar(self.a, [eintrag("x")], date(2026, 12, 20)), [])
        self.assertEqual(len(sichtbar(self.a, [eintrag("x")], date(2026, 12, 21))), 1)

    def test_bis_hoechstens_heute_plus_spaeter_tage(self):
        zutun.ausblenden(self.a, "x", "spaeter", date(2026, 12, 16), "2200-01-01")
        self.assertEqual(self.a.meta_mit("zutun_spaeter_"), {"zutun_spaeter_x": "2026-12-23"})

    def test_bis_ueber_jahreswechsel_und_schalttag(self):
        for heute, bis in ((date(2032, 12, 30), "2033-01-02"), (date(2032, 2, 27), "2032-02-29")):
            with self.subTest(heute=heute):
                zutun.ausblenden(self.a, "y", "spaeter", heute, bis)
                self.assertEqual(self.a.meta_mit("zutun_spaeter_")["zutun_spaeter_y"], bis)

    def test_bis_heute_oder_vergangen_sofort_sichtbar(self):
        for bis in ("2026-12-16", "2026-12-01", "1970-01-01"):
            with self.subTest(bis=bis):
                zutun.ausblenden(self.a, "z", "spaeter", date(2026, 12, 16), bis)
                self.assertEqual(len(sichtbar(self.a, [eintrag("z")], date(2026, 12, 16))), 1)

    def test_bis_als_text_geprueft(self):
        """bis nur als Text JJJJ-MM-TT von 1970 bis 2200; sonst KonfigFehler, nichts geschrieben."""
        zutun.ausblenden(self.a, "x", "spaeter", date(2026, 12, 16), "2026-12-18")
        self.assertEqual(self.a.meta_mit("zutun_spaeter_"), {"zutun_spaeter_x": "2026-12-18"})
        for bis in ("2026-13-01", "1969-12-31", "2201-01-01", "2026-12-21T00:00:00Z", "21.12.2026", "", 1, True, ["2026-12-21"], {}):
            with self.subTest(bis=bis), self.assertRaises(konfig.KonfigFehler):
                zutun.ausblenden(self.a, "w", "spaeter", date(2026, 12, 16), bis)
        self.assertNotIn("zutun_spaeter_w", self.a.meta_mit("zutun_spaeter_"))


class Pruefen(Geraete):
    """Kennung und Wahl beim Ausblenden, Werte beim Synchronisieren und Wiederherstellen (eine Regel: meta_eintrag_gueltig)."""

    def test_ungueltige_eingaben_schreiben_nichts(self):
        for kennung in ("", "../x", "X", "a b", "a_b", "x" * 61, 1, None, ["x"], {"a": 1}, True, "ä"):
            with self.subTest(kennung=kennung), self.assertRaises(konfig.KonfigFehler):
                zutun.ausblenden(self.a, kennung, "aus", date(2033, 5, 2))
        for art in ("", "AUS", "immer", None, 1, ["aus"], True):
            with self.subTest(art=art), self.assertRaises(konfig.KonfigFehler):
                zutun.ausblenden(self.a, "x", art, date(2033, 5, 2))
        self.assertEqual(self.a.meta_mit("zutun_"), {})

    def test_jede_kennung_der_karte_passt(self):
        """Jede Kennung, die zutun vergibt, lässt sich ausblenden (sonst endete „Später“ mit einer Fehlermeldung)."""
        with open(zutun.__file__, encoding="utf-8") as f:
            quelle = f.read()
        feste = re.findall(r'_eintrag\(f?"([^"]+)"', quelle)
        self.assertGreater(len(feste), 25)
        for k in [re.sub(r"\{[^}]*\}", "2033", k) for k in feste] + [zutun.LAUFENDE_UHR_ID, eintraege_pruefen.UHR_VERWORFEN, "monatsnachweis-2033-04"]:
            self.assertTrue(ZUTUN_KENNUNG.fullmatch(k), k)

    def test_schluessel_im_sync(self):
        for k in ("zutun_aus_saldo-grenze", "zutun_spaeter_monatsnachweis-2033-04", "zutun_aus_" + "x" * 60):
            self.assertTrue(SYNC_META.fullmatch(k), k)
        for k in ("zutun_aus_", "zutun_aus_../x", "zutun_aus_X", "zutun_spaeter_" + "x" * 61, "zutun_weg_x"):
            self.assertFalse(SYNC_META.fullmatch(k), k)

    def test_werte(self):
        gut = (("zutun_aus_x", "1"), ("zutun_spaeter_x", "2033-05-09"), ("zutun_spaeter_x", "1970-01-01"))
        schlecht = (("zutun_aus_x", "0"), ("zutun_aus_x", ""), ("zutun_aus_x", 1), ("zutun_spaeter_x", "2201-01-01"),
                    ("zutun_spaeter_x", "2033-5-9"), ("zutun_spaeter_x", "morgen"), ("zutun_spaeter_x", None), ("zutun_spaeter_x", "2033-05-09T00:00"))
        for k, v in gut:
            self.assertTrue(meta_eintrag_gueltig(k, v), (k, v))
            self.assertEqual(sync._wert_meta(k, {"v": v}), {"v": v})
        for k, v in schlecht:
            with self.subTest(k=k, v=v):
                self.assertFalse(meta_eintrag_gueltig(k, v))
                with self.assertRaises((ValueError, TypeError)):
                    sync._wert_meta(k, {"v": v})


if __name__ == "__main__":
    unittest.main()
