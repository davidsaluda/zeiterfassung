"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Sekunden als hh:mm:ss.
const uhr = s => { s = Math.max(0, Math.floor(s)); return `${pad(Math.floor(s / 3600))}:${pad(Math.floor(s / 60) % 60)}:${pad(s % 60)}`; };

// ---- Stempeluhr: Kommen / Gehen
let stempelDaten = null;
const STEMPEL_KOMMEN = "Kommen", STEMPEL_GEHEN = "Gehen", STEMPEL_PAUSE = "Pause", STEMPEL_WEITER = "Weiter";
// Verwerfen der laufenden Zeit: eigener Textknopf unter der Reihe, Rückfrage mit Gegenstand auf beiden Knöpfen
const STEMPEL_VERWERFEN = "Laufende Zeit verwerfen";
const STEMPEL_VERWERFEN_FRAGE = "Laufende Zeit verwerfen?\n\nEs wird nichts gebucht.", STEMPEL_VERWORFEN = "Verworfen. Es wurde nichts gebucht.";
// Zeitfelder der Blätter der Stempeluhr: Lehnt der Dienst eine Zeit ab, ohne ein Feld zu nennen, markiert formFehler das erste unlesbare davon (wie im Tagesblatt)
const STEMPEL_ZEITFELDER = "#s-beginn, #s-ende, #s-pause, #gv-ende, #bk-beginn";
const STEMPEL_WEITER_NAME = "Weiter (Kommen buchen)";                  // Name der Knöpfe „Weiter“ für Screenreader (Band, Stempel-Taste)
// Beschriftung des Stempel-Knopfs (Auftrag 29.11.2026): „Gehen (14:32)“ mit der Uhrzeit von jetzt, wenn die Uhr läuft (Gehen bucht bis jetzt),
// in einer Pause von heute „Weiter“, sonst „Kommen“.
const stempelKnopf = d => d && d.laeuft ? `${STEMPEL_GEHEN} (${jetztZeit()})` : pauseHeute() ? STEMPEL_WEITER : STEMPEL_KOMMEN;
// Name desselben Knopfs für Screenreader: „Gehen, jetzt 14:32, Stempeluhr öffnen“ (die Klammer läse sich schlecht vor; er öffnet das Blatt), sonst wie die Beschriftung.
const stempelKnopfName = d => d && d.laeuft ? `${STEMPEL_GEHEN}, jetzt ${jetztZeit()}, Stempeluhr öffnen` : stempelKnopf(d);
// Name der mittleren Taste bei laufender Uhr: „Gehen jetzt buchen, 14:32“. Sie bucht ohne Blatt aus (schnellGehen), darum ein anderer Name als stempelKnopfName;
// seit einem früheren Tag öffnet sie das Blatt und heißt dann wie stempelKnopfName.
const gehenSofortName = () => stempelFrueher() ? stempelKnopfName(stempelDaten) : `${STEMPEL_GEHEN} jetzt buchen, ${jetztZeit()}`;
// Name der mittleren Taste für Screenreader: Gehen sofort (gehenSofortName), ohne Modul Stempeluhr „Heute eintragen“, in einer Pause von heute Weiter, sonst Kommen.
const stempelTasteName = () => stempelDaten?.laeuft ? gehenSofortName() : !modulAn("stempel") ? "Heute eintragen" : pauseHeute() ? STEMPEL_WEITER_NAME : "Kommen buchen";
// Hauptknopf der Karte Heute (Entscheidung des Entwicklers 16.12.2026): Mit nur einem Ort gibt es nichts zu wählen, er nimmt den Schnellweg der
// mittleren Taste (plusTaste: sofort buchen mit Rückgängig, Uhr seit früherem Tag im Blatt) und heißt wie sie; mit zwei Orten öffnet er das Blatt (D1, 09.12.2026).
const hauptKnopfAktion = () => einOrt() ? "plusTaste" : "stempelBlatt";
const hauptKnopfName = d => einOrt() ? stempelTasteName() : stempelKnopfName(d);
// Hält Beschriftung und Namen der Gehen-Knöpfe (Karte Heute, Stempel-Taste, Band) im Minutentakt auf der Uhrzeit; geschrieben wird nur bei Änderung.
function gehenLaufend() {
  if (!stempelDaten?.laeuft) return;
  const text = stempelKnopf(stempelDaten), name = stempelKnopfName(stempelDaten), karte = $("#hk-gehen");
  if (karte && karte.textContent !== text) { karte.textContent = text; karte.setAttribute("aria-label", hauptKnopfName(stempelDaten)); }
  for (const [e, n] of [[$("#fab"), gehenSofortName()], [$("#b-gehen"), name]]) if (e && e.getAttribute("aria-label") !== n) e.setAttribute("aria-label", n);
}
// ---- Pause und Weiter (Auftrag vom 25.11.2026): „Pause“ bucht Gehen, „Weiter“ bucht Kommen; die Lücke dazwischen zählt auf die Pflichtpause an.
// Dass das letzte Gehen eine Pause war, merkt sich der Dienst (U21): GET /api/stempel nennt sie als „pause“ {datum, seit, art}, solange keine Uhr läuft
// und am Tag danach nichts gebucht ist. So zeigt jedes Gerät desselben Dienstes „Weiter“. Der lokale Speicher hält nur „Nicht mehr zeigen“ je Pause.
const PAUSE_MERKER = "ho_pause";
const PAUSE_OFFEN = "Pause seit {seit} Uhr am {tag} nicht beendet. Nachtragen?";
// Die offene Pause aus dem Stand des Dienstes {datum, seit, art} oder null.
function pauseGemerkt() { const p = stempelDaten?.pause; return p && typeof p === "object" && typeof p.datum === "string" ? p : null; }
// Läuft heute eine Pause (gemerkt, keine Uhr läuft)?
const pauseHeute = () => !(stempelDaten && stempelDaten.laeuft) && pauseGemerkt()?.datum === zeitHeuteIso();
// „Pause“: bucht die laufende Zeit aus (Gehen, Pflichtpause rechnet der Dienst über den ganzen Tag); der Dienst merkt die Pause für Band und Weiter.
// angaben {art, ende, freigabe} kommen aus dem Blatt; Karte und Taste P rufen ohne auf: Ort der Uhr, jetzt, ohne Freigabe.
async function pauseMachen({art = stempelDaten.art, ende = jetztZeit(), freigabe = false} = {}) {
  try {
    const r = await api("POST", "/stempel", {aktion: "stop", art, ende, pause: null, freigabe, als_pause: true});   // Dienst merkt „Pause um …“
    stempelUebernehmen(r, true);
    const text = gehenText(r, STEMPEL_PAUSE);
    rueckgaengigZeigen(r, text) || toast(text);
  } catch (e) { formFehler($("#s-fehler"), e.message, {zeitfelder: STEMPEL_ZEITFELDER}); }
}
// „Weiter“: Kommen mit Ortswahl; mit nur einem Ort sofort.
function weiterMachen() { return einOrt() ? kommenMit(einOrt()) : weiterBlatt(); }
// Blatt „Weiter“, vorbelegt mit dem Ort vor der Pause; es bucht erst mit seinem Knopf, auch bei nur einem Ort.
function weiterBlatt() {
  const p = pauseGemerkt() || {}, art = p.art || "ho";
  blatt(`<h3>${STEMPEL_WEITER}</h3><p class="hinweis mitte">Pause seit ${esc(p.seit || "")} Uhr. Beginn jetzt (${jetztZeit()} Uhr).</p>
    ${artWahl("w-art", art, "Wo arbeitest du weiter?")}<div id="s-fehler"></div>
    <div class="knoepfe"><button class="prim" id="w-ok">${STEMPEL_WEITER}</button></div>`);
  artBinden("w-art");
  $("#w-ok").onclick = gesperrt(() => kommenMit(artWert("w-art")));
}
// Band einer Pause von heute (ohne laufende Uhr): „Pause seit 10:30“ und „Weiter ›“, beides öffnet Weiter.
function pauseBand(b) {
  const seit = esc(pauseGemerkt().seit);
  b.dataset.pause = 1;
  b.innerHTML = `<button type="button" id="b-korrektur" aria-label="${STEMPEL_PAUSE} seit ${seit} Uhr. ${STEMPEL_WEITER}"><i></i><span>${STEMPEL_PAUSE} seit\u00a0${seit}</span></button>`
    + `<button type="button" id="b-gehen" aria-label="${STEMPEL_WEITER_NAME}"><u>${STEMPEL_WEITER} ›</u></button>`;
  for (const id of ["#b-korrektur", "#b-gehen"]) $(id).onclick = gesperrt(weiterMachen);
}
// Beim Start der App (Pausenregel Punkt 8): eine Pause von einem früheren Tag ohne Weiter einmal melden, mit Sprung zur Seite Tag; „Nicht mehr zeigen“
// vergisst sie (je Fall). Nicht in der Demo, nicht über einem Blatt.
async function pauseOffenPruefen() {
  const p = pauseOffen();
  if (!p || blattOffen()) return;
  try { if ((DEMO || await api("GET", "/demo")).aktiv) return; } catch (e) { return; }
  blatt(`<h3>${STEMPEL_PAUSE} nicht beendet</h3><p id="pause-offen">${esc(PAUSE_OFFEN.replace("{seit}", p.seit).replace("{tag}", de(p.datum)))}</p>
    <div class="knoepfe"><a class="btn prim" id="po-tag" href="#/tag/${esc(p.datum)}">Nachtragen</a><button id="po-aus">Nicht mehr zeigen</button></div>`);
  for (const id of ["#po-tag", "#po-aus"]) $(id).onclick = () => { speicher.s(PAUSE_MERKER, pauseSchluessel(p)); blattZu(); };
}
// Schlüssel einer Pause für „Nicht mehr zeigen“: „JJJJ-MM-TT hh:mm“.
const pauseSchluessel = p => `${p.datum} ${p.seit}`;
// Offene Pause eines früheren Tages, die auf diesem Gerät noch nicht weggeklickt ist, oder null.
function pauseOffen() {
  const p = pauseGemerkt();
  return p && p.datum < zeitHeuteIso() && speicher.l(PAUSE_MERKER, "") !== pauseSchluessel(p) ? p : null;
}
// Seiten, die nach jeder Stempel-Aktion neu zeichnen: ihr Inhalt (Kacheln, Leerkarte „Noch nichts eingetragen“) hängt an der laufenden Uhr;
// die Seite Tag folgt ihr selbst (tagLaufend).
const STEMPEL_NEU_ZEICHNEN = ["start", "woche"];
let stempelStandNr = 0;   // zählt jeden neuen Stand der Uhr: eine späte Antwort mit älterer Nummer wird verworfen
// Neuer Stand nach Kommen, Gehen oder Verwerfen: Banner, Stempel-Taste und die Seiten aus STEMPEL_NEU_ZEICHNEN folgen sofort.
// Andere Seiten werden nur neu gezeichnet, wenn sich Tagesdaten geändert haben (sonst gingen dort Eingaben verloren).
function stempelUebernehmen(daten, tagGeaendert) {
  stempelStandNr++; stempelDaten = daten; stempelDaten.t0 = Date.now();
  blattZuOhneFrage(); stempelAnzeige();
  if (tagGeaendert) zeigen().then(tagSpalteAuffrischen);            // die Spalte am Rechner zeigt sonst den Stand vor der Buchung
  else if (STEMPEL_NEU_ZEICHNEN.includes(seitenName())) zeigen();
  else quoteAmpelLaufend(true);                                     // Monat und Jahr: Quote-Karte gleich mit dem neuen Stand der Uhr, nicht erst im 60-s-Takt
}
// Holt den Stand der Stempeluhr und zeichnet Banner und Stempel-Taste.
async function stempelLaden() {
  try { stempelDaten = await api("GET", "/stempel"); stempelDaten.t0 = Date.now(); } catch (e) { stempelDaten = null; }
  stempelAnzeige();
}
// Läuft die Zeit seit einem früheren Tag, nennt die Anzeige den Tag (gebucht wird auf den Tag des Beginns).
// Sind es dann schon mehr als 10 Stunden, wurde „Gehen“ vergessen: Das Ende wird nicht mit „jetzt“ vorbelegt.
const STEMPEL_VERGESSEN_S = 10 * 3600;
const GEHEN_HINWEIS_VORGABE_MIN = 9 * 60 + 55;   // wie konfig.STANDARD[GEHEN_HINWEIS_MIN]: erste Frage 09:55, letzte um 10:00
// Dauer in Sekunden, ab der „Gehen“ als vergessen gilt: Regel gehen_hinweis_min (Einstellungen › Arbeitszeit), sonst die Vorgabe von 09:55 Stunden.
const gehenGrenzeS = () => (KONFIG.gehen_hinweis_min || GEHEN_HINWEIS_VORGABE_MIN) * 60;
// Läuft die Stempeluhr seit einem früheren Tag?
function stempelFrueher() {
  const h = wanduhr(), d = stempelDaten;
  return !!(d && d.laeuft && d.start_datum && d.start_datum !== iso(h.getFullYear(), h.getMonth() + 1, h.getDate()));
}
// Beginnt die Uhr erst an einem künftigen Tag (Synchronisieren von einem Gerät mit falschem Datum)? Dann hilft nur „Beginn korrigieren“.
const beginnKuenftig = () => stempelFrueher() && stempelDaten.start_datum > zeitHeuteIso();
// Starttag der Stempeluhr als TT.MM.JJJJ.
const stempelTag = () => stempelDaten.start_datum.split("-").reverse().join(".");
// Text „seit …“: Uhrzeit des Beginns, bei einem früheren Tag mit Datum.
const stempelSeit = () => stempelFrueher() ? `${stempelTag().slice(0, 6)}, ${stempelDaten.start_text}` : stempelDaten.start_text;
// Sekunden, die die Stempeluhr schon läuft (Stand vom Server plus die Zeit seitdem).
function stempelSekunden() { return stempelDaten && stempelDaten.laeuft ? stempelDaten.sekunden + (Date.now() - stempelDaten.t0) / 1000 : 0; }
// Minuten der laufenden Uhr ohne Runden (Zählregel K4): Minute(jetzt) − Minute(Beginn). Der Dienst liefert den Beginn ohne Sekunden, darum
// reicht Abschneiden der Sekunden seit dem Beginn; so zählen Kacheln, Band und Vorbelegung der Pause wie „Gehen“.
const stempelMinuten = () => Math.floor(stempelSekunden() / 60);
// Läuft die Stempeluhr seit heute (ihre Zeit zählt dann für heute)?
const stempelHeute = () => !!(stempelDaten && stempelDaten.laeuft) && !stempelFrueher();
// Ort der laufenden Uhr kurz: „HO“ oder „Büro“.
const stempelOrt = () => stempelDaten.art === "ho" ? "HO" : "Büro";
// Minuten, um die „Gehen“ jetzt das Ist des Tages erhöhen würde (Tagesrechnung des Dienstes: Pflichtpause, Kappzeit; Stücke „live“ von GET /api/stempel),
// für die Kacheln des Live-Stands und die Seite Tag. Minute = Ende-Minute minus Beginn-Minute, Sekunden fallen weg (K4). 0, wenn keine Uhr läuft oder
// sie seit einem früheren Tag läuft (die Zeit gehört dann zu jenem Tag).
function laufendeMinuten() { return stempelHeute() ? stueckWert(stempelDaten.live) : 0; }
// Minuten, um die „Gehen“ jetzt das Gleitzeit-Konto ändert (Stücke „konto_live“ von GET /api/stempel, woche.konto_zuwachs: freie Tage, Auffüllung
// „Krank im Dienst“, Dienstbefreiung, Beginn des Kontos und Kappung schon gerechnet), für die Kachel „Gleitzeit“; 0 wie laufendeMinuten und ohne Stücke
// (älterer Dienst): stueckWert zählte sonst jede Minute, auch an freien Tagen.
const laufendesKonto = () => stempelHeute() && stempelDaten.konto_live ? stueckWert(stempelDaten.konto_live) : 0;
// Minuten, um die „Gehen“ jetzt das Freizeitkonto ändert (Stücke „freizeit_live“, woche.freizeit_zuwachs: nur an freien Tagen, nicht vor „ab“), für die
// Kachel „Freizeitkonto“ und die Karte der Seite Sondertage; 0 wie laufendesKonto, auch ohne Stücke (älterer Dienst).
const laufendeFreizeit = () => stempelHeute() && stempelDaten.freizeit_live ? stueckWert(stempelDaten.freizeit_live) : 0;
// Wert der Stücke [Minute ab Beginn, Wert, Steigung] in der Minute der laufenden Uhr (Beginn ohne Sekunden, K4); ohne Stücke zählt jede Minute.
function stueckWert(stuecke) {
  const i = stempelMinuten(), [von, wert, steigung] = (stuecke || []).reduce((s, x) => x[0] <= i ? x : s, [0, 0, 1]);
  return wert + steigung * (i - von);
}
// Zählt die laufende Uhr in Ist und Saldo der Woche mit (Kachel des Live-Stands und Karte der Seite Woche)? tage: Tage aus GET /woche. Nein, wenn heute
// nicht darunter ist, frei ist (Wochenende, Feiertag) oder vor „ab“ liegt: „Gehen“ bucht dann an freien Tagen ins Freizeitkonto, vor „ab“ in kein Konto (bericht.woche).
function uhrZaehltInWoche(tage) {
  const heute = tage.find(t => t.datum === zeitHeuteIso());
  return !!heute && !heute.frei && !heute.vor_beginn;
}
// Hält „Heute“, „Diese Woche“ und „Gleitzeit“ des Live-Stands (Ist, Saldo, Konto, Bild, Balken, „Läuft seit“), die Karte der Seite Tag, die Karte „Diese Woche“,
// Summen und Zeilen von heute auf Monat und Jahr (quoteLiveZeichnen) und den Hinweis zur Pflichtpause mit der laufenden Uhr aktuell.
function gleitzeitLaufend() {
  [$("#gz-tag"), $("#gz-kw")].forEach(e => { if (e) e.textContent = zeitText(+e.dataset.min + laufendeMinuten()); });
  uebersichtLaufend();
  gzKachelLaufend();
  freizeitLaufend();
  fortschrittLaufend();
  tagLaufend();
  wocheLaufend();
  quoteLiveZeichnen(`${laufendeMinuten()}/${laufendesKonto()}`);
  feierabendLaufend();
  gehenLaufend();
  pflichtHinweisLaufend();
  livePunktLaufend();
}
// Punkt „zählt live mit“ neben dem Titel (index.html #live-punkt; zu sehen nur auf dem Live-Stand, das regelt start.css): da, solange die Uhr seit heute läuft.
// Geschrieben wird nur bei einer Änderung, der Sekundentakt lässt Screenreader und Fokus in Ruhe.
function livePunktLaufend() {
  const p = $("#live-punkt"), weg = !stempelHeute();
  if (p && p.hidden !== weg) p.hidden = weg;
}
// ---- Live-Stand mit der laufenden Uhr (Kacheln Heute und Diese Woche, Karte Heute; Bauer in seiten/start.js)
// Satz „Tagessoll erreicht (+00:20)“ ohne das Plus: Text von woche.ZIEL_ERREICHT, ein Test hält beide gleich.
const ZIEL_ERREICHT_JS = "Tagessoll erreicht ()";
// Text „Tagessoll erreicht (+00:20)“ für plus Minuten (ab 0), Vorzeichen immer wie woche.fmt_saldo.
const zielErreicht = plus => ZIEL_ERREICHT_JS.replace("()", `(+${zeitText(plus)})`);
// Satz „Noch 03:12 bis Tagessoll“ für rest Minuten: Text von woche.ZIEL_NOCH, ein Test hält beide gleich.
const ZIEL_NOCH_JS = "Noch () bis Tagessoll";
const zielNoch = rest => ZIEL_NOCH_JS.replace("()", zeitText(rest));
// Bringt die Kacheln Heute und Diese Woche auf den Stand der Uhr (Saldo, Satz „Tagessoll erreicht“) und die Karte Heute („Läuft seit“). Geschrieben wird nur, wenn sich
// der Text ändert (höchstens einmal je Minute), kein aria-live: Screenreader und Fokus bleiben in Ruhe. Auf anderen Seiten nichts.
function uebersichtLaufend() {
  for (const e of [$("#gz-saldo-tag"), $("#gz-saldo-kw")]) {
    const m = e ? +e.dataset.min + laufendeMinuten() : 0, txt = zeitText(m, true);
    if (e && e.zuletzt !== txt) { e.textContent = txt; e.className = `saldo ${saldoKlasse(m)}`; e.zuletzt = txt; }
  }
  // Satz aus derselben Minute wie „Saldo heute“; „Bis 16:12 …“ (ohne data-noch) bleibt, bis das Soll erreicht ist
  const z = $("#gz-ziel-tag"), plus = z ? +z.dataset.min + laufendeMinuten() : 0;
  const satz = !z || laufendeMinuten() <= 0 ? "" : plus >= 0 ? zielErreicht(plus) : "noch" in z.dataset ? zielNoch(-plus) : "";
  if (satz && z.zuletzt !== satz) { z.textContent = satz; z.zuletzt = satz; }
  const l = $("#hk-lauf"), lauf = laufText();
  if (l && l.zuletzt !== lauf) { l.textContent = lauf; l.zuletzt = lauf; }
}
// Stand des Freizeitkontos als Saldo (Kachel und Seite Sondertage): min und text vom Dienst, mit der laufenden Uhr (laufendeFreizeit) im Format von gzSaldo;
// data-min und data-gezeigt für freizeitLaufend.
function freizeitStand(min, text) {
  const m = Number(min) + laufendeFreizeit();
  return `<span id="fz-konto" class="saldo ${saldoKlasse(m)}" data-min="${Number(min)}" data-gezeigt="${m}">${laufendeFreizeit() ? gzSaldo(m) : esc(text)}</span>`;
}
// Schreibt den Saldo m (Minuten) in das Element e (Text gzSaldo, Farbe saldoKlasse), nur bei neuem Stand; erster Vergleich mit dem gezeichneten
// Stand (data-gezeigt). Rückgabe true, wenn geschrieben wurde; ohne e false. Für freizeitLaufend und gzKachelLaufend.
function saldoLaufend(e, m) {
  if (!e || (e.zuletzt ?? +e.dataset.gezeigt) === m) return false;
  e.zuletzt = m; e.textContent = gzSaldo(m); e.className = `saldo ${saldoKlasse(m)}`;
  return true;
}
// Stand des Freizeitkontos (#fz-konto mit data-min, Kachel und Seite Sondertage) mit der laufenden Uhr; geschrieben wird nur bei neuem Stand
// (höchstens einmal je Minute, saldoLaufend), kein aria-live.
function freizeitLaufend() {
  const e = $("#fz-konto");
  if (e) saldoLaufend(e, +e.dataset.min + laufendeFreizeit());
}
// Stil des gefüllten Teils eines Fortschrittsbalkens (start.js fortschritt): min von soll, 0 bis voll, auf ganze Pixel abgerundet.
const fortschrittBreite = (min, soll) => `width:round(down,${Math.min(100, Math.max(0, min / soll * 100)).toFixed(2)}%,1px)`;
// Zählt die Balken des Live-Stands, die mit der Uhr gehen (data-live), mit; geschrieben wird nur bei neuer Breite.
function fortschrittLaufend() {
  document.querySelectorAll(".k-balken[data-live]>i").forEach(i => {
    const stil = fortschrittBreite(+i.parentElement.dataset.min + laufendeMinuten(), +i.parentElement.dataset.soll);
    if (i.zuletzt !== stil) { i.style.cssText = stil; i.zuletzt = stil; }
  });
}
// Dauer der laufenden Uhr als hh:mm (ohne Pause abgezogen: wie lange sie schon läuft).
const laufText = () => hhmm(stempelMinuten());
// ---- Feierabend: ab wann Tagessoll und Tagesgrenze erreicht sind (Rechnung im Server: soll_erreicht_um, grenze_10h_um von GET /api/stempel)
const FEIERABEND_SOLL = "Soll erreicht";
// Name der Tagesgrenze des Tages datum nach den Regeln (freigabeGrenze; vor KAPPZEIT_AB 10 Stunden): ganze Stunden „9-Stunden-Grenze“,
// sonst „Tagesgrenze 9:30 h“; abgeschaltet "" (keine Zeile). Normaler Bindestrich; zusammen hält am-stueck (white-space: nowrap).
function grenzeName(datum) {
  const g = freigabeGrenze(datum), h = Math.floor(g / 60), m = g % 60;
  if (!g) return "";
  return m ? `Tagesgrenze ${h}:${String(m).padStart(2, "0")} h` : `${h}-Stunden-Grenze`;
}
// Name der Grenze für den Tag, an dem die laufende Uhr begann.
const feierabendGrenze = () => grenzeName(stempelDaten?.start_datum || "");
// „Soll erreicht um 16:30“ bzw. „… seit 16:30“, sobald die Uhr so lange läuft; leer ohne Zeitpunkt oder Namen (Tagesgrenze aus). Verglichen wird mit der Dauer seit dem Beginn, nicht mit
// der Uhr des Geräts, damit eine abweichende Geräte-Uhr nicht stört.
function feierabendTeil(name, zeitpunkt) {
  if (!name || !zeitpunkt || !stempelDaten?.laeuft) return "";
  const erreicht = (Date.parse(zeitpunkt) - Date.parse(stempelDaten.start)) / 1000 <= stempelSekunden();
  return `${name} ${erreicht ? "seit" : "um"} ${zeitpunkt.slice(11, 16)}`;
}
// Teile der Zeile im Band der laufenden Uhr: „Soll erreicht um 16:30“, „10-Stunden-Grenze um 18:30“ (leere fallen weg).
const feierabendTeile = () => [feierabendTeil(FEIERABEND_SOLL, stempelDaten?.soll_erreicht_um), feierabendTeil(feierabendGrenze(), stempelDaten?.grenze_10h_um)].filter(Boolean);
// Zeile im Band als Text: „Soll erreicht um 16:30 · 10-Stunden-Grenze um 18:30“.
const feierabendText = () => feierabendTeile().join(" · ");
// Dieselbe Zeile als HTML (festText: das Band liegt außerhalb der Seitenbehandlung): jeder Teil am Stück, umgebrochen wird nur am „·“ (sonst „10-Stunden- | Grenze“ bei großer Schrift, Gate 26.11.2026).
const feierabendHtml = () => feierabendTeile().map(t => `<span class="am-stueck">${esc(festText(t))}</span>`).join(" · ");
// Text der Grenze als HTML für die schmale Kachel: das Wort und „um 18:30“ je am Stück, umgebrochen wird davor (Sichtung 26.11.2026: ganz am Stück lief
// die Zeile bei 375 px über den Kachelrand).
const grenzeKachelHtml = (text, name = feierabendGrenze()) => `<span class="am-stueck">${esc(festText(name))}</span> <span class="am-stueck">${esc(festText(text.slice(name.length + 1)))}</span>`;
// Zeile der Kachel Heute (das Soll nennt dort schon der Satz des Kerns): Tagesgrenze (grenzeName), nur wenn die Uhr für den Tag datum läuft; sonst leer.
function feierabendKachel(datum) {
  const text = stempelDaten?.start_datum === datum ? feierabendTeil(feierabendGrenze(), stempelDaten.grenze_10h_um) : "";
  return text ? `<span id="hk-grenze">${grenzeKachelHtml(text)}</span>` : "";
}
// Schaltet „um“ auf „seit“, sobald ein Zeitpunkt erreicht ist; geschrieben wird nur bei geändertem Text (kein aria-live, Fokus bleibt).
function feierabendLaufend() {
  const ziel = $("#b-ziel"), text = feierabendText(), grenze = $("#hk-grenze"), grenzeText = feierabendTeil(feierabendGrenze(), stempelDaten?.grenze_10h_um);
  if (ziel && text && ziel.textContent !== festText(text)) ziel.innerHTML = feierabendHtml();
  if (grenze && grenzeText && grenze.textContent !== festText(grenzeText)) grenze.innerHTML = grenzeKachelHtml(grenzeText);
}
const FAB_PLUS = `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg>`;     // ohne Stempeluhr-Modul: „Heute eintragen“
// Kommen: Play-Dreieck, Gehen: Stopp-Quadrat, beide als Fläche in der Schriftfarbe (Entscheidung vom 19.11.2026)
const FAB_KOMMEN = `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M8.5 5.2v13.6L19.5 12z" fill="currentColor" stroke="none"/></svg>`;
const FAB_GEHEN = `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><rect x="6.2" y="6.2" width="11.6" height="11.6" rx="2.2" fill="currentColor" stroke="none"/></svg>`;
// Mittlere Taste der Handy-Leiste: läuft die Stempeluhr, sofort ausbuchen (Wunsch vom 18.11.2026); in einer Pause von heute „Weiter“ wie die Karte Heute
// (Debugging 29.11.2026: die Taste liegt im Daumenbereich, die Karte darüber nicht); sonst Stempeluhr bzw. „Heute eintragen“.
function plusTaste() {
  if (vorschauMeldet()) return;
  if (!modulAn("stempel")) return heuteEintragen();
  if (stempelDaten && stempelDaten.laeuft) return schnellGehen();
  return pauseHeute() ? weiterMachen() : schnellKommen();
}
// Kommen ohne Eingabe: nur den Ort wählen (zwei große Knöpfe), Beginn ist jetzt. Gibt es nur einen Ort, startet die Uhr sofort.
// „Beginn ändern oder nachtragen“ öffnet das ausführliche Blatt der Stempeluhr.
function schnellKommen() {
  if (einOrt()) return kommenMit(einOrt());
  blatt(`<h3>Kommen</h3><p class="hinweis mitte">Beginn jetzt (${jetztZeit()} Uhr). Wo arbeitest du?</p>
    <div class="knoepfe gross"><button class="prim" id="k-ho">Homeoffice</button><button class="prim" id="k-dst">Büro</button></div>
    <div id="s-fehler"></div>
    <div class="knoepfe"><button id="k-mehr">Beginn ändern oder nachtragen</button></div>`);
  $("#k-ho").onclick = gesperrt(() => kommenMit("ho"));
  $("#k-dst").onclick = gesperrt(() => kommenMit("dst"));
  $("#k-mehr").onclick = () => stempelBlatt();
}
// Startet die Stempeluhr am Ort „art“ mit Beginn zur Zeit des Tipps (tipp; ist er nicht mehr von heute: jetzt); danach die Rückgängig-Leiste (oder die Meldung
// oben, wenn der Dienst keine anbietet). Ein Fehler steht im Blatt, ohne Verbindung dazu „Mit hh:mm erneut versuchen“ (erneutAnbieten).
async function kommenMit(art, tipp = wanduhr()) {
  if (vorschauMeldet()) return;
  try {
    const r = await api("POST", "/stempel", {aktion: "start", art, beginn: erneutZeit(tipp) || jetztZeit()});
    stempelUebernehmen(r, false);
    const text = `Kommen um ${r.start_text} Uhr gebucht · ${art === "ho" ? "Homeoffice" : "Büro"}.`;
    rueckgaengigZeigen(r, text) || meldungOben(text);
  } catch (e) {
    if (!blattOffen()) await stempelBlatt();                          // ein offenes Blatt bleibt samt Eingaben; #s-fehler eines geschlossenen steht noch im Dokument
    formFehler($("#s-fehler"), e.message, {zeitfelder: STEMPEL_ZEITFELDER});
    if (e.ohneNetz) erneutAnbieten(art, tipp);
  }
}
// Uhrzeit hh:mm des Tipps tipp für einen neuen Versuch, nur solange er von heute ist und nicht nach jetzt liegt (Grenzen wie „Beginn korrigieren“); sonst "".
function erneutZeit(tipp, jetzt = wanduhr()) {
  return tipp.toDateString() === jetzt.toDateString() && tipp <= jetzt ? uhrzeitVon(tipp) : "";
}
// Kommen ohne Verbindung (Bedienung 16.12.2026): Knopf unter der Meldung, der mit der Zeit des ersten Tipps neu bucht statt mit der neuen Uhrzeit.
function erneutAnbieten(art, tipp) {
  const zeit = erneutZeit(tipp), box = $("#s-fehler");
  if (!zeit || !box) return;
  box.insertAdjacentHTML("beforeend", `<div class="knoepfe"><button type="button" class="prim" id="k-erneut">Mit ${zeit} erneut versuchen</button></div>`);
  $("#k-erneut").onclick = gesperrt(() => kommenMit(art, tipp));
}
// Bucht mit einem Tipp aus: Ende jetzt, Pause nach Regel, Ort wie beim Kommen; danach die Rückgängig-Leiste (oder die Meldung oben, wenn der Dienst keine anbietet). Seit einem früheren Tag (Gehen vergessen) oder bei einem Fehler
// (z. B. über 10 Stunden) öffnet sich das Blatt, damit nichts Falsches gebucht wird; dort steht der Grund.
async function schnellGehen() {
  if (vorschauMeldet()) return;
  if (stempelFrueher()) return stempelBlatt();
  try {
    const r = await api("POST", "/stempel", {aktion: "stop", art: stempelDaten.art, ende: jetztZeit(), pause: null, freigabe: false});
    stempelUebernehmen(r, true);
    const text = gehenText(r);
    rueckgaengigZeigen(r, text) || meldungOben(`${text} Ändern: oben auf „Heute“ tippen und den Tag öffnen.`);   // ohne Rückgängig: Hinweis, wie man es ändert
  } catch (e) { await stempelBlatt(); formFehler($("#s-fehler"), e.message, {zeitfelder: STEMPEL_ZEITFELDER}); }
}
// Kurzbefehle am App-Symbol und Knöpfe von Widget und Benachrichtigung der Android-Fassung: Kennung je Ort fürs Kommen; dazu „gehen“, „pause“ und „weiter“
// (Liste der Hülle: KURZBEFEHLE in MainActivity.java).
const KURZBEFEHL_ORT = new Map([["kommen_ho", "ho"], ["kommen_dst", "dst"]]);
const KURZBEFEHL_AKTIONEN = ["gehen", "pause", "weiter"];
const STEMPEL_AUS = "Die Stempeluhr ist ausgeschaltet. Einschalten: ";
// Die Android-Hülle ruft kurzbefehl("<Kennung>") gleich nach dem Laden der Seite auf, mit einer der festen Kennungen; jede andere bleibt ohne Wirkung.
// Gebucht wird auf denselben Wegen wie mit der mittleren Taste und der Karte Heute. Regeln und Stand der Uhr erst holen: Der Aufruf kann vor dem ersten Laden kommen.
// Passt die Lage nicht (Gehen oder Pause ohne laufende Uhr, Weiter ohne Pause von heute, Kommen bei laufender Uhr, Ort, den das Profil nicht kennt), bucht er
// nichts und öffnet das Blatt der Stempeluhr.
// Steht ein Blatt mit ungespeicherten Eingaben offen, fragt er vorher (nein: nichts geschieht). Das Widget zeigt einen alten Stand, wenn auf einem anderen Gerät gebucht wurde; darum entscheidet erst dieser Stand.
async function kurzbefehl(kennung) {
  if (!KURZBEFEHL_AKTIONEN.includes(kennung) && !KURZBEFEHL_ORT.has(kennung)) return;
  try { KONFIG = (await api("GET", "/konfig")).werte; } catch (e) { /* ohne Verbindung gelten die zuletzt geladenen Regeln */ }
  if (!modulAn("stempel")) return meldungOben(STEMPEL_AUS + weg("einstellungen", "module") + ".");
  if (blattWache && !(await eingabenVerwerfenFrage())) return;   // Buchen und Blatt der Stempeluhr ersetzen das offene Blatt: ungespeicherte Eingaben darin nie ungefragt verwerfen
  await stempelLaden();
  const laeuft = !!(stempelDaten && stempelDaten.laeuft), ort = KURZBEFEHL_ORT.get(kennung);
  if (kennung === "gehen") return laeuft ? schnellGehen() : stempelBlatt();
  if (kennung === "pause") return laeuft && !gehenNachtragen() ? pauseMachen() : stempelBlatt();
  if (kennung === "weiter") return pauseHeute() ? weiterMachen() : stempelBlatt();
  if (laeuft || (einOrt() && einOrt() !== ort)) return stempelBlatt();
  return kommenMit(ort);
}
// Schalter „Benachrichtigung, solange die Uhr läuft“ der Android-Fassung, nur auf diesem Gerät (Einstellungen › Aussehen); ab Werk an.
const UHR_MELDUNG = "ho_uhr_meldung", UHR_MELDUNG_AN = "an", UHR_MELDUNG_AUS = "aus";
const uhrMeldungAn = () => speicher.l(UHR_MELDUNG, UHR_MELDUNG_AN) !== UHR_MELDUNG_AUS;
// Meldet der Android-Hülle den Stand der Uhr für Widget und Benachrichtigung, nur als Zahlen (ms seit 1970, 0 = keiner): Beginn und Ort („ho“, „dst“) der laufenden
// Uhr, Beginn der Pause von heute (ohne laufende Uhr), Zeitpunkt „Soll erreicht“ (soll_erreicht_um von GET /api/stempel, Ortszeit) und den Schalter.
// Gerechnet wird nur hier und im Dienst; die Hülle prüft die Grenzen und schreibt nur bei Änderung. Ohne Hülle (alle anderen Fassungen) passiert nichts.
function widgetMelden(l) {
  const p = !l && pauseHeute() ? pauseGemerkt() : null, soll = l ? wandZeitpunkt(stempelDaten.soll_erreicht_um || "") : 0, zone = wanduhrAbweichung();
  try {
    window.ZeiterfassungHuelle?.uhrZone?.(zone !== null, zone ?? 0);   // vor uhrMelden: Meldung und Widget zeigen die Uhrzeit der Buchung wie die App (Reise)
    window.ZeiterfassungHuelle?.uhrMelden?.(l ? Math.round(Date.now() - stempelSekunden() * 1000) : 0, l ? stempelDaten.art : "",
      p ? wandZeitpunkt(p.datum + "T" + p.seit) || 0 : 0, soll || 0, uhrMeldungAn());
  } catch (e) { /* Hülle ohne Widget */ }
}
// Meldet der Android-Hülle für die Fußzeile des Widgets das Tagessoll (0 freier Tag, -1 Abwesenheit) und das Ist von heute ohne laufende Uhr (-1 mit Uhr); t: Tag von heute (Kachel Heute).
function widgetTagMelden(t) {
  const soll = tagAbwesend(t) ? -1 : t.soll_min ? t.arbeit_min : 0, ist = stempelDaten?.laeuft ? -1 : t.ist_min || 0;
  try { window.ZeiterfassungHuelle?.tagMelden?.(soll, ist); } catch (e) { /* Hülle ohne Widget */ }
}
// Uhr von einem anderen Gerät (Entscheidung des Entwicklers 16.12.2026): GET /api/stempel nennt sie als fremd {kennung, name}, solange sie läuft.
// Gemeldet wird einmal je Uhr-Kennung (gemerkt auf diesem Gerät): Toast, in der Android-Hülle dazu eine Benachrichtigung (uhrFremdMelden).
const FREMDE_UHR_MERKER = "ho_fremde_uhr", FREMDES_GERAET = "einem anderen Gerät";
const fremdeUhrText = (seit, name) => "Uhr läuft seit " + seit + " (von " + (name || FREMDES_GERAET) + ")";   // Text für toast (textContent), kein HTML
// Meldet die fremde Uhr der Antwort d von GET /api/stempel, wenn ihre Kennung noch nicht gemeldet ist.
function fremdeUhrMelden(d) { const f = d?.laeuft && d.fremd; if (!f || speicher.l(FREMDE_UHR_MERKER, "") === f.kennung) return; speicher.s(FREMDE_UHR_MERKER, f.kennung); toast(fremdeUhrText(d.start_text, f.name)); try { window.ZeiterfassungHuelle?.uhrFremdMelden?.(d.start_text, f.name || ""); } catch (e) { /* Hülle ohne Meldung */ } }
// Zeichnet das Banner der laufenden Stempeluhr und stellt die mittlere Taste um (Symbol und Beschriftung: Kommen oder Gehen).
function stempelAnzeige() {
  const l = !!(stempelDaten && stempelDaten.laeuft), fab = $("#fab");
  widgetMelden(l);
  fremdeUhrMelden(stempelDaten);
  erinnerungMelden();
  if (fab) {
    fab.classList.toggle("laeuft", l); fab.innerHTML = !modulAn("stempel") ? FAB_PLUS : l ? FAB_GEHEN : FAB_KOMMEN;
    fab.setAttribute("aria-label", stempelTasteName());
  }
  gleitzeitLaufend();                                              // Kacheln des Live-Stands gleich mit der Uhr, nicht erst im nächsten Sekundentakt
  let b = $("#stempel-banner");
  if (!l && !pauseHeute()) { if (b) b.remove(); return; }
  if (!b) {
    b = document.createElement("div"); b.id = "stempel-banner";
    $("#huelle").insertBefore(b, $("#inhalt"));
  }
  if (!l) return pauseBand(b);
  delete b.dataset.pause;
  // Zwei echte Knöpfe: Ort und Zeit korrigieren den Beginn (seit einem früheren Tag ohne Regel „über Mitternacht“: Blatt der Uhr), „Gehen ›“ öffnet das Blatt.
  // Feste Namen: die Uhr im Band tickt jede Sekunde. Sichtbar kurz „HO seit 07:30“ (passt bei 375 px und großer Schrift), der Name nennt „Homeoffice“.
  const ort = stempelDaten.art === "ho" ? "Homeoffice" : "Büro", korrektur = beginnKorrigierbar();
  b.innerHTML = `<button type="button" id="b-korrektur" aria-label="${esc(`Stempeluhr läuft: ${ort} seit ${stempelSeit()}. ${korrektur ? "Beginn korrigieren" : "Öffnen"}`)}"><i></i><span>${stempelOrt()} seit\u00a0${esc(stempelSeit())}</span><b id="b-uhr">${uhr(stempelSekunden())}</b></button>`
    + `<button type="button" id="b-gehen" aria-label="${esc(stempelKnopfName(stempelDaten))}"><u>${STEMPEL_GEHEN} ›</u></button>`
    + (feierabendText() ? `<small id="b-ziel">${feierabendHtml()}</small>` : "");
  $("#b-korrektur").onclick = korrektur ? beginnKorrigieren : stempelBlatt;
  $("#b-gehen").onclick = stempelBlatt;
}
// Ort, der beim Kommen vorbelegt ist: der zuletzt gebuchte (letzter_ort von GET /api/stempel, Bedienung 16.12.2026), sonst Homeoffice.
const kommenOrt = d => ["ho", "dst"].includes(d?.letzter_ort) ? d.letzter_ort : "ho";
// Blatt der Stempeluhr: „Kommen“ mit Beginn und Ort, bei laufender Uhr „Gehen“ mit Ende, Pause und Freigabe oder „Verwerfen“.
async function stempelBlatt() {
  if (vorschauMeldet()) return;
  const d = stempelDaten || {laeuft: false, heute: {}};
  const heuteText = `Heute schon: ${orteText(d.heute.ho, d.heute.dst)}`;
  const jetzt = jetztZeit();                                  // ein Wert für value und data-jetzt, sonst fallen sie über eine Minutengrenze auseinander
  if (!d.laeuft && pauseHeute()) return weiterBlatt();
  if (!d.laeuft) {
    blatt(`<h3>Stempeluhr</h3><p class="hinweis mitte">${heuteText}</p>
      ${artWahl("s-art", kommenOrt(d), "Wo arbeitest du?")}
      <label for="s-beginn">Beginn <small>(jetzt vorbelegt, lässt sich ändern)</small></label><input id="s-beginn" data-zeit="uhr" inputmode="numeric" placeholder="hh:mm, zum Beispiel 07:45" value="${esc(jetzt)}" data-jetzt="${esc(jetzt)}">
      <div id="s-fehler"></div>
      <div class="knoepfe"><button class="prim" id="s-start">${STEMPEL_KOMMEN}</button><button id="s-hand">Heute von Hand eintragen</button></div>
      <p class="hinweis">Ganzen Tag oder einen früheren Tag nachtragen: im Monat den Tag öffnen und „Kommen – Gehen – Pause“ nutzen. Dort kannst du Zeiten auch direkt eintippen.</p>`);
    artBinden("s-art"); blattWachen(eingabenVerwerfenFrage);   // Schließen, Esc, Tipp daneben und Zurück fragen nach der ersten Eingabe erst
    $("#s-hand").onclick = () => { blattZuOhneFrage(); heuteEintragen(); };
    $("#s-start").onclick = gesperrt(async () => {
      try {
        const r = await api("POST", "/stempel", {aktion: "start", art: artWert("s-art"), beginn: jetztOderFeld($("#s-beginn"))});
        stempelUebernehmen(r, false);
        rueckgaengigZeigen(r) || toast("Gestartet. Gute Arbeit!");
      } catch (e) { formFehler($("#s-fehler"), e.message, {zeitfelder: STEMPEL_ZEITFELDER}); }
    });
  } else {
    const vergessen = gehenNachtragen();
    blatt(`<h3>Stempeluhr läuft</h3><div class="uhr" id="s-uhr">${uhr(stempelSekunden())}</div>
      <p class="hinweis mitte">Kommen ${esc(stempelSeit())}\u00a0Uhr · ${d.art === "ho" ? "Homeoffice" : "Büro"}<br>${heuteText}${pflichtHinweisHtml("<br>")}</p>
      ${nachtragenHinweisHtml()}
      ${artWahl("s-art", d.art, "Wo hast du gearbeitet?")}
      <div class="reihe"><div><label for="s-ende">${vergessen ? "Ende <small>(Uhrzeit)</small>" : "Ende <small>(jetzt vorbelegt)</small>"}</label><input id="s-ende" data-zeit="uhr" inputmode="numeric" placeholder="hh:mm" value="${esc(vergessen ? "" : jetzt)}" data-jetzt="${esc(vergessen ? "" : jetzt)}"></div>
      <div><label for="s-pause">Pause von Hand <small>(leer: nur Pflichtpause)</small></label><input id="s-pause" data-zeit="dauer" inputmode="numeric" placeholder="hh:mm"></div></div>
      <div class="zeile"><span>${esc(freigabeText(d.start_datum))}</span><input type="checkbox" id="s-frei" aria-label="${esc(freigabeText(d.start_datum))}"></div>
      <div id="s-fehler"></div>
      <div class="knoepfe"><button class="prim" id="s-stop">${STEMPEL_GEHEN}</button>${vergessen ? "" : `<button id="s-pausieren">${STEMPEL_PAUSE}</button>`}${beginnKorrigierbar() ? `<button ${kl("beginnKorrigieren")}>Beginn korrigieren</button>` : ""}</div>
      <p class="hinweis">„Gehen“ zählt die Zeit zum Tag des Beginns dazu, „Pause“ ebenso; danach geht es mit „Weiter“ weiter. Die Pflichtpause (${pausenText()}, anteilig, unter ${esc(weg("einstellungen", "arbeitszeit"))} einstellbar) rechnet die App über den ganzen Tag, Lücken und Pausen von Hand zählen an. Zeit außerhalb der Regelarbeitszeit und über der Tagesgrenze ohne Freigabe verfällt als Kappzeit.</p>
      <button type="button" class="leise gef knopf-weg" id="s-weg">${STEMPEL_VERWERFEN}</button>`);
    artBinden("s-art"); blattWachen(eingabenVerwerfenFrage);   // Schließen, Esc, Tipp daneben und Zurück fragen nach der ersten Eingabe erst
    if ($("#s-pausieren")) $("#s-pausieren").onclick = gesperrt(() => pauseMachen({art: artWert("s-art"), ende: jetztOderFeld($("#s-ende")), freigabe: $("#s-frei").checked}));
    $("#s-stop").onclick = gesperrt(() => {
      const pause = pauseMinuten($("#s-pause").value);
      if (Number.isNaN(pause)) { formFehler($("#s-fehler"), PAUSE_UNLESBAR, {feld: $("#s-pause")}); return; }   // nie als 0 senden: das hieße „keine Pflichtpause“
      return gehenSenden({art: artWert("s-art"), ende: jetztOderFeld($("#s-ende")), pause, freigabe: $("#s-frei").checked});
    });
    $("#s-weg").onclick = gesperrt(async () => {
      if (!(await frage(STEMPEL_VERWERFEN_FRAGE, STEMPEL_VERWERFEN, true, null, FRAGE_ZURUECK))) return;
      // Das Rückgängig des Einbuchens ist danach überholt: Die Leiste verschwindet sofort (blattZu() zeigte sie sonst, solange die Anfrage läuft);
      // nach Erfolg ersetzt sie das Rückgängig des Verwerfens (der Dienst merkt die alte Uhr). Bei einem Fehler gilt das alte weiter; das Blatt ist schon zu, darum als Meldung.
      $("#rueck").hidden = true;
      try { const r = await api("POST", "/stempel", {aktion: "verwerfen"}); stempelUebernehmen(r, false); if (!rueckgaengigZeigen(r)) { rueckSchliessen(true); toast(STEMPEL_VERWORFEN); } }
      catch (e) { $("#rueck").hidden = !rueckId; toastFehler(e.message); }
    });
  }
}
// Muss das Ende im Blatt von Hand nachgetragen werden? Die Uhr läuft seit einem früheren Tag und ohne Regel „über Mitternacht“ (Ende nur am Starttag,
// stempel.stop) oder mit ihr seit über 10 Stunden. Dann steht „Gehen vergessen?“ im Blatt und das Ende bleibt leer statt „jetzt“; ebenso bei einem Beginn
// an einem künftigen Tag (jetzt läge davor), dort mit dem Hinweis auf den Beginn (nachtragenHinweisHtml).
const gehenNachtragen = () => stempelFrueher() && (beginnKuenftig() || !KONFIG.stempel_mitternacht || stempelSekunden() > STEMPEL_VERGESSEN_S);
// Hinweis im Blatt der laufenden Uhr, warum das Ende leer ist (gehenNachtragen); sonst leer.
function nachtragenHinweisHtml() {
  if (!gehenNachtragen()) return "";
  const tag = esc(stempelTag());
  return `<p class="hinweis" role="status">${beginnKuenftig() ? `Der Beginn liegt am ${tag}, also in der Zukunft. Bitte den Beginn korrigieren.`
    : `<b>„Gehen“ vergessen?</b> Die Zeit läuft seit dem ${tag}. Trage ein, wann du aufgehört hast. Gebucht wird auf den ${tag}.`}</p>`;
}
// Bucht die laufende Zeit aus („Gehen“ im Blatt der Stempeluhr und in der Rückfrage „Gehen vergessen?“): angaben = {art, ende, pause, freigabe} wie POST /api/stempel
// mit „stop“ (pause null heißt nach Regel). Danach die Rückgängig-Leiste (oder eine Meldung); ein Fehler steht im offenen Blatt, die Eingaben bleiben.
async function gehenSenden(angaben) {
  try {
    const r = await api("POST", "/stempel", {aktion: "stop", ...angaben});
    stempelUebernehmen(r, true);
    const text = gehenText(r);
    rueckgaengigZeigen(r, text) || toast(text);
  } catch (e) { formFehler($("#s-fehler"), e.message, {zeitfelder: STEMPEL_ZEITFELDER}); }
}
// Meldung nach „Gehen“ (oder „Pause“, wort) wie nach „Kommen“ und wie der Dienst (routen_zeiten.gehen_text), z. B. „Gehen um 16:05 Uhr gebucht · 08:05 Std. (Pause 00:30).“:
// r die Antwort von POST /stempel (ende ISO, gebucht, pause_min). Die Zeit kommt aus dem gebuchten Ende, nicht aus der Uhr des Geräts (Ende von Hand, nach Mitternacht).
// Nach „Pause“ ohne „(Pause …)“: zweimal „Pause“ in einem Satz verwirrt. Kommen und Gehen in derselben Minute (r.leer) buchen nichts: STEMPEL_NICHTS.
const STEMPEL_NICHTS = "Nichts gebucht: Kommen und Gehen in derselben Minute.";   // wie routen_zeiten.NICHTS_GEBUCHT
const gehenText = (r, wort = STEMPEL_GEHEN) => r.leer ? STEMPEL_NICHTS : `${wort} um ${r.ende.slice(11, 16)} Uhr gebucht · ${zeitText(minuten(r.gebucht))} Std.${r.pause_min && wort === STEMPEL_GEHEN ? ` (Pause ${zeitText(r.pause_min)}).` : ""}`;

