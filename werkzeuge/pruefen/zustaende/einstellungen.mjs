// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Zustände der Seite einstellungen für die Design-Prüfung (Prüfwerkzeug, gehört nicht zur App). Form wie in pruef_design.mjs: [Name, Seite, Klick-Skript, Schalter].
// Exportiert nur Listen von Zuständen (Abschnitte); pruef_design.mjs setzt sie in seine Reihenfolge je Phase (LEER, DEMO, ROT) ein und prüft beim Start,
// dass jeder Zustand zu dieser Seite gehört und in einer Phase steht. Seit Runde 2.5 hat die Seite fünf Unterseiten (#/einstellungen/<unter>).
import {EINGERICHTET, GERAETE_STUB, SONDER_ZUSTAND, ZWEI_GERAETE} from "./gemeinsam.mjs";

// Überschrift oben (h1 #titel) einer Unterseite heißt wie die Unterseite (Meldung 26.11.2026: dort stand überall „Einstellungen“)
const TITEL_IST = name => `await __ruhig(); if (document.querySelector("#titel").textContent !== ${JSON.stringify(name)}) throw new Error("Überschrift ist nicht „${name}“");`;
// Prüft nach dem Klick-Skript, dass eine Fehlermeldung im Feld der Karte steht und die Eingabe stehen blieb (sonst wäre der Zustand nicht hergestellt).
const FEHLER_DA = (feld, id, wert) => `await __ruhig(); if (!document.querySelector("${feld} .fehler")) throw new Error("Meldung in ${feld} fehlt"); if (document.querySelector("${id}").value !== ${JSON.stringify(wert)}) throw new Error("Eingabe ${id} verloren");`;
// Einheitlichkeit P1 (26.11.2026): Nach einem Speichern-Fehler mit Feld steht der Fokus im Feld (formFehler), damit man gleich verbessern kann.
const FOKUS_AUF = id => `if (document.activeElement !== document.querySelector("${id}")) throw new Error("Fokus nicht in ${id}: " + (document.activeElement && document.activeElement.id));`;
// Teilzeit-Abschnitt mit Stunden je Tag (Weg 3, 6 + 4 + 4 + 4 = 18 Stunden) bzw. nur mit Wochenstunden (Weg 1, keine eigenen Arbeitstage)
const ABSCHNITT = werte => `if (await __api("POST", "/abschnitt", ${JSON.stringify({von: "2026-01-01", bis: "2026-12-31", art: "teilzeit", ...werte})}) !== 200) throw new Error("Abschnitt lässt sich nicht anlegen");`;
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
// Selbst-Update (Schnittstelle U, 08.12.2026): Antwort von GET /api/update mit Schalter, bereitem Paket, Fehler oder Link (felder überschreibt die Vorgabe)
const UPDATE_SELBST = (felder, pruefung) => `PLATTFORM = (${felder}).art === "link" ? "server" : "desktop"; const echt = api; api = async (m, p, b) => p === "/update" ? (m === "GET" ? {verfuegbar: true, an: true, zuletzt: "2026-12-08", neueste: "20261208.1200", eigene: "20261201.1200", neuer: true, auto: true, bereit: null, fehler: "", installiert: "", art: "still", ...${felder}} : {ok: true}) : echt(m, p, b); await zeigen(); ${pruefung}`;
const UPDATE_ALS = an => `const echt = api; api = async (m, p, b) => p === "/update" ? (m === "GET" ? {verfuegbar: true, an: ${an}, zuletzt: "2026-11-01", neueste: "20261101.1200", eigene: "20261118.1200", neuer: false} : {ok: true}) : echt(m, p, b); await zeigen(); if (!document.querySelector("#up-an")) throw new Error("Karte „Neue Version“ fehlt");`;

