# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Auftrag 08.12.2026, A5 Selbst-Update Kern und Windows (tasks/schnittstelle-update.md) und Desktop-Funde 2, 3, 4, 5, 14
(Fundliste „huellen“ des Auftrags). Unabhängig vom Bauteam geschrieben, nur gegen die Schnittstelle: neue Namen werden erst im Test
eingebunden, damit jeder fehlende Teil einzeln rot wird. Keine Anfrage ins Netz (Anfrage und Download sind Attrappen oder ein Dienst auf 127.0.0.1),
kein echter Prozessstart, keine echte Datenbank. Signaturen rechnet ein eigener Signierer über libcrypto (unabhängig von signieren.py),
geprüft gegen RFC 8032 Testfall 1."""
import base64
import ctypes
import hashlib
import http.server
import importlib
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import types
import unittest
import zipfile
from contextlib import redirect_stdout
from datetime import date
from unittest import mock

import desktop
import server
import urheber
from daten import aes, sicherung, update

WURZEL = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, WURZEL)                                    # tests.vorlage und werkzeuge.bauen.* auch bei „discover -s tests“
from tests.vorlage import SERVER_TAKT  # noqa: E402

# RFC 8032, Abschnitt 7.1, TEST 1 (leere Nachricht): öffentlich bekannt, darum nur in Tests und im Prüf-Spiegel
RFC_GEHEIM = bytes.fromhex("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60")
RFC_OEFFENTLICH = bytes.fromhex("d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a")
RFC_SIGNATUR = bytes.fromhex("e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b")
ANDERER_GEHEIM = bytes(range(32))                             # zweites, erfundenes Paar für „falscher Schlüssel“
ED25519 = 1087                                                # EVP_PKEY_ED25519
EIGENE = "20261231.2359"                                      # eigene Version: letzter Augenblick des Jahres
NEU = "20270101.0000"                                         # Mitternacht, Jahreswechsel
RELEASE_DL = "https://github.com/davidsaluda/zeiterfassung-app/releases/download/v{v}/{d}"
GEHEIMER_TEXT = "interner-fehler-7f3a"                       # darf nie in einer Antwort oder Seite stehen
DOWNLOAD_HOSTS = {"github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"}
NUR_WINDOWS = unittest.skipUnless(os.name == "nt", "Die Desktop-Fassung gibt es nur für Windows")


def _libcrypto():
    """Eine libcrypto mit Ed25519-Signieren (gleiche Fundorte wie daten/aes.py) als eigenes ctypes-Objekt, oder None."""
    for kandidat in aes._kandidaten():
        try:
            lib = ctypes.CDLL(kandidat)
        except OSError:
            continue
        if all(hasattr(lib, f) for f in ("EVP_DigestSign", "EVP_PKEY_new_raw_private_key", "EVP_PKEY_get_raw_public_key")):
            z = ctypes.c_void_p
            lib.EVP_PKEY_new_raw_private_key.restype, lib.EVP_PKEY_new_raw_private_key.argtypes = z, [ctypes.c_int, z, ctypes.c_char_p, ctypes.c_size_t]
            lib.EVP_PKEY_get_raw_public_key.restype, lib.EVP_PKEY_get_raw_public_key.argtypes = ctypes.c_int, [z, ctypes.c_char_p, ctypes.POINTER(ctypes.c_size_t)]
            lib.EVP_MD_CTX_new.restype, lib.EVP_MD_CTX_new.argtypes = z, []
            lib.EVP_DigestSignInit.restype, lib.EVP_DigestSignInit.argtypes = ctypes.c_int, [z, z, z, z, z]
            lib.EVP_DigestSign.restype, lib.EVP_DigestSign.argtypes = ctypes.c_int, [z, ctypes.c_char_p, ctypes.POINTER(ctypes.c_size_t), ctypes.c_char_p, ctypes.c_size_t]
            lib.EVP_MD_CTX_free.restype, lib.EVP_MD_CTX_free.argtypes = None, [z]
            lib.EVP_PKEY_free.restype, lib.EVP_PKEY_free.argtypes = None, [z]
            return lib
    return None


LIB = _libcrypto()
MIT_LIBCRYPTO = unittest.skipUnless(LIB, "ohne libcrypto kein Ed25519 (dann gilt art = link)")


def mit_bauwerkzeug(name: str):
    """Überspringt eine Testklasse, wenn werkzeuge/bauen/<name> fehlt (Quelltext-Kopie: weitergabe_bauen.STAMM_DATEIEN nimmt es nicht mit)."""
    return unittest.skipUnless(os.path.isfile(os.path.join(WURZEL, "werkzeuge", "bauen", name)), f"{name} kommt nicht in die Quelltext-Kopie")


def ed_signieren(geheim: bytes, nachricht: bytes) -> bytes:
    """Ed25519-Signatur (64 Byte) über nachricht mit dem 32-Byte-Geheimnis, unabhängig vom Code des Bauteams."""
    pkey = LIB.EVP_PKEY_new_raw_private_key(ED25519, None, geheim, 32)
    ctx = LIB.EVP_MD_CTX_new()
    try:
        assert LIB.EVP_DigestSignInit(ctx, None, None, None, pkey) == 1
        puffer, laenge = ctypes.create_string_buffer(64), ctypes.c_size_t(64)
        assert LIB.EVP_DigestSign(ctx, puffer, ctypes.byref(laenge), nachricht, len(nachricht)) == 1
        return puffer.raw[:laenge.value]
    finally:
        LIB.EVP_MD_CTX_free(ctx)
        LIB.EVP_PKEY_free(pkey)


def ed_oeffentlich(geheim: bytes) -> bytes:
    """Öffentlicher Schlüssel (32 Byte) zum Geheimnis."""
    pkey = LIB.EVP_PKEY_new_raw_private_key(ED25519, None, geheim, 32)
    try:
        puffer, laenge = ctypes.create_string_buffer(32), ctypes.c_size_t(32)
        assert LIB.EVP_PKEY_get_raw_public_key(pkey, puffer, ctypes.byref(laenge)) == 1
        return puffer.raw[:laenge.value]
    finally:
        LIB.EVP_PKEY_free(pkey)


def erwartete_nachricht(version: str, datei: str, sha: str) -> bytes:
    """Signierte Nachricht genau nach Schnittstelle U, Abschnitt „Signatur“ (eigene Nachbildung als Orakel)."""
    return f"zeiterfassung-update/1\n{version}\n{datei}\n{sha}\n".encode("ascii")


def abbruch(test, aufruf, *args):
    """aufruf(*args) muss abbrechen (Ausnahme oder SystemExit), aber nicht wegen eines Programmierfehlers (fehlender Name, falsche Argumente)."""
    try:
        aufruf(*args)
    except (AttributeError, NameError, TypeError, ImportError) as e:
        test.fail(f"kein Abbruch, sondern Programmierfehler: {type(e).__name__}")
    except BaseException:
        return
    test.fail("kein Abbruch")


def fehler_text(schluessel: str) -> str:
    """Der feste Text aus update.FEHLER (fehlt der Name, wird der Test mit AttributeError rot)."""
    return update.FEHLER[schluessel]


def zip_bauen(pfad: str, eintraege: dict, symlink: str = "") -> str:
    """Zip mit eintraege {Name: Bytes}; symlink: Name eines Eintrags, der als symbolischer Verweis markiert wird."""
    with zipfile.ZipFile(pfad, "w", zipfile.ZIP_DEFLATED) as z:
        for name, inhalt in eintraege.items():
            info = zipfile.ZipInfo(name)
            if name == symlink:
                info.create_system, info.external_attr = 3, (0o120777 << 16)
            z.writestr(info, inhalt)
    return pfad


GUTE_ZIP = {"Zeiterfassung/Zeiterfassung.exe": b"MZ-attrappe-neu", "Zeiterfassung/_internal/web/index.html": b"<!doctype html>"}


class Umgebung(unittest.TestCase):
    """Rahmen: eigener Datenordner, keine Update-Schalter aus der Umgebung, Plattform und Version nach dem Test wie vorher."""

    def setUp(self):
        """Temp-Ordner und eine saubere Umgebung (ohne HO_OHNE_UPDATE, HO_UPDATE_SPIEGEL, HO_UPDATE_EIGENE)."""
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.wurzel = t.name
        self.daten = os.path.join(t.name, "daten")
        os.makedirs(self.daten)
        umgebung = mock.patch.dict(os.environ)
        umgebung.start()
        self.addCleanup(umgebung.stop)
        for k in ("HO_OHNE_UPDATE", "HO_UPDATE_SPIEGEL", "HO_UPDATE_EIGENE", "HO_PLATTFORM"):
            os.environ.pop(k, None)

    def version(self, wert: str):
        """Eigene Version für diesen Test (urheber und update, wie test_kern_routen)."""
        for ziel in (mock.patch.object(urheber, "VERSION", wert), mock.patch.object(update, "VERSION", wert)):
            ziel.start()
            self.addCleanup(ziel.stop)


# ---------------------------------------------------------------- Orakel
@MIT_LIBCRYPTO
class EigenerSignierer(unittest.TestCase):
    """Selbstprüfung des Test-Signierers: Bricht sie, ist der Test kaputt, nicht die App."""

    def test_rfc8032_testfall_1(self):
        """Der Signierer erzeugt aus dem RFC-Geheimnis genau den RFC-Schlüssel und die RFC-Signatur der leeren Nachricht."""
        self.assertEqual(ed_oeffentlich(RFC_GEHEIM), RFC_OEFFENTLICH)
        self.assertEqual(ed_signieren(RFC_GEHEIM, b""), RFC_SIGNATUR)


# ---------------------------------------------------------------- Konstanten und Nachricht
class Grenzen(unittest.TestCase):
    """Schnittstelle U, „Grenzen“: feste Werte in update.py."""

    def test_download_hosts_genau(self):
        """Genau die drei gemessenen bzw. benannten GitHub-Hosts, kein weiterer."""
        self.assertEqual(set(update.DOWNLOAD_HOSTS), DOWNLOAD_HOSTS)

    def test_zahlen(self):
        """Höchstens 3 Weiterleitungen, Paket 64 MiB, Signatur 1 KiB, Zeitlimit 30 s je Lesen."""
        self.assertEqual((update.MAX_WEITER, update.MAX_PAKET, update.MAX_SIG), (3, 64 * 1024 * 1024, 1024))

    def test_download_pfad(self):
        """browser_download_url: nur Pfade unter releases/download/v<JJJJMMTT.HHMM>/ des App-Repos."""
        import re
        muster = re.compile(update.DOWNLOAD_PFAD) if isinstance(update.DOWNLOAD_PFAD, str) else update.DOWNLOAD_PFAD
        self.assertTrue(muster.fullmatch(f"/davidsaluda/zeiterfassung-app/releases/download/v{NEU}/Zeiterfassung-Windows.zip"))
        self.assertTrue(muster.fullmatch(f"/davidsaluda/zeiterfassung-app/releases/download/v{NEU}/Zeiterfassung-Windows.zip.sig"))
        for falsch in (f"/fremd/zeiterfassung-app/releases/download/v{NEU}/Zeiterfassung-Windows.zip",
                       f"/davidsaluda/zeiterfassung-app/releases/download/v{NEU}/../x.zip",
                       f"/davidsaluda/zeiterfassung-app/releases/download/v{NEU}/a/b.zip",
                       f"/davidsaluda/zeiterfassung-app/releases/download/v{NEU}/Zeiterfassung-Windows.zip?x=1",
                       "/davidsaluda/zeiterfassung-app/releases/download/v2027010.0000/Zeiterfassung-Windows.zip",
                       "/davidsaluda/zeiterfassung-app/releases/download/vlatest/Zeiterfassung-Windows.zip"):
            with self.subTest(falsch=falsch):
                self.assertIsNone(muster.fullmatch(falsch))

    def test_fehlertexte_ohne_interna(self):
        """Alle Schlüssel aus der Schnittstelle, Texte kurz und ohne Pfade oder Ausnahmen."""
        self.assertEqual(set(update.FEHLER), {"netz", "groesse", "host", "signatur", "zip", "ordner", "start", "abgebrochen", "android", "tausch", "daten"})
        for text in update.FEHLER.values():
            self.assertNotRegex(text, r"[\\/]|Error|Exception|Traceback")

    def test_nachricht_bindet_version_und_datei(self):
        """update.nachricht ist genau die Form aus der Schnittstelle (ASCII, Zeilenenden \\n)."""
        sha = "ab" * 32
        self.assertEqual(update.nachricht(NEU, "Zeiterfassung-Windows.zip", sha), erwartete_nachricht(NEU, "Zeiterfassung-Windows.zip", sha))


@MIT_LIBCRYPTO
class Signatur(unittest.TestCase):
    """app/daten/signatur.py: Ed25519 nach RFC 8032 über libcrypto."""

    def signatur(self):
        """Das neue Modul (fehlt es, wird der Test mit ImportError rot)."""
        return importlib.import_module("daten.signatur")

    def test_rfc_gueltig(self):
        """RFC 8032 Testfall 1 gilt; der Selbsttest meldet True."""
        s = self.signatur()
        self.assertIs(s.pruefen(RFC_OEFFENTLICH, RFC_SIGNATUR, b""), True)
        self.assertIs(s.selbsttest(), True)

    def test_verfaelscht_und_falscher_schluessel(self):
        """Ein Bit in Signatur oder Nachricht, oder ein anderer Schlüssel: False."""
        s = self.signatur()
        kaputt = bytes([RFC_SIGNATUR[0] ^ 1]) + RFC_SIGNATUR[1:]
        self.assertIs(s.pruefen(RFC_OEFFENTLICH, kaputt, b""), False)
        self.assertIs(s.pruefen(RFC_OEFFENTLICH, RFC_SIGNATUR, b"\x00"), False)
        self.assertIs(s.pruefen(ed_oeffentlich(ANDERER_GEHEIM), RFC_SIGNATUR, b""), False)

    def test_falsche_laengen(self):
        """Schlüssel nicht 32 Byte oder Signatur nicht 64 Byte: False statt Ausnahme (auch leer)."""
        s = self.signatur()
        for schluessel, sig in ((RFC_OEFFENTLICH[:31], RFC_SIGNATUR), (RFC_OEFFENTLICH + b"\x00", RFC_SIGNATUR), (b"", RFC_SIGNATUR),
                                (RFC_OEFFENTLICH, RFC_SIGNATUR[:63]), (RFC_OEFFENTLICH, RFC_SIGNATUR + b"\x00"), (RFC_OEFFENTLICH, b"")):
            with self.subTest(schluessel=len(schluessel), sig=len(sig)):
                self.assertIs(s.pruefen(schluessel, sig, b""), False)

    def test_ohne_libcrypto_false(self):
        """Findet die App keine libcrypto, ist jede Signatur ungültig (dann nur Link, kein Selbst-Update)."""
        s = self.signatur()
        with mock.patch.object(aes, "_mitgeliefert", lambda: iter(())), mock.patch("ctypes.CDLL", side_effect=OSError("keine")):
            self.addCleanup(importlib.reload, s)
            self.assertIs(importlib.reload(s).pruefen(RFC_OEFFENTLICH, RFC_SIGNATUR, b""), False)

    def test_nur_ctypes_kein_netz(self):
        """signatur.py bindet kein Netz-Modul ein."""
        import ast
        with open(os.path.join(WURZEL, "app", "daten", "signatur.py"), encoding="utf-8") as f:
            baum = ast.parse(f.read())
        importe = {a.name for k in ast.walk(baum) if isinstance(k, ast.Import) for a in k.names} | {k.module or "" for k in ast.walk(baum) if isinstance(k, ast.ImportFrom)}
        self.assertFalse({i for i in importe if i.split(".")[0] in ("urllib", "http", "socket", "ssl")})


# ---------------------------------------------------------------- Zustand und Fälligkeit
class Zustand(Umgebung):
    """geraet.json: neue Schlüssel mit Vorgaben; täglich fragen, wenn Auto-Update an."""

    def test_vorgaben_einer_alten_geraetedatei(self):
        """Eine geraet.json ohne die neuen Schlüssel liest sich mit den Vorgaben (ab Werk an)."""
        with open(os.path.join(self.daten, sicherung.GERAET_DATEI), "w", encoding="utf-8") as f:
            json.dump({"update_pruefen": True}, f)
        g = sicherung.geraet_lesen(self.daten)
        self.assertEqual({k: g[k] for k in ("update_auto", "update_bereit", "update_fehler", "update_installiert", "update_gemeldet", "update_abgelehnt")},
                         {"update_auto": True, "update_bereit": None, "update_fehler": "", "update_installiert": "", "update_gemeldet": "", "update_abgelehnt": ""})

    def test_taeglich_mit_auto_update(self):
        """Auto-Update an in einer Fassung, die selbst installiert: Abstand 1 Tag, auch über Jahreswechsel und Schalttag; Uhr in der Zukunft: sofort.
        (update_auto ist ab Werk überall an, auch am Server; täglich gilt darum nur, wo art() nicht "link" ist.)"""
        with mock.patch.object(update, "art", lambda: "still"):
            for zuletzt, heute in (("2026-12-31", date(2027, 1, 1)), ("2028-02-28", date(2028, 2, 29)), ("2028-02-29", date(2028, 3, 1)),
                                   ("2027-06-01", date(2027, 5, 31))):
                with self.subTest(zuletzt=zuletzt, heute=heute):
                    self.assertTrue(update.faellig({"update_pruefen": True, "update_auto": True, "update_zuletzt": zuletzt}, heute))

    def test_server_mit_auto_update_weiter_30_tage(self):
        """Server (Docker) installiert nie selbst (art "link"): trotz update_auto ab Werk nur alle 30 Tage, nie täglich bei GitHub."""
        os.environ["HO_PLATTFORM"] = "server"
        self.assertEqual(update.art(), "link")
        g = {"update_pruefen": True, "update_auto": True, "update_zuletzt": "2026-12-31"}
        self.assertFalse(update.faellig(g, date(2027, 1, 1)))
        self.assertTrue(update.faellig(g, date(2027, 1, 30)))

    def test_gleicher_tag_nicht_doppelt(self):
        """Am selben Tag kein zweiter Versuch, auch mit Auto-Update."""
        self.assertFalse(update.faellig({"update_pruefen": True, "update_auto": True, "update_zuletzt": "2027-01-01", "update_versuch": "2027-01-01"}, date(2027, 1, 1)))

    def test_ohne_auto_update_weiter_30_tage(self):
        """Auto-Update aus: wie bisher alle 30 Tage (nur Abfrage und Hinweis)."""
        g = {"update_pruefen": True, "update_auto": False, "update_zuletzt": "2026-12-31"}
        self.assertFalse(update.faellig(g, date(2027, 1, 1)))
        self.assertTrue(update.faellig(g, date(2027, 1, 30)))

    def test_pruefen_aus_heisst_auch_kein_laden(self):
        """update_pruefen aus: nie fällig, auch nicht mit Auto-Update."""
        self.assertFalse(update.faellig({"update_pruefen": False, "update_auto": True}, date(2027, 1, 1)))

    def test_schalten_auto_nur_bool(self):
        """schalten_auto nimmt nur True/False; alles andere ist eine Meldung ohne den Wert selbst."""
        from daten import konfig
        self.assertIs(update.schalten_auto(self.daten, False)["update_auto"], False)
        self.assertIs(sicherung.geraet_lesen(self.daten)["update_auto"], False)
        for falsch in (1, 0, "an", None, "<script>"):
            with self.subTest(falsch=falsch), self.assertRaises(konfig.Meldung) as m:
                update.schalten_auto(self.daten, falsch)
            self.assertNotIn("<script>", str(m.exception))
        self.assertIs(sicherung.geraet_lesen(self.daten)["update_auto"], False)


# ---------------------------------------------------------------- pruefen und paket_laden (Attrappen)
class LadenGrundlage(Umgebung):
    """Rahmen für pruefen und paket_laden: Attrappen für Antwort, Signatur und Download (ohne eigene Tests)."""

    PAKET = b"PK-attrappe-apk" * 64

    def setUp(self):
        """Eigene Version EIGENE, Prüfschlüssel RFC als öffentlicher Schlüssel, Plattform Android (kein Ordner-Tausch)."""
        super().setUp()
        self.version(EIGENE)
        p = mock.patch.object(update, "OEFFENTLICH", RFC_OEFFENTLICH, create=True)
        p.start()
        self.addCleanup(p.stop)
        os.environ["HO_PLATTFORM"] = "android"
        self.datei = update.DATEIEN["android"]

    def antwort(self, tag=NEU, groesse=None, mit_sig=True, url=None, datei=None):
        """GitHub-Antwort wie releases/latest mit assets (Paket und .sig)."""
        datei = datei or self.datei
        url = url or RELEASE_DL.format(v=tag, d=datei)
        assets = [{"name": datei, "size": len(self.PAKET) if groesse is None else groesse, "browser_download_url": url}]
        if mit_sig:
            assets.append({"name": datei + ".sig", "size": 89, "browser_download_url": url + ".sig"})
        return json.dumps({"tag_name": "v" + tag, "assets": assets}).encode()

    def gepruefte(self, **kw):
        """pruefen mit der Attrappe-Antwort am 01.01.2027 (Jahreswechsel). -> geraet.json danach."""
        update.pruefen(self.daten, date(2027, 1, 1), anfrage=lambda adresse: (200, self.antwort(**kw)))
        return sicherung.geraet_lesen(self.daten)

    def sig(self, version=NEU, datei=None, geheim=RFC_GEHEIM, inhalt=None):
        """.sig-Inhalt (Base64 + Zeilenende) über nachricht(version, datei, sha256(inhalt))."""
        sha = hashlib.sha256(self.PAKET if inhalt is None else inhalt).hexdigest()
        return base64.b64encode(ed_signieren(geheim, erwartete_nachricht(version, datei or self.datei, sha))) + b"\n"

    def holer(self, paket=None, sig=None, fehler_bei=None):
        """Attrappe für holen(url, ziel_datei, groesse): schreibt Paket bzw. .sig; fehler_bei="paket" schreibt halb und bricht mit OSError ab."""
        aufrufe = []

        def holen(url, ziel, groesse):
            """Schreibt den Inhalt passend zur Adresse nach ziel (oder bricht ab)."""
            aufrufe.append(url)
            inhalt = (self.sig() if sig is None else sig) if url.endswith(".sig") else (self.PAKET if paket is None else paket)
            with open(ziel, "wb") as f:
                f.write(inhalt[: len(inhalt) // 2] if fehler_bei == ("sig" if url.endswith(".sig") else "paket") else inhalt)
            if fehler_bei == ("sig" if url.endswith(".sig") else "paket"):
                raise OSError("Verbindung abgebrochen " + GEHEIMER_TEXT)
        holen.aufrufe = aufrufe
        return holen

    def update_ordner(self):
        """Dateien unter <daten>/update/ (leer, wenn es den Ordner nicht gibt)."""
        ordner = os.path.join(self.daten, "update")
        return sorted(os.listdir(ordner)) if os.path.isdir(ordner) else []

    def nicht_geladen(self, ergebnis, schluessel):
        """Gemeinsame Erwartung eines Fehlers: None, kein bereit, fester Fehlertext, keine Datei und kein .teil übrig."""
        g = sicherung.geraet_lesen(self.daten)
        self.assertIsNone(ergebnis)
        self.assertIsNone(g["update_bereit"])
        self.assertEqual(g["update_fehler"], fehler_text(schluessel))
        self.assertNotIn(GEHEIMER_TEXT, json.dumps(g))
        self.assertEqual([n for n in self.update_ordner() if n != "lebenszeichen.json"], [])
        self.assertIsNone(update.bereit(self.daten))



@MIT_LIBCRYPTO
class Laden(LadenGrundlage):
    """pruefen merkt das Paket der eigenen Fassung, paket_laden lädt und prüft (Attrappe statt Netz)."""

    def test_pruefen_merkt_paket_der_eigenen_fassung(self):
        """Nur die Datei der eigenen Fassung samt .sig-Adresse; tag ohne „v“."""
        g = self.gepruefte()
        url = RELEASE_DL.format(v=NEU, d=self.datei)
        erwartet = {"version": NEU, "datei": self.datei, "groesse": len(self.PAKET), "url": url, "sig_url": url + ".sig"}
        self.assertEqual({k: g["update_paket"][k] for k in erwartet}, erwartet)      # dazu sig_groesse und sha256 (Grenze der .sig, Prüfsumme der API)

    def test_gutes_paket_wird_bereit(self):
        """Gültige Signatur über Version, Datei und SHA-256: bereit mit Version, Datei, SHA-256 und Größe; Datei liegt unter update/."""
        self.gepruefte()
        holen = self.holer()
        r = update.paket_laden(self.daten, "android", holen=holen)
        erwartet = {"version": NEU, "datei": self.datei, "sha256": hashlib.sha256(self.PAKET).hexdigest(), "groesse": len(self.PAKET),
                    "sig": self.sig().strip().decode()}   # Sicherheit Nr. 4: Signatur bleibt für die Prüfung vor dem Entpacken
        self.assertEqual(r, erwartet)
        self.assertEqual(sicherung.geraet_lesen(self.daten)["update_bereit"], erwartet)
        self.assertEqual(update.bereit(self.daten), erwartet)
        with open(os.path.join(self.daten, "update", self.datei), "rb") as f:
            self.assertEqual(f.read(), self.PAKET)
        self.assertEqual(sorted(holen.aufrufe), sorted([RELEASE_DL.format(v=NEU, d=self.datei), RELEASE_DL.format(v=NEU, d=self.datei) + ".sig"]))

    def test_bereit_prueft_datei_erneut(self):
        """Wird die geladene Datei danach verändert, ist sie nicht mehr bereit (SHA-256 neu gerechnet)."""
        self.gepruefte()
        update.paket_laden(self.daten, "android", holen=self.holer())
        with open(os.path.join(self.daten, "update", self.datei), "r+b") as f:
            f.write(b"X")
        self.assertIsNone(update.bereit(self.daten))

    def test_signatur_falscher_schluessel(self):
        """Mit einem anderen Schlüssel signiert: signatur, Datei gelöscht."""
        self.gepruefte()
        self.nicht_geladen(update.paket_laden(self.daten, "android", holen=self.holer(sig=self.sig(geheim=ANDERER_GEHEIM))), "signatur")

    def test_signatur_einer_anderen_version(self):
        """Altes signiertes Paket unter neuem Tag (Nachricht nennt eine andere Version): signatur."""
        self.gepruefte()
        self.nicht_geladen(update.paket_laden(self.daten, "android", holen=self.holer(sig=self.sig(version="20261201.1742"))), "signatur")

    def test_signatur_einer_anderen_datei(self):
        """Signatur der Windows-Zip für die APK: signatur."""
        self.gepruefte()
        self.nicht_geladen(update.paket_laden(self.daten, "android", holen=self.holer(sig=self.sig(datei=update.DATEIEN["desktop"]))), "signatur")

    def test_signatur_kein_base64_und_zu_lang(self):
        """.sig ohne Base64 oder größer als MAX_SIG: signatur."""
        for sig in (b"!!kein base64!!\n", b"A" * 2000, b"", base64.b64encode(b"\x00" * 63)):
            with self.subTest(sig=sig[:20]):
                sicherung.geraet_aendern(self.daten, update_versuch="", update_zuletzt="", update_fehler="", update_ladeversuch="")   # paket_laden: höchstens einmal am Tag
                self.gepruefte()
                self.nicht_geladen(update.paket_laden(self.daten, "android", holen=self.holer(sig=sig)), "signatur")

    def test_ohne_sig_anhang_kein_paket(self):
        """Fehlt die .sig im Release, wird nichts bereit (und keine Datei bleibt liegen)."""
        self.gepruefte(mit_sig=False)
        self.assertIsNone(update.paket_laden(self.daten, "android", holen=self.holer()))
        self.assertIsNone(sicherung.geraet_lesen(self.daten)["update_bereit"])
        self.assertEqual(self.update_ordner(), [])

    def test_zu_gross_laut_api_ohne_laden(self):
        """size über MAX_PAKET: groesse, ohne einen Download zu beginnen."""
        self.gepruefte(groesse=64 * 1024 * 1024 + 1)
        holen = self.holer()
        self.nicht_geladen(update.paket_laden(self.daten, "android", holen=holen), "groesse")
        self.assertEqual(holen.aufrufe, [])

    def test_null_bytes_nie_bereit(self):
        """Grenzfall 0: ein leeres Paket (size 0) wird nie bereit."""
        self.gepruefte(groesse=0)
        self.assertIsNone(update.paket_laden(self.daten, "android", holen=self.holer(paket=b"")))
        self.assertIsNone(update.bereit(self.daten))

    def test_abbruch_mitten_im_download(self):
        """Verbindung bricht mitten im Paket ab: netz, halbe Datei weg, keine Details der Ausnahme im Zustand."""
        self.gepruefte()
        self.nicht_geladen(update.paket_laden(self.daten, "android", holen=self.holer(fehler_bei="paket")), "netz")

    def test_fremde_download_adresse(self):
        """browser_download_url auf einem fremden Host oder Pfad: host, nichts geladen."""
        for url in ("https://boese.example/davidsaluda/zeiterfassung-app/releases/download/v20270101.0000/Zeiterfassung-Android.apk",
                    "http://github.com/davidsaluda/zeiterfassung-app/releases/download/v20270101.0000/Zeiterfassung-Android.apk",
                    "https://github.com/fremd/zeiterfassung-app/releases/download/v20270101.0000/Zeiterfassung-Android.apk",
                    "https://github.com.boese.example/davidsaluda/zeiterfassung-app/releases/download/v20270101.0000/Zeiterfassung-Android.apk"):
            with self.subTest(url=url):
                sicherung.geraet_aendern(self.daten, update_versuch="", update_zuletzt="", update_fehler="", update_paket=None, update_ladeversuch="")
                self.gepruefte(url=url)
                holen = self.holer()
                ergebnis = update.paket_laden(self.daten, "android", holen=holen)
                self.assertIsNone(ergebnis)
                self.assertEqual(holen.aufrufe, [])
                self.assertIsNone(sicherung.geraet_lesen(self.daten)["update_bereit"])

    def test_nie_zurueck_nie_dieselbe(self):
        """Tag gleich oder älter als die eigene Version oder als update_installiert: nichts geladen."""
        for tag, installiert in ((EIGENE, ""), ("20261231.2358", ""), (NEU, NEU), ("20270101.0001", "20270102.0000")):
            with self.subTest(tag=tag, installiert=installiert):
                sicherung.geraet_aendern(self.daten, update_versuch="", update_zuletzt="", update_fehler="", update_paket=None, update_installiert=installiert)
                self.gepruefte(tag=tag)
                holen = self.holer(sig=self.sig(version=tag))
                self.assertIsNone(update.paket_laden(self.daten, "android", holen=holen))
                self.assertEqual(holen.aufrufe, [])
                self.assertIsNone(update.bereit(self.daten))

    def test_bereit_verfaellt_wenn_eigene_version_aufholt(self):
        """Ist die eigene Version inzwischen gleich der bereiten (z. B. von Hand installiert), ist nichts mehr bereit."""
        self.gepruefte()
        update.paket_laden(self.daten, "android", holen=self.holer())
        self.version(NEU)
        self.assertIsNone(update.bereit(self.daten))

    def test_installiert_melden_und_lebenszeichen(self):
        """Neue Fassung läuft: installiert_melden setzt update_installiert und leert update/, danach schreibt lebenszeichen die Version
        (Reihenfolge wie desktop._lebenszeichen; das Lebenszeichen bleibt, das Hilfsprogramm des Tauschs liest es noch)."""
        self.gepruefte()
        update.paket_laden(self.daten, "android", holen=self.holer())
        self.version(NEU)
        self.assertEqual(update.installiert_melden(self.daten), NEU)
        g = sicherung.geraet_lesen(self.daten)
        self.assertEqual((g["update_installiert"], g["update_bereit"]), (NEU, None))
        self.assertEqual(self.update_ordner(), [])
        update.lebenszeichen(self.daten)
        with open(os.path.join(self.daten, "update", "lebenszeichen.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f), {"version": NEU})
        self.assertEqual(self.update_ordner(), ["lebenszeichen.json"])
        self.assertIsNone(update.installiert_melden(self.daten))       # nur einmal

    def test_auto_aus_nur_hinweis(self):
        """update_auto aus: pruefen merkt den Hinweis wie heute, die Automatik lädt nichts (paket_laden ohne Wirkung)."""
        update.schalten_auto(self.daten, False)
        self.gepruefte()
        holen = self.holer()
        self.assertIsNone(update.paket_laden(self.daten, "android", holen=holen))
        self.assertEqual(holen.aufrufe, [])
        self.assertEqual(update.hinweis(sicherung.geraet_lesen(self.daten)), NEU)


# ---------------------------------------------------------------- _holen gegen einen Dienst auf 127.0.0.1 (Prüf-Spiegel)
class SpiegelDienst(http.server.BaseHTTPRequestHandler):
    """Kleiner Spiegel nur für Tests: Pfade steuern Weiterleitungen und Fehler. Merkt jeden Pfad in der Klasse."""
    INHALT = b"0123456789" * 100
    gesehen = []

    def do_GET(self):
        """Antwortet je nach Pfad mit Inhalt, Weiterleitung oder abgebrochener Antwort."""
        type(self).gesehen.append(self.path)
        port = self.server.server_address[1]
        ziele = {"/weiter": f"http://127.0.0.1:{port}/datei", "/fremd": "http://boese.example/datei", "/https-fremd": "https://boese.example/datei",
                 "/github": "https://github.com/davidsaluda/zeiterfassung-app/releases/download/v20270101.0000/Zeiterfassung-Windows.zip"}
        if self.path in ziele:
            return self.weiter(ziele[self.path])
        if self.path.startswith("/kette"):
            n = int(self.path[6:] or 0)
            return self.weiter(f"http://127.0.0.1:{port}/kette{n + 1}" if n < 5 else f"http://127.0.0.1:{port}/datei")
        if self.path == "/kurz":
            self.send_response(200)
            self.send_header("Content-Length", str(len(self.INHALT)))
            self.end_headers()
            self.wfile.write(self.INHALT[:100])
            self.wfile.flush()
            self.connection.shutdown(2)
            return
        self.send_response(200)
        self.send_header("Content-Length", str(len(self.INHALT)))
        self.end_headers()
        self.wfile.write(self.INHALT)

    def weiter(self, ziel):
        """302 auf ziel."""
        self.send_response(302)
        self.send_header("Location", ziel)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *a):
        """Kein Protokoll auf der Konsole."""


class Holen(Umgebung):
    """update._holen: Weiterleitung nur zwischen erlaubten Hosts, Länge genau, .teil nur bis zum Erfolg. Im Prüf-Spiegel (Prüfversion) gegen 127.0.0.1."""

    def setUp(self):
        """Spiegel-Dienst starten, Prüfversion, HO_UPDATE_SPIEGEL auf ihn."""
        super().setUp()
        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), SpiegelDienst)
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        self.basis = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        SpiegelDienst.gesehen = []
        self.version(urheber.PRUEFVERSION)
        os.environ.update(HO_UPDATE_SPIEGEL=self.basis, HO_UPDATE_EIGENE=EIGENE)
        self.ziel = os.path.join(self.wurzel, "ziel.bin")

    def holen_fehler(self, pfad, groesse=len(SpiegelDienst.INHALT)):
        """_holen muss mit UpdateFehler enden. -> der feste Text."""
        with self.assertRaises(update.UpdateFehler) as f:
            update._holen(self.basis + pfad, self.ziel, groesse)
        self.assertFalse(os.path.exists(self.ziel))
        self.assertFalse(os.path.exists(self.ziel + ".teil"))
        return f.exception.text

    def test_eine_weiterleitung_im_spiegel(self):
        """302 auf denselben erlaubten Host: Datei genau mit Inhalt, kein .teil."""
        update._holen(self.basis + "/weiter", self.ziel, len(SpiegelDienst.INHALT))
        with open(self.ziel, "rb") as f:
            self.assertEqual(f.read(), SpiegelDienst.INHALT)
        self.assertFalse(os.path.exists(self.ziel + ".teil"))

    def test_weiterleitung_auf_fremden_host(self):
        """Weiterleitung auf einen Host außerhalb der Liste (auch GitHub ist im Spiegel nicht erlaubt): host, ohne Anfrage dorthin."""
        for pfad in ("/fremd", "/https-fremd", "/github"):
            with self.subTest(pfad=pfad):
                self.assertEqual(self.holen_fehler(pfad), fehler_text("host"))

    def test_mehr_als_drei_weiterleitungen(self):
        """Vierte Weiterleitung: host; höchstens 4 Anfragen beim Spiegel."""
        self.assertEqual(self.holen_fehler("/kette"), fehler_text("host"))
        self.assertLessEqual(len(SpiegelDienst.gesehen), 4)

    def test_weniger_bytes_als_angekuendigt(self):
        """Abbruch mitten in der Antwort: netz, .teil gelöscht."""
        self.assertEqual(self.holen_fehler("/kurz"), fehler_text("netz"))

    def test_mehr_bytes_als_size(self):
        """Mehr Bytes als die API ankündigte: groesse."""
        self.assertEqual(self.holen_fehler("/datei", groesse=10), fehler_text("groesse"))

    def test_weniger_bytes_als_size(self):
        """Weniger Bytes als die API ankündigte (vollständige Antwort): netz."""
        self.assertEqual(self.holen_fehler("/datei", groesse=len(SpiegelDienst.INHALT) + 1), fehler_text("netz"))

    def test_spiegel_fragt_den_spiegel(self):
        """In der Prüfversion fragt pruefen den Spiegel statt GitHub, mit HO_UPDATE_EIGENE als eigener Version."""
        adressen = []
        update.pruefen(self.daten, date(2027, 1, 1), anfrage=lambda a: (adressen.append(a), (200, b'{"tag_name": "v20270101.0000", "assets": []}'))[1])
        self.assertEqual(adressen, [self.basis + "/repos/davidsaluda/zeiterfassung-app/releases/latest"])
        self.assertEqual(update.hinweis(sicherung.geraet_lesen(self.daten)), NEU)


class SpiegelInRelease(Umgebung):
    """HO_UPDATE_SPIEGEL ist in einer gestempelten Fassung wirkungslos."""

    def setUp(self):
        """Gestempelte Version, Spiegel-Umgebung gesetzt."""
        super().setUp()
        self.version(EIGENE)
        os.environ.update(HO_UPDATE_SPIEGEL="http://127.0.0.1:9", HO_UPDATE_EIGENE="20000101.0000")

    def test_fragt_weiter_github(self):
        """pruefen geht an RELEASE_API (GitHub), nicht an den Spiegel; HO_UPDATE_EIGENE zählt nicht."""
        adressen = []
        update.pruefen(self.daten, date(2027, 1, 1), anfrage=lambda a: (adressen.append(a), (200, b'{"tag_name": "v20261231.2359", "assets": []}'))[1])
        self.assertEqual(adressen, [update.RELEASE_API])
        self.assertIsNone(update.hinweis(sicherung.geraet_lesen(self.daten)))     # gleiche Version wie die eigene: kein Hinweis

    def test_http_und_localhost_verboten(self):
        """_holen lehnt in der gestempelten Fassung http://127.0.0.1 ab, bevor eine Verbindung entsteht (Port 9 hört nicht)."""
        ziel = os.path.join(self.wurzel, "z.bin")
        with self.assertRaises(update.UpdateFehler) as f:
            update._holen("http://127.0.0.1:9/datei", ziel, 10)
        self.assertEqual(f.exception.text, fehler_text("host"))

    def test_pruefschluessel_nicht_in_release(self):
        """Der öffentlich bekannte Prüfschlüssel (RFC 8032) ist nie der Schlüssel der Release-Fassung."""
        self.assertNotEqual(bytes(update.OEFFENTLICH), RFC_OEFFENTLICH)
        self.assertEqual(bytes(update.PRUEF_OEFFENTLICH), RFC_OEFFENTLICH)