// ---- Beginn korrigieren (Entscheidung des Entwicklers 24.11.2026): nur der Beginn der laufenden Uhr, früher oder später; prüfen tut der Dienst
// (nie Zukunft, keine Überschneidung mit gebuchten Zeiten des Starttags).
// Darf der Beginn korrigiert werden? Die Uhr läuft seit heute oder, mit der Regel „Stempeluhr über Mitternacht erlauben“, seit einem früheren Tag.
// Ein Beginn an einem künftigen Tag (Uhr von einem Gerät mit falschem Datum) geht immer: Der Dienst legt ihn auf heute.
const beginnKorrigierbar = () => !!(stempelDaten && stempelDaten.laeuft) && (!stempelFrueher() || beginnKuenftig() || !!KONFIG.stempel_mitternacht);
// Blatt „Beginn korrigieren“: nur die Uhrzeit, vorbelegt mit dem Beginn; Fehler stehen im Blatt, die Eingabe bleibt.
function beginnKorrigieren() {
  if (!beginnKorrigierbar()) return stempelBlatt();
  blatt(`<h3>Beginn korrigieren</h3><p class="hinweis">Die Stempeluhr läuft seit ${esc(stempelSeit())} Uhr (${stempelDaten.art === "ho" ? "Homeoffice" : "Büro"}).</p>
    <label for="bk-beginn">Beginn <small>(Uhrzeit)</small></label><input id="bk-beginn" data-zeit="uhr" inputmode="numeric" placeholder="hh:mm" value="${esc(stempelDaten.start_text)}">
    <div id="s-fehler"></div>
    <div class="knoepfe"><button class="prim" id="bk-ok">Beginn speichern</button><button ${kl("blattZu")}>Abbrechen</button></div>`);
  blattWachen(eingabenVerwerfenFrage);
  $("#bk-ok").onclick = gesperrt(() => beginnSenden(zeitNorm($("#bk-beginn").value)));
}
// Schickt den neuen Beginn (hh:mm) an den Dienst; danach die Rückgängig-Leiste (oder eine Meldung). Ein Fehler steht im offenen Blatt.
async function beginnSenden(beginn) {
  try {
    const r = await api("POST", "/stempel", {aktion: "beginn", beginn});
    stempelUebernehmen(r, false);
    const text = `Beginn auf ${r.start_text} Uhr geändert.`;
    rueckgaengigZeigen(r, text) || toast(text);
  } catch (e) { formFehler($("#s-fehler"), e.message, {feld: $("#bk-beginn"), zeitfelder: STEMPEL_ZEITFELDER}); }
}

