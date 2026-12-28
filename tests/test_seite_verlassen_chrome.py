# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Seite verlassen mit ungespeicherter Eingabe (27.12.2026), in Chrome mit echtem Verlauf gegen einen Wegwerf-Dienst mit erfundenen Tagen."""
import os
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from test_gegen_dbg_2512_web import MIT_BROWSER  # noqa: E402
from test_gegen_dbg9_2612_web import MitHoehe  # noqa: E402

# Öffnet die Regeln nach dem Live-Stand und tippt eine andere Zahl; frage/bleiben/weg bedienen die Rückfrage.
AUFBAU = """location.hash = "#/einstellungen/arbeitszeit"; await __bis(() => document.querySelector("#r-ut"), "Regeln fehlen"); await __ruhig(); await __pause(300);
  const feld = () => document.querySelector("#r-ut"), da = () => blattOffen() && document.querySelector("#frage-ja");   // geschlossen bleibt der Inhalt im Blatt stehen
  const tippen = w => { feld().focus(); feld().value = w; feld().dispatchEvent(new Event("input", {bubbles: true})); };
  const stand = () => ({hash: location.hash, wert: feld()?.value ?? null, frage: !!da(), tiefe: history.state?.tiefe ?? null, fokus: document.activeElement?.id || ""});
  const alt = feld().value;
"""


@MIT_BROWSER
class SeiteVerlassen(MitHoehe):
    """Seitenwechsel über Adresse und Zurück fragt nur bei einer Abweichung und verliert nichts."""

    def test_bleiben_behaelt_eingabe_adresse_und_verlauf(self):
        """Link und Zurück: Rückfrage, „Weiter bearbeiten“ lässt Wert, Adresse und Tiefe stehen."""
        r = self.hoch(AUFBAU + """tippen("27"); const vorher = stand(), aus = {vorher};
          for (const [name, weg] of [["link", () => { location.hash = "#/monat"; }], ["zurueck", () => history.back()]]) {
            weg(); await __bis(da, "keine Rückfrage bei " + name); aus[name + "Frage"] = stand();
            document.querySelector("#frage-nein").click(); await __bis(() => !da(), "Rückfrage bleibt"); await __pause(500); aus[name] = stand();
          }
          return aus;""", 1280, 900)
        for name in ("link", "zurueck"):
            with self.subTest(weg=name):
                self.assertEqual("#/einstellungen/arbeitszeit", r[name + "Frage"]["hash"], r)
                self.assertEqual(r["vorher"], r[name], r)

    def test_verwerfen_oeffnet_das_ziel(self):
        """„Änderungen verwerfen“ öffnet das Ziel, danach fragt nichts mehr, und die Regel ist unverändert."""
        r = self.hoch(AUFBAU + """tippen("27"); location.hash = "#/monat"; await __bis(da, "keine Rückfrage"); da().click();
          await __bis(() => location.hash === "#/monat" && !da(), "Ziel nicht offen"); await __ruhig(); await __pause(500); const ziel = stand();
          history.back(); await __bis(feld, "Regeln nicht wieder da"); await __ruhig(); await __pause(300);
          return {alt, ziel, zurueck: stand()};""", 1280, 900)
        self.assertEqual(("#/monat", False), (r["ziel"]["hash"], r["ziel"]["frage"]), r)
        self.assertEqual((r["alt"], False), (r["zurueck"]["wert"], r["zurueck"]["frage"]), r)

    def test_tiefe_zaehlt_jede_seite(self):
        """Jeder Seitenwechsel zählt eins weiter (Chrome meldet dabei auch popstate, die Tiefe blieb vorher bei 1 stehen)."""
        r = self.hoch("""const aus = [history.state?.tiefe]; for (const z of ["#/monat", "#/woche", "#/jahr"]) { location.hash = z; await __pause(400); await __ruhig(); aus.push(history.state?.tiefe); }
          return aus;""", 1280, 900)
        self.assertEqual([r[0] + n for n in range(4)], r)

    def test_ohne_abweichung_keine_frage(self):
        """Unverändert oder zurückgetippt: der Wechsel geht ohne Rückfrage."""
        r = self.hoch(AUFBAU + """tippen("27"); tippen(alt); location.hash = "#/monat"; await __pause(300); await __ruhig(); await __pause(500);
          return stand();""", 1280, 900)
        self.assertEqual(("#/monat", False), (r["hash"], r["frage"]), r)

    def test_nach_dem_speichern_keine_frage(self):
        """Nach „Regeln speichern“ fragt der Wechsel nicht."""
        r = self.hoch(AUFBAU + """tippen("27"); const knopf = [...document.querySelectorAll("#inhalt button")].find(b => /Regeln speichern/.test(b.textContent));
          if (!knopf) throw new Error("Aufbau: Knopf fehlt"); knopf.click(); await __pause(400); if (da()) { da().click(); await __pause(400); } await __ruhig(); await __pause(500);
          const gespeichert = stand(); location.hash = "#/monat"; await __pause(300); await __ruhig(); await __pause(500);
          return {gespeichert, danach: stand()};""", 1280, 900)
        self.assertEqual("27", r["gespeichert"]["wert"], r)
        self.assertEqual(("#/monat", False), (r["danach"]["hash"], r["danach"]["frage"]), r)


