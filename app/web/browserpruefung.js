"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: MIT (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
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
  if (kannAlles()) return;
  window.ZEITERFASSUNG_ZU_ALT = true;
  document.addEventListener("DOMContentLoaded", meldungZeigen);
})();
