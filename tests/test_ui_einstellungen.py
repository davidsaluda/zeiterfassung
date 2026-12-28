# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Einstellungen als Liste mit fünf Unterseiten (Runde 2.5, aufbau.md 7 und 11, oberflaeche-uebergaben.md 7.1 bis 7.12).

Prüft den Quelltext der Oberfläche (wie test_webapp.py) und die Zustände der Design-Prüfung. Ersetzt die übersprungene Klasse
EinstellungenZumAufklappen aus test_webapp.py (Plan „einklappbar“ ist gestrichen)."""
import json
import os
import re
import shutil
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import block, lesen  # noqa: E402
from test_ui_abwesenheit import node  # noqa: E402

from daten import konfig  # noqa: E402

ZUSTAENDE = os.path.join(HIER, "..", "werkzeuge", "pruefen", "zustaende", "einstellungen.mjs")
UNTERSEITEN = [["arbeitszeit", "Arbeitszeit und Regeln"], ["person", "Person und Startwerte"], ["aussehen", "Aussehen"],
               ["module", "Module und Profile"], ["geraete", "Geräte und Anmeldung"], ["ueber", "Über die App"]]   # „Über die App“: Debugging 29.11.2026
FUNKTIONEN = {"arbeitszeit": "einstArbeitszeit", "person": "einstPerson", "aussehen": "einstAussehen", "module": "einstModule", "geraete": "einstGeraete", "ueber": "einstUeber"}


def datei(unter: str = "") -> str:
    """Quelltext von seiten/einstellungen.js bzw. seiten/einstellungen_<unter>.js."""
    return lesen(f"seiten/einstellungen{'_' + unter if unter else ''}.js")


def funktion(js: str, name: str) -> str:
    """Rumpf einer (auch asynchronen) Funktion bis zur schließenden Klammer in Spalte 0."""
    for kopf in (f"async function {name}(", f"function {name}("):
        if kopf in js:
            return block(js, kopf)
    raise AssertionError(f"Funktion {name} fehlt")


def zustaende() -> str:
    """Zustände der Seite einstellungen (Design-Prüfung)."""
    with open(ZUSTAENDE, encoding="utf-8") as f:
        return f.read()


class EinstellungenUnterseiten(unittest.TestCase):
    """aufbau.md 7: ohne Unterseite eine Liste, sonst eine von fünf Unterseiten, jede mit ihren Karten und nur ihren Daten."""

    def setUp(self):
        """Liest app.js und die Funktion seiteEinstellungen."""
        self.js = lesen("app.js")
        self.seite = funktion(datei(), "seiteEinstellungen")

    def test_fuenf_unterseiten_mit_daves_namen(self):
        bereiche = lesen("bausteine/bereiche.js")
        self.assertEqual(json.loads(re.sub(r"(\w+):", r'"\1":', bereiche.split("const UNTERSEITEN = ")[1].split(";")[0]))["einstellungen"], UNTERSEITEN)
        self.assertNotIn("const EINST_SEITEN", datei())                       # Namen und Reihenfolge nur in UNTERSEITEN (bausteine/bereiche.js)
        self.assertIn("UNTERSEITEN.einstellungen.map(zeile)", funktion(datei(), "einstListe"))
        for unter, name in FUNKTIONEN.items():
            self.assertIn(f"async function {name}(", datei(unter), unter)          # Festlegung B7: je Unterseite eine eigene Datei

    def test_ohne_unterseite_liste_unbekannte_leitet_weiter(self):
        self.assertIn("hashTeile()[1]", self.seite)
        self.assertIn('history.replaceState(history.state, "", "#/einstellungen")', self.seite)
        self.assertIn("einstListe()", self.seite)
        liste = funktion(datei(), "einstListe")
        self.assertIn('class="card liste einst-liste"', liste)
        self.assertIn('href="#/einstellungen/${k}"', liste)                    # ganze Zeile ist ein Link: Tab und Enter ohne eigenes Skript
        self.assertIn("›", liste)

    def test_tastatur_zeilen_sind_links(self):
        liste = funktion(datei(), "einstListe")
        self.assertNotIn("data-klick", liste)                                  # kein div mit Klick: der Link ist von selbst fokussierbar
        css = lesen("seiten/einstellungen.css")
        self.assertRegex(css, r"\.einst-liste a\{[^}]*min-height:44px")

    def test_karten_am_neuen_ort(self):
        orte = {"arbeitszeit": ["regelnKarte(", "abschnitteKarte(", "feiertageKarte("],
                "person": ["startwerteKarte(", "nachweisKopfKarte(", "kontenKarten("],
                "aussehen": ['id="aussehen"', "seiteDarstellung()", "browserWahlHtml(false)", "zeitformatKarte("],
                "module": ["moduleKarte(", "profilKarte(", "werkKarte("],
                "geraete": ["personKarte()", "await geraeteKarte()", "await adminKarte()"],
                "ueber": ["updateKarte(", "fehlerKarte("]}                     # U11 (09.12.2026): „Neue Version“ unter „Über die App“
        for unter, karten in orte.items():
            f = funktion(datei(unter), FUNKTIONEN[unter])
            for k in karten:
                self.assertIn(k, f, (unter, k))
        self.assertLess(funktion(datei("module"), "einstModule").index("moduleKarte("), funktion(datei("module"), "einstModule").index("werkKarte("))   # A9: ganz unten
        self.assertNotIn("updateKarte", datei("geraete"))                     # U11: keine Spur mehr unter „Geräte und Anmeldung“

    def test_jede_unterseite_laedt_nur_ihre_daten(self):
        aussehen = funktion(datei("aussehen"), "einstAussehen")
        self.assertIn('api("GET", "/konfig")', aussehen)
        for fremd in ("/abschnitte", "/profile", "/gleitzeit", "/startwerte"):
            self.assertNotIn(fremd, aussehen, fremd)
        self.assertNotIn("/gleitzeit", funktion(datei("module"), "einstModule"))
        self.assertNotIn("/abschnitte", funktion(datei("person"), "einstPerson"))
        self.assertNotIn("api(", funktion(datei(), "einstListe"))              # die Liste lädt nichts (Demo steht schon in DEMO)

    def test_regeln_in_gruppen_kind_krank_offen(self):
        """U7 (Plan 09.12.2026): Die Felder der Karte „Regeln“ stehen in eingeklappten Gruppen (vorher offen, nicht aufklappbar); die Karten
        Dienstverhältnis und Kind krank bleiben offen."""
        az = datei("arbeitszeit")
        self.assertIn('<details class="einst-gruppe"', az)
        self.assertIn("r-gt", funktion(az, "urlaubGruppe"))
        self.assertIn("r-ft", funktion(az, "urlaubGruppe"))
        self.assertIn("r-fa", funktion(az, "arbeitszeitGruppe"))
        regeln = funktion(az, "regelnKarte")
        for feld in ("kk-max", "kk-dienst"):                                     # Kind krank
            self.assertIn(feld, regeln, feld)
        self.assertEqual(az.count("<details"), 1)                                # nur die Gruppen, keine weitere Aufklappung

    def test_demo_karte_nur_wenn_angeboten(self):
        self.assertIn("const demoAngeboten = d => !!d && (d.aktiv || d.angebot);", datei())
        self.assertIn("demoAngeboten(DEMO)", funktion(datei(), "einstListe"))
        self.assertNotIn("Demo-Modus", funktion(self.js, "seiteDarstellung"))
        self.assertIn("Demo beenden", funktion(datei(), "demoKarte"))

    def test_zurueck_fuehrt_zur_liste(self):
        """Kopfpfeil auf einer Unterseite: immer zur Liste (von dort als Schritt zurück, sonst ohne neuen Verlaufseintrag), sonst zurück oder zur Übersicht."""
        anlauf = lesen("anlauf.js")
        self.assertEqual(anlauf.count('$("#zurueck").onclick'), 1)
        self.assertIn('zeigen.vorige === "#/" + eltern ? history.back() : location.replace("#/" + eltern)', anlauf)
        self.assertIn('const elternSeite = (seite, unter) => unterseiteName(seite, unter) ? seite : "";', lesen("bausteine/bereiche.js"))
        self.assertIn('$("#zurueck").setAttribute("aria-label", zurueckName(eltern));', lesen("grundlage.js"))

    def test_keine_linkkarte_mehr(self):
        for unter in ("",) + tuple(FUNKTIONEN):
            self.assertNotIn('href="#/export"', datei(unter), unter)
            self.assertNotIn('href="#/sicherung"', datei(unter), unter)

    def test_design_zustaende_je_unterseite(self):
        mjs = zustaende()
        for name in ("einstellungen/arbeitszeit", "einstellungen/person", "einstellungen/module", "einstellungen/geraete",
                     "leer/einstellungen-arbeitszeit", "leer/einstellungen-module", "leer/einstellungen-demo", "leer/einstellungen-mit-sync",
                     "einstellungen/demo-beenden", "einstellungen/abschnitt-teilzeit-stunden", "einstellungen/abschnitt-stunden-teilweise",
                     "einstellungen/abschnitt-weg1", "einstellungen/feiertage", "einstellungen/feiertag-fehler", "einstellungen/regeln-kind-krank-limit",
                     "einstellungen/regeln-gleitzeit-grenzen", "einstellungen/regeln-gleitzeit-grenzen-fehler", "einstellungen/startwerte",
                     "einstellungen/startwerte-fehler", "einstellungen/startwerte-01-01", "einstellungen/person-nachweis-kopf",
                     "einstellungen/person-nachweis-kopf-fehler", "einstellungen/geraete-update-an", "einstellungen/geraete-update-aus",
                     "leer/einstellungen-admin-code", "einstellungen/aussehen-zurueck", "einstellungen/geraete-eigenes"):
            self.assertIn(f'["{name}"', mjs, name)
        for name, seite in (("leer/einstellungen-person", "einstellungen/geraete"), ("leer/einstellungen-geraete-leer", "einstellungen/geraete"),
                            ("leer/einstellungen-admin", "einstellungen/geraete"), ("leer/einstellungen-admin-code", "einstellungen/geraete"),
                            ("leer/einstellungen-profil-aus", "einstellungen/module")):
            self.assertIn(f'["{name}", "{seite}"', mjs, name)
        self.assertNotIn("export const", mjs.replace("export const LEER_PERSON", "").replace("export const LEER_ADMIN", "").replace("export const DEMO_AUSSEHEN", "")
                         .replace("export const DEMO_GERAETE_2911", "").replace("export const DEMO_TEXTE2_2911", ""))   # pruef_design.mjs kennt nur diese fünf (DEMO_GERAETE_2911: Auftrag 29.11.2026, DEMO_TEXTE2_2911: Debugging 29.11.2026)


class EinstellungenArbeitszeit(unittest.TestCase):
    """Arbeitszeit und Regeln: Zeitleiste der Abschnitte mit Stunden je Tag (M4, R4), eigene Feiertage (R4b), Kind krank (N5), Gleitzeit-Grenzen."""

    def setUp(self):
        """Liest die Seite Arbeitszeit."""
        self.az = datei("arbeitszeit")

    def test_abschnitte_als_zeitleiste(self):
        k = funktion(self.az, "abschnitteKarte")
        self.assertIn("a.von.localeCompare(b.von)", k)
        self.assertIn("Sollzeit pro Woche: ${x.wochensoll} Std.", k)
        self.assertIn("Neuer Abschnitt ab", k)
        self.assertIn("verteilt auf die Arbeitstage der Regeln", self.az)
        self.assertNotIn("<svg", k)                                             # kein Diagramm

    def test_teilzeit_mit_stunden_je_tag(self):
        self.assertIn('const TEILZEIT_ARTEN = ["teilzeit", "elternteilzeit", "altersteilzeit", "pflegezeit"];', self.az)
        b = funktion(self.az, "abschnittBearbeiten")
        self.assertIn("Stunden je Tag", b)
        self.assertIn("stunden_je_tag", b)
        self.assertIn("wochenstundenNurAnzeige", self.az)                        # Weg 3: Wochenstunden nur Anzeige

    def test_eingabefehler_bewahren_eingaben(self):
        for name in ("abschnittSpeichern", "feiertagAnlegen", "kindKrankSpeichern", "regelnSpeichern"):
            f = funktion(self.az, name)
            fang = f.split("catch")[-1]
            self.assertRegex(fang, r"meldung\(|formFehler\(", name)                      # Fehlerkasten (formFehler: am Feld markiert)
            self.assertNotIn("zeigen()", fang, name)                              # kein Neuzeichnen: die Eingaben bleiben stehen

    def test_feiertage_karte(self):
        k = funktion(self.az, "feiertageKarte")
        self.assertIn("esc(f.name)", funktion(self.az, "feiertagZeile"))       # Namen kommen vom Server und aus Eingaben
        for q in ("gesetzlich", "jaehrlich", "einmalig", "abgewaehlt"):
            self.assertIn(q, self.az, q)
        self.assertIn('maxlength="40"', k)
        self.assertIn("Am ${de(datum).slice(0, 6)} ist schon ein Feiertag (${", self.az)
        self.assertIn('"ab_datum_folgend"', funktion(self.az, "feiertageRegelSetzen"))

    def test_put_urlaub_verliert_nichts(self):
        f = funktion(self.az, "einmaligSetzen")
        self.assertIn('api("PUT", "/urlaub", {jahr: u.jahr, eigene_frei: liste})', f)             # ohne Anspruch: der Server behält den gespeicherten
        anlegen = funktion(self.az, "feiertagAnlegen")
        self.assertIn("...u.eigene_frei", anlegen)                              # volle Liste: die vorhandenen Tage behalten Datum und Namen

    def test_kind_krank_nach_gesetz_und_jahr(self):
        namen = json.loads(lesen("grundlage.js").split("const KIND_KRANK_DIENSTE = ")[1].split(";")[0])
        self.assertEqual(namen, konfig.KIND_KRANK_DIENSTE)                       # Namen wie im Server, keine Zahlen in der Oberfläche (N5)
        f = funktion(self.az, "kindKrankSpeichern")
        self.assertIn('modus: "ab_datum_folgend"', f)
        self.assertIn("-01-01`", f)
        self.assertIn("kind_krank_dienst", f)
        self.assertIn('stepper("kk-max", u.kind_krank_max, 1, 0, ', funktion(self.az, "regelnKarte"))   # geltende Vorgabe des Jahres, nicht der zurückgesetzte Wert
        self.assertIn("w === u.kind_krank_dienst", funktion(self.az, "regelnKarte"))   # Wahl des gewählten Jahres, nicht die von heute (KONFIG)

    def test_dienstverhaeltnis_eigene_wahl(self):
        """Prüfbefund 2 (23.11.2026): eigene Wahl außerhalb der Karte Kind krank (auch ohne das Modul), Wert des gewählten Jahres, gilt ab 1.1."""
        namen = json.loads(lesen("grundlage.js").split("const DIENSTVERHAELTNISSE = ")[1].split(";")[0])
        self.assertEqual(namen, konfig.DIENSTVERHAELTNISSE)
        r = funktion(self.az, "regelnKarte")
        self.assertIn("w === u.dienstverhaeltnis", r)
        self.assertLess(r.index('id="dv-wahl"'), r.index('md("kind_krank")'))      # nicht in der Karte, die das Modul Kind krank ausblendet
        self.assertIn('<label for="kk-dienst">Vorgabe</label>', r)                   # nicht zweimal „Dienstverhältnis“
        f = funktion(self.az, "dienstverhaeltnisSpeichern")
        self.assertIn('modus: "ab_datum_folgend"', f)
        self.assertIn("-01-01`", f)
        self.assertIn("dienstWerte()", f)

    def test_eigene_frist_felder(self):
        """Eigene Frist (23.11.2026): Tag und Ansparen nur bei „eigen“ sichtbar, Werte des gewählten Jahres, gespeichert nur bei „eigen“."""
        r = funktion(self.az, "regelnKarte")
        self.assertIn('id="dv-eigen"${u.dienstverhaeltnis === "eigen" ? "" :', r)
        self.assertIn("kappungTag(u.resturlaub_frist)", r)
        self.assertIn('u.resturlaub_ansparen ? " checked"', r)
        self.assertIn('md("angespart")', r[r.index('id="dv-eigen"'):])
        self.assertIn('data-wechsel="dienstEigenWahl"', r)
        self.assertIn("dienstEigenWahl,", lesen("anlauf.js"))
        w = funktion(self.az, "dienstWerte")
        self.assertIn('d === "eigen" ?', w)
        self.assertIn('resturlaub_frist: kappungStichtag($("#dv-frist").value)', w)
        self.assertIn('resturlaub_ansparen: $("#dv-ansparen").checked', w)
        self.assertIn("dienstverhaeltnis: d", w)
        self.assertIn("<b>Eigene Frist</b>", lesen("seiten/hilfe.js"))

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_stichtag_nur_tt_mm(self):
        """Stichtag und Frist werden als TT.MM. gelesen; anderes (auch MM-TT wie „05-03“, sonst still der 03.05.) geht leer an den Server,
        der es abweist (Befund der Prüfung 23.11.2026)."""
        for eingabe, erwartet in (("31.03.", "03-31"), (" 1.7 ", "07-01"), ("05-03", ""), ("03-31", ""), ("x", ""), ("", "")):
            with self.subTest(eingabe=eingabe):
                self.assertEqual(node("seiten/einstellungen_arbeitszeit.js", f"kappungStichtag({json.dumps(eingabe)})"), erwartet)

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_abschnittszeile_ohne_leeres_ende(self):
        """Ohne Arbeitstage und ohne Stunden je Tag endet die Zeile nicht mit „ · “ (Altfehler, Debugging 29.11.2026)."""
        x = {"id": 1, "von": "2026-01-01", "bis": "2026-12-31", "art": "teilzeit", "wochensoll": 20, "weg": 3, "arbeitstage": "", "stunden_je_tag": {}}
        html = node("seiten/einstellungen_arbeitszeit.js", f"abschnitteKarte([{json.dumps(x)}])", konfig={"wochenstunden": 40, "arbeitstage": "Mo,Di"})
        self.assertIn("Sollzeit pro Woche: 20 Std.</small>", html)

    def test_auswahltexte_passen_ins_schmale_feld(self):
        """Design-Prüfung 22.11.2026 („Auswahlfeld zu schmal“): „Beamte in Bayern (§ 10 Abs. 3 UrlMV)“ passte bei 360 bis 430 px nicht ins Feld,
        „Sonderurlaub ohne Bezüge (0 h)“ nicht bei 130 % Schrift am Handy. Kurze sichtbare Texte, die gespeicherten Schlüssel bleiben gleich."""
        self.assertEqual(konfig.KIND_KRANK_DIENSTE, {"gesetzlich": "Gesetzlich (§ 45 SGB V)", "beamte_by": "Beamte Bayern (UrlMV)", "eigen": "Eigener Wert"})
        self.assertIn('sonderurlaub: "Unbezahlter Urlaub (0 Std.)"', self.az)

    def test_gleitzeit_grenzen_plus_und_minus(self):
        r = funktion(self.az, "hinweiseGruppe")                                        # U7: Gruppe „Hinweise“ der Karte Regeln
        self.assertIn("Hinweis ab Plus (Stunden)", r)
        self.assertIn("Hinweis ab Minus (Stunden)", r)
        self.assertIn('stepper("r-zm", zutunSaldoMinus(k), 1, 0', r)
        self.assertIn('stepper("r-zg", zutunSaldoGrenze(k), 1, 0', r)                 # 0 = kein Hinweis (23.11.2026)
        self.assertIn("0 = kein Hinweis", r)
        self.assertNotIn("wie Plus", r)
        self.assertIn('zutun_saldo_minus: zahlFeld("#r-zm")', funktion(self.az, "regelnFormWerte"))
        self.assertIn("const zutunSaldoMinus = k => k.zutun_saldo_minus ?? zutunSaldoGrenze(k);", lesen("grundlage.js"))   # Regeln und Hilfe

    def test_stempeluhr_ueber_mitternacht(self):
        """Schalter „Stempeluhr über Mitternacht erlauben“ (Entscheidung des Entwicklers vom 24.11.2026): nur mit Modul Stempeluhr, mit Beschriftung,
        gespeichert mit den Regeln, die Voreinstellung trägt ihn ein."""
        r = funktion(self.az, "pauseGruppe")                                          # U7: Gruppe „Pause und Kappzeit“ der Karte Regeln
        teil = r[r.index('md("stempel")'):]
        self.assertIn('id="r-sm" aria-label="Stempeluhr über Mitternacht erlauben"${k.stempel_mitternacht ? " checked" : ""}', teil)
        self.assertIn('stempel_mitternacht: $("#r-sm").checked', funktion(self.az, "regelnFormWerte"))
        self.assertIn('$("#r-sm").checked = s.stempel_mitternacht', funktion(self.az, "regelnStandard"))
        # Prüfbefund 24.11.2026: die Zeile steht direkt in der Karte wie „24.12. ist frei“ (in einer Hülle rückte sie am Handy 16 px ein), kurzer Untertitel
        self.assertIn('<div class="zeile"${md("stempel")}><span>Stempeluhr über Mitternacht erlauben<br><small>Aus: Ende spätestens 23:59 am Starttag</small>', r)


class EinstellungenPersonAussehenModuleGeraete(unittest.TestCase):
    """Person und Startwerte, Aussehen (Zeitformat), Module und Profile (Gruppen, Werkseinstellungen), Geräte und Anmeldung (Update, Verwaltung)."""

    def test_startwerte(self):
        p = datei("person")
        k = funktion(p, "startwerteKarte")
        self.assertIn("Erfassung gültig ab", k)
        self.assertIn("Angesparten Urlaub als Rest am Beginn bei den Konten eintragen.", k)
        self.assertIn('"Kind krank (Tage)", s.kind_krank, true, "kind_krank")', k)      # nur mit Modul
        f = funktion(p, "startwerteSpeichern")
        self.assertIn('api("PUT", "/startwerte"', f)
        self.assertIn("hinweise", f)
        self.assertNotIn("zeigen()", f.split("catch")[-1])
        self.assertIn("-01-01", funktion(p, "startwerteSperren"))               # am 1.1. nur die Gleitzeit offen

    def test_nachweis_kopf(self):
        p = datei("person")
        k = funktion(p, "nachweisKopfKarte")
        self.assertIn('<label for="nk-${f}">', k)
        self.assertIn("esc(kopf[f]", k)
        self.assertIn('const NACHWEIS_KOPF = [["name", "Name", "name"], ["arbeitgeber", "Arbeitgeber", "organization"], ["personalnummer", "Personalnummer", "off"], ["ort", "Ort", "address-level2"]];', p)
        self.assertIn("Steht nur im Monatsnachweis, der Ort vor dem Datum der Unterschrift. Bleibt auf deinen Geräten und in den verschlüsselten Sync-Dateien.", k)
        self.assertNotIn("zeigen()", funktion(p, "nachweisKopfSpeichern").split("catch")[-1])

    def test_zeitformat(self):
        a = datei("aussehen")
        k = funktion(a, "zeitformatKarte")
        self.assertIn("7:30 oder 7,50", k)
        self.assertIn('"hhmm"', a)
        self.assertIn('"dezimal"', a)
        self.assertIn("werte: {zeitformat:", funktion(a, "zeitformatSetzen"))

    def test_modul_gruppen_nach_bereichen(self):
        gruppen = json.loads(datei("module").split("const MODUL_GRUPPEN = ")[1].split(";")[0])
        self.assertEqual([g for g, _ in gruppen], ["Live-Stand", "Zeit", "Homeoffice", "Abwesenheit", "Auswertung", "Dateiformate", "Daten", "Hilfe"])   # U9: Dateiformate eigene Gruppe
        self.assertEqual(gruppen[1][1][:2], ["woche", "monat"])
        self.assertEqual(dict(gruppen)["Auswertung"], ["monatsnachweis", "export", "nachweis"])   # Homeoffice-Übersicht ist eine Seite, kein Dateiformat
        self.assertEqual(gruppen[3][1], ["urlaub", "gleittage", "familientage", "angespart", "planung", "krank", "sonderurlaub", "kind_krank", "dienstbefreiung"])
        alle = [m for _, l in gruppen for m in l]
        self.assertEqual(sorted(alle), sorted(m for m in konfig.MODULE if m not in konfig.MODULE_OHNE_SCHALTER))   # jedes Modul genau einmal
        self.assertIn("Jeder Reiter ist ein Modul, nur ${NAME_START}, Tag und Einstellungen bleiben immer.", datei("module"))

    def test_wege_ueber_weg(self):
        """Wege in Meldungen und Hinweisen kommen aus weg() (bausteine/bereiche.js), damit sie Bereich, Reiter und am Handy „Menü“ kennen."""
        self.assertIn('unter ${weg("sicherung")} → Wiederherstellen herunterladen', funktion(datei("module"), "werkseinstellungen"))
        self.assertNotIn("Daten → Sicherung", datei("module"))
        self.assertIn('„${weg("urlaub")} → Erweitert“', funktion(datei("arbeitszeit"), "urlaubGruppe"))

    def test_werkseinstellungen_mit_ladezeile(self):
        m = datei("module")
        self.assertIn("Alle Einträge und Einstellungen werden gelöscht, auch Passwort und Einstellungen zum Synchronisieren auf diesem Gerät. Der jetzige Stand wird vorher gesichert.", m)
        self.assertIn("Die anderen Geräte behalten ihre Einträge. Verbindest du dieses Gerät wieder, kommen sie zurück.", m)
        f = funktion(m, "werkseinstellungen")
        self.assertIn('role="status"', f)
        self.assertIn("Bitte warten …", f)
        self.assertLess(f.index("Bitte warten …"), f.index('"/werkseinstellungen"'))

    def test_update_schalter(self):
        g = datei("ueber")
        k = funktion(g, "updateKarte")
        self.assertIn("u.verfuegbar", k)
        self.assertIn("Nach einer neuen Version fragen", k)
        self.assertNotIn("Alle 30 Tage nach einer neuen Version fragen", k)        # ab Werk (automatisch installieren) fragt die App täglich
        self.assertIn("täglich, solange Updates automatisch installiert werden, sonst alle 30 Tage", k)
        self.assertIn('api("PUT", "/update", {an})', funktion(g, "updateSchalten"))
        self.assertIn("zeigen()", funktion(g, "updateSchalten"))                 # aus verwirft ein geladenes Paket: Karte neu zeichnen
        self.assertNotIn("github.com", g)                                       # die Oberfläche fragt GitHub nie selbst

    def test_update_texte_hilfe(self):
        """Datenschutz-Satz zum Update ohne Holpern, Grenze wie im Code (update.MAX_PAKET), für Nutzer einheitlich „64 MB“ wie README und Anleitungen."""
        h = lesen("seiten/hilfe.js")
        self.assertIn("Der Server (Docker) und die Web-App laden nichts herunter und installieren nichts.", h)
        self.assertIn("höchstens 64&nbsp;MB.", h)
        self.assertNotIn("MiB", h)

    def test_verwaltung_hinweis_und_einmal_code(self):
        g = datei("geraete")
        self.assertIn('const NEU_ANLEGEN_OFFEN = "Offen: Wer die Anmeldeseite erreicht, kann sich selbst anlegen. Sperre das, wenn alle Personen angelegt sind.";', g)
        self.assertIn('${d.neu_anlegen_offen ? `<p class="hinweis">${NEU_ANLEGEN_OFFEN}</p>` : ""}', funktion(g, "adminKarte"))
        blatt = funktion(g, "codeBlatt")
        self.assertIn("Einmal-Code", blatt)
        self.assertIn(">Kopieren</button>", blatt)
        self.assertIn(">Fertig</button>", blatt)
        self.assertIn("textContent = code", blatt)                              # nie als HTML
        self.assertIn("Sie braucht ihn beim nächsten Anmelden, spätestens in 72 Stunden. Danach hier noch einmal „Passwort zurücksetzen“. "
                      "Nach dem Schließen zeigt die App den Einmal-Code nicht noch einmal.", blatt)   # S6: Frist wie anmeldedienst.CODE_DAUER

    def test_geraete_leer_mit_hinweis(self):
        g = datei("geraete")
        self.assertIn('const GERAETE_LEER = "Anmeldung und Geräteliste gibt es nur, wenn die App über einen Server mit Anmeldung läuft.";', g)
        # Den Namen der Unterseite trägt seit 26.11.2026 die Überschrift oben (#titel); ein Kartentitel darunter wäre doppelt. Text nicht am oberen Rand.
        self.assertIn("|| `<div class=\"card\">${leerHtml(GERAETE_LEER)}</div>`", funktion(g, "einstGeraete"))
        self.assertNotIn("<h2>", funktion(g, "einstGeraete"))

    def test_konten_beschriftung_einzeilig(self):
        """Meldung iPhone 22.11.2026: „Stand (hh:mm, auch −03:15)“ brach bei 390 px um; das negative Beispiel steht jetzt als Platzhalter im Feld."""
        k = funktion(datei("person"), "kontenKarten")
        for feld, beispiel in (("g-stand", "−03:15"), ("fz-stand", "−02:00")):
            self.assertIn(f'<label for="{feld}">Stand (hh:mm)</label><input id="{feld}" placeholder="z. B. {beispiel}">', k)
        self.assertNotIn("auch −", k)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class ArbeitszeitAusGemerkterSeite(unittest.TestCase):
    """Befund Debugging 05.12.2026: Beim Öffnen steht zuerst die gemerkte Seite (ho_seite_…), ohne Verbindung bleibt nur sie. Ein Tipp auf
    „Voreinstellung laden“ oder „Neuer Abschnitt“ warf dann TypeError, weil der Zustand erst beim frischen Zeichnen entsteht. Jetzt holen die
    Knöpfe ihn selbst; ohne Verbindung erscheint die Meldung statt eines Skriptfehlers."""

    STUBS = """const FELD = () => new Proxy({style: {}, dataset: {}, classList: {add() {}, remove() {}, toggle() {}}}, {get: (t, k) => k in t ? t[k] : "", set: (t, k, v) => (t[k] = v, true)});
