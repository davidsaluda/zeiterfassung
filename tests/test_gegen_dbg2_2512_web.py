# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zu Durchgang 2 der Fehlersuche Web-Oberfläche vom 25.12.2026, unabhängig vom Bauteam geschrieben (nur Tests).

Blickwinkel: der Fehlerkasten (kastenFehler, fehlerKastenDa) an jeder Stelle, die ihn nutzt, auch in der Tag-Spalte am Rechner; das Blatt „Weiter“;
der Zähler der Uhr (stempelStandNr); die Woche der Notiz über den Jahreswechsel und im Schaltjahr; ungültige Werte der Einstellungen und Demo-Sperre
am Dienst (JSON-Kopf, Herkunft, Grenzen, Fehlertext ohne Echo der Eingabe). Wiederverwendet die Probe-Hilfen aus test_gegen_dbg_2512_web."""
import os
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from daten import konfig  # noqa: E402
from test_gegen_dbg_2512_web import ALTER_TAG, BOESE, MIT_BROWSER, RECHNER, MitSeite  # noqa: E402
from tests import testhilfen  # noqa: E402

ECHO_MARKE = "ZZ-ECHO-9137"                      # darf in keiner Fehlermeldung des Dienstes wiederkehren
UNGUELTIG = "99:99"


@MIT_BROWSER
class FehlerkastenAufrufe(MitSeite):
    """kastenFehler zeigt im sichtbaren Kasten (maskiert), sonst als Meldung unten; nie verloren, nie unmaskiert."""

    def test_sichtbarer_kasten_zeigt_maskiert(self):
        """Seite Urlaub: Ein Fehlertext mit Markup steht als Text im Kasten, es entsteht kein Element, und keine Meldung unten."""
        r = self.probe(f"""await __bis(() => document.querySelector("#ur-tage-t"), "Urlaubsseite fehlt"); urlaubAnsicht("erweitert"); await __bis(() => document.querySelector("#k-fehler"), "Erweitert fehlt"); kastenFehler(document.querySelector("#k-fehler"), {BOESE!r});
          return {{kasten: !!document.querySelector("#k-fehler .fehler"), bild: !!document.querySelector("#k-fehler img, #toast img"),
                   toast: document.querySelector("#toast")?.textContent || ""}};""", seite="#/urlaub")
        self.assertEqual(r["kasten"], True)
        self.assertEqual(r["bild"], False)
        self.assertNotIn("onerror", r["toast"])

    def test_abgeloester_kasten_geht_als_meldung_nicht_verloren(self):
        """Ein Kasten, der nicht mehr im Dokument steht (Seitenwechsel), führt zur Meldung unten statt zu einem stillen Verlust."""
        r = self.probe("""const weg = document.createElement("div"); kastenFehler(weg, "Wegtext-4711"); await __pause(100);
          return document.querySelector("#toast")?.textContent || "";""", seite="#/urlaub")
        self.assertIn("Wegtext-4711", r)

    def test_kasten_im_geschlossenen_blatt_geht_als_meldung(self):
        """Ein Kasten im Inhalt des geschlossenen Blatts (bleibt im Dokument stehen) meldet unten statt unsichtbar."""
        r = self.probe("""document.querySelector("#blatt-inh").innerHTML = '<div id="geist"></div>';
          if (blattOffen()) throw new Error("Aufbau: Blatt ist offen");
          kastenFehler(document.querySelector("#geist"), "Geisttext-4712"); await __pause(100);
          return {kasten: document.querySelector("#geist").innerHTML, toast: document.querySelector("#toast")?.textContent || ""};""", seite="#/urlaub")
        self.assertEqual(r["kasten"], "")
        self.assertIn("Geisttext-4712", r["toast"])

    def test_ohne_kasten_kein_absturz(self):
        """null als Kasten (Karte ist nicht mehr da): Meldung unten, keine Ausnahme."""
        r = self.probe("""kastenFehler(null, "Nullkasten-4713"); await __pause(100); return document.querySelector("#toast")?.textContent || "";""", seite="#/urlaub")
        self.assertIn("Nullkasten-4713", r)

    def test_konto_mit_ungueltigen_tagen_meldet_im_kasten(self):
        """Angesparter Urlaub mit 99 Tagen: Der Dienst lehnt ab, die Meldung steht im Kasten der Karte, ohne Bauteile des Dienstes."""
        r = self.probe("""await __bis(() => document.querySelector("#ur-tage-t"), "Urlaubsseite fehlt"); urlaubAnsicht("erweitert"); await __bis(() => document.querySelector("#k-fehler"), "Erweitert fehlt"); document.querySelector("#k-tage").value = 99; await kontoSpeichern(new Date().getFullYear());
          return document.querySelector("#k-fehler")?.textContent || "";""", seite="#/urlaub")
        self.assertTrue(r.strip(), "kein Fehler gezeigt")
        for spur in ("Traceback", "File \"", ".py"):
            self.assertNotIn(spur, r)

    def test_tag_spalte_am_rechner_zeigt_fehler_im_kasten(self):
        """Rechner, Tag-Spalte: ein ungültiger Wert beim Speichern bleibt in der Spalte sichtbar (Kasten), das Blatt bleibt zu, der Tag ungeändert."""
        vorher = self.tage()[ALTER_TAG]
        r = self.probe(f"""await __bis(() => document.querySelector("#tag-daneben #e-ho"), "Spalte fehlt"); await __ruhig();
          __tippen("#tag-daneben #e-ho", "{UNGUELTIG}"); __klick("#tag-daneben #e-ok"); await __ruhig(); await __pause(300);
          const kasten = document.querySelector("#tag-daneben .fehler");
          return {{kasten: !!kasten && kasten.offsetParent !== null, blatt: __offenesBlatt()}};""", seite=f"#/tag/{ALTER_TAG}", breite=RECHNER)
        self.assertEqual(r, {"kasten": True, "blatt": ""})
        self.assertEqual(self.tage()[ALTER_TAG], vorher)


@MIT_BROWSER
class WeiterBlatt(MitSeite):
    """Das Blatt „Weiter“ bucht erst mit seinem Knopf, auch bei nur einem Ort."""

    def pause_anlegen(self):
        """Nur ein Ort (Büro); die Pause setzt die Probe im Stand der Uhr."""
        konfig.setzen({"ho_modus": "kein"})

    def test_oeffnen_bucht_nicht_und_knopf_bucht_einmal(self):
        """Blatt öffnen sendet nichts; der Knopf sendet genau ein „start“, auch bei zwei schnellen Klicks."""
        self.pause_anlegen()
        r = self.probe("""await __bis(() => stempelDaten, "Stand fehlt"); stempelDaten = {...stempelDaten, laeuft: false, pause: {datum: zeitHeuteIso(), seit: "10:00", art: "dst"}};
          await stempelBlatt(); if (!document.querySelector("#w-ok")) throw new Error("Aufbau: Blatt Weiter fehlt");
          const davor = __stempel("start"), titel = __offenesBlatt();
          const frei = __halten("POST", "/stempel"); __klick("#w-ok"); __klick("#w-ok"); await __pause(200); frei(); await __ruhig();
          return {davor, titel, danach: __stempel("start")};""")
        self.assertEqual((r["davor"], r["danach"]), (0, 1))
        self.assertTrue(r["titel"])


@MIT_BROWSER
class ZaehlerDerUhr(MitSeite):
    """stempelStandNr steigt bei jedem neuen Stand; eine späte Antwort mit alter Nummer ändert nichts."""

    def test_stand_zaehlt_bei_uebernahme(self):
        """stempelUebernehmen erhöht den Zähler um genau eins."""
        r = self.probe("""const vor = stempelStandNr; stempelUebernehmen({laeuft: false}, false); return stempelStandNr - vor;""")
        self.assertEqual(r, 1)

    def test_spaete_antwort_nach_uebernahme_wird_verworfen(self):
        """Abruf hängt, dazwischen übernimmt die App einen neuen Stand: Die späte Antwort (Uhr läuft) darf ihn nicht ersetzen."""
        self.gut("POST", "/api/stempel", {"aktion": "start", "art": "ho"})
        r = self.probe("""await __bis(() => stempelDaten?.laeuft, "Uhr läuft nicht");
          const frei = __halten("GET", "/stempel"), abruf = stempelAuffrischen(); await __pause(200);
          stempelUebernehmen({laeuft: false}, false); frei(); await abruf; const laeuft = !!stempelDaten.laeuft; await __ruhig(); return laeuft;""")
        self.assertIs(r, False)


@MIT_BROWSER
class WocheDerNotiz(MitSeite):
    """heuteWocheLaden(tag) fragt die Kalenderwoche des Tags, auch über den Jahreswechsel und im Schaltjahr."""

    def woche(self, iso):
        """Pfad, den heuteWocheLaden(iso) abruft."""
        return self.probe(f"""let pfad = "";
          const echt = window.fetch; window.fetch = (u, o) => {{ if (String(u).includes("/woche/")) pfad = String(u); return echt(u, o); }};
          try {{ await heuteWocheLaden(isoZuDatum("{iso}")); }} catch (e) {{ /* Antwort egal, nur der Pfad zählt */ }}
          window.fetch = echt; return pfad;""")

    def test_jahreswechsel_gehoert_zur_kw53_des_alten_jahres(self):
        """2027-01-01 (Freitag) liegt in KW 53 von 2026."""
        self.assertTrue(self.woche("2027-01-01").endswith("/woche/2026/53"))

    def test_silvester_und_schalttag(self):
        """2026-12-31 liegt in KW 53 von 2026; 2028-02-29 in KW 9 von 2028."""
        self.assertTrue(self.woche("2026-12-31").endswith("/woche/2026/53"))
        self.assertTrue(self.woche("2028-02-29").endswith("/woche/2028/9"))

    def test_kein_tag_ist_heute(self):
        """Ohne Angabe gilt die Woche von heute (Standardwert)."""
        r = self.probe("""const jetzt = kwJahr(heute); let pfad = ""; const echt = window.fetch;
          window.fetch = (u, o) => { if (String(u).includes("/woche/")) pfad = String(u); return echt(u, o); };
          await heuteWocheLaden(); window.fetch = echt; return pfad.endsWith(`/woche/${jetzt[0]}/${jetzt[1]}`);""")
        self.assertIs(r, True)


class EinstellungenRoute(MitSeite):
    """PUT /api/konfig: ungültige Werte, Speichern ohne Änderung, Schutz und Demo-Sperre."""

    def test_speichern_ohne_aenderung_aendert_nichts(self):
        """Dieselben Werte noch einmal geschickt: gleiche Antwort, Regeln gleich."""
        vorher = self.gut("GET", "/api/konfig")
        self.gut("PUT", "/api/konfig", {"modus": "ueberall", "werte": {"module_aus": vorher["werte"]["module_aus"]}})
        self.assertEqual(self.gut("GET", "/api/konfig")["werte"], vorher["werte"])

    def test_ungueltiger_wert_wird_abgewiesen_ohne_echo(self):
        """Ein unsinniger Wert ergibt 400, die Eingabe steht nicht in der Fehlermeldung, die Regeln bleiben."""
        vorher = self.gut("GET", "/api/konfig")["werte"]
        s, r = self.js("PUT", "/api/konfig", {"modus": "ueberall", "werte": {"wochenstunden": ECHO_MARKE}})
        self.assertEqual(s, 400, r)
        self.assertNotIn(ECHO_MARKE, str(r))
        self.assertEqual(self.gut("GET", "/api/konfig")["werte"], vorher)

    def test_ungueltige_betriebsart_ohne_echo(self):
        """Ein unbekannter Modus der Gültigkeit ergibt 400 ohne Echo."""
        s, r = self.js("PUT", "/api/konfig", {"modus": ECHO_MARKE, "werte": {}})
        self.assertEqual(s, 400, r)
        self.assertNotIn(ECHO_MARKE, str(r))

    def test_ohne_json_kopf_und_fremde_herkunft_abgelehnt(self):
        """Schreiben ohne JSON-Kopf und mit fremdem Origin wird abgelehnt, die Regeln bleiben."""
        vorher = self.gut("GET", "/api/konfig")["werte"]
        s, _ = testhilfen.json_anfrage(self.port, "PUT", "/api/konfig", {"modus": "ueberall", "werte": {"wochenstunden": 10}}, kopf={"Origin": "http://fremd.example"})
        self.assertIn(s, (400, 403))
        self.assertEqual(self.gut("GET", "/api/konfig")["werte"], vorher)

    def test_demo_sperrt_regeln(self):
        """Mit dem Demo-Cookie lassen sich die Regeln nicht ändern; ohne es wieder."""
        s, r = testhilfen.json_anfrage(self.port, "PUT", "/api/konfig", {"modus": "ueberall", "werte": {}}, kopf={"Cookie": "ho_demo=1"})
        self.assertEqual(s, 400, r)
        self.gut("PUT", "/api/konfig", {"modus": "ueberall", "werte": {}})


if __name__ == "__main__":
    unittest.main()
