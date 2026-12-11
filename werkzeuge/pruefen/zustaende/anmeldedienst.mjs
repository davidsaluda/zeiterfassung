// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Zustände der Seiten des Anmeldedienstes (Prüfwerkzeug, gehört nicht zur App): Anmelden, Abmelden und „Neu anlegen“ geschlossen (ab Werk mit einem Admin). Eigene Phase „anmeldedienst“ mit eigenem Dienst
// (pruef_design.py --anmeldedienst, zwei Personen, Passwort PW aus gemeinsam.mjs), nur in den Kombinationen mit Bildern: 375 und 1280 px, dunkel (seit 10.12.2026 nur Dunkel).
// Schalter: pfad (Adresse der Seite), kombi (Namen der Kombinationen, in denen der Zustand läuft), angemeldet (vorher mit PW anmelden),
// fehler (die Seite zeigt die Antwort auf ein falsches Passwort). Der Anmeldedienst erlaubt der Seite keine Skript-Anfragen (CSP), beides macht pruef_design.mjs von außen.

const KOMBI = /^(handy-375|web-1280)-dunkel$/;
// Fokus auf ein Feld; Pflicht: Der Fokusrahmen ist wirklich zu sehen (bei Haken und Auswahlpunkten sitzt er am Etikett).
const fokus = sel => `const e = document.querySelector("${sel}"); e.focus(); const g = e.closest("label.person") || e;
  if (!e.matches(":focus-visible") || getComputedStyle(g).outlineStyle === "none") throw new Error("Fokus nicht sichtbar: ${sel} ");`;
const HAKEN = `input[name=gemeinsam]`, PERSON = `input[name=kennung]`;
const anmelden = {pfad: "/anmelden", kombi: KOMBI}, abmelden = {pfad: "/abmelden", kombi: KOMBI, angemeldet: true};
const neuZu = {pfad: "/neu", kombi: KOMBI};
// Pflicht: „Neu anlegen“ ist zu, die Seite zeigt nur die Meldung, kein Formular.
const OHNE_FORMULAR = `if (document.querySelector("form[action='/neu']")) throw new Error("Neu anlegen ist offen");`;

export const ANMELDEDIENST = [
  ["anmeldedienst/anmelden", "anmeldedienst", "", anmelden],
  ["anmeldedienst/anmelden-person-gewaehlt", "anmeldedienst", `document.querySelector("${PERSON}").click();`, anmelden],
  ["anmeldedienst/anmelden-fokus-person", "anmeldedienst", fokus(PERSON), anmelden],
  ["anmeldedienst/anmelden-fokus-passwort", "anmeldedienst", fokus("#passwort"), anmelden],
  ["anmeldedienst/anmelden-fehler", "anmeldedienst", "", {...anmelden, fehler: true}],
  ["anmeldedienst/neu-zu", "anmeldedienst", OHNE_FORMULAR, neuZu],
  ["anmeldedienst/abmelden", "anmeldedienst", "", abmelden],
  ["anmeldedienst/abmelden-fokus-haken", "anmeldedienst", fokus(HAKEN), abmelden],
  ["anmeldedienst/abmelden-haken-an", "anmeldedienst", `document.querySelector("${HAKEN}").click();`, abmelden],
  ["anmeldedienst/abmelden-haken-an-fokus", "anmeldedienst", `document.querySelector("${HAKEN}").click(); ${fokus(HAKEN)}`, abmelden],
];
