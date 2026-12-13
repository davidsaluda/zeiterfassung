# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zur UX-Prüfung vom 05.12.2026 (Punkte 7, 8, 9, 10, 11, 14), unabhängig vom bauenden Team geschrieben, nur aus dem Auftrag.

 7) Erster Start: Solange die Einrichtung offen ist, keine Salden und Warnungen (Saldo dieser Woche, Quote-Ampel, Zu tun), nur Assistent und Karte Heute.
    Rechenkern: Ob der Saldo der Woche wie das Gleitzeit-Konto erst ab dessen Beginn zählt, ist eine offene Entscheidung des Entwicklers
    (OPTIMIERUNG.md, „Blockiert“; KW 49/2026, Fr 04.12.: leere Datenbank Woche −40:00 bei Konto 00:00, erster Eintrag Mi 02.12. −32:00 bei
    Konto −16:00). Hier stehen nur die Fälle, in denen beide schon gleich sind (Regressionsschutz).
 8) Zu tun: je Eintrag ein Hauptknopf, „Später“ und „Nicht mehr zeigen“ bleiben erreichbar (kompakt); die Quote-Warnung steht nur einmal (Zu tun oder Ampel).
 9) Woche: die Tage stehen vor der Gleitzeit-Grafik (oder die Grafik ist eingeklappt).
10) Synchronisieren: ohne Einrichtung zuerst die Einrichtung (Passwort), dann die Geräte; ein gesperrtes „Jetzt synchronisieren“ nennt seinen Grund
    sichtbar über aria-describedby.
11) Jahr: Monate vor Beginn der Erfassung stehen in einer einzigen Zeile.
14) Export: höchstens ein Knopf „Heute“; der Hinweis auf den Monatsnachweis nennt den Reiter, keinen Menüpfad. Wege einheitlich über weg().
Dazu Schutz der Route PUT /api/einrichtung (Regressionsschutz: Der Auftrag bringt keine neue Route).

