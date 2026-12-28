# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Durchgang 2 (25.12.2026) zu den Änderungen aus Durchgang 1 an der Android-Hülle (Wolke, Widget, MainActivity).
Die Java-Abläufe nutzen die Attrappen aus test_gegen_dbg_2512_android (javac übersetzt die echten Klassen, je Test ein eigener Java-Prozess);
MainActivity wird nur als Text geprüft."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_gegen_dbg_2512_android import ABLAEUFE, ATTRAPPEN, ECHT, FRIST, JAVA, JDK, _r_klasse  # noqa: E402
from test_sicherheit_android import HAUPT, _lesen, _ohne_kommentare, _rumpf  # noqa: E402

DEFAULT_ZEILE = '            default: throw new IllegalArgumentException(a[0]);'

# Weitere Abläufe, vor „default“ eingefügt. Jeder druckt Zeilen „schlüssel=wert“.
NEUE_ABLAEUFE = """
            case "pause_tagesgrenze": {                       // Mitternacht: erste Millisekunde von heute gilt, die davor nicht
                java.util.Calendar k = java.util.Calendar.getInstance(); k.set(java.util.Calendar.HOUR_OF_DAY, 0); k.set(java.util.Calendar.MINUTE, 0);
                k.set(java.util.Calendar.SECOND, 0); k.set(java.util.Calendar.MILLISECOND, 0);
                long heute0 = k.getTimeInMillis();
                uhr(0, "", heute0); widget(); aus("zeile", "heute");
                uhr(0, "", heute0 - 1); widget(); aus("zeile", "gestern"); break; }
            case "ohne_zeit_zweimal":
                ablegen(SELBST, "s1"); Ordner.lege(FREMD, "f1", null); aus("erst", uebertragen()); Ordner.lege(FREMD, "f2", null); aus("zweit", uebertragen()); aus("lokal", lokal(FREMD));
                Ordner.D.remove(FREMD); aus("dritt", uebertragen()); aus("weg", lokal(FREMD)); break;
            case "nie_geholt_bleibt":
                ablegen(SELBST, "s1"); ablegen(FREMD, "von-hand"); aus("ok", uebertragen()); aus("lokal", lokal(FREMD)); break;
            case "nur_sicherung_im_ordner":
                ablegen(SICHERUNG, "b1"); Ordner.lege(FREMD, "f1", 5L); uebertragen(); aus("vorher", lokal(FREMD));
                Ordner.D.remove(FREMD); aus("ok", uebertragen()); aus("lokal", lokal(FREMD)); aus("sicherung", fern(SICHERUNG)); break;
            case "zwei_fremde_einer_weg":
                ablegen(SELBST, "s1"); Ordner.lege(FREMD, "f1", 5L); Ordner.lege("abgleich-1111111111111111.zsich", "g1", 6L); uebertragen();
                Ordner.D.remove(FREMD); aus("ok", uebertragen()); aus("weg", lokal(FREMD)); aus("bleibt", lokal("abgleich-1111111111111111.zsich")); break;
            case "lokal_entfernt_ohne_zeit":
                Ordner.lege(FREMD, "f1", null); uebertragen(); Files.delete(hier(FREMD));
                aus("ok", uebertragen()); aus("fern", fern(FREMD)); break;
            case "lokal_entfernt_mit_zeit":
                Ordner.lege(FREMD, "f1", 5L); uebertragen(); Files.delete(hier(FREMD));
                aus("ok", uebertragen()); aus("fern", fern(FREMD)); aus("lokal", lokal(FREMD)); break;
"""

_bau = {}


def setUpModule():
    """Übersetzt die echten Klassen mit den zusätzlichen Abläufen gegen die Attrappen."""
    if not JDK:
        return
    ordner = tempfile.mkdtemp()
    unittest.addModuleCleanup(shutil.rmtree, ordner, ignore_errors=True)
    echt = {f"de/zeiterfassung/app/{n}": re.sub(r"\b(\w+)\.renameTo\((\w+)\)", r"Ablauf.umbenennen(\1, \2)", _lesen(JAVA, n)) for n in ECHT}
    ablauf = ABLAEUFE.replace(DEFAULT_ZEILE, NEUE_ABLAEUFE + DEFAULT_ZEILE)
    dateien = {**ATTRAPPEN, **echt, "de/zeiterfassung/app/Ablauf.java": ablauf, "de/zeiterfassung/app/R.java": _r_klasse("".join(echt.values()))}
    for name, text in dateien.items():
        pfad = os.path.join(ordner, name)
        os.makedirs(os.path.dirname(pfad), exist_ok=True)
        with open(pfad, "w", encoding="utf-8") as f:
            f.write(text)
    _bau["klassen"] = os.path.join(ordner, "klassen")
    lauf = subprocess.run(["javac", "-nowarn", "-encoding", "UTF-8", "-d", _bau["klassen"], *dateien], cwd=ordner, capture_output=True, text=True, timeout=FRIST)
    if lauf.returncode:
        raise AssertionError("Ablauf passt nicht zu den Attrappen:\n" + lauf.stderr[:3000])


