# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Durchgang 4 der Fehlersuche Web-Oberfläche (26.12.2026), unabhängig vom Bauteam geschrieben (nur Tests, erfundene Daten).

Die vier Punkte, die Durchgang 3 ausdrücklich ungeprüft ließ, je in echtem Chrome gegen einen Wegwerf-Dienst (Treiber und Hilfen aus test_gegen_dbg_2512_web,
Zeitzone der Seite per Emulation.setTimezoneOverride, Uhr der Seite verstellt wie in test_gegen_dbg3_2612_web):
(1) Zeitzonen und Umstellungstage: Heute, Tageswechsel, Monatsraster, Kommen und Gehen, Eintrag über Mitternacht.
(2) 10 Jahre Daten: Zeit und Speicher bei Suche, Jahr, Monat, Export und 100 Seitenwechseln.
(3) Nur Tastatur: Urlaub, Krank, Regeln, Escape und Fokus, Namen im Barrierebaum.
(4) Durchgang 3 angegriffen: zeitNachziehen auf Woche, Jahr, Urlaub und mit offener Eingabe.
Jede Probe prüft zuerst ihren Aufbau (Fehler „Aufbau: …“): Rot heißt sonst fehlendes Verhalten.

Zeitzone (Entscheidung des Entwicklers 27.12.2026: eine laufende Uhr zeigt überall die Uhrzeit ihrer Buchung, gerechnet wird in echten Minuten; es gilt die Zone des Rechenkerns):
- ZeitzoneStempeluhr (vorher rot, jetzt grün): Kommen und Gehen senden die Wanduhr des Dienstes (stempeluhr.js, jetztZeit mit wanduhr()), nicht die des Browsers.
- ZeitzoneEintraege (vorher rot, jetzt grün): tagblatt.js (bloeckeRechnen) entscheidet „Tag der Zeitumstellung“ nach dem Feld achse des Dienstes, nicht nach der Zone des Browsers; die Probe lädt den Monat vorher wie das Öffnen eines Tages.

