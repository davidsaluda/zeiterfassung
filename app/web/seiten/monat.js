"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Buchstabe je Art im Monats-Raster (design.md 3.17), damit kein Tag sich nur über die Farbe unterscheidet; ho und ds: Homeoffice und Büro.
const ART_K = {ho: "H", ds: "B", urlaub: "U", angespart: "U", gleittag: "G", krank: "K", krank_attest: "K", krank_dienst: "KD", elternzeit: "E", freizeit: "F",
  familientag: "FT", sonderurlaub_tag: "S", kind_krank: "KK", dienstbefreiung_tag: "DB"};
const ORT_NAME = {ho: "Homeoffice", ds: "Büro"};
const WT_KURZ = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"];
// ---- Prognose-Text
// Prognose-Kasten des Monats (monat_prognose): „Bei diesem Tempo“ ist immer die Quote von Automatisch, auch wenn eine Zahl von Hand gewählt ist.
// Der Satz folgt der Büro-Zeit, die noch nötig ist (noetig), außer wenn auch Büro an allen Rest-Tagen nicht reicht; status färbt nur den Kasten (Reserve bei der gewählten Annahme),
// nicht ohne Tempo (endeOffen), denn dann käme die Farbe nur aus der Annahme. Farben nach der Ampel des Monats in qa (quoteFarbe, prognoseKlasse).
// Ob Büro an allen Rest-Tagen noch reicht, sagt buero_reicht_nicht (so auch im Jahr, im HO-Spielraum und auf dem Live-Stand). Die letzte Kachel (5 Büro-Tage je Woche)
// taugt dafür nicht: Bei 6 Arbeitstagen deckt sie nicht alle Rest-Tage ab.
function prognoseHtml(p, qa) {
  if (!p) return "";
  const satz = p.buero_reicht_nicht
    ? `Schon jetzt zu viel Homeoffice. Auch mit Büro an allen restlichen Tagen bleibt es über ${KONFIG.ho_grenze} % (dann ${p.varianten.at(-1).quote}).`
    : p.noetig_tage
    ? `Damit es unter ${KONFIG.ho_grenze} % bleibt, brauchst du noch mindestens <b>${p.noetig} Std.</b> Büro (etwa ${tage(p.noetig_tage)}).`
    : `Alle restlichen Tage im Homeoffice wären möglich (dann ${p.varianten[0].quote}).`;
  // Etikett oben, jede Aussage in eigener Zeile (Entscheidung des Entwicklers 24.11.2026: daneben ließ es links Leerraum, „·“ brach mitten im Satz um)
  return `<div class="prognose ${esc(prognoseKlasse(p, qa, "monat"))} oben"><span>Prognose</span><div><p>Bei diesem Tempo: <b class="${esc(quoteFarbe(qa, "monat", !p.ohne_daten && p.auto_rot))}">${esc(tempoQuote(p))}</b></p><p>${satz}</p></div></div>`;
}