// ---- Gehen vergessen (Wunsch vom 22.11.2026): beim Öffnen und beim Zurückkehren in die App einmal nach der echten Gehen-Zeit fragen
const GEHEN_SPAETER = "ho_gehen_spaeter";                          // Beginn der Uhr, zu der „Später“ gewählt wurde
const MODUL_GEHEN = "gehen_vergessen";                              // eigenes Modul seit 24.12.2026: aus heißt keine Frage, keine Erinnerung der Android-Hülle
const LETZTE_MINUTE = 23 * 60 + 59;
const GEHEN_UM = "Gehen um", GEHEN_FEHLT = "Bitte eintragen, wann du gegangen bist.";
let gehenGefragt = "";                                             // Beginn der Uhr, zu der seit dem Öffnen oder Zurückkehren schon gefragt wurde
// „Später“ gilt nur bis zum Schließen der App und nur auf diesem Gerät: Sitzungsspeicher statt localStorage, wird nicht synchronisiert.
const sitzung = {l(k) { try { return sessionStorage.getItem(EIGEN + k) || ""; } catch (e) { return ""; } }, s(k, v) { try { sessionStorage.setItem(EIGEN + k, v); } catch (e) {} }};
// Stufe der Rückfrage: 2, wenn die Dauer unter 10 Stunden eingestellt ist (ab Werk 09:55) und die Uhr nun darüber läuft (die letzte Frage, gleich nach
// 10:00), sonst 1. Schließen ohne Antwort gilt je Stufe (um 10:00 fragt sie noch einmal); „Später“ gilt für die ganze Uhr (gehenSpaeter).
const gehenStufe = () => gehenGrenzeS() < STEMPEL_VERGESSEN_S && stempelSekunden() > STEMPEL_VERGESSEN_S ? 2 : 1;
// Schlüssel für gehenGefragt und „Später“: Beginn der Uhr und Stufe.
const gehenSchluessel = () => stempelDaten.start + "#" + gehenStufe();
// „Später“ im Blatt „Gehen vergessen?“: Für diese Uhr fragt die App bis zum Schließen nicht mehr, auch nicht um 10:00 oder nach der Regelarbeitszeit.
// „Zu tun“ meldet die Uhr ab derselben Dauer oder ab Mitternacht (nicht schon nach der Regelarbeitszeit); neu zeichnen, damit er sofort zu sehen ist.
function gehenSpaeter() {
  sitzung.s(GEHEN_SPAETER, stempelDaten.start);
  blattZu();
  if (seitenName() === "start") zeigen(); else zutunZahlLaden();
}
// Wurde „Gehen“ vergessen? Die Uhr läuft seit einem früheren Tag oder seit länger als die eingestellte Dauer (ab Werk 09:55, genau die Dauer noch nicht).
// Nicht bei einem Beginn an einem künftigen Tag: Dort ist der Beginn falsch, nicht das Ende.
function gehenVergessen() { return !!(stempelDaten && stempelDaten.laeuft) && !beginnKuenftig() && (stempelFrueher() || stempelSekunden() > gehenGrenzeS() || nachRegelzeit()); }
// Ende der Regelarbeitszeit (Minute des Tages, ab Werk 20:00) für die heute gestartete Uhr, an das die App erinnert; null ohne laufende Uhr, bei einem
// früheren Tag, mit abgeschalteter Regelarbeitszeit, vor KAPPZEIT_AB, ohne Haken „Nach der Regelarbeitszeit an Gehen erinnern“ oder wenn die Uhr erst
// am Ende oder danach begann (dann fragte die App sonst gleich nach dem Kommen, ob Gehen vergessen wurde).
function regelzeitEnde() {
  const d = stempelDaten;
  if (!(d && d.laeuft) || stempelFrueher() || KONFIG.gehen_hinweis_regelzeit === false) return null;
  const regelzeit = kappRegeln(d.start_datum)[0];
  return regelzeit && minuten(d.start_text) < regelzeit[1] ? regelzeit[1] : null;
}
// Läuft die heute gestartete Uhr nach dem Ende der Regelarbeitszeit (Ende einschließlich wie regeln.tag_rechnen)? Dann verfällt jede weitere Minute als Kappzeit.
// Die Sekunden sind echt, das Ende ist Wanduhr: den Sprung der Zeitumstellung (sprung aus status) rechnet sie ein wie gehenVorschlag.
function nachRegelzeit() {
  const ende = regelzeitEnde();
  if (ende === null) return false;
  const i = stempelMinuten(), sprung = stempelDaten.sprung || [];
  return minuten(stempelDaten.start_text) + i + (sprung.length && i >= sprung[0] ? sprung[1] : 0) > ende;
}
// Meldet der Android-Hülle, wann sie „Gehen vergessen?“ als Benachrichtigung zeigt (auch bei geschlossener App): die erste Minute, in der nachRegelzeit
// gilt, in ms seit 1970 (Wanduhr des Rechenkerns, so stimmt es auch am Tag der Zeitumstellung und auf Reisen); 0 löscht Alarm und Benachrichtigung. Nicht mit abgeschalteter
// Stempeluhr oder abgeschaltetem Modul „Gehen vergessen?“ und nicht in der Demo (wie gehenVergessenPruefen). Ohne Hülle (alle anderen Fassungen) passiert nichts. Vor GET /konfig (liefert den
// Schalter immer) und GET /demo meldet sie gar nichts: Die Vorgabe der Seite kennt Schalter und eigene Regelzeit nicht.
function erinnerungMelden() {
  if (KONFIG.gehen_hinweis_regelzeit === undefined || !DEMO) return;
  const ende = modulAn("stempel") && modulAn(MODUL_GEHEN) && !DEMO?.aktiv ? regelzeitEnde() : null, [j, m, t] = ende === null ? [] : stempelDaten.start_datum.split("-");
  try { window.ZeiterfassungHuelle?.erinnerungMelden?.(ende === null ? 0 : wandZeitpunkt(new Date(Date.UTC(+j, m - 1, +t, 0, ende + 1)).toISOString().slice(0, 19))); } catch (e) { /* Hülle ohne Erinnerung */ }
}
// Erste Minute ab Beginn, in der „Gehen“ das Ist des Tages um ziel erhöht, aus den Stücken live [Minute, Zuwachs, Steigung] (wie laufendeMinuten);
// nie erreicht (Kappzeit, Ende des Tages): die Minute, ab der der Zuwachs stehen bleibt.
function liveErreicht(live, ziel) {
  for (let j = 0; j < live.length; j++) {
    const [von, wert, steigung] = live[j], bis = j + 1 < live.length ? live[j + 1][0] : Infinity, i = von + Math.ceil((ziel - wert) / (steigung || 1));
    if (wert >= ziel) return von;
    if (steigung > 0 && i < bis) return i;
  }
  return live.length ? live[live.length - 1][0] : 0;
}
// Vorbelegung „Gehen um“ (hh:mm): erste Minute, ab der „Gehen“ das restliche Soll bucht, nach der Tagesrechnung des Dienstes (Stücke live von
// GET /api/stempel: Pflichtpause mit Lücken und Pausen von Hand, Kappzeit); höchstens bisMin (23:59 am Tag des Beginns, am selben Tag „jetzt“).
// Ohne Soll (freier Tag, schon erreicht, Abruf fehlgeschlagen) oder ohne Stücke leer (sonst stünde dort der Beginn). Die Stücke zählen echte Minuten;
// sprung [Minute, Minuten] vom Dienst (Zeitumstellung in der Nacht) verschiebt die Wanduhr ab dieser Minute, die Zone kennt nur der Dienst.
function gehenVorschlag(beginnMin, sollMin, bisMin, live = [], sprung = []) {
  if (!(sollMin > 0) || !live.length) return "";
  const i = liveErreicht(live, sollMin);
  return hhmm(Math.min(beginnMin + i + (sprung.length && i >= sprung[0] ? sprung[1] : 0), bisMin));
}
// Restliches Soll des Tages, an dem die Uhr begann (Soll fürs Konto abzüglich schon Gebuchtem), in Minuten; 0, wenn es nicht abrufbar ist.
async function gehenSoll() {
  const t = stempelDaten.start_datum;
  try {
    const z = (await api("GET", `/monat/${+t.slice(0, 4)}/${+t.slice(5, 7)}`)).tage.find(x => x.datum === t);
    return z ? Math.max(0, z.soll_konto_min - z.ist_min) : 0;
  } catch (e) { return 0; }
}
// Öffnet die Rückfrage „Gehen vergessen?“, wenn die Uhr vergessen scheint und seit dem Öffnen noch nicht gefragt wurde. Nicht bei abgeschalteter
// Stempeluhr oder abgeschaltetem Modul „Gehen vergessen?“, in der Einrichtung, beim Ziel „Gehen nachtragen“ (öffnet das Blatt selbst), in der Demo,
// nach „Später“ für diese Uhr und nie über einem anderen Blatt.
async function gehenVergessenPruefen() {
  if (modulAn("stempel") && !(stempelDaten && stempelDaten.laeuft)) return pauseOffenPruefen();
  if (!modulAn("stempel") || !modulAn(MODUL_GEHEN) || !gehenVergessen() || $("#einrichtung") || hashTeile()[1] === "stempel") return;
  const start = stempelDaten.start, schluessel = gehenSchluessel();
  if (gehenGefragt === schluessel || sitzung.l(GEHEN_SPAETER) === start) return;
  try { if ((DEMO || await api("GET", "/demo")).aktiv) return; } catch (e) { return; }
  const soll = await gehenSoll();
  if (blattOffen() || !gehenVergessen() || stempelDaten.start !== start || gehenGefragt === schluessel) return;   // währenddessen geöffnet oder gebucht
  gehenGefragt = schluessel;
  gehenVergessenBlatt(soll);
}
let regelzeitPrueft = false;
// Sekundentakt bei offener App: Läuft die Uhr nach dem Ende der Regelarbeitszeit, fragen, sobald es geht (nicht auf der Seite Stempeluhr, nicht über
// einem Blatt). Einmal je Uhr sichert gehenGefragt; die Sperre verhindert nur, dass der Takt eine zweite Prüfung startet, solange die erste wartet.
async function regelzeitPruefen() {
  if (regelzeitPrueft || !(nachRegelzeit() || gehenVergessen()) || blattOffen()) return;
  regelzeitPrueft = true;
  try { await gehenVergessenPruefen(); } finally { regelzeitPrueft = false; }
}
// Zurück in der App: Stand der Uhr neu holen und noch einmal prüfen. Ohne Verbindung bleibt der alte Stand (stempelLaden setzte ihn auf null,
// dann verschwände die laufende Uhr aus Leiste und Taste).
async function stempelZurueck() {
  gehenGefragt = "";
  await stempelAuffrischen();
  await gehenVergessenPruefen();
}
// Holt den Stand der Uhr neu und zeichnet Leiste und Taste (meldet dabei Widget und Erinnerung der Android-Hülle). Ohne Verbindung bleibt der alte Stand.
// Scheitert der neueste Abruf, nachdem er einen älteren (gültigen) überholt hat, wird einmal sofort neu gefragt, sonst bliebe der alte Stand bis zum Takt.
async function stempelAuffrischen(wiederholt = false) {
  const nr = ++stempelStandNr;
  try {
    const daten = await api("GET", "/stempel");
    if (nr !== stempelStandNr) return;                    // inzwischen gebucht oder neuer abgerufen: die späte Antwort zeigte einen alten Stand
    stempelDaten = daten; stempelDaten.t0 = Date.now(); stempelAnzeige();
  } catch (e) { if (!wiederholt && nr === stempelStandNr) return stempelAuffrischen(true); /* sonst bleibt der alte Stand */ }
}
// „Gehen buchen“ in der Rückfrage: Ende aus dem Feld, Pause nach Regel, Ort wie beim Kommen. Ein leeres Feld wird abgewiesen, sonst buchte der Dienst bis „jetzt“
// (die ganze Nacht, wenn die Uhr erst kurz vor Mitternacht begann).
function gehenVergessenBuchen(art) {
  const feld = $("#gv-ende"), ende = zeitNorm(feld.value), v = feld.dataset || {};
  if (!ende) return formFehler($("#s-fehler"), GEHEN_FEHLT, {feld});
  // ende_min: echte Minuten des Vorschlags (am Feld, stempelDaten wird im Takt neu geladen), damit der Dienst in der doppelten Herbststunde den
  // gemeinten Durchlauf bucht; nur, solange im Feld noch der Vorschlag steht
  return gehenSenden({art, ende, pause: null, freigabe: false, ...(v.vorschlag && v.vorschlag === ende ? {ende_min: +v.minuten} : {})});
}
// Datum, an dem das Ende „ende“ (hh:mm) liegt, als TT.MM.JJJJ: der Tag des Beginns oder, mit der Regel „Stempeluhr über Mitternacht erlauben“, bei einem
// früheren Tag und einer Uhrzeit vor dem Beginn der Tag danach (so bucht es POST /api/stempel; gezählt wird immer auf den Tag des Beginns).
// Ohne die Regel endet die Zeit spätestens um 23:59 am Tag des Beginns.
function gehenAm(ende) {
  const d = new Date(stempelDaten.start_datum + "T12:00");
  if (KONFIG.stempel_mitternacht && stempelFrueher() && ende && minuten(ende) < minuten(stempelDaten.start_text)) d.setDate(d.getDate() + 1);
  return d.toLocaleDateString("de-DE", {day: "2-digit", month: "2-digit", year: "numeric"});
}
// Satz im Blatt „Gehen vergessen?“, wenn die Uhr nach dem Ende der Regelarbeitszeit läuft (nachRegelzeit); sonst leer.
const nachRegelzeitHtml = () => nachRegelzeit() ? `<p class="hinweis" role="status">Nach ${hhmm(kappRegeln(stempelDaten.start_datum)[0][1])} Uhr (Ende der Regelarbeitszeit) zählt jede weitere Minute als Kappzeit.</p>` : "";
// Blatt „Gehen vergessen?“: Beginn, Feld „Gehen um“ (vorbelegt aus sollMin), Knöpfe „Gehen buchen“ (Pause nach Regel, Ort wie beim Kommen) und „Später“.
// „Mehr“ öffnet das ausführliche Blatt (Pause, Ort, Freigabe über 10 Stunden, Verwerfen).
function gehenVergessenBlatt(sollMin) {
  const d = stempelDaten, h = wanduhr(), frueher = stempelFrueher();
  const bis = frueher ? LETZTE_MINUTE : h.getHours() * 60 + h.getMinutes();
  const vorschlag = gehenVorschlag(minuten(d.start_text), sollMin, bis, d.live || [], d.sprung || []);
  const am = ende => frueher ? ` <small id="gv-am">(am ${esc(gehenAm(ende))})</small>` : "";
  blatt(`<h3>Gehen vergessen?</h3>
    <p class="hinweis">Die Stempeluhr läuft seit ${esc(stempelTag())}, ${esc(d.start_text)} Uhr (${d.art === "ho" ? "Homeoffice" : "Büro"}). Wann hast du aufgehört?</p>${nachRegelzeitHtml()}
    <label for="gv-ende">${GEHEN_UM}${am(vorschlag)}</label><input id="gv-ende" data-zeit="uhr" inputmode="numeric" placeholder="hh:mm" value="${vorschlag}">
    <p class="hinweis">Die Pause zieht die App nach der Pausenregel ab (${pausenText()}). Gebucht wird auf den ${esc(stempelTag())}.</p>
    <div id="s-fehler"></div>
    <div class="knoepfe"><button class="prim" id="gv-buchen">Gehen buchen</button><button id="gv-mehr">Mehr</button><button class="leise" id="gv-spaeter">Später</button></div>`);
  blattWachen(eingabenVerwerfenFrage);                // eine getippte Uhrzeit verwirft Esc oder ein Tipp daneben nie ungefragt
  if (d.sprung && vorschlag) Object.assign($("#gv-ende").dataset, {vorschlag, minuten: liveErreicht(d.live, sollMin)});   // Durchlauf für gehenVergessenBuchen
  $("#gv-ende").onblur = e => {                       // das Datum folgt der Uhrzeit; der Name fürs Vorlesen kommt über label for mit
    if (frueher) $("#gv-am").textContent = `(am ${gehenAm(e.target.value)})`;
  };
  $("#gv-buchen").onclick = gesperrt(() => gehenVergessenBuchen(d.art));
  $("#gv-spaeter").onclick = gehenSpaeter;
  $("#gv-mehr").onclick = async () => {               // die getippte Uhrzeit wandert als Ende ins ausführliche Blatt
    const ende = $("#gv-ende").value;
    await stempelBlatt();
    if (ende && $("#s-ende")) $("#s-ende").value = ende;
  };
}
// ---- Tastenkürzel am Rechner (Debugging 29.11.2026): K, G, P öffnen die Stempeluhr wie ein Klick auf die Karte Heute, ? zeigt die Liste der Tastenkürzel.
// Gebucht wird erst im Blatt (Enter oder Klick): ein Tastendruck aus Versehen bucht nichts. Abschaltbar je Gerät unter Einstellungen › Aussehen.
const KUERZEL = "ho_kuerzel", KUERZEL_AN = "an", KUERZEL_AUS = "aus";
const KUERZEL_UEBERSICHT = "uebersicht";
const KUERZEL_LINK_TITEL = "Tastenkürzel (?)";
// Taste -> Knöpfe im Blatt der Stempeluhr, von denen der erste vorhandene den Fokus bekommt (fehlt jeder, bleibt der Fokus am Blatt).
const STEMPEL_TASTEN = {k: ["#s-start", "#w-ok"], g: ["#s-stop"], p: ["#s-pausieren", "#w-ok"]};
// Zeilen der Liste der Tastenkürzel: [Taste, Wirkung, nur mit Stempeluhr].
const KUERZEL_LISTE = [["K", "Kommen", true], ["G", "Gehen", true], ["P", "Pause oder Weiter", true], ["N", "Heute eintragen", false],
  ["T", "Zu heute springen", false], ["Esc", "Blatt schließen", false], ["Strg+Z", "Rückgängig, solange die Leiste zu sehen ist", false], ["?", "Diese Liste", false]];
