# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Befund 3 (16.12.2026): Windows und Android holen Änderungen vom eigenen Server binnen etwa einer Minute. Die Automatik fragt dazu jede Minute
nur die Liste der Ablage (Namen und Summen) und synchronisiert nur, wenn sich eine Datei eines anderen Geräts geändert hat; sonst lädt sie nichts.
Wegwerf-Ordner, erfundene Zeiten (über den Jahreswechsel), Test-Passwort, gefälschtes Ziel ohne Netz."""
import hashlib
import os
import shutil
import sys
import tempfile
import threading
import unittest
from datetime import date, datetime, timedelta
from unittest import mock

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
import server  # noqa: E402
from daten import sicherung, sync  # noqa: E402
from daten.db import Db  # noqa: E402
from tests.speicherziel import TestZiel  # noqa: E402

PW = "Netzliste-Testpasswort-2034"
MIN = timedelta(minutes=1)
FREMD, ANDERS = sicherung.sync_name("a1b2c3d4e5f60718"), sicherung.sync_name("0f1e2d3c4b5a6978")


class Ziel:
    """Gefälschtes NetzZiel: nur die Summen der letzten Liste, keine Verbindung."""
    art = "server"

    def __init__(self, summen):
        """summen: Name -> SHA-256 wie aus der Liste der Ablage."""
        self.summen = dict(summen)


class ListeJedeMinute(unittest.TestCase):
    """server._lokale_automatik mit eingetragenem eigenem Server: geänderte fremde Summe -> sofort Sync, gleiche Summe -> kein Sync (kein Download)."""

    T = datetime(2034, 12, 31, 23, 58)

    def setUp(self):
        """Datenbank und Gerät mit Passwort und eingeschalteter Automatik im Temp-Ordner."""
        self._runden, sicherung.RUNDEN = sicherung.RUNDEN, sicherung.RUNDEN_MIN
        self.t = tempfile.mkdtemp()
        self.db = Db(os.path.join(self.t, "zeiterfassung.db"))
        sicherung.passwort_setzen(self.t, PW)
        sicherung.geraet_aendern(self.t, abgleich_auto=True)
        self.eigene = sicherung.sync_name(sicherung.geraet_lesen(self.t)["geraet"])

    def tearDown(self):
        """Stellt die Schlüsselrunden wieder her und räumt den Temp-Ordner weg."""
        sicherung.RUNDEN = self._runden
        shutil.rmtree(self.t, ignore_errors=True)

    def laufen(self, listen):
        """Ein Durchgang je Minute ab T, je Durchgang die Liste aus listen (None: Server nicht erreichbar). -> Minuten, in denen synchronisiert wurde."""
        zeiten = iter([self.T + m * MIN for m in range(len(listen))])
        ziele = iter(listen)
        halt, gelaufen, jetzt = threading.Event(), [], [self.T]
        self.gefragt = []                                                            # je Aufruf von netz_ziel (eine Anfrage an den Server)

        class Uhr(datetime):
            """Die vorgegebenen Durchgänge, dann halt."""
            @classmethod
            def now(cls, tz=None):
                """Nächste Minute; sind alle verbraucht, hält die Schleife an."""
                try:
                    jetzt[0] = next(zeiten)
                except StopIteration:
                    halt.set()
                return jetzt[0]

        def synchronisieren(db, daten, ziel, jetzt=None):
            """Merkt die Minute des Laufs; ein ruhiger Lauf ohne Übernahme."""
            gelaufen.append(int((jetzt - self.T) / MIN))
            return {"ok": True, sync.STAND: db.gen}
        with mock.patch.dict(os.environ, HO_PLATTFORM="desktop"), mock.patch.object(server, "datetime", Uhr), \
                mock.patch.object(server, "netz_ziel", side_effect=lambda d: self.gefragt.append(d) or (lambda l: None if l is None else Ziel(l))(next(ziele))), \
                mock.patch.object(server, "github_ziel", return_value=None), mock.patch.object(sync, "synchronisieren", side_effect=synchronisieren), \
                mock.patch.object(server, "_update_pruefen"), mock.patch.object(server.anschluesse, "freigabe_angleichen"):
            server._lokale_automatik(self.db, self.t, halt, abstand=0, ziel_holen=lambda: None)
        return gelaufen

    def test_geaenderte_fremde_summe_synchronisiert_sofort(self):
        a, b = {FREMD: "a" * 64}, {FREMD: "b" * 64}
        self.assertEqual(self.laufen([a, a, b, b, b]), [0, 2])                       # über Mitternacht und Jahreswechsel

    def test_gleiche_summen_laden_nichts(self):
        a = {FREMD: "a" * 64, ANDERS: "c" * 64}
        self.assertEqual(self.laufen([a] * 6), [0])

    def test_neues_geraet_in_der_liste_synchronisiert(self):
        self.assertEqual(self.laufen([{FREMD: "a" * 64}, {FREMD: "a" * 64}, {FREMD: "a" * 64, ANDERS: "c" * 64}]), [0, 2])

    def test_eigene_datei_zaehlt_nicht(self):
        listen = [{FREMD: "a" * 64, self.eigene: e * 64} for e in "deff"]
        self.assertEqual(self.laufen(listen), [0])

    def test_server_weg_nur_staffel_keine_anfrage_jede_minute(self):
        self.assertEqual(self.laufen([None] * 8), [])
        self.assertEqual(len(self.gefragt), 3)                                       # Minute 0, 1, 6 (sync.WIEDERHOLEN_NACH), nicht jede Minute

    def test_server_weg_nach_erfolg_staffel_statt_jede_minute(self):
        a = {FREMD: "a" * 64}
        self.assertEqual(self.laufen([a, a] + [None] * 6), [0])
        self.assertEqual(len(self.gefragt), 4)                                       # Minute 0, 1, 2 (weg), 3 (Staffel 1 min); die nächste erst in Minute 8

    def test_ohne_automatik_kein_sync(self):
        sicherung.geraet_aendern(self.t, abgleich_auto=False)
        self.assertEqual(self.laufen([{FREMD: e * 64} for e in "abc"]), [])

    def test_ruhiger_lauf_ohne_protokollzeile(self):
        a, b = {FREMD: "a" * 64}, {FREMD: "b" * 64}
        with mock.patch("builtins.print") as ausgabe:
            self.laufen([a, b])
        self.assertFalse([z for z in ausgabe.call_args_list if "Sync netz" in str(z)])



class Ablage(TestZiel):
    """Gemeinsame Ablage wie der eigene Server: Liste mit SHA-256 je Datei (wie NetzZiel.summen), ohne Netz und ohne Nachweis."""
    art, merk, summe_vergleichen = "server", "netz:", True

    @property
    def summen(self):
        """Name -> SHA-256 der Datei, wie die Liste der Ablage sie nennt."""
        return {n: hashlib.sha256(d).hexdigest() for n, d in self.dateien.items()}

    def kennung(self, name):
        """Prüfsumme laut Liste oder None."""
        return self.summen.get(name)

    @staticmethod
    def kennung_von(daten):
        """Prüfsumme wie in der Liste."""
        return hashlib.sha256(daten).hexdigest()


class ZweiGeraeteKommenZurRuhe(unittest.TestCase):
    """Echtes Synchronisieren zweier Geräte über eine Ablage: Eine Änderung erreicht das andere Gerät binnen einer Minute, danach wecken
    sich die Geräte nicht gegenseitig (kein Ablegen, kein Lauf mehr), sonst stünde jede Minute eine Zeile im Protokoll."""

    T = datetime(2036, 2, 28, 23, 58)                                                # Schaltjahr, über Mitternacht

    def setUp(self):
        """Zwei Geräte mit demselben Passwort und eingeschalteter Automatik, eine gemeinsame Ablage."""
        self._runden, sicherung.RUNDEN = sicherung.RUNDEN, sicherung.RUNDEN_MIN
        self.ablage, self.geraete = Ablage(), []
        for _ in range(2):
            t = tempfile.mkdtemp()
            self.addCleanup(shutil.rmtree, t, True)
            sicherung.passwort_setzen(t, PW)
            sicherung.geraet_aendern(t, abgleich_auto=True)
            self.geraete.append([Db(os.path.join(t, "zeiterfassung.db"), sicherung.geraet_lesen(t)["geraet"]), t, (-1, None), None])
        for _ in range(2):                                                           # einmal mit Passwort: jedes Gerät kennt das Salz des anderen
            for db, t, *_ in self.geraete:
                sync.synchronisieren(db, t, self.ablage, PW)

    def tearDown(self):
        """Stellt die Schlüsselrunden wieder her."""
        sicherung.RUNDEN = self._runden

    def test_aenderung_binnen_einer_minute_dann_ruhe(self):
        laeufe, echt = [], sync.synchronisieren

        def zaehlen(db, daten, ziel, jetzt=None):
            """Echtes Synchronisieren; merkt Minute, Gerät und ob die eigene Datei hinausging."""
            r = echt(db, daten, ziel, jetzt=jetzt)
            laeufe.append((int((jetzt - self.T) / MIN), daten, bool(r.get(sync.ABGELEGT))))
            return r
        with mock.patch.dict(os.environ, HO_PLATTFORM="desktop"), mock.patch.object(sync, "synchronisieren", side_effect=zaehlen), \
                mock.patch.object(server, "netz_ziel", side_effect=lambda d: self.ablage):
            for m in range(20):
                if m == 3:
                    self.geraete[1][0].tag_setzen(date(2036, 2, 29), 480, 0, "", "")
                for g in self.geraete:
                    g[2], g[3] = server._sync_netz(g[0], g[1], self.T + m * MIN, g[2], g[3])
        a = self.geraete[0]
        self.assertIn(("tag", "2036-02-29"), a[0].saetze())                         # B speichert in Minute 3, A hat es in Minute 4
        self.assertLessEqual(min(m for m, d, _ in laeufe if d == a[1] and m >= 3), 4)
        self.assertEqual([x for x in laeufe if 8 <= x[0] < 14], [])                  # danach Ruhe bis zum Takt (AUTOMATIK_ABSTAND, 10 Minuten nach Minute 4)
        self.assertEqual([x for x in laeufe if x[0] >= 8 and x[2]], [])              # und kein Ablegen mehr


if __name__ == "__main__":
    unittest.main()
