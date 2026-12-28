"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Bereiche der Navigation (aufbau.md 1 bis 3, 5): Seitenschlüssel bleiben, Bereiche und Reiter sind nur Darstellung. Dazu Weiterleitung alter Adressen
// und die Zahl der offenen Zu-tun-Einträge am Symbol des Live-Stands.
// Acht Bereiche in der gewünschten Reihenfolge (19.11.2026, 00:15); je Reiter [Seite, Beschriftung]. Eine Seite steht in genau einem Bereich.
// Der Name von start steht wie NAME_START (grundlage.js) als Text da, damit BEREICHE als JSON lesbar bleibt (tests/test_live_stand.py hält beide gleich).
const BEREICHE = [["start", "Live-Stand", [["start", "Live-Stand"]]],
  ["zeit", "Zeit", [["tag", "Tag"], ["woche", "Woche"], ["monat", "Monat"], ["suche", "Suche"]]],
  ["homeoffice", "Homeoffice", [["horest", "Spielraum"], ["jahr", "Jahr"]]],
  ["abwesenheit", "Abwesenheit", [["urlaub", "Urlaub"], ["krank", "Krank"], ["sondertage", "Sondertage"]]],
  ["auswertung", "Auswertung", [["monatsnachweis", "Monatsnachweis"], ["export", "Export"], ["steuer", "Steuer"]]],
  ["daten", "Daten", [["sicherung", "Sicherung"], ["sync", "Synchronisieren"]]],
  ["einstellungen", "Einstellungen", [["einstellungen", "Einstellungen"]]],
  ["hilfe", "Hilfe", [["hilfe", "Hilfe"]]]];
// Startreiter, wo nicht der erste: Woche ist die Hauptansicht (Wunsch 18.11.2026, damals in der Tableiste)
const BEREICH_START = {zeit: "woche"};
// Kurze Namen für die Tableiste bis 375 px (design.md F-NV1); eigene Tabelle, damit BEREICHE als JSON lesbar bleibt
const BEREICH_KURZ = {homeoffice: "HO", abwesenheit: "Abwesend"};
// Symbol je Bereich (Schlüssel aus SYM); neue Seiten ohne eigenes Symbol nutzen das ihres Bereichs
const BEREICH_SYM = {start: "start", zeit: "woche", homeoffice: "horest", abwesenheit: "urlaub", auswertung: "export", daten: "sicherung", einstellungen: "einstellungen", hilfe: "hilfe"};
// Unterseiten (#/<seite>/<unterseite>) mit den gewünschten Namen (19.11.2026, 00:15); Reihenfolge = Liste der Einstellungen
const UNTERSEITEN = {einstellungen: [["arbeitszeit", "Arbeitszeit und Regeln"], ["person", "Person und Startwerte"], ["aussehen", "Aussehen"], ["module", "Module und Profile"], ["geraete", "Geräte und Anmeldung"], ["ueber", "Über die App"]]};
// Alte Seitenschlüssel und ihr neues Ziel, damit Lesezeichen, Verlauf und ältere Zu-tun-Ziele weiter funktionieren.
const ALTE_ADRESSEN = {planung: "urlaub/planung", darstellung: "einstellungen/aussehen", abgleich: "sync", mehr: "start", admin: "einstellungen/geraete"};
// Zuletzt gewählter Reiter je Bereich, nur in dieser Sitzung (nach dem Neuladen wieder wie ab Werk, darum nicht im Browser-Speicher)
const REITER_ZULETZT = {};
const ADRESSE_START = "#/start";
const NAME_OHNE_HOMEOFFICE = "Jahr";                                   // Festlegung A4: ohne Homeoffice gibt es weder Quote noch Spielraum
const MENUE_WEG = "Menü";                                             // Kopf-Knopf #menue am Handy, Anfang eines Wegs zu Bereichen außerhalb der Leiste
const WEG_TRENNER = " → ";

