"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Einstellungen, Unterseite „Arbeitszeit und Regeln“: Regeln, Zeitleiste der Abschnitte, eigene Feiertage, Dienstverhältnis, Kind krank, Gleitzeit-Grenzen, Kappung der Gleitzeit, Stempeluhr über Mitternacht.
const ABSCHNITT_ART = {normal: "Normal (Vollzeit)", teilzeit: "Teilzeit", elternzeit: "Elternzeit (0 Std.)", elternteilzeit: "Elternteilzeit", altersteilzeit: "Altersteilzeit (Arbeitsphase)", altersteilzeit_frei: "Altersteilzeit (frei, 0 Std.)", pflegezeit: "Pflegezeit / Familienpflegezeit", sonderurlaub: "Unbezahlter Urlaub (0 Std.)", mutterschutz: "Mutterschutz (0 Std.)"};
const ABSCHNITT_OHNE_STUNDEN = ["elternzeit", "altersteilzeit_frei", "sonderurlaub", "mutterschutz"];
const NULL_STD = "0 Std.";
const ABSCHNITT_LOESCHEN = "Abschnitt löschen";   // abgesetzt unter der Reihe, nicht neben „Abbrechen“
// Name eines Abschnitts mit 0 Std.: Auswahltext (Normal wie Teilzeit) und „0 Std.“, wenn er es nicht schon nennt, in einer Klammer als „, 0 Std.“.
// Gleich regeln.ohne_stunden_name (Grund im Hinweis „Zählt nicht“, Test).
function ohneStundenName(art) {
  const text = ABSCHNITT_ART[art === "normal" ? "teilzeit" : art];
  if (text.includes(NULL_STD)) return text;
  return text.endsWith(")") ? `${text.slice(0, -1)}, ${NULL_STD})` : `${text} (${NULL_STD})`;
}
const FEIERTAGE_STAND = "gesetzliche Feiertage der 16 Länder, geprüft am 16.11.2026 (zuletzt neu: Frauentag in Mecklenburg-Vorpommern seit 2023)";   // bei Änderungen in app/feiertage.py mitziehen
const WERKTAGE = ["Mo", "Di", "Mi", "Do", "Fr"];
// Wochentage als Auswahl-Kapseln (Gruppe id, benannt vom Label id-name); tage: gewählte Tage als „Mo,Di,…“.
const tageWahl = (id, tage) => `<div class="tage-wahl" id="${id}" role="group" aria-labelledby="${id}-name">${WERKTAGE.map(t => `<label><input type="checkbox" id="${id}-${t}" value="${t}" ${tage.split(",").includes(t) ? "checked" : ""}>${t}</label>`).join("")}</div>`;
// Felder zu den Textanfängen der Fehler des Dienstes (konfig.EINSTELLUNG_NAMEN und die Meldungen von konfig.pruefen) für formFehler; das erste passende gilt.
const REGELN_FEHLER_FELD = [["Bundesland", "#r-bl"], ["Homeoffice", "#r-hm"], ["HO-Grenze", "#r-ho"], ["Arbeitstage", "#r-tage-Mo"], ["Urlaubstage", "#r-ut"],
  ["Zusatzurlaub (Tage", "#r-zt"], ["Zusatzurlaub", "#r-za"], ["Gleittage", "#r-gt"], ["Familientage", "#r-ft"], ["Faschingsdienstag", "#r-fa"], ["Wochenstunden", "#r-ws"],
  ["Erinnerung an Sicherung", "#r-zs"], ["Hinweis ab Plus", "#r-zg"], ["Hinweis ab Minus", "#r-zm"], ["Kappung der Gleitzeit: Stichtag", "#r-ks"], ["Kappung der Gleitzeit", "#r-kp"],
  ["Grenze (Stunden)", "#r-kg"], ["Erste Kappung", "#r-ka"], ["Pausenregel", "#r-pa0"], ["Regelarbeitszeit", "#r-rb"], ["Tagesgrenze", "#r-tm"], ["Gehen vergessen nach", "#r-gm"], ["Gültig ab", "#r-ab"], ["Datum", "#r-ab"], ["Stempeluhr", "#r-sm"]];
const KIND_KRANK_FEHLER_FELD = [["Kind krank (Tage", "#kk-max"], ["Kind krank", "#kk-dienst"]];
const DIENST_FEHLER_FELD = [["Frist", "#dv-frist"], ["Rest nach", "#dv-ansparen"], ["Dienstverhältnis", "#dv-wahl"]];
const FEIERTAG_FEHLER_FELD = [["Bitte ein Datum", "#ft-datum"], ["Am ", "#ft-datum"], ["Eigene Feiertage: Name", "#ft-name"], ["Eigene Feiertage", "#ft-datum"]];
// Kurztext der HO-Regel (Grenze in Prozent oder Modus).
const hoText = w => !w.ho_modus || w.ho_modus === "grenze" ? `${w.ho_grenze} % HO` : HO_MODI[w.ho_modus];
// 0 % = kein Homeoffice, 100 % = ohne Grenze (ein leeres Feld gilt nicht als 0). Gespeichert wird immer eine Grenze von 1 bis 100: Ältere Fassungen kennen nur diese und verwürfen sonst beim Sync alle Regeln.
function hoRegel(modus, grenze) {
  if (modus === "grenze" && grenze === "") return {ho_modus: modus, ho_grenze: grenze};   // leer ist keine 0: der Dienst nennt das Feld, das Homeoffice bleibt an
  if (modus === "grenze" && grenze <= 0) modus = "kein";
  else if (modus === "grenze" && grenze >= 100) modus = "ohne";
  return {ho_modus: modus, ho_grenze: Math.min(100, Math.max(1, Math.round(grenze) || KONFIG.ho_grenze))};
}
// Zeigt das Feld für die HO-Grenze nur im Modus „mit Grenze“.
function hoModusWahl(v) { $("#r-ho-feld").style.display = v === "grenze" ? "" : "none"; }
// Regeln eines Zeitraums als Teile [Schlüssel, Text] (Bundesland, Stunden, Urlaub, Feiertage, …); leere Teile fallen weg.
function regelnTeile(w) {
  return [["bl", BUNDESLAENDER[w.bundesland]], ["zeit", `${komma(w.wochenstunden)} Std. ${w.arbeitstage.replace(/,/g, "/")}`], ["ho", hoText(w)], ["ut", `${w.urlaub_tage ?? 30} Urlaubstage`],
    ["gt", anzahl(w.gleittage_max, "Gleittag", "Gleittage")], ["ft", `Familientage höchstens ${w.familientage_max} (nur wenn eingeschaltet)`], ["kp", `Kappung ${kappungKurz(w)}`],
    ["za", zusatzText(w)], ["ek", w.elternzeit_kuerzen ? "Urlaub bei Elternzeit gekürzt" : ""], ["ha", `24.12. ${w.heiligabend_frei ? "frei" : "Arbeitstag"}`],
    ["sy", `31.12. ${w.silvester_frei ? "frei" : "Arbeitstag"}`], ["mh", w.himmelfahrt_frei ? "15.8. Feiertag" : ""], ["fa", `Fasching ${w.fasching_std === null ? "normal" : komma(w.fasching_std) + " Std."}`],
    ["pa", pausenText(w.pausen || [])], ["kz", kappzeitKurz(w)]].filter(([, t]) => t);
}
// Regeln eines Zeitraums als ein Satz.
const regelnWerte = w => regelnTeile(w).map(([, t]) => t).join(" · ");
const NUR_ANDERE = "Nur andere Einstellungen geändert";
// Satz einer späteren Regel: nur die Teile, die sich gegenüber der Regel davor geändert haben (U7).
function regelnAenderung(w, davor) {
  const alt = Object.fromEntries(regelnTeile(davor));
  return regelnTeile(w).filter(([k, t]) => alt[k] !== t).map(([, t]) => t).join(" · ") || NUR_ANDERE;
}
// Zusatzurlaub als Teil des Satzes der Regeln (leer bei „keiner“ und bei Regeln ohne den Wert, z. B. aus einer älteren Fassung).
const zusatzText = w => !w.zusatzurlaub_art || w.zusatzurlaub_art === "keiner" ? "" : `Zusatzurlaub: ${w.zusatzurlaub_art === "eigen" ? anzahl(w.zusatzurlaub_tage, "Tag", "Tage") : ZUSATZURLAUB_ARTEN[w.zusatzurlaub_art]}`;
// Felder der Regel Zusatzurlaub (Art und eigener Wert) und der Schalter elternzeit_kuerzen für die Karte „Regeln“; k: Regeln, die die Felder zeigen.
const zusatzFelder = k => `<div${md("urlaub")}><div class="reihe zusatzurlaub"><div><label for="r-za">Zusatzurlaub</label><select id="r-za">${Object.entries(ZUSATZURLAUB_ARTEN).map(([w, n]) => `<option value="${w}"${w === (k.zusatzurlaub_art || "keiner") ? " selected" : ""}>${n}</option>`).join("")}</select></div>
      <div><label for="r-zt">Eigener Wert (Tage pro Jahr)</label>${stepper("r-zt", k.zusatzurlaub_tage ?? 0, 1, 0, "Zusatzurlaub, eigener Wert (Tage pro Jahr)")}</div></div>
      <p class="hinweis">Kommt zum Urlaub dazu. Schwerbehinderung: 5 Tage bei 5 Arbeitstagen pro Woche, sonst anteilig; beginnt sie im Jahr, 1/12 je vollem Monat, jeder Bruchteil zu deinen Gunsten aufgerundet. Der eigene Wert gilt nur bei „Eigener Wert“ (0 bis 30 Tage). Beginnt oder endet sie im Laufe des Jahres, speichere die Regel mit „Ab diesem Datum“.</p></div>
    <div class="zeile"${md("urlaub")}><span>${EZ_KUERZEN}<br><small>${EZ_KUERZEN_TEXT}</small></span><input type="checkbox" id="r-ek" aria-label="${EZ_KUERZEN}"${k.elternzeit_kuerzen ? " checked" : ""}></div>`;
