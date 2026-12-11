"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Anzeige von Dauern im Format der Regel „zeitformat“ (7:30 oder 7,50). Uhrzeiten und Eingabefelder bleiben hh:mm.
const ZEITFORMAT_DEZIMAL = "dezimal";
const MINUTEN_JE_STUNDE = 60;
const HUNDERTSTEL = 100;
// Dauer in Minuten als Text: „hhmm“ wie hhmm (07:30), „dezimal“ als Stunden mit zwei Stellen und Komma (7,50).
// Eingaben: m ganze Minuten (auch negativ), vorz true setzt „+“ vor positive Werte (Salden). Gerundet wird kaufmännisch vom Betrag,
// wie zeit.fmt_dauer im Server (ROUND_HALF_UP); Summen also immer erst in Minuten bilden, dann einmal formatieren.
function zeitText(m, vorz) {
  if (KONFIG.zeitformat !== ZEITFORMAT_DEZIMAL) return hhmm(m, vorz);
  const h = Math.round(Math.abs(m) * HUNDERTSTEL / MINUTEN_JE_STUNDE);     // ganze Zahlen: Math.round rundet .5 auf, also wie ROUND_HALF_UP
  return (m < 0 ? "−" : (vorz && m > 0 ? "+" : "")) + Math.floor(h / HUNDERTSTEL) + "," + pad(h % HUNDERTSTEL);
}
// Minuten aus „6:30“, „6,5“ oder „6“ (Summe der Stunden je Tag, Einträge ohne Uhrzeit der Seite Tag, auch aus zeitText); was sich nicht lesen lässt, ergibt NaN (prüfen tut der Server).
function dauerMinuten(t) {
  const m = /^(\d{1,2}):([0-5]\d)$/.exec(t);
  if (m) return +m[1] * 60 + +m[2];
  return /^\d{1,2}([.,]\d+)?$/.test(t) ? Math.round(parseFloat(t.replace(",", ".")) * 60) : NaN;
}

// ---- Eingabe von Uhrzeit und Dauer (U1, Plan 09.12.2026): Am Handy fehlt der Doppelpunkt auf der Zifferntastatur, daher liest die Oberfläche Kurzformen
// und schreibt sie beim Verlassen des Felds als hh:mm zurück (feldNormieren in anlauf.js, Felder mit data-zeit="uhr", "dauer" oder "stunden"). Der Kern
// (zeit.parse_hhmm) bleibt streng; was hier mehrdeutig ist, bleibt unverändert stehen und wird dort abgelehnt.
const UHR_HOECHSTENS = 47;                     // Gehen nach Mitternacht bis 47:59 (wie parse_hhmm mit max_std 47)
const ZEIT_KURZFORM = " Kurz geht auch: 830 für 08:30, 8 für 08:00.";
const DAUER_KURZFORM = " Kurz geht auch: 30 für 00:30, 130 oder 1,5 für 01:30.";
// Stunden und Minuten als hh:mm, wenn beide lesbar sind (Minuten bis 59, Stunden bis UHR_HOECHSTENS), sonst null.
const uhrAus = (h, m) => +m < MINUTEN_JE_STUNDE && +h <= UHR_HOECHSTENS ? pad(+h) + ":" + pad(+m) : null;
// Uhrzeit aus einer freien Eingabe als hh:mm: „8:30“, „830“, „0830“, „8.30“, „8,30“ und „8“ ergeben 08:30 bzw. 08:00; Unlesbares („83“, „960“, „8.3“) bleibt unverändert.
function zeitNorm(t) {
  const s = String(t || "").trim(), m = /^(\d{1,2})[:.,](\d{2})$/.exec(s) || /^(\d{1,2})(\d{2})$/.exec(s) || /^(\d{1,2})()$/.exec(s);
  return !s ? "" : (m && uhrAus(m[1], m[2] || 0)) || s;
}
// Dauer aus einer freien Eingabe als hh:mm: „1:30“, „130“ und „1,5“/„1.5“ (eine Nachkommastelle, Stunden) ergeben 01:30, „30“ (bis zwei Ziffern: Minuten)
// 00:30. Zwei Nachkommastellen („8,30“: 8:30 oder 8,3 Stunden?) und Unlesbares bleiben unverändert.
function dauerNorm(t) {
  const s = String(t || "").trim();
  if (!s) return "";
  const hm = /^(\d{1,2}):(\d{2})$/.exec(s) || /^(\d{1,2})(\d{2})$/.exec(s), dez = dezimalStunden(s);
  if (hm) return uhrAus(hm[1], hm[2]) || s;
  if (dez) return dez;
  return /^\d{1,2}$/.test(s) ? hhmm(+s) : s;
}
// „1,5“ oder „1.5“ (eine Nachkommastelle) als Stunden in hh:mm (01:30), sonst null.
function dezimalStunden(s) {
  const dez = /^(\d{1,2})[.,](\d)$/.exec(s);
  return dez ? hhmm(+dez[1] * MINUTEN_JE_STUNDE + +dez[2] * MINUTEN_JE_STUNDE / 10) : null;
}
// Zwei Nachkommastellen („7,25“: 07:15 oder 07:25?) sind bei Stunden mehrdeutig.
const ZWEI_NACHKOMMASTELLEN = /^\d{1,2}[.,]\d{2}$/;
// Stunden-Menge (Tagesgrenze, Pausenschwelle, Stunden HO/Büro, Dienstbefreiung) als hh:mm: wie eine Uhrzeit („10“ → 10:00, nicht 00:10 wie eine Dauer),
// dazu „9,5“ → 09:30; zwei Nachkommastellen bleiben unverändert (der Kern lehnt sie ab).
function stundenNorm(t) {
  const s = String(t || "").trim();
  return ZWEI_NACHKOMMASTELLEN.test(s) ? s : dezimalStunden(s) || zeitNorm(s);
}
// Ist das Feld eine Dauer (data-zeit="dauer")? Uhrzeit- und Stundenfelder nennen in der Meldung die Kurzform der Uhrzeit.
const istDauerFeld = f => f.dataset?.zeit === "dauer";
const NORM_JE_ART = {dauer: dauerNorm, stunden: stundenNorm};
// Wert eines Zeit-, Dauer- oder Stundenfelds normalisiert (nach data-zeit; ohne Angabe wie eine Uhrzeit).
const feldWert = f => (NORM_JE_ART[f.dataset?.zeit] || zeitNorm)(f.value);
// Meldung zu einem abgelehnten Feld mit der passenden Kurzform dahinter.
const mitKurzform = (f, text) => text + (istDauerFeld(f) ? DAUER_KURZFORM : ZEIT_KURZFORM);
const ZEIT_FORMAT = "hh:mm";                   // Meldungen des Dienstes zum Format nennen es („Pausenregel: Arbeitszeit als hh:mm“, konfig._minuten)
// Meldung zu einem Feld, das der Dienst im Text nennt: bei einem Zeitfeld und einem Formatfehler mit Kurzform dahinter, sonst unverändert.
const kurzformBeiFormat = (f, text) => f?.dataset?.zeit && text.includes(ZEIT_FORMAT) ? mitKurzform(f, text) : text;
