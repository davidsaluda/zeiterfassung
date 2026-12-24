# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Sync-Kern 16.12.2026 (Sync-Audit, leistung.md, Log-Regel): Grenze der Fassung beim Schreiben (M1), Eingang an der Ablage macht die Automatik
fällig (M2), Automatik beim Eintragen eines Servers (M3), Grenzen der Empfänger schon beim Speichern (N1), unveränderte Dateien nicht laden (L1),
ETag der GitHub-Liste (L7), eigenes Paket nicht neu bauen (L2), gleiche Sätze nicht prüfen (L5), ruhige Läufe ohne Protokollzeile.
Alle Daten sind erfunden, die Passwörter stehen nur für diese Tests hier."""
import contextlib
import hashlib
import io
import json
import os
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from unittest import mock

import server
import urheber
from daten import konfig, sicherung, sync
from daten.db import Db, STAND_GERAETE_MAX
from kern.regeln import Abschnitt
from routen import ziele
from tests.speicherziel import TestZiel
from tests.vorlage import SERVER_TAKT, frisch

PASSWORT = "Sync-Kern-Pruefung"
T0 = datetime(2033, 5, 2, 8, 0, 0, tzinfo=timezone.utc)
TAG = date(2033, 5, 2)
VIELE = 70                                                   # mehr Kennungen, als ein Empfänger annimmt (STAND_GERAETE_MAX)


def _alte_fassung(n: int = VIELE) -> dict:
    """Fassung eines Eintrags, den viele (auch längst entfernte) Geräte geändert haben: n Kennungen mit Zählern 1 bis n."""
    return {f"{i:016x}": i + 1 for i in range(n)}


class Zwei(unittest.TestCase):
    """Zwei Datenbanken a und b mit eigener Kennung und gemeinsamer Test-Uhr."""

    def setUp(self):
        """Legt a und b an; beide tragen denselben Tag mit einer Fassung aus VIELE Kennungen."""
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.addCleanup(konfig.zuruecksetzen)
        self.uhr = T0
        self.a, self.b = (self.neu(n) for n in "ab")
        satz = {"wert": {"ho": 240, "dst": 0, "art": "", "notiz": "", "konto": 0, "attest": "", "freigabe": 0, "kommen": -1, "gehen": -1,
                         "pause": 0, "befreit": 0}, "zeit": "2033-05-01T08:00:00", "geraet": "0000000000000000", "fassung": _alte_fassung()}
        for db in (self.a, self.b):
            db.saetze_schreiben({("tag", TAG.isoformat()): satz})

    def neu(self, name):
        """Frische Datenbank mit eigener Kennung und der Test-Uhr."""
        db = frisch(os.path.join(self.t.name, name, "zeiterfassung.db"), name * 16)
        db.uhr = lambda: self.uhr
        return db

    def holen(self, nach, von):
        """„nach“ liest den Stand von „von“ (wie über die Sync-Datei)."""
        self.uhr += timedelta(minutes=1)
        return sync.zusammenfuehren(nach, sync.paket_lesen(sync.paket(von)))

    def fassung(self, db) -> dict:
        """Fassung des Tages in db."""
        return db.saetze()[("tag", TAG.isoformat())]["fassung"]


class FassungInDerGrenze(Zwei):
    """M1: Die Fassung eines Satzes bleibt beim Schreiben in der Grenze der Empfänger; sonst lehnten alle Geräte die ganze Datei ab."""

    def test_eigene_aenderung_bei_70_kennungen_bleibt_in_der_grenze(self):
        self.a.tag_setzen(TAG, 300, 0, "", "")
        f = self.fassung(self.a)
        self.assertLessEqual(len(f), STAND_GERAETE_MAX)
        self.assertEqual(f[self.a.geraet], 1)                 # die eigene Kennung bleibt immer
        self.assertEqual(max(f.values()), VIELE)              # der höchste Zähler geht nicht verloren
        self.assertEqual(f[db_sammel()], max(_alte_fassung()[g] for g in _alte_fassung() if g not in f))

    def test_datei_mit_gekuerzter_fassung_nimmt_der_empfaenger_an(self):
        self.a.tag_setzen(TAG, 300, 0, "", "")
        self.assertEqual(len(sync.paket_lesen(sync.paket(self.a))), len(self.a.saetze()))   # vorher: SyncFehler(UNGUELTIG) für die ganze Datei

    def test_zu_grosse_fassung_aus_alten_staenden_geht_gekuerzt_hinaus(self):
        """Ein Satz, der vor der Korrektur mit 71 Kennungen gespeichert wurde, darf die eigene Datei nicht unbrauchbar machen."""
        self.a.saetze_schreiben({("tag", TAG.isoformat()): {**self.a.saetze()[("tag", TAG.isoformat())], "fassung": _alte_fassung(VIELE + 1)}})
        sync.paket_lesen(sync.paket(self.a))

    def test_gleicher_inhalt_kommt_zur_ruhe(self):
        """Beide Geräte ändern gleich: Ihre gekürzten Fassungen unterscheiden sich (je eigene Kennung), der Inhalt nicht."""
        self.a.tag_setzen(TAG, 300, 0, "", "")
        self.b.tag_setzen(TAG, 300, 0, "", "")
        self.holen(self.b, self.a)
        for _ in range(4):
            self.holen(self.a, self.b)
            self.holen(self.b, self.a)
        gen = (self.a.gen, self.b.gen)
        self.holen(self.a, self.b)
        self.holen(self.b, self.a)
        self.assertEqual((self.a.gen, self.b.gen), gen)       # nichts mehr zu schreiben: kein Hin und Her ohne Ende
        self.assertEqual(self.a.saetze()[("tag", TAG.isoformat())]["wert"]["ho"], 300)

    def test_folgeaenderung_kommt_ohne_konflikt_an(self):
        """Nur A ändert: B übernimmt, obwohl B die zusammengelegten Kennungen noch einzeln trägt; danach ebenso in Gegenrichtung."""
        for db in (self.a, self.b):
            db.lebende = frozenset({self.a.geraet, self.b.geraet})
        self.a.tag_setzen(TAG, 300, 0, "", "")
        self.assertEqual({k: v for k, v in self.holen(self.b, self.a).items() if k in ("uebernommen", "konflikte")}, {"uebernommen": 1, "konflikte": 0})
        self.b.tag_setzen(TAG, 0, 300, "", "")
        self.assertEqual({k: v for k, v in self.holen(self.a, self.b).items() if k in ("uebernommen", "konflikte")}, {"uebernommen": 1, "konflikte": 0})
        self.a.tag_setzen(TAG, 120, 0, "", "")
        self.assertEqual(self.holen(self.b, self.a)["konflikte"], 0)
        self.assertEqual(self.b.saetze()[("tag", TAG.isoformat())]["wert"]["ho"], 120)

    def test_lebendes_geraet_mit_kleinem_zaehler_bleibt_einzeln(self):
        """Ein Gerät mit frischer Sync-Datei bleibt einzeln, auch wenn sein Zähler der kleinste ist (neu dazugekommen)."""
        neu = "00000000000000ff"
        self.a.lebende = frozenset({neu})
        self.a.saetze_schreiben({("tag", TAG.isoformat()): {**self.a.saetze()[("tag", TAG.isoformat())], "fassung": {**_alte_fassung(), neu: 1}}})
        self.a.tag_setzen(TAG, 300, 0, "", "")
        self.assertEqual(self.fassung(self.a)[neu], 1)

    def test_gleichzeitige_aenderung_bleibt_ein_konflikt(self):
        self.a.tag_setzen(TAG, 300, 0, "", "")
        self.b.tag_setzen(TAG, 0, 300, "", "")
        self.assertEqual(self.holen(self.b, self.a)["konflikte"], 1)
        self.assertEqual(self.b.saetze()[("tag", TAG.isoformat())]["wert"]["dst"], 300)   # nie still überschrieben


def db_sammel():
    """Kennung, unter der die Zähler zusammengelegter Geräte stehen."""
    from daten import db
    return db.SAMMEL


class GleicheSaetzeNichtPruefen(Zwei):
    """L5: In einer geänderten Datei werden Sätze, die dem gespeicherten gleichen, nicht erneut geprüft; neue und geänderte immer."""

    def roh(self, db) -> dict:
        """Inhalt der Sync-Datei von db als dict."""
        return json.loads(sync.paket(db))

    def test_unveraenderte_saetze_laufen_nicht_durch_die_pruefung(self):
        self.holen(self.b, self.a)
        self.a.tag_setzen(date(2033, 5, 3), 240, 0, "", "")
        with mock.patch.object(sync, "satz_pruefen", wraps=sync.satz_pruefen) as pruefen:
            r = sync._paket_lesen(sync.paket(self.a), self.b.saetze())
        self.assertEqual(pruefen.call_count, 1)               # nur der neue Tag
        self.assertEqual(list(r[0]), [("tag", "2033-05-03")])

    def test_geaenderter_wert_bei_gleicher_zeit_geraet_fassung_kommt_nicht_herein(self):
        """Manipulierte Datei: Wert geändert, Zeit, Gerät und Fassung gleich. Er gilt nicht als „gleich“, wird geprüft und nie still übernommen."""
        d = self.roh(self.a)
        for s in d["saetze"]:
            if s["schluessel"] == TAG.isoformat():
                s["wert"]["ho"] = 480
        r = sync.zusammenfuehren(self.b, sync._paket_lesen(json.dumps(d).encode(), self.b.saetze())[0])
        self.assertEqual(r["uebernommen"], 0)
        self.assertEqual(self.b.saetze()[("tag", TAG.isoformat())]["wert"]["ho"], 240)

    def test_geaenderter_ungueltiger_wert_lehnt_die_datei_ab(self):
        d = self.roh(self.a)
        for s in d["saetze"]:
            if s["schluessel"] == TAG.isoformat():
                s["wert"]["ho"] = -5
        with self.assertRaises(sync.SyncFehler):
            sync._paket_lesen(json.dumps(d).encode(), self.b.saetze())

    def test_gleicher_satz_mit_wahrheitswert_statt_zahl_wird_geprueft(self):
        """JSON true ist in Python gleich 1: Der Vergleich muss den Text vergleichen, sonst entfiele die Prüfung für einen geänderten Satz."""
        d = self.roh(self.a)
        for s in d["saetze"]:
            if s["schluessel"] == TAG.isoformat():
                s["fassung"]["0000000000000000"] = True
        with self.assertRaises(sync.SyncFehler):
            sync._paket_lesen(json.dumps(d).encode(), self.b.saetze())

    def test_ohne_bestand_wie_bisher(self):
        self.assertEqual(sync.paket_lesen(sync.paket(self.a)).keys(), self.a.saetze().keys())


class Ablauf(unittest.TestCase):
    """Zwei Geräte mit eigenem Datenordner an einem gemeinsamen Ziel."""

    def setUp(self):
        """Senkt die Schlüssel-Runden, legt die Geräte a und b mit gleichem Passwort an und lässt beide einmal synchronisieren."""
        runden, sicherung.RUNDEN = sicherung.RUNDEN, sicherung.RUNDEN_MIN
        self.addCleanup(setattr, sicherung, "RUNDEN", runden)
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.addCleanup(konfig.zuruecksetzen)
        self.oa, self.ob = (os.path.join(self.t.name, n) for n in "ab")
        self.a, self.b = (self.geraet(o) for o in (self.oa, self.ob))
        self.ziel = self.ziel_neu()
        for _ in range(2):
            for db, o in ((self.a, self.oa), (self.b, self.ob)):
                sync.synchronisieren(db, o, self.ziel, PASSWORT)

    def geraet(self, ordner):
        """Datenbank und Passwort für ein Gerät im Ordner."""
        os.makedirs(ordner)
        db = Db(os.path.join(ordner, "zeiterfassung.db"), sicherung.geraet_lesen(ordner)["geraet"])
        sicherung.passwort_setzen(ordner, PASSWORT)
        return db

    def ziel_neu(self):
        """Das gemeinsame Ziel."""
        return TestZiel("drive")


class EntfernteGeraeteImLauf(Ablauf):
    """M1 wie im Betrieb: Der Tag trägt 70 Kennungen längst entfernter Geräte (keine Datei an irgendeinem Ziel). Was die Läufe von
    synchronisieren über die lebenden Geräte wissen, genügt: Eine Folgeänderung kommt ohne Konflikt an, gleichzeitige bleiben Konflikte."""

    def setUp(self):
        """Wie Ablauf, dazu der Tag mit 70 Kennungen auf beiden Geräten und zwei Runden Synchronisieren."""
        super().setUp()
        satz = {"wert": {"ho": 240, "dst": 0, "art": "", "notiz": "", "konto": 0, "attest": "", "freigabe": 0, "kommen": -1, "gehen": -1,
                         "pause": 0, "befreit": 0}, "zeit": "2033-05-01T08:00:00", "geraet": "0000000000000000", "fassung": _alte_fassung()}
        for db in (self.a, self.b):
            db.saetze_schreiben({("tag", TAG.isoformat()): satz})
        self.runde()

    def runde(self):
        """a, dann b synchronisieren; -> Ergebnis von b."""
        sync.synchronisieren(self.a, self.oa, self.ziel)
        return sync.synchronisieren(self.b, self.ob, self.ziel)

    def test_folgeaenderung_ohne_konflikt(self):
        self.a.tag_setzen(TAG, 300, 0, "", "")
        r = self.runde()
        self.assertEqual((r["uebernommen"], len(self.b.konflikte())), (1, 0))
        self.b.tag_setzen(TAG, 0, 300, "", "")
        sync.synchronisieren(self.b, self.ob, self.ziel)
        sync.synchronisieren(self.a, self.oa, self.ziel)
        self.assertEqual((self.a.saetze()[("tag", TAG.isoformat())]["wert"]["dst"], len(self.a.konflikte())), (300, 0))

    def test_gleichzeitige_aenderung_bleibt_konflikt(self):
        self.a.tag_setzen(TAG, 300, 0, "", "")
        self.b.tag_setzen(TAG, 0, 300, "", "")
        self.runde()
        self.assertEqual(len(self.b.konflikte()), 1)
        self.assertEqual(self.b.saetze()[("tag", TAG.isoformat())]["wert"]["dst"], 300)


class AblageMitSummen(TestZiel):
    """Wie die Ablage am Server: Die Liste nennt je Datei die SHA-256 (kennung), eigene Merkliste; zählt die geladenen Dateien."""
    merk, summe_vergleichen = "netz:", True

    def __init__(self):
        """Leer, ohne geladene Dateien."""
        super().__init__("server")
        self.summen, self.geladen = {}, []

    def sync_namen(self):
        """Namen samt Summen, wie GET /api/ablage."""
        self.summen = {n: hashlib.sha256(d).hexdigest() for n, d in self.dateien.items()}
        return super().sync_namen()

    def kennung(self, name):
        """Prüfsumme der Datei laut Liste."""
        return self.summen.get(name)

    @staticmethod
    def kennung_von(daten):
        """Prüfsumme wie in der Liste."""
        return hashlib.sha256(daten).hexdigest()

    def lesen(self, name):
        """Lädt und zählt."""
        self.geladen.append(name)
        return super().lesen(name)


class UnveraenderteNichtLaden(Ablauf):
    """L1: Nennt die Liste eine Prüfsumme, lädt ein ruhiger Lauf eine unveränderte fremde Datei nicht."""

    def ziel_neu(self):
        """Ablage mit Prüfsummen in der Liste."""
        return AblageMitSummen()

    def test_ruhiger_lauf_laedt_nichts(self):
        self.ziel.geladen.clear()
        r = sync.synchronisieren(self.a, self.oa, self.ziel)
        self.assertEqual(self.ziel.geladen, [])
        self.assertEqual((r["ok"], r["geraete"]), (True, 1))   # das andere Gerät zählt weiter mit

    def test_nach_neustart_laedt_der_server_nichts(self):
        """Am eigenen Server ist die Summe der Liste der Abdruck selbst: Auch ohne Merkliste im Speicher (Neustart) lädt ein ruhiger Lauf nichts."""
        sync._GELADEN.clear()
        self.ziel.geladen.clear()
        sync.synchronisieren(self.a, self.oa, self.ziel)
        self.assertEqual(self.ziel.geladen, [])

    def test_geaenderte_datei_wird_geladen(self):
        self.b.tag_setzen(TAG, 240, 0, "", "")
        sync.synchronisieren(self.b, self.ob, self.ziel)
        self.ziel.geladen.clear()
        r = sync.synchronisieren(self.a, self.oa, self.ziel)
        self.assertEqual(len(self.ziel.geladen), 1)
        self.assertEqual(r["uebernommen"], 1)


class RepoMitBlobKennung(AblageMitSummen):
    """Wie GitHub: Die Liste nennt je Datei die Blob-sha (Git-Format, nicht der Abdruck), eigene Merkliste, keine Summe der eigenen Datei."""
    merk, summe_vergleichen, eigener_stand = "github:", False, True

    def sync_namen(self):
        """Namen samt Blob-sha."""
        self.summen = {n: sicherung.GitHubZiel.kennung_von(d) for n, d in self.dateien.items()}
        return TestZiel.sync_namen(self)

    kennung_von = staticmethod(sicherung.GitHubZiel.kennung_von)


class UnveraenderteNichtLadenGitHub(UnveraenderteNichtLaden):
    """L1 an GitHub: Kennung der Liste und Abdruck unterscheiden sich, die Merkliste im Speicher (_GELADEN) verbindet sie."""

    def ziel_neu(self):
        """Repo mit Blob-Kennungen."""
        return RepoMitBlobKennung()

    def test_nach_neustart_laedt_der_server_nichts(self):
        """An GitHub lädt der erste Lauf nach einem Neustart jede Datei einmal (Merkliste nur im Speicher), danach nicht mehr."""
        sync._GELADEN.clear()
        self.ziel.geladen.clear()
        sync.synchronisieren(self.a, self.oa, self.ziel)
        sync.synchronisieren(self.a, self.oa, self.ziel)
        self.assertEqual(len(self.ziel.geladen), 1)


class PaketNichtNeuBauen(Ablauf):
    """L2: Ohne neue Daten und mit gleichen Angaben baut ein Lauf die eigene Datei nicht neu."""

    def test_ruhiger_lauf_baut_kein_paket(self):
        with mock.patch.object(sync, "paket", wraps=sync.paket) as bauen:
            sync.synchronisieren(self.a, self.oa, self.ziel)
        self.assertEqual(bauen.call_count, 0)

    def test_neue_daten_bauen_neu_und_legen_ab(self):
        self.a.tag_setzen(TAG, 240, 0, "", "")
        r = sync.synchronisieren(self.a, self.oa, self.ziel)
        self.assertTrue(r[sync.ABGELEGT])
        self.assertEqual(sync.synchronisieren(self.b, self.ob, self.ziel)["uebernommen"], 1)

    def test_ruhiger_lauf_legt_nichts_ab(self):
        self.assertFalse(sync.synchronisieren(self.a, self.oa, self.ziel)[sync.ABGELEGT])

    def test_neue_app_version_legt_einmal_neu_ab(self):
        """Nach einem App-Update trägt die Datei sonst noch die alte Version (die Karte „Stand der Geräte“ meldete dann „ältere App-Version“)."""
        with mock.patch.object(urheber, "VERSION", "20261224.1100"):
            self.assertTrue(sync.synchronisieren(self.a, self.oa, self.ziel)[sync.ABGELEGT])
            self.assertFalse(sync.synchronisieren(self.a, self.oa, self.ziel)[sync.ABGELEGT])

    def test_geaenderte_lebende_bauen_neu(self):
        """paket kürzt mit db.lebende: ändert sich die Liste ohne neues Schreiben, gilt die gemerkte Kürzung nicht mehr."""
        stand = self.a.gen
        sync._eigenes_paket(self.a, stand, False, {})
        self.a.lebende = frozenset({self.a.geraet, "wiederbelebt"})
        with mock.patch.object(sync, "paket", wraps=sync.paket) as bauen:
            sync._eigenes_paket(self.a, stand, False, {})
        self.assertEqual(self.a.gen, stand)
        self.assertEqual(bauen.call_count, 1)


class EingangMachtFaellig(Ablauf):
    """M2: Eine angenommene Datei an der Ablage macht die Automatik für dieses Ziel fällig, kurz verzögert (Bündeln)."""

    def setUp(self):
        """Wie Ablauf, dazu Automatik an und ein leerer Eingang."""
        super().setUp()
        sicherung.geraet_aendern(self.oa, abgleich_auto=True)
        sync._EINGANG.clear()
        self.addCleanup(sync._EINGANG.clear)

    def schritt(self):
        """Ein Blick der Automatik mit einem Zustand, der ohne Eingang nicht fällig ist."""
        jetzt = datetime.now()
        return sync.automatik_schritt(self.a, self.oa, self.ziel, jetzt, (self.a.gen, jetzt, 0))[1]

    def test_ohne_eingang_nicht_faellig(self):
        self.assertIsNone(self.schritt())

    def test_eingang_eines_anderen_datenordners_zaehlt_nicht(self):
        with mock.patch.object(sync, "EINGANG_BUENDELN", 0):
            sync.eingang_melden(self.ob, self.ziel)
            self.assertIsNone(self.schritt())

    def test_eingang_nach_der_buendelzeit_faellig(self):
        with mock.patch.object(sync, "EINGANG_BUENDELN", 0):
            sync.eingang_melden(self.oa, self.ziel)
            self.assertIsNotNone(self.schritt())
            self.assertIsNone(self.schritt())                  # einmal: der Eingang ist abgearbeitet

    def test_eingang_wartet_die_buendelzeit(self):
        sync.eingang_melden(self.oa, self.ziel)
        self.assertIsNone(self.schritt())


class AutomatikBeimServer(unittest.TestCase):
    """M3: Eine neu eingetragene Server-Adresse schaltet „Automatisch synchronisieren“ ein wie GitHub; dieselbe Adresse noch einmal nicht."""

    def setUp(self):
        """Temp-Ordner mit Gerätedatei, Server-Liste ohne Netz."""
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        p = mock.patch.object(sicherung.NetzZiel, "sync_namen", return_value=[])
        p.start()
        self.addCleanup(p.stop)

    def test_neue_adresse_schaltet_automatik_ein(self):
        self.assertTrue(ziele.ablage_einrichten(self.t.name, "https://zeiterfassung.example")[0]["abgleich_auto"])

    def test_gleiche_adresse_laesst_die_wahl(self):
        sicherung.geraet_aendern(self.t.name, ablage_adresse="https://zeiterfassung.example")
        self.assertNotIn("abgleich_auto", ziele.ablage_einrichten(self.t.name, "https://zeiterfassung.example")[0])

    def test_leere_adresse_laesst_die_wahl(self):
        self.assertNotIn("abgleich_auto", ziele.ablage_einrichten(self.t.name, "")[0])

    def test_ausdrueckliche_wahl_derselben_anfrage_gilt(self):
        """PUT /api/abgleich mit neuer Adresse und „auto“: false: Die Wahl der Person gilt vor der Vorgabe der neuen Adresse."""
        from routen.routen_sync import SyncRouten
        stub = mock.Mock(_angaben_pruefen=SyncRouten._angaben_pruefen)
        with mock.patch.dict(os.environ, {"HO_PLATTFORM": "desktop"}):
            SyncRouten._sync_einstellen(stub, self.t.name, {"server": "https://zeiterfassung.example", "auto": False})
        g = sicherung.geraet_lesen(self.t.name)
        self.assertEqual((g["ablage_adresse"], g["abgleich_auto"]), ("https://zeiterfassung.example", False))


class LebendeKennungen(unittest.TestCase):
    """M1: Geräte mit frischer Sync-Datei bleiben einzeln; alle anderen (entfernt, abgemeldet, seit VERALTET_TAGE ohne neue Datei) legt
    db.fassung_kuerzen zuerst zusammen und SAMMEL deckt sie."""

    def test_ohne_zaehlung_unbekannt(self):
        self.assertIsNone(sync.lebende_kennungen({"abgleich_zaehlung": {}}))

    def test_frisch_und_aktiv(self):
        alt = (datetime.now() - timedelta(days=sync.VERALTET_TAGE + 1)).isoformat(timespec="seconds")
        frisch_ = datetime.now().isoformat(timespec="seconds")
        k = [f"{i:016x}" for i in range(4)]
        n = [sicherung.sync_name(x) for x in k]
        g = {"abgleich_zaehlung": {"": {"aktiv": [n[0], n[1]], "weg": [n[2]]}}, "abgleich_aus": False,
             "sync_geraete": {n[0]: {"erstellt": alt}, n[1]: {"erstellt": frisch_}, n[3]: {"erstellt": alt}}}
        self.assertEqual(sync.lebende_kennungen(g), {k[1]})
        neu = f"{9:016x}"
        self.assertEqual(sync.lebende_kennungen(g, aktiv={n[3], sicherung.sync_name(neu)}), {k[1], neu})   # Dateien dieses Laufs zählen mit


class GrenzenBeimSpeichern(unittest.TestCase):
    """N1: Was ein Empfänger ablehnen würde (Regeln über 200 000 Zeichen, mehr als 500 Abschnitte), lehnt schon das Speichern ab."""

    def setUp(self):
        """Frische Datenbank, eingebaute Regeln."""
        self.db = frisch()
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)

    def test_zu_lange_regeln_werden_abgelehnt_und_nichts_geaendert(self):
        vorher = self.db.meta_lesen("konfig")
        konfig._stand().unbekannt[konfig.BEGINN] = {"zukunft": "x" * sync.KONFIG_MAX}
        with self.assertRaises(konfig.KonfigFehler) as fall:
            konfig.speichern(self.db)
        self.assertIn("zu umfangreich", str(fall.exception))
        self.assertEqual(self.db.meta_lesen("konfig"), vorher)
        self.assertEqual(konfig._stand().unbekannt, {})        # der Stand im Speicher folgt wieder der Datenbank

    def test_mehr_als_500_abschnitte_werden_abgelehnt(self):
        with self.db._c() as c:
            c.executemany("INSERT INTO abschnitt (von,bis,wochenstunden,art,arbeitstage,tagesminuten) VALUES (?,?,?,?,?,?)",
                          [(f"{2000 + i // 12:04d}-{i % 12 + 1:02d}-01", f"{2000 + i // 12:04d}-{i % 12 + 1:02d}-02", 40, "normal", "", "")
                           for i in range(sync.ABSCHNITTE_MAX)])
        with self.assertRaises(konfig.KonfigFehler):
            self.db.abschnitt_speichern(Abschnitt(date(2199, 1, 1), date(2199, 1, 2)))
        erster = self.db.abschnitte()[0]
        self.db.abschnitt_speichern(Abschnitt(erster.von, erster.bis, 20, id=erster.id))   # ändern bleibt erlaubt


class GitHubETag(unittest.TestCase):
    """L7: Die Liste des Repos wird mit dem ETag der letzten Antwort abgefragt (304 ohne Rate-Limit-Verbrauch). Nach eigenem Ablegen oder
    Löschen gilt wieder die frische Abfrage (GITHUB_FRISCH), sonst käme eine veraltete Kennung (422)."""

    def setUp(self):
        """Ersetzt die Verbindung durch ein Repo im Speicher, das ETags kennt."""
        self.anfragen, self.dateien = [], {sicherung.sync_name("00000000000000a1"): "sha1"}
        sicherung._GITHUB_LISTEN.clear()
        self.addCleanup(sicherung._GITHUB_LISTEN.clear)
        p = mock.patch.object(sicherung, "_netz_anfrage", side_effect=self.antwort)
        p.start()
        self.addCleanup(p.stop)
        self.ziel = sicherung.GitHubZiel("ich/daten", "github_pat_test")

    def etag(self):
        """ETag des Inhalts im Repo."""
        return '"' + hashlib.sha256(json.dumps(self.dateien, sort_keys=True).encode()).hexdigest() + '"'

    def antwort(self, methode, adresse, kopf, koerper, warten, antwort_kopf=None):
        """Antwortet wie GitHub: Liste mit ETag, 304 bei passendem If-None-Match, PUT legt ab."""
        self.anfragen.append((methode, kopf.get("If-None-Match")))
        if methode == "PUT":
            self.dateien[adresse.rpartition("/")[2]] = "neu"
            return 200, json.dumps({"content": {"sha": "neu"}}).encode()
        if kopf.get("If-None-Match") == self.etag():
            return 304, b""
        if antwort_kopf is not None:
            antwort_kopf["ETag"] = self.etag()
        return 200, json.dumps([{"name": n, "sha": s, "type": "file"} for n, s in self.dateien.items()]).encode()

    def test_zweite_liste_mit_etag_und_304(self):
        erste = self.ziel.sync_namen()
        self.assertEqual(sicherung.GitHubZiel("ich/daten", "github_pat_test").sync_namen(), erste)   # neues Ziel je Lauf
        self.assertEqual([a[1] for a in self.anfragen], [sicherung.GITHUB_FRISCH, self.etag()])

    def test_nach_eigenem_ablegen_wieder_frisch(self):
        self.ziel.sync_namen()
        self.ziel.ablegen(sicherung.sync_name("00000000000000b2"), b"x")
        self.ziel.sync_namen()
        self.assertEqual(self.anfragen[-1][1], sicherung.GITHUB_FRISCH)

    def test_anderes_token_bekommt_keine_gemerkte_liste(self):
        self.ziel.sync_namen()
        sicherung.GitHubZiel("ich/daten", "github_pat_anders").sync_namen()
        self.assertEqual(self.anfragen[-1][1], sicherung.GITHUB_FRISCH)


class GitHubETagUeberUrllib(unittest.TestCase):
    """L7 über die echte Verbindung (_netz_anfrage, urllib) an einen Server auf diesem Rechner: urllib liefert die 304 als Status, der ETag
    kommt aus der Antwort."""

    def setUp(self):
        """Startet ein Repo im Speicher, das ETag setzt und auf passendes If-None-Match mit 304 antwortet."""
        import http.server
        import threading
        sicherung._GITHUB_LISTEN.clear()
        self.addCleanup(sicherung._GITHUB_LISTEN.clear)
        test = self
        test.kopfe = []

        class Repo(http.server.BaseHTTPRequestHandler):
            """Antwortet auf GET /repos/ich/daten/contents/ wie GitHub."""

            def log_message(self, *_):
                """Kein Zugriffsprotokoll."""

            def do_GET(self):
                """Liste mit ETag oder 304."""
                test.kopfe.append(self.headers.get("If-None-Match"))
                if self.headers.get("If-None-Match") == '"e1"':
                    self.send_response(304)
                    self.end_headers()
                    return
                inhalt = json.dumps([{"name": sicherung.sync_name("00000000000000a1"), "sha": "s1", "type": "file"}]).encode()
                self.send_response(200)
                self.send_header("ETag", '"e1"')
                self.send_header("Content-Length", str(len(inhalt)))
                self.end_headers()
                self.wfile.write(inhalt)
        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Repo)
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)

    def ziel(self):
        """Ein neues Ziel je Lauf an den Server auf diesem Rechner."""
        z = sicherung.GitHubZiel("ich/daten", "github_pat_test", warten=5)
        z.api = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        return z

    def test_304_ueber_urllib(self):
        erste = self.ziel().sync_namen()
        self.assertEqual(self.ziel().sync_namen(), erste)
        self.assertEqual(self.kopfe, [sicherung.GITHUB_FRISCH, '"e1"'])


class RuhigeLaeufeOhneZeile(unittest.TestCase):
    """Log-Regel: Eine Zeile SYNC_ZEILE nur mit übernommenen Sätzen, eigenem Ablegen oder Fehler; ruhige Läufe zählt nur der Tageszähler."""

    def zeilen(self, ergebnis, n=1) -> str:
        """Ausgabe von n Automatik-Schritten mit diesem Ergebnis."""
        aus = io.StringIO()
        with mock.patch.object(sync, "automatik_schritt", return_value=((0, None, 0), ergebnis)), contextlib.redirect_stdout(aus):
            for _ in range(n):
                server._sync_schritt("ordner", None, "", None, datetime(2033, 5, 2, 8, 0), (0, None, 0))
        return aus.getvalue()

    def test_hundert_ruhige_laeufe_schreiben_keine_zeile(self):
        self.assertEqual(self.zeilen({"ok": True, "uebernommen": 0, "geraete": 2, sync.ABGELEGT: False}, 100), "")

    def test_uebernommen_schreibt_eine_zeile(self):
        self.assertIn("1 übernommen", self.zeilen({"ok": True, "uebernommen": 1, "geraete": 2, sync.ABGELEGT: False}))

    def test_eigenes_ablegen_schreibt_eine_zeile(self):
        self.assertIn("Sync ordner: ok", self.zeilen({"ok": True, "uebernommen": 0, "geraete": 2, sync.ABGELEGT: True}))

    def test_fehler_schreibt_eine_zeile(self):
        self.assertIn("Fehler", self.zeilen({"ok": False, "fehler": "x"}))


if __name__ == "__main__":
    unittest.main()
