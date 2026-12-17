# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests „Schnittstelle heißt Anmeldedienst, direkt ohne alten Namen“ (Entscheidung des Entwicklers 14.12.2026), unabhängig vom Bauteam.

Ziel: Wege nur noch /anmeldedienst/…, Umgebung nur noch ANMELDEDIENST_…; alte Wege antworten wie jede unbekannte Adresse, alte Variablen
gelten nicht mehr, Ausrollen benennt die Schlüssel der .env am Ziel einmal um (Werte unverändert, nie in der Ausgabe, Rückweg stellt zurück).
Der alte Name steht hier nie wörtlich (tests/test_namen.py prüft künftig ohne Ausnahme), er wird zur Laufzeit zusammengesetzt.
Kalender-Grenzfälle (Jahreswechsel, Schaltjahr, Mitternacht) betreffen eine Umbenennung nicht und fehlen deshalb bewusst.
Nur Wegwerf-Ordner, Ersatz-Dienste und 127.0.0.1; keine echte Datenbank, keine echte .env."""
import contextlib
import http.server
import io
import json
import os
import re
import secrets
import shutil
import sys
import tempfile
import threading
import unittest
from unittest import mock

from tests.test_anmeldedienst import GLEICH, KleinBasis, anmeldedienst, passwort
from tests.vorlage import SERVER_TAKT
from daten import sicherung

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
try:
    from werkzeuge.bauen import zeiterfassung_ausrollen as ausrollen  # noqa: E402  (Wurzel erst nach dem Pfad)
except ImportError:                                            # Weitergabe-Kopie: das Ausroll-Skript gibt es nur im Quellprojekt
    ausrollen = None
NUR_QUELLE = unittest.skipUnless(ausrollen, "Ausroll-Skript nur im Quellprojekt")

ALT = "pf" + "oertner"                                         # alter Name, nie wörtlich in dieser Datei
ALT_GROSS = ALT.upper()
NEU = "anmeldedienst"
NEU_GROSS = NEU.upper()
WURZEL = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
KONTROLLE = "/gibtsnicht"                                      # ein Weg, den es nie gab: so muss jeder alte Weg antworten
MARKE = "MARKE-ub-4e1a77"                                      # darf in keiner Antwort, keinem Nachweis und keiner Ausgabe stehen
# (Methode, Endung, Admin-Weg?) aller eigenen Wege des Dienstes, die bisher unter dem alten Namen lagen
WEGE = (("POST", "name", False), ("POST", "benutzer", False), ("POST", "mail", False), ("GET", "personen", False),
        ("POST", "selbst-loeschen", False), ("POST", "geraet", False), ("GET", "geraete", False), ("POST", "geraet-entfernen", False),
        ("GET", "sitzungen", False), ("POST", "sitzung-beenden", False), ("POST", "sitzungen-beenden", False),
        ("POST", "admin/loeschen", True), ("POST", "admin/papierkorb/leeren", True), ("POST", "admin/papierkorb/zurueck", True),
        ("POST", "admin/passwort-zuruecksetzen", True), ("POST", "admin/sperren", True), ("POST", "admin/neu-anlegen", True),
        ("POST", "admin/rolle", True), ("POST", "admin/mail", True), ("POST", "admin/test-mail", True), ("POST", "admin/smtp", True),
        ("POST", "admin/smtp/passwort-entfernen", True), ("POST", "admin/smtp/aus", True), ("POST", "admin/sitzungen-beenden", True),
        ("POST", "admin/passwort-regeln", True), ("POST", "admin/anmeldesperre-aufheben", True),
        ("POST", "admin/einladung", True))                       # seit 16.12.2026 (Sicherheit Punkt 14), nie unter dem alten Namen
# Code und Konfiguration: hier darf der alte Name als Weg, Variable, Kopf oder CSS nicht mehr stehen (Doku und Historie prüft test_namen)
SCAN_ORDNER = ("app", "anmeldedienst", "werkzeuge", "mobil")
SCAN_DATEIEN = ("compose.yaml", os.path.join("anmeldedienst", "compose-vorschlag.yaml"))
SCAN_ENDUNGEN = (".py", ".js", ".mjs", ".java", ".kt", ".html", ".css", ".yaml", ".yml", ".json", ".xml", ".gradle", ".sh", ".ps1")
SCAN_MUSTER = re.compile(rf"/{ALT}\b|\b{ALT}/|\b{ALT_GROSS}_|Zeiterfassung-{ALT.capitalize()}|\b{ALT}\.css", re.I)
WEB_WEG = re.compile(rf"[\"'`]{NEU}/([a-z/-]+)[\"'`]")       # Wege der Oberfläche (relativ, ohne Schrägstrich vorn)
UMSTELLUNG_DATEI = os.path.join("werkzeuge", "bauen", "zeiterfassung_ausrollen.py")
UMSTELLUNG_SPANNE = 3                                          # „an EINER Stelle“: alle Treffer im Ausrollen liegen in so vielen Zeilen hintereinander


def alt_weg(endung: str) -> str:
    """Alter Weg zur Endung (/<alter Name>/<endung>)."""
    return f"/{ALT}/{endung}"


def neu_weg(endung: str) -> str:
    """Neuer Weg zur Endung (/anmeldedienst/<endung>)."""
    return f"/{NEU}/{endung}"


def koerper_fuer(endung: str) -> dict:
    """Ein harmloser JSON-Körper je Weg (für alte Wege muss er ohnehin wirkungslos bleiben)."""
    return {"id": "0" * 32, "name": "Test", "benutzer": "x", "mail": "", "passwort": "x", "gesperrt": False, "admin": False, "offen": False}


class AlteWegeAntwortenNicht(KleinBasis):
    """Jeder alte Weg antwortet wie ein Weg, den es nie gab (mit und ohne Sitzung), und hat keine Wirkung."""

    def setUp(self):
        """Admin chef und Person anna, Dienst gestartet."""
        super().setUp()
        self.starten(("chef", {"admin": True}), ("anna", {"admin": False}))

    def gleich_wie_kontrolle(self, methode, endung, sitzung):
        """Alter Weg und Kontrollweg liefern denselben Status und denselben Körper."""
        koerper = koerper_fuer(endung) if methode == "POST" else None
        alt = self.anfrage(methode, alt_weg(endung), koerper, GLEICH, sitzung)
        kontrolle = self.anfrage(methode, f"{KONTROLLE}/{endung}", koerper, GLEICH, sitzung)
        self.assertEqual((alt[0], alt[2]), (kontrolle[0], kontrolle[2]), f"{methode} {alt_weg(endung)} antwortet noch selbst")

    def test_ohne_sitzung_wie_unbekannt(self):
        """Ohne Sitzung: gleiche Antwort wie ein unbekannter Weg (Umleitung bzw. 401), nie eine eigene Antwort des Dienstes."""
        for methode, endung, _ in WEGE:
            with self.subTest(weg=endung):
                self.gleich_wie_kontrolle(methode, endung, None)

    def test_mit_sitzung_wie_unbekannt(self):
        """Mit Admin-Sitzung: der alte Weg geht wie jeder unbekannte an die App dahinter (dort 404), der Dienst bedient ihn nicht."""
        chef = self.anmelden("chef")
        for methode, endung, _ in WEGE:
            with self.subTest(weg=endung):
                self.gleich_wie_kontrolle(methode, endung, chef)

    def test_alter_geraeteweg_gibt_keinen_schluessel(self):
        """Mit richtigem Passwort gibt der alte Geräte-Weg keinen Geräte-Schlüssel heraus, auch nicht über Varianten der Adresse."""
        anmeldung = {"benutzer": "anna", "passwort": passwort("anna"), "name": "Test-PC"}
        varianten = (alt_weg("geraet"), alt_weg("geraet") + "/", alt_weg("geraet") + "?x=1", f"/{ALT_GROSS}/geraet",
                     alt_weg("geraet").replace("oe", "%6Fe", 1), f"/{NEU}/../{ALT}/geraet")
        for weg in varianten:
            with self.subTest(weg=weg):
                status, _, text = self.anfrage("POST", weg, anmeldung, {"User-Agent": "Python-urllib/3.15"})
                self.assertNotIn(b"schluessel", text, f"{weg} gibt noch einen Geräte-Schlüssel ({status})")

    def test_alter_weg_beendet_keine_sitzung(self):
        """POST alter Weg „sitzungen-beenden“ beendet keine andere Sitzung."""
        erste, zweite = self.anmelden("anna"), self.anmelden("anna")
        self.anfrage("POST", alt_weg("sitzungen-beenden"), {}, GLEICH, zweite)
        self.assertEqual(self.anfrage("GET", neu_weg("geraete"), kopf=GLEICH, sitzung=erste)[0], 200, "erste Sitzung wurde beendet")

    def test_alte_css_adresse_weg(self):
        """Die alte CSS-Adresse liefert kein CSS des Dienstes mehr; die Anmeldeseite verweist nur auf die neue."""
        status, kopf, _ = self.anfrage("GET", f"/{ALT}.css")
        self.assertNotIn("text/css", dict(kopf).get("Content-Type", ""), f"/{ALT}.css liefert noch CSS ({status})")
        _, _, seite = self.anfrage("GET", "/anmelden")
        self.assertNotIn(ALT, seite.decode("utf-8").lower(), "Anmeldeseite nennt noch den alten Namen")
        self.assertIn(f"{NEU}.css", seite.decode("utf-8"))


class NeueWegeMitSchutz(KleinBasis):
    """Die neuen Wege tun ihre Arbeit mit allen Schutzregeln (grün schon mit der Brücke; Wächter, dass beim Umbau nichts verloren geht)."""

    def setUp(self):
        """Admin chef und Person anna, Dienst gestartet."""
        super().setUp()
        self.starten(("chef", {"admin": True}), ("anna", {"admin": False}))

    def test_alle_neuen_wege_bedient_der_dienst(self):
        """Jeder neue Weg wird vom Dienst selbst beantwortet, nie an die App dahinter gereicht (Ersatz-Dienst antwortet mit „methode“)."""
        chef = self.anmelden("chef")
        for methode, endung, _ in WEGE:
            with self.subTest(weg=endung):
                _, _, text = self.anfrage(methode, neu_weg(endung), koerper_fuer(endung) if methode == "POST" else None, GLEICH, chef)
                self.assertNotIn(b'"methode"', text, f"{neu_weg(endung)} geht an die App")

    def test_admin_aktionen_nur_unter_neuem_namen(self):
        """Jeder Weg der Admin-Aktionen beginnt mit /anmeldedienst/admin/."""
        for weg in anmeldedienst.ADMIN_AKTIONEN:
            self.assertTrue(weg.startswith(f"/{NEU}/admin/"), weg)

    def test_geraeteweg_gibt_schluessel(self):
        """POST /anmeldedienst/geraet mit richtigem Passwort -> Geräte-Schlüssel."""
        status, _, text = self.anfrage("POST", neu_weg("geraet"), {"benutzer": "anna", "passwort": passwort("anna"), "name": "Test-PC"},
                                       {"User-Agent": "Python-urllib/3.15"})
        self.assertEqual(status, 200, text[:200])
        self.assertTrue(sicherung.ABLAGE_SCHLUESSEL.fullmatch(json.loads(text)["schluessel"]))

    def test_css_unter_neuem_namen(self):
        """GET /anmeldedienst.css -> 200 text/css."""
        status, kopf, _ = self.anfrage("GET", f"/{NEU}.css")
        self.assertEqual(status, 200)
        self.assertIn("text/css", dict(kopf).get("Content-Type", ""))

    def test_schreibwege_csrf_und_json(self):
        """Ohne Sitzung 401, fremde Herkunft 403 (Origin und Sec-Fetch-Site), ohne JSON-Kopf 415."""
        anna = self.anmelden("anna")
        for weg in (neu_weg("name"), neu_weg("sitzung-beenden"), neu_weg("sitzungen-beenden"), neu_weg("selbst-loeschen")):
            with self.subTest(weg=weg):
                self.assertEqual(self.anfrage("POST", weg, {"id": "0" * 32}, GLEICH)[0], 401)
                self.assertEqual(self.anfrage("POST", weg, {"id": "0" * 32}, {"Origin": "http://boese.example"}, anna)[0], 403)
                self.assertEqual(self.anfrage("POST", weg, {"id": "0" * 32}, {"Sec-Fetch-Site": "cross-site"}, anna)[0], 403)
                self.assertEqual(self.anfrage("POST", weg, b"id=1", {**GLEICH, "Content-Type": "application/x-www-form-urlencoded"}, anna)[0], 415)

    def test_admin_wege_nur_fuer_admins(self):
        """Eine Person ohne Admin-Recht bekommt auf jedem Admin-Weg 403."""
        anna = self.anmelden("anna")
        for weg in anmeldedienst.ADMIN_AKTIONEN:
            with self.subTest(weg=weg):
                self.assertEqual(self.anfrage("POST", weg, koerper_fuer(weg), GLEICH, anna)[0], 403)

    def test_fehler_ohne_echo(self):
        """Fehlerantworten geben die Eingabe nicht zurück (falscher Benutzer, zu langer Name)."""
        _, _, falsch = self.anfrage("POST", neu_weg("geraet"), {"benutzer": MARKE, "passwort": MARKE, "name": MARKE}, {"User-Agent": "x"})
        self.assertNotIn(MARKE.encode(), falsch)
        anna = self.anmelden("anna")
        status, _, lang = self.anfrage("POST", neu_weg("name"), {"name": MARKE * 200}, GLEICH, anna)
        self.assertGreaterEqual(status, 400)
        self.assertNotIn(MARKE.encode(), lang)

    def test_401_ohne_alten_kopf(self):
        """Eine 401 trägt keinen Kopf mit dem alten Namen, wohl aber X-Zeiterfassung-Anmeldedienst."""
        status, kopf, _ = self.anfrage("POST", neu_weg("sitzungen-beenden"), {}, GLEICH)
        self.assertEqual(status, 401)
        namen = [k.lower() for k, _ in kopf]
        self.assertFalse([k for k in namen if ALT in k], namen)
        self.assertIn("x-zeiterfassung-anmeldedienst", namen)

    def test_cookies_ohne_alten_namen(self):
        """Kein Cookie des Dienstes trägt den alten Namen."""
        for name in anmeldedienst.EIGENE_COOKIES:
            self.assertNotIn(ALT, name.lower())


class UmgebungNurNeu(unittest.TestCase):
    """umgebung_wert liest nur noch ANMELDEDIENST_…; alte Namen gelten nicht mehr."""

    def wert(self, umgebung: dict, vorgabe="vorgabe") -> tuple:
        """umgebung_wert("SICHER", vorgabe) unter genau dieser Umgebung -> (Wert, stderr)."""
        fehler = io.StringIO()
        with mock.patch.dict(os.environ, umgebung, clear=True), contextlib.redirect_stderr(fehler):
            return anmeldedienst.umgebung_wert("SICHER", vorgabe), fehler.getvalue()

    def test_nur_alter_name_gilt_nicht(self):
        """Nur der alte Name gesetzt -> Vorgabe."""
        self.assertEqual(self.wert({f"{ALT_GROSS}_SICHER": "1"}, "0")[0], "0")

    def test_neuer_leer_alter_gesetzt(self):
        """Neuer Name leer, alter gesetzt -> nie der alte Wert."""
        self.assertNotEqual(self.wert({f"{NEU_GROSS}_SICHER": "", f"{ALT_GROSS}_SICHER": MARKE}, "0")[0], MARKE)

    def test_neuer_name_gilt(self):
        """Neuer Name gesetzt -> sein Wert."""
        self.assertEqual(self.wert({f"{NEU_GROSS}_SICHER": "1"}, "0")[0], "1")

    def test_beide_gesetzt_ohne_meldung(self):
        """Beide verschieden gesetzt -> neuer Wert, keine Zeile auf stderr (der alte Name ist schlicht unbekannt)."""
        wert, fehler = self.wert({f"{NEU_GROSS}_SICHER": "1", f"{ALT_GROSS}_SICHER": "0"})
        self.assertEqual((wert, fehler), ("1", ""))

    def test_keine_alte_vorsilbe_mehr(self):
        """Das Modul kennt die alte Vorsilbe nicht mehr (kein Name, kein Wert mit ihr)."""
        for name, wert in vars(anmeldedienst).items():
            if isinstance(wert, str):
                self.assertNotEqual(wert, f"{ALT_GROSS}_", name)


class GeraeteAnmeldungDerApp(KleinBasis):
    """Desktop- und Android-Fassung (sicherung.NetzZiel) melden sich unter dem neuen Weg an."""

    def test_konstanten(self):
        """Weg /anmeldedienst/geraet, Kopf nur X-Zeiterfassung-Anmeldedienst."""
        self.assertEqual(sicherung.ANMELDEDIENST_GERAET, neu_weg("geraet"))
        self.assertEqual(sicherung.ANMELDEDIENST_KOPF, "X-Zeiterfassung-Anmeldedienst")
        self.assertFalse([n for n, w in vars(sicherung).items() if isinstance(w, str) and ALT in w.lower()])

    def test_anmeldung_am_echten_dienst(self):
        """NetzZiel.anmelden gegen den Anmeldedienst -> gültiger Geräte-Schlüssel (geht nur, wenn App und Dienst denselben Weg kennen)."""
        self.starten(("anna", {"admin": False}))
        schluessel = sicherung.NetzZiel(f"http://127.0.0.1:{self.port}", warten=5).anmelden("anna", passwort("anna"), "Test-PC")
        self.assertTrue(sicherung.ABLAGE_SCHLUESSEL.fullmatch(schluessel))

    def test_weg_der_anfrage(self):
        """Die App ruft genau /anmeldedienst/geraet auf (Ersatz-Server schreibt den Pfad mit)."""
        pfade = []

        class Ersatz(http.server.BaseHTTPRequestHandler):
            """Merkt sich den Pfad und antwortet wie der Anmeldedienst."""

            def do_POST(self):
                """Pfad merken, Schlüssel zurück."""
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                pfade.append(self.path)
                daten = json.dumps({"schluessel": secrets.token_urlsafe(32)}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(daten)))
                self.end_headers()
                self.wfile.write(daten)

            def log_message(self, *a):
                """Still."""

        dienst = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Ersatz)
        threading.Thread(target=dienst.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(dienst.server_close)
        self.addCleanup(dienst.shutdown)
        sicherung.NetzZiel(f"http://127.0.0.1:{dienst.server_address[1]}", warten=5).anmelden("anna", "x", "Test-PC")
        self.assertEqual(pfade, [neu_weg("geraet")])


@NUR_QUELLE
class EnvUmstellungBeimAusrollen(unittest.TestCase):
    """Ausrollen benennt in der .env am Ziel jeden Schlüssel <ALT>_X in ANMELDEDIENST_X um: Werte, Kommentare und Reihenfolge bleiben."""

    def setUp(self):
        """Wegwerf-Ziel."""
        self.ziel = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.ziel, True)
        self.env = os.path.join(self.ziel, ausrollen.ENV)

    def schreiben(self, text: str) -> None:
        """.env am Ziel mit genau diesem Text (Bytes, ohne Umwandlung der Zeilenenden)."""
        with open(self.env, "wb") as f:
            f.write(text.encode("utf-8"))

    def lesen(self) -> str:
        """.env am Ziel als Text."""
        with open(self.env, "rb") as f:
            return f.read().decode("utf-8")

    def lauf(self) -> tuple:
        """Umstellung einmal -> (nachweis als Text, stdout, stderr)."""
        nachweis, aus, fehler = [], io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(aus), contextlib.redirect_stderr(fehler):
            ausrollen.env_umstellen(self.ziel, nachweis)
        return "\n".join(map(str, nachweis)), aus.getvalue(), fehler.getvalue()

    def test_schluessel_umbenannt_werte_bytegleich(self):
        """Schwierige Werte (=, #, Leerzeichen, Anführungszeichen, leer) bleiben Zeichen für Zeichen; nur die Vorsilbe am Zeilenanfang ändert sich."""
        werte = {"PROXY": "192.0.2.1", "INTERN_TOKEN": f"{MARKE}=a#b c", "DATEN": '"/data mit leer"', "SICHER": "", "PROFILE": " ' x ' "}
        self.schreiben("".join(f"{ALT_GROSS}_{k}={w}\n" for k, w in werte.items()))
        self.lauf()
        self.assertEqual(self.lesen(), "".join(f"{NEU_GROSS}_{k}={w}\n" for k, w in werte.items()))

    def test_anderes_bleibt(self):
        """Kommentare, Leerzeilen, fremde Schlüssel, Werte mit dem alten Namen und Namen mit ihm in der Mitte bleiben, die Reihenfolge auch."""
        text = (f"# Kopf\nPUID=1000\n\nX_{ALT_GROSS}_Y=1\nHO_WERT={ALT_GROSS}_SICHER\n{ALT_GROSS}_SICHER=1\nPGID=100\n")
        self.schreiben(text)
        self.lauf()
        self.assertEqual(self.lesen(), text.replace(f"\n{ALT_GROSS}_SICHER=1", f"\n{NEU_GROSS}_SICHER=1"))

    def test_zweiter_lauf_aendert_nichts(self):
        """Zweimal umstellen = einmal (beim nächsten Ausrollen kein Schaden)."""
        self.schreiben(f"PUID=1\n{ALT_GROSS}_PROXY=192.0.2.1\n")
        self.lauf()
        einmal = self.lesen()
        self.lauf()
        self.assertEqual(self.lesen(), einmal)

    def test_neuer_name_schon_da(self):
        """Steht der neue Name schon da, entsteht kein doppelter Schlüssel, der alte verschwindet und der neue Wert bleibt."""
        self.schreiben(f"{NEU_GROSS}_PROXY=192.0.2.9\n{ALT_GROSS}_PROXY=192.0.2.1\n")
        self.lauf()
        zeilen = [z for z in self.lesen().splitlines() if z.strip()]
        self.assertEqual(zeilen, [f"{NEU_GROSS}_PROXY=192.0.2.9"])

    def test_neuer_name_leer_alter_wert_bleibt(self):
        """Leere Platzhalterzeile mit neuem Namen (etwa aus .env.beispiel) neben gesetztem altem Namen: der alte Wert bleibt unter dem neuen Namen,
        die leere Zeile fällt weg (sonst ginge das Token still verloren)."""
        self.schreiben(f"{NEU_GROSS}_INTERN_TOKEN=\nPUID=1\n{ALT_GROSS}_INTERN_TOKEN={MARKE}\n")
        self.lauf()
        self.assertEqual(self.lesen(), f"PUID=1\n{NEU_GROSS}_INTERN_TOKEN={MARKE}\n")

    def test_ohne_env_keine_neue(self):
        """Ohne .env am Ziel entsteht keine."""
        self.lauf()
        self.assertFalse(os.path.exists(self.env))

    def test_werte_nie_in_der_ausgabe(self):
        """Nachweis, stdout und stderr nennen höchstens Namen, nie Werte."""
        self.schreiben(f"{ALT_GROSS}_INTERN_TOKEN={MARKE}\n{ALT_GROSS}_PROXY={MARKE}-2\n")
        for teil in self.lauf():
            self.assertNotIn(MARKE, teil)

    def test_an_ort_und_stelle(self):
        """Dieselbe Datei wird beschrieben (behält Besitzer und Rechte der Freigabe), keine neue an ihrer Stelle."""
        self.schreiben(f"{ALT_GROSS}_PROXY=192.0.2.1\n")
        vorher = os.stat(self.env).st_ino
        self.lauf()
        self.assertEqual(os.stat(self.env).st_ino, vorher)

    def test_rueckweg_stellt_alte_env_her(self):
        """Nach der Umstellung holt env_zurueck die gesicherte .env bytegleich zurück."""
        alt = f"# Kopf\r\n{ALT_GROSS}_INTERN_TOKEN={MARKE}\r\nPUID=1\r\n"
        self.schreiben(alt)
        sicherung_ordner = os.path.join(self.ziel, ausrollen.RUECKWEG, "20261214-235900")
        os.makedirs(sicherung_ordner)
        shutil.copy2(self.env, os.path.join(sicherung_ordner, ausrollen.ENV))
        self.lauf()
        nachweis = []
        ausrollen.env_zurueck(sicherung_ordner, self.ziel, nachweis)
        self.assertEqual(self.lesen(), alt)
        self.assertNotIn(MARKE, "\n".join(nachweis))


@NUR_QUELLE
class WaechterVorDerUmstellung(unittest.TestCase):
    """Der Wächter in plan() läuft vor jeder Änderung, also noch mit der alten .env am Ziel."""

    def setUp(self):
        """Wegwerf-Ziel."""
        self.ziel = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.ziel, True)

    def test_waechter_vor_der_umstellung(self):
        """plan() bricht nicht ab, nur weil die .env am Ziel noch die alten Namen trägt (die Umstellung kommt erst danach)."""
        neu = ausrollen.compose_lesen(ausrollen.QUELLE)
        self.assertTrue(neu, "compose.yaml der Quelle fehlt")
        with open(os.path.join(self.ziel, ausrollen.COMPOSE), "w", encoding="utf-8") as f:
            f.write(neu.replace(f"{NEU_GROSS}_", f"{ALT_GROSS}_"))
        namen = ausrollen.noetige_variablen(neu)
        with open(os.path.join(self.ziel, ausrollen.ENV), "w", encoding="utf-8") as f:
            f.write("".join(f"{n.replace(f'{NEU_GROSS}_', f'{ALT_GROSS}_')}=1\n" for n in namen))
        try:
            ausrollen.plan({"ziel": self.ziel, "benutzer": ""})
        except ausrollen.Abbruch as fehler:
            self.fail(f"Wächter bricht wegen alter Namen ab: {fehler}")


