# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Einstellungen ordnen (Plan 09.12.2026, U7, U9, U15): Module in eingeklappten Gruppen mit Zähler und Voreinstellung Einfach/Üblich/Alles,
Karte „Regeln“ in eingeklappten Gruppen mit Kurzwerten, Speichern-Leiste erst bei Änderung, Liste der Gültigkeiten nur mit geänderten Werten,
Rückfrage mit Zahlen der Vorschau vor einer rückwirkenden Änderung. Die Seiten laufen in Node mit erfundenen Antworten."""
import json
import os
import re
import shutil
import sys
import unittest
from pathlib import Path

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from test_ui_abwesenheit import node  # noqa: E402
from test_gegen_einheitlich_p1 import seite_lauf  # noqa: E402
from daten import konfig  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
MODULE_SEITE = "seiten/einstellungen_module.js"
# Was die Seite zum Zeichnen und Schalten außerdem braucht (in der App aus grundlage.js und darstellung.js)
MODULE_UMFELD = """const FERN = false, MIT_SYNC = [], PLATTFORM = "server", NAME_START = "Live-Stand"; let TOASTS = [], GEZEIGT = 0;
  const toast = t => TOASTS.push(t), seitenCacheLeeren = () => {}, navAnpassen = () => {}, syncSymbolLaden = () => {}, letzterSync = async () => {};
  const zeigen = async () => { GEZEIGT++; };"""
# Module mit gezählten oder geplanten Einträgen (Zeit und Abwesenheit samt Urlaubsplanung): Eine Voreinstellung schaltet sie nie ab, sonst verschwänden
# gezählte Daten aus dem Blick.
GEZAEHLT = {"woche", "monat", "stempel", "gleitzeit", "freizeit", "urlaub", "gleittage", "familientage", "angespart", "planung", "krank", "sonderurlaub",
            "kind_krank", "dienstbefreiung"}
BLEIBT = ("abgleich", "github", "koppeln")                  # gehören zum Sync dieses Geräts: Eine Voreinstellung behält ihren Stand


def module_lauf(aufruf: str, module_aus=(), antwort_aus=None):
    """Ruft aufruf in der Seite „Module“ auf; PUT /konfig antwortet mit module_aus = antwort_aus (Vorgabe: unverändert)."""
    aus = list(module_aus)
    werte = {"module_aus": aus if antwort_aus is None else antwort_aus}
    return node(MODULE_SEITE, aufruf, api={"PUT /konfig": {"werte": werte}}, konfig={"module_aus": aus}, vorher=MODULE_UMFELD)


@MIT_NODE
class ModuleGeordnet(unittest.TestCase):
    """U9: Gruppen eingeklappt mit Zähler, Dateiformate eigene Gruppe, Voreinstellungen ändern nur module_aus."""

    def karte(self, module_aus=()):
        """HTML der Karte „Module“ mit den Namen des Dienstes."""
        return module_lauf(f"moduleKarte({dict(konfig.MODULE)!r}, false)", module_aus)

    def test_gruppen_eingeklappt_mit_zaehler(self):
        html = self.karte(["planung", "krank"])
        gruppen = re.findall(r'<details class="einst-gruppe"[^>]*>\s*<summary>(.*?)</summary>', html, re.S)
        self.assertGreaterEqual(len(gruppen), 7, html[:400])
        self.assertNotIn('<details class="einst-gruppe" open', html)
        abwesenheit = next(g for g in gruppen if "Abwesenheit" in g)
        self.assertIn("7 von 9 an", re.sub(r"<[^>]+>", "", abwesenheit))

    def test_dateiformate_eigene_gruppe(self):
        html = self.karte()
        teile = re.split(r'<details class="einst-gruppe"', html)[1:]
        formate = next(t for t in teile if "Dateiformate" in t.split("</summary>")[0])
        for m in ("ex_pdf", "ex_office", "ex_daten", "ex_kalender"):
            self.assertIn(f'data-name="{m}"', formate, m)
            self.assertEqual(html.count(f'data-name="{m}"'), 1, m)
        self.assertNotIn('data-name="nachweis"', formate)                         # Homeoffice-Übersicht ist eine Seite, kein Dateiformat
        self.assertIn('class="hinweis"', formate)                                  # Satz, was die Formate schalten

    def test_voreinstellung_nennt_homeoffice_seiten(self):
        """Prüfbefund 10.12.2026: Die Voreinstellungen fragen den Homeoffice-Modus nicht ab; der Satz unter den Knöpfen sagt das und nennt die Profile."""
        html = self.karte()
        knoepfe = html.split('class="seg mo-vorlagen"')[1].split('<details class="einst-gruppe"')[0]
        self.assertIn("Homeoffice-Seiten", knoepfe)
        self.assertIn("„Vorbelegung (Profile)“", knoepfe)

    def test_voreinstellung_als_segment(self):
        """D32: Einen von drei Werten wählen ist ein Segment (.seg, gewählt = .on) wie Farbe und Zeitformat, keine Knopfreihe .schnellwahl."""
        html = self.karte(["ex_kalender", "monatsnachweis"])
        self.assertIn('<div class="seg mo-vorlagen" role="group" aria-labelledby="mo-vorlage-name">', html)
        self.assertRegex(html, r'class="on" aria-pressed="true"[^>]*modulVorlage[^>]*>Üblich</button>')
        self.assertNotIn("schnellwahl", html)
        js = Path(__file__).resolve().parent.parent.joinpath("app", "web", MODULE_SEITE).read_text(encoding="utf-8")
        self.assertIn('b.classList.toggle("on", b.textContent === gewaehlt)', js)    # Nachziehen ohne neu zu zeichnen setzt auch die Pille

    def test_kartentext_kurz_sync_in_der_gruppe_daten(self):
        """D33: Vor der Bedienung steht nur der Grundsatz; was nur für Synchronisieren und Sicherung gilt, steht in der Gruppe „Daten“."""
        html = self.karte()
        vorn = html.split('<p class="hinweis" id="mo-vorlage-name">')[0]
        self.assertIn("Was du abschaltest, zeigt die App nirgends mehr an.", vorn)
        for satz in ("Ohne „Sicherung“", "Ist „Synchronisieren“ aus", "Ist ein Gerät allein übrig", "„Büro + Homeoffice“ schaltet wieder alles außer dem Monatsnachweis ein"):
            with self.subTest(satz):
                self.assertNotIn(satz, vorn)
                self.assertIn(satz, html)
        daten = next(t for t in html.split('<details class="einst-gruppe"')[1:] if "<span>Daten</span>" in t)
        self.assertIn("Ist „Synchronisieren“ aus", daten)

    def test_voreinstellungen_verbergen_nie_gezaehlte_daten(self):
        vorlagen = module_lauf("MODUL_VORLAGEN")
        self.assertEqual(set(vorlagen), {"Einfach", "Üblich", "Alles"})
        self.assertEqual(vorlagen["Alles"], [])
        for name, aus in vorlagen.items():
            self.assertFalse(GEZAEHLT & set(aus), name)
            self.assertFalse(set(BLEIBT) & set(aus), name)                            # Sync dieses Geräts schaltet nur sein eigener Schalter
            self.assertTrue(set(aus) <= set(konfig.MODULE), name)
        self.assertLess(len(vorlagen["Üblich"]), len(vorlagen["Einfach"]))

    def test_voreinstellungen_ausser_alles_ohne_monatsnachweis(self):
        """Monatsnachweis ab Werk nur bei „Nur Büro“ (Entscheidung des Entwicklers 16.12.2026): „Einfach“ und „Üblich“ schalten ihn nicht ein,
        nur „Alles“ schaltet jedes Modul ein."""
        vorlagen = module_lauf("MODUL_VORLAGEN")
        for name in ("Einfach", "Üblich"):
            self.assertIn("monatsnachweis", vorlagen[name], name)

    def test_voreinstellung_setzt_nur_module_aus_und_behaelt_sync(self):
        e = module_lauf('(async () => { await modulVorlage("Einfach"); return GESENDET; })()', ["abgleich", "krank"])
        self.assertEqual(len(e), 1)
        m, pfad, koerper = e[0]
        vorlagen = module_lauf("MODUL_VORLAGEN")
        self.assertEqual((m, pfad, koerper["modus"], set(koerper["werte"])), ("PUT", "/konfig", "ueberall", {"module_aus"}))
        self.assertEqual(set(koerper["werte"]["module_aus"]), set(vorlagen["Einfach"]) | {"abgleich"})
        e = module_lauf('(async () => { await modulVorlage("Alles"); return GESENDET[0][2].werte.module_aus; })()', ["planung", "github"])
        self.assertEqual(e, ["github"])                                               # GitHub bleibt aus, alles andere wieder an

    def test_gewaehlte_voreinstellung_markiert(self):
        vorlagen = module_lauf("MODUL_VORLAGEN")
        html = self.karte(vorlagen["Üblich"])
        self.assertRegex(html, r'aria-pressed="true"[^>]*>Üblich<')
        self.assertEqual(html.count('aria-pressed="true"'), 1)
        self.assertNotIn('aria-pressed="true"', self.karte(["planung"]))         # eigene Auswahl: keine Voreinstellung gedrückt


ARBEITSZEIT_SEITE = "seiten/einstellungen_arbeitszeit.js"
# Was die Karte „Regeln“ zum Zeichnen außerdem braucht (in der App aus grundlage.js und darstellung.js)
REGELN_UMFELD = """const BUNDESLAENDER = {BY: "Bayern", BE: "Berlin"}, HO_MODI = {grenze: "mit Grenze", ohne: "ohne Grenze", kein: "kein Homeoffice", nur: "nur Homeoffice"},
  ZUSATZURLAUB_ARTEN = {keiner: "Keiner"}, KIND_KRANK_DIENSTE = {gesetzlich: "gesetzlich"};
