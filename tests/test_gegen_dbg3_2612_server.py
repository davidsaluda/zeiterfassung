# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Durchgang 3 (26.12.2026), Anmeldedienst und Exporte, unabhängig vom Bauteam geschrieben.
Anmeldedienst: Ablehnen großer Körper ohne Sitzung (401 auf /api/, sonst 413, Dienst danach sauber, nichts zurückgeschrieben), Sitzungen bei Sperren,
Löschen und Zurücksetzen, gleichzeitige Anmeldungen, Abbruch beim Schreiben der Personenliste, doppelte, abgelaufene oder falsche Mail-Links.
Exporte: Monats-CSV, Gesamt-CSV, Kalender, Jahres-PDF und Excel in Grenzfällen (leer, Schaltjahr, Jahreswechsel, Kappzeit, stundenweise Dienstbefreiung,
Formeln und Sonderzeichen in Notizen, viele Einträge an einem Tag, Teilzeitwechsel); Summen gegen den Rechenkern. Nur erfundene Daten, Wegwerf-Dienste."""
import csv
import io
import json
import os
import re
import socket
import time
import unittest
import zipfile
from pathlib import Path
from datetime import date, datetime, timedelta, timezone
from unittest import mock
from xml.etree import ElementTree

from ausgabe import dokument, export, xlsx
from daten import stempel
from daten.db import Abschnitt
from kern import bericht
from tests.test_anmeldedienst import GLEICH, KleinBasis, anmeldedienst, passwort
from tests.test_anmeldedienst_mail import MailBasis
from tests.vorlage import standard_db

GROSS = anmeldedienst.OHNE_SITZUNG_MAX + 4096           # über der Grenze für Körper ohne Sitzung
UEBER_MAX = anmeldedienst.MAX_BODY + 1
MARKE = "ECHO-MARKE-9f3a"                                 # darf in keiner Antwort wieder auftauchen
SOCKET_WARTEN = 10
KAPPZEIT_05_21 = 120 + 210                                  # Minuten, von Hand gerechnet (siehe Test)
ICS_ZEILE_MAX = 75                                        # RFC 5545: Oktette je Zeile


def roh(port: int, kopf: str, koerper: bytes = b"") -> bytes:
    """Rohe Anfrage senden, alles bis zum Schließen lesen (Zeitgrenze, damit ein Hänger als Fehler endet)."""
    with socket.create_connection(("127.0.0.1", port), timeout=SOCKET_WARTEN) as s:
        s.sendall(kopf.encode() + b"\r\n\r\n" + koerper)
        teile = []
        try:
            while (t := s.recv(65536)):
                teile.append(t)
        except (ConnectionResetError, socket.timeout):
            pass
    return b"".join(teile)


def status_von(antwort: bytes) -> int:
    """Statuszahl der ersten Zeile oder 0, wenn keine Antwort kam."""
    m = re.match(rb"HTTP/1\.[01] (\d{3})", antwort)
    return int(m.group(1)) if m else 0


def gross_anfrage(pfad: str, laenge: int, koerper: bytes = b"") -> tuple:
    """(Kopf, Körper) einer JSON-POST-Anfrage ohne Sitzung mit erklärter Länge."""
    return (f"POST {pfad} HTTP/1.1\r\nHost: 127.0.0.1\r\nSec-Fetch-Site: same-origin\r\nContent-Type: application/json\r\n"
            f"Content-Length: {laenge}\r\nConnection: close", koerper)


class GrosseKoerperOhneSitzung(KleinBasis):
    """Durchgang 1 lehnt große Körper ohne Sitzung vor dem Lesen ab: 401 auf /api/, sonst 413; der Dienst bleibt danach sauber."""

    def setUp(self):
        """Dienst mit einer Person."""
        super().setUp()
        self.anmeldedienst_starten("anna")

    def senden(self, pfad, laenge, koerper=b""):
        """Rohe Anfrage -> Antwort."""
        kopf, k = gross_anfrage(pfad, laenge, koerper)
        return roh(self.port, kopf, k)

    def test_api_ohne_sitzung_gibt_401(self):
        """Körper über der Grenze, Weg /api/: 401 wie bei kleinen Anfragen."""
        antwort = self.senden("/api/wiederherstellen", GROSS, b"x" * GROSS)
        self.assertEqual(status_von(antwort), 401, antwort[:200])

    def test_anderer_weg_ohne_sitzung_gibt_413(self):
        """Körper über der Grenze, Weg außerhalb /api/: 413."""
        self.assertEqual(status_von(self.senden("/anmelden", GROSS, b"x" * GROSS)), 413)

    def test_ohne_koerper_gesendet_haengt_nicht(self):
        """Erklärte Länge, aber kein Körper gesendet: die Ablehnung kommt trotzdem (nichts wird gelesen)."""
        self.assertEqual(status_von(self.senden("/api/x", anmeldedienst.OHNE_SITZUNG_MAX + 1)), 401)
        self.assertEqual(status_von(self.senden("/neu", anmeldedienst.OHNE_SITZUNG_MAX + 1)), 413)
        self.assertEqual(status_von(self.senden("/api/x", UEBER_MAX)), 413)          # über MAX_BODY ist es nie gültig: 413 auch auf /api/

    def test_nichts_wird_zurueckgeschrieben(self):
        """Der Inhalt des Körpers steht nicht in der Antwort (kein Echo, keine Pfade)."""
        antwort = self.senden("/api/x", GROSS, (MARKE * (GROSS // len(MARKE) + 1)).encode()[:GROSS])
        self.assertNotIn(MARKE.encode(), antwort)

    def test_dienst_danach_sauber(self):
        """Nach Ablehnungen gehen Anmeldeseite und Anmeldung, und die Sperre für große Körper ist nicht belegt geblieben."""
        for _ in range(anmeldedienst.GROSS_GLEICHZEITIG + 3):
            self.senden("/api/x", GROSS, b"y" * GROSS)
        self.assertEqual(self.anfrage("GET", "/anmelden")[0], 200)
        self.assertIsNotNone(self.anmelden("anna"))
        self.assertTrue(self.pf.gross.acquire(timeout=1))
        self.pf.gross.release()

    def test_gleichzeitig_abgelehnt_blockiert_keine_anmeldung(self):
        """Mehrere große Anfragen zugleich: alle abgelehnt, danach meldet sich die Person an."""
        antworten = self.parallel(6, lambda i: status_von(self.senden("/api/x", GROSS, b"z" * GROSS)))
        self.assertEqual(set(antworten), {401})
        self.assertIsNotNone(self.anmelden("anna"))

    def test_mit_sitzung_gilt_weiter_die_grosse_grenze(self):
        """Mit gültiger Sitzung ist ein Körper über OHNE_SITZUNG_MAX erlaubt (Sync-Dateien); er wird weitergereicht, nicht abgewiesen."""
        wert = self.anmelden("anna")
        status, _, _ = self.anfrage("POST", "/api/x", b"{" + b" " * GROSS + b"}", {**GLEICH, "Content-Type": "application/json"}, wert)
        self.assertNotIn(status, (401, 413))


class SitzungenBeiAenderungen(KleinBasis):
    """Sperren, Löschen, Zurücksetzen und gleichzeitiges Anmelden mit mehreren Sitzungen."""

    def setUp(self):
        """Admin anna, Person ben; Dienst gestartet."""
        super().setUp()
        self.anmeldedienst_starten(("anna", {"admin": True}), "ben")
        self.anna = self.anmelden("anna")

    def post(self, weg, daten, wert=None):
        """POST mit JSON, standardmäßig als Admin -> (Status, Antwort als dict)."""
        status, _, text = self.anfrage("POST", weg, daten, GLEICH, wert or self.anna)
        return status, json.loads(text or b"{}")

    def lebt(self, wert) -> bool:
        """Antwortet der Dienst hinter der Sitzung (nicht 401)?"""
        return self.anfrage("GET", "/anmeldedienst/sitzungen", kopf=GLEICH, sitzung=wert)[0] == 200

    def test_sperren_beendet_alle_sitzungen(self):
        """Gesperrt endet jede Sitzung der Person, Entsperren belebt keine alte, neu anmelden geht."""
        s1, s2 = self.anmelden("ben"), self.anmelden("ben")
        self.assertTrue(self.lebt(s1) and self.lebt(s2))
        self.assertEqual(self.post("/anmeldedienst/admin/sperren", {"id": self.ids["ben"], "gesperrt": True})[0], 200)
        self.assertFalse(self.lebt(s1) or self.lebt(s2))
        self.assertIsNone(self.anmelden("ben"))
        self.post("/anmeldedienst/admin/sperren", {"id": self.ids["ben"], "gesperrt": False})
        self.assertFalse(self.lebt(s1) or self.lebt(s2))
        self.assertIsNotNone(self.anmelden("ben"))

    def test_loeschen_beendet_sitzungen_und_verraet_nichts(self):
        """Gelöschte Person: Sitzungen tot, Anmeldeversuch gleich dem einer unbekannten Person."""
        s1 = self.anmelden("ben")
        self.assertEqual(self.post("/anmeldedienst/admin/loeschen", {"id": self.ids["ben"]})[0], 200)
        self.assertFalse(self.lebt(s1))
        gel = self.anfrage("POST", "/anmelden", {"benutzer": "ben", "passwort": passwort("ben")}, GLEICH)
        unb = self.anfrage("POST", "/anmelden", {"benutzer": "niemand", "passwort": passwort("ben")}, GLEICH)
        self.assertEqual((gel[0], gel[2]), (unb[0], unb[2]))

    def test_zuruecksetzen_beendet_alle_sitzungen(self):
        """Admin setzt das Passwort zurück: alle Sitzungen der Person enden, das alte Passwort gilt nicht mehr."""
        s1, s2 = self.anmelden("ben"), self.anmelden("ben")
        status, antwort = self.post("/anmeldedienst/admin/passwort-zuruecksetzen", {"id": self.ids["ben"]})
        self.assertEqual(status, 200, antwort)
        self.assertFalse(self.lebt(s1) or self.lebt(s2))
        self.assertIsNone(self.anmelden("ben"))

    def test_gesperrter_hat_nach_dem_loeschen_keine_sitzung_mehr_in_der_datei(self):
        """Die Sitzungsdatei trägt nach dem Löschen keine Sitzung der Person mehr (Neustart belebt nichts)."""
        self.anmelden("ben")
        self.post("/anmeldedienst/admin/loeschen", {"id": self.ids["ben"]})
        pfad = os.path.join(os.path.dirname(self.liste), anmeldedienst.SITZUNGEN_DATEI)
        self.assertTrue(os.path.exists(pfad), "Sitzungsdatei fehlt: der Test würde nichts prüfen")
        self.assertNotIn(self.ids["ben"], Path(pfad).read_text(encoding="utf-8"))

    def test_gleichzeitige_anmeldungen(self):
        """Acht Anmeldungen zugleich: alle gelingen mit verschiedenen Sitzungen, die Sitzungsdatei bleibt gültiges JSON."""
        werte = self.parallel(8, lambda i: self.anmelden("ben"))
        self.assertTrue(all(werte), werte)
        self.assertEqual(len(set(werte)), 8)
        self.assertTrue(all(self.lebt(w) for w in werte))
        pfad = os.path.join(os.path.dirname(self.liste), anmeldedienst.SITZUNGEN_DATEI)
        self.assertIsInstance(json.loads(Path(pfad).read_text(encoding="utf-8")), dict)

    def test_gleichzeitig_sperren_und_anmelden(self):
        """Sperre und Anmeldungen laufen durcheinander: danach lebt keine Sitzung der gesperrten Person."""
        def lauf(i):
            """Gerade Nummern melden an, ungerade sperren."""
            return self.anmelden("ben") if i % 2 == 0 else self.post("/anmeldedienst/admin/sperren", {"id": self.ids["ben"], "gesperrt": True})[0]
        ergebnisse = self.parallel(8, lauf)
        self.assertEqual(self.anfrage("POST", "/anmelden", {"benutzer": "ben", "passwort": passwort("ben")}, GLEICH)[0] in (401, 403, 423, 429), True)
        self.assertFalse(any(self.lebt(w) for w in ergebnisse if isinstance(w, str)))


class ListeUndLinks(KleinBasis):
    """Abbruch beim Schreiben der Personenliste und Mail-Links."""

    def test_abbruch_beim_umbenennen_laesst_liste_heil(self):
        """Bricht das Umbenennen ab, bleibt die alte Liste lesbar, kein Rest liegt im Ordner, und der nächste Versuch gelingt."""
        self.anlegen("anna")
        vorher = Path(self.liste).read_text(encoding="utf-8")
        with mock.patch.object(anmeldedienst.anmelde_grund.os, "replace", side_effect=OSError("abgebrochen")):
            with self.assertRaises(OSError):
                self.anlegen("ben")
        self.assertEqual(Path(self.liste).read_text(encoding="utf-8"), vorher)
        self.assertEqual([p["benutzer"] for p in anmeldedienst.personen_lesen(self.liste)], ["anna"])
        self.assertEqual([n for n in os.listdir(os.path.dirname(self.liste)) if n.startswith(".")], [])
        self.anlegen("ben")
        self.assertEqual(len(anmeldedienst.personen_lesen(self.liste)), 2)

    def test_abbruch_beim_schreiben_laesst_liste_heil(self):
        """Bricht das Schreiben der Temp-Datei ab (Datenträger voll), bleibt die Liste unverändert."""
        self.anlegen("anna")
        vorher = Path(self.liste).read_text(encoding="utf-8")
        with mock.patch.object(anmeldedienst.anmelde_grund.json, "dump", side_effect=OSError("voll")):
            with self.assertRaises(OSError):
                anmeldedienst.liste_schreiben(self.liste, {"personen": []})
        self.assertEqual(Path(self.liste).read_text(encoding="utf-8"), vorher)

    def test_zuruecksetzen_link_falsch_oder_doppelt_gibt_gleiche_antwort(self):
        """Unbekannter, leerer und doppelt benutzter Wert: gleiche Fehlerantwort, ohne Echo des Wertes."""
        self.anmeldedienst_starten("anna")
        antworten = []
        for wert in (MARKE, MARKE, "", "a" * 2000):
            status, _, text = self.anfrage("POST", "/" + anmeldedienst.WEG_ZURUECKSETZEN, {"token": wert, "passwort": "Neu-Passwort-12345", "passwort2": "Neu-Passwort-12345"}, GLEICH)
            self.assertNotIn(MARKE.encode(), text)
            self.assertLess(status, 500)
            antworten.append(status)
        self.assertEqual(antworten[0], antworten[1])

    def test_bestaetigen_link_falsch_ohne_echo(self):
        """Falscher Bestätigungs-Link: kein Echo, kein 500."""
        self.anmeldedienst_starten("anna")
        status, _, text = self.anfrage("GET", f"/{anmeldedienst.WEG_BESTAETIGEN}?t={MARKE}", kopf=GLEICH)
        self.assertLess(status, 500)
        self.assertNotIn(MARKE.encode(), text)


class EchteLinks(MailBasis):
    """Echte Links aus der Mail: abgelaufen, doppelt eingelöst, Sitzungen der Person nach dem neuen Passwort."""

    NEU = "Neues-Pw-12345"

    def vergessen_link(self) -> str:
        """anna mit bestätigter Adresse fordert „Passwort vergessen“ an -> Token aus der Mail."""
        self.mit_mail("anna")
        anmeldedienst.mail_setzen(self.liste, self.ids["anna"], "anna@example.org", bestaetigt=True)
        self.formular("/passwort-vergessen", {"benutzer": "anna"})
        return self.link(self.mails()[0])[1]

    def neu_setzen(self, token, wert):
        """Link einlösen -> Status."""
        return self.formular("/" + anmeldedienst.WEG_ZURUECKSETZEN, {"t": token, "passwort": wert, "passwort2": wert})[0]

    def test_gueltiger_link_zweimal_nur_einmal(self):
        """Derselbe echte Link: erste Einlösung gilt, die zweite gibt 400, das erste Passwort bleibt, das zweite gilt nie."""
        token = self.vergessen_link()
        self.assertEqual(self.neu_setzen(token, self.NEU), 200)
        self.assertEqual(self.neu_setzen(token, "Zweites-Pw-12345"), 400)
        self.assertIsNotNone(self.anmelden("anna", self.NEU))
        self.assertIsNone(self.anmelden("anna", "Zweites-Pw-12345"))

    def test_zuruecksetzen_link_laeuft_ab(self):
        """Kurz vor dem Ablauf gilt der Link noch, danach nicht mehr (GET und POST), das alte Passwort bleibt."""
        token = self.vergessen_link()
        jetzt = time.time()
        with mock.patch.object(anmeldedienst.time, "time", return_value=jetzt + anmeldedienst.ZURUECKSETZEN_DAUER - 5):
            self.assertEqual(self.anfrage("GET", f"/{anmeldedienst.WEG_ZURUECKSETZEN}?t={token}")[0], 200)
        with mock.patch.object(anmeldedienst.time, "time", return_value=jetzt + anmeldedienst.ZURUECKSETZEN_DAUER + 5):
            self.assertEqual(self.anfrage("GET", f"/{anmeldedienst.WEG_ZURUECKSETZEN}?t={token}")[0], 400)
            self.assertEqual(self.neu_setzen(token, self.NEU), 400)
        self.assertIsNotNone(self.anmelden("anna"))

    def test_bestaetigen_link_laeuft_nach_24_stunden_ab(self):
        """Link zur Neuregistrierung: nach BESTAETIGEN_DAUER gibt der Knopf 400 und es entsteht keine Person."""
        self.mit_mail("anna")
        pw = passwort("ben")
        self.formular("/neu", {"benutzer": "ben", "mail": "ben@example.org", "passwort": pw, "passwort2": pw})
        token = self.link(self.mails()[0])[1]
        with mock.patch.object(anmeldedienst.time, "time", return_value=time.time() + anmeldedienst.BESTAETIGEN_DAUER + 5):
            self.assertEqual(self.formular("/" + anmeldedienst.WEG_BESTAETIGEN, {"t": token, "passwort": pw})[0], 400)
        self.assertNotIn("ben", [p["benutzer"] for p in anmeldedienst.personen_lesen(self.liste)])

    def test_neues_passwort_per_link_beendet_alle_sitzungen(self):
        """Hat die Person mehrere Sitzungen, enden alle mit dem neuen Passwort; nur die neue Anmeldung lebt."""
        token = self.vergessen_link()
        alt = [self.anmelden("anna"), self.anmelden("anna")]
        self.assertTrue(all(alt))
        self.assertEqual(self.neu_setzen(token, self.NEU), 200)
        self.assertTrue(all(self.pf.sitzung_person(w) is None for w in alt))
        self.assertIsNotNone(self.anmelden("anna", self.NEU))


# ---------------------------------------------------------------- Exporte
ZEIT = re.compile(r"^(\d+):(\d{2})$")
FORMEL_ANFANG = ("=", "+", "-", "@", "\t", "\r")
GEFAEHRLICH = ["=1+1", "+cmd|' /C calc'!A0", "-2+3", "@SUM(1+1)", "\t=1+1", "\r=1+1", "\u202e=1+1", "\u200b=HYPERLINK(\"x\")",
               "a;b;\"c\"\nzweite Zeile", "ß€ä 😀 <&> ]]>", "x" * 5000, "\x00\x0b\x1f=1"]


def minuten(text: str) -> int:
    """„hh:mm“ -> Minuten (leer: 0)."""
    m = ZEIT.match(text or "")
    return int(m.group(1)) * 60 + int(m.group(2)) if m else 0


def csv_zeilen(daten: bytes) -> list:
    """CSV-Bytes (BOM, Semikolon) -> Liste von Zeilen-dicts."""
    text = daten.decode("utf-8")
    assert text.startswith("\ufeff")
    return list(csv.DictReader(io.StringIO(text[1:]), delimiter=";"))


def xlsx_blaetter(daten: bytes) -> dict:
    """Excel-Bytes -> {Blattname: Zeilen (Liste von Texten)}; Titelzeilen stehen davor, die Kopfzeile ist die erste Zeile mit dem Kopftext des Blattes.
    Gibt nur Zeilen ab der Kopfzeile zurück (erste Zeile mit mehr als einer Zelle)."""
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    with zipfile.ZipFile(io.BytesIO(daten)) as z:
        namen = [b.get("name") for b in ElementTree.fromstring(z.read("xl/workbook.xml")).iterfind(".//m:sheet", ns)]
        aus = {}
        for i, name in enumerate(namen, 1):
            zeilen = [["".join(t.text or "" for t in c.iterfind(".//m:t", ns)) or (c.findtext("m:v", "", ns)) for c in r.iterfind("m:c", ns)]
                      for r in ElementTree.fromstring(z.read(f"xl/worksheets/sheet{i}.xml")).iterfind(".//m:row", ns)]
            start = next(k for k, r in enumerate(zeilen) if len(r) > 1)
            aus[name] = zeilen[start:]
    return aus


class ExportBasis(unittest.TestCase):
    """Frische Datenbank mit Standardregeln."""

    def setUp(self):
        """Regeln zurücksetzen, frische Datenbank."""
        self.db = standard_db(self)

    def monat_csv(self, j, m):
        """Monats-CSV wie die Route -> (Zeilen, Monatsdaten)."""
        d = stempel.mit_eintraegen(self.db, bericht.monat(self.db, j, m), "hhmm")
        return csv_zeilen(export.tage_csv_monat(export.monat_zeilen(d))), d


class MonatCsv(ExportBasis):
    """Monats-CSV gegen den Rechenkern."""

    def test_leerer_monat_und_schaltjahr(self):
        """Jeder Tag steht einmal da: Februar 2028 hat 29, Februar 2027 hat 28 Zeilen; Dezember/Januar über den Jahreswechsel je 31."""
        for j, m, n in ((2028, 2, 29), (2027, 2, 28), (2027, 12, 31), (2028, 1, 31), (2100, 2, 28)):
            zeilen, _ = self.monat_csv(j, m)
            self.assertEqual(len(zeilen), n, (j, m))
            self.assertEqual(zeilen[0]["datum"][:7], f"{j}-{m:02d}")

    def test_summen_wie_rechenkern(self):
        """Summe der Spalten HO und Büro (je Tag hh:mm) = HO- und Büro-Minuten des Monats aus bericht.monat."""
        self.db.tag_setzen(date(2027, 3, 1), 300, 120, "", "", kommen=480, gehen=900, pause=30)
        self.db.tag_setzen(date(2027, 3, 2), 0, 480, "", "")
        self.db.tag_setzen(date(2027, 3, 3), 450, 0, "", "")
        zeilen, d = self.monat_csv(2027, 3)
        self.assertEqual(sum(minuten(z["ho"]) for z in zeilen), d["summe"]["ho_min"])
        self.assertEqual(sum(minuten(z["buero"]) for z in zeilen), d["summe"]["dst_min"])

    def test_viele_eintraege_an_einem_tag(self):
        """Mehrere Einträge eines Tages: Summe der Blockzeilen bleibt die Monatssumme, nur die erste Zeile trägt das Datum."""
        for i in range(12):
            stempel.start(self.db, "ho" if i % 2 else "dst", datetime(2027, 3, 4, 6 + i, 0))
            stempel.stop(self.db, datetime(2027, 3, 4, 6 + i, 40))
        zeilen, d = self.monat_csv(2027, 3)
        self.assertEqual(sum(minuten(z["ho"]) for z in zeilen), d["summe"]["ho_min"])
        self.assertEqual(sum(minuten(z["buero"]) for z in zeilen), d["summe"]["dst_min"])
        self.assertEqual(len([z for z in zeilen if z["datum"] == "2027-03-04"]), 1)
        self.assertGreaterEqual(len(zeilen), 31 + 11)                           # zwölf Blockzeilen für den einen Tag

    def test_kappzeit_dienstbefreiung_und_krank_im_dienst_wie_rechenkern(self):
        """Je Tag stimmen kappzeit, ho, buero, aufgefuellt und dienstbefreiung der CSV mit bericht.monat überein; Kappzeit 05:00 bis 21:00
        sind 330 Minuten (je eine Stunde vor 06:00 und nach 20:00, dazu 3:30 über der Tagesgrenze: 14:00 in der Regelarbeitszeit minus 0:30 Pause = 13:30), Krank im Dienst füllt bis zum Tagessoll auf."""
        stempel.start(self.db, "dst", datetime(2027, 3, 8, 5, 0))
        stempel.stop(self.db, datetime(2027, 3, 8, 21, 0))
        self.db.tag_setzen(date(2027, 3, 9), 0, 240, "", "", kommen=480, gehen=720, pause=0, befreit=120)
        self.db.tag_setzen(date(2027, 3, 10), 0, 240, "krank_dienst", "", kommen=480, gehen=720, pause=0)
        zeilen, d = self.monat_csv(2027, 3)
        self.assertTrue(all(len(z) == len(zeilen[0]) for z in zeilen))
        self.assertEqual(len(zeilen), len(d["tage"]))
        for z, t in zip(zeilen, d["tage"]):
            self.assertEqual((z["kappzeit"], z["ho"], z["buero"], z["aufgefuellt"]), (t.get("kappzeit", ""), t["ho"], t["dst"], t["aufgefuellt"]), z["datum"])
            self.assertEqual(z.get("dienstbefreiung", ""), t["befreit"], z["datum"])
        self.assertEqual(minuten(zeilen[7]["kappzeit"]), KAPPZEIT_05_21)
        self.assertEqual(minuten(zeilen[8]["dienstbefreiung"]), 120)
        self.assertGreater(minuten(zeilen[9]["aufgefuellt"]), 0)
        self.assertEqual(sum(minuten(z["aufgefuellt"]) for z in zeilen), d["summe"]["aufgefuellt_min"])
        self.assertEqual(sum(minuten(z["dienstbefreiung"]) for z in zeilen), d["summe"]["befreit_min"])

    def test_teilzeitwechsel_im_monat(self):
        """Teilzeit ab dem 15.: Soll-Spalte vor und nach dem Wechsel wie im Rechenkern."""
        self.db.abschnitt_speichern(Abschnitt(date(2027, 3, 15), date(2027, 12, 31), 20, "teilzeit", "Mo,Di,Mi,Do,Fr"))
        zeilen, d = self.monat_csv(2027, 3)
        for z, t in zip(zeilen, d["tage"]):
            self.assertEqual(z["soll"], t["soll_zeit"], z["datum"])

    def test_formeln_und_sonderzeichen_in_notizen(self):
        """Keine Zelle beginnt mit Formelzeichen, jede Notiz bleibt eine CSV-Zeile je Tag (Anführungszeichen, Semikolon, Zeilenumbruch)."""
        tag0 = date(2027, 3, 1)
        for i, n in enumerate(GEFAEHRLICH):
            self.db.tag_setzen(tag0 + timedelta(days=i), 0, 60, "", n)
        zeilen, _ = self.monat_csv(2027, 3)
        self.assertEqual(len(zeilen), 31)
        for z in zeilen:
            for feld, wert in z.items():
                self.assertFalse((wert or "").startswith(FORMEL_ANFANG), (feld, wert[:20]))
                self.assertNotRegex(wert or "", "[\x00-\x08\x0b-\x1f\u202a-\u202e]")


class GesamtCsvUndKalender(ExportBasis):
    """Alle Tage als CSV und der Kalender."""

    def test_gesamt_csv_formeln_und_summe(self):
        """Gesamt-CSV: keine Formelzellen, Minutenspalten summieren sich wie die Datenbank."""
        for i, n in enumerate(GEFAEHRLICH):
            self.db.tag_setzen(date(2028, 2, 20) + timedelta(days=i), 60 + i, 30, "", n)
        zeilen = csv_zeilen(export.tage_csv(export.alle_tage(self.db)))
        self.assertEqual(len(zeilen), len(GEFAEHRLICH))
        self.assertEqual(sum(int(z["ho_minuten"]) for z in zeilen), sum(60 + i for i in range(len(GEFAEHRLICH))))
        for z in zeilen:
            self.assertFalse(z["notiz"].startswith(FORMEL_ANFANG), z["notiz"][:20])

    def test_gesamt_csv_leer(self):
        """Ohne Tage nur die Kopfzeile."""
        self.assertEqual(csv_zeilen(export.tage_csv(export.alle_tage(self.db))), [])

    def test_kalender_jahreswechsel_und_schaltjahr(self):
        """Urlaub 28.12.2027 bis 04.01.2028 (frei: Wochenende, Feiertage) wird ein Termin, der 29.02.2028 hat gültiges Ende, Datei in Weltzeit."""
        for t in (date(2027, 12, 28), date(2027, 12, 29), date(2027, 12, 30), date(2027, 12, 31), date(2028, 1, 3), date(2028, 1, 4)):
            self.db.tag_setzen(t, 0, 0, "urlaub", "geheime Notiz")
        self.db.tag_setzen(date(2028, 2, 29), 0, 0, "krank", "")
        jetzt = datetime(2027, 12, 31, 23, 59, 59, tzinfo=timezone(timedelta(hours=-5)))
        text = export.kalender_ics(self.db.tage_alle(), lambda d: d.weekday() >= 5 or d == date(2028, 1, 1), jetzt).decode()
        self.assertNotIn("geheime", text)
        self.assertIn("DTSTAMP:20280101T045959Z", text)
        self.assertIn("DTSTART;VALUE=DATE:20271228", text)
        self.assertIn("DTEND;VALUE=DATE:20280105", text)
        self.assertIn("DTSTART;VALUE=DATE:20280229", text)
        self.assertIn("DTEND;VALUE=DATE:20280301", text)
        self.assertEqual(text.count("BEGIN:VEVENT"), text.count("END:VEVENT"))
        self.assertTrue(all(len(z.encode()) <= ICS_ZEILE_MAX for z in text.split("\r\n")))

    def test_kalender_ohne_termine(self):
        """Ohne Abwesenheit: gültiger leerer Kalender."""
        text = export.kalender_ics(self.db.tage_alle(), lambda d: False).decode()
        self.assertTrue(text.startswith("BEGIN:VCALENDAR") and text.rstrip().endswith("END:VCALENDAR"))
        self.assertNotIn("VEVENT", text)


class PdfUndExcel(ExportBasis):
    """Jahres-PDF, Monatsdokument als PDF und Excel mit Grenzfällen."""

    def fuellen(self):
        """Tage mit Sonderzeichen, Kappzeit, Dienstbefreiung, Schalttag."""
        self.db.tag_setzen(date(2028, 2, 29), 0, 480, "", "(Klammer) \\ Schrägstrich )) ((", kommen=480, gehen=1000, pause=30)
        self.db.tag_setzen(date(2028, 3, 1), 0, 960, "", GEFAEHRLICH[10], kommen=300, gehen=1260)
        self.db.tag_setzen(date(2028, 3, 2), 0, 240, "", "ß€ 😀 <&>", kommen=480, gehen=720, befreit=120)
        self.db.tag_setzen(date(2028, 3, 3), 0, 0, "urlaub", "=1+1")

    def test_jahr_pdf_leer_und_gefuellt(self):
        """Jahres-PDF eines leeren und eines gefüllten Schaltjahres, eines Jahres ohne Daten und des Jahres 1970 und 2200."""
        for j in (2028, 1970, 2200):
            self.assertTrue(dokument.jahr_pdf(self.db, j, heute=date(2028, 12, 31)).startswith(b"%PDF"), j)
        self.fuellen()
        for zf in ("hhmm", "dezimal"):
            pdf = dokument.jahr_pdf(self.db, 2028, zf, date(2028, 12, 31))
            self.assertTrue(pdf.startswith(b"%PDF") and pdf.rstrip().endswith(b"%%EOF"))

    def test_jahr_summen_wie_rechenkern(self):
        """Die Blöcke, aus denen das Jahres-PDF entsteht: Kennzahlen und Summenzeile = Minuten aus bericht.jahr, die Monate summieren sich dazu."""
        self.fuellen()
        g = bericht.jahr(self.db, 2028)["gesamt"]
        kennzahl, monate = dokument.jahr_dokument(self.db, 2028, "hhmm", date(2028, 12, 31))[2:4]
        werte = dict(kennzahl[2])
        self.assertEqual((minuten(werte["HO-Stunden"]), minuten(werte["Büro-Stunden"]), minuten(werte["Ist-Zeit"])), (g["ho_min"], g["dst_min"], g["ist_soll_min"]))
        kopf, summe = monate[1], monate[2][-1]
        self.assertEqual(summe[0], "Summe")
        self.assertEqual((minuten(summe[kopf.index("HO")]), minuten(summe[kopf.index("Büro")])), (g["ho_min"], g["dst_min"]))
        for spalte in ("Ist", "HO", "Büro"):
            self.assertEqual(sum(minuten(z[kopf.index(spalte)]) for z in monate[2][:-1]), minuten(summe[kopf.index(spalte)]), spalte)

    def test_monat_pdf_und_excel_mit_daten(self):
        """Monat als PDF und als Excel: gültiges XML, Summen der Kennzahlen = bericht.monat, Notizen nur als Text (nie Formel), Sonderzeichen unversehrt."""
        from ausgabe import pdf
        self.fuellen()
        for j, m in ((2028, 2), (2028, 3), (2027, 12), (2028, 1)):
            self.assertTrue(pdf.aus_bloecken(dokument.monat_dokument(self.db, j, m)).startswith(b"%PDF"), (j, m))
        blaetter = xlsx_blaetter(dokument.monat_xlsx(self.db, 2028, 3))
        s = bericht.monat(self.db, 2028, 3)["summe"]
        kennzahlen = dict(z for z in blaetter["Monat"] if len(z) == 2)
        self.assertEqual((minuten(kennzahlen["HO-Stunden"]), minuten(kennzahlen["Büro-Stunden"])), (s["ho_min"], s["dst_min"]))
        tage = blaetter["Tage"]
        self.assertEqual(sum(minuten(z[1]) for z in tage[1:]), s["ho_min"])
        self.assertEqual(sum(minuten(z[2]) for z in tage[1:]), s["dst_min"])
        hinweise = " ".join(z[-1] for z in tage[1:])
        self.assertIn("ß€ 😀 <&>", hinweise)
        self.assertIn("=1+1", hinweise)
        mit_formel = zipfile.ZipFile(io.BytesIO(dokument.monat_xlsx(self.db, 2028, 3))).read("xl/worksheets/sheet2.xml").decode()
        self.assertNotIn("<f>", mit_formel)

    def test_zelle_nie_als_formel(self):
        """Eine Zelle mit Formelzeichen, Steuer- und Bidi-Zeichen wird Inline-Text und gültiges XML."""
        zelle = xlsx._zelle(1, 0, "=1+1\x00\u202e", 0)
        ElementTree.fromstring(f'<x xmlns="http://x">{zelle}</x>')
        self.assertIn('t="inlineStr"', zelle)
        self.assertNotIn("<f>", zelle)

    def test_steuer_dokument_und_excel_summen(self):
        """Steuer-Übersicht (PDF-Blöcke und Excel): Stunden, Krank im Dienst und Dienstbefreiung wie bericht.steuer, Excel = PDF-Zeilen."""
        self.fuellen()
        self.db.tag_setzen(date(2028, 3, 6), 0, 240, "krank_dienst", "", kommen=480, gehen=720)
        s = bericht.steuer(self.db, 2028)
        zeilen = dict(dokument.steuer_dokument(s)[2][2])
        self.assertEqual((minuten(zeilen["HO-Stunden"]), minuten(zeilen["Büro-Stunden"])), (minuten(s["ho_stunden"]), minuten(s["dst_stunden"])))
        self.assertEqual(minuten(zeilen["HO-Stunden"]) + minuten(zeilen["Büro-Stunden"]), bericht.jahr(self.db, 2028)["gesamt"]["ho_min"] + bericht.jahr(self.db, 2028)["gesamt"]["dst_min"])
        self.assertEqual(sum(1 for k in zeilen if k.startswith("Krank im Dienst")), 1)
        self.assertEqual(int(next(w for k, w in zeilen.items() if k.startswith("Krank im Dienst"))), s["krank_dienst"])
        mappe = xlsx_blaetter(dokument.steuer_xlsx(s))["Übersicht"]
        self.assertEqual({z[0]: z[1] for z in mappe[1:] if len(z) == 2}, zeilen)

    def test_monatsnachweis_leerer_monat_und_umstellung(self):
        """Nachweis eines leeren Monats und der Umstellungsmonate (Oktober, März 2027) liefert Daten für alle Tage."""
        for j, m, n in ((2027, 10, 31), (2027, 3, 31), (2028, 2, 29)):
            self.assertEqual(len(dokument.nachweis_daten(self.db, j, m)["tage"]), n, (j, m))


if __name__ == "__main__":
    unittest.main()
