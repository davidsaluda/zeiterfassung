# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging 29.11.2026, Team Oberfläche2: Befunde der unabhängigen Prüfung (Startfehler ohne Technik, aria-invalid im Tag-Formular,
„Version“ nur einmal, „Gehen um … Uhr gebucht“ wie „Kommen um … Uhr gebucht“)."""
import datetime
import json
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from webtext import block, lesen  # noqa: E402
from test_uebersicht_kacheln import MIT_NODE, node  # noqa: E402
from routen import routen_zeiten  # noqa: E402
from daten import konfig, stempel  # noqa: E402
from tests.vorlage import frisch  # noqa: E402
from test_ui_abwesenheit import ZEIT_HELFER  # noqa: E402
from test_ui_zeit import STUBS  # noqa: E402
from test_ui_zeit import node as node_zeit  # noqa: E402

WURZEL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def mobil_start() -> str:
    """Startskript der Web-App ohne Server (mobil/web/start.js)."""
    with open(os.path.join(WURZEL, "mobil", "web", "start.js"), encoding="utf-8") as f:
        return f.read()


class StartFehler(unittest.TestCase):
    """Prüft, dass ein Startfehler ohne technische Einzelheiten angezeigt wird."""
    def test_startfehler_ohne_technik(self):
        """Der rohe Fehlertext steht nur in der Konsole, die Starttafel zeigt einen Satz für Menschen."""
        zeile = next(z for z in mobil_start().splitlines() if "los().catch(" in z)
        self.assertIn("console.error(e)", zeile)
        self.assertNotIn("e.message", zeile)
        self.assertIn("halt(START_FEHLER)", zeile)


class TagFormularUngueltig(unittest.TestCase):
    """Prüft, dass Gehen vor Kommen im Tagesformular das Feld markiert."""
    def test_gehen_vor_kommen_markiert_feld(self):
        """Live-Hinweis „Gehen muss nach Kommen liegen“ (#e-kg): das Feld Gehen gilt als fehlerhaft und nennt den Hinweis; danach wieder gültig."""
        tb = lesen("bausteine/tagblatt.js")
        helfer = block(tb, "const gehenUngueltig =")
        for teil in ('"aria-invalid", "true"', '"aria-describedby", "e-kg"', 'removeAttribute("aria-invalid")'):
            self.assertIn(teil, helfer)
        rechnen = block(tb, "const kgRechnen =")
        fehler = rechnen.index("„Gehen“ muss nach „Kommen“ liegen")
        self.assertIn("gehenUngueltig(true)", rechnen[fehler - 120:fehler])
        self.assertTrue(rechnen.splitlines()[1].strip().startswith("gehenUngueltig(false)"))   # zuerst zurücksetzen, auch für die Wege mit frühem return


class UeberDieApp(unittest.TestCase):
    """Prüft, dass „Über die App“ die Version nur einmal beschriftet."""
    def test_version_nur_einmal_beschriftet(self):
        k = block(lesen("seiten/einstellungen_ueber.js"), "async function einstUeber(")
        self.assertEqual(len(re.findall(r">Version<", k)), 1, k)
        self.assertIn("<span>Versionsnummer</span>", k)


class ProfilSpaeterAenderbar(unittest.TestCase):
    """Prüft, dass das Profil nach dem Assistenten später änderbar ist."""
    def test_weg_nach_dem_assistenten(self):
        """Entscheidung 29.11.2026: Die HO-Profil-Auswahl kommt im Assistenten nur einmal; der Schritt nennt den Weg, unter Einstellungen
        lässt sich ein Profil später anwenden und der Homeoffice-Modus einzeln ändern."""
        self.assertIn('Ändern kannst du das später unter ${weg("einstellungen", "module")}', lesen("seiten/start.js"))
        self.assertIn('api("PUT", "/konfig", {modus: "ab_heute", werte: x.werte})', block(lesen("seiten/einstellungen_module.js"), "async function profilAnwenden("))
        self.assertIn('<select id="r-hm"', lesen("seiten/einstellungen_arbeitszeit.js"))


class GehenText(unittest.TestCase):
    """Prüft den Text beim Gehen und bei der Pause: dieselbe Quelle für die Zeit wie bei Kommen und Dienst."""
    def test_dienst_wie_kommen(self):
        t = routen_zeiten.AUSGEBUCHT.format(zeit=datetime.datetime(2026, 11, 29, 16, 5), gebucht="08:05")
        self.assertEqual(t, "Gehen um 16:05 Uhr gebucht · 08:05 Std.")

    @MIT_NODE
    def test_oberflaeche_wie_dienst(self):
        """Die Zeit kommt aus dem gebuchten Ende der Antwort (r.ende), nicht aus der Uhr des Geräts; auch nach Mitternacht."""
        self.assertEqual(node("gehenText({ende: '2026-11-29T16:05:00', gebucht: '08:05', pause_min: 0})"), "Gehen um 16:05 Uhr gebucht · 08:05 Std.")
        self.assertEqual(node("gehenText({ende: '2026-11-30T00:00:00', gebucht: '08:35', pause_min: 30})"), "Gehen um 00:00 Uhr gebucht · 08:35 Std. (Pause 00:30).")

    @MIT_NODE
    def test_pause_wie_gehen(self):
        """„Pause“ bucht Gehen und meldet es im selben Satzbau: „Pause um … Uhr gebucht · … Std.“."""
        self.assertEqual(node("gehenText({ende: '2026-11-29T12:00:00', gebucht: '04:00', pause_min: 0}, STEMPEL_PAUSE)"), "Pause um 12:00 Uhr gebucht · 04:00 Std.")

    @MIT_NODE
    def test_pause_ohne_zusatz_der_pflichtpause(self):
        """Nach „Pause“ kein „(Pause 00:30)“ dahinter: zweimal „Pause“ in einem Satz verwirrt; die Pflichtpause zeigt der Tag."""
        self.assertEqual(node("gehenText({ende: '2026-11-29T14:30:00', gebucht: '06:00', pause_min: 30}, STEMPEL_PAUSE)"), "Pause um 14:30 Uhr gebucht · 06:00 Std.")

    def test_eine_quelle_fuer_die_zeit(self):
        """Toast und Leiste nach Gehen und Pause nutzen nur die Antwort des Dienstes (gehenText(r …)), nie die lokale Uhr."""
        uhr = lesen("stempeluhr.js")
        for name in ("async function schnellGehen(", "async function gehenSenden(", "async function pauseMachen("):
            k = block(uhr, name)
            self.assertRegex(k, r"gehenText\(r[,)]", name)
        self.assertNotIn("seit ${seit} Uhr ·", uhr)

    def test_alter_text_weg(self):
        for datei in ("stempeluhr.js", "seiten/hilfe.js"):
            self.assertNotRegex(lesen(datei), r"Ausgebucht um|\} bis \$\{bis\} Uhr", datei)


class GehenTextGebucht(unittest.TestCase):
    """routen_zeiten.ausbuchen: der Rückgängig-Text nennt die gebuchte Gehen-Zeit (Ende von Hand) und die Pause wie gehenText, nicht die Uhr beim Absenden."""

    def setUp(self):
        """Legt eine frische Testdatenbank an und setzt die Einstellungen zurück."""
        self.db = frisch()
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)

    def gehen(self, beginn: str, ende: str, pause, jetzt: datetime.datetime) -> str:
        """Bucht ein und aus (Tag 05.03.2030, ein Dienstag) und gibt den Text der Rückgängig-Leiste zurück."""
        stempel.start(self.db, "ho", jetzt.replace(hour=int(beginn[:2]), minute=int(beginn[3:])), beginn)
        return routen_zeiten.ausbuchen(self.db, {"ende": ende, "pause": pause}, jetzt)["rueckgaengig"]["text"]

    def test_ende_von_hand_mit_pause(self):
        t = self.gehen("08:00", "16:35", 30, datetime.datetime(2030, 3, 5, 23, 2))
        self.assertEqual(t, "Gehen um 16:35 Uhr gebucht · 08:05 Std. (Pause 00:30).")

    def test_ohne_ende_gilt_die_minute_des_gehens(self):
        t = self.gehen("08:00", "", 0, datetime.datetime(2030, 3, 5, 8, 1, 59))
        self.assertEqual(t, "Gehen um 08:01 Uhr gebucht · 00:01 Std.")

    def test_null_minuten(self):
        konfig.setzen({"regelzeit_an": False})
        t = self.gehen("00:00", "00:00", 0, datetime.datetime(2030, 3, 5, 0, 5))
        self.assertEqual(t, "Nichts gebucht: Kommen und Gehen in derselben Minute.")      # Abnahme 30.11.2026: es entsteht kein Tag


