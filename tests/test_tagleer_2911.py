# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Auftrag 29.11.2026, Team tagleer: Leerzustände und Formular der Seiten Tag, Woche und Monat.

P1 Abstand Gleitzeit-Verlauf zu den Knöpfen der Seite Tag, P5 „+ neuer Eintrag“ öffnet dasselbe Formular wie „Bearbeiten“,
P7 Leer-Hinweise nur in der laufenden Woche, P8 „Für diesen Tag eintragen“, P9 Monat ohne Leerkarte und ohne „Heute eintragen“.
Die HTML-Bauer laufen in Node mit erfundenen Tagen (nur Anzeige), was am DOM hängt, prüfen Ausschnitte des Quelltexts."""
import json
import re
import os
import shutil
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "app"))
sys.path.insert(0, HIER)
from webtext import block, lesen  # noqa: E402
from test_ui_abwesenheit import ZEIT_HELFER  # noqa: E402
from test_ui_zeit import STUBS, TAGBLATT, node  # noqa: E402
from test_eintraege import TAG, block_von, seite_tag, tag_aus  # noqa: E402
from tests.vorlage import frisch  # noqa: E402
from routen.routen_zeiten import tag_speichern  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
VORHER = STUBS + "\n" + ZEIT_HELFER + "\nlet stempelHeute = () => false;"   # Stempeluhr steht (stempeluhr.js fehlt hier)


def leer_tag(datum: str, **mehr) -> dict:
    """Ein Arbeitstag ohne Eintrag, wie GET /woche ihn liefert (Soll 8 Stunden)."""
    return {"datum": datum, "tag": int(datum[8:]), "wt": "Mo", "ho": "", "dst": "", "art": "", "notiz": "", "frei": False, "feiertag": "",
            "soll": "08:00", "tagessoll_zeit": "08:00", "soll_min": 480, "ist_soll_min": 0, "zukunft": False, "saldo": "", **mehr}


@MIT_NODE
class LeerkarteTag(unittest.TestCase):
    """P8: Die Leerkarte der Seite Tag nennt den Tag: heute „Heute eintragen“, sonst „Für diesen Tag eintragen“; beide öffnen genau diesen Tag."""

    def karte(self, tage: list, d: str, heute: str) -> str:
        """Liefert das HTML der Karte für einen leeren Tag."""
        return node(TAGBLATT, f"zeitLeerHtml({json.dumps(tage)}, {json.dumps(d)}, {json.dumps(heute)})", vorher=VORHER)

    def test_heute(self):
        h = self.karte([leer_tag("2026-11-18")], "2026-11-18", "2026-11-18")
        self.assertIn(">Heute eintragen</button>", h)
        self.assertIn('data-klick="eintragNeu" data-arg="[&quot;2026-11-18&quot;]"', h)

    def test_frueherer_tag(self):
        h = self.karte([leer_tag("2026-10-05")], "2026-10-05", "2026-11-18")
        self.assertIn(">Für diesen Tag eintragen</button>", h)
        self.assertNotIn("Heute eintragen", h)
        self.assertIn('data-arg="[&quot;2026-10-05&quot;]"', h)

    def test_spaeterer_tag_im_neuen_jahr(self):
        # vorab eintragen, über den Jahreswechsel und am Schalttag 2028
        for d in ("2027-01-04", "2028-02-29"):
            h = self.karte([leer_tag(d, zukunft=True)], d, "2026-12-31")
            self.assertIn(">Für diesen Tag eintragen</button>", h, d)
            self.assertIn(f'data-arg="[&quot;{d}&quot;]"', h, d)

    def test_laufende_uhr_zaehlt_als_eintrag(self):
        # Läuft die Stempeluhr seit heute, ist der heutige Tag nicht leer (Ist zählt live mit); ein anderer Tag bleibt leer
        laeuft = "stempelHeute = () => true;"
        h = node(TAGBLATT, 'zeitLeerHtml([{datum: "2026-11-18", ho: "", dst: "", art: "", notiz: ""}], "2026-11-18", "2026-11-18")', vorher=VORHER + laeuft)
        self.assertEqual(h, "")
        h = node(TAGBLATT, 'zeitLeerHtml([{datum: "2026-11-17", ho: "", dst: "", art: "", notiz: ""}], "2026-11-17", "2026-11-18")', vorher=VORHER + laeuft)
        self.assertIn("Für diesen Tag eintragen", h)

    def test_kommen_auf_der_seite_nimmt_die_karte_weg(self):
        # Kommen auf der Seite Tag zeichnet nur Karte und Zeile neu (tagLaufend): dabei verschwindet die Leerkarte mit
        self.assertIn('if (zeile) $("#inhalt .zeit-leer")?.remove();', block(lesen(TAGBLATT), "function tagLaufend("))

    def test_mit_eintrag_keine_karte(self):
        for mehr in ({"ho": "04:00"}, {"art": "urlaub"}, {"notiz": "Arzt"}, {"dst": "00:01"}):
            self.assertEqual(self.karte([leer_tag("2026-11-18", **mehr)], "2026-11-18", "2026-11-18"), "", mehr)

    def test_seite_tag_prueft_nur_den_gezeigten_tag(self):
        self.assertIn("zeitLeerHtml([t], d, heuteIso, stempel)", block(lesen("seiten/tag.js"), "async function seiteTag("))


@MIT_NODE
class LeerhinweisNurInDerLaufendenWoche(unittest.TestCase):
    """P7: „noch nichts eingetragen“ in der Tageszeile steht nur in der laufenden Woche (ISO-KW), frühere Tage bleiben ohne den Satz leer."""

    def zeile(self, d: str, heute: str, **mehr) -> str:
        """Liefert das HTML der Tageszeile für einen leeren Tag."""
        return node(TAGBLATT, f"tagZeileHtml({json.dumps(leer_tag(d, **mehr))}, {json.dumps(heute)}, saldoKlasse)", vorher=VORHER)

    def test_laufende_woche(self):
        self.assertIn("noch nichts eingetragen", self.zeile("2026-11-16", "2026-11-18"))

    def test_fruehere_woche(self):
        h = self.zeile("2026-11-13", "2026-11-18")
        self.assertNotIn("noch nichts eingetragen", h)
        self.assertIn('data-d="2026-11-13"', h)                                   # die Zeile bleibt (erkennbar leer, ohne Ist)

    def test_jahreswechsel_gleiche_kw(self):
        # 28.12.2026 und 01.01.2027 liegen beide in KW 53/2026
        self.assertIn("noch nichts eingetragen", self.zeile("2026-12-28", "2027-01-01"))

    def test_jahreswechsel_vorwoche(self):
        self.assertNotIn("noch nichts eingetragen", self.zeile("2027-01-03", "2027-01-04"))   # Sonntag vor dem Montag

    def test_schaltjahr(self):
        self.assertIn("noch nichts eingetragen", self.zeile("2028-02-28", "2028-02-29"))
        self.assertNotIn("noch nichts eingetragen", self.zeile("2028-02-27", "2028-02-29"))

    def test_monatsliste_behaelt_den_hinweis(self):
        # Monat (rechts das Soll): die Liste nennt jeden früheren Tag ohne Eintrag weiter (P7 gilt für Woche und Tag)
        h = node(TAGBLATT, f"tagZeileHtml({json.dumps(leer_tag('2026-11-02'))}, '2026-11-18', saldoKlasse, false, true)", vorher=VORHER)
        self.assertIn("noch nichts eingetragen", h)

    def test_ohne_soll_kein_satz(self):
        self.assertNotIn("noch nichts eingetragen", self.zeile("2026-11-16", "2026-11-18", soll="", tagessoll_zeit="", soll_min=0, frei=True))

    def test_spaeterer_tag_zeigt_sein_soll(self):
        self.assertIn("Soll 8:00", self.zeile("2026-11-20", "2026-11-18", zukunft=True).replace("08:00", "8:00"))


class LeerkarteWocheUndMonat(unittest.TestCase):
    """P7 Woche: Leerkarte nur in der laufenden Woche. P9 Monat: nie Leerkarte, kein „Heute eintragen“ (Aktion bleibt für Übersicht und Taste N)."""

    def test_woche_nur_laufend(self):
        self.assertIn("w.heute_in_woche ? zeitLeerHtml(w.tage, heuteIso, heuteIso)", block(lesen("seiten/woche.js"), "async function seiteWoche("))

    def test_monat_ohne_leerkarte_und_knopf(self):
        monat = block(lesen("seiten/monat.js"), "async function seiteMonat(")
        for weg in ("zeitLeerHtml(", "heuteEintragen", "Heute eintragen"):
            self.assertNotIn(weg, monat)
        self.assertIn('kl("stempelBlatt")', monat)                               # Stempeluhr und Monats-PDF bleiben

    def test_aktion_bleibt(self):
        self.assertIn("heuteEintragen", lesen("anlauf.js"))
        self.assertIn('kl("heuteEintragen")', lesen("seiten/start.js"))


class NeuerEintragWieBearbeiten(unittest.TestCase):
    """P5: „+ neuer Eintrag“ öffnet dasselbe Formular wie „Bearbeiten“ (tagBearbeiten) mit einem leeren Block dazu, kein eigenes Blatt mehr."""

    def test_knopf(self):
        tb = lesen(TAGBLATT)
        knopf = tb[tb.index("const eintragNeuHtml"):].split("\n", 1)[0]
        self.assertIn(">+ neuer Eintrag</button>", knopf)
        self.assertIn('kl("eintragNeu", d)', knopf)
        self.assertNotIn("data-eintrag", knopf)                                  # nicht mehr das Blatt eines Eintrags
        self.assertIn("eintragNeuHtml(d)", lesen("seiten/tag.js"))

    def test_aktion_fragt_und_oeffnet_das_formular(self):
        f = block(lesen(TAGBLATT), "async function eintragNeu(")
        self.assertIn("zeitVerwerfenOk()", f)
        self.assertIn("tagBearbeiten(datum, true)", f)
        self.assertIn("eintragNeu,", lesen("anlauf.js"))

    def test_formular_legt_block_an(self):
        f = block(lesen(TAGBLATT), "async function tagBearbeiten(")
        self.assertIn("async function tagBearbeiten(datum, neu, nachtrag = [])", f)
        self.assertIn('if (neu && (z.ho || z.dst)) { $("#e-einzel").open = true; $("#e-plus").click(); if (ziel) delete ziel.dataset.geaendert; else blattWache = null; }', f)   # der leere Block fragt beim Schließen nicht

    def test_kein_eigenes_blatt_fuer_neu(self):
        f = block(lesen(TAGBLATT), "async function eintragBearbeiten(")
        for weg in ("Neuer Eintrag", "i < 0"):
            self.assertNotIn(weg, f)
        self.assertNotIn("i < 0", block(lesen(TAGBLATT), "function eintragDaten("))


class NeuerEintragSpeichern(unittest.TestCase):
    """P5 (aus test_eintraege übernommen, seit „+ neuer Eintrag“ das Formular nutzt): Ein weiterer Block im Formular kommt als „eintraege“ an
    PUT /tag; Stunden ohne Uhrzeit bleiben ein eigener Eintrag, ein leerer Tag bekommt Kommen und Gehen."""

    def setUp(self):
        """Legt eine frische Testdatenbank an."""
        self.db = frisch()

    def test_neu_an_tag_mit_stunden_ohne_uhrzeit(self):
        tag_speichern(self.db, {"datum": TAG.isoformat(), "art": "", "ho": "04:00", "dst": ""})
        tag_speichern(self.db, {"datum": TAG.isoformat(), "art": "", "notiz": "", "eintraege": [{"art": "ho", "dauer": "04:00"}, block_von("ho", "13:00", "14:00")]})
        z = tag_aus(seite_tag(self.db))
        self.assertEqual(z["ho"], "05:00")
        self.assertEqual([(e["kommen"], e["dauer"]) for e in z["eintraege"]], [("", "04:00"), ("13:00", "01:00")])

    def test_neu_an_leerem_tag(self):
        # ein Block mit Uhrzeit schickt das Formular als Kommen–Gehen mit Ort (blockDaten)
        tag_speichern(self.db, {"datum": TAG.isoformat(), "art": "", "notiz": "", "ho": "", "dst": "02:00", "kommen": "09:00", "gehen": "11:00", "pause": "", "ort": "dst"})
        z = tag_aus(seite_tag(self.db))
        self.assertEqual((z["dst"], z["kommen"], z["gehen"]), ("02:00", "09:00", "11:00"))
        self.assertEqual(len(z["eintraege"]), 1)


class AbstandVerlauf(unittest.TestCase):
    """P1: Unter den Knöpfen der Seite Tag hält der Gleitzeit-Verlauf denselben Abstand wie zwischen zwei Karten (Token --karte-luecke der Karten je Design)."""

    def test_abstand_wie_karten(self):
        karte = re.search(r"body\[data-design\] \.card\{[^}]*margin:0 0 (var\(--[\w-]+\))", lesen("grundlage.css")).group(1)
        self.assertIn(f"#tag-knoepfe{{margin-bottom:{karte}}}", lesen("bausteine/gleitzeit_verlauf.css"))


class HilfeNennt(unittest.TestCase):
    """Hilfe (Vertrag V1, nur die eigenen Einträge): „+ neuer Eintrag“ mit dem Formular von „Bearbeiten“, „Für diesen Tag eintragen“ am leeren Tag."""

    def eintrag(self, schluessel: str) -> str:
        """Zeile des Hilfe-Eintrags schluessel aus seiten/hilfe.js."""
        return next(z for z in lesen("seiten/hilfe.js").splitlines() if z.lstrip().startswith(schluessel + ": {titel:"))

    def test_tag_blatt(self):
        text = self.eintrag("tag_blatt")
        self.assertIn("„+ neuer Eintrag“", text)
        self.assertNotIn("„+ Eintrag“", text)
        self.assertIn("„Für diesen Tag eintragen“", text)

    def test_tag_blatt_stempeluhr_nur_heute_mit_modul(self):
        """Den Knopf „Stempeluhr“ gibt es am leeren Tag nur heute und nur mit dem Modul: die Hilfe nennt ihn nur in [[stempel]] beim heutigen Tag."""
        text = self.eintrag("tag_blatt")
        self.assertIn("Heute heißt er „Heute eintragen“[[stempel]], daneben steht „Stempeluhr“[[/]].", text)
        self.assertNotIn("dazu die Stempeluhr", text)

    def test_buchen_nennt_den_knopf_des_leeren_tages(self):
        self.assertIn("„Für diesen Tag eintragen“", self.eintrag("buchen"))


if __name__ == "__main__":
    unittest.main()
