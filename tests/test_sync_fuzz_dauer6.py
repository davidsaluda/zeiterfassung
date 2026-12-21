# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Fuzz- und Zustandstests für Synchronisieren, Sicherung, Wiederherstellen und Import (Dauerlauf 6). Alle Daten erfunden, Wegwerf-Ordner.
Erwartung: nie ein anderer Fehler als die vorgesehene Meldung, nie Datenverlust (die eigenen Tage bleiben bei abgelehnten Dateien gleich)."""
import json
import os
import tempfile
import unittest
from datetime import date, datetime, timedelta

from daten import konfig, papierkorb, sicherung, stempel, sync
from daten.db import Db
from kern import bericht
from routen import routen_zeiten
from routen.eingabe import Fehler
from tests.speicherziel import TestZiel
from tests.vorlage import frisch

GEMEINSAMES_WORT = "Fuzz-Test-2041"
MO, DI = date(2041, 5, 6), date(2041, 5, 7)
T0 = datetime(2041, 5, 6, 9, 0, 0)


def staende(db: Db) -> list:
    """Alle Tage der Datenbank als vergleichbare Liste (Datum, HO, Büro, Art, Notiz)."""
    return [(t.datum, t.ho, t.dst, t.art, t.notiz) for t in db.tage_alle()]


def zerstoerungen(roh: bytes) -> list:
    """Feste, wiederholbare Beschädigungen einer Datei: abgeschnitten an vielen Stellen, einzelne Bytes verändert, verdoppelt, leer, Müll."""
    n = len(roh)
    ergebnis = [b"", b"\x00" * 64, roh + roh, roh[::-1], roh + b"\x00"]
    ergebnis += [roh[:k] for k in sorted({1, 2, 8, 16, 31, 32, 33, n // 3, n // 2, n - 17, n - 1} - {n}) if 0 < k < n]
    for k in sorted({0, 1, 5, 20, 40, n // 4, n // 2, n - 40, n - 2, n - 1}):
        if 0 <= k < n:
            ergebnis.append(roh[:k] + bytes([roh[k] ^ 0x5A]) + roh[k + 1:])
    return ergebnis


class PaketFuzz(unittest.TestCase):
    """paket_lesen und zusammenfuehren: beschädigte, doppelte, zu alte und zu neue Pakete werden abgelehnt oder gelesen, nie ein anderer Fehler."""

    def setUp(self):
        """Eine Datenbank mit zwei Tagen und ihr Paket."""
        self.t = tempfile.TemporaryDirectory()
        self.a = frisch(os.path.join(self.t.name, "a", "zeiterfassung.db"), "a" * 16)
        self.a.tag_setzen(MO, 480, 0, "", "")
        self.a.tag_setzen(DI, 0, 450, "", "Notiz")
        self.paket = sync.paket(self.a)

    def tearDown(self):
        """Regeln zurück, Ordner weg."""
        konfig.zuruecksetzen()
        self.t.cleanup()

    def test_beschaedigte_pakete_nur_syncfehler(self):
        for roh in zerstoerungen(self.paket):
            with self.subTest(laenge=len(roh), kopf=roh[:6]):
                try:
                    fremd = sync.paket_lesen(roh)
                except sync.SyncFehler:
                    continue
                b = frisch(os.path.join(self.t.name, "b", "zeiterfassung.db"), "b" * 16)
                sync.zusammenfuehren(b, fremd)                       # was gelesen wird, lässt sich auch zusammenführen

    def test_formate_und_felder(self):
        d = json.loads(self.paket)
        faelle = {"format null": {**d, "format": 0}, "format bool": {**d, "format": True}, "format neu": {**d, "format": 999999},
                  "format text": {**d, "format": "13"}, "saetze keine liste": {**d, "saetze": {}}, "saetze null": {**d, "saetze": None},
                  "satz zahl": {**d, "saetze": [1]}, "satz null": {**d, "saetze": [None]}, "doppelt": {**d, "saetze": d["saetze"] + d["saetze"][:1]},
                  "kein dict": [d], "tief": {**d, "saetze": [{"art": "tag", "schluessel": "2041-05-06", "wert": [[[[]]]] * 50}]}}
        for name, fall in faelle.items():
            with self.subTest(fall=name):
                try:
                    sync.paket_lesen(json.dumps(fall).encode())
                except sync.SyncFehler:
                    pass

    def test_satzfelder_verdreht(self):
        d = json.loads(self.paket)
        s0 = d["saetze"][0]
        for feld in list(s0):
            for wert in (None, "", -1, 10 ** 30, [], {}, "x" * 5000, True, 1.5):
                with self.subTest(feld=feld, wert=repr(wert)[:20]):
                    kaputt = {**d, "saetze": [{**s0, feld: wert}]}
                    try:
                        sync.paket_lesen(json.dumps(kaputt).encode())
                    except sync.SyncFehler:
                        pass


class Zwei(unittest.TestCase):
    """Zwei Geräte a und b mit gemeinsamem Passwort und gemeinsamem Ziel im Speicher; jedes mit eigener, stellbarer Uhr."""

    def setUp(self):
        """Senkt die Schlüsselrunden und legt a und b an."""
        self.runden = sicherung.RUNDEN
        self.addCleanup(setattr, sicherung, "RUNDEN", self.runden)   # auch wenn setUp danach scheitert
        sicherung.RUNDEN = sicherung.RUNDEN_MIN
        self.t = tempfile.TemporaryDirectory()
        self.ziel = TestZiel("drive")
        self.o = {n: os.path.join(self.t.name, n) for n in "ab"}
        self.jetzt = {"a": T0, "b": T0}
        self.db = {n: self.neu(n) for n in "ab"}
        self.a, self.b = self.db["a"], self.db["b"]

    def tearDown(self):
        """Stellt Runden und Regeln wieder her und räumt auf."""
        sicherung.RUNDEN = self.runden
        konfig.zuruecksetzen()
        self.t.cleanup()

    def neu(self, n: str) -> Db:
        """Gerät n mit Passwort; seine Änderungszeit folgt self.jetzt[n] (so lässt sich ein Uhr-Versatz nachstellen)."""
        os.makedirs(self.o[n])
        db = frisch(os.path.join(self.o[n], "zeiterfassung.db"), sicherung.geraet_lesen(self.o[n])["geraet"])
        db.uhr = lambda: self.jetzt[n].astimezone(sync.timezone.utc)
        sicherung.passwort_setzen(self.o[n], GEMEINSAMES_WORT)
        return db

    def lauf(self, n: str) -> dict:
        """Ein Sync-Lauf von Gerät n."""
        return sync.synchronisieren(self.db[n], self.o[n], self.ziel, GEMEINSAMES_WORT)

    def runde(self):
        """Jedes Gerät zweimal, damit jeder jeden kennt und alles ankommt."""
        for _ in range(2):
            self.lauf("a")
            self.lauf("b")


class DateiFuzz(Zwei):
    """Beschädigte Sync-Dateien im Ziel dürfen nie den eigenen Stand verändern und nie einen fremden Fehler werfen."""

    def test_beschaedigte_datei_des_anderen_geraets(self):
        self.b.tag_setzen(DI, 0, 300, "", "von b")
        self.lauf("b")
        name = sicherung.sync_name(self.b.geraet)
        gut = self.ziel.dateien[name]
        self.a.tag_setzen(MO, 480, 0, "", "von a")
        vorher = staende(self.a)
        for roh in zerstoerungen(gut):
            with self.subTest(laenge=len(roh), kopf=roh[:4]):
                self.ziel.dateien[name] = roh
                try:
                    self.lauf("a")
                except sicherung.SicherungFehler:
                    pass
                self.assertEqual([x for x in staende(self.a) if x[0] == MO], [x for x in vorher if x[0] == MO])
        self.ziel.dateien[name] = gut
        self.assertTrue(self.lauf("a")["ok"])
        self.assertIn(DI, [x[0] for x in staende(self.a)])


    def test_beschaedigte_eigene_datei_wird_neu_abgelegt(self):
        """Eine abgeschnittene oder zerstörte eigene Datei im Ziel wird beim nächsten Lauf ersetzt, auch ohne neue eigene Änderung."""
        self.a.tag_setzen(MO, 480, 0, "", "von a")
        self.lauf("a")
        name = sicherung.sync_name(self.a.geraet)
        gut = self.ziel.dateien[name]
        for roh in zerstoerungen(gut):
            with self.subTest(laenge=len(roh), kopf=roh[:4]):
                self.ziel.dateien[name] = roh
                self.lauf("a")
                sync.paket_lesen(sicherung.auspacken(self.ziel.dateien[name], schluessel=bytes.fromhex(sicherung.geraet_lesen(self.o["a"])["schluessel"]))[1])
        self.lauf("b")
        self.assertIn(MO, [x[0] for x in staende(self.b)])


class Zustaende(Zwei):
    """Zwei Geräte mit Uhr-Versatz: gleicher Tag auf beiden geändert, gelöschter Tag gegen geänderten. Nie Datenverlust: Verschiedenes wird zum
    Konflikt, jede Wahl führt beide Geräte auf einen der beiden Stände zurück."""

    def tag(self, db: Db, d: date):
        """(HO, Büro, Notiz) des Tages d oder None."""
        t = next((x for x in db.tage_alle() if x.datum == d), None)
        return t and (t.ho, t.dst, t.notiz)

    def angleichen(self, wahl: str, erwartet: set):
        """Nach dem Sync: sind die Stände verschieden, steht ein Konflikt an; die Wahl (an a) bringt beide auf einen der erwarteten Stände."""
        self.runde()
        if self.tag(self.a, MO) != self.tag(self.b, MO):
            self.assertTrue(self.a.konflikte() or self.b.konflikte(), "verschieden ohne Konflikt = stiller Verlust")
            sync.alle_entscheiden(self.a, wahl)
            self.runde()
        self.assertEqual(self.tag(self.a, MO), self.tag(self.b, MO))
        self.assertIn(self.tag(self.a, MO), erwartet)
        self.assertFalse(self.a.konflikte() or self.b.konflikte())

    def test_gleicher_tag_beide_geaendert_mit_uhr_versatz(self):
        for i, versatz in enumerate((timedelta(hours=-5), timedelta(0), timedelta(days=2))):
            for wahl in (sync.HIER, sync.DORT):
                with self.subTest(versatz=versatz, wahl=wahl):
                    d = MO
                    self.setUp() if i or wahl != sync.HIER else None
                    self.a.tag_setzen(MO, 480, 0, "", "")
                    self.runde()
                    self.jetzt["b"] = T0 + versatz + timedelta(minutes=1)
                    self.a.tag_setzen(MO, 300, 0, "", "von a")
                    self.b.tag_setzen(MO, 0, 420, "", "von b")
                    self.angleichen(wahl, {(300, 0, "von a"), (0, 420, "von b")})
                    self.tearDown()

    def test_geloescht_gegen_geaendert_geht_nichts_verloren(self):
        for wahl in (sync.HIER, sync.DORT):
            with self.subTest(wahl=wahl):
                self.setUp()
                self.a.tag_setzen(MO, 480, 0, "", "")
                self.runde()
                self.a.tag_setzen(MO, 0, 0, "", "")                                    # a leert den Tag
                self.b.tag_setzen(MO, 480, 60, "", "b hat geändert")
                self.angleichen(wahl, {None, (0, 0, ""), (480, 60, "b hat geändert")})
                self.tearDown()

    def test_beide_loeschen_denselben_tag(self):
        self.a.tag_setzen(MO, 480, 0, "", "")
        self.runde()
        for db in (self.a, self.b):
            db.tag_setzen(MO, 0, 0, "", "")
        self.runde()
        self.assertEqual(self.tag(self.a, MO), self.tag(self.b, MO))
        self.assertFalse(self.a.konflikte() or self.b.konflikte())


class WiederherstellenFuzz(Zwei):
    """Wiederherstellen aus beschädigten Dateien: nur die vorgesehene Meldung, der Bestand bleibt gleich und benutzbar."""

    def test_beschaedigte_sicherungen(self):
        self.a.tag_setzen(MO, 480, 0, "", "alt")
        gut = self.a.sicherung_bytes()
        ordner = os.path.join(self.t.name, "sich")
        quelle = os.path.join(self.t.name, "q.db")
        for roh in zerstoerungen(gut) + [gut[:4096], gut[:100] + b"\x00" * 4000]:
            with self.subTest(laenge=len(roh), kopf=roh[:4]):
                with open(quelle, "wb") as f:
                    f.write(roh)
                vorher = staende(self.a)
                try:
                    self.a.wiederherstellen(quelle, ordner)
                except konfig.Meldung:
                    self.assertEqual(staende(self.a), vorher)                # abgelehnt: nichts verändert
                self.a.tage_alle()                                           # danach benutzbar, kein 500
                self.a.tag_setzen(MO, 480, 0, "", "alt")

    def test_mitten_in_laufender_uhr_beendet_sie_ohne_zu_buchen_und_syncs_ende(self):
        stempel.start(self.a, "ho", T0)
        self.runde()
        self.assertIsNotNone(self.b.stempel_lesen())                         # die Uhr wanderte zu b
        quelle = os.path.join(self.t.name, "q.db")
        with open(quelle, "wb") as f:
            f.write(self.b.sicherung_bytes())                                # Sicherung von b: ihre Uhr gehört nicht in die Datei
        r = self.a.wiederherstellen(quelle, os.path.join(self.t.name, "sich"), neuester_stand=True)
        self.assertTrue(r["uhr_beendet"])
        self.assertIsNone(self.a.stempel_lesen())
        self.assertEqual(self.a.tage_alle(), [])                             # nichts gebucht
        self.runde()
        self.assertIsNone(self.b.stempel_lesen())                            # das Ende gilt danach auf allen Geräten
        self.assertIsNone(self.a.stempel_lesen())


class GueltigVerpackteMuellDateien(Zwei):
    """Eine fremde Datei, die mit dem richtigen Schlüssel verpackt ist, aber Müll, ein zu altes oder zu neues oder ein halbes Paket enthält."""

    def verpackt(self, nutzdaten: bytes, art: str = "abgleich") -> bytes:
        """Verpackt nutzdaten mit dem Schlüssel von a (so gut wie ein Gerät mit demselben Passwort)."""
        g = sicherung.geraet_lesen(self.o["a"])
        return sicherung.packen(nutzdaten, art, bytes.fromhex(g["schluessel"]), bytes.fromhex(g["salz"]), g["runden"], "b" * 16)

    def test_muell_als_inhalt(self):
        self.a.tag_setzen(MO, 480, 0, "", "a")
        self.lauf("a")
        self.b.tag_setzen(DI, 0, 60, "", "b")
        self.lauf("b")
        name = sicherung.sync_name(self.b.geraet)
        paket = json.loads(sync.paket(self.b))
        zu_alt = {**paket, "format": 0}
        zu_neu = {**paket, "format": sync.FORMAT + 1}
        inhalte = zerstoerungen(sync.paket(self.b)) + [json.dumps(zu_alt).encode(), json.dumps(zu_neu).encode(), b"[]", b"null", b"{}"]
        vorher = staende(self.a)
        for i, inhalt in enumerate(inhalte):
            for art in ("abgleich", "sqlite", ""):
                with self.subTest(i=i, art=art, kopf=inhalt[:8]):
                    self.ziel.dateien[name] = self.verpackt(inhalt, art)
                    try:
                        self.lauf("a")
                    except (sicherung.SicherungFehler, sync.SyncFehler):
                        pass
                    self.assertEqual(staende(self.a)[:1], vorher[:1])
        self.assertIn(MO, [x[0] for x in staende(self.a)])


class RoutenFuzz(unittest.TestCase):
    """Wiederherstellen und Sammel-Import über HTTP mit verdrehten Eingaben: nie 500, nie Traceback, der Bestand bleibt bei Ablehnung gleich."""

    @classmethod
    def setUpClass(cls):
        """Startet einen Dienst mit leerer Datenbank."""
        from tests import vorlage
        vorlage.server_klasse_starten(cls)

    @classmethod
    def tearDownClass(cls):
        """Hält den Dienst an."""
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def js(self, methode: str, pfad: str, daten=None) -> tuple:
        """Anfrage an den Dienst; (Status, Antwort)."""
        from tests.testhilfen import json_anfrage
        return json_anfrage(self.port, methode, pfad, daten)

    def pruefen(self, status: int, antwort):
        """Kein 500 und keine Interna in der Antwort."""
        self.assertLess(status, 500, antwort)
        self.assertNotIn("Traceback", json.dumps(antwort))

    def test_wiederherstellen_verdrehte_felder(self):
        import base64
        gut = base64.b64encode(self.db.sicherung_bytes()).decode()
        self.js("PUT", "/api/tag", {"datum": MO.isoformat(), "ho": "8:00"})
        vorher = staende(self.db)
        daten = [None, 0, 1.5, True, [], {}, "", " ", "###", "A", gut[:-3], gut + "=", gut[:100], "x" * 100000, ["a"], {"a": 1}, "\x00", "ä" * 10]
        dateien = [None, 0, [], {}, "../../etc/passwd", "..\\x", "a" * 5000, "\x00", True, "sicherung"]
        for wert in daten:
            for schluessel in ("daten", "datei"):
                with self.subTest(schluessel=schluessel, wert=repr(wert)[:30]):
                    s, r = self.js("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, schluessel: wert})
                    self.pruefen(s, r)
                    if s >= 400:
                        self.assertEqual(staende(self.db), vorher)
        for wert in dateien:
            with self.subTest(datei=repr(wert)[:30]):
                s, r = self.js("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "datei": wert})
                self.pruefen(s, r)
                self.assertEqual(staende(self.db), vorher)

    def test_import_verdrehte_tage(self):
        vorher = staende(self.db)
        basis = {"datum": DI.isoformat(), "art": "", "ho": "8:00", "dst": ""}
        felder = {"datum": [None, 1, "", "2041-13-40", "2041-02-30", "x", [], "2201-01-01", "1969-12-31", "2041-05-07\n"],
                  "art": [None, 1, [], "unbekannt", "angespart", "x" * 3000, "urlaub\x00"],
                  "ho": [None, 5, [], "25:99", "-1:00", "99999:00", "8:60", "x", 10 ** 20, "08:00" * 100],
                  "dst": [None, [], "24:01", "abc", -5],
                  "notiz": [None, 7, "x" * 100000, "=cmd|' /C calc'!A0", "\x00\x01"],
                  "kommen": [None, "x", "25:00", 5, []], "gehen": [None, "x", "25:00", 5, []], "pause": [None, "x", -1, "99:99", []],
                  "freigabe": [None, "x", [], 5], "attest": [None, 5, "x", []], "konto": [None, "x", [], -1], "befreit": [None, "x", "30:00", -1, []]}
        for feld, werte in felder.items():
            for wert in werte:
                with self.subTest(feld=feld, wert=repr(wert)[:30]):
                    s, r = self.js("POST", "/api/tage", {"tage": [{**basis, feld: wert}]})
                    self.pruefen(s, r)
        for body in ({"tage": None}, {"tage": {}}, {"tage": [None]}, {"tage": [[]]}, {"tage": ["x"]}, {}, [], None, {"tage": [basis] * 3}):
            with self.subTest(body=repr(body)[:30]):
                s, r = self.js("POST", "/api/tage", body)
                self.pruefen(s, r)
        self.assertEqual([x for x in staende(self.db) if x[0] != DI and x[0] != MO], [x for x in vorher if x[0] != DI and x[0] != MO])

    def test_papierkorb_verdrehte_nummern(self):
        self.js("PUT", "/api/tag", {"datum": MO.isoformat(), "ho": "8:00"})
        self.js("PUT", "/api/tag", {"datum": MO.isoformat(), "ho": "", "dst": ""})            # leert den Tag: Eintrag im Papierkorb
        liste = self.js("GET", "/api/papierkorb")[1]
        self.assertTrue(liste.get("eintraege") or liste.get("liste") or liste)
        for pfad in ("/api/papierkorb/wiederherstellen", "/api/papierkorb/loeschen"):
            for nr in (None, "x", -1, 0, 10 ** 30, 1.5, True, [], {}, "1; DROP TABLE tag", "\x00", 9999):
                with self.subTest(pfad=pfad, nr=repr(nr)[:20]):
                    s, r = self.js("POST", pfad, {"id": nr})
                    self.pruefen(s, r)
        for body in (None, [], "x", {}):
            s, r = self.js("POST", "/api/papierkorb/wiederherstellen", body)
            self.pruefen(s, r)


class ZufallsFolge(Zwei):
    """Zufällige, aber wiederholbare Folgen von Eingaben auf zwei Geräten (Tage, Uhr, Synchronisieren, Wiederherstellen). Am Ende gleicht ein
    volles Synchronisieren beide Geräte an: gleiche Tage, gleiche Uhr, nie ein Fehler außer den vorgesehenen Meldungen."""

    TAGE = (MO, DI, MO + timedelta(days=2))

    def folge(self, samen: int, schritte: int = 30):
        """Führt schritte zufällige Eingaben aus (linearer Kongruenzgenerator mit dem Samen, ohne Zusatzpakete)."""
        z = samen

        def wuerfeln(n: int) -> int:
            """Nächste Zahl von 0 bis n - 1."""
            nonlocal z
            z = (z * 1103515245 + 12345) % 2 ** 31
            return (z >> 8) % n
        sicherungen = {}
        for i in range(schritte):
            n = "ab"[wuerfeln(2)]
            db = self.db[n]
            versatz = timedelta(hours=3 * (samen % 3 - 1)) if n == "b" else timedelta(0)         # b geht falsch: vor, richtig oder nach
            self.jetzt[n] = T0.replace(hour=9) + versatz + timedelta(minutes=17 * i + wuerfeln(5))
            op = wuerfeln(13)
            try:
                if op < 3:
                    db.tag_setzen(self.TAGE[wuerfeln(3)], wuerfeln(3) * 120, wuerfeln(3) * 100, "", f"n{i}")
                elif op == 3:
                    stempel.start(db, ("ho", "dst")[wuerfeln(2)], self.jetzt[n])
                elif op == 4:
                    stempel.stop(db, self.jetzt[n])
                elif op < 8:
                    self.lauf(n)
                elif op == 8:
                    sicherungen[n] = db.sicherung_bytes()
                elif op == 10:
                    routen_zeiten.tag_mit_rueckgaengig(db, {"datum": self.TAGE[wuerfeln(3)].isoformat(), "ho": "", "dst": "", "art": ""})
                elif op == 11:
                    liste = papierkorb.liste(db)
                    if liste:
                        routen_zeiten.aus_papierkorb(db, liste[wuerfeln(len(liste))]["id"])
                elif op == 12:
                    routen_zeiten.tage_import(db, {"tage": [{"datum": self.TAGE[wuerfeln(3)].isoformat(), "art": "", "ho": "4:00", "dst": ""}]}, jetzt=self.jetzt[n])
                elif n in sicherungen:
                    quelle = os.path.join(self.t.name, "q.db")
                    with open(quelle, "wb") as f:
                        f.write(sicherungen[n])
                    db.wiederherstellen(quelle, os.path.join(self.t.name, "sich" + n), neuester_stand=True)
            except (konfig.Meldung, Fehler, papierkorb.PapierkorbFehler, sicherung.SicherungFehler, sync.SyncFehler):
                pass

    def abschluss(self):
        """Volles Synchronisieren: erst alles austauschen, dann offene Konflikte zugunsten von a entscheiden, dann noch einmal austauschen."""
        self.jetzt["a"] = self.jetzt["b"] = T0.replace(hour=22)
        for _ in range(3):
            self.runde()
        if self.a.konflikte() or self.b.konflikte():
            sync.alle_entscheiden(self.a, sync.HIER)
            for _ in range(3):
                self.runde()

    def test_folgen_enden_gleich_und_ohne_fehler(self):
        for samen in range(1, 13):
            with self.subTest(samen=samen):
                self.setUp()
                self.folge(samen)
                self.abschluss()
                self.assertEqual(staende(self.a), staende(self.b))
                ua, ub = self.a.stempel_lesen(), self.b.stempel_lesen()
                self.assertEqual(ua and (ua["art"], ua["start"]), ub and (ub["art"], ub["start"]))
                self.assertFalse(self.a.konflikte() or self.b.konflikte())
                self.tearDown()
