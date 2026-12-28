"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Karte „Art des Tages“ im Tag-Blatt (Entscheidung 26.11.2026): Knöpfe Art, Text, Punkt der Farbe. Ein Tipp belegt das Formular vor, gespeichert wird nur mit „Speichern“.
// Urlaub, Gleittag und alle übrigen Arten stehen im Auswahlfeld hinter „Mehr“ (meist geplant und schon eingetragen).
const SCHNELLWAHL = [["ho", "Homeoffice", "ho"], ["dst", "Büro", "ds"], ["krank", "Krank", "a-krank"]];
const SCHNELL_ORT = ["ho", "dst"];
const KRANK_ARTEN = ["krank", "krank_attest"];   // wie regeln.KRANK: Kranktage (Schnellwahl „Krank“, Attest-Zeile, Attest der Seite Krank)
const ART_MIT_ZEIT = ["", "krank_dienst"];   // Arten mit gearbeiteter Zeit; alle übrigen sind ganze Tage
const KD_AUFGEFUELLT = "Krank im Dienst aufgefüllt";   // Wortwahl der Auffüllung in Zeile, Formular und Kachel (Kachel und Monat mit „davon“ davor)
// Zerstörend abgesetzt von der Reihe (Auftrag 05.12.2026): „Leeren“ neben „Abbrechen“ leerte bei einem Tipp daneben den ganzen Tag.
// Der dritte Knopf heißt im Blatt „Schließen“ (Tag und Eintrag), in der Spalte am Rechner ZEIT_VERWERFEN_JA, weil er dort auf den gespeicherten Stand zurücksetzt.
const TAG_LEEREN = "Tag leeren", TAG_SCHLIESSEN = "Schließen";
// Alter Tag mit Urlaub, angespartem Urlaub, Gleittag oder Familientag an einem Tag, der kein Werktag (mehr) ist (Feld kein_werktag aus dem Kern):
// er bleibt gespeichert, zählt aber nirgends (Debugging 29.11.2026). Steht in der Tageszeile, auf der Seite Tag, im Formular und im Raster.
// Einziger Satz für alte Tage, die nicht zählen; grund ist schon maskiert. Der Satzteil ist gleich dokument.HINWEIS_ZAEHLT_NICHT (Exporte), die Aufforderung gibt es nur in der App.
const zaehltNichtSatz = grund => `Zählt nicht: ${grund}.`;
const zaehltNichtHinweis = grund => `${zaehltNichtSatz(grund)} Bitte ändern oder leeren.`;
const KEIN_WERKTAG = "kein Werktag";
const ALTER_TAG_HINWEIS = zaehltNichtHinweis(KEIN_WERKTAG), ALTER_TAG_KNOPF = "Ändern oder leeren";
// Alter Tag mit einer dieser Arten an einem Werktag in einem Abschnitt ohne Stunden (Feld ohne_stunden_urlaub = Grund, z. B. „Elternzeit (0 Std.)“):
// zählt nicht (regeln.zaehlt_werktag_art), neu speichern lehnt der Kern ab (Debugging 29.11.2026).
const ohneStundenHinweis = name => zaehltNichtHinweis(esc(name));
// Hinweis eines alten Tages, der so nicht mehr gespeichert werden kann (kein_werktag vor ohne_stunden_urlaub), sonst "".
const alterTagHinweis = z => z.kein_werktag ? ALTER_TAG_HINWEIS : (z.ohne_stunden_urlaub ? ohneStundenHinweis(z.ohne_stunden_urlaub) : "");
// Grund des Hinweises aus denselben Feldern wie alterTagHinweis (unmaskiert), damit Legenden jede Art ohne Stunden nennen, ohne eigene Liste.
const alterTagGrund = z => z.kein_werktag ? KEIN_WERKTAG : (z.ohne_stunden_urlaub || "");
// Legende „! zählt nicht: <Grund>“ (ohne Klammer: der Grund hat oft selbst eine), je vorkommendem Grund einmal (Monatsraster und Urlaub planen), als Liste von Einträgen.
const ALTER_TAG_ZEICHEN = "!";
const alterTagLegende = tage => [...new Set(tage.filter(alterTagHinweis).map(alterTagGrund))].map(g => `<span><b>${ALTER_TAG_ZEICHEN}</b> zählt nicht: ${esc(g)}</span>`);
const KD_SATZ = "Die fehlende Zeit bis zur Sollzeit des Tages füllt die App auf. Für die Quote zählt nur die gearbeitete Zeit.";
// Zeile unter dem Titel des Tagesblatts (Vorlage Blatt, D22): „Soll 08:00 · Ist 02:30 · Saldo −05:30“, nur aus Feldern des Kerns: Soll und Saldo fürs Konto
// (/monat: soll_konto_min, saldo_konto_min wie die Wochenzeile; /woche: arbeit_min, saldo_min), Ist mit Auffüllung (ist_soll_min). Saldo nur bis heute und
// nur mit Soll (ein freier Tag zählt aufs Freizeitkonto, nicht in die Gleitzeit); ohne Soll und ohne Ist keine Zeile ("").
function tagblattUnter(z, heuteIso) {
  const soll = z.soll_konto_min ?? z.arbeit_min ?? 0, ist = z.ist_soll_min || 0, saldoMin = z.saldo_konto_min ?? z.saldo_min ?? 0;
  if (!soll && !ist) return "";
  const saldo = soll && z.datum <= heuteIso ? ` · Saldo <span class="saldo ${saldoKlasse(saldoMin)}">${zeitText(saldoMin, true)}</span>` : "";
  return `Soll ${zeitText(soll)} · Ist ${zeitText(ist)}${saldo}`;
}
const ZEHN_STUNDEN_MIN = 600;          // vor KAPPZEIT_AB gilt die feste Grenze von 10 Stunden (wie regeln.MAX_TAG_MIN)
// Meldungen des Dienstes zu PUT /tag (routen_zeiten.py), die ein Feld eindeutig nennen: Textanfang und Feld (für formFehler)
const TAG_FEHLER_FELD = [["Block", "#e-liste input"], ["Die Blöcke", "#e-liste input"], ["Kommen und Gehen", "#e-kommen"],["Mehr Homeoffice", "#e-ho"], ["Mehr als ", "#e-frei"], ["Konto", "#e-konto"],
  ["In der ", "#e-art"], ["Im ", "#e-art"], ["In einem ", "#e-art"], ["Stunden Dienstbefreiung", "#e-befreit"]];   // Sperre „… wird kein Urlaub gebraucht“ (regeln.ABSCHNITT_IM) betrifft die Art
