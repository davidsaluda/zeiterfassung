# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Betrieb des Servers (Optimierung 16.12.2026): Die Automatik läuft Schritt für Schritt weiter, auch wenn ein Nebenschritt wirft; Fehler stehen
mit Datei und Zeile gedrosselt im Protokoll; je Sync-Durchgang eine Zeile, die Ablage nur als Zähler mit Tagesübersicht; die Nachtsicherung
schreibt ihren Erfolg ins Protokoll; der Healthcheck des Containers schlägt bei alter Nachtsicherung oder wenig Platz an; die beiden Notdienste
(App und Anmeldedienst) antworten gleich. Nur Wegwerf-Ordner und erfundene Tage, nie die echte Datenbank."""
import contextlib
import http.client
import io
import os
import re
import shutil
import sys
import tempfile
import threading
import unittest
from datetime import date, datetime
from unittest import mock

WURZEL = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(WURZEL, "app"))
sys.path.insert(0, os.path.join(WURZEL, "anmeldedienst"))
import server  # noqa: E402
import anmeldedienst  # noqa: E402
from daten import protokoll, sync  # noqa: E402
from routen import routen_ablage  # noqa: E402
from routen.eingabe import Fehler  # noqa: E402
from tests.vorlage import SERVER_TAKT  # noqa: E402

KEIN_SYNC = ((0, None), None)                                # Rückgabe von sync.automatik_schritt, wenn nichts fällig war
APP_DATEIEN = ("server.py", "desktop.py", os.path.join("daten", "sync.py"), os.path.join("daten", "db.py"),
               *(os.path.join("daten", f"{m}.py") for m in ("db_schema", "db_pruefung", "db_sync", "db_sicherung")))
NACKTER_FEHLERNAME = re.compile(r"print\(.*__name__")


class Durchgaenge:
    """Ersatz für threading.Event: wait() lässt genau n Durchgänge der Automatik zu, danach endet sie (ohne Warten, ohne Uhr)."""

    def __init__(self, n: int = 1):
        """n: Zahl der Durchgänge."""
        self.n = n

    def wait(self, _abstand) -> bool:
        """False, solange noch Durchgänge übrig sind (die Schleife läuft), sonst True (halt gesetzt)."""
        self.n -= 1
        return self.n < 0


class MitDatenbank(unittest.TestCase):
    """Wegwerf-Datenordner mit einer Datenbank; Protokoll-Drosselung je Test frisch."""

    def setUp(self):
        """Erstellt den Server ohne ihn zu starten und setzt die Drosselung zurück."""
        self.daten = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.daten, True)
        with mock.patch.dict(os.environ, HO_PLATTFORM="server"):
            self.httpd, self.db = server.erstellen(self.daten, 0)
        self.addCleanup(self.httpd.server_close)
        protokoll.zuruecksetzen()
        self.addCleanup(protokoll.zuruecksetzen)


class Automatik(MitDatenbank):
    """_lokale_automatik: je Schritt ein eigenes try (Punkt 2/13); ein kaputter Nebenschritt hält den Sync nie an."""

    def laufen(self, n: int = 1, schritt=None, **patches) -> tuple:
        """Lässt die Automatik n Durchgänge laufen (Server ohne Admin: keine Update-Prüfung). -> (Mock von sync.automatik_schritt, Protokoll)."""
        aus = io.StringIO()
        with contextlib.ExitStack() as stapel:
            stapel.enter_context(mock.patch.dict(os.environ, HO_PLATTFORM="server", HO_OHNE_UPDATE="1"))
            sync_schritt = stapel.enter_context(mock.patch.object(sync, "automatik_schritt", **(schritt or {"return_value": KEIN_SYNC})))
            stapel.enter_context(mock.patch.object(sync, "abmelden_nach"))
            for ziel, wert in patches.items():
                stapel.enter_context(mock.patch(ziel, **wert))
            stapel.enter_context(contextlib.redirect_stdout(aus))
            server._lokale_automatik(self.db, self.daten, Durchgaenge(n), 0, ziel_holen=lambda: None)
        return sync_schritt, aus.getvalue()

    def test_papierkorb_wirft_sync_laeuft(self):
        with mock.patch.object(self.db, "papierkorb_aufraeumen", side_effect=OSError(28, "voll /geheim")):
            sync_schritt, aus = self.laufen()
        self.assertTrue(sync_schritt.called)
        self.assertIn("OSError", aus)
        self.assertIn("server.py", aus)                       # Datei und Zeile statt nur der Fehlername
        self.assertNotIn("geheim", aus)

    def test_freigabe_angleich_wirft_sync_laeuft(self):
        sync_schritt, aus = self.laufen(**{"routen.anschluesse.freigabe_angleichen": {"side_effect": RuntimeError("x")}})
        self.assertTrue(sync_schritt.called)
        self.assertIn("RuntimeError", aus)

    def test_ziel_holen_wirft_sync_laeuft_ohne_ziel(self):
        aus = io.StringIO()
        with mock.patch.dict(os.environ, HO_PLATTFORM="server", HO_OHNE_UPDATE="1"), \
                mock.patch.object(sync, "automatik_schritt", return_value=KEIN_SYNC) as sync_schritt, \
                mock.patch.object(sync, "abmelden_nach"), contextlib.redirect_stdout(aus):
            server._lokale_automatik(self.db, self.daten, Durchgaenge(1), 0, ziel_holen=mock.Mock(side_effect=OSError("weg")))
        self.assertIsNone(sync_schritt.call_args_list[0].args[2])

    def test_ein_sync_ziel_wirft_die_anderen_laufen(self):
        with mock.patch.object(server, "freigabe_an", return_value=True), mock.patch.object(server, "eigene_ablage", return_value=None):
            sync_schritt, aus = self.laufen(schritt={"side_effect": [RuntimeError("erstes"), KEIN_SYNC, KEIN_SYNC, KEIN_SYNC]})
        self.assertGreaterEqual(sync_schritt.call_count, 2)
        self.assertIn("RuntimeError", aus)

    def test_abmelden_laeuft_auch_wenn_sync_wirft(self):
        with mock.patch.dict(os.environ, HO_PLATTFORM="server", HO_OHNE_UPDATE="1"), \
                mock.patch.object(sync, "automatik_schritt", side_effect=RuntimeError("x")), \
                mock.patch.object(sync, "abmelden_nach") as abmelden, contextlib.redirect_stdout(io.StringIO()):
            server._lokale_automatik(self.db, self.daten, Durchgaenge(1), 0, ziel_holen=lambda: None)
        self.assertTrue(abmelden.called)

    def test_ziel_holen_wirft_keine_abmeldung(self):
        """Ohne gelesenes Ziel fehlte der Ordner unter den eingerichteten Zielen: abmelden_nach hielte die Abmeldung sonst zu früh für fertig."""
        with mock.patch.dict(os.environ, HO_PLATTFORM="server", HO_OHNE_UPDATE="1"), \
                mock.patch.object(sync, "automatik_schritt", return_value=KEIN_SYNC), \
                mock.patch.object(sync, "abmelden_nach") as abmelden, contextlib.redirect_stdout(io.StringIO()):
            server._lokale_automatik(self.db, self.daten, Durchgaenge(1), 0, ziel_holen=mock.Mock(side_effect=OSError("weg")))
        self.assertFalse(abmelden.called)

    def test_faellig_wirft_naechster_durchgang_laeuft(self):
        with mock.patch.object(sync, "faellig", side_effect=RuntimeError("x")):
            sync_schritt, aus = self.laufen(2)
        self.assertEqual(sync_schritt.call_count, 2)
        self.assertIn("RuntimeError", aus)

    def test_fehler_ausserhalb_der_schritte_beendet_den_faden_nicht(self):
        """Das Netz um den Durchgang: Wirft etwas außerhalb von _versuchen (hier plattform), endet der Faden nicht, der nächste Durchgang kommt."""
        with mock.patch.object(server, "plattform", side_effect=RuntimeError("x")):
            _, aus = self.laufen(2)
        self.assertEqual(aus.count("Automatik: RuntimeError"), 1)   # zweimal geworfen, gedrosselt

    def test_wiederholter_fehler_gedrosselt(self):
        """Derselbe Fehler in drei Durchgängen (Papierkorb räumt erst nach Erfolg nicht mehr auf): eine Zeile, nicht drei."""
        with mock.patch.object(self.db, "papierkorb_aufraeumen", side_effect=OSError("x")) as aufraeumen:
            sync_schritt, aus = self.laufen(3)
        self.assertEqual(aufraeumen.call_count, 3)
        self.assertEqual(sync_schritt.call_count, 3)
        self.assertEqual(aus.count("OSError\n"), 1)

    def test_rueckgaengig_offen_kein_sync(self):
        with mock.patch("daten.rueckgaengig.offen", return_value=True):
            sync_schritt, _ = self.laufen()
        self.assertFalse(sync_schritt.called)


class SyncZeile(MitDatenbank):
    """Punkt 4: je Sync-Durchgang eine Protokollzeile (Ziel-Art, Ergebnis, übernommene Sätze, Dauer), nichts, wenn nichts fällig war."""

    def laufen(self, ergebnis) -> str:
        """Ein Durchgang, in dem nur das Ordner-Ziel ein Ergebnis liefert. -> Protokoll."""
        aus = io.StringIO()
        rueck = [((1, datetime.now(), 0), ergebnis)] + [KEIN_SYNC] * 3
        with mock.patch.dict(os.environ, HO_PLATTFORM="server", HO_OHNE_UPDATE="1"), \
                mock.patch.object(sync, "automatik_schritt", side_effect=rueck), mock.patch.object(sync, "abmelden_nach"), \
                contextlib.redirect_stdout(aus):
            server._lokale_automatik(self.db, self.daten, Durchgaenge(1), 0, ziel_holen=lambda: None)
        return aus.getvalue()

    def test_erfolg_eine_zeile(self):
        aus = self.laufen({"ok": True, "fehler": "", "geraete": 2, "uebernommen": 3, "zeit": "x"})
        self.assertRegex(aus, r"Sync ordner: ok, 3 übernommen, 2 Geräte, \d+ ms")

    def test_fehler_ohne_fehlertext(self):
        aus = self.laufen({"ok": False, "fehler": "Ordner /geheim/abc fehlt"})
        self.assertRegex(aus, r"Sync ordner: Fehler, 0 übernommen, 0 Geräte, \d+ ms")
        self.assertNotIn("geheim", aus)

    def test_nichts_faellig_keine_zeile(self):
        self.assertNotIn("Sync ", self.laufen(None))


class Waechter(unittest.TestCase):
    """Punkt 3: Fehler kommen über protokoll.melden und fehler_text ins Protokoll, nie als nackter Fehlername per print."""

    def test_kein_print_mit_fehlername_im_app_code(self):
        funde = []
        for wurzel, _, dateien in os.walk(os.path.join(WURZEL, "app")):
            for name in dateien:
                if name.endswith(".py"):
                    with open(os.path.join(wurzel, name), encoding="utf-8") as f:
                        funde += [f"{name}:{nr}" for nr, zeile in enumerate(f, 1) if NACKTER_FEHLERNAME.search(zeile)]
        self.assertEqual(funde, [])


class Tageszaehler(unittest.TestCase):
    """Zähler mit Tagesübersicht (Ablage der App und Geräte-Weg des Anmeldedienstes): nur Zahlen, eine Zeile beim ersten Zugriff des Folgetags."""

    def pruefen(self, klasse):
        """Gleiches Verhalten in App und Anmeldedienst."""
        z = klasse("Ablage", ("abrufe", "schreibzugriffe", "fehler"))
        aus = io.StringIO()
        with contextlib.redirect_stdout(aus):
            for art in ("abrufe", "abrufe", "schreibzugriffe"):
                z.zaehlen(art, date(2031, 12, 31))
            self.assertEqual(aus.getvalue(), "")
            z.zaehlen("fehler", date(2032, 1, 1))              # Jahreswechsel: Übersicht des Vortags
        self.assertEqual(aus.getvalue(), "Ablage am 31.12.2031: 2 abrufe, 1 schreibzugriffe, 0 fehler\n")
        with contextlib.redirect_stdout(aus := io.StringIO()):
            z.zaehlen("abrufe", date(2032, 1, 3))
        self.assertEqual(aus.getvalue(), "Ablage am 01.01.2032: 0 abrufe, 0 schreibzugriffe, 1 fehler\n")

    def test_app(self):
        self.pruefen(protokoll.Tageszaehler)

    def test_anmeldedienst(self):
        self.pruefen(anmeldedienst.Tageszaehler)


class AblageZaehlt(unittest.TestCase):
    """Die Route /api/ablage zählt Abrufe, Schreibzugriffe und abgewiesene Anfragen, ohne Pfad und Gerät."""

    def zaehlen(self, methode: str, fehler=None) -> list:
        """Ruft _routen_ablage mit einem Ersatz für _ablage. -> Liste der gezählten Arten."""
        h = mock.Mock(daten_ordner="")
        h._ablage = mock.Mock(side_effect=fehler, return_value={})
        with mock.patch.object(routen_ablage.ABLAGE_ZAEHLER, "zaehlen") as zaehlen:
            try:
                routen_ablage.AblageRouten._routen_ablage(h, methode, "/api/ablage/abgleich-00000000000000aa.zsich", None, False)
            except Fehler:
                pass
        return [c.args[0] for c in zaehlen.call_args_list]

    def test_arten(self):
        self.assertEqual(self.zaehlen("GET"), ["abrufe"])
        self.assertEqual(self.zaehlen("PUT"), ["schreibzugriffe"])
        self.assertEqual(self.zaehlen("DELETE"), ["schreibzugriffe"])
        self.assertEqual(self.zaehlen("GET", Fehler("Nicht gefunden", 404)), ["fehler"])


class Nachtsicherung(MitDatenbank):
    """Punkt 9: eine Bedingung für Schleife und Start (sichern_wenn_tage), Erfolg mit Datei, Größe und Dauer im Protokoll, ohne Pfad."""

    def test_leere_datenbank_sichert_nicht(self):
        ordner = os.path.join(self.daten, server.SICHERUNG_ORDNER)
        self.assertFalse(server.sichern_wenn_tage(self.db, ordner))
        self.assertFalse(os.path.isdir(ordner) and os.listdir(ordner))

    def test_erfolg_im_protokoll_ohne_pfad(self):
        self.db.tag_setzen(date(2031, 6, 2), 0, 480, "", "")
        aus = io.StringIO()
        with contextlib.redirect_stdout(aus):
            server.tagessicherung(self.db, self.daten)
        self.assertRegex(aus.getvalue(), r"Nachtsicherung geschrieben: zeiterfassung-\d{4}-\d\d-\d\d\.db, \d+ kB, \d+ ms")
        self.assertNotIn(self.daten, aus.getvalue())

    def test_nur_wenn_fehlt_einmal_am_tag(self):
        self.db.tag_setzen(date(2031, 6, 2), 0, 480, "", "")
        ordner = os.path.join(self.daten, server.SICHERUNG_ORDNER)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertTrue(server.sichern_wenn_tage(self.db, ordner, nur_wenn_fehlt=True))
            self.assertFalse(server.sichern_wenn_tage(self.db, ordner, nur_wenn_fehlt=True))
            self.assertTrue(server.sichern_wenn_tage(self.db, ordner))      # die Nachtschleife sichert immer


class Gesundheit(unittest.TestCase):
    """Punkt 5: Healthcheck des Containers (anmeldedienst.py gesund) schlägt an bei Nachtsicherung älter als 36 h oder unter 10 % freiem Platz."""

    def test_schwellen(self):
        faelle = [({"ok": True}, True), ({"ok": True, "alter_nachtsicherung_stunden": None, "platz_frei_prozent": None}, True),
                  ({"ok": True, "alter_nachtsicherung_stunden": 36, "platz_frei_prozent": 10}, True),
                  ({"ok": True, "alter_nachtsicherung_stunden": 36.1, "platz_frei_prozent": 50}, False),
                  ({"ok": True, "alter_nachtsicherung_stunden": 0, "platz_frei_prozent": 9.9}, False),
                  ({"ok": False, "alter_nachtsicherung_stunden": 1, "platz_frei_prozent": 50}, False)]
        for werte, soll in faelle:
            with self.subTest(werte=werte):
                self.assertIs(anmeldedienst.gesund_urteil(werte), soll)

    def test_konstanten(self):
        self.assertEqual((anmeldedienst.NACHTSICHERUNG_MAX_STUNDEN, anmeldedienst.PLATZ_MIN_PROZENT), (36, 10))

    def test_befehl_gesund(self):
        daten = tempfile.mkdtemp()                                  # eigener Ordner: main() sieht dort nach der Personenliste
        self.addCleanup(shutil.rmtree, daten, ignore_errors=True)
        for antwort, code in ((None, 1), ({"ok": True, "alter_nachtsicherung_stunden": 40}, 1), ({"ok": True, "alter_nachtsicherung_stunden": 3}, 0)):
            with self.subTest(antwort=antwort), mock.patch.object(anmeldedienst.anmelde_betrieb, "_health_lesen", return_value=antwort), \
                    mock.patch.object(anmeldedienst.os, "umask"):     # main() setzte sie sonst für den ganzen Testprozess
                self.assertEqual(anmeldedienst.main(["gesund"], daten=daten), code)

    def test_compose_nutzt_befehl(self):
        for datei in ("compose.yaml", os.path.join("anmeldedienst", "compose-vorschlag.yaml")):
            if datei == "compose.yaml" and not os.path.exists(os.path.join(WURZEL, datei)):
                continue                                            # die eigene compose.yaml geht nicht in die Weitergabe
            with self.subTest(datei=datei), open(os.path.join(WURZEL, datei), encoding="utf-8") as f:
                self.assertIn('test: ["CMD", "python", "/anmeldedienst/anmeldedienst.py", "gesund"]', f.read())


class NotdiensteGleich(unittest.TestCase):
    """Punkt 10: Der Notdienst steht in App und Anmeldedienst je einmal (der Anmeldedienst importiert nichts aus app). Beide antworten gleich;
    erlaubte Unterschiede: das Datum und die Reihenfolge der Gerätefunktionen in Permissions-Policy (verglichen als Menge)."""

    ERLAUBT = {"date"}

    def antwort(self, klasse, methode: str, koerper: bytes = b"") -> tuple:
        """Status, Köpfe (ohne erlaubte Unterschiede) und Körper einer Anfrage an einen Notdienst auf einem freien Anschluss."""
        httpd = server.Dienst(("127.0.0.1", 0), klasse)
        threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        try:
            v = http.client.HTTPConnection("127.0.0.1", httpd.server_address[1], timeout=10)
            v.request(methode, "/health", body=koerper or None)
            r = v.getresponse()
            koepfe = {k.lower(): w for k, w in r.getheaders() if k.lower() not in self.ERLAUBT}
            koepfe["permissions-policy"] = sorted(koepfe.get("permissions-policy", "").split(", "))
            return r.status, koepfe, r.read()
        finally:
            httpd.shutdown()
            httpd.server_close()

    def test_gleiche_antwort(self):
        for methode, koerper in (("GET", b""), ("POST", b"{}"), ("HEAD", b""), ("DELETE", b"x" * 10)):
            with self.subTest(methode=methode):
                self.assertEqual(self.antwort(server.Notdienst, methode, koerper), self.antwort(anmeldedienst.Notdienst, methode, koerper))

    def test_gleiche_konstanten(self):
        for name in ("TEXT_DATEN_GESPERRT", "NOTDIENST_SEITE", "NOTDIENST_CSP", "NOTDIENST_KOERPER_MAX"):
            with self.subTest(name=name):
                self.assertEqual(getattr(server, name), getattr(anmeldedienst, name))


if __name__ == "__main__":
    unittest.main()
