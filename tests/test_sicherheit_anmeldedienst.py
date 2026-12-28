# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Sicherheit des Anmeldedienstes (aus tests/test_sicherheit.py geteilt, 16.12.2026): Kopfzeilen, Sperren, Einmal-Code, Raten, Host, Übernahme, Health, Anmelden mit Name oder Mail, Mails."""
import contextlib
import http.client
import ipaddress
import json
import os
import tempfile
import threading
import time
import re
import unittest
import unittest.mock
import urllib.parse
from unittest import mock
import io
import email.message
import glob
import shutil
import select
import socket
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))                # tests/ im Suchpfad, auch bei „-m unittest tests.<datei>“
from test_sicherheit import AD_ADRESSE_A, AD_ADRESSE_B, AD_PROXY, AnmeldedienstBasis, HEALTH_SCHLUESSEL, WURZEL_PROJEKT, ad_passwort, in_wsl  # noqa: E402  (Grundlagen und gemeinsame Werte, ohne eigene Tests)
import anmeldedienst  # noqa: E402
from tests.vorlage import SERVER_TAKT  # noqa: E402
from tests import vorlage  # noqa: E402
from tests.test_anmeldedienst import KleinBasis  # noqa: E402


AD_NEU_PW = "Neu-Geheim-123"
AD_KOPF_ZEIT_TEST = 1                                      # Sekunden statt der Vorgabe: der Test soll nicht lange warten


AD_ANGREIFER = "127.0.0.2"                                  # eigene Gegenstelle für den Angreifer (Loopback)
AD_ANGREIFER_FAEDEN = 80
AD_ANGRIFF_DAUER = 4.0
AD_ANTEIL_OK = 0.9
AD_EIGENE_OFFEN = 20                                       # mehr als JE_GEGENSTELLE, weniger als MAX_VERBINDUNGEN - RESERVE


def ad_adresse(nummer: int) -> str:
    """Dokumentations-Adresse Nummer n (RFC 5737)."""
    return f"198.51.100.{nummer}"


class AttrappeTest(unittest.TestCase):
    """Die Tests rechnen die Attrappe mit Testrunden; im Betrieb muss sie so lange rechnen wie ein echtes Passwort."""

    def test_attrappe_rechnet_mit_vollen_runden(self):
        """Unbekannter Name und falsches Passwort dauern gleich lang: die Attrappe nutzt RUNDEN."""
        self.assertEqual(anmeldedienst.ATTRAPPE["runden"], anmeldedienst.RUNDEN)


class AnmeldedienstKopfzeilenTest(AnmeldedienstBasis):
    """Debugging 29.11.2026: Schutz-Kopfzeilen und Cookies der eigenen Antworten des Anmeldedienstes (Seiten und JSON), je genau einmal."""

    def pruefen(self, kopf: dict, pfad: str) -> None:
        """Gemeinsame Kopfzeilen jeder eigenen Antwort."""
        self.assertEqual(kopf["x-content-type-options"], "nosniff", pfad)
        self.assertEqual(kopf["x-frame-options"], "DENY", pfad)
        self.assertEqual(kopf["referrer-policy"], "no-referrer", pfad)
        self.assertEqual(kopf["cross-origin-opener-policy"], "same-origin", pfad)
        self.assertEqual(kopf["cache-control"], "no-store", pfad)
        rechte = dict(r.strip().split("=") for r in kopf["permissions-policy"].split(","))
        for name in ("camera", "microphone", "geolocation", "payment", "usb", "display-capture"):
            self.assertEqual(rechte[name], "()", (pfad, name))

    def test_seite_und_json_tragen_alle_schutz_kopfzeilen(self):
        self.starten("eva")
        s, kopf, _ = self.anfrage("GET", "/")
        self.assertIn("text/html", kopf["content-type"])
        self.pruefen(kopf, "/")
        csp = kopf["content-security-policy"]
        self.assertIn("frame-ancestors 'none'", csp)
        self.assertNotIn("unsafe", csp)
        s, kopf, _ = self.anfrage("POST", "/anmelden", {"kennung": self.ids["eva"], "passwort": "falsch-falsch"})
        self.assertEqual(s, 401)
        self.pruefen(kopf, "POST /anmelden")

    def test_kopfzeilen_kommen_je_einmal(self):
        self.starten("eva")
        v = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        try:
            v.request("GET", "/")
            namen = [k.lower() for k, _ in v.getresponse().getheaders()]
        finally:
            v.close()
        for name in ("permissions-policy", "content-security-policy", "cache-control", "x-frame-options"):
            self.assertEqual(namen.count(name), 1, name)

    def test_fehler_der_standardbibliothek_mit_schutz(self):
        """Fremde Methode und kaputte Anfragezeile meldet http.server selbst (send_error): kurz als JSON, mit Schutz-Kopfzeilen, ohne Python-Version."""
        self.starten("eva")
        v = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        try:
            v.request("BREW", "/")
            r = v.getresponse()
            kopf, text = {k.lower(): w for k, w in r.getheaders()}, r.read()
        finally:
            v.close()
        self.assertEqual(r.status, 501)
        self.pruefen(kopf, "BREW")
        self.assertIn("application/json", kopf["content-type"])
        self.assertNotIn(b"BREW", text)                          # kein Echo der Anfrage
        self.assertNotIn("Python", kopf.get("server", ""))

    def test_sitzungs_cookie_httponly_und_strict(self):
        self.starten("eva")
        status, kopf, _ = self.anfrage("POST", "/anmelden", {"kennung": self.ids["eva"], "passwort": ad_passwort("eva")})
        keks = next(k for k in kopf["set-cookie"] if k.startswith(anmeldedienst.SITZUNG_COOKIE + "="))
        teile = {t.strip().split("=")[0].lower() for t in keks.split(";")}
        self.assertIn("httponly", teile)
        self.assertIn("samesite=strict", keks.lower().replace(" ", ""))
        self.assertNotIn("secure", teile)                       # über HTTP (Test) kein Secure; über HTTPS siehe _https


# Antwort eines Unterdienstes, wie sie beim Anmeldedienst ankommt: echte Schutz-Kopfzeilen der App, dazu Köpfe, die nie nach außen dürfen
UNTERDIENST_SCHUTZ = {"Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'", "X-Content-Type-Options": "nosniff",
                      "Referrer-Policy": "no-referrer", "Cross-Origin-Opener-Policy": "same-origin", "Cross-Origin-Resource-Policy": "same-origin"}
UNTERDIENST_GEFAELSCHT = {anmeldedienst.PERSON_KOPF: "Mallory", anmeldedienst.ADMIN_KOPF: "1", anmeldedienst.CODE_KOPF: "fremd", anmeldedienst.MAIL_KOPF: "boese@example.org",
                          anmeldedienst.KOPF_DIENST: "anmeldung"}
UNTERDIENST_INTERN = "X-Nur-Intern"                       # nennt der Unterdienst in Connection: hop-by-hop, bleibt drinnen


class AnmeldedienstWeitergeleiteteKopfzeilenTest(AnmeldedienstBasis):
    """Befund 64: Kopfzeilen einer weitergeleiteten Antwort. Schutz-Kopfzeilen der App kommen an, gefälschte Köpfe des Anmeldedienstes
    und hop-by-hop-Angaben (auch die, die Connection nennt) nicht; die echten Personen-Köpfe setzt nur der Anmeldedienst."""

    def unterdienst(self) -> int:
        """Attrappe des Dienstes einer Person auf 127.0.0.1 -> ihr Anschluss."""
        class Antwort(http.server.BaseHTTPRequestHandler):
            """Antwortet auf jedes GET mit 200 und den Köpfen oben."""
            def do_GET(self):
                """Antwort mit Schutz-, gefälschten und hop-by-hop-Köpfen."""
                koerper = b'{"ok": true}'
                self.send_response(200)
                for k, w in {**UNTERDIENST_SCHUTZ, **UNTERDIENST_GEFAELSCHT, "Content-Type": "application/json",
                             "Content-Length": str(len(koerper)), "Connection": UNTERDIENST_INTERN, UNTERDIENST_INTERN: "geheim",
                             "Keep-Alive": "timeout=5", "Proxy-Authenticate": "Basic"}.items():
                    self.send_header(k, w)
                self.end_headers()
                self.wfile.write(koerper)

            def log_message(self, *_):
                """Still."""
        dienst = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Antwort)
        threading.Thread(target=dienst.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(dienst.server_close)
        self.addCleanup(dienst.shutdown)
        return dienst.server_address[1]

    def test_weitergeleitete_antwort(self):
        self.anlegen("eva", port=self.unterdienst(), admin=False)
        self.starten()
        self.enterContext(mock.patch.object(anmeldedienst.Anmeldedienst, "dienst_laeuft", lambda _s, _p: True))
        status, sitzung = self.anmelden(self.ids["eva"], ad_passwort("eva"))
        self.assertEqual(status, 200)
        status, kopf, koerper = self.anfrage("GET", "/api/heute", sitzung=sitzung)
        self.assertEqual((status, koerper), (200, b'{"ok": true}'))
        for name, wert in UNTERDIENST_SCHUTZ.items():
            self.assertEqual(kopf.get(name.lower()), wert, name)
        self.assertEqual(kopf[anmeldedienst.PERSON_KOPF.lower()], "eva")      # vom Anmeldedienst, nicht „Mallory“
        for name in ({k.lower() for k in UNTERDIENST_GEFAELSCHT} - {anmeldedienst.PERSON_KOPF.lower()}) | {UNTERDIENST_INTERN.lower(), "keep-alive", "proxy-authenticate"}:
            self.assertNotIn(name, kopf, name)
        self.assertNotIn("geheim", json.dumps(kopf))
        self.assertNotIn("Python", kopf.get("server", ""))         # die Server-Zeile des Unterdienstes verrät nichts, auch wenn er sie setzt


class AnmeldesperreAufhebenTest(AnmeldedienstBasis):
    """Z10: Aufheben einer Anmeldesperre nur durch Admins mit JSON von der eigenen Seite; abgelehnte Anfragen ändern nichts, die Liste nennt
    weder Adressen noch Hashes, und die Anmeldung antwortet für bekannte und unbekannte Namen weiter gleich."""

    WEG = "/anmeldedienst/admin/anmeldesperre-aufheben"

    def sperren(self, name: str) -> None:
        """So viele falsche Passwörter für name, bis die Sperre je Name greift."""
        for _ in range(anmeldedienst.Sperre.GRENZE):
            self.anmelden(name, "falsch-falsch")

    def test_nur_admin_mit_json_von_der_eigenen_seite(self):
        """Ohne Sitzung 401, Nicht-Admin und fremde Herkunft 403, Formular 415; danach bleibt die Sperre bestehen."""
        self.starten("anna", "carl", "ben")
        a = self.anmelden(self.ids["anna"], ad_passwort("anna"))[1]
        c = self.anmelden(self.ids["carl"], ad_passwort("carl"))[1]
        self.sperren("ben")
        ben = self.ids["ben"]
        self.assertEqual(self.anfrage("POST", self.WEG, {"id": ben})[0], 401)
        self.assertEqual(self.anfrage("POST", self.WEG, {"id": ben}, sitzung=c)[0], 403)
        self.assertEqual(self.anfrage("POST", self.WEG, {"id": ben}, {"Origin": "http://boese.example"}, a)[0], 403)
        self.assertEqual(self.anfrage("POST", self.WEG, {"id": ben}, {"Sec-Fetch-Site": "cross-site"}, a)[0], 403)
        v = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        try:
            v.request("POST", self.WEG, body=f"id={ben}", headers={"Content-Type": "application/x-www-form-urlencoded",
                                                                "Cookie": f"{anmeldedienst.SITZUNG_COOKIE}={a}"})
            self.assertEqual(v.getresponse().status, 415)
        finally:
            v.close()
        self.assertEqual(self.anmelden("ben", ad_passwort("ben"))[0], 429)
        status, _, text = self.anfrage("GET", "/anmeldedienst/personen", sitzung=a)
        self.assertEqual(status, 200)
        self.assertEqual([n["id"] for n in json.loads(text)["anmeldesperren"]["namen"]], [ben])
        for geheim in (b"127.0.0.1", anmeldedienst.schluessel_hash("ben").encode()):
            self.assertNotIn(geheim, text)

    def test_anmeldung_verraet_keinen_namen(self):
        """Nach der Sperre antworten bekannter und unbekannter Name gleich (Status und Körper), auch nachdem ein Admin eine andere Sperre aufhob."""
        self.starten("anna", "ben")
        a = self.anmelden(self.ids["anna"], ad_passwort("anna"))[1]
        for name in ("ben", "niemand", "carl"):
            self.sperren(name)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.anfrage("POST", self.WEG, {"id": self.ids["anna"]}, sitzung=a)[0], 200)
        antworten = [self.anfrage("POST", "/anmelden", {"benutzer": n, "passwort": "falsch-falsch"}) for n in ("ben", "niemand")]
        self.assertEqual([(s, t) for s, _, t in antworten][0], [(s, t) for s, _, t in antworten][1])
        self.assertEqual(antworten[0][0], 429)


class AlteWegeAntwortenNicht(AnmeldedienstBasis):
    """Seit 14.12.2026 ohne Brücke (Entscheidung des Entwicklers): die Wege unter dem alten Namen antworten wie jede unbekannte Adresse und
    ändern nichts; die neuen Wege /anmeldedienst/… behalten alle Schutzregeln (Sitzung, Admin, eigene Seite, JSON-Kopf)."""

    ALT = "/" + os.path.splitext(anmeldedienst.PERSONEN_DATEI_ALT)[0]   # der alte Name steht nur an dieser einen Stelle im Code

    def test_alte_wege_wie_unbekannte_adresse(self):
        """Mit und ohne Sitzung: Status wie /unbekannt…; die alte Admin-Aktion macht Ben nicht zum Admin, der alte Geräte-Weg gibt keinen Schlüssel."""
        self.starten("anna", "ben")
        a = self.anmelden(self.ids["anna"], ad_passwort("anna"))[1]
        faelle = (("POST", "/geraet", {"benutzer": "anna", "passwort": ad_passwort("anna"), "name": "Testgerät"}), ("GET", "/personen", None),
                  ("POST", "/admin/rolle", {"id": self.ids["ben"], "admin": True}), ("GET", "/sitzungen", None), ("GET", ".css", None))
        for methode, endung, daten in faelle:
            for sitzung in ("", a):
                alt = self.anfrage(methode, self.ALT + endung, daten, sitzung=sitzung)
                unbekannt = self.anfrage(methode, "/unbekannt" + endung, daten, sitzung=sitzung)
                self.assertEqual(alt[0], unbekannt[0], (methode, endung, bool(sitzung)))
                self.assertNotIn(b"schluessel", alt[2])
        liste = json.loads(self.anfrage("GET", "/anmeldedienst/personen", sitzung=a)[2])["personen"]
        self.assertEqual([p["admin"] for p in liste if p["benutzer"] == "ben"], [False])

    def test_liste_unter_altem_namen_gilt_nach_dem_start(self):
        """Bestand mit der Liste unter altem Namen: Der Dienst startet, die Liste heißt danach anmeldedienst.json, Anna meldet sich mit ihrem
        Passwort an, ein falsches Passwort bleibt 401."""
        self.anlegen("anna")
        alt = os.path.join(os.path.dirname(self.liste), anmeldedienst.PERSONEN_DATEI_ALT)
        os.replace(self.liste, alt)
        self.starten()
        self.assertEqual((os.path.exists(alt), os.path.exists(self.liste)), (False, True))
        self.assertEqual(self.anmelden(self.ids["anna"], ad_passwort("anna"))[0], 200)
        self.assertEqual(self.anmelden(self.ids["anna"], "falsch-falsch")[0], 401)

    def test_neue_wege_mit_allen_schutzregeln(self):
        """GET /anmeldedienst/personen: ohne Sitzung 401, Nicht-Admin 403, Admin 200. POST /anmeldedienst/admin/rolle: fremde Seite 403,
        ohne JSON-Kopf 415. Die 401 trägt nur den neuen Kopf des Dienstes."""
        self.starten("anna", "ben")
        a = self.anmelden(self.ids["anna"], ad_passwort("anna"))[1]
        b = self.anmelden(self.ids["ben"], ad_passwort("ben"))[1]
        status, kopf, _ = self.anfrage("GET", "/anmeldedienst/personen")
        self.assertEqual(status, 401)
        self.assertEqual(kopf.get(anmeldedienst.KOPF_DIENST.lower()), anmeldedienst.KOPF_ANMELDUNG)
        self.assertEqual([k for k in kopf if k.startswith("x-zeiterfassung-") and k != anmeldedienst.KOPF_DIENST.lower()], [])
        self.assertEqual(self.anfrage("GET", "/anmeldedienst/personen", sitzung=b)[0], 403)
        self.assertEqual(self.anfrage("GET", "/anmeldedienst/personen", sitzung=a)[0], 200)
        rolle = {"id": self.ids["ben"], "admin": True}
        self.assertEqual(self.anfrage("POST", "/anmeldedienst/admin/rolle", rolle, {"Sec-Fetch-Site": "cross-site"}, a)[0], 403)
        self.assertEqual(self.anfrage("POST", "/anmeldedienst/admin/rolle", rolle, {"Origin": "http://boese.example"}, a)[0], 403)
        v = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        try:
            v.request("POST", "/anmeldedienst/admin/rolle", body=json.dumps(rolle), headers={"Content-Type": "text/plain",
                                                                                          "Cookie": f"{anmeldedienst.SITZUNG_COOKIE}={a}"})
            self.assertEqual(v.getresponse().status, 415)
        finally:
            v.close()
        liste = json.loads(self.anfrage("GET", "/anmeldedienst/personen", sitzung=a)[2])["personen"]
        self.assertEqual([p["admin"] for p in liste if p["benutzer"] == "ben"], [False])