// Zeitfelder des Formulars: Lehnt der Dienst eine Zeit ab, ohne ein Feld zu nennen, markiert formFehler das erste unlesbare davon
const TAG_ZEITFELDER = "#e-ho, #e-dst, #e-befreit, #e-kommen, #e-gehen, #e-pause, #e-hv, #e-hb, #e-dv, #e-db, #e-liste input";
// Ist die Pause im Feld f eine Pause von Hand? Leer nie; einmal von Hand bleibt sie es; sonst nur, wenn sie von der vorbelegten Regelpause
// (dataset.regel) abweicht. Enter oder Tab durch das vorbelegte Feld darf sie nicht festschreiben, sonst folgt sie Gehen nicht mehr.
const pauseVonHand = f => !!f.value && (!!f.dataset.eigen || dauerNorm(f.value) !== f.dataset.regel);
// Feld „Dienstbefreiung“ (stundenweise, ein Stundenfeld: „2“ ist 02:00, nicht 00:02) im Tag-Blatt; bei abgeschaltetem Modul blendet CSS es aus, ein gespeicherter Wert bleibt sichtbar und änderbar.
const befreitZeileHtml = z => `<div id="befreit-zeile"${z.befreit_eingetragen ? "" : md("dienstbefreiung")}><label for="e-befreit">${BEFREIT_NAME} <small>${befreitEtikett()}</small></label><input id="e-befreit" data-zeit="stunden" inputmode="numeric" placeholder="hh:mm" value="${z.befreit_eingetragen ? hhmm(z.befreit_eingetragen) : ""}"></div>`;
// Erklärung am Feld der stundenweisen Dienstbefreiung; „nicht in der Quote“ nur, wenn es eine Quote gibt (wie [[quote]] in der Hilfe).
const befreitEtikett = () => `(Stunden frei vom Dienst; zählen im Ist${["grenze", "ohne"].includes(hoModus()) ? ", nicht in der Quote" : ""})`;
// Gibt es den Knopf im Profil? Homeoffice und Büro nur, wenn der Ort erfasst wird (nicht bei „nur Büro“ bzw. „nur Homeoffice“), Krank nur mit seinem Modul.
const schnellwahlAn = a => SCHNELL_ORT.includes(a) ? !einOrt() || einOrt() === a : artAn(a);
// Knöpfe der Karte „Art des Tages“ (nur, was Profil und Module kennen, Zustand über aria-pressed) und „Mehr“, das das Auswahlfeld #e-mehr auf- und zuklappt (offen: Feld sichtbar).
function schnellwahlHtml(offen) {
  const knoepfe = SCHNELLWAHL.filter(([a]) => schnellwahlAn(a)).map(([a, t, p]) => `<button type="button" data-schnell="${a}" aria-pressed="false"><i class="p ${p}" aria-hidden="true"></i>${t}</button>`);
  return `<div class="schnellwahl" role="group" aria-label="Art wählen">${knoepfe.join("")}<button type="button" class="leise" data-schnell="mehr" aria-expanded="${!!offen}" aria-controls="e-mehr">Mehr</button></div>`;
}
// Steht das Auswahlfeld beim Öffnen offen? Nur, wenn der Tag schon eine Art hat, die kein Knopf zeigt (etwa geplanter Urlaub).
const mehrOffen = art => !!art && !KRANK_ARTEN.includes(art);
// Welcher Knopf ist gewählt? art: Wert des Auswahlfelds, ort: zuletzt gewählter Ort ("ho", "dst" oder ""). Krank auch mit Attest; ein Ort nur ohne Art.
const schnellGewaehlt = (art, ort) => KRANK_ARTEN.includes(art) ? "krank" : art ? "" : ort;
// Vorbelegung nach einem Tipp auf einen Knopf (nichts wird gespeichert). f: Felder jetzt {ho, dst, uhr} (uhr: Kommen–Gehen oder Blöcke stehen da),
// soll: Tagessoll in Minuten (aus tagessoll_zeit, Teilzeit und Abschnitte eingerechnet, auch an einem Urlaubstag), attest: Datum des Attests oder "".
// Homeoffice/Büro: ohne Art; leere Stunden bekommen das Tagessoll, Stunden nur an einem Ort wechseln zum gewählten, ein gemischter Tag und Uhrzeiten bleiben.
// Krank: ganzer Tag ohne Stunden und Uhrzeiten (uhrLeeren), mit Attest „Krank mit Attest“. Rückgabe {ho, dst, art[, uhrLeeren]}.
function schnellVorbelegung(art, f, soll, attest) {
  if (!SCHNELL_ORT.includes(art)) return {ho: "", dst: "", art: art === "krank" && attest ? "krank_attest" : art, uhrLeeren: true};
  const anderer = art === "ho" ? "dst" : "ho";
  if (f.uhr || (f.ho && f.dst)) return {ho: f.ho, dst: f.dst, art: ""};
  return {[art]: f.ho || f.dst || (soll > 0 ? hhmm(soll) : ""), [anderer]: "", art: ""};
}
// Braucht der Tag den Haken „Über 10 Stunden freigegeben“? summe: Stunden HO und Büro in Minuten, gesetzt: Haken schon an. Ab KAPPZEIT_AB gilt die
// Tagesgrenze der Regeln (abgeschaltet: nie), davor 10 Stunden. An der Grenze schon: Kommen–Gehen kappt ohne Freigabe genau auf sie.
function freigabeNoetig(datum, summe, gesetzt) {
  const grenze = freigabeGrenze(datum);
  return !!gesetzt || (!!grenze && summe >= grenze);
}
// Tagesgrenze in Minuten, die der Haken freigibt: vor KAPPZEIT_AB fest 10 Stunden, danach die Regel (0 = abgeschaltet).
function freigabeGrenze(datum) { return datum < KAPPZEIT_AB ? ZEHN_STUNDEN_MIN : kappRegeln(datum)[1]; }
// Beschriftung des Hakens nach der Grenze des Tages, z. B. „Über 10 Stunden freigegeben“ oder „Über 9:30 Stunden freigegeben“; abgeschaltet wie ab Werk.
function freigabeText(datum) {
  const g = freigabeGrenze(datum) || ZEHN_STUNDEN_MIN, h = Math.floor(g / 60), m = g % 60;
  return `Über ${m ? `${h}:${String(m).padStart(2, "0")}` : h} Stunden freigegeben`;
}
// Blöcke im Bearbeiten-Formular (Wunsch vom 24.11.2026): je Block Ort, Kommen, Gehen und Pause von Hand (leer = 0, die Pflichtpause rechnet die App). Gespeichert als „eintraege“ von PUT /tag,
// der Dienst rechnet und prüft (stempel.bloecke); die Vorschau rechnet genauso, damit Fehler schon beim Tippen erscheinen.
const BLOCK_ORTE = [["ho", "Homeoffice"], ["dst", "Büro"]];
const BLOCK_ZEIT_FEHLER = "Bei jedem Block muss „Gehen“ nach „Kommen“ liegen";
const BLOCK_NACHT_BEISPIEL = " (nach Mitternacht zum Beispiel 26:00).";
const blockEndeAmTag = () => `, spätestens um 23:59. Über Mitternacht unter ${weg("einstellungen", "arbeitszeit")} erlauben.`;   // Weg erst beim Aufruf: am Handy mit „Menü“
const BLOCK_TAG_MIN = 1440;   // Minuten eines Tages: ab hier liegt „Gehen“ nach Mitternacht
const BLOCK_PAUSE_FEHLER = "Die Pause von Hand ist länger als ein Block.";
const BLOCK_DAUER_FEHLER = "Stunden ohne Uhrzeit: 00:01 bis 23:59 (hh:mm).";
const BLOCK_PAUSE_FEHLER_FORM = "Die Pause von Hand bitte als hh:mm eintragen (zum Beispiel 00:30) oder leer lassen.", BLOCK_PAUSE_FORM = /^\d{1,2}:[0-5]\d$/;   // minuten() gäbe für Unlesbares 0 (= keine Pflichtpause)
// Ist die Pause von Hand leer oder als hh:mm lesbar?
const blockPauseLesbar = t => !t || BLOCK_PAUSE_FORM.test(t);
// Rechnet Blöcke [{art, kommen, gehen, pause}] am Tag datum (ISO) wie stempel.bloecke mit der Tagesrechnung (tagRechnen; freigabe: über der Tagesgrenze
// freigegeben). Gehen nach Mitternacht nur mit der Regel „Stempeluhr über Mitternacht erlauben“ (wie der Dienst). Stunden ohne Uhrzeit ({art, dauer})
// zählen dazu, ohne Pausenregel. Rückgabe {hoMin, dstMin, pause, kapp} (Pause ohne Lücken, Kappzeit in Minuten) oder {fehler}.
// Der Aufrufer führt vorher achseMerken(Tag) aus, sonst gilt der Tag als gewöhnlich.
function bloeckeRechnen(liste, datum = "", freigabe = false) {
  const ohne = liste.filter(x => "dauer" in x);
  if (ohne.some(x => !(minuten(x.dauer) > 0 && minuten(x.dauer) < BLOCK_TAG_MIN))) return {fehler: BLOCK_DAUER_FEHLER};
  if (!liste.every(x => blockPauseLesbar(x.pause))) return {fehler: BLOCK_PAUSE_FEHLER_FORM};
  const b = liste.filter(x => !("dauer" in x)).map(x => ({...x, k: minuten(x.kommen), g: minuten(x.gehen), p: handEintrag(x.pause)})).sort((a, c) => a.k - c.k);
  const nachts = !!KONFIG.stempel_mitternacht, grenze = nachts ? Infinity : BLOCK_TAG_MIN;
  // Tag einer Zeitumstellung (laut Dienst, Feld achse des Tages, nicht laut Browser, dessen Zone eine andere sein kann): Die Wanduhr kann dort rückwärts
  // laufen; Gehen nach Kommen, Überschneidung und Pause prüft dann nur der Dienst in echten Minuten (stempel.bloecke), die Vorschau bleibt in der Wanduhr
  const sprung = ACHSE_TAGE[datum], ohneUmstellung = !datum || !sprung || sprung[0] >= BLOCK_TAG_MIN;   // der Tag davor trägt den Sprung der Nacht (nach 24:00): er zählt noch als gewöhnlicher Tag
  if (b.some(x => !x.kommen || !x.gehen || x.k >= BLOCK_TAG_MIN || (ohneUmstellung && x.g <= x.k) || x.g >= grenze)) return {fehler: BLOCK_ZEIT_FEHLER + (nachts ? BLOCK_NACHT_BEISPIEL : blockEndeAmTag())};
  const ueber = ohneUmstellung ? b.findIndex((x, i) => i && x.k < b[i - 1].g) : -1;
  if (ueber > 0) { const [a, c] = [b[ueber - 1], b[ueber]]; return {fehler: `Die Blöcke ${a.kommen}–${a.gehen} und ${c.kommen}–${c.gehen} überschneiden sich.`}; }
  if (ohneUmstellung && b.some(x => x.p > x.g - x.k)) return {fehler: BLOCK_PAUSE_FEHLER};
  const ohneMin = art => ohne.reduce((s, x) => s + (!art || x.art === art ? minuten(x.dauer) : 0), 0);
  const {kapp, pause} = tagRechnen(b, ohneMin(), datum, freigabe), ort = art => b.reduce((s, x) => s + (x.art === art ? x.m : 0), 0) + ohneMin(art);
  return {hoMin: ort("ho"), dstMin: ort("dst"), pause, kapp};
}
// „Beides“ im Formular (h, d: Homeoffice und Büro [von, bis] in Minuten, eigen: Pause von Hand in Minuten oder null) am Tag datum, wie der Dienst es
// speichert (routen_zeiten._kommen_gehen): eine Spanne Kommen–Gehen mit der Tagesrechnung (tagRechnen; ohne eigene Pause zählt die Lücke an), dazu der
// HO-Anteil, Büro = Rest. Den HO-Anteil verteilt die Tagesrechnung über beide Blöcke (Kappzeit beim eigenen Block, Abzüge vom letzten rückwärts).
// Rückgabe {kommen, gehen (hh:mm), pause, hoMin, dstMin, kapp} oder {fehler}.
function beidesRechnen(h, d, eigen, datum = "", freigabe = false) {
  if (h[1] <= h[0] || d[1] <= d[0]) return {fehler: "Bei jedem Block muss „bis“ nach „von“ liegen."};
  const [erst, dann] = h[0] <= d[0] ? [h, d] : [d, h];
  if (dann[0] < erst[1]) return {fehler: "Homeoffice und Büro überschneiden sich."};
  const luecke = dann[0] - erst[1], hand = eigen ?? luecke;
  if (hand < luecke) return {fehler: `Die Pause muss mindestens die Zeit zwischen den Blöcken sein (${zeitText(luecke)}).`};
  if (hand - luecke >= dann[1] - dann[0]) return {fehler: "Die Pause ist länger als ein Block."};
  const aus = eigen === 0 ? PAUSE_AUS : null;          // ausdrücklich 0 wie der Dienst (stempel.hand_eintrag): keine Pflichtpause
  const spanne = {k: erst[0], g: dann[1], p: aus ?? hand}, {kapp, pause} = tagRechnen([spanne], 0, datum, freigabe);
  const zwei = [{k: erst[0], g: erst[1], p: aus ?? 0}, {k: dann[0], g: dann[1], p: aus ?? hand - luecke}];
  tagRechnen(zwei, 0, datum, freigabe);
  const hoMin = Math.min(zwei[dann === h ? 1 : 0].m, spanne.m);
  return {kommen: hhmm(spanne.k), gehen: hhmm(spanne.g), pause, hoMin, dstMin: spanne.m - hoMin, kapp};
}
// Blöcke zum Öffnen des Formulars aus den Einträgen des Tages (GET /woche, /monat). Mit kommt nur die Pause von Hand (hand), denn die Pflichtpause
// rechnet die App bei jedem Speichern über den ganzen Tag neu. Ein Eintrag ohne Uhrzeit wird {art, dauer} (Dauer hh:mm, auch wenn die Seite sie dezimal zeigt).
function bloeckeAusTag(z) {
  return (z.eintraege || []).map(e => e.kommen ? {art: e.art, kommen: e.kommen, gehen: e.gehen, pause: e.hand || "", ...(e.echt ? {echt: e.echt} : {})} : {art: e.art, dauer: hhmm(dauerMinuten(e.dauer))});
}
// Eine Zeile der Blockliste (i ab 0, vor: Anfang der Feld-Kennungen, damit Formular und Blatt eines Eintrags nebeneinander eindeutig bleiben): Kopf mit Ort
// (nur mit zwei Orten im Profil) und „Löschen“, darunter Kommen, Gehen, Pause oder bei Stunden ohne Uhrzeit nur die Stunden; Werte maskiert.
function blockZeileHtml(b, i, vor = "e") {
  const id = `${vor}-b${i}`;
  const ort = einOrt() ? "" : `<div><label for="${id}-art">Ort</label><select id="${id}-art" data-feld="art">${BLOCK_ORTE.map(([k, t]) => `<option value="${k}"${k === b.art ? " selected" : ""}>${t}</option>`).join("")}</select></div>`;
  const feld = (f, name, platz) => `<div><label for="${id}-${f}">${name}</label><input id="${id}-${f}" data-feld="${f}" data-zeit="${f === "kommen" || f === "gehen" ? "uhr" : f === "dauer" ? "stunden" : "dauer"}" inputmode="numeric" placeholder="${platz}" value="${esc(b[f] || "")}"></div>`;
  const felder = "dauer" in b ? feld("dauer", "Stunden ohne Uhrzeit", "02:00") : feld("kommen", "Kommen", "07:30") + feld("gehen", "Gehen", "12:00") + feld("pause", "Pause", "Regel");
  const echt = b.echt ? ` data-echt="${b.echt.join(",")},${esc(b.kommen)},${esc(b.gehen)}"` : "";   // echte Minuten am Tag einer Zeitumstellung (aufAchse)
  return `<div class="e-block" role="group" aria-label="Block ${i + 1}"${echt}><div class="e-kopf">${ort}<button type="button" class="leise gef" data-weg="${i}" aria-label="Block ${i + 1} löschen">Löschen</button></div>
    <div class="reihe">${felder}</div></div>`;
}
// Werte einer Zeile der Blockliste (Formular und Blatt eines Eintrags), Zeiten normalisiert; eine Zeile ohne Uhrzeit liefert {art, dauer}.
function blockLesen(r) {
  const f = n => r.querySelector(`[data-feld="${n}"]`), art = f("art")?.value || einOrt() || "ho";
  if (f("dauer")) return {art, dauer: feldWert(f("dauer"))};
  const b = {art, kommen: feldWert(f("kommen")), gehen: feldWert(f("gehen")), pause: feldWert(f("pause"))};
  const [k, g, kommen, gehen] = (r.dataset?.echt || "").split(",");          // die echten Minuten gelten nur, solange die Uhrzeiten unverändert sind
  return kommen && kommen === b.kommen && gehen === b.gehen ? {...b, echt: [+k, +g]} : b;
}
// ---- Fehlende Tage nachtragen (U3, Plan 09.12.2026): Ein Tipp auf einen fehlenden Tag unter „Zu tun“ merkt die ganze Liste (nachtragMerken in start.js).
// Das Tagesblatt bietet dann neben „Speichern“ den Sprung zum nächsten fehlenden Tag, statt über den Live-Stand zurückzugehen.
let nachtragTage = null;                       // gemerkte fehlende Tage (ISO) oder null; gilt nur für das nächste Öffnen
const NACHTRAG_KNOPF = "Speichern und weiter";            // kurz: steht im Fuß des Blatts in einer Zeile (Fund D5); das Ziel nennt der Name
const NACHTRAG_ZIEL = "zum nächsten fehlenden Tag";
const NACHTRAG_ADRESSE = /^#\/tag\/\d{4}-\d{2}-\d{2}\/bearbeiten$/;   // nur auf dem Weg zum Öffnen eines Tages gilt der Merker noch
// Vergisst die gemerkten Tage, sobald eine andere Adresse gezeigt wird (Abbruch, anderer Weg); sonst nennte der Knopf später eine überholte Zahl.
const nachtragVergessen = adresse => { if (!NACHTRAG_ADRESSE.test(adresse)) nachtragTage = null; };
// Knopf mit der Zahl der übrigen fehlenden Tage (Name beginnt mit dem sichtbaren Text, WCAG 2.5.3); ohne weiteren Tag keiner.
const nachtragKnopf = rest => rest.length ? `<button type="button" id="e-weiter" aria-label="${NACHTRAG_KNOPF} (noch ${rest.length}), ${NACHTRAG_ZIEL}">${NACHTRAG_KNOPF} (noch ${rest.length})</button>` : "";
// Nächster Tag nach datum aus rest, nach dem letzten wieder der erste.
const nachtragNaechster = (rest, datum) => rest.find(t => t > datum) || rest[0];
// Übrige fehlende Tage, wenn das Blatt für datum über die gemerkte Liste geöffnet wird (sonst leer); der Merker gilt danach nicht mehr.
function nachtragNehmen(datum) {
  const liste = nachtragTage || [];
  nachtragTage = null;
  return liste.includes(datum) ? liste.filter(t => t !== datum) : [];
}
// Fehlende Tage für das Blatt, auch ohne Weg über „Zu tun“ (Fund 6, 16.12.2026): Die Liste rechnet der Dienst (zutun.fehlende_tage), nie der Browser.
const NACHTRAG_PFAD = "/zutun/fehlend";
const NACHTRAG_TAG = /^\d{4}-\d{2}-\d{2}$/;              // nur so wird ein Wert Teil der Adresse #/tag/<datum>/bearbeiten
// Übrige fehlende Tage ohne datum (ältester zuerst); ohne Antwort keine, das Blatt öffnet dann ohne „Speichern und weiter“.
const nachtragLaden = datum => api("GET", NACHTRAG_PFAD).then(r => (r?.tage || []).filter(t => typeof t === "string" && NACHTRAG_TAG.test(t) && t !== datum), () => []);
// Nach dem Speichern von datum: öffnet den nächsten fehlenden Tag zum Bearbeiten und reicht die übrigen weiter.
function nachtragWeiter(datum, rest) {
  nachtragTage = rest;
  location.hash = `#/tag/${nachtragNaechster(rest, datum)}/bearbeiten`;
}
// ‹ › im Blatt (Fund 6, 16.12.2026): Vor- und Folgetag. Der Name nennt das Ziel; blattVorlage stellt die Knöpfe in den Kopf neben den Titel.
const TAG_VOR = "Vortag", TAG_NACH = "Folgetag";
// Knöpfe ‹ › zum Tag datum (nur im Blatt, tagFormularHtml), Name „Vortag: TT.MM.JJJJ“ bzw. „Folgetag: …“.
function blaetternHtml(datum) {
  return blaetterKnopf(datum, -1, "e-vor", TAG_VOR, "‹") + blaetterKnopf(datum, 1, "e-nach", TAG_NACH, "›");
}
// Ein Knopf von blaetternHtml: Tag datum ± r; alle Werte über esc.
function blaetterKnopf(datum, r, id, name, zeichen) {
  const folgetag = de(zeitBlaetternDatum("tag", datum, r));
  return `<button type="button" class="blatt-kopf-knopf" id="${esc(id)}" aria-label="${esc(name)}: ${esc(folgetag)}">${esc(zeichen)}</button>`;
}
// Höhe der festen Knopfleiste der Spalte am Rechner als --leiste-hoehe an ihrer Karte, auf ganze Pixel aufgerundet (scroll-padding-bottom, grundlage.css):
// Sie wächst, wenn ein Knopf bei großer Schrift umbricht oder „Speichern und weiter“ dazukommt; eine feste Rechnung reichte nur bis Schrift 130 %.
// Nur bei neuem Wert und erst im nächsten Bild, wie kopfleisteHoeheMerken (anlauf.js): sonst meldet WebKit „ResizeObserver loop“.
function spalteLeisteMessen([{target}]) {
  const karte = target.parentElement.style, hoehe = Math.ceil(target.getBoundingClientRect().height) + "px";
  if (hoehe !== karte.getPropertyValue("--leiste-hoehe")) requestAnimationFrame(() => karte.setProperty("--leiste-hoehe", hoehe));
}
let spalteLeiste = null;                                 // Beobachter für spalteLeisteMessen, erst beim ersten Öffnen der Spalte angelegt
// Öffnet den Tag datum ± r; ungespeicherte Änderungen fragt vorher dieselbe Rückfrage wie Schließen ab, bei „Weiter bearbeiten“ bleiben Blatt und Eingaben.
// Auf der Seite Tag über die Adresse wie ein Tipp im Raster (die Seite darunter folgt), in Monat und Woche im selben Blatt über der Seite:
// sonst wechselte die Seite, und am Rechner stünde der Tag plötzlich in der Spalte statt im Dialog.
async function tagBlaettern(datum, r) {
  if (blattWache && !(await zeitVerwerfenFrage(datum))) return;
  const neu = zeitBlaetternDatum("tag", datum, r);
  if (hashTeile()[0] !== "tag") { await tagBearbeiten(neu); formularFokus(); return; }
  blattZuOhneFrage();
  location.hash = "#/tag/" + neu + "/bearbeiten";
}
// „Speichern und weiter“, sobald die übrigen fehlenden Tage (Versprechen restLaden) da sind: neben dem gemerkten Knopf ok dieses Formulars, nie an dem
// eines inzwischen geöffneten anderen Tages. speichern(): true nach Erfolg, erst dann öffnet nachtragWeiter den nächsten Tag; bei Fehler bleiben die Eingaben.
function nachtragKnopfNachreichen(restLaden, ok, datum, speichern) {
  restLaden.then(rest => {
    if (!rest.length) return;
    if (ok.nextElementSibling?.id !== "e-weiter") ok.insertAdjacentHTML("afterend", nachtragKnopf(rest));
    ok.nextElementSibling.onclick = gesperrt(async () => { if (await speichern()) nachtragWeiter(datum, rest); });
  });
}
// Auswahl „Weitere Arten“ des Tages z: die eingeschalteten Arten und die schon gewählte; Familientag nur, wenn aktiv, Freizeitausgleich nicht an freien Tagen.
function tagArtOptionen(z) {
  return Object.entries(ARTEN).filter(([k]) => (artAn(k) || z.art === k) && (k !== "familientag" || z.art === "familientag" || window.famAktiv) && (k !== "freizeit" || z.art === "freizeit" || !z.frei)).map(([k, v]) => `<option value="${k}" ${z.art === k ? "selected" : ""}>${v}</option>`).join("");
}
// HTML des Tagesblatts für den Tag z (Karten „Art des Tages“ und „Zeiten“, Knöpfe), rein aus den Werten, ohne Ereignisse; tagBearbeiten bindet es.
// ziel: die Spalte am Rechner oder null (Blatt, dann mit ‹ › für Vor- und Folgetag); nachtrag: übrige fehlende Tage für „Speichern und weiter“.
function tagFormularHtml(z, datum, ziel, nachtrag) {
  const optArt = tagArtOptionen(z);
  const mehr = mehrOffen(z.art);
  // Im Blatt steht „Tag leeren“ über der Reihe: „Schließen“ liegt dann ganz unten, wo danach „Weiter bearbeiten“ der Rückfrage steht, nicht ihr roter Knopf.
  // In der Spalte am Rechner bleibt er unter der festen Knopfleiste.
  const leeren = `<button type="button" class="leise gef knopf-weg${ziel ? "" : " ueber"}" id="e-leer">${TAG_LEEREN}</button>`;
  const unter = tagblattUnter(z, zeitHeuteIso());
  return `<h3>${z.wt} ${esc(de(datum))}</h3>${unter ? `<p class="blatt-unter">${unter}</p>` : ""}${ziel ? "" : blaetternHtml(datum)}${alterTagHinweis(z) ? `<div class="fehler" role="status">${alterTagHinweis(z)}</div>` : ""}${z.feiertag ? `<div class="hinweis">${esc(z.feiertag)}</div>` : ""}${z.frei ? `<p class="hinweis">Arbeitszeit an diesem freien Tag kommt aufs <b>Freizeitkonto</b>, nicht in die Gleitzeit.</p>` : ""}
    <section class="tb-karte" aria-labelledby="e-art-titel"><h4 id="e-art-titel">Art des Tages</h4>
    ${schnellwahlHtml(mehr)}
    <div id="e-mehr"${mehr ? "" : " hidden"}><label for="e-art">Weitere Arten</label><select id="e-art">${optArt}</select></div>
    <div id="ur-minus-zeile"></div>
    <div id="kd-hinweis" hidden><p class="hinweis">${KD_SATZ}</p>${z.aufgefuellt_min > 0 ? `<p class="hinweis">${KD_AUFGEFUELLT} ${esc(z.aufgefuellt)} Std.</p>` : ""}</div>
    <div id="attest-zeile" data-stil="display:none"><label for="e-attest">Attest abgegeben am <small>(gilt für alle zusammenhängenden Kranktage; Datum löschen entfernt es für die ganze Folge)</small></label><input id="e-attest" type="date" value="${esc(z.attest || "")}"></div>
    <div id="konto-zeile" data-stil="display:none"><label for="e-konto">Konto (Angesparter Urlaub)</label><select id="e-konto"></select></div></section>
    <section class="tb-karte" aria-labelledby="e-zeiten-titel"><h4 id="e-zeiten-titel">Zeiten</h4>
    <details class="auf e-tages" open><summary>Tageserfassung</summary>
    <div class="reihe"><div${ortVersteckt("ho", z.ho)}><label for="e-ho">Stunden HO</label><input id="e-ho" data-zeit="stunden" inputmode="numeric" placeholder="hh:mm" value="${esc(z.ho)}"></div>
    <div${ortVersteckt("dst", z.dst)}><label for="e-dst">Stunden Büro</label><input id="e-dst" data-zeit="stunden" inputmode="numeric" placeholder="hh:mm" value="${esc(z.dst)}"></div></div></details>
    <details class="auf" id="e-einzel" ${z.kommen || z.eintraege?.length ? "open" : ""}><summary>Einzelerfassung</summary>
      <div id="e-klassisch">${einOrt() ? festerOrt("e-ort") : `<label id="e-ort-titel">Wo?</label>${segHtml([["ho", "Homeoffice"], ["dst", "Büro"], ["beides", "Beides"]], z.ho && z.dst ? "beides" : z.dst ? "dst" : "ho", {id: "e-ort", beschriftet: "e-ort-titel"})}`}
      <div id="e-bloecke" data-stil="display:none"><div class="reihe"><div><label for="e-hv">Homeoffice von</label><input id="e-hv" data-zeit="uhr" inputmode="numeric" placeholder="07:30"></div><div><label for="e-hb">Homeoffice bis</label><input id="e-hb" data-zeit="uhr" inputmode="numeric" placeholder="11:00"></div></div>
      <div class="reihe"><div><label for="e-dv">Büro von</label><input id="e-dv" data-zeit="uhr" inputmode="numeric" placeholder="12:00"></div><div><label for="e-db">Büro bis</label><input id="e-db" data-zeit="uhr" inputmode="numeric" placeholder="16:00"></div></div></div>
      <div class="reihe"><div class="e-kg-feld"><label for="e-kommen">Kommen</label><input id="e-kommen" data-zeit="uhr" inputmode="numeric" placeholder="07:30" value="${esc(z.kommen || "")}"></div><div class="e-kg-feld"><label for="e-gehen">Gehen</label><input id="e-gehen" data-zeit="uhr" inputmode="numeric" placeholder="16:00" value="${esc(z.gehen || "")}"></div>
      <div><label for="e-pause">Pause</label><input id="e-pause" data-zeit="dauer" inputmode="numeric" placeholder="hh:mm" value="${esc(z.kommen ? z.pause_gebucht ?? z.pause : "")}" data-eigen="${z.kommen && minuten(z.pause_gebucht ?? z.pause) !== pauseAuto(minuten(z.gehen) - minuten(z.kommen)) ? 1 : ""}"></div></div></div>
      <div id="e-liste"></div><button type="button" class="leise" id="e-plus">+ Block</button>
      <div id="e-kg" class="hinweis">Die Pause wird nach der Pausenregel vorbelegt (${pausenText()}, unter ${esc(weg("einstellungen", "arbeitszeit"))} einstellbar) und lässt sich ändern.</div></details>
    ${befreitZeileHtml(z)}
    <div id="frei-zeile"${freigabeNoetig(datum, z.ist_min || 0, z.freigabe) ? "" : " hidden"}><div class="zeile"><span>${freigabeText(datum)}<br><small>sonst verfällt Arbeitszeit über der Tagesgrenze als Kappzeit</small></span><input type="checkbox" id="e-frei" ${z.freigabe ? "checked" : ""} aria-label="${freigabeText(datum)}"></div></div>
    <label for="e-notiz">Notiz</label><input id="e-notiz" value="${esc(z.notiz)}" maxlength="${NOTIZ_MAX}"></section>
    <div id="e-fehler"></div>
    ${ziel ? "" : leeren}<div class="knoepfe"><button class="prim" id="e-ok">Speichern</button>${nachtragKnopf(nachtrag)}<button id="e-zu">${ziel ? ZEIT_VERWERFEN_JA : TAG_SCHLIESSEN}</button></div>${ziel ? leeren : ""}`;
}
// Leert Kommen, Gehen, Pause und die zwei Blöcke von „Beides“ samt Pausen-Merkern; eine Liste für „+ Block“ (blockAn) und Krank (uhrLeeren).
function uhrFelderLeeren($) {
  ["#e-kommen", "#e-gehen", "#e-pause", "#e-hv", "#e-hb", "#e-dv", "#e-db"].forEach(id => { $(id).value = ""; });
  $("#e-pause").dataset.eigen = $("#e-pause").dataset.regel = "";
}
// Blockliste der Einzelerfassung (Wunsch vom 24.11.2026): an einem Tag mit mehreren Einträgen gleich offen, sonst nach „+ Block“; dann gilt sie statt
// Kommen–Gehen oben. $ und w: Feldzugriff und Wurzel des Formulars, kg: neu rechnen, geaendert: merkt Spalte und Blatt als geändert.
// Rückgabe: aktiv() (gilt die Liste gerade), hinweis, zeigen, an und daten (für PUT /tag); bindet dazu „+ Block“.
function blocklisteBinden($, w, datum, kg, geaendert) {
  let blockModus = false;
  // Alle Zeilen der Liste (auch leere, zum Neuzeichnen) bzw. nur die ausgefüllten (Rechnen, Speichern); Zeiten wie die übrigen Felder normalisiert.
  const blockZeilen = () => [...w.querySelectorAll(".e-block")].map(blockLesen);
  const bloeckeVoll = () => blockZeilen().filter(b => b.kommen || b.gehen || b.dauer);
  // Hinweis unter der Liste: Arbeitszeit und Pause wie der Dienst sie rechnet, oder der Fehler; die Stunden HO und Büro folgen den Blöcken.
  const blockHinweis = () => {
    const l = bloeckeVoll(), r = l.length ? bloeckeRechnen(l, datum, $("#e-frei").checked) : null;
    if (!r) {   // ohne ausgefüllte Zeile folgen die gesperrten Stunden der leeren Liste, sonst bliebe ein gelöschter Block als Stunden ohne Uhrzeit stehen
      $("#e-ho").value = $("#e-dst").value = "";
      $("#e-kg").textContent = "Trag je Block Kommen und Gehen ein. Die Lücke zwischen den Blöcken ist keine Pause."; return;
    }
    if (r.fehler) { $("#e-kg").innerHTML = meldung(r.fehler); return; }
    $("#e-ho").value = r.hoMin ? hhmm(r.hoMin) : ""; $("#e-dst").value = r.dstMin ? hhmm(r.dstMin) : "";
    $("#e-kg").textContent = `Arbeitszeit ${zeitText(r.hoMin + r.dstMin)} Std. in ${l.length} ${l.length === 1 ? "Block" : "Blöcken"}, Pause ${zeitText(r.pause)} (Lücken zählen an)${r.kapp ? `, Kappzeit ${zeitText(r.kapp)} Std.` : ""}`;
  };
  // Zeichnet die Liste neu und bindet ihre Felder; ohne Zeile gilt wieder Kommen–Gehen oben (leer, die Stunden ebenso).
  const blockZeigen = liste => {
    blockModus = liste.length > 0;
    $("#e-liste").innerHTML = liste.map((b, i) => blockZeileHtml(b, i)).join("");
    if (!blockModus) { $("#e-ho").value = $("#e-dst").value = ""; }
    $("#e-liste").querySelectorAll("input").forEach(e => e.onblur = kg);
    $("#e-liste").querySelectorAll("select").forEach(e => e.onchange = kg);
    $("#e-liste").querySelectorAll("[data-weg]").forEach(b => b.onclick = () => {
      const l = blockZeilen(); l.splice(+b.dataset.weg, 1); blockZeigen(l); geaendert();
      (w.querySelector(".e-block input") || $("#e-plus")).focus();
    });
    kg();
  };
  // Kommen–Gehen oben als Blöcke (bei „Beides“ die zwei Blöcke, ohne Kommen die Stunden als Blöcke ohne Uhrzeit); danach sind die Felder oben leer,
  // damit nach dem Löschen aller Blöcke nichts Altes bleibt.
  const blockAn = () => {
    const ort = artWert("e-ort"), oben = ort === "beides"
      ? [["ho", "#e-hv", "#e-hb"], ["dst", "#e-dv", "#e-db"]].map(([art, v, b]) => ({art, kommen: zeitNorm($(v).value), gehen: zeitNorm($(b).value), pause: ""})).filter(b => b.kommen)
      : $("#e-kommen").value ? [{art: ort, kommen: zeitNorm($("#e-kommen").value), gehen: zeitNorm($("#e-gehen").value), pause: $("#e-pause").dataset.eigen ? dauerNorm($("#e-pause").value) : ""}]
      : [["ho", "#e-ho"], ["dst", "#e-dst"]].map(([art, id]) => ({art, dauer: stundenNorm($(id).value)})).filter(b => minuten(b.dauer) > 0);
    uhrFelderLeeren($);
    return oben;
  };
  $("#e-plus").onclick = () => {
    const l = blockModus ? blockZeilen() : blockAn();
    blockZeigen([...l, {art: l.length ? l[l.length - 1].art : einOrt() || "ho", kommen: "", gehen: "", pause: ""}]);
    w.querySelector(`#e-b${l.length}-kommen`).focus(); geaendert();
  };
  // Angaben der Liste für PUT /tag: ein Block mit Uhrzeit wie bisher als Kommen–Gehen mit Ort, mehrere oder einer ohne Uhrzeit als „eintraege“; ohne Liste nichts.
  const blockDaten = () => {
    if (!blockModus) return {};
    const liste = bloeckeVoll(), [b] = liste;
    return liste.length > 1 || b?.dauer ? {eintraege: liste} : b ? {kommen: b.kommen, gehen: b.gehen, pause: b.pause, ort: b.art} : {kommen: "", gehen: "", pause: ""};
  };
  return {aktiv: () => blockModus, hinweis: blockHinweis, zeigen: blockZeigen, an: blockAn, daten: blockDaten};
}
// Lädt die Spalte am Rechner neu, wenn sie sichtbar ist und nichts Ungesichertes enthält (nach Kommen/Gehen/Pause). Mit Eingabe bleibt sie stehen;
// „Speichern“ fragt dann über die Stand-Prüfung nach.
async function tagSpalteAuffrischen() {
  const s = document.querySelector("#tag-daneben");
  if (zeitDaneben() && s && !s.hidden && !s.dataset.geaendert) await tagBearbeiten(s.dataset.d);
}
// Blatt zum Eintragen und Ändern eines Tages (Entscheidung 26.11.2026) mit zwei Karten: „Art des Tages“ (Knöpfe Homeoffice, Büro, Krank und „Mehr“ mit dem
// Auswahlfeld aller Arten, dazu Attest, Konto und Hinweis je Art) und „Zeiten“ (Tageserfassung mit den Stunden, Einzelerfassung mit Kommen–Gehen–Pause und Blöcken,
// Freigabe über der Tagesgrenze nur bei Bedarf, Anmerkung). Ein Knopf belegt nur vor; gespeichert wird mit PUT /tag erst über „Speichern“, danach steht die
// Rückgängig-Leiste da. Fehler erscheinen im Blatt, die Eingaben bleiben. Am Rechner steht das Formular im Bereich Zeit rechts daneben (#tag-daneben) statt im
// Blatt: Speichern schließt dann nichts, „Änderungen verwerfen“ setzt nach Rückfrage auf den gespeicherten Stand zurück, die erste Änderung merkt die Spalte als geändert.
// Im Blatt fragt Schließen (Knopf, Esc, Tipp daneben, Zurück) nach der ersten Änderung dieselbe Rückfrage (blattWachen).
// neu („+ neuer Eintrag“, Auftrag 29.11.2026): an einem Tag mit Zeit steht gleich ein leerer Block in der Einzelerfassung, wie nach „+ Block“.
// nachtrag: übrige fehlende Tage (nachtragNehmen), dann steht „Speichern und weiter“ (zum nächsten fehlenden Tag) bei „Speichern“; ohne sie holt
// das Blatt (und die Spalte) die Liste selbst vom Dienst (nachtragLaden) und reicht den Knopf nach, ohne auf sie zu warten.
async function tagBearbeiten(datum, neu, nachtrag = []) {
  const ziel = zeitDaneben() ? document.querySelector("#tag-daneben") : null, w = ziel || document.querySelector("#blatt-inh");
  const restLaden = nachtrag.length ? Promise.resolve(nachtrag) : nachtragLaden(datum);
  if (!ziel && document.querySelector("#tag-daneben")?.dataset.geparkt) zeitDanebenZu();   // das Blatt ersetzt eine am Handy geparkte Spalte, sonst käme deren älterer Stand am Rechner zurück
  const $ = s => w.querySelector(s);                     // alle Feldzugriffe über die Wurzel des Formulars: Spalte und Blatt stören sich nie
  // Der Tag kommt aus der zuletzt gezeigten Monats- oder Wochenseite. Kennt die ihn nicht (Aufruf vom Live-Stand, anderer Monat, andere Woche),
  // wird sein Monat geholt: sonst öffnete sich nichts oder ein leeres Formular über einem Tag, der schon Einträge hat.
  let z = SEITEN_MIT_TAGEN.includes(document.body.dataset.seite) ? ((window.monatDaten || {}).tage || []).find(x => x.datum === datum) : null;   // andere Seiten (Start …) lassen window.monatDaten alt
  if (!z) {
    try { const m = await api("GET", `/monat/${+datum.slice(0, 4)}/${+datum.slice(5, 7)}`); window.famAktiv = m.familientage_aktiv; z = m.tage.find(x => x.datum === datum); }
    catch (e) { toastFehler(e.message); return; }
  }
  z = z || {datum, tag: +datum.slice(8), wt: "", ho: "", dst: "", art: "", notiz: "", konto: 0, feiertag: "", soll_zeit: "", tagessoll_zeit: ""};
  achseMerken(z);                                       // Vorschau am Tag einer Zeitumstellung auf der Achse des Dienstes
  zeigenIn(tagFormularHtml(z, datum, ziel, nachtrag));
  // Schreibt das Formular in die Spalte (eine Karte neben der Ansicht, ohne Blatt) oder ins Blatt.
  function zeigenIn(html) {
    if (!ziel) { blatt(html); blattWachen(() => zeitVerwerfenFrage(datum)); return; }
    ziel.innerHTML = `<div class="card">${html}</div>`; beschriften(ziel); ziel.hidden = false;
    spalteLeiste ||= new ResizeObserver(spalteLeisteMessen); spalteLeiste.disconnect(); { const leiste = ziel.querySelector(".card > .knoepfe"); if (leiste) spalteLeiste.observe(leiste); }
    ziel.dataset.d = datum; delete ziel.dataset.geaendert;
    zeitDatum = datum; zeitMarkieren();                  // auch „Heute eintragen“: gemeinsames Datum und Markierung folgen der Spalte
    ziel.oninput = () => { ziel.dataset.geaendert = 1; };
  }
  // Zeigt je nach Art die Zeile für das Konto (Angesparter Urlaub) oder das Attest; die Konten werden erst bei Bedarf geladen.
  async function kontoZeigen() {
    const an = $("#e-art").value === "angespart";
    $("#konto-zeile").style.display = an ? "" : "none";
    $("#attest-zeile").style.display = KRANK_ARTEN.includes($("#e-art").value) ? "" : "none";
    $("#kd-hinweis").hidden = $("#e-art").value !== "krank_dienst";
    $("#befreit-zeile").hidden = !ART_MIT_ZEIT.includes($("#e-art").value);   // stundenweise Dienstbefreiung nur an einem Tag mit Arbeitszeit
    urlaubMinusZeigen();
    if (!an || $("#e-konto").dataset.geladen) return;
    let u; try { u = await api("GET", `/urlaub/${datum.slice(0, 4)}`); } catch (e) { toastFehler(e.message); return; }   // ohne await aufgerufen: sonst unbehandelt
    $("#e-konto").dataset.geladen = 1;
    $("#e-konto").innerHTML = `<option value="0">ältestes zuerst</option>` + u.konten.filter(k => k.nutzbar && (k.rest >= 1 || k.herkunft === z.konto))
      .map(k => `<option value="${k.herkunft}" ${k.herkunft === z.konto ? "selected" : ""}>aus ${k.herkunft}: ${komma(k.rest)} frei</option>`).join("");
  }
  let restNachher = null;
  // Hinweis „Im Minus“ wie auf der Seite Urlaub, wenn dieser Urlaubstag den Erholungsurlaub des Jahres unter 0 bringt (keine Sperre, Vorgriff geht).
  // Der Rest wird einmal geladen; ist der Tag schon Urlaub, steckt er schon darin. Ohne Antwort bleibt der Hinweis weg (er ist nur eine Hilfe).
  async function urlaubMinusZeigen() {
    const zeile = $("#ur-minus-zeile");
    if ($("#e-art").value !== "urlaub") { zeile.innerHTML = ""; return; }
    try { if (restNachher === null) restNachher = Number((await api("GET", `/urlaub/${datum.slice(0, 4)}`)).rest) - (z.art === "urlaub" ? 0 : 1); }
    catch { return; }
    if ($("#e-art").value === "urlaub") zeile.innerHTML = minusHinweis({rest: restNachher});
  }
  // Zuletzt gewählter Ort (Knopf Homeoffice oder Büro), zu Beginn der Ort eines Tages nur mit Homeoffice oder nur mit Büro; markiert mit der Art den Knopf.
  let ortWahl = z.art ? "" : z.ho && !z.dst ? "ho" : z.dst && !z.ho ? "dst" : "";
  const knopfWahlZeigen = () => { const g = schnellGewaehlt($("#e-art").value, ortWahl); w.querySelectorAll("[data-schnell]:not([data-schnell=mehr])").forEach(b => b.setAttribute("aria-pressed", b.dataset.schnell === g)); };
  // Eine ganztägige Art im Auswahlfeld leert Stunden und Uhrzeiten wie Krank: sonst blieben Stunden eines vorigen Tipps auf Homeoffice oder Büro stehen.
  $("#e-art").onchange = () => {
    if (!ART_MIT_ZEIT.includes($("#e-art").value)) { uhrLeeren(); $("#e-ho").value = ""; $("#e-dst").value = ""; $("#e-befreit").value = ""; kg(); }
    kontoZeigen(); knopfWahlZeigen();
  };
  kontoZeigen(); knopfWahlZeigen();
  $("#e-zu").onclick = async () => { if (!ziel) blattZu(); else if (await zeitVerwerfenOk()) await tagBearbeiten(datum); };   // die Spalte fragt vor dem Zurücksetzen
  artBinden("e-ort");
  // Mit Kommen und Gehen rechnet die App die Arbeitszeit (Gehen − Kommen − Pause) und trägt sie bei HO bzw. Büro ein; bei „Beides“ ist „Stunden HO“ der HO-Anteil.
  // „Beides“: Homeoffice und Büro mit eigenen Zeiten. Kommen = früherer Beginn, Gehen = späteres Ende, die Lücke dazwischen ist Pause.
  // Verlangt die Pausenregel mehr als die Lücke, geht der Rest vom späteren Block ab. Gespeichert werden Kommen, Gehen, Pause und der HO-Anteil.
  const bloecke = () => {
    const w = id => zeitNorm($(id).value), hv = w("#e-hv"), hb = w("#e-hb"), dv = w("#e-dv"), db = w("#e-db");
    if (!(hv && hb && dv && db)) return null;
    const eigen = !!$("#e-pause").dataset.eigen, pause = dauerNorm($("#e-pause").value); if (eigen && !blockPauseLesbar(pause)) return {fehler: BLOCK_PAUSE_FEHLER_FORM, eigen};
    return {...beidesRechnen([minuten(hv), minuten(hb)], [minuten(dv), minuten(db)], eigen ? minuten(pause) : null, datum, $("#e-frei").checked), eigen};
  };
  // Blendet den Haken der Freigabe (freigabeText) ein, sobald die Stunden HO und Büro die Grenze erreichen (freigabeNoetig). Einmal sichtbar bleibt er,
  // damit er beim Abwählen nicht unter dem Finger verschwindet.
  const freiPruefen = () => { if (freigabeNoetig(datum, minuten(stundenNorm($("#e-ho").value)) + minuten(stundenNorm($("#e-dst").value)), $("#e-frei").checked)) $("#frei-zeile").hidden = false; };
  // Rechnet neu (kgRechnen) und führt danach den Haken der Freigabe nach.
  const kg = () => { kgRechnen(); freiPruefen(); };
  // Markiert „Gehen“ als fehlerhaft (aria-invalid, beschrieben vom Hinweis #e-kg, WCAG 3.3.1) bzw. hebt es wieder auf.
  const gehenUngueltig = an => {
    const g = $("#e-gehen");
    if (an) { g.setAttribute("aria-invalid", "true"); g.setAttribute("aria-describedby", "e-kg"); return; }
    g.removeAttribute("aria-invalid");
    if (g.getAttribute("aria-describedby") === "e-kg") g.removeAttribute("aria-describedby");
  };
  // Rechnet aus Kommen, Gehen und Pause (bei „Beides“ aus den beiden Blöcken) die Arbeitszeit und füllt Felder und Hinweis.
  const kgRechnen = () => {
    gehenUngueltig(false);
    $("#e-klassisch").hidden = blockliste.aktiv();
    $("#e-ho").readOnly = $("#e-dst").readOnly = blockliste.aktiv();          // mit Blockliste rechnet die App die Stunden
    if (blockliste.aktiv()) { blockliste.hinweis(); return; }
    const mitBloecken = artWert("e-ort") === "beides";
    $("#e-bloecke").style.display = mitBloecken ? "" : "none";
    w.querySelectorAll(".e-kg-feld").forEach(e => e.style.display = mitBloecken ? "none" : "");
    if (mitBloecken) {
      const b = bloecke();
      if (!b) { $("#e-kg").textContent = "Trag die Zeiten im Homeoffice und im Büro ein. Die Lücke dazwischen zählt als Pause."; return; }
      if (b.fehler) { $("#e-kg").innerHTML = meldung(b.fehler); return; }
      $("#e-kommen").value = b.kommen; $("#e-gehen").value = b.gehen;
      if (!b.eigen) $("#e-pause").value = $("#e-pause").dataset.regel = hhmm(b.pause);
      $("#e-ho").value = hhmm(b.hoMin); $("#e-dst").value = hhmm(b.dstMin);
      $("#e-kg").textContent = `Arbeitszeit ${zeitText(b.hoMin + b.dstMin)} Std. (HO ${zeitText(b.hoMin)}, Büro ${zeitText(b.dstMin)}), ${b.kommen}–${b.gehen}, Pause ${zeitText(b.pause)} ${b.eigen ? "(selbst eingetragen)" : "(Lücke und Pausenregel)"}${b.kapp ? `, Kappzeit ${zeitText(b.kapp)} Std.` : ""}`;
      return;
    }
    const k = $("#e-kommen").value, g = $("#e-gehen").value;
    if (!k || !g) return;
    const block = {k: minuten(zeitNorm(k)), g: minuten(zeitNorm(g)), p: $("#e-pause").dataset.eigen ? handEintrag(dauerNorm($("#e-pause").value)) : 0};
    const spanne = block.g - block.k, eigen = !!$("#e-pause").dataset.eigen, ort = artWert("e-ort");
    const {kapp, pause} = spanne > 0 && block.p < spanne ? tagRechnen([block], 0, datum, $("#e-frei").checked) : {kapp: 0, pause: Math.max(0, block.p)}, arbeit = spanne > 0 ? block.m : 0;
    if (!eigen && spanne > 0) $("#e-pause").value = $("#e-pause").dataset.regel = hhmm(pause);
    if (spanne <= 0 || block.p >= spanne) { gehenUngueltig(true); $("#e-kg").innerHTML = meldung("„Gehen“ muss nach „Kommen“ liegen, und die Pause muss kürzer sein als die Zeit dazwischen (nach Mitternacht zum Beispiel 26:00)."); return; }
    if (ort === "ho") { $("#e-ho").value = hhmm(arbeit); $("#e-dst").value = ""; }
    else if (ort === "dst") { $("#e-dst").value = hhmm(arbeit); $("#e-ho").value = ""; }
    else $("#e-dst").value = hhmm(Math.max(0, arbeit - minuten(stundenNorm($("#e-ho").value))));
    $("#e-kg").textContent = `Arbeitszeit ${zeitText(arbeit)} Std., Pause ${zeitText(pause)} ${block.p === PAUSE_AUS ? "(selbst eingetragen: keine Pflichtpause)" : eigen ? "(selbst eingetragen, mindestens nach Pausenregel)" : "(nach Pausenregel)"}${kapp ? `, Kappzeit ${zeitText(kapp)} Std.` : ""}${ort === "beides" ? " · „Stunden HO“ ist der HO-Anteil, der Rest zählt als Büro" : ""}`;
  };
  ["#e-kommen", "#e-gehen"].forEach(id => $(id).onblur = kg);     // hh:mm schreibt feldNormieren (anlauf.js) schon davor
  $("#e-pause").onblur = e => { e.target.dataset.eigen = pauseVonHand(e.target) ? 1 : ""; kg(); };     // leeren: wieder nach Regel
  $("#e-ho").addEventListener("blur", kg);
  $("#e-dst").addEventListener("blur", freiPruefen);
  $("#e-frei").addEventListener("change", kg);
  ["#e-hv", "#e-hb", "#e-dv", "#e-db"].forEach(id => $(id).onblur = kg);
  w.querySelectorAll("#e-ort button").forEach(b => b.addEventListener("click", kg));
  const geaendert = () => w.oninput?.();                // auch Änderungen ohne Eingabe-Ereignis (Knöpfe, Blöcke) merken Spalte und Blatt
  const blockliste = blocklisteBinden($, w, datum, kg, geaendert);
  // Liste gleich offen mit mehreren Einträgen, davon einer mit Uhrzeit (nur Stunden ohne Uhrzeit bleiben in den Feldern „Stunden“ oben)
  if ((z.eintraege?.length || 0) > 1 && z.eintraege.some(e => e.kommen)) { blockliste.an(); blockliste.zeigen(bloeckeAusTag(z)); } else kg();
  if (neu && (z.ho || z.dst)) { $("#e-einzel").open = true; $("#e-plus").click(); if (ziel) delete ziel.dataset.geaendert; else blattWache = null; }   // der leere Block ist weder im Blatt noch in der Spalte eine Änderung
  // Speichert den Tag, schließt das Blatt, bietet Rückgängig an (text: Meldung der Leiste), zeichnet neu und setzt den Fokus zurück auf den Tag.
  // knopf: der sendende Knopf, an dem eine Meldung ohne Feld hängt (formFehler). Rückgabe true, wenn gespeichert; bei einem Fehler bleiben Blatt und Eingaben.
  const senden = async (daten, text = "Gespeichert.", knopf = $("#e-ok"), korb = false) => {
    const seite = location.hash;                                           // wer währenddessen die Seite wechselt, bekommt dort keine Spalte und kein Blatt
    try {
      const r = await tagPut(datum, daten, z); if (!ziel) blattZuOhneFrage();
      rueckgaengigZeigen(r, text, korb) || toast(text); await zeigen();
      if (ziel && location.hash === seite) await tagBearbeiten(datum);   // die Spalte zeigt den gespeicherten Stand
      const tag = [...document.querySelectorAll(`#inhalt [data-d="${datum}"]`)].find(e => e.offsetParent);
      tag?.focus({preventScroll: true}); rueckFreiRollen(tag, document.querySelector("#tag-knoepfe"));   // Tastatur und Screenreader bleiben beim Tag, die Leiste verdeckt weder ihn noch seine Knöpfe
      vorBeginnFragen(r, datum);
      return true;
    } catch (e) { fehlerZeigen(e.message); formFehler($("#e-fehler"), e.message, {felder: TAG_FEHLER_FELD, zeitfelder: TAG_ZEITFELDER, knopf}); }
  };
  // Öffnet vor der Meldung den Aufklapper (und die Zeile der Freigabe), in dem das genannte Feld steht, damit es sichtbar ist.
  const fehlerZeigen = text => {
    const f = $((TAG_FEHLER_FELD.find(([anfang]) => text.startsWith(anfang)) || [])[1] || "#e-fehler");
    if (f?.closest("details")) f.closest("details").open = true;
    if (f?.closest("#frei-zeile")) $("#frei-zeile").hidden = false;
  };
  // Werte des Formulars für PUT /tag (Zeiten normalisiert; Attest nur bei Krank, Dienstbefreiung nur an einem Tag mit Arbeitszeit).
  const formWerte = () => {
    let art = $("#e-art").value; const attest = $("#e-attest").value;
    if (attest && art === "krank") art = "krank_attest";
    return {ho: stundenNorm($("#e-ho").value), dst: stundenNorm($("#e-dst").value), kommen: zeitNorm($("#e-kommen").value), gehen: zeitNorm($("#e-gehen").value), pause: $("#e-pause").dataset.eigen || (artWert("e-ort") === "beides" && $("#e-kommen").value) ? dauerNorm($("#e-pause").value) : "", ort: artWert("e-ort"), art, notiz: $("#e-notiz").value, konto: +($("#e-konto").value || 0), freigabe: $("#e-frei").checked, attest: KRANK_ARTEN.includes(art) ? attest : "", befreit: ART_MIT_ZEIT.includes(art) ? stundenNorm($("#e-befreit").value) : "", ...blockliste.daten()};
  };
  $("#e-ok").onclick = gesperrt(() => senden(formWerte()));
  if (!ziel) { $("#e-vor").onclick = () => tagBlaettern(datum, -1); $("#e-nach").onclick = () => tagBlaettern(datum, 1); }
  nachtragKnopfNachreichen(restLaden, $("#e-ok"), datum, () => senden(formWerte()));
  $("#e-leer").onclick = gesperrt(() => senden({ho: "", dst: "", art: "", notiz: ""}, "Tag geleert.", $("#e-leer"), true));
  // „Mehr“ klappt nur das Auswahlfeld aller Arten auf und zu; geöffnet steht der Fokus darin.
  const mehrSchalten = () => {
    const auf = $("#e-mehr").hidden;
    $("#e-mehr").hidden = !auf; $('[data-schnell="mehr"]').setAttribute("aria-expanded", auf);
    if (auf) $("#e-art").focus();
  };
  // Leert Kommen, Gehen, Pause, die zwei Blöcke von „Beides“ und die Blockliste (Krank: ganzer Tag ohne Zeiten).
  const uhrLeeren = () => {
    uhrFelderLeeren($);
    if (blockliste.aktiv()) blockliste.zeigen([]);
  };
  // Tipp auf Homeoffice, Büro oder Krank: belegt Art, Ort und Stunden vor (schnellVorbelegung), speichert nichts und merkt die Spalte als geändert.
  const schnellWaehlen = art => {
    if (art === "mehr") { mehrSchalten(); return; }
    const f = {ho: stundenNorm($("#e-ho").value), dst: stundenNorm($("#e-dst").value), uhr: blockliste.aktiv() || !!$("#e-kommen").value};
    const v = schnellVorbelegung(art, f, dauerMinuten(z.tagessoll_zeit) || 0, $("#e-attest").value);   // Tagessoll, nicht Soll fürs Konto (an Urlaub 0), auch vor dem Erfassungsbeginn
    if (v.uhrLeeren) uhrLeeren();
    $("#e-art").value = v.art; $("#e-ho").value = v.ho; $("#e-dst").value = v.dst;
    if (SCHNELL_ORT.includes(art)) { ortWahl = art; if (!(f.ho && f.dst)) w.querySelector(`#e-ort button[data-v="${art}"]`)?.click(); }
    kontoZeigen(); knopfWahlZeigen(); kg(); geaendert();
  };
  w.querySelectorAll("[data-schnell]").forEach(b => b.onclick = () => schnellWaehlen(b.dataset.schnell));
}
// Zeile „Kappzeit 0:30 (über 10:00 Std.)“ der Karte des Tages (Auftrag vom 25.11.2026; Felder aus stempel.mit_eintraegen), leer ohne Kappzeit.
const kappzeitZeile = t => t.kappzeit_min > 0 ? wertZeile("Kappzeit", `${esc(t.kappzeit)} <small>(${esc(t.kappzeit_grund)})</small>`, "", "zeile gr", "tag-kappzeit") : "";
const BEFREIT_GEKAPPT = "Sie zählt nur bis zum Tagessoll.";   // U19: Kappung auf Tagessoll minus Arbeit (regeln.befreit_min)
// Zeile zur stundenweisen Dienstbefreiung unter der Kachel: gekappt (bericht._zeile befreit_gekappt) mit gezählt und eingetragen, sonst „davon …“.
function befreitHinweis(t) {
  if (t.befreit_gekappt) return `<p class="hinweis">${BEFREIT_NAME} ${zeitText(t.befreit_min)} gezählt, ${zeitText(t.befreit_eingetragen)} eingetragen. ${BEFREIT_GEKAPPT}</p>`;
  return t.befreit_min > 0 ? `<p class="hinweis">davon ${BEFREIT_NAME} ${esc(t.befreit)}</p>` : "";
}
const VOR_ERFASSUNG = "Vor dem Erfassungsbeginn";   // Arbeitstag vor dem Beginn des Kontos (bericht._zeile vor_konto): kein Soll, aber kein freier Tag
// Name der Zeile „… kein Soll“: Feiertag mit Namen, Arbeitstag vor dem Erfassungsbeginn, sonst „Freier Tag“ (auch Wochenende vor dem Beginn).
const ohneSollName = t => t.feiertag ? t.feiertag : t.vor_konto && !t.frei ? VOR_ERFASSUNG : "Freier Tag";
// Kachel eines Tages (Ist, Soll, Saldo; Saldo nur bis heute) mit Titel, z. B. „Heute“ oder „Montag“ (Seite Tag); ohne Tag leer.
function tagKarteHtml(t, vorz, titel) {
  if (!t) return "";
  const kopf = `<h2>${esc(titel)}</h2>`;
  if (t.soll_min === 0 && t.arbeit_min === 0) return `<div class="card">${kopf}${wertZeile("Ist", zeitText(t.ist_min || 0))}
    ${wertZeile(esc(ohneSollName(t)), t.freizeit ? `<span class="saldo ${vorz(t.freizeit_min)}">Freizeit ${t.freizeit}</span>` : "kein Soll")}${kappzeitZeile(t)}</div>`;
  const saldo = t.ist_soll_min - t.arbeit_min;                 // Ist mit Auffüllung bei „Krank im Dienst“ (zählt für Soll und Ist, U3a); ein Tag nach heute zählt im Kern noch nicht zum Saldo
  // Ist, Soll und Saldo als drei Zahlen in einer Reihe (Plan 09.12.2026, D18); die Zeilen darunter (Art, Kappzeit, Hinweise) bleiben Zeilen
  const zahl = (name, wert, klasse = "") => wertZeile(name, wert, klasse, "zahl");
  return `<div class="card">${kopf}<div class="tag-zahlen">${zahl("Ist", zeitText(t.ist_soll_min))}${zahl("Soll", zeitText(t.arbeit_min))}${t.zukunft ? "" : zahl("Saldo", zeitText(saldo, true), `saldo ${vorz(saldo)}`)}</div>
    ${t.aufgefuellt_min > 0 ? `<p class="hinweis">davon ${KD_AUFGEFUELLT} ${esc(t.aufgefuellt)}</p>` : ""}
    ${befreitHinweis(t)}
    ${kappzeitZeile(t)}
    ${t.art ? wertZeile("Art", ARTEN[t.art]) : ""}</div>`;
}
// ---- Laufende Stempeluhr auf der Seite Tag (Wunsch vom 23.11.2026): nur heute, mit denselben Minuten wie die Kacheln des Live-Stands (laufendeMinuten)
let tagLiveStand = null;                                             // {t, titel, einzeln} des zuletzt gezeichneten Tages, für den Sekundentakt
// Tag mit m laufenden Minuten dazu: Ist und Ist fürs Soll wachsen, den Saldo rechnet tagKarteHtml daraus (keine eigene Rechnung).
const tagMitLaufend = (t, m) => m > 0 ? {...t, ist_min: (t.ist_min || 0) + m, ist_soll_min: (t.ist_soll_min || 0) + m} : t;
// Zeile der laufenden Uhr unter den Einträgen des Tages, z. B. „HO seit 17:36 · läuft“, mit Punkt wie im Band; m: Minuten bisher.
// Ein Knopf zur Stempeluhr, kein Tag (ohne data-d): bearbeiten lässt sie sich erst nach „Gehen“. Kein aria-live: der Wert ändert sich jede Minute.
function laufendZeileHtml(m) {
  return `<button type="button" class="tag laufend"${md("stempel")} ${kl("stempelBlatt")}><span class="dat"><i aria-hidden="true"></i></span>
    <span class="mitte"><span class="zeiten"><span class="chip ${stempelDaten.art === "ho" ? "ho" : "ds"}">${stempelOrt()} seit ${esc(stempelDaten.start_text)}</span></span>
    <span class="info">läuft<span class="sr">, Stempeluhr öffnen</span></span></span><span class="ist">${zeitText(m)}</span></button>`;
}
// Karte und Zeile der laufenden Uhr zum Tag t (aus GET /woche) mit Titel: heute bei laufender Uhr mit der laufenden Zeit, sonst wie gebucht und ohne Zeile
// (auch, wenn die Uhr seit einem früheren Tag läuft: ihre Zeit gehört zu jenem Tag). einzeln: die Einträge stehen einzeln da (Seite Tag) und tragen
// schon, was die Lücke ihnen an Pflichtpause zurückgibt (laufend_ausgleich_min). Rückgabe {karte, zeile} als HTML.
function tagLaufendHtml(t, titel, einzeln = false) {
  const laeuft = !!t && t.datum === zeitHeuteIso() && stempelHeute(), m = laeuft ? laufendeMinuten() : 0;
  // m enthält den Ausgleich; neben einzelnen Einträgen zeigt die Zeile „läuft“ nur den laufenden Block (sonst doppelt), neben der Tageszeile alles
  return {karte: tagKarteHtml(tagMitLaufend(t, m), saldoKlasse, titel), zeile: laeuft ? laufendZeileHtml(Math.max(0, m - (einzeln && t.laufend_ausgleich_min || 0))) : ""};
}
// Bringt Karte und Zeile der Seite Tag (auf der Woche nur die Zeile unter heute, Auftrag 29.11.2026) auf den Stand der Uhr (nach dem Zeichnen,
// im Sekundentakt, nach Kommen und Gehen). Geschrieben wird nur, wenn sich das HTML ändert, also höchstens einmal je Minute: Screenreader und
// Fokus bleiben sonst in Ruhe. Auf anderen Seiten nichts.
function tagLaufend() {
  const k = $("#tag-karte"), z = $("#tag-laufend");
  if (!z || !tagLiveStand) return;
  const {karte, zeile} = tagLaufendHtml(tagLiveStand.t, tagLiveStand.titel, tagLiveStand.einzeln);
  if (zeile) $("#inhalt .zeit-leer")?.remove();   // Kommen auf dieser Seite: der Tag ist nicht mehr leer (zeitLeerHtml)
  if (zeile) $("#inhalt .tag.heute .leer-tag")?.remove();   // ebenso der Satz in der Zeile von heute (Uhr erst nach dem Zeichnen da, tagLeerHtml)
  if (k && k.zuletzt !== karte) { k.innerHTML = karte; k.zuletzt = karte; }
  if (z.zuletzt !== zeile) {
    const a = document.activeElement, fokus = !!a && !!a.closest("#tag-laufend");   // der Knopf wird ersetzt: Fokus von Tastatur oder Screenreader mitnehmen, nicht nach body fallen lassen
    z.innerHTML = zeile; z.zuletzt = zeile;
    const knopf = fokus && z.querySelector(".laufend");
    if (knopf) knopf.focus({preventScroll: true});
  }
}
const PROZENT_VOLL = 100;                                            // Balken voll (wie woche.PROZENT im Kern)
// Etikett am Strich „Soll bis heute“ (D19): kurz an der Marke, keine eigene Zeile (die entfiel am 26.11.2026); ab der Mitte nach links, damit es im Balken bleibt
const WZ_ETIKETT = "Soll", PROZENT_HALB = 50;
// Wochenziel aus GET /api/woche (woche.wochenziel_balken im Kern): Balken Ist von Soll der ganzen Woche, in der laufenden Woche mit Marke
// „Soll bis heute“; den Wert dazu nennt nur der Text für den Screenreader (Zeile darunter seit 26.11.2026 weg). Ohne Soll in der Woche (Elternzeit, Urlaubswoche) nichts.
function wochenzielHtml(z, laufend) {
  if (!z || !(Number(z.soll_min) > 0)) return "";
  const prozent = Math.min(PROZENT_VOLL, Math.max(0, Number(z.prozent) || 0)), marke = Math.min(PROZENT_VOLL, Math.max(0, Number(z.marke) || 0));
  const bisHeute = laufend ? `Soll bis heute ${esc(z.soll_heute)}` : "", text = `${esc(z.ist)} von ${esc(z.soll)}`;
  return `<div class="wz" role="progressbar" aria-label="Ist der Woche" aria-valuemin="0" aria-valuemax="${PROZENT_VOLL}" aria-valuenow="${prozent}" aria-valuetext="${text}, ${prozent} %${bisHeute ? `, ${bisHeute}` : ""}">
      <i data-stil="width:${prozent}%"></i>${bisHeute ? `<b class="wz-marke"${marke > PROZENT_HALB ? " data-rechts" : ""} data-stil="left:${marke}%"><span class="wz-etikett" aria-hidden="true">${WZ_ETIKETT}</span></b>` : ""}</div>
    ${wertZeile(text, `${prozent} %`, "", "zeile klein")}`;
}
// ---- Laufende Stempeluhr in der Karte „Diese Woche“ (Auftrag 29.11.2026): wie auf Tag zählen Ist, Saldo und Balken die Minuten von laufendeMinuten()
// mit (Tagesrechnung des Dienstes mit Pflichtpause und Kappzeit, 0 bei einer Uhr seit einem früheren Tag); nur in der laufenden Woche.
let wocheLiveStand = null;                                           // Antwort von GET /woche der laufenden Woche, für den Sekundentakt; sonst null
// Woche w mit m laufenden Minuten dazu: Ist, Saldo und Balken wachsen um m (wie tagMitLaufend), andere Wochen und m = 0 bleiben, wie sie sind.
// Heute frei oder vor „ab“ zählt nicht (uhrZaehltInWoche, dieselbe Regel wie die Kachel des Live-Stands).
function wocheMitLaufend(w, m) {
  if (!(m > 0) || !w.heute_in_woche || !uhrZaehltInWoche(w.tage)) return w;
  const z = w.wochenziel, ist = z ? z.ist_min + m : 0;
  const ziel = z && {...z, ist_min: ist, ist: zeitText(ist), prozent: Math.min(PROZENT_VOLL, Math.floor(Math.max(0, ist) * PROZENT_VOLL / z.soll_min))};   // abgerundet wie woche._anteil
  return {...w, ist_soll_min: w.ist_soll_min + m, saldo_woche_min: w.saldo_woche_min + m, wochenziel: ziel};
}
// Inhalt der Karte der Woche w: Überschrift, Balken, Ist, Soll der ganzen Woche und Saldo.
function wocheKarteHtml(w) {
  return `<h2>${w.heute_in_woche ? "Diese Woche" : `Woche ${w.kw}`}</h2>${wochenzielHtml(w.wochenziel, w.heute_in_woche)}${wertZeile("Ist", zeitText(w.ist_soll_min))}${wertZeile("Soll der ganzen Woche", zeitText(w.soll_woche_min))}
      ${wertZeile("Saldo der ganzen Woche", zeitText(w.saldo_woche_min, true), `saldo ${saldoKlasse(w.saldo_woche_min)}`)}`;
}
// ---- Tageszeilen der Woche (Plan 09.12.2026, D19): Freie Tage ohne Eintrag am Stück (Sa und So) stehen als eine Zeile „Wochenende“, sonst sieben gleich
// hohe Zeilen, zwei davon leer. Feiertage (mit Namen) und heute bleiben eigene Zeilen; ein Tipp auf die Sammelzeile öffnet ihren ersten Tag.
const WOCHENENDE = "Wochenende", FREIE_TAGE = "Freie Tage", WOCHENENDE_WT = ["Sa", "So"];
const sammelbar = (z, heuteIso) => z.frei && !z.feiertag && z.datum !== heuteIso && !tagHatEintrag(z);
// Eine Zeile für die freien Tage tage (mindestens zwei, am Stück): Spanne der Tage und Wochentage, „Wochenende“ oder „Freie Tage“.
function sammelZeileHtml(tage) {
  const [a, b] = [tage[0], tage.at(-1)], name = tage.every(z => WOCHENENDE_WT.includes(z.wt)) ? WOCHENENDE : FREIE_TAGE;
  return `<div class="tag frei sammel" data-d="${a.datum}" data-bis="${b.datum}" aria-label="${name}, ${a.wt} ${a.tag}. bis ${b.wt} ${b.tag}., frei"><div class="dat"><b>${a.tag}–${b.tag}</b><small>${a.wt}–${b.wt}</small></div>
      <div class="mitte"><div class="zeiten"><span class="sammel-name">${name}</span></div></div><div class="ist"></div></div>`;
}
// Tageszeilen der Woche (tage aus GET /woche) mit der Zeile der laufenden Uhr unter heute (#tag-laufend).
function wocheZeilenHtml(tage, heuteIso) {
  const gruppen = [];
  for (const z of tage) {
    const letzte = gruppen.at(-1);
    if (sammelbar(z, heuteIso) && letzte?.sammel) letzte.tage.push(z); else gruppen.push({sammel: sammelbar(z, heuteIso), tage: [z]});
  }
  return gruppen.map(g => g.sammel && g.tage.length > 1 ? sammelZeileHtml(g.tage)
    : g.tage.map(z => tagZeileHtml(z, heuteIso, saldoKlasse) + (z.datum === heuteIso ? '<div id="tag-laufend"></div>' : "")).join("")).join("");
}
// Bringt die Karte „Diese Woche“ auf den Stand der Uhr (nach dem Zeichnen, im Sekundentakt, nach Kommen und Gehen). Geschrieben wird nur,
// wenn sich das HTML ändert (höchstens einmal je Minute), kein aria-live. Auf anderen Seiten und in anderen Wochen nichts.
function wocheLaufend() {
  const k = $("#woche-karte");
  if (!k || !wocheLiveStand) return;
  const html = wocheKarteHtml(wocheMitLaufend(wocheLiveStand, laufendeMinuten()));
  if (k.zuletzt !== html) { k.innerHTML = html; k.zuletzt = html; }
}
const EINTRAG_ORT = {ho: ["ho", "HO"], dst: ["ds", "Büro"]};
const EINTRAG_OHNE_UHRZEIT = "ohne Uhrzeit";
// Einzelne Einträge des Tages auf der Seite Tag (Wunsch vom 23.11.2026, einzeln änderbar seit 25.11.2026), aus „eintraege“ von GET /woche (auch ein
// einzelner und Stunden ohne Uhrzeit): je Zeile ein Knopf mit Ort, Kommen–Gehen (oder „ohne Uhrzeit“), eigener Pause und Dauer. Ohne data-d (nicht die
// Tageszeile): data-eintrag ist die Nummer, Tippen öffnet nur diesen Eintrag (eintraegeBinden).
function tagEintraegeHtml(t) {
  return (t.eintraege || []).map((e, i) => { const [klasse, ort] = EINTRAG_ORT[e.art] || EINTRAG_ORT.ho, zeit = e.kommen ? `${esc(e.kommen)}–${esc(e.gehen)}` : EINTRAG_OHNE_UHRZEIT;
    return `<button type="button" class="tag einzel" data-eintrag="${i}" aria-label="${ort} ${zeit}, ${esc(e.dauer)}. Ändern oder löschen"><span class="dat"></span><span class="mitte"><span class="zeiten"><span class="chip ${klasse}">${ort} ${zeit}</span></span>${e.pause ? `<span class="info">Pause ${esc(e.pause)}</span>` : ""}</span><span class="ist">${esc(e.dauer)}</span></button>`; }).join("");
}
// Knopf „+ neuer Eintrag“ unter den Einträgen der Seite Tag (Datum d), auch an einem Tag, der schon Zeit hat.
const eintragNeuHtml = d => `<button type="button" class="leise eintrag-neu" ${kl("eintragNeu", d)}>+ neuer Eintrag</button>`;
// „+ neuer Eintrag“ (Auftrag 29.11.2026): dasselbe Formular wie „Bearbeiten“ mit einem leeren Block dazu, kein eigenes Blatt;
// ungesicherte Änderungen der Spalte daneben fragen vorher; danach steht das Formular im Bild (formularFokus).
async function eintragNeu(datum) {
  if (!(await zeitVerwerfenOk())) return;
  await tagBearbeiten(datum, true);
  formularFokus();
}
// Bindet auf der Seite Tag die Einträge an eintragBearbeiten (nach dem Zeichnen, window.nachher); d: Datum der Seite.
function eintraegeBinden(d) {
  document.querySelectorAll("#inhalt [data-eintrag]").forEach(b => b.onclick = () => eintragBearbeiten(d, +b.dataset.eintrag));
}
// Angaben für PUT /tag nach dem Ändern (block) oder Löschen (block null) eines Eintrags auf der Seite Tag: alle Blöcke des Tages
// (bloeckeAusTag, die übrigen mit ihrer Pause) mit dem einen geänderten, dazu Art, Anmerkung, Attest, Konto, Freigabe und Dienstbefreiung des Tages.
// Ohne Block bleiben Stunden und Uhrzeiten leer.
function eintragDaten(z, i, block) {
  const liste = bloeckeAusTag(z);
  liste.splice(i, 1, ...(block ? [block] : []));
  const tag = {art: z.art || "", notiz: z.notiz || "", attest: z.attest || "", konto: z.konto || 0, freigabe: z.freigabe || 0, befreit: z.befreit_eingetragen ? hhmm(z.befreit_eingetragen) : ""};
  return liste.length ? {...tag, eintraege: liste} : {...tag, ho: "", dst: "", kommen: "", gehen: "", pause: ""};
}
const EINTRAG_FEHLER_FELD = [["Block", "#blatt-inh .e-block input"], ["Die Blöcke", "#blatt-inh .e-block input"], ["Mehr als ", "#blatt-inh .e-block input"]];
// Blatt für einen Eintrag der Seite Tag (Wunsch vom 25.11.2026): Ort, Kommen, Gehen und Pause (Stunden ohne Uhrzeit: Ort und Stunden), „Löschen“ in der Zeile;
// Gespeichert wird der ganze Tag mit PUT /tag (eintragDaten), danach die Rückgängig-Leiste; Fehler stehen im Blatt, die Eingaben bleiben.
// Schließen mit ungesicherten Eingaben fragt erst (blattWachen).
// Ein Tag mit Homeoffice und Büro in einem Kommen–Gehen hat keine Einträge: dann öffnet das Formular des ganzen Tages.
async function eintragBearbeiten(datum, i) {
  if (!(await zeitVerwerfenOk())) return;
  const z = ((window.monatDaten || {}).tage || []).find(x => x.datum === datum);
  if (!z) return;
  achseMerken(z);
  if (z.ist_min > 0 && !z.eintraege?.length) return tagBearbeiten(datum);
  const b = bloeckeAusTag(z)[i];
  blatt(`<h3>Eintrag · ${z.wt} ${datum.slice(8)}.${datum.slice(5, 7)}.</h3>${blockZeileHtml(b, 0, "ei")}
    ${"dauer" in b ? "" : `<p class="hinweis" id="ei-pause-hinweis"${b.pause ? " hidden" : ""}>Pause leer: nur die Pflichtpause (${pausenText()}). Die App rechnet sie über den ganzen Tag, Lücken zählen an.</p>`}<div id="ei-fehler"></div>
    <div class="knoepfe"><button class="prim" id="ei-ok">Speichern</button><button id="ei-zu">${TAG_SCHLIESSEN}</button></div>`);
  blattWachen(() => zeitVerwerfenFrage(datum));
  const w = $("#blatt-inh"), zeile = w.querySelector(".e-block"), weg = zeile.querySelector("[data-weg]");
  zeile.querySelectorAll("input").forEach(e => e.onblur = () => {
    if (e.dataset.feld === "pause" && $("#ei-pause-hinweis")) $("#ei-pause-hinweis").hidden = !!e.value;   // der Hinweis gilt nur für eine leere Pause
  });
  const senden = async (block, text, korb = false) => {
    const daten = eintragDaten(z, i, block), fehler = daten.eintraege && bloeckeRechnen(daten.eintraege, datum).fehler;   // wie im Formular: Fehler schon vor dem Senden
    if (fehler) { formFehler($("#ei-fehler"), fehler, {feld: zeile.querySelector("input")}); return; }
    try {
      const r = await tagPut(datum, daten, z); blattZuOhneFrage();
      rueckgaengigZeigen(r, text, korb) || toast(text); await zeigen();
      if (zeitDaneben()) await tagBearbeiten(datum);                       // die Spalte daneben zeigt den gespeicherten Stand
      vorBeginnFragen(r, datum);
    } catch (e) { formFehler($("#ei-fehler"), e.message, {felder: EINTRAG_FEHLER_FELD, zeitfelder: "#blatt-inh .e-block input"}); }
  };
  $("#ei-ok").onclick = gesperrt(() => senden(blockLesen(zeile), "Eintrag gespeichert."));
  weg.onclick = gesperrt(() => senden(null, "Eintrag gelöscht.", true));
  $("#ei-zu").onclick = blattZu;
}
const SEITEN_MIT_TAGEN = ["monat", "woche", "tag"];   // Seiten, die window.monatDaten bei jedem Besuch neu laden
const TAG_GEAENDERT_KENNUNG = "tag_geaendert";
const TAG_GEAENDERT_FRAGE = "Der Tag hat sich geändert\n\nSeit das Blatt offen ist, wurde dieser Tag woanders geändert, zum Beispiel beim Synchronisieren. Speichern ersetzt diese Änderung durch deine Eingabe.\n\nFür den neuen Stand: zurück zum Blatt, es schließen und den Tag neu öffnen.";
const STATUS_SPEICHER_VOLL = 507;              // Antwort der Web-App ohne Server, wenn der Browser nicht dauerhaft speichern kann (mobil/web/kern.js)
const TAG_GEAENDERT_JA = "Meine Eingabe speichern", TAG_GEAENDERT_NEIN = "Zurück zum Blatt";
// Speichert den Tag mit PUT /tag. Der „stand“ des Tages beim Öffnen (z.stand) geht mit; hat der Dienst den Tag inzwischen anders, fragt eine Rückfrage, ob
// die eigene Eingabe ihn ersetzen soll. Ja: nochmal mit dem neuen Stand (ändert er sich wieder, fragt es wieder). Nein: der Fehler geht an den Aufrufer.
// Blatt und Eingaben bleiben in beiden Fällen, bis das Speichern gelungen ist.
async function tagPut(datum, daten, z) {
  let stand = z.stand;
  for (;;) {
    try { return await api("PUT", "/tag", {datum, ...daten, ...(stand ? {stand} : {})}); }
    catch (e) {
      if (e.status === STATUS_SPEICHER_VOLL) z.stand = "";      // der Arbeitsspeicher hat den Tag schon, nur das Festschreiben fehlte: der Stand beim Öffnen gilt nicht mehr, die Wiederholung wäre sonst ein falscher Streit
      if (e.kennung !== TAG_GEAENDERT_KENNUNG || !e.stand || !(await frage(TAG_GEAENDERT_FRAGE, TAG_GEAENDERT_JA, false, null, TAG_GEAENDERT_NEIN, true))) throw e;
      stand = e.stand;
    }
  }
}
const VOR_BEGINN_FRAGE = "Der {tag} liegt vor dem Erfassungsbeginn ({ab}) und zählt nicht.\n\nGespeichert ist er trotzdem. Beginn vorverlegen?";
const VOR_BEGINN_JA = "Zu den Startwerten", VOR_BEGINN_NEIN = "Nicht jetzt";
// Tag vor „Erfassung gültig ab“ gespeichert (Antwort r.vor_beginn): Er bleibt gespeichert, zählt aber nicht. Die Frage bietet den Sprung zu den Startwerten,
// dort lässt sich der Beginn vorverlegen; „Nicht jetzt“ lässt alles, wie es ist.
async function vorBeginnFragen(r, datum) {
  if (r?.vor_beginn && await frage(VOR_BEGINN_FRAGE.replace("{tag}", de(datum)).replace("{ab}", de(r.vor_beginn)), VOR_BEGINN_JA, false, null, VOR_BEGINN_NEIN)) location.hash = EI_STARTWERTE_ZIEL;
}
// Woche und Monat (Wunsch vom 25.11.2026): Tippen oder Enter auf einen Tag öffnet die Seite Tag dieses Tages (dort jeder Eintrag einzeln) statt des Formulars.
// Läuft nach zeitSpalte, das die Tage sonst ans Bearbeiten bindet; ungesicherte Änderungen der Spalte daneben fragen vorher.
function zeitTagSprung() {
  document.querySelectorAll(ZEIT_TAGE).forEach(e => e.onclick = async () => { if (await zeitVerwerfenOk()) location.hash = zeitAdresse("tag", e.dataset.d); });
}
// Kennzeichen eines Tages für Zeilen in Monat, Woche und Tag: Homeoffice, Büro, Art und stundenweise Dienstbefreiung.
const tagChips = z => [z.ho ? `<span class="chip ho">HO ${esc(z.ho)}</span>` : "", z.dst ? `<span class="chip ds">Büro ${esc(z.dst)}</span>` : "",
  z.art ? `<span class="chip art a-${esc(z.art)}">${esc(ARTEN[z.art])}</span>` : "",
  z.befreit_min > 0 ? `<span class="chip art a-dienstbefreiung_tag">${BEFREIT_NAME} ${esc(z.befreit)}</span>` : ""].join("");
