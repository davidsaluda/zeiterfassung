# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zur Ladezeit der Web-App (Debugging 29.11.2026), unabhängig vom Team geschrieben.

Geprüft werden die Grenzfälle von web_bauen.paket_kuerzen (leeres Rad, Ordner-Einträge, ähnlich lautende Namen, Kompressionsart, 0 Bytes, Zeitgrenzen
des Zip-Formats, Jahreswechsel), dass im gekürzten echten pycryptodome alles liegt, was AES-GCM, SHA-256 und PBKDF2 importieren oder als
WebAssembly-Bibliothek laden, und wie einlagern() im Dienst-Skript bei vielen, wenigen, keinen und schon eingelagerten Dateien arbeitet."""
import ast
import io
import json
import os
import re
import shutil
import sys
import unittest
import zipfile

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, ".."))
from werkzeuge.bauen import web_bauen  # noqa: E402
sys.path.insert(0, HIER)
from test_webupdate import MOBIL, funktion, node  # noqa: E402
from webtext import lesen  # noqa: E402

APP = os.path.join(HIER, "..", "app")
LAGER = os.path.join(HIER, "..", "build", "pyodide-" + web_bauen.PYODIDE)
ZIP_FRUEHESTE = (1980, 1, 1, 0, 0, 0)                     # kleinste Zeit, die das Zip-Format kennt
SILVESTER = (2026, 12, 31, 23, 59, 58)                    # Jahreswechsel kurz vor Mitternacht (Zip speichert Sekunden in Zweierschritten)
# Was die App aus pycryptodome nutzt (daten/aes.py): AES im GCM-Modus, SHA-256 und PBKDF2
EINSTIEGE = ("Crypto.Cipher.AES", "Crypto.Cipher._mode_gcm", "Crypto.Hash.SHA256", "Crypto.Protocol.KDF")
ROHBIBLIOTHEK = re.compile(r"load_pycryptodome_raw_lib\(\s*[\"']([\w.]+)[\"']")


def _rad(eintraege) -> bytes:
    """Erfundenes Rad im Speicher. eintraege: (Name, Inhalt, Zeit, Kompressionsart) je Eintrag."""
    ziel = io.BytesIO()
    with zipfile.ZipFile(ziel, "w") as z:
        for name, inhalt, zeit, art in eintraege:
            info = zipfile.ZipInfo(name, zeit)
            info.compress_type = art
            z.writestr(info, inhalt)
    return ziel.getvalue()


def _infos(daten: bytes) -> dict:
    """Name -> (Inhalt, Zeit, Kompressionsart) jedes Eintrags einer Zip im Speicher."""
    with zipfile.ZipFile(io.BytesIO(daten)) as z:
        return {i.filename: (z.read(i), i.date_time, i.compress_type) for i in z.infolist()}


class PaketKuerzenGrenzfaelle(unittest.TestCase):
    """web_bauen.paket_kuerzen an erfundenen Rädern mit Grenzfällen."""

    def test_leeres_rad_bleibt_ein_gueltiges_leeres_rad(self):
        """0 Einträge: Ergebnis ist eine lesbare Zip ohne Einträge, kein Fehler."""
        self.assertEqual(_infos(web_bauen.paket_kuerzen(_rad([]))), {})

    def test_ordner_eintraege_der_weggelassenen_teile_fallen_weg(self):
        """Auch der Ordner-Eintrag selbst (Name endet auf /) bleibt nicht als leerer Ordner stehen."""
        rad = _rad([("Crypto/PublicKey/", b"", SILVESTER, zipfile.ZIP_STORED), ("Crypto/Cipher/", b"", SILVESTER, zipfile.ZIP_STORED)])
        self.assertEqual(list(_infos(web_bauen.paket_kuerzen(rad))), ["Crypto/Cipher/"])

    def test_aehnlich_lautende_namen_bleiben(self):
        """Weggelassen wird nur, was genau unter den Ordnern liegt oder genau so endet; Nachbarn mit ähnlichem Namen bleiben."""
        namen = ["Crypto/PublicKeyX.py", "Crypto/Mathe.py", "Crypto/Util/IO.py", "Crypto/IOx/a.py", "andere/Crypto/PublicKey/RSA.py",
                 "Crypto/Hash/x.pyinfo", "Crypto/Hash/typed.py"]
        rad = _rad([(n, b"x", SILVESTER, zipfile.ZIP_DEFLATED) for n in namen])
        self.assertEqual(list(_infos(web_bauen.paket_kuerzen(rad))), namen)

    def test_kompressionsart_jedes_eintrags_bleibt(self):
        """Ungepackte Einträge bleiben ungepackt, gepackte gepackt: sonst wüchse das Rad statt zu schrumpfen."""
        rad = _rad([("Crypto/a.py", b"a" * 5000, SILVESTER, zipfile.ZIP_DEFLATED), ("Crypto/b.so", b"b" * 5000, SILVESTER, zipfile.ZIP_STORED)])
        neu = _infos(web_bauen.paket_kuerzen(rad))
        self.assertEqual((neu["Crypto/a.py"][2], neu["Crypto/b.so"][2]), (zipfile.ZIP_DEFLATED, zipfile.ZIP_STORED))

    def test_gekuerztes_rad_ist_nie_groesser(self):
        """Mit gleicher Kompression wird das Rad durch das Weglassen nur kleiner."""
        rad = _rad([("Crypto/Cipher/AES.py", b"aes" * 3000, SILVESTER, zipfile.ZIP_DEFLATED),
                    ("Crypto/PublicKey/RSA.py", os.urandom(20000), SILVESTER, zipfile.ZIP_DEFLATED)])
        self.assertLess(len(web_bauen.paket_kuerzen(rad)), len(rad))

    def test_eintrag_mit_0_bytes_bleibt_erhalten(self):
        """Eine leere Datei (etwa ein leeres __init__.py) ist kein Grund zum Weglassen."""
        rad = _rad([("Crypto/Util/__init__.py", b"", SILVESTER, zipfile.ZIP_DEFLATED)])
        self.assertEqual(_infos(web_bauen.paket_kuerzen(rad))["Crypto/Util/__init__.py"][0], b"")

    def test_zeiten_an_den_grenzen_bleiben(self):
        """Früheste Zip-Zeit, Silvester vor Mitternacht und Schalttag bleiben je Eintrag gleich."""
        zeiten = {"Crypto/a.py": ZIP_FRUEHESTE, "Crypto/b.py": SILVESTER, "Crypto/c.py": (2028, 2, 29, 0, 0, 0)}
        rad = _rad([(n, b"x", z, zipfile.ZIP_DEFLATED) for n, z in zeiten.items()])
        self.assertEqual({n: w[1] for n, w in _infos(web_bauen.paket_kuerzen(rad)).items()}, zeiten)

    def test_kaputtes_rad_bricht_den_bau_ab(self):
        """Keine Zip: Fehler statt einer stillschweigend leeren Datei in der Seite."""
        with self.assertRaises(zipfile.BadZipFile):
            web_bauen.paket_kuerzen(b"keine zip")


def _importe(modul: str, quelle: str, ist_paket: bool) -> list:
    """Alle Crypto-Module und -Namen, die eine Quelle importiert (auch in Funktionen, auch relativ)."""
    gefunden = []
    for knoten in ast.walk(ast.parse(quelle)):
        if isinstance(knoten, ast.Import):
            gefunden += [a.name for a in knoten.names]
        elif isinstance(knoten, ast.ImportFrom):
            basis = knoten.module or ""
            if knoten.level:
                teile = modul.split(".")
                teile = teile[:len(teile) - knoten.level + (1 if ist_paket else 0)]
                basis = ".".join(teile + ([basis] if basis else []))
            gefunden += [basis] + [basis + "." + a.name for a in knoten.names if a.name != "*"]
    return [m for m in gefunden if m == "Crypto" or m.startswith("Crypto.")]


@unittest.skipUnless(web_bauen.lager_vollstaendig(LAGER), "Pyodide-Lager fehlt (python werkzeuge/bauen/web_bauen.py)")
class GekuerztesPaketVollstaendig(unittest.TestCase):
    """Das gekürzte echte pycryptodome enthält alles, was AES-GCM, SHA-256 und PBKDF2 brauchen."""

    @classmethod
    def setUpClass(cls):
        """Holt die Pyodide-Dateien einmal aus dem echten Lager und öffnet das gekürzte Rad."""
        cls.dateien = web_bauen.pyodide_holen(LAGER)
        cls.eintrag = json.loads(cls.dateien["pyodide-lock.json"])["packages"]["pycryptodome"]
        cls.rad = zipfile.ZipFile(io.BytesIO(cls.dateien[cls.eintrag["file_name"]]))
        cls.namen = set(cls.rad.namelist())
        # Maßstab ist das ungekürzte Rad im Lager: Was dort als Modul liegt und erreicht wird, muss auch nach dem Kürzen da sein
        cls.ungekuerzt = zipfile.ZipFile(os.path.join(LAGER, cls.eintrag["file_name"]))
        cls.vorher = set(cls.ungekuerzt.namelist())

    @classmethod
    def tearDownClass(cls):
        """Schließt beide Räder."""
        cls.rad.close()
        cls.ungekuerzt.close()

    @staticmethod
    def datei(modul: str, namen: set):
        """-> Pfad des Moduls (Datei oder Paket) in der Namensliste eines Rads oder None."""
        pfad = modul.replace(".", "/")
        return next((p for p in (pfad + ".py", pfad + "/__init__.py") if p in namen), None)

    def erreichte_module(self) -> tuple:
        """Folgt den Importen von EINSTIEGE aus im ungekürzten Rad.
        -> (erreichte Module -> Pfad, erreichte Module, die nach dem Kürzen fehlen). „from Paket import Name“ ohne eigene Datei ist ein Name, kein Modul."""
        gesehen, offen = {}, list(EINSTIEGE)
        while offen:
            modul = offen.pop()
            pfad = self.datei(modul, self.vorher)
            if modul in gesehen or not pfad:
                continue
            gesehen[modul] = pfad
            offen += _importe(modul, self.ungekuerzt.read(pfad).decode("utf-8"), pfad.endswith("__init__.py"))
        return gesehen, sorted(m for m in gesehen if not self.datei(m, self.namen))

    def test_jeder_import_von_aes_gcm_sha256_und_pbkdf2_liegt_im_rad(self):
        """Auch Importe in Funktionen zählen (PBKDF2 und der GCM-Modus holen manches erst beim Aufruf)."""
        erreicht, fehlt = self.erreichte_module()
        self.assertEqual(fehlt, [])
        self.assertTrue(set(EINSTIEGE) <= set(erreicht))

    def test_kein_erreichtes_modul_liegt_in_einem_weggelassenen_teil(self):
        """Die Weglass-Liste trifft nichts, was die App über ihre Einstiege braucht."""
        erreicht, _ = self.erreichte_module()
        self.assertEqual([p for p in erreicht.values() if p.startswith(web_bauen.PAKET_WEGLASSEN)], [])

    def test_jede_geladene_webassembly_bibliothek_liegt_im_rad(self):
        """Die Module laden ihren Kern (etwa Crypto.Cipher._raw_aes) per Namen; fehlt er, scheitert erst die Entschlüsselung im Browser."""
        erreicht, _ = self.erreichte_module()
        bibliotheken = {b for p in erreicht.values() for b in ROHBIBLIOTHEK.findall(self.ungekuerzt.read(p).decode("utf-8"))}
        self.assertIn("Crypto.Cipher._raw_aes", bibliotheken)

        def da(namen, bibliothek):
            """Liegt die Bibliothek als .so in der Namensliste?"""
            return any(n.startswith(bibliothek.replace(".", "/") + ".") and n.endswith(".so") for n in namen)
        # x86-Bibliotheken wie _raw_aesni lädt pycryptodome nur bei passender CPU; im WebAssembly-Rad fehlen sie schon ungekürzt
        self.assertEqual([b for b in sorted(bibliotheken) if da(self.vorher, b) and not da(self.namen, b)], [])

    def test_jeder_crypto_import_der_app_liegt_im_rad(self):
        """Alles, was app/ aus Crypto importiert, ist im gekürzten Rad (eine neue Nutzung etwa von RSA fiele hier auf)."""
        fehlt = []
        for wurzel, _, dateien in os.walk(APP):
            for name in (d for d in dateien if d.endswith(".py")):
                with open(os.path.join(wurzel, name), encoding="utf-8") as f:
                    for modul in _importe("app", f.read(), False):
                        im_rad = self.datei(modul, self.namen) or self.datei(modul.rpartition(".")[0], self.namen)
                        if not im_rad or (self.datei(modul, self.vorher) and not self.datei(modul, self.namen)):
                            fehlt.append(f"{name}: {modul}")
        self.assertEqual(fehlt, [])

    def test_verzeichnis_aendert_nur_die_summe(self):
        """Name, Fassung, Abhängigkeiten und Dateiname des Pakets bleiben wie im Pyodide-Verzeichnis; nur die SHA-256 ist neu."""
        with open(os.path.join(LAGER, "pyodide-lock.json"), encoding="utf-8") as f:
            original = json.load(f)["packages"]["pycryptodome"]
        self.assertEqual({k: v for k, v in self.eintrag.items() if k != "sha256"}, {k: v for k, v in original.items() if k != "sha256"})
        self.assertNotEqual(self.eintrag["sha256"], original["sha256"])

    def test_zweiter_bau_liefert_dieselben_bytes(self):
        """Zweimal aus dem Lager geholt, gleiche Summe: Ein Update ohne Änderung lädt das Paket nicht neu."""
        self.assertEqual(json.loads(web_bauen.pyodide_holen(LAGER)["pyodide-lock.json"])["packages"]["pycryptodome"]["sha256"],
                         self.eintrag["sha256"])


# Attrappen für einlagern(): neues und altes Lager als Mengen von Namen, Netz mit kurzer zufälliger Wartezeit, Protokoll der Abrufe.
EINLAGERN = """
const BASIS = "/", LAGER = "zeiterfassung-2", p = {laufend: 0, hoechstens: 0, eingelagert: [], geholt: []};
const lagerName = datei => BASIS + datei + "?h=" + DATEIEN[datei];
const caches = {open: async () => ({match: async n => NEU.includes(n) ? {} : null, put: async n => { p.eingelagert.push(n); }}),
                match: async n => ALT.includes(n) ? {alt: true} : null};