@unittest.skipUnless(JDK, "kein JDK")
class JavaLauf(unittest.TestCase):
    """Ein Ablauf in einem frischen Java-Prozess (wie ein kalter App-Prozess)."""

    def ablauf(self, name: str, *mehr: str) -> list:
        """Führt den Ablauf name aus. Rückgabe: seine gedruckten Zeilen als Liste von (schlüssel, wert), in der Reihenfolge."""
        with tempfile.TemporaryDirectory() as daten:
            lauf = subprocess.run(["java", "-Duser.timezone=Europe/Berlin", "-cp", _bau["klassen"], "de.zeiterfassung.app.Ablauf", name, daten, *mehr],
                                  capture_output=True, text=True, timeout=FRIST)
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        return [tuple(z.split("=", 1)) for z in lauf.stdout.splitlines()]


class WidgetPauseTagesgrenze(JavaLauf):
    """Widget.pauseBeginn: Mitternacht ist die Grenze, 0 Minuten Abstand zur Grenze zählt noch als heute."""

    def test_erste_millisekunde_von_heute_gilt_die_davor_nicht(self):
        """Pause genau um 00:00:00.000 heute: Weiter sichtbar. Eine Millisekunde früher (gestern): wie keine Pause."""
        zeilen = self.ablauf("pause_tagesgrenze")
        sichtbar = [w for k, w in zeilen if k == "sichtbar"]
        self.assertEqual(sichtbar, ["[widget_kopf, widget_weiter]", "[widget_kommen_dst, widget_kommen_ho, widget_kopf]"])


class WolkeOhneAenderungszeit(JavaLauf):
    """Anbieter ohne Änderungszeit: der Merker „?“ darf nie als „unverändert“ gelten, aber auch nichts Fremdes löschen."""

    def test_neuer_stand_kommt_und_entferntes_geraet_verschwindet(self):
        """Zweimal ohne Zeit: der zweite Stand kommt an; ist die Datei im Ordner weg, geht auch die Kopie."""
        aus = dict(self.ablauf("ohne_zeit_zweimal"))
        self.assertEqual(aus, {"erst": "true", "zweit": "true", "lokal": "f2", "dritt": "true", "weg": "fehlt"})

    def test_lokal_entferntes_geraet_kehrt_ohne_zeit_zurueck_und_bleibt_im_ordner(self):
        """Dokumentierter Kompromiss (Wolke.UNBEKANNT): ohne bekannte Zeit wird im Ordner nie gelöscht, das Gerät kommt beim nächsten Lauf wieder."""
        self.assertEqual(dict(self.ablauf("lokal_entfernt_ohne_zeit")), {"ok": "true", "fern": "f1"})

    def test_lokal_entferntes_geraet_wird_mit_zeit_auch_im_ordner_entfernt(self):
        """Gegenprobe: mit bekannter, gleicher Zeit gilt „Gerät entfernen“ auch im Ordner (kein Rückkehrer)."""
        self.assertEqual(dict(self.ablauf("lokal_entfernt_mit_zeit")), {"ok": "true", "fern": "fehlt", "lokal": "fehlt"})


class WolkeFremdeEntfernte(JavaLauf):
    """fremdeEntfernte: löscht nur die Kopie, die wir selbst geholt haben und die im Ordner fehlt."""

    def test_nie_geholte_datei_bleibt(self):
        """Ohne Merker ab (Datei kam auf anderem Weg) löscht das Synchronisieren nichts."""
        self.assertEqual(dict(self.ablauf("nie_geholt_bleibt")), {"ok": "true", "lokal": "von-hand"})

    def test_ordner_nur_mit_eigener_sicherung_loescht_trotzdem_die_entfernte_kopie(self):
        """Der Ordner ist nicht leer (eigene Sicherung): das Entfernen des anderen Geräts gilt, die Sicherung bleibt im Ordner."""
        self.assertEqual(dict(self.ablauf("nur_sicherung_im_ordner")), {"vorher": "f1", "ok": "true", "lokal": "fehlt", "sicherung": "b1"})

    def test_nur_das_entfernte_geraet_verschwindet(self):
        """Zwei fremde Geräte, eines entfernt: das andere bleibt in der Liste."""
        self.assertEqual(dict(self.ablauf("zwei_fremde_einer_weg")), {"ok": "true", "weg": "fehlt", "bleibt": "g1"})