// Regel elternzeit_kuerzen (Debugging 29.11.2026, ab Werk aus): Name und Erklärung unter dem Schalter.
const EZ_KUERZEN = "Urlaub bei Elternzeit kürzen (§ 17 BEEG)";
const EZ_KUERZEN_TEXT = "1/12 weniger Urlaub je vollem Kalendermonat Elternzeit (Abschnitt mit 0 Std.), zu deinen Gunsten auf ganze Tage aufgerundet. Elternteilzeit kürzt nicht.";
// Stufen der Pausenregel: die vorhandenen und eine leere zum Ergänzen (höchstens 4)
const pausenZeilen = stufen => [...stufen, null].slice(0, 4).map((st, i) => `<input id="r-pa${i}" data-zeit="stunden" inputmode="numeric" placeholder="${i ? "09:00" : "06:00"}" value="${st ? hhmm(st[0]) : ""}" aria-label="Stufe ${i + 1}: Kommen bis Gehen länger als (hh:mm)"><input id="r-pp${i}" data-zeit="dauer" inputmode="numeric" placeholder="${i ? "00:45" : "00:30"}" value="${st ? hhmm(st[1]) : ""}" aria-label="Stufe ${i + 1}: Pause insgesamt (hh:mm)">`).join("");
// Eine eingeklappte Gruppe der Karte „Regeln“ (U7): Kopfzeile mit Name und Kurzwerten der gespeicherten Regeln; attr: z. B. md("zutun").
const regelnGruppe = (name, kurz, inhalt, attr = "") => `<details class="einst-gruppe"${attr}><summary><span>${name}</span><small>${esc(kurz)}</small></summary>${inhalt}</details>`;
// Arbeitstage kurz: eine Folge ohne Lücke als „Mo–Fr“, sonst „Mo/Mi/Fr“.
function tageKurz(tage) {
  const l = tage.split(",").filter(Boolean), i = WERKTAGE.indexOf(l[0]);
  return l.length > 2 && l.every((t, n) => WERKTAGE[i + n] === t) ? `${l[0]}–${l[l.length - 1]}` : l.join("/");
}
// Kurzwert „Pause und Kappzeit“: Regelarbeitszeit und Tagesgrenze, soweit an.
function kappzeitKurz(k) {
  const [beginn, ende] = k.regelzeit || REGELZEIT_VORGABE;
  return [k.regelzeit_an !== false ? `${hhmm(beginn)}–${hhmm(ende)}` : "", k.tagesgrenze_an !== false ? `höchstens ${hhmm(k.tagesgrenze_min || TAGESGRENZE_VORGABE)} Std.` : ""].filter(Boolean).join(" · ");
}
// Gruppe „Arbeitszeit“: Bundesland und Feiertage, Vorlagen, Wochenstunden, Arbeitstage, Faschingsdienstag.
function arbeitszeitGruppe(k) {
  return regelnGruppe("Arbeitszeit", `${komma(k.wochenstunden)} Std. ${tageKurz(k.arbeitstage)} · ${BUNDESLAENDER[k.bundesland]}`, `
    <label for="r-bl">Bundesland (Feiertage)</label><select id="r-bl">${Object.entries(BUNDESLAENDER).map(([c, n]) => `<option value="${c}"${c === k.bundesland ? " selected" : ""}>${n}</option>`).join("")}</select><p class="hinweis">Die Feiertage werden berechnet (die beweglichen aus dem Osterdatum) und nicht aus einer Liste gelesen. Sie sind deshalb für jedes Jahr vorhanden, ohne Enddatum. Stand der Regeln: ${FEIERTAGE_STAND}. Führt ein Land einen Feiertag neu ein oder schafft einen ab, braucht es eine neue Version der App.</p>
    <div class="zeile"><span>24.12. (Heiligabend) ist frei</span><input type="checkbox" id="r-ha" aria-label="24.12. (Heiligabend) ist frei"${k.heiligabend_frei ? " checked" : ""}></div>
    <div class="zeile"><span>31.12. (Silvester) ist frei</span><input type="checkbox" id="r-sy" aria-label="31.12. (Silvester) ist frei"${k.silvester_frei ? " checked" : ""}></div>
    <div class="zeile"><span>15.8. (Mariä Himmelfahrt) ist Feiertag<br><small>nur Bayern: in Gemeinden mit überwiegend katholischer Bevölkerung</small></span><input type="checkbox" id="r-mh" aria-label="15.8. (Mariä Himmelfahrt) ist Feiertag"${k.himmelfahrt_frei ? " checked" : ""}></div>
    <p class="hinweis">Arbeitszeit-Vorlage: trägt nur Stunden und Tage ein, das Dienstverhältnis bleibt. Gespeichert wird erst mit den Knöpfen.</p>${vorlagenKnoepfe("regelnVorlage")}
    <label for="r-ws">Standard-Wochenstunden</label>${stepper("r-ws", String(k.wochenstunden), 0.5, 1)}
    <label id="r-tage-name">Standard-Arbeitstage</label>${tageWahl("r-tage", k.arbeitstage)}
    <label for="r-fa">Faschingsdienstag: Soll höchstens (Stunden, leer = normaler Tag)</label><input id="r-fa" inputmode="decimal" value="${k.fasching_std === null ? "" : komma(k.fasching_std)}">`);
}
// Gruppe „Homeoffice“: Modus und Grenze.
function homeofficeGruppe(k) {
  return regelnGruppe("Homeoffice", hoText(k), `
    <label for="r-hm">Homeoffice</label><select id="r-hm" data-wechsel="hoModusWahl">${Object.entries(HO_MODI).map(([c, n]) => `<option value="${c}"${c === hoModus() ? " selected" : ""}>${n}</option>`).join("")}</select>
    <div id="r-ho-feld"${mitGrenze() ? "" : ' data-stil="display:none"'}><label for="r-ho">HO-Grenze (% der Gesamtzeit)</label>${stepper("r-ho", k.ho_grenze, 1, 0)}<p class="hinweis">Ohne Grenze oder ohne Homeoffice wählst du oben bei „Homeoffice“ den Modus. 100 % stellt auch auf „ohne Grenze“, 0 % auf „kein Homeoffice“.</p></div>`);
}
// Gruppe „Urlaub und Gleittage“: Urlaubstage, Zusatzurlaub, Kürzung bei Elternzeit, Gleittage, Familientage.
function urlaubGruppe(k) {
  return regelnGruppe("Urlaub und Gleittage", `${k.urlaub_tage ?? 30} Urlaubstage · ${anzahl(k.gleittage_max, "Gleittag", "Gleittage")}`, `
    <label for="r-ut">Urlaubstage pro Jahr <small>(für Jahre ohne eigenen Wert unter „${weg("urlaub")} → Erweitert“)</small></label>${stepper("r-ut", k.urlaub_tage ?? 30, 1, 0)}
    ${zusatzFelder(k)}
    <div class="reihe"><div${md("gleittage")}><label for="r-gt">Gleittage pro Jahr (höchstens)</label>${stepper("r-gt", k.gleittage_max, 1, 0)}</div><div${md("familientage")}><label for="r-ft">Familientage pro Jahr (höchstens, falls eingeschaltet)</label>${stepper("r-ft", k.familientage_max, 1, 0)}</div></div>`);
}
// Gruppe „Pause und Kappzeit“: Pausenregel, Regelarbeitszeit und Tagesgrenze, Stempeluhr über Mitternacht (der Hinweis liest Schalter und Ende hier).
function pauseGruppe(k) {
  return regelnGruppe("Pause und Kappzeit", kappzeitKurz(k) || pausenText(k.pausen || []), `
    <label id="r-pausen-name" for="r-pa0">Pausenregel <small>(je Stufe hh:mm; leere Zeile zählt nicht)</small></label>
    <div class="pausen-stufen" id="r-pausen" role="group" aria-labelledby="r-pausen-name"><small>Kommen bis Gehen länger als</small><small>Pause insgesamt</small>${pausenZeilen(k.pausen || [])}</div>
    <p class="hinweis">Lücken zwischen Einträgen und Pausen von Hand zählen an, nur der Rest geht vom letzten Eintrag ab.</p>
    ${kappzeitTeil(k)}
    <div class="zeile"${md("stempel")}><span>Stempeluhr über Mitternacht erlauben<br><small>Aus: Ende spätestens 23:59 am Starttag</small></span><input type="checkbox" data-wechsel="mitternachtKappHinweis" id="r-sm" aria-label="Stempeluhr über Mitternacht erlauben"${k.stempel_mitternacht ? " checked" : ""}></div>
    <p class="hinweis"${md("stempel")}>Läuft die Uhr ohne Haken über 0 Uhr, trägst du beim nächsten Gehen das Ende von Hand ein<span data-modul="gehen_vergessen"> (beim nächsten Öffnen fragt die App „Gehen vergessen?“)</span>; gebucht wird nichts von selbst. Mit Haken zählt Gehen nach Mitternacht für den Tag des Kommens.</p>
    <div${md("stempel")}><p class="hinweis" id="r-sm-kapp" role="status"${k.stempel_mitternacht && k.regelzeit_an !== false ? "" : " hidden"}>${mitternachtKappText(hhmm((k.regelzeit || REGELZEIT_VORGABE)[1]))}</p></div>`);
}
// Gruppe „Hinweise“ (Modul „Zu tun“): Erinnerung an die Sicherung und Grenzen des Gleitzeit-Kontos.
function hinweiseGruppe(k) {
  return regelnGruppe("Hinweise", `Sicherung nach ${zutunSicherungTage(k)} Tagen`, `
    <label for="r-zs">Erinnerung an Sicherung nach … Tagen</label>${stepper("r-zs", zutunSicherungTage(k), 1, 1)}
    <p class="hinweis">Gelb nach so vielen Tagen ohne Sicherung, rot nach der dreifachen Zeit, mindestens nach 180 Tagen.</p>
    <div class="reihe"><div><label for="r-zg">Hinweis ab Plus (Stunden)</label>${stepper("r-zg", zutunSaldoGrenze(k), 1, 0)}</div><div><label for="r-zm">Hinweis ab Minus (Stunden)</label>${stepper("r-zm", zutunSaldoMinus(k), 1, 0)}</div></div>
    <p class="hinweis">Gleitzeit-Konto: Ab diesen Stunden im Plus oder im Minus steht ein Hinweis unter „Zu tun“. 0 = kein Hinweis.</p>`, md("zutun"));
}
const UNGESPEICHERT = "Ungespeicherte Änderungen";
// Zeile der Liste „Gültigkeit der Regeln“: die erste Regel ganz, jede spätere nur mit dem, was sich gegenüber der davor geändert hat.
const gueltigkeitZeile = (x, i, v) => `<div class="zeile"><span>${x.ab === "0001-01-01" ? "Von Anfang an" : "Ab " + de(x.ab)}<br><small>${i ? regelnAenderung(x.werte, v[i - 1].werte) : regelnWerte(x.werte)}</small></span>${x.ab === "0001-01-01" ? "" : `<button class="gef" ${kl("regelnVersionWeg", String(x.ab))} aria-label="Version löschen">✕</button>`}</div>`;
// Karte „Regeln“ in eingeklappten Gruppen mit Kurzwerten (U7), darunter wann die Änderung gilt und die angeheftete Leiste „Regeln speichern“, die erst
// bei einer Änderung erscheint (regelnGeaendert); dazu je mit eigenem Speichern die Karten Dienstverhältnis, Kind krank und Übernahme der Gleitzeit
// sowie die Liste der Gültigkeiten; u: Urlaub des Jahres (Dienstverhältnis, Kind krank); kj: Kappung des gewählten Jahres (GET /api/kappung/<J>).
// Nebenwirkung: merkt den Tag des Zeichnens in regelnTag (Vergleich beim Speichern: ist über Nacht ein neuer Tag, fragt regelnSpeichern nach, REGELN_NEUER_TAG).
function regelnKarte(kf, u, kj) {
  const k = KONFIG, v = kf.versionen;
  window.konfigStandard = kf.standard;
  const heuteIso = datumZuIso(wanduhr());
  regelnTag = heuteIso;
  return `<div class="card" id="regeln-karte"><h2>Regeln</h2>
    ${arbeitszeitGruppe(k)}${homeofficeGruppe(k)}${urlaubGruppe(k)}${regelnGruppe("Kappung der Gleitzeit", kappungKurz(k), kappungTeil(k), md("gleitzeit"))}${pauseGruppe(k)}${hinweiseGruppe(k)}
    <label id="r-modus-name">Wann soll die Änderung gelten?</label>
    <div class="modus" role="radiogroup" aria-labelledby="r-modus-name">
      <label><input type="radio" name="r-modus" id="r-modus-heute" value="ab_heute" checked> Ab heute (bisherige Tage bleiben unverändert)</label>
      <label><input type="radio" name="r-modus" value="ab_datum"> Ab diesem Datum: <input type="date" id="r-ab" value="${heuteIso}" aria-label="Datum, ab dem die Änderung gilt"></label>
      <label><input type="radio" name="r-modus" value="rueckwirkend"> Rückwirkend für alle Zeiträume (ersetzt auch frühere Regeln)</label>
    </div>
    <p class="hinweis">„Ab heute“ ändert heute und künftige Tage. Vergangene Tage, ihr Gleitzeit-Stand und ihre Auswertungen bleiben, wie sie sind. Bei „Rückwirkend“ oder einem Datum in der Vergangenheit ändern sich Soll und Feiertage auch für vergangene Tage; vor dem Speichern zeigt die App, wie viele Tage und wie viel Gleitzeit das betrifft. Trage danach den Gleitzeit-Stand unter „Person und Startwerte“ neu ein. Die HO-Grenze und die Höchstzahlen gelten für das Jahr, in dem du sie änderst, und für die folgenden.</p>
    <div id="r-fehler"></div>
    <div class="knoepfe"><button type="button" ${kl("regelnStandard")}>Voreinstellung laden</button></div>
    <div class="regeln-leiste" hidden><span role="status">${UNGESPEICHERT}</span><button class="prim" ${kl("regelnSpeichern")}>Regeln speichern</button></div></div>
    <div class="card" id="dienst-karte"><h2>Dienstverhältnis</h2>
    <label for="dv-wahl">Dienstverhältnis (Frist für den Resturlaub, Kappung der Gleitzeit)</label><select id="dv-wahl" data-wechsel="dienstEigenWahl">${Object.entries(DIENSTVERHAELTNISSE).map(([w, n]) => `<option value="${w}"${w === u.dienstverhaeltnis ? " selected" : ""}>${n}</option>`).join("")}</select>
    <div id="dv-eigen"${u.dienstverhaeltnis === "eigen" ? "" : ' data-stil="display:none"'}><label for="dv-frist">Frist für den Resturlaub (TT.MM. im Folgejahr)</label><input id="dv-frist" inputmode="decimal" placeholder="31.03." value="${kappungTag(u.resturlaub_frist)}">
      <div class="zeile"${md("angespart")}><span>Rest nach der Frist ansparen<br><small>wie Beamte Bayern, sonst verfällt er</small></span><input type="checkbox" id="dv-ansparen" aria-label="Rest nach der Frist ansparen"${u.resturlaub_ansparen ? " checked" : ""}></div></div>
    <p class="hinweis">Beamte Bayern: Resturlaub bis 30.06., der Rest wird angespart. Angestellte und andere: bis 31.03. Eigene Frist (zum Beispiel Beamte im Bund oder in anderen Ländern): Tag selbst wählen, danach verfällt der Rest oder wird angespart. Gilt ab 1.1. des Jahres.</p><div id="dv-fehler"></div>
    <div class="knoepfe"><button type="button" class="prim" id="dv-speichern">Dienstverhältnis ab ${jahr} speichern</button></div></div>
    <div class="card"${md("kind_krank")}><h2>Kind krank</h2>
      <div class="reihe kind-krank"><div><label for="kk-dienst">Vorgabe</label><select id="kk-dienst">${Object.entries(KIND_KRANK_DIENSTE).map(([w, n]) => `<option value="${w}"${w === u.kind_krank_dienst ? " selected" : ""}>${n}</option>`).join("")}</select></div>
        <div><label for="kk-max">Eigener Wert (Tage pro Jahr)</label>${stepper("kk-max", u.kind_krank_max, 1, 0, "Kind krank, eigener Wert (Tage pro Jahr)")}</div></div>
      <p class="hinweis" id="kk-gilt">${kindKrankText(u)}</p><div id="kk-fehler"></div>
      <div class="knoepfe"><button type="button" class="prim" id="kk-speichern">Kind krank ab ${jahr} speichern</button></div></div>
    ${uebernahmeKarte(kj)}
    <div class="card"><h2>Gültigkeit der Regeln</h2>${v.map(gueltigkeitZeile).join("")}<p class="hinweis">Jede Zeile gilt ab ihrem Datum bis zur nächsten. Löschst du eine Zeile, gilt wieder die vorherige Regel.</p></div>`;
}
// Kappzeit (Auftrag vom 25.11.2026): Regelarbeitszeit Beginn–Ende und Tagesgrenze netto, je an/aus; gespeichert mit den anderen Regeln (gilt ab).
function kappzeitTeil(k) {
  const [beginn, ende] = k.regelzeit || REGELZEIT_VORGABE;
  return `<h3 class="unter" id="kappzeit-regeln">Regelarbeitszeit und Tagesgrenze</h3>
    <div class="zeile"><span>Regelarbeitszeit<br><small>Zeit davor und danach verfällt als Kappzeit, auch mit Freigabe</small></span><input type="checkbox" id="r-rz" aria-label="Regelarbeitszeit" data-wechsel="mitternachtKappHinweis"${k.regelzeit_an !== false ? " checked" : ""}></div>
    <div class="reihe"><div><label for="r-rb">Beginn</label><input id="r-rb" data-zeit="uhr" inputmode="numeric" placeholder="06:00" value="${hhmm(beginn)}"></div><div><label for="r-re">Ende (einschließlich)</label><input id="r-re" data-zeit="uhr" inputmode="numeric" placeholder="20:00" value="${hhmm(ende)}" data-wechsel="mitternachtKappHinweis"></div></div>
    <div${md("stempel")}><div data-modul="gehen_vergessen"><div class="zeile"><span>${GEHEN_HINWEIS_NAME}<br><small>Läuft die Stempeluhr nach dem Ende, fragt die App „Gehen vergessen?“</small></span><input type="checkbox" id="r-gh" aria-label="${GEHEN_HINWEIS_NAME}" data-wechsel="alarmRechtZeigen"${k.gehen_hinweis_regelzeit !== false ? " checked" : ""}></div>
    <label for="r-gm">Gehen vergessen nach (Stunden)</label><input id="r-gm" data-zeit="stunden" inputmode="numeric" placeholder="09:55" value="${esc(hhmm(k.gehen_hinweis_min || GEHEN_HINWEIS_VORGABE))}">
      <p class="hinweis">So lange darf die Stempeluhr laufen, bevor die App „Gehen vergessen?“ fragt (ab Werk 09:55). Liegt die Dauer unter 10:00, fragt sie nach 10:00 ein letztes Mal. Nach „Später“ fragt sie für diese Uhr nicht mehr; unter „Zu tun“ steht der Hinweis ab dieser Dauer, spätestens ab Mitternacht. Seit einem früheren Tag fragt sie immer. Ganz abschalten: Modul „Gehen vergessen?“.</p><div id="alarm-recht-zeile"${k.gehen_hinweis_regelzeit !== false ? "" : " hidden"}>${alarmRechtHinweis()}</div></div></div>
    <div class="zeile"><span>Tagesgrenze<br><small>Arbeitszeit netto darüber verfällt ohne Freigabe am Tag</small></span><input type="checkbox" id="r-tg" aria-label="Tagesgrenze"${k.tagesgrenze_an !== false ? " checked" : ""}></div>
    <label for="r-tm">Tagesgrenze (Stunden netto)</label><input id="r-tm" data-zeit="stunden" inputmode="numeric" placeholder="10:00" value="${hhmm(k.tagesgrenze_min || TAGESGRENZE_VORGABE)}">`;
}
// Schalter „An Gehen erinnern“ umgelegt: Hinweis auf das Recht für genaue Alarme sofort ein- oder ausblenden.
function alarmRechtZeigen(an) { $("#alarm-recht-zeile").hidden = !an; }
const GEHEN_HINWEIS_VORGABE = 9 * 60 + 55;   // wie konfig.STANDARD[GEHEN_HINWEIS_MIN]
const GEHEN_HINWEIS_NAME = "Nach der Regelarbeitszeit an Gehen erinnern";   // wie konfig.EINSTELLUNG_NAMEN
// Hinweis unter „Stempeluhr über Mitternacht erlauben“ (Entscheidung des Entwicklers vom 26.11.2026): mit Regelarbeitszeit kappt die App auch nachts ab deren Ende.
const mitternachtKappText = ende => `Mit Regelarbeitszeit verfällt Zeit nach ${ende} Uhr als Kappzeit, auch über Mitternacht. Regelarbeitszeit anpassen oder abschalten.`;
// Zeigt den Hinweis nur, solange beide Schalter an sind (so, wie sie gerade stehen), mit dem Ende aus dem Feld.
function mitternachtKappHinweis() {
  const h = $("#r-sm-kapp");
  if (!h) return;
  h.hidden = !($("#r-sm").checked && $("#r-rz").checked);
  h.textContent = mitternachtKappText($("#r-re").value);
}
// Werte der Kappzeit für PUT /konfig (Uhrzeiten hh:mm prüft der Dienst).
const kappzeitWerte = () => ({regelzeit_an: $("#r-rz").checked, regelzeit: [zeitNorm($("#r-rb").value), zeitNorm($("#r-re").value)],
  tagesgrenze_an: $("#r-tg").checked, tagesgrenze_min: minuten(stundenNorm($("#r-tm").value)), gehen_hinweis_regelzeit: $("#r-gh").checked,
  gehen_hinweis_min: minuten(stundenNorm($("#r-gm").value))});
