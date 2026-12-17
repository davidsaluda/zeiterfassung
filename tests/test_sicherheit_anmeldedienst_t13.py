# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Anmeldedienst (Entscheidungen des Entwicklers 09.12.2026): S14 optionales Token ANMELDEDIENST_INTERN_TOKEN für die internen Anschlüsse,
S16 Sperren gegen Raten überleben einen Neustart (kleine JSON-Datei neben sitzungen.json, Wanduhr). Nur Wegwerf-Ordner und 127.0.0.1."""
import http.client
import json
import os
import shutil
import tempfile
import time
import unittest
from unittest import mock

from tests.test_anmeldedienst import KleinBasis, anmeldedienst, frei

TOKEN = "nur-ein-test-token-fuer-intern"                    # Testwert


class InternMitToken(KleinBasis):
    """S14: Mit gesetztem Token nimmt der interne Anschluss nur Anfragen mit „Authorization: Bearer <Token>“."""

    def holen(self, intern, kopf=None):
        """GET /api/heute am internen Anschluss -> Status."""
        v = http.client.HTTPConnection("127.0.0.1", intern, timeout=30)
        try:
            v.request("GET", "/api/heute", headers=kopf or {})
            r = v.getresponse()
            r.read()
            return r.status
        finally:
            v.close()

    def test_ohne_und_mit_falschem_token_401_mit_richtigem_200(self):
        intern = frei()
        self.starten(("anna", {"intern": intern}), intern_token=TOKEN)
        self.assertEqual(self.holen(intern), 401)
        self.assertEqual(self.holen(intern, {"Authorization": "Bearer falsch"}), 401)
        self.assertEqual(self.holen(intern, {"Authorization": f"Bearer {TOKEN}"}), 200)

    def test_ohne_gesetztes_token_trotzdem_401(self):
        """D1 (14.12.2026): Ohne ANMELDEDIENST_INTERN_TOKEN bleibt der Anschluss nicht offen; ein Nachbar, der <container-ip>:8099 erreicht
        (Docker Engine vor 28), liest ohne Token nichts. Auch ein leerer Bearer-Kopf passt nie."""
        intern = frei()
        self.starten(("anna", {"intern": intern}))
        self.assertEqual(self.holen(intern), 401)
        self.assertEqual(self.holen(intern, {"Authorization": "Bearer "}), 401)
        self.assertEqual(self.holen(intern, {"Authorization": f"Bearer {self.pf.intern_token}"}), 200)

    def test_erzeugtes_token_zufaellig_und_lang(self):
        """D1: Das selbst erzeugte Token hat mindestens 256 Bit (43 Zeichen urlsafe) und ist je Anmeldedienst anders; ein gesetztes gilt unverändert."""
        tokens = []
        for _ in range(2):
            pf = anmeldedienst.Anmeldedienst(self.tmp, host="127.0.0.1", port=0)
            self.addCleanup(pf.httpd.server_close)
            tokens.append(pf.intern_token)
        self.assertGreaterEqual(min(map(len, tokens)), 43)
        self.assertNotEqual(*tokens)
        pf = anmeldedienst.Anmeldedienst(self.tmp, host="127.0.0.1", port=0, intern_token=TOKEN)
        self.addCleanup(pf.httpd.server_close)
        self.assertEqual(pf.intern_token, TOKEN)

    def test_token_aus_der_umgebung_und_nie_im_protokoll(self):
        with mock.patch.dict(os.environ, {"ANMELDEDIENST_INTERN_TOKEN": TOKEN}):
            self.assertEqual(anmeldedienst.umgebung_wert("INTERN_TOKEN", ""), TOKEN)
        ordner = os.path.dirname(anmeldedienst.__file__)   # alle Teile des Dienstes (seit 16.12.2026)
        quelle = ""
        for name in sorted(n for n in os.listdir(ordner) if n.endswith(".py")):
            with open(os.path.join(ordner, name), encoding="utf-8") as f:
                quelle += f.read()
        self.assertIn("ANMELDEDIENST_INTERN_TOKEN", quelle)                       # in der Hilfe des Befehls genannt
        self.assertNotRegex(quelle, r"print\([^)]*intern_token")


class SperrenUeberlebenNeustart(unittest.TestCase):
    """S16: Eine gesetzte Sperre steht in sperren.json neben sitzungen.json und gilt nach einem neuen Anmeldedienst weiter."""

    def setUp(self):
        """Leerer Datenordner."""
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def dienst(self):
        """Neuer Anmeldedienst auf demselben Ordner (ohne gestartete Personen)."""
        pf = anmeldedienst.Anmeldedienst(self.tmp, host="127.0.0.1", port=0)
        self.addCleanup(pf.httpd.server_close)
        return pf

    def test_gesperrte_person_bleibt_nach_neustart_gesperrt(self):
        pf = self.dienst()
        for _ in range(anmeldedienst.Sperre.GRENZE):
            pf.sperre_person.fehlversuch("anna127.0.0.1")
        self.assertTrue(pf.sperre_person.gesperrt("anna127.0.0.1"))
        self.assertTrue(os.path.isfile(os.path.join(self.tmp, anmeldedienst.SPERREN_DATEI)))
        neu = self.dienst()
        self.assertTrue(neu.sperre_person.gesperrt("anna127.0.0.1"))
        self.assertFalse(neu.sperre_person.gesperrt("ben127.0.0.1"))

    def test_adresse_und_gesamt_ebenso(self):
        pf = self.dienst()
        for _ in range(anmeldedienst.ADRESSE_GRENZE):
            pf.sperre_adresse.fehlversuch("203.0.113.9")
        for _ in range(anmeldedienst.GESAMT_GRENZE):
            pf.sperre_gesamt.fehlversuch("anna")
        neu = self.dienst()
        self.assertTrue(neu.sperre_adresse.gesperrt("203.0.113.9"))
        self.assertTrue(neu.sperre_gesamt.gesperrt("anna"))

    def test_erfolg_hebt_die_gemerkte_sperre_auf(self):
        pf = self.dienst()
        for _ in range(anmeldedienst.Sperre.GRENZE):
            pf.sperre_person.fehlversuch("anna127.0.0.1")
        pf.sperre_person.erfolg("anna127.0.0.1")
        self.assertFalse(self.dienst().sperre_person.gesperrt("anna127.0.0.1"))

    def test_wanduhr_abgelaufene_sperre_faellt_weg(self):
        pf = self.dienst()
        for _ in range(anmeldedienst.Sperre.GRENZE):
            pf.sperre_person.fehlversuch("anna127.0.0.1")
        spaeter = time.time() + anmeldedienst.Sperre.HOECHSTENS + 1
        with mock.patch.object(anmeldedienst.time, "time", return_value=spaeter):
            self.assertFalse(self.dienst().sperre_person.gesperrt("anna127.0.0.1"))

    def test_geschrieben_nur_wenn_eine_sperre_neu_beginnt(self):
        """Weitere Fehlversuche während einer laufenden Sperre (etwa über die Ausnahme für bekannte Adressen bei der Gesamt-Sperre) schreiben die
        Datei nicht jedes Mal neu; erst eine neue Sperre nach dem Ablauf wieder."""
        geschrieben = []
        sperre = anmeldedienst.Sperre(gemerkt=lambda: geschrieben.append(1))
        for _ in range(anmeldedienst.Sperre.GRENZE + 3):
            sperre.fehlversuch("wer")
        self.assertEqual(len(geschrieben), 1)
        spaeter = time.time() + anmeldedienst.Sperre.HOECHSTENS + 1
        sperre.uhr = lambda: spaeter                                     # die Sperre hält die Uhr selbst fest
        sperre.fehlversuch("wer")
        self.assertEqual(len(geschrieben), 2)

    def test_kaputte_oder_falsche_datei_kein_absturz(self):
        pfad = os.path.join(self.tmp, anmeldedienst.SPERREN_DATEI)
        for inhalt in ("kein json", "[1, 2]", json.dumps({"person": {"x": "kaputt"}}),
                       json.dumps({"person": {"x": [5, time.time() + 10 ** 9, time.time()]}})):
            with open(pfad, "w", encoding="utf-8") as f:
                f.write(inhalt)
            pf = self.dienst()
            bis = pf.sperre_person.gesperrt_bis("x")
            self.assertLessEqual(bis, time.time() + anmeldedienst.Sperre.HOECHSTENS + 1, inhalt)   # eine erfundene Sperre gilt höchstens so lange


if __name__ == "__main__":
    unittest.main()