const weg = () => "Abwesenheit → Urlaub", alarmRechtHinweis = () => "", zutunSicherungTage = k => k.zutun_sicherung_tage, zutunSaldoGrenze = k => k.zutun_saldo_grenze, zutunSaldoMinus = k => k.zutun_saldo_minus,
  kappungTag = mt => `${String(mt).slice(3)}.${String(mt).slice(0, 2)}.`,
  pausenText = (stufen = KONFIG.pausen || []) => stufen.length ? stufen.map(([ab, p]) => `über ${zeitText(ab)} Std. ${zeitText(p)} Pause`).join(", ") : "keine Pause";"""
REGELN_GRUPPEN = ["Arbeitszeit", "Homeoffice", "Urlaub und Gleittage", "Kappung der Gleitzeit", "Pause und Kappzeit", "Hinweise"]


def regeln_lauf(aufruf: str, versionen=None):
    """Ruft aufruf in der Seite „Arbeitszeit und Regeln“ mit den Regeln ab Werk auf; kf, u und kj stehen bereit."""
    k = json.dumps(konfig.STANDARD)
    v = json.dumps(versionen or [{"ab": "0001-01-01", "werte": konfig.STANDARD}])
    vorher = REGELN_UMFELD + f"\nconst kf = {{versionen: {v}, standard: {k}}}, u = {{kind_krank_max: 10, jahr: 2026, kind_krank_dienst: 'gesetzlich', dienstverhaeltnis: 'angestellt'}}, kj = {{an: false, jahr: 2026}};"
    return node(ARBEITSZEIT_SEITE, aufruf, konfig={**konfig.STANDARD, "zutun_sicherung_tage": konfig.SICHERUNG_TAGE}, vorher=vorher)   # der Dienst liefert die wirksame Zahl


@MIT_NODE
class RegelnGeordnet(unittest.TestCase):
    """U7: Karte „Regeln“ in eingeklappten Gruppen mit Kurzwerten, Leiste erst bei Änderung, Gültigkeiten nur mit geänderten Werten."""

    @classmethod
    def setUpClass(cls):
        """Zeichnet die Karte einmal (Node ist langsam) und liefert die Teile der Gruppen."""
        cls.html = regeln_lauf("regelnKarte(kf, u, kj)")
        cls.gruppen = {g.split("<summary><span>")[1].split("</span>")[0]: g for g in re.split(r'<details class="einst-gruppe"', cls.html)[1:]}

    def test_gruppen_in_reihenfolge_eingeklappt(self):
        self.assertEqual(list(self.gruppen), REGELN_GRUPPEN)
        self.assertNotIn('<details class="einst-gruppe" open', self.html)

    def test_hinweis_ab_heute_nennt_heute(self):
        """„Ab heute“ ändert schon den heutigen Tag (Soll und Gleitzeit von heute, Befund Gegentest 09.12.2026); der Hinweis sagt das."""
        self.assertNotIn("ändert nur künftige Tage", self.html)
        self.assertIn("„Ab heute“ ändert heute und künftige Tage", self.html)

    def test_kurzwerte_in_der_kopfzeile(self):
        kopf = {n: re.sub(r"<[^>]+>", " ", g.split("</summary>")[0]) for n, g in self.gruppen.items()}
        self.assertIn("40 Std. Mo–Fr", kopf["Arbeitszeit"])
        self.assertIn("80 % HO", kopf["Homeoffice"])
        self.assertIn("30 Urlaubstage", kopf["Urlaub und Gleittage"])
        self.assertIn("06:00–20:00", kopf["Pause und Kappzeit"])
        self.assertIn("60 Tagen", kopf["Hinweise"])

    def test_felder_bleiben_und_liegen_in_ihrer_gruppe(self):
        for _, feld in re.findall(r'\["([^"]+)", "#(r-[\w-]+)"\]', Path(HIER, "..", "app", "web", ARBEITSZEIT_SEITE).read_text(encoding="utf-8")):
            self.assertIn(f'id="{feld}"', self.html, feld)
        for gruppe, felder in {"Arbeitszeit": ["r-bl", "r-ws", "r-tage", "r-fa"], "Homeoffice": ["r-hm", "r-ho"], "Urlaub und Gleittage": ["r-ut", "r-za", "r-gt", "r-ft"],
                               "Kappung der Gleitzeit": ["r-kp", "r-ks"], "Pause und Kappzeit": ["r-pa0", "r-rz", "r-re", "r-tm", "r-sm"], "Hinweise": ["r-zs", "r-zg", "r-zm"]}.items():
            for feld in felder:
                self.assertIn(f'id="{feld}"', self.gruppen[gruppe], (gruppe, feld))

    def test_speichern_leiste_erst_bei_aenderung(self):
        leiste = re.search(r'<div class="regeln-leiste"([^>]*)>(.*?)</div>', self.html, re.S)
        self.assertIsNotNone(leiste)
        self.assertIn("hidden", leiste[1])
        self.assertIn('data-klick="regelnSpeichern"', leiste[2])
        self.assertIn("Ungespeicherte Änderungen", leiste[2])
        self.assertNotIn("<details", self.html.split('class="regeln-leiste"')[1].split("</div>")[0])   # nicht in einer Gruppe

    def test_leiste_hauptknopf_am_handy_volle_breite(self):
        """D34: Am Handy steht „Regeln speichern“ nach dem Umbruch in voller Breite wie die übrigen Hauptknöpfe in Karten; im Web rechts neben dem Text."""
        css = re.sub(r"\s+", "", Path(__file__).resolve().parent.parent.joinpath("app", "web", "seiten", "einstellungen.css").read_text(encoding="utf-8"))
        self.assertIn(".regeln-leiste>button{min-height:var(--h);flex:var(--karte-prim-flex,11100%)}", css)

    def test_gueltigkeiten_nur_geaenderte_werte(self):
        alt = dict(konfig.STANDARD)
        neu = {**alt, "wochenstunden": 30, "urlaub_tage": 28}
        zeilen = regeln_lauf('regelnKarte(kf, u, kj).split("Gültigkeit der Regeln")[1]', [{"ab": "0001-01-01", "werte": alt}, {"ab": "2026-03-01", "werte": neu},
                                                                                       {"ab": "2026-06-01", "werte": {**neu, "zutun_saldo_grenze": 10}}])
        erste, zweite, dritte = re.findall(r"<small>(.*?)</small>", zeilen)[:3]
        self.assertIn("Bayern", erste)                                                # die erste Regel ganz
        self.assertIn("40 Std.", erste)
        self.assertIn("30 Std.", zweite)
        self.assertIn("28 Urlaubstage", zweite)
        self.assertNotIn("Bayern", zweite)
        self.assertNotIn("Gleittage", zweite)
        self.assertEqual(dritte, "Nur andere Einstellungen geändert")

# U15: Vorschau-Antwort und Rückfrage in der kleinen Seite (test_gegen_einheitlich_p1.seite_lauf); jede Rückfrage steht als ["FRAGE", Text, Knopf] in GESENDET.
def speichern_lauf(modus: str, ab: str = "2020-01-01", vorschau=None, ja: bool = True) -> list:
    """Ruft regelnSpeichern mit Modus modus und Datum ab; die Vorschau antwortet mit vorschau, die Rückfrage mit ja. Rückgabe: GESENDET."""
    vorschau = vorschau or {"tage": 3, "gleitzeit_min": -480, "gleitzeit": "−08:00"}
    nachher = f"""document.querySelector = s => s === "input[name=r-modus]:checked" ? {{value: {json.dumps(modus)}}} : null;
      api = async (m, p, b) => {{ GESENDET.push([m, p, b]); return p === "/konfig/vorschau" ? {json.dumps(vorschau)} : {{werte: {{}}}}; }};
      frage = async (t, knopf) => {{ GESENDET.push(["FRAGE", t, knopf]); return {json.dumps(ja)}; }};"""
    return seite_lauf(ARBEITSZEIT_SEITE, "regelnSpeichern()", vorgabe={"r-ab": ab}, nachher=nachher)["GESENDET"]


@MIT_NODE
class RueckwirkendFragt(unittest.TestCase):
    """U15: Vor „Rückwirkend“ und einem Datum in der Vergangenheit fragt die App mit den Zahlen der Vorschau; „Ab heute“ fragt nie."""

    def test_rueckwirkend_fragt_mit_zahlen_dann_speichern(self):
        g = speichern_lauf("rueckwirkend")
        self.assertEqual([x[0] for x in g], ["POST", "FRAGE", "PUT"])
        self.assertEqual(g[0][1], "/konfig/vorschau")
        self.assertEqual(g[0][2], g[2][2])                                          # die Vorschau rechnet genau das, was gespeichert wird
        self.assertIn("an 3 Tagen", g[1][1])
        self.assertIn("−08:00", g[1][1])
        self.assertIn("speichern", g[1][2])

    def test_nein_speichert_nicht(self):
        self.assertEqual([x[0] for x in speichern_lauf("rueckwirkend", ja=False)], ["POST", "FRAGE"])

    def test_datum_in_der_vergangenheit_fragt(self):
        g = speichern_lauf("ab_datum", "2025-03-01")
        self.assertEqual([x[0] for x in g], ["POST", "FRAGE", "PUT"])
        self.assertIn("01.03.2025", g[1][1])

    def test_ab_heute_und_kuenftiges_datum_fragen_nicht(self):
        self.assertEqual([x[0] for x in speichern_lauf("ab_heute")], ["PUT"])
        self.assertEqual([x[0] for x in speichern_lauf("ab_datum", "2199-01-01")], ["PUT"])

    def test_ohne_wirkung_trotzdem_rueckfrage(self):
        """Rückwirkend ersetzt frühere Regeln auch ohne Wirkung auf die Gleitzeit (etwa HO-Grenze oder Urlaubstage): die Rückfrage kommt immer."""
        g = speichern_lauf("rueckwirkend", vorschau={"tage": 0, "gleitzeit_min": 0, "gleitzeit": "+00:00"})
        self.assertEqual([x[0] for x in g], ["POST", "FRAGE", "PUT"])
        self.assertIn("bleibt, wie es ist", g[1][1])

    def test_ein_tag(self):
        g = speichern_lauf("rueckwirkend", vorschau={"tage": 1, "gleitzeit_min": 30, "gleitzeit": "+00:30"})
        self.assertIn("an 1 Tag bis", g[1][1].replace(" ", " "))

    def test_heute_aus_datum_zu_iso(self):
        """Prüfbefund R3: Das lokale Datum von heute kommt aus datumZuIso (bausteine/zeitnavi.js), keine zweite Umrechnung in der Seite."""
        with open(os.path.join(HIER, "..", "app", "web", "seiten", "einstellungen_arbeitszeit.js"), encoding="utf-8") as f:
            text = f.read()
        self.assertNotIn("getTimezoneOffset", text)
        self.assertIn("datumZuIso(wanduhr())", text)




class HilfeEinstellungen(unittest.TestCase):
    """Prüfbefund 10.12.2026: Der Satz zur Bedienung der Karte „Regeln“ steht bei „Ab wann gelten geänderte Regeln?“, nicht beim Homeoffice-Modus."""

    @classmethod
    def setUpClass(cls):
        """Liest die Einträge homeoffice_modus und gueltigkeit aus hilfe.js (je eine Zeile)."""
        with open(os.path.join(HIER, "..", "app", "web", "seiten", "hilfe.js"), encoding="utf-8") as f:
            text = f.read()
        cls.eintrag = {k: re.search(rf"^  {k}: \{{.*", text, re.M).group(0) for k in ("homeoffice_modus", "gueltigkeit")}

    def test_homeoffice_modus_beginnt_mit_den_regeln(self):
        self.assertIn("text: `Bei den Regeln stellst du ein, was für dich gilt, jetzt: <b>{ho_modus}</b>.", self.eintrag["homeoffice_modus"])
        self.assertNotIn("eingeklappten", self.eintrag["homeoffice_modus"])

    def test_gueltigkeit_nennt_bedienung_und_zahlen(self):
        g = self.eintrag["gueltigkeit"]
        self.assertIn("Vorher fragt die App nach. Sie zeigt, an wie vielen Tagen und um wie viel sich die Gleitzeit ändert.", g)
        # Als Liste, weil test_hilfe höchstens vier Sätze Fließtext je Abschnitt erlaubt (Listen zählen nicht)
        for satz in ("Die Liste „Gültigkeit der Regeln“ zeigt, ab wann was gilt, je Eintrag nur die geänderten Werte.",
                     "Die Regeln selbst stehen in eingeklappten Gruppen mit den Kurzwerten in der Kopfzeile.", "„Regeln speichern“ erscheint erst nach einer Änderung."):
            self.assertIn(satz, g)

if __name__ == "__main__":
    unittest.main()