export const LEER_PERSON = [
  ["leer/einstellungen-person", "einstellungen/geraete", `${GERAETE_STUB()}abmeldenKnopf("Anna%20Beispiel"); BENUTZER = "anna@example.org"; await zeigen();`, {vorher: EINGERICHTET}],
  ["leer/einstellungen-geraete-leer", "einstellungen/geraete", `${GERAETE_STUB("[]")}abmeldenKnopf("Anna%20Beispiel"); await zeigen();`, {vorher: EINGERICHTET}],
  // Wiki (23.11.2026): Rückfrage vor dem Entfernen eines Geräts (nicht bestätigt)
  ["leer/einstellungen-geraet-entfernen-rueckfrage", "einstellungen/geraete", `${GERAETE_STUB()}abmeldenKnopf("Anna%20Beispiel"); BENUTZER = "anna@example.org"; await zeigen(); await __ruhig();
    document.querySelector("[data-klick=geraetEntfernen]").click(); await __ruhig();
    if (!document.querySelector("#blatt.auf #frage-ja")?.textContent.includes("Gerät entfernen")) throw new Error("Rückfrage vor dem Entfernen fehlt");`, {vorher: EINGERICHTET, fokus: true}],
  // Runde 2.5: Unterseiten der leeren App; die Demo-Karte unter der Liste nur ohne Synchronisierung
  // Einheitlichkeit P1 (26.11.2026): Die Karte „Regeln“ ist geteilt, jede Karte hat höchstens einen Hauptknopf (Regeln, Dienstverhältnis, Kind krank, Übernahme)
  ["leer/einstellungen-arbeitszeit", "einstellungen/arbeitszeit", `await __ruhig(); for (const k of document.querySelectorAll("#inhalt .card")) if (k.querySelectorAll("button.prim").length > 1) throw new Error("Mehr als ein Hauptknopf in " + (k.querySelector("h2") || {}).textContent);
    for (const id of ["#dv-speichern", "#kk-speichern", "#kp-speichern"]) if (!document.querySelector(id + ".prim")) throw new Error(id + " ist kein Hauptknopf");`],
  // Debugging 29.11. einrichtung: Arbeitszeit-Vorlage trägt ein (noch nicht gespeichert); Knopfhöhe misst die Tipp-Prüfung
  // Debugging 29.11. vorlagen: nur Stunden und Tage, Dienstverhältnis und Kind krank bleiben (vorher setzte jede Vorlage sie um)
  ["einstellungen/arbeitszeit-vorlage", "einstellungen/arbeitszeit", `await __ruhig(); const v = [...document.querySelectorAll("#inhalt [data-klick=regelnVorlage]")];
    if (v.length !== 4) throw new Error("Vorlagen fehlen");
    const dv = document.querySelector("#dv-wahl").value, kk = document.querySelector("#kk-dienst").value;
    v.find(b => b.textContent.replace(/\u00a0/g, " ") === "Teilzeit 30 Std.").click(); await __ruhig();
    if (document.querySelector("#r-ws").value !== "30") throw new Error("Vorlage nicht eingetragen");
    if (document.querySelector("#dv-wahl").value !== dv || document.querySelector("#kk-dienst").value !== kk) throw new Error("Vorlage hat Dienstverhältnis oder Kind krank geändert");`],
  ["leer/einstellungen-module", "einstellungen/module", ""],
  ["leer/einstellungen-demo", "einstellungen", `DEMO = {...DEMO, angebot: true}; await zeigen(); if (!document.querySelector("[data-klick=demoStart]")) throw new Error("Demo-Karte fehlt");`],
  ["leer/einstellungen-mit-sync", "einstellungen", `if (document.querySelector("[data-klick=demoStart]")) throw new Error("Demo-Karte trotz Synchronisierung");`, {vorher: EINGERICHTET}],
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
  ["einstellungen/arbeitszeit-kappzeit", "einstellungen/arbeitszeit", `const h = document.querySelector("#kappzeit-regeln"); if (!h) throw new Error("Abschnitt Regelarbeitszeit fehlt"); h.scrollIntoView();
    if (document.querySelector("#r-rb").value !== "06:00" || document.querySelector("#r-re").value !== "20:00" || document.querySelector("#r-tm").value !== "10:00") throw new Error("Voreinstellung der Kappzeit falsch");
    if (!document.querySelector("#r-rz").checked || !document.querySelector("#r-tg").checked) throw new Error("Regelarbeitszeit oder Tagesgrenze ab Werk aus");`],
  // Hinweis #r-sm-kapp (26.11.2026): „über Mitternacht“ an und Regelarbeitszeit an -> Zeit nach deren Ende verfällt auch nachts
  ["einstellungen/arbeitszeit-mitternacht-kapp", "einstellungen/arbeitszeit", `const s = document.querySelector("#r-sm"); if (!s) throw new Error("Schalter über Mitternacht fehlt");
    if (s.checked) throw new Error("über Mitternacht ab Werk an"); s.click(); await __ruhig();
    const h = document.querySelector("#r-sm-kapp"); if (!h || h.hidden || !h.textContent.includes("nach 20:00 Uhr")) throw new Error("Hinweis Kappzeit über Mitternacht fehlt");
    h.scrollIntoView({block: "center"});`],
  ["einstellungen/arbeitszeit-folgejahr", "einstellungen/arbeitszeit", `document.querySelector("#j-vor").click(); await __ruhig();
    if (document.querySelector("#j-anzeige").textContent !== "2027" || !document.querySelector(".jahr")?.offsetParent) throw new Error("Jahr-Leiste zeigt das Folgejahr nicht");
    if (!document.querySelector("#folgejahr-hinweis")?.textContent.includes("gilt ab 1.1.2027")) throw new Error("Hinweis zum Folgejahr fehlt");
    if (!document.querySelector("#j-vor").disabled) throw new Error("Jahr-Leiste reicht über das Folgejahr hinaus");`],
  // Zusatzurlaub (23.11.2026): Art und eigener Wert in den Regeln; „Regeln speichern“ schickt beide mit (Antwort vorgetäuscht, nichts wird gespeichert)
  ["einstellungen/regeln-zusatzurlaub", "einstellungen/arbeitszeit", `document.querySelector("#r-za").value = "schwerbehinderung";
    const echt = api; let gesendet = null; api = (m, p, b) => m === "PUT" && p === "/konfig" ? (gesendet = b, Promise.resolve({werte: KONFIG})) : echt(m, p, b);
    document.querySelector("[data-klick=regelnSpeichern]").click(); await __ruhig(); api = echt;
    if (gesendet?.werte.zusatzurlaub_art !== "schwerbehinderung" || !("zusatzurlaub_tage" in gesendet.werte)) throw new Error("Zusatzurlaub wird nicht gespeichert");`],
  // Debugging 29.11. ezurlaub: Schalter „Urlaub bei Elternzeit kürzen (§ 17 BEEG)“ ab Werk aus; an gespeichert steht er gesetzt da und im Satz der Version
  ["einstellungen/regeln-elternzeit-kuerzen", "einstellungen/arbeitszeit", `if (!document.querySelector("#r-ek") || document.querySelector("#r-ek").checked) throw new Error("Schalter Kürzung bei Elternzeit fehlt oder ist ab Werk an");
    await api("PUT", "/konfig", {modus: "rueckwirkend", werte: {elternzeit_kuerzen: true}}); await zeigen(); await __ruhig();
    const s = document.querySelector("#r-ek"); if (!s.checked) throw new Error("Schalter nach dem Speichern nicht gesetzt");
    if (!document.querySelector("#inhalt").innerText.includes("Urlaub bei Elternzeit gekürzt")) throw new Error("Satz der Version nennt die Kürzung nicht");
    s.scrollIntoView({block: "center"});`],
  ["einstellungen/regeln-gleitzeit-grenzen", "einstellungen/arbeitszeit", `if (!document.querySelector("#r-zm")) throw new Error("Grenze im Minus fehlt");`],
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
    document.querySelector("#r-zm").scrollIntoView({block: "center"});`],
  ["einstellungen/regeln-gleitzeit-grenzen-fehler", "einstellungen/arbeitszeit", `document.querySelector("#r-zm").value = "1000"; document.querySelector("[data-klick=regelnSpeichern]").click(); ${FEHLER_DA("#r-fehler", "#r-zm", "1000")}`],
  // „Ab diesem Datum“ mit leerem Datum (Nacharbeit P1): Der Dienst meldet das Datum, der Fokus steht im Datumsfeld
  ["einstellungen/regeln-ab-datum-fehler", "einstellungen/arbeitszeit", `document.querySelector("input[name=r-modus][value=ab_datum]").click(); document.querySelector("#r-ab").value = "";
    document.querySelector("[data-klick=regelnSpeichern]").click(); ${FEHLER_DA("#r-fehler", "#r-ab", "")} ${FOKUS_AUF("#r-ab")}`],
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
    k.scrollIntoView({block: "start"});`],
  ["einstellungen/regeln-kappung-fehler", "einstellungen/arbeitszeit", `document.querySelector("#kp-ue").value = "abc"; document.querySelector("#kp-speichern").click(); ${FEHLER_DA("#kp-fehler", "#kp-ue", "abc")} ${FOKUS_AUF("#kp-ue")}`],
  ["einstellungen/feiertage", "einstellungen/arbeitszeit", `if (!document.querySelector("#ft-liste [data-ft]")) throw new Error("Feiertage fehlen");`],
  ["einstellungen/feiertag-fehler", "einstellungen/arbeitszeit", `document.querySelector("#ft-datum").value = "2026-12-25"; document.querySelector("#ft-name").value = "Probe"; document.querySelector("#ft-anlegen").click(); ${FEHLER_DA("#ft-fehler", "#ft-name", "Probe")}`],
  ["einstellungen/abschnitt-teilzeit-stunden", "einstellungen/arbeitszeit", `if (!document.querySelector("#inhalt").textContent.includes("Sollzeit pro Woche: 18:00\u00a0Std.")) throw new Error("Sollzeit fehlt"); document.querySelector(".abschnitt-zeile").click(); await __ruhig(); if (!document.querySelector("#a-std").readOnly) throw new Error("Wochenstunden nicht nur Anzeige");`,
    {vorher: ABSCHNITT({arbeitstage: "Mo,Di,Mi,Do", stunden_je_tag: {Mo: "6", Di: "4", Mi: "4", Do: "4"}}), fokus: true}],
  ["einstellungen/abschnitt-stunden-teilweise", "einstellungen/arbeitszeit", `document.querySelector("[data-klick=abschnittBearbeiten]:not(.abschnitt-zeile)").click(); await __ruhig(); const art = document.querySelector("#a-art"); art.value = "teilzeit"; art.dispatchEvent(new Event("change")); document.querySelector("#a-t-Mo").value = "6"; document.querySelector("#a-ok").click(); ${FEHLER_DA("#a-fehler", "#a-t-Mo", "6")}`,
    {fokus: true}],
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
  // Web-Fund 2 (08.12.2026): ein Sync im Hintergrund zeichnet nicht über eine ungespeicherte Eingabe, sondern zeigt den Hinweis „Neuer Stand“
  ["einstellungen/person-neuer-stand", "einstellungen/person", `const f = document.querySelector("#sw-ho"); f.value = "12:34"; f.dispatchEvent(new Event("input", {bubbles: true})); f.blur();
    neuZeichnen(); await __ruhig(); if (document.querySelector("#sw-ho").value !== "12:34") throw new Error("Eingabe verloren");
    if (!document.querySelector("#inhalt .neuer-stand [data-klick=zeigen]")) throw new Error("Hinweis „Neuer Stand“ fehlt");`],
  ["einstellungen/person-nachweis-kopf", "einstellungen/person", `if (!document.querySelector("#nk-name")) throw new Error("Kopf des Monatsnachweises fehlt");`],
  ["einstellungen/person-nachweis-kopf-fehler", "einstellungen/person", `document.querySelector("#nk-name").value = "x".repeat(81); document.querySelector("#nk-speichern").click(); ${FEHLER_DA("#nk-fehler", "#nk-name", "x".repeat(81))}`],
  // Geräte und Anmeldung: Schalter der Update-Prüfung (nur Windows- und Android-App, hier nachgestellt)
  ["einstellungen/geraete-update-an", "einstellungen/geraete", UPDATE_ALS(true)],
  ["einstellungen/geraete-update-aus", "einstellungen/geraete", UPDATE_ALS(false)],
  ["einstellungen/geraete-update-bereit", "einstellungen/geraete", UPDATE_SELBST(`{bereit: "20261208.1200"}`, `if (!document.querySelector("#up-auto")?.checked || !document.querySelector("[data-klick=updateInstallieren]")) throw new Error("Schalter „Updates automatisch installieren“ oder „Jetzt installieren“ fehlt"); if (document.querySelector("#inhalt").textContent.includes("lädt die neue Version im Hintergrund.")) throw new Error("Geladenes Paket als „lädt“ beschrieben");`)],
  ["einstellungen/geraete-update-fehler", "einstellungen/geraete", UPDATE_SELBST(`{fehler: "Die Signatur des Pakets passt nicht. Nicht installiert."}`, `if (!document.querySelector("#up-fehler .fehler")?.textContent.includes("Signatur")) throw new Error("Fehler des Selbst-Updates nicht sichtbar");`)],
  ["einstellungen/geraete-update-auto-aus", "einstellungen/geraete", UPDATE_SELBST(`{auto: false, neuer: false, neueste: "20261201.1200"}`, `if (document.querySelector("#up-auto")?.checked !== false || document.querySelector("[data-klick=updateInstallieren]")) throw new Error("Schalter aus erwartet, ohne „Jetzt installieren“");`)],
  ["einstellungen/geraete-update-link", "einstellungen/geraete", UPDATE_SELBST(`{art: "link"}`, `if (document.querySelector("#up-auto")) throw new Error("Server und Web-App haben keinen Schalter fürs Installieren");`)],
  ["einstellungen/geraete-update-installiert", "einstellungen/geraete", UPDATE_SELBST(`{installiert: "20261208.1200"}`, `await updateInstalliertMelden(); await __ruhig(); const t = document.querySelector("#toast"); if (!t?.textContent.includes("Neue Version installiert")) throw new Error("Hinweis „Neue Version installiert“ fehlt"); toast(t.textContent, 600000, true);`)],
  // Prüfung A6 Runde 2: Android ohne „Unbekannte Apps installieren“ zeigt den Hinweis mit „Einstellung öffnen“; zurück in der App mit Erlaubnis ist er weg
  ["einstellungen/geraete-update-erlaubnis", "einstellungen/geraete", `PLATTFORM = "android"; const echtSync = api; api = async (m, p, b) => p === "/abgleich" ? {...await echtSync(m, p, b), plattform: "android"} : echtSync(m, p, b); let erlaubt = false; window.ZeiterfassungHuelle = {updateErlaubt: () => erlaubt, updateErlaubnisOeffnen() {}}; ${UPDATE_ALS(true)}
    if (document.querySelectorAll("#inhalt [data-klick=updateErlaubnisOeffnen]").length !== 1) throw new Error("Knopf „Einstellung öffnen“ fehlt oder steht doppelt");
    erlaubt = true; document.dispatchEvent(new Event("visibilitychange")); if (document.querySelector(".update-erlaubnis")) throw new Error("Hinweis bleibt trotz Erlaubnis");
    erlaubt = false; await zeigen();`],
  // Debugging 29.11. fehlerprotokoll: Über die App mit leerem und mit gefülltem Fehlerprotokoll (feste, erfundene Einträge, langer Text bricht um)
  ["einstellungen/ueber-leer", "einstellungen/ueber", `speicher.s("ho_fehlerprotokoll", "[]"); await zeigen(); if (!document.querySelector("#fehler-karte .leer")) throw new Error("Leer-Text fehlt");`],
  // Plan 8a: Stand vor dem Release mit der festen Prüfversion (im Zustand eingefroren, nie die echte Version): Über die App und Fußzeile nennen
  // sie verständlich; data-version-zeigen nimmt beide von der Versions-Maske in messen() aus. neuVorher/NEU_VERSION: kein Hinweis „Neu in dieser
  // Version“ durch den Wechsel von der gestempelten zur eingefrorenen Version
  ["einstellungen/ueber-pruefversion", "einstellungen/ueber", `APP_VERSION = neuVorher = PRUEFVERSION; speicher.s(NEU_VERSION, PRUEFVERSION); versionZeigen(); speicher.s("ho_fehlerprotokoll", "[]");
    await zeigen(); if (blattOffen()) blattZu();
    const orte = [...document.querySelectorAll("#inhalt .app-version, #app-version")];
    if (orte.length !== 2 || orte.some(e => e.textContent !== PRUEFVERSION_TEXT)) throw new Error("Prüfversion nicht verständlich angezeigt");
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
// offen: „Neu anlegen“ ist frei; rolle409: POST pfoertner/admin/rolle lehnt ab wie der Anmeldedienst beim letzten Admin (TEXT_LETZTER_ADMIN);
// geraete: Liste der eigenen Geräte (JavaScript), ZWEI_GERAETE passt zu Annas „2 Geräte“ in der Personenliste (Wiki-Bilder)
const LETZTER_ADMIN = "Das ist der letzte Admin. Bitte vorher eine andere Person zum Admin machen.";
const ADMIN_ALS = ({offen = true, rolle409 = false, geraete = "[]"} = {}) => `const holen = fetch; window.fetch = (u, o) => ${rolle409 ? `String(u).startsWith("pfoertner/admin/rolle") ? Promise.resolve(new Response(JSON.stringify({fehler: ${JSON.stringify(LETZTER_ADMIN)}}), {status: 409})) : ` : ""}String(u).startsWith("pfoertner/admin/passwort-zuruecksetzen") ? Promise.resolve(new Response('{"ok": true}', {status: 200, headers: {"X-Zeiterfassung-Code": "k3Vq-Zt8Lw_x2NpA"}})) : String(u).startsWith("pfoertner/geraete") ? Promise.resolve(new Response(JSON.stringify({geraete: ${geraete}}), {status: 200})) : String(u).startsWith("pfoertner/personen") ? Promise.resolve(new Response(JSON.stringify({personen: [{id: "a1", benutzer: "anna@example.org", anzeige: "Anna Beispiel", admin: true, gesperrt: false, passwort_offen: false, geraete: 2}, {id: "b2", benutzer: "ben", anzeige: "ben", admin: false, gesperrt: true, passwort_offen: true}], neu_anlegen_offen: ${offen}, papierkorb: [{name: "2026-11-18_1200_c3", datum: "2026-11-18T12:00", groesse: 1258291}]}), {status: 200})) : holen(u, o); abmeldenKnopf("Anna%20Beispiel"); BENUTZER = "anna@example.org"; ADMIN = true; await zeigen();`;
const ADMIN_STUB = ADMIN_ALS();
export const LEER_ADMIN = [
  ["leer/einstellungen-admin", "einstellungen/geraete", ADMIN_STUB, {vorher: EINGERICHTET}],
  // Sperre aus b75df3d: Einmal-Code nach „Passwort zurücksetzen“ einmal im Blatt, mit Kopierknopf
  ["leer/einstellungen-admin-code", "einstellungen/geraete", `${ADMIN_STUB} document.querySelector("[data-klick=adminPasswort]").click(); await __ruhig(); if (!document.querySelector("#ad-code")?.textContent) throw new Error("Einmal-Code fehlt");`,
    {vorher: EINGERICHTET, fokus: true}],
  // Bilder fürs Wiki (23.11.2026): Bens „Passwort zurücksetzen“ im Fokus (Passwort offen), „Neu anlegen“ gesperrt, Rückfrage vor dem endgültigen Löschen,
  // Meldung beim letzten Admin. Alles über den Stub, nichts wird bestätigt oder gespeichert.
  ["leer/einstellungen-admin-passwort-offen", "einstellungen/geraete", `${ADMIN_ALS({geraete: ZWEI_GERAETE})} const z = [...document.querySelectorAll("#inhalt .profil")].find(p => p.innerText.includes("Passwort offen"));
    const k = z?.querySelector("[data-klick=adminPasswort]"); if (!k) throw new Error("Person mit „Passwort offen“ fehlt"); k.focus();`, {vorher: EINGERICHTET, fokus: true}],
  ["leer/einstellungen-admin-neu-zu", "einstellungen/geraete", `${ADMIN_ALS({offen: false, geraete: ZWEI_GERAETE})}
    if (![...document.querySelectorAll("[data-klick=adminNeuAnlegen]")].some(b => b.textContent === "Freigeben") || document.querySelector("#inhalt").innerText.includes("Offen: Wer die Anmeldeseite")) throw new Error("„Neu anlegen“ nicht gesperrt");`, {vorher: EINGERICHTET}],
  ["leer/einstellungen-admin-papierkorb-rueckfrage", "einstellungen/geraete", `${ADMIN_STUB} document.querySelector("[data-klick=adminPapierkorbLeeren]").click(); await __ruhig();
    if (!document.querySelector("#blatt.auf #frage-ja")?.textContent.includes("Endgültig löschen")) throw new Error("Rückfrage vor dem endgültigen Löschen fehlt");`, {vorher: EINGERICHTET, fokus: true}],
  ["leer/einstellungen-admin-letzter-admin", "einstellungen/geraete", `${ADMIN_ALS({rolle409: true})} document.querySelector("[data-klick=adminRolle]").click(); await __ruhig();
    if (!document.querySelector("#ad-meldung")?.innerText.includes(${JSON.stringify(LETZTER_ADMIN)})) throw new Error("Meldung zum letzten Admin fehlt");`, {vorher: EINGERICHTET}],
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
    if (!document.querySelector(".farben [data-v=${n}]").classList.contains("on")) throw new Error("Akzentfarbe ${n} nicht als gewählt markiert");`]),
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
  // ---- Debugging 29.11. einhaendig: Schalter „Tastenkürzel“ (ab Werk an, nur auf diesem Gerät); aus wirkt sofort
  ["einstellungen/aussehen-kuerzel", "einstellungen/aussehen", `await __ruhig(); const s = document.querySelector("[data-wechsel=kuerzelSchalten]");
    if (!s || !s.checked) throw new Error("Schalter „Tastenkürzel“ fehlt oder steht ab Werk nicht auf an");
    s.scrollIntoView({block: "center"}); s.click(); await __ruhig(); if (speicher.l(KUERZEL, "") !== KUERZEL_AUS) throw new Error("Schalter „Tastenkürzel“ schaltet nicht aus");`],
  // Übersicht anordnen (22.11.2026): je Karte Schalter und Pfeile (44 px); „Urlaub“ nach oben geschoben, der Fokus bleibt auf seinem Knopf
  ["einstellungen/aussehen-anordnen", "einstellungen/aussehen", `await __ruhig(); const k = document.querySelector("#uebersicht-anordnen"); if (!k) throw new Error("Karte Übersicht anordnen fehlt");
    const klein = [...k.querySelectorAll(".anordnen button")].filter(b => b.offsetHeight < 44 || b.offsetWidth < 44); if (klein.length) throw new Error("Pfeil-Knopf unter 44 px");
    // Stelle vorher gegen nachher statt fester Nachbar: Neue Kacheln (Quote-Ampel) ändern die Folge, nicht den Sinn des Zustands
    const stelle = () => [...document.querySelectorAll("#uebersicht-anordnen li > span:first-child")].map(s => s.textContent).indexOf("Urlaub"), vorher = stelle();
    k.scrollIntoView({block: "start"}); document.querySelector("#ua-urlaub-hoch").click(); await __ruhig();
    if (document.activeElement?.id !== "ua-urlaub-hoch") throw new Error("Fokus nach dem Schieben verloren");
    if (stelle() !== vorher - 1) throw new Error("Urlaub nicht nach oben geschoben");`, {fokus: true}],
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
      e.scrollIntoView({block: "center"}); const y = scrollY; e.focus(); e.click(); await __ruhig(); await __ruhig();
      if (Math.abs(scrollY - y) > 2) throw new Error("Zeitformat: Seite springt um " + Math.round(scrollY - y) + " px");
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
    if (![...document.querySelectorAll("#inhalt .card h2")].some(h => h.textContent === "Gültigkeit der Regeln")) throw new Error("Gültigkeit der Regeln fehlt");
    document.querySelector("#r-ab").scrollIntoView({block: "center"});`],
  ["einstellungen/regeln-ho-modus", "einstellungen/arbeitszeit", `await __ruhig(); __f("#r-hm", "ohne"); await __ruhig();
    if (document.querySelector("#r-ho-feld").style.display !== "none") throw new Error("HO-Grenze bei „ohne Grenze“ sichtbar");
    document.querySelector("#r-hm").scrollIntoView({block: "center"});`],
  ["einstellungen/feiertag-eigener", "einstellungen/arbeitszeit", `await __ruhig(); document.querySelector("#ft-datum").value = "2026-12-28"; document.querySelector("#ft-name").value = "Betriebsausflug";
    if (!document.querySelector("#ft-anlegen")) throw new Error("Knopf „Feiertag anlegen“ fehlt"); document.querySelector("#ft-name").scrollIntoView({block: "center"});`],
  // Runde 2.5: die übrigen Unterseiten mit Demo-Daten und die Demo-Karte zum Beenden
  ["einstellungen/arbeitszeit", "einstellungen/arbeitszeit", TITEL_IST("Arbeitszeit und Regeln")],
  ["einstellungen/person", "einstellungen/person", TITEL_IST("Person und Startwerte")],
  ["einstellungen/module", "einstellungen/module", TITEL_IST("Module und Profile")],
  ["einstellungen/geraete", "einstellungen/geraete", TITEL_IST("Geräte und Anmeldung")],
  ["einstellungen/demo-beenden", "einstellungen", `${TITEL_IST("Einstellungen")} if (!document.querySelector("[data-klick=demoEnde]")) throw new Error("Demo beenden fehlt");`],
  SONDER_ZUSTAND("einstellungen"),   // Sonder-Kombinationen (Akzente, Glas aus, Bewegung, Druck): eine Messung dieser Seite je Kombination (gemeinsam.mjs); hier statt in eigener Liste: test_ui_einstellungen lässt nur drei Listen zu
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
