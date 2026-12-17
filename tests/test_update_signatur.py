# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Ed25519-Prüfung (daten/signatur.py, Schnittstelle U „Signatur“): RFC 8032 Testfall 1, verfälschte Daten, falsche Längen, fehlende libcrypto,
keine Bibliothek aus dem Suchpfad, Selbsttest vor jeder Prüfung."""
import base64
import ctypes
import importlib
import os
import tempfile
import unittest
from datetime import date
from unittest import mock

from daten import aes, protokoll, sicherung, signatur, update

# RFC 8032, Abschnitt 7.1, Testfall 1 (öffentlich bekannt, nur für Tests und den Prüf-Spiegel)
OEFFENTLICH = bytes.fromhex("d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a")
SIG = bytes.fromhex("e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b")

NOTFALL_HEX = "29a39c4e96e5716909f07e94c678ea7607038945f7bfaeec2829afbc591647a9"   # öffentlicher Teil des Notfall-Schlüssels (privat nur offline beim Entwickler)


class Ed25519(unittest.TestCase):
    """Prüfung über OpenSSL per ctypes; False statt Ausnahme bei jedem Fehler."""

    def test_rfc8032_testfall_1(self):
        self.assertTrue(signatur.pruefen(OEFFENTLICH, SIG, b""))

    def test_selbsttest(self):
        self.assertTrue(signatur.selbsttest())

    def test_verfaelschte_nachricht(self):
        self.assertFalse(signatur.pruefen(OEFFENTLICH, SIG, b"x"))

    def test_verfaelschte_signatur(self):
        self.assertFalse(signatur.pruefen(OEFFENTLICH, bytes([SIG[0] ^ 1]) + SIG[1:], b""))

    def test_anderer_schluessel(self):
        self.assertFalse(signatur.pruefen(bytes([OEFFENTLICH[0] ^ 1]) + OEFFENTLICH[1:], SIG, b""))

    def test_falsche_laengen(self):
        for schluessel, sig in ((OEFFENTLICH[:31], SIG), (OEFFENTLICH + b"\0", SIG), (OEFFENTLICH, SIG[:63]), (OEFFENTLICH, SIG + b"\0"), (b"", b"")):
            with self.subTest(laengen=(len(schluessel), len(sig))):
                self.assertFalse(signatur.pruefen(schluessel, sig, b""))

    def test_keine_bytes(self):
        self.assertFalse(signatur.pruefen("d75a", SIG, b""))
        self.assertFalse(signatur.pruefen(OEFFENTLICH, SIG, ""))

    def test_ohne_libcrypto(self):
        with mock.patch.object(signatur, "_lib", None):
            self.assertFalse(signatur.verfuegbar())
            self.assertFalse(signatur.pruefen(OEFFENTLICH, SIG, b""))
            self.assertFalse(signatur.selbsttest())


class ImmerGueltig:
    """Untergeschobene libcrypto, die jede Signatur für gültig erklärt (alle Aufrufe melden Erfolg)."""

    def __getattr__(self, name):
        """Jede OpenSSL-Funktion: ein Aufruf, der 1 liefert (Erfolg, Zeiger ungleich NULL)."""
        return lambda *a: 1


class Untergeschoben(unittest.TestCase):
    """Eine fremde Bibliothek darf die Update-Signaturprüfung nicht aushebeln (Sicherheitsbericht 16.12., Punkt 9)."""

    def test_kein_suchpfad_fuer_die_signatur(self):
        """Die Signatur lädt libcrypto nur von festen Orten, nie über ctypes.util.find_library (PATH, Arbeitsordner)."""
        fremd = "untergeschoben-libcrypto"
        geladen = []

        def cdll(pfad, *a, **k):
            """Merkt sich den Pfad und lädt nichts."""
            geladen.append(pfad)
            raise OSError("keine")
        self.addCleanup(importlib.reload, signatur)
        with mock.patch.object(aes.ctypes.util, "find_library", return_value=fremd), mock.patch.object(ctypes, "CDLL", side_effect=cdll):
            importlib.reload(signatur)
        self.assertNotIn(fremd, geladen)

    def test_selbsttest_erkennt_immer_gueltig(self):
        """Meldet die Bibliothek auch den Falschfall gültig, schlägt der Selbsttest fehl."""
        with mock.patch.object(signatur, "_lib", ImmerGueltig()):
            self.assertFalse(signatur.selbsttest())

    def test_pruefen_lehnt_ab_und_protokolliert(self):
        """Vor jeder Prüfung läuft der Selbsttest; schlägt er fehl: False und ein Eintrag im Protokoll."""
        with mock.patch.object(signatur, "_lib", ImmerGueltig()), mock.patch.object(protokoll, "melden") as melden:
            self.assertFalse(signatur.pruefen(OEFFENTLICH, SIG, b"irgendwas"))
        melden.assert_called_once()


class Schluesselliste(unittest.TestCase):
    """Zweiter Update-Schlüssel (Sicherheitsbericht 16.12., Punkt 12, Entscheidung der Leitung): Es gilt eine Liste fest einkompilierter
    öffentlicher Schlüssel (aktueller und Notfall-Schlüssel), eine Signatur mit einem davon genügt; optional mit „gültig bis“ in der Nachricht."""

    VERSION, DATEI, SHA = "20270101.1200", "Zeiterfassung-Windows.zip", "ab" * 32

    def setUp(self):
        """Drei flüchtige Schlüsselpaare (aktuell, Notfall, fremd); kein privater Schlüssel liegt im Repo."""
        try:
            from werkzeuge.bauen import signieren                                     # fehlt in der Weitergabe-Kopie
        except ImportError:
            self.skipTest("nur im Quellprojekt")
        self.signieren = signieren
        self.privat = {n: os.urandom(signatur.LAENGE_SCHLUESSEL) for n in ("aktuell", "notfall", "fremd")}
        self.oeffentlich = {n: signieren.oeffentlich_aus(k) for n, k in self.privat.items()}
        for name, wert in (("OEFFENTLICH", self.oeffentlich["aktuell"]), ("NOTFALL", self.oeffentlich["notfall"])):
            f = mock.patch.object(update, name, wert)
            f.start()
            self.addCleanup(f.stop)

    def _sig(self, wer, bis=""):
        """Signatur von wer über die Nachricht dieses Pakets (mit bis: samt „gültig bis“)."""
        return self.signieren.signatur_roh(self.privat[wer], update.nachricht(self.VERSION, self.DATEI, self.SHA, bis))

    def test_ohne_notfall_nur_der_aktuelle(self):
        """Ab Werk ist kein Notfall-Schlüssel eingetragen (leer, nie 32 Nullbytes): Es gilt genau der eine Schlüssel wie bisher."""
        with mock.patch.object(update, "NOTFALL", b""):
            self.assertEqual(update.release_schluessel(), (self.oeffentlich["aktuell"],))
            self.assertTrue(update.kann_selbst() or not signatur.verfuegbar())

    def test_notfall_eingetragen(self):
        """Der Notfall-Schlüssel des Entwicklers (16.12.2026) ist eingetragen, unterscheidet sich vom aktuellen und gilt neben ihm."""
        mock.patch.stopall()
        self.assertEqual(update.NOTFALL.hex(), NOTFALL_HEX)
        self.assertNotEqual(update.NOTFALL, update.OEFFENTLICH)
        self.assertEqual(update.release_schluessel(), (update.OEFFENTLICH, update.NOTFALL))

    def test_zwei_schluessel_beide_gelten(self):
        for wer in ("aktuell", "notfall"):
            with self.subTest(wer=wer):
                self.assertTrue(update.signatur_gilt(self._sig(wer), self.VERSION, self.DATEI, self.SHA))

    def test_falscher_schluessel_abgelehnt(self):
        self.assertFalse(update.signatur_gilt(self._sig("fremd"), self.VERSION, self.DATEI, self.SHA))

    def test_alte_signatur_ohne_datum(self):
        """Releases ohne „gültig bis“ signieren dieselbe Nachricht wie bisher und gelten weiter."""
        self.assertEqual(update.nachricht("V", "D", "S"), b"zeiterfassung-update/1\nV\nD\nS\n")
        self.assertTrue(update.signatur_gilt(self._sig("aktuell"), self.VERSION, self.DATEI, self.SHA, "", date(2200, 1, 1)))

    def test_gueltig_bis_abgelaufen(self):
        sig = self._sig("notfall", "2027-03-01")
        self.assertTrue(update.signatur_gilt(sig, self.VERSION, self.DATEI, self.SHA, "2027-03-01", date(2027, 2, 28)))
        self.assertTrue(update.signatur_gilt(sig, self.VERSION, self.DATEI, self.SHA, "2027-03-01", date(2027, 3, 1)))    # letzter Tag gilt noch
        self.assertFalse(update.signatur_gilt(sig, self.VERSION, self.DATEI, self.SHA, "2027-03-01", date(2027, 3, 2)))

    def test_datum_nicht_abstreifbar(self):
        """Wer das Datum weglässt oder ändert, bricht die Signatur."""
        sig = self._sig("aktuell", "2027-03-01")
        self.assertFalse(update.signatur_gilt(sig, self.VERSION, self.DATEI, self.SHA, "", date(2027, 1, 1)))
        self.assertFalse(update.signatur_gilt(sig, self.VERSION, self.DATEI, self.SHA, "2099-03-01", date(2027, 1, 1)))

    def test_unlesbares_datum_abgelehnt(self):
        for bis in ("2027-02-30", "morgen", "2027-3-1", "2027-W09-1", "2027-03-0\u0661", None, 5):
            with self.subTest(bis=bis):
                self.assertFalse(update.signatur_gilt(self._sig("aktuell"), self.VERSION, self.DATEI, self.SHA, bis, date(2027, 1, 1)))

    def test_sig_datei_mit_und_ohne_datum(self):
        sig = self._sig("aktuell")
        b64 = base64.b64encode(sig)
        self.assertEqual(update._sig_lesen(b64 + b"\n"), (sig, ""))
        self.assertEqual(update._sig_lesen(b64 + b"\ngueltig-bis 2027-03-01\n"), (sig, "2027-03-01"))
        for kaputt in (b64 + b"\nbis 2027-03-01\n", b64 + b"\ngueltig-bis 2027-03-01\nmehr\n", b64 + b"\ngueltig-bis morgen\n",
                       b64 + b"\ngueltig-bis 2027-W09-1\n"):
            with self.subTest(kaputt=kaputt):
                self.assertIsNone(update._sig_lesen(kaputt))

    def test_signiert_mit_notfall_und_datum(self):
        """Android-Hülle: signiert gibt das Datum mit, damit Java dieselbe Nachricht prüft."""
        with tempfile.TemporaryDirectory() as daten:
            sig = self._sig("notfall", "2200-01-01")
            sicherung.geraet_aendern(daten, update_bereit={"version": self.VERSION, "datei": self.DATEI, "sha256": self.SHA, "groesse": 1,
                                                           "sig": base64.b64encode(sig).decode(), "gueltig_bis": "2200-01-01"})
            self.assertEqual(update.signiert(daten, self.SHA), [self.VERSION, self.DATEI, sig.hex(), "2200-01-01"])
            sicherung.geraet_aendern(daten, update_bereit={"version": self.VERSION, "datei": self.DATEI, "sha256": self.SHA, "groesse": 1,
                                                           "sig": base64.b64encode(sig).decode()})
            self.assertIsNone(update.signiert(daten, self.SHA))                       # Datum abgestreift

    def test_signieren_lehnt_wochendatum_ab(self):
        with tempfile.TemporaryDirectory() as ordner:
            schluessel, datei = os.path.join(ordner, "k"), os.path.join(ordner, self.DATEI)
            with open(schluessel, "w", encoding="ascii") as f:
                f.write(self.privat["aktuell"].hex())
            with open(datei, "wb") as f:
                f.write(b"paket")
            with self.assertRaises(self.signieren.SignierFehler):
                self.signieren.signieren(schluessel, self.VERSION, datei, gueltig_bis="2027-W09-1")

    def test_anlegen_ohne_zielordner_meldet_verstaendlich(self):
        """Fehlt der Ordner (z. B. USB-Stick ohne Unterordner), kommt eine Meldung mit Rückgabe 1 statt eines Tracebacks; nichts wird angelegt."""
        with tempfile.TemporaryDirectory() as ordner:
            ziel = os.path.join(ordner, "fehlt", "schluessel.txt")
            with mock.patch("sys.stderr"), mock.patch("builtins.print", wraps=print) as ausgabe:
                self.assertEqual(self.signieren.main(["anlegen", ziel]), 1)
            text = " ".join(str(a) for aufruf in ausgabe.call_args_list for a in aufruf.args)
            self.assertIn("gibt es nicht. Bitte zuerst anlegen (mkdir) oder einen anderen Pfad wählen.", text)
            self.assertIn(os.path.join(ordner, "fehlt"), text)
            self.assertFalse(os.path.exists(os.path.dirname(ziel)))

    def test_anlegen_ueberschreibt_nie(self):
        with tempfile.TemporaryDirectory() as ordner:
            ziel = os.path.join(ordner, "k")
            with open(ziel, "w", encoding="ascii") as f:
                f.write("alt")
            with mock.patch("sys.stderr"):
                self.assertEqual(self.signieren.main(["anlegen", ziel]), 1)
            with open(ziel, encoding="ascii") as f:
                self.assertEqual(f.read(), "alt")

    def test_release_nimmt_notfall_schluessel_an(self):
        """Runbook „Schlüsselwechsel“ Schritt 1: release.py bricht mit dem Notfall-Schlüssel nicht ab, mit einem fremden schon."""
        from werkzeuge.bauen import release
        with tempfile.TemporaryDirectory() as ordner:
            schluessel = os.path.join(ordner, "k")
            with open(schluessel, "w", encoding="ascii") as f:
                f.write(self.privat["notfall"].hex())
            with mock.patch.dict(os.environ, {release.SIGNATUR_UMGEBUNG: schluessel}):
                release.signatur_schluessel_pruefen()
                with open(schluessel, "w", encoding="ascii") as f:
                    f.write(self.privat["fremd"].hex())
                with self.assertRaises(release.Abbruch):
                    release.signatur_schluessel_pruefen()

    def test_bereites_paket_mit_datum(self):
        """Vor dem Entpacken (Windows) zählt das gespeicherte Datum: gültig bis heute oder später angenommen, abgelaufen oder abgestreift abgelehnt."""
        inhalt = b"paket"
        sha = update.hashlib.sha256(inhalt).hexdigest()
        with tempfile.TemporaryDirectory() as daten:
            os.makedirs(os.path.join(daten, update.ORDNER))
            with open(os.path.join(daten, update.ORDNER, self.DATEI), "wb") as f:
                f.write(inhalt)
            for bis, gilt in (("2200-01-01", True), ("2000-01-01", False), ("", False)):
                sig = self.signieren.signatur_roh(self.privat["notfall"], update.nachricht(self.VERSION, self.DATEI, sha, bis or "2200-01-01"))
                b = {"version": self.VERSION, "datei": self.DATEI, "sha256": sha, "groesse": len(inhalt), "sig": base64.b64encode(sig).decode()}
                if bis:
                    b["gueltig_bis"] = bis
                with self.subTest(bis=bis):
                    if gilt:
                        self.assertEqual(update.gepruefter_inhalt(daten, b), inhalt)
                    else:
                        with self.assertRaises(update.UpdateFehler):
                            update.gepruefter_inhalt(daten, b)

    def test_signieren_mit_notfall_schluessel(self):
        """Das Werkzeug signiert auch mit dem Notfall-Schlüssel (Prüfung gegen die Liste) und schreibt das Datum in die .sig."""
        with tempfile.TemporaryDirectory() as ordner:
            schluessel, datei = os.path.join(ordner, "k"), os.path.join(ordner, self.DATEI)
            with open(schluessel, "w", encoding="ascii") as f:
                f.write(self.privat["notfall"].hex())
            with open(datei, "wb") as f:
                f.write(b"paket")
            with open(self.signieren.sig_schreiben(schluessel, self.VERSION, datei, gueltig_bis="2200-01-01"), "rb") as f:
                sig, bis = update._sig_lesen(f.read())
            self.assertEqual(bis, "2200-01-01")
            self.assertTrue(update.signatur_gilt(sig, self.VERSION, self.DATEI, update._sha256(datei), bis))
            with open(schluessel, "w", encoding="ascii") as f:
                f.write(self.privat["fremd"].hex())
            with self.assertRaises(self.signieren.SignierFehler):
                self.signieren.signieren(schluessel, self.VERSION, datei)


if __name__ == "__main__":
    unittest.main()
