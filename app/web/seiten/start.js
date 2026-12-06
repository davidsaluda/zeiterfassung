"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// ---- Karte „Zu tun“ (Auftrag 18.11.2026): Hinweise vom Rechenkern (GET /api/zutun), auf der Übersicht unter Heute und Quote
const ZUTUN_SPAETER_TAGE = 7;
// Zahl und Einheit bleiben in einer Zeile („50,07 %“, „9 Tage“): geschütztes Leerzeichen statt Leerzeichen.
const einheitFest = s => String(s).replace(/ /g, "\u00a0");
const ZUTUN_VERSION = /^\d{8}\.\d{4}$/;   // Form der Versionsnummer (update.VERSION_FORM): nur so wird sie Teil der Wiki-Adresse
const ZUTUN_TAG_ISO = /^\d{4}-\d{2}-\d{2}$/;   // nur so wird ein Wert aus „fehlend“ Teil der Adresse #/tag/<datum>/bearbeiten
const ZUTUN_TAG_WT = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"];
const ZUTUN_TAGE_SICHTBAR = 8;   // mehr fehlende Tage machen die Karte am Handy sehr hoch (22 Tage = 11 Zeilen); die älteren klappt „Alle Tage“ auf
// Fehlende Tage (e.fehlend, ISO-Daten): je Tag ein Link zum Nachtragen; ohne eigene Listenpunkte, weil zutunWeg „#zutun li“ für die Zahl am Symbol zählt.
// Über ZUTUN_TAGE_SICHTBAR Tagen sind nur die letzten sichtbar, die älteren stehen verborgen davor, dahinter der Knopf „Alle Tage“.
function zutunTage(e) {
  const tage = (Array.isArray(e.fehlend) ? e.fehlend : []).filter(t => typeof t === "string" && ZUTUN_TAG_ISO.test(t));
  if (!tage.length) return "";
  const verborgen = Math.max(0, tage.length - ZUTUN_TAGE_SICHTBAR);
  const link = (t, i) => { const [j, m, d] = t.split("-"), wt = ZUTUN_TAG_WT[(new Date(Date.UTC(j, m - 1, d)).getUTCDay() + 6) % 7];
    return `<a ${i < verborgen ? "hidden " : ""}class="btn" href="#/tag/${t}/bearbeiten" aria-label="${wt} ${d}.${m}.${j} nachtragen">${wt} ${d}.${m}.</a>`; };
  const alle = verborgen ? `<button type="button" class="btn zt-alle" data-klick="zutunAlleTage" aria-label="Alle ${tage.length} fehlenden Tage zeigen">Alle Tage (${tage.length})</button>` : "";
  return `<div class="knoepfe zt-tage" role="group" aria-label="Fehlende Tage">${tage.map(link).join("")}${alle}</div>`;
}
// „Alle Tage“: zeigt die verborgenen älteren Tage, nimmt den Knopf weg und setzt den Fokus auf den ältesten Tag.
function zutunAlleTage() {
  const gruppe = $("#zutun .zt-tage");
  if (!gruppe) return;
  gruppe.querySelectorAll("a[hidden]").forEach(a => { a.hidden = false; });
  gruppe.querySelector(".zt-alle")?.remove();
  gruppe.querySelector("a")?.focus();
}
// Knopf zum Ziel eines Eintrags: Seite der App oder genau die Release-Seite bzw. eine Datei daraus aus ZUTUN_RELEASE_DATEIEN (neues Fenster, ohne Opener
// und Referrer, die Adresse kommt aus der Konstante, nie aus der Antwort); sonst keiner.
// Einträge zu einer neuen Version (mit e.version) bekommen dazu „Was ist neu?“: Seite der Version im Wiki, bei unlesbarer Nummer die Übersicht.
function zutunKnopf(e) {
  if (!e.knopf) return "";
  const neu = "version" in e ? wikiLink("Was ist neu?", "/" + (typeof e.version === "string" && ZUTUN_VERSION.test(e.version) ? "Neu-in-" + e.version : "Neuigkeiten"), ' class="btn"') : "";
  const fremd = [ZUTUN_RELEASE, ...ZUTUN_RELEASE_DATEIEN].find(z => z === e.ziel);
  if (fremd) return `<a class="btn prim" href="${fremd}" target="_blank" rel="noopener noreferrer">${esc(e.knopf)}</a>` + neu;
  return (ZUTUN_ZIEL.test(e.ziel || "") ? `<a class="btn prim" href="${esc(e.ziel)}">${esc(e.knopf)}</a>` : "") + neu;
}
// Menü „Ausblenden“ eines Eintrags (UX-Prüfung 05.12.2026: sonst drei Knöpfe je Eintrag): natives details mit „Später“ und „Nicht mehr zeigen“
// (das gibt es nicht für rote Einträge); der Name nennt den Eintrag, weil jede Zeile ein solches Menü hat.
function zutunMehr(e) {
  return `<details class="zt-mehr"><summary aria-label="Ausblenden: ${esc(e.text)}">Ausblenden</summary><div class="knoepfe">`
    + `<button ${kl("zutunSpaeter", e.id)}>Später</button>${e.stufe !== "rot" ? `<button ${kl("zutunAus", e.id)}>Nicht mehr zeigen</button>` : ""}</div></details>`;
}
// Karte „Zu tun“: je Eintrag Stufe (Farbe und Text für den Screenreader), Text, ein Hauptknopf zum Ziel und das Menü „Ausblenden“. Ohne Einträge leer.
function zutunKarte(antwort) {
  const liste = zutunSichtbar(antwort);
  if (!liste.length) return "";
  const zeile = e => `<li class="zt-${e.stufe}" data-zutun="${esc(e.id)}"><p><span class="sr">${ZUTUN_STUFEN[e.stufe]}: </span>${esc(e.text)}</p>${zutunTage(e)}<div class="knoepfe">`
    + `${zutunKnopf(e)}${zutunMehr(e)}</div></li>`;
  return `<section class="card kachel breit zutun" id="zutun" aria-labelledby="zutun-titel"><h2 id="zutun-titel">Zu tun</h2><ul>${liste.map(zeile).join("")}</ul></section>`;
}
// Nimmt einen Eintrag aus der Karte (ohne Neuladen), den letzten samt Karte; der Fokus geht zum nächsten Eintrag. Die Zahl am Symbol sinkt ohne neue Anfrage.
function zutunWeg(id) {
  const li = [...document.querySelectorAll("#zutun li")].find(x => x.dataset.zutun === id); if (!li) return;
  const naechster = li.nextElementSibling || li.previousElementSibling;
  li.remove();
  zutunZahlSetzen(document.querySelectorAll("#zutun li").length);
  if (naechster) naechster.querySelector("a, button, summary").focus(); else { $("#zutun").remove(); $("#titel").focus({preventScroll: true}); }
}
// „Später“: blendet den Eintrag auf diesem Gerät für 7 Tage aus.
function zutunSpaeter(id) {
  const spaeter = zutunGemerkt("ho_zutun_spaeter", {});
  spaeter[id] = new Date(Date.now() + ZUTUN_SPAETER_TAGE * 864e5).toISOString();
  speicher.s("ho_zutun_spaeter", JSON.stringify(spaeter)); zutunWeg(id);
}
// „Nicht mehr zeigen“: blendet den Eintrag auf diesem Gerät dauerhaft aus (gibt es nicht für rote Einträge).
function zutunAus(id) {
  speicher.s("ho_zutun_aus", JSON.stringify([...new Set([...zutunGemerkt("ho_zutun_aus", []), id])])); zutunWeg(id);
}

