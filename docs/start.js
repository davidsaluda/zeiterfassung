"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Start der eigenständigen Web-App: Dienst-Skript (sw.js) anmelden, Rechenkern (kern.js) starten, dann die gewohnte Oberfläche (die Skripte aus index.html) laden.
// Die Oberfläche fragt wie immer „api/…“. Das Dienst-Skript fängt diese Anfragen ab und gibt sie hierher; von hier gehen sie an den Rechenkern.
// Nichts davon verlässt das Gerät.
(() => {
  const VERSION = new URL(document.currentScript.src).searchParams.get("v") || "";
  const SKRIPTE = (document.body.dataset.skripte || "").split(" ").filter(Boolean);   // Skripte der Oberfläche in Ladereihenfolge (web_bauen.startseite)
  const LADEFEHLER = "Die Oberfläche lässt sich nicht laden.";
  const ERSTER_START = "Die App wird einmalig auf dieses Gerät geladen. Danach startet sie auch ohne Internet.";
  const NICHT_ANGEMELDET = "Deine Anmeldung ist abgelaufen. Tippe auf „Anmelden“ und melde dich neu an. Deine Einträge bleiben auf diesem Gerät.";
  const START_FEHLER = "Die App lässt sich gerade nicht starten. Beim ersten Start braucht sie eine Verbindung zum Internet. Bitte neu laden.";
  const NICHT_BEREIT = "Die App ist nicht bereit. Bitte die Seite neu laden.";
  // Merker an <html>, solange der Rechenkern lädt: Die Oberfläche zeigt dann die gemerkte Seite als Vorschau (grundlage.js KERN_LAEDT).
  const KERN_LAEDT = "laedt";
  const TAFEL_AUS = "aus";                    // Starttafel bis zum Start ausgeblendet, nicht entfernt: halt() und der Start-Wächter schreiben noch hinein; nach dem Start entfernt, halt() hängt sie bei Bedarf wieder an
  const TAFEL_FEHLER = "fehler";              // Klasse der Tafel bei einer Meldung; blatt.js (blattSperre) liest sie, damit ein Blatt die Sperre nicht aufhebt
  const WARTET = "wartet";                    // an das Dienst-Skript (sw.js): Der Rechenkern lädt noch
  const PERSON_MUSTER = /^[0-9a-z-]{1,40}$/;                 // IDs des Anmeldedienstes; dasselbe Muster prüft kern.js
  const MERKER_ANMELDUNG = "ho_mit_anmeldung";
  const MERKER_ALT = "ho_person";                            // merkt sich die Oberfläche (grundlage.js) schon länger: Geräte von vor dem Update haben nur diesen
  const WEITER = "weiter";                                   // Bitte an ein wartendes Dienst-Skript, zu übernehmen (sw.js)
  const UEBERNAHME_MS = 8000;
  const LADEN_HOECHSTENS_MS = 5000, LADERUHE_MS = 300;       // siehe geladen()
  // Ein Folgestart dauert sonst wenige Sekunden. Hängt er (Netz ohne Antwort), stünde die Person ohne Ausweg vor der Starttafel.
  const START_WAECHTER_MS = 25000;
  const START_ZU_LANG = "Der Start dauert zu lange. Bitte neu laden.";
  const KERN_ABGESTUERZT = "Die App ist abgestürzt. Bitte neu laden.";
  // Erster Start nach dem Einrichten des Dienst-Skripts: Pyodide ohne Code-Cache, app.zip und Import. Am PC rund 18 s, auf schwachen Handys
  // deutlich länger; mit der Frist des Folgestarts liefe dort ein gesunder Start ins Neuladen und in die rote Meldung.
  const ERSTSTART_MS = 120000;
  // Der erste Start lädt rund 9 MB, bei langsamem Mobilfunk auch länger als der Wächter: kein Fehler, nur der Ausweg „Neu laden“.
  const ERSTER_START_LANG = "Das Laden dauert länger als üblich. Bei sehr langsamer Verbindung weiter warten, sonst neu laden.";
  // Ein einmaliger Hänger (Fehler 19.12.2026: Web-App 180 s ohne Übersicht, einzeln wiederholt grün) löst sich mit einem neuen Laden. Der Start lädt
  // deshalb einmal selbst neu (auch ohne Person am Gerät); der Merker in der Sitzung verhindert eine Schleife, beim zweiten Hänger kommt die Meldung.
  const MERKER_NEU_GELADEN = "ho_start_neu";
  const MERKER_KERN_ABSTURZ = "ho_kern_absturz", KERN_NEULADEN_FRIST_MS = 30000;   // Zeitpunkt des letzten Neuladens nach einem Absturz des Rechenkerns
  const REGISTER_MS = 15000;                 // register() lädt beim ersten Start nur sw.js (wenige KB): Antwortet das Netz nicht, melden statt warten
  let waechter = 0;
  const tafel = document.createElement("div");
  tafel.id = "start";
  tafel.setAttribute("role", "status");
  tafel.innerHTML = '<img src="icon.svg" alt="" width="84" height="84"><b>Zeiterfassung</b><p id="start-text">wird gestartet …</p><div id="start-knopf"></div>';
  document.body.appendChild(tafel);
  // Sperrt die Seite hinter der Starttafel (inert), solange eine Meldung davor steht: Sonst erreichen Tab und Screenreader die verdeckte Seite.
  const seiteSperren = an => { for (const k of document.body.children) if (k !== tafel) k.inert = an; };
  // Setzt den Text auf der Starttafel.
  const text = t => { tafel.querySelector("#start-text").textContent = t; };
  // Zeigt einen Fehler auf der Starttafel mit einem Knopf (ohne Angabe „Neu laden“, sonst Beschriftung und Aktion); knopf === false lässt ihn weg.
  function halt(meldung, knopf = "Neu laden", aktion = () => location.reload()) {
    clearTimeout(waechter);                                  // eine genauere Meldung bleibt stehen
    tafel.classList.remove(TAFEL_AUS);                       // auch über einer Vorschau: sonst stünde sie ohne Ausweg gesperrt
    if (!tafel.isConnected) document.body.appendChild(tafel);   // nach dem Start ist sie entfernt: Ein Absturz des Rechenkerns zeigte sonst nichts
    tafel.classList.add(TAFEL_FEHLER);
    seiteSperren(true);
    text(meldung);
    if (knopf !== false) { knopfSetzen(knopf, aktion); tafel.querySelector("button").focus(); }   // Tastatur und Screenreader: sonst bliebe der Fokus auf der verdeckten Seite
  }
  // Setzt den einen Knopf der Starttafel mit Beschriftung und Aktion.
  function knopfSetzen(knopf, aktion) {
    const b = document.createElement("button");
    b.textContent = knopf;
    b.onclick = aktion;
    tafel.querySelector("#start-knopf").replaceChildren(b);
  }

  let kern, nr = 0;
  const offen = new Map();
  // Schickt eine Nachricht an den Rechenkern und liefert dessen Antwort mit gleicher Nummer.
  function anKern(nachricht, weitergeben) {
    return new Promise(ok => { const n = ++nr; offen.set(n, ok); kern.postMessage({ nr: n, ...nachricht }, weitergeben || []); });
  }
  // Fehler im Rechenkern nach dem Start: höchstens einmal je KERN_NEULADEN_FRIST_MS neu laden (Eingaben gehen sonst verloren, ein wiederkehrender Fehler
  // wäre eine Schleife), sonst die Meldung mit Knopf.
  function kernAbgestuerzt() {
    try {
      const zuletzt = Number(sessionStorage.getItem(EIGEN + MERKER_KERN_ABSTURZ));
      if (!zuletzt || Date.now() - zuletzt > KERN_NEULADEN_FRIST_MS) { sessionStorage.setItem(EIGEN + MERKER_KERN_ABSTURZ, String(Date.now())); return location.reload(); }
    } catch (e) {}
    halt(KERN_ABGESTUERZT);
  }
  // Startet den Rechenkern als Arbeitsfaden (kern.js) mit dem Datenordner der Person ("" ohne Anmeldedienst);
  // fertig, sobald er „bereit“ meldet, Fehler bei „fehler“. Stürzt er danach ab, bliebe jede wartende Anfrage ohne Antwort: die Seite lädt neu.
  function kernStarten(person) {
    return new Promise((ok, fehler) => {
      let gestartet = false;
      kern = new Worker("kern.js?v=" + VERSION + (person ? "&p=" + person : ""), { type: "module" });
      kern.onerror = e => gestartet ? kernAbgestuerzt() : fehler(new Error(e.message || "Der Rechenkern lässt sich nicht laden."));
      kern.onmessage = ev => {
        const d = ev.data;
        if (d.art === "bereit") { gestartet = true; return ok(d.ms); }
        if (d.art === "fehler") return fehler(new Error(d.text));
        const fertig = offen.get(d.nr);
        offen.delete(d.nr);
        if (fertig) fertig(d);
      };
    });
  }
  // Anfragen der Oberfläche kommen vom Dienst-Skript: beantworten, sobald der Rechenkern läuft.
  // Hat sich inzwischen in einem anderen Tab eine andere Person angemeldet (oder abgemeldet), nichts mehr beantworten und neu starten:
  // Sonst tauschte der Sync dieses Fensters mit der Sitzung der anderen Person und ihre Dateien landeten im falschen Datenordner.
  // Solange der Rechenkern noch lädt oder eine andere Anfrage abarbeitet (z. B. einen Sync, er rechnet der Reihe nach), meldet WARTET dem Dienst-Skript,
  // dass die Anfrage länger warten darf als ein normales Lesen (sw.js WARTEN_GET_MS).
  function anfragenAnnehmen(bereit, person) {
    let laeuft = false;
    bereit.then(() => { laeuft = true; }, () => {});
    navigator.serviceWorker.addEventListener("message", async ev => {
      const d = ev.data, zurueck = ev.ports[0];
      if (!d || d.art !== "anfrage" || !zurueck) return;
      try {
        if (!laeuft || offen.size) zurueck.postMessage(WARTET);
        await bereit;
        if (personFeststellen() !== person) { zurueck.postMessage({ fehler: NICHT_BEREIT }); location.reload(); return; }
        const a = await anKern({ methode: d.methode, pfad: d.pfad, typ: d.typ, cookie: kekse(), koerper: d.koerper }, d.koerper ? [d.koerper] : []);
        zurueck.postMessage(a, a.koerper ? [a.koerper] : []);
      } catch (e) { zurueck.postMessage({ fehler: NICHT_BEREIT }); }
    });
    navigator.serviceWorker.startMessages();
  }
  // In einem Unterordner (…/mobil/ auf dem eigenen Server) teilt sich die App den Speicher mit der Seite darüber: Sie benutzt eigene Namen
  // (der Ort vor jedem Speicher-Schlüssel, siehe EIGEN der Oberfläche).
  const ORT = location.pathname.replace(/[^/]*$/, ""), EIGEN = ORT === "/" ? "" : ORT;
  // Die Web-App setzt keine Cookies (der Browser schickte sie an den Anbieter der Seite). Die Einstellungen für den Rechenkern (Demo, Akzentfarbe)
  // legt die Oberfläche unter dieser Vorsilbe in den Speicher (einstellungKeks und KEKS_SPEICHER in grundlage.js).
  const KEKS_SPEICHER = "keks_";
  const FRUEHERE_KEKSE = ["ho_demo", "ho_akzent_hex"];      // legten frühere Fassungen als Cookie ab (im Unterordner mit „m_“)
  // Liefert den Cookie-Text für den Rechenkern aus den Einstellungen im Speicher; server.py liest dieselben Namen wie aus einem Cookie.
  function kekse() {
    const vorsilbe = EIGEN + KEKS_SPEICHER;
    try {
      return Object.keys(localStorage).filter(k => k.startsWith(vorsilbe) && localStorage.getItem(k))
        .map(k => k.slice(vorsilbe.length) + "=" + localStorage.getItem(k)).join("; ");
    } catch (e) { return ""; }
  }
  // Umstieg: Einstellungen, die eine frühere Fassung als Cookie abgelegt hat, einmal in den Speicher übernehmen (ein neuerer Wert dort gilt) und das Cookie löschen.
  // Läuft vor der ersten Anfrage: Sonst sähe eine Person in der Demo nach dem Update kurz ihre echten Daten.
  function alteKekseUebernehmen() {
    const vor = EIGEN ? "m_" : "", sicher = location.protocol === "https:" ? "; Secure" : "";
    for (const name of FRUEHERE_KEKSE) {
      const wert = (document.cookie.match(new RegExp("(?:^|; )" + vor + name + "=([^;]*)")) || [])[1];
      if (wert === undefined) continue;
      try { if (localStorage.getItem(EIGEN + KEKS_SPEICHER + name) === null) localStorage.setItem(EIGEN + KEKS_SPEICHER + name, wert); } catch (e) { continue; }   // ohne Speicher bleibt das Cookie
      document.cookie = vor + name + "=; path=" + ORT + "; max-age=0" + sicher;
    }
  }
  // Hinter dem Anmeldedienst teilen sich alle, die sich in diesem Browser anmelden, diese Adresse und damit den Speicher.
  // Deshalb bekommt jede Person ihren eigenen Datenordner, benannt nach ihrer ID (Cookie ho_person des Anmeldedienstes, kein Geheimnis).
  // Läuft die Anmeldung ab, fehlt das Cookie: Dann startet die App nicht, statt in den gemeinsamen Ordner auszuweichen (erkannt an einem der Merker).
  // Liefert die ID, "" ohne Anmeldedienst, null, wenn die App hier nicht starten darf.
  function personFeststellen() {
    const person = (document.cookie.match(/(?:^|; )ho_person=([^;]*)/) || [])[1] || "";
    const merker = EIGEN + MERKER_ANMELDUNG;
    try {
      if (person) localStorage.setItem(merker, "1");
      else if (localStorage.getItem(merker) === "1" || localStorage.getItem(EIGEN + MERKER_ALT)) return null;
    } catch (e) {}
    return !person || PERSON_MUSTER.test(person) ? person : null;
  }
  // Steuert das eigene Dienst-Skript (sw.js in diesem Ordner) die Seite? Unter …/mobil/ des Servers steuert beim ersten Besuch
  // das Dienst-Skript der Server-Oberfläche (Bereich /): Das ist kein Folgestart.
  const eigenerDienst = () => (navigator.serviceWorker.controller?.scriptURL || "").startsWith(new URL("sw.js", location.href).href);
  // Meldet das Dienst-Skript (sw.js) an und wartet, bis es diese Seite steuert; meldet statt endlos zu warten, wenn das erste Einrichten scheitert.
  async function dienstAnmelden() {
    const hatte = eigenerDienst();
    if (!hatte) text(ERSTER_START);
    // Folgestart: Das eigene Dienst-Skript steuert die Seite schon. register() prüft dabei auf ein Update und hängt bei schlechtem Netz;
    // deshalb nur anstoßen, nicht darauf warten.
    if (hatte) { navigator.serviceWorker.register("sw.js").then(updateBeobachten, () => {}); return; }
    const reg = await Promise.race([navigator.serviceWorker.register("sw.js"), new Promise((_, fehler) =>
      setTimeout(() => fehler(new Error("Das Dienst-Skript antwortet nicht.")), REGISTER_MS))]);
    const neu = reg.installing;
    // Scheitert das erste Einrichten (Netz weg, Datei beschädigt), verwirft der Browser das Dienst-Skript, und „ready“ käme nie: melden statt endlos warten.
    await Promise.race([navigator.serviceWorker.ready, new Promise((_, fehler) => neu && neu.addEventListener("statechange", () => neu.state === "redundant" &&
      fehler(new Error("Die App wurde nicht vollständig geladen. Bitte die Verbindung prüfen und neu laden."))))]);
    updateBeobachten(reg);                                   // auch ein Update, das noch in dieser ersten Sitzung scheitert, zeigt die Leiste
    if (!eigenerDienst()) {                                  // erster Besuch: warten, bis das eigene Dienst-Skript diese Seite übernimmt
      await new Promise(ok => { navigator.serviceWorker.addEventListener("controllerchange", ok, { once: true }); setTimeout(ok, UEBERNAHME_MS); });
      if (!eigenerDienst()) { location.reload(); await new Promise(() => {}); }
    }
  }
  // Zeigt unten eine Leiste mit Meldung und Knopf, der die Seite neu lädt (nur eine Leiste zugleich).
  function leisteZeigen(meldung, knopf) {
    if (document.getElementById("neu-leiste")) return;
    const leiste = document.createElement("div");
    leiste.id = "neu-leiste";
    leiste.setAttribute("role", "status");
    const t = document.createElement("span");
    t.textContent = meldung;
    const b = document.createElement("button");
    b.textContent = knopf;
    b.onclick = () => location.reload();
    leiste.append(t, b);
    document.body.appendChild(leiste);
  }
  // Wartet, bis die Seite samt Dateien geladen ist und kurz Ruhe herrscht, höchstens LADEN_HOECHSTENS_MS. Warum: Holt sie während der Übernahme noch Dateien, startet Chrome
  // das alte Dienst-Skript neu und hält die Übernahme auf; nach UEBERNAHME_MS lief dann die alte Version weiter (27.12.2026 unter Last: 11 von 36 Läufen, mit Warten 0).
  async function geladen() {
    if (document.readyState !== "complete") await new Promise(ok => { window.addEventListener("load", ok, { once: true }); setTimeout(ok, LADEN_HOECHSTENS_MS); });
    await new Promise(ok => setTimeout(ok, LADERUHE_MS));
  }
  // Beim Start läuft noch nichts (kein Rechenkern, keine Eingabe): Wartet ein neues Dienst-Skript (geladen, während die App offen war),
  // übernimmt es jetzt. Rückgabe true, wenn es übernommen hat (dann neu laden); ohne Wechsel binnen UEBERNAHME_MS false, damit die Seite nie endlos neu lädt.
  async function wartendeUebernehmen() {
    const wartend = eigenerDienst() && (await navigator.serviceWorker.getRegistration())?.waiting;
    if (!wartend) return false;
    await geladen();
    const uebernommen = new Promise(ok => { navigator.serviceWorker.addEventListener("controllerchange", () => ok(true), { once: true }); setTimeout(() => ok(false), UEBERNAHME_MS); });
    wartend.postMessage(WEITER);
    return uebernommen;
  }
  // Scheitert ein Update (Datei fehlt, Summe passt nicht, Virenschutz ändert eine Datei), liefe still die alte Fassung weiter, ohne ihre Korrekturen
  function updateBeobachten(reg) {
    const beobachten = w => w && w.addEventListener("statechange", () => {
      if (w.state === "redundant" && !reg.installing && !reg.waiting) leisteZeigen("Das Update der App ließ sich nicht laden. Es läuft weiter die bisherige Version.", "Erneut versuchen");
    });
    beobachten(reg.installing);
    reg.addEventListener("updatefound", () => beobachten(reg.installing));
  }
  // Der Browser darf den Speicher einer Seite leeren. Die Bitte um dauerhaften Speicher senkt das Risiko; die Antwort zeigt die Seite „Export & Sicherung“.
  async function speicherFest() {
    let fest = false;
    try { fest = !!(navigator.storage && navigator.storage.persist && await navigator.storage.persist()); } catch (e) {}
    try { localStorage.setItem(EIGEN + "ho_speicher_fest", fest ? "1" : "0"); } catch (e) {}
  }

  // Start-Wächter, neu gestellt: In der Netzphase (erster Start, das Dienst-Skript lädt die ganze App) läuft das Laden weiter, die Tafel bekommt nur
  // den Knopf; langsamer Mobilfunk ist kein Fehler. Sonst (Folgestart, erster Start nach dem Einrichten) ein Hänger: einmal neu laden, dann melden.
  function waechterStellen(netzphase, frist = START_WAECHTER_MS) {
    clearTimeout(waechter);
    waechter = setTimeout(() => {
      if (!netzphase) return haengt();
      tafel.classList.remove(TAFEL_AUS);                     // auch erster Start über einer gemerkten Seite: sonst gesperrte Vorschau ohne Ausweg
      text(ERSTER_START + " " + ERSTER_START_LANG);
      knopfSetzen("Neu laden", () => location.reload());
    }, frist);
  }
  // Der Start hängt: beim ersten Mal in dieser Sitzung selbst neu laden, sonst „Der Start dauert zu lange“ mit Knopf (ohne Sitzungsspeicher gleich die Meldung).
  function haengt() {
    try {
      if (!sessionStorage.getItem(EIGEN + MERKER_NEU_GELADEN)) { sessionStorage.setItem(EIGEN + MERKER_NEU_GELADEN, "1"); return location.reload(); }
    } catch (e) {}
    halt(START_ZU_LANG);
  }

  // Ablauf beim Start: Prüfungen (nicht eingebettet, sicherer Kontext, Browser-Fähigkeiten, nur ein Fenster),
  // dann Dienst-Skript, Rechenkern und Oberfläche laden; mit ?selbsttest nur den Selbsttest ausführen.
  async function los() {
    if (window.top !== window.self) return halt("Die App läuft nicht eingebettet in einer anderen Seite.", false);   // die Richtlinie der Seite kann das Einbetten nicht verbieten (Meta-Angabe)
    if (!window.isSecureContext)                             // über http mit IP und Port: Der Browser gibt dann weder Dienst-Skript noch Sperren frei, daran lässt sich nichts ändern
      return halt("Ohne Verbindung arbeitet die App nur über eine https-Adresse, der das Handy vertraut. Bitte die Zeiterfassung des Servers benutzen: diese Adresse ohne „mobil/“ am Ende.", false);
    if (!("serviceWorker" in navigator) || !window.WebAssembly || !window.indexedDB || !navigator.locks)
      return halt("Dieser Browser kann die App nicht ausführen. Bitte einen aktuellen Browser benutzen (am iPhone Safari, nicht im privaten Modus).", false);
    const person = personFeststellen();
    if (person === null) return halt(NICHT_ANGEMELDET, "Anmelden", () => { location.href = new URL("../", location.href).href; });
    // Nur ein Fenster darf mit der Datenbank arbeiten: Zwei Fenster würden sich gegenseitig den Stand überschreiben.
    const frei = await new Promise(ok => navigator.locks.request("zeiterfassung-daten", { ifAvailable: true }, sperre => { ok(!!sperre); return sperre ? new Promise(() => {}) : undefined; }));
    if (!frei) return halt("Die App ist schon in einem anderen Fenster offen. Bitte dort weiterarbeiten oder das andere Fenster schließen.");
    if (await wartendeUebernehmen()) return location.reload();   // erst nach der Sperre: Ein zweites Fenster bekäme sonst mitten in der Arbeit die neue Version
    const t0 = performance.now();
    // Erster Start: erst das Dienst-Skript einrichten (es prüft jede Datei gegen die Summe aus dem Bau), dann den Rechenkern daraus laden.
    // Sonst käme der Rechenkern ungeprüft und ein zweites Mal aus dem Netz.
    const erst = !eigenerDienst();
    waechterStellen(erst);
    if (erst) await dienstAnmelden();
    if (erst) waechterStellen(false, ERSTSTART_MS);          // ab hier kommen Rechenkern und Oberfläche aus dem Gerät: Hänger wie beim Folgestart, längere Frist
    alteKekseUebernehmen();
    const bereit = kernStarten(person);
    bereit.catch(() => {});
    anfragenAnnehmen(bereit, person);
    const selbsttest = location.search === "?selbsttest";
    // Lädt die Skripte der Oberfläche in der Reihenfolge der Seite und meldet einen Fehler, wenn eines fehlt oder die Liste leer ist.
    const oberflaecheLaden = () => SKRIPTE.length ? Promise.all(SKRIPTE.map(name => new Promise((ok, fehler) => {
      const s = document.createElement("script");
      s.src = name + "?v=" + VERSION;
      s.async = false;                                       // eingefügte Skripte liefen sonst in der Reihenfolge ihrer Ankunft
      s.onload = ok;
      s.onerror = () => fehler(new Error(LADEFEHLER));       // die Skripte danach führt der Browser trotzdem aus; die Fehlertafel erscheint
      document.body.appendChild(s);
    }))) : Promise.reject(new Error(LADEFEHLER));
    // Die Oberfläche lädt gleichzeitig mit dem Rechenkern; ihre Anfragen warten im Dienst-Skript, bis er bereit ist.
    // Gemessen (22.11.2026, 4× gedrosselt): Folgestart rund 1,4 s schneller, seit der Rechenkern als Bytecode kommt; beim ersten Start rund 0,4 s.
    if (!selbsttest) document.documentElement.dataset.kern = KERN_LAEDT;
    const frueh = selbsttest ? null : oberflaecheLaden();
    // Steht die gemerkte Seite schon da (Vorschau), weicht die Tafel; sonst bleibt sie bis „bereit“ wie bisher.
    frueh?.then(() => { if (document.body.dataset.vorschau !== undefined && !tafel.classList.contains(TAFEL_FEHLER)) tafel.classList.add(TAFEL_AUS); }, () => {});   // eine Fehlertafel bleibt sichtbar
    if (!erst) await dienstAnmelden();
    const kernMs = await bereit;
    delete document.documentElement.dataset.kern;
    speicherFest();
    window.ZEIT_START = { kern_ms: kernMs, gesamt_ms: Math.round(performance.now() - t0) };
    if (selbsttest) {
      clearTimeout(waechter);
      text("Selbsttest läuft …");
      const r = await anKern({ art: "selbsttest" });
      return text(r.text ? `Selbsttest: ${r.text} (Start ${window.ZEIT_START.gesamt_ms} ms, Version ${VERSION})` : r.fehler);
    }
    await (frueh || oberflaecheLaden());
    clearTimeout(waechter);
    seiteSperren(false);                                     // eine Meldung des Wächters („dauert länger“) darf den späten Start nicht gesperrt lassen
    tafel.remove();
    try { sessionStorage.removeItem(EIGEN + MERKER_NEU_GELADEN); } catch (e) {}   // gelungen: ein späterer Hänger darf wieder einmal selbst neu laden
  }
  los().catch(e => { console.error(e); halt(START_FEHLER); });   // die Technik steht nur in der Konsole, nicht auf der Tafel
})();
