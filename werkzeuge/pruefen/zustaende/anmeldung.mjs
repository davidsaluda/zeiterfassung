// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Zustände der Seiten „Neu anlegen“ und „Passwort festlegen“ mit Einmal-Code des Anmeldedienstes (Prüfwerkzeug, gehört nicht zur App; U15, U16).
// Eigene Phase „anmeldung“ mit eigenem Dienst: pruef_design.py --anmeldedienst <Anschluss> <Ordner> <PW> einmal-code legt zusätzlich zuletzt
// CODE_PERSON ohne Passwort an; ihr Einmal-Code ist das Prüf-Passwort PW. Nur in den Kombinationen mit Bildern: 375 und 1280 px, dunkel (seit 10.12.2026 nur Dunkel).
// Schalter: pfad (Adresse der Seite), kombi wie in anmeldedienst.mjs; festlegen: Felder, die pruef_design.mjs zusätzlich zur Kennung von
// CODE_PERSON von außen an POST /anmelden schickt, status: die erwartete Antwort (ohne: 200). Seit 30.11.2026 steht der Code im Feld
// „Passwort“: mit dem richtigen kommt „Passwort festlegen“, mit einem falschen die Anmeldeseite mit „Passwort stimmt nicht“ (401), wie bei
// jedem Konto. Die Antwort ersetzt die Seite. Von innen geht es nicht: Die CSP erlaubt der Seite keine Anfragen, und ein Absenden lädt die Seite neu.

import {PW} from "./gemeinsam.mjs";

const KOMBI = /^(handy-375|web-1280)-dunkel$/;
export const CODE_PERSON = "Carla Prüfperson";                // Anzeigename wie pruef_design.ANMELDEDIENST_CODE_PERSON
const CODE_FALSCH = "falscher-code-1";
// Fokus auf ein Feld; Pflicht: Der Fokusrahmen ist wirklich zu sehen.
const fokus = sel => `const e = document.querySelector("${sel}"); e.focus();
  if (!e.matches(":focus-visible") || getComputedStyle(e).outlineStyle === "none") throw new Error("Fokus nicht sichtbar: ${sel} ");`;
const neu = {pfad: "/neu", kombi: KOMBI}, festlegen = {pfad: "/anmelden", kombi: KOMBI, festlegen: {}};

export const ANMELDUNG = [
  ["anmeldung/neu", "anmeldung", "", neu],
  ["anmeldung/neu-fokus-benutzer", "anmeldung", fokus("#benutzer"), neu],
  ["anmeldung/passwort-festlegen-code", "anmeldung", fokus("#passwort"), {...festlegen, festlegen: {passwort: PW}}],
  ["anmeldung/passwort-festlegen-code-fehler", "anmeldung", "", {...festlegen, festlegen: {passwort: CODE_FALSCH}, status: 401}],
];
