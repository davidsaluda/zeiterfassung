# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging 29.11.2026, Bereich Sync: Merkwert der eigenen Datei je Ziel (Cloud-Ordner und eigene Ablage) und Abmelden
nach „Modul aus“ nur, wenn der letzte Sync dieses Aufrufs wirklich hinausging. Wegwerf-Ordner, erfundene Tage, Test-Passwort."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import date

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from daten import sicherung, sync  # noqa: E402
from routen.routen_sync import SyncRouten  # noqa: E402
from routen.ziele import eigene_ablage  # noqa: E402
from webtext import block, lesen  # noqa: E402
from tests import testhilfen

PW = "Testpasswort-2033"
TAG = date(2033, 5, 2)


class Geraete(unittest.TestCase):
    """Gemeinsamer Aufbau: Wegwerf-Ordner, schnelle Schlüsselableitung."""

    def setUp(self):
        """Senkt die Schlüssel-Runden und legt einen Temp-Ordner mit Pfad für die Wolke an."""
        self._runden = sicherung.RUNDEN
        sicherung.RUNDEN = sicherung.RUNDEN_MIN
        self.t = tempfile.mkdtemp()
        self.wolke = os.path.join(self.t, "wolke")

    def tearDown(self):
        """Stellt die Schlüssel-Runden wieder her und entfernt den Temp-Ordner."""
        sicherung.RUNDEN = self._runden
        shutil.rmtree(self.t, ignore_errors=True)

    def geraet(self, name: str):
        """Ein Gerät mit eigenem Datenordner und Passwort: (Datenbank, Ordner)."""
        return testhilfen.geraet_anlegen(self.t, name, PW, "z.db")

    def wolke_ziel(self):
        """Der gemeinsame Cloud-Ordner."""
        return sicherung.OrdnerZiel(self.wolke, "drive")


