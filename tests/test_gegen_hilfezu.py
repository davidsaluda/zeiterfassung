# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests (nur aus dem Auftrag, ohne den Bau zu kennen): Seite „Hilfe“ mit einklappbaren Gruppen (Wunsch des Entwicklers 23.11.2026).

Verlangt: Jede Gruppe aus HILFE_GRUPPEN ist selbst ein details (Titel und Anzahl der Abschnitte im summary, z. B. „Abwesenheit · 12“), ab Werk
sind alle Gruppen und Abschnitte zu. Ein Sprungziel #/hilfe/<schlüssel> öffnet Gruppe und Abschnitt, rollt hin und setzt den Fokus auf den Titel.
Die Suche öffnet Gruppen mit Treffer, blendet die übrigen aus; leeres Suchwort stellt den Ausgangszustand wieder her (alle Gruppen zu und sichtbar).
Überschrift der Gruppe bleibt für Screenreader eine Überschrift, summary mindestens 44 px, „Über diese App“ und Lizenzen unverändert.

Technik: Die Seite wird wie in test_hilfe.py in Node gezeichnet; das HTML liest ein kleines Nachbild des DOM (nur das Nötigste: Baum, Attribute,
einfache CSS-Wähler), damit hilfeNachher und hilfeFiltern echt laufen. Diese Tests dürfen vor dem Bau rot sein."""
import json
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_hilfe as th  # noqa: E402  (als Modul, damit seine Testklassen hier nicht doppelt laufen)
import webtext  # noqa: E402

# ---- Namen des Baus (an den Bau anpassen)
GRUPPE = "details.hilfe-gruppe"                     # eine Gruppe der Hilfe
ABSCHNITT = "details.faq"                           # ein Abschnitt in einer Gruppe
SUCHFELD = "#hilfe-suche"
LISTE = "#hilfe-liste"
TRENNER = "·"                                       # zwischen Gruppentitel und Anzahl im summary
# summary-Text im Bau: „Titel· 10 Fragen“ (Trenner und „ Fragen“ in eigenen span, Leerzeichen daher frei); seit 01.12.2026 bei einem Abschnitt „1 Frage“
KOPF = re.compile(rf"^(.*?)\s*{re.escape(TRENNER)}\s*(\d+)\s*Fragen?$")

HINWEIS_WOERTER = ("Bereich", "aufklappen")         # Satz oben: „Wähle einen Bereich zum Aufklappen“
ZUSTAND_ALLE_ZU = "hilfe/alle-zu"
QUELLE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HILFE_MJS = os.path.join(QUELLE, "werkzeuge", "pruefen", "zustaende", "hilfe.mjs")
PRUEF_DESIGN_TEST = os.path.join(QUELLE, "tests", "test_pruef_design.py")
SUCHWORT = "urlaub"
ZIEL = "pause"                                      # Abschnitt der Gruppe „Zeiten buchen“

# Kleines Nachbild des DOM: HTML-Baum, Attribute, open/hidden/value, textContent, querySelector(All) mit Tag, #id, .klasse, [attr], [attr="w"],
# :not(…), Nachfahre und „>“; focus() setzt document.activeElement, scrollIntoView() merkt sich das Element in GEROLLT.
NACHBILD = r"""
globalThis.$ ??= s => document.querySelector(s);   // wie grundlage.js
const LEER_EL = new Set(["input", "br", "img", "hr", "meta", "link", "source", "wbr"]);
const ENT = {amp: "&", lt: "<", gt: ">", quot: '"', apos: "'", nbsp: " ", "#39": "'"};
const entKlar = t => t.replace(/&(#?\w+);/g, (m, n) => ENT[n] ?? (n[0] === "#" ? String.fromCodePoint(n[1] === "x" ? parseInt(n.slice(2), 16) : +n.slice(1)) : m));
const GEROLLT = [];
class El {
  constructor(tag, attrs) { this.tagName = tag.toUpperCase(); this.attrs = attrs; this.kinder = []; this.parentNode = null; this._wert = attrs.value ?? ""; this.style = {}; this.lauscher = {}; }
  get children() { return this.kinder.filter(k => k instanceof El); }
  get parentElement() { return this.parentNode instanceof El ? this.parentNode : null; }
  get firstElementChild() { return this.children[0] || null; }
  getAttribute(n) { return n in this.attrs ? this.attrs[n] : null; }
  setAttribute(n, w) { this.attrs[n] = String(w); }
  removeAttribute(n) { delete this.attrs[n]; }
  hasAttribute(n) { return n in this.attrs; }
  toggleAttribute(n, an) { an = an === undefined ? !this.hasAttribute(n) : an; if (an) this.attrs[n] = ""; else delete this.attrs[n]; return an; }
  get id() { return this.attrs.id || ""; }
  get className() { return this.attrs.class || ""; }
  get classList() { const k = () => this.className.split(/\s+/).filter(Boolean); return {contains: c => k().includes(c),
    add: c => { if (!k().includes(c)) this.attrs.class = [...k(), c].join(" "); }, remove: c => { this.attrs.class = k().filter(x => x !== c).join(" "); },
    toggle: (c, an) => { an = an === undefined ? !k().includes(c) : an; an ? this.classList.add(c) : this.classList.remove(c); return an; }}; }
  get dataset() { const d = {}; for (const [n, w] of Object.entries(this.attrs)) if (n.startsWith("data-")) d[n.slice(5).replace(/-(\w)/g, (m, c) => c.toUpperCase())] = w; return d; }
  get open() { return this.hasAttribute("open"); } set open(w) { this.toggleAttribute("open", !!w); }
  get hidden() { return this.hasAttribute("hidden"); } set hidden(w) { this.toggleAttribute("hidden", !!w); }
  get value() { return this._wert; } set value(w) { this._wert = String(w); }
  get textContent() { return this.kinder.map(k => k instanceof El ? k.textContent : k.text).join(""); }
  set textContent(w) { this.kinder = [{text: String(w)}]; }
  get innerText() { return this.textContent; }
  get innerHTML() { return ""; } set innerHTML(w) { const r = baum(String(w)); this.kinder = r.kinder; this.kinder.forEach(k => { k.parentNode = this; }); }
  focus() { document.activeElement = this; }
  blur() { if (document.activeElement === this) document.activeElement = null; }
  scrollIntoView() { GEROLLT.push(this); }
  getBoundingClientRect() { return {top: 0, left: 0, right: 0, bottom: 0, width: 0, height: 0}; }
  addEventListener(t, f) { (this.lauscher[t] ||= []).push(f); }
  removeEventListener(t, f) { this.lauscher[t] = (this.lauscher[t] || []).filter(x => x !== f); }
  dispatchEvent(e) { e.target ||= this; for (const f of this.lauscher[e.type] || []) f(e); if (typeof this["on" + e.type] === "function") this["on" + e.type](e); return true; }
  click() { this.dispatchEvent({type: "click", target: this, preventDefault() {}, stopPropagation() {}}); }
  alle() { const aus = []; const geh = e => e.children.forEach(k => { aus.push(k); geh(k); }); geh(this); return aus; }
  querySelectorAll(s) { const w = waehler(s); return this.alle().filter(e => w.some(k => passt(e, k))); }
  querySelector(s) { return this.querySelectorAll(s)[0] || null; }
  matches(s) { return waehler(s).some(k => passt(this, k)); }
  closest(s) { for (let e = this; e; e = e.parentElement) if (e.matches(s)) return e; return null; }
}
function baum(html) {
  const wurzel = new El("#wurzel", {}); let jetzt = wurzel;
  for (const m of html.matchAll(/<!--[\s\S]*?-->|<\/([a-zA-Z][\w-]*)\s*>|<([a-zA-Z][\w-]*)((?:[^>"']|"[^"]*"|'[^']*')*)>|([^<]+)/g)) {
    if (m[1]) { let e = jetzt; while (e !== wurzel && e.tagName !== m[1].toUpperCase()) e = e.parentNode; if (e !== wurzel) jetzt = e.parentNode; }
    else if (m[2]) {
      const attrs = {}; for (const a of m[3].matchAll(/([^\s=\/]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+)))?/g)) attrs[a[1].toLowerCase()] = entKlar(a[2] ?? a[3] ?? a[4] ?? "");
      const e = new El(m[2], attrs); e.parentNode = jetzt; jetzt.kinder.push(e);
      if (!LEER_EL.has(m[2].toLowerCase()) && !/\/\s*$/.test(m[3])) jetzt = e;
    } else if (m[4]) jetzt.kinder.push({text: entKlar(m[4])});
  }
  return wurzel;
}
// Wähler: Liste (Komma) von Ketten [{teil, verbindung}], von rechts nach links geprüft.
function teilen(s, zeichen) { const aus = []; let tiefe = 0, q = "", akt = "";
  for (const c of s) { if (q) { if (c === q) q = ""; } else if (c === '"' || c === "'") q = c; else if (c === "(" || c === "[") tiefe++; else if (c === ")" || c === "]") tiefe--;
    else if (!tiefe && zeichen.test(c)) { aus.push(akt); akt = ""; continue; } akt += c; }
  aus.push(akt); return aus; }
function waehler(s) { return teilen(s, /,/).map(k => kette(k.trim())); }
function kette(s) { const teile = []; let verb = " ", akt = "";
  const fertig = () => { if (akt.trim()) { teile.push({teil: einzel(akt.trim()), verb}); verb = " "; } akt = ""; };
  for (const stueck of teilen(s.replace(/\s*>\s*/g, " > "), /\s/)) { if (!stueck) continue; if (stueck === ">") { fertig(); verb = ">"; } else { akt = stueck; fertig(); } }
  return teile; }
function einzel(s) { const bed = [];
  for (const m of s.matchAll(/^([a-zA-Z][\w-]*|\*)|#([\w-]+)|\.([\w-]+)|\[([\w-]+)(?:([~^$*|]?=)\s*(?:"([^"]*)"|'([^']*)'|([^\]]+)))?\]|:not\(((?:[^()]|\([^()]*\))*)\)|:([\w-]+)(?:\([^)]*\))?/g)) {
    if (m[1]) { if (m[1] !== "*") bed.push(e => e.tagName === m[1].toUpperCase()); }
    else if (m[2]) bed.push(e => e.id === m[2]);
    else if (m[3]) bed.push(e => e.classList.contains(m[3]));
    else if (m[4]) { const w = m[6] ?? m[7] ?? m[8]; bed.push(e => e.hasAttribute(m[4]) && (w === undefined || (m[5] === "=" ? e.getAttribute(m[4]) === w : e.getAttribute(m[4]).includes(w)))); }
    else if (m[9] !== undefined) { const inner = waehler(m[9]); bed.push(e => !inner.some(k => passt(e, k))); }
    else if (m[10]) { const p = m[10];
      if (p === "first-of-type") bed.push(e => e.parentElement?.children.find(k => k.tagName === e.tagName) === e);
      else if (p === "scope") bed.push(() => true);
      else throw new Error("Nachbild kennt :" + p + " nicht"); }
  }
  return e => bed.every(b => b(e)); }
function passt(e, k, i = k.length - 1) {
  if (!k[i].teil(e)) return false;
  if (i === 0) return true;
  if (k[i].verb === ">") return !!e.parentElement && passt(e.parentElement, k, i - 1);
  for (let p = e.parentElement; p; p = p.parentElement) if (passt(p, k, i - 1)) return true;
  return false;
}
async function hilfeAufbauen() {
  const wurzel = baum(await seiteHilfe());
  document.querySelector = s => wurzel.querySelector(s); document.querySelectorAll = s => wurzel.querySelectorAll(s);
  document.getElementById = id => wurzel.querySelector("#" + id); document.activeElement = null;
  document.addEventListener = () => {}; document.removeEventListener = () => {};
  if (typeof window.nachher === "function") { const n = window.nachher; window.nachher = null; await n(); }
  return wurzel;
}
// Zustand der Liste: je Gruppe Titel (summary), offen, versteckt, Abschnitte (Schlüssel, offen, versteckt).
const G = __GRUPPE__, A = __ABSCHNITT__;
function lage(wurzel) {
  return wurzel.querySelectorAll(G).map(g => {
    const kopf = g.children.find(k => k.tagName === "SUMMARY");
    return {titel: (kopf ? kopf.textContent : "").replace(/\s+/g, " ").trim(), offen: g.open, weg: g.hidden,
      kopf_ueberschrift: !!kopf && (kopf.querySelector("h1,h2,h3,h4,h5,h6") !== null || kopf.getAttribute("role") === "heading" || !!kopf.querySelector('[role="heading"]')),
      abschnitte: g.querySelectorAll(A).map(d => ({s: d.getAttribute("data-abschnitt"), offen: d.open, weg: d.hidden}))};
  });
}
const tippen = wort => { const f = document.querySelector(__SUCHFELD__); f.value = wort; if (typeof f.oninput === "function") f.oninput({target: f, type: "input"});
  else if (f.lauscher.input?.length) f.dispatchEvent({type: "input", target: f}); else hilfeFiltern(); };
""".replace("__GRUPPE__", json.dumps(GRUPPE)).replace("__ABSCHNITT__", json.dumps(ABSCHNITT)).replace("__SUCHFELD__", json.dumps(SUCHFELD))


def lauf(schritt: str, **mehr):
    """Zeichnet die Hilfe ins Nachbild, führt nachher aus, dann schritt (JS, hat wurzel, lage, tippen, GEROLLT) und gibt dessen Ergebnis (aus) zurück."""
    return th.in_node(NACHBILD + "(async () => { const wurzel = await hilfeAufbauen(); let aus;\n" + schritt
                      + "\nconsole.log(JSON.stringify(aus)); })().catch(e => { console.error(e.stack || e); process.exit(1); });", **mehr)



def kopf(titel):
    """Zerlegt den summary-Text einer Gruppe in (Titel, Anzahl); Fehler, wenn das Format nicht passt."""
    treffer = KOPF.match(titel.strip())
    if not treffer:
        raise AssertionError(f"summary ohne Titel {TRENNER} Anzahl: {titel!r}")
    return treffer.group(1), int(treffer.group(2))


def gruppe_mit(lage_: list, schluessel: str) -> dict:
    """Die Gruppe, die den Abschnitt schluessel enthält (Gruppen werden über ihren Inhalt erkannt, nicht über einen Namen des Baus)."""
    return next(g for g in lage_ if any(a["s"] == schluessel for a in g["abschnitte"]))


class AbWerk(unittest.TestCase):
    """Ohne Ziel und ohne Suchwort: eine kurze Liste der Gruppen, alles zu."""

    @classmethod
    def setUpClass(cls):
        """Liest die Lage der Hilfe ohne Ziel und ohne Suchwort einmal für alle Tests."""
        cls.lage = lauf("aus = lage(wurzel);", plattform="android", PERSON="x", ADMIN=True)

    def test_jede_gruppe_ist_details(self):
        """Alle acht Gruppen aus HILFE_GRUPPEN (seit 29.11.2026 mit „Häufige Fragen“) stehen als eigenes details da, jeder Abschnitt steckt in einer Gruppe."""
        self.assertEqual(len(self.lage), 8)
        alle = [a["s"] for g in self.lage for a in g["abschnitte"]]
        erwartet = [s for s in th.hilfe(plattform="android", PERSON="x", ADMIN=True)["schluessel"] if s != "lizenzen"]   # Lizenzen: Über diese App
        self.assertEqual(sorted(alle), sorted(erwartet))

    def test_alle_gruppen_zu(self):
        """Ab Werk ist keine Gruppe offen (heute war der erste Abschnitt offen: entfällt)."""
        self.assertTrue(self.lage, "keine Gruppe als details")
        self.assertEqual([g["titel"] for g in self.lage if g["offen"]], [])

    def test_kein_abschnitt_offen(self):
        """Ab Werk ist auch kein Abschnitt in einer Gruppe offen."""
        self.assertTrue(self.lage, "keine Gruppe als details")
        self.assertEqual([a["s"] for g in self.lage for a in g["abschnitte"] if a["offen"]], [])

    def test_nichts_ausgeblendet(self):
        """Ohne Suchwort ist keine Gruppe ausgeblendet."""
        self.assertTrue(self.lage, "keine Gruppe als details")
        self.assertEqual([g["titel"] for g in self.lage if g["weg"]], [])

    def test_titel_mit_anzahl(self):
        """summary der Gruppe: Titel · Anzahl der Abschnitte in dieser Fassung, in der Folge von HILFE_GRUPPEN (z. B. „Abwesenheit · 12“)."""
        titel = ["Häufige Fragen", "Erste Schritte", "Zeiten buchen", "Abwesenheit", "Auswertung", "Daten & Sync", "Einstellungen", "Datenschutz"]
        self.assertEqual(len(self.lage), len(titel))
        self.assertEqual([kopf(g["titel"]) for g in self.lage], [(t, len(g["abschnitte"])) for t, g in zip(titel, self.lage)])

    def test_anzahl_folgt_der_fassung(self):
        """Die Zahl zählt nur sichtbare Abschnitte: ohne Modul Zu tun hat „Zeiten buchen“ einen weniger."""
        mit = gruppe_mit(self.lage, "buchen")
        ohne = gruppe_mit(lauf("aus = lage(wurzel);", konfig={"module_aus": ["zutun"]}, plattform="android", PERSON="x", ADMIN=True), "buchen")
        self.assertEqual(kopf(ohne["titel"])[1], kopf(mit["titel"])[1] - 1)

    def test_ueberschrift_fuer_screenreader(self):
        """Der Gruppentitel bleibt eine Überschrift (h3 im summary oder role=heading mit aria-level)."""
        self.assertTrue(self.lage, "keine Gruppe als details")
        self.assertEqual([g["titel"] for g in self.lage if not g["kopf_ueberschrift"]], [])

    def test_ab_werk_auch_im_browser(self):
        """Auch die Web-App ohne Server zeigt nur zugeklappte Gruppen."""
        lage_ = lauf("aus = lage(wurzel);", plattform="browser")
        self.assertTrue(lage_)
        self.assertFalse(any(g["offen"] or g["weg"] for g in lage_))


class Sprungziel(unittest.TestCase):
    """#/hilfe/<schlüssel> (vom „?“ einer Seite): Gruppe und Abschnitt offen, hingerollt, Fokus auf dem Titel."""

    @classmethod
    def setUpClass(cls):
        """Öffnet die Hilfe mit dem Sprungziel und merkt Lage, Fokus und ob zum Abschnitt gerollt wurde, einmal für alle Tests."""
        cls.aus = lauf(f"""const d = wurzel.querySelector('details[data-abschnitt="{ZIEL}"]');
          aus = {{lage: lage(wurzel), fokus: document.activeElement === d.querySelector("summary"),
                 gerollt: GEROLLT.some(e => e === d || d.alle().includes(e) || e.contains?.(d))}};""", HASH=f"#/hilfe/{ZIEL}", RUECK="Woche")

    def test_gruppe_des_ziels_offen(self):
        self.assertTrue(gruppe_mit(self.aus["lage"], ZIEL)["offen"])

    def test_andere_gruppen_zu(self):
        self.assertEqual([g["titel"] for g in self.aus["lage"] if g["offen"]], [gruppe_mit(self.aus["lage"], ZIEL)["titel"]])

    def test_nur_der_abschnitt_offen(self):
        self.assertEqual([a["s"] for g in self.aus["lage"] for a in g["abschnitte"] if a["offen"]], [ZIEL])

    def test_hingerollt_und_fokus(self):
        self.assertTrue(self.aus["gerollt"], "nicht zum Abschnitt gerollt")
        self.assertTrue(self.aus["fokus"], "Fokus nicht auf dem Titel des Abschnitts")

    def test_unbekanntes_ziel_alles_zu(self):
        """Ein Ziel, das es nicht gibt, öffnet nichts."""
        lage_ = lauf("aus = lage(wurzel);", HASH="#/hilfe/gibtsnicht")
        self.assertTrue(lage_, "keine Gruppe als details")
        self.assertFalse(any(g["offen"] for g in lage_))


class Suche(unittest.TestCase):
    """Suchwort öffnet Gruppen mit Treffer, blendet die übrigen aus; Leeren stellt den Ausgangszustand wieder her."""

    @classmethod
    def setUpClass(cls):
        """Tippt Suchwort, leeres Wort und ein Wort ohne Treffer und merkt die Lage nach jedem Schritt."""
        cls.aus = lauf(f"""tippen({json.dumps(SUCHWORT)}); const mit = lage(wurzel);
          tippen(""); const leer = lage(wurzel);
          tippen("xyzq"); const nichts = lage(wurzel); tippen(""); const danach = lage(wurzel);
          aus = {{mit, leer, nichts, danach}};""", plattform="android", PERSON="x", ADMIN=True)

    def test_gruppe_mit_treffer_offen(self):
        """„urlaub“: die Gruppe Abwesenheit ist sichtbar und offen."""
        g = gruppe_mit(self.aus["mit"], "urlaub")
        self.assertFalse(g["weg"])
        self.assertTrue(g["offen"])

    def test_sichtbare_gruppen_offen_mit_treffer(self):
        """Jede sichtbare Gruppe ist offen und hat mindestens einen sichtbaren Abschnitt."""
        self.assertTrue(any(not g["weg"] for g in self.aus["mit"]), "keine Gruppe mit Treffer sichtbar")
        for g in self.aus["mit"]:
            if not g["weg"]:
                with self.subTest(g["titel"]):
                    self.assertTrue(g["offen"])
                    self.assertTrue(any(not a["weg"] for a in g["abschnitte"]))

    def test_gruppe_ohne_treffer_ausgeblendet(self):
        """Mindestens eine Gruppe hat keinen Treffer und ist ausgeblendet; „xyzq“ blendet alle aus."""
        self.assertTrue(any(g["weg"] for g in self.aus["mit"]))
        self.assertTrue(all(g["weg"] for g in self.aus["nichts"]))

    def test_leeren_schliesst_alle_gruppen(self):
        """Suchwort leer: alle Gruppen wieder sichtbar und zu (Ausgangszustand)."""
        for zustand in ("leer", "danach"):
            with self.subTest(zustand):
                self.assertTrue(self.aus[zustand], "keine Gruppe als details")
                self.assertEqual([g["titel"] for g in self.aus[zustand] if g["weg"] or g["offen"]], [])
                self.assertEqual([a["s"] for g in self.aus[zustand] for a in g["abschnitte"] if a["weg"]], [])


class Seite(unittest.TestCase):
    """Satz oben, Über diese App, CSS, nur DOM-Eigenschaften, Design-Zustände."""

    def test_hinweis_oben(self):
        """Der Satz oben nennt das Aufklappen der Bereiche."""
        html = th.hilfe()["html"]
        kopf = html[:html.index(SUCHFELD[1:])]
        for wort in HINWEIS_WOERTER:
            self.assertTrue(wort.lower() in kopf.lower(), f"„{wort}“ fehlt im Satz oben")

    def test_ueber_diese_app_unveraendert(self):
        """„Über diese App“ steht außerhalb der Gruppen, Lizenzen als eigener zugeklappter Abschnitt."""
        aus = lauf("""const l = wurzel.querySelector('details[data-abschnitt="lizenzen"]');
          aus = {da: !!l, offen: l?.open, in_gruppe: !!l?.closest(__G__), ueber: wurzel.querySelectorAll("h2").some(h => h.textContent.includes("Über diese App"))};"""
                   .replace("__G__", json.dumps(GRUPPE)))
        self.assertEqual(aus, {"da": True, "offen": False, "in_gruppe": False, "ueber": True})

    def test_gruppen_kopf_44px(self):
        """Touch-Fläche: summary der Gruppe mindestens 44 px hoch."""
        css = webtext.lesen("seiten/hilfe.css")
        self.assertTrue(re.search(r"hilfe-gruppe[^{}]*summary[^{}]*\{[^}]*min-height:\s*(4[4-9]|[5-9]\d)px", css), "summary der Gruppe ohne min-height 44px")

    def test_kein_innerhtml(self):
        """Filtern und Springen setzen nur DOM-Eigenschaften (kein innerHTML)."""
        js = webtext.lesen("seiten/hilfe.js")
        for start in ("function hilfeFiltern(", "function hilfeNachher("):
            with self.subTest(start):
                self.assertNotIn("innerHTML", webtext.block(js, start))

    def test_design_zustand_alle_zu(self):
        """Design-Prüfung: neuer Zustand hilfe/alle-zu in hilfe.mjs und in der Phasenliste von test_pruef_design.py."""
        with open(HILFE_MJS, encoding="utf-8") as f:
            self.assertTrue(f'"{ZUSTAND_ALLE_ZU}"' in f.read(), f"{ZUSTAND_ALLE_ZU} fehlt in hilfe.mjs")
        with open(PRUEF_DESIGN_TEST, encoding="utf-8") as f:
            self.assertTrue(re.search(rf"(?<![\w/-]){re.escape(ZUSTAND_ALLE_ZU)}(?![\w-])", f.read()), f"{ZUSTAND_ALLE_ZU} fehlt in der Phasenliste")

    def test_design_offen_oeffnet_gruppe(self):
        """Zustände, die einen Abschnitt öffnen (OFFEN), öffnen auch seine Gruppe."""
        with open(HILFE_MJS, encoding="utf-8") as f:
            offen = re.search(r"^const OFFEN.*?__ruhig\(\)", f.read(), re.S | re.M)
        self.assertTrue(offen, "const OFFEN fehlt in hilfe.mjs")
        self.assertRegex(offen.group(0), r"closest\([\"']details\.hilfe-gruppe[\"']\)[^;]*;\s*if \(\w+\) \w+\.open = true")


if __name__ == "__main__":
    unittest.main()
