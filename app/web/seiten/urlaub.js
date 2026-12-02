"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: MIT (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Fehler in der Karte des Feldes zeigen statt als Browser-Dialog
function kartenFehler(feld, text) {
  const karte = $(feld)?.closest(".card"); if (!karte) { toast(text); return; }
  let box = karte.querySelector(".karten-fehler"); if (!box) { box = document.createElement("div"); box.className = "karten-fehler"; karte.appendChild(box); }
  box.id ||= "kf-" + ($(feld).id || "feld");
  formFehler(box, text, {feld: $(feld)});
}
// ---- Urlaub
async function familientageSchalten(an) {
  try { await api("PUT", "/familientage", {jahr, aktiv: an}); zeigen(); }
  catch (e) { $("#fam-fehler").innerHTML = meldung(e.message); }
}
// Seite „Urlaub & Gleittage“ (ohne Gleittage „Urlaub“): Urlaubskarten, darunter (Modul „planung“) die Urlaubsplanung als Abschnitt mit eigenem Ladezustand.
async function seiteUrlaub() {
  const html = await urlaubKarten();
  window.nachher = urlaubBinden;
  if (!modulAn("planung")) return html;
  window.nachher = async () => {
    urlaubBinden();
    const mein = zeigenZaehler, ziel = $("#planung");
    try {
      const h = await seitePlanung(), binden = window.nachher;
      window.nachher = null;
      if (mein !== zeigenZaehler || !ziel?.isConnected) return;
      ziel.innerHTML = h; beschriften(ziel); if (binden) binden();
      if (hashTeile()[1] === "planung") ziel.scrollIntoView();
    } catch (e) { if (ziel?.isConnected) ziel.innerHTML = meldung(e.message); }
  };
  return html + `<section id="planung" aria-label="Urlaubsplanung"><div class="lade" role="status" aria-busy="true" aria-label="Urlaubsplanung lädt …"></div></section>`;
}
// Zeile „davon Zusatzurlaub“ (Regel Zusatzurlaub, GET /urlaub/<J> Feld zusatzurlaub; schon in anspruch enthalten), leer ohne Zusatzurlaub; z: Zeilen-Funktion der Karte.
const zusatzZeile = (u, z) => u.zusatzurlaub ? z("davon Zusatzurlaub", komma(u.zusatzurlaub)) : "";
// Zeile „gekürzt wegen Elternzeit“ (Regel elternzeit_kuerzen, Feld elternzeit_kuerzung; schon von anspruch abgezogen), leer ohne Kürzung.
const kuerzungZeile = (u, z) => u.elternzeit_kuerzung ? z("gekürzt wegen Elternzeit", "−" + komma(u.elternzeit_kuerzung)) : "";
// Frist des Resturlaubs aus dem Vorjahr (GET /urlaub/<J>, Felder frist*): vor der Frist „Resturlaub <Vorjahr> bis TT.MM.“, danach angespart und verfallen.
// Der Server sagt mit frist_vorbei, ob der Stichtag vorbei ist (derselbe Tag wie für rest). Rückgabe: HTML-Zeilen mit Funktion z.
function fristZeilen(u, z) {
  if (!u.frist || !u.frist_offen) return "";
  const vorjahr = jahr - 1, bis = de(u.frist).slice(0, 6);
  if (!u.frist_vorbei) return z(`Resturlaub ${vorjahr} bis ${bis}`, komma(u.frist_offen));
  return (u.frist_angespart ? z(`Angespart aus ${vorjahr}`, komma(u.frist_angespart)) : "")
    + (u.frist_verfallen ? z(u.frist_sicher ? "Verfallen" : "Verfallen (voraussichtlich)", komma(u.frist_verfallen)) : "");
}
// Hinweis zur Frist: was nach dem Stichtag mit dem Resturlaub des Vorjahres geschieht.
function fristHinweis(u) {
  if (!u.frist) return "";
  const bis = de(u.frist).slice(0, 6), vorjahr = jahr - 1;
  if (u.frist_ansparen) return `<p class="hinweis">Resturlaub aus ${vorjahr} gilt bis ${bis}, danach spart die App ihn automatisch an (höchstens die Hälfte des Anspruchs ${vorjahr}${u.zusatzurlaub ? " ohne Zusatzurlaub" : ""}, höchstens 15 Tage), der Rest verfällt.</p>`;
  if (u.frist_sicher) return `<p class="hinweis">Resturlaub aus ${vorjahr} gilt bis ${bis}, danach verfällt er.</p>`;
  return `<p class="hinweis">Resturlaub aus ${vorjahr} gilt bis ${bis}, danach verfällt er voraussichtlich (nur, wenn dein Arbeitgeber vorher darauf hingewiesen hat).</p>`;
}
// Farbe von Rest und Verfügbar (eine Regel für beide Ansichten): im Minus rot, sonst ohne Farbe.
const restKlasse = n => n < 0 ? "rot" : "";
// Karten der Urlaub-Seite: einfache Ansicht mit Verbrauch und Rest, erweiterte mit Anspruch, Übertrag, Konten „Angesparter Urlaub“ und freien Tagen.
async function urlaubKarten() {
  const u = await api("GET", `/urlaub/${jahr}`), bruecken = await brueckenKarten(u);
  const auto = k => k.automatisch ? ` <small>(${komma(k.automatisch)} automatisch, ab ${de(k.automatisch_ab)})</small>` : "";
  const konten = u.konten.map(k => `<div class="zeile"><span>aus ${k.herkunft}: ${tage(k.tage)}, genommen ${komma(k.genommen)}${auto(k)}${k.nutzbar ? "" : " <small>(in " + jahr + " nicht mehr nutzbar)</small>"}</span>
    <span><b>${komma(k.rest)}</b>${k.von_hand ? ` <button ${kl("kontoLoeschen", k.herkunft)} class="gef" aria-label="Konto aus ${k.herkunft} löschen">✕</button>` : ""}</span></div>`).join("") || leerHtml("Noch kein Angesparter Urlaub eingetragen.");
  window.urlaubDaten = u;
  const ansicht = speicher.l("ho_urlaub_ansicht", "einfach");
  const umschalter = segHtml([["einfach", "Einfach"], ["erweitert", "Erweitert"]], ansicht, {klasse: "segmitte keindruck", label: "Ansicht", klick: "urlaubAnsicht"});
  if (ansicht === "einfach") {
    return `${umschalter}<div class="gitter paar">${karteMitTitel("ur-tage-t", `Erholungsurlaub ${jahr}`, `${wertZeile("Gesamt", komma(u.anspruch + u.uebertrag))}${zusatzZeile(u, wertZeile)}${kuerzungZeile(u, wertZeile)}
      <p class="hinweis">Gesamt = Jahresanspruch ${komma(u.anspruch)} + Übertrag ${komma(u.uebertrag)} aus ${jahr - 1}.</p>${wertZeile("Verbraucht", komma(u.genommen))}${fristZeilen(u, wertZeile)}${wertZeile("Verfügbar", komma(u.rest), restKlasse(u.rest))}${minusHinweis(u)}`)}
      ${karteMitTitel("ur-gleit-t", `Gleittage ${jahr}`, `${wertZeile("Verbraucht", u.gleittage)}${wertZeile("Verfügbar", `${u.gleittage_rest} von ${u.gleittage_max}`, u.gleittage_rest === 0 ? "rot" : "")}`, {mehr: md("gleittage")})}
      ${u.familientage_aktiv ? karteMitTitel("ur-fam-t", `Familientage ${jahr}`, `${wertZeile("Verbraucht", u.familientage)}${wertZeile("Verfügbar", `${u.familientage_rest} von ${u.familientage_max}`, u.familientage_rest === 0 ? "rot" : "")}`, {mehr: md("familientage")}) : ""}</div>
      <p class="hinweis nach-karten">Anspruch, Übertrag und „Angesparter Urlaub“ änderst du unter „Erweitert“.</p>${bruecken}`;
  }
  const verlauf = u.verlauf.map(v => `<tr><td>${v.monat.slice(0, 3)}</td><td>${v.genommen || ""}</td><td${md("angespart")}>${v.angespart || ""}</td><td${md("gleittage")}>${v.gleittage || ""}</td><td>${komma(v.rest_nach)}</td></tr>`).join("");
  return `${umschalter}${karteMitTitel("ur-erh-t", `Erholungsurlaub ${jahr}`, `
    <div class="zeile"><span class="bez">Jahresanspruch<small>Tage pro Jahr</small></span><span class="eingabe">${stepper("u-anspruch", u.erholung, 1, 0, "Jahresanspruch in Tagen")}<button ${kl("anspruchSpeichern")}>Speichern</button></span></div>
    ${zusatzZeile(u, (t, v) => wertZeile("Zusatzurlaub<br><small>aus den Regeln, zählt zum Anspruch</small>", v))}
    <div class="zeile"><span class="bez">Übertrag aus ${jahr - 1}<small>${u.uebertrag_hand ? "von Hand" : "automatisch"}</small></span>
      <span class="eingabe">${stepper("u-uebertrag", u.uebertrag, 1, 0, "Resturlaub aus dem Vorjahr in Tagen")}<button ${kl("uebertragSpeichern")}>Speichern</button></span></div>
    ${u.uebertrag_hand ? `<div class="zeile"><span><small>Automatisch wären ${tage(u.uebertrag_auto)}</small></span><button ${kl("uebertragAuto")}>Automatisch</button></div>` : ""}
    ${wertZeile("genommen", komma(u.genommen))}${fristZeilen(u, wertZeile)}
    ${wertZeile(`Resturlaub (Anspruch + Übertrag − genommen${u.frist_vorbei ? " − nach der Frist weggefallen" : ""})`, komma(u.rest), restKlasse(u.rest))}${minusHinweis(u)}
    <p class="hinweis">Der Resturlaub eines Jahres wird automatisch ins nächste Jahr übernommen (nie unter 0). Stimmt der Wert nicht, trage ihn hier von Hand ein. Die Folgejahre rechnen dann damit weiter.</p>${fristHinweis(u)}
    ${u.behalten_moeglich ? `<div class="zeile"><span>Resturlaub ${jahr - 1} behalten <small>(kein Verfall am ${u.frist ? de(u.frist).slice(0, 6) : "31.03."}, zum Beispiel ohne Hinweis des Arbeitgebers)</small></span>
      <input type="checkbox" ${u.resturlaub_behalten ? "checked" : ""} id="u-behalten" aria-label="Resturlaub ${jahr - 1} behalten"></div>` : ""}
    ${wertZeile(`Gleittage genommen (höchstens ${u.gleittage_max} pro Jahr)`, `${u.gleittage} von ${u.gleittage_max}`, "", "zeile gr", "", md("gleittage"))}
    ${wertZeile("Angesparter Urlaub genommen", u.angespart_genommen_jahr, "", "zeile gr", "", md("angespart"))}`)}
  ${karteMitTitel("ur-fam-t", `Familientage ${jahr}`, `
    <div class="zeile"><span>Familientage nutzen <small>(10 % der Arbeitszeit gegen zusätzliche Familientage getauscht, separat beantragt)</small></span>
      <input type="checkbox" ${u.familientage_aktiv ? "checked" : ""} data-wechsel="familientageSchalten" aria-label="Familientage nutzen"></div>
    ${u.familientage_aktiv ? wertZeile("genommen", `${u.familientage} von ${u.familientage_max}`) : ""}
    <div id="fam-fehler"></div>
    <p class="hinweis">Standardmäßig aus. Ist es eingeschaltet, erscheint „Familientag“ im Tag unter „Mehr“ (höchstens ${u.familientage_max} pro Jahr, ohne Sollzeit wie Urlaub).</p>`, {mehr: md("familientage")})}
  ${karteMitTitel("ur-verlauf-t", `Verlauf ${jahr}`, tabelleHtml(["Monat", "Url.", ["Angespart", md("angespart")], ["Gleittag", md("gleittage")], "Rest"], verlauf, {label: `Urlaub je Monat ${jahr}`}))}
  ${karteMitTitel("ur-konten-t", "Angesparter Urlaub (Konten)", `${konten}
    <div class="reihe"><div><label for="k-jahr">Herkunftsjahr</label>${stepper("k-jahr", jahr - 1, 1, 2000)}</div><div><label for="k-tage">Tage (max. 15)</label>${stepper("k-tage", 0, 1, 0)}</div></div>
    <div id="k-fehler"></div><div class="knoepfe"><button class="prim" ${kl("kontoSpeichern")}>Konto speichern</button></div>
    <p class="hinweis">Je Herkunftsjahr höchstens 15 Tage, nutzbar im Herkunftsjahr und in den drei Folgejahren. Trägst du einen Tag „Angesparter Urlaub“ ein, schlägt die App das älteste Konto vor.</p>`, {mehr: md("angespart")})}
  ${karteMitTitel("ur-frei-t", "Freie Tage", `<p class="hinweis">Freie Tage wie Brückentage legst du unter Einstellungen bei den Feiertagen an. Sie zählen wie Feiertage und senken die Soll-Arbeitstage.</p>
    <div class="knoepfe"><a class="btn" href="#/einstellungen/arbeitszeit/${jahr}">Zu den Feiertagen</a></div>`)}${bruecken}`;
}
// Jahre der Brückentage-Karten: alle Planungsjahre, wenn das gezeigte Jahr dazugehört (ab November laufendes und Folgejahr), sonst nur das gezeigte.
const brueckenJahre = () => planungsjahre(heute).includes(jahr) ? planungsjahre(heute) : [jahr];
// Karten „Brückentage <J>“ je Jahr aus brueckenJahre; das gezeigte Jahr nimmt die Vorschläge aus u, ein anderes holt GET /urlaub/<J>.
async function brueckenKarten(u) {
  const jahre = brueckenJahre(), listen = await Promise.all(jahre.map(j => j === jahr ? u.brueckentage : api("GET", `/urlaub/${j}`).then(x => x.brueckentage)));
  window.brueckenDaten = Object.fromEntries(jahre.map((j, i) => [j, listen[i]]));
  return jahre.map(j => brueckenKarte(j, window.brueckenDaten[j])).join("");
}
// Karte „Brückentage <j>“: Vorschläge des Servers (GET /urlaub/<J>, Feld brueckentage, nur ab heute). Mit Urlaubsplanung öffnet ein Vorschlag deren Blatt mit diesen Tagen.
function brueckenKarte(j, liste) {
  const plan = modulAn("planung") && artAn("urlaub");
  const zeilen = liste.map((b, i) => plan
    ? `<button type="button" class="zeile bruecke" ${kl("brueckeEintragen", j, i)}>${esc(b.text)}</button>`
    : `<div class="zeile">${esc(b.text)}</div>`).join("") || leerHtml(`Keine Brückentage mehr in ${j}.`);
  return karteMitTitel(`ur-br-${j}-t`, `Brückentage ${j}`, `${zeilen}${plan && liste.length ? `<p class="hinweis">Tippe auf einen Vorschlag, um den Urlaub einzutragen.</p>` : ""}`, {klasse: "keindruck"});   // Vorschläge sind Bedienung, kein Stand: im Druck füllten sie Seiten (Abnahme 30.11.2026)
}
// Öffnet das Blatt „Urlaub planen“ mit den Urlaubstagen des Brückentage-Vorschlags i im Jahr j.
function brueckeEintragen(j, i) {
  const tage = window.brueckenDaten[j][i].urlaub;
  planArt = "urlaub"; planAngespart = 0; planVon = tage[0]; planBis = tage[tage.length - 1];
  return planBlattOeffnen();
}
// ---- Urlaubsplanung (M3): Blatt mit Monats-Raster. Erster Tipp = erster Tag, zweiter = letzter (davor getippt: getauscht). Geplante Tage sind normale Tageseinträge.
let planArt = "urlaub", planAngespart = 0, planZeiten = [], planTimer = 0, planVon = "", planBis = "", planMonat = "", planFamilie = false, planMonate = {};
const PLAN_WT = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"];
const PLAN_SCHRITT = {ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7};        // Pfeiltasten im Raster: ein Tag, eine Woche
// Datum als TT.MM. (ohne Jahr).
const planDatum = d => `${d.slice(8)}.${d.slice(5, 7)}.`;
// Zeitraum als Text (ein Tag oder „von–bis“, ohne Leerzeichen wie auf der Seite Krank).
const planBereich = z => z.von === z.bis ? de(z.von) : `${planDatum(z.von)}–${de(z.bis)}`;
// Heutiges Datum als JJJJ-MM-TT in Ortszeit.
const planHeute = () => new Date(Date.now() - new Date().getTimezoneOffset() * 6e4).toISOString().slice(0, 10);
// Planbare Arten wie planung.PLAN_ARTEN, ohne abgeschaltete Module; „Kind krank“ ist nicht planbar (R5), Familientage nur, wenn sie aktiv sind.
const planArten = familie => [["urlaub", "Erholungsurlaub"], ["angespart", "Angesparter Urlaub"], ["gleittag", "Gleittag"], ["sonderurlaub_tag", "Sonderurlaub"]]
  .concat(familie ? [["familientag", "Familientag"]] : []).filter(a => artAn(a[0]));
