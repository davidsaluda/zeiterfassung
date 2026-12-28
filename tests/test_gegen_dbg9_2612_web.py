# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Durchgang 9 der Fehlersuche Web-Oberfläche (26.12.2026): Urlaub-, Krank- und Planen-Blatt über Mitternacht und bei Änderung im
Hintergrund, in echtem Chrome gegen einen Wegwerf-Dienst mit erfundenen Tagen (Treiber und Hilfen aus den Gegentests von Durchgang 4)."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from test_gegen_dbg_2512_web import MIT_BROWSER  # noqa: E402
from test_gegen_dbg4_2612_web import BROWSER, LAUF_MAX_S, MITTERNACHT_JS, NODE, TREIBER_ZONE, MitZone, HANDY  # noqa: E402

HOEHE_STANDARD = "height: 844"                 # Stelle im Treiber, an der die Fensterhöhe steht (ohne sie lässt sich kein niedriges Fenster einstellen)
TREIBER_HOCH = TREIBER_ZONE.replace(HOEHE_STANDARD, "height: A.hoehe", 1)


class MitHoehe(MitZone):
    """MitZone mit wählbarer Fensterhöhe: 400 % Seitenzoom am Rechner ergibt etwa 320 x 256 px, ein Handy im Querformat 667 x 375 px."""

    def hoch(self, skript: str, breite: int, hoehe: int, seite: str = "#/start"):
        """Führt skript in Chrome bei breite x hoehe aus (Rumpf einer async-Funktion mit den Hilfen des Treibers) -> Wert von return."""
        if HOEHE_STANDARD not in TREIBER_ZONE:
            raise AssertionError("Aufbau: Treiber umgebaut, Fensterhöhe nicht mehr zu finden")
        schalter = "file:///" + os.path.join(HIER, "..", "werkzeuge", "pruefen", "chrome_schalter.mjs").replace("\\", "/")
        with tempfile.TemporaryDirectory(prefix="gegen-dbg9-", ignore_cleanup_errors=True) as ordner:
            treiber, auftrag = os.path.join(ordner, "treiber.mjs"), os.path.join(ordner, "auftrag.json")
            with open(treiber, "w", encoding="utf-8") as f:
                f.write(TREIBER_HOCH.replace("@SCHALTER@", schalter))
            with open(auftrag, "w", encoding="utf-8") as f:
                json.dump({"skript": skript, "hash": seite, "breite": breite, "hoehe": hoehe, "medien": [], "zone": "", "schritte": []}, f)
            lauf = subprocess.run([NODE, treiber, BROWSER, os.path.join(ordner, "profil"), f"http://127.0.0.1:{self.port}/", auftrag],
                                  capture_output=True, text=True, encoding="utf-8", timeout=LAUF_MAX_S)
        zeilen = [z for z in lauf.stdout.splitlines() if z.startswith("{")]
        if not zeilen:
            raise AssertionError(f"Treiber ohne Ergebnis: {lauf.stderr[-600:]}")
        aus = json.loads(zeilen[-1])
        if "fehler" in aus:
            raise AssertionError(aus["fehler"])
        return aus.get("wert")

BLATT_LESEN = """const blatt = () => ({offen: __offenesBlatt(), von: planVon, bis: planBis, art: planArt, monat: planMonat,
  gesperrt: [...document.querySelectorAll("#blatt .plan-raster button[disabled]")].map(b => b.dataset.tag), fehler: document.querySelector("#pl-fehler")?.innerText || ""});"""


@MIT_BROWSER
class PlanBlattUeberMitternacht(MitZone):
    """„Urlaub planen“ und „Krank eintragen“ bleiben über Mitternacht offen: Auswahl bleibt, nichts landet auf einem anderen Tag."""

    def test_urlaub_blatt_ueber_die_nacht(self):
        """Blatt offen, Tag 31.12. gewählt, Mitternacht: Auswahl und Blatt bleiben, gesperrt ist danach der 31.12. (heute ist der 01.01.)."""
        r = self.zone(f"""{MITTERNACHT_JS}{BLATT_LESEN}
          await __bis(() => document.querySelector(".pl-neu"), "Knopf fehlt"); planBlattOeffnen(); await __bis(() => document.querySelector("#blatt .plan-raster"), "Raster fehlt");
          __klick('#blatt [data-tag="2026-12-31"]'); await __pause(600); const vorher = blatt();
          await nacht([2026, 12, 31], [2027, 1, 1]); const nachher = blatt();
          return {{vorher, nachher}};""", seite="#/urlaub", breite=HANDY)
        self.assertEqual(r["nachher"]["von"], "2026-12-31", r)
        self.assertNotEqual(r["nachher"]["offen"], "", r)
        self.assertIn("2026-12-31", r["nachher"]["gesperrt"], f"der gestrige Tag muss gesperrt sein: {r}")

    def test_krank_blatt_ueber_die_nacht(self):
        """Krank-Blatt offen, 31.12. gewählt, Mitternacht: Auswahl bleibt; das Fenster „heute plus 7 Tage“ rückt: der 08.01. ist danach wählbar, vorher nicht."""
        r = self.zone(f"""{MITTERNACHT_JS}{BLATT_LESEN}
          await __bis(() => document.querySelector("#inhalt"), "Seite fehlt"); planBlattOeffnen(true); await __bis(() => document.querySelector("#blatt .plan-raster"), "Raster fehlt");
          __klick('#blatt [data-tag="2026-12-31"]'); await __pause(600);
          await nacht([2026, 12, 31], [2027, 1, 1]); planMonatWechseln(1); await __pause(800);
          return blatt();""", seite="#/krank", breite=HANDY)
        self.assertEqual((r["von"], r["art"]), ("2026-12-31", "krank"), r)
        self.assertNotIn("2027-01-08", r["gesperrt"], r)


