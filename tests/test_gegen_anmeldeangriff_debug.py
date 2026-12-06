# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zum Debugging 29.11.2026 (Anmeldedienst-Angriffe, Container-Rechte), unabhängig vom Team geschrieben: Grenzen der neuen
JSON-Fehlerantwort von http.server, Zählung der Geräte-Versuche auf ein offenes Konto (IPv6 /64, andere Adresse, Grenze minus eins,
gleiche Antwort wie für Unbekannte) und die Compose-Vorlagen (kein Root, keine Heimnetz-Adressen in der Weitergabe).
Datumsgrenzen (Jahreswechsel, Schaltjahr, Mitternacht) berührt diese Änderung nicht: Die Sperren zählen nach Monotonic-Uhr, nicht nach Datum."""
import json
import os
import re
import socket
import threading
import unittest
from unittest import mock

from tests.test_sicherheit import AD_ADRESSE_A, AD_ADRESSE_B, AD_PROXY, AnmeldedienstBasis, ad_passwort, anmeldedienst
try:
    from werkzeuge.bauen import weitergabe_bauen
except ImportError:                                                # fehlt in der Weitergabe-Kopie selbst
    weitergabe_bauen = None

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ZEILE_ZU_LANG = 70 * 1024                                    # über 65536, der Grenze von http.server
NACHGESCHOBEN = 512 * 1024                                   # ungelesener Rest nach der zu langen Zeile, unter NACHLESEN_HOECHSTENS
LESEN = 64 * 1024
IPV6_GLEICHES_NETZ = "2001:db8:0:1::{:x}"                    # Dokumentations-Präfix (RFC 3849), alle im selben /64
IPV6_ANDERES_NETZ = "2001:db8:0:2::1"
FALSCH = "falsch-123"
PRIVATE_ADRESSE = re.compile(r"\b(?:192\.168|10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b")
ROOT_AKTIV = re.compile(r'^\s*user:\s*"?(?:0|root)\b', re.M)
USER_AKTIV = re.compile(r"^\s*user:", re.M)
OHNE_WARTEN = 5                                              # Sekunden: so lange darf die 429 bei belegtem `rechnen` höchstens dauern


def roh(port: int, anfrage: bytes) -> bytes:
    """Rohe Anfrage an 127.0.0.1:port senden und alles bis zum Schließen lesen."""
    with socket.create_connection(("127.0.0.1", port), timeout=30) as s:
        s.sendall(anfrage)
        teile = []
        while chunk := s.recv(LESEN):
            teile.append(chunk)
    return b"".join(teile)


def zerlegen(antwort: bytes):
    """Rohe Antwort -> (Statuszeile, Kopf als dict mit kleinen Namen, Körper)."""
    kopf, _, koerper = antwort.partition(b"\r\n\r\n")
    zeilen = kopf.decode("latin-1").split("\r\n")
    felder = {z.split(":", 1)[0].strip().lower(): z.split(":", 1)[1].strip() for z in zeilen[1:] if ":" in z}
    return zeilen[0], felder, koerper


class GegenFehlerantwortTest(AnmeldedienstBasis):
    """Fehler, die http.server selbst meldet, kommen als kurzes JSON im Format der App, schließen die Verbindung und legen den Dienst nicht lahm."""

    def setUp(self):
        """Anmeldedienst mit einer Person."""
        super().setUp()
        self.starten("anna")

    def test_koerper_ist_genau_der_feste_text(self):
        """Der Körper ist genau {"fehler": TEXT_UNGUELTIG}, die Länge stimmt, und die Verbindung wird geschlossen."""
        status, kopf, koerper = zerlegen(roh(self.port, b"ANGRIFF / HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n"))
        self.assertIn(" 501 ", status + " ")
        self.assertEqual(json.loads(koerper), {"fehler": anmeldedienst.TEXT_UNGUELTIG})
        self.assertEqual(int(kopf["content-length"]), len(koerper))
        self.assertEqual(kopf.get("connection", "").lower(), "close")

    def test_lange_adresse_wird_nicht_zurueckgeschrieben(self):
        """Bei 414 steht nichts aus der Adresse im Körper (kein Echo der Eingabe)."""
        _, _, koerper = zerlegen(roh(self.port, b"GET /" + b"q" * ZEILE_ZU_LANG + b" HTTP/1.1\r\n\r\n"))
        self.assertNotIn(b"qqqq", koerper)

    def test_antwort_kommt_trotz_nachgeschobenem_rest(self):
        """Folgt der zu langen Zeile noch viel ungelesener Rest, kommt die 414-Antwort trotzdem vollständig an (kein Abbruch durch RST)."""
        anfrage = b"GET /" + b"a" * ZEILE_ZU_LANG + b" HTTP/1.1\r\n" + b"x" * NACHGESCHOBEN
        status, _, koerper = zerlegen(roh(self.port, anfrage))
        self.assertIn(" 414 ", status + " ")
        self.assertEqual(json.loads(koerper), {"fehler": anmeldedienst.TEXT_UNGUELTIG})

    def test_head_mit_zu_vielen_kopfzeilen_ohne_koerper(self):
        """HEAD mit über 100 Kopfzeilen: 431 mit JSON-Typ, aber ohne Körper (wie jede HEAD-Antwort)."""
        viele = b"".join(b"X-K%d: 1\r\n" % i for i in range(150))
        status, kopf, koerper = zerlegen(roh(self.port, b"HEAD / HTTP/1.1\r\nHost: 127.0.0.1\r\n" + viele + b"\r\n"))
        self.assertIn(" 431 ", status + " ")
        self.assertTrue(kopf.get("content-type", "").startswith("application/json"))
        self.assertEqual(koerper, b"")

    def test_dienst_antwortet_nach_kaputten_anfragen_weiter(self):
        """Nach einer Reihe kaputter Anfragen beantwortet der Dienst eine normale Anfrage wie vorher."""
        for kaputt in (b"ANGRIFF / HTTP/1.1\r\n\r\n", b"GET / HTTP/9\r\n\r\n", b"GET /" + b"a" * ZEILE_ZU_LANG + b" HTTP/1.1\r\n\r\n"):
            roh(self.port, kaputt)
        status = self.anfrage("POST", "/anmelden", {"kennung": self.ids["anna"], "passwort": ad_passwort("anna")})[0]
        self.assertEqual(status, 200)


class GegenFehlerantwortOhneGegenstelleTest(unittest.TestCase):
    """Ist die Gegenstelle beim Senden der Fehlerantwort schon weg, endet send_error still, ohne den Rest nachzulesen."""

    def test_abgebrochene_verbindung_still(self):
        """BrokenPipeError beim Senden wirft nicht weiter und liest nichts mehr nach."""
        handler = anmeldedienst.Handler.__new__(anmeldedienst.Handler)
        with mock.patch.object(anmeldedienst.Handler, "_json", side_effect=BrokenPipeError), \
                mock.patch.object(anmeldedienst.Handler, "_ungelesenes_verwerfen") as nachlesen:
            handler.send_error(400)
        self.assertTrue(handler.close_connection)
        nachlesen.assert_not_called()


class GegenGeraetOffenesKontoTest(AnmeldedienstBasis):
    """Geräte-Versuche auf ein Konto mit offenem Passwort zählen für die Adresse, nicht darüber hinaus."""

    def setUp(self):
        """Ein offenes Konto und eine Person mit Passwort, hinter dem eingetragenen Proxy (X-Forwarded-For gilt)."""
        super().setUp()
        self.anlegen("offen", passwort=None)
        self.starten("anna", proxy=AD_PROXY)

    def test_ipv6_gleiches_netz_zaehlt_zusammen(self):
        """Wechselnde Adressen aus einem IPv6-/64 zählen als eine: Das offene Konto ist dort nach Sperre.GRENZE Versuchen gesperrt (429)
        wie jedes Konto (seit dem Restleck-Fix zählt es auch für die Person), ein anderes /64 bekommt weiter 401."""
        grenze = anmeldedienst.Sperre.GRENZE
        for i in range(grenze):
            self.assertEqual(self.geraet("offen", FALSCH, IPV6_GLEICHES_NETZ.format(i + 1)), 401)
        self.assertEqual(self.geraet("offen", FALSCH, IPV6_GLEICHES_NETZ.format(grenze + 1)), 429)
        self.assertEqual(self.geraet("offen", FALSCH, IPV6_ANDERES_NETZ), 401)

    def test_ipv6_gleiches_netz_adressgrenze(self):
        """Die Grenze der Adresse gilt für das ganze /64: nach ADRESSE_GRENZE Versuchen mit immer neuen Namen 429, auch für einen neuen Namen."""
        grenze = anmeldedienst.ADRESSE_GRENZE
        for i in range(grenze):
            self.assertEqual(self.geraet(f"name-{i}", FALSCH, IPV6_GLEICHES_NETZ.format(i + 1)), 401)
        self.assertEqual(self.geraet(f"name-{grenze}", FALSCH, IPV6_GLEICHES_NETZ.format(grenze + 1)), 429)

    def test_anderes_netz_nicht_gesperrt(self):
        """Ist eine Adresse gesperrt, bekommt eine andere weiter die normale Antwort 401."""
        for _ in range(anmeldedienst.ADRESSE_GRENZE):
            self.geraet("offen", FALSCH, AD_ADRESSE_A)
        self.assertEqual(self.geraet("offen", FALSCH, AD_ADRESSE_A), 429)
        self.assertEqual(self.geraet("offen", FALSCH, AD_ADRESSE_B), 401)
        self.assertEqual(self.geraet("offen", FALSCH, IPV6_ANDERES_NETZ), 401)

    def test_eine_unter_der_grenze_noch_offen(self):
        """Nach ADRESSE_GRENZE - 1 Versuchen holt eine Person von derselben Adresse mit richtigem Passwort ihren Schlüssel (200)."""
        for _ in range(anmeldedienst.ADRESSE_GRENZE - 1):
            self.geraet("offen", FALSCH, AD_ADRESSE_A)
        self.assertEqual(self.geraet("anna", ad_passwort("anna"), AD_ADRESSE_A), 200)

    def test_offenes_konto_antwortet_wie_unbekannter_name(self):
        """Offenes Konto und unbekannter Name geben denselben Status und denselben Körper (keine Benutzer-Aufzählung)."""
        def antwort(benutzer):
            """Meldet ein Gerät mit falschem Passwort für den Benutzer beim Anmeldedienst an und liefert (Status, JSON-Körper)."""
            status, _, koerper = self.anfrage("POST", "/pfoertner/geraet", {"benutzer": benutzer, "passwort": FALSCH, "name": "Testgerät"},
                                              {"X-Forwarded-For": AD_ADRESSE_A})
            return status, json.loads(koerper)
        self.assertEqual(antwort("offen"), antwort("gibt-es-nicht"))


class GegenSperreOffenesKontoZeitTest(AnmeldedienstBasis):
    """Befund R4: Die Sperre greift beim offenen Konto vor dem Semaphor `rechnen` wie beim festen; sonst verriete die Wartezeit, dass ein
    Konto noch kein Passwort hat."""

    def test_gesperrt_antworten_offenes_und_festes_konto_ohne_warten(self):
        self.anlegen("offen", passwort=None)
        self.starten("anna", proxy=AD_PROXY)
        for name in ("offen", "anna"):                                   # beide Konten bis zur Sperre je Person
            for _ in range(anmeldedienst.Sperre.GRENZE):
                self.anmelden(self.ids[name], FALSCH, AD_ADRESSE_A)
        belegt = 0
        try:
            while self.pf.rechnen.acquire(blocking=False):             # alle Plätze belegt, wie durch Hash-Anfragen von einer zweiten Adresse
                belegt += 1
            for name in ("offen", "anna"):
                antwort = []
                t = threading.Thread(target=lambda: antwort.append(self.anmelden(self.ids[name], FALSCH, AD_ADRESSE_A)[0]), daemon=True)
                t.start()
                t.join(OHNE_WARTEN)
                self.assertEqual(antwort, [429], name)
        finally:
            for _ in range(belegt):
                self.pf.rechnen.release()

    def test_gueltiger_code_haelt_die_sperre_nicht_auf(self):
        """Der Weg mit gültigem Einmal-Code bleibt offen (96 Bit Zufall errät niemand), auch bei gesperrter Adresse."""
        self.anlegen("offen", passwort=None)
        self.starten(proxy=AD_PROXY)
        for _ in range(anmeldedienst.ADRESSE_GRENZE):
            self.anmelden(self.ids["offen"], FALSCH, AD_ADRESSE_A)
        code = "C" * 16
        with mock.patch.object(anmeldedienst, "code_passt", return_value=True):
            self.assertEqual(self.anmelden(self.ids["offen"], code, AD_ADRESSE_A)[0], 409)


def lesen(pfad: str) -> str:
    """Inhalt einer Datei im Repo."""
    with open(os.path.join(WURZEL, pfad), encoding="utf-8") as f:
        return f.read()


@unittest.skipIf(weitergabe_bauen is None, "nur im Quellprojekt")
class GegenComposeVorlagenTest(unittest.TestCase):
    """Compose-Vorlagen: nie aktiv als root, in der Weitergabe ab Werk kein aktiver Benutzer (Docker legt fehlendes data als root an),
    in Vorlagen für andere keine Adressen aus dem Heimnetz."""

    @classmethod
    def setUpClass(cls):
        """Die Vorlagen für andere einmal lesen (erst hier: in der Weitergabe-Kopie fehlt weitergabe_bauen)."""
        cls.FUER_ANDERE = {"weitergabe_bauen.COMPOSE": weitergabe_bauen.COMPOSE, "compose-vorschlag.yaml": lesen("anmeldedienst/compose-vorschlag.yaml")}

    def test_nirgends_aktiv_als_root(self):
        """Keine Compose-Datei setzt user auf 0 oder root."""
        for name, text in {**self.FUER_ANDERE, "compose.yaml": lesen("compose.yaml")}.items():
            self.assertNotRegex(text, ROOT_AKTIV, name)

    def test_weitergabe_ab_werk_ohne_aktiven_benutzer(self):
        """Die einfache Vorlage schaltet user ab Werk nicht ein: Eine Neuinstallation nach der Anleitung bricht sonst beim Schreiben in data."""
        self.assertNotRegex(weitergabe_bauen.COMPOSE, USER_AKTIV)

    def test_vorlagen_fuer_andere_ohne_heimnetz_adresse(self):
        """In den Vorlagen für andere steht keine private IPv4-Adresse."""
        for name, text in self.FUER_ANDERE.items():
            self.assertNotRegex(text, PRIVATE_ADRESSE, name)


if __name__ == "__main__":
    unittest.main()
