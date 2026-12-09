// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Zustände der Seite start (Übersicht) für die Design-Prüfung (Prüfwerkzeug, gehört nicht zur App). Form wie in pruef_design.mjs: [Name, Seite, Klick-Skript, Schalter].
// Exportiert nur Listen von Zuständen (Abschnitte); pruef_design.mjs setzt sie in seine Reihenfolge je Phase (LEER, DEMO, ROT) ein und prüft beim Start,
// dass jeder Zustand zu dieser Seite gehört und in einer Phase steht.
import {AKZENT_FARBEN, EINGERICHTET, HINTERGRUND_SONDER, HINTERGRUND_ZUSTAENDE, ROT_DATEN, SONDER_ZUSTAND, STEMPEL_LAEUFT, STEMPEL_START, ZUTUN_ALS} from "./gemeinsam.mjs";
import {QUOTE_ALS, QUOTE_ZWEI} from "./monat.mjs";

const RELEASE_SEITE = "https://github.com/davidsaluda/zeiterfassung-app/releases/latest";   // wie update.RELEASE_SEITE: nur als Link angezeigt
const WINDOWS_DATEI = RELEASE_SEITE + "/download/Zeiterfassung-Windows.zip";                  // wie update.DOWNLOAD["desktop"]: Ziel von „Jetzt aktualisieren“
const SERVER_DATEI = RELEASE_SEITE + "/download/Zeiterfassung-Server-Docker.zip";              // wie update.DOWNLOAD["server"] (nur Admins)
// Pille des aktiven Eintrags gegen den Leistengrund (Leuchtdichte, WCAG-Formel, über --bg-schlimm gerechnet). Dunkel ist die Rechnung zu günstig: Das Glas
// sättigt den Verlauf zusätzlich, mit 1,39 war die Pille im Bild kaum zu sehen; gemessen jetzt mindestens 1,78, Grenze 1,6. Hell mindestens 1,28 (Orange:
// heller Ton nah am weißen Glas, dort trägt vor allem der Farbton); mehr Tönung drückte die blaue Schrift unter 4,5:1, Grenze 1,25.
const PILLE_ABHEBUNG = {dunkel: 1.6, hell: 1.25};
const ABSTAND_LEISTE = 12;                                      // px, F-SL1: Marke → Symbole und Symbole → erster Bereich
const SYMBOL_ABSTAND = 8;                                       // px zwischen zwei Schnell-Symbolen (Tippziele, Sichtung 08.12.2026: vorher 3 px)
const ZUTUN_GEMISCHT = [
  {id: "abgleich-fehler", stufe: "rot", text: "Das letzte Synchronisieren ist fehlgeschlagen (18.11.2026, 09:12 Uhr).", knopf: "Synchronisieren öffnen", ziel: "#/sync"},
  {id: "attest-fehlt", stufe: "rot", text: "4 Tage krank ohne Attest, länger als 3 Tage: Attest fehlt.", knopf: "Krankmeldungen", ziel: "#/krank"},
  {id: "tage-fehlen", stufe: "gelb", text: "3 Arbeitstage ohne Eintrag (seit 12.11.).", knopf: "Monat öffnen", ziel: "#/monat"},
  {id: "sicherung-alt", stufe: "gelb", text: "Letzte Sicherung am 18.09.2026, vor 61 Tagen.", knopf: "Jetzt sichern", ziel: "#/sicherung"},
  {id: "admin-papierkorb", stufe: "info", text: "Im Papierkorb liegt 1 gelöschte Person.", knopf: "Verwalten", ziel: "#/einstellungen/geraete"}];
// Monat über der Grenze (seit 26.11.2026): keine Warnkarte zum Monat mehr, das sagt die Quote-Ampel (gelb oder rot); seit Auftrag 29.11.2026 auch
// keine Warnkarte zur Jahres-Prognose mehr (das sagt die Quote-Ampel des Jahres)
const MONAT_UEBER_AMPEL = `if ([...document.querySelectorAll("#inhalt .warn")].some(a => a.getAttribute("href") === "#/monat")) throw new Error("Alte Warnkarte zum Monat da");
    const amp = document.querySelector("#inhalt .dash .quote-ampel"); if (!amp?.offsetParent) throw new Error("Quote-Ampel fehlt bei Monat über der Grenze");
    if (!amp.matches(".ampel-gelb, .ampel-rot")) throw new Error("Quote-Ampel nicht gelb oder rot: " + amp.className);
    if (document.querySelector("#inhalt .warnungen")) throw new Error("Warnkarte auf der Übersicht");`;
// Quote-Gruppe (Entscheidung des Entwicklers 02.12.2026): ab dieser Breite der Übersicht (px, wie @container uebersicht in start.css) zwei Spalten
const QUOTE_SPALTEN_AB = 860;
// Prüft die Quote-Gruppe nach dem Bild. erwartet: je Spalte die Kacheln von oben nach unten als Auswahl (z. B. '.quote-ampel[data-ampel="monat"]').
// Schmal: alle in der Folge der Anordnung (DOM) untereinander über die volle Breite. Breit: je Spalte gleiche linke Kante, untereinander; erste Reihe gemeinsam; eine einzelne
// Spalte über die volle Breite, zwei je etwa halb. Immer: linke und rechte Kante ganze Pixel von der Übersicht entfernt (die Lage der Übersicht selbst ist
// Sache der Grundlage, die Höhe folgt dem Text), nichts abgeschnitten (Ring und Text in der halben Breite). Eigener Block: die Zustände davor legen d schon an.
const QUOTE_SPALTEN_PRUEFEN = erwartet => `{ const d = document.querySelector("#inhalt .dash"), g = d.querySelector(".quote-gruppe"), dr = d.getBoundingClientRect();
    if (!g) throw new Error("Quote-Gruppe fehlt");
    const spalten = ${JSON.stringify(erwartet)}.map(sp => sp.map(a => { const e = g.querySelector(a); if (!e?.offsetParent) throw new Error("Kachel fehlt: " + a); return e; }));
    const alle = spalten.flat(), r = e => e.getBoundingClientRect();
    if (g.querySelectorAll(".kachel").length !== alle.length) throw new Error("Ausgeblendete Kachel in der Quote-Gruppe sichtbar");
    for (const k of alle) { const b = r(k);
      if ([b.left - dr.left, b.right - dr.left].some(x => Math.abs(x - Math.round(x)) > 0.01)) throw new Error("Halbe Pixel an einer Quote-Kachel: " + (b.left - dr.left) + " " + (b.right - dr.left));
      if (k.scrollWidth > k.clientWidth + 1 || [...k.querySelectorAll(".hero, .txt, svg, small")].some(e => r(e).right > b.right + 1 || r(e).left < b.left - 1)) throw new Error("Inhalt einer Quote-Kachel abgeschnitten"); }
    if (parseFloat(getComputedStyle(d).width) < ${QUOTE_SPALTEN_AB}) {
      [...g.children].reduce((a, b) => { if (r(b).top <= r(a).top) throw new Error("Schmal nicht in der Folge der Anordnung untereinander"); return b; });
      if (alle.some(k => Math.abs(r(k).width - dr.width) > 1)) throw new Error("Schmal nicht über die volle Breite");
    } else {
      for (const sp of spalten) sp.reduce((a, b) => { if (Math.abs(r(a).left - r(b).left) > 0.5 || r(b).top <= r(a).bottom) throw new Error("Spalte nicht untereinander"); return b; });
      if (spalten.length === 2 && (Math.abs(r(spalten[0][0]).top - r(spalten[1][0]).top) > 0.5 || r(spalten[1][0]).left <= r(spalten[0][0]).right)) throw new Error("Spalten nicht nebeneinander");
      const soll = spalten.length === 2 ? (dr.width - parseFloat(getComputedStyle(g).columnGap)) / 2 : dr.width;
      if (alle.some(k => Math.abs(r(k).width - soll) > 1)) throw new Error("Spaltenbreite nicht " + soll);
    }
    g.scrollIntoView({block: "start"}); await __ruhig(); }`;
const KLEIN_MIN_EM = 8;                                         // Mindestbreite kleiner Kacheln in em, wie .dash>.klein in start.css
// Lücke der Übersicht: rowGap ist --karte-luecke in px; columnGap liefert getComputedStyle als calc(… + mod(…)) ohne Zahl (start.css legt dort ein übriges
// Pixel dazu, höchstens 1 px), parseFloat ergäbe NaN.
// Reihen der Übersicht nach dem Bild (Karten mit gleicher Oberkante); prüft Lesereihenfolge = Bild, gleiche Höhe je Reihe und keine Lücke am Rand.
const KACHEL_REIHEN = `const d = document.querySelector("#inhalt .dash"), dr = d.getBoundingClientRect(), karten = [...d.children].filter(k => k.offsetParent), reihen = [];
    for (const k of karten) { const r = k.getBoundingClientRect(), letzte = reihen.at(-1);
      if (letzte && Math.abs(letzte[0].getBoundingClientRect().top - r.top) < 1) { if (r.left < letzte.at(-1).getBoundingClientRect().right) throw new Error("Lesereihenfolge nicht wie im Bild"); letzte.push(k); }
      else { if (letzte && r.top < letzte[0].getBoundingClientRect().bottom) throw new Error("Lesereihenfolge nicht wie im Bild"); reihen.push([k]); } }
    for (const r of reihen) { const a = r[0].getBoundingClientRect(), z = r.at(-1).getBoundingClientRect(), name = (r[0].querySelector(".kachel-link, h2, b")?.textContent || "").trim().slice(0, 20);
      if (r.some(k => Math.abs(k.offsetHeight - r[0].offsetHeight) > 1)) throw new Error("Karten einer Reihe verschieden hoch: " + name);
      if (Math.abs(a.left - dr.left) > 1 || Math.abs(z.right - dr.right) > 1) throw new Error("Lücke in der Reihe ab „" + name + "“"); }`;
// Kachel der Übersicht nach ihrem Titel (Link im Kopf), z. B. „Heute“
const KACHEL_TITEL = `const kachel = t => [...document.querySelectorAll("#inhalt .kachel-link")].find(a => a.textContent === t)?.closest(".kachel");`;
// Antwort von GET /woche für heute geändert (nur angezeigt, nichts gespeichert): mehr ersetzt Felder des heutigen Tages, ziel das Feld „tagesziel“
const HEUTE_ALS = (mehr, ziel = null) => `const echt = api; api = async (m, p, b) => { const r = await echt(m, p, b); if (m !== "GET" || !String(p).startsWith("/woche/")) return r;
    const h = zeitHeuteIso(); return {...r, ${ziel ? `tagesziel: {...r.tagesziel, ...${JSON.stringify(ziel)}}, ` : ""}tage: r.tage.map(t => t.datum === h ? {...t, ...${JSON.stringify(mehr)}} : t)}; };
    seitenCacheLeeren(); await zeigen(); await __ruhig(); ${KACHEL_TITEL}`;
// Debugging 29.11. oberflaeche2: Sicherungs-Erinnerung mit echten Wegwerf-Daten statt vorgetäuschter Antwort. Nie gesichert, erster Eintrag vor
// `alter` Tagen (zutun.py: gelb ab 60, rot ab 180 Tagen); die Einrichtung gilt als übersprungen, damit die Übersicht statt des Assistenten kommt.
const NIE_GESICHERT = alter => `if (await __api("PUT", "/einrichtung", {stand: "uebersprungen"}) !== 200) throw new Error("Einrichtung lässt sich nicht überspringen");
    const __t = isoZuDatum(zeitHeuteIso()); __t.setDate(__t.getDate() - ${alter});
    if (await __api("PUT", "/tag", {datum: iso(__t.getFullYear(), __t.getMonth() + 1, __t.getDate()), ho: "08:00", dst: "", art: "", notiz: ""}) !== 200) throw new Error("Alter Tag lässt sich nicht speichern");`;
const SICHERUNG_KARTE = stufe => `await zeigen(); await __ruhig(); const e = document.querySelector('#zutun li.zt-${stufe}[data-zutun="sicherung-nie"]');
    if (!e || !e.querySelector('[data-klick], a, button')) throw new Error("Zu tun ohne Sicherungs-Erinnerung ${stufe} mit Knopf");`;
