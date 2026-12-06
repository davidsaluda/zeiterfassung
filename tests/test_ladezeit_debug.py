# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Ladezeit der Web-App ohne Server (Debugging 29.11.2026): pycryptodome kommt gekürzt in die Seite, und das Dienst-Skript lagert beim ersten Start
bis zu vier Dateien gleichzeitig statt nacheinander ein (erst danach startet der Rechenkern).

Die Web-App braucht aus pycryptodome nur AES-GCM und PBKDF2 (daten/aes.py). Die Schlüsselpaare (PublicKey, rund 0,7 MB mit fünf
WebAssembly-Bibliotheken, die Pyodide bei jedem Start einzeln lädt), Signaturen, Selbsttests, Langzahlen, Schlüsseldateien und Typ-Hinweise fallen weg.
Dass AES und PBKDF2 mit dem gekürzten Paket in Pyodide bitgleich zu OpenSSL rechnen, prüft test_groesse_web (EchterBau)."""
import hashlib
import io
import json
import os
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

LAGER = os.path.join(HIER, "..", "build", "pyodide-" + web_bauen.PYODIDE)
ZEIT = (2024, 2, 29, 23, 59, 58)                           # Schalttag kurz vor Mitternacht: bleibt beim Kürzen erhalten
BLEIBT = ("Crypto/__init__.py", "Crypto/Cipher/AES.py", "Crypto/Cipher/_raw_aes.abi3.so", "Crypto/Hash/SHA256.py", "Crypto/Protocol/KDF.py",
          "Crypto/Util/number.py", "Crypto/Random/__init__.py", "pycryptodome-3.23.0.dist-info/RECORD", "pycryptodome-3.23.0.dist-info/licenses/LICENSE.rst")
FAELLT_WEG = ("Crypto/PublicKey/RSA.py", "Crypto/PublicKey/_ec_ws.abi3.so", "Crypto/Signature/pss.py", "Crypto/SelfTest/__init__.py",
              "Crypto/Math/Numbers.py", "Crypto/Math/_modexp.abi3.so", "Crypto/IO/PKCS8.py", "Crypto/Cipher/AES.pyi", "Crypto/py.typed")


def _rad(namen) -> bytes:
    """Baut ein erfundenes Rad (Zip im Speicher): je Name ein eigener Inhalt, alle mit fester Zeit."""
    ziel = io.BytesIO()
    with zipfile.ZipFile(ziel, "w", zipfile.ZIP_DEFLATED) as z:
        for name in namen:
            z.writestr(zipfile.ZipInfo(name, ZEIT), ("Inhalt " + name).encode())
    return ziel.getvalue()


def _namen(daten: bytes) -> list:
    """Die Einträge einer Zip im Speicher, in ihrer Reihenfolge."""
    with zipfile.ZipFile(io.BytesIO(daten)) as z:
        return z.namelist()


class PaketKuerzen(unittest.TestCase):
    """web_bauen.paket_kuerzen an einem erfundenen Rad."""

    def setUp(self):
        """Kürzt ein Rad mit allen Arten von Einträgen."""
        self.alt = _rad(BLEIBT + FAELLT_WEG)
        self.neu = web_bauen.paket_kuerzen(self.alt)

    def test_nur_was_aes_und_pbkdf2_brauchen_bleibt(self):
        """Schlüsselpaare, Signaturen, Selbsttests, Langzahlen, Schlüsseldateien und Typ-Hinweise fallen weg, der Rest bleibt in seiner Reihenfolge."""
        self.assertEqual(_namen(self.neu), list(BLEIBT))

    def test_eintraege_bleiben_unveraendert(self):
        """Inhalt und Zeit jedes verbliebenen Eintrags sind wie vorher."""
        with zipfile.ZipFile(io.BytesIO(self.alt)) as alt, zipfile.ZipFile(io.BytesIO(self.neu)) as neu:
            for name in BLEIBT:
                self.assertEqual((neu.read(name), neu.getinfo(name).date_time), (alt.read(name), ZEIT), name)

    def test_gleiches_rad_ergibt_dieselbe_datei(self):
        """Gleiche Eingabe, gleiche Bytes: sonst lüde jedes Update das Paket neu (Prüfsumme im Dienst-Skript)."""
        self.assertEqual(web_bauen.paket_kuerzen(self.alt), self.neu)

    def test_rad_ohne_ueberfluessiges_bleibt_gleich_gross(self):
        """Ein Rad nur mit Nötigem verliert keinen Eintrag."""
        self.assertEqual(_namen(web_bauen.paket_kuerzen(_rad(BLEIBT))), list(BLEIBT))


@unittest.skipUnless(web_bauen.lager_vollstaendig(LAGER), "Pyodide-Lager fehlt (python werkzeuge/bauen/web_bauen.py)")
class EchtesPaket(unittest.TestCase):
    """Das gekürzte pycryptodome im echten Bau und sein Eintrag im Verzeichnis, gegen das Pyodide die Datei prüft."""

    @classmethod
    def setUpClass(cls):
        """Sammelt die Pyodide-Dateien einmal aus dem echten Lager."""
        cls.dateien = web_bauen.pyodide_holen(LAGER)
        cls.eintrag = json.loads(cls.dateien["pyodide-lock.json"])["packages"]["pycryptodome"]
        cls.rad = cls.dateien[cls.eintrag["file_name"]]

    def test_verzeichnis_nennt_die_summe_des_gekuerzten_rads(self):
        """Pyodide lädt das Paket nur, wenn seine SHA-256 zum Verzeichnis passt."""
        self.assertEqual(self.eintrag["sha256"], hashlib.sha256(self.rad).hexdigest())

    def test_schluesselpaare_sind_nicht_dabei(self):
        """Kein Eintrag aus den weggelassenen Teilen ist im Bau."""
        self.assertEqual([n for n in _namen(self.rad) if n.startswith(web_bauen.PAKET_WEGLASSEN) or n.endswith(web_bauen.PAKET_WEG_ENDUNGEN)], [])

    def test_lager_bleibt_unveraendert(self):
        """Gekürzt wird nur die Seite; das Rad im Lager behält seine Summe (sonst lehnte der nächste Bau es ab)."""
        with open(os.path.join(LAGER, self.eintrag["file_name"]), "rb") as f:
            self.assertEqual(hashlib.sha256(f.read()).hexdigest(), web_bauen.PAKETE["pycryptodome"])


# Attrappen für einlagern() aus mobil/web/sw.js: Netz mit kurzer Wartezeit je Datei, Lager im Speicher; zählt, wie viele Abrufe gleichzeitig laufen.
EINLAGERN = """
const DATEIEN = {"index.html": "", "app.zip": "aa", "pyodide/pyodide.asm.wasm": "bb", "buendel.js": "cc", "buendel.css": "dd", "icon.svg": "ee"};
const BASIS = "/", LAGER = "zeiterfassung-1", p = {laufend: 0, hoechstens: 0, eingelagert: [], geholt: []};
const lagerName = datei => BASIS + datei + "?h=" + DATEIEN[datei];
const caches = {open: async () => ({match: async () => null, put: async name => { p.eingelagert.push(name); }}), match: async () => null};
const holen = async adresse => { p.geholt.push(adresse); p.laufend++; p.hoechstens = Math.max(p.hoechstens, p.laufend);
  await new Promise(ok => setTimeout(ok, 30)); p.laufend--; return {ok: !adresse.endsWith(FEHLT)}; };
