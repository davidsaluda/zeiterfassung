# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Zufallsdaten (Härtetest 22.11.2026) gegen Import, Wiederherstellen und das Lesen der Sync-Datei, mit festem Samen.
Erwartung: nur die dokumentierten Fehlerklassen, nie Datenverlust (bei Ablehnung bleibt der Bestand gleich), nie ein Hänger.
Im normalen Lauf wenige Runden; für den Härtetest mehr Runden und andere Samen über ZUFALL_RUNDEN und ZUFALL_SAMEN
(Hänger fängt dann der Testläufer bzw. eine Zeitgrenze von außen, je Samen ein eigener Prozess)."""
import copy
import json
import os
import random
import sqlite3
import struct
import tempfile
import unittest
import zlib
from datetime import date

from daten import aes, konfig, sicherung, sync
from kern import woche
from routen import routen_zeiten
from routen.eingabe import Fehler
from tests.vorlage import frisch

SAMEN = int(os.environ.get("ZUFALL_SAMEN", "20261122"))
RUNDEN = int(os.environ.get("ZUFALL_RUNDEN", "40"))
TAGE = [{"datum": "2027-03-01", "ho": "4:00", "dst": "4:00", "art": "", "notiz": "Probe"},
        {"datum": "2027-03-02", "art": "urlaub"}, {"datum": "2027-03-03", "art": "krank", "attest": "2027-03-03"},
        {"datum": "2027-03-04", "art": "gleittag"}, {"datum": "2027-03-05", "kommen": "08:00", "gehen": "16:30", "pause": "0:30", "art": ""},
        {"datum": "2027-03-08", "ho": "2:00", "art": "krank_dienst"}, {"datum": "2027-03-09", "art": "freizeit"}]
SELTSAM = [None, True, False, 0, -1, 1, 2 ** 31, 2 ** 63, -2 ** 63, 10 ** 30, 1e308, float("inf"), float("nan"), 0.5, "", " ", "0", "-1",
           "x" * 5000, "\x00\x01‮\ufeff", "=SUMME(A1)", "1969-12-31", "2201-01-01", "2024-02-30", "29.02.2024", "2028-02-29",
           "25:00", "23:59", "00:00", "-0:01", "abc", [], {}, [[[[[]]]]], {"a": {"b": []}}, list(range(50))]
SQL_AENDERUNGEN = [
    "DROP TABLE tag", "ALTER TABLE tag DROP COLUMN notiz", "DELETE FROM meta", "DROP TABLE meta",
    "UPDATE tag SET datum = ?", "UPDATE tag SET ho = ?", "UPDATE tag SET art = ?", "UPDATE tag SET notiz = ?", "UPDATE tag SET kommen = ?",
    "INSERT INTO tag (datum, ho, dst, art, notiz) VALUES (?, 0, 0, '', '')", "UPDATE meta SET v = ?", "INSERT OR REPLACE INTO meta (k, v) VALUES ('regeln', ?)",
    "CREATE TRIGGER t AFTER INSERT ON tag BEGIN DELETE FROM tag; END", "CREATE VIEW v AS SELECT * FROM tag", "CREATE TABLE fremd (x)",
    "PRAGMA user_version = 999", "UPDATE jahr SET anspruch = ?", "UPDATE jahr SET eigene_frei = ?", "INSERT INTO konto (herkunft, tage) VALUES (?, 3)",
    "UPDATE abschnitt SET von = ?", "INSERT INTO stand (art, schluessel, geraet, fassung, zeit) VALUES ('tag', ?, 'x', '{}', '')",
]
ERLAUBT_SYNC = (sync.SyncFehler,)


def seltsam(z: random.Random):
    """Ein Wert aus der Liste der Grenzfälle, frisch kopiert (Listen und Objekte werden verändert)."""
    return copy.deepcopy(z.choice(SELTSAM))


def verfaelschen(wert, z: random.Random, tiefe=0):
    """Verändert ein JSON-Objekt an zufälligen Stellen: Wert ersetzen, Schlüssel löschen oder ergänzen, Typ tauschen."""
    if isinstance(wert, dict) and wert and tiefe < 6:
        k = z.choice(sorted(wert))
        wahl = z.random()
        if wahl < 0.15:
            del wert[k]
        elif wahl < 0.25:
            wert[z.choice(["x", k + "_", "art", "datum", "__proto__"])] = seltsam(z)
        elif wahl < 0.6:
            wert[k] = seltsam(z)
        else:
            wert[k] = verfaelschen(wert[k], z, tiefe + 1)
        return wert
    if isinstance(wert, list) and wert and tiefe < 6:
        i = z.randrange(len(wert))
        wahl = z.random()
        if wahl < 0.15:
            wert.pop(i)
        elif wahl < 0.3:
            wert.append(copy.deepcopy(wert[i]))                 # doppelte Einträge
        else:
            wert[i] = verfaelschen(wert[i], z, tiefe + 1)
        return wert
    return seltsam(z) if z.random() < 0.8 else wert


def bytes_verfaelschen(roh: bytes, z: random.Random) -> bytes:
    """Bitkipper, abgeschnitten, verlängert oder ein Stück vertauscht."""
    b = bytearray(roh)
    wahl = z.random()
    if wahl < 0.4:
        for _ in range(z.randint(1, 16)):
            b[z.randrange(len(b))] ^= 1 << z.randrange(8)
    elif wahl < 0.6:
        b = b[:z.randrange(len(b))]
    elif wahl < 0.75:
        b += bytes(z.randrange(256) for _ in range(z.randint(1, 4096)))
    else:
        i, j = sorted(z.randrange(len(b)) for _ in range(2))
        b[i:j] = bytes(z.randrange(256) for _ in range(j - i))
    if b == roh:                                               # leeres Stück oder zufällig dieselben Bytes: sonst wäre es gar keine Verfälschung
        b[z.randrange(len(b))] ^= 1
    return bytes(b)


def auszug(db) -> list:
    """Logischer Auszug der Datenbank (alle Zeilen als SQL), zum Vergleich vorher/nachher."""
    con = sqlite3.connect(db.pfad)
    try:
        return list(con.iterdump())
    finally:
        con.close()


class Grundlage(unittest.TestCase):
    """Eine Datenbank mit ein paar Tagen und Regeln ab Werk."""

    def setUp(self):
        """Neue Datenbank, Regeln ab Werk, auch nach dem Test."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)
        self.db = frisch()
        self.ordner = os.path.dirname(self.db.pfad)
        routen_zeiten.tage_import(self.db, {"tage": TAGE[:5]})
        self.z = random.Random(SAMEN + zlib.crc32(self.id().encode()))

    def unveraendert(self, vorher, text):
        """Bestand gleich wie vorher (Datenverlust oder halbe Übernahme wären ein Fehler)."""
        self.assertEqual(auszug(self.db), vorher, text)