// Eintrag [Schlüssel, Name, Reiter] des Bereichs, in dem eine Seite steht; unbekannte Seite: Live-Stand (start).
function bereichVon(seite) {
  return BEREICHE.find(([, , reiter]) => reiter.some(([s]) => s === seite)) || BEREICHE[0];
}
// Eintrag eines Bereichs über seinen Schlüssel.
const bereichEintrag = b => BEREICHE.find(([k]) => k === b) || BEREICHE[0];
// Fehlt eine Seite (Modul aus, Modus, Fassung ohne Sync)? Seiten ohne Funktion in SEITEN gelten als abgeschaltet.
const seiteWeg = s => !Object.hasOwn(SEITEN, s) || navWeg(s);
// Reiter eines Bereichs ohne abgeschaltete Seiten; ein Reiter fehlt ganz, er wird nicht ausgegraut.
const reiterSichtbar = b => bereichEintrag(b)[2].filter(([s]) => !seiteWeg(s));
// Bereich ohne sichtbaren Reiter: fehlt in Leiste, Seitenleiste und Menü.
const bereichWeg = b => !reiterSichtbar(b).length;
// Adresse beim Antippen eines Bereichs: zuletzt gewählter sichtbarer Reiter, sonst der Startreiter, sonst der erste sichtbare; ganz ohne Reiter der Live-Stand.
function bereichZiel(b) {
  const sichtbar = reiterSichtbar(b).map(([s]) => s);
  const ziel = [REITER_ZULETZT[b], BEREICH_START[b]].find(s => sichtbar.includes(s)) || sichtbar[0];
  return ziel ? seitenAdresse(ziel) : ADRESSE_START;
}
// Adresse eines Reiters; die Zeit-Reiter tragen das gemeinsame Datum mit (Tag → Woche zeigt die Woche des Tages).
const seitenAdresse = s => ZEIT_SEITEN.includes(s) ? zeitAdresse(s, zeitDatum) : "#/" + s;
// Name eines Bereichs für Leiste, Seitenleiste, Menü und Überschrift.
function bereichName(b) {
  return b === "homeoffice" && hoModus() === "kein" ? NAME_OHNE_HOMEOFFICE : bereichEintrag(b)[1];
}
// Kurzer Name für die Tableiste; ohne Homeoffice heißt der Bereich „Jahr“ und braucht keinen.
const bereichKurz = b => bereichName(b) === bereichEintrag(b)[1] ? BEREICH_KURZ[b] || "" : "";
// Bereiche hinter dem Kopf-Knopf „Menü“: alle außerhalb der Handy-Leiste, die nicht ganz abgeschaltet sind.
const menueBereiche = () => BEREICHE.map(([b]) => b).filter(b => !HANDY_NAV.includes(b) && !bereichWeg(b));
// Zurück-Pfeil im Kopf: auf allen Seiten der Bereiche außerhalb der Handy-Leiste.
const zurueckDa = s => !HANDY_NAV.includes(bereichVon(s)[0]);
// Übergeordnete Seite einer Unterseite (einstellungen/aussehen → einstellungen) oder leer; Ziel des Zurück-Pfeils in beiden Darstellungen.
const elternSeite = (seite, unter) => unterseiteName(seite, unter) ? seite : "";
const ZURUECK_NAME = "Zurück";
// Name des Zurück-Pfeils für Screenreader: auf einer Unterseite mit dem Namen der übergeordneten Seite.
const zurueckName = eltern => eltern ? `${ZURUECK_NAME} zu ${bereichVon(eltern)[2].find(([s]) => s === eltern)[1]}` : ZURUECK_NAME;
// Name einer Unterseite (z. B. „Person und Startwerte“) oder leer.
const unterseiteName = (seite, unter) => ((Object.hasOwn(UNTERSEITEN, seite) ? UNTERSEITEN[seite] : []).find(([u]) => u === unter) || [])[1] || "";
// Weg zu einer Seite für Hilfe und Meldungen, z. B. „Abwesenheit → Urlaub“; am Handy mit „Menü → “ davor, wenn der Bereich nicht in der Leiste steht.
function weg(seite, unterseite = "") {
  const [b, , reiter] = bereichVon(seite), teile = [bereichName(b)];
  if (reiter.filter(([s]) => !navWeg(s)).length > 1) teile.push(reiter.find(([s]) => s === seite)[1]);   // wie fensterTitel: nur bei mehreren sichtbaren Reitern
  if (unterseiteName(seite, unterseite)) teile.push(unterseiteName(seite, unterseite));
  if (document.body.dataset.design === "handy" && !HANDY_NAV.includes(b)) teile.unshift(MENUE_WEG);
  return teile.join(WEG_TRENNER);
}
// Verweis von Seite von auf Seite ziel für Hinweise (UX-Prüfung 05.12.2026): im selben Bereich „im Reiter <Link>“, sonst „unter <Link mit dem Weg>“; ein unbekanntes Ziel nennt den Weg wie weg().
function wegLink(von, ziel) {
  const [b, , reiter] = bereichVon(ziel), gleich = bereichVon(von)[0] === b;
  return `${gleich ? "im Reiter" : "unter"} <a href="#/${ziel}">${esc(gleich && reiter.find(([s]) => s === ziel)?.[1] || weg(ziel))}</a>`;
}
// Überschrift oben (h1 #titel): Name der Unterseite, sonst der Bereich (Meldung 26.11.2026: auf Unterseiten stand nur „Einstellungen“).
const kopfTitel = (seite, unter) => unterseiteName(seite, unter) || bereichName(bereichVon(seite)[0]);
// Titel des Fensters: Unterseite, sonst bei sichtbarer Leiste der Reiter, sonst der Bereich.
function fensterTitel(seite) {
  const [b, , reiter] = bereichVon(seite);
  return unterseiteName(seite, hashTeile()[1]) || (reiterSichtbar(b).length > 1 ? reiter.find(([s]) => s === seite)[1] : bereichName(b));
}
// Link eines Bereichs für Seitenleiste und Tableiste (Alias-Adresse); den Text setzt navBeschriften, er hängt an Modus und Modulen.
const navLink = b => `<a href="#/${b}" data-t="${b}">${sym(BEREICH_SYM[b])}<span class="nav-lang"></span><span class="nav-kurz" aria-hidden="true"></span></a>`;
// Schreibt Name und Kurzname in einen Link aus navLink; mit Kurzname trägt der Link den vollen Namen für den Screenreader.
// Der Live-Stand hat keinen Kurznamen, sein aria-label gehört der Zahl am Symbol.
function navBeschriften(a) {
  const b = a.dataset.t, kurz = bereichKurz(b);
  a.querySelector(".nav-lang").textContent = bereichName(b);
  a.querySelector(".nav-kurz").textContent = kurz;
  if (kurz) a.setAttribute("aria-label", bereichName(b));
  else if (b !== "start") a.removeAttribute("aria-label");
}
// Tableiste zu schmal für die Namen (Gerät mit Schrift 200 %, ab 411 dp reichen die Kurznamen nicht): nur noch Symbole, der Name steht dann als aria-label
// am Link (navVorlesername). Erst alles zeigen, dann messen; läuft nach navAnpassen und bei jeder Größenänderung.
function navPasst() {
  const nav = document.getElementById("nav");
  if (!nav) return;
  nav.classList.remove("nur-symbole");
  nav.classList.toggle("nur-symbole", nav.scrollWidth > nav.clientWidth + 1);
  nav.querySelectorAll("a[data-t]").forEach(a => { navBeschriften(a); navVorlesername(a); });
}
// Link der Tableiste ohne sichtbaren Namen (nur-symbole) und ohne eigenen aria-label (Zahl am Live-Stand): sein Name für den Screenreader.
function navVorlesername(a) {
  if (a.closest("#nav")?.classList.contains("nur-symbole") && !a.hasAttribute("aria-label")) a.setAttribute("aria-label", bereichName(a.dataset.t));
}

