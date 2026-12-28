# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Funde beim Gegenlesen aller Änderungen seit 20261224.1434 (27.12.2026): Rückfrage über einem offenen Blatt, in echtem Chrome gegen einen Wegwerf-Dienst."""
import os
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from test_gegen_dbg_2512_web import MIT_BROWSER  # noqa: E402
from test_gegen_dbg4_2612_web import HANDY, MitZone  # noqa: E402

OEFFNEN = """tagBearbeiten("2026-12-14"); await __bis(() => document.querySelector("#blatt #e-notiz"), "Blatt fehlt"); await __pause(500);
  const inh = document.querySelector("#blatt-inh"), notiz = () => document.querySelector("#blatt.auf #e-notiz");"""


@MIT_BROWSER
class RueckfrageUeberDemBlatt(MitZone):
    """Eine Rückfrage liegt über dem Blatt; danach muss das Blatt samt Eingaben so weitergehen wie vorher."""

    def test_fehler_nach_meine_eingabe_speichern_laesst_die_eingabe_stehen(self):
        """Tag anderswo geändert, „Meine Eingabe speichern“, der zweite Versuch scheitert (Speicher voll): Blatt, Eingabe und Fehler bleiben sichtbar."""
        r = self.zone(OEFFNEN + """
          notiz().value = "Meine Notiz"; notiz().dispatchEvent(new Event("input", {bubbles: true}));
          let mal = 0; const echt = api;
          api = async (m, p, w) => { if (m !== "PUT" || p !== "/tag") return echt(m, p, w);
            throw Object.assign(new Error(++mal === 1 ? "geändert" : "Kein Platz mehr"), mal === 1 ? {status: 409, kennung: "tag_geaendert", stand: "neu"} : {status: 507}); };
          document.querySelector("#e-ok").click(); await __bis(() => document.querySelector("#frage-ja"), "Rückfrage fehlt");
          document.querySelector("#frage-ja").click(); await __pause(600);
          return {mal, notiz: notiz()?.value, fehler: document.querySelector("#blatt.auf #e-fehler")?.innerText || "", rolle: inh.getAttribute("role")};""", breite=HANDY)
        self.assertEqual((r["mal"], r["notiz"], r["rolle"]), (2, "Meine Notiz", "dialog"), r)
        self.assertIn("Kein Platz mehr", r["fehler"], r)

    def test_rollrand_gilt_nach_der_rueckfrage_wieder_fuer_das_blatt(self):
        """Nach „nein“ gelten die Höhen von Kopf und Fuß des Blatts, nicht die der Rückfrage (sonst liegt ein fokussiertes Feld hinter dem Fuß)."""
        r = self.zone(OEFFNEN + """
          const mass = () => ["--blatt-kopf-hoehe", "--blatt-fuss-hoehe"].map(n => inh.style.getPropertyValue(n)).join(" ");
          const vorher = mass(); const f = frage("Eine Frage, die über mehrere Zeilen geht, damit der Kopf der Rückfrage höher ist als der des Blatts, und noch ein Stück", "Ja"); await __pause(500);
          const mitten = mass(); document.querySelector("#frage-nein").click(); await f; await __pause(500);
          return {vorher, mitten, nachher: mass()};""", breite=HANDY)
        self.assertNotEqual(r["vorher"], r["mitten"], "Aufbau: Rückfrage gleich hoch wie das Blatt")
        self.assertEqual(r["vorher"], r["nachher"], r)

    def test_neuer_stand_waehrend_der_rueckfrage_steht_danach_im_blatt(self):
        """Kommt ein neuer Stand, während die Rückfrage offen ist, bleibt sie ohne den Satz; nach „nein“ steht er im Blatt."""
        r = self.zone(OEFFNEN + """
          const f = frage("Verwerfen?", "Ja"); await __pause(200); neuerStandHinweis();
          const inFrage = inh.innerText.includes("Neuer Stand"); document.querySelector("#frage-nein").click(); await f; await __pause(200);
          const imBlatt = document.querySelector("#blatt.auf .blatt-stand")?.textContent || "";
          const g = frage("Noch eine?", "Ja"); await __pause(200); const inZweiter = inh.innerText.includes("Neuer Stand"); document.querySelector("#frage-nein").click(); await g;
          return {inFrage, imBlatt, inZweiter};""", breite=HANDY)
        self.assertEqual((r["inFrage"], r["inZweiter"]), (False, False), r)
        self.assertIn("Neuer Stand", r["imBlatt"], r)


if __name__ == "__main__":
    unittest.main()
