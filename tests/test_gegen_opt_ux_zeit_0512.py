# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zum Auftrag 05.12.2026 (UX-Prüfung Punkte 2, 3, 4, 15), unabhängig vom Bau geschrieben.

Geprüft wird, was man sieht und was ein Tipp auslöst, nicht wie der Bau es macht: Die Seiten werden mit allen Skripten im Ersatz-DOM aus
test_gegen_taglive gezeichnet (feste Uhrzeit, Antworten des echten Rechenkerns aus einer frischen Datenbank, nur erfundene Tage).

- Punkt 2 Urlaub: „Urlaub planen“ steht vor den Brückentagen; die Vorschläge sind ab Werk eingeklappt, bedienbar mit Tastatur und Screenreader.
- Punkt 3 Übersicht: Knopf „Pause“ in der Karte Heute bei laufender Uhr (bucht wie „Pause“ im Blatt); der Kartenknopf, der das Blatt öffnet, heißt für
  Screenreader anders als die Stempel-Taste der Leiste, die sofort ausbucht (auch nach dem Minutentakt).
- Punkt 4 „Gehen vergessen?“: Kommen nach dem Ende der Regelarbeitszeit fragt nicht sofort; Grenze aus den Einstellungen; Android-Erinnerung gleich.
- Punkt 15 Tag: Ein leerer Tag hat genau einen Knopf zum Eintragen (dazu höchstens die Stempeluhr), ein Tag mit Einträgen behält seine Knöpfe."""
import json
import os
import re
import shutil
import sys
import unittest
from datetime import date

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
import webtext  # noqa: E402
from daten import konfig  # noqa: E402
from kern import bericht  # noqa: E402
from tests.test_gegen_tagleer_2911 import FEST, JETZT, ROUTE, kw_von, leere_db, tag_seite, verlauf, zeichnen  # noqa: E402
from tests.test_gegen_taglive import HEUTE, HEUTE_MIT_EINTRAG, KEINE_UHR, oberflaeche, woche_antwort  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")

# Knöpfe, die auf der Seite Tag dasselbe Formular des Tages öffnen (Punkt 15)
EINTRAG_KNOEPFE = ("Heute eintragen", "Für diesen Tag eintragen", "+ neuer Eintrag", "Bearbeiten")
STEMPELUHR = "Stempeluhr"
PAUSE = "Pause"
URLAUB_PLANEN = "Urlaub planen"


def laufend(datum: str, beginn: str, sekunden: int, art: str = "ho") -> dict:
    """Stand der laufenden Stempeluhr wie GET /api/stempel (ohne Stücke live; die Regeln hier brauchen sie nicht)."""
    return {"laeuft": True, "art": art, "start": f"{datum}T{beginn}:00", "start_text": beginn, "start_datum": datum, "sekunden": sekunden,
            "heute": {"ho": "", "dst": ""}, "live": []}


def jetzt_nach(datum: str, beginn: str, minuten_: int) -> str:
    """Lokale Uhrzeit „JJJJ-MM-TTThh:mm:ss“ minuten_ nach beginn am datum (am selben Tag)."""
    h, m = divmod(int(beginn[:2]) * 60 + int(beginn[3:]) + minuten_, 60)
    return f"{datum}T{h:02d}:{m:02d}:00"


# ---- Punkt 4: „Gehen vergessen?“ ----------------------------------------------------------------------------------------------------
ERINNERUNG = """const aufrufe = []; window.ZeiterfassungHuelle = {erinnerungMelden(z) { aufrufe.push(z); }};
  const zwei = n => String(n).padStart(2, '0'), lokal = z => { if (!z) return 0; const d = new _D(z);
    return `${d.getFullYear()}-${zwei(d.getMonth() + 1)}-${zwei(d.getDate())} ${zwei(d.getHours())}:${zwei(d.getMinutes())}`; };
  erinnerungMelden();
  return {nach: nachRegelzeit(), vergessen: gehenVergessen(), alarm: aufrufe.map(lokal)};"""


def regel(datum: str, beginn: str, minuten_: int, konfig_: dict = None, jetzt: str = "") -> dict:
    """Uhr seit beginn am datum, minuten_ später; jetzt („JJJJ-MM-TTThh:mm:ss“) setzt die Uhrzeit des Geräts selbst (über Mitternacht).
    Rückgabe: nachRegelzeit, gehenVergessen und was die Android-Hülle als Zeitpunkt der Erinnerung bekommt (lokal „JJJJ-MM-TT hh:mm“, 0 = keine)."""
    return oberflaeche(ERINNERUNG, jetzt or jetzt_nach(datum, beginn, minuten_), "#/start", laufend(datum, beginn, minuten_ * 60), {"GET /stempel": {}},
                       {"gehen_hinweis_regelzeit": True, **(konfig_ or {})})


@MIT_NODE
class GehenVergessenNachKommenSpaet(unittest.TestCase):
    """Wer erst nach dem Ende der Regelarbeitszeit kommt, hat gerade angefangen: keine Frage „Gehen vergessen?“, kein Alarm der Android-Hülle."""

    def tearDown(self):
        """Setzt die Voreinstellungen zurück."""
        konfig.zuruecksetzen()

    def test_kommen_2030_zehn_minuten_spaeter_nicht(self):
        """Kommen um 20:30, zehn Minuten später: weder nach der Regelzeit noch „Gehen vergessen?“."""
        r = regel("2026-12-03", "20:30", 10)
        self.assertFalse(r["nach"], r)
        self.assertFalse(r["vergessen"], r)

    def test_kommen_2319_eine_minute_spaeter_nicht(self):
        """Fall aus der UX-Prüfung: Kommen um 23:19, sofort danach."""
        r = regel("2026-12-03", "23:19", 1)
        self.assertFalse(r["vergessen"], r)

    def test_kommen_spaet_null_minuten(self):
        """Kommen um 21:00 und sofort geprüft (0 Minuten): keine Rückfrage."""
        self.assertFalse(regel("2026-12-03", "21:00", 0)["vergessen"])

    def test_kommen_vor_dem_ende_fragt_weiter(self):
        """Gegenprobe: Beginn 19:59 vor dem Ende 20:00, um 20:05 läuft sie nach der Regelarbeitszeit."""
        r = regel("2026-12-03", "19:59", 6)
        self.assertTrue(r["nach"], r)
        self.assertTrue(r["vergessen"], r)

    def test_morgens_gekommen_abends_noch_da(self):
        """Kommen um 07:00, noch da um 20:01: nach der Regelzeit."""
        self.assertTrue(regel("2026-12-03", "07:00", 13 * 60 + 1)["nach"])

    def test_grenze_aus_den_einstellungen(self):
        """Regelarbeitszeit 07:00–18:00 (nicht fest 20:00): Kommen 18:30 fragt nicht, Kommen 17:00 fragt um 18:30."""
        self.assertFalse(regel("2026-12-03", "18:30", 30, {"regelzeit": [420, 1080]})["vergessen"])
        self.assertTrue(regel("2026-12-03", "17:00", 90, {"regelzeit": [420, 1080]})["vergessen"])

    def test_jahreswechsel_und_schaltjahr(self):
        """Silvester und 29.02.: spätes Kommen fragt nicht, frühes Kommen gilt nach 20:00 als nach der Regelzeit."""
        self.assertFalse(regel("2026-12-31", "21:00", 30)["vergessen"])
        self.assertFalse(regel("2028-02-29", "22:00", 15)["vergessen"])
        self.assertTrue(regel("2028-02-29", "08:00", 12 * 60 + 5)["nach"])

    def test_uhr_seit_gestern_bleibt_vergessen(self):
        """Mitternacht: Kommen gestern 21:00 (nach dem Ende), heute 00:30 → „Gehen vergessen?“ gilt weiter (Uhr seit einem früheren Tag)."""
        r = regel("2026-12-02", "21:00", 210, jetzt="2026-12-03T00:30:00")
        self.assertTrue(r["vergessen"], r)

    def test_android_kein_alarm_nach_spaetem_kommen(self):
        """Die Hülle bekommt 0 (Alarm löschen) statt eines Zeitpunkts, der schon vorbei ist (sonst käme die Benachrichtigung sofort)."""
        self.assertEqual(regel("2026-12-03", "20:30", 10)["alarm"], [0])
        self.assertEqual(regel("2026-12-31", "23:00", 5)["alarm"], [0])
        self.assertEqual(regel("2026-12-03", "18:10", 5, {"regelzeit": [420, 1080]})["alarm"], [0])

    def test_android_alarm_nach_fruehem_kommen(self):
        """Android-Erinnerung nach frühem Kommen um 20:01 bzw. eine Minute nach eigenem Ende, auch am 29.02."""
        self.assertEqual(regel("2026-12-03", "07:00", 60)["alarm"], ["2026-12-03 20:01"])
        self.assertEqual(regel("2028-02-29", "07:00", 60)["alarm"], ["2028-02-29 20:01"])
        self.assertEqual(regel("2026-12-03", "08:00", 60, {"regelzeit": [420, 1080]})["alarm"], ["2026-12-03 18:01"])


# ---- Punkt 3: Übersicht, Karte Heute -------------------------------------------------------------------------------------------------
KARTE = """BODY.kinder = []; baue(`<div id="huelle"><nav><button id="fab"></button></nav><div id="stempel-banner"></div><main id="inhalt">${heuteKarte(stempelDaten, {soll_tag: 480}, {art: ""}, "Do 03.12.")}</main></div>`, BODY);
  stempelAnzeige();
  const name = b => (b.attrs["aria-label"] || text(b)).trim();
  const lesen = () => ({karte: [...BODY.querySelectorAll("#inhalt button")].map(b => ({text: text(b), name: name(b), klick: b.attrs["data-klick"] || "",
                          arg: b.attrs["data-arg"] || ""})),
                        fab: name(BODY.querySelector("#fab")), band: (BODY.querySelector("#b-gehen") ? name(BODY.querySelector("#b-gehen")) : "")});
  const r = {vorher: lesen()};
  __WEITER__
  return r;"""


def karte_heute(stempel_: dict, fest: str, weiter: str = "") -> dict:
    """Zeichnet die Karte Heute (heuteKarte) und die Stempel-Taste (stempelAnzeige); weiter läuft danach im selben Lauf und ergänzt r."""
    return oberflaeche(KARTE.replace("__WEITER__", weiter), fest, "#/start", stempel_, {"GET /stempel": stempel_}, {"gehen_hinweis_regelzeit": True})


@MIT_NODE
class PauseInDerKarteHeute(unittest.TestCase):
    """Bei laufender Uhr steht „Pause“ in der Karte Heute und bucht wie „Pause“ im Blatt (POST /stempel stop mit als_pause)."""

    UHR = laufend("2026-12-03", "08:00", 2 * 3600)
    JETZT = "2026-12-03T10:00:00"

    def test_pause_knopf_da(self):
        """Laufende Uhr: Karte Heute hat genau einen Knopf „Pause“."""
        r = karte_heute(self.UHR, self.JETZT)["vorher"]
        self.assertEqual([k["text"] for k in r["karte"]].count(PAUSE), 1, r["karte"])

    def test_pause_bucht_wie_im_blatt(self):
        """„Pause“ in der Karte bucht wie der Knopf im Blatt der Stempeluhr."""
        weiter = """const k = [...BODY.querySelectorAll("#inhalt button")].find(b => text(b) === "Pause");
  const posts = []; api = async (m, p, b) => { posts.push([m, p, b]); return {...stempelDaten, laeuft: false, ende: "2026-12-03T10:00", gebucht: "02:00", heute: {ho: "02:00", dst: ""}}; };
  if (k) { const args = k.attrs["data-arg"] ? JSON.parse(k.attrs["data-arg"]) : []; await window[k.attrs["data-klick"]](...args); }
  r.posts = posts;"""
        r = karte_heute(self.UHR, self.JETZT, weiter)
        stops = [b for m, p, b in r["posts"] if m == "POST" and p == "/stempel" and (b or {}).get("aktion") == "stop"]
        self.assertEqual(len(stops), 1, r["posts"])
        self.assertTrue(stops[0].get("als_pause"), stops[0])
        self.assertEqual(stops[0].get("ende"), "10:00")

    def test_ohne_laufende_uhr_keine_pause(self):
        """Ohne laufende Uhr kein Knopf „Pause“ in der Karte Heute."""
        r = karte_heute(KEINE_UHR, self.JETZT)["vorher"]
        self.assertNotIn(PAUSE, [k["text"] for k in r["karte"]])

    def test_uhr_seit_mitternacht_karte_zeichnet(self):
        """Uhr seit gestern 22:00 (über Mitternacht): Karte zeichnet ohne Fehler, die Knöpfe haben Namen."""
        r = karte_heute(laufend("2026-12-02", "22:00", 3 * 3600), "2026-12-03T01:00:00")["vorher"]
        self.assertTrue(all(k["name"] for k in r["karte"]), r["karte"])


@MIT_NODE
class NamenKarteUndLeiste(unittest.TestCase):
    """Der Kartenknopf öffnet das Blatt, die Stempel-Taste bucht sofort aus: Ihre Namen für Screenreader müssen sich unterscheiden."""

    UHR = laufend("2026-12-03", "08:00", 2 * 3600)
    JETZT = "2026-12-03T10:00:00"

    def blatt_knoepfe(self, r: dict) -> list:
        """Knöpfe der Karte, die das Blatt der Stempeluhr öffnen."""
        return [k for k in r["karte"] if k["klick"] == "stempelBlatt"]

    def test_kartenknopf_heisst_anders_als_die_taste(self):
        """Kartenknöpfe, die das Blatt der Stempeluhr öffnen, heißen für Screenreader anders als die Stempel-Taste."""
        r = karte_heute(self.UHR, self.JETZT)["vorher"]
        knoepfe = self.blatt_knoepfe(r)
        self.assertTrue(knoepfe, r["karte"])
        for k in knoepfe:
            self.assertNotEqual(k["name"], r["fab"], r)

    def test_band_heisst_anders_als_die_taste(self):
        """Auch „Gehen ›“ im Band öffnet nur das Blatt: nicht derselbe Name wie die Taste, die sofort bucht."""
        r = karte_heute(self.UHR, self.JETZT)["vorher"]
        self.assertTrue(r["band"])
        self.assertNotEqual(r["band"], r["fab"])

    def test_nach_dem_minutentakt_weiter_verschieden(self):
        """gehenLaufend hält die Uhrzeit aktuell und darf dabei den Namen der Karte nicht an die Taste angleichen."""
        r = karte_heute(self.UHR, self.JETZT, "takt(60); gehenLaufend(); r.nachher = lesen();")["nachher"]
        for k in self.blatt_knoepfe(r):
            self.assertNotEqual(k["name"], r["fab"], r)
        self.assertNotEqual(r["band"], r["fab"])

    def test_namen_in_der_karte_eindeutig(self):
        """Alle Knöpfe der Karte Heute haben verschiedene Namen."""
        r = karte_heute(self.UHR, self.JETZT)["vorher"]
        namen = [k["name"] for k in r["karte"]]
        self.assertEqual(len(namen), len(set(namen)), namen)


# ---- Punkt 15: Seite Tag ---------------------------------------------------------------------------------------------------------------
# Am leeren Tag blendet monat.css „+ neuer Eintrag“ und die Leiste aus (nach Kommen erscheinen sie ohne neues Zeichnen); das Ersatz-DOM kennt kein CSS.
REGEL_LEER = "#inhalt:has(.zeit-leer) :is(.eintrag-neu,#tag-knoepfe){display:none}"
SICHTBARE_KNOEPFE = r"""
  const leer = BODY.querySelector("#inhalt .zeit-leer");
  const versteckt = b => leer && (b.closest(".eintrag-neu") || b.closest("#tag-knoepfe"));
  return {knoepfe: [...BODY.querySelectorAll("#inhalt button")].filter(b => !versteckt(b))
    .map(b => ({text: text(b), klick: b.attrs["data-klick"] || "", arg: b.attrs["data-arg"] || ""}))};"""


def tag_seite_sichtbar(db, datum: str) -> dict:
    """Seite Tag wie tag_seite, aber nur die Knöpfe, die nach REGEL_LEER sichtbar bleiben."""
    j, k = kw_von(datum)
    w = ROUTE(db, bericht.woche(db, j, k, "hhmm", jetzt=JETZT))
    antworten = {f"GET /woche/{j}/{k}": w, f"GET /gleitzeit/verlauf/{j}": verlauf(j), f"GET /gleitzeit/verlauf/{datum[:4]}": verlauf(int(datum[:4])),
                 "GET /stempel": KEINE_UHR}
    return oberflaeche(f"""globalThis.getComputedStyle = () => __leer(); globalThis.scrollY = 0; globalThis.innerHeight = 800;
      await seiteZeichnen(seiteTag); {SICHTBARE_KNOEPFE}""", FEST, f"#/tag/{datum}", KEINE_UHR, antworten)


def eintrag_knoepfe(r: dict) -> list:
    """Texte der Knöpfe, die das Formular des Tages öffnen."""
    return [k["text"] for k in r["knoepfe"] if k["text"] in EINTRAG_KNOEPFE]


@MIT_NODE
class LeererTagEinKnopf(unittest.TestCase):
    """Leerer Tag: ein klarer Hauptknopf zum Eintragen, dazu höchstens „Stempeluhr“ (andere Funktion); kein zweiter Weg zum selben Blatt."""

    @classmethod
    def setUpClass(cls):
        """Leere Datenbank mit Regeln ab Werk."""
        cls.db = leere_db()

    @classmethod
    def tearDownClass(cls):
        """Setzt die Voreinstellungen zurück."""
        konfig.zuruecksetzen()

    def test_regel_blendet_aus(self):
        """Ohne die Regel in monat.css stünden „+ neuer Eintrag“ und „Bearbeiten“ neben dem Hauptknopf."""
        self.assertIn(REGEL_LEER, webtext.lesen("seiten/monat.css"))

    def test_heute_leer(self):
        """Heute leer: sichtbar nur ein Knopf zum Eintragen, „Heute eintragen“."""
        r = tag_seite_sichtbar(self.db, HEUTE)
        self.assertEqual(eintrag_knoepfe(r), ["Heute eintragen"], r["knoepfe"])

    def test_heute_leer_stempeluhr_bleibt(self):
        """Heute leer: „Stempeluhr“ bleibt genau einmal sichtbar."""
        r = tag_seite_sichtbar(self.db, HEUTE)
        self.assertEqual([k["text"] for k in r["knoepfe"]].count(STEMPELUHR), 1, r["knoepfe"])

    def test_gestern_leer(self):
        """Vergangener leerer Tag: nur „Für diesen Tag eintragen“."""
        r = tag_seite_sichtbar(self.db, "2026-11-20")
        self.assertEqual(eintrag_knoepfe(r), ["Für diesen Tag eintragen"], r["knoepfe"])

    def test_jahreswechsel_und_feiertag(self):
        """Neujahr 2027 (Feiertag, KW 53/2026) und 31.12.2026: kein Tag ohne Weg zum Eintragen, keiner mit mehreren."""
        for d in ("2027-01-01", "2026-12-31"):
            self.assertEqual(len(eintrag_knoepfe(tag_seite_sichtbar(self.db, d))), 1, d)

    def test_schaltjahr_und_wochenende(self):
        """29.02. und ein Samstag ohne Eintrag: je genau ein Knopf zum Eintragen."""
        for d in ("2028-02-29", "2026-11-28"):
            self.assertEqual(len(eintrag_knoepfe(tag_seite_sichtbar(self.db, d))), 1, d)


@MIT_NODE
class TagMitEintragBehaeltKnoepfe(unittest.TestCase):
    """Gegenprobe zu Punkt 15: Hat der Tag Einträge, bleiben „+ neuer Eintrag“ und „Bearbeiten“."""

    def test_mit_eintrag(self):
        """Tag mit Eintrag behält „+ neuer Eintrag“ und „Bearbeiten“."""
        r = zeichnen("seiteTag", f"#/tag/{HEUTE}", {"GET /woche/2026/48": woche_antwort(HEUTE_MIT_EINTRAG), "GET /gleitzeit/verlauf/2026":
                     {"jahr": 2026, "punkte": [], "plus_min": 0, "minus_min": 0}})
        texte = [k["text"] for k in r["knoepfe"]]
        self.assertIn("+ neuer Eintrag", texte)
        self.assertIn("Bearbeiten", texte)


# ---- Punkt 2: Seite Urlaub -------------------------------------------------------------------------------------------------------------
URLAUB = """Object.defineProperty(El.prototype, "isConnected", {get() { return true; }, configurable: true});
  zahlVorProzentFest = () => {};                  // Textknoten-Gang gibt es im Ersatz-DOM nicht; die Texte prüft hier niemand
  speicher.l = (k, v) => k === "ho_urlaub_ansicht" ? __ANSICHT__ : v;
  __VORHER__
  await seiteZeichnen(seiteUrlaub);
  const alle = BODY.alle(), pos = e => alle.indexOf(e);
  const titel = [...BODY.querySelectorAll("#inhalt h2, #inhalt h3, #inhalt summary")];
  const erst = re => titel.find(e => re.test(text(e)));
  const planen = [...BODY.querySelectorAll("#inhalt button, #inhalt a")].filter(b => text(b) === "Urlaub planen");
  const brueckenTitel = titel.filter(e => /^Brückentage\\b/.test(text(e)));
  const zeilen = [...BODY.querySelectorAll("#inhalt .bruecke")];
  // eingeklappt: in <details> ohne open, in einem Element mit hidden, oder Ziel eines Knopfs mit aria-expanded="false"
  const zu = [...BODY.querySelectorAll("[aria-expanded]")].filter(b => b.attrs["aria-expanded"] === "false" && b.attrs["aria-controls"]).map(b => b.attrs["aria-controls"]);
  const eingeklappt = e => { for (let p = e.parentElement; p instanceof El; p = p.parentElement) {
      if (p.tag === "details" && !("open" in p.attrs)) return true; if ("hidden" in p.attrs) return true; if (p.id && zu.includes(p.id)) return true; } return false; };
  const schalter = [...BODY.querySelectorAll("#inhalt summary, #inhalt [aria-expanded]")].filter(e => /Brückentage|Vorschl/.test(text(e) + " " + (e.attrs["aria-label"] || "")));
  return {planen: planen.map(pos), erholung: pos(erst(/^Erholungsurlaub/)), bruecken: brueckenTitel.map(pos), zeilen: zeilen.length,
          offen: zeilen.filter(e => !eingeklappt(e)).map(text), schalter: schalter.map(e => ({tag: e.tag, text: text(e)})), seite: text(BODY.querySelector("#inhalt"))};"""


def urlaub_seite(db, fest: str, hash_: str, jahre: tuple, konfig_: dict = None, vorher: str = "", ansicht: str = "einfach") -> dict:
    """Zeichnet seiteUrlaub in der Ansicht ansicht („einfach“ ab Werk oder „erweitert“), ohne andere gemerkte Werte, mit den echten Antworten GET /urlaub/<J> (Urlaubsstand und Brückentage ab dem Tag von fest) und GET /planung."""
    heute = date.fromisoformat(fest[:10])
    antworten = {f"GET /urlaub/{j}": {**bericht.urlaub_stand(db, j), "brueckentage": bericht.brueckentage(db, j, heute=heute),
                                      "kind_krank_vorgaben": konfig.kind_krank_vorgaben(j)} for j in jahre}
    antworten["GET /planung"] = {"zeitraeume": []}
    antworten = json.loads(json.dumps(antworten, default=str))
    return oberflaeche(URLAUB.replace("__VORHER__", vorher).replace("__ANSICHT__", json.dumps(ansicht)), fest, hash_, KEINE_UHR, antworten, konfig_)


@MIT_NODE
class UrlaubPlanenOben(unittest.TestCase):
    """„Urlaub planen“ direkt unter Erholungsurlaub, vor den Brückentagen; außer den besten 3 sind die Vorschläge ab Werk eingeklappt."""

    # Juni: mehr als 3 künftige Vorschläge 2026 (im Dezember gibt es nur noch 3, die seit dem Auffüllen vom 06.12.2026 alle oben stehen,
    # dann entfällt „Alle Vorschläge“ zu Recht)
    FEST = "2026-06-01T10:00:00"

    @classmethod
    def setUpClass(cls):
        """Leere Datenbank mit Regeln ab Werk; die Seite einmal gezeichnet."""
        cls.db = leere_db()
        cls.r = urlaub_seite(cls.db, cls.FEST, "#/urlaub/2026", (2026, 2027))

    @classmethod
    def tearDownClass(cls):
        """Setzt die Voreinstellungen zurück."""
        konfig.zuruecksetzen()

    def test_vorschlaege_vorhanden(self):
        """Voraussetzung: Es gibt Brückentage-Vorschläge (sonst prüfen die übrigen Tests nichts)."""
        self.assertGreater(self.r["zeilen"], 0, self.r["seite"][:500])

    def test_planen_vor_den_brueckentagen(self):
        """„Urlaub planen“ steht auf der Seite vor den Brückentagen."""
        r = self.r
        self.assertTrue(r["planen"], r["seite"][:500])
        self.assertTrue(r["bruecken"])
        self.assertLess(min(r["planen"]), min(r["bruecken"]), r)

    def test_planen_nach_erholungsurlaub(self):
        """„Urlaub planen“ steht nach der Überschrift Erholungsurlaub."""
        self.assertGreater(min(self.r["planen"]), self.r["erholung"], self.r)

    def test_brueckentage_ab_werk_eingeklappt(self):
        """Ab Werk sind nur die besten 3 Vorschläge sichtbar, „Alle Vorschläge“ ist eingeklappt (Entscheidung des Entwicklers 05.12.2026)."""
        self.assertLessEqual(len(self.r["offen"]), 3, "mehr als die besten 3 sichtbar, obwohl „Alle Vorschläge“ ab Werk eingeklappt ist")
        self.assertGreater(self.r["zeilen"], len(self.r["offen"]), "keine eingeklappte Liste „Alle Vorschläge“")

    def test_schalter_fuer_tastatur_und_screenreader(self):
        """Aufklappen über <summary> oder einen Knopf mit aria-expanded, der „Brückentage“ nennt."""
        self.assertTrue(self.r["schalter"], self.r)
        self.assertTrue(all(s["tag"] in ("summary", "button") for s in self.r["schalter"]), self.r["schalter"])

    def test_erweiterte_ansicht_ebenso(self):
        """Erweiterte Ansicht: Knopf ebenso nach Erholungsurlaub und vor den Brückentagen."""
        r = urlaub_seite(leere_db(), self.FEST, "#/urlaub/2026", (2026, 2027), ansicht="erweitert")
        self.assertTrue(r["planen"] and r["bruecken"], r["seite"][:300])
        self.assertLess(min(r["planen"]), min(r["bruecken"]))
        self.assertGreater(min(r["planen"]), r["erholung"])
        self.assertLessEqual(len(r["offen"]), 3)

    def test_teilzeit_weniger_urlaubstage(self):
        """Weniger Urlaubstage (20, etwa Teilzeit): Reihenfolge gleich."""
        db = leere_db()
        konfig.setzen({"urlaub_tage": 20})
        r = urlaub_seite(db, self.FEST, "#/urlaub/2026", (2026, 2027))
        self.assertTrue(r["planen"] and r["bruecken"], r["seite"][:300])
        self.assertLess(min(r["planen"]), min(r["bruecken"]))
        self.assertLessEqual(len(r["offen"]), 3)

    def test_ohne_planung_kein_knopf_kein_fehler(self):
        """Modul Urlaubsplanung aus: kein „Urlaub planen“, Seite zeichnet trotzdem."""
        r = urlaub_seite(leere_db(), self.FEST, "#/urlaub/2026", (2026, 2027), {"module_aus": ["planung"]})
        self.assertEqual(r["planen"], [])
        self.assertIn("Erholungsurlaub", r["seite"])

    def test_vergangenes_jahr_ohne_knopf(self):
        """Blättern nach 2025: kein „Urlaub planen“ (das Blatt plant immer ab heute), in beiden Ansichten."""
        for ansicht in ("einfach", "erweitert"):
            r = urlaub_seite(leere_db(), self.FEST, "#/urlaub/2025", (2025, 2026, 2027), vorher="jahr = 2025;", ansicht=ansicht)
            self.assertIn("Erholungsurlaub 2025", r["seite"])
            self.assertEqual(r["planen"], [], ansicht)

    def test_folgejahr_mit_knopf(self):
        """Blättern nach 2027 (Jahreswechsel voraus): „Urlaub planen“ bleibt."""
        r = urlaub_seite(leere_db(), self.FEST, "#/urlaub/2027", (2026, 2027, 2028), vorher="jahr = 2027;")
        self.assertIn("Erholungsurlaub 2027", r["seite"])
        self.assertTrue(r["planen"], r["seite"][:300])

    def test_januar_ein_jahr_schaltjahr(self):
        """Januar 2028 (Schaltjahr, nur eine Karte Brückentage): ebenso."""
        r = urlaub_seite(leere_db(), "2028-01-10T10:00:00", "#/urlaub/2028", (2028,))
        self.assertTrue(r["planen"] and r["bruecken"], r["seite"][:300])
        self.assertLess(min(r["planen"]), min(r["bruecken"]))
        self.assertLessEqual(len(r["offen"]), 3)


class BrueckentageZustandGemerkt(unittest.TestCase):
    """Auf- oder Zuklappen merkt die Seite (lokaler Speicher wie die Ansicht „Einfach/Erweitert“); die Hilfe nennt das Aufklappen."""

    def test_urlaub_js_merkt_den_zustand(self):
        """urlaub.js gibt „Alle Vorschläge“ einen Schlüssel in data-merken; anlauf.js schreibt ihn beim Auf- und Zuklappen in den Speicher."""
        js = webtext.ohne_kommentare(webtext.lesen("seiten/urlaub.js"))
        schluessel = dict(re.findall(r"const (\w+) = [\"'`]([^\"'`]*)[\"'`]", js))        # Schlüssel auch als Konstante (Clean Code)
        namen = re.findall(r"data-merken=\"\$\{(\w+)\}\"", js)
        self.assertTrue(any(re.search("br(ue|ü)ck", schluessel.get(n, "")) for n in namen), f"kein gemerkter Zustand der Brückentage: {namen}")
        self.assertIn("speicher.s(k, ev.target.open", webtext.lesen("anlauf.js"))

    def test_hilfe_nennt_aufklappen(self):
        """Hilfe „brueckentage“ nennt das Auf- bzw. Einklappen."""
        zeile = re.search(r"^  brueckentage: \{titel:.*$", webtext.lesen("seiten/hilfe.js"), re.M)
        self.assertIsNotNone(zeile)
        self.assertRegex(zeile.group(0), r"(?i)aufklapp|eingeklappt|zugeklappt")


if __name__ == "__main__":
    unittest.main()
