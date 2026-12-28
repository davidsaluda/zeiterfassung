// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Zustände der Seite tag (Reiter im Bereich Zeit) für die Design-Prüfung (Prüfwerkzeug, gehört nicht zur App). Form wie in pruef_design.mjs: [Name, Seite, Klick-Skript, Schalter].
// Exportiert nur Listen von Zuständen (Abschnitte); pruef_design.mjs setzt sie in seine Reihenfolge je Phase (LEER, DEMO, ROT) ein und prüft beim Start,
// dass jeder Zustand zu dieser Seite gehört und in einer Phase steht.
import {STEMPEL_LAEUFT} from "./gemeinsam.mjs";

// Seite Tag mit vorgetäuschten Einträgen am gewählten Tag (GET /woche, nichts gespeichert): liste wie „eintraege“ der Antwort, ho/dst in Minuten.
const EINTRAEGE = (liste, ho, dst) => `const echt = api; api = async (m, p, b) => { const r = await echt(m, p, b);
      if (m !== "GET" || !String(p).startsWith("/woche/")) return r;
      const l = ${JSON.stringify(liste)}, mit = l.filter(e => e.kommen);
      return {...r, tage: r.tage.map(z => z.datum !== zeitDatum ? z : {...z, art: "", ho: ${ho} ? zeitText(${ho}) : "", dst: ${dst} ? zeitText(${dst}) : "", ist_min: ${ho + dst}, ist_soll_min: ${ho + dst},
        kommen: mit.length === l.length ? mit[0].kommen : "", gehen: mit.length === l.length ? mit.at(-1).gehen : "", pause: mit.length === l.length ? "05:23" : "", eintraege_pause: "00:10", eintraege: l})}; };
    await zeigen(); await __ruhig();`;
const ZWEI_EINTRAEGE = EINTRAEGE([{art: "ho", kommen: "06:03", gehen: "12:13", dauer: "06:00", pause: "00:10"}, {art: "dst", kommen: "17:36", gehen: "18:37", dauer: "01:01", pause: ""}], 360, 61);

// Formular des Tages (Blatt am Handy, Spalte am Rechner), wie nach „Bearbeiten“
// Mindestbreite der Ansicht neben der Spalte „Tag bearbeiten“; darunter bricht die Seite in eine Spalte um (grundlage.css @media max-width:1179px)
const ANSICHT_MIN = 420;
const FORMULAR_DES_TAGES = `const w = zeitDaneben() ? document.querySelector("#tag-daneben:not([hidden])") : document.querySelector("#blatt.auf #blatt-inh");
    if (!w || !w.querySelector("#e-ho") || !w.querySelector("#e-plus")) throw new Error("Formular von „Bearbeiten“ fehlt");`;
// Spalte am Rechner, Schrift schrift-fach (vor der Eingabe, die Kombination vergrößert erst nach dem Skript), ungültige Zeit in „Stunden HO“, Speichern:
// Das Feld mit Fokus liegt ganz zwischen Oberkante der rollenden Karte und Oberkante der festen Knopfleiste (halbe Pixel Spiel), die Meldung auch, wenn
// beide zusammen hineinpassen (sonst reichen roter Rand, aria-describedby und role=alert); ins Bild gerollt liegt die Meldung ganz über der Leiste.
// Die Meldung entsteht erst beim Speichern, erbt aber die große Schrift der Spalte (.fehler ohne eigene Schriftgröße).
const DANEBEN_FEHLER_GROSS = schrift => `const s = document.querySelector("#tag-daneben"); if (s.hidden) throw new Error("Spalte fehlt");
    await __schriftRuhig(${schrift}); __f("#tag-daneben #e-ho", "25:99"); s.querySelector("#e-ok").click(); await __ruhig();
    const karte = s.querySelector(":scope > .card"), oben = karte.getBoundingClientRect().top, unten = karte.querySelector(":scope > .knoepfe").getBoundingClientRect().top;
    const lage = e => { const r = e.getBoundingClientRect(); return Math.round(r.top) + " bis " + Math.round(r.bottom) + " px, frei " + Math.round(oben) + " bis " + Math.round(unten) + " px"; };
    const frei = e => { const r = e.getBoundingClientRect(); return r.top >= oben - 0.5 && r.bottom <= unten + 0.5; };
    const ho = s.querySelector("#e-ho"), f = s.querySelector("#e-fehler .fehler");
    if (!f || document.activeElement !== ho) throw new Error("keine Meldung oder Fokus nicht am Feld");
    if (!frei(ho)) throw new Error("Feld mit Fokus nicht im sichtbaren Teil der Karte: " + lage(ho));
    const spanne = Math.max(ho.getBoundingClientRect().bottom, f.getBoundingClientRect().bottom) - Math.min(ho.getBoundingClientRect().top, f.getBoundingClientRect().top);
    if (spanne <= unten - oben && !frei(f)) throw new Error("Feld und Meldung passen zusammen, Meldung aber nicht im sichtbaren Teil der Karte: " + lage(f));
    f.scrollIntoView({block: "nearest"}); await __ruhig();
    if (!frei(f)) throw new Error("Meldung ins Bild gerollt liegt unter der Knopfleiste (scroll-padding-bottom zu klein): " + lage(f));`;
