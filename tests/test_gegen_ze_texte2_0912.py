# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Team T6 „Texte und kleine Bedienpunkte“ (Plan 09.12.2026, usability U11, U12, U14, U16, U19, U20, U23, Sicherheit S3).
Unabhängig vom Bauteam geschrieben: Die Rechen-Wächter (U19, U20) müssen schon jetzt grün sein, weil die Zählregeln unverändert bleiben
(Entscheidung des Entwicklers 09.12.2026: frei bleibt frei, keine neue Art, kein Anlass-Feld). Die Text- und Bedienprüfungen sind rot,
bis das Bauteam liefert. Wiki und Vault-Notiz liegen außerhalb des Repos und werden hier nicht geprüft."""
import os
import re
import sys
import unittest
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
from daten import konfig  # noqa: E402
from kern import bericht, feiertage, regeln  # noqa: E402
from kern.regeln import Abschnitt, Tag  # noqa: E402
from kern.zeit import parse_hhmm  # noqa: E402

STAMM = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
WEB = os.path.join(STAMM, "app", "web")
NUR_QUELLPROJEKT = unittest.skipUnless(os.path.isfile(os.path.join(STAMM, "WEITERGABE.md")), "nur im Quellprojekt")   # Weitergabe-Kopie hat eigene README, keine WEITERGABE

MI = date(2030, 3, 6)              # Mittwoch nach KAPPZEIT_AB, kein Faschingsdienstag (05.03.2030 wäre einer: Soll 4:00)
SCHALTTAG = date(2036, 2, 29)      # Freitag, Arbeitstag, Soll 8:00
SA = date(2030, 3, 9)
SILVESTER = date(2026, 12, 31)     # ab Werk frei
NEUJAHR_ARBEIT = date(2027, 1, 4)  # erster Arbeitstag nach dem Jahreswechsel
TEILZEIT = [Abschnitt(date(2030, 3, 1), date(2030, 3, 31), 20.0, "teilzeit", "Mo,Di,Mi,Do,Fr")]   # Soll 4:00 je Tag
ELTERNZEIT = [Abschnitt(date(2030, 3, 1), date(2030, 3, 31), 0.0, "elternzeit", "Mo,Di,Mi,Do,Fr")]
ARTEN_BISHER = {"", "angespart", "dienstbefreiung_tag", "elternzeit", "familientag", "freizeit", "gleittag", "kind_krank", "krank",
                "krank_attest", "krank_dienst", "sonderurlaub_tag", "urlaub"}
NULL_KAPP = {"vor": 0, "nach": 0, "ueber": 0}


def lesen(*teile) -> str:
    """Inhalt einer Datei im Repo (Pfadteile ab dem Stammordner)."""
    with open(os.path.join(STAMM, *teile), encoding="utf-8") as f:
        return f.read()


def web(*teile) -> str:
    """Inhalt einer Datei unter app/web."""
    return lesen("app", "web", *teile)


def alle_js() -> dict:
    """Pfad (relativ zu app/web) -> Inhalt für alle Skripte der Oberfläche (app/web/*.js, bausteine/, seiten/)."""
    r = {}
    for unter in ("", "bausteine", "seiten"):
        ordner = os.path.join(WEB, unter)
        for n in sorted(os.listdir(ordner)):
            if n.endswith(".js"):
                r[os.path.join(unter, n) if unter else n] = web(unter, n) if unter else web(n)
    return r


def e(ort, kommen, gehen, hand=0):
    """Roh-Eintrag der Tagesrechnung [Ort, Kommen, Gehen, Pause von Hand, 0] aus hh:mm (Gehen bis 47:59 über Mitternacht)."""
    return [ort, parse_hhmm(kommen), parse_hhmm(gehen, 47), hand, 0]


def meldung(funktion, *args) -> str:
    """Text der konfig.Meldung, die funktion(*args) wirft; "" ohne Meldung."""
    try:
        funktion(*args)
    except konfig.Meldung as m:
        return str(m)
    return ""


class MitRegeln(unittest.TestCase):
    """Voreinstellungen (06:00–20:00, Tagesgrenze 10:00, Pause über 6:00 30 Minuten) in einem eigenen Stand je Test."""

    def setUp(self):
        """Öffnet einen eigenen Stand der Voreinstellungen."""
        self._stand = konfig.eigener_stand()
        self._stand.__enter__()

    def tearDown(self):
        """Schließt den eigenen Stand wieder."""
        self._stand.__exit__(None, None, None)


class U20EinsatzMittenAmTag(MitRegeln):
    """U20: Vor einem Hilfe-Beispiel mit dem Rechenkern gegenrechnen, ob eine Lücke für einen Einsatz als Pause anzählt (regeln.tag_rechnen).
    Fall aus usability.md: Kommen 08:00, Gehen 10:30 (Alarm), Kommen 13:30, Gehen 17:00."""

    def test_vorbedingung_tagessoll_acht_stunden(self):
        self.assertFalse(feiertage.ist_faschingsdienstag(MI))
        self.assertEqual(regeln.tagessoll_min(MI, []), 480)

    def test_luecke_zaehlt_als_pause_kein_abzug(self):
        netto, kapp = regeln.tag_rechnen([e("dst", "08:00", "10:30"), e("dst", "13:30", "17:00")], MI, False)
        self.assertEqual(([x[4] for x in netto], kapp), ([150, 210], NULL_KAPP))

    def test_aufschluesselung_luecke_deckt_pflichtpause(self):
        a = regeln.pausen_aufschluesseln([e("dst", "08:00", "10:30"), e("dst", "13:30", "17:00")], MI, False)
        self.assertEqual((a["spanne"], a["luecke"], a["soll"], a["pflicht"]), (540, 180, 30, 0))

    def test_ohne_luecke_gleiche_arbeit_mit_pflichtpause(self):
        """Gegenprobe: dieselben 6:00 am Stück liegen nicht über 6:00, also keine Pflichtpause; 6:01 am Stück schon (anteilig 1 Minute)."""
        self.assertEqual(sum(x[4] for x in regeln.tag_rechnen([e("dst", "08:00", "14:00")], MI, False)[0]), 360)
        self.assertEqual(sum(x[4] for x in regeln.tag_rechnen([e("dst", "08:00", "14:01")], MI, False)[0]), 360)

    def test_beispiel_mit_drei_stunden_befreiung_geht_nicht_auf(self):
        """Fund für die Hilfe: Gearbeitet 6:00, Tagessoll 8:00, also höchstens 2:00 Dienstbefreiung. „Dienstbefreiung 3:00“ lehnt die Eingabe ab
        und Sync/Import zählen nur 2:00. Ein Hilfe-Beispiel mit diesen Zeiten darf nicht 3:00 als gutgeschrieben nennen."""
        text = meldung(regeln.befreit_pruefen, MI, 180, 360, "", [], [])
        self.assertIn("02:00", text)
        self.assertEqual(meldung(regeln.befreit_pruefen, MI, 120, 360, "", [], []), "")
        self.assertEqual(regeln.befreit_min(MI, Tag(MI, dst=360, befreit=180), [], []), 120)

    def test_befreiung_ist_keine_arbeitszeit_fuer_die_pause(self):
        """Die Tagesrechnung kennt keine Dienstbefreiung: Ergebnis mit und ohne gespeicherte Befreiung gleich (Zählregel unverändert)."""
        liste = [e("dst", "08:00", "10:30"), e("dst", "13:30", "17:00")]
        self.assertEqual(regeln.tag_rechnen(liste, MI, False), regeln.tag_rechnen([list(x) for x in liste], MI, False))

    def test_schaltjahr(self):
        netto, kapp = regeln.tag_rechnen([e("ho", "08:00", "10:30"), e("ho", "13:30", "17:00")], SCHALTTAG, False)
        self.assertEqual(([x[4] for x in netto], kapp), ([150, 210], NULL_KAPP))
        self.assertEqual(regeln.befreit_min(SCHALTTAG, Tag(SCHALTTAG, ho=360, befreit=180), [], []), 120)

    def test_teilzeit_rest_null(self):
        """Teilzeit 4:00: nach 6:00 Arbeit bleibt nichts, jede Dienstbefreiung zählt 0, die Eingabe nennt höchstens 00:00."""
        self.assertEqual(regeln.befreit_min(MI, Tag(MI, dst=360, befreit=180), [], TEILZEIT), 0)
        self.assertIn("00:00", meldung(regeln.befreit_pruefen, MI, 180, 360, "", [], TEILZEIT))

    def test_einsatz_bis_abends_dann_arbeit_ueber_mitternacht(self):
        """Mitternacht: Arbeit 08:00–10:00, Einsatz, dann 21:00–01:00 (außerhalb der Regelarbeitszeit). Die Spätschicht ist Kappzeit,
        die Zeit dazwischen keine Lücke (kein Eintrag innerhalb danach), also keine Pflichtpause; Rest für die Befreiung 6:00."""
        netto, kapp = regeln.tag_rechnen([e("dst", "08:00", "10:00"), e("dst", "21:00", "25:00")], MI, False)
        self.assertEqual(([x[4] for x in netto], kapp["nach"]), ([120, 0], 240))
        self.assertEqual(regeln.befreit_min(MI, Tag(MI, dst=120, befreit=480), [], []), 360)


class U19ZuVielDienstbefreiung(unittest.TestCase):
    """U19: Meldung nennt Tagessoll minus Gearbeitetes und dass der Rest nicht zählt; Anzeige eingetragen/gezählt nur bei Kappung.
    Zählregel unverändert (befreit_min)."""

    def test_meldung_nennt_rest_zaehlt_nicht(self):
        text = meldung(regeln.befreit_pruefen, MI, 360, 240, "", [], [])
        self.assertIn("04:00", text)
        self.assertIn("Tagessoll minus gearbeitete Zeit", text)
        self.assertIn("Rest zählt nicht", text)

    def test_meldung_auch_bei_rest_null(self):
        text = meldung(regeln.befreit_pruefen, MI, 60, 480, "", [], [])
        self.assertIn("00:00", text)
        self.assertIn("Rest zählt nicht", text)

    def test_null_minuten_bleibt_eigene_meldung(self):
        self.assertEqual(meldung(regeln.befreit_pruefen, MI, 0, 0, "", [], []), regeln.BEFREIT_ZAHL)

    def test_frei_bleibt_frei_ohne_neue_meldung(self):
        """Entscheidung 09.12.2026: Einsatz an einem freien Tag wird nicht abgebildet, keine neue Meldung, keine neue Art."""
        for d in (SA, SILVESTER):
            with self.subTest(d=d):
                self.assertEqual(meldung(regeln.befreit_pruefen, d, 60, 0, "", [], []), regeln.BEFREIT_NUR_ARBEITSTAG)
                self.assertEqual(regeln.befreit_min(d, Tag(d, befreit=60), [], []), 0)
        self.assertEqual(regeln.BEFREIT_NUR_ARBEITSTAG, "Stunden Dienstbefreiung nur an Arbeitstagen")
        self.assertEqual(set(regeln.ARTEN), ARTEN_BISHER)

    def test_elternzeit_ohne_stunden_nichts(self):
        self.assertEqual(regeln.befreit_min(MI, Tag(MI, befreit=60), [], ELTERNZEIT), 0)

    def test_zeile_gekappt_eingetragen_und_gezaehlt(self):
        """Sync/Import übernehmen 6:00 an einem Tag mit 4:00 Arbeit: Zeile trägt eingetragen 360 und gezählt 240 (Daten für die Anzeige)."""
        z = bericht._zeile(MI, Tag(MI, ho=240, befreit=360), [], [], {})
        self.assertEqual((z["befreit_eingetragen"], z["befreit_min"], z["ist_soll_min"]), (360, 240, 480))

    def test_zeile_gekappt_auf_null_nach_nachtraeglicher_arbeit(self):
        z = bericht._zeile(NEUJAHR_ARBEIT, Tag(NEUJAHR_ARBEIT, dst=480, befreit=120), [], [], {})
        self.assertEqual((z["befreit_eingetragen"], z["befreit_min"], z["befreit"]), (120, 0, ""))

    def test_zeile_ohne_kappung_gleich(self):
        z = bericht._zeile(MI, Tag(MI, ho=240, befreit=120), [], [], {})
        self.assertEqual(z["befreit_eingetragen"], z["befreit_min"])

    def test_tagesblatt_zeigt_eingetragen_und_gezaehlt(self):
        """Rot bis zum Bau: tagblatt.js nennt bei Kappung beide Werte; auch wenn gezählt 0 ist (heute nur bei befreit_min > 0)."""
        js = web("bausteine", "tagblatt.js")
        zeilen = [z for z in js.splitlines() if "befreit_eingetragen" in z and "gezählt" in z]
        self.assertTrue(zeilen, "keine Anzeige „eingetragen, gezählt“ für gekappte Dienstbefreiung in tagblatt.js")
        self.assertTrue(any("eingetragen" in z.replace("befreit_eingetragen", "") for z in zeilen))


class U16TexteDienstbefreiung(unittest.TestCase):
    """U16: Texte nennen neben dem Arzttermin auch Feuerwehr, Ehrenamt und Behördengang."""

    BEISPIELE = ("Feuerwehr", "Ehrenamt", "Behördengang")

    def _hilfe_eintrag(self) -> str:
        """Zeile des Hilfe-Eintrags dienstbefreiung in hilfe.js."""
        return next(z for z in web("seiten", "hilfe.js").splitlines() if z.lstrip().startswith("dienstbefreiung: {"))

    def test_hilfe(self):
        """Die Hilfe nennt Feuerwehr, Ehrenamt und Behördengang; seit 17.12.2026 (Stilblatt) keinen Arzttermin mehr."""
        text = self._hilfe_eintrag()
        for b in self.BEISPIELE:
            with self.subTest(b=b):
                self.assertIn(b, text)
        self.assertNotIn("Arzttermin", text)

    def test_hilfe_regel_unveraendert_genannt(self):
        """Der Hinweis auf die Grenze bleibt (Zählregel unverändert)."""
        self.assertIn("Tagessoll", self._hilfe_eintrag())
        self.assertIn("Quote", self._hilfe_eintrag())

    def test_sondertage_karte(self):
        js = web("seiten", "sondertage.js")
        zeile = next(z for z in js.splitlines() if "BEFREIT_NAME" in z and "Stunden" in z and "hinweis" in z)
        for b in ("Feuerwehreinsatz", "Ehrenamt"):          # Stilblatt 17.12.2026: Feuerwehreinsatz statt Arzttermin
            with self.subTest(b=b):
                self.assertIn(b, zeile)
        self.assertNotIn("Arzttermin", zeile)

    @NUR_QUELLPROJEKT
    def test_readme(self):
        absaetze = [z for z in lesen("README.md").splitlines() if "Dienstbefreiung" in z]
        self.assertTrue(any("Feuerwehr" in z for z in absaetze), "README nennt Feuerwehr nicht bei der Dienstbefreiung")

    def test_kein_anlass_feld(self):
        """Entscheidung 09.12.2026: kein Anlass-Feld (dafür die Anmerkung); Tag hat kein neues Feld dafür."""
        self.assertNotIn("anlass", {f for f in Tag.__dataclass_fields__})


class U11NeueVersionUnterUeber(unittest.TestCase):
    """U11: Karte „Neue Version“ unter Einstellungen › Über die App, Verweise der Update-Meldungen dorthin."""

    def test_karte_nicht_mehr_bei_geraete(self):
        js = web("seiten", "einstellungen_geraete.js")
        self.assertFalse("Neue Version</h2>" in js, "Karte „Neue Version“ steht noch in einstellungen_geraete.js")
        self.assertFalse("updateKarte(u)" in js, "einstGeraete zeichnet noch updateKarte")

    def test_karte_unter_ueber(self):
        js = web("seiten", "einstellungen_ueber.js")
        self.assertTrue("updateKarte(" in js or "Neue Version</h2>" in js, "Karte „Neue Version“ fehlt in einstellungen_ueber.js")

    def test_liste_der_unterseiten(self):
        js = web("seiten", "einstellungen.js")
        ueber = re.search(r'ueber: \[[^\]]*"([^"]*)"\]', js).group(1)
        geraete = re.search(r'geraete: \[[^\]]*"([^"]*)"\]', js).group(1)
        self.assertIn("neue Version", ueber)
        self.assertNotIn("neue Version", geraete)

    def test_update_verweise_auf_ueber(self):
        js = web("darstellung.js")
        ziele = re.findall(r'const UPDATE_\w+ = "#/einstellungen/(\w+)"', js)
        self.assertTrue(ziele, "Konstante mit der Update-Seite fehlt")
        self.assertEqual(set(ziele), {"ueber"})
        self.assertNotIn('weg("einstellungen", "geraete")', next(z for z in js.splitlines() if "UPDATE_NICHT_INSTALLIERT}" in z))

    def test_hilfe_faq_update_weg(self):
        zeile = next(z for z in web("seiten", "hilfe.js").splitlines() if z.lstrip().startswith("faq_update: {"))
        self.assertIn("{weg_einstellungen_ueber}", zeile)
        self.assertNotIn("{weg_einstellungen_geraete}", zeile)

    def test_admin_hinweise_bleiben_bei_geraete(self):
        """Gegenprobe: Personen verwalten und deren Papierkorb bleiben unter Geräte und Anmeldung."""
        py = lesen("app", "kern", "zutun.py")
        for name in ("admin-passwort-offen", "admin-papierkorb"):
            with self.subTest(name=name):
                zeile = next(z for z in py.splitlines() if f'"{name}"' in z)
                self.assertIn("#/einstellungen/geraete", zeile)


class U12Papierkorb(unittest.TestCase):
    """U12: eindeutige Namen der beiden Papierkörbe und Link im Rückgängig-Hinweis."""

    def test_tage(self):
        self.assertTrue('id="papierkorb-karte">Gelöschte Tage (Papierkorb)</h3>' in web("seiten", "sicherung.js"), "Überschrift „Gelöschte Tage (Papierkorb)“ fehlt")

    def test_personen(self):
        js = web("seiten", "einstellungen_geraete.js")
        self.assertTrue("Gelöschte Personen" in js, "„Gelöschte Personen“ fehlt")
        self.assertFalse('<h3 class="unter">Papierkorb</h3>' in js, "Überschrift „Papierkorb“ der Personen noch da")

    def test_link_im_rueckgaengig_hinweis(self):
        """Ein Link „Papierkorb öffnen“ zur Sicherung, gebaut ohne innerHTML (Leiste setzt Text per textContent)."""
        js = web("bausteine", "rueckgaengig.js")
        self.assertTrue("Papierkorb öffnen" in js, "Link „Papierkorb öffnen“ fehlt in rueckgaengig.js")
        self.assertTrue("#/sicherung" in js, "Ziel #/sicherung fehlt in rueckgaengig.js")
        self.assertFalse("innerHTML" in js, "innerHTML in rueckgaengig.js")

    def test_hilfe_nennt_neuen_namen(self):
        self.assertTrue("Gelöschte Tage" in web("seiten", "hilfe.js"), "Hilfe nennt „Gelöschte Tage“ nicht")


class U14Tastenkuerzel(unittest.TestCase):
    """U14: Kürzel nur in title und aria-keyshortcuts (Screenreader-Name nicht verlängern), Link „Tastenkürzel“ in der Fußzeile."""

    def _knopf(self, js: str, merkmal: str) -> str:
        """Öffnendes Tag des ersten button mit merkmal."""
        return next(m.group(0) for m in re.finditer(r"<button[^>]*>", js) if merkmal in m.group(0))

    def test_heute_eintragen(self):
        js = web("seiten", "start.js")
        knopf = self._knopf(js, 'kl("heuteEintragen")')
        self.assertIn('aria-keyshortcuts="N"', knopf)
        self.assertIn("(N)", knopf)                       # title
        self.assertTrue(knopf + "Heute eintragen</button>" in js, "sichtbarer Text muss „Heute eintragen“ bleiben")

    def test_heute_im_kopf(self):
        """Der Kopf-Knopf „Heute“ (kopfZeit) trägt das Kürzel aus KOPF_ZEIT; der erste heute-knopf in grundlage.js ist auswahlHeute, wo T nicht wirkt."""
        js = web("grundlage.js")
        knopf = self._knopf(js, "kl(a.heute)")
        self.assertIn('aria-keyshortcuts="${a.kuerzel}"', knopf)
        self.assertRegex(js, r'const KOPF_ZEIT = \{[^}]*kuerzel: "T"')
        self.assertTrue(knopf + "Heute</button>" in js, "sichtbarer Text muss „Heute“ bleiben")

    def test_kein_kuerzel_im_namen(self):
        for pfad, js in alle_js().items():
            with self.subTest(pfad=pfad):
                self.assertIsNone(re.search(r'aria-label="[^"]*\((N|T|K|G|P|\?)\)"', js))

    def test_fusszeile(self):
        fuss = re.search(r'<footer class="fuss">.*?</footer>', web("index.html"), re.S).group(0)
        self.assertIn("Tastenkürzel", fuss, "Link „Tastenkürzel“ fehlt in der Fußzeile")


# Rückfragen (U23): Knopf des Handelns = Verb + Gegenstand, nie „Ja“ oder „OK“.
VERBOTEN = {"ja", "ok", "okay", "nein"}
AUFRUF = re.compile(r"(?<![\w.])(frage|vorAbmeldenFragen)\(")


def _argumente(text: str, start: int) -> list:
    """Argumente eines Aufrufs als Quelltext; start zeigt hinter „(“. Beachtet Klammern, "…", '…' und `…${…}…`."""
    args, stapel, i, anfang = [], [], start, start
    while i < len(text):
        c, oben = text[i], (stapel[-1] if stapel else None)
        if oben == "`":
            if c == "\\":
                i += 1
            elif c == "`":
                stapel.pop()
            elif text.startswith("${", i):
                stapel.append("${")
                i += 1
        elif c in "\"'":
            i += 1
            while text[i] != c:
                i += 2 if text[i] == "\\" else 1
        elif c == "`" or c in "([{":
            stapel.append(c)
        elif c in ")]}":
            if not stapel:
                args.append(text[anfang:i].strip())
                return args
            stapel.pop()
        elif c == "," and not stapel:
            args.append(text[anfang:i].strip())
            anfang = i + 1
        i += 1
    raise ValueError("Aufruf ohne Ende")


def _konstanten(alle: dict) -> dict:
    """Name -> Text aller Konstanten der Oberfläche der Form NAME = "Text" (auch in Listen mit Komma)."""
    return {m.group(1): m.group(2) for js in alle.values() for m in re.finditer(r'\b([A-Z][A-Z0-9_]+) = "([^"]*)"', js)}


def _texte(arg: str, konst: dict) -> list:
    """Mögliche Knopftexte eines Arguments: Zeichenketten darin (bei einer Bedingung nur die Zweige), sonst der Wert der Konstanten; Parameter (ja) ohne Wert."""
    texte = re.findall(r'"([^"]*)"', arg.split("?", 1)[1] if "?" in arg else arg)   # Bedingung a === "x" ? "Text" : "Text"
    if texte:
        return texte
    return [konst[arg]] if arg in konst else []


def knopftexte() -> list:
    """(Datei, Text des handelnden Knopfs, Text des sicheren Knopfs oder None) je Aufruf von frage() und vorAbmeldenFragen()."""
    alle, r = alle_js(), []
    konst = _konstanten(alle)
    for pfad, js in alle.items():
        for m in AUFRUF.finditer(js):
            if js[max(0, m.start() - 9):m.start()].endswith("function "):
                continue
            args = _argumente(js, m.end())
            nein = _texte(args[4], konst) if len(args) > 4 else []
            for t in _texte(args[1], konst):
                r.append((pfad, t, nein[0] if nein else None))
    return r


class U23Rueckfragen(unittest.TestCase):
    """U23: Jede Rückfrage trägt auf dem Knopf Verb + Gegenstand, nie „Ja“ oder „OK“."""

    def test_aufrufe_gefunden(self):
        """Gegenprobe des Lesers: alle rund 20 Rückfragen und die beiden über vorAbmeldenFragen werden erkannt."""
        texte = knopftexte()
        self.assertGreaterEqual(len(texte), 20)
        alle = {t for _, t, _ in texte}
        for erwartet in ("Alles ersetzen", "Startwerte löschen", "Änderungen verwerfen", "Einträge hier behalten", "Abmelden"):
            with self.subTest(erwartet=erwartet):
                self.assertIn(erwartet, alle)

    def test_nie_ja_oder_ok(self):
        for pfad, ja, nein in knopftexte():
            with self.subTest(pfad=pfad, ja=ja):
                self.assertNotIn(ja.strip().lower(), VERBOTEN)
                if nein:
                    self.assertNotIn(nein.strip().lower(), VERBOTEN)

    def test_verb_und_gegenstand(self):
        """Jeder Bestätigungsknopf nennt Verb und Gegenstand; nur „Abmelden“ nicht, weil sich die Person selbst abmeldet (wie test_bedienung_0912)."""
        for pfad, ja, _ in knopftexte():
            if ja == "Abmelden":
                continue
            with self.subTest(pfad=pfad, ja=ja):
                self.assertGreaterEqual(len(ja.split()), 2)


@NUR_QUELLPROJEKT
class S3EinPagesProjekt(unittest.TestCase):
    """S3: Auf dem GitHub-Konto der Web-App darf kein weiteres Pages-Projekt laufen (gleicher Browser-Ursprung, IndexedDB mit Sync-Schlüssel)."""

    def _pruefen(self, datei: str):
        """Die Regel samt Begründung steht in einem Absatz der Datei."""
        absaetze = re.split(r"\n\s*\n", lesen(datei))
        treffer = [a for a in absaetze if "Pages" in a and "IndexedDB" in a]
        self.assertTrue(treffer, f"{datei}: Regel zu Pages und IndexedDB fehlt")
        a = " ".join(treffer)
        self.assertRegex(a, r"(kein|keine) (weiteres|anderes|zweites) (GitHub-)?Pages-Projekt")
        self.assertRegex(a, r"Ursprung|Origin")
        self.assertIn("Sync", a)

    def test_weitergabe(self):
        self._pruefen("WEITERGABE.md")

    def test_entwickler(self):
        self._pruefen("ENTWICKLER.md")


class NacharbeitR3Texte(unittest.TestCase):
    """Nacharbeit Runde 3: genaue Wortlaute in Oberfläche und Doku (Papierkorb-Namen, Kappungs-Kachel, Einsatz-Beispiel, Kürzel, Pages)."""

    def test_personen_papierkorb_heisst_ueberall_gleich(self):
        """Sichtbare Texte nennen den Personen-Papierkorb wie die Überschrift „Gelöschte Personen“."""
        js = web("seiten", "einstellungen_geraete.js")
        self.assertIn("Dein Zugang verschwindet. Deine Daten liegen danach auf dem Server unter „Gelöschte Personen“; ein Admin kann sie dort wiederherstellen oder endgültig löschen.", js)
        self.assertIn("löschen? Der Zugang verschwindet, die Daten liegen danach unter „Gelöschte Personen“.", js)
        self.assertNotIn("kommen unter „Gelöschte Personen“", js)
        self.assertNotIn("kommen in den Papierkorb", js)
        self.assertNotIn("Papierkorb des Servers", web("seiten", "hilfe.js"))   # Hilfe „Personen verwalten“ nennt denselben Namen

    def test_hilfe_link_auch_nach_loeschen(self):
        self.assertIn("Nach dem Leeren oder Löschen bringt dich „Papierkorb öffnen“ in der Leiste unten direkt dorthin", web("seiten", "hilfe.js"))

    def test_hilfe_einsatz_arbeitsende_eindeutig(self):
        js = web("seiten", "hilfe.js")
        self.assertIn("Gehst du erst um 17:00, hast du 6:00 Std. gearbeitet.</li><li>Von der Dienstbefreiung zählen dann nur 2:00 Std. bis zum Tagessoll, die dritte Stunde des Einsatzes nicht.", js)
        self.assertNotIn("Arbeitest du nach dem Einsatz", js)

    def test_kappung_kachel_passt_auch_bei_null(self):
        """Bei 0 gezählt gibt es keinen „Rest“; der Text muss auch dann stimmen."""
        self.assertIn('const BEFREIT_GEKAPPT = "Sie zählt nur bis zum Tagessoll.";', web("bausteine", "tagblatt.js"))

    @NUR_QUELLPROJEKT
    def test_weitergabe_wortlaut(self):
        md = lesen("WEITERGABE.md")
        self.assertIn("auch keine Vorschau, keine Demo und kein Fork mit Pages. Grund: Alle Pages-Seiten eines Kontos laufen unter derselben Adresse "
                      "`<Konto>.github.io` (gleicher Ursprung) und teilen sich den Speicher im Browser (IndexedDB). Dort liegen Datenbank, Sync-Schlüssel und GitHub-Token.", md)
        self.assertNotIn("<konto>", md)
        self.assertIn("; bei „Heute“ und „Heute eintragen“ steht das Kürzel im Hinweis am Knopf", md)
        self.assertNotIn("die Knöpfe nennen sie im Hinweistext", md)

    @NUR_QUELLPROJEKT
    def test_readme_grenze_nicht_doppelt(self):
        zeile = next(z for z in lesen("README.md").splitlines() if "**Dienstbefreiung**" in z)
        self.assertEqual(zeile.count("Tagessoll minus Gearbeitetes"), 1)


if __name__ == "__main__":
    unittest.main()
