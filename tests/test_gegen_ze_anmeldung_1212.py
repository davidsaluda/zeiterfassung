# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests N14 (Auftrag 12.12.2026): Anmelden am Anmeldedienst mit Benutzername ODER E-Mail-Adresse, freiwilliges Feld „mail“ je Person.
Geschrieben ohne Kenntnis des Bau-Codes. Fest aus dem Auftrag: Feld „mail“ in der Personenliste, Text der Fehlermeldung, Eingabefeld mit
autocomplete=username und autocapitalize=none, Geräte-Anmeldung über „benutzer“. Angenommen (siehe ANNAHME_*): Name des Eingabefelds auf
/anmelden und die Wege zum Setzen der Mail; weicht der Bau davon ab, sind nur diese Konstanten anzupassen.
Kalender-Grenzfälle (Jahreswechsel, Schaltjahr, Teilzeit, Mitternacht) betreffen N14 nicht. Nur Wegwerf-Ordner und 127.0.0.1."""
import json
import os
import unittest
from unittest import mock

from tests.test_anmeldedienst import GLEICH, TEST_RUNDEN, WURZEL, KleinBasis, anmeldedienst, formular, merker_setzen, passwort

ANNAHME_FELD = "benutzer"                                   # Eingabefeld „Benutzername oder E-Mail“ auf /anmelden (wie bei /anmeldedienst/geraet)
ANNAHME_MAIL_WEG = "/anmeldedienst/mail"                        # eigene Kontoseite: {"mail": …} (wie /anmeldedienst/benutzer)
ANNAHME_ADMIN_MAIL_WEG = "/anmeldedienst/admin/mail"            # Admin: {"id": …, "mail": …} (wie die anderen Admin-Aktionen)
TEXT_FALSCH_NEU = "Benutzername/E-Mail oder Passwort falsch"
FREMD = {"Sec-Fetch-Site": "cross-site", "Origin": "https://fremd.example"}
JSON_KOPF = {**GLEICH, "Content-Type": "application/json"}
ANNA_MAIL = "anna.test@example.org"
BEN = "ben@example.org"                                     # Benutzername, der selbst eine E-Mail ist
GERAET = "Testgerät"


class Basis(KleinBasis):
    """anna (Admin, Anzeigename „Anna Beispiel“, Mail ANNA_MAIL) und ben@example.org (Anzeigename „Ben Beispiel“, ohne Feld mail)."""

    def setUp(self):
        """Startet den Anmeldedienst mit beiden Personen und trägt annas Mail direkt in die Liste ein (Format fest aus dem Auftrag)."""
        super().setUp()
        self.starten(("anna", {"anzeige": "Anna Beispiel", "admin": True}), (BEN, {"anzeige": "Ben Beispiel"}))
        merker_setzen(self.liste, self.ids["anna"], mail=ANNA_MAIL)

    def login(self, name, pw, kopf=GLEICH):
        """POST /anmelden als JSON mit Name oder Mail -> (Status, Körper als dict)."""
        status, _, koerper = self.anfrage("POST", "/anmelden", {ANNAHME_FELD: name, "passwort": pw}, kopf)
        try:
            return status, json.loads(koerper or b"{}")
        except ValueError:
            return status, {"roh": koerper.decode("utf-8", "replace")}

    def sitzung(self, benutzer):
        """Sitzung einer Person über den neuen Weg (Name) -> Sitzungswert."""
        _, kopf, _ = self.anfrage("POST", "/anmelden", {ANNAHME_FELD: benutzer, "passwort": passwort(benutzer)}, GLEICH)
        wert = self.sitzung_aus(kopf)
        self.assertTrue(wert, "Anmelden mit Benutzername geht nicht")
        return wert

    def geraet(self, name, pw):
        """POST /anmeldedienst/geraet -> (Status, Körper als dict)."""
        status, _, koerper = self.anfrage("POST", "/anmeldedienst/geraet", {"benutzer": name, "passwort": pw, "name": GERAET}, GLEICH)
        return status, json.loads(koerper or b"{}")

    def person(self, benutzer):
        """Der aktuelle Eintrag einer Person in der Liste."""
        return next(p for p in anmeldedienst.personen_lesen(self.liste) if p["kennung"] == self.ids[benutzer])


class Anmeldeseite(Basis):
    """Die Seite verrät nicht mehr, wer ein Konto hat: Eingabefeld statt Auswahl der Anzeigenamen."""

    def test_eingabefeld_statt_auswahl(self):
        _, _, koerper = self.anfrage("GET", "/anmelden")
        seite = koerper.decode()
        self.assertIn(f'name="{ANNAHME_FELD}"', seite)
        self.assertIn('autocomplete="username"', seite)
        self.assertIn('autocapitalize="none"', seite)
        self.assertNotIn('type="radio"', seite)

    def test_keine_namen_und_ids_auf_der_seite(self):
        _, _, koerper = self.anfrage("GET", "/anmelden")
        seite = koerper.decode()
        for verraeterisch in ("Anna Beispiel", "Ben Beispiel", BEN, ANNA_MAIL, self.ids["anna"], self.ids[BEN]):
            self.assertNotIn(verraeterisch, seite)

    def test_fehlerseite_ohne_namen_und_ids(self):
        status, _, koerper = self.anfrage("POST", "/anmelden", formular(**{ANNAHME_FELD: "anna", "passwort": "falsch-falsch"}),
                                          {**GLEICH, "Content-Type": "application/x-www-form-urlencoded"})
        seite = koerper.decode()
        self.assertEqual(status, 401)
        self.assertIn(TEXT_FALSCH_NEU, seite)
        for verraeterisch in ("Anna Beispiel", "Ben Beispiel", BEN, ANNA_MAIL, self.ids["anna"], self.ids[BEN]):
            self.assertNotIn(verraeterisch, seite)

    def test_eingabe_im_formular_maskiert(self):
        boese = '"><script>alert(1)</script>'
        _, _, koerper = self.anfrage("POST", "/anmelden", formular(**{ANNAHME_FELD: boese, "passwort": "falsch-falsch"}),
                                     {**GLEICH, "Content-Type": "application/x-www-form-urlencoded"})
        self.assertNotIn("<script>alert(1)", koerper.decode())


class Suchen(Basis):
    """Gesucht wird ohne Groß/klein in benutzer und mail."""

    def test_mit_benutzername(self):
        self.assertEqual(self.login("anna", passwort("anna")), (200, {"ok": True}))

    def test_benutzername_gross_und_mit_leerzeichen(self):
        self.assertEqual(self.login("  ANNA ", passwort("anna"))[0], 200)

    def test_mit_mail(self):
        self.assertEqual(self.login(ANNA_MAIL, passwort("anna"))[0], 200)

    def test_mail_gross(self):
        self.assertEqual(self.login(ANNA_MAIL.upper(), passwort("anna"))[0], 200)

    def test_benutzer_als_mail_ohne_feld_mail(self):
        self.assertNotIn("mail", self.person(BEN))
        self.assertEqual(self.login(BEN.upper(), passwort(BEN))[0], 200)

    def test_alte_liste_ohne_mail_bleibt_lesbar(self):
        daten = anmeldedienst.liste_lesen(self.liste)
        self.assertTrue(all(p["benutzer"] for p in daten["personen"]))
        self.assertEqual(self.login(BEN, passwort(BEN))[0], 200)

    def test_falsches_passwort_der_anderen_person_passt_nicht(self):
        self.assertEqual(self.login(ANNA_MAIL, passwort(BEN))[0], 401)

    def test_offenes_konto_mit_name_und_code(self):
        code, einmal_hash = anmeldedienst.einmal_code()
        self.anlegen("dora", passwort=None, einmal_hash=einmal_hash)
        self.pf.dienst_starten(self.person("dora"))
        self.pf.bereit(self.person("dora"))
        status, _, _ = self.anfrage("POST", "/anmelden", {ANNAHME_FELD: "DORA", "passwort": code}, GLEICH)
        self.assertEqual(status, 409)
        neu = "Neues-Passwort-1"
        status, kopf, _ = self.anfrage("POST", "/anmelden", {ANNAHME_FELD: "dora", "passwort": neu, "passwort2": neu,
                                                             anmeldedienst.CODE_FELD: code}, GLEICH)
        self.assertEqual(status, 200)
        self.assertTrue(self.sitzung_aus(kopf))
        self.assertEqual(self.login("dora", neu)[0], 200)


class KeineAufzaehlung(Basis):
    """Unbekannt, falsches Passwort, gesperrte Person und offenes Konto mit falschem Code: gleiche Antwort, gleiche Rechenarbeit."""

    def antworten(self):
        """Die vier Fälle -> {Fall: (Status, Körper)}."""
        _, einmal_hash = anmeldedienst.einmal_code()
        self.anlegen("dora", passwort=None, einmal_hash=einmal_hash)
        self.pf.dienst_starten(self.person("dora"))
        self.pf.bereit(self.person("dora"))
        self.pf.sperren(self.ids[BEN], True, self.ids["anna"])
        return {"unbekannt": self.login("niemand.da", "falsch-falsch"), "falsch": self.login("anna", "falsch-falsch"),
                "gesperrt": self.login(BEN, passwort(BEN)), "offen": self.login("dora", "falsch-falsch")}

    def test_gleicher_status_und_text(self):
        antworten = self.antworten()
        self.assertEqual({fall: a[0] for fall, a in antworten.items()}, dict.fromkeys(antworten, 401))
        self.assertEqual(len({json.dumps(a[1], sort_keys=True) for a in antworten.values()}), 1, antworten)
        self.assertIn(TEXT_FALSCH_NEU, json.dumps(antworten["falsch"][1], ensure_ascii=False))

    def test_eingabe_nicht_im_fehler(self):
        _, koerper = self.login("niemand.da@example.org", "falsch-falsch")
        self.assertNotIn("niemand.da", json.dumps(koerper))

    def test_gleiche_rechenarbeit(self):
        """Statt Zeit zu messen: jeder Fall rechnet genau eine Ableitung mit derselben Rundenzahl (Attrappe bei Unbekannten)."""
        echt = anmeldedienst._ableiten
        aufrufe = []

        def zaehlen(pw, salz, runden):
            """Merkt die Rundenzahl und rechnet echt."""
            aufrufe.append(runden)
            return echt(pw, salz, runden)
        with mock.patch.object(anmeldedienst.anmelde_sitzungen, "_ableiten", zaehlen):
            for name, pw in (("niemand.da", "falsch-falsch"), ("anna", "falsch-falsch"), (ANNA_MAIL, "falsch-falsch"),
                             ("unbekannt@example.org", "falsch-falsch")):
                aufrufe.clear()
                self.assertEqual(self.login(name, pw)[0], 401)
                self.assertEqual(aufrufe, [TEST_RUNDEN], name)

    def test_geraet_unbekannt_wie_falsch(self):
        unbekannt, falsch = self.geraet("niemand@example.org", "falsch-falsch"), self.geraet(ANNA_MAIL, "falsch-falsch")
        self.assertEqual(unbekannt, falsch)
        self.assertEqual(unbekannt[0], 401)


class SperreJeName(Basis):
    """Die Sperre gegen Durchprobieren zählt je eingegebenem Namen (jede Schreibweise desselben Namens zusammen), auch für unbekannte Namen.

    Benutzername und Mail derselben Person zählen getrennt: Sperrte der eine den anderen, verriete eine 429 auf
    einer nie probierten Mail, dass sie zum selben Konto gehört (Orakel); unbekannte Namen bekämen dort 401.
    """

    def test_schreibweisen_teilen_eine_sperre(self):
        for name in ("anna", "ANNA", " anna ", "Anna", "anna"):
            self.assertEqual(self.login(name, "falsch-falsch")[0], 401)
        self.assertEqual(self.login("anna", passwort("anna"))[0], 429)
        for name in (ANNA_MAIL, ANNA_MAIL.upper(), ANNA_MAIL, ANNA_MAIL, ANNA_MAIL):
            self.assertEqual(self.login(name, "falsch-falsch")[0], 401)
        self.assertEqual(self.login(ANNA_MAIL, passwort("anna"))[0], 429)

    def test_mail_verraet_sich_nicht_ueber_die_sperre(self):
        for _ in range(anmeldedienst.Sperre.GRENZE):
            self.login("anna", "falsch-falsch")
        self.assertEqual(self.login(ANNA_MAIL, "falsch-falsch")[0], self.login("niemand@example.org", "falsch-falsch")[0])

    def test_andere_person_bleibt_frei(self):
        for _ in range(anmeldedienst.Sperre.GRENZE):
            self.login(ANNA_MAIL, "falsch-falsch")
        self.assertEqual(self.login(BEN, passwort(BEN))[0], 200)

    def test_unbekannter_name_sperrt_wie_bekannter(self):
        for _ in range(anmeldedienst.Sperre.GRENZE):
            self.assertEqual(self.login("niemand.eins", "falsch-falsch")[0], 401)
        self.assertEqual(self.login("niemand.eins", "falsch-falsch")[0], 429)
        self.assertEqual(self.login("niemand.zwei", "falsch-falsch")[0], 401)

    def test_geraet_und_anmelden_teilen_die_sperre(self):
        for _ in range(anmeldedienst.Sperre.GRENZE):
            self.geraet(ANNA_MAIL, "falsch-falsch")
        self.assertEqual(self.login(ANNA_MAIL.upper(), passwort("anna"))[0], 429)


class GeraetMitMail(Basis):
    """/anmeldedienst/geraet nimmt Benutzername oder Mail (ohne Groß/klein)."""

    def test_mit_mail(self):
        status, koerper = self.geraet(ANNA_MAIL.upper(), passwort("anna"))
        self.assertEqual(status, 200)
        self.assertEqual(set(koerper), {"schluessel", "id"})

    def test_mit_benutzername_weiter(self):
        self.assertEqual(self.geraet("Anna", passwort("anna"))[0], 200)

    def test_ohne_json_415_und_fremd_403(self):
        status, _, _ = self.anfrage("POST", "/anmeldedienst/geraet", formular(benutzer=ANNA_MAIL, passwort=passwort("anna"), name=GERAET),
                                    {**GLEICH, "Content-Type": "application/x-www-form-urlencoded"})
        self.assertEqual(status, 415)
        status, _, _ = self.anfrage("POST", "/anmeldedienst/geraet", {"benutzer": ANNA_MAIL, "passwort": passwort("anna"), "name": GERAET}, FREMD)
        self.assertEqual(status, 403)


class MailSetzen(Basis):
    """Eigene Kontoseite und Admin setzen die Mail: gültig, klein, eindeutig über mail UND fremde benutzer, nie in Form einer ID."""

    def setzen(self, wer, mail, sitzung=None, kopf=GLEICH):
        """POST ANNAHME_MAIL_WEG als wer -> (Status, Körper als Text)."""
        status, _, koerper = self.anfrage("POST", ANNAHME_MAIL_WEG, {"mail": mail}, kopf, sitzung=sitzung or self.sitzung(wer))
        return status, koerper.decode("utf-8", "replace")

    def test_setzen_klein_und_anmelden(self):
        self.assertEqual(self.setzen(BEN, "Ben.Privat@Example.ORG")[0], 200)
        self.assertEqual(self.person(BEN)["mail"], "ben.privat@example.org")
        self.assertEqual(self.login("ben.privat@example.org", passwort(BEN))[0], 200)

    def test_fremde_mail_doppelt(self):
        self.assertEqual(self.setzen(BEN, ANNA_MAIL.upper())[0], 400)
        self.assertNotIn("mail", self.person(BEN))

    def test_fremder_benutzer_doppelt(self):
        self.assertEqual(self.setzen("anna", BEN.upper())[0], 400)
        self.assertEqual(self.person("anna")["mail"], ANNA_MAIL)

    def test_eigener_benutzer_als_mail_erlaubt(self):
        self.assertEqual(self.setzen(BEN, BEN)[0], 200)

    def test_unicode_varianten_kein_doppelgaenger(self):
        """Kelvin-Zeichen (wird mit lower() zu k) und Vollbreite: nie eine zweite gleich aussehende Mail, nie 500."""
        merker_setzen(self.liste, self.ids["anna"], mail="kai@example.org")
        for variante in ("Kai@example.org", "ｋａｉ@example.org", "KAI@EXAMPLE.ORG"):
            status, _ = self.setzen(BEN, variante)
            self.assertEqual(status, 400, variante)
        self.assertNotIn("mail", self.person(BEN))

    def test_ungueltig_ohne_echo(self):
        for falsch in ("keine-mail", "a@b", '"><script>@x.de', "x" * 90 + "@example.org", "@example.org"):
            status, text = self.setzen(BEN, falsch)
            self.assertEqual(status, 400, falsch)
            self.assertNotIn(falsch, text)
        for typ in (123, ["a@example.org"], None, {"a": 1}):
            status, _, _ = self.anfrage("POST", ANNAHME_MAIL_WEG, {"mail": typ}, GLEICH, sitzung=self.sitzung(BEN))
            self.assertEqual(status, 400, typ)

    def test_leer_entfernt_die_mail(self):
        self.assertEqual(self.setzen("anna", "")[0], 200)
        self.assertFalse(self.person("anna").get("mail"))
        self.assertEqual(self.login(ANNA_MAIL, passwort("anna"))[0], 401)

    def test_ohne_sitzung_json_und_eigene_seite(self):
        status, _, _ = self.anfrage("POST", ANNAHME_MAIL_WEG, {"mail": "x@example.org"}, GLEICH)
        self.assertEqual(status, 401)
        wert = self.sitzung(BEN)
        status, _, _ = self.anfrage("POST", ANNAHME_MAIL_WEG, formular(mail="x@example.org"),
                                    {**GLEICH, "Content-Type": "application/x-www-form-urlencoded"}, sitzung=wert)
        self.assertEqual(status, 415)
        status, _, _ = self.anfrage("POST", ANNAHME_MAIL_WEG, {"mail": "x@example.org"}, FREMD, sitzung=wert)
        self.assertEqual(status, 403)
        self.assertNotIn("mail", self.person(BEN))

    def test_benutzername_gleich_fremder_mail_abgelehnt(self):
        status, _, _ = self.anfrage("POST", "/anmeldedienst/benutzer", {"benutzer": ANNA_MAIL.upper()}, GLEICH, sitzung=self.sitzung(BEN))
        self.assertEqual(status, 400)
        self.assertEqual(self.person(BEN)["benutzer"], BEN)

    def test_neu_anlegen_mit_fremder_mail_abgelehnt(self):
        status, _, _ = self.anfrage("POST", "/neu", {"benutzer": ANNA_MAIL, "anzeige": "Doppelt", "passwort": "Geheim-12345",
                                                     "passwort2": "Geheim-12345"}, GLEICH)
        self.assertEqual(status, 400)
        self.assertEqual(len(anmeldedienst.personen_lesen(self.liste)), 2)


class AdminMail(Basis):
    """Admins sehen und setzen die Mail; die Liste trägt weiter keine Hashes."""

    def test_liste_mit_mail(self):
        status, _, koerper = self.anfrage("GET", "/anmeldedienst/personen", kopf=GLEICH, sitzung=self.sitzung("anna"))
        self.assertEqual(status, 200)
        personen = {p["id"]: p for p in json.loads(koerper)["personen"]}
        self.assertEqual(personen[self.ids["anna"]]["mail"], ANNA_MAIL)
        self.assertFalse(personen[self.ids[BEN]].get("mail"))
        self.assertNotIn(b'"hash"', koerper)
        self.assertNotIn(b'"salz"', koerper)

    def test_admin_setzt_mail(self):
        wert = self.sitzung("anna")
        status, _, _ = self.anfrage("POST", ANNAHME_ADMIN_MAIL_WEG, {"id": self.ids[BEN], "mail": "Ben.Arbeit@Example.org"}, GLEICH, sitzung=wert)
        self.assertEqual(status, 200)
        self.assertEqual(self.person(BEN)["mail"], "ben.arbeit@example.org")

    def test_admin_doppelt_abgelehnt(self):
        status, _, _ = self.anfrage("POST", ANNAHME_ADMIN_MAIL_WEG, {"id": self.ids[BEN], "mail": ANNA_MAIL}, GLEICH, sitzung=self.sitzung("anna"))
        self.assertEqual(status, 400)

    def test_kein_admin_403(self):
        status, _, _ = self.anfrage("POST", ANNAHME_ADMIN_MAIL_WEG, {"id": self.ids["anna"], "mail": "x@example.org"}, GLEICH,
                                    sitzung=self.sitzung(BEN))
        self.assertEqual(status, 403)
        self.assertEqual(self.person("anna")["mail"], ANNA_MAIL)


class Grenzen(Basis):
    """Lange und falsche Typen bei /anmelden: 400 oder 401, nie 500, keine Anmeldung."""

    def test_lang_und_typen(self):
        for name, pw in (("a" * 10_000, "falsch-falsch"), (123, "x"), (["anna"], passwort("anna")), (None, "x"),
                         ("anna", ["x"]), ("anna", None), ("anna", "p" * 10_000)):
            status, kopf, _ = self.anfrage("POST", "/anmelden", {ANNAHME_FELD: name, "passwort": pw}, GLEICH)
            self.assertIn(status, (400, 401), (name if not isinstance(name, str) else name[:20], pw if not isinstance(pw, str) else pw[:20]))
            self.assertIsNone(self.sitzung_aus(kopf))

    def test_fremde_seite_403(self):
        self.assertEqual(self.login("anna", passwort("anna"), FREMD)[0], 403)


class AppBeschriftung(unittest.TestCase):
    """Sync-Einrichtung „Eigener Server“ in der gemeinsamen Oberfläche: Beschriftung „Benutzername oder E-Mail“."""

    def test_label(self):
        with open(os.path.join(WURZEL, "app", "web", "darstellung.js"), encoding="utf-8") as f:
            quelle = f.read()
        zeile = next(z for z in quelle.splitlines() if 'for="sync-s-benutzer"' in z)
        self.assertIn("Benutzername oder E-Mail", zeile)

    def test_hilfe_nennt_den_ganzen_weg_zur_mail(self):
        """Hilfe „anmeldedienst“: E-Mail statt Benutzername, ganzer Weg über den Platzhalter (rendert „Einstellungen → Geräte und Anmeldung“;
        „›“ von Hand verbietet test_hilfe.Wege), höchstens vier Sätze (test_hilfe.Gruppen.test_kurz)."""
        with open(os.path.join(WURZEL, "app", "web", "seiten", "hilfe.js"), encoding="utf-8") as f:
            zeile = next(z for z in f.read().splitlines() if z.lstrip().startswith("anmeldedienst: {titel"))
        self.assertIn("mit Benutzername oder E-Mail-Adresse und Passwort;", zeile)
        self.assertIn("Die E-Mail-Adresse legst du im Browser am Server unter <b>{weg_einstellungen_geraete}</b> in der Karte „Person“ fest", zeile)

    def test_karte_person_abmelden_nach_der_mail_und_hinweis_am_feld(self):
        """Karte „Person“: „Abmelden“ in eigener Knopfzeile nach „E-Mail speichern“ (nicht zwischen den beiden Feldern), Hinweis per aria-describedby am Feld."""
        with open(os.path.join(WURZEL, "app", "web", "seiten", "einstellungen_geraete.js"), encoding="utf-8") as f:
            quelle = f.read()
        karte = quelle[quelle.index("function personKarte()"):quelle.index("async function personUmbenennen(")]
        self.assertLess(karte.index('kl("mailAendern")'), karte.index('kl("personAbmelden")'))
        self.assertNotIn('kl("personAbmelden")', karte[karte.index('id="ps-benutzer"'):karte.index('id="ps-mail"')])
        self.assertIn('id="ps-mail" aria-describedby="ps-mail-hinweis"', karte)
        self.assertIn('<p class="hinweis" id="ps-mail-hinweis">Zusätzlich zum Benutzernamen. Leer lassen und speichern nimmt die Adresse weg.</p>', karte)

    def test_admin_mail_fehler_am_feld(self):
        """Fehler beim Setzen der Mail durch einen Admin: Meldung mit Fokus und Markierung am Feld (formFehler mit feld)."""
        with open(os.path.join(WURZEL, "app", "web", "seiten", "einstellungen_geraete.js"), encoding="utf-8") as f:
            quelle = f.read()
        zeile = next(z for z in quelle.splitlines() if z.startswith("async function adminMail("))
        self.assertIn("`#ad-m-${i}`)", zeile.split("E-Mail-Adresse gespeichert")[1])