# Seite Monat, dann Woche (zwei Einträge der App), Tag-Blatt offen mit getippter Notiz.
BLATT = """location.hash = "#/monat"; await __pause(400); await __ruhig(); location.hash = "#/woche"; await __pause(400); await __ruhig();
  tagBearbeiten(zeitHeuteIso()); await __bis(() => document.querySelector("#blatt #e-notiz"), "Blatt fehlt"); await __ruhig();
  const notiz = () => document.querySelector("#blatt #e-notiz"), frageDa = () => blattOffen() && !!document.querySelector("#frage-nein");
  const lage = () => ({hash: location.hash, notiz: notiz()?.value ?? null, offen: blattOffen(), frage: frageDa()}), basis = location.hash;
"""


@MIT_BROWSER
class BlattUeberspringen(MitHoehe):
    """Chrome überspringt bei Zurück Einträge ohne Tipp: Nach der Rückfrage führte das zweite Zurück zwei Schritte weit auf die Seite davor, das Blatt samt
    Eingaben war ohne Rückfrage weg (28.12.2026). history.go(-2) stellt den Sprung nach."""

    def test_zweites_zurueck_behaelt_die_eingaben(self):
        """Zurück zeigt die Rückfrage, der Sprung schließt sie; Seite, Blatt und Notiz bleiben. Ein weiterer Sprung fragt wieder."""
        r = self.hoch(BLATT + """notiz().value = "Halbfertig"; notiz().dispatchEvent(new Event("input", {bubbles: true}));
          history.back(); await __bis(frageDa, "keine Rückfrage"); await __pause(300);
          history.go(-2); await __pause(1500); await __ruhig(); const eins = lage();
          history.go(-2); await __pause(1500); await __ruhig(); const zwei = lage();
          if (frageDa()) document.querySelector("#frage-ja").click(); await __pause(500);
          return {basis, eins, zwei, ende: lage()};""", 1280, 900)
        self.assertEqual({"hash": r["basis"], "notiz": "Halbfertig", "offen": True, "frage": False}, r["eins"], r)
        self.assertEqual((r["basis"], True), (r["zwei"]["hash"], r["zwei"]["frage"]), r)
        self.assertEqual((r["basis"], False), (r["ende"]["hash"], r["ende"]["offen"]), r)

    def test_ohne_eingabe_wechselt_die_seite(self):
        """Ein Blatt ohne Eingabe schließt beim Sprung wie bisher, die Seite davor steht da."""
        r = self.hoch(BLATT + """history.go(-2); await __pause(1500); await __ruhig(); return lage();""", 1280, 900)
        self.assertEqual(("#/monat", False), (r["hash"], r["offen"]), r)


if __name__ == "__main__":
    unittest.main()