export const LEER_SICHERUNG = [
  ["start/sicherung-gelb", "start", SICHERUNG_KARTE("gelb"), {vorher: NIE_GESICHERT(61)}],
  ["start/sicherung-rot", "start", SICHERUNG_KARTE("rot"), {vorher: NIE_GESICHERT(181)}],
];
export const LEER_LEISTE = [
  // Sichtung 08.12.2026 Fund 1: Die Schnell-Symbole standen mit 3 px Lücke links gedrängt, rechts blieben 47 px frei. Jetzt mindestens SYMBOL_ABSTAND px
  // zwischen zwei Symbolen, die Zeile füllt die Leiste (rechts höchstens eine Lücke frei), Breite der Leiste ganzzahlig; mit und ohne Abmelden. Fund 8: Logo an derselben linken Kante.
  ["start/schnell-symbol-abstand", "start", `if (innerWidth < 700) return "entfaellt"; await __ruhig();
    const pruefen = wann => { const r = [...document.querySelectorAll("#schnell > *")].filter(e => e.offsetWidth).map(e => e.getBoundingClientRect()), z = document.querySelector("#schnell").getBoundingClientRect();
      const luecken = r.slice(1).map((b, i) => b.left - r[i].right), rest = z.right - r.at(-1).right, breite = document.querySelector("#seite").getBoundingClientRect().width;
      if (Math.min(...luecken) < ${SYMBOL_ABSTAND}) throw new Error(\`\${wann}: Schnell-Symbole nur \${Math.min(...luecken).toFixed(1)} px auseinander (mindestens ${SYMBOL_ABSTAND})\`);
      if (rest > Math.max(...luecken) + 0.5) throw new Error(\`\${wann}: rechts neben den Schnell-Symbolen \${rest.toFixed(1)} px frei\`);
      if (Math.abs(breite - Math.round(breite)) > 0.01) throw new Error(\`\${wann}: Seitenleiste \${breite} px breit\`); };
    // Fund 8: Logo und Schnell-Symbole an derselben linken Kante
    const logo = document.querySelector("#seite .marke").getBoundingClientRect(), erstes = [...document.querySelectorAll("#schnell > *")].find(e => e.offsetWidth).getBoundingClientRect();
    if (Math.abs(logo.left - erstes.left) > 0.5) throw new Error(\`Logo bei \${logo.left} px, Schnell-Symbole bei \${erstes.left} px (eine linke Kante)\`);
    pruefen("ohne Abmelden"); abmeldenKnopf("Anna%20Beispiel"); await __ruhig(); pruefen("mit Abmelden");`,
    {leiste: true, nur: "web", vorher: EINGERICHTET}],
  // Seitenleiste am Rechner mit allen Einträgen (auch „Person“ hinter dem Anmeldedienst) passt ohne Rollen ins Fenster; Befund, wenn sie rollt oder die Schrift unter 12 px fällt
  ["leiste/passt", "start", `if (innerWidth < 700) return "entfaellt"; abmeldenKnopf("Anna%20Beispiel"); await __ruhig();
    const s = document.querySelector("#seite"), klein = [...s.querySelectorAll("a, .gruppe, button")].filter(e => e.offsetParent && parseFloat(getComputedStyle(e).fontSize) < 12);
    if (s.scrollHeight > s.clientHeight + 1) throw new Error(\`Seitenleiste rollt: \${s.scrollHeight} px Inhalt bei \${s.clientHeight} px Fenster\`);
    if (klein.length) throw new Error("Schrift unter 12 px in der Seitenleiste: " + klein[0].textContent.trim().slice(0, 24));`,
    {leiste: true, nur: "web", vorher: EINGERICHTET}],
  // Auftrag 26.11.2026: Mit Abmelden (Server hinter dem Anmeldedienst) stehen alle sechs Schnell-Symbole, auch Wolke und Lupe, in einer Zeile
  ["start/leiste-symbole", "start", `abmeldenKnopf("Anna%20Beispiel"); document.querySelector("#sync-symbol").hidden = false; await __ruhig();
    const r = [...document.querySelectorAll("#schnell > *")].filter(e => e.offsetWidth).map(e => e.getBoundingClientRect());
    if (r.length < 6 || new Set(r.map(b => Math.round(b.top))).size > 1) throw new Error(\`\${r.length} Schnell-Symbole in \${new Set(r.map(b => Math.round(b.top))).size} Zeilen (erwartet 6 in einer)\`);`,
    {leiste: true, nur: "web", vorher: EINGERICHTET}],
  // Runde 2.8 (design.md 5, F-SL1): Marke, Schnell-Symbole und Seitenleiste haben mindestens ABSTAND_LEISTE px Luft; gemessen in allen Web-Kombinationen und Höhen
  ["leiste/abstand", "start", `abmeldenKnopf("Anna%20Beispiel"); await __ruhig();
    const m = document.querySelector(".marke").getBoundingClientRect(), s = document.querySelector("#schnell").getBoundingClientRect(), n = document.querySelector("#seitennav").getBoundingClientRect();
    if (s.top - m.bottom < ${ABSTAND_LEISTE}) throw new Error(\`Schnell-Symbole \${Math.round(s.top - m.bottom)} px unter der Marke (mindestens ${ABSTAND_LEISTE})\`);
    if (n.top - s.bottom < ${ABSTAND_LEISTE}) throw new Error(\`Seitenleiste \${Math.round(n.top - s.bottom)} px unter den Schnell-Symbolen (mindestens ${ABSTAND_LEISTE})\`);`,
    {leiste: true, nur: "web", vorher: EINGERICHTET}],
];
// Erster Start (funktionen.md 6.1): Karte „Erster Start“ auf der leeren App, Schritt für Schritt per Klick; die Vorlage „Mit Homeoffice-Grenze“
// hat alle fünf Schritte mit Zahl. Befund, wenn ein Schritt fehlt oder ein Knopf der Vorlagen unter 44 px hoch ist.
const EINRICHTUNG_BIS = n => [`if (!document.querySelector("#einrichtung")) throw new Error("Karte Erster Start fehlt");`,
  `__k("Nein, neu beginnen"); await __ruhig(); const v = [...document.querySelectorAll("#einrichtung [data-klick=profilWaehlen]")];
    if (v.length < 2 || v.some(b => b.offsetHeight < 44)) throw new Error("Vorlagen fehlen oder Knopf unter 44 px");`,
  `v.find(b => b.textContent.startsWith("Mit Homeoffice-Grenze")).click(); await __ruhig(); if (!document.querySelector("#ei-bl")) throw new Error("Schritt Bundesland fehlt");`,
  `__k("Weiter"); await __ruhig(); if (!document.querySelector("#ei-ws")) throw new Error("Schritt Arbeitszeit fehlt");`,
  `__k("Weiter"); await __ruhig(); if (!document.querySelector("#ei-grenze")) throw new Error("Schritt Homeoffice-Grenze fehlt");`,
  `__k("Weiter"); await __ruhig(); if (!document.querySelector("#ei-ut")) throw new Error("Schritt Urlaubstage fehlt");`].slice(0, n + 1).join("\n    ");
// Rundgang bis Seite n (Blatt); läuft auf jeder App, steht hier bei der leeren. Leerzeichen vereinheitlicht, weil „1 von 5“ als Wertpaar
// geschützte Leerzeichen bekommt (zahlVorProzentFest in darstellung.js)
const RUNDGANG_BIS = n => `rundgangStart(); for (let i = 1; i < ${n}; i++) __k("Weiter"); await __ruhig();
    if (!document.querySelector("#blatt.auf h3") || !document.querySelector("#blatt-inh").innerText.replace(/\\s/g, " ").includes("Seite ${n} von 5")) throw new Error("Seite ${n} des Rundgangs fehlt");`;