class Import(Grundlage):
    """Sammel-Import (POST /api/tage) und Profil-Datei (POST /api/profile/import): nur Fehler bzw. KonfigFehler, sonst ganz oder gar nicht."""

    def test_tage_import(self):
        """Verfälschte Tageslisten: abgelehnt ohne Änderung, oder übernommen; nie eine andere Ausnahme."""
        for runde in range(RUNDEN):
            p = verfaelschen({"tage": copy.deepcopy(TAGE)}, self.z)
            vorher = auszug(self.db)
            try:
                routen_zeiten.tage_import(self.db, p)
            except Fehler:
                self.unveraendert(vorher, f"Runde {runde}")
            except Exception as e:                           # Befund: weder Fehler noch Erfolg
                self.fail(f"Runde {runde}: {e!r} bei {json.dumps(p, default=str)[:300]}")

    def test_profil_import(self):
        """Verfälschte Profil-Dateien: KonfigFehler ohne Änderung oder übernommen."""
        grund = {"zeiterfassung_profil": konfig.PROFIL_DATEI_FORMAT, "name": "Probe", "werte": dict(konfig.STANDARD), "akzent": "", "farbe": ""}
        for runde in range(RUNDEN):
            d = verfaelschen(copy.deepcopy(grund), self.z)
            vorher = auszug(self.db)
            try:
                konfig.profil_importieren(self.db, d)
            except konfig.KonfigFehler:
                self.unveraendert(vorher, f"Runde {runde}")
            except Exception as e:
                self.fail(f"Runde {runde}: {e!r} bei {json.dumps(d, default=str)[:300]}")


