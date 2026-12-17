# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests „Hilfe-Lücken und Wiki (N3)“ (Auftrag 12.12.2026, OPTIMIERUNG, Abschnitt Wiki 11.12.2026 › Offen (App-Hilfe)).

Die Hilfe muss zur Oberfläche und zum Code passen. Je Lücke ein Test auf den gezeichneten Abschnitt (Node, wie tests/test_hilfe.py) und ein
Anker auf den Code, der die Aussage belegt. Erwartete Texte kommen aus dem Code (Konstanten), nicht abgetippt. Das Wiki (ZEITERFASSUNG_WIKI oder
neben dem Repo) wird nur geprüft, wenn es da ist. Einzige Stelle für diese Lücken; tests/test_hilfe.py prüft sie nicht noch einmal."""
import csv
import io
import os
import re
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.dirname(HIER)
sys.path.insert(0, HIER)
sys.path.insert(0, os.path.join(WURZEL, "app"))
import test_hilfe as th  # noqa: E402
import webtext  # noqa: E402
from ausgabe import export  # noqa: E402
from kern import zutun  # noqa: E402

WIKI = os.environ.get("ZEITERFASSUNG_WIKI") or os.path.join(os.path.dirname(WURZEL), "zeiterfassung-app.wiki")
ALLE_FASSUNGEN = ("server", "desktop", "android", "browser")
UPDATE_ERLAUBNIS = re.search(r'const UPDATE_ERLAUBNIS_FEHLT = "[^"]*?„([^“]+)“', webtext.lesen("darstellung.js"))[1]   # „Unbekannte Apps installieren“
HEIMNETZ_FRAGE = re.search(r"→ ([^)]+\?)\)", zutun.NETZ_FRAGE_TEXT)[1]                                                  # „Ist das dein Heimnetz?“
# Merkmale der fünf fehlenden Einträge von „Zu tun“, aus den Texten der Oberfläche (kern/zutun.py, darstellung.js)
ZUTUN_MERKMALE = {"nachtsicherung": ("Nachtsicherung", "fehlgeschlagen"), "geraetedatei": ("Gerätedatei", "beschädigt"),
                  "heimnetz": (HEIMNETZ_FRAGE,), "kappung": (zutun.KAPPUNG_KNOPF,), "android": (UPDATE_ERLAUBNIS,)}
CSV_TAG = {"datum": "2026-12-31", "wochentag": "Do", "feiertag": "", "arbeitstag": True, "soll": "07:54", "ho": "", "dienststelle": "10:00",
           "kommen": "05:00", "gehen": "16:00", "pause": "00:30", "art": "dst", "notiz": "", "attest": "", "aufgefuellt": ""}


def teil(plattform: str, schluessel: str, **mehr) -> str:
    """Klartext eines Abschnitts der Hilfe in einer Fassung (mehr: konfig, PERSON, ADMIN … wie test_hilfe.hilfe)."""
    return th.abschnitt(th.hilfe(plattform=plattform, **mehr)["html"], schluessel)


def update_eintrag_datenschutz(plattform: str, **mehr) -> str:
    """Klartext des Listeneintrags im Datenschutz, der „Jetzt auf Update prüfen“ erklärt (dort stehen {update_stand} {update_aus})."""
    html = th.hilfe(plattform=plattform, **mehr)["html"].split('data-abschnitt="datenschutz"')[1]
    return next(th.klartext(li) for li in html.split("<li>") if "Jetzt auf Update prüfen" in li)


def csv_kopf(zeilen: list) -> list:
    """Kopfzeile der Monats-CSV (export.tage_csv_monat) für die Zeilen."""
    return next(csv.reader(io.StringIO(export.tage_csv_monat(zeilen).decode("utf-8-sig")), delimiter=";"))


def wiki(seite: str) -> str:
    """Text einer Wiki-Seite (Markdown)."""
    with open(os.path.join(WIKI, seite + ".md"), encoding="utf-8") as f:
        return f.read()


class KappzeitCsvDesMonats(unittest.TestCase):
    """Lücke 1: Die Monats-CSV hat die Spalte Kappzeit (Code), die Hilfe muss das sagen."""

    def test_code_monats_csv_hat_spalte_kappzeit(self):
        """Anker: Hat ein Tag Kappzeit (31.12., Jahreswechsel), steht die Spalte in der Monats-CSV vor „hinweis“ hinten (feste Spalten, 16.12.2026)."""
        kopf = csv_kopf([CSV_TAG, {**CSV_TAG, "datum": "2026-12-30", "kappzeit": "01:00"}])
        self.assertEqual(kopf[-2:], [export.CSV_KOPF.get("kappzeit", "kappzeit"), export.HINWEIS_SPALTE])

    def test_code_ohne_kappzeit_spalte_trotzdem(self):
        """Anker, Grenzfall 0 Minuten: Ohne Kappzeit (leer) steht die Spalte trotzdem da (feste Spalten, 16.12.2026)."""
        self.assertIn(export.CSV_KOPF.get("kappzeit", "kappzeit"), csv_kopf([CSV_TAG, {**CSV_TAG, "kappzeit": ""}]))

    def test_hilfe_nennt_csv_des_monats(self):
        """Abschnitt kappzeit nennt eine CSV außer der CSV „Alle Tage“ (die Monatsdatei als CSV)."""
        text = teil("server", "kappzeit")
        self.assertRegex(text, r"CSV(?! „Alle Tage“)", "Hilfe nennt nur die CSV „Alle Tage“, nicht die CSV des Monats")

    def test_hilfe_behaelt_csv_alle_tage(self):
        """Kontrolle: Die CSV „Alle Tage“ (Knopf der Exportseite, export.js) hat die Spalte auch und bleibt genannt."""
        self.assertIn('"Alle Tage")', webtext.lesen("seiten/export.js"))
        self.assertIn("CSV „Alle Tage“", teil("server", "kappzeit"))


class ZutunEintraege(unittest.TestCase):
    """Lücke 2: Fünf Einträge von „Zu tun“ fehlen in der Hilfe; Texte der Oberfläche aus dem Code."""

    def pruefe(self, art: str, plattform: str):
        """Abschnitt zutun der Fassung enthält alle Merkmale des Eintrags art."""
        text = teil(plattform, "zutun")
        for wort in ZUTUN_MERKMALE[art]:
            self.assertIn(wort, text, f"Hilfe „Zu tun“ ({plattform}) nennt „{wort}“ nicht")

    def test_code_texte_da(self):
        """Anker: Die Texte stehen so im Code (sonst sind die Merkmale veraltet)."""
        self.assertIn("Nachtsicherung am {datum} fehlgeschlagen", zutun.TEXT_NACHT_FEHLER)
        self.assertIn("Gerätedatei war beschädigt", zutun.GERAET_KAPUTT_TEXT)
        self.assertEqual(HEIMNETZ_FRAGE, "Ist das dein Heimnetz?")
        self.assertEqual(zutun.KAPPUNG_KNOPF, "Übernahme eintragen")
        self.assertEqual(UPDATE_ERLAUBNIS, "Unbekannte Apps installieren")

    def test_nachtsicherung(self):
        """fehlgeschlagene Nachtsicherung (Server, Nachtsicherung im Datenordner)."""
        self.pruefe("nachtsicherung", "server")
        self.pruefe("nachtsicherung", "android")

    def test_geraetedatei(self):
        """beschädigte und neu angelegte Gerätedatei (Windows)."""
        self.pruefe("geraetedatei", "desktop")

    def test_heimnetz(self):
        """Bestätigung des Heimnetzes (nur Fassungen mit Freigabe, eingabe.MIT_ADRESSE)."""
        self.pruefe("heimnetz", "desktop")
        self.pruefe("heimnetz", "android")

    def test_kappung_uebernahme(self):
        """Warnung vor der Kappung mit dem Knopf „Übernahme eintragen“ (Modul Gleitzeit an, ab Werk)."""
        self.pruefe("kappung", "server")

    def test_android_unbekannte_apps(self):
        """Android-Zeile „Unbekannte Apps installieren“."""
        self.pruefe("android", "android")

    def test_knoepfe_der_meldungen(self):
        """Die Hilfe nennt die Knöpfe der Meldungen (Zur Sicherung, Zum Synchronisieren, Bestätigen) und die Frist der Gerätedatei aus kern/zutun.py."""
        text = teil("desktop", "zutun")
        for wort in ("Zur Sicherung", "Zum Synchronisieren", "Bestätigen", f"{zutun.GERAET_KAPUTT_TAGE} Tage"):
            self.assertIn(wort, text)

    def test_android_knopf_einstellung_oeffnen(self):
        """Die Android-Zeile nennt den Knopf „Einstellung öffnen“ wie start.js (zutunErlaubnis)."""
        self.assertIn(">Einstellung öffnen</button>", webtext.lesen("seiten/start.js"))
        self.assertIn("Einstellung öffnen", teil("android", "zutun"))

    def test_kappung_die_karte_warnt(self):
        """Wer warnt, ist die Kachel, nicht die Kappung (Befund Prüfrunde 1; Kachel statt Karte seit 17.12.2026)."""
        self.assertIn("Ist die Kappung der Gleitzeit an und verfällt am Stichtag ein Plus, warnt die Kachel vier Wochen vorher.. "
                      f"Ab {zutun.KAPPUNG_ROT_TAGE} Tagen vorher ist die Warnung rot („Übernahme eintragen“).", teil("server", "zutun"))

    def test_geraetedatei_mit_subjekt(self):
        """Die Zeile zur Gerätedatei nennt, wer meldet: die Kachel (Befund Prüfrunde 3)."""
        self.assertIn(f"War die Gerätedatei beschädigt, meldet die Kachel {zutun.GERAET_KAPUTT_TAGE} Tage lang rot, dass die App sie neu angelegt hat.",
                      teil("desktop", "zutun"))

    def test_heimnetz_ein_satz_ohne_einschub(self):
        """Heimnetz ohne verschachtelten Satz: erst die Frage, dann was bis zur Antwort gilt (Befund Prüfrunde 1)."""
        self.assertIn("Fragt die App „Ist das dein Heimnetz?“, bleibt die Freigabe für andere Geräte bis zu deiner Antwort zu.. „Bestätigen“ führt zur Frage.",
                      teil("desktop", "zutun"))


class ZutunStreng(unittest.TestCase):
    """Streng (Entwurfsfrage des Bauteams): Was die Fassung oder das Modul nicht hat, nennt „Zu tun“ in der Hilfe nicht."""

    def test_android_zeile_nicht_am_rechner(self):
        """Die Zeile „Unbekannte Apps installieren“ gibt es nur in der Android-App (start.js zutunErlaubnis)."""
        for plattform in ("desktop", "server", "browser"):
            self.assertNotIn(UPDATE_ERLAUBNIS, teil(plattform, "zutun"), plattform)

    def test_heimnetz_nur_mit_freigabe(self):
        """„Ist das dein Heimnetz?“ fragt nur Windows und Android (routen_sync, netz_frage)."""
        for plattform in ("server", "browser"):
            self.assertNotIn("Heimnetz", teil(plattform, "zutun"), plattform)

    def test_keine_nachtsicherung_in_der_web_app(self):
        """Die Web-App ohne Server hat keine Nachtsicherung (server.py)."""
        self.assertNotIn("Nachtsicherung", teil("browser", "zutun"))

    def test_ohne_module_ohne_ihre_meldungen(self):
        """Ohne Sicherung keine Nachtsicherung, ohne Synchronisieren keine Heimnetz-Frage; die Gerätedatei gilt immer."""
        text = teil("desktop", "zutun", konfig={"module_aus": ["sicherung", "abgleich"]})
        for wort in ("Nachtsicherung", "Heimnetz"):
            self.assertNotIn(wort, text)
        self.assertIn("Gerätedatei", text)

    def test_kappung_nur_mit_modul_gleitzeit(self):
        """Modul Gleitzeit aus: zutun._kappung läuft nicht, die Hilfe nennt „Übernahme eintragen“ nicht."""
        self.assertNotIn(zutun.KAPPUNG_KNOPF, teil("server", "zutun", konfig={"module_aus": ["gleitzeit"]}))


class AlleMitZahl(unittest.TestCase):
    """Lücke 3: Die Oberfläche zeigt „Alle Tage (N)“ und „Alle N Vorschläge“, die Hilfe muss die Zahl erklären."""

    def test_code_knoepfe_mit_zahl(self):
        """Anker: start.js und urlaub.js setzen die Zahl in die Beschriftung."""
        self.assertIn(">Alle Tage (${tage.length})</button>", webtext.lesen("seiten/start.js"))
        self.assertIn("<summary>Alle ${liste.length} Vorschläge</summary>", webtext.lesen("seiten/urlaub.js"))

    def test_hilfe_alle_tage_mit_zahl(self):
        """Abschnitt zutun nennt „Alle Tage (N)“ wie die Brückentage „Alle N Vorschläge“, nicht „Alle Tage“ ohne Zahl."""
        text = teil("server", "zutun")
        self.assertNotIn("„Alle Tage“", text)
        self.assertIn("„Alle Tage (N)“ zeigt alle (N ist ihre Zahl, etwa „Alle Tage (12)“)", text)

    def test_hilfe_alle_vorschlaege_mit_zahl(self):
        """Abschnitt brueckentage nennt „Alle N Vorschläge“ (N, … oder eine Zahl), nicht „Alle Vorschläge“."""
        text = teil("server", "brueckentage")
        self.assertNotIn("„Alle Vorschläge“", text)
        self.assertRegex(text, r"Alle \S+ Vorschläge")
        self.assertIn("eingeklappt unter „Alle N Vorschläge“ (N ist ihre Zahl, etwa „Alle 12 Vorschläge“) alle nach Monat und Datum", text)

    def test_ohne_modul_monat_keine_tage_liste(self):
        """Grenzfall Modul Monat aus: keine Knöpfe je Tag, also auch kein „Alle Tage“ in zutun (Kontrolle, heute grün)."""
        self.assertNotIn("Alle Tage", teil("server", "zutun", konfig={"module_aus": ["monat"]}))


class UpdateSatzEinmal(unittest.TestCase):
    """Lücke 4: Im Datenschutz-Eintrag zum Update steht „fragt nur die eigene Adresse“ zweimal ({update_aus} wiederholt den Satz davor)."""

    def test_web_app_eigene_adresse_einmal(self):
        """In Web-App und Server ohne Admin (update aus) steht der Gedanke einmal."""
        for plattform, mehr in (("browser", {}), ("server", {}), ("server", {"PERSON": "person"})):
            with self.subTest(plattform=plattform, **mehr):
                self.assertEqual(len(re.findall(r"eigenen? Adresse", update_eintrag_datenschutz(plattform, **mehr))), 1)

    def test_schalter_satz_einmal(self):
        """Kontrolle: Wo die App bei GitHub fragt, steht „Ein- und ausschalten“ einmal je Abschnitt."""
        for plattform, mehr in (("desktop", {}), ("android", {}), ("server", {"PERSON": "person", "ADMIN": True})):
            with self.subTest(plattform=plattform):
                self.assertEqual(update_eintrag_datenschutz(plattform, **mehr).count("Ein- und ausschalten"), 1)
                self.assertEqual(teil(plattform, "update", **mehr).count("Ein- und ausschalten"), 1)


class KeinToterPlatzhalter(unittest.TestCase):
    """Lücke 5: Jeder Wert aus hilfeWerte wird als {name} in einem Text oder als w.name in einer Bedingung genutzt."""

    def test_jeder_platzhalter_benutzt(self):
        """heute ist „urlaub“ ungenutzt (toter Rest)."""
        quelle = webtext.lesen("seiten/hilfe.js")
        for plattform in ALLE_FASSUNGEN:
            namen = th.in_node("(async () => console.log(JSON.stringify(Object.keys(await hilfeWerte(KONFIG)))))();", plattform=plattform)
            with self.subTest(plattform=plattform):
                self.assertGreater(len(namen), 20)
                self.assertEqual([n for n in namen if "{" + n + "}" not in quelle and "w." + n not in quelle], [])


@unittest.skipUnless(os.path.isdir(WIKI), "Wiki fehlt (ZEITERFASSUNG_WIKI setzen)")
class WikiGleich(unittest.TestCase):
    """Das Wiki sagt dasselbe wie die Hilfe (heute schon angeglichen; bleibt so)."""

    def test_zutun_seite_nennt_alle_eintraege(self):
        """Bedienung-Zu-tun nennt die fünf Einträge mit den Texten der Oberfläche, „Alle Tage (N)“ und die Web-App ohne Nachtsicherung (N3)."""
        text = wiki("Bedienung-Zu-tun")
        for art, woerter in ZUTUN_MERKMALE.items():
            for wort in woerter:
                self.assertIn(wort, text, art)
        self.assertIn("Alle Tage (N)", text)
        self.assertIn("die Web-App hat keine Nachtsicherung", text)

    def test_exporte_csv_des_monats(self):
        """Bedienung-Exporte: Kappzeit in der Monatsdatei, in der CSV „Alle Tage“ und in der CSV des Monats (seit 16.12.2026 feste Spalten: immer)."""
        zeile = next(z for z in wiki("Bedienung-Exporte").splitlines() if z.startswith("- **Kappzeit:**"))
        self.assertIn("Monatsdatei (", zeile)
        self.assertIn("CSV des Monats hat sie immer", zeile)
        self.assertIn("CSV „Alle Tage“", zeile)

    def test_urlaub_alle_vorschlaege_mit_zahl(self):
        """Bedienung-Urlaub: überall „Alle N Vorschläge“ mit Zahl wie in der App, nie „Alle Vorschläge“ oder „Alle … Vorschläge“ (N3)."""
        text = wiki("Bedienung-Urlaub")
        self.assertNotIn("„Alle Vorschläge“", text)
        self.assertNotIn("Alle … Vorschläge", text)
        self.assertIn("**Alle N Vorschläge** (N ist ihre Zahl, etwa „Alle 12 Vorschläge“)", text)
        self.assertRegex(text, r"Alle \d+ Vorschläge")

    def test_datenschutz_web_app_satz_einmal(self):
        """Datenschutz: Der Absatz zur Web-App nennt die eigene Adresse höchstens einmal."""
        zeile = next(z for z in wiki("Datenschutz").splitlines() if z.startswith("- Die Web-App ohne Server spricht nur"))
        self.assertLessEqual(len(re.findall(r"eigenen? Adresse|Adresse, die sie ausliefert", zeile)), 1)


if __name__ == "__main__":
    unittest.main()