// Jahres-Prognose als Aufklapp-Feld (für den Monat), Farbe nach der Ampel des Jahres in qa; der Zustand „offen“ bleibt nach dem Neuzeichnen erhalten.
function jahresPrognoseAufklapp(p, qa) {
  if (!p) return "";
  return `<details class="jp-auf"${jpOffen ? " open" : ""}><summary><span class="am-stueck">Jahres-Prognose ${p.jahr}</span><b class="${esc(quoteFarbe(qa, "jahr", !endeOffen(p) && p.status === "ueber"))}">${esc(endeQuote(p))}</b></summary>${jahresPrognoseHtml(p, qa)}</details>`;
}
// ---- Monat
async function seiteMonat() {
  const d = zeitAnkommen(), mein = zeigenZaehler;                    // eine überholte Anforderung meldet nichts live (quoteLiveSetzen)
  const [m, verlauf, qa] = await Promise.all([api("GET", `/monat/${jahr}/${monat}`), gleitzeitVerlauf("monat", d), quoteAmpelLaden(jahr, monat)]);   // Verlauf: letzte 3 Monate (Wunsch 25.11.2026)
  // Der Verlauf ist ein eigenes Feld im Raster, nicht Teil der klebenden Kennzahlen-Spalte: mit ihm passte sie bei 1920 × 900 nicht mehr ins Fenster
  const heuteIso = zeitHeuteIso(), heuteZ = m.tage.find(z => z.datum === heuteIso);
  const ansicht = speicher.l("ho_monat_ansicht", "kalender");
  // Laufender Monat (E3b): unter der Zeile von heute die Zeile „läuft“ wie auf der Woche (tagLaufend); Summen, Zelle von heute und Wochenzeile über quoteLiveZeichnen
  tagLiveStand = heuteZ ? {t: heuteZ, titel: "Heute"} : null;
  const live = (q, ganz = true) => monatLive(m, q, heuteIso, ansicht, ganz);
  const {ml, liste, raster, kopf, prognose} = live(qa);
  window.monatDaten = m; window.famAktiv = m.familientage_aktiv;
  window.nachher = () => {
    zeitSpalte(); zeitTagSprung(); monatKlebt(); gzVerlaufEinpassen(); tagLaufend();
    // Takt erst nach dem Einsetzen der Seite, sonst schriebe er noch ins alte DOM; im Takt ohne Raster und Liste
    if (heuteZ && mein === zeigenZaehler) quoteLiveSetzen(jahr, monat, qa, q => monatLiveTeile(live(q, false), m, heuteZ));
    if (window.scrollHeute) { window.scrollHeute = false; const h = document.querySelector(".tag.heute, .kz.heute"); if (h) h.scrollIntoView({block: "center", behavior: "smooth"}); else window.scrollTo({top: 0, behavior: "smooth"}); }
  };
  const umschalter = segHtml([["kalender", "Raster"], ["liste", "Liste"]], ansicht, {klasse: "segmitte keindruck", label: "Ansicht", klick: "monatAnsicht"});
  const pdf = `api/monat/${jahr}/${monat}.pdf`, vor = m.vor_erfassung_ab;
  // Monat ganz vor dem Erfassungsbeginn (Entscheidung des Entwicklers 16.12.2026): Satz oben, die Tage bleiben zum Nachtragen, Kennzahlen voller Nullen fehlen
  return `${kopfHtml("monat", esc(`${m.name} ${m.jahr}`), "m-kal", d)}${vor ? `<div class="card">${vorErfassungHtml(vor)}</div>` : ""}
    <div class="monat-grid${vor ? " vor-erfassung" : ""}"><div class="rechts">${umschalter}<div class="card">${ansicht === "kalender" ? raster : liste}</div></div>${vor ? "" : `
    <div class="links"><div class="card"><h2>Monatsübersicht</h2>${kopf}</div>${monatPrognoseKarte(prognose)}
    <section class="card monat-zaehler" aria-labelledby="monat-zaehler-t"><div class="karte-kopf"><h2 id="monat-zaehler-t">${MONAT_ZAEHLER}</h2>${linkAn(pdf) ? `<a class="leise pdf keindruck" href="${pdf}">Monatsübersicht als PDF</a>` : ""}</div>${monatZaehlerHtml(ml.summe)}
    <div class="knoepfe monat-schnell">${nachweisKnopf(jahr, monat)}<button${md("stempel")} ${kl("stempelBlatt")}>Stempeluhr</button></div></section></div>${verlauf}`}</div>`;
}
// Monat m mit den Live-Werten (Auftrag 14.12.2026, E3b) und daraus gezeichnet: ml (Summen, quoteLiveSumme), mit ganz Raster („kalender“) oder Liste
// (jede andere ansicht), Kopf der Monatsübersicht und Prognosen. Quote, HO, Büro und Prognosen kommen aus den Karten des Dienstes (qa.karte, qa.jahr.karte), die laufenden Minuten
// (laufendeMinuten, Konto: laufendesKonto) nur heute (heuteIso), nicht vor „ab“; ohne Uhr und ohne Karte genau wie gebucht.
function monatLive(m, qa, heuteIso, ansicht, ganz) {
  const heuteZ = m.tage.find(z => z.datum === heuteIso), zaehlt = !!heuteZ && !heuteZ.vor_beginn, plus = zaehlt ? laufendeMinuten() : 0, ml = quoteLiveSumme(m, qa?.karte, plus);
  const tage = m.tage.map(z => z === heuteZ ? tagMitLaufend(z, plus) : z);
  const mp = qa?.karte ? qa.karte.monat_prognose : m.monat_prognose, jp = qa?.jahr?.karte ? qa.jahr.karte.jahr_prognose : m.jahr_prognose;   // null: keine Prognose mehr
  return {ml, heute: heuteZ && tagMitLaufend(heuteZ, plus), kontoPlus: zaehlt ? laufendesKonto() : 0, kopf: monatKopfHtml(ml, qa),
    prognose: mitGrenze() ? prognoseHtml(mp, qa) + jahresPrognoseAufklapp(jp, qa) : "",
    raster: ganz && ansicht === "kalender" ? rasterHtml({...m, tage}, heuteIso) : "", liste: ganz && ansicht !== "kalender" ? monatListeHtml(m.tage, heuteIso, zaehlt ? laufendesKonto() : 0) : ""};
}
// Teile des laufenden Monats m für den Takt (quoteLiveSetzen) aus monatLive: Kopf, Prognosen, Zähler, Zelle von heute (heuteZ) im Raster und Wochenzeile
// von heute in der Liste.
function monatLiveTeile(l, m, heuteZ) {
  return {kopf: ["#inhalt .monat-grid .links .hero", l.kopf, true], prognose: ["#inhalt .monat-prognose", monatPrognoseKarte(l.prognose), true], zaehler: ["#inhalt .monat-zaehler .zaehler", monatZaehlerHtml(l.ml.summe), true],
    zelle: ["#inhalt .kz.heute", rasterZelle(l.heute, m, heuteZ.datum), true], kw: ["#inhalt .kw.kw-heute", kwInhalt(kwTage(m.tage, heuteZ), l.kontoPlus)]};
}
// Karte der Prognosen p; ohne Prognose verborgen statt weggelassen, damit der Takt sie samt Hülle ein- und ausblenden kann (monatLiveTeile).
const monatPrognoseKarte = p => `<div class="card monat-prognose"${p ? "" : " hidden"}>${p}</div>`;
// Kopf der Monatsübersicht (Monat m, Antwort der Ampel qa): Ring, Name mit Ampel, HO und Büro, Ist-Zeit mit Auffüllung und die Bewertung der Quote.
// Ring und Chip in der Farbe der Ampel (quoteFarbe); bei gelber Ampel ist der Chip gelb und sagt, wo die Quote gerade steht (ohne Quote bleibt er neutral).
function monatKopfHtml(m, qa) {
  const t = m.text, s = m.summe, rot = m.rot, gelb = s.quote !== null && quoteFarbe(qa, "monat", true) === "gelb";
  return quoteKopfHtml(s.quote, t.quote, quoteFarbe(qa, "monat", rot) === "rot", `<b>${esc(m.name)}</b>${quoteAmpelHtml(qa)}`, `<span>${einOrt() ? "" : `${esc(t.ho)}\u00a0HO · ${esc(t.dst)}\u00a0Büro<br>`}Ist-Zeit ${esc(t.ist)}${auffuellZeile(m)}</span>`,
    mitGrenze() ? `<span class="chip ${esc(gelb ? "gelb" : quoteFarbe(qa, "monat", rot))}">${letztesWortAmStueck(monatBewertung(s, rot, gelb))}</span>` : "", !einOrt(), m.monat_prognose?.grenze);
}
// Kalenderwoche eines Tags z (ISO), aus seinem Datum.
const kwVon = z => isoKw(new Date(+z.datum.slice(0, 4), +z.datum.slice(5, 7) - 1, z.tag));
// Tage aus tage, die in derselben Kalenderwoche liegen wie z.
const kwTage = (tage, z) => tage.filter(x => kwVon(x) === kwVon(z));
// Wochenzeile im Monat: KW, Ist und Soll der Woche nur aus soll_konto_min und saldo_konto_min der Tage (wie die Woche und das Gleitzeit-Konto); plus: Minuten,
// um die „Gehen“ jetzt das Konto ändert (laufendesKonto), zählen in Ist und Saldo mit.
function kwInhalt(woche, plus = 0) {
  const summe = feld => woche.reduce((a, z) => a + z[feld], 0);
  const soll = summe("soll_konto_min"), saldoKw = summe("saldo_konto_min") + plus, ist = soll + saldoKw;
  const saldo = soll ? `Soll ${zeitText(soll)} · <span class="saldo ${saldoKlasse(saldoKw)}">${zeitText(saldoKw, true)}</span>` : "";
  return `<span>KW ${kwVon(woche[0])}</span><span>${ist ? "Ist " + zeitText(ist) : ""}</span><span>${saldo}</span>`;
}
// Liste des Monats: je Kalenderwoche die Wochenzeile (die von heute mit Klasse kw-heute und den Minuten kontoPlus), darunter die Tageszeilen; unter heute
// der Platz der Zeile „läuft“ (#tag-laufend, tagLaufend).
function monatListeHtml(tage, heuteIso, kontoPlus) {
  const wochen = [];
  for (const z of tage) { if (!wochen.length || kwVon(wochen.at(-1)[0]) !== kwVon(z)) wochen.push([]); wochen.at(-1).push(z); }
  return wochen.map(w => { const hier = w.some(z => z.datum === heuteIso);
    return `<div class="kw${hier ? " kw-heute" : ""}">${kwInhalt(w, hier ? kontoPlus : 0)}</div>` + w.map(z => tagZeileHtml(z, heuteIso, saldoKlasse, false, true) + (z.datum === heuteIso ? '<div id="tag-laufend"></div>' : "")).join(""); }).join("");
}
const MONAT_ZAEHLER = "Im Monat";
// Karte der Zähler (Plan 09.12.2026, D5): schlichte Reihen statt sechs Kacheln; Krank und Gleittage nur mit ihrem Modul. Abgeschaltete Reihen
// fehlen ganz statt per CSS versteckt: sonst wäre :last-child die versteckte Reihe, und die letzte sichtbare behielte ihren Trennstrich.
function monatZaehlerHtml(s) {
  const reihe = (name, wert, modul = "") => modul && !modulAn(modul) ? "" : wertZeile(name, wert, "", "zeile");
  return `<div class="zaehler">${einOrt() ? "" : reihe("Tage Homeoffice", s.ho_tage) + reihe("Tage Büro", s.dst_tage)}${reihe("Arbeitstage (Soll)", s.soll_tage)}${reihe("Erholungsurlaub", s.urlaub)}${reihe("Krank", s.krank, "krank")}${reihe("Gleittage", s.gleittage, "gleittage")}</div>`;
}
// Knopf „Monatsnachweis“ desselben Monats (Usability 09.12.2026, U2: der Nachweis lag nur hinter Menü › Auswertung); fehlt, wenn die Seite abgeschaltet ist.
const nachweisKnopf = (j, m) => navWeg("monatsnachweis") ? "" : `<a class="btn nachweis" href="#/monatsnachweis/${+j}/${+m}">Monatsnachweis</a>`;
// Letztes Wort am Stück: „80-%-Grenze“ brach sonst am Bindestrich um (375 px, große Schrift).
const letztesWortAmStueck = s => s.replace(/ (\S+)$/, ' <span class="am-stueck">$1</span>');
// Bewertung der Quote im Monat (nur aus Feldern des Kerns): genau auf der Grenze „An der …-%-Grenze“ (summe.an_grenze, U10), sonst darüber oder darunter;
// bei gelber Ampel (gelb) „Gerade über/unter …“: der Stand jetzt, das Monatsende sagt die Ampel.
function monatBewertung(s, rot, gelb = false) {
  if (s.quote === null) return "Noch keine Zeiten";
  if (s.an_grenze) return `An der ${KONFIG.ho_grenze}-%-Grenze`;
  return `${gelb ? (rot ? "Gerade über" : "Gerade unter") : rot ? "Über" : "Unter"} der ${KONFIG.ho_grenze}-%-Grenze`;
}
// Wechselt im Monat zwischen Raster und Liste (gespeichert als „kalender“ bzw. „liste“).
function monatAnsicht(a) { speicher.s("ho_monat_ansicht", a); zeigen(); }
// Art, nach der ein Tag im Raster gefärbt wird: mit Büro-Zeit als Büro (auch mit Homeoffice dazu, Zählregel), sonst Homeoffice, sonst seine Art.
const rasterArt = z => z.dst ? "ds" : z.ho ? "ho" : ART_K[z.art] ? z.art : z.befreit_min > 0 ? "dienstbefreiung_tag" : "";   // nur Stunden Dienstbefreiung: wie der ganze Tag (DB)
// Feiertag oder eigener freier Tag (P10): freier Tag mit Namen; der Faschingsdienstag mit Soll hat nur einen Hinweis und zählt nicht.
const istFeiertag = z => !!z.feiertag && z.frei;
// Alter Tag, der nicht zählt (jede Art ohne Stunden laut alterTagHinweis): Zeichen hinter dem Buchstaben der Art
// und durchgezogener Rand, nie nur Farbe; die Legende nennt je vorkommendem Grund einmal, warum.
const FEIERTAG_LEGENDE = '<span><i class="p feiertag" aria-hidden="true"></i>Feiertag oder freier Tag</span>';
// Name einer Raster-Art für Legende und Screenreader („Homeoffice“, „Büro“ oder der Name der Art).
const rasterName = a => ORT_NAME[a] || ARTEN[a];
// Was an einem Tag eingetragen ist, als Satz für den Screenreader (der Tag ist ein Knopf mit diesem Namen).
const rasterWas = z => [z.ho ? "Homeoffice " + z.ho : "", z.dst ? "Büro " + z.dst : "", z.art ? ARTEN[z.art] || z.art : "", z.befreit_eingetragen ? [BEFREIT_NAME, z.befreit].filter(Boolean).join(" ") : "",   // gespeichert, gezählt mit Stunden
  z.feiertag ? "Feiertag " + z.feiertag : "", alterTagHinweis(z)].filter(Boolean).join(", ") || "kein Eintrag";
