# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Durchgang 9 der Fehlersuche Web-Oberfläche (26.12.2026), unabhängig vom Bauteam geschrieben (nur Tests, erfundene Daten).

Lücke aus Durchgang 6: Die Blätter „Urlaub planen“ und „Krank eintragen“ und die Rückfrage „Zeitraum löschen“ bleiben über Mitternacht offen,
und ein Sync im Hintergrund ändert denselben Tag oder Zeitraum, während das Formular offen ist. In echtem Chrome gegen einen Wegwerf-Dienst mit erfundenen Tagen
(Treiber und Hilfen aus test_gegen_dbg4_2612_web). Jede Probe prüft zuerst ihren Aufbau (Fehler „Aufbau: …“): Rot heißt sonst fehlendes Verhalten.

Mitternacht: Seite UND Dienst erleben sie. Die Uhr der Seite springt (UHR_VORSTELLEN), das „heute“ der Urlaubsplanung im Dienst (kern.planung.date) wechselt
zur selben Zeit (Zeitgeber, Takt in Sekunden seit dem Start der Probe). Fremder Sync = ein Schreibzugriff der Seite selbst (fetch PUT /api/tag),
dann ruft die Probe uebernommenZeigen() wie seiteAktuellHalten es nach einer Übernahme tut.

Rot, solange die Behebung fehlt (Stand der Messung 26.12.2026): siehe Bericht des Laufs; Tests, die ein Verhalten verlangen, das es noch nicht gibt, sagen es in ihrer Beschreibung."""
import datetime
import os
import sys
import threading
import time
import unittest
from unittest import mock

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from kern import planung  # noqa: E402
from test_gegen_dbg_2512_web import MIT_BROWSER, HANDY  # noqa: E402
from test_gegen_dbg4_2612_web import MITTERNACHT_JS, MitZone  # noqa: E402

VORPHASE_MAX_S = 26        # bis hierher muss die Seite vor Mitternacht fertig sein (der Dienst wechselt bei WECHSEL_S)
WECHSEL_S = 30             # Sekunden nach Start der Probe: das „heute“ des Dienstes springt
NACHPHASE_S = 34           # Sekunden nach Start der Probe: die Uhr der Seite springt, danach wird bedient
BLATT_FEHLER = "#pl-fehler"

# Die Seite: Zeittakt der Probe, Auswahl im Planen-Blatt und ein Schreibzugriff „eines anderen Geräts“.
HELFER_JS = """
const warteBis = async s => { while (__Echt.now() < T0 + s * 1000) await __pause(100); };
const wahlTag = async iso => { await __bis(() => document.querySelector(`#blatt [data-tag="${iso}"]:not([disabled])`), "Tag fehlt im Raster " + iso); __klick(`#blatt [data-tag="${iso}"]`); await __pause(250); };
const monatVor = async n => { for (let i = 0; i < n; i++) { __klick("#pl-vor"); await __pause(350); } };
const vorschauFertig = async () => { await __bis(() => document.querySelector("#pl-vorschau[data-fertig]"), "Vorschau fehlt"); await __pause(100); };
const fremd = async b => { const r = await fetch("api/tag", {method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify(b)});
  if (!r.ok) throw new Error("Aufbau: fremde Änderung abgelehnt " + r.status); };