# ---------------------------------------------------------------- Zip und Windows-Tausch
class Zip(Umgebung):
    """update.zip_pruefen und entpacken: nur ein sauberer Ordner „Zeiterfassung/“ mit Zeiterfassung.exe."""

    def zip(self, eintraege, symlink=""):
        """Zip im Temp-Ordner."""
        return zip_bauen(os.path.join(self.wurzel, f"p{len(os.listdir(self.wurzel))}.zip"), eintraege, symlink)

    def test_gute_zip(self):
        """Der Normalfall geht durch und entpackt den Inhalt von Zeiterfassung/ nach ziel."""
        z = self.zip(GUTE_ZIP)
        update.zip_pruefen(z)
        ziel = os.path.join(self.wurzel, "App.neu")
        update.entpacken(z, ziel)
        with open(os.path.join(ziel, "Zeiterfassung.exe"), "rb") as f:
            self.assertEqual(f.read(), b"MZ-attrappe-neu")
        self.assertTrue(os.path.isfile(os.path.join(ziel, "_internal", "web", "index.html")))

    def test_boese_zips(self):
        """.., absolute Pfade, Laufwerk, Backslash-.., Symlink, anderer Kopfordner, ohne exe: zip; ziel bleibt leer bzw. fehlt."""
        exe = {"Zeiterfassung/Zeiterfassung.exe": b"MZ"}
        faelle = {"punkt-punkt": {**exe, "Zeiterfassung/../../boese.txt": b"x"}, "oben": {**exe, "../boese.txt": b"x"},
                  "absolut": {**exe, "/boese.txt": b"x"}, "laufwerk": {**exe, "C:/boese.txt": b"x"},
                  "laufwerk-relativ": {**exe, "C:boese.txt": b"x"}, "backslash": {**exe, "Zeiterfassung\\..\\..\\boese.txt": b"x"},
                  "unc": {**exe, "//server/freigabe/boese.txt": b"x"}, "anderer-kopf": {"Anders/Zeiterfassung.exe": b"MZ"},
                  "zweiter-kopf": {**exe, "Anders/x.txt": b"x"}, "ohne-exe": {"Zeiterfassung/_internal/x": b"x"}, "leer": {}}
        for name, eintraege in faelle.items():
            with self.subTest(fall=name):
                z = self.zip(eintraege)
                with self.assertRaises(update.UpdateFehler) as f:
                    update.zip_pruefen(z)
                self.assertEqual(f.exception.text, fehler_text("zip"))
                ziel = os.path.join(self.wurzel, "ziel-" + name)
                with self.assertRaises(update.UpdateFehler):
                    update.entpacken(z, ziel)
                self.assertFalse(os.path.exists(os.path.join(self.wurzel, "boese.txt")))
                self.assertFalse(os.path.isdir(ziel) and os.listdir(ziel))

    def test_symlink(self):
        """Ein Eintrag mit Symlink-Attribut: zip."""
        z = self.zip({**GUTE_ZIP, "Zeiterfassung/verweis": b"C:/Windows"}, symlink="Zeiterfassung/verweis")
        with self.assertRaises(update.UpdateFehler):
            update.zip_pruefen(z)

    def test_zu_viele_eintraege(self):
        """2000 Einträge gehen, 2001 nicht."""
        viele = {f"Zeiterfassung/d/{i}": b"" for i in range(1999)}
        update.zip_pruefen(self.zip({**viele, "Zeiterfassung/Zeiterfassung.exe": b"MZ"}))
        with self.assertRaises(update.UpdateFehler):
            update.zip_pruefen(self.zip({**viele, "Zeiterfassung/Zeiterfassung.exe": b"MZ", "Zeiterfassung/d/extra": b""}))

    def test_zu_gross_entpackt(self):
        """Mehr als 512 MiB entpackt (Zip-Bombe aus Nullen): zip."""
        z = os.path.join(self.wurzel, "bombe.zip")
        with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as zf:
            zf.writestr("Zeiterfassung/Zeiterfassung.exe", b"MZ")
            with zf.open("Zeiterfassung/null.bin", "w", force_zip64=True) as f:
                block = b"\x00" * (1024 * 1024)
                for _ in range(513):
                    f.write(block)
        with self.assertRaises(update.UpdateFehler):
            update.zip_pruefen(z)

    def test_ziel_darf_nicht_existieren(self):
        """entpacken überschreibt nie einen vorhandenen Ordner."""
        ziel = os.path.join(self.wurzel, "da")
        os.makedirs(ziel)
        abbruch(self, update.entpacken, self.zip(GUTE_ZIP), ziel)
        self.assertEqual(os.listdir(ziel), [])