class QuelltextOhneAltenNamen(unittest.TestCase):
    """Code und Konfiguration nennen den alten Namen nicht mehr als Weg, Variable, Kopf oder CSS; einzige Ausnahme: die .env-Umstellung."""

    def dateien(self):
        """Alle zu prüfenden Dateien (relativ zur Wurzel)."""
        for ordner in SCAN_ORDNER:
            for wurzel, unter, namen in os.walk(os.path.join(WURZEL, ordner)):
                unter[:] = [u for u in unter if u not in ("build", ".gradle", "__pycache__", "node_modules")]
                for name in namen:
                    if name.endswith(SCAN_ENDUNGEN):
                        yield os.path.relpath(os.path.join(wurzel, name), WURZEL)
        yield from (d for d in SCAN_DATEIEN if os.path.isfile(os.path.join(WURZEL, d)))

    def treffer(self, datei: str) -> list:
        """Zeilennummern mit dem alten Namen in Schnittstellen-Form."""
        with open(os.path.join(WURZEL, datei), encoding="utf-8", errors="replace") as f:
            return [i for i, zeile in enumerate(f, 1) if SCAN_MUSTER.search(zeile)]

    def test_nirgends_ausser_umstellung(self):
        """Außer dem Ausrollen keine Datei mit Treffern."""
        befunde = {d: z[:5] for d in self.dateien() if d != UMSTELLUNG_DATEI and (z := self.treffer(d))}
        self.assertEqual(befunde, {}, "alter Name als Weg/Variable/Kopf noch in (Datei: Zeilen)")

    @NUR_QUELLE
    def test_umstellung_an_einer_stelle(self):
        """Im Ausrollen stehen die Treffer an genau einer Stelle (höchstens UMSTELLUNG_SPANNE Zeilen am Stück)."""
        zeilen = self.treffer(UMSTELLUNG_DATEI) or [0]
        self.assertLess(zeilen[-1] - zeilen[0], UMSTELLUNG_SPANNE, f"Treffer in Zeilen {zeilen}")

    def test_oberflaeche_ruft_nur_bekannte_neue_wege(self):
        """Die Oberfläche ruft Wege unter anmeldedienst/…, und jeder davon ist ein Weg des Dienstes (kein Tippfehler, kein vergessener Weg)."""
        gerufen = set()
        for wurzel, _, namen in os.walk(os.path.join(WURZEL, "app", "web")):
            for name in (n for n in namen if n.endswith(".js")):
                with open(os.path.join(wurzel, name), encoding="utf-8") as f:
                    gerufen |= set(WEB_WEG.findall(f.read()))
        self.assertTrue(gerufen, "Oberfläche ruft keinen Weg unter anmeldedienst/")
        self.assertLessEqual(gerufen, {e for _, e, _ in WEGE})

    def test_env_beispiel_neu(self):
        """.env.beispiel der Weitergabe nennt nur ANMELDEDIENST_INTERN_TOKEN."""
        try:
            from werkzeuge.bauen import weitergabe_bauen
        except ImportError:
            self.skipTest("Bau-Skript der Weitergabe nur im Quellprojekt")
        self.assertIn(f"{NEU_GROSS}_INTERN_TOKEN=", weitergabe_bauen.ENV_BEISPIEL)
        self.assertNotIn(ALT_GROSS, weitergabe_bauen.ENV_BEISPIEL)


if __name__ == "__main__":
    unittest.main()
