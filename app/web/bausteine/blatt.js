"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Das Blatt ist ein Dialog: Die Seite dahinter ist gesperrt (inert), der Fokus geht ins Blatt und beim Schließen zurück zum Knopf, der es geöffnet hat.
let blattVon = null;
// Safari (iPhone, Mac) fokussiert beim Tippen auf einen Knopf nicht: Ohne den gemerkten Tipp ginge der Fokus nach dem Schließen an das vorher
// fokussierte Element (#inhalt, #titel) statt an den Knopf (Funde 08.12.2026 Nr. 17). Ein Fokuswechsel danach zählt wieder.
const BLATT_AUSLOESER = "button, a[href], summary, [role=button]";
let blattGeklickt = null;
// Merkt beim Tipp (click, Erfassungsphase) das angetippte Bedienelement; ein Tipp daneben vergisst es.
function blattKlickMerken(e) { blattGeklickt = e.target?.closest?.(BLATT_AUSLOESER) || null; }
// Fokuswechsel (focusin): Ab jetzt gilt das fokussierte Element als Auslöser, der gemerkte Tipp ist vergessen.
function blattFokusGewechselt() { blattGeklickt = null; }
// Auslöser eines neuen Blatts: der gemerkte Tipp, wenn der Knopf noch da ist, sonst das fokussierte Element.
const blattAusloeser = () => blattGeklickt?.isConnected ? blattGeklickt : document.activeElement;
// Nie gesperrt: das Blatt selbst und die Meldungen (toast, Rückgängig), sonst fehlten sie im Barrierefreiheits-Baum und der Screenreader sagte sie nicht an.
const BLATT_FREI = ["blatt", "toast", "rueck"];
// Klasse der Starttafel bei einer Absturzmeldung; dieselbe setzt mobil/web/start.js (Test test_absturzmeldung_bleibt_gesperrt hält beide gleich).
const TAFEL_FEHLER = "fehler";
// Sperrt die Seite hinter dem Blatt (inert), solange das Blatt offen ist. Steht die Absturzmeldung (#start.fehler) davor, bleibt ihre Sperre unberührt.
function blattSperre(offen) { if (document.querySelector("#start." + TAFEL_FEHLER)) return; for (const k of document.body.children) if (!BLATT_FREI.includes(k.id)) k.inert = offen; }
// ---- Blattvorlage (Plan 09.12.2026, D22): Jedes Blatt beginnt mit seinem Titel (h3) und endet mit seiner Knopfreihe (.knoepfe). Daraus wird ein fester
// Kopf (Titel, eine Zeile .blatt-unter darunter, Knöpfe .blatt-kopf-knopf, Schließen-X) und ein fester Fuß; die Aufrufer bleiben, wie sie sind. Aussehen nur über Klassen und Token.
const BLATT_X_NAME = "Schließen";
const BLATT_X_SVG = '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg>';
// Baut Kopf und Fuß im Inhalt inh (#blatt-inh). Eine Rückfrage (frage) bekommt kein X: Ihr sicherer Knopf ist die einzige Antwort „nein“.
function blattVorlage(inh) {
  const titel = inh.querySelector(":scope>h3"), fuss = inh.lastElementChild;
  if (titel) {
    const kopf = document.createElement("div");
    kopf.className = "blatt-kopf";
    titel.before(kopf);
    kopf.append(titel);
    if (kopf.nextElementSibling?.classList.contains("blatt-unter")) kopf.append(kopf.nextElementSibling);
    kopf.append(...inh.querySelectorAll(":scope>.blatt-kopf-knopf"));   // Knöpfe neben dem Titel (‹ › im Tag-Blatt) kleben mit ihm oben
    if (!inh.querySelector(":scope>.frage-knoepfe")) {
      const x = document.createElement("button");
      x.type = "button"; x.className = "blatt-x"; x.setAttribute("aria-label", BLATT_X_NAME); x.innerHTML = BLATT_X_SVG; x.onclick = () => blattZu();
      kopf.append(x);
    }
  }
  if (fuss?.classList.contains("knoepfe")) fuss.classList.add("blatt-fuss");
  if (fuss?.querySelector(".prim") && !fuss.classList.contains("frage-knoepfe")) (inh.querySelector(":scope>.blatt-kopf") || inh.firstChild)?.after(blattStandBereich());   // schon da, damit Screenreader den späteren Text ansagen; nicht in einer Rückfrage
}
// Satz im Statusbereich eines Blatts bei „Neuer Stand“ (blattStandHinweis, grundlage.js).
const BLATT_STAND_TEXT = "<b>Neuer Stand</b> · Ein anderes Gerät hat etwas geändert. Beim Speichern fragt die App nach.";
// Gilt für das offene Blatt: Neuzeichnen (Monat wechseln, Tag blättern) behält den Hinweis; Schließen setzt es zurück.
let blattStandGemeldet = false;
// Statusbereich eines Blatts mit Speichern, leer oder (nach „Neuer Stand“, auch nach dem Neuzeichnen) mit dem Satz.
function blattStandBereich() {
  const p = document.createElement("p"); p.className = "blatt-stand"; p.setAttribute("role", "status");
  if (blattStandGemeldet) p.innerHTML = BLATT_STAND_TEXT;
  return p;
}
// Verlauf (Zurück im Browser, Wischgeste, Android-Taste, Alt+←): Das offene Blatt hat einen eigenen Eintrag mit derselben Adresse, Zurück schließt nur das Blatt.
// Ohne ihn sprang Zurück zur Seite davor, meist zum Live-Stand (Fehlermeldung 22.11.2026). verlauf: Adresse, Art und Tiefe des Eintrags, auf dem die Seite steht.
// Tiefe = Seiten der App vor diesem Eintrag (im Zustand des Eintrags, übersteht Neuladen); 0 heißt: Der Zurück-Knopf führt zum Live-Stand statt aus der App.
let verlauf = {adresse: location.href, blatt: false, tiefe: 0};
// Merkt den Eintrag, auf dem die Seite jetzt steht (nach Seitenwechsel oder Schritt im Verlauf).
function verlaufMerken() { verlauf = {adresse: location.href, blatt: !!history.state?.blatt, tiefe: history.state?.tiefe || 0}; }
// Seitenwechsel (hashchange): Ein neuer Eintrag hat noch keinen Zustand und bekommt die Tiefe der Seite davor plus eins; ein Schritt im Verlauf trifft einen gezählten.
function seiteImVerlauf() {
  if (!history.state) history.replaceState({tiefe: seiteStand.tiefe + 1}, "");   // nicht verlauf: Chrome meldet auch hier popstate, da steht schon der neue Eintrag ohne Tiefe
  verlaufMerken();
}
// Die zuletzt gezeichnete Seite im Verlauf (Adresse und Tiefe): Dorthin geht „Weiter bearbeiten“ zurück, wenn der Seitenwechsel schon geschehen ist.
let seiteStand = {adresse: location.href, tiefe: history.state?.tiefe || 0};
let seiteZurueck = null;                                   // wartet auf das hashchange des eigenen Schritts zurück (zeichnet nichts)
const SEITE_ZURUECK_WARTE_MS = 1000;                        // der Browser meldet den Schritt zurück zügig; danach geht es auch ohne Meldung weiter
// Geht im Verlauf zurück auf die gezeichnete Seite (ein neuer Eintrag ohne Zustand: einen Schritt, sonst der Unterschied der Tiefen); bei gleicher
// Tiefe (Eintrag eines Blatts) wird nur die Adresse ersetzt. Das Versprechen endet nach dem hashchange dieses Schritts.
function seiteZurueckGehen() {
  const neu = history.state?.tiefe, schritt = neu === undefined ? -1 : seiteStand.tiefe - neu;
  return new Promise(fertig => {
    if (!schritt) { history.replaceState(history.state, "", seiteStand.adresse); return fertig(); }
    const frist = setTimeout(() => { seiteZurueck = null; fertig(); }, SEITE_ZURUECK_WARTE_MS);
    seiteZurueck = () => { clearTimeout(frist); fertig(); };
    history.go(schritt);
  });
}
// Seitenwechsel mit ungespeicherter Eingabe: erst zurück auf die alte Seite (Eingaben, Adresse und Fokus bleiben stehen), dann die Rückfrage.
// „Weiter bearbeiten“ lässt es dabei; „Änderungen verwerfen“ löscht den Merker und öffnet das Ziel neu (hashchange zeichnet).
async function seiteVerlassenFragen() {
  const ziel = location.hash, fokus = document.activeElement;
  await seiteZurueckGehen();
  if (!(await eingabenVerwerfenFrage())) { if (fokus?.isConnected) fokus.focus({preventScroll: true}); return; }
  delete $("#inhalt").dataset.geaendert;
  location.hash = ziel;
}
// Zurück über den Eintrag des Blatts hinaus: Chrome überspringt Einträge, auf denen die Person nichts getippt hat, das zweite Zurück nach der Rückfrage
// landet so auf der Seite davor. Hat das Blatt ungespeicherte Eingaben, geht es wieder vor, und dann gilt dasselbe wie bei Zurück (blattVerlauf).
async function blattBehalten() {
  await seiteZurueckGehen();
  blattZu(); if (blattOffen()) blattEintrag();
}
// Seitenwechsel (hashchange, auch von „?“): eigener Schritt zurück zeichnet nichts, eine abweichende Eingabe fragt, sonst wird die neue Seite gezeichnet.
function seiteGewechselt() {
  if (seiteZurueck) { const r = seiteZurueck; seiteZurueck = null; r(); return; }
  if (blattOffen() && (blattWache || blattZuRueck) && history.state?.tiefe < seiteStand.tiefe) { blattBehalten(); return; }
  if (eingabeAbweichend()) { seiteVerlassenFragen(); return; }
  if (blattZuRueck) { const r = blattZuRueck; blattZuRueck = null; r(); }
  blattZuOhneFrage(); seiteImVerlauf(); seiteStand = {adresse: location.href, tiefe: history.state?.tiefe || 0}; zeigen();
}
// Legt den Eintrag des Blatts an (gleiche Adresse und Tiefe, kein hashchange).
function blattEintrag() { history.pushState({blatt: true, tiefe: verlauf.tiefe}, ""); verlaufMerken(); }
// Ist das Blatt offen?
const blattOffen = () => $("#blatt").classList.contains("auf");
// Schritt im Verlauf (popstate). Gleiche Adresse heißt: Schritt vom Eintrag eines Blatts. Ist es offen, schließt es (eine Rückfrage darüber zuerst,
// das Blatt bekommt dann wieder einen Eintrag); war es schon per Knopf zu, gleich einen Schritt weiter, sonst bliebe dieser Druck ohne Wirkung.
// Andere Adresse: Seitenwechsel, den zeichnet hashchange.
function blattVerlauf() {
  const vorher = verlauf;
  verlaufMerken();
  if (location.href !== vorher.adresse) return;
  if (blattOffen()) { blattZu(); if (blattOffen()) blattEintrag(); }
  else if (vorher.blatt) history.back();
}
// Enter in einem Feld des Blatts oder der Tag-Spalte (U22, Plan 09.12.2026): Im Tagesblatt (Knopf #e-ok) geht es zum nächsten Feld, erst im letzten
// speichert es, sonst speicherte ein Enter nach „Kommen“ den halben Tag. Andere Blätter speichern wie bisher sofort, Strg+Enter (⌘+Enter) aus jedem
// Feld (auch Auswahl und Haken). Gehaltenes Enter (repeat) zählt nicht, sonst liefe es durch alle Felder bis zum Speichern.
const ENTER_FELD = ":is(#blatt, #tag-daneben) input:not([type=checkbox])", STRG_ENTER_FELD = ":is(#blatt, #tag-daneben) :is(input, select, textarea)";
const ENTER_ZIELE = "input:not([type=checkbox]):not([type=hidden])";
// Nächstes Feld nach feld unter wurzel, das sich bedienen lässt (sichtbar, nicht gesperrt, nicht nur lesbar), sonst null.
function naechstesFeld(wurzel, feld) {
  const felder = [...wurzel.querySelectorAll(ENTER_ZIELE)].filter(f => f === feld || (!f.disabled && !f.readOnly && f.getClientRects().length));
  return felder[felder.indexOf(feld) + 1] || null;
}
// Taste e im Blatt: true, wenn Enter verarbeitet ist (Fokus weiter oder Hauptknopf nach blur, damit die Felder vorher normalisiert sind).
function enterImBlatt(e) {
  const feld = document.activeElement, strg = e.ctrlKey || e.metaKey;
  if (e.key !== "Enter" || e.repeat || !feld?.matches(strg ? STRG_ENTER_FELD : ENTER_FELD)) return false;
  const wurzel = feld.closest("#blatt.auf, #tag-daneben"), prim = wurzel?.querySelector(".knoepfe button.prim");
  if (!prim) return false;
  e.preventDefault();
  const weiter = !strg && wurzel.querySelector("#e-ok") && naechstesFeld(wurzel, feld);
  if (weiter) weiter.focus(); else { feld.blur(); prim.click(); }
  return true;
}
// Kopf und Fuß des Blatts kleben; ihre Höhen gehen als Rollrand ins CSS (scroll-padding): Ein fokussiertes Feld rollt so über einen höheren Fuß
// (dritte Zeile „Speichern und weiter“, Querformat) und nicht dahinter; die feste Schätzung im CSS gilt nur, solange es nichts zu messen gibt.
// Der Beobachter meldet jede Änderung der Höhe (Drehen, Tastatur, spätere Zeilen), auch wenn das Blatt schon gezeichnet ist.
const blattRandBeobachter = new ResizeObserver(() => {
  const inh = $("#blatt-inh"), mass = e => e ? e.offsetHeight + "px" : "";
  inh.style.setProperty("--blatt-fuss-hoehe", mass(inh.querySelector(".blatt-fuss")));
  inh.style.setProperty("--blatt-kopf-hoehe", mass(inh.querySelector(".blatt-kopf")));
});
// Beobachtet Kopf und Fuß des eben gezeichneten Blatts (die alten Elemente sind weg).
function blattRandMerken() {
  blattRandBeobachter.disconnect();
  ["--blatt-fuss-hoehe", "--blatt-kopf-hoehe"].forEach(n => $("#blatt-inh").style.removeProperty(n));   // ohne Kopf oder Fuß gilt wieder die Schätzung im CSS
  $("#blatt-inh").querySelectorAll(".blatt-kopf, .blatt-fuss").forEach(e => blattRandBeobachter.observe(e));
}
// Öffnet das Blatt (Dialog) mit dem gegebenen HTML; der Fokus geht ins Blatt. Eine offene Rückfrage endet dabei mit nein.
function blatt(html) {
  rueckfrageBeenden();
  const inh = $("#blatt-inh"), warOffen = $("#blatt").classList.contains("auf");
  if (!warOffen) blattVon = blattAusloeser();
  inh.innerHTML = html; blattVorlage(inh); beschriften(inh);
  blattWache = null; inh.oninput = null;                    // neuer Inhalt: wer Eingaben schützt, meldet sich danach mit blattWachen an
  inh.setAttribute("aria-label", inh.querySelector("h3")?.textContent || "Eingabe");
  $("#blatt").classList.add("auf"); blattSperre(true); blattRandMerken();
  if (!warOffen && !verlauf.blatt) blattEintrag();          // ein per Knopf geschlossenes Blatt hinterlässt seinen Eintrag: wieder benutzen
  // das Blatt selbst, kein Feld: am Handy soll die Tastatur nicht aufspringen. Auch bei offenem Blatt, wenn der fokussierte Knopf mit dem alten Inhalt verschwand
  if (!inh.contains(document.activeElement)) inh.focus({preventScroll: true});
}
// Schließen verwirft nie ungefragt (Auftrag 05.12.2026): Ein Blatt mit Eingaben meldet sich mit blattWachen(fragen) an. Ab der ersten Eingabe
// fragen der Knopf zum Schließen, Esc, Tipp daneben und Zurück erst mit fragen() (eine Rückfrage per frage); bei nein bleibt das Blatt samt Eingaben.
let blattWache = null;
// Meldet das offene Blatt an: Die erste Eingabe darin (nicht in einer Rückfrage darüber) stellt die Rückfrage fragen scharf.
function blattWachen(fragen) { $("#blatt-inh").oninput = () => { if (!blattZuRueck) blattWache = fragen; }; }
// Schließt das Blatt ohne Rückfrage, etwa nach dem Speichern: die Eingaben sind dann gesichert.
function blattZuOhneFrage() { blattWache = null; blattZu(); }
// Eigene Rückfrage statt des Browser-Dialogs: passt zu Hell/Dunkel und Akzentfarbe, zeigt in den Apps keine Herkunftszeile, die gefährliche Wahl ist rot.
// Esc, Tipp daneben, Zurück und der sichere Knopf heißen nein; der Fokus steht auf dem sicheren Knopf, ein versehentliches Enter löscht also nichts.
// Beide Knöpfe nennen den Gegenstand („Änderungen verwerfen“ / „Weiter bearbeiten“): ein nacktes „Verwerfen“ lasen Nutzer als „dieses Fenster weg“.
let blattZuRueck = null;
const FRAGE_NEIN = "Abbrechen";
const FRAGE_ZURUECK = "Zurück";   // sicherer Knopf einer Rückfrage aus einem Blatt mit Eingaben: „Abbrechen“ läse sich wie „Bearbeiten abbrechen“
// Doppeltipp und Durchtippen: Der zweite Tipp auf den Knopf, der die Rückfrage geöffnet hat, darf nicht bestätigen. Nur echte Tipps (detail > 0),
// Tastatur und Screenreader lösen mit detail 0 aus und gehen sofort.
const FRAGE_SPERRE_MS = 350;
// Rückfrage als Blatt; liefert ein Versprechen: true bei Bestätigen, false bei nein (sicherer Knopf, Esc, Tipp daneben, Zurück).
// ja: Text des Knopfs, der handelt; gefahr: zerstörend (rot, mit Tippsperre); nein: Text des sicheren Knopfs.
// haken (optional, {text, merken}) zeigt ein Ankreuzfeld; merken() läuft nur, wenn es angekreuzt ist und die Person bestätigt.
// blattBleibt: Auch bei „ja“ kommt das Blatt darunter samt Eingaben zurück; der Aufrufer schließt es, wenn sein Vorgang gelungen ist.
function frage(text, ja, gefahr = false, haken = null, nein = FRAGE_NEIN, blattBleibt = false) {
  rueckfrageBeenden();                                      // vor dem Merken: sonst käme bei nein die alte Rückfrage statt des Blatts darunter zurück
  return new Promise(ok => {
    // Steht schon ein Blatt offen (Stempeluhr, Abschnitt), bleibt es bei nein samt Eingaben stehen: Knoten merken statt neu zeichnen
    const inh = $("#blatt-inh"), vorher = $("#blatt").classList.contains("auf") ? {knoten: [...inh.childNodes], name: inh.getAttribute("aria-label"), fokus: document.activeElement, wache: blattWache, eingabe: inh.oninput} : null;
    const [titel, ...rest] = text.split("\n\n");
    blatt(`<h3>${esc(titel)}</h3>${rest.map((x, i) => `<p class="frage-text" id="frage-text-${i}">${esc(x).replace(/\n/g, "<br>")}</p>`).join("")}${haken ? `<label class="frage-haken"><input type="checkbox" id="frage-haken">${esc(haken.text)}</label>` : ""}
      <div class="knoepfe frage-knoepfe"><button type="button" class="${gefahr ? "gef" : "prim"}" id="frage-ja">${esc(ja)}</button><button type="button" id="frage-nein">${esc(nein)}</button></div>`);
    inh.setAttribute("role", "alertdialog");
    if (rest.length) inh.setAttribute("aria-describedby", rest.map((x, i) => "frage-text-" + i).join(" "));   // mit dem Titel liest der Screenreader auch die Folgen vor
    // Beendet die Rückfrage mit der Antwort; bei „nein“ (mit blattBleibt immer) kommt ein zuvor offenes Blatt samt Eingaben zurück (liefert true, wenn es offen bleibt).
    const ende = antwort => {
      blattZuRueck = null; inh.setAttribute("role", "dialog"); inh.removeAttribute("aria-describedby");
      const zurueck = !!vorher && (!antwort || blattBleibt);
      if (zurueck) {
        inh.replaceChildren(...vorher.knoten); inh.setAttribute("aria-label", vorher.name || "Eingabe"); blattWache = vorher.wache; inh.oninput = vorher.eingabe;
        blattRandMerken();                                               // der Beobachter hing an Kopf und Fuß der Rückfrage
        if (blattStandGemeldet) blattStandHinweis();                      // „Neuer Stand“ kam, während die Rückfrage offen war (grundlage.js)
        if (vorher.fokus?.isConnected) vorher.fokus.focus({preventScroll: true});
      }
      ok(antwort);
      return zurueck;                                                     // true: das Blatt bleibt offen
    };
    blattZuRueck = () => ende(false);
    const frei = Date.now() + (gefahr ? FRAGE_SPERRE_MS : 0);
    $("#frage-ja").onclick = e => { if (e?.detail && Date.now() < frei) return; if (haken && $("#frage-haken").checked) haken.merken(); if (!ende(true)) blattZu(); };
    $("#frage-nein").onclick = () => blattZu();
    $("#frage-nein").focus({preventScroll: true});
  });
}
// Beendet eine offene Rückfrage mit nein; ohne das hinge ihr Versprechen, und Rolle und aria-describedby blieben am neuen Inhalt (Barriere-Rundgang 06.12.2026).
// Liefert true, wenn danach ein Blatt darunter samt Eingaben offen bleibt.
function rueckfrageBeenden() { const r = blattZuRueck; blattZuRueck = null; return !!r && r(); }
// Schließt das Blatt und gibt den Fokus zurück an den Knopf, der es geöffnet hat; eine verdeckte Rückgängig-Leiste läuft danach weiter.
// Hat es ungesicherte Eingaben (blattWache), fragt es erst.
function blattZu() {
  if (!$("#blatt").classList.contains("auf")) return;
  if (rueckfrageBeenden()) return;
  if (blattWache) { blattWache(); return; }                // die Rückfrage schließt bei ja selbst (blattZu ohne Wache), bei nein kommt die Wache zurück
  $("#blatt").classList.remove("auf"); blattSperre(false); blattStandGemeldet = false;
  if (blattVon?.isConnected) blattVon.focus({preventScroll: true});
  blattVon = blattGeklickt = null;                         // ein Tipp im Blatt gilt nie als Auslöser des nächsten
  rueckNachBlatt();
}
// ---- Rückweg aus der Hilfe (Hilferunde 23.11.2026): Das „?“ merkt im Eintrag der Seite die Scrollposition (y) und legt den Eintrag der Hilfe selbst an,
// mit dem Namen der Seite (hilfeVon). Beides steht im Verlauf und übersteht Neuladen. „Zurück zu <Seite>“ und die Zurück-Taste gehen denselben Schritt.
// Öffnet die Hilfe-Adresse ziel als neuen Eintrag (wie ein Link, hashchange zeichnet) und merkt Scrollposition und Namen der Seite, von der das „?“ kam.
function hilfeOeffnen(ziel, name) {
  history.replaceState({...history.state, y: Math.round(scrollY)}, "");
  history.pushState({tiefe: verlauf.tiefe + 1, hilfeVon: name}, "", ziel);
  dispatchEvent(new HashChangeEvent("hashchange"));         // pushState meldet keinen Seitenwechsel, anlauf.js zeichnet auf hashchange
}
// Name der Seite für „Zurück zu …“, wenn dieser Eintrag über „?“ entstand; sonst leer.
const hilfeRueckName = () => history.state?.hilfeVon || "";
// Aktion „Zurück zu <Seite>“: ein Schritt zurück im Verlauf, wie die Zurück-Taste.
const hilfeZurueck = () => history.back();
// Gemerkte Scrollposition des Eintrags (einmal: sie wird dabei entfernt, Tiefe und Blatt bleiben) oder null.
function scrollGemerkt() {
  const {y, ...rest} = history.state || {};
  if (typeof y !== "number") return null;
  history.replaceState(rest, "");
  verlaufMerken();
  return y;
}

