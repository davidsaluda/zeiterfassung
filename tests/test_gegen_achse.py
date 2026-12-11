# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests (Black-Box) zum Auftrag „Gleitzeit-Verlauf mit Achse“ (OPTIMIERUNG.md, Wunsch 23.11.2026, 17:47/17:50).

Nur aus dem Auftrag geschrieben, ohne den Code des Bau-Zweigs: Das Diagramm zeigt die Nulllinie, waagerechte Hilfslinien mit
Beschriftung in Stunden (Schritt passend zum Bereich, Text links am Rand), Grenzlinien bleiben unterscheidbar, und eine x-Achse mit
senkrechten Hilfslinien „KW n“ (ISO-Kalenderwoche, Abstand 4 bis 10 KW). Geprüft wird nur das fertige SVG aus gleitzeitVerlaufHtml
(Node mit erfundenen Antworten, keine Datenbank). Die Namen oben sind an den Bau anzupassen, falls er andere wählt."""
import datetime
import json
import os
import re
import shutil
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from test_ui_abwesenheit import ZEIT_HELFER  # noqa: E402
from test_ui_zeit import STUBS, node  # noqa: E402

# --- Namen: an den Bau anpassen -------------------------------------------------------------------------------------------
BAUSTEIN = "bausteine/gleitzeit_verlauf.js"
FUNKTION = "gleitzeitVerlaufHtml"
SVG_KLASSE = "gz-verlauf"
KLASSE_NULL = "null"          # Nulllinie
KLASSE_GRENZE = "grenze"      # Grenzlinien (Hinweis ab Plus/Minus), gestrichelt
KLASSE_DATENLINIE = "linie"   # Polyline des Kontos
# Beschriftung der Stunden-Hilfslinien, z. B. „20 h“, „−20 h“, „0 h“ (Minus als U+2212 oder Bindestrich)
STUNDEN_TEXT = re.compile(r"^\s*([−-]?)\s*(\d+)\s*h\s*$")
# Beschriftung der KW-Hilfslinien, z. B. „KW 5“
KW_TEXT = re.compile(r"^\s*KW\s*(\d+)\s*$")
# „Schöne“ Schrittweiten in Stunden, Anzahl Beschriftungen (mit 0) bei einem echten Bereich
SCHRITTE = {1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000}
BESCHRIFTUNGEN_MIN, BESCHRIFTUNGEN_MAX = 3, 8
KW_ABSTAND_MIN, KW_ABSTAND_MAX = 4, 10
LINKER_RAND_ANTEIL = 0.1      # Stundentext steht im linken Zehntel der Breite
# Linker Rand der Zeichenfläche (Bau: GZ_LINKS); dort stehen die Stundentexte, das Jahr beginnt erst dahinter
ZEICHEN_LINKS = 40
# --------------------------------------------------------------------------------------------------------------------------

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
H = 60  # Minuten je Stunde


def _attr(tag: str, name: str):
    """Wert des Attributs name im Start-Tag tag oder None."""
    m = re.search(rf'\b{name}="([^"]*)"', tag)
    return m.group(1) if m else None


def svg_teile(html: str) -> dict:
    """Zerlegt das SVG des Verlaufs: Breite/Höhe aus viewBox, Linien (Klasse, x1, x2, y1, y2, Strich) und Texte (Klasse, x, y, Anker, Text)."""
    m = re.search(rf'<svg class="{SVG_KLASSE}"[^>]*>(.*?)</svg>', html, re.S)
    assert m, "kein SVG des Verlaufs"
    kopf = re.search(rf'<svg class="{SVG_KLASSE}"[^>]*>', html).group(0)
    _, _, breite, hoehe = (float(z) for z in _attr(kopf, "viewBox").split())
    innen = m.group(1)
    linien = []
    for t in re.findall(r"<line\b[^>]*>", innen):
        linien.append({"klasse": _attr(t, "class") or "", "x1": float(_attr(t, "x1") or 0), "x2": float(_attr(t, "x2") or 0),
                       "y1": float(_attr(t, "y1") or 0), "y2": float(_attr(t, "y2") or 0), "strich": _attr(t, "stroke-dasharray")})
    texte = []
    for start, inhalt in re.findall(r"(<text\b[^>]*>)(.*?)</text>", innen, re.S):
        texte.append({"klasse": _attr(start, "class") or "", "x": float(_attr(start, "x") or 0), "y": float(_attr(start, "y") or 0),
                      "anker": _attr(start, "text-anchor") or "start", "text": re.sub(r"<[^>]+>", "", inhalt)})
    return {"breite": breite, "hoehe": hoehe, "linien": linien, "texte": texte, "roh": innen}


def stunden_beschriftungen(teile: dict) -> list:
    """Stundentexte als Liste (Wert in h, Text-Eintrag), sortiert nach Wert."""
    aus = []
    for t in teile["texte"]:
        m = STUNDEN_TEXT.match(t["text"])
        if m:
            aus.append((-int(m.group(2)) if m.group(1) else int(m.group(2)), t))
    return sorted(aus, key=lambda p: p[0])


def kw_beschriftungen(teile: dict) -> list:
    """KW-Texte als Liste (KW-Nummer, Text-Eintrag), sortiert nach x."""
    aus = [(int(m.group(1)), t) for t in teile["texte"] if (m := KW_TEXT.match(t["text"]))]
    return sorted(aus, key=lambda p: p[1]["x"])


def waagerecht(teile: dict) -> list:
    """Waagerechte Linien (y1 == y2)."""
    return [li for li in teile["linien"] if abs(li["y1"] - li["y2"]) < 0.05]


def senkrecht(teile: dict) -> list:
    """Senkrechte Linien (x1 == x2)."""
    return [li for li in teile["linien"] if abs(li["x1"] - li["x2"]) < 0.05]


def datum_bei_x(jahr: int, x: float, breite: float) -> datetime.date:
    """Datum, das an der Stelle x liegt: das Jahr läuft linear von 01.01. (x = ZEICHEN_LINKS) bis 01.01. des Folgejahrs (x = Breite).

    Die erste Fassung nahm x = 0 als 01.01. an; das widerspricht dem Auftrag selbst, der die Stundentexte links am Rand verlangt,
    deshalb beginnt die Zeitachse erst hinter diesem Rand."""
    anfang = datetime.date(jahr, 1, 1)
    tage = (datetime.date(jahr + 1, 1, 1) - anfang).days
    return anfang + datetime.timedelta(days=int((x - ZEICHEN_LINKS) / (breite - ZEICHEN_LINKS) * tage))


@MIT_NODE
class Grundlage(unittest.TestCase):
    """Gemeinsamer Aufruf: Karte mit erfundenen Punkten (Saldo in Minuten)."""

    def karte(self, punkte, plus=0, minus=0, jahr=2026) -> dict:
        """Rendert die Gleitzeit-Karte mit den Punkten, prüft auf NaN und undefined und liefert die Teile des SVG."""
        v = {"jahr": jahr, "punkte": [{"datum": d, "saldo_min": m} for d, m in punkte], "plus_min": plus, "minus_min": minus}
        html = node(BAUSTEIN, f"{FUNKTION}({json.dumps(v)})", vorher=STUBS + ZEIT_HELFER)
        self.assertNotIn("NaN", html)
        self.assertNotIn("undefined", html)
        return svg_teile(html)

    def jahr_woechentlich(self, jahr: int, saldo=lambda i: i * 30) -> list:
        """Ein Punkt je Freitag des ganzen Jahres (Saldo wächst um 30 min je Woche, wenn nicht anders gegeben)."""
        d = datetime.date(jahr, 1, 1)
        while d.weekday() != 4:
            d += datetime.timedelta(days=1)
        punkte, i = [], 0
        while d.year == jahr:
            punkte.append((d.isoformat(), saldo(i)))
            d += datetime.timedelta(days=7)
            i += 1
        return punkte

    def schritt(self, werte: list) -> int:
        """Gemeinsamer Abstand der Stundenwerte; scheitert, wenn er nicht überall gleich ist."""
        abstaende = {b - a for a, b in zip(werte, werte[1:])}
        self.assertEqual(len(abstaende), 1, f"ungleiche Schritte: {werte}")
        return abstaende.pop()

    def pruefe_stundenachse(self, teile: dict) -> list:
        """Gemeinsame Regeln jeder Stundenachse; Rückgabe: Stundenwerte aufsteigend."""
        besch = stunden_beschriftungen(teile)
        werte = [w for w, _ in besch]
        self.assertIn(0, werte, "0 h fehlt")
        self.assertEqual(len(werte), len(set(werte)), f"doppelte Beschriftung: {werte}")
        self.assertTrue(BESCHRIFTUNGEN_MIN <= len(werte) <= BESCHRIFTUNGEN_MAX, f"Anzahl {len(werte)}: {werte}")
        schritt = self.schritt(werte)
        self.assertIn(schritt, SCHRITTE)
        self.assertTrue(all(w % schritt == 0 for w in werte), werte)
        # linear: höherer Wert weiter oben, gleiche Abstände in y, alles im Bild
        ys = [t["y"] for _, t in besch]
        self.assertEqual(ys, sorted(ys, reverse=True), "höhere Stunden müssen weiter oben stehen")
        dy = [a - b for a, b in zip(ys, ys[1:])]
        self.assertLess(max(dy) - min(dy), 1.0, f"y-Abstände nicht gleich: {ys}")
        for _, t in besch:
            self.assertTrue(0 <= t["y"] <= teile["hoehe"], t)
            self.assertLessEqual(t["x"], teile["breite"] * LINKER_RAND_ANTEIL, f"Text nicht links: {t}")
            if t["anker"] == "end":
                self.assertGreater(t["x"], 0, f"rechtsbündig am linken Rand läuft aus dem Bild: {t}")
        return werte


class Stundenachse(Grundlage):
    """Waagerechte Hilfslinien mit Beschriftung in Stunden, Schritt passend zum Bereich."""

    def test_beispiel_aus_dem_auftrag_0_bis_100_h_in_20er_schritten(self):
        # Handrechnung: Bereich 0 … 100 h, Schritt 20 → 0, 20, 40, 60, 80, 100 (6 Beschriftungen)
        teile = self.karte([("2026-01-09", 0), ("2026-06-05", 50 * H), ("2026-11-20", 100 * H)])
        self.assertEqual(self.pruefe_stundenachse(teile), [0, 20, 40, 60, 80, 100])

    def test_nur_minus_hat_nur_beschriftungen_bis_null(self):
        # Handrechnung: −30 h … 0 → Schritt 5 oder 10, alle Werte ≤ 0, tiefster ≤ −20 h
        teile = self.karte([("2026-01-09", -10 * H), ("2026-06-05", -30 * H), ("2026-11-20", -20 * H)])
        werte = self.pruefe_stundenachse(teile)
        self.assertTrue(all(w <= 0 for w in werte), werte)
        self.assertLessEqual(min(werte), -20)

    def test_minuszeichen_steht_vor_negativen_stunden(self):
        teile = self.karte([("2026-01-09", -40 * H), ("2026-11-20", -5 * H)])
        texte = [t["text"] for w, t in stunden_beschriftungen(teile) if w < 0]
        self.assertTrue(texte)
        self.assertTrue(all(re.match(r"^\s*[−-]", s) for s in texte), texte)

    def test_kleiner_bereich_0_bis_5_h_in_kleinen_schritten(self):
        # Handrechnung: 0 … 5 h → Schritt 1 (0 … 5) oder 2 (0, 2, 4, evtl. 6); nie nur „0 h“
        teile = self.karte([("2026-01-09", 0), ("2026-11-20", 5 * H)])
        werte = self.pruefe_stundenachse(teile)
        self.assertIn(self.schritt(werte), {1, 2})
        self.assertGreaterEqual(max(werte), 4)

    def test_ueber_100_h_groessere_schritte(self):
        # Handrechnung: 0 … 250 h → Schritt 50 (0 … 250, 6 Beschriftungen) oder 100; nie 10er/20er (zu viele)
        teile = self.karte([("2026-01-09", 0), ("2026-11-20", 250 * H)])
        werte = self.pruefe_stundenachse(teile)
        self.assertGreaterEqual(self.schritt(werte), 50)
        self.assertGreaterEqual(max(werte), 200)

    def test_sehr_grosser_bereich_bleibt_lesbar(self):
        teile = self.karte([("2026-01-09", -100 * H), ("2026-11-20", 1000 * H)])
        werte = self.pruefe_stundenachse(teile)
        self.assertLess(min(werte), 0)
        self.assertGreaterEqual(max(werte), 500)

    def test_plus_und_minus_mit_gleichem_schritt_durch_null(self):
        # Handrechnung: −20 h … +45 h (Grenzen +40 h / −10 h) → z. B. −20, 0, 20, 40 oder −20, −10, … 40; Schritt über 0 hinweg gleich
        teile = self.karte([("2026-01-09", -20 * H), ("2026-11-20", 45 * H)], plus=40 * H, minus=10 * H)
        werte = self.pruefe_stundenachse(teile)
        self.assertLessEqual(min(werte), -10)
        self.assertGreaterEqual(max(werte), 40)

    def test_grenze_vergroessert_den_bereich_der_achse(self):
        # Konto 0 … 20 h, Grenze bei +40 h (nah genug, gzAchse): die Grenze steht im Bild, die Achse reicht bis mindestens 40 h
        teile = self.karte([("2026-01-09", 0), ("2026-11-20", 20 * H)], plus=40 * H)
        self.assertGreaterEqual(max(self.pruefe_stundenachse(teile)), 40)

    def test_ferne_grenze_folgt_den_daten(self):
        # D4 (Plan 09.12.2026): Konto nur 0 … 3 h, Grenze bei +40 h: die Achse folgt den Daten, die Grenze steht als Pfeil am Rand
        teile = self.karte([("2026-01-09", 0), ("2026-11-20", 3 * H)], plus=40 * H)
        self.assertLess(max(self.pruefe_stundenachse(teile)), 20)

    def test_alles_null_ohne_grenzen_bricht_nicht(self):
        teile = self.karte([("2026-01-09", 0), ("2026-11-20", 0)])
        werte = [w for w, _ in stunden_beschriftungen(teile)]
        self.assertIn(0, werte)

    def test_ein_einziger_punkt(self):
        teile = self.karte([("2026-03-06", 12 * H)])
        self.pruefe_stundenachse(teile)


class Hilfslinien(Grundlage):
    """Nulllinie deutlich, Hilfslinien dezent und eigene Klasse, Grenzlinien bleiben gestrichelt und unterscheidbar."""

    def setUp(self):
        """Rendert eine Karte mit einem Minus- und einem Plus-Punkt und beiden Grenzen."""
        self.teile = self.karte([("2026-01-09", -15 * H), ("2026-11-20", 60 * H)], plus=40 * H, minus=10 * H)

    def test_nulllinie_ist_da(self):
        self.assertTrue([li for li in waagerecht(self.teile) if KLASSE_NULL in li["klasse"].split()])

    def test_jede_stundenbeschriftung_hat_eine_waagerechte_linie(self):
        ys = [li["y1"] for li in waagerecht(self.teile)]
        for wert, t in stunden_beschriftungen(self.teile):
            self.assertTrue(any(abs(y - t["y"]) <= 8 for y in ys), f"{wert} h ohne Linie")

    def test_hilfslinien_haben_eigene_klasse(self):
        bekannte = {KLASSE_NULL, KLASSE_GRENZE, KLASSE_DATENLINIE}
        hilfe = [li for li in waagerecht(self.teile) if not bekannte & set(li["klasse"].split())]
        self.assertGreaterEqual(len(hilfe), 2, "keine eigenen Stunden-Hilfslinien")
        self.assertTrue(all(li["klasse"] for li in hilfe), "Hilfslinie ohne Klasse (nicht per CSS dezent zu machen)")

    def test_grenzlinien_bleiben_gestrichelt_und_unterscheidbar(self):
        grenzen = [li for li in waagerecht(self.teile) if KLASSE_GRENZE in li["klasse"].split()]
        self.assertEqual(len(grenzen), 2)
        self.assertTrue(all(li["strich"] for li in grenzen))
        hilfe = [li for li in self.teile["linien"] if li not in grenzen and KLASSE_NULL not in li["klasse"].split()]
        for li in hilfe:
            self.assertFalse(li["klasse"] == grenzen[0]["klasse"] and li["strich"] == grenzen[0]["strich"], li)

    def test_grenztexte_bleiben(self):
        texte = " ".join(t["text"] for t in self.teile["texte"])
        self.assertIn("Grenze +40:00", texte)
        self.assertIn("Grenze −10:00", texte)

    def test_alle_linien_im_bild(self):
        for li in self.teile["linien"]:
            for x in (li["x1"], li["x2"]):
                self.assertTrue(-0.05 <= x <= self.teile["breite"] + 0.05, li)
            for y in (li["y1"], li["y2"]):
                self.assertTrue(-0.05 <= y <= self.teile["hoehe"] + 0.05, li)


class KwAchse(Grundlage):
    """x-Achse mit senkrechten Hilfslinien „KW n“ (ISO), Abstand 4 bis 10 KW, an der richtigen Stelle im Jahr."""

    def kw_teile(self, jahr: int) -> dict:
        """Liefert die SVG-Teile einer Karte mit einem Punkt je Woche des Jahres."""
        return self.karte(self.jahr_woechentlich(jahr), jahr=jahr)

    def pruefe_kw(self, jahr: int):
        """Prüft Zahl, Bereich und Lage der KW-Beschriftungen im Jahr und liefert (SVG-Teile, Beschriftungen)."""
        teile = self.kw_teile(jahr)
        kws = kw_beschriftungen(teile)
        self.assertGreaterEqual(len(kws), 5, f"zu wenige KW-Beschriftungen im Jahr {jahr}")
        striche = [li["x1"] for li in senkrecht(teile)]
        for n, t in kws:
            self.assertTrue(1 <= n <= 53, n)
            self.assertTrue(0 <= t["x"] <= teile["breite"], t)
            x = min(striche, key=lambda s: abs(s - t["x"]), default=None)
            self.assertIsNotNone(x, "keine senkrechten Hilfslinien")
            self.assertLessEqual(abs(x - t["x"]), 12, f"KW {n} ohne Linie")
            # Datum an der Linie liegt in der ISO-Woche n (± 1 Tag Rundung)
            tag = datum_bei_x(jahr, x, teile["breite"])
            nahe = {(tag + datetime.timedelta(days=d)).isocalendar()[1] for d in (-1, 0, 1)}
            self.assertIn(n, nahe, f"KW {n} bei x={x} liegt am {tag} (ISO-KW {tag.isocalendar()[1]})")
        return teile, kws

    def test_kw_2026_ganzes_jahr(self):
        self.pruefe_kw(2026)

    def test_kw_2027_jahr_beginnt_in_kw_53(self):
        # 01.01.2027 ist ein Freitag → ISO-KW 53 (von 2026); KW 1 beginnt erst am 04.01.2027
        self.pruefe_kw(2027)

    def test_kw_2021_jahr_beginnt_in_kw_53_des_vorjahrs(self):
        # 01.01.2021 ist ein Freitag → KW 53 von 2020
        self.pruefe_kw(2021)

    def test_kw_2022_jahr_beginnt_in_kw_52_des_vorjahrs(self):
        # 01.01.2022 ist ein Samstag → KW 52 von 2021
        self.pruefe_kw(2022)

    def test_kw_2024_schaltjahr(self):
        self.pruefe_kw(2024)

    def test_kw_abstand_je_gruppe_4_bis_10(self):
        # Gruppen nach Klasse: Handy und Rechner dürfen eigene Beschriftungen mit eigener Klasse haben
        _, kws = self.pruefe_kw(2026)
        gruppen = {}
        for n, t in kws:
            gruppen.setdefault(t["klasse"], []).append(n)
        for klasse, nummern in gruppen.items():
            abstaende = [(b - a) % 53 or 53 for a, b in zip(nummern, nummern[1:])]
            self.assertTrue(abstaende, klasse)
            self.assertTrue(all(KW_ABSTAND_MIN <= a <= KW_ABSTAND_MAX for a in abstaende), f"{klasse}: {nummern}")
            self.assertLessEqual(max(abstaende) - min(abstaende), 1, f"{klasse}: ungleichmäßig {nummern}")

    def test_kw_beschriftung_auch_bei_wenigen_punkten(self):
        # Achse gilt fürs ganze Jahr, nicht nur für die Tage mit Punkten
        teile = self.karte([("2026-01-09", 0), ("2026-02-06", 2 * H)])
        self.assertGreaterEqual(len(kw_beschriftungen(teile)), 5)

    def test_kw_texte_ueberdecken_sich_nicht(self):
        teile, kws = self.pruefe_kw(2026)
        gruppen = {}
        for _, t in kws:
            gruppen.setdefault(t["klasse"], []).append(t["x"])
        for xs in gruppen.values():
            self.assertTrue(all(b - a >= 20 for a, b in zip(xs, xs[1:])), xs)


if __name__ == "__main__":
    unittest.main()
