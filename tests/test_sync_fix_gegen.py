# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zum Debugging 29.11.2026, Bereich Sync (Team-Zweig syncfix): unabhängig vom Team geschrieben, nur Tests.
Merkwert der eigenen Datei je Ziel (Cloud-Ordner und eigene Ablage) in beiden Richtungen, Umstellung alter Gerätedateien,
Passwortwechsel, abgewiesene Ablage, Abmelden nur nach gelungenem letzten Sync (Python-Kern und Web-App ohne Server).
Grenzfälle: Schaltjahr, Jahreswechsel, 0 Minuten mit Uhrzeit, Tag bis Mitternacht. Wegwerf-Ordner, erfundene Tage, Test-Passwort.
Der Dateiname nennt das alte Wort nicht (tests/test_namen.py)."""
import http.client
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from datetime import date

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
import test_sicherheit as ts  # noqa: E402  (nur die Grundlage MitDienstK2; als Modul eingebunden, damit ihre Tests nicht doppelt laufen)
from daten import sicherung, sync  # noqa: E402
from daten.db import Db  # noqa: E402
from routen import kopplung  # noqa: E402
from routen.ziele import eigene_ablage  # noqa: E402
from webtext import block, lesen  # noqa: E402
from tests.speicherziel import TestZiel  # noqa: E402
from tests import testhilfen

PW = "Gegen-Testpasswort-2034"
SCHALTTAG = date(2032, 2, 29)
SILVESTER = date(2032, 12, 31)
NEUJAHR = date(2033, 1, 1)
TAG = date(2033, 5, 2)


def hat_tag(db, tag: date) -> bool:
    """Liegt der Tag (nicht gelöscht) in der Datenbank?"""
    return ("tag", tag.isoformat()) in db.saetze()


class DreiGeraete(unittest.TestCase):
    """A hat Cloud-Ordner und eigene Ablage (Freigabe), B nutzt nur die Ablage von A, C nur den Cloud-Ordner."""

    def setUp(self):
        """Setzt schnelle Schlüsselrunden und legt die Geräte a, b und c mit Cloud-Ordner und der eigenen Ablage von a an."""
        self._runden = sicherung.RUNDEN
        sicherung.RUNDEN = sicherung.RUNDEN_MIN
        self.t = tempfile.mkdtemp()
        self.wolke = os.path.join(self.t, "wolke")
        (self.a, self.oa), (self.b, self.ob), (self.c, self.oc) = self.geraet("a"), self.geraet("b"), self.geraet("c")
        self.ablage_ordner = eigene_ablage(self.oa).ordner
        for _ in range(2):                                   # zwei Runden: alle drei kennen sich
            self.a_jetzt()
            self.b_lauf()
            self.c_lauf()

    def tearDown(self):
        """Stellt die Schlüsselrunden wieder her und räumt den Temp-Ordner weg."""
        sicherung.RUNDEN = self._runden
        shutil.rmtree(self.t, ignore_errors=True)

    def geraet(self, name: str):
        """Ein Gerät mit eigenem Datenordner und Passwort: (Datenbank, Ordner)."""
        return testhilfen.geraet_anlegen(self.t, name, PW, "z.db")

    def wolke_ziel(self):
        """Der gemeinsame Cloud-Ordner."""
        return sicherung.OrdnerZiel(self.wolke, "drive")

    def a_wolke(self):
        """A nur mit dem Cloud-Ordner."""
        return sync.synchronisieren(self.a, self.oa, self.wolke_ziel(), PW)

    def a_ablage(self):
        """A nur mit der eigenen Ablage."""
        return sync.synchronisieren(self.a, self.oa, eigene_ablage(self.oa), PW)

    def a_jetzt(self):
        """„Jetzt synchronisieren“ auf A: Ordner, dann eigene Ablage (Reihenfolge von _sync_ziele)."""
        return [self.a_wolke(), self.a_ablage()]

    def b_lauf(self):
        """B in der Ablage von A (dort ohne Vorsilbe)."""
        return sync.synchronisieren(self.b, self.ob, sicherung.OrdnerZiel(self.ablage_ordner, "lokal"), PW)

    def c_lauf(self):
        """C im Cloud-Ordner."""
        return sync.synchronisieren(self.c, self.oc, self.wolke_ziel(), PW)

    def eigene_pfade(self):
        """Pfade der eigenen Datei von A in Wolke und Ablage."""
        name = sicherung.sync_name(sicherung.geraet_lesen(self.oa)["geraet"])
        return [os.path.join(self.wolke, name), os.path.join(self.ablage_ordner, name)]


class MerkwertJeZielGegen(DreiGeraete):
    """Fund 1: Der Merkwert eines Ziels entscheidet nie über das andere."""

    def test_tag_aus_der_wolke_erreicht_die_ablage_beim_selben_jetzt(self):
        """Umgekehrte Richtung zum Nachweis: C bringt den Schalttag, A holt ihn im Ordner und legt ihn gleich danach in die Ablage."""
        self.c.tag_setzen(SCHALTTAG, 480, 0, "", "")
        self.c_lauf()
        self.a_jetzt()
        self.b_lauf()
        self.assertTrue(hat_tag(self.b, SCHALTTAG))

    def test_nur_ablage_gelaufen_dann_jetzt_bringt_den_stand_in_die_wolke(self):
        """A ändert, synchronisiert erst nur mit der Ablage; das nächste „Jetzt“ muss den Ordner trotzdem beschreiben."""
        self.a.tag_setzen(SILVESTER, 300, 0, "", "")
        self.a.tag_setzen(NEUJAHR, 0, 0, "", "", kommen=21 * 60, gehen=22 * 60)    # 0 Minuten mit Uhrzeit (alles Kappzeit)
        self.assertTrue(self.a_ablage()["ok"])
        self.a_jetzt()
        self.c_lauf()
        self.assertTrue(hat_tag(self.c, SILVESTER))
        self.assertTrue(hat_tag(self.c, NEUJAHR))

    def test_nur_wolke_gelaufen_dann_jetzt_bringt_den_stand_in_die_ablage(self):
        self.a.tag_setzen(TAG, 120, 120, "", "", kommen=22 * 60, gehen=24 * 60)    # Tag bis Mitternacht
        self.assertTrue(self.a_wolke()["ok"])
        self.a_jetzt()
        self.b_lauf()
        self.assertTrue(hat_tag(self.b, TAG))

    def test_beide_ziele_haben_eigene_merkwerte(self):
        """Nach einem „Jetzt“ steht für die eigene Datei in jedem Ziel ein eigener Eintrag mit demselben Stand."""
        g = sicherung.geraet_lesen(self.oa)
        eigene = sicherung.sync_name(g["geraet"])
        eintraege = {k: v for k, v in g["abgleich_gelesen"].items() if k.endswith(eigene)}
        self.assertEqual(len(eintraege), 2, eintraege)
        self.assertEqual(len(set(eintraege.values())), 1, eintraege)

    def test_zweites_jetzt_ohne_aenderung_schreibt_keines_der_ziele(self):
        for p in self.eigene_pfade():
            os.utime(p, (1, 1))
        self.assertTrue(all(e["ok"] for e in self.a_jetzt()))
        self.assertEqual([os.path.getmtime(p) for p in self.eigene_pfade()], [1, 1])

    def test_geloeschte_eigene_datei_in_einem_ziel_wird_neu_abgelegt(self):
        wolke_datei, ablage_datei = self.eigene_pfade()
        os.remove(ablage_datei)
        os.utime(wolke_datei, (1, 1))
        self.a_jetzt()
        self.assertTrue(os.path.exists(ablage_datei))
        self.assertEqual(os.path.getmtime(wolke_datei), 1)


class UmstellungAlterGeraetedatei(DreiGeraete):
    """Altstand: Gerätedateien vor dem 29.11.2026 kennen nur das gemeinsame abgleich_inhalt."""

    def _alt_schreiben(self, ohne_merkliste: bool):
        """Schreibt die Gerätedatei von A wie früher: Merkliste ohne eigene Einträge (oder ganz ohne Feld), abgleich_inhalt = jetziger Stand."""
        pfad = os.path.join(self.oa, sicherung.GERAET_DATEI)
        with open(pfad, encoding="utf-8") as f:
            g = json.load(f)
        eigene = sicherung.sync_name(g["geraet"])
        stand = next(v for k, v in g["abgleich_gelesen"].items() if k.endswith(eigene))
        g["abgleich_inhalt"] = stand
        if ohne_merkliste:
            del g["abgleich_gelesen"]
        else:
            g["abgleich_gelesen"] = {k: v for k, v in g["abgleich_gelesen"].items() if not k.endswith(eigene)}
        with open(pfad, "w", encoding="utf-8") as f:
            json.dump(g, f)

    def test_ganz_ohne_merkliste_laeuft_der_sync_ohne_fehler(self):
        self._alt_schreiben(ohne_merkliste=True)
        erg = self.a_jetzt()
        self.assertTrue(all(e["ok"] for e in erg), erg)

    def test_alter_stand_legt_einmal_in_beiden_zielen_neu_ab(self):
        self._alt_schreiben(ohne_merkliste=False)
        for p in self.eigene_pfade():
            os.utime(p, (1, 1))
        self.a_jetzt()
        self.assertTrue(all(os.path.getmtime(p) > 1 for p in self.eigene_pfade()))

    def test_nach_der_umstellung_kommt_ein_neuer_tag_in_beiden_zielen_an(self):
        self._alt_schreiben(ohne_merkliste=False)
        self.a.tag_setzen(SCHALTTAG, 240, 240, "", "")
        self.a_jetzt()
        self.b_lauf()
        self.c_lauf()
        self.assertTrue(hat_tag(self.b, SCHALTTAG))
        self.assertTrue(hat_tag(self.c, SCHALTTAG))


class PasswortwechselUndAbweisung(DreiGeraete):
    """Neues Passwort und eine abgewiesene Ablage lassen die eigene Datei im betroffenen Ziel als veraltet gelten."""

    def test_passwortwechsel_vergisst_die_eigene_datei_in_jedem_ziel(self):
        g = sicherung.geraet_lesen(self.oa)
        fremde = {k: v for k, v in g["abgleich_gelesen"].items() if not k.endswith(sicherung.sync_name(g["geraet"]))}
        sicherung.passwort_setzen(self.oa, PW + "-neu")
        self.assertEqual(sicherung.geraet_lesen(self.oa)["abgleich_gelesen"], fremde)

    def test_nach_passwortwechsel_werden_beide_ziele_neu_beschrieben(self):
        sicherung.passwort_setzen(self.oa, PW + "-neu")
        for p in self.eigene_pfade():
            os.utime(p, (1, 1))
        sync.synchronisieren(self.a, self.oa, self.wolke_ziel(), PW + "-neu")
        sync.synchronisieren(self.a, self.oa, eigene_ablage(self.oa), PW + "-neu")
        self.assertTrue(all(os.path.getmtime(p) > 1 for p in self.eigene_pfade()))

    def test_ohne_eigene_datei_behaelt_fremde_und_leere_liste(self):
        g = sicherung.geraet_lesen(self.oa)
        eigene = sicherung.sync_name(g["geraet"])
        fremd = "abgleich-0123456789abcdef.zsich"
        probe = {**g, "abgleich_gelesen": {eigene: "1", "ablage:" + eigene: "2", "github:" + eigene: "3", fremd: "4", "ablage:" + fremd: "5"}}
        self.assertEqual(sicherung.ohne_eigene_datei(probe), {fremd: "4", "ablage:" + fremd: "5"})
        self.assertEqual(sicherung.ohne_eigene_datei({**g, "abgleich_gelesen": {}}), {})

    def test_abgewiesene_ablage_wird_beim_naechsten_lauf_neu_beschrieben(self):
        """Weist die Ablage die Datei ab (Nachweis), bleibt dort der alte Stand; der nächste Lauf ohne Abweisung schreibt neu."""
        self.a.tag_setzen(TAG, 60, 0, "", "")

        class Abweisend(sicherung.OrdnerZiel):
            """Ordner-Ziel, das jede Datei mit NachweisFehler abweist."""
            def ablegen(self, name, daten):
                """Weist die Datei immer mit NachweisFehler ab."""
                raise sicherung.NachweisFehler("abgewiesen")
        abweisend = Abweisend(self.ablage_ordner, "lokal")
        abweisend.merk = eigene_ablage(self.oa).merk
        self.assertTrue(self.a_wolke()["ok"])
        self.assertFalse(sync.synchronisieren(self.a, self.oa, abweisend, PW)["ok"])
        self.a_jetzt()
        self.b_lauf()
        self.assertTrue(hat_tag(self.b, TAG))


class AbmeldenNach(unittest.TestCase):
    """Fund 2: sync.abmelden_nach meldet nur ab, wenn das letzte Synchronisieren offen war und die Abmeldung an jedem eingerichteten Ziel ankam
    (Sync-Fund 8 vom 08.12.2026)."""

    def setUp(self):
        """Setzt schnelle Schlüsselrunden und legt ein Gerät mit eigener Datenbank an."""
        self._runden = sicherung.RUNDEN
        sicherung.RUNDEN = sicherung.RUNDEN_MIN
        self.t = tempfile.mkdtemp()
        self.o = os.path.join(self.t, "a")
        os.makedirs(self.o)
        self.db = Db(os.path.join(self.o, "z.db"), sicherung.geraet_lesen(self.o)["geraet"])
        sicherung.passwort_setzen(self.o, PW)
        self.ziel = sicherung.OrdnerZiel(os.path.join(self.t, "wolke"), "drive")
        self.assertTrue(sync.synchronisieren(self.db, self.o, self.ziel)["ok"])

    def tearDown(self):
        """Stellt die Schlüsselrunden wieder her und räumt den Temp-Ordner weg."""
        sicherung.RUNDEN = self._runden
        shutil.rmtree(self.t, ignore_errors=True)

    def test_ohne_lauf_bleibt_offen(self):
        sync.modul_setzen(self.o, True)
        sync.abmelden_nach(self.o, self.ziel)
        self.assertTrue(sync.letzter_offen(self.o))

    def test_fehlgeschlagener_lauf_haelt_auf(self):
        sync.modul_setzen(self.o, True)
        with unittest.mock.patch.object(self.ziel, "ablegen", side_effect=OSError(5, "weg")), self.assertRaises(sicherung.SicherungFehler):
            sync.synchronisieren(self.db, self.o, self.ziel)
        sync.abmelden_nach(self.o, self.ziel)
        self.assertTrue(sync.letzter_offen(self.o))

    def test_lauf_ok_meldet_ab(self):
        sync.modul_setzen(self.o, True)
        sync.synchronisieren(self.db, self.o, self.ziel)
        sync.abmelden_nach(self.o, self.ziel)
        self.assertFalse(sync.letzter_offen(self.o))
        self.assertTrue(sync.aus(self.o))

    def test_modul_an_wird_nie_abgemeldet(self):
        sync.synchronisieren(self.db, self.o, self.ziel)
        sync.abmelden_nach(self.o, self.ziel)
        self.assertFalse(sicherung.geraet_lesen(self.o)["abgleich_abgemeldet"])
        self.assertFalse(sync.aus(self.o))

    def test_echter_letzter_lauf_traegt_die_abmeldung_in_die_datei(self):
        sync.modul_setzen(self.o, True)
        sync.synchronisieren(self.db, self.o, self.ziel)
        sync.abmelden_nach(self.o, self.ziel)
        g = sicherung.geraet_lesen(self.o)
        roh = open(os.path.join(self.ziel.ordner, sicherung.sync_name(g["geraet"])), "rb").read()
        _, inhalt = sicherung.auspacken(roh, schluessel=bytes.fromhex(g["schluessel"]))
        self.assertTrue(json.loads(inhalt).get("abgemeldet"))
        self.assertTrue(g["abgleich_abgemeldet"])


def post_roh(port: int, koerper: bytes, laenge: int = None) -> tuple:
    """POST /api/abgleich/jetzt mit JSON-Kopf und rohem Körper (laenge: anderer Content-Length). Rückgabe (Status, Antwort);
    schließt der Dienst die Verbindung, ohne zu antworten, gilt das als 413."""
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
    try:
        c.putrequest("POST", "/api/abgleich/jetzt")
        c.putheader("Content-Type", "application/json")
        c.putheader("Content-Length", str(len(koerper) if laenge is None else laenge))
        c.endheaders(koerper)
        r = c.getresponse()
        return r.status, r.read()
    except (ConnectionError, http.client.HTTPException):
        return 413, b""
    finally:
        c.close()


class RouteJetztNachModulAus(ts.MitDienstK2):
    """Fund 2 über HTTP: POST /api/abgleich/jetzt und /abmelden nach „Modul aus“. Fremde Seiten, Anfragen ohne JSON-Kopf und kaputte
    Körper ändern nichts; Fehler nennen keine Eingabe und keine internen Details; die Antwort enthält nie Schlüssel oder Passwort."""

    def setUp(self):
        """Setzt schnelle Schlüsselrunden und gibt dem Server ein lokales Testziel für das Synchronisieren."""
        super().setUp()
        self._runden = sicherung.RUNDEN
        sicherung.RUNDEN = sicherung.RUNDEN_MIN
        self.addCleanup(setattr, sicherung, "RUNDEN", self._runden)
        self.ziel = TestZiel("lokal")
        self.httpd.RequestHandlerClass.handy_ziel = self.ziel
        self.addCleanup(setattr, self.httpd.RequestHandlerClass, "handy_ziel", None)
        sicherung.passwort_setzen(self.ordner, PW)
        self.assertEqual(self.js("POST", "/api/abgleich/jetzt", {})[0], 200)
        sync.modul_setzen(self.ordner, True)
        self.assertTrue(sync.letzter_offen(self.ordner))

    def test_fremde_anfragen_melden_nicht_ab(self):
        for weg in ("/api/abgleich/jetzt", "/api/abgleich/abmelden"):
            for kopf in ({}, {"Content-Type": "text/plain"}, {"Content-Type": "application/json", "Origin": "http://fremd.example"},
                         {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"}):
                with self.subTest(weg=weg, kopf=kopf):
                    self.assertGreaterEqual(self.roh("POST", weg, {"automatik": True}, kopf)[0], 400)
        self.assertTrue(sync.letzter_offen(self.ordner))

    def test_kaputter_koerper_ohne_echo_und_ohne_abmelden(self):
        merkmal = "<script>EchoProbe-7731</script>"
        for koerper in (merkmal.encode(), b"[1, 2", json.dumps({"automatik": True, "passwort": [merkmal]}).encode()):
            with self.subTest(koerper=koerper[:20]):
                status, antwort = post_roh(self.port, koerper)
                self.assertGreaterEqual(status, 400)
                self.assertNotIn(b"EchoProbe-7731", antwort)
                self.assertNotIn(b"Traceback", antwort)
        self.assertTrue(sync.letzter_offen(self.ordner))

    def test_zu_grosser_koerper_wird_abgelehnt(self):
        status, _ = post_roh(self.port, b"{}", laenge=9 * 1024 * 1024)
        self.assertGreaterEqual(status, 400)
        self.assertTrue(sync.letzter_offen(self.ordner))

    def test_ziel_mit_fehler_haelt_das_abmelden_auf(self):
        kaputt = sicherung.OrdnerZiel(tempfile.mkdtemp(dir=self.ordner), "drive")
        with open(os.path.join(kaputt.ordner, "abgleich-0123456789abcdef.zsich"), "wb") as f:
            f.write(b"keine Sync-Datei")                 # ungültige fremde Datei: Lauf mit ok=False
        with unittest.mock.patch.object(self.httpd.RequestHandlerClass, "_sync_ziele", return_value=[self.ziel, kaputt]):
            status, b = self.roh("POST", "/api/abgleich/jetzt", {"automatik": True})
        self.assertEqual(status, 200, b)
        self.assertTrue(sync.letzter_offen(self.ordner))

    def test_gelungener_letzter_sync_meldet_ab_ohne_schluessel_in_der_antwort(self):
        schluessel = sicherung.geraet_lesen(self.ordner)["schluessel"]
        status, b = self.roh("POST", "/api/abgleich/jetzt", {"automatik": True})
        self.assertEqual(status, 200, b)
        self.assertNotIn(schluessel.encode(), b)
        self.assertNotIn(PW.encode(), b)
        self.assertFalse(sync.letzter_offen(self.ordner))


class KopplungVergisstEigeneDatei(unittest.TestCase):
    """Kopplung mit Übernahme des Schlüssels: Die eigene Datei gilt in jedem Ziel als veraltet, fremde Einträge bleiben."""

    def test_uebernahme_leert_nur_die_eigenen_eintraege(self):
        t = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, t, True)
        eigene = sicherung.sync_name(sicherung.geraet_lesen(t)["geraet"])
        fremd = "abgleich-0123456789abcdef.zsich"
        sicherung.geraet_aendern(t, **{"abgleich_gelesen": {eigene: "1", "ablage:" + eigene: "2", "github:" + eigene: "3", fremd: "4"}})
        inhalt = json.dumps({"salz": "01" * 16, "schluessel": "02" * 64, "runden": sicherung.RUNDEN_MIN}).encode()
        kopplung._koppel_merken(t, inhalt, True)
        g = sicherung.geraet_lesen(t)
        self.assertEqual(g["schluessel"], "02" * 64)
        self.assertEqual(g["abgleich_gelesen"], {fremd: "4"})

    def test_ohne_uebernahme_bleibt_die_merkliste(self):
        t = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, t, True)
        sicherung.passwort_setzen(t, PW)
        eigene = sicherung.sync_name(sicherung.geraet_lesen(t)["geraet"])
        sicherung.geraet_aendern(t, **{"abgleich_gelesen": {eigene: "1"}})
        inhalt = json.dumps({"salz": "01" * 16, "schluessel": "02" * 64, "runden": sicherung.RUNDEN_MIN}).encode()
        kopplung._koppel_merken(t, inhalt, True)               # hier gibt es schon ein Passwort: nur fremder Schlüssel
        self.assertEqual(sicherung.geraet_lesen(t)["abgleich_gelesen"], {eigene: "1"})


MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")


def web_lauf(github_stand, netz: str, ablage_unbekannt_404: bool = False) -> list:
    """letzterSync (grundlage.js) in Node mit dem echten githubSync und syncOk; nur api, netzSync und die Umgebung sind nachgebaut.
    github_stand: Antwort von POST /abgleich/jetzt (None: GitHub nicht eingerichtet, "fehler": Ausnahme). netz: JS-Ausdruck als Rückgabe von netzSync.
    ablage_unbekannt_404: netzSync erfährt erst jetzt, dass der Server keine Ablage hat (404), und liefert null. Rückgabe: Pfade der api-Aufrufe."""
    js = lesen("grundlage.js")
    zeilen = [z for z in js.splitlines() if z.startswith(("const syncOk", "const syncErlaubt"))]
    prog = "\n".join([
        "const PLATTFORM = 'browser', EIGEN = '/mobil/', document = {hidden: false}; let KEINE_ABLAGE = false, LETZTER_OFFEN = false, NETZ = false; const AUFRUFE = [];",
        "const modulAn = () => false, autoLokal = () => true, ohneNetz = () => false, syncSymbol = () => {}, neuZeichnen = () => {};",
        f"const GH = {json.dumps(github_stand)};",
        "async function api(m, p) { AUFRUFE.push(p); if (p === '/abgleich') return {github: GH !== null, passwort: true};"
        " if (p === '/abgleich/jetzt') { if (GH === 'fehler') throw new Error('weg'); return GH; } return {}; }",
        f"async function netzSync() {{ {'KEINE_ABLAGE = true;' if ablage_unbekannt_404 else ''} return {netz}; }}",
        "const githubNochmal = () => {}, netzNochmal = () => {}, STAFFEL = [], SERVERFEHLER_AB = 500;",   # Debugging 29.11.2026 (syncwdh): Staffel nach Fehlschlag
        *zeilen, block(js, "async function githubSync("), block(js, "async function letzterSync("),
        "(async () => { await letzterSync(); console.log(JSON.stringify(AUFRUFE)); })();"])
    lauf = subprocess.run(["node", "-e", prog], capture_output=True, text=True, encoding="utf-8")
    if lauf.returncode:
        raise AssertionError(lauf.stderr)
    return json.loads(lauf.stdout)


ABMELDEN = "/abgleich/abmelden"
OK = "({letzter: {ok: true}})"


@MIT_NODE
class LetzterSyncWebAppGegen(unittest.TestCase):
    """Web-App ohne Server (Pyodide): dieselbe Regel wie im Python-Kern, mit dem echten githubSync."""

    def test_github_ausnahme_meldet_nicht_ab(self):
        self.assertNotIn(ABMELDEN, web_lauf("fehler", OK))

    def test_github_meldet_fehler_meldet_nicht_ab(self):
        self.assertNotIn(ABMELDEN, web_lauf({"letzter": {"ok": False}}, OK))

    def test_github_ok_und_ablage_ok_meldet_ab(self):
        self.assertIn(ABMELDEN, web_lauf({"letzter": {"ok": True}}, OK))

    def test_ohne_github_und_ablage_ok_meldet_ab(self):
        self.assertIn(ABMELDEN, web_lauf(None, OK))

    def test_ablage_mit_abweisung_meldet_nicht_ab(self):
        self.assertNotIn(ABMELDEN, web_lauf(None, "({letzter: {ok: false, fehler: 'abgelehnt'}})"))

    def test_ablage_nicht_erreicht_meldet_nicht_ab(self):
        self.assertNotIn(ABMELDEN, web_lauf(None, "null"))

    def test_abmelden_kommt_nach_den_laeufen(self):
        aufrufe = web_lauf({"letzter": {"ok": True}}, OK)
        self.assertEqual(aufrufe[-1], ABMELDEN)
        self.assertEqual(aufrufe.count(ABMELDEN), 1)

    def test_server_ohne_ablage_erst_beim_letzten_lauf_erkannt_meldet_ab(self):
        """404: Es gibt keine Ablage, also auch nichts zu melden; wie bei vorher bekanntem KEINE_ABLAGE muss abgemeldet werden,
        denn nach „Modul aus“ versucht die Web-App es nicht noch einmal."""
        self.assertIn(ABMELDEN, web_lauf(None, "null", ablage_unbekannt_404=True))


if __name__ == "__main__":
    unittest.main()
