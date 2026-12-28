// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Zustände der Seite einstellungen für die Design-Prüfung (Prüfwerkzeug, gehört nicht zur App). Form wie in pruef_design.mjs: [Name, Seite, Klick-Skript, Schalter].
// Exportiert nur Listen von Zuständen (Abschnitte); pruef_design.mjs setzt sie in seine Reihenfolge je Phase (LEER, DEMO, ROT) ein und prüft beim Start,
// dass jeder Zustand zu dieser Seite gehört und in einer Phase steht. Seit Runde 2.5 hat die Seite fünf Unterseiten (#/einstellungen/<unter>).
import {EINGERICHTET, FEST, GERAETE_STUB, GLAS_DAHINTER, MIT_HANDY, NUR_DIESER, SONDER_ZUSTAND, ZWEI_GERAETE} from "./gemeinsam.mjs";

// Überschrift oben (h1 #titel) einer Unterseite heißt wie die Unterseite (Meldung 26.11.2026: dort stand überall „Einstellungen“)
const TITEL_IST = name => `await __ruhig(); if (document.querySelector("#titel").textContent !== ${JSON.stringify(name)}) throw new Error("Überschrift ist nicht „${name}“");`;
// Prüft nach dem Klick-Skript, dass eine Fehlermeldung im Feld der Karte steht und die Eingabe stehen blieb (sonst wäre der Zustand nicht hergestellt).
const FEHLER_DA = (feld, id, wert) => `await __ruhig(); if (!document.querySelector("${feld} .fehler")) throw new Error("Meldung in ${feld} fehlt"); if (document.querySelector("${id}").value !== ${JSON.stringify(wert)}) throw new Error("Eingabe ${id} verloren");`;
// Einheitlichkeit P1 (26.11.2026): Nach einem Speichern-Fehler mit Feld steht der Fokus im Feld (formFehler), damit man gleich verbessern kann.
const FOKUS_AUF = id => `if (document.activeElement !== document.querySelector("${id}")) throw new Error("Fokus nicht in ${id}: " + (document.activeElement && document.activeElement.id));`;
// Teilzeit-Abschnitt mit Stunden je Tag (Weg 3, 6 + 4 + 4 + 4 = 18 Stunden) bzw. nur mit Wochenstunden (Weg 1, keine eigenen Arbeitstage)
const ABSCHNITT = werte => `if (await __api("POST", "/abschnitt", ${JSON.stringify({von: "2026-01-01", bis: "2026-12-31", art: "teilzeit", ...werte})}) !== 200) throw new Error("Abschnitt lässt sich nicht anlegen");`;
// U7, U9 (Plan 09.12.2026): Die Gruppen der Karten „Regeln“ und „Module“ sind eingeklappt; ein Zustand, der ein Feld darin zeigt, klappt dessen Gruppe auf
const AUF = sel => `document.querySelector(${JSON.stringify(sel)}).closest("details").open = true; await __ruhig();`;
const ALLE_AUF = karte => `document.querySelectorAll("${karte} details.einst-gruppe").forEach(d => { d.open = true; }); await __ruhig();`;
// Vorschau einer rückwirkenden Änderung vorgetäuscht (Zahlen wie im Vorschlag U15), damit die Rückfrage auch auf der leeren App Zahlen zeigt
const VORSCHAU_ALS = `const echt = api; api = (m, p, b) => m === "POST" && p === "/konfig/vorschau" ? Promise.resolve({tage: 212, gleitzeit_min: 200, gleitzeit: "+03:20"}) : echt(m, p, b);`;
// Update-Prüfung wie in der Windows-App (feste Version und Daten, damit die Bilder gleich bleiben)
// Zurück-Knopf im Kopf einer Unterseite (Fehlermeldung 22.11.2026: in der Web-Darstellung fehlte er): sichtbar, 44 px, Name der Liste, führt zur Liste
const ZURUECK_ZUR_LISTE = `await __ruhig(); const z = document.querySelector("#zurueck"), r = z.getBoundingClientRect();
    if (!r.width || getComputedStyle(z).display === "none") throw new Error("Zurück-Knopf auf der Unterseite fehlt");
    if (r.width < 44 || r.height < 44) throw new Error("Zurück-Knopf kleiner als 44 px: " + r.width + " × " + r.height);
    if (z.getAttribute("aria-label") !== "Zurück zu Einstellungen") throw new Error("Zurück-Knopf ohne Namen der Liste: " + z.getAttribute("aria-label"));
    const eintraege = history.length; z.click(); await __ruhig();
    if (history.length > eintraege) throw new Error("Zurück legt einen Verlaufseintrag an (der Pfeil der Liste am Handy pendelte zur Unterseite)");
    if (location.hash !== "#/einstellungen" || !document.querySelector(".einst-liste")) throw new Error("Zurück führt nicht zur Liste: " + location.hash);
    if (document.body.dataset.design === "web" && z.getBoundingClientRect().width) throw new Error("Zurück-Knopf auf der Liste der Web-Darstellung");`;
// Update-Zustände zeigen immer die Prüfversion, auch im gestempelten Release-Baum (Wiki-Bilder nach dem Versionsstempel, Release 11.12.2026)
const ALS_PRUEFVERSION = "APP_VERSION = neuVorher = PRUEFVERSION; versionZeigen(); ";
// Selbst-Update (Schnittstelle U, 08.12.2026): Antwort von GET /api/update mit Schalter, bereitem Paket, Fehler oder Link (felder überschreibt die Vorgabe)
const UPDATE_SELBST = (felder, pruefung) => `${ALS_PRUEFVERSION}PLATTFORM = (${felder}).art === "link" ? "server" : "desktop"; const echt = api; api = async (m, p, b) => p === "/update" ? (m === "GET" ? {verfuegbar: true, an: true, zuletzt: "2026-11-10", neueste: "20261208.1200", eigene: APP_VERSION, neuer: true, auto: true, bereit: null, fehler: "", installiert: "", art: "still", ...${felder}} : {ok: true}) : echt(m, p, b); await zeigen(); ${pruefung}`;
// „Jetzt auf Update prüfen“ (T6b, 10.12.2026): GET /update wie UPDATE_SELBST, POST /update/pruefen liefert antwort (Ausdruck, darf stand ändern
// oder werfen); danach Klick auf den Knopf und die Prüfung des Ergebnisses
const UPDATE_JETZT = (felder, antwort, pruefung) => `${ALS_PRUEFVERSION}PLATTFORM = (${felder}).art === "link" ? "server" : "desktop"; const echt = api;
    const stand = {verfuegbar: true, an: true, zuletzt: "2026-11-10", neueste: "20261101.1200", eigene: APP_VERSION, neuer: false, auto: true, bereit: null, fehler: "", installiert: "", art: "still", ...${felder}};
    api = async (m, p, b) => p === "/update/pruefen" ? ${antwort} : p === "/update" ? (m === "GET" ? stand : {ok: true}) : echt(m, p, b); await zeigen();
    const k = document.querySelector("[data-klick=updateJetzt]"); if (!k) throw new Error("Knopf „Jetzt auf Update prüfen“ fehlt"); k.click(); await __ruhig(); ${pruefung} ${UPDATE_STAND_FEST}`;
// Die Karte nennt dieselbe Version wie oben (der Dienst meldet die eigene) und einen Tag bis zum festen Prüftag, nie das echte Datum (Sichtung 10.12.2026)
const UPDATE_STAND_FEST = `const karte = document.querySelector("#up-an").closest(".card").textContent;
    if (!karte.includes("diese Version: " + versionText(APP_VERSION))) throw new Error("Karte nennt eine andere Version als oben: " + karte);
    if (karte.includes(".12.2026")) throw new Error("Karte nennt einen Tag nach dem Prüftag: " + karte);`;
const UPDATE_NEU = `(Object.assign(stand, {neueste: "20261215.0800", neuer: true, zuletzt: "${FEST}"}), {...stand, ergebnis: "neu"})`;
const ERGEBNIS_HAT = text => `if (!document.querySelector("#up-ergebnis")?.textContent.includes(${JSON.stringify(text)})) throw new Error("Ergebnis ohne „${text}“: " + document.querySelector("#up-ergebnis")?.textContent);`;
// Was die neu gezeichnete Karte schon sagt, steht nicht noch einmal unter dem Knopf
const ERGEBNIS_OHNE = text => `if (document.querySelector("#up-ergebnis")?.textContent.includes(${JSON.stringify(text)})) throw new Error("Ergebnis wiederholt „${text}“ aus der Karte");`;
const UPDATE_ALS = an => `${ALS_PRUEFVERSION}const echt = api; api = async (m, p, b) => p === "/update" ? (m === "GET" ? {verfuegbar: true, an: ${an}, zuletzt: "2026-11-01", neueste: "20261101.1200", eigene: APP_VERSION, neuer: false} : {ok: true}) : echt(m, p, b); await zeigen(); if (!document.querySelector("#up-an")) throw new Error("Karte „Neue Version“ fehlt");`;

// Sichtung 13.12.2026: Der Beispiel-Benutzername steht neben dem Hinweis „ohne @“, darum selbst ohne @ (die Mail gehört ins Mail-Feld)
// Z5: Karte „Angemeldete Geräte“ hat n Zeilen, „Dieses Gerät“ als Text in der ersten, ohne Knopf; „Alle anderen Geräte abmelden“ nur mit anderen Einträgen
const SITZUNGEN_PRUEFEN = (n, ueberall) => `{ const zeilen = [...document.querySelector("#gr-meldung").closest(".card").querySelectorAll(".zeile.geraet")];
    if (zeilen.length !== ${n} || !zeilen[0].textContent.includes("Dieses Gerät") || zeilen[0].querySelector("button")) throw new Error("Liste „Angemeldete Geräte“ falsch: " + zeilen.length);
    if (!!document.querySelector("[data-klick=ueberallAbmelden]") !== ${ueberall}) throw new Error("Knopf „Alle anderen Geräte abmelden“ falsch"); }`;
