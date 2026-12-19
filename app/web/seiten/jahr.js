"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// ---- Jahr
const VOR_BEGINN = "vor Beginn der Erfassung";       // gleicher Text wie bericht.VOR_BEGINN
const TAG_MS = 864e5;
// Letzter Tag vor „Erfassung gültig ab“ als TT.MM.JJJJ (bis dahin gelten die Startwerte).
const standBis = ab => de(new Date(Date.parse(ab + "T00:00:00Z") - TAG_MS).toISOString().slice(0, 10));
// Säulen der Quote je Monat mit Linie an der Grenze; Monate ohne Quote grau. Monate vor Beginn der Erfassung fehlen (UX-Prüfung 05.12.2026: die übrigen
// Säulen werden breiter und leichter zu treffen), außer das ganze Jahr liegt davor: dann stehen alle grau.
function jahrBalken(j) {
  const ab = j.monate.some(m => !m.vor_beginn) ? j.monate.filter(m => !m.vor_beginn) : j.monate;
  const saeulen = ab.map(m => {
    const q = m.vor_beginn ? null : m.summe.quote;
    return `<a href="#/monat/${jahr}/${+m.monat}" aria-label="${esc(`${m.name}: Quote ${q === null ? "keine" : m.text.quote}${m.vor_beginn ? ", " + VOR_BEGINN : ""}${m.rot ? ", über der Grenze" : ""}`)}"><i class="${q === null ? "nix" : (m.rot ? "rot" : "")}" data-stil="height:${q === null ? 3 : Math.max(3, Math.min(130, q * 130))}px"></i><span>${esc(m.name.slice(0, 3))}</span></a>`;
  }).join("");
  return `<div class="balken">${mitGrenze() ? `<div class="linie" data-stil="bottom:${Math.round(155 * KONFIG.ho_grenze / 100)}px"><small>${KONFIG.ho_grenze} %</small></div>` : ""}${saeulen}</div>`;
}
// Seite „Jahr“ (Jahresrückblick): eine Karte mit Quote-Ampel des Jahres neben dem Ring (Kopf der Quote-Karte), Summen und Säulen je Monat, darunter die Tabelle der Monate mit Jahres-PDF und der Gleitzeit-Verlauf (woche.js).
// Im laufenden Jahr gehen Kopf, Summen, Säulen und die Zeilen des laufenden Monats und der Summe mit der Uhr (Auftrag 14.12.2026, E3b; jahrLive).
// Ein Jahr ganz vor dem Erfassungsbeginn (vor_erfassung_ab) zeigt nur den Satz vorErfassungHtml (Abnahme 16.12.2026).
async function seiteJahr() {
  // Ampel des Jahres: im laufenden Jahr mit dem laufenden Monat (Uhr von jetzt), sonst ab Januar; ein vergangenes Jahr hat keine
  const ampelMonat = jahr === heute.getFullYear() ? heute.getMonth() + 1 : 1, mein = zeigenZaehler;
  const [j, verlauf, qa] = await Promise.all([api("GET", `/jahr/${jahr}`), gleitzeitVerlauf("jahr", jahr), quoteAmpelLaden(jahr, ampelMonat)]);
  if (j.vor_erfassung_ab) return karteMitTitel("jahr-t", `Jahr ${esc(jahr)}`, vorErfassungHtml(j.vor_erfassung_ab), {klasse: "jahr-karte"});
  const live = q => jahrLive(j, q, ampelMonat);
  // Takt erst nach dem Einsetzen der Seite, sonst schriebe er noch ins alte DOM
  window.nachher = () => { gzVerlaufEinpassen(); if (jahr === heute.getFullYear() && mein === zeigenZaehler) quoteLiveSetzen(jahr, ampelMonat, qa, q => jahrLiveTeile(live(q), q)); };
  const jl = live(qa);
  const start = j.gesamt.start ? `<p class="hinweis">Stand bis ${standBis(j.gesamt.start.ab)} (Startwerte)</p>` : "";
  const kopf = ["Monat", ...(einOrt() ? ["Ist"] : ["Quote", "HO", "Büro", ["T <br>HO", ' class="t"'], ["T <br>Büro", ' class="t"']]), ["Url", ' class="u"'], "Soll"];
  const erklaerung = `<p class="hinweis">${einOrt() ? "Ist = gearbeitete Stunden." : 'HO und Büro = Stunden im Homeoffice und im Büro. <span class="t">T HO = Tage nur im Homeoffice, T Büro = Tage im Büro (auch mit HO am selben Tag).</span>'} Soll = Arbeitstage laut Abschnitt.</p>`;
  return karteMitTitel("jahr-t", `Jahr ${jahr} – Ist`, `${jahrKopfHtml(jl, qa)}${start}
    ${jahrRasterHtml(jl)}
    ${einOrt() ? "" : jahrBalken(jl)}`, {klasse: "jahr-karte"})
    + karteMitTitel("jahr-monate-t", `Monate ${jahr}`, tabelleHtml(kopf, jahrTabelleZeilen(jl), {klasse: "jahr-tab", label: `Monate ${jahr}`, huelle: "jahr-tbl", nach: erklaerung})
      + exportKnoepfe([["Jahres-PDF", `api/jahr/${jahr}.pdf`]], `Jahresrückblick ${jahr}`)) + verlauf;
}
// Jahr j mit den Live-Werten (Auftrag 14.12.2026, E3b): Summe des Jahres und der laufende Monat (monatNr) mit Quote, HO, Büro und Tagen aus den Karten des
// Dienstes (qa.jahr.karte, qa.karte) und dem Ist plus der laufenden Uhr (laufendeMinuten; nicht vor „ab“). Ohne Uhr und ohne Karten genau j.
function jahrLive(j, qa, monatNr) {
  const ab = j.gesamt.start?.ab, laufend = j.jahr === heute.getFullYear() && !j.monate[monatNr - 1].vor_beginn && (!ab || ab <= zeitHeuteIso());
  const plus = laufend ? laufendeMinuten() : 0;
  return {...quoteLiveSumme(j, qa?.jahr?.karte, plus, "gesamt"), monate: j.monate.map(m => m.monat === monatNr && laufend ? quoteLiveSumme(m, qa?.karte, plus) : m)};
}
// Teile des laufenden Jahres j (aus jahrLive, Antwort der Ampel qa) für den Takt (quoteLiveSetzen): Kopf, Summen, Säulen und Tabelle.
const jahrLiveTeile = (j, qa) => ({kopf: ["#inhalt .jahr-karte .hero", jahrKopfHtml(j, qa), true], raster: ["#inhalt .jahr-karte .raster", jahrRasterHtml(j), true],
  balken: ["#inhalt .jahr-karte .balken", einOrt() ? "" : jahrBalken(j), true], tabelle: ["#inhalt .jahr-tab tbody", jahrTabelleZeilen(j)]});