// ---- Adressen (aufbau.md 2): immer per replaceState, ohne Eintrag im Verlauf, in genau einem Schritt
// Neue Adresse zu den Teilen einer alten oder leer, wenn sie bleibt: alter Schlüssel (Rest dahinter bleibt), Alias eines Bereichs, unbekannte Unterseite.
function neueAdresse([schluessel, ...rest]) {
  if (Object.hasOwn(ALTE_ADRESSEN, schluessel)) return "#/" + [ALTE_ADRESSEN[schluessel], ...rest].join("/");
  if (BEREICHE.some(([b, , reiter]) => b === schluessel && !reiter.some(([s]) => s === schluessel))) return bereichZiel(schluessel);
  if (Object.hasOwn(UNTERSEITEN, schluessel) && rest.length && !unterseiteName(schluessel, rest[0])) return "#/" + schluessel;
  return "";
}
// Ziel einer Adresse mit Abschnitt (…/anordnen, #/woche/gleitzeit): Überschrift h oben ins Bild, Fokus darauf (der Screenreader sagt sie an). Ohne h nichts.
function ueberschriftZeigen(h) {
  if (!h) return;
  h.tabIndex = -1; h.scrollIntoView({block: "start"}); ueberschriftFokus(h, {preventScroll: true});
}
// Stellt eine alte Adresse (#/abgleich/…) auf die neue um (#/sync/…), ohne Eintrag im Verlauf. Erste Anweisung von zeigen().
function adresseUmstellen() {
  const ziel = neueAdresse(hashTeile());
  if (ziel) history.replaceState(history.state, "", ziel);
}

