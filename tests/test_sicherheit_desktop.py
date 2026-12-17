# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Sicherheitstests der Desktop-Fassung: Umzug des alten Datenordners neben der .exe ins Benutzerprofil.

Nur Temp-Ordner und ein vorgetäuschtes Profil (LOCALAPPDATA), nie der echte Datenordner."""
import glob
import os
import sys
import tempfile
import unittest
import unittest.mock

import desktop
import http.client
import threading
import time
from unittest import mock
import server
from daten import einmal
from tests.vorlage import SERVER_TAKT

DB = "zeiterfassung.db"


@unittest.skipUnless(os.name == "nt", "Die Desktop-Fassung gibt es nur für Windows")
class Umzug(unittest.TestCase):
    """datenordner() der gebauten Fassung: Schein-.exe im Temp-Ordner, Profil unter einem eigenen LOCALAPPDATA."""

    def setUp(self):
        """Temp-Ordner mit Schein-.exe und eigenem Profil; sys.frozen, sys.executable und die Umgebung danach wie vorher."""
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.ordner = os.path.join(t.name, "Desktop")
        os.makedirs(self.ordner)
        wurzel = os.path.join(t.name, "LocalAppData")
        self.profil = os.path.join(wurzel, "Zeiterfassung")
        umgebung = unittest.mock.patch.dict(os.environ, {"LOCALAPPDATA": wurzel, "HO_DATEN": ""})
        umgebung.start()
        self.addCleanup(umgebung.stop)
        exe = sys.executable
        self.addCleanup(setattr, sys, "executable", exe)
        sys.executable = os.path.join(self.ordner, "Zeiterfassung.exe")
        sys.frozen = True
        self.addCleanup(delattr, sys, "frozen")

    def schreiben(self, pfad, inhalt):
        """Legt eine Datei samt Ordnern an."""
        os.makedirs(os.path.dirname(pfad), exist_ok=True)
        with open(pfad, "w") as f:
            f.write(inhalt)

    def lesen(self, pfad):
        """Inhalt einer Datei."""
        with open(pfad) as f:
            return f.read()

    def test_fremder_ordner_daten_bleibt_liegen(self):
        """Ein eigener Ordner „Daten“ der Person neben der .exe (ohne Datenbank) ist kein alter Datenordner: Er bleibt, das Profil bleibt unverändert."""
        fremd = os.path.join(self.ordner, "Daten", "Steuer", "bescheid.txt")
        self.schreiben(fremd, "privat")
        self.schreiben(os.path.join(self.profil, DB), "echt")
        self.assertEqual(desktop.datenordner(), self.profil)
        self.assertEqual(self.lesen(fremd), "privat")
        self.assertEqual(self.lesen(os.path.join(self.profil, DB)), "echt")
        self.assertEqual(glob.glob(self.profil + "-vor-umzug-*"), [])
        self.assertFalse(os.path.exists(self.profil + ".neu"))

    def test_umzug_gesperrt_stellt_alten_stand_her(self):
        """Hält eine laufende App das Profil offen (Umbenennen scheitert), gilt diesmal der alte Ordner: keine Ausnahme, nichts verwaist in „.neu“."""
        neben = os.path.join(self.ordner, "daten")
        self.schreiben(os.path.join(neben, DB), "stick")
        self.schreiben(os.path.join(self.profil, DB), "laufend")
        echt = os.rename

        def umbenennen(alt, neu):
            """Wie os.rename, nur das Profil ist gesperrt."""
            if os.path.normcase(os.path.abspath(alt)) == os.path.normcase(self.profil):
                raise PermissionError(13, "gesperrt")
            return echt(alt, neu)
        with unittest.mock.patch.object(desktop.os, "rename", umbenennen):
            self.assertEqual(desktop.datenordner(), neben)
        self.assertEqual(self.lesen(os.path.join(neben, DB)), "stick")
        self.assertEqual(self.lesen(os.path.join(self.profil, DB)), "laufend")
        self.assertFalse(os.path.exists(self.profil + ".neu"))
        self.assertEqual(glob.glob(self.profil + "-vor-umzug-*"), [])

    def test_umbenennen_ins_profil_scheitert_profil_kommt_zurueck(self):
        """Scheitert erst das Umbenennen von „.neu“ ins Profil, kommt das Profil aus der Reserve zurück und der alte Ordner gilt diesmal: nichts verwaist."""
        neben = os.path.join(self.ordner, "daten")
        self.schreiben(os.path.join(neben, DB), "stick")
        self.schreiben(os.path.join(self.profil, DB), "laufend")
        halb, echt = os.path.normcase(self.profil + ".neu"), os.rename

        def umbenennen(alt, neu):
            """Wie os.rename, nur „.neu“ lässt sich nicht umbenennen."""
            if os.path.normcase(os.path.abspath(alt)) == halb:
                raise PermissionError(13, "gesperrt")
            return echt(alt, neu)
        with unittest.mock.patch.object(desktop.os, "rename", umbenennen):
            self.assertEqual(desktop.datenordner(), neben)
        self.assertEqual(self.lesen(os.path.join(neben, DB)), "stick")
        self.assertEqual(self.lesen(os.path.join(self.profil, DB)), "laufend")
        self.assertFalse(os.path.exists(self.profil + ".neu"))
        self.assertEqual(glob.glob(self.profil + "-vor-umzug-*"), [])

    def test_rest_eines_abgebrochenen_umzugs_bleibt_erhalten(self):
        """Ein liegengebliebenes „Zeiterfassung.neu“ kann die einzige Kopie alter Daten sein: Der nächste Umzug löscht es nicht, er legt es unter neuem Namen beiseite."""
        self.schreiben(os.path.join(self.profil + ".neu", DB), "einzige Kopie")
        self.schreiben(os.path.join(self.ordner, "daten", DB), "neu")
        self.assertEqual(desktop.datenordner(), self.profil)
        self.assertEqual(self.lesen(os.path.join(self.profil, DB)), "neu")
        rest = glob.glob(self.profil + ".neu-*")
        self.assertEqual(len(rest), 1)
        self.assertEqual(self.lesen(os.path.join(rest[0], DB)), "einzige Kopie")

    def test_daten_der_person_mit_datenbank_bleibt_liegen(self):
        """Prüfung 19.11.2026 (3b): Ein Ordner „Daten“ der Person, in dem eine alte Fassung ihre Datenbank ablegte, enthält auch fremde Dateien.
        Er zieht nicht um: Beides bleibt neben der .exe, das Profil bleibt unverändert, nichts wird beiseitegelegt."""
        fremd = os.path.join(self.ordner, "Daten", "Steuer", "x.txt")
        self.schreiben(fremd, "privat")
        self.schreiben(os.path.join(self.ordner, "Daten", DB), "stick")
        self.schreiben(os.path.join(self.profil, DB), "echt")
        self.assertEqual(desktop.datenordner(), self.profil)
        self.assertEqual(self.lesen(fremd), "privat")
        self.assertEqual(self.lesen(os.path.join(self.ordner, "Daten", DB)), "stick")
        self.assertEqual(self.lesen(os.path.join(self.profil, DB)), "echt")
        self.assertEqual(os.listdir(self.profil), [DB])
        self.assertEqual(glob.glob(self.profil + "-vor-umzug-*"), [])

    def test_daten_der_person_ohne_profil_gilt_der_ordner(self):
        """Ohne Datenbank im Profil gilt ein solcher Ordner „Daten“ an Ort und Stelle (wie in den alten Fassungen): nichts zieht um."""
        daten = os.path.join(self.ordner, "Daten")
        self.schreiben(os.path.join(daten, "Steuer", "x.txt"), "privat")
        self.schreiben(os.path.join(daten, DB), "stick")
        self.assertEqual(os.path.normcase(desktop.datenordner()), os.path.normcase(daten))
        self.assertEqual(self.lesen(os.path.join(daten, DB)), "stick")
        self.assertFalse(os.path.exists(self.profil))

    def test_alle_namen_der_app_ziehen_um(self):
        """Ein Ordner nur mit Namen, die die App selbst anlegt (auch in anderer Schreibweise), zieht ganz um."""
        neben = os.path.join(self.ordner, "daten")
        for name in (DB, DB + "-wal", "Geraet.json", "laeuft.json", "protokoll.txt", os.path.join("fenster-app", "x"),
                     os.path.join("sicherung", "a.db"), os.path.join("abgleich", "b"), os.path.join("profile", "c.json")):
            self.schreiben(os.path.join(neben, name), "app")
        self.assertEqual(desktop.datenordner(), self.profil)
        self.assertFalse(os.path.exists(neben))
        self.assertEqual(self.lesen(os.path.join(self.profil, "sicherung", "a.db")), "app")

    def test_rueckweg_scheitert_doppelt_ohne_absturz(self):
        """Prüfung 19.11.2026 (5c): Scheitern erst „.neu“ ins Profil und danach auch der Rückweg aus der Reserve, stürzt der Start nicht ab.
        Er gibt einen Ordner mit der Datenbank zurück, und der nächste Start setzt den Umzug fort."""
        self.schreiben(os.path.join(self.ordner, "daten", DB), "stick")
        self.schreiben(os.path.join(self.profil, DB), "laufend")
        halb, echt = os.path.normcase(self.profil + ".neu"), os.rename

        def umbenennen(alt, neu):
            """Wie os.rename, nur „.neu“ und die Reserve lassen sich nicht umbenennen (etwa ein Virenscanner hält sie offen)."""
            quelle = os.path.normcase(os.path.abspath(alt))
            if quelle == halb or "-vor-umzug-" in quelle:
                raise PermissionError(13, "gesperrt")
            return echt(alt, neu)
        with unittest.mock.patch.object(desktop.os, "rename", umbenennen):
            ergebnis = desktop.datenordner()
        self.assertEqual(self.lesen(os.path.join(ergebnis, DB)), "stick")
        self.assertEqual(desktop.datenordner(), self.profil)
        self.assertEqual(self.lesen(os.path.join(self.profil, DB)), "stick")
        reserve = glob.glob(self.profil + "-vor-umzug-*")
        self.assertEqual([self.lesen(os.path.join(r, DB)) for r in reserve], ["laufend"])

    def test_abgebrochener_umzug_wird_fertig(self):
        """Prüfung 19.11.2026 (5a): Endete ein Start zwischen den beiden Umbenennungen, fehlt das Profil und die Daten liegen in „.neu“.
        Der nächste Start setzt sie als Profil ein, statt leer zu beginnen."""
        self.schreiben(os.path.join(self.profil + ".neu", DB), "stick")
        self.schreiben(os.path.join(self.profil + "-vor-umzug-2026-11-19_080000", DB), "alt")
        self.assertEqual(desktop.datenordner(), self.profil)
        self.assertEqual(self.lesen(os.path.join(self.profil, DB)), "stick")
        self.assertFalse(os.path.exists(self.profil + ".neu"))

    def test_abgebrochener_umzug_scheitert_ordner_der_person_bleibt_sauber(self):
        """Scheitert das Fertig-Einsetzen von „.neu“, wandert es nicht in einen Ordner „Daten“ der Person: Es bleibt liegen und gilt diesmal."""
        daten = os.path.join(self.ordner, "Daten")
        self.schreiben(os.path.join(daten, "Steuer", "x.txt"), "privat")
        self.schreiben(os.path.join(self.profil + ".neu", DB), "stick")
        halb, echt = os.path.normcase(self.profil + ".neu"), os.rename

        def umbenennen(alt, neu):
            """Wie os.rename, nur „.neu“ lässt sich nicht umbenennen."""
            if os.path.normcase(os.path.abspath(alt)) == halb:
                raise PermissionError(13, "gesperrt")
            return echt(alt, neu)
        with unittest.mock.patch.object(desktop.os, "rename", umbenennen):
            self.assertEqual(desktop.datenordner(), self.profil + ".neu")
        self.assertEqual(os.listdir(daten), ["Steuer"])
        self.assertEqual(self.lesen(os.path.join(self.profil + ".neu", DB)), "stick")

    def test_zweiter_start_gleichzeitig_findet_die_daten(self):
        """Prüfung 19.11.2026 (Wettlauf): Ein zweiter Start sah den alten Ordner noch, ein erster zieht ihn in der Zwischenzeit ganz um.
        Der zweite wartet auf die Umzugssperre, prüft neu und landet im Profil, nicht in einem leeren Ordner neben der .exe."""
        neben = os.path.join(self.ordner, "daten")
        self.schreiben(os.path.join(neben, DB), "stick")
        echt, erster = os.makedirs, []

        def anlegen(pfad, *a, **k):
            """Wie os.makedirs; beim ersten Aufruf läuft vorher ein anderer Start ganz durch."""
            if not erster:
                erster.append(None)                         # vor dem inneren Start setzen: Der ruft os.makedirs selbst auf
                erster[0] = desktop.datenordner()
            return echt(pfad, *a, **k)
        with unittest.mock.patch.object(desktop.os, "makedirs", anlegen):
            zweiter = desktop.datenordner()
        self.assertEqual(erster, [self.profil])
        self.assertEqual(zweiter, self.profil)
        self.assertEqual(self.lesen(os.path.join(self.profil, DB)), "stick")
        self.assertFalse(os.path.exists(neben))
        self.assertEqual(glob.glob(self.profil + "-vor-umzug-*"), [])

    def test_umzugssperre_nicht_zu_bekommen(self):
        """Bekommt ein Start die Umzugssperre nicht (ein anderer zieht zu lange um), zieht er nicht um und nimmt einen Ordner mit der Datenbank."""
        neben = os.path.join(self.ordner, "daten")
        self.schreiben(os.path.join(neben, DB), "stick")
        with unittest.mock.patch.object(desktop.msvcrt, "locking", side_effect=PermissionError(13, "gesperrt")):
            self.assertEqual(desktop.datenordner(), neben)
        self.assertEqual(self.lesen(os.path.join(neben, DB)), "stick")
        self.assertFalse(os.path.exists(self.profil))


# --- Sicherheit Welle 2 (16.12.2026, Fund 8) --------------------------------------------------------------------------------------

class W2DesktopEinmalToken(unittest.TestCase):
    """Fund 8: Das Fenster der Desktop-Fassung bekommt nie das Zugangsgeheimnis in der Befehlszeile, sondern einen Einmal-Token: Er gilt einmal
    und kurz, wird beim ersten Aufruf gegen das Cookie getauscht und verfällt."""

    def setUp(self):
        """Desktop-Dienst mit festem Zugangsgeheimnis in einem Wegwerf-Ordner."""
        t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(t.cleanup)
        self.geheim = "ab" * 32
        self.httpd, _ = server.erstellen(os.path.join(t.name, "daten"), 0, "127.0.0.1", "", self.geheim)
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        self.port = self.httpd.server_address[1]

    def get(self, pfad: str):
        """GET ohne Cookie -> (Status, Set-Cookie)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request("GET", pfad)
            r = c.getresponse()
            r.read()
            return r.status, r.getheader("Set-Cookie") or ""
        finally:
            c.close()

    def test_adresse_ohne_geheimnis_und_einmalig(self):
        import desktop
        adresse = desktop.adresse(self.port, self.geheim)
        self.assertNotIn(self.geheim, adresse)
        self.assertNotEqual(adresse, desktop.adresse(self.port, self.geheim))          # je Aufruf ein neuer
        pfad = "/" + adresse.split("/", 3)[3]
        s, keks = self.get(pfad)
        self.assertEqual((s, keks.split(";")[0]), (303, f"ho_zugang={self.geheim}"))
        self.assertEqual(self.get(pfad)[0], 403)                                         # schon eingelöst

    def test_abgelaufen_oder_gefaelscht(self):
        import desktop
        with mock.patch.object(einmal.time, "time", return_value=time.time() - einmal.EINMAL_DAUER - 5):
            alt = desktop.adresse(self.port, self.geheim)
        self.assertEqual(self.get("/" + alt.split("/", 3)[3])[0], 403)
        fremd = desktop.adresse(self.port, "cd" * 32)                                    # mit einem anderen Geheimnis erzeugt
        self.assertEqual(self.get("/" + fremd.split("/", 3)[3])[0], 403)


if __name__ == "__main__":
    unittest.main()