Die Oberfläche läuft in Node mit allen Skripten (Ersatz-DOM aus test_gegen_taglive), die Übersicht mit Antworten des echten Dienstes (web_start, Wegwerf-
Ordner), Woche mit bericht.woche aus einer frischen Datenbank. Alle Werte sind erfunden. Nicht per Unittest geprüft: Breite der Monatsbalken (CSS,
Design-Prüfung), Zahl am Symbol der Übersicht, Design-Zustände in pruef_design.mjs."""
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HIER, os.path.join(HIER, "..", "app"), os.path.join(HIER, "..", "mobil", "web")]
import webtext  # noqa: E402
import test_gegen_geraete_2911 as geraete  # noqa: E402  (nur der Dienst im Wegwerf-Ordner)
from test_gegen_taglive import KEINE_UHR, oberflaeche  # noqa: E402  (nur Hilfsfunktionen)
from test_ui_auswertung import export_api  # noqa: E402  (nur erfundene Antworten)
from tests.vorlage import frisch, standard_db  # noqa: E402
from daten import konfig, stempel  # noqa: E402
from kern import bericht, woche as wo  # noqa: E402
from routen.routen_bericht import BerichtRouten  # noqa: E402

from test_bereiche import SEITEN_ALLE  # noqa: E402  (nur die Liste der Seiten; SEITEN steht in anlauf.js, das der Ersatz-DOM nicht lädt)

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")

# ---- Namen und Texte: an den Bau anpassen ------------------------------------------------------------------------------------------
SALDO_WOCHE = "Saldo dieser Woche"            # Zeile der Kachel „Diese Woche“
AMPEL_WOERTER = ("Büro-Zeit nötig", "Nicht zu halten")   # Wörter der Quote-Ampel (gelb, rot)
VOR_BEGINN = "vor Beginn der Erfassung"
HEUTE_KNOPF = "Heute"
MONATSKUERZEL = ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"]
MONATE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"]
TRENNER = ("→", "›")                          # Zeichen, die in Wegen vorkommen; einheitlich heißt: nur das aus WEG_TRENNER
SALDO_MINUS = 'class="saldo minus"'           # Saldo unter null (saldoKlasse)
ZUTUN_SPAETER, ZUTUN_AUS = "zutunSpaeter", "zutunAus"   # Aktionen „Später“ und „Nicht mehr zeigen“
MENUE_AUSLOESER = re.compile(r'<button\b[^>]*(?:aria-haspopup|aria-expanded|aria-label="[^"]*(?:Mehr|Weitere)[^"]*")[^>]*>|<summary\b|>\s*(?:⋯|…|\.\.\.)\s*<')
GERAET_ZEILE = 'class="sync-geraet"'          # Zeile eines anderen Geräts in der Liste
# Gewollt von Hand geschrieben: meint den Weg in der Windows- oder Android-App, nicht am Server (test_webapp hält ihn fest).
WEG_IN_ANDERER_APP = {("seiten/einstellungen_geraete.js", "Daten → Synchronisieren")}
# -------------------------------------------------------------------------------------------------------------------------------------
KEINE_ANTWORT = re.compile(r"keine Antwort: GET (\S+)")
VERSUCHE = 30                                 # so viele fehlende Antworten holt uebersicht() nach, dann gibt es auf


def ohne_tags(html: str) -> str:
    """Sichtbarer Text ohne Tags und ohne Texte nur für Screenreader (class="sr"), Leerraum zusammengefasst."""
    html = re.sub(r'<span class="sr">.*?</span>', "", html, flags=re.S)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).replace(" ", " ").strip()


def ohne_eingeklappt(html: str) -> str:
    """HTML ohne Inhalte, die erst auf Wunsch erscheinen: <details> (ohne summary), Elemente mit hidden oder popover."""
    html = re.sub(r"<details\b[^>]*>(?:\s*<summary\b.*?</summary>)?.*?</details>", "", html, flags=re.S)
    return re.sub(r"<(\w+)\b[^>]*\s(?:hidden|popover)(?:=\"[^\"]*\")?[^>]*>.*?</\1>", "", html, flags=re.S)


# ==== 7) Rechenkern: Saldo der Woche wie das Konto ===================================================================================

class WochensaldoWieKonto(unittest.TestCase):
    """Saldo der Woche bis heute = Konto am Ende (heute bzw. Sonntag) − Konto am Sonntag davor, wo beide heute schon übereinstimmen."""

    def setUp(self):
        """Regeln ab Werk, danach wieder ab Werk."""
        self.db = standard_db(self)

    def pruefen(self, montag: date, jetzt: datetime):
        """Vergleicht saldo_min der Woche von montag mit der Differenz des Kontos; liefert die Antwort."""
        j, kw, _ = montag.isocalendar()
        w = bericht.woche(self.db, j, kw, "hhmm", jetzt=jetzt)
        ende = min(montag + timedelta(days=6), jetzt.date())
        erwartet = wo.konto(self.db, ende) - wo.konto(self.db, montag - timedelta(days=1))
        self.assertEqual(w["saldo_min"], erwartet, f"Saldo der Woche {w['saldo_min']} gegen Konto-Differenz {erwartet}")
        return w

    def test_erster_eintrag_montag_unveraendert(self):
        """Beginnt die Erfassung am Montag, bleibt alles wie bisher (Regressionsschutz)."""
        for t in range(5):
            self.db.tag_setzen(date(2026, 11, 30) + timedelta(days=t), 450, 0, "", "")
        w = self.pruefen(date(2026, 11, 30), datetime(2026, 12, 4, 18, 0))
        self.assertEqual(w["saldo_min"], -150)

    def test_mit_startwerten_ab_mittwoch(self):
        """Startwerte „ab“ Mi 02.12.2026: Mo und Di sind vor Beginn (heute schon so)."""
        self.db.startwerte_setzen({"ab": "2026-12-02", "ho_min": 0, "dst_min": 0, "urlaub": 0, "gleittage": 0, "krank": 0, "kind_krank": 0,
                                   "gleitzeit_min": 0, "freizeit_min": 0}, sichern=False)
        self.db.tag_setzen(date(2026, 12, 2), 480, 0, "", "")
        self.pruefen(date(2026, 11, 30), datetime(2026, 12, 4, 18, 0))


# ==== Oberfläche: Übersicht mit Antworten des echten Dienstes =========================================================================

def _dienst_antworten(ordner: str, pfade: set, einrichtung: str, demo: bool) -> dict:
    """Startet web_start im Ordner, setzt Einrichtung bzw. Demo und holt die GET-Antworten zu pfade (ohne /api). Rückgabe {„GET /pfad“: JSON}."""
    import web_start
    umgebung = ("HO_PLATTFORM", "HO_DATEN", "HO_SICHERUNG_ZIEL", "HO_SICHERUNG_ART", "HO_DEMO_SAMEN")
    alt = {k: os.environ.get(k) for k in umgebung}
    os.environ["HO_DEMO_SAMEN"] = "gegentest-ux-0512"
    keks = "ho_demo=1" if demo else ""
    antworten = {}
    web_start.starten(ordner)
    try:
        if einrichtung:
            web_start.anfrage("PUT", "/api/einrichtung", "application/json", "", json.dumps({"stand": einrichtung}).encode())
        if demo:
            web_start.anfrage("POST", "/api/demo", "application/json", "", b"{}")
        for p in pfade:
            status, _, inhalt = web_start.anfrage("GET", "/api" + p, "", keks)
            if status == 200:
                antworten["GET " + p] = json.loads(inhalt)
    finally:
        web_start.beenden()
        for k, v in alt.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    return antworten


UEBERSICHT_PFADE = {"/einrichtung", "/profile", "/demo", "/gleitzeit", "/stempel", "/heute", "/zutun", "/jahreswechsel", "/quote/ampel", "/konfig"}


def uebersicht(einrichtung: str = "", demo: bool = False, ersetzen: dict = None) -> str:
    """HTML von seiteStart() (heute, 10:30) einer leeren App im Browser; einrichtung „fertig“/„uebersprungen“ schließt den Erststart ab, demo schaltet
    die Demo ein; ersetzen überschreibt Antworten („GET /pfad“). Fehlende Antworten holt die Funktion beim Dienst nach (auch beim Fehlschlag)."""
    konfig.zuruecksetzen()
    h = date.today()
    kj, kw, _ = h.isocalendar()
    pfade = set(UEBERSICHT_PFADE) | {f"/monat/{h.year}/{h.month}", f"/jahr/{h.year}", f"/horest/{h.year}/{h.month}", f"/woche/{kj}/{kw}", f"/krank/{h.year}"}
    aufruf = """const MISS = []; const __api = api;
      api = async (m, p, b) => { if (m === 'GET' && ANTWORT[m + ' ' + p] === undefined) MISS.push(p); return __api(m, p, b); };
      const html = await seiteStart(); return {html, miss: MISS};"""
    with tempfile.TemporaryDirectory(prefix="gegen-ux-0512-", ignore_cleanup_errors=True) as ordner:
        try:
            for _ in range(VERSUCHE):
                antworten = {**_dienst_antworten(os.path.join(ordner, "d"), pfade, einrichtung, demo), **(ersetzen or {})}
                try:
                    r = oberflaeche(aufruf, f"{h.isoformat()}T10:30:00", "#/start", KEINE_UHR, {**antworten, "GET /stempel": KEINE_UHR}, {"module_aus": []})
                    neu = set(r["miss"]) - pfade
                except AssertionError as e:
                    neu = set(KEINE_ANTWORT.findall(str(e))) - pfade
                    if not neu:
                        raise
                    r = None
                if not neu:
                    return r["html"]
                pfade |= neu
            raise AssertionError(f"Übersicht braucht immer neue Antworten: {sorted(pfade)}")
        finally:
            konfig.zuruecksetzen()


@MIT_NODE
class ErststartRuhig(unittest.TestCase):
    """7) Solange der Erststart offen ist: Assistent und Karte Heute, aber kein Saldo, keine Ampel, kein „Zu tun“."""

    @classmethod
    def setUpClass(cls):
        """Zeichnet die Übersicht einmal mit offener Einrichtung."""
        cls.html = uebersicht()

    def test_assistent_und_heute_sichtbar(self):
        self.assertIn('id="einrichtung"', self.html)
        self.assertIn("Erster Start", self.html)
        self.assertIn("heute-karte", self.html)

    def test_kein_saldo_der_woche(self):
        self.assertNotIn(SALDO_WOCHE, self.html)

    def test_keine_quote_ampel(self):
        for wort in AMPEL_WOERTER:
            self.assertNotIn(wort, self.html, wort)

    def test_kein_zu_tun(self):
        self.assertNotIn('id="zutun"', self.html)

    def test_kein_negativer_saldo(self):
        """Unabhängig vom Wochentag: kein Saldo unter null (an Arbeitstagen auch nicht „Saldo heute“)."""
        self.assertNotIn(SALDO_MINUS, self.html)


@MIT_NODE
class NachDemErststart(unittest.TestCase):
    """7) Nach „Fertig“, nach „Überspringen“ und in der Demo kommt die volle Übersicht wieder (Regressionsschutz)."""

    def test_nach_fertig_volle_uebersicht(self):
        html = uebersicht("fertig")
        self.assertNotIn('id="einrichtung"', html)
        self.assertIn("Diese Woche", html)
        self.assertIn("heute-karte", html)

    def test_nach_ueberspringen_volle_uebersicht(self):
        html = uebersicht("uebersprungen")
        self.assertNotIn('id="einrichtung"', html)
        self.assertIn("Diese Woche", html)

    def test_demo_volle_uebersicht(self):
        html = uebersicht(demo=True)
        self.assertNotIn('id="einrichtung"', html)
        self.assertIn("Diese Woche", html)


# ==== 8) Zu tun ========================================================================================================================

def zutun_eintrag(i: str, stufe: str = "gelb", **mehr) -> dict:
    """Erfundener Eintrag von GET /api/zutun mit Knopf zu einer Seite der App."""
    return {"id": i, "stufe": stufe, "text": f"Eintrag {i}", "knopf": "Ansehen", "ziel": "#/urlaub", **mehr}


def zutun_html(eintraege: list) -> str:
    """HTML von zutunKarte für die Einträge (alle Skripte, nichts gemerkt)."""
    return oberflaeche(f"return zutunKarte({json.dumps({'eintraege': eintraege})});", "2026-12-05T10:30:00", "#/start", KEINE_UHR, {"GET /stempel": KEINE_UHR})


def zeilen(html: str) -> list:
    """Die <li> der Karte „Zu tun“."""
    return re.findall(r"<li\b.*?</li>", html, re.S)


@MIT_NODE
class ZutunKompakt(unittest.TestCase):
    """8) Je Eintrag ein Hauptknopf sichtbar; „Später“ und „Nicht mehr zeigen“ bleiben erreichbar, aber kompakt (eingeklappt oder als Menü)."""

    @classmethod
    def setUpClass(cls):
        """Drei gelbe Einträge und ein roter, wie auf dem Bild der Prüfung."""
        cls.html = zutun_html([zutun_eintrag("a"), zutun_eintrag("b"), zutun_eintrag("c"), zutun_eintrag("d", "rot")])

    def test_vier_eintraege(self):
        self.assertEqual(len(zeilen(self.html)), 4)

    def test_hoechstens_ein_hauptknopf_je_eintrag(self):
        for li in zeilen(self.html):
            with self.subTest(li[:60]):
                self.assertLessEqual(len(re.findall(r'class="[^"]*\bprim\b', li)), 1)

    def test_hoechstens_ein_hauptknopf_je_karte(self):
        """Design-Fund D1 (12.12.2026): Nur der erste rote Eintrag bekommt den Hauptknopf, die anderen Ziele sind Nebenknöpfe; sonst stehen bis zu fünf blaue Vollknöpfe in der Karte."""
        self.assertEqual(len(re.findall(r'class="[^"]*\bprim\b', self.html)), 1)
        self.assertRegex(self.zeile("d"), r'class="btn prim"')

    def test_erlaubnis_zeile_ohne_hauptknopf(self):
        """Die Zeile „Einstellung öffnen“ (Android-Erlaubnis) steht neben einem roten Eintrag: sonst zwei Hauptknöpfe in der Karte."""
        self.assertNotIn('class="prim"', webtext.block(webtext.lesen("seiten/start.js"), "function zutunErlaubnis("))

    def test_ohne_roten_eintrag_kein_hauptknopf(self):
        html = zutun_html([zutun_eintrag("a"), zutun_eintrag("b")])
        self.assertNotRegex(html, r'class="[^"]*\bprim\b')

    def test_sichtbar_hoechstens_zwei_bedienelemente(self):
        """Sichtbar: Hauptknopf und höchstens ein Knopf für weitere Wahl („⋯“); vorher drei Knöpfe je Eintrag (9 für 3)."""
        for li in zeilen(self.html):
            with self.subTest(li[:60]):
                sichtbar = ohne_eingeklappt(li)
                self.assertLessEqual(len(re.findall(r"<(?:button|a)\b", sichtbar)), 2, ohne_tags(sichtbar))

    def zeile(self, i: str) -> str:
        """Das <li> des Eintrags i."""
        return next(li for li in zeilen(self.html) if f'data-zutun="{i}"' in li)

    def test_spaeter_und_nicht_mehr_zeigen_erreichbar(self):
        """Beide Aktionen stehen im Eintrag (auch eingeklappt) oder hinter einem Menü-Knopf, der sein Blatt erst beim Tippen baut."""
        for i in "abc":
            with self.subTest(i):
                li = self.zeile(i)
                if not MENUE_AUSLOESER.search(li):
                    self.assertIn(f'data-klick="{ZUTUN_SPAETER}"', li)
                    self.assertIn(f'data-klick="{ZUTUN_AUS}"', li)

    def test_rot_ohne_nicht_mehr_zeigen(self):
        li = self.zeile("d")
        self.assertNotIn(f'data-klick="{ZUTUN_AUS}"', li)
        if not MENUE_AUSLOESER.search(li):
            self.assertIn(f'data-klick="{ZUTUN_SPAETER}"', li)

    def test_ohne_eintraege_keine_karte(self):
        self.assertEqual(zutun_html([]), "")


AMPEL = {"stufe": "gelb", "noetig": "27:12", "grenze": "80", "geplant_min": 0, "jahr": {"stufe": "gelb", "noetig": "120:00", "grenze": "80", "geplant_min": 0}}


@MIT_NODE
class QuoteNurEinmal(unittest.TestCase):
    """8) Die Quote-Warnung steht auf der Übersicht nur einmal: entweder als Eintrag in „Zu tun“ oder als Ampel, nicht beides."""

    def html(self, ampel=AMPEL):
        """Übersicht nach der Einrichtung mit Quote-Einträgen in „Zu tun“ (Monat und Jahr), einem anderen Eintrag und der Ampel."""
        zt = {"eintraege": [zutun_eintrag("quote-monat", text="Homeoffice im Dezember droht über 80 %. 4 Büro-Tage nötig.", ziel="#/horest"),
                            zutun_eintrag("quote-grenze", text="Prognose 2026 über 80 % Homeoffice.", ziel="#/jahr"), zutun_eintrag("urlaub-planen")]}
        return uebersicht("fertig", ersetzen={"GET /zutun": zt, "GET /quote/ampel": ampel})

    def test_monat_einmal(self):
        html = self.html()
        self.assertEqual(html.count('data-zutun="quote-monat"') + html.count('data-ampel="monat"'), 1)

    def test_jahr_einmal(self):
        html = self.html()
        self.assertEqual(html.count('data-zutun="quote-grenze"') + html.count('data-ampel="jahr"'), 1)

    def test_andere_eintraege_bleiben(self):
        self.assertIn('data-zutun="urlaub-planen"', self.html())

    def test_ohne_ampel_bleibt_der_eintrag(self):
        """Ohne sichtbare Ampel (Stufe leer) muss die Warnung in „Zu tun“ stehen bleiben, sonst fehlte sie ganz."""
        html = self.html({"stufe": ""})
        self.assertIn('data-zutun="quote-monat"', html)


# ==== 9) Woche: Tage vor der Grafik =====================================================================================================

@MIT_NODE
class WocheTageZuerst(unittest.TestCase):
    """9) Auf der Seite Woche stehen die 7 Tage vor dem Gleitzeit-Verlauf, oder der Verlauf ist eingeklappt."""

    @classmethod
    def setUpClass(cls):
        """KW 47/2026 mit zwei Bürotagen, heute Mi 18.11.2026 12:00, Verlauf mit Punkten."""
        konfig.zuruecksetzen()
        db = frisch()
        for t in (16, 17):
            db.tag_setzen(date(2026, 11, t), 0, 480, "", "")
        jetzt = datetime(2026, 11, 18, 12, 0)
        w = stempel.mit_eintraegen(db, bericht.woche(db, 2026, 47, "hhmm", jetzt=jetzt), "hhmm")
        verlauf = BerichtRouten._verlauf_antwort(db, jetzt.date(), date(2026, 11, 2), jetzt.date())
        antworten = json.loads(json.dumps({"GET /woche/2026/47": w, "VERLAUF": verlauf}, default=str))
        aufruf = """api = async (m, p) => { const a = p.startsWith('/gleitzeit/verlauf') ? ANTWORT.VERLAUF : ANTWORT[m + ' ' + p];
        if (a === undefined) throw new Error('keine Antwort: ' + m + ' ' + p); return JSON.parse(JSON.stringify(a)); };
        globalThis.getComputedStyle = () => __leer(); return await seiteWoche();"""
        cls.html = oberflaeche(aufruf, "2026-11-18T12:00:00", "#/woche/2026-11-18", KEINE_UHR, {**antworten, "GET /stempel": KEINE_UHR})
        konfig.zuruecksetzen()

    def test_verlauf_ist_da(self):
        """Voraussetzung: ohne Verlauf sagte die Reihenfolge nichts."""
        self.assertIn("gz-verlauf", self.html)

    def test_sieben_tage(self):
        """Seit D19 (Plan 09.12.2026) stehen Sa und So ohne Eintrag als eine Zeile „Wochenende“ (data-d = Samstag): sechs Zeilen für sieben Tage."""
        self.assertEqual(len(set(re.findall(r'class="[^"]*\btag\b[^"]*"[^>]*data-d="([\d-]+)"', self.html))), 6)
        self.assertIn(">Wochenende</span>", self.html)

    def test_tage_vor_dem_verlauf(self):
        erster_tag = self.html.index('data-d="2026-11-16"')
        verlauf = self.html.index("gz-verlauf")
        eingeklappt = re.search(r"<details\b(?:(?!</details>).)*gz-verlauf", self.html, re.S)
        self.assertTrue(erster_tag < verlauf or eingeklappt, "Die Tage stehen unter dem Gleitzeit-Verlauf")


# ==== 10) Synchronisieren =============================================================================================================

def sync_stand(plattform: str, passwort: bool, eingerichtet: bool) -> dict:
    """Erfundene Antwort von GET /api/abgleich (Form wie sync.stand und routen_sync._sync_stand) mit zwei anderen Geräten."""
    geraet = lambda n, k: {"name": f"abgleich-{k * 8}.zsich", "kurz": k * 6, "erstellt": "2026-12-04T09:00:00", "app": "", "eigener_name": n,  # noqa: E731
                          "fassung": "android", "modell": "", "alt": False, "abgemeldet": False, "veraltet": False}
    return {"plattform": plattform, "fern": False, "stand": 1, "ziel": {"eingerichtet": eingerichtet, "art": "server" if eingerichtet else ""},
            "passwort": passwort, "auto": False, "letzter": None, "konflikte": [], "modul_aus": False, "letzter_offen": False, "allein": False,
            "geraete_aktiv": 3, "geraete_weg": 0, "andere_geraete": [geraet("Diensthandy", "a"), geraet("Tablet", "b")], "veraltet_tage": 60,
            "wiederholen": [60, 300], "dieses_geraet": {"name": "abgleich-cccccccc.zsich", "kurz": "cccccc", "eigener_name": "", "fassung": plattform,
                                                         "modell": "", "name_max": 40}, "github": None}


def sync_seite(stand: dict) -> dict:
    """Zeichnet die Seite Synchronisieren; liefert HTML der Karte und Angaben zum Knopf „Jetzt synchronisieren“ (gesperrt, Grund über aria-describedby)."""
    aufruf = """beschriften = () => {};   // Ersatz-DOM ohne TreeWalker; beschriften setzt nur Rollen und Namen von Feldern
      await seiteZeichnen(seiteSync); const box = BODY.querySelector('#sync-karte');
      const k = box.querySelector('[data-klick="syncJetzt"]'), ref = k ? (k.getAttribute('aria-describedby') || '') : '';
      const gruende = ref.split(/\\s+/).filter(Boolean).map(id => BODY.querySelector('#' + id)).map(e => e ? text(e) : null);
      return {html: box.innerHTML, knopf: !!k, gesperrt: !!k && k.hasAttribute('disabled'), ref, gruende};"""
    return oberflaeche(aufruf, "2026-12-05T10:30:00", "#/sync", KEINE_UHR, {"GET /abgleich": stand, "GET /stempel": KEINE_UHR})


@MIT_NODE
class SyncEinrichtungZuerst(unittest.TestCase):
    """10) Ohne Passwort steht die Einrichtung über der Geräteliste, und der gesperrte Knopf sagt warum."""

    def test_server_passwort_vor_geraeten(self):
        html = sync_seite(sync_stand("server", False, True))["html"]
        self.assertIn('id="sync-pw1"', html)
        self.assertIn(GERAET_ZEILE, html)
        self.assertLess(html.index('id="sync-pw1"'), html.index(GERAET_ZEILE))

    def test_gesperrt_mit_grund(self):
        for plattform in ("server", "browser"):
            with self.subTest(plattform):
                r = sync_seite(sync_stand(plattform, False, plattform == "server"))
                self.assertTrue(r["knopf"] and r["gesperrt"], "Voraussetzung: Knopf da und gesperrt")
                self.assertTrue(r["ref"], "gesperrter Knopf ohne aria-describedby")
                self.assertTrue(r["gruende"] and all(r["gruende"]), f"aria-describedby zeigt ins Leere: {r['ref']}")

    def test_grund_ist_sichtbar(self):
        """Der Grund steht als Text in der Karte, nicht nur für Screenreader."""
        r = sync_seite(sync_stand("server", False, True))
        self.assertTrue(r["ref"], "gesperrter Knopf ohne aria-describedby")
        for i in r["ref"].split():
            with self.subTest(i):
                self.assertNotRegex(r["html"], rf'<[^>]*class="[^"]*\bsr\b[^"]*"[^>]*id="{i}"|<[^>]*id="{i}"[^>]*class="[^"]*\bsr\b')

    def test_bereit_nicht_gesperrt(self):
        r = sync_seite(sync_stand("server", True, True))
        self.assertTrue(r["knopf"])
        self.assertFalse(r["gesperrt"])
        self.assertTrue(all(r["gruende"]), "aria-describedby zeigt ins Leere")


# ==== 11) Jahr ==========================================================================================================================

NULL_SUMME = {"quote": None, "ho_tage": 0, "dst_tage": 0, "urlaub": 0, "soll_tage": 0, "krank": 0}
NULL_TEXT = {"quote": "–", "ho": "00:00", "dst": "00:00", "ist": "00:00"}


def jahr_antwort(vor: int) -> dict:
    """Erfundene Antwort von GET /jahr/2026: die ersten vor Monate vor „Erfassung gültig ab“, danach je ein Büro-Tag."""
    start = {"ab": f"2026-{vor + 1:02d}-15", "ho_min": 0, "dst_min": 0, "urlaub": 0, "gleittage": 0, "krank": 0, "kind_krank": 0} if vor else None
    if vor == 12:
        start["ab"] = "2027-01-01"
    monate = [{"monat": m, "name": n, "rot": False, "vor_beginn": m <= vor,
               "summe": NULL_SUMME if m <= vor else {**NULL_SUMME, "quote": 0, "dst_tage": 1, "soll_tage": 20},
               "text": NULL_TEXT if m <= vor else {**NULL_TEXT, "quote": "0,00 %", "dst": "08:00", "ist": "08:00"}}
              for m, n in enumerate(MONATE, 1)]
    return {"jahr": 2026, "monate": monate, "rot": False, "gesamt": {**NULL_SUMME, "quote": 0, "dst_tage": 12 - vor, "start": start},
            "text": {"quote": "0,00 %", "ho": "00:00", "dst": "08:00", "ist": "08:00"}}


def jahr_seite(vor: int, modus: str = "grenze") -> str:
    """HTML von seiteJahr() für 2026 (heute 15.06.2026)."""
    aufruf = """api = async (m, p) => { if (p.startsWith('/gleitzeit/verlauf')) return {jahr: 2026, punkte: [], plus_min: 0, minus_min: 0};
      if (p.startsWith('/quote/ampel')) return {stufe: ''}; const a = ANTWORT[m + ' ' + p];
      if (a === undefined) throw new Error('keine Antwort: ' + m + ' ' + p); return JSON.parse(JSON.stringify(a)); };
      jahr = 2026; return await seiteJahr();"""
    return oberflaeche(aufruf, "2026-06-15T10:30:00", "#/jahr/2026", KEINE_UHR, {"GET /jahr/2026": jahr_antwort(vor), "GET /stempel": KEINE_UHR},
                       {"ho_modus": modus, "module_aus": ["gleitzeit"]})


def vor_zeilen(html: str) -> list:
    """Zeilen der Jahrestabelle mit „vor Beginn der Erfassung“ (sichtbarer Text)."""
    tabelle = re.search(r'<table[^>]*jahr-tab.*?</table>', html, re.S).group(0)
    return [ohne_tags(z) for z in re.findall(r"<tr\b.*?</tr>", tabelle, re.S) if VOR_BEGINN in z]


@MIT_NODE
class JahrVorBeginnZusammen(unittest.TestCase):
    """11) Monate vor Beginn der Erfassung stehen in einer Zeile mit Anfang und Ende (z. B. „Jan–Aug“); danach je Monat eine Zeile."""

    def test_acht_monate_eine_zeile(self):
        z = vor_zeilen(jahr_seite(8))
        self.assertEqual(len(z), 1, z)
        self.assertIn("Jan", z[0])
        self.assertIn("Aug", z[0])

    def test_monate_danach_einzeln(self):
        tabelle = re.search(r'<table[^>]*jahr-tab.*?</table>', jahr_seite(8), re.S).group(0)
        anfaenge = [ohne_tags(z).split(" ")[0] for z in re.findall(r"<tr\b.*?</tr>", tabelle, re.S)]
        for kurz in MONATSKUERZEL[8:]:
            with self.subTest(kurz):
                self.assertEqual(anfaenge.count(kurz), 1, anfaenge)

    def test_ein_monat_eine_zeile(self):
        z = vor_zeilen(jahr_seite(1))
        self.assertEqual(len(z), 1, z)
        self.assertIn("Jan", z[0])

    def test_ohne_startwerte_keine_zeile(self):
        self.assertEqual(vor_zeilen(jahr_seite(0)), [])

    def test_ganzes_jahr_vor_beginn_eine_zeile(self):
        z = vor_zeilen(jahr_seite(12))
        self.assertEqual(len(z), 1, z)
        self.assertIn("Jan", z[0])
        self.assertIn("Dez", z[0])

    def test_ein_ort_eine_zeile(self):
        z = vor_zeilen(jahr_seite(8, "kein"))
        self.assertEqual(len(z), 1, z)

    def test_summe_bleibt(self):
        self.assertIn("<b>Summe</b>", jahr_seite(8))


# ==== 14) Export und Wege ===============================================================================================================

def export_seite() -> str:
    """HTML von seiteExport() mit den erfundenen Antworten aus test_ui_auswertung (heute 20.11.2026)."""
    seiten = json.dumps({s: 1 for s in SEITEN_ALLE})
    return oberflaeche(f"globalThis.SEITEN = {seiten}; return await seiteExport();", "2026-11-20T12:00:00", "#/export", KEINE_UHR, {**export_api(), "GET /stempel": KEINE_UHR})


@MIT_NODE
class ExportAufgeraeumt(unittest.TestCase):
    """14) Höchstens ein sichtbarer Knopf „Heute“; der Verweis auf den Monatsnachweis nennt den Reiter, keinen Menüpfad."""

    @classmethod
    def setUpClass(cls):
        """Zeichnet die Export-Seite einmal."""
        cls.html = export_seite()

    def test_hoechstens_ein_heute(self):
        knoepfe = [ohne_tags(b) for b in re.findall(r"<button\b.*?</button>", self.html, re.S)]
        self.assertLessEqual(knoepfe.count(HEUTE_KNOPF), 1, knoepfe)

    def test_beide_zeitraeume_bleiben_waehlbar(self):
        self.assertIn('<select id="ex-monat"', self.html)
        self.assertIn('<select id="ex-jahr"', self.html)

    def test_nachweis_als_reiter(self):
        p = re.search(r'<p\b[^>]*>(?:(?!</p>).)*href="#/monatsnachweis".*?</p>', self.html, re.S)
        self.assertIsNotNone(p, "Verweis auf den Monatsnachweis fehlt")
        satz = ohne_tags(p.group(0))
        self.assertNotIn("Menü", satz)
        for t in TRENNER:
            self.assertNotIn(t, satz)
        self.assertEqual(ohne_tags(re.search(r'<a\b[^>]*href="#/monatsnachweis"[^>]*>.*?</a>', p.group(0), re.S).group(0)), "Monatsnachweis")


def trenner() -> str:
    """Das Zeichen aus WEG_TRENNER (bereiche.js)."""
    roh = re.search(r'^const WEG_TRENNER = "([^"]*)";', webtext.lesen("bausteine/bereiche.js"), re.M)
    assert roh, "WEG_TRENNER fehlt in bereiche.js"
    return roh.group(1).strip()


class WegeEinheitlich(unittest.TestCase):
    """14) Wege zu Seiten entstehen über weg() mit einem Trenner; geschriebene Wege („Daten → Synchronisieren“) gibt es außerhalb von bereiche.js nicht,
    und angehängte Teile hinter weg() bzw. {weg_…} nutzen denselben Trenner."""

    def code(self) -> dict:
        """Code ohne Kommentare je Skript (außer bereiche.js)."""
        return {n: webtext.ohne_kommentare(webtext.lesen(n)) for n in webtext.skripte() if n != "bausteine/bereiche.js"}

    def test_ein_zeichen(self):
        self.assertIn(trenner(), TRENNER)

    def test_keine_geschriebenen_wege(self):
        bereiche = json.loads(re.search(r"const BEREICHE = (\[.*?\]\]\]);", webtext.lesen("bausteine/bereiche.js"), re.S).group(1))
        paare = {(b, r) for _, b, reiter in bereiche for _, r in reiter if b != r} | {("Menü", b) for _, b, _ in bereiche}
        funde = [f"{n}: {b} {t} {r}" for n, js in self.code().items() for b, r in paare for t in TRENNER
                 if f"{b} {t} {r}" in js and (n, f"{b} {t} {r}") not in WEG_IN_ANDERER_APP]
        self.assertEqual(funde, [], "Wege bitte über weg() schreiben")

    def test_anhaengsel_mit_gleichem_trenner(self):
        anderer = [t for t in TRENNER if t != trenner()]
        funde = [f"{n}: {m.group(0)}" for n, js in self.code().items()
                 for m in re.finditer(r"(?:\$\{weg\([^)]*\)\}|\{weg_\w+\})\s*(\S)", js) if m.group(1) in anderer]
        self.assertEqual(funde, [])


def py_texte() -> list:
    """Sichtbare Texte (Zeichenketten ohne Docstrings) aller Python-Dateien unter app als (Datei, Text)."""
    import ast
    wurzel, aus = os.path.join(HIER, "..", "app"), []
    for ordner, _, dateien in os.walk(wurzel):
        for n in dateien:
            if not n.endswith(".py"):
                continue
            with open(os.path.join(ordner, n), encoding="utf-8") as f:
                baum = ast.parse(f.read())
            doku = {id(k.body[0].value) for k in ast.walk(baum) if isinstance(k, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                    and k.body and isinstance(k.body[0], ast.Expr) and isinstance(k.body[0].value, ast.Constant)}
            aus += [(n, k.value) for k in ast.walk(baum) if isinstance(k, ast.Constant) and isinstance(k.value, str) and id(k) not in doku]
    return aus


class WegeInMeldungen(unittest.TestCase):
    """14) Wege in Meldungen des Dienstes (Python) nutzen denselben Trenner wie weg() (Regressionsschutz: heute einheitlich „→“)."""

    def test_gleicher_trenner(self):
        anderer = "|".join(re.escape(t) for t in TRENNER if t != trenner())
        funde = [f"{n}: {t[:80]}" for n, t in py_texte() if re.search(rf"\w ({anderer}) [A-ZÄÖÜ]", t)]
        self.assertEqual(funde, [])


@MIT_NODE
class WegLaufzeit(unittest.TestCase):
    """14) weg() liefert am Handy und am Computer nur den einen Trenner."""

    def test_handy_und_web(self):
        aufruf = """const h = weg('einstellungen', 'module'); BODY.attrs['data-design'] = 'web'; return [h, weg('einstellungen', 'module'), weg('sync')];"""
        for w in oberflaeche(aufruf, "2026-12-05T10:30:00", "#/start", KEINE_UHR, {"GET /stempel": KEINE_UHR}):
            with self.subTest(w):
                self.assertIn(trenner(), w)
                for t in TRENNER:
                    if t != trenner():
                        self.assertNotIn(t, w)


# ==== Sicherheit: PUT /api/einrichtung (Regressionsschutz) ==============================================================================

class SchutzEinrichtung(geraete.Dienst):
    """PUT /api/einrichtung (Erststart abschließen): nur mit JSON-Kopf, nur von der eigenen Seite, falsche Werte ohne Echo."""

    def setUp(self):
        """Dienst der Web-Fassung in einem Wegwerf-Ordner."""
        self.starten("browser")

    def test_fertig(self):
        status, _, text = self.anfrage("PUT", "/api/einrichtung", {"stand": "fertig"}, geraete.JSON_KOPF)
        self.assertEqual(status, 200, text)
        self.assertEqual(json.loads(text), {"zeigen": False})

    def test_ohne_json_kopf_abgelehnt(self):
        status, _, _ = self.anfrage("PUT", "/api/einrichtung", {"stand": "fertig"}, {"Content-Type": "text/plain"})
        self.assertEqual(status, 415)
        self.assertEqual(json.loads(self.anfrage("GET", "/api/einrichtung")[2]), {"zeigen": True})   # nichts gespeichert

    def test_fremde_seite_abgelehnt(self):
        for kopf in ({"Origin": "https://fremd.example"}, {"Sec-Fetch-Site": "cross-site"}):
            with self.subTest(kopf):
                status, _, _ = self.anfrage("PUT", "/api/einrichtung", {"stand": "fertig"}, {**geraete.JSON_KOPF, **kopf})
                self.assertEqual(status, 403)

    def test_falscher_wert_ohne_echo(self):
        boese = "<script>alert(1)</script>"
        for wert in (boese, 7, None, ["fertig"], "x" * 5000):
            with self.subTest(str(wert)[:20]):
                status, _, text = self.anfrage("PUT", "/api/einrichtung", {"stand": wert}, geraete.JSON_KOPF)
                self.assertEqual(status, 400)
                self.assertNotIn(boese, text)
                self.assertNotIn("x" * 50, text)
                self.assertNotIn("Traceback", text)

    def test_kein_cors_freibrief(self):
        _, kopf, _ = self.anfrage("GET", "/api/einrichtung", kopf={"Origin": "https://fremd.example"})
        self.assertNotIn("access-control-allow-origin", kopf)


if __name__ == "__main__":
    unittest.main()
