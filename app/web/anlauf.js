"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
new MutationObserver(liste => liste.forEach(m => m.addedNodes.forEach(k => {
  if (k.nodeType !== 1) return;
  if (k.dataset.stil !== undefined) stilSetzen(k);
  k.querySelectorAll("[data-stil]").forEach(stilSetzen);
}))).observe(document.documentElement, {childList: true, subtree: true});
new MutationObserver(liste => liste.forEach(m => { if (m.target.matches?.(GEWAEHLT)) gewaehltMelden(m.target); }))
  .observe(document.documentElement, {attributes: true, attributeFilter: ["class"], subtree: true});
$("#seitennav").innerHTML = BEREICHE.map(([b]) => navLink(b)).join("");
$("#seitennav a[data-t=hilfe]")?.addEventListener("click", navHilfe);   // ?.: das Bündel unter node (Gegentests Sicherung) hat keine echte Seitenleiste
// Tableiste: zwei gleich breite Hälften um den Stempelknopf (grundlage.css), damit er auch bei ungleich langen Namen mittig sitzt
const FAB = `<button class="fab" id="fab" aria-label="Stempeluhr"><svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg></button>`;
const NAV_MITTE = HANDY_NAV.indexOf("+");
// Baut eine Hälfte der Tableiste aus den Links der Bereiche bs.
const navHaelfte = bs => `<div class="nav-haelfte">${bs.map(navLink).join("")}</div>`;
$("#nav").innerHTML = navHaelfte(HANDY_NAV.slice(0, NAV_MITTE)) + FAB + navHaelfte(HANDY_NAV.slice(NAV_MITTE + 1));
$("#reiter").onclick = reiterKlick;
$("#reiter").onkeydown = reiterTaste;
$("#fab").onclick = gesperrt(plusTaste);
$("#menue").onclick = menueBlatt;
const KOPF = "#huelle > header";
// Merkt das Kopfende (Abstand vom Seitenanfang) als --kopf-unten: Die Tag-Spalte am Rechner beginnt dort und endet so bei Bildlauf 0 im Fenster,
// ob die Reiterleiste neben oder unter dem Titel steht (grundlage.css). Eine feste Kopfhöhe passte nur für eine der beiden Lagen.
// Ohne Kopf (nach „App beenden“ ersetzt appBeenden den Inhalt der Seite) nichts.
function kopfEndeMerken() { const k = $(KOPF); if (k) document.body.style.setProperty("--kopf-unten", Math.ceil(k.getBoundingClientRect().bottom + scrollY) + "px"); }
new ResizeObserver(kopfEndeMerken).observe($(KOPF));
// Höhe der klebenden Kopfleiste (Handy) als --kopfleiste-hoehe an <html> für scroll-padding-top: Fokus und Sprungziele rollen nie unter sie (WCAG 2.4.11).
// Sie wächst mit Titel einer Unterseite, Jahreswahl und großer Schrift; eine feste Zahl passte nur für eine Lage.
// Nur bei neuem Wert und erst im nächsten Bild: Ein Stil-Wechsel im Rückruf des Beobachters meldet WebKit sonst als „ResizeObserver loop“.
function kopfleisteHoeheMerken() {
  const leiste = $(".kopfleiste");
  if (!leiste) return;                                               // nach „App beenden“ (wie kopfEndeMerken)
  const wurzel = document.documentElement.style, hoehe = Math.ceil(leiste.getBoundingClientRect().height) + "px";
  if (hoehe !== wurzel.getPropertyValue("--kopfleiste-hoehe")) requestAnimationFrame(() => wurzel.setProperty("--kopfleiste-hoehe", hoehe));
}
new ResizeObserver(kopfleisteHoeheMerken).observe($(".kopfleiste"));

