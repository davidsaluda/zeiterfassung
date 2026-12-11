# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zu Debugging 29.11.2026, designfix (unabhängig von tests/test_designfix_debug.py, nur Tests, App-Code unverändert):
Art-Feld der Abschnitte (kürzere Texte, Schlüssel bleiben), „40 h“ mit geschütztem Leerzeichen (festText, Folgen für die Prüfzustände),
Druckansicht mit sichtbarem h1, Wiki-Ausschnitt Arbeitszeit, Name der Stempel-Taste in der Pause und die Routen, mit denen die Prüfzustände
echte Wegwerf-Daten anlegen (Konten Angesparter Urlaub, Regel „Urlaub bei Elternzeit kürzen“ mit Elternzeit-Abschnitten).
Grenzfälle: 0 h, Mitternacht, Jahreswechsel, Schaltjahr, Konto an der Grenze 15 Tage, Routen nur mit JSON-Kopf und von der eigenen Seite,
Fehler ohne Echo. Nur Temp-Datenbanken, nie die echte Datenbank."""
import ast
import http.client
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import unittest
from datetime import date, timedelta
from html.parser import HTMLParser

import server
from daten import konfig
from kern import regeln
from tests.vorlage import SERVER_TAKT

HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.join(HIER, "..")
WEB = os.path.join(WURZEL, "app", "web")
ZUSTAENDE = os.path.join(WURZEL, "werkzeuge", "pruefen", "zustaende")
NBSP = chr(0xA0)
ESC_NBSP = "\\" + "u00a0"   # so steht das geschützte Leerzeichen als Escape im Quelltext der Zustände


def datei(*teile: str) -> str:
    """Text einer Datei unter dem Projektordner."""
    with open(os.path.join(WURZEL, *teile), encoding="utf-8") as f:
        return f.read()


def abschnitt_arten() -> dict:
    """ABSCHNITT_ART aus einstellungen_arbeitszeit.js als dict (Schlüssel -> sichtbarer Text)."""
    zeile = re.search(r"const ABSCHNITT_ART = (\{.*?\});", datei("app", "web", "seiten", "einstellungen_arbeitszeit.js")).group(1)
    return json.loads(re.sub(r"(\w+):", r'"\1":', zeile))


def fest(texte: list) -> list:
    """festText aus darstellung.js (echter Code, mit allen Regeln davor) über node auf jeden Text angewandt."""
    quelle = datei("app", "web", "darstellung.js").splitlines()
    teile = [z for z in quelle if re.match(r"const (ZAHL_VOR_PROZENT|ZAHL_VOR_EINHEIT|WERTPAAR|SPANNE|ORDNUNGSZAHL|STUNDEN_GRENZE|festText) =", z)]
    skript = "\n".join(teile) + f"\nprocess.stdout.write(JSON.stringify({json.dumps(texte)}.map(festText)));"
    r = subprocess.run(["node", "-e", skript], capture_output=True, text=True, encoding="utf-8", check=True)
    return json.loads(r.stdout)


class ArtFeldDerAbschnitte(unittest.TestCase):
    """select#a-art: kürzere Texte, aber jede Art bleibt da, eindeutig und mit „0 Std.“ genau bei den Arten ohne Stunden."""

    def test_jede_art_des_rechenkerns_hat_einen_text(self):
        """Gespeicherte Abschnitte (Schlüssel aus regeln.ABSCHNITT_ARTEN) zeigen weiter einen Text; keiner fehlt, keiner ist neu."""
        self.assertEqual(set(abschnitt_arten()), set(regeln.ABSCHNITT_ARTEN))

    def test_texte_sind_eindeutig(self):
        """Nach dem Kürzen sind die beiden Altersteilzeit-Arten weiter unterscheidbar."""
        texte = list(abschnitt_arten().values())
        self.assertEqual(len(texte), len(set(texte)))
        self.assertNotEqual(abschnitt_arten()["altersteilzeit"], abschnitt_arten()["altersteilzeit_frei"])

    def test_null_std_genau_bei_den_arten_ohne_stunden(self):
        """„0 Std.“ steht bei genau den Arten aus ABSCHNITT_OHNE_STUNDEN, sonst bei keiner."""
        js = datei("app", "web", "seiten", "einstellungen_arbeitszeit.js")
        ohne = set(json.loads(re.search(r"const ABSCHNITT_OHNE_STUNDEN = (\[.*?\]);", js).group(1)))
        mit_null = {k for k, v in abschnitt_arten().items() if "0 Std." in v}
        self.assertEqual(mit_null, ohne)

    def test_unbezahlter_urlaub_heisst_nicht_wie_die_tagesart_sonderurlaub(self):
        """Die Abschnitts-Art „sonderurlaub“ (ohne Bezüge) darf nicht mit der bezahlten Tagesart „Sonderurlaub“ verwechselt werden."""
        self.assertNotIn("Sonderurlaub", abschnitt_arten()["sonderurlaub"])

    def test_alte_langtexte_nirgends_mehr(self):
        """Weder App noch Prüfzustände erwarten noch die abgeschnittenen Langtexte."""
        alt = ("Altersteilzeit (Freistellung, 0 Std.)", "Sonderurlaub o. Bezüge (0 Std.)")
        for ordner in (WEB, ZUSTAENDE):
            for wurzel, _, dateien in os.walk(ordner):
                for name in dateien:
                    if name.endswith((".js", ".mjs", ".html")):
                        with open(os.path.join(wurzel, name), encoding="utf-8") as f:
                            text = f.read()
                        for a in alt:
                            self.assertNotIn(a, text, name)