class Wiederherstellen(Grundlage):
    """Db.wiederherstellen mit verfälschten Sicherungen: nur konfig.Meldung, Bestand und Sicherungsordner bleiben bei Ablehnung gleich."""

    def einspielen(self, roh: bytes, runde):
        """Spielt die Bytes ein; Ablehnung prüft den Bestand, Erfolg die Lesbarkeit danach."""
        quelle = os.path.join(tempfile.mkdtemp(), "probe.db")
        with open(quelle, "wb") as f:
            f.write(roh)
        ziel = os.path.join(self.ordner, "sicherung")
        vorher, dateien = auszug(self.db), sorted(os.listdir(ziel)) if os.path.isdir(ziel) else []
        try:
            self.db.wiederherstellen(quelle, ziel)
        except konfig.Meldung:
            self.unveraendert(vorher, f"Runde {runde}")
            self.assertEqual(sorted(os.listdir(ziel)) if os.path.isdir(ziel) else [], dateien)
            return
        except Exception as e:
            self.fail(f"Runde {runde}: {e!r}")
        self.db.tage_alle()                                  # angenommen: muss sich lesen und rechnen lassen
        sync.paket(self.db)
        woche.konto(self.db, date(2027, 12, 31))

    def test_bytes_verfaelscht(self):
        """Bitkipper, abgeschnitten, verlängert in der Datei der Sicherung."""
        echt = self.db.sicherung_bytes()
        for runde in range(RUNDEN):
            self.einspielen(bytes_verfaelschen(echt, self.z), runde)

    def test_gueltige_datei_falscher_inhalt(self):
        """Eine echte SQLite-Datei mit fehlender Tabelle, falschen Typen, fremden Objekten oder Werten außerhalb der Grenzen."""
        echt = self.db.sicherung_bytes()
        for runde in range(RUNDEN):
            pfad = os.path.join(tempfile.mkdtemp(), "b.db")
            with open(pfad, "wb") as f:
                f.write(echt)
            con = sqlite3.connect(pfad)
            for sql in self.z.sample(SQL_AENDERUNGEN, self.z.randint(1, 3)):
                wert = seltsam(self.z)
                wert = json.dumps(wert) if isinstance(wert, (list, dict)) else wert
                wert = None if isinstance(wert, float) and wert != wert else wert
                try:
                    con.execute(sql, (wert,) if "?" in sql else ())
                except (sqlite3.Error, OverflowError):
                    pass                                     # die Änderung passt nicht zu diesem Stand: dann eben ohne sie
            con.commit()
            con.close()
            with open(pfad, "rb") as f:
                self.einspielen(f.read(), runde)