export const LEER_EINRICHTUNG = [
  ...[0, 1, 2, 3, 4, 5].map(n => [`leer/start-einrichtung-${n}`, "start", EINRICHTUNG_BIS(n), {fokus: n > 0}]),
  // UX-Prüfung 05.12.2026, Punkt 7: neben „Erster Start“ nur die Karte Heute; keine Kacheln mit Saldo, keine Ampel, kein „Zu tun“, keine Zahl am Symbol
  ["leer/start-erststart-ruhig", "start", `${EINRICHTUNG_BIS(0)}
    if (document.querySelector("#inhalt .dash .kachel:not(.einrichtung):not(.heute-karte):not(.demo-angebot), #zutun, #inhalt .quote-ampel")) throw new Error("Kacheln, Ampel oder Zu tun neben der Einrichtung");
    if (!document.querySelector("#inhalt .heute-karte")) throw new Error("Karte Heute fehlt neben der Einrichtung");
    if (document.querySelector("#nav a[data-t=start] .zahl, #seitennav a[data-t=start] .zahl")) throw new Error("Zahl am Symbol während der Einrichtung");`],
  ["leer/start-einrichtung-fehler", "start", `${EINRICHTUNG_BIS(3)} __f("#ei-ws", "99"); __k("Weiter"); await __ruhig(); __k("Weiter"); await __ruhig(); __k("Fertig"); await __ruhig();
    if (!document.querySelector("#ei-fehler [role=alert]")) throw new Error("Fehler der Regeln fehlt in der Karte");`],
  // Debugging 29.11. einrichtung: nach Wahl und „Zurück“ hat Schritt 1 „Weiter“ (vorher Sackgasse); Vorlage in Schritt 3 füllt die Felder;
  // „Ja, Daten holen“ öffnet das Blatt zum Umzug mit Synchronisieren und Sicherung
  ["leer/start-einrichtung-zurueck", "start", `${EINRICHTUNG_BIS(2)} __k("Zurück"); await __ruhig();
    if (!document.querySelector("#einrichtung [data-klick=einrichtungWeiter]") || !document.querySelector("#einrichtung [aria-pressed=true]")) throw new Error("Schritt 1 nach Zurück ohne Weiter");`, {fokus: true}],
  ["leer/start-einrichtung-vorlage", "start", `${EINRICHTUNG_BIS(3)} const vl = [...document.querySelectorAll("#einrichtung [data-klick=einrichtungVorlage]")];
    if (vl.length !== 4) throw new Error("Vorlagen fehlen");
    vl.find(b => b.textContent.replace(/\u00a0/g, " ") === "Teilzeit 20 Std.").click(); await __ruhig(); if (document.querySelector("#ei-ws").value !== "20") throw new Error("Vorlage nicht eingetragen");`, {fokus: true}],
  // Debugging 29.11. vorlagen: Dienstverhältnis eigene Wahl neben den Arbeitszeit-Vorlagen (ab Werk Angestellte); Vorlage danach lässt „Beamte Bayern“ stehen
  ["leer/start-einrichtung-dienst", "start", `${EINRICHTUNG_BIS(3)} const dv = document.querySelector("#ei-dv");
    if (!dv || dv.value !== "angestellt" || !document.querySelector('label[for="ei-dv"]')) throw new Error("Wahl Dienstverhältnis fehlt oder nicht Angestellte");
    dv.value = "beamte_by"; __k("Teilzeit 30\u00a0Std."); await __ruhig();
    if (document.querySelector("#ei-ws").value !== "30" || document.querySelector("#ei-dv").value !== "beamte_by") throw new Error("Vorlage hat das Dienstverhältnis geändert");`, {fokus: true}],
  ["leer/start-umzug", "start", `__k("Ja, Daten holen"); await __ruhig();
    if (!document.querySelector('#blatt.auf a[href="#/sync"]') || !document.querySelector('#blatt.auf a[href="#/sicherung"]')) throw new Error("Blatt Umzug ohne beide Wege");`, {fokus: true}],
  // Debugging 29.11. einrichtung, Runde 1: freigegebene Oberfläche mit Sicherung aus zeigt einen eigenen Hinweis statt „beide ausgeschaltet“
  ["leer/start-umzug-fern", "start", `FERN = true; KONFIG.module_aus = ["sicherung"]; umzugBlatt(); await __ruhig();
    if (!document.querySelector("#blatt.auf")?.textContent.includes("lässt sich hier nicht einrichten")) throw new Error("Hinweis an der freigegebenen Oberfläche fehlt");`, {fokus: true}],
  ...[1, 2, 3, 4, 5].map(n => [`leer/start-rundgang-${n}`, "start", RUNDGANG_BIS(n), {fokus: true}]),
  // Mit eingerichteter Synchronisierung: keine Einrichtung, keine Demo-Karte (die Daten kommen vom anderen Gerät)
  // Wiki (23.11.2026): Einrichtung übersprungen, die leere App bietet die Demo an (Karte „Erst einmal ausprobieren?“)
  ["leer/start-demo-angebot", "start", `__k("Überspringen"); await __ruhig();
    if (!document.querySelector(".demo-angebot [data-klick=demoStart]")) throw new Error("Karte „Erst einmal ausprobieren?“ fehlt");`],
  // Abnahme 30.11.2026: nach dem ersten Eintrag verschwindet die Karte „Erst einmal ausprobieren?“ ohne Neuladen (die Übersicht fragt /demo neu)
  ["leer/start-erster-eintrag", "start", `__k("Überspringen"); await __ruhig();
    if (!document.querySelector(".demo-angebot")) throw new Error("Karte „Erst einmal ausprobieren?“ fehlt vor dem ersten Eintrag");
    if (await __api("PUT", "/tag", {datum: iso(heute.getFullYear(), heute.getMonth() + 1, heute.getDate()), ho: "", dst: "08:00", art: "", notiz: ""}) !== 200) throw new Error("Erster Eintrag lässt sich nicht speichern");
    await zeigen(); await __ruhig();
    if (document.querySelector(".demo-angebot")) throw new Error("Karte „Erst einmal ausprobieren?“ steht nach dem ersten Eintrag noch da");`],
  ["leer/start-mit-sync", "start", `if (document.querySelector("#einrichtung, .demo-angebot")) throw new Error("Einrichtung oder Demo-Karte trotz Synchronisierung");`, {vorher: EINGERICHTET}],
];
export const DEMO_STEMPEL = [
  // Prüfung 3 (30.11.2026): gescheiterte Nachtsicherung sofort rot in „Zu tun“, Knopf zur Seite Sicherung
  ["start/zutun-nachtsicherung", "start", `${ZUTUN_ALS([{id: "sicherung-nacht", stufe: "rot", text: "Nachtsicherung am 18.11.2026 fehlgeschlagen. Ordner „sicherung“ im Datenordner prüfen (Rechte, freier Platz).", knopf: "Zur Sicherung", ziel: "#/sicherung"}])}
    if (!document.querySelector('#zutun li.zt-rot[data-zutun="sicherung-nacht"] a[href="#/sicherung"]')) throw new Error("Zu tun ohne Eintrag zur Nachtsicherung");`],
  // Plan 08.12.2026 A1: Tag neben der laufenden Stempeluhr (nach Synchronisieren), Text wie zutun.LAUFENDE_UHR_TEXT; die Uhr läuft wirklich (Karte Heute stimmig)
  ["start/zutun-laufende-uhr", "start", `${STEMPEL_LAEUFT} ${ZUTUN_ALS([{id: "laufende-uhr", stufe: "rot", text: "Ein Eintrag am 18.11.2026 überschneidet sich mit der laufenden Stempeluhr. Bitte den Tag ändern, sonst wird „Gehen“ abgelehnt.", knopf: "Tag ändern", ziel: "#/tag/2026-11-18/bearbeiten"}])}
    if (!document.querySelector('#zutun li.zt-rot[data-zutun="laufende-uhr"] a[href="#/tag/2026-11-18/bearbeiten"]')) throw new Error("Zu tun ohne Eintrag zur laufenden Stempeluhr");
    if (!document.querySelector("#inhalt .heute-karte #hk-gehen")) throw new Error("Karte Heute ohne laufende Stempeluhr");`],
  // Karte „Zu tun“ (18.11.2026): rot, gelb und Hinweis gemischt; rote ohne „Nicht mehr zeigen“. Ohne Einträge keine Karte.
  ["start/zutun", "start", `${ZUTUN_ALS(ZUTUN_GEMISCHT)} const k = document.querySelector("#zutun"); if (!k) throw new Error("Karte Zu tun fehlt");
    if (k.querySelector(".zt-rot [data-klick=zutunAus]")) throw new Error("Roter Eintrag mit „Nicht mehr zeigen“");`],
  // Kappung der Gleitzeit (23.11.2026): roter Eintrag „Zu tun“ mit Knopf „Übernahme eintragen“ und „gekappt am …“ in der Kachel Gleitzeit
  ["start/gleitzeit-kappung", "start", `const echt0 = api; api = async (m, p, b) => { const r = await echt0(m, p, b); return m === "GET" && p === "/gleitzeit" ? {...r, kappung: {datum: "2026-09-30", verfallen_min: 450, text: "gekappt am 30.09.: 07:30 Std. verfallen"}} : r; };
    ${ZUTUN_ALS([{id: "gleitzeit-kappung", stufe: "rot", text: "Gleitzeit 57:30, am 30.09. verfallen 07:30", knopf: "Übernahme eintragen", ziel: "#/einstellungen/arbeitszeit/2026"}])} await __ruhig();
    if (!document.querySelector('#zutun a[href="#/einstellungen/arbeitszeit/2026"]')) throw new Error("Knopf Übernahme eintragen fehlt");
    if (modulAn("gleitzeit") && !document.querySelector("#inhalt").innerText.includes("gekappt am 30.09.")) throw new Error("Kappung in der Kachel fehlt");`],
  // Auftrag A7 (25.11.2026): viele fehlende Tage (Größtfall, LUECKE_TAGE 31) je als Sprung zum Tag; jeder Link so hoch wie die Knöpfe, kein eigener Listenpunkt
  ["start/zutun-tage", "start", `${ZUTUN_ALS([{...ZUTUN_GEMISCHT[2], text: "22 Arbeitstage ohne Eintrag (seit 23.10.)", knopf: "Nachtragen", ziel: "#/tag/2026-10-23/bearbeiten", fehlend: ["2026-10-23", "2026-10-26", "2026-10-27", "2026-10-28", "2026-10-29", "2026-10-30", "2026-11-02", "2026-11-03", "2026-11-04", "2026-11-05", "2026-11-06", "2026-11-09", "2026-11-10", "2026-11-11", "2026-11-12", "2026-11-13", "2026-11-16", "2026-11-17", "2026-11-18", "2026-11-19", "2026-11-20", "2026-11-23"]}])}
    const links = [...document.querySelectorAll("#zutun .zt-tage a")], sichtbar = links.filter(a => a.getClientRects().length);   // gerendert, nicht nur das Attribut (.knoepfe>.btn setzt display)
    if (links.length !== 22) throw new Error("Nicht jeder fehlende Tag hat einen Link: " + links.length);
    if (sichtbar.length !== 8 || sichtbar[0] !== links[14]) throw new Error("Nicht genau die letzten 8 Tage sichtbar: " + sichtbar.length);
    if (!document.querySelector("#zutun .zt-tage [data-klick=zutunAlleTage]")) throw new Error("Knopf „Alle Tage“ fehlt");
    const h = document.querySelector("#zutun .knoepfe>.prim").getBoundingClientRect().height;   // Knopfhöhe der Fassung (--h); 44 px am Handy misst die Tipp-Prüfung
    if (sichtbar.some(a => a.getBoundingClientRect().height < h - 0.5)) throw new Error("Link eines Tages niedriger als die Knöpfe");
    if (document.querySelectorAll("#zutun li").length !== 1) throw new Error("Tage als eigene Listenpunkte");`],
  // „Alle Tage“ geklickt: alle 22 Tage sichtbar, der Knopf ist weg, der Fokus steht auf dem ältesten Tag
  ["start/zutun-tage-alle", "start", `${ZUTUN_ALS([{...ZUTUN_GEMISCHT[2], text: "22 Arbeitstage ohne Eintrag (seit 23.10.)", knopf: "Nachtragen", ziel: "#/tag/2026-10-23/bearbeiten", fehlend: ["2026-10-23", "2026-10-26", "2026-10-27", "2026-10-28", "2026-10-29", "2026-10-30", "2026-11-02", "2026-11-03", "2026-11-04", "2026-11-05", "2026-11-06", "2026-11-09", "2026-11-10", "2026-11-11", "2026-11-12", "2026-11-13", "2026-11-16", "2026-11-17", "2026-11-18", "2026-11-19", "2026-11-20", "2026-11-23"]}])}
    document.querySelector("#zutun [data-klick=zutunAlleTage]").click();
    const links = [...document.querySelectorAll("#zutun .zt-tage a")];
    if (links.some(a => !a.getClientRects().length) || links.length !== 22) throw new Error("Nicht alle Tage aufgeklappt");
    if (document.querySelector("#zutun .zt-alle")) throw new Error("Knopf „Alle Tage“ bleibt stehen");
    if (document.activeElement !== links[0]) throw new Error("Fokus nicht auf dem ältesten Tag");`],
  // UX-Prüfung 05.12.2026, Punkt 8: je Eintrag ein Hauptknopf, „Später“ und „Nicht mehr zeigen“ nur im Menü „Ausblenden“ (44 px). Quote-Hinweise fehlen nur,
  // wenn ihre Ampel-Kachel warnt: Ampel Monat gelb (Hinweis weg), Ampel Jahr grün (Hinweis bleibt); Antworten nur im Browser gesetzt
  ["start/zutun-kompakt", "start", `${QUOTE_ZWEI} ${ZUTUN_ALS([...ZUTUN_GEMISCHT, {id: "quote-monat", stufe: "gelb", text: "Homeoffice im Monat droht über 80 %.", knopf: "Ansehen", ziel: "#/horest"},
      {id: "quote-grenze", stufe: "gelb", text: "Homeoffice im Jahr droht über 80 %.", knopf: "Ansehen", ziel: "#/jahr"}])} await __ruhig();
    const li = [...document.querySelectorAll("#zutun li")];
    if (li.some(x => [...x.querySelectorAll(":scope>.knoepfe>button, :scope>.knoepfe>a")].length > 2)) throw new Error("Mehr als ein Hauptknopf je Eintrag");
    if (li.some(x => x.querySelector("[data-klick=zutunSpaeter]")?.checkVisibility())) throw new Error("„Später“ ohne Menü sichtbar");
    if ([...document.querySelectorAll("#zutun .zt-mehr>summary")].some(s => s.getBoundingClientRect().height < 44)) throw new Error("Menü „Ausblenden“ unter 44 px");
    if (!document.querySelector('.kachel.quote-ampel.ampel-gelb[data-ampel="monat"]') || !document.querySelector('.kachel.quote-ampel.ampel-gruen[data-ampel="jahr"]')) throw new Error("Ampeln nicht Monat gelb und Jahr grün");
    if (document.querySelector('#zutun [data-zutun="quote-monat"]')) throw new Error("Quote-Hinweis zum Monat neben gelber Ampel");
    if (!document.querySelector('#zutun [data-zutun="quote-grenze"]')) throw new Error("Quote-Hinweis zum Jahr fehlt neben grüner Ampel");`],
  ["start/zutun-ausblenden-offen", "start", `${ZUTUN_ALS(ZUTUN_GEMISCHT)} const s = document.querySelector("#zutun .zt-gelb .zt-mehr>summary"); s.click(); await __ruhig();
    if (!document.querySelector("#zutun .zt-gelb [data-klick=zutunAus]")?.checkVisibility()) throw new Error("Menü „Ausblenden“ öffnet nicht"); s.focus();`, {fokus: true}],
  ["start/zutun-leer", "start", `${ZUTUN_ALS([])} if (document.querySelector("#zutun")) throw new Error("Karte Zu tun ohne Einträge");`],
  // Reihenfolge der Übersicht ab Werk (Entscheidung des Entwicklers 24.11.2026): Heute-Karte, Heute, Diese Woche, Gleitzeit, Zu tun, Quote im Monat, Urlaub;
  // Befund bei anderer Folge. Am Rechner rückt Gleitzeit nur im Bild neben die Heute-Karte (start.css, order).
  ["start/reihenfolge", "start", `${ZUTUN_ALS(ZUTUN_GEMISCHT)} ${KACHEL_TITEL}
    const folge = [document.querySelector("#inhalt .heute-karte"), kachel("Heute"), kachel("Diese Woche"), kachel("Gleitzeit"), document.querySelector("#zutun"), document.querySelector("#inhalt .quote"), kachel("Urlaub")];
    if (folge.some(e => !e)) throw new Error("Karte der Übersicht fehlt: Nr. " + (folge.findIndex(e => !e) + 1));
    folge.reduce((a, b) => { if (!(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING)) throw new Error("Reihenfolge der Übersicht falsch"); return b; });`],
  // Übersicht anordnen (22.11.2026): „Gleitzeit“ aus, „Krank“ ganz nach oben (je Gerät gemerkt); „Zu tun“ aus heißt ganz aus (23.11.2026): keine Karte, keine Zahl
  ["start/angeordnet", "start", `speicher.s(UEBERSICHT_SPEICHER, JSON.stringify({folge: ["krank"], aus: ["gleitzeit", "zutun"]})); ${ZUTUN_ALS(ZUTUN_GEMISCHT)}
    const kachel = t => [...document.querySelectorAll("#inhalt .kachel-link")].find(a => a.textContent.startsWith(t))?.closest(".kachel");
    if (kachel("Gleitzeit")) throw new Error("Ausgeblendete Kachel Gleitzeit sichtbar");
    const krank = kachel("Krank"), quote = document.querySelector("#inhalt .quote");
    if (!krank || !quote || !(krank.compareDocumentPosition(quote) & Node.DOCUMENT_POSITION_FOLLOWING)) throw new Error("Kachel Krank steht nicht vor der Quote");
    if (document.querySelector("#zutun")) throw new Error("Zu tun aus, trotzdem Einträge auf der Übersicht");
    if (document.querySelector("#nav a[data-t=start] .zahl, #seitennav a[data-t=start] .zahl")) throw new Error("Zahl am Symbol trotz ausgeblendeter Karte Zu tun");`],
  // „Zu tun“ ausgeblendet (23.11.2026): auch rote Einträge nicht oben, keine Zahl; Monat über der Grenze zeigt die Quote-Ampel, obwohl der Dienst ihn in „Zu tun“ meldet
  ["start/zutun-ausgeblendet", "start", `speicher.s(UEBERSICHT_SPEICHER, JSON.stringify({aus: ["zutun"]})); ${ROT_DATEN}
    ${ZUTUN_ALS([...ZUTUN_GEMISCHT, {id: "quote-monat", stufe: "rot", text: "Diesen Monat über der Grenze.", knopf: "Monat öffnen", ziel: "#/monat"}])}
    if (document.querySelector("#zutun, #inhalt .zt-rot")) throw new Error("Zu tun aus, trotzdem Einträge auf der Übersicht");
    if (document.querySelector("#nav a[data-t=start] .zahl, #seitennav a[data-t=start] .zahl")) throw new Error("Zahl am Symbol trotz ausgeblendeter Karte Zu tun");
    if (!mitGrenze()) return;
    ${MONAT_UEBER_AMPEL}`],
  // Knopf „Kacheln anpassen“ unten auf der Übersicht (Entscheidung des Entwicklers 24.11.2026, vorher „Anordnen“): leise, mit Symbol, mittig, 44 px;
  // führt zur Karte „Kacheln anpassen“ in Einstellungen › Aussehen (oben, Fokus auf der Überschrift)
  ["start/anordnen-knopf", "start", `const a = document.querySelector('#inhalt .anordnen-link a[href="#/einstellungen/aussehen/anordnen"]');
    if (!a) throw new Error("Knopf Kacheln anpassen fehlt");
    if (a.offsetHeight < 44 || a.offsetWidth < 44) throw new Error("Knopf Kacheln anpassen unter 44 px");
    if (a.textContent.trim() !== "Kacheln anpassen") throw new Error("Name für den Screenreader: " + a.textContent);
    if (!a.querySelector("svg[aria-hidden=true]")) throw new Error("Symbol am Knopf Kacheln anpassen fehlt");
    const d = a.getBoundingClientRect(), r = a.closest(".dash").getBoundingClientRect();
    if (Math.abs((d.left + d.right) / 2 - (r.left + r.right) / 2) > 2) throw new Error("Knopf Kacheln anpassen nicht mittig");
    if (a.closest(".dash").lastElementChild !== a.parentElement) throw new Error("Knopf Kacheln anpassen steht nicht unten");
    a.focus(); a.click(); await __ruhig(); await __ruhig();
    const h = document.querySelector("#uebersicht-anordnen h2");
    if (!h || document.activeElement !== h) throw new Error("Fokus nicht auf Kacheln anpassen");
    if (h.getBoundingClientRect().top > innerHeight / 2) throw new Error("Karte Kacheln anpassen nicht oben im Bild");`, {fokus: true}],
  // Kachel „Gleitzeit“ (23.11.2026): führt zur Woche von heute, gleich zur Karte „Gleitzeit-Verlauf“ (oben, Fokus auf der Überschrift), danach die schlichte
  // Adresse der Woche; „Diese Woche“ führt weiter nur zur Woche
  ["start/gleitzeit-sprung", "start", `const link = t => [...document.querySelectorAll("#inhalt .kachel-link")].find(a => a.textContent === t);
    const a = link("Gleitzeit"); if (!a) return "entfaellt";
    if (a.getAttribute("href") !== "#/woche/gleitzeit") throw new Error("Ziel der Kachel Gleitzeit: " + a.getAttribute("href"));
    if (link("Diese Woche") && link("Diese Woche").getAttribute("href") !== "#/woche") throw new Error("Ziel der Kachel Diese Woche geändert");
    a.focus(); a.click(); await __ruhig(); await __ruhig();
    const h = document.querySelector("#gz-verlauf-titel");
    if (!h || document.activeElement !== h) throw new Error("Fokus nicht auf dem Gleitzeit-Verlauf");
    if (h.getBoundingClientRect().top > innerHeight / 2) throw new Error("Gleitzeit-Verlauf nicht oben im Bild");
    if (location.hash !== zeitAdresse("woche", zeitHeuteIso())) throw new Error("Adresse danach: " + location.hash);`, {fokus: true}],
  // Zahl am Symbol (aufbau.md 5): drei sichtbare Einträge, Abzeichen an „Übersicht“ in der Tableiste sichtbar und nicht abgeschnitten
  // Monat über der Grenze ohne „Zu tun“-Eintrag dazu (23.11.2026; seit 26.11.2026 zeigt es die Quote-Ampel statt einer Warnkarte)
  ["start/warnung-unter-quote", "start", `if (!mitGrenze()) return "entfaellt"; ${ROT_DATEN} ${ZUTUN_ALS([])}
    ${MONAT_UEBER_AMPEL}
    // Ringe schmal untereinander, ab 860 px Spalte nebeneinander (Monat links, Jahr rechts; Entscheidung des Entwicklers 02.12.2026)
    const q = [...document.querySelectorAll("#inhalt .dash .quote")], zwei = parseFloat(getComputedStyle(document.querySelector("#inhalt .dash")).width) >= ${QUOTE_SPALTEN_AB};
    if (q.length === 2 && (zwei ? q[0].offsetTop !== q[1].offsetTop || q[1].offsetLeft <= q[0].offsetLeft : q[0].offsetLeft !== q[1].offsetLeft || q[1].offsetTop <= q[0].offsetTop)) throw new Error("Ringe nicht " + (zwei ? "nebeneinander" : "untereinander"));
    q[0]?.scrollIntoView({block: "start"});`],
  // Kacheln paarweise (Auswahl vom 23.11.2026, nach Breite der Spalte, in jeder Fassung; seit 24.11.2026 in jeder Breite zu zweit): Anordnung mit
  // kleinen hintereinander (Heute kommt vor Diese Woche), einer breiten (Gleitzeit) und einer einzelnen kleinen dahinter. Befund, wenn die Lesereihenfolge
  // nicht die des Bildes ist, eine Reihe eine Lücke lässt (erste Karte am linken, letzte am rechten Rand), Karten einer Reihe verschieden hoch sind,
  // kleine nicht zu zweit nebeneinander stehen oder ein Verlauf nicht die volle Breite seiner Karte nutzt.
  ["start/kacheln-paarweise", "start", `speicher.s(UEBERSICHT_SPEICHER, JSON.stringify({folge: ["woche", "urlaub", "krank", "gleitzeit", "freizeit", "monat", "jahr"], aus: ["zutun", "jahreswechsel"]}));
    seitenCacheLeeren(); await zeigen(); await __ruhig(); ${KACHEL_REIHEN}
    const klein = [...d.querySelectorAll(":scope>.klein")]; if (klein.length < 3) return "entfaellt";
    const erste = reihen.find(r => r.includes(klein[0]));   // ab 900 px sind auch breite Karten halb: gezählt wird die ganze Reihe
    const n = d.clientWidth >= 900 ? erste.length : erste.filter(k => k.matches(".klein")).length, mw = ${KLEIN_MIN_EM} * parseFloat(getComputedStyle(klein[0]).fontSize), luecke = parseFloat(getComputedStyle(d).rowGap);
    const erwartet = Math.min(2, Math.floor((d.clientWidth + luecke) / (mw + luecke)));   // zu schmal für zwei (Web-Design 360 px): eine
    if (n !== erwartet) throw new Error(\`\${n} kleine Kacheln nebeneinander, erwartet \${erwartet} bei \${d.clientWidth} px Spalte\`);
    for (const v of d.querySelectorAll(".kachel .mv > svg")) { const k = v.closest(".kachel"), innen = k.clientWidth - parseFloat(getComputedStyle(k).paddingLeft) - parseFloat(getComputedStyle(k).paddingRight);
      if (v.getBoundingClientRect().width + parseFloat(getComputedStyle(v).marginLeft) < innen * .9) throw new Error("Verlauf nutzt nicht die volle Breite der Karte: " + k.querySelector(".kachel-link").textContent); }
    klein[0].scrollIntoView({block: "start"});`],
  // Dasselbe mit doppelter Schrift in den kleinen Kacheln: sie stehen wieder untereinander, wenn zwei nicht mehr passen; nichts ragt aus seiner Kachel
  ["start/kacheln-grosse-schrift", "start", `speicher.s(UEBERSICHT_SPEICHER, JSON.stringify({folge: ["woche", "urlaub", "krank", "gleitzeit", "freizeit"], aus: ["zutun", "jahreswechsel"]}));
    seitenCacheLeeren(); await zeigen(); await __ruhig();
    // nur die kleinen Kacheln doppelt (wie __schrift, aber ohne Leiste und Heute: die prüft die Kombination schrift200 selbst)
    // ohne die Verläufe: deren Achsentexte haben feste Pixel (gleitzeit_verlauf.css) und wachsen nur mit dem Zoom, dann mit dem ganzen Bild
    [...document.querySelectorAll("#inhalt .dash>.klein, #inhalt .dash>.klein :not(svg, svg *)")].map(e => [e, parseFloat(getComputedStyle(e).fontSize)]).forEach(([e, g]) => { e.style.fontSize = g * 2 + "px"; e.__gr = 1; });
    await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))); ${KACHEL_REIHEN}
    const klein = [...d.querySelectorAll(":scope>.klein")]; if (!klein.length) return "entfaellt";
    for (const k of klein) { const r = k.getBoundingClientRect();
      for (const t of k.querySelectorAll("b, small, .kachel-link")) if (t.getBoundingClientRect().right > r.right + 1 || t.scrollWidth > t.clientWidth + 1) throw new Error("Text ragt aus der Kachel: " + t.textContent.trim().slice(0, 30)); }
    const mw = ${KLEIN_MIN_EM} * parseFloat(getComputedStyle(klein[0]).fontSize), luecke = parseFloat(getComputedStyle(d).rowGap);
    if (2 * mw + luecke > d.clientWidth && reihen.some(r => r.filter(k => k.matches(".klein")).length > 1)) throw new Error("Kleine Kacheln passen nicht zu zweit, stehen aber nebeneinander");
    klein[0].scrollIntoView({block: "start"});`],
  // Band der laufenden Stempeluhr: nicht auf der Übersicht (Karte „Heute“ zeigt dasselbe), auf anderen Seiten schon
  ["start/stempel-ohne-band", "start", `${STEMPEL_START} await __ruhig(); const b = () => document.querySelector("#stempel-banner");
    if (b()?.checkVisibility()) throw new Error("Band auf der Übersicht sichtbar");
    location.hash = "#/woche"; await __ruhig(); if (!b()?.checkVisibility()) throw new Error("Band auf der Woche fehlt");
    location.hash = "#/start"; await __ruhig();`],
  ["start/zahl-am-symbol", "start", `${ZUTUN_ALS(ZUTUN_GEMISCHT.slice(1, 4))} const z = document.querySelector("#nav a[data-t=start] .zahl");
    if (!z || z.textContent !== "3") throw new Error("Zahl am Symbol fehlt oder falsch: " + (z?.textContent ?? "keine"));
    const r = z.getBoundingClientRect(), n = document.querySelector("#nav").getBoundingClientRect();
    if (!r.width || r.left < n.left || r.right > n.right || r.top < n.top || r.bottom > n.bottom) throw new Error("Zahl am Symbol abgeschnitten");`, {nur: "handy"}],
  // Klickbare Kachel (design.md 3.2, 3.13, F-KZ3): Fokus auf dem Link der ersten Kachel; der Ring sitzt an der Kachel, der Link selbst hat keinen eigenen Umriss
  ["start/kachel-fokus", "start", `const l = document.querySelector("#inhalt .kachel-link"); if (!l) throw new Error("Kachel mit Link fehlt"); l.focus(); await __ruhig();
    const k = l.closest(".kachel.klickbar"), s = getComputedStyle(k), sl = getComputedStyle(l);
    if (s.outlineStyle !== "solid" || parseFloat(s.outlineWidth) < 2) throw new Error("Fokus-Ring sitzt nicht an der Kachel (Umriss der Kachel: " + s.outlineStyle + " " + s.outlineWidth + ")");
    if (sl.outlineStyle === "solid" && parseFloat(sl.outlineWidth) > 0) throw new Error("Link zeigt neben dem Ring der Kachel einen eigenen Umriss");`, {fokus: true}],
  // Erklärung einer Kachel (F-KZ1, F-KZ3): Der Hilfe-Knopf liegt neben dem Link, ein Tipp öffnet das Erklär-Fenster und wechselt nicht die Seite.
  // Entfällt, solange keine klickbare Kachel eine Erklärung hat (Parameter erkl ist noch nicht eingebaut).
  ["start/kachel-hilfe", "start", `const b = document.querySelector("#inhalt .kachel.klickbar .hilfe-knopf"); if (!b) return "entfaellt"; const vorher = location.hash; b.click(); await __ruhig();
    if (!document.querySelector(":popover-open")) throw new Error("Erklärung der Kachel geht nicht auf");
    if (location.hash !== vorher) throw new Error("Hilfe-Knopf der Kachel wechselt die Seite (" + vorher + " → " + location.hash + ")");`, {fokus: true}],
  // Antippen (design.md 3.14): Die Maustaste liegt auf der ersten klickbaren Kachel (:active); das Bild zeigt den gedrückten Zustand
  ["start/kachel-gedrueckt", "start", `document.querySelector("#inhalt .kachel.klickbar").scrollIntoView({block: "center"});`, {druecke: "#inhalt .kachel.klickbar"}],
  // Alte Adressen (aufbau.md 2): je Zeile aus ALTE_ADRESSEN und für eine unbekannte Unterseite der Einstellungen landet die Adresse in einem Schritt am Ziel
  ["start/weiterleitungen", "start", `const falsch = [];
    for (const [alt, neu] of [...Object.entries(ALTE_ADRESSEN), ["einstellungen/xyz", "einstellungen"]]) {
      location.hash = "#/" + alt; await __ruhig(); if (location.hash !== "#/" + neu) falsch.push(alt + " → " + location.hash); }
    location.hash = "#/start"; await __ruhig();
    if (falsch.length) throw new Error("Weiterleitung falsch: " + falsch.join(", "));`],
  // Bilder fürs Wiki (23.11.2026): Zu tun mit neuer Version (Text wie kern/zutun.py _update) und mit „Später“ im Fokus (nichts geklickt)
  // Windows-App seit 06.12.2026: „Jetzt aktualisieren“ öffnet die Zip des neuesten Release, Text mit Hinweis wie update.HINWEIS (Tippfläche misst die Prüfung selbst)
  ["start/zutun-neue-version", "start", `${ZUTUN_ALS([{id: "update-da", stufe: "info", text: "Version 20261201.1200 ist erschienen. Du hast 20261118.1200. App beenden, die Zip in einen neuen Ordner entpacken und dort Zeiterfassung.exe starten. Deine Daten bleiben.", knopf: "Jetzt aktualisieren", ziel: WINDOWS_DATEI, version: "20261201.1200"}])}
    const jetzt = [...document.querySelectorAll("#zutun a")].find(e => e.textContent === "Jetzt aktualisieren");
    if (!jetzt || jetzt.getAttribute("href") !== "${WINDOWS_DATEI}") throw new Error("Zu tun ohne „Jetzt aktualisieren“ zur Zip");
    if (!document.querySelector('#zutun a[href$="/wiki/Neu-in-20261201.1200"]')) throw new Error("Zu tun ohne „Was ist neu?“ zur neuen Version");`],
  // Server (Docker) seit 06.12.2026: denselben Hinweis bekommen nur Admins, mit der Zip des Servers und dem Verweis auf die Anleitung (update.HINWEIS["server"])
  ["start/zutun-neue-version-server", "start", `${ZUTUN_ALS([{id: "update-da", stufe: "info", text: "Version 20261201.1200 ist erschienen. Du hast 20261118.1200. Vorher data/ und ablage/ sichern, dann app/ und anmeldedienst/ ersetzen. Anleitung im Wiki: „Server (Docker)“, Abschnitt „Neue Version installieren“.", knopf: "Jetzt aktualisieren", ziel: SERVER_DATEI, version: "20261201.1200"}])}
    const jetzt = [...document.querySelectorAll("#zutun a")].find(e => e.textContent === "Jetzt aktualisieren");
    if (!jetzt || jetzt.getAttribute("href") !== "${SERVER_DATEI}") throw new Error("Zu tun ohne „Jetzt aktualisieren“ zur Zip des Servers");`],
  ["start/zutun-anderes-geraet", "start", `${ZUTUN_ALS([{id: "update-anderes-geraet", stufe: "info", text: "Ein anderes Gerät nutzt schon Version 20261201.1200. Bitte auch hier aktualisieren.", knopf: "Aktualisieren", ziel: "#/hilfe", version: "20261201.1200"}])}
    if (!document.querySelector("#zutun")?.innerText.includes("Ein anderes Gerät nutzt schon")) throw new Error("Zu tun ohne Eintrag zur Version des anderen Geräts");`],
  // Prüfung A6 Runde 2: Android ohne „Unbekannte Apps installieren“: der Erlaubnis-Hinweis steht einmal, auch bei zwei Einträgen mit Version
  ["start/zutun-update-erlaubnis", "start", `PLATTFORM = "android"; window.ZeiterfassungHuelle = {updateErlaubt: () => false, updateErlaubnisOeffnen() {}}; ${ZUTUN_ALS([{id: "update-da", stufe: "info", text: "Version 20261201.1200 ist erschienen. Du hast 20261118.1200.", knopf: "Aktualisieren", ziel: "#/einstellungen/geraete", version: "20261201.1200"}, {id: "update-anderes-geraet", stufe: "info", text: "Ein anderes Gerät nutzt schon Version 20261201.1200. Bitte auch hier aktualisieren.", knopf: "Aktualisieren", ziel: "#/einstellungen/geraete", version: "20261201.1200"}])}
    if (document.querySelectorAll("#zutun [data-klick=updateErlaubnisOeffnen]").length !== 1) throw new Error("Knopf „Einstellung öffnen“ fehlt oder steht doppelt");`],
  ["start/zutun-spaeter-fokus", "start", `${ZUTUN_ALS(ZUTUN_GEMISCHT)} document.querySelector("#zutun .zt-gelb .zt-mehr>summary").click(); await __ruhig(); const k = document.querySelector("#zutun .zt-gelb [data-klick=zutunSpaeter]");
    if (!k || !k.closest("li").querySelector("[data-klick=zutunAus]")) throw new Error("Gelber Eintrag ohne „Später“ und „Nicht mehr zeigen“"); k.focus();`, {fokus: true}],
  // Tastatur: der erste Tab zeigt „Zum Inhalt springen“ oben links
  ["start/sprung-fokus", "start", `const s = document.querySelector("#sprung"); s.focus(); await __ruhig();
    if (!s.checkVisibility() || s.getBoundingClientRect().height < 1) throw new Error("„Zum Inhalt springen“ bei Fokus nicht sichtbar");`, {fokus: true, nur: "web"}],
  // Modul Stempeluhr aus (nur im Browser, die Demo sperrt Regel-Änderungen): in der Karte Heute bleibt „Heute eintragen“, kein „Kommen“
  ["start/stempel-modul-aus", "start", `KONFIG = {...KONFIG, module_aus: [...(KONFIG.module_aus || []), "stempel"]}; seitenCacheLeeren(); navAnpassen(); await zeigen(); await __ruhig();
    if (!document.querySelector("#inhalt [data-klick=heuteEintragen]") || document.querySelector("#inhalt .heute-karte [data-klick=stempelBlatt]")?.checkVisibility()) throw new Error("Ohne Stempeluhr: „Heute eintragen“ fehlt oder „Kommen“ steht noch da");`],
  // Windows-App beim ersten Start: Frage nach dem Browser (Antwort von GET /desktop/browser vorgetäuscht, nichts gewählt)
  ["start/browser-wahl", "start", `const echt = api; api = (m, p, b) => m === "GET" && p === "/desktop/browser" ? Promise.resolve({desktop: true, wahl: "", vorhanden: ["edge", "chrome", "firefox"]}) : echt(m, p, b);
    await zeigen(); await __ruhig();
    const k = [...document.querySelectorAll("#inhalt .card h2")].find(h => h.textContent === "Welchen Browser bevorzugst du?")?.closest(".card");
    if (!k || k.querySelectorAll("[data-klick=browserWaehlen]").length !== 4) throw new Error("Frage nach dem Browser fehlt");`],
  // Web-App in Safari am iPhone (nicht als App abgelegt): Band „Als App ablegen“ (darstellung.js heimBand)
  ["start/als-app-ablegen", "start", `PLATTFORM = "browser"; alsApp = () => false; Object.defineProperty(navigator, "userAgent", {get: () => "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X)", configurable: true});
    await zeigen(); await __ruhig();
    if (![...document.querySelectorAll(".demo-band")].some(b => b.innerText.includes("Als App ablegen"))) throw new Error("Band „Als App ablegen“ fehlt");`, {nur: "handy"}],
  ["start/menue", "start", `document.querySelector("#menue").click();`, {nur: "handy"}],
  // Hinter dem Anmeldedienst (18.11.2026): „Abmelden“ in der Leiste, in der Seitenleiste und im Menü; der Name kommt sonst im Kopf X-Zeiterfassung-Person
  ["start/abmelden", "start", `abmeldenKnopf("Anna%20Beispiel");`],
  ["start/abmelden-menue", "start", `abmeldenKnopf("Anna%20Beispiel"); document.querySelector("#menue").click();`, {nur: "handy"}],
  // Barrierefreiheit (22.11.2026): App beenden ist ein echter Knopf (Abmelden: start/abmelden-menue; beides zugleich gibt es nicht, Desktop hat keinen Anmeldedienst), „Schließen“ schließt das Menü und gibt den Fokus an „Menü“ zurück
  ["start/menue-schliessen", "start", `beendenKnopf(); const m = document.querySelector("#menue"); m.focus(); m.click(); await __ruhig();
    if (document.querySelector("#blatt-inh a[role=button], #seitennav a[role=button]")) throw new Error("Anker als Knopf: Enter und Leertaste gehen nicht");
    const zu = document.querySelector("#blatt-inh .knoepfe button[data-klick=blattZu]"); if (!zu) throw new Error("Menü ohne Schließen-Knopf");
    zu.click(); await __ruhig();
    if (document.querySelector("#blatt.auf") || document.activeElement !== m) throw new Error("Schließen lässt das Menü offen oder verliert den Fokus");
    document.querySelector("#menue").click();`, {nur: "handy"}],
  // Kommen-Blatt: eine Knopfreihe (Kommen, dann „Heute von Hand eintragen“), zentrierter Hinweis über die Klasse
  ["start/stempel-blatt", "start", `stempelBlatt(); await __ruhig(); const r = document.querySelectorAll("#blatt-inh .knoepfe");
    if (r.length !== 1 || [...r[0].children].map(b => b.id).join() !== "s-start,s-hand") throw new Error("Knöpfe nicht in einer Reihe: Kommen, von Hand");
    if (!document.querySelector("#blatt-inh .hinweis.mitte")) throw new Error("Hinweis nicht zentriert");`],
  ["start/stempel-fehler", "start", `stempelBlatt(); __f("#s-beginn", "25:99"); document.querySelector("#s-start").click();`],
  ["start/stempel-beginn-fokus", "start", `stempelBlatt(); document.querySelector("#s-beginn").focus();`, {fokus: true}],
  ["start/stempel-laeuft", "start", `stempelBlatt(); __f("#s-beginn", "08:00"); document.querySelector("#s-start").click();`],
];
export const DEMO_GEHEN = [
  // Auftrag 29.11. leiste: P3 „Gehen (10:30)“ nennt die Uhrzeit von jetzt (nicht den Beginn), der Name für den Screenreader „Gehen, jetzt 10:30, Stempeluhr öffnen“ (UX-Prüfung 05.12.2026: die Stempel-Taste bucht sofort und heißt anders); „Homeoffice seit“ bleibt in der Karte
  ["start/gehen-uhrzeit", "start", `${STEMPEL_START} await __ruhig(); const k = document.querySelector("#inhalt .heute-karte #hk-gehen"), jetzt = jetztZeit();
    if (k?.textContent !== "Gehen (" + jetzt + ")") throw new Error("Knopf Gehen: " + k?.textContent);
    if (k.getAttribute("aria-label") !== "Gehen, jetzt " + jetzt + ", Stempeluhr öffnen") throw new Error("Name des Knopfs: " + k.getAttribute("aria-label"));
    const fab = document.querySelector("#fab")?.getAttribute("aria-label"); if (fab === k.getAttribute("aria-label")) throw new Error("Stempel-Taste und Knopf der Karte heißen gleich: " + fab);
    if (!/Homeoffice seit 08:00/.test(document.querySelector("#inhalt .heute-karte").textContent.replace(/ /g, " "))) throw new Error("„Homeoffice seit 08:00“ fehlt in der Karte");`],
  // P16 neu (Entscheidung des Entwicklers 30.11.2026, vorher Kreis bzw. weiße Pille): aktiver Eintrag der Tableiste (Handy) und der Seitenleiste (Rechner)
  // als getönte Pille um Symbol und Text, beide in --acc-fg; kein Kreis, kein Fett. Jeder Eintrag der Tableiste einmal aktiv: kein Eintrag und nicht die
  // Stempel-Taste verrückt sich. Fokus-Ring am Eintrag. Kontrast von Schrift (4,5:1) und Symbol (3:1) auf der Pille in 6 Akzenten × 3 Hintergründen × Glas an/aus.
  ["start/leiste-aktiv-pille", "start", `await __ruhig(); const handy = document.body.dataset.design === "handy", wahl = handy ? "#nav a" : "#seitennav a";
    const F = designFarbe, ueber = (o, u) => [0, 1, 2].map(i => o[i] * o[3] + u[i] * (1 - o[3])).concat(1);
    const hell = c => { const g = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }; return 0.2126 * g(c[0]) + 0.7152 * g(c[1]) + 0.0722 * g(c[2]); };
    const kontrast = (a, b) => (Math.max(hell(a), hell(b)) + 0.05) / (Math.min(hell(a), hell(b)) + 0.05);
    const wert = css => { const i = document.createElement("i"); i.style.cssText = "position:absolute;visibility:hidden;color:" + css; document.body.append(i); const c = getComputedStyle(i).color; i.remove(); return c; };
    const grund = e => { const p = document.createElement("i"); p.style.cssText = "position:absolute;visibility:hidden;background-color:var(--bg-schlimm, var(--bg))"; document.body.append(p);
      let c = F(getComputedStyle(p).backgroundColor); p.remove(); c[3] = 1; const kette = []; for (let k = e; k; k = k.parentElement) kette.unshift(k);
      for (const k of kette) { const b = F(getComputedStyle(k).backgroundColor); if (b[3] > 0) c = ueber(b, c); } return c; };
    const pruefe = wo => { const a = document.querySelector(wahl + ".on"); if (!a) throw new Error("Kein aktiver Eintrag: " + wo);
      document.querySelectorAll(wahl + ", " + wahl + " svg").forEach(e => e.getAnimations().forEach(x => x.finish()));   // Übergang (bei reduzierter Bewegung .01 ms) steht im Prüf-Chrome sonst still
      const st = getComputedStyle(a), sv = getComputedStyle(a.querySelector("svg")), soll = wert("var(--acc-fg)");
      if (F(st.backgroundColor)[3] === 0) throw new Error("Aktiver Eintrag ohne Pille: " + wo);
      if (st.color !== soll || sv.color !== soll) throw new Error(\`Schrift \${st.color} / Symbol \${sv.color} nicht in --acc-fg \${soll}: \${wo}\`);
      if (handy && getComputedStyle(a, "::before").content !== "none") throw new Error("Kreis hinter dem Symbol noch da: " + wo);
      const g = grund(a), kt = kontrast(ueber(F(st.color), g), g), ks = kontrast(ueber(F(sv.color), g), g);
      const kp = kontrast(g, grund(a.parentElement));
      if (kp < (getComputedStyle(document.documentElement).colorScheme === "dark" ? ${PILLE_ABHEBUNG.dunkel} : ${PILLE_ABHEBUNG.hell})) throw new Error(\`Pille hebt sich nur \${kp.toFixed(2)}:1 von der Leiste ab: \${wo}\`);
      if (kt < 4.5 || ks < 3) throw new Error(\`Kontrast auf der Pille \${kt.toFixed(2)} (Schrift) / \${ks.toFixed(2)} (Symbol): \${wo}\`); return a; };
    const a = pruefe("Ausgang"), andere = [...document.querySelectorAll(wahl)].find(x => x !== a && x.offsetParent);
    if (getComputedStyle(a).fontWeight !== getComputedStyle(andere).fontWeight) throw new Error("Aktiver Eintrag fett: Text wird breiter");
    const b = a.getBoundingClientRect(); if (b.height < 44 || b.width < 44) throw new Error(\`Tippfläche unter 44 px: \${b.width} × \${b.height}\`);
    const lage = () => [...document.querySelectorAll(handy ? "#nav a, #nav .fab" : "#seitennav a")].map(e => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.width, r.height].map(Math.round).join(","); }).join(" ");
    const vorher = lage();
    if (handy) { for (const t of ["zeit", "homeoffice", "abwesenheit", "start"]) { const l = document.querySelector(\`#nav a[data-t=\${t}]\`); if (!l?.offsetParent) continue;
      l.click(); await __ruhig(); if (!l.matches(".on")) throw new Error("Eintrag nicht aktiv nach Klick: " + t); pruefe(t);
      if (lage() !== vorher) throw new Error(\`Tableiste springt beim Wechsel auf \${t}: \${vorher} -> \${lage()}\`); } }
    const alt = {a: speicher.l("ho_akzent", "blau"), h: speicher.l("ho_hintergrund", HINTERGRUND_VORGABE), g: speicher.l("ho_glas", "an")};
    try { for (const g of ["an", "aus"]) for (const h of ["verlauf", "aurora", "uni"]) for (const f of ${JSON.stringify(AKZENT_FARBEN)}) {
      speicher.s("ho_glas", g); speicher.s("ho_hintergrund", h); speicher.s("ho_akzent", f); darstellung(); await __ruhig(); pruefe(\`\${f}, \${h}, Glas \${g}\`); } }
    finally { speicher.s("ho_akzent", alt.a); speicher.s("ho_hintergrund", alt.h); speicher.s("ho_glas", alt.g); darstellung(); await __ruhig(); }
    const f = document.querySelector(wahl + ".on"); f.focus({focusVisible: true}); await __ruhig();
    if (f.matches(":focus-visible") && getComputedStyle(f).outlineStyle !== "solid") throw new Error("Kein Fokus-Ring am aktiven Eintrag"); f.blur();`],
  // Auftrag 29.11. leiste: P17/P18 Reihenfolge der Symbole Hilfe, Suche, Sync, Hell/Dunkel, Heute (am Handy danach das Menü); „Heute“ öffnet die Seite Tag mit heute
  ["start/kopfleiste-reihenfolge", "start", `document.querySelector("#sync-symbol").hidden = document.querySelector("#titel-hilfe").hidden = false; await __ruhig();
    const soll = ["titel-hilfe", "suche-knopf", "sync-symbol", "farb-knopf", "zu-heute", "menue"], handy = document.body.dataset.design === "handy";
    const ist = [...(handy ? document.querySelectorAll(".kopfleiste > button") : document.querySelectorAll("#schnell > button"))].filter(e => e.offsetWidth && soll.includes(e.id))
      .sort((x, y) => x.getBoundingClientRect().left - y.getBoundingClientRect().left).map(e => e.id);
    if (ist.join() !== soll.filter(i => ist.includes(i)).join() || ist.length < (handy ? 6 : 5)) throw new Error("Reihenfolge: " + ist.join(", "));
    const h = document.querySelector("#zu-heute"); if (h.getAttribute("aria-label") !== "Zum heutigen Tag" || h.title !== "Heute") throw new Error("Name von Heute: " + h.getAttribute("aria-label"));
    h.click(); await __ruhig(); if (location.hash !== "#/tag/" + zeitHeuteIso()) throw new Error("Heute öffnet nicht den Tag: " + location.hash);
    if (seitenName() !== "tag" || zeitDatum !== zeitHeuteIso()) throw new Error("Seite Tag zeigt nicht heute: " + seitenName() + " " + zeitDatum);
    location.hash = "#/start"; await __ruhig();`],
  // UX-Prüfung 05.12.2026 Punkt 12: feste Plätze der Kopf-Symbole. Auf einer Unterseite mit Zurück-Pfeil und auf der Hilfe stehen Lupe, Sync,
  // Hell/Dunkel, Heute und Menü an derselben Stelle wie auf der Übersicht (nichts fällt weg); auf der Hilfe bleibt der Platz des „?“ leer
  ["start/kopfleiste-feste-plaetze", "start", `const ids = ["titel-hilfe", "suche-knopf", "sync-symbol", "farb-knopf", "zu-heute", "menue"];
    const lage = () => Object.fromEntries(ids.map(i => [i, document.getElementById(i)]).filter(([, e]) => e.offsetWidth).map(([i, e]) => [i, Math.round(e.getBoundingClientRect().left)]));
    const start = lage(); if (!start["suche-knopf"]) throw new Error("Lupe fehlt auf der Übersicht");
    try { for (const ziel of ["#/einstellungen/aussehen", "#/hilfe"]) { location.hash = ziel; await __ruhig(); const hier = lage();
      for (const [i, x] of Object.entries(start)) if (hier[i] !== x && !(i === "titel-hilfe" && ziel === "#/hilfe")) throw new Error(\`\${i} auf \${ziel} bei \${hier[i]} statt \${x}\`);
      if (ziel === "#/hilfe" && getComputedStyle(document.getElementById("titel-hilfe")).visibility !== "hidden") throw new Error("Platz des „?“ auf der Hilfe nicht frei"); } }
    finally { location.hash = "#/start"; await __ruhig(); }`],
  ["start/stempel-gehen-blatt", "start", `${STEMPEL_START} stempelBlatt();`],
  ["start/stempel-gehen-fehler", "start", `${STEMPEL_START} stempelBlatt(); __f("#s-ende", "07:00"); __f("#s-pause", "99:99"); document.querySelector("#s-stop").click();`],
  // Gehen mit gültigem Ende bucht Zeit: Beleg, dass danach der volle Reset läuft (STEMPEL_AUS stellt nur Kommen und Verwerfen wieder her)
  ["start/stempel-gehen-ok", "start", `${STEMPEL_START} stempelBlatt(); __f("#s-ende", "10:00"); document.querySelector("#s-stop").click();`],
  ["start/frage-verwerfen", "start", `stempelBlatt(); if (!document.querySelector("#s-weg")) { __f("#s-beginn", "08:00"); document.querySelector("#s-start").click(); await __ruhig(); stempelBlatt(); } document.querySelector("#s-weg").click(); await __ruhig();`, {fokus: true}],   // eigene Rückfrage (statt confirm), Fokus auf „Abbrechen“; startet die Uhr selbst
  // Auftrag 05.12.2026: „Laufende Zeit verwerfen“ steht als Textknopf unter der Reihe; die Rückfrage legt den zerstörenden Knopf nicht dorthin, wo der Tipp
  // eben lag, der sichere Knopf („Zurück“) hat den Fokus und steht unten am Daumen; ein Tipp gleich nach dem Öffnen bleibt ohne Wirkung
  ["start/frage-verwerfen-daumen", "start", `${STEMPEL_START} stempelBlatt(); await __ruhig(); const weg = document.querySelector("#s-weg");
    if (!weg || weg.closest(".knoepfe") || weg.getBoundingClientRect().height < 44) throw new Error("„Laufende Zeit verwerfen“ in der Reihe der Hauptknöpfe oder unter 44 px");
    const w = weg.getBoundingClientRect(); weg.click();
    document.querySelector("#blatt.auf #frage-ja").dispatchEvent(new MouseEvent("click", {bubbles: true, detail: 1}));   // Doppeltipp gleich nach dem Öffnen (die Rückfrage steht synchron)
    if (!document.querySelector("#blatt.auf #frage-ja")) throw new Error("Doppeltipp hat verworfen");
    await __ruhig();
    const ja = document.querySelector("#blatt.auf #frage-ja"), nein = document.querySelector("#frage-nein");
    if (ja?.textContent !== "Laufende Zeit verwerfen" || nein?.textContent !== "Zurück") throw new Error("Knöpfe ohne Gegenstand: " + ja?.textContent + " / " + nein?.textContent);
    if (document.activeElement !== nein) throw new Error("Fokus nicht auf dem sicheren Knopf");
    const j = ja.getBoundingClientRect(), n = nein.getBoundingClientRect();
    if (j.left < w.right && w.left < j.right && j.top < w.bottom && w.top < j.bottom) throw new Error("zerstörender Knopf liegt, wo eben getippt wurde");
    if (n.top < j.bottom || n.height < 44 || j.height < 44) throw new Error("sicherer Knopf nicht unten oder unter 44 px");`, {nur: "handy", fokus: true}],
  ["start/stempel-verworfen", "start", `${STEMPEL_START} stempelBlatt(); document.querySelector("#s-weg").click(); await __ruhig(); document.querySelector("#frage-ja").click();`],
  // Auftrag 05.12.2026: nach dem Verwerfen steht die Rückgängig-Leiste; „Rückgängig“ lässt die Uhr mit demselben Beginn weiterlaufen
  ["start/stempel-verworfen-rueckgaengig", "start", `${STEMPEL_START} stempelBlatt(); document.querySelector("#s-weg").click(); await __ruhig(); document.querySelector("#frage-ja").click(); await __ruhig();
    const knopf = document.querySelector('#rueck:not([hidden]) [data-klick="rueckgaengig"]');
    if (!knopf) throw new Error("keine Rückgängig-Leiste nach dem Verwerfen"); knopf.click(); await __ruhig();
    if (!stempelDaten?.laeuft) throw new Error("Rückgängig hat die Uhr nicht wieder gestartet");`],
  // Screenreader-Durchgang 05.12.2026: Gehen per Tastatur über den Knopf der Karte Heute; die Ansage (pruef_vorlesen.mjs) zeigt, wo der Fokus danach steht
  ["start/stempel-gehen-fokus", "start", `${STEMPEL_START} await __ruhig(); const k = document.querySelector("#hk-gehen"); if (!k) throw new Error("Knopf Gehen fehlt");
    k.focus(); k.click(); await __ruhig(); __f("#s-ende", "10:00"); document.querySelector("#s-stop").click(); await __ruhig();
    if (document.querySelector("#blatt.auf")) throw new Error("Gehen schließt das Blatt nicht");`, {nurVorlesen: true}],
  // Seitenwechsel über die Navigation ohne Neuladen: Fokus auf der Überschrift der neuen Seite (#titel), damit der Screenreader den Wechsel ansagt
  ["start/aus-navigation", "start", `location.hash = "#/einstellungen"; await __ruhig();
    const a = [...document.querySelectorAll("#nav a[data-t=start], #seitennav a[data-t=start]")].find(e => e.offsetParent); if (!a) throw new Error("Link Übersicht fehlt");
    a.focus(); a.click(); await __ruhig(); if (location.hash !== "#/start") throw new Error("Adresse " + location.hash);
    if (document.activeElement !== document.querySelector("#titel")) throw new Error("Fokus nach dem Seitenwechsel nicht auf der Überschrift: " + (document.activeElement?.id || document.activeElement?.tagName));`, {nurVorlesen: true}],
  // Laufende Uhr auf der Übersicht (Entscheidung des Entwicklers 24.11.2026, ersetzt den Satz zum Wochensoll): Karte Heute mit Ort, Beginn und „Läuft seit“,
  // Knöpfe „Gehen (10:30)“ (Uhrzeit von jetzt, seit 29.11.2026), „Pause“ (UX-Prüfung 05.12.2026) und „Beginn korrigieren“ (am Handy 44 px); Kachel Heute mit gearbeitet, Tagessoll und Satz des Kerns; nirgends ein Satz zum Wochensoll
  ["start/heute-laeuft", "start", `${STEMPEL_START} await __ruhig(); ${KACHEL_TITEL} const k = document.querySelector("#inhalt .heute-karte");
    if (!/seit 08:00\\sUhr/.test(k.textContent) || !k.querySelector("#hk-lauf")) throw new Error("Karte Heute ohne Beginn oder „Läuft seit“");   // Zahl und Einheit sind fest verbunden (geschütztes Leerzeichen)
    const knopf = t => [...k.querySelectorAll("button")].find(b => b.textContent === t);
    for (const t of ["Gehen (" + jetztZeit() + ")", "Pause", "Beginn korrigieren", "Heute eintragen"]) if (!knopf(t) || (document.body.dataset.design === "handy" && knopf(t).offsetHeight < 44)) throw new Error("Knopf fehlt oder am Handy unter 44 px: " + t);
    if (document.querySelector("#fab")?.getAttribute("aria-label") !== "Gehen jetzt buchen, " + jetztZeit() && document.body.dataset.design === "handy") throw new Error("Name der Stempel-Taste: " + document.querySelector("#fab")?.getAttribute("aria-label"));
    const h = kachel("Heute"); if (!h || !h.querySelector("#gz-tag")) throw new Error("Kachel Heute ohne gearbeitete Zeit");
    if (document.querySelector("#inhalt").textContent.includes("Wochensoll")) throw new Error("Satz zum Wochensoll steht noch da");`],
  // Beginn korrigieren aus der Karte Heute: Blatt nur mit der Uhrzeit, vorbelegt mit dem Beginn, Fokus im Blatt
  ["start/beginn-korrigieren", "start", `${STEMPEL_START} await __ruhig(); document.querySelector("#inhalt .heute-karte [data-klick=beginnKorrigieren]").click(); await __ruhig();
    const f = document.querySelector("#blatt.auf #bk-beginn"); if (!f || f.value !== "08:00") throw new Error("Blatt Beginn korrigieren fehlt oder nicht vorbelegt");
    if (document.querySelectorAll("#blatt-inh input").length !== 1) throw new Error("Blatt fragt mehr als die Uhrzeit");
    if (!document.querySelector("#blatt-inh").contains(document.activeElement)) throw new Error("Fokus nicht im Blatt");`, {fokus: true}],
  // Fehler beim Korrigieren (Beginn in der Zukunft): Meldung im Blatt, die Eingabe bleibt
  ["start/beginn-korrigieren-fehler", "start", `${STEMPEL_START} await __ruhig(); beginnKorrigieren(); await __ruhig(); __f("#bk-beginn", "23:59"); document.querySelector("#bk-ok").click(); await __ruhig();
    if (!document.querySelector("#blatt.auf #s-fehler [role=alert]")) throw new Error("Fehler steht nicht im Blatt");
    if (document.querySelector("#bk-beginn").value !== "23:59") throw new Error("Eingabe nach dem Fehler weg");`],
  // Korrigiert: Rückgängig-Leiste mit dem neuen Beginn, Karte Heute nach dem Neuzeichnen mit 07:30 (echter Dienst, Uhr der Leiste angehalten;
  // vorher vorgetäuscht: dann holte das Neuzeichnen den alten Beginn und Karte und Leiste widersprachen sich, Prüfbefund 24.11.2026)
  ["start/beginn-korrigiert", "start", `${STEMPEL_START} await __ruhig();
    rueckWarten = () => {}; beginnKorrigieren(); await __ruhig(); __f("#bk-beginn", "07:30"); document.querySelector("#bk-ok").click(); await __ruhig(); await zeigen(); await __ruhig();
    const r = document.querySelector("#rueck:not([hidden])");
    if (!r || !/Beginn auf 07:30\\sUhr geändert\\./.test(r.innerText) || !r.querySelector("button")) throw new Error("Rückgängig-Leiste nach dem Korrigieren fehlt");
    if (document.querySelector("#blatt.auf")) throw new Error("Blatt bleibt nach dem Korrigieren offen");
    if (!/seit\\s07:30/.test(document.querySelector("#inhalt .heute-karte")?.innerText)) throw new Error("Karte Heute zeigt nicht den neuen Beginn");`],
  // Band der laufenden Uhr (andere Seiten): zwei echte Knöpfe mit Namen und 44 px; Ort und Zeit öffnen „Beginn korrigieren“, „Gehen ›“ das Blatt der Uhr
  ["start/band-geteilt", "start", `${STEMPEL_START} location.hash = "#/woche"; await __ruhig();
    const k = [...document.querySelectorAll("#stempel-banner > button")];
    if (k.length !== 2 || k.some(b => b.offsetHeight < 44 || !b.getAttribute("aria-label"))) throw new Error("Band ohne zwei Knöpfe mit Namen und 44 px");
    k[0].click(); await __ruhig(); if (!document.querySelector("#blatt.auf #bk-beginn")) throw new Error("Ort und Zeit öffnen nicht „Beginn korrigieren“");
    blattZu(); await __ruhig(); k[1].click(); await __ruhig(); if (!document.querySelector("#blatt.auf #s-stop")) throw new Error("„Gehen ›“ öffnet nicht das Blatt der Uhr");
    blattZu(); location.hash = "#/start"; await __ruhig();`],
];
export const DEMO_PAUSE = [
  // Pause und Weiter (Auftrag vom 25.11.2026): nach „Pause“ heißt der Knopf der Karte Heute „Weiter“; Weiter öffnet die Ortswahl, vorbelegt mit dem Ort vor der Pause
  ["start/stempel-pause", "start", `pauseGemerkt = () => ({datum: zeitHeuteIso(), seit: "10:30", art: "dst"}); stempelDaten = {laeuft: false, heute: {ho: "", dst: "04:00"}, t0: Date.now()}; await zeigen(); await __ruhig();
    const k = [...document.querySelectorAll("#inhalt .heute-karte button")].find(b => b.textContent === "Weiter");
    if (!k || (document.body.dataset.design === "handy" && k.offsetHeight < 44)) throw new Error("Knopf „Weiter“ fehlt oder am Handy unter 44 px");
    k.click(); await __ruhig();
    if (!document.querySelector("#blatt.auf #w-ok") || document.querySelector("#w-art button.on")?.dataset.v !== "dst") throw new Error("Weiter ohne Ortswahl oder nicht mit Büro vorbelegt");`],
  // Pause ohne Weiter von gestern: beim Start einmal der Hinweis mit Sprung zur Seite Tag und „Nicht mehr zeigen“ (in der Demo sonst nie, darum DEMO vorgetäuscht)
  ["start/pause-offen", "start", `pauseGemerkt = () => ({datum: "2026-11-17", seit: "12:15", art: "ho"}); stempelDaten = {laeuft: false, heute: {}, t0: Date.now()}; DEMO = {...DEMO, aktiv: false};
    await pauseOffenPruefen(); await __ruhig();
    const a = document.querySelector("#blatt.auf #po-tag");
    if (!a || a.getAttribute("href") !== "#/tag/2026-11-17" || !document.querySelector("#pause-offen")?.textContent.includes("12:15")) throw new Error("Hinweis Pause ohne Weiter fehlt");`],
  // Knopf „Pause“ im Blatt der laufenden Uhr (bucht Gehen; das Blatt wird hier nur gezeigt)
  ["start/stempel-pause-knopf", "start", `stempelDaten = {laeuft: true, art: "ho", start: "2026-11-18T08:00:00", start_text: "08:00", start_datum: zeitHeuteIso(), sekunden: 3600, heute: {}, live: [[0, 0, 1]], t0: Date.now()};
    stempelAnzeige(); stempelBlatt(); await __ruhig();
    const p = document.querySelector("#blatt.auf #s-pausieren"); if (!p || (document.body.dataset.design === "handy" && p.offsetHeight < 44)) throw new Error("Knopf „Pause“ fehlt oder am Handy unter 44 px");`],
  // ---- Debugging 29.11. einhaendig: Stempel-Taste in der Pause und Tastenkürzel K, G, P, ? (ein echtes keydown, wie die Tastatur es schickt)
  // Stempel-Taste unten (Daumenbereich) nach einer Pause von heute: „Weiter“ mit dem Ort vor der Pause, nicht ein neues Kommen
  ["start/pause-stempeltaste", "start", `pauseGemerkt = () => ({datum: zeitHeuteIso(), seit: "10:30", art: "dst"}); stempelDaten = {laeuft: false, heute: {ho: "", dst: "02:00"}, t0: Date.now()}; stempelAnzeige(); await __ruhig();
    const f = document.querySelector("#fab"); if (f.getAttribute("aria-label") !== "Weiter (Kommen buchen)") throw new Error("Stempel-Taste heißt in der Pause nicht „Weiter“: " + f.getAttribute("aria-label"));
    if (f.getBoundingClientRect().top < innerHeight / 2 || f.offsetHeight < 44 || f.offsetWidth < 44) throw new Error("Stempel-Taste nicht im Daumenbereich oder unter 44 px");
    f.click(); await __ruhig();
    if (!document.querySelector("#blatt.auf #w-ok") || document.querySelector("#w-art button.on")?.dataset.v !== "dst") throw new Error("Stempel-Taste öffnet in der Pause nicht Weiter mit Büro");`, {nur: "handy"}],
  // P bei laufender Uhr: das Blatt der Stempeluhr öffnet, der Fokus steht auf „Pause“; gebucht wird nichts (erst Enter oder Klick im Blatt)
  ["start/kuerzel-pause", "start", `stempelDaten = {laeuft: true, art: "ho", start: "2026-11-18T08:00:00", start_text: "08:00", start_datum: zeitHeuteIso(), sekunden: 3600, heute: {}, live: [[0, 0, 1]], t0: Date.now()};
    stempelAnzeige(); await __ruhig(); const echt = api; let gebucht = false; api = async (m, p, b) => { if (m === "POST") gebucht = true; return echt(m, p, b); };
    document.activeElement?.blur(); document.dispatchEvent(new KeyboardEvent("keydown", {key: "p", bubbles: true, cancelable: true})); await __ruhig();
    if (document.activeElement !== document.querySelector("#blatt.auf #s-pausieren")) throw new Error("P: Fokus nicht auf „Pause“ im Blatt der Stempeluhr");
    api = echt; if (gebucht) throw new Error("P hat ohne Bestätigung gebucht");`, {nur: "web"}],
  // ? zeigt die Übersicht der Kürzel; vorher: abgeschaltet tut K nichts
  ["start/kuerzel-uebersicht", "start", `await __ruhig(); document.activeElement?.blur(); speicher.s(KUERZEL, KUERZEL_AUS);
    document.dispatchEvent(new KeyboardEvent("keydown", {key: "k", bubbles: true, cancelable: true})); await __ruhig();
    if (document.querySelector("#blatt.auf")) throw new Error("K wirkt trotz abgeschalteter Tastenkürzel");
    speicher.s(KUERZEL, KUERZEL_AN); document.dispatchEvent(new KeyboardEvent("keydown", {key: "?", shiftKey: true, bubbles: true, cancelable: true})); await __ruhig();
    const b = document.querySelector("#blatt.auf #blatt-inh"); if (b?.querySelector("h3")?.textContent !== "Tastenkürzel") throw new Error("? zeigt die Übersicht der Tastenkürzel nicht");
    const z = [...b.querySelectorAll(".zeile b")].map(x => x.textContent).join(" "); if (z !== "K G P N T Esc Strg+Z ?") throw new Error("Kürzel der Übersicht: " + z);`, {nur: "web"}],
];
export const DEMO_PLUS = [
  // Plus-Taste bucht bei laufender Uhr mit einem Tipp aus, Meldung oben (Wunsch vom 18.11.2026)
  ["start/kommen-blatt", "start", `document.querySelector("#fab").click();`, {nur: "handy"}],
  ["start/stempel-stopp-symbol", "start", `stempelDaten = {laeuft: true, art: "ho", start_text: "08:00", start_datum: iso(heute.getFullYear(), heute.getMonth() + 1, heute.getDate()), sekunden: 3600, heute: {}, t0: Date.now()}; stempelAnzeige();`, {nur: "handy"}],
  ["start/stempel-ausgebucht", "start", `const h = iso(heute.getFullYear(), heute.getMonth() + 1, heute.getDate());     // nur angezeigt: das Ausbuchen selbst wird hier nicht an den Dienst geschickt, die Daten bleiben unverändert
    const echt = api; api = async (m, p, b) => p === "/stempel" && b?.aktion === "stop" ? {laeuft: false, heute: {ho: "02:00", dst: ""}, gebucht: "02:00", pause_min: 30, ende: h + "T10:30:00"} : echt(m, p, b);
    stempelDaten = {laeuft: true, art: "ho", start_text: "08:00", start_datum: h, sekunden: 9000, heute: {}, t0: Date.now()}; stempelAnzeige();
    document.querySelector("#fab").click(); await __ruhig(); toast(document.querySelector("#toast").textContent, 600000, true);   // Meldung fürs Bild stehen lassen (blendet sonst nach Sekunden aus)`,
    {nur: "handy"}],
  // Gehen bietet Rückgängig an (Übergabe UI-Zeit 10.5): Leiste mit Text und Knopf statt der Meldung oben; Antwort vorgetäuscht, Uhr der Leiste angehalten
  // Echter Dienst (Uhr seit 08:00, fester Zeitpunkt): Meldung, Karte und Kacheln rechnen mit denselben Zahlen (vorher vorgetäuscht „08:12 Std.“ für
  // 08:00 bis 10:30, die Kachel zeigte 00:00, Prüfbefund 24.11.2026)
  ["start/gehen-rueckgaengig", "start", `${STEMPEL_START} await __ruhig();
    rueckWarten = () => {}; await schnellGehen(); await zeigen(); await __ruhig();   // Bild erst nach dem Neuzeichnen: Karte „Heute“ und Leiste passen zusammen
    if (!document.querySelector(".heute-karte")?.innerText.includes("Heute eingetragen")) throw new Error("Karte Heute zeigt nicht den Stand nach dem Gehen");
    const r = document.querySelector("#rueck:not([hidden])");   // Meldung „Gehen um 16:05 Uhr gebucht · 08:05 Std.“ wie nach Kommen (Debugging 29.11. oberflaeche2)
    if (!r || !/^Gehen um\\s\\d\\d:\\d\\d\\sUhr gebucht · \\d\\d:\\d\\d\\sStd\\./.test(r.innerText) || !r.querySelector("button")) throw new Error("Rückgängig-Leiste nach Gehen fehlt");
    if (document.querySelector("#toast.an")) throw new Error("Meldung und Rückgängig-Leiste zugleich");`],
  // Kommen bietet Rückgängig an (Wunsch vom 22.11.2026), wie Gehen: Uhr der Leiste angehalten
  ["start/kommen-rueckgaengig", "start", `rueckWarten = () => {};   // echter Dienst: nach dem Neuzeichnen zeigt die Karte Heute die laufende Uhr (vorgetäuscht blieb sie bei „Noch nichts eingetragen“)
    await kommenMit("ho"); await __ruhig(); await zeigen(); await __ruhig();
    if (!/seit\\s\\d\\d:\\d\\d/.test(document.querySelector("#inhalt .heute-karte")?.innerText)) throw new Error("Karte Heute zeigt die laufende Uhr nicht");
    const r = document.querySelector("#rueck:not([hidden])");
    if (!r || !r.innerText.includes("Kommen um") || !r.querySelector("button")) throw new Error("Rückgängig-Leiste nach Kommen fehlt");
    if (document.querySelector("#toast.an")) throw new Error("Meldung und Rückgängig-Leiste zugleich");`],
  // Debugging 29.11. pdfbericht: Uhr seit heute 12:00 läuft nach dem Ende der Regelarbeitszeit (20:02): Rückfrage mit Satz zur Kappzeit.
  // Die feste Uhr der Prüfung (18.11.2026) liegt vor KAPPZEIT_AB, dort fragt die App gewollt nicht; darum hier Montag 30.11.2026, 20:02.
  // live wie GET /api/stempel: 30 Minuten Pause nach 6:00, ab 20:00 (Minute 480) zählt nichts mehr; „Gehen um“ darum 20:00
  ["start/gehen-vergessen-abend", "start", `const fest = new Date(2026, 10, 30, 20, 2).getTime(), D = Date;
    window.Date = class extends D { constructor(...a) { a.length ? super(...a) : super(fest); } static now() { return fest; } };
    const t = iso(2026, 11, 30);
    // UX-Prüfung 05.12.2026, Punkt 4: Kommen erst nach dem Ende der Regelarbeitszeit fragt nicht „Gehen vergessen?“
    stempelDaten = {laeuft: true, art: "dst", start: t + "T20:01:00", start_text: "20:01", start_datum: t, sekunden: 60, heute: {}, t0: Date.now()};
    if (nachRegelzeit() || gehenVergessen()) throw new Error("Gehen vergessen? nach Kommen um 20:01");
    stempelDaten = {laeuft: true, art: "dst", start: t + "T12:00:00", start_text: "12:00", start_datum: t, sekunden: 8 * 3600 + 120, heute: {}, t0: Date.now(),
      live: [[0, 0, 1], [360, 360, 0], [390, 360, 1], [480, 450, 0]]}; stempelAnzeige();
    if (!nachRegelzeit()) throw new Error("Uhr nach 20:00 nicht erkannt");
    gehenVergessenBlatt(480); await __ruhig();
    if (!document.querySelector("#blatt-inh").innerText.includes("Ende der Regelarbeitszeit")) throw new Error("Satz zur Regelarbeitszeit fehlt");
    if (document.querySelector("#gv-ende").value !== "20:00") throw new Error("Gehen um nicht auf das Ende der Regelarbeitszeit vorbelegt");`, {fokus: true}],
  // Gehen vergessen (Wunsch vom 22.11.2026): eigenes Blatt mit Beginn vom Vortag, „Gehen um“ vorbelegt (07:30 + 8:00 Soll + 0:30 Pause), Fokus im Blatt.
  // live wie GET /api/stempel für diesen Beginn (Regeln ab Werk: 30 Minuten Pause nach 6:00, Tagesgrenze 10:00 netto); ohne live bleibt das Feld leer
  ["start/gehen-vergessen", "start", `const g = new Date(heute); g.setDate(g.getDate() - 1); const t = iso(g.getFullYear(), g.getMonth() + 1, g.getDate());
    stempelDaten = {laeuft: true, art: "ho", start: t + "T07:30:00", start_text: "07:30", start_datum: t, sekunden: 90000, heute: {}, t0: Date.now(),
      live: [[0, 0, 1], [360, 360, 0], [390, 360, 1], [630, 600, 0]]}; stempelAnzeige();
    gehenVergessenBlatt(480); await __ruhig();
    if (document.querySelector("#gv-ende").value !== "16:00") throw new Error("Gehen um nicht vorbelegt");
    if (!document.querySelector("#blatt-inh").contains(document.activeElement)) throw new Error("Fokus nicht im Blatt");
    const r = document.querySelectorAll("#blatt-inh .knoepfe"); if (r.length !== 1 || [...r[0].children].map(b => b.id).join() !== "gv-buchen,gv-mehr,gv-spaeter") throw new Error("Knöpfe nicht in einer Reihe: buchen, mehr, später");`, {fokus: true}],
  // Kachel und Karte Heute an einem Gleittag (Antwort vorgetäuscht): die Art groß statt „Noch nichts eingetragen“
  ["start/gleittag-heute", "start", `${HEUTE_ALS({art: "gleittag", ist_min: 0, ist_soll_min: 0, arbeit_min: 0, ho: "", dst: ""}, {satz: ""})}
    if (kachel("Heute")?.querySelector("b")?.textContent !== "Gleittag") throw new Error("Kachel Heute nennt den Gleittag nicht");
    // Befund 150: die Art steht nur einmal (in der Kachel), die Karte sagt „Heute abwesend“
    const karte = document.querySelector("#inhalt .heute-karte").innerText;
    if (karte.includes("Gleittag") || !karte.includes("Heute abwesend")) throw new Error("Karte Heute nennt den Gleittag noch einmal");
    // Debugging 29.11. anzeige: die Knöpfe stehen direkt unter dem Text, die Karte wird nicht auf die Höhe der Gleitzeit-Kachel gestreckt
    const kn = document.querySelector("#inhalt .heute-karte .knoepfe"), luecke = kn.getBoundingClientRect().top - kn.previousElementSibling.getBoundingClientRect().bottom;
    if (luecke > 24) throw new Error("Leerraum über den Knöpfen der Karte Heute: " + Math.round(luecke) + " px");`],
  // Wochenende mit Arbeit (Antwort vorgetäuscht): gearbeitet groß, „Kein Arbeitstag · zählt zum Freizeitkonto“, kein Saldo und kein Satz zum Tagessoll
  // Die Karte Heute liest die Zeit von GET /stempel: auch dort die 02:30 (sonst „Noch nichts eingetragen“ neben 02:30 in der Kachel, Prüfbefund 24.11.2026)
  ["start/wochenende-arbeit", "start", `const echtStempel = api; api = async (m, p, b) => m === "GET" && p === "/stempel" ? {...await echtStempel(m, p, b), heute: {ho: "02:30", dst: ""}} : echtStempel(m, p, b);
    ${HEUTE_ALS({soll_min: 0, arbeit_min: 0, saldo_min: 0, ist_min: 150, ist_soll_min: 150, art: "", frei: true}, {satz: "", freizeit: true})}
    if (!document.querySelector("#inhalt .heute-karte")?.innerText.includes("Heute eingetragen")) throw new Error("Karte Heute passt nicht zur Kachel");
    const h = kachel("Heute"); if (!h?.querySelector("#gz-tag")) throw new Error("Kachel Heute ohne gearbeitete Zeit");
    if (!h.innerText.includes(modulAn("freizeit") ? "Kein Arbeitstag · zählt zum Freizeitkonto" : "Kein Arbeitstag")) throw new Error("Hinweis Kein Arbeitstag fehlt");
    if (/Saldo heute|Tagessoll/.test(h.innerText)) throw new Error("Saldo oder Tagessoll am freien Tag");`],
  // Modul Gleitzeit aus (nur im Browser, die Demo sperrt Regel-Änderungen): Heute und Diese Woche ohne Saldo und ohne Verlauf
  ["start/gleitzeit-aus", "start", `KONFIG = {...KONFIG, module_aus: [...(KONFIG.module_aus || []), "gleitzeit"]}; seitenCacheLeeren(); navAnpassen(); await zeigen(); await __ruhig(); ${KACHEL_TITEL}
    for (const t of ["Heute", "Diese Woche"]) { const k = kachel(t); if (!k) throw new Error("Kachel fehlt: " + t);
      if (k.innerText.includes("Saldo") || k.querySelector(".mv")) throw new Error("Saldo oder Verlauf ohne Modul Gleitzeit: " + t); }
    // ohne Gleitzeit hat die Heute-Karte ab 900 px keinen Partner: ganze Breite, Heute | Diese Woche bleiben ein Paar (Prüfbefund 24.11.2026)
    const d = document.querySelector("#inhalt .dash"), hk = d.querySelector(".heute-karte");
    if (d.clientWidth >= 900 && (hk.offsetWidth < d.clientWidth - 2 || kachel("Heute").offsetTop !== kachel("Diese Woche").offsetTop)) throw new Error("Heute-Karte nicht ganz breit oder Heute | Woche getrennt: Karte " + hk.offsetWidth + " von " + d.clientWidth + " px, Heute oben " + kachel("Heute").offsetTop + ", Woche oben " + kachel("Diese Woche").offsetTop);`],
];
// Jahreswechsel-Karte (funktionen.md 4): Am festen Prüftag (18.11.) gibt es sie nicht, die Antwort von GET /jahreswechsel ist deshalb vorgetäuscht.
const JW_SCHRITTE = [
  {id: "gleitzeit", text: "Gleitzeit-Konto am 31.12.2025: +12:30 Stunden. Es läuft im neuen Jahr weiter.", erledigt: false, knopf: "Stimmt", ziel: "#/einstellungen"},
  {id: "steuer", text: "Homeoffice-Übersicht 2025 für die Steuer herunterladen", erledigt: false, knopf: "Herunterladen", ziel: "api/steuer/2025.pdf"},
  {id: "sicherung", text: "Sicherung anlegen", erledigt: false, knopf: "Jetzt sichern", ziel: "#/sicherung"}];