class MerkwertJeZiel(Geraete):
    """Fund 1: Ein Gerät mit Cloud-Ordner und Freigabe legt seine Datei in jedem Ziel ab, wenn sie sich dort unterscheidet."""

    def setUp(self):
        """Legt drei Geräte und die eigene Ablage von Gerät a an."""
        super().setUp()
        (self.a, self.oa), (self.b, self.ob), (self.c, self.oc) = self.geraet("a"), self.geraet("b"), self.geraet("c")
        self.ablage_ordner = eigene_ablage(self.oa).ordner

    def a_jetzt(self):
        """„Jetzt synchronisieren“ auf A in der Reihenfolge von _sync_ziele: Ordner, dann eigene Ablage."""
        return [sync.synchronisieren(self.a, self.oa, self.wolke_ziel(), PW), sync.synchronisieren(self.a, self.oa, eigene_ablage(self.oa), PW)]

    def b_ablage(self):
        """B liest und schreibt in der Ablage von A (dort ohne Vorsilbe, wie ein Gerät am Server)."""
        return sicherung.OrdnerZiel(self.ablage_ordner, "lokal")

    def einrichten(self):
        """Zwei Runden, damit alle drei Geräte sich kennen."""
        for _ in range(2):
            self.a_jetzt()
            sync.synchronisieren(self.b, self.ob, self.b_ablage(), PW)
            sync.synchronisieren(self.c, self.oc, self.wolke_ziel(), PW)

    def test_eigene_aenderung_erreicht_beide_ziele(self):
        self.einrichten()
        self.a.tag_setzen(TAG, 60, 0, "", "")
        self.a_jetzt()
        sync.synchronisieren(self.b, self.ob, self.b_ablage(), PW)
        sync.synchronisieren(self.c, self.oc, self.wolke_ziel(), PW)
        self.assertIn(("tag", TAG.isoformat()), self.b.saetze())
        self.assertIn(("tag", TAG.isoformat()), self.c.saetze())

    def test_fremder_tag_aus_der_ablage_geht_in_die_wolke(self):
        self.einrichten()
        self.b.tag_setzen(TAG, 480, 0, "", "")
        sync.synchronisieren(self.b, self.ob, self.b_ablage(), PW)
        self.a_jetzt()                                   # A holt den Tag über die Ablage
        self.a_jetzt()                                   # das zweite „Jetzt“ bringt ihn in die Wolke
        sync.synchronisieren(self.c, self.oc, self.wolke_ziel(), PW)
        self.assertIn(("tag", TAG.isoformat()), self.c.saetze())

    def test_alter_gemeinsamer_merkwert_wird_ohne_fehler_umgestellt(self):
        """Altstand: abgleich_inhalt passt zum jetzigen Stand, die eigene Datei in der Ablage ist aber alt. Ein „Jetzt“ legt in beiden Zielen ab."""
        self.einrichten()
        self.a.tag_setzen(TAG, 60, 0, "", "")
        sync.synchronisieren(self.a, self.oa, self.wolke_ziel(), PW)           # nur die Wolke hat den neuen Stand
        g = sicherung.geraet_lesen(self.oa)
        eigene = sicherung.sync_name(g["geraet"])
        abdruck = g["abgleich_gelesen"].get(eigene) or g.get("abgleich_inhalt", "")
        alt = {k: v for k, v in g["abgleich_gelesen"].items() if not k.endswith(eigene)}
        sicherung.geraet_aendern(self.oa, **{"abgleich_inhalt": abdruck, "abgleich_gelesen": alt})   # wie eine Gerätedatei vor dem 29.11.2026
        erg = self.a_jetzt()
        self.assertTrue(all(e["ok"] for e in erg), erg)
        sync.synchronisieren(self.b, self.ob, self.b_ablage(), PW)
        self.assertIn(("tag", TAG.isoformat()), self.b.saetze())

    def test_unveraenderter_stand_wird_nicht_erneut_abgelegt(self):
        self.einrichten()
        pfade = [os.path.join(z, sicherung.sync_name(sicherung.geraet_lesen(self.oa)["geraet"])) for z in (self.wolke, self.ablage_ordner)]
        vorher = [os.path.getmtime(p) for p in pfade]
        os.utime(pfade[0], (1, 1)), os.utime(pfade[1], (1, 1))
        self.a_jetzt()
        self.assertEqual([os.path.getmtime(p) for p in pfade], [1, 1], vorher)

    def test_modul_aus_meldet_in_beiden_zielen_ab(self):
        self.einrichten()
        sync.modul_setzen(self.oa, True)
        self.a_jetzt()
        for z in (self.wolke, self.ablage_ordner):
            g = sicherung.geraet_lesen(self.oa)
            roh = open(os.path.join(z, sicherung.sync_name(g["geraet"])), "rb").read()
            _, inhalt = sicherung.auspacken(roh, schluessel=bytes.fromhex(g["schluessel"]))
            self.assertTrue(json.loads(inhalt).get("abgemeldet"), z)


