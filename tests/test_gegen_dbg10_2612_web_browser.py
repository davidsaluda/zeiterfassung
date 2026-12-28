# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Durchgang 10 Web-App (26.12.2026): Das Tag-Blatt überschreibt keine fremde Änderung still. In echtem Chrome gegen einen Wegwerf-Dienst mit erfundenen
Tagen (Treiber aus test_gegen_dbg4_2612_web). Ohne fremde Änderung gibt es keine Rückfrage; mit ihr fragt das Blatt, Nein lässt Blatt und Eingaben
stehen, Ja speichert die eigene Eingabe."""
import os
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from test_gegen_dbg_2512_web import MIT_BROWSER, HANDY  # noqa: E402
from test_gegen_dbg4_2612_web import MitZone  # noqa: E402

TAG = "2027-03-15"
HELFER_JS = """
const fremd = async b => { const r = await fetch("api/tag", {method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify(b)});
  if (!r.ok) throw new Error("Aufbau: fremde Änderung abgelehnt " + r.status); };
const stundenImDienst = async () => { const m = await (await fetch("api/monat/2027/3")).json(); return m.tage.find(t => t.datum === "%s").ist_min; };
const blattOeffnen = async () => { tagBearbeiten("%s"); await __bis(() => document.querySelector("#blatt #e-ho"), "Blatt fehlt"); await __ruhig(); };
const frageDa = () => !!document.querySelector("#blatt #frage-ja");""" % (TAG, TAG)


@MIT_BROWSER
class TagBlattFremdeAenderung(MitZone):
    """Speichern prüft, ob der Tag noch so ist wie beim Öffnen des Blatts."""

    def test_ohne_fremde_aenderung_keine_rueckfrage(self):
        """Der übliche Fall: Eingabe, Speichern, kein Dialog, der Tag ist gespeichert, das Blatt zu."""
        r = self.zone(f"""{HELFER_JS}
          await blattOeffnen(); __tippen("#blatt #e-ho", "2:00"); __klick("#e-ok"); await __pause(1500); await __ruhig();
          return {{frage: frageDa(), offen: __offenesBlatt(), min: await stundenImDienst()}};""", seite="#/monat", breite=HANDY)
        self.assertEqual((r["frage"], r["min"]), (False, 120), r)
        self.assertEqual(r["offen"], "", r)

    def test_fremde_aenderung_fragt_nein_laesst_alles_stehen_ja_speichert(self):
        """Blatt offen, anderes Gerät schreibt 8:00. Speichern fragt; Nein: Blatt samt Eingabe bleibt, Dienst behält 8:00; zweites Speichern und Ja: 2:00."""
        r = self.zone(f"""{HELFER_JS}
          await blattOeffnen(); __tippen("#blatt #e-ho", "2:00");
          await fremd({{datum: "{TAG}", art: "", ho: "08:00", dst: ""}});
          __klick("#e-ok"); await __bis(frageDa, "Rückfrage fehlt"); const a = {{frage: true, minuten: await stundenImDienst(), titel: text("#blatt h3")}};
          __klick("#frage-nein"); await __pause(600);
          const b = {{ho: document.querySelector("#blatt #e-ho")?.value, minuten: await stundenImDienst(), blatt: __offenesBlatt() !== "", fehler: text("#e-fehler")}};
          __klick("#e-ok"); await __bis(frageDa, "zweite Rückfrage fehlt"); __klick("#frage-ja"); await __pause(1500); await __ruhig();
          return {{a, b, c: {{minuten: await stundenImDienst(), offen: __offenesBlatt()}}}};""".replace("text(", "((s) => document.querySelector(s)?.innerText || '')(") , seite="#/monat", breite=HANDY)
        self.assertEqual((r["a"]["frage"], r["a"]["minuten"]), (True, 480), r)
        self.assertIn("geändert", r["a"]["titel"], r)
        self.assertEqual((r["b"]["ho"], r["b"]["minuten"], r["b"]["blatt"]), ("02:00", 480, True), r)
        self.assertIn("inzwischen geändert", r["b"]["fehler"], r)
        self.assertEqual((r["c"]["minuten"], r["c"]["offen"]), (120, ""), r)

    def test_blatt_von_der_startseite_liest_den_tag_frisch(self):
        """Auf der Startseite bleibt window.monatDaten von einer früheren Seite stehen. Ändert sich der Tag danach (hier: anderes Gerät), öffnet das Blatt
        mit dem neuen Stand, und Speichern fragt nicht fälschlich nach."""
        r = self.zone(f"""{HELFER_JS}
          window.monatDaten = await (await fetch("api/monat/2027/3")).json();
          await fremd({{datum: "{TAG}", art: "", ho: "08:00", dst: ""}});
          await blattOeffnen(); __tippen("#blatt #e-ho", "2:00"); __klick("#e-ok"); await __pause(1500); await __ruhig();
          return {{frage: frageDa(), min: await stundenImDienst()}};""", seite="#/start", breite=HANDY)
        self.assertEqual((r["frage"], r["min"]), (False, 120), r)


if __name__ == "__main__":
    unittest.main()