@NUR_WINDOWS
@MIT_LIBCRYPTO
class WindowsPaket(LadenGrundlage):
    """paket_laden auf Windows: entpackt nach <App>.neu neben dem App-Ordner; böse Zip lässt nichts liegen."""

    def setUp(self):
        """Gebaute Fassung im Temp-Ordner vortäuschen (sys.frozen, sys.executable)."""
        super().setUp()
        os.environ["HO_PLATTFORM"] = "desktop"
        self.datei = update.DATEIEN["desktop"]
        self.app = os.path.join(self.wurzel, "Zeiterfassung")
        os.makedirs(self.app)
        with open(os.path.join(self.app, "Zeiterfassung.exe"), "wb") as f:
            f.write(b"MZ-attrappe-alt")
        for name, wert in (("executable", os.path.join(self.app, "Zeiterfassung.exe")), ("frozen", True)):
            p = mock.patch.object(sys, name, wert, create=True)
            p.start()
            self.addCleanup(p.stop)

    def paket(self, eintraege):
        """Zip-Bytes für PAKET."""
        z = zip_bauen(os.path.join(self.wurzel, "paket.zip"), eintraege)
        with open(z, "rb") as f:
            inhalt = f.read()
        os.remove(z)
        return inhalt

    def test_gutes_paket_nach_neu(self):
        """Gute Zip: Laden lässt App-Ordner und .neu unberührt; erst tausch_starten (Installieren) entpackt nach <App>.neu und startet von dort
        das Hilfsprogramm (Abweichung von der Schnittstelle: entpackt wird beim Installieren, nach erneuter Prüfung des SHA-256 durch bereit())."""
        self.PAKET = self.paket(GUTE_ZIP)
        self.gepruefte()
        self.assertIsNotNone(update.paket_laden(self.daten, "desktop", holen=self.holer()))
        self.assertFalse(os.path.exists(self.app + ".neu"))
        gestartet = []
        self.assertTrue(desktop.tausch_starten(self.daten, self.app, starten=lambda befehl, umgebung=None: gestartet.append(befehl)))
        with open(os.path.join(self.app + ".neu", "Zeiterfassung.exe"), "rb") as f:
            self.assertEqual(f.read(), b"MZ-attrappe-neu")
        self.assertEqual(gestartet[0][:3], [os.path.join(self.app + ".neu", "Zeiterfassung.exe"), "--tauschen", "--app"])
        with open(os.path.join(self.app, "Zeiterfassung.exe"), "rb") as f:
            self.assertEqual(f.read(), b"MZ-attrappe-alt")

    def test_zip_mit_punkt_punkt(self):
        """Signierte, aber böse Zip: zip, kein .neu, nichts außerhalb."""
        self.PAKET = self.paket({**GUTE_ZIP, "Zeiterfassung/../../boese.txt": b"x"})
        self.gepruefte()
        self.nicht_geladen(update.paket_laden(self.daten, "desktop", holen=self.holer()), "zip")
        self.assertFalse(os.path.exists(self.app + ".neu"))
        self.assertFalse(os.path.exists(os.path.join(os.path.dirname(self.wurzel), "boese.txt")))


