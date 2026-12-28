# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zu Durchgang 3 der Fehlersuche Web-Oberfläche vom 26.12.2026, unabhängig vom Bauteam geschrieben (nur Tests).

Blickwinkel: App über Mitternacht, Monats-, Jahres- und Schalttag offen (Uhr des Browsers verstellt); Zeitzone des Browsers ungleich Deutschland;
schnelles Blättern mit verspäteten Antworten; Blatt und Zurück-Taste; Tastatur und Beschriftungen auf dem Weg Tag eintragen. Wiederverwendet Treiber und Hilfen aus test_gegen_dbg_2512_web.
Jede Probe prüft zuerst ihren Aufbau (Fehler „Aufbau: …“): Rot heißt sonst fehlendes Verhalten."""
import os
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from test_gegen_dbg_2512_web import ALTER_TAG, MIT_BROWSER, RECHNER, MitSeite  # noqa: E402


# Stellt die Uhr der Seite um VERSATZ Millisekunden vor (new Date() und Date.now()); die Takte der Seite laufen weiter.
UHR_VORSTELLEN = """const __Echt = Date; window.__versatz = 0;
window.Date = class extends __Echt { constructor(...a) { if (a.length) super(...a); else super(__Echt.now() + window.__versatz); } static now() { return __Echt.now() + window.__versatz; } };
// __stelle denkt sich eine Seite, deren Uhr die Ortszeit ihrer eigenen Zone zeigt: der Versatz der Dienstzone (ZEIT_VERSATZ, nur für den echten Jetzt-Zeitpunkt gemeldet) gilt für einen
// weit verstellten Tag nicht (Sommer-/Winterzeit) und wird abgeschaltet; Proben der Dienstzone setzen window.__versatz selbst.
const __stelle = (j, m, t, h, mi, s) => { ZEIT_VERSATZ = null; versatzMerken = () => {}; window.__versatz = new __Echt(j, m - 1, t, h, mi, s).getTime() - __Echt.now(); };"""


@MIT_BROWSER
class OffenUeberDenTagWechsel(MitSeite):
    """Die Seite bleibt über Mitternacht offen: Heute, Monat und Jahr ziehen mit, nichts bleibt auf dem alten Tag stehen."""

    def wechsel(self, von, nach, seite="#/start"):
        """Stellt die Uhr auf von, wartet auf die Seite, springt auf nach und liefert Heute-Datum und den Monat nach dem nächsten Takt."""
        v, n = von, nach
        return self.probe(f"""{UHR_VORSTELLEN}
          __stelle({v[0]}, {v[1]}, {v[2]}, 23, 59, 50); await __pause(1200);
          const vorher = zeitHeuteIso(); __stelle({n[0]}, {n[1]}, {n[2]}, 0, 0, 5); await __pause(2500); await __ruhig();
          return {{vorher, nachher: zeitHeuteIso(), jahr: heute.getFullYear(), titel: document.querySelector("#titel")?.textContent || ""}};""", seite=seite)

    def test_jahreswechsel(self):
        """31.12.2026 23:59 auf 01.01.2027: heute() zieht nach."""
        r = self.wechsel((2026, 12, 31), (2027, 1, 1))
        self.assertEqual(r["vorher"], "2026-12-31")
        self.assertEqual(r["nachher"], "2027-01-01")

    def test_schalttag_und_danach(self):
        """28.02.2028 auf 29.02.2028 (es gibt ihn) und 29.02. auf 01.03."""
        self.assertEqual(self.wechsel((2028, 2, 28), (2028, 2, 29))["nachher"], "2028-02-29")
        self.assertEqual(self.wechsel((2028, 2, 29), (2028, 3, 1))["nachher"], "2028-03-01")

    def test_kein_schalttag_im_gemeinjahr(self):
        """28.02.2027 auf 01.03.2027."""
        self.assertEqual(self.wechsel((2027, 2, 28), (2027, 3, 1))["nachher"], "2027-03-01")

    def test_monat_nach_jahreswechsel_zeigt_den_neuen_monat(self):
        """Wer nach dem Jahreswechsel den Reiter Monat öffnet, sieht Januar 2027 und nicht den alten Dezember."""
        r = self.probe(f"""{UHR_VORSTELLEN}
          __stelle(2026, 12, 31, 23, 59, 50); await __pause(1200); __stelle(2027, 1, 1, 0, 0, 5); await __pause(2500); await __ruhig();
          location.hash = "#/monat"; await __pause(1500); await __ruhig();
          return {{hash: location.hash, jahr, monat}};""")
        self.assertEqual((r["jahr"], r["monat"]), (2027, 1), r)

    def test_tag_ohne_neuzeichnen_bei_offener_eingabe(self):
        """Mit offenem Blatt zeichnet der Tageswechsel nicht neu: Blatt bleibt offen, Eingabe bleibt."""
        r = self.probe(f"""{UHR_VORSTELLEN}
          tagBearbeiten("{ALTER_TAG}"); await __bis(() => document.querySelector("#blatt #e-notiz"), "Blatt fehlt"); await __ruhig();
          __tippen("#blatt #e-notiz", "Nachtnotiz-31"); __stelle(2026, 12, 31, 23, 59, 50); await __pause(1200); __stelle(2027, 1, 1, 0, 0, 5); await __pause(2500);
          return {{offen: __offenesBlatt(), notiz: document.querySelector("#blatt #e-notiz")?.value || ""}};""", seite="#/monat/2026/3")
        self.assertNotEqual(r["offen"], "")
        self.assertEqual(r["notiz"], "Nachtnotiz-31")


@MIT_BROWSER
class VerspaeteteAntworten(MitSeite):
    """Antworten treffen in falscher Reihenfolge ein: die zuletzt gewählte Seite gewinnt."""

    def test_schnelles_blaettern_zeigt_den_letzten_monat(self):
        """Monat 3 hängt, Monat 4 kommt sofort: Nach Freigabe von Monat 3 steht weiter April, nicht März."""
        r = self.probe("""const frei = __halten("GET", "/api/monat/2026/3");
          location.hash = "#/monat/2026/3"; await __pause(300); location.hash = "#/monat/2026/4"; await __pause(800);
          frei(); await __pause(800); await __ruhig();
          return {hash: location.hash, titel: document.querySelector("#inhalt")?.textContent.slice(0, 400) || "", monat};""", seite="#/start")
        self.assertEqual(r["hash"], "#/monat/2026/4")
        self.assertEqual(r["monat"], 4, r)

    def test_speichern_und_sofort_seite_wechseln(self):
        """Tag speichern (Antwort verzögert), sofort auf Start: gespeichert genau einmal, keine Fehlermeldung."""
        r = self.probe(f"""tagBearbeiten("{ALTER_TAG}"); await __bis(() => document.querySelector("#blatt #e-notiz"), "Blatt fehlt"); await __ruhig();
          const frei = __halten("PUT", "/tag"); __tippen("#blatt #e-notiz", "Wechsel-77"); __klick("#blatt #e-ok");
          location.hash = "#/start"; await __pause(500); frei(); await __pause(800); await __ruhig();
          return {{puts: __gesendet.filter(x => x.m === "PUT" && x.u.endsWith("/tag")).length, toast: document.querySelector("#toast")?.textContent || ""}};""",
                       seite=f"#/monat/2026/3")
        self.assertEqual(r["puts"], 1, r)
        self.assertEqual(r["toast"].count("Fehler"), 0, r)


@MIT_BROWSER
class ZurueckTaste(MitSeite):
    """Zurück mit offenem Blatt schließt zuerst das Blatt, nicht die Seite."""

    def test_zurueck_schliesst_das_blatt(self):
        """Blatt öffnen, history.back(): Blatt zu, Seite bleibt."""
        r = self.probe(f"""const vorher = location.hash; tagBearbeiten("{ALTER_TAG}"); await __bis(() => document.querySelector("#blatt #e-notiz"), "Blatt fehlt"); await __ruhig();
          history.back(); await __pause(800);
          return {{vorher, jetzt: location.hash, offen: __offenesBlatt()}};""", seite="#/monat/2026/3")
        self.assertEqual(r["offen"], "")
        self.assertEqual(r["jetzt"], r["vorher"])


@MIT_BROWSER
class Tastatur(MitSeite):
    """Tag eintragen nur mit Tastatur: Felder haben Namen, der Fokus wandert ins Blatt und beim Schließen zurück."""

    def test_felder_im_blatt_haben_namen(self):
        """Jedes Eingabefeld, jede Auswahl und jeder Knopf im Blatt hat einen zugänglichen Namen."""
        r = self.probe(f"""tagBearbeiten("{ALTER_TAG}"); await __bis(() => document.querySelector("#blatt #e-notiz"), "Blatt fehlt"); await __ruhig();
          const ohne = [...document.querySelectorAll("#blatt input:not([type=hidden]), #blatt select, #blatt textarea, #blatt button")].filter(e => {{
            const id = e.id && document.querySelector(`label[for="${{e.id}}"]`);
            return !(e.getAttribute("aria-label") || e.getAttribute("aria-labelledby") || e.title || e.closest("label") || id || e.textContent.trim()); }}).map(e => e.outerHTML.slice(0, 80));
          return ohne;""", seite="#/monat/2026/3", breite=RECHNER)
        self.assertEqual(r, [])

    def test_fokus_im_blatt_und_escape_gibt_zurueck(self):
        """Nach dem Öffnen liegt der Fokus im Blatt; Escape schließt es."""
        r = self.probe(f"""tagBearbeiten("{ALTER_TAG}"); await __bis(() => document.querySelector("#blatt #e-notiz"), "Blatt fehlt"); await __ruhig(); await __pause(300);
          const imBlatt = !!document.activeElement?.closest("#blatt");
          document.dispatchEvent(new KeyboardEvent("keydown", {{key: "Escape", bubbles: true}})); await __pause(600);
          return {{imBlatt, offen: __offenesBlatt()}};""", seite="#/monat/2026/3")
        self.assertTrue(r["imBlatt"], r)
        self.assertEqual(r["offen"], "", r)


if __name__ == "__main__":
    unittest.main()