export const DEMO_ZEIT = [
  // Auftrag 29.11. leiste: P4 Band der laufenden Uhr sichtbar kurz „HO seit 08:00“ in einer Zeile (375 px), der Name nennt weiter „Homeoffice“
  ["tag/laufende-uhr-ho-375", "tag", `${STEMPEL_LAEUFT} await zeigen(); await __ruhig(); const b = document.querySelector("#stempel-banner #b-korrektur"), s = b?.querySelector("span");
    if (s?.textContent !== "HO seit 08:00") throw new Error("Band zeigt: " + s?.textContent);
    if (!b.getAttribute("aria-label").includes("Homeoffice seit 08:00")) throw new Error("Name des Bands: " + b.getAttribute("aria-label"));
    const band = document.querySelector("#stempel-banner"), zeilen = () => { const r = document.createRange(); r.selectNodeContents(s); return new Set([...r.getClientRects()].map(z => Math.round(z.top))).size; };
    if (zeilen() > 1) throw new Error("„HO seit 08:00“ bricht um");
    band.style.fontSize = parseFloat(getComputedStyle(band).fontSize) * 1.3 + "px";   // Schrift 130 % kommt erst nach dem Skript dazu: hier vorab probieren
    const umbruch = zeilen() > 1; band.style.fontSize = ""; if (umbruch) throw new Error("„HO seit 08:00“ bricht bei 130 % Schrift um");`, {nur: "handy"}],
  // Karte „Gleitzeit-Verlauf“ (Wunsch 25.11.2026): Letzte 10 Tage bis zum gezeigten Tag, Bild mit Achsen, Satz für den Screenreader, Tabelle; ins Bild gerollt
  ["tag/gleitzeit-verlauf", "tag", `const k = document.querySelector("#inhalt .gz-verlauf");
    if (!k || !k.closest(".card").querySelector(".sr") || !k.closest(".card").querySelector("details table")) throw new Error("Gleitzeit-Verlauf fehlt");
    if (!/Letzte\\s10\\sTage/.test(k.closest(".card").textContent)) throw new Error("Zeitraum fehlt: " + k.closest(".card").textContent.slice(0, 120));
    if (!k.querySelector(".stunde") || !k.querySelector(".kw.grob text")) throw new Error("Achsen fehlen");
    k.scrollIntoView({block: "center"});`],
  // Abnahme 30.11.2026: Zeit über die Zeitumstellung (Herbstnacht 22:00–28:00, 6:30 Std.) mit Vermerk „Zeitumstellung“ wie in den Exporten (GET /woche vorgetäuscht)
  ["tag/zeitumstellung", "tag", `const echt = api; api = async (m, p, b) => { const r = await echt(m, p, b);
      if (m !== "GET" || !String(p).startsWith("/woche/")) return r;
      return {...r, tage: r.tage.map(z => z.datum !== zeitDatum ? z : {...z, art: "", ho: "06:30", dst: "", ist_min: 390, ist_soll_min: 390, kommen: "22:00", gehen: "28:00",
        pause: "00:30", zeitumstellung: true, eintraege: undefined, notiz: ""})}; };
    await zeigen(); await __ruhig();
    const info = document.querySelector(\`#inhalt .tag[data-d="\${zeitDatum}"] .info\`);
    if (!info || !info.textContent.includes("28:00") || !info.textContent.includes("Zeitumstellung")) throw new Error("Vermerk fehlt: " + info?.textContent);`],
  // U12 (09.12.2026): Nach „Tag leeren“ nennt die Rückgängig-Leiste den Weg „Papierkorb öffnen“ (Speichern vorgetäuscht, nichts geleert; Uhr der Leiste angehalten)
  ["tag/geleert-papierkorb-link", "tag", `rueckWarten = () => {}; const echt = api; api = async (m, p, b) => m === "PUT" && p === "/tag" ? {rueckgaengig: {id: "pruef", text: "Tag geleert."}} : echt(m, p, b);
    if (!zeitDaneben()) { document.querySelector('#inhalt [data-klick="tagBearbeiten"]').click(); await __ruhig(); }
    ${FORMULAR_DES_TAGES} w.querySelector("#e-leer").click(); await __ruhig();
    const a = document.querySelector("#rueck:not([hidden]) a.rueck-korb");
    if (!a || a.getAttribute("href") !== "#/sicherung" || a.textContent !== RUECK_KORB || a.getBoundingClientRect().height < 44) throw new Error("Link „Papierkorb öffnen“ fehlt oder unter 44 px");`],
  // U19 (09.12.2026): Dienstbefreiung gekappt (Arbeit nachträglich, Sync oder Import): die Kachel nennt gezählt und eingetragen, der Rest zählt nicht
  ["tag/dienstbefreiung-gekappt", "tag", `const echt = api; api = async (m, p, b) => { const r = await echt(m, p, b);
      if (m !== "GET" || !String(p).startsWith("/woche/")) return r;
      return {...r, tage: r.tage.map(z => z.datum !== zeitDatum ? z : {...z, art: "", ho: "07:00", dst: "", ist_min: 420, ist_soll_min: 480, soll_min: 480, arbeit_min: 480,
        befreit_min: 60, befreit: "01:00", befreit_eingetragen: 120, befreit_gekappt: true, saldo: "+00:00", saldo_min: 0, eintraege: undefined, notiz: ""})}; };
    await zeigen(); await __ruhig();
    const k = document.querySelector("#tag-karte");
    if (!k || !k.textContent.includes("01:00 gezählt, 02:00 eingetragen") || !k.textContent.includes(BEFREIT_GEKAPPT)) throw new Error("Hinweis Dienstbefreiung gekappt fehlt: " + k?.textContent);`],
  // UX-Prüfung 05.12.2026 Punkt 6: Ungültige Zeit in „Stunden HO“, Speichern: die Meldung nennt das Feld, das Feld ist markiert (aria-invalid,
  // aria-describedby auf die Meldung), hat den Fokus und behält die Eingabe
  ["tag/fehler-am-feld", "tag", `if (!zeitDaneben()) { document.querySelector('#inhalt [data-klick="tagBearbeiten"]').click(); await __ruhig(); }
    ${FORMULAR_DES_TAGES} const ho = w.querySelector("#e-ho"); __f((zeitDaneben() ? "#tag-daneben" : "#blatt-inh") + " #e-ho", "25:99");
    w.querySelector("#e-ok").click(); await __ruhig();
    const f = w.querySelector("#e-fehler .fehler"); if (!f || !f.textContent.startsWith("Stunden HO: ")) throw new Error("Meldung nennt das Feld nicht: " + f?.textContent);
    if (ho.getAttribute("aria-invalid") !== "true" || ho.getAttribute("aria-describedby") !== "e-fehler") throw new Error("Feld nicht markiert");
    if (document.activeElement !== ho || ho.value !== "25:99") throw new Error("Fokus nicht am Feld oder Eingabe weg");
    const probe = document.createElement("i"); probe.style.color = "var(--rot)"; document.body.append(probe); const rot = getComputedStyle(probe).color; probe.remove();
    if (getComputedStyle(ho).borderTopColor !== rot) throw new Error("Feld ohne roten Rahmen: " + getComputedStyle(ho).borderTopColor + " statt " + rot);`],
  // Plan 09.12.2026 U1: Kurzformen beim Verlassen des Felds als hh:mm (Uhrzeit 830 → 08:30, Pause 30 → 00:30, Dienstbefreiung 1,5 → 01:30)
  ["tag/eingabe-kurzform", "tag", `if (!zeitDaneben()) { document.querySelector('#inhalt [data-klick="tagBearbeiten"]').click(); await __ruhig(); }
    ${FORMULAR_DES_TAGES} w.querySelector("#e-einzel").open = true; const p = zeitDaneben() ? "#tag-daneben" : "#blatt-inh";
    __f(p + " #e-ho", "8,30"); if (w.querySelector("#e-ho").value !== "8,30") throw new Error("Mehrdeutige Dauer umgeschrieben");
    __f(p + " #e-kommen", "730"); __f(p + " #e-gehen", "16"); __f(p + " #e-pause", "45"); await __ruhig();
    const werte = ["#e-kommen", "#e-gehen", "#e-pause"].map(s => w.querySelector(s).value).join(" ");
    if (werte !== "07:30 16:00 00:45") throw new Error("Kurzform nicht als hh:mm: " + werte);`],
  // Plan 09.12.2026 U22: Enter im Tagesblatt springt zum nächsten Feld, das Blatt bleibt offen; im letzten Feld (Anmerkung) speichert es
  ["tag/enter-naechstes-feld", "tag", `if (!zeitDaneben()) { document.querySelector('#inhalt [data-klick="tagBearbeiten"]').click(); await __ruhig(); }
    ${FORMULAR_DES_TAGES} const ho = w.querySelector("#e-ho"); ho.focus();
    ho.dispatchEvent(new KeyboardEvent("keydown", {key: "Enter", bubbles: true})); await __ruhig();
    if (document.activeElement === ho || !w.contains(document.activeElement) || document.activeElement.tagName !== "INPUT") throw new Error("Enter springt nicht zum nächsten Feld");
    if (!zeitDaneben() && !document.querySelector("#blatt.auf")) throw new Error("Enter hat das Blatt geschlossen");`],
  // Plan 09.12.2026 U3: über einen Zu-tun-Link geöffnet (gemerkte fehlende Tage) steht „Speichern und weiter (noch 2)“ bei „Speichern“, in einer Zeile (Fund D5);
  // nach dem Speichern (hier vorgetäuscht) öffnet der nächste Tag mit „(noch 1)“
  ["tag/nachtrag-weiter", "tag", `const h = zeitHeuteIso(), t = n => datumZuIso(new Date(Date.parse(h) - n * 864e5)), liste = [t(9), t(8), t(7)];
    const echt = api; api = (m, p, b) => m === "PUT" && p === "/tag" ? Promise.resolve({ok: true}) : echt(m, p, b);
    nachtragTage = liste; location.hash = "#/tag/" + liste[0] + "/bearbeiten"; await __ruhig();
    const knopf = () => document.querySelector(zeitDaneben() ? "#tag-daneben #e-weiter" : "#blatt.auf #e-weiter");
    if (!knopf()?.textContent.endsWith("(noch 2)")) throw new Error("Knopf zum nächsten fehlenden Tag fehlt: " + knopf()?.textContent);
    knopf().click(); await __ruhig(); await __ruhig();
    if (!location.hash.startsWith("#/tag/" + liste[1])) throw new Error("Nicht zum nächsten Tag gesprungen: " + location.hash);
    if (!knopf()?.textContent.endsWith("(noch 1)")) throw new Error("Zahl der übrigen Tage falsch: " + knopf()?.textContent);
    const k = knopf(); k.scrollIntoView({block: "center"}); await __ruhig();
    if (k.scrollHeight > k.clientHeight + 1 || k.scrollWidth > k.clientWidth + 1) throw new Error("Text des Knopfs abgeschnitten");
    const r = document.createRange(); r.selectNodeContents(k); const zeilen = new Set([...r.getClientRects()].map(x => Math.round(x.top))).size;
    if (zeilen > 1) throw new Error("Knopf zum nächsten fehlenden Tag bricht um: " + zeilen + " Zeilen");`],
  // Durchgang 9 (26.12.2026): Mit der dritten Fußzeile „Speichern und weiter“ ist der feste Fuß höher als die Schätzung im CSS; ein fokussiertes Feld muss ganz über dem Fuß
  // und unter dem Kopf liegen (Rollrand folgt der gemessenen Höhe, blatt.js blattRandMerken)
  ["tag/nachtrag-notiz-fokus", "tag", `const h = zeitHeuteIso(), t = n => datumZuIso(new Date(Date.parse(h) - n * 864e5)), liste = [t(9), t(8), t(7)];
    nachtragTage = liste; location.hash = "#/tag/" + liste[0] + "/bearbeiten"; await __ruhig();
    const n = document.querySelector("#blatt.auf #e-notiz"); if (!n || !document.querySelector("#blatt.auf #e-weiter")) throw new Error("Blatt mit „Speichern und weiter“ fehlt");
    n.focus(); await __ruhig(); await new Promise(r => setTimeout(r, 600));
    const f = document.querySelector("#blatt .blatt-fuss").getBoundingClientRect(), k = document.querySelector("#blatt .blatt-kopf").getBoundingClientRect(), b = n.getBoundingClientRect();
    if (b.bottom > f.top + 0.5 || b.top < k.bottom - 0.5) throw new Error("Notiz liegt hinter Kopf oder Fuß: " + [k.bottom, b.top, b.bottom, f.top].map(Math.round));`, {nur: "handy"}],
  // Durchgang 9, Nacharbeit: Meldet der Sync bei offenem Tag-Blatt einen neuen Stand, steht der Satz im Statusbereich (role=status) unter dem Kopf, im Blatt und nicht hinter Kopf oder Fuß
  ["tag/blatt-neuer-stand", "tag", `location.hash = "#/tag/" + zeitHeuteIso() + "/bearbeiten"; await __ruhig();
    const bereich = document.querySelector("#blatt.auf .blatt-stand"); if (!bereich || bereich.textContent) throw new Error("leerer Statusbereich fehlt im Blatt");
    neuerStandHinweis(); await __ruhig();
    if (!/Neuer Stand/.test(bereich.textContent)) throw new Error("Hinweis fehlt: " + bereich.textContent);
    const r = bereich.getBoundingClientRect(), k = document.querySelector("#blatt .blatt-kopf").getBoundingClientRect(), f = document.querySelector("#blatt .blatt-fuss").getBoundingClientRect();
    if (r.top < k.bottom - 0.5 || r.bottom > f.top + 0.5 || bereich.scrollWidth > bereich.clientWidth + 1) throw new Error("Hinweis liegt hinter Kopf oder Fuß oder ist abgeschnitten: " + [k.bottom, r.top, r.bottom, f.top].map(Math.round));`, {nur: "handy"}],
  // Durchgang 10: Hat sich der Tag seit dem Öffnen des Blatts geändert (Sync, anderes Fenster), fragt Speichern erst nach (PUT /tag mit „stand“, 409): Rückfrage mit zwei Knöpfen, ganz im Bild
  ["tag/blatt-aenderung-rueckfrage", "tag", `location.hash = "#/tag/" + zeitHeuteIso() + "/bearbeiten"; await __ruhig();
    const ho = document.querySelector("#blatt.auf #e-ho"); if (!ho) throw new Error("Tag-Blatt fehlt");
    ho.value = "2:00"; ho.dispatchEvent(new Event("input", {bubbles: true}));
    await api("PUT", "/tag", {datum: zeitHeuteIso(), ho: "6:00", dst: ""});
    document.querySelector("#e-ok").click(); await __ruhig(); await new Promise(r => setTimeout(r, 400)); await __ruhig();
    if (!document.querySelector("#blatt.auf #frage-ja")) throw new Error("Rückfrage fehlt");
    const ja = document.querySelector("#frage-ja").getBoundingClientRect(), nein = document.querySelector("#frage-nein").getBoundingClientRect();
    if (ja.height < 44 || nein.height < 44 || ja.bottom > innerHeight || nein.bottom > innerHeight) throw new Error("Knöpfe der Rückfrage zu klein oder außerhalb: " + [ja.height, nein.height, ja.bottom, nein.bottom, innerHeight].map(Math.round));`, {nur: "handy"}],
  // Fund 6 (16.12.2026): ‹ › im Kopf des Blatts (44 px, Name mit Zieldatum) öffnen ohne Änderung sofort den Folgetag; die fehlenden Tage holt das Blatt
  // selbst vom Dienst (GET /zutun/fehlend, hier vorgetäuscht), auch ohne Weg über „Zu tun“; mit Eingabe fragt ‹ erst, „Weiter bearbeiten“ behält die Eingabe
  ["tag/blatt-blaettern", "tag", `const h = zeitHeuteIso(), t = n => datumZuIso(new Date(Date.parse(h) - n * 864e5)), morgen = t(-1);
    const echt = api; api = (m, p, b) => m === "GET" && p === "/zutun/fehlend" ? Promise.resolve({tage: [t(9), t(8)]}) : echt(m, p, b);
    document.querySelector('#inhalt [data-klick="tagBearbeiten"]').click(); await __ruhig();
    for (const id of ["#e-vor", "#e-nach"]) { const k = document.querySelector("#blatt.auf .blatt-kopf " + id), r = k?.getBoundingClientRect();
      if (!k || r.width < 44 || r.height < 44) throw new Error(id + " fehlt im Kopf oder ist kleiner als 44 px"); }
    if (document.querySelector("#e-nach").getAttribute("aria-label") !== "Folgetag: " + morgen.split("-").reverse().join(".")) throw new Error("Name ohne Zieldatum");
    document.querySelector("#e-nach").click(); await __ruhig(); await __ruhig();
    if (!location.hash.startsWith("#/tag/" + morgen) || !document.querySelector("#blatt.auf #e-vor")) throw new Error("› öffnet den Folgetag nicht: " + location.hash);
    if (!document.querySelector("#blatt.auf #e-weiter")?.textContent.endsWith("(noch 2)")) throw new Error("Liste der fehlenden Tage nicht vom Dienst geholt");
    __f("#blatt-inh #e-notiz", "Noch nicht gespeichert"); document.querySelector("#e-vor").click(); await __ruhig();
    const nein = document.querySelector("#blatt.auf #frage-nein");
    if (nein?.textContent !== "Weiter bearbeiten") throw new Error("‹ mit Eingabe fragt nicht");
    nein.click(); await __ruhig();
    if (document.querySelector("#blatt.auf #e-notiz")?.value !== "Noch nicht gespeichert" || !location.hash.startsWith("#/tag/" + morgen)) throw new Error("Eingabe nach „Weiter bearbeiten“ verloren");`, {nur: "handy"}],
  // Handy: „Bearbeiten“ öffnet das Blatt (am Rechner gibt es den Knopf nicht, das Formular steht daneben)
  ["tag/blatt", "tag", `document.querySelector('#inhalt [data-klick="tagBearbeiten"]').click(); await __ruhig();
    if (!document.querySelector("#blatt.auf #e-ho")) throw new Error("„Bearbeiten“ öffnet kein Blatt");`, {nur: "handy"}],
  // Nacharbeit 06.12.2026: „Schließen“ mit Eingaben öffnet die Rückfrage; der rote Knopf darf nicht dort liegen, wo eben „Schließen“ getippt wurde
  // („Tag leeren“ steht darum über der Reihe, „Schließen“ ganz unten wie danach „Weiter bearbeiten“)
  ["tag/blatt-schliessen-daumen", "tag", `document.querySelector('#inhalt [data-klick="tagBearbeiten"]').click(); await __ruhig();
    __f("#blatt-inh #e-notiz", "Noch nicht gespeichert"); const zu = document.querySelector("#blatt.auf #e-zu"); zu.scrollIntoView({block: "nearest"});
    const w = zu.getBoundingClientRect(); zu.click(); await __ruhig();
    const ja = document.querySelector("#blatt.auf #frage-ja"), nein = document.querySelector("#frage-nein");
    if (ja?.textContent !== "Änderungen verwerfen" || nein?.textContent !== "Weiter bearbeiten") throw new Error("keine Rückfrage nach Schließen: " + ja?.textContent);
    const j = ja.getBoundingClientRect(), n = nein.getBoundingClientRect();
    if (j.left < w.right && w.left < j.right && j.top < w.bottom && w.top < j.bottom) throw new Error("zerstörender Knopf liegt, wo eben getippt wurde");
    if (!(n.left < w.right && w.left < n.right && n.top < w.bottom && w.top < n.bottom)) throw new Error("„Weiter bearbeiten“ liegt nicht, wo eben „Schließen“ war");`, {nur: "handy", fokus: true}],
  // Rechner: Tageskarte links, Formular rechts in #tag-daneben, kein offenes Blatt
  ["tag/daneben", "tag", `const s = document.querySelector("#tag-daneben");
    if (s.hidden || !s.querySelector("#e-ho")) throw new Error("Formular steht nicht in #tag-daneben");
    if (s.dataset.d !== zeitDatum) throw new Error("Spalte zeigt " + s.dataset.d + " statt " + zeitDatum);
    if (document.querySelector("#blatt.auf")) throw new Error("Blatt offen, obwohl das Formular daneben steht");
    if (document.querySelector('#inhalt [data-klick="tagBearbeiten"]')) throw new Error("Knopf „Bearbeiten“ am Rechner");`, {nur: "web"}],
  // Mit Abmelden (Server hinter dem Anmeldedienst) ist die Seitenleiste 336 statt 308 px breit: die Ansicht neben der Spalte behält ihre Mindestbreite
  // (Sichtung 08.12.2026: bei 1160 px nur 400 px, Umbruch darum schon unter 1180 px)
  ["tag/daneben-mit-abmelden", "tag", `if (innerWidth < 1180) return "entfaellt"; abmeldenKnopf("Anna%20Beispiel"); await __ruhig();
    const s = document.querySelector("#tag-daneben"), m = document.querySelector("#huelle > main");
    if (s.hidden || !s.querySelector("#e-ho")) throw new Error("Formular steht mit Abmelden nicht in #tag-daneben");
    const sr = s.getBoundingClientRect(), mr = m.getBoundingClientRect();
    if (sr.left < mr.right) throw new Error("Spalte steht mit Abmelden nicht neben der Ansicht");
    if (mr.width < ${ANSICHT_MIN}) throw new Error("Ansicht neben der Spalte nur " + Math.round(mr.width) + " px (mindestens ${ANSICHT_MIN})");`, {nur: "web"}],
  // Ungültige Eingabe in der Spalte, Speichern: die Meldung steht in der Spalte, der eingetippte Wert bleibt (bis 25.11.2026 woche/tag-daneben-fehler)
  ["tag/daneben-fehler", "tag", `const s = document.querySelector("#tag-daneben"); if (s.hidden) throw new Error("Spalte fehlt");
    __f("#tag-daneben #e-ho", "25:99"); const wert = s.querySelector("#e-ho").value; s.querySelector("#e-ok").click(); await __ruhig();
    if (!s.querySelector("#e-fehler .fehler")) throw new Error("keine Meldung in der Spalte");
    if (s.querySelector("#e-ho").value !== wert) throw new Error("Eingabe verloren");
    if (document.querySelector("#blatt.auf")) throw new Error("Blatt offen");`, {nur: "web"}],
  // Folgepunkte Tag-Spalte (17.12.2026): dasselbe mit großer Schrift schon vor dem Speichern (wie am Gerät). Feld mit Fokus (WCAG 2.4.11) und Meldung
  // liegen ganz im sichtbaren Teil der rollenden Karte, über der festen Knopfleiste; bei 200 % bricht ein Knopf der Leiste um
  ...[1.3, 2].map(schrift => [`tag/daneben-fehler-schrift${schrift * 100}`, "tag", DANEBEN_FEHLER_GROSS(schrift), {nur: "web", kombi: /^web-1280-schrift130-/}]),
  // Feld geändert, zum nächsten Tag geblättert: erst die Rückfrage (bis 25.11.2026 woche/tag-daneben-verwerfen)
  ["tag/daneben-verwerfen", "tag", `const s = document.querySelector("#tag-daneben"), vorher = s.dataset.d;
    __f("#tag-daneben #e-notiz", "Noch nicht gespeichert"); document.querySelector('#inhalt [aria-label="Nächster Tag"]').click(); await __ruhig();
    const ja = document.querySelector("#blatt.auf #frage-ja");
    if (!ja) throw new Error("keine Rückfrage vor dem Verwerfen");
    if (ja.textContent !== "Änderungen verwerfen" || !ja.classList.contains("gef") || document.querySelector("#frage-nein").textContent !== "Weiter bearbeiten") throw new Error("Knöpfe ohne Gegenstand: " + ja.textContent);
    if (s.dataset.d !== vorher) throw new Error("Spalte hat schon gewechselt");`, {nur: "web"}],
  // Auftrag 05.12.2026: „Änderungen verwerfen“ unter dem Tag fragt bei Änderungen erst nach; „Tag leeren“ steht abgesetzt unter der Reihe
  ["tag/daneben-zuruecksetzen-fragt", "tag", `const s = document.querySelector("#tag-daneben");
    const leer = s.querySelector("#e-leer"); if (!leer || leer.closest(".knoepfe") || leer.getBoundingClientRect().height < 44) throw new Error("„Tag leeren“ in der Reihe oder unter 44 px");
    __f("#tag-daneben #e-notiz", "Noch nicht gespeichert"); const zu = s.querySelector("#e-zu");
    if (zu.textContent !== "Änderungen verwerfen") throw new Error("Knopf heißt " + zu.textContent);
    zu.click(); await __ruhig();
    if (!document.querySelector("#blatt.auf #frage-ja")) throw new Error("keine Rückfrage vor dem Zurücksetzen");
    if (s.querySelector("#e-notiz").value !== "Noch nicht gespeichert") throw new Error("Eingabe schon verworfen");`, {nur: "web", fokus: true}],
  // Abnahme 30.11.2026: Fenster schmaler über die Grenze (Handy-Design) und wieder breit: die ungesicherte Eingabe steht danach wieder in der Spalte
  ["tag/daneben-breitenwechsel", "tag", `const s = document.querySelector("#tag-daneben");
    __f("#tag-daneben #e-notiz", "Noch nicht gespeichert"); document.body.dataset.design = "handy"; zeitSpalteAnpassen();
    if (!s.hidden) throw new Error("Spalte steht im Handy-Design");
    darstellung(); await __ruhig();
    if (s.hidden || s.querySelector("#e-notiz")?.value !== "Noch nicht gespeichert") throw new Error("Eingabe nach dem Breitenwechsel verloren");`, {nur: "web"}],
  // Knopf ›: der nächste Tag, Adresse #/tag/<Datum>
  ["tag/blaettern", "tag", `const vorher = zeitDatum; document.querySelector('#inhalt [aria-label="Nächster Tag"]').click(); await __ruhig();
    if (zeitDatum !== zeitBlaetternDatum("tag", vorher, 1) || location.hash !== "#/tag/" + zeitDatum) throw new Error("› blättert nicht: " + location.hash);`],
  // Laufende Stempeluhr auf dem Tag (23.11.2026): seit 09:51 (39 Minuten, nur im Browser vorgetäuscht), Ist der Karte mit der laufenden Zeit,
  // darunter die Zeile „HO seit 09:51 · läuft“ als Knopf (44 px, kein Tag zum Bearbeiten), ein Tipp öffnet die Stempeluhr
  ["tag/stempel-laeuft-live", "tag", `const h = zeitHeuteIso();
    stempelDaten = {laeuft: true, art: "ho", start: h + "T09:51:00", start_text: "09:51", start_datum: h, sekunden: 39 * 60, heute: {}, t0: Date.now()}; stempelAnzeige(); await __ruhig();
    const z = document.querySelector("#tag-laufend button.tag.laufend"); if (!z) throw new Error("Zeile der laufenden Uhr fehlt");
    if (!z.innerText.includes("HO seit 09:51") || !z.innerText.includes("läuft")) throw new Error("Text der Zeile: " + z.innerText);
    if (z.offsetHeight < 44 || z.matches("[data-d]")) throw new Error("Zeile unter 44 px oder als Tag bearbeitbar");
    const t = tagLiveStand.t, ist = zeitText((t.soll_min === 0 && t.arbeit_min === 0 ? t.ist_min : t.ist_soll_min) + 39);
    if (!document.querySelector("#tag-karte").innerText.includes(ist)) throw new Error("Ist der Karte ohne laufende Zeit, erwartet " + ist);
    z.click(); await __ruhig(); if (!document.querySelector("#blatt.auf #s-stop")) throw new Error("Tipp öffnet die Stempeluhr nicht");
    blattZu(); await __ruhig();`],
  // Zwei Einträge an einem Tag (23.11.2026): GET /woche ist vorgetäuscht (nichts gespeichert). Die Tageszeile nennt „2 Einträge“ statt der Lücke als Pause,
  // darunter je Eintrag ein Knopf (Ort, von–bis, Dauer, eigene Pause), mindestens 44 px, nicht die Tageszeile (ohne data-d); darunter „+ neuer Eintrag“
  ["tag/mehrere-eintraege", "tag", `${ZWEI_EINTRAEGE}
    const zeilen = [...document.querySelectorAll("#inhalt .tag.einzel")]; if (zeilen.length !== 2) throw new Error("Einträge: " + zeilen.length + " Zeilen statt 2");
    const tag = document.querySelector('#inhalt .tag[data-d]:not(.einzel)');
    if (!tag.innerText.includes("2 Einträge") || tag.innerText.includes("05:23")) throw new Error("Tageszeile: " + tag.innerText);
    if (!zeilen[1].innerText.replace(/\\u2060/g, "").includes("Büro 17:36–18:37") || zeilen.some(e => e.offsetHeight < 44 || e.matches("[data-d]"))) throw new Error("Zeile eines Eintrags: " + zeilen[1].innerText);
    if (zeilen[1].compareDocumentPosition(document.querySelector("#tag-laufend")) !== Node.DOCUMENT_POSITION_FOLLOWING) throw new Error("Die Zeile „läuft“ steht nicht unter den Einträgen");
    const neu = document.querySelector("#inhalt .eintrag-neu"); if (!neu || neu.offsetHeight < 44) throw new Error("„+ neuer Eintrag“ fehlt oder unter 44 px");`],
  // Seite Tag (Wunsch vom 25.11.2026): Tipp auf einen Eintrag öffnet ein Blatt nur für ihn (Ort, Kommen, Gehen, Pause, „Löschen“), vorbelegt mit seinen Werten
  ["tag/eintrag-blatt", "tag", `${ZWEI_EINTRAEGE} document.querySelectorAll("#inhalt .tag.einzel")[1].click(); await __ruhig();
    const w = document.querySelector("#blatt.auf #blatt-inh"); if (!w) throw new Error("Tipp auf den Eintrag öffnet kein Blatt");
    if (w.querySelector("#ei-b0-kommen").value !== "17:36" || w.querySelector("#ei-b0-gehen").value !== "18:37") throw new Error("Blatt nicht mit dem Eintrag vorbelegt");
    if (!w.querySelector("[data-weg]") || w.querySelector("[data-weg]").offsetHeight < 44) throw new Error("„Löschen“ fehlt oder unter 44 px");`],
  // Screenreader-Durchgang 05.12.2026: Blatt eines Eintrags per Tastatur geöffnet, Esc schließt es, der Fokus kehrt zum Eintrag zurück
  ["tag/eintrag-blatt-tastatur", "tag", `${ZWEI_EINTRAEGE} const k = document.querySelectorAll("#inhalt .tag.einzel")[1]; k.focus(); k.click(); await __ruhig();
    if (!document.querySelector("#blatt.auf")) throw new Error("Blatt des Eintrags öffnet nicht");
    document.dispatchEvent(new KeyboardEvent("keydown", {key: "Escape", bubbles: true})); await __ruhig();
    if (document.querySelector("#blatt.auf")) throw new Error("Esc schließt das Blatt nicht");
    if (document.activeElement !== k) throw new Error("Fokus nach dem Schließen nicht auf dem Eintrag: " + (document.activeElement?.id || document.activeElement?.tagName));`, {nurVorlesen: true}],
  // Stunden ohne Uhrzeit (vor zwei Stempeln von Hand eingetragen) stehen als eigener Eintrag „ohne Uhrzeit“; sein Blatt hat nur Ort und Stunden.
  // Speichern mit ungültigen Stunden: die Meldung steht im Blatt, die Eingabe bleibt (Antwort des Dienstes, nichts gespeichert)
  ["tag/eintrag-ohne-uhrzeit", "tag", `${EINTRAEGE([{art: "ho", kommen: "", gehen: "", dauer: "02:00", pause: ""}, {art: "ho", kommen: "08:00", gehen: "12:00", dauer: "04:00", pause: ""}], 360, 0)}
    const z = document.querySelectorAll("#inhalt .tag.einzel"); if (!z[0].innerText.includes("HO ohne Uhrzeit")) throw new Error("Eintrag ohne Uhrzeit: " + z[0].innerText);
    z[0].click(); await __ruhig(); const w = document.querySelector("#blatt.auf #blatt-inh");
    if (!w || w.querySelector("#ei-b0-dauer").value !== "02:00" || w.querySelector("#ei-b0-kommen")) throw new Error("Blatt ohne Uhrzeit falsch");
    __f("#ei-b0-dauer", "25:99"); w.querySelector("#ei-ok").click(); await __ruhig();
    if (!w.querySelector("#ei-fehler .fehler") || w.querySelector("#ei-b0-dauer").value !== "25:99") throw new Error("Meldung fehlt oder Eingabe weg");`],
  // Neuer Eintrag in der Zeit der laufenden Stempeluhr (Endprüfung 26.11.2026, sonst zählte „Gehen“ die Zeit doppelt): der Dienst lehnt ab;
  // seit 29.11.2026 (tagleer) im Formular von „Bearbeiten“ (dritter Block nach „+ neuer Eintrag“)
  // (Antwort vorgetäuscht, nichts gespeichert), die Meldung steht im Blatt, Kommen und Gehen bleiben
  ["tag/eintrag-laufende-uhr", "tag", `${ZWEI_EINTRAEGE} const vorPut = api;
    api = (m, p, b) => m === "PUT" && p === "/tag" ? Promise.reject(new Error("Der Eintrag 13:00–14:00 überschneidet sich mit der laufenden Stempeluhr (seit 12:30 Uhr). Bitte die Zeiten ändern oder erst „Gehen“ buchen.")) : vorPut(m, p, b);
    document.querySelector("#inhalt .eintrag-neu").click(); await __ruhig(); ${FORMULAR_DES_TAGES}
    const kommen = w.querySelector("#e-b2-kommen"), gehen = w.querySelector("#e-b2-gehen"); kommen.value = "13:00"; gehen.value = "14:00"; w.querySelector("#e-ok").click(); await __ruhig();
    const f = w.querySelector("#e-fehler .fehler"); if (!f || !f.innerText.includes("laufenden Stempeluhr")) throw new Error("Meldung fehlt: " + w.querySelector("#e-fehler").innerText);
    if (kommen.value !== "13:00" || gehen.value !== "14:00") throw new Error("Eingabe weg");`],
  // Auftrag 29.11. restapp (R3): Tagesgrenze 9 Stunden, Uhr läuft seit 08:00 (nur im Browser vorgetäuscht). Die feste Uhr der Prüfung liegt vor
  // KAPPZEIT_AB (dort gilt fest 10 Stunden), daher ist die Grenze des Tages selbst vorgetäuscht. Das Band nennt „9-Stunden-Grenze um 17:30“ am Stück,
  // der Haken im Blatt der Stempeluhr heißt „Über 9 Stunden freigegeben“
  ["tag/tagesgrenze-9h", "tag", `freigabeGrenze = () => 540; const h = zeitHeuteIso();
    stempelDaten = {laeuft: true, art: "ho", start: h + "T08:00:00", start_text: "08:00", start_datum: h, sekunden: 60 * 60, heute: {}, t0: Date.now(),
      soll_erreicht_um: h + "T16:30:00", grenze_10h_um: h + "T17:30:00"}; stempelAnzeige(); await __ruhig();
    const z = document.querySelector("#b-ziel"); if (!z || !z.innerText.includes("9‑Stunden‑Grenze um 17:30") || z.innerText.includes("10-Stunden")) throw new Error("Band: " + z?.innerText);
    await stempelBlatt(); await __ruhig(); const f = document.querySelector("#blatt.auf #s-frei");
    if (!f || f.getAttribute("aria-label") !== "Über 9 Stunden freigegeben") throw new Error("Haken: " + f?.getAttribute("aria-label"));
    blattZu(); await __ruhig();`],
  // Auftrag 08.12. (A2): Tagesgrenze 9:30 h, sonst wie tag/tagesgrenze-9h. Das Band nennt „Tagesgrenze 9:30 h um 17:30“ am Stück, der Haken
  // heißt „Über 9:30 Stunden freigegeben“
  ["tag/tagesgrenze-930", "tag", `freigabeGrenze = () => 570; const h = zeitHeuteIso();
    stempelDaten = {laeuft: true, art: "ho", start: h + "T08:00:00", start_text: "08:00", start_datum: h, sekunden: 60 * 60, heute: {}, t0: Date.now(),
      soll_erreicht_um: h + "T16:30:00", grenze_10h_um: h + "T17:30:00"}; stempelAnzeige(); await __ruhig();
    const z = document.querySelector("#b-ziel"); if (!z || !z.innerText.includes("Tagesgrenze 9:30\u00a0h um 17:30") || /Stunden.Grenze/.test(z.innerText)) throw new Error("Band: " + z?.innerText);
    await stempelBlatt(); await __ruhig(); const f = document.querySelector("#blatt.auf #s-frei");
    if (!f || f.getAttribute("aria-label") !== "Über 9:30 Stunden freigegeben") throw new Error("Haken: " + f?.getAttribute("aria-label"));
    blattZu(); await __ruhig();`],
];
// Tag-Blatt mit den Karten „Art des Tages“ und „Zeiten“ (26.11.2026), Rückgängig-Leiste. Am Handy das Blatt, am Rechner die Spalte daneben.
const FORMULAR = `await tagBearbeiten(zeitDatum); await __ruhig(); const w = document.querySelector(zeitDaneben() ? "#tag-daneben" : "#blatt-inh");`;
// Kappzeit (Auftrag vom 25.11.2026): Zeile unter Soll und Ist der Karte des Tages (Antwort von GET /woche vorgetäuscht, nichts gespeichert)
export const DEMO_KAPPZEIT = [
  ["tag/kappzeit", "tag", `const echt = api; api = async (m, p, b) => { const r = await echt(m, p, b);
      return m !== "GET" || !String(p).startsWith("/woche/") ? r : {...r, tage: r.tage.map(z => z.datum !== zeitDatum ? z : {...z, kappzeit: "01:30", kappzeit_min: 90, kappzeit_grund: "vor 06:00 · über 10:00 Std."})}; };
    await zeigen(); await __ruhig();
    const z = document.querySelector("#tag-kappzeit"); if (!z || !z.textContent.includes("01:30") || !z.textContent.includes("vor 06:00")) throw new Error("Zeile Kappzeit fehlt");`],
];
// Pausen sichtbar (Entscheidung des Entwicklers 05.12.2026): Leiste der Seite Tag mit vorgetäuschtem Feld „pausen“ von GET /woche (Form wie
// stempel.pausenleiste, nichts gespeichert); dazu die Einträge des Tages. Ist, HO/Büro, Kommen–Gehen, Pause und Kappzeit (kapp: Minuten, Grund
// aus dem Text der Leiste) der Tageszeile folgen den Einträgen, sonst stünde oben „Noch nichts eingetragen“ über Einträgen.
// Prüft Leiste, Text, dass keine Leerkarte steht und nichts seitlich scrollt.
const minuten = hhmm => +hhmm.slice(0, 2) * 60 + +hhmm.slice(3);
const PAUSEN = (eintraege, pausen, pruefen, kapp = 0) => {
  const summe = art => eintraege.filter(e => e.art === art).reduce((s, e) => s + minuten(e.dauer), 0), ho = summe("ho"), dst = summe("dst");
  const text = m => m ? `zeitText(${m})` : '""', grund = pausen.text.match(/Kappzeit \S+ \((.+)\)/)?.[1] || "";
  return `const echt = api; api = async (m, p, b) => { const r = await echt(m, p, b);
      return m !== "GET" || !String(p).startsWith("/woche/") ? r : {...r, tage: r.tage.map(z => z.datum !== zeitDatum ? z : {...z, art: "", ho: ${text(ho)}, dst: ${text(dst)},
        ist_min: ${ho + dst}, ist_soll_min: ${ho + dst}, kommen: ${JSON.stringify(eintraege[0].kommen)}, gehen: ${JSON.stringify(eintraege.at(-1).gehen)}, pause: ${JSON.stringify(pausen.text.slice(6, 11))},
        kappzeit_min: ${kapp}, kappzeit: ${text(kapp)}, kappzeit_grund: ${JSON.stringify(grund)}, eintraege: ${JSON.stringify(eintraege)}, pausen: ${JSON.stringify(pausen)}})}; };
    await zeigen(); await __ruhig(); const l = document.querySelector("#inhalt .pl"); if (!l) throw new Error("Leiste der Pausen fehlt");
    if (!l.querySelector("figcaption")?.textContent.includes(${JSON.stringify(pausen.text.slice(-9))})) throw new Error("Text der Leiste fehlt");
    if (document.querySelector("#inhalt .zeit-leer")) throw new Error("Leerkarte über den Einträgen");
    if (document.documentElement.scrollWidth > innerWidth) throw new Error("Seite scrollt seitlich"); ${pruefen} l.scrollIntoView({block: "center"});`;
};
const MARKEN_6_20 = [360, 480, 600, 720, 840, 960, 1080, 1200].map(m => [m, String(m / 60).padStart(2, "0")]);
const EINTRAG = (art, kommen, gehen, dauer, pause = "") => ({art, kommen, gehen, dauer, pause, hand: ""});
export const DEMO_PAUSENLEISTE = [
  ["tag/pausen-luecke", "tag", PAUSEN([EINTRAG("ho", "06:00", "12:30", "06:30"), EINTRAG("dst", "13:15", "15:00", "01:45")],
    {von: 360, bis: 1200, marken: MARKEN_6_20, luecken: [[750, 795]], bloecke: [{art: "ho", stuecke: [[360, 750, "ho"]]}, {art: "dst", stuecke: [[795, 900, "dst"]]}],
     text: "Pause 00:45 = Lücke 00:45 + Pause von Hand 00:00 + Pflichtpause 00:00 · Regel 30 min über 6 Std.: durch Lücke erfüllt"},
    `if (!l.querySelector(".pl-leiste .luecke")) throw new Error("Lücke nicht schraffiert");`)],
  ["tag/pausen-pflichtpause", "tag", PAUSEN([EINTRAG("ho", "06:00", "12:30", "06:30"), EINTRAG("ho", "12:50", "15:00", "02:00", "00:10")],
    {von: 360, bis: 1200, marken: MARKEN_6_20, luecken: [[750, 770]], bloecke: [{art: "ho", stuecke: [[360, 750, "ho"]]}, {art: "ho", stuecke: [[770, 890, "ho"], [890, 900, "pflicht"]]}],
     text: "Pause 00:30 = Lücke 00:20 + Pause von Hand 00:00 + Pflichtpause 00:10 · Regel 30 min über 6 Std.: 00:10 vom Eintrag 12:50–15:00 abgezogen"},
    `if (!l.querySelector(".pl-leiste .pflicht.ho")) throw new Error("Pflichtpause nicht gestreift");`)],
  ["tag/pausen-kappzeit", "tag", PAUSEN([EINTRAG("dst", "05:00", "13:00", "06:30", "00:30")],
    {von: 300, bis: 1200, marken: MARKEN_6_20, luecken: [],
     bloecke: [{art: "dst", stuecke: [[300, 360, "kapp"], [360, 750, "dst"], [750, 780, "pflicht"]]}],
     text: "Pause 00:30 = Lücke 00:00 + Pause von Hand 00:00 + Pflichtpause 00:30 · Regel 30 min über 6 Std.: 00:30 vom Eintrag 05:00–13:00 abgezogen · Kappzeit 01:00 (vor 06:00)"},
    `if (!l.querySelector(".pl-leiste .kapp") || !l.querySelector(".pl-legende .kapp")) throw new Error("Kappzeit nicht grau mit Legende");`, 60)],
];
export const DEMO_BLATT = [
  // Karte „Art des Tages“: Homeoffice, Büro, Krank (nur, was Profil und Module kennen) und „Mehr“. Jeder Tipp belegt nur vor, keiner schreibt (Entscheidung 26.11.2026):
  // alle Anfragen außer GET zählen mit; der gewählte Knopf meldet aria-pressed, danach steht das Formular wieder im Ausgangszustand
  ["tag/blatt-schnellwahl", "tag", `const echt = api; let schreib = 0; api = (m, p, b) => { if (m !== "GET") schreib++; return echt(m, p, b); };
    ${FORMULAR} const knoepfe = [...w.querySelectorAll(".schnellwahl [data-schnell]:not([data-schnell=mehr])")];
    if (knoepfe.length !== 3 || !w.querySelector('.schnellwahl [data-schnell="mehr"]')) throw new Error("Knöpfe: " + knoepfe.length + " statt Homeoffice, Büro, Krank und Mehr");
    for (const k of knoepfe) { k.click(); await __ruhig(); if (k.getAttribute("aria-pressed") !== "true") throw new Error(k.innerText + " nicht gewählt"); }
    if (w.querySelector("#e-art").value !== "krank" || w.querySelector("#e-ho").value || w.querySelector("#e-dst").value) throw new Error("Krank nicht ohne Stunden vorbelegt");
    if (schreib || document.querySelector("#rueck:not([hidden])")) throw new Error("Ein Tipp hat gespeichert (" + schreib + " Anfragen)");
    api = echt; await tagBearbeiten(zeitDatum); await __ruhig();`],
  // Debugging 16.12.2026: Speichern eines Tages vor „Erfassung gültig ab“ (Antwort vor_beginn vorgetäuscht, nichts gespeichert) fragt, ob der Beginn vorverlegt werden soll
  ["tag/vor-beginn-frage", "tag", `const echt = api; api = (m, p, b) => m === "PUT" && p === "/tag" ? Promise.resolve({ok: true, rueckgaengig: null, vor_beginn: "2026-11-19"}) : echt(m, p, b);
    ${FORMULAR} w.querySelector("#e-ok").click(); await __ruhig(); api = echt;
    if (!document.querySelector("#blatt.auf #blatt-inh").textContent.includes("liegt vor dem Erfassungsbeginn (19.11.2026)")) throw new Error("Frage „vor dem Erfassungsbeginn“ fehlt");
    if (document.querySelector("#frage-ja")?.textContent !== "Zu den Startwerten") throw new Error("Knopf „Zu den Startwerten“ fehlt");`],
  // „Mehr“: klappt nur das Auswahlfeld „Art des Tages“ auf (aria-expanded, Fokus im Feld); die Karte „Zeiten“ bleibt, wie sie ist
  ["tag/blatt-mehr", "tag", `${FORMULAR} const m = w.querySelector('[data-schnell="mehr"]'); if (!w.querySelector("#e-mehr").hidden) throw new Error("Auswahlfeld schon offen");
    m.click(); await __ruhig();
    if (w.querySelector("#e-mehr").hidden || m.getAttribute("aria-expanded") !== "true") throw new Error("„Mehr“ öffnet das Auswahlfeld nicht");
    if (document.activeElement !== w.querySelector("#e-art")) throw new Error("Fokus nicht im Auswahlfeld");`],
  // Karte „Zeiten“ (Rundgang-Ziel): Tageserfassung offen, Einzelerfassung darunter, ohne nötige Freigabe kein Haken, Anmerkung als Textfeld
  ["tag/blatt-zeiten", "tag", `${FORMULAR} const t = w.querySelector("#e-zeiten-titel")?.closest(".tb-karte"); if (!t) throw new Error("Karte „Zeiten“ fehlt");
    if (!t.querySelector("details.e-tages").open || !t.querySelector("#e-ho")) throw new Error("Tageserfassung nicht offen");
    if (!t.querySelector("details.auf#e-einzel #e-kommen") || !t.querySelector("#e-notiz")) throw new Error("Einzelerfassung oder Anmerkung fehlt");
    if (t.querySelectorAll("details.auf").length !== 2 || t.querySelector("details:not(.auf)")) throw new Error("Aufklapper nicht im gemeinsamen Stil details.auf");
    if (!t.querySelector("#frei-zeile").hidden) throw new Error("Freigabe ohne Bedarf sichtbar");
    t.scrollIntoView({block: "start"}); await __ruhig();`],
  // Fehler zu einem Feld in der zugeklappten Einzelerfassung klappt sie auf (Antwort von PUT /tag vorgetäuscht, nichts gespeichert)
  ["tag/blatt-fehler-aufklappen", "tag", `${FORMULAR} const echt = api; api = async (m, p, b) => { if (m === "PUT") throw new Error("Kommen und Gehen passen nicht zusammen."); return echt(m, p, b); };
    try { const e = w.querySelector("#e-einzel"); e.open = false; __f(zeitDaneben() ? "#tag-daneben #e-ho" : "#blatt-inh #e-ho", "08:00"); w.querySelector("#e-ok").click(); await __ruhig();
      if (!e.open || !w.querySelector("#e-fehler").textContent.includes("Kommen und Gehen")) throw new Error("Fehler klappt die Einzelerfassung nicht auf"); }
    finally { api = echt; }`],
  // Stunden über der Tagesgrenze: erst dann erscheint „Über 10 Stunden freigegeben“
  ["tag/blatt-freigabe", "tag", `${FORMULAR} __f(zeitDaneben() ? "#tag-daneben #e-ho" : "#blatt-inh #e-ho", "11:00"); await __ruhig();
    const z = w.querySelector("#frei-zeile"); if (z.hidden) throw new Error("Freigabe fehlt bei 11:00 Std.");
    z.scrollIntoView({block: "nearest"}); await __ruhig();`],
  // Debugging 29.11. eingaben2 Runde 2: Ein Urlaubstag, der den Erholungsurlaub ins Minus bringt, zeigt im Blatt denselben Hinweis wie die Seite Urlaub
  // (Antwort von GET /urlaub/<J> vorgetäuscht: Rest 0, nichts gespeichert; die Demo trägt nie mehr Urlaub ein als verfügbar)
  ["tag/blatt-urlaub-minus", "tag", `const echt = api; api = async (m, p, b) => m === "GET" && String(p).startsWith("/urlaub/") ? {...await echt(m, p, b), rest: 0} : echt(m, p, b);
    try { ${FORMULAR} w.querySelector('[data-schnell="mehr"]').click(); await __ruhig(); const a = w.querySelector("#e-art");
      if (a.value === "urlaub") throw new Error("Tag ist schon Urlaub"); a.value = "urlaub"; a.dispatchEvent(new Event("change")); await __ruhig();
      const h = w.querySelector("#ur-minus-zeile .ur-minus"); if (!h || !/1\\sTag\\b/.test(h.innerText)) throw new Error("Hinweis Urlaub im Minus fehlt im Blatt");
      h.scrollIntoView({block: "center"}); await __ruhig(); }
    finally { api = echt; }`],
  // „Krank“ belegt nur vor, erst „Speichern“ schreibt: Leiste mit „Gespeichert.“ und Knopf; die Antwort ist vorgetäuscht (nichts gespeichert), die Uhr der Leiste angehalten
  ["tag/gespeichert-rueckgaengig", "tag", `const echt = api; api = (m, p, b) => m === "PUT" && p === "/tag" ? Promise.resolve({ok: true, rueckgaengig: {id: "0123456789abcdef", text: "Gespeichert."}}) : echt(m, p, b);
    rueckWarten = () => {}; ${FORMULAR} w.querySelector('[data-schnell="krank"]').click(); await __ruhig();
    if (document.querySelector("#rueck:not([hidden])")) throw new Error("„Krank“ hat schon gespeichert");
    w.querySelector("#e-ok").click(); await __ruhig();
    const r = document.querySelector("#rueck:not([hidden])");
    if (!r || !r.innerText.includes("Gespeichert.") || !r.querySelector("button")) throw new Error("Rückgängig-Leiste fehlt");
    // bfc-20: am Handy rollt die Seite den Tag und seine Knöpfe über die Leiste (gemessen vor dem Bild, das auf Bildlauf 0 zurücksetzt)
    await new Promise(f => requestAnimationFrame(() => requestAnimationFrame(f)));
    const zeile = [...document.querySelectorAll('#inhalt [data-d="' + zeitDatum + '"]')].find(e => e.offsetParent);
    const frei = [zeile, ...document.querySelectorAll("#tag-knoepfe button")].filter(e => e?.offsetParent);   // Tag und seine Knöpfe darunter
    if (!zeitDaneben() && frei.some(e => e.getBoundingClientRect().bottom > r.getBoundingClientRect().top)) throw new Error("Rückgängig-Leiste verdeckt den Tag oder seine Knöpfe");`],
  // Blattvorlage (Plan 09.12.2026, D22): Kopf mit Titel, Soll/Ist/Saldo und Schließen-X, fester Fuß. Ans Ende gerollt bleiben Kopf und Fuß im Blatt sichtbar
  ["tag/blatt-vorlage-gerollt", "tag", `${FORMULAR} const inh = document.querySelector("#blatt.auf #blatt-inh");
    if (!inh?.querySelector(".blatt-kopf>h3") || !inh.querySelector(".blatt-kopf .blatt-x[aria-label]")) throw new Error("Kopf mit Titel und X fehlt");
    const fuss = inh.querySelector(".blatt-fuss"); if (!fuss?.querySelector("#e-ok")) throw new Error("fester Fuß mit Speichern fehlt");
    const r = inh.getBoundingClientRect();      // bis 400 px Fensterhöhe rollen Kopf und Fuß gewollt mit (grundlage.css)
    for (const stand of [0, inh.scrollHeight / 2, inh.scrollHeight]) {      // oben, mitten im Bildlauf und am Ende: Kopf und Fuß ganz im sichtbaren Blatt
      inh.scrollTop = stand; await __ruhig();
      if (innerHeight > 400) for (const e of [inh.querySelector(".blatt-kopf"), fuss]) { const b = e.getBoundingClientRect(); if (b.top < r.top - 1 || b.bottom > r.bottom + 1) throw new Error(e.className + " nicht im Blatt bei " + stand); }
    }`, {nur: "handy"}],
  // Das X schließt wie Esc: ohne Eingaben sofort, mit Eingaben erst nach der Rückfrage (blattWache)
  ["tag/blatt-x-fragt", "tag", `${FORMULAR} __f("#blatt-inh #e-notiz", "Noch nicht gespeichert"); document.querySelector("#blatt.auf .blatt-x").click(); await __ruhig();
    if (!document.querySelector("#blatt.auf #frage-nein")) throw new Error("X schließt ohne Rückfrage");
    if (document.querySelector("#blatt.auf .blatt-x")) throw new Error("Rückfrage mit X");`, {nur: "handy"}],
];

