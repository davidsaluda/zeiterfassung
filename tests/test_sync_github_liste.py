# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Sync über GitHub dauert (20.12.2026): Windows, Android und Server (Docker) sahen eine Änderung eines anderen Geräts im GitHub-Repo erst nach
sync.AUTOMATIK_ABSTAND (15 Minuten); erst danach legte das Gerät seinen Stand ab, und das andere Gerät sah ihn wieder erst nach seinem Takt.
Wie beim eigenen Server (Befund 3, test_sync_netz_liste) fragt die Automatik jetzt jede Minute nur die Liste des Repos (mit ETag) und synchronisiert
sofort, wenn sich die Kennung einer Datei eines anderen Geräts geändert hat; sonst lädt sie nichts.
Wegwerf-Ordner, erfundene Zeiten (über den Jahreswechsel und den Schalttag), Test-Passwort, Repo im Arbeitsspeicher ohne Netz."""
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

PW = "GitHubliste-Testpasswort-2034"
MIN = timedelta(minutes=1)
FREMD, ANDERS = sicherung.sync_name("a1b2c3d4e5f60718"), sicherung.sync_name("0f1e2d3c4b5a6978")


class Ziel:
    """Gefälschtes GitHubZiel: nur die Kennungen der letzten Liste, keine Verbindung."""
    art = "github"

    def __init__(self, kennungen):
        """kennungen: Name -> Blob-sha wie aus der Liste des Repos."""
        self._k = dict(kennungen)

    def kennungen(self):
        """Name -> Kennung laut letzter Liste."""
        return dict(self._k)


class ListeJedeMinute(unittest.TestCase):
    """server._lokale_automatik mit verbundenem GitHub-Repo: geänderte fremde Kennung -> sofort Sync, gleiche Kennung -> kein Sync."""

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
        """Ein Durchgang je Minute ab T, je Durchgang die Liste aus listen (None: GitHub nicht erreichbar). -> Minuten, in denen synchronisiert wurde."""
        zeiten = iter([self.T + m * MIN for m in range(len(listen))])
        ziele = iter(listen)
        halt, gelaufen, jetzt = threading.Event(), [], [self.T]
        self.gefragt = []                                                            # je Aufruf von github_ziel (eine Anfrage an GitHub)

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

        def github_ziel(daten, pruefen=False):
            """Nächste Liste (None: nicht erreichbar) und merkt die Anfrage."""
            self.gefragt.append(daten)
            liste = next(ziele)
            return None if liste is None else Ziel(liste)
        with mock.patch.dict(os.environ, HO_PLATTFORM="desktop"), mock.patch.object(server, "datetime", Uhr), \
                mock.patch.object(server, "github_ziel", side_effect=github_ziel), mock.patch.object(server, "netz_ziel", return_value=None), \
                mock.patch.object(sync, "synchronisieren", side_effect=synchronisieren), \
                mock.patch.object(server, "_update_pruefen"), mock.patch.object(server.anschluesse, "freigabe_angleichen"):
            server._lokale_automatik(self.db, self.t, halt, abstand=0, ziel_holen=lambda: None)
        return gelaufen

    def test_geaenderte_fremde_kennung_synchronisiert_sofort(self):
        a, b = {FREMD: "a" * 40}, {FREMD: "b" * 40}
        self.assertEqual(self.laufen([a, a, b, b, b]), [0, 2])                       # über Mitternacht und Jahreswechsel; vorher erst in Minute 15

    def test_gleiche_kennungen_laden_nichts(self):
        a = {FREMD: "a" * 40, ANDERS: "c" * 40}
        self.assertEqual(self.laufen([a] * 6), [0])

    def test_neues_geraet_im_repo_synchronisiert(self):
        self.assertEqual(self.laufen([{FREMD: "a" * 40}, {FREMD: "a" * 40}, {FREMD: "a" * 40, ANDERS: "c" * 40}]), [0, 2])

    def test_eigene_datei_zaehlt_nicht(self):
        listen = [{FREMD: "a" * 40, self.eigene: e * 40} for e in "deff"]
        self.assertEqual(self.laufen(listen), [0])

    def test_github_weg_nur_staffel_keine_anfrage_jede_minute(self):
        self.assertEqual(self.laufen([None] * 8), [])
        self.assertEqual(len(self.gefragt), 3)                                       # Minute 0, 1, 6 (sync.WIEDERHOLEN_NACH), nicht jede Minute

    def test_nach_fehler_mit_eingreifen_nur_im_takt(self):
        sicherung.geraet_aendern(self.t, sync_ziele={"github": {"ziel": "github", "zeit": "2034-12-31T23:50:00", "ok": False, "wiederholen": False}})
        a, b = {FREMD: "a" * 40}, {FREMD: "b" * 40}
        self.assertEqual(self.laufen([a, a, b, b]), [0])                             # kein Sync jede Minute gegen ein abgelehntes Token

    def test_kaputter_eintrag_in_geraet_json_haelt_nicht_an(self):
        sicherung.geraet_aendern(self.t, sync_ziele={"github": "kaputt"})
        a, b = {FREMD: "a" * 40}, {FREMD: "b" * 40}
        self.assertEqual(self.laufen([a, a, b, b]), [0, 2])

    def test_ohne_automatik_keine_anfrage(self):
        sicherung.geraet_aendern(self.t, abgleich_auto=False)
        self.assertEqual(self.laufen([{FREMD: e * 40} for e in "abc"]), [])
        self.assertEqual(self.gefragt, [])                                           # GitHub wird gar nicht gefragt


class Repo(TestZiel):
    """Repo wie bei GitHub im Arbeitsspeicher: Liste mit Blob-sha je Datei (wie GitHubZiel.kennungen), eigene Merkliste, ohne Netz."""
    art, merk, eigener_stand = "github", "github:", True

    def kennungen(self):
        """Name -> Blob-sha der Datei, wie die Liste des Repos sie nennt."""
        return {n: sicherung.GitHubZiel.kennung_von(d) for n, d in self.dateien.items()}

    def kennung(self, name):
        """Blob-sha laut Liste oder None."""
        return self.kennungen().get(name)

    kennung_von = staticmethod(sicherung.GitHubZiel.kennung_von)


class ZweiGeraeteKommenZurRuhe(unittest.TestCase):
    """Echtes Synchronisieren zweier Geräte über ein Repo: Eine Änderung erreicht das andere Gerät binnen einer Minute, dessen danach
    abgelegter Stand das erste binnen einer weiteren; danach wecken sich die Geräte nicht gegenseitig (kein Ablegen, kein Lauf mehr)."""

    T = datetime(2036, 2, 28, 23, 58)                                                # Schaltjahr, über Mitternacht

    def setUp(self):
        """Zwei Geräte mit demselben Passwort und eingeschalteter Automatik, ein gemeinsames Repo."""
        self._runden, sicherung.RUNDEN = sicherung.RUNDEN, sicherung.RUNDEN_MIN
        self.repo, self.geraete = Repo("github"), []
        for _ in range(2):
            t = tempfile.mkdtemp()
            self.addCleanup(shutil.rmtree, t, True)
            sicherung.passwort_setzen(t, PW)
            sicherung.geraet_aendern(t, abgleich_auto=True)
            self.geraete.append([Db(os.path.join(t, "zeiterfassung.db"), sicherung.geraet_lesen(t)["geraet"]), t, (-1, None), None])
        for _ in range(2):                                                           # einmal mit Passwort: jedes Gerät kennt das Salz des anderen
            for db, t, *_ in self.geraete:
                sync.synchronisieren(db, t, self.repo, PW)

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
                mock.patch.object(server, "github_ziel", side_effect=lambda d, pruefen=False: self.repo):
            for m in range(20):
                if m == 3:
                    self.geraete[1][0].tag_setzen(date(2036, 2, 29), 480, 0, "", "")
                for g in self.geraete:
                    g[2], g[3] = server._sync_github(g[0], g[1], self.T + m * MIN, g[2], g[3])
        a, b = self.geraete
        self.assertIn(("tag", "2036-02-29"), a[0].saetze())                         # B speichert in Minute 3, A hat es in Minute 4 (vorher 15 später)
        self.assertLessEqual(min(m for m, d, _ in laeufe if d == a[1] and m >= 3), 4)
        self.assertEqual([x for x in laeufe if 8 <= x[0] < 14], [])                  # danach Ruhe bis zum Takt (AUTOMATIK_ABSTAND, 10 Minuten nach Minute 4)
        self.assertEqual([x for x in laeufe if x[0] >= 8 and x[2]], [])              # und kein Ablegen mehr


if __name__ == "__main__":
    unittest.main()
