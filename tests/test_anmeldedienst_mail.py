# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""E-Mails aus dem Anmeldedienst (N15, Entscheidung des Entwicklers 12.12.2026): SMTP-Einrichtung in der Verwaltung (N15c), Versand nur verschlüsselt,
Bestätigung der Adresse beim Neu anlegen, „Passwort vergessen“ und Ändern der Adresse. Versendet wird nur an eine Attrappe auf 127.0.0.1;
Adressen nur unter example.org."""
import base64
import email
import email.policy
import io
import os
import re
import smtplib
import socketserver
import ssl
import threading
import time
import unittest
import urllib.parse
from contextlib import redirect_stdout
from unittest import mock

from tests.test_anmeldedienst import FORMULAR, GLEICH, KleinBasis, anmeldedienst, passwort
from tests.vorlage import SERVER_TAKT

GEHEIM = "smtp-geheimnis-123"                                  # Passwort der SMTP-Attrappe: darf nirgends auftauchen
BASIS = "https://zeit.example.org"
LINK = re.compile(r"https://zeit\.example\.org/(bestaetigen|zuruecksetzen)\?t=([A-Za-z0-9_-]{43})")


class SmtpAttrappe:
    """Kleiner SMTP-Server auf 127.0.0.1 (nur Standardbibliothek): merkt Befehle und Nachrichten; starttls=False bietet kein STARTTLS an."""

    def __init__(self):
        """Startet den Server auf einem freien Anschluss in einem Hintergrund-Thread."""
        self.befehle, self.nachrichten = [], []
        attrappe = self

        class Bearbeiter(socketserver.StreamRequestHandler):
            """Ein SMTP-Gespräch: EHLO, AUTH PLAIN, MAIL, RCPT, DATA, QUIT."""

            def senden(self, zeile):
                """Eine Antwortzeile."""
                self.wfile.write(zeile.encode() + b"\r\n")

            def handle(self):
                """Antwortet Zeile für Zeile, bis QUIT oder Ende; ein Abbruch der Gegenseite (TLS-Versuch) ist kein Fehler."""
                try:
                    self.gespraech()
                except ConnectionError:
                    pass

            def gespraech(self):
                """Das eigentliche Gespräch."""
                self.senden("220 attrappe.example.org ESMTP")
                while zeile := self.rfile.readline():
                    befehl = zeile.decode(errors="replace").strip()
                    attrappe.befehle.append(befehl)
                    wort = befehl.split(" ")[0].upper()
                    if wort == "EHLO":
                        self.senden("250-attrappe.example.org")
                        self.senden("250 AUTH PLAIN")
                    elif wort == "AUTH":
                        self.senden("235 ok")
                    elif wort == "DATA":
                        self.senden("354 los")
                        teile = []
                        while (z := self.rfile.readline()) not in (b".\r\n", b""):
                            teile.append(z[1:] if z.startswith(b"..") else z)
                        attrappe.nachrichten.append(email.message_from_bytes(b"".join(teile), policy=email.policy.default))
                        self.senden("250 angenommen")
                    elif wort == "QUIT":
                        self.senden("221 tschuess")
                        return
                    elif wort == "STARTTLS":
                        self.senden("502 nicht hier")
                    else:
                        self.senden("250 ok")

        self.server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Bearbeiter)
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()

    def beenden(self):
        """Stoppt den Server."""
        self.server.shutdown()
        self.server.server_close()

    def klartext(self, _einst):
        """Ersatz für anmeldedienst._smtp_oeffnen im Test: Verbindung ohne TLS zur Attrappe (die echte Naht verlangt TLS)."""
        return smtplib.SMTP("127.0.0.1", self.port, timeout=5)


def einstellungen(port: int = 25, art: str = "starttls", benutzer: str = "absender@example.org") -> dict:
    """SMTP-Einstellungen wie aus smtp_laden (für mail_senden)."""
    return {"host": "127.0.0.1", "port": port, "art": art, "benutzer": benutzer, "passwort": GEHEIM, "absender": "absender@example.org", "basis": BASIS}


def eingabe(port: int = 25, art: str = "starttls", **mehr) -> dict:
    """Eingabe der Verwaltung („E-Mail-Versand einrichten“) wie POST /anmeldedienst/admin/smtp, einzelne Felder überschrieben. Der Host wird nie
    aufgelöst: Wo versendet wird, ersetzt der Test _smtp_oeffnen (MailBasis)."""
    return {"host": "smtp.example.org", "port": port, "verschluesselung": art, "benutzer": "absender@example.org", "absender": "absender@example.org",
            "basis": BASIS, "passwort": GEHEIM, **mehr}


def dateitext(pfad: str) -> str:
    """Inhalt einer Datei als Text."""
    with open(pfad, encoding="utf-8") as f:
        return f.read()


class EinrichtungTest(unittest.TestCase):
    """N15c: Einrichtung in einer eigenen Datei im Datenordner (smtp.json), Passwort AES-256-GCM verschlüsselt mit einem Schlüssel in eigener Datei;
    keine Einrichtung über die Umgebung."""

    def setUp(self):
        """Leerer Datenordner."""
        self.daten = self.enterContext(_tmp())
        self.datei = os.path.join(self.daten, anmeldedienst.SMTP_DATEI)
        self.schluessel = os.path.join(self.daten, anmeldedienst.SMTP_SCHLUESSEL_DATEI)

    def gespeichert(self) -> dict:
        """Der Inhalt von smtp.json."""
        return anmeldedienst.json.loads(dateitext(self.datei))

    def test_speichern_und_laden(self):
        """Gespeicherte Angaben kommen geprüft und mit entschlüsseltem Passwort zurück (Form wie einstellungen())."""
        anmeldedienst.smtp_speichern(self.daten, eingabe(465, "ssl", basis=BASIS + "/"))
        self.assertEqual(anmeldedienst.smtp_laden(self.daten), ({**einstellungen(465, "ssl"), "host": "smtp.example.org"}, ""))

    def test_ohne_datei_kein_versand(self):
        """Ohne Datei: kein Versand und kein Fehler (alles wie vorher)."""
        self.assertEqual(anmeldedienst.smtp_laden(self.daten), (None, ""))

    def test_umgebung_wirkt_nicht(self):
        """Die alten Umgebungsangaben richten nichts mehr ein (Entscheidung des Entwicklers 13.12.2026: nur über die Verwaltung)."""
        with mock.patch.dict(os.environ, {"ANMELDEDIENST_SMTP_HOST": "smtp.example.org", "ANMELDEDIENST_SMTP_PASSWORT": GEHEIM,
                                          "ANMELDEDIENST_BASIS_URL": BASIS, "ANMELDEDIENST_SMTP_BENUTZER": "post@example.org"}):
            self.assertEqual(anmeldedienst.smtp_laden(self.daten), (None, ""))
        self.assertFalse(hasattr(anmeldedienst, "mail_einstellungen"))

    def test_passwort_nie_im_klartext(self):
        """smtp.json enthält das Passwort weder roh noch als base64 oder hex, und nicht den Schlüssel; der Schlüssel liegt in eigener Datei."""
        anmeldedienst.smtp_speichern(self.daten, eingabe())
        text = dateitext(self.datei)
        for form in (GEHEIM, base64.b64encode(GEHEIM.encode()).decode(), GEHEIM.encode().hex()):
            self.assertNotIn(form, text)
        self.assertNotIn(dateitext(self.schluessel).strip(), text)
        self.assertEqual(set(self.gespeichert()["passwort"]), {"einmal", "geheim"})

    def test_rechte_nur_besitzer(self):
        """smtp.json und Schlüssel bekommen 0o600 (unter Windows wirkt chmod nicht: dort zählt der Aufruf)."""
        aufrufe = []
        echt = os.chmod
        with mock.patch.object(anmeldedienst.os, "chmod", lambda p, m, *a, **k: (aufrufe.append((os.path.abspath(p), m)), echt(p, m))):
            anmeldedienst.smtp_speichern(self.daten, eingabe())
        self.assertIn((os.path.abspath(self.datei), 0o600), aufrufe)
        self.assertIn((os.path.abspath(self.schluessel), 0o600), aufrufe)
        if os.name == "posix":
            for pfad in (self.datei, self.schluessel):
                self.assertEqual(os.stat(pfad).st_mode & 0o777, 0o600, pfad)

    def test_neues_passwort_neue_nonce(self):
        """Jedes Speichern eines Passworts nimmt einen neuen Einmalwert, auch bei gleichem Passwort."""
        anmeldedienst.smtp_speichern(self.daten, eingabe())
        vorher = self.gespeichert()["passwort"]
        anmeldedienst.smtp_speichern(self.daten, eingabe())
        nachher = self.gespeichert()["passwort"]
        self.assertNotEqual(vorher["einmal"], nachher["einmal"])
        self.assertNotEqual(vorher["geheim"], nachher["geheim"])

    def test_leeres_feld_behaelt_passwort(self):
        """Passwort leer: das alte bleibt (anderer Absender ändert daran nichts)."""
        anmeldedienst.smtp_speichern(self.daten, eingabe())
        anmeldedienst.smtp_speichern(self.daten, eingabe(passwort="", absender="neu@example.org"))
        einst, _ = anmeldedienst.smtp_laden(self.daten)
        self.assertEqual((einst["passwort"], einst["absender"]), (GEHEIM, "neu@example.org"))

    def test_neuer_server_braucht_neues_passwort(self):
        """Server, Port, Verschlüsselung oder Benutzer geändert und Passwort leer: abgelehnt (sonst ginge das Passwort an einen fremden Server)."""
        anmeldedienst.smtp_speichern(self.daten, eingabe())
        for anders in ({"host": "smtp2.example.org"}, {"port": 2525}, {"verschluesselung": "ssl"}, {"benutzer": "wer@example.org"}):
            with self.subTest(anders=anders), self.assertRaises(anmeldedienst.Ungueltig) as fehler:
                anmeldedienst.smtp_speichern(self.daten, eingabe(passwort="", **anders))
            self.assertEqual(str(fehler.exception), anmeldedienst.TEXT_SMTP_PASSWORT_NEU)
        self.assertEqual(anmeldedienst.smtp_laden(self.daten)[0]["host"], "smtp.example.org")
        anmeldedienst.smtp_speichern(self.daten, eingabe(host="smtp2.example.org", passwort="anderes-geheimnis"))
        self.assertEqual(anmeldedienst.smtp_laden(self.daten)[0]["passwort"], "anderes-geheimnis")

    def test_eingabe_geprueft(self):
        """Host mit Schema, Pfad oder Zeilenumbruch, Port 0 oder 70000 (oder kein int), unbekannte Verschlüsselung, Basis ohne https oder mit Pfad,
        Abfrage oder Benutzer, Zeilenumbruch in Benutzer, Absender oder Passwort, zu lang: abgelehnt, nichts gespeichert."""
        for falsch in ({"host": "https://smtp.example.org"}, {"host": "smtp.example.org/x"}, {"host": "smtp.example.org\r\nRCPT TO:<x@example.org>"},
                       {"host": ""}, {"port": 0}, {"port": 70000}, {"port": "465"}, {"port": True}, {"verschluesselung": "keine"},
                       {"basis": "http://zeit.example.org"}, {"basis": "https://zeit.example.org/pfad"}, {"basis": "https://zeit.example.org/?x=1"},
                       {"basis": "https://wer@example.org"}, {"basis": ""}, {"benutzer": "post@example.org\r\nRCPT"},
                       {"benutzer": "x" * 301}, {"absender": "zeit@example.org\r\nBcc: x@example.org"}, {"benutzer": "post", "absender": ""},
                       {"passwort": "geheim\r\nQUIT"}, {"passwort": "x" * 1000}, {"passwort": 5}):
            with self.subTest(falsch=falsch), self.assertRaises(anmeldedienst.Ungueltig):
                anmeldedienst.smtp_speichern(self.daten, eingabe(**falsch))
        self.assertFalse(os.path.exists(self.datei))
        with self.assertRaises(anmeldedienst.Ungueltig):
            anmeldedienst.smtp_speichern(self.daten, ["kein", "dict"])

    def test_absender_vorgabe_benutzer(self):
        """Ohne Absender gilt der Benutzer, wenn er eine Adresse ist."""
        anmeldedienst.smtp_speichern(self.daten, eingabe(absender="", benutzer="post@example.org"))
        self.assertEqual(anmeldedienst.smtp_laden(self.daten)[0]["absender"], "post@example.org")

    def test_passwort_entfernen(self):
        """Passwort entfernen: die übrigen Angaben bleiben, Anzeige „Passwort gesetzt: nein“."""
        anmeldedienst.smtp_speichern(self.daten, eingabe())
        anmeldedienst.smtp_passwort_entfernen(self.daten)
        self.assertNotIn("passwort", self.gespeichert())
        einst, fehler = anmeldedienst.smtp_laden(self.daten)
        self.assertEqual((einst["passwort"], einst["host"], fehler), ("", "smtp.example.org", ""))
        self.assertFalse(anmeldedienst.smtp_anzeige(self.daten)["passwort_gesetzt"])

    def test_ausschalten(self):
        """Ausschalten löscht Einrichtung und Schlüssel: danach wie ohne SMTP."""
        anmeldedienst.smtp_speichern(self.daten, eingabe())
        anmeldedienst.smtp_ausschalten(self.daten)
        self.assertFalse(os.path.exists(self.datei) or os.path.exists(self.schluessel))
        self.assertEqual(anmeldedienst.smtp_laden(self.daten), (None, ""))
        anmeldedienst.smtp_ausschalten(self.daten)                  # zweimal schadet nicht

    def test_kaputte_datei_wie_ohne_smtp(self):
        """Kaputtes JSON oder ungültige Angaben in smtp.json: kein Versand, Fehlertext für die Verwaltung."""
        for roh in ("{kaputt", "[]", '{"host": "https://x", "port": 1}'):
            with self.subTest(roh=roh):
                with open(self.datei, "w", encoding="utf-8") as f:
                    f.write(roh)
                self.assertEqual(anmeldedienst.smtp_laden(self.daten), (None, anmeldedienst.TEXT_SMTP_DATEI_KAPUTT))

    def test_falscher_oder_fehlender_schluessel(self):
        """Passt der Schlüssel nicht (oder fehlt er, oder das Chiffrat ist verändert): kein Versand, „Passwort neu eintragen“; Neu eintragen heilt."""
        anmeldedienst.smtp_speichern(self.daten, eingabe())
        with open(self.schluessel, "w", encoding="utf-8") as f:
            f.write(anmeldedienst.secrets.token_bytes(32).hex())
        self.assertEqual(anmeldedienst.smtp_laden(self.daten), (None, anmeldedienst.TEXT_SMTP_PASSWORT_KAPUTT))
        self.assertEqual(anmeldedienst.smtp_anzeige(self.daten)["fehler"], anmeldedienst.TEXT_SMTP_PASSWORT_KAPUTT)
        os.remove(self.schluessel)
        self.assertEqual(anmeldedienst.smtp_laden(self.daten), (None, anmeldedienst.TEXT_SMTP_PASSWORT_KAPUTT))
        anmeldedienst.smtp_speichern(self.daten, eingabe())
        self.assertEqual(anmeldedienst.smtp_laden(self.daten)[0]["passwort"], GEHEIM)
        daten = self.gespeichert()
        daten["host"] = "smtp2.example.org"                          # Server in der Datei getauscht: das Passwort gilt nur für den alten
        anmeldedienst.liste_schreiben(self.datei, daten)
        self.assertEqual(anmeldedienst.smtp_laden(self.daten), (None, anmeldedienst.TEXT_SMTP_PASSWORT_KAPUTT))

    def test_kaputter_schluessel_heilt_mit_neuem_passwort(self):
        """N6: Ist die Schlüsseldatei kaputt (leer, kein Hex, falsche Länge), erzeugt ein neu gespeichertes Passwort einen neuen Schlüssel;
        ohne neues Passwort bleibt sie, wie sie ist (Versand aus mit „Passwort neu eintragen“)."""
        for kaputt in ("", "zz", "abcd"):
            with self.subTest(kaputt=kaputt):
                with open(self.schluessel, "w", encoding="utf-8") as f:
                    f.write(kaputt)
                anmeldedienst.smtp_speichern(self.daten, eingabe())
                self.assertEqual(anmeldedienst.smtp_laden(self.daten)[0]["passwort"], GEHEIM)
        with open(self.schluessel, "w", encoding="utf-8") as f:
            f.write("abcd")
        with self.assertRaises(anmeldedienst.Ungueltig):
            anmeldedienst._smtp_schluessel(self.daten, anlegen=False)
        self.assertEqual(dateitext(self.schluessel), "abcd")

    def test_schluessel_atomar_angelegt(self):
        """N6: Scheitert das Anlegen mittendrin (hier fsync), liegt weder ein halber Schlüssel noch eine Temp-Datei im Datenordner."""
        with mock.patch.object(anmeldedienst.os, "fsync", side_effect=OSError("voll")), self.assertRaises(OSError):
            anmeldedienst.smtp_speichern(self.daten, eingabe())
        self.assertEqual(os.listdir(self.daten), [])
        anmeldedienst.smtp_speichern(self.daten, eingabe())
        self.assertEqual(anmeldedienst.smtp_laden(self.daten)[0]["passwort"], GEHEIM)

    def test_gesperrtes_ziel_in_der_datei(self):
        """N8: Eine von Hand geänderte smtp.json mit fremdem Port oder Loopback gilt als kaputt (kein Versand), wie andere ungültige Angaben."""
        anmeldedienst.smtp_speichern(self.daten, eingabe())
        for anders in ({"port": 8080}, {"host": "127.0.0.1"}, {"host": "localhost"}):
            with self.subTest(anders=anders):
                anmeldedienst.liste_schreiben(self.datei, {**self.gespeichert(), **anders})
                self.assertEqual(anmeldedienst.smtp_laden(self.daten), (None, anmeldedienst.TEXT_SMTP_DATEI_KAPUTT))

    def test_anzeige_ohne_passwort(self):
        """Die Anzeige für die Verwaltung nennt nur die Angaben und „Passwort gesetzt“, nie Passwort, Einmalwert oder Chiffrat."""
        self.assertEqual(anmeldedienst.smtp_anzeige(self.daten), {"eingerichtet": False, "host": "", "port": 0, "verschluesselung": "", "benutzer": "",
                                                                 "absender": "", "basis": "", "passwort_gesetzt": False, "fehler": ""})
        anmeldedienst.smtp_speichern(self.daten, eingabe())
        anzeige = anmeldedienst.smtp_anzeige(self.daten)
        self.assertEqual(anzeige, {"eingerichtet": True, "host": "smtp.example.org", "port": 25, "verschluesselung": "starttls", "benutzer": "absender@example.org",
                                   "absender": "absender@example.org", "basis": BASIS, "passwort_gesetzt": True, "fehler": ""})
        self.assertNotIn(self.gespeichert()["passwort"]["geheim"], anmeldedienst.json.dumps(anzeige))


class VersandTest(unittest.TestCase):
    """Versand nur über TLS mit Zertifikatsprüfung; Text-Mail ohne HTML; keine Kopfzeilen aus Eingaben."""

    def setUp(self):
        """Attrappe starten; sie lauscht auf 127.0.0.1, das N8 sonst sperrt (geprüft in SmtpZielTest)."""
        self.attrappe = SmtpAttrappe()
        self.addCleanup(self.attrappe.beenden)
        self.enterContext(mock.patch.object(anmeldedienst.anmelde_mail, "_smtp_ip_erlaubt", lambda _ip: True))

    def test_starttls_ohne_angebot_sendet_nichts(self):
        """Bietet der Server kein STARTTLS an, geht weder Passwort noch Mail im Klartext hinaus; das Protokoll nennt nur die Fehlerart."""
        ausgabe = io.StringIO()
        with redirect_stdout(ausgabe):
            ok = anmeldedienst.mail_senden(einstellungen(self.attrappe.port), "ziel@example.org", "Betreff", "Text")
        self.assertFalse(ok)
        self.assertEqual(self.attrappe.nachrichten, [])
        self.assertFalse(any(b.upper().startswith(("AUTH", "MAIL")) for b in self.attrappe.befehle), self.attrappe.befehle)
        self.assertNotIn(GEHEIM, ausgabe.getvalue())

    def test_ssl_gegen_klartext_sendet_nichts(self):
        """SMTPS gegen einen Server ohne TLS: kein Versand."""
        with redirect_stdout(io.StringIO()):
            self.assertFalse(anmeldedienst.mail_senden(einstellungen(self.attrappe.port, "ssl"), "ziel@example.org", "Betreff", "Text"))
        self.assertEqual(self.attrappe.nachrichten, [])

    def test_ehlo_ohne_eigenen_hostnamen(self):
        """N3: EHLO nennt nur „localhost“ (kein interner Rechnername, keine IP, keine Namensauflösung außerhalb des Zeitlimits), bei beiden Arten."""
        with redirect_stdout(io.StringIO()):
            anmeldedienst.mail_senden(einstellungen(self.attrappe.port), "ziel@example.org", "Betreff", "Text")
        self.assertEqual(self.attrappe.befehle[0].lower(), "ehlo localhost")
        with mock.patch.object(anmeldedienst.anmelde_mail.smtplib, "SMTP_SSL", side_effect=OSError) as ssl_smtp, redirect_stdout(io.StringIO()):
            anmeldedienst.mail_senden(einstellungen(self.attrappe.port, "ssl"), "ziel@example.org", "Betreff", "Text")
        self.assertEqual(ssl_smtp.call_args.kwargs.get("local_hostname"), "localhost")

    def test_tls_kontext_prueft_zertifikat(self):
        """Beide Arten nutzen ssl.create_default_context() unverändert: Zertifikat und Hostname werden geprüft."""
        kontexte = []

        def merken():
            """Wie ssl.create_default_context, merkt den Kontext."""
            kontexte.append(echt())
            return kontexte[-1]
        echt = ssl.create_default_context
        with mock.patch.object(anmeldedienst.anmelde_mail.ssl, "create_default_context", merken), redirect_stdout(io.StringIO()):
            for art in ("ssl", "starttls"):
                anmeldedienst.mail_senden(einstellungen(self.attrappe.port, art), "ziel@example.org", "Betreff", "Text")
        self.assertEqual(len(kontexte), 2)
        for k in kontexte:
            self.assertTrue(k.check_hostname)
            self.assertEqual(k.verify_mode, ssl.CERT_REQUIRED)

    def test_text_mail_mit_anmeldung(self):
        """Über die Naht im Klartext zur Attrappe: Anmeldung beim Server, eine Text-Mail (kein HTML) an genau die Adresse."""
        with mock.patch.object(anmeldedienst.anmelde_mail, "_smtp_oeffnen", self.attrappe.klartext):
            self.assertTrue(anmeldedienst.mail_senden(einstellungen(self.attrappe.port), "ziel@example.org", "Betreff", "Hallo"))
        self.assertTrue(any(b.upper().startswith("AUTH") for b in self.attrappe.befehle))
        m = self.attrappe.nachrichten[0]
        self.assertEqual((m["To"], m["From"], m.get_content_type()), ("ziel@example.org", "absender@example.org", "text/plain"))
        self.assertIn("Hallo", m.get_content())

    def test_keine_kopfzeilen_aus_der_adresse(self):
        """Eine Adresse mit Zeilenumbruch oder zweitem Empfänger wird nicht verschickt (Kopfzeilen-Injektion)."""
        with mock.patch.object(anmeldedienst.anmelde_mail, "_smtp_oeffnen", self.attrappe.klartext):
            for an in ("ziel@example.org\r\nBcc: x@example.org", "ziel@example.org, x@example.org", "", "ziel@example.org\n"):
                with self.subTest(an=an), redirect_stdout(io.StringIO()):
                    self.assertFalse(anmeldedienst.mail_senden(einstellungen(self.attrappe.port), an, "Betreff", "Text"))
        self.assertEqual(self.attrappe.nachrichten, [])


class SmtpZielTest(unittest.TestCase):
    """N8: Beim Verbinden zählt jede Adresse aus der Namensauflösung; nach dem Verbinden wird die Gegenstelle erneut geprüft (DNS-Rebinding)."""

    def setUp(self):
        """Attrappe auf 127.0.0.1 (eine gesperrte Adresse) starten."""
        self.attrappe = SmtpAttrappe()
        self.addCleanup(self.attrappe.beenden)

    def senden(self) -> bool:
        """mail_senden an die Attrappe -> angenommen?"""
        with redirect_stdout(io.StringIO()):
            return anmeldedienst.mail_senden(einstellungen(self.attrappe.port), "ziel@example.org", "Betreff", "Text")

    def test_loopback_ohne_verbindung(self):
        """Der Server zeigt auf 127.0.0.1: keine Verbindung, kein Versand."""
        with mock.patch.object(anmeldedienst.anmelde_mail.smtplib, "SMTP", side_effect=AssertionError("verbunden")):
            self.assertFalse(self.senden())
        self.assertEqual(self.attrappe.befehle, [])

    def test_eine_gesperrte_adresse_reicht(self):
        """Löst der Name auch auf eine gesperrte Adresse auf, geht keine Verbindung hinaus."""
        with mock.patch.object(anmeldedienst.anmelde_mail, "_smtp_adressen", return_value=["198.51.100.7", "127.0.0.1"]), \
                mock.patch.object(anmeldedienst.anmelde_mail.smtplib, "SMTP", side_effect=AssertionError("verbunden")):
            self.assertFalse(self.senden())

    def test_rebinding_nach_dem_verbinden(self):
        """Die erste Auflösung nennt eine erlaubte Adresse, verbunden ist aber 127.0.0.1: kein EHLO, kein Versand."""
        with mock.patch.object(anmeldedienst.anmelde_mail, "_smtp_adressen", return_value=["198.51.100.7"]):
            self.assertFalse(self.senden())
        self.assertFalse(any(b.upper().startswith(("EHLO", "AUTH", "MAIL")) for b in self.attrappe.befehle), self.attrappe.befehle)
        self.assertEqual(self.attrappe.nachrichten, [])


class _tmp:
    """Kontext: leerer Temp-Ordner."""

    def __enter__(self):
        """-> Pfad."""
        import tempfile
        self.pfad = tempfile.mkdtemp()
        return self.pfad

    def __exit__(self, *a):
        """Löscht ihn."""
        import shutil
        shutil.rmtree(self.pfad, True)


class MailBasis(KleinBasis):
    """Anmeldedienst mit eingerichtetem Versand an die Attrappe; mails() wartet auf den Hintergrund und liefert die Nachrichten."""

    def setUp(self):
        """Attrappe, Naht auf Klartext zur Attrappe."""
        super().setUp()
        self.attrappe = SmtpAttrappe()
        self.addCleanup(self.attrappe.beenden)
        self.enterContext(mock.patch.object(anmeldedienst.anmelde_mail, "_smtp_oeffnen", self.attrappe.klartext))

    def mit_mail(self, *personen, **angaben):
        """Startet den Anmeldedienst mit Versand (ohne auf die Dienste zu warten)."""
        anmeldedienst.smtp_speichern(os.path.dirname(self.liste), eingabe())
        self.anmeldedienst_starten(*personen, **angaben)

    def mails(self) -> list:
        """Wartet, bis der Hintergrund alle Aufträge erledigt hat -> alle bisher angekommenen Nachrichten."""
        self.pf.post.join()
        return self.attrappe.nachrichten

    def link(self, nachricht) -> tuple:
        """(Art, Token) des Links in der Nachricht."""
        treffer = LINK.search(nachricht.get_content())
        self.assertIsNotNone(treffer, nachricht.get_content())
        return treffer.group(1), treffer.group(2)

    def formular(self, pfad, felder, methode="POST"):
        """Schickt ein Formular von der eigenen Seite -> (Status, Kopf, Text)."""
        status, kopf, text = self.anfrage(methode, pfad, urllib.parse.urlencode(felder).encode(), {**GLEICH, "Content-Type": FORMULAR})
        return status, kopf, text.decode()


class PasswortVergessenTest(MailBasis):
    """„Passwort vergessen“: Link einmalig und kurz gültig, nur als Hash gespeichert, gleiche Antwort für alle Eingaben."""

    def vorbereiten(self):
        """anna mit bestätigter Adresse, ben ohne Adresse, cleo mit unbestätigter, dora gesperrt (alle mit Passwort)."""
        self.mit_mail("anna", "ben", "cleo", "dora")
        anmeldedienst.mail_setzen(self.liste, self.ids["anna"], "anna@example.org", bestaetigt=True)
        anmeldedienst.mail_setzen(self.liste, self.ids["cleo"], "cleo@example.org")
        anmeldedienst.mail_setzen(self.liste, self.ids["dora"], "dora@example.org", bestaetigt=True)
        anmeldedienst.sperre_setzen(self.liste, self.ids["dora"], True)

    def test_gleiche_antwort_fuer_alle(self):
        """Bekannt mit Adresse, ohne Adresse, unbestätigt, gesperrt, unbekannt: dieselbe Seite; nur anna bekommt eine Mail."""
        self.vorbereiten()
        antworten = {}
        for e in ("anna", "anna@example.org", "ben", "cleo", "dora", "niemand", "niemand@example.org"):
            antworten[e] = self.formular("/passwort-vergessen", {"benutzer": e})[::2]
            self.pf.sperre_vergessen_adresse.eintraege.clear()        # die Grenze je Adresse prüft test_begrenzung_je_adresse
        self.assertEqual(len(set(antworten.values())), 1, antworten)
        self.assertEqual(next(iter(antworten.values()))[0], 200)
        self.assertEqual([m["To"] for m in self.mails()], ["anna@example.org", "anna@example.org"])

    def test_link_setzt_passwort_einmal(self):
        """Der Link führt zum Formular; das neue Passwort gilt, alte Sitzungen enden; der Link gilt danach nicht mehr."""
        self.vorbereiten()
        alt = self.anmelden("anna")
        self.formular("/passwort-vergessen", {"benutzer": "anna"})
        art, token = self.link(self.mails()[0])
        self.assertEqual(art, "zuruecksetzen")
        self.assertNotIn(token, dateitext(self.liste))
        status, _, text = self.anfrage("GET", f"/zuruecksetzen?t={token}")
        self.assertEqual(status, 200)
        self.assertIn('name="passwort2"', text.decode())
        status, _, text = self.formular("/zuruecksetzen", {"t": token, "passwort": "Neues-Pw-12345", "passwort2": "Neues-Pw-12345"})
        self.assertEqual(status, 200, text)
        self.assertIsNone(self.pf.sitzung_person(alt))
        self.assertIsNotNone(self.anmelden("anna", "Neues-Pw-12345"))
        status, _, _ = self.formular("/zuruecksetzen", {"t": token, "passwort": "Drittes-Pw-123", "passwort2": "Drittes-Pw-123"})
        self.assertEqual(status, 400)
        self.assertIsNotNone(self.anmelden("anna", "Neues-Pw-12345"))

    def test_sperren_entwertet_offene_links(self):
        """Sperren nimmt offene Links (Passwort vergessen, neue Adresse) weg: nach dem Entsperren gilt kein alter Link wieder."""
        self.vorbereiten()
        anmeldedienst.mail_setzen(self.liste, self.ids["ben"], "ben@example.org", bestaetigt=True)
        self.formular("/passwort-vergessen", {"benutzer": "ben"})
        _, token = self.link(self.mails()[0])
        anmeldedienst.sperre_setzen(self.liste, self.ids["ben"], True)
        anmeldedienst.sperre_setzen(self.liste, self.ids["ben"], False)
        self.assertEqual(self.anfrage("GET", f"/zuruecksetzen?t={token}")[0], 400)

    def test_link_abgelaufen_oder_falsch(self):
        """Nach 60 Minuten oder mit falschem Token: Seite „ungültig“, Passwort unverändert."""
        self.vorbereiten()
        self.formular("/passwort-vergessen", {"benutzer": "anna"})
        _, token = self.link(self.mails()[0])
        for t in ("A" * 43, "kurz", token[:-1] + ("B" if token[-1] != "B" else "C")):
            with self.subTest(t=t):
                self.assertEqual(self.anfrage("GET", f"/zuruecksetzen?t={t}")[0], 400)
        jetzt = time.time()
        with mock.patch.object(anmeldedienst.time, "time", return_value=jetzt + anmeldedienst.ZURUECKSETZEN_DAUER + 1):
            self.assertEqual(self.anfrage("GET", f"/zuruecksetzen?t={token}")[0], 400)
            self.assertEqual(self.formular("/zuruecksetzen", {"t": token, "passwort": "Neues-Pw-12345", "passwort2": "Neues-Pw-12345"})[0], 400)
        self.assertIsNotNone(self.anmelden("anna"))

    def test_neues_passwort_macht_link_ungueltig(self):
        """Ein anderes neues Passwort (z. B. vom Admin per Befehl) entwertet einen offenen Link."""
        self.vorbereiten()
        self.formular("/passwort-vergessen", {"benutzer": "anna"})
        _, token = self.link(self.mails()[0])
        anmeldedienst.passwort_setzen(self.liste, self.ids["anna"], "Admin-Pw-1234", runden=1000)
        self.assertEqual(self.anfrage("GET", f"/zuruecksetzen?t={token}")[0], 400)

    def test_adresse_geaendert_macht_link_ungueltig(self):
        """Setzt ein Admin eine andere Adresse oder nimmt sie weg, gilt ein Link an die alte Adresse nicht mehr."""
        self.vorbereiten()
        for benutzer, mail in (("anna", "neu@example.org"), ("neu@example.org", "")):
            with self.subTest(mail=mail):
                self.formular("/passwort-vergessen", {"benutzer": benutzer})
                _, token = self.link(self.mails()[-1])
                anmeldedienst.mail_setzen(self.liste, self.ids["anna"], mail, bestaetigt=True)
                self.assertEqual(self.anfrage("GET", f"/zuruecksetzen?t={token}")[0], 400)

    def test_passwortregeln(self):
        """Zu kurz oder ungleich: 400 mit Formular, Link bleibt gültig."""
        self.vorbereiten()
        self.formular("/passwort-vergessen", {"benutzer": "anna"})
        _, token = self.link(self.mails()[0])
        status, _, text = self.formular("/zuruecksetzen", {"t": token, "passwort": "kurz", "passwort2": "kurz"})
        self.assertEqual(status, 400)
        self.assertIn(anmeldedienst.passwort_regeln_text(anmeldedienst.PASSWORT_REGELN_WERK), text)
        self.assertEqual(self.anfrage("GET", f"/zuruecksetzen?t={token}")[0], 200)

    def test_begrenzung_je_person(self):
        """Höchstens ZURUECKSETZEN_LINKS gültige Links je Person (N5), also so viele Mails, auch von verschiedenen Adressen; die Antwort bleibt gleich."""
        self.vorbereiten()
        for _ in range(5):
            self.assertEqual(self.formular("/passwort-vergessen", {"benutzer": "anna"})[0], 200)
            self.pf.sperre_vergessen_adresse.eintraege.clear()        # wie von immer neuen Adressen
        self.assertEqual(len(self.mails()), anmeldedienst.ZURUECKSETZEN_LINKS)

    def test_neuer_link_ersetzt_gueltigen_nicht(self):
        """N5: Eine weitere Anfrage (etwa von Fremden) macht einen gültigen Link nicht ungültig; höchstens ZURUECKSETZEN_LINKS gelten zugleich.
        Wird einer eingelöst, gilt keiner mehr."""
        self.vorbereiten()
        for _ in range(3):
            self.formular("/passwort-vergessen", {"benutzer": "anna"})
            self.pf.sperre_vergessen_adresse.eintraege.clear()
        tokens = [self.link(m)[1] for m in self.mails()]
        self.assertEqual(len(tokens), 2)
        for t in tokens:
            self.assertEqual(self.anfrage("GET", f"/zuruecksetzen?t={t}")[0], 200)
        self.assertEqual(self.formular("/zuruecksetzen", {"t": tokens[0], "passwort": "Neues-Pw-12345", "passwort2": "Neues-Pw-12345"})[0], 200)
        self.assertEqual(self.anfrage("GET", f"/zuruecksetzen?t={tokens[1]}")[0], 400)

    def test_abgelaufener_link_macht_platz(self):
        """N5: Nach Ablauf der Links geht wieder eine Mail hinaus."""
        self.vorbereiten()
        for _ in range(2):
            self.formular("/passwort-vergessen", {"benutzer": "anna"})
        self.mails()
        self.pf.sperre_vergessen_person.eintraege.clear()
        self.pf.sperre_vergessen_adresse.eintraege.clear()
        with mock.patch.object(anmeldedienst.time, "time", return_value=time.time() + anmeldedienst.ZURUECKSETZEN_DAUER + 1):
            self.formular("/passwort-vergessen", {"benutzer": "anna"})
            self.assertEqual(len(self.mails()), 3)
            _, token = self.link(self.mails()[2])
            self.assertEqual(self.anfrage("GET", f"/zuruecksetzen?t={token}")[0], 200)

    def test_alter_link_als_einzelner_eintrag(self):
        """Alte Listen tragen einen Link als einzelnes Objekt statt als Liste: Er gilt weiter."""
        self.vorbereiten()
        token, link_hash = anmeldedienst.link_neu()
        anmeldedienst._aendern(self.liste, self.ids["anna"], lambda p, _: p.update(
            {anmeldedienst.FELD_ZURUECKSETZEN: anmeldedienst.link_felder(link_hash, anmeldedienst.ZURUECKSETZEN_DAUER)}))
        self.assertEqual(self.anfrage("GET", f"/zuruecksetzen?t={token}")[0], 200)

    def test_begrenzung_je_adresse(self):
        """Von einer Adresse höchstens 3 Anfragen je Stunde, auch für verschiedene Namen."""
        self.vorbereiten()
        status = [self.formular("/passwort-vergessen", {"benutzer": n})[0] for n in ("anna", "ben", "cleo", "niemand", "anna")]
        self.assertEqual(status, [200, 200, 200, 429, 429])
        self.assertEqual(len(self.mails()), 1)

    def test_nach_einer_stunde_wieder_drei(self):
        """Die Grenze gilt je Stunde: Nach der Sperre gehen wieder 3 Anfragen, nicht nur eine."""
        self.mit_mail("anna")
        jetzt = [1000.0]
        for sperre in (self.pf.sperre_vergessen_adresse, self.pf.sperre_vergessen_person):
            sperre.uhr = lambda: jetzt[0]
            for runde in range(2):
                for _ in range(3):
                    self.assertFalse(sperre.gesperrt("x"), runde)
                    sperre.fehlversuch("x")
                self.assertTrue(sperre.gesperrt("x"))
                jetzt[0] += anmeldedienst.VERGESSEN_DAUER + 1

    def test_durchprobieren_gesperrt(self):
        """Falsche Tokens zählen je Adresse: nach der Grenze 429, auch für den richtigen."""
        self.vorbereiten()
        self.formular("/passwort-vergessen", {"benutzer": "anna"})
        _, token = self.link(self.mails()[0])
        for i in range(anmeldedienst.ADRESSE_GRENZE):
            self.anfrage("GET", f"/zuruecksetzen?t={'A' * 42}{i % 10}")
        self.assertEqual(self.anfrage("GET", f"/zuruecksetzen?t={token}")[0], 429)

    def test_link_aus_basis_nicht_aus_host(self):
        """Der Link nutzt die eingetragene Basis-Adresse, nie den Host der Anfrage (Host-Header-Vergiftung)."""
        self.vorbereiten()
        self.anfrage("POST", "/passwort-vergessen", b"benutzer=anna", {**GLEICH, "Content-Type": FORMULAR, "Host": "127.0.0.1:1",
                                                                         "X-Forwarded-Host": "boese.example.org"})
        text = self.mails()[0].get_content()
        self.assertIn(BASIS + "/zuruecksetzen?t=", text)
        self.assertNotIn("boese", text)

    def test_fremde_seite_abgelehnt(self):
        """Das Formular nimmt nur Anfragen von der eigenen Seite."""
        self.vorbereiten()
        status, _, _ = self.anfrage("POST", "/passwort-vergessen", b"benutzer=anna", {"Sec-Fetch-Site": "cross-site", "Content-Type": FORMULAR})
        self.assertEqual(status, 403)
        self.assertEqual(self.mails(), [])

    def test_antwort_wartet_nicht_auf_den_versand(self):
        """Die Antwort kommt, bevor die Mail hinausgeht (keine Laufzeit-Unterschiede zwischen bekannt und unbekannt)."""
        self.vorbereiten()
        halt, gesendet = threading.Event(), threading.Event()
        echt = anmeldedienst.mail_senden

        def verzoegert(*a):
            """Wartet auf die Freigabe des Tests; erst danach geht die Mail hinaus."""
            halt.wait(30)
            gesendet.set()
            return echt(*a)
        with mock.patch.object(anmeldedienst.anmelde_mail, "mail_senden", verzoegert):
            self.assertEqual(self.formular("/passwort-vergessen", {"benutzer": "anna"})[0], 200)
            self.assertFalse(gesendet.is_set())              # Ereignis statt Zeitfenster: Die Antwort war da, ohne dass die Mail draußen war
            halt.set()
            self.assertEqual(len(self.mails()), 1)

    def test_kein_geheimnis_in_liste_und_antworten(self):
        """Token nur als Hash in der Liste; SMTP-Passwort weder in Liste, Antwort noch Admin-Liste."""
        self.vorbereiten()
        anmeldedienst.rolle_setzen(self.liste, self.ids["anna"], True)
        _, _, text = self.formular("/passwort-vergessen", {"benutzer": "anna"})
        _, token = self.link(self.mails()[0])
        sitzung = self.anmelden("anna")
        _, _, liste = self.anfrage("GET", "/anmeldedienst/personen", kopf=GLEICH, sitzung=sitzung)
        inhalt = dateitext(self.liste)
        for ort in (text, liste.decode(), inhalt):
            self.assertNotIn(GEHEIM, ort)
            self.assertNotIn(token, ort)


class NeuAnlegenMitMailTest(MailBasis):
    """Neu anlegen mit E-Mail-Versand: Konto erst nach dem Klick auf den Link aktiv (24 h, einmalig), Antwort immer gleich."""

    def registrieren(self, benutzer, mail, pw=None):
        """Schickt das Formular „Neu anlegen“ -> (Status, Kopf, Text)."""
        pw = pw or passwort(benutzer)
        return self.formular("/neu", {"benutzer": benutzer, "mail": mail, "passwort": pw, "passwort2": pw})

    def bestaetigen(self, token, pw):
        """Schickt den Knopf der Bestätigungsseite mit dem Passwort der Anlage -> (Status, Kopf, Text)."""
        return self.formular("/bestaetigen", {"t": token, "passwort": pw})

    def test_erst_nach_bestaetigung_aktiv(self):
        """Nach dem Formular: keine Sitzung, kein Eintrag in der Personenliste, nicht anmeldbar; nur ein Hash in der Liste und eine Mail mit Link."""
        self.mit_mail("anna")
        status, kopf, text = self.registrieren("ben", "ben@example.org")
        self.assertEqual(status, 200, text)
        self.assertIn("ben@example.org", text)
        self.assertIsNone(self.sitzung_aus(kopf))
        self.assertNotIn("ben", [p["benutzer"] for p in anmeldedienst.personen_lesen(self.liste)])
        self.assertIsNone(self.anmelden("ben"))
        (m,) = self.mails()
        art, token = self.link(m)
        self.assertEqual((art, m["To"]), ("bestaetigen", "ben@example.org"))
        inhalt = dateitext(self.liste)
        self.assertNotIn(token, inhalt)
        self.assertNotIn(passwort("ben"), inhalt)
        self.assertNotIn("ben", [p["benutzer"] for p in self.pf.personen])

    def test_link_aktiviert_einmal_und_meldet_an(self):
        """GET zeigt nur den Knopf (Mail-Scanner aktivieren nichts); der Knopf legt die Person an, meldet sie an und bestätigt die Adresse."""
        self.mit_mail("anna")
        self.registrieren("ben", "ben@example.org")
        _, token = self.link(self.mails()[0])
        for _ in range(2):
            status, _, seite = self.anfrage("GET", f"/bestaetigen?t={token}")
            self.assertEqual(status, 200)
            self.assertIn('action="/bestaetigen"', seite.decode())
            self.assertIn('name="passwort"', seite.decode())
        self.assertNotIn("ben", [p["benutzer"] for p in anmeldedienst.personen_lesen(self.liste)])
        status, kopf, _ = self.bestaetigen(token, passwort("ben"))
        self.assertEqual((status, dict(kopf).get("Location")), (303, "/"))
        self.assertIsNotNone(self.sitzung_aus(kopf))
        ben = next(p for p in anmeldedienst.personen_lesen(self.liste) if p["benutzer"] == "ben")
        self.assertEqual((ben["mail"], ben.get("mail_bestaetigt"), ben.get("admin")), ("ben@example.org", True, None))
        self.assertIsNotNone(self.anmelden("ben@example.org", passwort("ben")))
        self.assertEqual(self.bestaetigen(token, passwort("ben"))[0], 400)
        self.assertEqual(self.anfrage("GET", f"/bestaetigen?t={token}")[0], 400)

    def test_einladung_gilt_mit_versand_nur_einmal(self):
        """Sicherheit Punkt 14: Mit Versand wird der Einladungs-Code schon beim Formular verbraucht; eine zweite Anlage mit demselben Code
        vor der Bestätigung der ersten bekommt keine Mail. Der Link der ersten legt die Person auch im Modus „nur mit Einladung“ an."""
        self.mit_mail("anna")
        anmeldedienst.liste_schreiben(self.liste, {**anmeldedienst.liste_lesen(self.liste), "neu_anlegen_offen": False, "neu_anlegen_einladung": True})
        code, _ = self.pf.einladung_neu()
        pw = passwort("ben")
        status, _, text = self.formular("/neu", {"benutzer": "ben", "mail": "ben@example.org", "passwort": pw, "passwort2": pw, "einladung": code})
        self.assertEqual(status, 200, text)
        status, _, text = self.formular("/neu", {"benutzer": "carl", "mail": "carl@example.org", "passwort": pw, "passwort2": pw, "einladung": code})
        self.assertEqual(status, 403, text)
        self.assertIn(anmeldedienst.TEXT_EINLADUNG_FALSCH, text)
        (m,) = self.mails()
        self.assertEqual(m["To"], "ben@example.org")
        _, token = self.link(m)
        self.assertEqual(self.bestaetigen(token, pw)[0], 303)
        self.assertIn("ben", [p["benutzer"] for p in anmeldedienst.personen_lesen(self.liste)])

    def test_anlage_ohne_code_gilt_nach_umstellen_auf_einladung_nicht(self):
        """Eine Anlage aus der Zeit, als Neu anlegen offen war, wird nach dem Umstellen auf „nur mit Einladung“ nicht mehr zur Person
        (sonst umginge ein wartender Link die Einladung bis zu 24 h lang); wie bei „zu“."""
        self.mit_mail("anna")
        anmeldedienst.liste_schreiben(self.liste, {**anmeldedienst.liste_lesen(self.liste), "neu_anlegen_offen": True})
        self.registrieren("ben", "ben@example.org")
        _, token = self.link(self.mails()[0])
        anmeldedienst.liste_schreiben(self.liste, {**anmeldedienst.liste_lesen(self.liste), "neu_anlegen_offen": False, "neu_anlegen_einladung": True})
        self.assertNotEqual(self.bestaetigen(token, passwort("ben"))[0], 303)
        self.assertNotIn("ben", [p["benutzer"] for p in anmeldedienst.personen_lesen(self.liste)])

    def test_falsches_passwort_zaehlt_je_link_und_verwirft_anlage(self):
        """A2: Falsche Passwörter am Link einer wartenden Anlage zählen je Link (auch von immer neuen Adressen); nach MAIL_NEU_FEHLER_MAX
        ist die Anlage verworfen, der Link gilt auch mit dem richtigen Passwort nicht mehr (400 wie jeder falsche Link)."""
        self.mit_mail("anna")
        self.registrieren("ben", "ben@example.org")
        _, token = self.link(self.mails()[0])
        for _ in range(anmeldedienst.MAIL_NEU_FEHLER_MAX):
            self.assertEqual(self.bestaetigen(token, "falsch-falsch")[0], 401)
            self.pf.sperre_link.eintraege.clear()
        self.assertEqual(anmeldedienst.liste_lesen(self.liste)["ausstehend"], [])
        self.assertEqual(self.bestaetigen(token, passwort("ben"))[0], 400)
        self.assertNotIn("ben", [p["benutzer"] for p in anmeldedienst.personen_lesen(self.liste)])

    def test_gleiche_antwort_bei_vergebener_adresse(self):
        """Ist die Adresse schon vergeben, kommt dieselbe Antwort, aber keine Mail und kein Eintrag (keine Aufzählung)."""
        self.mit_mail("anna")
        anmeldedienst.mail_setzen(self.liste, self.ids["anna"], "anna@example.org", bestaetigt=True)
        frei = self.registrieren("ben", "ben@example.org")
        self.pf.sperre_anlage.eintraege.clear()
        vergeben = self.registrieren("cleo", "anna@example.org")
        self.assertEqual((vergeben[0], vergeben[2].replace("anna@", "ben@")), (frei[0], frei[2]))
        self.assertEqual([m["To"] for m in self.mails()], ["ben@example.org"])
        self.assertEqual([a["mail"] for a in anmeldedienst.liste_lesen(self.liste)["ausstehend"]], ["ben@example.org"])

    def test_erneut_senden_fruehestens_nach_5_minuten(self):
        """Ein zweites Formular mit denselben Angaben (Benutzername und Passwort) schickt erst nach 5 Minuten einen neuen Link; der alte gilt
        dann nicht mehr, der neue mit demselben Passwort."""
        self.mit_mail("anna")
        self.registrieren("ben", "ben@example.org")
        self.pf.sperre_anlage.eintraege.clear()
        self.registrieren("ben", "ben@example.org")
        self.assertEqual(len(self.mails()), 1)
        with mock.patch.object(anmeldedienst.time, "time", return_value=time.time() + anmeldedienst.ERNEUT_NACH + 1):
            self.pf.sperre_anlage.eintraege.clear()
            self.registrieren("ben", "ben@example.org")
            self.assertEqual(len(self.mails()), 2)
        _, alt = self.link(self.mails()[0])
        _, neu = self.link(self.mails()[1])
        self.assertEqual(self.bestaetigen(alt, passwort("ben"))[0], 400)
        self.assertEqual(self.bestaetigen(neu, passwort("ben"))[0], 303)

    def test_andere_angaben_ersetzen_die_wartende_anlage_nicht(self):
        """N4: Andere Angaben zur selben Adresse ersetzen die wartende Anlage nicht, sie warten daneben mit eigenem Link (gleiche Antwort);
        jeder Link gilt nur mit seinem Passwort. Wer zuerst bestätigt, bekommt die Adresse, die anderen Anlagen verfallen."""
        self.mit_mail("anna")
        echt = self.registrieren("ben", "ben@example.org")
        for benutzer, pw in (("ben", "Fremdes-Pw-123"), ("boese", "Fremdes-Pw-456")):
            self.pf.sperre_anlage.eintraege.clear()
            fremd = self.registrieren(benutzer, "ben@example.org", pw)
            self.assertEqual(fremd[::2], echt[::2])
        tokens = [self.link(m)[1] for m in self.mails()]
        self.assertEqual(len(tokens), 3)
        self.assertEqual(self.bestaetigen(tokens[2], passwort("ben"))[0], 401)
        self.assertEqual(self.bestaetigen(tokens[0], passwort("ben"))[0], 303)
        self.assertEqual(self.bestaetigen(tokens[2], "Fremdes-Pw-456")[0], 400)
        self.assertEqual(anmeldedienst.liste_lesen(self.liste)["ausstehend"], [])
        self.assertIsNotNone(self.anmelden("ben", passwort("ben")))
        self.assertIsNone(self.anmelden("boese", "Fremdes-Pw-456"))

    def test_hoechstens_drei_anlagen_je_adresse(self):
        """N4: Je Adresse warten höchstens ANLAGEN_JE_ADRESSE Anlagen mit verschiedenen Angaben; eine weitere bekommt keine Mail, die Antwort bleibt gleich."""
        self.mit_mail("anna")
        antworten = set()
        for i in range(anmeldedienst.ANLAGEN_JE_ADRESSE + 2):
            self.pf.sperre_anlage.eintraege.clear()
            antworten.add(self.registrieren(f"name{i}", "ben@example.org", f"Passwort-{i}-123")[::2])
        self.assertEqual(len(antworten), 1)
        self.assertEqual(len(self.mails()), anmeldedienst.ANLAGEN_JE_ADRESSE)
        self.assertEqual(len(anmeldedienst.liste_lesen(self.liste)["ausstehend"]), anmeldedienst.ANLAGEN_JE_ADRESSE)

    def test_fremde_anlage_uebernimmt_kein_konto(self):
        """Ein Fremder legt zuerst mit der Adresse an: Die Person legt trotzdem sofort selbst an und bestätigt mit ihrem Passwort; das fremde
        Passwort öffnet nichts, der fremde Link gilt danach nicht mehr."""
        self.mit_mail("anna")
        self.registrieren("boese", "ben@example.org", "Fremdes-Pw-123")
        self.pf.sperre_anlage.eintraege.clear()
        self.registrieren("ben", "ben@example.org")
        fremd, eigen = (self.link(m)[1] for m in self.mails())
        self.assertEqual(self.bestaetigen(eigen, passwort("ben"))[0], 303)
        self.assertEqual(self.bestaetigen(fremd, "Fremdes-Pw-123")[0], 400)
        self.assertIsNotNone(self.anmelden("ben", passwort("ben")))
        self.assertIsNone(self.anmelden("ben", "Fremdes-Pw-123"))
        self.assertIsNone(self.anmelden("boese", "Fremdes-Pw-123"))

    def test_falsches_passwort_am_knopf(self):
        """Falsches Passwort: 401 mit Formular, zählt gegen Durchprobieren, der Link bleibt gültig."""
        self.mit_mail("anna")
        self.registrieren("ben", "ben@example.org")
        _, token = self.link(self.mails()[0])
        status, _, text = self.bestaetigen(token, "falsch-falsch")
        self.assertEqual(status, 401)
        self.assertIn('name="passwort"', text)
        self.assertEqual(self.bestaetigen(token, passwort("ben"))[0], 303)

    def test_neu_anlegen_zu_verhindert_bestaetigung(self):
        """Schließt ein Admin „Neu anlegen“, entsteht auch aus einer wartenden Anlage kein Konto mehr (409)."""
        self.mit_mail("anna")
        self.registrieren("ben", "ben@example.org")
        _, token = self.link(self.mails()[0])
        self.pf.neu_schalten(False)
        self.assertEqual(self.bestaetigen(token, passwort("ben"))[0], 409)
        self.assertEqual([p["benutzer"] for p in anmeldedienst.personen_lesen(self.liste)], ["anna"])

    def test_abgelaufen_entfernt(self):
        """Nach 24 Stunden gilt der Link nicht mehr, und der Eintrag verschwindet beim Aufräumen."""
        self.mit_mail("anna")
        self.registrieren("ben", "ben@example.org")
        _, token = self.link(self.mails()[0])
        with mock.patch.object(anmeldedienst.time, "time", return_value=time.time() + anmeldedienst.BESTAETIGEN_DAUER + 1):
            self.assertEqual(self.bestaetigen(token, passwort("ben"))[0], 400)
            self.pf.aufraeumen()
        self.assertEqual(anmeldedienst.liste_lesen(self.liste)["ausstehend"], [])

    def test_abgelaufen_beim_start_entfernt_auch_ohne_versand(self):
        """Ohne E-Mail-Versand gibt es keine Post, die aufräumt: Abgelaufene Anlagen (samt Passwort-Hash) verschwinden beim Start."""
        self.mit_mail("anna")
        self.registrieren("ben", "ben@example.org")
        self.mails()
        self.pf.beenden()
        with mock.patch.object(anmeldedienst.time, "time", return_value=time.time() + anmeldedienst.BESTAETIGEN_DAUER + 1):
            self.anmeldedienst_starten(neu_offen=False)
        self.assertEqual(anmeldedienst.liste_lesen(self.liste)["ausstehend"], [])

    def test_adresse_pflicht(self):
        """Mit E-Mail-Versand braucht Neu anlegen eine Adresse (sonst ließe sich die Bestätigung umgehen)."""
        self.mit_mail("anna")
        status, _, text = self.registrieren("ben", "")
        self.assertEqual(status, 400)
        self.assertIn(anmeldedienst.html.escape(anmeldedienst.TEXT_MAIL_PFLICHT), text)
        self.assertEqual(self.mails(), [])

    def test_erste_person_bestaetigt_und_wird_admin(self):
        """Mit E-Mail-Versand bestätigt auch die erste Person; bis dahin bleibt Neu anlegen offen, danach ist sie Admin."""
        self.mit_mail()
        self.assertEqual(self.registrieren("anna", "anna@example.org")[0], 200)
        self.assertTrue(self.pf.neu_offen())
        _, token = self.link(self.mails()[0])
        self.assertEqual(self.bestaetigen(token, passwort("anna"))[0], 303)
        self.assertTrue(anmeldedienst.personen_lesen(self.liste)[0].get("admin"))

    def test_fremde_seite_und_host_kopf(self):
        """Der Knopf nimmt nur Anfragen von der eigenen Seite; der Link nutzt die Basis-Adresse, nie den Host-Kopf."""
        self.mit_mail("anna")
        self.anfrage("POST", "/neu", urllib.parse.urlencode({"benutzer": "ben", "mail": "ben@example.org", "passwort": "Geheim-12345",
                                                              "passwort2": "Geheim-12345"}).encode(),
                     {**GLEICH, "Content-Type": FORMULAR, "X-Forwarded-Host": "boese.example.org"})
        m = self.mails()[0]
        self.assertNotIn("boese", m.get_content())
        _, token = self.link(m)
        status, _, _ = self.anfrage("POST", "/bestaetigen", f"t={token}".encode(), {"Sec-Fetch-Site": "cross-site", "Content-Type": FORMULAR})
        self.assertEqual(status, 403)

    def test_benutzername_als_adresse_verraet_nichts(self):
        """Ein Benutzername in Mail-Form: dieselbe Ablehnung, ob die Adresse einer Person gehört oder nicht (keine Aufzählung über den Namen)."""
        self.mit_mail("anna")
        anmeldedienst.mail_setzen(self.liste, self.ids["anna"], "anna@example.org", bestaetigt=True)
        vergeben = self.registrieren("anna@example.org", "x@example.org")
        self.pf.sperre_neu_fehler.eintraege.clear()
        frei = self.registrieren("frei@example.org", "x@example.org")
        self.assertEqual((vergeben[0], vergeben[2].replace("anna@", "frei@")), (frei[0], frei[2]))   # nur das Feld zeigt die Eingabe wieder
        self.assertEqual(vergeben[0], 400)
        self.assertIn(anmeldedienst.html.escape(anmeldedienst.TEXT_BENUTZER_OHNE_AT), vergeben[2])
        self.assertEqual(self.mails(), [])

    def test_hinweis_ohne_adresse_als_benutzername(self):
        """Mit E-Mail-Versand bietet der Hinweis am Benutzernamen keine E-Mail-Adresse an (die nimmt das Formular dann nicht)."""
        self.mit_mail("anna")
        status, _, seite = self.anfrage("GET", "/neu")
        self.assertEqual(status, 200)
        self.assertNotIn("oder eine E-Mail-Adresse", seite.decode())
        self.assertIn('<label for="benutzer">Benutzername</label>', seite.decode())
        self.assertIn(anmeldedienst.html.escape(anmeldedienst.TEXT_BENUTZER_MIT_VERSAND), seite.decode())

    def test_mail_ohne_anzeigename(self):
        """Der frei wählbare Anzeigename kommt nie in die Mail an eine unbestätigte Adresse (sonst Werbetext über den eigenen Absender)."""
        self.mit_mail("anna")
        self.formular("/neu", {"benutzer": "ben", "anzeige": "Gewinn abholen: www.example.net", "mail": "ben@example.org",
                               "passwort": passwort("ben"), "passwort2": passwort("ben")})
        (m,) = self.mails()
        self.assertNotIn("Gewinn", m.get_content())

    def test_volle_warteliste_verdraengt_keine(self):
        """A3: Warten schon AUSSTEHEND_MAX Anlagen, bleibt eine neue ohne Mail und ohne Eintrag; die wartenden bleiben bis zum Ablauf (sonst
        verdrängte eine Flut aus vielen Adressen echte Anmeldungen). Die Antwort ist gleich, das Protokoll meldet es dem Admin."""
        self.mit_mail("anna")
        with mock.patch.object(anmeldedienst.anmelde_mail, "AUSSTEHEND_MAX", 1), mock.patch.object(anmeldedienst.anmelde_grund, "melden_gedrosselt") as melden:
            erste = self.registrieren("ben", "ben@example.org")
            self.pf.sperre_anlage.eintraege.clear()
            zweite = self.registrieren("cleo", "cleo@example.org")
            self.assertEqual([m["To"] for m in self.mails()], ["ben@example.org"])
        melden.assert_called_with(anmeldedienst.LOG_AUSSTEHEND_VOLL)
        self.assertEqual((erste[0], erste[2].replace("ben@", "cleo@")), (zweite[0], zweite[2]))
        self.assertEqual([a["mail"] for a in anmeldedienst.liste_lesen(self.liste)["ausstehend"]], ["ben@example.org"])
        _, token = self.link(self.mails()[0])
        self.assertEqual(self.bestaetigen(token, passwort("ben"))[0], 303)

    def test_bestaetigungsmails_je_stunde_fuer_den_ganzen_dienst(self):
        """A3: Über ANLAGE_MAILS_JE_STUNDE hinaus geht keine Bestätigungsmail mehr (auch nicht von vielen Adressen an viele Empfänger), die Antwort
        bleibt gleich und es entsteht keine Anlage; eine Stunde später geht es wieder."""
        self.mit_mail("anna")
        antworten = []
        with mock.patch.object(anmeldedienst.anmelde_mail, "ANLAGE_MAILS_JE_STUNDE", 2), mock.patch.object(anmeldedienst.anmelde_grund, "melden_gedrosselt") as melden:
            for name in ("ben", "cleo", "dora"):
                self.pf.sperre_anlage.eintraege.clear()
                antworten.append(self.registrieren(name, f"{name}@example.org"))
            self.assertEqual([m["To"] for m in self.mails()], ["ben@example.org", "cleo@example.org"])
            melden.assert_called_with(anmeldedienst.LOG_ANLAGE_MAILS_VOLL)
            self.assertEqual({(a[0], a[2].split("@")[1]) for a in antworten}, {(200, antworten[0][2].split("@")[1])})
            self.assertEqual([a["mail"] for a in anmeldedienst.liste_lesen(self.liste)["ausstehend"]], ["ben@example.org", "cleo@example.org"])
            spaeter = time.time() + anmeldedienst.ANLAGE_MAILS_DAUER + 1
            with mock.patch.object(anmeldedienst.time, "time", return_value=spaeter):
                self.pf.sperre_anlage.eintraege.clear()
                self.registrieren("dora", "dora@example.org")
                self.assertEqual(self.mails()[-1]["To"], "dora@example.org")

    def test_gestoerter_versand_sperrt_selbst_registrierung(self):
        """smtp.json da, aber kaputt oder Schlüssel weg: „Neu anlegen“ ist zu (nie ohne Bestätigung), Admins sehen den Grund; Heilen öffnet wieder."""
        self.mit_mail("anna")
        os.remove(os.path.join(os.path.dirname(self.liste), anmeldedienst.SMTP_SCHLUESSEL_DATEI))
        status, _, text = self.anfrage("GET", "/neu")
        self.assertIn(anmeldedienst.TEXT_NEU_ZU, text.decode())
        neu = urllib.parse.urlencode({"benutzer": "ben", "passwort": "Geheim-12345", "passwort2": "Geheim-12345"}).encode()
        self.assertEqual(self.anfrage("POST", "/neu", neu, {**GLEICH, "Content-Type": FORMULAR})[0], 403)
        self.assertNotIn("ben", [p["benutzer"] for p in anmeldedienst.personen_lesen(self.liste)])
        anmeldedienst.mail_setzen(self.liste, self.ids["anna"], "anna@example.org", bestaetigt=True)
        liste = anmeldedienst.json.loads(self.anfrage("GET", "/anmeldedienst/personen", kopf=GLEICH, sitzung=self.anmelden("anna"))[2])
        self.assertEqual(liste["neu_anlegen_grund"], anmeldedienst.TEXT_NEU_MAIL_GESTOERT)
        anmeldedienst.smtp_speichern(os.path.dirname(self.liste), eingabe())
        self.assertNotIn(anmeldedienst.TEXT_NEU_ZU, self.anfrage("GET", "/neu")[2].decode())


class OhneSmtpNeuTest(KleinBasis):
    """Ohne E-Mail-Versand bleibt Neu anlegen wie vorher: sofort angelegt und angemeldet, die Adresse freiwillig."""

    def test_sofort_angemeldet(self):
        """Die erste Person ist gleich angemeldet und Admin."""
        self.anmeldedienst_starten()
        status, kopf, _ = self.anfrage("POST", "/neu", b"benutzer=anna&passwort=Geheim-12345&passwort2=Geheim-12345", {**GLEICH, "Content-Type": FORMULAR})
        self.assertEqual(status, 303)
        self.assertIsNotNone(self.sitzung_aus(kopf))
        self.assertTrue(anmeldedienst.personen_lesen(self.liste)[0].get("admin"))


class MailAendernTest(MailBasis):
    """Eigene Adresse ändern mit E-Mail-Versand: Die neue gilt erst nach dem Link an sie; leer nimmt sie sofort weg."""

    def aendern(self, sitzung, mail):
        """POST /anmeldedienst/mail -> (Status, JSON)."""
        status, _, text = self.anfrage("POST", "/anmeldedienst/mail", {"mail": mail}, GLEICH, sitzung=sitzung)
        return status, anmeldedienst.json.loads(text)

    def test_neue_adresse_erst_nach_link(self):
        """Bis zum Klick bleibt die alte Adresse (auch zum Anmelden); danach gilt die neue als bestätigt, der Link nur einmal."""
        self.mit_mail("anna")
        anmeldedienst.mail_setzen(self.liste, self.ids["anna"], "anna@example.org", bestaetigt=True)
        sitzung = self.anmelden("anna")
        self.assertEqual(self.aendern(sitzung, "neu@example.org"), (200, {"ok": True, "mail": "anna@example.org", "ausstehend": "neu@example.org"}))
        self.assertIsNone(self.anmelden("neu@example.org", passwort("anna")))
        (m,) = self.mails()
        self.assertEqual(m["To"], "neu@example.org")
        _, token = self.link(m)
        status, _, seite = self.anfrage("GET", f"/bestaetigen?t={token}")
        self.assertEqual(status, 200)
        self.assertIn(anmeldedienst.KNOPF_BESTAETIGEN_MAIL, seite.decode())
        self.assertEqual(self.formular("/bestaetigen", {"t": token, "passwort": "falsch-falsch"})[0], 401)
        self.assertEqual(self.formular("/bestaetigen", {"t": token, "passwort": passwort("anna")})[0], 200)
        anna = anmeldedienst.personen_lesen(self.liste)[0]
        self.assertEqual((anna["mail"], anna.get("mail_bestaetigt"), "mail_neu" in anna), ("neu@example.org", True, False))
        self.assertIsNotNone(self.anmelden("neu@example.org", passwort("anna")))
        self.assertEqual(self.formular("/bestaetigen", {"t": token, "passwort": passwort("anna")})[0], 400)

    def test_falsches_passwort_zaehlt_je_person_und_verwirft_adresse(self):
        """M1: Falsche Passwörter am Knopf einer neuen Adresse zählen je Person wie beim Anmelden (auch von immer neuen Adressen); nach
        MAIL_NEU_FEHLER_MAX ist die vorgemerkte Adresse verworfen, der Link gilt auch mit dem richtigen Passwort nicht mehr."""
        self.mit_mail("anna")
        self.aendern(self.anmelden("anna"), "neu@example.org")
        _, token = self.link(self.mails()[0])
        for _ in range(anmeldedienst.MAIL_NEU_FEHLER_MAX):
            self.assertEqual(self.formular("/bestaetigen", {"t": token, "passwort": "falsch-falsch"})[0], 401)
            self.pf.sperre_adresse.eintraege.clear()
            self.pf.sperre_link.eintraege.clear()
        self.assertTrue(self.pf.sperre_person.gesperrt(self.ids["anna"]))
        self.assertNotIn("mail_neu", anmeldedienst.personen_lesen(self.liste)[0])
        self.assertEqual(self.formular("/bestaetigen", {"t": token, "passwort": passwort("anna")})[0], 400)

    def test_gesperrte_person_429_am_knopf(self):
        """M1: Ist die Person gegen Raten gesperrt, antwortet der Knopf 429, auch mit dem richtigen Passwort; die Adresse bleibt vorgemerkt."""
        self.mit_mail("anna")
        self.aendern(self.anmelden("anna"), "neu@example.org")
        _, token = self.link(self.mails()[0])
        for _ in range(anmeldedienst.Sperre.GRENZE):
            self.pf.sperre_person.fehlversuch(self.ids["anna"])
        self.assertEqual(self.formular("/bestaetigen", {"t": token, "passwort": passwort("anna")})[0], 429)
        self.assertIn("mail_neu", anmeldedienst.personen_lesen(self.liste)[0])

    def test_leer_nimmt_sofort_weg(self):
        """Leer entfernt die Adresse ohne Mail."""
        self.mit_mail("anna")
        anmeldedienst.mail_setzen(self.liste, self.ids["anna"], "anna@example.org", bestaetigt=True)
        self.assertEqual(self.aendern(self.anmelden("anna"), ""), (200, {"ok": True, "mail": ""}))
        self.assertNotIn("mail", anmeldedienst.personen_lesen(self.liste)[0])
        self.assertEqual(self.mails(), [])

    def test_neuer_link_fruehestens_nach_5_minuten(self):
        """Ein zweites Ändern binnen 5 Minuten: 429, keine zweite Mail."""
        self.mit_mail("anna")
        sitzung = self.anmelden("anna")
        self.assertEqual(self.aendern(sitzung, "eins@example.org")[0], 200)
        self.assertEqual(self.aendern(sitzung, "zwei@example.org")[0], 429)
        self.assertEqual(len(self.mails()), 1)

    def test_wartezeit_auf_der_frisch_gelesenen_person(self):
        """N1: mail_neu_vormerken prüft ERNEUT_NACH selbst unter der Sperre (nicht der Aufrufer auf einer alten Kopie der Person)."""
        self.mit_mail("anna")
        anmeldedienst.mail_neu_vormerken(self.liste, self.ids["anna"], "eins@example.org", "a" * 64)
        with self.assertRaises(anmeldedienst.Ungueltig) as fehler:
            anmeldedienst.mail_neu_vormerken(self.liste, self.ids["anna"], "zwei@example.org", "b" * 64)
        self.assertEqual(str(fehler.exception), anmeldedienst.TEXT_ERNEUT_WARTEN)

    def test_gleichzeitige_anfragen_nur_eine_mail(self):
        """N1: Viele gleichzeitige Anfragen derselben Sitzung: genau eine 200 und eine Mail, alle anderen 429."""
        self.mit_mail("anna")
        sitzung, anzahl = self.anmelden("anna"), 8
        start, status = threading.Barrier(anzahl), []

        def schicken(i):
            """Wartet auf alle, dann eine Anfrage."""
            start.wait()
            status.append(self.aendern(sitzung, f"neu{i}@example.org")[0])
        faeden = [threading.Thread(target=schicken, args=(i,)) for i in range(anzahl)]
        for f in faeden:
            f.start()
        for f in faeden:
            f.join()
        self.assertEqual(sorted(status), [200] + [429] * (anzahl - 1))
        self.assertEqual(len(self.mails()), 1)

    def test_benutzername_ohne_at(self):
        """N2: Mit E-Mail-Versand nimmt auch das Ändern des Benutzernamens kein @ (wie Neu anlegen), sonst wiche man der Bestätigung aus;
        die Ablehnung zählt gegen Durchprobieren."""
        self.mit_mail("anna")
        status, _, text = self.anfrage("POST", "/anmeldedienst/benutzer", {"benutzer": "frei@example.org"}, GLEICH, sitzung=self.anmelden("anna"))
        self.assertEqual((status, anmeldedienst.json.loads(text)["fehler"]), (400, anmeldedienst.TEXT_BENUTZER_OHNE_AT))
        self.assertEqual(anmeldedienst.personen_lesen(self.liste)[0]["benutzer"], "anna")
        self.assertEqual(len(self.pf.sperre_neu_fehler.eintraege), 1)

    def test_gestoerter_versand_keine_adresse_ohne_bestaetigung(self):
        """A4: Versand eingetragen, aber gestört (Schlüssel weg): Weder eine neue Adresse noch ein Benutzername mit @ gilt ohne Bestätigung;
        503 mit TEXT_MAIL_GESTOERT_AENDERN, nichts geändert. Leer nimmt die Adresse weiter sofort weg."""
        self.mit_mail("anna")
        anmeldedienst.mail_setzen(self.liste, self.ids["anna"], "anna@example.org", bestaetigt=True)
        os.remove(os.path.join(os.path.dirname(self.liste), anmeldedienst.SMTP_SCHLUESSEL_DATEI))
        sitzung = self.anmelden("anna")
        self.assertEqual(self.aendern(sitzung, "fremd@example.org"), (503, {"fehler": anmeldedienst.TEXT_MAIL_GESTOERT_AENDERN}))
        status, _, text = self.anfrage("POST", "/anmeldedienst/benutzer", {"benutzer": "fremd2@example.org"}, GLEICH, sitzung=sitzung)
        self.assertEqual((status, anmeldedienst.json.loads(text)["fehler"]), (503, anmeldedienst.TEXT_MAIL_GESTOERT_AENDERN))
        anna = anmeldedienst.personen_lesen(self.liste)[0]
        self.assertEqual((anna["benutzer"], anna["mail"], "mail_neu" in anna), ("anna", "anna@example.org", False))
        self.assertEqual(self.aendern(sitzung, ""), (200, {"ok": True, "mail": ""}))

    def test_mail_neu_ohne_anzeigename(self):
        """Auch die Mail an eine neue eigene Adresse nennt den Anzeigenamen nicht."""
        self.mit_mail("anna")
        anmeldedienst.name_setzen(self.liste, self.ids["anna"], "Gewinn abholen")
        self.aendern(self.anmelden("anna"), "neu@example.org")
        (m,) = self.mails()
        self.assertNotIn("Gewinn", m.get_content())

    def test_vergebene_adresse_verraet_nichts(self):
        """Vergebene und freie Adresse: dieselbe Antwort (keine Aufzählung über /anmeldedienst/mail), Mail nur an die freie; der Link zur vergebenen
        Adresse wäre ohnehin ungültig, sie bleibt bei ihrer Person."""
        self.mit_mail("anna", "ben", "cleo")
        anmeldedienst.mail_setzen(self.liste, self.ids["ben"], "ben@example.org")
        vergeben = self.aendern(self.anmelden("anna"), "ben@example.org")
        frei = self.aendern(self.anmelden("cleo"), "frei@example.org")
        self.assertEqual(vergeben, (200, {"ok": True, "mail": "", "ausstehend": "ben@example.org"}))
        self.assertEqual(frei, (200, {"ok": True, "mail": "", "ausstehend": "frei@example.org"}))
        self.assertEqual([m["To"] for m in self.mails()], ["frei@example.org"])
        self.assertEqual(self.aendern(self.anmelden("anna"), "ben2@example.org")[0], 429)   # die Sperre gilt auch nach einer vergebenen Adresse

    def test_ungueltige_adresse(self):
        """Eine Adresse ohne gültige Form: 400, keine Mail."""
        self.mit_mail("anna")
        self.assertEqual(self.aendern(self.anmelden("anna"), "keine-adresse")[0], 400)
        self.assertEqual(self.mails(), [])

    def test_gesperrt_bestaetigt_nicht(self):
        """Wird die Person nach dem Ändern gesperrt, gilt der Link an die neue Adresse nicht (Seite und Knopf 400), die Adresse bleibt aus."""
        self.mit_mail("anna", "ben")
        self.aendern(self.anmelden("ben"), "neu@example.org")
        _, token = self.link(self.mails()[0])
        anmeldedienst.sperre_setzen(self.liste, self.ids["ben"], True)
        self.assertEqual(self.anfrage("GET", f"/bestaetigen?t={token}")[0], 400)
        self.assertEqual(self.formular("/bestaetigen", {"t": token, "passwort": passwort("ben")})[0], 400)
        with self.assertRaises(anmeldedienst.Ungueltig):
            anmeldedienst.mail_neu_bestaetigen(self.liste, token)
        self.assertNotIn("mail", anmeldedienst.personen_lesen(self.liste)[1])


class OhneSmtpMailAendernTest(KleinBasis):
    """Ohne E-Mail-Versand gilt eine selbst gesetzte Adresse sofort (wie N14), aber nicht als bestätigt."""

    def test_sofort_unbestaetigt(self):
        """Die Adresse steht sofort in der Liste, ohne Merker mail_bestaetigt."""
        self.anmeldedienst_starten("anna")
        sitzung = self.anmelden("anna")
        status, _, _ = self.anfrage("POST", "/anmeldedienst/mail", {"mail": "anna@example.org"}, GLEICH, sitzung=sitzung)
        self.assertEqual(status, 200)
        anna = anmeldedienst.personen_lesen(self.liste)[0]
        self.assertEqual((anna["mail"], anna.get("mail_bestaetigt")), ("anna@example.org", None))


class AdminMailTest(MailBasis):
    """Verwaltung: Zustand des Versands und Test-Mail an die eigene bestätigte Adresse; nie das Passwort."""

    def admin_sitzung(self):
        """anna ist Admin mit bestätigter Adresse, ben ohne Admin-Recht -> Sitzung von anna."""
        self.mit_mail("anna", "ben")
        anmeldedienst.mail_setzen(self.liste, self.ids["anna"], "anna@example.org", bestaetigt=True)
        return self.anmelden("anna")

    def test_zustand_in_der_liste(self):
        """/anmeldedienst/personen nennt mail_versand und je Person mail_bestaetigt."""
        _, _, text = self.anfrage("GET", "/anmeldedienst/personen", kopf=GLEICH, sitzung=self.admin_sitzung())
        d = anmeldedienst.json.loads(text)
        self.assertTrue(d["mail_versand"])
        self.assertEqual({p["benutzer"]: p["mail_bestaetigt"] for p in d["personen"]}, {"anna": True, "ben": False})
        self.assertNotIn(GEHEIM, text.decode())

    def test_test_mail_an_sich_selbst(self):
        """Die Test-Mail geht an die eigene Adresse; ohne Admin-Recht 403."""
        sitzung = self.admin_sitzung()
        status, _, _ = self.anfrage("POST", "/anmeldedienst/admin/test-mail", {}, GLEICH, sitzung=sitzung)
        self.assertEqual(status, 200)
        self.assertEqual([m["To"] for m in self.mails()], ["anna@example.org"])
        status, _, _ = self.anfrage("POST", "/anmeldedienst/admin/test-mail", {}, GLEICH, sitzung=self.anmelden("ben"))
        self.assertEqual(status, 403)

    def test_admin_setzt_adresse_mit_versand(self):
        """Auch mit E-Mail-Versand setzt ein Admin die Adresse einer Person sofort; sie gilt als bestätigt."""
        sitzung = self.admin_sitzung()
        status, _, text = self.anfrage("POST", "/anmeldedienst/admin/mail", {"id": self.ids["ben"], "mail": "ben@example.org"}, GLEICH, sitzung=sitzung)
        self.assertEqual(status, 200, text)
        ben = next(p for p in anmeldedienst.personen_lesen(self.liste) if p["benutzer"] == "ben")
        self.assertEqual((ben["mail"], ben.get("mail_bestaetigt")), ("ben@example.org", True))

    def test_test_mail_scheitert_sichtbar(self):
        """Nimmt der Server die Mail nicht an, meldet die Antwort das (ohne Einzelheiten des Servers)."""
        sitzung = self.admin_sitzung()
        with mock.patch.object(anmeldedienst.anmelde_mail, "mail_senden", return_value=False):
            status, _, text = self.anfrage("POST", "/anmeldedienst/admin/test-mail", {}, GLEICH, sitzung=sitzung)
        self.assertEqual((status, anmeldedienst.json.loads(text)["fehler"]), (502, anmeldedienst.TEXT_TESTMAIL_FEHLER))


class EinrichtungRouteTest(MailBasis):
    """N15c: Die Verwaltung richtet den Versand selbst ein (POST /anmeldedienst/admin/smtp …); wirkt sofort ohne Neustart, Passwort nur schreibbar."""

    def admin_ohne_versand(self):
        """anna ist Admin mit bestätigter Adresse, Versand noch nicht eingerichtet -> Sitzung von anna."""
        self.anmeldedienst_starten("anna", "ben")
        anmeldedienst.mail_setzen(self.liste, self.ids["anna"], "anna@example.org", bestaetigt=True)
        return self.anmelden("anna")

    def senden(self, sitzung, weg="/anmeldedienst/admin/smtp", daten=None):
        """POST an einen Weg der Einrichtung -> (Status, Antwort als dict, Text)."""
        status, _, text = self.anfrage("POST", weg, eingabe() if daten is None else daten, GLEICH, sitzung=sitzung)
        return status, anmeldedienst.json.loads(text), text.decode()

    def liste_lesen(self, sitzung) -> dict:
        """GET /anmeldedienst/personen als dict."""
        return anmeldedienst.json.loads(self.anfrage("GET", "/anmeldedienst/personen", kopf=GLEICH, sitzung=sitzung)[2])

    def test_speichern_wirkt_sofort_und_ausschalten(self):
        """Speichern: sofort Versand (Test-Mail kommt an), ohne Neustart; Ausschalten: sofort wie ohne SMTP."""
        sitzung = self.admin_ohne_versand()
        self.assertFalse(self.liste_lesen(sitzung)["mail_versand"])
        status, d, text = self.senden(sitzung)
        self.assertEqual(status, 200, text)
        self.assertEqual((d["smtp"]["passwort_gesetzt"], d["smtp"]["host"]), (True, "smtp.example.org"))
        self.assertNotIn(GEHEIM, text)
        liste = self.liste_lesen(sitzung)
        self.assertTrue(liste["mail_versand"])
        self.assertTrue(liste["smtp"]["passwort_gesetzt"])
        self.assertEqual(self.senden(sitzung, "/anmeldedienst/admin/test-mail", {})[0], 200)
        self.assertEqual([m["To"] for m in self.mails()], ["anna@example.org"])
        self.assertEqual(self.senden(sitzung, "/anmeldedienst/admin/smtp/aus", {})[0], 200)
        self.assertFalse(self.liste_lesen(sitzung)["mail_versand"])
        self.assertEqual(self.senden(sitzung, "/anmeldedienst/admin/test-mail", {})[1]["fehler"], anmeldedienst.TEXT_KEIN_VERSAND)
        self.assertNotIn("passwort-vergessen", self.anfrage("GET", "/anmelden")[2].decode())

    def test_passwort_nie_sichtbar(self):
        """Weder Antwort, Liste, Personenliste, Protokoll noch eine Datei im Datenordner enthält das Passwort im Klartext."""
        ausgabe = io.StringIO()
        with redirect_stdout(ausgabe):
            sitzung = self.admin_ohne_versand()
            antworten = [self.senden(sitzung)[2], self.senden(sitzung, daten=eingabe(passwort=""))[2],
                         self.anfrage("GET", "/anmeldedienst/personen", kopf=GLEICH, sitzung=sitzung)[2].decode()]
            self.senden(sitzung, "/anmeldedienst/admin/test-mail", {})
            self.mails()
        ordner = os.path.dirname(self.liste)
        dateien = [dateitext(os.path.join(ordner, n)) for n in os.listdir(ordner) if os.path.isfile(os.path.join(ordner, n))]
        for text in (*antworten, ausgabe.getvalue(), *dateien):
            self.assertNotIn(GEHEIM, text)
        self.assertIn(anmeldedienst.LOG_MAIL_AN.format(art="starttls", host="smtp.example.org", port=25), ausgabe.getvalue())

    def test_falsche_eingabe_400_ohne_speichern(self):
        """Host mit Schema, Port 70000, Basis mit http, CRLF im Benutzer: 400 mit klarem Text, nichts gespeichert."""
        sitzung = self.admin_ohne_versand()
        for falsch, text in (({"host": "https://smtp.example.org"}, anmeldedienst.TEXT_SMTP_HOST), ({"port": 70000}, anmeldedienst.TEXT_SMTP_PORT),
                             ({"basis": "http://zeit.example.org"}, anmeldedienst.TEXT_BASIS),
                             ({"benutzer": "a@example.org\r\nRCPT TO:<b@example.org>"}, anmeldedienst.TEXT_SMTP_BENUTZER)):
            with self.subTest(falsch=falsch):
                status, d, _ = self.senden(sitzung, daten={**eingabe(), **falsch})
                self.assertEqual((status, d["fehler"]), (400, text))
        self.assertFalse(os.path.exists(os.path.join(os.path.dirname(self.liste), anmeldedienst.SMTP_DATEI)))

    def test_passwort_entfernen(self):
        """Eigener Knopf „Passwort entfernen“: danach Passwort gesetzt: nein, Versand bleibt eingerichtet."""
        sitzung = self.admin_ohne_versand()
        self.senden(sitzung)
        status, d, _ = self.senden(sitzung, "/anmeldedienst/admin/smtp/passwort-entfernen", {})
        self.assertEqual((status, d["smtp"]["passwort_gesetzt"]), (200, False))
        self.assertTrue(self.liste_lesen(sitzung)["mail_versand"])

    def test_kaputte_datei_wie_ohne_smtp_mit_protokoll(self):
        """Wird smtp.json im Betrieb unlesbar: kein Versand, die Verwaltung zeigt den Grund, das Protokoll eine Zeile ohne Interna."""
        sitzung = self.admin_ohne_versand()
        self.senden(sitzung)
        with open(os.path.join(os.path.dirname(self.liste), anmeldedienst.SMTP_DATEI), "w", encoding="utf-8") as f:
            f.write("{kaputt")
        ausgabe = io.StringIO()
        with redirect_stdout(ausgabe):
            liste = self.liste_lesen(sitzung)
        self.assertFalse(liste["mail_versand"])
        self.assertEqual(liste["smtp"]["fehler"], anmeldedienst.TEXT_SMTP_DATEI_KAPUTT)
        self.assertIn(anmeldedienst.LOG_SMTP_KAPUTT.format(grund=anmeldedienst.TEXT_SMTP_DATEI_KAPUTT), ausgabe.getvalue())
        self.assertNotIn("Traceback", ausgabe.getvalue())

    def test_test_mail_begrenzt(self):
        """Die Test-Mail geht höchstens einmal je TESTMAIL_ABSTAND je Admin (429 mit klarem Text)."""
        sitzung = self.admin_ohne_versand()
        self.senden(sitzung)
        self.assertEqual(self.senden(sitzung, "/anmeldedienst/admin/test-mail", {})[0], 200)
        status, d, _ = self.senden(sitzung, "/anmeldedienst/admin/test-mail", {})
        self.assertEqual((status, d["fehler"]), (429, anmeldedienst.TEXT_TESTMAIL_WARTEN))
        self.assertEqual(len(self.mails()), 1)


class OhneSmtpAdminTest(KleinBasis):
    """Ohne Versand: mail_versand false, die Test-Mail lehnt ab."""

    def test_nicht_eingerichtet(self):
        """Liste mit mail_versand false; Test-Mail 400."""
        self.anmeldedienst_starten("anna")
        sitzung = self.anmelden("anna")
        _, _, text = self.anfrage("GET", "/anmeldedienst/personen", kopf=GLEICH, sitzung=sitzung)
        self.assertFalse(anmeldedienst.json.loads(text)["mail_versand"])
        status, _, text = self.anfrage("POST", "/anmeldedienst/admin/test-mail", {}, GLEICH, sitzung=sitzung)
        self.assertEqual((status, anmeldedienst.json.loads(text)["fehler"]), (400, anmeldedienst.TEXT_KEIN_VERSAND))


class OhneSmtpTest(KleinBasis):
    """Ohne eingetragenen SMTP-Server bleibt alles wie vorher: kein Link „Passwort vergessen“, die neuen Wege gibt es nicht."""

    def test_keine_mail_wege(self):
        """Anmeldeseite ohne Link; /passwort-vergessen, /zuruecksetzen und /bestaetigen leiten zur Anmeldung."""
        self.anmeldedienst_starten("anna")
        _, _, seite = self.anfrage("GET", "/anmelden")
        self.assertNotIn("passwort-vergessen", seite.decode())
        for pfad in ("/passwort-vergessen", "/zuruecksetzen?t=" + "A" * 43, "/bestaetigen?t=" + "A" * 43):
            with self.subTest(pfad=pfad):
                status, kopf, _ = self.anfrage("GET", pfad)
                self.assertEqual((status, dict(kopf).get("Location")), (303, "/anmelden"))
        self.assertEqual(self.anfrage("POST", "/passwort-vergessen", b"benutzer=anna", {**GLEICH, "Content-Type": FORMULAR})[0], 404)

    def test_alte_liste_ohne_neue_felder(self):
        """Eine Liste von vor N15 (ohne mail_bestaetigt, ohne ausstehend) wird gelesen und angemeldet wie bisher."""
        self.anlegen("anna", mail="anna@example.org")
        self.anmeldedienst_starten()
        self.assertNotIn("ausstehend", anmeldedienst.liste_lesen(self.liste))
        self.assertIsNotNone(self.anmelden("anna@example.org", passwort("anna")))


VORLAGEN_IDS = {"gmail", "outlook", "m365", "icloud", "gmx", "webde", "tonline", "ionos", "strato", "mailboxorg", "yahoo", "freenet"}


def vorlage(**werte) -> dict:
    """Eine gültige eigene Vorlage, einzelne Felder überschrieben."""
    return {"id": "firma", "name": "Firma", "host": "smtp.example.org", "port": 465, "verschluesselung": "ssl", **werte}


class SmtpVorlagenTest(unittest.TestCase):
    """N15b: Vorlagen für gängige Anbieter (mitgeliefert, anmeldedienst/smtp_vorlagen.json) und eigene im Datenordner (gleiche Form, ergänzt oder
    überschreibt per id). Eine kaputte eigene Datei meldet sich im Protokoll; die mitgelieferten gelten weiter."""

    def laden(self, eigene=None, roh=None) -> tuple:
        """smtp_vorlagen mit einem Datenordner, darin optional eigene Vorlagen (Liste) oder roher Text -> (Vorlagen, Protokoll)."""
        ordner = self.enterContext(_tmp())
        if eigene is not None or roh is not None:
            with open(os.path.join(ordner, anmeldedienst.SMTP_VORLAGEN_DATEI), "w", encoding="utf-8") as f:
                f.write(roh if roh is not None else anmeldedienst.json.dumps({"vorlagen": eigene}))
        ausgabe = io.StringIO()
        with redirect_stdout(ausgabe):
            return anmeldedienst.smtp_vorlagen(ordner), ausgabe.getvalue()

    def test_mitgelieferte(self):
        """Die mitgelieferte Datei: 12 Anbieter, alle geprüft; Outlook.com und Microsoft 365 nicht nutzbar, mit Grund. Kein Protokoll."""
        vorlagen, protokoll = self.laden()
        self.assertEqual(protokoll, "")
        self.assertEqual({v["id"] for v in vorlagen}, VORLAGEN_IDS)
        nicht = {v["id"]: v["hinweis"] for v in vorlagen if not v["nutzbar"]}
        self.assertEqual(set(nicht), {"outlook", "m365"})
        self.assertTrue(all(nicht.values()))
        gmail = next(v for v in vorlagen if v["id"] == "gmail")
        self.assertEqual((gmail["host"], gmail["port"], gmail["verschluesselung"]), ("smtp.gmail.com", 465, "ssl"))
        self.assertEqual(set(gmail), {"id", "name", "host", "port", "verschluesselung", "benutzer", "hinweis", "nutzbar"})

    def test_eigene_ergaenzen_und_ueberschreiben(self):
        """Eigene Vorlagen ergänzen die Liste (hinten) oder ersetzen eine mitgelieferte mit derselben id; nutzbar gilt ohne Angabe."""
        vorlagen, protokoll = self.laden([vorlage(), vorlage(id="gmail", name="Gmail (Firma)", host="smtp.example.net", port=587, verschluesselung="starttls")])
        self.assertEqual(protokoll, "")
        self.assertEqual(len(vorlagen), len(VORLAGEN_IDS) + 1)
        self.assertEqual(vorlagen[-1]["id"], "firma")
        self.assertTrue(vorlagen[-1]["nutzbar"])
        gmail = next(v for v in vorlagen if v["id"] == "gmail")
        self.assertEqual((gmail["name"], gmail["host"], gmail["port"], gmail["verschluesselung"]), ("Gmail (Firma)", "smtp.example.net", 587, "starttls"))

    def test_kaputte_eigene_datei(self):
        """Kaputtes JSON oder ein ungültiger Eintrag: eine Zeile im Protokoll (ohne Inhalt der Datei), nur die mitgelieferten gelten."""
        mitgeliefert, _ = self.laden()
        faelle = {"json": "{kaputt", "keine liste": anmeldedienst.json.dumps({"vorlagen": {}}), "kein objekt": "[]"}
        falsch = [vorlage(port=0), vorlage(port=65536), vorlage(port="465"), vorlage(port=True), vorlage(verschluesselung="keine"),
                  vorlage(host="smtp://smtp.example.org"), vorlage(host="smtp.example.org/pfad"), vorlage(host="smtp.example .org"),
                  vorlage(host="smtp.example.org\r\nX: 1"), vorlage(host=""), vorlage(name=""), vorlage(name="x" * 81), vorlage(id="Gross"),
                  vorlage(id=""), vorlage(nutzbar="ja"), vorlage(hinweis="x" * 301), vorlage(benutzer=1), "kein objekt"]
        faelle.update({f"eintrag {i}": anmeldedienst.json.dumps({"vorlagen": [vorlage(id="gut"), v]}) for i, v in enumerate(falsch)})
        for fall, roh in faelle.items():
            with self.subTest(fall=fall):
                vorlagen, protokoll = self.laden(roh=roh)
                self.assertEqual(vorlagen, mitgeliefert)
                self.assertEqual(protokoll.count("\n"), 1, protokoll)
                self.assertIn(anmeldedienst.SMTP_VORLAGEN_DATEI, protokoll)
                self.assertNotIn("x" * 81, protokoll)

    def test_ohne_mitgelieferte_datei(self):
        """Fehlt die mitgelieferte Datei, startet der Dienst trotzdem (Protokoll, nur eigene Vorlagen)."""
        with mock.patch.object(anmeldedienst.anmelde_mail, "SMTP_VORLAGEN_MITGELIEFERT", os.path.join(self.enterContext(_tmp()), "fehlt.json")):
            vorlagen, protokoll = self.laden([vorlage()])
        self.assertEqual([v["id"] for v in vorlagen], ["firma"])
        self.assertIn("fehlt.json", protokoll)


class SmtpVorlagenAdminTest(KleinBasis):
    """Die Verwaltung bekommt die Vorlagen mit der Liste (auch ohne Versand: dann braucht der Admin sie zum Einrichten); andere bekommen 403."""

    def test_vorlagen_in_der_liste(self):
        """GET /anmeldedienst/personen als Admin: smtp_vorlagen mit allen Anbietern; ohne Admin-Recht 403 wie bisher."""
        self.anmeldedienst_starten("anna", "ben")
        status, _, text = self.anfrage("GET", "/anmeldedienst/personen", kopf=GLEICH, sitzung=self.anmelden("anna"))
        self.assertEqual(status, 200)
        self.assertEqual({v["id"] for v in anmeldedienst.json.loads(text)["smtp_vorlagen"]}, VORLAGEN_IDS)
        self.assertEqual(self.anfrage("GET", "/anmeldedienst/personen", kopf=GLEICH, sitzung=self.anmelden("ben"))[0], 403)


if __name__ == "__main__":
    unittest.main()
