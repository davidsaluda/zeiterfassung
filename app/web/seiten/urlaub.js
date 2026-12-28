"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Fehler in der Karte des Feldes zeigen statt als Browser-Dialog
function kartenFehler(feld, text) {
  const karte = $(feld)?.closest(".card"); if (!karte) { toast(text); return; }
  let box = karte.querySelector(".karten-fehler"); if (!box) { box = document.createElement("div"); box.className = "karten-fehler"; karte.appendChild(box); }
  box.id ||= "kf-" + ($(feld).id || "feld");
  formFehler(box, text, {feld: $(feld)});
}
// ---- Urlaub
// Schaltet die Familientage des Jahres; bei einem Fehler springt der Haken zurück (er zeigt sonst einen Stand, den der Dienst nicht hat).
async function familientageSchalten(an) {
  try { await api("PUT", "/familientage", {jahr, aktiv: an}); zeigen(); }
  catch (e) { const haken = $("[data-wechsel=familientageSchalten]"); if (haken) haken.checked = !an; kastenFehler($("#fam-fehler"), e.message); }
}
// Links aus „Zu tun“ (#/urlaub/planung): zum Knopf „Urlaub planen“ in der Karte Erholungsurlaub scrollen und ihn fokussieren (die Liste „Geplant“ hat keinen Knopf).
// Nur einmal je Verlaufseintrag (Laden der App, neue Adresse), nicht bei jedem Neuzeichnen nach Speichern: sonst nähme es den Fokus aus der Bedienung.
function planenZeigen() {
  if (history.state?.planungGezeigt) return;
  history.replaceState({...history.state, planungGezeigt: true}, "");
  const knopf = $("#inhalt .pl-neu");
  knopf?.scrollIntoView({block: "center"}); knopf?.focus();
}
// Sprungziel der Adresse (letzter Teil): „planung“ zum Knopf „Urlaub planen“.
function urlaubZiel() {
  const ziel = hashTeile().at(-1);
  if (ziel === "planung") planenZeigen();
}
// Seite „Urlaub & Gleittage“ (ohne Gleittage „Urlaub“): Urlaubskarten, darunter (Modul „planung“) die Urlaubsplanung als Abschnitt mit eigenem Ladezustand.
async function seiteUrlaub() {
  const html = await urlaubKarten();
  if (window.urlaubDaten.vor_erfassung_ab) return html;      // vor dem Beginn nur der Satz: nichts zu binden, keine Planung
  window.nachher = () => { urlaubBinden(); urlaubZiel(); };
  if (!modulAn("planung")) return html;
  window.nachher = async () => {
    urlaubBinden();
    urlaubZiel();
    const mein = zeigenZaehler, ziel = $("#planung");
    try {
      const h = await seitePlanung(), binden = window.nachher;
      window.nachher = null;
      if (mein !== zeigenZaehler || !ziel?.isConnected) return;
      ziel.innerHTML = h; beschriften(ziel); if (binden) binden();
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
// Meldung, wenn eine Eingabe der gemerkten Seite aus einem anderen Jahr stammt als die gerade ladende Seite.
const SEITE_LAEDT_NOCH = "Seite lädt noch, bitte gleich noch einmal.";
// Etikett mit Erklärung als Unterzeile (.zeile .bez in grundlage.css): Etikett kurz und gut zu überfliegen, Erklärung klein darunter.
const bezUnter = (titel, unter) => `<span class="bez">${titel}<small>${unter}</small></span>`;
// Farbe von Rest und Verfügbar (eine Regel für beide Ansichten): im Minus rot, sonst ohne Farbe.
const restKlasse = n => n < 0 ? "rot" : "";
// Hinweis (Text) an einem Konto „Angesparter Urlaub“, das im Jahr j nicht nutzbar ist: aus einem späteren Jahr „noch nicht“, sonst (verfallen) „nicht mehr“;
// nutzbar "".
function kontoNutzbarHinweis(k, j) {
  if (k.nutzbar) return "";
  return "in " + j + (+k.herkunft > j ? " noch nicht" : " nicht mehr") + " nutzbar";
}
// Karten der Urlaub-Seite: einfache Ansicht mit Verbrauch und Rest, erweiterte mit Anspruch, Übertrag, Konten „Angesparter Urlaub“ und freien Tagen;
// ein Jahr ganz vor dem Erfassungsbeginn (vor_erfassung_ab) nur mit dem Satz vorErfassungHtml.
async function urlaubKarten() {
  const u = await api("GET", `/urlaub/${jahr}`);
  window.urlaubDaten = u;
  if (u.vor_erfassung_ab) return karteMitTitel("ur-erh-t", `Urlaub ${esc(jahr)}`, vorErfassungHtml(u.vor_erfassung_ab));
  const bruecken = brueckenKarte(jahr, u.brueckentage);
  const auto = k => k.automatisch ? ` <small>(${komma(k.automatisch)} automatisch, ab ${de(k.automatisch_ab)})</small>` : "";
  const konten = u.konten.map(k => `<div class="zeile"><span>aus ${k.herkunft}: ${tage(k.tage)}, genommen ${komma(k.genommen)}${auto(k)}${k.nutzbar ? "" : ` <small>(${esc(kontoNutzbarHinweis(k, jahr))})</small>`}</span>
    <span><b>${komma(k.rest)}</b>${k.von_hand ? ` <button ${kl("kontoLoeschen", k.herkunft, jahr)} class="gef" aria-label="Konto aus ${k.herkunft} löschen">✕</button>` : ""}</span></div>`).join("") || leerHtml("Noch kein Angesparter Urlaub eingetragen.");
  const ansicht = speicher.l("ho_urlaub_ansicht", "einfach");
  const umschalter = segHtml([["einfach", "Einfach"], ["erweitert", "Erweitert"]], ansicht, {klasse: "segmitte keindruck", label: "Ansicht", klick: "urlaubAnsicht"});
  if (ansicht === "einfach") {
    return `${umschalter}<div class="gitter paar">${karteMitTitel("ur-tage-t", `Erholungsurlaub ${jahr}`, `${wertZeile(`<span class="bez">Gesamt<small>Jahresanspruch ${komma(u.anspruch)} + Übertrag ${komma(u.uebertrag)} aus ${jahr - 1}</small></span>`, komma(u.anspruch + u.uebertrag))}${zusatzZeile(u, wertZeile)}${kuerzungZeile(u, wertZeile)}
      ${wertZeile("Verbraucht", komma(u.genommen))}${fristZeilen(u, wertZeile)}${wertZeile("Verfügbar", komma(u.rest), restKlasse(u.rest))}${minusHinweis(u)}${planenKnopf(jahr)}`)}
      ${karteMitTitel("ur-gleit-t", `Gleittage ${jahr}`, `${wertZeile("Verbraucht", u.gleittage)}${wertZeile("Verfügbar", `${u.gleittage_rest} von ${u.gleittage_max}`, u.gleittage_rest === 0 ? "rot" : "")}`, {mehr: md("gleittage")})}
      ${u.familientage_aktiv ? karteMitTitel("ur-fam-t", `Familientage ${jahr}`, `${wertZeile("Verbraucht", u.familientage)}${wertZeile("Verfügbar", `${u.familientage_rest} von ${u.familientage_max}`, u.familientage_rest === 0 ? "rot" : "")}`, {mehr: md("familientage")}) : ""}</div>
      <p class="hinweis nach-karten">Anspruch, Übertrag und „Angesparter Urlaub“ änderst du unter „Erweitert“.</p>${bruecken}`;
  }
  const verlauf = u.verlauf.map(v => `<tr><td>${v.monat.slice(0, 3)}</td><td>${v.genommen || ""}</td><td${md("angespart")}>${v.angespart || ""}</td><td${md("gleittage")}>${v.gleittage || ""}</td><td>${komma(v.rest_nach)}</td></tr>`).join("");
  return `${umschalter}${karteMitTitel("ur-erh-t", `Erholungsurlaub ${jahr}`, `
    <div class="zeile"><span class="bez">Jahresanspruch<small>${u.anspruch_hand ? "von Hand" : "nach Regel"}</small></span><span class="eingabe">${stepper("u-anspruch", u.erholung, 1, 0, "Jahresanspruch in Tagen")}<button ${kl("anspruchSpeichern", jahr)}>Speichern</button></span></div>
    ${u.anspruch_hand ? `<div class="zeile"><span><small>Nach Regel wären ${esc(tage(u.anspruch_regel))}</small></span><button ${kl("anspruchNachRegel", jahr)}>Wieder nach Regel</button></div>` : ""}
    ${zusatzZeile(u, (t, v) => wertZeile(bezUnter("Zusatzurlaub", "aus den Regeln, zählt zum Anspruch"), v))}
    <div class="zeile"><span class="bez">Übertrag aus ${jahr - 1}<small>${u.uebertrag_hand ? "von Hand" : "automatisch"}</small></span>
      <span class="eingabe">${stepper("u-uebertrag", u.uebertrag, 1, 0, "Resturlaub aus dem Vorjahr in Tagen")}<button ${kl("uebertragSpeichern", jahr)}>Speichern</button></span></div>
    ${u.uebertrag_hand ? `<div class="zeile"><span><small>Automatisch wären ${tage(u.uebertrag_auto)}</small></span><button ${kl("uebertragAuto", jahr)}>Automatisch</button></div>` : ""}
    ${wertZeile("Verbraucht", komma(u.genommen))}${fristZeilen(u, wertZeile)}
    ${wertZeile(bezUnter("Resturlaub", `Anspruch + Übertrag − Verbraucht${u.frist_vorbei ? " − nach der Frist weggefallen" : ""}`), komma(u.rest), restKlasse(u.rest))}${minusHinweis(u)}
    <p class="hinweis">Der Resturlaub eines Jahres wird automatisch ins nächste Jahr übernommen (nie unter 0). Stimmt der Wert nicht, trage ihn hier von Hand ein. Die Folgejahre rechnen dann damit weiter.</p>${fristHinweis(u)}
    ${u.behalten_moeglich ? `<div class="zeile">${bezUnter(`Resturlaub ${jahr - 1} behalten`, `kein Verfall am ${u.frist ? de(u.frist).slice(0, 6) : "31.03."}, zum Beispiel ohne Hinweis des Arbeitgebers`)}
      <input type="checkbox" ${u.resturlaub_behalten ? "checked" : ""} id="u-behalten" aria-label="Resturlaub ${jahr - 1} behalten"></div>` : ""}
    ${wertZeile(bezUnter("Gleittage verbraucht", `höchstens ${u.gleittage_max} pro Jahr`), `${u.gleittage} von ${u.gleittage_max}`, "", "zeile gr", "", md("gleittage"))}
    ${wertZeile("Angesparter Urlaub verbraucht", u.angespart_genommen_jahr, "", "zeile gr", "", md("angespart"))}${planenKnopf(jahr)}`)}
  ${karteMitTitel("ur-fam-t", `Familientage ${jahr}`, `
    <div class="zeile">${bezUnter("Familientage nutzen", "10 % der Arbeitszeit gegen zusätzliche Familientage getauscht, separat beantragt")}
      <input type="checkbox" ${u.familientage_aktiv ? "checked" : ""} data-wechsel="familientageSchalten" aria-label="Familientage nutzen"></div>
    ${u.familientage_aktiv ? wertZeile("Verbraucht", `${u.familientage} von ${u.familientage_max}`) : ""}
    <div id="fam-fehler"></div>
    <p class="hinweis">Standardmäßig aus. Ist es eingeschaltet, erscheint „Familientag“ im Tag unter „Mehr“ (höchstens ${u.familientage_max} pro Jahr, ohne Sollzeit wie Urlaub).</p>`, {mehr: md("familientage")})}
  ${karteMitTitel("ur-verlauf-t", `Verlauf ${jahr}`, tabelleHtml(["Monat", "Url.", ["Angespart", md("angespart")], ["Gleittag", md("gleittage")], "Rest"], verlauf, {label: `Urlaub je Monat ${jahr}`}))}
  ${karteMitTitel("ur-konten-t", "Angesparter Urlaub (Konten)", `${konten}
    <div class="reihe"><div><label for="k-jahr">Herkunftsjahr</label>${stepper("k-jahr", jahr - 1, 1, 2000)}</div><div><label for="k-tage">Tage (max. 15)</label>${stepper("k-tage", 0, 1, 0, "Angesparter Urlaub, Tage (max. 15)")}</div></div>
    <div id="k-fehler"></div><div class="knoepfe"><button class="prim" ${kl("kontoSpeichern", jahr)}>Konto speichern</button></div>
    <p class="hinweis">Je Herkunftsjahr höchstens 15 Tage, nutzbar im Herkunftsjahr und in den drei Folgejahren. Trägst du einen Tag „Angesparter Urlaub“ ein, schlägt die App das älteste Konto vor.</p>`, {mehr: md("angespart")})}
  ${karteMitTitel("ur-frei-t", "Freie Tage", `<p class="hinweis">Freie Tage wie Brückentage legst du unter Einstellungen bei den Feiertagen an. Sie zählen wie Feiertage und senken die Soll-Arbeitstage.</p>
    <div class="knoepfe"><a class="btn" href="#/einstellungen/arbeitszeit/${jahr}">Zu den Feiertagen</a></div>`)}${bruecken}`;
}
const BRUECKE_TOP = 3;                                    // so viele beste Vorschläge stehen oben, der Rest eingeklappt (Auftrag 05.12.2026: am Handy ~27 Blöcke)
const BRUECKE_ALLE = "ho_bruecken_alle";                // Speicher: Liste „Alle Vorschläge“ aufgeklappt ("1") oder zu
const BRUECKE_STERNE_MAX = 3;                             // höchste Bewertung, gleich der obersten Stufe von urlaub.BRUECKE_STERNE
// Status des Servers (bericht._bruecke_status) als Zeichen und Text; „offen“ braucht keinen. Schon belegte Vorschläge liefert der Server nicht.
// Der Rest zählt nur Erholungsurlaub; Angesparter Urlaub steht eigens daneben und wird nie dazugezählt.
const BRUECKE_STATUS = {ueber_rest: ["!", "mehr als dein Rest an Erholungsurlaub (Angesparter Urlaub nicht mitgezählt)"]};
// Karte „Brückentage <j>“ (nur das gezeigte Jahr): oben die BRUECKE_TOP besten, je Feiertag nur einer
// (brueckeTop), darunter eingeklappt alle nach Monat gruppiert (brueckeMonate). Vorschläge kommen aus GET /urlaub/<J> (Feld brueckentage, nur ab heute).
// Mit Urlaubsplanung öffnet ein Vorschlag deren Blatt mit diesen Tagen.
function brueckenKarte(j, liste) {
  const plan = modulAn("planung") && artAn("urlaub");
  const top = brueckeTop(liste);
  const zeilen = nums => nums.map(i => brueckeZeile(liste[i], plan)).join("");
  const oben = top.length ? zeilen(top) : liste.length ? "" : leerHtml(`Keine Brückentage mehr in ${j}.`);
  const alle = liste.length > top.length ? `<details class="auf br-alle" data-merken="${BRUECKE_ALLE}"${speicher.l(BRUECKE_ALLE, "") === "1" ? " open" : ""}><summary>Alle ${liste.length} Vorschläge</summary>${brueckeMonate(liste, zeilen)}</details>` : "";
  return karteMitTitel(`ur-br-${j}-t`, `Brückentage ${j}`, `${oben}${plan && top.length ? `<p class="hinweis">Wähle einen Vorschlag, um den Urlaub einzutragen.</p>` : ""}${alle}`, {klasse: "keindruck"});   // Vorschläge sind Bedienung, kein Stand: im Druck füllten sie Seiten (Abnahme 30.11.2026)
}
// Nummern der BRUECKE_TOP besten Vorschläge nach rang des Servers, nur die mit beste (der Server wählt je Feiertag einen, bericht._bruecke_beste);
// Varianten desselben Feiertags nur unter „Alle Vorschläge“, auch wenn oben dann weniger stehen (Entscheidung des Entwicklers 13.12.2026,
// ersetzt das Auffüllen auf drei vom 06.12.2026: dort stand Allerheiligen zweimal oben).
function brueckeTop(liste) {
  return liste.map((b, i) => i).filter(i => liste[i].beste).sort((a, b) => liste[a].rang - liste[b].rang).slice(0, BRUECKE_TOP);
}
// „Alle Vorschläge“ nach Monat des ersten Urlaubstags (er liegt immer im Jahr der Karte, die freien Tage davor auch mal im Vorjahr), je Monat
// eine Überschrift „Dezember 2026“, Monate aufsteigend, innerhalb in der Reihenfolge des Servers (Datum); zeilen(nummern) zeichnet die Zeilen.
function brueckeMonate(liste, zeilen) {
  const monate = new Map();
  for (const i of liste.map((b, i) => i).sort((a, b) => liste[a].urlaub[0].slice(0, 7).localeCompare(liste[b].urlaub[0].slice(0, 7)))) {
    const m = liste[i].urlaub[0].slice(0, 7);
    monate.set(m, [...(monate.get(m) || []), i]);
  }
  return [...monate].map(([m, nums]) => `<h3 class="unter br-monat">${MONATE[+m.slice(5) - 1]} ${m.slice(0, 4)}</h3>${zeilen(nums)}`).join("");
}
// Eine Zeile eines Vorschlags: Name (ohne Namen der Zeitraum, dann nicht doppelt), Sterne (mit Text für den Screenreader), Zeitraum der Urlaubstage,
// „3 Urlaubstage · 10 Tage am Stück“, die geschenkten Tage (Text des Servers, grün nur zusätzlich zum „+“), Status.
// Antippbar nur mit Urlaubsplanung; „mehr als dein Rest an Erholungsurlaub“ bleibt antippbar, das Blatt warnt selbst
// (Angesparter Urlaub oder Gleittage sind dort wählbar). Der Knopf trägt erste und letzte Urlaubstage selbst, denn die gemerkte Seite (ho_seite_…)
// steht schon da, bevor die frische gezeichnet ist (Befund Debugging 05.12.2026).
function brueckeZeile(b, plan) {
  const [zeichen, statusText] = BRUECKE_STATUS[b.status] || [];
  const sterne = `<span class="br-sterne" aria-hidden="true">${"★".repeat(b.sterne)}${"☆".repeat(Math.max(0, BRUECKE_STERNE_MAX - b.sterne))}</span><span class="sr">, ${b.sterne} von ${BRUECKE_STERNE_MAX} Sternen</span>`;
  const status = statusText ? `<span class="br-status ${b.status}">${zeichen ? `<span aria-hidden="true">${zeichen}</span> ` : ""}${statusText}</span>` : "";
  const inhalt = `<span class="br-kopf"><b>${esc(b.name || b.zeitraum)}</b>${sterne}</span>${b.name ? `<span class="br-zeit">${esc(b.zeitraum)}</span>` : ""}
    <span class="br-ertrag">${b.tage} Urlaubstag${b.tage > 1 ? "e" : ""} · ${b.frei} Tage am Stück</span>${b.geschenkt_text ? `<span class="br-geschenkt">${esc(b.geschenkt_text)}</span>` : ""}${status}`;
  return plan ? `<button type="button" class="zeile bruecke" ${kl("brueckeEintragen", b.urlaub[0], b.urlaub.at(-1))}>${inhalt}</button>` : `<div class="zeile bruecke">${inhalt}</div>`;
}
// Öffnet das Blatt „Urlaub planen“ mit Art Urlaub vom ersten (von) bis zum letzten Urlaubstag (bis, JJJJ-MM-TT) eines Brückentage-Vorschlags.
function brueckeEintragen(von, bis) {
  planArt = "urlaub"; planAngespart = 0; planVon = von; planBis = bis;
  return planBlattOeffnen();
}
// Geplante Zeiträume (GET /api/planung) für Liste, Kalenderdatei und Löschen; das Blatt selbst steht im Baustein planblatt.js.
let planZeiten = [];
// Knopf „Urlaub planen“ in der Karte Erholungsurlaub (UX-Prüfung 05.12.2026, Punkt 2: vorher unten in „Geplant“), nur mit Urlaubsplanung und nicht für ein vergangenes Jahr j (das Blatt plant immer ab heute); gebunden in urlaubBinden.
const planenKnopf = j => modulAn("planung") && j >= +planHeute().slice(0, 4) ? `<div class="knoepfe"><button type="button" class="prim pl-neu">Urlaub planen</button></div>` : "";
// Abschnitt „Urlaubsplanung“ der Urlaub-Seite: die geplanten Zeiträume mit Kalenderdatei; der Knopf zum Blatt steht in der Karte Erholungsurlaub (planenKnopf).
async function seitePlanung() {
  const j = +planHeute().slice(0, 4), u0 = window.urlaubDaten?.jahr === j ? window.urlaubDaten : null;   // eben von urlaubKarten geholt: nicht noch einmal
  const [u, p] = await Promise.all([u0 || api("GET", `/urlaub/${j}`), api("GET", "/planung")]);
  planZeiten = p.zeitraeume; planFamilie = u.familientage_aktiv;
  window.nachher = planKalenderLink;
  return karteMitTitel("ur-plan-t", "Geplant", planListe());
}
// Liste der geplanten Zeiträume mit Haken für die Kalenderdatei. Arten abgeschalteter Module (z. B. Gleittage) zeigt sie nicht;
// die Nummer data-i bleibt die in planZeiten (Löschen, Kalenderdatei).
function planListe() {
  const sichtbar = planZeiten.map((x, i) => [x, i]).filter(([x]) => artAn(x.art));
  if (!sichtbar.length) return leerHtml("Noch nichts geplant.");
  const nz = sichtbar.map(([x, i]) => `<div class="zeile plan-zeile"><label class="plan-wahl"><input type="checkbox" class="pl-haken" data-i="${i}" checked data-wechsel="planKalenderLink"><span><b>${esc(planBereich(x))}</b><br><small>${esc(x.titel)} · ${esc(tage(x.tage))}</small></span></label>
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
// Löscht einen geplanten Zeitraum nach Rückfrage und bietet Rückgängig an.
async function planLoeschen(i) {
  const x = planZeiten[i];
  if (!(await frage(`${x.titel} ${planBereich(x)} (${tage(x.tage)}) löschen?`, "Zeitraum löschen", true))) return;
  try { planErgebnis(await api("DELETE", `/planung/${x.von}_${x.bis}_${x.art}`)); } catch (e) { toastFehler(e.message); }
}
// Schaltet „Resturlaub behalten“ für das Jahr (Angestellte: kein Verfall des Übertrags am 31.03.).
const resturlaubBehalten = an => urlaubSetzen("#u-uebertrag", {resturlaub_behalten: an});
// Bindet nach dem Zeichnen den Schalter „Resturlaub behalten“ (nicht in der Tabelle WECHSEL von anlauf.js: er gehört nur zu dieser Seite);
// „Urlaub planen“ (planenKnopf) gleich mit, nicht erst nach der Urlaubsplanung (lädt nachher, kann fehlschlagen).
function urlaubBinden() {
  const e = $("#u-behalten"); if (e) e.onchange = () => resturlaubBehalten(e.checked);
  document.querySelectorAll(".pl-neu").forEach(b => { b.onclick = planBlattOeffnen; });
}
// Wechselt die Ansicht der Urlaubsseite (einfach oder erweitert).
function urlaubAnsicht(a) { speicher.s("ho_urlaub_ansicht", a); zeigen(); }
// Speichert nur die übergebenen Änderungen des Urlaubs für das Jahr und zeichnet neu; der Dienst behält alles andere. Der Anspruch geht nur nach einer
// Eingabe mit, sonst folgte das Jahr nicht mehr der Regel. Rückgabe: Antwort des Dienstes. `kartenJahr` ist das
// Jahr der Karte, aus der die Eingabe stammt (Knopf trägt es); passt es nicht zu `jahr`, bricht es ohne Anfrage ab,
// denn die gemerkte Seite #/urlaub trägt kein Jahr. Fehler (auch ohne Verbindung) gehen an den Aufrufer.
async function urlaubPut(extra, kartenJahr = jahr) {
  if (kartenJahr !== jahr) throw new Error(SEITE_LAEDT_NOCH);
  const r = await api("PUT", "/urlaub", {jahr, ...extra}); zeigen();
  return r;
}
// Speichert eine Änderung des Urlaubs und meldet das Ergebnis; Fehler erscheinen in der Karte des Feldes.
const urlaubSetzen = async (feld, extra, gespeichert = "Gespeichert.", kartenJahr = jahr) => { try { await urlaubPut(extra, kartenJahr); toast(gespeichert); } catch (e) { kartenFehler(feld, e.message); } };
// Speichert den Übertrag aus dem Vorjahr von Hand.
const uebertragSpeichern = j => urlaubSetzen("#u-uebertrag", {uebertrag: $("#u-uebertrag").value}, undefined, j);
// Setzt den Übertrag wieder auf automatisch.
const uebertragAuto = j => urlaubSetzen("#u-uebertrag", {uebertrag: null}, undefined, j);
// Speichert den Jahresanspruch. Der Text geht roh hinaus: Ein leeres Feld lehnt der Dienst ab, als Zahl wären es 0 Tage.
const anspruchSpeichern = j => urlaubSetzen("#u-anspruch", {anspruch: $("#u-anspruch").value}, undefined, j);
// „Wieder nach Regel“: Der eigene Anspruch fällt weg, das Jahr folgt der Regel „Urlaubstage pro Jahr“; danach steht die Rückgängig-Leiste da.
async function anspruchNachRegel(j) {
  try { const r = await urlaubPut({anspruch: null}, j); if (!rueckgaengigZeigen(r)) toast("Gespeichert."); } catch (e) { kartenFehler("#u-anspruch", e.message); }
}
const KONTO_TAGE_FEHLER = "Tage: mehr als 0 bis 15";
// Speichert ein Konto für angesparten Urlaub (Herkunftsjahr und Tage).
// Leere oder 0 Tage lehnt sie ab: Der Dienst löschte damit ein Konto ohne Rückfrage, Löschen geht nur über ✕.
async function kontoSpeichern(j) {
  const tage = zahlFeld("#k-tage");
  if (!(tage > 0)) return kastenFehler($("#k-fehler"), KONTO_TAGE_FEHLER);
  try { await urlaubPut({konten: [{herkunft: zahlFeld("#k-jahr"), tage}]}, j); toast("Gespeichert."); } catch (e) { kastenFehler($("#k-fehler"), e.message); }
}
// Löscht das Konto eines Herkunftsjahrs, nach Rückfrage.
async function kontoLoeschen(h, j) { if ((await frage(`Konto aus ${h} löschen?`, "Konto löschen", true))) await urlaubSetzen("#k-jahr", {konten: [{herkunft: h, tage: 0}]}, "Konto gelöscht.", j); }
