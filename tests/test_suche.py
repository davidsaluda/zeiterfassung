# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Suche nach Tagen (Auftrag A6, 25.11.2026, kern/suche.py): Text in der Anmerkung, Art, Ort und Zeitraum; Treffer neueste zuerst.
Nur Wegwerf-Datenbanken, nie die echte. Grenzfälle: Jahreswechsel, Schaltjahr, 0 Minuten, Tag über Mitternacht, Elternzeit, HO und Büro an einem Tag."""
import unicodedata
import unittest
from datetime import date

from kern import suche
from kern.regeln import ELTERNZEIT
from tests.vorlage import frisch  # noqa: E402

VON, BIS = date(2025, 1, 1), date(2028, 12, 31)


def finden(db, text="", arten=(), ort="", von=VON, bis=BIS, zeitformat="hhmm"):
    """suche.suchen über alle Tage der Datenbank mit Vorgaben für die nicht genannten Kriterien."""
    return suche.suchen(db.tage_alle(), text=text, arten=arten, ort=ort, von=von, bis=bis, zeitformat=zeitformat)


def daten(ergebnis):
    """Daten der Treffer in Reihenfolge."""
    return [t["datum"] for t in ergebnis["treffer"]]


class Suche(unittest.TestCase):
    """Prüft die Suche über Tage: Text, Zeitraum über den Jahreswechsel, Schalttag, Art, Ort, Mitternacht und 0 Minuten."""
    def setUp(self):
        """Legt Tage mit Notizen an, darunter Jahreswechsel, 0 Minuten, Mitternacht, Schalttag und Elternzeit."""
        self.db = frisch()
        s = self.db.tag_setzen
        s(date(2025, 12, 31), 480, 0, "", "Arzttermin am Morgen")
        s(date(2026, 1, 1), 0, 0, "urlaub", "")
        s(date(2026, 1, 2), 240, 240, "", "Teamtreffen im Büro")
        s(date(2026, 1, 5), 0, 0, "", "nur eine Notiz")                                   # 0 Minuten, nur Anmerkung
        s(date(2026, 1, 6), 240, 0, "", "Nachtschicht", kommen=22 * 60, gehen=26 * 60)    # über Mitternacht, zählt am Tag des Kommens
        s(date(2028, 2, 29), 0, 450, "", "Schalttag")
        s(date(2026, 3, 2), 0, 0, ELTERNZEIT, "")

    def test_text_ohne_gross_und_klein_neueste_zuerst(self):
        self.assertEqual(daten(finden(self.db, "ARZT")), ["2025-12-31"])
        self.assertEqual(daten(finden(self.db, "t")), ["2028-02-29", "2026-01-06", "2026-01-05", "2026-01-02", "2025-12-31"])

    def test_ohne_kriterien_alle_tage_im_zeitraum(self):
        self.assertEqual(finden(self.db)["anzahl"], 7)

    def test_zeitraum_ueber_den_jahreswechsel_mit_beiden_grenzen(self):
        self.assertEqual(daten(finden(self.db, von=date(2025, 12, 31), bis=date(2026, 1, 1))), ["2026-01-01", "2025-12-31"])

    def test_schalttag(self):
        self.assertEqual(daten(finden(self.db, von=date(2028, 2, 29), bis=date(2028, 2, 29))), ["2028-02-29"])
        self.assertEqual(daten(finden(self.db, von=date(2028, 3, 1), bis=date(2028, 12, 31))), [])

    def test_art_und_arbeitstag(self):
        self.assertEqual(daten(finden(self.db, arten=("urlaub", ELTERNZEIT))), ["2026-03-02", "2026-01-01"])
        self.assertEqual(len(daten(finden(self.db, arten=(suche.ARBEITSTAG,)))), 5)

    def test_ort_ho_und_buero_an_einem_tag_ist_buero(self):
        """Zählregel: ein Tag mit HO und Büro zählt als Büro-Tag, auch in der Suche."""
        self.assertEqual(daten(finden(self.db, ort="ho")), ["2026-01-06", "2025-12-31"])
        self.assertEqual(daten(finden(self.db, ort="dst")), ["2028-02-29", "2026-01-02"])

    def test_zeile_mit_gesamtzeit_und_ort(self):
        t = finden(self.db, "team")["treffer"][0]
        self.assertEqual((t["datum_text"], t["ho"], t["dst"], t["gesamt"], t["art"]), ("Fr 02.01.2026", "04:00", "04:00", "08:00", ""))
        self.assertEqual(finden(self.db, "team", zeitformat="dezimal")["treffer"][0]["gesamt"], "8,00")
        self.assertEqual(t["gesamt_min"], 480)

    def test_mitternacht_zaehlt_die_arbeitszeit(self):
        self.assertEqual(finden(self.db, "nacht")["treffer"][0]["gesamt"], "04:00")

    def test_null_minuten_ohne_gesamtzeit(self):
        t = finden(self.db, "notiz")["treffer"][0]
        self.assertEqual((t["gesamt"], t["ho"], t["dst"], t["gesamt_min"]), ("", "", "", 0))
        self.assertEqual(finden(self.db, arten=("urlaub",))["treffer"][0]["art"], "urlaub")

    def test_ausschnitt_um_den_treffer(self):
        notiz = "a" * 150 + " Zahnarzt " + "b" * 140
        self.db.tag_setzen(date(2026, 2, 3), 60, 0, "", notiz)
        aus = finden(self.db, "zahnarzt")["treffer"][0]["notiz"]
        self.assertIn("Zahnarzt", aus)
        self.assertTrue(aus.startswith(suche.AUSLASSUNG) and aus.endswith(suche.AUSLASSUNG))
        self.assertLessEqual(len(aus), suche.AUSSCHNITT_LAENGE + 2 * len(suche.AUSLASSUNG))
        self.assertEqual(finden(self.db, "arzttermin")["treffer"][0]["notiz"], "Arzttermin am Morgen")   # kurz: ganz

    def test_ausschnitt_mit_vielen_scharfen_s_vor_dem_treffer(self):
        """casefold macht aus „ß“ zwei Zeichen; der Ausschnitt muss trotzdem den Treffer zeigen."""
        aus = suche.ausschnitt("Maß " * 45 + "Termin" + " x" * 100, "termin")
        self.assertIn("Termin", aus)

    def test_umlaute_in_zerlegter_schreibweise(self):
        """Notiz in NFD („u“ + Trema, etwa von macOS) findet die Eingabe in NFC und umgekehrt."""
        nfd = unicodedata.normalize("NFD", "Termin bei Müller")
        self.db.tag_setzen(date(2026, 2, 4), 60, 0, "", nfd)
        self.assertEqual(daten(finden(self.db, "Müller")), ["2026-02-04"])
        self.assertEqual(daten(finden(self.db, unicodedata.normalize("NFD", "MÜLLER"))), ["2026-02-04"])

    def test_hoechstens_treffer_max_mit_hinweis(self):
        db = frisch()
        for i in range(suche.TREFFER_MAX + 1):
            db.tag_setzen(date.fromordinal(date(2026, 1, 1).toordinal() + i), 60, 0, "", "")
        e = suche.suchen(db.tage_alle(), text="", arten=(), ort="", von=date(2026, 1, 1), bis=date(2027, 12, 31), zeitformat="hhmm")
        self.assertEqual((len(e["treffer"]), e["anzahl"], e["mehr"]), (suche.TREFFER_MAX, suche.TREFFER_MAX + 1, True))
        self.assertFalse(finden(self.db)["mehr"])


if __name__ == "__main__":
    unittest.main()
