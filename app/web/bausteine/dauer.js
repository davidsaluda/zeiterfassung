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
