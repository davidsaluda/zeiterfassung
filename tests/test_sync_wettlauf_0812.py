# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Sync-Funde 6 bis 11 vom 08.12.2026 (Wettlauf und Robustheit): Datenstand der Automatik, verschwundene Dateien, Abmelden je Ziel,
Gesamtfrist eines Laufs, sekundäres Ratenlimit von GitHub, Profile einer neueren App. Alle Daten erfunden, das Passwort gilt nur hier."""
import http.server
import os
import tempfile
import threading
import unittest
from datetime import date, datetime, timedelta
from unittest import mock

import urheber
from daten import konfig
from daten import sicherung
from daten import sync
from tests.speicherziel import TestZiel
from tests.vorlage import SERVER_TAKT, frisch

PASSWORT = "Sync-Test-2033"
T0 = datetime(2033, 5, 2, 9, 0, 0)
MO, DI = date(2033, 5, 2), date(2033, 5, 3)
ALTE_APP, NEUE_APP = "20261208.1200", "20991231.2359"


class Zwei(unittest.TestCase):
    """Zwei Geräte a und b mit eigenem Datenordner, gleichem Passwort und einem gemeinsamen Ziel im Speicher."""

    def setUp(self):
        """Senkt die Schlüsselrunden und legt die Geräte an."""
        self.runden = sicherung.RUNDEN
        sicherung.RUNDEN = sicherung.RUNDEN_MIN
        self.t = tempfile.TemporaryDirectory()
        self.ziel = TestZiel("drive")
        self.oa, self.ob = (os.path.join(self.t.name, n) for n in "ab")
        self.a, self.b = (self.geraet(o) for o in (self.oa, self.ob))

    def tearDown(self):
        """Stellt die Schlüsselrunden wieder her und räumt auf."""
        sicherung.RUNDEN = self.runden
        konfig.zuruecksetzen()
        self.t.cleanup()

    def geraet(self, ordner: str):
        """Legt ein Gerät mit Passwort an und liefert seine Datenbank."""
        os.makedirs(ordner)
        db = frisch(os.path.join(ordner, "zeiterfassung.db"), sicherung.geraet_lesen(ordner)["geraet"])
        sicherung.passwort_setzen(ordner, PASSWORT)
        return db

    def b_datei(self) -> str:
        """Name der Sync-Datei von b."""
        return sicherung.sync_name(self.b.geraet)


class Fund6DatenstandVorDemLauf(Zwei):
    """Fund 6: Was während eines Laufs gespeichert wird, gilt für die Automatik nicht als gesehen."""

    def test_aenderung_waehrend_des_laufs_bleibt_faellig(self):
        sicherung.geraet_aendern(self.oa, **{"abgleich_auto": True})
        a, ablegen = self.a, self.ziel.ablegen

        def ablegen_mit_speichern(name, daten):
            """Die Person speichert, während die eigene Datei hinausgeht."""
            ablegen(name, daten)
            a.tag_setzen(DI, 480, 0, "", "")
        self.ziel.ablegen = ablegen_mit_speichern
        zustand, r = sync.automatik_schritt(self.a, self.oa, self.ziel, T0, (-1, None))
        self.assertTrue(r["ok"])
        self.assertTrue(sync.faellig(zustand, self.a.gen, T0 + timedelta(seconds=10)))

    def test_eigene_uebernahme_macht_nicht_wieder_faellig(self):
        sync.synchronisieren(self.b, self.ob, self.ziel)
        sync.synchronisieren(self.a, self.oa, self.ziel, PASSWORT)                    # a kennt jetzt den Schlüssel von b
        self.b.tag_setzen(MO, 480, 0, "", "")
        sync.synchronisieren(self.b, self.ob, self.ziel)
        sicherung.geraet_aendern(self.oa, **{"abgleich_auto": True})
        zustand, r = sync.automatik_schritt(self.a, self.oa, self.ziel, T0, (-1, None))
        self.assertEqual((r["ok"], r["uebernommen"]), (True, 1))
        self.assertFalse(sync.faellig(zustand, self.a.gen, T0 + timedelta(seconds=10)))


class Fund7DateiVerschwindet(Zwei):
    """Fund 7: Verschwindet eine fremde Datei zwischen Liste und Lesen, läuft der Sync ohne sie weiter."""

    def verschwindet(self, fehler):
        """b hat abgelegt; beim Lesen seiner Datei wirft das Ziel fehler (Gerät eben entfernt). -> Ergebnis des Laufs von a."""
        sync.synchronisieren(self.b, self.ob, self.ziel)
        lesen = self.ziel.lesen

        def lesen_weg(name):
            """Die Datei von b ist nach der Liste weg."""
            if name == self.b_datei():
                raise fehler
            return lesen(name)
        self.ziel.lesen = lesen_weg
        return sync.synchronisieren(self.a, self.oa, self.ziel)

    def test_ordner_datei_fehlt(self):
        r = self.verschwindet(sicherung.DateiFehlt())
        self.assertEqual((r["ok"], r["fehler"]), (True, ""))
        self.assertIn(sicherung.sync_name(self.a.geraet), self.ziel.dateien)          # die eigene Datei ist trotzdem abgelegt
        self.assertNotIn(self.b_datei(), sicherung.geraet_lesen(self.oa)["abgleich_gelesen"])

    def test_github_datei_fehlt(self):
        r = self.verschwindet(FileNotFoundError(2, "bei GitHub nicht gefunden"))
        self.assertTrue(r["ok"])

    def test_testziel_meldet_fehlende_datei_als_dateifehlt(self):
        with self.assertRaises(sicherung.DateiFehlt):
            self.ziel.lesen(self.b_datei())

    def test_ordnerziel_meldet_fehlende_datei_als_dateifehlt(self):
        with self.assertRaises(sicherung.DateiFehlt):
            sicherung.OrdnerZiel(self.t.name, "lokal").lesen(self.b_datei())

    def test_andere_netzfehler_brechen_weiter_ab(self):
        with self.assertRaises(sicherung.SicherungFehler) as e:
            self.verschwindet(OSError(5, "weg"))
        self.assertTrue(e.exception.wiederholen)


class Fund7NichtAlleinDurchVerschwinden(Zwei):
    """Fund 7, Folge: Eine verschwundene Datei zählt nicht als „alle anderen abgemeldet“; sonst schaltete sich das Gerät selbst ab."""

    def test_verschwunden_und_ein_anderes_abgemeldet(self):
        oc = os.path.join(self.t.name, "c")
        c = self.geraet(oc)
        for _ in range(2):                                                            # jeder kennt die anderen, a hat Partner
            for db, o in ((self.a, self.oa), (self.b, self.ob), (c, oc)):
                sync.synchronisieren(db, o, self.ziel, PASSWORT)
        sync.modul_setzen(oc, True)                                                   # c meldet sich ab
        sync.synchronisieren(c, oc, self.ziel)
        lesen = self.ziel.lesen
        self.ziel.lesen = lambda name: (_ for _ in ()).throw(sicherung.DateiFehlt()) if name == self.b_datei() else lesen(name)
        sync.synchronisieren(self.a, self.oa, self.ziel)
        self.assertFalse(sicherung.geraet_lesen(self.oa)["abgleich_aus"])


class Antwort(http.server.BaseHTTPRequestHandler):
    """Antwortet auf jede Anfrage mit Antwort.status und den Kopfzeilen Antwort.kopf."""
    status, kopf = 404, {}

    def do_GET(self):
        """Schickt Status und Kopfzeilen ohne Inhalt."""
        self.send_response(Antwort.status)
        for k, v in Antwort.kopf.items():
            self.send_header(k, v)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *a):
        """Kein Protokoll im Test."""


class LokalerDienst(unittest.TestCase):
    """Ein Dienst auf 127.0.0.1, der mit einstellbarem Status antwortet."""

    def setUp(self):
        """Startet den Dienst."""
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Antwort)
        threading.Thread(target=self.server.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.adresse = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self):
        """Hält den Dienst an."""
        self.server.shutdown()
        self.server.server_close()

    def antwort(self, status: int, kopf: dict = None) -> None:
        """Stellt die nächste Antwort ein."""
        Antwort.status, Antwort.kopf = status, kopf or {}


class Fund7Netzziel(LokalerDienst):
    """Fund 7 am eigenen Server: 404 für eine Sync-Datei heißt „nicht (mehr) da“."""

    def test_404_wird_dateifehlt(self):
        self.antwort(404)
        with self.assertRaises(sicherung.DateiFehlt):
            sicherung.NetzZiel(self.adresse, warten=2).lesen(sicherung.sync_name("a" * 16))


class Fund10SekundaeresRatenlimit(LokalerDienst):
    """Fund 10: GitHub meldet ein sekundäres Ratenlimit mit 403 und Retry-After oder x-ratelimit-remaining: 0. Das vergeht von selbst."""

    def status(self, kopf: dict) -> int:
        """Status von _netz_anfrage auf eine 403 mit den Kopfzeilen."""
        self.antwort(403, kopf)
        return sicherung._netz_anfrage("GET", self.adresse + "/repos/x/y", {}, None, 2)[0]

    def test_retry_after_zaehlt_wie_429(self):
        self.assertEqual(self.status({"Retry-After": "60"}), sicherung.GITHUB_ZU_VIELE)

    def test_kein_rest_zaehlt_wie_429(self):
        self.assertEqual(self.status({"x-ratelimit-remaining": "0"}), sicherung.GITHUB_ZU_VIELE)

    def test_403_ohne_ratenlimit_bleibt_rechtefehler(self):
        self.assertEqual(self.status({"x-ratelimit-remaining": "4999"}), 403)

    def test_github_ziel_wiederholt(self):
        self.antwort(403, {"Retry-After": "60"})
        ziel = sicherung.GitHubZiel("konto/repo", "t" * 40, warten=2)
        ziel.api = self.adresse
        with self.assertRaises(sicherung.GitHubFehler) as e:
            ziel._holen()
        self.assertTrue(sicherung.voruebergehend(e.exception))
        self.assertNotEqual(sicherung.ziel_fehler(e.exception), sicherung.GITHUB_TOKEN_NEIN)

    def test_browser_retry_after_zaehlt_wie_429(self):
        class Anfrage:
            """Ersatz für XMLHttpRequest mit 403 und Retry-After."""
            status, responseText, timeout = 403, "", 0

            def open(self, *a):
                """Nichts zu tun."""

            def setRequestHeader(self, *a):
                """Nichts zu tun."""

            def send(self, koerper):
                """Nichts zu tun."""

            def getResponseHeader(self, name):
                """Nur Retry-After ist gesetzt."""
                return "60" if name.lower() == "retry-after" else None
        js = type("js", (), {"XMLHttpRequest": type("X", (), {"new": staticmethod(Anfrage)})})
        with mock.patch.dict("sys.modules", {"js": js}):
            self.assertEqual(sicherung._browser_anfrage("GET", "x", {}, None, 1)[0], sicherung.GITHUB_ZU_VIELE)


class Fund8AbmeldenJeZiel(Zwei):
    """Fund 8: Das Gerät meldet sich erst ab, wenn die Abmeldung an jedem eingerichteten Ziel angekommen ist."""

    def setUp(self):
        """a hat Ordner und GitHub eingerichtet (GitHub hier als Ziel im Speicher)."""
        super().setUp()
        self.github = TestZiel("github")
        self.github.merk, self.github.eigener_stand = "github:", True
        sicherung.geraet_aendern(self.oa, **{"github_repo": "konto/repo", "github_token": "t" * 40})
        for z in (self.ziel, self.github):
            sync.synchronisieren(self.a, self.oa, z)

    def test_nur_ordner_gelaufen_bleibt_offen(self):
        sync.modul_setzen(self.oa, True)
        sync.synchronisieren(self.a, self.oa, self.ziel)
        sync.abmelden_nach(self.oa, self.ziel)
        self.assertTrue(sync.letzter_offen(self.oa))

    def test_alle_ziele_gelaufen_melden_ab(self):
        sync.modul_setzen(self.oa, True)
        sync.synchronisieren(self.a, self.oa, self.ziel)
        sync.abmelden_nach(self.oa, self.ziel)
        sync.synchronisieren(self.a, self.oa, self.github)
        sync.abmelden_nach(self.oa, self.ziel)
        self.assertTrue(sync.aus(self.oa))

    def test_github_getrennt_zaehlt_nicht(self):
        sync.modul_setzen(self.oa, True)
        sicherung.geraet_aendern(self.oa, **{"github_repo": ""})
        sync.synchronisieren(self.a, self.oa, self.ziel)
        sync.abmelden_nach(self.oa, self.ziel)
        self.assertTrue(sync.aus(self.oa))

    def test_fehlgeschlagener_lauf_zaehlt_nicht(self):
        sync.modul_setzen(self.oa, True)
        sync.synchronisieren(self.a, self.oa, self.github)
        self.ziel.stoerung = "weg"
        with self.assertRaises(sicherung.SicherungFehler):
            sync.synchronisieren(self.a, self.oa, self.ziel)
        sync.abmelden_nach(self.oa, self.ziel)
        self.assertTrue(sync.letzter_offen(self.oa))

    def test_aus_an_aus_vergisst_alte_abmeldung(self):
        sync.modul_setzen(self.oa, True)
        sync.synchronisieren(self.a, self.oa, self.ziel)
        sync.modul_setzen(self.oa, False)
        sync.modul_setzen(self.oa, True)
        sync.synchronisieren(self.a, self.oa, self.github)
        sync.abmelden_nach(self.oa, self.ziel)
        self.assertTrue(sync.letzter_offen(self.oa))

    def test_nie_gelaufenes_ziel_haelt_nicht_auf(self):
        sicherung.geraet_aendern(self.oa, **{"freigabe": True})                       # eingeschaltet, aber der Dienst lief nie: kein Eintrag in sync_ziele
        sync.modul_setzen(self.oa, True)
        for z in (self.ziel, self.github):
            sync.synchronisieren(self.a, self.oa, z)
        sync.abmelden_nach(self.oa, self.ziel)
        self.assertTrue(sync.aus(self.oa))

    def test_modul_an_meldet_nie_ab(self):
        sync.abmelden_nach(self.oa, self.ziel)
        self.assertFalse(sicherung.geraet_lesen(self.oa)["abgleich_abgemeldet"])


class Uhr:
    """Uhr für sync.time: steht still, bis ein Lesen sie um LESEN_S weiterstellt (kein echtes Warten, kein Flackern unter Last)."""

    def __init__(self):
        """Startet bei 0."""
        self.jetzt = 0.0

    def monotonic(self) -> float:
        """Die Uhrzeit wie time.monotonic."""
        return self.jetzt


LESEN_S = 60.0                                             # je Datei wie GitHub im schlechtesten Fall: mit SYNC_GESAMT 90 passen zwei Dateien in einen Lauf


class Fund9Gesamtfrist(Zwei):
    """Fund 9: Ein Lauf liest höchstens SYNC_GESAMT Sekunden lang fremde Dateien; danach bricht er vorübergehend ab. Was er gelesen hat,
    kommt herein und bleibt gemerkt, die Merkwerte der übrigen Dateien bleiben, die eigene Datei legt erst ein späterer Lauf ab."""

    def fremde(self, anzahl: int) -> list:
        """Legt b und weitere Geräte an, jedes mit einem eigenen Tag im Ziel; liefert die Namen ihrer Sync-Dateien."""
        geraete = [(self.b, self.ob)] + [(self.geraet(o), o) for o in (os.path.join(self.t.name, f"x{i}") for i in range(anzahl - 1))]
        for i, (db, ordner) in enumerate(geraete):
            db.tag_setzen(MO + timedelta(days=i), 480, 0, "", "")
            sync.synchronisieren(db, ordner, self.ziel)
        return [sicherung.sync_name(db.geraet) for db, _ in geraete]

    def langsam(self):
        """Lauf von a, bei dem jedes Lesen LESEN_S Sekunden dauert; -> der SicherungFehler des Abbruchs oder None."""
        uhr, lesen = Uhr(), self.ziel.lesen

        def lesen_langsam(name):
            """Liest wie das Ziel und stellt die Uhr weiter."""
            uhr.jetzt += LESEN_S
            return lesen(name)
        with mock.patch.object(sync, "time", uhr), mock.patch.object(self.ziel, "lesen", side_effect=lesen_langsam):
            try:
                sync.synchronisieren(self.a, self.oa, self.ziel, PASSWORT)
            except sicherung.SicherungFehler as e:
                return e
        return None

    def kopien(self) -> int:
        """Zahl der Kopien vor dem Synchronisieren von a."""
        return len([f for f in os.listdir(os.path.join(self.oa, "sicherung")) if f.startswith(sync.VOR_SYNC)])

    def test_frist_abgelaufen(self):
        self.b.tag_setzen(MO, 480, 0, "", "")
        sync.synchronisieren(self.b, self.ob, self.ziel)
        with mock.patch.object(sync, "SYNC_GESAMT", -1), self.assertRaises(sicherung.SicherungFehler) as e:
            sync.synchronisieren(self.a, self.oa, self.ziel)
        self.assertTrue(e.exception.wiederholen)
        self.assertEqual(str(e.exception), sync.SYNC_FRIST)              # nicht „nichts gesichert, Daten unverändert“: Gelesenes ist schon da
        self.assertEqual(self.a.tage_alle(), [])
        self.assertNotIn(sicherung.sync_name(self.a.geraet), self.ziel.dateien)
        self.assertEqual(sicherung.geraet_lesen(self.oa)["abgleich_gelesen"], {})

    def test_frist_behaelt_das_gelesene(self):
        """Zwei von drei Dateien passen in die Frist: Sie kommen herein und gelten als gelesen, die eigene Datei bleibt liegen."""
        namen = self.fremde(3)
        e = self.langsam()
        self.assertTrue(e is not None and e.wiederholen)
        self.assertEqual(len(self.a.tage_alle()), 2)
        self.assertEqual(len(set(namen) & set(sicherung.geraet_lesen(self.oa)["abgleich_gelesen"])), 2)
        self.assertNotIn(sicherung.sync_name(self.a.geraet), self.ziel.dateien)

    def test_langsames_ziel_kommt_weiter(self):
        """Bleibt das Ziel langsam, liest der nächste Lauf zuerst die noch ungelesene Datei: Sonst endete jeder Lauf an derselben Stelle."""
        self.fremde(3)
        self.langsam()
        self.langsam()
        self.assertEqual(len(self.a.tage_alle()), 3)

    def test_abbruch_vergisst_keine_merkwerte(self):
        """Ein Abbruch nach einem vollen Lauf vergisst die Merkwerte der nicht erreichten Dateien nicht: Der nächste Lauf führt nichts
        doppelt zusammen (keine zweite Kopie vor dem Synchronisieren) und legt die unveränderte eigene Datei nicht neu ab."""
        self.fremde(3)
        self.assertTrue(sync.synchronisieren(self.a, self.oa, self.ziel, PASSWORT)["ok"])
        vorher = sicherung.geraet_lesen(self.oa)["abgleich_gelesen"]
        self.assertIsNotNone(self.langsam())
        self.assertEqual(sicherung.geraet_lesen(self.oa)["abgleich_gelesen"], vorher)
        self.assertTrue(sync.synchronisieren(self.a, self.oa, self.ziel, PASSWORT)["ok"])
        self.assertEqual(self.kopien(), 1)

    def abbruch_nach_b(self) -> tuple:
        """Lauf von a, der direkt nach der Datei von b abbricht, dann ein voller Lauf; -> (b aktiv, b weg) in der Zählung von a."""
        uhr, lesen = Uhr(), self.ziel.lesen

        def lesen_b_langsam(name):
            """Liest wie das Ziel; die Datei von b braucht die ganze Frist."""
            uhr.jetzt += sync.SYNC_GESAMT + 1 if name == self.b_datei() else 0
            return lesen(name)
        with mock.patch.object(sync, "time", uhr), mock.patch.object(self.ziel, "lesen", side_effect=lesen_b_langsam),                 self.assertRaises(sicherung.SicherungFehler):
            sync.synchronisieren(self.a, self.oa, self.ziel, PASSWORT)
        sync.synchronisieren(self.a, self.oa, self.ziel, PASSWORT)
        aktiv, weg = sync.zaehlen(sicherung.geraet_lesen(self.oa))
        return self.b_datei() in aktiv, self.b_datei() in weg

    def b_abmelden(self):
        """b schaltet das Synchronisieren ab und meldet sich mit einem letzten Lauf ab."""
        sicherung.geraet_aendern(self.ob, **{"abgleich_aus": True})
        sync.synchronisieren(self.b, self.ob, self.ziel)

    def x_vorab(self):
        """Ein drittes Gerät x legt ab, a liest es: Danach ist die Datei von b die einzige ungelesene und kommt im Lauf zuerst."""
        x = self.geraet(os.path.join(self.t.name, "x"))
        sync.synchronisieren(x, os.path.join(self.t.name, "x"), self.ziel)
        self.assertTrue(sync.synchronisieren(self.a, self.oa, self.ziel, PASSWORT)["ok"])

    def test_abbruch_merkt_abmeldung(self):
        """Meldet sich b ab und bricht der Lauf von a direkt nach der Datei von b ab, steht b danach unter „weg“: Der nächste Lauf öffnet
        die unveränderte Datei nicht mehr und nimmt weg/aktiv aus der Merkliste (sonst zählt b für immer als aktiv, „allein“ greift nie)."""
        self.x_vorab()
        self.b_abmelden()
        self.assertEqual(self.abbruch_nach_b(), (False, True))

    def test_abbruch_merkt_rueckkehr(self):
        """Umgekehrt: Kommt b nach dem Abmelden zurück, steht es nach einem Abbruch direkt hinter seiner Datei nicht mehr unter „weg“
        (sonst könnte „allein“ fälschlich abschalten)."""
        self.b_abmelden()
        self.x_vorab()                                            # a liest x und die Abmeldung von b
        self.assertIn(self.b_datei(), sync.zaehlen(sicherung.geraet_lesen(self.oa))[1])
        sicherung.geraet_aendern(self.ob, **{"abgleich_aus": False, "abgleich_abgemeldet": False})
        self.b.tag_setzen(MO, 480, 0, "", "")
        sync.synchronisieren(self.b, self.ob, self.ziel)
        gelesen = sicherung.geraet_lesen(self.oa)["abgleich_gelesen"]          # b ungelesen: kommt vor x, sonst hängt der Abbruch an der Namensfolge
        sicherung.geraet_aendern(self.oa, **{"abgleich_gelesen": {k: v for k, v in gelesen.items() if k != self.b_datei()}})
        self.assertEqual(self.abbruch_nach_b(), (True, False))

class Fund11ProfilEinerNeuerenApp(Zwei):
    """Fund 11: Eine Datei mit einem Profil, das erst eine neuere App kennt, gilt nicht als gelesen; nach dem Update kommt das Profil herein."""

    def setUp(self):
        """b legt mit einer neueren App ab; a hat die ältere."""
        super().setUp()
        konfig.profil_speichern(self.b, "Neu")
        with mock.patch.object(sicherung, "VERSION", NEUE_APP):
            sync.synchronisieren(self.b, self.ob, self.ziel)

    def lauf(self, version: str, profil_ok: bool) -> dict:
        """Lauf von a mit der App-Version version; profil_ok False: a kennt einen Wert im Profil von b nicht."""
        pruefen = mock.patch.object(sync, "_profil_pruefen", side_effect=sync.ProfilUngueltig("Profil")) if not profil_ok else mock.patch.object(sync, "_profil_pruefen")
        with mock.patch.object(urheber, "VERSION", version), pruefen:
            return sync.synchronisieren(self.a, self.oa, self.ziel, PASSWORT)

    def test_neuere_app_nicht_gemerkt(self):
        self.assertTrue(self.lauf(ALTE_APP, profil_ok=False)["ok"])
        self.assertTrue(sicherung.geraet_lesen(self.oa)["abgleich_gelesen"][self.b_datei()].endswith("@" + ALTE_APP))   # nur bis zum Update gelesen
        self.assertEqual(sicherung.geraet_lesen(self.oa)["sync_app_neueste"], NEUE_APP)    # daraus der Hinweis „bitte aktualisieren“ (zutun)

    def test_nach_dem_update_kommt_das_profil(self):
        self.lauf(ALTE_APP, profil_ok=False)
        self.lauf(NEUE_APP, profil_ok=True)
        self.assertIn(("meta", "profil:Neu"), self.a.saetze())

    def test_zweiter_lauf_sichert_nicht_noch_einmal(self):
        """Die Datei gilt bis zum Update als gelesen: Sonst ginge sie bei jedem Lauf wieder in Durchgang 2, und die Kopien vor dem
        Synchronisieren (nur die letzten fünf bleiben) wären bald alle gleich."""
        self.b.tag_setzen(MO, 480, 0, "", "")                      # ein Tag kommt herein: Nur dann sichert der erste Lauf (Fund Sync 4)
        with mock.patch.object(sicherung, "VERSION", NEUE_APP):
            sync.synchronisieren(self.b, self.ob, self.ziel)
        self.lauf(ALTE_APP, profil_ok=False)
        self.lauf(ALTE_APP, profil_ok=False)
        ordner = os.path.join(self.oa, "sicherung")
        self.assertEqual(len([f for f in os.listdir(ordner) if f.startswith(sync.VOR_SYNC)]), 1)

    def test_kaputtes_profil_gleicher_app_wird_gemerkt(self):
        self.lauf(NEUE_APP, profil_ok=False)
        self.assertIn(self.b_datei(), sicherung.geraet_lesen(self.oa)["abgleich_gelesen"])


if __name__ == "__main__":
    unittest.main()
