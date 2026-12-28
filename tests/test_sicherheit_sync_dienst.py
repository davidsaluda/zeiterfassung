# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Sicherheit des Synchronisierens im Dienst (aus tests/test_sicherheit.py geteilt, 16.12.2026): Sync-Dateien, Ablage, Kopplung, Geräte, Fehlertexte ohne Interna.
Schlüssel, Zähler und Gerätedatei der Synchronisierung selbst prüft tests/test_sicherheit_sync.py."""
import base64
import hashlib
import http.client
import json
import os
import pathlib
import tempfile
import threading
import time
import sqlite3
import sys
import unittest
import unittest.mock
import urllib.parse
from datetime import date, datetime, timedelta, timezone
from daten import sync
from routen import anschluesse
from daten import db as dbmod
from routen import routen_sync
import server
from daten import sicherung
from unittest import mock
import io
import shutil
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))                # tests/ im Suchpfad, auch bei „-m unittest tests.<datei>“
from test_sicherheit import BOESE_PROFILNAMEN, GUTES_PROFIL, INTERN, INTERNER_TEXT, MitDienstK2, UNGUELTIGE_PROFILTEXTE, VERSCHACHTELT  # noqa: E402  (Grundlagen und gemeinsame Werte, ohne eigene Tests)
from test_ui_abwesenheit import node  # noqa: E402
from tests import apptext  # noqa: E402
import webtext  # noqa: E402
from tests.vorlage import SERVER_TAKT  # noqa: E402
from tests.speicherziel import TestZiel  # noqa: E402
from tests import vorlage  # noqa: E402
from daten import konfig  # noqa: E402


class KopplungZaehltUnterSperre(unittest.TestCase):
    """Der Zähler der Kopplungs-Versuche wurde ohne Sperre geprüft und erhöht: Gleichzeitige Rateversuche konnten die Grenze überschreiten."""

    def test_pruefen_und_zaehlen_unter_einer_sperre(self):
        import threading
        import server
        self.assertIsInstance(server._KOPPEL_SCHLOSS, type(threading.Lock()))
        quelle = apptext.alle()
        sperre = quelle.index("with _KOPPEL_SCHLOSS:")
        zaehlen = quelle.index("versuch_zaehlen(self.client_address[0])")
        self.assertLess(sperre, zaehlen)
        self.assertLess(sperre, quelle.index("abholen(self._abfrage(), self.client_address[0])"))   # GET zählt seit H1 in kopplung.abholen, ebenfalls unter der Sperre
        self.assertLess(zaehlen, quelle.index('schluessel = _kopplung["schluessel"]'))
        self.assertNotIn('self._senden(200, _kopplung["paket"]', quelle)        # nach der Sperre nur noch mit den herausgeholten Werten arbeiten


class ProfileImSync(unittest.TestCase):
    """Review 18.11.2026: Sync-Datei (Format 3) mit S\u00e4tzen \u201eprofil:<Name>\u201c. Ung\u00fcltiger Schl\u00fcssel: ganze Datei ung\u00fcltig.
    G\u00fcltiger Schl\u00fcssel mit ung\u00fcltigem Inhalt: nur dieses Profil fehlt."""

    GUT = {"art": "meta", "schluessel": "gleitzeit_start_min", "wert": {"v": "30"}, "zeit": "", "geraet": "b", "fassung": {"b": 1}}

    @staticmethod
    def satz(schluessel, wert):
        """Ein Eintrag einer Einstellung wie im Paket eines anderen Ger\u00e4ts."""
        return {"art": "meta", "schluessel": schluessel, "wert": wert, "zeit": "", "geraet": "b", "fassung": {"b": 1}}

    def lesen(self, *saetze):
        """Paket mit einem g\u00fcltigen Eintrag und den \u00fcbergebenen S\u00e4tzen lesen."""
        from daten import sync
        return sync.paket_lesen(json.dumps({"format": 3, "geraet": "b", "saetze": [self.GUT, *saetze]}).encode())

    def test_gueltiges_profil_kommt_an(self):
        """Gegenprobe: ein g\u00fcltiges Profil und der gute Eintrag kommen beide an."""
        self.assertEqual(set(self.lesen(self.satz("profil:Gut", {"v": GUTES_PROFIL}))), {("meta", "gleitzeit_start_min"), ("meta", "profil:Gut")})

    def test_ungueltiger_schluessel_macht_datei_ungueltig(self):
        """Schl\u00fcssel mit Steuer- oder Sonderzeichen, 200 Zeichen oder leerem Namen: nichts wird \u00fcbernommen, auch als L\u00f6schung."""
        from daten import sync
        for name in BOESE_PROFILNAMEN:
            for wert in ({"v": GUTES_PROFIL}, None):
                with self.subTest(name=name[:20], wert=wert):
                    with self.assertRaises(sync.SyncFehler) as f:
                        self.lesen(self.satz("profil:" + name, wert))
                    self.assertEqual(str(f.exception), sync.UNGUELTIG)

    def test_ungueltiger_inhalt_ueberspringt_nur_das_profil(self):
        """G\u00fcltiger Name, ung\u00fcltiger Text (kein Text, kein JSON, verschachtelt, zu gro\u00df, falscher Akzent): nur dieses Profil fehlt."""
        for text in (5, None, *UNGUELTIGE_PROFILTEXTE):
            with self.subTest(text=str(text)[:20]):
                self.assertEqual(set(self.lesen(self.satz("profil:Boese", {"v": text}))), {("meta", "gleitzeit_start_min")})

    def test_kaputte_huelle_macht_datei_ungueltig(self):
        """Wert ohne \u201ev\u201c oder mit fremdem Feld: wie bei jeder Einstellung ist die ganze Datei ung\u00fcltig (die H\u00fclle pr\u00fcft die Synchronisierung vor dem Profil)."""
        from daten import sync
        for wert in ({}, {"v": GUTES_PROFIL, "x": 1}, "text"):
            with self.subTest(wert=wert), self.assertRaises(sync.SyncFehler):
                self.lesen(self.satz("profil:Gut", wert))

    def test_alter_sammelsatz_wird_ausgelassen(self):
        """Der Sammelsatz \u201eprofile\u201c eines \u00e4lteren Ger\u00e4ts st\u00f6rt nie, auch mit M\u00fcll oder zu tief verschachtelt."""
        for wert in ({"v": "kein json"}, {"v": VERSCHACHTELT}, None, "m\u00fcll"):
            with self.subTest(wert=str(wert)[:20]):
                self.assertEqual(set(self.lesen(self.satz("profile", wert))), {("meta", "gleitzeit_start_min")})


class UhrImSync(unittest.TestCase):
    """Sync-Format 13: Der Satz der laufenden Stempeluhr aus einer fremden Datei wird streng geprüft; ein kaputter Wert verwirft die ganze Datei,
    ohne die Uhr dieses Geräts anzufassen (keine Formeln, kein HTML, keine Riesen- oder verschachtelten Werte)."""

    BOESE = ('{"art": "<img src=x onerror=alert(1)>", "start": "2033-05-02T08:00"}', '{"art": "ho", "start": "=CMD()"}',
             '{"art": "ho", "start": "2033-05-02T08:00", "bis": "x"}', "{" * 100, '{"art": "ho", "start": "' + "9" * 60 + '"}',
             '{"art": "ho", "start": null}', '{"art": ["ho"], "start": "2033-05-02T08:00"}', '{"art": "ho", "start": "2033-05-02T08:00\\u0000"}',
             '{"art": "ho", "kennung": "<img src=x>", "start": "2033-05-02T08:00"}', '{"art": "ho", "kennung": "=CMD()0123456789", "start": "2033-05-02T08:00"}',
             '{"art": "ho", "kennung": "0123456789abcde\\u0000", "start": "2033-05-02T08:00"}', '{"art": "ho", "kennung": "' + "a" * 17 + '", "start": "2033-05-02T08:00"}',
             '{"art": "ho", "kennung": 12345678, "start": "2033-05-02T08:00"}', '{"art": "ho", "kennung": "0123456789ABCDEF", "start": "2033-05-02T08:00"}',
             '{"beendet": "<b>"}', '{"beendet": null}', '{"beendet": "0123456789abcdef", "x": 1}', '{"beendet": ["0123456789abcdef"]}',
             '{"art": "ho", "beendet": "0123456789abcdef", "start": "2033-05-02T08:00"}', '{"beendet": "' + "a" * 200 + '"}')

    def test_uhr_und_stopp_mit_kennung_gelten(self):
        """Seit dem Stopp je Uhr: Uhr mit Kennung und Stopp {beendet} sind gültig, ebenso die alte Uhr ohne Kennung."""
        for v in ('{"art": "ho", "kennung": "0123456789abcdef", "start": "2033-05-02T08:00"}', '{"beendet": "0123456789abcdef"}',
                  '{"art": "dst", "start": "2033-05-02T08:00+02:00"}'):
            satz = {"art": "meta", "schluessel": "stempel_laufend", "wert": {"v": v}, "zeit": "2033-05-02T09:00:00+00:00", "geraet": "b" * 16, "fassung": {"b" * 16: 9}}
            with self.subTest(v=v):
                self.assertIn(("meta", "stempel_laufend"), sync.paket_lesen(json.dumps({"format": sync.FORMAT, "geraet": "b" * 16, "saetze": [satz]}).encode()))

    def test_boese_werte_aendern_die_uhr_nicht(self):
        from tests.vorlage import frisch
        db = frisch(geraet="a" * 16)
        db.stempel_setzen("dst", datetime(2033, 5, 2, 7, 0))
        for v in self.BOESE:
            satz = {"art": "meta", "schluessel": "stempel_laufend", "wert": {"v": v}, "zeit": "2033-05-02T09:00:00+00:00", "geraet": "b" * 16, "fassung": {"b" * 16: 9}}
            roh = json.dumps({"format": sync.FORMAT, "geraet": "b" * 16, "saetze": [satz]}).encode()
            with self.subTest(v=v[:40]), self.assertRaises(sync.SyncFehler):
                sync.paket_lesen(roh)
        self.assertEqual(db.stempel_lesen()["art"], "dst")

    def test_boese_listen_verdraengter_uhren_abgelehnt(self):
        """stempel_verworfen ist seit der Nacharbeit eine Liste: nur Uhren wie stempel_laufend, höchstens stempel.VERWORFEN_MAX, nicht verschachtelt."""
        from daten import stempel
        gut = {"art": "ho", "start": "2033-05-02T08:00", "gemeldet": "2033-05-02T07:00:00+00:00"}
        als_liste = [json.dumps([{**json.loads(b), "gemeldet": gut["gemeldet"]} if b.startswith('{"') else b]) for b in self.BOESE]   # jede böse Uhr als Eintrag
        for v in als_liste + [json.dumps([gut] * (stempel.VERWORFEN_MAX + 1)), json.dumps([[gut]]), json.dumps(gut), "[" * 100, json.dumps([gut, "=CMD()"]), json.dumps([{**gut, "gemeldet": "=CMD()"}])]:
            satz = {"art": "meta", "schluessel": "stempel_verworfen", "wert": {"v": v}, "zeit": "2033-05-02T09:00:00+00:00", "geraet": "b" * 16, "fassung": {"b" * 16: 9}}
            roh = json.dumps({"format": sync.FORMAT, "geraet": "b" * 16, "saetze": [satz]}).encode()
            with self.subTest(v=v[:40]), self.assertRaises(sync.SyncFehler):
                sync.paket_lesen(roh)

    def test_tag_satz_ohne_versatz_bricht_daten_pruefen_nicht_ab(self):
        """Eine fremde Sync-Datei darf die Zeit eines Tag-Satzes ohne Versatz tragen; neben einer verdrängten Uhr (Meldezeit mit Versatz)
        laufen „Daten prüfen“ und „Zu tun“ trotzdem ohne Fehler."""
        from tests.vorlage import frisch
        from daten import stempel
        from kern import eintraege_pruefen, zutun
        db = frisch(geraet="a" * 16)
        stempel.start(db, "ho", datetime(2033, 5, 2, 8, 0))
        stempel.stop(db, datetime(2033, 5, 2, 9, 0))
        uhr = {"art": "ho", "start": datetime(2033, 5, 2, 8, 0), "gemeldet": datetime(2033, 5, 2, 7, 0, tzinfo=timezone.utc)}
        db.meta_setzen(stempel.VERWORFEN_META, stempel.verworfen_text([uhr]))
        with db._c() as c:
            c.execute("UPDATE stand SET zeit=? WHERE art='tag' AND schluessel=?", ("2033-05-02T10:00:00", "2033-05-02"))
        eintraege_pruefen.funde(db)
        zutun.eintraege(db, datetime(2033, 5, 2, 11, 0), {})

    def test_kaputte_uhr_saetze_aus_einer_sicherung_verderben_die_sync_datei_nicht(self):
        from tests.vorlage import frisch
        db = frisch(geraet="a" * 16)
        kaputt = frisch(geraet="a" * 16)
        with kaputt._c() as c:
            for k, v in (("stempel_laufend", "{"), ("stempel_verworfen", '{"art": "<b>", "start": "x"}'), ("stempel_pause", '{"datum": "2033-05-02\u0000"}')):
                c.execute("INSERT INTO meta (k,v) VALUES (?,?)", (k, v))
                c.execute("INSERT INTO stand (art,schluessel,zeit,geraet,fassung,geloescht) VALUES ('meta',?,'',?,?,0)", (k, "a" * 16, json.dumps({"a" * 16: 1})))
            c.execute("INSERT INTO stempel (id,art,start) VALUES (1,'ho','kaputt')")
        db.wiederherstellen(kaputt.pfad, os.path.join(os.path.dirname(db.pfad), "sicherung"), neuester_stand=True)
        self.assertEqual(sync.paket_lesen(sync.paket(db)).get(("meta", "stempel_laufend"), {}).get("wert"), None)
        self.assertNotIn(("meta", "stempel_pause"), sync.paket_lesen(sync.paket(db)))
        neu = dbmod.Db(kaputt.pfad, "a" * 16)                     # dieselbe Datei startet trotz unlesbarer Uhr und schreibt keinen kaputten Satz
        self.assertNotIn(("meta", "stempel_laufend"), neu.saetze())
        sync.paket_lesen(sync.paket(neu))


class SynchronisierenImDienst(unittest.TestCase):
    """Übergaben der Prüfung „Sicherheit Synchronisierung“ an den Dienst (19.11.2026): Passwort, Wiederherstellen und Werkseinstellungen
    laufen unter sync._SCHLOSS (Reihenfolge erst _SCHLOSS, dann db.lock), damit eine laufende Synchronisierung ihre Änderungen an geraet.json
    nicht mit ihrem alten Stand überschreibt; danach liest die Synchronisierung alles neu; die Werkseinstellungen leeren auch die Gerätedatei."""

    def setUp(self):
        """Handy-Fassung (hat die Handy-Sicherung) in einem Wegwerf-Ordner, Anschlüsse 8793 und 8794 auf freie Ports umgebogen."""
        t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(t.cleanup)
        self.ordner = t.name
        for patch in (unittest.mock.patch.dict(os.environ, HO_PLATTFORM="android"), unittest.mock.patch.object(anschluesse, "FREIGABE_PORT", 0),
                      unittest.mock.patch.object(anschluesse, "OBERFLAECHE_PORT", 0)):
            patch.start()
            self.addCleanup(patch.stop)
        self.httpd, self.db = server.erstellen(self.ordner, 0)
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        self.addCleanup(anschluesse.freigabe_schalten, None, False)
        self.addCleanup(anschluesse.oberflaeche_schalten, None, self.ordner, False)

    def js(self, methode, pfad, daten):
        """JSON-Anfrage wie von der eigenen Seite -> (Status, Antwort)."""
        c = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=20)
        try:
            c.request(methode, pfad, body=json.dumps(daten).encode(), headers={"Content-Type": "application/json"})
            r = c.getresponse()
            return r.status, json.loads(r.read())
        finally:
            c.close()

    def gehalten(self):
        """Aus einem anderen Faden geprüft -> [_SCHLOSS gehalten, db.lock gehalten] (ein RLock ließe den eigenen Faden immer durch)."""
        erg = []

        def probe():
            """Versucht beide Schlösser ohne Warten."""
            for schloss in (sync._SCHLOSS, self.db.lock):
                frei = schloss.acquire(blocking=False)
                if frei:
                    schloss.release()
                erg.append(not frei)
        faden = threading.Thread(target=probe)
        faden.start()
        faden.join()
        return erg

    def test_schloesser_in_fester_reihenfolge(self):
        datei = {"bestaetigt": True, "daten": base64.b64encode(self.db.sicherung_bytes()).decode()}
        faelle = (("/api/sicherung/wiederherstellen", datei, self.db, "wiederherstellen", [True, True]),
                  ("/api/werkseinstellungen", {"bestaetigt": True}, self.db, "wiederherstellen", [True, True]),
                  ("/api/handysicherung/passwort", {"passwort": "pruef-passwort-1"}, sicherung, "passwort_setzen", [True, True]),
                  ("/api/handysicherung/wiederherstellen", {**datei, "passwort": "pruef-passwort-1"}, sicherung, "wiederherstellen", [True, True]),
                  ("/api/abgleich/passwort", {"passwort": "pruef-passwort-1"}, sicherung, "passwort_setzen", [True, False]))   # Sync-Routen ohne db.lock (Netz)
        for pfad, koerper, ort, name, erwartet in faelle:
            with self.subTest(pfad):
                gesehen = []
                with unittest.mock.patch.object(ort, name, side_effect=lambda *a, **k: gesehen.append(self.gehalten()) or {"tage": 0, "davor": ""}):
                    status, antwort = self.js("POST", pfad, koerper)
                self.assertEqual(status, 200, antwort)
                self.assertEqual(gesehen, [erwartet])

    def test_wiederherstellen_liest_den_sync_neu(self):
        """Eine .db-Sicherung: Die Merklisten der Synchronisierung sind danach leer, die nächste Synchronisierung liest alle Dateien neu."""
        sicherung.geraet_aendern(self.ordner, **{"abgleich_gelesen": {"abgleich-x.zsich": "y"}})
        status, antwort = self.js("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "daten": base64.b64encode(self.db.sicherung_bytes()).decode()})
        self.assertEqual(status, 200, antwort)
        g = sicherung.geraet_lesen(self.ordner)
        self.assertEqual(g["abgleich_gelesen"], {})

    def test_wiederherstellen_lehnt_unsinnige_zaehler_untergrenze_ab(self):
        """Fund „Wiederherstellen übernimmt abgleich_zaehler_ab ungeprüft“: Eine Sicherung mit unlesbarer oder zu hoher Untergrenze wird mit 400
        und ohne interne Meldung abgelehnt, der Bestand bleibt; eine gültige Untergrenze geht durch."""
        import sqlite3
        vorher = self.db.sicherung_bytes()
        for wert in ("²", "99999999999", "1e5", " 7"):
            with self.subTest(wert), tempfile.TemporaryDirectory() as t:
                datei = os.path.join(t, "s.db")
                pathlib.Path(datei).write_bytes(vorher)
                con = sqlite3.connect(datei)
                con.execute("INSERT OR REPLACE INTO meta (k,v) VALUES (?,?)", (dbmod.ZAEHLER_AB, wert))
                con.commit()
                con.close()
                status, antwort = self.js("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "daten": base64.b64encode(pathlib.Path(datei).read_bytes()).decode()})
                self.assertEqual(status, 400, antwort)
                self.assertNotIn("invalid literal", json.dumps(antwort))
                with self.db._c() as c:
                    r = c.execute("SELECT v FROM meta WHERE k=?", (dbmod.ZAEHLER_AB,)).fetchone()
                self.assertNotEqual(r and r[0], wert)
        with self.db._c() as c:
            c.execute("INSERT OR REPLACE INTO meta (k,v) VALUES (?,?)", (dbmod.ZAEHLER_AB, "²"))   # Altbestand: nie werfen, Untergrenze 0
            self.assertEqual(self.db._zaehler_ab(c), 0)
            c.execute("DELETE FROM meta WHERE k=?", (dbmod.ZAEHLER_AB,))

    def test_werkseinstellungen_leeren_die_geraetedatei(self):
        """Fund „Werkseinstellungen lassen Sync-Schlüssel, Token und Merkliste stehen“: Danach ist nur die Gerätekennung übrig,
        8793 und 8794 sind zu."""
        vorher = sicherung.geraet_aendern(self.ordner, salz="00" * 16, schluessel="11" * 64, fremde={"22" * 16: "33" * 64}, github_repo="konto/repo",
                                          github_token="t" * 40, ablage_adresse="https://server.example", ablage_schluessel="s" * 43, freigabe=True,
                                          oberflaeche=True, **{"abgleich_gelesen": {"abgleich-x.zsich": "y"}, "abgleich_inhalt": "abc", "abgleich_aus": True})
        h = self.httpd.RequestHandlerClass
        anschluesse.freigabe_schalten(h, True, ausdruecklich=True, adresse="127.0.0.1")
        anschluesse.oberflaeche_schalten(h, self.ordner, True, adresse="127.0.0.1")
        with unittest.mock.patch.object(routen_sync, "netz_ziel", return_value=None), unittest.mock.patch.object(routen_sync, "github_ziel", return_value=None):
            status, antwort = self.js("POST", "/api/werkseinstellungen", {"bestaetigt": True})          # Server und GitHub sind erfunden: kein Abmelden nach außen
        self.assertEqual(status, 200, antwort)
        g = sicherung.geraet_lesen(self.ordner)
        self.assertEqual(g["geraet"], vorher["geraet"])
        self.assertEqual({k: v for k, v in g.items() if k != "geraet"}, {k: v for k, v in sicherung._vorgabe().items() if k != "geraet"})
        self.assertEqual((anschluesse._freigabe["dienst"], anschluesse._freigabe["handler"], anschluesse._oberflaeche["dienst"]), (None, None, None))

    def sync_einrichten(self) -> str:
        """Passwort und ein lokaler Zielordner (Wegwerf-Ordner) wie ein Cloud-Ordner. -> Zielordner."""
        ziel = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(ziel.cleanup)
        with unittest.mock.patch.object(sicherung, "RUNDEN", sicherung.RUNDEN_MIN):
            sicherung.passwort_setzen(self.ordner, "pruef-passwort-1")
        sicherung.geraet_aendern(self.ordner, ziel_ordner=ziel.name)
        return ziel.name

    def test_werkseinstellungen_melden_das_geraet_beim_verbund_ab(self):
        """Entscheidung 19.11.2026: Vor dem Zurücksetzen geht eine letzte Synchronisierung mit abgemeldet=True an die eingetragenen Ziele."""
        ziel = self.sync_einrichten()
        g = sicherung.geraet_lesen(self.ordner)
        status, antwort = self.js("POST", "/api/werkseinstellungen", {"bestaetigt": True})
        self.assertEqual(status, 200, antwort)
        with open(os.path.join(ziel, sicherung.sync_name(g["geraet"])), "rb") as f:
            _, inhalt = sicherung.auspacken(f.read(), schluessel=bytes.fromhex(g["schluessel"]))
        self.assertTrue(sync._abgemeldet(inhalt))
        self.assertEqual(sicherung.geraet_lesen(self.ordner)["schluessel"], "")                      # danach trotzdem alles auf Anfang

    def test_werkseinstellungen_mit_laufender_uhr_betreffen_nur_dieses_geraet(self):
        """Entscheidung der Leitung 16.12.2026: Werkseinstellungen betreffen nur dieses Gerät. Es meldet sich vorher ab; seine letzte Datei trägt die
        laufende Uhr weiter (kein Stopp). Das andere Gerät liest sie und behält die zuletzt gesendete Uhr, die Person beendet sie dort."""
        from daten import stempel
        from daten.db import Db
        ziel = self.sync_einrichten()
        stempel.start(self.db, "ho", datetime(2033, 5, 2, 8, 0))
        b_t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)                               # das andere Gerät B
        self.addCleanup(b_t.cleanup)
        b_ordner = b_t.name
        b = Db(os.path.join(b_ordner, "zeiterfassung.db"), sicherung.geraet_lesen(b_ordner)["geraet"])
        ablage = sicherung.OrdnerZiel(ziel, "lokal")
        with unittest.mock.patch.object(sicherung, "RUNDEN", sicherung.RUNDEN_MIN):
            sicherung.passwort_setzen(b_ordner, "pruef-passwort-1")
            self.assertTrue(sync.synchronisieren(self.db, self.ordner, ablage, "pruef-passwort-1")["ok"])
            self.assertTrue(sync.synchronisieren(b, b_ordner, ablage, "pruef-passwort-1")["ok"])
        self.assertEqual(b.stempel_lesen()["start"], datetime(2033, 5, 2, 8, 0))
        g = sicherung.geraet_lesen(self.ordner)
        status, antwort = self.js("POST", "/api/werkseinstellungen", {"bestaetigt": True})
        self.assertEqual(status, 200, antwort)
        self.assertIsNone(self.db.stempel_lesen())
        with open(os.path.join(ziel, sicherung.sync_name(g["geraet"])), "rb") as f:
            _, inhalt = sicherung.auspacken(f.read(), schluessel=bytes.fromhex(g["schluessel"]))
        self.assertTrue(sync._abgemeldet(inhalt))                                                    # vorher abgemeldet
        self.assertTrue(sync.synchronisieren(b, b_ordner, ablage)["ok"])
        s = b.stempel_lesen()
        self.assertEqual((s["art"], s["start"]), ("ho", datetime(2033, 5, 2, 8, 0)))               # B behält die zuletzt gesendete Uhr

    def test_werkseinstellungen_laufen_trotz_fehler_beim_abmelden_zu_ende(self):
        """Das Abmelden ist nur ein Versuch: Ein Fehler am Ziel hält das Zurücksetzen nicht auf und steht ohne Einzelheiten im Protokoll."""
        self.sync_einrichten()
        self.db.tag_setzen(date(2027, 3, 1), 480, 0, "", "")
        with (unittest.mock.patch.object(sicherung.OrdnerZiel, "ablegen", side_effect=OSError("C:/geheimer/pfad")),
              unittest.mock.patch("sys.stdout", new_callable=__import__("io").StringIO) as ausgabe):
            status, antwort = self.js("POST", "/api/werkseinstellungen", {"bestaetigt": True})
        self.assertEqual(status, 200, antwort)
        self.assertNotIn("geheim", json.dumps(antwort) + ausgabe.getvalue())
        self.assertIn("Abmelden", ausgabe.getvalue())
        self.assertEqual(self.db.tage(2027), [])
        self.assertEqual(sicherung.geraet_lesen(self.ordner)["ziel_ordner"], "")

    def test_werkseinstellungen_ohne_sync_versuchen_nichts(self):
        """Ohne eingerichtete Synchronisierung (kein Passwort) wird kein Ziel angefragt."""
        ziel = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(ziel.cleanup)
        sicherung.geraet_aendern(self.ordner, ziel_ordner=ziel.name, ablage_adresse="https://server.example")
        with unittest.mock.patch.object(routen_sync, "netz_ziel") as netz, unittest.mock.patch.object(routen_sync, "github_ziel") as github:
            status, antwort = self.js("POST", "/api/werkseinstellungen", {"bestaetigt": True})
        self.assertEqual(status, 200, antwort)
        self.assertEqual((netz.call_count, github.call_count, os.listdir(ziel.name)), (0, 0, []))

    def test_werkseinstellungen_fragen_server_und_github_nur_kurz(self):
        """Server und GitHub bekommen beim Abmelden eine kurze Zeitgrenze, damit das Zurücksetzen nicht lange hängt."""
        self.sync_einrichten()
        sicherung.geraet_aendern(self.ordner, github_repo="konto/repo", github_token="t" * 40)        # ohne Prüfung: keine Anfrage beim Bauen des Ziels
        gesehen = []
        with (unittest.mock.patch.object(routen_sync, "netz_ziel", return_value=None) as netz,
              unittest.mock.patch.object(sync, "_synchronisieren", side_effect=lambda db, o, z, *a: gesehen.append(getattr(z, "warten", None)))):
            status, antwort = self.js("POST", "/api/werkseinstellungen", {"bestaetigt": True})
        self.assertEqual(status, 200, antwort)
        self.assertEqual(netz.call_args.kwargs.get("warten"), sync.ABMELDEN_WARTEN)
        self.assertEqual(gesehen, [None, sync.ABMELDEN_WARTEN])                                   # Ordner ohne Zeitgrenze, GitHub kurz

    def test_oberflaeche_bleibt_waehrend_der_abmeldung_bedienbar(self):
        """Fund „Abmelden unter dem Datenbankschloss“: Während die Abmeldung im Netz wartet, liest die Oberfläche weiter (db.lock ist frei)."""
        self.sync_einrichten()
        im_netz, weiter = threading.Event(), threading.Event()
        self.addCleanup(weiter.set)                                                                  # ein roter Lauf blockiert sonst das Beenden des Dienstes

        def haengt(*a, **k):
            """Wie ein Ziel, das nicht antwortet, bis der Test es freigibt."""
            im_netz.set()
            weiter.wait(10)
        ergebnis = []
        with unittest.mock.patch.object(sync, "_synchronisieren", side_effect=haengt):
            anfrage = threading.Thread(target=lambda: ergebnis.append(self.js("POST", "/api/werkseinstellungen", {"bestaetigt": True})), daemon=True)
            anfrage.start()
            self.assertTrue(im_netz.wait(5))
            c = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=2)
            try:
                c.request("GET", "/api/abschnitte")
                status = c.getresponse().status
            except TimeoutError:
                status = None
            finally:
                c.close()
            weiter.set()
            anfrage.join(20)
        self.assertEqual(status, 200)
        self.assertEqual(ergebnis[0][0], 200, ergebnis)

    def test_abmeldung_hat_eine_gesamtfrist(self):
        """Nach ABMELDEN_GESAMT Sekunden werden keine weiteren Ziele mehr angefragt, das Zurücksetzen läuft weiter. Die Uhr stellt der Test:
        Mit echter Zeit lief die Frist unter Last schon vor dem ersten Ziel ab."""
        self.sync_einrichten()
        sicherung.geraet_aendern(self.ordner, github_repo="konto/repo", github_token="t" * 40)
        gesehen, uhr = [], unittest.mock.Mock(wraps=time)
        uhr.monotonic.return_value = 0.0

        def dauert(db, ordner, ziel, *a):
            """Wie ein Ziel, das die ganze Frist verbraucht."""
            gesehen.append(ziel)
            uhr.monotonic.return_value += sync.ABMELDEN_GESAMT + 1
        with (unittest.mock.patch.object(routen_sync, "netz_ziel", return_value=None),
              unittest.mock.patch.object(sync, "time", uhr),
              unittest.mock.patch.object(sync, "_synchronisieren", side_effect=dauert)):
            status, antwort = self.js("POST", "/api/werkseinstellungen", {"bestaetigt": True})
        self.assertEqual(status, 200, antwort)
        self.assertEqual(len(gesehen), 1)
        self.assertEqual(sicherung.geraet_lesen(self.ordner)["schluessel"], "")

    def test_web_app_ohne_server_meldet_sich_nicht_uebers_netz_ab(self):
        """In Pyodide hat eine Anfrage keine Zeitgrenze: dort kein Abmelde-Versuch an Server und GitHub, nur an Ordner-Ziele."""
        self.sync_einrichten()
        sicherung.geraet_aendern(self.ordner, github_repo="konto/repo", github_token="t" * 40)
        gesehen = []
        with (unittest.mock.patch.object(sys, "platform", "emscripten"),
              unittest.mock.patch.object(sync, "_synchronisieren", side_effect=lambda db, o, z, *a: gesehen.append(getattr(z, "warten", None)))):
            status, antwort = self.js("POST", "/api/werkseinstellungen", {"bestaetigt": True})
        self.assertEqual(status, 200, antwort)
        self.assertEqual(gesehen, [None])

    def test_fehler_beim_zuruecksetzen_schaltet_den_sync_nicht_still_ab(self):
        """Scheitert das Zurücksetzen nach der Abmeldung, steht abgleich_aus wieder auf dem alten Wert (sonst meldete sich die Automatik bei jedem Lauf ab)."""
        self.sync_einrichten()
        with unittest.mock.patch.object(self.db, "wiederherstellen", side_effect=OSError("voll")):
            status, _ = self.js("POST", "/api/werkseinstellungen", {"bestaetigt": True})
        self.assertEqual(status, 503)
        self.assertFalse(sicherung.geraet_lesen(self.ordner)["abgleich_aus"])


class AbschnittNachSync(MitDienstK2):
    """Sync-Fund 2 (Probe P2): Das Synchronisieren legt geänderte Abschnitte mit neuen Nummern an. Ein Formular mit der alten Nummer bekommt 409
    mit verständlicher Meldung, nichts wird gespeichert oder gelöscht, und die Fassung steigt nicht (andere Geräte sehen keine Scheinänderung)."""

    def test_alte_nummer_nach_sync(self):
        daten = {"von": "2031-01-01", "bis": "2031-12-31", "wochenstunden": 30, "art": "teilzeit", "arbeitstage": "Mo,Di,Mi,Do,Fr"}
        alt = self.js("POST", "/api/abschnitt", daten)[1]["id"]
        satz = self.db.saetze()[dbmod.ABSCHNITTE]
        geaendert = [{**a, "wochenstunden": 25.0} for a in satz["wert"]["liste"]]      # ein anderes Gerät hat den Abschnitt geändert
        self.db.saetze_schreiben({dbmod.ABSCHNITTE: {**satz, "wert": {"liste": geaendert}}})
        vorher = self.db.saetze()[dbmod.ABSCHNITTE]
        self.assertNotEqual([a.id for a in self.db.abschnitte()], [alt])
        for methode, pfad, body in (("POST", "/api/abschnitt", {**daten, "id": alt, "wochenstunden": 20}), ("DELETE", f"/api/abschnitt/{alt}", None)):
            with self.subTest(methode=methode):
                s, r = self.js(methode, pfad, body)
                self.assertEqual(s, 409, r)
                self.assertIn("neu laden", r["fehler"])
                self.assertFalse(any(x in r["fehler"] for x in INTERN), r["fehler"])
                self.assertEqual(self.db.saetze()[dbmod.ABSCHNITTE], vorher)


class UebersprungenSchutz(MitDienstK2):
    """Runde 2.5 (U1): Die Merkliste übersprungener Sätze steht in geraet.json. Ist sie beschädigt, antwortet „Jetzt synchronisieren“ ohne 500,
    das Ergebnis trägt nur eine Zahl und nennt keine Datei- oder Pfadnamen."""

    def test_kaputte_merkliste(self):
        from daten import sicherung
        ziel = TestZiel("lokal")
        self.httpd.RequestHandlerClass.handy_ziel = ziel
        sicherung.passwort_setzen(self.ordner, "Sync-Test-2033")
        for kaputt in ("x", [None], {"abgleich-0.zsich": {"abdruck": "a", "zahl": 10 ** 30}}, {"a": None}):
            with self.subTest(kaputt=kaputt):
                sicherung.geraet_aendern(self.ordner, sync_uebersprungen=kaputt)
                s, r = self.js("POST", "/api/abgleich/jetzt", {})
                self.assertEqual(s, 200, r)
                letzter = self.js("GET", "/api/abgleich")[1]["letzter"]
                self.assertIs(type(letzter["uebersprungen"]), int)
                self.assertNotIn("zsich", json.dumps(letzter))
                self.assertNotIn(self.ordner, json.dumps(letzter))

    def test_jetzt_nur_mit_json_und_eigener_seite(self):
        """Der Lauf, der den Zähler schreibt, nimmt keine Anfrage ohne JSON-Kopf oder von einer fremden Seite an."""
        for kopf in ({"Content-Type": "text/plain"}, {"Content-Type": "application/json", "Origin": "http://fremd.example"},
                     {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"}):
            with self.subTest(kopf=kopf):
                self.assertIn(self.roh("POST", "/api/abgleich/jetzt", {}, kopf)[0], (400, 403, 415))


MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
CODE = "ABCD-EFGH-JKLM-NPQR"


def koppeln(status: int, ja: bool) -> dict:
    """Führt syncKoppelnAnnehmen() aus: Die erste Anfrage scheitert mit status, die Rückfrage antwortet ja. Rückgabe: gesendete Körper und Fragen."""
    vorher = f"""