// ---- „?“ neben dem Seitentitel (Hilferunde 23.11.2026): öffnet die Hilfe beim Abschnitt der Seite und merkt den Rückweg (bausteine/blatt.js).
// Abschnitt je Seite, Unterseiten als „seite/unter“ (fehlt eine, gilt die Seite); Ersatz, wenn der Abschnitt in dieser Fassung ausgeblendet ist.
const HILFE_ZU_SEITE = {start: "uebersicht_karten", tag: "tag_blatt", woche: "buchen", monat: "monat_raster", suche: "suche_tage", horest: "spielraum", jahr: "jahresrueckblick", urlaub: "urlaub", krank: "krank", sondertage: "sondertage", monatsnachweis: "monatsnachweis", export: "exporte", steuer: "uebersicht", sicherung: "sicherung", sync: "sync", einstellungen: "gueltigkeit", "einstellungen/arbeitszeit": "abschnitte", "einstellungen/person": "startwerte", "einstellungen/aussehen": "aussehen", "einstellungen/module": "module", "einstellungen/geraete": "sync", "einstellungen/ueber": "update"};
const HILFE_ERSATZ = {steuer: ["quote"], horest: ["quote"], jahr: ["quote"], woche: ["tag_blatt"], "einstellungen/geraete": ["personen", "umzug"], "einstellungen/ueber": ["fehlerprotokoll"]};
const HILFE_GRUND = "aufbau";                                        // letzter Ersatz: wie die App aufgebaut ist (immer sichtbar)
// Abschnitt der Hilfe für eine Seite und Unterseite: der eigene, sonst der erste sichtbare Ersatz, sonst HILFE_GRUND (hilfeSichtbar aus seiten/hilfe.js).
function hilfeZiel(seite, unter = "") {
  const schluessel = unterseiteName(seite, unter) ? seite + "/" + unter : seite;
  return [HILFE_ZU_SEITE[schluessel] || HILFE_ZU_SEITE[seite], ...(HILFE_ERSATZ[schluessel] || [])].find(s => s && hilfeSichtbar(s)) || HILFE_GRUND;
}
// Setzt das „?“ für die gezeigte Seite: Name für den Screenreader; ohne Modul Hilfe weg, auf der Hilfe selbst unsichtbar mit freiem Platz (feste Plätze).
function hilfeKnopfSetzen(seite) {
  const k = $("#titel-hilfe");
  k.hidden = seiteWeg("hilfe");
  k.classList.toggle("leer-platz", seite === "hilfe");
  k.setAttribute("aria-label", "Hilfe zu " + fensterTitel(seite));
}
// Aktion des „?“: Hilfe beim Abschnitt der gezeigten Seite öffnen, Rückweg mit Namen der Seite merken.
function hilfeZuSeite() {
  const seite = seitenName();
  hilfeOeffnen("#/hilfe/" + hilfeZiel(seite, hashTeile()[1] || ""), fensterTitel(seite));
}
// Klick auf „Hilfe“ in der Seitenleiste: Am Rechner fehlt das „?“, darum öffnet der Eintrag den Abschnitt zur gezeigten Seite.
// Auf der Hilfe selbst und mit Zusatztaste (neuer Tab) bleibt er ein gewöhnlicher Link.
function navHilfe(e) {
  if (seitenName() === "hilfe" || e.ctrlKey || e.metaKey || e.shiftKey) return;
  e.preventDefault();
  $("#titel-hilfe").click();   // über die Aktion des „?“ wie #menue-hilfe: die Grundlage erreicht keinen Code der Seite Hilfe (Seiten-Regel)
}
