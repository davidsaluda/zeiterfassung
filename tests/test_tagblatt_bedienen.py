# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Thema „Tagesblatt bedienen“ (Plan 09.12.2026, Team T9): Enter springt im Tagesblatt zum nächsten Feld (U22), „Speichern und nächster fehlender
Tag“ nach einem Zu-tun-Link (U3), Attest-Datum für eine ganze Krankphase (U6)."""
import json
import os
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))                # tests/webtext.py
import webtext  # noqa: E402
from tests.testhilfen import json_anfrage  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")


def node_json(prog: str):
    """Führt prog in Node aus und liefert die letzte Zeile der Ausgabe als JSON; Fehler von Node als AssertionError."""
    lauf = subprocess.run(["node", "-e", prog], capture_output=True, text=True, encoding="utf-8")
    if lauf.returncode:
        raise AssertionError(lauf.stderr)
    return json.loads(lauf.stdout.strip().splitlines()[-1])


# Attrappe eines Blatts: Felder mit Kennung, sichtbar/gesperrt/nur lesen; focus und click schreiben ins Protokoll.
ENTER_ATTRAPPE = """
const log = [];
const feld = (id, o = {}) => ({id, type: o.type || "text", disabled: !!o.disabled, readOnly: !!o.ro, sichtbar: o.sichtbar !== false,
  getClientRects() { return this.sichtbar ? [1] : []; }, focus() { log.push("fokus " + id); }, blur() { log.push("blur " + id); },
  matches(s) { return this.type === "select" ? s.includes("select") : s.includes("input") && (this.type !== "checkbox" || s.includes(":is(input")); }, closest() { return wurzel; }});