// Auftrag 29.11. tagleer: Leerzustände und „+ neuer Eintrag“ der Seite Tag.
// Alle Tage der Woche ohne Eintrag (GET /woche vorgetäuscht, nichts gespeichert); danach zeigt die Seite Tag d.
export const ALLE_LEER = `const echtL = api; api = async (m, p, b) => { const r = await echtL(m, p, b);
      if (m !== "GET" || !String(p).startsWith("/woche/")) return r;
      return {...r, tage: r.tage.map(z => ({...z, ho: "", dst: "", art: "", notiz: "", ist_min: 0, ist_soll_min: 0, kommen: "", gehen: "", pause: "", eintraege: [], saldo: "", freizeit: ""}))}; };`;
const TAG_LEER = d => `${ALLE_LEER} history.replaceState(history.state, "", zeitAdresse("tag", ${d})); await zeigen(); await __ruhig();
    const k = document.querySelector("#inhalt .zeit-leer button"); if (!k) throw new Error("Leerkarte fehlt");`;
export const DEMO_TAGLEER = [
  // P8: Der heutige leere Tag heißt „Heute eintragen“ und öffnet genau heute
  ["tag/leer-heute", "tag", `${TAG_LEER("zeitHeuteIso()")}
    if (k.innerText.trim() !== "Heute eintragen" || JSON.parse(k.dataset.arg)[0] !== zeitHeuteIso()) throw new Error("Knopf: " + k.innerText + " " + k.dataset.arg);
    // UX-Prüfung 05.12.2026, Punkt 15: sichtbar nur „Heute eintragen“ und „Stempeluhr“ (Leerkarte), nicht „+ neuer Eintrag“ und „Bearbeiten“ (dasselbe Formular)
    const sichtbar = [...document.querySelectorAll("#inhalt button")].filter(b => b.offsetParent && /eintragNeu|tagBearbeiten|stempelBlatt/.test(b.dataset.klick || "")).map(b => b.innerText.trim());
    if (sichtbar.join("|") !== (modulAn("stempel") ? "Heute eintragen|Stempeluhr" : "Heute eintragen")) throw new Error("Knöpfe des leeren Tages: " + sichtbar.join("|"));
    if (document.body.dataset.design === "handy" && [...document.querySelectorAll("#inhalt .zeit-leer button")].some(b => b.offsetHeight < 44)) throw new Error("Knopf der Leerkarte unter 44 px");`],
  // P8: Ein früherer leerer Tag: „Für diesen Tag eintragen“ öffnet das Formular genau dieses Tages
  ["tag/leer-anderer-tag", "tag", `const d = zeitBlaetternDatum("tag", zeitHeuteIso(), -3); ${TAG_LEER("d")}
    if (!inLaufenderWoche(d, zeitHeuteIso()) && document.querySelector("#inhalt .leer-tag")) throw new Error("„noch nichts eingetragen“ in früherer Woche");   // P7
    if (k.innerText.trim() !== "Für diesen Tag eintragen" || JSON.parse(k.dataset.arg)[0] !== d) throw new Error("Knopf: " + k.innerText + " " + k.dataset.arg);
    k.click(); await __ruhig(); ${FORMULAR_DES_TAGES}
    if (zeitDaneben() && w.dataset.d !== d) throw new Error("Spalte zeigt " + w.dataset.d + " statt " + d);
    // Fehler 09.12.2026: zwischen 900 und 1179 px steht die Spalte unter der Ansicht, das Formular lag außerhalb des Fensters
    const h = w.querySelector("h3").getBoundingClientRect(); if (h.top < 0 || h.bottom > innerHeight) throw new Error("Formular außerhalb des Fensters: " + Math.round(h.top));
    if (document.activeElement !== w.querySelector("h3")) throw new Error("Fokus nicht auf der Überschrift des Formulars");`],
  // P5: „+ neuer Eintrag“ öffnet dasselbe Formular wie „Bearbeiten“, die Einzelerfassung offen mit einem leeren Block unter den zwei Einträgen
  ["tag/neuer-eintrag", "tag", `${ZWEI_EINTRAEGE} const n = document.querySelector("#inhalt .eintrag-neu");
    if (!n || n.innerText.trim() !== "+ neuer Eintrag" || n.offsetHeight < 44) throw new Error("„+ neuer Eintrag“ fehlt oder unter 44 px");
    n.click(); await __ruhig(); ${FORMULAR_DES_TAGES}
    const b = w.querySelectorAll("#e-liste .e-block"); if (!w.querySelector("#e-einzel").open || b.length !== 3) throw new Error("Blöcke: " + b.length + " statt 3");
    if (b[2].querySelector('[data-feld="kommen"]').value) throw new Error("neuer Block nicht leer");`],
  // P1: Unter „Bearbeiten“ und „Stempeluhr“ steht der Gleitzeit-Verlauf mit demselben Abstand wie zwischen zwei Karten (nur am Handy, am Rechner gibt es die Knöpfe nicht)
  ["tag/gleitzeit-verlauf-abstand", "tag", `${ZWEI_EINTRAEGE} if (document.querySelector("#inhalt .zeit-leer")) throw new Error("Tag ohne Einträge: Knöpfe ausgeblendet");   // ohne Einträge blendet die Leerkarte „Bearbeiten“ aus
    const k = document.querySelector("#tag-knoepfe"), v = document.querySelector("#inhalt .gz-verlauf")?.closest(".card");
    if (!k || !v) throw new Error("Knöpfe oder Verlauf fehlen");
    const abstand = v.getBoundingClientRect().top - k.getBoundingClientRect().bottom, soll = parseFloat(getComputedStyle(v).marginBottom);   // Rand unten jeder Karte
    if (Math.abs(abstand - soll) > 1) throw new Error("Abstand " + abstand + " statt " + soll);
    v.scrollIntoView({block: "center"});`, {nur: "handy"}],
  // D18 (Plan 09.12.2026): leerer Tag mit einer Karte „Heute“ (Ist, Soll, Saldo als drei Zahlen), ohne Tageszeile und ohne leere Karte darunter
  ["tag/leer-drei-zahlen", "tag", `${ALLE_LEER} await zeigen(); await __ruhig();
    if (!document.querySelector("#inhalt .zeit-leer")) throw new Error("Leerkarte fehlt");
    const z = document.querySelectorAll("#tag-karte .tag-zahlen>.zahl"); if (z.length < 2) throw new Error("Zahlen der Karte: " + z.length);
    if (document.querySelector("#tag-eintraege .tag") || document.querySelector("#tag-eintraege").offsetParent) throw new Error("leere Karte der Tageszeile sichtbar");`],
];