const JW_ALS = schritte => `const echt = api; api = (m, p, b) => m === "GET" && p === "/jahreswechsel" ? Promise.resolve(${JSON.stringify({jahr: 2025, schritte})})
    : echt(m, p, b); await zeigen();
    const k = document.querySelector("#jahreswechsel"); if (!k) throw new Error("Karte Jahreswechsel fehlt");
    if (!((document.querySelector("#zutun") || document.querySelector("#inhalt .heute-karte")).compareDocumentPosition(k) & Node.DOCUMENT_POSITION_FOLLOWING)) throw new Error("Jahreswechsel steht nicht unter Zu tun");`;
export const DEMO_JAHRESWECHSEL = [
  ["start/jahreswechsel", "start", JW_ALS(JW_SCHRITTE)],
  ["start/jahreswechsel-teilweise", "start", `${JW_ALS(JW_SCHRITTE.map((x, i) => ({...x, erledigt: i % 2 === 0})))}
    if (document.querySelectorAll("#jahreswechsel .jw-erledigt").length !== 2) throw new Error("Erledigte Schritte nicht abgehakt");`],
  // Ziel „Gehen nachtragen“ aus „Zu tun“: #/start/stempel öffnet das Blatt der Stempeluhr, die Adresse wird wieder #/start
  ["start/stempel-aus-zutun", "start", `${STEMPEL_START} location.hash = "#/start/stempel"; await __ruhig();
    if (!document.querySelector("#blatt.auf #s-stop") || location.hash !== "#/start") throw new Error("Blatt der Stempeluhr nach #/start/stempel fehlt");`],
];
// Rückfrage vor dem Abmelden (Wunsch 22.11.2026) hinter dem Anmeldedienst (Stub wie einstellungen.LEER_PERSON): Web über die Seitenleiste, Handy über
// das Symbol oben bzw. das Menü. Nie „Abmelden“ drücken; geprüft wird, dass die Frage mit „Nicht mehr fragen“ steht und der Fokus auf „Abbrechen“ liegt.
const ABMELDEN_STEHT = `await __ruhig(); if (!document.querySelector("#blatt.auf #frage-ja") || !document.querySelector("#frage-haken")) throw new Error("Rückfrage mit „Nicht mehr fragen“ fehlt");
  if (document.activeElement?.id !== "frage-nein") throw new Error("Fokus nicht auf Abbrechen");`;