// Trägt die Kappzeit der Regeln s in die Felder ein (Voreinstellung laden).
function kappzeitFelder(s) {
  $("#r-rz").checked = s.regelzeit_an !== false; $("#r-rb").value = hhmm(s.regelzeit[0]); $("#r-re").value = hhmm(s.regelzeit[1]);
  $("#r-tg").checked = s.tagesgrenze_an !== false; $("#r-tm").value = hhmm(s.tagesgrenze_min); $("#r-gh").checked = s.gehen_hinweis_regelzeit !== false;
  $("#r-gm").value = hhmm(s.gehen_hinweis_min || GEHEN_HINWEIS_VORGABE);
}
// Werte des Formulars „Regeln“ für PUT /konfig und die Vorschau.
function regelnFormWerte() {
  const fa = $("#r-fa").value.trim();
  return {bundesland: $("#r-bl").value, heiligabend_frei: $("#r-ha").checked, silvester_frei: $("#r-sy").checked, himmelfahrt_frei: $("#r-mh").checked, urlaub_tage: zahlFeld("#r-ut"), zusatzurlaub_art: $("#r-za").value, zusatzurlaub_tage: zahlFeld("#r-zt"), elternzeit_kuerzen: $("#r-ek").checked,
    wochenstunden: $("#r-ws").value, arbeitstage: [...document.querySelectorAll("#r-tage input:checked")].map(e => e.value).join(","),
    fasching_std: fa === "" ? null : fa, ...hoRegel($("#r-hm").value, zahlFeld("#r-ho")), gleittage_max: zahlFeld("#r-gt"), familientage_max: zahlFeld("#r-ft"),
    ...kappungWerte(), ...kappzeitWerte(), zutun_sicherung_tage: zahlFeld("#r-zs"), zutun_saldo_grenze: zahlFeld("#r-zg"), zutun_saldo_minus: zahlFeld("#r-zm"), stempel_mitternacht: $("#r-sm").checked,
    pausen: [0, 1, 2, 3].filter(i => $(`#r-pa${i}`)).map(i => [stundenNorm($(`#r-pa${i}`).value), dauerNorm($(`#r-pp${i}`).value)]).filter(([a, b]) => a || b)};
}
// Ändert das Speichern vergangene Tage (U15)? Bei „Rückwirkend“ und bei einem Datum vor heute.
const regelnRueckwirkend = (modus, ab) => modus === "rueckwirkend" || (modus === "ab_datum" && ab < datumZuIso(wanduhr()));
// Text der Rückfrage mit den Zahlen der Vorschau v (Tage mit anderem Gleitzeit-Saldo, Änderung des Gleitzeit-Kontos).
function regelnFolgeText(koerper, v) {
  const ab = koerper.modus === "rueckwirkend" ? "rückwirkend für alle Zeiträume" : `ab ${de(koerper.ab)}`;
  const konto = v.gleitzeit_min ? `ändert sich um ${v.gleitzeit} Stunden` : "bleibt, wie es ist";
  return `Regeln ${ab} ändern?\n\nDie Gleitzeit ändert sich an ${anzahl(v.tage, "Tag", "Tagen")} bis heute. Das Gleitzeit-Konto ${konto}.\nGespeicherte Zeiten bleiben, wie sie sind.`;
}
// Fragt vor jeder Änderung vergangener Tage, auch ohne Wirkung auf die Gleitzeit (sie ersetzt frühere Regeln), mit den Zahlen aus
// POST /konfig/vorschau (dieselbe Rechnung wie das Speichern). Rückgabe: weiter speichern? Fehler der Vorschau wirft weiter (dieselbe Meldung wie beim Speichern).
async function regelnFolgeFragen(koerper) {
  const v = await api("POST", "/konfig/vorschau", koerper);
  return frage(regelnFolgeText(koerper, v), "Regeln rückwirkend speichern");
}
// Tag, an dem die Karte „Regeln“ gezeichnet wurde: Bleibt das Formular über Mitternacht offen, zeigt es noch die Werte dieses Tages.
let regelnTag = "";
const REGELN_NEUER_TAG = "Neuer Tag seit dem Öffnen\n\nHeute können andere Regeln gelten als beim Öffnen. „Ab heute“ ersetzt sie durch die Werte hier. Deine Eingaben bleiben stehen, wenn du abbrichst.";
// Speichert die Regeln (für alle Jahre, ab heute oder ab einem Datum) beim Server und zeichnet neu; ändert das vergangene Tage, fragt es vorher (U15).
// „Ab heute“ nach Mitternacht fragt ebenfalls: Eine Regel, die heute beginnt, würde sonst durch die alten Werte des Formulars aufgehoben.
async function regelnSpeichern() {
  const modus = document.querySelector("input[name=r-modus]:checked").value;
  try {
    if (modus === "ab_heute" && regelnTag && regelnTag !== datumZuIso(wanduhr()) && !(await frage(REGELN_NEUER_TAG, "Trotzdem speichern"))) return;
    const koerper = {modus, ab: modus === "ab_datum" ? $("#r-ab").value : "", werte: regelnFormWerte()};
    if (regelnRueckwirkend(modus, koerper.ab) && !(await regelnFolgeFragen(koerper))) return;
    const r = await api("PUT", "/konfig", koerper);
    KONFIG = r.werte; toast("Regeln gespeichert."); zeigen();
  } catch (e) { formFehler($("#r-fehler"), e.message, {felder: REGELN_FEHLER_FELD}); }
}
// Zeigt die Leiste „Regeln speichern“ (U7) nach einer Eingabe in der Karte, auch nur der Wahl, ab wann sie gilt (etwa „Rückwirkend“ für die geltenden Werte).
function regelnGeaendert() {
  const leiste = $("#regeln-karte .regeln-leiste");
  if (leiste) leiste.hidden = false;
}
// Trägt die Voreinstellung in die Felder der Regeln ein (noch nicht gespeichert). Steht nur die gemerkte Seite da (ho_seite_…), holt es die
// Voreinstellung selbst; ohne Verbindung erscheint die Meldung über den Regeln.
async function regelnStandard() {
  let s;
  try { s = window.konfigStandard ?? (await api("GET", "/konfig")).standard; } catch (e) { formFehler($("#r-fehler"), e.message); return; }
  $("#r-bl").value = s.bundesland; $("#r-ha").checked = s.heiligabend_frei; $("#r-sy").checked = s.silvester_frei; $("#r-mh").checked = s.himmelfahrt_frei; $("#r-ut").value = s.urlaub_tage; $("#r-za").value = s.zusatzurlaub_art; $("#r-zt").value = s.zusatzurlaub_tage; $("#r-ek").checked = s.elternzeit_kuerzen; $("#r-ws").value = s.wochenstunden;
  document.querySelectorAll("#r-tage input").forEach(e => { e.checked = s.arbeitstage.split(",").includes(e.value); });
  $("#r-fa").value = s.fasching_std === null ? "" : komma(s.fasching_std); $("#r-ho").value = s.ho_grenze; $("#r-hm").value = s.ho_modus; hoModusWahl(s.ho_modus); $("#r-gt").value = s.gleittage_max; $("#r-ft").value = s.familientage_max;
  kappungFelder(s); kappzeitFelder(s); $("#r-zs").value = zutunSicherungTage(s); $("#r-zg").value = zutunSaldoGrenze(s); $("#r-zm").value = zutunSaldoMinus(s); $("#r-sm").checked = s.stempel_mitternacht; mitternachtKappHinweis();
  $("#r-pausen").innerHTML = `<small>Kommen bis Gehen länger als</small><small>Pause insgesamt</small>${pausenZeilen(s.pausen)}`;
  regelnGeaendert(); toast("Voreinstellung eingetragen, noch nicht gespeichert.");
}
// Trägt eine Arbeitszeit-Vorlage (VORLAGEN) in die Felder ein: nur Stunden und Tage; Dienstverhältnis und Kind krank wählt die Person selbst.
// Gespeichert wird nichts; wann es gilt, wählt die Person beim Speichern (ab heute, ab Datum oder rückwirkend).
function regelnVorlage(name) {
  const v = VORLAGEN[name];
  $("#r-ws").value = v.wochenstunden;
  document.querySelectorAll("#r-tage input").forEach(e => { e.checked = v.arbeitstage.split(",").includes(e.value); });
  regelnGeaendert(); toast(`Vorlage „${name}“ eingetragen, noch nicht gespeichert.`);
}
// Löscht die Regeln ab einem Datum, nach Rückfrage; dann gilt wieder die vorherige Regel.
async function regelnVersionWeg(ab) {
  if (!(await frage(`Regeln ab ${de(ab)} löschen?`, "Regeln löschen", true))) return;
  try { KONFIG = (await api("DELETE", `/konfig/${ab}`)).werte; zeigen(); } catch (e) { toastFehler(e.message); }
}
// ---- Kind krank (N5): Vorgabe nach Gesetz und Jahr je Dienstverhältnis; die Zahlen kennt nur der Server (konfig.KIND_KRANK_VORGABE).
const KIND_KRANK_EIGEN = "eigen";                                // wie konfig.KIND_KRANK_EIGEN: dann gilt die eigene Zahl
// Satz unter der Wahl: das Limit im gewählten Jahr (aus GET /api/urlaub/<J>, sonst die Zahl tage der Eingabe); offen: Eingabe weicht vom Gespeicherten ab.
const kindKrankText = (u, tage = u.kind_krank_max, offen = false) => `Gilt ${u.jahr}: ${anzahl(tage, "Tag", "Tage")} „Kind krank“${offen ? " (noch nicht gespeichert)" : ""}. Die Vorgabe folgt dem Gesetz des Jahres; beim eigenen Wert gilt die Zahl daneben.`;
// Zieht den Satz unter der Wahl nach Vorgabe und Zahl im Formular nach (Text, kein HTML).
function kindKrankSatz() {
  const u = feiertagDaten.u, dienst = $("#kk-dienst").value, eingabe = zahlFeld("#kk-max"), tage = eingabe === "" ? u.kind_krank_max : eingabe;   // leeres Feld: Satz bleibt beim Gespeicherten
  $("#kk-gilt").textContent = kindKrankText(u, tage, dienst !== u.kind_krank_dienst || tage !== u.kind_krank_max);
}
// Wechsel der Vorgabe: Das Feld zeigt die Tage der Vorgabe im gewählten Jahr (GET /api/urlaub/<J>, Feld kind_krank_vorgaben); „Eigener Wert“ lässt die Zahl stehen.
function kindKrankWahl() {
  const dienst = $("#kk-dienst").value;
  if (dienst !== KIND_KRANK_EIGEN) $("#kk-max").value = feiertagDaten.u.kind_krank_vorgaben[dienst];
  kindKrankSatz();
}
// Wer die Zahl ändert, wählt den eigenen Wert (so rechnet auch der Server, konfig._eigener_kind_krank_wert).
function kindKrankZahl() { $("#kk-dienst").value = KIND_KRANK_EIGEN; kindKrankSatz(); }
// Speichert Dienstverhältnis und eigenen Wert ab dem 1.1. des gewählten Jahres für alle folgenden Versionen; bei einem Fehler bleiben die Eingaben.
async function kindKrankSpeichern() {
  try {
    KONFIG = (await api("PUT", "/konfig", {modus: "ab_datum_folgend", ab: `${jahr}-01-01`, werte: {kind_krank_dienst: $("#kk-dienst").value, kind_krank_max: zahlFeld("#kk-max")}})).werte;
    toast(`Kind krank ab ${jahr} gespeichert.`); seitenCacheLeeren(); zeigen();
  } catch (e) { formFehler($("#kk-fehler"), e.message, {felder: KIND_KRANK_FEHLER_FELD}); }
}
// Zeigt Frist und Ansparen nur bei „Eigene Frist“ (Wahl im Feld Dienstverhältnis).
function dienstEigenWahl(v) { $("#dv-eigen").style.display = v === "eigen" ? "" : "none"; }
// Speichert das Dienstverhältnis (Frist des Resturlaubs) ab dem 1.1. des gewählten Jahres für alle folgenden Versionen, wie Kind krank;
// bei „Eigene Frist“ mit Tag (TT.MM. als MM-TT) und Ansparen. Die Frist liest die Regeln am 1.1. des Urlaubsjahres (bericht._frist_regel). Bei einem Fehler bleibt die Eingabe.
// Felder für PUT /konfig: das Dienstverhältnis, bei „Eigene Frist“ dazu resturlaub_frist und resturlaub_ansparen.
function dienstWerte() {
  const d = $("#dv-wahl").value;
  return d === "eigen" ? {dienstverhaeltnis: d, resturlaub_frist: kappungStichtag($("#dv-frist").value), resturlaub_ansparen: $("#dv-ansparen").checked} : {dienstverhaeltnis: d};
}
// Speichert das Dienstverhältnis ab dem 1. Januar des gewählten Jahres (gilt auch für die Jahre danach); Fehler stehen am Formular.
async function dienstverhaeltnisSpeichern() {
  try {
    KONFIG = (await api("PUT", "/konfig", {modus: "ab_datum_folgend", ab: `${jahr}-01-01`, werte: dienstWerte()})).werte;
    toast(`Dienstverhältnis ab ${jahr} gespeichert.`); seitenCacheLeeren(); zeigen();
  } catch (e) { formFehler($("#dv-fehler"), e.message, {felder: DIENST_FEHLER_FELD}); }
}

