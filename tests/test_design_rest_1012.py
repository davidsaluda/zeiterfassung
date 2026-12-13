# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Befunde aus dem vollen Design-Lauf 10.12.2026 (Stile und Rückfrage-Titel); das Bild selbst prüft der Design-Lauf."""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_gegen_ze_design_grund_0912 import SYSTEMFARBE, lesen, media_bloecke, regeln, selektoren, stil, wert  # noqa: E402


def block(muster: str) -> list:
    """Regeln (Selektoren, Inhalt) aller @media-Blöcke mit dieser Bedingung."""
    return [(selektoren(s), b) for _, s, b in regeln("".join(media_bloecke(stil(), muster)))]


def funktion(datei: str, kopf: str) -> str:
    """Quelltext einer JavaScript-Funktion bis zur nächsten Funktion auf oberster Ebene."""
    js = lesen(datei)
    start = js.index(kopf)
    ende = re.search(r"\n(?:async )?function |\nconst ", js[start + 1:])
    return js[start:start + 1 + ende.start()] if ende else js[start:]


class Befunde(unittest.TestCase):
    """Je Befund die Ursache im Stil oder im Titel der Rückfrage."""

    def test_laufende_uhr_mit_abstand_zum_kartenrand(self):
        """Handy: Die Karte hat keinen Innenrand; steht die laufende Uhr als erste Zeile, stieß ihr Knopf oben an (1 px)."""
        self.assertIn("#tag-laufend:first-child>button.tag{margin-top:var(--a-1)}", stil())

    def test_legende_alter_tag_bricht_um(self):
        """Schrift 200 % bei 375 px: „zählt nicht: <Grund>“ ragte 31 px aus der Karte; der lange Eintrag darf umbrechen."""
        inhalt = "".join(b for s, b in [(selektoren(s), b) for _, s, b in regeln(stil())] if ".legende>span:has(>b)" in [x.strip() for x in s])
        self.assertEqual(wert(inhalt, "white-space"), "normal")
        self.assertEqual(wert(inhalt, "max-width"), "100%")

    def test_rueckfragen_ohne_iso_datum_im_titel(self):
        """Der Titel der Rückfrage füllt den Blattkopf: Datum deutsch, Dateiname nicht im Titel (er brach in „2026-11- | 18“ um)."""
        korb = funktion("seiten/einstellungen_geraete.js", "async function adminPapierkorbLeeren(")
        self.assertIn("korbDatum(datum)", korb)
        self.assertNotIn("${name} endgültig", korb)
        self.assertIn("frage(`Person aus dem Papierkorb endgültig löschen?\\n\\nGelöscht am ${korbDatum(datum)}.", korb)   # kurzer Titel: vier Zeilen ragten unter den Blattkopf
        self.assertIn('kl("adminPapierkorbLeeren", k.name, k.datum)', lesen("seiten/einstellungen_geraete.js"))
        titel = re.search(r"frage\(`([^`]*?)\\n\\n", funktion("seiten/sicherung.js", "async function wiederherstellen(")).group(1)
        self.assertNotIn("datei.name", titel)
        self.assertEqual(titel, "Alle Einträge und Einstellungen ersetzen?")   # höchstens zwei Zeilen: länger rollte der Text darunter unter den festen Blattkopf

    def test_datum_im_dateinamen_bricht_nicht_um(self):
        """Schrift 200 %: Der Dateiname unter dem Titel brach in „2026-11- | 18“ um; Bindestriche zwischen Ziffern sind geschützt (U+2011)."""
        js = lesen("seiten/sicherung.js")
        self.assertIn('const dateiNameAmStueck = name => String(name).replace(/(\\d)-(?=\\d)/g, "$1\\u2011");', lesen("grundlage.js"))   # auch für den Papierkorb der Personen
        self.assertEqual(js.count("Datei: „${dateiNameAmStueck(datei.name)}“"), 2)

    def test_name_im_papierkorb_der_personen_bricht_nicht_um(self):
        """Pflege 12.12.2026: Die Liste im Papierkorb der Personen zeigt Namen wie „2026-11-18_1200_c3“; bei 200 % Schrift brach er in
        „2026-11- | 18“ um (Ausnahme in ERLAUBT, gemessen mit --ohne-ausnahme). Wie in der Rückfrage sind die Bindestriche geschützt."""
        zeile = next(z for z in lesen("seiten/einstellungen_geraete.js").splitlines() if "const korb = (d.papierkorb" in z)
        self.assertIn("${esc(dateiNameAmStueck(k.name))}", zeile)

    def test_blattkopf_im_druck_nicht_fest(self):
        """Druck: Ein fester (sticky) Blattkopf stand auf jeder Seite über dem Inhalt."""
        inhalt = "".join(b for s, b in block(r"print$") if "#blatt .blatt-kopf" in [x.strip() for x in s])
        self.assertTrue(wert(inhalt, "position") and wert(inhalt, "position").startswith("static"), inhalt)

    def test_gewaehlter_plantag_im_kontrastmodus_sichtbar(self):
        """Kontrastmodus: Die Fläche gewählter Tage fällt weg, nur der Fettdruck blieb; sie bekommen einen Umriss in Highlight."""
        inhalt = "".join(b for s, b in block(r"forced-colors:active") if ".plan-raster button.gewaehlt:not(.kein-werktag)" in [x.strip() for x in s])
        self.assertTrue(SYSTEMFARBE.search(wert(inhalt, "outline") or ""), inhalt)
        self.assertIn("Highlight", wert(inhalt, "outline"))


if __name__ == "__main__":
    unittest.main()
