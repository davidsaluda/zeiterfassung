# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zum Thema „Design Seiten und Blätter“ (Plan Welle 3, Punkte D4, D5, D11, D18, D19, D20, D22), geschrieben nur aus Auftrag und
CLAUDE.md, nicht aus dem Bau.

Gemessen wird, was sichtbar ist, nicht der Wortlaut eines Vorschlags: Chrome ohne Fenster zeichnet index.html ohne anlauf.js (Muster
test_gegen_kacheln.py) mit allen echten Stilen und Skripten und den Seiten Tag, Woche, Monat und Jahr mit den Antworten des echten Dienstes
(web_start, Demo mit festem Samen). Ein Chrome-Lauf misst alle Fälle nacheinander, je Fall ein iframe der verlangten Breite.
Feste Zahlen nur aus dem Auftrag (13 px, 48 px, 720 px, 44 px, 1920 px); Werte aus der Vorschlagsliste (1 px, 55 %, 2,5 px) als Verhältnis
(Grenze dünner und blasser als die Datenlinie, Schleier dunkler als vorher).

Grenzfälle: Jahreswechsel (KW 1 2026 mit Sa 03.01. und So 04.01.), Schaltjahr (Februar 2028), Monat mit Beginn am Sonntag (November 2026,
6 Leerzellen) und am Montag (Februar 2027, keine), Arbeit am Samstag (keine Sammelzeile „Wochenende“), Gleitzeit-Verlauf mit 0 Minuten, leer,
Wert auf der Grenze, Handy 375 × 667 (Fuß des Blatts muss ohne Bildlauf sichtbar sein), 1920 px, Hell und Dunkel.
Rechenkern und Routen ändern sich in diesem Thema nicht; Tests zu JSON-Kopf, Origin und Fehlern ohne Echo gehören darum nicht hierher
(test_sicherheit.py). Teilzeit und Elternzeit wirken hier nur über „Woche ohne Soll“: dann gibt es keine Marke und keine Beschriftung.
Die App zeichnet im Treiber nicht selbst neu (zeigen ist abgefangen); jeder Aufruf steht in der Kontrolle als fehlende Antwort.
Wächter für Team T9 (Logik im Tagesblatt): Ids der Felder bleiben, formularFokus setzt den Fokus weiter auf die Überschrift.
Auslegung: „Zukunft ohne Tönung“ heißt hier keine Fläche (transparent); die Vorschlagsliste nennt dabei --frei. Woche ohne Soll ist kein eigener Fall."""
import datetime
import html
import json
import os
import pathlib
import re
import sys
import tempfile
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HIER, os.path.join(HIER, "..", "app"), os.path.join(HIER, "..", "mobil", "web")]
import chrome_lauf  # noqa: E402
from test_pruef_design import BROWSER  # noqa: E402
from webtext import WEB, lesen, ohne_kommentare  # noqa: E402
from kern import feiertage  # noqa: E402

MIT_CHROME = unittest.skipUnless(BROWSER, "Chrome oder Edge fehlt")

# ---- Maße aus Auftrag und CLAUDE.md
MIN_TIPP = 44                       # px Tippfläche
WEB_AB = 900                        # px: ab hier Web-Design (darstellung.js)
HINWEIS_PX = 13                     # px Hinweise unter dem Feld und Legende (Auftrag)
WERTE_ZEILE_MAX = 48                # px Werte-Zeilen der Woche (Auftrag D19)
TABELLE_MAX = 720                   # px Jahrestabelle ohne Zebra (Auftrag D20)
SCHLEIER_ALT = 0.45                 # Deckung des Schleiers vorher; „dunkler“ heißt mehr
SCHLEIER_BLUR_ALT = 8               # px Weichzeichner vorher
TOL = 1                             # px Rauschen
GZ_DATEN_ANTEIL = 0.4               # Datenlinie füllt bei Werten weit weg von der Grenze mindestens so viel der Bildhöhe (Achse auf Daten skaliert)
LITERALE_MAX = {"grundlage.css": 121, "seiten/monat.css": 0, "seiten/woche.css": 0, "seiten/jahr.css": 0, "bausteine/gleitzeit_verlauf.css": 0, "bausteine/planblatt.css": 0}   # Basis merge-0912, s. test_keine_neuen_farb_literale

# Heute der Seite: letzter Tag mit Soll bis heute (kein Wochenende, Feiertag, 24.12./31.12. nach den Regeln ab Werk); an freien Tagen zeigt
# der Kopf zu Recht keinen Saldo. Der Dienst rechnet mit dem echten Datum, die Demo füllt Tage bis heute.
HEUTE = datetime.date.today()
while feiertage.ist_frei(HEUTE):
    HEUTE -= datetime.timedelta(days=1)
JW = datetime.date(2026, 1, 1)                                   # KW 1 2026: 29.12.2025 bis 04.01.2026

FAELLE = {
    # Name: Breite, Höhe, Dunkel, Seite, Datum (ISO), Zusatz
    "tag-375": (375, 667, False, "tag", HEUTE.isoformat(), {"blatt": True}),
    "tag-1280-dunkel": (1280, 800, True, "tag", HEUTE.isoformat(), {}),
    "tag-1920": (1920, 760, False, "tag", HEUTE.isoformat(), {}),
    "tag-eintrag": (1280, 800, False, "tag", "EINTRAG", {}),           # Tag mit Eintrag aus dieser oder der Vorwoche (Treiber sucht ihn)
    "woche-375": (375, 900, False, "woche", HEUTE.isoformat(), {}),
    "woche-1280": (1280, 900, False, "woche", HEUTE.isoformat(), {}),
    "woche-jw": (1280, 900, False, "woche", JW.isoformat(), {}),
    "woche-jw-samstag": (1280, 900, False, "woche", JW.isoformat(), {"samstag": True}),
    "monat-375": (375, 900, False, "monat", HEUTE.isoformat(), {}),
    "monat-1280-dunkel": (1280, 900, True, "monat", HEUTE.isoformat(), {}),
    "monat-nov26": (1280, 900, False, "monat", "2026-11-15", {}),
    "monat-feb27": (1280, 900, False, "monat", "2027-02-15", {}),
    "monat-feb28": (375, 900, False, "monat", "2028-02-29", {}),
    "jahr-1920": (1920, 1000, False, "jahr", HEUTE.isoformat(), {}),
    "gz-375": (375, 900, False, "gz", HEUTE.isoformat(), {}),
    "gz-1280-dunkel": (1280, 900, True, "gz", HEUTE.isoformat(), {}),
}

# Gleitzeit-Verlauf: erfundene Antworten wie GET /gleitzeit/verlauf (D4)
VERLAEUFE = {
    "weit": {"art": "monat", "von": "2026-09-01", "bis": "2026-11-30", "plus_min": 2400, "minus_min": 600,
             "punkte": [{"datum": "2026-09-01", "saldo_min": 5}, {"datum": "2026-10-15", "saldo_min": 115}, {"datum": "2026-11-30", "saldo_min": 60}]},
    "an-grenze": {"art": "monat", "von": "2026-09-01", "bis": "2026-11-30", "plus_min": 2400, "minus_min": 600,
                  "punkte": [{"datum": "2026-09-01", "saldo_min": 1800}, {"datum": "2026-11-30", "saldo_min": 2400}]},
    "null": {"art": "tag", "von": "2026-12-27", "bis": "2027-01-05", "plus_min": 0, "minus_min": 0,
             "punkte": [{"datum": "2026-12-31", "saldo_min": 0}, {"datum": "2027-01-01", "saldo_min": 0}]},
    "schaltjahr": {"art": "jahr", "jahr": 2028, "plus_min": 2400, "minus_min": 600,
                   "punkte": [{"datum": "2028-02-28", "saldo_min": 59}, {"datum": "2028-02-29", "saldo_min": 61}, {"datum": "2028-03-01", "saldo_min": 1}]},
    "leer": {"art": "jahr", "jahr": 2027, "plus_min": 2400, "minus_min": 600, "punkte": []},
}

TREIBER = r"""<script>
const warte = ms => new Promise(r => setTimeout(r, ms));
const bild = () => warte(100);   // requestAnimationFrame läuft im iframe ohne Fenster nicht
// SEITEN steht in anlauf.js (fehlt hier); seitenName() braucht nur die Namen
window.SEITEN = {start: 1, tag: 1, woche: 1, monat: 1, jahr: 1};
// Die App zeichnet sonst nach Zuhörern (Farbe, Breite, Update) selbst neu und ersetzte die gemessene Seite: Aufruf nur merken (meldet die Kontrolle).
zeigen = async () => { __miss.push("zeigen: " + (new Error().stack || "").split("\n").slice(2, 4).join(" | ")); };
// checkVisibility: Inhalt eines geschlossenen details behält seine Maße (content-visibility), ist aber nicht zu sehen.
const sichtbar = e => { if (!e) return false; const b = e.getBoundingClientRect(), s = getComputedStyle(e); return b.width > 0 && b.height > 0 && s.visibility !== "hidden" && s.display !== "none" && !e.closest(".sr") && e.checkVisibility({contentVisibilityAuto: true}); };
const re = e => { if (!e) return null; const b = e.getBoundingClientRect(); return {l: b.left, r: b.right, t: b.top, b: b.bottom, w: b.width, h: b.height, sichtbar: sichtbar(e)}; };
// Deckung einer berechneten Farbe; color-mix() kommt als color(srgb r g b / a), dort steht die Deckung hinter dem Schrägstrich.
const alpha = farbe => { const c = /^color\([^/)]*\/\s*([\d.]+)\)/.exec(farbe || ""); if (c) return parseFloat(c[1]); if (/^color\(/.test(farbe || "")) return 1;
  const m = /rgba?\(([^)]+)\)/.exec(farbe || ""); if (!m) return farbe === "transparent" ? 0 : 1; const t = m[1].split(/[ ,/]+/).filter(Boolean); return t.length > 3 ? parseFloat(t[3]) : 1; };