const holen = async adresse => { p.geholt.push(adresse); p.laufend++; p.hoechstens = Math.max(p.hoechstens, p.laufend);
  await new Promise(ok => setTimeout(ok, 5 + Math.floor(Math.random() * 20))); p.laufend--; return {ok: true}; };
const passt = async () => true;
"""


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class EinlagernGrenzfaelle(unittest.TestCase):
    """einlagern() aus mobil/web/sw.js mit vielen, wenigen, keinen und schon vorhandenen Dateien."""

    def lauf(self, dateien: dict, neu=(), alt=()) -> dict:
        """Führt einlagern() mit den Attrappen aus. dateien: Pfad -> Kurzsumme; neu/alt: Lagernamen, die schon im neuen/alten Lager liegen."""
        sw = lesen("sw.js", MOBIL)
        konstante = next(z for z in sw.splitlines() if z.startswith("const GLEICHZEITIG = "))
        return node(f"""const DATEIEN = {json.dumps(dateien)}, NEU = {json.dumps(list(neu))}, ALT = {json.dumps(list(alt))};
{EINLAGERN}
{konstante}
{funktion(sw, "einlagern")}
einlagern().then(() => p.fehler = "", e => p.fehler = e.message).then(() => console.log(JSON.stringify(p)));""")

    def test_viele_dateien_hoechstens_vier_zugleich_und_jede_genau_einmal(self):
        """Bei 30 Dateien laufen nie mehr als vier Abrufe; keine Datei wird doppelt geholt oder ausgelassen."""
        dateien = {f"teil{i}.js": f"{i:02x}" for i in range(30)}
        p = self.lauf(dateien)
        self.assertLessEqual(p["hoechstens"], 4)
        self.assertEqual(sorted(p["geholt"]), sorted("/" + d for d in dateien))
        self.assertEqual(len(p["eingelagert"]), 30)
        self.assertEqual(p["fehler"], "")

    def test_weniger_dateien_als_abrufer_holen_nichts_leeres(self):
        """Zwei Dateien, vier Abrufer: Die übrigen holen nichts (kein Abruf von „undefined“)."""
        p = self.lauf({"app.zip": "aa", "buendel.js": "bb"})
        self.assertEqual(sorted(p["geholt"]), ["/app.zip", "/buendel.js"])

    def test_ohne_dateien_endet_es_ohne_fehler(self):
        """0 Dateien: nichts geholt, nichts eingelagert, kein Fehler, kein Hängen."""
        self.assertEqual(self.lauf({}), {"laufend": 0, "hoechstens": 0, "eingelagert": [], "geholt": [], "fehler": ""})

    def test_schon_eingelagerte_datei_wird_nicht_geholt(self):
        """Liegt eine Datei schon im neuen Lager (abgebrochene Installation vorher), lädt sie nicht noch einmal."""
        p = self.lauf({"app.zip": "aa", "buendel.js": "bb"}, neu=["/app.zip?h=aa"])
        self.assertEqual((p["geholt"], p["eingelagert"]), (["/buendel.js"], ["/buendel.js?h=bb"]))

    def test_passende_datei_aus_dem_alten_lager_kommt_ohne_netz(self):
        """Der rund 9 MB große Rechenkern kommt beim Update aus dem alten Lager; die Startseite holt das Skript trotzdem frisch."""
        p = self.lauf({"index.html": "", "pyodide/pyodide.asm.wasm": "cc"}, alt=["/index.html?h=", "/pyodide/pyodide.asm.wasm?h=cc"])
        self.assertEqual(p["geholt"], ["/"])
        self.assertEqual(sorted(p["eingelagert"]), ["/index.html?h=", "/pyodide/pyodide.asm.wasm?h=cc"])


if __name__ == "__main__":
    unittest.main()
