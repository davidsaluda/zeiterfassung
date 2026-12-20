# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Z5 „Angemeldete Geräte sehen und überall abmelden“ (Entscheidung des Entwicklers 14.12.2026), unabhängig vom Bauteam geschrieben.

Angenommene Schnittstelle (eine Stelle zum Angleichen, siehe die Konstanten unten):
  GET  WEG_LISTE   -> {"sitzungen": [{"id", "art", "seit", "zuletzt", "dieses", ...}]} nur der eigenen Browser-Sitzungen und Geräte-Schlüssel
  POST WEG_BEENDEN {"id"}           -> 200 {"ok": true}; Eintrag (Sitzung oder Geräte-Schlüssel) gilt sofort nicht mehr
  POST WEG_ANDERE  {}               -> 200 {"ok": true}; alle eigenen außer der aktuellen Sitzung enden (auch Geräte-Schlüssel)
  POST WEG_ADMIN   {"id": kennung}  -> 200 {"ok": true}; nur Admin, alle Sitzungen und Geräte-Schlüssel der Person enden
Gruppe A prüft vorhandenes Verhalten (Passwort neu beendet alles, alte sitzungen.json lesbar), Gruppe B das Neue.
Nur Wegwerf-Ordner, Ersatz-Dienste und 127.0.0.1; keine echte Datenbank."""
import datetime
import json
import os
import secrets
import time
import unittest
from unittest import mock

from tests.test_anmeldedienst import GLEICH, TEST_RUNDEN, KleinBasis, anmeldedienst, passwort

WEG_LISTE = "/anmeldedienst/sitzungen"
WEG_BEENDEN = "/anmeldedienst/sitzung-beenden"
WEG_ANDERE = "/anmeldedienst/sitzungen-beenden"
WEG_ADMIN = "/anmeldedienst/admin/sitzungen-beenden"
FELDER = {"id", "art", "seit", "zuletzt", "dieses"}                # Mindestfelder; weitere (typ, name) erlaubt
ART_MAX = 40                                                   # grobe Art: kurzer Text, nie der ganze User-Agent
UA_BROWSER = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
UA_ANDROID = "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36"
MARKE = "MARKE-ua-7f3c9e"                                      # darf weder in Antworten noch in sitzungen.json auftauchen
ZWEI_STUNDEN = 2 * 3600
STURM = 300                                                    # so viele Aufträge in schneller Folge müssen auf eine Begrenzung (429) stoßen


def zeitpunkt(wert) -> datetime.datetime:
    """Zeitangabe eines Eintrags als datetime: Unix-Zeit (Zahl) oder ISO-Text („JJJJ-MM-TT HH:MM“ bzw. mit „T“ und Sekunden)."""
    if isinstance(wert, (int, float)) and not isinstance(wert, bool):
        return datetime.datetime.fromtimestamp(wert)
    if isinstance(wert, str):
        return datetime.datetime.fromisoformat(wert.replace("Z", "+00:00")).replace(tzinfo=None)
    raise AssertionError(f"keine Zeitangabe: {wert!r}")


class SitzungenBasis(KleinBasis):
    """Hilfen: anmelden mit eigenem User-Agent, Liste holen, Aufträge schicken, Geräte-Schlüssel holen und prüfen."""

    def anmelden_mit(self, benutzer, ua=UA_BROWSER) -> str:
        """Anmeldung per JSON mit User-Agent -> Sitzungswert."""
        _, kopf, _ = self.anfrage("POST", "/anmelden", {"benutzer": benutzer, "passwort": passwort(benutzer)}, {**GLEICH, "User-Agent": ua})
        wert = self.sitzung_aus(kopf)
        self.assertTrue(wert, "Anmeldung gescheitert")
        return wert

    def schluessel(self, benutzer, ua="Python-urllib/3.15") -> str:
        """Neuer Geräte-Schlüssel wie die App (POST /anmeldedienst/geraet ohne Herkunftskopf)."""
        status, _, text = self.anfrage("POST", "/anmeldedienst/geraet", {"benutzer": benutzer, "passwort": passwort(benutzer), "name": "Test-PC"},
                                       {"User-Agent": ua})
        self.assertEqual(status, 200, text)
        return json.loads(text)["schluessel"]

    def schluessel_gilt(self, schluessel) -> bool:
        """Lässt der Anmeldedienst den Geräte-Schlüssel noch herein?"""
        return self.pf.geraet_person(schluessel) is not None

    def sitzung_gilt(self, sitzung) -> bool:
        """Gilt die Sitzung noch (GET /anmeldedienst/geraete: 200 statt 401)?"""
        return self.anfrage("GET", "/anmeldedienst/geraete", kopf=GLEICH, sitzung=sitzung)[0] == 200

    def liste_roh(self, sitzung, kopf=None) -> tuple:
        """GET WEG_LISTE -> (Status, Körper)."""
        status, _, text = self.anfrage("GET", WEG_LISTE, kopf={**GLEICH, **(kopf or {})}, sitzung=sitzung)
        return status, text

    def sitzungen_von(self, sitzung) -> list:
        """Die Einträge der eigenen Sitzungen; scheitert, wenn die Antwort nicht die angenommene Form hat (nicht der Ersatz-Dienst dahinter)."""
        status, text = self.liste_roh(sitzung)
        self.assertEqual(status, 200, text[:200])
        daten = json.loads(text)
        self.assertIn("sitzungen", daten, "Weg fehlt: Antwort kommt vom Dienst dahinter")
        return daten["sitzungen"]

    def auftrag(self, weg, koerper, sitzung, kopf=None) -> tuple:
        """POST weg mit JSON von der eigenen Seite -> (Status, Körper)."""
        status, _, text = self.anfrage("POST", weg, koerper, {**GLEICH, **(kopf or {})}, sitzung)
        return status, text

    def sitzungsdatei(self) -> str:
        """Inhalt von sitzungen.json im Datenordner des Anmeldedienstes ("" ohne Datei)."""
        pfad = os.path.join(os.path.dirname(self.liste), anmeldedienst.SITZUNGEN_DATEI)
        if not os.path.isfile(pfad):
            return ""
        with open(pfad, encoding="utf-8") as f:
            return f.read()

    def ablage_text(self) -> str:
        """Inhalt aller Dateien im Datenordner des Anmeldedienstes zusammen (Liste, sitzungen.json und was der Bau sonst ablegt)."""
        ordner, teile = os.path.dirname(self.liste), []
        for name in sorted(os.listdir(ordner)):
            pfad = os.path.join(ordner, name)
            if os.path.isfile(pfad):
                with open(pfad, encoding="utf-8", errors="replace") as f:
                    teile.append(f.read())
        return "\n".join(teile)

    def ids_von(self, sitzung) -> set:
        """Kennungen aller Einträge der Liste dieser Sitzung."""
        return {e["id"] for e in self.sitzungen_von(sitzung)}


# --- Gruppe A: vorhandenes Verhalten --------------------------------------------------------------------------------------------

class PasswortNeuBeendetAlles(SitzungenBasis):
    """Nach neuem Passwort (Link „Passwort vergessen“, Zurücksetzen durch den Admin) gelten alte Sitzungen und Geräte-Schlüssel nicht mehr,
    und sie stehen auch nicht mehr in sitzungen.json (Speicherung nur so lange, wie die Sitzung gilt)."""

    def link_setzen(self, benutzer) -> str:
        """Trägt einen gültigen Link „Passwort vergessen“ direkt in die Liste ein -> Token."""
        token, link_hash = anmeldedienst.link_neu()
        daten = anmeldedienst.liste_lesen(self.liste)
        person = next(p for p in daten["personen"] if p["kennung"] == self.ids[benutzer])
        person[anmeldedienst.FELD_ZURUECKSETZEN] = [anmeldedienst.link_felder(link_hash, 3600)]
        anmeldedienst.liste_schreiben(self.liste, daten)
        return token

    def test_vergessen_link_beendet_sitzungen_und_schluessel(self):
        self.starten(("anna", {"admin": True}), ("ben", {"admin": False}))
        a1, a2, b = self.anmelden_mit("anna"), self.anmelden_mit("anna", UA_ANDROID), self.anmelden_mit("ben")
        s = self.schluessel("anna")
        self.pf.passwort_neu_per_link(self.link_setzen("anna"), anmeldedienst.passwort_hash("ganz-neu-123", TEST_RUNDEN))
        self.assertFalse(self.sitzung_gilt(a1))
        self.assertFalse(self.sitzung_gilt(a2))
        self.assertFalse(self.schluessel_gilt(s))
        self.assertTrue(self.sitzung_gilt(b), "fremde Sitzung darf nicht enden")
        self.assertNotIn(self.ids["anna"], self.sitzungsdatei())

    def test_admin_zuruecksetzen_beendet_sitzungen_und_schluessel(self):
        self.starten(("anna", {"admin": True}), ("ben", {"admin": False}))
        a, b = self.anmelden_mit("anna"), self.anmelden_mit("ben")
        s = self.schluessel("ben")
        status, text = self.auftrag("/anmeldedienst/admin/passwort-zuruecksetzen", {"id": self.ids["ben"]}, a)
        self.assertEqual(status, 200, text)
        self.assertFalse(self.sitzung_gilt(b))
        self.assertFalse(self.schluessel_gilt(s))
        self.assertTrue(self.sitzung_gilt(a))
        self.assertNotIn(self.ids["ben"], self.sitzungsdatei())


class AlteSitzungsdateiLesbar(SitzungenBasis):
    """Eine sitzungen.json im alten Format (nur kennung, salz, ablauf, beginn) gilt nach einem Neustart weiter."""

    def test_alte_datei_nach_neustart(self):
        self.starten(("anna", {"admin": True}))
        wert = self.anmelden_mit("anna")
        pfad = os.path.join(os.path.dirname(self.liste), anmeldedienst.SITZUNGEN_DATEI)
        salz = next(p for p in anmeldedienst.personen_lesen(self.liste) if p["kennung"] == self.ids["anna"])["salz"]
        jetzt = time.time()
        alt = {anmeldedienst.schluessel_hash(wert): {"kennung": self.ids["anna"], "salz": salz, "ablauf": jetzt + 3600, "beginn": jetzt - 60}}
        self.pf.beenden()
        self.pf = None                                          # tearDown nicht noch einmal: shutdown ohne serve_forever hinge
        with open(pfad, "w", encoding="utf-8") as f:
            json.dump(alt, f)
        neu = anmeldedienst.Anmeldedienst(os.path.dirname(self.liste), host="127.0.0.1", port=0, hosts="", app=self.app,
                                          personen_ordner=os.path.join(self.tmp, "personen"))
        self.addCleanup(neu.httpd.server_close)
        self.assertIsNotNone(neu.sitzung_person(wert))


# --- Gruppe B: neue Wege ---------------------------------------------------------------------------------------------------------

class ListeEigeneSitzungen(SitzungenBasis):
    """GET WEG_LISTE: nur eigene Einträge, genau einer „dieses Gerät“, Felder wie angenommen, nichts Geheimes in der Antwort."""

    def test_nur_eigene_und_genau_eine_aktuelle(self):
        self.starten(("anna", {"admin": True}), ("ben", {"admin": False}))
        a1, a2 = self.anmelden_mit("anna"), self.anmelden_mit("anna", UA_ANDROID)
        self.anmelden_mit("ben")
        self.schluessel("anna")
        eintraege = self.sitzungen_von(a1)
        self.assertEqual(len(eintraege), 3, "zwei Browser-Sitzungen und ein Geräte-Schlüssel")
        for e in eintraege:
            self.assertLessEqual(FELDER, set(e), e)
        self.assertEqual(sum(1 for e in eintraege if e["dieses"] is True), 1)
        ids_a1 = {e["id"] for e in eintraege if e["dieses"]}
        ids_a2 = {e["id"] for e in self.sitzungen_von(a2) if e["dieses"]}
        self.assertEqual(len(ids_a2), 1)
        self.assertNotEqual(ids_a1, ids_a2, "jede Sitzung sieht sich selbst als „dieses Gerät“")
        self.assertEqual(len({e["id"] for e in eintraege}), 3, "Kennungen je Eintrag eindeutig")

    def test_ohne_sitzung_401_fremde_seite_403(self):
        self.starten(("anna", {"admin": True}))
        a = self.anmelden_mit("anna")
        self.assertEqual(self.liste_roh(None)[0], 401)
        self.assertEqual(self.liste_roh(a, {"Sec-Fetch-Site": "cross-site"})[0], 403)
        self.sitzungen_von(a)                                           # Weg vorhanden (sonst nur grün, weil der Weg fehlt)

    def test_keine_geheimnisse_in_der_antwort(self):
        self.starten(("anna", {"admin": True}))
        a = self.anmelden_mit("anna")
        s = self.schluessel("anna")
        self.sitzungen_von(a)
        _, text = self.liste_roh(a)
        person = next(p for p in anmeldedienst.personen_lesen(self.liste) if p["kennung"] == self.ids["anna"])
        geheim = [a, anmeldedienst.schluessel_hash(a), s, anmeldedienst.schluessel_hash(s), person["salz"], person["hash"]]
        for wert in geheim:
            self.assertNotIn(wert.encode(), text)
            self.assertNotIn(wert[:16].encode(), text, "auch kein Anfang eines Geheimnisses")
        for wort in (b"hash", b"salz", b"schluessel", b"kennung"):
            self.assertNotIn(b'"' + wort + b'"', text)

    def test_kennungen_nicht_ableitbar(self):
        self.starten(("anna", {"admin": True}))
        a = self.anmelden_mit("anna")
        h = anmeldedienst.schluessel_hash(a)
        for e in self.sitzungen_von(a):
            self.assertIsInstance(e["id"], str)
            self.assertGreaterEqual(len(e["id"]), 16, "genug Zufall")
            self.assertNotIn(e["id"], h)
            self.assertNotIn(e["id"], a)

    def test_art_grob_und_ohne_echo(self):
        self.starten(("anna", {"admin": True}))
        browser = self.anmelden_mit("anna")
        for ua in (MARKE + "<script>x</script>", "x" * 5000, ""):
            self.anmelden_mit("anna", ua)
        ohne_geraet = self.ids_von(browser)
        self.schluessel("anna", ua="Python-urllib/3.15 " + MARKE)
        eintraege = self.sitzungen_von(browser)
        _, text = self.liste_roh(browser)
        self.assertNotIn(MARKE.encode(), text)
        self.assertNotIn(b"<script", text)
        for e in eintraege:
            self.assertIsInstance(e["art"], str)
            self.assertTrue(0 < len(e["art"]) <= ART_MAX, e["art"])
        arten = {e["art"] for e in eintraege}
        self.assertLessEqual(len(arten), 4, f"grobe Arten, kein Fingerabdruck: {arten}")
        eigene = next(e["art"] for e in eintraege if e["dieses"])
        geraet = [e["art"] for e in eintraege if e["id"] not in ohne_geraet]
        self.assertEqual(len(geraet), 1, "genau ein neuer Eintrag: der Geräte-Schlüssel")
        self.assertNotEqual(geraet[0], eigene, "Geräte-Schlüssel (App) unterscheidet sich vom Browser")

    def test_ua_und_ip_nicht_in_der_datei(self):
        self.starten(("anna", {"admin": True}))
        a = self.anmelden_mit("anna", UA_BROWSER + " " + MARKE)
        self.schluessel("anna", ua=MARKE)
        self.sitzungen_von(a)
        inhalt = self.ablage_text()
        self.assertNotIn(MARKE, inhalt)
        self.assertNotIn("127.0.0.1", inhalt, "IP höchstens gekürzt")

    def test_seit_und_zuletzt_lesbar_und_geordnet(self):
        self.starten(("anna", {"admin": True}))
        a = self.anmelden_mit("anna")
        vorher = datetime.datetime.now() - datetime.timedelta(minutes=2)
        for e in self.sitzungen_von(a):
            seit, zuletzt = zeitpunkt(e["seit"]), zeitpunkt(e["zuletzt"])
            self.assertLessEqual(seit, zuletzt)
            self.assertGreaterEqual(seit, vorher)

    def test_zuletzt_aktiv_wandert_mit(self):
        self.starten(("anna", {"admin": True}))
        a = self.anmelden_mit("anna")
        seit = zeitpunkt(next(e for e in self.sitzungen_von(a) if e["dieses"])["seit"])
        echt = time.time
        with mock.patch.object(anmeldedienst.time, "time", lambda: echt() + ZWEI_STUNDEN):
            self.sitzung_gilt(a)
            zuletzt = zeitpunkt(next(e for e in self.sitzungen_von(a) if e["dieses"])["zuletzt"])
        self.assertGreaterEqual(zuletzt - seit, datetime.timedelta(hours=1))

    def test_ueber_mitternacht_und_jahreswechsel(self):
        """Angemeldet am 31.12.2026 um 23:59, aktiv am 01.01.2027 um 00:01: „seit“ und „zuletzt“ liegen in verschiedenen Jahren."""
        self.starten(("anna", {"admin": True}))
        start = datetime.datetime(2026, 12, 31, 23, 59).timestamp()
        uhr = {"jetzt": start}
        with mock.patch.object(anmeldedienst.time, "time", lambda: uhr["jetzt"]):
            a = self.anmelden_mit("anna")
            uhr["jetzt"] = start + 2 * 60
            self.sitzung_gilt(a)
            eintrag = next(e for e in self.sitzungen_von(a) if e["dieses"])
        self.assertEqual(zeitpunkt(eintrag["seit"]).date(), datetime.date(2026, 12, 31))
        self.assertEqual(zeitpunkt(eintrag["zuletzt"]).date(), datetime.date(2027, 1, 1))

    def test_schaltjahr(self):
        """Angemeldet am 29.02.2028: Datum bleibt der 29.02."""
        self.starten(("anna", {"admin": True}))
        start = datetime.datetime(2028, 2, 29, 12, 0).timestamp()
        with mock.patch.object(anmeldedienst.time, "time", lambda: start):
            a = self.anmelden_mit("anna")
            eintrag = next(e for e in self.sitzungen_von(a) if e["dieses"])
        self.assertEqual(zeitpunkt(eintrag["seit"]).date(), datetime.date(2028, 2, 29))

    def test_abgelaufene_fehlen(self):
        self.starten(("anna", {"admin": True}))
        a, alt = self.anmelden_mit("anna"), self.anmelden_mit("anna")
        h = anmeldedienst.schluessel_hash(alt)
        with self.pf.lock:
            s = list(self.pf.sitzungen[h])
            s[2] = time.time() - 1                              # Ablauf (dritte Angabe) liegt zurück
            self.pf.sitzungen[h] = tuple(s)
        self.assertEqual(len(self.sitzungen_von(a)), 1)

    def test_geraete_schluessel_kommt_nicht_an_die_wege(self):
        self.starten(("anna", {"admin": True}))
        s = self.schluessel("anna")
        bearer = {"Authorization": f"Bearer {s}"}
        self.assertEqual(self.anfrage("GET", WEG_LISTE, kopf=bearer)[0], 401)
        for weg in (WEG_BEENDEN, WEG_ANDERE):
            self.assertEqual(self.anfrage("POST", weg, {"id": "x" * 32}, bearer)[0], 401, weg)


class AlteSitzungUeberHttp(SitzungenBasis):
    """Umstieg: Sitzungen aus einer sitzungen.json im alten Format (ohne Zusatzfelder) erscheinen in der Liste und lassen sich abmelden."""

    def test_alte_sitzung_in_liste_und_abmeldbar(self):
        self.anlegen("anna", admin=True)
        salz = next(p for p in anmeldedienst.personen_lesen(self.liste) if p["kennung"] == self.ids["anna"])["salz"]
        wert, jetzt = secrets.token_urlsafe(32), time.time()
        alt = {anmeldedienst.schluessel_hash(wert): {"kennung": self.ids["anna"], "salz": salz, "ablauf": jetzt + 3600, "beginn": jetzt - 60}}
        with open(os.path.join(os.path.dirname(self.liste), anmeldedienst.SITZUNGEN_DATEI), "w", encoding="utf-8") as f:
            json.dump(alt, f)
        self.starten()
        eintraege = self.sitzungen_von(wert)
        self.assertEqual(len(eintraege), 1)
        self.assertIs(eintraege[0]["dieses"], True)
        self.assertTrue(eintraege[0]["art"])
        zeitpunkt(eintraege[0]["seit"])
        status, text = self.auftrag(WEG_BEENDEN, {"id": eintraege[0]["id"]}, wert)
        self.assertEqual(status, 200, text)
        self.assertFalse(self.sitzung_gilt(wert))


class NurSolangeGueltigGespeichert(SitzungenBasis):
    """Nach dem Abmelden (einzeln, überall sonst, Admin, neues Passwort) steht keine Kennung des Eintrags mehr in einer Datei des Anmeldedienstes."""

    def eintraege_anlegen(self, benutzer) -> tuple:
        """Zwei Browser-Sitzungen und ein Geräte-Schlüssel -> (erste Sitzung, Kennungen aller drei Einträge)."""
        a = self.anmelden_mit(benutzer)
        self.anmelden_mit(benutzer, UA_ANDROID)
        self.schluessel(benutzer)
        ids = self.ids_von(a)
        self.assertEqual(len(ids), 3)
        return a, ids

    def nicht_mehr_gespeichert(self, ids) -> None:
        """Keine der Kennungen steht noch in einer Datei."""
        inhalt = self.ablage_text()
        for kennung in ids:
            self.assertNotIn(kennung, inhalt)

    def test_einzeln(self):
        self.starten(("anna", {"admin": True}))
        a, ids = self.eintraege_anlegen("anna")
        weg = ids - {e["id"] for e in self.sitzungen_von(a) if e["dieses"]}
        for kennung in weg:
            self.assertEqual(self.auftrag(WEG_BEENDEN, {"id": kennung}, a)[0], 200)
        self.nicht_mehr_gespeichert(weg)

    def test_ueberall_sonst(self):
        self.starten(("anna", {"admin": True}))
        a, ids = self.eintraege_anlegen("anna")
        weg = ids - {e["id"] for e in self.sitzungen_von(a) if e["dieses"]}
        self.assertEqual(self.auftrag(WEG_ANDERE, {}, a)[0], 200)
        self.nicht_mehr_gespeichert(weg)

    def test_admin(self):
        self.starten(("anna", {"admin": True}), ("ben", {"admin": False}))
        a = self.anmelden_mit("anna")
        _, ids = self.eintraege_anlegen("ben")
        self.assertEqual(self.auftrag(WEG_ADMIN, {"id": self.ids["ben"]}, a)[0], 200)
        self.nicht_mehr_gespeichert(ids)

    def test_admin_setzt_passwort_zurueck(self):
        self.starten(("anna", {"admin": True}), ("ben", {"admin": False}))
        a = self.anmelden_mit("anna")
        _, ids = self.eintraege_anlegen("ben")
        self.assertEqual(self.auftrag("/anmeldedienst/admin/passwort-zuruecksetzen", {"id": self.ids["ben"]}, a)[0], 200)
        self.nicht_mehr_gespeichert(ids)


class EinzelnAbmelden(SitzungenBasis):
    """POST WEG_BEENDEN: beendet genau den einen eigenen Eintrag; fremde und unbekannte gleich abgewiesen, ohne Echo."""

    def test_eigene_andere_sitzung_endet(self):
        self.starten(("anna", {"admin": True}))
        a, b = self.anmelden_mit("anna"), self.anmelden_mit("anna", UA_ANDROID)
        ziel = next(e["id"] for e in self.sitzungen_von(a) if not e["dieses"])
        status, text = self.auftrag(WEG_BEENDEN, {"id": ziel}, a)
        self.assertEqual(status, 200, text)
        self.assertFalse(self.sitzung_gilt(b))
        self.assertTrue(self.sitzung_gilt(a))
        self.assertEqual(len(self.sitzungen_von(a)), 1)

    def test_geraete_schluessel_endet_und_neu_anmelden_geht(self):
        self.starten(("anna", {"admin": True}))
        a = self.anmelden_mit("anna")
        s = self.schluessel("anna")
        ziel = next(e["id"] for e in self.sitzungen_von(a) if not e["dieses"])
        self.assertEqual(self.auftrag(WEG_BEENDEN, {"id": ziel}, a)[0], 200)
        self.assertFalse(self.schluessel_gilt(s))
        self.assertTrue(self.schluessel_gilt(self.schluessel("anna")), "mit Passwort wieder anmelden")

    def test_fremde_kennung_wie_unbekannt(self):
        self.starten(("anna", {"admin": True}), ("ben", {"admin": False}))
        a, b = self.anmelden_mit("anna"), self.anmelden_mit("ben")
        fremd = self.sitzungen_von(b)[0]["id"]
        unbekannt = self.auftrag(WEG_BEENDEN, {"id": "0" * len(fremd)}, a)
        versuch = self.auftrag(WEG_BEENDEN, {"id": fremd}, a)
        self.assertEqual(versuch, unbekannt, "kein Orakel für fremde Kennungen")
        self.assertNotEqual(versuch[0], 200)
        self.assertTrue(self.sitzung_gilt(b))

    def test_schutzregeln(self):
        self.starten(("anna", {"admin": True}))
        a, b = self.anmelden_mit("anna"), self.anmelden_mit("anna")
        ziel = next(e["id"] for e in self.sitzungen_von(a) if not e["dieses"])
        self.assertEqual(self.anfrage("POST", WEG_BEENDEN, {"id": ziel}, GLEICH)[0], 401)
        self.assertEqual(self.auftrag(WEG_BEENDEN, {"id": ziel}, a, {"Sec-Fetch-Site": "cross-site"})[0], 403)
        self.assertEqual(self.anfrage("POST", WEG_BEENDEN, {"id": ziel}, {"Origin": "http://boese.example"}, a)[0], 403)
        self.assertEqual(self.anfrage("POST", WEG_BEENDEN, json.dumps({"id": ziel}).encode(), {**GLEICH, "Content-Type": "text/plain"}, a)[0], 415)
        self.assertEqual(self.auftrag(WEG_BEENDEN, {"id": ziel, "f": "x" * 64 * 1024}, a)[0], 400)
        self.assertEqual(self.anfrage("POST", WEG_BEENDEN, b"{kaputt", {**GLEICH, "Content-Type": "application/json"}, a)[0], 400)
        self.assertTrue(self.sitzung_gilt(b), "abgewiesene Aufträge beenden nichts")

    def test_falsche_kennungen_400_ohne_echo(self):
        self.starten(("anna", {"admin": True}))
        a = self.anmelden_mit("anna")
        self.sitzungen_von(a)
        for falsch in ("../" + MARKE, 5, None, [MARKE], {"x": MARKE}, MARKE * 50, "", True):
            status, text = self.auftrag(WEG_BEENDEN, {"id": falsch}, a)
            self.assertEqual(status, 400, falsch)
            self.assertNotIn(MARKE.encode(), text)
            self.assertNotIn(b"Traceback", text)
        self.assertTrue(self.sitzung_gilt(a))

    def test_begrenzung_gegen_missbrauch(self):
        self.starten(("anna", {"admin": True}))
        a = self.anmelden_mit("anna")
        self.sitzungen_von(a)
        stati = [self.auftrag(WEG_BEENDEN, {"id": "0" * 32}, a)[0] for _ in range(STURM)]
        self.assertIn(429, stati, "schnelle Folge von Aufträgen wird begrenzt")


class UeberallSonstAbmelden(SitzungenBasis):
    """POST WEG_ANDERE: alle eigenen Sitzungen und Geräte-Schlüssel außer der aktuellen enden; andere Personen bleiben."""

    def test_andere_enden_aktuelle_bleibt(self):
        self.starten(("anna", {"admin": True}), ("ben", {"admin": False}))
        a, a2, a3 = self.anmelden_mit("anna"), self.anmelden_mit("anna", UA_ANDROID), self.anmelden_mit("anna")
        s, b = self.schluessel("anna"), self.anmelden_mit("ben")
        s_b = self.schluessel("ben")
        status, text = self.auftrag(WEG_ANDERE, {}, a)
        self.assertEqual(status, 200, text)
        self.assertTrue(self.sitzung_gilt(a))
        self.assertFalse(self.sitzung_gilt(a2))
        self.assertFalse(self.sitzung_gilt(a3))
        self.assertFalse(self.schluessel_gilt(s))
        self.assertTrue(self.sitzung_gilt(b))
        self.assertTrue(self.schluessel_gilt(s_b))
        eintraege = self.sitzungen_von(a)
        self.assertEqual(len(eintraege), 1, "Leer-Zustand: nur noch dieses Gerät")
        self.assertTrue(eintraege[0]["dieses"])

    def test_nur_mit_schutzregeln(self):
        self.starten(("anna", {"admin": True}))
        a, a2 = self.anmelden_mit("anna"), self.anmelden_mit("anna")
        self.sitzungen_von(a)
        self.assertEqual(self.anfrage("POST", WEG_ANDERE, {}, GLEICH)[0], 401)
        self.assertEqual(self.auftrag(WEG_ANDERE, {}, a, {"Sec-Fetch-Site": "cross-site"})[0], 403)
        self.assertEqual(self.anfrage("POST", WEG_ANDERE, {}, {"Origin": "http://boese.example"}, a)[0], 403)
        self.assertEqual(self.anfrage("POST", WEG_ANDERE, b"{}", {**GLEICH, "Content-Type": "text/plain"}, a)[0], 415)
        self.assertTrue(self.sitzung_gilt(a2))

    def test_nur_eine_sitzung_bleibt_200(self):
        """Grenzfall 0 andere Sitzungen: Auftrag gelingt, nichts endet."""
        self.starten(("anna", {"admin": True}))
        a = self.anmelden_mit("anna")
        self.assertEqual(self.auftrag(WEG_ANDERE, {}, a)[0], 200)
        self.assertTrue(self.sitzung_gilt(a))
        self.assertEqual(len(self.sitzungen_von(a)), 1)


class AdminBeendetAlle(SitzungenBasis):
    """POST WEG_ADMIN {"id": kennung}: nur Admin; alle Sitzungen und Geräte-Schlüssel der Person enden, die des Admins bleiben."""

    def test_admin_beendet_alle_einer_person(self):
        self.starten(("anna", {"admin": True}), ("ben", {"admin": False}))
        a, b1, b2 = self.anmelden_mit("anna"), self.anmelden_mit("ben"), self.anmelden_mit("ben", UA_ANDROID)
        s_b, s_a = self.schluessel("ben"), self.schluessel("anna")
        status, text = self.auftrag(WEG_ADMIN, {"id": self.ids["ben"]}, a)
        self.assertEqual(status, 200, text)
        self.assertFalse(self.sitzung_gilt(b1))
        self.assertFalse(self.sitzung_gilt(b2))
        self.assertFalse(self.schluessel_gilt(s_b))
        self.assertTrue(self.sitzung_gilt(a))
        self.assertTrue(self.schluessel_gilt(s_a))

    def test_kein_admin_403(self):
        self.starten(("anna", {"admin": True}), ("ben", {"admin": False}))
        a, b = self.anmelden_mit("anna"), self.anmelden_mit("ben")
        self.assertEqual(self.auftrag(WEG_ADMIN, {"id": self.ids["anna"]}, b)[0], 403)
        self.assertTrue(self.sitzung_gilt(a))

    def test_falsche_kennung_400_ohne_echo(self):
        self.starten(("anna", {"admin": True}))
        a = self.anmelden_mit("anna")
        for falsch in (MARKE, 5, None, "p" + "0" * 8):
            status, text = self.auftrag(WEG_ADMIN, {"id": falsch}, a)
            self.assertEqual(status, 400, falsch)
            self.assertNotIn(MARKE.encode(), text)
        self.assertTrue(self.sitzung_gilt(a))

    def test_admin_weg_mit_schutzregeln(self):
        self.starten(("anna", {"admin": True}), ("ben", {"admin": False}))
        a, b = self.anmelden_mit("anna"), self.anmelden_mit("ben")
        ziel = {"id": self.ids["ben"]}
        self.assertEqual(self.auftrag(WEG_ADMIN, ziel, a, {"Sec-Fetch-Site": "cross-site"})[0], 403)
        self.assertEqual(self.anfrage("POST", WEG_ADMIN, json.dumps(ziel).encode(), {**GLEICH, "Content-Type": "text/plain"}, a)[0], 415)
        self.assertTrue(self.sitzung_gilt(b))


if __name__ == "__main__":
    unittest.main()
