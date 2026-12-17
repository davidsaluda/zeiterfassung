// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Zustände der Seite steuer für die Design-Prüfung (Prüfwerkzeug, gehört nicht zur App). Form wie in pruef_design.mjs: [Name, Seite, Klick-Skript, Schalter].
// Exportiert nur Listen von Zuständen (Abschnitte); pruef_design.mjs setzt sie in seine Reihenfolge je Phase (LEER, DEMO, ROT) ein und prüft beim Start,
// dass jeder Zustand zu dieser Seite gehört und in einer Phase steht.

// Antwort von GET /steuer/<Jahr> ergänzt (nur angezeigt, nichts gespeichert)
const STEUER_ALS = mehr => `const echt = api; api = async (m, p, b) => m === "GET" && String(p).startsWith("/steuer/") && !String(p).endsWith(".pdf") ? {...await echt(m, p, b), ...${JSON.stringify(mehr)}} : echt(m, p, b); await zeigen(); await __ruhig();`;
const KRANK = [{von: "09.03.2026", bis: "10.03.2026", tage: 2, ab_vorjahr: false, ins_folgejahr: false, hinweis: "", attest_tage: 2, attest_text: "mit Attest", attest_datum: "09.03.2026"},
  {von: "28.12.2026", bis: "31.12.2026", tage: 3, ab_vorjahr: false, ins_folgejahr: true, hinweis: "geht 2027 weiter", attest_tage: 1, attest_text: "teilweise mit Attest (1 von 3 Tagen)", attest_datum: "29.12.2026"}];
const ELTERNZEIT = [{von: "02.01.2026", bis: "30.04.2026", tage: 82, ab_vorjahr: true, ins_folgejahr: false, hinweis: "begann vor 2026"}];
const START = {ab: "2026-06-16", ho_min: 6000, dst_min: 2730, urlaub: 10, gleittage: 2, krank: 3, kind_krank: 1};

export const DEMO = [
  // Kranktage und Elternzeit als Zeiträume (R8), mit Attest-Text und Hinweis über die Jahresgrenze
  ["steuer/zeitraeume", "steuer", `${STEUER_ALS({krank_zeitraeume: KRANK, elternzeit_zeitraeume: ELTERNZEIT})}
    if (!document.querySelector("#inhalt").innerText.includes("geht 2027 weiter")) throw new Error("Hinweis Jahresgrenze fehlt");`],
  // Startwerte im Jahr (R6, R8): Block „Stand bis …“ und „davon vor Beginn der Erfassung“
  ["steuer/mit-startwerten", "steuer", `${STEUER_ALS({start: START, stand_bis: "15.06.2026"})}
    if (!document.querySelector("#inhalt").innerText.includes("Stand bis 15.06.2026")) throw new Error("Block Startwerte fehlt");
    if (!document.querySelector("#inhalt").innerText.includes("davon vor Beginn der Erfassung")) throw new Error("Zeile vor Beginn der Erfassung fehlt");`],
  // Startwert Kranktage 0 (23.11.2026, wie die Exporte): Block „Stand bis …“ ja, Zeile „davon vor Beginn der Erfassung“ nein
  ["steuer/startwerte-ohne-krank", "steuer", `${STEUER_ALS({start: {...START, krank: 0}, stand_bis: "15.06.2026"})}
    const t = document.querySelector("#inhalt").innerText;
    if (!t.includes("Stand bis 15.06.2026")) throw new Error("Block Startwerte fehlt");
    if (t.includes("davon vor Beginn der Erfassung")) throw new Error("Zeile vor Beginn der Erfassung bei 0");`],
  // Auftrag 29.11. auswertung: nur, was zutrifft. Ohne Elternzeit keine Zeile „Tage in Elternzeit“ und keine leere Karte „Elternzeit“/„Kranktage“
  ["steuer/ohne-elternzeit", "steuer", `${STEUER_ALS({elternzeit_tage: 0, elternzeit_zeitraeume: [], krank_zeitraeume: []})}
    const t = document.querySelector("#inhalt").innerText;
    if (t.includes("Tage in Elternzeit") || document.querySelector("#st-ez-t, #st-krank-t")) throw new Error("Elternzeit oder leere Zeitraum-Karte sichtbar");
    if (!t.includes("HO-Quote")) throw new Error("Kernwert Quote fehlt");`],
  // Auftrag 29.11. auswertung: geplante Elternzeit im Jahr: Zeile und Karte „Elternzeit“ sichtbar
  ["steuer/mit-elternzeit", "steuer", `${STEUER_ALS({elternzeit_tage: 82, elternzeit_zeitraeume: ELTERNZEIT})}
    if (!document.querySelector("#inhalt").innerText.includes("Tage in Elternzeit") || !document.querySelector("#st-ez-t")) throw new Error("Elternzeit fehlt");
    document.querySelector("#st-ez-t").scrollIntoView();`],
  // Entscheidung des Entwicklers 16.12.2026: ein Jahr ganz vor dem Erfassungsbeginn zeigt nur den Satz, keine Zahlen und keine Downloads
  ["steuer/vor-beginn", "steuer", `jahr = heute.getFullYear() - 5; await zeigen(); await __ruhig();
    if (!document.querySelector("#inhalt .leer")?.innerText.startsWith("Vor dem Erfassungsbeginn (")) throw new Error("Satz vor dem Erfassungsbeginn fehlt");
    if (document.querySelector("#inhalt .spiel-kern, #inhalt .knoepfe")) throw new Error("Zahlen vor dem Erfassungsbeginn");`],
];