const text = sel => document.querySelector(sel)?.innerText || "";"""


def tage_von_bis(von: str, bis: str) -> list:
    """Alle ISO-Daten von bis einschließlich."""
    d, ende = datetime.date.fromisoformat(von), datetime.date.fromisoformat(bis)
    return [(d + datetime.timedelta(n)).isoformat() for n in range((ende - d).days + 1)]


class MitHeuteImDienst(MitZone):
    """MitZone mit einem „heute“ der Urlaubsplanung im Dienst, das während der Probe von vorher auf nachher springt."""

    def heute_wechseln(self, vorher: tuple, nachher: tuple) -> float:
        """Setzt das „heute“ des Dienstes (kern.planung.date) auf vorher und nach WECHSEL_S Sekunden auf nachher; liefert den Beginn in Millisekunden (T0 der Seite)."""
        stand = {"heute": datetime.date(*vorher)}

        class Datum(datetime.date):
            """date mit festem „heute“."""

            @classmethod
            def today(cls):
                """Das jeweils gesetzte „heute“ als echtes date."""
                return stand["heute"]

        muster = mock.patch.object(planung, "date", Datum)
        muster.start()
        self.addCleanup(muster.stop)
        zeitgeber = threading.Timer(WECHSEL_S, lambda: stand.update(heute=datetime.date(*nachher)))
        zeitgeber.daemon = True
        zeitgeber.start()
        self.addCleanup(zeitgeber.cancel)
        return time.time() * 1000

    def nacht(self, vorher: tuple, nachher: tuple, skript: str, seite: str = "#/start", breite: int = HANDY):
        """Führt skript aus: Vorphase im Skript, dann springt die Uhr der Seite von vorher (23:59:50) auf nachher (00:00:05); die Marke `//NACHT` im Skript trennt die Phasen."""
        t0 = self.heute_wechseln(vorher, nachher)
        vor, nach = skript.split("//NACHT")
        ganz = f"""{MITTERNACHT_JS}{HELFER_JS}
          const T0 = {t0}; __stelle({vorher[0]}, {vorher[1]}, {vorher[2]}, 23, 59, 50);
          {vor}
          if (__Echt.now() > T0 + {VORPHASE_MAX_S * 1000}) throw new Error("Aufbau: Vorphase zu langsam (Mitternacht im Dienst schon vorbei)");
          await warteBis({NACHPHASE_S}); __stelle({nachher[0]}, {nachher[1]}, {nachher[2]}, 0, 0, 5); await __pause(2500); await __ruhig();
          {nach}"""
        return self.zone(ganz, seite=seite, breite=breite)

    def arten(self, von: str, bis: str) -> dict:
        """{iso: art} der gespeicherten Tage von bis (über Monatsgrenzen), aus dem Dienst gelesen."""
        monate = sorted({(int(t[:4]), int(t[5:7])) for t in tage_von_bis(von, bis)})
        alle = {}
        for j, m in monate:
            alle.update({t["datum"]: t["art"] for t in self.gut("GET", f"/api/monat/{j}/{m}")["tage"]})
        return {t: alle.get(t, "") for t in tage_von_bis(von, bis)}


@MIT_BROWSER
class UrlaubUeberMitternacht(MitHeuteImDienst):
    """„Urlaub planen“ ist über Mitternacht offen: Die gewählten künftigen Tage werden auf genau diese Tage gebucht, nie auf einen verschobenen (Monats-, Jahres-, Schaltjahrwechsel)."""

    def planen(self, vorher, nachher, wahl):
        """Vor Mitternacht: Blatt öffnen (im Monat der Seiten-Uhr), je Schritt (Monate vor, Tag) blättern und den Tag wählen. Nach Mitternacht: Eintragen. Liefert Blatt vor und nach dem Eintragen."""
        schritte = " ".join(f'await monatVor({m}); await wahlTag("{t}");' for m, t in wahl)
        return self.nacht(vorher, nachher, f"""planBlattOeffnen(); await __bis(() => document.querySelector("#blatt .plan-raster"), "Blatt fehlt");
          {schritte} await vorschauFertig(); await __bis(() => !document.querySelector("#pl-ok").disabled, "Eintragen bleibt gesperrt");
          if (document.querySelector("#pl-ok").disabled) throw new Error("Aufbau: Eintragen gesperrt " + text("#pl-vorschau") + text("{BLATT_FEHLER}"));
          //NACHT
          const vorher = {{blatt: __offenesBlatt(), wahl: text("#pl-wahl")}};
          __klick("#pl-ok"); await __pause(1500); await __ruhig();
          return {{vorher, danach: __offenesBlatt(), fehler: text("{BLATT_FEHLER}")}};""", seite="#/urlaub")

    def pruefen(self, vorher, nachher, wahl):
        """Das Blatt trägt ein und schließt; die gewählten Tage haben die Art „urlaub“, alle anderen Tage dazwischen nichts."""
        tage = [t for _, t in wahl]
        gebucht = tage
        r = self.planen(vorher, nachher, wahl)
        self.assertEqual(r["vorher"]["blatt"], "Urlaub planen", r)
        self.assertEqual(r["danach"], "", f"Blatt blieb nach dem Eintragen offen: {r}")
        art = self.arten(tage_von_bis(tage[0], tage[-1])[0], tage_von_bis(tage[0], tage[-1])[-1])
        self.assertEqual([t for t, a in art.items() if a == "urlaub"], gebucht, art)
        self.assertEqual(set(a for t, a in art.items() if t not in gebucht) - {""}, set(), f"auf einen falschen Tag gebucht: {art}")

    def test_monatswechsel(self):
        """Mi 31.03.2027 auf Do 01.04.2027, gewählt Mo 05.04. bis Di 06.04.: gebucht genau diese zwei Tage."""
        self.pruefen((2027, 3, 31), (2027, 4, 1), [(1, "2027-04-05"), (0, "2027-04-06")])

    def test_jahreswechsel(self):
        """Fr 31.12.2027 auf Sa 01.01.2028, gewählt Mo 03.01. bis Di 04.01.2028: gebucht genau diese zwei Tage, nichts im alten Jahr."""
        self.pruefen((2027, 12, 31), (2028, 1, 1), [(1, "2028-01-03"), (0, "2028-01-04")])

    def test_schalttag(self):
        """Mo 28.02.2028 auf Di 29.02.2028 (Schaltjahr), gewählt Di 29.02. bis Mi 01.03.: gebucht genau diese zwei Tage."""
        self.pruefen((2028, 2, 28), (2028, 2, 29), [(0, "2028-02-29"), (1, "2028-03-01")])

    def test_der_heutige_tag_ist_nach_mitternacht_vergangen(self):
        """Di 09.03.2027 ist „heute“ und gewählt; um Mitternacht wird er zum Gestern. Eintragen bucht nichts (der Dienst lehnt vergangene Tage ab),
        das Blatt bleibt offen, die Auswahl bleibt, und eine lesbare Meldung steht da: Eingabe nicht verloren, nichts auf den falschen Tag."""
        r = self.nacht((2027, 3, 9), (2027, 3, 10), f"""planBlattOeffnen(); await __bis(() => document.querySelector("#blatt .plan-raster"), "Blatt fehlt");
          await wahlTag("2027-03-09"); await vorschauFertig();
          if (document.querySelector("#pl-ok").disabled) throw new Error("Aufbau: Eintragen gesperrt " + text("#pl-vorschau") + text("{BLATT_FEHLER}"));
          //NACHT
          __klick("#pl-ok"); await __pause(1500); await __ruhig();
          return {{blatt: __offenesBlatt(), wahl: text("#pl-wahl"), fehler: text("{BLATT_FEHLER}"), ok: !document.querySelector("#pl-ok")?.disabled}};""", seite="#/urlaub")
        self.assertEqual(r["blatt"], "Urlaub planen", r)
        self.assertIn("09.03.2027", r["wahl"], f"die Auswahl ging verloren: {r}")
        self.assertTrue(r["fehler"].strip(), f"ohne Meldung, warum nichts gebucht wurde: {r}")
        self.assertNotRegex(r["fehler"], r"undefined|NaN|\[object|Traceback|Error")
        self.assertEqual(set(self.arten("2027-03-08", "2027-03-11").values()), {""})


@MIT_BROWSER
class KrankUeberMitternacht(MitHeuteImDienst):
    """„Krank eintragen“ ist über Jahreswechsel und über die 7-Tage-Grenze hinweg offen."""

    def test_jahreswechsel_bucht_auf_die_gewaehlten_tage(self):
        """Fr 31.12.2027 auf Sa 01.01.2028, gewählt Mi 29.12. bis Do 30.12.2027: genau diese zwei Tage krank, nichts im neuen Jahr."""
        r = self.nacht((2027, 12, 31), (2028, 1, 1), f"""krankEintragen(); await __bis(() => document.querySelector("#blatt .plan-raster"), "Blatt fehlt");
          await wahlTag("2027-12-29"); await wahlTag("2027-12-30"); await vorschauFertig();
          if (document.querySelector("#pl-ok").disabled) throw new Error("Aufbau: Eintragen gesperrt " + text("#pl-vorschau") + text("{BLATT_FEHLER}"));
          //NACHT
          __klick("#pl-ok"); await __pause(1500); await __ruhig();
          return {{blatt: __offenesBlatt(), fehler: text("{BLATT_FEHLER}")}};""", seite="#/krank")
        self.assertEqual(r["blatt"], "", r)
        art = self.arten("2027-12-27", "2028-01-05")
        self.assertEqual([t for t, a in art.items() if a == "krank"], ["2027-12-29", "2027-12-30"], art)

    def test_grenze_wandert_mit_mitternacht(self):
        """Di 09.03.2027: Krank geht bis Di 16.03.2027. Nach Mitternacht (Mi 10.03.) geht es bis Mi 17.03.; das Blatt darf den neuen Tag nicht weiter sperren:
        Ein Tipp auf den Monat (zeichnet neu) macht den 17.03. wählbar, und Eintragen für den 17.03. klappt."""
        r = self.nacht((2027, 3, 9), (2027, 3, 10), f"""krankEintragen(); await __bis(() => document.querySelector("#blatt .plan-raster"), "Blatt fehlt");
          await __bis(() => document.querySelector('#blatt [data-tag="2027-03-16"]'), "Raster fehlt");
          if (document.querySelector('#blatt [data-tag="2027-03-17"]:not([disabled])')) throw new Error("Aufbau: der 17.03. ist vor Mitternacht schon frei");
          //NACHT
          __klick("#pl-zurueck"); await __bis(() => !document.querySelector('#blatt [data-tag="2027-03-17"]'), "Februar fehlt"); __klick("#pl-vor");
          const gleich = () => document.querySelector('#blatt [data-tag="2027-03-17"]:not([disabled])');
          await __bis(gleich, "").catch(() => {{}});                                   // unter Last zeichnet das Blatt später
          const frei = !!gleich();
          if (frei) {{ await wahlTag("2027-03-17"); await vorschauFertig(); __klick("#pl-ok"); await __pause(1500); await __ruhig(); }}
          return {{frei, blatt: __offenesBlatt(), fehler: text("{BLATT_FEHLER}")}};""", seite="#/krank")
        self.assertTrue(r["frei"], f"der 17.03. bleibt nach Mitternacht gesperrt: {r}")
        self.assertEqual(self.arten("2027-03-17", "2027-03-17"), {"2027-03-17": "krank"})


@MIT_BROWSER
class FremderSyncBeiOffenemBlatt(MitZone):
    """Ein Sync im Hintergrund ändert einen Tag des Zeitraums, während „Urlaub planen“ oder „Krank eintragen“ offen ist: Die fremde Änderung bleibt, das Blatt zeigt den neuen Stand."""

    def arten(self, von: str, bis: str) -> dict:
        """{iso: art} der Tage von bis aus dem Dienst (ein Monat)."""
        monat = {t["datum"]: t["art"] for t in self.gut("GET", f"/api/monat/{int(von[:4])}/{int(von[5:7])}")["tage"]}
        return {t: monat.get(t, "") for t in tage_von_bis(von, bis)}

    def ablauf(self, krank: bool, von: str, bis: str, fremder_tag: str, fremde_art: str, monate_vor: int):
        """Blatt öffnen, Zeitraum wählen, Vorschau abwarten, fremde Änderung am fremder_tag, uebernommenZeigen(); liefert Vorschautext vorher und nachher, Blatt und Ergebnis nach Eintragen."""
        return self.zone(f"""{HELFER_JS}
          {"krankEintragen()" if krank else "planBlattOeffnen()"}; await __bis(() => document.querySelector("#blatt .plan-raster"), "Blatt fehlt");
          await monatVor({monate_vor}); await wahlTag("{von}"); await wahlTag("{bis}"); await vorschauFertig();
          const vorher = text("#pl-vorschau");
          await fremd({{datum: "{fremder_tag}", art: "{fremde_art}", ho: "", dst: ""}});
          uebernommenZeigen(); await __pause(1200); await __ruhig();
          const nachher = text("#pl-vorschau"), offen = __offenesBlatt(), wahl = text("#pl-wahl");
          __klick("#pl-ok"); await __pause(1500); await __ruhig();
          return {{vorher, nachher, offen, wahl, danach: __offenesBlatt(), fehler: text("{BLATT_FEHLER}")}};""", seite="#/krank" if krank else "#/urlaub", breite=HANDY)

    def pruefen(self, krank, von, bis, fremder_tag, fremde_art, monate_vor, art):
        """Blatt bleibt mit Auswahl offen, die fremde Art bleibt am fremden Tag stehen, die anderen Tage des Zeitraums tragen die Art des Blatts, die Vorschau nennt den übersprungenen Tag."""
        r = self.ablauf(krank, von, bis, fremder_tag, fremde_art, monate_vor)
        self.assertEqual(r["offen"], "Krank eintragen" if krank else "Urlaub planen", f"Blatt verschwand bei der Übernahme: {r}")
        self.assertTrue(r["wahl"].strip() and "Tippe" not in r["wahl"], f"Auswahl ging verloren: {r}")
        gebucht = self.arten(von, bis)
        self.assertEqual(gebucht[fremder_tag], fremde_art, f"die fremde Änderung wurde überschrieben: {gebucht}")
        self.assertEqual({t: a for t, a in gebucht.items() if t != fremder_tag and datetime.date.fromisoformat(t).weekday() < 5}, {t: art for t in gebucht if t != fremder_tag and datetime.date.fromisoformat(t).weekday() < 5}, gebucht)
        self.assertIn("Übersprungen", r["nachher"], f"die Vorschau zeigt nach der fremden Änderung den alten Stand (verspricht {fremder_tag} als neu): {r['vorher']!r} -> {r['nachher']!r}")

    def test_urlaub_fremder_sonderurlaub_im_zeitraum(self):
        """Mo 15.03. bis Mi 17.03.2027 gewählt (3 neue Tage); ein anderes Gerät trägt am 16.03. Sonderurlaub ein: bleibt stehen (grün erwartet);
        die Vorschau im offenen Blatt nennt ihn danach als „Übersprungen“ (rot, solange das Blatt nach einer Übernahme die Vorschau nicht neu rechnet)."""
        self.pruefen(False, "2027-03-15", "2027-03-17", "2027-03-16", "sonderurlaub_tag", 3, "urlaub")

    def test_krank_fremder_urlaub_im_zeitraum(self):
        """Mo 14.12. bis Mi 16.12.2026 gewählt; ein anderes Gerät trägt am 15.12. Urlaub ein: bleibt stehen, Vorschau nennt ihn als „Übersprungen“ (rot wie oben)."""
        self.pruefen(True, "2026-12-14", "2026-12-16", "2026-12-15", "urlaub", 0, "krank")


@MIT_BROWSER
class ZeitraumLoeschenMitFremderAenderung(MitZone):
    """Die Rückfrage „Zeitraum löschen“ steht offen, ein Sync ändert den Zeitraum, dann kommt das Ja."""

    def test_fremd_geaenderter_tag_wird_nicht_mitgeloescht(self):
        """Sonderurlaub 15.03. bis 17.03.2027 geplant; bei offener Rückfrage macht ein anderes Gerät aus dem 16.03. Erholungsurlaub: Ja löscht nur die Tage der Art Sonderurlaub, der 16.03. bleibt."""
        self.gut("POST", "/api/planung", {"art": "sonderurlaub_tag", "von": "2027-03-15", "bis": "2027-03-17", "angespart": 0})
        r = self.zone(f"""{HELFER_JS}
          await __bis(() => document.querySelector('[data-klick="planLoeschen"]'), "Zeitraum fehlt in der Liste");
          __klick('[data-klick="planLoeschen"]'); await __bis(() => document.querySelector("#frage-ja"), "Rückfrage fehlt");
          await fremd({{datum: "2027-03-16", art: "urlaub", ho: "", dst: ""}}); uebernommenZeigen(); await __pause(1000);
          const da = !!document.querySelector("#frage-ja"); if (da) __klick("#frage-ja"); await __pause(1500); await __ruhig();
          return {{da}};""", seite="#/urlaub", breite=HANDY)
        self.assertTrue(r["da"], f"Aufbau: die Rückfrage verschwand bei der Übernahme: {r}")
        monat = {t["datum"]: t["art"] for t in self.gut("GET", "/api/monat/2027/3")["tage"]}
        self.assertEqual([monat["2027-03-15"], monat["2027-03-16"], monat["2027-03-17"]], ["", "urlaub", ""], monat)


@MIT_BROWSER
class TagBlattMitFremderAenderung(MitZone):
    """Das Blatt eines Tages ist offen, ein Sync ändert denselben Tag (Hinweis 3 aus Durchgang 6)."""

    def test_die_person_erfaehrt_vom_neuen_stand(self):
        """Notiz getippt, ein anderes Gerät schreibt dieselbe Notiz neu, die Übernahme läuft: Irgendwo über dem Blatt (im Blatt selbst oder als Band, das nicht
        unter dem Blatt liegt) steht „Neuer Stand“. Rot: Das Band wird hinter das Blatt gezeichnet oder gar nicht, Speichern gewinnt still.
        Ohne Hinweis lässt sich die Fremdänderung nicht bemerken (ein Konfliktschutz im Dienst gehört nicht zu diesem Test)."""
        r = self.zone(f"""{HELFER_JS}
          tagBearbeiten("2027-03-15"); await __bis(() => document.querySelector("#blatt #e-notiz"), "Blatt fehlt"); await __ruhig();
          __tippen("#blatt #e-notiz", "Eigene Notiz"); await fremd({{datum: "2027-03-15", art: "", ho: "", dst: "", notiz: "Fremde Notiz"}});
          uebernommenZeigen(); await __pause(1200);
          const band = document.querySelector(".neuer-stand"); let sichtbar = false;
          if (band) {{ const r = band.getBoundingClientRect(), o = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); sichtbar = !!o && band.contains(o); }}
          const imBlatt = document.querySelector("#blatt-inh")?.innerText.includes("Neuer Stand");
          return {{blatt: __offenesBlatt(), notiz: document.querySelector("#blatt #e-notiz")?.value, band: !!band, sichtbar, imBlatt}};""", seite="#/monat", breite=HANDY)
        self.assertNotEqual(r["blatt"], "", f"Aufbau: das Blatt ist nicht offen: {r}")
        self.assertEqual(r["notiz"], "Eigene Notiz", f"die getippte Eingabe ging verloren: {r}")
        self.assertTrue(r["imBlatt"] or r["sichtbar"], f"kein sichtbarer Hinweis auf den neuen Stand bei offenem Blatt: {r}")

    def test_hinweis_nur_im_blatt_mit_speichern_und_dauerhaft_als_status(self):
        """Das Tag-Blatt hat schon vor dem neuen Stand einen leeren Statusbereich (Screenreader sagen nur Text an, der in einen vorhandenen Bereich kommt);
        danach steht der Satz dort. Das Planen-Blatt behält ihn nach dem Neuzeichnen. Ein Blatt ohne Speichern bekommt keinen Bereich und keinen Hinweis."""
        r = self.zone(f"""{HELFER_JS}
          const stand = () => document.querySelector("#blatt-inh .blatt-stand");
          tagBearbeiten("2027-03-15"); await __bis(() => document.querySelector("#blatt #e-notiz"), "Blatt fehlt"); await __ruhig();
          const vorher = {{da: !!stand(), rolle: stand()?.getAttribute("role"), text: stand()?.textContent}};
          __tippen("#blatt #e-notiz", "Eigene Notiz"); uebernommenZeigen(); await __pause(600);
          const tag = stand()?.textContent;
          blattZu(); await __pause(600); planBlattOeffnen(); await __bis(() => document.querySelector("#blatt .plan-raster"), "Plan fehlt");
          uebernommenZeigen(); await __pause(600);
          const plan = stand()?.textContent;
          blatt('<h3>Ohne Speichern</h3><div class="knoepfe"><button type="button">Zu</button></div>'); neuerStandHinweis(); await __pause(300);
          return {{vorher, tag, plan, ohne: !!stand()}};""", seite="#/monat", breite=HANDY)
        self.assertEqual(r["vorher"], {"da": True, "rolle": "status", "text": ""}, r)
        self.assertIn("Beim Speichern fragt die App nach", r["tag"] or "", r)
        self.assertIn("Neuer Stand", r["plan"] or "", r)
        self.assertFalse(r["ohne"], r)

    def test_blatt_ohne_speichern_laesst_das_band_der_seite_zu(self):
        """Ungespeicherte Eingabe auf der Seite (geaendert), darüber ein Blatt ohne Speichern (hat keinen Statusbereich): Das Band „Neuer Stand“ kommt wie
        vorher auf die Seite, sonst gibt es nirgends einen Hinweis."""
        r = self.zone(f"""{HELFER_JS}
          document.querySelector("#inhalt").dataset.geaendert = "1";
          blatt('<h3>Ohne Speichern</h3><div class="knoepfe"><button type="button">Zu</button></div>'); neuerStandHinweis(); await __pause(300);
          return {{band: !!document.querySelector("#inhalt .neuer-stand"), stand: !!document.querySelector(".blatt-stand")}};""", seite="#/monat", breite=HANDY)
        self.assertEqual(r, {"band": True, "stand": False}, r)

    def test_nach_dem_schliessen_steht_neu_laden_auf_der_seite(self):
        """Das Blatt mit Speichern zeigt den Satz; nach dem Schließen ohne Speichern steht das Band mit „Neu laden“ auf der Seite (so verspricht es die Hilfe)."""
        r = self.zone(f"""{HELFER_JS}
          tagBearbeiten("2027-03-15"); await __bis(() => document.querySelector("#blatt #e-notiz"), "Blatt fehlt"); await __ruhig();
          neuerStandHinweis(); const imBlatt = document.querySelector("#blatt-inh .blatt-stand")?.textContent.includes("Neuer Stand");
          blattZuOhneFrage(); await __pause(600);
          return {{imBlatt, band: !!document.querySelector("#inhalt .neuer-stand")}};""", seite="#/monat", breite=HANDY)
        self.assertEqual(r, {"imBlatt": True, "band": True}, r)

    def test_planen_blatt_behaelt_den_hinweis_nach_dem_neuzeichnen_und_verliert_ihn_beim_schliessen(self):
        """Art wählen zeichnet das Blatt neu: der Satz bleibt. Nach Schließen und neuem Öffnen ist der Bereich wieder leer."""
        r = self.zone(f"""{HELFER_JS}
          const stand = () => document.querySelector("#blatt-inh .blatt-stand")?.textContent;
          planBlattOeffnen(); await __bis(() => document.querySelector("#blatt .plan-raster"), "Plan fehlt");
          neuerStandHinweis(); await planArtWaehlen("gleittag"); await __pause(300);
          const nachNeuzeichnen = stand();
          blattZuOhneFrage(); await __pause(600); await planBlattOeffnen(); await __pause(600);   // das geschlossene Blatt behält den alten Inhalt: nicht darauf warten
          return {{nachNeuzeichnen, neuGeoeffnet: stand()}};""", seite="#/monat", breite=HANDY)
        self.assertIn("Neuer Stand", r["nachNeuzeichnen"] or "", r)
        self.assertEqual(r["neuGeoeffnet"], "", r)

    def test_statusbereich_wird_nicht_erneut_beschrieben(self):
        """Zweiter Sync mit Änderung: Der Satz steht schon, der Inhalt des Statusbereichs bleibt derselbe Knoten (sonst sagt der Screenreader ihn wieder an)."""
        r = self.zone(f"""{HELFER_JS}
          tagBearbeiten("2027-03-15"); await __bis(() => document.querySelector("#blatt #e-notiz"), "Blatt fehlt"); await __ruhig();
          neuerStandHinweis(); const erster = document.querySelector("#blatt-inh .blatt-stand").firstChild;
          neuerStandHinweis(); const jetzt = document.querySelector("#blatt-inh .blatt-stand");
          return {{gleich: jetzt.firstChild === erster, text: jetzt.textContent}};""", seite="#/monat", breite=HANDY)
        self.assertTrue(r["gleich"], r)
        self.assertIn("Neuer Stand", r["text"], r)

    def test_satz_folgt_dem_naechsten_blatt_mit_absicht(self):
        """Ersetzt blatt() ein offenes Blatt durch ein anderes (etwa Speichern und weiter), bleibt der Merker: Der neue Stand betrifft die ganze Seite, nicht nur dieses Blatt."""
        r = self.zone(f"""{HELFER_JS}
          tagBearbeiten("2027-03-15"); await __bis(() => document.querySelector("#blatt #e-notiz"), "Blatt fehlt"); await __ruhig();
          neuerStandHinweis(); tagBearbeiten("2027-03-16"); await __pause(600);
          return {{text: document.querySelector("#blatt-inh .blatt-stand")?.textContent}};""", seite="#/monat", breite=HANDY)
        self.assertIn("Neuer Stand", r["text"] or "", r)

    def test_offene_rueckfrage_bleibt_beim_nachziehen_des_planen_blatts(self):
        """Planen-Blatt mit gewähltem Tag, Schließen fragt „Änderungen verwerfen?“; ein Neuzeichnen durch den Sync (planBlattNachziehen) schließt die Rückfrage nicht."""
        r = self.zone(f"""{HELFER_JS}
          planBlattOeffnen(); await __bis(() => document.querySelector("#blatt .plan-raster"), "Plan fehlt");
          planTipp("2027-03-15"); await planBlattZeichnen(); blattZu(); await __bis(() => document.querySelector("#frage-ja"), "Rückfrage fehlt");
          uebernommenZeigen(); await __pause(1000);
          return {{da: !!document.querySelector("#frage-ja")}};""", seite="#/monat", breite=HANDY)
        self.assertTrue(r["da"], r)


if __name__ == "__main__":
    unittest.main()
