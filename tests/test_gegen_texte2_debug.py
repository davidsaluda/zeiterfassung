# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zu Debugging 29.11.2026, Team Texte2 (unabhängig vom Team geschrieben, nur Tests).
Geprüft wird das Verhalten über HTTP (Meldungen des Dienstes, Schutz der Schreibwege, kein Echo der Eingabe) und der Wortlaut in der ganzen App,
nicht nur in den Dateien, die das Team geändert hat: „Sync-Datei“, „Kommen um … gebucht“, „Windows-App“, „(0 Std.)“, „löschen“/„entfernen“."""
import ast
import http.client
import json
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import webtext  # noqa: E402
from test_texte_debug import code, texte  # noqa: E402
import test_altstand  # noqa: E402
from daten import sicherung  # noqa: E402
from routen import routen_einstellungen, routen_sync  # noqa: E402
from tests import vorlage  # noqa: E402

APP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app")
ALT_SYNC = "Synchronisierungsdatei"
ALT_RECHNER = re.compile(r"Desktop-App|Desktop-Fassung|Rechner \(Windows\)|Handy und Desktop|Desktop- und Android")
BOESER_NAME = "<img src=x onerror=alert(1)>.txt"           # darf in keiner Antwort wieder auftauchen


def alle_python_texte() -> list:
    """(Datei, Text) aller Zeichenketten der App in Python, ohne Docstrings: das, was als Meldung oder Konstante nach außen gehen kann."""
    funde = []
    for wurzel, _, dateien in os.walk(APP):
        for name in dateien:
            if not name.endswith(".py"):
                continue
            pfad = os.path.join(wurzel, name)
            with open(pfad, encoding="utf-8") as f:
                baum = ast.parse(f.read())
            doku = {id(k.body[0].value) for k in ast.walk(baum)
                    if isinstance(k, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and k.body
                    and isinstance(k.body[0], ast.Expr) and isinstance(k.body[0].value, ast.Constant)}
            funde += [(os.path.relpath(pfad, APP), k.value) for k in ast.walk(baum)
                      if isinstance(k, ast.Constant) and isinstance(k.value, str) and id(k) not in doku]
    return funde


def sichtbare_js_texte() -> list:
    """Alle Texte der Oberfläche in Anführungszeichen oder Vorlagen, mit der Hilfe, ohne Kommentare."""
    return texte("\n".join(webtext.lesen(n) for n in webtext.skripte()))


class MitDienst(unittest.TestCase):
    """Je Test ein eigener Dienst mit leerer Datenbank im Temp-Ordner (nie die echte Datenbank)."""

    def setUp(self):
        """Startet einen Server mit leerer Datenbank in einem Temp-Ordner und stoppt ihn nach dem Test."""
        vorlage.server_starten(self)

    def senden(self, methode, pfad, daten=None, kopf=None) -> tuple:
        """Anfrage an den Dienst; Rückgabe (Status, Antwort als Text). kopf ersetzt den JSON-Kopf der eigenen Seite."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request(methode, pfad, body=json.dumps(daten).encode() if daten is not None else None,
                      headers={"Content-Type": "application/json"} if kopf is None else kopf)
            r = c.getresponse()
            return r.status, r.read().decode("utf-8")
        finally:
            c.close()

    def js(self, methode, pfad, daten=None, kopf=None) -> tuple:
        """Wie senden, die Antwort als Objekt."""
        s, t = self.senden(methode, pfad, daten, kopf)
        return s, json.loads(t)