// ---- Kappung der Gleitzeit (23.11.2026): Regel an/aus/nach Dienstverhältnis, Stichtag, Grenze; die genehmigte Übernahme je Jahr über PUT /api/kappung/<J>.
// Schlüssel wie konfig.KAPPUNG_MODI. „Dienstverhältnis“ ohne „Nach“: „Nach Dienstverhältnis“ war bei 200 % Schrift im kartenbreiten Feld abgeschnitten (307 px Text, 259 px Platz).
const KAPPUNG_MODI = {dienst: "Dienstverhältnis", an: "An", aus: "Aus"};
// Stichtag „TT.MM.“ zurück als „MM-TT“ der Regel (Hinweg: kappungTag); was sich nicht lesen lässt, geht leer an den Server (der meldet den Fehler).
// Nicht unverändert: „05-03“ wäre sonst still der 03.05. statt einer Meldung.
function kappungStichtag(t) { const m = /^(\d{1,2})\.(\d{1,2})\.?$/.exec(t.trim()); return m ? `${m[2].padStart(2, "0")}-${m[1].padStart(2, "0")}` : ""; }
// Kurztext der Kappung für die Liste der Gültigkeiten (jede Version hat alle Schlüssel, konfig füllt sie mit STANDARD auf).
const kappungKurz = w => w.gleitzeit_kappung === "aus" ? "aus" : `${w.gleitzeit_kappung === "an" ? "an" : "nach Dienstverhältnis"} (${kappungTag(w.kappung_stichtag)}, ${zeitText(w.kappung_grenze_min)} Std.)`;
// Satz zur Übernahme im gewählten Jahr: ob und wann gekappt wird.
const kappungSatz = kj => kj.an ? `Am ${de(kj.stichtag)} verfällt das Plus über ${zeitText(kj.grenze_min)} Std. plus Übernahme; ein Minus bleibt.` : `In ${kj.jahr} wird nicht gekappt.`;
// Inhalt der Gruppe „Kappung der Gleitzeit“ der Karte Regeln: die Regel, gespeichert mit „Regeln speichern“ (die Übernahme des Jahres hat eine eigene Karte).
function kappungTeil(k) {
  return `<div id="kappung">
      <label for="r-kp">Kappung der Gleitzeit</label><select id="r-kp">${Object.entries(KAPPUNG_MODI).map(([w, n]) => `<option value="${w}"${w === k.gleitzeit_kappung ? " selected" : ""}>${n}</option>`).join("")}</select>
      <div class="reihe"><div><label for="r-ks">Stichtag (TT.MM.)</label><input id="r-ks" inputmode="decimal" placeholder="30.09." value="${kappungTag(k.kappung_stichtag)}"></div>
        <div><label for="r-kg">Grenze (Stunden)</label>${stepper("r-kg", Math.round(k.kappung_grenze_min / 60), 1, 0, "Kappung der Gleitzeit, Grenze (Stunden)")}</div></div>
      <label for="r-ka">Erste Kappung im Jahr</label>${stepper("r-ka", k.kappung_ab_jahr, 1, 1970)}
      <p class="hinweis">Mit Ablauf des Stichtags verfällt das Plus über der Grenze, ein Minus nie. Das Freizeitkonto bleibt. „Dienstverhältnis“ heißt: an bei „Beamte Bayern“ (Kachel Dienstverhältnis), sonst aus. Ab Werk zum ersten Mal 2027, nicht rückwirkend.</p></div>`;
}
// Karte „Übernahme der Gleitzeit“ des gewählten Jahres (genehmigte Stunden, die die Kappung stehen lässt), eigener Knopf; kj: GET /api/kappung/<J>.
// kp-ue ohne data-zeit: der Wert kann ein Vorzeichen haben, das die Normalisierer nicht kennen; der Dienst liest ihn selbst.
function uebernahmeKarte(kj) {
  return `<div class="card"${md("gleitzeit")} id="uebernahme-karte"><h2>Übernahme der Gleitzeit ${jahr}</h2>
      <label for="kp-ue">Genehmigte Übernahme (Stunden)</label><input id="kp-ue" inputmode="decimal" placeholder="0:00" value="${kj.uebernahme_min ? esc(kj.uebernahme) : ""}">
      <p class="hinweis" id="kp-gilt">${kappungSatz(kj)} Die Übernahme bleibt zusätzlich erhalten, höchstens bis zu deinem Plus.</p><div id="kp-fehler"></div>
      <div class="knoepfe"><button type="button" class="prim" id="kp-speichern">Übernahme ${jahr} speichern</button></div></div>`;
}
// Felder der Regel für PUT /konfig (Grenze in ganzen Minuten).
// Stunden aus einem Zahlenfeld in Minuten; ein leeres oder unlesbares Feld bleibt, wie es ist.
const stundenInMinuten = h => typeof h === "number" ? Math.round(h * 60) : h;
const kappungWerte = () => ({gleitzeit_kappung: $("#r-kp").value, kappung_stichtag: kappungStichtag($("#r-ks").value), kappung_grenze_min: stundenInMinuten(zahlFeld("#r-kg")), kappung_ab_jahr: zahlFeld("#r-ka")});
// Trägt die Regel aus der Voreinstellung s in die Felder ein.
function kappungFelder(s) { $("#r-kp").value = s.gleitzeit_kappung; $("#r-ks").value = kappungTag(s.kappung_stichtag); $("#r-kg").value = Math.round(s.kappung_grenze_min / 60); $("#r-ka").value = s.kappung_ab_jahr; }
// Speichert die genehmigte Übernahme des gewählten Jahres; leer = 0. Bei einem Fehler bleibt die Eingabe.
async function kappungSpeichern() {
  try {
    await api("PUT", `/kappung/${jahr}`, {uebernahme: $("#kp-ue").value.trim() || "0"});
    toast(`Übernahme ${jahr} gespeichert.`); seitenCacheLeeren(); zeigen();
  } catch (e) { formFehler($("#kp-fehler"), e.message, {feld: $("#kp-ue")}); }
}

