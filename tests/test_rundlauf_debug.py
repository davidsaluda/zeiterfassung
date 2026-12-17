# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Rundlauf (Debugging 29.11.2026): Ein voller Datenbestand (Demo aus festem Samen, dazu alle Arten, Abschnitte, Konten, Einträge, Sonderzeichen,
Papierkorb) geht über jeden Weg der App auf ein leeres Gerät und kommt dort gleich an: Sicherung (.db), verschlüsselte Sicherung, Sync-Datei
(verschlüsselt) und Profil-Datei. Verglichen werden die Rohdaten aller Tabellen und die Zähler (Monat, Jahr, Quote, Urlaub, Gleitzeit, Freizeitkonto).
Einen Rückimport der CSV- oder Excel-Dateien bietet die App nicht an (nur Export). Nur Wegwerf-Datenbanken, alle Daten erfunden."""
import os
import sqlite3
import tempfile
import unittest
from datetime import date

from daten import demo, konfig, papierkorb, sicherung, stempel, sync
from daten.db import ABSCHNITTE, EINRICHTUNG, RESTURLAUB_BEHALTEN, SYNC_META, ZAEHLER_AB, Db
from kern import bericht, regeln, woche
from kern.regeln import Abschnitt
from routen.routen_zeiten import tag_mit_rueckgaengig
from tests.speicherziel import TestZiel  # noqa: E402

SAMEN = "design-pruefung"                       # derselbe feste Samen wie die Design-Prüfung (HO_DEMO_SAMEN)
HEUTE = date(2026, 11, 28)                      # „Erfassung gültig ab“ liegt dann im selben Jahr: Startwerte und Übertrag sind gesetzt
PASSWORT = "Nur-ein-Test-2027"
ZEITFORMAT = "hhmm"
SONDERZEICHEN = '=SUMME(A1); "Zitat" <b>&amp;</b> üß€ 😀'   # Steuerzeichen bereinigt die App schon beim Speichern (notiz_bereinigen)
# Meta-Schlüssel, die bewusst nur auf diesem Gerät gelten (Kommentare in db.py und konfig.py): Sie wandern nicht im Sync
NUR_DIESES_GERAET = {EINRICHTUNG, ZAEHLER_AB, konfig.SCHALTER, konfig.PROFIL_WAHL, "demo_regeln"}
# Beim Einspielen einer Sicherung leert die App diese Tabellen mit Absicht (Db._eingespielt_umstellen): Uhr, Konflikte und Papierkorb gehören zum Gerät
GELEERT_BEIM_EINSPIELEN = ("stempel", "konflikt", "papierkorb")
# Tabellen mit gemeinsamem Inhalt (der Sync überträgt sie); stand und konflikt sind Verwaltung des Syncs selbst
IM_SYNC = ("tag", "jahr", "konto", "abschnitt", "meta")
# je Familie von Einstellungen ein Schlüssel, den die Quelle haben muss (sonst vergliche der Sync Leeres mit Leerem)
PFLICHT_META = ("konfig", konfig.STARTWERTE, "eintraege_2026-11-27", "familientage_2026", "kappung_uebernahme_2026", RESTURLAUB_BEHALTEN.format(2026),
                "buero_pro_woche", "buero_pro_woche_monat", "jahreswechsel_2025_steuer", "nachweis_name", "profil:Rundlauf Teilzeit")


def tabellen(db) -> dict:
    """Rohinhalt aller Tabellen der Datei: {Tabelle: sortierte Zeilen mit allen Spalten (PRAGMA, nicht die Feldlisten der App)}."""
    con = sqlite3.connect(db.pfad)
    try:
        namen = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        return {n: sorted(con.execute(f"SELECT * FROM {n}").fetchall(), key=repr) for n in namen}
    finally:
        con.close()


def zaehler(db) -> dict:
    """Alle Zähler, die die Person sieht, mit den Regeln dieser Datenbank (konfig ist global, darum vorher laden)."""
    konfig.laden(db)
    jahre = sorted({t.datum.year for t in db.tage_alle()})
    monate = sorted({(t.datum.year, t.datum.month) for t in db.tage_alle()})
    return {"jahre": {j: bericht.jahr(db, j, ZEITFORMAT) for j in jahre},
            "monate": {m: bericht.monat(db, *m, ZEITFORMAT) for m in monate},
            "urlaub": {j: bericht.urlaub_stand(db, j) for j in jahre},
            "gleitzeit": bericht.gleitzeit(db, ZEITFORMAT),
            "freizeit": woche.freizeit_verlauf(db, HEUTE, ZEITFORMAT)}


def roh_im_sync(db) -> dict:
    """Rohinhalt der gemeinsamen Tabellen: Abschnitte ohne ihre Nummer (gilt nur je Gerät), meta nur mit den Schlüsseln aus SYNC_META."""
    t = tabellen(db)
    roh = {n: t[n] for n in IM_SYNC}
    roh["abschnitt"] = sorted((z[1:] for z in roh["abschnitt"]), key=repr)
    roh["meta"] = [z for z in roh["meta"] if SYNC_META.fullmatch(z[0])]
    return roh


def inhalt_im_sync(db) -> dict:
    """Was der Sync überträgt: Werte aller Sätze (ohne die Nummern der Abschnitte, sie gelten nur je Gerät)."""
    return {k: s["wert"] for k, s in db.saetze().items() if not s["geloescht"]}


class Rundlauf(unittest.TestCase):
    """Quelle mit allem, was die App kennt; jeder Test bringt sie über einen Weg auf ein leeres Gerät."""

    def setUp(self):
        """Senkt die Schlüssel-Runden, legt eine Quell-Datenbank mit Gerät an, befüllt sie und merkt die Zähler."""
        self.runden = sicherung.RUNDEN
        sicherung.RUNDEN = sicherung.RUNDEN_MIN
        self.t = tempfile.TemporaryDirectory()
        self.quelle_ordner = self.ordner("quelle")
        self.quelle = Db(os.path.join(self.quelle_ordner, "zeiterfassung.db"), sicherung.geraet_lesen(self.quelle_ordner)["geraet"])
        befuellen(self.quelle)
        self.vorher_zaehler = zaehler(self.quelle)

    def tearDown(self):
        """Stellt die Schlüssel-Runden wieder her, setzt die Einstellungen zurück und entfernt den Temp-Ordner."""
        sicherung.RUNDEN = self.runden
        konfig.zuruecksetzen()
        self.t.cleanup()

    def ordner(self, name: str) -> str:
        """Neuer Datenordner eines Geräts."""
        o = os.path.join(self.t.name, name)
        os.makedirs(o)
        return o

    def leeres_geraet(self, name: str):
        """(Db, Datenordner) eines frisch eingerichteten Geräts ohne Daten."""
        o = self.ordner(name)
        return Db(os.path.join(o, "zeiterfassung.db"), sicherung.geraet_lesen(o)["geraet"]), o

    def gleiche_zaehler(self, ziel):
        """Zähler des Ziels gleich denen der Quelle."""
        self.assertEqual(zaehler(ziel), self.vorher_zaehler)

    def test_quelle_hat_alle_arten(self):
        """Der Rundlauf prüft nur, was in der Quelle steckt: alle Arten, Abschnitte, Konten, Einträge, Papierkorb."""
        arten = {t.art for t in self.quelle.tage_alle()}
        self.assertLessEqual({"", regeln.KRANK_ATTEST, regeln.KRANK_IM_DIENST, "urlaub", "angespart", "gleittag", regeln.SONDERURLAUB, regeln.KIND_KRANK, "freizeit"}, arten)
        self.assertEqual({a.art for a in self.quelle.abschnitte()}, {"teilzeit", "elternzeit", "elternteilzeit"})
        self.assertTrue(papierkorb.liste(self.quelle))
        meta = dict(tabellen(self.quelle)["meta"])
        self.assertTrue(any(k.startswith("eintraege_") for k in meta))
        self.assertEqual([k for k in PFLICHT_META if k not in meta], [])
        tage = self.quelle.tage_alle()
        self.assertTrue(any(t.attest for t in tage) and any(t.freigabe for t in tage))
        self.assertTrue(any(a.tagesminuten for a in self.quelle.abschnitte()))
        self.assertTrue(self.quelle.jahr_einstellung(2027)["eigene_frei"])
        self.assertTrue(self.vorher_zaehler["freizeit"]["genommen"] and self.vorher_zaehler["urlaub"][2026]["konten"])
        self.assertTrue(any(t.notiz == SONDERZEICHEN for t in self.quelle.tage_alle()))
        self.assertTrue(any(sum(stempel.kappzeit(self.quelle, t).values()) for t in self.quelle.tage_alle() if t.kommen >= 0))

    def test_sicherung_in_leere_app(self):
        """Sicherung herunterladen (GET /api/sicherung) und in eine leere App einspielen: alle Tabellen gleich bis auf die mit Absicht geleerten."""
        ziel, o = self.leeres_geraet("ziel")
        datei = os.path.join(self.t.name, "download.db")
        with open(datei, "wb") as f:
            f.write(self.quelle.sicherung_bytes())
        ziel.wiederherstellen(datei, os.path.join(o, "sicherung"))
        self.vergleich_eingespielt(ziel)

    def test_verschluesselte_sicherung_auf_zweitem_geraet(self):
        """Verschlüsselte Sicherung (Handy-Apps, Web-App) mit Passwort auf einem anderen Gerät einspielen."""
        sicherung.passwort_setzen(self.quelle_ordner, PASSWORT)
        ablage = TestZiel("drive")
        sicherung.sichern(self.quelle, self.quelle_ordner, ablage)
        name = sicherung.liste(ablage)[0]["name"]
        ziel, o = self.leeres_geraet("ziel")
        sicherung.wiederherstellen(ziel, o, ablage.lesen(name), PASSWORT)
        self.vergleich_eingespielt(ziel, neu_gestempelt=True)

    def vergleich_eingespielt(self, ziel, neu_gestempelt=False):
        """Nach dem Einspielen: alle Tabellen der Quelle gleich (bis auf die geleerten und den Zähler-Anfang des Syncs), Zähler gleich.
        neu_gestempelt: Das Einspielen gilt als neuester Stand (Sync-Fund 5), das Protokoll trägt Zeit, Gerät und Fassung des Ziels;
        verglichen werden dort nur Eintrag und Löschmarke."""
        vorher, nachher = tabellen(self.quelle), tabellen(ziel)
        for n in GELEERT_BEIM_EINSPIELEN:
            self.assertEqual(nachher.pop(n), [], n)
            vorher.pop(n)
        nachher["meta"] = [z for z in nachher["meta"] if z[0] != ZAEHLER_AB]
        if neu_gestempelt:
            self.assertEqual({z[3] for z in nachher["stand"]}, {ziel.geraet})
            for t in (vorher, nachher):
                t["stand"] = sorted((art, schluessel, geloescht) for art, schluessel, _, _, _, geloescht in t["stand"])
        self.assertEqual(nachher, vorher)
        self.gleiche_zaehler(ziel)

    def test_sync_datei_auf_zweites_geraet(self):
        """Sync über ein gemeinsames Ziel: Die verschlüsselte Datei der Quelle bringt alles Gemeinsame auf ein leeres zweites Gerät."""
        ablage = TestZiel("drive")
        ziel, o = self.leeres_geraet("ziel")
        for ordner in (self.quelle_ordner, o):
            sicherung.passwort_setzen(ordner, PASSWORT)
        sync.synchronisieren(self.quelle, self.quelle_ordner, ablage, PASSWORT)
        r = sync.synchronisieren(ziel, o, ablage, PASSWORT)
        self.assertTrue(r["ok"], r)
        self.assertEqual((r["uebersprungen"], r["gesperrt"]), (0, 0))
        self.assertEqual(inhalt_im_sync(ziel), inhalt_im_sync(self.quelle))
        self.assertEqual(roh_im_sync(ziel), roh_im_sync(self.quelle))
        self.assertEqual(ziel.konflikte(), {})
        self.gleiche_zaehler(ziel)
        vorher = inhalt_im_sync(self.quelle)
        sync.synchronisieren(self.quelle, self.quelle_ordner, ablage, PASSWORT)   # zurück: Die Vorgaben des neuen Geräts überschreiben nichts
        self.assertEqual((inhalt_im_sync(self.quelle), self.quelle.konflikte()), (vorher, {}))
        self.gleiche_zaehler(self.quelle)

    def test_jeder_meta_schluessel_wandert_oder_gilt_nur_hier(self):
        """Kein Meta-Schlüssel der Quelle fällt still aus dem Sync: entweder in SYNC_META oder bewusst nur auf diesem Gerät."""
        weg = {k for k, _ in tabellen(self.quelle)["meta"] if not SYNC_META.fullmatch(k) and k not in NUR_DIESES_GERAET}
        self.assertEqual(weg, set())

    def test_abschnitte_im_sync_ohne_nummern(self):
        """Die Abschnitte kommen als ein Satz an, gleich bis auf die Nummer (gilt je Gerät)."""
        liste = inhalt_im_sync(self.quelle)[ABSCHNITTE]["liste"]
        self.assertEqual(len(liste), 3)
        self.assertNotIn("id", liste[0])

    def test_profil_datei_zurueck(self):
        """Eigenes Profil exportieren (Profil-Datei) und auf einem leeren Gerät importieren: gleiche Regeln, Farbe und Darstellung."""
        konfig.laden(self.quelle)
        eigenes = next(p for p in konfig.profile(self.quelle) if p["name"] == PROFIL)
        ziel, _ = self.leeres_geraet("ziel")
        konfig.profil_importieren(ziel, konfig.profil_datei(eigenes))
        konfig.laden(ziel)
        zurueck = next(p for p in konfig.profile(ziel) if p["name"] == PROFIL)
        self.assertEqual(konfig.profil_datei(zurueck), konfig.profil_datei(eigenes))

    def test_vergleich_merkt_einen_verlust(self):
        """Gegenprobe: Fehlt im Ziel ein Tag, ist der Vergleich rot (sonst bewiese das Grün oben nichts)."""
        ziel, o = self.leeres_geraet("ziel")
        datei = os.path.join(self.t.name, "download.db")
        with open(datei, "wb") as f:
            f.write(self.quelle.sicherung_bytes())
        ziel.wiederherstellen(datei, os.path.join(o, "sicherung"))
        t = next(t for t in ziel.tage_alle() if t.art == "angespart")
        ziel.tag_setzen(t.datum, 0, 0, "", "")
        with self.assertRaises(AssertionError):
            self.vergleich_eingespielt(ziel)


PROFIL = "Rundlauf Teilzeit"


def befuellen(db) -> None:
    """Demo aus festem Samen, dazu alles, was die Demo nicht zieht: Abschnitte Teilzeit und Elternzeit, angesparter Urlaub mit Konto, Sonderurlaub,
    Kind krank, Krank im Dienst, Tag mit Einträgen und Kappzeit, Notiz mit Sonderzeichen, Jahreswechsel, Nachweis-Kopf, Profil und ein Papierkorb-Eintrag."""
    konfig.laden(db)
    demo.befuellen(db, HEUTE, SAMEN)
    konfig.aendern({"wochenstunden": 39.0}, "ab_datum", "2026-11-16")   # eine zweite Version der Regeln (Satz „konfig“)
    konfig.speichern(db)
    db.abschnitt_speichern(Abschnitt(date(2026, 10, 1), date(2026, 10, 31), 20.0, "teilzeit", "Mo,Di,Mi"))
    db.abschnitt_speichern(Abschnitt(date(2027, 2, 1), date(2027, 4, 30), 0.0, "elternzeit", ""))
    db.konto_setzen(2025, 4)
    db.abschnitt_speichern(Abschnitt(date(2027, 5, 1), date(2027, 6, 30), 30.0, "elternteilzeit", "Mo,Di,Mi,Do", tagesminuten="Mo:480,Di:480,Mi:480,Do:360"))
    db.jahr_setzen(2027, 30, [date(2027, 1, 4)], namen={"2027-01-04": "Betriebsausflug"})
    for schluessel, wert in (("familientage_2026", "1"), (RESTURLAUB_BEHALTEN.format(2026), "1"), ("buero_pro_woche", "2.5"), ("buero_pro_woche_monat", "2.0")):
        db.meta_setzen(schluessel, wert)
    db.kappung_uebernahme_setzen(2026, 5)
    db.nachweis_kopf_setzen(demo.NACHWEIS_KOPF)                        # die Demo setzt ihn nur mit Modul Monatsnachweis (ab Werk nur bei „Nur Büro“)
    db.jahreswechsel_abhaken(2025, "steuer")
    for datum, art, felder in (("2026-11-02", "angespart", {"konto": 2025}), ("2026-11-03", regeln.SONDERURLAUB, {"notiz": "Umzug"}),
                               ("2026-11-04", regeln.KIND_KRANK, {}), ("2026-11-05", regeln.KRANK_IM_DIENST, {"ho": "2:00", "dst": "1:00"}),
                               ("2026-11-06", "krank", {"notiz": SONDERZEICHEN, "attest": "2026-11-06"}), ("2026-11-09", "freizeit", {}), ("2026-11-10", "", {"ho": "10:30", "freigabe": True}),
                               ("2027-01-05", "urlaub", {"notiz": "über den Jahreswechsel"})):
        tag_mit_rueckgaengig(db, {"datum": datum, "art": art, **felder})   # über die Prüfung der App wie eine Eingabe
    tag_mit_rueckgaengig(db, {"datum": "2026-11-27", "art": "", "notiz": "Kappzeit vor 06:00",
                              "eintraege": [{"art": "ho", "kommen": "05:30", "gehen": "11:00"}, {"art": "dst", "kommen": "11:30", "gehen": "15:00"}]})
    tag_mit_rueckgaengig(db, {"datum": "2026-11-26", "art": "", "ho": "4:00", "notiz": "geleert"})
    tag_mit_rueckgaengig(db, {"datum": "2026-11-26", "art": "", "notiz": ""})   # leert den Tag: er liegt im Papierkorb
    konfig.profil_speichern(db, PROFIL, "#1a73e8", konfig.FARBEN[-1])


if __name__ == "__main__":
    unittest.main()