const passt = async datei => datei !== FALSCH;
"""


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class GleichzeitigEinlagern(unittest.TestCase):
    """einlagern() im Dienst-Skript der Web-App: vier Dateien gleichzeitig, jede weiter gegen ihre Summe geprüft."""

    def lauf(self, fehlt: str = "", falsch: str = "") -> dict:
        """Führt einlagern() mit den Attrappen aus; fehlt: Datei ohne Antwort, falsch: Datei mit falscher Summe. -> Protokoll samt Fehlertext."""
        sw = lesen("sw.js", MOBIL)
        konstante = next(z for z in sw.splitlines() if z.startswith("const GLEICHZEITIG = "))
        return node(f"""const FEHLT = {json.dumps(fehlt or "-")}, FALSCH = {json.dumps(falsch)};
{EINLAGERN}
{konstante}
{funktion(sw, "einlagern")}
einlagern().then(() => p.fehler = "", e => p.fehler = e.message).then(() => console.log(JSON.stringify(p)));""")

    def test_dateien_werden_zu_viert_geholt(self):
        """Der erste Start wartet nicht auf eine Datei nach der anderen. Höchstens vier zugleich: Über HTTP/1.1 (Server unter …/mobil/) reiht der Browser
        mehr als sechs Abrufe je Adresse ein, und die 15-s-Frist von holen() liefe für die wartenden schon ab."""
        p = self.lauf()
        self.assertEqual(p["hoechstens"], 4)
        self.assertEqual(sorted(p["eingelagert"]), ["/app.zip?h=aa", "/buendel.css?h=dd", "/buendel.js?h=cc", "/icon.svg?h=ee", "/index.html?h=",
                                                    "/pyodide/pyodide.asm.wasm?h=bb"])
        self.assertEqual(p["fehler"], "")

    def test_startseite_kommt_ohne_dateinamen(self):
        """Die Startseite holt das Skript unter der Adresse des Ordners (GitHub Pages liefert index.html dort aus)."""
        self.assertIn("/", self.lauf()["geholt"])

    def test_fehlende_datei_bricht_das_einlagern_ab(self):
        """Fehlt eine Datei, scheitert die Installation, und die alte Version bleibt."""
        self.assertEqual(self.lauf(fehlt="app.zip")["fehler"], "Datei fehlt: app.zip")

    def test_falsche_summe_bricht_das_einlagern_ab(self):
        """Eine beschädigte Übertragung wird nie Teil der App."""
        p = self.lauf(falsch="buendel.js")
        self.assertEqual(p["fehler"], "Prüfsumme stimmt nicht: buendel.js")
        self.assertNotIn("/buendel.js?h=cc", p["eingelagert"])


if __name__ == "__main__":
    unittest.main()