// ---- Arbeitszeit-Abschnitte als Zeitleiste (M4, R4)
const TEILZEIT_ARTEN = ["teilzeit", "elternteilzeit", "altersteilzeit", "pflegezeit"];
const WEG1_HINWEIS = "verteilt auf die Arbeitstage der Regeln";   // Weg 1: nur Wochenstunden, keine eigenen Arbeitstage
// Tag nach einem ISO-Datum (für „Neuer Abschnitt ab …“).
const tagDanach = iso => { const d = new Date(iso + "T12:00:00Z"); d.setUTCDate(d.getUTCDate() + 1); return d.toISOString().slice(0, 10); };
// Vorgabedatum eines neuen Abschnitts: der Tag nach dem letzten Abschnitt, sonst der 1.1. des gewählten Jahres.
const neuerAbschnittAb = a => a.length ? tagDanach(a.map(x => x.bis).sort().pop()) : `${jahr}-01-01`;
// Stunden je Tag eines Abschnitts als Text („Mo 8:00 · Di 6:30“), leer bei Weg 1 und 2.
const jeTagText = x => Object.entries(x.stunden_je_tag || {}).map(([t, m]) => `${t} ${hhmm(m)}`).join(" · ");
// Karte „Arbeitszeit-Abschnitte“: nach Beginn sortiert, je Zeile Zeitraum, Art, Sollzeit pro Woche und der Weg; ohne Diagramm.
function abschnitteKarte(a) {
  const zeile = x => `<button type="button" class="zeile abschnitt-zeile" ${kl("abschnittBearbeiten", x.id)}><span>${de(x.von)} – ${de(x.bis)}<br>
    <small>${[x.wochenstunden ? ABSCHNITT_ART[x.art] : ohneStundenName(x.art), `Sollzeit pro Woche: ${x.wochensoll} Std.`, x.weg === 1 ? WEG1_HINWEIS : esc(jeTagText(x) || x.arbeitstage)].filter(Boolean).join(" · ")}</small></span><span aria-hidden="true">›</span></button>`;
  const liste = [...a].sort((a, b) => a.von.localeCompare(b.von)).map(zeile).join("") || leerHtml("Keine Abschnitte.");
  return `<div class="card"><h2>Arbeitszeit-Abschnitte</h2>${liste}<div class="knoepfe"><button class="prim" ${kl("abschnittBearbeiten", 0)}>Neuer Abschnitt ab ${de(neuerAbschnittAb(a))}</button></div>
    <p class="hinweis">Ohne Abschnitt gilt die Standardarbeitszeit (${komma(KONFIG.wochenstunden)} Stunden, ${KONFIG.arbeitstage.replace(/,/g, ", ")}; unter „Regeln“ einstellbar). Abschnitte beschreiben abweichende Arbeitszeiten für einen Zeitraum, zum Beispiel Teilzeit, Elternzeit oder Elternteilzeit. Bei Teilzeit lassen sich die Stunden je Tag einzeln eintragen.</p></div>`;
}
// Weg 3: Sobald Stunden je Tag eingetragen sind, zeigt „Wochenstunden“ nur ihre Summe; sonst ist das Feld wieder frei.
function wochenstundenNurAnzeige() {
  const werte = WERKTAGE.map(t => $(`#a-t-${t}`).value.trim()).filter(Boolean), feld = $("#a-std");
  feld.readOnly = werte.length > 0;
  const summe = werte.reduce((s, t) => s + dauerMinuten(stundenNorm(t)), 0);
  if (werte.length && !Number.isNaN(summe)) feld.value = Math.round(summe / 60 * 100) / 100;
}
// Zeigt die Stunden je Tag nur bei den Teilzeit-Arten; Freistellungen setzen die Wochenstunden auf 0.
function abschnittArtWahl() {
  const art = $("#a-art").value;
  $("#a-je-tag").hidden = !TEILZEIT_ARTEN.includes(art);
  if (ABSCHNITT_OHNE_STUNDEN.includes(art)) $("#a-std").value = 0;
}
// Blatt zum Anlegen und Ändern eines Abschnitts (Zeitraum, Art, Wochenstunden, Arbeitstage, bei Teilzeit Stunden je Tag). Steht nur die
// gemerkte Seite da (ho_seite_…), holt es die Abschnitte selbst; ohne Verbindung erscheint die Meldung.
async function abschnittBearbeiten(id) {
  let a;
  try { a = window.abschnittDaten ?? (await api("GET", "/abschnitte")).abschnitte; } catch (e) { toastFehler(e.message); return; }
  const x = a.find(v => v.id === id) || {id: 0, von: neuerAbschnittAb(a), bis: `${jahr}-12-31`, wochenstunden: KONFIG.wochenstunden, art: "normal", arbeitstage: KONFIG.arbeitstage, stunden_je_tag: {}};
  const jeTag = x.stunden_je_tag || {};
  blatt(`<h3>${id ? "Abschnitt bearbeiten" : "Neuer Abschnitt"}</h3>
    <div class="reihe"><div><label for="a-von">Von</label><input id="a-von" type="date" value="${x.von}"></div><div><label for="a-bis">Bis</label><input id="a-bis" type="date" value="${x.bis}"></div></div>
    <label for="a-art">Art</label><select id="a-art">${Object.entries(ABSCHNITT_ART).map(([k, v]) => `<option value="${k}" ${x.art === k ? "selected" : ""}>${v}</option>`).join("")}</select>
    <label for="a-std">Wochenstunden</label>${stepper("a-std", x.wochenstunden, 0.5, 0)}
    <label id="a-tage-name">Arbeitstage</label>${tageWahl("a-tage", x.arbeitstage)}
    <div id="a-je-tag"${TEILZEIT_ARTEN.includes(x.art) ? "" : " hidden"}><label for="a-t-Mo">Stunden je Tag <small>(leer: Wochenstunden gleich verteilt)</small></label>
      <div class="je-tag">${WERKTAGE.map(t => `<div><label for="a-t-${t}">${t}</label><input id="a-t-${t}" data-zeit="stunden" inputmode="decimal" placeholder="6:30" value="${jeTag[t] ? hhmm(jeTag[t]) : ""}"></div>`).join("")}</div></div>
    <div id="a-fehler"></div><div class="knoepfe"><button class="prim" id="a-ok">Speichern</button><button id="a-zu">Abbrechen</button></div>
    ${id ? `<button type="button" class="leise gef knopf-weg" id="a-del">${ABSCHNITT_LOESCHEN}</button>` : ""}`);
  blattWachen(eingabenVerwerfenFrage);                  // Schließen, Esc, Tipp daneben und Zurück fragen nach der ersten Eingabe erst
  $("#a-zu").onclick = blattZu;
  $("#a-art").onchange = abschnittArtWahl;
  WERKTAGE.forEach(t => { $(`#a-t-${t}`).oninput = wochenstundenNurAnzeige; });
  wochenstundenNurAnzeige();
  $("#a-ok").onclick = gesperrt(() => abschnittSpeichern(id));
  if (id) $("#a-del").onclick = async () => { if (await frage(`${ABSCHNITT_LOESCHEN}?`, ABSCHNITT_LOESCHEN, true, null, FRAGE_ZURUECK)) { try { await api("DELETE", `/abschnitt/${id}`); zeigen(); } catch (e) { toastFehler(e.message); } } };
}
// Speichert den Abschnitt aus dem Blatt; Stunden je Tag nur bei Teilzeit-Arten. Bei einem Fehler (auch teilweise ausgefüllte Stunden) bleibt das Blatt mit allen Eingaben offen.
async function abschnittSpeichern(id) {
  const art = $("#a-art").value, jeTag = TEILZEIT_ARTEN.includes(art) ? Object.fromEntries(WERKTAGE.map(t => [t, stundenNorm($(`#a-t-${t}`).value)])) : undefined;
  try {
    await api("POST", "/abschnitt", {id, von: $("#a-von").value, bis: $("#a-bis").value, art, wochenstunden: $("#a-std").value, stunden_je_tag: jeTag,
      arbeitstage: [...document.querySelectorAll("#a-tage input:checked")].map(e => e.value).join(",")});
    blattZuOhneFrage(); zeigen();
  } catch (e) {
    const tag = stundenFeldFalsch(e.message);
    formFehler($("#a-fehler"), tag ? mitKurzform(tag, e.message) : e.message, {feld: tag, felder: [["Wochenstunden", "#a-std"]]});
  }
}
const STUNDEN_JE_TAG_ANFANG = "Stunden je Tag:";             // Anfang der Meldungen des Dienstes zu den Stunden je Tag (routen_einstellungen.STUNDEN_JE_TAG …)
// Nennt die Meldung die Stunden je Tag und steht dort eine unlesbare Angabe („6h“ bleibt stehen), deren Feld (bekommt Fokus und Kurzform), sonst null.
const stundenFeldFalsch = text => text.startsWith(STUNDEN_JE_TAG_ANFANG) ? zeitFeldFalsch(document, "#a-je-tag input") : null;

