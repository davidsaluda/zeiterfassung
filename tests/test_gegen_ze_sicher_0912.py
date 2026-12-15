# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Team T5 „Sicherheit ohne Protokolländerung“ (Plan 09.12.2026, Punkte S4, S6, S8, S9, S11, S12, S13, S17, S19), unabhängig vom Bauteam
geschrieben: Sie prüfen nur über die echten Einstiege (tausch_starten, passwort_setzen, dienst, synchronisieren, HTTP-Routen, Quelltext der Hülle).
Nur Wegwerf-Ordner, nur 127.0.0.1, alle Werte erfunden, keine echte Datenbank, kein Netz nach außen."""
import base64
import contextlib
import hashlib
import http.client
import io
import json
import os
import re
import shutil
import sqlite3
import tempfile
import unittest
import zipfile
from datetime import datetime, timedelta
from unittest import mock

import desktop
import server
from daten import konfig, protokoll, sicherung, sync, update
from daten.db import Db
from routen import anschluesse, kopplung
from tests import testhilfen, vorlage
from tests.speicherziel import TestZiel
from tests.test_anmeldedienst import KleinBasis, anmeldedienst
from tests.test_sicherheit_android import HAUPT, _block, _lesen, _ohne_kommentare
from tests.test_gegen_ze_update_windows_0812 import RFC_GEHEIM, ed_signieren   # nicht werkzeuge/bauen/signieren: läuft auch in der Weitergabe

STAMM = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
MARKE = "Marke-Arzttermin-7f3q"                     # erfundener Text, der nie ins Protokoll gehören darf
NEU, ALT = "20280229.2359", "20271231.2359"         # Schalttag und Jahreswechsel als Versionen
CODE_FRIST_S = 72 * 3600                            # Auftrag S6: Einmal-Code gilt 72 Stunden
KOPPEL_ABRUFE = 3                                   # Auftrag S11: GET je Code höchstens 3 Mal
HSTS = "max-age=31536000"                           # Auftrag S12
BRUECKE_MIN = 9                                     # so viele @JavascriptInterface-Methoden hat die Hülle heute (Schleife nie leer)
PASSWORT = "Nur-ein-Test-2033"


def zip_bytes(eintraege) -> bytes:
    """Zip aus (Name, Inhalt)."""
    puffer = io.BytesIO()
    with zipfile.ZipFile(puffer, "w") as z:
        for name, inhalt in eintraege:
            z.writestr(name, inhalt)
    return puffer.getvalue()


GUT = (("Zeiterfassung/Zeiterfassung.exe", "neu"), ("Zeiterfassung/_internal/a.txt", "a"))
BOESE = GUT + (("Zeiterfassung/boese.txt", "untergeschoben"),)


# --- S4: Windows-Update prüft die Signatur direkt vor dem Entpacken ------------------------------------------------------------

class S4SignaturVorDemEntpacken(unittest.TestCase):
    """desktop.tausch_starten installiert nur ein Paket, dessen Ed25519-Signatur unmittelbar davor stimmt, und entpackt genau den geprüften Inhalt."""

    def setUp(self):
        """App- und Datenordner mit Paket, update_bereit mit passender Größe und SHA-256, eigene Version ALT, Prüfschlüssel statt des echten."""
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.app, self.daten = os.path.join(t.name, "Programme", "Zeiterfassung"), os.path.join(t.name, "daten")
        os.makedirs(self.app)
        os.makedirs(os.path.join(self.daten, update.ORDNER))
        self.paket = os.path.join(self.daten, update.ORDNER, update.DATEIEN["desktop"])
        self.roh = zip_bytes(GUT)
        with open(self.paket, "wb") as f:
            f.write(self.roh)
        sqlite3.connect(os.path.join(self.daten, desktop.DATENBANK)).close()
        for ziel, name, wert in ((update, "VERSION", ALT), (update, "OEFFENTLICH", update.PRUEF_OEFFENTLICH)):
            p = mock.patch.object(ziel, name, wert)
            p.start()
            self.addCleanup(p.stop)
        self.gestartet = []

    def bereit(self, **mehr):
        """update_bereit wie nach einem geprüften Download, ergänzt um mehr."""
        sha = hashlib.sha256(self.roh).hexdigest()
        sicherung.geraet_aendern(self.daten, update_bereit={"version": NEU, "datei": update.DATEIEN["desktop"], "sha256": sha,
                                                            "groesse": len(self.roh), **mehr})

    def echte_sig(self) -> str:
        """Base64 der Signatur mit dem öffentlichen Prüfschlüssel (RFC 8032, nur Tests) über Version, Datei und SHA-256."""
        sha = hashlib.sha256(self.roh).hexdigest()
        return base64.b64encode(ed_signieren(RFC_GEHEIM, update.nachricht(NEU, update.DATEIEN["desktop"], sha))).decode()

    def start(self, befehl, umgebung=None):
        """Merkt den Aufruf statt ein Programm zu starten."""
        self.gestartet.append(befehl)
        return mock.Mock(pid=1)

    def abgelehnt(self):
        """Erwartet: kein Hilfsprogramm, kein .neu, Version abgelehnt mit dem Text „signatur“."""
        self.assertFalse(desktop.tausch_starten(self.daten, self.app, starten=self.start))
        self.assertEqual(self.gestartet, [])
        self.assertFalse(os.path.exists(self.app + desktop.NEU))
        g = sicherung.geraet_lesen(self.daten)
        self.assertEqual((g["update_abgelehnt"], g["update_fehler"], g["update_bereit"]), (NEU, update.FEHLER["signatur"], None))

    def test_ohne_signatur_kein_tausch(self):
        """Wer in den Datenordner schreiben kann, trägt SHA-256 und höhere Version ein: ohne Signatur kein Tausch (rot bis S4). Ein Eintrag ohne
        Feld „sig“ stammt sonst von einer älteren Fassung: Die Version bleibt erlaubt, die App lädt sie samt Signatur neu (Nacharbeit Runde 1)."""
        self.bereit()
        self.assertFalse(desktop.tausch_starten(self.daten, self.app, starten=self.start))
        self.assertEqual(self.gestartet, [])
        self.assertFalse(os.path.exists(self.app + desktop.NEU))
        g = sicherung.geraet_lesen(self.daten)
        self.assertEqual((g["update_abgelehnt"], g["update_fehler"], g["update_bereit"]), ("", update.FEHLER["tausch"], None))

    def test_falsche_signatur_kein_tausch(self):
        """64 Byte, die keine Signatur zu diesem Paket sind."""
        self.bereit(sig=base64.b64encode(b"\1" * 64).decode())
        self.abgelehnt()

    def test_signatur_einer_anderen_version_kein_tausch(self):
        """Die Signatur bindet die Version: eine echte Signatur zur Vorgängerversion passt nicht (kein Zurückspielen unter neuer Nummer)."""
        sha = hashlib.sha256(self.roh).hexdigest()
        alt = ed_signieren(RFC_GEHEIM, update.nachricht(ALT, update.DATEIEN["desktop"], sha))
        self.bereit(sig=base64.b64encode(alt).decode())
        self.abgelehnt()

    def test_beschaedigtes_paket_wird_neu_geladen(self):
        """Nacharbeit S4: Gleiche Größe, anderer Inhalt (etwa beschädigt): kein Tausch, das Paket fällt weg, die Version bleibt erlaubt (neu laden).
        Deshalb prüft tausch_starten SHA-256 schon in update.bereit und nicht erst in gepruefter_inhalt (das sperrte die Version)."""
        self.bereit(sig=self.echte_sig())
        with open(self.paket, "r+b") as f:
            f.write(b"X")
        self.assertFalse(desktop.tausch_starten(self.daten, self.app, starten=self.start))
        self.assertEqual(self.gestartet, [])
        g = sicherung.geraet_lesen(self.daten)
        self.assertEqual((g.get("update_abgelehnt", ""), g["update_bereit"]), ("", None))

    def test_echte_signatur_tauscht(self):
        """Wächter: Mit gültiger Signatur in update_bereit (Feld „sig“, Base64 wie die .sig-Datei) läuft der Tausch wie bisher."""
        self.bereit(sig=self.echte_sig())
        self.assertTrue(desktop.tausch_starten(self.daten, self.app, starten=self.start))
        self.assertTrue(os.path.isfile(os.path.join(self.app + desktop.NEU, desktop.EXE)))

    def test_entpackt_den_geprueften_inhalt(self):
        """TOCTOU: Wird die Datei nach der Prüfung ersetzt (hier genau beim Öffnen der Zip über ihren Pfad), darf der fremde Inhalt nicht
        nach .neu gelangen. Erlaubt: aus dem Speicher bzw. einer gesperrten Kopie entpacken oder ablehnen (rot bis S4)."""
        self.bereit(sig=self.echte_sig())
        echt = zipfile.ZipFile

        def tauschen_beim_oeffnen(datei, *a, **k):
            """Ersetzt das Paket auf der Platte, sobald jemand es über seinen Pfad als Zip öffnet."""
            if isinstance(datei, (str, os.PathLike)) and os.path.abspath(datei) == os.path.abspath(self.paket):
                with contextlib.suppress(OSError):          # gesperrt: dann kann es auch niemand anderes tauschen
                    with open(self.paket, "wb") as f:
                        f.write(zip_bytes(BOESE))
            return echt(datei, *a, **k)
        with mock.patch.object(zipfile, "ZipFile", tauschen_beim_oeffnen):
            desktop.tausch_starten(self.daten, self.app, starten=self.start)
        self.assertFalse(os.path.exists(os.path.join(self.app + desktop.NEU, "boese.txt")))


# --- S6: Einmal-Code mit Ablauf, nie im Klartext im Dienst-Log ------------------------------------------------------------------

class S6EinmalCodeFrist(KleinBasis):
    """Ein Einmal-Code gilt 72 Stunden ab dem Erzeugen; danach ist er falsch wie ein falsches Passwort."""

    START = datetime(2028, 2, 27, 23, 30).timestamp()    # über den Schalttag 29.02.2028 und Mitternacht hinweg

    def offen(self, uhr) -> tuple:
        """Person mit Passwort, zurückgesetzt mit frischem Einmal-Code zur Zeit uhr[0]. -> (ID, Code)."""
        kennung = self.anlegen("anna")
        code, einmal_hash = anmeldedienst.einmal_code()
        with mock.patch("time.time", side_effect=lambda: uhr[0]):
            anmeldedienst.passwort_oeffnen(self.liste, kennung, einmal_hash)
        return kennung, code

    def setzen(self, uhr, kennung, code):
        """Passwort beim ersten Anmelden festlegen zur Zeit uhr[0]."""
        with mock.patch("time.time", side_effect=lambda: uhr[0]):
            return anmeldedienst.passwort_setzen(self.liste, kennung, "Neues-Passwort-2028", runden=1000, nur_offen=True, code=code)

    def test_kurz_vor_ablauf_gilt_der_code(self):
        uhr = [self.START]
        kennung, code = self.offen(uhr)
        uhr[0] = self.START + CODE_FRIST_S - 60
        self.assertNotIn("passwort_offen", self.setzen(uhr, kennung, code))

    def test_nach_ablauf_ist_der_code_falsch(self):
        """Rot bis S6: Der Code gilt heute ewig."""
        uhr = [self.START]
        kennung, code = self.offen(uhr)
        uhr[0] = self.START + CODE_FRIST_S + 60
        with self.assertRaises(anmeldedienst.CodeFalsch) as f:
            self.setzen(uhr, kennung, code)
        self.assertEqual(str(f.exception), anmeldedienst.TEXT_FALSCH)        # kein Hinweis „abgelaufen“, der Konten verrät
        person = next(p for p in anmeldedienst.personen_lesen(self.liste) if p["kennung"] == kennung)
        self.assertTrue(person.get("passwort_offen"))                         # nichts festgelegt

    def test_falscher_code_bleibt_falsch(self):
        """Wächter: Innerhalb der Frist ist ein anderer Code weiter falsch, auch 0 Minuten nach dem Erzeugen."""
        uhr = [self.START]
        kennung, _ = self.offen(uhr)
        with self.assertRaises(anmeldedienst.CodeFalsch):
            self.setzen(uhr, kennung, "falsch-falsch-123")


class S6KeinCodeImDienstLog(unittest.TestCase):
    """Der Start (dienst) schreibt bei Übernahme und Nachtrag keinen Einmal-Code ins Log (stdout = Docker-Log)."""

    def setUp(self):
        """Ordner für Liste, Übernahme und Personen; eine offene Person einer älteren Fassung ohne Einmal-Code."""
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.pfad = anmeldedienst.personen_datei(self.tmp)
        self.alt, self.personen = os.path.join(self.tmp, "uebernahme"), os.path.join(self.tmp, "personen")
        os.makedirs(self.personen)
        anmeldedienst.person_anlegen(self.pfad, "bert", os.path.join(self.personen, "bert"), None, port=50001, runden=1000)

    def test_start_nennt_keinen_code(self):
        """Rot bis S6: die Meldungen von Übernahme und Nachtrag enthielten den Code."""
        umgebung = {"ANMELDEDIENST_UEBERNAHME": f"anna={self.alt}/anna", "ANMELDEDIENST_PERSONEN": self.personen}
        with mock.patch.dict(os.environ, umgebung), mock.patch.object(anmeldedienst, "UEBERNAHME_VORGABE", self.alt), \
                mock.patch.object(anmeldedienst, "Anmeldedienst", side_effect=RuntimeError("Halt")), \
                contextlib.redirect_stdout(io.StringIO()) as aus, contextlib.redirect_stderr(io.StringIO()) as fehler:
            with self.assertRaises(RuntimeError):
                anmeldedienst.dienst(self.tmp)
        hashes = {p["einmal_hash"] for p in anmeldedienst.personen_lesen(self.pfad) if p.get("einmal_hash")}
        self.assertEqual(sorted(p["benutzer"] for p in anmeldedienst.personen_lesen(self.pfad)), ["anna", "bert"])
        log = aus.getvalue() + fehler.getvalue()
        verraten = [t for t in re.findall(r"[A-Za-z0-9_-]{8,}", log) if anmeldedienst.schluessel_hash(t) in hashes]
        self.assertEqual(verraten, [])


# --- S8: Sync-Datei an Namen und Gerät gebunden, alter Stand ändert den Gerätezustand nicht --------------------------------------

class S8SyncDateiGebunden(unittest.TestCase):
    """Zwei Geräte an einem Ziel im Speicher; der Betreiber des Ziels benennt Dateien um oder spielt alte ein. Das Format bleibt gleich."""

    FREMD = "c" * 16
    SPAET = datetime(2033, 12, 31, 23, 59, 59)           # Jahreswechsel und Mitternacht als Zeitstempel im Kopf

    def setUp(self):
        """Schnelle Schlüssel-Runden, Geräte a und b, beide zweimal synchronisiert."""
        runden, sicherung.RUNDEN = sicherung.RUNDEN, sicherung.RUNDEN_MIN
        self.addCleanup(setattr, sicherung, "RUNDEN", runden)
        self.addCleanup(konfig.zuruecksetzen)
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.ziel = TestZiel("drive")
        (self.a, self.oa), (self.b, self.ob) = (testhilfen.geraet_anlegen(t.name, n, PASSWORT, "zeiterfassung.db") for n in ("a", "b"))
        for _ in range(2):
            sync.synchronisieren(self.a, self.oa, self.ziel, PASSWORT)
            sync.synchronisieren(self.b, self.ob, self.ziel, PASSWORT)
        self.datei_a = sicherung.sync_name(sicherung.geraet_lesen(self.oa)["geraet"])

    def aktiv_weg_bei_b(self) -> tuple:
        """(aktive, abgemeldete) Geräte aus Sicht von b."""
        return sync.zaehlen(sicherung.geraet_lesen(self.ob))

    def test_umbenannte_datei_zaehlt_nicht_als_geraet(self):
        """Datei von a unter dem Namen eines anderen Geräts: kein neues Gerät in Liste und Zählung (rot bis S8)."""
        fremd = sicherung.sync_name(self.FREMD)
        self.ziel.dateien[fremd] = self.ziel.dateien[self.datei_a]
        sync.synchronisieren(self.b, self.ob, self.ziel)
        g = sicherung.geraet_lesen(self.ob)
        self.assertNotIn(fremd, g["sync_geraete"])
        self.assertNotIn(fremd, self.aktiv_weg_bei_b()[0] | self.aktiv_weg_bei_b()[1])
        self.assertIn(self.datei_a, self.aktiv_weg_bei_b()[0])                  # das echte Gerät bleibt

    def test_alte_abmeldung_aendert_den_zustand_nicht(self):
        """a meldet sich ab (Kopf 31.12. 23:59:59), schaltet wieder ein (01.01. 00:00:00). Spielt der Betreiber die alte Abmeldung ein,
        bleibt a für b aktiv, und b schaltet sich nicht „allein übrig“ ab (rot bis S8)."""
        sync.modul_setzen(self.oa, True)
        sync.synchronisieren(self.a, self.oa, self.ziel, jetzt=self.SPAET)
        alte_abmeldung = self.ziel.dateien[self.datei_a]
        sync.modul_setzen(self.oa, False)
        sync.synchronisieren(self.a, self.oa, self.ziel, jetzt=self.SPAET + timedelta(seconds=1))
        sync.synchronisieren(self.b, self.ob, self.ziel)
        self.assertIn(self.datei_a, self.aktiv_weg_bei_b()[0])
        erstellt = sicherung.geraet_lesen(self.ob)["sync_geraete"][self.datei_a]["erstellt"]
        self.ziel.dateien[self.datei_a] = alte_abmeldung
        sync.synchronisieren(self.b, self.ob, self.ziel)
        aktiv, weg = self.aktiv_weg_bei_b()
        self.assertIn(self.datei_a, aktiv)
        self.assertNotIn(self.datei_a, weg)
        g = sicherung.geraet_lesen(self.ob)
        self.assertFalse(g["abgleich_aus"])
        self.assertEqual(g["sync_geraete"][self.datei_a]["erstellt"], erstellt)

    def test_neuer_stand_in_derselben_sekunde_kommt_an(self):
        """Wächter: Zwei Stände von a mit gleichem Zeitstempel im Kopf; der zweite Eintrag kommt bei b an (Einträge über ihre Fassungen)."""
        tag = datetime(2033, 5, 2).date()
        for minuten in (100, 200):
            self.a.tag_setzen(tag, minuten, 0, "", "")
            sync.synchronisieren(self.a, self.oa, self.ziel, jetzt=self.SPAET)
            sync.synchronisieren(self.b, self.ob, self.ziel)
        self.assertEqual(self.b.saetze()[("tag", tag.isoformat())]["wert"]["ho"], 200)

    def test_format_bleibt(self):
        """Wächter: Kein Formatwechsel (Auftrag „Sync-Format NICHT ändern“): Kopf mit denselben Feldern, Name wie bisher."""
        self.assertEqual(sorted(sicherung.auspacken(self.ziel.dateien[self.datei_a], schluessel=bytes.fromhex(
            sicherung.geraet_lesen(self.oa)["schluessel"]))[0]), ["app", "art", "erstellt", "geraet"])
        self.assertTrue(sicherung.SYNC_NAME.fullmatch(self.datei_a))


# --- S9: Protokoll ohne Meldungstext und Eingaben, voll nur mit HO_DEBUG=1 ------------------------------------------------------

class S9ProtokollOhneEingaben(unittest.TestCase):
    """Interne Fehler mit einer Marke im Meldungstext: Ins Protokoll kommen Typ und Routenmuster, nie die Marke und nie das Datum aus dem Pfad."""

    def setUp(self):
        """Eigener Dienst mit leerer Datenbank; Drossel des Protokolls leer (sonst bliebe die Ausgabe aus und der Test wäre grundlos grün)."""
        vorlage.server_starten(self)
        protokoll.zuruecksetzen()
        self.addCleanup(protokoll.zuruecksetzen)
        umgebung = mock.patch.dict(os.environ)
        umgebung.start()
        self.addCleanup(umgebung.stop)
        os.environ.pop("HO_DEBUG", None)

    def ausgabe(self, stelle, fehler, methode, pfad, daten=None) -> tuple:
        """Anfrage, während stelle fehler wirft. -> (Status, Körper, Protokoll-Text)."""
        with mock.patch(stelle, side_effect=fehler), contextlib.redirect_stdout(io.StringIO()) as aus:
            c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
            try:
                c.request(methode, pfad, body=json.dumps(daten).encode() if daten is not None else None, headers={"Content-Type": "application/json"})
                r = c.getresponse()
                status, koerper = r.status, r.read().decode("utf-8")
            finally:
                c.close()
        return status, koerper, aus.getvalue()

    def pruefen(self, status_erwartet, stelle, fehler, methode="GET", pfad="/api/woche/2031/2", daten=None):
        """Status wie erwartet; Typ steht im Protokoll; weder Marke noch Datum im Protokoll oder in der Antwort."""
        status, koerper, log = self.ausgabe(stelle, fehler, methode, pfad, daten)
        self.assertEqual(status, status_erwartet)
        self.assertIn(type(fehler).__name__, log)                             # es wurde wirklich protokolliert
        self.assertNotIn(MARKE, log)
        self.assertNotIn("2031/2", log)
        self.assertNotIn(MARKE, koerper)

    def test_interner_fehler_500(self):
        """Rot bis S9: heute {e!r} und der volle Pfad."""
        self.pruefen(500, "kern.bericht.woche", ValueError(f"Notiz {MARKE}"))

    def test_speicherfehler_503(self):
        self.pruefen(503, "kern.bericht.woche", sqlite3.OperationalError(f"Datei /{MARKE}/zeiterfassung.db"))

    def test_eingabefehler_400_beim_schreiben(self):
        tag = {"datum": "2031-01-13", "art": "", "kommen": "08:00", "gehen": "16:00", "pause": "00:30", "ort": "ho", "notiz": MARKE}
        status, koerper, log = self.ausgabe("kern.regeln.arbeitszeit", ValueError(MARKE), "PUT", "/api/tag", tag)
        self.assertEqual(status, 400)
        self.assertIn("ValueError", log)
        self.assertNotIn(MARKE, log + koerper)

    def test_mit_ho_debug_voll(self):
        """Wächter für die Fehlersuche: Mit HO_DEBUG=1 steht der volle Text im Protokoll (nie in der Antwort)."""
        os.environ["HO_DEBUG"] = "1"
        status, koerper, log = self.ausgabe("kern.bericht.woche", ValueError(f"Notiz {MARKE}"), "GET", "/api/woche/2031/2")
        self.assertEqual(status, 500)
        self.assertIn(MARKE, log)
        self.assertNotIn(MARKE, koerper)


class S9FehlerTextOhnePfadMitKette(unittest.TestCase):
    """Nacharbeit S9: fehler_text nennt nur den Dateinamen (der volle Pfad trüge das Benutzerverzeichnis) und auch verkettete Fehler, beides ohne Text."""

    def setUp(self):
        """HO_DEBUG aus."""
        umgebung = mock.patch.dict(os.environ)
        umgebung.start()
        self.addCleanup(umgebung.stop)
        os.environ.pop("HO_DEBUG", None)

    @staticmethod
    def gefangen():
        """KeyError aus einem ValueError (verkettet mit from), beide mit der Marke. -> der äußere Fehler."""
        try:
            try:
                raise ValueError(MARKE)
            except ValueError as innen:
                raise KeyError(MARKE) from innen
        except KeyError as e:
            return e

    def test_nur_dateiname(self):
        """Kein Ordner vor dem Dateinamen der Testdatei."""
        text = protokoll.fehler_text(self.gefangen())
        self.assertIn('"test_gegen_ze_sicher_0912.py"', text)
        self.assertNotIn(os.path.dirname(os.path.abspath(__file__)), text)

    def test_kette_ohne_text(self):
        """Der Auslöser steht mit Art und Stelle darin, die Marke nie."""
        text = protokoll.fehler_text(self.gefangen())
        self.assertIn("ValueError", text)
        self.assertIn("KeyError", text)
        self.assertNotIn(MARKE, text)


class S9SyncUndWiederherstellenOhneText(unittest.TestCase):
    """Sync-Fehler (fehlertext) und abgelehntes Wiederherstellen (db.py) schreiben ebenfalls nur den Typ."""

    def setUp(self):
        """Drossel leer, HO_DEBUG aus."""
        protokoll.zuruecksetzen()
        self.addCleanup(protokoll.zuruecksetzen)
        umgebung = mock.patch.dict(os.environ)
        umgebung.start()
        self.addCleanup(umgebung.stop)
        os.environ.pop("HO_DEBUG", None)

    def test_sync_fehlertext(self):
        """Rot bis S9: heute „Synchronisieren: {e!r}“."""
        with contextlib.redirect_stdout(io.StringIO()) as aus:
            self.assertEqual(sync.fehlertext(ValueError(MARKE)), sync.SYNC_FEHLER)
        self.assertIn("ValueError", aus.getvalue())
        self.assertNotIn(MARKE, aus.getvalue())

    def test_wiederherstellen_abgelehnt(self):
        """Rot bis S9: heute „Wiederherstellen abgelehnt: {e!r}“."""
        t = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, t, True)
        db, quelle = Db(os.path.join(t, "bestand.db")), Db(os.path.join(t, "quelle.db"))
        self.addCleanup(konfig.zuruecksetzen)
        with mock.patch.object(Db, "_eingespielt_umstellen", side_effect=ValueError(MARKE)), contextlib.redirect_stdout(io.StringIO()) as aus:
            with contextlib.suppress(Exception):
                db.wiederherstellen(quelle.pfad, os.path.join(t, "sicherung"))
        self.assertIn("ValueError", aus.getvalue())
        self.assertNotIn(MARKE, aus.getvalue())


# --- S11: Kopplungspaket je Code höchstens 3 Mal ------------------------------------------------------------------------------

class S11KoppelnAbrufeBegrenzt(unittest.TestCase):
    """GET /api/ablage/koppeln auf dem freigegebenen Anschluss liefert das Paket je Code höchstens KOPPEL_ABRUFE Mal."""

    def setUp(self):
        """Wegwerf-Ordner mit Sync-Schlüssel, Netz = 127.0.0.1, Anschluss 8793 auf einem freien Port."""
        t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(t.cleanup)
        self.ordner = t.name
        for p in (mock.patch.dict(anschluesse._freigabe, {"dienst": None, "handler": None}), mock.patch.dict(os.environ, HO_PLATTFORM="desktop"),
                  mock.patch.object(anschluesse, "netz_adresse", return_value="127.0.0.1"),
                  mock.patch.object(anschluesse, "eigene_adressen", return_value=["127.0.0.1"])):
            p.start()
            self.addCleanup(p.stop)
        port, anschluesse.FREIGABE_PORT = anschluesse.FREIGABE_PORT, 0
        self.addCleanup(setattr, anschluesse, "FREIGABE_PORT", port)
        self.addCleanup(anschluesse.freigabe_schalten, None, False)
        self.addCleanup(kopplung._kopplung.clear)
        sicherung.geraet_aendern(self.ordner, salz="00" * 16, schluessel="11" * 32)
        self.handler = server.handler_erstellen(self.ordner, "")[0]

    def starten(self):
        """Neuer Code wie über „Gerät koppeln“; -> Port der Freigabe."""
        kopplung.koppeln_starten(self.handler, self.ordner)
        return anschluesse._freigabe["dienst"].server_address[1]

    @staticmethod
    def anfrage(port, methode="GET", kopf=None, abfrage="") -> tuple:
        """methode auf /api/ablage/koppeln[?abfrage] -> (Status, Körper)."""
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        try:
            c.request(methode, "/api/ablage/koppeln" + abfrage, headers={"Host": f"127.0.0.1:{port}", **(kopf or {})})
            r = c.getresponse()
            return r.status, r.read()
        finally:
            c.close()

    def abruf(self, port, methode="GET", kopf=None) -> int:
        """Abruf des Pakets wie das neue Gerät (GET: Herausforderung, dann mit Nachweis seit H1) oder methode -> Status."""
        if methode != "GET":
            return self.anfrage(port, methode, kopf)[0]
        zufall = json.loads(self.anfrage(port)[1])["zufall"]
        nachweis = sicherung.koppel_nachweis(kopplung._kopplung.get("schluessel", b""), zufall)
        return self.anfrage(port, abfrage=f"?zufall={zufall}&nachweis={nachweis}")[0]

    def test_vierter_abruf_ist_404(self):
        """Rot bis S11: heute beliebig oft 200."""
        port = self.starten()
        self.assertEqual([self.abruf(port) for _ in range(KOPPEL_ABRUFE)], [200] * KOPPEL_ABRUFE)
        self.assertEqual(self.abruf(port), 404)
        self.assertEqual(self.abruf(port), 404)

    def test_meldung_nennt_den_neuen_code(self):
        """Nacharbeit S11: Die Meldung beim Annehmen nennt die Grenze und den Ausweg (neuer Code); seit H1 verbrauchen Tippfehler keine Abrufe mehr."""
        self.assertIn("dreimal", kopplung.TEXT_KEINE_ANTWORT)
        self.assertIn("neuen Code", kopplung.TEXT_KEINE_ANTWORT)

    def test_neuer_code_zaehlt_neu(self):
        """Ein neuer Code (neues Paket) darf wieder KOPPEL_ABRUFE Mal abgerufen werden."""
        port = self.starten()
        for _ in range(KOPPEL_ABRUFE + 1):
            self.abruf(port)
        port = self.starten()
        self.assertEqual(self.abruf(port), 200)

    def test_andere_methoden_zaehlen_nicht_und_liefern_nichts(self):
        """Wächter: POST und DELETE bleiben 404 und verbrauchen keinen Abruf."""
        port = self.starten()
        for methode in ("POST", "DELETE"):
            self.assertEqual(self.abruf(port, methode, {"Content-Type": "application/json"}), 404)
        self.assertEqual([self.abruf(port) for _ in range(KOPPEL_ABRUFE)], [200] * KOPPEL_ABRUFE)


# --- S12: HSTS nur unter HTTPS, ohne includeSubDomains ---------------------------------------------------------------------------

class S12Hsts(KleinBasis):
    """Strict-Transport-Security im Anmeldedienst nur, wenn er HTTPS kennt (ANMELDEDIENST_SICHER oder X-Forwarded-Proto vom eingetragenen Proxy)."""

    def kopf(self, pfad="/anmelden", **kw) -> list:
        """Werte des HSTS-Kopfs der Antwort auf GET pfad."""
        _, kopfzeilen, _ = self.anfrage("GET", pfad, **kw)
        return [w for n, w in kopfzeilen if n.lower() == "strict-transport-security"]

    def test_unter_https_mit_hsts(self):
        """Rot bis S12."""
        self.starten("anna", sicher=True)
        for pfad in ("/anmelden", "/health", "/gibt-es-nicht"):
            with self.subTest(pfad=pfad):
                werte = self.kopf(pfad)
                self.assertEqual(werte, [HSTS])
                self.assertNotIn("includesubdomains", werte[0].lower())

    def test_ohne_https_kein_hsts(self):
        self.starten("anna")
        self.assertEqual(self.kopf(), [])

    def test_gefaelschter_proxy_kopf_bringt_kein_hsts(self):
        """X-Forwarded-Proto zählt nur vom eingetragenen Proxy; sonst setzte jeder Browser im Netz HSTS für einen HTTP-Dienst."""
        self.starten("anna")
        self.assertEqual(self.kopf(kopf={"X-Forwarded-Proto": "https"}), [])


# --- S13, S17, S19: Android-Hülle (Quelltext) -----------------------------------------------------------------------------------

class S13GradlePruefsummen(unittest.TestCase):
    """mobil/android/gradle/verification-metadata.xml legt die Abhängigkeiten per sha256 fest."""

    DATEI = os.path.join(STAMM, "mobil", "android", "gradle", "verification-metadata.xml")

    # Erzeugen braucht einen Gradle-Lauf mit Netz (Freigabe des Entwicklers, OPTIMIERUNG „Blockiert“); mit der Datei läuft der Test von selbst.
    @unittest.skipUnless(os.path.isfile(DATEI), "S13 blockiert: verification-metadata.xml noch nicht erzeugt")
    def test_datei_mit_sha256_fuer_zxing(self):
        """Prüft verify-metadata und sha256 für zxing core 3.5.4 und den Eintrag für chaquopy."""
        self.assertTrue(os.path.isfile(self.DATEI), "verification-metadata.xml fehlt")
        with open(self.DATEI, encoding="utf-8") as f:
            xml = f.read()
        self.assertRegex(xml, r"<verify-metadata>\s*true\s*</verify-metadata>")
        zxing = re.search(r'<component\s+group="com\.google\.zxing"\s+name="core"\s+version="3\.5\.4"\s*>(.*?)</component>', xml, re.S)
        self.assertIsNotNone(zxing, "com.google.zxing:core 3.5.4 fehlt")
        self.assertRegex(zxing[1], r'<sha256\s+value="[0-9a-f]{64}"')
        self.assertIn("chaquo", xml.lower())                                   # auch das Python-Plugin ist festgelegt

    @unittest.skipUnless(os.path.isfile(DATEI), "S13 blockiert: verification-metadata.xml noch nicht erzeugt")
    def test_signaturen_geprueft_ohne_schluesselserver(self):
        """H3: verify-signatures an, vertraute Schlüssel festgelegt, Schlüssel aus dem Schlüsselbund im Projekt statt vom Schlüsselserver."""
        with open(self.DATEI, encoding="utf-8") as f:
            xml = f.read()
        self.assertRegex(xml, r"<verify-signatures>\s*true\s*</verify-signatures>")
        self.assertRegex(xml, r'<trusted-key\s+id="[0-9A-Fa-f]{16,40}"', "keine vertrauten Schlüssel eingetragen")
        self.assertRegex(xml, r'<key-servers\s+enabled="false"\s*/>', "der Bau darf keinen Schlüsselserver fragen")
        schluessel = os.path.join(os.path.dirname(self.DATEI), "verification-keyring.keys")
        self.assertTrue(os.path.isfile(schluessel), "verification-keyring.keys fehlt")

    def test_schluesselbund_ohne_mailadressen(self):
        """Die Weitergabe bricht bei Mail-Adressen ab; die uid-Zeilen, die Gradle beim Export dazuschreibt, müssen raus."""
        try:
            from werkzeuge.bauen import weitergabe_bauen
        except ImportError:                                                      # fehlt in der Weitergabe-Kopie
            self.skipTest("nur im Quellprojekt")
        rel = "mobil/android/gradle/verification-keyring.keys"
        with open(os.path.join(STAMM, rel), "rb") as f:
            self.assertEqual(weitergabe_bauen.zeilen_funde(rel, f.read()), [])

    def test_in_optimierung_eingetragen(self):
        """CLAUDE.md: jedes Bauwerkzeug mit Name, Version und Quelle in OPTIMIERUNG.md."""
        pfad = os.path.join(STAMM, "OPTIMIERUNG.md")
        if not os.path.isfile(pfad):                                             # fehlt in der Weitergabe-Kopie
            self.skipTest("nur im Quellprojekt")
        with open(pfad, encoding="utf-8") as f:
            self.assertIn("verification-metadata", f.read())


class S17BrueckePrueftDieSeite(unittest.TestCase):
    """Jede @JavascriptInterface-Methode der Hülle prüft zuerst, ob die aktuelle Seite die eigene ist."""

    def setUp(self):
        """Quelltext von MainActivity ohne Kommentare."""
        self.java = _ohne_kommentare(_lesen(HAUPT, "java", "de", "zeiterfassung", "app", "MainActivity.java"))

    def methoden(self) -> dict:
        """Name -> Rumpf jeder @JavascriptInterface-Methode."""
        rumpfe = {}
        for treffer in re.finditer(r"@(?:android\.webkit\.)?JavascriptInterface\s+public\s+[\w.<>\[\]]+\s+(\w+)\s*\([^)]*\)\s*\{", self.java):
            rumpfe[treffer[1]] = _block(self.java[treffer.start():], treffer[0])
        return rumpfe

    def test_jede_methode_prueft(self):
        """Rot bis S17: qrLesen, uhrMelden, lokalesNetz…, einstellungenOeffnen, updateErlaubt, erinnerungMelden prüfen heute nichts."""
        rumpfe = self.methoden()
        self.assertGreaterEqual(len(rumpfe), BRUECKE_MIN)
        ohne = [name for name, rumpf in rumpfe.items() if "eigeneSeite()" not in rumpf]
        self.assertEqual(ohne, [])

    def test_pruefung_liest_die_adresse(self):
        """Rot bis S17: eigeneSeite() prüft heute nur, ob der Dienst läuft, nicht die geladene Adresse des WebView."""
        rumpf = _block(self.java, "private boolean eigeneSeite() {")
        # Die Brücke läuft nicht im UI-Faden (getUrl() ginge dort nicht): verglichen wird die in onPageStarted gemerkte Adresse.
        vergleich = re.search(r"(\w+)\.startsWith\(eigeneAdresse\)", rumpf)
        self.assertIsNotNone(vergleich, "eigeneSeite() vergleicht keine geladene Adresse mit eigeneAdresse")
        gestartet = _block(self.java, "public void onPageStarted(WebView v, String adresse, android.graphics.Bitmap bild) {")
        self.assertRegex(gestartet, rf"\b{vergleich.group(1)}\s*=")


class S19AlteAndroidSicherung(unittest.TestCase):
    """Android 7 und 8 kennen requireFlags nicht: Dort darf die Datenbank nicht in die Google-Sicherung, oder der Datenschutz nennt es."""

    DB = "daten/zeiterfassung.db"

    def basis_regeln(self) -> str:
        """backup_rules.xml ohne Ressourcen-Qualifier (gilt für API 24 bis 27), ohne Kommentare."""
        return re.sub(r"<!--.*?-->", "", _lesen(HAUPT, "res", "xml", "backup_rules.xml"), flags=re.S)

    def db_gesichert_unter_28(self) -> bool:
        """Sichert Android 7/8 die Datenbank? Ohne include gilt „alles“ (Android-Regel), ein include der Datei oder eines Ordners darüber
        sichert sie, ein exclude der Datei oder eines Ordners darüber nimmt sie heraus. allowBackup über eine Bool-Ressource: deren Wert ab Werk."""
        manifest = _lesen(HAUPT, "AndroidManifest.xml")
        schalter = re.search(r'android:allowBackup="@bool/(\w+)"', manifest)
        if schalter:
            werte = "".join(_lesen(HAUPT, "res", "values", n) for n in os.listdir(os.path.join(HAUPT, "res", "values")) if n.endswith(".xml"))
            if re.search(rf'<bool\s+name="{schalter[1]}"\s*>\s*false\s*<', werte):
                return False
        regeln = self.basis_regeln()

        def betrifft(pfad):
            """Ist pfad die Datenbank oder ein Ordner darüber (auch „.“ oder leer für alles)?"""
            pfad = pfad.strip("/")
            return pfad in ("", ".") or self.DB == pfad or self.DB.startswith(pfad + "/")

        def pfade(art):
            """Pfade aller Regeln dieser Art (include/exclude) in den Bereichen file und root."""
            return [m[1] for m in re.finditer(rf'<{art}\s[^>]*domain="(?:file|root)"[^>]*path="([^"]*)"', regeln)]
        if any(betrifft(p) for p in pfade("exclude")):
            return False
        return not re.search(r"<include\b", regeln) or any(betrifft(p) for p in pfade("include"))

    def test_keine_unverschluesselte_sicherung_oder_hinweis(self):
        """Rot bis S19: Heute gilt das include der Datenbank auch unter Android 7 und 8, und der Datenschutz nennt es nicht."""
        hilfe = _lesen(STAMM, "app", "web", "seiten", "hilfe.js")
        hinweis = re.search(r"Android 7 und 8[^\"'`]*(?:Sicherung|Google)|(?:Sicherung|Google)[^\"'`]*Android 7 und 8", hilfe)
        self.assertTrue(not self.db_gesichert_unter_28() or hinweis, "Android 7/8 sichern die Datenbank ohne Ende-zu-Ende-Verschlüsselung")

    def test_ab_android_9_nur_verschluesselt(self):
        """Wächter: Wo Regeln für ab Android 9 stehen (Basis oder xml-v28), schließen sie die Datenbank nur mit requireFlags ein."""
        quellen = [self.basis_regeln()]
        v28 = os.path.join(HAUPT, "res", "xml-v28", "backup_rules.xml")
        if os.path.isfile(v28):
            quellen.append(re.sub(r"<!--.*?-->", "", _lesen(v28), flags=re.S))
        for xml in quellen:
            for include in re.findall(r"<include\b[^>]*>", xml):
                if self.DB in include:
                    self.assertIn("requireFlags=", include)


if __name__ == "__main__":
    unittest.main()
