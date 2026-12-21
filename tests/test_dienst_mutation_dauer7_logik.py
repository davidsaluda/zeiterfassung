# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Mutationsprobe Anmeldedienst, Sitzungen und SMTP-Passwort (Dauerlauf 7): Jeder Test tötet einen Mutanten, den die übrigen Tests überleben
ließen. Der Mutant steht jeweils im Docstring. Nur Wegwerf-Ordner."""
import hashlib
import json
import os
import tempfile
import time
import unittest
from unittest import mock

from tests.test_anmeldedienst import anmeldedienst
from tests.test_anmeldedienst_mail import GEHEIM, MailBasis, eingabe

sz = anmeldedienst.anmelde_sitzungen
gr = anmeldedienst.anmelde_grund
ml = anmeldedienst.anmelde_mail


def liste_mit(ordner: str, **felder) -> tuple:
    """Schreibt eine Liste mit einer Person (Kennung p0000001a) und den gegebenen Feldern -> (Pfad, Kennung)."""
    pfad = os.path.join(ordner, "liste.json")
    person = {"kennung": "p0000001a", "benutzer": "anna", "anzeigename": "Anna", "salz": "ab" * 16, **felder}
    gr.liste_schreiben(pfad, {"personen": [person], "geloescht": [], "geloescht_ordner": []})
    return pfad, person["kennung"]


class PasswortRechnung(unittest.TestCase):
    """Hash und Prüfung des Passworts."""

    def test_unbekannte_person_nie_gueltig_auch_bei_gleichem_hash(self):
        """Mutant: „passt and p is person“ zu „passt“. Rechnet die Ableitung zufällig den Attrappen-Hash, bleibt eine unbekannte Person abgelehnt."""
        with mock.patch.object(sz, "_ableiten", return_value=bytes.fromhex(sz.ATTRAPPE["hash"])):
            self.assertFalse(sz.passwort_pruefen(None, "egal"))
            self.assertFalse(sz.passwort_pruefen({"kennung": "x"}, "egal"))

    def test_hash_ueber_nfc_des_passworts(self):
        """Mutant: Normalform NFC zu NFD. Der gespeicherte Hash bleibt der über das zusammengesetzte „é“ (alte Konten müssen sich weiter anmelden)."""
        salz = bytes(range(16))
        erwartet = hashlib.pbkdf2_hmac("sha256", "\u00e9".encode("utf-8"), salz, 1000)
        self.assertEqual(sz._ableiten("e\u0301", salz, 1000), erwartet)


class Links(unittest.TestCase):
    """Links „Passwort vergessen“ und Einmal-Codes."""

    def test_link_ohne_text_hash_zaehlt_nicht(self):
        """Mutant: Prüfung „hash ist Text“ in gueltige_links gestrichen. Ein Eintrag mit Zahl als Hash ist kein gültiger Link."""
        self.assertEqual(sz.gueltige_links({"hash": 123, "bis": time.time() + 99}), [])
        self.assertEqual(len(sz.gueltige_links({"hash": "ab", "bis": time.time() + 99})), 1)

    def test_token_ohne_form_trifft_nie(self):
        """Mutant: Formprüfung des Tokens in person_zum_link gestrichen. Auch wenn der Hash eines kurzen Tokens in der Liste steht, trifft er nicht."""
        kurz = "kurz"
        person = {"zuruecksetzen": [sz.link_felder(sz.schluessel_hash(kurz), 600)]}
        self.assertIsNone(sz.person_zum_link([person], "zuruecksetzen", kurz))
        token, h = sz.link_neu()
        person = {"zuruecksetzen": [sz.link_felder(h, 600)]}
        self.assertIs(sz.person_zum_link([person], "zuruecksetzen", token), person)

    def test_code_mit_leerraum_am_rand_passt(self):
        """Mutant: „.strip()“ in code_passt gestrichen. Ein beim Abtippen angehängtes Leerzeichen schadet nicht, ein anderer Code passt nie."""
        code, h = sz.einmal_code()
        person = {"einmal_hash": h, "einmal_bis": time.time() + 99}
        self.assertTrue(sz.code_passt(person, f" {code}\n"))
        self.assertFalse(sz.code_passt(person, code + "x"))

    def test_ohne_gespeicherten_hash_passt_kein_code(self):
        """Mutant: Bedingung „einmal_hash vorhanden“ in code_passt gestrichen. Ohne Hash gehört das Konto nie dem, der zuerst kommt (kein Absturz, False)."""
        self.assertFalse(sz.code_passt({"einmal_bis": time.time() + 99}, "irgendwas"))
        self.assertFalse(sz.code_passt({}, "irgendwas"))

    def test_abgelaufener_link_zaehlt_nicht(self):
        """Mutant: Frist in gueltige_links nur gegen 0 geprüft. Ein Link, dessen Frist verstrichen ist, gilt nicht."""
        self.assertEqual(sz.gueltige_links({"hash": "ab", "bis": time.time() - 1}), [])

    def test_abgelaufene_wartende_anlage_faellt_weg(self):
        """Mutant: Frist in _ausstehende nicht geprüft. Wartende Anlagen mit abgelaufenem Link verschwinden, die mit gültigem bleiben."""
        jetzt = time.time()
        daten = {sz.AUSSTEHEND: [{"mail": "a@example.org", sz.FELD_LINK: {"hash": "x", "bis": jetzt - 1}},
                                 {"mail": "b@example.org", sz.FELD_LINK: {"hash": "y", "bis": jetzt + 600}}]}
        self.assertEqual([a["mail"] for a in sz._ausstehende(daten)], ["b@example.org"])


class Marke(unittest.TestCase):
    """Marke „bekannter Browser“."""

    def test_zu_lange_laufzeit_gilt_nicht(self):
        """Mutant: Obergrenze BEKANNT_MARKE_DAUER verhundertfacht. Eine Marke, die später als 90 Tage abläuft, gilt nicht; eine kurz davor schon."""
        person = {"kennung": "p0000001a", "hash": "ab" * 32}
        jetzt = int(time.time())
        gut = sz.bekannt_marke(person, jetzt + sz.BEKANNT_MARKE_DAUER - 60)
        zu_lang = sz.bekannt_marke(person, jetzt + sz.BEKANNT_MARKE_DAUER + 3600)
        self.assertTrue(sz.bekannt_marke_gueltig(person, gut))
        self.assertFalse(sz.bekannt_marke_gueltig(person, zu_lang))


class SitzungenListe(unittest.TestCase):
    """Sitzungen je Person begrenzen."""

    def test_aelteste_sitzung_faellt_weg(self):
        """Mutant: Sortierung in _je_person_begrenzen umgedreht. Bei mehr als SITZUNGEN_JE_PERSON bleiben die mit dem spätesten Ablauf."""
        n = sz.SITZUNGEN_JE_PERSON + 1
        sitzungen = {f"{i:064x}": ("p0000001a", "s", 1000 + i, 0) for i in range(n)}
        bleibt = sz._je_person_begrenzen(sitzungen)
        self.assertEqual(len(bleibt), sz.SITZUNGEN_JE_PERSON)
        self.assertNotIn(f"{0:064x}", bleibt)
        self.assertIn(f"{n - 1:064x}", bleibt)


class SperreRechnung(unittest.TestCase):
    """Wartezeit der Anmeldesperre und abgelaufene Sitzungen."""

    def test_wartezeit_verdoppelt_sich(self):
        """Mutant: Faktor „2 **“ zu „3 **“. Ab der Grenze 30 s, danach 60 s, dann 120 s (bis HOECHSTENS)."""
        s = sz.Sperre(grenze=2, basis=30.0, hoechstens=3600.0)
        s.uhr = lambda: 1000.0
        dauern = []
        for _ in range(5):
            s.fehlversuch("k")
            dauern.append(max(s.gesperrt_bis("k") - 1000.0, 0.0))
        self.assertEqual(dauern, [0.0, 30.0, 60.0, 120.0, 240.0])

    def test_abgelaufene_sitzung_wird_nicht_geladen(self):
        """Mutant: Prüfung „ablauf > jetzt“ in sitzungen_laden gestrichen. Eine abgelaufene Sitzung kommt nicht zurück, eine gültige schon."""
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as ordner:
            pfad = os.path.join(ordner, "sitzungen.json")
            jetzt = time.time()
            alt, neu = "a" * 64, "b" * 64
            eintrag = lambda ablauf: {"kennung": "p0000001a", "salz": "ab" * 16, "ablauf": ablauf, "beginn": jetzt - 5}
            with open(pfad, "w", encoding="utf-8") as f:
                json.dump({alt: eintrag(jetzt - 10), neu: eintrag(jetzt + 600)}, f)
            self.assertEqual(set(sz.sitzungen_laden(pfad)), {neu})


class GeraeteSchluessel(unittest.TestCase):
    """Geräte-Schlüssel und Passwortwechsel."""

    def setUp(self):
        """Wegwerf-Ordner."""
        self.ordner = self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))

    def test_neuestes_geraet_bleibt_beim_zehnten_plus_eins(self):
        """Mutant: Ausschnitt „[-GERAETE_MAX:]“ zu „[:GERAETE_MAX]“. Das elfte Gerät verdrängt das älteste, nicht sich selbst."""
        pfad, kennung = liste_mit(self.ordner)
        ids = [sz.geraet_anlegen(pfad, kennung, f"g{i}", "ab" * 16)[1] for i in range(sz.GERAETE_MAX + 1)]
        liste = [g["id"] for g in gr.personen_lesen(pfad)[0]["geraete"]]
        self.assertEqual(liste, ids[1:])

    def test_gesperrte_person_bekommt_kein_geraet(self):
        """Mutant: Prüfung „gesperrt“ in geraet_anlegen gestrichen. Wer zwischen Passwortprüfung und Eintrag gesperrt wurde, bekommt keinen Schlüssel."""
        pfad, kennung = liste_mit(self.ordner, gesperrt=True)
        with self.assertRaises(gr.PasswortGeaendert):
            sz.geraet_anlegen(pfad, kennung, "Pixel", "ab" * 16)
        self.assertNotIn("geraete", gr.personen_lesen(pfad)[0])

    def test_neues_passwort_entwertet_link_und_code(self):
        """Mutant: FELD_ZURUECKSETZEN aus der Löschliste von _passwort_ersetzen gestrichen. Ein offener Link „vergessen“ gilt nach neuem Passwort nicht mehr."""
        person = {"zuruecksetzen": [sz.link_felder("ab", 600)], "einmal_hash": "x", "einmal_bis": 1, "passwort_offen": True}
        sz._passwort_ersetzen(person, {"salz": "s", "hash": "h", "runden": 1})
        self.assertEqual(person, {"salz": "s", "hash": "h", "runden": 1})

    def test_link_einer_gesperrten_person_gilt_nicht(self):
        """Mutant: Sperre in passwort_per_link nicht geprüft. Das Passwort einer gesperrten Person ändert sich über einen Link nicht."""
        token, h = sz.link_neu()
        pfad, kennung = liste_mit(self.ordner, gesperrt=True, hash="00" * 32, runden=1, zuruecksetzen=[sz.link_felder(h, 600)])
        with self.assertRaises(gr.Ungueltig):
            sz.passwort_per_link(pfad, token, {"salz": "s", "hash": "h", "runden": 1})
        self.assertEqual(gr.personen_lesen(pfad)[0]["hash"], "00" * 32)

    def test_passwort_festlegen_nur_bei_offenem_konto(self):
        """Mutant: Prüfung „passwort_offen“ bei nur_offen gestrichen. Ein Konto mit Passwort lässt sich so nicht übernehmen."""
        code, h = sz.einmal_code()
        pfad, kennung = liste_mit(self.ordner, hash="00" * 32, **sz.code_felder(h))
        with self.assertRaises(gr.Ungueltig):
            sz.passwort_eintragen(pfad, kennung, {"salz": "s", "hash": "h", "runden": 1}, nur_offen=True, code=code)
        self.assertEqual(gr.personen_lesen(pfad)[0]["hash"], "00" * 32)

    def test_unbekanntes_geraet_entfernen_meldet_fehler(self):
        """Mutant: Prüfung „Gerät gehört der Person“ in geraet_entfernen gestrichen. Eine fremde oder erfundene ID wird abgewiesen, die Liste bleibt."""
        pfad, kennung = liste_mit(self.ordner)
        _, eigenes = sz.geraet_anlegen(pfad, kennung, "Pixel", "ab" * 16)
        with self.assertRaises(gr.Ungueltig):
            sz.geraet_entfernen(pfad, kennung, "f" * 32)
        self.assertEqual([g["id"] for g in gr.personen_lesen(pfad)[0]["geraete"]], [eigenes])


class SmtpSchluessel(unittest.TestCase):
    """Schlüsseldatei und Passwort des E-Mail-Versands."""

    def setUp(self):
        """Wegwerf-Datenordner."""
        self.daten = self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))

    def test_schluessel_mit_falscher_laenge_gilt_nicht(self):
        """Mutant: Längenprüfung „!=“ zu „<“. Ein zu langer Schlüssel (33 Bytes) ist kaputt wie ein zu kurzer."""
        pfad = os.path.join(self.daten, ml.SMTP_SCHLUESSEL_DATEI)
        for laenge in (31, 33):
            with open(pfad, "w", encoding="utf-8") as f:
                f.write(("ab" * laenge))
            with self.subTest(laenge=laenge), self.assertRaises(ml.Ungueltig):
                ml._smtp_schluessel_lesen(pfad)

    def test_passwort_hoechstens_256_zeichen(self):
        """Mutant: Grenze „>“ zu „>=“. Genau SMTP_PASSWORT_MAX Zeichen gehen, eines mehr nicht."""
        ml.smtp_speichern(self.daten, eingabe(passwort="a" * ml.SMTP_PASSWORT_MAX))
        self.assertEqual(ml.smtp_laden(self.daten)[0]["passwort"], "a" * ml.SMTP_PASSWORT_MAX)
        with self.assertRaises(ml.Ungueltig):
            ml.smtp_speichern(self.daten, eingabe(passwort="a" * (ml.SMTP_PASSWORT_MAX + 1)))

    def test_laden_legt_nie_einen_schluessel_an(self):
        """Mutant: „anlegen=False“ beim Entschlüsseln zu True. Fehlt der Schlüssel, meldet smtp_laden den Fehler und legt keinen neuen an
        (der neue könnte das alte Chiffrat nie öffnen und verdeckte den Verlust)."""
        ml.smtp_speichern(self.daten, eingabe())
        pfad = os.path.join(self.daten, ml.SMTP_SCHLUESSEL_DATEI)
        os.remove(pfad)
        einst, fehler = ml.smtp_laden(self.daten)
        self.assertIsNone(einst)
        self.assertTrue(fehler)
        self.assertFalse(os.path.exists(pfad))
        self.assertNotIn(GEHEIM, json.dumps(fehler))

    def test_verpackte_ipv4_ziele_bleiben_gesperrt(self):
        """Mutant: Auspacken von IPv4 in IPv6 in _smtp_ip_erlaubt gestrichen. Loopback und Cloud-Metadaten bleiben auch als ::ffff:… gesperrt,
        eine Adresse aus dem CGNAT-Bereich bleibt erlaubt."""
        for ziel in ("::ffff:127.0.0.1", "::ffff:" + "169.254" + ".169.254", "::ffff:0.0.0.0"):
            with self.subTest(ziel=ziel):
                self.assertFalse(ml._smtp_ip_erlaubt(ziel))
        self.assertTrue(ml._smtp_ip_erlaubt("::ffff:" + "100.64" + ".1.5"))


class VergessenGrenze(MailBasis):
    """„Passwort vergessen“: höchstens VERGESSEN_GRENZE Mails je Person und Stunde, auch wenn die Links zwischendurch wegfallen."""

    def test_grenze_je_person_unabhaengig_von_den_links(self):
        """Mutant: Prüfung „_vergessen_begrenzt“ in zuruecksetzen_schicken gestrichen. Fünf Anfragen von immer neuen Adressen, die Links jeweils
        gelöscht: es gehen höchstens VERGESSEN_GRENZE Mails hinaus."""
        self.mit_mail("anna")
        anmeldedienst.mail_setzen(self.liste, self.ids["anna"], "anna@example.org", bestaetigt=True)
        for _ in range(anmeldedienst.VERGESSEN_GRENZE + 2):
            self.formular("/passwort-vergessen", {"benutzer": "anna"})
            self.pf.sperre_vergessen_adresse.eintraege.clear()
            self.mails()
            sz._aendern(self.liste, self.ids["anna"], lambda p, _l: p.pop(gr.FELD_ZURUECKSETZEN, None))
        self.assertEqual(len(self.mails()), anmeldedienst.VERGESSEN_GRENZE)


if __name__ == "__main__":
    unittest.main()
