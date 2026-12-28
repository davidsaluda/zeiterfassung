"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// ---- Karte „Zu tun“ (Auftrag 18.11.2026): Hinweise vom Rechenkern (GET /api/zutun); rote und gelbe direkt unter der Karte Heute, die übrigen am Platz der Karte
// Zahl und Einheit bleiben in einer Zeile („50,07 %“, „9 Tage“): geschütztes Leerzeichen statt Leerzeichen.
const einheitFest = s => String(s).replace(/ /g, "\u00a0");
const ZUTUN_VERSION = /^\d{8}\.\d{4}$/;   // Form der Versionsnummer (update.VERSION_FORM): nur so wird sie Teil der Wiki-Adresse
const ZUTUN_TAG_ISO = /^\d{4}-\d{2}-\d{2}$/;   // nur so wird ein Wert aus „fehlend“ Teil der Adresse #/tag/<datum>/bearbeiten
const ZUTUN_TAG_WT = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"];
const ZUTUN_TAGE_SICHTBAR = 8;   // mehr fehlende Tage machen die Karte am Handy sehr hoch (22 Tage = 11 Zeilen); die älteren klappt „Alle Tage“ auf
// Fehlende Tage (e.fehlend, ISO-Daten): je Tag ein Link zum Nachtragen; ohne eigene Listenpunkte, weil zutunWeg „.zutun li[data-zutun]“ für die Zahl am Symbol zählt.
// Über ZUTUN_TAGE_SICHTBAR Tagen sind nur die letzten sichtbar, die älteren stehen verborgen davor, dahinter der Knopf „Alle Tage“.
function zutunTage(e) {
  const tage = (Array.isArray(e.fehlend) ? e.fehlend : []).filter(t => typeof t === "string" && ZUTUN_TAG_ISO.test(t));
  if (!tage.length) return "";
  const verborgen = Math.max(0, tage.length - ZUTUN_TAGE_SICHTBAR);
  const link = (t, i) => { const [j, m, d] = t.split("-"), wt = ZUTUN_TAG_WT[(new Date(Date.UTC(j, m - 1, d)).getUTCDay() + 6) % 7];
    return `<a ${i < verborgen ? "hidden " : ""}class="btn" href="#/tag/${t}/bearbeiten" data-klick="nachtragMerken" data-tag="${t}" aria-label="${wt} ${d}.${m}.${j} nachtragen">${wt} ${d}.${m}.</a>`; };
  const alle = verborgen ? `<button type="button" class="btn zt-alle" data-klick="zutunAlleTage" aria-label="Alle ${tage.length} fehlenden Tage zeigen">Alle Tage (${tage.length})</button>` : "";
  return `<div class="knoepfe zt-tage" role="group" aria-label="Fehlende Tage">${tage.map(link).join("")}${alle}</div>`;
}
// Tipp auf einen fehlenden Tag: merkt alle fehlenden Tage der Karte für „Speichern und nächster fehlender Tag“ im Tagesblatt (nachtragNehmen).
function nachtragMerken() { nachtragTage = [...document.querySelectorAll("#zutun .zt-tage [data-tag]")].map(a => a.dataset.tag); }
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
// Einträge zu einer neuen Version (mit e.version) bekommen dazu „Was ist neu?“: Seite der Version im Wiki, bei unlesbarer Nummer die Seite Neuigkeiten im Wiki.
// Hauptknopf (prim) nur mit haupt: höchstens einer je Karte (Design-Fund D1), sonst Nebenknopf.
function zutunKnopf(e, haupt) {
  if (!e.knopf) return "";
  const art = haupt ? "btn prim" : "btn";
  const neu = "version" in e ? wikiLink("Was ist neu?", "/" + (typeof e.version === "string" && ZUTUN_VERSION.test(e.version) ? "Neu-in-" + e.version : "Neuigkeiten"), ' class="btn"') : "";
  const fremd = [ZUTUN_RELEASE, ...ZUTUN_RELEASE_DATEIEN].find(z => z === e.ziel);
  if (fremd) return `<a class="${art}" href="${fremd}" target="_blank" rel="noopener noreferrer">${esc(e.knopf)}</a>` + neu;
  const merken = Array.isArray(e.fehlend) && e.fehlend.length ? ' data-klick="nachtragMerken"' : "";   // „Nachtragen“ öffnet einen fehlenden Tag (U3)
  return (ZUTUN_ZIEL.test(e.ziel || "") ? `<a class="${art}" href="${esc(e.ziel)}"${merken}>${esc(e.knopf)}</a>` : "") + neu;
}
// Menü „Ausblenden“ eines Eintrags (UX-Prüfung 05.12.2026: sonst drei Knöpfe je Eintrag): natives details mit „Später“ und „Nicht mehr zeigen“
// (das gibt es nicht für rote Einträge); der Name nennt den Eintrag, weil jede Zeile ein solches Menü hat.
function zutunMehr(e) {
  return `<details class="zt-mehr"><summary aria-label="Ausblenden: ${esc(e.text)}">Ausblenden</summary><div class="knoepfe">`
    + `<button ${kl("zutunSpaeter", e.id)}>Später</button>${e.stufe !== "rot" ? `<button ${kl("zutunAus", e.id)}>Nicht mehr zeigen</button>` : ""}</div></details>`;
}
// Stufe vor dem Text eines Eintrags: Rot und Gelb mit sichtbarem Etikett (Farbe nie allein, D2), „Hinweis“ nur für den Screenreader (sonst ein Etikett an jeder Zeile).
function zutunStufe(stufe) {
  return stufe === "info" ? `<span class="sr">${ZUTUN_STUFEN.info}: </span>` : `<span class="zt-stufe">${ZUTUN_STUFEN[stufe]}<span class="sr">:</span></span> `;
}
// Rote und gelbe Einträge stehen direkt unter der Karte Heute (Bedienung 16.12.2026, sonst erst unter dem sichtbaren Bereich), Hinweise am Platz der Karte.
const ZUTUN_DRINGEND = ["rot", "gelb"], ZUTUN_ID = "zutun", ZUTUN_HINWEISE_ID = "zutun-hinweise", ZUTUN_TITEL = "Zu tun", ZUTUN_HINWEISE_TITEL = "Hinweise";
// Teilt die sichtbaren Einträge einer Antwort in {dringend, hinweise}, beide in der Form der Antwort ({eintraege}).
function zutunTeilen(antwort) {
  const liste = zutunSichtbar(antwort), dringend = e => ZUTUN_DRINGEND.includes(e.stufe);
  return {dringend: {eintraege: liste.filter(dringend)}, hinweise: {eintraege: liste.filter(e => !dringend(e))}};
}
// Karte „Zu tun“: je Eintrag Stufe (Farbe und Etikett, zutunStufe), Text, ein Knopf zum Ziel (Hauptknopf nur beim ersten roten Eintrag) und das Menü „Ausblenden“; bei einer neuen
// Version dazu einmal die Zeile zur Erlaubnis der Android-App (zutunErlaubnis). Ohne Einträge leer. id: ZUTUN_ID, oder ZUTUN_HINWEISE_ID für die Hinweise neben der Karte oben.
function zutunKarte(antwort, id = ZUTUN_ID) {
  const liste = zutunSichtbar(antwort);
  if (!liste.length) return "";
  const erstRot = liste.find(e => e.stufe === "rot");
  const zeile = e => `<li class="zt-${e.stufe}" data-zutun="${esc(e.id)}"${zutunMitVersion(e) ? " data-version" : ""}><p>${zutunStufe(e.stufe)}${esc(e.text)}</p>${zutunTage(e)}<div class="knoepfe">`
    + `${zutunKnopf(e, e === erstRot)}${zutunMehr(e)}</div></li>`;
  return `<section class="card kachel breit zutun" id="${esc(id)}" aria-labelledby="${esc(id)}-titel"><h2 id="${esc(id)}-titel">${id === ZUTUN_ID ? ZUTUN_TITEL : ZUTUN_HINWEISE_TITEL}</h2><ul>${liste.map(zeile).join("")}${zutunErlaubnis(liste)}</ul></section>`;
}
// Eintrag zu einer neuen Version, bei der die App selbst installieren will („Updates automatisch installieren“ an).
function zutunMitVersion(e) { return "version" in e && e.auto !== false; }
// Eigene Zeile unter „Zu tun“, solange eine neue Version ansteht (Einträge mit version), „Updates automatisch installieren“ an ist (Feld auto)
// und der Android-App „Unbekannte Apps installieren“ fehlt: einmal, auch bei mehreren solchen Einträgen; ohne „Ausblenden“, sie verschwindet
// mit der Erlaubnis (updateErlaubnisPruefen in darstellung.js).
function zutunErlaubnis(liste) {
  if (!liste.some(zutunMitVersion) || !updateErlaubnisFehlt()) return "";
  return `<li class="zt-info update-erlaubnis"><p>${zutunStufe("info")}${UPDATE_ERLAUBNIS_FEHLT}</p>`
    + `<div class="knoepfe"><button type="button" ${kl("updateErlaubnisOeffnen")}>Einstellung öffnen</button></div></li>`;
}
// Nimmt einen Eintrag aus seiner Karte (ohne Neuladen), den letzten samt Karte; der Fokus geht zum nächsten Eintrag. Die Zahl am Symbol sinkt ohne neue Anfrage;
// die Zeile „Erlaubnis fehlt“ zählt nicht mit und geht mit dem letzten Versions-Eintrag.
function zutunWeg(id) {
  const li = [...document.querySelectorAll(".zutun li[data-zutun]")].find(x => x.dataset.zutun === id); if (!li) return;
  const nachbar = li.nextElementSibling || li.previousElementSibling, karte = li.closest(".zutun");
  li.remove();
  if (!karte.querySelector("li[data-version]")) karte.querySelector(".update-erlaubnis")?.remove();
  zutunZahlSetzen(document.querySelectorAll(".zutun li[data-zutun]").length);
  const naechster = nachbar?.isConnected ? nachbar : karte.querySelector("li[data-zutun]");
  if (naechster) naechster.querySelector("a, button, summary").focus(); else { karte.remove(); $("#titel").focus({preventScroll: true}); }
}
// „Später“ (7 Tage) oder „Nicht mehr zeigen“ (art "spaeter" bzw. "aus"): merkt der Dienst und synchronisiert es mit den anderen Geräten; bei Fehler bleibt der Eintrag.
async function zutunAusblenden(id, art) {
  try { await api("POST", "/zutun/ausblenden", {id, art}); } catch (e) { toastFehler(e.message); return; }
  zutunWeg(id);
}
// „Später“: blendet den Eintrag auf allen Geräten für 7 Tage aus.
function zutunSpaeter(id) { return zutunAusblenden(id, "spaeter"); }
// „Nicht mehr zeigen“: blendet den Eintrag auf allen Geräten dauerhaft aus (gibt es nicht für rote Einträge).
function zutunAus(id) { return zutunAusblenden(id, "aus"); }