const $ = s => FELD(); const document = {querySelectorAll: () => [], querySelector: () => FELD()};
let BLATT = "", MELDUNG = ""; const blatt = h => { BLATT = h; }; const toast = t => { MELDUNG = t; }; const toastFehler = t => { MELDUNG = "FEHLER " + t; };
const formFehler = (b, t) => { MELDUNG = "FEHLER " + t; }; const zutunSicherungTage = k => 0, zutunSaldoGrenze = k => 0, zutunSaldoMinus = k => 0, kappungTag = t => "", blattZu = () => {}, blattWachen = f => {}, eingabenVerwerfenFrage = () => {}, gesperrt = f => f;"""
    STANDARD = {"bundesland": "BY", "heiligabend_frei": True, "silvester_frei": True, "himmelfahrt_frei": False, "urlaub_tage": 30, "zusatzurlaub_art": "keiner",
                "zusatzurlaub_tage": 0, "elternzeit_kuerzen": True, "wochenstunden": 40, "arbeitstage": "0,1,2,3,4", "fasching_std": None, "ho_grenze": 80,
                "ho_modus": "grenze", "gleittage_max": 12, "familientage_max": 0, "stempel_mitternacht": False, "pausen": [[360, 30]], "regelzeit_an": True,
                "regelzeit": [360, 1200]}

    def lauf(self, aufruf: str, api: dict) -> object:
        """Ruft aufruf in seiten/einstellungen_arbeitszeit.js ohne vorher gezeichnete Seite (kein window.konfigStandard, kein window.abschnittDaten)."""
        return node("seiten/einstellungen_arbeitszeit.js", aufruf, api, {"wochenstunden": 40, "arbeitstage": "Mo,Di,Mi,Do,Fr"}, vorher=self.STUBS)

    def test_voreinstellung_ohne_gezeichnete_seite(self):
        """„Voreinstellung laden“ holt die Standardwerte selbst und trägt sie ein, ohne dass die Seite vorher gezeichnet war."""
        self.assertEqual(self.lauf("(async () => { await regelnStandard(); return MELDUNG; })()", {"GET /konfig": {"standard": self.STANDARD}}),
                         "Voreinstellung eingetragen, noch nicht gespeichert.")

    def test_neuer_abschnitt_ohne_gezeichnete_seite(self):
        """„Neuer Abschnitt“ holt die Abschnitte selbst und öffnet das Blatt, ohne dass die Seite vorher gezeichnet war."""
        self.assertIn("Neuer Abschnitt", self.lauf("(async () => { await abschnittBearbeiten(0); return BLATT; })()", {"GET /abschnitte": {"abschnitte": []}}))

    def test_ohne_verbindung_meldung_statt_skriptfehler(self):
        """Ohne Verbindung zeigen beide Knöpfe die Fehlermeldung statt eines Skriptfehlers."""
        for aufruf in ("regelnStandard()", "abschnittBearbeiten(0)"):
            self.assertEqual(self.lauf(f"(async () => {{ await {aufruf}; return MELDUNG; }})()", {}), "FEHLER keine Antwort: GET " + ("/konfig" if aufruf.startswith("regeln") else "/abschnitte"))


class AbschnittSpeichernGesperrt(unittest.TestCase):
    """Fund F26 (12.12.2026): „Speichern“ im Blatt „Neuer Abschnitt“ legte bei Doppelklick zwei Abschnitte an (id 0 = INSERT)."""

    def test_speichern_mit_sperre(self):
        """Der Knopf ist wie die anderen Speichern-Knöpfe mit gesperrt() verpackt; ein zweiter Tipp während der Anfrage zählt nicht."""
        self.assertIn('$("#a-ok").onclick = gesperrt(() => abschnittSpeichern(id));', datei("arbeitszeit"))


class ListenRandlosAmHandy(unittest.TestCase):
    """D28: Listen-Hüllen in Karten (Feiertage, Kacheln anpassen, Profile) rücken am Handy nicht zusätzlich ein; ihre Zeilen laufen randlos wie alle Listen."""

    def setUp(self):
        """Liest einstellungen.css ohne Kommentare und Leerraum."""
        self.css = re.sub(r"\s+", "", re.sub(r"/\*.*?\*/", "", lesen("seiten/einstellungen.css"), flags=re.S))

    def test_huellen_ohne_einzug(self):
        """#ft-liste, .anordnen und .profil als Kartenkind bekommen am Handy keinen Rand (die ID im :is schlägt grundlage.css)."""
        self.assertIn(".card>:is(#ft-liste,.anordnen,.profil)){margin-left:0;margin-right:0}", self.css)

    def test_profil_inhalt_behaelt_einzug(self):
        """Knöpfe, Beschriftung und Eingabe in .profil rücken weiter 16 px ein, Eingaben bleiben im Rahmen."""
        self.assertIn("body[data-design=handy]:is(details.einst-gruppe>*:not(summary),.card>.profil>*):not(.zeile){margin-left:var(--a-4);margin-right:var(--a-4)}", self.css)
        self.assertIn("body[data-design=handy]:is(details.einst-gruppe,.card>.profil)>:is(select,input){width:calc(100%-2*var(--a-4))}", self.css)


if __name__ == "__main__":
    unittest.main()
