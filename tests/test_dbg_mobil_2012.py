# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging 20.12.2026, Bereich mobil/: Funde aus dem Durchgang durch die Android-Hülle und den Web-Starter."""
import os
import sys
import unittest

STAMM = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(STAMM, "mobil", "web"))
import web_start  # noqa: E402

JAVA = os.path.join(STAMM, "mobil", "android", "app", "src", "main", "java", "de", "zeiterfassung", "app")
RES = os.path.join(STAMM, "mobil", "android", "app", "src", "main", "res", "values", "strings.xml")


def lesen(*teile):
    """Liest eine Datei als Text."""
    with open(os.path.join(*teile), encoding="utf-8") as datei:
        return datei.read()


class WebStartSteuerzeichen(unittest.TestCase):
    """web_start.anfrage nimmt in Inhaltsart und Cookie keine Steuerzeichen an (auch keine C1-Zeichen und Zeilentrenner von Unicode)."""

    def test_c1_und_zeilentrenner_abgelehnt(self):
        for zeichen in ("\x80", "\x85", "\x9f", "\u2028", "\u2029", "\x7f", "\r", "\n", "\x00"):
            for feld in ("typ", "cookie"):
                with self.subTest(zeichen=repr(zeichen), feld=feld), self.assertRaises(ValueError):
                    web_start.anfrage("GET", "/", **{feld: "a" + zeichen + "b"})

    def test_umlaute_und_leerzeichen_bleiben_erlaubt(self):
        self.assertTrue(web_start.SICHER_MIT_LEER.fullmatch("text/plain; charset=utf-8 äöüß €"))


class OrdnerWahlOhneAbsturz(unittest.TestCase):
    """Die Ordnerwahl stürzt nicht ab, wenn der Anbieter keine bleibende Freigabe erteilt."""

    def test_take_persistable_wird_abgefangen(self):
        java = lesen(JAVA, "MainActivity.java")
        stelle = java.index("takePersistableUriPermission")
        self.assertIn("catch (SecurityException", java[stelle - 200:stelle + 600])
        self.assertIn("ordner_fehler", lesen(RES))


class ErinnerungEinmalZeigen(unittest.TestCase):
    """Erinnerung.zeigen ist die einzige Stelle, die den Merker GEZEIGT prüft und setzt: Im kalten Prozess starten GENAU und RUHE je einen Faden (kaltSynchronisieren),
    beide fragen vor dem Sync und zeigen danach; ohne Sperre und Prüfung in zeigen selbst käme die Benachrichtigung doppelt (mit Ton)."""

    def test_zeigen_ist_gesperrt_und_prueft_gezeigt(self):
        java = lesen(JAVA, "Erinnerung.java")
        kopf = java.index("static synchronized void zeigen(Context c)")
        rumpf = java[kopf:java.index("m.notify(MELDUNG_ID", kopf)]
        self.assertIn("gezeigt(c) == geplanterZeitpunkt(c)", rumpf)


if __name__ == "__main__":
    unittest.main()