weitMq.addEventListener("change", darstellung);
// Unterseite: immer zur übergeordneten Seite; kam man von dort, als Schritt zurück im Verlauf, sonst ohne neuen Eintrag (der Pfeil der Liste pendelte sonst
// zur Unterseite zurück). Andere Seiten: einen Schritt zurück, ohne Seite der App davor (direkt geöffnet) zum Live-Stand.
$("#zurueck").onclick = () => {
  const eltern = elternSeite(seitenName(), hashTeile()[1]);
  if (eltern) zeigen.vorige === "#/" + eltern ? history.back() : location.replace("#/" + eltern);
  else if (verlauf.tiefe > 0) history.back(); else location.hash = ADRESSE_START;
};
personPruefen((document.cookie.match(/(?:^|; )ho_person=([^;]*)/) || [])[1] || "");
darstellung();
toastFeld();
tastaturBeobachten();
try { const m = sessionStorage.getItem(EIGEN + "ho_meldung"); if (m) { sessionStorage.removeItem(EIGEN + "ho_meldung"); setTimeout(() => toast(m, 8000), 300); } } catch (e) {}


document.addEventListener("click", async ev => {
  const a = ev.target.closest && ev.target.closest("a[href^='api/']"), ziel = a ? a.getAttribute("href").split("?")[0] : "";   // ohne Abfrage (Monatsnachweis ?name=…); auch Textlinks (Monatsübersicht als PDF), sonst öffnet die App am iPhone die Datei ohne Weg zurück
  if (a && (a.id === "sich-dl" || a.id === "hs-dl")) handGesichert();   // Sicherung von Hand (Herunterladen oder Teilen): Zeitpunkt merken
  if (!a || /[?&]ansehen=1/.test(a.getAttribute("href")) || !/(\.(pdf|docx|xlsx|csv|json|ics|db|zsich)|api\/sicherung|api\/abgleich\/datei)$/i.test(ziel)) return;   // „ansehen“: Kalender öffnen statt laden (wie bisher)
  if (alsApp() && !teilenMoeglich()) {                               // App-Ansicht ohne Teilen-Menü: nicht in die Datei hineinlaufen (auch PDF: pdfSpeichern fiele auf location.href zurück)
    ev.preventDefault();
    toast(MELDUNG_APP_OHNE_TEILEN + (PLATTFORM === "browser" ? "" : MELDUNG_IM_BROWSER));
    return;
  }
  if (/\.pdf$/i.test(ziel) && !(teilenAn() && teilenMoeglich())) {
    ev.preventDefault();
    await pdfKlick(a.getAttribute("href"));
    return;
  }
  if (!teilenAn() || !teilenMoeglich()) return;
  ev.preventDefault();
  try { await dateiTeilen(a.getAttribute("href")); }
  catch (e) {
    if (e.name === "AbortError") return;
    if (alsApp()) { toast("Teilen nicht möglich (" + e.message + ")."); return; }
    toast("Teilen nicht möglich (" + e.message + "). Die Datei wird heruntergeladen."); location.href = a.getAttribute("href");
  }
});
// Zeigt die Version in der Fußzeile, sobald sie bekannt ist (vorher keine Zeile „Version –“ unter der Ladeanzeige).
function versionZeigen() { if (!APP_VERSION) return; $("#app-version").textContent = versionText(APP_VERSION); $("#fuss-version").hidden = false; }
// ---- Seitenwechsel
const SEITEN = {start: async () => (await Promise.all([browserWahlHtml(true), seiteStart()])).join(""), tag: seiteTag, monat: seiteMonat, woche: seiteWoche, horest: seiteHoRest, jahr: seiteJahr, urlaub: seiteUrlaub, krank: seiteKrank, steuer: seiteSteuer, export: seiteExport, sicherung: seiteSicherung, sync: seiteSync, einstellungen: seiteEinstellungen, hilfe: seiteHilfe, sondertage: seiteSondertage, monatsnachweis: seiteMonatsnachweis, suche: seiteSuche};
// Handy-Design: Kopfleiste (Zurück, Jahr, Menü) bleibt oben stehen (CSS sticky); der Rahmen wird beim Scrollen hinterlegt
window.addEventListener("scroll", () => document.body.classList.toggle("gescrollt", window.scrollY > 6), {passive: true});
kuerzelLinkSetzen();                                        // Kürzel „?“ am Fußzeilen-Link nur, wenn die Kürzel an sind (stempeluhr.js)
neuErsterStart(speicher.l("ho_appv", ""));                  // vor dem Merken der Version: ein neues Gerät sieht „Neu in dieser Version“ nie (darstellung.js)
// Neue Version: gemerkte Seiten sofort verwerfen (vor dem ersten Zeichnen), sie können Markup der alten Version enthalten
{ const v = document.currentScript ? new URL(document.currentScript.src).searchParams.get("v") : "";
  if (v && speicher.l("ho_appv", "") !== v) { seitenCacheLeeren(); speicher.s("ho_appv", v); } }
