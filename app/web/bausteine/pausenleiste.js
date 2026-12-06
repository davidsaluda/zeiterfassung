"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// ---- Pausen sichtbar (Entscheidung des Entwicklers 05.12.2026): Leiste des Tages und Hinweis der laufenden Uhr. Beides zeichnet nur, was der Dienst
// rechnet (Feld „pausen“ von GET /woche für die Seite Tag, „pflichtpause“ von GET /api/stempel; stempel.pausenleiste, stempel._pflicht_stufen), keine zweite Rechnung.
const PL_PROZENT = 100, PL_STELLEN = 100;                           // Lage in Prozent, auf zwei Nachkommastellen
const PL_KLASSE = {ho: "ho", dst: "ds", pflicht: "pflicht", kapp: "kapp", luecke: "luecke"};
const PL_NAME = {ho: "Homeoffice", ds: "Büro", luecke: "Lücke", pflicht: "Pflichtpause", kapp: "Kappzeit"};
const PL_TITEL = "Pausen und Kappzeit";
// Lage der Minute x (Achse des Tages) in Prozent der Leiste p, auf zwei Stellen gerundet.
const plProzent = (p, x) => Math.round((Number(x) - p.von) * PL_PROZENT * PL_STELLEN / (p.bis - p.von)) / PL_STELLEN;
// Ein Teil der Leiste von a bis b mit den Klassen k (Breite aus den gerundeten Kanten, damit Teile lückenlos aneinanderstoßen).
function plTeil(p, a, b, k) {
  const links = plProzent(p, a), breite = Math.round((plProzent(p, b) - links) * PL_STELLEN) / PL_STELLEN;
  return `<i class="pl-t ${k}" data-stil="left:${links}%;width:${breite}%"></i>`;
}
// Klassen eines Teils: Ort, Kappzeit oder Lücke; die abgezogene Pflichtpause gestreift in der Farbe ihres Eintrags.
const plKlassen = (art, k) => k === "pflicht" ? `pflicht ${PL_KLASSE[art] || "ho"}` : PL_KLASSE[k] || "ho";
// Leiste des Tages aus p (Feld „pausen“): Teile, Stundenmarken, Legende der vorkommenden Arten und die Aufschlüsselung als Text (die Textalternative;
// Leiste, Marken und Legende sind für Screenreader verborgen). Ohne p oder ohne Spanne leer.
function pausenleisteHtml(p) {
  if (!p || !(p.bis > p.von)) return "";
  const luecken = (p.luecken || []).map(([a, b]) => plTeil(p, a, b, PL_KLASSE.luecke));
  const stuecke = (p.bloecke || []).flatMap(b => (b.stuecke || []).map(([a, c, k]) => plTeil(p, a, c, plKlassen(b.art, k))));
  const arten = [...new Set([...(p.bloecke || []).flatMap(b => (b.stuecke || []).map(([, , k]) => PL_KLASSE[k] || "ho")), ...(luecken.length ? [PL_KLASSE.luecke] : [])])];
  const marken = (p.marken || []).map(([x, t]) => `<span data-stil="left:${plProzent(p, x)}%">${esc(t)}</span>`).join("");
  const legende = arten.map(a => `<li><i class="pl-t ${a}"></i>${PL_NAME[a]}</li>`).join("");
  return `<figure class="pl" aria-label="${PL_TITEL}"><div class="pl-leiste" aria-hidden="true">${luecken.join("")}${stuecke.join("")}</div>
    <div class="pl-marken" aria-hidden="true">${marken}</div><ul class="pl-legende" aria-hidden="true">${legende}</ul>
    <figcaption class="pl-text">${esc(p.text || "")}</figcaption></figure>`;
}
// ---- Hinweis der laufenden Uhr: „Noch 00:42 bis zum Abzug von 30 min Pflichtpause“, nach der Schwelle „30 min werden abgezogen, außer du machst Pause“.
// Genannt wird der Abzug (nach Lücken und Pausen von Hand), nicht die Regel; die Regel steht in Einstellungen und auf der Seite Tag.
const PP_VOR = "Noch {noch} bis zum Abzug von {insgesamt}{abzug} min Pflichtpause";
const PP_INSGESAMT = "insgesamt ";                                  // abzug je Stufe ist die Summe; nach einer erreichten Stufe sonst als Zusatz gelesen
const PP_NACH = "{abzug} min werden abgezogen, außer du machst Pause";
let ppStufe;                                                         // zuletzt gesehener Stand der Stufen; ändert er sich, sagt der Screenreader es an
// Stufen der laufenden Uhr mit Rest in Sekunden bis zur Schwelle (echte Minuten ab Beginn gegen die Dauer seit dem Beginn, nicht gegen die Geräte-Uhr):
// {vorbei: letzte erreichte Stufe, naechste: erste noch nicht erreichte}; ohne Uhr oder Stufen null, ebenso seit einem früheren Tag (keine Pause mehr möglich).
function pflichtStand() {
  const d = stempelDaten;
  if (!d?.laeuft || !d.pflichtpause?.length || stempelFrueher()) return null;
  const mit = d.pflichtpause.filter(x => x.min != null).map(x => ({...x, rest: x.min * 60 - stempelSekunden()}));
  return {vorbei: mit.filter(x => x.rest <= 0).pop() || null, naechste: mit.find(x => x.rest > 0) || null};
}
// Text des Hinweises (beide Teile, wenn eine Stufe erreicht und die nächste noch offen ist); leer ohne Stufen.
function pflichtHinweisText() {
  const s = pflichtStand();
  if (!s) return "";
  const nach = s.vorbei && PP_NACH.replace("{abzug}", s.vorbei.abzug);
  const vor = s.naechste && PP_VOR.replace("{noch}", hhmm(Math.ceil(s.naechste.rest / 60))).replace("{insgesamt}", s.vorbei ? PP_INSGESAMT : "")
    .replace("{abzug}", s.naechste.abzug);
  return [nach, vor].filter(Boolean).join(" · ");
}
// Hinweis als HTML für die Karte Heute und das Blatt der Uhr (vor dem Text trenner, z. B. „<br>“); leer ohne Hinweis.
function pflichtHinweisHtml(trenner = "") {
  const text = pflichtHinweisText();
  return text ? `${trenner}<small class="pp-hinweis">${esc(text)}</small>` : "";
}
// Schreibt den Hinweis im Takt der Uhr neu, nur wenn sich der Text ändert (höchstens einmal je Minute, ohne aria-live). Erreicht die Uhr eine Schwelle,
// sagt eine eigene höfliche Statuszeile den neuen Stand einmal an (nicht jede Minute).
function pflichtHinweisLaufend() {
  const text = pflichtHinweisText(), s = pflichtStand(), stufe = s ? `${s.vorbei?.ab}|${s.naechste?.ab}` : "";
  document.querySelectorAll(".pp-hinweis").forEach(e => { if (e.textContent !== text) e.textContent = text; });
  const ansage = pflichtAnsage();                                     // leer angelegt vor der ersten Ansage, sonst überhört der Screenreader sie
  if (ansage && ppStufe !== undefined && stufe !== ppStufe && s?.vorbei) ansage.textContent = PP_NACH.replace("{abzug}", s.vorbei.abzug);
  if (ansage && !s) ansage.textContent = "";                         // nach Gehen oder Stopp kein veralteter Satz beim Durchlesen
  ppStufe = stufe;
}
// Unsichtbare Statuszeile (role="status", höflich) am Ende der Seite für die Ansage an der Schwelle; ohne Stufen keine.
function pflichtAnsage() {
  let a = $("#pp-ansage");
  if (!a && pflichtStand()) { a = document.createElement("p"); a.id = "pp-ansage"; a.className = "sr"; a.setAttribute("role", "status"); document.body.append(a); }
  return a;
}