// ---- Jahreswechsel (funktionen.md 4): Karte im Januar unter „Zu tun“; die Schritte kommen vom Dienst (GET /api/jahreswechsel)
const JW_ANSPAR_MAX = 15;                                              // wie urlaub.ANSPAR_MAX im Rechenkern
const JW_STEUER = /^api\/steuer\/\d{4}\.pdf$/;                        // einziges Ziel außerhalb der Seiten: die eigene Homeoffice-Übersicht als PDF
// Bedienung eines offenen Schritts: Ansparen mit Zahl, Gleitzeit bestätigen, Steuerdatei laden (hakt ab), sonst Link zur Seite.
function jahreswechselAktion(x, rest) {
  if (x.id === "ansparen") {
    const max = Math.max(0, Math.min(JW_ANSPAR_MAX, Math.floor(rest)));
    return `<label for="jw-tage">Tage ansparen (0 bis ${max})</label><input type="number" id="jw-tage" min="0" max="${max}" step="1" inputmode="numeric">
      <div class="knoepfe"><button class="prim" ${kl("jahreswechselAnsparen")}>Ansparen</button><button ${kl("jahreswechselErledigt", "ansparen")}>Nicht ansparen</button></div><div id="jw-fehler"></div>`;
  }
  if (x.id === "gleitzeit") return `<div class="knoepfe"><button class="prim" ${kl("jahreswechselErledigt", "gleitzeit")}>${esc(x.knopf)}</button>${ZUTUN_ZIEL.test(x.ziel) ? `<a class="btn" href="${esc(x.ziel)}">Stand ändern</a>` : ""}</div>`;
  if (x.id === "steuer") return JW_STEUER.test(x.ziel) ? `<div class="knoepfe"><a class="btn prim" href="${esc(x.ziel)}" download ${kl("jahreswechselErledigt", "steuer")}>${esc(x.knopf)}</a></div>` : "";
  return ZUTUN_ZIEL.test(x.ziel) ? `<div class="knoepfe"><a class="btn prim" href="${esc(x.ziel)}">${esc(x.knopf)}</a></div>` : "";
}
// Karte „Jahreswechsel“: offene Schritte mit Bedienung, erledigte abgehakt (Text für den Screenreader), dazu „Ausblenden“. Ohne Antwort keine Karte.
function jahreswechselKarte(jw) {
  if (!jw) return "";
  const schritt = x => `<li class="${x.erledigt ? "jw-erledigt" : ""}"><p>${x.erledigt ? `<span class="jw-haken" aria-hidden="true">✓</span><span class="sr">Erledigt: </span>` : ""}${esc(x.text)}</p>${x.erledigt ? "" : jahreswechselAktion(x, jw.rest_urlaub)}</li>`;
  return `<section class="card kachel breit jahreswechsel" id="jahreswechsel" aria-labelledby="jw-titel"><h2 id="jw-titel">Jahreswechsel ${Number(jw.jahr)}/${Number(jw.jahr) + 1}</h2>
    <ul>${jw.schritte.map(schritt).join("")}</ul><div class="knoepfe"><button ${kl("jahreswechselErledigt", "aus")}>Ausblenden</button></div></section>`;
}
// „Ansparen“: ganze Zahl aus dem Feld an den Dienst; der prüft die Grenzen. Fehler stehen am Feld, die Eingabe bleibt.
async function jahreswechselAnsparen() {
  const feld = $("#jw-tage"), box = $("#jw-fehler"), wert = feld.value.trim();
  if (!/^\d+$/.test(wert)) { formFehler(box, `Bitte eine ganze Zahl von 0 bis ${feld.max} eingeben.`, {feld}); feld.focus(); return; }
  try { await api("POST", "/jahreswechsel/ansparen", {tage: +wert}); }
  catch (e) { formFehler(box, e.message, {feld}); feld.focus(); return; }
  toast(`${tage(+wert)} angespart.`); zeigen();
}
// Hakt einen Schritt ab („Nicht ansparen“, „Stimmt“, Steuerdatei) oder blendet die Karte aus (id „aus“).
async function jahreswechselErledigt(id) {
  try { await api("POST", "/jahreswechsel/erledigt", {id}); } catch (e) { toastFehler(e.message); return; }
  zeigen();
}