@MIT_BROWSER
class PlanBlattBeiAenderungImHintergrund(MitZone):
    """Ein Sync im Hintergrund ändert Tage der Auswahl, während das Blatt offen ist: Auswahl bleibt, eine fremde Änderung wird nicht überschrieben."""

    def test_urlaub_ueberschreibt_keinen_fremden_arbeitstag(self):
        """Blatt mit Auswahl 28. bis 30.12., ein anderes Gerät trägt für den 29.12. Arbeitszeit ein (neuZeichnen wie nach dem Sync): Blatt bleibt, Eintragen lässt den 29.12. unberührt."""
        r = self.zone(f"""{BLATT_LESEN}
          await __bis(() => document.querySelector(".pl-neu"), "Knopf fehlt"); planBlattOeffnen(); await __bis(() => document.querySelector("#blatt .plan-raster"), "Raster fehlt");
          __klick('#blatt [data-tag="2026-12-28"]'); await __pause(300); __klick('#blatt [data-tag="2026-12-30"]'); await __pause(800);
          await api("PUT", "/tag", {{datum: "2026-12-29", art: "", ho: "08:00", dst: ""}}); neuZeichnen(); await __pause(1200);
          await __bis(() => document.querySelector("#pl-vorschau[data-fertig]"), "Vorschau fehlt"); await __pause(400);
          const mitten = {{...blatt(), vorschau: document.querySelector("#pl-vorschau").innerText}}; __klick("#pl-ok"); await __pause(1500); await __ruhig();
          return {{mitten}};""", seite="#/urlaub", breite=HANDY)
        self.assertEqual((r["mitten"]["von"], r["mitten"]["bis"]), ("2026-12-28", "2026-12-30"), r)
        self.assertNotEqual(r["mitten"]["offen"], "", r)
        self.assertIn("30 → 28", r["mitten"]["vorschau"], f"die Vorschau zählt den fremden Tag noch als frei: {r}")
        tage = {t["datum"]: t for t in self.gut("GET", "/api/monat/2026/12")["tage"]}
        self.assertEqual(tage["2026-12-29"]["art"], "", tage["2026-12-29"])
        self.assertNotEqual(tage["2026-12-29"]["ho"], "", tage["2026-12-29"])


@MIT_BROWSER
class FokusBleibtZwischenKopfUndFuss(MitZone):
    """Ein Feld im Blatt, das den Fokus bekommt, rollt zwischen den festen Kopf und den festen Fuß; auch wenn der Fuß höher ist als üblich („Speichern und weiter“ als dritte Zeile)."""

    def test_notiz_liegt_nicht_hinter_dem_fuss(self):
        """Tag-Blatt eines vergangenen Tages mit dritter Fußzeile bei 390 px: Die Notiz liegt nach dem Fokus ganz über dem Fuß und unter dem Kopf."""
        r = self.zone("""tagBearbeiten("2026-12-14"); await __bis(() => document.querySelector("#blatt #e-notiz"), "Blatt fehlt"); await __pause(500);
          if (!document.querySelector("#e-weiter")) throw new Error("Aufbau: ohne dritte Fußzeile");
          const lage = () => { const n = document.querySelector("#e-notiz").getBoundingClientRect(), f = document.querySelector("#blatt .blatt-fuss").getBoundingClientRect(), k = document.querySelector("#blatt .blatt-kopf").getBoundingClientRect();
            return {unterFuss: Math.round(n.bottom - f.top), ueberKopf: Math.round(k.bottom - n.top)}; };
          document.querySelector("#e-notiz").focus(); await __pause(800);
          return lage();""", seite="#/start", breite=HANDY)
        self.assertLessEqual(r["unterFuss"], 0, f"die Notiz ragt hinter den Fuß: {r}")
        self.assertLessEqual(r["ueberKopf"], 0, f"die Notiz ragt hinter den Kopf: {r}")


@MIT_BROWSER
class BlattImNiedrigenFenster(MitHoehe):
    """Bei 400 % Zoom oder mit Bildschirmtastatur bleibt kaum Höhe: Kopf und Fuß des Blatts dürfen nicht fest bleiben, sonst bleibt für die Felder fast nichts."""

    PROBE = """tagBearbeiten("2026-12-14"); await __bis(() => document.querySelector("#blatt #e-notiz"), "Blatt fehlt"); await __pause(500);
      const f = document.querySelector("#blatt .blatt-fuss"), k = document.querySelector("#blatt .blatt-kopf"), inh = document.querySelector("#blatt .inh");
      const frei = innerHeight - k.getBoundingClientRect().height - f.getBoundingClientRect().height;
      return {kopf: getComputedStyle(k).position, fuss: getComputedStyle(f).position, frei: Math.round(frei), hoehe: innerHeight, rollt: inh.scrollHeight > inh.clientHeight};"""

    def test_niedriges_fenster_rollt_kopf_und_fuss_mit(self):
        """320 x 256 px (400 % Zoom): Kopf und Fuß kleben nicht mehr, das Blatt rollt als Ganzes und der Speichern-Knopf ist am Ende erreichbar."""
        r = self.hoch(self.PROBE, 320, 256)
        self.assertEqual((r["kopf"], r["fuss"]), ("static", "static"), r)

    def test_normales_fenster_behaelt_kopf_und_fuss(self):
        """390 x 844 px: Kopf und Fuß kleben weiter."""
        r = self.hoch(self.PROBE, 390, 844)
        self.assertEqual((r["kopf"], r["fuss"]), ("sticky", "sticky"), r)


if __name__ == "__main__":
    unittest.main()
