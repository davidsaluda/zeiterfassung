"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Buchstabe je Art im Monats-Raster (design.md 3.17), damit kein Tag sich nur über die Farbe unterscheidet; ho und ds: Homeoffice und Büro.
const ART_K = {ho: "H", ds: "B", urlaub: "U", angespart: "U", gleittag: "G", krank: "K", krank_attest: "K", krank_dienst: "KD", elternzeit: "E", freizeit: "F",
  familientag: "FT", sonderurlaub_tag: "S", kind_krank: "KK", dienstbefreiung_tag: "DB"};
const ORT_NAME = {ho: "Homeoffice", ds: "Büro"};
const WT_KURZ = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"];
// ---- Prognose-Text
// Prognose-Kasten des Monats (monat_prognose): „Bei diesem Tempo“ ist immer die Quote von Automatisch, auch wenn eine Zahl von Hand gewählt ist.
// Der Satz folgt der Büro-Zeit, die noch nötig ist (noetig), außer wenn auch Büro an allen Rest-Tagen nicht reicht; status färbt nur den Kasten (Reserve bei der gewählten Annahme).
// Ob Büro an allen Rest-Tagen noch reicht, sagt buero_reicht_nicht (so auch im Jahr, im HO-Spielraum und in der Übersicht). Die letzte Kachel (5 Büro-Tage je Woche)
// taugt dafür nicht: Bei 6 Arbeitstagen deckt sie nicht alle Rest-Tage ab.
function prognoseHtml(p) {
  if (!p) return "";
  const satz = p.buero_reicht_nicht
    ? `Schon jetzt zu viel Homeoffice. Auch mit Büro an allen restlichen Tagen bleibt es über ${KONFIG.ho_grenze} % (dann ${p.varianten.at(-1).quote}).`
    : p.noetig_tage
    ? `Damit es unter ${KONFIG.ho_grenze} % bleibt, brauchst du noch mindestens <b>${p.noetig} Std.</b> Büro (etwa ${tage(p.noetig_tage)}).`
    : `Alle restlichen Tage im Homeoffice wären möglich (dann ${p.varianten[0].quote}).`;
  // Etikett oben, jede Aussage in eigener Zeile (Entscheidung des Entwicklers 24.11.2026: daneben ließ es links Leerraum, „·“ brach mitten im Satz um)
  return `<div class="prognose ${p.status} oben"><span>Prognose</span><div><p>Bei diesem Tempo: <b class="${p.auto_rot ? "rot" : ""}">${p.auto_quote}</b></p><p>${satz}</p></div></div>`;
}