const FELDER = {{"#sync-code": {{value: {json.dumps(CODE)}}}, "#sync-meldung": {{innerHTML: "", scrollIntoView() {{}}}}}};
const $ = s => FELDER[s]; const GESENDET_K = [], FRAGEN = [];
api = async (m, p, b) => {{ GESENDET_K.push(b); if (GESENDET_K.length === 1) {{ const e = new Error("Leere erst die Adresse oder kopple trotzdem."); e.status = {status}; throw e; }} return {{}}; }};
const frage = async (t, knopf) => {{ FRAGEN.push(knopf); return {json.dumps(ja)}; }};
const syncKarte = async () => {{}}; const seitenCacheLeeren = () => {{}}; const formFehler = (box, t) => {{ box.innerHTML = meldung(t); }};
const lokalesNetzSichern = async () => true;   // ohne Hülle (darstellung.js): das Recht für das eigene Netz braucht es nicht"""
    return node("seiten/sync.js", "syncKoppelnAnnehmen().then(() => ({gesendet: GESENDET_K, fragen: FRAGEN, meldung: FELDER['#sync-meldung'].innerHTML}))",
                vorher=vorher)


@MIT_NODE
class KoppelnNurNachRueckfrage(unittest.TestCase):
    """U25: Bei 409 (Gerät synchronisiert schon mit dem eigenen Server) fragt die Oberfläche; „bestaetigt“ geht nur nach „Gerät trotzdem koppeln“ mit."""

    def test_ja_sendet_bestaetigung(self):
        r = koppeln(409, True)
        self.assertEqual(r["fragen"], ["Gerät trotzdem koppeln"])           # U23: Knopf mit Gegenstand
        self.assertEqual(r["gesendet"], [{"code": CODE}, {"code": CODE, "bestaetigt": True}])

    def test_abbrechen_sendet_nichts_mehr(self):
        r = koppeln(409, False)
        self.assertEqual(r["gesendet"], [{"code": CODE}])
        self.assertIn("kopple trotzdem", r["meldung"])

    def test_anderer_fehler_fragt_nicht(self):
        r = koppeln(400, True)
        self.assertEqual(r["fragen"], [])
        self.assertEqual(r["gesendet"], [{"code": CODE}])