class NameDerTagesgrenzeFest(unittest.TestCase):
    """festText: „10-Stunden-Grenze“ bricht nie an einem Bindestrich (Design-Befund Hilfe, 08.12.2026); nur die Anzeige, Export behält „-“."""

    def test_bindestriche_werden_geschuetzt(self):
        self.assertEqual(fest(["Die 10-Stunden-Grenze gilt", "9-Stunden-Grenze um 17:30"]),
                         ["Die 10‑Stunden‑Grenze gilt", "9‑Stunden‑Grenze um 17:30"])

    def test_andere_woerter_bleiben(self):
        texte = ["Tagesgrenze 9:30 h", "Stunden-Grenze", "Nacht-Stunden-Grenze"]
        self.assertEqual(fest(texte), texte)


class StundenMitFestemLeerzeichen(unittest.TestCase):
    """festText: Zahl und „h“ bleiben zusammen, Wörter mit h am Anfang nicht."""

    def test_zahl_und_h_werden_verbunden(self):
        faelle = {"Vollzeit 40 h": "Vollzeit 40 h", "0 h": "0 h", "−40 h": "−40 h", "8,5 h.": "8,5 h.",
                  "(20 h)": "(20 h)", "40 h/Woche": "40 h/Woche", "Teilzeit 30 h, Vollzeit 40 h": "Teilzeit 30 h, Vollzeit 40 h"}
        self.assertEqual(fest(list(faelle)), list(faelle.values()))

    def test_mitternacht_und_null_minuten(self):
        """00:00 h und 0 h (Grenzfälle Mitternacht und 0 Minuten) wie jede andere Zahl."""
        self.assertEqual(fest(["00:00 h", "bis 24 h"]), ["00:00 h", "bis 24 h"])

    def test_woerter_mit_h_bleiben_unveraendert(self):
        texte = ["3 hoch", "2 heute", "5 Hefte", "10 h2", "5 Tagessoll", "Kapitel h 3"]
        self.assertEqual(fest(texte), texte)

    def test_bisherige_einheiten_unveraendert(self):
        """Die neue Einheit ändert die alten Regeln nicht (Tage, Std., Uhr, %)."""
        self.assertEqual(fest(["69 Tage", "08:00 Std.", "20:00 Uhr", "76,20 %"]),
                         ["69 Tage", "08:00 Std.", "20:00 Uhr", "76,20 %"])

    def test_zweimal_angewandt_bleibt_gleich(self):
        """Anzeige wird bei jedem Neuzeichnen erneut gefestigt: das Ergebnis darf sich nicht weiter ändern."""
        einmal = fest(["Vollzeit 40 h, 30 Tage"])
        self.assertEqual(fest(einmal), einmal)