class MainActivityDurchgang1(unittest.TestCase):
    """Text-Prüfungen an MainActivity.java (ohne Android-Laufzeit)."""

    def setUp(self):
        """Liest MainActivity.java ohne Kommentare."""
        self.java = _ohne_kommentare(_lesen(JAVA, "MainActivity.java"))

    def test_wiederhergestellter_kurzbefehl_geht_durch_die_feste_liste(self):
        """Der gesicherte Zustand ist nicht vertrauenswürdig (Prozesstod, fremdes Paket): nur eine Konstante aus KURZBEFEHLE darf in kurzbefehlOffen landen."""
        rumpf = _rumpf(self.java, "protected void onCreate(Bundle zustand)")
        self.assertRegex(rumpf, r"kurzbefehlOffen\s*=\s*festerKurzbefehl\(\s*zustand\.getString\(")
        zuweisungen = re.findall(r"\bkurzbefehlOffen\s*(?<![=!])=(?!=)\s*([^;]+);", self.java)
        erlaubt = [z for z in zuweisungen if z.strip() == "null" or z.strip() in ("fest",) or z.strip().startswith("festerKurzbefehl(")]
        self.assertEqual(sorted(zuweisungen), sorted(erlaubt), "kurzbefehlOffen bekommt einen ungeprüften Wert")

    def test_intent_kurzbefehl_nur_beim_ersten_aufbau(self):
        """Mit gesichertem Zustand käme derselbe Intent noch einmal: dann würde ein schon ausgeführter Kurzbefehl doppelt gebucht."""
        rumpf = _rumpf(self.java, "protected void onCreate(Bundle zustand)")
        self.assertRegex(rumpf, r"if \(zustand == null\) \{\s*kurzbefehlMerken\(getIntent\(\)\);")

    def test_hinweis_ohne_dateiauswahl_ist_in_strings_und_wird_benutzt(self):
        """R.string.keine_dateiauswahl muss es geben (sonst baut die Hülle nicht) und genau einmal definiert sein."""
        strings = _lesen(HAUPT, os.path.join("res", "values", "strings.xml"))
        self.assertEqual(len(re.findall(r'name="keine_dateiauswahl"', strings)), 1)
        self.assertIn("R.string.keine_dateiauswahl", self.java)

    def test_zweite_kamera_anfrage_laesst_die_erste_nicht_haengen(self):
        """Fragt die Seite zweimal nach der Kamera, bevor die Person den Dialog beantwortet hat (QR-Dialog zu und wieder auf), wird kameraAnfrage
        überschrieben: die erste PermissionRequest bliebe unbeantwortet, der Kamera-Zugriff der Seite hängt. Die alte Anfrage muss verneint werden."""
        stelle = self.java.index("kameraAnfrage = anfrage;")
        davor = self.java[max(0, stelle - 400):stelle]
        self.assertRegex(davor, r"kameraAnfrage\s*!=\s*null[\s\S]*kameraAntworten\(kameraAnfrage,\s*false\)", "kameraAnfrage wird ohne Antwort überschrieben")

    def test_kamera_verweigert_verneint_und_vergisst(self):
        """Kamera verweigert: die Seite bekommt deny() und die Anfrage wird freigegeben (Gegenprobe zum Überschreiben)."""
        rumpf = _rumpf(self.java, "public void onRequestPermissionsResult(")
        self.assertIn("kameraAntworten(kameraAnfrage, false)", rumpf)
        self.assertIn("kameraAnfrage = null", rumpf)

    def test_zurueck_geste_wird_nach_meldung_abgemeldet(self):
        """Nach der Fehlermeldung (kein WebView mehr) darf keine Zurück-Geste angemeldet bleiben, sonst fände sie `web` nicht."""
        rumpf = _rumpf(self.java, "private void startFehlerZeigen()")
        self.assertLess(rumpf.index("web = null"), rumpf.index("zurueckAktualisieren()"))

    def test_systemschrift_und_thema_ohne_neuaufbau(self):
        """Große Schrift und dunkles Thema des Systems: configChanges im Manifest, damit kein Neuaufbau einen wartenden Kurzbefehl oder Dialog trifft."""
        manifest = _lesen(HAUPT, "AndroidManifest.xml")
        for art in ("fontScale", "uiMode", "orientation", "screenSize"):
            self.assertIn(art, manifest)


if __name__ == "__main__":
    unittest.main()