// Auftrag 29.11. sichtfix: Leerkarte nur am wirklich leeren Tag (ein Tag mit Kappzeit ist nicht leer), und mit Leerkarte steht der Satz nur einmal da.
export const DEMO_SICHTFIX = [
  ["tag/kappzeit-ohne-leerkarte", "tag", `${ALLE_LEER} const echtK = api; api = async (m, p, b) => { const r = await echtK(m, p, b);
      return m !== "GET" || !String(p).startsWith("/woche/") ? r : {...r, tage: r.tage.map(z => z.datum !== zeitDatum ? z : {...z, kappzeit: "01:30", kappzeit_min: 90, kappzeit_grund: "vor 06:00 · über 10:00 Std."})}; };
    await zeigen(); await __ruhig();
    if (document.querySelector("#inhalt .zeit-leer") || /nichts eingetragen/i.test(document.querySelector("#inhalt").innerText)) throw new Error("Leerkarte oder Leer-Satz trotz Kappzeit");
    if (!document.querySelector("#tag-kappzeit")?.textContent.includes("01:30")) throw new Error("Zeile Kappzeit fehlt");`],
  ["tag/leer-satz-einmal", "tag", `${TAG_LEER("zeitHeuteIso()")}
    const n = (document.querySelector("#inhalt").innerText.match(/nichts eingetragen/gi) || []).length;
    if (n !== 1) throw new Error("„nichts eingetragen“ steht " + n + "-mal da");`],
];

