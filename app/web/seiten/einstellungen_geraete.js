"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Einstellungen, Unterseite „Geräte und Anmeldung“: Dieses Gerät, Person, Angemeldete Geräte und Personen verwalten (nur hinter dem Anmeldedienst).
const ZUGANG_LOESCHEN = "Zugang löschen";   // Knopf und Rückfrage: eigener Zugang und Zugang einer Person
// Hinweis am Benutzernamen: Verschickt der Server Mails, nimmt er kein @ (die Adresse gälte sonst ohne Bestätigung); ob er das tut, weiß die Karte nicht.
const BENUTZER_HINWEIS = "Verschickt dein Server E-Mails, ohne @. Deine E-Mail-Adresse gehört ins Feld darunter.";
// Karte „Person“ in „Einstellungen“, nur hinter dem Anmeldedienst: Der Anzeigename gehört dem Anmeldedienst (die Person hat dort eine ID), die App ändert ihn nur.
function personKarte() {
  if (!PERSON) return "";
  return `<div class="card"><h2>Person</h2>
    <label for="ps-name">Angezeigter Name (bei „Abmelden“ und in der Verwaltung)</label><input type="text" id="ps-name" maxlength="80" autocomplete="name" value="${esc(PERSON)}">
    <div class="knoepfe"><button type="button" class="prim" ${kl("personUmbenennen")}>Namen speichern</button></div>
    <label for="ps-benutzer">Benutzername</label><input type="text" id="ps-benutzer" aria-describedby="ps-benutzer-hinweis" maxlength="80" autocomplete="username" autocapitalize="none" spellcheck="false" value="${esc(BENUTZER)}">
    <p class="hinweis" id="ps-benutzer-hinweis">${BENUTZER_HINWEIS}</p>
    <div class="knoepfe"><button type="button" ${kl("benutzerAendern")}>Benutzernamen speichern</button></div>
    <label for="ps-mail">E-Mail-Adresse zum Anmelden (freiwillig)</label><input type="email" id="ps-mail" aria-describedby="ps-mail-hinweis" maxlength="80" autocomplete="email" autocapitalize="none" spellcheck="false" value="${esc(MAIL)}">
    <p class="hinweis" id="ps-mail-hinweis">Zusätzlich zum Benutzernamen. Leer lassen und speichern nimmt die Adresse weg.</p>
    <div class="knoepfe"><button type="button" ${kl("mailAendern")}>E-Mail speichern</button></div>
    <div class="knoepfe"><button type="button" ${kl("personAbmelden")}>Abmelden</button></div>
    <div id="ps-meldung" role="status"></div>
    <details class="auf"><summary>Meinen Zugang löschen</summary>
      <p class="hinweis">Dein Zugang verschwindet. Deine Daten liegen danach auf dem Server unter „Gelöschte Personen“; ein Admin kann sie dort wiederherstellen oder endgültig löschen.</p>
      <label for="ps-loeschen-pw">Zur Bestätigung dein Passwort</label><input type="password" id="ps-loeschen-pw" autocomplete="current-password">
      <div class="knoepfe"><button type="button" class="gef" ${kl("selbstLoeschen")}>${ZUGANG_LOESCHEN}</button></div></details></div>`;
}
// Ändert den angezeigten Namen beim Anmeldedienst (eigene Person). Der Anmeldedienst prüft und meldet Fehler als Text; die Eingabe bleibt bei einem Fehler stehen.
async function personUmbenennen() {
  const name = $("#ps-name").value.trim();
  const d = await anAnmeldedienst("anmeldedienst/name", {name}, "Bitte einen Namen eingeben.", "Der Name ließ sich nicht ändern.", "#ps-name");
  if (!d) return;
  PERSON = d.name || name;
  const text = `Abmelden (${PERSON})`, k = $("#abmelden-knopf"), n = $("#nav-abmelden");
  if (k) { k.setAttribute("aria-label", text); k.title = text; }
  if (n) n.innerHTML = navAbmeldenInhalt(esc(text));
  toast("Name gespeichert.");
}
// Sendet eine Änderung an den Anmeldedienst (JSON-Kopf, eigene Person) und zeigt seinen Fehlertext maskiert in der Karte, am Eingabefeld feld (Fokus dort);
// Eingaben bleiben stehen; ohne leerText ist ein leerer Wert erlaubt. Rückgabe: Antwort oder null.
async function anAnmeldedienst(pfad, daten, leerText, fehlerText, feld) {
  const box = $("#ps-meldung");
  if (leerText && !Object.values(daten)[0]) { formFehler(box, leerText, {feld: $(feld)}); return null; }
  let r, d;
  try { r = await fetch(pfad, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(daten)}); d = await r.json().catch(() => ({})); }
  catch (e) { formFehler(box, KEINE_VERBINDUNG); return null; }
  if (!r.ok) { formFehler(box, d.fehler || fehlerText, {feld: $(feld)}); return null; }
  eingabeGespeichert();   // eigenes fetch statt api(): sonst bliebe der Merker und der nächste Sync meldete „Neuer Stand“ ohne Grund
  box.innerHTML = ""; return d;
}
// Ändert den Benutzernamen (Anmeldename) beim Anmeldedienst; die Person bleibt dieselbe, weil sie an ihrer festen ID hängt.
async function benutzerAendern() {
  const benutzer = $("#ps-benutzer").value.trim().toLowerCase();
  const d = await anAnmeldedienst("anmeldedienst/benutzer", {benutzer}, "Bitte einen Benutzernamen eingeben.", "Der Benutzername ließ sich nicht ändern.", "#ps-benutzer");
  if (!d) return;
  BENUTZER = d.benutzer || benutzer; $("#ps-benutzer").value = BENUTZER;
  toast("Benutzername gespeichert.");
}
// Ändert die eigene E-Mail-Adresse zum Anmelden beim Anmeldedienst (leer: keine); er prüft Form und dass keine andere Person sie hat.
// Mit E-Mail-Versand gilt eine neue Adresse erst nach dem Link, den der Anmeldedienst an sie schickt (Antwort „ausstehend“); bis dahin bleibt die alte.
async function mailAendern() {
  const mail = $("#ps-mail").value.trim().toLowerCase();
  const d = await anAnmeldedienst("anmeldedienst/mail", {mail}, "", "Die E-Mail-Adresse ließ sich nicht ändern.", "#ps-mail");
  if (!d) return;
  MAIL = d.mail || ""; $("#ps-mail").value = MAIL;
  if (d.ausstehend) toast(`Mail an ${d.ausstehend} geschickt. Die neue Adresse gilt nach dem Klick auf den Link darin.`);
  else toast(MAIL ? "E-Mail-Adresse gespeichert." : "E-Mail-Adresse entfernt.");
}
// Löscht den eigenen Zugang beim Anmeldedienst (nur mit Passwort; Daten in den Papierkorb) und lädt neu: Danach kommt die Anmeldeseite.
async function selbstLoeschen() {
  if (!await frage("Deinen Zugang wirklich löschen? Du wirst abgemeldet.", ZUGANG_LOESCHEN, true)) return;
  const d = await anAnmeldedienst("anmeldedienst/selbst-loeschen", {passwort: $("#ps-loeschen-pw").value}, "Bitte dein Passwort eingeben.", "Der Zugang ließ sich nicht löschen.", "#ps-loeschen-pw");
  if (!d) return;
  seitenCacheLeeren(); location.reload();
}
const PERSONEN_KORB_LEER = "Keine gelöschten Personen.";       // Papierkorb des Servers (gelöschte Personen), nicht der Tage auf diesem Gerät
// Passwort-Regeln für neue Passwörter (anmeldedienst.py PASSWORT_REGELN_WERK, PASSWORT_LAENGE_MAX); gespeicherte Passwörter bleiben gültig.
const PW_REGELN_WERK = {min: 12, gross: true, klein: true, zahl: true, sonder: true};
const PW_LAENGE_MAX = 128;
const PW_ARTEN = [["gross", "Mindestens ein Großbuchstabe"], ["klein", "Mindestens ein Kleinbuchstabe"], ["zahl", "Mindestens eine Zahl"], ["sonder", "Mindestens ein Sonderzeichen"]];
const PW_REGELN_HINWEIS = "Gilt für neue Passwörter beim Anlegen, Festlegen und Zurücksetzen. Bestehende Passwörter bleiben gültig.";
// Abschnitt „Passwort-Regeln“ in „Personen verwalten“: Mindestlänge und je Zeichenart „mindestens eins“; fehlt die Angabe (älterer Anmeldedienst), gilt ab Werk.
function passwortRegeln(r) {
  const regeln = {...PW_REGELN_WERK, ...(r || {})};
  const art = ([k, name]) => `<div class="zeile"><span>${name}</span><input type="checkbox" id="ad-pw-${k}" aria-label="${name}"${regeln[k] ? " checked" : ""}></div>`;
  return `<h3 class="unter">Passwort-Regeln</h3><p class="hinweis" id="ad-pw-hinweis">${PW_REGELN_HINWEIS}</p>
    <label for="ad-pw-min">Mindestlänge (Zeichen)</label><input type="number" id="ad-pw-min" min="1" max="${PW_LAENGE_MAX}" step="1" inputmode="numeric" aria-describedby="ad-pw-hinweis" value="${esc(String(regeln.min))}">
    ${PW_ARTEN.map(art).join("")}
    <div class="knoepfe"><button type="button" ${kl("adminPasswortRegeln")}>Regeln speichern</button></div>`;
}
// Anmeldesperren nach Fehlversuchen (Z10): der Anmeldedienst nennt gesperrte Personen, unbekannte Namen und Adressen nur als Anzahl (Datenschutz)
const ANMELDESPERREN_HINWEIS = "Nach zu vielen falschen Passwörtern sperrt der Anmeldedienst einen Namen eine Weile. Sperren einzelner Adressen enden von selbst.";
const ANMELDESPERREN_LEER = "Gerade ist kein Name wegen zu vieler Fehlversuche gesperrt.";
const ANMELDESPERREN_FEHLER = "Die Anmeldesperren ließen sich nicht laden.";
const ANMELDESPERRE_FOLGE = "Die Person kann sich sofort wieder anmelden. Sperren einzelner Adressen bleiben bestehen.";   // Rückfrage vor dem Aufheben
const NEU_ANLEGEN_OFFEN = "Offen: Wer die Anmeldeseite erreicht, kann sich selbst anlegen. Sperre das, wenn alle Personen angelegt sind.";   // U14
// „Neu anlegen nur mit Einladung“ (Sicherheit Punkt 14): Zustände des Schalters, Frist wie anmeldedienst EINLADUNG_DAUER
const NEU_ANLEGEN_ZUSTAND = {zu: "gesperrt", einladung: "nur mit Einladung", offen: "für alle frei"};
const NEU_ANLEGEN_EINLADUNG = "Nur mit Einladung: Neu anlegen geht nur mit einem Einladungs-Code von hier. Jeder Code gilt einmal und 7 Tage. Die Anmeldeseite zeigt keinen Weg zum Neu anlegen.";
const EINLADUNG_TEXT = "Gib ihn der Person zusammen mit der Adresse. Er gilt einmal und 7 Tage. Nach dem Schließen zeigt die App den Code nicht noch einmal.";
// E-Mail-Versand des Anmeldedienstes (N15, N15c): eingerichtet nur hier in der Verwaltung; der Anmeldedienst speichert ihn im eigenen Datenordner
const MAIL_VERSAND_AN = "Eingerichtet: Neue Personen bestätigen ihre Adresse per Link, „Passwort vergessen“ schickt einen Link an die bestätigte Adresse.";
const MAIL_VERSAND_AUS = "Nicht eingerichtet: Es gehen keine E-Mails hinaus. Ein neues Passwort gibt es nur über „Passwort zurücksetzen“ mit Einmal-Code.";
const SMTP_PASSWORT_JA = "Passwort gespeichert. Feld leer lassen behält es.";
const SMTP_PASSWORT_NEIN = "Noch kein Passwort gespeichert.";
const SMTP_PASSWORT_HINWEIS = "Das Passwort liegt verschlüsselt nur auf diesem Server und wird nie angezeigt.";
const SMTP_BASIS_HINWEIS = "Die https-Adresse, unter der man diesen Server von außen erreicht. Sie steht in den Links der Mails.";
// Einrichtung des E-Mail-Versands (N15b, N15c): Die Auswahl „Anbieter“ füllt Host, Port und Verschlüsselung aus den Vorlagen des Anmeldedienstes, „Eigener Server“
// lässt alles von Hand. Gespeichert wird beim Anmeldedienst; das Passwortfeld ist nur schreibbar (nie vorbelegt, die Antwort sagt nur „gesetzt“ ja/nein).
// Benutzer und Passwort sind bis zum Fokus readonly (data-erst-fokus, anlauf.js): Chrome und Passwort-Manager übergehen autocomplete="off" bei
// Passwortfeldern und setzten sonst still die Anmeldung der App ein, die beim Speichern als SMTP-Passwort hinausginge; new-password ginge nicht (Safari).
let SMTP_VORLAGEN = [];
const SMTP_EIGEN = "Angaben deines Mail-Anbieters von Hand eintragen.";
const SMTP_ARTEN = [["ssl", "SSL/TLS (SMTPS)"], ["starttls", "STARTTLS"]];
const SMTP_PORT_VORGABE = {ssl: 465, starttls: 587};
const SMTP_LEER = {eingerichtet: false, host: "", port: 0, verschluesselung: "", benutzer: "", absender: "", basis: "", passwort_gesetzt: false, fehler: ""};
// Teil „E-Mail-Versand einrichten“ der Verwaltung mit den gespeicherten Angaben s (smtp_anzeige des Anmeldedienstes); nicht nutzbare Anbieter stehen
// ausgegraut in der Auswahl und mit Grund darunter. Alle Texte maskiert.
function smtpEinrichtung(vorlagen, s = SMTP_LEER) {
  SMTP_VORLAGEN = Array.isArray(vorlagen) ? vorlagen : [];
  s = {...SMTP_LEER, ...(s || {})};
  const art = s.verschluesselung || "ssl";
  const optionen = SMTP_VORLAGEN.map(v => `<option value="${esc(v.id)}"${v.nutzbar ? "" : " disabled"}>${esc(v.name)}</option>`).join("");
  const nicht = SMTP_VORLAGEN.filter(v => !v.nutzbar).map(v => `<b>${esc(v.name)}</b>: ${esc(v.hinweis)}`).join(" ");
  const feld = (id, name, wert, extra = "") => `<label for="${id}">${name}</label><input type="text" id="${id}" value="${esc(wert)}" autocomplete="off" autocapitalize="none" spellcheck="false"${extra}>`;
  return `<details class="auf"${s.fehler ? " open" : ""}><summary>E-Mail-Versand einrichten</summary>${s.fehler ? meldung(s.fehler) : ""}
      <label for="ad-sv">Anbieter</label><select id="ad-sv" data-wechsel="smtpVorlageWahl" aria-describedby="ad-sv-hinweis"><option value="">Eigener Server</option>${optionen}</select>
      <p class="hinweis" id="ad-sv-hinweis">${SMTP_EIGEN}</p>${nicht ? `<p class="hinweis">Nicht nutzbar: ${nicht}</p>` : ""}
      ${feld("ad-sh", "SMTP-Server", s.host, ' maxlength="253"')}
      <label for="ad-sa">Verschlüsselung</label><select id="ad-sa">${SMTP_ARTEN.map(([w, n]) => `<option value="${w}"${w === art ? " selected" : ""}>${n}</option>`).join("")}</select>
      <label for="ad-sp">Port</label><input type="text" id="ad-sp" inputmode="numeric" maxlength="5" value="${esc(String(s.port || SMTP_PORT_VORGABE[art]))}">
      ${feld("ad-sb", "Benutzer", s.benutzer, ' maxlength="300" name="smtp-benutzer" readonly data-erst-fokus')}
      ${feld("ad-sab", "Absender (leer: der Benutzer)", s.absender, ' maxlength="80" inputmode="email"')}
      ${feld("ad-su", "Öffentliche Adresse dieses Servers", s.basis, ' maxlength="300" inputmode="url" aria-describedby="ad-su-hinweis"')}<p class="hinweis" id="ad-su-hinweis">${SMTP_BASIS_HINWEIS}</p>
      <label for="ad-spw">Passwort</label><input type="password" id="ad-spw" name="smtp-passwort" maxlength="256" autocomplete="off" readonly data-erst-fokus aria-describedby="ad-spw-hinweis">
      <p class="hinweis" id="ad-spw-hinweis">${s.passwort_gesetzt ? SMTP_PASSWORT_JA : SMTP_PASSWORT_NEIN} ${SMTP_PASSWORT_HINWEIS}</p>
      <div class="knoepfe"><button type="button" class="prim" ${kl("smtpSpeichern")}>Speichern</button>${s.passwort_gesetzt ? `<button type="button" ${kl("smtpPasswortEntfernen")}>Passwort entfernen</button>` : ""}${s.eingerichtet ? `<button type="button" class="gef" ${kl("smtpAus")}>E-Mail-Versand ausschalten</button>` : ""}</div>
      <div id="ad-smtp-meldung" role="status"></div></details>`;
}
// Auswahl „Anbieter“: füllt Host, Verschlüsselung und Port aus der Vorlage und zeigt ihren Hinweis; „Eigener Server“ lässt die Felder stehen.
function smtpVorlageWahl(id) {
  const v = SMTP_VORLAGEN.find(x => x.id === id);
  $("#ad-sv-hinweis").textContent = v ? v.hinweis : SMTP_EIGEN;
  $("#ad-sb").placeholder = v ? v.benutzer : "";
  if (!v) return;
  $("#ad-sh").value = v.host; $("#ad-sa").value = v.verschluesselung; $("#ad-sp").value = String(v.port);
}
// Feld, zu dem ein Fehlertext des Anmeldedienstes gehört (Fokus und Markierung dort); sonst der Server.
const SMTP_FEHLER_FELD = [["Port", "#ad-sp"], ["Verschlüsselung", "#ad-sa"], ["Benutzer", "#ad-sb"], ["Absender", "#ad-sab"], ["öffentliche Adresse", "#ad-su"], ["Passwort", "#ad-spw"]];
// Speichert die Einrichtung beim Anmeldedienst; das Passwort geht nur mit, wenn etwas eingetragen ist (leer behält das gespeicherte).
function smtpSpeichern() {
  const wert = id => $(id).value.trim();
  const daten = {host: wert("#ad-sh"), port: Number(wert("#ad-sp")) || 0, verschluesselung: $("#ad-sa").value, benutzer: wert("#ad-sb"),
    absender: wert("#ad-sab").toLowerCase(), basis: wert("#ad-su"), passwort: $("#ad-spw").value};
  adminSenden("anmeldedienst/admin/smtp", daten, "E-Mail-Versand gespeichert", "#ad-smtp-meldung", "", smtpFehlerFeld);
}
// Wählt nach einer Ablehnung das Feld zum Fehlertext (SMTP_FEHLER_FELD), sonst den Server.
function smtpFehlerFeld(text) { return (SMTP_FEHLER_FELD.find(([w]) => String(text).includes(w)) || [, "#ad-sh"])[1]; }
// Entfernt das gespeicherte SMTP-Passwort nach Rückfrage; danach gehen Mails nur, wenn der Server keine Anmeldung braucht.
async function smtpPasswortEntfernen() {
  if (await frage("Gespeichertes Passwort des Mail-Kontos löschen?", "Passwort löschen", true)) adminSenden("anmeldedienst/admin/smtp/passwort-entfernen", {}, "Passwort entfernt", "#ad-smtp-meldung");
}
// Schaltet den E-Mail-Versand nach Rückfrage aus: Einrichtung und Passwort sind danach weg, alles wie ohne SMTP.
async function smtpAus() {
  if (await frage("E-Mail-Versand ausschalten? Die Einrichtung samt Passwort wird gelöscht. Neue Personen brauchen dann keine Bestätigung per Mail mehr.", "E-Mail-Versand ausschalten", true)) adminSenden("anmeldedienst/admin/smtp/aus", {}, "E-Mail-Versand ausgeschaltet", "#ad-smtp-meldung");
}
// Karte „Personen verwalten“ in „Einstellungen“, nur für Admins hinter dem Anmeldedienst: Liste mit Sperren, Passwort zurücksetzen, Admin-Recht, Löschen,
// dazu der Schalter für „Neu anlegen“ und der Papierkorb. Alle Rechte prüft der Anmeldedienst; die Karte zeigt nur an.
async function adminKarte() {
  if (!PERSON || !ADMIN) return "";
  let d;
  try { const r = await fetch("anmeldedienst/personen", {headers: {"Accept": "application/json"}}); if (!r.ok) return ""; d = await r.json(); } catch (e) { return ""; }
  const zeile = (p, i) => `<div class="profil"><div class="zeile"><span>${esc(p.anzeige)} <small>${esc(p.benutzer)}${p.mail && p.mail !== p.benutzer ? ` · ${esc(p.mail)}` : ""}${p.admin ? " · Admin" : ""}${p.gesperrt ? " · gesperrt" : ""}${p.passwort_offen ? " · Passwort offen" : ""}${d.mail_versand && p.mail && !p.mail_bestaetigt ? " · E-Mail unbestätigt" : ""}${Number(p.geraete) ? ` · ${anzahl(Number(p.geraete), "Gerät", "Geräte")}` : ""}</small></span></div>
    <div class="knoepfe"><button type="button" ${kl("adminSperren", p.id, !p.gesperrt)}>${p.gesperrt ? "Entsperren" : "Sperren"}</button><button type="button" ${kl("adminPasswort", p.id, p.anzeige)}>Passwort zurücksetzen</button>
    <button type="button" ${kl("adminRolle", p.id, !p.admin)}>${p.admin ? "Admin-Recht nehmen" : "Zum Admin machen"}</button><button type="button" ${kl("adminSitzungenBeenden", p.id, p.anzeige)}>Überall abmelden</button><button type="button" class="gef" ${kl("adminLoeschen", p.id, p.anzeige)}>Löschen</button></div>
    <details class="auf"><summary>E-Mail-Adresse zum Anmelden</summary><label for="ad-m-${i}">E-Mail-Adresse (leer: keine)</label><input type="email" id="ad-m-${i}" maxlength="80" autocomplete="off" autocapitalize="none" spellcheck="false" value="${esc(p.mail || "")}">
      <div class="knoepfe"><button type="button" ${kl("adminMail", p.id, i)}>E-Mail speichern</button></div></details></div>`;
  const korb = (d.papierkorb || []).map((k, i) => `<div class="profil"><div class="zeile"><span>${esc(dateiNameAmStueck(k.name))} <small>${esc(korbDatum(k.datum))} · ${esc(korbGroesse(k.groesse))}</small></span></div>
    <label for="pk-b-${i}">Benutzername beim Wiederherstellen</label><input type="text" id="pk-b-${i}" maxlength="80" autocapitalize="none" spellcheck="false">
    <div class="knoepfe"><button type="button" ${kl("adminPapierkorbZurueck", k.name, i)}>Wiederherstellen</button><button type="button" class="gef" ${kl("adminPapierkorbLeeren", k.name, k.datum)}>Endgültig löschen</button></div></div>`).join("");
  return `<div class="card"><h2>Personen verwalten</h2>
    ${(d.personen || []).map(zeile).join("")}
    ${anmeldesperren(d.anmeldesperren)}
    ${neuAnlegen(d)}
    ${d.neu_anlegen_offen ? `<p class="hinweis">${NEU_ANLEGEN_OFFEN}</p>` : ""}
    ${d.neu_anlegen_grund ? `<p class="hinweis" role="status">${esc(d.neu_anlegen_grund)}</p>` : ""}
    <div class="zeile"><span>E-Mail-Versand</span>${d.mail_versand ? `<button type="button" ${kl("adminTestMail")}>Test-Mail an mich</button>` : ""}</div>
    <p class="hinweis">${d.mail_versand ? MAIL_VERSAND_AN : MAIL_VERSAND_AUS}</p>
    ${smtpEinrichtung(d.smtp_vorlagen, d.smtp)}
    ${passwortRegeln(d.passwort_regeln)}
    <h3 class="unter">Gelöschte Personen</h3>${korb || leerHtml(PERSONEN_KORB_LEER)}
    <div id="ad-meldung" role="status"></div></div>`;
}
// Teil „Neu anlegen“ der Verwaltung: Zustand (gesperrt, nur mit Einladung, für alle frei) mit Knöpfen für die beiden anderen; mit Einladung dazu
// die Zahl offener Codes und der Knopf für einen neuen. d: Antwort von GET /anmeldedienst/personen (ältere Anmeldedienste kennen keine Einladung).
function neuAnlegen(d) {
  const zustand = d.neu_anlegen_offen ? "offen" : d.neu_anlegen_einladung ? "einladung" : "zu";
  return `<div class="neu-anlegen"><div class="zeile"><span>„Neu anlegen“ auf der Anmeldeseite</span><b>${esc(NEU_ANLEGEN_ZUSTAND[zustand])}</b></div>
    <div class="knoepfe">${neuAnlegenKnopf(zustand, "zu", "Sperren")}${neuAnlegenKnopf(zustand, "einladung", "Nur mit Einladung")}${neuAnlegenKnopf(zustand, "offen", "Für alle freigeben")}</div></div>
    ${zustand === "einladung" ? `<p class="hinweis">${NEU_ANLEGEN_EINLADUNG} Offen: ${anzahl(Number(d.einladungen) || 0, "Code", "Codes")}.</p>
    <div class="knoepfe"><button type="button" ${kl("adminEinladung")}>Einladungs-Code erzeugen</button></div>` : ""}`;
}
// Knopf, der „Neu anlegen“ auf ziel schaltet; leer, wenn ziel schon gilt (zustand). text: fester Knopftext.
function neuAnlegenKnopf(zustand, ziel, text) {
  return zustand === ziel ? "" : `<button type="button" ${kl("adminNeuAnlegen", ziel === "offen", ziel === "einladung")}>${esc(text)}</button>`;
}
// Zeitpunkt in Sekunden seit 1970 (Anmeldedienst) deutsch als TT.MM.JJJJ HH:MM in der Zeit dieses Geräts (der Server läuft oft in UTC).
const sperreBis = s => { const d = new Date(Number(s) * 1000), z = n => String(n).padStart(2, "0"); return `${z(d.getDate())}.${z(d.getMonth() + 1)}.${d.getFullYear()} ${z(d.getHours())}:${z(d.getMinutes())}`; };
// Teil „Anmeldesperren“ der Verwaltung: je gesperrter Person „gesperrt bis“ und welche Sperre (Name an einer Adresse, alle Adressen), mit Knopf zum
// Aufheben; unbekannte Namen und gesperrte Adressen nur als Anzahl. s: anmeldesperren aus GET /anmeldedienst/personen (fehlt bei älteren Anmeldediensten).
function anmeldesperren(s) {
  const titel = `<h3 class="unter">Anmeldesperren</h3><p class="hinweis">${ANMELDESPERREN_HINWEIS}</p>`;
  if (!s) return titel + meldung(ANMELDESPERREN_FEHLER);
  const art = n => [n.name && "Name", n.gesamt && "alle Adressen"].filter(Boolean).join(" und ");
  const zeilen = (s.namen || []).map(n => `<div class="zeile"><span>${esc(n.anzeige)} <small>${esc(n.benutzer)} · gesperrt bis ${esc(sperreBis(n.bis))} · ${art(n)}</small></span>
    <button type="button" aria-label="Sperre von ${esc(n.anzeige)} aufheben" ${kl("adminSperreAufheben", n.id, n.anzeige)}>Sperre aufheben</button></div>`).join("");
  const rest = [Number(s.unbekannt) ? anzahl(Number(s.unbekannt), "unbekannter Name", "unbekannte Namen") : "", Number(s.adressen) ? anzahl(Number(s.adressen), "Adresse", "Adressen") : ""].filter(Boolean);
  return titel + (zeilen || leerHtml(ANMELDESPERREN_LEER)) + (rest.length ? `<p class="hinweis">Außerdem gesperrt: ${rest.join(", ")}.</p>` : "");
}
// Karte „Angemeldete Geräte“, nur hinter dem Anmeldedienst (Z5, 14.12.2026): Browser mit Anmeldung und Apps, die mit diesem Server synchronisieren,
// je mit grober Art, seit und zuletzt aktiv; „dieses Gerät“ steht zuerst und hat keinen Knopf (dafür gibt es „Abmelden“). Abmelden macht Sitzung oder
// Geräte-Schlüssel sofort ungültig. Kennungen sind zufällig, nie Schlüssel; alle Texte maskiert.
async function geraeteKarte() {
  if (!PERSON) return "";
  let d, fehler = "";
  try { const r = await fetch("anmeldedienst/sitzungen", {headers: {"Accept": "application/json"}}); d = await r.json().catch(() => ({})); if (!r.ok) fehler = d.fehler || GERAETE_FEHLER; }
  catch (e) { fehler = KEINE_VERBINDUNG_LADEN; }
  const eintraege = fehler ? [] : d.sitzungen || [], andere = eintraege.some(e => !e.dieses);
  // ohne App der Hinweis, wie man eine anmeldet (dieser Browser steht immer in der Liste)
  const liste = fehler ? meldung(fehler) : eintraege.map(sitzungZeile).join("") + (eintraege.some(e => e.typ === "app") ? "" : leerHtml(GERAETE_KEINS));
  return `<div class="card"><h2>Angemeldete Geräte</h2><p class="hinweis">${GERAETE_HINWEIS}</p>${liste}
    ${andere ? `<div class="knoepfe"><button type="button" class="gef" ${kl("ueberallAbmelden")}>${UEBERALL_ABMELDEN}</button></div>` : ""}<div id="gr-meldung" role="status"></div></div>`;
}
// Eine Zeile der Karte: App mit Namen und Art, Browser mit Art; darunter „Dieses Gerät“ (als Text, nicht nur farbig), seit und zuletzt aktiv.
function sitzungZeile(e) {
  const titel = e.typ === "app" ? `${e.name} (${e.art})` : e.art;
  const zeit = `angemeldet seit ${esc(geraetSeit(e.seit))}<br>zuletzt aktiv ${esc(geraetSeit(e.zuletzt))}`;   // zwei Zeilen: am Handy sonst mitten im Wort umbrochen
  const knopf = e.dieses ? "" : `<button type="button" class="gef" aria-label="${esc(titel)} abmelden" ${kl("geraetEntfernen", e.id, titel)}>Abmelden</button>`;
  return `<div class="zeile geraet"><span>${esc(titel)}<br><small>${e.dieses ? `<b>${DIESES_GERAET}</b> · ` : ""}${zeit}</small></span>${knopf}</div>`;
}
const GERAETE_HINWEIS = "Hier bist du angemeldet: Browser und Apps, die mit diesem Server synchronisieren. Ein neues Passwort meldet alle ab.";
const GERAETE_FEHLER = "Die angemeldeten Geräte ließen sich nicht laden.";
const GERAETE_KEINS = "Noch keine App angemeldet. In der Windows- oder Android-App unter Daten → Synchronisieren die Adresse dieses Servers mit Benutzername oder E-Mail und Passwort eintragen.";
const DIESES_GERAET = "Dieses Gerät";
const UEBERALL_ABMELDEN = "Alle anderen Geräte abmelden";
// Datum vom Anmeldedienst (JJJJ-MM-TT, mit Uhrzeit JJJJ-MM-TTTHH:MM) deutsch als TT.MM.JJJJ bzw. TT.MM.JJJJ HH:MM.
const geraetSeit = d => { const m = /^(\d{4})-(\d\d)-(\d\d)(?:T(\d\d:\d\d))?/.exec(String(d)); return m ? `${m[3]}.${m[2]}.${m[1]}${m[4] ? " " + m[4] : ""}` : String(d); };
// Meldet einen eigenen Eintrag (Browser oder App) beim Anmeldedienst ab, nach Rückfrage; eine App muss sich danach mit Passwort neu anmelden.
async function geraetEntfernen(id, name) {
  if (await frage(`${name} abmelden? Dort ist danach eine neue Anmeldung mit Passwort nötig.`, "Gerät abmelden", true)) adminSenden("anmeldedienst/sitzung-beenden", {id}, "Abgemeldet", "#gr-meldung");
}
// „Alle anderen Geräte abmelden“: alle anderen Browser und alle Apps der eigenen Person, nach Rückfrage; dieses Gerät bleibt angemeldet.
async function ueberallAbmelden() {
  if (await frage("Alle anderen Geräte abmelden? Alle anderen Browser und alle Apps brauchen danach eine neue Anmeldung mit Passwort. Dieses Gerät bleibt angemeldet.", UEBERALL_ABMELDEN, true)) adminSenden("anmeldedienst/sitzungen-beenden", {}, "Alle anderen Geräte abgemeldet", "#gr-meldung");
}
// Papierkorb: Datum vom Anmeldedienst (JJJJ-MM-TTTHH:MM) deutsch als TT.MM.JJJJ HH:MM.
const korbDatum = d => { const m = /^(\d{4})-(\d\d)-(\d\d)T(\d\d:\d\d)/.exec(String(d)); return m ? `${m[3]}.${m[2]}.${m[1]} ${m[4]}` : String(d); };
// Papierkorb: Größe in Bytes deutsch als KB oder MB mit Komma; geschütztes Leerzeichen, damit die Einheit nicht allein umbricht.
const korbGroesse = b => { const n = Number(b) || 0; return n >= 1048576 ? `${komma((n / 1048576).toFixed(1))} MB` : `${Math.max(1, Math.round(n / 1024))} KB`; };
// Schickt eine Aktion an den Anmeldedienst und zeichnet die Seite danach neu; Fehlertexte des Anmeldedienstes erscheinen maskiert im Meldungsfeld der Karte (box).
// Liefert der Anmeldedienst einen Einmal-Code (Kopf CODE_KOPF, nach Zurücksetzen und Wiederherstellen), zeigt das Blatt ihn danach einmal für wer.
// feld: Eingabefeld der Aktion (oder Funktion Fehlertext -> Feld); bei einem Fehler bekommt es Fokus und Markierung (die Meldung oben in der Karte läge am Handy weit weg).
// einladung: der Code ist ein Einladungs-Code (eigener Text im Blatt, dazu die Adresse zum Neu anlegen).
async function adminSenden(pfad, daten, erfolg, box = "#ad-meldung", wer = "", feld = "", einladung = false) {
  let r, d;
  try { r = await fetch(pfad, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(daten)}); d = await r.json().catch(() => ({})); }
  catch (e) { $(box).innerHTML = meldung(KEINE_VERBINDUNG); return; }
  const fehler = d.fehler || "Das ging nicht.", ziel = typeof feld === "function" ? feld(fehler) : feld;
  if (!r.ok) { if (ziel) formFehler($(box), fehler, {feld: $(ziel)}); else $(box).innerHTML = meldung(fehler); return; }
  const code = r.headers.get(CODE_KOPF);
  toast(d.hinweis ? `${erfolg}. ${d.hinweis}` : erfolg); await zeigen();
  if (code) codeBlatt(erfolg, wer, code, einladung);
}
// Kopf mit dem Einmal-Code (anmeldedienst.py CODE_KOPF); der Körper bleibt {"ok": true}, damit ältere Apps nicht brechen.
const CODE_KOPF = "X-Zeiterfassung-Code";
// Zeigt den Einmal-Code einmal im Blatt mit Kopierknopf. Der Code kommt nur per textContent ins Blatt; jedes Schließen (Fertig, Esc, Tipp daneben) leert es,
// damit er nicht unsichtbar im DOM bleibt. Ohne den Code kann die Person nach dem Zurücksetzen kein Passwort festlegen.
// einladung: Einladungs-Code für „Neu anlegen“ mit der Adresse der Seite dazu (Text und Adresse ebenfalls nur per textContent).
function codeBlatt(titel, wer, code, einladung = false) {
  blatt(`<h3>${esc(titel)}</h3>${wer ? `<p class="hinweis">${esc(wer)}</p>` : ""}<p>${einladung ? "Einladungs-Code:" : "Einmal-Code für die Person:"}</p><p class="ad-code" id="ad-code"></p>
    ${einladung ? `<p>Adresse: <b id="ad-code-adresse"></b></p><p>${EINLADUNG_TEXT}</p>`
      : "<p>Sie braucht ihn beim nächsten Anmelden, spätestens in 72 Stunden. Danach hier noch einmal „Passwort zurücksetzen“. Nach dem Schließen zeigt die App den Einmal-Code nicht noch einmal.</p>"}
    <div class="knoepfe"><button type="button" class="prim" id="ad-code-kopieren" aria-label="Code kopieren">Kopieren</button><button type="button" id="ad-code-fertig">Fertig</button></div>`);
  $("#ad-code").textContent = code;
  if (einladung) $("#ad-code-adresse").textContent = new URL("neu", document.baseURI).href;
  $("#ad-code-kopieren").onclick = codeKopieren;
  $("#ad-code-fertig").onclick = blattZu;
  blattZuRueck = () => { $("#blatt-inh").replaceChildren(); return false; };
}
// Kopiert den Einmal-Code; ohne Zugriff auf die Zwischenablage (Seite nicht über HTTPS) wird er markiert, damit die Person ihn selbst kopiert.
async function codeKopieren() {
  try { await navigator.clipboard.writeText($("#ad-code").textContent); toast("Code kopiert."); }
  catch (e) { getSelection().selectAllChildren($("#ad-code")); toast("Kopieren ging nicht. Der Code ist markiert, bitte selbst kopieren."); }
}
// Löscht eine Person (Dienst stoppt, Daten unter „Gelöschte Personen“), nach Rückfrage.
async function adminLoeschen(id, name) {
  if (await frage(`${name} löschen? Der Zugang verschwindet, die Daten liegen danach unter „Gelöschte Personen“.`, ZUGANG_LOESCHEN, true)) adminSenden("anmeldedienst/admin/loeschen", {id}, "Gelöscht");
}
// Setzt das Passwort einer Person auf „beim nächsten Anmelden festlegen“ (der Admin sieht nie ein Passwort, nur den Einmal-Code dafür).
async function adminPasswort(id, wer) { adminSenden("anmeldedienst/admin/passwort-zuruecksetzen", {id}, "Passwort zurückgesetzt", undefined, wer); }
// Beendet alle Browser-Sitzungen und Geräte einer Person (sie muss sich überall neu anmelden), nach Rückfrage.
async function adminSitzungenBeenden(id, name) {
  if (await frage(`${name} überall abmelden? Alle Browser und Apps dieser Person brauchen danach eine neue Anmeldung mit Passwort.`, "Überall abmelden", true)) adminSenden("anmeldedienst/admin/sitzungen-beenden", {id}, "Überall abgemeldet");
}
// Hebt nach Rückfrage die Anmeldesperre (zu viele Fehlversuche) für alle Namen einer Person auf; Sperren einzelner Adressen bleiben.
async function adminSperreAufheben(id, name) {
  if (await frage(`Anmeldesperre von ${name} aufheben?\n\n${ANMELDESPERRE_FOLGE}`, "Sperre aufheben")) adminSenden("anmeldedienst/admin/anmeldesperre-aufheben", {id}, "Sperre aufgehoben");
}
// Sperrt oder entsperrt eine Person, ohne Daten zu löschen.
async function adminSperren(id, gesperrt) { adminSenden("anmeldedienst/admin/sperren", {id, gesperrt}, gesperrt ? "Gesperrt" : "Entsperrt"); }
// Setzt oder entfernt (leer) die E-Mail-Adresse, mit der sich eine Person auch anmelden kann; Form und Eindeutigkeit prüft der Anmeldedienst.
async function adminMail(id, i) { adminSenden("anmeldedienst/admin/mail", {id, mail: $(`#ad-m-${i}`).value.trim().toLowerCase()}, "E-Mail-Adresse gespeichert", undefined, "", `#ad-m-${i}`); }
// Schickt eine Test-Mail an die eigene bestätigte Adresse; der Anmeldedienst meldet, ob der SMTP-Server sie angenommen hat.
async function adminTestMail() { adminSenden("anmeldedienst/admin/test-mail", {}, "Test-Mail verschickt"); }
// Gibt oder nimmt das Admin-Recht (den letzten Admin schützt der Anmeldedienst).
async function adminRolle(id, admin) { adminSenden("anmeldedienst/admin/rolle", {id, admin}, admin ? "Ist jetzt Admin" : "Admin-Recht genommen"); }
// Schaltet „Neu anlegen“ auf der Anmeldeseite frei, auf „nur mit Einladung“ oder sperrt es.
async function adminNeuAnlegen(offen, einladung) {
  adminSenden("anmeldedienst/admin/neu-anlegen", {offen, einladung}, offen ? "Neu anlegen ist frei" : einladung ? "Neu anlegen nur mit Einladung" : "Neu anlegen ist gesperrt");
}
// Erzeugt einen Einladungs-Code; das Blatt zeigt ihn einmal mit der Adresse zum Neu anlegen.
async function adminEinladung() { adminSenden("anmeldedienst/admin/einladung", {}, "Einladungs-Code erzeugt", undefined, "", "", true); }
// Speichert die Passwort-Regeln; Grenzen und Werte prüft der Anmeldedienst (eine falsche Länge kommt als Meldung am Feld zurück).
async function adminPasswortRegeln() {
  const regeln = {min: Number($("#ad-pw-min").value)};
  for (const [k] of PW_ARTEN) regeln[k] = $(`#ad-pw-${k}`).checked;
  adminSenden("anmeldedienst/admin/passwort-regeln", regeln, "Passwort-Regeln gespeichert", undefined, "", "#ad-pw-min");
}
// Löscht einen Eintrag im Papierkorb endgültig, nach Rückfrage.
async function adminPapierkorbLeeren(name, datum) {
  if (await frage(`Person aus dem Papierkorb endgültig löschen?\n\nGelöscht am ${korbDatum(datum)}. Das lässt sich nicht rückgängig machen.`, "Person endgültig löschen", true)) adminSenden("anmeldedienst/admin/papierkorb/leeren", {name}, "Endgültig gelöscht");
}
// Stellt einen Eintrag aus dem Papierkorb als neue Person wieder her (Passwort mit Einmal-Code beim ersten Anmelden).
async function adminPapierkorbZurueck(name, i) {
  const benutzer = ($(`#pk-b-${i}`).value || "").trim().toLowerCase();
  if (!benutzer) { formFehler($("#ad-meldung"), "Bitte einen Benutzernamen eingeben.", {feld: $(`#pk-b-${i}`)}); return; }
  adminSenden("anmeldedienst/admin/papierkorb/zurueck", {name, benutzer}, "Wiederhergestellt", undefined, benutzer);
}
const SYNC_GERAET_ADRESSE = "#/sync/geraet";   // Eintrag dieses Geräts auf der Seite Synchronisieren (dort Abschnitt SYNC_ZUM_GERAET)
const FASSUNG_FERN = "Windows-App, vom Handy bedient";   // freigegebene Oberfläche: Die Daten gehören dem Rechner, eine eigene Kennung hat das Handy hier nicht
// Karte „Dieses Gerät“ oben auf „Geräte und Anmeldung“ (Auftrag 29.11.2026): Geräte-ID, Name und Fassung. Die ID springt zur Seite Synchronisieren auf
// den Eintrag dieses Geräts (#/sync/geraet), auch ohne eingerichteten Sync; ist die Seite abgeschaltet, steht sie ohne Sprung da. s: Antwort von
// GET /api/abgleich (nur Kennung und Gerätename beim Server, nie ein Schlüssel) oder null (dann nur die Fassung). Alle Werte maskiert.
function eigenesGeraetKarte(s) {
  const e = s?.dieses_geraet, anm = s?.server_anmeldung;
  const fassung = s?.fern ? FASSUNG_FERN : FASSUNG_NAMEN[s?.plattform || PLATTFORM] || FASSUNG_NAMEN.browser;
  const name = e?.eigener_name || (anm?.angemeldet && anm.geraet) || (e ? geraetName(e) : "");   // eigener Name (Seite Synchronisieren) vor dem Namen beim Server
  // Mit Sprung ist die ganze Zeile das Ziel: Wert fett wie Name und Fassung, dazu der Pfeil (D31)
  const id = !e ? "" : navWeg("sync") ? `<div class="zeile"><span>Geräte-ID</span><b>${esc(e.kurz)}</b></div>`
    : `<a class="zeile ziel" href="${SYNC_GERAET_ADRESSE}" aria-label="Geräte-ID ${esc(e.kurz)}: auf der Seite Synchronisieren zeigen"><span>Geräte-ID</span><b>${esc(e.kurz)}</b></a>`;
  return `<div class="card"><h2>Dieses Gerät</h2>
    ${id}${name ? `<div class="zeile"><span>Name</span><b>${esc(name)}</b></div>` : ""}
    <div class="zeile"><span>Fassung</span><b>${esc(fassung)}</b></div></div>`;
}
const GERAETE_LEER = "Anmeldung und Geräteliste gibt es nur, wenn die App über einen Server mit Anmeldung läuft.";   // A11: die Unterseite bleibt in der Liste
// Karte unter Einstellungen › Geräte und Anmeldung, die das Blatt öffnet.
const umzugKarte = () => `<div class="card"><h2>${UMZUG_TITEL}</h2><p class="hinweis">Neues Handy, neuer Rechner oder Web-App: Synchronisieren oder Sicherung führt dich hin.</p>
  <div class="knoepfe"><button type="button" ${kl("umzugBlatt")}>Umzug starten</button></div></div>`;
// Unterseite „Geräte und Anmeldung“: oben immer „Dieses Gerät“, dann Person, Angemeldete Geräte und Personen verwalten (Anmeldedienst);
// ohne diese der Hinweis; unten die Karte zum Umzug.
async function einstGeraete() {
  const sync = await api("GET", "/abgleich").catch(() => null);
  const html = personKarte() + await geraeteKarte() + await adminKarte();
  return eigenesGeraetKarte(sync) + (html || `<div class="card">${leerHtml(GERAETE_LEER)}</div>`) + umzugKarte();
}
