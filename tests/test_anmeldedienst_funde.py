# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Tests zu den Funden im Anmeldedienst (Prüfung 08.12.2026, Server Nr. 4, 30, 31, 32, 37, 38, 39): belegter interner Anschluss, abgebrochene
Antwort der App, kein HTTP am Anschluss, Wettläufe beim Sperren und Wiederherstellen, Frist im Notdienst, Schreibfehler bei Sitzungen."""
import contextlib
import errno
import io
import os
import shutil
import socket
import tempfile
import threading
import time
import unittest
from unittest import mock

from tests.test_anmeldedienst import KleinBasis, anmeldedienst, passwort
from tests.test_sicherheit import WSL_FEHLT_POSIX, in_wsl
from tests.vorlage import SERVER_TAKT

BRICHT_AB = '''"""Ersatz-Dienst: /health antwortet sauber, alles andere bricht mitten in einer chunked-Antwort ab."""
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path == "/health":
            self.send_response(200)
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"{}")
            return
        self.send_response(200)
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()
        self.wfile.write(b"5\\r\\nhallo\\r\\nff\\r\\nab")
        self.close_connection = True


dienst = ThreadingHTTPServer(("127.0.0.1", int(os.environ["PORT"])), H)
print(f"Zeiterfassung-App läuft auf Port {os.environ['PORT']}", flush=True)
dienst.serve_forever()
'''


def nackter_dienst(test: unittest.TestCase) -> "anmeldedienst.Anmeldedienst":
    """Anmeldedienst ohne Personen und ohne gestartete Dienste in einem eigenen Ordner (nur für Aufrufe seiner Methoden)."""
    tmp = tempfile.mkdtemp()
    test.addCleanup(shutil.rmtree, tmp, True)
    pf = anmeldedienst.Anmeldedienst(tmp, host="127.0.0.1", port=0)
    test.addCleanup(pf.httpd.server_close)
    return pf


class InternBelegtTest(KleinBasis):
    """Nr. 4: Ein belegter interner Anschluss einer Person hält den Start der anderen nicht auf."""

    def test_belegter_interner_anschluss_startet_die_anderen(self):
        """Wirft das Binden des internen Anschlusses OSError, laufen beide Dienste; nur der interne Zugang der Person fehlt."""
        echt, belegt = anmeldedienst.Server, 1

        def server(adresse, *args, **kw):
            """Wie Server, aber der interne Anschluss der Person ist belegt."""
            if adresse[1] == belegt:
                raise OSError(errno.EADDRINUSE, "belegt")
            return echt(adresse, *args, **kw)
        self.anlegen("anna", intern=belegt)
        self.anlegen("ben")
        self.pf = anmeldedienst.Anmeldedienst(os.path.dirname(self.liste), host="127.0.0.1", port=0, app=self.app, personen_ordner=os.path.join(self.tmp, "personen"))
        threading.Thread(target=self.pf.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()   # beenden() wartet auf diese Schleife
        self.addCleanup(self.pf.beenden)                    # sonst startet die Wache die Dienste nach dem Test weiter neu (Ordner schon gelöscht)
        with mock.patch.object(anmeldedienst, "Server", server):
            self.pf.starten()
        self.assertEqual(set(self.pf.prozesse), {self.ids["anna"], self.ids["ben"]})
        self.assertNotIn(self.ids["anna"], self.pf.intern)


class AbbruchTest(KleinBasis):
    """Nr. 30: Bricht die App mitten in der Antwort ab, folgt keine zweite Antwort im Körper."""

    def test_keine_zweite_statuszeile(self):
        """Nach den weitergereichten Köpfen endet die Verbindung still, statt „HTTP/1.0 500“ in den Körper zu schreiben."""
        with open(self.app, "w", encoding="utf-8") as f:
            f.write(BRICHT_AB)
        self.starten("anna")
        wert = self.anmelden("anna")
        with socket.create_connection(("127.0.0.1", self.port), timeout=30) as s:
            s.sendall(f"GET /api/x HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\nCookie: {anmeldedienst.SITZUNG_COOKIE}={wert}\r\n\r\n".encode())
            antwort = b""
            while stueck := s.recv(4096):
                antwort += stueck
        self.assertTrue(antwort.startswith(b"HTTP/1.0 200"), antwort[:40])
        self.assertEqual(antwort.count(b"HTTP/1."), 1, antwort)


class HealthTest(unittest.TestCase):
    """Nr. 31: Antwortet am Anschluss etwas ohne gültiges HTTP, gilt der Dienst als nicht erreichbar."""

    def test_kein_http_ist_nicht_erreichbar(self):
        """_health_lesen liefert None statt BadStatusLine zu werfen."""
        lauscher = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(lauscher.close)

        def antworten():
            """Nimmt eine Verbindung an und antwortet mit Unsinn."""
            verbindung, _ = lauscher.accept()
            with verbindung:
                verbindung.recv(4096)
                verbindung.sendall(b"kaputt\r\n\r\n")
        threading.Thread(target=antworten, daemon=True).start()
        self.assertIsNone(anmeldedienst._health_lesen(lauscher.getsockname()[1]))


class WettlaufTest(KleinBasis):
    """Nr. 32 und 37: Dienstwechsel und Wiederherstellen in einem Zug unter liste_lock."""

    def test_doppeltes_dienst_starten_startet_einmal(self):
        """Zwei gleichzeitige dienst_starten derselben Person starten ihren Dienst nur einmal."""
        pf, gestartet = nackter_dienst(self), []

        def langsam(person):
            """Ersatz für _person_starten: zählt und braucht etwas Zeit."""
            gestartet.append(person["kennung"])
            time.sleep(0.3)
        with mock.patch.object(pf, "_person_starten", langsam):
            self.parallel(2, lambda i: pf.dienst_starten({"kennung": "p00000001"}))
        self.assertEqual(gestartet, ["p00000001"])

    def test_scheitert_der_start_bleibt_die_person_startbar(self):
        """Wirft _person_starten, fällt die Person wieder aus den laufenden; der nächste Versuch startet sie."""
        pf = nackter_dienst(self)
        with mock.patch.object(pf, "_person_starten", side_effect=OSError), self.assertRaises(OSError):
            pf.dienst_starten({"kennung": "p00000001"})
        self.assertEqual(pf.personen, [])

    def test_sperren_wechselt_den_dienst_unter_liste_lock(self):
        """Sperren und Entsperren stoppen bzw. starten den Dienst, solange liste_lock gehalten wird (wie loeschen)."""
        self.anmeldedienst_starten("anna", "ben")
        gesehen = []
        with mock.patch.object(self.pf, "dienst_stoppen", lambda k: gesehen.append(self.pf.liste_lock.locked())), \
                mock.patch.object(self.pf, "dienst_starten", lambda p: gesehen.append(self.pf.liste_lock.locked())):
            self.pf.sperren(self.ids["ben"], True)
            self.pf.sperren(self.ids["ben"], False)
        self.assertEqual(gesehen, [True, True])

    def test_korb_zurueck_eintrag_weg_ist_ungueltig(self):
        """Verschwindet der Papierkorb-Eintrag zwischen Prüfen und Verschieben, meldet korb_zurueck Ungueltig und legt niemanden an."""
        korb = os.path.join(self.tmp, "papierkorb")
        self.anmeldedienst_starten("anna", papierkorb=korb)
        name = f"2026-12-01_1200_{self.ids['anna']}"
        os.makedirs(os.path.join(korb, name))
        echt = anmeldedienst.einmal_code

        def dazwischen():
            """Ein zweiter Admin leert den Eintrag, bevor er verschoben wird."""
            shutil.rmtree(os.path.join(korb, name))
            return echt()
        with mock.patch.object(anmeldedienst.anmelde_sitzungen, "einmal_code", dazwischen), self.assertRaises(anmeldedienst.Ungueltig):
            self.pf.korb_zurueck(name, "neu-name")
        self.assertNotIn("neu-name", [p["benutzer"] for p in anmeldedienst.personen_lesen(self.liste)])


class NotdienstFristTest(unittest.TestCase):
    """Nr. 38: Der Notdienst hält eine langsame Verbindung nicht beliebig lange."""

    def test_notdienst_hat_frist(self):
        """Notdienst liest mit derselben Frist je Schritt wie der Anmeldedienst."""
        self.assertEqual(anmeldedienst.Notdienst.timeout, anmeldedienst.SOCKET_ZEIT)


class SitzungSchreibfehlerTest(unittest.TestCase):
    """Nr. 39: Scheitert das Schreiben der Sitzungsdatei, bleibt der Speicher wie die Datei."""

    def setUp(self):
        """Anmeldedienst ohne Dienste mit einer Sitzung, die verlängert würde."""
        self.pf = nackter_dienst(self)
        jetzt = time.time()
        self.wert = "sitzung-im-test"
        self.alt = ("p00000001", "salz", jetzt + anmeldedienst.SITZUNG_DAUER - 2 * anmeldedienst.VERLAENGERN_NACH, jetzt - 60)
        self.pf.sitzungen = {anmeldedienst.schluessel_hash(self.wert): self.alt}

    def test_verlaengern_ohne_schreiben_zaehlt_nicht(self):
        """OSError beim Verlängern: 0 (kein neues Cookie), die Sitzung behält ihren Ablauf."""
        with mock.patch.object(anmeldedienst.anmelde_sitzungen, "sitzungen_schreiben", side_effect=OSError):
            self.assertEqual(self.pf.sitzung_verlaengern(self.wert), 0)
        self.assertEqual(self.pf.sitzungen[anmeldedienst.schluessel_hash(self.wert)], self.alt)

    def test_neue_sitzung_ohne_schreiben_bleibt_weg(self):
        """OSError beim Anlegen: der Fehler geht hoch, im Speicher steht keine neue Sitzung."""
        vorher = dict(self.pf.sitzungen)
        with mock.patch.object(anmeldedienst.anmelde_sitzungen, "sitzungen_schreiben", side_effect=OSError), self.assertRaises(OSError):
            self.pf.sitzung_neu({"kennung": "p00000002", "salz": "s"})
        self.assertEqual(self.pf.sitzungen, vorher)


class EinmalCodeTest(unittest.TestCase):
    """Sicherheit Nr. 6: Einmal-Codes gelten CODE_DAUER (72 h) und stehen nie im Protokoll des Dienstes; den Code für ein übernommenes
    oder älteres offenes Konto gibt der Befehl einmal-code nur auf seiner eigenen Konsole aus."""

    MARKE = "Code-Marke-im-Test"

    def setUp(self):
        """Leerer Ordner mit Personenliste und Übernahme-Ordner."""
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.pfad = os.path.join(self.tmp, anmeldedienst.PERSONEN_DATEI)
        self.alt = os.path.join(self.tmp, "uebernahme")

    def person(self, benutzer: str) -> dict:
        """Die Person benutzer aus der Liste."""
        return next(p for p in anmeldedienst.personen_lesen(self.pfad) if p["benutzer"] == benutzer)

    def befehl(self, *argv) -> tuple:
        """Befehlszeile mit diesem Ordner -> (Rückgabe, Ausgabe auf stdout)."""
        aus = io.StringIO()
        with contextlib.redirect_stdout(aus), contextlib.redirect_stderr(io.StringIO()):
            rueck = anmeldedienst.main(list(argv), daten=self.tmp)
        return rueck, aus.getvalue()

    def test_frist_72_stunden(self):
        """Ein neuer Code gilt CODE_DAUER; danach, und ohne Frist (Liste von Hand), passt er nicht mehr."""
        self.assertEqual(anmeldedienst.CODE_DAUER, 72 * 3600)
        code, einmal_hash = anmeldedienst.einmal_code()
        p = anmeldedienst.person_anlegen(self.pfad, "anna", os.path.join(self.tmp, "anna"), None, einmal_hash=einmal_hash)
        self.assertAlmostEqual(p["einmal_bis"], time.time() + anmeldedienst.CODE_DAUER, delta=5)
        self.assertTrue(anmeldedienst.code_passt(p, code))
        self.assertFalse(anmeldedienst.code_passt({**p, "einmal_bis": time.time() - 1}, code))
        self.assertFalse(anmeldedienst.code_passt({k: v for k, v in p.items() if k != "einmal_bis"}, code))
        with self.assertRaisesRegex(anmeldedienst.CodeFalsch, anmeldedienst.TEXT_FALSCH):
            anmeldedienst.code_pruefen({**p, "einmal_bis": time.time() - 1}, code)

    def test_zuruecksetzen_mit_frist(self):
        """Auch ein Code aus „Passwort zurücksetzen“ trägt die Frist."""
        p = anmeldedienst.person_anlegen(self.pfad, "anna", os.path.join(self.tmp, "anna"), "Pruef-Passwort-123", runden=1000)
        p = anmeldedienst.passwort_oeffnen(self.pfad, p["kennung"], anmeldedienst.einmal_code()[1])
        self.assertAlmostEqual(p["einmal_bis"], time.time() + anmeldedienst.CODE_DAUER, delta=5)

    def test_start_meldet_keinen_code(self):
        """Übernahme und offene Konten älterer Fassungen: die Meldungen beim Start nennen den Befehl, nie einen Code."""
        os.makedirs(os.path.join(self.alt, "anna"))
        anmeldedienst.person_anlegen(self.pfad, "ben", os.path.join(self.tmp, "ben"), None)
        with mock.patch.object(anmeldedienst.anmelde_sitzungen, "einmal_code", return_value=(self.MARKE, anmeldedienst.schluessel_hash(self.MARKE))):
            meldungen = (anmeldedienst.uebernehmen(self.pfad, f"anna={self.alt}/anna", [self.alt])
                         + anmeldedienst.codes_nachtragen(self.pfad))
        befehle = [m for m in meldungen if "einmal-code" in m]
        self.assertEqual(sorted(m.split("“")[0] for m in befehle), ["Anmeldedienst: „anna", "Anmeldedienst: „ben"], meldungen)  # je Person einmal
        for meldung in meldungen:
            self.assertNotIn(self.MARKE, meldung)

    def test_abgelaufener_code_meldet_befehl(self):
        """Ein offenes Konto, dessen Code mit Frist abgelaufen ist, bleibt nicht ohne Hinweis gesperrt: der Start nennt den Befehl einmal-code."""
        p = anmeldedienst.person_anlegen(self.pfad, "ben", os.path.join(self.tmp, "ben"), None, einmal_hash=anmeldedienst.einmal_code()[1])
        self.assertEqual(anmeldedienst.codes_nachtragen(self.pfad), [])                          # Code noch gültig: nichts melden
        anmeldedienst._aendern(self.pfad, p["kennung"], lambda q, _personen: q.update(einmal_bis=int(time.time()) - 1))
        meldungen = anmeldedienst.codes_nachtragen(self.pfad)
        self.assertEqual(len(meldungen), 1)
        self.assertIn(f"einmal-code {p['kennung']}", meldungen[0])

    def test_person_anlegen_nennt_die_frist(self):
        """person-anlegen --passwort-beim-ersten-login nennt die Frist des Codes (CODE_DAUER in Stunden)."""
        rueck, aus = self.befehl("person-anlegen", "ben", os.path.join(self.tmp, "ben"), "--passwort-beim-ersten-login")
        self.assertEqual(rueck, 0)
        self.assertIn(f"nur mit diesem Einmal-Code (gilt {anmeldedienst.CODE_DAUER // 3600} Stunden): ", aus)
        self.assertTrue(anmeldedienst.code_passt(self.person("ben"), aus.strip().rsplit(" ", 1)[1]))

    def test_alter_code_ohne_frist_verfaellt(self):
        """Ein Code einer älteren Fassung ohne Frist gilt nach dem Start nicht mehr (er kann in alten Logs stehen); das Protokoll nennt den Befehl."""
        code, einmal_hash = anmeldedienst.einmal_code()
        p = anmeldedienst.person_anlegen(self.pfad, "ben", os.path.join(self.tmp, "ben"), None, einmal_hash=einmal_hash)
        anmeldedienst._aendern(self.pfad, p["kennung"], lambda q, _personen: q.pop("einmal_bis"))
        meldungen = anmeldedienst.codes_nachtragen(self.pfad)
        self.assertEqual(len(meldungen), 1)
        self.assertIn(f"einmal-code {p['kennung']}", meldungen[0])
        self.assertNotIn("einmal_hash", self.person("ben"))
        self.assertFalse(anmeldedienst.code_passt(self.person("ben"), code))

    def test_befehl_einmal_code_nur_auf_der_konsole(self):
        """einmal-code <ID> gibt einem offenen Konto einen neuen Code (mit Frist) und zeigt ihn nur dort; mit Passwort lehnt er ab."""
        offen = anmeldedienst.person_anlegen(self.pfad, "ben", os.path.join(self.tmp, "ben"), None)
        rueck, aus = self.befehl("einmal-code", offen["kennung"])
        self.assertEqual(rueck, 0)
        code = aus.strip().rsplit(" ", 1)[1]
        self.assertTrue(anmeldedienst.code_passt(self.person("ben"), code))
        fest = anmeldedienst.person_anlegen(self.pfad, "carla", os.path.join(self.tmp, "carla"), "Pruef-Passwort-123", runden=1000)
        self.assertEqual(self.befehl("einmal-code", fest["kennung"])[0], 1)
        self.assertNotIn("passwort_offen", self.person("carla"))


    def test_befehl_nennt_die_frist_aus_code_dauer(self):
        """Die Ausgabe von einmal-code nennt die Frist aus CODE_DAUER (in Stunden), nicht eine feste Zahl."""
        offen = anmeldedienst.person_anlegen(self.pfad, "ben", os.path.join(self.tmp, "ben"), None)
        with mock.patch.object(anmeldedienst.anmelde_grund, "CODE_DAUER", 5 * 3600):
            aus = self.befehl("einmal-code", offen["kennung"])[1]
        self.assertIn("gilt 5 Stunden", aus)

class HstsTest(KleinBasis):
    """Sicherheit Nr. 12: Unter HTTPS trägt jede Antwort HSTS (ohne includeSubDomains), über HTTP keine."""

    def hsts(self, **pf_angaben) -> list:
        """Startet den Anmeldedienst ohne Personen -> Werte von Strict-Transport-Security der Anmeldeseite und von /health."""
        self.anmeldedienst_starten(**pf_angaben)
        werte = []
        for pfad in ("/", "/health"):
            werte += [w for n, w in self.anfrage("GET", pfad)[1] if n.lower() == "strict-transport-security"]
        return werte

    def test_unter_https_mit_hsts(self):
        """ANMELDEDIENST_SICHER=1: beide Antworten mit genau max-age=31536000."""
        self.assertEqual(self.hsts(sicher=True), [anmeldedienst.HSTS] * 2)
        self.assertNotIn("includeSubDomains", anmeldedienst.HSTS)

    def test_ueber_http_ohne_hsts(self):
        """Ohne HTTPS kein HSTS (Browser würden ihn über http ohnehin verwerfen)."""
        self.assertEqual(self.hsts(), [])


class RechteTest(KleinBasis):
    """Sicherheit D2: Neue Datenordner und Dateien (Datenbank, Nachtsicherungen) sind nur für den Besitzer lesbar, nicht 0755/0644 am Host."""

    def test_main_setzt_umask_vor_jedem_befehl(self):
        """main() setzt die umask 0o077 vor dem Dienst und vor jedem Befehl (auch per docker exec, etwa person-anlegen); die Apps der Personen
        erben sie über Popen."""
        for argv, modul, ersatz in (([], anmeldedienst, "dienst"), (["liste"], anmeldedienst.anmelde_grund, "personen_lesen")):
            reihenfolge = []
            with mock.patch.object(os, "umask", side_effect=lambda m: reihenfolge.append(("umask", m)) or 0o022),                     mock.patch.object(modul, ersatz, side_effect=lambda *_, **__: reihenfolge.append("befehl") or []):
                anmeldedienst.main(argv, daten=self.tmp)
            self.assertEqual(reihenfolge[:2], [("umask", anmeldedienst.UMASK_NUR_BESITZER), "befehl"], argv)
        self.assertEqual(anmeldedienst.UMASK_NUR_BESITZER, 0o077)

    def test_neuer_datenordner_nur_fuer_besitzer(self):
        """Auch bei offener umask 0o022 legt „Neu anlegen“ den Datenordner der Person mit 0700 an. Unter Windows in WSL (0 übersprungene im Gate)."""
        if os.name != "posix":
            return in_wsl(self, WSL_FEHLT_POSIX)
        alt = os.umask(0o022)
        self.addCleanup(os.umask, alt)
        self.anmeldedienst_starten()
        person = self.pf.person_neu("bert", "Bert", passwort("bert"))
        self.assertEqual(os.stat(person["ordner"]).st_mode & 0o077, 0)


class WacheTest(KleinBasis):
    """Dauer-Debug 25.12.2026: Die Wache lässt einen inzwischen ersetzten Dienst in Ruhe und überlebt einen misslungenen Neustart."""

    def port_von(self, benutzer: str) -> int:
        """Der Anschluss der Person in der Liste."""
        return next(p["port"] for p in anmeldedienst.personen_lesen(self.liste) if p["benutzer"] == benutzer)

    def test_entsperren_in_der_neustart_pause_behaelt_den_dienst(self):
        """Dienst abgestürzt, Admin sperrt und entsperrt während der Pause der Wache: Der neue Dienst behält seinen Anschluss. Vorher hielt die
        alte Wache ihn für fremd belegt, trug einen anderen ein und die Person bekam bis zum nächsten Neustart nur 502."""
        self.starten("anna", "ben")
        ben, pause_da, weiter = self.ids["ben"], threading.Event(), threading.Event()

        def pause(_dauer):
            """Ersatz für halt.wait: hält die Wache an, bis der Test sie weiterlässt."""
            pause_da.set()
            weiter.wait(30)
            return False
        with mock.patch.object(self.pf.halt, "wait", pause):
            self.pf.prozesse[ben].kill()
            self.assertTrue(pause_da.wait(30))
            self.pf.sperren(ben, True)
            self.pf.sperren(ben, False)
        ende = time.monotonic() + 30
        while not self.pf.dienst_laeuft(self.pf.person_aktuell(ben)):
            self.assertLess(time.monotonic(), ende, "Der neue Dienst startet nicht")
            time.sleep(0.05)
        port, faeden = self.port_von("ben"), threading.active_count()
        weiter.set()
        while threading.active_count() >= faeden and time.monotonic() < ende and self.port_von("ben") == port:
            time.sleep(0.05)                                # die alte Wache endet (oder trägt, vor der Behebung, einen anderen Anschluss ein)
        self.assertEqual(self.port_von("ben"), port)
        self.assertTrue(self.pf.dienst_laeuft(self.pf.person_aktuell(ben)))

    def test_misslungener_neustart_wird_wiederholt(self):
        """Scheitert ein Neustart (OSError, etwa Datenträger voll oder zu viele Prozesse), versucht die Wache es nach der nächsten Pause wieder."""
        self.starten("anna")
        anna, echt, fehler = self.ids["anna"], self.pf._starten, [OSError(errno.ENOSPC, "voll")]
        alt = self.pf.prozesse[anna]

        def starten(*args, **kw):
            """Scheitert beim ersten Aufruf, danach wie immer."""
            if fehler:
                raise fehler.pop()
            return echt(*args, **kw)
        with mock.patch.object(self.pf, "_starten", starten), mock.patch.object(threading, "excepthook", lambda _: None):
            alt.kill()
            ende = time.monotonic() + 15
            while self.pf.prozesse[anna] is alt and time.monotonic() < ende:
                time.sleep(0.05)
        self.assertEqual(fehler, [])
        self.assertIsNot(self.pf.prozesse[anna], alt)


class StoppenSchreibfehlerTest(KleinBasis):
    """Dauer-Debug 25.12.2026: Lässt sich die Sitzungsdatei nicht schreiben (Datenträger voll), bleibt beim Sperren und Löschen kein Dienst
    ohne Aufsicht zurück."""

    def setUp(self):
        """Zwei Personen mit laufenden Diensten; ben ist angemeldet (nur dann schreibt das Beenden die Sitzungsdatei)."""
        super().setUp()
        self.starten("anna", "ben")
        self.ben = self.ids["ben"]
        self.assertTrue(self.anmelden("ben"))
        self.prozess = self.pf.prozesse[self.ben]
        self.addCleanup(self.prozess.wait)
        self.addCleanup(self.prozess.kill)

    def test_sperren_beendet_den_dienst(self):
        """Der Fehler geht hoch, der Prozess ist trotzdem beendet: Die Person steht schon als gesperrt in der Liste."""
        with mock.patch.object(anmeldedienst.anmelde_sitzungen, "sitzungen_schreiben", side_effect=OSError), self.assertRaises(OSError):
            self.pf.sperren(self.ben, True)
        self.assertIsNotNone(self.prozess.poll())

    def test_loeschen_startet_den_dienst_wieder(self):
        """Das Löschen bricht ab: Die Person bleibt in der Liste, und genau ein Dienst läuft wieder für sie."""
        with mock.patch.object(anmeldedienst.anmelde_sitzungen, "sitzungen_schreiben", side_effect=OSError), self.assertRaises(OSError):
            self.pf.loeschen(self.ben)
        self.assertIsNotNone(self.prozess.poll())
        self.assertIn(self.ben, [p["kennung"] for p in anmeldedienst.personen_lesen(self.liste)])
        self.assertIn(self.ben, self.pf.prozesse)


if __name__ == "__main__":
    unittest.main()