class FremdeAblageRechnetNichtMehrfach(unittest.TestCase):
    """22.11.2026 (N4): Eine fremde Ablage kündigt ein Salz mit falscher Probe an und legt Dateien mit demselben Salz hin. Ein Lauf mit eingegebenem
    Passwort leitet dafür den Schlüssel nur einmal ab (PBKDF2 kostet bis RUNDEN_MAX Sekunden), nicht je Datei und noch einmal fürs Ablegen."""

    def test_ein_salz_mit_falscher_probe_nur_einmal(self):
        t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(t.cleanup)
        runden, sicherung.RUNDEN = sicherung.RUNDEN, sicherung.RUNDEN_MIN
        self.addCleanup(setattr, sicherung, "RUNDEN", runden)
        ordner, ablage = os.path.join(t.name, "geraet"), os.path.join(t.name, "ablage")
        os.makedirs(ordner)
        os.makedirs(ablage)
        db = dbmod.Db(os.path.join(ordner, "zeiterfassung.db"), sicherung.geraet_lesen(ordner)["geraet"])
        sicherung.passwort_setzen(ordner, "pruef-passwort-1")
        salz = os.urandom(16)
        k = sicherung.schluessel_ableiten("fremd-passwort", salz, sicherung.RUNDEN_MIN)
        ziel = sicherung.OrdnerZiel(ablage)
        for geraet in ("00000000000000a7", "00000000000000a8"):
            ziel.ablegen(sicherung.sync_name(geraet), sicherung.packen(b"{}", "abgleich", k, salz, sicherung.RUNDEN_MIN, geraet))
        anderes = dbmod.Db(os.path.join(t.name, "a9.db"), "00000000000000a9")              # echtes Gerät mit demselben Salz: geht weiter auf
        richtig = sicherung.schluessel_ableiten("pruef-passwort-1", salz, sicherung.RUNDEN_MIN)
        ziel.ablegen(sicherung.sync_name("00000000000000a9"), sicherung.packen(sync.paket(anderes), "abgleich", richtig, salz, sicherung.RUNDEN_MIN, "00000000000000a9"))
        ziel.ankuendigung = sicherung.kopf_lesen(ziel.lesen(sicherung.sync_name("00000000000000a7")))
        echt = sicherung.schluessel_ableiten
        with mock.patch.object(sicherung, "schluessel_ableiten", side_effect=echt) as ableiten:
            r = sync.synchronisieren(db, ordner, ziel, "pruef-passwort-1")
        self.assertEqual((r["gesperrt"], r["geraete"], ableiten.call_count), (2, 1, 1))

    def test_abgewiesener_stand_gilt_bei_eigenem_stand_nicht_als_geschrieben(self):
        """22.11.2026 (Codeprüfung e): Ein Ziel, das selbst merkt, was dort liegt (GitHub), merkt sich nach einer Abweisung nicht den eigenen Stand.
        Sonst schriebe der nächste Lauf die Datei nie wieder."""
        t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(t.cleanup)
        runden, sicherung.RUNDEN = sicherung.RUNDEN, sicherung.RUNDEN_MIN
        self.addCleanup(setattr, sicherung, "RUNDEN", runden)
        ordner, ablage = os.path.join(t.name, "geraet"), os.path.join(t.name, "ablage")
        os.makedirs(ordner)
        os.makedirs(ablage)
        db = dbmod.Db(os.path.join(ordner, "zeiterfassung.db"), sicherung.geraet_lesen(ordner)["geraet"])
        sicherung.passwort_setzen(ordner, "pruef-passwort-1")

        class Abweisend(sicherung.OrdnerZiel):
            """Ablage, die jedes Ablegen ohne Nachweis abweist."""
            merk, eigener_stand = "github:", True

            def ablegen(self, name, daten):
                """Weist das Ablegen ohne Nachweis ab."""
                raise sicherung.NachweisFehler(sicherung.ABLAGE_NACHWEIS)
        r = sync.synchronisieren(db, ordner, Abweisend(ablage), "pruef-passwort-1")
        eigene = sicherung.sync_name(sicherung.geraet_lesen(ordner)["geraet"])
        self.assertEqual((r["ok"], r["fehler"]), (False, sicherung.ABLAGE_NACHWEIS))
        self.assertNotIn("github:" + eigene, sicherung.geraet_lesen(ordner)["abgleich_gelesen"])