@NUR_WINDOWS
class Tausch(Umgebung):
    """desktop.tauschen(app, pid, daten) mit Attrappen statt echter exe: Tausch, Lebenszeichen, Rückweg."""

    def setUp(self):
        """App-Ordner (alt) und .neu (neu), ein schon beendeter Prozess als „alte Fassung“, update_bereit gesetzt."""
        super().setUp()
        self.app = os.path.join(self.wurzel, "Zeiterfassung")
        for ordner, inhalt in ((self.app, b"alt"), (self.app + ".neu", b"neu")):
            os.makedirs(ordner)
            with open(os.path.join(ordner, "Zeiterfassung.exe"), "wb") as f:
                f.write(inhalt)
        alt = subprocess.Popen([sys.executable, "-c", "pass"])
        alt.wait()
        self.pid = alt.pid
        sicherung.geraet_aendern(self.daten, update_bereit={"version": NEU, "datei": "Zeiterfassung-Windows.zip", "sha256": "0" * 64, "groesse": 1})
        os.makedirs(os.path.join(self.daten, "update"), exist_ok=True)
        self.version(NEU)                                                               # das Hilfsprogramm ist schon die neue Fassung

    def tauschen(self):
        """desktop.tauschen wie aus <App>.neu gestartet (sonst lehnt _tausch_ziel_passt das fremde Ziel ab und fasst nichts an)."""
        return desktop.tauschen(self.app, self.pid, self.daten, quelle=self.app + ".neu")

    def starter(self, lebt: bool):
        """Attrappe für subprocess.Popen: merkt den Aufruf; lebt=True schreibt das Lebenszeichen der neuen Version wie die echte neue Fassung."""
        gestartet = []

        def popen(befehl, *a, **k):
            """Merkt den Befehl und liefert einen Schein-Prozess."""
            gestartet.append(befehl)
            exe = befehl[0] if isinstance(befehl, (list, tuple)) else befehl
            if lebt and os.path.normcase(os.path.dirname(os.path.abspath(exe))) == os.path.normcase(self.app):
                with open(os.path.join(self.daten, "update", "lebenszeichen.json"), "w", encoding="utf-8") as f:
                    json.dump({"version": NEU}, f)
            return types.SimpleNamespace(pid=999999, poll=lambda: None, wait=lambda *x, **y: 0, terminate=lambda: None, kill=lambda: None)
        return gestartet, popen

    def uhr(self):
        """Schnelle Uhr: jede Abfrage 5 s später, sleep ohne Warten (sonst dauert der Rückweg 90 s)."""
        stand = [1000.0]

        def monotonic():
            """Simulierte Zeit."""
            stand[0] += 5
            return stand[0]
        return mock.patch("time.monotonic", monotonic), mock.patch("time.sleep", lambda s: None)

    def inhalt(self, ordner):
        """Inhalt der exe in ordner."""
        with open(os.path.join(ordner, "Zeiterfassung.exe"), "rb") as f:
            return f.read()

    def test_tausch_mit_lebenszeichen(self):
        """App → .alt, .neu → App, neue exe gestartet; Lebenszeichen da: kein Rückweg."""
        gestartet, popen = self.starter(lebt=True)
        uhr, schlaf = self.uhr()
        with mock.patch("subprocess.Popen", popen), uhr, schlaf:
            self.assertEqual(self.tauschen(), 0)
        self.assertEqual((self.inhalt(self.app), self.inhalt(self.app + ".alt")), (b"neu", b"alt"))
        self.assertTrue(gestartet)
        self.assertFalse(os.path.exists(self.app + ".kaputt"))
        self.assertEqual(sicherung.geraet_lesen(self.daten)["update_fehler"], "")

    def test_rueckweg_ohne_lebenszeichen(self):
        """Neue Fassung meldet sich nicht: App → .kaputt, .alt → App, alte Fassung gestartet, Fehler start, Version abgelehnt."""
        gestartet, popen = self.starter(lebt=False)
        uhr, schlaf = self.uhr()
        with mock.patch("subprocess.Popen", popen), uhr, schlaf:
            self.assertEqual(self.tauschen(), 1)
        self.assertEqual((self.inhalt(self.app), self.inhalt(self.app + ".kaputt")), (b"alt", b"neu"))
        g = sicherung.geraet_lesen(self.daten)
        self.assertEqual((g["update_fehler"], g["update_bereit"], g["update_abgelehnt"]), (fehler_text("start"), None, NEU))
        self.assertGreaterEqual(len(gestartet), 2)                                      # neue, dann wieder die alte Fassung

    def test_datenbank_bleibt(self):
        """Der Tausch fasst den Datenordner nicht an (Datenbank liegt außerhalb des App-Ordners)."""
        db = os.path.join(self.daten, "zeiterfassung.db")
        with open(db, "wb") as f:
            f.write(b"SQLite format 3\x00attrappe")
        gestartet, popen = self.starter(lebt=False)
        uhr, schlaf = self.uhr()
        with mock.patch("subprocess.Popen", popen), uhr, schlaf:
            self.assertEqual(self.tauschen(), 1)
        with open(db, "rb") as f:
            self.assertEqual(f.read(), b"SQLite format 3\x00attrappe")