// Debugging 29.11. altertag, echte Daten (designfix, Entscheidung des Entwicklers): Urlaubstag am Freitag dieser Woche, der danach frei geworden ist
// (eigener freier Tag) und so nicht mehr gespeichert werden könnte. Seite Tag: Hinweis mit Knopf „Ändern oder leeren“, am Rechner auch im Formular daneben.
export const ALTER_TAG = `const __h = isoZuDatum(zeitHeuteIso()); __h.setDate(__h.getDate() + 4 - (__h.getDay() + 6) % 7);
    const altTag = iso(__h.getFullYear(), __h.getMonth() + 1, __h.getDate());`;
const URLAUB_AM_ALTTAG = `if (await __api("PUT", "/tag", {datum: altTag, ho: "", dst: "", art: "urlaub", notiz: ""}) !== 200) throw new Error("Urlaubstag lässt sich nicht speichern");`;
// Vorher im Dienst: Urlaub speichern, danach den Tag zu den eigenen freien Tagen des Jahres nehmen (die bisherigen bleiben)
export const ALTER_TAG_ANLEGEN = `${ALTER_TAG} ${URLAUB_AM_ALTTAG} const __j = altTag.slice(0, 4), __frei = (await (await fetch("api/urlaub/" + __j)).json()).eigene_frei;
    if (await __api("PUT", "/urlaub", {jahr: +__j, eigene_frei: [...__frei, {datum: altTag, name: "Freier Tag"}]}) !== 200) throw new Error("Freier Tag lässt sich nicht anlegen");`;