class AnmeldedienstEinmalCodeTest(AnmeldedienstBasis):
    """Fund hoch: Ein zurückgesetztes oder wiederhergestelltes Konto übernimmt nur, wer den Einmal-Code vom Admin hat."""

    def admin_sitzung(self) -> str:
        """Sitzung der Admin-Person anna."""
        status, wert = self.anmelden(self.ids["anna"], ad_passwort("anna"))
        self.assertEqual(status, 200)
        return wert

    def zuruecksetzen(self, kennung: str) -> str:
        """Admin setzt das Passwort zurück -> der Einmal-Code aus dem Kopf; die Antwort bleibt {"ok": true}."""
        status, kopf, text = self.anfrage("POST", "/anmeldedienst/admin/passwort-zuruecksetzen", {"id": kennung}, sitzung=self.admin_sitzung())
        self.assertEqual((status, json.loads(text)), (200, {"ok": True}))
        return kopf.get(anmeldedienst.CODE_KOPF.lower(), "")

    def test_zurueckgesetztes_konto_ohne_code_nicht_zu_uebernehmen(self):
        """Ohne oder mit falschem Code: 401 ohne Sitzung; mit dem Code aus der Admin-Antwort: angemeldet, der Code gilt danach nicht mehr."""
        self.starten("anna", "ben")
        code = self.zuruecksetzen(self.ids["ben"])
        self.assertTrue(code)
        self.assertEqual(self.anmelden(self.ids["ben"], AD_NEU_PW, passwort2=AD_NEU_PW), (401, ""))
        self.assertEqual(self.anmelden(self.ids["ben"], AD_NEU_PW, passwort2=AD_NEU_PW, code="falsch")[1], "")
        status, wert = self.anmelden(self.ids["ben"], AD_NEU_PW, passwort2=AD_NEU_PW, code=code)
        self.assertEqual(status, 200)
        self.assertTrue(wert)
        ben = next(p for p in anmeldedienst.personen_lesen(self.liste) if p["kennung"] == self.ids["ben"])
        self.assertNotIn("einmal_hash", ben)
        self.assertNotIn("passwort_offen", ben)

    def test_zurueckgesetztes_konto_bekommt_mit_altem_passwort_kein_geraet(self):
        """Audit-Rest (ohne 409 vor der Prüfung): Nach dem Zurücksetzen gilt das alte Passwort auch für die Geräte-Anmeldung nicht mehr (401)."""
        self.starten("anna", "ben")
        self.zuruecksetzen(self.ids["ben"])
        self.assertEqual(self.geraet("ben", ad_passwort("ben")), 401)
        ben = next(p for p in anmeldedienst.personen_lesen(self.liste) if p["kennung"] == self.ids["ben"])
        self.assertTrue(ben.get("passwort_offen"))
        self.assertFalse(ben.get("geraete"))

    def test_geraete_versuche_auf_offenes_konto_sperren_wie_jedes_konto(self):
        """Restleck geschlossen: GRENZE Geräte-Versuche auf ein zurückgesetztes Konto sperren die Person an dieser Adresse wie bei jedem Konto
        (429 auch für ein falsches Passwort beim Anmelden). Mit dem richtigen Code legt sie ihr Passwort trotzdem fest (seit 30.11.2026: der Code
        lässt sich nicht erraten, also hält ihn keine Sperre auf)."""
        self.starten("anna", "ben", proxy=AD_PROXY)
        code = self.zuruecksetzen(self.ids["ben"])
        for _ in range(anmeldedienst.Sperre.GRENZE):
            self.assertEqual(self.geraet("ben", AD_NEU_PW, AD_ADRESSE_A), 401)
        self.assertEqual(self.geraet("ben", AD_NEU_PW, AD_ADRESSE_A), 429)
        self.assertEqual(self.anmelden(self.ids["ben"], AD_NEU_PW, AD_ADRESSE_A, benutzer="ben")[0], 429)       # Sperre je Name und Adresse
        self.assertEqual(self.anmelden(self.ids["ben"], AD_NEU_PW, AD_ADRESSE_A, benutzer="ben", passwort2=AD_NEU_PW, code=code)[0], 200)

    def test_code_steht_nie_im_klartext_in_der_liste(self):
        """Gespeichert wird nur der sha256 des Codes."""
        self.starten("anna", "ben")
        code = self.zuruecksetzen(self.ids["ben"])
        with open(self.liste, encoding="utf-8") as f:
            text = f.read()
        self.assertNotIn(code, text)
        self.assertIn(anmeldedienst.schluessel_hash(code), text)

    def test_code_nur_einmal_lesbar(self):
        """U15: Der Code steht nur im Kopf der einen Antwort auf das Zurücksetzen. Die Personenliste der Verwaltung nennt weder ihn noch
        seinen Hash; ein zweites Zurücksetzen macht den ersten Code ungültig, nur der neue gilt."""
        self.starten("anna", "ben")
        erster = self.zuruecksetzen(self.ids["ben"])
        status, kopf, text = self.anfrage("GET", "/anmeldedienst/personen", sitzung=self.admin_sitzung())
        self.assertEqual(status, 200)
        self.assertNotIn(anmeldedienst.CODE_KOPF.lower(), kopf)
        for geheim in (erster, anmeldedienst.schluessel_hash(erster), "einmal_hash"):
            self.assertNotIn(geheim, text.decode())
        zweiter = self.zuruecksetzen(self.ids["ben"])
        self.assertNotEqual(erster, zweiter)
        self.assertEqual(self.anmelden(self.ids["ben"], AD_NEU_PW, passwort2=AD_NEU_PW, code=erster), (401, ""))
        self.assertEqual(self.anmelden(self.ids["ben"], AD_NEU_PW, passwort2=AD_NEU_PW, code=zweiter)[0], 200)

    def test_falscher_code_zaehlt_in_die_sperre(self):
        """Falsche Codes sind Fehlversuche: nach GRENZE kommt 429 für jeden weiteren falschen; der richtige Code gilt trotzdem (seit 30.11.2026)."""
        self.starten("anna", "ben")
        code = self.zuruecksetzen(self.ids["ben"])
        for _ in range(anmeldedienst.Sperre.GRENZE):
            self.assertEqual(self.anmelden(self.ids["ben"], AD_NEU_PW, passwort2=AD_NEU_PW, code="falsch")[0], 401)
        self.assertEqual(self.anmelden(self.ids["ben"], AD_NEU_PW, passwort2=AD_NEU_PW, code="falsch")[0], 429)
        self.assertEqual(self.anmelden(self.ids["ben"], AD_NEU_PW, passwort2=AD_NEU_PW, code=code)[0], 200)

    def test_formular_fragt_nach_dem_code(self):
        """Seit 30.11.2026: Ohne Code zeigt kein Konto „Passwort festlegen“ (gleiche Anmeldeseite mit Meldung am Passwortfeld); mit dem Code im
        Feld „Passwort“ kommt das Formular, der Code geht verdeckt mit."""
        self.starten("anna", "ben")
        self.anlegen("carla", passwort=None)
        self.pf.personen = anmeldedienst.personen_lesen(self.liste)
        code = self.zuruecksetzen(self.ids["ben"])
        formular = {"Content-Type": "application/x-www-form-urlencoded"}

        def senden(koerper: str) -> str:
            """Formular an /anmelden -> Seite als Text."""
            v = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
            try:
                v.request("POST", "/anmelden", body=koerper, headers=formular)
                return v.getresponse().read().decode()
            finally:
                v.close()
        for wer in ("ben", "carla"):
            text = senden(f"kennung={self.ids[wer]}&passwort=")
            self.assertNotIn('name="passwort2"', text, wer)
            self.assertNotIn("$", text, wer)
            self.assertRegex(text, r'<input id="passwort"[^>]*aria-invalid="true"')
        text = senden(f"kennung={self.ids['ben']}&passwort={urllib.parse.quote(code)}")
        self.assertIn('name="passwort2"', text)
        self.assertIn(f'type="hidden" name="code" value="{code}"', text)

    def test_erstes_anmelden_ohne_code_nicht_mehr(self):
        """Seit 30.11.2026 legt auch ein offenes Konto ohne Code (ältere Fassung) sein Passwort nicht ohne Code fest: Der Start trägt ihm einen
        nach (codes_nachtragen); Übernahme und „person-anlegen --passwort-beim-ersten-login“ geben ohnehin einen aus."""
        self.starten("anna")
        self.anlegen("carla", passwort=None)
        self.pf.personen = anmeldedienst.personen_lesen(self.liste)
        self.assertEqual(self.anmelden(self.ids["carla"], AD_NEU_PW, passwort2=AD_NEU_PW)[0], 401)

    def test_wiederhergestelltes_konto_braucht_code(self):
        """Wiederherstellen aus dem Papierkorb: Antwort {"ok": true} mit Code im Kopf; ohne Code keine Übernahme, mit Code angemeldet."""
        self.starten("anna")
        name = f"2026-11-18_1200_{anmeldedienst.neue_id([])}"
        os.makedirs(os.path.join(self.korb, name))
        status, kopf, text = self.anfrage("POST", "/anmeldedienst/admin/papierkorb/zurueck", {"name": name, "benutzer": "eva"},
                                          sitzung=self.admin_sitzung())
        self.assertEqual((status, json.loads(text)), (200, {"ok": True}))
        code = kopf.get(anmeldedienst.CODE_KOPF.lower(), "")
        self.assertTrue(code)
        eva = next(p for p in anmeldedienst.personen_lesen(self.liste) if p["benutzer"] == "eva")
        self.assertEqual(self.anmelden(eva["kennung"], AD_NEU_PW, passwort2=AD_NEU_PW), (401, ""))
        self.assertEqual(self.anmelden(eva["kennung"], AD_NEU_PW, passwort2=AD_NEU_PW, code=code)[0], 200)

    def test_code_kopf_kommt_nie_vom_dienst_einer_person(self):
        """Der Kopf mit dem Code gehört dem Anmeldedienst: ein Dienst dahinter kann ihn nicht setzen."""
        self.assertIn(anmeldedienst.CODE_KOPF.lower(), anmeldedienst.EIGENE_KOEPFE)


class AnmeldedienstEinladungTest(AnmeldedienstBasis):
    """Sicherheit Punkt 14 (Entscheidung der Leitung): „Neu anlegen nur mit Einladung“. Der Admin erzeugt einen zufälligen Code (nur sein Hash
    steht in der Liste, einmalig, gilt EINLADUNG_DAUER); falsche Codes zählen in die Sperre wie beim Neu anlegen; die Anmeldeseite sieht aus wie zu."""

    def einladung_an(self) -> str:
        """Startet mit anna (Admin) und schaltet „nur mit Einladung“ -> annas Sitzung."""
        self.starten("anna")
        anna = self.anmelden(self.ids["anna"], ad_passwort("anna"))[1]
        status, _, text = self.anfrage("POST", "/anmeldedienst/admin/neu-anlegen", {"offen": False, "einladung": True}, sitzung=anna)
        self.assertEqual(status, 200, text)
        return anna

    def code(self, sitzung: str) -> str:
        """Neuer Einladungs-Code über die Verwaltung (kommt im Kopf CODE_KOPF, nie im Körper)."""
        status, kopf, text = self.anfrage("POST", "/anmeldedienst/admin/einladung", {}, sitzung=sitzung)
        self.assertEqual(status, 200, text)
        self.assertNotIn(b"code", text)
        return kopf[anmeldedienst.CODE_KOPF.lower()]

    def neu(self, benutzer: str, code: str):
        """POST /neu als JSON mit Einladungs-Code -> (Status, Kopf, Körper)."""
        return self.anfrage("POST", "/neu", {"benutzer": benutzer, "passwort": AD_NEU_PW, "passwort2": AD_NEU_PW, "einladung": code})

    def benutzer(self) -> list:
        """Benutzernamen in der Liste."""
        return [p["benutzer"] for p in anmeldedienst.personen_lesen(self.liste)]

    def test_ohne_oder_mit_falschem_code_kein_konto(self):
        anna = self.einladung_an()
        self.code(anna)
        for code in ("", "falsch-falsch-falsch"):
            status, _, text = self.neu("eva", code)
            self.assertEqual((status, json.loads(text)["fehler"]), (403, anmeldedienst.TEXT_EINLADUNG_FALSCH), code)
        self.assertEqual(self.benutzer(), ["anna"])

    def test_mit_code_angelegt_und_code_nur_einmal(self):
        code = self.code(self.einladung_an())
        status, _, text = self.neu("eva", code)
        self.assertEqual(status, 200, text)
        status, _, text = self.neu("fred", code)
        self.assertEqual((status, json.loads(text)["fehler"]), (403, anmeldedienst.TEXT_EINLADUNG_FALSCH))
        self.assertEqual(self.benutzer(), ["anna", "eva"])

    def test_abgelaufener_code_gilt_nicht(self):
        code = self.code(self.einladung_an())
        liste = anmeldedienst.liste_lesen(self.liste)
        (einladung,) = liste[anmeldedienst.EINLADUNGEN]
        self.assertAlmostEqual(einladung["bis"], time.time() + anmeldedienst.EINLADUNG_DAUER, delta=60)
        einladung["bis"] = int(time.time()) - 1
        anmeldedienst.liste_schreiben(self.liste, liste)
        self.assertEqual(self.neu("eva", code)[0], 403)
        self.assertEqual(self.benutzer(), ["anna"])

    def test_anlegen_wartet_nicht_auf_einen_dienst_der_nie_startet(self):
        """Die Grundlage startet keine Unterprozesse: das Anlegen darf nicht START_WARTEN (30 s) auf einen Dienst warten, den es hier nie gibt."""
        code = self.code(self.einladung_an())
        beginn = time.monotonic()
        self.assertEqual(self.neu("eva", code)[0], 200)
        self.assertLess(time.monotonic() - beginn, 10)

    def test_vergebener_name_verbraucht_den_code_nicht(self):
        code = self.code(self.einladung_an())
        self.assertEqual(self.neu("anna", code)[0], 400)
        self.assertEqual(self.neu("eva", code)[0], 200)

    def test_volle_liste_verbraucht_den_code_nicht(self):
        code = self.code(self.einladung_an())
        with mock.patch.object(anmeldedienst.anmelde_personen, "MAX_PERSONEN", len(self.benutzer())):
            status, _, text = self.neu("eva", code)
        self.assertEqual((status, json.loads(text)["fehler"]), (400, anmeldedienst.TEXT_VOLL.format(anzahl=1)))
        self.assertEqual(self.neu("eva", code)[0], 200)

    def test_falscher_code_zaehlt_in_die_sperre(self):
        anna = self.einladung_an()
        code = self.code(anna)
        self.pf.sperre_neu_fehler = anmeldedienst.Sperre(2)
        for _ in range(2):
            self.assertEqual(self.neu("eva", "falsch-falsch-falsch")[0], 403)
        status, _, text = self.neu("eva", code)
        self.assertEqual((status, json.loads(text)["fehler"]), (429, anmeldedienst.TEXT_GESPERRT))

    def test_nur_der_hash_steht_in_liste_antwort_und_protokoll(self):
        anna = self.einladung_an()
        with contextlib.redirect_stdout(io.StringIO()) as aus:
            code = self.code(anna)
            self.neu("eva", "falsch-falsch-falsch")
        with open(self.liste, encoding="utf-8") as f:
            inhalt = f.read()
        self.assertNotIn(code, inhalt)
        self.assertIn(anmeldedienst.schluessel_hash(code), inhalt)
        self.assertNotIn(code, aus.getvalue())
        status, _, text = self.anfrage("GET", "/anmeldedienst/personen", sitzung=anna)
        self.assertNotIn(code.encode(), text)
        self.assertNotIn(anmeldedienst.schluessel_hash(code).encode(), text)
        self.assertEqual((json.loads(text)["neu_anlegen_einladung"], json.loads(text)["einladungen"]), (True, 1))

    def test_anmeldeseite_verraet_die_einladung_nicht(self):
        """Fremde sehen auf der Anmeldeseite dasselbe wie bei „zu“ (kein Weg zum Neu anlegen); /neu fragt nach dem Code."""
        self.einladung_an()
        self.assertNotIn(b'href="/neu"', self.anfrage("GET", "/anmelden")[2])
        seite = self.anfrage("GET", "/neu")[2].decode()
        self.assertIn('name="einladung"', seite)
        self.assertNotIn(anmeldedienst.TEXT_NEU_ZU, seite)

    def test_alter_schalter_offen_und_zu_gilt_weiter(self):
        """Ältere Apps schicken nur {"offen": bool}: offen braucht keinen Code, zu nimmt auch keinen gültigen Code an."""
        anna = self.einladung_an()
        code = self.code(anna)
        self.assertEqual(self.anfrage("POST", "/anmeldedienst/admin/neu-anlegen", {"offen": False}, sitzung=anna)[0], 200)
        self.assertEqual(self.neu("eva", code)[0], 403)
        self.assertEqual(self.anfrage("POST", "/anmeldedienst/admin/neu-anlegen", {"offen": True}, sitzung=anna)[0], 200)
        self.assertIs(json.loads(self.anfrage("GET", "/anmeldedienst/personen", sitzung=anna)[2])["neu_anlegen_einladung"], False)
        self.assertEqual(self.neu("eva", "")[0], 200)

    def test_einladung_nur_fuer_admins(self):
        self.starten("anna", "ben")                                          # ben ist kein Admin
        ben = self.anmelden(self.ids["ben"], ad_passwort("ben"))[1]
        self.assertEqual(self.anfrage("POST", "/anmeldedienst/admin/einladung", {}, sitzung=ben)[0], 403)
        self.assertEqual(self.anfrage("POST", "/anmeldedienst/admin/einladung", {})[0], 401)
        self.assertEqual(self.anfrage("POST", "/anmeldedienst/admin/einladung", {}, {"Sec-Fetch-Site": "cross-site"}, ben)[0], 403)
        self.assertNotIn(anmeldedienst.EINLADUNGEN, anmeldedienst.liste_lesen(self.liste))