# ---------------------------------------------------------------- Routen
class Routen(Umgebung):
    """GET/PUT /api/update und POST /api/update/installieren: JSON-Kopf, eigene Seite, Grenzen, Fehler ohne Echo, keine Pfade."""

    def setUp(self):
        """Eigener Dienst im Temp-Ordner."""
        super().setUp()
        self.httpd, self.db = server.erstellen(self.daten, 0)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)

    def js(self, methode, pfad, daten=None, kopf=None):
        """Anfrage (Vorgabe JSON-Kopf von der eigenen Seite). -> (Status, Text der Antwort)."""
        import http.client
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request(methode, pfad, body=json.dumps(daten).encode() if daten is not None else None, headers=kopf or {"Content-Type": "application/json"})
            r = c.getresponse()
            return r.status, r.read().decode("utf-8", "replace")
        finally:
            c.close()

    def test_get_nennt_neue_felder_ohne_pfade(self):
        """Desktop: auto, bereit, fehler, installiert, art; kein Pfad des Datenordners in der Antwort."""
        os.environ["HO_PLATTFORM"] = "desktop"
        sicherung.geraet_aendern(self.daten, update_bereit={"version": NEU, "datei": "Zeiterfassung-Windows.zip", "sha256": "0" * 64, "groesse": 1})
        s, text = self.js("GET", "/api/update")
        r = json.loads(text)
        self.assertEqual(s, 200)
        self.assertLessEqual({"auto", "bereit", "fehler", "installiert", "art"}, set(r))
        self.assertIs(r["auto"], True)
        self.assertIn(r["art"], ("still", "link"))
        for verboten in (self.daten, self.daten.replace("\\", "\\\\"), "update" + os.sep, "sha256"):
            self.assertNotIn(verboten, text)

    def test_server_bleibt_link(self):
        """Server (Docker): art link, kein Installieren (404)."""
        os.environ["HO_PLATTFORM"] = "server"
        self.assertEqual(self.js("POST", "/api/update/installieren", {})[0], 404)

    def test_put_auto_und_gemeldet(self):
        """PUT {"auto": false} und {"gemeldet": Version}: 200 und in geraet.json."""
        os.environ["HO_PLATTFORM"] = "desktop"
        self.assertEqual(self.js("PUT", "/api/update", {"auto": False})[0], 200)
        self.assertIs(sicherung.geraet_lesen(self.daten)["update_auto"], False)
        self.assertEqual(self.js("PUT", "/api/update", {"gemeldet": NEU})[0], 200)
        self.assertEqual(sicherung.geraet_lesen(self.daten)["update_gemeldet"], NEU)

    def test_put_falsch_400_ohne_echo(self):
        """Falsche Typen und Werte: 400, ohne den Wert zurückzugeben; nichts geändert."""
        os.environ["HO_PLATTFORM"] = "desktop"
        for daten in ({"auto": "<script>x</script>"}, {"auto": 1}, {"gemeldet": "<script>x</script>"}, {"gemeldet": "x" * 5000},
                      {"gemeldet": 20270101}, {"gemeldet": "../../etc"}, {"unbekannt": True}, {}):
            with self.subTest(daten=str(daten)[:40]):
                s, text = self.js("PUT", "/api/update", daten)
                self.assertEqual(s, 400)
                self.assertNotIn("<script>", text)
                self.assertNotIn("x" * 100, text)
        g = sicherung.geraet_lesen(self.daten)
        self.assertEqual((g["update_auto"], g["update_gemeldet"]), (True, ""))

    def test_installieren_nur_json_und_eigene_seite(self):
        """Ohne JSON-Kopf 415, fremde Seite 403; die App beendet sich nicht."""
        os.environ["HO_PLATTFORM"] = "desktop"
        sicherung.geraet_aendern(self.daten, update_bereit={"version": NEU, "datei": "Zeiterfassung-Windows.zip", "sha256": "0" * 64, "groesse": 1})
        beendet = []
        self.httpd.RequestHandlerClass.beenden = lambda *a: beendet.append(1)
        self.assertEqual(self.js("POST", "/api/update/installieren", {}, {"Content-Type": "text/plain"})[0], 415)
        for kopf in ({"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"}, {"Content-Type": "application/json", "Origin": "https://boese.example"}):
            self.assertEqual(self.js("POST", "/api/update/installieren", {}, kopf)[0], 403, kopf)
        self.assertEqual(beendet, [])

    def test_installieren_ohne_bereit_409(self):
        """Ohne geladenes Paket: 409 mit festem Text, ohne interne Details."""
        os.environ["HO_PLATTFORM"] = "desktop"
        s, text = self.js("POST", "/api/update/installieren", {})
        self.assertEqual(s, 409)
        self.assertIn("fehler", json.loads(text))
        self.assertNotRegex(text, r"Traceback|Error|[A-Z]:\\\\")