Rot, solange die Behebung fehlt (Stand der Messung 26.12.2026):
- NurTastatur: Nach Eintragen, Löschen (Urlaub), Krank eintragen und Regeln speichern liegt der Fokus nirgends (Auslöser neu gezeichnet oder Leiste weg).
- TageswechselDurchgang3: Adresse mit Jahr (#/jahr/2026, Urlaub, Krank, Steuer, Sondertage) zeigt nach dem Jahreswechsel 2027 (zeitNachziehen verstellt `jahr`);
  Blättern mit offener Eingabe geht vom nachgezogenen zeitDatum aus und bleibt auf dem gezeigten Tag stehen."""
import calendar
import concurrent.futures
import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
import test_gegen_dbg_2512_web as grund  # noqa: E402
from test_gegen_dbg_2512_web import ALTER_TAG, BROWSER, HANDY, LAUF_MAX_S, MIT_BROWSER, NODE, RECHNER, MitSeite  # noqa: E402
from daten import stempel  # noqa: E402
from test_gegen_dbg2_2512_webapp import ANFANG, HELFER  # noqa: E402
from test_gegen_dbg3_2612_web import UHR_VORSTELLEN  # noqa: E402
from test_gegen_starthaenger import GRUND, LAGER, TREIBER, _lauf, web_bauen  # noqa: E402

NEW_YORK, TOKIO, UTC, BERLIN = "America/New_York", "Asia/Tokyo", "UTC", "Europe/Berlin"
ZONEN = (NEW_YORK, TOKIO, UTC)
# Umstellungstage der Fassung (Berlin) und die der fremden Zone selbst: (Zone, Vortag, Tag) als (Jahr, Monat, Tag).
UMSTELLUNGEN = ((BERLIN, (2026, 10, 24), (2026, 10, 25)), (BERLIN, (2027, 3, 27), (2027, 3, 28)),
                (NEW_YORK, (2026, 10, 31), (2026, 11, 1)), (NEW_YORK, (2027, 3, 13), (2027, 3, 14)))
ZONEN_AUFTRAG = "Emulation.setDeviceMetricsOverride"          # Befehl des Treibers, vor dem die Zeitzone gesetzt wird
# Der Treiber der Gegentests mit Zeitzone der Seite (A.zone) vor dem Öffnen.
TREIBER_ZONE = grund.TREIBER.replace(f'await cdp("{ZONEN_AUFTRAG}"', 'if (A.zone) await cdp("Emulation.setTimezoneOverride", {timezoneId: A.zone});\n  await cdp("' + ZONEN_AUFTRAG + '"', 1)
ZEILE_SKRIPT = "aus = {wert: await js(`(async () => { await __pause(500); await __ruhig(); ${A.skript} })()`)};"
ZEILE_MESSEN = """const messen = async () => { for (let i = 0; i < 2; i++) await cdp("HeapProfiler.collectGarbage"); const h = await cdp("Runtime.getHeapUsage"), d = await cdp("Memory.getDOMCounters");
    return {heap: h.usedSize, knoten: d.nodes, lauscher: d.jsEventListeners}; };
  await js("document.fonts.ready.then(() => 1)"); await warte(1500);
  const vorher = await messen(), wert = await js(`(async () => { await __pause(500); await __ruhig(); ${A.skript} })()`), nachher = await messen();
  aus = {wert, vorher, nachher};"""
if ZEILE_SKRIPT not in TREIBER_ZONE:
    raise AssertionError("Treiber umgebaut: Zeile des Skripts fehlt")
TREIBER_MESSEN = TREIBER_ZONE.replace(ZEILE_SKRIPT, ZEILE_MESSEN, 1)
# Tastatur: der Treiber führt Schritte aus (A.schritte): ["js", Rumpf] (Ergebnis wird gesammelt), ["taste", Name, Anzahl], ["text", Text],
# ["bis", Auswahl, Taste]: die Taste drücken, bis der Fokus auf dem Element der Auswahl liegt (Ergebnis: Zahl der Tastendrücke oder -1, wenn der Fokus nach 80 Schritten nicht dort liegt).
ZEILE_TASTEN = """const TASTEN = {Tab: [9, "Tab", ""], "Shift+Tab": [9, "Tab", "", 8], Enter: [13, "Enter", "\\r"], Escape: [27, "Escape", ""], " ": [32, "Space", " "], ArrowRight: [39, "ArrowRight", ""], ArrowDown: [40, "ArrowDown", ""], ArrowLeft: [37, "ArrowLeft", ""], ArrowUp: [38, "ArrowUp", ""]};
  await cdp("Emulation.setFocusEmulationEnabled", {enabled: true});
  await cdp("Accessibility.enable"); await cdp("DOM.enable");
  const drueck = async name => { const [vk, code, text, mod = 0] = TASTEN[name], key = name === "Shift+Tab" ? "Tab" : name === "Space" ? " " : name;
    await cdp("Input.dispatchKeyEvent", {type: text ? "keyDown" : "rawKeyDown", key, code, windowsVirtualKeyCode: vk, modifiers: mod, ...(text ? {text} : {})});
    await cdp("Input.dispatchKeyEvent", {type: "keyUp", key, code, windowsVirtualKeyCode: vk, modifiers: mod}); await warte(120); };
  const erg = [];
  await js(`(async () => { await __pause(500); await __ruhig(); })()`);
  for (const [art, a, b] of A.schritte) {
    if (art === "js") erg.push(await js(`(async () => { ${a} })()`));
    else if (art === "taste") for (let i = 0; i < (b || 1); i++) await drueck(a);
    else if (art === "text") await cdp("Input.insertText", {text: a});
    else if (art === "bis") { let n = -1; for (let i = 0; i < 80 && n < 0; i++) { await drueck(b || "Tab"); if (await js(`!!document.activeElement?.matches(${JSON.stringify(a)})`)) n = i + 1; } erg.push(n); }
    else if (art === "ax") {      // Barrierebaum von Chrome: bedienbare Knoten ohne Namen (Rolle und Beginn des Elements)
      const {nodes} = await cdp("Accessibility.getFullAXTree"), ROLLEN = ["button", "link", "textbox", "combobox", "checkbox", "radio", "spinbutton", "switch", "slider", "tab", "searchbox", "menuitem", "option"], ohne = [];
      for (const n of nodes) {
        if (n.ignored || !ROLLEN.includes(n.role?.value) || (n.name?.value || "").trim() || !n.backendDOMNodeId) continue;
        const d = await cdp("DOM.describeNode", {backendNodeId: n.backendDOMNodeId}).catch(() => null);
        ohne.push(n.role.value + " <" + (d?.node.nodeName || "?").toLowerCase() + " " + (d?.node.attributes || []).join("=").slice(0, 80) + ">");
      }
      erg.push(ohne);
    }
    else throw new Error("Schritt unbekannt: " + art);
    await js("(async () => { await __ruhig(); })()");
  }
  aus = {wert: erg};"""
TREIBER_TASTEN = TREIBER_ZONE.replace(ZEILE_SKRIPT, ZEILE_TASTEN, 1)
# Raster eines Monats aus der Seite: Tage, Leerzellen, Wochentag je Zelle und die Zelle „heute“.
RASTER_JS = """const zellen = [...document.querySelectorAll(".kal .kg .kz[data-d]")], leer = document.querySelectorAll(".kal .kg .kz.leer").length;
  const spalten = zellen.map((z, i) => [z.dataset.d, z.getAttribute("aria-label").split(" ")[0], (leer + i) % 7]);
  const raster = {tage: zellen.map(z => z.dataset.d), leer, heute: zellen.filter(z => z.classList.contains("heute")).map(z => z.dataset.d), spalten};"""


def probe_zone(port: int, skript: str, zone: str = "", seite: str = "#/start", breite: int = HANDY, messen: bool = False, schritte: list = None) -> object:
    """Wie probe() der Gegentests von 25.12., aber mit der Zeitzone zone (leer: wie der Rechner). messen: Rückgabe {wert, vorher, nachher} mit Heap,
    DOM-Knoten und Listenern nach erzwungener Speicherbereinigung vor und nach dem Skript."""
    schalter = "file:///" + os.path.join(HIER, "..", "werkzeuge", "pruefen", "chrome_schalter.mjs").replace("\\", "/")
    with tempfile.TemporaryDirectory(prefix="gegen-dbg4-", ignore_cleanup_errors=True) as ordner:
        treiber, auftrag = os.path.join(ordner, "treiber.mjs"), os.path.join(ordner, "auftrag.json")
        with open(treiber, "w", encoding="utf-8") as f:
            f.write((TREIBER_TASTEN if schritte else TREIBER_MESSEN if messen else TREIBER_ZONE).replace("@SCHALTER@", schalter))
        with open(auftrag, "w", encoding="utf-8") as f:
            json.dump({"skript": skript, "hash": seite, "breite": breite, "medien": [], "zone": zone, "schritte": schritte or []}, f)
        lauf = subprocess.run([NODE, treiber, BROWSER, os.path.join(ordner, "profil"), f"http://127.0.0.1:{port}/", auftrag],
                              capture_output=True, text=True, encoding="utf-8", timeout=LAUF_MAX_S)
    zeilen = [z for z in lauf.stdout.splitlines() if z.startswith("{")]
    if not zeilen:
        raise AssertionError(f"Treiber ohne Ergebnis: {lauf.stderr[-600:]}")
    aus = json.loads(zeilen[-1])
    if "fehler" in aus:
        raise AssertionError(aus["fehler"])
    return aus if messen else aus.get("wert")


class MitZone(MitSeite):
    """MitSeite mit wählbarer Zeitzone der Seite."""

    def zone(self, skript, zone="", **mehr):
        """probe_zone() gegen den Dienst dieses Tests."""
        return probe_zone(self.port, skript, zone, **mehr)


def tage_im_monat(jahr: int, monat: int) -> list:
    """Alle ISO-Daten des Monats (Soll für das Raster)."""
    return [datetime.date(jahr, monat, t).isoformat() for t in range(1, calendar.monthrange(jahr, monat)[1] + 1)]


@MIT_BROWSER
class Zeitzonen(MitZone):
    """Browser in fremder Zeitzone, Umstellungstage der Fassung und der Zone: Heute, Tageswechsel und Monatsraster stimmen, kein Tag doppelt oder fehlt."""

    def wechsel(self, zone, von, nach):
        """Uhr kurz vor Mitternacht auf von, dann auf nach (Ortszeit der Zone); liefert Heute, Raster des neuen Monats (Reiter Monat) und Jahr/Monat."""
        v, n = von, nach
        return self.zone(f"""{UHR_VORSTELLEN}
          __stelle({v[0]}, {v[1]}, {v[2]}, 23, 59, 50); await __pause(1200);
          const vorher = zeitHeuteIso(); __stelle({n[0]}, {n[1]}, {n[2]}, 0, 0, 5); await __pause(2500); await __ruhig();
          const nachher = zeitHeuteIso(), erster = zeitDatum;
          location.hash = "#/monat"; await __bis(() => document.querySelector(".kal .kg .kz[data-d]"), "Raster fehlt"); await __ruhig();
          {RASTER_JS}
          return {{vorher, nachher, erster, jahr, monat, raster, zone: Intl.DateTimeFormat().resolvedOptions().timeZone}};""", zone)

    def test_tageswechsel_und_monatsraster_an_umstellungstagen(self):
        """Je Zone und Umstellungstag: heute zieht auf den Tag nach, Reiter Monat zeigt jeden Tag genau einmal in der richtigen Spalte, „heute“ markiert den Tag."""
        for zone, von, nach in UMSTELLUNGEN:
            for browser_zone in (zone, *ZONEN):
                with self.subTest(browser_zone=browser_zone, tag=nach):
                    r = self.wechsel(browser_zone, von, nach)
                    self.assertEqual(r["zone"], browser_zone, r)
                    iso = "%04d-%02d-%02d" % nach
                    self.assertEqual((r["vorher"], r["nachher"]), ("%04d-%02d-%02d" % von, iso), r)
                    self.assertEqual((r["jahr"], r["monat"]), nach[:2], r)
                    self.assertEqual(r["raster"]["tage"], tage_im_monat(*nach[:2]), r)
                    self.assertEqual(r["raster"]["heute"], [iso], r)
                    self.assertEqual({s[2] for s in r["raster"]["spalten"] if s[0] == iso}, {(datetime.date(*nach).weekday())}, r)

    def test_jahreswechsel_in_fremder_zone(self):
        """31.12. auf 01.01. in jeder Zone: Heute und Monat ziehen nach; Schaltjahr 28.02.2028 auf 29.02."""
        for zone in ZONEN:
            for von, nach in (((2026, 12, 31), (2027, 1, 1)), ((2028, 2, 28), (2028, 2, 29)), ((2028, 2, 29), (2028, 3, 1))):
                with self.subTest(zone=zone, nach=nach):
                    r = self.wechsel(zone, von, nach)
                    self.assertEqual(r["nachher"], "%04d-%02d-%02d" % nach, r)
                    self.assertEqual(r["raster"]["tage"], tage_im_monat(*nach[:2]), r)



@MIT_BROWSER
class ZeitzoneStempeluhr(MitZone):
    """Der Dienst zählt in seiner Ortszeit (stempel.jetzt); die Seite in einer anderen Zone darf „Kommen“ und „Gehen“ nicht um den Zonenunterschied verschieben."""

    JETZT = (2026, 12, 7, 9, 0)                    # Montag, 09:00 Ortszeit des Dienstes (hier: des Rechners)

    def setUp(self):
        """Dienst und Uhr des Dienstes: stempel.jetzt() liefert den festen Zeitpunkt JETZT, bis der Test ihn mit uhr() verstellt."""
        super().setUp()
        self.stand = datetime.datetime(*self.JETZT).astimezone()
        ersatz = mock.patch.object(stempel, "jetzt", lambda: self.stand)
        ersatz.start()
        self.addCleanup(ersatz.stop)

    def uhr(self, stunde, minute):
        """Stellt die Uhr des Dienstes auf stunde:minute am selben Tag."""
        self.stand = self.stand.replace(hour=stunde, minute=minute)

    def kommen(self, zone):
        """Die Seite (Zone zone, Uhr der Seite = Zeitpunkt des Dienstes) bucht „Kommen Homeoffice“; Rückgabe: Fehlertext der Seite und Stand der Uhr des Dienstes."""
        ms = int(self.stand.timestamp() * 1000)
        r = self.zone(f"""{UHR_VORSTELLEN}
          window.__versatz = {ms} - Date.now();
          __klick("#fab"); await __bis(() => document.querySelector("#k-ho"), "Kommen-Knopf fehlt");
          __klick("#k-ho"); await __pause(1500); await __ruhig();
          return {{fehler: document.querySelector("#s-fehler")?.textContent || "", toast: document.querySelector("#toast")?.textContent || "", gesendet: __gesendet.map(x => x.daten),
                   lokal: new Date().getHours() + ":" + String(new Date().getMinutes()).padStart(2, "0")}};""", zone)
        return r, self.gut("GET", "/api/stempel")

    def test_kommen_bucht_die_minute_des_dienstes(self):
        """Kommen „jetzt“ in New York, Tokio und UTC bucht 09:00 (Ortszeit des Dienstes), nicht die Uhrzeit der Seite, und meldet keinen Fehler."""
        for zone in ZONEN:
            with self.subTest(zone=zone):
                try:
                    r, st = self.kommen(zone)
                    self.assertTrue(st.get("laeuft"), (r, st))
                    self.assertEqual(st.get("start_text"), "09:00", (zone, r, st))
                finally:                                     # auch nach einem Fehlschlag: die nächste Zone startet ohne laufende Uhr
                    self.js("POST", "/api/stempel", {"aktion": "verwerfen"})

    def test_gehen_bucht_die_minute_des_dienstes(self):
        """Uhr läuft seit 09:00; um 17:00 (Dienst) tippt die Person in New York, Tokio und UTC auf Gehen: Der Tag trägt 09:00 bis 17:00 (7:30 mit Pflichtpause)."""
        for nr, zone in enumerate(ZONEN):
            with self.subTest(zone=zone):
                self.stand = self.stand.replace(day=self.JETZT[2] + nr)                  # je Zone ein eigener Werktag, damit keine Buchung der vorigen stört
                datum = self.stand.date().isoformat()
                self.uhr(9, 0)
                self.gut("POST", "/api/stempel", {"aktion": "start", "art": "ho"})
                self.uhr(17, 0)
                try:
                    r = self.zone(f"""{UHR_VORSTELLEN}
                      window.__versatz = {int(self.stand.timestamp() * 1000)} - Date.now();
                      await __bis(() => stempelDaten?.laeuft, "Uhr läuft nicht"); __klick("#fab"); await __pause(1500); await __ruhig();
                      return {{blatt: __offenesBlatt(), fehler: document.querySelector("#s-fehler")?.textContent || "", gesendet: __gesendet.map(x => x.daten)}};""", zone)
                    tag = next(t for t in self.gut("GET", "/api/monat/2026/12")["tage"] if t["datum"] == datum)
                    self.assertFalse(self.gut("GET", "/api/stempel").get("laeuft"), (r, tag))
                    self.assertIn(tag["ho"], ("07:30", "7:30"), (r, tag))
                finally:
                    self.js("POST", "/api/stempel", {"aktion": "verwerfen"})


    def test_uhr_aus_anderer_zone_zeigt_und_bucht_ihre_uhrzeit(self):
        """Uhr um 09:00 New York gestartet; der Dienst steht jetzt in der Zone des Rechners (12:00 New York), die Seite in Tokio: Beginn 09:00 und Jetzt 12:00
        in der Zone der Buchung, Gehen bucht drei Stunden am Tag des Beginns."""
        new_york = datetime.timezone(datetime.timedelta(hours=-5))
        self.stand = datetime.datetime(*self.JETZT, tzinfo=new_york).replace(hour=9)
        self.gut("POST", "/api/stempel", {"aktion": "start", "art": "ho"})
        self.stand = self.stand.replace(hour=12)
        try:
            r = self.zone(f"""{UHR_VORSTELLEN}
              window.__versatz = {int(self.stand.timestamp() * 1000)} - Date.now();
              await __bis(() => stempelDaten?.laeuft, "Uhr läuft nicht"); await __pause(2500);          // der nächste Takt zieht heute auf den Kalendertag der Wanduhr nach
              const vorher = {{jetzt: jetztZeit(), start: stempelDaten.start_text, versatz: stempelDaten.versatz_min, heute: zeitHeuteIso()}};
              __klick("#fab"); await __pause(1500); await __ruhig();
              return {{vorher, blatt: __offenesBlatt(), fehler: document.querySelector("#s-fehler")?.textContent || ""}};""", TOKIO)
            tag = next(t for t in self.gut("GET", "/api/monat/2026/12")["tage"] if t["datum"] == "2026-12-07")
            self.assertEqual(r["vorher"], {"jetzt": "12:00", "start": "09:00", "versatz": -300, "heute": "2026-12-07"}, r)
            self.assertFalse(self.gut("GET", "/api/stempel").get("laeuft"), (r, tag))
            self.assertIn(tag["ho"], ("03:00", "3:00"), (r, tag))
        finally:
            self.js("POST", "/api/stempel", {"aktion": "verwerfen"})


@MIT_BROWSER
class ZeitzoneEintraege(MitZone):
    """Die Vorschau im Tagesblatt rechnet einen Berliner Tag: Das Ergebnis darf nicht davon abhängen, in welcher Zone der Browser steht."""

    # Umstellungstage der Fassung, doppelte Stunde (Herbst: 02:30 bis 02:10 echt), fehlende Stunde (Frühjahr), Mitternacht, 0 Minuten, gewöhnlicher Tag.
    FAELLE = (("2026-10-25", "02:30", "02:10"), ("2026-10-25", "01:30", "03:30"), ("2027-03-28", "01:30", "03:30"), ("2027-03-28", "02:30", "03:10"),
              ("2026-10-25", "22:00", "26:00"), ("2027-03-28", "22:00", "26:00"), ("2026-12-07", "09:00", "09:00"), ("2026-12-07", "08:00", "16:30"),
              ("2026-10-24", "10:00", "09:00"), ("2027-03-27", "10:00", "09:00"))     # Tag vor der Umstellung: gewöhnlicher Tag, Gehen vor Kommen wird abgelehnt

    def rechnen(self, zone):
        """Liefert zu jedem Fall die Antwort von bloeckeRechnen in der Zone zone (Tag erlaubt Mitternacht)."""
        return self.zone(f"""for (const [j, m] of [[2026, 10], [2027, 3]]) (await api("GET", `/monat/${{j}}/${{m}}`)).tage.forEach(achseMerken);   // wie beim Öffnen des Tages: der Dienst nennt die Umstellung
          KONFIG.stempel_mitternacht = true;                                  // erst jetzt: Beim Start geladene Regeln ersetzen KONFIG
          return {json.dumps(self.FAELLE)}.map(([d, k, g]) => bloeckeRechnen([{{art: "ho", kommen: k, gehen: g, pause: ""}}], d));""", zone)

    def test_tag_vor_der_umstellung_bleibt_ein_gewoehnlicher_tag(self):
        """Der Tag vor der Umstellung trägt den Sprung der Nacht in seinem Feld achse (Wanduhr bis 27:00), ist aber 24 Stunden lang: Gehen vor Kommen wird abgelehnt, in jeder Zone."""
        for zone in (BERLIN,) + ZONEN:
            with self.subTest(zone=zone):
                fehler = [r.get("fehler") for f, r in zip(self.FAELLE, self.rechnen(zone)) if f[0] in ("2026-10-24", "2027-03-27")]
                self.assertTrue(all(fehler), (zone, fehler))

    def test_vorschau_hangt_nicht_von_der_zone_des_browsers_ab(self):
        """Die Zone des Dienstes (hier Berlin, Zone der Seite wie der Rechner) ist die Vergleichsgröße für die Server-Fassung: New York, Tokio und UTC müssen für jeden Fall dasselbe liefern (sonst lehnt die Vorschau Einträge ab oder lässt sie zu, die der Dienst anders beurteilt)."""
        berlin = self.rechnen(BERLIN)
        for zone in ZONEN:
            with self.subTest(zone=zone):
                fremd = self.rechnen(zone)
                unterschiede = [(f, b, a) for f, b, a in zip(self.FAELLE, berlin, fremd) if b != a]
                self.assertEqual(unterschiede, [], f"{zone} weicht von Berlin ab")


BESTAND_ANFANG, BESTAND_ENDE = datetime.date(2017, 1, 2), datetime.date(2026, 12, 4)     # zehn Jahre bis zur Woche vor „heute“ der Probe
SUCHWORT = "Pruefnotiz"


def zehn_jahre() -> list:
    """Erfundene Werktage von BESTAND_ANFANG bis BESTAND_ENDE (Mo bis Fr): 6 Stunden HO und 2 Stunden Büro, jeder 7. Tag mit SUCHWORT in der Notiz."""
    tage, tag = [], BESTAND_ANFANG
    while tag <= BESTAND_ENDE:
        if tag.weekday() < 5:
            tage.append({"datum": tag.isoformat(), "art": "", "ho": "06:00", "dst": "02:00", "notiz": f"{SUCHWORT} {len(tage)}" if len(tage) % 7 == 0 else ""})
        tag += datetime.timedelta(days=1)
    return tage


@MIT_BROWSER
class GrosserBestand(MitZone):
    """Zehn Jahre Daten (rund 2 500 Tage): Seiten bleiben zügig, 100 Seitenwechsel lassen weder Speicher noch Listener noch Knoten wachsen."""

    SEITEN = ("#/monat/2020/5", "#/jahr/2020", "#/suche", "#/woche", "#/start", "#/export", "#/urlaub", "#/krank")

    def setUp(self):
        """Dienst mit dem alten Tag der Grundlage plus zehn Jahren Werktage (eine Anfrage, erst prüfen, dann schreiben)."""
        super().setUp()
        r = self.gut("POST", "/api/tage", {"tage": zehn_jahre()})
        self.assertGreater(r["tage"], 2400, r)

    def test_seiten_laden_in_angemessener_zeit(self):
        """Monat, Jahr, Suche über alle Jahre, Export und Start: jede Seite ist binnen 4 s (Suche und Export 8 s) fertig; die Suche findet jeden 7. Tag."""
        r = self.zone(f"""const zeit = {{}}, nav = async (name, hash) => {{ const t = performance.now(); location.hash = hash; await __pause(60); await __ruhig(); zeit[name] = Math.round(performance.now() - t); }};
          await nav("monat", "#/monat/2020/5"); await nav("jahr", "#/jahr/2020"); await nav("start", "#/start");
          await nav("suche_seite", "#/suche"); const t0 = performance.now();
          __tippen("#s-text", "{SUCHWORT}"); await __bis(() => document.querySelector("#s-zahl"), "Suchergebnis fehlt"); await __ruhig(); zeit.suche_text = Math.round(performance.now() - t0);
          const t1 = performance.now(); document.querySelector('#s-zeitraum button[data-v="alle"]').click(); await __pause(100); await __ruhig(); zeit.suche_alle = Math.round(performance.now() - t1);
          const treffer = document.querySelector("#s-zahl")?.textContent || "";
          await nav("export", "#/export"); await nav("urlaub", "#/urlaub"); await nav("krank", "#/krank");
          for (const d of ["export.csv", "export.json"]) {{ const t = performance.now(), b = await fetch("api/" + d).then(r => r.text()); zeit["datei_" + d] = Math.round(performance.now() - t); zeit["bytes_" + d] = b.length; }}
          return {{zeit, treffer}};""", seite="#/start", breite=RECHNER)
        print("Zeiten (ms):", r["zeit"], r["treffer"])
        langsam = {k: v for k, v in r["zeit"].items() if v > (8000 if k.startswith(("suche", "export", "datei")) else 4000) and not k.startswith("bytes")}
        self.assertEqual(langsam, {}, r)
        erwartet = len([t for t in zehn_jahre() if SUCHWORT in t["notiz"]])
        self.assertIn(str(erwartet), r["treffer"].replace(".", "").replace("\u00a0", ""), r)

    def test_hundert_seitenwechsel_wachsen_nicht(self):
        """100 Wechsel zwischen den Seiten: nach Speicherbereinigung wächst der Heap um höchstens 5 MB, Listener um höchstens 20 und Knoten um höchstens 200 (gemessen: 0,9 MB, 1, 4)."""
        wechsel = json.dumps([self.SEITEN[i % len(self.SEITEN)] for i in range(100)])
        r = self.zone(f"""const hashes = {wechsel}; let n = 0;
          for (const h of hashes) {{ location.hash = h; await __pause(40); await __ruhig(); n++; }}
          location.hash = "#/start"; await __pause(300); await __ruhig(); return n;""", seite="#/start", breite=RECHNER, messen=True)
        v, n = r["vorher"], r["nachher"]
        zuwachs = {"heap_mb": round((n["heap"] - v["heap"]) / 1048576, 1), "lauscher": n["lauscher"] - v["lauscher"], "knoten": n["knoten"] - v["knoten"]}
        print("Zuwachs nach 100 Seitenwechseln:", zuwachs, "vorher", v, "nachher", n)
        self.assertLessEqual(zuwachs["heap_mb"], 5, zuwachs)
        self.assertLessEqual(zuwachs["lauscher"], 20, zuwachs)
        self.assertLessEqual(zuwachs["knoten"], 200, zuwachs)

    def test_blatt_oeffnen_und_schliessen_waechst_nicht(self):
        """50-mal ein Tag im Monat öffnen und mit Escape schließen: Listener und Knoten wachsen nicht mit. Gemessen: beim ersten Öffnen einmalig 31 Listener und 324 Knoten
        (Blatt-Gerüst), danach nichts; gleiches Ergebnis bei 1, 10 und 150 Durchläufen, darum die Obergrenze knapp darüber."""
        r = self.zone(f"""for (let i = 0; i < 50; i++) {{ tagBearbeiten("{ALTER_TAG}"); await __bis(() => document.querySelector("#blatt #e-notiz"), "Blatt fehlt");
            document.dispatchEvent(new KeyboardEvent("keydown", {{key: "Escape", bubbles: true}})); await __bis(() => __offenesBlatt() === "", "Blatt bleibt offen"); }}
          await __ruhig(); return 50;""", seite="#/monat/2026/3", breite=RECHNER, messen=True)
        v, n = r["vorher"], r["nachher"]
        zuwachs = {"heap_mb": round((n["heap"] - v["heap"]) / 1048576, 1), "lauscher": n["lauscher"] - v["lauscher"], "knoten": n["knoten"] - v["knoten"]}
        print("Zuwachs nach 50 Blättern:", zuwachs)
        self.assertLessEqual(zuwachs["heap_mb"], 5, zuwachs)
        self.assertLessEqual(zuwachs["lauscher"], 40, zuwachs)
        self.assertLessEqual(zuwachs["knoten"], 400, zuwachs)


WER_JS = """window.__wer = () => { const e = document.activeElement; if (!e || e === document.body) return "(kein Fokus)";
  return (e.id ? "#" + e.id : e.tagName.toLowerCase() + (e.className ? "." + String(e.className).split(" ")[0] : "")) + " | " + (e.getAttribute("aria-label") || e.textContent || "").trim().slice(0, 40); };
return true;"""
NAME_JS = """const ohne = [...document.querySelectorAll("%s input:not([type=hidden]), %s select, %s textarea, %s button, %s [role=button], %s a[href]")].filter(e => e.getClientRects().length).filter(e => {
  const id = e.id && document.querySelector(`label[for="${e.id}"]`);
  return !(e.getAttribute("aria-label") || e.getAttribute("aria-labelledby") || e.title || e.closest("label") || id || e.textContent.trim()); }).map(e => e.outerHTML.slice(0, 90));
return ohne;"""


def namen_js(wurzel: str) -> str:
    """Skript, das alle sichtbaren Felder und Knöpfe unter wurzel ohne zugänglichen Namen als Liste liefert."""
    return NAME_JS % ((wurzel,) * 6)


@MIT_BROWSER
class NurTastatur(MitZone):
    """Urlaub, Krank und Regeln nur mit Tastatur: alles ist erreichbar, Escape schließt, der Fokus kehrt zum Auslöser zurück, nichts hält ihn fest."""

    def test_urlaub_planen_und_loeschen(self):
        """Urlaub planen (Tab, Enter, Pfeiltasten), mit Escape schließen (Fokus am Knopf), eintragen, den Zeitraum mit Enter löschen; Escape in der Rückfrage lässt ihn stehen."""
        taste = lambda t, n=1: ["taste", t, n]  # noqa: E731
        r = self.zone("", seite="#/urlaub", breite=RECHNER, schritte=[
            ["js", WER_JS], ["bis", ".pl-neu"], taste("Enter"), ["js", "await __pause(500); return [__offenesBlatt(), __wer()];"],
            taste("Escape"), ["js", "await __pause(400); return [__offenesBlatt(), __wer()];"],
            ["bis", ".pl-neu"], taste("Enter"), ["js", namen_js("#blatt")], ["bis", "#pl-vor"], taste("Enter"), ["bis", '#blatt .plan-raster button[tabindex="0"]'],
            taste("ArrowDown"), taste("Enter"), taste("ArrowDown"), taste("Enter"), ["js", "return [document.querySelector('#pl-vorschau')?.textContent || '', document.querySelector('#pl-ok').disabled];"],
            ["bis", "#pl-ok"], taste("Enter"), ["js", "await __pause(800); return [__offenesBlatt(), __wer(), (await (await fetch('api/planung')).json()).zeitraeume.length];"],
            ["bis", '[data-klick="planLoeschen"]'], taste("Enter"), ["js", "return [__offenesBlatt(), __wer()];"],
            taste("Escape"), ["js", "await __pause(400); return [__offenesBlatt(), __wer(), (await (await fetch('api/planung')).json()).zeitraeume.length];"],
            ["bis", '[data-klick="planLoeschen"]'], taste("Enter"), ["bis", "#frage-ja"], taste("Enter"),
            ["js", "await __pause(800); return [__offenesBlatt(), __wer(), (await (await fetch('api/planung')).json()).zeitraeume.length];"]])
        (_, _, blatt_auf, blatt_zu, _, namen, _, _, vorschau, _, eingetragen, _, frage_auf, frage_zu, _, _, geloescht) = r
        self.assertEqual(blatt_auf[0], "Urlaub planen", r)
        self.assertTrue(blatt_auf[1].startswith("#blatt-inh"), f"Fokus nach dem Öffnen nicht im Blatt: {blatt_auf}")
        self.assertEqual(blatt_zu[0], "", r)
        self.assertIn("Urlaub planen", blatt_zu[1], f"Escape: Fokus nicht am Auslöser: {blatt_zu}")
        self.assertEqual(namen, [], "Felder oder Knöpfe ohne Namen im Blatt")
        self.assertFalse(vorschau[1], f"Eintragen bleibt gesperrt: {vorschau}")
        self.assertEqual((eingetragen[0], eingetragen[2]), ("", 1), r)
        self.assertTrue(frage_auf[1].startswith("#frage-nein"), f"Rückfrage: Fokus auf dem sicheren Knopf erwartet: {frage_auf}")
        self.assertIn("Zeitraum löschen", frage_zu[1], f"Escape in der Rückfrage: Fokus nicht am Auslöser: {frage_zu}")
        self.assertEqual(frage_zu[2], 1, "Escape in der Rückfrage darf nichts löschen")
        self.assertEqual(geloescht[2], 0, r)
        with self.subTest("Fokus nach dem Eintragen"):
            self.assertNotIn("kein Fokus", eingetragen[1], "Nach dem Eintragen liegt der Fokus nirgends (Seite neu gezeichnet, Auslöser weg)")
        with self.subTest("Fokus nach dem Löschen"):
            self.assertNotIn("kein Fokus", geloescht[1], "Nach dem Löschen liegt der Fokus nirgends")

    def test_krank_eintragen(self):
        """Krank eintragen nur mit Tastatur (Uhr der Seite im November): Tage mit Pfeiltasten wählen, Eintragen, Fokus danach nicht verloren."""
        taste = lambda t, n=1: ["taste", t, n]  # noqa: E731
        r = self.zone("", seite="#/start", breite=RECHNER, schritte=[
            ["js", WER_JS], ["js", f"{UHR_VORSTELLEN}\n__stelle(2026, 11, 18, 10, 0, 0); await __pause(2500); location.hash = '#/krank'; await __pause(800); await __ruhig(); return location.hash;"],
            ["bis", ".kr-neu"], taste("Enter"), ["js", "await __pause(500); return [__offenesBlatt(), __wer()];"], ["js", namen_js("#blatt")],
            ["bis", '#blatt .plan-raster button[tabindex="0"]'], ["js", "return document.activeElement.getAttribute('aria-label');"], taste("ArrowLeft"), taste("Enter"), taste("ArrowRight"), taste("Enter"),
            ["js", "return [document.querySelector('#pl-vorschau')?.textContent || '', document.querySelector('#pl-ok').disabled];"],
            ["bis", "#pl-ok"], taste("Enter"),
            ["js", "await __pause(800); const m = await (await fetch('api/monat/2026/11')).json(); return [__offenesBlatt(), __wer(), m.tage.filter(t => t.art === 'krank').map(t => t.datum), document.querySelector('#blatt .fehler, #pl-fehler')?.textContent || ''];"]])
        namen, vorschau, ergebnis = r[4], r[7], r[9]
        self.assertEqual(namen, [], "Felder oder Knöpfe ohne Namen im Blatt")
        self.assertFalse(vorschau[1], f"Eintragen bleibt gesperrt: {vorschau}")
        self.assertEqual((ergebnis[0], ergebnis[2]), ("", ["2026-11-17", "2026-11-18"]), r)
        with self.subTest("Fokus nach dem Eintragen"):
            self.assertNotIn("kein Fokus", ergebnis[1], "Nach „Krank eintragen“ liegt der Fokus nirgends")

    def test_regeln_aendern_und_speichern(self):
        """Regeln (Silvester frei aus) nur mit Tastatur ändern und speichern; die Leiste „Regeln speichern“ ist mit Tab erreichbar."""
        taste = lambda t, n=1: ["taste", t, n]  # noqa: E731
        r = self.zone("", seite="#/einstellungen/arbeitszeit", breite=RECHNER, schritte=[
            ["js", WER_JS], ["js", "return [...document.querySelectorAll('details')].map(d => [d.open, d.querySelector('summary')?.textContent.trim().slice(0, 30), !!d.querySelector('#r-sy')]);"],
            ["js", "const d = document.querySelector('details:has(#r-sy)'); window.__summe = d ? '#' + (d.id || '') : ''; d.querySelector('summary').id = 'pruef-sum'; return d.open;"],
            ["bis", "#pruef-sum"], taste("Enter"), ["js", "await __pause(300); return [document.querySelector('details:has(#r-sy)').open, __wer()];"],
            ["bis", "#r-sy"], taste(" "), ["js", "await __pause(300); return [document.querySelector('#r-sy').checked, !!document.querySelector('.regeln-leiste:not([hidden])'), __wer()];"],
            ["bis", '[data-klick="regelnSpeichern"]'], taste("Enter"),
            ["js", "await __pause(1000); return [KONFIG.silvester_frei, __wer(), document.querySelector('#r-fehler')?.textContent || '', document.querySelector('#toast')?.textContent || ''];"]])
        geoeffnet, geaendert, gespeichert = r[4], r[6], r[8]
        self.assertTrue(geoeffnet[0], "Enter auf der Überschrift klappt die Gruppe nicht auf")
        self.assertEqual(geaendert[:2], [False, True], f"Leiste „Regeln speichern“ erscheint nicht nach der Änderung: {geaendert}")
        self.assertFalse(gespeichert[0], gespeichert)
        self.assertIn("gespeichert", gespeichert[3], gespeichert)
        with self.subTest("Fokus nach dem Speichern"):
            self.assertNotIn("kein Fokus", gespeichert[1], "Nach „Regeln speichern“ liegt der Fokus nirgends (die Leiste verschwindet mit dem Fokus)")

    def test_tab_bleibt_im_offenen_blatt_und_escape_loest(self):
        """Mit offenem Blatt „Urlaub planen“ wandert der Fokus bei 40-mal Tab und 10-mal Umschalt+Tab nie auf die Seite dahinter; Escape schließt trotzdem."""
        schritte = [["js", WER_JS], ["bis", ".pl-neu"], ["taste", "Enter", 1], ["js", "await __pause(500); return __offenesBlatt();"]]
        for taste_, n in (("Tab", 40), ("Shift+Tab", 10)):
            for _ in range(n):
                schritte += [["taste", taste_, 1], ["js", "const e = document.activeElement; return e === document.body ? 'körper' : e.closest('#blatt') ? 'blatt' : 'seite';"]]
        schritte += [["taste", "Escape", 1], ["js", "await __pause(400); return [__offenesBlatt(), __wer()];"]]
        r = self.zone("", seite="#/urlaub", breite=RECHNER, schritte=schritte)
        orte = [x for x in r if x in ("blatt", "körper", "seite")]
        self.assertEqual(len(orte), 50, r)
        self.assertEqual(orte.count("seite"), 0, f"Der Fokus lag {orte.count('seite')}-mal auf der Seite hinter dem Blatt")     # „körper“ = Wechsel zur Oberfläche des Browsers, erlaubt
        self.assertEqual(r[-1][0], "", r[-1])


@MIT_BROWSER
class Barrierebaum(MitZone):
    """Im Barrierebaum von Chrome hat jedes bedienbare Element (Knopf, Link, Feld, Auswahl, Haken) einen Namen, auf den wichtigsten Seiten und in den Blättern."""

    SEITEN = ("#/start", "#/tag", "#/woche", "#/monat", "#/jahr", "#/urlaub", "#/krank", "#/suche", "#/export", "#/einstellungen/arbeitszeit", "#/einstellungen/person", "#/sicherung")

    def test_alle_bedienbaren_elemente_haben_einen_namen(self):
        """Seiten (Handy und Rechner, mit offenen Gruppen der Regeln) und die Blätter Tag, Urlaub planen, Krank eintragen, Kommen: keine Rolle ohne Namen."""
        schritte = [["js", "document.querySelectorAll('details').forEach(d => { d.open = true; }); return true;"]]
        for seite in self.SEITEN:
            schritte += [["js", f"location.hash = '{seite}'; await __pause(700); await __ruhig(); document.querySelectorAll('details').forEach(d => {{ d.open = true; }}); return '{seite}';"], ["ax"]]
        for name, auf in (("tag", f'tagBearbeiten("{ALTER_TAG}")'), ("urlaub", "planBlattOeffnen(false)"), ("krank", "planBlattOeffnen(true)"), ("kommen", "schnellKommen()"), ("stempel", "stempelBlatt()")):
            schritte += [["js", f"location.hash = '#/monat/2026/3'; await __pause(600); {auf}; await __pause(900); await __ruhig(); return '{name}';"], ["ax"], ["js", "blattZuOhneFrage(); return true;"]]
        schritte += [["js", "location.hash = '#/start'; await __pause(500); document.body.insertAdjacentHTML('beforeend', '<button id=\"pruef-ohne-name\"></button>'); return 'kontrolle';"], ["ax"]]
        for breite in (HANDY, RECHNER):
            r = self.zone("", seite="#/start", breite=breite, schritte=schritte)
            orte, listen = [x for x in r if isinstance(x, str)], [x for x in r if isinstance(x, list)]
            self.assertEqual(len(orte), len(self.SEITEN) + 5 + 1, r)
            self.assertEqual(len(listen[-1]), 1, f"Kontrolle: ein Knopf ohne Namen muss auffallen: {listen[-1]}")
            with self.subTest(breite=breite):
                self.assertEqual({o: l for o, l in zip(orte[:-1], listen[:-1]) if l}, {}, "bedienbare Elemente ohne Namen im Barrierebaum")


MITTERNACHT_JS = UHR_VORSTELLEN + """
const nacht = async (von, nach) => { __stelle(...von, 23, 59, 50); await __pause(1200); __stelle(...nach, 0, 0, 5); await __pause(2500); };"""
JAHRESKOPF = r"""(document.querySelector("#inhalt").innerText.match(/(?:Jahr|Erholungsurlaub|Kranktage|Homeoffice|Sonderurlaub) (\d{4})/) || [])[1]"""


@MIT_BROWSER
class TageswechselDurchgang3(MitZone):
    """zeitNachziehen (Durchgang 3) beim Tages-, Wochen- und Jahreswechsel auf den Seiten Woche, Monat, Jahr, Urlaub, Krank, Tag, auch mit offener Eingabe."""

    def seite_nach_nacht(self, seite, von, nach, breite=HANDY):
        """Öffnet seite, lässt die Uhr von (Jahr, Monat, Tag) kurz vor Mitternacht auf nach springen; liefert Adresse, Jahr der Überschrift und Jahr/Monat/Tag der Seite."""
        return self.zone(f"""{MITTERNACHT_JS}
          await nacht({list(von)}, {list(nach)}); await __ruhig();
          return {{hash: location.hash, kopf: {JAHRESKOPF}, titel: document.querySelector("#inhalt").innerText.slice(0, 60).replace(/\\n/g, " "), jahr, monat, zeitDatum}};""", seite=seite, breite=breite)

    def test_adresse_mit_jahr_zeigt_nach_dem_jahreswechsel_weiter_dieses_jahr(self):
        """Wer #/jahr/2026 (oder Urlaub, Krank, Steuer, Sondertage mit 2026) offen hat, sieht nach Mitternacht zum 01.01.2027 weiter 2026: Die Adresse sagt es, ein Neuladen zeigte es auch."""
        for seite in ("jahr", "urlaub", "krank", "steuer", "sondertage"):
            with self.subTest(seite=seite):
                r = self.seite_nach_nacht(f"#/{seite}/2026", (2026, 12, 31), (2027, 1, 1))
                self.assertEqual(r["hash"], f"#/{seite}/2026", r)
                self.assertEqual(r["kopf"], "2026", f"Adresse und Anzeige stimmen nicht überein: {r}")

    def test_adresse_ohne_jahr_folgt_dem_neuen_jahr(self):
        """Ohne Jahr in der Adresse rückt die Anzeige mit dem Kalender: Jahr, Urlaub und Krank zeigen 2027."""
        for seite in ("jahr", "urlaub", "krank"):
            with self.subTest(seite=seite):
                r = self.seite_nach_nacht(f"#/{seite}", (2026, 12, 31), (2027, 1, 1))
                self.assertEqual(r["kopf"], "2027", r)

    def test_woche_folgt_der_neuen_kalenderwoche(self):
        """Sonntag 03.01.2027 (KW 53) auf Montag 04.01.2027 (KW 1): #/woche zeigt KW 1; #/woche/2026/53 bleibt bei KW 53."""
        neu = self.seite_nach_nacht("#/woche", (2027, 1, 3), (2027, 1, 4))
        self.assertTrue(neu["titel"].startswith("‹ KW 1"), neu)
        fest = self.seite_nach_nacht("#/woche/2026/53", (2027, 1, 3), (2027, 1, 4))
        self.assertTrue(fest["titel"].startswith("‹ KW 53"), fest)

    def test_blaettern_nach_mitternacht_geht_vom_gezeigten_tag_aus(self):
        """Am Rechner steht #/tag/2026-12-31 mit dem Cursor im Notizfeld (offene Eingabe, kein Neuzeichnen). Nach Mitternacht führt ‹ auf den 30.12., nicht auf denselben Tag."""
        r = self.zone(f"""{MITTERNACHT_JS}
          await __bis(() => document.querySelector("#tag-daneben #e-notiz, #e-notiz"), "Feld der Spalte fehlt"); document.querySelector("#e-notiz").focus();
          await nacht([2026, 12, 31], [2027, 1, 1]); const vorher = location.hash;
          document.querySelector('[data-klick="zeitBlaettern"][data-arg="[-1]"]').click(); await __pause(1500); await __ruhig();
          return {{vorher, nachher: location.hash, rueckfrage: !!document.querySelector("#frage-ja"), blatt: __offenesBlatt(), titel: document.querySelector("#inhalt").innerText.slice(0, 40)}};""", seite="#/tag/2026-12-31", breite=RECHNER)
        self.assertEqual(r["vorher"], "#/tag/2026-12-31", r)
        self.assertFalse(r["rueckfrage"] or r["blatt"], f"Aufbau: eine Rückfrage oder ein Blatt hielt das Blättern auf: {r}")
        self.assertEqual(r["nachher"], "#/tag/2026-12-30", r)

    def test_speichern_nach_mitternacht_trifft_den_geoeffneten_tag(self):
        """Blatt für den 30.12. offen, Mitternacht vergeht, Speichern: Die Notiz steht am 30.12., der 01.01. bleibt leer, das Blatt blieb bis dahin offen."""
        r = self.zone(f"""{MITTERNACHT_JS}
          tagBearbeiten("2026-12-30"); await __bis(() => document.querySelector("#blatt #e-notiz"), "Blatt fehlt"); await __ruhig();
          __tippen("#blatt #e-notiz", "Nachtnotiz-4"); await nacht([2026, 12, 31], [2027, 1, 1]);
          const offen = __offenesBlatt(), notiz = document.querySelector("#blatt #e-notiz")?.value || "";
          __klick("#blatt #e-ok"); await __pause(1200); await __ruhig();
          return {{offen, notiz, hash: location.hash, kopf: document.querySelector("#inhalt").innerText.slice(0, 40)}};""", seite="#/monat", breite=HANDY)
        self.assertNotEqual(r["offen"], "", r)
        self.assertEqual(r["notiz"], "Nachtnotiz-4", r)
        dez = {t["datum"]: t["notiz"] for t in self.gut("GET", "/api/monat/2026/12")["tage"]}
        jan = {t["datum"]: t["notiz"] for t in self.gut("GET", "/api/monat/2027/1")["tage"]}
        self.assertEqual(dez["2026-12-30"], "Nachtnotiz-4", (r, dez))
        self.assertEqual(jan["2027-01-01"], "", (r, jan))

    def test_app_verborgen_ueber_die_nacht_zieht_beim_zurueckkehren_nach(self):
        """Die App ist über Mitternacht verborgen (document.hidden), danach wieder sichtbar: heute, Monat und Anzeige stehen sofort auf dem neuen Tag."""
        r = self.zone(f"""{UHR_VORSTELLEN}
          const vor = zeitHeuteIso(); let versteckt = true; Object.defineProperty(document, "hidden", {{get: () => versteckt, configurable: true}});
          __stelle(2026, 12, 31, 23, 59, 50); await __pause(1200);
          __stelle(2027, 1, 1, 7, 30, 0); await __pause(2500); const waehrend = zeitHeuteIso();
          versteckt = false; document.dispatchEvent(new Event("visibilitychange")); await __pause(1500); await __ruhig();
          return {{vor, waehrend, danach: zeitHeuteIso(), kopf: document.querySelector("#inhalt").innerText.slice(0, 60).replace(/\\n/g, " "), jahr, monat}};""", seite="#/monat", breite=HANDY)
        self.assertEqual(r["waehrend"], r["vor"], f"verborgen darf nichts nachziehen: {r}")
        self.assertEqual(r["danach"], "2027-01-01", r)
        self.assertEqual((r["jahr"], r["monat"]), (2027, 1), r)
        self.assertIn("Januar 2027", r["kopf"], r)


# ---- Web-App ohne Server (Pyodide) in fremder Zeitzone: Rechenkern und Seite zählen dieselbe Ortszeit.
WEBAPP_FAELLE = {"ny": NEW_YORK, "tokio": TOKIO, "utc": UTC}
WEBAPP_TREIBER = ANFANG + r"""
  async ny() { return FAELLE.zone(); }, async tokio() { return FAELLE.zone(); }, async utc() { return FAELLE.zone(); },
  async zone() {                                   // FALL (ny, tokio, utc) steht in der Tabelle der Zonen; die Zone gilt vor dem ersten Öffnen für Seite und Arbeitsfaden
    await cdp("Emulation.setTimezoneOverride", {timezoneId: WEBAPP_ZONEN[FALL]}, seite);
    await starten();
    const faden = await imFaden(`Intl.DateTimeFormat().resolvedOptions().timeZone`).then(r => r.result.value).catch(() => null);
    const start = await anfrage("POST", "api/stempel", {aktion: "start", art: "ho", beginn: ""});
    const st = await js(`fetch("api/stempel").then(r => r.json())`);
    const lokal = await js(`(() => { const d = new Date(), z = n => String(n).padStart(2, "0"); return [z(d.getHours()) + ":" + z(d.getMinutes()), d.getFullYear() + "-" + z(d.getMonth() + 1) + "-" + z(d.getDate())]; })()`);
    return {zone: await js(`Intl.DateTimeFormat().resolvedOptions().timeZone`), faden, start, laeuft: st.laeuft, start_text: st.start_text, start_datum: st.start_datum, lokal};
  },
"""


@unittest.skipIf(GRUND, GRUND)
class WebAppZeitzone(unittest.TestCase):
    """Die Web-App ohne Server in New York, Tokio und UTC: „Kommen jetzt“ bucht die Ortszeit der Seite (Rechenkern im selben Browser)."""

    @classmethod
    def setUpClass(cls):
        """Baut die Web-App einmal und spielt je Zone einen Fall."""
        ordner = tempfile.mkdtemp(prefix="pruef-dbg4-")
        try:
            web, treiber = os.path.join(ordner, "web"), os.path.join(ordner, "treiber.mjs")
            web_bauen.bauen(web, LAGER)
            quelle = TREIBER.replace(ANFANG, HELFER + WEBAPP_TREIBER.replace("WEBAPP_ZONEN[FALL]", json.dumps(WEBAPP_FAELLE) + "[FALL]"), 1)
            with open(treiber, "w", encoding="utf-8") as f:
                f.write(quelle)
            with concurrent.futures.ThreadPoolExecutor(len(WEBAPP_FAELLE)) as pool:
                cls.ergebnis = dict(zip(WEBAPP_FAELLE, pool.map(lambda fall: _lauf(treiber, web, fall), WEBAPP_FAELLE)))
        finally:
            shutil.rmtree(ordner, ignore_errors=True)

    def test_kommen_jetzt_bucht_die_ortszeit_der_seite(self):
        """Startzeit und Starttag der Uhr stimmen mit Uhrzeit und Datum der Seite überein (höchstens eine Minute Unterschied)."""
        for name, zone in WEBAPP_FAELLE.items():
            with self.subTest(zone=zone):
                e = self.ergebnis[name]
                self.assertNotIn("fehler", e, e)
                self.assertEqual(e["zone"], zone, f"Aufbau: Zone der Seite nicht gesetzt: {e}")
                self.assertEqual(e["start"], 200, e)
                self.assertEqual(e["start_datum"], e["lokal"][1], e)
                h, m = (int(x) for x in e["start_text"].split(":"))
                lh, lm = (int(x) for x in e["lokal"][0].split(":"))
                self.assertLessEqual(abs((h * 60 + m) - (lh * 60 + lm)), 1, e)
