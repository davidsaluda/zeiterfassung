"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Desktop, Android und Server synchronisieren selbst im Hintergrund; die Seite fragt nur, ob sich der Datenstand geändert hat.
// Link direkt zur Release-Seite (neueste Version mit allen Apps) und „Was ist neu?“ (Übersicht im Wiki), in jeder Fassung; nur angeklickt, die App ruft die Seiten nie auf.
// Die Android-Hülle öffnet von GitHub nur Wiki, Issues, Quelltext und die APK (CLAUDE.md); dort zeigt der Link darum auf die APK, sonst verwirft sie den Klick still.
function appsLink() {
  const [ziel, text] = globalThis.ZeiterfassungHuelle ? [ZUTUN_RELEASE_DATEIEN[1], "Neueste Version herunterladen"] : [ZUTUN_RELEASE, "Neueste Version auf der Release-Seite"];
  return `<br><a href="${ziel}" target="_blank" rel="noopener noreferrer">${text}</a><br>${wikiLink("Was ist neu?", "/Neuigkeiten")}`;
}
// ---- Hilfe & FAQ (Seite „Hilfe“). Hilferunde 23.11.2026: Gruppen, Suchfeld, je Abschnitt 2 bis 4 Sätze mit Weg und Wiki-Link; das Ausführliche steht im Wiki.
// Urheberhinweis sichtbar nur hier (Hilfe-Startseite oben, Eintrag „Datenschutz“), nicht in Fußzeile und Exporten (Entscheidung des Entwicklers 24.11.2026)
const HILFE_URHEBER = '<p class="hinweis" data-stil="margin-bottom:16px">© 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE).<br>Erstellt mit Unterstützung von KI (Claude, Anthropic).</p>';
// Hinweis unter „Über diese App“ in jeder Fassung: Der Quelltext ist öffentlich (Source Available unter PolyForm Noncommercial, Entscheidung des
// Entwicklers 03.12.2026, keine OSI-Lizenz); der Link führt nur angeklickt zum Quelltext.
const QUELLTEXT_HINWEIS = `<b>Quelltext öffentlich (Source Available)</b><br>Die Zeiterfassung steht unter der Lizenz PolyForm Noncommercial 1.0.0: Nutzen, Ändern und Weitergeben sind nur für nicht-gewerbliche Zwecke erlaubt. Den Quelltext findest du auf GitHub.<br><a href="${QUELLTEXT}" target="_blank" rel="noopener noreferrer">Quelltext auf GitHub</a>`;
const HILFE_DEMO = "Die Zahlen hier sind die Regeln der Demo.";      // Satz oben, solange die Demo läuft
const HILFE_KEIN_WERT = "–";                                  // steht für eine Zahl, die die API nicht geliefert hat
// Gruppen der Hilfe in fester Folge: [Schlüssel, Titel, Abschnitte]; jeder Abschnitt steht in genau einer Gruppe (Schnittstelle hilfe-schnitt.json).
const HILFE_GRUPPEN = [
  // Debugging 29.11.2026: Häufige Fragen zuerst, je eine kurze Antwort; das Ausführliche steht in den Gruppen darunter und im Wiki
  ["haeufige_fragen", "Häufige Fragen", ["faq_quote", "faq_gleittag", "faq_sync_passwort", "faq_urlaub_uebertragen", "faq_krank_dienst", "faq_kappzeit", "faq_geraet_wechseln", "faq_sicherung_zurueck", "faq_update", "faq_daten_loeschen"]],
  ["erste_schritte", "Erste Schritte", ["zweck", "anfang", "aufbau", "uebersicht_karten", "uebersicht_heute", "uebersicht_anordnen", "startwerte", "demo", "rueckgaengig", "tastatur", "andere_rechner", "fehler_melden"]],
  ["zeiten_buchen", "Zeiten buchen", ["buchen", "plus_taste", "beginn_korrigieren", "gehen_vergessen", "gehen_meldung", "laufende_uhr", "kurzbefehle", "widget", "tag_blatt", "zeit_kurz", "kein_werktag", "monat_raster", "suche_tage", "wochenziel", "pause", "pausenleiste", "kappzeit", "gleitzeit", "freizeitkonto", "gleitzeit_verlauf", "kappung", "zutun"]],
  ["abwesenheit", "Abwesenheit", ["urlaub", "zusatzurlaub", "elternzeit_kuerzen", "resturlaub", "angespart", "familientage", "sondertage", "dienstbefreiung", "dienstbefreiung_einsatz", "planung", "brueckentage", "feiertage", "eigene_feiertage", "jahreswechsel", "krank", "attest_nachtragen"]],
  ["auswertung", "Auswertung", ["homeoffice_modus", "quote", "quote_ampel", "spielraum", "uebersicht", "jahresrueckblick", "monatsnachweis", "unterschrift", "export", "exporte"]],
  ["daten_sync", "Daten & Sync", ["sicherung", "handy_sicherung", "wiederherstellen", "daten_pruefen", "app_pruefen", "fehlerprotokoll", "update", "neue_version", "web_ohne_server", "umzug", "sync", "github", "anmeldedienst", "sync_aus", "geraet_entfernen"]],
  ["einstellungen", "Einstellungen", ["aussehen", "zeitformat", "abschnitte", "gueltigkeit", "stand_anders", "profile", "module", "zuruecksetzen", "personen", "admin"]],
  ["datenschutz", "Datenschutz", ["datenschutz"]]
];
// Reihenfolge aller Abschnitte (Schlüssel) = Folge der Gruppen; eine Fassung zeigt nur die, deren Bedingung in HILFE_GILT erfüllt ist.
const HILFE_REIHE = HILFE_GRUPPEN.flatMap(([, , abschnitte]) => abschnitte);
// Wiki-Ziel je Abschnitt: Seite#Anker (GitHub-Anker: klein, Satzzeichen weg, Leerzeichen zu „-“). Eine Zeile je Abschnitt (test_fertige_apps liest sie).
const HILFE_WIKI = {
  zweck: "Bedienung-Erste-Schritte#wofür-die-app-gedacht-ist",
  anfang: "Bedienung-Erste-Schritte#erster-start",
  aufbau: "Bedienung-Erste-Schritte#so-ist-die-app-aufgebaut",
  uebersicht_karten: "Bedienung-Erste-Schritte#so-ist-die-app-aufgebaut",
  uebersicht_heute: "Bedienung-Erste-Schritte#so-ist-die-app-aufgebaut",
  uebersicht_anordnen: "Bedienung-Erste-Schritte#kacheln-anpassen",
  startwerte: "Bedienung-Erste-Schritte#mitten-im-jahr-anfangen",
  demo: "Bedienung-Erste-Schritte#mit-beispieldaten-ausprobieren-demo",
  rueckgaengig: "Bedienung-Erste-Schritte#rückgängig",
  tastatur: "Bedienung-Erste-Schritte#bedienung-mit-der-tastatur",
  andere_rechner: "Home#welcher-weg-passt-zu-mir",
  fehler_melden: "Android#fehler-melden",
  buchen: "Bedienung-Zeiten-und-Stempeluhr#stempeluhr",
  plus_taste: "Bedienung-Zeiten-und-Stempeluhr#stempel-taste",
  gehen_vergessen: "Bedienung-Zeiten-und-Stempeluhr#gehen-vergessen",
  beginn_korrigieren: "Bedienung-Zeiten-und-Stempeluhr#beginn-korrigieren",
  kurzbefehle: "Bedienung-Zeiten-und-Stempeluhr#kurzbefehle-android",
  gehen_meldung: "Bedienung-Zeiten-und-Stempeluhr#benachrichtigung-gehen-vergessen-android",
  laufende_uhr: "Bedienung-Zeiten-und-Stempeluhr#stempeluhr",
  widget: "Bedienung-Zeiten-und-Stempeluhr#widget-android",
  tag_blatt: "Bedienung-Zeiten-und-Stempeluhr#tag-schnell-eintragen",
  zeit_kurz: "Bedienung-Zeiten-und-Stempeluhr#tag-schnell-eintragen",
  monat_raster: "Bedienung-Zeiten-und-Stempeluhr#woche-und-monat",
  kein_werktag: "Bedienung-Zeiten-und-Stempeluhr#woche-und-monat",
  suche_tage: "Bedienung-Zeiten-und-Stempeluhr#tage-suchen",
  wochenziel: "Bedienung-Zeiten-und-Stempeluhr#wochenziel",
  pause: "Bedienung-Zeiten-und-Stempeluhr#pause",
  pausenleiste: "Bedienung-Zeiten-und-Stempeluhr#pause",
  kappzeit: "Bedienung-Zeiten-und-Stempeluhr#kappzeit",
  gleitzeit: "Bedienung-Zeiten-und-Stempeluhr#gleitzeit-konto-und-freizeitkonto",
  freizeitkonto: "Bedienung-Zeiten-und-Stempeluhr#gleitzeit-konto-und-freizeitkonto",
  gleitzeit_verlauf: "Bedienung-Zeiten-und-Stempeluhr#gleitzeit-verlauf",
  kappung: "Bedienung-Zeiten-und-Stempeluhr#kappung-wann-verfällt-gleitzeit",
  zutun: "Bedienung-Zu-tun#die-einträge",
  urlaub: "Bedienung-Urlaub#urlaub",
  zusatzurlaub: "Bedienung-Urlaub#zusatzurlaub-z-b-bei-schwerbehinderung",
  elternzeit_kuerzen: "Bedienung-Urlaub#urlaub-in-der-elternzeit",
  resturlaub: "Bedienung-Urlaub#resturlaub-und-fristen",
  angespart: "Bedienung-Urlaub#angesparter-urlaub",
  familientage: "Bedienung-Urlaub#familientage",
  sondertage: "Bedienung-Urlaub#sonderurlaub-und-kind-krank",
  dienstbefreiung: "Bedienung-Urlaub#dienstbefreiung",
  dienstbefreiung_einsatz: "Bedienung-Urlaub#dienstbefreiung",
  planung: "Bedienung-Urlaub#urlaub-planen",
  brueckentage: "Bedienung-Urlaub#brückentage",
  feiertage: "Bedienung-Urlaub#feiertage",
  eigene_feiertage: "Bedienung-Urlaub#eigene-freie-tage",
  jahreswechsel: "Bedienung-Urlaub#jahreswechsel",
  krank: "Bedienung-Krank#krankheit-und-attest",
  attest_nachtragen: "Bedienung-Krank#krankheit-und-attest",
  homeoffice_modus: "Bedienung-Homeoffice-Quote#homeoffice-modus",
  quote: "Bedienung-Homeoffice-Quote#so-rechnet-die-app-die-quote",
  quote_ampel: "Bedienung-Homeoffice-Quote#quote-ampel",
  spielraum: "Bedienung-Homeoffice-Quote#ho-spielraum",
  uebersicht: "Bedienung-Homeoffice-Quote#homeoffice-übersicht",
  jahresrueckblick: "Bedienung-Homeoffice-Quote#jahresrückblick",
  monatsnachweis: "Bedienung-Exporte#monatsnachweis",
  unterschrift: "Bedienung-Exporte#unterschrift-im-monatsnachweis",
  export: "Bedienung-Exporte#export-und-teilen",
  exporte: "Bedienung-Exporte#formate",
  sicherung: "Bedienung-Daten-und-Sync#sicherung",
  handy_sicherung: "Bedienung-Daten-und-Sync#verschlüsselte-sicherung-android-und-web-app",
  wiederherstellen: "Bedienung-Daten-und-Sync#wiederherstellen-schritt-für-schritt",
  daten_pruefen: "Bedienung-Daten-und-Sync#daten-prüfen",
  app_pruefen: "Bedienung-Daten-und-Sync#app-prüfen",
  fehlerprotokoll: "Bedienung-Daten-und-Sync#fehlerprotokoll",
  update: "Bedienung-Daten-und-Sync#neue-version-installieren-windows-und-android",
  neue_version: "Bedienung-Daten-und-Sync#neue-version-web-app",
  web_ohne_server: "iPhone-iPad-Browser#installieren",
  sync: "Synchronisieren#welcher-weg-passt-zu-mir",
  github: "GitHub-Synchronisieren#so-funktioniert-es",
  anmeldedienst: "Server-Docker-Synchronisieren#windows-und-android-mit-dem-server-verbinden",
  sync_aus: "Synchronisieren#abschalten",
  geraet_entfernen: "Synchronisieren#aus-der-synchronisierung-entfernen",
  umzug: "Synchronisieren#welcher-weg-passt-zu-mir",
  aussehen: "Bedienung-Einstellungen#aussehen",
  zeitformat: "Bedienung-Einstellungen#zeitformat",
  abschnitte: "Bedienung-Einstellungen#teilzeit-und-abschnitte",
  gueltigkeit: "Bedienung-Einstellungen#ab-wann-regeln-gelten",
  stand_anders: "Bedienung-Einstellungen#gleitzeit-stand-plötzlich-anders",
  profile: "Bedienung-Einstellungen#module-und-profile",
  module: "Bedienung-Einstellungen#module-und-profile",
  zuruecksetzen: "Bedienung-Einstellungen#module-und-profile",
  personen: "Server-Docker#anmelden",
  admin: "Server-Docker-Admin#personen",
  faq_quote: "Häufige-Fragen#wie-rechnet-die-app-die-quote",
  faq_gleittag: "Häufige-Fragen#wie-nehme-ich-einen-gleittag",
  faq_sync_passwort: "Häufige-Fragen#ich-habe-das-sync-passwort-vergessen",
  faq_urlaub_uebertragen: "Häufige-Fragen#wird-mein-resturlaub-ins-neue-jahr-übertragen",
  faq_krank_dienst: "Häufige-Fragen#was-heißt-krank-im-dienst",
  faq_kappzeit: "Häufige-Fragen#warum-zählt-ein-teil-meiner-zeit-nicht-kappzeit",
  faq_geraet_wechseln: "Häufige-Fragen#wie-ziehe-ich-auf-ein-neues-gerät-um",
  faq_sicherung_zurueck: "Häufige-Fragen#wie-spiele-ich-eine-sicherung-zurück",
  faq_update: "Häufige-Fragen#wie-bekomme-ich-eine-neue-version",
  faq_daten_loeschen: "Häufige-Fragen#wie-lösche-ich-alle-meine-daten",
  datenschutz: "Datenschutz#wann-verlässt-etwas-mein-gerät"
};
const HILFE_WIKI_TEXT = "Schritt für Schritt mit Bildern im Wiki";
// Wiki-Link am Ende des Abschnitts s; aria-describedby nennt dem Screenreader den Titel, die Linktexte sind sonst alle gleich.
const hilfeWikiZeile = s => `<p class="hilfe-wiki">${wikiLink(HILFE_WIKI_TEXT, "/" + HILFE_WIKI[s], ` aria-describedby="hf-${s}"`)}</p>`;