# ---------------------------------------------------------------- Werkzeuge: signieren.py, release.py, Verbindungsgrenze
@MIT_LIBCRYPTO
@mit_bauwerkzeug("signieren.py")
class Signieren(unittest.TestCase):
    """werkzeuge/bauen/signieren.py: anlegen überschreibt nie, gibt nur den öffentlichen Schlüssel aus; signieren ist mit signatur.pruefen gültig."""

    def setUp(self):
        """Temp-Ordner, Modul signieren."""
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.ordner = t.name
        self.signieren = importlib.import_module("werkzeuge.bauen.signieren")

    def test_anlegen_ueberschreibt_nie(self):
        """Vorhandene Datei: Abbruch, Inhalt unverändert."""
        pfad = os.path.join(self.ordner, "schluessel.txt")
        with open(pfad, "w") as f:
            f.write("vorher")
        with redirect_stdout(io.StringIO()):
            abbruch(self, self.signieren.anlegen, pfad)
        with open(pfad) as f:
            self.assertEqual(f.read(), "vorher")

    def test_anlegen_und_signieren(self):
        """Neues Paar: Datei mit 64 Hex-Zeichen, Ausgabe nennt den öffentlichen Schlüssel, nie den privaten; die .sig prüft gültig."""
        pfad = os.path.join(self.ordner, "schluessel.txt")
        ausgabe = io.StringIO()
        with redirect_stdout(ausgabe):
            print(self.signieren.anlegen(pfad))                                       # anlegen gibt den Schlüssel zurück, main() druckt ihn
        with open(pfad) as f:
            geheim = bytes.fromhex(f.read().strip())
        self.assertEqual(len(geheim), 32)
        oeffentlich = ed_oeffentlich(geheim)
        self.assertIn(oeffentlich.hex(), ausgabe.getvalue().lower())
        self.assertNotIn(geheim.hex(), ausgabe.getvalue().lower())
        datei = os.path.join(self.ordner, "Zeiterfassung-Windows.zip")
        with open(datei, "wb") as f:
            f.write(b"paket")
        with mock.patch.object(update, "OEFFENTLICH", oeffentlich, create=True), redirect_stdout(io.StringIO()) as aus:
            sig = base64.b64decode(self.signieren.signieren(pfad, NEU, datei))
        self.assertNotIn(geheim.hex(), aus.getvalue().lower())
        signatur = importlib.import_module("daten.signatur")
        self.assertTrue(signatur.pruefen(oeffentlich, sig, erwartete_nachricht(NEU, "Zeiterfassung-Windows.zip", hashlib.sha256(b"paket").hexdigest())))

    def test_selbstpruefung_falscher_schluessel(self):
        """Passt der Schlüssel nicht zu update.OEFFENTLICH, bricht signieren ab (falscher Schlüssel auf dem Bau-Rechner)."""
        pfad = os.path.join(self.ordner, "schluessel.txt")
        with open(pfad, "w") as f:
            f.write(ANDERER_GEHEIM.hex())
        datei = os.path.join(self.ordner, "Zeiterfassung-Android.apk")
        with open(datei, "wb") as f:
            f.write(b"apk")
        with mock.patch.object(update, "OEFFENTLICH", RFC_OEFFENTLICH, create=True), redirect_stdout(io.StringIO()):
            abbruch(self, self.signieren.signieren, pfad, NEU, datei)
        self.assertFalse(os.path.exists(datei + ".sig"))