// Text unter den Kennzeichen (noch nicht maskiert): Feiertag, Hinweis „Zeitumstellung“, Kommen–Gehen, Notiz (die Auffüllung bei „Krank im Dienst“ hat eine eigene Zeile, kdZeileHtml).
// einzeln: die Einträge des Tages stehen darunter (Seite Tag), siehe uhrText. Der Hinweis (zeitumstellung vom Dienst, stempel.ueber_umstellung) erklärt
// wie in den Exporten, warum Kommen bis Gehen minus Pause eine Stunde mehr oder weniger ergibt als die Stunden (22:00–28:00 in der Herbstnacht);
// er steht vor den Zeiten, weil die Zeile am Handy hinten abgeschnitten wird.
const tagInfo = (z, einzeln) => [z.feiertag, z.zeitumstellung ? ZEITUMSTELLUNG_HINWEIS : "", uhrText(z, einzeln), z.notiz].filter(Boolean).join(" · ");
const ZEITUMSTELLUNG_HINWEIS = "Zeitumstellung";                      // wie dokument.ZEITUMSTELLUNG
// Liegt Tag d (ISO) in derselben Kalenderwoche (ISO 8601, auch über den Jahreswechsel) wie heuteIso?
const inLaufenderWoche = (d, heuteIso) => String(kwJahr(isoZuDatum(d))) === String(kwJahr(isoZuDatum(heuteIso)));
// Text ohne Eintrag: bis heute der Hinweis auf den fehlenden Eintrag, mit wocheVon (heute, ISO) nur in dieser Kalenderwoche (Woche und Tag, Auftrag 29.11.2026:
// frühere Wochen ohne den Satz, die Zeile bleibt ohne Kennzeichen und Ist erkennbar leer; die Monatsliste nennt jeden Tag), ein späterer Arbeitstag blass
// sein Soll (soll_min aus /woche; nur Anzeige, ohne Saldo).
// Freie Tage, Feiertage, Tage mit 0 Minuten Tagessoll laut Kalender (tagessoll_zeit, auch vor dem Erfassungsbeginn ein Arbeitstag), Tage mit Kappzeit (es wurde gebucht, nur außerhalb des Rahmens) und mit gespeicherter Dienstbefreiung bleiben leer.
function tagLeerHtml(z, wocheVon) {
  if (wocheVon && z.datum === wocheVon && stempelHeute()) return "";        // die Uhr läuft seit heute: darunter steht die Zeile „läuft“ (laufendZeileHtml)
  if (z.zukunft) return z.soll_min > 0 ? `<span class="leer-tag soll-spaeter">Soll ${zeitText(z.soll_min)}</span>` : "";
  return z.tagessoll_zeit && !z.kappzeit_min && !z.befreit_eingetragen && (!wocheVon || inLaufenderWoche(z.datum, wocheVon)) ? '<span class="leer-tag">noch nichts eingetragen</span>' : "";
}
// Eigene Zeile „Krank im Dienst aufgefüllt 02:45“ unter der Info-Zeile, die umbricht statt abzuschneiden (Fund 05.12.2026: am Handy stand nur „aufgef…“); leer ohne Auffüllung.
const kdZeileHtml = z => z.aufgefuellt_min > 0 ? `<div class="info kd-aufgefuellt">${KD_AUFGEFUELLT} ${esc(z.aufgefuellt)}</div>` : "";
// Zeile eines Tages (Tag, Woche, Monat): Datum, HO/Büro, Art, Feiertag, Kommen–Gehen, Notiz, Ist (mit Auffüllung) und Saldo; heute hervorgehoben.
// einzeln: Seite Tag, die Einträge stehen darunter (tagInfo). kein_werktag, ohne_stunden_urlaub: Hinweis alterTagHinweis als eigene Zeile (nicht einzeln: die Seite Tag zeigt ihn als Karte). rechtsSoll: Monat, rechts das Soll fürs Konto statt des Saldos; die Tage aus /monat
// tragen weder zukunft noch soll_min, beides kommt hier aus heuteIso und soll_konto_min. Ein leerer späterer Tag zeigt sein Soll nur einmal (in der Mitte).
function tagZeileHtml(z, heuteIso, vorz, einzeln, rechtsSoll) {
  if (rechtsSoll) z = {...z, zukunft: z.datum > heuteIso, soll_min: z.soll_konto_min};
  const chips = tagChips(z), info = tagInfo(z, einzeln);
  const rechts = rechtsSoll ? (z.soll_konto_min > 0 && (chips || !z.zukunft) ? `<small>Soll ${zeitText(z.soll_konto_min)}</small>` : "") : tagSaldoHtml(z, vorz);
  return `<div class="tag ${z.frei ? "frei" : ""} ${z.datum === heuteIso ? "heute" : ""}" data-d="${esc(z.datum)}"><div class="dat"><b>${esc(z.tag)}</b><small>${esc(z.wt)}</small></div>
      <div class="mitte"><div class="zeiten">${chips || tagLeerHtml(z, rechtsSoll ? "" : heuteIso)}</div>${info ? `<div class="info">${esc(info)}</div>` : ""}${kdZeileHtml(z)}${alterTagHinweis(z) && !einzeln ? `<div class="info kein-werktag">${alterTagHinweis(z)}</div>` : ""}</div>
      <div class="ist">${z.ist_soll_min ? zeitText(z.ist_soll_min) : ""}${rechts}</div></div>`;
}
// Saldo und Freizeit rechts in der Zeile (Tag, Woche), beide erst ab dem Tag selbst, nie für spätere Tage.
const tagSaldoHtml = (z, vorz) => (z.saldo && !z.zukunft ? `<small class="saldo ${vorz(z.saldo_min)}">${z.saldo}</small>` : "")
  + (z.freizeit && !z.zukunft ? `<small class="saldo ${vorz(z.freizeit_min)}"${md("freizeit")}>Freizeit ${z.freizeit}</small>` : "");