// Web-App: Solange der Rechenkern lädt, steht die gemerkte Seite von heute schon da (nach Person und Version, damit nichts Fremdes aufblitzt).
if (kernLaedt()) zeigen(true).catch(() => {});
nachErsterSeite(glasVorwaermen);   // nach der ersten echten Seite wie Sync und Update-Prüfung: der Start (sichtbar, bedienbar) bleibt frei
fetch("api/version").then(r => r.json()).then(d => { if (speicher.l("ho_appv", "") !== d.version) { seitenCacheLeeren(); speicher.s("ho_appv", d.version); } APP_VERSION = d.version; APP_NAME = d.name || ""; speicher.s("ho_appn", APP_NAME); versionZeigen(); if (d.plattform === "desktop" && !d.fern) beendenKnopf();
  PLATTFORM = d.plattform || "server"; FERN = !!d.fern; if (MIT_SYNC.includes(PLATTFORM)) syncStart(); voreinstellungUebernehmen();
  // erst zeichnen, dann ins Netz (Befund „Start hängt“); GitHub erst nach der Ablage: Vom eigenen Server (NETZ) geht GitHub nicht, githubSync lässt es dann
  nachErsterSeite(() => { netzAutomatik().finally(githubAutomatik); versionBeobachten(); });
  nachErsterSeite(neuAnbieten);                         // „Neu in dieser Version“ erst, wenn die Version bekannt und die Seite gezeichnet ist
  if (["desktop", "android"].includes(PLATTFORM) && !FERN) nachErsterSeite(updateInstalliertMelden);   // einmal „Neue Version installiert“ nach einem Selbst-Update
  // Dienst-Skript (sw.js): Die Oberfläche bleibt im Gerät, die App startet vom Home-Bildschirm auch ohne Verbindung. Nur auf dem Server.
  if (PLATTFORM === "server" && "serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(() => {});
  if (PLATTFORM === "browser" && seitenName() === "start" && sichernFaellig()) zeigen();
  datenschutzLink();                                     // nur auf GitHub Pages (aufPages)
}).catch(() => { APP_VERSION = speicher.l("ho_appv", ""); APP_NAME = speicher.l("ho_appn", ""); versionZeigen(); }).finally(() => plattformGemeldet());
// Erster Start auf diesem Gerät (noch keine Farbe und kein Hell/Dunkel gewählt): Darstellung des Voreinstellungs-Profils übernehmen.
// Wer schon etwas gewählt hat, behält es; die Regeln ändert das nicht.
async function voreinstellungUebernehmen() {
  if (speicher.l("ho_akzent", "") || speicher.l("ho_farbe", "")) return;
  try {
    const v = (await api("GET", "/profile")).voreinstellung;
    if (!v || speicher.l("ho_akzent", "") || speicher.l("ho_farbe", "")) return;
    if (v.akzent) speicher.s("ho_akzent", v.akzent);
    if (v.farbe) speicher.s("ho_farbe", v.farbe);
    darstellung(); if (seitenName() === "einstellungen") zeigen();
  } catch (e) { /* ohne Verbindung: beim nächsten Start */ }
}
// Netz kommt oder geht: Seite neu zeichnen, aber nie über eine Eingabe hinweg (sonst wären Wert und Fokus weg); kommt es, dann nur der Hinweis „Neuer Stand“.
window.addEventListener("online", () => { OHNE_NETZ = false; if (!eingabeOffen()) zeigen(); else if ($("#inhalt .ohne-netz")) neuerStandHinweis(); netzZurueck(); });   // Netz wieder da: gleich synchronisieren (grundlage.js); einen neuen Stand meldet dann neuZeichnen
window.addEventListener("offline", () => { if (PLATTFORM !== "browser" && !eingabeOffen()) zeigen(); });      // die eigenständige Web-App rechnet im Gerät und braucht kein Netz
// Jede Eingabe gilt als ungespeichert, bis ein Schreibzugriff gelingt (eingabeGespeichert) oder die Seite neu gezeichnet wird: Sync und Netzwechsel
// zeichnen dann nicht darüber (eingabeOffen), auch bei Auswahl und Haken vor einem eigenen „Speichern“. Ausgenommen: Suchfelder (filtern nur) und
// Schalter, die gleich nur im Gerät speichern (data-nur-geraet: ohne Schreibzugriff löschte nichts den Merker, und das Band „Neuer Stand“ käme ohne Grund).
const OHNE_MERKER = "[type=search], [type=file], [data-nur-geraet], [data-navigation]";   // data-navigation: Datumsfeld im Kopf, das nur zur Seite springt
// Setzt den Merker „geaendert“ für eine Eingabe in #inhalt (außer auf der Seite Suche und bei OHNE_MERKER).
function eingabeMerken(ev) {
  if (seitenName() !== "suche" && !ev.target.matches(OHNE_MERKER)) $("#inhalt").dataset.geaendert = 1;
}
$("#inhalt").addEventListener("input", eingabeMerken);
// Vorschau beim Start (inert): Ein Tipp darauf landet hier und sagt, warum noch nichts geht, statt still verloren zu gehen.
$("#inhalt").addEventListener("click", vorschauMeldet);
$("#j-zurueck").onclick = () => setJahr(jahr - 1);
$("#j-vor").onclick = () => setJahr(jahr + 1);
$("#j-heute").onclick = () => setJahr(heute.getFullYear());
// Öffnet die Seite Tag mit heute; Jahr und Monat folgen, damit Monat und Woche danach auch bei heute stehen. Steht die Seite schon da, neu zeichnen.
function zumHeutigenTag() {
  zeitDatum = zeitHeuteIso(); jahr = heute.getFullYear(); monat = heute.getMonth() + 1;
  const ziel = `#/tag/${zeitDatum}`;
  if (location.hash === ziel) zeigen(); else location.hash = ziel;
}
// Symbolleiste oben, auf jeder Seite: „Heute“ öffnet die Seite Tag mit dem heutigen Tag (Auftrag 29.11.2026, vorher der Monat)
$("#zu-heute").innerHTML = sym("heute");
$("#suche-knopf").innerHTML = sym("suche");
$("#suche-knopf").onclick = () => { location.hash = "#/suche"; };   // Lupe: Tage suchen (Auftrag A6)
$("#farb-knopf").onclick = farbeUmschalten; darstellung();
$("#sync-symbol").onclick = syncSymbolTippen;
$("#zu-heute").onclick = zumHeutigenTag;
// Seitenwechsel bei offenem Blatt (Link im Menü, Sprung nach dem Speichern): eine Rückfrage gilt als abgebrochen, und auch das Blatt darunter schließt
// (sonst bliebe es über der neuen Seite). Zurück bei offenem Blatt schließt nur das Blatt (blattVerlauf).
window.addEventListener("hashchange", seiteGewechselt);
window.addEventListener("popstate", blattVerlauf);
document.addEventListener("click", blattKlickMerken, true);     // Auslöser eines Blatts auch ohne Fokus (Safari, bausteine/blatt.js)
document.addEventListener("focusin", blattFokusGewechselt);
if (!history.state) history.replaceState({tiefe: 0}, "");          // erster Eintrag der App in diesem Tab
verlaufMerken();
const OHNE_SPERRE = ["syncScannen"];                                // derselbe Knopf beendet das Lesen des QR-Codes
// Neuer Kalendertag bei sichtbarer App: gemerkte Seiten verwerfen, Stempel-Taste, Pausen-Band und Seite neu zeichnen, damit alles den neuen Tag
// zeigt. Die Regeln kommen vorher neu: Eine Regel „ab diesem Datum“ kann heute beginnen. Über eine offene Eingabe wird
// die Seite nicht gezeichnet (sie ginge verloren); die nächste Seite zeigt den neuen Tag.
function tagWechselPruefen() {
  if (document.hidden) return;
  const gestern = zeitHeuteIso();
  if (!heuteNachziehen()) return;
  zeitNachziehen(gestern);
  seitenCacheLeeren();
  stempelAnzeige();
  planBlattNachziehen();
  regelnHolen().then(() => eingabeOffen() ? navAnpassen() : zeigen());   // erst danach prüfen: Inzwischen kann eine Eingabe begonnen haben
}
// Sekundentakt: erst der Tageswechsel, sonst steht ohne laufende Uhr alles still (den Wechsel beim Kommen und Gehen zeichnet stempelAnzeige). Bei
// verborgener App nur die Prüfung der Regelarbeitszeit; gezeichnet wird wieder mit dem ersten Takt nach dem Zurückkommen. Die laufenden Werte zählen in
// ganzen Minuten: Sie zeichnet der Takt nur beim Wechsel der Minute seit dem Beginn (Wechsel, nicht Sekunde 0: gedrosselte Zeitgeber verpassten sie);
// der Pausen-Hinweis zählt auf die Sekunde und läuft jeden Takt.
function sekundenTakt() {
  tagWechselPruefen();
  if (!stempelDaten || !stempelDaten.laeuft) return;
  regelzeitPruefen();
  if (document.hidden) return;
  const minute = Math.floor(stempelSekunden() / 60) + "/" + laufendeMinuten() + "/" + laufendesKonto();   // Minute seit Beginn und die Werte: ein Wert, der stillsteht (Kappzeit), oder einer, der nicht im selben Takt kippt, zählt beides
  if (minute !== LAUFEND_STAND) { LAUFEND_STAND = minute; gleitzeitLaufend(); } else pflichtHinweisLaufend();
  const s = uhr(stempelSekunden());
  [$("#b-uhr"), $("#s-uhr")].forEach(e => { if (e) e.textContent = s; });
}
setInterval(sekundenTakt, 1000);
setInterval(quoteAmpelLaufend, QUOTE_AMPEL_TAKT);                    // Quote-Ampel mit der laufenden Uhr (bausteine/quote_ampel.js)
setInterval(syncStatusLaufend, SYNC_STATUS_TAKT);                  // Statuszeile der Seite Synchronisieren (darstellung.js)
setInterval(syncWolkeLaufend, SYNC_STATUS_TAKT);                   // Wolke gelb, wenn der letzte Sync zu lange her ist (grundlage.js)
if (seitenName() !== "start") stempelLaden().then(gehenVergessenPruefen);     // der Live-Stand fragt den Stand selbst ab
// Zurück in der App (alle Fassungen): Stand der Uhr neu holen und, wenn „Gehen“ vergessen scheint, noch einmal fragen
beimSichtwechsel(() => { if (!document.hidden) { tagWechselPruefen(); quoteAmpelLaufend(); if (modulAn("stempel")) stempelZurueck(); } });   // die Ampel ruht, solange die App verborgen ist
beimSichtwechsel(lokalesNetzPruefen);          // zurück aus den Einstellungen: Hinweis zum Recht fürs eigene Netz weg (darstellung.js)
beimSichtwechsel(alarmRechtPruefen);            // zurück aus der Systemseite „Alarme und Erinnerungen“: Hinweis zur Erinnerung weg (darstellung.js)
beimSichtwechsel(updateErlaubnisPruefen);      // zurück aus der Systemeinstellung: Hinweis zum Selbst-Update weg (darstellung.js)
beimSichtwechsel(vorDemVerbergen);             // Web-App: wartende Änderung vor dem Verbergen hinaus (grundlage.js)
addEventListener("pagehide", vorDemVerbergen);

// Auf- und Zuklappen: Jahr-Wahl (jp-auf) klebt am Monat; ein Abschnitt mit data-merken bleibt auf oder zu wie zuletzt gewählt (Schlüssel im Speicher,
// etwa „Alle Vorschläge“ der Brückentage); data-auf ruft beim Aufklappen diese Aktion (etwa die Liste der Lizenzen, die erst dann lädt).
document.addEventListener("toggle", ev => { const d = ev.target, k = d.dataset?.merken, f = d.open && AKTIONEN[d.dataset?.auf]; if (d.classList?.contains("jp-auf")) { jpOffen = d.open; monatKlebt(); } if (k) speicher.s(k, d.open ? "1" : ""); if (f) f(); }, true);
addEventListener("resize", monatKlebt);
addEventListener("resize", navPasst);
// Ein Feld im Blatt, das den Fokus bekommt, ganz in den sichtbaren Bereich holen (große Schrift: sonst lag es am unteren Rand halb verdeckt; Befund der Design-Prüfung 17.11.2026)
$("#blatt-inh").addEventListener("focusin", e => {                     // nur das Blatt scrollen, nie die Seite dahinter
  const inh = e.currentTarget; if (e.target === inh) return;
  const f = e.target.getBoundingClientRect(), r = inh.getBoundingClientRect(), unten = Math.min(r.bottom, innerHeight) - 12;
  if (f.bottom > unten) inh.scrollTop += f.bottom - unten; else if (f.top < r.top + 12) inh.scrollTop -= r.top + 12 - f.top;
});
const FELDER = "input, select, textarea";
// Ein Feld der Seite, das den Fokus bekommt, nie unter Kopf- oder Tableiste lassen (WCAG 2.4.11): focus() rollt nur, wenn das Feld außerhalb
// des Fensters liegt, und übersieht die festen Leisten (Schrift 200 %: Feld 1 bis 7 px unter dem Rand); scrollIntoView mit „nearest“ beachtet
// scroll-padding (grundlage.css) und rollt nicht, wenn das Feld schon frei liegt. Felder im Blatt holt der Handler oben.
function feldFreiHolen(e) {
  if (e.target.matches?.(FELDER) && !e.target.closest("#blatt")) e.target.scrollIntoView({block: "nearest", inline: "nearest"});
}
document.addEventListener("focusin", feldFreiHolen);
// Felder mit data-erst-fokus (Zugang zum SMTP-Server) werden erst beim Fokus schreibbar: Browser füllen readonly-Felder nicht still mit gespeicherten Anmeldungen.
function erstBeimFokus(e) {
  if (e.target.matches?.("[data-erst-fokus]")) e.target.readOnly = false;
}
document.addEventListener("focusin", erstBeimFokus);
// Zeit- und Dauerfelder (data-zeit) beim Verlassen auf hh:mm schreiben (U1: Kurzformen wie 830 oder 1,5). In der Fangphase, damit die eigenen
// blur-Handler der Formulare (Vorschau, Freigabe) schon den geschriebenen Wert lesen.
function feldNormieren(e) {
  if (e.target.matches?.("input[data-zeit]")) e.target.value = feldWert(e.target);
}
document.addEventListener("blur", feldNormieren, true);
document.addEventListener("submit", ev => ev.preventDefault());   // Formulare gibt es nur um Passwortfelder (pwForm); abgeschickt wird nie, die Knöpfe senden selbst
$("#sprung").onclick = () => $("#inhalt").focus();   // Tastatur: am Menü vorbei direkt zum Inhalt (kein Link: #inhalt wäre für die Seitenwahl eine Adresse)
zeitWischen($("#inhalt"));                                    // Tag, Woche, Monat: waagrecht wischen blättert (bausteine/zeitnavi.js)
$("#blatt").onclick = e => { if (e.target.id === "blatt") blattZu(); };
document.addEventListener("keydown", e => {
  if (e.key === "Escape") { blattZu(); return; }
  if (enterImBlatt(e)) return;                                                       // Enter im Blatt (bausteine/blatt.js)
  if ((e.key === "Enter" || e.key === " ") && document.activeElement?.matches(TIPPBAR)) { e.preventDefault(); document.activeElement.click(); return; }
  if (/INPUT|SELECT|TEXTAREA/.test(document.activeElement?.tagName || "") || $("#blatt").classList.contains("auf")) return;
  if (rueckTaste(e)) return;                                                         // Strg+Z / ⌘+Z bei offener Rückgängig-Leiste
  if (document.activeElement?.closest("[role=tablist], #tag-daneben")) return;      // Pfeile in der Reiterleiste und in der Spalte bewegen den Fokus, blättern nicht
  if (rasterTaste(e)) return;                                                        // Pfeile im Monats-Raster gehen von Tag zu Tag
  if (zeitTaste(e)) return;
  if (kuerzelTaste(e)) return;                                                       // K, G, P und ? (stempeluhr.js)
  if ((e.key === "t" || e.key === "T") && seitenName() === "horest") zuHeute();
  // Am Rechner von jeder Seite: heute eintragen (Strg+N bleibt beim Browser); nicht in der Einrichtung, ungesicherte Eingaben in der Spalte erst nach Rückfrage
  if ((e.key === "n" || e.key === "N") && !e.repeat && !e.altKey && !e.ctrlKey && !e.metaKey && !$("#einrichtung")) zeitVerwerfenOk().then(ok => { if (ok) heuteEintragen(); });
});


regelnHolen().finally(async () => { try { await zeigen(); } finally { ersteSeiteGezeichnet(); } if (seitenName() !== "start") zutunZahlLaden(); });   // Zahl am Symbol; der Live-Stand fragt selbst

const AKTIONEN = {profilWaehlen, einrichtungVorlage, regelnVorlage, umzugBlatt, uebersichtHoch, uebersichtRunter, uebersichtStandard, zutunSpaeter, zutunAus, zutunAlleTage, nachtragMerken, syncGithub, syncGithubTrennen, syncServerAbmelden, geraetEntfernen, ueberallAbmelden, monatOeffnen, exportHeute, neuLaden, appBeenden, kuerzelUebersicht, browserWaehlen, syncAlle, syncDateiWaehlen, syncJetzt, profilAnwenden, profilSpeichern, profilLoeschen, profilDateiWaehlen, modulVorlage, personAbmelden, personUmbenennen, benutzerAendern, mailAendern, selbstLoeschen, adminLoeschen, adminSitzungenBeenden, adminPasswort, adminSperren, adminSperreAufheben, adminRolle, adminMail, adminTestMail, smtpSpeichern, smtpPasswortEntfernen, smtpAus, adminNeuAnlegen, adminEinladung, adminPasswortRegeln, adminPapierkorbLeeren, adminPapierkorbZurueck, syncKoppeln, syncKoppelnAnnehmen, lokalesNetzErlauben, syncScannen, syncOrdner, syncPasswort, syncServer, syncWahl, abschnittBearbeiten, akzentStandard, anspruchSpeichern, bueroSetzen, dateiWaehlen, demoEnde, demoStart, familientageSchalten, freizeitSetzen, gleitzeitSetzen, handyJetzt, handyPasswort, handyWieder, heuteEintragen, kontoLoeschen, kontoSpeichern, monatAnsicht, monatBlaettern, rueckgaengig, planAlle, planArtWaehlen, planEintragen, planLoeschen, planZuruecksetzen, regelnSpeichern, regelnStandard, regelnVersionWeg, schritt, stempelBlatt, plusTaste, pauseMachen, beginnKorrigieren, uebertragAuto, anspruchNachRegel, uebertragSpeichern, urlaubAnsicht, werkseinstellungen, wiederherstellen, zeitBlaettern, zeitHeute, zeitKalender, tagBearbeiten, eintragNeu, zeitBearbeitenOeffnen, zuHeute, zeigen, nachweisHeute, nachweisMonatWaehlen, datenPruefen, appPruefen, jahreswechselErledigt, einrichtungWeiter, einrichtungZurueck, einrichtungFertig, einrichtungUeberspringen, rundgang, rundgangStart, neuNichtMehr, blattZu, syncEinrichten, syncWegWaehlen, syncWeiter, syncZurueck, syncAbbrechen, syncFertig, syncAlleWege, lizenzListe, lizenzText, syncGeraetEntfernen, syncHandyEntfernen, syncNetzBestaetigen, syncGeraetName, brueckeEintragen, krankEintragen, attestBlatt, krankPhaseZeigen, hilfeZuSeite, farbeUmschalten, zumHeutigenTag, hilfeZurueck, sucheStarten, fehlerKopieren, fehlerLeeren, updateInstallieren, updateErlaubnisOeffnen, alarmRechtOeffnen, updateJetzt};
const WECHSEL = {abmeldeFrageSchalten, smtpVorlageWahl, kuerzelSchalten, uhrMeldungSchalten, mitternachtKappHinweis, alarmRechtZeigen, neuSchalten, uebersichtZeigen, modulSchalten, profilSchalten, profilImport, familientageSchalten, hoModusWahl, dienstEigenWahl, syncAuto, syncEinlesen, syncFreigabe, syncOberflaeche, dateiNameZeigen, handyAuto, handyBehalten, handyRhythmus, exportMonatWaehlen, exportJahrWaehlen, planKalenderLink, teilenSchalten, nachweisMonatWaehlen, nachweisZeitenSchalten, nachweisUnterschrift, zeitKalenderDatum, monatDatum};
document.addEventListener("click", ev => {
  const e = ev.target.closest && ev.target.closest("[data-klick]");
  if (!e || e.disabled || beschaeftigt(e)) return;
  const f = AKTIONEN[e.dataset.klick];
  if (f) { const r = f(...(e.dataset.arg ? JSON.parse(e.dataset.arg) : [])); if (e.tagName === "BUTTON" && !OHNE_SPERRE.includes(e.dataset.klick)) sperren(e, r); }
});
// Ganze Zeile eines Schalters antippbar (UX-Prüfung 05.12.2026): Ein Tipp neben den Schalter schaltet ihn über click() (feuert change genau einmal,
// ein gesperrter bleibt), außer auf einem anderen Bedienelement der Zeile. Zeilen mit eigenem Inhalt (nur-schalter: Profil mit Namen, Kachel mit Pfeilen)
// schalten nur am Schalter: ein Tipp auf den Namen hieße dort eher „wählen“ und blendete aus.
function schalterZeileTippen(ev) {
  const s = ev.target.closest?.(".zeile:not(.nur-schalter)")?.querySelector(":scope > input[type=checkbox]");
  if (s && !s.disabled && !ev.target.closest("a, button, input, select, textarea, label, summary")) s.click();
}
document.addEventListener("click", schalterZeileTippen);
// Ziehen mit dem Zeiger (D9): Ein Element mit data-ziehen="<Name>" startet mit der linken Taste die Funktion aus ZIEHEN (Griff in „Kacheln anpassen“).
const ZIEHEN = {uebersichtZiehen};
document.addEventListener("pointerdown", ev => {
  const e = ev.button === 0 && ev.target.closest?.("[data-ziehen]"), f = e && ZIEHEN[e.dataset.ziehen];
  if (f) f(ev, e);
});
document.addEventListener("change", ev => {
  const e = ev.target, f = e.dataset && WECHSEL[e.dataset.wechsel];
  if (f) f(e.type === "checkbox" ? e.checked : e.value, e);
});