const blur = f => { const m = /blur\(([\d.]+)px\)/.exec(f || ""); return m ? parseFloat(m[1]) : 0; };
// Tiefstes sichtbares Element in w, dessen Text genau t ist.
const blattText = (w, t) => [...w.querySelectorAll("*")].filter(e => sichtbar(e) && e.textContent.trim() === t && ![...e.children].some(k => k.textContent.trim() === t));
const karteVon = e => e?.closest(".card");
function antwort(A, p) {
  if (p in A) return JSON.parse(JSON.stringify(A[p]));
  const v = /^\/gleitzeit\/verlauf\?von=([\d-]+)&bis=([\d-]+)$/.exec(p);
  if (v) { const g = A.__verlauf; return {...g, von: v[1], bis: v[2], punkte: g.punkte.filter(x => x.datum >= v[1] && x.datum <= v[2]), kappungen: []}; }
  if (p.startsWith("/quote/ampel")) return {stufe: ""};
  __miss.push(p); throw new Error("fehlt " + p);
}
async function seiteLaden(fall) {
  const A = JSON.parse(JSON.stringify(__A));
  // Montags ist die laufende Woche der Demo noch leer (sie füllt nur bis gestern): dann ein Tag der Vorwoche.
  if (fall.datum === "EINTRAG") fall.datum = (tageVon(A).find(t => (t.ho || t.dst) && t.datum <= zeitHeuteIso()) || {datum: zeitHeuteIso()}).datum;
  if (fall.zusatz.samstag) { const w = A[__P.wocheJw], sa = w.tage.find(t => t.wt === "Sa"); sa.ho = "02:00"; sa.ho_min = 120; sa.ist_min = 120; }
  api = async (m, p) => antwort(A, p);
  KONFIG = {...KONFIG, ...A["/konfig"].werte};
  try { localStorage.clear(); } catch (e) { /* Standard */ }
  speicher.s("ho_farbe", fall.dunkel ? "dunkel" : "hell");
  __schritt = "darstellung"; darstellung();
  document.body.dataset.seite = fall.seite === "gz" ? "monat" : fall.seite;
  const d = fall.datum;
  if (fall.seite === "jahr") { jahr = +d.slice(0, 4); location.hash = "#/jahr/" + jahr; }
  else if (fall.seite !== "gz") location.hash = zeitAdresse(fall.seite, d);
  __schritt = "seite";
  const bau = {tag: seiteTag, woche: seiteWoche, monat: seiteMonat, jahr: seiteJahr};
  if (fall.seite === "gz") document.querySelector("#inhalt").innerHTML = Object.entries(__V).map(([n, v]) => `<div id="gz-${n}">${gleitzeitVerlaufHtml(v)}</div>`).join("");
  else document.querySelector("#inhalt").innerHTML = await bau[fall.seite]();
  __schritt = "nachher"; if (window.nachher) { const n = window.nachher; window.nachher = null; n(); }
  __schritt = "warten"; await warte(500); __schritt = "bild"; await bild();
  return A;
}
// Tage der laufenden Woche, danach die der Vorwoche.
const tageVon = A => [__P.woche, __P.wocheVor].flatMap(p => A[p]?.tage || []);
function messTag(A, fall, aus) {
  const t = tageVon(A).find(z => z.datum === fall.datum);
  aus.tagDa = !!t;
  if (!t) return;
  const saldo = t.ist_soll_min - t.arbeit_min, werte = [zeitText(t.ist_soll_min), zeitText(t.arbeit_min), zeitText(saldo, true)];
  aus.soll = t.arbeit_min; aus.werte = werte;
  const inhalt = document.querySelector("#inhalt"), heute = [...inhalt.querySelectorAll("h2")].find(h => sichtbar(h) && /^(Heute|Montag|Dienstag|Mittwoch|Donnerstag|Freitag)/.test(h.textContent.trim()));
  const karte = karteVon(heute);
  aus.heuteKarte = !!karte;
  if (karte) aus.heuteWerte = werte.map(x => { const e = blattText(karte, x).at(-1); return e ? re(e) : null; });
  // Sichtbarer Text der Seite ohne Gleitzeit-Verlauf: wie oft steht der Saldo des Tages da?
  aus.saldoText = werte[2];
  const ohneVerlauf = [...inhalt.querySelectorAll(":scope > *")].filter(e => !e.querySelector?.(".gz-verlauf, .gz-tabelle"));
  aus.saldoZahl = ohneVerlauf.map(e => e.innerText).join(" ").split(werte[2]).length - 1;
  aus.hatEintrag = !!(t.ho || t.dst || t.art || t.notiz || (t.eintraege || []).length);
  aus.tagesZeile = [...inhalt.querySelectorAll(`[data-d="${t.datum}"]`)].filter(sichtbar).length;
}
async function messBlatt(fall, aus) {
  const daneben = zeitDaneben();
  if (!daneben) { await tagBearbeiten(fall.datum); await warte(300); await bild(); }
  const w = document.querySelector(daneben ? "#tag-daneben" : "#blatt-inh");
  aus.blattArt = daneben ? "spalte" : "blatt";
  aus.blattDa = !!w && sichtbar(w);
  if (!aus.blattDa) return;
  const ok = w.querySelector("#e-ok"), zu = w.querySelector("#e-zu"), leer = w.querySelector("#e-leer"), h3 = w.querySelector("h3");
  // Kopf (Skizze Blatt.png): Titel, darunter Soll · Ist · Saldo des Tages; gesucht zwischen Titel und erstem Abschnitt
  const z = (window.monatDaten?.tage || []).find(x => x.datum === fall.datum), erst = w.querySelector("h4");
  if (z && h3 && erst) { const s = Math.abs(z.ist_soll_min - z.arbeit_min), muster = new RegExp(`Saldo[^0-9]*0?${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`);
    const kopf = [...w.querySelectorAll("*")].filter(e => sichtbar(e) && e.children.length === 0 && e.getBoundingClientRect().top >= h3.getBoundingClientRect().top - TOL_JS && e.getBoundingClientRect().bottom <= erst.getBoundingClientRect().top);
    aus.kopfText = kopf.map(e => e.textContent.trim()).join(" ").slice(0, 160); aus.kopfSaldo = muster.test(kopf.map(e => e.closest("p, div, span")?.textContent || e.textContent).join(" ")); }
  aus.ok = re(ok); aus.zu = re(zu); aus.leer = re(leer); aus.h3 = re(h3); aus.hoehe = innerHeight;
  aus.leerInFussreihe = !!(ok && leer && ok.parentElement.contains(leer));
  // Schließen-X im Kopf: ein anderer Knopf als #e-zu, Name „Schließen“, auf der Höhe der Überschrift
  const x = [...w.querySelectorAll("button, [role=button]")].filter(b => b !== zu && sichtbar(b) && /schlie/i.test((b.getAttribute("aria-label") || b.title || b.textContent).trim()));
  aus.kreuz = x.map(re).filter(r => h3 && r.t < h3.getBoundingClientRect().bottom + TOL_JS && r.b > h3.getBoundingClientRect().top - TOL_JS);
  // Abschnitte ohne eigenen Rahmen (Kasten im Kasten), mit Trennlinie
  const abschnitte = [...w.querySelectorAll("h4")].filter(sichtbar).map(h => { const s = h.parentElement, cs = getComputedStyle(s), hs = getComputedStyle(h);
    const rahmen = ["Left", "Right", "Bottom"].map(k => parseFloat(cs["border" + k + "Width"])).some(v => v > 0) && alpha(cs.borderLeftColor) > 0;
    const flaeche = alpha(cs.backgroundColor) > 0 && cs.backgroundColor !== getComputedStyle(w).backgroundColor;
    const davor = s.previousElementSibling?.matches(".blatt-stand:empty") ? s.previousElementSibling.previousElementSibling : s.previousElementSibling;   // leerer Statusbereich zählt nicht
    const kopf = davor?.classList.contains("blatt-kopf") ? davor : null;   // erster Abschnitt: die Linie des Kopfs trennt (D7, 12.12.)
    const linie = parseFloat(hs.borderBottomWidth) > 0 || parseFloat(cs.borderTopWidth) > 0 || parseFloat(hs.borderTopWidth) > 0 || (kopf && parseFloat(getComputedStyle(kopf).borderBottomWidth) > 0);
    return {text: h.textContent.trim(), rahmen, flaeche, linie}; });
  aus.abschnitte = abschnitte;
  // gemessen wird die Lage, nicht das Markup: ein Zusatz im Etikett, der sichtbar unter seinem Feld steht, ist ein Hinweis unter dem Feld
  const unterFeld = e => { const f = document.getElementById(e.closest("label")?.htmlFor || ""); return !!f && e.getBoundingClientRect().top >= f.getBoundingClientRect().bottom - TOL_JS; };
  aus.etikettKlein = [...w.querySelectorAll("label small")].filter(e => sichtbar(e) && !unterFeld(e)).map(e => e.textContent.trim().slice(0, 40));
  aus.hinweise = [...w.querySelectorAll(".hinweis")].filter(e => getComputedStyle(e).display !== "none").map(e => ({text: e.textContent.trim().slice(0, 30), px: parseFloat(getComputedStyle(e).fontSize)}));
  // Ende der Bildlaufzone sichtbar: Verlauf, Maske oder Schatten am Rollbereich, wenn er rollt
  const roller = [w, ...w.querySelectorAll("*")].find(e => /auto|scroll/.test(getComputedStyle(e).overflowY) && e.scrollHeight > e.clientHeight + 1);
  aus.rollt = !!roller;
  if (roller) { const s = getComputedStyle(roller), nach = [roller, ...roller.querySelectorAll("*")].some(e => ["::before", "::after"].some(p => /gradient/.test(getComputedStyle(e, p).backgroundImage)));
    aus.rollEnde = (s.maskImage && s.maskImage !== "none") || (s.webkitMaskImage && s.webkitMaskImage !== "none") || /inset/.test(s.boxShadow) || nach; }
  if (!daneben) { const b = getComputedStyle(document.querySelector("#blatt")); aus.schleier = {alpha: alpha(b.backgroundColor), blur: Math.max(blur(b.backdropFilter), blur(b.webkitBackdropFilter))}; }
  // Wächter T9: Fokus auf die Überschrift
  document.activeElement?.blur?.(); w.focus?.({preventScroll: true});
  formularFokus(); await bild();
  aus.fokusUeberschrift = document.activeElement?.tagName === "H3";
  if (!daneben) await messZweitesBlatt(aus);
}
// Zweites Blatt (Stempeluhr) aus derselben Vorlage: Schließen-X auf Höhe des Titels, Fuß im Fenster.
async function messZweitesBlatt(aus) {
  blattZuOhneFrage(); await bild();
  await stempelBlatt(); await bild();
  const w = document.querySelector("#blatt-inh"), h3 = w.querySelector("h3"), hb = h3?.getBoundingClientRect();
  const x = [...w.querySelectorAll("button, [role=button]")].filter(b => sichtbar(b) && /schlie/i.test((b.getAttribute("aria-label") || b.title || "").trim()));
  aus.zweitesKreuz = hb ? x.map(re).filter(r => r.t < hb.bottom + TOL_JS && r.b > hb.top - TOL_JS) : [];
  const knoepfe = [...w.querySelectorAll("button")].filter(sichtbar).map(re);
  aus.zweitesUnten = knoepfe.length ? Math.max(...knoepfe.map(k => k.b)) : null;
}
function messWoche(A, fall, aus) {
  const w = A[fall.datum === __P.jwDatum ? __P.wocheJw : __P.woche];
  const inhalt = document.querySelector("#inhalt");
  aus.wocheDa = !!w;
  const zeile = t => { const e = blattText(inhalt, t)[0]; if (!e) return null; let z = e; const k = karteVon(e); while (z.parentElement && z.parentElement !== k) z = z.parentElement; return re(z); };
  aus.werteZeilen = ["Ist", "Soll der ganzen Woche", "Saldo der ganzen Woche"].map(zeile);
  aus.vorErfassung = !!w?.vor_erfassung_ab; aus.vorSatz = [...inhalt.querySelectorAll("*")].some(e => sichtbar(e) && e.textContent.trim().startsWith("Vor dem Erfassungsbeginn"));   // Woche ganz vor dem Beginn: Satz statt Karte
  const we = w.tage.filter(t => ["Sa", "So"].includes(t.wt));
  aus.wochenendeLeer = we.length === 2 && we.every(t => !(t.ho || t.dst || t.art || t.notiz));
  aus.zeilenD = [...inhalt.querySelectorAll("[data-d]")].filter(sichtbar).map(e => e.dataset.d);
  aus.wochenendeZeilen = new Set(we.flatMap(t => [...inhalt.querySelectorAll(`[data-d="${t.datum}"]`)].filter(sichtbar).map(e => e.closest(".tag, [data-d]")))).size;
  aus.wochenendeText = [...inhalt.querySelectorAll("*")].some(e => sichtbar(e) && /^Wochenende\b/.test(e.textContent.trim()) && e.textContent.trim().length < 40);   // eigene Zeile, nicht der Erklärtext
  const erkl = [...inhalt.querySelectorAll("p, div")].find(e => e.textContent.trim().startsWith("Soll zählt an Arbeitstagen"));
  aus.erklDa = !!erkl; aus.erklSichtbar = sichtbar(erkl); aus.erklInDetails = !!erkl?.closest("details");
  const balken = inhalt.querySelector("[role=progressbar]"), marke = balken && [...balken.querySelectorAll("*")].find(e => /marke/.test(e.className));
  aus.marke = !!marke && sichtbar(marke);
  if (aus.marke) { const b = balken.getBoundingClientRect(), k = karteVon(balken);
    aus.sollEtikett = [...k.querySelectorAll("*")].some(e => sichtbar(e) && !e.closest("[role=progressbar] .sr") && /^Soll\b/.test(e.textContent.trim()) && e.children.length === 0
      && Math.abs(e.getBoundingClientRect().top - b.top) < 32 && !/ganzen Woche/.test(e.textContent)); }
}
function messMonat(A, fall, aus) {
  const inhalt = document.querySelector("#inhalt"), kg = inhalt.querySelector(".kg"), kk = inhalt.querySelector(".kk");
  aus.rasterDa = !!kg;
  if (!kg) { aus.ohneRaster = (inhalt.innerText || "").slice(0, 200); return; }
  const zellen = [...kg.children], erste = zellen.findIndex(e => e.dataset.d);
  aus.vorErste = zellen.slice(0, erste).map(e => e.getBoundingClientRect().height);
  const tag1 = zellen[erste], wt = (new Date(+tag1.dataset.d.slice(0, 4), +tag1.dataset.d.slice(5, 7) - 1, 1).getDay() + 6) % 7;
  const spalte = kk ? kk.children[wt].getBoundingClientRect() : null, t1 = tag1.getBoundingClientRect();
  aus.ersteSpalte = spalte ? Math.abs((t1.left + t1.right) / 2 - (spalte.left + spalte.right) / 2) : null;
  const heuteIso = zeitHeuteIso();
  aus.unterstrich = zellen.filter(e => e.dataset.d && e.dataset.d !== heuteIso).filter(e => { const s = getComputedStyle(e);
    const strich = /inset[^,]*-\d/.test(s.boxShadow) || /-\d+px[^,]*inset/.test(s.boxShadow) || (parseFloat(s.borderBottomWidth) > 0 && parseFloat(s.borderTopWidth) === 0);
    const pseudo = ["::before", "::after"].some(p => { const ps = getComputedStyle(e, p); return ps.content !== "none" && parseFloat(ps.height) > 0 && parseFloat(ps.height) <= 6 && alpha(ps.backgroundColor) > 0; });
    return strich || pseudo; }).map(e => e.dataset.d);
  const zukunft = zellen.filter(e => e.dataset.d > heuteIso && ![...e.classList].some(k => k.startsWith("t-")) && !e.classList.contains("frei"));
  aus.zukunftGetoent = zukunft.filter(e => alpha(getComputedStyle(e).backgroundColor) > 0 || getComputedStyle(e).backgroundImage !== "none").map(e => e.dataset.d);
  aus.zukunftZahl = zukunft.length;
  const leg = inhalt.querySelector(".legende"), karte = karteVon(leg);
  aus.legende = leg ? [...leg.children].filter(sichtbar).map(e => { const s = getComputedStyle(e), b = e.getBoundingClientRect(), k = karte.getBoundingClientRect();
    return {text: e.textContent.trim(), px: parseFloat(s.fontSize), chip: alpha(s.backgroundColor) > 0 || parseFloat(s.borderTopWidth) > 0, drin: b.left >= k.left - TOL_JS && b.right <= k.right + TOL_JS}; }) : null;
  // D5: Monat, Prognose und Zähler
  const titel = [...inhalt.querySelectorAll("h2")].find(h => /Monat/.test(h.textContent)), kMonat = karteVon(titel);
  aus.monatKarte = !!kMonat;
  const prog = inhalt.querySelector(".prognose");
  aus.prognoseDa = !!prog && sichtbar(prog);
  aus.prognoseEigeneKarte = aus.prognoseDa && karteVon(prog) !== kMonat;
  aus.zaehler = ["Tage HO", "Arbeitstage (Soll)", "Erholungsurlaub"].map(t => { const e = blattText(inhalt, t)[0]; if (!e) return null; let z = e;
    while (z.parentElement && !z.parentElement.matches(".card, .raster, ul, dl, table, tbody")) z = z.parentElement;
    const s = getComputedStyle(z); return {text: t, kachel: alpha(s.backgroundColor) > 0 || parseFloat(s.borderTopWidth) > 0 || parseFloat(s.borderLeftWidth) > 0}; });
  const pdf = [...inhalt.querySelectorAll("a, button")].find(e => e.textContent.trim() === "Monatsübersicht als PDF");
  aus.pdfDa = !!pdf;
  if (pdf) { const k = karteVon(pdf), h = k?.querySelector("h2"), p = pdf.getBoundingClientRect(), hb = h?.getBoundingClientRect(), s = getComputedStyle(pdf);
    aus.pdfImKopf = !!hb && Math.abs((p.top + p.bottom) / 2 - (hb.top + hb.bottom) / 2) <= 12; aus.pdfText = alpha(s.backgroundColor) === 0 && !pdf.classList.contains("prim"); aus.pdfHoch = p.height; }
}
function messJahr(A, fall, aus) {
  const inhalt = document.querySelector("#inhalt"), ring = inhalt.querySelector(".ring");
  aus.ring = re(ring); aus.zaehlerRaster = ["Erholungsurlaub", "Tage HO"].map(t => re(blattText(inhalt, t)[0])).find(Boolean) || null;
  const svg = [...inhalt.querySelectorAll("svg.gz-verlauf")][0];
  aus.kwZeilen = svg ? [...new Set([...svg.querySelectorAll(".kw text")].filter(e => getComputedStyle(e).display !== "none").map(e => e.getBoundingClientRect().top.toFixed(0)))].length : null;
  const tab = inhalt.querySelector(".jahr-tab, table");
  aus.tabelle = re(tab);
  if (tab) { const z = [...tab.querySelectorAll("tbody tr")].map(r => getComputedStyle(r).backgroundColor + "|" + getComputedStyle(r.cells[0]).backgroundColor);
    aus.zebra = z.length > 2 && z[0] !== z[1]; }
}
function messGz(fall, aus) {
  aus.gz = {};
  for (const n of Object.keys(__V)) {
    const k = document.querySelector(`#gz-${n}`), svg = k.querySelector("svg.gz-verlauf");
    const m = {html: k.innerHTML.includes("NaN") ? "NaN" : "", svg: !!svg};
    if (svg) {
      const b = svg.getBoundingClientRect(), linie = svg.querySelector(".linie"), grenze = svg.querySelector(".grenze"), lb = linie?.getBoundingClientRect();
      m.bildH = b.height; m.linieH = lb ? lb.height : 0;
      m.texte = [...svg.querySelectorAll("text")].map(t => t.textContent);
      if (linie) m.linieBreite = parseFloat(getComputedStyle(linie).strokeWidth);
      if (grenze) { const s = getComputedStyle(grenze); m.grenze = {breite: parseFloat(s.strokeWidth), deckung: parseFloat(s.strokeOpacity) * parseFloat(s.opacity) * alpha(s.stroke), y: grenze.getBoundingClientRect().top - b.top}; }
      m.flaeche = [...svg.querySelectorAll("path, polygon, rect")].some(e => { const s = getComputedStyle(e); return s.fill !== "none" && alpha(s.fill) * parseFloat(s.fillOpacity) * parseFloat(s.opacity) > 0 && alpha(s.fill) * parseFloat(s.fillOpacity) * parseFloat(s.opacity) < 0.5; });
    }
    aus.gz[n] = m;
  }
}
const TOL_JS = %(tol)d, WARTE_MAX_MS = 20000;
let __gemeldet = false, __schritt = "start";
// Meldet genau einmal; ein Fehler außerhalb des Ablaufs oder ein Hänger meldet mit dem Schritt, an dem es stand (sonst fehlte der Fall ohne Grund).
const melden = (name, aus) => { if (__gemeldet) return; __gemeldet = true; parent.__fertig(name, aus); };
const __name = JSON.parse(new URLSearchParams(location.search).get("fall")).name;
addEventListener("error", e => melden(__name, {fehler: `${__schritt}: ${e.message}`, miss: __miss}));
addEventListener("unhandledrejection", e => melden(__name, {fehler: `${__schritt}: ${e.reason}`, miss: __miss}));
setTimeout(() => melden(__name, {fehler: `${__schritt}: hängt`, miss: __miss}), WARTE_MAX_MS);
(async () => {
  const fall = JSON.parse(new URLSearchParams(location.search).get("fall")), aus = {name: fall.name};
  try {
    for (let i = 0; i < 100 && innerWidth !== fall.breite; i++) await warte(10);
    document.documentElement.dataset.theme = fall.dunkel ? "dark" : "light";
    __schritt = "laden"; const A = await seiteLaden(fall); __schritt = "messen";
    aus.design = document.body.dataset.design; aus.thema = document.documentElement.dataset.theme;
    if (fall.seite === "tag") { messTag(A, fall, aus); __schritt = "blatt"; await messBlatt(fall, aus); }
    if (fall.seite === "woche") messWoche(A, fall, aus);
    if (fall.seite === "monat") messMonat(A, fall, aus);
    if (fall.seite === "jahr") messJahr(A, fall, aus);
    if (fall.seite === "gz") messGz(fall, aus);
    aus.miss = __miss;
  } catch (e) { aus.fehler = `${__schritt}: ${e && e.stack || e}`; aus.miss = __miss; }
  melden(fall.name, aus);
})();
</script>"""

AUSSEN = """<!doctype html><body style="margin:0"><pre id="aus"></pre><script>
const LISTE = %s, erg = {}; let k = 0;
window.__fertig = (n, a) => { erg[n] = a; document.getElementById("aus").textContent = JSON.stringify(erg); setTimeout(naechster, 0); };
function naechster() {
  document.getElementById("f")?.remove();
  if (k >= LISTE.length) return;
  const f = LISTE[k++], el = document.createElement("iframe");
  el.id = "f"; el.style.cssText = `border:0;width:${f.breite}px;height:${f.hoehe}px`; el.src = "innen.html?fall=" + encodeURIComponent(JSON.stringify(f)); document.body.append(el);
}
naechster();
</script></body>"""


def _kw(d: datetime.date) -> str:
    """Pfad der Woche zu einem Datum."""
    j, w, _ = d.isocalendar()
    return f"/woche/{j}/{w}"


def _pfade() -> dict:
    """Pfade, die die Seiten holen; Verlauf der Zeiträume wird im Treiber aus einem langen Verlauf geschnitten."""
    h = HEUTE
    return {"woche": _kw(h), "wocheVor": _kw(h - datetime.timedelta(days=7)), "wocheJw": _kw(JW), "jwDatum": JW.isoformat(),
            "monate": [f"/monat/{h.year}/{h.month}", "/monat/2026/11", "/monat/2027/2", "/monat/2028/2"],
            "jahr": f"/jahr/{h.year}", "verlaufJahr": f"/gleitzeit/verlauf/{h.year}",
            "verlauf": f"/gleitzeit/verlauf?von={h - datetime.timedelta(days=99)}&bis={h}"}


def _antworten() -> dict:
    """Antworten des echten Dienstes (web_start, Wegwerf-Ordner, Demo mit festem Samen) für alle GET der vier Seiten."""
    import web_start
    umgebung = ("HO_PLATTFORM", "HO_DATEN", "HO_SICHERUNG_ZIEL", "HO_SICHERUNG_ART", "HO_DEMO_SAMEN")
    alt = {k: os.environ.get(k) for k in umgebung}
    os.environ["HO_DEMO_SAMEN"] = "gegentest-design-seiten"
    p = _pfade()
    pfade = [p["woche"], p["wocheVor"], p["wocheJw"], *p["monate"], p["jahr"], p["verlaufJahr"], p["verlauf"], "/konfig", "/stempel", "/demo",
             f"/quote/ampel/{HEUTE.year}/{HEUTE.month}", "/zutun/fehlend"]   # /zutun/fehlend: das Tag-Blatt holt die fehlenden Tage (Fund 6, 16.12.2026)
    antworten = {}
    with tempfile.TemporaryDirectory(prefix="gegen-design-seiten-", ignore_cleanup_errors=True) as ordner:
        web_start.starten(ordner)
        try:
            web_start.anfrage("POST", "/api/demo", "application/json", "", b"{}")
            for pfad in pfade:
                status, _, inhalt = web_start.anfrage("GET", "/api" + pfad, "", "ho_demo=1")
                if status == 200:
                    antworten[pfad] = json.loads(inhalt)
        finally:
            web_start.beenden()
            for k, v in alt.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
    antworten["__verlauf"] = antworten.pop(p["verlauf"], {"punkte": [], "plus_min": 0, "minus_min": 0})
    return antworten


# Im iframe ohne Fenster laufen keine Bilder (s. bild im Treiber), also auch keine Übergänge: Das Blatt bliebe am Handy auf seinem
# Startwert (@starting-style translateY(100 %)) ganz unter dem Fenster stehen, und jede Lage im Blatt wäre um seine Höhe verschoben.
OHNE_BEWEGUNG = "<style>*,*::before,*::after{transition:none!important;animation:none!important}</style>"


def _innen() -> str:
    """index.html ohne anlauf.js, Uhr auf HEUTE 10:30, Antworten und Treiber eingesetzt."""
    index = lesen("index.html")
    assert '<script src="anlauf.js"></script>' in index, "anlauf.js nicht mehr in index.html"
    index = index.replace('<script src="anlauf.js"></script>', "")
    basis = pathlib.Path(WEB).resolve().as_uri() + "/"
    fest = f"new Date({HEUTE.year}, {HEUTE.month - 1}, {HEUTE.day}, 10, 30).getTime()"
    uhr = f"const __fest = {fest}, __D = Date; window.Date = class extends __D {{ constructor(...a) {{ a.length ? super(...a) : super(__fest); }} static now() {{ return __fest; }} }};"
    daten = (f'<base href="{basis}"><script>{uhr} window.__A = {json.dumps(_antworten())}; window.__P = {json.dumps(_pfade())}; '
             f'window.__V = {json.dumps(VERLAEUFE)}; window.__miss = [];</script>')
    index = index.replace("<head>", "<head>" + daten, 1).replace("</head>", OHNE_BEWEGUNG + "</head>", 1)
    return index.replace("</body>", TREIBER.replace("%(tol)d", str(TOL)) + "</body>")


@chrome_lauf.einmal_messen
def messen() -> dict:
    """Ein Chrome-Lauf über alle FAELLE (nacheinander); Rückgabe: Fallname → Messung (was bis zum Ende gemeldet wurde)."""
    with tempfile.TemporaryDirectory(prefix="pruef-design-seiten-", ignore_cleanup_errors=True) as ordner:
        pathlib.Path(ordner, "innen.html").write_text(_innen(), encoding="utf-8")
        liste = [{"name": n, "breite": b, "hoehe": h, "dunkel": d, "seite": s, "datum": t, "zusatz": z} for n, (b, h, d, s, t, z) in FAELLE.items()]
        seite = pathlib.Path(ordner, "aussen.html")
        seite.write_text(AUSSEN % json.dumps(liste), encoding="utf-8")
        aus = chrome_lauf.dump_dom(BROWSER, seite.as_uri(), ordner, "--allow-file-access-from-files", "--virtual-time-budget=600000", "--window-size=2000,1100", timeout=900)
    treffer = re.search(r'<pre id="aus">(.*?)</pre>', aus.stdout, re.S)
    return json.loads(html.unescape(treffer.group(1))) if treffer and treffer.group(1) else {}   # Teilergebnis: fall() nennt, was fehlt


def fall(name: str) -> dict:
    """Messung eines Falls; AssertionError mit dem Fehler des Treibers, wenn die Seite nicht gezeichnet wurde."""
    m = messen().get(name)
    if m is None:
        raise AssertionError(f"{name}: nicht gemessen (Seite hängt oder Fall davor hing), gemessen: {sorted(messen())}")
    if "fehler" in m:
        raise AssertionError(f"{name}: Seite nicht gezeichnet: {m['fehler'][:600]} fehlende Antworten {m.get('miss')}")
    return m


def faelle(seite: str) -> list:
    """Namen der Fälle einer Seite."""
    return [n for n, f in FAELLE.items() if f[3] == seite]


def css(name: str) -> str:
    """Stildatei aus app/web ohne Kommentare."""
    return re.sub(r"/\*.*?\*/", "", lesen(name), flags=re.S)


@MIT_CHROME
class Messung(unittest.TestCase):
    """Grüne Kontrolle: jede Seite wird gezeichnet, ohne fehlende Antwort (sonst wären die roten Tests unten wertlos)."""

    def test_alle_faelle_gezeichnet(self):
        """Jeder Fall meldet ohne Fehler und ohne fehlende Antwort des Dienstes."""
        for n in FAELLE:
            with self.subTest(n):
                m = fall(n)
                self.assertFalse(m.get("miss"), "fehlende Antworten oder Neuzeichnen")
                self.assertEqual(m["design"], "web" if FAELLE[n][0] >= WEB_AB else "handy")
                self.assertEqual(m["thema"], "dark" if FAELLE[n][2] else "light")


@MIT_CHROME
class D22Blatt(unittest.TestCase):
    """Gemeinsame Blattvorlage am Tagesblatt: Kopf mit X, Abschnitte ohne Kasten, Hinweis unter dem Feld (13 px), Tag leeren abgesetzt,
    fester Fuß mit gleich breiten Knöpfen, Schleier dunkler."""

    def blaetter(self):
        """Messungen der Fälle mit Tagesformular (Blatt am Handy, Spalte am Rechner)."""
        aus = [fall(n) for n in faelle("tag")]
        for m in aus:
            self.assertTrue(m["blattDa"], f"{m['name']}: Tagesformular nicht offen")
        return aus

    def nur_blatt(self):
        """Nur das Blatt (Handy). Die Spalte am Rechner ist kein Blatt: Sie lässt sich nicht schließen (kein X), und ihr zweiter Knopf
        „Änderungen verwerfen“ ist breiter als die halbe Spalte (gleich breit ginge nur untereinander)."""
        return [m for m in self.blaetter() if m["blattArt"] == "blatt"]

    def test_kopf_hat_schliessen_x(self):
        """Im Kopf des Blatts neben dem Titel ein Knopf „Schließen“ (X), mindestens 44 × 44 px."""
        for m in self.nur_blatt():
            with self.subTest(m["name"]):
                self.assertTrue(m["kreuz"], "kein Schließen-X auf Höhe des Titels")
                self.assertGreaterEqual(min(m["kreuz"][0]["w"], m["kreuz"][0]["h"]), MIN_TIPP - TOL)

    def test_abschnitte_ohne_kasten_mit_trennlinie(self):
        """„Art des Tages“ und „Zeiten“ sind Überschrift plus Trennlinie, kein eigener Rahmen und keine eigene Fläche."""
        for m in self.blaetter():
            with self.subTest(m["name"]):
                self.assertTrue(m["abschnitte"], "keine Abschnitte gefunden")
                for a in m["abschnitte"]:
                    self.assertFalse(a["rahmen"] or a["flaeche"], f"Kasten im Kasten: {a['text']}")
                    self.assertTrue(a["linie"], f"keine Trennlinie: {a['text']}")

    def test_hilfe_nicht_im_etikett(self):
        """Hilfetexte stehen als Hinweis unter dem Feld, nicht klein im Etikett neben dem Namen (Dienstbefreiung, Attest); gemessen an der Lage zum Feld."""
        for m in self.blaetter():
            with self.subTest(m["name"]):
                self.assertEqual(m["etikettKlein"], [])

    def test_hinweise_13_px(self):
        """Hinweise im Blatt in 13 px."""
        for m in self.blaetter():
            with self.subTest(m["name"]):
                self.assertTrue(m["hinweise"], "kein Hinweis sichtbar")
                for h in m["hinweise"]:
                    self.assertAlmostEqual(h["px"], HINWEIS_PX, delta=0.01, msg=h["text"])

    def test_fuss_knoepfe_gleich_breit_und_44(self):
        """Schließen und Speichern im Blatt gleich breit, beide mindestens 44 px hoch."""
        for m in self.nur_blatt():
            with self.subTest(m["name"]):
                self.assertAlmostEqual(m["ok"]["w"], m["zu"]["w"], delta=TOL)
                self.assertGreaterEqual(min(m["ok"]["h"], m["zu"]["h"]), MIN_TIPP - TOL)

    def test_fuss_ohne_bildlauf_sichtbar(self):
        """Fester Fuß: Speichern liegt beim Öffnen im Fenster, auch am Handy 375 × 667 mit langem Formular."""
        for m in self.blaetter():
            with self.subTest(m["name"]):
                self.assertTrue(m["ok"]["sichtbar"])
                self.assertLessEqual(m["ok"]["b"], m["hoehe"] + TOL)
                self.assertGreaterEqual(m["ok"]["t"], -TOL)

    def test_tag_leeren_abgesetzt(self):
        """„Tag leeren“ gehört nicht zur Fußreihe und liegt nicht auf ihrer Höhe."""
        for m in self.blaetter():
            with self.subTest(m["name"]):
                self.assertIsNotNone(m["leer"])
                self.assertFalse(m["leerInFussreihe"])
                self.assertTrue(m["leer"]["b"] <= m["ok"]["t"] - 16 or m["leer"]["t"] >= m["ok"]["b"] + 16, "zu nah an Speichern")

    def test_schleier_dunkler(self):
        """Schleier hinter dem Blatt dunkler oder stärker weichgezeichnet als vorher (0,45 bzw. 8 px)."""
        m = fall("tag-375")
        self.assertEqual(m["blattArt"], "blatt")
        self.assertTrue(m["schleier"]["alpha"] > SCHLEIER_ALT + 0.05 or m["schleier"]["blur"] >= 2 * SCHLEIER_BLUR_ALT, m["schleier"])

    def test_kopf_mit_tagessaldo(self):
        """Kopf wie die Skizze: unter dem Titel Soll · Ist · Saldo des Tages."""
        for m in self.blaetter():
            with self.subTest(m["name"]):
                self.assertIn("kopfSaldo", m, "Tag nicht in den Daten der Seite")
                self.assertTrue(m["kopfSaldo"], m.get("kopfText"))

    def test_zweites_blatt_aus_derselben_vorlage(self):
        """Auch die Stempeluhr (anderes Blatt) hat das Schließen-X im Kopf und endet im Fenster (gemeinsame Vorlage in blatt.js)."""
        m = fall("tag-375")
        self.assertTrue(m["zweitesKreuz"], "Stempeluhr ohne Schließen-X")
        self.assertLessEqual(m["zweitesUnten"], m["hoehe"] + TOL)

    def test_t9_wachter_fokus_und_ids(self):
        """Wächter für Team T9: formularFokus setzt den Fokus auf die Überschrift; die Ids der Felder bleiben."""
        for m in self.blaetter():
            with self.subTest(m["name"]):
                self.assertTrue(m["fokusUeberschrift"])
        tag = lesen("bausteine/tagblatt.js")
        for i in ("e-ho", "e-dst", "e-befreit", "e-kommen", "e-gehen", "e-pause", "e-ok", "e-zu", "e-leer", "e-notiz"):
            self.assertIn(f'id="{i}"', tag)


@MIT_CHROME
class D18Tag(unittest.TestCase):
    """Seite Tag: Karte Heute mit Ist, Soll, Saldo als drei Zahlen in einer Reihe; Saldo nicht dreifach; Tageskachel nur bei Einträgen;
    Ende der Bildlaufzone der Spalte sichtbar."""

    def tage(self):
        """Messungen der Seite Tag; überspringt einen Tag ohne Soll (Feiertag)."""
        aus = []
        for n in faelle("tag"):
            m = fall(n)
            self.assertTrue(m["tagDa"] and m["heuteKarte"], f"{n}: Karte des Tages fehlt")
            aus.append(m)
        if not aus[0]["soll"]:
            self.skipTest("Tag ohne Soll")
        return aus

    def test_drei_zahlen_in_einer_reihe(self):
        """Ist, Soll und Saldo stehen nebeneinander (gleiche Höhe), nicht untereinander."""
        for m in self.tage():
            with self.subTest(m["name"]):
                w = m["heuteWerte"]
                self.assertTrue(all(w), f"Wert fehlt: {m['werte']}")
                mitten = [(x["t"] + x["b"]) / 2 for x in w]
                self.assertLessEqual(max(mitten) - min(mitten), 8, "nicht in einer Reihe")
                self.assertLess(w[0]["r"], w[1]["l"] + TOL)
                self.assertLess(w[1]["r"], w[2]["l"] + TOL)

    def test_saldo_nicht_mehrfach(self):
        """Der Saldo des Tages steht auf der Seite (ohne Gleitzeit-Verlauf) einmal in der Karte Heute, mit Eintrag höchstens noch in der Tageskachel."""
        for m in self.tage():
            with self.subTest(m["name"]):
                self.assertLessEqual(m["saldoZahl"], 2 if m["hatEintrag"] else 1, m["saldoText"])

    def test_tag_mit_eintrag_gemessen(self):
        """Vorbedingung: Ein Fall zeigt einen Tag mit Eintrag (sonst prüfte test_tageskachel_nur_bei_eintraegen nur die eine Seite)."""
        self.assertTrue(fall("tag-eintrag")["hatEintrag"], "Demo-Woche ohne Tag mit Eintrag")

    def test_tageskachel_nur_bei_eintraegen(self):
        """Ohne Eintrag keine Tageszeile (Kachel mit Datum und Saldo); mit Eintrag ist sie da."""
        for m in self.tage():
            with self.subTest(m["name"]):
                if m["hatEintrag"]:
                    self.assertGreaterEqual(m["tagesZeile"], 1)
                else:
                    self.assertEqual(m["tagesZeile"], 0)

    def test_spalte_ende_sichtbar(self):
        """Rollt das Formular (Spalte am Rechner, Blatt am Handy), ist das Ende der Bildlaufzone sichtbar (Verlauf, Maske oder Schatten)."""
        for m in self.tage():
            with self.subTest(m["name"]):
                if m["rollt"]:
                    self.assertTrue(m["rollEnde"])


@MIT_CHROME
class D19Woche(unittest.TestCase):
    """Woche: Werte-Zeilen höchstens 48 px, leeres Wochenende als eine Zeile, Erklärtext einklappbar, Marke „Soll“ beschriftet."""

    def test_werte_zeilen_48(self):
        """Ist, Soll der ganzen Woche, Saldo der Woche: je Zeile höchstens 48 px. Eine Woche ganz vor dem Erfassungsbeginn (KW 1 2026 liegt vor den
        Demo-Tagen) zeigt statt der Karte nur den Satz (Entscheidung des Entwicklers 16.12.2026)."""
        for n in faelle("woche"):
            m = fall(n)
            with self.subTest(n):
                if m["vorErfassung"]:
                    self.assertTrue(m["vorSatz"], "Satz „Vor dem Erfassungsbeginn“ fehlt")
                    self.assertEqual(m["werteZeilen"], [None, None, None])
                    continue
                for z in m["werteZeilen"]:
                    self.assertIsNotNone(z)
                    self.assertLessEqual(z["h"], WERTE_ZEILE_MAX + TOL)

    def test_leeres_wochenende_eine_zeile(self):
        """Sa und So ohne Eintrag: höchstens eine Zeile, beschriftet „Wochenende“ (Jahreswechsel KW 1 2026)."""
        m = fall("woche-jw")
        self.assertTrue(m["wochenendeLeer"], "Vorbedingung: Wochenende leer")
        self.assertLessEqual(m["wochenendeZeilen"], 1, f"Zeilen: {m['zeilenD']}")
        self.assertTrue(m["wochenendeText"], "keine Zeile „Wochenende“")

    def test_samstag_mit_arbeit_bleibt_zeile(self):
        """Arbeit am Samstag: der Samstag steht als eigene Zeile da (keine Sammelzeile verschluckt ihn)."""
        m = fall("woche-jw-samstag")
        self.assertGreaterEqual(m["wochenendeZeilen"], 1, f"Zeilen: {m['zeilenD']}")

    def test_erklaertext_eingeklappt(self):
        """Der Erklärtext („Soll zählt an Arbeitstagen …“) ist einklappbar und anfangs zu."""
        for n in faelle("woche"):
            m = fall(n)
            with self.subTest(n):
                self.assertTrue(m["erklDa"])
                self.assertTrue(m["erklInDetails"])
                self.assertFalse(m["erklSichtbar"])

    def test_marke_soll_beschriftet(self):
        """Laufende Woche mit Soll: Die Marke im Balken hat ein sichtbares Etikett „Soll …“ (Woche ohne Soll: keine Marke, keine Pflicht)."""
        geprueft = 0
        for n in faelle("woche"):
            m = fall(n)
            if m["marke"]:
                geprueft += 1
                with self.subTest(n):
                    self.assertTrue(m["sollEtikett"])
        if not geprueft:
            self.skipTest("keine laufende Woche mit Soll")


@MIT_CHROME
class D11Raster(unittest.TestCase):
    """Monatsraster: keine Höhe vor dem 1., Unterstrich nur bei heute, Zukunft ohne Tönung, Legende 13 px als Chips."""

    def test_leer_vor_dem_ersten_ohne_hoehe(self):
        """Zellen vor dem 1. haben keine Höhe; der 1. steht trotzdem in seiner Wochentagsspalte (Nov 2026 Sonntag, Feb 2027 Montag, Feb 2028)."""
        for n in faelle("monat"):
            m = fall(n)
            with self.subTest(n):
                self.assertTrue(m["rasterDa"], f"kein Raster: {m.get('ohneRaster')}")
                self.assertTrue(all(h <= TOL for h in m["vorErste"]), m["vorErste"])
                self.assertIsNotNone(m["ersteSpalte"])
                self.assertLessEqual(m["ersteSpalte"], 2)

    def test_unterstrich_nur_heute(self):
        """Kein farbiger Unterstrich an Tagen außer heute."""
        for n in faelle("monat"):
            m = fall(n)
            with self.subTest(n):
                self.assertTrue(m["rasterDa"], f"kein Raster: {m.get('ohneRaster')}")
                self.assertEqual(m["unterstrich"], [])

    def test_zukunft_ohne_toenung(self):
        """Künftige Tage ohne Art haben keine Fläche (Schaltjahr Feb 2028 ganz in der Zukunft)."""
        m = fall("monat-feb28")
        self.assertTrue(m["rasterDa"], f"kein Raster: {m.get('ohneRaster')}")
        self.assertGreater(m["zukunftZahl"], 0)
        self.assertEqual(m["zukunftGetoent"], [])

    def test_legende_13_px_chips(self):
        """Legende in 13 px, jedes Element als Chip (Fläche oder Rand), am Handy nicht über die Karte hinaus."""
        geprueft = 0
        for n in faelle("monat"):
            m = fall(n)
            self.assertTrue(m["rasterDa"], f"{n}: kein Raster: {m.get('ohneRaster')}")
            if not m["legende"]:
                continue
            geprueft += 1
            with self.subTest(n):
                for e in m["legende"]:
                    self.assertAlmostEqual(e["px"], HINWEIS_PX, delta=0.01, msg=e["text"])
                    self.assertTrue(e["chip"], e["text"])
                    self.assertTrue(e["drin"], e["text"])
        self.assertGreater(geprueft, 0, "keine Legende gemessen")


@MIT_CHROME
class D5Monatsuebersicht(unittest.TestCase):
    """Monatsübersicht entflochten: Prognose eigene Karte, Zähler als schlichte Reihen, Monats-PDF als Textknopf im Kartenkopf."""

    def test_prognose_eigene_karte(self):
        """Die Prognose steht nicht in der Karte Monat."""
        m = fall("monat-1280-dunkel")
        if not m["prognoseDa"]:
            self.skipTest("Profil ohne Prognose")
        self.assertTrue(m["prognoseEigeneKarte"])

    def test_zaehler_ohne_kacheln(self):
        """Zähler (Tage HO, Arbeitstage, Erholungsurlaub) ohne eigene Fläche und ohne Rand."""
        for n in ("monat-375", "monat-1280-dunkel"):
            m = fall(n)
            with self.subTest(n):
                for z in m["zaehler"]:
                    if z is None:
                        continue
                    self.assertFalse(z["kachel"], z["text"])

    def test_pdf_textknopf_im_kopf(self):
        """„Monatsübersicht als PDF“ als Textknopf auf Höhe des Kartentitels, mindestens 44 px hoch."""
        for n in ("monat-375", "monat-1280-dunkel"):
            m = fall(n)
            with self.subTest(n):
                self.assertTrue(m["pdfDa"], "kein Knopf Monatsübersicht als PDF")
                self.assertTrue(m["pdfImKopf"], "nicht auf Höhe des Kartentitels")
                self.assertTrue(m["pdfText"], "kein Textknopf")
                self.assertGreaterEqual(m["pdfHoch"], MIN_TIPP - TOL)


@MIT_CHROME
class D20Jahr1920(unittest.TestCase):
    """Jahr bei 1920 px: Ring links, Zahlen und Zähler rechts, KW-Achse einreihig, Tabelle höchstens 720 px oder Zebra."""

    def test_ring_links_zahlen_rechts(self):
        """Zähler stehen rechts neben dem Ring, auf seiner Höhe."""
        m = fall("jahr-1920")
        r, z = m["ring"], m["zaehlerRaster"]
        self.assertTrue(r and z)
        self.assertGreaterEqual(z["l"], r["r"] - TOL)
        self.assertLess(z["t"], r["b"])

    def test_kw_achse_einreihig(self):
        """Die KW-Texte des Jahresverlaufs stehen in einer Reihe."""
        m = fall("jahr-1920")
        self.assertIsNotNone(m["kwZeilen"], "kein Jahresverlauf")
        self.assertEqual(m["kwZeilen"], 1)

    def test_tabelle_schmal_oder_zebra(self):
        """Monatstabelle höchstens 720 px breit oder mit Zebra-Zeilen."""
        m = fall("jahr-1920")
        self.assertIsNotNone(m["tabelle"])
        self.assertTrue(m["tabelle"]["w"] <= TABELLE_MAX + TOL or m["zebra"], m["tabelle"]["w"])


@MIT_CHROME
class D4Gleitzeit(unittest.TestCase):
    """Gleitzeit-Verlauf: Datenlinie betont mit Fläche, Grenzen dünn und gedämpft, Achse bei Bedarf auf die Daten skaliert."""

    def gz(self):
        """Messungen beider Breiten."""
        return [fall(n) for n in faelle("gz")]

    def test_ohne_nan(self):
        """Kein NaN im Bild: 0 Minuten mit Grenzen 0, leer, Schaltjahr, Jahreswechsel."""
        for m in self.gz():
            for n, g in m["gz"].items():
                with self.subTest(f"{m['name']}/{n}"):
                    self.assertEqual(g["html"], "")
        for m in self.gz():
            self.assertFalse(m["gz"]["leer"]["svg"], "leerer Verlauf ohne Bild")

    def test_grenze_duenner_und_blasser_als_linie(self):
        """Grenze dünner als die Datenlinie und gedämpft (Deckung unter 1)."""
        for m in self.gz():
            g = m["gz"]["an-grenze"]
            with self.subTest(m["name"]):
                self.assertIn("grenze", g)
                self.assertLess(g["grenze"]["breite"], g["linieBreite"])
                self.assertLessEqual(g["grenze"]["breite"], 1 + 0.01)
                self.assertLess(g["grenze"]["deckung"], 1)

    def test_flaeche_unter_der_linie(self):
        """Leichte Fläche zur Datenlinie (Deckung zwischen 0 und 0,5)."""
        for m in self.gz():
            with self.subTest(m["name"]):
                self.assertTrue(m["gz"]["weit"]["flaeche"])

    def test_achse_auf_daten_skaliert(self):
        """Werte weit weg von der Grenze: die Linie nutzt einen großen Teil der Höhe; die Grenze bleibt als Text am Rand genannt."""
        for m in self.gz():
            g = m["gz"]["weit"]
            with self.subTest(m["name"]):
                self.assertGreaterEqual(g["linieH"] / g["bildH"], GZ_DATEN_ANTEIL)
                self.assertTrue(any("40:00" in t for t in g["texte"]), g["texte"])

    def test_grenze_nah_bleibt_linie(self):
        """Wert auf der Grenze: Die Grenze steht als Linie im Bild."""
        for m in self.gz():
            g = m["gz"]["an-grenze"]
            with self.subTest(m["name"]):
                self.assertIn("grenze", g)
                self.assertGreaterEqual(g["grenze"]["y"], 0)
                self.assertLessEqual(g["grenze"]["y"], g["bildH"])


class Token(unittest.TestCase):
    """Designwechsel schnell: Farben in den betroffenen Stildateien nur über Token (keine neuen Farb-Literale; Stand merge-0912 als Obergrenze)."""

    def test_keine_neuen_farb_literale(self):
        """Nicht mehr Hex-, rgb()- oder hsl()-Farben als heute in grundlage.css (Schleier, Blatt) und den Stildateien von Monat, Woche, Jahr, Verlauf, Planblatt."""
        for name, grenze in LITERALE_MAX.items():
            with self.subTest(name):
                text = css(name)
                treffer = re.findall(r"#[0-9a-fA-F]{3,8}\b|\b(?:rgba?|hsla?)\(", text)
                self.assertLessEqual(len(treffer), grenze, treffer[:5])


if __name__ == "__main__":
    unittest.main()