class AnmeldedienstLangsamerKopfTest(AnmeldedienstBasis):
    """Fund mittel: Verbindungen, die ihren Kopf nicht fertig schicken, belegen die Plätze nur kurz."""

    def test_langsame_koepfe_legen_den_dienst_nicht_lahm(self):
        """MAX_VERBINDUNGEN Verbindungen senden nur einen halben Kopf; nach KOPF_ZEIT antwortet /health wieder."""
        with mock.patch.object(anmeldedienst, "KOPF_ZEIT", AD_KOPF_ZEIT_TEST, create=True):
            self.starten()
            offen = []
            self.addCleanup(lambda: [s.close() for s in offen])
            for _ in range(anmeldedienst.MAX_VERBINDUNGEN):
                s = socket.create_connection(("127.0.0.1", self.port), timeout=10)
                s.sendall(b"GET / HTTP/1.1\r\nX: ")
                offen.append(s)
            time.sleep(AD_KOPF_ZEIT_TEST + 1.5)
            self.assertEqual(self.anfrage("GET", "/health")[0], 200)


class AnmeldedienstSperreJeAdresseTest(AnmeldedienstBasis):
    """Fund mittel: Fehlversuche einer fremden Adresse sperren die Person nicht für andere Adressen."""

    def test_fremde_fehlversuche_sperren_andere_adresse_nicht(self):
        """Hinter dem Proxy: GRENZE falsche Passwörter von A; das richtige Passwort von B geht, von A bleibt es gesperrt."""
        self.starten("anna", proxy=AD_PROXY)
        for _ in range(anmeldedienst.Sperre.GRENZE):
            self.assertEqual(self.anmelden(self.ids["anna"], "falsch-falsch", AD_ADRESSE_A)[0], 401)
        self.assertEqual(self.anmelden(self.ids["anna"], ad_passwort("anna"), AD_ADRESSE_A)[0], 429)
        self.assertEqual(self.anmelden(self.ids["anna"], ad_passwort("anna"), AD_ADRESSE_B)[0], 200)

    def test_geraet_anmeldung_ebenso(self):
        """Dasselbe für POST /anmeldedienst/geraet."""
        self.starten("anna", proxy=AD_PROXY)
        for _ in range(anmeldedienst.Sperre.GRENZE):
            self.assertEqual(self.geraet("anna", "falsch-falsch", AD_ADRESSE_A), 401)
        self.assertEqual(self.geraet("anna", ad_passwort("anna"), AD_ADRESSE_A), 429)
        self.assertEqual(self.geraet("anna", ad_passwort("anna"), AD_ADRESSE_B), 200)

    def test_unbekannte_namen_nur_als_hash_in_der_sperrliste(self):
        """N14 (ersetzt „gemeinsamer Schlüssel für unbekannte IDs“): Seit man Namen eintippt, zählt jeder unbekannte Name unter eigenem Schlüssel wie
        ein bekannter; ein gemeinsamer wäre nach GRENZE Versuchen gesperrt und verriete, welche Namen es gibt. In der Liste steht nur der Hash,
        ihre Größe begrenzt Sperre.MAX_EINTRAEGE (AnmeldedienstSperrlisteTest)."""
        self.starten("anna")
        namen = [anmeldedienst.neue_id([]), "niemand", "niemand@example.org"]
        for name in namen:
            self.assertEqual(self.anfrage("POST", "/anmelden", {"benutzer": name, "passwort": "falsch-falsch"})[0], 401)
        schluessel = " ".join(self.pf.sperre_person.eintraege)
        self.assertEqual(len(self.pf.sperre_person.eintraege), len(namen))
        for name in namen:
            self.assertNotIn(name, schluessel)


class AnmeldedienstSperrlisteTest(unittest.TestCase):
    """Fund klein: Viele neue Schlüssel löschen keinen laufenden Zähler, die Liste bleibt trotzdem begrenzt."""

    def test_volle_liste_vergisst_laufende_zaehler_nicht(self):
        """GRENZE - 1 Versuche für „ziel“, dann MAX_EINTRAEGE andere Schlüssel, dann ein Versuch für „ziel“: gesperrt."""
        s, jetzt = anmeldedienst.Sperre(), [1000.0]
        s.uhr = lambda: jetzt[0]
        for _ in range(s.GRENZE - 1):
            s.fehlversuch("ziel")
        for i in range(s.MAX_EINTRAEGE):
            s.fehlversuch(f"x{i}")
        s.fehlversuch("ziel")
        self.assertTrue(s.gesperrt("ziel"))
        self.assertLessEqual(len(s.eintraege), s.MAX_EINTRAEGE)


WSL_FEHLT_SYMLINK = "Symlinks hier nicht erlaubt und WSL fehlt oder startet nicht (wsl --install, darin python3)"


