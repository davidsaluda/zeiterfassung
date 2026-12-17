# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Sync-Gesundheit (16.12.2026): Die Seite Synchronisieren zeigt „Stand der Geräte“, je Gerät die letzte Ablage und ob sein Stand mit
diesem Gerät übereinstimmt. Satz oben grün „Alle Geräte auf demselben Stand“, gelb „<Gerät> hinkt seit <Datum> hinterher“ (ab 1 Tag), gelb
„<Gerät> benutzt eine ältere App-Version“. „Zu tun“ bekommt einen gelben Eintrag, wenn ein Gerät länger als 7 Tage nicht synchronisiert hat.
Die Antworten nennen nur Zahlen, Zeiten und Namen, nie Inhalte der Tage.

Geprüft über die öffentlichen Antworten GET /api/abgleich und GET /api/zutun eines Test-Dienstes (Desktop-Fassung im Wegwerf-Ordner); die anderen
Geräte sind eigene Datenbanken mit eigenem Datenordner, alle gleichen über denselben Ordner ab. Wo die Aussage in der Antwort steht, war beim
Schreiben nicht festgelegt: Die Konstanten unten passt die Leitung beim Merge an die echte Schnittstelle an. Alle Daten sind erfunden."""
import html
import http.client
import importlib
import json
import os
import re
import tempfile
import threading
import unittest
from datetime import date, datetime, timedelta, timezone
from unittest import mock

import server
from daten import sicherung, sync
from routen import anschluesse, routen_sync
from tests.vorlage import SERVER_TAKT
from tests import testhilfen
from tests.test_einheitlich_p1 import sync_html

# ---- Schnittstelle (beim Merge an die echte Antwort angepasst) ----
# Den Satz oben baut die Oberfläche (seiten/sync.js, syncGesundheitHtml) aus den Feldern je Gerät in GET /api/abgleich; geprüft wird deshalb
# das echte HTML dieser Antwort in Node (wie test_sync_gesundheit). Zustand = Klasse der Ampel, Satz = Text des Abschnitts.
ABSCHNITT = 'id="sync-gesundheit"'                    # Abschnitt „Stand der Geräte“ im HTML der Seite Synchronisieren
MUSTER_AMPEL = r'sync-ampel (\w+)'                    # Klasse der Ampel im Abschnitt = Zustand
FELD_GERAETE = ("andere_geraete",)                    # Pfad zur Liste „Stand der Geräte“ (je anderes Gerät ein Eintrag)
FELD_GERAET_NAME = "eigener_name"                     # Name des Geräts im Eintrag
FELD_GERAET_ABLAGE = "erstellt"                       # letzte Ablage des Geräts (ISO-Zeit)
FELD_GERAET_GLEICH = "gleich"                         # stimmt sein Stand mit diesem Gerät überein (bool)
ZUSTAND_GRUEN, ZUSTAND_GELB = "ok", "alt"            # SYNC_AMPEL-Lagen; „offen“ (noch nicht gleich, unbekannt) ist weder grün noch gelb
TEXT_GRUEN = "Alle Geräte auf demselben Stand"
MUSTER_HINKT = r"{name} hinkt seit (\d{{1,2}}\.\d{{1,2}}\.(?:\d{{2,4}})?) hinterher"
TEXT_ALT = "{name} benutzt eine ältere App-Version"
ZUTUN_STUFE_GELB = "gelb"                             # Stufe des Eintrags in GET /api/zutun
ZUTUN_GERAET = "abgleich-geraet-alt"                  # Kennung des Eintrags „anderes Gerät hinkt“ (kern.zutun); der Text nennt kein Gerät

PASSWORT = "Gesundheit-Gegenprobe"
LAPTOP, HANDY, TABLET = "Laptop", "Handy", "Tablet"
TAG = date(2033, 5, 2)
NOTIZ = "Geheimnotiz-Zahnarzt-4711"                   # darf in keiner Antwort stehen
NACH_ABLAGE = timedelta(seconds=1)                    # Abstand einer Änderung zur Ablage davor bzw. danach
VERSION_NEU, VERSION_ALT = "20261216.0028", "20261201.1200"
# Module, die die App-Version beim Laden übernehmen; alle bekommen in den Tests dieselbe echte Versionsnummer statt der Prüfversion
VERSION_MODULE = ("urheber", "daten.sicherung", "daten.sync", "daten.update", "daten.demo", "kern.zutun", "routen.eingabe",
                  "routen.routen_oberflaeche", "server")


def _pfad(d, pfad):
    """Wert unter dem Pfad pfad (Folge von Schlüsseln) in d, None, wenn ein Teil fehlt."""
    for k in pfad:
        if not isinstance(d, dict) or k not in d:
            return None
        d = d[k]
    return d


def abschnitt(antwort: dict) -> str:
    """HTML des Abschnitts „Stand der Geräte“, wie die Oberfläche ihn aus der Antwort zeichnet; "" ohne Abschnitt."""
    geraete = [{**g, "app": ""} for g in _pfad(antwort, FELD_GERAETE) or []]   # versionText (grundlage.js) fehlt in den Stubs
    h = sync_html({"plattform": "desktop", "andere_geraete": geraete})
    if ABSCHNITT not in h:
        return ""
    s = h[h.index(ABSCHNITT):]
    return s[:s.index("</div>")]


def satz_oben(antwort: dict) -> str:
    """Der Satz oben über „Stand der Geräte“ als ein Text (mehrere Sätze mit „ | “ verbunden), leer, wenn die Antwort keinen nennt."""
    teile = re.split(r"<br>", re.sub(r"^.*?<span>", "", abschnitt(antwort), count=1, flags=re.S))
    return " | ".join(t for t in (html.unescape(re.sub(r"<[^>]+>", "", x)).strip() for x in teile) if t)


def zustand(antwort: dict) -> str:
    """Zustand des Satzes oben: Klasse der Ampel (ZUSTAND_GRUEN, ZUSTAND_GELB oder „offen“); None ohne Abschnitt."""
    m = re.search(MUSTER_AMPEL, abschnitt(antwort))
    return m[1] if m else None


def hinkt_datum(antwort: dict, name: str):
    """Das Datum aus „<name> hinkt seit <Datum> hinterher“ im Satz oben, None ohne diesen Satz."""
    m = re.search(MUSTER_HINKT.format(name=re.escape(name)), satz_oben(antwort))
    return m[1] if m else None


def geraet(antwort: dict, name: str) -> dict:
    """Der Eintrag des Geräts name in „Stand der Geräte“, None, wenn es fehlt."""
    liste = _pfad(antwort, FELD_GERAETE) or []
    return next((g for g in liste if isinstance(g, dict) and g.get(FELD_GERAET_NAME) == name), None)


def zutun_geraete(eintraege: list) -> list:
    """Die Einträge von „Zu tun“ zu anderen Geräten, die hinterherhinken."""
    return [e for e in eintraege if e.get("id") == ZUTUN_GERAET]


def vor_tagen(tage: float) -> datetime:
    """Zeitpunkt vor so vielen Tagen (lokale Zeit wie sync.synchronisieren)."""
    return datetime.now() - timedelta(days=tage)


class DreiGeraete(unittest.TestCase):
    """Drei Geräte an einem gemeinsamen Ordner; eines davon läuft als Test-Dienst (Desktop-Fassung) und ist „dieses Gerät“ der Antworten."""

    def setUp(self):
        """Wegwerf-Ordner, gemeinsamer Sync-Ordner, keine Update-Abfrage, echte Versionsnummer statt der Prüfversion."""
        t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(t.cleanup)
        self.basis = t.name
        self.ablage = os.path.join(self.basis, "ablage")
        os.makedirs(self.ablage)
        self.ziel = sicherung.OrdnerZiel(self.ablage, "lokal")
        for patch in (mock.patch.dict(os.environ, HO_PLATTFORM="desktop", HO_OHNE_UPDATE="1", HO_SICHERUNG_ZIEL=self.ablage, HO_SICHERUNG_ART="lokal"),
                      mock.patch.object(anschluesse, "FREIGABE_PORT", 0), mock.patch.object(anschluesse, "OBERFLAECHE_PORT", 0)):
            patch.start()
            self.addCleanup(patch.stop)
        self.version_setzen(VERSION_NEU)
        self.geraete = {}                                     # Name -> (Datenbank, Datenordner)
        self.httpd = None

    def version_setzen(self, version: str) -> None:
        """Setzt die App-Version in allen Modulen, die sie beim Laden übernommen haben (bis zum Ende des Tests)."""
        for name in VERSION_MODULE:
            try:
                modul = importlib.import_module(name)
            except ImportError:
                continue
            if hasattr(modul, "VERSION"):
                p = mock.patch.object(modul, "VERSION", version)
                p.start()
                self.addCleanup(p.stop)

    def dienst(self, name: str) -> None:
        """Startet das Gerät name als Test-Dienst (dieses Gerät der Antworten) mit Sync-Passwort und Namen."""
        ordner = os.path.join(self.basis, name)
        os.makedirs(ordner)
        self.httpd, db = server.erstellen(ordner, 0)
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        self.einrichten(name, db, ordner)

    def kopie(self, name: str) -> None:
        """Legt das Gerät name als eigene Datenbank mit eigenem Datenordner an (kein Dienst)."""
        db, ordner = testhilfen.geraet_anlegen(self.basis, name, PASSWORT, "zeiterfassung.db")
        self.einrichten(name, db, ordner)

    def einrichten(self, name: str, db, ordner: str) -> None:
        """Passwort und eigenen Gerätenamen setzen (Weg der Route PUT /api/abgleich) und das Gerät merken."""
        sicherung.passwort_setzen(ordner, PASSWORT)
        routen_sync.SyncRouten()._sync_einstellen(ordner, {"geraet_name": name})
        self.geraete[name] = (db, ordner)

    def sync(self, name: str, jetzt: datetime = None, version: str = None, format_: int = None) -> dict:
        """Gerät name gleicht über den Ordner ab, auf Wunsch zu einer anderen Zeit (Zeit seiner Ablage), mit anderer App-Version oder älterem Format."""
        db, ordner = self.geraete[name]
        with mock.patch.object(sicherung, "VERSION", version or VERSION_NEU), mock.patch.object(sync, "FORMAT", format_ or sync.FORMAT):
            return sync.synchronisieren(db, ordner, self.ziel, PASSWORT, jetzt)

    def runde(self, *namen, jetzt: datetime = None) -> None:
        """Zwei Durchgänge: Alle genannten Geräte gleichen nacheinander ab, danach hat jedes den Stand aller."""
        for _ in range(2):
            for n in namen:
                self.sync(n, jetzt)

    def tag(self, name: str, ho: int, notiz: str = "", zeit: datetime = None) -> None:
        """Gerät name trägt am Tag TAG ho Minuten Homeoffice ein (ein neuer Satz), auf Wunsch zur Zeit zeit (Ortszeit) statt jetzt."""
        db = self.geraete[name][0]
        if zeit is not None:
            db.uhr = lambda: zeit.astimezone(timezone.utc)          # Änderungszeit im Protokoll (Db.uhr, Weltzeit)
        try:
            db.tag_setzen(TAG, ho, 0, "", notiz)
        finally:
            db.uhr = lambda: datetime.now(timezone.utc)

    def holen(self, pfad: str) -> tuple:
        """GET pfad am Test-Dienst. -> (Antwort als dict, Rohtext)."""
        c = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=30)
        try:
            c.request("GET", pfad)
            r = c.getresponse()
            roh = r.read().decode("utf-8")
            self.assertEqual(r.status, 200, roh[:200])
            return json.loads(roh), roh
        finally:
            c.close()

    def stand(self) -> dict:
        """Antwort von GET /api/abgleich; sie muss eine Aussage zum Stand der Geräte enthalten."""
        a = self.holen("/api/abgleich")[0]
        self.assertIsNotNone(zustand(a), "kein Abschnitt „Stand der Geräte“ zur Antwort")
        return a

    def zutun(self) -> list:
        """Einträge von GET /api/zutun."""
        return self.holen("/api/zutun")[0]["eintraege"]


class AlleGleich(DreiGeraete):
    """Haben alle Geräte denselben Stand, ist der Satz oben grün und jedes Gerät gilt als übereinstimmend."""

    def test_alle_gleich_gruen(self):
        self.dienst(LAPTOP)
        self.kopie(HANDY)
        self.kopie(TABLET)
        self.tag(LAPTOP, 240)
        self.runde(LAPTOP, HANDY, TABLET)
        a = self.stand()
        self.assertEqual(zustand(a), ZUSTAND_GRUEN, satz_oben(a))
        self.assertIn(TEXT_GRUEN, satz_oben(a))
        for name in (HANDY, TABLET):
            with self.subTest(name):
                g = geraet(a, name)
                self.assertIsNotNone(g, f"{name} fehlt in „Stand der Geräte“")
                self.assertIs(g.get(FELD_GERAET_GLEICH), True)
                self.assertEqual(str(g.get(FELD_GERAET_ABLAGE))[:10], date.today().isoformat())   # letzte Ablage: heute

    def test_kein_hinweis_auf_alte_version_wenn_alle_gleich_alt_sind(self):
        """Gleiche Versionsnummer überall: kein Satz „ältere App-Version“, auch wenn die Nummer nicht die neueste ist."""
        self.dienst(LAPTOP)
        self.kopie(HANDY)
        self.runde(LAPTOP, HANDY)
        a = self.stand()
        self.assertNotIn(TEXT_ALT.format(name=HANDY), satz_oben(a))
        self.assertEqual(zustand(a), ZUSTAND_GRUEN, satz_oben(a))


class GeraetHinktHinterher(DreiGeraete):
    """Hat ein Gerät einen neueren Satz, den ein anderes seit mindestens einem Tag nicht übernommen hat, nennt der Satz oben das zurückliegende Gerät.
    Die Sätze tragen ihre Änderungszeit (Db.uhr): Das Handy ändert gleich nach der letzten Ablage des Laptops, erst heute gleicht es ab."""

    def zurueck(self, tage: float) -> datetime:
        """Alle drei gleichen vor tage Tagen ab; gleich danach trägt das Handy (Dienst) einen neuen Satz ein, gleicht heute ab, das Tablet
        übernimmt ihn, der Laptop nicht. Rückgabe: Zeit der letzten Ablage des Laptops."""
        self.dienst(HANDY)
        self.kopie(LAPTOP)
        self.kopie(TABLET)
        damals = vor_tagen(tage)
        self.tag(LAPTOP, 240, zeit=damals - NACH_ABLAGE)
        self.runde(LAPTOP, HANDY, TABLET, jetzt=damals)
        self.tag(HANDY, 300, zeit=damals + NACH_ABLAGE)      # neuer Satz auf dem Handy
        self.sync(HANDY)
        self.sync(TABLET)                                    # das Tablet übernimmt ihn, der Laptop nicht
        self.sync(HANDY)
        return damals

    def test_aus_sicht_des_neueren_geraets_hinkt_das_andere(self):
        damals = self.zurueck(3)
        a = self.stand()
        self.assertEqual(zustand(a), ZUSTAND_GELB, satz_oben(a))
        datum = hinkt_datum(a, LAPTOP)
        self.assertIsNotNone(datum, f"erwartet „{LAPTOP} hinkt seit … hinterher“, war: {satz_oben(a)!r}")
        self.assertTrue(datum.startswith(f"{damals:%d.%m.}"), datum)     # seit der letzten Ablage des Laptops
        self.assertIsNone(hinkt_datum(a, TABLET), satz_oben(a))          # das Tablet hat den Satz übernommen
        self.assertIs(geraet(a, LAPTOP).get(FELD_GERAET_GLEICH), False)
        self.assertIs(geraet(a, TABLET).get(FELD_GERAET_GLEICH), True)

    def test_unter_einem_tag_noch_kein_hinkt(self):
        """Grenze: Erst ab einem Tag ohne Übernahme heißt es „hinkt hinterher“."""
        self.zurueck(0.5)
        a = self.stand()
        self.assertIsNone(hinkt_datum(a, LAPTOP), satz_oben(a))

    def test_nach_der_uebernahme_wieder_gruen(self):
        self.zurueck(3)
        self.sync(LAPTOP)
        self.sync(HANDY)
        a = self.stand()
        self.assertEqual(zustand(a), ZUSTAND_GRUEN, satz_oben(a))
        self.assertIsNone(hinkt_datum(a, LAPTOP))


class LangeNichtSynchronisiert(DreiGeraete):
    """„Zu tun“ meldet gelb, wenn einem anderen Gerät eine Änderung dieses Geräts länger als 7 Tage fehlt. Eine alte Datei allein reicht nicht:
    Ein Gerät legt nur bei geändertem Inhalt eine neue Datei ab (sync.geraete_stand)."""

    def aufbau(self, tage: float) -> None:
        """Tablet gleicht zuletzt vor tage Tagen ab, Laptop (Dienst) und Handy heute."""
        self.dienst(LAPTOP)
        self.kopie(HANDY)
        self.kopie(TABLET)
        self.runde(TABLET, jetzt=vor_tagen(tage))
        self.runde(LAPTOP, HANDY)

    def aufbau_hinkt(self, tage: float) -> None:
        """Alle gleichen vor tage Tagen ab; dann ändert der Laptop (Dienst) etwas, Laptop und Handy gleichen heute ab, das Tablet nicht."""
        self.dienst(LAPTOP)
        self.kopie(HANDY)
        self.kopie(TABLET)
        damals = vor_tagen(tage)
        self.runde(LAPTOP, HANDY, TABLET, jetzt=damals)
        self.tag(LAPTOP, 240, zeit=damals + NACH_ABLAGE)
        self.runde(LAPTOP, HANDY)

    def test_acht_tage_ohne_ablage_gelber_eintrag(self):
        self.aufbau_hinkt(8)
        e = zutun_geraete(self.zutun())
        self.assertEqual(len(e), 1, e)
        self.assertEqual(e[0]["stufe"], ZUTUN_STUFE_GELB)
        self.assertIsNotNone(hinkt_datum(self.stand(), TABLET))          # welches Gerät, nennt die Seite
        self.assertIsNone(hinkt_datum(self.stand(), HANDY))

    def test_acht_tage_ohne_aenderung_kein_eintrag(self):
        """Ohne Änderung seit der letzten Datei des Tablets hinkt es nicht, auch nach 8 Tagen."""
        self.aufbau(8)
        self.assertEqual(zutun_geraete(self.zutun()), [])

    def test_sechs_tage_noch_kein_eintrag(self):
        self.aufbau_hinkt(6)
        self.assertEqual(zutun_geraete(self.zutun()), [])

    def test_seite_zeigt_letzte_ablage_des_geraets(self):
        self.aufbau(8)
        g = geraet(self.stand(), TABLET)
        self.assertIsNotNone(g)
        self.assertEqual(str(g.get(FELD_GERAET_ABLAGE))[:10], vor_tagen(8).date().isoformat())


class AeltereAppVersion(DreiGeraete):
    """Legt ein Gerät seine Datei mit einer älteren App-Version oder einem älteren Format ab, nennt der Satz oben es gelb."""

    def test_aeltere_version_gelb(self):
        self.dienst(LAPTOP)
        self.kopie(HANDY)
        self.kopie(TABLET)
        self.runde(LAPTOP, HANDY)
        self.sync(TABLET, version=VERSION_ALT)
        self.sync(LAPTOP)
        a = self.stand()
        self.assertEqual(zustand(a), ZUSTAND_GELB, satz_oben(a))
        self.assertIn(TEXT_ALT.format(name=TABLET), satz_oben(a))
        self.assertNotIn(TEXT_ALT.format(name=HANDY), satz_oben(a))

    def test_aelteres_format_gelb(self):
        """Ein älteres Format schreibt nur eine ältere App (das Format hängt an der Version); erkannt wird sie an ihrer Versionsnummer."""
        self.dienst(LAPTOP)
        self.kopie(HANDY)
        self.kopie(TABLET)
        self.sync(TABLET, version=VERSION_ALT, format_=sync.FORMAT - 1)          # zuerst: Sähe das Tablet schon neuere Dateien, legte es nichts ab (ZU_NEU)
        self.runde(LAPTOP, HANDY)
        a = self.stand()
        self.assertEqual(zustand(a), ZUSTAND_GELB, satz_oben(a))
        self.assertIn(TEXT_ALT.format(name=TABLET), satz_oben(a))


class KeineInhalte(DreiGeraete):
    """Die Antworten nennen nur Zahlen, Zeiten und Namen; keine Notiz und kein Tag aus den Sätzen."""

    def test_antworten_ohne_tagesinhalte(self):
        self.dienst(LAPTOP)
        self.kopie(HANDY)
        self.kopie(TABLET)
        self.runde(LAPTOP, HANDY, TABLET, jetzt=vor_tagen(9))
        self.tag(HANDY, 437, NOTIZ)
        self.sync(HANDY)
        self.sync(LAPTOP)                                    # der Dienst liest die Datei mit der Notiz
        a, roh = self.holen("/api/abgleich")
        self.assertIsNotNone(zustand(a), "kein Abschnitt „Stand der Geräte“ zur Antwort")
        _, roh_zutun = self.holen("/api/zutun")
        for text in (roh, roh_zutun):
            self.assertNotIn(NOTIZ, text)
        gesundheit = json.dumps([abschnitt(a), _pfad(a, FELD_GERAETE)], ensure_ascii=False)
        for inhalt in (NOTIZ, TAG.isoformat(), f"{TAG:%d.%m.%Y}"):   # Minuten nicht geprüft: Zahlen stehen auch in Kennungen
            self.assertNotIn(inhalt, gesundheit, inhalt)


if __name__ == "__main__":
    unittest.main()
