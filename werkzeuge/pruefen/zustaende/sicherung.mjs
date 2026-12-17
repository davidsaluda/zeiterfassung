// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Zustände der Seite sicherung (Daten → Sicherung) für die Design-Prüfung (Prüfwerkzeug, gehört nicht zur App). Form wie in pruef_design.mjs: [Name, Seite, Klick-Skript, Schalter].
// Exportiert nur Listen von Zuständen (Abschnitte); pruef_design.mjs setzt sie in seine Reihenfolge je Phase (LEER, DEMO, ROT) ein und prüft beim Start,
// dass jeder Zustand zu dieser Seite gehört und in einer Phase steht.

// GET /api/… beantworten, ohne den Dienst zu fragen; „nie“ lässt die Antwort ausbleiben (Ladezustand). Die Prüfung vor dem Wiederherstellen
// (pruefen: true, Debugging 16.12.2026) geht durch, damit die Rückfrage kommt
const ANTWORT = (pfad, antwort) => `const echt = api; api = (m, p, b) => p === "${pfad}" && !b?.pruefen ? ${antwort === "nie" ? "new Promise(() => {})" : `Promise.resolve(${JSON.stringify(antwort)})`} : p === "${pfad}" ? Promise.resolve({ok: true}) : echt(m, p, b);`;
// Antwort von GET /pruefen mit je einem Fund jeder Art (nur angezeigt, nichts gespeichert); Schlüssel wie im Rechenkern 16 Hex-Zeichen
const FUND_LISTE = [
  {id: "gehen-vor-kommen", datum: "2026-11-18", text: "18.11.2026: Gehen (07:00) liegt vor Kommen (16:00).", ziel: "#/tag/2026-11-18", schwere: "fehler", schluessel: "1".repeat(16)},
  {id: "doppelt", datum: "2026-11-03", text: "03.11.2026: Urlaub und 4:00 Stunden Arbeitszeit am selben Tag.", ziel: "#/tag/2026-11-03", schwere: "fehler", schluessel: "2".repeat(16)},
  {id: "doppelt", datum: "2026-11-04", text: "04.11.2026: zwei Fassungen nach dem Synchronisieren.", ziel: "#/sync", schwere: "fehler", schluessel: "3".repeat(16)},
  {id: "zeit-an-feiertag", datum: "2026-05-01", text: "01.05.2026 (Tag der Arbeit): 4:00 Stunden Arbeitszeit.", ziel: "#/tag/2026-05-01", schwere: "hinweis", schluessel: "4".repeat(16)},
  {id: "urlaub-ueber-anspruch", datum: "2026-12-31", text: "2026: 2 Urlaubstage mehr eingetragen als Anspruch und Übertrag.", ziel: "#/urlaub", schwere: "fehler", schluessel: "5".repeat(16)}];
const FUNDE = {funde: FUND_LISTE, ignoriert: [], tage: 1234, mehr: 37};
// Befund ignorieren (Auftrag 01.12.2026): Antwort nach „Nicht mehr anzeigen“ beim Urlaubs-Befund, und alle Befunde ignoriert
const NACH_IGNORIEREN = {funde: FUND_LISTE.slice(0, 4), ignoriert: FUND_LISTE.slice(4), tage: 1234, mehr: 0};
const ALLE_IGNORIERT = {funde: [], ignoriert: FUND_LISTE, tage: 412, mehr: 0};   // ohne Tausenderpunkt: die Prüfung hält „1.234“ für einen Dezimalpunkt
// Liste mit Knöpfen zeigen, dann beim Urlaubs-Befund „Nicht mehr anzeigen“ drücken (Antwort ohne Dienst)
const IGNORIEREN = `${ANTWORT("/pruefen", {...FUNDE, mehr: 0})} { ${ANTWORT("/pruefen/ignorieren", NACH_IGNORIEREN)} } __k("Daten prüfen"); await __ruhig();
    document.querySelector('#pruefen-ergebnis button[data-befund="${"5".repeat(16)}"]').click(); await __ruhig();
    const z = document.querySelector("#pruefen-ergebnis .pf-ignoriert summary");
    if (!z || z.textContent !== "1 ignoriert – anzeigen" || document.querySelectorAll("#pruefen-ergebnis > .pruef-liste li").length !== 4) throw new Error("Befund nicht ausgeblendet");
    if (document.activeElement !== z) throw new Error("Fokus nicht auf „ignoriert“");`;