@MIT_NODE
class GrenzenTexte(unittest.TestCase):
    """Gleitzeit-Verlauf mit sehr großem Minus (Prüfzustand start/sicherung-rot: erster Eintrag vor 181 Tagen, danach nichts): die Linien
    „Grenze +40:00“ und „Grenze −40:00“ liegen dicht beieinander; ihre Texte dürfen sich nicht überdecken."""

    def text_ys(self, minus_saldo):
        """Liefert die y-Lagen der Grenz-Texte im Gleitzeit-Verlauf und die Schriftgröße."""
        v = {"jahr": 2026, "punkte": [{"datum": "2026-06-01", "saldo_min": 0}, {"datum": "2026-11-29", "saldo_min": minus_saldo}],
             "plus_min": 2400, "minus_min": 2400}
        bild, schrift = node_zeit("bausteine/gleitzeit_verlauf.js", f"[gzBildSvg({json.dumps(v)}, 480), GZ_SCHRIFT]", vorher=STUBS + ZEIT_HELFER)
        return [float(y) for y in re.findall(r'<text class="grenze-(?:text|pfeil)" x="[\d.]+" y="([\d.]+)"', bild)], schrift

    def test_dicht_beieinander_ohne_ueberdecken(self):
        (oben, unten), schrift = self.text_ys(-60000)          # −1000 Stunden
        self.assertGreaterEqual(unten - oben, schrift)

    def test_normal_unveraendert_ueber_der_linie(self):
        (oben, unten), schrift = self.text_ys(-600)
        self.assertGreater(unten - oben, 2 * schrift)


