"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Seite „Monatsnachweis“ (funktionen.md 3): Kopf ‹ Monat › wie Tag, Woche und Monat, Schalter „mit Beginn und Ende“, Unterschrift, Vorschau aus GET /api/monatsnachweis/<J>/<M>, PDF und Word.
// Der Monat steht in der Adresse (#/monatsnachweis/J/M, geprüft von zeitParameter); ohne Angabe gilt der aktuelle Monat, in den ersten Tagen
// der Vormonat, solange „Zu tun“ an seinen Nachweis erinnert (nachweisStartMonat).
const NACHWEIS_ZEITEN = "ho_nachweis_zeiten";                     // Schalter je Gerät (Speicher), ab Werk aus
const NACHWEIS_ANGABEN = [["name", "Name"], ["arbeitgeber", "Arbeitgeber"], ["personalnummer", "Personalnummer"]];        // dokument.NACHWEIS_ANGABEN
const NACHWEIS_ORT_DATUM = "Ort, Datum", NACHWEIS_UNTERSCHRIFT = "Unterschrift", NACHWEIS_VORGESETZT = "Vorgesetzter/Vorgesetzte";   // dokument.NACHWEIS_…
const NACHWEIS_DATUM_WAHL = [["", "leer (von Hand)"], ["heute", "heute"], ["letzter", "letzter Arbeitstag"], ["eigen", "eigenes Datum"]];   // db.NACHWEIS_WAHL, dazu „eigen“
const NACHWEIS_TEXT_MAX = 80;
const NACHWEIS_VORMONAT_BIS_TAG = 10;                              // bis zu diesem Tag des Monats öffnet der Nachweis ohne Monat den offenen Vormonat
const NACHWEIS_ERINNERUNG = /^monatsnachweis-(\d{4})-(\d{2})$/;     // Kennung der Erinnerung in „Zu tun“ (zutun._monatsnachweis), trägt den Vormonat
// Summen in Tagen (dokument.NACHWEIS_SUMMEN): nur über 0 und mit eingeschaltetem Modul (gleichnamig); Arbeitsstunden gesamt stehen immer da (Auftrag 29.11.2026).
const NACHWEIS_SUMMEN_TAGE = [["Erholungsurlaub (Tage)", "urlaub"], ["Angesparter Urlaub (Tage)", "angespart"], ["Gleittage", "gleittage"], ["Freizeitausgleich (Tage)", "freizeit"], ["Dienstbefreiung (Tage)", "dienstbefreiung"]];                                         // wie db.NACHWEIS_MAX
// Nur für den angezeigten Nachweis, nicht gemerkt: überschriebener Name (null = aus den Personendaten) und eigenes Datum. Gilt je Monat.
// offen: gemerkte Angaben, deren Speichern noch läuft; der Link trägt sie so lange selbst (Klick direkt nach dem Ändern).
let nachweisEinmal = {monat: "", name: null, datum: "", eigen: false, offen: {}};
// Merkt den Schalter „mit Beginn und Ende“ auf diesem Gerät und zeichnet neu.
function nachweisZeitenSchalten(an) { speicher.s(NACHWEIS_ZEITEN, an ? "1" : ""); zeigen(); }
// Öffnet den gewählten Monat über die Adresse: „JJJJ-MM“ vom Blättern oder „JJJJ-MM-TT“ vom Datumsfeld im Kopf.
function nachweisMonatWaehlen(w) { if (w) location.hash = `#/monatsnachweis/${+w.slice(0, 4)}/${+w.slice(5, 7)}`; }
// Nachbarmonat „JJJJ-MM“ von Jahr j und Monat m um r Monate (über den Jahreswechsel).
function nachweisNachbar(j, m, r) { const d = new Date(j, m - 1 + r, 1, 12); return `${d.getFullYear()}-${pad(d.getMonth() + 1)}`; }
// Aktionen des Kopfs ‹ Titel › für den Monat j/m (kopfHtml): Blättern und Datumsfeld öffnen einen Monat über die Adresse, „Heute“ den aktuellen.
const nachweisKopfAktionen = (j, m) => ({blaettern: r => kl("nachweisMonatWaehlen", nachweisNachbar(j, m, r)), heute: "nachweisHeute", datum: "nachweisMonatWaehlen"});
// „Heute“: aktueller Monat ausdrücklich in der Adresse (ohne Monat öffnet die Seite in den ersten Tagen den Vormonat); steht er schon da, nur neu zeichnen.
function nachweisHeute() {
  const ziel = "#/monatsnachweis/" + heute.getFullYear() + "/" + (heute.getMonth() + 1);
  if (location.hash === ziel) zeigen(); else location.hash = ziel;
}
// Startdatum der Seite ohne Monat in der Adresse: bis NACHWEIS_VORMONAT_BIS_TAG der Erste des Monats aus der sichtbaren Erinnerung in „Zu tun“
// (dieselbe Regel wie dort, abgehakt oder später zählt nicht), sonst heute. Zu tun aus oder nicht erreichbar: heute.
async function nachweisStartMonat() {
  const heuteIso = zeitHeuteIso();
  if (+heuteIso.slice(8) > NACHWEIS_VORMONAT_BIS_TAG) return heuteIso;
  const offen = zutunSichtbar(await zutunLaden()).map(e => NACHWEIS_ERINNERUNG.exec(e.id)).find(Boolean);
  return offen ? [offen[1], offen[2], "01"].join("-") : heuteIso;
}
// Abfrage für Vorschau und Dateien: nur was für diesen Nachweis gilt (Name, eigenes Datum); leer ohne solche Angaben.
function nachweisAbfrage() {
  const q = new URLSearchParams();
  if (nachweisEinmal.name !== null) q.set("name", nachweisEinmal.name);
  if (nachweisEinmal.eigen) q.set("datum", nachweisEinmal.datum);    // eigenes Datum noch leer: Linie zum Ausfüllen
  for (const [k, v] of Object.entries(nachweisEinmal.offen)) if (!q.has(k)) q.set(k, v);
  const text = q.toString();
  return text ? "?" + text : "";
}
// Setzt die Abfrage der Links PDF und Word sofort (vor dem Neuzeichnen): Ein Klick direkt nach dem Tippen nimmt die Eingabe schon mit.
function nachweisLinksSetzen() {
  for (const a of document.querySelectorAll('a.btn[href^="api/monatsnachweis/"]')) a.setAttribute("href", a.getAttribute("href").split("?")[0] + nachweisAbfrage());
}
// Ein Feld der Karte „Unterschrift“ geändert: Name und eigenes Datum nur für diesen Nachweis, Ort, Datumswahl und zweite Unterschrift
// gemerkt in den Personendaten (alle Geräte). Danach neu zeichnen, der Fokus bleibt im Feld; bei einem Fehler bleibt die Eingabe stehen.
async function nachweisUnterschrift(wert, e) {
  const feld = e.dataset.feld;
  if (feld === "name" || feld === "eigen" || (feld === "datum" && wert === "eigen")) {
    if (feld === "name") nachweisEinmal.name = wert;
    else if (feld === "eigen") nachweisEinmal.datum = wert;
    else nachweisEinmal.eigen = true;
    nachweisLinksSetzen();
  } else {
    const neu = feld === "zweite" ? (wert ? "1" : "") : wert;
    if (feld === "datum") nachweisEinmal.eigen = false;
    nachweisEinmal.offen[feld] = neu;
    nachweisLinksSetzen();
    try { await api("PUT", "/nachweiskopf", {[feld]: neu}); }
    catch (x) { formFehler($("#mn-u-fehler"), x.message, {feld: e}); return; }
    delete nachweisEinmal.offen[feld];
    nachweisLinksSetzen();
  }
  await zeigen();
  document.getElementById(e.id)?.focus();
}
// Karte „Unterschrift“: Ort, Datum (leer, heute, letzter Arbeitstag, eigenes), Name in Druckbuchstaben, auf Wunsch Vorgesetzter/Vorgesetzte.
function nachweisUnterschriftKarte(kopf) {
  const wahl = nachweisEinmal.eigen ? "eigen" : kopf.datum || "", zweite = kopf.zweite === "1";
  const text = (id, feld, name, wert, hilfe, auto = "off") => `<label for="${id}">${name}</label><input type="text" id="${id}" data-feld="${feld}" data-wechsel="nachweisUnterschrift" maxlength="${NACHWEIS_TEXT_MAX}" autocomplete="${auto}" value="${esc(wert)}"${hilfe ? ` aria-describedby="${id}-h"` : ""}>${hilfe ? `<p class="hinweis" id="${id}-h">${hilfe}</p>` : ""}`;
  return `<section class="card keindruck" aria-labelledby="mn-u-titel"><h2 id="mn-u-titel">Unterschrift</h2>
    ${text("mn-u-ort", "ort", "Ort", kopf.ort || "", "steht vor dem Datum; gemerkt für alle Nachweise", "address-level2")}
    <label for="mn-u-datum">Datum</label><select id="mn-u-datum" data-feld="datum" data-wechsel="nachweisUnterschrift">${NACHWEIS_DATUM_WAHL.map(([w, n]) => `<option value="${w}"${w === wahl ? " selected" : ""}>${n}</option>`).join("")}</select>
    ${wahl === "eigen" ? `<label for="mn-u-eigen">Eigenes Datum</label><input type="date" id="mn-u-eigen" data-feld="eigen" data-wechsel="nachweisUnterschrift" min="1970-01-01" max="2200-12-31" value="${esc(nachweisEinmal.datum)}" aria-describedby="mn-u-eigen-h"><p class="hinweis" id="mn-u-eigen-h">nur für diesen Nachweis</p>` : ""}
    ${text("mn-u-name", "name", "Name unter der Unterschrift", nachweisEinmal.name ?? kopf.name ?? "", "nur für diesen Nachweis; steht in Großbuchstaben unter der Linie", "name")}
    <div class="zeile"><span><span id="mn-u-zweite-n">Zweite Unterschrift</span><br><small id="mn-u-zweite-h">für ${NACHWEIS_VORGESETZT}</small></span>
      <input type="checkbox" id="mn-u-zweite" data-feld="zweite" data-wechsel="nachweisUnterschrift" aria-labelledby="mn-u-zweite-n" aria-describedby="mn-u-zweite-h"${zweite ? " checked" : ""}></div>
    ${zweite ? text("mn-u-vorgesetzt", "vorgesetzt", `Name ${NACHWEIS_VORGESETZT}`, kopf.vorgesetzt || "", "darf leer bleiben") : ""}
    <div id="mn-u-fehler"></div></section>`;
}
// Karte oben: Schalter, Knöpfe PDF und Word (nach den Modulen), Hinweis bei leerem Kopf.
function nachweisWahl(j, m, mz, kopfLeer) {
  const pfad = `api/monatsnachweis/${j}/${m}${mz ? "/mit-zeiten" : ""}`, titel = `Monatsnachweis ${MONATE[m - 1]} ${j}`, q = nachweisAbfrage();
  const knoepfe = [["PDF", "pdf", "ex_pdf"], ["Word", "docx", "ex_office"]].filter(([, , mod]) => modulAn(mod));
  return `<section class="card keindruck" aria-labelledby="mn-titel"><h2 id="mn-titel">Monatsnachweis</h2>
    <div class="zeile"><span><span id="mn-zeiten-n">mit Beginn und Ende</span><br><small id="mn-zeiten-h">nimmt Kommen, Gehen und Pause dazu</small></span>
      <input type="checkbox" id="mn-zeiten" aria-labelledby="mn-zeiten-n" aria-describedby="mn-zeiten-h" data-wechsel="nachweisZeitenSchalten"${mz ? " checked" : ""}></div>
    ${kopfLeer ? `<p class="hinweis">Name, Arbeitgeber und Personalnummer trägst du unter <a href="#/einstellungen/person">${esc(weg("einstellungen", "person"))}</a> ein.</p>` : ""}
    ${knoepfe.length ? `<div class="knoepfe">${knoepfe.map(([n, e], i) => `<a class="btn${i ? "" : " prim"}" href="${esc(`${pfad}.${e}${q}`)}" aria-label="${esc(`${titel} als ${n}`)}">${n}</a>`).join("")}</div>` : ""}</section>`;
}
// Unterschriften der Vorschau wie im Dokument: Ort und Datum, Unterschrift mit Name, auf Wunsch Vorgesetzter/Vorgesetzte; Texte maskiert.
function nachweisUnterschriften(u) {
  const spalte = (oben, klein, name) => `<div class="nu-spalte"><span class="nu-wert">${esc(oben)}</span><small>${klein}</small><b>${esc(name)}</b></div>`;
  return `<div class="nachweis-unterschrift${u.zweite ? " drei" : ""}" role="group" aria-label="Unterschrift">${spalte(u.ort_datum, NACHWEIS_ORT_DATUM, "")}${spalte("", NACHWEIS_UNTERSCHRIFT, u.name)}${u.zweite ? spalte("", NACHWEIS_VORGESETZT, u.vorgesetzt) : ""}</div>`;
}
// Vorschau wie das Dokument: Titel, Kopf, alle Tage (frei = grau), Summen (nur zutreffende) und Unterschrift. Texte vom Server alle maskiert.
function nachweisVorschau(n, mz) {
  const spalten = mz ? ["Tag", "Kommen", "Gehen", "Pause", "Stunden", "Anmerkung"] : ["Tag", "Stunden", "Anmerkung"];   // dokument.NACHWEIS_SPALTEN(_ZEITEN)
  const zeile = (t, name, z) => `<tr${t.frei ? ' class="frei"' : ""}><td>${name}</td>${mz ? `<td>${esc(z.kommen)}</td><td class="geh">${esc(z.gehen)}</td><td>${esc(z.pause)}</td>` : ""}<td>${esc(z.stunden)}</td><td class="anm">${esc(z.anmerkung)}</td></tr>`;
  // mit Beginn und Ende: je Block eine Zeile, das Datum nur in der ersten (dokument._nachweis_zeilen)
  const tag = t => mz && t.bloecke?.length ? t.bloecke.map((b, i) => zeile(t, i ? "" : `${+t.tag}. ${esc(t.wt)}`, b)).join("") : zeile(t, `${+t.tag}. ${esc(t.wt)}`, t);
  const s = n.summe, summen = [["Arbeitsstunden gesamt", s.stunden], ...NACHWEIS_SUMMEN_TAGE.filter(([, k]) => s[k] > 0 && modulAn(k)).map(([t, k]) => [t, s[k]]),
    ...(s.befreit_min > 0 && modulAn("dienstbefreiung") ? [["Dienstbefreiung stundenweise (Stunden)", s.befreit]] : [])];   // wie dokument.NACHWEIS_SUMMEN
  const tabelle = (name, kopf, zeilen, extra = "") => tabelleHtml(kopf.map(k => [k, k === "Anmerkung" || k === "Wert" ? ' class="anm"' : ""]), zeilen, {klasse: "nachweis" + extra, label: esc(name)});
  return `<section class="card" aria-labelledby="mn-vorschau"><h2 id="mn-vorschau">Vorschau</h2>
    <h3 class="nachweis-titel">Monatsnachweis ${MONATE[n.monat - 1]} ${n.jahr}</h3><p class="nachweis-datum">Erstellt am ${pad(heute.getDate())}.${pad(heute.getMonth() + 1)}.${heute.getFullYear()}</p>
    ${tabelle("Angaben", ["Angabe", "Wert"], NACHWEIS_ANGABEN.map(([k, t]) => `<tr><td>${t}</td><td class="anm">${esc(n.kopf[k])}</td></tr>`).join(""))}
    ${tabelle(`Tage ${MONATE[n.monat - 1]} ${n.jahr}`, spalten, n.tage.map(tag).join(""), mz ? " mit-zeiten" : "")}
    ${tabelle("Summen", ["Summe", "Wert"], summen.map(([t, w]) => `<tr><td>${t}</td><td class="anm">${esc(w)}</td></tr>`).join(""))}
    ${nachweisUnterschriften(n.unterschrift)}</section>`;
}
// Seite „Monatsnachweis“: Monat aus der Adresse (ohne Angabe nachweisStartMonat); ohne Eintrag im Monat der Leerzustand mit dem Weg zum Eintragen.
async function seiteMonatsnachweis() {
  const teile = hashTeile(), von = zeitParameter(teile, teile.length > 1 ? zeitHeuteIso() : await nachweisStartMonat()).von, j = +von.slice(0, 4), m = +von.slice(5, 7), mz = speicher.l(NACHWEIS_ZEITEN, "") === "1";
  if (nachweisEinmal.monat !== `${j}-${m}`) nachweisEinmal = {monat: `${j}-${m}`, name: null, datum: "", eigen: false, offen: {}};
  const [{monate}, n, kopf] = await Promise.all([api("GET", "/zeitraeume"), api("GET", `/monatsnachweis/${j}/${m}${nachweisAbfrage()}`), api("GET", "/nachweiskopf")]);
  const wahl = kopfHtml("monat", `${MONATE[m - 1]} ${j}`, "mn-kal", `${j}-${pad(m)}-01`, nachweisKopfAktionen(j, m)) + nachweisWahl(j, m, mz, NACHWEIS_ANGABEN.every(([k]) => !kopf[k]));
  if (!monate.includes(`${j}-${pad(m)}`)) return wahl + `<section class="card">${leerHtml("Noch keine Einträge in diesem Monat.")}<div class="knoepfe"><a class="btn prim" href="#/monat/${j}/${m}">Tag eintragen</a></div></section>`;
  return wahl + nachweisUnterschriftKarte(kopf) + nachweisVorschau(n, mz);
}