// ---- Eigene Feiertage (R4b, U18): einmalige über PUT /api/urlaub (volle Liste), jährliche und abgewählte über die Regeln ab dem 1.1. des Jahres
const FEIERTAG_QUELLE = {gesetzlich: "gesetzlicher Feiertag", jaehrlich: "eigener, jedes Jahr", einmalig: "eigener, nur in diesem Jahr", abgewaehlt: "abgewählt, Arbeitstag"};
const EIGENER_FREIER_TAG = "Eigener freier Tag";               // wie feiertage.EIGENER_FREIER_TAG
let feiertagDaten = null;                                      // {liste, u, versionen} der gezeigten Seite
// Regeln, die am 1.1. des gewählten Jahres gelten (dort wirken jährliche und abgewählte Feiertage).
const regelnImJahr = () => (feiertagDaten.versionen.filter(v => v.ab <= `${jahr}-01-01`).pop() || {werte: KONFIG}).werte;
// Eine Zeile der Feiertagsliste: berechnete mit Schalter „frei“, eigene mit Löschen.
function feiertagZeile(f, i) {
  const aktion = f.quelle === "gesetzlich" || f.quelle === "abgewaehlt"
    ? `<input type="checkbox" data-ft="${i}" ${f.frei ? "checked" : ""} aria-label="${esc(f.name)} ist frei">`
    : `<button type="button" class="gef" data-ft="${i}" aria-label="${esc(f.name)} löschen">✕</button>`;
  return `<div class="zeile"><span>${de(f.datum)} · ${esc(f.name)}<br><small>${FEIERTAG_QUELLE[f.quelle]}</small></span>${aktion}</div>`;
}
// Karte „Feiertage“ des gewählten Jahres: Liste (gesetzlich, jährlich, einmalig, abgewählt) und eigener Feiertag (einmalig oder jedes Jahr).
function feiertageKarte(liste) {
  return `<div class="card" id="feiertage"><h2>Feiertage ${jahr}</h2><div id="ft-liste">${liste.map(feiertagZeile).join("")}</div>
    <h3 class="unter">Eigener Feiertag</h3>
    <div class="reihe"><div><label for="ft-datum">Datum</label><input type="date" id="ft-datum" min="${jahr}-01-01" max="${jahr}-12-31"></div>
      <div><label for="ft-name">Name</label><input type="text" id="ft-name" maxlength="40" placeholder="${EIGENER_FREIER_TAG}" autocomplete="off"></div></div>
    <div class="modus"><label><input type="radio" name="ft-art" value="einmalig" checked> Nur ${jahr}</label><label><input type="radio" name="ft-art" value="jaehrlich"> Jedes Jahr ab ${jahr}</label></div>
    <div id="ft-fehler"></div><div class="knoepfe"><button type="button" class="prim" id="ft-anlegen">Feiertag anlegen</button></div>
    <p class="hinweis">Die gesetzlichen Feiertage berechnet die App aus dem Bundesland (${FEIERTAGE_STAND}). Ohne Haken ist der Tag ein Arbeitstag, ab ${jahr} auch in den folgenden Jahren. 24.12. und 31.12. stellst du oben unter „Regeln“ ein.</p></div>`;
}
// Schreibt jährliche oder abgewählte Feiertage ab dem 1.1. des gewählten Jahres in alle folgenden Versionen der Regeln. Fehler wirft weiter.
async function feiertageRegelSetzen(werte) {
  KONFIG = (await api("PUT", "/konfig", {modus: "ab_datum_folgend", ab: `${jahr}-01-01`, werte})).werte;
}
// Schreibt die einmaligen freien Tage des Jahres: nur Jahr und volle Liste. Der Anspruch geht nicht mit, sonst überschriebe ein alter Stand der Seite den gespeicherten.
// Vorhandene Tage gehen als Datum mit, so behält der Server ihre Namen. Fehler wirft weiter.
async function einmaligSetzen(liste) {
  const u = feiertagDaten.u;
  await api("PUT", "/urlaub", {jahr: u.jahr, eigene_frei: liste});
}
// Führt eine Änderung der Feiertage aus und zeichnet neu; bei einem Fehler steht die Meldung in der Karte und die Eingaben bleiben.
async function feiertagAendern(schritt, text) {
  try { await schritt(); toast(text); seitenCacheLeeren(); zeigen(); }
  catch (e) { kastenFehler($("#ft-fehler"), e.message); }
}
// Legt einen eigenen Feiertag an (nur in diesem Jahr oder jedes Jahr); ein Tag, der schon frei ist, wird abgelehnt.
async function feiertagAnlegen() {
  const {liste, u} = feiertagDaten, datum = $("#ft-datum").value, name = $("#ft-name").value.trim() || EIGENER_FREIER_TAG;
  const jaehrlich = document.querySelector("input[name=ft-art]:checked").value === "jaehrlich", da = liste.find(f => f.datum === datum && f.frei);
  try {
    if (!datum.startsWith(`${jahr}-`)) throw new Error(`Bitte ein Datum im Jahr ${jahr} wählen.`);
    if (da) throw new Error(`Am ${de(datum).slice(0, 6)} ist schon ein Feiertag (${da.name})`);
    if (jaehrlich) await feiertageRegelSetzen({feiertage_eigen: [...regelnImJahr().feiertage_eigen, [datum.slice(5), name]]});
    else await einmaligSetzen([...u.eigene_frei, {datum, name}]);
    toast(`${name} angelegt.`); seitenCacheLeeren(); zeigen();
  } catch (e) { formFehler($("#ft-fehler"), e.message, {felder: FEIERTAG_FEHLER_FELD}); }
}
// Klick oder Schalter in der Liste: berechneten Feiertag ab- oder wieder anwählen, eigenen löschen.
function feiertagListe(box, ev) {
  const e = ev.target.closest("[data-ft]"); if (!e || (ev.type === "click" && e.type === "checkbox")) return;
  const f = feiertagDaten.liste[+e.dataset.ft], w = regelnImJahr();
  if (f.quelle === "einmalig") return feiertagAendern(() => einmaligSetzen(feiertagDaten.u.eigene_frei.filter(d => d !== f.datum)), `${f.name} gelöscht`);
  if (f.quelle === "jaehrlich") return feiertagAendern(() => feiertageRegelSetzen({feiertage_eigen: w.feiertage_eigen.filter(([t]) => t !== f.datum.slice(5))}), `${f.name} gelöscht`);
  const aus = w.feiertage_aus.filter(n => n !== f.name).concat(e.checked ? [] : [f.name]);
  feiertagAendern(() => feiertageRegelSetzen({feiertage_aus: aus}), e.checked ? `${f.name} ist wieder frei` : `${f.name} ist ab ${jahr} ein Arbeitstag`);
}

