# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests „Urlaub und Sondertage öffnen im laufenden Jahr“ (Auftrag 05.12.2026): Keine Jahresseite springt beim Seitenwechsel still ins Folgejahr,
das gewählte Jahr bleibt, die Adresse mit Jahr wirkt, „Urlaub <J+1> planen“ aus Zu tun landet im Folgejahr. Grenzfälle: 1.11., Dezember,
31.12. 23:59 / 1.1. 00:00 (Jahreswechsel, Mitternacht), Schaltjahr 29.02.2028. Die Jahreswahl wird aus zeigen() selbst ausgeführt (alle Zeilen,
die jahr setzen)."""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from datetime import date, datetime

HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.join(HIER, "..")
sys.path.insert(0, WURZEL)
sys.path.insert(0, HIER)
from webtext import block, lesen, ohne_kommentare  # noqa: E402
from kern import zutun  # noqa: E402
from daten import konfig  # noqa: E402
from tests.vorlage import frisch  # noqa: E402

JAHR = 2026                                                                   # laufendes Jahr der Fälle
FOLGEJAHR = JAHR + 1
SCHALTJAHR = 2028
NOVEMBER_ERSTER = "2026-11-01T00:00:00"                                         # Beginn des alten Vorlaufs, Mitternacht
NOVEMBER = "2026-11-20T12:00:00"
DEZEMBER = "2026-12-01T12:00:00"
SILVESTER_SPAET = "2026-12-31T23:59:00"
NEUJAHR_MITTERNACHT = "2027-01-01T00:00:00"
SCHALTTAG = "2028-02-29T12:00:00"
START = "#/start"
JAHR_GRENZEN = "const ZEIT_JAHR_MIN = 1970, ZEIT_JAHR_MAX = 2200;"
# Teile von app.js, die die Jahreswahl in zeigen() braucht; mitgeladen wird nur, was es gibt.
JAHR_TEILE = ("JAHRESSEITEN", "PLAN_VORLAUF_MONAT", "planungsjahre", "adressJahr")
JAHR_ZEILE = re.compile(r"^\s*(?:if \(.*\) )?jahr = .*$", re.M)                 # Zeilen in zeigen(), die das Jahr setzen
ALTER_HILFESATZ = "Ab 1.11. starten Urlaub und Sondertage im Folgejahr"
ALTER_DESIGNFEHLER = "Urlaub startet nicht im Folgejahr"
GESPERRT_KLINGT = "ab 1.11. erreichst du das Folgejahr mit ›"
HILFE_PFEIL = ("Urlaub und Sondertage springen nicht von selbst ins Folgejahr, sie zeigen das laufende oder das zuletzt gewählte Jahr; "
               "ins Folgejahr blätterst du mit ›")
WEITERGABE_PFEIL = "Urlaub und Sondertage springen nicht von selbst ins Folgejahr, das Folgejahr erreichst du mit ›; ab 1.11. reicht auch die Jahr-Leiste der Einstellungen bis dorthin"


def js_teil(js: str, name: str) -> str | None:
    """Quelltext einer Funktion oder einzeiligen Konstante aus app.js, None, wenn es sie nicht (mehr) gibt."""
    for kopf in (f"\nfunction {name}(", f"\nasync function {name}("):
        if kopf in js:
            a = js.index(kopf) + 1
            return js[a:js.index("\n}\n", a) + 2]
    kopf = f"\nconst {name} = "
    if kopf not in js:
        return None
    a = js.index(kopf) + 1
    return js[a:js.index("\n", a)]


def node(prog: str):
    """Führt prog mit node aus und liefert das JSON der letzten Ausgabe."""
    return json.loads(subprocess.run(["node", "-e", prog], capture_output=True, text=True, check=True, encoding="utf-8").stdout)


def jahr_nach_zeigen(faelle: list) -> list:
    """Jahr nach den jahr-Zeilen von zeigen() je Fall (hash, vorige Adresse, vorige Seite, Jahr vorher, heute als lokale Zeit)."""
    js = lesen("app.js")
    zeigen = block(js, "async function zeigen(")
    zeilen = "\n".join(JAHR_ZEILE.findall(zeigen.split("jahrLeiste(name")[0]))
    teile = "\n".join(t for t in (js_teil(js, n) for n in JAHR_TEILE) if t)
    lauf = f"""const lauf = (hash, letzte, letzteSeite, j, d) => {{
  const location = {{hash}}, zeigen = {{letzte, letzteSeite}}, heute = new Date(d); let jahr = j;
  const teile = (hash.replace(/^#\\/?/, "") || "start").split("/"), name = teile[0];
{zeilen}
  return jahr;
}};"""
    return node("\n".join([JAHR_GRENZEN, teile, lauf, f"console.log(JSON.stringify({json.dumps(faelle)}.map(f => lauf(...f))));"]))


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class KeinSprungInsFolgejahr(unittest.TestCase):
    """Urlaub und Sondertage öffnen im laufenden bzw. gewählten Jahr, auch im November und Dezember; kein Sprung beim Hin- und Rückweg."""

    def test_urlaub_und_sondertage_oeffnen_im_laufenden_jahr(self):
        tage = (NOVEMBER_ERSTER, NOVEMBER, DEZEMBER, SILVESTER_SPAET)
        faelle = [[f"#/{seite}", START, "start", JAHR, d] for seite in ("urlaub", "sondertage") for d in tage]
        self.assertEqual(jahr_nach_zeigen(faelle), [JAHR] * len(faelle))

    def test_neujahr_und_schalttag(self):
        faelle = [["#/urlaub", START, "start", FOLGEJAHR, NEUJAHR_MITTERNACHT], ["#/sondertage", START, "start", SCHALTJAHR, SCHALTTAG]]
        self.assertEqual(jahr_nach_zeigen(faelle), [FOLGEJAHR, SCHALTJAHR])

    def test_wechsel_urlaub_jahr_urlaub(self):
        """Urlaub → Jahr → Urlaub im November, Schritt für Schritt mit dem Jahr des vorigen Schritts."""
        jahr = JAHR
        for hash_, vorher, seite in (("#/urlaub", START, "start"), ("#/jahr", "#/urlaub", "urlaub"), ("#/urlaub", "#/jahr", "jahr"),
                                     ("#/sondertage", "#/urlaub", "urlaub"), ("#/krank", "#/sondertage", "sondertage")):
            jahr = jahr_nach_zeigen([[hash_, vorher, seite, jahr, NOVEMBER]])[0]
            self.assertEqual(jahr, JAHR, hash_)

    def test_gewaehltes_folgejahr_bleibt_beim_seitenwechsel(self):
        """Mit › auf das Folgejahr geblättert: Jahr, Krank, Steuer und Einstellungen behalten es (alt: still zurück ins laufende Jahr)."""
        faelle = [[f"#/{ziel}", "#/urlaub", "urlaub", FOLGEJAHR, NOVEMBER] for ziel in ("jahr", "krank", "steuer", "einstellungen")]
        self.assertEqual(jahr_nach_zeigen(faelle), [FOLGEJAHR] * len(faelle))

    def test_gewaehltes_vorjahr_bleibt(self):
        faelle = [["#/urlaub", "#/jahr", "jahr", JAHR - 1, NOVEMBER], ["#/jahr", "#/urlaub", "urlaub", JAHR - 1, DEZEMBER]]
        self.assertEqual(jahr_nach_zeigen(faelle), [JAHR - 1, JAHR - 1])

    def test_blaettern_auf_derselben_adresse_bleibt(self):
        """‹ › ändern nur jahr, die Adresse bleibt; zeigen() darf das Jahr dann nicht zurücksetzen."""
        faelle = [["#/urlaub", "#/urlaub", "urlaub", FOLGEJAHR, DEZEMBER], ["#/urlaub/2027", "#/urlaub/2027", "urlaub", JAHR, DEZEMBER]]
        self.assertEqual(jahr_nach_zeigen(faelle), [FOLGEJAHR, JAHR])

    def test_adresse_mit_jahr_wirkt(self):
        faelle = [["#/urlaub/2027", START, "start", JAHR, NOVEMBER], ["#/sondertage/2028", START, "start", JAHR, SILVESTER_SPAET],
                  ["#/jahr/2019", START, "start", JAHR, NEUJAHR_MITTERNACHT], ["#/urlaub/2028", START, "start", JAHR, SCHALTTAG]]
        self.assertEqual(jahr_nach_zeigen(faelle), [FOLGEJAHR, SCHALTJAHR, 2019, SCHALTJAHR])

    def test_planung_ohne_jahr_bleibt_im_gewaehlten_jahr(self):
        """„#/urlaub/planung“ (Zu tun bei Verfall und Resturlaub-Frist, laufendes Jahr) springt im Dezember nicht ins Folgejahr."""
        self.assertEqual(jahr_nach_zeigen([["#/urlaub/planung", START, "start", JAHR, DEZEMBER]]), [JAHR])

    def test_keine_folgejahr_seiten_mehr(self):
        js = ohne_kommentare(lesen("app.js"))
        self.assertFalse("FOLGEJAHR_SEITEN" in js, "FOLGEJAHR_SEITEN steht noch in app.js")
        self.assertNotIn("planungsjahre", block(js, "async function zeigen("))     # das Startjahr hängt nicht am Vorlauf ab November


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class ZutunPlanungImFolgejahr(unittest.TestCase):
    """Dezember: „Urlaub <J+1> planen“ führt in das Jahr, das der Text nennt; geprüft über die Jahreswahl von zeigen(), nicht über die Schreibweise."""

    def setUp(self):
        """Frische Testdatenbank, Einstellungen ab Werk."""
        self.db = frisch()
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()

    def ziel(self, tag) -> str:
        """Ziel des Eintrags „urlaub-planen-…“ am Tag."""
        (eintrag,) = [e for e in zutun.eintraege(self.db, tag, {}) if e["id"].startswith("urlaub-planen")]
        return eintrag["ziel"]

    def test_ziel_landet_im_folgejahr(self):
        faelle = [[self.ziel(date(2026, 12, 1)), START, "start", JAHR, DEZEMBER],
                  [self.ziel(datetime(2026, 12, 31, 23, 59)), START, "start", JAHR, SILVESTER_SPAET],
                  [self.ziel(date(2027, 12, 1)), START, "start", FOLGEJAHR, "2027-12-01T12:00:00"]]
        self.assertEqual(jahr_nach_zeigen(faelle), [FOLGEJAHR, FOLGEJAHR, FOLGEJAHR + 1])

    def test_ziel_bleibt_auf_der_urlaubsseite(self):
        self.assertTrue(self.ziel(date(2026, 12, 1)).startswith("#/urlaub"))


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class VorlaufBleibt(unittest.TestCase):
    """Was der Vorlauf ab November weiter steuert: planungsjahre gleich im Kern, Jahr-Leiste unter Einstellungen › Arbeitszeit; Brückentage nicht mehr."""
    TAGE = ("2026-10-31", "2026-11-01", "2026-12-31", "2027-01-01", "2028-02-29")

    def test_planungsjahre_wie_im_kern(self):
        js = lesen("app.js")
        prog = "\n".join([js_teil(js, "PLAN_VORLAUF_MONAT"), js_teil(js, "planungsjahre"),
                          f"console.log(JSON.stringify({json.dumps(self.TAGE)}.map(t => planungsjahre(new Date(t + 'T12:00:00')))));"])
        self.assertEqual(node(prog), [zutun.planungsjahre(date.fromisoformat(t)) for t in self.TAGE])
        self.assertEqual(zutun.PLAN_VORLAUF_MONAT, 11)

    def test_jahr_leiste(self):
        """Jahresseiten blättern frei ins Folgejahr und weiter (› nie gesperrt); Arbeitszeit reicht bis zum letzten Planungsjahr."""
        js = lesen("app.js")
        vorab = """const knopf = () => ({disabled: false, textContent: "", classList: {toggle: () => {}}});
const feld = {"#j-anzeige": knopf(), "#j-vor": knopf(), "#j-heute": knopf()}; const $ = s => feld[s];
const document = {querySelector: () => ({style: {}})}; let heute, jahr;
const lauf = (d, j, name, unter) => { heute = new Date(d); jahr = j; jahrLeiste(name, unter); return [jahr, feld["#j-vor"].disabled]; };"""
        teile = [js_teil(js, n) for n in ("JAHRESSEITEN", "PLAN_VORLAUF_MONAT", "planungsjahre", "jahrLeiste")]
        faelle = [[NOVEMBER, JAHR, "urlaub"], [NOVEMBER, FOLGEJAHR, "urlaub"], [SILVESTER_SPAET, SCHALTJAHR, "sondertage"],
                  [NOVEMBER, FOLGEJAHR + 1, "einstellungen", "arbeitszeit"], [DEZEMBER, JAHR, "einstellungen", "arbeitszeit"],
                  [NEUJAHR_MITTERNACHT, FOLGEJAHR + 1, "einstellungen", "arbeitszeit"]]
        r = node("\n".join([vorab, *teile, f"console.log(JSON.stringify({json.dumps(faelle)}.map(f => lauf(...f))));"]))
        self.assertEqual(r, [[JAHR, False], [FOLGEJAHR, False], [SCHALTJAHR, False], [FOLGEJAHR, True], [JAHR, False], [FOLGEJAHR, True]])

    def test_brueckentage_nur_gezeigtes_jahr(self):
        """Brückentage zeigen seit 05.12.2026 nur das gezeigte Jahr (Entscheidung des Entwicklers), keine zweite Karte ab 1.11."""
        js = lesen("app.js")
        self.assertNotIn("brueckenJahre", js)
        self.assertIn("brueckenKarte(jahr, u.brueckentage)", js)


class TexteOhneFolgejahrStart(unittest.TestCase):
    """Hilfe, Doku und Design-Zustände beschreiben keinen Start im Folgejahr mehr; was weiter gilt, bleibt beschrieben."""

    def datei(self, pfad: str) -> str:
        """Text einer Datei im Repo."""
        with open(os.path.join(WURZEL, pfad), encoding="utf-8") as f:
            return f.read()

    def test_hilfe(self):
        js = lesen("app.js")
        self.assertFalse(ALTER_HILFESATZ in js, "Hilfe nennt noch den Start im Folgejahr")
        self.assertNotIn("ab 1.11. je eine Karte", js)                                     # Brückentage nur fürs gezeigte Jahr (05.12.2026)
        self.assertIn("Ab 1.11. wählst du oben auf der Seite auch das Folgejahr", js)          # Einstellungen › Arbeitszeit bleibt

    def test_folgejahr_mit_pfeil_ohne_sperre(self):
        """› ist auf den Jahresseiten das ganze Jahr frei; nur die Jahr-Leiste der Einstellungen wartet auf den 1.11."""
        self.assertFalse(GESPERRT_KLINGT in lesen("app.js"), "Hilfe klingt, als sei › vor dem 1.11. gesperrt")
        self.assertIn(HILFE_PFEIL, lesen("app.js"))

    @unittest.skipUnless(os.path.isfile(os.path.join(WURZEL, "WEITERGABE.md")), "nur im Quellprojekt")
    def test_weitergabe_folgejahr_mit_pfeil(self):
        """WEITERGABE.md beschreibt › ohne scheinbare Sperre vor dem 1.11."""
        weitergabe = self.datei("WEITERGABE.md")
        self.assertFalse(GESPERRT_KLINGT in weitergabe, "WEITERGABE klingt, als sei › vor dem 1.11. gesperrt")
        self.assertIn(WEITERGABE_PFEIL, weitergabe)

    def test_kommentar_jahr_leiste(self):
        self.assertFalse("Urlaub ab 1.11." in self.datei("app/web/grundlage.js"), "Kommentar der Jahr-Leiste")

    def test_doku(self):
        for pfad in ("README.md", "ENTWICKLER.md"):
            text = self.datei(pfad)
            for alt in ("FOLGEJAHR_SEITEN", "starten ab 1.11. im Folgejahr", "starten dann im Folgejahr"):
                self.assertFalse(alt in text, f"{pfad}: {alt}")

    def test_design_zustand_erwartet_kein_folgejahr(self):
        self.assertFalse(ALTER_DESIGNFEHLER in self.datei("werkzeuge/pruefen/zustaende/urlaub.mjs"), "urlaub.mjs erwartet noch 2027")


if __name__ == "__main__":
    unittest.main()