// Antwort von POST /selbsttest mit einer Abweichung (Werte kommen als Text)
const SELBSTTEST = {anzahl: 120, abweichungen: [{name: "A Jahr 2026 Quote <b>", erwartet: "54,86 %", gerechnet: "54,85 %"}]};
// Handy-Sicherung (Android) eingerichtet, noch ohne Passwort: nur angezeigt
const HANDY = {plattform: "android", ziel: {eingerichtet: true, art: "drive", erreichbar: true}, letzte: null, passwort: false, auto: false, rhythmus: "taeglich",
  behalten: 7, sicherungen: [], geprueft: null};
// Eingerichtete Sicherung mit einer Datei im Ziel (Android-App, eigenständige Web-App): nur angezeigt
const EINE_SICHERUNG = {letzte: {zeit: "2026-11-18T07:00:00", ok: true}, sicherungen: [{name: "sicherung-2026-11-18.zsich", zeit: "2026-11-18T07:00:00", bytes: 52000, eigene: true}]};
const HANDY_FERTIG = plattform => `${ANTWORT("/sicherung/info", {plattform, davor: null})} { ${ANTWORT("/handysicherung", plattform === "browser"
  ? {...HANDY, plattform, ziel: {eingerichtet: true, art: "browser", erreichbar: true}, passwort: true, ...EINE_SICHERUNG}
  : {...HANDY, passwort: true, auto: true, ...EINE_SICHERUNG})} } await zeigen(); await __ruhig();`;
// Wählt eine Sicherungsdatei im Feld „Wiederherstellen“ und drückt den Knopf (öffnet die Rückfrage)
const WH_DATEI = `const dt = new DataTransfer(); dt.items.add(new File(["x"], "sicherung-2026-11-18.db")); const f = document.querySelector("#wh-datei"); f.files = dt.files;
    f.dispatchEvent(new Event("change", {bubbles: true})); __k("Wiederherstellen …"); await __ruhig();`;
// Papierkorb (A7) mit einem geleerten Tag (Notiz mit < >, muss maskiert erscheinen) und einem gelöschten Eintrag: nur angezeigt
const KORB = {eintraege: [
  {id: 7, datum: "2026-11-24", zeit: "2026-11-25T08:15:00+00:00", weg: "2026-12-25T08:15:00+00:00", ho: 300, dst: 150, art: "", notiz: "Akte <b>", eintraege: 2},
  {id: 6, datum: "2026-11-20", zeit: "2026-11-21T16:40:00+00:00", weg: "2026-12-21T16:40:00+00:00", ho: 0, dst: 0, art: "urlaub", notiz: "", eintraege: 0}]};
const KORB_ZEIGEN = `${ANTWORT("/papierkorb", KORB)} await zeigen(); await __ruhig(); document.querySelector("#papierkorb-karte").scrollIntoView({block: "start"});
    if (document.querySelectorAll("#papierkorb-liste button[data-korb]").length !== 2 || !document.querySelector("#papierkorb-liste").innerText.includes("<b>")) throw new Error("Papierkorb fehlt oder nicht maskiert");
    if (document.querySelectorAll("#papierkorb-liste button.gef[data-korb-weg][aria-label*='endgültig löschen']").length !== 2) throw new Error("Knopf „Endgültig löschen“ fehlt");`;