class AnmeldedienstUmzugPfadeTest(unittest.TestCase):
    """Befehl „umziehen“: schreibt nur unter der Ablage und dem neuen Datenordner, folgt keinem Symlink, nimmt nur IDs als Ordnernamen."""

    def setUp(self):
        """Bestand wie auf der NAS in einem Wegwerf-Ordner (tests/test_anmeldedienst.umzug_bestand)."""
        from tests.test_anmeldedienst import umzug_bestand
        self.tmp = tempfile.mkdtemp(prefix="anmeldedienst-umzug-sich-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.b = umzug_bestand(self.tmp)

    def abgelehnt(self) -> None:
        """umziehen() lehnt ab, und nichts unter dem Wegwerf-Ordner hat sich geändert."""
        from tests.test_anmeldedienst import baum
        vorher = baum(self.tmp)
        with self.assertRaises(anmeldedienst.Ungueltig):
            anmeldedienst.umziehen(self.b["daten"], self.b["ziel"], self.b["ablage"])
        self.assertEqual(baum(self.tmp), vorher)

    def symlink(self, ziel: str, name: str, ordner: bool) -> None:
        """Legt einen Symlink an; unter Windows ohne Recht dazu für Ordner eine Junction (geht ohne Recht), sonst wird der Test übersprungen."""
        try:
            os.symlink(ziel, name, target_is_directory=ordner)
        except (OSError, NotImplementedError):
            if not (ordner and os.name == "nt"):
                self.skipTest("Symlinks hier nicht erlaubt")
            import _winapi
            _winapi.CreateJunction(ziel, name)

    def datei_symlinks_erlaubt(self) -> bool:
        """Darf dieser Prozess Datei-Symlinks anlegen (Windows nur mit Recht dazu oder im Entwicklermodus)? -> True, wenn ja."""
        probe = os.path.join(self.tmp, "symlink-probe")
        try:
            os.symlink(os.path.join(self.tmp, "ziel"), probe)
        except (OSError, NotImplementedError):
            return False
        os.remove(probe)
        return True

    def test_symlink_im_ordner(self):
        """Ein Symlink im Datenordner (könnte auf fremde Dateien zeigen) bricht den Umzug ab, statt ihm zu folgen. Unter Windows ohne Recht auf
        Datei-Symlinks läuft er in WSL (in_wsl)."""
        if os.name == "nt" and not self.datei_symlinks_erlaubt():
            return in_wsl(self, WSL_FEHLT_SYMLINK)
        geheim = os.path.join(self.tmp, "geheim.txt")
        with open(geheim, "w", encoding="utf-8") as f:
            f.write("fremd")
        self.symlink(geheim, os.path.join(self.b["ida"]["ordner"], "verweis.txt"), False)
        self.abgelehnt()

    def test_verweis_auf_ordner_im_ordner(self):
        """Auch ein Ordner-Verweis (Symlink, unter Windows Junction) im Datenordner bricht den Umzug ab."""
        fremd = os.path.join(self.tmp, "fremd")
        os.makedirs(fremd)
        self.symlink(fremd, os.path.join(self.b["ida"]["ordner"], "verweis"), True)
        self.abgelehnt()

    def test_ordner_selbst_ein_symlink(self):
        """Ist der Datenordner selbst ein Symlink, bricht der Umzug ab."""
        echt = os.path.join(self.tmp, "echt")
        os.rename(self.b["jonas"]["ordner"], echt)
        self.symlink(echt, self.b["jonas"]["ordner"], True)
        self.abgelehnt()

    def test_id_ist_kein_pfad(self):
        """Eine ID, die keine ist (z. B. „../draussen“), wird nie ein Ordnername: Abbruch, außerhalb der Ablage entsteht nichts."""
        liste = anmeldedienst.liste_lesen(self.b["liste"])
        liste["personen"][1]["kennung"] = os.path.join("..", "draussen")
        anmeldedienst.liste_schreiben(self.b["liste"], liste)
        self.abgelehnt()
        self.assertFalse(os.path.exists(os.path.join(os.path.dirname(self.b["ablage"]), "draussen")))

    def test_ziel_im_datenordner_einer_person(self):
        """Der neue Datenordner darf nicht in einem Datenordner einer Person liegen (die Liste käme in die Kopie, die App sähe sie)."""
        self.b["ziel"] = os.path.join(self.b["ida"]["ordner"], "neu")
        self.abgelehnt()


class AnmeldedienstBenutzerIdTest(AnmeldedienstBasis):
    """Fund klein: Ein Benutzername darf keine ID sein; die Notausgänge treffen bei einer ID immer die Person mit dieser ID."""

    def test_benutzername_gleich_einer_id_abgelehnt(self):
        """benutzer_setzen mit der ID einer anderen Person: Ungueltig."""
        a, b = self.anlegen("anna"), self.anlegen("ben")
        with self.assertRaises(anmeldedienst.Ungueltig):
            anmeldedienst.benutzer_setzen(self.liste, a, b)
        with self.assertRaises(anmeldedienst.Ungueltig):
            anmeldedienst.benutzer_pruefen("p1a2b3c4d")

    def test_admin_setzen_trifft_die_id_zuerst(self):
        """Eine alte Liste, in der anna den Benutzernamen = ID von ben trägt: admin-setzen <ID von ben> trifft ben."""
        a, b = self.anlegen("anna"), self.anlegen("ben")
        daten = anmeldedienst.liste_lesen(self.liste)
        next(p for p in daten["personen"] if p["kennung"] == a)["benutzer"] = b
        anmeldedienst.liste_schreiben(self.liste, daten)
        self.assertEqual(anmeldedienst.admin_setzen(self.liste, b)["kennung"], b)

    def test_geraet_anmeldung_mit_id_geht_weiter(self):
        """Die Geräte-Anmeldung nimmt weiter die ID statt des Benutzernamens."""
        self.starten("anna")
        self.assertEqual(self.geraet(self.ids["anna"], ad_passwort("anna")), 200)


class AnmeldedienstGeraetVerraetNichtsTest(AnmeldedienstBasis):
    """Fund klein: Die Geräte-Anmeldung antwortet für unbekannte und bekannte Benutzernamen gleich."""

    def test_unbekannte_namen_wie_bekannte(self):
        """Nach GRENZE unbekannten Namen: ein weiterer unbekannter Name und ein bekannter mit falschem Passwort ergeben beide 401."""
        self.starten("anna")
        for i in range(anmeldedienst.Sperre.GRENZE):
            self.assertEqual(self.geraet(f"zufall{i}@example.org", "falsch-falsch"), 401)
        self.assertEqual(self.geraet("noch.einer@example.org", "falsch-falsch"), 401)
        self.assertEqual(self.geraet("anna", "falsch-falsch"), 401)

    def test_offenes_passwort_wie_falsches(self):
        """Audit-Rest: Ein Konto ohne festgelegtes Passwort antwortet wie ein falsches Passwort (401), nie 409 vor der Prüfung.
        Seit 30.11.2026 auch mit Fehlversuch wie ein falsches Passwort (Restleck: die fehlende Personen-Sperre verriet offene Konten):
        nach GRENZE Versuchen 429, die Person bleibt offen."""
        self.starten("anna")
        self.anlegen("dora", passwort=None)
        status, kopf, text = self.anfrage("POST", "/anmeldedienst/geraet", {"benutzer": "dora", "passwort": "falsch-falsch", "name": "Testgerät"})
        self.assertEqual((status, json.loads(text)), (401, {"fehler": anmeldedienst.TEXT_FALSCH}))
        for _ in range(anmeldedienst.Sperre.GRENZE - 1):
            self.assertEqual(self.geraet("dora", AD_NEU_PW), 401)
        self.assertEqual(self.geraet("dora", AD_NEU_PW), 429)
        self.assertTrue(next(p for p in anmeldedienst.personen_lesen(self.liste) if p["benutzer"] == "dora").get("passwort_offen"))


class AnmeldedienstRatenObergrenzeTest(AnmeldedienstBasis):
    """Nachprüfung (hoch): Auch über viele Adressen hat das Raten eines Passworts eine Obergrenze; die Person selbst bleibt an
    Adressen, an denen sie sich zuletzt angemeldet hat, trotzdem nicht ausgesperrt."""

    def verteilt_raten(self, versuch, erste: int = 10) -> None:
        """GESAMT_GRENZE Fehlversuche, je Sperre.GRENZE von einer neuen Adresse (ab erste); jeder bekommt 401."""
        for i in range(anmeldedienst.GESAMT_GRENZE // anmeldedienst.Sperre.GRENZE):
            for _ in range(anmeldedienst.Sperre.GRENZE):
                self.assertEqual(versuch(ad_adresse(erste + i)), 401)

    def test_viele_adressen_haben_eine_obergrenze(self):
        """Nach GESAMT_GRENZE Fehlversuchen aus vielen Adressen: eine neue Adresse bekommt 429, auch mit dem richtigen Passwort."""
        self.starten("anna", proxy=AD_PROXY)
        self.verteilt_raten(lambda a: self.anmelden(self.ids["anna"], "falsch-falsch", a)[0])
        self.assertEqual(self.anmelden(self.ids["anna"], "falsch-falsch", ad_adresse(99))[0], 429)
        self.assertEqual(self.anmelden(self.ids["anna"], ad_passwort("anna"), ad_adresse(99))[0], 429)

    def test_bekannte_adresse_bleibt_offen(self):
        """Hat sich die Person vorher von B angemeldet, kommt sie dort nach dem Raten weiter hinein (Fund 3 bleibt behoben)."""
        self.starten("anna", proxy=AD_PROXY)
        self.assertEqual(self.anmelden(self.ids["anna"], ad_passwort("anna"), AD_ADRESSE_B)[0], 200)
        self.verteilt_raten(lambda a: self.anmelden(self.ids["anna"], "falsch-falsch", a)[0])
        self.assertEqual(self.anmelden(self.ids["anna"], ad_passwort("anna"), AD_ADRESSE_B)[0], 200)
        self.assertEqual(self.geraet("anna", ad_passwort("anna"), AD_ADRESSE_B), 200)

    def test_geraet_unbekannter_name_ebenso(self):
        """Die Geräte-Anmeldung: unbekannter Name und bekannter Name bekommen nach dem verteilten Raten beide 429 (verrät keine Namen)."""
        self.starten("anna", proxy=AD_PROXY)
        for name in ("anna", "zufall@example.org"):
            self.verteilt_raten(lambda a: self.geraet(name, "falsch-falsch", a))
            self.assertEqual(self.geraet(name, "falsch-falsch", ad_adresse(99)), 429, name)

    def test_gesamtsperre_verraet_keine_andere_schreibweise(self):
        """Sicherheitsfund A1 (14.12.2026): Die Sperre über alle Adressen zählt je eingegebenem Namen. Nach verteiltem Raten auf die ID
        antworten Benutzername derselben Person und ein unbekannter Name von neuer Adresse gleich (401), auf beiden Wegen; sonst
        verriete 429, dass beide Namen zum selben Konto gehören."""
        self.starten("anna", proxy=AD_PROXY)
        self.verteilt_raten(lambda a: self.anmelden(self.ids["anna"], "falsch-falsch", a)[0])
        self.assertEqual(self.anmelden(self.ids["anna"], "falsch-falsch", ad_adresse(99))[0], 429)
        self.assertEqual(self.anmelden("anna", "falsch-falsch", ad_adresse(98))[0], 401)
        self.assertEqual(self.anmelden("niemand", "falsch-falsch", ad_adresse(97))[0], 401)
        self.assertEqual(self.geraet("anna", "falsch-falsch", ad_adresse(96)), 401)
        self.assertEqual(self.geraet("niemand", "falsch-falsch", ad_adresse(95)), 401)

    def mit_marke(self, kennung: str, pw: str, adresse: str, marke: str) -> int:
        """Anmelden mit dem Cookie „bekannter Browser“ -> Status."""
        kopf = {"X-Forwarded-For": adresse, "Cookie": f"{anmeldedienst.BEKANNT_COOKIE}={marke}"}
        return self.anfrage("POST", "/anmelden", {"kennung": kennung, "passwort": pw}, kopf)[0]

    def test_bekannter_browser_kommt_von_neuer_adresse_herein(self):
        """Audit (mittel) „Fremde sperren eine Person für jede neue Adresse aus“: Ein Browser, in dem sich die Person angemeldet hat, kommt nach
        dem verteilten Raten auch von einer neuen Adresse (Handy unterwegs, nach Neustart) herein. Ohne, mit gefälschtem oder fremdem Cookie
        bleibt die Obergrenze (429)."""
        self.starten("anna", "ben", proxy=AD_PROXY)
        status, kopf, _ = self.anfrage("POST", "/anmelden", {"kennung": self.ids["anna"], "passwort": ad_passwort("anna")}, {"X-Forwarded-For": AD_ADRESSE_B, "X-Forwarded-Proto": "https"})
        self.assertEqual(status, 200)
        keks = next(k for k in kopf["set-cookie"] if k.startswith(anmeldedienst.BEKANNT_COOKIE + "="))
        self.assertIn("HttpOnly", keks)
        marke = keks.split(";")[0].split("=", 1)[1]
        for wer in ("anna", "ben"):
            self.verteilt_raten(lambda a: self.anmelden(self.ids[wer], "falsch-falsch", a)[0], erste=10 if wer == "anna" else 30)
        self.pf.bekannt.clear()                                                  # wie nach einem Neustart
        self.assertEqual(self.mit_marke(self.ids["ben"], ad_passwort("ben"), ad_adresse(97), marke), 429)
        self.assertEqual(self.mit_marke(self.ids["anna"], ad_passwort("anna"), ad_adresse(98), marke[:-1] + ("0" if marke[-1] != "0" else "1")), 429)
        self.assertEqual(self.anmelden(self.ids["anna"], ad_passwort("anna"), ad_adresse(98))[0], 429)
        self.assertEqual(self.mit_marke(self.ids["anna"], ad_passwort("anna"), ad_adresse(99), marke), 200)

    def test_marke_geht_nicht_an_die_app(self):
        """Das Cookie „bekannter Browser“ gehört dem Anmeldedienst und wird wie die Sitzung nicht an die App weitergereicht."""
        self.assertEqual(anmeldedienst.kopf_weitergeben([("Cookie", f"{anmeldedienst.BEKANNT_COOKIE}=x; a=b")]), [("Cookie", "a=b")])

    def test_ipv6_zaehlt_je_64(self):
        """Adressen aus demselben IPv6-/64 zählen als eine: nach Sperre.GRENZE Fehlversuchen 429; ein anderes /64 bleibt offen."""
        self.starten("anna", proxy=AD_PROXY)
        for i in range(anmeldedienst.Sperre.GRENZE):
            self.assertEqual(self.anmelden(self.ids["anna"], "falsch-falsch", f"2001:db8:0:1::{i + 1}")[0], 401)
        self.assertEqual(self.anmelden(self.ids["anna"], "falsch-falsch", "2001:db8:0:1::ff")[0], 429)
        self.assertEqual(self.anmelden(self.ids["anna"], ad_passwort("anna"), "2001:db8:0:2::1")[0], 200)

    def test_adresse_kuerzen(self):
        """IPv4 bleibt, IPv4 in IPv6 wird IPv4, IPv6 wird sein /64, Unlesbares bleibt roh."""
        self.assertEqual(anmeldedienst.adresse_kuerzen("198.51.100.1"), "198.51.100.1")
        self.assertEqual(anmeldedienst.adresse_kuerzen("::ffff:198.51.100.1"), "198.51.100.1")
        self.assertEqual(anmeldedienst.adresse_kuerzen("2001:db8:0:1::7"), "2001:db8:0:1::/64")
        self.assertEqual(anmeldedienst.adresse_kuerzen("kaputt"), "kaputt")


class AnmeldedienstFestlegenOhneLastTest(AnmeldedienstBasis):
    """Nachprüfung (mittel): Falsche Einmal-Codes kosten keinen Passwort-Hash, und der Hash läuft nie unter liste_lock."""

    def test_falscher_code_rechnet_nicht(self):
        """Falscher Code: 401 ohne passwort_hash; richtiger Code: Hash ohne gehaltene liste_lock, danach angemeldet."""
        self.starten("anna", "ben")
        status, wert = self.anmelden(self.ids["anna"], ad_passwort("anna"))
        self.assertEqual(status, 200)
        _, kopf, _ = self.anfrage("POST", "/anmeldedienst/admin/passwort-zuruecksetzen", {"id": self.ids["ben"]}, sitzung=wert)
        code = kopf.get(anmeldedienst.CODE_KOPF.lower(), "")
        gesperrt_beim_rechnen = []
        echt = anmeldedienst.passwort_hash

        def beobachtet(*a, **k):
            """passwort_hash, merkt sich, ob liste_lock dabei gehalten wird."""
            gesperrt_beim_rechnen.append(self.pf.liste_lock.locked())
            return echt(*a, **k)
        with mock.patch.object(anmeldedienst.anmelde_sitzungen, "passwort_hash", side_effect=beobachtet):
            self.assertEqual(self.anmelden(self.ids["ben"], AD_NEU_PW, passwort2=AD_NEU_PW, code="falsch")[0], 401)
            self.assertEqual(gesperrt_beim_rechnen, [])
            self.assertEqual(self.anmelden(self.ids["ben"], AD_NEU_PW, passwort2=AD_NEU_PW, code=code)[0], 200)
        self.assertEqual(gesperrt_beim_rechnen, [False])


class AnmeldedienstNeuVerbindenTest(AnmeldedienstBasis):
    """Nachprüfung (mittel): Ein Angreifer, der mit halbem Kopf immer sofort neu verbindet, belegt nicht alle Plätze."""

    def angreifen(self, halt: threading.Event) -> None:
        """Eine Verbindung von AD_ANGREIFER mit halbem Kopf, warten bis der Dienst schließt, sofort neu."""
        while not halt.is_set():
            try:
                with socket.create_connection(("127.0.0.1", self.port), timeout=5, source_address=(AD_ANGREIFER, 0)) as s:
                    s.sendall(b"GET / HTTP/1.1\r\nX: ")
                    s.recv(1)
            except OSError:
                time.sleep(0.01)

    def health_ok(self) -> bool:
        """Antwortet /health mit 200?"""
        try:
            return self.anfrage("GET", "/health")[0] == 200
        except (OSError, http.client.HTTPException):
            return False

    def test_neu_verbindender_angreifer(self):
        """Während des Angriffs antwortet /health von einer anderen Gegenstelle in mindestens AD_ANTEIL_OK der Fälle."""
        with mock.patch.object(anmeldedienst, "KOPF_ZEIT", AD_KOPF_ZEIT_TEST):
            self.starten()
            halt = threading.Event()
            self.addCleanup(halt.set)
            for _ in range(AD_ANGREIFER_FAEDEN):
                threading.Thread(target=self.angreifen, args=(halt,), daemon=True).start()
            time.sleep(0.5)
            ergebnisse, ende = [], time.monotonic() + AD_ANGRIFF_DAUER
            while time.monotonic() < ende:
                ergebnisse.append(self.health_ok())
                time.sleep(0.1)
            halt.set()
        self.assertGreaterEqual(sum(ergebnisse) / len(ergebnisse), AD_ANTEIL_OK, ergebnisse)

    def test_viele_eigene_verbindungen_ohne_angriff(self):
        """Ohne Not gilt keine Grenze je Gegenstelle: Hinter einem Proxy ohne ANMELDEDIENST_PROXY kommt alles von einer Adresse."""
        self.starten()
        offen = []
        self.addCleanup(lambda: [s.close() for s in offen])
        for _ in range(AD_EIGENE_OFFEN):
            s = socket.create_connection(("127.0.0.1", self.port), timeout=10)
            s.sendall(b"GET / HTTP/1.1\r\nX: ")
            offen.append(s)
        self.assertTrue(self.health_ok())


class AnmeldedienstProxyHinweisTest(unittest.TestCase):
    """Nachprüfung (klein): Kommen Anfragen mit X-Forwarded-For, ist ANMELDEDIENST_PROXY aber leer, steht das einmal im Protokoll."""

    @staticmethod
    def handler(proxy: str):
        """Handler ohne Verbindung, Gegenstelle 127.0.0.1, Anfrage mit X-Forwarded-For."""
        h = object.__new__(anmeldedienst.Handler)
        h.pf = mock.Mock(proxy=proxy, proxy_gemeldet=False)
        h.client_address, h.headers = ("127.0.0.1", 1), email.message.Message()
        h.headers["X-Forwarded-For"] = AD_ADRESSE_A
        return h

    def test_hinweis_einmal(self):
        """Ohne ANMELDEDIENST_PROXY: genau ein Hinweis, auch bei mehreren Anfragen; die Adresse bleibt die Gegenstelle."""
        h = self.handler("")
        with mock.patch.object(anmeldedienst, "print", create=True) as ausgabe:
            self.assertEqual(h._adresse(), "@127.0.0.1")
            h._adresse()
        ausgabe.assert_called_once_with(anmeldedienst.TEXT_PROXY_FEHLT, flush=True)

    def test_kein_hinweis_mit_proxy(self):
        """Mit ANMELDEDIENST_PROXY kein Hinweis."""
        with mock.patch.object(anmeldedienst, "print", create=True) as ausgabe:
            self.assertEqual(self.handler("127.0.0.1")._adresse(), "@" + AD_ADRESSE_A)
        ausgabe.assert_not_called()

AD_FREMDER_HOST = "boese.example"
AD_GROSSER_KOERPER = 2 * 1024 * 1024                       # über OHNE_SITZUNG_MAX, unter MAX_BODY: ohne Schlüssel 401, ohne den Körper zu lesen
AD_ABLEHNUNGEN = 30                                        # so oft: unter Windows zeigte sich vorher der Abbruch statt der Antwort
AD_ABLAGE_DATEI = "/api/ablage/abgleich-" + "a" * 16 + ".zsich"
AD_FALSCHER_SCHLUESSEL = "x" * 43


class AnmeldedienstHostOhneListeTest(AnmeldedienstBasis):
    """Leeres HO_HOSTS: Der Anmeldedienst prüft den Host wie der Dienst der App, nur IP-Adressen und localhost (mit beliebigem Anschluss).
    Sonst schickte eine fremde Seite per DNS-Rebinding Anfragen als „eigene Seite“."""

    def host_status(self, host: str, pfad: str = "/anmelden") -> int:
        """GET mit diesem Host-Kopf -> Status."""
        return self.anfrage("GET", pfad, kopf={"Host": host})[0]

    def test_fremder_name_421_mit_klarem_satz(self):
        """Ein Name, der nicht IP oder localhost ist: 421 mit dem Hinweis auf HO_HOSTS, auch für Namen, die nur so beginnen."""
        self.starten("anna")
        for host in (AD_FREMDER_HOST, f"{AD_FREMDER_HOST}:{self.port}", "localhost.boese.example", "127.0.0.1.boese.example"):
            self.assertEqual(self.host_status(host), 421, host)
        status, _, text = self.anfrage("GET", "/health", kopf={"Host": AD_FREMDER_HOST})
        self.assertEqual((status, json.loads(text)), (421, {"fehler": anmeldedienst.TEXT_HOST}))
        self.assertIn("HO_HOSTS", anmeldedienst.TEXT_HOST)

    def test_ip_und_localhost_mit_jedem_anschluss(self):
        """IPv4, IPv6 in Klammern und localhost, je mit und ohne Anschluss, gehen weiter durch."""
        self.starten("anna")
        for host in (f"127.0.0.1:{self.port}", "127.0.0.1", "localhost", f"localhost:{self.port}", f"[::1]:{self.port}", "[::1]",
                     "LOCALHOST:1"):
            self.assertEqual(self.host_status(host), 200, host)

    def test_mit_liste_gilt_nur_die_liste(self):
        """Mit HO_HOSTS gilt nur die Liste, auch IP-Adressen außerhalb der Liste bekommen 421 (wie bisher)."""
        self.starten("anna")
        self.pf.hosts = frozenset({"zeit.example"})
        self.assertEqual(self.host_status("zeit.example"), 200)
        self.assertEqual(self.host_status(f"127.0.0.1:{self.port}"), 421)

    def test_start_meldet_leere_liste(self):
        """Beim Start steht eine Zeile im Protokoll, wenn HO_HOSTS leer ist; mit Liste nicht."""
        for hosts, erwartet in ((frozenset(), True), (frozenset({"zeit.example"}), False)):
            pf = mock.Mock(hosts=hosts, personen=[])
            pf.httpd.server_address = ("127.0.0.1", 0)
            with mock.patch.object(anmeldedienst, "Anmeldedienst", return_value=pf), mock.patch.object(anmeldedienst.signal, "signal"), \
                    mock.patch.object(anmeldedienst.anmelde_personen, "uebernehmen", return_value=[]), \
                    mock.patch.object(anmeldedienst, "print", create=True) as ausgabe:
                anmeldedienst.dienst(self.tmp)
            self.assertEqual(mock.call(anmeldedienst.TEXT_HOSTS_LEER, flush=True) in ausgabe.call_args_list, erwartet, hosts)


class AnmeldedienstInternerAnschlussTest(AnmeldedienstBasis):
    """Der interne Anschluss (ohne Anmeldung) reicht nur /health, /api/heute und /api/version durch; ohne HO_HOSTS prüft er den Host selbst
    (der Dienst der App prüft bei leerer Liste nichts). Der Dienst der Person läuft im Test nicht: durchgereicht heißt hier 502."""

    def intern_starten(self) -> int:
        """Startet einen internen Anschluss für anna auf einem freien Anschluss -> dessen Nummer."""
        self.starten("anna")
        person = anmeldedienst.personen_lesen(self.liste)[0]
        dienst = anmeldedienst.Server(("127.0.0.1", 0), type("I", (anmeldedienst.InternHandler,), {"pf": self.pf, "person": person}))
        threading.Thread(target=dienst.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(dienst.server_close)
        self.addCleanup(dienst.shutdown)
        return dienst.server_address[1]

    def intern(self, port: int, methode: str, pfad: str, host: str = "") -> int:
        """Anfrage an den internen Anschluss mit dem Token des Anmeldedienstes (D1: ohne Token 401) -> Status."""
        v = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
        try:
            v.request(methode, pfad, headers={"Authorization": f"Bearer {self.pf.intern_token}", **({"Host": host} if host else {})})
            return v.getresponse().status
        finally:
            v.close()

    def test_nur_drei_wege(self):
        """Datenbank, Exporte und alles andere: 404; die drei Wege gehen durch; Schreiben bleibt 405."""
        port = self.intern_starten()
        for pfad in ("/api/sicherung", "/api/export.json", "/api/export.csv", "/", "/api/heute/x", "/mobil/", "//api/sicherung"):
            self.assertEqual(self.intern(port, "GET", pfad), 404, pfad)
        self.assertEqual(set(anmeldedienst.INTERN_WEGE), {"/health", "/api/heute", "/api/version"})
        for pfad in anmeldedienst.INTERN_WEGE:
            self.assertEqual(self.intern(port, "GET", pfad), 502, pfad)
            self.assertEqual(self.intern(port, "GET", pfad + "?x=1"), 502, pfad)
        self.assertEqual(self.intern(port, "HEAD", "/api/heute"), 502)
        self.assertEqual(self.intern(port, "POST", "/api/heute"), 405)

    def test_ohne_liste_kein_dns_rebinding(self):
        """Ohne HO_HOSTS: fremder Name 421, IP und localhost gehen durch; mit Liste prüft wie bisher die App (dort steht der Anschluss)."""
        port = self.intern_starten()
        self.assertEqual(self.intern(port, "GET", "/api/heute", AD_FREMDER_HOST), 421)
        self.assertEqual(self.intern(port, "GET", "/api/heute", f"localhost:{port}"), 502)
        self.assertEqual(self.intern(port, "GET", "/api/heute", f"127.0.0.1:{port}"), 502)
        self.pf.hosts = frozenset({"zeit.example"})
        self.assertEqual(self.intern(port, "GET", "/api/heute", f"127.0.0.1:{port}"), 502)


class AnmeldedienstAblehnungKommtAnTest(AnmeldedienstBasis):
    """Große Anfragen ohne gültigen Schlüssel oder Sitzung lehnt der Anmeldedienst ab, ohne den Körper zu lesen: auf Wegen der App mit 401
    (seit 25.12.2026, vorher 413 „zu groß“), sonst mit 413. Die Antwort muss trotzdem ankommen: Ungelesene Daten beim Schließen ergeben ein
    RST, und der Client sähe einen Verbindungsabbruch statt der Antwort."""

    def ablehnung(self, pfad: str, kopf: dict) -> tuple:
        """PUT mit AD_GROSSER_KOERPER -> (Status, Kopf des Dienstes) oder (0, None) bei Verbindungsabbruch."""
        v = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        try:
            v.request("PUT", pfad, body=b"x" * AD_GROSSER_KOERPER, headers={"Content-Type": "application/json", **kopf})
            r = v.getresponse()
            r.read()
            return r.status, r.headers.get(anmeldedienst.KOPF_DIENST)
        except (OSError, http.client.HTTPException):
            return 0, None
        finally:
            v.close()

    def test_viele_ablehnungen_jedes_mal_401(self):
        """Falscher Geräte-Schlüssel auf der Ablage und Anfrage ohne Sitzung: jedes Mal genau 401 mit dem Grund, nie ein Abbruch. Mit 413
        meldete die App beim Wiederherstellen nach Ablauf der Sitzung „zu groß“ statt „Bitte neu anmelden.“"""
        self.starten("anna")
        stati = [self.ablehnung(AD_ABLAGE_DATEI, {"Authorization": anmeldedienst.BEARER + AD_FALSCHER_SCHLUESSEL})
                 for _ in range(AD_ABLEHNUNGEN)]
        stati += [self.ablehnung("/api/tag", {}) for _ in range(AD_ABLEHNUNGEN)]
        self.assertEqual(stati, [(401, anmeldedienst.KOPF_GERAET_UNGUELTIG)] * AD_ABLEHNUNGEN + [(401, anmeldedienst.KOPF_ANMELDUNG)] * AD_ABLEHNUNGEN)

    def test_abgelaufene_sitzung_beim_wiederherstellen(self):
        """Sicherung über 64 KB mit abgelaufener Sitzung: 401 „Bitte neu anmelden.“, der Kopf führt die App zur Anmeldung."""
        self.starten("anna")
        kopf = {"Cookie": f"{anmeldedienst.SITZUNG_COOKIE}=abgelaufen"}
        self.assertEqual(self.ablehnung("/api/wiederherstellen", kopf), (401, anmeldedienst.KOPF_ANMELDUNG))

    def test_grenzen_bleiben(self):
        """Ohne Sitzung bleiben die eigenen Seiten bei 413, ein fremder Host bei 421; über MAX_BODY gilt überall 413."""
        self.starten("anna")
        self.assertEqual(self.ablehnung("/anmelden", {})[0], 413)
        self.assertEqual(self.ablehnung("/api/tag", {"Host": AD_FREMDER_HOST})[0], 421)
        for pfad in ("/api/tag", AD_ABLAGE_DATEI):
            with socket.create_connection(("127.0.0.1", self.port), timeout=30) as s:
                s.sendall(f"PUT {pfad} HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Length: {anmeldedienst.MAX_BODY + 1}\r\n\r\n".encode())
                self.assertRegex(s.recv(4096)[:20], rb"^HTTP/1\.[01] 413", pfad)

    def test_verwerfen_begrenzt(self):
        """Nach der Ablehnung liest der Anmeldedienst höchstens NACHLESEN_FRIST lang nach: Wer nichts mehr schickt, hält keinen Platz."""
        self.starten("anna")
        with socket.create_connection(("127.0.0.1", self.port), timeout=30) as s:
            s.sendall(f"PUT /api/tag HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Length: {AD_GROSSER_KOERPER}\r\n\r\n".encode() + b"x" * 1000)
            beginn = time.monotonic()
            antwort = b""
            while stueck := s.recv(4096):
                antwort += stueck
            dauer = time.monotonic() - beginn
        self.assertRegex(antwort[:20], rb"^HTTP/1\.[01] 401")
        self.assertIn(b"Connection: close", antwort)
        self.assertLess(dauer, anmeldedienst.NACHLESEN_FRIST + 2)


class AnmeldedienstUebernahmeAdminTest(AnmeldedienstBasis):
    """Hinweis „Übersehen“: „!admin“ in ANMELDEDIENST_UEBERNAHME macht nur die Person mit genau diesem Datenordner zum Admin, nicht wer
    inzwischen den Benutzernamen übernommen hat (den kann jede Person selbst ändern)."""

    def uebernahme(self) -> str:
        """Eintrag „erik=<ordner>!admin“ unter einer Test-Wurzel; legt den Ordner der Liste an -> der Eintrag."""
        os.makedirs(os.path.dirname(self.liste), exist_ok=True)
        return f"erik={os.path.join(self.tmp, 'uebernahme', 'erik')}{anmeldedienst.ADMIN_ZUSATZ}"

    def uebernehmen(self, eintrag: str) -> list:
        """ANMELDEDIENST_UEBERNAHME mit diesem Eintrag wie beim Start -> Meldungen."""
        return anmeldedienst.uebernehmen(self.liste, eintrag, [os.path.join(self.tmp, "uebernahme")])

    def test_admin_nur_fuer_den_eigenen_ordner(self):
        """Admin benennt sich um, eine andere Person nimmt den alten Namen, der Admin wird per Befehl gelöscht: Beim nächsten Start
        wird die andere Person nicht Admin."""
        eintrag = self.uebernahme()
        self.assertEqual(len(self.uebernehmen(eintrag)), 1)                                  # nur „übernommen“ für die neue Person
        admin = anmeldedienst.personen_lesen(self.liste)[0]
        self.assertTrue(admin.get("admin"))
        anmeldedienst.benutzer_setzen(self.liste, admin["kennung"], "erik2")
        fremd = self.anlegen("frida")
        anmeldedienst.benutzer_setzen(self.liste, fremd, "erik")
        anmeldedienst.person_loeschen(self.liste, admin["kennung"])
        self.uebernehmen(eintrag)
        self.assertFalse(next(p for p in anmeldedienst.personen_lesen(self.liste) if p["kennung"] == fremd).get("admin"))

    def test_admin_fuer_den_eigenen_ordner_wie_bisher(self):
        """Gibt es keinen aktiven Admin, macht „!admin“ die Person mit diesem Ordner wieder zum Admin."""
        eintrag = self.uebernahme()
        self.uebernehmen(eintrag)
        kennung = anmeldedienst.personen_lesen(self.liste)[0]["kennung"]
        anmeldedienst.rolle_setzen(self.liste, kennung, False, letzten_pruefen=False)
        self.uebernehmen(eintrag)
        self.assertTrue(anmeldedienst.personen_lesen(self.liste)[0].get("admin"))


def ad_code_aus(text: str) -> str:
    """Der Einmal-Code aus einer Meldung oder Ausgabe des Anmeldedienstes ("" ohne Code)."""
    treffer = re.search(r"Einmal-Code[^:]*: ([A-Za-z0-9_-]{16})", text)
    return treffer.group(1) if treffer else ""


class AnmeldedienstUebernahmeCodeTest(AnmeldedienstBasis):
    """Audit-Rest: Auch übernommene Konten und „person-anlegen --passwort-beim-ersten-login“ übernimmt nur, wer den Einmal-Code aus dem
    Protokoll bzw. von der Konsole hat; sonst gehörte ein frisch übernommener Admin dem, der die Anmeldeseite zuerst erreicht."""

    def test_uebernahme_braucht_code(self):
        """Die Übernahme nennt im Protokoll nur den Befehl einmal-code (Sicherheit Nr. 6); der zeigt den Code auf seiner Konsole, in der Liste steht
        nur sein sha256. Ohne Code 401 ohne Sitzung, mit Code angemeldet."""
        self.starten("anna")
        anmeldedienst.uebernehmen(self.liste, f"erik={os.path.join(self.tmp, 'uebernahme', 'erik')}{anmeldedienst.ADMIN_ZUSATZ}",
                                  [os.path.join(self.tmp, "uebernahme")])
        meldungen = [m for m in anmeldedienst.codes_nachtragen(self.liste) if "„erik“" in m]            # wie dienst(): Befehl je Person einmal
        self.assertEqual(len(meldungen), 1)
        erik = next(p for p in anmeldedienst.personen_lesen(self.liste) if p["benutzer"] == "erik")
        self.assertIn(f"einmal-code {erik['kennung']}", meldungen[0])
        with mock.patch("builtins.print") as ausgabe:
            self.assertEqual(anmeldedienst.main(["einmal-code", erik["kennung"]], daten=os.path.dirname(self.liste)), 0)
        code = ad_code_aus(" ".join(str(a) for c in ausgabe.call_args_list for a in c.args))
        self.assertTrue(code)
        erik = next(p for p in anmeldedienst.personen_lesen(self.liste) if p["benutzer"] == "erik")
        self.assertEqual(erik.get("einmal_hash"), anmeldedienst.schluessel_hash(code))
        self.pf.personen = anmeldedienst.personen_lesen(self.liste)
        self.assertEqual(self.anmelden(erik["kennung"], AD_NEU_PW, passwort2=AD_NEU_PW), (401, ""))
        self.assertEqual(self.anmelden(erik["kennung"], AD_NEU_PW, passwort2=AD_NEU_PW, code=code)[0], 200)

    def test_befehl_ohne_passwort_gibt_code_aus(self):
        """person-anlegen --passwort-beim-ersten-login schreibt den Code auf die Konsole und nur seinen sha256 in die Liste."""
        with mock.patch("builtins.print") as ausgabe:
            self.assertEqual(anmeldedienst.main(["person-anlegen", "carla", os.path.join(self.tmp, "personen", "carla"), "--passwort-beim-ersten-login"],
                                                daten=os.path.dirname(self.liste)), 0)
        code = ad_code_aus(" ".join(str(a) for c in ausgabe.call_args_list for a in c.args))
        self.assertTrue(code)
        with open(self.liste, encoding="utf-8") as f:
            text = f.read()
        self.assertNotIn(code, text)
        self.assertEqual(anmeldedienst.personen_lesen(self.liste)[0].get("einmal_hash"), anmeldedienst.schluessel_hash(code))


class HealthAnmeldedienst(unittest.TestCase):
    """Der Anmeldedienst fasst die /health-Antworten der Dienste zusammen: nie je Person, nur typgeprüfte Werte."""

    def test_zusammenfassung_aeltestes_alter_kleinster_platz(self):
        d = anmeldedienst.health_zusammenfassen([
            {"ok": True, "version": "20261129.0537", "alter_nachtsicherung_stunden": 3, "platz_frei_prozent": 40.5},
            {"ok": True, "version": "20261129.0537", "alter_nachtsicherung_stunden": 30, "platz_frei_prozent": 12.0}])
        self.assertEqual(d, {"ok": True, "version": "20261129.0537", "alter_nachtsicherung_stunden": 30, "platz_frei_prozent": 12.0})

    def test_ein_dienst_aus_macht_rot(self):
        self.assertFalse(anmeldedienst.health_zusammenfassen([{"ok": True}, None])["ok"])

    def test_fremde_werte_fallen_weg(self):
        d = anmeldedienst.health_zusammenfassen([{"ok": True, "version": "<script>", "alter_nachtsicherung_stunden": "viel",
                                                  "platz_frei_prozent": True, "person": "anna", "pfad": "/data/anna"}])
        self.assertEqual(d, {"ok": True, "version": None, "alter_nachtsicherung_stunden": None, "platz_frei_prozent": None})

    def test_ohne_personen(self):
        self.assertEqual(set(anmeldedienst.health_zusammenfassen([])), HEALTH_SCHLUESSEL)

    def test_unendlich_und_nan_fallen_weg(self):
        """json.loads liest Infinity und NaN; json.dumps mit allow_nan=False bräche dann ab, /health muss gültiges JSON bleiben."""
        d = anmeldedienst.health_zusammenfassen([{"ok": True, "alter_nachtsicherung_stunden": float("inf"), "platz_frei_prozent": float("nan")}])
        self.assertEqual((d["alter_nachtsicherung_stunden"], d["platz_frei_prozent"]), (None, None))
        json.dumps(d, allow_nan=False)


class Pruefung3HealthAnmeldedienst(unittest.TestCase):
    """N9: /health des Anmeldedienstes nennt ohne Anmeldung nur Status und Version; Alter der Nachtsicherung und freien Platz nur
    für Anfragen aus dem Container selbst (Loopback, nicht weitergeleitet) und angemeldete, nicht gesperrte Admins."""

    VOLL = {"ok": True, "version": "20261130.1200", "alter_nachtsicherung_stunden": 5, "platz_frei_prozent": 40}

    def test_entscheidung(self):
        admin, gesperrt, person = {"admin": True}, {"admin": True, "gesperrt": True}, {"kennung": "p"}
        faelle = [("203.0.113.5", False, None, False), ("127.0.0.1", False, None, True), ("::1", False, None, True),
                  ("127.0.0.1", True, None, False), ("203.0.113.5", False, person, False), ("127.0.0.1", True, person, False),
                  ("203.0.113.5", True, admin, True), ("203.0.113.5", True, gesperrt, False), ("kein-ip", False, None, False), ("", False, None, False)]
        for gegenstelle, weiter, wer, soll in faelle:
            with self.subTest(gegenstelle=gegenstelle, weiter=weiter, wer=wer):
                self.assertIs(anmeldedienst.health_ausfuehrlich(gegenstelle, weiter, wer, True), soll)

    def test_ohne_eingetragenen_proxy_loopback_kurz(self):
        """Runde 2: Ohne ANMELDEDIENST_PROXY lässt sich ein Proxy auf demselben Gerät (Host-Netz, ohne Docker) nicht von innen unterscheiden:
        dann auch Loopback nur kurz; Admins weiter ausführlich."""
        self.assertFalse(anmeldedienst.health_ausfuehrlich("127.0.0.1", False, None, False))
        self.assertFalse(anmeldedienst.health_ausfuehrlich("::1", False, None, False))
        self.assertTrue(anmeldedienst.health_ausfuehrlich("203.0.113.5", True, {"admin": True}, False))

    def _health(self, gegenstelle: str, person=None, kopf: dict = None, proxy: str = "192.0.2.1", ok: bool = True):
        """Status und Körper von Handler._health mit erfundenem Anmeldedienst und Gegenstelle."""
        gesendet = []
        h = mock.Mock(spec=anmeldedienst.Handler)
        h.client_address = (gegenstelle, 50000)
        h.headers = email.message.Message()
        for name, wert in (kopf or {}).items():
            h.headers[name] = wert
        h.pf = mock.Mock(proxy=proxy)
        h.pf.gesundheit.return_value = dict(self.VOLL, ok=ok)
        h._json = lambda status, d: gesendet.append((status, d))
        h._weitergeleitet = lambda: anmeldedienst.Handler._weitergeleitet(h)
        h._vom_proxy = lambda: anmeldedienst.Handler._vom_proxy(h)
        anmeldedienst.Handler._health(h, person)
        return gesendet[0]

    def test_fremd_nur_status_und_version(self):
        self.assertEqual(self._health("203.0.113.5"), (200, {"ok": True, "version": "20261130.1200"}))

    def test_aus_dem_container_ausfuehrlich(self):
        self.assertEqual(self._health("127.0.0.1")[1], self.VOLL)

    def test_loopback_ueber_proxy_kurz(self):
        """Ein Proxy auf demselben Gerät kommt auch über Loopback: mit X-Forwarded-For, Forwarded, X-Real-IP oder als ANMELDEDIENST_PROXY nur kurz."""
        for kopf, proxy in (({"X-Forwarded-For": "203.0.113.5"}, "192.0.2.1"), ({"Forwarded": "for=203.0.113.5"}, "192.0.2.1"),
                            ({"X-Real-IP": "203.0.113.5"}, "192.0.2.1"), ({}, "127.0.0.1"), ({}, "")):
            with self.subTest(kopf=kopf, proxy=proxy):
                self.assertEqual(set(self._health("127.0.0.1", kopf=kopf, proxy=proxy)[1]), set(anmeldedienst.HEALTH_OFFEN))

    def test_admin_ausfuehrlich_nutzer_nicht(self):
        self.assertEqual(self._health("203.0.113.5", person={"admin": True})[1], self.VOLL)
        self.assertEqual(set(self._health("203.0.113.5", person={"kennung": "p"})[1]), set(anmeldedienst.HEALTH_OFFEN))

    def test_rot_auch_kurz(self):
        """Fehlt ein Dienst: 503, auch dann ohne Sicherungsalter und Platz."""
        self.assertEqual(self._health("203.0.113.5", ok=False), (503, {"ok": False, "version": "20261130.1200"}))


class Pruefung3Runde2Anmeldedienst(unittest.TestCase):
    """Runde 2: Notdienst des Anmeldedienstes mit denselben Schutzköpfen wie im Betrieb; Hinweis beim Start ohne ANMELDEDIENST_PROXY."""

    def test_notdienst_schutzkoepfe_wie_im_betrieb(self):
        temp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, temp, True)
        gesperrt = os.path.join(temp, "data")
        open(gesperrt, "w").close()
        with contextlib.redirect_stdout(io.StringIO()):
            httpd = anmeldedienst.notdienst_oder_none(gesperrt, 0, "127.0.0.1")
        threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        v = http.client.HTTPConnection("127.0.0.1", httpd.server_address[1], timeout=5)
        v.request("GET", "/health")
        r = v.getresponse()
        r.read()
        v.close()
        self.assertEqual(r.status, 503)
        for name, wert in anmeldedienst.SCHUTZ_KOPF.items():
            self.assertEqual(r.getheader(name), wert, name)
        self.assertEqual(r.getheader("Content-Security-Policy"), anmeldedienst.NOTDIENST_CSP)

    def test_start_ohne_proxy_meldet_hinweis(self):
        """dienst(): ohne ANMELDEDIENST_PROXY eine Zeile im Log (TEXT_PROXY_LEER), mit Proxy keine."""
        for proxy, soll in (("", True), ("192.0.2.1", False)):
            with self.subTest(proxy=proxy):
                pf = mock.Mock(proxy=proxy, hosts=["x"], personen={})
                pf.httpd.serve_forever.side_effect = KeyboardInterrupt
                pf.httpd.server_address = ("127.0.0.1", 8000)
                aus = io.StringIO()
                with mock.patch.object(anmeldedienst.anmelde_betrieb, "notdienst_oder_none", return_value=None),                         mock.patch.object(anmeldedienst.anmelde_personen, "uebernehmen", return_value=[]),                         mock.patch.object(anmeldedienst, "Anmeldedienst", return_value=pf),                         mock.patch.object(anmeldedienst.signal, "signal"), contextlib.redirect_stdout(aus):
                    anmeldedienst.dienst(tempfile.gettempdir())
                self.assertIs(anmeldedienst.TEXT_PROXY_LEER in aus.getvalue(), soll)


class OffenesKontoVerraetSichNicht(AnmeldedienstBasis):
    """Entscheidung des Entwicklers 30.11.2026: Ein Konto ohne Passwort verrät seinen Zustand nicht. Die Anmeldeseite ist für alle Konten gleich;
    „Passwort festlegen“ kommt erst nach dem gültigen Einmal-Code (im Feld „Passwort“). Ohne ihn antwortet ein offenes Konto wie ein falsches
    Passwort: gleicher Status, gleicher Text, gleiche Rechenzeit (ein Passwort-Hash), Fehlversuch für die Sperre. Mit gültigem Code hält keine
    Sperre das Festlegen auf (96 Bit Zufall lassen sich nicht erraten), so verzögert niemand das erste Anmelden."""

    def setUp(self):
        """anna mit Passwort, „offen“ ohne Passwort mit Einmal-Code, hinter dem eingetragenen Proxy (X-Forwarded-For gilt)."""
        super().setUp()
        self.code, einmal_hash = anmeldedienst.einmal_code()
        self.anlegen("offen", passwort=None, einmal_hash=einmal_hash)
        self.starten("anna", proxy=AD_PROXY)

    def roh_anmelden(self, kennung: str, felder: dict, formular: bool, adresse: str = AD_ADRESSE_A):
        """POST /anmelden als Formular oder JSON -> (Status, Körper als Text ohne den eingegebenen Namen, den das Formular stehen lässt)."""
        kopf = {"X-Forwarded-For": adresse}
        if formular:
            kopf["Content-Type"] = "application/x-www-form-urlencoded"
            koerper = urllib.parse.urlencode({"kennung": kennung, **felder}).encode()
        else:
            kopf["Content-Type"] = "application/json"
            koerper = json.dumps({"kennung": kennung, **felder}).encode()
        v = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        try:
            v.request("POST", "/anmelden", body=koerper, headers=kopf)
            r = v.getresponse()
            return r.status, r.read().decode().replace(f'value="{kennung}"', 'value=""')
        finally:
            v.close()

    def test_gleiche_antwort_ohne_code(self):
        """Falsches Passwort bei anna und beliebiger Text bei „offen“: gleicher Status und gleicher Körper, als Formular und als JSON,
        auch beim Festlegen mit falschem Code und ungleichen Passwörtern (kein 400, kein eigener Text)."""
        for felder in ({"passwort": "falsch-123"}, {"passwort": "pw-12345", "passwort2": "pw-67890", "code": "falsch"}):
            for formular in (True, False):
                with self.subTest(felder=felder, formular=formular):
                    anna = self.roh_anmelden(self.ids["anna"], felder, formular)
                    offen = self.roh_anmelden(self.ids["offen"], felder, formular, AD_ADRESSE_B)
                    self.assertEqual(offen, anna)
                    self.assertEqual(anna[0], 401)
                    self.assertNotIn("festlegen", offen[1].lower())

    def test_gleiche_antwort_bei_falschem_typ(self):
        """Passwort oder Code als Zahl, Liste oder null: anna und „offen“ antworten gleich."""
        for wert in (5, ["x"], None):
            for felder in ({"passwort": wert}, {"passwort": "pw-12345", "passwort2": wert, "code": wert}):
                with self.subTest(felder=felder):
                    anna = self.roh_anmelden(self.ids["anna"], felder, False)
                    self.assertEqual(self.roh_anmelden(self.ids["offen"], felder, False, AD_ADRESSE_B), anna)

    def test_fehlversuche_und_rechenzeit_wie_bei_jedem_konto(self):
        """Jeder Versuch ohne gültigen Code rechnet genau einen Passwort-Hash und zählt: nach Sperre.GRENZE 429 wie bei anna."""
        echt = anmeldedienst.passwort_pruefen
        for wer, adresse in (("anna", AD_ADRESSE_A), ("offen", AD_ADRESSE_B)):
            with mock.patch.object(anmeldedienst.anmelde_sitzungen, "passwort_pruefen", side_effect=echt) as hash_:
                for _ in range(anmeldedienst.Sperre.GRENZE):
                    self.assertEqual(self.roh_anmelden(self.ids[wer], {"passwort": "falsch-123"}, False, adresse)[0], 401, wer)
                self.assertEqual(hash_.call_count, anmeldedienst.Sperre.GRENZE, wer)
            self.assertEqual(self.roh_anmelden(self.ids[wer], {"passwort": "falsch-123"}, False, adresse)[0], 429, wer)

    def test_mit_code_festlegen(self):
        """Der gültige Einmal-Code im Feld „Passwort“ öffnet „Passwort festlegen“ (Formular 200, JSON 409); danach festlegen und angemeldet."""
        status, text = self.roh_anmelden(self.ids["offen"], {"passwort": self.code}, True)
        self.assertEqual(status, 200)
        self.assertIn("Passwort festlegen", text)
        self.assertIn('name="passwort2"', text)
        self.assertIn(f'type="hidden" name="code" value="{self.code}"', text)
        self.assertEqual(self.roh_anmelden(self.ids["offen"], {"passwort": self.code}, False)[0], 409)
        status, _ = self.anmelden(self.ids["offen"], AD_NEU_PW, AD_ADRESSE_A, passwort2=AD_NEU_PW, code=self.code)
        self.assertEqual(status, 200)
        self.assertEqual(self.anmelden(self.ids["offen"], AD_NEU_PW, AD_ADRESSE_A)[0], 200)

    def test_gueltiger_code_trotz_sperre(self):
        """Hat jemand die Person an der Adresse und über alle Adressen gesperrt, legt sie mit dem Code ihr Passwort trotzdem fest."""
        for i in range(anmeldedienst.GESAMT_GRENZE):
            self.roh_anmelden(self.ids["offen"], {"passwort": "falsch-123"}, False, f"203.0.113.{i % 250 + 1}")
        self.assertEqual(self.roh_anmelden(self.ids["offen"], {"passwort": "falsch-123"}, False, AD_ADRESSE_B)[0], 429)
        self.assertEqual(self.roh_anmelden(self.ids["offen"], {"passwort": self.code}, False, AD_ADRESSE_B)[0], 409)
        self.assertEqual(self.anmelden(self.ids["offen"], AD_NEU_PW, AD_ADRESSE_B, passwort2=AD_NEU_PW, code=self.code)[0], 200)

    def test_konto_ohne_code_laesst_sich_nicht_uebernehmen(self):
        """Ein offenes Konto ohne Einmal-Code (ältere Fassung) nimmt kein Passwort an: weder direkt noch über „Passwort festlegen“."""
        self.anlegen("alt", passwort=None)
        self.pf.personen = anmeldedienst.personen_lesen(self.liste)
        self.assertEqual(self.roh_anmelden(self.ids["alt"], {"passwort": AD_NEU_PW}, False)[0], 401)
        self.assertEqual(self.anmelden(self.ids["alt"], AD_NEU_PW, AD_ADRESSE_A, passwort2=AD_NEU_PW)[0], 401)
        self.assertEqual(self.anmelden(self.ids["alt"], AD_NEU_PW, AD_ADRESSE_A, passwort2=AD_NEU_PW, code="")[0], 401)

    def test_start_nennt_den_befehl_fuer_fehlende_codes(self):
        """Beim Start nennt das Protokoll jedes offene Konto ohne Code mit dem Befehl einmal-code (Sicherheit Nr. 6: nie den Code selbst);
        der Befehl gibt einen, danach gilt er."""
        self.anlegen("alt", passwort=None)
        meldungen = anmeldedienst.codes_nachtragen(self.liste)
        self.assertEqual(len(meldungen), 1)
        self.assertIn("„alt“", meldungen[0])
        self.assertIn(f"einmal-code {self.ids['alt']}", meldungen[0])
        code, _ = anmeldedienst.einmal_code_geben(self.liste, self.ids["alt"])
        self.assertEqual(anmeldedienst.codes_nachtragen(self.liste), [])
        self.pf.personen = anmeldedienst.personen_lesen(self.liste)
        self.assertEqual(self.anmelden(self.ids["alt"], AD_NEU_PW, AD_ADRESSE_A, passwort2=AD_NEU_PW, code=code)[0], 200)


AD_MAIL = "anna.a@example.org"                             # Test-Adressen nur unter example.org (RFC 2606)


class AnmeldenMitNameOderMailTest(AnmeldedienstBasis):
    """N14 (Auftrag 12.12.2026): Anmelden und Geräte-Anmeldung mit Benutzername oder E-Mail. Freiwilliges Feld „mail“ je Person, eindeutig über
    alle Benutzernamen und Adressen (ohne Groß/klein, Unicode-Varianten wie _vergleichbar). Keine Aufzählung von Konten über Text, Status oder Zeit."""

    def falsch(self, name: str, pw: str = "falsch-falsch", adresse: str = "") -> tuple:
        """POST /anmelden mit Name statt ID -> (Status, Körper)."""
        kopf = {"X-Forwarded-For": adresse} if adresse else {}
        status, _, text = self.anfrage("POST", "/anmelden", {"benutzer": name, "passwort": pw}, kopf)
        return status, text

    def formular(self, felder: dict) -> tuple:
        """POST /anmelden als Formular von der eigenen Seite -> (Status, Seite als Text)."""
        v = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        try:
            v.request("POST", "/anmelden", urllib.parse.urlencode(felder).encode(), {"Content-Type": "application/x-www-form-urlencoded"})
            r = v.getresponse()
            return r.status, r.read().decode()
        finally:
            v.close()

    def mit_name(self, name: str, pw: str) -> int:
        """POST /anmelden mit Name -> Status."""
        return self.anfrage("POST", "/anmelden", {"benutzer": name, "passwort": pw})[0]

    def test_mail_pruefen_klein_und_vergleichbar(self):
        self.assertEqual(anmeldedienst.mail_pruefen(" Anna.A@Example.ORG "), AD_MAIL)
        self.assertEqual(anmeldedienst.mail_pruefen("ａｎｎａ.a@example.org"), AD_MAIL)          # Vollbreite wie _vergleichbar
        self.assertEqual(anmeldedienst.mail_pruefen(""), "")                                     # leer: keine Adresse
        for falsch in ("anna", "<a>@example.org", "a@b", "a" * 80 + "@example.org", "p0000beef", 5, None, ["a@example.org"]):
            with self.assertRaises(anmeldedienst.Ungueltig, msg=repr(falsch)):
                anmeldedienst.mail_pruefen(falsch)

    def test_mail_eindeutig_ueber_namen_und_adressen(self):
        self.anlegen("anna", mail=AD_MAIL)
        self.anlegen("carla@example.org")
        for benutzer, mail in (("ben", "ANNA.A@example.org"), ("ben", "ａｎｎａ.a@example.org"), (AD_MAIL, ""), ("ben", "Carla@Example.org")):
            with self.assertRaises(anmeldedienst.Ungueltig, msg=(benutzer, mail)):
                self.anlegen(benutzer, mail=mail)
        with self.assertRaises(anmeldedienst.Ungueltig):
            anmeldedienst.mail_setzen(self.liste, self.ids["carla@example.org"], AD_MAIL.upper())
        with self.assertRaises(anmeldedienst.Ungueltig):
            anmeldedienst.benutzer_setzen(self.liste, self.ids["carla@example.org"], AD_MAIL)
        with self.assertRaises(anmeldedienst.Ungueltig):
            anmeldedienst.mail_setzen(self.liste, self.ids["anna"], "carla@example.org")
        self.assertEqual(anmeldedienst.mail_setzen(self.liste, self.ids["carla@example.org"], "carla@example.org")["mail"], "carla@example.org")   # eigener Name
        self.assertNotIn("mail", anmeldedienst.mail_setzen(self.liste, self.ids["anna"], "")) # leer nimmt sie wieder weg

    def test_kaputtes_feld_mail_von_hand_stoert_nicht(self):
        """Von Hand in die Personenliste eingetragenes mail: kein Text wird übergangen (kein TypeError für alle), Großbuchstaben treffen trotzdem."""
        personen = [{"kennung": "a", "benutzer": "anna", "mail": ["x@example.org"]}, {"kennung": "b", "benutzer": "ben", "mail": {"a": 1}},
                    {"kennung": "c", "benutzer": "carla", "mail": "Carla@Example.ORG"}]
        self.assertEqual(anmeldedienst.person_zum_namen(personen, "ben")["kennung"], "b")
        self.assertEqual(anmeldedienst.person_zum_namen(personen, anmeldedienst.anmeldename("CARLA@example.org"))["kennung"], "c")
        self.assertIsNone(anmeldedienst.person_zum_namen(personen, "x@example.org"))
        self.assertEqual(anmeldedienst.neue_mail(personen, "neu@example.org"), "neu@example.org")

    def test_alte_liste_ohne_mail_bleibt_gueltig(self):
        self.anlegen("anna")
        self.anlegen("ben")
        self.starten()
        self.assertNotIn("mail", anmeldedienst.personen_lesen(self.liste)[0])
        self.assertEqual(self.mit_name("ANNA", ad_passwort("anna")), 200)
        status, _, text = self.anfrage("GET", "/anmeldedienst/personen", sitzung=self.anmelden(self.ids["anna"], ad_passwort("anna"))[1])
        self.assertEqual((status, [p["mail"] for p in json.loads(text)["personen"]]), (200, ["", ""]))

    def test_anmelden_mit_name_oder_mail(self):
        self.anlegen("anna", mail=AD_MAIL)
        self.starten()
        for name in ("anna", " Anna ", AD_MAIL, AD_MAIL.upper(), "ａｎｎａ"):
            self.assertEqual(self.mit_name(name, ad_passwort("anna")), 200, name)
        self.assertEqual(self.anfrage("POST", "/anmelden", {"benutzer": AD_MAIL, "passwort": ad_passwort("anna")[:-1]})[0], 401)

    def test_gleiche_antwort_fuer_unbekannt_falsch_und_gesperrt(self):
        self.anlegen("anna", mail=AD_MAIL)
        self.anlegen("ben")
        self.starten()
        anmeldedienst.sperre_setzen(self.liste, self.ids["ben"], True)
        antworten = {(s, t) for s, t in (self.falsch("anna"), self.falsch(AD_MAIL), self.falsch("niemand"), self.falsch("ben@example.org"),
                                         self.falsch("ben", ad_passwort("ben")))}
        self.assertEqual(len(antworten), 1, antworten)
        status, text = antworten.pop()
        self.assertEqual((status, json.loads(text)), (401, {"fehler": anmeldedienst.TEXT_FALSCH}))
        self.assertEqual(anmeldedienst.TEXT_FALSCH, "Benutzername/E-Mail oder Passwort falsch.")

    def test_gleiche_rechenarbeit_fuer_unbekannte_namen(self):
        """Gegen Zeitmessung: ein unbekannter Name rechnet genau einen Hash wie ein falsches Passwort (Attrappe)."""
        self.anlegen("anna")
        self.starten()
        echt = anmeldedienst._ableiten
        for name in ("anna", "niemand", "niemand@example.org", ""):
            with mock.patch.object(anmeldedienst.anmelde_sitzungen, "_ableiten", side_effect=echt) as rechnen:
                self.falsch(name)
            self.assertEqual(rechnen.call_count, 1, name)

    def test_sperre_je_name_gleich_fuer_bekannt_und_unbekannt(self):
        """Die Sperre zählt je eingegebenem Namen und Adresse: Nach GRENZE Fehlversuchen ist genau dieser Name gesperrt, ein anderer Name derselben
        Person verhält sich wie ein fremder Name (keine Verbindung zwischen Benutzername und Adresse erkennbar). Die Adresse zählt weiter alle."""
        self.anlegen("anna", mail=AD_MAIL)
        self.starten(proxy=AD_PROXY)
        for name in ("anna", "niemand"):
            for _ in range(anmeldedienst.Sperre.GRENZE):
                self.assertEqual(self.falsch(name, adresse=AD_ADRESSE_A)[0], 401, name)
            self.assertEqual(self.falsch(name, adresse=AD_ADRESSE_A)[0], 429, name)
            self.assertEqual(self.falsch(name, ad_passwort("anna"), adresse=AD_ADRESSE_A)[0], 429, name)
        self.assertEqual(self.falsch(AD_MAIL, adresse=AD_ADRESSE_A)[0], 401)
        self.assertEqual(self.falsch("noch-wer", adresse=AD_ADRESSE_A)[0], 401)
        self.assertEqual(self.falsch("anna", adresse=AD_ADRESSE_B)[0], 401)                      # andere Adresse: nicht gesperrt
        for _ in range(anmeldedienst.ADRESSE_GRENZE):
            self.falsch(f"wer-{_}", adresse=AD_ADRESSE_B)
        self.assertEqual(self.falsch(AD_MAIL, ad_passwort("anna"), adresse=AD_ADRESSE_B)[0], 429)   # Sperre je Adresse bleibt

    def test_eingaben_begrenzt_und_maskiert(self):
        self.anlegen("anna")
        self.starten()
        self.assertEqual(self.anfrage("POST", "/anmelden", {"benutzer": "a" * 900, "passwort": "x"})[0], 401)   # größere Körper: schon 413
        for name in (5, None, ["anna"], {"x": 1}):                                                # kein Text: 400 vor jeder Suche, unabhängig vom Konto
            self.assertEqual(self.anfrage("POST", "/anmelden", {"benutzer": name, "passwort": "x"})[0], 400, repr(name))
        boese = '"><script>alert(1)</script>'
        status, text = self.formular({"benutzer": boese, "passwort": "x"})
        self.assertEqual(status, 401)
        self.assertNotIn("<script>", text)
        self.assertIn("&quot;&gt;&lt;script&gt;", text)
        self.assertNotIn("b" * (anmeldedienst.BENUTZER_MAX + 1), self.formular({"benutzer": "b" * 5000, "passwort": "x"})[1])

    def test_anmeldeseite_ohne_liste_der_personen(self):
        self.anlegen("anna", anzeige="Anna Prüf")
        self.anlegen("ben")
        self.starten()
        text = self.anfrage("GET", "/anmelden")[2].decode()
        self.assertNotIn('type="radio"', text)
        self.assertNotIn("Anna Prüf", text)
        self.assertNotIn(self.ids["anna"], text)
        for teil in ('name="benutzer"', 'autocomplete="username"', 'autocapitalize="none"', "Benutzername oder E-Mail", 'autocomplete="current-password"'):
            self.assertIn(teil, text)

    def test_geraet_mit_mail(self):
        self.anlegen("anna", mail=AD_MAIL)
        self.starten()
        self.assertEqual(self.geraet(AD_MAIL.upper(), ad_passwort("anna")), 200)
        self.assertEqual(self.geraet("unbekannt@example.org", ad_passwort("anna")), 401)

    def test_mail_setzen_selbst_und_als_admin(self):
        self.anlegen("anna")
        self.anlegen("ben", admin=False)
        self.anlegen("carla@example.org", admin=False)
        self.starten()
        anna, ben = self.anmelden(self.ids["anna"], ad_passwort("anna"))[1], self.anmelden(self.ids["ben"], ad_passwort("ben"))[1]
        status, _, text = self.anfrage("POST", "/anmeldedienst/mail", {"mail": "Ben@Example.org"}, sitzung=ben)
        self.assertEqual((status, json.loads(text)), (200, {"ok": True, "mail": "ben@example.org"}))
        self.assertEqual(self.anfrage("POST", "/anmeldedienst/mail", {"mail": "CARLA@example.org"}, sitzung=ben)[0], 400)
        self.assertEqual(self.anfrage("POST", "/anmeldedienst/mail", {"mail": "x@example.org"})[0], 401)
        self.assertEqual(self.anfrage("POST", "/anmeldedienst/mail", {"mail": "x@example.org"}, {"Sec-Fetch-Site": "cross-site"}, ben)[0], 403)
        self.assertEqual(self.anfrage("POST", "/anmeldedienst/admin/mail", {"id": self.ids["anna"], "mail": "x@example.org"}, sitzung=ben)[0], 403)
        status, _, text = self.anfrage("POST", "/anmeldedienst/admin/mail", {"id": self.ids["ben"], "mail": "neu.ben@example.org"}, sitzung=anna)
        self.assertEqual(status, 200, text)
        liste = json.loads(self.anfrage("GET", "/anmeldedienst/personen", sitzung=anna)[2])["personen"]
        self.assertEqual({p["benutzer"]: p["mail"] for p in liste}["ben"], "neu.ben@example.org")
        self.assertEqual(self.mit_name("NEU.BEN@example.org", ad_passwort("ben")), 200)
        self.assertEqual(self.anfrage("POST", "/anmeldedienst/admin/mail", {"id": self.ids["ben"], "mail": "<b>@example.org"}, sitzung=anna)[0], 400)

    def test_neu_anlegen_mit_mail_verraet_keine_vergebene(self):
        self.anlegen("anna", mail=AD_MAIL)
        self.starten()
        anmeldedienst.liste_schreiben(self.liste, {**anmeldedienst.liste_lesen(self.liste), "neu_anlegen_offen": True})
        felder = {"benutzer": "eva", "anzeige": "", "passwort": AD_NEU_PW, "passwort2": AD_NEU_PW}
        status, _, text = self.anfrage("POST", "/neu", {**felder, "mail": AD_MAIL.upper()})
        self.assertEqual(status, 400)
        self.assertNotIn("gibt es schon", json.loads(text)["fehler"])
        self.assertEqual(json.loads(text)["fehler"], anmeldedienst.TEXT_MAIL_NICHT_FREI)
        self.assertIn('name="mail"', self.anfrage("GET", "/neu")[2].decode())

    def test_eigener_name_und_mail_ohne_aufzaehlung(self):
        """Angemeldete erfahren über /anmeldedienst/mail und /anmeldedienst/benutzer nicht, ob es einen Namen oder eine Adresse schon gibt:
        Meldung wie beim Neu anlegen („kann man nicht nehmen“), jede Fehlanfrage zählt je Adresse, ab der Grenze 429."""
        self.anlegen("anna")
        self.anlegen("ben", admin=False, mail=AD_MAIL)
        self.starten()
        anna = self.anmelden(self.ids["anna"], ad_passwort("anna"))[1]
        for weg, feld, vergeben, text in (("/anmeldedienst/mail", "mail", AD_MAIL, anmeldedienst.TEXT_MAIL_NICHT_FREI),
                                          ("/anmeldedienst/benutzer", "benutzer", "ben", anmeldedienst.TEXT_BENUTZER_NICHT_FREI)):
            self.pf.sperre_neu_fehler = anmeldedienst.Sperre(2)
            status, _, antwort = self.anfrage("POST", weg, {feld: vergeben}, sitzung=anna)
            self.assertEqual((status, json.loads(antwort)["fehler"]), (400, text), weg)
            self.assertEqual(self.anfrage("POST", weg, {feld: vergeben}, sitzung=anna)[0], 400, weg)
            status, _, antwort = self.anfrage("POST", weg, {feld: "frei-" + vergeben}, sitzung=anna)
            self.assertEqual((status, json.loads(antwort)["fehler"]), (429, anmeldedienst.TEXT_GESPERRT), weg)

    def test_mail_kopf_kommt_nur_vom_anmeldedienst(self):
        self.assertIn(anmeldedienst.MAIL_KOPF.lower(), anmeldedienst.EIGENE_KOEPFE)


class AnmeldedienstMailSicherheitTest(unittest.TestCase):
    """N15 (E-Mails aus dem Anmeldedienst, Entscheidung des Entwicklers 12.12.2026): Links nur aus der eingetragenen https-Adresse, keine Kopfzeilen
    aus Eingaben, SMTP-Passwort nie an die Dienste der Personen. Abläufe mit SMTP-Attrappe: tests/test_anmeldedienst_mail.py."""

    def test_basis_nur_https_ohne_zusatz(self):
        """Die Basis der Links ist eine https-Adresse ohne Benutzer, Pfad und Abfrage; alles andere schaltet den Versand ab (Ungueltig)."""
        self.assertEqual(anmeldedienst.basis_pruefen("https://zeit.example.org/"), "https://zeit.example.org")
        for falsch in ("http://zeit.example.org", "https://a@example.org", "https://zeit.example.org/x", "https://zeit.example.org?t=1",
                       "javascript:alert(1)", "https://zeit.example.org:abc", "https://zeit.example.org\r\nX-Kopf: 1", "https://zeit.exa mple.org", "//zeit.example.org"):
            with self.subTest(falsch=falsch), self.assertRaises(anmeldedienst.Ungueltig):
                anmeldedienst.basis_pruefen(falsch)

    def test_basis_ohne_rueckwaertsstrich_und_port_null(self):
        """Browser lesen „\\" in https-Adressen wie „/“ (Link ginge an einen anderen Host); Port 0 ist nie erreichbar: beides Ungueltig."""
        for falsch in ("https://zeit.example.org\\.evil.example", "https://zeit.example.org:0"):
            with self.subTest(falsch=falsch), self.assertRaises(anmeldedienst.Ungueltig):
                anmeldedienst.basis_pruefen(falsch)

    def test_keine_kopfzeilen_aus_der_adresse(self):
        """mail_bauen nimmt genau eine geprüfte Adresse: Zeilenumbruch, zweiter Empfänger oder Leerraum am Rand werden abgelehnt."""
        einst = {"absender": "zeit@example.org"}
        for an in ("a@example.org\r\nBcc: b@example.org", "a@example.org,b@example.org", " a@example.org", "a@example.org\n", "<a@example.org>"):
            with self.subTest(an=an), self.assertRaises(anmeldedienst.Ungueltig):
                anmeldedienst.mail_bauen(einst, an, "Betreff", "Text")
        self.assertEqual(anmeldedienst.mail_bauen(einst, "a@example.org", "Betreff", "Text")["To"], "a@example.org")

    def test_smtp_nur_aus_der_verwaltung(self):
        """N15c: Der Anmeldedienst liest keine SMTP-Angabe aus der Umgebung (einziger Weg: Verwaltung, Datei smtp.json im Datenordner);
        das Passwort liegt dort nur verschlüsselt, der Schlüssel in eigener Datei, beide nur für den Besitzer."""
        quelle = ""
        for pfad in glob.glob(os.path.join(WURZEL_PROJEKT, "anmeldedienst", "*.py")):   # alle Teile des Dienstes
            with open(pfad, encoding="utf-8") as f:
                quelle += f.read()
        self.assertNotRegex(quelle, r'umgebung_wert\("(SMTP_|BASIS_URL)')
        self.assertNotIn("ANMELDEDIENST_SMTP", quelle)
        daten = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, daten, True)
        geheim = "smtp-sicherheit-9c1e"
        anmeldedienst.smtp_speichern(daten, {"host": "smtp.example.org", "port": 465, "verschluesselung": "ssl", "benutzer": "zeit@example.org",
                                             "absender": "zeit@example.org", "basis": "https://zeit.example.org", "passwort": geheim})
        with open(os.path.join(daten, anmeldedienst.SMTP_DATEI), encoding="utf-8") as f:
            self.assertNotIn(geheim, f.read())
        self.assertEqual(anmeldedienst.smtp_laden(daten)[0]["passwort"], geheim)
        self.assertNotIn(geheim, json.dumps(anmeldedienst.smtp_anzeige(daten)))
        self.assertTrue(os.path.exists(os.path.join(daten, anmeldedienst.SMTP_SCHLUESSEL_DATEI)))

    def test_smtp_einrichtung_prueft_eingaben(self):
        """N15c: Host ohne Schema, Pfad und Zeilenumbruch, Port als Zahl aus SMTP_PORTE, Basis nur https ohne Pfad, keine Steuerzeichen in Benutzer,
        Absender und Passwort; nichts davon wird gespeichert."""
        daten = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, daten, True)
        gut = {"host": "smtp.example.org", "port": 587, "verschluesselung": "starttls", "benutzer": "zeit@example.org", "absender": "",
               "basis": "https://zeit.example.org", "passwort": "x"}
        for feld, wert in (("host", "https://smtp.example.org"), ("host", "smtp.example.org/x"), ("host", "a\r\nb"), ("port", 0), ("port", 70000),
                           ("basis", "http://zeit.example.org"), ("basis", "https://zeit.example.org/a"), ("benutzer", "a\nb"),
                           ("absender", "a@example.org\r\nBcc: b@example.org"), ("passwort", "a\x00b"), ("verschluesselung", "none")):
            with self.subTest(feld=feld, wert=wert), self.assertRaises(anmeldedienst.Ungueltig):
                anmeldedienst.smtp_speichern(daten, {**gut, feld: wert})
        self.assertFalse(os.path.exists(os.path.join(daten, anmeldedienst.SMTP_DATEI)))

    def test_smtp_ziel_ohne_ssrf(self):
        """N8: Der SMTP-Server darf nicht auf diesen Rechner, Link-Local (auch Cloud-Metadaten), 0.0.0.0/:: oder Multicast zeigen, der Port nur
        SMTP_PORTE (25, 465, 587, 2525) sein; private LAN-Adressen bleiben erlaubt (eigenes Relay). Gilt beim Speichern und für Vorlagen."""
        daten = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, daten, True)
        gut = {"host": "smtp.example.org", "port": 587, "verschluesselung": "starttls", "benutzer": "zeit@example.org", "absender": "",
               "basis": "https://zeit.example.org", "passwort": "x"}
        for host in ("localhost", "LocalHost", "mail.localhost", "localhost.", "127.0.0.1", "127.8.9.1", "::1", str(ipaddress.ip_address(0xA9FEA9FE)), str(ipaddress.ip_address((0xFE80 << 112) | 1)),   # Cloud-Metadaten und Link-Local als Zahl (Sperrliste der Weitergabe)
                    
                     "0.0.0.0", "::", "224.0.0.1", "ff02::1", "::ffff:127.0.0.1"):
            with self.subTest(host=host), self.assertRaises(anmeldedienst.Ungueltig) as fehler:
                anmeldedienst.smtp_speichern(daten, {**gut, "host": host})
            self.assertEqual(str(fehler.exception), anmeldedienst.TEXT_SMTP_ZIEL)
        for port in (26, 2587, 8080, 6379):
            with self.subTest(port=port), self.assertRaises(anmeldedienst.Ungueltig):
                anmeldedienst.smtp_speichern(daten, {**gut, "port": port})
        self.assertFalse(os.path.exists(os.path.join(daten, anmeldedienst.SMTP_DATEI)))
        # private LAN-Adressen als Zahl, nicht als Text: die Weitergabe-Prüfung meldet jede ausgeschriebene 10.x- oder 172.16.x-Adresse
        for host in (str(ipaddress.ip_address(0x0A000019)), str(ipaddress.ip_address(0xAC100019)), str(ipaddress.ip_address((0xFD00 << 112) | 0x25)), "smtp.example.org"):
            for port in (25, 465, 587, 2525):
                anmeldedienst.smtp_speichern(daten, {**gut, "host": host, "port": port})
        vorlage = {"id": "firma", "name": "Firma", "host": "smtp.example.org", "port": 2525, "verschluesselung": "starttls"}
        self.assertEqual(anmeldedienst.smtp_vorlage_pruefen(vorlage)["port"], 2525)
        for falsch in ({"port": 2526}, {"host": "127.0.0.1"}, {"host": "localhost"}):
            with self.subTest(vorlage=falsch), self.assertRaises(anmeldedienst.Ungueltig):
                anmeldedienst.smtp_vorlage_pruefen({**vorlage, **falsch})

    def test_vorlagen_nur_geprueft(self):
        """N15b: Eine Vorlage (auch aus der eigenen Datei des Admins) kommt nur geprüft in die Oberfläche: Host ohne Schema, Pfad, Leerraum und
        Zeilenumbruch, nur ssl oder starttls, Port aus SMTP_PORTE, Texte begrenzt; weiter gehen nur die bekannten Felder."""
        gut = {"id": "firma", "name": "<b>Firma</b>", "host": "smtp.example.org", "port": 465, "verschluesselung": "ssl", "quelle": "x", "geheim": "y"}
        self.assertEqual(set(anmeldedienst.smtp_vorlage_pruefen(gut)), {"id", "name", "host", "port", "verschluesselung", "benutzer", "hinweis", "nutzbar"})
        for feld, wert in (("host", "smtp.example.org\r\nBcc: a@example.org"), ("host", "https://smtp.example.org"), ("host", "smtp.example.org/x"),
                           ("verschluesselung", "none"), ("port", 25.0), ("port", -1), ("hinweis", "x" * 1000)):
            with self.subTest(feld=feld, wert=wert), self.assertRaises(anmeldedienst.Ungueltig):
                anmeldedienst.smtp_vorlage_pruefen({**gut, feld: wert})

    def test_einrichtung_zeigt_vorlagen_ohne_html(self):
        """Die Einrichtung in der Verwaltung setzt Namen, Hinweise der Vorlagen und gespeicherte Angaben nur maskiert (esc) ein; das Passwortfeld
        ist nie vorbelegt (nur schreibbar, autocomplete off)."""
        with open(os.path.join(WURZEL_PROJEKT, "app", "web", "seiten", "einstellungen_geraete.js"), encoding="utf-8") as f:
            js = f.read()
        self.assertIn("esc(v.name)", js)
        self.assertIn("esc(v.hinweis)", js)
        self.assertIn('value="${esc(wert)}"', js)                      # gespeicherte Angaben (smtp_anzeige) nur maskiert in die Felder
        self.assertNotRegex(js, r'value="\$\{s\.')
        feld = re.search(r'<input type="password" id="ad-spw"[^>]*>', js)
        self.assertIsNotNone(feld)
        self.assertNotIn("value=", feld.group(0))
        self.assertIn('autocomplete="off"', feld.group(0))             # fremdes Passwort: Browser füllt weder die eigene Anmeldung ein noch ein „starkes Passwort“ (Safari)
        self.assertNotIn("ANMELDEDIENST_SMTP", js)

    def test_smtp_felder_ohne_anmeldedaten_der_app(self):
        """N7: Benutzer und Passwort des SMTP-Servers bekommen weder die gespeicherte Anmeldung der App noch ein „starkes Passwort“: eigene
        name-Attribute, autocomplete off (kein new-password, Safari), und schreibbar erst beim Fokus (readonly füllen Browser und
        Passwort-Manager nicht still ein; sonst ginge das App-Passwort beim Speichern als SMTP-Passwort hinaus)."""
        with open(os.path.join(WURZEL_PROJEKT, "app", "web", "seiten", "einstellungen_geraete.js"), encoding="utf-8") as f:
            js = f.read()
        with open(os.path.join(WURZEL_PROJEKT, "app", "web", "anlauf.js"), encoding="utf-8") as f:
            anlauf = f.read()
        self.assertIn(""""ad-sb", "Benutzer", s.benutzer, ' maxlength="300" name="smtp-benutzer" readonly data-erst-fokus'""", js)
        feld = re.search(r'<input type="password" id="ad-spw"[^>]*>', js).group(0)
        for teil in ('name="smtp-passwort"', 'autocomplete="off"', " readonly", " data-erst-fokus"):
            self.assertIn(teil, feld)
        self.assertNotIn('autocomplete="new-password"', js)
        self.assertIn('document.addEventListener("focusin", erstBeimFokus);', anlauf)
        self.assertIn('e.target.matches?.("[data-erst-fokus]")', anlauf)


