"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Reiter-Leiste unter dem Titel (#reiter, aufbau.md 3): WAI-ARIA-Tabs mit manueller Aktivierung, weil jeder Wechsel Daten lädt und die Adresse ändert.
const REITER_ID = "reiter-";
// Zeichnet die Leiste für den Bereich der Seite. Unter 2 sichtbaren Reitern keine Leiste. Neu aufgebaut wird nur, wenn sich Bereich oder Reiter ändern,
// sonst nur die Wahl umgestellt: So bleibt der Tastatur-Fokus beim Neuzeichnen auf dem Reiter. HTML nur aus festen Konstanten (BEREICHE).
function reiterZeichnen(seite) {
  const leiste = $("#reiter"), [b] = bereichVon(seite), reiter = reiterSichtbar(b);
  const kennung = b + ":" + reiter.map(([s]) => s).join(",");
  if (reiter.length < 2) { leiste.hidden = true; leiste.innerHTML = ""; leiste.dataset.kennung = ""; return; }
  if (leiste.dataset.kennung !== kennung) {
    leiste.innerHTML = reiter.map(([s, text]) => `<button type="button" role="tab" id="${REITER_ID}${s}" aria-controls="reiter-inhalt">${text}</button>`).join("");
    leiste.dataset.kennung = kennung;
  }
  leiste.setAttribute("aria-label", bereichName(b));
  leiste.hidden = false;
  leiste.querySelectorAll("[role=tab]").forEach(k => {
    const an = k.id === REITER_ID + seite;
    k.setAttribute("aria-selected", an); k.tabIndex = an ? 0 : -1; k.classList.toggle("on", an);
  });
}
// Legt den Seiteninhalt bei sichtbarer Leiste in das Feld, auf das die Reiter zeigen (aria-controls); ohne Leiste unverändert.
function reiterHuelle(html) {
  const leiste = $("#reiter");
  return leiste.hidden ? html : `<div role="tabpanel" id="reiter-inhalt" aria-labelledby="${leiste.querySelector("[aria-selected=true]")?.id || ""}">${html}</div>`;
}
// Wählt einen Reiter: merkt ihn für diese Sitzung und wechselt die Adresse. Beim schon gewählten Reiter passiert nichts.
function reiterWaehlen(knopf) {
  if (knopf.getAttribute("aria-selected") === "true") return;
  const seite = knopf.id.slice(REITER_ID.length);
  REITER_ZULETZT[bereichVon(seite)[0]] = seite;
  location.hash = seitenAdresse(seite);
}
// Klick oder Tippen in der Leiste.
function reiterKlick(e) {
  const knopf = e.target.closest("[role=tab]");
  if (knopf) reiterWaehlen(knopf);
}
// Tastatur in der Leiste: ←/→ (am Ende weiter vorn bzw. hinten), Pos1 und Ende bewegen nur den Fokus; Enter und Leertaste wählen.
// Die Taste geht nicht weiter an den globalen Griff (Monat blättern).
function reiterTaste(e) {
  const reiter = [...$("#reiter").querySelectorAll("[role=tab]")], i = reiter.indexOf(document.activeElement);
  if (i < 0) return;
  const ziel = {ArrowLeft: i - 1, ArrowRight: i + 1, Home: 0, End: reiter.length - 1}[e.key];
  if (ziel !== undefined) reiter[(ziel + reiter.length) % reiter.length].focus();
  else if (e.key === "Enter" || e.key === " ") reiterWaehlen(reiter[i]);
  else return;
  e.preventDefault(); e.stopPropagation();
}