const ABMELDEN_FRAGE = `abmeldenKnopf("Anna%20Beispiel"); await __ruhig(); document.querySelector(document.body.dataset.design === "web" ? "#nav-abmelden" : "#abmelden-knopf").click(); ${ABMELDEN_STEHT}`;
export const DEMO_ABMELDEN = [
  ["start/abmelden-frage", "start", ABMELDEN_FRAGE],
  ["start/abmelden-frage-menue", "start", `abmeldenKnopf("Anna%20Beispiel"); await __ruhig(); document.querySelector("#menue").click(); await __ruhig();
    document.querySelector("#blatt-inh [data-klick=personAbmelden]").click(); ${ABMELDEN_STEHT}`, {nur: "handy"}],
];
// Neue Version der Web-App (Wunsch 22.11.2026): Band oben mit „Neu laden“, sofort und ohne Neuzeichnen; neu geladen wird erst auf Klick
export const DEMO_VERSION = [
  ["start/neue-version", "start", `neueVersionMelden(); await __ruhig();
    if (!document.querySelector("#inhalt > #neu-version [data-klick=neuLaden]")) throw new Error("Band „Neue Version bereit“ fehlt");`],
];
// Debugging 29.11. fehlerzust: Laden der Seite scheitert (Dienst antwortet 500, Anmeldung abgelaufen, keine Verbindung). Erwartet: kurze Meldung ohne
// Technik, kein Dauer-Laden und immer ein Knopf, der weiterführt (auf der Übersicht täte „Zur Übersicht“ nichts).
const LADEN_SCHEITERT = (text, mehr = {}) => `const echt = api; api = async (m, p, b) => { if (m !== "GET") return echt(m, p, b);
      throw Object.assign(new Error(${JSON.stringify(text)}), ${JSON.stringify(mehr)}); };`;