// Jahres-Prognose als Aufklapp-Feld (für den Monat); der Zustand „offen“ bleibt nach dem Neuzeichnen erhalten.
function jahresPrognoseAufklapp(p) {
  if (!p) return "";
  return `<details class="jp-auf"${jpOffen ? " open" : ""}><summary><span class="am-stueck">Jahres-Prognose ${p.jahr}</span><b class="${p.status === "ueber" ? "rot" : ""}">${p.quote_ende}</b></summary>${jahresPrognoseHtml(p)}</details>`;
}
// ---- Monat
async function seiteMonat() {
  const d = zeitAnkommen();
  const [m, verlauf] = await Promise.all([api("GET", `/monat/${jahr}/${monat}`), gleitzeitVerlauf("monat", d)]);   // Verlauf: letzte 3 Monate (Wunsch 25.11.2026)
  // Der Verlauf ist ein eigenes Feld im Raster, nicht Teil der klebenden Kennzahlen-Spalte: mit ihm passte sie bei 1920 × 900 nicht mehr ins Fenster
  const qa = await quoteAmpelLaden(jahr, monat);
  const t = m.text, s = m.summe;
  const heuteIso = zeitHeuteIso();
  let kwAlt = null, woche = [], html = "";
  // Schließt die Wochenzeile im Monat ab: trägt Ist und Soll der Woche ein, nur aus soll_konto_min und saldo_konto_min der Tage (wie die Woche und das Gleitzeit-Konto).
  const wocheZu = () => {
    if (!woche.length) return;
    const summe = feld => woche.reduce((a, z) => a + z[feld], 0);
    const soll = summe("soll_konto_min"), saldoKw = summe("saldo_konto_min"), ist = soll + saldoKw;
    const saldo = soll ? `Soll ${zeitText(soll)} · <span class="saldo ${saldoKlasse(saldoKw)}">${zeitText(saldoKw, true)}</span>` : "";
    html = html.replace("@@KW" + woche[0].datum + "@@", `<span>${ist ? "Ist " + zeitText(ist) : ""}</span><span>${saldo}</span>`);
    woche = [];
  };
  for (const z of m.tage) {
    const kw = isoKw(new Date(+z.datum.slice(0, 4), +z.datum.slice(5, 7) - 1, z.tag));
    if (kw !== kwAlt) { wocheZu(); html += `<div class="kw"><span>KW ${kw}</span>@@KW${z.datum}@@</div>`; kwAlt = kw; }
    woche.push(z);
    html += tagZeileHtml(z, heuteIso, saldoKlasse, false, true);
  }
  wocheZu();
  window.monatDaten = m; window.famAktiv = m.familientage_aktiv;
  window.nachher = () => {
    zeitSpalte(); zeitTagSprung(); monatKlebt(); gzVerlaufEinpassen();
    if (window.scrollHeute) { window.scrollHeute = false; const h = document.querySelector(".tag.heute, .kz.heute"); if (h) h.scrollIntoView({block: "center", behavior: "smooth"}); else window.scrollTo({top: 0, behavior: "smooth"}); }
  };
  const rot = m.rot, q = s.quote;
  const ansicht = speicher.l("ho_monat_ansicht", "kalender");
  const umschalter = segHtml([["kalender", "Raster"], ["liste", "Liste"]], ansicht, {klasse: "segmitte keindruck", label: "Ansicht", klick: "monatAnsicht"});
  const bewertung = monatBewertung(s, rot), pdf = `api/monat/${jahr}/${monat}.pdf`;
  const prognose = mitGrenze() ? prognoseHtml(m.monat_prognose) + jahresPrognoseAufklapp(m.jahr_prognose) : "";
  return `${kopfHtml("monat", `${m.name} ${m.jahr}`, "m-kal", d)}
    <div class="monat-grid"><div class="rechts">${umschalter}<div class="card">${ansicht === "kalender" ? rasterHtml(m, heuteIso) : html}</div></div>
    <div class="links"><div class="card"><h2>Monatsübersicht</h2>${quoteKopfHtml(q, t.quote, rot, `<b>${m.name}</b>${quoteAmpelHtml(qa)}`, `<span>${einOrt() ? "" : `${t.ho}\u00a0HO · ${t.dst}\u00a0Büro<br>`}Ist-Zeit ${t.ist}${auffuellZeile(m)}</span>`,
      mitGrenze() ? `<span class="chip ${rot ? "rot" : ""}">${letztesWortAmStueck(bewertung)}</span>` : "", !einOrt(), m.monat_prognose?.grenze)}</div>${prognose ? `<div class="card monat-prognose">${prognose}</div>` : ""}
    <section class="card monat-zaehler" aria-labelledby="monat-zaehler-t"><div class="karte-kopf"><h2 id="monat-zaehler-t">${MONAT_ZAEHLER}</h2>${linkAn(pdf) ? `<a class="leise pdf" href="${pdf}">Monats-PDF</a>` : ""}</div>${monatZaehlerHtml(s)}
    <div class="knoepfe monat-schnell">${nachweisKnopf(jahr, monat)}<button${md("stempel")} ${kl("stempelBlatt")}>Stempeluhr</button></div></section></div>${verlauf}</div>`;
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
// Bewertung der Quote im Monat (nur aus Feldern des Kerns): genau auf der Grenze „An der …-%-Grenze“ (summe.an_grenze, U10), sonst darüber oder darunter.
function monatBewertung(s, rot) {
  if (s.quote === null) return "Noch keine Zeiten";
  if (s.an_grenze) return `An der ${KONFIG.ho_grenze}-%-Grenze`;
  return `${rot ? "Über" : "Unter"} der ${KONFIG.ho_grenze}-%-Grenze`;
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
  const zellen = m.tage.map(z => {
    const a = rasterArt(z), k = z.ho && z.dst ? "H/B" : ART_K[a] || "", istHeute = z.datum === heuteIso;
    const klasse = ["kz", a ? "t-" + a : (z.frei ? "frei" : ""), istHeute ? "heute" : "", !a && !z.frei && z.datum > heuteIso ? "zukunft" : "", istFeiertag(z) ? "feiertag" : "", alterTagHinweis(z) ? "kein-werktag" : ""].filter(Boolean).join(" ");
    const name = `${z.wt} ${z.tag}. ${MONATE[m.monat - 1]}${istHeute ? ", heute" : ""}${z.frei ? ", frei" : ""}: ${rasterWas(z)}`;
    return `<div class="${klasse}" data-d="${z.datum}"${istFeiertag(z) ? ` title="${esc(z.feiertag)}"` : ""} aria-label="${esc(name)}"><b>${z.tag}</b>${k ? `<small class="art-k" aria-hidden="true">${k}${alterTagHinweis(z) ? ALTER_TAG_ZEICHEN : ""}</small>` : ""}${z.ist_soll_min ? `<small>${zeitText(z.ist_soll_min)}</small>` : ""}</div>`;
  });
  return `<div class="kal"><div class="kk" aria-hidden="true">${WT_KURZ.map(x => `<span>${x}</span>`).join("")}</div><div class="kg">${'<div class="kz leer"></div>'.repeat(vorne)}${zellen.join("")}</div></div>${legendeHtml(m.tage)}`;
}
// Legende des Rasters: nur Arten, die im Monat vorkommen, je mit Punkt, Buchstabe und Namen, dazu Feiertage (P10) und je Grund alte Tage, die nicht zählen; leer ohne alles.
function legendeHtml(tage) {
  const arten = Object.keys(ART_K).filter(a => tage.some(z => rasterArt(z) === a));
  const punkte = arten.map(a => `<span><i class="p ${ORT_NAME[a] ? a : "a-" + a}" aria-hidden="true"></i><b>${ART_K[a]}</b> ${rasterName(a)}</span>`)
    .concat(tage.some(istFeiertag) ? [FEIERTAG_LEGENDE] : [], alterTagLegende(tage));
  return punkte.length ? `<div class="legende">${punkte.join("")}</div>` : "";
}