if __name__ == "__main__":
    unittest.main()


@MIT_NODE
class KwTextAmRand(unittest.TestCase):
    """Befund test_gegen_kacheln (Schrift 200 %, Kachel Gleitzeit): ein KW-Text kurz vor dem rechten Rand stand mittig und ragte mit seiner halben
    Breite aus der Kachel. Seit dem Merge designabdeckung (30.11.2026) rückt ein mittiger Text nur um den Überstand ins Bild (gzBildSvg, lage);
    ganz nach innen ausgerichtet stieß „KW 51“ bei 12 px an „KW 41“ und fiel weg."""

    def anker(self, x):
        """gzAnker für die Fläche 40..340 bei x."""
        return node_zeit("bausteine/gleitzeit_verlauf.js", f"gzAnker({x}, 40, 340)", vorher=STUBS + ZEIT_HELFER)

    def test_am_rand_nach_innen_sonst_mittig(self):
        self.assertEqual([self.anker(45), self.anker(335), self.anker(320)], ["start", "end", "middle"])

    def test_breiter_text_rueckt_um_den_ueberstand(self):
        v = {"jahr": 2026, "punkte": [{"datum": "2026-12-28", "saldo_min": 0}], "plus_min": 0, "minus_min": 0}
        bild = node_zeit("bausteine/gleitzeit_verlauf.js", f"gzBildSvg({json.dumps(v)}, 311, 12)", vorher=STUBS + ZEIT_HELFER)
        breite = len("KW 51") * 0.6 * 12
        self.assertIn(f'<text x="{311 - breite / 2:.1f}" y=', bild.split(">KW 51<")[0].rsplit("<g ", 1)[1])
        self.assertIn('text-anchor="middle">KW 51<', bild)


@MIT_NODE
class UnruheBelegen(unittest.TestCase):
    """Punkt 6 (Wiki-Bild quote-ampeln nur zeitweise unruhig): Wird ein Ausschnitt nach allen Aufnahmen nicht ruhig, legt die Prüfung alle
    Aufnahmen zum Vergleich ab und nennt die laufenden Animationen; Bilder und Befunde bleiben unverändert."""

    def test_aufnahmen_und_animationen(self):
        from test_werkzeug_2911 import mjs_funktion, node_json
        prog = mjs_funktion("async function unruheBelegen(") + """
const ABWEICHUNG = new URL("file:///abw/"), geschrieben = [], warnungen = [];
const writeFileSync = (u, b) => geschrieben.push(u.href.split("/").pop() + ":" + b.toString());
const js = async () => ["dash ampel-ein"];
console.warn = t => warnungen.push(t);
unruheBelegen("web-1280-dunkel--start-quote-ampeln--wiki-quote-ampeln.jpg", ["YQ==", "Yg=="]).then(() => console.log(JSON.stringify({geschrieben, warnungen})));"""
        r = node_json(prog)
        self.assertEqual(r["geschrieben"], ["unruhig-web-1280-dunkel--start-quote-ampeln--wiki-quote-ampeln-1.jpg:a",
                                            "unruhig-web-1280-dunkel--start-quote-ampeln--wiki-quote-ampeln-2.jpg:b"])
        self.assertIn("dash ampel-ein", r["warnungen"][0])

    def test_aufnehmen_belegt_nur_bei_unruhe(self):
        from test_werkzeug_2911 import mjs_funktion
        self.assertIn("if (bilder.length >= RASTER_VERSUCHE && !bilder.slice(0, -1).includes(bilder.at(-1))) await unruheBelegen(name, bilder).catch(",
                      mjs_funktion("async function aufnehmen("))