class Zurueckkehren(Geraete):
    """Fund 2: „Zurückkehren in die App“ und „Jetzt“ melden nach „Modul aus“ nur ab, wenn die Abmeldung an jedem eingerichteten Ziel ankam."""

    def setUp(self):
        """Legt ein Gerät an, synchronisiert einmal mit der Wolke und schaltet das Modul Sync ein."""
        super().setUp()
        self.db, self.o = self.geraet("a")
        self.assertTrue(sync.synchronisieren(self.db, self.o, self.wolke_ziel())["ok"])
        sync.modul_setzen(self.o, True)
        self.assertTrue(sync.letzter_offen(self.o))

    def routen(self, ziele: list):
        """Die Routen mit festen Zielen (statt Ordner, Freigabe, Server, GitHub aus der Gerätedatei)."""
        o, db = self.o, self.db

        class Feste(SyncRouten):
            """Sync-Routen mit fest vorgegebenen Zielen."""
            daten_ordner = o

            def _sync_ziele(self, pruefen=False, warten=None, melden=False):
                """Liefert die fest vorgegebenen Ziele."""
                return ziele

            def _ziel(self):
                """Der Ordner unter den Zielen (ohne eigene Merkliste), sonst None."""
                return next((z for z in ziele if not getattr(z, "merk", "")), None)
        Feste.db = db
        return Feste()

    def test_ohne_erreichbares_ziel_bleibt_der_letzte_sync_offen(self):
        self.routen([])._sync_jetzt(self.o, {"automatik": True})
        self.assertTrue(sync.letzter_offen(self.o))
        self.assertFalse(sicherung.geraet_lesen(self.o)["abgleich_abgemeldet"])

    def test_ein_frueheres_ziel_mit_fehler_haelt_das_abmelden_auf(self):
        kaputt = sicherung.OrdnerZiel(os.path.join(self.t, "kaputt"), "drive")
        os.makedirs(kaputt.ordner)
        with open(os.path.join(kaputt.ordner, "abgleich-0123456789abcdef.zsich"), "wb") as f:
            f.write(b"keine Sync-Datei")                 # ungültige fremde Datei: ok=False ohne Ausnahme
        kaputt.merk = "netz:"                              # als eigener Server: eigenes Ziel neben dem Ordner (Sync-Fund 8: Abmelden je Ziel)
        sicherung.geraet_aendern(self.o, **{"ablage_adresse": "https://server.example"})
        self.routen([kaputt, self.wolke_ziel()])._sync_jetzt(self.o, {"automatik": True})
        self.assertTrue(sync.letzter_offen(self.o))

    def test_alle_ziele_ok_melden_ab(self):
        self.routen([self.wolke_ziel()])._sync_jetzt(self.o, {"automatik": True})
        self.assertFalse(sync.letzter_offen(self.o))
        self.assertTrue(sicherung.geraet_lesen(self.o)["abgleich_abgemeldet"])


MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")


def letzter_sync(github, netz, keine_ablage=False) -> list:
    """Ruft letzterSync (grundlage.js, Web-App ohne Server) in Node auf; githubSync und netzSync liefern github und netz.
    Rückgabe: die Pfade der api-Aufrufe."""
    js = lesen("grundlage.js")
    prog = "\n".join([f"const PLATTFORM = 'browser', EIGEN = true; let KEINE_ABLAGE = {json.dumps(keine_ablage)}; const AUFRUFE = [];",
                      f"async function githubSync() {{ return {json.dumps(github)}; }}",
                      f"async function netzSync() {{ return {json.dumps(netz)}; }}",
                      "async function api(m, p) { AUFRUFE.push(p); return p === '/abgleich' ? {passwort: true} : {}; }",   # Passwort festgelegt
                      "let LETZTER_OFFEN = false;", *[z for z in js.splitlines() if z.startswith("const syncOk")], block(js, "async function letzterSync("),
                      "(async () => { await letzterSync(); console.log(JSON.stringify(AUFRUFE)); })();"])
    lauf = subprocess.run(["node", "-e", prog], capture_output=True, text=True, encoding="utf-8")
    if lauf.returncode:
        raise AssertionError(lauf.stderr)
    return json.loads(lauf.stdout)


@MIT_NODE
class LetzterSyncWebApp(unittest.TestCase):
    """Dasselbe Muster in der Web-App ohne Server: abmelden nur, wenn GitHub und die Ablage nicht scheiterten."""

    def test_github_gescheitert_meldet_nicht_ab(self):
        self.assertNotIn("/abgleich/abmelden", letzter_sync(False, {"letzter": {"ok": True}}))

    def test_ablage_gescheitert_meldet_nicht_ab(self):
        self.assertNotIn("/abgleich/abmelden", letzter_sync(None, None))

    def test_ablage_weist_ab_meldet_nicht_ab(self):
        self.assertNotIn("/abgleich/abmelden", letzter_sync(None, {"letzter": {"ok": False}}))

    def test_alles_durch_meldet_ab(self):
        self.assertIn("/abgleich/abmelden", letzter_sync(True, {"letzter": {"ok": True}}))

    def test_ohne_ablage_und_github_nur_dateien_meldet_ab(self):
        self.assertIn("/abgleich/abmelden", letzter_sync(None, None, keine_ablage=True))


if __name__ == "__main__":
    unittest.main()