// Sind die Tastenkürzel auf diesem Gerät an (ab Werk an)?
const kuerzelAn = () => speicher.l(KUERZEL, KUERZEL_AN) !== KUERZEL_AUS;
// Aktion zur Taste e (keydown): "k", "g", "p", KUERZEL_UEBERSICHT oder "" (kein Kürzel). Nie mit Strg, Alt oder ⌘, nie gehalten (sonst kippte P zwischen
// Pause und Weiter), Buchstaben ohne Umschalt; „?“ braucht auf deutscher Tastatur Umschalt. an: Schalter des Geräts. Eingabefeld und Blatt prüft der Aufrufer.
function kuerzelAktion(e, an) {
  if (!an || e.repeat || e.ctrlKey || e.altKey || e.metaKey) return "";
  if (e.key === "?") return KUERZEL_UEBERSICHT;
  const taste = (e.key || "").toLowerCase();                                  // ohne key (z. B. keydown beim Autofill des Browsers): kein Kürzel
  return !e.shiftKey && STEMPEL_TASTEN[taste] ? taste : "";
}
// Teil des keydown-Handlers (anlauf.js), nach der Prüfung auf Eingabefeld und offenes Blatt: true, wenn die Taste ein Kürzel war.
// Nicht in der Einrichtung; K, G und P nur mit Stempeluhr.
function kuerzelTaste(e) {
  const a = kuerzelAktion(e, kuerzelAn());
  if (!a || $("#einrichtung") || (a !== KUERZEL_UEBERSICHT && !modulAn("stempel"))) return false;
  e.preventDefault();
  if (a === KUERZEL_UEBERSICHT) kuerzelUebersicht(); else stempelKuerzel(a);
  return true;
}
// Öffnet das Blatt der Stempeluhr (Kommen, Gehen mit Pause oder Weiter, je nach Lage) und setzt den Fokus auf den Knopf der Taste.
async function stempelKuerzel(taste) {
  await stempelBlatt();
  const knopf = STEMPEL_TASTEN[taste].map(s => $(`#blatt.auf ${s}`)).find(Boolean);
  if (knopf) knopf.focus();
}
// Link „Tastenkürzel“ der Fußzeile: „?“ in title und aria-keyshortcuts nur, wenn die Kürzel an sind (sonst kündigte ein Screenreader eine Taste an, die nicht wirkt).
function kuerzelLinkSetzen() {
  const knopf = $(".fuss-kuerzel button");
  if (!knopf) return;
  if (kuerzelAn()) { knopf.title = KUERZEL_LINK_TITEL; knopf.setAttribute("aria-keyshortcuts", "?"); }
  else { knopf.removeAttribute("title"); knopf.removeAttribute("aria-keyshortcuts"); }
}
// Blatt „Tastenkürzel“: alle Kürzel als Zeilen (ohne Stempeluhr ohne K, G, P) und der Weg zum Abschalten.
function kuerzelUebersicht() {
  const zeilen = KUERZEL_LISTE.filter(([, , stempel]) => !stempel || modulAn("stempel")).map(([t, was]) => `<div class="zeile"><span>${was}</span><b>${t}</b></div>`).join("");
  blatt(`<h3>Tastenkürzel</h3>${zeilen}
    <p class="hinweis">Gilt, solange kein Eingabefeld und kein Blatt offen ist. Abschalten: ${esc(weg("einstellungen", "aussehen"))}.</p>
    <div class="knoepfe"><button class="prim" id="ku-zu" ${kl("blattZu")}>Schließen</button></div>`);
}
// Die aktuelle Uhrzeit der Wanduhr des Rechenkerns als hh:mm.
function jetztZeit() { return uhrzeitVon(wanduhr()); }
// Uhrzeit aus einem mit „jetzt“ vorbelegten Feld (data-jetzt = Wert beim Öffnen): unverändert gilt die Minute des Tipps, denn die Minute des Ein- oder
// Ausbuchens zählt, nicht die beim Öffnen des Blatts (Abnahme 16.12.2026); von Hand geänderte Zeit bleibt. Ohne Vorbelegung (leer) der Feldwert.
function jetztOderFeld(feld) {
  return feld.dataset.jetzt && feld.value === feld.dataset.jetzt ? jetztZeit() : zeitNorm(feld.value);
}
const PAUSE_UNLESBAR = "Pause von Hand: bitte als hh:mm eintragen (zum Beispiel 00:30) oder leer lassen.";
// Pause von Hand aus dem Feld des Blatts „Stempeluhr läuft“ in Minuten: null bei leerem Feld (nach Regel), NaN bei Unlesbarem („abc“, „8,30“, „12:99“).
// minuten() allein gäbe für Unlesbares 0, und der Dienst läse das als ausdrücklich keine Pause.
function pauseMinuten(text) {
  const s = String(text || "").trim();
  if (!s) return null;
  const norm = dauerNorm(s);
  return /^\d{1,2}:[0-5]\d$/.test(norm) ? minuten(norm) : NaN;
}
// Uhrzeit hh:mm des Zeitpunkts d (Ortszeit).
const uhrzeitVon = d => `${pad(d.getHours())}:${pad(d.getMinutes())}`;