const FEHLERSEITE_DA = (knopf, text) => `await zeigen(); await __ruhig(); if (document.querySelector("#inhalt .lade")) throw new Error("lädt weiter");
    if (!document.querySelector("#inhalt .fehler")) throw new Error("Meldung fehlt");
    if (document.querySelector("#inhalt [data-klick=${knopf}]")?.textContent !== "${text}") throw new Error("Knopf „${text}“ fehlt");`;
export const DEMO_FEHLER = [
  ["start/fehler-laden", "start", `${LADEN_SCHEITERT("Interner Fehler (Details im Protokoll des Dienstes)", {status: 500})} ${FEHLERSEITE_DA("zeigen", "Neu versuchen")}
    if (document.querySelector('#inhalt a[href="#/start"]')) throw new Error("„Zur Übersicht“ auf der Übersicht");`],
  ["start/fehler-anmeldung-abgelaufen", "start", `${LADEN_SCHEITERT("Bitte neu anmelden.", {status: 401, anmelden: true})} ${FEHLERSEITE_DA("neuLaden", "Anmelden")}
    if (document.querySelector("#inhalt [data-klick=zeigen]")) throw new Error("„Neu versuchen“ ohne Sitzung");`],
  ["start/fehler-ohne-netz-letzter-stand", "start", `await zeigen(); await __ruhig(); ${LADEN_SCHEITERT("Keine Verbindung zur App. Die Seite lässt sich gerade nicht laden. Bitte die Verbindung prüfen und es noch einmal versuchen.", {ohneNetz: true})}
    await zeigen(); await __ruhig(); if (!document.querySelector("#inhalt .demo-band [data-klick=zeigen]")) throw new Error("Band „Keine Verbindung“ fehlt");
    if (!document.querySelector("#inhalt .card")) throw new Error("letzter Stand fehlt");`],
];
// Auftrag 29.11. freizeit: Kachel „Freizeitkonto“ führt zur Seite Sondertage (dort die Karte mit Stand und Listen), nicht mehr zu Einstellungen › Person
export const DEMO_FREIZEIT = [
  ["start/freizeit-kachel", "start", `speicher.s(UEBERSICHT_SPEICHER, JSON.stringify({folge: ["freizeit", "gleitzeit"], aus: ["zutun", "jahreswechsel"]}));
    seitenCacheLeeren(); await zeigen(); await __ruhig();
    const l = [...document.querySelectorAll("#inhalt .kachel-link")].find(a => a.textContent === "Freizeitkonto");
    if (!l) throw new Error("Kachel Freizeitkonto fehlt"); if (l.getAttribute("href") !== "#/sondertage") throw new Error("Kachel Freizeitkonto zeigt auf " + l.getAttribute("href"));
    l.closest(".kachel").scrollIntoView({block: "center"});`],
];
// Sonder-Kombinationen (Akzente, Glas aus, Bewegung, Druck): eine Messung dieser Seite je Kombination (gemeinsam.mjs)
// Kachel Quote-Ampel (A6): Stufe gelb (jetzt über der Grenze, noch auszugleichen); grün und rot zeigt die Seite Monat
export const DEMO_QUOTE_AMPEL = [["start/quote-ampel-gelb", "start", QUOTE_ALS("gelb", ".kachel.quote-ampel", "Büro-Zeit nötig")],
  // Auftrag 29.11. ampel: zwei Ampeln (Monat gelb, Jahr grün, Antwort nur fürs Bild), Folge Ampel Monat, Quote im Monat, Ampel Jahr, Quote im Jahr,
  // schmal alle vier untereinander, ab 860 px Spalte links Monat, rechts Jahr (Entscheidung des Entwicklers 02.12.2026); die Warnkarte zur Jahres-Prognose gibt es nicht mehr
  ["start/quote-ampeln", "start", `${QUOTE_ZWEI}
    const d = document.querySelector("#inhalt .dash"), am = d.querySelector('.quote-ampel[data-ampel="monat"]'), aj = d.querySelector('.quote-ampel[data-ampel="jahr"]');
    if (!am?.matches(".ampel-gelb") || !aj?.matches(".ampel-gruen")) throw new Error("Ampeln Monat und Jahr fehlen oder mit falschem Wert");
    const folge = [am, am.nextElementSibling, aj, aj.nextElementSibling];
    if (!folge[1]?.matches(".quote") || !folge[3]?.matches(".quote") || !(folge[1].compareDocumentPosition(aj) & Node.DOCUMENT_POSITION_FOLLOWING)) throw new Error("Folge nicht Ampel Monat, Quote, Ampel Jahr, Quote");
    if (document.querySelector("#inhalt .warnungen, #inhalt .warn")) throw new Error("Warnkarte zur Jahres-Prognose noch da");
    ${QUOTE_SPALTEN_PRUEFEN([['.quote-ampel[data-ampel="monat"]', ".quote.q-monat"], ['.quote-ampel[data-ampel="jahr"]', ".quote.q-jahr"]])}`],
  // Quote-Gruppe mit ausgeblendeter Ampel Jahr: der Ring Jahr rückt in seiner Spalte nach oben (neben die Ampel Monat)
  ["start/quote-spalten-ohne-ampel-jahr", "start", `speicher.s(UEBERSICHT_SPEICHER, JSON.stringify({folge: [], aus: ["quote_jahr"]})); ${QUOTE_ZWEI}
    ${QUOTE_SPALTEN_PRUEFEN([['.quote-ampel[data-ampel="monat"]', ".quote.q-monat"], [".quote.q-jahr"]])}`],
  // Quote-Gruppe mit ausgeblendetem Ring Monat: die Ampel Monat steht allein links, rechts Ampel Jahr über Ring Jahr
  ["start/quote-spalten-ohne-ring-monat", "start", `speicher.s(UEBERSICHT_SPEICHER, JSON.stringify({folge: [], aus: ["monat"]})); ${QUOTE_ZWEI}
    ${QUOTE_SPALTEN_PRUEFEN([['.quote-ampel[data-ampel="monat"]'], ['.quote-ampel[data-ampel="jahr"]', ".quote.q-jahr"]])}`],
  // Eigene Anordnung, Jahr vorn und Zeiträume gemischt (Prüfbefund 02.12.2026): schmal bleibt die Folge, breit trotzdem links Monat, rechts Jahr
  ["start/quote-spalten-eigene-folge", "start", `speicher.s(UEBERSICHT_SPEICHER, JSON.stringify({folge: ["quote_jahr", "quote_monat", "jahr", "monat"], aus: []})); ${QUOTE_ZWEI}
    ${QUOTE_SPALTEN_PRUEFEN([['.quote-ampel[data-ampel="monat"]', ".quote.q-monat"], ['.quote-ampel[data-ampel="jahr"]', ".quote.q-jahr"]])}`]];