// ---- Jahreswechsel (funktionen.md 4): Karte im Januar unter „Zu tun“; die Schritte kommen vom Dienst (GET /api/jahreswechsel)
const JW_STEUER = /^api\/steuer\/\d{4}\.pdf$/;                        // einziges Ziel außerhalb der Seiten: die eigene Homeoffice-Übersicht als PDF
// Bedienung eines offenen Schritts: Gleitzeit bestätigen, Steuerdatei laden (hakt ab), sonst Link zur Seite.
function jahreswechselAktion(x) {
  if (x.id === "gleitzeit") return `<div class="knoepfe"><button class="prim" ${kl("jahreswechselErledigt", "gleitzeit")}>${esc(x.knopf)}</button>${ZUTUN_ZIEL.test(x.ziel) ? `<a class="btn" href="${esc(x.ziel)}">Stand ändern</a>` : ""}</div>`;
  if (x.id === "steuer") return JW_STEUER.test(x.ziel) ? `<div class="knoepfe"><a class="btn prim" href="${esc(x.ziel)}" download ${kl("jahreswechselErledigt", "steuer")}>${esc(x.knopf)}</a></div>` : "";
  return ZUTUN_ZIEL.test(x.ziel) ? `<div class="knoepfe"><a class="btn prim" href="${esc(x.ziel)}">${esc(x.knopf)}</a></div>` : "";
}
// Karte „Jahreswechsel“: offene Schritte mit Bedienung, erledigte abgehakt (Text für den Screenreader), dazu „Ausblenden“. Ohne Antwort keine Karte.
function jahreswechselKarte(jw) {
  if (!jw) return "";
  const schritt = x => `<li class="${x.erledigt ? "jw-erledigt" : ""}"><p>${x.erledigt ? `<span class="jw-haken" aria-hidden="true">✓</span><span class="sr">Erledigt: </span>` : ""}${esc(x.text)}</p>${x.erledigt ? "" : jahreswechselAktion(x)}</li>`;
  return `<section class="card kachel breit jahreswechsel" id="jahreswechsel" aria-labelledby="jw-titel"><h2 id="jw-titel">Jahreswechsel ${Number(jw.jahr)}/${Number(jw.jahr) + 1}</h2>
    <ul>${jw.schritte.map(schritt).join("")}</ul><div class="knoepfe"><button ${kl("jahreswechselErledigt", "aus")}>Ausblenden</button></div></section>`;
}
// Hakt einen Schritt ab („Stimmt“, Steuerdatei) oder blendet die Karte aus (id „aus“).
async function jahreswechselErledigt(id) {
  try { await api("POST", "/jahreswechsel/erledigt", {id}); } catch (e) { toastFehler(e.message); return; }
  zeigen();
}