// Vorher im Dienst: Urlaub speichern, danach eine Elternzeit über die ganze Woche (Regeln nur außerhalb der Demo änderbar, darum Leer-Phase)
export const ELTERNZEIT_UEBER_ALTTAG = `${ALTER_TAG} ${URLAUB_AM_ALTTAG} const __mo = new Date(__h); __mo.setDate(__mo.getDate() - 4); const __so = new Date(__h); __so.setDate(__so.getDate() + 2);
    if (await __api("POST", "/abschnitt", {von: iso(__mo.getFullYear(), __mo.getMonth() + 1, __mo.getDate()), bis: iso(__so.getFullYear(), __so.getMonth() + 1, __so.getDate()), art: "elternzeit", wochenstunden: 0, arbeitstage: ""}) !== 200) throw new Error("Elternzeit lässt sich nicht anlegen");`;
// Seite Tag des alten Tages: Karte mit dem Hinweis und Knopf, am Rechner auch im Formular daneben
const ALTER_TAG_KARTE = hinweis => `${ALTER_TAG} history.replaceState(history.state, "", zeitAdresse("tag", altTag)); await zeigen(); await __ruhig();
    const k = document.querySelector("#inhalt .kein-werktag-karte");
    if (!k || !k.innerText.replace(/ /g, " ").includes(${hinweis})) throw new Error("Hinweis fehlt auf der Seite Tag: " + (k?.innerText || "keine Karte"));
    const b = k.querySelector('button[data-klick="zeitBearbeitenOeffnen"]'); if (!b || b.innerText !== ALTER_TAG_KNOPF) throw new Error("Knopf zum Ändern oder Leeren fehlt");
    if (zeitDaneben() && !document.querySelector("#tag-daneben .fehler")?.innerText.replace(/ /g, " ").includes(${hinweis})) throw new Error("Formular daneben ohne Hinweis");`;