// Hat der Tag irgendeinen Eintrag (Zeiten, Art, Notiz, Kappzeit oder gespeicherte Dienstbefreiung, auch wenn sie nicht mehr zählt, wie zutun)?
// Kappzeit allein heißt: es wurde gebucht, nur außerhalb des Rahmens.
const tagHatEintrag = z => !!(z.ho || z.dst || z.art || z.notiz || z.kappzeit_min || z.befreit_min || z.befreit_eingetragen);
const LEER_HEUTE = "Heute eintragen", LEER_DIESER_TAG = "Für diesen Tag eintragen";
// Leerzustand der Seiten Tag und Woche (funktionen.md 6.3; Monat ohne, Auftrag 29.11.2026): Karte mit Symbol, Satz und Knopf, wenn keiner der tage
// einen Eintrag hat, sonst leer. Der Knopf öffnet das Formular genau für Tag d (vorab oder rückwirkend; über eintragNeu, damit ungesicherte
// Eingaben der Spalte daneben vorher fragen): „Heute eintragen“, wenn d heute ist. zweiter: HTML eines zweiten Knopfs mit anderer Aufgabe
// (Seite Tag: Stempeluhr), dann stehen beide in einer Knopfzeile.
function zeitLeerHtml(tage, d, heuteIso, zweiter = "") {
  if (tage.some(z => tagHatEintrag(z) || (z.datum === heuteIso && stempelHeute()))) return "";   // die seit heute laufende Uhr zählt schon im Ist
  const haupt = `<button type="button" class="prim" ${kl("eintragNeu", d)}>${d === heuteIso ? LEER_HEUTE : LEER_DIESER_TAG}</button>`;
  return `<div class="card leer zeit-leer">${sym("monat")}<p>Noch nichts eingetragen.</p>${zweiter ? `<div class="knoepfe">${haupt}${zweiter}</div>` : haupt}</div>`;
}
const RASTER_SCHRITT = {"ArrowLeft": -1, "ArrowRight": 1, "ArrowUp": -7, "ArrowDown": 7};   // Pfeile im Raster: ein Tag bzw. eine Woche
// Pfeiltasten auf einem Tag im Monats-Raster (hier, weil die Grundlage keine Seite aufruft): ← → ein Tag, ↑ ↓ eine Woche, nur innerhalb des Monats (Blättern bleibt bei ‹ › und den Pfeilen außerhalb).
// Rückgabe true, wenn die Taste verbraucht ist.
function rasterTaste(e) {
  const tag = document.activeElement?.closest?.("#inhalt .kz[data-d]"), schritt = RASTER_SCHRITT[e.key];
  if (!tag || !schritt || e.altKey || e.ctrlKey || e.metaKey) return false;
  const tage = [...document.querySelectorAll("#inhalt .kz[data-d]")];
  e.preventDefault(); tage[tage.indexOf(tag) + schritt]?.focus();
  return true;
}