// Hinweis über den Karten, wenn ein späteres Jahr gewählt ist (ab November das Folgejahr): Was dem Jahr folgt, gilt erst ab dessen 1.1.
const folgejahrHinweis = () => jahr > planungsjahre(heute)[0] ? `<div class="card" id="folgejahr-hinweis"><p class="hinweis">Gewählt ist ${jahr}: Was du für Dienstverhältnis, Kind krank, Feiertage und Übernahme speicherst, gilt ab 1.1.${jahr}.</p></div>` : "";
// Unterseite „Arbeitszeit und Regeln“: Regeln mit Kind krank, Kappung und Gleitzeit-Grenzen, Abschnitte, Feiertage des gewählten Jahres.
async function einstArbeitszeit() {
  const j = +hashTeile()[2];                                          // „Zu tun“ → Übernahme eintragen: #/einstellungen/arbeitszeit/<Jahr des Stichtags>
  if (j >= 1970 && j <= 2200) { jahr = j; jahrLeiste("einstellungen", "arbeitszeit"); history.replaceState(history.state, "", "#/einstellungen/arbeitszeit"); }
  const [kf, ab, liste, u, kj] = await Promise.all([api("GET", "/konfig"), api("GET", "/abschnitte"), api("GET", `/feiertage/${jahr}`), api("GET", `/urlaub/${jahr}`), api("GET", `/kappung/${jahr}`)]);
  KONFIG = kf.werte;
  window.abschnittDaten = ab.abschnitte;
  feiertagDaten = {liste, u, versionen: kf.versionen};
  einstBinden({"kk-max": ["input", kindKrankZahl], "kk-dienst": ["change", kindKrankWahl], "kk-speichern": ["click", kindKrankSpeichern], "dv-speichern": ["click", dienstverhaeltnisSpeichern], "kp-speichern": ["click", kappungSpeichern], "ft-anlegen": ["click", feiertagAnlegen], "ft-liste": ["click", feiertagListe],
    "regeln-karte": ["input", regelnGeaendert]});
  const binden = window.nachher;
  window.nachher = () => { binden(); $("#ft-liste").onchange = ev => feiertagListe(ev.currentTarget, ev); };
  return folgejahrHinweis() + regelnKarte(kf, u, kj) + feiertageKarte(liste) + abschnitteKarte(ab.abschnitte);
}