// Abschnitte: Titel, Weg in der App (fett in eigener Zeile, leer: keiner) und Text mit {Platzhaltern} und [[Bausteinen]] (hilfeFuellen).
// Kurz halten: 2 bis 4 Sätze mit den Werten der Person; Schritte, Tabellen und Sonderfälle stehen im Wiki. Nur die Datenschutz-Aussage ist länger (Pflicht).
const HILFE_TEXTE = {
  zweck: {titel: "Wofür ist die App gedacht?", weg: "", text: `Sie hält fest, [[zwei_orte]]wann du im Homeoffice (HO) und wann im Büro gearbeitet hast[[/]][[kein]]wann du gearbeitet hast[[/]][[nur]]wann du im Homeoffice gearbeitet hast[[/]], und rechnet daraus {rechnet}. Alles liegt in deiner eigenen Datenbank, ohne Benutzerkonto und ohne Cloud.`},
  anfang: {titel: "Wie fange ich an?", weg: "{weg_einstellungen_arbeitszeit}", text: `<p>Beim ersten Start fragt die Karte <b>Erster Start</b>, ob du die App schon auf einem anderen Gerät nutzt; dann holst du deine Daten per Synchronisieren oder aus einer Sicherung, sonst wählst du ein Profil, dein Bundesland, die Arbeitszeit (auch mit Arbeitszeit-Vorlagen wie Vollzeit 40 Std. oder Teilzeit 20 Std., sie setzen nur Stunden und Tage) und daneben dein Dienstverhältnis (ab Werk Angestellte und andere[[kind_krank]]; „Beamte Bayern“ stellt hier auch Kind krank auf Beamte Bayern um[[/]])[[grenze]], deine Homeoffice-Grenze[[/]] und den Erholungsurlaub in Tagen, zuletzt „Seit wann erfasst du hier?“ („Ab heute“ ab Werk ändert nichts an den Daten, die Zeit davor trägst du als Startwerte ein; „Fertig, dann zu den Startwerten“ speichert und öffnet sie), alles änderst du später in den Einstellungen. Bis die Einrichtung fertig ist, zeigt die Übersicht nur sie, das Angebot der Demo und die Karte Heute; meldet „Fertig“ einen Fehler, springt die Einrichtung in den Schritt mit dem betroffenen Feld. Die App zeigt nach einem Update einen kurzen Hinweis mit Link auf die Neuigkeiten im Wiki (abschaltbar unter {weg_einstellungen_aussehen}) und bietet nach der Einrichtung einen kurzen Rundgang an. Nach „Später“ kannst du ihn hier jederzeit starten.</p><div class="knoepfe"><button type="button" data-klick="rundgangStart">Rundgang starten</button></div>`},
  aufbau: {titel: "Wie ist die App aufgebaut?", weg: "", text: `<p>Bei dir hat die App {bereiche_zahl} Bereiche, manche mit Reitern oben:</p><ul>{bereiche}</ul><p>Am Handy stehen unten Übersicht, Zeit, die Stempel-Taste, {bereich_homeoffice} und Abwesenheit, den Rest öffnest du über das Menü oben. Es zeigt zuerst „Oft“ (Monatsnachweis, Sicherung, Synchronisieren, soweit eingeschaltet; in der Web-App und in der Android-App steht bei Sicherung, wann du zuletzt gesichert hast), danach „Mehr“. Oben rechts stehen am Handy Suche, Synchronisieren und das Menü (darin auch Hell/Dunkel, „Zum heutigen Tag“ und die Hilfe zur gezeigten Seite), am Rechner Suche, Synchronisieren, Hell/Dunkel und Heute; dort stehen die Bereiche in der Seitenleiste, die Hilfe einmal, abgesetzt mit Daten und Einstellungen, und sie öffnet den Abschnitt zur gezeigten Seite. [[kein]]Ohne Homeoffice heißt der Bereich Homeoffice bei dir „Jahr“. [[/]]Ein abgeschaltetes Modul fehlt ganz.</p>`},
  uebersicht_karten: {titel: "Was zeigt die Übersicht?", weg: "{weg_start}", text: `Oben steht die Hauptkarte <b>Heute</b> über die volle Breite mit einem Hauptknopf ([[stempel]]Gehen bei laufender Uhr, sonst Kommen); <b>Pause</b>, <b>Beginn korrigieren</b> und <b>Heute eintragen</b> sind Textknöpfe[[sonst]]Heute eintragen)[[/]]. Darunter stehen Kacheln[[uebersicht_kacheln]] wie {uebersicht_kacheln}[[/]]; am Computer stehen Heute, Woche und Gleitzeit in einer Reihe, am Handy Heute und Woche nebeneinander und Gleitzeit darunter[[urlaub+krank]]; Urlaub[[freizeit]], Krank und Freizeitkonto[[sonst]] und Krank[[/]] bilden eine Karte mit Spalten[[/]]. [[quote]][[grenze]]Monat und Jahr haben je eine Quote-Karte: links der Ring in der Farbe der Ampel mit der Spitze für deine Grenze von {grenze} %, rechts Ampel-Wort, Satz, Zahlen und die Prognose zum Jahresende mit „Luft bis {grenze} %“.[[sonst]]Monat und Jahr zeigen deine Homeoffice-Quote als Ring.[[/]] [[/]]Ein Tipp auf eine Kachel öffnet ihre Seite[[gleitzeit]], „Gleitzeit“ die Woche gleich beim Gleitzeit-Verlauf[[/]]; Folge und Auswahl änderst du mit „Kacheln anpassen“, bei größerer Schrift wachsen die Zahlen der Karten mit.`},
  uebersicht_anordnen: {titel: "Kann ich die Kacheln anpassen?", weg: "{weg_einstellungen_aussehen} → Kacheln anpassen", text: `Du wählst, welche Karten die Übersicht zeigt und in welcher Folge: mit den Pfeilen, am Rechner auch durch Ziehen am Griff links; das gilt nur auf diesem Gerät, und die Wahl älterer Versionen bleibt gültig, auch wo zwei frühere Kacheln jetzt eine Karte sind (die Quote-Ampel steckt in der Quote-Karte). Die Hauptkarte „Heute“ steht immer oben, ab Werk danach die Kacheln Heute, Diese Woche und Gleitzeit, was zu tun ist[[quote]] und die Quote für Monat und Jahr[[/]].[[zutun]] Blendest du „Zu tun“ aus, ist es ganz aus: keine Einträge auf der Übersicht, auch keine dringenden, und keine Zahl am Symbol.[[/]] Schneller hin geht es mit <b>Kacheln anpassen</b> unten auf der Übersicht.`},
  uebersicht_heute: {titel: "Was zeigt die Kachel Heute?", weg: "{weg_start}", text: `Die Kachel <b>Heute</b> zeigt, was du heute gearbeitet hast, und dein Tagessoll[[gleitzeit]], dazu den Saldo heute[[/]]. Darunter steht, wann dein Tagessoll erreicht ist („Bis 16:12“) oder wie viel noch fehlt[[stempel+tagesgrenze]], bei laufender Uhr auch die <span class="am-stueck">{grenze_name}</span> (Pause und gebuchte Zeit eingerechnet; das Band der Uhr auf den anderen Seiten nennt beides: „Soll erreicht um 16:30 · {grenze_name} um 18:30“)[[/]]; an freien Tagen (Wochenende, Feiertag, freier Teilzeit-Tag) steht „Frei“, darunter der nächste Arbeitstag mit seinem Tagessoll; mit Arbeit oder laufender Uhr steht dort die gearbeitete Zeit mit „Kein Arbeitstag“[[freizeit]] und „zählt zum Freizeitkonto“[[/]], an Abwesenheitstagen die Art, bis wann sie dauert („bis Fr 18.12.“), und der nächste Arbeitstag. [[woche]]Die Kachel Diese Woche zeigt Ist und Saldo der Woche mit einem Fortschrittsbalken.[[/]][[gleitzeit]] Die Kachel Gleitzeit zeigt dein Konto und darunter den Gleitzeit-Verlauf der letzten 3 Wochen mit Stunden links (Nulllinie, oberste und unterste Stufe, wo Platz ist) und dem Zeitraum unten[[stempel]]; läuft die Uhr, zählt sie mit[[/]].[[/]]`},
  beginn_korrigieren: {titel: "Wie korrigiere ich den Beginn der Stempeluhr?", weg: "", text: `Läuft die Uhr, ändert <b>Beginn korrigieren</b> (Karte Heute, Blatt der Stempeluhr, Band oben) nur den Beginn: früher oder später, nie in der Zukunft, ohne Überschneidung mit anderen Einträgen; <b>Rückgängig</b> stellt ihn wieder her. Gehen ist ab Werk bis 23:59 am Tag des Beginns möglich. Läuft die Uhr über Mitternacht, fragt die App beim nächsten Öffnen, wann du gegangen bist. Wer über Mitternacht stempelt, schaltet unter {weg_einstellungen_arbeitszeit} „Stempeluhr über Mitternacht erlauben“ ein.`},
  startwerte: {titel: "Ich fange mitten im Jahr an. Was trage ich ein?", weg: "{weg_einstellungen_person}", text: `Unter „Erfassung gültig ab“ trägst du das Datum ein, ab dem du mit der App erfasst, und deinen Stand des Jahres bis zum Tag davor: [[zwei_orte]]„HO-Zeit“ und „Büro-Zeit“[[/]][[kein]]„Büro-Zeit“[[/]][[nur]]„HO-Zeit“[[/]][[start_tage]], schon genommene {start_tage}[[/]][[gleitzeit]] und den „Gleitzeit-Saldo“[[/]]; dann „Startwerte speichern“. Soll, Ist und Gleitzeit zählen erst ab dem Datum; Tage davor bleiben sichtbar, zählen aber nicht. Die Startwerte gelten nur im Jahr des Datums. Die Einrichtung fragt am Ende danach; im Einrichtungsjahr erinnert dich außerdem einmal die Karte „Zu tun“ (abschaltbar).`},
  demo: {titel: "Demo-Modus", weg: "{weg_einstellungen} → Demo-Modus", text: `Mit Beispieldaten probierst du die App aus, ohne deine echten Daten anzufassen; die Demo nutzt eine eigene Datenbank. Die Beispieltage sind zufällig und passen zu deinen Regeln. Die Karte gibt es nur, solange die App leer ist und nicht synchronisiert; „Demo beenden“ führt zurück.`},
  rueckgaengig: {titel: "Kann ich etwas rückgängig machen?", weg: "", text: `Nach dem Speichern zeigt unten eine Leiste {rueck_sekunden} Sekunden lang <b>Rückgängig</b>; am Rechner geht auch <b>Strg+Z</b> (Mac: ⌘+Z). Das gilt für Tage[[planung]] und geplanten Urlaub[[/]][[stempel]], auch für Kommen mit der Stempel-Taste, Gehen, Beginn korrigieren und <b>Laufende Zeit verwerfen</b>[[/]]. Es gibt nur eine Stufe, der nächste Schritt ersetzt den vorigen[[sicherung]]; geleerte Tage und gelöschte Einträge holst du aber 30 Tage lang aus <b>Gelöschte Tage (Papierkorb)</b> unter {weg_sicherung} zurück; nach dem Leeren oder Löschen bringt dich „Papierkorb öffnen“ in der Leiste unten direkt dorthin[[/]].`},
  tastatur: {titel: "Bedienung mit der Tastatur", weg: "", text: `Mit <b>Tab</b> erreichst du alle Knöpfe, Felder und Tage, <b>Enter</b> oder die <b>Leertaste</b> öffnet sie, <b>Esc</b> schließt ein Blatt, und solange es offen ist, bleibt <b>Tab</b> im Blatt. Die <b>Pfeiltasten</b> blättern, <b>T</b> springt zu heute, <b>N</b> trägt heute ein[[stempel]], <b>K</b>, <b>G</b> und <b>P</b> öffnen die Stempeluhr für Kommen, Gehen und Pause oder Weiter (gebucht wird erst mit <b>Enter</b> im Blatt)[[/]], das Fragezeichen (<b>?</b>) zeigt alle Kürzel, am Rechner auch der Link „Tastenkürzel“ in der Fußzeile, und bei „Heute“ und „Heute eintragen“ steht das Kürzel im Hinweis an der Schaltfläche; [[stempel]]K, G, P und [[/]]das Fragezeichen schaltest du unter {weg_einstellungen_aussehen} in der Karte „Tastenkürzel“ ab (nur auf diesem Gerät). Der erste Druck auf Tab zeigt oben links „Zum Inhalt springen“: Damit überspringst du das Menü.`},
  andere_rechner: {titel: "Gibt es die App auch für andere Rechner?", weg: "", text: `Als eigenes Programm gibt es die App für Windows und Android. Auf allen anderen Rechnern nimmst du die Web-App im Browser, oder du betreibst sie selbst als Server (Docker), zum Beispiel auf einer NAS.`},
  fehler_melden: {titel: "Wo melde ich Fehler (Android)?", weg: "", text: `Die Android-App kann ich nicht auf echten Geräten testen, nur im Emulator. Fehler, Probleme und Wünsche meldest du bitte als Issue: <a href="${ISSUES}" target="_blank" rel="noopener noreferrer">Issue auf GitHub melden</a>. Issues sind öffentlich, schreib dort bitte keine Zeiten und keine persönlichen Angaben hinein.`},
  buchen: {titel: "Wie buche ich meine Zeit?", weg: "[[monat]]{weg_monat}[[sonst]]{weg_woche}[[/]]", text: `[[stempel]]Mit der <b>Stempeluhr</b>: Kommen beim Anfangen, Gehen am Ende, am Handy mit der Stempel-Taste unten, sonst mit „Kommen“ in der Übersicht. Gebucht wird auf den Tag des Beginns (über Mitternacht siehe unten); mehrere Einträge (Kommen und Gehen) an einem Tag stehen unter {weg_tag} einzeln (Ort, von–bis, Dauer), auch auf deinen anderen Geräten, und im Bearbeiten-Formular als Blöcke („+ Block“), die Lücke dazwischen zählt auf die Pflichtpause an, und der Monatsnachweis mit Beginn und Ende und die CSV haben je Block eine Zeile mit der Tagessumme in der letzten. Solange die Uhr läuft, zählen der heutige Tag unter {weg_tag} und die laufende Woche unter {weg_woche} sie in Ist und Saldo mit (so, wie „Gehen“ jetzt buchen würde, mit Pflichtpause und Kappzeit; an freien Tagen zählt sie zum Freizeitkonto, eine Uhr seit einem früheren Tag erst nach „Gehen“) und zeigen unter heute eine Zeile „läuft“; ein Tipp darauf öffnet die Stempeluhr. Vergessenes trägst du im Kalender nach (auf einem leeren Tag mit „Für diesen Tag eintragen“), „Heute eintragen“ in der Übersicht öffnet den heutigen Tag.[[sonst]]Die Stempeluhr ist bei dir aus. Du trägst deine Zeit im Tag ein (auf einem leeren Tag mit „Für diesen Tag eintragen“); „Heute eintragen“ in der Übersicht öffnet den heutigen Tag.[[/]]`},
  plus_taste: {titel: "Was macht die Stempel-Taste?", weg: "", text: `Am Handy steht die Stempel-Taste unten in der Mitte und zeigt mit ihrem Symbol, was als Nächstes kommt[[stempel]]; am Rechner stempelst du mit Kommen und Gehen in der Karte Heute der Übersicht[[/]]. [[stempel]]Bei Kommen [[einort]]stempelt schon der erste Tipp, weil es bei dir nur einen Ort gibt[[sonst]]zeigt ein Tipp die Wahl Homeoffice oder Büro, der zweite stempelt[[/]]. Gehen bucht sofort aus (der Knopf nennt die Uhrzeit von jetzt, bis zu der gebucht wird, zum Beispiel „Gehen (14:32)“; seit wann die Uhr läuft, steht in der Karte Heute, etwa „Homeoffice seit 07:30“, im Band oben kurz „HO seit 07:30“), die Pause kommt aus deiner Pausenregel ({pausenregel}); läuft die Uhr seit einem früheren Tag, öffnet die Taste das Blatt der Stempeluhr, damit du die echte Endzeit einträgst; nach einer Pause von heute macht die Taste <b>Weiter</b> wie die Karte Heute. In der Karte Heute öffnet „Gehen“ das Blatt der Stempeluhr, die Stempel-Taste bucht sofort aus; bei laufender Uhr hat die Karte dazu einen Knopf <b>Pause</b>.[[sonst]]Die Stempeluhr ist bei dir aus, darum öffnet die Taste „Heute eintragen“.[[/]]`},
  gehen_vergessen: {titel: "Ich habe vergessen zu gehen", weg: "", text: `Läuft die Stempeluhr noch von einem früheren Tag oder seit über 10 Stunden, fragt die App beim Öffnen, wann du gegangen bist, nach dem Ende der Regelarbeitszeit (ab Werk 20:00) auch bei offener App, wenn die Uhr vor diesem Ende begann (wer erst danach kommt, wird nicht gefragt; die Zeit nach dem Ende zählt als Kappzeit); abschaltbar unter {weg_einstellungen_arbeitszeit}. Ohne die Einstellung „Stempeluhr über Mitternacht erlauben“ gilt als Ende höchstens 23:59 am Tag des Beginns. Die Uhrzeit ist nach deinem Tagessoll vorbelegt. „Später“ fragt erst beim nächsten Öffnen der App wieder.`},
  kurzbefehle: {titel: "Was machen die Kurzbefehle am App-Symbol (Android)?", weg: "", text: `Drück lange auf das Symbol der App: Es erscheinen <b>Kommen Homeoffice</b>, <b>Kommen Büro</b> und <b>Gehen</b> (ab Android 7.1). Ein Tipp stempelt wie die Stempel-Taste. Passt der Kurzbefehl gerade nicht, bucht die App nichts und öffnet die Stempeluhr.`},
  gehen_meldung: {titel: "Erinnert mich das Handy, wenn ich das Gehen vergesse (Android)?", weg: "", text: `Ja: Läuft die Stempeluhr nach dem Ende der Regelarbeitszeit (ab Werk 20:00) und hat sie vor diesem Ende begonnen, kommt die Benachrichtigung „Gehen vergessen?“, auch bei geschlossener App; ein Tipp öffnet sie zum Nachtragen. Beim ersten Kommen fragt Android, ob die App Benachrichtigungen zeigen darf; aus geht sie mit dem Schalter unter {weg_einstellungen_arbeitszeit}. Sie kommt auch nach einem Neustart des Handys, aber nicht, wenn du auf einem anderen Gerät „Gehen“ gebucht hast: Ist der Sync ohne Eingabe eingerichtet, synchronisiert die App vorher kurz, auch wenn sie geschlossen war. Nach „Beenden erzwingen“ in den Android-Einstellungen kommt sie erst wieder, wenn du die App einmal öffnest.`},
  laufende_uhr: {titel: "Warum lehnt die App einen Eintrag ab, der in die Zeit der laufenden Stempeluhr fällt?", weg: "", text: `Ein Eintrag darf nicht in der Zeit liegen, in der die Uhr schon läuft, sonst zählte sie doppelt. Speichern, Import, Wiederherstellen aus dem Papierkorb und Rückgängig lehnen ihn deshalb mit der Meldung „überschneidet sich mit der laufenden Stempeluhr“ ab, deine Eingabe bleibt stehen. Bringt das Synchronisieren so einen Tag von einem anderen Gerät, übernimmt die App ihn und meldet ihn unter <b>Zu tun</b> und in <b>Daten prüfen</b>; ändere dann den Tag, sonst lehnt <b>Gehen</b> die doppelte Zeit ab. Nach dem Wiederherstellen aus einer Sicherung läuft keine Stempeluhr mehr, eine Überschneidung kann es dann nicht geben.`},
  widget: {titel: "Wie nutze ich das Widget am Startbildschirm (Android)?", weg: "", text: `Drück lange auf eine freie Stelle des Startbildschirms, tipp auf <b>Widgets</b> und zieh <b>Stempeluhr</b> auf den Bildschirm. Es zeigt, seit wann die Uhr läuft, und bietet <b>Homeoffice</b> und <b>Büro</b> zum Kommen oder <b>Gehen</b>; ein Tipp öffnet die App und bucht wie ein Kurzbefehl. Den Stand nimmt das Widget aus der App: Wurde auf einem anderen Gerät gebucht, stimmt er erst wieder, wenn du die App öffnest. Es braucht kein Netz und weckt das Handy nicht.`},
  tag_blatt: {titel: "Wie trage ich einen Tag schnell ein?", weg: "{weg_tag}", text: `Ein Tipp auf einen Tag in Woche oder Monat öffnet ihn; oben stehen das Datum, darunter Soll, Ist und Saldo des Tages, rechts das X zum Schließen; <b>Schließen</b> und <b>Speichern</b> bleiben unten immer sichtbar, <b>Tag leeren</b> steht abgesetzt darüber. Am Tag steht jeder Eintrag für sich: Antippen ändert oder löscht nur diesen, „+ neuer Eintrag“ öffnet dasselbe Formular wie <b>Bearbeiten</b> am Handy mit einem leeren Block dazu, auch an einem Tag mit Zeit (nie über schon gebuchte Zeit oder die laufende Stempeluhr), Stunden ohne Uhrzeit sind ein eigener Eintrag, und ein leerer Tag zeigt als Hauptknopf „Für diesen Tag eintragen“ (heute „Heute eintragen“[[stempel]], daneben „Stempeluhr“[[/]]), auch vorab oder rückwirkend; „+ neuer Eintrag“ erscheint erst, wenn der Tag einen Eintrag hat[[stempel]] oder die Stempeluhr läuft[[/]]. <b>Bearbeiten</b> öffnet am Handy den ganzen Tag: Im Abschnitt <b>Art des Tages</b> füllt ein Tipp auf {schnellwahl} das Formular nur vor (Arbeit mit deinem Tagessoll), „Mehr“ klappt die Liste aller Arten auf (ein ganzer Tag wie Urlaub leert dabei Stunden und Uhrzeiten), „–“ darin nimmt eine Art weg, und gespeichert wird erst mit „Speichern“; der Abschnitt <b>Zeiten</b> hat die Tageserfassung (Stunden), die Einzelerfassung (Kommen, Gehen, Pause[[zwei_orte]], der gemischte Tag[[/]]) und die Anmerkung; der Haken „Über … Stunden freigegeben“ erscheint erst an der Tagesgrenze und heißt wie sie (ab Werk „Über 10 Stunden freigegeben“). Am Rechner steht der Tag rechts daneben, Enter springt zum nächsten Feld und speichert im letzten (Strg+Enter immer); sind Eingaben noch nicht gespeichert, fragen <b>Schließen</b>, Esc, Tipp daneben und Zurück erst nach (am Rechner der Knopf <b>Änderungen verwerfen</b>).`},
  kein_werktag: {titel: "Ein Tag zeigt „Zählt nicht: kein Werktag“", weg: "{weg_tag}", text: `Erholungsurlaub[[angespart]], Angesparter Urlaub[[/]], Gleittag und Familientag zählen nur an Werktagen; neu eintragen lässt sich so ein Tag am Wochenende, an Feiertagen oder freien Tagen nicht. Ein älterer Eintrag dort (oder ein Tag, der später frei wurde) bleibt stehen, zählt aber nirgends, und zeigt <b>Zählt nicht: kein Werktag. Bitte ändern oder leeren.</b> Öffne ihn mit <b>Ändern oder leeren</b> und wähle eine andere Art (zum Beispiel Krank) oder <b>Tag leeren</b>.`},
  monat_raster: {titel: "Wie lese ich den Monat?", weg: "{weg_monat}", text: `Der Monat öffnet als Kalender; jeder Tag hat eine zarte Farbfläche und einen Buchstaben, heute ist unterstrichen, kommende Tage ohne Eintrag sind ohne Farbe. Die Legende darunter nennt alles als kleine Chips: rot umrandet mit „!“ ist ein älterer Eintrag, der nicht zählt (kein Werktag oder ein Abschnitt mit 0 Std., die Legende nennt den Grund), rot gestrichelt sind Feiertage und eigene freie Tage[[planung]], beides auch im Blatt „Urlaub planen“[[/]]. Mit <b>Raster | Liste</b> wechselst du zur Liste (ein späterer Tag ohne Eintrag zeigt dort blass sein Soll), die App merkt sich die Wahl auf diesem Gerät, und ein Tipp auf einen Tag öffnet die Seite Tag; zur Seite gehören die Karte <b>Monatsübersicht</b>[[grenze]], die Karte <b>Prognose</b> und die Karte[[sonst]] und die Karte[[/]] <b>Im Monat</b> mit den Zählern als Reihen; [[ex_pdf]]das Monats-PDF steht als Textknopf im Kopf der Karte <b>Im Monat</b>, [[/]][[monatsnachweis]]darunter öffnet der Knopf <b>Monatsnachweis</b> den Nachweis des Monats, [[/]]abgeschaltete Module fehlen dort. Am Handy blätterst du in Tag, Woche und Monat auch durch Wischen nach links oder rechts.`},
  suche_tage: {titel: "Wie finde ich einen Tag wieder?", weg: "{weg_suche}", text: `Tippe oben auf die <b>Lupe</b> oder wähle {weg_suche} (am Handy fehlt die Lupe, wenn oben der Abmelden-Knopf steht). Du suchst nach einem Wort in der Anmerkung, nach Art[[zwei_orte]], Ort[[/]] und Zeitraum (Schnellwahl „Dieses Jahr“, „Letzte 12 Monate“ ab Werk oder „Alle Jahre“). Die Suche startet nach kurzer Tipp-Pause von selbst; findet sie nichts, nennt die Meldung den Zeitraum mit dem Knopf „In allen Jahren suchen“. Je Tag steht eine Zeile mit Datum, Art oder Ort, Zeit und Anmerkung, nach Monaten gruppiert; ein Tipp darauf öffnet den Tag[[zwei_orte]]; ein Tag mit Homeoffice und Büro gilt als Büro-Tag[[/]].`},
  wochenziel: {titel: "Was zeigt das Wochenziel?", weg: "{weg_woche}", text: `Die Karte <b>Diese Woche</b> zeigt Ist, Soll der ganzen Woche und den Saldo der Woche. Ein Balken zeigt, wie viel vom Wochensoll geschafft ist; der Strich markiert das Soll bis heute und ist beschriftet, darunter steht je Tag eine Zeile; freie Tage ohne Eintrag am Stück stehen als eine Zeile „Wochenende“ oder „Freie Tage“, und <b>So zählt die Woche</b> klappt die Erklärung auf. Das <b>Tagesziel</b> („Bis 16:12 für dein Tagessoll“, Pause eingerechnet[[tagesgrenze]], höchstens bis zur {grenze_name}[[/]]) steht in der Kachel Heute der Übersicht[[stempel]] und wechselt bei laufender Uhr mit der Uhrzeit[[/]].[[gleitzeit]] Die Woche zählt das volle Soll jedes Arbeitstags, das Gleitzeit-Konto erst ab seinem Beginn (Startwerte oder erster Eintrag); in der ersten Woche können beide darum voneinander abweichen.[[/]]`},
  pause: {titel: "Pause und Tagesgrenze", weg: "{weg_einstellungen_arbeitszeit}", text: `Die Pflichtpause kommt aus deiner Pausenregel: <b>{pausenregel}</b>. [[pausen]]Lücken zwischen deinen Einträgen und Pausen von Hand zählen an, nur der Rest geht vom letzten Eintrag ab; ein Eintrag mit Pause 00:00 bekommt keine Pflichtpause, leer heißt nach Regel; jede Stufe zählt anteilig, über {pause_ab} Std. sind es {pause_dauer}, bei {pause_zwischen} genau {pause_zwischen_min} Minuten, ab {pause_voll} die volle Pause.[[sonst]]Bei dir gilt keine Pausenregel, die App zieht keine Pause ab.[[/]] [[stempel]]„Pause“ an der Stempeluhr (auch als Knopf in der Karte Heute) bucht Gehen, „Weiter“ wieder Kommen; die Lücke dazwischen ist deine Pause; „Weiter“ zeigt jede Oberfläche, die mit denselben Daten arbeitet (die Seite des Servers in einem anderen Browser oder die freigegebene Oberfläche der Windows-App); über Synchronisieren kommt eine Pause nicht mit; „Pause nicht beendet“ meldet die App nur, wenn danach an diesem Tag noch nichts gebucht ist.[[/]] Mehr als 24 Stunden nimmt die App nie an, über der Tagesgrenze siehe Kappzeit.`},
  zeit_kurz: {titel: "Wie tippe ich Zeiten kurz und wie speichere ich schnell?", weg: "{weg_tag}", text: `Uhrzeit und Dauer tippst du kurz: Beim Verlassen des Felds macht die App aus „830“, „8.30“ oder „8,30“ die Zeit 08:30, aus „8“ 08:00 und aus „1745“ 17:45; in Feldern für eine Pause wird „30“ zu 00:30, „1,5“ oder „130“ zu 01:30 (drei Ziffern sind Stunden und Minuten: „120“ ist 01:20, nicht 120 Minuten), bei Stunden und Dienstbefreiung wird „8“ zu 08:00 und „7,5“ zu 07:30. Was sich nicht eindeutig lesen lässt, lehnt die App ab und nennt die Kurzform. Im Blatt eines Tages springt <b>Enter</b> zum nächsten Feld und speichert im letzten; in den anderen Blättern speichert Enter gleich, <b>Strg+Enter</b> speichert immer. Öffnest du den Tag über „Zu tun“, speichert <b>Speichern und nächster fehlender Tag (noch 3)</b> und öffnet den nächsten; der Knopf fehlt beim letzten Tag, ein Fehler beim Speichern bleibt im Blatt.`},
  pausenleiste: {titel: "Pausen auf einen Blick", weg: "{weg_tag}", text: `Unter {weg_tag} steht oben die Karte <b>Heute</b> (an anderen Tagen der Wochentag), an Arbeitstagen mit Ist, Soll und Saldo als drei Zahlen (künftige Tage ohne Saldo); darunter zeigt eine Leiste den Tag über die Regelarbeitszeit: Homeoffice und Büro in ihren Farben, Lücken schraffiert, die abgezogene Pflichtpause gestreift am Ende ihres Eintrags, Kappzeit grau. Darunter steht als Text, woraus die Pause besteht (Lücke, Pause von Hand, Pflichtpause) und von welchem Eintrag sie abgeht. Keine Leiste haben Tage nur mit Stunden ohne Uhrzeiten, Tage vor dem 26.11.2026 und Tage, die mit anderen Regeln gespeichert wurden. [[stempel]]Läuft die Uhr, nennen die Übersicht und die Stempeluhr, ab wann die Pflichtpause abgeht und wie viel noch fehlt.[[/]]`},
  kappzeit: {titel: "Was ist Kappzeit?", weg: "{weg_einstellungen_arbeitszeit}", text: `Kappzeit ist gearbeitete Zeit, die nicht zählt: vor dem Beginn und nach dem Ende der Regelarbeitszeit (ab Werk 06:00 bis 20:00, auch mit Freigabe) und, ohne Freigabe am Tag, alles über der Tagesgrenze (ab Werk 10 Stunden nach der Pause; der Haken heißt wie sie, etwa „Über 9 Stunden freigegeben“). Die Seite Tag zeigt sie unter Soll und Ist mit dem Grund; die Monatsdatei (PDF, Excel, CSV), der Monatsnachweis mit Zeiten und die CSV „Alle Tage“ haben dann eine Spalte Kappzeit. Beides stellst du unter {weg_einstellungen_arbeitszeit} ein oder ab, mit „gilt ab“ wie die anderen Regeln. Tage vor dem 26.11.2026 rechnen wie bisher.`},
  gleitzeit: {titel: "[[gleittage+gleitzeit]]Was ist der Unterschied zwischen Gleittagen und Gleitzeit-Konto?[[/]][[gleittage+!gleitzeit]]Was sind Gleittage?[[/]][[!gleittage+gleitzeit]]Was ist das Gleitzeit-Konto?[[/]]", weg: "[[gleitzeit]]{weg_einstellungen_person}[[/]]", text: `[[gleittage]][[keine_gleittage]]<b>Gleittage</b> sind ganze freie Tage; bei dir sind keine vorgesehen.[[sonst]]<b>Gleittage</b> sind ganze freie Tage, höchstens <b>{gleittage_max}</b> im Jahr.[[/]][[/]][[gleittage+gleitzeit]] [[/]][[gleitzeit]]Das <b>Gleitzeit-Konto</b> ist Ist minus Soll über alle Tage plus dein Anfangsstand. Stimmt der Stand nicht, trägst du ihn mit Datum neu ein.[[/]]`},
  freizeitkonto: {titel: "Freizeitkonto und Wochenendarbeit", weg: "{weg_sondertage}", text: `Arbeit an einem Samstag, Sonntag oder Feiertag zählt nicht zur Gleitzeit, sondern zum <b>Freizeitkonto</b>. Abgebaut wird es mit der Art <b>Freizeitausgleich</b> an einem Arbeitstag. Unter {weg_sondertage} siehst du den Stand von heute und seit Beginn der Erfassung jeden Tag, an dem du es aufgebaut („Geleistet“) oder genommen hast. Den Startstand legst du unter {weg_einstellungen_person} fest.`},
  gleitzeit_verlauf: {titel: "Was zeigt der Gleitzeit-Verlauf?", weg: "{weg_woche}", text: `Die Karte <b>Gleitzeit-Verlauf</b> zeigt den Stand deines Gleitzeit-Kontos: auf der Seite Tag die letzten 10 Tage, in der Woche die letzten 3 Wochen, im Monat die letzten 3 Monate, auf der Seite Jahr das ganze Jahr[[gleitzeit_grenzen]], mit Grenzlinien bei {gleitzeit_linien}[[/]]. Links stehen die Stunden, die Nulllinie ist kräftiger; deine Werte sind die kräftige Linie mit leichter Fläche[[gleitzeit_grenzen]], die Grenzlinien dünn und gedämpft; die Achse folgt deinen Werten, und eine Grenze weit davon steht als Pfeil mit ihrem Wert am Rand[[/]]; unten stehen Tage, Kalenderwochen oder Monate; die laufende Uhr zählt hier nicht mit. [[zutun]][[gleitzeit_grenzen]]Liegt das Konto darüber, steht ein Hinweis in „Zu tun“.[[/]][[sonst]]Die Karte „Zu tun“ ist bei dir aus, darum gibt es keinen Hinweis.[[/]][[zutun]] Die Grenzen stellst du bei den Regeln ein; 0 heißt kein Hinweis.[[/]]`},
  kappung: {titel: "Was ist die Kappung der Gleitzeit?", weg: "{weg_einstellungen_arbeitszeit}", text: `Ist die <b>Kappung der Gleitzeit</b> an, verfällt mit Ablauf des Stichtags ({kappung_stichtag}) das Plus über der Grenze ({kappung_grenze} Std.); ein Minus bleibt, das Freizeitkonto auch. Eine <b>genehmigte Übernahme</b> trägst du je Jahr in der Karte „Übernahme der Gleitzeit“ ein, sie bleibt zusätzlich. Ab Werk ist die Kappung nur bei „Beamte Bayern“ an, zum ersten Mal 2027. [[zutun]]Vier Wochen vorher warnt „Zu tun“.[[/]]`},
  zutun: {titel: "Was zeigt die Karte „Zu tun“?", weg: "{weg_start}", text: `<p>Die Karte in der Übersicht sammelt, worum du dich kümmern solltest: <b>rot</b> ist dringend, <b>gelb</b> bald. Je Eintrag führt ein Knopf zum Ziel; unter „Ausblenden“ blendet „Später“ einen Eintrag 7 Tage aus, „Nicht mehr zeigen“ für immer (nicht für rote Einträge)[[monatsnachweis]]; beim Monatsnachweis hakt es nur den einen Monat ab, ganz aus ist die Erinnerung ohne Namen und Arbeitgeber im Nachweis[[/]].</p><ul>[[monat]]<li>Fehlen mehrere Arbeitstage, öffnet je Tag ein Knopf den Tag zum Nachtragen; bei mehr als 8 erst die letzten 8, „Alle Tage (N)“ zeigt alle (N ist ihre Zahl, etwa „Alle Tage (12)“).</li>[[/]][[sicherung]]<li>Nach {sicherung_tage} Tagen ohne Sicherung erinnert sie dich, mit eingerichtetem Synchronisieren nicht (dann meldet sie, wenn es lange nicht lief).</li>[[!im_browser]]<li>Ist die Nachtsicherung fehlgeschlagen, steht das sofort rot da, auch mit Synchronisieren („Zur Sicherung“).</li>[[/]][[/]]<li>War die Gerätedatei beschädigt, meldet die Karte 30 Tage lang rot, dass die App sie neu angelegt hat; Passwort, Synchronisieren und Anmeldungen richtest du neu ein („Zum Synchronisieren“).</li>[[sync+freigabe]]<li>Fragt die App „Ist das dein Heimnetz?“, bleibt die Freigabe für andere Geräte bis zu deiner Antwort zu; „Bestätigen“ führt zur Frage.</li>[[/]][[gleitzeit+gleitzeit_grenzen]]<li>Liegt dein Gleitzeit-Konto über {gleitzeit_grenzen}, meldet sie das.</li>[[/]][[gleitzeit]]<li>Ist die Kappung der Gleitzeit an und verfällt am Stichtag ein Plus, warnt die Karte vier Wochen vorher, ab 7 Tagen rot („Übernahme eintragen“).</li>[[/]][[monatsnachweis]]<li>Ab dem ersten Arbeitstag erinnert sie an den Monatsnachweis für den Vormonat, wenn der Vormonat Einträge hat und Name oder Arbeitgeber in den Einstellungen stehen.</li>[[/]]<li>Hast du bei der Einrichtung „Ab heute“ gewählt, erinnert sie dich im selben Jahr einmal an die Startwerte.</li>[[in_android]]<li>Steht eine neue Version an und fehlt für „Updates automatisch installieren“ die Erlaubnis „Unbekannte Apps installieren“, führt eine eigene Zeile mit „Einstellung öffnen“ dorthin.</li>[[/]]</ul>[[grenze]]<p>Warnt die Quote-Ampel auf der Übersicht schon, fehlt derselbe Hinweis hier.</p>[[/]]`},
  urlaub: {titel: "Wie funktioniert der Urlaub?", weg: "{weg_urlaub} → Erweitert", text: `Dein Anspruch an Erholungsurlaub: <b>{urlaub_tage} Tage</b> im Jahr, wenn du für ein Jahr keinen eigenen Wert einträgst. Der Resturlaub geht von selbst ins nächste Jahr (mit Frist, siehe unten), den Übertrag kannst du von Hand korrigieren. Urlaub trägst du nur als ganzen Tag ein, auch mehr als verfügbar (zum Beispiel als Vorgriff, dann steht „Im Minus“).[[angespart]] Erholungsurlaub und Angesparter Urlaub sind getrennte Konten.[[/]]`},
  zusatzurlaub: {titel: "Zusatzurlaub (z. B. bei Schwerbehinderung)", weg: "{weg_einstellungen_arbeitszeit}", text: `Zusatzurlaub erhöht den Jahresanspruch (Seite Urlaub: „davon Zusatzurlaub“), ab Werk gibt es keinen; bei <b>Schwerbehinderung</b> sind es 5 Tage bei 5 Arbeitstagen pro Woche, sonst anteilig (§ 208 SGB IX, für Beamte Bayern genauso). Beginnt oder endet sie im Jahr, gibt es 1/12 je vollem Monat, jeder Bruchteil zu deinen Gunsten aufgerundet (4,17 auf 5); wechseln deine Arbeitstage, zählt die Woche mit mehr Tagen, und der <b>eigene Wert</b> (0 bis 30 Tage) gilt für das ganze Jahr. Genommen wird erst ein Rest aus dem Vorjahr, dann der Zusatzurlaub, dann der normale Urlaub; ein Rest an Zusatzurlaub wird nicht angespart, bei <b>Beamten Bayern</b> verfällt er am 30.06. Gleichgestellte (GdB 30/40 mit Gleichstellung) haben keinen Zusatzurlaub.`},
  elternzeit_kuerzen: {titel: "Urlaub in der Elternzeit", weg: "{weg_einstellungen_arbeitszeit}", text: `In der Elternzeit und jedem anderen Abschnitt mit 0 Std. (etwa Altersteilzeit (frei), Unbezahlter Urlaub, Mutterschutz, auch Teilzeit mit 0 Std.) brauchst du keinen Urlaub: Erholungsurlaub, Angesparter Urlaub, Gleittag und Familientag lassen sich dort nicht eintragen, ältere Einträge bleiben stehen, zählen aber nicht und zeigen „Zählt nicht: Elternzeit (0 Std.). Bitte ändern oder leeren.“ (sonst mit der Art des Abschnitts wie in der Auswahl, etwa „Teilzeit (0 Std.)“). Mit <b>Urlaub bei Elternzeit kürzen (§ 17 BEEG)</b> in den Regeln (ab Werk aus) sinkt der Erholungsurlaub je vollem Kalendermonat Elternzeit um 1/12, zu deinen Gunsten auf ganze Tage aufgerundet (30 Tage, 3 Monate: 23). Elternteilzeit und Zusatzurlaub kürzt die App nicht[[angespart]], die Grenze fürs Ansparen rechnet mit dem gekürzten Erholungsurlaub[[/]].`},
  resturlaub: {titel: "Bis wann gilt mein Resturlaub?", weg: "{weg_urlaub} → Erweitert", text: `Resturlaub aus 2025 und späteren Jahren gilt nur bis zu einer Frist (erste Frist 2026), je nach <b>Dienstverhältnis</b> (eigene Wahl unter {weg_einstellungen_arbeitszeit}, gilt ab 1.1. des Jahres); Urlaub vor der Frist nimmt zuerst den Resturlaub, „Zu tun“ erinnert sechs Wochen vorher. <b>Beamte Bayern:</b> Er gilt bis 30.06., danach spart die App ihn selbst an (höchstens die Hälfte des Jahresurlaubs ohne Zusatzurlaub in ganzen Tagen, höchstens 15 Tage, nutzbar ab 01.07.); was darüber liegt oder ohne das Modul „Angesparter Urlaub“ übrig ist, verfällt. <b>Eigene Frist</b> (andere Beamte, etwa im Bund oder in anderen Ländern): Er gilt bis zu dem Tag, den du einträgst (nicht der 29.02.), danach wird er wie bei Beamten in Bayern angespart, wenn du das wählst (nur mit dem Modul „Angesparter Urlaub“), sonst verfällt er; die Kappung der Gleitzeit ist dabei ab Werk aus. <b>Angestellte und andere:</b> Er gilt bis 31.03. und verfällt danach voraussichtlich (nur, wenn dein Arbeitgeber vorher darauf hingewiesen hat), außer du setzt „Resturlaub behalten“.`},
  angespart: {titel: "Wie funktioniert Angesparter Urlaub?", weg: "{weg_urlaub} → Erweitert", text: `Angesparter Urlaub gilt nur für Beamte (Dienstverhältnis „Beamte Bayern“ nach UrlMV oder „Eigene Frist“ mit „Rest nach der Frist ansparen“), für Angestellte gilt die gesetzliche Regel ohne Ansparen; er ist ein eigenes Konto neben dem Erholungsurlaub, wird je Herkunftsjahr geführt und mit der Art „Angesparter Urlaub“ genommen, das älteste Konto zuerst[[zutun]]; 90 Tage vor dem Verfall erinnert „Zu tun“ mit Datum[[/]]. Für Beamte Bayern legt die App das Konto nach dem 30.06. selbst an. Brauchst du ihn nicht, schalte das Modul unter <b>{weg_einstellungen_module}</b> ab.`},
  familientage: {titel: "Familientage", weg: "{weg_urlaub} → Erweitert", text: `Familientage gelten vor allem für Beamte, zum Beispiel in Bayern: Du tauschst 10 % der Arbeitszeit gegen bis zu {familientage_max} freie Tage im Jahr. Sie sind ab Werk aus, du schaltest sie je Jahr ein. Brauchst du sie nicht, schalte das Modul unter <b>{weg_einstellungen_module}</b> ab.`},
  sondertage: {titel: "[[sonderurlaub+kind_krank]]Was sind Sonderurlaub und Kind krank?[[/]][[sonderurlaub+!kind_krank]]Was ist Sonderurlaub?[[/]][[!sonderurlaub+kind_krank]]Was ist Kind krank?[[/]]", weg: "{weg_sondertage}", text: `[[sonderurlaub+kind_krank]]Sonderurlaub und Kind krank sind eigene Arten[[sonst]][[sonderurlaub]]Sonderurlaub ist eine eigene Art[[sonst]]Kind krank ist eine eigene Art[[/]][[/]] für einen ganzen Arbeitstag: Er gilt als erfüllt wie Urlaub, vom Erholungsurlaub geht nichts ab[[sonderurlaub]]; Sonderurlaub, etwa mit Bezügen, hat einen eigenen Zähler und lässt sich wie Urlaub planen, einen längeren Zeitraum ohne Bezüge legst du als Abschnitt „Unbezahlter Urlaub (0 Std.)“ unter {weg_einstellungen_arbeitszeit} an[[/]]. [[kind_krank]][[kk_eigen]]Für Kind krank hast du {kind_krank_max} Tage im Jahr selbst eingetragen.[[sonst]]Kind krank hat ein Jahreslimit. Bei dir: {kind_krank_dienst}, also {kind_krank_max} Tage im Jahr {jahr}.[[/]] Die Zahlen folgen dem Gesetz (Stand 19.11.2026), können sich ändern und sind keine Rechtsauskunft; die Vorgabe wählst du unter {weg_einstellungen_arbeitszeit}, dann zeigt das Feld ihre Tage für das gezeigte Jahr (bei „Eigener Wert“ bleibt die Zahl).[[/]]`},
  planung: {titel: "Urlaub planen", weg: "{weg_urlaub} → Urlaub planen", text: `Hier trägst du kommende Tage ein ({plan_arten}): Im Blatt „Urlaub planen“ (Knopf in der Karte Erholungsurlaub) wählst du die Art, tippst im Monat den ersten und dann den letzten Tag an und bestätigst mit „Eintragen“. Die Vorschau zeigt, wie viele Tage abgehen, Wochenenden und Feiertage zählen nicht, und je Konto, wie viele Tage danach bleiben; bei Erholungsurlaub bucht <b>Davon Angesparter Urlaub</b> die ersten Tage vom Angesparten Urlaub (ältestes Konto zuerst). Urlaub und Sondertage springen nicht von selbst ins Folgejahr, sie zeigen das laufende oder das zuletzt gewählte Jahr; ins Folgejahr blätterst du mit ›, im Dezember erinnert „Zu tun“ an die Planung des Folgejahres und führt dich dorthin. <b>In Kalender übernehmen</b> gibt die Zeiträume an den Kalender deines Geräts.`},
  brueckentage: {titel: "Wo lohnt sich ein Brückentag?", weg: "{weg_urlaub} → Brückentage", text: `<p>Die Karte „Brückentage“ zeigt für das gewählte Jahr oben die 3 besten Vorschläge, je Feiertag nur einen (darum auch mal weniger). Darunter stehen eingeklappt unter „Alle N Vorschläge“ (N ist ihre Zahl, etwa „Alle 12 Vorschläge“) alle nach Monat und Datum, auch weitere für denselben Feiertag, bis zu 25 je Jahr und nur künftige.</p><ul><li>Ein Vorschlag hat bis zu 6 Urlaubstage und bringt mindestens doppelt so viele freie Tage. Die Zeile nennt Urlaubstage und Tage am Stück, etwa „3 Urlaubstage · 10 Tage am Stück“.</li><li>Darunter steht, was der Feiertag schenkt, etwa „+1 Tag geschenkt durch Mo 01.11. (Allerheiligen)“: Feiertage an Tagen, an denen du sonst arbeitest. Ein Feiertag am Wochenende oder an deinem freien Teilzeit-Tag schenkt nichts.</li><li>Die Sterne zeigen, wie viel er bringt: 3 Sterne bei mindestens einem geschenkten Tag je Urlaubstag, 2 bei einem je zwei Urlaubstage, sonst 1.</li><li>Ist an einem seiner Urlaubstage schon Urlaub eingetragen oder geplant (auch nur an einem Tag), verschwindet der Vorschlag.</li><li>Ein Ausrufezeichen heißt: mehr als dein Resturlaub (ohne Angesparten Urlaub); planen kannst du trotzdem.</li><li>In einer Elternzeit oder einem anderen Abschnitt ohne Stunden schlägt die App keinen Tag vor; ein Vorschlag direkt davor oder danach zählt nur die freien Tage außerhalb.</li></ul><p>[[planung]]Antippen öffnet das Blatt „Urlaub planen“ mit diesen Tagen; eingetragen wird erst mit „Eintragen“.[[sonst]]Den Urlaub trägst du dann selbst im Kalender ein.[[/]]</p>`},
  feiertage: {titel: "Feiertage, freie Tage und Faschingsdienstag", weg: "{weg_einstellungen_arbeitszeit}", text: `Feiertage gelten für <b>{bundesland}</b>, die App rechnet sie selbst aus. Der 24.12. ist {heiligabend}, der 31.12. {silvester}, der Faschingsdienstag {fasching}.[[by]] Der 15.8. (Mariä Himmelfahrt) ist bei dir {himmelfahrt}.[[/]] Eigene Feiertage legst du bei den Regeln an.`},
  eigene_feiertage: {titel: "Kann ich eigene Feiertage anlegen?", weg: "{weg_einstellungen_arbeitszeit}", text: `In der Karte <b>Feiertage</b> legst du eigene freie Tage an, einmalig oder jedes Jahr; sie wirken wie gesetzliche Feiertage. Einen berechneten Feiertag kannst du dort auch abwählen, dann ist er ein normaler Arbeitstag. Die App lädt dafür keinen Kalender aus dem Internet.`},
  jahreswechsel: {titel: "Was passiert beim Jahreswechsel?", weg: "{weg_start}", text: `Im Januar führt die Karte <b>Jahreswechsel</b> in der Übersicht durch das alte Jahr: Gleitzeit-Stand prüfen, Homeoffice-Übersicht laden und sichern. Jeder Schritt erscheint nur mit seinem Modul, erledigte merkt sich die App auf allen Geräten. Ab Februar ist die Karte weg.`},
  krank: {titel: "Krankheit und Attest", weg: "{weg_krank}", text: `Mehrere Tage am Stück trägst du mit <b>Krank eintragen</b> ein, rückwirkend und bis 7 Tage im Voraus: Tippe im Kalender auf den ersten und den letzten Tag; das Attest-Datum ist freiwillig, und mit „Rückgängig“ in der Leiste nimmst du danach alles zurück. Kranktage zählen nur an Arbeitstagen: Wochenenden, Feiertage und freie Tage lässt die App aus, Tage mit Arbeitszeit, Urlaub oder „Krank im Dienst“ bleiben, wie sie sind (die Vorschau nennt sie). Zusammenhängende Kranktage bilden eine Phase; nach 3 Tagen trägst du das Attest-Datum ein, ein Tag mit der Art „Krank mit Attest“ zählt auch ohne Datum als Attest. <b>Krank im Dienst</b> ist kein Kranktag: Die gearbeitete Zeit zählt als {ort_arbeit}, die fehlende Zeit bis zum Tagessoll füllt die App auf[[quote]], für die Quote zählt nur die gearbeitete Zeit[[/]].`},
  homeoffice_modus: {titel: "Homeoffice: mit Grenze, ohne Grenze, kein oder nur Homeoffice", weg: "{weg_einstellungen_arbeitszeit}", text: `Bei den Regeln stellst du ein, was für dich gilt, jetzt: <b>{ho_modus}</b>. <b>Mit Grenze</b> rechnet die App die Quote und warnt, <b>ohne Grenze</b> steht die Quote nur zur Info da. Bei <b>kein Homeoffice</b> gibt es nur Büro, bei <b>nur Homeoffice</b> keine Quote. Schon eingetragene Zeiten bleiben erhalten.`},
  attest_nachtragen: {titel: "Wie trage ich das Attest-Datum nach?", weg: "{weg_krank}", text: `Fehlt einer Krankheitsphase das Attest („Attest fehlt“ oder „ohne Attest“), steht unten in ihrer Karte der Knopf <b>Attest-Datum eintragen</b>. Im kleinen Blatt wählst du das Datum; es gilt für alle Tage der Phase, die dann als „Krank mit Attest“ zählen. Das gilt auch über ein Monatsende hinweg; Tage mit „Krank im Dienst“ in der Phase bleiben, wie sie sind. Der Knopf „Zur Phase …“ in der Warnkarte führt zur ersten Phase, der das Datum fehlt.`},
  quote: {titel: "[[grenze]]Was bedeutet die Homeoffice-Quote und die Grenze?[[sonst]]Was bedeutet die Homeoffice-Quote?[[/]]", weg: "[[grenze]]{weg_horest}[[sonst]]{weg_jahr}[[/]]", text: `Die Quote ist die Homeoffice-Zeit geteilt durch die ganze Arbeitszeit, minutengenau. [[grenze]]Die Grenze liegt bei <b>{grenze} %</b>: Genau {grenze} % sind erlaubt, rot wird es erst darüber.[[sonst]]Bei dir gibt es keine Grenze, die Quote steht nur zur Info da.[[/]] Ein Tag mit Homeoffice und Büro zählt als Büro-Tag.[[krank]] Bei „Krank im Dienst“ zählt nur die gearbeitete Zeit.[[/]]`},
  quote_ampel: {titel: "Was zeigt die Quote-Karte?", weg: "{weg_monat}", text: `Die Quote-Karten <b>Quote Monat</b> und <b>Quote Jahr</b> stehen auf der Übersicht und auf den Seiten Monat und Jahr: links der Ring mit deiner Quote in der Farbe der Ampel, rechts Ampel-Wort mit Zeichen, Satz und Zahlen. Die Ampel zeigt, wie viel Büro-Zeit du bis Monatsende bzw. bis 31.12. noch brauchst, damit die Quote nicht über {grenze} % liegt; gerechnet wird mit dem Soll der restlichen Arbeitstage (ohne Urlaub und Feiertage), eine laufende Stempeluhr zählt mit. <b>Im Rahmen</b> (grün, Häkchen): keine Büro-Zeit mehr nötig; <b>Büro-Zeit nötig</b> (gelb, Dreieck): mit der genannten Büro-Zeit noch zu schaffen; <b>Nicht zu halten</b> (rot, Achteck): auch mit Büro an allen restlichen Tagen nicht mehr zu schaffen. Die Ampel ist nie nur eine Farbe, die kleine Spitze außen am Ring zeigt deine Grenze, und es gibt sie nur für den laufenden oder einen künftigen Zeitraum; unter „Kacheln anpassen“ blendest du die Quote-Karte je Zeitraum aus.`},
  spielraum: {titel: "Was zeigt „HO-Spielraum“?", weg: "{weg_horest}", text: `Der Spielraum zeigt, wie viel Homeoffice du noch dazunehmen kannst, ohne über {grenze} % zu kommen, wenn du an den restlichen Tagen nach Soll arbeitest. Oben in der Karte für den Monat und in der Karte für das Jahr zeigt ein Ring die Quote bis heute. Daneben steht „Gearbeitet“ (Homeoffice und Büro, die Basis der Quote)[[krank]]; die „Ist-Zeit“ auf Monat und Jahr enthält dazu die bei „Krank im Dienst“ aufgefüllte Zeit[[/]]. Die <b>Jahres-Prognose</b> nimmt eine feste Zahl Büro-Tage pro Woche an (0 bis 5 oder „Automatisch“ nach dem Schnitt deiner gebuchten Wochen) und zeigt die Quote zum Jahresende.`},
  uebersicht: {titel: "Was steht in der Homeoffice-Übersicht?", weg: "{weg_steuer}", text: `Pro Jahr stehen darin die Zahl der {uebersicht_tage} und die Stunden[[quote]] mit der Quote[[/]].[[krank]] Die Kranktage stehen zusätzlich einzeln mit Attest-Datum.[[/]] Seite und Dateien zeigen nur, was im Jahr vorkommt: Zeilen mit 0 (etwa Tage in Elternzeit) fallen weg, [[quote]]Quote, [[/]]Stunden und die Tage im Homeoffice und im Büro stehen immer da.`},
  jahresrueckblick: {titel: "Was zeigt der Jahresrückblick?", weg: "{weg_jahr}", text: `Die Seite Jahr zeigt [[quote]]Quote, [[/]]Stunden[[krank]], Kranktage[[/]][[gleitzeit]] und den Verlauf des Gleitzeit-Kontos[[/]].[[ex_pdf]] „Jahres-PDF“ speichert den Rückblick mit allen Monaten.[[sonst]] Darunter stehen alle Monate als Tabelle.[[/]][[quote]] Am breiten Bildschirm stehen der Ring links und die Zahlen rechts daneben.[[/]]`},
  monatsnachweis: {titel: "Was steht im Monatsnachweis?", weg: "{weg_monatsnachweis}", text: `Der Nachweis für deinen Arbeitgeber (PDF oder Word) enthält jeden Tag mit Stunden und Anmerkung, die Summen (Arbeitsstunden immer, freie Tage nur, wenn es sie im Monat gibt; Erholungsurlaub[[angespart]] und Angesparter Urlaub getrennt[[/]] gezählt wie auf der Seite Urlaub, also nicht in der Elternzeit; ein älterer Eintrag, der nicht zählt, steht mit „Zählt nicht“ darin; reicht die Zeit eines Tages über die Zeitumstellung (etwa 22:00–28:00 in der Herbstnacht), steht „Zeitumstellung“ in der Anmerkung und in der App in der Zeile des Tages, denn dann ergibt Kommen bis Gehen minus Pause eine Stunde mehr oder weniger als die Stunden) und oben Name, Arbeitgeber und Personalnummer aus den Einstellungen. Quote, Homeoffice und Büro stehen nicht darin, Kranktage nur als „abwesend“. Deine Anmerkung steht wörtlich darin, schreib dort also nichts, was dein Arbeitgeber nicht lesen soll. Auf der Seite Monat öffnet ihn der Knopf „Monatsnachweis“ in der Karte „Im Monat“ für den gezeigten Monat.`},
  unterschrift: {titel: "Unterschrift im Monatsnachweis", weg: "{weg_monatsnachweis}", text: `Ab Werk stehen am Ende des Nachweises zwei Spalten: links „Ort, Datum“, rechts „Unterschrift“ mit deinem Namen in Großbuchstaben. Mit dem Schalter „Zweite Unterschrift“ kommt eine dritte Spalte für „Vorgesetzter/Vorgesetzte“ dazu. Der Ort ist ab Werk leer, das Datum steht ab Werk auf „leer (von Hand)“.`},
  export: {titel: "Export und Teilen", weg: "{weg_export}", text: `Hier erstellst du Dateien und gibst sie weiter. Mit „Teilen statt Herunterladen“ öffnet sich das Teilen-Menü deines Geräts für Mail, Nachrichten oder andere Apps; am Handy als App vom Home-Bildschirm immer. Freie Tage und Abwesenheiten stehen in den Dateien nur, wenn es sie im Zeitraum gibt; ein älterer Eintrag, der nicht zählt, steht mit „Zählt nicht“ darin (in der CSV in der letzten Spalte „hinweis“), im Kalender gar nicht.[[sicherung]] Die ganze Datenbank lädst du unter <b>{weg_sicherung}</b> mit „Sicherung herunterladen“.[[/]]`},
  exporte: {titel: "Welche Formate gibt es?", weg: "{weg_export}", text: `Es gibt {export_formate}. [[ex_pdf]]PDF eignet sich zum Lesen und Drucken. [[/]][[ex_office]]{office_formate} öffnest du im Office-Programm. [[/]][[ex_daten]]CSV ist für andere Programme.[[/]]`},
  sicherung: {titel: "Wie sichere ich meine Daten?", weg: "{weg_sicherung}", text: `[[am_server]]Der Server sichert jede Nacht um 03:10 Uhr in seinen Datenordner, holt eine ausgefallene Sicherung beim Start nach[[sonst]][[im_browser]]Die Web-App legt jeden Tag beim ersten Start eine Sicherung im Speicher des Browsers an[[sonst]]Die App legt jeden Tag beim ersten Start eine Sicherung im Datenordner an[[/]][[/]] und behält die letzten sieben; „Sicherung herunterladen“ speichert die ganze Datenbank, „Wiederherstellen“ spielt sie wieder ein; die Seite hat drei Abschnitte in der Reihenfolge der Tätigkeit: <b>Sichern</b> ([[am_rechner]]Sicherung herunterladen[[sonst]][[am_server]]Sicherung herunterladen[[sonst]]verschlüsselte Sicherung mit Ziel und Passwort, dazu die Datenbank als Datei[[/]][[/]]), <b>Wiederherstellen</b> (eine Karte, eine Dateiwahl) und <b>Prüfen</b> (Daten prüfen, Gelöschte Tage: dort holst du einen Eintrag mit „Wiederherstellen“ zurück oder löschst ihn mit „Endgültig löschen“ sofort und unwiderruflich, ohne die 30 Tage zu warten). [[zutun]][[sync]]Ohne Synchronisieren erinnert[[sonst]]Bei dir erinnert[[/]] „Zu tun“ nach {sicherung_tage} Tagen ohne Sicherung.[[sonst]]Die Karte „Zu tun“ ist bei dir aus, die App erinnert dich nicht.[[/]] Vor dem Wiederherstellen sichert die App den alten Stand.[[im_browser]][[sonst]] Scheitert eine Sicherung, zeigt die Seite Sicherung das in Rot[[zutun]], und „Zu tun“ meldet es sofort[[/]].[[/]]`},
  handy_sicherung: {titel: "Verschlüsselte Sicherung", weg: "{weg_sicherung}", text: `[[im_browser]]In der Karte <b>Sichern</b> erstellt die Web-App mit „Sicherung erstellen“ eine <b>verschlüsselte</b> Kopie deiner Daten (AES-256), mit einem Passwort, das du dort festlegst. Mit „Neueste Sicherung als Datei speichern“ legst du sie außerhalb der App ab, etwa in iCloud Drive.[[sonst]]In der Karte <b>Sichern</b> legt die Android-App eine <b>verschlüsselte</b> Kopie deiner Daten (AES-256) in deinen Cloud-Speicher, mit einem Passwort, das du festlegst. Du wählst, wie oft gesichert wird und wie viele Sicherungen bleiben.[[/]] <b>Ohne das Passwort ist die Sicherung nicht lesbar</b>, niemand kann es zurücksetzen.`},
  wiederherstellen: {titel: "Wiederherstellen Schritt für Schritt", weg: "{weg_sicherung} → Wiederherstellen", text: `<ol><li>Lade mit <b>Sicherung herunterladen</b> den jetzigen Stand als Datei (.db) herunter. So hast du einen Weg zurück, den du selbst in der Hand hast.</li><li>Tippe in der Karte <b>Wiederherstellen</b> auf <b>Datei auswählen</b> und wähle die Sicherung, die du einspielen willst[[am_rechner]][[sonst]][[am_server]][[sonst]] (.db oder verschlüsselt .zsich; die App erkennt die Art selbst)[[/]][[/]].</li><li>Tippe auf <b>Wiederherstellen …</b> und bestätige mit <b>Alles ersetzen</b>. Alle Einträge und Einstellungen kommen dann aus der Sicherung.</li><li>Die App prüft die Datei vorher. Ist sie beschädigt, abgeschnitten oder keine Sicherung dieser App, lehnt sie ab, und deine Daten bleiben, wie sie sind. Dateien über 5 MB nimmt sie nicht an („Die Datei ist zu groß (höchstens 5 MB).“).</li><li>Danach meldet die App, wie viele Tage sie eingespielt hat. Sieh dir einen bekannten Tag und die Seite Jahr an[[sicherung]] und starte <b>Daten prüfen</b>[[/]].</li>[[sync]]<li>Mit Synchronisieren gilt dieser Stand danach auf allen Geräten. Beim nächsten Synchronisieren übernehmen die anderen Geräte ihn. Tage, die es in der Sicherung nicht gibt, verschwinden auch dort. Hat ein anderes Gerät inzwischen etwas geändert, das dieses Gerät noch nicht kannte, erscheint das als Konflikt, und du entscheidest selbst.</li>[[/]]<li>Lief gerade eine Stempeluhr, beendet das Wiederherstellen sie. Die App meldet dann: „Die laufende Stempeluhr (seit hh:mm Uhr) ist beendet. Bitte die Zeit seit dem Kommen nachtragen.“</li><li>Falsche Sicherung erwischt? Unter <b>Stand vor dem letzten Wiederherstellen</b> lädst du den Stand davor herunter und spielst ihn genauso wieder ein.</li></ol><p>Zum <b>Üben</b> spielst du die Sicherung aus Schritt 1 gleich wieder ein: Es ändert sich nichts, und du kennst den Weg, wenn es darauf ankommt. Eine verschlüsselte Sicherung (.zsich) spielst du in der Android- und der Web-App in derselben Karte ein, mit ihrem Passwort; sie nimmt auch eine Sicherung aus dem Ziel. In der Demo und über die freigegebene Oberfläche gibt es das Wiederherstellen nicht.</p>`},
  daten_pruefen: {titel: "Was macht „Daten prüfen“?", weg: "{weg_sicherung}", text: `Im Abschnitt „Prüfen“ sucht <b>Daten prüfen</b> Fehler in deinen Einträgen und ändert nichts: Gehen vor Kommen, doppelt belegte Tage, [[stempel]]Einträge, die die laufende Stempeluhr schneiden (nach dem Synchronisieren), [[/]]Arbeit an Feiertagen, Urlaub an Feiertagen oder in Zeiten ohne Stunden (etwa Elternzeit) oder mehr Urlaub als Anspruch, je Fund mit Link zum Tag. Ist ein Fund in Ordnung, blendet <b>Nicht mehr anzeigen</b> ihn aus, auf allen Geräten und auch in der Sicherung. Unter <b>… ignoriert – anzeigen</b> holst du ihn mit <b>Wieder anzeigen</b> zurück. Ändert sich seine Zahl, zum Beispiel die Urlaubstage, erscheint er von selbst wieder.`},
  app_pruefen: {titel: "Wie prüfe ich, ob die App richtig rechnet?", weg: "{weg_sicherung} → Prüfen → Erweitert", text: `<b>App prüfen</b> rechnet einen festen Satz erfundener Tage durch und vergleicht mit Werten, die von Hand gerechnet sind. Die Prüfung läuft in einer eigenen Datenbank im Speicher und fasst deine Daten nicht an. Jede Fassung der App liefert dasselbe Ergebnis.`},
  fehlerprotokoll: {titel: "Wo sehe ich Fehler der App?", weg: "{weg_einstellungen_ueber}", text: `Das <b>Fehlerprotokoll</b> zeigt die letzten 50 unerwarteten Fehler dieses Geräts mit Zeit, Seite, kurzem Text, Version und Fassung. Es bleibt auf diesem Gerät, die App sendet nichts. Zeiten, Daten, Pfade, Adressen und zitierte Texte fallen vorher weg. „Kopieren“ legt die Liste in die Zwischenablage, „Leeren“ löscht sie.`},
  update: {titel: "Wie erfahre ich von einer neuen Version?", weg: "", text: `[[am_server]]Der Server (Docker, nur für Admins) fragt alle 30 Tage (nach einer Fehlantwort am nächsten Tag erneut) und auf <b>Jetzt auf Update prüfen</b> sofort bei GitHub nach der Nummer der neuesten Version; eine neuere steht in „Zu tun“, und <b>Jetzt aktualisieren</b> öffnet die Zip im Browser. Der Server lädt und installiert nichts, das machst du selbst; deine Daten bleiben.[[sonst]]Die Windows- und die Android-App fragen bei GitHub nach der Nummer der neuesten Version: alle 30 Tage (nach einer Fehlantwort am nächsten Tag erneut), mit „Updates automatisch installieren“ (ab Werk an) täglich, auf <b>Jetzt auf Update prüfen</b> sofort.<ul><li>Eine neuere Version lädt die App still im Hintergrund, prüft Größe, Prüfsumme und die Signatur des Entwicklers und installiert sie beim nächsten Start; „Jetzt installieren“ geht sofort. Danach steht einmal „Neue Version installiert“, deine Daten bleiben.</li>[[am_rechner]]<li>Startet die neue Windows-Version nicht, kehrt die App zur alten zurück. Ist der Ordner der App nicht beschreibbar, installiert sie nichts.</li>[[sonst]]<li>Android fragt ab Version 12 nicht nach, darunter einmal je Update. Dafür erlaubst du der App einmal „Unbekannte Apps installieren“.</li>[[/]]<li>Klappt das Installieren nicht, öffnet <b>Jetzt aktualisieren</b> in „Zu tun“ die Datei im Browser.</li></ul>[[/]] {update_stand} {update_aus}`},
  neue_version: {titel: "Neue Version der Web-App", weg: "", text: `Die Web-App fragt beim Zurückkehren in die App (höchstens einmal je Minute, nicht ohne Netz) und alle {version_minuten} Minuten nur bei ihrer eigenen Adresse nach einer neuen Version. Dann steht oben „Neue Version bereit“; tippe auf „Neu laden“, wenn es passt, vorher geht nichts verloren. Ohne Verbindung bleibt die zuletzt gesehene Seite stehen (oben „Keine Verbindung“); „Deine Eingabe ist nicht gespeichert“ meldet die App nur, wenn ein Speichern scheitert. <b>Jetzt auf Update prüfen</b> ({weg_einstellungen_ueber}) fragt sofort bei ihrer Adresse.`},
  web_ohne_server: {titel: "Web-App ohne Server (iPhone, iPad, Browser)", weg: "{weg_sicherung}", text: `Die Web-App läuft ganz im Browser deines Geräts (Safari ab 17.2, Chrome ab 125), ohne Server, der deine Daten sieht. Öffne ihre Adresse in Safari, wähle <b>Teilen → Zum Home-Bildschirm</b> und starte sie nur noch über dieses Symbol. <b>Deine Daten liegen nur im Speicher des Browsers</b>, darum erinnert die App nach {sicherung_tage} Tagen an eine Sicherung (das Band oben wird rot ab der dreifachen Zeit, frühestens nach 180 Tagen), außer Synchronisieren ist eingerichtet: Dann synchronisiert sie von selbst. Hängt der Start, erscheint nach kurzer Zeit „Neu laden“; Synchronisieren und die Suche nach einer neuen Version beginnen erst, wenn die Übersicht steht, ohne Netz gar nicht.`},
  umzug: {titel: "Auf ein anderes Gerät umziehen", weg: "{weg_einstellungen_geraete}", text: `<p>Neues Handy, neuer Rechner oder die Web-App: Deine Daten liegen nur auf deinen Geräten, also bringst du sie selbst hinüber. <b>Synchronisieren</b> passt, wenn beide Geräte weiterlaufen sollen; am neuen Gerät wählst du denselben Speicherort mit demselben Sync-Passwort oder koppelst per Code. Für einen einmaligen Umzug erstellst du am alten Gerät eine <b>Sicherung</b> und spielst sie am neuen unter Sicherung mit „Wiederherstellen“ ein. Beim ersten Start öffnet „Ja, Daten holen“ dieselbe Anleitung.</p><div class="knoepfe"><button type="button" data-klick="umzugBlatt">Umzug starten</button></div>`},
  sync: {titel: "Wie synchronisiere ich mehrere Geräte?", weg: "{weg_sync}", text: `Synchronisieren heißt: Alle deine Geräte haben denselben Stand. [[freigabe]]Ist noch nichts eingerichtet, führt dich die Karte in vier Schritten durch die Einrichtung (<b>Einrichten</b>: Speicherort, Angaben, Sync-Passwort, erster Lauf); <b>Alle Einstellungen zeigen</b> zeigt stattdessen alle Wege auf einmal. [[/]]Du wählst einen Speicherort (Ordner, eigener Server, GitHub, dieses Gerät als Speicherort oder ein anderes Gerät per Code) und ein Sync-Passwort, das auf allen Geräten gleich ist (beim eigenen Server zuerst dort festlegen; ein neues braucht mindestens {sync_passwort_min} Zeichen, ein älteres, kürzeres nimmt die App an, wenn es zu den vorhandenen Sync-Dateien passt); damit sind die Dateien verschlüsselt; ist es eingerichtet, steht oben eine Statuszeile mit Ampel, Stand, „zuletzt vor …“, der Zahl der Geräte und dem Knopf <b>Jetzt synchronisieren</b>; den aktiven Speicherort zeigt die Seite zuerst, die anderen Wege stehen unter <b>Anderen Speicherort einrichten</b>; danach läuft es von selbst, verschieden geänderte Tage entscheidest du unter „Konflikte“; kommt ein neuer Stand, während du etwas eingibst, bleibt die Seite stehen und oben steht <b>Neuer Stand</b> (erst speichern, dann <b>Neu laden</b>). Ist das Netz oder der Speicherort gerade weg (auch Google Drive), versucht es die App nach 1, 5 und 15 Minuten noch einmal, auch nach „Jetzt synchronisieren“, und sofort, wenn das Netz zurück ist; bei falschem Passwort, abgelehntem Token, nötiger Anmeldung oder einem Konflikt wartet sie auf dich; die Warnung unter „Zu tun“ nennt den Speicherort und bleibt wie das rote Sync-Symbol oben und der Hinweis auf der Seite Synchronisieren, bis es dort wieder klappt, auch wenn ein anderer Speicherort gerade geklappt hat.`},
  github: {titel: "Synchronisieren über GitHub", weg: "{weg_sync}", text: `Alle Geräte legen ihre Einträge verschlüsselt in <b>ein privates Repo in deinem GitHub-Konto</b> (ein öffentliches lehnt die App ab); GitHub sieht nur verschlüsselte Dateien. Du brauchst ein fein abgestuftes Token (<b>github_pat_…</b>) mit „Contents: Read and write“ nur für dieses Repo; ein klassisches (<b>ghp_…</b>) lehnt die App ab. In der App trägst du Repo und Token ein und wählst <b>Mit GitHub verbinden</b>. Die Web-App vom eigenen Server (…/mobil/) synchronisiert nur mit diesem Server, nicht über GitHub.`},
  anmeldedienst: {titel: "Synchronisieren mit einem Server mit Anmeldung", weg: "{weg_sync}", text: `Verlangt dein eigener Server (Docker) eine Anmeldung, melden sich die Windows- und die Android-App dort einmal als Gerät an, mit Benutzername oder E-Mail-Adresse und Passwort; das Passwort speichert die App nicht, sie behält nur einen Schlüssel für dieses Gerät. Die E-Mail-Adresse legst du im Browser am Server unter <b>{weg_einstellungen_geraete}</b> in der Karte „Person“ fest, sie gilt auch auf der Anmeldeseite; hat der Admin den E-Mail-Versand eingerichtet, gilt sie erst nach dem Link in einer Mail, dein Benutzername enthält dann kein @, und auf der Anmeldeseite hilft <b>Passwort vergessen</b>. Der Server nimmt Sync-Dateien erst an, wenn dort ein Sync-Passwort steht (Seite Synchronisieren, <b>Passwort festlegen</b>): erst am Server, dann am Gerät dasselbe, sonst meldet das Gerät „Der Server nimmt Sync-Dateien erst an …“ (ältere Versionen fragen nach dem Passwort). <b>iPhone und iPad</b> öffnen in Safari die Adresse des Servers mit <b>/mobil/</b> am Ende.`},
  sync_aus: {titel: "Synchronisieren abschalten und Geräte zählen", weg: "{weg_sync}", text: `Die Seite Synchronisieren zeigt, wie viele Geräte gerade mitmachen (eingerichtet oben in der Statuszeile). In der Liste „Geräte“ steht oben dieses Gerät mit seiner Geräte-ID, ein Tipp auf dieselbe ID unter <b>{weg_einstellungen_geraete}</b> führt hierher. Unter <b>{weg_einstellungen_module}</b> schaltest du „Synchronisieren“ nur für dieses Gerät ab; es meldet sich mit einem letzten Synchronisieren ab, das erst gilt, wenn es jeden eingerichteten Speicherort erreicht hat (bis dahin versucht es die App weiter; einen Speicherort, den du nicht mehr nutzt, trägst du unter Synchronisieren aus). Ist ein Gerät allein übrig, schaltet es das Synchronisieren selbst ab.`},
  geraet_entfernen: {titel: "Altes Gerät entfernen", weg: "{weg_sync} → Geräte", text: `Die Liste zeigt je Gerät Name, Fassung, Gerät, wann es zuletzt synchronisiert hat und seine Kennung; den Namen dieses Geräts legst du dort selbst fest. Eine neu installierte App oder ein geleerter Browser-Speicher ist ein neues Gerät, die Sync-Datei des alten bleibt liegen. Mit <b>Gerät entfernen</b> löschst du sie; deine Einträge bleiben auf allen Geräten. Hat ein Gerät seit über 30 Tagen nichts geschrieben, schlägt die App das selbst vor.`},
  aussehen: {titel: "Aussehen und Handy", weg: "{weg_einstellungen_aussehen}", text: `Die Darstellung folgt der Fensterbreite (schmal mit Tableiste unten, breit mit Seitenleiste), du wählst Farbe (Hell, Dunkel, Automatisch), Glaseffekt (An, Aus), Hintergrund (Verlauf, Aurora, Uni), Akzentfarbe (Blau, Grün, Orange, Rot, Violett, Graphit) und Zeitformat; ab Werk folgt die Farbe dem System (Automatisch), die Akzentfarbe ist Blau und der Hintergrund Aurora; eine gespeicherte Wahl bleibt. Glaseffekt Aus macht die Flächen deckend und spart Leistung; Farbe, Glaseffekt, Hintergrund und Akzentfarbe gelten nur auf diesem Gerät, das Zeitformat auf allen; gedruckt wird immer schlicht und hell, ohne Menü, Leisten und Knöpfe, vom Monatsnachweis nur die Vorschau. Im Browser legst du die Seite über „Zum Home-Bildschirm“ als App ab.[[am_rechner]] Am Windows-Rechner öffnet die App ihr eigenes Fenster, nur wenn das nicht geht einen Browser, den du hier unter „Browser für das Fenster der App“ wählst.[[/]]`},
  zeitformat: {titel: "Stunden als 07:30 oder 7,50?", weg: "{weg_einstellungen_aussehen}", text: `Stunden erscheinen als „07:30“ (Stunden und Minuten) oder „7,50“ (mit Komma), eingestellt ist {zeitformat}. Das gilt für alle Anzeigen und Exporte und auf allen deinen Geräten; gerechnet wird immer in Minuten. Beim Eintippen nimmt die App beides an.`},
  abschnitte: {titel: "Teilzeit, Elternzeit und andere Arbeitszeiten", weg: "{weg_einstellungen_arbeitszeit}", text: `Ohne Abschnitt gilt deine Standard-Arbeitszeit ({wochenstunden} Stunden, {arbeitstage}). Mit „Neuer Abschnitt ab …“ legst du einen Zeitraum mit eigenen Wochenstunden an, etwa Teilzeit, Elternzeit oder Altersteilzeit; Arten mit „0 Std.“ wie Elternzeit, „Altersteilzeit (frei, 0 Std.)“ oder „Unbezahlter Urlaub (0 Std.)“ haben kein Soll, Urlaub, Gleittag und Familientag lassen sich dort nicht eintragen (gilt für jeden Abschnitt mit 0 Std.). Bei Teilzeit verteilst du die Stunden gleichmäßig oder trägst Stunden je Tag ein, höchstens 10 je Tag.`},
  gueltigkeit: {titel: "Ab wann gelten geänderte Regeln?", weg: "{weg_einstellungen_arbeitszeit}", text: `Geänderte Regeln gelten ab Werk <b>ab heute</b>: Vergangene Tage und das Gleitzeit-Konto bleiben, wie sie sind. Du kannst stattdessen ein Datum wählen oder rückwirkend für alle Zeiträume ändern; vorher fragt die App nach und zeigt, an wie vielen Tagen sich die Gleitzeit ändert und um wie viel sich das Gleitzeit-Konto ändert. Die Liste „Gültigkeit der Regeln“ zeigt, ab wann was gilt, je Eintrag nur die geänderten Werte; die Regeln selbst stehen in eingeklappten Gruppen mit den Kurzwerten in der Kopfzeile, „Regeln speichern“ erscheint erst nach einer Änderung. Ab 1.11. wählst du oben auf der Seite auch das Folgejahr; Dienstverhältnis, Kind krank, Feiertage und Übernahme gelten dann ab 1.1. dieses Jahres.`},
  stand_anders: {titel: "Mein Gleitzeit-Stand oder die Soll-Zeiten sind plötzlich anders", weg: "{weg_einstellungen_person}", text: `Das passiert, wenn sich Regeln, Feiertage oder Abschnitte auch für vergangene Tage ändern. Trag danach den Gleitzeit-Stand mit Datum neu ein, damit das Konto wieder stimmt.`},
  profile: {titel: "Profile: fest, eigene, ein- und ausschalten", weg: "{weg_einstellungen_module} → Vorbelegung (Profile)", text: `Ein Profil ist ein fertiger Satz Regeln, wahlweise mit Akzentfarbe und Hell oder Dunkel; „Anwenden“ setzt es ab heute. Fest dabei sind etwa „Nur Zeiterfassung“, „Mit Homeoffice-Grenze“ und „Büro + Homeoffice“, eigene legst du dazu an, und sie kommen beim Synchronisieren auf deine Geräte. Die Urlaubstage eines Profils gelten für Jahre ohne eigenen Anspruch, bei dir {urlaub_tage} Tage. Die Arbeitszeit-Vorlagen (Vollzeit 40 Std., Vollzeit 40,5 Std., Teilzeit 30 Std., Teilzeit 20 Std.) sind keine Profile: Sie setzen nur Wochenstunden und Arbeitstage.`},
  module: {titel: "Module: Teile der App ein- und ausschalten", weg: "{weg_einstellungen_module}", text: `Bei den Modulen schaltest du ab, was du nicht brauchst, in eingeklappten Gruppen mit Zähler (z. B. „Abwesenheit: 6 von 9 an“); die Voreinstellung Einfach, Üblich oder Alles oben schaltet nur Module, nie deine Einträge. Abgeschaltetes erscheint nirgends mehr, auch nicht in dieser Hilfe; deine Einträge bleiben und sind nach dem Einschalten wieder da. „Synchronisieren“ gilt als einziges Modul nur für dieses Gerät.`},
  zuruecksetzen: {titel: "Alles zurücksetzen (Werkseinstellungen)", weg: "{weg_einstellungen_module} → Werkseinstellungen", text: `„Alles zurücksetzen“ löscht auf diesem Gerät alle Einträge und Einstellungen, auch Passwort und Einstellungen zum Synchronisieren; danach gelten wieder die Voreinstellung und alle Module. Den Stand davor sichert die App, du lädst ihn unter <b>{weg_sicherung}</b> bei „Wiederherstellen“ herunter. Die anderen Geräte behalten ihre Einträge. In der Demo und über die freigegebene Oberfläche gibt es die Funktion nicht.`},
  personen: {titel: "Mehrere Personen auf dem Server", weg: "{weg_einstellungen_geraete}", text: `Auf einem Server mit Anmeldung hat jede Person ihren eigenen Datenordner, niemand sieht die Daten der anderen. Du meldest dich mit Namen und Passwort an; „Neu anlegen“ legt einen Zugang an, „Abmelden“ steht im Menü (in einem schmalen Fenster unter 700 px nur als Symbol oben). Die Rückfrage vor dem Abmelden schaltest du mit „Nicht mehr fragen“ ab. Namen ändern und „Meinen Zugang löschen“ findest du in den Einstellungen.`},
  admin: {titel: "Personen verwalten (nur Admins)", weg: "{weg_einstellungen_geraete} → Personen verwalten", text: `Admins sperren Personen, setzen ein Passwort zurück, geben oder nehmen das Admin-Recht und löschen Zugänge. Gelöschte Personen liegen auf dem Server unter <b>Gelöschte Personen</b> und lassen sich dort wiederherstellen. Du siehst nie ein Passwort, und es bleibt immer mindestens ein Admin. Unter <b>E-Mail-Versand einrichten</b> trägst du Mail-Anbieter, Benutzer, Passwort und die https-Adresse des Servers ein (Port 25, 465, 587 oder 2525; nicht localhost, Link-Local oder Multicast, ein Mail-Server im eigenen Netz geht); <b>Speichern</b> gilt sofort, <b>Test-Mail an mich</b> prüft es, und das Passwort liegt verschlüsselt nur auf deinem Server.`},
  // Debugging 29.11.2026: Häufige Fragen (Gruppe haeufige_fragen), Inhalt wie in den ausführlichen Abschnitten und im Wiki
  faq_quote: {titel: "Wie rechnet die App die Quote?", weg: "[[grenze]]{weg_horest}[[sonst]]{weg_jahr}[[/]]", text: `Homeoffice-Zeit geteilt durch die ganze Arbeitszeit, minutengenau. Ein Tag mit Homeoffice und Büro zählt als Büro-Tag. [[grenze]]Bis {grenze} % ist alles in Ordnung, rot wird es erst darüber.[[sonst]]Bei dir gibt es keine Grenze, die Quote steht nur zur Info da.[[/]]`},
  faq_gleittag: {titel: "Wie nehme ich einen Gleittag?", weg: "{weg_tag}", text: `Ein Gleittag ist ein ganzer freier Tag mit eigener Art, er geht nicht vom Urlaub ab. Öffne den Tag in Woche oder Monat, tippe auf <b>Bearbeiten</b> und wähle im Abschnitt „Art des Tages“ unter „Mehr“ den Gleittag.[[planung]] Mehrere Tage im Voraus trägst du unter „Urlaub planen“ ein.[[/]][[!keine_gleittage]] Höchstens <b>{gleittage_max}</b> im Jahr.[[/]]`},
  faq_sync_passwort: {titel: "Ich habe das Sync-Passwort vergessen", weg: "{weg_sync}", text: `Es lässt sich nicht zurückholen, von niemandem. Setze auf einem Gerät ein neues Sync-Passwort und gib auf allen anderen Geräten dasselbe ein.`},
  faq_urlaub_uebertragen: {titel: "Wird mein Resturlaub ins neue Jahr übertragen?", weg: "{weg_urlaub} → Erweitert", text: `Ja, der Resturlaub geht von selbst ins nächste Jahr, den Übertrag kannst du von Hand korrigieren. Er gilt nur bis zu einer Frist, die vom Dienstverhältnis abhängt[[zutun]], und „Zu tun“ erinnert sechs Wochen vorher[[/]].[[angespart]] Beamte in Bayern: Was nach dem 30.06. übrig ist, spart die App selbst an.[[/]]`},
  dienstbefreiung: {titel: "Was ist Dienstbefreiung?", weg: "{weg_tag}", text: `Dienstbefreiung ist bezahlte Freistellung vom Dienst, zum Beispiel für einen Arzttermin, einen Einsatz bei der Feuerwehr, ein Ehrenamt oder einen Behördengang. Einen ganzen Tag wählst du am Tag unter „Mehr“; er gilt als erfüllt wie Sonderurlaub, vom Urlaub geht nichts ab. Stunden trägst du an Arbeitstagen im Feld „Dienstbefreiung“ bei den Zeiten ein, höchstens so viel, wie bis zum Tagessoll noch fehlt; sie zählen für Ist und Gleitzeit wie gearbeitet[[quote]], aber nicht in die Quote[[/]].<ul><li>Beispiel bei 8 Stunden Tagessoll, Alarm um 10:30, zurück um 13:30: Kommen 08:00, Gehen 10:30, Kommen 13:30, Gehen 16:00 und Dienstbefreiung 3:00.</li><li>Die Lücke zählt als Pause, die Pflichtpause ist damit erfüllt; mit 5:00 Arbeit und 3:00 Dienstbefreiung ist der Tag voll.</li></ul>Der Zähler unter {weg_sondertage} hat kein Limit.`},
  dienstbefreiung_einsatz: {titel: "Ich war mitten am Tag im Einsatz. Was trage ich ein?", weg: "{weg_tag}", text: `Trag die Arbeit vor und nach dem Einsatz als zwei Einträge ein; die Lücke von 3:00 zählt als Pause und deckt die Pflichtpause (Beispiel unter „Was ist Dienstbefreiung?“). Gehst du erst um 17:00, hast du 6:00 gearbeitet; von der Dienstbefreiung zählen dann nur 2:00 bis zum Tagessoll, die dritte Stunde des Einsatzes nicht. An einem freien Tag erfasst die App keinen Einsatz (frei bleibt frei); den Einsatz kannst du in der Anmerkung des Tages festhalten.`},
  faq_krank_dienst: {titel: "Was heißt Krank im Dienst?", weg: "{weg_tag}", text: `Du hast gearbeitet und gehst krank nach Hause. Die gearbeitete Zeit zählt als {ort_arbeit}, die fehlende Zeit bis zum Tagessoll füllt die App als „Krank im Dienst“ auf. Der Tag ist kein Kranktag[[quote]], und in die Quote geht nur die gearbeitete Zeit[[/]]. Monat und Jahr nennen die aufgefüllte Zeit unter der Ist-Zeit („davon Krank im Dienst aufgefüllt“).`},
  faq_kappzeit: {titel: "Warum zählt ein Teil meiner Zeit nicht (Kappzeit)?", weg: "{weg_einstellungen_arbeitszeit}", text: `Das ist Kappzeit: Zeit außerhalb der Regelarbeitszeit (ab Werk 06:00 bis 20:00) und, ohne Freigabe, alles über der Tagesgrenze (ab Werk 10 Stunden nach der Pause). Die Seite Tag zeigt sie unter Soll und Ist mit dem Grund. Beides stellst du in den Regeln ein oder ab, Tage vor dem 26.11.2026 rechnen wie bisher.`},
  faq_geraet_wechseln: {titel: "Wie ziehe ich auf ein neues Gerät um?", weg: "[[sync]]{weg_sync}[[sonst]]{weg_sicherung}[[/]]", text: `[[sync]]Richte auf dem neuen Gerät das Synchronisieren mit demselben Speicherort und Sync-Passwort ein, dann holt es sich alle Einträge. Das alte Gerät entfernst du danach unter „Geräte“.[[sonst]]Lade auf dem alten Gerät die Sicherung herunter und spiele sie auf dem neuen mit „Wiederherstellen“ ein. Ist die Sicherung verschlüsselt, brauchst du ihr Passwort.[[/]]`},
  faq_sicherung_zurueck: {titel: "Wie spiele ich eine Sicherung zurück?", weg: "{weg_sicherung}", text: `Unter „Wiederherstellen“ wählst du die Sicherungsdatei; ist sie verschlüsselt, gibst du ihr Passwort ein. Vorher sichert die App den alten Stand, du kannst also zurück.`},
  faq_update: {titel: "Wie bekomme ich eine neue Version?", weg: "", text: `Die Windows- und die Android-App laden eine neuere Version selbst und installieren sie beim nächsten Start (ab Werk an, abschaltbar: {weg_einstellungen_ueber}, dort auch „Jetzt auf Update prüfen“); sie fragen dafür täglich, sonst alle 30 Tage (nach einer Fehlantwort am nächsten Tag erneut) bei GitHub. Der Server (Docker, nur für Admins) meldet sie[[zutun]] in „Zu tun“ mit „Jetzt aktualisieren“[[/]], dort installierst du sie selbst. Die Web-App holt neue Versionen von ihrer eigenen Adresse: Oben steht dann „Neue Version bereit“, und „Neu laden“ holt sie, vorher geht nichts verloren.`},
  faq_daten_loeschen: {titel: "Wie lösche ich alle meine Daten?", weg: "{weg_einstellungen_module} → Werkseinstellungen", text: `„Alles zurücksetzen“ löscht auf diesem Gerät alle Einträge und Einstellungen, auch die zum Synchronisieren. Den Stand davor sichert die App, du findest ihn unter <b>{weg_sicherung}</b> bei „Wiederherstellen“. Die anderen Geräte behalten ihre Einträge[[sync]], dort setzt du sie genauso zurück[[/]].`},
  datenschutz: {titel: "Wann spricht die App mit anderen Geräten oder dem Internet?", weg: "", text: `<p>Die App sendet keine Daten an Dritte und misst nichts. Sie lädt nichts von fremden Adressen, außer beim Update unten. Es gibt genau diese Ausnahmen:</p><ul><li><b>Synchronisieren über GitHub</b>, nur wenn du sie einrichtest: Die App spricht nur mit <b>api.github.com</b> und deinem eigenen Repo. Dorthin gehen nur verschlüsselte Sync-Dateien. GitHub sieht deine Zeiten nicht, wohl aber, wann ein Gerät synchronisiert. Das Token bleibt auf deinem Gerät.</li><li><b>Synchronisieren mit deinem eigenen Server</b> (Windows- und Android-App), nur mit der Adresse, die du einträgst. Bei einem Server mit Anmeldung holt die App mit Benutzername oder E-Mail-Adresse und Passwort einmal einen Schlüssel für dieses Gerät. Das Passwort speichert sie nicht.</li><li><b>Mails vom Server mit Anmeldung</b>, nur wenn der Admin deines Servers einen eigenen Mail-Server (SMTP) einträgt: Dein Server schickt dir dann eine Mail, um deine Adresse zu bestätigen oder dein Passwort zurückzusetzen, nur verschlüsselt und nur über den Mail-Server, den der Admin eingetragen hat. Die Adresse wird nur dafür und zum Anmelden gespeichert. Das Passwort des Mail-Kontos liegt nur auf deinem eigenen Server, dort verschlüsselt. Die Apps selbst verschicken nie Mails.</li><li><b>Ein Gerät als Speicherort</b>, nur wenn du es einschaltest: Andere Geräte im selben Netz erreichen dann auf Port 8793 nur die verschlüsselten Sync-Dateien, nicht die App. Auch zum Lesen braucht ein Gerät den Nachweis, dass es das Sync-Passwort kennt; ohne ihn bekommt es keine Datei, nur die Liste mit Namen und Prüfsummen. Die Freigabe öffnet sich von selbst nur in einem Netz, das du einmal bestätigt hast („Ist das dein Heimnetz?“). Für die Rückfrage merkt sich die App die Adresse und unter Windows die Kennung des Routers, nur auf diesem Gerät. Eine Windows- oder Android-App mit einer älteren Version als dieser kann hier nichts mehr lesen. Sie bittet dann immer wieder, hier einmal das Passwort einzugeben, auch wenn es stimmt. Darum alle Geräte zuerst aktualisieren.</li><li><b>Windows-App am iPhone oder iPad bedienen</b>, nur wenn du es einschaltest: Die Oberfläche ist dann im eigenen Netz auf Port 8794 erreichbar, nur mit dem Zugang aus dem QR-Code. Er gilt nur einmal und höchstens {handy_code_minuten} Minuten. Beim Scannen bekommt das Handy einen eigenen Schlüssel, der {handy_tage} Tage nach der letzten Nutzung abläuft. Unter „Verbundene Handys“ siehst du alle und entfernst jedes einzeln. Wie beim Speicherort im selben Netz öffnet auch diese Freigabe von selbst nur in einem bestätigten Netz. „App beenden“ und das Einrichten des Synchronisierens gehen dort nicht.</li><li><b>Update</b> (Windows- und Android-App, Server (Docker) nur für Admins): Alle 30 Tage (nach einer Fehlantwort am nächsten Tag erneut) fragt die App bei GitHub nach der Nummer der neuesten Version (<b>api.github.com</b>, ohne Anmeldung, ohne Token). Dabei sieht GitHub die IP-Adresse deines Geräts, beim Server die des Servers. Die App sendet keine Daten von dir. Die Windows- und die Android-App laden eine neuere Version zusätzlich selbst, solange „Updates automatisch installieren“ an ist (ab Werk; dann fragen sie täglich): nur die Datei ihrer Fassung aus dem neuesten Release, nur von <b>github.com</b> und den Datei-Servern von GitHub (<b>release-assets.<wbr>githubusercontent.<wbr>com</b>, <b>objects.<wbr>githubusercontent.<wbr>com</b>), höchstens 64&nbsp;MB. Vor dem Installieren prüft die App Größe, Prüfsumme und die Signatur des Entwicklers und nimmt nur eine neuere Version. Der Server (Docker) und die Web-App laden nichts herunter und installieren nichts. Wo die App nicht selbst installiert, gilt: <b>Jetzt aktualisieren</b> öffnet die Datei der neuesten Version im Browser; das Laden und Installieren machen dann Browser und Gerät, erst wenn du tippst. Auf „Jetzt auf Update prüfen“ stellt die App dieselbe Abfrage sofort, auch wenn die Prüfung ausgeschaltet ist (höchstens einmal je Minute). {update_stand} {update_aus}</li><li><b>Web-App ohne Server:</b> Sie spricht nur mit dem Server, der sie ausliefert. Ihre Programmdateien kommen beim ersten Start und bei einer neuen Version von dieser Adresse. Der Betreiber dieser Adresse sieht dabei deine IP-Adresse, aber keine Eingaben.</li></ul><p>In jeder Sync-Datei stehen, verschlüsselt wie deine Einträge, auch der Name dieses Geräts, die Fassung und grob das Gerät (Modell oder Browser und System). So zeigen deine anderen Geräte es in ihrer Liste. Eine Seriennummer oder IP-Adresse steht nicht darin.</p><p><b>Eingebaute Bibliotheken</b></p><ul><li><b>ZXing</b> (Android-App) liest den QR-Code beim Koppeln. Die Bibliothek baut keine Verbindung auf.</li><li><b>pycryptodome</b> (Web-App ohne Server) verschlüsselt Sicherung und Sync-Dateien, weil ihr Python im Browser keine eigene mitbringt. Die Bibliothek rechnet nur und baut keine Verbindung auf. Die Windows-, Android- und Server-Fassung nutzen dafür OpenSSL.</li><li><b>Python-Kern</b> (Web-App ohne Server) ist ein eigener Bau von Pyodide mit einer neueren Datenbank (SQLite 3.55.0). Er baut keine Verbindung auf und lädt nichts nach.</li></ul><p><b>Android</b></p><ul><li>Die Android-App legt ihre verschlüsselte Sicherung in den Cloud-Ordner deines eigenen Kontos. Die Verbindung dorthin macht dein Gerät, nicht die App.</li><li>Außerdem nimmt die Gerätesicherung von Google die Datenbank mit. Die App verschlüsselt sie dafür nicht eigens. Ab Android 9 geschieht das nur, wenn das Gerät die Sicherung verschlüsselt (mit gesetzter Bildschirmsperre). Passwort-Schlüssel und GitHub-Token sind davon ausgenommen. Wer das nicht möchte, schaltet in den Android-Einstellungen die Google-Sicherung für Apps aus. Android 7 und 8 sichern die App gar nicht, auch nicht beim Umzug per Kabel; nutze dort eine Sicherungsdatei.</li><li>Ab Android 17 fragt die App nach dem Recht „Geräte in der Nähe“, erst wenn du einen eigenen Server im eigenen Netz, das Koppeln per Code oder „Dieses Gerät als Speicherort“ nutzt. Android verlangt es für jede Verbindung im eigenen Netz. Die App sucht damit keine Geräte und verbindet sich nur wie oben beschrieben. Ohne das Recht gehen diese Wege nicht. Zeigt der Name deines Servers zu Hause auf eine Adresse im eigenen Netz, braucht auch er das Recht. Scheitert das Synchronisieren mit deinem Server und fehlt das Recht, bittet die App deshalb auch dann darum. GitHub, der Cloud-Ordner und ein Server mit öffentlicher Adresse brauchen es nicht.</li>{gehen_android_datenschutz}</ul><p><b>Eigener Server</b></p><ul><li>Die App hat ohne Anmeldedienst keine Anmeldung. Betreibe einen Server nur in einem privaten Netz oder hinter einem geschützten Zugang.</li></ul><p><b>Fehlerprotokoll</b></p><ul><li>Die App merkt sich die letzten 50 unerwarteten Fehler nur auf diesem Gerät ({weg_einstellungen_ueber}). Sie sendet sie nie, weitergeben kannst nur du sie mit „Kopieren“. Das Protokoll des Servers (Docker) nennt bei einem Fehler nur seine Art, den Bereich der App (ohne Datum) und die Stelle im Programm, nie deine Eingaben.</li></ul><p><b>Gelöschte Tage (Papierkorb)</b></p><ul><li>Geleerte Tage und gelöschte Einträge bleiben 30 Tage im Papierkorb, nur auf diesem Gerät. Bei jedem Eintrag steht, an welchem Tag er entfernt wird („wird am … entfernt“). So lange stehen sie auch in Sicherungsdateien aus dieser Zeit. Mit <b>Endgültig löschen</b> entfernst du einen Eintrag früher, nach einer Rückfrage; das lässt sich nicht rückgängig machen. In Sicherungsdateien, die du vorher gemacht hast, steht er weiter. Beim Einspielen einer Sicherung kommt der Papierkorb nicht mit.</li></ul>{datenschutz_seite}${HILFE_URHEBER}`}
};
// Wann ein Abschnitt erscheint (fehlt der Schlüssel: immer); gleich für alle Fassungen.
const HILFE_GILT = {
  // Debugging 29.11.2026: Häufige Fragen nur, wo ihr ausführlicher Abschnitt gilt
  faq_quote: () => HILFE_GILT.quote(),
  faq_gleittag: () => modulAn("gleittage"),
  faq_sync_passwort: () => HILFE_GILT.sync(),
  faq_urlaub_uebertragen: () => HILFE_GILT.urlaub(),
  faq_krank_dienst: () => HILFE_GILT.krank(),
  faq_geraet_wechseln: () => modulAn("abgleich") || modulAn("sicherung"),
  faq_sicherung_zurueck: () => HILFE_GILT.sicherung(),
  faq_daten_loeschen: () => HILFE_GILT.zuruecksetzen(),
  monat_raster: () => modulAn("monat"),
  urlaub: () => modulAn("urlaub"),
  zusatzurlaub: () => modulAn("urlaub"),
  elternzeit_kuerzen: () => modulAn("urlaub"),
  resturlaub: () => modulAn("urlaub"),
  gleitzeit: () => modulAn("gleittage") || modulAn("gleitzeit"),
  sicherung: () => modulAn("sicherung"),
  sondertage: () => modulAn("sonderurlaub") || modulAn("kind_krank"),
  dienstbefreiung: () => modulAn("dienstbefreiung"),
  dienstbefreiung_einsatz: () => HILFE_GILT.dienstbefreiung(),
  monatsnachweis: () => modulAn("monatsnachweis"),
  unterschrift: () => modulAn("monatsnachweis"),
  kurzbefehle: () => PLATTFORM === "android",
  gehen_meldung: () => PLATTFORM === "android" && modulAn("stempel"),
  laufende_uhr: () => modulAn("stempel"),
  widget: () => PLATTFORM === "android",
  fehler_melden: () => PLATTFORM === "android",
  wiederherstellen: () => modulAn("sicherung"),
  daten_pruefen: () => modulAn("sicherung"),
  gleitzeit_verlauf: () => modulAn("gleitzeit"),
  kappung: () => modulAn("gleitzeit"),
  update: () => updateHier(),
  neue_version: () => WEB_PLATTFORMEN.includes(PLATTFORM),
  zutun: () => modulAn("zutun"),
  quote: () => HILFE_BEDINGUNG.quote(),
  krank: () => modulAn("krank"),
  sync: () => modulAn("abgleich"),
  anmeldedienst: () => modulAn("abgleich"),
  quote_ampel: () => mitGrenze(),
  spielraum: () => mitGrenze(),
  familientage: () => modulAn("familientage"),
  angespart: () => modulAn("angespart"),
  uebersicht: () => hoModus() !== "kein" && modulAn("nachweis"),
  freizeitkonto: () => modulAn("freizeit"),
  planung: () => modulAn("planung") && modulAn("urlaub"),           // die Planung ist ein Abschnitt der Seite Urlaub
  handy_sicherung: () => ["android", "browser"].includes(PLATTFORM) && modulAn("sicherung"),   // wie sichInfo in sicherung.js
  zuruecksetzen: () => !DEMO?.aktiv && !FERN,                   // wie werkKarte in einstellungen_module.js
  brueckentage: () => modulAn("urlaub"),
  export: () => modulAn("export"),
  exporte: () => modulAn("export"),
  personen: () => PERSON,
  admin: () => PERSON && ADMIN,
  sync_aus: () => modulAn("abgleich"),
  github: () => modulAn("abgleich") && modulAn("github"),
  gehen_vergessen: () => modulAn("stempel"),
  beginn_korrigieren: () => modulAn("stempel"),
  wochenziel: () => modulAn("woche"),
  jahresrueckblick: () => modulAn("jahr")
};
// Zeigt diese Fassung den Abschnitt s (Bedingung in HILFE_GILT)?
const hilfeSichtbar = s => !HILFE_GILT[s] || !!HILFE_GILT[s]();
const WEB_PLATTFORMEN = ["browser", "server"];                  // Web-App: lädt neue Versionen selbst von ihrer Adresse (Band „Neue Version bereit“)