class KommenGebuchtUeberHttp(MitDienst):
    """POST /api/stempel „start“: die Meldung heißt „Kommen um hh:mm Uhr gebucht · Ort.“, auch an den Rändern des Tages."""

    def test_kommen_um_2359_kurz_vor_mitternacht(self):
        s, r = self.js("POST", "/api/stempel", {"aktion": "start", "art": "ho", "beginn": "23:59"})
        if s == 400:                                        # 23:59 liegt noch in der Zukunft: Uhrzeit ab jetzt ist nicht erlaubt, dann den Tagesbeginn nehmen
            s, r = self.js("POST", "/api/stempel", {"aktion": "start", "art": "ho", "beginn": "00:00"})
        self.assertEqual(s, 200, r)
        self.assertRegex(r["rueckgaengig"]["text"], r"^Kommen um (23:5\d|00:00) Uhr gebucht · Homeoffice\.$")   # bis ZUKUNFT_TOLERANZ vor 23:59 gilt die Minute von jetzt

    def test_kommen_buero_um_0000_keine_alten_woerter(self):
        s, t = self.senden("POST", "/api/stempel", {"aktion": "start", "art": "dst", "beginn": "00:00"})
        self.assertEqual(s, 200, t)
        self.assertIn("Kommen um 00:00 Uhr gebucht · Büro.", json.loads(t)["rueckgaengig"]["text"])
        self.assertNotIn("Eingebucht", t)
        self.assertNotIn("einbuchen", t)

    def test_ohne_json_kopf_keine_buchung(self):
        s, r = self.js("POST", "/api/stempel", {"aktion": "start", "art": "ho", "beginn": "00:00"}, kopf={"Content-Type": "text/plain"})
        self.assertEqual(s, 415)
        self.assertIsNone(self.db.stempel_lesen())

    def test_fremde_seite_keine_buchung(self):
        kopf = {"Content-Type": "application/json", "Origin": "http://fremd.example"}
        s, r = self.js("POST", "/api/stempel", {"aktion": "start", "art": "ho", "beginn": "00:00"}, kopf=kopf)
        self.assertEqual(s, 403)
        self.assertIsNone(self.db.stempel_lesen())

    def test_fremde_seite_per_sec_fetch_site_keine_buchung(self):
        kopf = {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"}
        self.assertEqual(self.js("POST", "/api/stempel", {"aktion": "start", "art": "ho", "beginn": "00:00"}, kopf=kopf)[0], 403)
        self.assertIsNone(self.db.stempel_lesen())

    def test_ungueltiger_beginn_ohne_echo(self):
        s, t = self.senden("POST", "/api/stempel", {"aktion": "start", "art": "ho", "beginn": BOESER_NAME})
        self.assertEqual(s, 400)
        self.assertNotIn("onerror", t)
        self.assertIsNone(self.db.stempel_lesen())


class SyncDateiUeberHttp(MitDienst):
    """Meldungen der Sync-Routen sagen „Sync-Datei“ und „Windows-App“ und geben die Eingabe nicht zurück."""

    def test_einlesen_falscher_name_sagt_sync_datei_ohne_echo(self):
        with mock.patch.dict(os.environ, HO_PLATTFORM="browser"):
            s, t = self.senden("POST", "/api/abgleich/einlesen", {"name": BOESER_NAME, "daten": ""})
        self.assertEqual(s, 400, t)
        fehler = json.loads(t)["fehler"]
        self.assertIn("Sync-Datei", fehler)
        self.assertNotIn(ALT_SYNC, fehler)
        self.assertNotIn("onerror", t)

    def test_einlesen_ohne_json_kopf_abgelehnt(self):
        with mock.patch.dict(os.environ, HO_PLATTFORM="browser"):
            s, _ = self.senden("POST", "/api/abgleich/einlesen", {"name": "abgleich-0123456789abcdef.zsich", "daten": ""},
                               kopf={"Content-Type": "text/plain"})
        self.assertEqual(s, 415)

    def test_koppeln_auf_dem_server_nennt_windows_app(self):
        with mock.patch.dict(os.environ, HO_PLATTFORM="server"):
            s, r = self.js("POST", "/api/abgleich/koppeln", {})
        self.assertEqual(s, 400, r)
        self.assertEqual(r["fehler"], "Die Kopplung per Code gibt es nur in der Windows-App und in den Handy-Apps")

    def test_server_adresse_auf_dem_server_nennt_windows_app_ohne_echo(self):
        with mock.patch.dict(os.environ, HO_PLATTFORM="server"):
            s, t = self.senden("PUT", "/api/abgleich", {"server": BOESER_NAME})
        self.assertEqual(s, 400, t)
        self.assertIn("Windows-App", json.loads(t)["fehler"])
        self.assertIsNone(ALT_RECHNER.search(t))
        self.assertNotIn("onerror", t)

    def test_freigabe_der_oberflaeche_nur_in_der_windows_app(self):
        with mock.patch.dict(os.environ, HO_PLATTFORM="android"):
            s, r = self.js("PUT", "/api/abgleich", {"oberflaeche": True})
        self.assertEqual(s, 400, r)
        self.assertEqual(r["fehler"], "Die Freigabe der Oberfläche gibt es nur in der Windows-App")


class WortlautInDerGanzenApp(unittest.TestCase):
    """Über alle Dateien der App, nicht nur die vom Team geänderten: keine alten Namen in Meldungen und sichtbaren Texten."""

    def test_python_meldungen_ohne_synchronisierungsdatei(self):
        self.assertEqual([f for f in alle_python_texte() if ALT_SYNC in f[1]], [])

    def test_python_meldungen_ohne_alten_namen_des_programms(self):
        self.assertEqual([f for f in alle_python_texte() if ALT_RECHNER.search(f[1])], [])

    def test_oberflaeche_ohne_alte_woerter(self):
        alt = [t for t in sichtbare_js_texte() if ALT_SYNC in t or "Eingebucht" in t or "einbuchen" in t or ALT_RECHNER.search(t)]
        self.assertEqual(alt, [])

    def test_keine_meldung_mit_0_h(self):
        alt = [t for t in sichtbare_js_texte() if re.search(r"\b0 h\b", t)] + [f for f in alle_python_texte() if re.search(r"\b0 h\b", f[1])]
        self.assertEqual(alt, [])


class AbschnittsArten(unittest.TestCase):
    """„(0 Std.)“ genau bei den Arten ohne Stunden; die Arten der Oberfläche sind dieselben wie die des Dienstes."""

    @staticmethod
    def _js_objekt(name: str) -> str:
        """Liefert den Text der Konstanten name aus seiten/einstellungen_arbeitszeit.js."""
        az = code(webtext.lesen("seiten/einstellungen_arbeitszeit.js"))
        return re.search(rf"const {name} = (.+?);\n", az).group(1)

    def test_null_stunden_genau_bei_den_arten_ohne_stunden(self):
        arten = dict(re.findall(r'(\w+): "([^"]*)"', self._js_objekt("ABSCHNITT_ART")))
        ohne = set(re.findall(r'"(\w+)"', self._js_objekt("ABSCHNITT_OHNE_STUNDEN")))
        self.assertEqual({k for k, v in arten.items() if "0 Std.)" in v}, ohne)

    def test_arten_wie_im_dienst(self):
        arten = dict(re.findall(r'(\w+): "([^"]*)"', self._js_objekt("ABSCHNITT_ART")))
        self.assertEqual(set(arten), set(routen_einstellungen.ABSCHNITT_ARTEN))


class LoeschenOderEntfernen(unittest.TestCase):
    """Regel: „löschen“, wenn Daten weg sind; „entfernen“ nur, wenn sie bleiben. Rückfrage und Knopf darin sagen dasselbe Wort.
    Seit 05.12.2026 nennt der Knopf den Gegenstand („Konto löschen“, „Gerät entfernen“): verglichen wird sein letztes Wort."""

    FRAGE = re.compile(r'frage\([`"]([^`"]*?)\b(löschen|entfernen)\?[^`"]*[`"],\s*"[^"]*?\b(Löschen|Entfernen|löschen|entfernen)"')

    def test_rueckfrage_und_knopf_passen_zusammen(self):
        js = code("\n".join(webtext.lesen(n) for n in webtext.skripte()))
        paare = self.FRAGE.findall(js)
        self.assertTrue(paare)
        self.assertEqual([p for p in paare if p[1] != p[2].lower()], [])

    def test_geloeschte_daten_heissen_loeschen(self):
        js = code("\n".join(webtext.lesen(n) for n in webtext.skripte()))
        for alt in ("Startwerte entfernen", "Startwerte entfernt", "Konto entfernt.", "entfernen?`, \"Entfernen\", true))) await urlaubSetzen"):
            with self.subTest(alt):
                self.assertNotIn(alt, js)

    def test_entfernen_nur_bei_geraeten(self):
        """Jede Rückfrage mit „entfernen?“ betrifft ein Gerät (die Einträge bleiben)."""
        js = code("\n".join(webtext.lesen(n) for n in webtext.skripte()))
        self.assertEqual([p[0] for p in self.FRAGE.findall(js) if p[1] == "entfernen" and "Gerät" not in p[0] and "${name}" not in p[0] and "${anzeige}" not in p[0]], [])

    def test_geraet_entfernen_sagt_dass_eintraege_bleiben(self):
        self.assertIn("Deine Einträge bleiben", webtext.lesen("seiten/sync.js"))


class GewollteTexteImGoldenMaster(unittest.TestCase):
    """Die Liste GEWOLLT_TEXTE in test_altstand: nur das Wort getauscht, und der neue Text ist wirklich der Text der App."""

    def test_nur_der_begriff_getauscht(self):
        for alt, (neu, grund) in test_altstand.GEWOLLT_TEXTE.items():
            with self.subTest(alt):
                self.assertEqual(alt.replace(ALT_SYNC, "Sync-Datei").replace("Desktop-Fassung", "Windows-App").replace("Die Synchronisierung", "Das Synchronisieren"), neu)
                self.assertTrue(grund)

    def test_echo_nur_entfernt(self):
        """ECHO_ENTFERNT: Der neue Text ist der alte ohne den Eingabe-Teil („…“ bzw. „: …“), sonst nichts."""
        for alt, (neu, grund) in test_altstand.ECHO_ENTFERNT.items():
            with self.subTest(alt):
                ohne = re.sub(r" „[^“]*“|: \S+$", "", alt)
                self.assertEqual(ohne, neu)
                self.assertTrue(grund)

    def test_neue_texte_stehen_in_der_app(self):
        alle = {t for _, t in alle_python_texte()}
        self.assertIn(routen_sync.KEINE_SYNCDATEI, {n for n, _ in test_altstand.TEXTE_NEU.values()})
        for neu, _ in {**test_altstand.GEWOLLT_TEXTE, **test_altstand.ECHO_ENTFERNT}.values():
            with self.subTest(neu):
                self.assertIn(neu, alle)

    def test_zahl_geaendert_nur_die_zahl_und_wie_die_app(self):
        """ZAHL_GEAENDERT: nur die Zahl ist anders, und der neue Text ist die Meldung, die die App wirklich gibt (Zahl aus einer Konstante)."""
        neu, grund = test_altstand.ZAHL_GEAENDERT["Das Passwort braucht mindestens 8 Zeichen (höchstens 200)."]
        for alt, (n, g) in test_altstand.ZAHL_GEAENDERT.items():
            with self.subTest(alt):
                self.assertEqual(re.sub(r"\d+", "#", alt), re.sub(r"\d+", "#", n))
                self.assertNotEqual(alt, n)
                self.assertTrue(g)
        with tempfile.TemporaryDirectory() as t, self.assertRaises(sicherung.SicherungFehler) as f:
            sicherung.passwort_setzen(t, "kurz")
        self.assertEqual(str(f.exception), neu)
        self.assertTrue(grund)


if __name__ == "__main__":
    unittest.main()