class PruefzustaendeMitFestemLeerzeichen(unittest.TestCase):
    """Folge von „40 h“: Zustände, die sichtbaren Text mit „<Zahl> h“ vergleichen, müssen das geschützte Leerzeichen berücksichtigen.
    Nachgestellt mit pruef_design.py --schnell --nur: leer/start-einrichtung-dienst („Knopf fehlt: Teilzeit 30 h“) und
    woche/gleitzeit-verlauf-nur-minus („Stundenachse: … 0 h“) sind sonst nicht herstellbar."""

    VERGLEICH = re.compile(r'(__k\(|[!=]== |includes\(|startsWith\(|endsWith\()"([^"$\\]*)"')

    def test_kein_vergleich_mit_zahl_und_h_ohne_festes_leerzeichen(self):
        fehler = []
        for name in sorted(os.listdir(ZUSTAENDE)):
            for nr, zeile in enumerate(datei("werkzeuge", "pruefen", "zustaende", name).splitlines(), 1):
                if ESC_NBSP in zeile:          # Zeile gleicht das geschützte Leerzeichen selbst an
                    continue
                for m in self.VERGLEICH.finditer(zeile):
                    if re.search(r"\d h(?![^\W_])", m.group(2)):
                        fehler.append(f"{name}:{nr} {m.group(1)}{m.group(2)!r}")
        self.assertEqual(fehler, [])

    def test_knopf_suche_kennt_das_feste_leerzeichen_oder_text_bleibt_gleich(self):
        """__k vergleicht den Knopftext: entweder gleicht es \\u  an oder kein __k-Text wird durch festText verändert."""
        mjs = datei("werkzeuge", "pruefen", "pruef_design.mjs")
        k = next(z for z in mjs.splitlines() if "window.__k =" in z)
        if ESC_NBSP in k or "normalize" in k:
            return
        texte = sorted({m for name in os.listdir(ZUSTAENDE) for m in re.findall(r'__k\("([^"$\\]*)"\)', datei("werkzeuge", "pruefen", "zustaende", name))})
        geaendert = [t for t, f in zip(texte, fest(texte)) if t != f and NBSP in f and NBSP not in t and re.search(r"\d h", t)]
        self.assertEqual(geaendert, [])


class _KopfLeser(HTMLParser):
    """Sammelt die direkten Kinder von <header> (Tag, Klasse) und wo das h1 liegt."""

    def __init__(self):
        """Beginnt mit leerem Kopf, ohne Kinder und ohne h1."""
        super().__init__()
        self.tiefe, self.im_kopf, self.kinder, self.h1_in, self.h1_zahl = 0, False, [], None, 0
        self.kind = None

    def handle_starttag(self, tag, attrs):
        """Zählt h1, merkt den Beginn des Kopfs und die direkten Kinder darin."""
        a = dict(attrs)
        if tag == "h1":
            self.h1_zahl += 1
        if tag == "header":
            self.im_kopf, self.tiefe = True, 0
            return
        if not self.im_kopf or tag in ("br", "img", "input", "meta", "link"):
            return
        self.tiefe += 1
        if self.tiefe == 1:
            self.kind = (tag, a.get("class", ""), a.get("id", ""))
            self.kinder.append(self.kind)
        if tag == "h1":
            self.h1_in = (self.kind, self.tiefe, a.get("id"))

    def handle_endtag(self, tag):
        """Merkt das Ende des Kopfs und hält die Tiefe darin nach."""
        if tag == "header":
            self.im_kopf = False
        elif self.im_kopf:
            self.tiefe -= 1


class DruckansichtZeigtNurDenTitel(unittest.TestCase):
    """@media print: der übrige Kopf ist weg, das einzige h1 (#titel) bleibt sichtbar."""

    @classmethod
    def setUpClass(cls):
        """Liest den Kopf aus index.html und den Druck-Teil aus grundlage.css."""
        cls.kopf = _KopfLeser()
        cls.kopf.feed(datei("app", "web", "index.html"))
        css = datei("app", "web", "grundlage.css")
        cls.druck = css[css.index("@media print{"):]

    def test_genau_ein_h1_und_es_liegt_direkt_in_der_titel_huelle(self):
        """Seit D12 (Plan 09.12.2026) steht die Titel-Hülle in der Kopfleiste (Titel und Symbole in einer Zeile): header > .kopfleiste > .titel-allein > h1."""
        self.assertEqual(self.kopf.h1_zahl, 1)
        (tag, klasse, _), tiefe, h1_id = self.kopf.h1_in
        self.assertEqual((klasse.split(), tiefe, h1_id), (["kopfleiste"], 3, "titel"))
        self.assertIn('<div class="titel-allein"><h1 id="titel"', datei("app", "web", "index.html"))

    def test_nur_die_titel_huelle_bleibt_alle_anderen_kopfteile_haben_keine_ausnahme(self):
        """Genau ein direktes Kind des Kopfs trägt die Titel-Hülle (die Kopfleiste); ihre übrigen Teile und die Reiter werden ausgeblendet."""
        mit = [k for k in self.kopf.kinder if "kopfleiste" in k[1].split()]
        self.assertEqual(len(mit), 1)
        self.assertGreaterEqual(len(self.kopf.kinder), 2)

    def test_druckregel_blendet_titel_nicht_aus(self):
        ausblenden = [s.strip() for regel in re.findall(r"([^{}]+)\{display:none!important\}", self.druck) for s in regel.split(",")]
        self.assertIn("header>:not(.kopfleiste)", ausblenden)
        self.assertIn(".kopfleiste>:not(.titel-allein)", ausblenden)
        for s in ausblenden:
            self.assertNotIn(s, ("header", "h1", "#titel", ".titel-allein", "header *"))
        self.assertNotRegex(self.druck, r"\.titel-allein\s*\{\s*display\s*:\s*none")


