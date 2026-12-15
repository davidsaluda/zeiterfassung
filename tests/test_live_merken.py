# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Tempo-Verbesserung A (15.12.2026): Der Zuwachs der laufenden Uhr (stempel._zuwachs, je Gehen-Minute eine Tagesrechnung) wird gemerkt, bis
die Datenbank geschrieben wird oder sich die Regeln ändern. Geprüft: Ein zweiter Aufruf rechnet nicht neu, der gemerkte Wert ist genau der der
alten Rechnung (viele Beginn-Zeiten, Pausenregeln, Kappzeit ab 20:00, Tagesgrenze, Herbst-Umstellung, Mitternacht), und Schreiben oder eine
Regeländerung machen ihn ungültig."""
import os
import sys
import unittest
from datetime import date, datetime
from unittest import mock

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
sys.path.insert(0, os.path.join(HIER, "..", "app"))
from daten import konfig, stempel  # noqa: E402
from kern import regeln  # noqa: E402
from tests.vorlage import standard_db  # noqa: E402

MITTWOCH = date(2026, 12, 2)                               # Soll-Tag nach regeln.KAPPZEIT_AB
HERBST = date(2026, 10, 25)                                # doppelte Stunde 02:00–03:00, vor regeln.KAPPZEIT_AB
HERBST_KAPPZEIT = date(2027, 10, 31)                       # doppelte Stunde mit Regelarbeitszeit und Tagesgrenze
BEGINNE = ("00:00", "05:30", "06:00", "07:15", "11:59", "13:00", "17:45", "19:59", "20:00", "23:30", "23:59")
ACHT_STUNDEN = 480


def alt_zuwachs(db, b: datetime, art: str) -> tuple:
    """Die Rechnung von stempel._zuwachs vor dem Merken, wörtlich: der Vergleichswert."""
    tag = b.date()
    alt = stempel._tag_von(db, tag)
    bisher, frei = stempel._bisher(db, alt), bool(alt and alt.freigabe)
    gebucht = alt.ho + alt.dst if alt else 0
    k, achse = stempel._achse(tag, b), stempel.achse_von(tag)
    ende = stempel._letztes_gehen(tag, k)
    belegt = stempel._gebucht_um(db, tag)
    return [sum(e[4] for e in regeln.tag_rechnen(bisher + stempel._laufend(belegt, art, k, g), tag, frei, achse)[0]) - gebucht
            for g in range(k, ende + 1)], gebucht


class LiveMerken(unittest.TestCase):
    """stempel._zuwachs über db._merken: gleich wie vorher, einmal gerechnet je Datenstand und Regelstand."""

    def setUp(self):
        """Frische Prüf-Datenbank mit Standardprofil."""
        self.db = standard_db(self)

    def uhr(self, tag: date, beginn: str, art: str = "ho") -> datetime:
        """Startet die Uhr am tag um beginn und gibt den gespeicherten Beginn zurück."""
        stempel.start(self.db, art, datetime.fromisoformat(f"{tag}T{beginn}"), beginn)
        return self.db.stempel_lesen()["start"]

    def gleich_alt(self, b: datetime, art: str = "ho") -> None:
        """Gemerkter Zuwachs (zweiter Aufruf) ist genau der der alten Rechnung."""
        stempel._zuwachs(self.db, b, art)
        self.assertEqual(stempel._zuwachs(self.db, b, art), alt_zuwachs(self.db, b, art), f"Beginn {b}")

    def zaehle_tag_rechnen(self, aufruf) -> int:
        """Wie oft aufruf() regeln.tag_rechnen ruft."""
        with mock.patch.object(regeln, "tag_rechnen", wraps=regeln.tag_rechnen) as m:
            aufruf()
        return m.call_count

    def test_zweiter_aufruf_rechnet_nicht_neu(self):
        """status und tagesziel nach dem ersten status: keine Tagesrechnung je Gehen-Minute mehr."""
        self.uhr(MITTWOCH, "08:00")
        jetzt = datetime(2026, 12, 2, 9, 0)
        self.db._geaendert()                               # start antwortet schon mit dem Zustand: Zwischenspeicher leer wie nach einem Schreiben
        self.assertGreater(self.zaehle_tag_rechnen(lambda: stempel.status(self.db, jetzt)), 100)
        self.assertEqual(self.zaehle_tag_rechnen(lambda: (stempel.status(self.db, jetzt), stempel.tagesziel(self.db, jetzt, MITTWOCH))), 0)

    def test_viele_beginne_wie_vorher(self):
        """Beginn-Zeiten über den ganzen Tag (vor und nach der Regelarbeitszeit, an der Kappzeit 20:00, letzte Minute), HO und Büro."""
        for beginn in BEGINNE:
            for art in ("ho", "dst"):
                with self.subTest(beginn=beginn, art=art):
                    self.db.stempel_loeschen()
                    self.gleich_alt(self.uhr(MITTWOCH, beginn, art), art)

    def test_mit_eintraegen_freigabe_und_pausenregel(self):
        """Eintrag am Morgen (Pflichtpause rückwärts, Tagesgrenze 10 h), mit Freigabe und mit anderer Pausenregel."""
        self.db.tag_setzen(MITTWOCH, 300, 0, "", "", kommen=360, gehen=660)
        self.gleich_alt(self.uhr(MITTWOCH, "12:00"))
        self.db.stempel_loeschen()
        self.db.tag_setzen(MITTWOCH, 300, 0, "", "", freigabe=1, kommen=360, gehen=660)
        self.gleich_alt(self.uhr(MITTWOCH, "12:00"))
        konfig.setzen({"pausen": [[240, 15], [360, 30], [540, 45]], "tagesgrenze_min": 480})
        self.gleich_alt(self.db.stempel_lesen()["start"])

    def test_herbst_umstellung(self):
        """Uhr über und in der doppelten Stunde (Achse mit echten Minuten, stempel._achse)."""
        for tag in (HERBST, HERBST_KAPPZEIT):
            for beginn in ("01:30", "02:30", "03:00", "05:59"):
                with self.subTest(tag=tag, beginn=beginn):
                    self.db.stempel_loeschen()
                    self.gleich_alt(self.uhr(tag, beginn))

    def test_mitternacht(self):
        """Mit Regel „über Mitternacht stempeln“ reicht das letzte Gehen in den Tag danach."""
        konfig.setzen({konfig.MITTERNACHT_REGEL: True})
        self.gleich_alt(self.uhr(MITTWOCH, "22:00"))

    def test_schreiben_macht_ungueltig(self):
        """Ein neuer Eintrag am Tag der Uhr ändert den Zuwachs; der gemerkte alte Wert gilt danach nicht mehr."""
        b = self.uhr(MITTWOCH, "12:00")
        vorher = stempel._zuwachs(self.db, b, "ho")
        self.db.tag_setzen(MITTWOCH, 300, 0, "", "", kommen=360, gehen=660)
        nachher = stempel._zuwachs(self.db, b, "ho")
        self.assertNotEqual(vorher, nachher)
        self.assertEqual(nachher, alt_zuwachs(self.db, b, "ho"))

    def test_synchronisieren_macht_ungueltig(self):
        """Ein Eintrag, der per Synchronisieren (Db.saetze_schreiben) kommt, macht den gemerkten Wert ebenso ungültig (Prüfer-Hinweis 15.12.)."""
        anderes = standard_db(self)
        anderes.tag_setzen(MITTWOCH, 300, 0, "", "", kommen=360, gehen=660)
        b = self.uhr(MITTWOCH, "12:00")
        vorher = stempel._zuwachs(self.db, b, "ho")
        self.db.saetze_schreiben({s: w for s, w in anderes.saetze().items() if s[0] == "tag"})
        nachher = stempel._zuwachs(self.db, b, "ho")
        self.assertNotEqual(vorher, nachher)
        self.assertEqual(nachher, alt_zuwachs(self.db, b, "ho"))

    def test_regelaenderung_macht_ungueltig(self):
        """Andere Regeln ohne Schreiben (eigener Regelstand der Vorschau) rechnen neu und lassen den Wert des Prozesses unberührt."""
        b = self.uhr(MITTWOCH, "08:00")
        prozess = stempel._zuwachs(self.db, b, "ho")
        with konfig.eigener_stand(kopie=True):
            konfig.setzen({"tagesgrenze_min": 300})
            vorschau = stempel._zuwachs(self.db, b, "ho")
            self.assertEqual(vorschau, alt_zuwachs(self.db, b, "ho"))
        self.assertNotEqual(prozess, vorschau)
        self.assertEqual(stempel._zuwachs(self.db, b, "ho"), prozess)

    def test_kopie_schuetzt_gemerkten_wert(self):
        """Wer die zurückgegebene Liste ändert, ändert nicht den gemerkten Wert."""
        b = self.uhr(MITTWOCH, "08:00")
        stempel._zuwachs(self.db, b, "ho")[0].append(-1)
        self.assertEqual(stempel._zuwachs(self.db, b, "ho"), alt_zuwachs(self.db, b, "ho"))


if __name__ == "__main__":
    unittest.main()