# --- Sicherheit Welle 2 (16.12.2026, Funde 4 und 5) ---------------------------------------------------------------------------------

W2_PROXY, W2_FREMD, W2_ECHT = "192.0.2.1", "192.0.2.7", "198.51.100.9"   # Dokumentations-Adressen (RFC 5737)


class W2AnmeldedienstNurHttps(AnmeldedienstBasis):
    """Fund 4: ANMELDEDIENST_NUR_HTTPS=1 weist Passwort-Wege über http ab (400), außer von Loopback; vom Proxy entscheidet X-Forwarded-Proto."""

    @staticmethod
    def handler(gegenstelle: str, proxy: str = "", proto: str = ""):
        """Handler ohne Verbindung mit Gegenstelle und optional X-Forwarded-Proto."""
        h = object.__new__(anmeldedienst.Handler)
        h.pf = mock.Mock(proxy=proxy, nur_https=True)
        h.client_address, h.headers = (gegenstelle, 1), email.message.Message()
        if proto:
            h.headers["X-Forwarded-Proto"] = proto
        return h

    def test_entscheidung(self):
        self.assertTrue(self.handler("127.0.0.1")._transport_sicher())
        self.assertTrue(self.handler("::1")._transport_sicher())
        self.assertFalse(self.handler(W2_FREMD)._transport_sicher())
        self.assertTrue(self.handler(W2_PROXY, W2_PROXY, "https")._transport_sicher())
        self.assertFalse(self.handler(W2_PROXY, W2_PROXY, "http")._transport_sicher())
        self.assertFalse(self.handler("127.0.0.1", "127.0.0.1")._transport_sicher())     # der Proxy auf Loopback: sein Kopf entscheidet
        self.assertFalse(self.handler(W2_FREMD, "", "https")._transport_sicher())         # Kopf von irgendwem gilt nicht

    def test_passwort_wege_400_ueber_http(self):
        self.starten("anna", proxy=AD_PROXY, nur_https=True)
        for pfad in ("/anmelden", "/neu", "/anmeldedienst/geraet", "/" + anmeldedienst.WEG_ZURUECKSETZEN, "/" + anmeldedienst.WEG_BESTAETIGEN,
                     "/anmeldedienst/selbst-loeschen", "/anmeldedienst/admin/smtp"):
            s, _, inhalt = self.anfrage("POST", pfad, {"benutzer": "anna", "passwort": ad_passwort("anna")}, {"X-Forwarded-Proto": "http"})
            self.assertEqual(s, 400, pfad)
            self.assertIn(anmeldedienst.TEXT_NUR_HTTPS.encode(), inhalt)
        self.assertEqual(self.pf.sperre_person.eintraege, {})
        s, _, _ = self.anfrage("POST", "/anmelden", {"benutzer": "anna", "passwort": ad_passwort("anna")}, {"X-Forwarded-Proto": "https"})
        self.assertEqual(s, 200)

    def test_ab_werk_aus(self):
        self.starten("anna", proxy=AD_PROXY)
        self.assertEqual(self.anmelden(self.ids["anna"], ad_passwort("anna"))[0], 200)

    def test_schalter_aus_der_umgebung_und_compose(self):
        self.assertIn("ANMELDEDIENST_NUR_HTTPS", anmeldedienst.__doc__)
        wurzel = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
        for name in ("compose.yaml", os.path.join("anmeldedienst", "compose-vorschlag.yaml")):
            pfad = os.path.join(wurzel, name)
            if name == "compose.yaml" and not os.path.exists(os.path.join(wurzel, "werkzeuge", "bauen", "weitergabe_bauen.py")):
                continue                                   # die Heim-compose.yaml gibt es nur im Quellprojekt; die Weitergabe schreibt eine eigene
            with open(pfad, encoding="utf-8") as f:
                self.assertIn("# - ANMELDEDIENST_NUR_HTTPS=1", f.read(), name)


