# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Anmeldedienst Z9 (Entscheidung des Entwicklers 14.12.2026 20:58): Passwort-Regeln stellt der Admin ein. Ab Werk mindestens 12 Zeichen mit Groß- und
Kleinbuchstaben, Zahl und Sonderzeichen; Wiederholungen und angehängte Zahlen sind erlaubt (keine Sperrliste, keine Musterprüfung).
Gilt beim Anlegen, Festlegen und Zurücksetzen; gespeicherte Passwörter bleiben gültig. Nur Wegwerf-Ordner und 127.0.0.1."""
import json
import os
import re
import tempfile
import unittest

from tests import test_anmeldedienst as basis
from tests.test_anmeldedienst import FORMULAR, GLEICH, TEST_RUNDEN, KleinBasis, anmeldedienst, formular

WERK_TEXT = "Mindestens 12 Zeichen, mit Groß- und Kleinbuchstaben, Zahl und Sonderzeichen."
ERLAUBT = ("Sommer-Garten1", "Sommer-Garten12", "Aaaaaaaaaa1!", "Passwort2026!", "Ärger über ß 9")
REGELN_WEG = "/anmeldedienst/admin/passwort-regeln"
SCHWACH = "nur-klein-und-ziffern-1"                     # verletzt die Regeln ab Werk (kein Großbuchstabe)
WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app", "web")


def regeln(**abweichend) -> dict:
    """Die Werksregeln mit Abweichungen."""
    return {**anmeldedienst.PASSWORT_REGELN_WERK, **abweichend}


class PruefungTest(unittest.TestCase):
    """passwort_gueltig: Vorgabe, jede Zeichenart, Länge, Meldung mit den geltenden Regeln."""

    def test_werk(self):
        self.assertEqual(anmeldedienst.PASSWORT_REGELN_WERK, {"min": 12, "gross": True, "klein": True, "zahl": True, "sonder": True})
        self.assertEqual(anmeldedienst.passwort_regeln_text(anmeldedienst.PASSWORT_REGELN_WERK), WERK_TEXT)

    def test_erlaubt_auch_wiederholung_und_angehaengte_zahl(self):
        for pw in ERLAUBT:
            with self.subTest(pw=pw):
                anmeldedienst.passwort_gueltig(pw)

    def test_jede_zeichenart_fehlt(self):
        for pw in ("sommer-garten1", "SOMMER-GARTEN1", "Sommer-Garten", "SommerGarten12", "Sommer-Gar1"):
            with self.subTest(pw=pw), self.assertRaises(anmeldedienst.Ungueltig) as fehler:
                anmeldedienst.passwort_gueltig(pw)
            self.assertEqual(str(fehler.exception), WERK_TEXT)

    def test_regeln_vom_admin(self):
        frei = regeln(min=4, gross=False, klein=False, zahl=False, sonder=False)
        anmeldedienst.passwort_gueltig("aaaa", frei)
        with self.assertRaises(anmeldedienst.Ungueltig) as fehler:
            anmeldedienst.passwort_gueltig("aaa", frei)
        self.assertEqual(str(fehler.exception), "Mindestens 4 Zeichen.")
        nur_zahl = regeln(min=8, gross=False, klein=False, sonder=False)
        anmeldedienst.passwort_gueltig("abcdefg1", nur_zahl)
        self.assertEqual(anmeldedienst.passwort_regeln_text(nur_zahl), "Mindestens 8 Zeichen, mit Zahl.")
        self.assertEqual(anmeldedienst.passwort_regeln_text(regeln(klein=False, zahl=False)), "Mindestens 12 Zeichen, mit Großbuchstaben und Sonderzeichen.")

    def test_neues_passwort_ungleich_zuerst(self):
        with self.assertRaises(anmeldedienst.Ungueltig) as fehler:
            anmeldedienst.neues_passwort("Sommer-Garten1", "Sommer-Garten2")
        self.assertEqual(str(fehler.exception), anmeldedienst.TEXT_PASSWORT_UNGLEICH)

    def test_regeln_aus_liste_mit_rueckfall(self):
        """Fehlende oder kaputte Werte gelten wie ab Werk, nie als „keine Regel“."""
        self.assertEqual(anmeldedienst.passwort_regeln({}), anmeldedienst.PASSWORT_REGELN_WERK)
        kaputt = {"passwort_regeln": {"min": 0, "gross": "nein", "klein": False, "zahl": None}}
        self.assertEqual(anmeldedienst.passwort_regeln(kaputt), regeln(klein=False))
        for falsch in ("x", [], {"min": True}, {"min": 129}, {"min": 12.0}):
            with self.subTest(falsch=falsch):
                self.assertEqual(anmeldedienst.passwort_regeln({"passwort_regeln": falsch}), anmeldedienst.PASSWORT_REGELN_WERK)

    def test_formular_zeigt_regeln(self):
        frei = regeln(min=6, sonder=False)
        for text in (anmeldedienst.neuformular(regeln=frei), anmeldedienst.zuruecksetzformular("t", regeln=frei),
                     anmeldedienst.festlegeformular({"anzeigename": "Anna"}, regeln=frei)):
            self.assertIn(anmeldedienst.passwort_regeln_text(frei), text)
            self.assertIn('minlength="6"', text)
            self.assertIn(anmeldedienst.PASSWORT_REGELN_ID, text)

    def test_regelmeldung_am_feld_passwort(self):
        text = anmeldedienst.neuformular(WERK_TEXT, "eva", "Eva")
        feld = text[text.index('id="passwort"'):].split(">", 1)[0]
        self.assertIn('aria-invalid="true"', feld)
        self.assertIn("autofocus", feld)


class BefehlTest(unittest.TestCase):
    """person_anlegen und passwort_setzen nutzen die Regeln der Liste; ein schon gespeichertes Passwort bleibt gültig."""

    def setUp(self):
        """Wegwerf-Liste."""
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.liste = os.path.join(self.tmp.name, anmeldedienst.PERSONEN_DATEI)

    def test_anlegen_und_setzen(self):
        with self.assertRaises(anmeldedienst.Ungueltig):
            anmeldedienst.person_anlegen(self.liste, "anna", os.path.join(self.tmp.name, "a"), "geheim-123", runden=TEST_RUNDEN)
        kennung = anmeldedienst.person_anlegen(self.liste, "anna", os.path.join(self.tmp.name, "a"), "Sommer-Garten1", runden=TEST_RUNDEN)["kennung"]
        with self.assertRaises(anmeldedienst.Ungueltig):
            anmeldedienst.passwort_setzen(self.liste, kennung, "kurz", runden=TEST_RUNDEN)
        anmeldedienst._liste_aendern(self.liste, lambda l: l.update(passwort_regeln=regeln(min=4, gross=False, sonder=False)))
        anmeldedienst.passwort_setzen(self.liste, kennung, "kurz1", runden=TEST_RUNDEN)

    def test_bestehendes_passwort_bleibt_gueltig(self):
        alt = anmeldedienst.passwort_hash("geheim-123", TEST_RUNDEN)
        person = anmeldedienst.person_anlegen(self.liste, "anna", os.path.join(self.tmp.name, "a"), alt, runden=TEST_RUNDEN)
        self.assertTrue(anmeldedienst.passwort_pruefen(person, "geheim-123"))


class VerwaltungTest(KleinBasis):
    """Admin stellt die Regeln ein: nur Admins, JSON, eigene Seite, Werte geprüft; /neu und Festlegen halten sich daran; altes Passwort meldet an."""
    post, personen, eintrag = basis.AdminTest.post, basis.AdminTest.personen, basis.AdminTest.eintrag     # nur die Hilfen, nicht die Tests von AdminTest

    def test_admin_stellt_ein(self):
        self.starten("anna", "ben")
        a, b = self.anmelden("anna"), self.anmelden("ben")
        self.assertEqual(self.personen(a)["passwort_regeln"], anmeldedienst.PASSWORT_REGELN_WERK)
        frei = regeln(min=4, gross=False, klein=True, zahl=False, sonder=False)
        self.assertEqual(self.post(b, REGELN_WEG, frei)[0], 403)
        self.assertEqual(self.anfrage("POST", REGELN_WEG, frei, GLEICH)[0], 401)
        self.assertEqual(self.anfrage("POST", REGELN_WEG, formular(**frei), {**GLEICH, "Content-Type": FORMULAR}, a)[0], 415)
        self.assertEqual(self.post(a, REGELN_WEG, frei, {"Sec-Fetch-Site": "cross-site"})[0], 403)
        for falsch in ({"min": 0}, {"min": 129}, {"min": "12"}, {"min": True}, {"min": 12.0}, {"gross": "ja"}, {"sonder": None}):
            with self.subTest(falsch=falsch):
                self.assertEqual(self.post(a, REGELN_WEG, {**frei, **falsch})[0], 400)
        self.assertEqual(self.post(a, REGELN_WEG, {**frei, "min": 0})[1], {"fehler": "Die Mindestlänge braucht eine ganze Zahl von 1 bis 128."})
        self.assertEqual(self.personen(a)["passwort_regeln"], anmeldedienst.PASSWORT_REGELN_WERK)
        self.assertEqual(self.post(a, REGELN_WEG, frei)[:2], (200, {"ok": True, "passwort_regeln": frei}))
        self.assertEqual(self.personen(a)["passwort_regeln"], frei)
        self.assertIn(b"Mindestens 4 Zeichen, mit Kleinbuchstaben.", self.anfrage("GET", "/neu")[2])
        self.assertEqual(self.anfrage("POST", "/neu", {"benutzer": "eva", "passwort": "abcd", "passwort2": "abcd"}, GLEICH)[0], 200)
        self.assertIsNotNone(self.anmelden("anna"))                                     # gespeicherte Passwörter gelten weiter

    def test_hoechste_mindestlaenge_bleibt_nutzbar(self):
        """Mindestlänge 128: ein Passwort mit 128 Zeichen samt Umlauten geht als Formular durch, die Person meldet sich an (keine Grenze sperrt alle aus)."""
        self.starten("anna")
        a = self.anmelden("anna")
        self.assertEqual(self.post(a, REGELN_WEG, regeln(min=anmeldedienst.PASSWORT_LAENGE_MAX))[0], 200)
        pw = ("Ää-Öß1" * 22)[:anmeldedienst.PASSWORT_LAENGE_MAX]
        self.assertEqual(len(pw), 128)
        status, _, text = self.anfrage("POST", "/neu", formular(benutzer="eva", passwort=pw, passwort2=pw), {**GLEICH, "Content-Type": FORMULAR})
        self.assertIn(status, (200, 303), text[:300])
        self.assertIsNotNone(self.anmelden("eva", pw))

    def test_neu_lehnt_nach_werk_ab(self):
        self.starten("anna")
        status, _, text = self.anfrage("POST", "/neu", formular(benutzer="eva", passwort="geheim-1234", passwort2="geheim-1234"),
                                       {**GLEICH, "Content-Type": FORMULAR})
        self.assertEqual(status, 400)
        self.assertIn(WERK_TEXT, text.decode())
        self.assertIsNone(self.eintrag("eva"))
        self.assertIn(WERK_TEXT.encode(), self.anfrage("GET", "/neu")[2])

    def test_festlegen_mit_einmal_code(self):
        code, einmal_hash = anmeldedienst.einmal_code()
        self.starten(("dora", {"passwort": None, "einmal_hash": einmal_hash}))
        status, _, text = self.anfrage("POST", "/anmelden", formular(kennung=self.ids["dora"], passwort=SCHWACH, passwort2=SCHWACH, code=code),
                                       {**GLEICH, "Content-Type": FORMULAR})
        self.assertEqual(status, 400)
        self.assertIn(WERK_TEXT, text.decode())
        self.assertTrue(anmeldedienst.personen_lesen(self.liste)[0].get("passwort_offen"))



class OberflaecheTest(unittest.TestCase):
    """Verwaltung in der App: Abschnitt „Passwort-Regeln“ mit denselben Werten ab Werk und derselben Grenze wie der Anmeldedienst; Klick-Aktion registriert."""

    def lesen(self, name: str) -> str:
        """Eine Datei der Oberfläche als Text."""
        with open(os.path.join(WEB, name), encoding="utf-8") as f:
            return f.read()

    def test_werte_wie_im_anmeldedienst(self):
        g = self.lesen(os.path.join("seiten", "einstellungen_geraete.js"))
        werk = re.search(r"const PW_REGELN_WERK = (\{[^}]*\});", g)[1]
        self.assertEqual(json.loads(re.sub(r"(\w+):", lambda m: f'"{m[1]}":', werk)), anmeldedienst.PASSWORT_REGELN_WERK)
        self.assertIn(f"const PW_LAENGE_MAX = {anmeldedienst.PASSWORT_LAENGE_MAX};", g)
        self.assertIn('adminSenden("anmeldedienst/admin/passwort-regeln", regeln,', g)
        self.assertIn("${passwortRegeln(d.passwort_regeln)}", g)
        self.assertIn("adminPasswortRegeln,", self.lesen("anlauf.js"))

    def test_leeres_laengenfeld_wird_nicht_zu_null(self):
        """Ein geleertes Feld „Mindestlänge“ geht als "" an den Dienst (der es ablehnt), nicht als 0 wie bei Number()."""
        g = self.lesen(os.path.join("seiten", "einstellungen_geraete.js"))
        self.assertIn('min: zahlFeld("#ad-pw-min")', g)
        self.assertNotIn('Number($("#ad-pw-min")', g)

    def test_beschriftungen_richtiges_deutsch(self):
        """Je Zeichenart ein vollständiger Satz, damit Artikel und Nomen passen („Mindestens eine Zahl“, nicht „ein Zahl“)."""
        g = self.lesen(os.path.join("seiten", "einstellungen_geraete.js"))
        for text in ("Mindestens ein Großbuchstabe", "Mindestens ein Kleinbuchstabe", "Mindestens eine Zahl", "Mindestens ein Sonderzeichen"):
            self.assertIn(f'"{text}"', g)
        self.assertNotIn("Mindestens ein ${name}", g)


if __name__ == "__main__":
    unittest.main()