// ---- Kacheln Heute, Diese Woche, Gleitzeit und Urlaub (Entscheidung des Entwicklers 24.11.2026): eine Angabe je Zeile, Zahl und Einheit nie getrennt
const HEUTE_KEIN_DIENST = "Heute abwesend", KEIN_ARBEITSTAG = "Kein Arbeitstag", HEUTE_FREI = "Frei", ZAEHLT_FREIZEIT = "zählt zum Freizeitkonto", FREIZEIT_TEXT = "Arbeit an Wochenende und Feiertag";
// Saldo mit Vorzeichen in seiner Farbe; id und data-min (ohne laufende Uhr) braucht uebersichtLaufend zum Weiterzählen.
const saldoLive = (id, min) => `<span id="${id}" class="saldo ${saldoKlasse(min + laufendeMinuten())}" data-min="${min}">${zeitText(min + laufendeMinuten(), true)}</span>`;
// Gebuchte Minuten mit laufender Uhr, Element mit id und data-min (gleitzeitLaufend zählt weiter).
const istLive = (id, min) => `<span id="${id}" data-min="${min}">${zeitText(min + laufendeMinuten())}</span>`;
// Zeichen des längsten Stücks der Art (Wort, an der Fuge mit Trennstrich): Die Schrift in der Kachel richtet sich danach (start.css), damit
// kein Stück mitten umbricht; meist bleibt sie so groß wie „Frei“.
const laengstesStueck = art => Math.max(...ARTEN[art].replace(ART_FUGE, "$1- $2").split(/\s+/).map(w => w.length));
// Art groß mit weichem Trennzeichen an der Wortfuge („Freizeit-|ausgleich“): Bei großer Schrift passt das Wort nicht in die Karte; die Silbentrennung
// des Browsers (hyphens:auto) fehlt ohne Wörterbuch, der Notbruch (overflow-wrap) trennte sonst mitten in der Silbe (Debugging 30.11.2026).
const ART_FUGE = /(Erholungs|Freizeit|Sonder|Familien|Dienst|Ange)(urlaub|ausgleich|tag|befreiung|sparter)/;
const artGross = art => esc(ARTEN[art]).replace(ART_FUGE, "$1\u00ad$2");
// Ist der Tag eine Abwesenheit mit eigener Art (Urlaub, Gleittag, Krank …)? „Krank im Dienst“ ist ein Arbeitstag mit Auffüllung.
const tagAbwesend = t => !!t.art && t.art !== "krank_dienst" && t.art in ARTEN;
// Zeile „Saldo heute“ der Kachel Heute, zählt mit der laufenden Uhr (uebersichtLaufend).
const saldoHeute = t => `<span class="etikett">Saldo heute</span> ${saldoLive("gz-saldo-tag", t.saldo_min || 0)}`;
// Satz des Kerns („Bis 16:12 für dein Tagessoll“, „Noch 07:58 bis Tagessoll“) mit id und Saldo ohne Uhr, damit uebersichtLaufend ihn mit der laufenden
// Uhr weiterzählt („Noch …“, data-noch: ohne Gehen-Zeit) und beim Erreichen des Solls auf „Tagessoll erreicht“ umschaltet, ohne den Live-Stand neu zu zeichnen.
const zielSatz = (t, z) => z?.satz ? `<span${z.gehen ? "" : " data-noch"} id="gz-ziel-tag" data-min="${t.saldo_min || 0}">${esc(z.satz)}</span>` : "";
// Fortschrittsbalken unter der großen Zahl (Plan 09.12.2026, D1): ist von soll Minuten, höchstens voll; nur ein Bild (aria-hidden), die Werte stehen als
// Text daneben (ist zählt Auffüllung und Dienstbefreiung mit wie der Saldo, kann also über der gearbeiteten Zahl liegen). live: die laufende Uhr zählt mit (fortschrittLaufend in stempeluhr.js liest data-min und data-soll). Ohne Soll kein Balken.
function fortschritt(ist, soll, live) {
  if (!(soll > 0)) return "";
  return `<div class="k-balken" aria-hidden="true" data-min="${ist}" data-soll="${soll}"${live ? " data-live" : ""}><i data-stil="${fortschrittBreite(ist + (live ? laufendeMinuten() : 0), soll)}"></i></div>`;
}
// Zeilen „Nächster Arbeitstag“ und „Mo 14.12. · Soll 08:00“ (am Stück, bricht nie mitten) aus dem Feld naechster des Tagesziels (Server, N17 a);
// leer ohne nächsten Arbeitstag.
const naechsterZeile = z => z?.naechster ? `Nächster Arbeitstag<br><span class="am-stueck">${esc(z.naechster.tag)} · Soll ${esc(z.naechster.soll)}</span>` : "";
// Freier Tag ohne Arbeit und ohne Uhr seit heute: „Frei“ groß statt „00:00“ (N17 a), sonst zählt die Kachel die Zeit wie an einem Arbeitstag.
const freiOhneArbeit = t => !t.ist_min && !(stempelDaten?.laeuft && stempelDaten.start_datum === t.datum);
// Kachel „Heute“ (Ziel: Zeit › Tag heute). t: Tag heute aus GET /woche, z: „tagesziel“ derselben Antwort.
// Abwesenheit: Art groß, „bis Fr 18.12.“ und der nächste Arbeitstag; freier Tag ohne Arbeit und Uhr: „Frei“, Feiertag, nächster Arbeitstag mit Soll
// (N17 a); Wochenende/Feiertag mit Arbeit oder Uhr: gearbeitet groß, kein Saldo; Arbeitstag: gearbeitet, Tagessoll, Saldo heute, Satz des Kerns. Saldo nur
// mit Modul Gleitzeit. Gearbeitet und Saldo zählen mit der laufenden Uhr, an Arbeitstagen auch der Balken zum Tagessoll (Skizze 09.12.2026); der Balken
// zählt wie Saldo und Satz mit Auffüllung „Krank im Dienst“ und Dienstbefreiung (ist_soll_min).
function heuteKachel(t, z) {
  widgetTagMelden(t);
  const gz = modulAn("gleitzeit");
  let wert, zeilen;
  if (tagAbwesend(t)) [wert, zeilen] = [`<span class="k-art" data-stil="--zeichen:${laengstesStueck(t.art)}">${artGross(t.art)}</span>`, [z?.abwesend_bis ? `bis ${esc(z.abwesend_bis)}` : "", naechsterZeile(z)]];
  else if (!t.soll_min && freiOhneArbeit(t)) [wert, zeilen] = [HEUTE_FREI, [t.feiertag ? esc(t.feiertag) : "", naechsterZeile(z) || KEIN_ARBEITSTAG]];
  else if (!t.soll_min) [wert, zeilen] = [istLive("gz-tag", t.ist_min || 0), [modulAn("freizeit") && z?.freizeit ? `${KEIN_ARBEITSTAG} · ${ZAEHLT_FREIZEIT}` : KEIN_ARBEITSTAG, gz && !t.frei && !t.vor_beginn && t.ist_min ? saldoHeute(t) : ""]];
  else [wert, zeilen] = [istLive("gz-tag", t.ist_min || 0), [`von ${einheitFest(zeitText(t.arbeit_min || 0))} Tagessoll`, gz ? saldoHeute(t) : "", zielSatz(t, z)]];
  const balken = !tagAbwesend(t) && t.soll_min ? fortschritt(t.ist_soll_min ?? t.ist_min ?? 0, t.arbeit_min, true) : "";
  return kachel("Heute", wert, [...zeilen, feierabendKachel(t.datum)].filter(Boolean).join("<br>"), `tag/${t.datum}`, "k-tag", "", balken);
}
// Kachel „Diese Woche“: Ist der KW groß, Balken zum Wochensoll (Skizze 09.12.2026; Ist des Wochenziels mit Auffüllung und Dienstbefreiung wie die
// Seite Woche), Wochensoll, Saldo bis heute (Modul Gleitzeit; die Karte der Seite Woche nennt den Saldo der ganzen Woche).
// Ist und Saldo z\u00e4hlen die laufende Uhr nur mit, wo es die Karte der Seite Woche auch tut (uhrZaehltInWoche); sonst feste Werte ohne id (kein Takt).
function wocheKachel(wo, kw) {
  const gz = modulAn("gleitzeit"), live = uhrZaehltInWoche(wo.tage);
  const saldo = live ? saldoLive("gz-saldo-kw", wo.saldo_min) : `<span class="saldo ${saldoKlasse(wo.saldo_min)}">${zeitText(wo.saldo_min, true)}</span>`;
  const zeilen = [`von ${einheitFest(wo.soll_woche)} in KW\u00a0${kw}`, gz ? `<span class="etikett">Saldo bis heute</span> ${saldo}` : ""];
  const balken = fortschritt(wo.wochenziel?.ist_min ?? wo.ist_min, wo.wochenziel?.soll_min, live);
  return kachel("Diese Woche", live ? istLive("gz-kw", wo.ist_min) : zeitText(wo.ist_min), zeilen.filter(Boolean).join("<br>"), "woche", "k-woche", "woche", balken);
}
// Kachel „Gleitzeit“: Konto groß, „Stand heute“, Kappung, darunter genau der Gleitzeit-Verlauf der Karte der Seite Woche (letzte 3 Wochen, Wunsch 25.11.2026;
// gv: gleitzeitVerlauf("woche", …, true), null ohne Bild). Bild (aria-hidden) als eigenes Kind #gz-kachel, Satz für den Screenreader im Zusatz.
function gleitzeitKachel(gz, gv) {
  const [bild, text] = gv ? gzKachelBild(gv) : ["", ""];
  const [verlauf, satz] = bild ? [`<div class="mv" id="gz-kachel">${bild}</div>`, `<span class="sr" id="gz-kachel-satz">${text}</span>`] : ["", ""];
  const konto = gz.konto_min + laufendesKonto();                  // läuft mit der Uhr wie „Heute“ (gzKachelLaufend)
  return kachel("Gleitzeit", `<span id="gz-konto" class="saldo ${saldoKlasse(konto)}" data-min="${Number(gz.konto_min)}" data-gezeigt="${Number(konto)}">${laufendesKonto() ? gzSaldo(konto) : esc(gz.konto)}</span>`, `Stand heute${gz.kappung ? `<br>${esc(gz.kappung.text)}` : ""}${satz}`, WOCHE_GLEITZEIT, "k-gleitzeit", "gleitzeit", verlauf);
}
// Kachel „Urlaub“: Rest groß, „von 39 übrig“, Gleittage und Familientage je eine Zeile (nur mit ihrem Modul).
function urlaubKachel(u) {
  const zeilen = [`von ${komma(u.anspruch + u.uebertrag)} übrig`, modulAn("gleittage") ? `Gleittage ${u.gleittage_rest} von ${u.gleittage_max}` : "",
    u.familientage_aktiv && modulAn("familientage") ? `Familientage ${u.familientage_rest} von ${u.familientage_max}` : ""];
  return kachel("Urlaub", einheitFest(tage(u.rest)), zeilen.filter(Boolean).join("<br>"), "urlaub", "", "urlaub");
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
// ---- Notiz zum Tag in der Karte Heute (Entscheidung des Entwicklers 16.12.2026): Textknopf mit der Anmerkung von heute, ein Tipp öffnet ein Feld in der Karte.
// Gespeichert wird über PUT /tag wie im Tag-Blatt (Grenzen und Prüfung im Dienst); der Tag geht dafür unverändert mit, nur die Anmerkung ist neu.
const HEUTE_NOTIZ = "Notiz", HEUTE_NOTIZ_NAME = "Notiz zu heute", HEUTE_NOTIZ_GESPEICHERT = "Notiz gespeichert.";
// Symbol (Stift) am Knopf der Notiz; nur Bild, der Name steht im Text.
const NOTIZ_SYMBOL = `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 20h4L19 9l-4-4L4 16v4zM13 7l4 4"/></svg>`;
const HEUTE_NOTIZ_IM_BLATT = "Diesen Tag mit Homeoffice und Büro in einem Kommen–Gehen änderst du im Tag-Blatt.";
// GET /woche der Kalenderwoche von tag, ab Werk heute (Live-Stand und Notiz von heute).
function heuteWocheLaden(tag = heute) {
  const [kwJ, kw] = kwJahr(tag);
  return api("GET", `/woche/${kwJ}/${kw}`);
}
// Nutzlast für PUT /tag: Tag z aus GET /woche wie gespeichert, dazu die neue Anmerkung. Wie im Tag-Blatt geht ein einzelnes Kommen–Gehen als Uhrzeiten und
// Stunden ohne Uhrzeit als Summe je Ort mit (als Einträge gespeichert, stünden sie danach in Monat und Nachweis einzeln), mehrere Blöcke mit Uhrzeit und
// einer mit echten Minuten der Zeitumstellung als Einträge (eintragDaten; der Index hinter dem letzten ändert keinen).
function heuteNotizDaten(z, notiz) {
  const {eintraege = [], ...tag} = eintragDaten(z, z.eintraege?.length || 0, null), [erster] = eintraege;
  const summe = art => hhmm(eintraege.filter(b => b.art === art).reduce((s, b) => s + dauerMinuten(b.dauer), 0));
  const zeit = eintraege.length === 1 && erster.kommen && !erster.echt ? {ho: "", dst: "", kommen: erster.kommen, gehen: erster.gehen, pause: erster.pause, ort: erster.art}
    : eintraege.some(b => b.kommen) ? {eintraege} : eintraege.length ? {ho: summe("ho"), dst: summe("dst"), kommen: "", gehen: "", pause: ""} : {};
  return {datum: z.datum, ...tag, ...zeit, notiz};
}
// Zeit ohne einzelne Einträge (Homeoffice und Büro in einem Kommen–Gehen): Ort und Pause stehen nicht verlustfrei in der Tageszeile, die Notiz geht dort übers Tag-Blatt.
const notizNurImBlatt = z => z.ist_min > 0 && !z.eintraege?.length;
// Knopf mit der ersten Zeile der Anmerkung (sonst „Notiz“; zu lang kürzt start.css mit …) und das verborgene Feld der Karte Heute; t: Tag heute aus GET /woche.
// „Speichern“ ohne prim: Die Karte hat genau einen Hauptknopf (Kommen bzw. Gehen).
function heuteNotizHtml(t) {
  const notiz = t.notiz || "", kurz = notiz.split("\n")[0].trim();
  const name = kurz ? `${HEUTE_NOTIZ_NAME}: ${esc(kurz)}. Ändern` : `${HEUTE_NOTIZ_NAME} schreiben`;
  return `<div class="hk-notiz"><button type="button" class="leise" id="hk-notiz-knopf"${notizNurImBlatt(t) ? " data-blatt" : ""} aria-label="${name}">${NOTIZ_SYMBOL}<span>${kurz ? esc(kurz) : HEUTE_NOTIZ}</span></button>
      <div id="hk-notiz-form" role="group" aria-labelledby="hk-notiz-titel" hidden><label for="hk-notiz-text" id="hk-notiz-titel">${HEUTE_NOTIZ_NAME}</label><input type="text" id="hk-notiz-text" autocomplete="off" maxlength="${NOTIZ_MAX}" value="${esc(notiz)}" data-gespeichert="${esc(notiz)}" data-datum="${esc(t.datum)}">
      <div id="hk-notiz-fehler"></div><div class="knoepfe"><button id="hk-notiz-ok">Speichern</button><button type="button" class="leise" id="hk-notiz-zu">Abbrechen</button></div></div></div>`;
}
// Bindet Knopf und Feld der Notiz nach dem Zeichnen: Tipp öffnet (bei einem Tag nur fürs Tag-Blatt das Blatt), Enter speichert, Escape und Abbrechen verwerfen.
function heuteNotizBinden() {
  const knopf = $("#hk-notiz-knopf");
  if (!knopf) return;
  knopf.onclick = () => knopf.dataset.blatt !== undefined ? tagBearbeiten(zeitHeuteIso()) : heuteNotizZeigen(true);
  $("#hk-notiz-ok").onclick = gesperrt(heuteNotizSpeichern);
  $("#hk-notiz-zu").onclick = () => heuteNotizZeigen(false);
  $("#hk-notiz-text").onkeydown = e => {
    if (e.key === "Enter") { e.preventDefault(); $("#hk-notiz-ok").click(); }
    else if (e.key === "Escape") heuteNotizZeigen(false);
  };
}
// Öffnet das Feld (mit fokus: Fokus hinein) oder schließt es ohne Speichern: Text zurück auf den gespeicherten, Meldung weg, Fokus auf den Knopf.
function heuteNotizZeigen(auf, fokus = true) {
  const knopf = $("#hk-notiz-knopf"), feld = $("#hk-notiz-text");
  knopf.hidden = auf; $("#hk-notiz-form").hidden = !auf;
  if (auf) { if (fokus) feld.focus(); return; }
  feld.value = feld.dataset.gespeichert; $("#hk-notiz-fehler").replaceChildren(); delete $("#inhalt").dataset.geaendert;
  knopf.focus();
}
// Die offene, geänderte Notiz der Karte Heute {datum, text, fokus} oder null (fokus: Das Feld hatte den Fokus): Sie überlebt das Neuzeichnen der Seite (Kommen, Gehen, Sync während des Tippens).
function heuteNotizOffen() {
  const feld = $("#hk-notiz-text");
  return feld && !$("#hk-notiz-form").hidden && feld.value !== feld.dataset.gespeichert ? {datum: feld.dataset.datum, text: feld.value, fokus: document.activeElement === feld} : null;
}
// Öffnet das Feld nach dem Neuzeichnen wieder mit dem getippten Text, wenn es noch derselbe Tag ist.
function heuteNotizWiederOeffnen(offen) {
  if (!offen || $("#hk-notiz-text")?.dataset.datum !== offen.datum) return;
  heuteNotizZeigen(true, offen.fokus); $("#hk-notiz-text").value = offen.text; $("#inhalt").dataset.geaendert = 1;   // Neuzeichnen löschte das Merkmal, kein Eingabeereignis setzt es neu
}
// Speichert die Notiz von heute mit dem frischen Stand des Tages (GET /woche): Kommen, Gehen oder ein Sync seit dem Zeichnen bleiben erhalten.
// Es gilt der Tag des Felds (data-datum): Über Mitternacht begonnen, bekäme sonst der neue Tag die Notiz.
// Rückgängig wie im Tag-Blatt; Fehler stehen am Feld, die Eingabe bleibt. Rückgabe true, wenn gespeichert.
async function heuteNotizSpeichern() {
  const feld = $("#hk-notiz-text"), {datum} = feld.dataset;
  try {
    const z = (await heuteWocheLaden(isoZuDatum(datum))).tage.find(x => x.datum === datum);
    if (notizNurImBlatt(z)) { formFehler($("#hk-notiz-fehler"), HEUTE_NOTIZ_IM_BLATT, {feld}); return false; }
    const r = await api("PUT", "/tag", heuteNotizDaten(z, feld.value));
    rueckgaengigZeigen(r, HEUTE_NOTIZ_GESPEICHERT) || toast(HEUTE_NOTIZ_GESPEICHERT);
    feld.dataset.gespeichert = feld.value; // sonst hielte das Neuzeichnen die Notiz für ungespeichert und öffnete das Feld wieder
    await zeigen();
    $("#hk-notiz-knopf")?.focus({preventScroll: true});
    return true;
  } catch (e) { formFehler($("#hk-notiz-fehler"), e.message, {feld}); return false; }
}
// Karte „Heute“ oben auf dem Live-Stand (Hauptkarte, Plan 09.12.2026, D1): Datum, Lage, ein Hauptknopf Kommen bzw. „Gehen (14:32)“ (öffnet das Blatt, mit nur einem Ort bucht er sofort: hauptKnopfAktion; Uhrzeit von jetzt, gehenLaufend in stempeluhr.js hält sie aktuell),
// bei laufender Uhr „Pause“ (wie im Blatt, auch nicht bei vergessenem Gehen: gehenNachtragen; UX-Prüfung 05.12.2026), „Beginn korrigieren“ (nur wenn erlaubt), mit nur einem Ort „Stempeluhr“ (Blatt), „Heute eintragen“, diese als Textknöpfe (leise); ohne Modul Stempeluhr ist „Heute eintragen“ der Hauptknopf.
// Darunter die Notiz von heute (heuteNotizHtml; mitNotiz false neben der Einrichtung: eine Notiz machte die App „nicht leer“) und bei laufender Uhr der Hinweis
// zur Pflichtpause (pausenleiste.js). artInKachel: Die Kachel Heute ist sichtbar und zeigt die Art (heuteLage).
function heuteKarte(st, he, t, datum, artInKachel = false, mitNotiz = true) {
  const korrektur = st.laeuft && beginnKorrigierbar() ? `<button class="leise"${md("stempel")} ${kl("beginnKorrigieren")}>Beginn korrigieren</button>` : "";
  const blattKnopf = einOrt() && modulAn("stempel") ? `<button class="leise" id="hk-blatt" ${kl("stempelBlatt")}>Stempeluhr</button>` : "";   // der Hauptknopf bucht dann sofort
  const pause = st.laeuft && !gehenNachtragen() ? `<button class="leise"${md("stempel")} id="hk-pause" ${kl("pauseMachen")}>${STEMPEL_PAUSE}</button>` : "";
  return `<div class="card kachel heute-karte"><span>${datum}</span><div>${heuteLage(st, he, t, artInKachel)}</div>
      <div class="knoepfe"><button class="prim"${md("stempel")} id="hk-gehen" ${kl(hauptKnopfAktion())} aria-label="${esc(hauptKnopfName(st))}">${esc(stempelKnopf(st))}</button>${pause}${korrektur}${blattKnopf}<button class="${modulAn("stempel") ? "leise" : "prim"}" ${kl("heuteEintragen")} title="Heute eintragen (N)" aria-keyshortcuts="N">Heute eintragen</button></div>${mitNotiz ? heuteNotizHtml(t) : ""}${st.laeuft ? pflichtHinweisHtml() : ""}</div>`;
}

// Quote-Karten des Live-Stands (Plan 09.12.2026, D2; vorher je Zeitraum Ampel und Ring als zwei Kacheln): am Computer links Monat, rechts Jahr
const QUOTE_KACHELN = ["quotekarte_monat", "quotekarte_jahr"];
const QUOTE_KACHEL_NAME = "HO-Quote";                                   // Name des Links: „HO-Quote November“ (enthält das sichtbare „Quote November“)
const QUOTE_TRENNER = " · ";
// Karte eines Zeitraums (art „monat“ oder „jahr“; Klasse q-<art>: Spalte in start.css): Ring links (nur mit zwei Orten; Anteil, Text, rot, Grenze),
// daneben Titel als Link (Titel, Ziel, Name für den Screenreader), Ampel (Wort mit Zeichen und Satz, nur mit Grenze, quoteAmpelHtml) und die Zahlen in
// kurzen Zeilen (quoteZeilen, N17 c); Ampel und Zahlen beschreiben den Link (aria-describedby). Mit einem Ort leer (ohne Ring; die Ampel gibt es nur mit Grenze, also zwei Orten). Die Ringfarbe folgt der Ampel
// (grundlage.css), auch wenn der Takt sie umstellt. Den Ring hat mit zwei Orten auch die Jahreskarte ohne Prognose (jahr_prognose null, wenn
// hochrechnung keine liefert): Die Ist-Quote steht auch ohne Hochrechnung fest, wie im Monat (vorher nur mit Prognose).
function quoteKarte(art, [titel, ziel, name], ampel, zahlen, [q, quote, rot, grenze]) {
  if (einOrt()) return "";
  const id = `qk-${art}`, kopf = `${kachelKopf(titel, ziel, id, name)}<div id="${id}-w">${ampel}</div>`;
  return `<div class="card kachel klickbar quote q-${art}">${quoteKopfHtml(q, quote, rot, kopf, `<small id="${id}-z">${quoteZeilen(zahlen)}</small>`, "", true, grenze)}</div>`;
}
// Zahlen einer Quote-Karte als kurze Zeilen (N17 c): je Zeile ihre Angaben mit Trennern, leere Zeilen fallen weg.
const quoteZeilen = zeilen => zeilen.map(z => z.filter(Boolean).join(QUOTE_TRENNER)).filter(Boolean).join("<br>");
// Zahlen der Monatskarte als Zeilen (quoteZeilen): HO und Büro (mit zwei Orten), mit Grenze darunter, wie viel HO noch möglich ist (Dauer, in Klammern
// Tage und Stunden).
function quoteZahlenMonat(mo, ho) {
  const rest = mitGrenze() ? `noch ${einheitFest(ho.monat_block.rest)} HO möglich (${einheitFest(tage(ho.monat_block.rest_tage))} und ${einheitFest(ho.monat_block.rest_tage_std)})` : "";
  return [einOrt() ? [] : [`${einheitFest(mo.text.ho)} HO`, `${einheitFest(mo.text.dst)} Büro`], [rest]];
}
// Zahlen der Jahreskarte als Zeilen (quoteZeilen): mit Prognose und Grenze die Quote am Jahresende (Farbe nach der Ampel des Jahres in qa, quoteFarbe),
// darunter die Luft bis zur Grenze (oder zu viel HO), sonst (auch ohne gearbeiteten Tag, endeOffen) HO und Büro.
function quoteZahlenJahr(ja, qa) {
  const jp = ja.jahr_prognose;
  if (!jp || !mitGrenze() || endeOffen(jp)) return [einOrt() ? [] : [`${einheitFest(ja.text.ho)} HO`, `${einheitFest(ja.text.dst)} Büro`]];
  const ende = [`Prognose Jahresende <b class="${esc(quoteFarbe(qa, "jahr", jp.status === "ueber"))}">${einheitFest(jp.quote_ende)}</b>`];
  if (jp.status === "ueber") return [ende, [`${einheitFest(jp.reserve + " Std.")} zu viel HO`]];
  return [ende, [`${einheitFest(jp.reserve + " Std.")} (${einheitFest(tage(jp.reserve_tage))})`, `Luft bis ${jp.grenze ?? KONFIG.ho_grenze}\u00a0%`]];
}
// Inhalt der beiden Quote-Karten (je [Ampel, Zahlen, Ring-Werte] für quoteKarte): mit laufender Uhr aus den Karten des Dienstes (qa.karte, qa.jahr.karte,
// Auftrag 14.12.2026, E2), sonst aus Monat (mo), HO-Rest (ho) und Jahr (ja) der Seite; beide haben dieselbe Form wie diese Antworten. Rot im Ring nur,
// wo die Ampel es auch ist (quoteFarbe).
function startQuoteDaten(qa, mo, ho, ja) {
  const km = qa?.karte, jl = qa?.jahr?.karte || ja, ml = km || mo;
  return {monat: [quoteAmpelHtml(qa, "monat"), quoteZahlenMonat(ml, km || ho), [ml.summe.quote, ml.text.quote, quoteFarbe(qa, "monat", ml.rot) === "rot"]],
    jahr: [quoteAmpelHtml(qa, "jahr"), quoteZahlenJahr(jl, qa), [jl.gesamt.quote, jl.text.quote, quoteFarbe(qa, "jahr", jl.rot) === "rot", jl.jahr_prognose?.grenze]]};
}
// Teile der Quote-Karten für den Takt (quoteLiveSetzen): je Karte Ring (ersetzt), Ampel und Zeilen, aus startQuoteDaten.
const startQuoteTeile = qd => Object.fromEntries(Object.entries(qd).flatMap(([art, [ampel, zahlen, werte]]) => [
  [art + "-ring", [`#inhalt .quote.q-${art} .ring`, ring(...werte), true]], [art + "-ampel", [`#qk-${art}-w`, ampel]], [art + "-zeilen", [`#qk-${art}-z`, quoteZeilen(zahlen)]]]));
// Gruppen des Live-Stands (Plan 09.12.2026, D1): direkt aufeinander folgende Kacheln einer Gruppe stehen in einer Hülle, die start.css (Block „Layout
// des Live-Stands“) als Reihe setzt: Kennzahlen Heute, Woche, Gleitzeit; Quote Monat und Jahr; Konten Urlaub, Krank, Freizeitkonto als eine Karte.
// Umsortiert wird nicht: Die Folge bleibt die der Anordnung (schmal, am Handy und für den Screenreader).
const UEBERSICHT_GRUPPEN = {kennzahlen: ["tag", "woche", "gleitzeit"], quote: QUOTE_KACHELN, konten: ["urlaub", "krank", "freizeit"]};
const GRUPPE_KARTE = {konten: "card kachel"};                         // Gruppen, die selbst als eine Karte erscheinen (ihre Kacheln ohne eigenen Rahmen)
const gruppeVon = id => Object.keys(UEBERSICHT_GRUPPEN).find(g => UEBERSICHT_GRUPPEN[g].includes(id));
// Ob es die Kachel id gibt (Modul an usw., UEBERSICHT_KACHELN); Kacheln ohne Eintrag dort (Einrichtung, Demo) gibt es immer.
const kachelDa = id => UEBERSICHT_KACHELN.find(k => k.id === id)?.da() ?? true;
// HTML der Karten in der gemerkten Folge ohne ausgeblendete, leere und solche, die es nicht gibt (Modul aus: sonst zählte die Hülle eine Spalte zu viel);
// benachbarte Kacheln einer Gruppe in ihrer Hülle (gruppeVon) mit ihrer Anzahl als --anzahl (Spalten je Reihe in start.css, ganze Pixel).
function uebersichtReihe(teile, stand) {
  const ids = stand.folge.filter(id => !stand.aus.includes(id) && teile[id] && kachelDa(id)), html = [];
  for (let i = 0; i < ids.length; i++) {
    const g = gruppeVon(ids[i]);
    if (!g) { html.push(teile[ids[i]]); continue; }
    let ende = i;
    while (ende < ids.length && gruppeVon(ids[ende]) === g) ende++;
    const teil = ids.slice(i, ende);
    html.push(`<div class="${[GRUPPE_KARTE[g], "kachelreihe", "kachelreihe-" + g].filter(Boolean).join(" ")}" data-stil="--anzahl:${ende - i}">${teil.map(id => teile[id]).join("")}</div>`);
    i = ende - 1;
  }
  return html.join("");
}

// ---- Live-Stand (Startseite der App)
// ---- Erster Start (funktionen.md 6.1): Karte „Erster Start“ statt eines sperrenden Dialogs. Die Person kann weg und wiederkommen; Wahl und
// Eingaben bleiben bis zum Neuladen in EINRICHTUNG. Schritt 0 fragt nach einem anderen Gerät, 1 Vorlage, 2 Bundesland, 3 Arbeitszeit, 4 Grenze, 5 Urlaub,
// 6 seit wann (Usability 09.12.2026, U5: wer mitten im Jahr beginnt, fand die Startwerte nicht).
let EINRICHTUNG = null;                                               // {schritt, pr: Antwort von GET /api/profile, werte: Eingaben der Schritte}
const EI_WERKTAGE = ["Mo", "Di", "Mi", "Do", "Fr"];
const EI_SEIT = [["heute", "Ab heute"], ["jahresbeginn", "Seit Jahresbeginn"]], EI_SEIT_VORGABE = "heute";   // Werte wie db.EINRICHTUNG_SEIT; „ab heute“ ändert nichts an den Daten
const EI_ZU_STARTWERTEN = "startwerte", EI_STARTWERTE_ZIEL = "#/einstellungen/person";   // „Fertig, dann zu den Startwerten“: erst speichern, dann dorthin
const EI_WOCHENSTUNDEN = 40, EI_GRENZE = 80, EI_URLAUBSTAGE = 30, EI_DIENST = "angestellt", EI_DIENST_BEAMTE = "beamte_by";   // Vorgaben, wenn weder Eingabe noch Regel einen Wert haben (wie konfig.STANDARD)
// Meldungen des Dienstes zu PUT /konfig nennen das Feld nur im Text (konfig.EINSTELLUNG_NAMEN): Textanfang, Schritt und Feld der Einrichtung
const EI_FEHLER_FELD = [["Bundesland", 2, "#ei-bl"], ["Wochenstunden", 3, "#ei-ws"], ["Arbeitstage", 3, "#ei-tage"], ["HO-Grenze", 4, "#ei-grenze"], ["Urlaubstage", 5, "#ei-ut"]];
// Schritte mit Zahl, die diese Person sieht: Vorlage nur bei mindestens zwei aktiven, Grenze nur im Modus „mit Grenze“.
function einrichtungSchritte() {
  return [...(einrichtungVorlagen().length >= 2 ? [1] : []), 2, 3, ...(hoModus() === "grenze" ? [4] : []), 5, 6];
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
  if (schritt === 6) return ["Seit wann erfasst du hier?", einrichtungSeitHtml(w("seit") || EI_SEIT_VORGABE)];
  return ["Wie viele Urlaubstage hast du im Jahr?", `<label for="ei-ut">Urlaubstage pro Jahr</label>${stepper("ei-ut", w("urlaub_tage") === "" ? "" : Number(w("urlaub_tage") ?? EI_URLAUBSTAGE), 1, 0)}`];
}
// Teile der Startwerte für den Hinweis in Schritt 6, nur bei eingeschaltetem Modul (leer: immer).
const EI_STARTWERTE_TEILE = [["", "Zeiten"], ["urlaub", "Urlaub"], ["krank", "Kranktage"]];
// Aufzählung der Startwerte-Teile, die bei den eingeschalteten Modulen gelten, etwa „Zeiten, Urlaub, Kranktage“.
function einrichtungStartwerteTeile() {
  return EI_STARTWERTE_TEILE.filter(([modul]) => !modul || modulAn(modul)).map(([, name]) => name).join(", ");
}
// Schritt 6: Wahl „Ab heute“ (Vorgabe) oder „Seit Jahresbeginn“ als Optionsfelder, dazu der Weg zu den Startwerten für die Zeit vor heute.
// Kein Link dorthin: Er verließe die Einrichtung vor dem Speichern, nach dem ersten Eintrag käme sie nicht wieder und die Eingaben wären weg.
function einrichtungSeitHtml(wahl) {
  return `<div class="tage-wahl" id="ei-seit" role="radiogroup" aria-labelledby="ei-titel">${EI_SEIT.map(([v, t]) => `<label><input type="radio" name="ei-seit" value="${v}"${v === wahl ? " checked" : ""}>${t}</label>`).join("")}</div>
    <p class="hinweis">Ab heute: Deinen Stand dieses Jahres bis gestern (${einrichtungStartwerteTeile()}) trägst du als Startwerte ein (${esc(weg("einstellungen", "person"))}). Seit Jahresbeginn: Du trägst die Tage seit dem 01.01. selbst nach.</p>
    <div class="knoepfe"><button type="button" ${kl("einrichtungFertig", EI_ZU_STARTWERTEN)}>Fertig, dann zu den Startwerten</button></div>`;
}
// Karte „Erster Start“ für den aktuellen Schritt: Titel, Zähler „Schritt 2 von 5“ (ohne Schritt 0) als Hinweis, die Frage des Schritts (Fokus beim Wechsel),
// Kopf und Knöpfe wie „Synchronisieren einrichten“ (D36): Zurück und Überspringen als Textknöpfe, Weiter bzw. Fertig als Hauptknopf zuletzt (im Web rechts).
function einrichtungKarte() {
  const s = EINRICHTUNG.schritt, folge = einrichtungSchritte(), nr = folge.indexOf(s) + 1, [titel, felder] = einrichtungInhalt(s);
  const weiter = s === 1 && !EINRICHTUNG.pr?.gewaehlt ? "" : s === folge.at(-1) ? `<button class="prim" ${kl("einrichtungFertig")}>Fertig</button>` : `<button class="prim" ${kl("einrichtungWeiter")}>Weiter</button>`;
  return `<section class="card kachel breit einrichtung" id="einrichtung" aria-labelledby="ei-kopf"><h2 id="ei-kopf">Erster Start</h2>${nr ? `<p class="hinweis">Schritt ${nr} von ${folge.length}</p>` : ""}
    <div><p id="ei-titel" tabindex="-1">${titel}</p>${felder}</div><div id="ei-fehler"></div>
    <div class="knoepfe">${nr > 0 ? `<button class="leise" ${kl("einrichtungZurueck")}>Zurück</button>` : ""}<button class="leise" ${kl("einrichtungUeberspringen")}>Überspringen</button>${nr > 0 ? weiter : ""}</div></section>`;
}
// Holt die Karte, wenn der Dienst die Einrichtung anbietet (leere App, keine Demo, kein Synchronisieren, noch nicht erledigt); sonst leer.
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
  if ($("#ei-grenze")) w.ho_grenze = zahlFeld("#ei-grenze");
  if ($("#ei-ut")) w.urlaub_tage = zahlFeld("#ei-ut");
  if ($("#ei-seit")) w.seit = $("#ei-seit input:checked")?.value || EI_SEIT_VORGABE;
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
// Schließt die Einrichtung ab: Demo-Angebot neu fragen (es hängt an der Wahl), Live-Stand neu.
async function einrichtungEnde(text) {
  EINRICHTUNG = null; DEMO = await api("GET", "/demo").catch(() => DEMO);
  if (text) toast(text);
  seitenCacheLeeren(); zeigen();
}
// „Fertig“: genau ein Schreiben der Regeln, rückwirkend (die App ist leer), dann die Einrichtung als erledigt merken (mit „seit“) und den Rundgang
// anbieten; ziel EI_ZU_STARTWERTEN („Fertig, dann zu den Startwerten“) führt stattdessen zu den Startwerten.
// Fehler der Regeln (z. B. Wochenstunden 99) stehen in der Karte, die Eingaben bleiben.
// Nur hier stellt „Beamte Bayern“ Kind krank gleich mit um; unter Einstellungen bleiben beide Regeln getrennt.
async function einrichtungFertig(ziel) {
  einrichtungMerken();
  const {seit = EI_SEIT_VORGABE, ...eingaben} = EINRICHTUNG.werte;         // „seit“ ist keine Regel, es geht nur an PUT /einrichtung
  const werte = {...eingaben, ...(eingaben.dienstverhaeltnis === EI_DIENST_BEAMTE && {kind_krank_dienst: EI_DIENST_BEAMTE})};
  try {
    KONFIG = (await api("PUT", "/konfig", {werte, modus: "rueckwirkend"})).werte;
    await api("PUT", "/einrichtung", {stand: "fertig", seit});
  } catch (e) { einrichtungFehler(e.message); return; }
  darstellung(); await einrichtungEnde("Eingerichtet.");
  if (ziel === EI_ZU_STARTWERTEN) location.hash = EI_STARTWERTE_ZIEL; else rundgangAngebot();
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
// Angebot nach der Einrichtung: kurzer Rundgang jetzt („Rundgang starten“) oder nicht (Später schließt nur das Blatt; starten lässt er sich jederzeit in der Hilfe unter „Wie fange ich an?“).
function rundgangAngebot() {
  blatt(`<h3>Kurzer Rundgang?</h3><p class="hinweis">In ein paar kurzen Seiten zeigt die App, wo was steht.</p>
    <div class="knoepfe"><button class="prim" ${kl("rundgangStart")}>Rundgang starten</button><button ${kl("blattZu")}>Später</button></div>`);
}

// Symbol (Regler) am Knopf „Kacheln anpassen“; nur Bild, der Name steht im Text.
const ANPASSEN_SYMBOL = `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h10M18 7h2M4 17h4M12 17h8"/><circle cx="16" cy="7" r="2"/><circle cx="10" cy="17" r="2"/></svg>`;
// Zeilen unter den Kranktagen des Live-Stands: woraus sie bestehen (Startwerte nur, wenn es welche gibt), „Krank im Dienst“ getrennt, weil es kein Kranktag ist.
// Eine Angabe je Zeile, keine bricht in sich um (am-stueck); nur zwischen „im Dienst“ und „(kein Kranktag)“ darf die schmale Kachel umbrechen.
const krankKachelZusatz = kr => [kr.krank_start > 0 ? `${kr.krank_start} aus Startwerten` : "", `${kr.attest} mit Attest`, `${kr.im_dienst} im Dienst`]
  .filter(Boolean).map(t => `<span class="am-stueck">${t}</span>`).join("<br>") + ' <span class="am-stueck">(kein Kranktag)</span>';
// Seite Live-Stand: holt die Werte aller Kacheln gleichzeitig vom Dienst und baut daraus die Karten; eine überholte Anforderung liefert leer.
async function seiteStart() {
  const mein = zeigenZaehler;                                         // Anforderung von zeigen(): eine überholte setzt DEMO nicht mehr
  let notizOffen = heuteNotizOffen();
  const notizMerken = () => { notizOffen = heuteNotizOffen(); };   // nach jedem Warten neu lesen: was bis dahin getippt wurde, geht mit
  const j = heute.getFullYear(), m = heute.getMonth() + 1;
  const kw = kwJahr(heute)[1];
  // Gleichzeitig mit den anderen (Tempo C), fängt Fehler selbst ab. Beim allerersten Start (Einrichtung offen) ist die Abfrage einmal umsonst;
  // gewollt hingenommen, damit der Alltag nicht auf /demo wartet (Entscheidung des Entwicklers 15.12.2026)
  const qaLaden = quoteAmpelLaden(j, m);
  const [mo, ja, ho, wo, gz, kr, st, he, zt, jwAntwort, gv, dm] = await Promise.all([api("GET", `/monat/${j}/${m}`), api("GET", `/jahr/${j}`), api("GET", `/horest/${j}/${m}`),
    heuteWocheLaden(), api("GET", "/gleitzeit"), api("GET", `/krank/${j}`), api("GET", "/stempel"), api("GET", "/heute"), zutunLaden(),
    api("GET", "/jahreswechsel").catch(() => null), gleitzeitVerlauf("woche", zeitHeuteIso(), true),   // nur Zusatz: ohne sie bleibt der Live-Stand
    api("GET", "/demo").catch(() => DEMO)]);   // jedes Mal neu: nach dem ersten Eintrag stimmen Demo-Karte und Einrichtung
  if (mein !== zeigenZaehler) return "";                              // zeigen() verwirft die Seite ohnehin
  notizMerken();
  DEMO = dm;
  const stempelZiel = hashTeile()[1] === "stempel";                    // Ziel „Gehen nachtragen“ aus „Zu tun“
  const nachherSeite = () => { gzVerlaufEinpassen(); heuteNotizBinden(); heuteNotizWiederOeffnen(notizOffen); if (stempelZiel) { history.replaceState(history.state, "", "#/start"); stempelBlatt(); } };
  stempelStandNr++; stempelDaten = st; stempelDaten.t0 = Date.now(); stempelAnzeige();   // ein neuer Stand: eine späte Antwort von stempelAuffrischen darf ihn nicht überschreiben
  const wahl = await einrichtungHtml();
  notizMerken();
  const stand = uebersichtLesen();
  const tagHeute = wo.tage.find(x => x.datum === iso(j, m, heute.getDate())) || {datum: iso(j, m, heute.getDate())};   // Kachel und Karte Heute
  const langes = heute.toLocaleDateString("de-DE", {weekday: "long", day: "numeric", month: "long"});
  const heuteOben = heuteKarte(st, he, tagHeute, langes, stand.folge.includes("tag") && !stand.aus.includes("tag"), !wahl);
  ZUTUN_IDS = (zt?.eintraege || []).map(e => e?.id);
  const angebot = dm?.angebot ? `<div class="card kachel breit demo-angebot"><span>Noch keine Einträge</span><div><b class="gross">Erst einmal ausprobieren?</b><small>Die Demo füllt eine getrennte Beispiel-Datenbank mit zufälligen Beispieltagen, passend zu deinen Regeln. Deine echten Daten bleiben leer und unberührt.</small></div>
      <div class="knoepfe"><button class="prim" ${kl("demoStart")}>Mit Beispieldaten ausprobieren</button><a class="btn" href="#/einstellungen/arbeitszeit">Eigene Regeln einrichten</a></div></div>` : "";
  // Erster Start (UX-Prüfung 05.12.2026): vor der Einrichtung nur sie, das Demo-Angebot und die Karte Heute; Salden, Ampeln und Zu tun verunsicherten nur.
  if (wahl) { zutunZahlSetzen(0); window.nachher = nachherSeite; return `<div class="dash">${wahl}${angebot}${heuteOben}</div>`; }
  const qa = await qaLaden, qd = startQuoteDaten(qa, mo, ho, ja);
  notizMerken();
  // Takt erst nach dem Einsetzen der Seite (window.nachher), sonst schriebe er noch ins alte DOM
  window.nachher = () => { nachherSeite(); if (!einOrt() && mein === zeigenZaehler) quoteLiveSetzen(j, m, qa, q => startQuoteTeile(startQuoteDaten(q, mo, ho, ja))); };
  const ztSicht = zutunOhneAmpel(zt, ampelnWarnend(qa, stand.aus));
  zutunZahl(ztSicht);
  const {dringend, hinweise} = zutunTeilen(ztSicht);
  const zutunOben = zutunAn() ? zutunKarte(dringend) : "";
  gehenVergessenPruefen();                                            // nicht neben der Karte „Erster Start“ (die Grundlage sieht sie erst nach dem Zeichnen)
  const u = ja.urlaub;
  const teile = {
    quotekarte_monat: quoteKarte("monat", [`Quote ${MONATE[m - 1]}`, mitGrenze() ? "horest" : "monat", `${QUOTE_KACHEL_NAME} ${MONATE[m - 1]}`], ...qd.monat),
    quotekarte_jahr: quoteKarte("jahr", [`Quote ${j}`, "jahr", `${QUOTE_KACHEL_NAME} ${j}`], ...qd.jahr),
    zutun: zutunKarte(hinweise, zutunOben ? ZUTUN_HINWEISE_ID : ZUTUN_ID),                               // nur Hinweise; „Attest fehlt“ (rot) steht oben unter Heute
    jahreswechsel: jahreswechselKarte(jwAntwort),
    tag: heuteKachel(tagHeute, wo.tagesziel),
    woche: wocheKachel(wo, kw),
    gleitzeit: gleitzeitKachel(gz, gv),
    urlaub: urlaubKachel(u),
    freizeit: kachel("Freizeitkonto", freizeitStand(gz.freizeit_min, gz.freizeit), FREIZEIT_TEXT, "sondertage", "", "freizeit"),
    krank: kachel("Krank " + j, einheitFest(tage(kr.kranktage)), krankKachelZusatz(kr), "krank", "", "krank"),
  };
  return `<div class="dash">
    ${angebot}
    ${heuteOben}
    ${zutunOben}
    ${uebersichtReihe(teile, stand)}
    <div class="anordnen-link"><a href="#/einstellungen/aussehen/anordnen">${ANPASSEN_SYMBOL}Kacheln anpassen</a></div>
  </div>`;
}