// Das Jahreslimit „Kind krank“ des laufenden Jahres (nicht des angesehenen), wie die API es für die Seite „Sondertage“ liefert; bei einem Fehler ein Strich.
async function hilfeKindKrank() {
  try { return (await api("GET", `/urlaub/${heute.getFullYear()}`)).kind_krank_max; } catch (e) { return HILFE_KEIN_WERT; }
}
// Stand der Update-Abfrage (GET /update, wie Einstellungen → Über die App): true, false oder null, wenn die Fassung sie nicht kennt oder die API nicht antwortet.
async function hilfeUpdateAn() {
  if (!updateHier()) return null;
  try { const u = await api("GET", "/update"); return typeof u?.an === "boolean" ? u.an : null; } catch (e) { return null; }
}
const UPDATE_PLATTFORMEN = ["desktop", "android"];              // diese Fassungen fragen bei GitHub nach einer neuen Version, der Server nur für Admins
// Fragt diese Fassung nach einer neuen Version? Windows und Android immer, der Server (Docker) nur für Admins hinter dem Anmeldedienst (wie routen _update_erlaubt).
const updateHier = () => UPDATE_PLATTFORMEN.includes(PLATTFORM) || (PLATTFORM === "server" && !!PERSON && ADMIN);
const HILFE_UPDATE_STAND = {true: "Bei dir ist die Abfrage an.", false: "Bei dir ist die Abfrage aus. Die App fragt nicht von selbst bei GitHub nach und lädt nichts.", null: "Die Abfrage ist ab Werk an."};
const HILFE_ARBEITSTAG = "ein normaler Arbeitstag";
// Nur die Namen, deren Bedingung gilt: paare [[Name, gilt], …] → [Name, …].
const hilfeNurAn = paare => paare.filter(([, an]) => an).map(([n]) => n);
// Was die App aus den Einträgen rechnet, nach Homeoffice-Modus und Modulen (Abschnitt „Wofür ist die App gedacht?“).
const hilfeRechnet = () => aufzaehlung(hilfeNurAn([["die Quote", hoModus() === "grenze" || hoModus() === "ohne"], ["Gleitzeit", modulAn("gleitzeit")],
  ["Urlaub", modulAn("urlaub")], ["Krankheit", modulAn("krank")], ["die Homeoffice-Übersicht", hoModus() !== "kein" && modulAn("nachweis")]])) || "deine Arbeitszeit";
