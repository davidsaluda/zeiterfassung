"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Läuft vor allen anderen Skripten und außerhalb des Bündels, nur ES5: In einem zu alten Browser (oder einer alten Android System WebView) bricht
// das Bündel schon beim Lesen ab (z. B. „??=“) und die Seite bliebe leer. Geprüft wird über Merkmale statt über Probe-Code, weil die Schutzregel
// (script-src 'self') eval und new Function verbietet. Object.hasOwn und Array.prototype.at kamen nach „??=“ und „?.“ (Chrome 85 bzw. 80) und
// werden beim Start gebraucht; wer sie hat, kann auch die Sprache. Die Stile brauchen color-mix (Chrome 111), :has (105) und round() (125, ganze Pixel); über CSS.supports
// greift die Prüfung auch in Safari und Firefox ohne Chrome-Versionsnummer. Safari braucht 17.2: mod() mit % und px (Leisten, ganze Pixel) und
// Lookbehind in Suchmustern (darstellung.js); ältere Safari bekämen sonst eine kaputte oder leere Seite (Safari-Prüfung 02.12.2026). Mindestversion wie MainActivity.WEBVIEW_MIN.
(function () {
  var CHROME_MIN = 125;
  var MELDUNG = "Dieser Browser ist zu alt für die Zeiterfassung (nötig: Chrome " + CHROME_MIN + " oder neuer, Safari 17.2 oder neuer). "
    + "Bitte den Browser aktualisieren, am Android-Handy „Android System WebView“ und Chrome im Play Store.";
  var STIL_MERKMALE = [["color", "color-mix(in srgb, red, blue)"], ["selector(:has(a))"], ["width", "round(up, 1.5px, 1px)"], ["width", "mod(100%, 2px)"]];
  // Kennt der Browser die Stilmerkmale der Oberfläche? Ohne CSS.supports gilt er als zu alt.
  function kannStile() {
    if (typeof CSS === "undefined" || typeof CSS.supports !== "function") return false;
    for (var i = 0; i < STIL_MERKMALE.length; i++) {
      if (!CSS.supports.apply(CSS, STIL_MERKMALE[i])) return false;
    }
    return true;
  }
  // Kennt der Browser Lookbehind in Suchmustern (Safari ab 16.4)? Ohne ihn bricht das Bündel beim Lesen ab. new RegExp ist kein eval.
  function kannLookbehind() {
    try { new RegExp("(?<=a)b"); return true; } catch (e) { return false; }
  }
  // Hat der Browser alles, was die Oberfläche beim Start braucht (Sprache und Stile)?
  function kannAlles() {
    return typeof Object.hasOwn === "function" && typeof Array.prototype.at === "function" && kannLookbehind() && kannStile();
  }
  // Ersetzt den Inhalt der Seite durch die Meldung (nur Text, Gestaltung über das Stil-Objekt, das die Schutzregel erlaubt).
  function meldungZeigen() {
    var p = document.createElement("p");
    p.setAttribute("role", "alert");
    p.textContent = MELDUNG;
    p.style.font = "18px/1.5 sans-serif";
    p.style.margin = "2em 1em";
    document.body.textContent = "";
    document.body.appendChild(p);
  }
  // Gespeicherte Wahl Hell oder Dunkel gilt schon vor dem ersten Zeichnen: darstellung() läuft erst am Ende des body, bis dahin zeichnete die Seite
  // nach dem System und spränge dann um. Der Schlüssel trägt den Unterordner davor wie EIGEN in grundlage.js (das Bündel ist hier noch nicht geladen).
  var FARBE_THEMA = {hell: "light", dunkel: "dark"};
  // Setzt data-theme aus der gespeicherten Wahl (ho_farbe); Automatisch, nichts, Unbekanntes oder ein gesperrter Speicher nehmen die Farbe des Systems
  // (der Dunkel-Satz in grundlage.css steht nur unter data-theme, Plan 09.12.2026 D7). Ohne matchMedia bleibt das Attribut offen (hell).
  function farbeVorab() {
    var f = null;
    try {
      var ort = location.pathname.replace(/[^\/]*$/, "");
      f = localStorage.getItem((ort === "/" ? "" : ort) + "ho_farbe");
    } catch (e) { /* Speicher gesperrt: dann gilt das System, darstellung() setzt die Wahl später */ }
    if (FARBE_THEMA.hasOwnProperty(f)) document.documentElement.setAttribute("data-theme", FARBE_THEMA[f]);
    else if (window.matchMedia) document.documentElement.setAttribute("data-theme", window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
  }
  farbeVorab();
  // Android-Hülle ab 15: Ränder der Leisten vor dem ersten Zeichnen (sonst spränge der Kopf, wenn die Hülle sie nach dem Laden setzt).
  // Die Brücke liefert „oben,unten“; nur endliche Zahlen kommen in die Variablen, alles andere (leer, keine Hülle) lässt sie offen.
  function randVorab() {
    try {
      var r = window.ZeiterfassungHuelle && window.ZeiterfassungHuelle.rand ? String(window.ZeiterfassungHuelle.rand()).split(",") : [];
      var oben = Number(r[0]), unten = Number(r[1]);
      if (r.length !== 2 || !isFinite(oben) || !isFinite(unten)) return;
      document.documentElement.style.setProperty("--rand-oben", oben + "px");
      document.documentElement.style.setProperty("--rand-unten", unten + "px");
    } catch (e) { /* Hülle ohne Ränder: die Hülle setzt sie nach dem Laden */ }
  }
  randVorab();
  // Design Handy oder Web vor dem ersten Zeichnen (Probe-Bau 15.12.2026): darstellung() setzt es erst am Ende des body, bis dahin zeichnete der
  // WebView die Web-Kopfzeile. DESIGN_WEIT ist die eine Grenze für beide (weitMq in darstellung.js). Der body fehlt hier noch: der Beobachter
  // läuft als Mikroaufgabe, sobald der Parser ihn anlegt, also vor dem ersten Bild.
  var DESIGN_WEIT = window.DESIGN_WEIT = "(min-width: 900px)";
  // Setzt data-design („web“ ab DESIGN_WEIT, sonst „handy“) am body, sofort oder sobald er entsteht; ohne matchMedia oder MutationObserver bleibt es darstellung().
  function designVorab() {
    if (!window.matchMedia || typeof MutationObserver !== "function") return;
    var setzen = function () { document.body.setAttribute("data-design", window.matchMedia(DESIGN_WEIT).matches ? "web" : "handy"); };
    if (document.body) { setzen(); return; }
    var beobachter = new MutationObserver(function () { if (document.body) { beobachter.disconnect(); setzen(); } });
    beobachter.observe(document.documentElement, {childList: true});
  }
  designVorab();
  // Kaltstart ohne Gerüst (Probe-Bau 15.12.2026): Bis zeigen() die erste echte Seite oder die Vorschau zeichnet, blendet grundlage.css Kopf, Fußzeile
  // und Leisten aus (html[data-startet]). Das Netz hier statt im Bündel: lädt oder läuft grundlage.js nicht, nimmt die Zeitgrenze oder ein Fehler es weg.
  var START_HOECHSTENS_MS = 4000;
  // Beendet den Startzustand (mehrfach harmlos): Kopf, Fußzeile und Leisten werden sichtbar.
  function startEnde() { document.documentElement.removeAttribute("data-startet"); }
  // Setzt den Startzustand mit Zeitgrenze; Fehler beim Laden (Capture, auch Skripte) oder Ausführen beenden ihn sofort.
  function startVorab() {
    window.startEnde = startEnde;
    document.documentElement.setAttribute("data-startet", "");
    setTimeout(startEnde, START_HOECHSTENS_MS);
    window.addEventListener("error", startEnde, true);
    window.addEventListener("unhandledrejection", startEnde);
  }
  if (kannAlles()) { startVorab(); return; }
  window.ZEITERFASSUNG_ZU_ALT = true;
  document.addEventListener("DOMContentLoaded", meldungZeigen);
})();