// Monat als Raster (M1, design.md 3.17): je Tag ein Knopf (data-d) mit Tönung der Art (t-<art>), Buchstabe und Stunden mit Auffüllung.
function rasterHtml(m, heuteIso) {
  const vorne = (new Date(m.jahr, m.monat - 1, 1).getDay() + 6) % 7;
  return `<div class="kal"><div class="kk" aria-hidden="true">${WT_KURZ.map(x => `<span>${x}</span>`).join("")}</div><div class="kg">${'<div class="kz leer"></div>'.repeat(vorne)}${m.tage.map(z => rasterZelle(z, m, heuteIso)).join("")}</div></div>${legendeHtml(m.tage)}`;
}
// Eine Zelle des Rasters (Tag z des Monats m): Tönung der Art, Buchstabe, Stunden mit Auffüllung; Name für den Screenreader.
function rasterZelle(z, m, heuteIso) {
  const a = rasterArt(z), k = z.ho && z.dst ? "H/B" : ART_K[a] || "", istHeute = z.datum === heuteIso;
  const klasse = ["kz", a ? "t-" + a : (z.frei ? "frei" : ""), istHeute ? "heute" : "", !a && !z.frei && z.datum > heuteIso ? "zukunft" : "", istFeiertag(z) ? "feiertag" : "", alterTagHinweis(z) ? "kein-werktag" : ""].filter(Boolean).join(" ");
  const name = `${z.wt} ${z.tag}. ${MONATE[m.monat - 1]}${istHeute ? ", heute" : ""}${z.frei ? ", frei" : ""}: ${rasterWas(z)}`;
  return `<div class="${klasse}" data-d="${z.datum}"${istFeiertag(z) ? ` title="${esc(z.feiertag)}"` : ""} aria-label="${esc(name)}"><b>${z.tag}</b>${k ? `<small class="art-k" aria-hidden="true">${k}${alterTagHinweis(z) ? ALTER_TAG_ZEICHEN : ""}</small>` : ""}${z.ist_soll_min ? `<small>${zeitText(z.ist_soll_min)}</small>` : ""}</div>`;
}
// Legende des Rasters: nur Arten, die im Monat vorkommen, je mit Punkt, Buchstabe und Namen, dazu Feiertage (P10) und je Grund alte Tage, die nicht zählen; leer ohne alles.
function legendeHtml(tage) {
  const arten = Object.keys(ART_K).filter(a => tage.some(z => rasterArt(z) === a));
  const punkte = arten.map(a => `<span><i class="p ${ORT_NAME[a] ? a : "a-" + a}" aria-hidden="true"></i><b>${ART_K[a]}</b> ${rasterName(a)}</span>`)
    .concat(tage.some(istFeiertag) ? [FEIERTAG_LEGENDE] : [], alterTagLegende(tage));
  return punkte.length ? `<div class="legende">${punkte.join("")}</div>` : "";
}