export const SONDER = [SONDER_ZUSTAND("start"), ...HINTERGRUND_SONDER("start")];
// Auftrag 29.11. hintergrund: Vorgabe Aurora ausdrücklich gewählt (ab Werk ohne data-hintergrund), damit alle drei Hintergründe als Bild nebeneinander liegen
const HINTERGRUND_AURORA = ["start/hintergrund-aurora", "start", `speicher.s("ho_hintergrund", "aurora"); darstellung(); await __ruhig();
  if (document.documentElement.dataset.hintergrund) throw new Error("Aurora nicht gesetzt");`];
export const DEMO_HINTERGRUND = [HINTERGRUND_AURORA, ...HINTERGRUND_ZUSTAENDE("start")];   // Hintergründe zur Wahl (26.11.2026)
// Pausen sichtbar (05.12.2026): Hinweis zur Pflichtpause in der Karte Heute bei laufender Uhr, vor und nach der Schwelle. Die Uhr beginnt
// so viele Minuten vor jetzt, dass die Schwelle von PFLICHT_AB Minuten in sek Sekunden erreicht ist (42 Minuten: Beginn 3:18 Std. vor jetzt),
// damit Laufzeit und „Noch …“ zusammenpassen. Die Stufe (sonst aus GET /api/stempel, stempel._pflicht_stufen) ist vorgetäuscht: Bei der festen
// Prüf-Uhr 10:30 liegen höchstens 4:30 Std. in der Regelarbeitszeit (ab 06:00), die übliche Schwelle von 6 Std. passt nicht hinein. Mit 4 Std.
// beginnt die Uhr um 07:12 bzw. 06:29, ohne Kappzeit davor (vorher 05:12 und 04:29, Prüfbefund 06.12.2026; Test in test_pruef_design).
const PFLICHT_AB = 240;
const PFLICHT_UM = sek => `const __b = new Date(Date.now() - (${PFLICHT_AB * 60} - ${sek}) * 1000), beginn = String(__b.getHours()).padStart(2, "0") + ":" + String(__b.getMinutes()).padStart(2, "0");
    if (await __api("POST", "/stempel", {aktion: "start", art: "ho", beginn}) !== 200) throw new Error("Uhr startet nicht um " + beginn); await stempelLaden();
    const echtP = api; api = async (m, p, b) => { const r = await echtP(m, p, b);
      if (m !== "GET" || p !== "/stempel" || !r.laeuft) return r;
      return {...r, pflichtpause: [{min: (r.sekunden + ${sek}) / 60, ab: ${PFLICHT_AB}, pause: 30, abzug: 30}]}; };
    await zeigen(); await __ruhig(); const h = document.querySelector("#inhalt .pp-hinweis");`;
export const DEMO_PFLICHTHINWEIS = [
  ["start/pflichtpause-vor", "start", `${PFLICHT_UM(42 * 60)}
    if (!h || !h.textContent.includes("Noch 00:42")) throw new Error("Hinweis vor der Schwelle: " + h?.textContent);`],
  ["start/pflichtpause-nach", "start", `${PFLICHT_UM(-60)}
    if (!h || !h.textContent.includes("30 min werden abgezogen")) throw new Error("Hinweis nach der Schwelle: " + h?.textContent);`],
  // Blatt der Stempeluhr (Hinweis nach „<br>“ im .hinweis.mitte), vor der Schwelle (Prüfrunde 1, Befund 8)
  ["start/pflichtpause-blatt", "start", `${PFLICHT_UM(42 * 60)} await stempelBlatt(); await __ruhig();
    const hb = document.querySelector("#blatt-inh .pp-hinweis");
    if (!hb || !hb.textContent.includes("Noch 00:42")) throw new Error("Hinweis im Blatt: " + hb?.textContent);`],
];