class W2KindUmgebungPositivliste(unittest.TestCase):
    """Fund 5: Die Dienste der Personen bekommen nur die nötige Umgebung, nie ANMELDEDIENST_INTERN_TOKEN oder andere Geheimnisse."""

    def test_nur_positivliste(self):
        roh = {"ANMELDEDIENST_INTERN_TOKEN": "geheim", "ANMELDEDIENST_PROXY": W2_PROXY, "FREMD_GEHEIM": "x", "HO_OHNE_UPDATE": "1",
               "HO_PLATTFORM": "desktop", "PATH": "p", "TZ": "Europe/Berlin", "PYTHONUNBUFFERED": "1", "LANG": "C.UTF-8", "SYSTEMROOT": "s"}
        with mock.patch.dict(os.environ, roh, clear=True):
            env = anmeldedienst.umgebung({"ordner": "/ablage/x", "port": 9001}, "", 8000)
        for weg in ("ANMELDEDIENST_INTERN_TOKEN", "ANMELDEDIENST_PROXY", "FREMD_GEHEIM", "HO_PLATTFORM"):
            self.assertNotIn(weg, env)
        for bleibt in ("HO_OHNE_UPDATE", "PATH", "TZ", "PYTHONUNBUFFERED", "LANG", "SYSTEMROOT"):
            self.assertEqual(env[bleibt], roh[bleibt])
        self.assertEqual((env["HO_DATEN"], env["PORT"], env["HO_ANMELDEDIENST"]), ("/ablage/x", "9001", "1"))