export const DEMO_ALTERTAG = [
  ["tag/alter-tag-kein-werktag", "tag", ALTER_TAG_KARTE("ALTER_TAG_HINWEIS"), {vorher: ALTER_TAG_ANLEGEN}],
];
// Debugging 29.11. brueckenez, echte Wegwerf-Daten: Unbezahlter Urlaub (0 Std.) über die ganze Woche des alten Tages, ohne Urlaubstag
const UNBEZAHLT_UEBER_ALTTAG = `${ALTER_TAG} const __mo = new Date(__h); __mo.setDate(__mo.getDate() - 4); const __so = new Date(__h); __so.setDate(__so.getDate() + 2);
    if (await __api("POST", "/abschnitt", {von: iso(__mo.getFullYear(), __mo.getMonth() + 1, __mo.getDate()), bis: iso(__so.getFullYear(), __so.getMonth() + 1, __so.getDate()), art: "sonderurlaub", wochenstunden: 0, arbeitstage: ""}) !== 200) throw new Error("Unbezahlten Urlaub lässt sich nicht anlegen");`;
// Urlaub an diesem Tag speichern: der Dienst lehnt ab, die Meldung steht im Formular, die gewählte Art bleibt
const UNBEZAHLT_ABLEHNUNG = `${ALTER_TAG} await tagBearbeiten(altTag); document.querySelector('[data-schnell="mehr"]').click(); __f("#e-art", "urlaub"); await __ruhig();
    document.querySelector("#e-ok").click(); await __ruhig();
    if (!document.querySelector("#e-fehler")?.innerText.includes("Im unbezahlten Urlaub wird kein Urlaub gebraucht.")) throw new Error("Ablehnung fehlt: " + (document.querySelector("#e-fehler")?.innerText || "kein Fehlerfeld"));
    if (document.querySelector("#e-art").value !== "urlaub") throw new Error("Eingabe verloren");
    if (document.activeElement?.id !== "e-art" || document.querySelector("#e-art").getAttribute("aria-invalid") !== "true") throw new Error("Fokus nicht auf der Art");`;
