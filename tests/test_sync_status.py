# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""U10 (Plan 09.12.2026): Seite Synchronisieren nach der Einrichtung. Oben eine Statuszeile mit Ampel (Zeichen und Wort, nie nur Farbe), „zuletzt …“,
Zahl der Geräte und „Jetzt synchronisieren“; die eingerichteten Speicherorte stehen gleich darunter, die Liste der Wege und die übrigen Speicherorte
im Aufklapper „Anderen Speicherort einrichten“. Ohne Einrichtung bleibt die Seite, wie sie war. Nur Darstellung, kein Protokoll."""
import json
import os
import shutil
import subprocess
import sys
import unittest
from datetime import date, datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from webtext import block, lesen  # noqa: E402
from test_einheitlich_p1 import SYNC_STUBS, grundlage_konstanten, karten, sync_html  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
ANDERE = '<details class="auf sync-andere" id="sync-andere"'


def vor(minuten: float) -> str:
    """Zeitpunkt vor so vielen Minuten (ISO, UTC)."""
    return (datetime.now(timezone.utc) - timedelta(minutes=minuten)).isoformat(timespec="seconds")


def letzter(minuten: float = 2, ok: bool = True) -> dict:
    """Stand des letzten Laufs vor minuten Minuten."""
    return {"ok": ok, "zeit": vor(minuten), "geraete": 2, "uebernommen": 0, **({} if ok else {"fehler": "Ordner nicht erreichbar"})}


@MIT_NODE
class StatuszeileNachDerEinrichtung(unittest.TestCase):
    """Eingerichtet: Statuszeile oben mit dem einen Knopf „Jetzt synchronisieren“; Wege im Aufklapper."""

    def setUp(self):
        """Windows-App mit GitHub und Cloud-Ordner, vor 2 Minuten synchronisiert, 3 Geräte."""
        self.html = sync_html({"plattform": "desktop", "github": {"repo": "konto/sync", "privat": True}, "ordner": "",
                               "letzter": letzter(2 + 1 / 3), "geraete_aktiv": 3})   # 2 Min. 20 s: Last schiebt es nicht auf 3

    def test_statuszeile_oben(self):
        h = self.html
        status = h[h.index('id="sync-status"'):]
        status = status[:status.index("</div></div>") if "</div></div>" in status else len(status)]
        for teil in ("Alles auf dem Stand", "vor 2 Min.", "3 Geräte", 'data-klick="syncJetzt"'):
            self.assertIn(teil, status, teil)

    def test_keine_doppelten_zeilen(self):
        """Nacharbeit R3: Zahl der Geräte und „zuletzt“ stehen nur in der Statuszeile; die Einzelheiten des Laufs in ihrer Zeile darunter."""
        h = self.html
        for zeile in ("Geräte beim Synchronisieren", "Zuletzt synchronisiert"):
            self.assertNotIn(zeile, h, zeile)
        self.assertIn("2 andere Geräte gelesen, 0 Änderungen übernommen", statuszeile(h))

    def test_ein_knopf_jetzt_synchronisieren(self):
        self.assertEqual(self.html.count('data-klick="syncJetzt"'), 1)

    def test_wege_im_aufklapper(self):
        h = self.html
        self.assertIn(ANDERE, h)
        self.assertIn("<summary>Anderen Speicherort einrichten</summary>", h)
        self.assertGreater(h.index("So synchronisiert diese Fassung"), h.index(ANDERE))

    def test_aktive_karte_oben_andere_im_aufklapper(self):
        h = self.html
        self.assertLess(h.index("<h2>GitHub als Speicherort</h2>"), h.index("<h2>Konflikte"))
        self.assertLess(h.index("<h2>GitHub als Speicherort</h2>"), h.index(ANDERE))
        for name in ("Cloud-Ordner", "Eigener Server als Speicherort", "Im selben Netz"):
            self.assertGreater(h.index(f"<h2>{name}</h2>"), h.index(ANDERE), name)

    def test_aufklapper_bleibt_beim_neu_zeichnen_offen(self):
        k = block(lesen("darstellung.js"), "async function syncKarte(")
        self.assertIn('$("#sync-andere")?.open', k)


@MIT_NODE
class AmpelMitZeichenUndWort(unittest.TestCase):
    """Die Ampel nennt den Zustand immer auch in Worten."""

    def test_fehler_ist_rot_mit_wort(self):
        h = sync_html({"plattform": "desktop", "letzter": letzter(5, ok=False)})
        self.assertIn('class="sync-ampel rot"', h)
        self.assertIn("Bitte prüfen", h)

    def test_konflikt_ist_rot(self):
        h = sync_html({"plattform": "desktop", "letzter": letzter(5), "konflikte": [{"art": "tag", "schluessel": "2026-11-02", "titel": "Mo 02.11.", "neuer": "dort",
                                                                                     "hier": {"text": "8:00", "zeit": ""}, "dort": {"text": "7:30", "zeit": ""}}]})
        self.assertIn('class="sync-ampel rot"', h)

    def test_noch_nie(self):
        h = sync_html({"plattform": "desktop", "letzter": None})
        self.assertIn('class="sync-ampel offen"', h)
        self.assertIn("Noch nicht synchronisiert", h)

    def test_gruen(self):
        self.assertIn('class="sync-ampel ok"', sync_html({"plattform": "desktop", "letzter": letzter(1), "alt_tage": 7}))

    def test_fehlgeschlagen_in_der_statuszeile(self):
        self.assertIn("fehlgeschlagen", statuszeile(sync_html({"plattform": "desktop", "letzter": letzter(5, ok=False)})))

    def test_abgemeldet_in_der_statuszeile(self):
        self.assertIn("ein Gerät hat sich abgemeldet", statuszeile(sync_html({"plattform": "desktop", "letzter": letzter(5), "geraete_weg": 1})))

    def test_lange_her_ist_alt(self):
        """Nacharbeit R3: Ab der Grenze von „Zu tun“ (alt_tage aus GET /api/abgleich) nicht mehr grün."""
        h = sync_html({"plattform": "desktop", "letzter": am(date.today() - timedelta(days=30)), "alt_tage": 7})
        self.assertIn('class="sync-ampel alt"', h)
        self.assertIn("Länger nicht synchronisiert", h)

    def test_knapp_unter_der_grenze_gruen(self):
        self.assertIn('class="sync-ampel ok"', sync_html({"plattform": "desktop", "letzter": am(date.today() - timedelta(days=5)), "alt_tage": 7}))

    def test_rot_geht_vor_alt(self):
        h = sync_html({"plattform": "desktop", "letzter": {**am(date.today() - timedelta(days=30)), "ok": False, "fehler": "weg"}, "alt_tage": 7})
        self.assertIn('class="sync-ampel rot"', h)


def am(tag: date) -> dict:
    """Erfolgreicher letzter Lauf an diesem Tag um 10:00 (Ortszeit wie in geraet.json)."""
    return {"ok": True, "zeit": f"{tag.isoformat()}T10:00:00", "geraete": 1, "uebernommen": 0}


def statuszeile(h: str) -> str:
    """Text der Zeile unter dem Wort der Statuszeile."""
    s = h[h.index('id="sync-status"'):]
    return s[s.index("<small>") + 7:s.index("</small>")]


def geraet(**mehr) -> dict:
    """Anderes Gerät mit Stand vom Kern (gleich, hinkt_seit, alte_version), ab Werk gleicher Stand."""
    return {"name": "abgleich-a1.zsich", "kurz": "a1", "erstellt": "2026-12-10T08:00:00", "eigener_name": "Laptop", "abgemeldet": False,
            "gleich": True, "hinkt_seit": "", "alte_version": False, **mehr}


def kopf(h: str) -> str:
    """Klasse der Ampel und Wort der Statuszeile oben, z. B. „ok|Alles auf dem Stand“."""
    s = h[h.index('id="sync-status"'):]
    klasse = s[s.index('sync-ampel ') + 11:s.index('"', s.index('sync-ampel '))]
    return klasse + "|" + s[s.index("<b>") + 3:s.index("</b>")]


@MIT_NODE
class KopfFolgtStandDerGeraete(unittest.TestCase):
    """Vorab-Abnahme 16.12.2026, Befund 4: Ist „Stand der Geräte“ gelb, sagt der Kopf der Karte nicht grün „Alles auf dem Stand“."""

    GELB = "geraete|Synchronisiert, aber nicht alle Geräte auf dem Stand"

    def html(self, liste, **mehr):
        """Windows-App, eingerichtet, vor 2 Minuten erfolgreich synchronisiert, mit den anderen Geräten liste."""
        return sync_html({"plattform": "desktop", "letzter": letzter(2), "andere_geraete": liste, **mehr})

    def test_alle_gleich_bleibt_gruen(self):
        self.assertEqual(kopf(self.html([geraet()])), "ok|Alles auf dem Stand")

    def test_hinkt_wird_gelb(self):
        self.assertEqual(kopf(self.html([geraet(gleich=False, hinkt_seit="2026-12-11T09:30:00")])), self.GELB)

    def test_aeltere_app_wird_gelb(self):
        self.assertEqual(kopf(self.html([geraet(alte_version=True)])), self.GELB)

    def test_noch_nicht_gleich_bleibt_gruen(self):
        """Weicht nur ab (noch kein Tag): kein Gelb, das gleicht der nächste Sync an."""
        self.assertEqual(kopf(self.html([geraet(gleich=False)])), "ok|Alles auf dem Stand")

    def test_abgemeldet_zaehlt_nicht(self):
        self.assertEqual(kopf(self.html([geraet(abgemeldet=True, alte_version=True)])), "ok|Alles auf dem Stand")

    def test_fehler_geht_vor(self):
        self.assertEqual(kopf(self.html([geraet(alte_version=True)], letzter=letzter(2, ok=False))), "rot|Bitte prüfen")

    def test_ohne_passwort_nicht_gelb(self):
        """Ohne Passwort steht „Stand der Geräte“ nicht auf der Seite, der Kopf verweist also nicht darauf."""
        self.assertNotIn(self.GELB.split("|")[1], self.html([geraet(alte_version=True)], passwort=False))

    def test_hilfe_nennt_kopf_und_aeltere_app(self):
        """Hilfe „Stand der Geräte“ mit den Worten der Seite: ältere Version der App (Befund 3) und das gelbe Wort oben auf der Karte (Befund 4)."""
        text = next(z for z in lesen("seiten/hilfe.js").splitlines() if z.strip().startswith("stand_geraete: {titel"))
        self.assertIn("welches Gerät eine ältere Version der App benutzt", text)   # „ältere App“ sperrt KeineAltlast (test_hilfe)
        self.assertNotIn("niedrigeren Versionsnummer", text)
        self.assertIn(f"gelb eine Warnung.</li><li>Sie lautet „{self.GELB.split('|')[1]}“", text)


def tage_seit(zeit: str, jetzt: str) -> float:
    """syncTageSeit(zeit, new Date(jetzt)) aus darstellung.js in Node; jetzt als Ortszeit „JJJJ-MM-TTThh:mm“."""
    prog = "\n".join([SYNC_STUBS, lesen("darstellung.js"), f"console.log(syncTageSeit({json.dumps(zeit)}, new Date({json.dumps(jetzt)})));"])
    lauf = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, encoding="utf-8")
    if lauf.returncode:
        raise AssertionError(lauf.stderr)
    return float(lauf.stdout)                                             # unlesbar: NaN


@MIT_NODE
class TageSeitWieZuTun(unittest.TestCase):
    """Kalendertage wie zutun (Datum vorn im Text gegen heute), nicht 24-Stunden-Blöcke."""

    def test_kurz_nach_mitternacht(self):
        self.assertEqual(tage_seit("2026-12-03T23:59:00", "2026-12-10T00:05"), 7)
        self.assertEqual(tage_seit("2026-12-04T00:00:00", "2026-12-10T23:59"), 6)

    def test_jahreswechsel(self):
        self.assertEqual(tage_seit("2025-12-31T23:00:00", "2026-01-07T08:00"), 7)

    def test_schaltjahr(self):
        self.assertEqual(tage_seit("2028-02-26T12:00:00", "2028-03-04T12:00"), 7)

    def test_zeitumstellung(self):
        self.assertEqual(tage_seit("2026-03-25T12:00:00", "2026-04-01T12:00"), 7)

    def test_unlesbar_nie_alt(self):
        self.assertFalse(tage_seit("kaputt", "2026-12-10T12:00") >= 7)


@MIT_NODE
class OhneEinrichtungWieBisher(unittest.TestCase):
    """Nichts eingerichtet (Windows-App ohne Ordner, Server, GitHub): geführte Einrichtung wie bisher, ohne Statuszeile und Aufklapper."""

    def test_unveraendert(self):
        h = sync_html({"plattform": "desktop", "ziel": {"eingerichtet": False, "art": ""}, "ordner": "", "letzter": None})
        self.assertNotIn('id="sync-status"', h)
        self.assertNotIn(ANDERE, h)

    def test_fern_mit_einzelzeilen(self):
        """Am Handy der freigegebenen Oberfläche gibt es keine Statuszeile; dort bleiben die Zeilen „Geräte“ und „Zuletzt“."""
        h = sync_html({"plattform": "desktop", "fern": True, "letzter": letzter(5)})
        self.assertNotIn('id="sync-status"', h)
        for zeile in ("Geräte beim Synchronisieren", "Zuletzt synchronisiert"):
            self.assertIn(zeile, h, zeile)


def vor_text(minuten: float) -> str:
    """syncVorText für einen Zeitpunkt vor so vielen Minuten (aus darstellung.js in Node)."""
    prog = "\n".join([SYNC_STUBS, lesen("darstellung.js"), f"console.log(JSON.stringify(syncVorText(new Date(Date.now() - {minuten} * 60000).toISOString())));"])
    lauf = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, encoding="utf-8")
    if lauf.returncode:
        raise AssertionError(lauf.stderr)
    return json.loads(lauf.stdout)


@MIT_NODE
class ZuletztVor(unittest.TestCase):
    """„zuletzt …“: gerade eben, Minuten, Stunden; ab einem Tag das Datum (dann ändert sich das Bild der Design-Prüfung nicht täglich)."""

    def test_stufen(self):
        self.assertEqual(vor_text(0.2), "gerade eben")
        self.assertEqual(vor_text(5), "vor 5 Min.")
        self.assertEqual(vor_text(59), "vor 59 Min.")
        self.assertEqual(vor_text(60), "vor 1 Std.")
        self.assertEqual(vor_text(23 * 60 + 59), "vor 23 Std.")
        self.assertRegex(vor_text(24 * 60 + 1), r"^am \d\d\.\d\d\.\d{4}, \d\d:\d\d$")

    def test_zeit_in_der_zukunft(self):
        self.assertEqual(vor_text(-3), "gerade eben")                  # Uhr des Geräts nachgehend: nie „vor -3 Min.“


def zuletzt_nach(minuten: int, versteckt: bool = False) -> str:
    """Zeichnet die Statuszeile (gerade synchronisiert), stellt die Uhr um minuten vor und ruft syncStatusLaufend; Rückgabe: Text der Zeile darunter."""
    s = {"letzter": {"ok": True, "zeit": vor(0), "geraete": 1, "uebernommen": 0}, "konflikte": [], "geraete_aktiv": 2}
    prog = "\n".join([SYNC_STUBS.replace("const $ =", "let $ ="), *grundlage_konstanten(), lesen("darstellung.js"), f"""const ZEILE = {{textContent: ""}}; $ = q => q === "#sync-status small" ? ZEILE : null;