@unittest.skipUnless(os.path.isfile(os.path.join(WURZEL, "werkzeuge", "bauen", "wiki_bilder.py")), "nur im Quellprojekt")
class WikiAusschnittArbeitszeit(unittest.TestCase):
    """Wiki-Bild „einstellungen-arbeitszeit“: beide Teile des Bereichs gibt es in der Seite, in der richtigen Reihenfolge."""

    def eintrag(self) -> dict:
        """Liefert den Eintrag einstellungen-arbeitszeit aus WIKI_AUSSCHNITT in wiki_bilder.py."""
        baum = ast.parse(datei("werkzeuge", "bauen", "wiki_bilder.py"))
        for k in ast.walk(baum):
            if isinstance(k, ast.Assign) and any(getattr(z, "id", "") == "WIKI_AUSSCHNITT" for z in k.targets):
                return ast.literal_eval(k.value)["einstellungen-arbeitszeit"]
        self.fail("WIKI_AUSSCHNITT fehlt")

    def test_bereich_sind_die_gruppen_der_karte_regeln(self):
        """Seit U7 stehen Bundesland und Homeoffice in eingeklappten Gruppen der Karte „Regeln“; das Bild zeigt deren Kopfzeilen."""
        e = self.eintrag()
        self.assertEqual((e["zustand"], e["geraet"]), ("einstellungen/arbeitszeit", "handy"))
        js = datei("app", "web", "seiten", "einstellungen_arbeitszeit.js")
        karte, gruppe = js.find('id="regeln-karte"'), js.find("einst-gruppe")
        self.assertTrue(0 <= karte, karte)
        self.assertGreaterEqual(gruppe, 0)
        self.assertEqual("#regeln-karte > details.einst-gruppe", e["element"])

    def test_bereich_ohne_kartenueberschrift(self):
        """Die Überschrift der Karte machte das Bild 931 px hoch (Grenze 900)."""
        self.assertNotIn("h2", self.eintrag()["element"])


class StempelTasteInDerPause(unittest.TestCase):
    """Die Stempel-Taste heißt in der Pause wie der Knopf im Band (eine Konstante), der Zustand erwartet genau diesen Namen."""

    def test_taste_und_zustand_nutzen_denselben_namen(self):
        js = datei("app", "web", "stempeluhr.js")
        name = re.search(r'const STEMPEL_WEITER_NAME = "([^"]+)"', js).group(1)
        self.assertRegex(js, r'pauseHeute\(\) \? STEMPEL_WEITER_NAME')
        self.assertIn(f'!== "{name}"', datei("werkzeuge", "pruefen", "zustaende", "start.mjs"))

    def test_alter_name_in_keinem_zustand(self):
        for name in os.listdir(ZUSTAENDE):
            self.assertNotIn("Weiter (einbuchen)", datei("werkzeuge", "pruefen", "zustaende", name), name)


def naechster_mittwoch(ab: date) -> date:
    """Erster Mittwoch ab „ab“ (Werktag mit zwei Werktagen danach; Feiertage im März fallen nicht darauf)."""
    return ab + timedelta(days=(2 - ab.weekday()) % 7)