let felder = [], tagesblatt = true;
const prim = {click() { log.push("speichern"); }};
const wurzel = {querySelectorAll: () => felder.filter(f => f.type !== "checkbox"), querySelector: s => s === ".knoepfe button.prim" ? prim : s === "#e-ok" ? (tagesblatt ? prim : null) : null};
const document = {activeElement: null};
const taste = (key, mod = {}) => { let weg = false; const r = enterImBlatt({key, ctrlKey: !!mod.ctrl, metaKey: !!mod.meta, repeat: !!mod.repeat, preventDefault() { weg = true; }}); return [r, weg]; };
"""


@MIT_NODE
class EnterImTagesblatt(unittest.TestCase):
    """U22: Enter geht zum nächsten bedienbaren Feld, im letzten speichert es; Strg+Enter speichert immer; andere Blätter speichern wie bisher."""

    def lauf(self, schritte: str):
        """Lädt enterImBlatt und naechstesFeld aus bausteine/blatt.js mit der Attrappe und führt schritte aus; Rückgabe: Protokoll."""
        js = webtext.lesen("bausteine/blatt.js")
        konst = "\n".join(z for z in js.splitlines() if z.startswith("const ENTER_"))
        prog = "\n".join([ENTER_ATTRAPPE, konst, webtext.block(js, "function naechstesFeld("), webtext.block(js, "function enterImBlatt("), schritte,
                          "console.log(JSON.stringify(log));"])
        return node_json(prog)

    def test_springt_zum_naechsten_sichtbaren_feld(self):
        log = self.lauf('felder = [feld("e-ho"), feld("e-dst", {ro: true}), feld("e-kommen", {sichtbar: false}), feld("e-frei", {type: "checkbox"}), feld("e-notiz")];'
                        'document.activeElement = felder[0]; taste("Enter");')
        self.assertEqual(log, ["fokus e-notiz"])

    def test_letztes_feld_speichert(self):
        log = self.lauf('felder = [feld("e-ho"), feld("e-notiz")]; document.activeElement = felder[1]; taste("Enter");')
        self.assertEqual(log, ["blur e-notiz", "speichern"])

    def test_strg_enter_speichert_immer(self):
        log = self.lauf('felder = [feld("e-ho"), feld("e-notiz")]; document.activeElement = felder[0]; taste("Enter", {ctrl: true}); taste("Enter", {meta: true});')
        self.assertEqual(log, ["blur e-ho", "speichern", "blur e-ho", "speichern"])

    def test_gehaltenes_enter_laeuft_nicht_durch(self):
        log = self.lauf('felder = [feld("a"), feld("b")]; document.activeElement = felder[0]; log.push(JSON.stringify(taste("Enter", {repeat: true})));')
        self.assertEqual(log, ["[false,false]"])

    def test_strg_enter_auch_aus_auswahl_und_haken(self):
        log = self.lauf('felder = [feld("a"), feld("b")]; document.activeElement = feld("art", {type: "select"}); taste("Enter", {ctrl: true});'
                        'document.activeElement = feld("frei", {type: "checkbox"}); taste("Enter", {ctrl: true}); log.push(JSON.stringify(taste("Enter")));')
        self.assertEqual(log, ["blur art", "speichern", "blur frei", "speichern", "[false,false]"])

    def test_anderes_blatt_speichert_sofort(self):
        log = self.lauf('tagesblatt = false; felder = [feld("a"), feld("b")]; document.activeElement = felder[0]; taste("Enter");')
        self.assertEqual(log, ["blur a", "speichern"])

    def test_andere_tasten_unberuehrt(self):
        log = self.lauf('felder = [feld("a")]; document.activeElement = felder[0]; log.push(JSON.stringify(taste("Tab")));')
        self.assertEqual(log, ["[false,false]"])

    def test_anlauf_nutzt_es(self):
        self.assertIn("if (enterImBlatt(e)) return;", webtext.lesen("anlauf.js"))
        self.assertNotIn("document.activeElement.blur(); prim.click()", webtext.lesen("anlauf.js"))


@MIT_NODE
class NaechsterFehlenderTag(unittest.TestCase):
    """U3: Über einen Zu-tun-Link geöffnet, bietet das Tagesblatt „Speichern und weiter (noch n)“ zum nächsten fehlenden Tag; ohne weiteren Tag fehlt der Knopf."""

    def lauf(self, schritte: str):
        """Lädt die Nachtrag-Helfer aus bausteine/tagblatt.js und führt schritte aus (Ausgabe per console.log als JSON)."""
        js = webtext.lesen("bausteine/tagblatt.js")
        teile = [z for z in js.splitlines() if z.startswith(("let nachtragTage", "const nachtragNaechster", "const NACHTRAG_KNOPF", "const NACHTRAG_ZIEL", "const nachtragKnopf"))]
        prog = "\n".join(["const esc = s => String(s);", *teile, webtext.block(js, "function nachtragNehmen("), schritte])
        return node_json(prog)

    def test_rest_ohne_den_offenen_tag(self):
        r = self.lauf('nachtragTage = ["2026-12-01", "2026-12-02", "2026-12-04"]; const a = nachtragNehmen("2026-12-02");'
                      'console.log(JSON.stringify([a, nachtragTage]));')
        self.assertEqual(r, [["2026-12-01", "2026-12-04"], None])          # einmal genommen, danach vergessen

    def test_fremder_tag_ohne_kette(self):
        r = self.lauf('nachtragTage = ["2026-12-01"]; console.log(JSON.stringify([nachtragNehmen("2026-11-30"), nachtragNehmen("2026-12-01")]));')
        self.assertEqual(r, [[], []])                                      # Merker aus einem anderen Weg gilt nicht und ist danach weg

    def test_naechster_nach_dem_tag_sonst_der_erste(self):
        r = self.lauf('console.log(JSON.stringify([nachtragNaechster(["2026-12-01", "2026-12-04"], "2026-12-02"), nachtragNaechster(["2026-12-01"], "2026-12-02")]));')
        self.assertEqual(r, ["2026-12-04", "2026-12-01"])

    def test_knopf_nennt_die_zahl_und_fehlt_ohne_rest(self):
        r = self.lauf('console.log(JSON.stringify([nachtragKnopf(["2026-12-01", "2026-12-04"]), nachtragKnopf([])]));')
        self.assertIn('id="e-weiter"', r[0])
        self.assertIn(">Speichern und weiter (noch 2)</button>", r[0])     # kurz, damit er im Fuß des Blatts in einer Zeile bleibt (Fund D5)
        self.assertIn('aria-label="Speichern und weiter (noch 2), zum nächsten fehlenden Tag"', r[0])   # Name enthält den sichtbaren Text
        self.assertEqual(r[1], "")


@MIT_NODE
class ZuTunMerktDieListe(unittest.TestCase):
    """U3: Jeder Link der Zu-tun-Karte, der einen fehlenden Tag öffnet (Hauptknopf „Nachtragen“ und die Tage), merkt die Liste; andere Einträge nicht."""

    def karte(self, eintraege):
        """HTML der Karte „Zu tun“ wie in test_ux_seiten_0512 (Teile aus start.js)."""
        from test_bereiche import rechnen
        start = webtext.lesen("seiten/start.js")
        konst = [z for z in start.splitlines() if z.startswith(("const ZUTUN_ZIEL", "const ZUTUN_RELEASE", "const ZUTUN_TAG", "const ZUTUN_DRINGEND"))]
        konst += [z for z in webtext.lesen("grundlage.js").splitlines() if z.startswith(("const kl =", "const ZUTUN_"))]
        teile = [webtext.block(start, k) for k in ("function zutunStufe(", "function zutunTage(", "function zutunKnopf(", "function zutunMehr(", "function zutunMitVersion(", "function zutunErlaubnis(", "function zutunKarte(")]
        return rechnen(f"zutunKarte({json.dumps({'eintraege': eintraege})})", "\n".join([*konst, *teile]))

    def test_hauptknopf_und_tage_merken(self):
        html = self.karte([{"id": "fehlende-tage", "stufe": "gelb", "text": "2 Arbeitstage ohne Eintrag", "knopf": "Nachtragen", "ziel": "#/tag/2026-12-01/bearbeiten",
                            "fehlend": ["2026-12-01", "2026-12-02"]}])
        self.assertEqual(html.count('data-klick="nachtragMerken"'), 3)
        self.assertRegex(html, r'<a class="btn" href="#/tag/2026-12-01/bearbeiten" data-klick="nachtragMerken">Nachtragen</a>')

    def test_anderer_eintrag_merkt_nichts(self):
        html = self.karte([{"id": "sicherung", "stufe": "gelb", "text": "Sichern", "knopf": "Sichern", "ziel": "#/sicherung"}])
        self.assertNotIn("nachtragMerken", html)


class NaechsterFehlenderTagVerdrahtet(unittest.TestCase):
    """U3: Zu-tun-Links merken die Liste, zeitBearbeitenOeffnen nimmt sie, senden meldet Erfolg (bei Fehler bleibt das Blatt, kein Sprung)."""

    def test_links_merken_die_liste(self):
        start = webtext.lesen("seiten/start.js")
        self.assertIn('data-klick="nachtragMerken"', start)
        self.assertIn("nachtragMerken", webtext.lesen("anlauf.js"))

    def test_oeffnen_nimmt_die_kette(self):
        self.assertIn("await tagBearbeiten(d, false, nachtragNehmen(d));", webtext.lesen("bausteine/zeitnavi.js"))

    def test_sprung_nur_nach_erfolg(self):
        tb = webtext.lesen("bausteine/tagblatt.js")
        self.assertIn("if (await speichern()) nachtragWeiter(datum, rest);", webtext.block(tb, "function nachtragKnopfNachreichen("))
        self.assertIn("() => senden(formWerte())", webtext.block(tb, "async function tagBearbeiten("))
        self.assertIn("return true;", webtext.block(tb, "  const senden = async ("))


@MIT_NODE
class NachtragVomDienst(unittest.TestCase):
    """Fund 6 (16.12.2026): Das Tag-Blatt holt die fehlenden Tage selbst vom Dienst (GET /zutun/fehlend), auch ohne Weg über „Zu tun“;
    der offene Tag zählt nicht mit, unlesbare Werte kommen nie in die Adresse, ohne Antwort öffnet das Blatt ohne Knopf."""

    def lauf(self, api: str, schritte: str):
        """Lädt nachtragLaden aus bausteine/tagblatt.js mit der Attrappe api und führt schritte aus (Ausgabe per console.log als JSON)."""
        js = webtext.lesen("bausteine/tagblatt.js")
        teile = [z for z in js.splitlines() if z.startswith(("const NACHTRAG_PFAD", "const NACHTRAG_TAG", "const nachtragLaden"))]
        return node_json("\n".join([f"const pfade = []; const api = {api};", *teile, schritte]))

    def test_liste_ohne_den_offenen_tag(self):
        r = self.lauf('async (m, p) => { pfade.push(m + " " + p); return {tage: ["2026-12-01", "2026-12-02", "2026-12-04", "x/../y"]}; }',
                      'nachtragLaden("2026-12-02").then(t => console.log(JSON.stringify([t, pfade])));')
        self.assertEqual(r, [["2026-12-01", "2026-12-04"], ["GET /zutun/fehlend"]])

    def test_ohne_antwort_keine_tage(self):
        r = self.lauf('async () => { throw new Error("weg"); }', 'nachtragLaden("2026-12-02").then(t => console.log(JSON.stringify(t)));')
        self.assertEqual(r, [])

    def test_blatt_laedt_die_liste_selbst(self):
        tb = webtext.block(webtext.lesen("bausteine/tagblatt.js"), "async function tagBearbeiten(")
        self.assertIn("nachtragLaden(datum)", tb)

    def test_blatt_wartet_nicht_auf_die_liste(self):
        """Das Blatt steht sofort; „Speichern und weiter“ kommt nach, sobald die Liste da ist (hängt die Verbindung, öffnet es trotzdem)."""
        tb = webtext.block(webtext.lesen("bausteine/tagblatt.js"), "async function tagBearbeiten(")
        self.assertNotRegex(tb, r"await (restLaden|nachtragLaden)")
        self.assertIn("nachtragKnopfNachreichen(restLaden, ", tb)


@MIT_NODE
class TagBlaettern(unittest.TestCase):
    """Fund 6 (16.12.2026): ‹ › im Tag-Blatt öffnen Vor- und Folgetag über die Adresse wie ein Tipp im Raster; ungespeicherte Änderungen fragt
    vorher dieselbe Rückfrage wie Schließen ab, bei „Weiter bearbeiten“ bleibt alles."""

    def lauf(self, schritte: str):
        """Lädt blaetternHtml und tagBlaettern (bausteine/tagblatt.js) mit den Datumsregeln aus zeitnavi.js und Attrappen für Blatt und Adresse."""
        js, nav = webtext.lesen("bausteine/tagblatt.js"), webtext.lesen("bausteine/zeitnavi.js")
        teile = [z for z in js.splitlines() if z.startswith("const TAG_VOR")]
        teile += [z for z in webtext.lesen("darstellung.js").splitlines() if z.startswith("const de = ")]
        teile += [z for z in webtext.lesen("grundlage.js").splitlines() if z.startswith("const esc = ")]
        prog = "\n".join(["const log = []; let blattWache = null, antwort = true, seite = \"tag\"; const location = {hash: \"#/tag/2026-12-31\"};",
                          "const hashTeile = () => [seite]; const tagBearbeiten = async d => log.push(\"oeffnen \" + d); const formularFokus = () => log.push(\"fokus\");",
                          "const zeitVerwerfenFrage = async d => { log.push(\"frage \" + d); return antwort; }; const blattZuOhneFrage = () => log.push(\"zu\");",
                          *(z for z in nav.splitlines() if z.startswith("const ZEIT_JAHR")),
                          *(webtext.block(nav, k) for k in ("function isoZuDatum(", "function datumZuIso(", "function kwJahr(", "function zeitBlaetternDatum(")),
                          *teile, webtext.block(js, "function blaetternHtml("), webtext.block(js, "function blaetterKnopf("),
                          webtext.block(js, "async function tagBlaettern("), schritte])
        return node_json(prog)

    def test_knoepfe_nennen_das_ziel(self):
        r = self.lauf('console.log(JSON.stringify([blaetternHtml("2026-12-31"), blaetternHtml("2028-03-01")]));')
        self.assertIn('id="e-vor"', r[0])
        self.assertIn('aria-label="Vortag: 30.12.2026"', r[0])
        self.assertIn('aria-label="Folgetag: 01.01.2027"', r[0])                # Jahreswechsel
        self.assertIn('aria-label="Vortag: 29.02.2028"', r[1])                  # Schaltjahr
        self.assertIn('type="button"', r[0])

    def test_ohne_aenderung_sofort_weiter(self):
        r = self.lauf('tagBlaettern("2026-12-31", 1).then(() => console.log(JSON.stringify([log, location.hash])));')
        self.assertEqual(r, [["zu"], "#/tag/2027-01-01/bearbeiten"])

    def test_aenderung_fragt_und_bleibt_bei_nein(self):
        r = self.lauf('blattWache = () => {}; antwort = false; tagBlaettern("2026-12-31", -1).then(() => console.log(JSON.stringify([log, location.hash])));')
        self.assertEqual(r, [["frage 2026-12-31"], "#/tag/2026-12-31"])

    def test_aenderung_verworfen_dann_weiter(self):
        r = self.lauf('blattWache = () => {}; tagBlaettern("2026-12-31", -1).then(() => console.log(JSON.stringify([log, location.hash])));')
        self.assertEqual(r, [["frage 2026-12-31", "zu"], "#/tag/2026-12-30/bearbeiten"])

    def test_im_monat_bleibt_das_blatt_ueber_der_seite(self):
        """Aus Monat oder Woche (am Rechner ein Dialog) wechselt ‹ › nicht die Seite, sondern öffnet den Tag im selben Blatt."""
        r = self.lauf('seite = "monat"; tagBlaettern("2026-12-31", -1).then(() => console.log(JSON.stringify([log, location.hash])));')
        self.assertEqual(r, [["oeffnen 2026-12-30", "fokus"], "#/tag/2026-12-31"])

    def test_nur_im_blatt(self):
        tb = webtext.lesen("bausteine/tagblatt.js")
        self.assertIn('${ziel ? "" : blaetternHtml(datum)}', webtext.block(tb, "function tagFormularHtml("))
        self.assertIn("tagBlaettern(datum, -1)", tb)
        self.assertIn("tagBlaettern(datum, 1)", tb)


def _phase(von: str, bis: str, status: str, attest: str = "") -> dict:
    """Krankphase wie GET /api/krank/<Jahr> (bericht.krank_phasen) mit zwei gezählten Tagen."""
    return {"von": von, "bis": bis, "von_text": f"{von[8:]}.{von[5:7]}.{von[:4]}", "bis_text": f"{bis[8:]}.{bis[5:7]}.{bis[:4]}", "tage": 2, "im_dienst": 0,
            "status": status, "attest": attest, "notiz": "", "tage_liste": [{"wt": "Mo", "datum": von[8:] + "." + von[5:7] + ".", "zaehlt": True, "dienst": False}]}


def _tag(datum: str, art: str = "krank") -> dict:
    """Tag wie GET /api/monat (nur die Felder, die attestSpeichern sendet)."""
    return {"datum": datum, "ho": "", "dst": "", "art": art, "notiz": "", "konto": 0, "freigabe": False, "attest": ""}


# Attrappen für das Speichern im Attest-Blatt (Meldungen, Neuzeichnen, Schließen)
ATTEST_ATTRAPPE = """const FEHLER = [], TOASTS = []; const formFehler = (box, t) => FEHLER.push(t), toast = t => TOASTS.push(t), toastFehler = t => FEHLER.push(t);
const blattZuOhneFrage = () => {}, zeigen = async () => {}, $ = s => ({id: s});
""" + next((z for z in webtext.lesen("bausteine/tagblatt.js").splitlines() if z.startswith("const KRANK_ARTEN")), "")   # wie im Bündel aus dem Baustein


@MIT_NODE
class AttestFuerDiePhase(unittest.TestCase):
    """U6: Phase mit „Attest fehlt“ oder „ohne Attest“ hat den Knopf „Attest-Datum eintragen“ (nicht im Link der Phase); die Warnkarte führt zur ersten
    betroffenen Phase; gespeichert wird über PUT /tag am ersten Kranktag der Phase und nach jedem „Krank im Dienst“ (der Dienst setzt das Attest für
    sein Teilstück, attest_fuer_phase, und trennt dort; die Seite nicht, bericht._krank_phase)."""

    def seite(self, *phasen, fehlt=0):
        """Zeichnet die Seite Krank mit den Phasen; Rückgabe HTML."""
        from test_ui_abwesenheit import krank_antwort, node
        return node("seiten/krank.js", "seiteKrank()", {"GET /krank/2026": krank_antwort(kranktage=6, attest_fehlt=fehlt, phasen=list(phasen))})

    def test_knopf_nur_bei_fehlt_und_ohne(self):
        html = self.seite(_phase("2026-03-02", "2026-03-06", "fehlt"), _phase("2026-05-04", "2026-05-05", "ohne"), _phase("2026-07-06", "2026-07-07", "attest", "2026-07-08"), fehlt=2)
        self.assertEqual(html.count('data-klick="attestBlatt"'), 2)
        self.assertIn('data-arg="[&quot;2026-03-02&quot;,&quot;2026-03-06&quot;]"', html)
        self.assertIn('data-arg="[&quot;2026-05-04&quot;,&quot;2026-05-05&quot;]"', html)
        self.assertEqual(html.count('&quot;2026-07-06&quot;'), 0)
        self.assertNotIn("phase-attest", html)                                # Nacharbeit Runde 3: Klasse ohne Nutzer
        for a in html.split("<a ")[1:]:                                        # kein Knopf im Link einer Phase
            self.assertNotIn("<button", a.split("</a>")[0])

    def test_warnkarte_fuehrt_zur_ersten_betroffenen_phase(self):
        html = self.seite(_phase("2026-05-04", "2026-05-05", "ohne"), _phase("2026-08-03", "2026-08-07", "fehlt"), _phase("2026-09-07", "2026-09-11", "fehlt"), fehlt=4)
        warn = html.split('class="card warnungen"')[1].split("</section>")[0]          # Warnkarte mit Titel „Attest fehlt“ (N11)
        self.assertIn('data-klick="krankPhaseZeigen" data-arg="[&quot;2026-08-03&quot;]"', warn)

    def speichern(self, von: str, bis: str, monate: dict, attest: str = "2026-03-09") -> list:
        """attestSpeichern(von, bis, attest) mit den Tagen je Monat (Schlüssel „JJJJ/M“); Rückgabe [ok, gesendete PUT, Fehler]."""
        from test_ui_abwesenheit import node
        api = {f"GET /monat/{m}": {"tage": tage} for m, tage in monate.items()} | {"PUT /tag": {"ok": True}}
        return node("seiten/krank.js", f"attestSpeichern('{von}', '{bis}', '{attest}').then(ok => [ok, GESENDET.filter(g => g[0] === 'PUT'), FEHLER])",
                    api, vorher=ATTEST_ATTRAPPE)

    def test_speichern_am_ersten_tag_mit_vollem_stand(self):
        tag = {"datum": "2025-12-30", "ho": "", "dst": "", "art": "krank", "notiz": "Grippe", "konto": 0, "freigabe": False, "attest": ""}
        r = self.speichern("2025-12-30", "2025-12-31", {"2025/12": [tag, {**tag, "datum": "2025-12-31", "notiz": ""}]}, "2026-01-05")
        ok, gesendet, fehler = r
        self.assertTrue(ok)
        self.assertEqual(gesendet, [["PUT", "/tag", {"datum": "2025-12-30", "ho": "", "dst": "", "art": "krank_attest", "notiz": "Grippe", "konto": 0,
                                                       "freigabe": False, "attest": "2026-01-05"}]])
        self.assertEqual(fehler, [])

    def test_phase_beginnt_mit_krank_im_dienst(self):
        """Nacharbeit Runde 3: Mo „Krank im Dienst“, Di–Fr krank; die Seite nennt Mo als Beginn, gespeichert wird am Di (vorher: Sackgasse mit Meldung)."""
        r = self.speichern("2026-03-02", "2026-03-06", {"2026/3": [_tag("2026-03-02", "krank_dienst"), *(_tag(f"2026-03-0{i}") for i in range(3, 7))]})
        self.assertEqual([r[0], [g[2]["datum"] for g in r[1]], r[2]], [True, ["2026-03-03"], []])

    def test_krank_im_dienst_in_der_phase(self):
        """Nacharbeit Runde 3: Mo krank, Di „Krank im Dienst“, Mi–Fr krank; der Dienst trennt am Di, also auch am Mi speichern (sonst Mi–Fr ohne Attest)."""
        r = self.speichern("2026-03-02", "2026-03-06", {"2026/3": [_tag("2026-03-02"), _tag("2026-03-03", "krank_dienst"), *(_tag(f"2026-03-0{i}") for i in range(4, 7))]})
        self.assertEqual([r[0], [g[2]["datum"] for g in r[1]]], [True, ["2026-03-02", "2026-03-04"]])
        self.assertTrue(all(g[2]["art"] == "krank_attest" and g[2]["attest"] == "2026-03-09" for g in r[1]))

    def test_phase_ueber_den_monat(self):
        """Phase über das Monatsende (Mo 30.03. bis Do 02.04.): beide Monate geladen, Tage außerhalb von–bis zählen nicht."""
        r = self.speichern("2026-03-30", "2026-04-02", {"2026/3": [_tag("2026-03-27", "krank_dienst"), _tag("2026-03-30"), _tag("2026-03-31")],
                                                        "2026/4": [_tag("2026-04-01", "krank_dienst"), _tag("2026-04-02"), _tag("2026-04-03")]})
        self.assertEqual([r[0], [g[2]["datum"] for g in r[1]]], [True, ["2026-03-30", "2026-04-02"]])

    def test_ohne_datum_nichts_gesendet(self):
        from test_ui_abwesenheit import node
        r = node("seiten/krank.js", "attestSpeichern('2026-03-02', '2026-03-06', '').then(ok => [ok, GESENDET, FEHLER])", {}, vorher=ATTEST_ATTRAPPE)
        self.assertEqual(r[:2], [False, []])
        self.assertEqual(len(r[2]), 1)

    def test_kein_kranktag_kein_put(self):
        """Ist der erste Tag (etwa am Jahresrand) kein Kranktag oder fehlt er, wird nichts gesendet: sonst würde aus ihm „Krank mit Attest“."""
        from test_ui_abwesenheit import node
        for tage in ([{"datum": "2026-03-02", "ho": "08:00", "dst": "", "art": "", "notiz": "", "konto": 0, "freigabe": False}], []):
            with self.subTest(tage=tage):
                r = node("seiten/krank.js", "attestSpeichern('2026-03-02', '2026-03-02', '2026-03-09').then(ok => [ok, GESENDET.filter(g => g[0] === 'PUT'), FEHLER])",
                         {"GET /monat/2026/3": {"tage": tage}}, vorher=ATTEST_ATTRAPPE)
                self.assertEqual(r[:2], [False, []])
                self.assertEqual(len(r[2]), 1)
                self.assertNotIn("TypeError", r[2][0])

    def test_fehler_des_dienstes_bleibt_im_blatt(self):
        from test_ui_abwesenheit import node
        tag = {"datum": "2026-03-02", "ho": "", "dst": "", "art": "krank", "notiz": "", "konto": 0, "freigabe": False, "attest": ""}
        r = node("seiten/krank.js", "attestSpeichern('2026-03-02', '2026-03-02', '2026-03-09').then(ok => [ok, FEHLER])", {"GET /monat/2026/3": {"tage": [tag]}}, vorher=ATTEST_ATTRAPPE)
        self.assertEqual(r[0], False)
        self.assertEqual(len(r[1]), 1)

    def test_aktionen_angemeldet(self):
        anlauf = webtext.lesen("anlauf.js")
        for name in ("attestBlatt", "krankPhaseZeigen"):
            self.assertIn(name + ",", anlauf)


class AttestGegenDenDienst(unittest.TestCase):
    """U6 gegen den echten Dienst (Wegwerf-Datenbank): derselbe Körper wie attestSpeichern, gebaut aus GET /api/monat, setzt das Attest für die
    ganze Phase (routen_zeiten.attest_fuer_phase); der Status der Phase wird „attest“."""

    def setUp(self):
        """Dienst mit leerer Datenbank im Temp-Ordner."""
        from tests import vorlage
        vorlage.server_starten(self)

    def js(self, methode: str, pfad: str, daten=None) -> tuple:
        """Anfrage mit JSON-Kopf; Rückgabe (Status, Antwort)."""
        return json_anfrage(self.port, methode, pfad, daten, timeout=10)

    def test_attest_fuer_die_ganze_phase(self):
        for tag in ("2026-03-02", "2026-03-03", "2026-03-04", "2026-03-05", "2026-03-06"):
            self.assertEqual(self.js("PUT", "/api/tag", {"datum": tag, "ho": "", "dst": "", "art": "krank", "notiz": "Grippe" if tag.endswith("02") else ""})[0], 200)
        s, k = self.js("GET", "/api/krank/2026")
        self.assertEqual(len(k["phasen"]), 1)
        self.assertIn(k["phasen"][0]["status"], ("ohne", "fehlt"))                    # beide bekommen den Knopf „Attest-Datum eintragen“
        z = next(t for t in self.js("GET", "/api/monat/2026/3")[1]["tage"] if t["datum"] == "2026-03-02")
        koerper = {"datum": "2026-03-02", "ho": z["ho"], "dst": z["dst"], "art": "krank_attest", "notiz": z["notiz"], "konto": z["konto"], "freigabe": z["freigabe"],
                   "attest": "2026-03-09"}
        self.assertEqual(self.js("PUT", "/api/tag", koerper)[0], 200)
        k = self.js("GET", "/api/krank/2026")[1]
        self.assertEqual([(p["status"], p["attest"]) for p in k["phasen"]], [("attest", "09.03.2026")])
        tage = {t["datum"]: t for t in self.js("GET", "/api/monat/2026/3")[1]["tage"]}
        self.assertEqual(tage["2026-03-02"]["notiz"], "Grippe")                       # der volle Stand bleibt
        self.assertEqual({tage[d]["art"] for d in ("2026-03-02", "2026-03-06")}, {"krank_attest"})

    def mit_krank_im_dienst(self, dienst: str, ziele: tuple) -> dict:
        """Mo–Fr 02.–06.03.2026 krank, am Tag dienst „Krank im Dienst“ (4 Std. Büro); Attest per PUT /tag an den Tagen ziele (wie attestTage).
        Rückgabe: Tage des Monats nach Datum, dazu „krank“ = GET /api/krank/2026."""
        for i in range(2, 7):
            tag = f"2026-03-0{i}"
            koerper = {"datum": tag, "ho": "", "dst": "04:00", "art": "krank_dienst"} if tag == dienst else {"datum": tag, "ho": "", "dst": "", "art": "krank"}
            self.assertEqual(self.js("PUT", "/api/tag", koerper)[0], 200)
        for ziel in ziele:
            self.assertEqual(self.js("PUT", "/api/tag", {"datum": ziel, "ho": "", "dst": "", "art": "krank_attest", "notiz": "", "konto": 0, "freigabe": False,
                                                          "attest": "2026-03-09"})[0], 200)
        return {t["datum"]: t for t in self.js("GET", "/api/monat/2026/3")[1]["tage"]} | {"krank": self.js("GET", "/api/krank/2026")[1]}

    def test_krank_im_dienst_trennt_beim_dienst(self):
        """Nacharbeit Runde 3: Der Dienst setzt das Attest nur bis „Krank im Dienst“; mit den Tagen aus attestTage haben alle Kranktage das Attest,
        der Tag „Krank im Dienst“ bleibt, wie er war, und kein Kranktag bleibt ohne Attest."""
        for dienst, ziele in (("2026-03-02", ("2026-03-03",)), ("2026-03-03", ("2026-03-02", "2026-03-04"))):
            with self.subTest(dienst=dienst):
                self.setUp()
                t = self.mit_krank_im_dienst(dienst, ziele)
                for i in range(2, 7):
                    d = f"2026-03-0{i}"
                    self.assertEqual((t[d]["art"], t[d]["attest"]), ("krank_dienst", "") if d == dienst else ("krank_attest", "2026-03-09"))
                self.assertEqual(t[dienst]["dst"], "04:00")
                self.assertEqual((t["krank"]["ohne_attest"], t["krank"]["attest_fehlt"]), (0, 0))
                self.assertEqual([p["status"] for p in t["krank"]["phasen"]], ["attest"])


@MIT_NODE
class NachtragVergessen(unittest.TestCase):
    """Nacharbeit Runde 1: Der Merker der fehlenden Tage gilt nur bis zur nächsten Seite; jede andere Adresse als das Öffnen eines Tages vergisst ihn,
    sonst nennt der Knopf später (Abbruch, anderer Weg) eine überholte Zahl."""

    def test_andere_adresse_vergisst(self):
        js = webtext.lesen("bausteine/tagblatt.js")
        teile = [z for z in js.splitlines() if z.startswith(("let nachtragTage", "const NACHTRAG_ADRESSE", "const nachtragVergessen"))]
        r = node_json("\n".join([*teile, 'const L = ["2026-12-01"], a = [];',
                                  'nachtragTage = L; nachtragVergessen("#/tag/2026-12-01/bearbeiten"); a.push(nachtragTage);',
                                  'nachtragVergessen("#/start"); a.push(nachtragTage);',
                                  'nachtragTage = L; nachtragVergessen("#/tag/2026-12-01"); a.push(nachtragTage);',
                                  "console.log(JSON.stringify(a));"]))
        self.assertEqual(r, [["2026-12-01"], None, None])

    def test_zeigen_ruft_es(self):
        self.assertIn("nachtragVergessen(location.hash);", webtext.block(webtext.lesen("grundlage.js"), "async function zeigen("))


class KrankArtenEinmal(unittest.TestCase):
    """Nacharbeit Runde 1: Die Kranktage-Arten stehen einmal als KRANK_ARTEN (tagblatt.js), nicht als zweite Liste."""

    def test_eine_liste(self):
        js = webtext.lesen(webtext.GESAMT_SKRIPT)
        self.assertEqual(js.count('["krank", "krank_attest"]'), 1)
        self.assertIn('const KRANK_ARTEN = ["krank", "krank_attest"];', webtext.lesen("bausteine/tagblatt.js"))
        self.assertNotIn("SCHNELL_KRANK", js)


@MIT_NODE
class PauseNachRegelBleibt(unittest.TestCase):
    """Nacharbeit Runde 2: Enter (oder Tab) durch die nach der Regel vorbelegte Pause macht sie nicht zur „Pause von Hand“; nur ein anderer Wert tut es,
    und einmal von Hand bleibt sie es, bis das Feld leer ist."""

    def von_hand(self, faelle: list) -> list:
        """Ruft pauseVonHand aus bausteine/tagblatt.js für jedes Feld {value, dataset} auf (dauerNorm aus bausteine/dauer.js)."""
        darst = webtext.lesen("darstellung.js").splitlines()
        helfer = [z for z in darst if z.startswith(("const pad =", "const hhmm ="))]
        regel = next(z for z in webtext.lesen("bausteine/tagblatt.js").splitlines() if z.startswith("const pauseVonHand ="))
        return node_json("\n".join(["let KONFIG = {};", *helfer, webtext.lesen("bausteine/dauer.js"), regel,
                                    f"console.log(JSON.stringify({json.dumps(faelle)}.map(pauseVonHand)));"]))

    def test_regelwert_bleibt_nach_regel(self):
        faelle = [{"value": "00:30", "dataset": {"regel": "00:30"}}, {"value": "30", "dataset": {"regel": "00:30"}},
                  {"value": "", "dataset": {"regel": "00:30", "eigen": "1"}}]
        self.assertEqual(self.von_hand(faelle), [False, False, False])

    def test_anderer_wert_ist_von_hand(self):
        faelle = [{"value": "00:45", "dataset": {"regel": "00:30"}}, {"value": "00:00", "dataset": {"regel": "00:30"}},
                  {"value": "00:30", "dataset": {}}, {"value": "00:30", "dataset": {"regel": "00:30", "eigen": "1"}}]
        self.assertEqual(self.von_hand(faelle), [True, True, True, True])

    def test_verdrahtet(self):
        js = webtext.lesen("bausteine/tagblatt.js")
        self.assertIn('$("#e-pause").onblur = e => { e.target.dataset.eigen = pauseVonHand(e.target) ? 1 : ""; kg(); };', js)
        self.assertEqual(js.count('$("#e-pause").value = $("#e-pause").dataset.regel = hhmm('), 2)


class HilfeNacharbeit(unittest.TestCase):
    """Nacharbeit Runde 1: Hilfe zeit_kurz und attest_nachtragen beschreiben, was die App tut (hh:mm wie geschrieben, Enter nur im Tagesblatt weiter)."""

    def eintrag(self, name):
        """Text eines Hilfe-Eintrags aus seiten/hilfe.js."""
        js = webtext.lesen("seiten/hilfe.js")
        return js[js.index(f"  {name}: {{titel:"):].split("\n", 1)[0]

    def test_zeit_kurz(self):
        t = self.eintrag("zeit_kurz")
        for teil in ("In Feldern für eine Pause wird „30“ zu 00:30, „1,5“ oder „130“ zu 01:30.", "Drei Ziffern sind Stunden und Minuten: „120“ ist 01:20, nicht 120 Minuten.",
                     "Bei Stunden und Dienstbefreiung wird „8“ zu 08:00 und „7,5“ zu 07:30",
                     "Im Blatt eines Tages springt <b>Enter</b> zum nächsten Feld und speichert im letzten.",
                     "In den anderen Blättern speichert Enter gleich. <b>Strg+Enter</b> speichert immer."):
            with self.subTest(teil=teil):
                self.assertIn(teil, t)
        self.assertNotIn("nur ein Feld", t)

    def test_attest_nachtragen(self):
        t = self.eintrag("attest_nachtragen")
        self.assertTrue(t.split("text: `")[1].startswith("<p>Fehlt einer Krankheitsphase das Attest („Attest fehlt“ oder „ohne Attest“), steht unten in ihrer Kachel der Knopf "
                                                          "<b>Attest-Datum eintragen</b>."))    # Nacharbeit Runde 3: „Krank mit Attest“ ohne Datum hat keinen Knopf
        self.assertIn("<li>Im kleinen Blatt wählst du das Datum.</li><li>Es gilt für alle Tage der Phase. Sie zählen dann als „Krank mit Attest“.</li>", t)
        self.assertIn("Der Knopf „Zur Phase …“ in der Kachel „Attest fehlt“ führt zur ersten Phase, der das Datum fehlt.", t)
        self.assertNotIn("ohne Datum zählt diese Art weiter", t)       # Nacharbeit Runde 2: unklar, das Blatt speichert ohne Datum nicht
        self.assertNotIn("Die Warnkarte öffnet", t)
        self.assertIn("<li>Das gilt auch über ein Monatsende hinweg.</li><li>Tage mit „Krank im Dienst“ in der Phase bleiben, wie sie sind.</li>", t)   # Runde 4



class StundenJeTagMeldung(unittest.TestCase):
    """Nacharbeit Runde 3: Lehnt der Dienst die Stunden je Tag ab (etwa „6h“, das stehen bleibt), markiert die Meldung das erste unlesbare Feld und nennt die Kurzform."""

    def test_abschnitt_findet_das_feld(self):
        js = webtext.lesen("seiten/einstellungen_arbeitszeit.js")
        fang = webtext.block(js, "async function abschnittSpeichern(").split("catch")[-1]
        self.assertIn("const tag = stundenFeldFalsch(e.message);", fang)
        self.assertIn('formFehler($("#a-fehler"), tag ? mitKurzform(tag, e.message) : e.message, {feld: tag, felder: [["Wochenstunden", "#a-std"]]});', fang)
        self.assertIn('text.startsWith(STUNDEN_JE_TAG_ANFANG) ? zeitFeldFalsch(document, "#a-je-tag input") : null;', js)
        self.assertIn('const STUNDEN_JE_TAG_ANFANG = "Stunden je Tag:";', js)

if __name__ == "__main__":
    unittest.main()


@MIT_NODE
class LeereBlockliste(unittest.TestCase):
    """Fund Lesefunde 27.12.: Bleibt nach „Löschen“ nur eine leere Blockzeile, folgen die gesperrten Stunden der Liste (leer), nicht dem alten Wert."""

    def test_leere_zeile_leert_die_stunden(self):
        js = webtext.lesen("bausteine/tagblatt.js")
        prog = "\n".join([
            'const el = {}; const $ = id => el[id] || (el[id] = {value: "", textContent: ""}); el["#e-ho"] = {value: "08:00"}; el["#e-dst"] = {value: "01:00"};',
            'const w = {querySelectorAll: () => [{}]}; const blockLesen = () => ({kommen: "", gehen: "", dauer: ""});',
            'const bloeckeRechnen = () => { throw new Error("nicht gerufen"); }; const blockZeileHtml = () => "";',
            webtext.block(js, "function blocklisteBinden("),
            'const bl = blocklisteBinden($, w, "2026-03-11", () => {}, () => {}); bl.hinweis();',
            'console.log(JSON.stringify([el["#e-ho"].value, el["#e-dst"].value]));'])
        self.assertEqual(node_json(prog), ["", ""])