export const DEMO = [
  // Prüfung 3 (30.11.2026): gescheiterte Nachtsicherung als Fehlerzustand unter „Sicherung“ (Datum, Hinweis auf den Ordner)
  ["sicherung/nachtsicherung-fehler", "sicherung", `${ANTWORT("/sicherung/info", {plattform: "server", davor: null, lokal: null, nacht_fehler: "2026-11-18T03:10"})} await zeigen(); await __ruhig();
    const f = document.querySelector("#sich-info [role=alert]"); if (!f || !f.textContent.includes("18.11.2026") || !f.textContent.includes("sicherung")) throw new Error("Fehler der Nachtsicherung fehlt");`],
  ["sicherung/probe-ok", "sicherung", `${ANTWORT("/sicherung/info", {plattform: "server", davor: null, lokal: null, nacht_fehler: null, probe: {zeit: "2026-11-18T03:11", ok: true}})} await zeigen(); await __ruhig();
    if (!document.querySelector("#sich-info .zeile")?.textContent.includes("Letzte Probe")) throw new Error("Zeile „Letzte Probe“ fehlt");`],
  ["sicherung/probe-fehler", "sicherung", `${ANTWORT("/sicherung/info", {plattform: "server", davor: null, lokal: null, nacht_fehler: null, probe: {zeit: "2026-11-18T03:11", ok: false}})} await zeigen(); await __ruhig();
    const f = document.querySelector("#sich-info [role=alert]"); if (!f || !f.textContent.includes("18.11.2026") || !f.textContent.includes("Probe")) throw new Error("Fehler der Probe fehlt");`],
  // Papierkorb (A7): zwei Einträge; Wiederherstellen eines inzwischen neu belegten Tages meldet den Grund mit Datum direkt unter seiner Zeile (D9)
  ["sicherung/papierkorb", "sicherung", KORB_ZEIGEN],
  ["sicherung/papierkorb-belegt", "sicherung", `${KORB_ZEIGEN}
    { const echt = api; api = (m, p, b) => p === "/papierkorb/wiederherstellen" ? Promise.reject(new Error("Der Tag ist inzwischen neu belegt. Erst den Tag leeren oder so ändern, wie er nach dem Löschen war, dann wiederherstellen.")) : echt(m, p, b); }
    document.querySelector("#papierkorb-liste button[data-korb]").click(); await __ruhig();
    const f = document.querySelector("#papierkorb-liste .zeile:has(button[data-korb='7']) + .fehler");
    if (!f?.innerText.startsWith("24.11.2026: ") || document.querySelector("#papierkorb-liste > .fehler:first-child")) throw new Error("Meldung „neu belegt“ fehlt, ohne Datum oder nicht unter der Zeile");`],
  // Plan 08.12.2026 A1: Wiederherstellen schnitte die laufende Stempeluhr (400, Text stempel.LAUFENDE_UHR); der Eintrag bleibt im Papierkorb
  ["sicherung/papierkorb-laufende-uhr", "sicherung", `${KORB_ZEIGEN}
    { const echt = api; api = (m, p, b) => p === "/papierkorb/wiederherstellen" ? Promise.reject(new Error("Der Eintrag 08:00–10:00 überschneidet sich mit der laufenden Stempeluhr (seit 09:00 Uhr). Bitte die Zeiten ändern oder erst „Gehen“ buchen.")) : echt(m, p, b); }
    document.querySelector("#papierkorb-liste button[data-korb]").click(); await __ruhig();
    if (!document.querySelector("#papierkorb-liste .fehler")?.innerText.includes("laufenden Stempeluhr") || document.querySelectorAll("#papierkorb-liste button[data-korb]").length !== 2) throw new Error("Meldung zur laufenden Stempeluhr fehlt oder Eintrag weg");`],
  // N13 (12.12.2026): Endgültig löschen fragt vorher mit dem Datum nach; bestätigt verschwindet nur dieser Eintrag
  ["sicherung/papierkorb-loeschen-frage", "sicherung", `${KORB_ZEIGEN}
    document.querySelector("#papierkorb-liste button[data-korb-weg]").click(); await __ruhig();
    const t = document.querySelector("#blatt.auf")?.innerText || "";
    if (!t.includes("24.11.2026") || !t.includes("nicht rückgängig") || document.querySelector("#frage-ja")?.textContent !== "Eintrag endgültig löschen" || !document.querySelector("#frage-ja.gef")) throw new Error("Rückfrage vor dem endgültigen Löschen fehlt");`, {fokus: true}],
  // N13: bestätigt geht genau die Nummer der Zeile an POST /papierkorb/loeschen, danach Meldung und neue Liste (nur noch der 20.11.2026)
  ["sicherung/papierkorb-geloescht", "sicherung", `${KORB_ZEIGEN}
    let gesendet = null; { const echt = api; api = (m, p, b) => p === "/papierkorb/loeschen" ? (gesendet = b, Promise.resolve({ok: true, datum: "2026-11-24"}))
      : p === "/papierkorb" && gesendet ? Promise.resolve(${JSON.stringify({eintraege: KORB.eintraege.slice(1)})}) : echt(m, p, b); }
    document.querySelector("#papierkorb-liste button[data-korb-weg]").click(); await __ruhig();
    document.querySelector("#frage-ja").click(); await __ruhig();
    if (gesendet?.id !== 7 || !document.querySelector("#toast")?.textContent.replace(/ /g, " ").includes("24.11.2026 endgültig gelöscht")) throw new Error("Endgültig löschen sendet nicht oder meldet nichts");
    if (document.querySelectorAll("#papierkorb-liste button[data-korb]").length !== 1) throw new Error("Liste nach dem Löschen nicht neu geladen");`],
  ["sicherung/papierkorb-leer", "sicherung", `${ANTWORT("/papierkorb", {eintraege: []})} await zeigen(); await __ruhig(); document.querySelector("#papierkorb-karte").scrollIntoView({block: "start"});
    if (!document.querySelector("#papierkorb-liste").innerText.includes("leer")) throw new Error("Leerzustand des Papierkorbs fehlt");`],
  // Debugging 29.11. langzeit: jeder Eintrag nennt den Tag, an dem die App ihn endgültig entfernt
  ["sicherung/papierkorb-entfernt-am", "sicherung", `${KORB_ZEIGEN}
    if (!document.querySelector("#papierkorb-liste").innerText.includes("wird am 25.12.2026 entfernt")) throw new Error("Tag des Entfernens fehlt");`],
  // Fund 09.12.2026: Meldung nach dem Wiederherstellen nennt die beendete Stempeluhr (sonst ginge die Zeit seit dem Kommen still verloren);
  // der Toast hält Zahl und Einheit mit geschütztem Leerzeichen zusammen (festText), daher vor dem Vergleich zurück zu normalem Leerzeichen
  ["sicherung/wiederhergestellt-uhr-beendet", "sicherung", `toast(wiederhergestelltText({tage: 12, uhr_beendet: zeitHeuteIso() + "T08:15:00"}), 600000, true); await __ruhig();
    if (!document.querySelector("#toast").textContent.replace(/\u00a0/g, " ").includes("Stempeluhr (seit 08:15 Uhr) ist beendet")) throw new Error("Hinweis zur beendeten Stempeluhr fehlt");`],
  // Bilder fürs Wiki (23.11.2026): Rückfrage vor dem Wiederherstellen (nicht bestätigt), App prüfen ohne Abweichung, Handy-Sicherung eingerichtet
  // (Android und Web-App), Web-App noch ohne Passwort der Sicherung; Sync-Fund 5 (08.12.2026): Rückfrage sagt, dass der Stand mit Synchronisieren überall gilt
  ["sicherung/wiederherstellen-rueckfrage", "sicherung", `${ANTWORT("/sicherung/wiederherstellen", "nie")} ${WH_DATEI}
    if (!document.querySelector("#blatt.auf #frage-ja")) throw new Error("Rückfrage vor dem Wiederherstellen fehlt");
    if (!document.querySelector("#blatt.auf").innerText.includes("Mit Synchronisieren gilt dieser Stand danach auf allen Geräten.")) throw new Error("Hinweis zum Synchronisieren fehlt");`, {fokus: true}],
  // Debugging 16.12.2026: falsche Datei (keine Datenbank) meldet der Dienst schon bei der Prüfung, die Rückfrage „Alles ersetzen?“ kommt nicht.
  // Die Demo lehnt jedes Wiederherstellen ab, darum antwortet die Prüfung hier mit dem Text des Dienstes (db.SICHERUNG_KEINE_DB)
  ["sicherung/wiederherstellen-falsche-datei", "sicherung", `{ const echt = api; api = (m, p, b) => p === "/sicherung/wiederherstellen" && b?.pruefen
      ? Promise.reject(new Error("Die Datei ist keine Datenbank-Sicherung dieser App (.db)")) : echt(m, p, b); } ${WH_DATEI}
    if (document.querySelector("#blatt.auf #frage-ja")) throw new Error("Rückfrage trotz falscher Datei");
    if (!document.querySelector("#wh-fehler .fehler")?.innerText.includes("keine Datenbank-Sicherung")) throw new Error("Meldung zur falschen Datei fehlt");
    document.querySelector("#wiederherstellen-karte").scrollIntoView({block: "start"});`],
  ["sicherung/app-pruefen-ok", "sicherung", `${ANTWORT("/selbsttest", {anzahl: 120, abweichungen: []})} document.querySelector("#app-pruefen-karte summary").click(); await __ruhig(); __k("App prüfen"); await __ruhig();
    document.querySelector("#app-pruefen-karte").scrollIntoView({block: "start"});
    if (!document.querySelector("#app-pruefen-ergebnis").innerText.includes("Alle")) throw new Error("Ergebnis „alle Werte stimmen“ fehlt");`],
  ["sicherung/handy-android", "sicherung", `${HANDY_FERTIG("android")}
    if (!document.querySelector("#sichern-karte [data-wechsel=handyAuto]")?.checked || !document.querySelector("#wiederherstellen-karte [data-klick=handyWieder]")) throw new Error("Android-Sicherung nicht eingerichtet");`],
  // Wiki-Bild (11.12.2026): Android vor dem ersten Einrichten, Ziel noch nicht gewählt: Knopf „Cloud-Ordner wählen“
  ["sicherung/handy-android-neu", "sicherung", `${ANTWORT("/sicherung/info", {plattform: "android", davor: null})} { ${ANTWORT("/handysicherung", {...HANDY, ziel: {eingerichtet: false, art: "", erreichbar: false}})} } await zeigen(); await __ruhig();
    if (!document.querySelector('#sichern-karte a[href="zeiterfassung://ordner"]')?.textContent.includes("Cloud-Ordner wählen")) throw new Error("Knopf „Cloud-Ordner wählen“ fehlt");`],
  ["sicherung/handy-browser", "sicherung", `${HANDY_FERTIG("browser")}
    if (!document.querySelector("#hs-dl") || document.querySelector("#wh-zsich").hidden || !document.querySelector("#wh-datei").accept.includes(".zsich")) throw new Error("Sicherung der Web-App unvollständig");`],
  // U4 (10.12.2026): drei Karten in der Reihenfolge der Tätigkeit; eine Dateiwahl, bei .zsich erscheint das Passwort der Sicherung (Web-App ohne Server)
  ["sicherung/zsich-gewaehlt", "sicherung", `${HANDY_FERTIG("browser")}
    const dt = new DataTransfer(); dt.items.add(new File(["x"], "sicherung-2026-11-18.zsich")); const f = document.querySelector("#wh-datei"); f.files = dt.files;
    f.dispatchEvent(new Event("change", {bubbles: true})); await __ruhig(); document.querySelector("#wiederherstellen-karte").scrollIntoView({block: "start"});
    if (document.querySelector("#wh-pw").hidden || document.querySelectorAll("#inhalt input[type=file]").length !== 1) throw new Error("Passwort zur .zsich fehlt oder zweite Dateiwahl");`],
  ["sicherung/drei-karten", "sicherung", `${HANDY_FERTIG("android")}
    const k = [...document.querySelectorAll("#inhalt .card>h2")].map(h => h.textContent).join("|");
    if (k !== "Sichern|Wiederherstellen|Prüfen") throw new Error("Karten nicht in der Reihenfolge Sichern, Wiederherstellen, Prüfen: " + k);`],
  ["sicherung/erweitert-offen", "sicherung", `document.querySelector("#app-pruefen-karte summary").click(); await __ruhig(); document.querySelector("#pruefen-karte").scrollIntoView({block: "start"});
    if (!document.querySelector("#app-pruefen-karte[open] #app-pruefen-knopf")) throw new Error("„App prüfen“ hinter „Erweitert“ fehlt");`],
  ["sicherung/browser-passwort", "sicherung", `${ANTWORT("/sicherung/info", {plattform: "browser", davor: null})} { ${ANTWORT("/handysicherung", {...HANDY, plattform: "browser", ziel: {eingerichtet: true, art: "browser", erreichbar: true}})} }
    await zeigen(); await __ruhig(); const k = document.querySelector("#hs-pw1"); if (!k || !document.querySelector("#hs-pw2")) throw new Error("Passwort der Sicherung fehlt");
    k.closest(".card").scrollIntoView({block: "start"});`],
  // Daten prüfen (funktionen.md 10): Demo ohne Auffälligkeiten, Liste mit je einem Fund jeder Art, Ladezustand mit gesperrtem Knopf
  ["sicherung/pruefen-leer", "sicherung", `__k("Daten prüfen"); await __ruhig();
    if (!document.querySelector("#pruefen-ergebnis").innerText.includes("Keine Auffälligkeiten")) throw new Error("Leerzustand von Daten prüfen fehlt");`],
  ["sicherung/pruefen-funde", "sicherung", `${ANTWORT("/pruefen", FUNDE)} __k("Daten prüfen"); await __ruhig();
    if (document.querySelectorAll(".pruef-liste a").length !== 5) throw new Error("Funde fehlen oder ohne Sprung");
    if ([...document.querySelectorAll("#pruefen-ergebnis .pf-knopf")].filter(k => k.textContent === "Nicht mehr anzeigen" && k.offsetHeight >= 44).length !== 5) throw new Error("Knopf „Nicht mehr anzeigen“ fehlt oder zu klein");`],
  // Befund ignorieren (Auftrag 01.12.2026): nach dem Ignorieren zugeklappt unter der Liste, eingeblendet mit „Wieder anzeigen“, alle ignoriert
  ["sicherung/pruefen-ignoriert", "sicherung", IGNORIEREN, {fokus: true}],
  ["sicherung/pruefen-ignorierte-offen", "sicherung", `${IGNORIEREN} document.querySelector("#pruefen-ergebnis .pf-ignoriert summary").click(); await __ruhig();
    const w = document.querySelector("#pruefen-ergebnis .pf-ignoriert[open] .pf-knopf[data-an='0']");
    if (!w || w.textContent !== "Wieder anzeigen" || w.offsetHeight < 44) throw new Error("„Wieder anzeigen“ fehlt oder zu klein");
    document.querySelector("#pruefen-karte").scrollIntoView({block: "start"});`],
  ["sicherung/pruefen-alle-ignoriert", "sicherung", `${ANTWORT("/pruefen", ALLE_IGNORIERT)} __k("Daten prüfen"); await __ruhig();
    const e = document.querySelector("#pruefen-ergebnis");
    if (!["Keine offenen Auffälligkeiten in 412", "Befunde sind ausgeblendet."].every(t => e.innerText.includes(t)) || !e.querySelector(".pf-ignoriert:not([open])")) throw new Error("Hinweis „alle ignoriert“ fehlt");`],
  ["sicherung/pruefen-laedt", "sicherung", `${ANTWORT("/pruefen", "nie")} __k("Daten prüfen"); await __ruhig();
    if (!document.querySelector("#pruefen-knopf").disabled || !document.querySelector("#pruefen-ergebnis").innerText.includes("Prüfe")) throw new Error("Ladezustand fehlt");`],
  // Plan 08.12.2026 A1: Tag neben der laufenden Stempeluhr (nach Synchronisieren), Text wie eintraege_pruefen._laufende_uhr
  ["sicherung/pruefen-laufende-uhr", "sicherung", `${ANTWORT("/pruefen", {funde: [{id: "laufende-uhr", datum: "2026-11-18", text: "18.11.2026: Eintrag 08:00–10:00 überschneidet sich mit der laufenden Stempeluhr (seit 09:00 Uhr). Bitte den Tag ändern, sonst wird „Gehen“ abgelehnt.", ziel: "#/tag/2026-11-18", schwere: "fehler", schluessel: "6".repeat(16)}], ignoriert: [], tage: 412, mehr: 0})} __k("Daten prüfen"); await __ruhig();
    if (!document.querySelector('#pruefen-ergebnis .pruef-liste a[href="#/tag/2026-11-18"]') || !document.querySelector("#pruefen-ergebnis").innerText.includes("laufenden Stempeluhr")) throw new Error("Befund zur laufenden Stempeluhr fehlt");`],
  // Ladezeile (W1): Wiederherstellen wartet auf ein laufendes Synchronisieren; die Antwort bleibt aus, nichts wird ersetzt
  ["sicherung/wiederherstellen-laedt", "sicherung", `${ANTWORT("/sicherung/wiederherstellen", "nie")}
    const dt = new DataTransfer(); dt.items.add(new File(["x"], "sicherung-2026-11-18.db")); const f = document.querySelector("#wh-datei"); f.files = dt.files;
    f.dispatchEvent(new Event("change", {bubbles: true})); __k("Wiederherstellen …"); await __ruhig(); document.querySelector("#frage-ja").click(); await __ruhig();
    if (!document.querySelector("#wh-fehler [role=status]")) throw new Error("Ladezeile beim Wiederherstellen fehlt");`],
  ["sicherung/handy-passwort-laedt", "sicherung", `${ANTWORT("/sicherung/info", {plattform: "android", davor: null})} { ${ANTWORT("/handysicherung", HANDY)} } { ${ANTWORT("/handysicherung/passwort", "nie")} }
    await zeigen(); await __ruhig(); __f("#hs-pw1", "pruef-passwort-1"); __f("#hs-pw2", "pruef-passwort-1"); __k("Passwort festlegen"); await __ruhig();
    if (!document.querySelector("#hs-pw-meldung [role=status]")) throw new Error("Ladezeile beim Passwort der Handy-Sicherung fehlt");`],
  // Abnahme Android 16.12.2026: in Android (und der Web-App) stehen die Karten verdeckt hinter der Ladeanzeige, bis die verschlüsselte Sicherung da ist;
  // sonst sprang die Seite nach etwa 1 s von der allgemeinen auf die Android-Karte, und ein Tipp traf ein anderes Element
  ["sicherung/handy-laedt", "sicherung", `PLATTFORM = "android"; ${ANTWORT("/sicherung/info", {plattform: "android", davor: null})} { ${ANTWORT("/handysicherung", "nie")} }
    await zeigen(); await __ruhig();
    const offen = ["#sichern-karte", "#wiederherstellen-karte", "#pruefen-karte"].filter(k => getComputedStyle(document.querySelector(k)).display !== "none");
    if (offen.length || !document.querySelector("#sich-lade")?.getClientRects().length) throw new Error("Karten vor dem Laden sichtbar oder Ladeanzeige fehlt: " + offen);`],
  // Abnahme Android 16.12.2026: nach „Passwort festlegen“ steht die Bestätigung im Bild (die Karte wird neu gezeichnet, die Rolllage sprang)
  ["sicherung/handy-passwort-gespeichert", "sicherung", `${ANTWORT("/sicherung/info", {plattform: "android", davor: null})} { ${ANTWORT("/handysicherung", HANDY)} } { ${ANTWORT("/handysicherung/passwort", {...HANDY, passwort: true})} }
    await zeigen(); await __ruhig(); __f("#hs-pw1", "pruef-passwort-1"); __f("#hs-pw2", "pruef-passwort-1"); __k("Passwort festlegen"); await __ruhig();
    const m = document.querySelector("#hs-pw-meldung"), r = m?.getBoundingClientRect();
    if (!m?.textContent.includes("Passwort festgelegt") || r.top < 0 || r.bottom > innerHeight) throw new Error("Bestätigung nach „Passwort festlegen“ nicht im Bild");`],
  // Reiter des Bereichs Daten: „Sicherung“ und „Synchronisieren“ ungekürzt nebeneinander, auch am Handy
  ["sicherung/reiter-breite", "sicherung", `const l = document.querySelector("#reiter"), t = [...l.querySelectorAll("[role=tab]")];
    if (l.hidden || t.map(x => x.textContent).join() !== "Sicherung,Synchronisieren") throw new Error("Reiter Sicherung und Synchronisieren fehlen");
    if (l.scrollWidth > l.clientWidth + 1 || t.some(x => x.scrollWidth > x.clientWidth + 1)) throw new Error("Reiter abgeschnitten");`],
  // App prüfen (Runde 2.7): eine Abweichung mit Zeichen < > (muss maskiert erscheinen), Zählzeile und Liste
  ["sicherung/app-pruefen", "sicherung", `${ANTWORT("/selbsttest", SELBSTTEST)} document.querySelector("#app-pruefen-karte summary").click(); await __ruhig(); __k("App prüfen"); await __ruhig();
    document.querySelector("#app-pruefen-karte").scrollIntoView({block: "start"});
    const e = document.querySelector("#app-pruefen-ergebnis");
    if (!e.innerText.includes("119\u00a0von\u00a0120 Werten stimmen") || e.querySelectorAll(".pruef-liste li").length !== 1 || !e.innerText.includes("<b>")) throw new Error("Ergebnis von App prüfen fehlt oder nicht maskiert");`],
];
