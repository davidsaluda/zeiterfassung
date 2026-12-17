# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging 29.11.2026: Angriffe auf den Anmeldedienst (Sitzung nach Abmelden und Zurücksetzen, Geräte-Schlüssel widerrufen,
Herkunft, übergroße und fremde Anfragen) und die Container-Rechte der Server-Fassung (compose.yaml, compose-vorschlag.yaml)."""
import json
import os
import re
import threading
import unittest

from tests.test_sicherheit import AD_ADRESSE_A, AD_PROXY, AnmeldedienstBasis, ad_passwort, anmeldedienst
from tests.vorlage import SERVER_TAKT
from tests import testhilfen
try:
    from werkzeuge.bauen import weitergabe_bauen
except ImportError:                                                # fehlt in der Weitergabe-Kopie selbst
    weitergabe_bauen = None

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EIGENE_COMPOSE = os.path.join(WURZEL, "compose.yaml")
VORSCHLAG = os.path.join(WURZEL, "anmeldedienst", "compose-vorschlag.yaml")
# Pflicht-Variablen ohne Vorgabe (${PUID:?Text}): ohne Wert bricht Compose ab, nie still root (0), ein erfundener Benutzer oder ein Name
OHNE_ROOT = re.compile(r'^    (?:# )?user: "\$\{PUID:\?[^}"\n]+\}:\$\{PGID:\?[^}"\n]+\}"$', re.M)
HAERTUNG = ("    read_only: true\n", "    cap_drop:\n      - ALL\n", "    security_opt:\n      - no-new-privileges:true\n")
FREMDE_SEITE = "https://fremd.example"
HEALTHCHECK_ANLAUF = re.compile(r"^    healthcheck:\n(?:      .*\n)*?      start_period: 120s$", re.M)   # Anlaufzeit im selben Healthcheck-Block
GROSSE_ZEILE = 70 * 1024                                   # über der Grenze von http.server (65536) für Anfragezeile und Kopfzeile
VIELE_KOEPFE = 150                                         # über der Grenze von http.client (100 Kopfzeilen)


def roh(port: int, anfrage: bytes) -> bytes:
    """Schickt eine rohe Anfrage und liest die ganze Antwort (der Anmeldedienst schließt danach die Verbindung)."""
    return testhilfen.roh_senden(port, anfrage)


class FremdeAnfragenOhneHtmlTest(AnmeldedienstBasis):
    """Fund: Fehler, die http.server selbst meldet (fremde Methode, zu lange Zeile, zu viele Kopfzeilen), kamen als englische HTML-Seite
    ohne Schutz-Kopfzeilen und mit der Methode im Text. Erwartet wie in der App: kurzes JSON mit den Schutz-Kopfzeilen."""

    def setUp(self):
        """Anmeldedienst mit einer Person."""
        super().setUp()
        self.starten("anna")

    def pruefe_json_mit_schutz(self, antwort: bytes, status: int) -> None:
        """Antwort hat den Status, JSON mit {"fehler"}, die Schutz-Kopfzeilen und kein Echo der Anfrage."""
        kopf, _, koerper = antwort.partition(b"\r\n\r\n")
        zeilen = kopf.decode("latin-1").split("\r\n")
        self.assertIn(f" {status} ", zeilen[0] + " ")
        felder = {z.split(":", 1)[0].lower(): z.split(":", 1)[1].strip() for z in zeilen[1:] if ":" in z}
        self.assertTrue(felder.get("content-type", "").startswith("application/json"), felder)
        for name, wert in anmeldedienst.SCHUTZ_KOPF.items():
            self.assertEqual(felder.get(name.lower()), wert, name)
        self.assertIn("fehler", json.loads(koerper))
        self.assertNotIn(b"html", koerper.lower())

    def intern_starten(self) -> int:
        """Interner Anschluss (ohne Anmeldung) für anna auf einem freien Anschluss -> dessen Nummer."""
        person = anmeldedienst.personen_lesen(self.liste)[0]
        dienst = anmeldedienst.Server(("127.0.0.1", 0), type("I", (anmeldedienst.InternHandler,), {"pf": self.pf, "person": person}))
        threading.Thread(target=dienst.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(dienst.server_close)
        self.addCleanup(dienst.shutdown)
        return dienst.server_address[1]

    def test_interner_anschluss_ebenso(self):
        """Auch der interne Anschluss antwortet auf eine fremde Methode mit JSON und Schutz-Kopfzeilen."""
        self.pruefe_json_mit_schutz(roh(self.intern_starten(), b"ANGRIFF /health HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n"), 501)

    def test_fremde_methode(self):
        """Eine Methode, die es nicht gibt, gibt 501 als JSON, ohne die Methode zurückzuschreiben."""
        antwort = roh(self.port, b"ANGRIFF / HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")
        self.pruefe_json_mit_schutz(antwort, 501)
        self.assertNotIn(b"ANGRIFF", antwort.partition(b"\r\n\r\n")[2])

    def test_zu_lange_anfragezeile(self):
        """Eine Adresse über 64 KB gibt 414 als JSON."""
        self.pruefe_json_mit_schutz(roh(self.port, b"GET /" + b"a" * GROSSE_ZEILE + b" HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n"), 414)

    def test_zu_lange_kopfzeile(self):
        """Eine Kopfzeile über 64 KB gibt 431 als JSON."""
        self.pruefe_json_mit_schutz(roh(self.port, b"GET / HTTP/1.1\r\nHost: 127.0.0.1\r\nX-Gross: " + b"a" * GROSSE_ZEILE + b"\r\n\r\n"), 431)

    def test_zu_viele_kopfzeilen(self):
        """Mehr als 100 Kopfzeilen geben 431 als JSON."""
        viele = b"".join(b"X-K%d: 1\r\n" % i for i in range(VIELE_KOEPFE))
        self.pruefe_json_mit_schutz(roh(self.port, b"GET / HTTP/1.1\r\nHost: 127.0.0.1\r\n" + viele + b"\r\n"), 431)

    def test_kaputte_anfragezeile(self):
        """Eine kaputte Anfragezeile gibt 400 als JSON."""
        self.pruefe_json_mit_schutz(roh(self.port, b"GET / HTTP/9\r\n\r\n"), 400)


class SitzungWiderrufTest(AnmeldedienstBasis):
    """Ein gestohlenes Cookie gilt nach Abmelden oder Zurücksetzen des Passworts nicht mehr. An die Adresse ist die Sitzung bewusst nicht
    gebunden (Handys wechseln das Netz); Schutz sind HttpOnly, SameSite=Strict, Secure über HTTPS und der Widerruf."""

    def setUp(self):
        """Anmeldedienst mit einem Admin und einer Person, beide angemeldet."""
        super().setUp()
        self.anlegen("admin", admin=True)
        self.starten("anna")
        self.sitzung = self.anmelden(self.ids["anna"], ad_passwort("anna"))[1]
        self.admin = self.anmelden(self.ids["admin"], ad_passwort("admin"))[1]

    def geraete_status(self, sitzung: str) -> int:
        """GET /anmeldedienst/geraete mit der Sitzung -> Status (200 gültig, 401 ungültig)."""
        return self.anfrage("GET", "/anmeldedienst/geraete", kopf={"Sec-Fetch-Site": "same-origin"}, sitzung=sitzung)[0]

    def test_cookie_flaggen(self):
        """Das Sitzungs-Cookie ist HttpOnly und SameSite=Strict: Skripte lesen es nicht, fremde Seiten schicken es nicht mit."""
        kopf = self.anfrage("POST", "/anmelden", {"kennung": self.ids["anna"], "passwort": ad_passwort("anna")})[1]
        keks = next(k for k in kopf["set-cookie"] if k.startswith(anmeldedienst.SITZUNG_COOKIE + "="))
        self.assertIn("HttpOnly", keks)
        self.assertIn("SameSite=Strict", keks)

    def test_nach_abmelden_ungueltig(self):
        """Abmelden beendet die Sitzung auch für eine Kopie des Cookies."""
        self.assertEqual(self.geraete_status(self.sitzung), 200)
        self.anfrage("POST", "/abmelden", {}, {"Sec-Fetch-Site": "same-origin"}, sitzung=self.sitzung)
        self.assertEqual(self.geraete_status(self.sitzung), 401)

    def test_nach_zuruecksetzen_ungueltig(self):
        """Setzt ein Admin das Passwort zurück, enden alle Sitzungen der Person."""
        status = self.anfrage("POST", "/anmeldedienst/admin/passwort-zuruecksetzen", {"id": self.ids["anna"]},
                              {"Sec-Fetch-Site": "same-origin"}, sitzung=self.admin)[0]
        self.assertEqual(status, 200)
        self.assertEqual(self.geraete_status(self.sitzung), 401)

    def test_fremde_seite_ohne_wirkung(self):
        """Abmelden von einer fremden Seite (Origin) wird abgelehnt, die Sitzung bleibt."""
        status = self.anfrage("POST", "/abmelden", {}, {"Origin": FREMDE_SEITE}, sitzung=self.sitzung)[0]
        self.assertEqual(status, 403)
        self.assertEqual(self.geraete_status(self.sitzung), 200)

    def test_json_weg_ohne_json_kopf(self):
        """Ein Schreibweg ohne JSON-Kopf und ohne Herkunftsangaben (altes Formular) gibt 415 und ändert nichts."""
        status = self.anfrage("POST", "/anmeldedienst/name", None, {"Content-Type": "text/plain"}, sitzung=self.sitzung)[0]
        self.assertEqual(status, 415)


class GeraetOffenesKontoTest(AnmeldedienstBasis):
    """Fund: Geräte-Anmeldungen auf ein Konto mit offenem Passwort zählten erst gar nicht, dann nur für die Adresse (Restleck bis 30.11.2026):
    Am Fehlen der Personen-Sperre (429) erkannte man solche Konten. Jetzt zählen sie wie ein falsches Passwort für Person, Adresse und
    gesamt; jedes Konto antwortet von außen gleich."""

    def versuche(self, benutzer: str) -> list:
        """Sperre.GRENZE + 1 Geräte-Anmeldungen mit falschem Passwort von AD_ADRESSE_A -> Liste aus (Status, Körper)."""
        kopf = {"X-Forwarded-For": AD_ADRESSE_A}
        daten = {"benutzer": benutzer, "passwort": "falsch-123", "name": "Testgerät"}
        return [self.anfrage("POST", "/anmeldedienst/geraet", daten, kopf)[::2] for _ in range(anmeldedienst.Sperre.GRENZE + 1)]

    def test_adresse_wird_gesperrt(self):
        """Versuche auf offene Konten zählen weiter für die Adresse: je Konto unter der Personen-Grenze verteilt, nach ADRESSE_GRENZE 429."""
        je_konto = anmeldedienst.Sperre.GRENZE - 1
        konten = -(-anmeldedienst.ADRESSE_GRENZE // je_konto)
        for i in range(konten + 1):
            self.anlegen(f"offen{i}", passwort=None)
        self.starten(proxy=AD_PROXY)
        status = [self.geraet(f"offen{n // je_konto}", "falsch-123", AD_ADRESSE_A) for n in range(anmeldedienst.ADRESSE_GRENZE)]
        self.assertEqual(set(status), {401})
        self.assertEqual(self.geraet(f"offen{konten}", "falsch-123", AD_ADRESSE_A), 429)

    def test_person_gesperrt_wie_jedes_konto(self):
        """Nach Sperre.GRENZE Versuchen ist der eingegebene Name an dieser Adresse gesperrt (429), wie bei einem Konto mit Passwort (N14: Sperre je Name)."""
        self.anlegen("offen", passwort=None)
        self.starten(proxy=AD_PROXY)
        status = [s for s, _ in self.versuche("offen")]
        self.assertEqual(status, [401] * anmeldedienst.Sperre.GRENZE + [429])
        self.assertTrue(self.pf.sperre_person.gesperrt(anmeldedienst.schluessel_hash("offen") + "@" + AD_ADRESSE_A))

    def test_antworten_gleich_offen_fest_unbekannt(self):
        """Offenes Konto, Konto mit Passwort und unbekannter Name: dieselben Antworten (Status und Körper) in derselben Folge."""
        self.anlegen("offen", passwort=None)
        self.anlegen("fest")
        self.starten(proxy=AD_PROXY)
        offen, fest, unbekannt = self.versuche("offen"), self.versuche("fest"), self.versuche("niemand")
        self.assertEqual(offen, fest)
        self.assertEqual(offen, unbekannt)


class GeraetWiderrufTest(AnmeldedienstBasis):
    """Ein entfernter Geräte-Schlüssel gilt sofort nicht mehr."""

    def test_entfernt_ungueltig(self):
        """Nach „Gerät entfernen“ steht sein Hash nicht mehr unter den gültigen Schlüsseln."""
        self.starten("anna")
        schluessel, geraet_id = anmeldedienst.geraet_anlegen(self.liste, self.ids["anna"], "Handy",
                                                             anmeldedienst.personen_lesen(self.liste)[0]["salz"])
        self.assertIn(anmeldedienst.schluessel_hash(schluessel), self.pf._geraete_hashes())
        sitzung = self.anmelden(self.ids["anna"], ad_passwort("anna"))[1]
        status = self.anfrage("POST", "/anmeldedienst/geraet-entfernen", {"id": geraet_id}, {"Sec-Fetch-Site": "same-origin"}, sitzung=sitzung)[0]
        self.assertEqual(status, 200)
        self.assertNotIn(anmeldedienst.schluessel_hash(schluessel), self.pf._geraete_hashes())


def lesen(pfad: str) -> str:
    """Inhalt einer Datei im Repo."""
    with open(pfad, encoding="utf-8") as f:
        return f.read()


@unittest.skipIf(weitergabe_bauen is None, "nur im Quellprojekt")
class ContainerRechteTest(unittest.TestCase):
    """Container der Server-Fassung: ohne Root, Dateisystem nur lesbar, ohne Linux-Fähigkeiten, ohne neue Rechte.
    Zeilenweise geprüft (YAML liest die Standardbibliothek nicht)."""

    @classmethod
    def setUpClass(cls):
        """Die drei Compose-Texte einmal lesen (erst hier: in der Weitergabe-Kopie fehlen compose.yaml und weitergabe_bauen)."""
        cls.VORLAGEN = {"compose-vorschlag.yaml": lesen(VORSCHLAG), "weitergabe_bauen.COMPOSE": weitergabe_bauen.COMPOSE, "compose.yaml": lesen(EIGENE_COMPOSE)}

    def test_ohne_root_vorbereitet(self):
        """Fund: Keine Compose-Datei bot den Betrieb ohne Root an. Jetzt steht überall ein Benutzer aus PUID/PGID ohne Vorgabe bereit (seit 30.11.2026;
        im Server-Paket aktiv, in der eigenen compose.yaml und der einfachen Vorlage der Weitergabe ab Werk aus; siehe test_containeruser_debug)."""
        for name, text in self.VORLAGEN.items():
            self.assertRegex(text, OHNE_ROOT, name)

    def test_vorlagen_sagen_wie_die_ordner_dem_benutzer_gehoeren(self):
        """Ohne Root schreibt der Container nur in Ordner, die seinem Benutzer gehören: Jede Datei nennt den Schritt dafür."""
        for name, text in self.VORLAGEN.items():
            self.assertRegex(text, r"chown -R (?:\$\{PUID:\?[^}]+\}:\$\{PGID:\?[^}]+\}|<uid>:<gid>) ", name)

    def test_haertung_ueberall(self):
        """Alle drei Compose-Dateien (eigene, Vorschlag, einfache Vorlage) bleiben gehärtet."""
        for name, text in {**self.VORLAGEN, "compose.yaml": lesen(EIGENE_COMPOSE)}.items():
            for zeilen in HAERTUNG:
                self.assertIn(zeilen, text, name)

    def test_app_nur_lesend_eingehaengt(self):
        """Quelltext (app, anmeldedienst) ist nur lesend eingehängt; schreiben darf der Container nur in Daten und Ablage."""
        for name, text in {**self.VORLAGEN, "compose.yaml": lesen(EIGENE_COMPOSE)}.items():
            for zeile in re.findall(r"^      - (\S+:/(?:app|anmeldedienst)\S*)$", text, re.M):
                self.assertTrue(zeile.endswith(":ro"), f"{name}: {zeile}")

    def test_healthcheck_mit_anlaufzeit(self):
        """Fund 17.12.2026: Ohne start_period brach der erste Healthcheck nach dem Start ab (rc 137, Dienste noch nicht bereit).
        Jede Compose-Vorlage, auch die compose.yaml im Server-Paket (nas_compose), gibt dem Container eine Anlaufzeit
        länger als interval + timeout (Docker vor 25 prüft erstmals nach interval)."""
        for name, text in {**self.VORLAGEN, "Server-Paket compose.yaml": weitergabe_bauen.nas_compose()}.items():
            self.assertRegex(text, HEALTHCHECK_ANLAUF, name)


if __name__ == "__main__":
    unittest.main()