class EchteWegwerfDatenUeberDieRouten(unittest.TestCase):
    """Die Routen, die die Prüfzustände im Wegwerf-Dienst aufrufen, tun das, was der Zustand erwartet; mit Schutz wie jede Schreibroute."""

    def setUp(self):
        """Setzt die Voreinstellungen zurück und startet einen Server mit leerer Datenbank in einem Wegwerf-Ordner."""
        konfig.zuruecksetzen()
        self.ordner = tempfile.mkdtemp()
        self.httpd, self.db = server.erstellen(self.ordner, 0)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(shutil.rmtree, self.ordner, ignore_errors=True)
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        self.addCleanup(konfig.zuruecksetzen)

    def anfrage(self, methode, pfad, daten=None, kopf=None):
        """-> (Status, Rohtext der Antwort)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        try:
            c.request(methode, pfad, body=json.dumps(daten).encode() if daten is not None else None,
                      headers=kopf or {"Content-Type": "application/json"})
            r = c.getresponse()
            return r.status, r.read().decode("utf-8")
        finally:
            c.close()

    def konten_anlegen(self, jahr: int, tage: float = 15):
        """Wie ANGESPART_KONTEN im Zustand urlaub/planen-aufteilung: drei Herkunftsjahre bis „jahr“."""
        return self.anfrage("PUT", "/api/urlaub", {"jahr": jahr, "konten": [{"herkunft": h, "tage": tage} for h in (jahr - 2, jahr - 1, jahr)]})

    # ---- urlaub/planen-aufteilung

    def test_konten_anlegen_und_vorschau_teilt_auf_beide_konten(self):
        jahr = date.today().year + 1
        self.assertEqual(self.konten_anlegen(jahr)[0], 200)
        von = naechster_mittwoch(date(jahr, 3, 4))
        s, roh = self.anfrage("POST", "/api/planung/vorschau", {"art": "urlaub", "von": von.isoformat(), "bis": (von + timedelta(days=2)).isoformat(), "angespart": 1})
        self.assertEqual(s, 200, roh)
        jahre = json.loads(roh)["jahre"]
        self.assertEqual(len(jahre), 2, jahre)
        angespart = [j for j in jahre if j.get("bezeichnung") == "Angesparter Urlaub"]
        self.assertEqual(len(angespart), 1, jahre)
        self.assertEqual(angespart[0]["neu"], 1)
        self.assertEqual(sum(j["neu"] for j in jahre), 3)

    def test_ohne_konten_bleibt_eine_zeile(self):
        """Gegenprobe: ohne angelegte Konten (wie in der Demo) gibt es nur den Erholungsurlaub; darum braucht der Zustand echte Konten."""
        jahr = date.today().year + 1
        von = naechster_mittwoch(date(jahr, 3, 4))
        s, roh = self.anfrage("POST", "/api/planung/vorschau", {"art": "urlaub", "von": von.isoformat(), "bis": von.isoformat(), "angespart": 0})
        self.assertEqual(s, 200, roh)
        self.assertEqual(len(json.loads(roh)["jahre"]), 1)

    def test_konto_mit_15_tagen_geht_16_nicht_und_ohne_echo(self):
        jahr = date.today().year
        self.assertEqual(self.konten_anlegen(jahr, 15)[0], 200)
        boese = "<script>alert(1)</script>"
        s, roh = self.anfrage("PUT", "/api/urlaub", {"jahr": jahr, "konten": [{"herkunft": jahr, "tage": 16}]})
        self.assertEqual(s, 400)
        self.assertNotIn("Traceback", roh)
        s, roh = self.anfrage("PUT", "/api/urlaub", {"jahr": jahr, "konten": [{"herkunft": boese, "tage": 1}]})
        self.assertEqual(s, 400)
        self.assertNotIn("script", roh)
        self.assertNotIn("Traceback", roh)

    def test_konten_nur_mit_json_von_der_eigenen_seite(self):
        jahr = date.today().year
        daten = {"jahr": jahr, "konten": [{"herkunft": jahr, "tage": 15}]}
        for kopf in ({"Content-Type": "text/plain"}, {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"},
                     {"Content-Type": "application/json", "Origin": "https://boese.example"}):
            with self.subTest(kopf=kopf):
                self.assertIn(self.anfrage("PUT", "/api/urlaub", daten, kopf)[0], (403, 415))
        von = naechster_mittwoch(date(jahr + 1, 3, 4))
        s, roh = self.anfrage("POST", "/api/planung/vorschau", {"art": "urlaub", "von": von.isoformat(), "bis": von.isoformat(), "angespart": 0})
        self.assertEqual(len(json.loads(roh)["jahre"]), 1, "abgelehnte Anfrage hat doch ein Konto angelegt")

    # ---- urlaub/elternzeit-gekuerzt

    def regel_an(self):
        """Wie ELTERNZEIT_KUERZEN im Zustand: Regel rückwirkend an."""
        return self.anfrage("PUT", "/api/konfig", {"modus": "rueckwirkend", "werte": {"elternzeit_kuerzen": True}})[0]

    def elternzeit(self, von: date, bis: date) -> int:
        """Legt über POST /api/abschnitt eine Elternzeit vom ersten bis zum letzten Tag an und liefert den Status."""
        return self.anfrage("POST", "/api/abschnitt", {"von": von.isoformat(), "bis": bis.isoformat(), "art": "elternzeit", "wochenstunden": 0, "arbeitstage": ""})[0]

    def urlaub(self, jahr: int) -> dict:
        """Liefert die Antwort von GET /api/urlaub für das Jahr."""
        s, roh = self.anfrage("GET", f"/api/urlaub/{jahr}")
        self.assertEqual(s, 200, roh)
        return json.loads(roh)

    def test_maerz_im_laufenden_und_im_folgejahr_kuerzt_beide_um_zwei(self):
        """Ablauf des Zustands: 30 · 11/12 = 27,5 → 28, also „gekürzt wegen Elternzeit −2“ in beiden Jahren (laufendes Jahr und Folgejahr der Brückentage ab 1.11.)."""
        j = date.today().year
        self.assertEqual(self.regel_an(), 200)
        for jahr in (j, j + 1):
            self.assertEqual(self.elternzeit(date(jahr, 3, 1), date(jahr, 3, 31)), 200)
        for jahr in (j, j + 1):
            u = self.urlaub(jahr)
            self.assertEqual((u["elternzeit_kuerzung"], u["anspruch"], u["erholung"]), (2, 28, 30), jahr)

    def test_ohne_regel_keine_kuerzung(self):
        """Gegenprobe: nur der Abschnitt, Schalter ab Werk aus, kürzt nichts."""
        j = date.today().year
        self.assertEqual(self.elternzeit(date(j, 3, 1), date(j, 3, 31)), 200)
        self.assertEqual(self.urlaub(j)["elternzeit_kuerzung"], 0)

    def test_elternzeit_ueber_den_jahreswechsel(self):
        """01.12. bis 31.01.: je ein voller Monat in beiden Jahren."""
        j = date.today().year
        self.assertEqual(self.regel_an(), 200)
        self.assertEqual(self.elternzeit(date(j, 12, 1), date(j + 1, 1, 31)), 200)
        self.assertEqual((self.urlaub(j)["elternzeit_kuerzung"], self.urlaub(j + 1)["elternzeit_kuerzung"]), (2, 2))

    def test_schaltjahr_februar_voll_und_ein_tag_zu_kurz(self):
        """Februar 2028 hat 29 Tage: bis 29.02. voller Monat, bis 28.02. keiner."""
        self.assertEqual(self.regel_an(), 200)
        self.assertEqual(self.elternzeit(date(2028, 2, 1), date(2028, 2, 28)), 200)
        self.assertEqual(self.urlaub(2028)["elternzeit_kuerzung"], 0)
        self.assertEqual(self.elternzeit(date(2028, 2, 29), date(2028, 2, 29)), 200)
        self.assertEqual(self.urlaub(2028)["elternzeit_kuerzung"], 2)

    def test_regel_und_abschnitt_nur_mit_json_von_der_eigenen_seite(self):
        j = date.today().year
        for kopf in ({"Content-Type": "text/plain"}, {"Content-Type": "application/json", "Origin": "https://boese.example"}):
            with self.subTest(kopf=kopf):
                self.assertIn(self.anfrage("PUT", "/api/konfig", {"modus": "rueckwirkend", "werte": {"elternzeit_kuerzen": True}}, kopf)[0], (403, 415))
                self.assertIn(self.anfrage("POST", "/api/abschnitt", {"von": f"{j}-03-01", "bis": f"{j}-03-31", "art": "elternzeit", "wochenstunden": 0, "arbeitstage": ""}, kopf)[0], (403, 415))
        self.assertIs(konfig.CFG["elternzeit_kuerzen"], False)
        self.assertEqual(self.urlaub(j)["elternzeit_kuerzung"], 0)

    def test_unbekannte_art_ohne_echo(self):
        boese = "<img src=x onerror=alert(1)>"
        s, roh = self.anfrage("POST", "/api/abschnitt", {"von": "2027-03-01", "bis": "2027-03-31", "art": boese, "wochenstunden": 0, "arbeitstage": ""})
        self.assertEqual(s, 400)
        self.assertNotIn("onerror", roh)
        self.assertNotIn("Traceback", roh)


if __name__ == "__main__":
    unittest.main()