document.hidden = {json.dumps(versteckt)}; syncStatusStand = {json.dumps(s)}; ZEILE.textContent = "alt";
const echt = Date.now; Date.now = () => echt() + {minuten} * 60000; syncStatusLaufend(); console.log(JSON.stringify(ZEILE.textContent));"""])
    lauf = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, encoding="utf-8")
    if lauf.returncode:
        raise AssertionError(lauf.stderr)
    return json.loads(lauf.stdout)


@MIT_NODE
class ZuletztBleibtAktuell(unittest.TestCase):
    """Nacharbeit Runde 2: Bei offener Seite folgt „zuletzt …“ der Uhr (Minutentakt), ohne die Karte neu zu zeichnen."""

    def test_nach_fuenf_minuten(self):
        self.assertEqual(zuletzt_nach(5), "zuletzt vor 5 Min. · 2 Geräte · ein anderes Gerät gelesen, 0 Änderungen übernommen")

    def test_verborgen_nichts(self):
        self.assertEqual(zuletzt_nach(5, versteckt=True), "alt")

    def test_takt_im_anlauf(self):
        self.assertIn("setInterval(syncStatusLaufend, SYNC_STATUS_TAKT);", lesen("anlauf.js"))


@MIT_NODE
class StandNurInSyncKarte(unittest.TestCase):
    """Nacharbeit R3: syncStatusHtml baut nur HTML; den Stand für den Minutentakt merkt sich syncKarte."""

    def test_html_ohne_nebenwirkung(self):
        self.assertNotIn("syncStatusStand", block(lesen("darstellung.js"), "function syncStatusHtml("))

    def test_karte_merkt_stand(self):
        self.assertIn("syncStatusStand = status ? s : null;", block(lesen("darstellung.js"), "async function syncKarte("))


class HilfeNenntStatuszeile(unittest.TestCase):
    """Nacharbeit R3: Die Hilfe verweist für die Zahl der Geräte auf die Statuszeile, nicht auf die weggefallene Einzelzeile."""

    def test_sync_aus(self):
        zeile = next(z for z in lesen("seiten/hilfe.js").splitlines() if z.lstrip().startswith("sync_aus: {"))
        self.assertIn("wie viele Geräte gerade mitmachen (eingerichtet oben in der Statuszeile)", zeile)
        self.assertNotIn("in der Zeile „Geräte beim Synchronisieren“", zeile)


if __name__ == "__main__":
    unittest.main()


def karte_nach_hintergrund_sync(stand_alt: dict, stand_neu: dict, in_arbeit: bool = False, seite: str = "sync") -> int:
    """Führt seiteAktuellHalten (aus grundlage.js) mit neuem Stand aus; Rückgabe: Zahl der Aufrufe von syncKarte."""
    js = lesen("grundlage.js")
    kopf = js[js.index("function syncKarteAuffrischen("):]
    prog = "\n".join([f"""const window = globalThis; const document = {{hidden: false}}; let aufrufe = 0, STAND = 1, EIGENE_AENDERUNG_BIS = 0;