class AblageSchreibNachweis(unittest.TestCase):
    """Prüfung 21.11.2026 (Befund klein 5): Die Ablage nimmt eine Synchronisierungsdatei nur noch an, wenn der Schreiber das Passwort kennt
    (Nachweis mit dem Schlüssel des Hosts). Seit 22.11.2026 (Entscheidung) ohne Übergang: auch gekoppelte und ältere Geräte nur mit Nachweis.
    Fremde ersetzen nichts und belegen keine Plätze."""

    PASSWORT = "pruef-passwort-1"

    def setUp(self):
        """Stellt die Fassung „server“ ohne Sicherungsziel ein, senkt die Schlüssel-Runden und startet einen Server mit Passwort im Temp-Ordner."""
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        alt = {k: os.environ.get(k) for k in ("HO_PLATTFORM", "HO_SICHERUNG_ZIEL")}
        self.addCleanup(lambda: [os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v) for k, v in alt.items()])
        os.environ.pop("HO_SICHERUNG_ZIEL", None)
        os.environ["HO_PLATTFORM"] = "server"
        runden, sicherung.RUNDEN = sicherung.RUNDEN, sicherung.RUNDEN_MIN
        self.addCleanup(setattr, sicherung, "RUNDEN", runden)
        self.daten = os.path.join(self.t.name, "server")
        self.httpd, self.db = server.erstellen(self.daten, 0)
        self.adresse = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        sicherung.passwort_setzen(self.daten, self.PASSWORT)

    def put(self, name, roh, nachweis=None):
        """PUT auf die Ablage wie ein fremdes Gerät; Rückgabe (Status, Antwort als dict)."""
        v = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
        koerper = {"daten": base64.b64encode(roh).decode(), **({"nachweis": nachweis} if nachweis is not None else {})}
        v.request("PUT", "/api/ablage/" + name, json.dumps(koerper), {"Content-Type": "application/json"})
        a = v.getresponse()
        antwort = (a.status, json.loads(a.read() or b"{}"))
        v.close()
        return antwort

    def datei(self, geraet, passwort=None, erstellt=""):
        """Eine echte Synchronisierungsdatei für das Gerät, verschlüsselt mit einem eigenen Salz (Passwort angegeben) oder dem Schlüssel des Hosts."""
        g = sicherung.geraet_lesen(self.daten)
        salz = os.urandom(16) if passwort else bytes.fromhex(g["salz"])
        k = sicherung.schluessel_ableiten(passwort, salz, sicherung.RUNDEN_MIN) if passwort else bytes.fromhex(g["schluessel"])
        return sicherung.packen(b"{}", "abgleich", k, salz, sicherung.RUNDEN_MIN, geraet, erstellt), k

    def liegt(self):
        """Liefert die Dateien im Sync-Ordner, sortiert."""
        return sorted(os.listdir(os.path.join(self.daten, "abgleich")))

    def test_liste_nennt_salz_des_hosts(self):
        s, _, roh = self.roh_get("/api/ablage")
        g = sicherung.geraet_lesen(self.daten)
        self.assertEqual((s, json.loads(roh)["nachweis"]["salz"]), (200, g["salz"]))
        self.assertNotIn(g["schluessel"], roh.decode())

    def roh_get(self, pfad):
        """Ruft den Pfad per GET ohne Kopfzeilen ab und liefert Status, Kopfzeilen und Inhalt."""
        v = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
        v.request("GET", pfad)
        a = v.getresponse()
        antwort = (a.status, dict(a.getheaders()), a.read())
        v.close()
        return antwort

    def test_fremder_ohne_oder_mit_falschem_nachweis_wird_abgewiesen(self):
        geraet = "00000000000000a1"
        name = sicherung.sync_name(geraet)
        roh, _ = self.datei(geraet, passwort="ein-fremdes-passwort")
        for nachweis in ("", "0" * 64, sicherung.schreib_nachweis(os.urandom(64), bytes(16), name, roh, ""), 5, ["x"], "ä" * 64):
            s, a = self.put(name, roh, nachweis)
            self.assertEqual(s, 403, nachweis)
            self.assertEqual((a["fehler"], a["kennung"]), (sicherung.ABLAGE_NACHWEIS, sicherung.NACHWEIS_KENNUNG))
        self.assertEqual(self.liegt(), [])

    def test_geraet_erkennt_die_abweisung_an_der_kennung(self):
        """22.11.2026 (Codeprüfung b): Das Gerät erkennt den 403 der Ablage an der festen Kennung, nicht am Wortlaut (der darf sich ändern).
        Ein anderer 403 mit demselben Text bleibt ein gewöhnlicher Fehler."""
        import io
        import urllib.error
        ziel = sicherung.NetzZiel(self.adresse)
        ziel.ankuendigung, ziel.schreib_schluessel = sicherung.ankuendigung_lesen({"salz": "00" * 16, "runden": sicherung.RUNDEN}), b"\x01" * 64   # mit Nachweis: ohne schickt ablegen nichts

        def antwort(koerper):
            """Liefert einen Ersatz für sicherung._oeffnen, der mit 403 und dem JSON-Körper antwortet."""
            fehler = urllib.error.HTTPError(self.adresse, 403, "Forbidden", {}, io.BytesIO(json.dumps(koerper).encode()))
            return mock.patch("daten.sicherung._oeffnen", side_effect=fehler)
        with antwort({"fehler": "anderer Wortlaut", "kennung": sicherung.NACHWEIS_KENNUNG}), self.assertRaises(sicherung.NachweisFehler):
            ziel.ablegen(sicherung.sync_name("00000000000000a2"), b"x")
        with antwort({"fehler": sicherung.ABLAGE_NACHWEIS}), self.assertRaises(OSError) as fall:
            ziel.ablegen(sicherung.sync_name("00000000000000a2"), b"x")
        self.assertNotIsInstance(fall.exception, sicherung.NachweisFehler)

    def test_platz_fuellen_geht_ohne_passwort_nicht(self):
        for i in range(25):
            geraet = f"{i:016x}"
            self.assertEqual(self.put(sicherung.sync_name(geraet), self.datei(geraet, passwort="fremd-passwort")[0], "")[0], 403)
        self.assertEqual(self.put(sicherung.sync_name("00000000000000ff"), self.datei("00000000000000ff", passwort="fremd-passwort")[0])[0], 403)   # ohne Feld
        self.assertEqual(self.liegt(), [])

    def test_nur_mit_gueltigem_nachweis_auch_gekoppelt(self):
        """Entscheidung 22.11.2026: Kein Übergang für ältere Geräte und kein Weg ohne Nachweis, auch nicht für eine Datei, die der Host selbst
        öffnen kann (gekoppelt). Ohne Feld 403, leerer Nachweis 403, gültiger 200, derselbe Nachweis noch einmal (Wiedereinspielen) 403."""
        geraet = "00000000000000d4"
        name = sicherung.sync_name(geraet)
        echt, _ = self.datei(geraet, erstellt="2027-01-22T10:00:00")              # gekoppelt: Schlüssel des Hosts
        for nachweis in (None, ""):
            s, a = self.put(name, echt, nachweis)
            self.assertEqual((s, a["kennung"]), (403, sicherung.NACHWEIS_KENNUNG), nachweis)
        self.assertEqual(self.liegt(), [])
        gueltig = self.nachweis(name, echt)
        self.assertEqual(self.put(name, echt, gueltig), (200, {"ok": True}))
        self.assertEqual(self.put(name, echt, gueltig)[0], 403)                  # an „keine Datei“ gebunden, es liegt aber eine
        neuer, _ = self.datei(geraet, erstellt="2027-01-22T11:00:00")
        self.assertEqual(self.put(name, neuer)[0], 403)                            # neuer Stand ohne Feld ersetzt nichts
        self.assertEqual(sicherung.OrdnerZiel(os.path.join(self.daten, "abgleich")).lesen(name), echt)

    def test_host_ohne_passwort_nimmt_nichts_an(self):
        """Ohne Passwort auf dem Host gibt es keinen Schlüssel für den Nachweis: Die Ablage nimmt nichts an, auch ohne Feld
        (Server seit 09.12.2026 wie 8793, Server-Fund 16; vorher nahm der Server an wie vor dem 21.11.2026)."""
        sicherung.geraet_aendern(self.daten, salz="", schluessel="")
        geraet = "00000000000000c5"
        self.assertEqual(self.put(sicherung.sync_name(geraet), self.datei(geraet, passwort="egal-passwort")[0])[0], 403)

    def test_mit_nachweis_angenommen_und_nicht_von_fremden_ersetzbar(self):
        g = sicherung.geraet_lesen(self.daten)
        geraet = "00000000000000b2"
        name = sicherung.sync_name(geraet)
        echt, _ = self.datei(geraet, passwort=self.PASSWORT)                   # eigenes Salz, unbekannt beim Host: nur der Nachweis hilft
        nachweis = sicherung.schreib_nachweis(bytes.fromhex(g["schluessel"]), bytes.fromhex(g["salz"]), name, echt, "")
        self.assertEqual(self.put(name, echt, nachweis), (200, {"ok": True}))
        muell = echt[:sicherung.KOPF.size] + os.urandom(len(echt) - sicherung.KOPF.size)   # echter Kopf, Müll dahinter
        self.assertEqual(self.put(name, muell, "")[0], 403)
        self.assertEqual(self.put(name, muell, nachweis)[0], 403)              # der Nachweis gilt nur für genau diesen Inhalt
        anderer = sicherung.sync_name("00000000000000b3")
        self.assertEqual(self.put(anderer, echt, nachweis)[0], 403)            # … und nur unter diesem Namen
        self.assertEqual(sicherung.OrdnerZiel(os.path.join(self.daten, "abgleich")).lesen(name), echt)

    def nachweis(self, name, roh, vorher=b""):
        """Nachweis mit dem Schlüssel des Hosts, gebunden an die Datei, die vorher unter dem Namen lag (b"": keine)."""
        g = sicherung.geraet_lesen(self.daten)
        summe = hashlib.sha256(vorher).hexdigest() if vorher else ""
        return sicherung.schreib_nachweis(bytes.fromhex(g["schluessel"]), bytes.fromhex(g["salz"]), name, roh, summe)

    def test_mitgeschnittener_nachweis_spielt_keinen_alten_stand_ein(self):
        """Prüfung 22.11.2026 (N1, Codeprüfung a): Der Nachweis gilt nur, solange die Datei, die er ersetzt, noch dort liegt. Wer ein PUT mitliest,
        kann damit später keinen älteren Stand über einen neueren legen."""
        geraet = "00000000000000e1"
        name = sicherung.sync_name(geraet)
        c1, _ = self.datei(geraet, passwort=self.PASSWORT, erstellt="2027-01-01T10:00:00")
        c2, _ = self.datei(geraet, passwort=self.PASSWORT, erstellt="2027-01-02T10:00:00")
        mitgeschnitten = self.nachweis(name, c1)
        self.assertEqual(self.put(name, c1, mitgeschnitten), (200, {"ok": True}))
        self.assertEqual(self.put(name, c2, self.nachweis(name, c2))[0], 403)          # an „keine Datei“ gebunden, es liegt aber c1
        self.assertEqual(self.put(name, c2, self.nachweis(name, c2, c1)), (200, {"ok": True}))
        self.assertEqual(self.put(name, c1, mitgeschnitten)[0], 403)                   # Wiedereinspielen
        self.assertEqual(sicherung.OrdnerZiel(os.path.join(self.daten, "abgleich")).lesen(name), c2)

    def test_pruefen_und_ablegen_ohne_ueberholen(self):
        """22.11.2026 (N2): Prüfen und Ablegen laufen unter einer Sperre. Zwei gleichzeitige PUTs prüfen nie beide gegen dieselbe alte Datei.
        Die Sperre ist db.lock in server._schreiben (jedes PUT außer EIGENES_SCHLOSS, auch auf 8793: derselbe Handler, dieselbe Datenbank)."""
        from routen import routen_ablage
        echt, zugleich, hoechstens = routen_ablage.schreiben_pruefen, [0], [0]
        ablegen = sicherung.OrdnerZiel.ablegen

        def langsam_pruefen(*a):
            """Prüft wie echt, aber langsam, und zählt die höchste Zahl gleichzeitiger Prüfungen."""
            zugleich[0] += 1
            hoechstens[0] = max(hoechstens[0], zugleich[0])
            time.sleep(0.2)
            return echt(*a)

        def ablegen_fertig(ziel, name, roh):
            """Legt wie echt ab und zählt die laufende Prüfung herunter."""
            ablegen(ziel, name, roh)
            zugleich[0] -= 1
        geraet = "00000000000000e4"
        name = sicherung.sync_name(geraet)
        dateien = [self.datei(geraet, erstellt=f"2027-01-0{i}T10:00:00")[0] for i in (1, 2)]   # beide mit Nachweis an „keine Datei“
        with mock.patch.object(routen_ablage, "schreiben_pruefen", langsam_pruefen), mock.patch.object(sicherung.OrdnerZiel, "ablegen", ablegen_fertig):
            faeden = [threading.Thread(target=self.put, args=(name, roh, self.nachweis(name, roh))) for roh in dateien]
            [f.start() for f in faeden]
            [f.join(10) for f in faeden]
        self.assertEqual(hoechstens[0], 1)

    def test_interner_fehler_beim_kopf_bleibt_intern(self):
        """22.11.2026 (konfig.Meldung): Nur bewusste Meldungen von kopf_lesen gehen an das Gerät; ein anderer ValueError verrät keinen Text."""
        geraet = "00000000000000e3"
        roh, _ = self.datei(geraet, passwort=self.PASSWORT)
        with mock.patch.object(sicherung, "kopf_lesen", side_effect=ValueError("C:/intern/pfad")):
            s, a = self.put(sicherung.sync_name(geraet), roh, "")
        self.assertEqual((s, a["fehler"]), (400, server.UNGUELTIGE_EINGABE))
        self.assertEqual(self.put(sicherung.sync_name(geraet), b"kein Kopf", "")[1]["fehler"], sicherung.KEINE_SICHERUNG)

    def test_nach_passwortwechsel_kein_alter_stand_ohne_nachweis(self):
        """Prüfung 22.11.2026 (M2): Lässt sich die vorhandene Datei nicht öffnen (das Gerät hat ein neues Passwort, das neue Salz kennt der Host nicht),
        ersetzt sie nur ein gültiger Nachweis, nicht ein älterer Stand, den der Host noch mit dem alten Schlüssel öffnen kann."""
        geraet = "00000000000000e2"
        name = sicherung.sync_name(geraet)
        alt, k_alt = self.datei(geraet, passwort="altes-passwort-1", erstellt="2027-01-01T10:00:00")
        sicherung.fremden_schluessel_merken(self.daten, sicherung.kopf_lesen(alt)["salz"].hex(), k_alt.hex())   # früher gekoppelt
        neu, _ = self.datei(geraet, passwort="neues-passwort-2", erstellt="2027-01-02T10:00:00")
        self.assertEqual(self.put(name, alt, self.nachweis(name, alt)), (200, {"ok": True}))
        self.assertEqual(self.put(name, neu, self.nachweis(name, neu, alt)), (200, {"ok": True}))
        self.assertEqual(self.put(name, alt)[0], 403)
        self.assertEqual(self.put(name, alt, "")[0], 403)
        self.assertEqual(sicherung.OrdnerZiel(os.path.join(self.daten, "abgleich")).lesen(name), neu)

    def loeschen(self, name, nachweis=None, kopf=None):
        """DELETE auf die Ablage wie ein Gerät; Rückgabe (Status, Antwort als dict)."""
        v = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
        v.request("DELETE", "/api/ablage/" + name, json.dumps({} if nachweis is None else {"nachweis": nachweis}), kopf or {"Content-Type": "application/json"})
        a = v.getresponse()
        antwort = (a.status, json.loads(a.read() or b"{}"))
        v.close()
        return antwort

    def test_entfernen_nur_mit_nachweis(self):
        """22.11.2026 (Altes Gerät entfernen): Die Ablage löscht eine fremde Sync-Datei nur mit Nachweis, gebunden an genau diese Datei (leerer Inhalt
        statt der neuen Datei, so taugt kein Nachweis eines Ablegens). Ohne Passwort auf dem Host löscht sie nichts. Die Datei des Servers bleibt."""
        geraet = "00000000000000f1"
        name = sicherung.sync_name(geraet)
        echt, _ = self.datei(geraet)
        self.assertEqual(self.put(name, echt, self.nachweis(name, echt)), (200, {"ok": True}))
        for nachweis in (None, "", "0" * 64, self.nachweis(name, echt), self.nachweis(name, b"", b"anders"), 5):
            self.assertEqual(self.loeschen(name, nachweis)[0], 403, nachweis)
        self.assertEqual(self.loeschen(name, self.nachweis(name, b"", echt), {"Content-Type": "text/plain"})[0], 415)
        self.assertEqual(self.liegt(), [name])
        self.assertEqual(self.loeschen(name, self.nachweis(name, b"", echt)), (200, {"ok": True}))
        self.assertEqual(self.liegt(), [])
        self.assertEqual(self.loeschen(name, self.nachweis(name, b"", echt))[0], 404)
        eigene = sicherung.sync_name(sicherung.geraet_lesen(self.daten)["geraet"])
        sicherung.OrdnerZiel(os.path.join(self.daten, "abgleich")).ablegen(eigene, echt)
        self.assertEqual(self.loeschen(eigene, self.nachweis(eigene, b"", echt))[0], 400)
        sicherung.OrdnerZiel(os.path.join(self.daten, "abgleich")).ablegen(name, echt)
        sicherung.geraet_aendern(self.daten, salz="", schluessel="")
        self.assertEqual(self.loeschen(name, "")[0], 403)
        self.assertEqual(self.liegt(), sorted([eigene, name]))

    def test_geraet_entfernt_ueber_netzziel(self):
        """Das Gerät (NetzZiel.loeschen) bildet den Nachweis selbst: mit dem Schlüssel der Ablage gelöscht, ohne ihn abgewiesen (NachweisFehler)."""
        geraet = "00000000000000f2"
        name = sicherung.sync_name(geraet)
        echt, _ = self.datei(geraet)
        self.assertEqual(self.put(name, echt, self.nachweis(name, echt))[0], 200)
        ziel = sicherung.NetzZiel(self.adresse)
        ziel.sync_namen()
        with self.assertRaises(sicherung.NachweisFehler):
            ziel.loeschen(name)
        ziel.schreib_schluessel = bytes.fromhex(sicherung.geraet_lesen(self.daten)["schluessel"])
        ziel.loeschen(name)
        self.assertEqual(self.liegt(), [])

    def test_entfernen_ohne_passwort_sagt_warum(self):
        """Weist die Ablage das Löschen ab, nennt die Synchronisierung den Grund (ABLAGE_NACHWEIS), nicht „nicht erreichbar“."""
        from daten import sync
        geraet = "00000000000000f3"
        name = sicherung.sync_name(geraet)
        echt, _ = self.datei(geraet)
        self.assertEqual(self.put(name, echt, self.nachweis(name, echt))[0], 200)
        handy = os.path.join(self.t.name, "handy")
        os.makedirs(handy)
        sicherung.passwort_setzen(handy, "anderes-passwort-9")
        with self.assertRaises(sicherung.SicherungFehler) as fall:
            sync.entfernen(handy, [sicherung.NetzZiel(self.adresse)], name)
        self.assertEqual(str(fall.exception), sicherung.ABLAGE_NACHWEIS)
        self.assertEqual(self.liegt(), [name])


class SyncFehlerJeZiel(MitDienstK2):
    """Audit 2, Runde 2: GET /api/abgleich nennt fehlgeschlagene Ziele als fertigen Text (fehler_text, wie „Zu tun“), damit Wolke und Seite
    Synchronisieren sie zeigen, auch wenn der letzte Sync eines anderen Ziels gelang. Ohne Repo, Token, Pfad oder Fehlertext des Ziels."""

    def test_text_nennt_github_ohne_interna(self):
        from daten import sicherung
        sicherung.geraet_aendern(self.ordner, github_repo="konto/geheimes-repo", github_token="test-token-geheim",
                                 sync_ziele={"github": {"ziel": "github", "zeit": "2031-01-01T08:00:00", "ok": False, "wiederholen": False}})
        s, r = self.js("GET", "/api/abgleich")
        self.assertEqual((s, r["fehler_text"]), (200, "Das letzte Synchronisieren mit GitHub ist fehlgeschlagen."))
        for geheim in ("geheimes-repo", "test-token-geheim", self.ordner.replace("\\", "\\\\")):
            self.assertNotIn(geheim, r["fehler_text"])

    def test_ohne_fehler_kein_text(self):
        s, r = self.js("GET", "/api/abgleich")
        self.assertNotIn("fehler_text", r)