class SyncDatei(Grundlage):
    """Sync-Datei eines anderen Geräts: Hülle (sicherung.auspacken) nur SicherungFehler, Inhalt (sync.paket_lesen) nur SyncFehler,
    Zusammenführen danach ohne Absturz."""

    @classmethod
    def setUpClass(cls):
        """Ein Schlüssel für alle Runden (Ableiten kostet Zeit)."""
        cls.salz = bytes(range(16))
        cls.schluessel = sicherung.schluessel_ableiten("probe-passwort", cls.salz, sicherung.RUNDEN_MIN)

    def packen(self, klar: bytes) -> bytes:
        """Gültig verschlüsselte Datei mit beliebigem Klartext (auch einem kaputten Kopf), wie sicherung.packen."""
        einmal = bytes(16)
        kopf = sicherung.KOPF.pack(sicherung.KENNUNG, sicherung.FORMAT, sicherung.ABLEITUNG_PBKDF2, sicherung.RUNDEN_MIN, self.salz, einmal,
                                   sicherung._probe(self.schluessel, self.salz))
        return kopf + aes.verschluesseln(self.schluessel[:aes.SCHLUESSEL], einmal[:aes.EINMAL], zlib.compress(klar), kopf)

    def lesen_und_vereinen(self, inhalt: bytes, runde):
        """paket_lesen, bei Erfolg zusammenführen in die eigene Datenbank; Ablehnung lässt den Bestand gleich."""
        vorher = auszug(self.db)
        try:
            fremd = sync.paket_lesen(inhalt)
        except ERLAUBT_SYNC:
            return
        except Exception as e:
            self.fail(f"Runde {runde}: {e!r}")
        try:
            sync.zusammenfuehren(self.db, fremd)
        except ERLAUBT_SYNC:
            self.unveraendert(vorher, f"Runde {runde}")
        except Exception as e:
            self.fail(f"Runde {runde}: zusammenführen {e!r}")

    def test_inhalt_verfaelscht(self):
        """Verfälschtes JSON der Sätze."""
        anderes = frisch(geraet="b2")
        routen_zeiten.tage_import(anderes, {"tage": TAGE})
        grund = json.loads(sync.paket(anderes))
        for runde in range(RUNDEN):
            d = verfaelschen(copy.deepcopy(grund), self.z)
            self.lesen_und_vereinen(json.dumps(d, ensure_ascii=False).encode("utf-8"), runde)

    def test_inhalt_bytes(self):
        """Kaputte Bytes statt JSON: kein UTF-8, abgeschnitten, zu tief verschachtelt."""
        anderes = frisch(geraet="b2")
        roh = sync.paket(anderes)
        for runde in range(RUNDEN):
            self.lesen_und_vereinen(bytes_verfaelschen(roh, self.z), runde)
        self.lesen_und_vereinen(b"[" * 100_000, "tief")

    def test_huelle_verfaelscht(self):
        """Bitkipper in der verschlüsselten Datei: GCM lehnt ab, nur SicherungFehler."""
        echt = sicherung.packen(sync.paket(self.db), "abgleich", self.schluessel, self.salz, sicherung.RUNDEN_MIN)
        for runde in range(RUNDEN):
            with self.assertRaises(sicherung.SicherungFehler, msg=f"Runde {runde}"):
                sicherung.auspacken(bytes_verfaelschen(echt, self.z), schluessel=self.schluessel)

    def test_klartext_gueltig_verschluesselt(self):
        """Richtig verschlüsselt, aber Längenfeld oder Kopf-JSON kaputt: nur SicherungFehler."""
        kopf = json.dumps({"art": "abgleich", "app": "1", "geraet": "b2"}).encode()
        gut = struct.pack(">I", len(kopf)) + kopf + sync.paket(self.db)
        faelle = [b"", b"\x00", gut[:3], struct.pack(">I", 2 ** 32 - 1) + kopf, struct.pack(">I", 3) + b"[1]",
                  struct.pack(">I", 4) + b"null", struct.pack(">I", 2) + b"\xff\xfe", struct.pack(">I", 200_000) + b"[" * 200_000]
        faelle += [bytes_verfaelschen(gut, self.z) for _ in range(RUNDEN)]
        for i, klar in enumerate(faelle):
            try:
                sicherung.auspacken(self.packen(klar), schluessel=self.schluessel)
            except sicherung.SicherungFehler:
                pass
            except Exception as e:
                self.fail(f"Fall {i}: {e!r}")

    def test_entpackt_riesig(self):
        """Kleine Datei, die sich über MAX_KLAR entpackt: abgelehnt, ohne alles zu entpacken."""
        klar = b"\x00" * (sicherung.MAX_KLAR + 1)
        with self.assertRaises(sicherung.SicherungFehler):
            sicherung.auspacken(self.packen(klar), schluessel=self.schluessel)


if __name__ == "__main__":
    unittest.main()