const BENUTZER_OHNE_AT = `if (document.querySelector("#ps-benutzer")?.value.includes("@")) throw new Error("Benutzername mit @ neben dem Hinweis „ohne @“");`;
export const LEER_PERSON = [
  ["leer/einstellungen-person", "einstellungen/geraete", `${GERAETE_STUB()}abmeldenKnopf("Anna%20Beispiel"); BENUTZER = "anna"; await zeigen(); ${BENUTZER_OHNE_AT}`, {vorher: EINGERICHTET}],
  // N14: eigene E-Mail-Adresse zum Anmelden gesetzt (Kopf X-Zeiterfassung-Mail), Benutzername ohne @
  ["leer/einstellungen-person-mail", "einstellungen/geraete", `${GERAETE_STUB()}abmeldenKnopf("Anna%20Beispiel"); BENUTZER = "anna"; MAIL = "anna.b@example.org"; await zeigen();`, {vorher: EINGERICHTET}],
  ["leer/einstellungen-geraete-leer", "einstellungen/geraete", `${GERAETE_STUB(NUR_DIESER)}abmeldenKnopf("Anna%20Beispiel"); await zeigen();`, {vorher: EINGERICHTET}],
  // Wiki (23.11.2026): Rückfrage vor dem Entfernen eines Geräts (nicht bestätigt)
  ["leer/einstellungen-geraet-entfernen-rueckfrage", "einstellungen/geraete", `${GERAETE_STUB()}abmeldenKnopf("Anna%20Beispiel"); BENUTZER = "anna"; await zeigen(); await __ruhig(); ${BENUTZER_OHNE_AT}
    document.querySelector("[data-klick=geraetEntfernen]").click(); await __ruhig();
    if (!document.querySelector("#blatt.auf #frage-ja")?.textContent.includes("Gerät abmelden")) throw new Error("Rückfrage vor dem Abmelden fehlt");`, {vorher: EINGERICHTET, fokus: true}],
  // Z5 (14.12.2026): Angemeldete Geräte mit zweitem Browser, Art, seit, zuletzt aktiv; dieses Gerät zuerst, als Text markiert und ohne Knopf
  ["leer/einstellungen-sitzungen-liste", "einstellungen/geraete", `${GERAETE_STUB(MIT_HANDY)}abmeldenKnopf("Anna%20Beispiel"); BENUTZER = "anna"; await zeigen(); await __ruhig(); ${SITZUNGEN_PRUEFEN(4, true)}`, {vorher: EINGERICHTET}],
  // nur dieser Browser: kein Knopf „Alle anderen Geräte abmelden“
  ["leer/einstellungen-sitzungen-leer", "einstellungen/geraete", `${GERAETE_STUB(NUR_DIESER)}abmeldenKnopf("Anna%20Beispiel"); BENUTZER = "anna"; await zeigen(); await __ruhig(); ${SITZUNGEN_PRUEFEN(1, false)}
    if (!document.querySelector("#gr-meldung").closest(".card").querySelector(".leer")) throw new Error("Hinweis zum Anmelden einer App fehlt");`, {vorher: EINGERICHTET}],
  // Rückfrage vor „Alle anderen Geräte abmelden“ (nicht bestätigt)
  ["leer/einstellungen-sitzungen-abmelden-rueckfrage", "einstellungen/geraete", `${GERAETE_STUB(MIT_HANDY)}abmeldenKnopf("Anna%20Beispiel"); BENUTZER = "anna"; await zeigen(); await __ruhig();
    document.querySelector("[data-klick=ueberallAbmelden]").click(); await __ruhig();
    if (!document.querySelector("#blatt.auf #frage-ja")?.textContent.includes("Alle anderen Geräte abmelden")) throw new Error("Rückfrage vor „Alle anderen Geräte abmelden“ fehlt");`, {vorher: EINGERICHTET, fokus: true}],
  // Fehlerzustand: Liste lässt sich nicht laden (Meldung des Anmeldedienstes sichtbar, kein Knopf)
  ["leer/einstellungen-sitzungen-fehler", "einstellungen/geraete", `${GERAETE_STUB('"Die angemeldeten Geräte ließen sich nicht laden."', 500)}abmeldenKnopf("Anna%20Beispiel"); BENUTZER = "anna"; await zeigen(); await __ruhig();
    if (!document.querySelector("#gr-meldung")?.closest(".card")?.querySelector(".fehler, [role=alert]") || document.querySelector("[data-klick=ueberallAbmelden]")) throw new Error("Fehler der Liste nicht sichtbar oder Knopf trotzdem da");`, {vorher: EINGERICHTET}],
  // Runde 2.5: Unterseiten der leeren App; die Demo-Karte unter der Liste nur ohne Synchronisieren
  // Einheitlichkeit P1 (26.11.2026): Die Karte „Regeln“ ist geteilt, jede Karte hat höchstens einen Hauptknopf (Regeln, Dienstverhältnis, Kind krank, Übernahme)
  ["leer/einstellungen-arbeitszeit", "einstellungen/arbeitszeit", `await __ruhig(); for (const k of document.querySelectorAll("#inhalt .card")) if (k.querySelectorAll("button.prim").length > 1) throw new Error("Mehr als ein Hauptknopf in " + (k.querySelector("h2") || {}).textContent);
    for (const id of ["#dv-speichern", "#kk-speichern", "#kp-speichern"]) if (!document.querySelector(id + ".prim")) throw new Error(id + " ist kein Hauptknopf");`],
  // Debugging 29.11. einrichtung: Arbeitszeit-Vorlage trägt ein (noch nicht gespeichert); Knopfhöhe misst die Tipp-Prüfung
  // Debugging 29.11. vorlagen: nur Stunden und Tage, Dienstverhältnis und Kind krank bleiben (vorher setzte jede Vorlage sie um)
  ["einstellungen/arbeitszeit-vorlage", "einstellungen/arbeitszeit", `await __ruhig(); const v = [...document.querySelectorAll("#inhalt [data-klick=regelnVorlage]")];
    if (v.length !== 4) throw new Error("Vorlagen fehlen");
    const dv = document.querySelector("#dv-wahl").value, kk = document.querySelector("#kk-dienst").value;
    ${AUF("#r-ws")} if (!document.querySelector(".regeln-leiste").hidden) throw new Error("Leiste „Regeln speichern“ vor einer Änderung sichtbar");
    v.find(b => b.textContent.replace(/\u00a0/g, " ") === "Teilzeit 30 Std.").click(); await __ruhig();
    if (document.querySelector(".regeln-leiste").hidden) throw new Error("Leiste „Regeln speichern“ nach der Vorlage nicht sichtbar");
    if (document.querySelector("#r-ws").value !== "30") throw new Error("Vorlage nicht eingetragen");
    if (document.querySelector("#dv-wahl").value !== dv || document.querySelector("#kk-dienst").value !== kk) throw new Error("Vorlage hat Dienstverhältnis oder Kind krank geändert");`],
  ["leer/einstellungen-module", "einstellungen/module", `await __ruhig(); if (document.querySelector("#module-karte details.einst-gruppe[open]")) throw new Error("Modul-Gruppe ab Werk offen");`],
  ["leer/einstellungen-module-daten", "einstellungen/module", `await __ruhig(); ${AUF('#module-karte details[data-gruppe="Daten"] summary')}`],
  // U9 (Plan 09.12.2026): Gruppe „Abwesenheit“ offen mit Zähler in der Kopfzeile; ein Schalter zählt sofort nach, die Gruppe bleibt offen (Antwort vorgetäuscht)
  ["einstellungen/module-gruppe-offen", "einstellungen/module", `const d = document.querySelector('#module-karte details[data-gruppe="Abwesenheit"]'); d.querySelector("summary").click(); await __ruhig();
    const kopf = () => d.querySelector("summary").textContent.normalize("NFKC");   // NFKC: geschütztes Leerzeichen wie Leerzeichen
    if (!d.open || !kopf().includes("9 von 9 an")) throw new Error("Zähler der Gruppe fehlt: " + d.querySelector("summary").textContent);
    const echt = api; api = (m, p, b) => m === "PUT" && p === "/konfig" ? Promise.resolve({werte: {...KONFIG, ...b.werte}}) : echt(m, p, b);
    d.querySelector('[data-name="planung"]').click(); await __ruhig(); api = echt;
    if (!d.open || !kopf().includes("8 von 9 an")) throw new Error("Zähler zählt nach dem Schalten nicht nach");
    d.scrollIntoView({block: "start"});`],
  // U9: Voreinstellung „Einfach“ setzt nur die Module, der Knopf ist danach gedrückt (Antwort vorgetäuscht, nichts wird gespeichert)
  ["einstellungen/module-vorlage", "einstellungen/module", `const echt = api; let gesendet = null; api = (m, p, b) => m === "PUT" && p === "/konfig" ? (gesendet = b, Promise.resolve({werte: {...KONFIG, ...b.werte}})) : m === "GET" && p === "/konfig" && gesendet ? echt(m, p, b).then(r => ({...r, werte: {...r.werte, ...gesendet.werte}})) : echt(m, p, b);
    [...document.querySelectorAll("#module-karte .mo-vorlagen button")].find(b => b.textContent === "Einfach").click(); await __ruhig(); api = echt;
    if (Object.keys(gesendet?.werte || {}).join() !== "module_aus") throw new Error("Voreinstellung schickt mehr als module_aus");
    if (document.querySelector('#module-karte .mo-vorlagen [aria-pressed="true"]')?.textContent !== "Einfach") throw new Error("Voreinstellung nicht gedrückt");`],
  ["leer/einstellungen-demo", "einstellungen", `DEMO = {...DEMO, angebot: true}; await zeigen(); if (!document.querySelector("[data-klick=demoStart]")) throw new Error("Demo-Karte fehlt");`],
  ["leer/einstellungen-mit-sync", "einstellungen", `if (document.querySelector("[data-klick=demoStart]")) throw new Error("Demo-Karte trotz Synchronisieren");`, {vorher: EINGERICHTET}],
  // Arbeitszeit und Regeln: Kind krank, Gleitzeit-Grenzen (Minus 1000 ist zu groß), Feiertage (25.12. ist schon frei), Abschnitte (M4)
  ["einstellungen/regeln-kind-krank-limit", "einstellungen/arbeitszeit", `if (!document.querySelector("#kk-dienst") || !document.querySelector("#kk-gilt").textContent) throw new Error("Kind krank fehlt");`],
  // Fehler 22.11.: Die Wahl zeigt das Dienstverhältnis des gewählten Jahres (GET /urlaub/<J>), nicht das von heute (die Demo ändert keine Regeln, daher der Stub)
  ["einstellungen/regeln-kind-krank-folgejahr", "einstellungen/arbeitszeit", `const echt = api; api = async (m, p, b) => { const r = await echt(m, p, b); return p.startsWith("/urlaub/") ? {...r, kind_krank_dienst: "beamte_by", kind_krank_max: 8} : r; }; jahr++; await zeigen(); if (document.querySelector("#kk-dienst")?.value !== "beamte_by") throw new Error("Kind krank zeigt nicht die Wahl des Jahres");`],
  // Fehler 24.11.: Wechsel der Vorgabe zeigt deren Tage im Feld und im Satz darunter, noch nicht gespeichert (kind_krank_vorgaben aus GET /urlaub/<J>)
  ["einstellungen/regeln-kind-krank-wechsel", "einstellungen/arbeitszeit", `const s = document.querySelector("#kk-dienst"), u = feiertagDaten.u;
    s.value = [...s.options].map(o => o.value).find(v => v !== s.value && v !== "eigen"); s.dispatchEvent(new Event("change", {bubbles: true})); await __ruhig();
    const tage = u.kind_krank_vorgaben[s.value], satz = document.querySelector("#kk-gilt").textContent.normalize("NFKC");   // NFKC: geschütztes Leerzeichen wie Leerzeichen
    if (+document.querySelector("#kk-max").value !== tage) throw new Error("Feld zeigt nicht die Tage der Vorgabe " + s.value + ": " + document.querySelector("#kk-max").value);
    if (!satz.includes(tage + " Tage") || !satz.includes("noch nicht gespeichert")) throw new Error("Satz folgt der Vorgabe nicht: " + satz);
    s.closest(".card").scrollIntoView({block: "center"});`],
  // Folgejahr (24.11.2026): ab 1.11. reicht die Jahr-Leiste bis zum Folgejahr, mit Hinweis „gilt ab 1.1.“; weiter geht es nicht
  // Kappzeit (Auftrag vom 25.11.2026): Regelarbeitszeit Beginn/Ende und Tagesgrenze, je an/aus, ab Werk 06:00–20:00 und 10:00
  ["einstellungen/arbeitszeit-kappzeit", "einstellungen/arbeitszeit", `const h = document.querySelector("#kappzeit-regeln"); if (!h) throw new Error("Abschnitt Regelarbeitszeit fehlt"); ${AUF("#kappzeit-regeln")} h.scrollIntoView();
    if (document.querySelector("#r-rb").value !== "06:00" || document.querySelector("#r-re").value !== "20:00" || document.querySelector("#r-tm").value !== "10:00") throw new Error("Voreinstellung der Kappzeit falsch");
    if (!document.querySelector("#r-rz").checked || !document.querySelector("#r-tg").checked) throw new Error("Regelarbeitszeit oder Tagesgrenze ab Werk aus");`],
  // Recht für genaue Alarme (27.12.2026): Android ohne „Alarme und Erinnerungen“ zeigt unter „Gehen vergessen nach“ Hinweis und Knopf (mind. 44 px hoch); mit Recht ist er nach der Rückkehr weg
  ["einstellungen/arbeitszeit-alarmrecht", "einstellungen/arbeitszeit", `PLATTFORM = "android"; let fehlt = true; window.ZeiterfassungHuelle = {alarmRechtFehlt: () => fehlt, alarmRechtOeffnen() {}}; await zeigen(); ${AUF("#r-gm")}
    const knoepfe = document.querySelectorAll("#inhalt [data-klick=alarmRechtOeffnen]"); if (knoepfe.length !== 1) throw new Error("Knopf „Pünktlich erinnern erlauben“ fehlt oder steht doppelt");
    if (knoepfe[0].getBoundingClientRect().height < 44) throw new Error("Knopf niedriger als 44 px");
    document.querySelector(".alarm-recht").scrollIntoView({block: "center"});
    fehlt = false; document.dispatchEvent(new Event("visibilitychange")); if (document.querySelector(".alarm-recht")) throw new Error("Hinweis bleibt trotz Recht");
    fehlt = true; await zeigen(); ${AUF("#r-gm")} document.querySelector(".alarm-recht").scrollIntoView({block: "center"});`],
  // Hinweis #r-sm-kapp (26.11.2026): „über Mitternacht“ an und Regelarbeitszeit an -> Zeit nach deren Ende verfällt auch nachts
  ["einstellungen/arbeitszeit-mitternacht-kapp", "einstellungen/arbeitszeit", `const s = document.querySelector("#r-sm"); if (!s) throw new Error("Schalter über Mitternacht fehlt");
    if (s.checked) throw new Error("über Mitternacht ab Werk an"); ${AUF("#r-sm")} s.click(); await __ruhig();
    const h = document.querySelector("#r-sm-kapp"); if (!h || h.hidden || !h.textContent.includes("nach 20:00 Uhr")) throw new Error("Hinweis Kappzeit über Mitternacht fehlt");
    h.scrollIntoView({block: "center"});`],
  ["einstellungen/arbeitszeit-folgejahr", "einstellungen/arbeitszeit", `document.querySelector("#j-vor").click(); await __ruhig();
    if (document.querySelector("#j-anzeige").textContent !== "2027" || !document.querySelector(".jahr")?.offsetParent) throw new Error("Jahr-Leiste zeigt das Folgejahr nicht");
    if (!document.querySelector("#folgejahr-hinweis")?.textContent.includes("gilt ab 1.1.2027")) throw new Error("Hinweis zum Folgejahr fehlt");
    if (!document.querySelector("#j-vor").disabled) throw new Error("Jahr-Leiste reicht über das Folgejahr hinaus");`],
  // Zusatzurlaub (23.11.2026): Art und eigener Wert in den Regeln; „Regeln speichern“ schickt beide mit (Antwort vorgetäuscht, nichts wird gespeichert)
  ["einstellungen/regeln-zusatzurlaub", "einstellungen/arbeitszeit", `${AUF("#r-za")} document.querySelector("#r-za").value = "schwerbehinderung";
    const echt = api; let gesendet = null; api = (m, p, b) => m === "PUT" && p === "/konfig" ? (gesendet = b, Promise.resolve({werte: KONFIG})) : echt(m, p, b);
    document.querySelector("[data-klick=regelnSpeichern]").click(); await __ruhig(); api = echt;
    if (gesendet?.werte.zusatzurlaub_art !== "schwerbehinderung" || !("zusatzurlaub_tage" in gesendet.werte)) throw new Error("Zusatzurlaub wird nicht gespeichert");`],
  // Debugging 29.11. ezurlaub: Schalter „Urlaub bei Elternzeit kürzen (§ 17 BEEG)“ ab Werk aus; an gespeichert steht er gesetzt da und im Satz der Version
  ["einstellungen/regeln-elternzeit-kuerzen", "einstellungen/arbeitszeit", `if (!document.querySelector("#r-ek") || document.querySelector("#r-ek").checked) throw new Error("Schalter Kürzung bei Elternzeit fehlt oder ist ab Werk an");
    await api("PUT", "/konfig", {modus: "rueckwirkend", werte: {elternzeit_kuerzen: true}}); await zeigen(); await __ruhig();
    ${AUF("#r-ek")} const s = document.querySelector("#r-ek"); if (!s.checked) throw new Error("Schalter nach dem Speichern nicht gesetzt");
    if (!document.querySelector("#inhalt").innerText.includes("Urlaub bei Elternzeit gekürzt")) throw new Error("Satz der Version nennt die Kürzung nicht");
    s.scrollIntoView({block: "center"});`],
  ["einstellungen/regeln-gleitzeit-grenzen", "einstellungen/arbeitszeit", `if (!document.querySelector("#r-zm")) throw new Error("Grenze im Minus fehlt"); ${AUF("#r-zm")} document.querySelector("#r-zs").closest("details").scrollIntoView({block: "start"});`],
  // Hinweis 0 (23.11.2026): Minus 0 = kein Hinweis ist erlaubt, ohne Meldung, und wird als 0 gespeichert (Antwort vorgetäuscht, nichts wird gespeichert).
  // Die Antwort übernimmt nur die Grenze: Uhrzeiten gibt der Dienst als Minuten zurück, die gesendeten hh:mm-Texte zeigten „NaN:NaN“ (Sichtung 26.11.2026).
  ["einstellungen/regeln-gleitzeit-grenzen-null", "einstellungen/arbeitszeit", `document.querySelector("#r-zm").value = "0";
    const echt = api; let gesendet = null, minus = () => ({zutun_saldo_minus: gesendet.werte.zutun_saldo_minus});
    api = (m, p, b) => m === "PUT" && p === "/konfig" ? (gesendet = b, Promise.resolve({werte: {...KONFIG, ...minus()}}))
      : m === "GET" && p === "/konfig" && gesendet ? echt(m, p, b).then(r => ({...r, werte: {...r.werte, ...minus()}})) : echt(m, p, b);
    document.querySelector("[data-klick=regelnSpeichern]").click(); await __ruhig(); api = echt;
    if (document.querySelector("#r-fehler .fehler")) throw new Error("Meldung bei Grenze 0");
    if (document.querySelector("#r-zm")?.value !== "0") throw new Error("Bild zeigt die Grenze 0 nicht");   // Antworten (Speichern, Neuladen) mit den gesendeten Werten, sonst glich das Bild „regeln-gleitzeit-grenzen“ (Prüfbefund 24.11.2026)
    if (gesendet?.werte.zutun_saldo_minus !== 0) throw new Error("Grenze 0 wird nicht gespeichert");
    ${AUF("#r-zm")} document.querySelector("#r-zm").scrollIntoView({block: "center"});`],
  ["einstellungen/regeln-gleitzeit-grenzen-fehler", "einstellungen/arbeitszeit", `document.querySelector("#r-zm").value = "1000"; document.querySelector("[data-klick=regelnSpeichern]").click(); ${FEHLER_DA("#r-fehler", "#r-zm", "1000")} ${FOKUS_AUF("#r-zm")}
    if (!document.querySelector("#r-zm").closest("details").open) throw new Error("Gruppe des Fehlerfelds nicht aufgeklappt");`],
  // „Ab diesem Datum“ mit leerem Datum (Nacharbeit P1): Der Dienst meldet das Datum, der Fokus steht im Datumsfeld
  ["einstellungen/regeln-ab-datum-fehler", "einstellungen/arbeitszeit", `document.querySelector("input[name=r-modus][value=ab_datum]").click(); document.querySelector("#r-ab").value = "";
    document.querySelector("[data-klick=regelnSpeichern]").click(); ${FEHLER_DA("#r-fehler", "#r-ab", "")} ${FOKUS_AUF("#r-ab")}`],
  // U7 (Plan 09.12.2026): Nach einer Änderung erscheint die Leiste „Regeln speichern“ und bleibt beim Rollen im Bild (über der Tableiste)
  ["einstellungen/arbeitszeit-leiste", "einstellungen/arbeitszeit", `${AUF("#r-ws")} document.querySelector("[data-klick=schritt][data-arg*='r-ws']:last-of-type").click(); await __ruhig();
    const l = document.querySelector(".regeln-leiste"); if (l.hidden) throw new Error("Leiste nach der Änderung nicht sichtbar");
    document.querySelector("#regeln-karte").scrollIntoView({block: "start"}); await __ruhig();
    const r = l.getBoundingClientRect(); if (r.bottom > innerHeight || r.top < 0) throw new Error("Leiste klebt nicht im Bild: " + r.top + " bis " + r.bottom);`],
  // U15: „Rückwirkend“ fragt vor dem Speichern mit den Zahlen der Vorschau (nicht bestätigt, nichts gespeichert)
  ["einstellungen/arbeitszeit-rueckfrage", "einstellungen/arbeitszeit", `${VORSCHAU_ALS} ${AUF("#r-ws")} __f("#r-ws", "30"); document.querySelector("input[name=r-modus][value=rueckwirkend]").click();
    document.querySelector("[data-klick=regelnSpeichern]").click(); await __ruhig(); api = echt;
    const t = (document.querySelector("#blatt.auf")?.textContent || "").normalize("NFKC"); if (!t.includes("212 Tage") || !t.includes("+03:20")) throw new Error("Rückfrage ohne Zahlen: " + t);
    if (document.querySelector("#frage-ja")?.textContent !== "Regeln rückwirkend speichern") throw new Error("Knopf der Rückfrage nennt die Aktion nicht");`, {fokus: true}],
  // U7: Liste der Gültigkeiten nennt bei einer späteren Regel nur, was sich geändert hat
  ["einstellungen/arbeitszeit-gueltigkeiten", "einstellungen/arbeitszeit", `const echt = api; api = (m, p, b) => m === "GET" && p === "/konfig" ? echt(m, p, b).then(r => ({...r, versionen: [r.versionen[0], {ab: "2026-03-01", werte: {...r.versionen[0].werte, wochenstunden: 30}}]})) : echt(m, p, b);
    seitenCacheLeeren(); await zeigen(); await __ruhig(); api = echt;
    const z = [...document.querySelectorAll("#inhalt .card")].find(k => k.querySelector("h2")?.textContent === "Gültigkeit der Regeln");
    const zweite = (z.querySelectorAll(".zeile small")[1]?.textContent || "").normalize("NFKC");   // NFKC: geschütztes Leerzeichen wie Leerzeichen
    if (!zweite.includes("30 Std.") || zweite.includes("Bayern")) throw new Error("Zeile zeigt nicht nur das Geänderte: " + zweite);
    z.scrollIntoView({block: "start"});`],
  // Dienstverhältnis (Prüfbefund 23.11.2026): eigene Wahl außerhalb der Karte Kind krank, und die Meldung bei einem Wert, den der Server ablehnt
  ["einstellungen/regeln-dienstverhaeltnis", "einstellungen/arbeitszeit", `if (!document.querySelector("#dv-wahl")?.offsetParent || !document.querySelector("#dv-speichern")) throw new Error("Wahl Dienstverhältnis fehlt");`],
  ["einstellungen/regeln-dienstverhaeltnis-fehler", "einstellungen/arbeitszeit", `const s = document.querySelector("#dv-wahl"); s.add(new Option("x", "x")); s.value = "x"; document.querySelector("#dv-speichern").click(); ${FEHLER_DA("#dv-fehler", "#dv-wahl", "x")}`],
  // Eigene Frist (23.11.2026, andere Beamte): Tag und Ansparen erscheinen nur bei dieser Wahl; ein 29.02. meldet der Server, die Eingabe bleibt
  ["einstellungen/regeln-dienstverhaeltnis-eigen", "einstellungen/arbeitszeit", `const s = document.querySelector("#dv-wahl"); s.value = "eigen"; s.dispatchEvent(new Event("change", {bubbles: true}));
    if (!document.querySelector("#dv-frist")?.offsetParent || !document.querySelector("#dv-ansparen")) throw new Error("Frist und Ansparen fehlen");
    document.querySelector("#dv-frist").value = "29.02."; document.querySelector("#dv-speichern").click(); ${FEHLER_DA("#dv-fehler", "#dv-frist", "29.02.")} ${FOKUS_AUF("#dv-frist")}
    document.querySelector("#dv-wahl").scrollIntoView({block: "start"});`],
  // Kappung der Gleitzeit (23.11.2026): Regel, Stichtag, Grenze, erstes Jahr und die genehmigte Übernahme des Jahres; Fehler bleibt mit der Eingabe stehen
  ["einstellungen/regeln-kappung", "einstellungen/arbeitszeit", `const k = document.querySelector("#kappung");
    if (!k || !document.querySelector("#r-kp") || !document.querySelector("#r-ka") || !document.querySelector("#kp-ue") || !document.querySelector("#kp-gilt").textContent) throw new Error("Kappung fehlt");
    ${AUF("#kappung")} k.closest("details").scrollIntoView({block: "start"});`],
  ["einstellungen/regeln-kappung-fehler", "einstellungen/arbeitszeit", `document.querySelector("#kp-ue").value = "abc"; document.querySelector("#kp-speichern").click(); ${FEHLER_DA("#kp-fehler", "#kp-ue", "abc")} ${FOKUS_AUF("#kp-ue")}`],
  ["einstellungen/feiertage", "einstellungen/arbeitszeit", `if (!document.querySelector("#ft-liste [data-ft]")) throw new Error("Feiertage fehlen"); ${AUF("#r-bl")}`],
  ["einstellungen/feiertag-fehler", "einstellungen/arbeitszeit", `document.querySelector("#ft-datum").value = "2026-12-25"; document.querySelector("#ft-name").value = "Probe"; document.querySelector("#ft-anlegen").click(); ${FEHLER_DA("#ft-fehler", "#ft-name", "Probe")}`],
  ["einstellungen/abschnitt-teilzeit-stunden", "einstellungen/arbeitszeit", `if (!document.querySelector("#inhalt").textContent.includes("Sollzeit pro Woche: 18:00\u00a0Std.")) throw new Error("Sollzeit fehlt"); document.querySelector(".abschnitt-zeile").click(); await __ruhig(); if (!document.querySelector("#a-std").readOnly) throw new Error("Wochenstunden nicht nur Anzeige");`,
    {vorher: ABSCHNITT({arbeitstage: "Mo,Di,Mi,Do", stunden_je_tag: {Mo: "6", Di: "4", Mi: "4", Do: "4"}}), fokus: true}],
  ["einstellungen/abschnitt-stunden-teilweise", "einstellungen/arbeitszeit", `document.querySelector("[data-klick=abschnittBearbeiten]:not(.abschnitt-zeile)").click(); await __ruhig(); const art = document.querySelector("#a-art"); art.value = "teilzeit"; art.dispatchEvent(new Event("change")); document.querySelector("#a-t-Mo").value = "6"; document.querySelector("#a-ok").click(); ${FEHLER_DA("#a-fehler", "#a-t-Mo", "6")}`,
    {fokus: true}],
  // Nacharbeit Runde 3 (Tagesblatt bedienen): eine unlesbare Angabe bei Stunden je Tag („6h“) lehnt der Dienst ab; die Meldung markiert das Feld und nennt die Kurzform
  ["einstellungen/abschnitt-stunden-format", "einstellungen/arbeitszeit", `document.querySelector("[data-klick=abschnittBearbeiten]:not(.abschnitt-zeile)").click(); await __ruhig(); const art = document.querySelector("#a-art"); art.value = "teilzeit"; art.dispatchEvent(new Event("change"));
    const tage = [...document.querySelectorAll("#a-tage input:checked")].map(e => e.value); tage.forEach((t, i) => { document.querySelector("#a-t-" + t).value = i ? "6" : "6h"; });
    document.querySelector("#a-ok").click(); ${FEHLER_DA("#a-fehler", "#a-t-Mo", "6h")} ${FOKUS_AUF("#a-t-Mo")}
    if (!document.querySelector("#a-fehler").textContent.includes("Kurz geht auch")) throw new Error("Kurzform fehlt in der Meldung");`, {fokus: true}],
  // Nacharbeit 06.12.2026: „Abbrechen“ mit Eingaben im Abschnitt fragt erst; „Weiter bearbeiten“ lässt Blatt und Eingabe stehen
  ["einstellungen/abschnitt-abbrechen-fragt", "einstellungen/arbeitszeit", `document.querySelector("[data-klick=abschnittBearbeiten]:not(.abschnitt-zeile)").click(); await __ruhig();
    __f("#blatt-inh #a-bis", "2099-12-31"); document.querySelector("#a-zu").click(); await __ruhig();
    const ja = document.querySelector("#blatt.auf #frage-ja"); if (ja?.textContent !== "Änderungen verwerfen") throw new Error("keine Rückfrage vor dem Verwerfen");
    document.querySelector("#frage-nein").click(); await __ruhig();
    if (document.querySelector("#blatt.auf #a-bis")?.value !== "2099-12-31") throw new Error("Eingabe nach „Weiter bearbeiten“ verloren");`, {fokus: true}],
  ["einstellungen/abschnitt-weg1", "einstellungen/arbeitszeit", `if (!document.querySelector("#inhalt").textContent.includes("verteilt auf die Arbeitstage der Regeln")) throw new Error("Weg 1 fehlt");`, {vorher: ABSCHNITT({arbeitstage: "", wochenstunden: 20})}],
  // Person und Startwerte: Startwerte (Zukunft ist ein Fehler, am 1.1. nur die Gleitzeit offen), Kopf des Monatsnachweises (81 Zeichen sind zu viel)
  ["einstellungen/startwerte", "einstellungen/person", `if (!document.querySelector("#sw-ab")) throw new Error("Startwerte fehlen");`],
  ["einstellungen/startwerte-fehler", "einstellungen/person", `document.querySelector("#sw-ab").value = "2099-01-02"; document.querySelector("#sw-speichern").click(); ${FEHLER_DA("#sw-fehler", "#sw-ab", "2099-01-02")} ${FOKUS_AUF("#sw-ab")}`],
  ["einstellungen/startwerte-01-01", "einstellungen/person", `const ab = document.querySelector("#sw-ab"); ab.value = "2026-01-01"; ab.dispatchEvent(new Event("change")); await __ruhig(); if (!document.querySelector("#sw-ho").disabled || document.querySelector("#sw-gleitzeit").disabled) throw new Error("Sperre am 1.1. fehlt");`],
  // Debugging 16.12.2026: Beim Tippen der Jahreszahl fragt kein Zwischenwert („0002-…“) den Dienst (sonst 400 in der Konsole); die Zukunft meldet das Feld selbst
  ["einstellungen/startwerte-jahr-tippen", "einstellungen/person", `const ab = document.querySelector("#sw-ab"), echt = api; let fragen = 0; api = (m, p, b) => { if (p.startsWith("/startwerte?")) fragen++; return echt(m, p, b); };
    for (const w of ["0002-03-04", "0020-03-04", "0202-03-04"]) { ab.value = w; ab.dispatchEvent(new Event("change")); await __ruhig(); }
    if (fragen) throw new Error("Zwischenwert fragt den Dienst: " + fragen);
    ab.value = "2099-01-02"; ab.dispatchEvent(new Event("change")); await __ruhig(); api = echt;
    if (fragen || !document.querySelector("#sw-fehler .fehler")) throw new Error("Zukunft nicht im Feld gemeldet");`],
  // Nach der Einrichtung „Ab heute“ steht ihr Tag schon im Feld (Antwort von GET /startwerte mit vorschlag vorgetäuscht), ohne „Startwerte löschen“
  ["einstellungen/startwerte-vorschlag", "einstellungen/person", `const echt = api; api = async (m, p, b) => m === "GET" && p === "/startwerte" ? {...await echt(m, p, b), ab: "", vorschlag: "2026-11-02"} : echt(m, p, b);
    await zeigen(); await __ruhig(); api = echt;
    if (document.querySelector("#sw-ab").value !== "2026-11-02" || document.querySelector("#sw-loeschen")) throw new Error("Vorschlag nicht im Feld");
    if (!document.querySelector("#sw-bis").textContent.includes("01.11.2026")) throw new Error("Stand bis zum Vortag nicht vorbelegt");`],
  // Web-Fund 2 (08.12.2026): ein Sync im Hintergrund zeichnet nicht über eine ungespeicherte Eingabe, sondern zeigt den Hinweis „Neuer Stand“
  ["einstellungen/person-neuer-stand", "einstellungen/person", `const f = document.querySelector("#sw-ho"); f.value = "12:34"; f.dispatchEvent(new Event("input", {bubbles: true})); f.blur();
    neuZeichnen(); await __ruhig(); if (document.querySelector("#sw-ho").value !== "12:34") throw new Error("Eingabe verloren");
    if (!document.querySelector("#inhalt .neuer-stand [data-klick=zeigen]")) throw new Error("Hinweis „Neuer Stand“ fehlt");`],
  ["einstellungen/person-nachweis-kopf", "einstellungen/person", `if (!document.querySelector("#nk-name")) throw new Error("Kopf des Monatsnachweises fehlt");`],
  ["einstellungen/person-nachweis-kopf-fehler", "einstellungen/person", `document.querySelector("#nk-name").value = "x".repeat(81); document.querySelector("#nk-speichern").click(); ${FEHLER_DA("#nk-fehler", "#nk-name", "x".repeat(81))}`],
  // Über die App (seit 09.12.2026, U11; die Namen „geraete-update-…“ bleiben wegen Referenzbildern und Wiki-Bildern): Schalter der Update-Prüfung
  // (nur Windows- und Android-App, hier nachgestellt)
  ["einstellungen/geraete-update-an", "einstellungen/ueber", UPDATE_ALS(true)],
  ["einstellungen/geraete-update-aus", "einstellungen/ueber", UPDATE_ALS(false)],
  ["einstellungen/geraete-update-bereit", "einstellungen/ueber", UPDATE_SELBST(`{bereit: "20261208.1200"}`, `if (!document.querySelector("#up-auto")?.checked || !document.querySelector("[data-klick=updateInstallieren]")) throw new Error("Schalter „Updates automatisch installieren“ oder „Jetzt installieren“ fehlt"); if (document.querySelector("#inhalt").textContent.includes("lädt die neue Version im Hintergrund.")) throw new Error("Geladenes Paket als „lädt“ beschrieben");`)],
  // Wiki-Bilder (11.12.2026): Windows- und Android-App mit beiden Schaltern an, keine neuere Version (kein „lädt“, kein „Jetzt installieren“)
  ["einstellungen/geraete-update-selbst-an", "einstellungen/ueber", UPDATE_SELBST(`{neuer: false, neueste: "20261101.1200"}`, `if (!document.querySelector("#up-an")?.checked || !document.querySelector("#up-auto")?.checked || document.querySelector("[data-klick=updateInstallieren]")) throw new Error("Beide Schalter an ohne „Jetzt installieren“ erwartet");`)],
  ["einstellungen/geraete-update-fehler", "einstellungen/ueber", UPDATE_SELBST(`{fehler: "Die Signatur des Pakets passt nicht. Nicht installiert."}`, `if (!document.querySelector("#up-fehler .fehler")?.textContent.includes("Signatur")) throw new Error("Fehler des Selbst-Updates nicht sichtbar");`)],
  ["einstellungen/geraete-update-auto-aus", "einstellungen/ueber", UPDATE_SELBST(`{auto: false, neuer: false, neueste: "20261201.1200"}`, `if (document.querySelector("#up-auto")?.checked !== false || document.querySelector("[data-klick=updateInstallieren]")) throw new Error("Schalter aus erwartet, ohne „Jetzt installieren“");`)],
  ["einstellungen/geraete-update-link", "einstellungen/ueber", UPDATE_SELBST(`{art: "link"}`, `if (document.querySelector("#up-auto")) throw new Error("Server und Web-App haben keinen Schalter fürs Installieren");`)],
  ["einstellungen/geraete-update-installiert", "einstellungen/ueber", UPDATE_SELBST(`{installiert: "20261208.1200"}`, `await updateInstalliertMelden(); await __ruhig(); const t = document.querySelector("#toast"); if (!t?.textContent.includes("Neue Version installiert")) throw new Error("Hinweis „Neue Version installiert“ fehlt"); toast(t.textContent, 600000, true);`)],
  // Prüfung A6 Runde 2: Android ohne „Unbekannte Apps installieren“ zeigt den Hinweis mit „Einstellung öffnen“; zurück in der App mit Erlaubnis ist er weg
  ["einstellungen/geraete-update-erlaubnis", "einstellungen/ueber", `PLATTFORM = "android"; const echtSync = api; api = async (m, p, b) => p === "/abgleich" ? {...await echtSync(m, p, b), plattform: "android"} : echtSync(m, p, b); let erlaubt = false; window.ZeiterfassungHuelle = {updateErlaubt: () => erlaubt, updateErlaubnisOeffnen() {}}; ${UPDATE_ALS(true)}
    if (document.querySelectorAll("#inhalt [data-klick=updateErlaubnisOeffnen]").length !== 1) throw new Error("Knopf „Einstellung öffnen“ fehlt oder steht doppelt");
    erlaubt = true; document.dispatchEvent(new Event("visibilitychange")); if (document.querySelector(".update-erlaubnis")) throw new Error("Hinweis bleibt trotz Erlaubnis");
    erlaubt = false; await zeigen();`],
  // T6b (10.12.2026): „Jetzt auf Update prüfen“ in der Karte „Neue Version“: Windows mit neuer Version, aktuell, zu früh (429), Server-Admin mit Link,
  // Web-App (prüft ihren Service Worker bzw. /version beim eigenen Server, hier nachgestellt)
  ["einstellungen/ueber-update-jetzt-neu", "einstellungen/ueber", UPDATE_JETZT("{}", UPDATE_NEU, ERGEBNIS_HAT("verfügbar") + ERGEBNIS_OHNE("im Hintergrund"))],
  ["einstellungen/ueber-update-jetzt-aktuell", "einstellungen/ueber", UPDATE_JETZT("{}", `({...stand, ergebnis: "aktuell"})`, ERGEBNIS_HAT("Aktuell"))],
  ["einstellungen/ueber-update-jetzt-warten", "einstellungen/ueber", UPDATE_JETZT("{}", `Promise.reject(new Error("Gerade erst gefragt. Bitte in einer Minute noch einmal."))`,
    `if (!document.querySelector("#up-ergebnis .fehler")?.textContent.includes("einer Minute")) throw new Error("Meldung „Gerade erst gefragt“ fehlt");`)],
  ["einstellungen/ueber-update-jetzt-server", "einstellungen/ueber", UPDATE_JETZT(`{art: "link"}`, UPDATE_NEU,
    ERGEBNIS_OHNE("verfügbar") + `if (!document.querySelector('#up-ergebnis a[href$="Zeiterfassung-Server-Docker.zip"]')) throw new Error("Link „Jetzt aktualisieren“ zur Zip des Servers fehlt");`)],
  ["einstellungen/ueber-update-jetzt-web", "einstellungen/ueber", `PLATTFORM = "browser"; const echt = api; api = async (m, p, b) => p === "/update" ? Promise.reject(new Error("Nicht gefunden")) : echt(m, p, b);
    versionJetzt = async () => false; await zeigen(); if (document.querySelector("#up-an")) throw new Error("Web-App zeigt den Schalter der Update-Prüfung");
    document.querySelector("[data-klick=updateJetzt]").click(); await __ruhig(); ${ERGEBNIS_HAT("Aktuell")}`],
  // Debugging 29.11. fehlerprotokoll: Über die App mit leerem und mit gefülltem Fehlerprotokoll (feste, erfundene Einträge, langer Text bricht um)
  ["einstellungen/ueber-leer", "einstellungen/ueber", `speicher.s("ho_fehlerprotokoll", "[]"); await zeigen(); if (!document.querySelector("#fehler-karte .leer")) throw new Error("Leer-Text fehlt");`],
  // Plan 8a: Stand vor dem Release mit der festen Prüfversion (im Zustand eingefroren, nie die echte Version): Über die App und Fußzeile nennen
  // sie verständlich; data-version-zeigen nimmt beide von der Versions-Maske in messen() aus. neuVorher/NEU_VERSION: kein Hinweis „Neu in dieser
  // Version“ durch den Wechsel von der gestempelten zur eingefrorenen Version
  ["einstellungen/ueber-pruefversion", "einstellungen/ueber", `APP_VERSION = neuVorher = PRUEFVERSION; speicher.s(NEU_VERSION, PRUEFVERSION); versionZeigen(); speicher.s("ho_fehlerprotokoll", "[]");
    await zeigen(); if (blattOffen()) blattZu();
    const orte = [...document.querySelectorAll("#inhalt .app-version, #app-version")];
    if (orte.length !== 2 || orte.some(e => !APP_NAME || e.textContent !== APP_NAME + " " + PRUEFVERSION_TEXT)) throw new Error("Name und Prüfversion nicht verständlich angezeigt");
    orte.forEach(e => { e.dataset.versionZeigen = ""; });`],
  // Zuerst ein echter Fehler über den Fänger in grundlage.js: genau ein Eintrag, ohne die Uhrzeit; danach feste Einträge für ein ruhiges Bild
  ["einstellungen/ueber-fehler", "einstellungen/ueber", `speicher.s("ho_fehlerprotokoll", "[]"); window.dispatchEvent(new ErrorEvent("error", {message: "Probe 08:15"}));
    const probe = fehlerListe(); if (probe.length !== 1 || probe[0].text.includes("08:15") || !probe[0].version) throw new Error("Fänger merkt den Fehler nicht");
    speicher.s("ho_fehlerprotokoll", JSON.stringify([
    {zeit: "2026-11-29T08:15:00.000Z", seite: "tag", text: "Cannot read properties of undefined (reading [Text]) in tagblatt.js", version: "20261129.0537", fassung: "server"},
    {zeit: "2026-11-28T17:02:00.000Z", seite: "sync", text: "Serverfehler 500 bei PUT tag", version: "20261129.0537", fassung: "android"}]));
    await zeigen(); if (document.querySelectorAll("#fehler-liste .zeile").length !== 2) throw new Error("Fehlerliste fehlt");`],
  // Debugging 29.11. fehlerprotokoll: „Leeren“ fragt vorher (nicht bestätigt, die Liste bleibt)
  ["einstellungen/ueber-leeren-rueckfrage", "einstellungen/ueber", `speicher.s("ho_fehlerprotokoll", JSON.stringify([{zeit: "2026-11-29T08:15:00.000Z", seite: "tag", text: "Serverfehler 500 bei PUT tag", version: "20261129.0537", fassung: "server"}]));
    await zeigen(); document.querySelector("[data-klick=fehlerLeeren]").click(); await __ruhig();
    if (!document.querySelector("#blatt.auf #frage-ja")?.textContent.includes("Protokoll leeren") || fehlerListe().length !== 1) throw new Error("Rückfrage vor dem Leeren fehlt");`, {fokus: true}],
];
// Anmeldedienst einer Admin-Person: zwei Personen, ein Eintrag im Papierkorb; „Passwort zurücksetzen“ liefert einen erfundenen Einmal-Code im Kopf
// offen: „Neu anlegen“ ist frei; rolle409: POST anmeldedienst/admin/rolle lehnt ab wie der Anmeldedienst beim letzten Admin (TEXT_LETZTER_ADMIN);
// mail400: POST anmeldedienst/admin/mail lehnt die Adresse ab (TEXT_MAIL); versand: E-Mail-Versand eingerichtet (mail_versand, N15);
// regeln400: POST anmeldedienst/admin/passwort-regeln lehnt die Mindestlänge ab (Z9, TEXT_PASSWORT_LAENGE);
// smtp: gespeicherte Einrichtung (smtp_anzeige, N15c, JSON); smtp400: POST anmeldedienst/admin/smtp lehnt den Server ab (TEXT_SMTP_HOST); test-mail antwortet ok;
// geraete: Liste „Angemeldete Geräte“ (JavaScript, Antwort von GET anmeldedienst/sitzungen), ZWEI_GERAETE passt zu Annas „2 Geräte“ in der Personenliste (Wiki-Bilder)
const LETZTER_ADMIN = "Das ist der letzte Admin. Bitte vorher eine andere Person zum Admin machen.";
const MAIL_UNGUELTIG = "Die E-Mail-Adresse braucht ein @ mit einem Namen davor und einer Domain mit Punkt dahinter, höchstens 80 Zeichen.";   // anmeldedienst.TEXT_MAIL
const REGELN_LAENGE = "Die Mindestlänge braucht eine ganze Zahl von 1 bis 128.";   // anmeldedienst.TEXT_PASSWORT_LAENGE
const SMTP_HOST_FALSCH = "Der SMTP-Server braucht einen Namen oder eine IP-Adresse, ohne https://, Pfad und Leerzeichen.";   // anmeldedienst.TEXT_SMTP_HOST
// Z10: Anmeldesperren wie anmeldesperren() des Anmeldedienstes; sperren: JavaScript-Ausdruck, "undefined" wie ein älterer Anmeldedienst ohne das Feld
const SPERREN_LEER = '{namen: [], unbekannt: 0, adressen: 0}';
const SPERREN_BEN = '{namen: [{id: "b2", benutzer: "ben", anzeige: "ben", bis: Date.UTC(2026, 10, 28, 16, 30) / 1000, name: true, gesamt: true}], unbekannt: 2, adressen: 1}';
const ADMIN_ALS = ({offen = true, einladung = false, rolle409 = false, mail400 = false, geraete = NUR_DIESER, versand = false, vorlagen = "[]", smtp = "null", smtp400 = false, regeln400 = false, sperren = SPERREN_LEER} = {}) => `const holen = fetch; window.fetch = (u, o) => ${regeln400 ? `String(u).startsWith("anmeldedienst/admin/passwort-regeln") ? Promise.resolve(new Response(JSON.stringify({fehler: ${JSON.stringify(REGELN_LAENGE)}}), {status: 400})) : ` : ""}${smtp400 ? `String(u).startsWith("anmeldedienst/admin/smtp") ? Promise.resolve(new Response(JSON.stringify({fehler: ${JSON.stringify(SMTP_HOST_FALSCH)}}), {status: 400})) : ` : ""}String(u).startsWith("anmeldedienst/admin/test-mail") ? Promise.resolve(new Response('{"ok": true}', {status: 200})) : ${rolle409 ? `String(u).startsWith("anmeldedienst/admin/rolle") ? Promise.resolve(new Response(JSON.stringify({fehler: ${JSON.stringify(LETZTER_ADMIN)}}), {status: 409})) : ` : ""}${mail400 ? `String(u).startsWith("anmeldedienst/admin/mail") ? Promise.resolve(new Response(JSON.stringify({fehler: ${JSON.stringify(MAIL_UNGUELTIG)}}), {status: 400})) : ` : ""}String(u).startsWith("anmeldedienst/admin/passwort-zuruecksetzen") || String(u).startsWith("anmeldedienst/admin/einladung") ? Promise.resolve(new Response('{"ok": true}', {status: 200, headers: {"X-Zeiterfassung-Code": "k3Vq-Zt8Lw_x2NpA"}})) : String(u).startsWith("anmeldedienst/sitzungen") ? Promise.resolve(new Response(JSON.stringify({sitzungen: ${geraete}}), {status: 200})) : String(u).startsWith("anmeldedienst/personen") ? Promise.resolve(new Response(JSON.stringify({personen: [{id: "a1", benutzer: "anna", mail: "anna@example.org", anzeige: "Anna Beispiel", admin: true, gesperrt: false, passwort_offen: false, geraete: 2}, {id: "b2", benutzer: "ben", mail: "ben.b@example.org", anzeige: "ben", admin: false, gesperrt: true, passwort_offen: true}], neu_anlegen_offen: ${offen}, neu_anlegen_einladung: ${einladung}, einladungen: 2, mail_versand: ${versand}, smtp_vorlagen: ${vorlagen}, smtp: ${smtp}, papierkorb: [{name: "2026-11-18_1200_c3", datum: "2026-11-18T12:00", groesse: 1258291}], anmeldesperren: ${sperren}}), {status: 200})) : holen(u, o); abmeldenKnopf("Anna%20Beispiel"); BENUTZER = "anna"; ADMIN = true; await zeigen(); ${BENUTZER_OHNE_AT}`;
const ADMIN_STUB = ADMIN_ALS();
// N15b: zwei Vorlagen wie in anmeldedienst/smtp_vorlagen.json, eine davon nicht nutzbar (ausgegraut mit Grund)
const SMTP_PROBE = JSON.stringify([{id: "gmail", name: "Gmail / Google Workspace", host: "smtp.gmail.com", port: 465, verschluesselung: "ssl", benutzer: "ganze E-Mail-Adresse",
  hinweis: "App-Passwort nötig (Google-Konto mit 2-Schritt-Bestätigung). Das normale Passwort geht nicht.", nutzbar: true},
  {id: "outlook", name: "Microsoft Outlook.com", host: "smtp-mail.outlook.com", port: 587, verschluesselung: "starttls", benutzer: "ganze E-Mail-Adresse",
  hinweis: "Outlook.com verlangt Anmeldung mit OAuth2. Mit Benutzername und Passwort geht der Versand hier nicht.", nutzbar: false}]);