// ---- Zu tun: Einträge und Zahl am Symbol des Live-Stands (aufbau.md 5); in der Grundlage, weil Start und Rückkehr sie brauchen
const ZUTUN_STUFEN = {rot: "Dringend", gelb: "Bald erledigen", info: "Hinweis"};
// Liest eine gemerkte Liste oder Zuordnung dieses Geräts (JSON in speicher), bei Unsinn leer; nur noch für die alten Merker (zutunMerkerUebernehmen).
const zutunGemerkt = (schluessel, leer) => { try { return JSON.parse(speicher.l(schluessel, "")) || leer; } catch (e) { return leer; } };
// Ist „Zu tun“ an (Modul an und unter „Kacheln anpassen“ nicht ausgeblendet)? Aus heißt ganz aus: keine Karte, keine roten Einträge oben, keine Zahl.
const zutunAn = () => modulAn("zutun") && !uebersichtLesen().aus.includes("zutun");
// Einträge „Zu tun“ vom Server; die eigenständige Web-App gibt das Datum der letzten Sicherung mit (liegt nur im Browser). Fehler oder „Zu tun“ aus: null,
// dann erscheint das Band zur Sicherung (ZUTUN_IDS bleibt leer).
function zutunLaden() {
  if (!zutunAn()) return Promise.resolve(null);
  const sicherung = PLATTFORM === "browser" ? "?letzte_sicherung=" + encodeURIComponent(speicher.l("ho_gesichert", "")) : "";
  return zutunMerkerUebernehmen().then(() => api("GET", "/zutun" + sicherung)).catch(() => null);
}
// Nur Kennungen der richtigen Form (wie db_schema.ZUTUN_KENNUNG): eine abgelehnte hielte die Übernahme sonst bei jedem Laden an.
const ZUTUN_KENNUNG = /^[a-z0-9-]{1,60}$/;
// Übernimmt alte Merker „Später“ und „Nicht mehr zeigen“ aus dem Browser-Speicher in den Dienst: bis 16.12.2026 lagen sie nur dort, seitdem merkt sie der Dienst und synchronisiert sie (Auftrag 16.12.2026).
// Alte Merker gehen einmal dorthin („Später“ nur, solange es gilt, mit seinem Datum, sonst begänne beim Dienst ein volles „Später“ ab heute), gelöscht erst, wenn alle angenommen sind; in der Demo bleiben sie für später liegen.
async function zutunMerkerUebernehmen() {
  const spaeter = Object.entries(zutunGemerkt("ho_zutun_spaeter", {})).filter(([, bis]) => Date.parse(bis) > Date.now()).map(([id, bis]) => ({id, art: "spaeter", bis: datumZuIso(new Date(bis))}));
  const aus = [].concat(zutunGemerkt("ho_zutun_aus", [])).map(id => ({id, art: "aus"}));
  const alle = [...spaeter, ...aus].filter(m => typeof m.id === "string" && ZUTUN_KENNUNG.test(m.id));
  if (!alle.length) return;
  try {
    if ((DEMO || await api("GET", "/demo")).aktiv) return;
    for (const m of alle) await api("POST", "/zutun/ausblenden", m);
  } catch (e) { return; }
  speicher.s("ho_zutun_spaeter", ""); speicher.s("ho_zutun_aus", "");
}
// Gültige, nicht ausgeblendete Einträge einer Antwort von GET /api/zutun (die Karte zeigt genau diese; ausgeblendet markiert der Dienst).
const zutunSichtbar = antwort => (antwort?.eintraege || []).filter(e => e && ZUTUN_STUFEN[e.stufe] && typeof e.id === "string" && !e.ausgeblendet);
// Zahl am Symbol aus einer Antwort von GET /api/zutun.
function zutunZahl(antwort) { zutunZahlSetzen(zutunSichtbar(antwort).length); }
// Quote-Hinweise in „Zu tun“ und der Zeitraum ihrer Ampel-Kachel: steht die Kachel auf dem Live-Stand, fehlt der Hinweis (dieselbe Lage nicht zweimal).
const ZUTUN_AMPEL = {"quote-monat": "monat", "quote-grenze": "jahr"};
// Antwort von GET /api/zutun ohne die Quote-Hinweise der Zeiträume in ampeln (["monat", "jahr"], Ampel-Kachel sichtbar); ohne Antwort unverändert.
function zutunOhneAmpel(antwort, ampeln) {
  if (!antwort) return antwort;
  return {...antwort, eintraege: (antwort.eintraege || []).filter(e => !ampeln.includes(ZUTUN_AMPEL[e?.id]))};
}
// Zeiträume, deren Ampel-Kachel auf dem Live-Stand steht und warnt (gelb oder rot; aus: unter „Kacheln anpassen“ ausgeblendete): nur deren Quote-Hinweis
// wäre doppelt. Eine grüne Ampel sagt nichts zur Gefahr, dann bleibt der Hinweis in „Zu tun“.
const ampelnWarnend = (qa, aus) => ["monat", "jahr"].filter(art => ["gelb", "rot"].includes(quoteAmpelWahl(qa, art)?.stufe) && !aus.includes("quotekarte_" + art));
// Ob der Dienst die Karte „Erster Start“ anbietet (leere App, keine Demo, kein Synchronisieren, noch nicht erledigt); ohne Antwort: nein.
const einrichtungOffen = () => api("GET", "/einrichtung").then(e => !!e?.zeigen, () => false);
// Zahl am Symbol von jeder Seite aus, gezählt wie die Karte „Zu tun“ des Live-Stands: während der Einrichtung keine (UX-Prüfung 05.12.2026),
// Quote-Hinweise ohne die, deren Ampel-Kachel dort warnt. Die Ampel wird nur gefragt, wenn ein Quote-Hinweis dabei ist.
async function zutunZahlLaden() {
  const zt = await zutunLaden();
  if (!zt || await einrichtungOffen()) { zutunZahlSetzen(0); return; }
  const qa = zt.eintraege?.some(e => ZUTUN_AMPEL[e?.id]) ? await quoteAmpelLaden(heute.getFullYear(), heute.getMonth() + 1) : null;
  zutunZahl(zutunOhneAmpel(zt, ampelnWarnend(qa, uebersichtLesen().aus)));
}
// Setzt die Zahl am Symbol auf n, aber nur, wenn die Karte „Zu tun“ zu sehen wäre: Modul aus oder unter „Kacheln anpassen“ ausgeblendet: keine Zahl.
function zutunZahlSetzen(n) { zahlAmSymbol(zutunAn() ? n : 0); }
// Setzt an „Live-Stand“ in Tableiste und Seitenleiste ein Abzeichen mit n (nur als Zahl ausgegeben) und den Text für den Screenreader; bei 0 keins.
function zahlAmSymbol(n) {
  const zahl = Number(n) > 0 ? Number(n) : 0;
  document.querySelectorAll("#nav a[data-t=start], #seitennav a[data-t=start]").forEach(a => {
    a.querySelector(".zahl")?.remove();
    if (!zahl) { a.removeAttribute("aria-label"); navVorlesername(a); return; }
    a.insertAdjacentHTML("beforeend", `<span class="zahl" aria-hidden="true">${zahl}</span>`);
    a.setAttribute("aria-label", `${bereichName("start")}, ${zahl} ${zahl === 1 ? "Hinweis" : "Hinweise"}`);
  });
}

