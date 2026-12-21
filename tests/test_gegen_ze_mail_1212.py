# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests N15 (Entscheidung des Entwicklers 12.12.2026 23:36): Bestätigungs-Mail bei der Neuregistrierung und „Passwort vergessen“ im Anmeldedienst.

Unabhängig vom Bauteam geschrieben, nur nach dem Auftrag. Angenommene Schnittstelle (aus dem Auftrag, sonst so naheliegend wie möglich):
- Einstellungen aus der Verwaltung (N15c, seit 13.12.2026 der einzige Weg): smtp_speichern(Datenordner, {host, port, verschluesselung (ssl|starttls),
  benutzer, absender, basis (nur https), passwort}) vor dem Start; die Umgebung richtet nichts mehr ein.
- POST /neu wie bisher (mit "mail"), POST /vergessen {"benutzer": Name oder Adresse}, Links /bestaetigen?t=… und /zuruecksetzen?t=…,
  POST /zuruecksetzen {"t", "passwort", "passwort2"}. Bestätigen per GET oder (gegen Vorab-Abruf durch Mail-Scanner) per POST {"t"}.
- Versand über smtplib (SMTP_SSL bzw. SMTP + starttls); Tests ersetzen beide Klassen durch eine Attrappe, die nur mitschreibt.
Keine echten Mails, keine echten Adressen oder Server: nur example.org und 127.0.0.1."""
import glob
import hashlib
import io
import os
import re
import smtplib
import socket
import socketserver
import ssl
import threading
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from tests.test_anmeldedienst import GLEICH, KleinBasis, anmeldedienst, passwort
from tests.vorlage import SERVER_TAKT  # noqa: E402

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASIS = "https://zeit.example.org"
SMTP_ADRESSE = "198.51.100.25"                            # Dokumentations-Adresse (RFC 5737), zu der smtp.example.org im Test „aufgelöst“ wird
SMTP_GEHEIM = "smtp-testgeheimnis-7f3a"                   # Testwert, darf nirgends auftauchen
FREMDER_HOST = "boese.example.org"
LINK_BESTAETIGEN = re.compile(r"(https://[^\s/]+)/bestaetigen\?t=([A-Za-z0-9_\-]+)")
LINK_ZURUECK = re.compile(r"(https://[^\s/]+)/zuruecksetzen\?t=([A-Za-z0-9_\-]+)")
STUNDE, TAG = 3600, 86400
NEUES_PW = "Ganz-Neu-4567"
WEG_VERGESSEN = "/passwort-vergessen"                   # Name im Anmeldedienst


def einrichtung(**mehr) -> dict:
    """SMTP-Einrichtung für Tests wie aus der Verwaltung (Port egal: smtplib ist ersetzt)."""
    return {"host": "smtp.example.org", "port": 465, "benutzer": "zeit@example.org", "absender": "zeit@example.org", "verschluesselung": "ssl",
            "passwort": SMTP_GEHEIM, "basis": BASIS, **mehr}


class Postfach:
    """Attrappe für smtplib.SMTP und SMTP_SSL: schreibt Verbindungen und Nachrichten mit, verschickt nichts."""

    def __init__(self):
        """Leeres Postfach; warteschlange ist die Post des Dienstes (nach dem Start gesetzt)."""
        self.mails, self.kontexte, self.logins, self.lock, self.warteschlange = [], [], [], threading.Lock(), None

    def klasse(self, art: str):
        """Eine Ersatzklasse für smtplib.<art>, die in dieses Postfach schreibt."""
        postfach = self

        class Verbindung:
            """Ersatz für eine SMTP-Verbindung."""

            def __init__(self, host="", port=0, *a, context=None, timeout=None, **kw):
                """Merkt Art, Zeitlimit und TLS-Kontext; die Gegenstelle ist eine erlaubte Adresse (N8 prüft sie nach dem Verbinden)."""
                self.art, self.timeout = art, timeout
                self.sock = mock.Mock(getpeername=mock.Mock(return_value=(SMTP_ADRESSE, port)))
                if context is not None:
                    postfach.kontexte.append(context)

            def __enter__(self):
                """Für with."""
                return self

            def __exit__(self, *a):
                """Für with."""
                return False

            def starttls(self, context=None, **kw):
                """Merkt den TLS-Kontext."""
                postfach.kontexte.append(context)
                return (220, b"ok")

            def login(self, benutzer, pw, **kw):
                """Merkt die Anmeldung (Passwort nur für die Prüfung, dass es ankommt)."""
                postfach.logins.append((benutzer, pw))
                return (235, b"ok")

            def send_message(self, nachricht, *a, **kw):
                """Merkt die Nachricht."""
                with postfach.lock:
                    postfach.mails.append(nachricht)
                return {}

            def sendmail(self, von, an, text, *a, **kw):
                """Merkt die rohe Nachricht."""
                import email
                with postfach.lock:
                    postfach.mails.append(email.message_from_string(text if isinstance(text, str) else text.decode()))
                return {}

            def ehlo(self, *a, **kw):
                """Nichts."""
                return (250, b"ok")

            ehlo_or_helo_if_needed = ehlo
            noop = ehlo

            def quit(self):
                """Nichts."""
                return (221, b"bye")

            close = quit

        return Verbindung

    def warten(self) -> list:
        """Wartet, bis die Post alle Aufträge erledigt hat -> alle Mails. Die Wege stellen ihren Auftrag vor der Antwort ein; ein Zeitfenster
        wäre unter Last zu kurz (Mail kommt später) und für „keine Mail“ zu nachsichtig."""
        self.warteschlange.join()
        return list(self.mails)

    def ruhig(self) -> int:
        """Wie warten -> Anzahl der Mails (für „keine Mail“)."""
        return len(self.warten())


def text_von(nachricht) -> str:
    """Text einer Mail (nur Text, kein HTML)."""
    teil = nachricht.get_body(("plain",)) if hasattr(nachricht, "get_body") else nachricht
    return (teil or nachricht).get_content() if hasattr(teil or nachricht, "get_content") else str(nachricht.get_payload(decode=True), "utf-8")


class MailBasis(KleinBasis):
    """Anmeldedienst mit eingerichtetem SMTP (Umgebung) und Postfach-Attrappe statt smtplib."""

    EINRICHTUNG = None

    def setUp(self):
        """smtplib ersetzen, bevor ein Test den Dienst startet."""
        super().setUp()
        self.post = Postfach()
        self.enterContext(mock.patch.object(anmeldedienst.anmelde_mail, "_smtp_adressen", return_value=[SMTP_ADRESSE]))   # N8: keine echte Namensauflösung
        self.enterContext(mock.patch.object(smtplib, "SMTP_SSL", self.post.klasse("SMTP_SSL")))
        self.enterContext(mock.patch.object(smtplib, "SMTP", self.post.klasse("SMTP")))
        for name in ("SMTP_SSL", "SMTP"):                     # falls der Dienst die Klassen direkt eingebunden hat
            if hasattr(anmeldedienst, name):
                self.enterContext(mock.patch.object(anmeldedienst, name, getattr(self.post, "klasse")(name)))

    def anmeldedienst_starten(self, *personen, **pf_angaben):
        """Wie KleinBasis, mit der SMTP-Einrichtung aus der Verwaltung (smtp_speichern im Datenordner vor dem Start)."""
        anmeldedienst.smtp_speichern(os.path.dirname(self.liste), self.EINRICHTUNG or einrichtung())
        super().anmeldedienst_starten(*personen, **pf_angaben)
        self.post.warteschlange = self.pf.post

    def admin_starten(self, **pf_angaben):
        """Startet mit einer Admin-Person (damit Neuregistrierungen nicht die erste Person sind) und offenem „Neu anlegen“."""
        self.starten(("chef", {"admin": True}), **pf_angaben)

    def vergessen_je_gegenstelle(self, namen) -> set:
        """POST /passwort-vergessen je Name von einer eigenen Gegenstelle (über den eingetragenen Proxy 127.0.0.1) -> Menge der Antworten.
        Der Dienst begrenzt Anfragen auch je Gegenstelle mit 429; das verrät nichts über Personen, hier geht es nur um die Grenze je Person."""
        return {self.vergessen(wer, {"X-Forwarded-For": f"198.51.100.{i + 1}"}) for i, wer in enumerate(namen)}

    def registrieren(self, benutzer="anna", mail="anna@example.org", kopf=None):
        """POST /neu als JSON -> (Status, Kopfzeilen, Körper)."""
        return self.anfrage("POST", "/neu", {"benutzer": benutzer, "anzeige": benutzer.title(), "passwort": passwort(benutzer),
                                              "passwort2": passwort(benutzer), "mail": mail}, {**GLEICH, **(kopf or {})})

    def link(self, muster, nummer: int = 0):
        """(Basis, Token) aus der nummer-ten Mail."""
        mails = self.post.warten()
        self.assertGreater(len(mails), nummer, "keine Mail verschickt")
        treffer = muster.search(text_von(mails[nummer]))
        self.assertIsNotNone(treffer, "kein Link in der Mail")
        return treffer.group(1), treffer.group(2)

    def bestaetigen(self, token, benutzer="anna"):
        """Bestätigt per GET, sonst per POST {"t", "passwort"} -> Sitzungswert oder None. Der Knopf verlangt das Passwort der Anlage,
        damit eine fremde Anlage mit derselben Adresse kein Konto mit fremdem Passwort aufmacht."""
        status, kopf, _ = self.anfrage("GET", "/bestaetigen?t=" + token)
        sitzung = self.sitzung_aus(kopf)
        if sitzung or status >= 400:
            return sitzung
        _, kopf, _ = self.anfrage("POST", "/bestaetigen", {"t": token, "passwort": passwort(benutzer)}, GLEICH)
        return self.sitzung_aus(kopf)

    def bestaetigte_person(self, benutzer="anna"):
        """Registriert und bestätigt eine Person; Postfach danach leer -> Sitzungswert."""
        self.registrieren(benutzer, benutzer + "@example.org")
        sitzung = self.bestaetigen(self.link(LINK_BESTAETIGEN)[1], benutzer)
        self.assertTrue(sitzung, "Bestätigung meldet nicht an")
        self.post.mails.clear()
        return sitzung

    def vergessen(self, wer, kopf=None):
        """POST /vergessen -> (Status, Körper)."""
        status, _, koerper = self.anfrage("POST", WEG_VERGESSEN, {"benutzer": wer}, {**GLEICH, **(kopf or {})})
        return status, koerper

    def zuruecksetzen(self, token, pw=NEUES_PW, pw2=None):
        """POST /zuruecksetzen -> Status."""
        return self.anfrage("POST", "/zuruecksetzen", {"t": token, "passwort": pw, "passwort2": pw2 or pw}, GLEICH)[0]

    def dateien_text(self) -> str:
        """Inhalt aller Dateien im Ordner des Anmeldedienstes (Personenliste, Sitzungen, Sperren)."""
        teile = []
        for pfad in glob.glob(os.path.join(os.path.dirname(self.liste), "**", "*"), recursive=True):
            if os.path.isfile(pfad):
                with open(pfad, encoding="utf-8", errors="replace") as f:
                    teile.append(f.read())
        return "\n".join(teile)


def uhr_vor(sekunden: float):
    """Stellt time.time für alle Fäden um sekunden vor (Ablauf von Links)."""
    echt = time.time
    return mock.patch.object(time, "time", lambda: echt() + sekunden)


class Registrierung(MailBasis):
    """Neuregistrierung mit SMTP: Konto erst nach Klick aktiv, Link einmalig, 24 h gültig, keine Aufzählung."""

    def test_registrieren_meldet_nicht_an_und_schickt_link(self):
        self.admin_starten()
        status, kopf, _ = self.registrieren()
        self.assertLess(status, 400)
        self.assertIsNone(self.sitzung_aus(kopf), "unbestätigtes Konto darf nicht angemeldet sein")
        basis, token = self.link(LINK_BESTAETIGEN)
        self.assertEqual(basis, BASIS)
        self.assertGreaterEqual(len(token), 40)                # token_urlsafe(32)

    def test_unbestaetigt_nicht_anmeldbar_wie_falsches_passwort(self):
        self.admin_starten()
        self.registrieren()
        self.post.warten()
        unbestaetigt = self.anfrage("POST", "/anmelden", {"benutzer": "anna", "passwort": passwort("anna")}, GLEICH)
        unbekannt = self.anfrage("POST", "/anmelden", {"benutzer": "niemand", "passwort": passwort("anna")}, GLEICH)
        self.assertIsNone(self.sitzung_aus(unbestaetigt[1]))
        self.assertEqual((unbestaetigt[0], unbestaetigt[2]), (unbekannt[0], unbekannt[2]))

    def test_klick_aktiviert_und_meldet_an_link_einmalig(self):
        self.admin_starten()
        self.registrieren()
        token = self.link(LINK_BESTAETIGEN)[1]
        self.assertTrue(self.bestaetigen(token))
        self.assertTrue(self.anmelden("anna"))
        self.assertIsNone(self.bestaetigen(token), "Link darf nur einmal gelten")

    def test_falscher_token_meldet_nicht_an_und_ohne_echo(self):
        self.admin_starten()
        falsch = "x" * 43 + "<script>"
        status, kopf, koerper = self.anfrage("GET", "/bestaetigen?t=" + falsch)
        self.assertIsNone(self.sitzung_aus(kopf))
        self.assertNotIn(b"<script>", koerper)
        self.assertNotIn(b"Traceback", koerper)

    def test_link_nach_24_stunden_abgelaufen_davor_gueltig(self):
        self.admin_starten()
        self.registrieren("anna")
        self.registrieren("ben", "ben@example.org")
        alt = self.link(LINK_BESTAETIGEN, 0)[1]
        knapp = self.link(LINK_BESTAETIGEN, 1)[1]
        with uhr_vor(TAG - 120):
            self.assertTrue(self.bestaetigen(knapp, "ben"), "kurz vor 24 h noch gültig")
        with uhr_vor(TAG + 60):
            self.assertIsNone(self.bestaetigen(alt), "nach 24 h abgelaufen")

    def test_abgelaufenes_unbestaetigtes_konto_wird_entfernt_name_wieder_frei(self):
        self.admin_starten()
        self.registrieren()
        self.post.warten()
        with uhr_vor(TAG + STUNDE):
            self.registrieren()
            self.assertEqual(len(self.post.warten()), 2, "Name nach Ablauf wieder frei")
        liste = anmeldedienst.liste_lesen(self.liste)
        self.assertEqual(sum(p["benutzer"] == "anna" for p in liste["personen"] + liste.get(anmeldedienst.AUSSTEHEND, [])), 1)

    def test_antwort_gleich_ob_adresse_vergeben_oder_neu(self):
        self.admin_starten()
        self.bestaetigte_person("anna")
        neu = self.registrieren("ben", "ben@example.org")
        doppelt = self.registrieren("carla", "anna@example.org")
        self.assertEqual(neu[0], doppelt[0])
        self.assertEqual(neu[2].replace(b"ben@example.org", b"X"), doppelt[2].replace(b"anna@example.org", b"X"))
        self.assertEqual(self.post.ruhig(), 1, "an eine vergebene Adresse keine Mail")

    def test_erneut_senden_hoechstens_alle_5_minuten(self):
        self.admin_starten()
        self.registrieren()
        self.post.warten()
        self.registrieren()
        self.assertEqual(self.post.ruhig(), 1)
        with uhr_vor(5 * 60 + 5):
            self.registrieren()
            self.assertEqual(len(self.post.warten()), 2)

    def test_link_ignoriert_host_kopf(self):
        self.admin_starten()
        self.assertGreaterEqual(self.registrieren(kopf={"Host": FREMDER_HOST})[0], 400, "fremder Host wird abgewiesen")
        self.registrieren(kopf={"X-Forwarded-Host": FREMDER_HOST})
        mails = self.post.warten()
        self.assertTrue(mails, "keine Mail verschickt")
        self.assertNotIn(FREMDER_HOST, text_von(mails[0]))
        self.assertEqual(self.link(LINK_BESTAETIGEN)[0], BASIS)

    def test_kopfzeilen_injektion_abgewiesen(self):
        self.admin_starten()
        status, _, _ = self.registrieren(mail="anna@example.org\r\nBcc: opfer@example.org")
        mails = self.post.warten() if status < 400 else []
        self.assertTrue(status >= 400 or all("opfer" not in str(m.get("Bcc", "")) + str(m.get("To", "")) for m in mails))
        self.assertEqual([m for m in self.post.mails if "Bcc" in m], [])

    def test_mail_nur_text_deutsch_an_die_adresse(self):
        self.admin_starten()
        self.registrieren()
        mails = self.post.warten()
        self.assertTrue(mails, "keine Mail verschickt")
        mail = mails[0]
        self.assertEqual(mail["To"], "anna@example.org")
        self.assertEqual(mail["From"], "zeit@example.org")
        self.assertFalse(any(t.get_content_type() == "text/html" for t in mail.walk()))

    def test_token_nur_als_hash_gespeichert(self):
        self.admin_starten()
        self.registrieren()
        token = self.link(LINK_BESTAETIGEN)[1]
        inhalt = self.dateien_text()
        self.assertNotIn(token, inhalt)
        self.assertIn(hashlib.sha256(token.encode()).hexdigest(), inhalt)


class PasswortVergessen(MailBasis):
    """„Passwort vergessen“: gleiche Antwort, Link 60 min, einmalig, Sitzungen und alte Links danach ungültig, begrenzt."""

    def test_anmeldeseite_zeigt_link_vergessen(self):
        self.admin_starten()
        self.assertIn(b"vergessen", self.anfrage("GET", "/anmelden")[2].lower())

    def test_antwort_immer_gleich_mail_nur_an_bestaetigte(self):
        self.admin_starten(proxy="127.0.0.1")
        self.bestaetigte_person("anna")
        antworten = self.vergessen_je_gegenstelle(("anna", "niemand", "chef", "anna@example.org", "keiner@example.org"))
        self.assertEqual(len(antworten), 1, antworten)
        self.assertEqual(len(self.post.warten()), 2, "nur anna (zweimal), chef hat keine Mail")
        self.assertEqual({m["To"] for m in self.post.mails}, {"anna@example.org"})

    def test_zuruecksetzen_neues_passwort_alte_sitzung_ungueltig(self):
        self.admin_starten()
        alt = self.bestaetigte_person("anna")
        self.vergessen("anna")
        token = self.link(LINK_ZURUECK)[1]
        self.assertEqual(self.zuruecksetzen(token), 200)
        self.assertIsNone(self.anmelden("anna"), "altes Passwort gilt nicht mehr")
        self.assertTrue(self.anmelden("anna", NEUES_PW))
        status, kopf, _ = self.anfrage("GET", "/anmeldedienst/geraete", sitzung=alt)
        self.assertIn(status, (302, 303, 401), "alte Sitzung muss ungültig sein")

    def test_link_einmalig_und_alte_links_nach_wechsel_ungueltig(self):
        self.admin_starten()
        self.bestaetigte_person("anna")
        self.vergessen("anna")
        self.vergessen("anna")
        erster, zweiter = self.link(LINK_ZURUECK, 0)[1], self.link(LINK_ZURUECK, 1)[1]
        self.assertEqual(self.zuruecksetzen(zweiter), 200)
        self.assertGreaterEqual(self.zuruecksetzen(zweiter, "noch-neuer-789"), 400)
        self.assertGreaterEqual(self.zuruecksetzen(erster, "noch-neuer-789"), 400)
        self.assertTrue(self.anmelden("anna", NEUES_PW))

    def test_link_nach_60_minuten_abgelaufen(self):
        self.admin_starten()
        self.bestaetigte_person("anna")
        self.vergessen("anna")
        token = self.link(LINK_ZURUECK)[1]
        with uhr_vor(STUNDE + 60):
            self.assertGreaterEqual(self.zuruecksetzen(token), 400)
        self.assertTrue(self.anmelden("anna"))

    def test_passwortregeln_gelten(self):
        self.admin_starten()
        self.bestaetigte_person("anna")
        self.vergessen("anna")
        token = self.link(LINK_ZURUECK)[1]
        self.assertEqual(self.zuruecksetzen(token, "", ""), 400)
        self.assertEqual(self.zuruecksetzen(token, NEUES_PW, "anders-456"), 400)
        self.assertEqual(self.zuruecksetzen(token), 200, "Fehlversuch verbraucht den Link nicht")

    def test_hoechstens_drei_anfragen_je_stunde_und_person(self):
        """Seit N5 gelten höchstens ZURUECKSETZEN_LINKS (2) Links zugleich: mehr Mails gehen nicht hinaus, auch unter der Stundengrenze von 3."""
        self.admin_starten(proxy="127.0.0.1")
        self.bestaetigte_person("anna")
        antworten = self.vergessen_je_gegenstelle(("anna", "anna@example.org", "anna", "anna", "anna@example.org"))
        self.assertEqual(len(antworten), 1, "Begrenzung darf sich nicht verraten")
        self.assertEqual(self.post.ruhig(), anmeldedienst.ZURUECKSETZEN_LINKS)

    def test_gesperrte_person_bekommt_keine_mail(self):
        self.admin_starten()
        self.bestaetigte_person("anna")
        kennung = next(p["kennung"] for p in anmeldedienst.liste_lesen(self.liste)["personen"] if p["benutzer"] == "anna")
        anmeldedienst.liste_schreiben(self.liste, {**anmeldedienst.liste_lesen(self.liste), "personen": [
            {**p, "gesperrt": True} if p["kennung"] == kennung else p for p in anmeldedienst.liste_lesen(self.liste)["personen"]]})
        self.vergessen("anna")
        self.assertEqual(self.post.ruhig(), 0)

    def test_durchprobieren_von_token_wird_gesperrt(self):
        self.admin_starten()
        stati = [self.zuruecksetzen("falsch%02d" % i + "x" * 37) for i in range(40)]
        self.assertIn(429, stati)

    def test_schreibwege_nur_von_eigener_seite(self):
        self.admin_starten()
        fremd = self.anfrage("POST", WEG_VERGESSEN, {"benutzer": "anna"}, {"Sec-Fetch-Site": "cross-site"})[0]
        # Die Seiten des Anmeldedienstes schicken Formulare (ohne JavaScript); ein Formular gilt nur von der eigenen Seite.
        fremdes_formular = self.anfrage("POST", WEG_VERGESSEN, b"benutzer=anna", {"Origin": "https://" + FREMDER_HOST,
                                                                                    "Content-Type": "application/x-www-form-urlencoded"})[0]
        self.assertEqual(fremd, 403)
        self.assertEqual(fremdes_formular, 403)
        self.assertEqual(self.post.ruhig(), 0)

    def test_null_und_ueberlange_eingaben_ohne_absturz(self):
        self.admin_starten()
        for wert in ("", None, 0, "a" * 5000, ["anna"]):
            status, koerper = self.anfrage("POST", WEG_VERGESSEN, {"benutzer": wert}, GLEICH)[0::2]
            self.assertLess(status, 500, wert)
            self.assertNotIn(b"Traceback", koerper)


class MailAendern(MailBasis):
    """Mail-Adresse ändern: neue Adresse gilt erst nach dem Bestätigungslink."""

    def test_neue_adresse_erst_nach_bestaetigung(self):
        self.admin_starten()
        sitzung = self.bestaetigte_person("anna")
        self.anfrage("POST", "/anmeldedienst/mail", {"mail": "neu@example.org"}, GLEICH, sitzung=sitzung)
        mails = self.post.warten()
        self.assertTrue(mails, "keine Mail an die neue Adresse")
        self.assertEqual(mails[0]["To"], "neu@example.org")
        self.assertIsNone(self.anmelden("neu@example.org", passwort("anna")), "noch nicht bestätigt")
        self.assertTrue(self.anmelden("anna@example.org", passwort("anna")), "alte Adresse gilt bis dahin")
        self.bestaetigen(self.link(LINK_BESTAETIGEN)[1])
        self.assertTrue(self.anmelden("neu@example.org", passwort("anna")))


class Geheimnisse(MailBasis):
    """SMTP-Passwort nie in Antwort, Personenliste, Dateien oder Protokoll; TLS immer mit Zertifikatsprüfung."""

    def test_passwort_nirgends_sichtbar(self):
        aus, fehler = io.StringIO(), io.StringIO()
        with redirect_stdout(aus), redirect_stderr(fehler):
            self.admin_starten()
            chef = self.anmelden("chef")
            self.registrieren()
            self.post.warten()
            liste = self.anfrage("GET", "/anmeldedienst/personen", kopf=GLEICH, sitzung=chef)[2]
            admin_seite = self.anfrage("GET", "/", sitzung=chef)[2]
        for ort, text in (("liste", liste.decode()), ("seite", admin_seite.decode(errors="replace")), ("dateien", self.dateien_text()),
                          ("stdout", aus.getvalue()), ("stderr", fehler.getvalue())):
            self.assertNotIn(SMTP_GEHEIM, text, ort)
        self.assertIn(("zeit@example.org", SMTP_GEHEIM), self.post.logins)

    def test_versandfehler_ohne_geheimnis_im_protokoll_antwort_unveraendert(self):
        self.admin_starten()
        gut = self.registrieren("ben", "ben@example.org")
        self.post.warten()
        fehler = io.StringIO()

        def kaputt(*a, **kw):
            """Server lehnt die Anmeldung ab und nennt dabei das Passwort."""
            raise smtplib.SMTPAuthenticationError(535, ("abgelehnt " + SMTP_GEHEIM).encode())

        klasse = self.post.klasse("SMTP_SSL")
        klasse.login = kaputt
        with redirect_stderr(fehler), mock.patch.object(smtplib, "SMTP_SSL", klasse):
            if hasattr(anmeldedienst, "SMTP_SSL"):
                self.enterContext(mock.patch.object(anmeldedienst, "SMTP_SSL", klasse))
            schlecht = self.registrieren("carla", "carla@example.org")
            self.post.warten()                                # im Block: auch eine späte Zeile des Versands landet in fehler
        self.assertEqual(gut[0], schlecht[0])
        self.assertNotIn(SMTP_GEHEIM, fehler.getvalue())

    def test_tls_kontext_prueft_zertifikat_und_namen(self):
        self.admin_starten()
        self.registrieren()
        self.post.warten()
        self.assertTrue(self.post.kontexte, "kein TLS-Kontext übergeben")
        for k in self.post.kontexte:
            self.assertIsInstance(k, ssl.SSLContext)
            self.assertEqual(k.verify_mode, ssl.CERT_REQUIRED)
            self.assertTrue(k.check_hostname)

    def test_quelle_ohne_abgeschaltete_pruefung(self):
        quelle = ""
        for pfad in glob.glob(os.path.join(WURZEL, "anmeldedienst", "*.py")):   # alle Teile des Dienstes
            with open(pfad, encoding="utf-8") as f:
                quelle += f.read()
        self.assertIn("import smtplib", quelle)
        self.assertIn("create_default_context", quelle)
        for verboten in ("_create_unverified_context", "CERT_NONE", "check_hostname = False", "check_hostname=False"):
            self.assertNotIn(verboten, quelle)


class StarttlsAttrappe(socketserver.StreamRequestHandler):
    """Kleiner SMTP-Server auf 127.0.0.1 ohne STARTTLS: schreibt jeden Befehl mit. Ein Dienst, der unverschlüsselt weitermacht, fiele hier auf."""

    befehle = []

    def handle(self):
        """Antwortet wie ein Server ohne STARTTLS und lehnt alles andere ab."""
        self.wfile.write(b"220 attrappe ESMTP\r\n")
        for zeile in self.rfile:
            befehl = zeile.decode(errors="replace").strip()
            StarttlsAttrappe.befehle.append(befehl)
            wort = befehl.split(" ")[0].upper()
            if wort in ("EHLO", "HELO"):
                self.wfile.write(b"250 attrappe\r\n")
            elif wort == "QUIT":
                self.wfile.write(b"221 tschuess\r\n")
                return
            else:
                self.wfile.write(b"502 nein\r\n")


class KeinKlartext(KleinBasis):
    """STARTTLS-Modus gegen einen echten Server ohne STARTTLS (127.0.0.1): nie unverschlüsselt anmelden oder senden."""

    def setUp(self):
        """Attrappe starten, die Einrichtung auf sie zeigen lassen."""
        super().setUp()
        StarttlsAttrappe.befehle = []
        server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), StarttlsAttrappe)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.enterContext(mock.patch.object(anmeldedienst.anmelde_mail, "_smtp_ip_erlaubt", lambda _ip: True))   # N8 sperrt 127.0.0.1 und fremde Ports sonst
        self.enterContext(mock.patch.object(anmeldedienst.anmelde_mail, "SMTP_PORTE", anmeldedienst.SMTP_PORTE | {server.server_address[1]}))
        anmeldedienst.smtp_speichern(os.path.dirname(self.liste), einrichtung(host="127.0.0.1", port=server.server_address[1], verschluesselung="starttls"))

    def test_kein_auth_mail_oder_data_ohne_tls(self):
        self.starten(("chef", {"admin": True}))
        self.anfrage("POST", "/neu", {"benutzer": "anna", "anzeige": "Anna", "passwort": passwort("anna"), "passwort2": passwort("anna"),
                                      "mail": "anna@example.org"}, GLEICH)
        self.pf.post.join()                                   # der Versandversuch ist vorbei; die Attrappe schreibt jeden Befehl vor ihrer Antwort mit
        self.assertTrue(StarttlsAttrappe.befehle, "Dienst hat den SMTP-Server nicht angesprochen")
        worte = {b.split(" ")[0].upper() for b in StarttlsAttrappe.befehle}
        self.assertFalse(worte & {"AUTH", "MAIL", "RCPT", "DATA"}, worte)
        self.assertNotIn(SMTP_GEHEIM, " ".join(StarttlsAttrappe.befehle))


class OhneSmtp(KleinBasis):
    """Ohne eingetragenen SMTP-Server bleibt alles wie vorher: keine Mail-Wege, Neu anlegen meldet sofort an."""

    def setUp(self):
        """Keine Einrichtung; smtplib darf nie benutzt werden."""
        super().setUp()
        verboten = mock.Mock(side_effect=AssertionError("Versand ohne SMTP"))
        self.enterContext(mock.patch.object(smtplib, "SMTP_SSL", verboten))
        self.enterContext(mock.patch.object(smtplib, "SMTP", verboten))

    def test_registrieren_meldet_sofort_an(self):
        self.starten(("chef", {"admin": True}))
        _, kopf, _ = self.anfrage("POST", "/neu", {"benutzer": "anna", "anzeige": "Anna", "passwort": passwort("anna"),
                                                   "passwort2": passwort("anna"), "mail": "anna@example.org"}, GLEICH)
        self.assertTrue(self.sitzung_aus(kopf))

    def test_keine_mail_wege_sichtbar(self):
        self.starten("chef")
        self.assertNotIn(b"vergessen", self.anfrage("GET", "/anmelden")[2].lower())
        status = self.anfrage("POST", WEG_VERGESSEN, {"benutzer": "chef"}, GLEICH)[0]
        self.assertIn(status, (302, 303, 401, 403, 404))

    def test_erste_person_ohne_bestaetigung(self):
        self.anmeldedienst_starten()
        _, kopf, _ = self.anfrage("POST", "/neu", {"benutzer": "erste", "anzeige": "Erste", "passwort": passwort("erste"),
                                                   "passwort2": passwort("erste"), "mail": "erste@example.org"}, GLEICH)
        self.assertTrue(self.sitzung_aus(kopf))


class AnschlussNichtGeteilt(unittest.TestCase):
    """Wackel-Test W1 (Entscheidung des Entwicklers 14.12.2026): Unter Windows erlaubt SO_REUSEADDR einem zweiten Programm, einen lauschenden
    Anschluss mitzubenutzen; dann antwortete unter Last ein fremder Dienst (200 statt 404 ohne SMTP). Der Anmeldedienst bindet wie app/server.py."""

    def test_zweiter_dienst_bekommt_den_anschluss_nicht(self):
        dienst = anmeldedienst.Server(("127.0.0.1", 0), anmeldedienst.BaseHTTPRequestHandler)
        self.addCleanup(dienst.server_close)
        fremd = socket.socket()
        self.addCleanup(fremd.close)
        fremd.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)   # so binden HTTPServer und andere Testdienste mit festem Anschluss
        with self.assertRaises(OSError):
            fremd.bind(dienst.server_address)


class TestdienstNichtUeberdeckt(KleinBasis):
    """Wackel-Test 20.12.2026 (AdminMailTest: 200 statt 403 für ben unter Last): Bindet der Test-Anmeldedienst auf 0.0.0.0, darf unter Windows
    ein anderer Prozess 127.0.0.1 mit demselben Port binden und bekommt die Anfragen der Tests (genauere Adresse gewinnt); so antwortete der
    Ersatz-Dienst eines parallelen Testlaufs mit 200. Die Tests binden deshalb wie die Anfragen nur 127.0.0.1."""

    def test_zweiter_dienst_auf_127_bekommt_den_anschluss_nicht(self):
        self.anmeldedienst_starten()
        fremd = socket.socket()
        self.addCleanup(fremd.close)
        with self.assertRaises(OSError):
            fremd.bind(("127.0.0.1", self.port))              # wie DUMMY_APP eines anderen Testprozesses mit freier_anschluss() == self.port


class Einstellungen(unittest.TestCase):
    """Basis-Adresse nur https; alte Personenlisten ohne die neuen Felder bleiben lesbar."""

    def test_basis_url_ohne_https_abgelehnt(self):
        import tempfile
        ordner = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, ordner, True)
        for falsch in ("http://zeit.example.org", "zeit.example.org", "javascript:alert(1)"):
            with self.assertRaises(anmeldedienst.Ungueltig, msg=falsch):
                anmeldedienst.smtp_speichern(ordner, einrichtung(basis=falsch))
        self.assertFalse(os.path.exists(os.path.join(ordner, anmeldedienst.SMTP_DATEI)))

    def test_alte_personenliste_ohne_mailfelder_lesbar(self):
        import tempfile
        ordner = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, ordner, True)
        liste = os.path.join(ordner, anmeldedienst.PERSONEN_DATEI)
        anmeldedienst.person_anlegen(liste, "anna", os.path.join(ordner, "d"), "Geheim-12345", port=0, runden=1000)
        daten = anmeldedienst.liste_lesen(liste)
        for p in daten["personen"]:
            for feld in [k for k in p if "bestaet" in k or "zurueck" in k or "unbestaetigt" in k]:
                p.pop(feld)
        anmeldedienst.liste_schreiben(liste, daten)
        anmeldedienst.smtp_speichern(ordner, einrichtung())
        pf = anmeldedienst.Anmeldedienst(ordner, host="127.0.0.1", port=0)
        pf.httpd.server_close()
        self.assertEqual([p["benutzer"] for p in pf.personen], ["anna"], "Bestandsperson bleibt aktiv (nicht unbestätigt)")


class KeineVerbindungNachAussen(unittest.TestCase):
    """Ausnahme eng: smtplib nur im Anmeldedienst, sonst nirgends im ausgelieferten Code."""

    def test_smtplib_nur_im_anmeldedienst(self):
        import ast
        funde = set()
        for ordner in ("app", "anmeldedienst", "mobil"):
            for pfad in glob.glob(os.path.join(WURZEL, ordner, "**", "*.py"), recursive=True):
                with open(pfad, encoding="utf-8", errors="replace") as f:
                    try:
                        baum = ast.parse(f.read())
                    except SyntaxError:
                        continue
                namen = {a.name for k in ast.walk(baum) if isinstance(k, ast.Import) for a in k.names} | \
                        {k.module or "" for k in ast.walk(baum) if isinstance(k, ast.ImportFrom)}
                if any(n.split(".")[0] in ("smtplib", "smtpd", "imaplib", "poplib") for n in namen):
                    funde.add(os.path.relpath(pfad, WURZEL).replace("\\", "/"))
        self.assertEqual(funde, {"anmeldedienst/anmelde_mail.py"})   # seit 16.12.2026 nur der Mail-Teil


if __name__ == "__main__":
    unittest.main()
