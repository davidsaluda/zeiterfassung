// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Zustände der Seiten „Neu anlegen“ und „Passwort festlegen“ mit Einmal-Code des Anmeldedienstes (Prüfwerkzeug, gehört nicht zur App; U15, U16).
// Eigene Phase „anmeldung“ mit eigenem Dienst: pruef_design.py --anmeldedienst <Anschluss> <Ordner> <PW> einmal-code legt zusätzlich zuletzt
// CODE_PERSON ohne Passwort an; ihr Einmal-Code ist das Prüf-Passwort PW. Nur in den Kombinationen mit Bildern: 375 und 1280 px, dunkel (seit 10.12.2026 nur Dunkel).
// Schalter: pfad (Adresse der Seite, dorthin geht auch festlegen), kombi wie in anmeldedienst.mjs; festlegen: Felder, die pruef_design.mjs zusätzlich zum Benutzernamen von
// CODE_PERSON von außen an POST /anmelden schickt, status: die erwartete Antwort (ohne: 200). Seit 30.11.2026 steht der Code im Feld
// „Passwort“: mit dem richtigen kommt „Passwort festlegen“, mit einem falschen die Anmeldeseite mit „Passwort stimmt nicht“ (401), wie bei
// jedem Konto. Die Antwort ersetzt die Seite. Von innen geht es nicht: Die CSP erlaubt der Seite keine Anfragen, und ein Absenden lädt die Seite neu.

import {PW} from "./gemeinsam.mjs";

const KOMBI = /^(handy-375|web-1280)-(dunkel|hell)$/;   // Farbe aus PRUEF_FARBE (pruef_design.mjs)
export const CODE_PERSON = "carla";                           // Benutzername wie pruef_design.ANMELDEDIENST_CODE_PERSON (N14: Anmelden mit dem Namen)
const CODE_FALSCH = "falscher-code-1";
const REGELN_WERK = "Mindestens 12 Zeichen, mit Groß- und Kleinbuchstaben, Zahl und Sonderzeichen.", SCHWACH = "nur-klein-1234";   // anmeldedienst.passwort_regeln_text ab Werk (Z9)
const NEU_BENUTZER = "dora", MAIL_FALSCH = "dora@beispiel";   // Neu anlegen: freier Name, Adresse ohne Punkt in der Domain (anmeldedienst.TEXT_MAIL)
// Fokus auf ein Feld; Pflicht: Der Fokusrahmen ist wirklich zu sehen.
const fokus = sel => `const e = document.querySelector("${sel}"); e.focus();
  if (!e.matches(":focus-visible") || getComputedStyle(e).outlineStyle === "none") throw new Error("Fokus nicht sichtbar: ${sel} ");`;
const neu = {pfad: "/neu", kombi: KOMBI}, festlegen = {pfad: "/anmelden", kombi: KOMBI, festlegen: {}};

// N15: Seiten mit E-Mail-Versand (eigene Phase „mail“, pruef_design.py --anmeldedienst … mail; versendet wird nichts). Die Links und ihre Gegenstücke
// legt pruef_design.anmeldedienst_links an (LINKS gleich ANMELDEDIENST_LINKS). Schalter aussen: Anfrage von außen ({pfad, felder (ohne: GET), status
// (ohne: 200)}), die Antwort ersetzt die Seite; nötig, weil die Links eine Abfrage tragen und die Seite selbst keine Anfragen schicken darf (CSP).
const LINKS = {anna: "pruef-link-anna" + "a".repeat(28), ben: "pruef-link-ben-" + "b".repeat(28), benMail: "pruef-link-mail" + "c".repeat(28),
  annaMail: "pruef-link-amai" + "d".repeat(28), vergeben: "pruef-link-verg" + "e".repeat(28)};