class AltesGeraetEntfernen(MitDienstK2):
    """22.11.2026 (Auftrag): POST /api/abgleich/entfernen löscht die Sync-Datei eines anderen Geräts im Ziel, nur mit JSON-Kopf von der eigenen
    Seite, nie die eigene, nie eine Datei, die keine Sync-Datei dieser App ist. Einträge bleiben, Meldungen ohne interne Details."""
    FREMD = "abgleich-" + "b" * 16 + ".zsich"

    def setUp(self):
        """Richtet ein Test-Ziel mit einem Paket eines fremden Geräts ein und synchronisiert einmal."""
        super().setUp()
        from daten import sicherung, sync
        self.ziel = TestZiel("lokal")
        self.httpd.RequestHandlerClass.handy_ziel = self.ziel
        self.addCleanup(setattr, self.httpd.RequestHandlerClass, "handy_ziel", None)
        sicherung.passwort_setzen(self.ordner, "Sync-Test-2033")
        g = sicherung.geraet_lesen(self.ordner)
        self.ziel.dateien[self.FREMD] = sicherung.packen(sync.paket(self.db), "abgleich", bytes.fromhex(g["schluessel"]), bytes.fromhex(g["salz"]), g["runden"], "b" * 16, "2026-01-01T10:00:00")
        self.assertEqual(self.js("POST", "/api/abgleich/jetzt", {})[0], 200)

    def test_nur_json_und_eigene_seite(self):
        for kopf in ({"Content-Type": "text/plain"}, {"Content-Type": "application/json", "Origin": "http://fremd.example"},
                     {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"}):
            with self.subTest(kopf=kopf):
                self.assertIn(self.roh("POST", "/api/abgleich/entfernen", {"name": self.FREMD}, kopf)[0], (400, 403, 415))
        self.assertIn(self.FREMD, self.ziel.dateien)

    def test_eigene_falsche_und_kaputte_bleiben(self):
        from daten import sicherung
        eigene = sicherung.sync_name(sicherung.geraet_lesen(self.ordner)["geraet"])
        kaputt = "abgleich-" + "c" * 16 + ".zsich"
        self.ziel.dateien[kaputt] = b"kein Format dieser App"
        for name in (eigene, kaputt, "abgleich-zz.zsich", "../" + self.FREMD, None, ["x"], "abgleich-" + "d" * 16 + ".zsich"):
            with self.subTest(name=name):
                self.abgelehnt("POST", "/api/abgleich/entfernen", {"name": name})
        self.assertTrue({eigene, kaputt, self.FREMD} <= set(self.ziel.dateien))

    def test_entfernt_die_fremde_datei(self):
        s, r = self.js("GET", "/api/abgleich")
        self.assertEqual(([g["name"] for g in r["andere_geraete"]], r["andere_geraete"][0]["veraltet"]), ([self.FREMD], True))
        s, r = self.js("POST", "/api/abgleich/entfernen", {"name": self.FREMD})
        self.assertEqual((s, r["andere_geraete"], r["geraete_aktiv"]), (200, [], 1), r)
        self.assertNotIn(self.FREMD, self.ziel.dateien)

    def test_server_nicht_erreichbar_entfernt_nirgends(self):
        """F23: Ist der eigene Server gerade nicht erreichbar oder ruht seine Anmeldung, wird er nicht still übersprungen: „nicht erreichbar“,
        nichts gelöscht, das Gerät bleibt in der Liste (sonst käme es vom Server zurück und belegte weiter einen Platz)."""
        from daten import sicherung
        for fehler in ("", "anmeldung"):
            with self.subTest(ablage_fehler=fehler):
                sicherung.geraet_aendern(self.ordner, ablage_adresse="https://server.example", ablage_schluessel="s" * 43, ablage_fehler=fehler)
                with (unittest.mock.patch.dict(os.environ, HO_PLATTFORM="desktop"),
                      unittest.mock.patch.object(sicherung.NetzZiel, "sync_namen", side_effect=OSError("nicht erreichbar"))):
                    s, r = self.js("POST", "/api/abgleich/entfernen", {"name": self.FREMD})
                self.assertEqual((s, r.get("fehler")), (503, sicherung.ZIEL_WEG), r)
                self.assertIn(self.FREMD, self.ziel.dateien)
                self.assertEqual([g["name"] for g in self.js("GET", "/api/abgleich")[1]["andere_geraete"]], [self.FREMD])


class GeraetNameSchutz(MitDienstK2):
    """Liste der Geräte (01.12.2026): PUT /api/abgleich mit „geraet_name“ nur mit JSON-Kopf von der eigenen Seite; Länge und Steuerzeichen geprüft,
    Meldung ohne interne Details, bei einem Fehler bleibt der alte Name. Die Demo zeigt Beispielgeräte nur in der Antwort, nie in der Gerätedatei."""

    def name(self):
        """Liefert den eigenen Namen dieses Geräts aus /api/abgleich."""
        return self.js("GET", "/api/abgleich")[1]["dieses_geraet"]["eigener_name"]

    def test_name_setzen_und_leeren(self):
        s, r = self.js("PUT", "/api/abgleich", {"geraet_name": "  Diensthandy "})
        self.assertEqual((s, r["dieses_geraet"]["eigener_name"], r["dieses_geraet"]["name_max"]), (200, "Diensthandy", 40), r)
        self.assertEqual(self.js("PUT", "/api/abgleich", {"geraet_name": ""})[0], 200)
        self.assertEqual(self.name(), "")

    def test_falsche_namen_abgelehnt_alter_bleibt(self):
        from daten import sync
        self.js("PUT", "/api/abgleich", {"geraet_name": "Rechner"})
        for falsch in ("x" * 41, "a\nb", "a\x00b", "a\u202eb", 5, ["x"], {"a": 1}, None):
            with self.subTest(name=falsch):
                self.abgelehnt("PUT", "/api/abgleich", {"geraet_name": falsch})
                self.assertIn(self.js("PUT", "/api/abgleich", {"geraet_name": falsch})[1]["fehler"], (sync.NAME_ZU_LANG, sync.NAME_ZEICHEN))
        self.assertEqual(self.name(), "Rechner")

    def test_nur_json_und_eigene_seite(self):
        for kopf in ({"Content-Type": "text/plain"}, {"Content-Type": "application/json", "Origin": "http://fremd.example"},
                     {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"}):
            with self.subTest(kopf=kopf):
                self.assertIn(self.roh("PUT", "/api/abgleich", {"geraet_name": "fremd"}, kopf)[0], (400, 403, 415))
        self.assertEqual(self.name(), "")

    def test_demo_zeigt_beispielgeraete_nur_in_der_antwort(self):
        from daten import sicherung, sync
        s, b = self.roh("GET", "/api/abgleich", None, {"Cookie": "ho_demo=1"})
        andere = json.loads(b)["andere_geraete"]
        self.assertEqual(s, 200)
        self.assertTrue(andere and all(g["fassung"] in sync.FASSUNGEN and g["fassung"] != "server" for g in andere), andere)
        self.assertEqual(json.loads(b)["geraete_aktiv"], len(andere) + 1)                 # die Zahl passt zur Liste
        self.assertEqual(json.loads(self.roh("GET", "/api/abgleich", None, {"Cookie": "ho_demo=1"})[1])["andere_geraete"], andere)   # gleich beim Neuzeichnen
        self.assertEqual((sicherung.geraet_lesen(self.ordner)["sync_geraete"], self.js("GET", "/api/abgleich")[1]["andere_geraete"]), ({}, []))
        s, b = self.roh("PUT", "/api/abgleich", {"geraet_name": "Demo"}, {"Content-Type": "application/json", "Cookie": "ho_demo=1"})
        self.assertEqual((s, self.name()), (400, ""))                   # in der Demo wird nichts eingestellt


class SyncStandOhneInterna(unittest.TestCase):
    """Der Stand der Synchronisierung (GET /api/abgleich, „letzter“) zeigt nur eigene Meldungen, nie den Text eines internen ValueError."""

    def setUp(self):
        """Legt eine Datenbank mit Passwort und automatischer Synchronisierung an, mit gesenkten Schlüssel-Runden."""
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        runden = sicherung.RUNDEN
        sicherung.RUNDEN = sicherung.RUNDEN_MIN
        self.addCleanup(setattr, sicherung, "RUNDEN", runden)
        self.db = dbmod.Db(os.path.join(self.t.name, "zeiterfassung.db"))
        sicherung.passwort_setzen(self.t.name, "ein-langes-passwort")
        sicherung.geraet_aendern(self.t.name, abgleich_auto=True)

    def test_interner_valueerror(self):
        with mock.patch.object(sync, "_uebersprungen_gemerkt", side_effect=ValueError(INTERNER_TEXT)), mock.patch("builtins.print"):
            with self.assertRaises(ValueError):
                sync.synchronisieren(self.db, self.t.name, TestZiel())
            _, ergebnis = sync.automatik_schritt(self.db, self.t.name, TestZiel(), datetime(2031, 1, 1), (None, None))
        self.assertEqual(sync.stand(self.db, self.t.name, None)["letzter"]["fehler"], sync.SYNC_FEHLER)
        self.assertEqual(ergebnis["fehler"], sync.SYNC_FEHLER)

    def test_eigene_meldung_bleibt(self):
        with self.assertRaises(sicherung.SicherungFehler):
            sync.synchronisieren(self.db, self.t.name, None)
        self.assertEqual(sync.stand(self.db, self.t.name, None)["letzter"]["fehler"], sicherung.KEIN_ZIEL)


class EintraegeImSynchronisierenGeprueft(unittest.TestCase):
    """Einträge je Tag in der Synchronisierung und beim Wiederherstellen (seit 25.11.2026): nur Schlüssel mit gültigem Datum, nur Text bis zur Grenze.
    Den Inhalt prüft stempel.eintraege beim Lesen; ein kaputter Wert gibt dort keine Einträge und keinen Fehler."""

    @staticmethod
    def satz(schluessel, v):
        """Ein Satz „meta“ wie aus der Datei eines anderen Geräts."""
        return {"art": "meta", "schluessel": schluessel, "wert": {"v": v}, "zeit": "", "geraet": "", "fassung": {"a" * 16: 1}}

    def test_schluessel_und_wert(self):
        from daten import stempel
        gut = '[["ho", 480, 720, 0, 240]]'
        self.assertEqual(sync.satz_pruefen(self.satz("eintraege_2030-03-05", gut))[1]["wert"], {"v": gut})
        for k in ("eintraege_2030-13-45", "eintraege_1800-01-01", "eintraege_2030-3-5", "eintraege_x", "eintraege_2030-03-05 "):
            with self.subTest(k=k), self.assertRaises(ValueError):
                sync.satz_pruefen(self.satz(k, gut))
        for v in ("[" * (stempel.EINTRAEGE_TEXT_MAX + 1), 5, ["ho", 480], {"v": 1}):
            with self.subTest(v=str(v)[:20]), self.assertRaises(ValueError):
                sync.satz_pruefen(self.satz("eintraege_2030-03-05", v))
        paket = json.dumps({"format": sync.FORMAT, "geraet": "a" * 16, "saetze": [self.satz("eintraege_2030-03-05", "x" * (stempel.EINTRAEGE_TEXT_MAX + 1))]}).encode()
        with self.assertRaises(sync.SyncFehler) as f:
            sync.paket_lesen(paket)
        self.assertEqual(str(f.exception), sync.UNGUELTIG)

    def test_wiederherstellen_gleiche_regel(self):
        self.assertTrue(dbmod.meta_eintrag_gueltig("eintraege_2030-03-05", "{kaputt"))           # wie beim Lesen: kein Einträge, kein Fehler
        self.assertFalse(dbmod.meta_eintrag_gueltig("eintraege_2030-02-30", "[]"))
        self.assertFalse(dbmod.meta_eintrag_gueltig("eintraege_2030-03-05", "x" * 5000))

    def test_kaputter_inhalt_aus_der_synchronisierung(self):
        from daten import stempel
        from kern import bericht
        from tests.vorlage import frisch
        db = frisch(geraet="b" * 16)
        db.tag_setzen(date(2030, 3, 5), 240, 0, "", "", kommen=480, gehen=720, pause=0)
        for roh in ("{kaputt", '[["<img src=x>", 480, 720, 0, 240]]', '[["ho", 480, 720, 0, 240], ["ho", 480, 720, 0, 240]]', "[" * 2000 + "]" * 2000):
            with self.subTest(roh=roh[:30]):
                sync.zusammenfuehren(db, sync.paket_lesen(json.dumps({"format": sync.FORMAT, "geraet": "a" * 16, "saetze": [self.satz("eintraege_2030-03-05", roh)]}).encode()))
                z = next(t for t in stempel.mit_eintraegen(db, bericht.woche(db, 2030, 10), "hhmm", seite_tag=True)["tage"] if t["datum"] == "2030-03-05")
                self.assertEqual([(e["art"], e["kommen"]) for e in z["eintraege"]], [("ho", "08:00")])   # der Tag selbst als ein Eintrag

    def test_eintraege_ohne_uhrzeit_aus_der_synchronisierung(self):
        # Stunden ohne Uhrzeit (seit 25.11.2026): genau [Ort, -1, -1, 0, Minuten bis 24 Stunden]; alles andere gilt als kaputt und gibt keine Einträge
        from daten import stempel
        from kern import bericht
        from tests.vorlage import frisch
        for roh, gut in (('[["ho", -1, -1, 0, 120], ["ho", 480, 720, 0, 240]]', True), ('[["ho", -1, 720, 0, 120], ["ho", 480, 720, 0, 240]]', False),
                         ('[["ho", -1, -1, 5, 115], ["ho", 480, 720, 0, 240]]', False), ('[["ho", -1, -1, 0, 1441], ["ho", 480, 720, 0, 240]]', False),
                         ('[["ho", -2, -2, 0, 120], ["ho", 480, 720, 0, 240]]', False), ('[["x", -1, -1, 0, 120], ["ho", 480, 720, 0, 240]]', False)):
            with self.subTest(roh=roh):
                db = frisch(geraet="b" * 16)
                db.tag_setzen(date(2030, 3, 5), 360, 0, "", "")
                sync.zusammenfuehren(db, sync.paket_lesen(json.dumps({"format": sync.FORMAT, "geraet": "a" * 16, "saetze": [self.satz("eintraege_2030-03-05", roh)]}).encode()))
                z = next(t for t in stempel.mit_eintraegen(db, bericht.woche(db, 2030, 10), "hhmm")["tage"] if t["datum"] == "2030-03-05")
                self.assertEqual(len(z.get("eintraege", [])), 2 if gut else 0)


class ZurueckkehrenMeldetNurNachSyncAb(MitDienstK2):
    """Debugging 29.11.2026 (syncfix): POST /api/abgleich/jetzt mit automatik nach „Modul aus“ meldet das Gerät nur ab,
    wenn der Sync dieses Aufrufs hinausging. Fremde Seiten und Anfragen ohne JSON-Kopf ändern nichts, die Antwort bleibt ohne interne Details."""

    def setUp(self):
        """Richtet ein Test-Ziel mit Passwort ein, synchronisiert einmal und schaltet das Modul Sync ein."""
        super().setUp()
        self.ziel = TestZiel("lokal")
        self.httpd.RequestHandlerClass.handy_ziel = self.ziel
        self.addCleanup(setattr, self.httpd.RequestHandlerClass, "handy_ziel", None)
        sicherung.passwort_setzen(self.ordner, "Sync-Test-2033")
        self.assertEqual(self.js("POST", "/api/abgleich/jetzt", {})[0], 200)
        sync.modul_setzen(self.ordner, True)

    def test_ohne_ziel_bleibt_der_letzte_sync_offen(self):
        with mock.patch.object(self.httpd.RequestHandlerClass, "_sync_ziele", return_value=[]):     # z. B. GitHub unterwegs nicht erreichbar
            status, b = self.roh("POST", "/api/abgleich/jetzt", {"automatik": True})
        self.assertEqual(status, 200, b)
        self.assertNotIn(b"Traceback", b)
        self.assertTrue(sync.letzter_offen(self.ordner))

    def test_fremde_seite_meldet_nicht_ab(self):
        for kopf in ({"Content-Type": "text/plain"}, {"Content-Type": "application/json", "Origin": "http://fremd.example"},
                     {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"}):
            with self.subTest(kopf=kopf):
                self.assertIn(self.roh("POST", "/api/abgleich/jetzt", {"automatik": True}, kopf)[0], (400, 403, 415))
        self.assertTrue(sync.letzter_offen(self.ordner))

    def test_mit_ziel_meldet_ab(self):
        self.assertEqual(self.js("POST", "/api/abgleich/jetzt", {"automatik": True})[0], 200)
        self.assertFalse(sync.letzter_offen(self.ordner))

    def test_antwort_ohne_schluessel_und_passwort(self):
        g = sicherung.geraet_lesen(self.ordner)
        status, b = self.roh("POST", "/api/abgleich/jetzt", {"automatik": True})
        self.assertEqual(status, 200, b)
        for geheim in (g["schluessel"], g["salz"], "Sync-Test-2033"):
            self.assertNotIn(geheim.encode(), b)


class SyncWiederholenOhneInterna(unittest.TestCase):
    """Debugging 29.11.2026 (syncwdh): Nach einem Netzfehler steht im Stand nur die Staffel in Sekunden,
    kein technischer Grund, kein Pfad, kein Schlüssel; die Automatik versucht es höchstens nach der Staffel, nie in jeder Runde."""

    def setUp(self):
        """Legt eine Datenbank mit Passwort und automatischer Synchronisierung an, mit gesenkten Schlüssel-Runden."""
        self.t = tempfile.TemporaryDirectory()
        runden = sicherung.RUNDEN
        sicherung.RUNDEN = sicherung.RUNDEN_MIN
        self.addCleanup(setattr, sicherung, "RUNDEN", runden)
        self.addCleanup(self.t.cleanup)
        self.db = dbmod.Db(os.path.join(self.t.name, "zeiterfassung.db"))
        sicherung.passwort_setzen(self.t.name, "ein-langes-passwort")
        sicherung.geraet_aendern(self.t.name, abgleich_auto=True)

    def test_stand_nach_netzfehler(self):
        ziel = TestZiel()
        ziel.stoerung = "weg"
        t0 = datetime(2031, 1, 1, 8, 0)
        z, _ = sync.automatik_schritt(self.db, self.t.name, ziel, t0, (None, None))
        s = sync.stand(self.db, self.t.name, None)
        self.assertEqual(s["letzter"]["fehler"], sicherung.ZIEL_WEG)                  # fester Text, ohne „Ziel nicht erreichbar“ des OSError
        self.assertTrue(all(type(x) is int for x in s["wiederholen"]))
        text = json.dumps(s)
        self.assertNotIn(self.t.name.replace("\\", "\\\\"), text)
        self.assertNotIn(sicherung.geraet_lesen(self.t.name)["schluessel"], text)
        versuche = sum(sync.automatik_schritt(self.db, self.t.name, ziel, t0 + timedelta(seconds=10 * i), z)[1] is not None for i in range(1, 6))
        self.assertEqual(versuche, 0)                                                   # keine Last: innerhalb der ersten Minute kein weiterer Versuch

    def test_fehler_je_ziel_ohne_interna(self):
        """Runde 2: Das Ergebnis je Ziel (geraet.json und Stand) nennt nur Ziel, Zeit und ob es von selbst vergeht: kein Fehlertext, Repo, Token, Pfad."""
        sicherung.geraet_aendern(self.t.name, github_repo="konto/geheimes-repo", github_token="test-token-geheim")
        ziel = TestZiel("github")
        ziel.merk, ziel.stoerung = "github:", "weg"
        sync.automatik_schritt(self.db, self.t.name, ziel, datetime(2031, 1, 1, 8, 0), (None, None))
        s = sync.stand(self.db, self.t.name, None)
        self.assertEqual(s["fehler_ziele"], [{"ziel": "github", "zeit": "2031-01-01T08:00:00", "wiederholen": True}])
        text = json.dumps({**s, "letzter": None})
        for geheim in ("geheimes-repo", "test-token-geheim", "nicht erreichbar", self.t.name.replace("\\", "\\\\")):
            self.assertNotIn(geheim, text)
        self.assertEqual(set(sicherung.geraet_lesen(self.t.name)["sync_ziele"]["github"]), {"ziel", "zeit", "ok", "wiederholen"})


class SyncFehlerOhneInterna3011(unittest.TestCase):
    """Abnahme 30.11.2026 (Sync 1 und 2): „Jetzt synchronisieren“ mit getrenntem Ordner oder totem Server nennt den Grund, aber nie Pfad oder Adresse,
    und legt den gewählten Ordner nicht wieder an (sonst landete die verschlüsselte Datei unbemerkt in einem lokalen Ordner statt in der Cloud)."""

    def setUp(self):
        """Desktop-Fassung mit Passwort in einem Wegwerf-Ordner."""
        t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(t.cleanup)
        self.ordner = t.name
        for patch in (unittest.mock.patch.dict(os.environ, HO_PLATTFORM="desktop"), unittest.mock.patch.object(sicherung, "RUNDEN", sicherung.RUNDEN_MIN)):
            patch.start()
            self.addCleanup(patch.stop)
        sicherung.passwort_setzen(self.ordner, "pruef-passwort-1")
        self.httpd, self.db = server.erstellen(self.ordner, 0)
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)

    def jetzt(self):
        """POST /api/abgleich/jetzt wie von der eigenen Seite -> (Status, Antwort als Text)."""
        c = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=30)
        try:
            c.request("POST", "/api/abgleich/jetzt", body=b"{}", headers={"Content-Type": "application/json"})
            r = c.getresponse()
            return r.status, r.read().decode()
        finally:
            c.close()

    def test_getrennter_ordner(self):
        wolke = os.path.join(self.ordner, "wolke-geheim")
        sicherung.geraet_aendern(self.ordner, ziel_ordner=wolke)
        status, text = self.jetzt()
        self.assertEqual((status, json.loads(text)["fehler"]), (400, sicherung.ORDNER_WEG))
        self.assertNotIn("wolke-geheim", text)
        self.assertFalse(os.path.exists(wolke))

    def test_toter_server(self):
        sicherung.geraet_aendern(self.ordner, ablage_adresse="http://127.0.0.1:9")
        status, text = self.jetzt()
        self.assertEqual((status, json.loads(text)["fehler"]), (400, sicherung.ZIEL_WEG))
        self.assertNotIn("127.0.0.1", text)


class KopplungStoesstNurEinmalAn3011(unittest.TestCase):
    """Abnahme 30.11.2026 (Sync 4): Nach bestandener Kopplung gleicht das Gerät mit dem Code einmal ab, wenn die erste Datei des neuen Geräts
    ankommt. Wer das Netz erreicht, kann damit keine weiteren Läufe auslösen: nur genau diese Datei, nur einmal, nur in der Frist,
    nicht nach einem neuen Code oder den Werkseinstellungen."""

    def setUp(self):
        """Merkt ein Partnergerät für die Kopplung und den Namen seiner Sync-Datei."""
        from routen import kopplung
        self.k = kopplung
        self.addCleanup(kopplung._partner.clear)
        with kopplung._KOPPEL_SCHLOSS:
            kopplung.partner_merken("a" * 16)
        self.datei = sicherung.sync_name("a" * 16)

    def test_fremde_datei_und_zweite_ankunft(self):
        self.assertFalse(self.k.partner_angekommen(sicherung.sync_name("b" * 16)))
        self.assertTrue(self.k.partner_angekommen(self.datei))
        self.assertFalse(self.k.partner_angekommen(self.datei))

    def test_nach_der_frist(self):
        with mock.patch.object(self.k.time, "monotonic", return_value=time.monotonic() + self.k.KOPPEL_DAUER + 1):
            self.assertFalse(self.k.partner_angekommen(self.datei))

    def test_werkseinstellungen_vergessen_das_geraet(self):
        self.k.koppeln_beenden()
        self.assertFalse(self.k.partner_angekommen(self.datei))


class KonfigModulUnterSyncSchloss(unittest.TestCase):
    """Entscheidung des Entwicklers 30.11.2026: PUT /api/konfig schaltet das Modul „Sync“ (sync.modul_setzen) nur unter sync._SCHLOSS.
    Sonst schreibt ein laufender Sync am Ende seinen alten Zählstand über das Zurücksetzen. Andere Änderungen warten nicht auf den Sync."""
    WARTEN = 0.5                                                 # so lange muss die Anfrage hinter dem laufenden Sync stehen bleiben
    FRIST = 20                                                   # länger hieße: Verklemmung

    def setUp(self):
        """Eigener Dienst im Temp-Ordner mit eingerichtetem Sync (Modul an); beim Aufräumen beenden, die Regeln zurücksetzen."""
        self.ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.ordner, True)
        self.httpd, self.db = server.erstellen(self.ordner, 0)
        self.addCleanup(konfig.laden, vorlage.frisch())   # Regeln wie ab Werk für die übrigen Tests
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        sicherung.geraet_aendern(self.ordner, abgleich_aus=False)

    def konfig_setzen(self, module_aus: list, ergebnis: list) -> threading.Thread:
        """PUT /api/konfig in einem eigenen Faden; der Status kommt nach ergebnis."""
        def senden():
            """Schickt die Anfrage und merkt den Status."""
            c = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=self.FRIST)
            try:
                c.request("PUT", "/api/konfig", body=json.dumps({"werte": {"module_aus": module_aus}}).encode(), headers={"Content-Type": "application/json"})
                ergebnis.append(c.getresponse().status)
            finally:
                c.close()
        faden = threading.Thread(target=senden, daemon=True)
        faden.start()
        return faden

    def test_abschalten_wartet_auf_den_sync(self):
        """Läuft ein Sync, wartet das Abschalten; sein letzter Schreibvorgang wird danach zurückgesetzt, nicht umgekehrt."""
        ergebnis = []
        with sync._SCHLOSS:                                      # der laufende Sync
            faden = self.konfig_setzen(["abgleich"], ergebnis)
            faden.join(self.WARTEN)
            self.assertTrue(faden.is_alive(), "PUT /api/konfig wartet nicht auf den laufenden Sync")
            self.assertFalse(sicherung.geraet_lesen(self.ordner)["abgleich_aus"])
            sicherung.geraet_aendern(self.ordner, abgleich_zaehlung={"x": 1})   # Ende des Syncs: alter Zählstand
        faden.join(self.FRIST)
        self.assertFalse(faden.is_alive(), "Verklemmung")
        self.assertEqual(ergebnis, [200])
        g = sicherung.geraet_lesen(self.ordner)
        self.assertTrue(g["abgleich_aus"])
        self.assertEqual(g["abgleich_zaehlung"], {})

    def test_ohne_wechsel_kein_warten(self):
        """Bleibt das Modul, wie es ist, läuft die Änderung sofort, auch wenn gerade ein Sync läuft."""
        ergebnis = []
        with sync._SCHLOSS:
            faden = self.konfig_setzen([], ergebnis)
            faden.join(self.FRIST)
            self.assertFalse(faden.is_alive(), "wartet ohne Grund auf den Sync")
        self.assertEqual(ergebnis, [200])

    def test_freigegebene_oberflaeche_schaltet_nichts(self):
        """Das Handy an der freigegebenen Oberfläche (fern) schaltet den Sync des Rechners nicht; das Modul kommt auch nicht in die
        (synchronisierten) Regeln, und es wartet nicht auf den Sync."""
        ergebnis = []
        with mock.patch.object(self.httpd.RequestHandlerClass, "fern", True), mock.patch.dict(anschluesse._oberflaeche, dienst=self.httpd), sync._SCHLOSS:
            faden = self.konfig_setzen(["abgleich"], ergebnis)
            faden.join(self.FRIST)
            self.assertFalse(faden.is_alive(), "wartet ohne Grund auf den Sync")
        self.assertEqual(ergebnis, [200])
        self.assertFalse(sicherung.geraet_lesen(self.ordner)["abgleich_aus"])
        self.assertNotIn("abgleich", konfig.fuer(date.today()).get("module_aus") or [])

    def test_wechsel_erst_nach_der_pruefung_409(self):
        """Entsteht der Wechsel erst nach der Prüfung in Server._schreiben (dort ohne _SCHLOSS) und läuft ein Sync: 409 ohne jede Änderung,
        statt unter db.lock auf _SCHLOSS zu warten (Verklemmung)."""
        ergebnis = []
        with mock.patch.object(server.Handler, "_sync_modul_wechselt", return_value=False):
            halten, frei = threading.Event(), threading.Event()

            def sync_laeuft():
                """Hält _SCHLOSS wie ein laufender Sync, bis der Test es freigibt."""
                with sync._SCHLOSS:
                    halten.set()
                    frei.wait(self.FRIST)
            threading.Thread(target=sync_laeuft, daemon=True).start()
            halten.wait(self.FRIST)
            faden = self.konfig_setzen(["abgleich"], ergebnis)
            faden.join(self.FRIST)
            frei.set()
        self.assertFalse(faden.is_alive(), "Verklemmung")
        self.assertEqual(ergebnis, [409])
        self.assertFalse(sicherung.geraet_lesen(self.ordner)["abgleich_aus"])


class AblageNurMitSchluesselUndGrenzen(unittest.TestCase):
    """Entscheidung des Entwicklers 30.11.2026: Die Ablage (8793 und Server) nimmt nur Dateien mit dem Nachweis des Schlüssels an, den gekoppelte
    Geräte kennen; auf 8793 auch dann, wenn dem Host der Schlüssel fehlt. Dazu Obergrenzen je Gerät (ziele.ABLAGE_JE_GERAET) und für alle
    zusammen (ziele.ABLAGE_GESAMT) mit klarer Meldung (sicherung.ABLAGE_VOLL, Kennung sicherung.PLATZ_KENNUNG). Fremde erfahren davon nichts (403)."""
    setUp = AblageSchreibNachweis.setUp
    put, datei, nachweis, liegt = AblageSchreibNachweis.put, AblageSchreibNachweis.datei, AblageSchreibNachweis.nachweis, AblageSchreibNachweis.liegt
    PASSWORT = AblageSchreibNachweis.PASSWORT

    def ablegen(self, geraet: str, erstellt: str = "2027-02-01T10:00:00", vorher: bytes = b""):
        """Legt eine Datei des Geräts mit gültigem Nachweis ab. -> (Status, Antwort, Inhalt)."""
        name = sicherung.sync_name(geraet)
        roh, _ = self.datei(geraet, erstellt=erstellt)
        return (*self.put(name, roh, self.nachweis(name, roh, vorher)), roh)

    def test_je_geraet(self):
        """Größer als ABLAGE_JE_GERAET: 413 mit Meldung und Kennung, nichts abgelegt."""
        from routen import ziele
        name = sicherung.sync_name("00000000000000f1")
        roh, _ = self.datei("00000000000000f1")
        with mock.patch.object(ziele, "ABLAGE_JE_GERAET", len(roh) - 1):
            s, a = self.put(name, roh, self.nachweis(name, roh))
        self.assertEqual((s, a["fehler"], a["kennung"]), (413, sicherung.ABLAGE_VOLL, sicherung.PLATZ_KENNUNG))
        self.assertEqual(self.liegt(), [])

    def test_je_geraet_ohne_ersatzwert(self):
        """Mit dem echten ABLAGE_JE_GERAET: Die Datei kommt durch die Grenze der Anfrage (server.MAX_BODY als Base64 in JSON) und bekommt die
        eigene Meldung mit Kennung, nicht „Anfrage zu groß“ ohne Kennung (das Gerät zeigte sonst „nicht erreichbar“)."""
        from routen import ziele
        self.assertLess(4 * (ziele.ABLAGE_JE_GERAET + 1) // 3 + 1024, server.MAX_BODY)
        name = sicherung.sync_name("00000000000000f9")
        echt, _ = self.datei("00000000000000f9")
        roh = echt + os.urandom(ziele.ABLAGE_JE_GERAET + 1 - len(echt))
        s, a = self.put(name, roh, self.nachweis(name, roh))
        self.assertEqual((s, a.get("kennung")), (413, sicherung.PLATZ_KENNUNG))
        self.assertEqual(self.liegt(), [])

    def test_gesamt_mit_ersetzen(self):
        """Mehr als ABLAGE_GESAMT für alle Dateien zusammen: 507. Eine vorhandene Datei zu ersetzen zählt nur den Unterschied."""
        from routen import ziele
        s1, _, roh1 = self.ablegen("00000000000000f2")
        self.assertEqual(s1, 200)
        with mock.patch.object(ziele, "ABLAGE_GESAMT", 2 * len(roh1) + 2):
            s2, _, roh2 = self.ablegen("00000000000000f3")
            self.assertEqual(s2, 200)
            s3, a, _ = self.ablegen("00000000000000f4")
            self.assertEqual((s3, a["fehler"], a["kennung"]), (507, sicherung.ABLAGE_VOLL, sicherung.PLATZ_KENNUNG))
            s4, _, _ = self.ablegen("00000000000000f2", erstellt="2027-02-02T10:00:00", vorher=roh1)
            self.assertEqual(s4, 200)
        self.assertEqual(self.liegt(), sorted(sicherung.sync_name(g) for g in ("00000000000000f2", "00000000000000f3")))

    def test_fremde_erfahren_nichts_vom_platz(self):
        """Ohne gültigen Nachweis bleibt es bei 403, auch wenn die Ablage voll ist (kein Hinweis auf Belegung)."""
        from routen import ziele
        geraet = "00000000000000f5"
        roh, _ = self.datei(geraet, passwort="fremd-passwort")
        with mock.patch.object(ziele, "ABLAGE_GESAMT", 0), mock.patch.object(ziele, "ABLAGE_JE_GERAET", 0):
            s, a = self.put(sicherung.sync_name(geraet), roh, "")
        self.assertEqual((s, a["kennung"]), (403, sicherung.NACHWEIS_KENNUNG))

    def test_8793_ohne_schluessel_nimmt_nichts(self):
        """Auf dem Anschluss der Freigabe (nur_ablage) gilt der Nachweis immer: Fehlt dem Host der Schlüssel, nimmt er nichts an (403)."""
        sicherung.geraet_aendern(self.daten, salz="", schluessel="")
        geraet = "00000000000000f6"
        roh, _ = self.datei(geraet, passwort="egal-passwort")
        with mock.patch.object(self.httpd.RequestHandlerClass, "nur_ablage", True), mock.patch.dict(anschluesse._freigabe, dienst=self.httpd):
            s, a = self.put(sicherung.sync_name(geraet), roh, "")
        self.assertEqual((s, a["kennung"]), (403, sicherung.NACHWEIS_KENNUNG))
        self.assertFalse(os.path.isdir(os.path.join(self.daten, "abgleich")) and self.liegt())

    def test_8793_wertet_keine_kekse_der_oberflaeche_aus(self):
        """Sicherheitsfund F2 (14.12.2026): Auf dem Anschluss der Freigabe legte das Demo-Cookie an GET /api/ablage die Demo-Datenbank im
        Datenordner an und befüllte sie. Dort wirken weder Demo-Cookie noch Akzentfarbe."""
        with mock.patch.object(self.httpd.RequestHandlerClass, "nur_ablage", True), mock.patch.dict(anschluesse._freigabe, dienst=self.httpd), \
                mock.patch.object(server.design, "setze") as setze:
            v = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
            v.request("GET", "/api/ablage", headers={"Cookie": "ho_demo=1; ho_akzent_hex=ff0000"})
            v.getresponse().read()
            v.close()
        self.assertFalse(os.path.exists(os.path.join(self.daten, "demo.db")))
        setze.assert_not_called()

    def test_geraet_zeigt_die_meldung(self):
        """Das schreibende Gerät erkennt die Grenze an der Kennung (413 und 507): eigener Fehler mit ABLAGE_VOLL, keine Wiederholung."""
        import io
        import urllib.error
        ziel = sicherung.NetzZiel(self.adresse)
        ziel.ankuendigung, ziel.schreib_schluessel = sicherung.ankuendigung_lesen({"salz": "00" * 16, "runden": sicherung.RUNDEN}), b"\x01" * 64   # mit Nachweis: ohne schickt ablegen nichts
        for status in (413, 507):
            fehler = urllib.error.HTTPError(self.adresse, status, "x", {}, io.BytesIO(json.dumps({"fehler": "egal", "kennung": sicherung.PLATZ_KENNUNG}).encode()))
            with self.subTest(status=status), mock.patch("daten.sicherung._oeffnen", side_effect=fehler), self.assertRaises(sicherung.PlatzFehler) as fall:
                ziel.ablegen(sicherung.sync_name("00000000000000f7"), b"x")
            self.assertEqual(sicherung.ziel_fehler(fall.exception), sicherung.ABLAGE_VOLL)
            self.assertFalse(sicherung.voruebergehend(fall.exception))

    def loeschen(self, name: str, vorher: bytes) -> int:
        """DELETE auf die Ablage mit gültigem Nachweis über die Datei, die dort liegt. -> Status."""
        v = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
        v.request("DELETE", "/api/ablage/" + name, json.dumps({"nachweis": self.nachweis(name, sicherung.LOESCH_INHALT, vorher)}),
                  {"Content-Type": "application/json"})
        status = v.getresponse().status
        v.close()
        return status

    def test_erstes_ablegen_nach_dem_entfernen_nicht_wiederholbar(self):
        """Ein mitgeschnittenes erstes Ablegen (Nachweis an „keine Datei“) lässt sich nach dem Entfernen des Geräts nicht noch einmal einspielen,
        auch nicht nach einem Neustart (vermerkt im Datenordner). Eine neue Datei desselben Geräts geht weiter."""
        geraet = "00000000000000f8"
        name = sicherung.sync_name(geraet)
        s, _, roh = self.ablegen(geraet)
        mitgeschnitten = self.nachweis(name, roh)
        self.assertEqual(s, 200)
        self.assertEqual(self.loeschen(name, roh), 200)
        self.assertEqual(self.put(name, roh, mitgeschnitten)[0], 403)
        self.assertEqual(self.ablegen(geraet, erstellt="2027-02-03T10:00:00")[0], 200)


class NetzOhneWeiterleitung(unittest.TestCase):
    """Fund 08.12.2026 (Server 3): Synchronisieren mit dem eigenen Server, Kopplung und GitHub folgen keiner Weiterleitung. Sonst ginge eine Anfrage an einen
    fremden Rechner oder per ftp:// hinaus, und die Prüfung der Adresse beim Eintragen liefe ins Leere."""

    def setUp(self):
        """Zwei lokale Server: „eigen“ leitet jede Anfrage per 302 auf das Ziel in self.weiter um, „fremd“ zählt, ob es je angefragt wird."""
        import http.server
        test, self.fremd_anfragen, self.dienste = self, [], []

        class Eigen(http.server.BaseHTTPRequestHandler):
            """Antwortet auf alles mit 302 und Location self.weiter."""
            def log_message(self, *a):
                """Kein Protokoll in der Testausgabe."""

            def umleiten(self):
                """302 auf das gewählte Ziel, ohne Körper."""
                self.send_response(302)
                self.send_header("Location", test.weiter)
                self.send_header("Content-Length", "0")
                self.end_headers()
            do_GET = do_PUT = do_POST = do_DELETE = umleiten

        class Fremd(http.server.BaseHTTPRequestHandler):
            """Merkt sich jede Anfrage und antwortet mit leerer JSON-Liste."""
            def log_message(self, *a):
                """Kein Protokoll in der Testausgabe."""

            def do_GET(self):
                """Anfrage zählen, „[]“ zurück."""
                test.fremd_anfragen.append(self.path)
                self.send_response(200)
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"[]")
        for klasse in (Eigen, Fremd):
            dienst = http.server.ThreadingHTTPServer(("127.0.0.1", 0), klasse)
            threading.Thread(target=dienst.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
            self.dienste.append(dienst)
        self.eigen = f"http://127.0.0.1:{self.dienste[0].server_address[1]}"
        self.ziele = (f"http://localhost:{self.dienste[1].server_address[1]}/x", "ftp://localhost/x")

    def tearDown(self):
        """Beide Server beenden."""
        for dienst in self.dienste:
            dienst.shutdown()
            dienst.server_close()

    def test_netzziel_folgt_keiner_weiterleitung(self):
        """NetzZiel (eigener Server und Kopplung über _holen): eine 302 endet als Fehler, das Ziel der Weiterleitung sieht nie eine Anfrage."""
        for self.weiter in self.ziele:
            with self.subTest(ziel=self.weiter), self.assertRaises(OSError):
                sicherung.NetzZiel(self.eigen, warten=5)._holen("/koppeln")
        self.assertEqual(self.fremd_anfragen, [])

    def test_netz_anfrage_folgt_keiner_weiterleitung(self):
        """_netz_anfrage (Synchronisieren über GitHub): eine 302 kommt als Status zurück, ohne Inhalt und ohne Anfrage an das Ziel der Weiterleitung."""
        for self.weiter in self.ziele:
            with self.subTest(ziel=self.weiter):
                self.assertEqual(sicherung._netz_anfrage("GET", self.eigen + "/repos/x/y", {"Authorization": "Bearer t"}, None, 5), (302, b""))
        self.assertEqual(self.fremd_anfragen, [])


class SyncFundeServer0812(unittest.TestCase):
    """Server-Funde 08.12.2026 Nr. 15, 16, 19, 20 und 26 (Ablage, Sync, Sicherung): Kopplung je Absender, Geräte-Grenze erst nach dem Nachweis,
    Werkseinstellungen leeren erst zuletzt, Einstellungen erst ganz prüfen, eine Base64-Entpackung für alle Routen."""

    setUp = SynchronisierenImDienst.setUp
    js = SynchronisierenImDienst.js

    def put_8793(self, port: int, daten: bytes) -> int:
        """PUT /api/ablage/koppeln auf dem Anschluss der Freigabe wie ein anderes Gerät -> Status."""
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        try:
            koerper = json.dumps({"daten": base64.b64encode(daten).decode()}).encode()
            c.request("PUT", "/api/ablage/koppeln", body=koerper, headers={"Host": f"127.0.0.1:{port}", "Content-Type": "application/json"})
            r = c.getresponse()
            r.read()
            return r.status
        finally:
            c.close()

    def test_15_koppel_versuche_zaehlen_je_absender(self):
        """Ein Gerät im Netz verbraucht mit falschen Codes nur seine eigenen Versuche; der Code bleibt für das richtige Gerät gültig."""
        from routen import kopplung
        self.addCleanup(kopplung._kopplung.clear)
        kopplung._kopplung.update(paket=b"paket", schluessel=b"s" * 32, bis=time.monotonic() + 60, versuche={})
        with kopplung._KOPPEL_SCHLOSS:
            fremd = [kopplung.versuch_zaehlen("192.0.2.66") for _ in range(kopplung.KOPPEL_VERSUCHE + 1)]
            richtig = kopplung.versuch_zaehlen("192.0.2.5")
        self.assertEqual(fremd, [True] * kopplung.KOPPEL_VERSUCHE + [False])
        self.assertTrue(richtig)
        self.assertTrue(kopplung._kopplung)

    def test_15_koppel_absender_begrenzt(self):
        """Die Zahl der gemerkten Absender ist begrenzt: Ein Gerät mit vielen Adressen rät nicht beliebig oft."""
        from routen import kopplung
        self.addCleanup(kopplung._kopplung.clear)
        kopplung._kopplung.update(paket=b"paket", schluessel=b"s" * 32, bis=time.monotonic() + 60, versuche={})
        with kopplung._KOPPEL_SCHLOSS:
            erlaubt = [kopplung.versuch_zaehlen(f"192.0.2.{i}") for i in range(kopplung.KOPPEL_ABSENDER + 1)]
        self.assertEqual(erlaubt, [True] * kopplung.KOPPEL_ABSENDER + [False])

    def test_15_eigenes_paket_zurueck_beendet_die_kopplung_nicht(self):
        """Wer das Paket per GET holt und unverändert zurückschickt, koppelt nichts und beendet die Kopplung nicht."""
        from routen import kopplung
        self.addCleanup(kopplung._kopplung.clear)
        with unittest.mock.patch.object(sicherung, "RUNDEN", sicherung.RUNDEN_MIN):
            sicherung.passwort_setzen(self.ordner, "pruef-passwort-1")
        g = sicherung.geraet_lesen(self.ordner)
        anschluesse.freigabe_schalten(self.httpd.RequestHandlerClass, True, ausdruecklich=True, adresse="127.0.0.1")
        port = anschluesse._freigabe["dienst"].server_address[1]
        salz = b"k" * 16
        schluessel = sicherung.schluessel_ableiten("pruef-code", salz, sicherung.RUNDEN_MIN)
        paket = sicherung.packen(kopplung._koppel_inhalt(g), "kopplung", schluessel, salz, sicherung.RUNDEN_MIN, geraet=g["geraet"])
        kopplung._kopplung.update(paket=paket, schluessel=schluessel, bis=time.monotonic() + 60, versuche={})
        self.assertEqual(self.put_8793(port, paket), 400)
        self.assertEqual(kopplung._kopplung.get("paket"), paket)

    def test_20_vorhersehbare_fehler_vor_dem_ersten_schalten(self):
        """Android kennt keine Freigabe der Oberfläche: Die Anfrage scheitert, bevor 8793 öffnet (vorher war 8793 danach offen)."""
        with unittest.mock.patch.object(sicherung, "RUNDEN", sicherung.RUNDEN_MIN):
            sicherung.passwort_setzen(self.ordner, "pruef-passwort-1")
        with unittest.mock.patch.object(anschluesse, "netz_adresse", return_value="127.0.0.1"):
            status, _ = self.js("PUT", "/api/abgleich", {"geraet_name": "Neu", "freigabe": True, "oberflaeche": True})
        self.assertEqual(status, 400)
        self.assertIsNone(anschluesse._freigabe["dienst"])
        g = sicherung.geraet_lesen(self.ordner)
        self.assertFalse(g.get("freigabe"))
        self.assertNotEqual(g.get("geraet_name"), "Neu")

    def test_20_belegter_anschluss_nimmt_alles_zurueck(self):
        """8794 belegt: Fehler 400, und alles ist wie vorher: 8793 zu, Name, Freigabe, Oberfläche und Zugangsgeheimnis in geraet.json unverändert."""
        with unittest.mock.patch.object(sicherung, "RUNDEN", sicherung.RUNDEN_MIN):
            sicherung.passwort_setzen(self.ordner, "pruef-passwort-1")
        sicherung.geraet_aendern(self.ordner, oberflaeche_zugang="ab" * 16)
        with unittest.mock.patch.dict(os.environ, HO_PLATTFORM="desktop"), \
                unittest.mock.patch.object(anschluesse, "netz_adresse", return_value="127.0.0.1"), \
                unittest.mock.patch.object(routen_sync, "oberflaeche_schalten", side_effect=OSError("belegt")):
            status, antwort = self.js("PUT", "/api/abgleich", {"geraet_name": "Neu", "freigabe": True, "oberflaeche": True})
        self.assertEqual(status, 400, antwort)
        self.assertIn(str(anschluesse.OBERFLAECHE_PORT), antwort["fehler"])
        g = sicherung.geraet_lesen(self.ordner)
        self.assertNotEqual(g["geraet_name"], "Neu")
        self.assertIsNone(anschluesse._freigabe["dienst"])
        self.assertEqual((g["freigabe"], g["oberflaeche"], g["oberflaeche_zugang"]), (False, False, "ab" * 16))

    def werkseinstellungen_mit_fehler(self, ort, name):
        """Werkseinstellungen, bei denen „name“ in „ort“ scheitert -> (Status, Einträge danach)."""
        self.db.tag_setzen(date(2027, 3, 1), 480, 0, "", "")
        with unittest.mock.patch.object(routen_sync, "netz_ziel", return_value=None), unittest.mock.patch.object(routen_sync, "github_ziel", return_value=None), \
                unittest.mock.patch.object(ort, name, side_effect=OSError("nicht schreibbar")):
            status, _ = self.js("POST", "/api/werkseinstellungen", {"bestaetigt": True})
        return status, self.db.tage(2027)

    def test_19_werkseinstellungen_leeren_die_daten_erst_zuletzt(self):
        """Scheitert das Schließen eines Anschlusses oder das Zurücksetzen der Gerätedatei, sind die Einträge noch da (vorher schon gelöscht)."""
        for ort, name in ((anschluesse, "oberflaeche_schalten"), (anschluesse, "freigabe_schalten"), (sicherung, "geraet_zuruecksetzen")):
            with self.subTest(name=name):
                status, tage = self.werkseinstellungen_mit_fehler(ort, name)
                self.assertNotEqual(status, 200)
                self.assertTrue(tage, name)

    def test_19_scheitert_das_leeren_bleibt_die_geraetedatei(self):
        """Scheitert das Leeren der Datenbank, schreibt die Route geraet.json wie vorher zurück (Schlüssel, Server) und die Einträge bleiben."""
        with unittest.mock.patch.object(sicherung, "RUNDEN", sicherung.RUNDEN_MIN):
            sicherung.passwort_setzen(self.ordner, "pruef-passwort-1")
        sicherung.geraet_aendern(self.ordner, ablage_adresse="https://server.example", ablage_schluessel="s" * 43)
        vorher = sicherung.geraet_lesen(self.ordner)
        status, tage = self.werkseinstellungen_mit_fehler(self.db, "wiederherstellen")
        self.assertNotEqual(status, 200)
        self.assertTrue(tage)
        g = sicherung.geraet_lesen(self.ordner)
        self.assertEqual({k: g[k] for k in ("schluessel", "salz", "ablage_adresse", "ablage_schluessel", "abgleich_aus")},
                         {k: vorher[k] for k in ("schluessel", "salz", "ablage_adresse", "ablage_schluessel", "abgleich_aus")})

    def test_26_eine_base64_entpackung(self):
        """Fund 26: Alle Routen entpacken Base64 über einen Helfer (routen.eingabe.base64_lesen), nicht je Route eine Kopie."""
        from routen import eingabe
        self.assertEqual(eingabe.base64_lesen(base64.b64encode(b"abc").decode(), "daten"), b"abc")
        for wert in ("kein base64!", 5, ["x"]):
            with self.assertRaises(eingabe.Fehler) as f:
                eingabe.base64_lesen(wert, "daten")
            self.assertEqual(str(f.exception), "daten: Datei als Base64 erwartet")
        routen = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app", "routen")
        kopien = [n for n in os.listdir(routen) if n.endswith(".py") and n != "eingabe.py" and "b64decode" in pathlib.Path(routen, n).read_text(encoding="utf-8")]
        self.assertEqual(kopien, [])


class AblageGrenzeNachDemNachweis0812(unittest.TestCase):
    """Server-Fund 08.12.2026 Nr. 16: Die Meldung zur Geräte-Grenze kam vor dem Nachweis; Fremde erfuhren so von der Belegung.
    Ohne Sync-Passwort auf dem Server nimmt die Ablage nichts an (Entscheidung des Entwicklers 09.12.2026: wie 8793)."""
    setUp = AblageSchreibNachweis.setUp
    put, datei, nachweis = AblageSchreibNachweis.put, AblageSchreibNachweis.datei, AblageSchreibNachweis.nachweis
    liegt, roh_get = AblageSchreibNachweis.liegt, AblageSchreibNachweis.roh_get
    PASSWORT = AblageSchreibNachweis.PASSWORT

    def test_volle_ablage_meldet_fremden_nur_403(self):
        """Voll (Grenze 0): ohne Nachweis und mit leerem Inhalt nie der Text zur Grenze; mit gültigem Nachweis weiter die Grenze."""
        from routen import routen_ablage
        geraet = "00000000000000e1"
        name = sicherung.sync_name(geraet)
        roh, _ = self.datei(geraet)
        with mock.patch.object(routen_ablage, "ABLAGE_GERAETE", 0):
            ohne, leer, mit = self.put(name, roh, ""), self.put(name, b"", ""), self.put(name, roh, self.nachweis(name, roh))
        self.assertEqual((ohne[0], ohne[1].get("kennung")), (403, sicherung.NACHWEIS_KENNUNG))
        self.assertEqual(leer[0], 400)
        for s, a in (ohne, leer):
            self.assertNotIn("Geräte", a["fehler"])
        self.assertEqual(mit[0], 400)
        self.assertIn("Geräte", mit[1]["fehler"])

    def test_server_ohne_passwort_nimmt_nichts_an(self):
        """Entschieden 09.12.2026 (wie 8793): Server ohne Sync-Passwort nimmt nichts in die Ablage an, auch nicht mit leerem Nachweis."""
        sicherung.geraet_aendern(self.daten, salz="", schluessel="")
        geraet = "00000000000000e2"
        roh, _ = self.datei(geraet, passwort="egal-passwort")
        for nachweis in (None, "", "ab" * 32):
            s, a = self.put(sicherung.sync_name(geraet), roh, nachweis)
            self.assertEqual((s, a.get("kennung")), (403, sicherung.NACHWEIS_KENNUNG), nachweis)
            self.assertEqual(a["fehler"], sicherung.ABLAGE_OHNE_PASSWORT)     # die Web-App vom Server zeigt diesen Text selbst (grundlage.js)
        self.assertEqual(self.liegt(), [])

    def test_server_ohne_passwort_verraet_die_belegung_nicht(self):
        """Ohne Passwort und volle Ablage (Grenze 0): 403 des Nachweises, nie der Text zur Geräte-Grenze."""
        from routen import routen_ablage
        sicherung.geraet_aendern(self.daten, salz="", schluessel="")
        geraet = "00000000000000e3"
        roh, _ = self.datei(geraet, passwort="egal-passwort")
        with mock.patch.object(routen_ablage, "ABLAGE_GERAETE", 0):
            s, a = self.put(sicherung.sync_name(geraet), roh, "")
        self.assertEqual((s, a.get("kennung")), (403, sicherung.NACHWEIS_KENNUNG))
        self.assertNotIn("Geräte", a["fehler"])

    def test_server_ohne_passwort_gibt_keine_datei_heraus(self):
        """Die Liste antwortet ohne Ankündigung (kein Salz); eine vorhandene Datei gibt der Server seit 10.12.2026 (S2, Lese-Nachweis) ohne Passwort nicht heraus."""
        geraet = "00000000000000e4"
        name = sicherung.sync_name(geraet)
        roh, _ = self.datei(geraet)
        sicherung.OrdnerZiel(os.path.join(self.daten, "abgleich")).ablegen(name, roh)
        sicherung.geraet_aendern(self.daten, salz="", schluessel="")
        s, _, liste = self.roh_get("/api/ablage")
        self.assertEqual(s, 200)
        self.assertNotIn("nachweis", json.loads(liste))
        s, _, antwort = self.roh_get("/api/ablage/" + name)
        self.assertEqual((s, json.loads(antwort)["fehler"]), (403, sicherung.ABLAGE_OHNE_PASSWORT))

    def test_erstes_geraet_nach_passwort_am_server(self):
        """Einrichtung des ersten Geräts: Ohne Passwort am Server weist die Ablage ab und das Gerät sagt, dass dort erst ein Passwort fehlt
        (nicht „hier das Passwort eingeben“). Nach „Passwort festlegen“ am Server (POST /api/abgleich/passwort) legt dasselbe Passwort ab."""
        from daten import sync
        sicherung.geraet_aendern(self.daten, salz="", schluessel="")
        geraet = "00000000000000e5"
        name = sicherung.sync_name(geraet)
        roh, _ = self.datei(geraet, passwort=self.PASSWORT)
        ziel = sicherung.NetzZiel(self.adresse)
        ziel.sync_namen()
        with self.assertRaises(sicherung.NachweisFehler) as f:
            ziel.ablegen(name, roh)
        self.assertEqual(str(f.exception), sicherung.ABLAGE_OHNE_PASSWORT)
        self.assertEqual(self.liegt(), [])
        v = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
        v.request("POST", "/api/abgleich/passwort", json.dumps({"passwort": self.PASSWORT}), {"Content-Type": "application/json"})
        self.assertEqual(v.getresponse().status, 200)
        v.close()
        geraet_ordner = os.path.join(self.t.name, "geraet")
        os.makedirs(geraet_ordner)
        ziel.sync_namen()
        sync.schreib_schluessel_setzen(geraet_ordner, ziel, self.PASSWORT)
        ziel.ablegen(name, roh)
        self.assertEqual(self.liegt(), [name])


class AbleitungenJeLaufBegrenzt0812(unittest.TestCase):
    """Server-Fund 08.12.2026 Nr. 17: Fremde Dateien mit je eigenem Salz erzwangen je Datei eine PBKDF2-Rechnung (bis 1,2 Mio Runden).
    Je Lauf zählen nur Ableitungen, deren Probe scheitert; nach sync.ABLEITUNGEN_FEHL_MAX gilt jede weitere Datei mit unbekanntem Salz als gesperrt."""

    def kopf(self, passwort: str) -> dict:
        """Kopf einer Datei mit eigenem Salz, verschlüsselt mit dem Passwort."""
        salz = os.urandom(16)
        k = sicherung.schluessel_ableiten(passwort, salz, sicherung.RUNDEN_MIN)
        return sicherung.kopf_lesen(sicherung.packen(b"{}", "abgleich", k, salz, sicherung.RUNDEN_MIN, "00000000000000d1"))

    def test_fremde_salze_rechnen_hoechstens_die_grenze(self):
        g = {"salz": "00" * 16, "schluessel": "11" * 64, "fremde": {}}
        koepfe = [self.kopf("fremdes-passwort") for _ in range(sync.ABLEITUNGEN_FEHL_MAX + 3)]
        abgeleitet, echt = {}, sicherung.schluessel_ableiten
        with mock.patch.object(sicherung, "schluessel_ableiten", side_effect=echt) as rechnen:
            ergebnis = [sync._schluessel_fuer(g, k, "eigenes-passwort", abgeleitet, begrenzt=True) for k in koepfe]
        self.assertEqual(rechnen.call_count, sync.ABLEITUNGEN_FEHL_MAX)
        self.assertEqual(ergebnis, [(None, False)] * len(koepfe))

    def test_lauf_ueber_die_ablage_rechnet_hoechstens_die_grenze(self):
        """Ganzer Lauf (sync.synchronisieren) mit Ordner-Ziel: mehr fremde Dateien als die Grenze, je mit eigenem Salz; nur ABLEITUNGEN_FEHL_MAX
        Rechnungen, alle Dateien gesperrt. Restrisiko: Eine lesbare Datei hinter so vielen unlesbaren bleibt in jedem Lauf gesperrt."""
        t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(t.cleanup)
        ordner, ablage = os.path.join(t.name, "geraet"), os.path.join(t.name, "ablage")
        os.makedirs(ordner)
        os.makedirs(ablage)
        db = dbmod.Db(os.path.join(ordner, "z.db"), sicherung.geraet_lesen(ordner)["geraet"])
        with mock.patch.object(sicherung, "RUNDEN", sicherung.RUNDEN_MIN):
            sicherung.passwort_setzen(ordner, "eigenes-passwort")
        ziel = sicherung.OrdnerZiel(ablage, "lokal")
        zahl = sync.ABLEITUNGEN_FEHL_MAX + 2
        for i in range(zahl):
            salz = os.urandom(16)
            k = sicherung.schluessel_ableiten("fremdes-passwort", salz, sicherung.RUNDEN_MIN)
            geraet = f"{i + 1:016x}"
            ziel.ablegen(sicherung.sync_name(geraet), sicherung.packen(b"{}", "abgleich", k, salz, sicherung.RUNDEN_MIN, geraet))
        echt = sicherung.schluessel_ableiten
        with mock.patch.object(sicherung, "schluessel_ableiten", side_effect=echt) as rechnen:
            r = sync.synchronisieren(db, ordner, ziel, "eigenes-passwort")
        self.assertEqual(rechnen.call_count, sync.ABLEITUNGEN_FEHL_MAX)
        self.assertEqual(r["gesperrt"], zahl)

    def test_passende_salze_zaehlen_nicht(self):
        """Eigene Geräte mit eigenem Salz (Passwort stimmt) sperren sich nicht gegenseitig."""
        g = {"salz": "00" * 16, "schluessel": "11" * 64, "fremde": {}}
        koepfe = [self.kopf("eigenes-passwort") for _ in range(sync.ABLEITUNGEN_FEHL_MAX + 2)]
        abgeleitet = {}
        neu = [sync._schluessel_fuer(g, k, "eigenes-passwort", abgeleitet, begrenzt=True)[1] for k in koepfe]
        self.assertEqual(neu, [True] * len(koepfe))

    def test_ohne_grenze_fuer_das_salz_der_ablage(self):
        """Der Schlüssel zum angekündigten Salz der Ablage (Schreib-Nachweis) wird auch nach erschöpfter Grenze noch gerechnet."""
        g = {"salz": "00" * 16, "schluessel": "11" * 64, "fremde": {}}
        abgeleitet = {}
        for k in [self.kopf("fremdes-passwort") for _ in range(sync.ABLEITUNGEN_FEHL_MAX)]:
            sync._schluessel_fuer(g, k, "eigenes-passwort", abgeleitet, begrenzt=True)
        self.assertTrue(sync._schluessel_fuer(g, self.kopf("eigenes-passwort"), "eigenes-passwort", abgeleitet)[1])


class RatenlimitNurBei403(unittest.TestCase):
    """Sync-Fund 10 vom 08.12.2026: Nur eine 403 mit Ratenlimit-Kopfzeilen gilt als vorübergehend (429). Ein abgelehntes Token (401) bleibt ein
    Rechtefehler, auch wenn eine Gegenstelle Retry-After schickt; sonst versuchte die Automatik ein falsches Token immer wieder."""

    def test_401_bleibt(self):
        self.assertEqual(sicherung._ratenlimit(401, {"Retry-After": "1", "X-RateLimit-Remaining": "0"}.get), 401)

    def test_403_mit_rest_bleibt_rechtefehler(self):
        self.assertEqual(sicherung._ratenlimit(403, {"X-RateLimit-Remaining": "12"}.get), 403)


class SyncEinrichtungOhneGeheimnisse(unittest.TestCase):
    """Debugging 16.12.2026: Der Hinweis „Server ohne Sync-Passwort“ nennt weder Adresse noch Schlüssel; das Passwort aus Schritt 3 der Führung
    bleibt im Speicher der Seite (nie im Gerätespeicher des Browsers)."""

    def test_server_hinweis_ohne_adresse_und_schluessel(self):
        from routen import ziele
        from daten import sicherung
        from tests.test_syncfuehrung_debug import ADRESSE, FalschesZiel
        daten = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, daten, ignore_errors=True)
        with mock.patch.object(sicherung, "NetzZiel", FalschesZiel):
            felder, hinweis = ziele.ablage_einrichten(daten, ADRESSE)
        self.assertTrue(hinweis)
        self.assertNotIn("192.0.2", hinweis)
        self.assertNotIn("http", hinweis)
        for wert in felder.values():
            if wert:
                self.assertNotIn(str(wert), hinweis)

    def test_passwort_der_fuehrung_nie_im_speicher(self):
        text = webtext.lesen("seiten/sync.js")
        self.assertIn("SYNC_PW_FUEHRUNG", text)
        self.assertNotRegex(text, r"speicher\.s\([^)]*SYNC_PW_FUEHRUNG")
        self.assertNotRegex(text, r"(localStorage|sessionStorage)[^\n]*SYNC_PW_FUEHRUNG")



class SyncKernPruefwege1612(unittest.TestCase):
    """Sync-Kern 16.12.2026: neue Prüfwege. Nur eine angenommene Datei macht die Automatik fällig (eine abgewiesene nie); gleiche Sätze dürfen
    die Prüfung nur überspringen, wenn sie Zeichen für Zeichen gleich sind; die gemerkte GitHub-Liste trägt das Token nicht; zu große Regeln
    kommen als verständliche Meldung ohne interne Einzelheiten."""

    setUp, put, datei = AblageSchreibNachweis.setUp, AblageSchreibNachweis.put, AblageSchreibNachweis.datei
    PASSWORT = AblageSchreibNachweis.PASSWORT

    def eingang(self) -> set:
        """Ziel-Kennungen mit gemeldetem Eingang."""
        return set(sync._EINGANG)

    def test_abgewiesene_datei_macht_nichts_faellig(self):
        sync._EINGANG.clear()
        self.addCleanup(sync._EINGANG.clear)
        geraet = "00000000000000c1"
        roh, _ = self.datei(geraet, passwort="ein-fremdes-passwort")
        self.assertEqual(self.put(sicherung.sync_name(geraet), roh, "0" * 64)[0], 403)
        self.assertEqual(self.put("abgleich-kaputt.zsich", roh, "0" * 64)[0], 404)
        self.assertEqual(self.eingang(), set())

    def test_angenommene_datei_macht_faellig(self):
        sync._EINGANG.clear()
        self.addCleanup(sync._EINGANG.clear)
        geraet = "00000000000000c2"
        name = sicherung.sync_name(geraet)
        roh, _ = self.datei(geraet)
        g = sicherung.geraet_lesen(self.daten)
        nachweis = sicherung.schreib_nachweis(bytes.fromhex(g["schluessel"]), bytes.fromhex(g["salz"]), name, roh, "")
        self.assertEqual(self.put(name, roh, nachweis), (200, {"ok": True}))
        self.assertEqual(self.eingang(), {(self.daten, sync.ORDNER_SCHLUESSEL)})

    def test_gleicher_satz_mit_zusatzfeld_wird_geprueft(self):
        """Ein Satz mit einem zusätzlichen Feld ist nicht „gleich“: Die Datei wird wie bisher als ungültig abgelehnt."""
        self.db.tag_setzen(date(2033, 5, 2), 240, 0, "", "")
        d = json.loads(sync.paket(self.db))
        d["saetze"][0]["boese"] = 1
        with self.assertRaises(sync.SyncFehler):
            sync._paket_lesen(json.dumps(d).encode(), self.db.saetze())

    def test_gemerkte_github_liste_ohne_token(self):
        token = "github_pat_" + "x" * 30
        ziel = sicherung.GitHubZiel("ich/daten", token)
        self.addCleanup(sicherung._GITHUB_LISTEN.clear)
        antwort = lambda *a, **k: (a[5].__setitem__(sicherung.ETAG, '"e1"') if a[5] is not None else None, (200, b"[]"))[1]
        with mock.patch.object(sicherung, "_netz_anfrage", side_effect=antwort):
            ziel.sync_namen()
        self.assertTrue(sicherung._GITHUB_LISTEN)
        self.assertNotIn(token, repr(sicherung._GITHUB_LISTEN))

    def test_zu_grosse_regeln_als_meldung(self):
        from routen.eingabe import Fehler
        from routen.routen_einstellungen import EinstellungenRouten
        with mock.patch.object(konfig, "speichern", side_effect=konfig.KonfigFehler(konfig.REGELN_ZU_LANG)), self.assertRaises(Fehler) as fall:
            EinstellungenRouten._regeln_speichern(mock.Mock(), self.db, lambda: konfig.aendern({"urlaub_tage": 28}))
        self.assertEqual(str(fall.exception), konfig.REGELN_ZU_LANG)


class NurServerGiltAlsEingerichtet(MitDienstK2):
    """Fund uhrsync 16.12.2026 (Befund 2): Am Desktop mit nur eingetragenem eigenem Server (oder nur GitHub) meldet GET /api/abgleich
    sync_eingerichtet, damit die App beim Zurückkehren synchronisiert und „Zu tun“ keine Mahnung zur Sicherung zeigt. „ziel“ bleibt der Ordner.
    Ohne Ziel bleibt alles aus; POST /abgleich/jetzt mit automatik scheitert bei unerreichbarem Server nicht mit 400."""

    def stand(self, **geraet) -> dict:
        """GET /api/abgleich am Desktop nach dem Eintragen von geraet in die Gerätedatei."""
        sicherung.geraet_aendern(self.ordner, **geraet)
        with unittest.mock.patch.dict(os.environ, HO_PLATTFORM="desktop"):
            s, r = self.js("GET", "/api/abgleich")
        self.assertEqual(s, 200, r)
        return r

    def test_nur_server(self):
        r = self.stand(ablage_adresse="https://server.example", ablage_schluessel="s" * 43)
        self.assertEqual((r["sync_eingerichtet"], r["ziel"]["eingerichtet"]), (True, False), r)
        self.assertNotIn("s" * 43, json.dumps(r))

    def test_nur_github(self):
        self.assertIs(self.stand(github_repo="beispiel/sync", github_token="t" * 40)["sync_eingerichtet"], True)

    def test_ohne_ziel_aus(self):
        r = self.stand()
        self.assertEqual((r["sync_eingerichtet"], r["ziel"]["eingerichtet"]), (False, False), r)

    def test_zurueckkehren_mit_totem_server_still(self):
        sicherung.passwort_setzen(self.ordner, "Sync-Test-2033")
        sicherung.geraet_aendern(self.ordner, ablage_adresse="http://127.0.0.1:9")
        with unittest.mock.patch.dict(os.environ, HO_PLATTFORM="desktop"):
            status, b = self.roh("POST", "/api/abgleich/jetzt", {"automatik": True})
        self.assertEqual(status, 200, b)
        self.assertNotIn(b"Traceback", b)
        self.assertIs(json.loads(b)["sync_eingerichtet"], True)    # die eingetragene Adresse zeigt der Desktop ohnehin selbst an


if __name__ == "__main__":
    unittest.main()
