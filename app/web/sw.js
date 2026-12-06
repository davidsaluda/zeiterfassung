"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Dienst-Skript der Web-App auf dem eigenen Server: hält die Oberfläche im Gerät bereit, damit die App vom Home-Bildschirm auch ohne Verbindung
// startet und den letzten Stand zeigt. Geladen wird immer zuerst vom Server (eine neue Version kommt sofort an), nur ohne Verbindung aus dem Gerät.
// Die Daten (api/) fasst das Skript nicht an: nichts davon wird zwischengespeichert, Eintragen geht nur mit Verbindung.
const LAGER = "zeiterfassung-oberflaeche";
const DATEIEN = ["", "browserpruefung.js", "buendel.js", "buendel.css", "icon.svg", "icon-180.png", "manifest.webmanifest"];   // Skripte und Stile als zwei Bündel (server.buendel_der_oberflaeche), davor die Vorab-Prüfung (buendel.VORAB)
const BASIS = new URL("./", self.location.href).pathname;

self.addEventListener("install", ev => ev.waitUntil(caches.open(LAGER).then(l => l.addAll(DATEIEN.map(d => BASIS + d))).then(() => self.skipWaiting())));
self.addEventListener("activate", ev => ev.waitUntil(self.clients.claim()));

self.addEventListener("fetch", ev => {
  const url = new URL(ev.request.url), datei = url.pathname.slice(BASIS.length);
  if (ev.request.method !== "GET" || url.origin !== self.location.origin || datei.startsWith("api/") || datei === "health") return;
  if (!DATEIEN.includes(datei)) return;
  const name = BASIS + datei;                                  // ohne die Versions-Kennung (?v=…): im Gerät liegt je Datei nur die neueste Fassung
  ev.respondWith(fetch(ev.request).then(antwort => {
    if (antwort.ok) { const kopie = antwort.clone(); caches.open(LAGER).then(l => l.put(name, kopie)); }
    return antwort;
  }, () => caches.open(LAGER).then(l => l.match(name)).then(a => a || Response.error())));
});