// Kopf der Jahreskarte (Jahr j, Antwort der Ampel qa): Ring in der Farbe der Ampel (quoteFarbe), „<Jahr> gesamt“ mit Ampel, HO und Büro, Ist-Zeit mit Auffüllung.
const jahrKopfHtml = (j, qa) => quoteKopfHtml(j.gesamt.quote, j.text.quote, quoteFarbe(qa, "jahr", j.rot) === "rot", `<b>${j.jahr} gesamt</b>${quoteAmpelHtml(qa, "jahr")}`, `<span>${einOrt() ? "" : `${j.text.ho} HO · ${j.text.dst} Büro<br>`}Ist-Zeit ${j.text.ist}${auffuellZeile({summe: j.gesamt, text: j.text})}</span>`, "", !einOrt(), j.jahr_prognose?.grenze);
// Summen der Jahreskarte: Tage HO und Büro (mit zwei Orten), Erholungsurlaub und Krank.
const jahrRasterHtml = j => `<div class="raster">${einOrt() ? "" : `<div class="ho"><b>${j.gesamt.ho_tage}</b><span>Tage HO</span></div><div class="ds"><b>${j.gesamt.dst_tage}</b><span>Tage Büro</span></div>`}<div><b>${j.gesamt.urlaub}</b><span>Erholungsurlaub</span></div><div${md("krank")}><b>${j.gesamt.krank}</b><span>Krank</span></div></div>`;
// Zeilen der Jahrestabelle: Monate (jahrMonatsZeilen), Startwerte und Summe; mit Monat ist eine Zeile antippbar und öffnet ihn.
function jahrTabelleZeilen(j) {
  const werte = (s, t, rot) => einOrt() ? `<td>${t.ist}</td>` : `<td class="${rot ? "rot" : ""}">${t.quote}${rot ? '<span class="sr"> über der Grenze</span>' : ""}</td><td>${t.ho}</td><td>${t.dst}</td><td class="t">${s.ho_tage}</td><td class="t">${s.dst_tage}</td>`;
  const zeile = (name, s, t, rot, m) => `<tr class="${m ? "klick" : ""}" ${m ? kl("monatOeffnen", m) : ""}><td>${name}</td>${werte(s, t, rot)}<td class="u">${s.urlaub}</td><td>${s.soll_tage}</td></tr>`;
  return jahrMonatsZeilen(j.monate, zeile) + startZeile(j.gesamt.start) + zeile("<b>Summe</b>", j.gesamt, j.text, j.rot, 0);
}