// Knöpfe der Karte „Art des Tages“: Orte nach Homeoffice-Modus, Krank nur mit seinem Modul („Homeoffice, Büro und Krank“).
const hilfeSchnellwahl = () => aufzaehlung(hilfeNurAn([["Homeoffice", einOrt() !== "dst"], ["Büro", einOrt() !== "ho"], ["Krank", modulAn("krank")]]));
// Arten, die man im Voraus plant (Urlaubsplanung), nur mit eingeschaltetem Modul.
const hilfePlanArten = () => aufzaehlung(hilfeNurAn([["Erholungsurlaub", true], ["Gleittage", modulAn("gleittage")], ["Angesparten Urlaub", modulAn("angespart")],
  ["Familientage", modulAn("familientage")], ["Sonderurlaub", modulAn("sonderurlaub")]]), "oder");
// Kacheln der Übersicht unter „Heute“ (start.js teile), nur mit eingeschaltetem Modul.
const hilfeKacheln = () => aufzaehlung(hilfeNurAn([["„Heute“ (gearbeitet gegen das Tagessoll)", true], ["„Diese Woche“ (Ist und Saldo der Woche)", modulAn("woche")], ["Gleitzeit", modulAn("gleitzeit")],
  ["Urlaub", modulAn("urlaub")], ["Freizeitkonto", modulAn("freizeit")], ["Krank", modulAn("krank")]]));