const modulAn = () => true, syncSymbol = () => {{}}, uebernommenZeigen = () => true, seitenName = () => {json.dumps(seite)};
const $ = q => q === "#sync-karte" ? {{}} : null, karteInArbeit = () => {json.dumps(in_arbeit)}, syncKarte = () => {{ aufrufe++; }};
let syncStatusStand = {json.dumps(stand_alt)}; const api = async () => ({json.dumps(stand_neu)});""", kopf[:kopf.index("\n}", kopf.index("async function seiteAktuellHalten(")) + 2],
                      "seiteAktuellHalten().then(() => console.log(aufrufe));"])
    lauf = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, encoding="utf-8")
    if lauf.returncode:
        raise AssertionError(lauf.stderr)
    return int(lauf.stdout)


@MIT_NODE
class KarteFolgtDemHintergrundSync(unittest.TestCase):
    """Lesefund 27.12.: Ein Sync im Hintergrund frischt bei offener Seite Synchronisieren die Karte auf, damit Statuszeile und Wolke denselben Stand zeigen."""
    ALT = {"stand": 1, "letzter": {"ok": True, "zeit": "2026-12-27T10:00:00+00:00"}, "konflikte": [], "geraete_aktiv": 2}
    NEU = {**ALT, "letzter": {"ok": True, "zeit": "2026-12-27T10:10:00+00:00"}}

    def test_neuer_lauf_zeichnet_karte(self):
        self.assertEqual(karte_nach_hintergrund_sync(self.ALT, self.NEU), 1)

    def test_neuer_konflikt_zeichnet_karte(self):
        self.assertEqual(karte_nach_hintergrund_sync(self.ALT, {**self.ALT, "konflikte": [{}]}), 1)

    def test_gleicher_stand_laesst_karte(self):
        self.assertEqual(karte_nach_hintergrund_sync(self.ALT, self.ALT), 0)

    def test_eingabe_offen_laesst_karte(self):
        self.assertEqual(karte_nach_hintergrund_sync(self.ALT, self.NEU, in_arbeit=True), 0)

    def test_andere_seite_laesst_karte(self):
        self.assertEqual(karte_nach_hintergrund_sync(self.ALT, self.NEU, seite="start"), 0)
