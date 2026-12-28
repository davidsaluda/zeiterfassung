"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Planen-Blatt mit Monats-Raster für „Urlaub planen“ (Seite Urlaub) und „Krank eintragen“ (Seite Krank); als Baustein, weil beide Seiten es öffnen.
// ---- Urlaubsplanung (M3): Blatt mit Monats-Raster. Erster Tipp = erster Tag, zweiter = letzter (davor getippt: getauscht). Geplante Tage sind normale Tageseinträge.
let planNeuOffen = false, planArt = "urlaub", planAttest = "", planAngespart = 0, planTimer = 0, planVon = "", planBis = "", planMonat = "", planFamilie = false, planMonate = {}, planWahlOffen = false, planWahlJahr = 0;
const PLAN_WT = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"];
const PLAN_MONAT_SPALTEN = 3;                                                          // Monatswahl: 4 Reihen à 3 Monate, Pfeil hoch/runter springt eine Reihe
const PLAN_SCHRITT = {ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7};        // Pfeiltasten im Raster: ein Tag, eine Woche
// Dasselbe Blatt als „Krank eintragen“ (Seite Krank): Art und Tage voraus wie planung.KRANK_ART und planung.KRANK_VORAUS
const PLAN_KRANK = "krank", KRANK_VORAUS = 7;
const KRANK_SCHON_ATTEST = "Das Attest für schon eingetragene Kranktage trägst du am Tag ein.";   // das Attest-Feld des Blatts wirkt nur auf neue Kranktage
const KRANK_HINWEIS = "Tage mit Arbeitszeit, Urlaub oder „Krank im Dienst“ und die Tage der laufenden Uhr bleiben, wie sie sind. Das Attest gilt für die ganze Phase.";
// Datum als TT.MM. (ohne Jahr).
const planDatum = d => `${d.slice(8)}.${d.slice(5, 7)}.`;
// Zeitraum als Text (ein Tag oder „von–bis“, ohne Leerzeichen wie auf der Seite Krank).
const planBereich = z => z.von === z.bis ? de(z.von) : `${planDatum(z.von)}–${de(z.bis)}`;
// Heutiges Datum als JJJJ-MM-TT in Ortszeit.
const planHeute = () => datumZuIso(wanduhr());   // frisch gelesen, nicht der Merker heute: das Blatt öffnet im Monat von jetzt, auch direkt nach einem Tageswechsel
// Datum n Tage nach iso (JJJJ-MM-TT).
const planTagPlus = (iso, n) => new Date(Date.parse(iso) + n * 864e5).toISOString().slice(0, 10);
// Gesperrter Tag im Raster: beim Planen vergangene Tage, bei Krank Tage nach heute + KRANK_VORAUS (der Server prüft dasselbe).
const planGesperrt = (iso, heute) => planArt === PLAN_KRANK ? iso > planTagPlus(heute, KRANK_VORAUS) : iso < heute;
// Weg und Inhalt der Anfrage: Krank (POST /api/krank[/vorschau]) oder Planung (POST /api/planung[/vorschau]).
const planAnfrage = vorschau => planArt === PLAN_KRANK
  ? [`/krank${vorschau ? "/vorschau" : ""}`, {von: planVon, bis: planBis || planVon, attest: vorschau ? "" : planAttest}]
  : [`/planung${vorschau ? "/vorschau" : ""}`, {art: planArt, von: planVon, bis: planBis || planVon, angespart: planAngespart}];
// Feld Attest-Datum im Blatt „Krank eintragen“ (optional, wie am Tag).
const planAttestHtml = () => `<div class="reihe pl-attest"><div><label for="pl-attest">Attest abgegeben am <small>(optional, gilt für die ganze Phase)</small></label><input id="pl-attest" type="date" min="1970-01-01" max="2200-12-31" value="${esc(planAttest)}"></div></div>`;
// Planbare Arten wie planung.PLAN_ARTEN, ohne abgeschaltete Module; „Kind krank“ ist nicht planbar (R5), Familientage nur, wenn sie aktiv sind.
const planArten = familie => [["urlaub", "Erholungsurlaub"], ["angespart", "Angesparter Urlaub"], ["gleittag", "Gleittag"], ["sonderurlaub_tag", "Sonderurlaub"]]
  .concat(familie ? [["familientag", "Familientag"]] : []).filter(a => artAn(a[0]));