// Tage, die „Erfassung gültig ab“ als Stand vor dem Datum abfragt (dieselben Module wie die Felder in einstellungen_person.js).
const hilfeStartTage = () => aufzaehlung(hilfeNurAn([["Urlaub", modulAn("urlaub")], ["Gleittage", modulAn("gleittage")], ["Kranktage", modulAn("krank")],
  ["Tage „Kind krank“", modulAn("kind_krank")]]));
// Tage der Homeoffice-Übersicht (Abschnitt „uebersicht“): Erholungsurlaub, Angesparter Urlaub (getrennt wie bericht._ZEILEN), Gleittage und Kranktage nur mit ihrem Modul.
const hilfeUebersichtTage = () => aufzaehlung(hilfeNurAn([["Tage Erholungsurlaub", modulAn("urlaub")], ["Tage Angesparter Urlaub", modulAn("angespart")], ["Gleittage", modulAn("gleittage")], ["Tage Sonderurlaub", modulAn("sonderurlaub")], ["Kranktage", modulAn("krank")],
  ["Tage Kind krank", modulAn("kind_krank")], ["Tage Dienstbefreiung (ganztags und stundenweise)", modulAn("dienstbefreiung")], ["Tage Krank im Dienst (nur aufgeführt)", modulAn("krank")], ["reinen HO-Tage", true], ["Büro-Tage", true], ["Elternzeit-Tage", true]]));
