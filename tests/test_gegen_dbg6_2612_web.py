# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Durchgang 6 der Fehlersuche Web-Oberfläche (26.12.2026): Funde der Zufallsbedienung in echtem Chrome gegen einen Wegwerf-Dienst
mit erfundenen Tagen (Treiber und Hilfen aus test_gegen_dbg_2512_web). Jede Probe prüft zuerst ihren Aufbau (Fehler „Aufbau: …“)."""
import json
import os
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from daten import konfig  # noqa: E402
from test_gegen_dbg_2512_web import MIT_BROWSER, MitSeite  # noqa: E402
from test_gegen_dbg4_2612_web import MITTERNACHT_JS, MitZone, HANDY  # noqa: E402

SEITE_FEHLER = "Seite nicht angezeigt"        # Überschrift der Fehlerseite (grundlage.js FEHLER_SEITE_TITEL)


@MIT_BROWSER
class UeberholteSeiteHinterlaesstNichts(MitSeite):
    """Eine Seite, die vom Wechsel überholt wird, darf der nächsten Seite kein „nachher“ hinterlassen."""

    def test_arbeitszeit_langsam_dann_ueber_die_app(self):
        """Arbeitszeit lädt langsam, die Person geht zu „Über die App“, die Antwort kommt danach: „Über die App“ bleibt heil, kein Rest für die nächste Seite."""
        r = self.probe(f"""const frei = __halten("GET", "/abschnitte");
          location.hash = "#/einstellungen/arbeitszeit"; await __pause(300);
          location.hash = "#/einstellungen/ueber"; await __bis(() => document.querySelector("#inhalt h2, #inhalt h3"), "Über die App fehlt"); await __pause(300);
          if (document.body.innerText.includes("{SEITE_FEHLER}")) throw new Error("Aufbau: Über die App schon kaputt");
          frei(); await __pause(500); await __ruhig();
          const rest = typeof window.nachher;
          location.hash = "#/hilfe"; await __pause(300); location.hash = "#/einstellungen/ueber"; await __pause(300); await __ruhig();
          return {{rest, fehler: document.body.innerText.includes("{SEITE_FEHLER}")}};""")
        self.assertEqual(r, {"rest": "object", "fehler": False})


@MIT_BROWSER
class ArbeitszeitUeberMitternacht(MitZone):
    """Das Formular „Arbeitszeit und Regeln“ bleibt über Mitternacht offen: „Ab heute“ gilt dann für einen anderen Tag als beim Öffnen."""

    def test_ab_heute_nach_mitternacht_fragt_vor_dem_speichern(self):
        """Eine Änderung ist getippt, Mitternacht vergeht, „Regeln speichern“ mit „Ab heute“: Es kommt eine Rückfrage, gespeichert ist noch nichts, die Eingabe bleibt."""
        vorher = len(self.gut("GET", "/api/konfig")["versionen"])
        r = self.zone(f"""{MITTERNACHT_JS}
          await __bis(() => document.querySelector("#regeln-karte"), "Regeln fehlen"); document.querySelector("#regeln-karte details:has(#r-sy)").open = true;
          document.querySelector("#r-sy").click(); await nacht([2026, 12, 31], [2027, 1, 1]);
          const neu = document.querySelector("#r-sy").checked;
          __klick('[data-klick="regelnSpeichern"]'); await __pause(1200);
          return {{rueckfrage: !!document.querySelector("#frage-ja"), erhalten: document.querySelector("#r-sy")?.checked === neu}};""", seite="#/einstellungen/arbeitszeit", breite=HANDY)
        self.assertTrue(r["rueckfrage"], r)
        self.assertEqual(len(self.gut("GET", "/api/konfig")["versionen"]), vorher, "ohne Antwort darf nichts gespeichert sein")


@MIT_BROWSER
class KeineLinksAufAbgeschaltetes(MitZone):
    """Ein abgeschaltetes Modul hinterlässt auf den anderen Seiten keinen Link, der still auf dem Live-Stand landet (Module einzeln aus, Seite für Seite geprüft)."""

    TOTE_LINKS = """const tot = [...document.querySelectorAll('#inhalt a[href^="#/"]')].filter(a => navWeg(a.getAttribute("href").slice(2).split("/")[0]) && !a.hidden && getComputedStyle(a).display !== "none")
          .map(a => a.getAttribute("href")); return tot;"""

    def tote_links(self, aus: list, seite: str, **mehr) -> list:
        """Schaltet die Module aus, öffnet die Seite und liefert die Ziele der Links, die auf Abgeschaltetes zeigen."""
        konfig.setzen({"module_aus": aus, "ho_modus": "grenze"})
        return self.zone(f"""await regelnHolen(); seitenCacheLeeren(); location.hash = "#/start"; await __pause(300); location.hash = {json.dumps(seite)}; await __pause(800); await __ruhig();
          if (document.querySelector("#inhalt a[href]") === null) throw new Error("Aufbau: Seite ohne Links");
          {self.TOTE_LINKS}""", seite="#/start", breite=HANDY, **mehr)

    def test_quote_karte_ohne_jahr_modul(self):
        """Modul Jahr aus: Die Quote-Karte des Jahres auf dem Live-Stand führt nicht zu #/jahr."""
        self.assertEqual(self.tote_links(["jahr"], "#/start"), [])

    def test_quote_karte_ohne_spielraum_modul(self):
        """Mit HO-Grenze, Modul Spielraum aus: Die Quote-Karte des Monats führt nicht zu #/horest."""
        self.assertEqual(self.tote_links(["horest"], "#/start"), [])

    def test_jahr_ohne_monat_modul(self):
        """Modul Monat aus: Die Säulen der Seite Jahr führen nicht zu #/monat/…."""
        self.assertEqual(self.tote_links(["monat"], "#/jahr"), [])

    def test_knopf_zu_abgeschaltetem_bereich_faellt_weg(self):
        """Modul Woche aus: Der Knopf „Woche ansehen“ eines Eintrags unter „Zu tun“ (Klasse btn) ist weg, ein anderer Link bleibt als Text."""
        konfig.setzen({"module_aus": ["woche"]})
        r = self.zone("""await regelnHolen(); const w = document.createElement("div");
          w.innerHTML = '<a class="btn" href="#/woche">Woche ansehen</a><a class="x" href="#/woche">Text</a><a class="btn" href="#/tag/2026-03-10">Tag</a>'; document.body.append(w); beschriften(w);
          const r = [...w.querySelectorAll("a")].map(a => [a.textContent, a.getAttribute("href")]); w.remove(); return r;""", seite="#/start", breite=HANDY)
        self.assertEqual(r, [["Text", None], ["Tag", "#/tag/2026-03-10"]])

    def links_nach_beschriften(self, ho_modus: str, plattform: str) -> list:
        """Setzt HO-Modus und Plattform, lässt beschriften() über drei Links laufen und liefert [Text, href] je Link."""
        konfig.setzen({"module_aus": [], "ho_modus": ho_modus})
        return self.zone(f"""await regelnHolen(); PLATTFORM = {json.dumps(plattform)}; const w = document.createElement("div");
          w.innerHTML = '<a class="btn" href="#/horest">Spielraum</a><a class="x" href="#/horest">Text</a><a class="btn" href="#/sync">Sync</a>'; document.body.append(w); beschriften(w);
          const r = [...w.querySelectorAll("a")].map(a => [a.textContent, a.getAttribute("href")]); w.remove(); return r;""", seite="#/start", breite=HANDY)

    def test_knopf_horest_ohne_grenze_faellt_weg(self):
        """Ohne HO-Grenze (Modus ohne): Der Knopf zu #/horest fällt weg, der Text-Link verliert sein Ziel; Sync bleibt auf einer Sync-Plattform."""
        self.assertEqual(self.links_nach_beschriften("ohne", "desktop"), [["Text", None], ["Sync", "#/sync"]])

    def test_sync_link_ohne_sync_plattform_faellt_weg(self):
        """Plattform ohne Sync: Der Knopf zu #/sync fällt weg; mit Grenze bleibt #/horest."""
        self.assertEqual(self.links_nach_beschriften("grenze", "ios"), [["Spielraum", "#/horest"], ["Text", "#/horest"]])

    def test_fusszeile_ohne_hilfe_modul(self):
        """Modul Hilfe aus: „Über die App“ und „Datenschutz“ in der Fußzeile sind nicht zu sehen."""
        konfig.setzen({"module_aus": ["hilfe"]})
        r = self.zone("""await regelnHolen(); seitenCacheLeeren(); navAnpassen(); await __pause(300);
          return [...document.querySelectorAll('.fuss a[href^="#/hilfe"]')].filter(a => a.getClientRects().length).map(a => a.textContent);""", seite="#/start", breite=HANDY)
        self.assertEqual(r, [])

    def konfliktband(self, aus: list) -> bool:
        """Setzt zwei offene Konflikte, schaltet die Module aus und sagt, ob baender() das Konfliktband zeichnet."""
        konfig.setzen({"module_aus": aus})
        return self.zone("""await regelnHolen(); PLATTFORM = "desktop"; KONFLIKTE = 2; const t = baender(); KONFLIKTE = 0; return t.includes("nach dem Synchronisieren");""", seite="#/start", breite=HANDY)

    def test_konfliktband_ohne_sync_modul_nicht_gezeichnet(self):
        """Modul Synchronisieren aus: Das Konfliktband steht nicht ohne Ausweg da; sonst bleibt es (Aufbau)."""
        self.assertTrue(self.konfliktband([]), "Aufbau: Band fehlt trotz Sync")
        self.assertFalse(self.konfliktband(["abgleich"]))


if __name__ == "__main__":
    unittest.main()