// ---- Kacheln Heute, Diese Woche, Gleitzeit und Urlaub (Entscheidung des Entwicklers 24.11.2026): eine Angabe je Zeile, Zahl und Einheit nie getrennt
const HEUTE_KEIN_DIENST = "Heute abwesend", KEIN_ARBEITSTAG = "Kein Arbeitstag", ZAEHLT_FREIZEIT = "zählt zum Freizeitkonto", FREIZEIT_TEXT = "Arbeit an Wochenende und Feiertag";
// Saldo mit Vorzeichen in seiner Farbe; id und data-min (ohne laufende Uhr) braucht uebersichtLaufend zum Weiterzählen.
const saldoLive = (id, min) => `<span id="${id}" class="saldo ${saldoKlasse(min + laufendeMinuten())}" data-min="${min}">${zeitText(min + laufendeMinuten(), true)}</span>`;
// Gebuchte Minuten mit laufender Uhr, Element mit id und data-min (gleitzeitLaufend zählt weiter).
const istLive = (id, min) => `<span id="${id}" data-min="${min}">${zeitText(min + laufendeMinuten())}</span>`;
// Zeichen des längsten Worts: Die Schrift der Art in der Kachel richtet sich danach (start.css), damit kein Wort mitten umbricht.
const laengstesWort = text => Math.max(...String(text).split(/\s+/).map(w => w.length));
// Art groß mit weichem Trennzeichen an der Wortfuge („Freizeit-|ausgleich“): Bei großer Schrift passt das Wort nicht in die Karte; die Silbentrennung
// des Browsers (hyphens:auto) fehlt ohne Wörterbuch, der Notbruch (overflow-wrap) trennte sonst mitten in der Silbe (Debugging 30.11.2026).
const ART_FUGE = /(Erholungs|Freizeit|Sonder)(urlaub|ausgleich)/;
const artGross = art => esc(ARTEN[art]).replace(ART_FUGE, "$1\u00ad$2");
// Ist der Tag eine Abwesenheit mit eigener Art (Urlaub, Gleittag, Krank …)? „Krank im Dienst“ ist ein Arbeitstag mit Auffüllung.
const tagAbwesend = t => !!t.art && t.art !== "krank_dienst" && t.art in ARTEN;
// Zeile „Saldo heute“ der Kachel Heute, zählt mit der laufenden Uhr (uebersichtLaufend).
const saldoHeute = t => `<span class="etikett">Saldo heute</span> ${saldoLive("gz-saldo-tag", t.saldo_min || 0)}`;
// Satz des Kerns („Bis 16:12 für dein Tagessoll“); mit Gehen-Zeit (Uhr läuft heute) mit id und Saldo ohne Uhr, damit uebersichtLaufend ihn beim
// Erreichen des Solls auf „Tagessoll erreicht“ umschaltet, ohne die Übersicht neu zu zeichnen.
const zielSatz = (t, z) => z?.gehen ? `<span id="gz-ziel-tag" data-min="${t.saldo_min || 0}">${esc(z.satz)}</span>` : esc(z?.satz || "");
// Kachel „Heute“ (Ziel: Zeit › Tag heute). t: Tag heute aus GET /woche, z: „tagesziel“ derselben Antwort.
// Abwesenheit: Art groß; Wochenende/Feiertag: gearbeitet groß, kein Saldo; Arbeitstag: gearbeitet, Tagessoll, Saldo heute, Satz des Kerns. Saldo nur
// mit Modul Gleitzeit. Gearbeitet und Saldo zählen mit der laufenden Uhr. Seit 25.11.2026 ohne Balken (Wunsch): der Verlauf steht auf der Seite Tag.
function heuteKachel(t, z) {
  const gz = modulAn("gleitzeit");
  let wert, zeilen;
  if (tagAbwesend(t)) [wert, zeilen] = [`<span class="k-art" data-stil="--zeichen:${laengstesWort(ARTEN[t.art])}">${artGross(t.art)}</span>`, []];
  else if (!t.soll_min) [wert, zeilen] = [istLive("gz-tag", t.ist_min || 0), [modulAn("freizeit") && z?.freizeit ? `${KEIN_ARBEITSTAG} · ${ZAEHLT_FREIZEIT}` : KEIN_ARBEITSTAG, gz && !t.frei && !t.vor_beginn && t.ist_min ? saldoHeute(t) : ""]];
  else [wert, zeilen] = [istLive("gz-tag", t.ist_min || 0), [`von ${einheitFest(zeitText(t.arbeit_min || 0))} Tagessoll`, gz ? saldoHeute(t) : "", zielSatz(t, z)]];
  return kachel("Heute", wert, [...zeilen, feierabendKachel(t.datum)].filter(Boolean).join("<br>"), `tag/${t.datum}`, "klein k-tag");
}
// Kachel „Diese Woche“: Ist der KW groß, Wochensoll, Saldo der Woche (Modul Gleitzeit); ohne Balken (Wunsch 25.11.2026, Verlauf auf der Seite Woche).
// Ist und Saldo z\u00e4hlen die laufende Uhr nur mit, wo es die Karte der Seite Woche auch tut (uhrZaehltInWoche); sonst feste Werte ohne id (kein Takt).
function wocheKachel(wo, kw) {
  const gz = modulAn("gleitzeit"), live = uhrZaehltInWoche(wo.tage);
  const saldo = live ? saldoLive("gz-saldo-kw", wo.saldo_min) : `<span class="saldo ${saldoKlasse(wo.saldo_min)}">${zeitText(wo.saldo_min, true)}</span>`;
  const zeilen = [`von ${einheitFest(wo.soll_woche)} in KW\u00a0${kw}`, gz ? `<span class="etikett">Saldo dieser Woche</span> ${saldo}` : ""];
  return kachel("Diese Woche", live ? istLive("gz-kw", wo.ist_min) : zeitText(wo.ist_min), zeilen.filter(Boolean).join("<br>"), "woche", "klein k-woche", "woche");
}
// Kachel „Gleitzeit“: Konto groß, „Stand heute“, Kappung, darunter genau der Gleitzeit-Verlauf der Karte der Seite Woche (letzte 3 Wochen, Wunsch 25.11.2026;
// gv: gleitzeitVerlauf("woche", …, true), null ohne Bild). Bild (aria-hidden) als eigenes Kind #gz-kachel, Satz für den Screenreader im Zusatz.
function gleitzeitKachel(gz, gv) {
  const [bild, text] = gv ? gzKachelBild(gv) : ["", ""];
  const [verlauf, satz] = bild ? [`<div class="mv" id="gz-kachel">${bild}</div>`, `<span class="sr">${text}</span>`] : ["", ""];
  return kachel("Gleitzeit", `<span class="saldo ${saldoKlasse(gz.konto_min)}">${gz.konto}</span>`, `Stand heute${gz.kappung ? `<br>${esc(gz.kappung.text)}` : ""}${satz}`, WOCHE_GLEITZEIT, "k-gleitzeit", "gleitzeit", verlauf);
}
// Kachel „Urlaub“: Rest groß, „von 39 übrig“, Gleittage und Familientage je eine Zeile (nur mit ihrem Modul).
function urlaubKachel(u) {
  const zeilen = [`von ${komma(u.anspruch + u.uebertrag)} übrig`, modulAn("gleittage") ? `Gleittage ${u.gleittage_rest} von ${u.gleittage_max}` : "",
    u.familientage_aktiv && modulAn("familientage") ? `Familientage ${u.familientage_rest} von ${u.familientage_max}` : ""];
  return kachel("Urlaub", einheitFest(tage(u.rest)), zeilen.filter(Boolean).join("<br>"), "urlaub", "klein", "urlaub");
}
// Lage der Karte Heute: laufende Uhr (Ort, Beginn, Dauer), eingetragene Zeit, Abwesenheit, nichts eingetragen oder freier Tag (je Überschrift und Zeile).
// Die Art einer Abwesenheit nur, wenn die Kachel Heute sie nicht schon groß zeigt (artInKachel; Befund 150: „Gleittag“ stand doppelt).
function heuteLage(st, he, t, artInKachel) {
  if (st.laeuft) return `<b class="gross">${st.art === "ho" ? "Homeoffice" : "Büro"} seit ${esc(stempelSeit())} Uhr</b><span>Läuft seit <span id="hk-lauf">${laufText()}</span>\u00a0Std.</span>`;
  if (st.heute.ho || st.heute.dst) return `<b class="gross">Heute eingetragen</b><span>${orteText(st.heute.ho, st.heute.dst)}</span>`;
  if (tagAbwesend(t)) return `<b class="gross">${artInKachel ? HEUTE_KEIN_DIENST : artGross(t.art)}</b><span>Für heute eingetragen.</span>`;
  if (he.soll_tag) return `<b class="gross">Noch nichts eingetragen</b><span>${modulAn("stempel") ? "Starte die Stempeluhr oder trage die Zeit nach." : "Trage die Zeit ein."}</span>`;
  return `<b class="gross">Heute ist frei</b><span>Kein Arbeitstag.</span>`;
}
// Karte „Heute“ oben auf der Übersicht: Datum, Lage, Knöpfe Kommen bzw. „Gehen (14:32)“ (öffnet das Blatt; Uhrzeit von jetzt, gehenLaufend in stempeluhr.js hält sie aktuell),
// bei laufender Uhr „Pause“ (wie im Blatt, auch nicht bei vergessenem Gehen: gehenNachtragen; UX-Prüfung 05.12.2026), „Beginn korrigieren“ (nur wenn erlaubt), „Heute eintragen“.
// Darunter bei laufender Uhr der Hinweis zur Pflichtpause (pausenleiste.js). artInKachel: Die Kachel Heute ist sichtbar und zeigt die Art (heuteLage).
function heuteKarte(st, he, t, datum, artInKachel = false) {
  const korrektur = st.laeuft && beginnKorrigierbar() ? `<button${md("stempel")} ${kl("beginnKorrigieren")}>Beginn korrigieren</button>` : "";
  const pause = st.laeuft && !gehenNachtragen() ? `<button${md("stempel")} id="hk-pause" ${kl("pauseMachen")}>${STEMPEL_PAUSE}</button>` : "";
  return `<div class="card kachel heute-karte"><span>${datum}</span><div>${heuteLage(st, he, t, artInKachel)}</div>
      <div class="knoepfe"><button class="prim"${md("stempel")} id="hk-gehen" ${kl("stempelBlatt")} aria-label="${esc(stempelKnopfName(st))}">${esc(stempelKnopf(st))}</button>${pause}${korrektur}<button ${kl("heuteEintragen")}>Heute eintragen</button></div>${st.laeuft ? pflichtHinweisHtml() : ""}</div>`;
}