// Zahl der Soll-Tage im Zeitraum aus den Tageszeilen von GET /api/monat (nur Anzeige; gezählt wird beim Eintragen vom Server).
const planArbeitstage = (tage, von, bis) => tage.filter(t => t.soll && t.datum >= von && t.datum <= (bis || von)).length;
// Merkt einen Tipp im Raster: der erste setzt den ersten Tag, der zweite den letzten, der dritte beginnt neu.
function planTipp(iso) {
  if (!planVon || planBis) { planVon = iso; planBis = ""; }
  else if (iso < planVon) { planBis = planVon; planVon = iso; }
  else planBis = iso;
}
// Abschnitt „Urlaubsplanung“ der Urlaub-Seite: Knopf zum Blatt und die geplanten Zeiträume mit Kalenderdatei (die verfügbaren Tage stehen schon darüber).
async function seitePlanung() {
  const [u, p] = await Promise.all([api("GET", `/urlaub/${planHeute().slice(0, 4)}`), api("GET", "/planung")]);
  planZeiten = p.zeitraeume; planFamilie = u.familientage_aktiv;
  window.nachher = () => { planKalenderLink(); document.querySelectorAll(".pl-neu").forEach(b => { b.onclick = planBlattOeffnen; }); };
  return karteMitTitel("ur-plan-t", "Geplant", `<div class="knoepfe"><button type="button" class="prim pl-neu">Urlaub planen</button></div>${planListe()}`);
}
// Liste der geplanten Zeiträume mit Haken für die Kalenderdatei. Arten abgeschalteter Module (z. B. Gleittage) zeigt sie nicht;
// die Nummer data-i bleibt die in planZeiten (Löschen, Kalenderdatei).
function planListe() {
  const sichtbar = planZeiten.map((x, i) => [x, i]).filter(([x]) => artAn(x.art));
  if (!sichtbar.length) return leerHtml("Noch nichts geplant.");
  const nz = sichtbar.map(([x, i]) => `<div class="zeile plan-zeile"><label class="plan-wahl"><input type="checkbox" class="pl-haken" data-i="${i}" checked data-wechsel="planKalenderLink"><span><b>${planBereich(x)}</b><br><small>${x.titel} · ${tage(x.tage)}</small></span></label>
    <button class="gef" ${kl("planLoeschen", i)} aria-label="Zeitraum löschen">✕</button></div>`).join("");
  return `${nz}<div class="knoepfe"><a class="btn prim" id="pl-kal" href="#">In Kalender übernehmen</a><a class="btn" id="pl-ics" href="#">Kalender (.ics)</a><button ${kl("planAlle", true)}>Alle</button><button ${kl("planAlle", false)}>Keine</button></div>
    <p class="hinweis">Nur die angehakten Zeiträume kommen in die Kalenderdatei. Vergangene Tage sind nie dabei.</p>`;
}
// Setzt oder löscht alle Haken der geplanten Zeiträume.
function planAlle(an) { document.querySelectorAll(".pl-haken").forEach(c => { c.checked = an; }); planKalenderLink(); }
// Setzt die Links der Kalenderdatei auf die angehakten Zeiträume (vergangene Tage sind nie dabei).
function planKalenderLink() {
  const a = $("#pl-ics"), k = $("#pl-kal"); if (!a) return;
  const z = [...document.querySelectorAll(".pl-haken:checked")].map(c => `${planZeiten[+c.dataset.i].von}_${planZeiten[+c.dataset.i].bis}`);
  a.setAttribute("href", z.length ? `api/planung/${z.join(",")}.ics` : "#"); a.classList.toggle("aus", !z.length);
  k.setAttribute("href", z.length ? `api/planung/${z.join(",")}.ics${ANSEHEN}` : "#"); k.classList.toggle("aus", !z.length);
}
// Feiertag oder eigener freier Tag im Planen-Blatt (P10), dieselbe Regel wie istFeiertag in monat.js: „frei“ statt „kein Soll“,
// weil in Elternzeit oder an freien Teilzeit-Tagen auch der Faschingsdienstag kein Soll hat, aber kein freier Tag ist.
const planFeiertag = t => !!t.feiertag && t.frei;
const PLAN_FEIERTAG_LEGENDE = '<span><i class="p feiertag" aria-hidden="true"></i>Feiertag oder freier Tag</span>';
// Legende unter dem Raster: Feiertage und alte Tage, die nicht zählen (Baustein alterTagLegende); leer ohne beides.
const planLegende = tage => { const l = [...(tage.some(planFeiertag) ? [PLAN_FEIERTAG_LEGENDE] : []), ...alterTagLegende(tage)]; return l.length ? `<div class="legende">${l.join("")}</div>` : ""; };
// Monats-Raster des Blatts (Mo zuerst): je Tag ein Knopf mit Art-Punkt, Feiertage gestrichelt mit Namen im title. Feiertag, Art und gewählte Enden stehen in der Ansage;
// vergangene Tage sind gesperrt, nur ein Tag ist mit Tab erreichbar (im Raster wandert der Fokus mit den Pfeiltasten).
function planRaster(m) {
  const bis = planBis || planVon, heute = planHeute();
  const fokus = m.tage.find(t => t.datum === planVon)?.datum || m.tage.find(t => t.datum >= heute)?.datum || m.tage[0].datum;
  const vorne = (new Date(Date.UTC(m.jahr, m.monat - 1, 1)).getUTCDay() + 6) % 7;
  const zellen = [...Array(vorne).fill('<span role="gridcell"></span>'), ...m.tage.map(t => {
    const alt = alterTagHinweis(t), ende = t.datum === planVon || t.datum === bis, drin = !!planVon && t.datum >= planVon && t.datum <= bis;
    const ansage = [`${t.wt} ${de(t.datum)}`, t.feiertag, ARTEN[t.art], alt, t.datum === planVon ? "erster Tag" : "", planBis && planBis !== planVon && t.datum === planBis ? "letzter Tag" : ""].filter(Boolean).join(", ");
    const klasse = [t.soll ? "" : "frei", planFeiertag(t) ? "feiertag" : "", alt ? "kein-werktag" : "", drin ? "im-zeitraum" : "", ende ? "gewaehlt" : ""].filter(Boolean).join(" ");
    return `<span role="gridcell"><button type="button" class="${klasse}" data-tag="${t.datum}"${planFeiertag(t) ? ` title="${esc(t.feiertag)}"` : ""} aria-pressed="${ende}" aria-label="${esc(ansage)}" tabindex="${t.datum === fokus ? 0 : -1}"${t.datum < heute ? " disabled" : ""}>${t.tag}${t.art ? `<i class="p a-${esc(t.art)}"></i>` : ""}${alt ? `<small aria-hidden="true">${ALTER_TAG_ZEICHEN}</small>` : ""}</button></span>`;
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
// Öffnet das Blatt „Urlaub planen“ im Monat des ersten gewählten Tages, sonst im laufenden Monat.
function planBlattOeffnen() { planMonate = {}; planMonat = (planVon || planHeute()).slice(0, 7); return planBlattZeichnen(); }
// Blättert im Blatt einen Monat vor oder zurück.
function planMonatWechseln(r) {
  const d = new Date(Date.UTC(+planMonat.slice(0, 4), +planMonat.slice(5, 7) - 1 + r, 1));
  planMonat = d.toISOString().slice(0, 7); planBlattZeichnen();
}
// Zeichnet das Blatt (nach Tipp, Monatswechsel, Art) und gibt den Fokus dem Tag zurück, der ihn hatte.
async function planBlattZeichnen() {
  const fokus = document.activeElement?.dataset?.tag;
  let m;
  try { m = await planMonatLaden(planMonat); } catch (e) { toastFehler(e.message); return; }
  const arten = planArten(planFamilie);
  if (!arten.some(a => a[0] === planArt)) planArt = arten[0]?.[0] || "urlaub";
  blatt(`<h3>Urlaub planen</h3>
    <span class="feld-titel" id="pl-art-titel">Art</span>${segHtml(arten, planArt, {id: "pl-art", beschriftet: "pl-art-titel", klick: "planArtWaehlen"})}${planAufteilungHtml()}
    <div class="plan-monat"><button type="button" id="pl-zurueck" aria-label="Vorheriger Monat">‹</button><b>${MONATE[m.monat - 1]} ${m.jahr}</b><button type="button" id="pl-vor" aria-label="Nächster Monat">›</button></div>
    ${planRaster(m)}<p class="hinweis" id="pl-wahl">${planWahlText()}</p>
    <div id="pl-vorschau" class="plan-vorschau" aria-live="polite"></div><div id="pl-fehler"></div>
    <div class="knoepfe"><button class="prim" id="pl-ok" ${kl("planEintragen")} disabled>Eintragen</button><button type="button" ${kl("planZuruecksetzen")}>Zurücksetzen</button><button type="button" id="pl-zu">Abbrechen</button></div>
    <p class="hinweis">Wochenenden, Feiertage und freie Tage überspringt die App. Geplante Tage zählen genauso wie genommene.</p>`);
  const raster = $("#blatt-inh .plan-raster");
  raster.onclick = e => { const b = e.target.closest("button[data-tag]"); if (b && !b.disabled) { planTipp(b.dataset.tag); planBlattZeichnen(); } };
  raster.onkeydown = planTaste;
  const ang = $("#pl-angespart"); if (ang) ang.oninput = () => { planAngespart = Math.max(0, parseInt(ang.value, 10) || 0); planVorschau(); };
  $("#pl-zurueck").onclick = () => planMonatWechseln(-1); $("#pl-vor").onclick = () => planMonatWechseln(1); $("#pl-zu").onclick = blattZu;
  if (fokus) raster.querySelector(`[data-tag="${fokus}"]`)?.focus({preventScroll: true});
  planVorschau();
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
// Rechnet die Vorschau des gewählten Zeitraums (kurz verzögert): Arbeitstage aus /api/monat, dazu beim Server Rest je Jahr und Warnungen.
function planVorschau() {
  clearTimeout(planTimer); $("#pl-vorschau")?.removeAttribute("data-fertig");
  planTimer = setTimeout(async () => {
    const box = $("#pl-vorschau"), ok = $("#pl-ok"), fehler = $("#pl-fehler"); if (!box) return;   // vor dem Warten merken: die Seite kann inzwischen neu gezeichnet sein
    const von = planVon, bis = planBis || planVon;
    try {
      if (!von) { box.innerHTML = ""; ok.disabled = true; }
      else {
        const v = await api("POST", "/planung/vorschau", {art: planArt, von, bis, angespart: planAngespart}), n = await planArbeitstageLaden(von, bis);
        const zeilen = v.jahre.map(j => `${wertZeile(`${esc(j.bezeichnung)} ${j.jahr}`, `${j.vor} → ${j.nach}`, j.nach < 0 ? "rot" : "")}${planBleibenHtml(j)}${planHerkunftHtml(j)}${j.warnung ? `<p class="hinweis rot">${esc(j.warnung)}</p>` : ""}`).join("");
        const sk = v.uebersprungen.length ? `<p class="hinweis">Übersprungen: ${v.uebersprungen.map(x => `${planDatum(x.datum)} (${esc(x.grund)})`).join(", ")}</p>` : "";
        const bereits = v.schon ? `<p class="hinweis">${anzahl(v.schon, "Tag ist", "Tage sind")} schon so eingetragen.</p>` : "";
        box.innerHTML = `${wertZeile("Im Zeitraum", anzahl(n, "Arbeitstag", "Arbeitstage"))}${v.neu.length ? zeilen : `<p class="hinweis">Keine neuen Tage im Zeitraum.</p>`}${sk}${bereits}`;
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
// Trägt den gewählten Zeitraum ein (POST /api/planung), schließt das Blatt und bietet Rückgängig an.
async function planEintragen() {
  try {
    const r = await api("POST", "/planung", {art: planArt, von: planVon, bis: planBis || planVon, angespart: planAngespart});
    planVon = planBis = ""; planAngespart = 0; blattZu(); planErgebnis(r);
  } catch (e) { $("#pl-fehler").innerHTML = meldung(e.message); }
}
// Hebt die Auswahl im Blatt auf und stellt die Art auf Erholungsurlaub ohne Angesparten Urlaub.
function planZuruecksetzen() { planVon = planBis = ""; planArt = "urlaub"; planAngespart = 0; return planBlattZeichnen(); }
// Löscht einen geplanten Zeitraum nach Rückfrage und bietet Rückgängig an.
async function planLoeschen(i) {
  const x = planZeiten[i];
  if (!(await frage(`${x.titel} ${planBereich(x)} (${tage(x.tage)}) löschen?`, "Löschen", true))) return;
  try { planErgebnis(await api("DELETE", `/planung/${x.von}_${x.bis}_${x.art}`)); } catch (e) { toastFehler(e.message); }
}
// Schaltet „Resturlaub behalten“ für das Jahr (Angestellte: kein Verfall des Übertrags am 31.03.).
const resturlaubBehalten = an => urlaubSetzen("#u-uebertrag", {resturlaub_behalten: an});
// Bindet den Schalter „Resturlaub behalten“ nach dem Zeichnen (nicht in der Tabelle WECHSEL von anlauf.js: er gehört nur zu dieser Seite).
function urlaubBinden() { const e = $("#u-behalten"); if (e) e.onchange = () => resturlaubBehalten(e.checked); }
// Wechselt die Ansicht der Urlaubsseite (einfach oder erweitert).
function urlaubAnsicht(a) { speicher.s("ho_urlaub_ansicht", a); zeigen(); }
// Speichert Anspruch, freie Tage und die übergebenen Änderungen des Urlaubs für das Jahr und zeichnet neu.
async function urlaubPut(extra) {
  const u = window.urlaubDaten;
  await api("PUT", "/urlaub", {jahr, anspruch: u.erholung, eigene_frei: u.eigene_frei, ...extra}); zeigen();
}
// Speichert eine Änderung des Urlaubs und meldet das Ergebnis; Fehler erscheinen in der Karte des Feldes.
const urlaubSetzen = async (feld, extra, gespeichert = "Gespeichert.") => { try { await urlaubPut(extra); toast(gespeichert); } catch (e) { kartenFehler(feld, e.message); } };
// Speichert den Übertrag aus dem Vorjahr von Hand.
const uebertragSpeichern = () => urlaubSetzen("#u-uebertrag", {uebertrag: $("#u-uebertrag").value});
// Setzt den Übertrag wieder auf automatisch.
const uebertragAuto = () => urlaubSetzen("#u-uebertrag", {uebertrag: null});
// Speichert den Jahresanspruch.
const anspruchSpeichern = () => urlaubSetzen("#u-anspruch", {anspruch: +$("#u-anspruch").value});
// Speichert ein Konto für angesparten Urlaub (Herkunftsjahr und Tage).
async function kontoSpeichern() { try { await urlaubPut({konten: [{herkunft: +$("#k-jahr").value, tage: +$("#k-tage").value}]}); toast("Gespeichert."); } catch (e) { $("#k-fehler").innerHTML = meldung(e.message); } }
// Löscht das Konto eines Herkunftsjahrs, nach Rückfrage.
async function kontoLoeschen(h) { if ((await frage(`Konto aus ${h} löschen?`, "Löschen", true))) await urlaubSetzen("#k-jahr", {konten: [{herkunft: h, tage: 0}]}, "Konto gelöscht."); }
