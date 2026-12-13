# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests N11 (Auftrag 12.12.2026): Seite Abwesenheit › Krank neu gestaltet, Inhalte und Zählregeln unverändert.

Unabhängig vom Bauteam geschrieben, darum am Verhalten geprüft (Text, Bedienung, Daten des Kerns), nicht an Klassen oder Bausteinen.
Rot bis zum Bau: Tages-Chip „Krank im Dienst“ mit eigener, erklärter Markierung (statt grau und durchgestrichen wie ein freier Tag),
Erklärung der Markierung auf der Seite, Zustände der Design-Prüfung (Phase mit Attest, Phase über die Monatsgrenze).
Grün vorher und nachher (Wächter): Kennzahlen, Knopf „Attest-Datum eintragen“, Maskierung, Phasen aus dem Kern bei Monatsgrenze,
Jahreswechsel, Schaltjahr, Feiertagen, Teilzeit und Elternzeit, Tage je Monat beim Attest.
Nicht per Unit-Test prüfbar (Design-Prüfung): gleiche Kastenhöhe, Touch 44 px, Abstand zur Tab-Leiste, Kontrast.
Nicht zutreffend: Mitternacht und 0 Minuten (die Seite zeigt ganze Kranktage; Routen ändert N11 nicht).
Nur erfundene Tage, nie die echte Datenbank."""
import os
import re
import shutil
import sys
import unittest
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))                # tests/… auch bei „-m unittest tests.…“
from test_ui_abwesenheit import krank_antwort, node  # noqa: E402
from test_zaehlregeln import heute_fest  # noqa: E402
from kern import bericht, regeln  # noqa: E402
from kern.regeln import Abschnitt  # noqa: E402
from tests.vorlage import standard_db  # noqa: E402

STAMM = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KRANK_CSS = os.path.join(STAMM, "app", "web", "seiten", "krank.css")
ZUSTAENDE_KRANK = os.path.join(STAMM, "werkzeuge", "pruefen", "zustaende", "krank.mjs")
SEITE = "seiten/krank.js"
BOESE = "<img src=x onerror=alert(1)>"
PHASEN_TITEL = "Krankheitsphasen"
IM_DIENST = "im Dienst"
KRANK_IM_DIENST = "Krank im Dienst"
KEIN_KRANKTAG = "kein Kranktag"
ATTEST_KNOPF = "Attest-Datum eintragen"
SR = re.compile(r'<span class="sr">.*?</span>', re.S)
TAG = re.compile(r"<[^>]+>")


def lesen(pfad: str) -> str:
    """Inhalt einer Datei als Text."""
    with open(pfad, encoding="utf-8") as f:
        return f.read()


def sichtbar(html: str) -> str:
    """Sichtbarer Text: ohne Screenreader-Texte und ohne Tags."""
    return TAG.sub("", SR.sub("", html))


def phase(von: str, bis: str, status: str, tage_liste: list, **mehr) -> dict:
    """Phase wie bericht._krank_phase (von, bis als ISO; Texte daraus); mehr ersetzt Felder."""
    de = lambda d: f"{d[8:]}.{d[5:7]}.{d[:4]}"  # noqa: E731
    return {"von": von, "bis": bis, "von_text": de(von), "bis_text": de(bis), "tage": sum(t["zaehlt"] for t in tage_liste),
            "im_dienst": sum(t["dienst"] for t in tage_liste), "status": status, "attest": "", "notiz": "", "tage_liste": tage_liste, **mehr}


def chip(wt: str, datum: str, zaehlt: bool = True, dienst: bool = False) -> dict:
    """Tag einer Phase wie in tage_liste."""
    return {"wt": wt, "datum": datum, "zaehlt": zaehlt, "dienst": dienst}


# Bild vom iPhone: Mo 30.11. Krank im Dienst, Di 01.12. krank (ohne Attest); dazu eine Phase am Wochenende als Vergleich
PHASE_DIENST = phase("2026-11-30", "2026-12-01", "ohne", [chip("Mo", "30.11.", False, True), chip("Di", "01.12.")])
PHASE_WOCHENENDE = phase("2026-11-14", "2026-11-15", "frei", [chip("Sa", "14.11.", False), chip("So", "15.11.", False)])


def seite(antwort: dict, jahr: int = 2026) -> str:
    """HTML der Seite Krank zu GET /krank/<jahr> = antwort."""
    return node(SEITE, "seiteKrank()", {f"GET /krank/{jahr}": antwort}, vorher=f"jahr = {jahr};")


def abschnitt(html: str, von: str, bis: str) -> str:
    """Teil von html zwischen dem ersten von und dem nächsten bis danach."""
    a = html.index(von) + len(von)
    return html[a:html.index(bis, a)]


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class TagesChipKrankImDienst(unittest.TestCase):
    """Rot bis zum Bau: Ein Tag „Krank im Dienst“ in einer Phase ist erklärt markiert, nicht grau und durchgestrichen wie ein freier Tag."""

    def test_dienst_tag_nennt_krank_im_dienst(self):
        """Der Chip Mo 30.11. sagt (sichtbar oder für den Screenreader), dass es „Krank im Dienst“ ist; bisher nur „, zählt nicht“ wie am Wochenende."""
        html = seite(krank_antwort(kranktage=1, ohne_attest=1, im_dienst=1, phasen=[PHASE_DIENST]))
        self.assertIn(IM_DIENST, abschnitt(html, "Mo 30.11.", "Di 01.12."))

    def test_dienst_tag_anders_als_freier_tag(self):
        """Der Dienst-Tag hat nicht dasselbe Markup wie ein freier Tag (sonst gleiche Durchstreichung, gleiche Farbe)."""
        html = seite(krank_antwort(kranktage=1, ohne_attest=1, im_dienst=1, phasen=[PHASE_DIENST, PHASE_WOCHENENDE]))
        dienst = re.search(r'<span[^>]*>(?:(?!<span).)*?Mo 30\.11\.', html, re.S).group(0).split(">")[0]
        frei = re.search(r'<span[^>]*>(?:(?!<span).)*?Sa 14\.11\.', html, re.S).group(0).split(">")[0]
        self.assertNotEqual(dienst, frei)

    def test_markierung_sichtbar_erklaert(self):
        """Mit einem Dienst-Tag erklärt die Karte der Phasen sichtbar, was die Markierung heißt („Krank im Dienst“); die Kennzahl oben zählt nicht."""
        html = seite(krank_antwort(kranktage=1, ohne_attest=1, im_dienst=1, phasen=[PHASE_DIENST]))
        self.assertIn(KRANK_IM_DIENST, sichtbar(html.split(PHASEN_TITEL, 1)[1]))

    def test_erklaerung_vor_den_phasen(self):
        """N11 Nacharbeit: Die Erklärung steht über der Phasenliste, nah am Chip (am Handy lag sie am Ende des langen Hinweises weit weg)."""
        html = seite(krank_antwort(kranktage=1, ohne_attest=1, im_dienst=1, phasen=[PHASE_DIENST]))
        self.assertIn(KRANK_IM_DIENST, sichtbar(abschnitt(html, PHASEN_TITEL, "Mo 30.11.")))

    def test_keine_erklaerung_ohne_dienst_tag(self):
        """Wächter: Ohne Dienst-Tag in den Phasen keine Erklärung der Markierung."""
        html = seite(krank_antwort(phasen=[PHASE_WOCHENENDE]))
        self.assertNotIn(KRANK_IM_DIENST, sichtbar(html.split(PHASEN_TITEL, 1)[1]))

    def test_keine_durchstreichung_am_dienst_tag(self):
        """Keine Regel in krank.css mit line-through trifft den Chip des Dienst-Tags (Klassen des Chips ⊇ Klassen des Selektors)."""
        html = seite(krank_antwort(kranktage=1, ohne_attest=1, im_dienst=1, phasen=[PHASE_DIENST]))
        kopf = re.search(r'<span([^>]*)>(?:(?!<span).)*?Mo 30\.11\.', html, re.S).group(1)
        klassen = set((re.search(r'class="([^"]*)"', kopf) or [None, ""])[1].split())
        for selektoren, inhalt in re.findall(r"([^{}]+)\{([^}]*)\}", lesen(KRANK_CSS)):
            if "line-through" not in inhalt:
                continue
            for s in selektoren.split(","):
                letzter = s.strip().split()[-1]
                if ":not(" in letzter or not letzter.startswith("span"):
                    continue
                noetig = set(re.findall(r"\.([\w-]+)", letzter))
                self.assertFalse(noetig and noetig <= klassen, f"{s.strip()} streicht den Dienst-Tag durch")

    def test_freier_tag_bleibt_zaehlt_nicht(self):
        """Wächter: Wochenende in der Phase sagt weiter „zählt nicht“ (nicht nur über die Farbe) und nicht „im Dienst“."""
        html = seite(krank_antwort(phasen=[PHASE_WOCHENENDE]))
        teil = abschnitt(html, "Sa 14.11.", "So 15.11.")
        self.assertIn("zählt nicht", teil)
        self.assertNotIn(IM_DIENST, teil)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class Kennzahlen(unittest.TestCase):
    """Wächter: Werte und Beschriftungen bleiben, auch bei 0; „kein Kranktag“ steht weiter bei „Krank im Dienst“."""

    def test_alle_werte_und_beschriftungen(self):
        text = sichtbar(seite(krank_antwort(kranktage=13, attest=10, ohne_attest=3, im_dienst=4)).split(PHASEN_TITEL, 1)[0])
        for wert, name in ((13, "Kranktage"), (10, "mit Attest"), (3, "ohne Attest"), (4, KRANK_IM_DIENST)):
            self.assertRegex(text, rf"{name}\D*{wert}", name)
        self.assertIn(KEIN_KRANKTAG, text)
        self.assertNotIn("aus Startwerten", text)

    def test_startwert_nur_wenn_vorhanden(self):
        text = sichtbar(seite(krank_antwort(kranktage=5, krank_start=2)).split(PHASEN_TITEL, 1)[0])
        self.assertRegex(text, r"aus Startwerten\D*2")

    def test_nullwerte_sichtbar(self):
        """Ohne Kranktage stehen alle vier Zahlen als 0 da, auch „Krank im Dienst“ (kein leerer Kasten)."""
        text = sichtbar(seite(krank_antwort()).split(PHASEN_TITEL, 1)[0])
        for name in ("Kranktage", "mit Attest", "ohne Attest", KRANK_IM_DIENST):
            self.assertRegex(text, rf"{name}\D*0", name)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class AttestKnopf(unittest.TestCase):
    """Wächter: Knopf „Attest-Datum eintragen“ nur bei „ohne“ und „fehlt“, nie im Link der Phase, Kennung und Name für Screenreader bleiben."""

    def test_nur_ohne_und_fehlt(self):
        phasen = [phase(f"2026-0{m}-02", f"2026-0{m}-03", s, [chip("Mo", f"02.0{m}.")], attest="2026-03-09" if s == "attest" else "")
                  for m, s in zip(range(2, 7), bericht.KRANK_STATUS)]
        html = seite(krank_antwort(phasen=phasen))
        knoepfe = re.findall(r"<button[^>]*data-klick=\"attestBlatt\"[^>]*>", html)
        self.assertEqual(len(knoepfe), 2)
        for k, von in zip(knoepfe, ("2026-03-02", "2026-04-02")):           # „ohne“ (März) und „fehlt“ (April)
            self.assertIn(f'id="kr-attest-{von}"', k)
            self.assertIn('type="button"', k)
            self.assertRegex(k, rf'aria-label="{ATTEST_KNOPF}: [^"]*\d')
        for a in re.findall(r"<a .*?</a>", html, re.S):
            self.assertNotIn("<button", a)

    def test_knopf_ist_nebenknopf(self):
        """„Krank eintragen“ bleibt der einzige Hauptknopf; „Attest-Datum eintragen“ ist ein Nebenknopf."""
        html = seite(krank_antwort(phasen=[PHASE_DIENST]))
        self.assertNotRegex(re.search(r"<button[^>]*data-klick=\"attestBlatt\"[^>]*>", html).group(0), r'class="[^"]*\bprim\b')

    def test_knopf_ist_textknopf(self):
        """Fund K1 (13.12.2026): kein halbbreiter Rahmen-Knopf in der Kachel, sondern ein Textknopf (leise) wie die Nebenwege der App."""
        html = seite(krank_antwort(phasen=[PHASE_DIENST]))
        self.assertRegex(re.search(r"<button[^>]*data-klick=\"attestBlatt\"[^>]*>", html).group(0), r'class="[^"]*\bleise\b')


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class Maskierung(unittest.TestCase):
    """Wächter: Texte aus den Daten (Notiz, Wochentag, Datum, Zeitraum, Attest, Hinweis vor Beginn) erscheinen nie roh."""

    def test_boese_texte_maskiert(self):
        p = phase("2026-03-02", "2026-03-04", "attest", [chip(BOESE, BOESE)], notiz=BOESE, attest=BOESE, von_text=BOESE, bis_text=BOESE)
        vor = {"datum": BOESE, "iso": "2026-01-05", "wt": BOESE, "art": "Krank", "zaehlt": False, "vor_beginn": True, "notiz": BOESE, "attest": "", "hinweis": BOESE}
        html = seite(krank_antwort(phasen=[p, {**p, "status": "fehlt"}], liste=[vor]))
        self.assertNotIn("<img", html)
        self.assertIn("&lt;img", html)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class TageJeMonat(unittest.TestCase):
    """Wächter: Das Attest einer Phase holt die Tage Monat für Monat, auch über Jahreswechsel und Schaltjahr (phaseTage)."""

    def holt(self, von: str, bis: str, monate: list) -> list:
        """Gesendete GET-Pfade von phaseTage(von, bis); jeder Monat antwortet ohne Tage."""
        return [g[1] for g in node(SEITE, f"phaseTage('{von}', '{bis}').then(() => GESENDET)", {f"GET {m}": {"tage": []} for m in monate})]

    def test_jahreswechsel(self):
        self.assertEqual(self.holt("2026-12-30", "2027-01-05", ["/monat/2026/12", "/monat/2027/1"]), ["/monat/2026/12", "/monat/2027/1"])

    def test_schaltjahr(self):
        self.assertEqual(self.holt("2028-02-28", "2028-03-01", ["/monat/2028/2", "/monat/2028/3"]), ["/monat/2028/2", "/monat/2028/3"])


class Basis(unittest.TestCase):
    """Frische Datenbank (Regeln ab Werk: Bayern, 24.12. und 31.12. frei, 40 h Mo–Fr) und Kranktage über tag_setzen."""

    def setUp(self):
        """Leere Datenbank je Test."""
        self.db = standard_db(self)

    def krank(self, *tage: date, art: str = "krank"):
        """Trägt die Tage mit der Art ein (Krank im Dienst mit 4 Std. Büro)."""
        for d in tage:
            self.db.tag_setzen(d, 0, 240 if art == regeln.KRANK_IM_DIENST else 0, art, "")

    def bericht(self, jahr: int, heute: date) -> dict:
        """GET /krank/<jahr> aus dem Kern mit festem heute."""
        with heute_fest(heute):
            return bericht.krank(self.db, jahr, heute)

    def assertPhasenSumme(self, k: dict):
        """Die Summe der Phasen-Tage ist die Zahl der gezählten Kranktage (ohne Startwert)."""
        self.assertEqual(sum(p["tage"] for p in k["phasen"]), k["kranktage"] - k["krank_start"])


class KernGrenzfaelle(Basis):
    """Wächter: Die Daten, die die Seite zeigt (tage_liste mit zaehlt und dienst), bei den Grenzfällen aus CLAUDE.md."""

    def test_monatsgrenze_mit_krank_im_dienst(self):
        """Bild vom iPhone: Mo 30.11. Krank im Dienst, Di 01.12. krank: eine Phase, 1 Kranktag, der Dienst-Tag zählt nicht und ist markiert."""
        self.krank(date(2026, 11, 30), art=regeln.KRANK_IM_DIENST)
        self.krank(date(2026, 12, 1))
        k = self.bericht(2026, date(2026, 12, 12))
        (p,) = k["phasen"]
        self.assertEqual((p["von"], p["bis"], p["tage"], p["im_dienst"], p["status"]), ("2026-11-30", "2026-12-01", 1, 1, "ohne"))
        self.assertEqual([(t["datum"], t["zaehlt"], t["dienst"]) for t in p["tage_liste"]], [("30.11.", False, True), ("01.12.", True, False)])
        self.assertPhasenSumme(k)

    def test_feiertage_in_der_phase(self):
        """Mi 23.12. bis Mo 28.12.2026: 24.12. frei, 25./26. Feiertag, 27. Sonntag unterbrechen nicht; 2 Kranktage, freie Tage zählen nicht, kein Dienst."""
        self.krank(*(date(2026, 12, d) for d in range(23, 29)))
        (p,) = self.bericht(2026, date(2027, 1, 15))["phasen"]
        self.assertEqual(p["tage"], 2)
        self.assertEqual([t["zaehlt"] for t in p["tage_liste"]], [True, False, False, False, False, True])
        self.assertFalse(any(t["dienst"] for t in p["tage_liste"]))

    def test_schaltjahr(self):
        """Mo 28.02. bis Mi 01.03.2028: der 29.02. steht in der Phase und zählt."""
        self.krank(date(2028, 2, 28), date(2028, 2, 29), date(2028, 3, 1))
        k = self.bericht(2028, date(2028, 3, 20))
        (p,) = k["phasen"]
        self.assertEqual([t["datum"] for t in p["tage_liste"]], ["28.02.", "29.02.", "01.03."])
        self.assertEqual(p["tage"], 3)
        self.assertPhasenSumme(k)

    def test_jahreswechsel_gekappt(self):
        """Mo 28.12.2026 bis Di 05.01.2027: 2027 zeigt die Phase ab 01.01. (Neujahr zählt nicht), der Link führt in den Januar 2027."""
        self.krank(*(date(2026, 12, d) for d in range(28, 32)), *(date(2027, 1, d) for d in range(1, 6)))
        k = self.bericht(2027, date(2027, 1, 20))
        (p,) = k["phasen"]
        self.assertEqual(p["von"], "2027-01-01")
        self.assertFalse(p["tage_liste"][0]["zaehlt"])
        self.assertPhasenSumme(k)

    def test_teilzeit_freier_tag(self):
        """Teilzeit Mo–Mi im März 2031: krank Mo 03. bis Fr 07.03., Do und Fr zählen nicht, sind aber kein Dienst."""
        self.db.abschnitt_speichern(Abschnitt(date(2031, 3, 1), date(2031, 3, 31), 24.0, "teilzeit", "Mo,Di,Mi"))
        self.krank(*(date(2031, 3, d) for d in range(3, 8)))
        k = self.bericht(2031, date(2031, 4, 1))
        (p,) = k["phasen"]
        self.assertEqual([(t["zaehlt"], t["dienst"]) for t in p["tage_liste"]], [(True, False)] * 3 + [(False, False)] * 2)
        self.assertPhasenSumme(k)

    def test_elternzeit_nur_freie_tage(self):
        """Elternzeit 10.–16.03.2031: Krank Mo 10. und Di 11.03. zählt nicht, die Phase hat Status „frei“ und keinen Knopf fürs Attest."""
        self.db.abschnitt_speichern(Abschnitt(date(2031, 3, 10), date(2031, 3, 16), 0.0, "elternzeit", ""))
        self.krank(date(2031, 3, 10), date(2031, 3, 11))
        (p,) = self.bericht(2031, date(2031, 4, 1))["phasen"]
        self.assertEqual((p["tage"], p["status"]), (0, "frei"))


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class SeiteMitKern(Basis):
    """Die Seite mit den echten Daten des Kerns (Ende zu Ende ohne Dienst): Markierung „Krank im Dienst“ nur am Dienst-Tag."""

    def test_monatsgrenze_dienst_tag_markiert(self):
        """Rot bis zum Bau: wie das Bild vom iPhone; Link in den November, Dienst-Tag nennt „im Dienst“, der Kranktag nicht."""
        self.krank(date(2026, 11, 30), art=regeln.KRANK_IM_DIENST)
        self.krank(date(2026, 12, 1))
        html = seite(self.bericht(2026, date(2026, 12, 12)))
        self.assertIn('href="#/monat/2026/11"', html)
        self.assertIn(IM_DIENST, abschnitt(html, "Mo 30.11.", "Di 01.12."))

    def test_feiertage_ohne_dienst_markierung(self):
        """Wächter: Feiertage und freie Tage in der Phase sagen „zählt nicht“, keiner nennt „im Dienst“."""
        self.krank(*(date(2026, 12, d) for d in range(23, 29)))
        html = seite(self.bericht(2026, date(2027, 1, 15)))
        teil = abschnitt(html, "Mi 23.12.", "Mo 28.12.")
        self.assertIn("zählt nicht", teil)
        self.assertNotIn(IM_DIENST, teil)

    def test_schaltjahr_link_und_chip(self):
        self.krank(date(2028, 2, 28), date(2028, 2, 29), date(2028, 3, 1))
        html = seite(self.bericht(2028, date(2028, 3, 20)), 2028)
        self.assertIn('href="#/monat/2028/2"', html)
        self.assertIn("Di 29.02.", html)


class Zustaende(unittest.TestCase):
    """Rot bis zum Bau: Die Design-Prüfung zeigt die neu gestalteten Karten mit den Fällen aus dem Auftrag (werkzeuge/pruefen/zustaende/krank.mjs)."""

    def setUp(self):
        """Text der Zustände der Seite Krank."""
        self.js = lesen(ZUSTAENDE_KRANK)

    def test_phase_mit_attest(self):
        """Eine Phase mit Status „attest“ (grüner Chip mit Datum) kommt in einem Zustand vor."""
        self.assertTrue(re.search(r"""status:\s*["']attest["']|,\s*["']attest["']\)""", self.js), "kein Zustand mit Status „attest“")

    def test_phase_ueber_monatsgrenze(self):
        """Eine Phase, deren von und bis in verschiedenen Monaten liegen."""
        paare = re.findall(r'"(\d{4}-\d{2})-\d{2}",\s*(?:bis:\s*)?"(\d{4}-\d{2})-\d{2}"', self.js)
        self.assertTrue(any(a != b for a, b in paare), paare)

    def test_dienst_tag_im_zustand(self):
        """Wächter: Ein Zustand hat einen Tag „Krank im Dienst“ in der Phase (dienst wahr)."""
        self.assertTrue(re.search(r"dienst:\s*(true|i === 0)", self.js), "kein Zustand mit Tag „Krank im Dienst“")


if __name__ == "__main__":
    unittest.main()