// Quote-Ampeln und Ringe der Übersicht (Entscheidung des Entwicklers 02.12.2026: am Computer links Monat, rechts Jahr, je Ampel über Ring)
const QUOTE_KACHELN = ["quote_monat", "monat", "quote_jahr", "jahr"];
const QUOTE_KACHEL_NAME = "HO-Quote";                                   // vor dem Etikett der Quote-Kacheln im Namen des Links (sonst nur „November“)
// Hülle um direkt aufeinander folgende Quote-Kacheln (ids, alle sichtbar und nicht leer) in der Folge der Anordnung. Die Spalte je Zeitraum setzt start.css
// über die Klasse der Kachel (q-monat, q-jahr); umsortiert wird nicht, sonst änderte sich die Folge schmal und am Handy (Prüfbefund 02.12.2026).
function quoteGruppe(ids, teile) {
  return `<div class="quote-gruppe">${ids.map(id => teile[id]).join("")}</div>`;
}
// HTML der Karten in der gemerkten Folge ohne ausgeblendete und leere. Sonst keine Hülle um Kacheln: Paare kleiner Kacheln bildet das Raster (start.css)
// in dieser Folge; nur benachbarte Quote-Kacheln fasst quoteGruppe zusammen, damit sie am Computer in zwei Spalten stehen.
function uebersichtReihe(teile, stand) {
  const ids = stand.folge.filter(id => !stand.aus.includes(id) && teile[id]), quote = id => QUOTE_KACHELN.includes(id), html = [];
  for (let i = 0; i < ids.length; i++) {
    if (!quote(ids[i])) { html.push(teile[ids[i]]); continue; }
    let ende = i;
    while (ende < ids.length && quote(ids[ende])) ende++;
    html.push(quoteGruppe(ids.slice(i, ende), teile));
    i = ende - 1;
  }
  return html.join("");
}