// Zahl der Arbeitstage laut Kalender im Zeitraum aus den Tageszeilen von GET /api/monat (tagessoll_zeit, auch vor dem Erfassungsbeginn;
// nur Anzeige; gezählt wird beim Eintragen vom Server).
const planArbeitstage = (tage, von, bis) => tage.filter(t => t.tagessoll_zeit && t.datum >= von && t.datum <= (bis || von)).length;
// Merkt einen Tipp im Raster: der erste setzt den ersten Tag, der zweite den letzten, der dritte beginnt neu.
function planTipp(iso) {
  if (!planVon || planBis) { planVon = iso; planBis = ""; }
  else if (iso < planVon) { planBis = planVon; planVon = iso; }
  else planBis = iso;
}
// Feiertag oder eigener freier Tag im Planen-Blatt (P10), dieselbe Regel wie istFeiertag in monat.js: „frei“ statt „kein Soll“,
// weil in Elternzeit oder an freien Teilzeit-Tagen auch der Faschingsdienstag kein Soll hat, aber kein freier Tag ist.
const planFeiertag = t => !!t.feiertag && t.frei;
const PLAN_FEIERTAG_LEGENDE = '<span><i class="p feiertag" aria-hidden="true"></i>Feiertag oder freier Tag</span>';
// Je vorkommender Art ein Eintrag mit Punkt und Namen, weil die Farbe allein im Raster nichts erklärt (Reihenfolge wie ARTEN).
const planArtLegende = tage => Object.keys(ARTEN).filter(a => a && tage.some(t => t.art === a)).map(a => `<span><i class="p a-${a}" aria-hidden="true"></i>${ARTEN[a]}</span>`);
// Legende unter dem Raster: Arten, Feiertage und alte Tage, die nicht zählen (Baustein alterTagLegende); leer ohne alles.
const planLegende = tage => { const l = [...planArtLegende(tage), ...(tage.some(planFeiertag) ? [PLAN_FEIERTAG_LEGENDE] : []), ...alterTagLegende(tage)]; return l.length ? `<div class="legende">${l.join("")}</div>` : ""; };
// Monats-Raster des Blatts (Mo zuerst): je Tag ein Knopf mit Art-Punkt, Feiertage gestrichelt mit Namen im title. Feiertag, Art und gewählte Enden stehen in der Ansage;
// gesperrte Tage (planGesperrt: beim Planen vergangene, bei Krank Tage nach heute + KRANK_VORAUS) sind nicht wählbar, nur ein Tag ist mit Tab erreichbar (im Raster wandert der Fokus mit den Pfeiltasten).
function planRaster(m) {
  const bis = planBis || planVon, heute = planHeute();
  const fokus = m.tage.find(t => t.datum === planVon)?.datum || m.tage.find(t => t.datum >= heute)?.datum || m.tage[0].datum;
  const vorne = (new Date(Date.UTC(m.jahr, m.monat - 1, 1)).getUTCDay() + 6) % 7;
  const zellen = [...Array(vorne).fill('<span role="gridcell"></span>'), ...m.tage.map(t => {
    const alt = alterTagHinweis(t), ende = t.datum === planVon || t.datum === bis, drin = !!planVon && t.datum >= planVon && t.datum <= bis;
    const ansage = [`${t.wt} ${de(t.datum)}`, t.feiertag, ARTEN[t.art], alt, t.datum === planVon ? "erster Tag" : "", planBis && planBis !== planVon && t.datum === planBis ? "letzter Tag" : ""].filter(Boolean).join(", ");
    const klasse = [t.tagessoll_zeit ? "" : "frei", planFeiertag(t) ? "feiertag" : "", alt ? "kein-werktag" : "", drin ? "im-zeitraum" : "", ende ? "gewaehlt" : ""].filter(Boolean).join(" ");
    return `<span role="gridcell"><button type="button" class="${klasse}" data-tag="${t.datum}"${planFeiertag(t) ? ` title="${esc(t.feiertag)}"` : ""} aria-pressed="${ende}" aria-label="${esc(ansage)}" tabindex="${t.datum === fokus ? 0 : -1}"${planGesperrt(t.datum, heute) ? " disabled" : ""}>${t.tag}${t.art ? `<i class="p a-${esc(t.art)}"></i>` : ""}${alt ? `<small aria-hidden="true">${ALTER_TAG_ZEICHEN}</small>` : ""}</button></span>`;
  })];
  const zeilen = [];
  for (let i = 0; i < zellen.length; i += PLAN_WT.length) zeilen.push(`<div role="row">${zellen.slice(i, i + PLAN_WT.length).join("")}</div>`);
  return `<div class="plan-raster" role="grid" aria-label="${MONATE[m.monat - 1]} ${m.jahr}"><div role="row" class="plan-kopf">${PLAN_WT.map(w => `<span role="columnheader">${w}</span>`).join("")}</div>${zeilen.join("")}</div>${planLegende(m.tage)}`;
}
// Pfeiltasten im Raster: Fokus einen Tag oder eine Woche weiter; am Monatsrand und vor gesperrten Tagen bleibt er stehen. Enter wählt (Knopf).
function planTaste(e) {
  const schritt = PLAN_SCHRITT[e.key]; if (!schritt) return;
  const knoepfe = [...e.currentTarget.querySelectorAll("button[data-tag]")], i = knoepfe.indexOf(document.activeElement), ziel = knoepfe[i + schritt];
  e.preventDefault();
  if (i < 0 || !ziel || ziel.disabled) return;
  knoepfe[i].tabIndex = -1; ziel.tabIndex = 0; ziel.focus();
}
// Lädt einen Monat (GET /api/monat) einmal je geöffnetem Blatt.
async function planMonatLaden(jm) { return (planMonate[jm] ||= await api("GET", `/monat/${+jm.slice(0, 4)}/${+jm.slice(5, 7)}`)); }
// Zahl der Arbeitstage im Zeitraum über alle Monate von „von“ bis „bis“ (auch über den Jahreswechsel).
async function planArbeitstageLaden(von, bis) {
  const monate = [];
  for (let d = new Date(von.slice(0, 7) + "-01T00:00:00Z"); d.toISOString().slice(0, 7) <= bis.slice(0, 7); d.setUTCMonth(d.getUTCMonth() + 1)) monate.push(d.toISOString().slice(0, 7));
  const alle = (await Promise.all(monate.map(planMonatLaden))).flatMap(m => m.tage);
  return planArbeitstage(alle, von, bis);
}
// Satz unter dem Raster: was gewählt ist und was als Nächstes zu tun ist.
const planWahlText = () => !planVon ? "Tippe auf den ersten Tag." : planBis && planBis !== planVon ? `${de(planVon)} bis ${de(planBis)}` : `${de(planVon)}. Tippe auf den letzten Tag oder trage nur diesen Tag ein.`;
// Öffnet das Blatt im Monat des ersten gewählten Tages, sonst im laufenden Monat: krank === true „Krank eintragen“, sonst „Urlaub planen“
// (aus onclick kommt ein Ereignis). Wechselt das Blatt die Art, beginnt die Auswahl neu: vergangene Kranktage taugen nicht als Urlaub.
function planBlattOeffnen(krank) {
  const art = krank === true ? PLAN_KRANK : planArt === PLAN_KRANK ? "urlaub" : planArt;
  if ((art === PLAN_KRANK) !== (planArt === PLAN_KRANK)) { planVon = planBis = planAttest = ""; planAngespart = 0; }
  planArt = art; planMonate = {}; planWahlOffen = false; planMonat = (planVon || planHeute()).slice(0, 7); return planBlattZeichnen();
}
// Blättert im Blatt einen Monat vor oder zurück.
function planMonatWechseln(r) {
  const d = new Date(Date.UTC(+planMonat.slice(0, 4), +planMonat.slice(5, 7) - 1 + r, 1));
  planMonat = d.toISOString().slice(0, 7); planWahlJahr = d.getUTCFullYear(); planBlattZeichnen();
}
// Monatswahl unter dem Titel: Jahr mit ‹ › und die 12 Monate; vergangene Monate beim Planen und Monate nach heute + KRANK_VORAUS bei Krank sind gesperrt
// (planGesperrt für alle Tage des Monats). Der gezeigte Monat ist gedrückt.
function planMonateHtml() {
  if (!planWahlOffen) return "";
  return `<div id="pl-monate" class="plan-monate" role="group" aria-label="Monat wählen"><div class="plan-jahr"><button type="button" id="pl-jahr-zurueck" aria-label="Vorheriges Jahr">‹</button><b aria-live="polite">${esc(planWahlJahr)}</b><button type="button" id="pl-jahr-vor" aria-label="Nächstes Jahr">›</button></div><div class="plan-monate-raster">${planMonateKnoepfeHtml()}</div></div>`;
}
// Die 12 Monatsknöpfe der Monatswahl im Jahr planWahlJahr.
function planMonateKnoepfeHtml() {
  const heute = planHeute(), jahrZahl = planWahlJahr, ersterTag = n => jahrZahl + "-" + (n < 10 ? "0" : "") + n + "-01";
  return MONATE.map((name, i) => {
    const von = ersterTag(i + 1), bis = planTagPlus(i < 11 ? ersterTag(i + 2) : (jahrZahl + 1) + "-01-01", -1), jm = von.slice(0, 7);
    const gesperrt = planGesperrt(von, heute) && planGesperrt(bis, heute);
    return `<button type="button" data-monat="${esc(jm)}" aria-pressed="${esc(jm === planMonat)}" aria-label="${esc(name)} ${esc(jahrZahl)}"${gesperrt ? " disabled" : ""}>${esc(name.slice(0, 3))}</button>`;
  }).join("");
}
// Öffnet oder schließt die Monatswahl (Tipp auf den Titel); beim Öffnen steht sie im Jahr des gezeigten Monats, der Fokus geht auf diesen Monat.
function planMonateUmschalten() {
  planWahlOffen = !planWahlOffen; planNeuOffen = planWahlOffen; planWahlJahr = +planMonat.slice(0, 4); planBlattZeichnen();
}
// Wählt einen Monat der Monatswahl, schließt sie und gibt den Fokus dem Titel zurück; Auswahl und Eingaben des Blatts bleiben.
function planMonatWaehlen(jm) { planMonat = jm; planWahlOffen = false; planBlattZeichnen().then(() => $("#pl-titel")?.focus({preventScroll: true})); }
// Verdrahtet Titel und Monatswahl: Klick, Pfeiltasten (Monat ±1, Reihe ±3), Escape schließt nur die Wahl und nicht das Blatt.
function planMonateWachen() {
  $("#pl-titel").onclick = planMonateUmschalten;
  const box = $("#pl-monate"); if (!box) return;
  box.onclick = e => {
    const b = e.target.closest("button"); if (!b || b.disabled) return;
    if (b.dataset.monat) planMonatWaehlen(b.dataset.monat);
    else { planWahlJahr += b.id === "pl-jahr-vor" ? 1 : -1; planBlattZeichnen(); }
  };
  box.onkeydown = e => {
    if (e.key === "Escape") { e.stopPropagation(); planWahlOffen = false; planBlattZeichnen().then(() => $("#pl-titel")?.focus({preventScroll: true})); return; }
    const schritt = {ArrowLeft: -1, ArrowRight: 1, ArrowUp: -PLAN_MONAT_SPALTEN, ArrowDown: PLAN_MONAT_SPALTEN}[e.key]; if (!schritt) return;
    const knoepfe = [...box.querySelectorAll("button[data-monat]")], i = knoepfe.indexOf(document.activeElement), ziel = knoepfe[i + schritt];
    e.preventDefault(); if (i >= 0 && ziel && !ziel.disabled) ziel.focus();
  };
}
// Zeichnet das Blatt (nach Tipp, Monatswechsel, Art) und gibt den Fokus dem Tag zurück, der ihn hatte.
async function planBlattZeichnen() {
  const fokus = document.activeElement?.dataset?.tag, fokusId = document.activeElement?.id;
  let m;
  try { m = await planMonatLaden(planMonat); } catch (e) { toastFehler(e.message); return; }
  const krank = planArt === PLAN_KRANK, arten = krank ? [] : planArten(planFamilie);
  if (!krank && !arten.some(a => a[0] === planArt)) planArt = arten[0]?.[0] || "urlaub";
  blatt(`<h3>${krank ? "Krank eintragen" : "Urlaub planen"}</h3>
    ${krank ? "" : `<span class="feld-titel" id="pl-art-titel">Art</span>${segHtml(arten, planArt, {id: "pl-art", beschriftet: "pl-art-titel", klick: "planArtWaehlen"})}${planAufteilungHtml()}`}
    <div class="plan-monat"><button type="button" id="pl-zurueck" aria-label="Vorheriger Monat">‹</button><button type="button" id="pl-titel" class="pl-titel" aria-expanded="${esc(planWahlOffen)}" aria-label="Monat wählen, ${esc(MONATE[m.monat - 1])} ${esc(m.jahr)}">${esc(MONATE[m.monat - 1])} ${esc(m.jahr)}</button><button type="button" id="pl-vor" aria-label="Nächster Monat">›</button></div>
    ${planMonateHtml()}${planRaster(m)}<p class="hinweis" id="pl-wahl">${planWahlText()}</p>
    <div id="pl-vorschau" class="plan-vorschau" aria-live="polite"></div>${krank ? planAttestHtml() : ""}
    <p class="hinweis">Wochenenden, Feiertage und freie Tage überspringt die App. ${krank ? KRANK_HINWEIS : "Geplante Tage zählen genauso wie genommene."}</p><div id="pl-fehler"></div>
    <div class="knoepfe"><button class="prim" id="pl-ok" ${kl("planEintragen")} disabled>Eintragen</button><button type="button" ${kl("planZuruecksetzen")}>Zurücksetzen</button><button type="button" id="pl-zu">Abbrechen</button></div>`);
  planWachen();
  const raster = $("#blatt-inh .plan-raster");
  raster.onclick = e => { const b = e.target.closest("button[data-tag]"); if (b && !b.disabled) { planTipp(b.dataset.tag); planBlattZeichnen(); } };
  raster.onkeydown = planTaste;
  const ang = $("#pl-angespart"); if (ang) ang.oninput = () => { planAngespart = Math.max(0, parseInt(ang.value, 10) || 0); planVorschau(); };
  const att = $("#pl-attest"); if (att) att.oninput = () => { planAttest = att.value; };
  planMonateWachen();
  $("#pl-zurueck").onclick = () => planMonatWechseln(-1); $("#pl-vor").onclick = () => planMonatWechseln(1); $("#pl-zu").onclick = blattZu;
  if (fokus) raster.querySelector(`[data-tag="${fokus}"]`)?.focus({preventScroll: true});
  else if (fokusId?.startsWith("pl-") && !planNeuOffen) document.getElementById(fokusId)?.focus({preventScroll: true});
  if (planNeuOffen) { planNeuOffen = false; $("#pl-monate [aria-pressed=true]")?.focus({preventScroll: true}); }
  planVorschau();
}
// Neuer Kalendertag bei offenem Blatt (anlauf.js tagWechselPruefen): Raster und Monatswahl rechnen „heute“ neu (gesperrte Tage), die Auswahl und die Eingaben bleiben.
// Ein inzwischen vergangener Tag in der Auswahl zeigt gleich die Meldung des Servers, statt erst beim Eintragen.
function planBlattNachziehen() {
  if (!$("#blatt #pl-ok")) return;
  planMonate = {}; return planBlattZeichnen();   // das Versprechen endet nach dem Neuzeichnen; der Hinweis „Neuer Stand“ kommt erst danach (grundlage.js)
}
// Schließen verwirft nie ungefragt (blattWachen): Mit gewähltem Tag oder Attest-Datum fragt das Blatt gleich, denn ein Tipp ins Raster ist keine Eingabe
// und blatt() setzt die Wache bei jedem Neuzeichnen zurück; sonst ab der ersten Eingabe. „Änderungen verwerfen“ leert die Auswahl.
function planWachen() {
  const fragen = async () => { if (await eingabenVerwerfenFrage()) { planVon = planBis = planAttest = ""; planAngespart = 0; } };
  blattWachen(fragen);
  if (planVon || planAttest) blattWache = fragen;
}
// Feld „Davon Angesparter Urlaub“ bei Erholungsurlaub (nur mit Modul angespart und einem nutzbaren Konto mit freien Tagen, naechstes_konto
// aus GET /urlaub): so viele der ersten Tage bucht der Antrag als Angesparten Urlaub.
const planAufteilungHtml = () => planArt !== "urlaub" || !artAn("angespart") || !window.urlaubDaten?.naechstes_konto ? "" : `<div class="reihe pl-aufteilung"><div><label for="pl-angespart">Davon Angesparter Urlaub (Tage am Anfang, 0 = alles Erholungsurlaub)</label>${stepper("pl-angespart", planAngespart, 1, 0)}</div></div>`;
// Wählt die Art der Planung (Erholungsurlaub, Gleittag, …) und zeichnet das Blatt neu.
function planArtWaehlen(k) { planArt = k; planAngespart = 0; return planBlattZeichnen(); }
// Satz der Vorschau je Jahr und gebuchtem Konto (planung.vorschau: bleiben, nur dieses Konto): „Danach bleiben 25 Tage Angesparter Urlaub.“
const planBleibenHtml = j => !(j.bleiben >= 0) ? "" : `<p class="hinweis pl-bleiben">Danach bleiben ${tage(j.bleiben)} ${esc(j.bezeichnung)}.</p>`;
// Herkunft des Angesparten Urlaubs je Jahr (planung.vorschau: aus_konten), ältestes Konto zuerst.
const planHerkunftHtml = j => j.aus_konten ? `<p class="hinweis pl-herkunft">Aus den Konten: ${esc(j.aus_konten)}</p>` : "";
// Satz der Vorschau ohne neue Tage; bei Krank mit schon eingetragenen Tagen (v.schon) dazu, wo deren Attest hingehört.
const planKeineNeuenHtml = v => `<p class="hinweis">Keine neuen Tage im Zeitraum.${planArt === PLAN_KRANK && v.schon ? " " + KRANK_SCHON_ATTEST : ""}</p>`;
// Rechnet die Vorschau des gewählten Zeitraums (kurz verzögert): Arbeitstage aus /api/monat, dazu beim Server Rest je Jahr und Warnungen.
function planVorschau() {
  clearTimeout(planTimer); $("#pl-vorschau")?.removeAttribute("data-fertig");
  planTimer = setTimeout(async () => {
    const box = $("#pl-vorschau"), ok = $("#pl-ok"), fehler = $("#pl-fehler"); if (!box) return;   // vor dem Warten merken: die Seite kann inzwischen neu gezeichnet sein
    const von = planVon, bis = planBis || planVon;
    try {
      if (!von) { box.innerHTML = ""; ok.disabled = true; }
      else {
        const v = await api("POST", ...planAnfrage(true)), n = await planArbeitstageLaden(von, bis);
        const zeilen = v.jahre.map(j => `${wertZeile(`${esc(j.bezeichnung)} ${j.jahr}`, `${j.vor} → ${j.nach}`, j.nach < 0 ? "rot" : "")}${planBleibenHtml(j)}${planHerkunftHtml(j)}${j.warnung ? `<p class="hinweis rot">${esc(j.warnung)}</p>` : ""}`).join("");
        const sk = v.uebersprungen.length ? `<p class="hinweis">Übersprungen: ${v.uebersprungen.map(x => `${planDatum(x.datum)} (${esc(x.grund)})`).join(", ")}</p>` : "";
        const bereits = v.schon ? `<p class="hinweis">${anzahl(v.schon, "Tag ist", "Tage sind")} schon so eingetragen.</p>` : "";
        const neuKrank = planArt === PLAN_KRANK && v.neu.length ? wertZeile("Neue Kranktage", anzahl(v.neu.length, "Tag", "Tage")) : "";
        box.innerHTML = `${wertZeile("Im Zeitraum", anzahl(n, "Arbeitstag", "Arbeitstage"))}${v.neu.length ? neuKrank + zeilen : planKeineNeuenHtml(v)}${sk}${bereits}`;
        ok.disabled = !v.neu.length || v.gesperrt;
      }
      fehler.innerHTML = "";
    } catch (e) { box.innerHTML = ""; ok.disabled = true; fehler.innerHTML = meldung(e.message); }
    box.dataset.fertig = "1";   // Kennzeichen für Prüfwerkzeuge: Vorschau ist gezeichnet
  }, 150);
}
// Zeigt das Ergebnis einer Eintragung oder Löschung mit Rückgängig und zeichnet die Seite neu.
function planErgebnis(r) {
  rueckgaengigZeigen(r);                                    // nichts geändert (rueckgaengig null): keine Leiste
  zeigen();
}
// Trägt den gewählten Zeitraum ein (POST /api/planung bzw. /api/krank, planAnfrage), schließt das Blatt ohne Rückfrage und bietet Rückgängig an.
async function planEintragen() {
  try {
    const r = await api("POST", ...planAnfrage(false));
    planVon = planBis = planAttest = ""; planAngespart = 0; blattZuOhneFrage(); planErgebnis(r);
  } catch (e) { kastenFehler($("#pl-fehler"), e.message); }
}
// Hebt die Auswahl im Blatt auf; „Urlaub planen“ stellt die Art auf Erholungsurlaub ohne Angesparten Urlaub, „Krank eintragen“ bleibt Krank ohne Attest.
function planZuruecksetzen() { planVon = planBis = planAttest = ""; planArt = planArt === PLAN_KRANK ? PLAN_KRANK : "urlaub"; planAngespart = 0; return planBlattZeichnen(); }