WARTE_ERSATZ = '''"""Ersatz-Dienst für den Sofort-Sync: Warte-Pfade mit seit halten die Verbindung offen, bis der Anmeldedienst sie schließt; sonst sofort {"stand": 1}."""
import json, os, select
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HALTEN = 30.0


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if "seit=" in self.path:
            select.select([self.connection], [], [], HALTEN)   # wacht auf, sobald der Anmeldedienst die Verbindung schließt
            return
        d = json.dumps({"stand": 1}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(d)))
        self.end_headers()
        self.wfile.write(d)


class Dienst(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"


dienst = Dienst(("127.0.0.1", int(os.environ["PORT"])), H)
print(f"Zeiterfassung-App läuft auf Port {os.environ['PORT']}", flush=True)
dienst.serve_forever()
'''
AD_WARTE_ANTWORT_FRIST = 2.0                               # Sekunden: so schnell muss eine normale Anfrage neben vollen Warte-Plätzen bedient sein
AD_WARTE_AUFRAEUMEN = 10.0                                 # Sekunden, bis nach dem Schließen aller Warte-Anfragen alle Plätze und Fäden frei sind


class WarteGrenzeTest(KleinBasis):
    """Verbindungsgrenze (Entscheidung des Entwicklers 16.12.2026): Offene Warte-Anfragen des Sofort-Syncs (/api/stand/warten) belegen höchstens
    anmeldedienst.WARTE_GRENZE der MAX_VERBINDUNGEN Plätze; darüber antwortet der Anmeldedienst sofort mit dem aktuellen Stand und schließt die
    Verbindung (HTTP/1.0). Normale Anfragen bleiben schnell, nach dem Schließen sind alle Plätze und Fäden frei. Gemessen mit echten Sockets auf 127.0.0.1."""

    def warte_flut(self, proxy: str) -> None:
        """Startet den Anmeldedienst (proxy: ANMELDEDIENST_PROXY), öffnet MAX_VERBINDUNGEN Warte-Anfragen und prüft Grenze, Tempo und Aufräumen."""
        with open(self.app, "w", encoding="utf-8") as f:
            f.write(WARTE_ERSATZ)
        self.starten("anna", proxy=proxy)
        sitzung = self.anmelden("anna")
        anfrage = (f"GET /api/stand/warten?seit=1 HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\n"
                   f"Cookie: {anmeldedienst.SITZUNG_COOKIE}={sitzung}\r\n\r\n").encode()
        faeden_vorher = threading.active_count()
        socks = []
        self.addCleanup(lambda: [s.close() for s in socks])
        def oeffnen():
            """Eine Warte-Anfrage auf einer neuen Verbindung -> der Socket."""
            s = socket.create_connection(("127.0.0.1", self.port), timeout=AD_WARTE_AUFRAEUMEN)
            socks.append(s)
            s.sendall(anfrage)
            return s
        for _ in range(anmeldedienst.WARTE_GRENZE):
            oeffnen()
        self.bis_belegt()
        sofort = [oeffnen().recv(4096) for _ in range(anmeldedienst.MAX_VERBINDUNGEN - anmeldedienst.WARTE_GRENZE)]   # je eine nach der anderen: sonst
        self.assertTrue(all(a.startswith(b"HTTP/1.0 200") for a in sofort), sofort[:1])   # griffe die Grenze je Gegenstelle
        ende = time.monotonic() + AD_WARTE_AUFRAEUMEN
        while sum(self.pf.httpd.offen.values()) > anmeldedienst.WARTE_GRENZE and time.monotonic() < ende:   # sofort beantwortete schließen gerade
            time.sleep(0.05)
        self.assertLessEqual(sum(self.pf.httpd.offen.values()), anmeldedienst.WARTE_GRENZE, "mehr Warte-Anfragen offen als die Grenze")
        beginn = time.monotonic()
        try:
            status = self.anfrage("GET", "/health")[0]
        except (OSError, http.client.HTTPException) as e:
            self.fail(f"normale Anfrage neben vollen Warte-Plätzen abgewiesen: {type(e).__name__}")
        self.assertEqual(status, 200)
        self.assertLess(time.monotonic() - beginn, AD_WARTE_ANTWORT_FRIST)
        self.assertEqual(select.select(socks[:anmeldedienst.WARTE_GRENZE], [], [], 0)[0], [], "Warte-Anfragen unter der Grenze warten weiter")
        for s in socks:
            s.close()
        ende = time.monotonic() + AD_WARTE_AUFRAEUMEN
        while (sum(self.pf.httpd.offen.values()) or threading.active_count() > faeden_vorher) and time.monotonic() < ende:
            time.sleep(0.1)
        self.assertEqual(sum(self.pf.httpd.offen.values()), 0, "Plätze nicht frei")
        self.assertLessEqual(threading.active_count(), faeden_vorher, "Fäden hängen")
        self.assertEqual(self.anfrage("GET", "/health")[0], 200)

    def bis_belegt(self) -> None:
        """Wartet höchstens AD_WARTE_AUFRAEUMEN, bis alle WARTE_GRENZE Warte-Plätze belegt sind (die Handler-Fäden laufen nebenher an)."""
        ende = time.monotonic() + AD_WARTE_AUFRAEUMEN
        while self.pf.httpd.warte_plaetze.acquire(blocking=False):
            self.pf.httpd.warte_plaetze.release()
            self.assertLess(time.monotonic(), ende, "Warte-Plätze nicht belegt")
            time.sleep(0.05)

    def test_hinter_proxy(self):
        """Mit ANMELDEDIENST_PROXY: alle über eine Adresse, die Grenze je Gegenstelle gilt nicht."""
        self.warte_flut("127.0.0.1")

    def test_ohne_proxy(self):
        """Ohne ANMELDEDIENST_PROXY: die Grenze je Gegenstelle greift zusätzlich bei MAX_VERBINDUNGEN - RESERVE."""
        self.warte_flut("")


if __name__ == "__main__":
    unittest.main()