// ---- Kacheln anpassen (Wunsch 22.11.2026, bis 24.11.2026 „Übersicht anordnen“): Karten zeigen oder ausblenden und ihre Reihenfolge, je Gerät (speicher, nicht im Profil, nicht synchronisiert).
// „Heute“ mit der Stempeluhr bleibt fest oben; Einrichtung und Demo-Angebot davor auch. Hier, weil Live-Stand und Einstellungen sie brauchen.
const UEBERSICHT_SPEICHER = "ho_uebersicht";
// Anordbare Karten in der Standardreihenfolge (Entscheidung des Entwicklers 24.11.2026: Heute | Diese Woche direkt unter der Heute-Karte, dann Gleitzeit;
// dann Zu tun, die Quoten und der Rest; seit Plan 09.12.2026 (D2) Quote-Ampel und Ring je Zeitraum als eine Karte; seit 16.12.2026 stehen rote und gelbe Einträge
// von „Zu tun“ fest unter Heute, der Platz hier gilt für die Hinweise):
// Name für die Liste und ob es die Karte gibt (Modul an, Quote mit zwei Arbeitsorten oder mit Grenze).
const UEBERSICHT_KACHELN = [
  {id: "tag", name: "Heute", da: () => true},
  {id: "woche", name: "Diese Woche", da: () => modulAn("woche")},
  {id: "gleitzeit", name: "Gleitzeit", da: () => modulAn("gleitzeit")},
  {id: "zutun", name: "Zu tun", da: () => modulAn("zutun")},
  {id: "jahreswechsel", name: "Jahreswechsel (im Januar)", da: () => true},
  {id: "quotekarte_monat", name: "Quote Monat", da: () => !einOrt()},
  {id: "quotekarte_jahr", name: "Quote Jahr", da: () => !einOrt()},
  {id: "urlaub", name: "Urlaub", da: () => modulAn("urlaub")},
  {id: "krank", name: "Krank", da: () => modulAn("krank")},
  {id: "freizeit", name: "Freizeitkonto", da: () => modulAn("freizeit")},
];
// Neue Karten, die in einer gemerkten Folge direkt vor einer anderen stehen sollen statt am Ende (Entscheidung des Entwicklers 24.11.2026)
const UEBERSICHT_VOR = {tag: "woche"};
// Alte Namen für mehrere spätere (Auftrag 29.11.2026: eine Quote-Ampel wurde zwei), in Folge und „aus“
const UEBERSICHT_ALT = {quote: ["quote_monat", "quote_jahr"]};
// Teile, aus denen eine Karte entstand (Plan 09.12.2026, D2): Ampel und Ring des Zeitraums. In der Folge steht die Karte am Platz des ersten Teils;
// aus ist sie nur, wenn jeder Teil, den es gab, aus war (Ampel nur mit Grenze, Ring nur mit zwei Orten): ein sichtbarer Teil geht nie verloren.
const UEBERSICHT_TEILE = {quotekarte_monat: {ampel: "quote_monat", ring: "monat"}, quotekarte_jahr: {ampel: "quote_jahr", ring: "jahr"}};
// Gemerkte Anordnung {folge, aus}, robust gelesen: nur bekannte Namen ohne Doppelte, fehlende (neue Karten) hängen am Ende an, außer sie stehen in
// UEBERSICHT_VOR (dann vor ihrer Nachbarin, wenn die gemerkt ist); alte Namen nach UEBERSICHT_ALT und UEBERSICHT_TEILE; Unlesbares ist der Standard.
function uebersichtLesen() {
  let w = null;
  try { w = JSON.parse(speicher.l(UEBERSICHT_SPEICHER, "")); } catch (e) {}
  const ids = UEBERSICHT_KACHELN.map(k => k.id);
  const bekannt = x => [...new Set(x.filter(id => ids.includes(id)))];
  const alt = x => Array.isArray(x) ? x.flatMap(id => Object.hasOwn(UEBERSICHT_ALT, id) ? UEBERSICHT_ALT[id] : [id]) : [];
  const karte = id => Object.keys(UEBERSICHT_TEILE).find(k => Object.values(UEBERSICHT_TEILE[k]).includes(id)) || id;
  const folge = bekannt(alt(w?.folge).map(karte));
  for (const [neu, vor] of Object.entries(UEBERSICHT_VOR)) if (!folge.includes(neu) && folge.includes(vor)) folge.splice(folge.indexOf(vor), 0, neu);
  const aus = alt(w?.aus), teilAus = (id, gab) => aus.includes(id) || !gab;
  const ganzAus = Object.keys(UEBERSICHT_TEILE).filter(k => {
    const {ampel, ring} = UEBERSICHT_TEILE[k];
    return (aus.includes(ampel) || aus.includes(ring)) && teilAus(ampel, mitGrenze()) && teilAus(ring, !einOrt());
  });
  return {folge: [...new Set([...folge, ...ids])], aus: bekannt([...aus, ...ganzAus])};
}
// Karten für die Liste der Einstellungen in der gemerkten Folge, nur die es gibt.
function uebersichtListe() {
  return uebersichtLesen().folge.map(id => UEBERSICHT_KACHELN.find(k => k.id === id)).filter(k => k.da());
}
// Schiebt eine Karte um schritt (-1 hoch, 1 runter) an der nächsten gelisteten vorbei und merkt das; Karten, die es nicht gibt, bleiben an ihrem Platz.
// Rückgabe: ob sich etwas geändert hat (am Rand nicht).
function uebersichtSchieben(id, schritt) {
  const stand = uebersichtLesen(), da = uebersichtListe().map(k => k.id);
  const i = da.indexOf(id), j = i + schritt;
  if (i < 0 || j < 0 || j >= da.length) return false;
  const a = stand.folge.indexOf(id), b = stand.folge.indexOf(da[j]);
  [stand.folge[a], stand.folge[b]] = [stand.folge[b], stand.folge[a]];
  speicher.s(UEBERSICHT_SPEICHER, JSON.stringify(stand));
  return true;
}
// Setzt die Folge der gelisteten Karten auf ids (Ziehen am Griff, D9): Die gelisteten Karten tauschen nur unter sich die Plätze, Karten, deren Modul aus ist,
// bleiben an ihrem. Rückgabe false (nichts gespeichert), wenn ids nicht genau die gelisteten Karten sind.
function uebersichtFolgeSetzen(ids) {
  const stand = uebersichtLesen(), da = uebersichtListe().map(k => k.id);
  if (ids.length !== da.length || !da.every(id => ids.includes(id))) return false;
  da.map(id => stand.folge.indexOf(id)).sort((x, y) => x - y).forEach((platz, i) => { stand.folge[platz] = ids[i]; });
  speicher.s(UEBERSICHT_SPEICHER, JSON.stringify(stand));
  return true;
}