@mit_bauwerkzeug("release.py")
class Release(unittest.TestCase):
    """release.py: ohne ZEITERFASSUNG_SIGNATUR bricht das Veröffentlichen vor dem Bau ab."""

    def test_vorbedingung_signaturschluessel(self):
        """Ein Schritt der Vorbedingungen nennt den Update-Signaturschlüssel und bricht ohne Variable bzw. ohne Datei ab."""
        from werkzeuge.bauen import release
        for wert in (None, os.path.join(tempfile.gettempdir(), "gibt-es-nicht-0812.txt")):
            with self.subTest(wert=wert), mock.patch.dict(os.environ),                     mock.patch.object(release, "SIGNATUR_VORGABE", os.path.join(tempfile.gettempdir(), "keine-vorgabe-1212.hex")):   # nie der echte Schlüssel
                os.environ.pop("ZEITERFASSUNG_SIGNATUR", None)
                if wert:
                    os.environ["ZEITERFASSUNG_SIGNATUR"] = wert
                schritte = [s for s in release.vorbedingungen("x", {}, [], ohne_geraet=True) if "signatur" in s[0].lower()]
                self.assertTrue(schritte, "kein Schritt für ZEITERFASSUNG_SIGNATUR")
                for _, schritt in schritte:
                    with self.assertRaises(release.Abbruch):
                        schritt()


