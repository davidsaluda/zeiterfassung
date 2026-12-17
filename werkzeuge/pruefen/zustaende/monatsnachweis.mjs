// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Zustände der Seite monatsnachweis für die Design-Prüfung (Prüfwerkzeug, gehört nicht zur App). Form wie in pruef_design.mjs: [Name, Seite, Klick-Skript, Schalter].
// Exportiert nur Listen von Zuständen (Abschnitte); pruef_design.mjs setzt sie in seine Reihenfolge je Phase (LEER, DEMO, ROT) ein und prüft beim Start,
// dass jeder Zustand zu dieser Seite gehört und in einer Phase steht. Die Seite entsteht mit Runde 2.6 (SEITEN in anlauf.js, gemeinsam.SEITEN).

export const DEMO = [
  // Schalter „mit Beginn und Ende“ an: sechs Spalten, Links auf /mit-zeiten
  ["monatsnachweis/mit-zeiten", "monatsnachweis", `document.querySelector("#mn-zeiten").click(); await __ruhig();
    if (!document.querySelector('a[href$="/mit-zeiten.pdf"], a[href$="/mit-zeiten.docx"]')) throw new Error("Links mit Beginn und Ende fehlen");`],
  // Unterschrift mit letztem Arbeitstag und zweiter Unterschrift (Vorgesetzter/Vorgesetzte): Karte mit allen Feldern, Vorschau mit drei Spalten
  ["monatsnachweis/unterschrift", "monatsnachweis", `if (await __api("PUT", "/nachweiskopf", {datum: "letzter", zweite: "1", vorgesetzt: "Erika Beispiel"}) !== 200) throw new Error("Unterschrift lässt sich nicht merken");
    await zeigen(); await __ruhig();
    if (!document.querySelector("#mn-u-vorgesetzt") || !document.querySelector(".nachweis-unterschrift.drei")) throw new Error("Unterschrift mit drei Spalten fehlt");
    document.querySelector("#mn-u-titel").scrollIntoView();`],
  // Kopf ‹ Titel ›: „Vorheriger Monat“ öffnet den Vormonat über die Adresse, Titel und Datumsfeld folgen
  ["monatsnachweis/vormonat", "monatsnachweis", `const d = new Date(zeitHeuteIso().slice(0, 7) + "-15T12:00:00"); d.setMonth(d.getMonth() - 1);
    document.querySelector('.kopf button[aria-label="Vorheriger Monat"]').click(); await new Promise(r => setTimeout(r, 300)); await __ruhig();
    if (location.hash !== "#/monatsnachweis/" + d.getFullYear() + "/" + (d.getMonth() + 1)) throw new Error("Vormonat nicht in der Adresse: " + location.hash);
    if (!document.querySelector(".kopf h2").textContent.startsWith(MONATE[d.getMonth()])) throw new Error("Titel zeigt nicht den Vormonat");`],
  // Fund MONAT (Bedienung 16.12.2026): Am 3. öffnet der Nachweis ohne Monat in der Adresse den Vormonat, weil „Zu tun“ an ihn erinnert
  // (echte Kette zutunLaden/zutunSichtbar, nur die Antwort von /zutun vorgegeben); der Tageswechsel-Takt stellt heute sonst zurück. Danach alles zurück
  ["monatsnachweis/vormonat-vorbelegt", "monatsnachweis", `const echt = api, nachziehen = heuteNachziehen, uhr = heute.getTime(), vor = new Date(heute.getFullYear(), heute.getMonth() - 1, 1, 12);
    const kennung = "monatsnachweis-" + vor.getFullYear() + "-" + String(vor.getMonth() + 1).padStart(2, "0");
    api = async (m, p, b) => m === "GET" && String(p).startsWith("/zutun") ? {eintraege: [{id: kennung, stufe: "info", text: "Monatsnachweis", knopf: "Zum Nachweis", ziel: "#/monatsnachweis"}]} : echt(m, p, b);
    heuteNachziehen = () => false;
    try { heute.setTime(new Date(heute.getFullYear(), heute.getMonth(), 3, 12).getTime()); location.hash = "#/monatsnachweis"; await zeigen(); await __ruhig();
      if (!document.querySelector(".kopf h2").textContent.startsWith(MONATE[vor.getMonth()])) throw new Error("Vormonat nicht vorbelegt: " + document.querySelector(".kopf h2").textContent); }
    finally { heute.setTime(uhr); api = echt; heuteNachziehen = nachziehen; }`],
  // Auftrag 29.11. auswertung: Summen nur, wenn sie zutreffen (Urlaub 2 ja, Gleittage und Freizeitausgleich 0 nein); Arbeitsstunden gesamt immer
  ["monatsnachweis/nur-zutreffend", "monatsnachweis", `const echt = api; api = async (m, p, b) => m === "GET" && String(p).startsWith("/monatsnachweis/")
      ? (n => ({...n, summe: {...n.summe, urlaub: 2, angespart: 0, gleittage: 0, freizeit: 0}}))(await echt(m, p, b)) : echt(m, p, b);
    await zeigen(); await __ruhig();
    const summen = document.querySelector('table[aria-label="Summen"]');
    if (!summen) throw new Error("Summen fehlen");
    const t = summen.innerText;
    if (!t.includes("Arbeitsstunden gesamt") || !t.includes("Erholungsurlaub (Tage)") || t.includes("Gleittage") || t.includes("Freizeitausgleich")) throw new Error("Summen nicht nur zutreffend: " + t);
    summen.scrollIntoView();`],
  // Debugging 29.11. exportkuerz: Angesparter Urlaub als eigene Summe neben dem Erholungsurlaub, nie zusammengezählt (alle Summen, auch schmal)
  ["monatsnachweis/angespart-getrennt", "monatsnachweis", `const echt = api; api = async (m, p, b) => m === "GET" && String(p).startsWith("/monatsnachweis/")
      ? (n => ({...n, summe: {...n.summe, urlaub: 2, angespart: 1, gleittage: 1, freizeit: 1}}))(await echt(m, p, b)) : echt(m, p, b);
    await zeigen(); await __ruhig();
    const summen = document.querySelector('table[aria-label="Summen"]');
    if (!summen) throw new Error("Summen fehlen");
    const t = summen.innerText;
    if (!t.includes("Erholungsurlaub (Tage)") || !t.includes("Angesparter Urlaub (Tage)")) throw new Error("Angesparter Urlaub nicht getrennt: " + t);
    summen.scrollIntoView();`],
  // Debugging 29.11. exportkuerz: alter Urlaubstag in der Elternzeit steht im Nachweis mit „Zählt nicht: Elternzeit (0 Std.).“ (Text vom Server, längste Anmerkung)
  ["monatsnachweis/zaehlt-nicht", "monatsnachweis", `const echt = api; api = async (m, p, b) => m === "GET" && String(p).startsWith("/monatsnachweis/")
      ? (n => ({...n, tage: n.tage.map((t, i) => i === 1 ? {...t, stunden: "", anmerkung: "Urlaub · Zählt nicht: Elternzeit (0 Std.)."} : t)}))(await echt(m, p, b)) : echt(m, p, b);
    await zeigen(); await __ruhig();
    const zelle = [...document.querySelectorAll("#inhalt td")].find(td => td.textContent.includes("Zählt nicht: Elternzeit"));
    if (!zelle) throw new Error("Hinweis fehlt im Nachweis");
    zelle.scrollIntoView({block: "center"});`],
];
// Leere Datenbank, aber ein Monat mit Eintrag (nur im Browser vorgetäuscht): Vorschau mit leerem Kopf und dem Hinweis auf die Einstellungen
export const LEER = [
  ["leer/monatsnachweis-kopf-fehlt", "monatsnachweis", `const echt = api; api = (m, p, b) => m === "GET" && p === "/zeitraeume" ? Promise.resolve({monate: [zeitHeuteIso().slice(0, 7)]}) : echt(m, p, b);
    await zeigen(); await __ruhig();
    if (!document.querySelector('#inhalt a[href="#/einstellungen/person"]')) throw new Error("Hinweis Kopf fehlt");`],
];