// Formate des Exports je Modul (wie ENDUNG_MODUL in formate.js); Word gibt es nur beim Monatsnachweis (monatsnachweis.js).
const HILFE_WORD = "Word (nur Monatsnachweis)";
const HILFE_EXPORT_FORMATE = [["ex_pdf", ["PDF"]], ["ex_office", ["Excel", HILFE_WORD]], ["ex_daten", ["CSV"]]];
const HILFE_KEINE_FORMATE = "keine Formate, sie sind alle abgeschaltet";
const HILFE_KALENDER = "einen Kalender (.ics) mit deinen Abwesenheiten";   // export.ICS_ARTEN: alle ganztägigen Arten
// Namen der Formate eines Moduls m (Word nur mit eingeschaltetem Monatsnachweis).
const hilfeFormate = m => HILFE_EXPORT_FORMATE.find(([k]) => k === m)[1].filter(n => n !== HILFE_WORD || modulAn("monatsnachweis"));
// Formate und Kalender für den Abschnitt „exporte“ als Text, nur mit eingeschaltetem Modul; ohne Format HILFE_KEINE_FORMATE.
function hilfeExportFormate() {
  const formate = HILFE_EXPORT_FORMATE.filter(([m]) => modulAn(m)).flatMap(([m]) => hilfeFormate(m));
  return aufzaehlung(modulAn("ex_kalender") ? [...formate, HILFE_KALENDER] : formate) || HILFE_KEINE_FORMATE;
}
// Bereiche der App mit ihren sichtbaren Reitern als HTML-Liste (wie Seitenleiste und Menü: navWeg); jeder Name maskiert.
function hilfeBereiche() {
  return BEREICHE.map(([b, , reiter]) => [bereichName(b), reiter.filter(([s]) => !navWeg(s)).map(([, n]) => n)]).filter(([, r]) => r.length)
    .map(([name, r]) => `<li><b>${esc(name)}</b>${r.length > 1 || r[0] !== name ? ": " + esc(r.join(", ")) : ""}</li>`);
}
// Beispiel zur ersten Pausenstufe [ab, pause] (Minuten): halbe Pause oder 25 Minuten nach der Schwelle zählen anteilig, ab Schwelle + Pause die volle.
function hilfePause(stufen) {
  if (!stufen.length) return {};
  const [ab, p] = stufen[0], zw = p > PAUSE_BEISPIEL_MIN ? PAUSE_BEISPIEL_MIN : Math.floor(p / 2);
  return {pause_ab: zeitText(ab), pause_dauer: zeitText(p), pause_zwischen: zeitText(ab + zw), pause_zwischen_min: zw, pause_voll: zeitText(ab + p)};
}
const PAUSE_BEISPIEL_MIN = 25;                                  // Zwischenwert im Beispiel, solange die Pause länger ist
// Abschalten der Update-Prüfung: den Schalter „Neue Version“ gibt es nur, wo die App fragt (wie Abschnitt „update“); die Web-App fragt nur ihre eigene Adresse (Abschnitt „neue_version“).
function hilfeUpdateAus() {
  return {update_aus: HILFE_GILT.update() ? `Ein- und ausschalten: ${weg("einstellungen", "ueber")} → Neue Version.`
    : "Die Web-App fragt nicht bei GitHub, nur bei ihrer eigenen Adresse."};
}
// Grenzen des Gleitzeit-Kontos als Text, z. B. „40 Std. im Plus oder 10 Std. im Minus“ (wort „und“ für die Grenzlinien, die zugleich stehen); eine Grenze 0 (kein Hinweis) fehlt, beide 0: leer.
const hilfeGleitzeitGrenzen = (k, wort = "oder") => [[zutunSaldoGrenze(k), "Plus"], [zutunSaldoMinus(k), "Minus"]].filter(([n]) => n).map(([n, r]) => `${n} Std. im ${r}`).join(` ${wort} `);
// Werte für die Platzhalter der Texte aus den Regeln k (und der API, wo die Zahl nur der Server kennt). Eingesetzt wird nur mit esc().
async function hilfeWerte(k) {
  const kind = modulAn("sonderurlaub") || modulAn("kind_krank") ? await hilfeKindKrank() : HILFE_KEIN_WERT, updateAn = await hilfeUpdateAn();
  return {grenze: k.ho_grenze, ho_modus: HO_MODI[hoModus()], gleittage_max: k.gleittage_max, familientage_max: k.familientage_max, kind_krank_max: kind,
    kind_krank_dienst: KIND_KRANK_DIENSTE[k.kind_krank_dienst] || "", jahr: heute.getFullYear(), urlaub_tage: k.urlaub_tage,
    sicherung_tage: zutunSicherungTage(k), gleitzeit_grenzen: hilfeGleitzeitGrenzen(k), gleitzeit_linien: hilfeGleitzeitGrenzen(k, "und"),
    kappung_stichtag: kappungTag(k.kappung_stichtag), kappung_grenze: komma(Math.round(k.kappung_grenze_min / 6) / 10),
    wochenstunden: komma(k.wochenstunden), arbeitstage: String(k.arbeitstage).replace(/,/g, ", "), bundesland: BUNDESLAENDER[k.bundesland] || k.bundesland,
    heiligabend: k.heiligabend_frei ? "frei" : HILFE_ARBEITSTAG, silvester: k.silvester_frei ? "frei" : HILFE_ARBEITSTAG,
    himmelfahrt: k.himmelfahrt_frei ? "ein Feiertag" : HILFE_ARBEITSTAG,
    fasching: k.fasching_std === null || k.fasching_std === undefined ? "ist " + HILFE_ARBEITSTAG : "hat höchstens " + komma(k.fasching_std) + " Std. Soll",
    pausenregel: pausenText(), ...hilfePause(k.pausen || []), update_an: updateAn, update_stand: HILFE_GILT.update() ? HILFE_UPDATE_STAND[updateAn] : "",
    ort_arbeit: {kein: "Büro", nur: "Homeoffice"}[hoModus()] || "Homeoffice oder Büro", rechnet: hilfeRechnet(), schnellwahl: hilfeSchnellwahl(),
    plan_arten: hilfePlanArten(), uebersicht_kacheln: hilfeKacheln(), start_tage: hilfeStartTage(), uebersicht_tage: hilfeUebersichtTage(), export_formate: hilfeExportFormate(), office_formate: aufzaehlung(hilfeFormate("ex_office")), bereich_homeoffice: bereichName("homeoffice"), bereiche_zahl: hilfeBereiche().length,
    zeitformat: k.zeitformat === "dezimal" ? "7,50" : "07:30", rueck_sekunden: Math.round(RUECK_MS / 1000),
    sync_passwort_min: SYNC_PASSWORT_MIN, handy_code_minuten: HANDY_CODE_MINUTEN, handy_tage: HANDY_TAGE,
    version_minuten: Math.round(VERSION_TAKT / 60000), grenze_name: grenzeName(datumZuIso(heute)), ...hilfeUpdateAus()};
}
// Platzhalter, die fertiges HTML liefern; es entsteht nur aus festen Namen, jeder Name einzeln mit esc() (hilfeBereiche).
const HILFE_HTML = {bereiche: () => hilfeBereiche().join(""),
  // Benachrichtigung „Gehen vergessen?“ gibt es nur in der Android-App (Erinnerung.java); die anderen Fassungen fragen nur bei offener App.
  gehen_android_datenschutz: () => PLATTFORM === "android" ? "<li>Die Benachrichtigung „Gehen vergessen?“ entsteht nur im Gerät. Dafür fragt die App einmal nach dem Recht für Benachrichtigungen; abgelehnt bleibt sie aus. Damit sie auch nach einem Neustart kommt, startet Android die App dafür kurz im Hintergrund. Verbindungen gehen dabei nur zu deinem eigenen Sync-Ziel, wenn du eines eingerichtet hast (vor der Erinnerung einmal synchronisieren).</li>" : "",
  datenschutz_seite: () => aufPages() ? '<p>Diese Web-App läuft bei GitHub Pages. Dafür gibt es eine eigene <a href="datenschutz.html">Datenschutzerklärung dieser Seite</a>. Dort steht auch, an wen du dich wendest, wenn du den Protokollen bei GitHub widersprechen willst (Art. 21 DSGVO). Kontakt: <a href="mailto:zeiterfassung.app@icloud.com">zeiterfassung.app@icloud.com</a>.</p>' : ""};   // nur dort liegt die Seite (grundlage.js)