class Verbindungsgrenze(unittest.TestCase):
    """CLAUDE.md-Grenze Selbst-Update: update.py nennt außer der API nur die erlaubten Download-Hosts; Spiegel nur 127.0.0.1 (der Emulator erreicht ihn über „adb reverse“)."""

    def test_adressen_in_update_py(self):
        """Jede http(s)-Adresse im Text von update.py liegt auf api.github.com, github.com oder einem Host aus DOWNLOAD_HOSTS bzw. dem Spiegel."""
        import re
        with open(os.path.join(WURZEL, "app", "daten", "update.py"), encoding="utf-8") as f:
            text = f.read()
        hosts = set(re.findall(r"https?://([A-Za-z0-9.-]+)", text))
        self.assertLessEqual(hosts, {"api.github.com", "github.com", "127.0.0.1"} | DOWNLOAD_HOSTS)
        self.assertIn("release-assets.githubusercontent.com", text)

    def test_keine_selbstinstallation_im_server(self):
        """Server (Docker) behält den Link: die Download-Links bleiben."""
        self.assertEqual(update.DOWNLOAD["server"], update.RELEASE_SEITE + "/download/Zeiterfassung-Server-Docker.zip")


# ---------------------------------------------------------------- Desktop-Funde
def falsches_webview(test, start, fenster_extra=None):
    """Nachgebautes webview-Modul (wie test_desktop) für die Dauer des Tests. start(wache, **kw) ist der Ersatz für webview.start."""
    falsch = types.ModuleType("webview")
    falsch.settings, falsch.fenster = {}, []

    def create_window(titel, url=None, html=None, **kw):
        """Schein-Fenster, merkt geladene Seiten und Schließen."""
        f = types.SimpleNamespace(adresse=url, html=[html], zu=False, restore=lambda: None, show=lambda: None)
        f.destroy = lambda: setattr(f, "zu", True)
        f.load_url = lambda adresse: setattr(f, "adresse", adresse)
        f.load_html = lambda inhalt, *a, **k: f.html.append(inhalt)
        for name, wert in (fenster_extra or {}).items():
            setattr(f, name, wert)
        falsch.fenster.append(f)
        return f
    falsch.create_window, falsch.start = create_window, start
    alt = sys.modules.get("webview")
    sys.modules["webview"] = falsch
    test.addCleanup(lambda: sys.modules.pop("webview") if alt is None else sys.modules.__setitem__("webview", alt))
    test.addCleanup(os.environ.pop, "HO_FENSTER", None)
    return falsch


class Fund2WaechterNachAbbruch(Umgebung):
    """Fund 2: Scheitert webview.start nach dem Start des Wächters, darf der Wächter den Ersatzweg (Browser) nicht später beenden."""

    def test_halt_bleibt_frei(self):
        """start startet den Wächter und wirft; load_url scheitert danach. app_fenster -> False, halt bleibt ungesetzt."""
        halt, zurueck = threading.Event(), threading.Event()
        self.addCleanup(halt.set)
        self.addCleanup(zurueck.set)
        faeden = []

        def start(wache, **kw):
            """Wächter im Hintergrund starten, dann wie eine kaputte Fensteranlage werfen."""
            t = threading.Thread(target=wache, daemon=True)
            t.start()
            faeden.append(t)
            raise RuntimeError("Fensteranlage gescheitert")

        def load_url(adresse):
            """Wie pywebview nach 20 s ohne „shown“: scheitert erst, nachdem app_fenster schon zurückkam."""
            zurueck.wait(5)
            raise RuntimeError("WebViewException: Fenster nie gezeigt")
        falsches_webview(self, start, {"load_url": load_url})
        self.assertIs(desktop.app_fenster(lambda: "http://127.0.0.1:1/", self.daten, halt), False)
        zurueck.set()
        faeden[0].join(2)
        self.assertFalse(halt.is_set(), "der Wächter beendet den Browser-Ersatzweg")


@NUR_WINDOWS
class DesktopStart(Umgebung):
    """Funde 3, 4, 5, 14 am echten desktop.lauf (Temp-Ordner, Attrappen für Fenster und webview)."""

    def setUp(self):
        """HO_PLATTFORM wird von lauf gesetzt und hier wieder entfernt (Umgebung)."""
        super().setUp()
        self.addCleanup(__import__("daten.konfig", fromlist=["x"]).zuruecksetzen)

    def test_fund3_startfehler_sichtbar_ohne_details(self):
        """Dienst startet nicht: Das App-Fenster zeigt einen festen Fehlertext (ohne interne Details) und bleibt offen, bis die Person schließt."""
        halt = threading.Event()
        gesehen = {}

        def start(wache, **kw):
            """Wächter im Hintergrund; warten, bis eine Fehlerseite kommt (höchstens 5 s), dann „Person schließt“."""
            t = threading.Thread(target=wache, daemon=True)
            t.start()
            f = falsch.fenster[0]
            for _ in range(100):
                if len(f.html) > 1:
                    break
                threading.Event().wait(0.05)
            gesehen.update(html=list(f.html), zu=f.zu)
            halt.set()
            t.join(5)
        falsch = falsches_webview(self, start)
        with mock.patch.object(desktop, "app_fenster_da", lambda: True), mock.patch.object(desktop, "eigene_markierung_entfernen", lambda: None), \
                mock.patch.object(server, "erstellen", side_effect=OSError(GEHEIMER_TEXT)):
            try:
                desktop.lauf(self.daten, halt=halt)
            except OSError:
                pass
        self.assertGreater(len(gesehen.get("html", [])), 1, "keine Fehlerseite im Fenster")
        self.assertFalse(gesehen["zu"], "Fenster wortlos geschlossen")
        self.assertNotIn(GEHEIMER_TEXT, gesehen["html"][-1])

    def sperre_halten(self):
        """Eine laufende Instanz vortäuschen: Sperre im selben Ordner halten."""
        os.makedirs(self.daten, exist_ok=True)
        s = desktop.Sperre(self.daten)
        self.assertTrue(s.bekommen())
        self.addCleanup(s.freigeben)

    def test_fund4_zweiter_start_leert_protokoll_nicht(self):
        """Ein zweiter Start (Sperre belegt) leert protokoll.txt der laufenden Instanz nicht."""
        self.sperre_halten()
        pfad = os.path.join(self.daten, desktop.PROTOKOLL)
        with open(pfad, "w", encoding="utf-8") as f:
            f.write("Spur der ersten Instanz\n")
        with mock.patch.object(sys, "stdout", None), mock.patch.object(sys, "stderr", None):
            try:
                desktop.lauf(self.daten, fenster=lambda a, d: None)
            finally:
                if sys.stdout is not None:
                    sys.stdout.close()
        with open(pfad, encoding="utf-8") as f:
            self.assertIn("Spur der ersten Instanz", f.read())

    def test_zweiter_start_installiert_nichts(self):
        """Zwei Starts gleichzeitig: Nur wer die Sperre hält, räumt Reste eines Tauschs auf und startet das Hilfsprogramm. Ein zweiter Start bei
        belegter Sperre ruft update_beim_start nicht auf und lässt <App>.neu stehen (dort könnte das Hilfsprogramm der ersten Instanz laufen)."""
        self.sperre_halten()
        app = os.path.join(self.wurzel, "Zeiterfassung")
        os.makedirs(app + desktop.NEU)
        with mock.patch.object(desktop, "update_app_ordner", lambda: app), mock.patch.object(desktop, "update_beim_start") as beim_start:
            self.assertEqual(desktop.lauf(self.daten, fenster=lambda a, d: None), 0)
        beim_start.assert_not_called()
        self.assertTrue(os.path.isdir(app + desktop.NEU))

    def test_fund5_zweiter_start_frueh_legt_zeigen_an(self):
        """Sperre belegt, laeuft.json fehlt noch (erste Instanz startet gerade): trotzdem „zeigen“ anlegen."""
        self.sperre_halten()
        desktop.lauf(self.daten, fenster=lambda a, d: None)
        self.assertTrue(os.path.exists(os.path.join(self.daten, desktop.ZEIGEN)))

    def test_fund14_tagessicherung_blockiert_den_start_nicht(self):
        """Die Tagessicherung läuft nach dem Start des Dienstes im Hintergrund: Der Dienst ist bereit, während sie noch läuft."""
        frei, bereit, halt, e = threading.Event(), threading.Event(), threading.Event(), {}
        self.addCleanup(frei.set)
        with mock.patch.object(server, "tagessicherung", lambda db, daten: frei.wait(8)), \
                mock.patch.object(desktop, "eigene_markierung_entfernen", lambda: None):
            faden = threading.Thread(target=lambda: e.update(code=desktop.lauf(self.daten, lambda a, d: None, halt, lambda p, z: bereit.set())), daemon=True)
            faden.start()
            try:
                self.assertTrue(bereit.wait(4), "der Start wartet auf die Tagessicherung")
            finally:
                frei.set()
                halt.set()
                faden.join(15)
        self.assertFalse(faden.is_alive())


if __name__ == "__main__":
    unittest.main()