// ---- Übersicht (Startseite der App)
// ---- Erster Start (funktionen.md 6.1): Karte „Erster Start“ statt eines sperrenden Dialogs. Die Person kann weg und wiederkommen; Wahl und
// Eingaben bleiben bis zum Neuladen in EINRICHTUNG. Schritt 0 fragt nach einem anderen Gerät, 1 Vorlage, 2 Bundesland, 3 Arbeitszeit, 4 Grenze, 5 Urlaub.
let EINRICHTUNG = null;                                               // {schritt, pr: Antwort von GET /api/profile, werte: Eingaben der Schritte}
const EI_WERKTAGE = ["Mo", "Di", "Mi", "Do", "Fr"];
const EI_WOCHENSTUNDEN = 40, EI_GRENZE = 80, EI_URLAUBSTAGE = 30, EI_DIENST = "angestellt", EI_DIENST_BEAMTE = "beamte_by";   // Vorgaben, wenn weder Eingabe noch Regel einen Wert haben (wie konfig.STANDARD)
// Meldungen des Dienstes zu PUT /konfig nennen das Feld nur im Text (konfig.EINSTELLUNG_NAMEN): Textanfang, Schritt und Feld der Einrichtung
const EI_FEHLER_FELD = [["Bundesland", 2, "#ei-bl"], ["Wochenstunden", 3, "#ei-ws"], ["Arbeitstage", 3, "#ei-tage"], ["HO-Grenze", 4, "#ei-grenze"], ["Urlaubstage", 5, "#ei-ut"]];
// Schritte mit Zahl, die diese Person sieht: Vorlage nur bei mindestens zwei aktiven, Grenze nur im Modus „mit Grenze“.
function einrichtungSchritte() {
  return [...(einrichtungVorlagen().length >= 2 ? [1] : []), 2, 3, ...(hoModus() === "grenze" ? [4] : []), 5];
}
// Eingeschaltete feste Profile als Vorlagen (Reihenfolge des Dienstes).
const einrichtungVorlagen = () => (EINRICHTUNG?.pr?.profile || []).filter(x => x.fest && x.aktiv);
// Wert eines Feldes: Eingabe der Person, sonst die gerade geltende Regel.
const einrichtungWert = k => EINRICHTUNG.werte[k] ?? KONFIG[k];
// Inhalt eines Schritts (Überschrift, Felder); Schritt 1 ist die Frage „Wie arbeitest du?“ mit den Vorlagen.
function einrichtungInhalt(schritt) {
  const w = einrichtungWert;
  if (schritt === 0) return ["Nutzt du die App schon auf einem anderen Gerät?", `<small>Dann holst du deine Daten per Synchronisieren oder aus einer Sicherung, Regeln inklusive.</small>
    <div class="knoepfe"><button type="button" ${kl("umzugBlatt")}>Ja, Daten holen</button><button class="prim" ${kl("einrichtungWeiter")}>Nein, neu beginnen</button></div>`];
  const g = EINRICHTUNG.pr?.gewaehlt;            // schon gewählt (nur einmal möglich, konfig.profil_waehlen): gedrückt, die anderen gesperrt
  if (schritt === 1) return ["Wie arbeitest du?", `<small>Die App stellt Regeln und Seiten darauf ein. Ändern kannst du das später unter ${weg("einstellungen", "module")}.</small>
    <div class="profil-wahl">${einrichtungVorlagen().map(x => `<button type="button" class="${x.name === g ? "gew" : ""}"${g ? ` aria-pressed="${x.name === g}"` : ""}${g && x.name !== g ? " disabled" : ""} ${kl("profilWaehlen", x.name)}><b>${esc(x.name)}</b><small>${esc(x.beschreibung || "")}</small></button>`).join("")}</div>`];
  if (schritt === 2) return ["In welchem Bundesland arbeitest du?", `<label for="ei-bl">Bundesland (für die Feiertage)</label><select id="ei-bl">${Object.entries(BUNDESLAENDER).map(([c, n]) => `<option value="${c}"${c === w("bundesland") ? " selected" : ""}>${n}</option>`).join("")}</select>`];
  if (schritt === 3) return ["Wie viel arbeitest du?", `<p class="hinweis">Vorlage wählen oder selbst eintragen:</p>${vorlagenKnoepfe("einrichtungVorlage")}<label for="ei-ws">Stunden pro Woche</label>${stepper("ei-ws", Number(w("wochenstunden")) || EI_WOCHENSTUNDEN, 0.5, 1)}
    <label id="ei-tage-titel">Arbeitstage</label><div class="tage-wahl" id="ei-tage" role="group" aria-labelledby="ei-tage-titel">${EI_WERKTAGE.map(t => `<label><input type="checkbox" value="${t}"${String(w("arbeitstage")).split(",").includes(t) ? " checked" : ""}>${t}</label>`).join("")}</div>
    <label for="ei-dv">Dienstverhältnis (Frist für den Resturlaub)</label><select id="ei-dv">${Object.entries(DIENSTVERHAELTNISSE).map(([c, n]) => `<option value="${c}"${c === (w("dienstverhaeltnis") || EI_DIENST) ? " selected" : ""}>${n}</option>`).join("")}</select>
    <p class="hinweis">Teilzeit mit Stunden je Tag stellst du später unter ${weg("einstellungen", "arbeitszeit")} ein.</p>`];
  if (schritt === 4) return ["Wie hoch ist deine Homeoffice-Grenze?", `<label for="ei-grenze">Höchstens so viel Prozent der Arbeitszeit im Homeoffice</label>${stepper("ei-grenze", Number(w("ho_grenze")) || EI_GRENZE, 1, 1)}`];
  return ["Wie viele Urlaubstage hast du im Jahr?", `<label for="ei-ut">Urlaubstage pro Jahr</label>${stepper("ei-ut", Number(w("urlaub_tage") ?? EI_URLAUBSTAGE), 1, 0)}`];
}
// Karte „Erster Start“ für den aktuellen Schritt: Titel, Zähler „Schritt 2 von 5“ (ohne Schritt 0) als Hinweis, die Frage des Schritts (Fokus beim Wechsel),
// Knöpfe in der Folge der Schritt-Dialoge: Weiter bzw. Fertig, Zurück, Überspringen.
function einrichtungKarte() {
  const s = EINRICHTUNG.schritt, folge = einrichtungSchritte(), nr = folge.indexOf(s) + 1, [titel, felder] = einrichtungInhalt(s);
  const weiter = s === 1 && !EINRICHTUNG.pr?.gewaehlt ? "" : s === folge.at(-1) ? `<button class="prim" ${kl("einrichtungFertig")}>Fertig</button>` : `<button class="prim" ${kl("einrichtungWeiter")}>Weiter</button>`;
  return `<section class="card kachel breit einrichtung" id="einrichtung" aria-labelledby="ei-kopf"><h2 id="ei-kopf">Erster Start</h2>${nr ? `<p class="hinweis">Schritt ${nr} von ${folge.length}</p>` : ""}
    <div><b class="gross" id="ei-titel" tabindex="-1">${titel}</b>${felder}</div><div id="ei-fehler"></div>
    <div class="knoepfe">${nr > 0 ? `${weiter}<button ${kl("einrichtungZurueck")}>Zurück</button>` : ""}<button class="leise" ${kl("einrichtungUeberspringen")}>Überspringen</button></div></section>`;
}
// Holt die Karte, wenn der Dienst die Einrichtung anbietet (leere App, keine Demo, keine Synchronisierung, noch nicht erledigt); sonst leer.
async function einrichtungHtml() {
  if (!DEMO?.leer || DEMO.aktiv) return "";
  if (!await einrichtungOffen()) { EINRICHTUNG = null; return ""; }
  EINRICHTUNG ??= {schritt: 0, pr: await api("GET", "/profile").catch(() => null), werte: {}};
  return einrichtungKarte();
}
// Merkt die Eingaben des gezeigten Schritts (Felder, die es gerade gibt).
function einrichtungMerken() {
  const w = EINRICHTUNG.werte;
  if ($("#ei-bl")) w.bundesland = $("#ei-bl").value;
  if ($("#ei-ws")) { w.wochenstunden = $("#ei-ws").value.trim(); w.arbeitstage = [...document.querySelectorAll("#ei-tage input:checked")].map(x => x.value).join(","); }
  if ($("#ei-dv")) w.dienstverhaeltnis = $("#ei-dv").value;
  if ($("#ei-grenze")) w.ho_grenze = +$("#ei-grenze").value;
  if ($("#ei-ut")) w.urlaub_tage = +$("#ei-ut").value;
}
// Zeigt einen anderen Schritt: nur die Karte neu, Fokus auf ihre Überschrift (Screenreader sagt den Schritt an).
function einrichtungZeigen(schritt) {
  einrichtungMerken(); EINRICHTUNG.schritt = schritt; einrichtungZeichnen();
}
// Zeichnet die Karte aus EINRICHTUNG neu (ohne die Felder zu lesen), Fokus auf ihre Überschrift.
function einrichtungZeichnen() {
  const k = $("#einrichtung"); if (!k) return;
  k.outerHTML = einrichtungKarte(); beschriften($("#einrichtung")); ueberschriftFokus($("#ei-titel"));
}
// Weiter zum nächsten gezeigten Schritt (aus Schritt 0 zum ersten mit Zahl).
function einrichtungWeiter() { const f = einrichtungSchritte(); einrichtungZeigen(f[f.indexOf(EINRICHTUNG.schritt) + 1] ?? f[0]); }
// Zurück zum vorigen Schritt (vor dem ersten mit Zahl: Schritt 0).
function einrichtungZurueck() { const f = einrichtungSchritte(); einrichtungZeigen(f[f.indexOf(EINRICHTUNG.schritt) - 1] ?? 0); }
// Schließt die Einrichtung ab: Demo-Angebot neu fragen (es hängt an der Wahl), Übersicht neu.
async function einrichtungEnde(text) {
  EINRICHTUNG = null; DEMO = await api("GET", "/demo").catch(() => DEMO);
  if (text) toast(text);
  seitenCacheLeeren(); zeigen();
}
// „Fertig“: genau ein Schreiben der Regeln, rückwirkend (die App ist leer), dann die Einrichtung als erledigt merken und den Rundgang anbieten.
// Fehler der Regeln (z. B. Wochenstunden 99) stehen in der Karte, die Eingaben bleiben.
// Nur hier stellt „Beamte Bayern“ Kind krank gleich mit um; unter Einstellungen bleiben beide Regeln getrennt.
async function einrichtungFertig() {
  einrichtungMerken();
  const werte = {...EINRICHTUNG.werte, ...(EINRICHTUNG.werte.dienstverhaeltnis === EI_DIENST_BEAMTE && {kind_krank_dienst: EI_DIENST_BEAMTE})};
  try {
    KONFIG = (await api("PUT", "/konfig", {werte, modus: "rueckwirkend"})).werte;
    await api("PUT", "/einrichtung", {stand: "fertig"});
  } catch (e) { einrichtungFehler(e.message); return; }
  darstellung(); await einrichtungEnde("Eingerichtet."); rundgangAngebot();
}
// Zeigt eine Meldung zu „Fertig“ im Schritt des Felds, um das es geht (Wochenstunden stehen in Schritt 3, nicht unter den Urlaubstagen),
// und markiert das Feld; ohne erkennbares Feld bleibt sie im gezeigten Schritt.
function einrichtungFehler(text) {
  const [, schritt, feld] = EI_FEHLER_FELD.find(([anfang]) => text.startsWith(anfang)) || [];
  if (schritt !== EINRICHTUNG.schritt && einrichtungSchritte().includes(schritt)) einrichtungZeigen(schritt);
  formFehler($("#ei-fehler"), text, {feld: feld && $(feld)});
}
// „Überspringen“: Es gelten die Regeln der gewählten Vorlage bzw. der Voreinstellung; gespeichert wird nur, dass die Einrichtung vorbei ist.
async function einrichtungUeberspringen() {
  try { await api("PUT", "/einrichtung", {stand: "uebersprungen"}); } catch (e) { toastFehler(e.message); return; }
  einrichtungEnde("");
}
// Übernimmt die gewählte Vorlage (Regeln für alle Tage, Darstellung des Profils) und geht zum nächsten Schritt der Einrichtung.
async function profilWaehlen(name) {
  if (name === EINRICHTUNG.pr?.gewaehlt) { einrichtungWeiter(); return; }    // schon gewählt: ein zweites POST würde nur „schon gewählt“ melden
  let r;
  try { r = await api("POST", "/profile/wahl", {name}); } catch (e) { formFehler($("#ei-fehler"), e.message); return; }
  const x = r.profile.find(p => p.name === name) || {};
  if (x.akzent) speicher.s("ho_akzent", x.akzent);
  if (x.farbe) speicher.s("ho_farbe", x.farbe);
  KONFIG = (await api("GET", "/konfig")).werte; darstellung(); navAnpassen();
  EINRICHTUNG.pr = {...EINRICHTUNG.pr, gewaehlt: name}; EINRICHTUNG.werte = {};   // die Vorlage bringt eigene Werte mit
  einrichtungWeiter();
}
// Trägt eine Arbeitszeit-Vorlage (nur Stunden und Tage) in die Eingaben ein und zeigt Schritt 3 neu; das gewählte Dienstverhältnis bleibt, gespeichert wird mit „Fertig“.
function einrichtungVorlage(name) {
  einrichtungMerken();
  Object.assign(EINRICHTUNG.werte, VORLAGEN[name]);
  einrichtungZeichnen();
  toast(`Vorlage „${name}“ eingetragen.`);
}
// Angebot nach der Einrichtung: kurzer Rundgang jetzt (Ja) oder nicht (Später schließt nur das Blatt; starten lässt er sich jederzeit in der Hilfe unter „Wie fange ich an?“).
function rundgangAngebot() {
  blatt(`<h3>Kurzer Rundgang?</h3><p class="hinweis">In ein paar kurzen Seiten zeigt die App, wo was steht.</p>
    <div class="knoepfe"><button class="prim" ${kl("rundgangStart")}>Ja</button><button ${kl("blattZu")}>Später</button></div>`);
}