const ANLAGE_PW = "x".repeat(8);                              // Passwort der wartenden Anlagen wie pruef_design.ANMELDEDIENST_ANLAGE_PW
const mail = pfad => ({pfad, kombi: KOMBI}), aussen = (a) => ({pfad: "/anmelden", kombi: KOMBI, aussen: a});
// Pflicht: Die Anmeldeseite zeigt mit E-Mail-Versand den Weg „Passwort vergessen?“.
const MIT_VERGESSEN = `if (!document.querySelector("a[href='/passwort-vergessen']")) throw new Error("Link Passwort vergessen fehlt");`;
// Pflicht: Mit E-Mail-Versand ist die Adresse beim Neu anlegen Pflicht.
const MAIL_PFLICHT = `if (!document.querySelector("#mail").required) throw new Error("E-Mail-Adresse ist keine Pflicht");`;
export const MAIL = [
  ["anmeldung/mail-anmelden", "anmeldung", MIT_VERGESSEN, mail("/anmelden")],
  ["anmeldung/mail-vergessen", "anmeldung", fokus("#benutzer"), mail("/passwort-vergessen")],
  ["anmeldung/mail-vergessen-gesendet", "anmeldung", "", aussen({pfad: "/passwort-vergessen", felder: {benutzer: "niemand@example.org"}})],
  ["anmeldung/mail-neu", "anmeldung", MAIL_PFLICHT, mail("/neu")],
  ["anmeldung/mail-neu-gesendet", "anmeldung", "", aussen({pfad: "/neu", felder: {benutzer: "erik", mail: "erik@example.org", passwort: PW, passwort2: PW}})],
  ["anmeldung/mail-bestaetigen", "anmeldung", "", aussen({pfad: `/bestaetigen?t=${LINKS.anna}`})],
  ["anmeldung/mail-bestaetigen-fehler", "anmeldung", "", aussen({pfad: "/bestaetigen", felder: {t: LINKS.anna, passwort: "falsch-falsch"}, status: 401})],
  // Name der wartenden Anlage inzwischen vergeben: 409 mit der Meldung (der Link ist damit verbraucht)
  ["anmeldung/mail-bestaetigen-vergeben", "anmeldung", "", aussen({pfad: "/bestaetigen", felder: {t: LINKS.vergeben, passwort: ANLAGE_PW}, status: 409})],
  ["anmeldung/mail-zuruecksetzen", "anmeldung", "", aussen({pfad: `/zuruecksetzen?t=${LINKS.anna}`})],
  ["anmeldung/mail-zuruecksetzen-fehler", "anmeldung", "", aussen({pfad: "/zuruecksetzen", felder: {t: LINKS.anna, passwort: "kurz", passwort2: "kurz"}, status: 400})],
  ["anmeldung/mail-link-ungueltig", "anmeldung", "", aussen({pfad: `/zuruecksetzen?t=${"x".repeat(43)}`, status: 400})],
  ["anmeldung/mail-passwort-geaendert", "anmeldung", "", aussen({pfad: "/zuruecksetzen", felder: {t: LINKS.ben, passwort: PW, passwort2: PW}})],
  ["anmeldung/mail-adresse-bestaetigen", "anmeldung", "", aussen({pfad: `/bestaetigen?t=${LINKS.annaMail}`})],
  ["anmeldung/mail-adresse-bestaetigt", "anmeldung", "", aussen({pfad: "/bestaetigen", felder: {t: LINKS.benMail, passwort: PW}})],
];

export const ANMELDUNG = [
  ["anmeldung/neu", "anmeldung", "", neu],
  ["anmeldung/neu-fokus-benutzer", "anmeldung", fokus("#benutzer"), neu],
  // N14 Nacharbeit: Neu anlegen mit ungültiger E-Mail-Adresse; Meldung, Fokus und Markierung am Feld „E-Mail-Adresse“, Eingaben bleiben stehen
  ["anmeldung/neu-mail-fehler", "anmeldung", `${fokus("#mail")} if (e.getAttribute("aria-invalid") !== "true" || e.value !== "${MAIL_FALSCH}" || !document.querySelector("[role=alert]")) throw new Error("Fehler nicht am Feld E-Mail");`,
    {...neu, festlegen: {benutzer: NEU_BENUTZER, anzeige: "", mail: MAIL_FALSCH, passwort: PW, passwort2: PW}, status: 400}],
  // Z9: Passwort verletzt die Regeln ab Werk; Meldung nennt die Regeln, Fokus und Markierung am Feld „Passwort“, der Hinweis steht schon vorher da
  ["anmeldung/neu-passwort-regeln", "anmeldung", `${fokus("#passwort")} if (e.getAttribute("aria-invalid") !== "true" || !document.querySelector("[role=alert]")?.innerText.includes(${JSON.stringify(REGELN_WERK)})
    || !document.querySelector("#passwort-regeln")?.innerText.includes(${JSON.stringify(REGELN_WERK)})) throw new Error("Regeln nicht am Feld Passwort");`,
    {...neu, festlegen: {benutzer: NEU_BENUTZER, anzeige: "", passwort: SCHWACH, passwort2: SCHWACH}, status: 400}],
  ["anmeldung/passwort-festlegen-code", "anmeldung", fokus("#passwort"), {...festlegen, festlegen: {passwort: PW}}],
  ["anmeldung/passwort-festlegen-code-fehler", "anmeldung", "", {...festlegen, festlegen: {passwort: CODE_FALSCH}, status: 401}],
];

// Sicherheit Punkt 14: „Neu anlegen nur mit Einladung“ (eigene Phase „einladung“, pruef_design.py --anmeldedienst … einladung). Die Anmeldeseite
// zeigt keinen Weg zum Neu anlegen, /neu fragt zuerst nach dem Einladungs-Code; ein falscher kommt mit Meldung und Markierung am Feld zurück (403).
const OHNE_NEU_LINK = `if (document.querySelector("a[href='/neu']")) throw new Error("Anmeldeseite zeigt den Weg zum Neu anlegen");`;
const AM_CODE = `${fokus("#einladung")} if (e.getAttribute("aria-invalid") !== "true" || !document.querySelector("[role=alert]")) throw new Error("Fehler nicht am Feld Einladungs-Code");`;
export const EINLADUNG = [
  ["anmeldung/einladung-anmelden", "anmeldung", OHNE_NEU_LINK, mail("/anmelden")],
  ["anmeldung/einladung-neu", "anmeldung", fokus("#einladung"), neu],
  ["anmeldung/einladung-falsch", "anmeldung", AM_CODE,
    {...neu, festlegen: {einladung: CODE_FALSCH, benutzer: NEU_BENUTZER, anzeige: "", mail: "", passwort: PW, passwort2: PW}, status: 403}],
];