// Bedingungen der Bausteine [[name]] … [[/]]: eigene Namen hier, jeder andere Name ist ein Modul (modulAn). w: die Werte aus hilfeWerte.
const HILFE_BEDINGUNG = {
  grenze: () => mitGrenze(), ohne: () => hoModus() === "ohne", kein: () => hoModus() === "kein", nur: () => hoModus() === "nur",
  sync: () => modulAn("abgleich"), zwei_orte: () => !einOrt(), einort: () => !!einOrt(), quote: () => hoModus() === "grenze" || hoModus() === "ohne", by: () => KONFIG.bundesland === "BY",
  pausen: () => (KONFIG.pausen || []).length > 0, kk_eigen: () => KONFIG.kind_krank_dienst === "eigen", keine_gleittage: () => !KONFIG.gleittage_max,
  update_an: w => updateHier() && w.update_an !== false, start_tage: w => !!w.start_tage, uebersicht_kacheln: w => !!w.uebersicht_kacheln,
  gleitzeit_grenzen: w => !!w.gleitzeit_grenzen, tagesgrenze: w => !!w.grenze_name,
  am_server: () => PLATTFORM === "server", im_browser: () => PLATTFORM === "browser", am_rechner: () => PLATTFORM === "desktop", in_android: () => PLATTFORM === "android",
  freigabe: () => PLATTFORM === "desktop" || PLATTFORM === "android"   // nur dort gibt es die Freigabe für andere Geräte und die Frage nach dem Heimnetz
};
// Gilt die Bedingung bed? „a+b“ heißt a und b, „!a“ heißt nicht a.
const hilfeGilt = (bed, w) => bed.split("+").every(t => t.startsWith("!") !== (HILFE_BEDINGUNG[t.replace("!", "")] || (() => modulAn(t.replace("!", ""))))(w));
// Innerster Baustein [[bed]]ja[[sonst]]nein[[/]] (ohne weitere [[ darin); Bausteine dürfen ineinander stehen, sie werden von innen nach außen gelöst.
const HILFE_BAUSTEIN = /\[\[(?!sonst\]\])(!?\w+(?:\+!?\w+)*)\]\]((?:(?!\[\[)[\s\S])*?)(?:\[\[sonst\]\]((?:(?!\[\[)[\s\S])*?))?\[\[\/\]\]/g;
// Löst alle Bausteine in text auf: Es bleibt nur der feste Text, dessen Bedingung gilt (Werte setzt erst hilfeFuellen ein).
function hilfeBausteine(text, werte) {
  for (let vorher = ""; vorher !== text;) {
    vorher = text;
    text = text.replace(HILFE_BAUSTEIN, (_, bed, ja, nein = "") => hilfeGilt(bed, werte) ? ja : nein);
  }
  return text;
}
// Setzt in text die Bausteine und Platzhalter ein: {weg_<seite>[_<unterseite>]} als weg(seite, unterseite), {name} aus werte; alles maskiert, Unbekanntes bleibt leer.
function hilfeFuellen(text, werte) {
  return hilfeBausteine(text, werte).replace(/\{(\w+)\}/g, (_, name) => {
    if (HILFE_HTML[name]) return HILFE_HTML[name]();
    const [vorsatz, seite, unter = ""] = name.split("_");
    return esc(vorsatz === "weg" && seite ? weg(seite, unter) : werte[name] ?? "");
  });
}
// „Fremde Bausteine und Lizenzen“ unter „Über diese App“: Übersicht und Lizenztexte liegen als Dateien in app/web/lizenzen (in jeder Fassung).
// Die Übersicht ist Markdown (DRITTLIZENZEN.md, auch für den Quelltext); die Seite liest daraus je Fassung (## Abschnitt) die Zeilen der Tabelle.
const LIZENZ_ORDNER = "lizenzen/";                              // relativ: gilt auch unter /mobil/ und bei GitHub Pages
const LIZENZ_UEBERSICHT = "DRITTLIZENZEN.md";
const LIZENZ_DATEI = /`([\w.-]+\.txt)`/g;                       // Lizenztexte, die eine Zelle „Text“ nennt
const LIZENZ_NAME = /^[\w-][\w.-]*\.txt$/;                      // nur Dateien direkt im Ordner, nie ein Weg nach oben
const LIZENZ_SPALTEN = {name: "Teil", version: "Version", lizenz: "Lizenz", wofuer: "Wofür", text: "Text"};
const LIZENZ_FEHLT = "Der Text ließ sich nicht laden. Bitte später noch einmal versuchen.";
const LIZENZ_SERVER = "Server (Docker): Er enthält nur den eigenen Code. Python kommt dort aus dem Abbild, das du selbst lädst.";
const LIZENZ_OHNE = "–";                                       // Zelle ohne Angabe
const LIZENZ_KEIN_TEXT = "Kein Lizenztext nötig";
const LIZENZ_GELADEN = new Map();                               // Datei -> Versprechen des Textes: Apache-2.0 und MPL-2.0 nennen mehrere Zeilen, geladen wird einmal
// Lädt die Datei name aus dem Ordner lizenzen (einmal je Datei). -> Versprechen des Textes oder LIZENZ_FEHLT; danach kann ein neuer Versuch laden.
function lizenzLaden(name) {
  if (!LIZENZ_NAME.test(name) && name !== LIZENZ_UEBERSICHT) return Promise.resolve(LIZENZ_FEHLT);
  if (!LIZENZ_GELADEN.has(name)) LIZENZ_GELADEN.set(name, fetch(LIZENZ_ORDNER + name).then(r => r.ok ? r.text() : Promise.reject()).catch(() => { LIZENZ_GELADEN.delete(name); return LIZENZ_FEHLT; }));
  return LIZENZ_GELADEN.get(name);
}
// Zellen einer Tabellenzeile in Markdown, ohne Backticks.
const lizenzZellen = zeile => zeile.trim().replace(/^\||\|$/g, "").split("|").map(z => z.trim());
// Liest die Übersicht md: je Abschnitt (## Titel) mit Tabelle eine Gruppe. -> [{titel, teile: [{name, version, lizenz, wofuer, texte: [Datei, …]}]}]
function lizenzGruppen(md) {
  const gruppen = [];
  let gruppe = null, spalten = null;
  for (const zeile of md.split(/\r?\n/)) {
    if (zeile.startsWith("## ")) { gruppe = {titel: zeile.slice(3).trim(), teile: []}; gruppen.push(gruppe); spalten = null; continue; }
    if (!gruppe || !zeile.startsWith("|")) continue;
    const zellen = lizenzZellen(zeile);
    if (!spalten) { spalten = Object.fromEntries(Object.entries(LIZENZ_SPALTEN).map(([k, t]) => [k, zellen.indexOf(t)])); continue; }
    if (zellen.every(z => /^-+$/.test(z))) continue;          // Trennzeile unter dem Kopf
    const wert = k => (zellen[spalten[k]] ?? "").replace(/`/g, "");
    const texte = [...new Set(Array.from((zellen[spalten.text] ?? "").matchAll(LIZENZ_DATEI), m => m[1]).filter(d => LIZENZ_NAME.test(d)))];
    gruppe.teile.push({name: wert("name"), version: wert("version"), lizenz: wert("lizenz"), wofuer: wert("wofuer"), texte});
  }
  return gruppen.filter(g => g.teile.length);
}
// Neues Element tag mit Klasse klasse und Text text (nur textContent: die Werte stammen aus einer Datei).
function lizenzKnoten(tag, klasse, text = "") {
  const k = document.createElement(tag);
  if (klasse) k.className = klasse;
  k.textContent = text;
  return k;
}
// Knopf „Lizenztext“ für Datei datei des Bausteins name (Nummer i von n, wenn er mehrere Texte hat).
function lizenzKnopf(name, datei, i, n) {
  const k = lizenzKnoten("button", "lizenz-knopf", n > 1 ? `Lizenztext ${i + 1}` : "Lizenztext");
  k.type = "button";
  k.dataset.klick = "lizenzText";
  k.dataset.arg = JSON.stringify([datei, name]);
  k.setAttribute("aria-label", `Lizenztext von ${name}` + (n > 1 ? ` (${i + 1} von ${n})` : ""));
  return k;
}
// Ein Baustein als Zeile: Name, Version und Lizenz, wofür, Knöpfe für seine Lizenztexte.
function lizenzTeil(t) {
  const zeile = lizenzKnoten("li", "lizenz-teil"), angaben = lizenzKnoten("div", "lizenz-angaben"), knoepfe = lizenzKnoten("div", "lizenz-knoepfe");
  const version = t.version && t.version !== LIZENZ_OHNE ? `Version ${t.version} · ` : "";
  angaben.append(lizenzKnoten("b", "", t.name), lizenzKnoten("span", "hinweis", version + t.lizenz), lizenzKnoten("span", "", t.wofuer));
  knoepfe.append(...(t.texte.length ? t.texte.map((d, i) => lizenzKnopf(t.name, d, i, t.texte.length)) : [lizenzKnoten("span", "hinweis", LIZENZ_KEIN_TEXT)]));
  zeile.append(angaben, knoepfe);
  return zeile;
}
// Liste aller Gruppen: je Fassung eine Überschrift und ihre Bausteine, am Ende der Satz zum Server. -> Elemente zum Einsetzen
const lizenzListeBauen = gruppen => [...gruppen.flatMap(g => {
  const liste = lizenzKnoten("ul", "lizenz-liste");
  liste.append(...g.teile.map(lizenzTeil));
  return [lizenzKnoten("h3", "lizenz-gruppe", g.titel), liste];
}), lizenzKnoten("p", "hinweis", LIZENZ_SERVER)];
// Aktion beim Aufklappen des Abschnitts: lädt die Übersicht einmal und zeichnet die Liste (bei Fehler die Meldung, beim nächsten Aufklappen neu).
async function lizenzListe() {
  const ort = $("#lizenz-liste");
  if (!ort || ort.dataset.geladen) return;
  ort.dataset.geladen = "1";
  const md = await lizenzLaden(LIZENZ_UEBERSICHT), gruppen = md === LIZENZ_FEHLT ? [] : lizenzGruppen(md);
  if (!gruppen.length) { delete ort.dataset.geladen; ort.replaceChildren(lizenzKnoten("p", "", LIZENZ_FEHLT)); ort.firstChild.setAttribute("role", "status"); return; }
  ort.replaceChildren(...lizenzListeBauen(gruppen));
}
// Aktion „Lizenztext“: öffnet das Blatt mit dem Text der Datei datei für den Baustein name; Text nur über textContent.
async function lizenzText(datei, name) {
  blatt(`<div class="lizenz-oben"><h3>${esc(name)}</h3><div class="knoepfe"><button type="button" ${kl("blattZu")}>Schließen</button></div></div>
    <pre class="lizenz-text" tabindex="0" aria-label="${esc("Lizenztext von " + name)}">Wird geladen …</pre>`);
  const text = await lizenzLaden(datei), feld = $("#blatt.auf .lizenz-text");
  if (feld) feld.textContent = text;
}
// Abschnitt „Fremde Bausteine und Lizenzen“: ein Satz, was das ist; die Liste kommt beim Aufklappen (data-auf, Ereignis toggle in anlauf.js).
const lizenzAbschnitt = () => `<details class="faq lizenzen" data-abschnitt="lizenzen" data-auf="lizenzListe"><summary>Fremde Bausteine und Lizenzen</summary><div>
      <p>Die App selbst steht unter der Lizenz PolyForm Noncommercial 1.0.0 (erste Zeile). Sie nutzt fremde Bausteine, zum Beispiel Python. Hier stehen sie je Fassung mit Version, Lizenz und Zweck. Ihren Lizenztext öffnest du in der Zeile.</p>
      <div id="lizenz-liste" class="lizenz-uebersicht"><p role="status">Wird geladen …</p></div></div></details>`;
// ---- Suche (Hilferunde 23.11.2026): filtert beim Tippen nur im DOM (hidden, open, textContent), schreibt nie HTML; das Wort übersteht ein Neuzeichnen der Seite.
let hilfeSuchwort = "";
const HILFE_KEINE_TREFFER = "Nichts gefunden. Versuch ein anderes Wort.";
// Debugging 29.11.2026: Umlaute je zweimal gefaltet (ä wie ae und wie a), damit „uebersicht“ und „ubersicht“ beide „Übersicht“ finden; ß wie ss.
const HILFE_UMLAUTE = {"ä": ["ae", "a"], "ö": ["oe", "o"], "ü": ["ue", "u"], "ß": ["ss", "ss"]};
const HILFE_FALTUNGEN = [0, 1];
// Text t klein und mit Umlauten in Faltung i (HILFE_UMLAUTE).
const hilfeFalten = (t, i) => t.toLocaleLowerCase("de").replace(/[äöüß]/g, c => HILFE_UMLAUTE[c][i]);
// Trifft das Suchwort den Text? Groß und klein egal, Umlaute auch umschrieben, jedes Wort muss vorkommen; leeres Suchwort trifft alles.
function hilfeTrifft(text, suchwort) {
  const formen = HILFE_FALTUNGEN.map(i => hilfeFalten(text, i));
  return suchwort.split(/\s+/).filter(Boolean).every(w => HILFE_FALTUNGEN.some(i => formen[i].includes(hilfeFalten(w, i))));
}
// Text eines Abschnitts für die Suche: Titel und Inhalt ohne Weg und Wiki-Link (die stehen in jedem Abschnitt gleich).
const hilfeSuchText = d => [...d.querySelectorAll("summary, details > div > :not(.hilfe-weg):not(.hilfe-wiki)")].map(e => e.textContent).join(" ");
// Wendet das Wort im Suchfeld an: Treffer aufgeklappt, übrige und leere Gruppen ausgeblendet, Trefferliste oben, „Nichts gefunden“ als Statuszeile;
// Leeren klappt alles wieder zu.
function hilfeFiltern() {
  const feld = $("#hilfe-suche");
  if (!feld) return;
  const war = hilfeSuchwort.trim(), wort = feld.value.trim(), treffer = new Set();
  hilfeSuchwort = feld.value;
  let anzahl = 0;
  document.querySelectorAll("#hilfe-liste .hilfe-gruppe").forEach(g => {
    let da = 0;
    g.querySelectorAll("details.faq").forEach(d => {
      const trifft = hilfeTrifft(hilfeSuchText(d), wort);
      d.hidden = !trifft;
      if (wort) d.open = trifft; else if (war) d.open = false;
      if (trifft && wort) treffer.add(d.dataset.abschnitt);
      da += trifft;
    });
    g.hidden = !da;
    if (wort) g.open = da > 0; else if (war) g.open = false;   // ohne vorheriges Wort bleibt die Gruppe des Sprungziels offen
    anzahl += da;
  });
  hilfeTrefferListe(treffer);
  $("#hilfe-leer").textContent = anzahl ? "" : HILFE_KEINE_TREFFER;
}
// Trefferliste über den Gruppen: nur die Einträge der Treffer sichtbar (nur hidden, kein HTML), die Zahl für Screenreader; leere Menge: Liste weg.
function hilfeTrefferListe(treffer) {
  const liste = $("#hilfe-treffer");
  liste.hidden = !treffer.size;
  liste.querySelectorAll("li").forEach(li => { li.hidden = !treffer.has(li.dataset.treffer); });
  $(HILFE_ZAHL).textContent = treffer.size ? `${treffer.size} Treffer` : "";
}
// Klick in der Trefferliste auf den Abschnitt, der schon in der Adresse steht: Ohne hashchange spränge der Link nicht, darum hier selbst hin.
function hilfeTrefferKlick(e) {
  const a = e.target.closest("a");
  if (!a || a.getAttribute("href") !== location.hash) return;
  e.preventDefault();
  hilfeSuchwort = $("#hilfe-suche").value = "";
  hilfeFiltern();
  hilfeSpringen(a.parentElement.dataset.treffer);
}
// Taste im Suchfeld: Escape leert die Suche (nur dort; das Escape der Seite schlösse sonst ein Blatt).
function hilfeSuchTaste(e) {
  if (e.key === "Escape" && e.target.value) {
    e.preventDefault(); e.stopPropagation();
    e.target.value = "";
    hilfeFiltern();
  }
}
const HILFE_SUCHE = `<label for="hilfe-suche">Hilfe durchsuchen</label><input type="search" id="hilfe-suche" autocomplete="off" enterkeyhint="search" placeholder="z. B. Urlaub, Pause, Sync" aria-controls="hilfe-treffer">`;
const HILFE_ZAHL = ".hilfe-suche > p.sr";                         // Zahl der Treffer für Screenreader (ohne id: die Prüfung erlaubt .sr nur ohne)
// Trefferliste: je sichtbarem Abschnitt ein Eintrag mit Tiefenlink #/hilfe/<schlüssel>, ab Werk alle versteckt (hilfeTrefferListe zeigt sie).
const hilfeTrefferHtml = (abschnitte, werte) => `<p class="sr" role="status"></p><nav id="hilfe-treffer" class="hilfe-treffer" aria-label="Treffer der Suche" hidden><ul>`
  + abschnitte.map(s => `<li data-treffer="${s}" hidden><a href="#/hilfe/${s}">${hilfeFuellen(HILFE_TEXTE[s].titel, werte)}</a></li>`).join("") + "</ul></nav>";

// ---- Seite „Hilfe“
// Abschnitt aus der Adresse (#/hilfe/<schlüssel>), wenn ihn diese Fassung zeigt; sonst leer.
function hilfeAdressZiel() {
  const s = hashTeile()[1] || "";
  return Object.hasOwn(HILFE_TEXTE, s) && hilfeSichtbar(s) ? s : "";
}
// Ein Abschnitt als aufklappbares details: Titel, Text, Weg (fett, eigene Zeile, nur wenn es einen gibt) und Wiki-Link.
function hilfeAbschnitt(s, werte, offen) {
  const {titel, weg, text} = HILFE_TEXTE[s], inhalt = hilfeFuellen(text, werte), wegText = hilfeFuellen(weg, werte).trim();
  return `<details class="faq" data-abschnitt="${s}"${s === offen ? " open" : ""}><summary id="hf-${s}">${hilfeFuellen(titel, werte)}</summary><div>`
    + `${inhalt.startsWith("<") ? inhalt : `<p>${inhalt}</p>`}${wegText ? `<p class="hilfe-weg"><b>${wegText}</b></p>` : ""}${hilfeWikiZeile(s)}</div></details>`;
}
// Eine Gruppe als aufklappbares details (Wunsch des Entwicklers 23.11.2026, ab Werk zu): im summary die Überschrift h3 und die Zahl ihrer sichtbaren
// Abschnitte, darunter die Abschnitte. Offen nur, wenn das Ziel der Adresse darin steht.
const hilfeGruppe = ([id, titel, abschnitte], werte, offen) =>
  `<details class="hilfe-gruppe" data-gruppe="${id}"${abschnitte.includes(offen) ? " open" : ""}><summary><h3 id="hg-${id}">${esc(titel)}</h3>`
  + `<span class="hilfe-anzahl"><span aria-hidden="true">· </span>${abschnitte.length}<span class="sr"> ${abschnitte.length === 1 ? "Frage" : "Fragen"}</span></span></summary>`
  + `${abschnitte.map(s => hilfeAbschnitt(s, werte, offen)).join("")}</details>`;
// Nach dem Zeichnen: Suchfeld binden und das Wort wieder anwenden; kam man mit einem Ziel (#/hilfe/<schlüssel>), einmal je Eintrag im Verlauf dorthin
// rollen und den Fokus auf seinen Titel setzen (ein Schritt zurück und wieder vor rollt nicht erneut, gesprungen steht im Eintrag).
function hilfeNachher(ziel) {
  const vorher = window.nachher;
  window.nachher = () => {
    if (vorher) vorher();
    const feld = $("#hilfe-suche");
    if (!feld) return;
    const springen = ziel && !history.state?.gesprungen;
    if (springen) hilfeSuchwort = "";
    feld.value = hilfeSuchwort; feld.oninput = hilfeFiltern; feld.onkeydown = hilfeSuchTaste;
    $("#hilfe-treffer").onclick = hilfeTrefferKlick;
    hilfeFiltern();
    if (!springen) return;
    history.replaceState({...history.state, gesprungen: true}, "");
    hilfeSpringen(ziel);
  };
}
// Öffnet Abschnitt ziel mit seiner Gruppe, rollt hin und setzt den Fokus auf seinen Titel.
function hilfeSpringen(ziel) {
  const d = document.querySelector(`details[data-abschnitt="${ziel}"]`);
  d.parentElement.closest("details.hilfe-gruppe").open = d.open = true;
  d.scrollIntoView({block: "start"});
  d.querySelector("summary").focus({preventScroll: true});
}
// Seite „Hilfe“: Rückweg (nur über „Hilfe zu …“ im Menü oder „Hilfe“ in der Seitenleiste), Wiki-Link, Urheberhinweis, Suchfeld, Gruppen mit ihren Abschnitten (alle zu, nur das Ziel der Adresse mit seiner Gruppe offen), Über diese App.
async function seiteHilfe() {
  const werte = await hilfeWerte(KONFIG), ziel = hilfeAdressZiel(), rueck = hilfeRueckName();
  const gruppen = HILFE_GRUPPEN.map(([id, titel, abschnitte]) => [id, titel, abschnitte.filter(hilfeSichtbar)]).filter(([, , a]) => a.length);
  hilfeNachher(ziel);
  return `<div class="card hilfe">${rueck ? `<div class="knoepfe hilfe-rueck"><button type="button" ${kl("hilfeZurueck")}>‹ Zurück zu ${esc(rueck)}</button></div>` : ""}
    <h2>Hilfe &amp; häufige Fragen</h2><p class="hinweis">${wikiLink("Ausführliche Anleitung mit Bildern im Wiki")}. Bereich antippen zum Aufklappen. ${DEMO?.aktiv ? HILFE_DEMO : "Die Zahlen und Regeln hier folgen deinen Einstellungen."}</p>${HILFE_URHEBER}
    <div class="hilfe-suche">${HILFE_SUCHE}${hilfeTrefferHtml(gruppen.flatMap(([, , a]) => a), werte)}</div><div id="hilfe-liste">${gruppen.map(g => hilfeGruppe(g, werte, ziel)).join("")}<p id="hilfe-leer" class="leer" role="status"></p></div></div>
    <div class="card"><h2>Über diese App</h2>
      <p class="ueber-app"><b>Zeiterfassung</b><br>Version <span class="app-version">${esc(versionText(APP_VERSION) || "–")}</span>${appsLink()}</p>
      <p class="ueber-app">${QUELLTEXT_HINWEIS}</p>
      <div class="ueber-app">${lizenzAbschnitt()}</div></div>`;
}
