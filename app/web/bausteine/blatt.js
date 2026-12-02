"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: MIT (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Das Blatt ist ein Dialog: Die Seite dahinter ist gesperrt (inert), der Fokus geht ins Blatt und beim Schließen zurück zum Knopf, der es geöffnet hat.
let blattVon = null;
// Nie gesperrt: das Blatt selbst und die Meldungen (toast, Rückgängig), sonst fehlten sie im Barrierefreiheits-Baum und der Screenreader sagte sie nicht an.
const BLATT_FREI = ["blatt", "toast", "rueck"];
// Sperrt die Seite hinter dem Blatt (inert), solange das Blatt offen ist.
function blattSperre(offen) { for (const k of document.body.children) if (!BLATT_FREI.includes(k.id)) k.inert = offen; }
// Verlauf (Zurück im Browser, Wischgeste, Android-Taste, Alt+←): Das offene Blatt hat einen eigenen Eintrag mit derselben Adresse, Zurück schließt nur das Blatt.
// Ohne ihn sprang Zurück zur Seite davor, meist zur Übersicht (Fehlermeldung 22.11.2026). verlauf: Adresse, Art und Tiefe des Eintrags, auf dem die Seite steht.
// Tiefe = Seiten der App vor diesem Eintrag (im Zustand des Eintrags, übersteht Neuladen); 0 heißt: Der Zurück-Knopf führt zur Übersicht statt aus der App.
let verlauf = {adresse: location.href, blatt: false, tiefe: 0};
// Merkt den Eintrag, auf dem die Seite jetzt steht (nach Seitenwechsel oder Schritt im Verlauf).
function verlaufMerken() { verlauf = {adresse: location.href, blatt: !!history.state?.blatt, tiefe: history.state?.tiefe || 0}; }
// Seitenwechsel (hashchange): Ein neuer Eintrag hat noch keinen Zustand und bekommt die Tiefe der Seite davor plus eins; ein Schritt im Verlauf trifft einen gezählten.
function seiteImVerlauf() {
  if (!history.state) history.replaceState({tiefe: verlauf.tiefe + 1}, "");
  verlaufMerken();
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
// Öffnet das Blatt (Dialog) mit dem gegebenen HTML; der Fokus geht ins Blatt.
function blatt(html) {
  const inh = $("#blatt-inh"), warOffen = $("#blatt").classList.contains("auf");
  if (!warOffen) blattVon = document.activeElement;
  inh.innerHTML = html; beschriften(inh);
  inh.setAttribute("aria-label", inh.querySelector("h3")?.textContent || "Eingabe");
  $("#blatt").classList.add("auf"); blattSperre(true);
  if (!warOffen && !verlauf.blatt) blattEintrag();          // ein per Knopf geschlossenes Blatt hinterlässt seinen Eintrag: wieder benutzen
  if (!warOffen) inh.focus({preventScroll: true});          // das Blatt selbst, kein Feld: am Handy soll die Tastatur nicht aufspringen
}
// Eigene Rückfrage statt des Browser-Dialogs: passt zu Hell/Dunkel und Akzentfarbe, zeigt in den Apps keine Herkunftszeile, die gefährliche Wahl ist rot.
// Esc, Tipp daneben und „Abbrechen“ heißen nein; der Fokus steht auf „Abbrechen“, ein versehentliches Enter löscht also nichts.
let blattZuRueck = null;
// Rückfrage als Blatt; liefert ein Versprechen: true bei Bestätigen, false bei Abbrechen, Esc oder Tipp daneben.
// haken (optional, {text, merken}) zeigt ein Ankreuzfeld; merken() läuft nur, wenn es angekreuzt ist und die Person bestätigt.
function frage(text, ja, gefahr = false, haken = null) {
  return new Promise(ok => {
    // Steht schon ein Blatt offen (Stempeluhr, Abschnitt), bleibt es bei „Abbrechen“ samt Eingaben stehen: Knoten merken statt neu zeichnen
    const inh = $("#blatt-inh"), vorher = $("#blatt").classList.contains("auf") ? {knoten: [...inh.childNodes], name: inh.getAttribute("aria-label"), fokus: document.activeElement} : null;
    const [titel, ...rest] = text.split("\n\n");
    blatt(`<h3>${esc(titel)}</h3>${rest.map((x, i) => `<p class="hinweis" id="frage-text-${i}">${esc(x).replace(/\n/g, "<br>")}</p>`).join("")}${haken ? `<label class="frage-haken"><input type="checkbox" id="frage-haken">${esc(haken.text)}</label>` : ""}
      <div class="knoepfe"><button type="button" class="${gefahr ? "gef" : "prim"}" id="frage-ja">${esc(ja)}</button><button type="button" id="frage-nein">Abbrechen</button></div>`);
    inh.setAttribute("role", "alertdialog");
    if (rest.length) inh.setAttribute("aria-describedby", rest.map((x, i) => "frage-text-" + i).join(" "));   // mit dem Titel liest der Screenreader auch die Folgen vor
    // Beendet die Rückfrage mit der Antwort; bei „nein“ kommt ein zuvor offenes Blatt samt Eingaben zurück (liefert true, wenn es offen bleibt).
    const ende = antwort => {
      blattZuRueck = null; inh.setAttribute("role", "dialog"); inh.removeAttribute("aria-describedby");
      if (vorher && !antwort) { inh.replaceChildren(...vorher.knoten); inh.setAttribute("aria-label", vorher.name || "Eingabe"); if (vorher.fokus?.isConnected) vorher.fokus.focus({preventScroll: true}); }
      ok(antwort);
      return !!vorher && !antwort;                                        // true: das Blatt bleibt offen
    };
    blattZuRueck = () => ende(false);
    $("#frage-ja").onclick = () => { if (haken && $("#frage-haken").checked) haken.merken(); ende(true); blattZu(); };
    $("#frage-nein").onclick = () => blattZu();
    $("#frage-nein").focus({preventScroll: true});
  });
}
// Schließt das Blatt und gibt den Fokus zurück an den Knopf, der es geöffnet hat; eine verdeckte Rückgängig-Leiste läuft danach weiter.
function blattZu() {
  if (!$("#blatt").classList.contains("auf")) return;
  if (blattZuRueck) { const r = blattZuRueck; blattZuRueck = null; if (r()) return; }
  $("#blatt").classList.remove("auf"); blattSperre(false);
  if (blattVon?.isConnected) blattVon.focus({preventScroll: true});
  blattVon = null;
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
const HILFE_ZU_SEITE = {start: "uebersicht_karten", tag: "tag_blatt", woche: "buchen", monat: "monat_raster", suche: "suche_tage", horest: "spielraum", jahr: "jahresrueckblick", urlaub: "urlaub", krank: "krank", sondertage: "sondertage", monatsnachweis: "monatsnachweis", export: "exporte", steuer: "uebersicht", sicherung: "sicherung", sync: "sync", einstellungen: "gueltigkeit", "einstellungen/arbeitszeit": "abschnitte", "einstellungen/person": "startwerte", "einstellungen/aussehen": "aussehen", "einstellungen/module": "module", "einstellungen/geraete": "update"};
const HILFE_ERSATZ = {steuer: ["quote"], horest: ["quote"], jahr: ["quote"], woche: ["tag_blatt"], "einstellungen/geraete": ["sync", "personen"]};
const HILFE_GRUND = "aufbau";                                        // letzter Ersatz: wie die App aufgebaut ist (immer sichtbar)
// Abschnitt der Hilfe für eine Seite und Unterseite: der eigene, sonst der erste sichtbare Ersatz, sonst HILFE_GRUND (hilfeSichtbar aus seiten/hilfe.js).
function hilfeZiel(seite, unter = "") {
  const schluessel = unterseiteName(seite, unter) ? seite + "/" + unter : seite;
  return [HILFE_ZU_SEITE[schluessel] || HILFE_ZU_SEITE[seite], ...(HILFE_ERSATZ[schluessel] || [])].find(s => s && hilfeSichtbar(s)) || HILFE_GRUND;
}
// Setzt das „?“ für die gezeigte Seite: Name für den Screenreader; nicht auf der Hilfe selbst und nicht, wenn das Modul Hilfe aus ist.
function hilfeKnopfSetzen(seite) {
  const k = $("#titel-hilfe");
  k.hidden = seite === "hilfe" || seiteWeg("hilfe");
  k.setAttribute("aria-label", "Hilfe zu " + fensterTitel(seite));
}
// Aktion des „?“: Hilfe beim Abschnitt der gezeigten Seite öffnen, Rückweg mit Namen der Seite merken.
function hilfeZuSeite() {
  const seite = seitenName();
  hilfeOeffnen("#/hilfe/" + hilfeZiel(seite, hashTeile()[1] || ""), fensterTitel(seite));
}