// N15c: gespeicherte Einrichtung wie smtp_anzeige des Anmeldedienstes (nie das Passwort, nur „gesetzt“)
const SMTP_GESPEICHERT = JSON.stringify({eingerichtet: true, host: "smtp.example.org", port: 465, verschluesselung: "ssl", benutzer: "zeit@example.org",
  absender: "zeit@example.org", basis: "https://zeit.example.org", passwort_gesetzt: true, fehler: ""});
const SMTP_KAPUTT = JSON.stringify({...JSON.parse(SMTP_GESPEICHERT), fehler: "Das gespeicherte Passwort lässt sich nicht mehr lesen. Bitte das Passwort neu eintragen."});
export const LEER_ADMIN = [
  // Z5: Admin meldet eine Person überall ab, Rückfrage (nicht bestätigt); Knopfzeile mit „Überall abmelden“ je Person
  ["leer/einstellungen-sitzungen-admin-rueckfrage", "einstellungen/geraete", `${ADMIN_ALS({geraete: ZWEI_GERAETE})} await __ruhig();
    document.querySelector("[data-klick=adminSitzungenBeenden]").click(); await __ruhig();
    if (!document.querySelector("#blatt.auf #frage-ja")?.textContent.includes("Überall abmelden")) throw new Error("Rückfrage vor „Überall abmelden“ fehlt");`, {vorher: EINGERICHTET, fokus: true}],
  ["leer/einstellungen-admin", "einstellungen/geraete", ADMIN_STUB, {vorher: EINGERICHTET}],
  // N15: mit E-Mail-Versand (mail_versand): Knopf „Test-Mail an mich“, bei ben „E-Mail unbestätigt“
  ["leer/einstellungen-admin-mail-versand", "einstellungen/geraete", `${ADMIN_ALS({versand: true})}
    if (!document.querySelector("[data-klick=adminTestMail]") || !document.querySelector("#inhalt").innerText.includes("E-Mail unbestätigt")) throw new Error("Test-Mail oder „E-Mail unbestätigt“ fehlt");`, {vorher: EINGERICHTET}],
  // N15b/N15c: E-Mail-Versand einrichten (leer) mit Anbieter Gmail: Felder gefüllt, Hinweis des Anbieters, Outlook.com ausgegraut, Passwortfeld leer,
  // keine Zeilen für compose.yaml mehr (die Verwaltung speichert selbst)
  ["leer/einstellungen-admin-mail-einrichten", "einstellungen/geraete", `${ADMIN_ALS({vorlagen: SMTP_PROBE})} const s = document.querySelector("#ad-sv"); s.closest("details").open = true;
    s.value = "gmail"; s.dispatchEvent(new Event("change", {bubbles: true})); await __ruhig(); s.focus();
    if (document.querySelector("#ad-sh").value !== "smtp.gmail.com" || document.querySelector("#ad-spw").value !== "" || document.querySelector("#ad-sz")
      || !document.querySelector("#ad-sv option[value=outlook]").disabled || !document.querySelector("#ad-sv-hinweis").textContent.includes("App-Passwort")
      || !document.querySelector("[data-klick=smtpSpeichern]") || document.querySelector("[data-klick=smtpAus]")) throw new Error("Einrichtung mit Vorlage unvollständig");`, {vorher: EINGERICHTET, fokus: true}],
  // N15c: gespeichert mit Passwort: Felder aus smtp_anzeige, Passwortfeld leer mit „Passwort gespeichert“, Knöpfe Passwort entfernen und Ausschalten
  ["leer/einstellungen-admin-mail-gespeichert", "einstellungen/geraete", `${ADMIN_ALS({versand: true, vorlagen: SMTP_PROBE, smtp: SMTP_GESPEICHERT})} document.querySelector("#ad-sv").closest("details").open = true; await __ruhig();
    if (document.querySelector("#ad-sh").value !== "smtp.example.org" || document.querySelector("#ad-spw").value !== "" || !document.querySelector("#ad-spw-hinweis").textContent.includes("Passwort gespeichert")
      || !document.querySelector("[data-klick=smtpPasswortEntfernen]") || !document.querySelector("[data-klick=smtpAus]")) throw new Error("Gespeicherte Einrichtung unvollständig");`, {vorher: EINGERICHTET}],
  // N15c: gespeichertes Passwort nicht mehr lesbar (Schlüssel fehlt): Meldung „Passwort neu eintragen“, Einrichtung offen, Versand aus
  ["leer/einstellungen-admin-mail-kaputt", "einstellungen/geraete", `${ADMIN_ALS({vorlagen: SMTP_PROBE, smtp: SMTP_KAPUTT})} await __ruhig();
    if (!document.querySelector("#ad-sv").closest("details").open || !document.querySelector("#inhalt").innerText.includes("Passwort neu eintragen")) throw new Error("Hinweis Passwort neu eintragen fehlt");`, {vorher: EINGERICHTET}],
  // N15c: Speichern abgelehnt (Server mit https://): Meldung in der Einrichtung, Fokus und Markierung am Feld SMTP-Server, Eingaben bleiben
  ["leer/einstellungen-admin-mail-einrichten-fehler", "einstellungen/geraete", `${ADMIN_ALS({vorlagen: SMTP_PROBE, smtp400: true})} const f = document.querySelector("#ad-sh"); f.closest("details").open = true;
    f.value = "https://smtp.example.org"; document.querySelector("#ad-spw").value = "geheim"; document.querySelector("[data-klick=smtpSpeichern]").click(); await __ruhig();
    if (document.activeElement !== f || f.getAttribute("aria-invalid") !== "true" || !document.querySelector("#ad-smtp-meldung")?.innerText.includes("SMTP-Server") || f.value !== "https://smtp.example.org") throw new Error("Fehler nicht am Feld");`, {vorher: EINGERICHTET}],
  // N15c: Test-Mail gesendet: Meldung „Test-Mail verschickt“
  ["leer/einstellungen-admin-mail-test", "einstellungen/geraete", `${ADMIN_ALS({versand: true, vorlagen: SMTP_PROBE, smtp: SMTP_GESPEICHERT})} document.querySelector("[data-klick=adminTestMail]").click(); await __ruhig();
    if (!document.body.innerText.includes("Test-Mail verschickt")) throw new Error("Meldung Test-Mail fehlt");`, {vorher: EINGERICHTET}],
  // N14: E-Mail-Adresse einer Person setzen (aufgeklappt, mit Fokus im Feld)
  ["leer/einstellungen-admin-mail", "einstellungen/geraete", `${ADMIN_STUB} const d = document.querySelector("#ad-m-1").closest("details"); d.open = true; d.querySelector("input").focus(); await __ruhig();
    if (d.querySelector("input").value !== "ben.b@example.org") throw new Error("E-Mail-Adresse fehlt");`, {vorher: EINGERICHTET}],
  // N14 Nacharbeit: abgelehnte Adresse; Fokus und Markierung am Feld, die Meldung am Ende der Karte (#ad-meldung) hängt per aria-describedby daran
  ["leer/einstellungen-admin-mail-fehler", "einstellungen/geraete", `${ADMIN_ALS({mail400: true})} const f = document.querySelector("#ad-m-1"); f.closest("details").open = true; f.value = "ben.b@example"; f.closest("details").querySelector("[data-klick=adminMail]").click(); await __ruhig();
    if (document.activeElement !== f || f.getAttribute("aria-invalid") !== "true" || !document.querySelector("#ad-meldung")?.innerText.includes("braucht ein @") || f.value !== "ben.b@example") throw new Error("Fehler nicht am Feld");`, {vorher: EINGERICHTET}],
  // Z9: Passwort-Regeln ab Werk (die Personenliste ohne passwort_regeln wie ein älterer Anmeldedienst), Fokus in der Mindestlänge
  ["leer/einstellungen-admin-passwort-regeln", "einstellungen/geraete", `${ADMIN_STUB} const f = document.querySelector("#ad-pw-min"); f.focus(); await __ruhig();
    if (f.value !== "12" || ["gross", "klein", "zahl", "sonder"].some(k => !document.querySelector("#ad-pw-" + k)?.checked)) throw new Error("Passwort-Regeln ab Werk fehlen");`, {vorher: EINGERICHTET, fokus: true}],
  // Z9: Mindestlänge abgelehnt; Fokus und Markierung am Feld, Meldung am Ende der Karte, Eingabe bleibt
  ["leer/einstellungen-admin-passwort-regeln-fehler", "einstellungen/geraete", `${ADMIN_ALS({regeln400: true})} const f = document.querySelector("#ad-pw-min"); f.value = "0";
    document.querySelector("[data-klick=adminPasswortRegeln]").click(); await __ruhig();
    if (document.activeElement !== f || f.getAttribute("aria-invalid") !== "true" || !document.querySelector("#ad-meldung")?.innerText.includes("Mindestlänge") || f.value !== "0") throw new Error("Fehler nicht am Feld");`, {vorher: EINGERICHTET}],
  // Sperre aus b75df3d: Einmal-Code nach „Passwort zurücksetzen“ einmal im Blatt, mit Kopierknopf
  ["leer/einstellungen-admin-code", "einstellungen/geraete", `${ADMIN_STUB} document.querySelector("[data-klick=adminPasswort]").click(); await __ruhig(); if (!document.querySelector("#ad-code")?.textContent) throw new Error("Einmal-Code fehlt");`,
    {vorher: EINGERICHTET, fokus: true}],
  // Sicherheit Punkt 14: „Neu anlegen nur mit Einladung“ mit Zahl offener Codes und Knopf; der neue Code einmal im Blatt mit der Adresse zum Neu anlegen
  ["leer/einstellungen-admin-einladung", "einstellungen/geraete", `${ADMIN_ALS({offen: false, einladung: true})} const k = document.querySelector("[data-klick=adminEinladung]"); k.focus(); await __ruhig();
    if (!document.querySelector("#inhalt").innerText.includes("nur mit Einladung") || !document.querySelector("#inhalt").innerText.includes("2 Codes")) throw new Error("Zustand „nur mit Einladung“ fehlt");`,
    {vorher: EINGERICHTET, fokus: true}],
  ["leer/einstellungen-admin-einladung-code", "einstellungen/geraete", `${ADMIN_ALS({offen: false, einladung: true})} document.querySelector("[data-klick=adminEinladung]").click(); await __ruhig();
    if (!document.querySelector("#ad-code")?.textContent || !document.querySelector("#ad-code-adresse")?.textContent.endsWith("/neu")) throw new Error("Einladungs-Code oder Adresse fehlt");
    document.querySelector("#ad-code-adresse").textContent = "https://zeit.example.org/neu";   // der Anschluss des Prüf-Dienstes wechselt je Lauf: festes Bild`,
    {vorher: EINGERICHTET, fokus: true}],
  // Bilder fürs Wiki (23.11.2026): Bens „Passwort zurücksetzen“ im Fokus (Passwort offen), „Neu anlegen“ gesperrt, Rückfrage vor dem endgültigen Löschen,
  // Meldung beim letzten Admin. Alles über den Stub, nichts wird bestätigt oder gespeichert.
  ["leer/einstellungen-admin-passwort-offen", "einstellungen/geraete", `${ADMIN_ALS({geraete: ZWEI_GERAETE})} const z = [...document.querySelectorAll("#inhalt .profil")].find(p => p.innerText.includes("Passwort offen"));
    const k = z?.querySelector("[data-klick=adminPasswort]"); if (!k) throw new Error("Person mit „Passwort offen“ fehlt"); k.focus();`, {vorher: EINGERICHTET, fokus: true}],
  ["leer/einstellungen-admin-neu-zu", "einstellungen/geraete", `${ADMIN_ALS({offen: false, geraete: ZWEI_GERAETE})}
    if (![...document.querySelectorAll("[data-klick=adminNeuAnlegen]")].some(b => b.textContent === "Für alle freigeben") || document.querySelector("#inhalt").innerText.includes("Offen: Wer die Anmeldeseite")) throw new Error("„Neu anlegen“ nicht gesperrt");`, {vorher: EINGERICHTET}],
  ["leer/einstellungen-admin-papierkorb-rueckfrage", "einstellungen/geraete", `${ADMIN_STUB} document.querySelector("[data-klick=adminPapierkorbLeeren]").click(); await __ruhig();
    if (!document.querySelector("#blatt.auf #frage-ja")?.textContent.includes("Person endgültig löschen")) throw new Error("Rückfrage vor dem endgültigen Löschen fehlt");`, {vorher: EINGERICHTET, fokus: true}],
  ["leer/einstellungen-admin-letzter-admin", "einstellungen/geraete", `${ADMIN_ALS({rolle409: true})} document.querySelector("[data-klick=adminRolle]").click(); await __ruhig();
    if (!document.querySelector("#ad-meldung")?.innerText.includes(${JSON.stringify(LETZTER_ADMIN)})) throw new Error("Meldung zum letzten Admin fehlt");`, {vorher: EINGERICHTET}],
  // Z10: Anmeldesperren nach Fehlversuchen (Liste, leer, Rückfrage vor dem Aufheben, älterer Anmeldedienst ohne Angaben)
  ["leer/einstellungen-admin-sperren", "einstellungen/geraete", `${ADMIN_ALS({sperren: SPERREN_BEN})} await __ruhig();
    const t = document.querySelector("#inhalt").innerText; if (!document.querySelector("[data-klick=adminSperreAufheben]") || !t.includes("gesperrt bis") || !t.includes("2 unbekannte Namen")) throw new Error("Anmeldesperre fehlt");`, {vorher: EINGERICHTET}],
  ["leer/einstellungen-admin-sperren-leer", "einstellungen/geraete", `${ADMIN_STUB} await __ruhig();
    if (!document.querySelector("#inhalt").innerText.includes("Gerade ist kein Name") || document.querySelector("[data-klick=adminSperreAufheben]")) throw new Error("Leerzustand der Anmeldesperren fehlt");`, {vorher: EINGERICHTET}],
  ["leer/einstellungen-admin-sperren-rueckfrage", "einstellungen/geraete", `${ADMIN_ALS({sperren: SPERREN_BEN})} document.querySelector("[data-klick=adminSperreAufheben]").click(); await __ruhig();
    if (!document.querySelector("#blatt.auf #frage-ja")?.textContent.includes("Sperre aufheben")) throw new Error("Rückfrage vor dem Aufheben fehlt");`, {vorher: EINGERICHTET, fokus: true}],
  ["leer/einstellungen-admin-sperren-fehler", "einstellungen/geraete", `${ADMIN_ALS({sperren: "undefined"})} await __ruhig();
    if (!document.querySelector("#inhalt").innerText.includes("Die Anmeldesperren ließen sich nicht laden")) throw new Error("Fehlerzustand der Anmeldesperren fehlt");`, {vorher: EINGERICHTET}],
  // Profile (18.11.2026): ein Profil ausgeblendet (Schalter aus, ohne Knöpfe)
  ["leer/einstellungen-profil-aus", "einstellungen/module", `document.querySelector("[data-wechsel=profilSchalten][data-i='0']").click();`, {vorher: EINGERICHTET}],
];
export const DEMO_AUSSEHEN = [
  ["einstellungen/aussehen", "einstellungen/aussehen", `await __ruhig(); if (!document.querySelector("#aussehen [data-n=farbe]")) throw new Error("Abschnitt Aussehen fehlt");`],
  // Runde 2.8 (design.md 6.3): Die Vorschau der Akzentfarbe zeigt neben Knopf, Chip und Text einen Umriss-Knopf mit der Bedienfarbe (--acc-ui); sie hat 3:1 zum Grund (rand3).
  // Blau (Vorgabe) und Orange (hellste der 6 Farben, dunkler Umriss im hellen Modus) haben den größten Abstand von Roh- und Bedienfarbe.
  ...["blau", "orange"].map(n => [`einstellungen/aussehen-akzent-${n}`, "einstellungen/aussehen",
    `await __ruhig(); document.querySelector(".farben [data-v=${n}]").click(); await __ruhig();
    if (!document.querySelector("#akz-demo .demo-umriss")) throw new Error("Vorschau ohne Umriss-Knopf (demo-umriss)");
    if (!document.querySelector(".farben [data-v=${n}]").classList.contains("on")) throw new Error("Akzentfarbe ${n} nicht als gewählt markiert");
    // D8 (10.12.2026): Schalter, aktive Pille und Knopf aus einem Füllpaar; die Vorschau zeigt den Schalter mit
    const knopf = getComputedStyle(document.querySelector("#akz-demo .demo-knopf")), schalter = document.querySelector("#akz-demo .demo-schalter");
    if (!schalter) throw new Error("Vorschau ohne Schalter (demo-schalter)");
    for (const e of [schalter, document.querySelector("#akz-demo .demo-chip")]) if (getComputedStyle(e).backgroundColor !== knopf.backgroundColor) throw new Error("Füllung weicht vom Knopf ab: " + e.className);
    if (getComputedStyle(schalter, "::after").backgroundColor !== knopf.color) throw new Error("Schalterknopf nicht in der Schrift des Füllpaars");`]),
  ["einstellungen/aussehen-zurueck", "einstellungen/aussehen", ZURUECK_ZUR_LISTE],
  // UX-Prüfung 05.12.2026 Punkt 5: Schalter in Zeilen melden sich als Schalter (role=switch), treffen ober- und unterhalb des sichtbaren Schalters noch
  // (mindestens 44 px hoch), und ein Tipp auf den Text der Zeile schaltet genau einmal (hin und zurück, der Zustand bleibt wie vorher)
  ["einstellungen/aussehen-schalter-zeile", "einstellungen/aussehen", `await __ruhig(); const s = document.querySelector("input[data-wechsel=kuerzelSchalten]");
    if (!s || s.getAttribute("role") !== "switch") throw new Error("Schalter ohne role=switch");
    s.scrollIntoView({block: "center"}); const r = s.getBoundingClientRect(), x = r.left + r.width / 2, rand = (44 - r.height) / 2 - 0.5;
    for (const y of [r.top - rand, r.bottom + rand]) if (document.elementFromPoint(x, y) !== s) throw new Error("Trefferfläche unter 44 px bei y = " + Math.round(y));
    const z = s.closest(".zeile"), vorher = s.checked, wert = () => localStorage.getItem("ho_kuerzel");
    if (z.getBoundingClientRect().height < 44) throw new Error("Zeile unter 44 px");
    const w0 = wert(); z.querySelector("span").click(); await __ruhig();
    if (s.checked === vorher || wert() === w0) throw new Error("Tipp auf den Text schaltet nicht");
    z.querySelector("span").click(); await __ruhig(); if (s.checked !== vorher) throw new Error("zweiter Tipp schaltet nicht zurück");
    s.focus({focusVisible: true}); await __ruhig(); if (s.matches(":focus-visible") && getComputedStyle(s).outlineStyle !== "solid") throw new Error("Schalter ohne Fokus-Ring"); s.blur();`],
  // Schalter „Glaseffekt“ (wieder seit 26.11.2026) auf Aus: danach wirkt nirgends mehr ein backdrop-filter (auch Leisten, Kopfleiste, Blatt)
  ["einstellungen/aussehen-glas-aus", "einstellungen/aussehen", `await __ruhig(); document.querySelector("[data-n=glas] [data-v=aus]").click(); await __ruhig();
    if (document.documentElement.dataset.glas !== "aus") throw new Error("Glaseffekt aus setzt data-glas nicht");
    if (localStorage.getItem("ho_glas") !== "aus") throw new Error("Glaseffekt nicht auf dem Gerät gespeichert (ho_glas)");
    const weich = [...document.querySelectorAll("*")].filter(e => [getComputedStyle(e).backdropFilter, getComputedStyle(e).webkitBackdropFilter].some(w => w && w !== "none")).map(e => e.id || e.className || e.tagName);
    if (weich.length) throw new Error("Glas aus, weiter weich: " + weich.slice(0, 5).join(", "));`],
  // Auftrag 29.11. aufraeumen (P22): Glaseffekt nur An/Aus; ein gespeichertes „auto“ (älterer Stand) zeigt An als gewählt und lässt das Glas an
  ["einstellungen/aussehen-glas", "einstellungen/aussehen", `speicher.s("ho_glas", "auto"); darstellung(); seitenCacheLeeren(); await zeigen(); await __ruhig();
    const g = document.querySelector("#aussehen [data-n=glas]");
    if (!g || [...g.querySelectorAll("button")].map(b => b.dataset.v).join() !== "an,aus") throw new Error("Glaseffekt nicht nur An und Aus");
    if (!g.querySelector("[data-v=an]").classList.contains("on") || document.documentElement.dataset.glas) throw new Error("gespeichertes „auto“ gilt nicht als An");`],
  // Auswahl „Hintergrund“ (26.11.2026): ein Knopf mit Vorschau je Hintergrund; ab Werk Aurora (03.12.2026); Verlauf wirkt sofort ohne Neuzeichnen (Fokus und Scroll-Stand bleiben, wie beim Akzent)
  ["einstellungen/aussehen-hintergrund", "einstellungen/aussehen", `await __ruhig(); const g = document.querySelector("#aussehen [data-n=hintergrund]");
    if (!g || g.querySelectorAll("button .hg-probe").length !== Object.keys(HINTERGRUENDE).length) throw new Error("Auswahl Hintergrund ohne Vorschau je Hintergrund");
    if (!g.querySelector("[data-v=aurora]").classList.contains("on") || document.documentElement.dataset.hintergrund) throw new Error("ab Werk nicht Aurora");
    const k = g.querySelector("[data-v=verlauf]"); k.scrollIntoView({block: "center"}); k.focus(); const y = scrollY; k.click(); await __ruhig();
    if (document.documentElement.dataset.hintergrund !== "verlauf" || localStorage.getItem("ho_hintergrund") !== "verlauf") throw new Error("Verlauf nicht gesetzt");
    if (document.activeElement !== k || scrollY !== y) throw new Error("Sprung nach der Wahl des Hintergrunds");
    if (!k.classList.contains("on")) throw new Error("Verlauf nicht als gewählt markiert");
    g.querySelector("[data-v=aurora]").click(); await __ruhig();   // zurück zur Vorgabe: Bild (auch im Wiki) zeigt den Werkszustand`],
  // Karte „Rückfrage“ (Wunsch 22.11.2026): nur hinter dem Anmeldedienst; der Schalter dreht „Nicht mehr fragen“ zurück
  ["einstellungen/aussehen-abmeldefrage", "einstellungen/aussehen", `speicher.s(ABMELDE_FRAGE, ABMELDE_FRAGE_AUS); abmeldenKnopf("Anna%20Beispiel"); await zeigen(); await __ruhig();
    const s = document.querySelector("[data-wechsel=abmeldeFrageSchalten]"); if (!s || s.checked) throw new Error("Schalter „Vor dem Abmelden fragen“ fehlt oder steht falsch");`],
  // Bedienung 16.12.2026: Karte „Benachrichtigung“ nur in der Android-Fassung, Schalter ab Werk an, aus meldet es gleich der Hülle (Benachrichtigung weg)
  ["einstellungen/aussehen-uhrmeldung", "einstellungen/aussehen", `PLATTFORM = "android"; const gemeldet = []; window.ZeiterfassungHuelle = {uhrMelden: (...a) => gemeldet.push(a)};
    seitenCacheLeeren(); await zeigen(); await __ruhig(); const s = document.querySelector("[data-wechsel=uhrMeldungSchalten]");
    if (!s || !s.checked) throw new Error("Schalter „Benachrichtigung, solange die Uhr läuft“ fehlt oder steht ab Werk nicht auf an");
    s.scrollIntoView({block: "center"}); s.click(); await __ruhig();
    if (speicher.l(UHR_MELDUNG, "") !== UHR_MELDUNG_AUS || gemeldet.at(-1)?.[4] !== false) throw new Error("Schalter meldet „aus“ nicht an die Hülle");
    s.click(); await __ruhig(); s.scrollIntoView({block: "center"});`],
  // ---- Debugging 29.11. einhaendig: Schalter „Tastenkürzel“ (ab Werk an, nur auf diesem Gerät); aus wirkt sofort
  ["einstellungen/aussehen-kuerzel", "einstellungen/aussehen", `await __ruhig(); const s = document.querySelector("[data-wechsel=kuerzelSchalten]");
    if (!s || !s.checked) throw new Error("Schalter „Tastenkürzel“ fehlt oder steht ab Werk nicht auf an");
    s.scrollIntoView({block: "center"}); s.click(); await __ruhig(); if (speicher.l(KUERZEL, "") !== KUERZEL_AUS) throw new Error("Schalter „Tastenkürzel“ schaltet nicht aus");`],
  // Übersicht anordnen (22.11.2026): je Karte Schalter und Pfeile (44 px); „Urlaub“ nach oben geschoben, der Fokus bleibt auf seinem Knopf
  ["einstellungen/aussehen-anordnen", "einstellungen/aussehen", `await __ruhig(); const k = document.querySelector("#uebersicht-anordnen"); if (!k) throw new Error("Karte Übersicht anordnen fehlt");
    const klein = [...k.querySelectorAll(".anordnen button")].filter(b => b.offsetHeight < 44 || b.offsetWidth < 44); if (klein.length) throw new Error("Pfeil-Knopf unter 44 px");
    // Stelle vorher gegen nachher statt fester Nachbar: Neue Kacheln (Quote-Ampel) ändern die Folge, nicht den Sinn des Zustands
    const stelle = () => [...document.querySelectorAll("#uebersicht-anordnen li > .griff + span")].map(s => s.textContent).indexOf("Urlaub"), vorher = stelle();
    // D9: 52 px je Zeile (höchstens 53 mit Rand), außer der Name braucht selbst mehr (große Schrift)
    const hoch = [...k.querySelectorAll(".anordnen > li")].filter(z => z.offsetHeight > 53 && z.querySelector(".griff + span").offsetHeight <= 44);
    if (hoch.length) throw new Error("Zeile höher als 52 px: " + hoch[0].dataset.kachel + " " + hoch[0].offsetHeight);
    k.scrollIntoView({block: "start"}); document.querySelector("#ua-urlaub-hoch").click(); await __ruhig();
    if (document.activeElement?.id !== "ua-urlaub-hoch") throw new Error("Fokus nach dem Schieben verloren");
    if (stelle() !== vorher - 1) throw new Error("Urlaub nicht nach oben geschoben");`, {fokus: true}],
  // D9 (10.12.2026): Am Rechner zieht man die Zeile am Griff (Zeiger-Ereignisse nachgestellt); die Pfeile sind ohne Zeiger und Fokus unsichtbar
  // und erscheinen mit dem Tastatur-Fokus. Bild: die Liste nach dem Ziehen, „Heute“ steht an dritter Stelle.
  ["einstellungen/aussehen-anordnen-ziehen", "einstellungen/aussehen", `await __ruhig(); const k = document.querySelector("#uebersicht-anordnen"); k.scrollIntoView({block: "start"}); await __ruhig();
    const zeilen = () => [...document.querySelectorAll("#uebersicht-anordnen .anordnen > li")], erste = zeilen()[0], griff = erste.querySelector(".griff");
    if (!griff || getComputedStyle(griff).display === "none") throw new Error("Griff am Rechner fehlt");
    if (getComputedStyle(erste.querySelector(".pfeile")).opacity !== "0") throw new Error("Pfeile ohne Zeiger und Fokus sichtbar");
    const id = erste.dataset.kachel, mitte = z => { const r = z.getBoundingClientRect(); return {clientX: r.left + 10, clientY: r.top + r.height / 2}; };
    const zeiger = (art, z) => griff.dispatchEvent(new PointerEvent(art, {bubbles: true, cancelable: true, pointerId: 1, button: 0, isPrimary: true, ...mitte(z)}));
    zeiger("pointerdown", erste); zeiger("pointermove", zeilen()[1]); zeiger("pointermove", zeilen()[2]); zeiger("pointerup", zeilen()[2]); await __ruhig();
    if (zeilen().findIndex(z => z.dataset.kachel === id) !== 2) throw new Error("Zeile nach dem Ziehen nicht an dritter Stelle");
    if (JSON.parse(speicher.l("ho_uebersicht", "") || "{}").folge?.indexOf(id) !== 2) throw new Error("Folge nach dem Ziehen nicht gespeichert");
    const pfeil = document.querySelector("#uebersicht-anordnen .anordnen button:not([disabled])"); pfeil.focus({focusVisible: true}); await __ruhig();   // Karte ist neu gezeichnet
    if (getComputedStyle(pfeil.closest(".pfeile")).opacity !== "1") throw new Error("Pfeile mit Tastatur-Fokus nicht sichtbar");
    pfeil.blur(); await __ruhig();`, {nur: "web"}],
  // Kein Sprung nach „Kacheln anpassen“ (25.11.2026, A4): Die Adresse verliert …/anordnen nach dem ersten Sprung; Akzentfarbe, Farbe und
  // „Zurück zum Standard“ wirken ohne Neuzeichnen: Die Seite springt nicht, und der Fokus bleibt auf dem bedienten Knopf
  ["einstellungen/aussehen-ohne-sprung", "einstellungen/aussehen/anordnen", `await __ruhig(); await __ruhig();
    if (location.hash !== "#/einstellungen/aussehen") throw new Error("Abschnitt bleibt in der Adresse: " + location.hash);
    const bedienen = async (sel, name, tun) => {
      const e = document.querySelector(sel); if (!e) throw new Error(name + " fehlt");
      e.scrollIntoView({block: "center"}); const y = scrollY; e.focus(); tun(e); await __ruhig(); await __ruhig();
      if (Math.abs(scrollY - y) > 2) throw new Error(name + ": Seite springt um " + Math.round(scrollY - y) + " px");
      if (!document.activeElement?.matches(sel)) throw new Error(name + ": Fokus nicht mehr am Knopf (" + (document.activeElement?.id || document.activeElement?.tagName) + ")");
    };
    const klick = e => e.click();
    await bedienen("[data-n=akzent] [data-v=gruen]", "Akzentfarbe", klick);
    const vorher = speicher.l("ho_farbe", FARBE_VORGABE), anders = vorher === "hell" ? "dunkel" : "hell";   // hin und zurück: das Bild bleibt in der Farbe der Kombination
    await bedienen("[data-n=farbe] [data-v=" + anders + "]", "Farbe", klick);
    await bedienen("[data-n=farbe] [data-v=" + vorher + "]", "Farbe zurück", klick);
    await bedienen("[data-klick=akzentStandard]", "Zurück zum Standard", klick);`, {fokus: true}],
  // Zeitformat ohne Neuzeichnen (25.11.2026, wie A4): Die Wahl 7,50 markiert den Knopf, die Seite springt nicht, der Fokus bleibt am Knopf.
  // Die Demo sperrt Regel-Änderungen, darum antwortet PUT /konfig nur im Browser; zurück auf 07:30, damit das Bild der Kombination gleich bleibt
  ["einstellungen/aussehen-zeitformat-ohne-sprung", "einstellungen/aussehen", `await __ruhig(); const echt = api;
    api = async (m, p, b) => m === "PUT" && p === "/konfig" ? {werte: {...KONFIG, ...b.werte}} : echt(m, p, b);
    for (const w of ["dezimal", "hhmm"]) {
      const e = document.querySelector("#zf-" + w); if (!e) throw new Error("Knopf Zeitformat " + w + " fehlt");
      e.scrollIntoView({block: "center"}); const y = scrollY, oben = e.getBoundingClientRect().top, hoehe = document.scrollingElement.scrollHeight;
      e.focus(); e.click(); await __ruhig(); await __ruhig();
      const knopf = e.getBoundingClientRect().top - oben;   // sichtbarer Sprung; scrollY allein ändert sich auch, wenn Chrome eine spätere Höhenänderung darüber ausgleicht
      if (Math.abs(scrollY - y) > 2 || Math.abs(knopf) > 2) throw new Error("Zeitformat: Seite springt um " + Math.round(scrollY - y) + " px, Knopf auf dem Schirm um "
        + Math.round(knopf) + " px, Seitenhöhe " + hoehe + " → " + document.scrollingElement.scrollHeight + " px");
      if (document.activeElement !== e) throw new Error("Zeitformat: Fokus nicht mehr am Knopf (" + (document.activeElement?.id || document.activeElement?.tagName) + ")");
      if (!e.classList.contains("on") || e.getAttribute("aria-pressed") !== "true" || KONFIG.zeitformat !== w) throw new Error("Zeitformat " + w + " nicht gewählt");
    }
    api = echt;`, {fokus: true}],
  // Bilder fürs Wiki (23.11.2026), nichts gespeichert: Zeitformat 7,50 (nur im Browser, die Demo sperrt Regel-Änderungen), Regeln „Ab diesem Datum“,
  // Homeoffice „ohne Grenze“ (Feld der Grenze verschwindet), eigener Feiertag ausgefüllt
  ["einstellungen/aussehen-zeitformat", "einstellungen/aussehen", `await __ruhig(); const echt = api; api = async (m, p, b) => { const r = await echt(m, p, b); return m === "GET" && p === "/konfig" ? {...r, werte: {...r.werte, zeitformat: "dezimal"}} : r; };
    KONFIG = {...KONFIG, zeitformat: "dezimal"}; seitenCacheLeeren(); await zeigen(); await __ruhig();
    const b = document.querySelector("#zf-dezimal"); if (!b?.classList.contains("on") || b.getAttribute("aria-pressed") !== "true") throw new Error("Zeitformat 7,50 nicht gewählt");
    document.querySelector("#zf-name").closest(".card").scrollIntoView({block: "start"});`],
  ["einstellungen/regeln-ab-datum", "einstellungen/arbeitszeit", `await __ruhig(); document.querySelector("input[name=r-modus][value=ab_datum]").click(); __f("#r-ab", "2027-01-01"); await __ruhig();
    if (document.querySelector("input[name=r-modus]:checked").value !== "ab_datum") throw new Error("Ab Datum nicht gewählt");
    if (document.querySelector(".regeln-leiste").hidden) throw new Error("Leiste „Regeln speichern“ nach der Wahl des Datums nicht sichtbar");
    if (![...document.querySelectorAll("#inhalt .card h2")].some(h => h.textContent === "Gültigkeit der Regeln")) throw new Error("Gültigkeit der Regeln fehlt");
    document.querySelector("#r-ab").scrollIntoView({block: "center"});`],
  ["einstellungen/regeln-ho-modus", "einstellungen/arbeitszeit", `await __ruhig(); ${AUF("#r-hm")} __f("#r-hm", "ohne"); await __ruhig();
    if (document.querySelector("#r-ho-feld").style.display !== "none") throw new Error("HO-Grenze bei „ohne Grenze“ sichtbar");
    document.querySelector("#r-hm").scrollIntoView({block: "center"});`],
  ["einstellungen/feiertag-eigener", "einstellungen/arbeitszeit", `await __ruhig(); document.querySelector("#ft-datum").value = "2026-12-28"; document.querySelector("#ft-name").value = "Betriebsausflug";
    if (!document.querySelector("#ft-anlegen")) throw new Error("Knopf „Feiertag anlegen“ fehlt"); document.querySelector("#ft-name").scrollIntoView({block: "center"});`],
  // Runde 2.5: die übrigen Unterseiten mit Demo-Daten und die Demo-Karte zum Beenden
  ["einstellungen/arbeitszeit", "einstellungen/arbeitszeit", TITEL_IST("Arbeitszeit und Regeln")],
  // U7: alle Gruppen der Karte „Regeln“ offen (Ausschnitte für das Wiki)
  ["einstellungen/arbeitszeit-gruppen-offen", "einstellungen/arbeitszeit", `${TITEL_IST("Arbeitszeit und Regeln")} ${ALLE_AUF("#regeln-karte")}`],
  ["einstellungen/person", "einstellungen/person", TITEL_IST("Person und Startwerte")],
  ["einstellungen/module", "einstellungen/module", TITEL_IST("Module und Profile")],
  // U9: alle Gruppen der Karte „Module“ offen (Ausschnitte für das Wiki)
  ["einstellungen/module-gruppen-offen", "einstellungen/module", `${TITEL_IST("Module und Profile")} ${ALLE_AUF("#module-karte")}`],
  ["einstellungen/geraete", "einstellungen/geraete", TITEL_IST("Geräte und Anmeldung")],
  ["einstellungen/demo-beenden", "einstellungen", `${TITEL_IST("Einstellungen")} if (!document.querySelector("[data-klick=demoEnde]")) throw new Error("Demo beenden fehlt");`],
  // Fund G1 (14.12.2026): eingeschalteter Schalter (Akzentfarbe) hinter der Beschriftung der Tableiste darüber („Abwesend“ bei 375 px)
  GLAS_DAHINTER("einstellungen/aussehen-tableiste-ueber-schalter", "einstellungen/aussehen", `document.querySelector("#inhalt input[role=switch]:checked")`,
    `[...document.querySelectorAll("#nav a span")].find(s => s.checkVisibility() && s.getBoundingClientRect().left < inhalt.getBoundingClientRect().right && s.getBoundingClientRect().right > inhalt.getBoundingClientRect().left)`,
    "Eingeschalteter Schalter unter einer Beschriftung der Tableiste"),
  SONDER_ZUSTAND("einstellungen"),   // Sonder-Kombinationen (Glas aus, Bewegung, Druck, Kontrast): eine Messung dieser Seite je Kombination (gemeinsam.mjs); hier statt in eigener Liste: test_ui_einstellungen lässt nur drei Listen zu
];
// Auftrag 29.11. geraete: oben auf „Geräte und Anmeldung“ die Karte „Dieses Gerät“ mit Geräte-ID (Sprung zur Seite Synchronisieren), Name und Fassung
export const DEMO_GERAETE_2911 = [
  ["einstellungen/geraete-eigenes", "einstellungen/geraete", `const k = document.querySelector("#inhalt .card");
    if (!k?.querySelector("h2")?.innerText.includes("Dieses Gerät") || !k.querySelector('a[href="#/sync/geraet"]')) throw new Error("Karte „Dieses Gerät“ mit Sprung fehlt oben");`],
];
// Debugging 29.11. texte2: Abschnitts-Art mit „(0 Std.)“ in der Liste der Abschnitte (längste Bezeichnung), Überlauf am Handy und bei großer Schrift
export const DEMO_TEXTE2_2911 = [
  ["einstellungen/abschnitt-null-std", "einstellungen/arbeitszeit", `const z = document.querySelector(".abschnitt-zeile");
    if (!z?.textContent.includes("Altersteilzeit (frei, 0 Std.)") && !z?.textContent.includes("Altersteilzeit (frei, 0 Std.)")) throw new Error("Abschnitt mit 0 Std. fehlt");
    z.scrollIntoView({block: "center"});`, {vorher: ABSCHNITT({art: "altersteilzeit_frei", arbeitstage: "", wochenstunden: 0})}],
];