// Zeilen der Monate der Jahrestabelle: die Monate vor Beginn der Erfassung (sie stehen immer am Jahresanfang) als eine Zeile „Jan–Aug: vor Beginn der
// Erfassung“ ohne Sprung (UX-Prüfung 05.12.2026: sonst acht leere Zeilen), danach je Monat zeile(Kürzel, Summe, Texte, rot, Monat).
function jahrMonatsZeilen(monate, zeile) {
  const kurz = m => m.name.slice(0, 3), vor = monate.filter(m => m.vor_beginn), spalten = einOrt() ? 4 : 8;
  const name = vor.length > 1 ? `${kurz(vor[0])}–${kurz(vor.at(-1))}` : vor.length ? kurz(vor[0]) : "";
  const sammel = vor.length ? `<tr class="vor-beginn"><td colspan="${spalten}">${name}: ${VOR_BEGINN}</td></tr>` : "";
  return sammel + monate.filter(m => !m.vor_beginn).map(m => zeile(kurz(m), m.summe, m.text, m.rot, m.monat)).join("");
}
// Zeile „Startwerte bis TT.MM.JJJJ“ vor der Summe (R6): Die Jahressumme enthält die Startwerte, ohne diese Zeile ginge sie nicht auf.
// Startwerte haben keine Tage und kein Soll, darum „–“ statt Quote, Tagen und Soll; die Tage-Zellen tragen wie die Spalten T HO/T Büro die Klasse t, Url die Klasse u (große Schrift, jahr.css). Ohne Startwerte leer.
function startZeile(st) {
  if (!st) return "";
  const name = `Startwerte bis ${standBis(st.ab)}`, OHNE = "<td>–</td>", OHNE_T = '<td class="t">–</td>';
  return einOrt() ? `<tr class="start-zeile"><td>${name}</td><td>${zeitText(st.ho_min + st.dst_min)}</td><td>${st.urlaub}</td>${OHNE}</tr>`
    : `<tr class="start-zeile"><td colspan="2">${name}</td><td>${zeitText(st.ho_min)}</td><td>${zeitText(st.dst_min)}</td>${OHNE_T}${OHNE_T}<td class="u">${st.urlaub}</td>${OHNE}</tr>`;
}
// Öffnet einen Monat des gewählten Jahres.
function monatOeffnen(m) { monat = m; location.hash = "#/monat/" + jahr + "/" + m; }