// Debugging 29.11. ezurlaub, echte Daten (designfix): Urlaubstag, über den danach eine Elternzeit gelegt wurde (Hinweis seit brueckenez mit der Art)
export const LEER_ALTERTAG = [
  ["tag/elternzeit-urlaub", "tag", ALTER_TAG_KARTE('ohneStundenHinweis("Elternzeit (0 Std.)")'), {vorher: ELTERNZEIT_UEBER_ALTTAG}],
  ["tag/unbezahlt-urlaub-abgelehnt", "tag", UNBEZAHLT_ABLEHNUNG, {vorher: UNBEZAHLT_UEBER_ALTTAG}],
];
// Sichtung 16.12.2026: Programmfehler beim Zeichnen der Seite Tag (die Seitenfunktion wirft, nur im Prüf-Browser). Erwartet: fester Text ohne
// technische Meldung, „Neu versuchen“ und „Zum Live-Stand“; die Meldung selbst geht in die Konsole (Ausnahme in ERLAUBT).
const PRUEF_FEHLER = "Prüffehler beim Zeichnen";
// Ein Arbeitstag ganz vor dem Erfassungsbeginn (die Demo beginnt im Prüfjahr): der erste Mittwoch ab dem 15.01. vor fünf Jahren, kein Feiertag.
const VOR_BEGINN_TAG = `const __v = new Date(heute.getFullYear() - 5, 0, 15); __v.setDate(__v.getDate() + (10 - __v.getDay()) % 7);
    const vorTag = iso(__v.getFullYear(), __v.getMonth() + 1, __v.getDate());`;
export const DEMO_SICHTUNG_1612 = [
  ["tag/fehler-zeichnen", "tag", `SEITEN.tag = async () => { throw new TypeError("${PRUEF_FEHLER}"); }; await zeigen(); await __ruhig();
    const f = document.querySelector("#inhalt .fehler"); if (f?.innerText.replace(/\u00a0/g, " ").trim() !== FEHLER_SEITE_TEXT) throw new Error("Text der Fehlerseite: " + (f?.innerText || "keine Meldung"));
    if (document.querySelector("#inhalt").innerText.includes("${PRUEF_FEHLER}")) throw new Error("technische Meldung auf der Seite");
    if (document.querySelector("#inhalt [data-klick=zeigen]")?.textContent !== "Neu versuchen") throw new Error("Knopf „Neu versuchen“ fehlt");
    if (!document.querySelector('#inhalt a[href="#/start"]')) throw new Error("Link „Zum Live-Stand“ fehlt");`],
  // Tag-Karte eines Arbeitstags vor dem Erfassungsbeginn: kein Soll, aber nicht „Freier Tag“ (tagblatt.ohneSollName)
  ["tag/vor-erfassungsbeginn", "tag", `${VOR_BEGINN_TAG} history.replaceState(history.state, "", zeitAdresse("tag", vorTag)); await zeigen(); await __ruhig();
    const k = [...document.querySelectorAll("#inhalt .card")].find(c => c.innerText.includes("Vor dem Erfassungsbeginn"));
    if (!k || !k.innerText.includes("kein Soll")) throw new Error("Karte „Vor dem Erfassungsbeginn – kein Soll“ fehlt");
    if (k.innerText.includes("Freier Tag")) throw new Error("Tag vor dem Beginn als freier Tag");`],
];
// Fund 05.12.2026 (iPhone): Tag mit „Krank im Dienst“ (Homeoffice und Büro gebucht, Rest aufgefüllt) zeigte die Auffüllung nur abgeschnitten („aufgef…“).
// Vorher im Dienst echt gespeichert (Dienstag vor der festen Prüfzeit); die Zeile „Krank im Dienst aufgefüllt 02:45“ steht ganz da, keine Info-Zeile schneidet ab.
const KD_TAG = "2026-11-17";
const KD_ANLEGEN = `if (await __api("PUT", "/tag", {datum: "${KD_TAG}", art: "krank_dienst", notiz: "", eintraege: [{art: "ho", kommen: "07:30", gehen: "10:00", pause: ""}, {art: "dst", kommen: "10:30", gehen: "13:15", pause: ""}]}) !== 200) throw new Error("Krank im Dienst lässt sich nicht speichern");`;
export const DEMO_KRANK_IM_DIENST = [
  ["tag/krank-im-dienst-handy", "tag", `history.replaceState(history.state, "", zeitAdresse("tag", "${KD_TAG}")); await zeigen(); await __ruhig();
    const z = document.querySelector('#inhalt .tag[data-d="${KD_TAG}"]'); if (!z) throw new Error("Zeile des Tages fehlt");
    if (!z.querySelector(".chip.a-krank_dienst") || !z.querySelector(".chip.ho") || !z.querySelector(".chip.ds")) throw new Error("Kennzeichen fehlen: " + z.querySelector(".zeiten").innerText);
    const a = z.querySelector(".info.kd-aufgefuellt"); if (a?.innerText !== "Krank im Dienst aufgefüllt 02:45") throw new Error("Auffüllung: " + (a?.innerText ?? "fehlt"));
    for (const i of z.querySelectorAll(".info")) if (i.scrollWidth > i.clientWidth) throw new Error("Abgeschnitten: " + i.innerText);
    if (document.scrollingElement.scrollWidth > innerWidth) throw new Error("Seite rollt seitlich");`, {nur: "handy", vorher: KD_ANLEGEN}],
];
