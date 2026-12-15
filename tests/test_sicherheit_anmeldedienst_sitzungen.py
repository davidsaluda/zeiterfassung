# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Sicherheit der Liste „Angemeldete Geräte“ im Anmeldedienst (Z5, 14.12.2026): nur eigene Einträge, nie Cookie-Wert, Geräte-Schlüssel, Hash oder
Salz in Antworten, Kennungen zufällig und nicht ableitbar, Schreibzugriffe nur mit Sitzung, JSON-Kopf und von der eigenen Seite, keine IP-Adresse
und kein roher User-Agent auf der Platte. Nur Wegwerf-Ordner und 127.0.0.1."""
import hashlib
import json
import os
import unittest
from unittest import mock

from tests.test_anmeldedienst import GLEICH, anmeldedienst
from tests.test_anmeldedienst_sitzungen import UA_CHROME_WINDOWS, SitzungenBasis

UA_MERKMAL = "Geheimkennung-Q7Z"                             # stünde der rohe User-Agent irgendwo, fände der Test dieses Wort


class NurEigeneTest(SitzungenBasis):
    """Antworten verraten keine Geheimnisse, fremde Einträge sind weder sichtbar noch abmeldbar."""

    def test_antwort_ohne_geheimnisse(self):
        self.starten("anna")
        a = self.anmelden_mit("anna", UA_CHROME_WINDOWS)
        s = self.geraet("anna", "android")
        _, kopf, text = self.anfrage("GET", "/anmeldedienst/sitzungen", kopf=GLEICH, sitzung=a)
        person = anmeldedienst.personen_lesen(self.liste)[0]
        for geheim in (a, s, hashlib.sha256(a.encode()).hexdigest(), hashlib.sha256(s.encode()).hexdigest(), person["salz"], person["hash"]):
            self.assertNotIn(geheim.encode(), text)
        ids = [e["id"] for e in json.loads(text)["sitzungen"]]
        self.assertEqual(len(set(ids)), 2)
        for i in ids:                                                              # nicht aus dem Hash ableitbar
            self.assertFalse(any(i in k for k in self.pf.sitzungen))

    def test_fremde_eintraege_unsichtbar_und_nicht_abmeldbar(self):
        self.starten("anna", "ben")
        a = self.anmelden("anna")
        b = self.anmelden("ben")
        s = self.geraet("ben", "desktop")
        self.assertEqual([e["dieses"] for e in self.alle(a)], [True])
        for e in self.alle(b):
            if not e["dieses"]:
                self.assertEqual(self.post(a, "/anmeldedienst/sitzung-beenden", {"id": e["id"]})[0], 400)
        fremde = next(e["id"] for e in self.alle(b) if e["dieses"])
        self.assertEqual(self.post(a, "/anmeldedienst/sitzung-beenden", {"id": fremde})[0], 400)
        self.assertEqual(self.post(a, "/anmeldedienst/sitzung-beenden", {"id": fremde, "kennung": self.ids["ben"]})[0], 400)
        self.assertEqual((self.api(b), self.ablage(s)), (200, 200))

    def test_schutzregeln_der_wege(self):
        """Ohne Sitzung 401, fremde Seite 403, ohne JSON 415, falsche Kennung 400; ein Geräte-Schlüssel öffnet die Liste nicht."""
        self.starten("anna")
        a = self.anmelden("anna")
        s = self.geraet("anna", "android")
        for weg in ("/anmeldedienst/sitzung-beenden", "/anmeldedienst/sitzungen-beenden", "/anmeldedienst/admin/sitzungen-beenden"):
            self.assertEqual(self.anfrage("POST", weg, {"id": "0" * 32}, GLEICH)[0], 401, weg)
            self.assertEqual(self.anfrage("POST", weg, {"id": "0" * 32}, {"Origin": "http://boese.example"}, a)[0], 403, weg)
            self.assertEqual(self.anfrage("POST", weg, {"id": "0" * 32}, {"Sec-Fetch-Site": "cross-site"}, a)[0], 403, weg)
            self.assertEqual(self.anfrage("POST", weg, b"id=1", {**GLEICH, "Content-Type": "application/x-www-form-urlencoded"}, a)[0], 415, weg)
        self.assertEqual(self.anfrage("GET", "/anmeldedienst/sitzungen", kopf={"Sec-Fetch-Site": "cross-site"}, sitzung=a)[0], 403)
        self.assertEqual(self.anfrage("GET", "/anmeldedienst/sitzungen")[0], 401)
        self.assertEqual(self.anfrage("GET", "/anmeldedienst/sitzungen", kopf={"Authorization": f"Bearer {s}"})[0], 401)
        for falsch in ("x", "0" * 31, "G" * 32, 7, None, ["a"]):
            self.assertEqual(self.post(a, "/anmeldedienst/sitzung-beenden", {"id": falsch})[0], 400, falsch)
        self.assertEqual(self.anfrage("POST", "/anmeldedienst/sitzung-beenden", b"{" * 5000, GLEICH | {"Content-Type": "application/json"}, a)[0], 400)

    def test_keine_ip_und_kein_roher_user_agent_gespeichert(self):
        """Datenschutz: Gespeichert wird nur die grobe Art aus einer festen Liste, nie der User-Agent und nie die Adresse."""
        self.starten("anna")
        self.anmelden_mit("anna", UA_CHROME_WINDOWS + " " + UA_MERKMAL)
        self.geraet("anna", UA_MERKMAL)                                                # fremde Fassung: nur „App“
        ordner = os.path.dirname(self.liste)
        for name in os.listdir(ordner):
            pfad = os.path.join(ordner, name)
            if os.path.isfile(pfad):
                with open(pfad, "rb") as f:
                    inhalt = f.read()
                self.assertNotIn(UA_MERKMAL.encode(), inhalt, name)
                self.assertNotIn(b"127.0.0.1", inhalt, name)
        self.assertNotIn(UA_MERKMAL, json.dumps(self.alle(self.anmelden("anna"))))

    def test_admin_aktion_nur_fuer_admins_und_gueltige_id(self):
        self.starten("anna", "ben")
        a, b = self.anmelden("anna"), self.anmelden("ben")
        self.assertEqual(self.post(b, "/anmeldedienst/admin/sitzungen-beenden", {"id": self.ids["ben"]})[0], 403)
        for falsch in ("../x", 5, "", None):
            self.assertEqual(self.post(a, "/anmeldedienst/admin/sitzungen-beenden", {"id": falsch})[0], 400, falsch)
        self.assertEqual(self.api(b), 200)


class AppSchicktFassungTest(unittest.TestCase):
    """Die App nennt bei der Geräte-Anmeldung nur zusätzlich ihre Fassung (konfig.plattform), keine Gerätekennung; die Liste zeigt so „Android-App“ oder „Windows-App“."""

    def test_fassung_im_koerper(self):
        from daten import konfig, sicherung
        gesendet = []

        def anfrage(_ziel, _adresse, daten=None, _methode=None, **_kw):
            """Merkt den Körper und antwortet wie der Anmeldedienst."""
            gesendet.append(json.loads(daten))
            return json.dumps({"schluessel": "s" * 43, "id": "0" * 32}).encode()
        with mock.patch.object(sicherung.NetzZiel, "_anfrage", anfrage), mock.patch.object(konfig, "plattform", return_value="android"):
            sicherung.NetzZiel("https://zeit.example").anmelden("anna", "pw-pw-pw-pw", "Pixel")
        self.assertEqual(gesendet[0]["fassung"], "android")
        self.assertEqual(set(gesendet[0]), {"benutzer", "passwort", "name", "fassung"})


if __name__ == "__main__":
    unittest.main()