// Symbol (Regler) am Knopf „Kacheln anpassen“; nur Bild, der Name steht im Text.
const ANPASSEN_SYMBOL = `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h10M18 7h2M4 17h4M12 17h8"/><circle cx="16" cy="7" r="2"/><circle cx="10" cy="17" r="2"/></svg>`;
// Zeilen unter den Kranktagen der Übersicht: woraus sie bestehen (Startwerte nur, wenn es welche gibt), „Krank im Dienst“ getrennt, weil es kein Kranktag ist.
// Eine Angabe je Zeile, keine bricht in sich um (am-stueck); nur zwischen „im Dienst“ und „(kein Kranktag)“ darf die schmale Kachel umbrechen.
const krankKachelZusatz = kr => [kr.krank_start > 0 ? `${kr.krank_start} aus Startwerten` : "", `${kr.attest} mit Attest`, `${kr.im_dienst} im Dienst`]
  .filter(Boolean).map(t => `<span class="am-stueck">${t}</span>`).join("<br>") + ' <span class="am-stueck">(kein Kranktag)</span>';
// Seite Übersicht: holt die Werte aller Kacheln gleichzeitig vom Dienst und baut daraus die Karten; eine überholte Anforderung liefert leer.
async function seiteStart() {
  const mein = zeigenZaehler;                                         // Anforderung von zeigen(): eine überholte setzt DEMO nicht mehr
  const j = heute.getFullYear(), m = heute.getMonth() + 1;
  const [kwJ, kw] = kwJahr(heute);
  const [mo, ja, ho, wo, gz, kr, st, he, zt, jwAntwort, gv, dm] = await Promise.all([api("GET", `/monat/${j}/${m}`), api("GET", `/jahr/${j}`), api("GET", `/horest/${j}/${m}`),
    api("GET", `/woche/${kwJ}/${kw}`), api("GET", "/gleitzeit"), api("GET", `/krank/${j}`), api("GET", "/stempel"), api("GET", "/heute"), zutunLaden(),
    api("GET", "/jahreswechsel").catch(() => null), gleitzeitVerlauf("woche", zeitHeuteIso(), true),   // nur Zusatz: ohne sie bleibt die Übersicht
    api("GET", "/demo").catch(() => DEMO)]);                           // jedes Mal neu: nach dem ersten Eintrag stimmen Demo-Karte und Einrichtung
  if (mein !== zeigenZaehler) return "";                              // zeigen() verwirft die Seite ohnehin
  DEMO = dm;
  const stempelZiel = hashTeile()[1] === "stempel";                    // Ziel „Gehen nachtragen“ aus „Zu tun“
  window.nachher = () => { gzVerlaufEinpassen(); if (stempelZiel) { history.replaceState(history.state, "", "#/start"); stempelBlatt(); } };
  stempelDaten = st; stempelDaten.t0 = Date.now(); stempelAnzeige();
  const wahl = await einrichtungHtml();
  const stand = uebersichtLesen();
  const tagHeute = wo.tage.find(x => x.datum === iso(j, m, heute.getDate())) || {datum: iso(j, m, heute.getDate())};   // Kachel und Karte Heute
  const langes = heute.toLocaleDateString("de-DE", {weekday: "long", day: "numeric", month: "long"});
  const heuteOben = heuteKarte(st, he, tagHeute, langes, stand.folge.includes("tag") && !stand.aus.includes("tag"));
  ZUTUN_IDS = (zt?.eintraege || []).map(e => e?.id);
  const angebot = dm?.angebot ? `<div class="card kachel breit demo-angebot"><span>Noch keine Einträge</span><div><b class="gross">Erst einmal ausprobieren?</b><small>Die Demo füllt eine getrennte Beispiel-Datenbank mit zufälligen Beispieltagen, passend zu deinen Regeln. Deine echten Daten bleiben leer und unberührt.</small></div>
      <div class="knoepfe"><button class="prim" ${kl("demoStart")}>Mit Beispieldaten ausprobieren</button><a class="btn" href="#/einstellungen/arbeitszeit">Eigene Regeln einrichten</a></div></div>` : "";
  // Erster Start (UX-Prüfung 05.12.2026): vor der Einrichtung nur sie, das Demo-Angebot und die Karte Heute; Salden, Ampeln und Zu tun verunsicherten nur.
  if (wahl) { zutunZahlSetzen(0); return `<div class="dash">${wahl}${angebot}${heuteOben}</div>`; }
  const qa = await quoteAmpelLaden(j, m);
  const ztSicht = zutunOhneAmpel(zt, ampelnWarnend(qa, stand.aus));
  zutunZahl(ztSicht);
  gehenVergessenPruefen();                                            // nicht neben der Karte „Erster Start“ (die Grundlage sieht sie erst nach dem Zeichnen)
  const u = ja.urlaub, jp = ja.jahr_prognose;
  const teile = {
    monat: einOrt() ? "" : `<div class="card kachel klickbar quote q-monat">${quoteKopfHtml(mo.summe.quote, mo.text.quote, mo.rot, kachelKopf(MONATE[m - 1], mitGrenze() ? "horest" : "monat", "", `${QUOTE_KACHEL_NAME} ${MONATE[m - 1]}`),
      `<small>${einheitFest(mo.text.ho)} HO<br>${einheitFest(mo.text.dst)} Büro${mitGrenze() ? `<br>noch ${einheitFest(ho.monat_block.rest)} HO möglich<br>(${einheitFest(tage(ho.monat_block.rest_tage))} und ${einheitFest(ho.monat_block.rest_tage_std)})` : ""}</small>`)}</div>`,
    jahr: einOrt() ? "" : `<div class="card kachel klickbar quote q-jahr">${quoteKopfHtml(ja.gesamt.quote, ja.text.quote, ja.rot, kachelKopf(`Jahr ${j}`, "jahr", "", `${QUOTE_KACHEL_NAME} Jahr ${j}`), `<small>${jp && mitGrenze() ? `Prognose Jahresende <b class="${jp.status === "ueber" ? "rot" : ""}">${einheitFest(jp.quote_ende)}</b><br>${jp.status === "ueber" ? `${einheitFest(jp.reserve + " Std.")} zu viel HO` : `${einheitFest(jp.reserve + " Std.")} (${einheitFest(tage(jp.reserve_tage))})<br>Luft bis ${KONFIG.ho_grenze}\u00a0%`}` : `${einheitFest(ja.text.ho)} HO<br>${einheitFest(ja.text.dst)} Büro`}</small>`, "", !!jp)}</div>`,
    zutun: zutunKarte(ztSicht),                                                                         // enthält auch „Attest fehlt“ (früher eigene Warnung hier)
    jahreswechsel: jahreswechselKarte(jwAntwort),
    tag: heuteKachel(tagHeute, wo.tagesziel),
    woche: wocheKachel(wo, kw),
    gleitzeit: gleitzeitKachel(gz, gv),
    urlaub: urlaubKachel(u),
    freizeit: kachel("Freizeitkonto", `<span class="saldo ${saldoKlasse(gz.freizeit_min)}">${gz.freizeit}</span>`, FREIZEIT_TEXT, "sondertage", "klein", "freizeit"),
    quote_monat: quoteKachel(qa, "monat"),
    quote_jahr: quoteKachel(qa, "jahr"),
    krank: kachel("Krank " + j, einheitFest(tage(kr.kranktage)), krankKachelZusatz(kr), "krank", "klein", "krank"),
  };
  return `<div class="dash">
    ${angebot}
    ${heuteOben}
    ${uebersichtReihe(teile, stand)}
    <div class="anordnen-link"><a href="#/einstellungen/aussehen/anordnen">${ANPASSEN_SYMBOL}Kacheln anpassen</a></div>
  </div>`;
}

