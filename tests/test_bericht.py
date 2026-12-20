# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
import os
import sys
import tempfile
import unittest
import unittest.mock
from datetime import date

from kern import bericht
from ausgabe import dokument
from daten import konfig
from daten.db import Db
from kern.regeln import Abschnitt
from kern.zeit import parse_hhmm
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))                # tests/webtext.py (bei „-m unittest tests.test_bericht“ nicht von selbst auf dem Pfad)
import webtext  # noqa: E402
from tests import apptext  # noqa: E402
from tests import vorlage  # noqa: E402


BAU_ORDNER = ("build", ".gradle", "node_modules", "__pycache__")       # beim Bau entstehende Ordner, nicht Teil des Quelltexts

class T(unittest.TestCase):
    """Prüft Monat, HO-Rest, Jahr mit Urlaub, Steuer und Excel-Export an wenigen festen Tagen im Januar 2027, dazu die Regeln für Netz und
    Verschlüsselung."""
    def setUp(self):
        """Legt eine Temp-Datenbank mit HO-, Büro- und gemischten Tagen im Januar 2027 an."""
        self.db = vorlage.frisch()
        d = self.db.tag_setzen
        d(date(2027, 1, 4), parse_hhmm("8:00"), 0, "", "")            # HO
        d(date(2027, 1, 5), parse_hhmm("8:00"), 0, "", "")            # HO
        d(date(2027, 1, 7), 0, parse_hhmm("8:00"), "", "")            # Büro
        d(date(2027, 1, 8), parse_hhmm("4:00"), parse_hhmm("4:00"), "", "")   # HO und Büro -> Büro-Tag
        d(date(2027, 1, 11), 0, 0, "urlaub", "")
        d(date(2027, 1, 12), 0, 0, "krank_dienst", "")
        d(date(2027, 1, 13), 0, 0, "krank_attest", "")

    def test_monat(self):
        m = bericht.monat(self.db, 2027, 1)
        s = m["summe"]
        self.assertEqual((s["ho_tage"], s["dst_tage"], s["urlaub"], s["krank"], s["krank_attest"], s["krank_dienst"]), (2, 2, 1, 1, 1, 1))
        self.assertEqual(m["text"]["ho"], "20:00")
        self.assertEqual(m["text"]["dst"], "12:00")
        self.assertEqual(m["text"]["quote"], "62,50 %")
        self.assertFalse(m["rot"])
        self.assertEqual(len(m["tage"]), 31)
        self.assertEqual(m["tage"][0]["feiertag"], "Neujahr")
        self.assertEqual(m["tage"][3]["ho"], "08:00")

    def test_horest(self):
        h = bericht.horest(self.db, 2027, 1)["monat_block"]
        self.assertEqual(h["soll"], "136:00")          # 19 Soll-Tage minus Urlaub und Krank mit Attest = 17 x 8:00 (Krank im Dienst zählt nicht als abwesend)
        self.assertEqual(h["ho"], "20:00")

    def test_jahr_und_urlaub(self):
        j = bericht.jahr(self.db, 2027)
        self.assertEqual(len(j["monate"]), 12)
        self.assertEqual(j["urlaub"]["anspruch"], 30)
        self.assertEqual(j["urlaub"]["genommen"], 1)
        self.assertEqual(j["urlaub"]["rest"], 29)
        self.db.konto_setzen(2026, 5)
        self.assertEqual(bericht.urlaub_stand(self.db, 2027)["naechstes_konto"], 2026)

    def test_steuer_2028_elternzeit_zeitraeume(self):
        """Runde 2.6: Die Seite Steuer liest nur noch die Zeiträume; die alten Listen krank_liste und elternzeit_liste gibt es nicht mehr."""
        self.db.abschnitt_speichern(Abschnitt(date(2028, 4, 27), date(2028, 10, 26), 0, "elternzeit", "Mo,Di,Mi,Do,Fr"))
        s = bericht.steuer(self.db, 2028)
        self.assertGreater(s["elternzeit_tage"], 100)
        self.assertEqual(s["elternzeit_tage"], sum(z["tage"] for z in s["elternzeit_zeitraeume"]))
        self.assertEqual(s["elternzeit_zeitraeume"][0]["von"], "27.04.2028")
        self.assertFalse({"krank_liste", "elternzeit_liste"} & set(s))
        zeilen = bericht.uebersicht_zeilen(bericht.steuer(self.db, 2027))
        self.assertIn(["Erholungsurlaub (Tage)", 1], zeilen)
        self.assertIn(["Tage im Homeoffice (nur HO, ohne Büro)", 2], zeilen)

    def test_xlsx(self):
        import io
        import zipfile
        from xml.dom import minidom
        daten = dokument.steuer_xlsx(bericht.steuer(self.db, 2027))
        z = zipfile.ZipFile(io.BytesIO(daten))
        self.assertIsNone(z.testzip())
        namen = z.namelist()
        for teil in ("[Content_Types].xml", "_rels/.rels", "xl/workbook.xml", "xl/_rels/workbook.xml.rels", "xl/styles.xml",
                     "xl/worksheets/sheet1.xml", "xl/worksheets/sheet2.xml"):              # Übersicht und Krank; ohne Elternzeit kein drittes Blatt (Auftrag 29.11.2026)
            self.assertIn(teil, namen)
        for teil in namen:
            minidom.parseString(z.read(teil))                                           # jedes Teil ist gültiges XML
        blatt = z.read("xl/worksheets/sheet1.xml").decode("utf-8")
        self.assertIn("Homeoffice-Übersicht 2027", blatt)
        self.assertIn("Seite &amp;P von &amp;N", blatt)
        self.assertIn("<v>2</v>", blatt)                                                # Zahlen bleiben Zahlen
        self.assertEqual(z.read("xl/workbook.xml").decode("utf-8").count("<sheet "), 2)

    def test_xlsx_sonderzeichen(self):
        import io
        import zipfile
        from xml.dom import minidom
        from ausgabe import xlsx
        daten = xlsx.mappe([{"name": "A/B: [x]" + "y" * 40, "titel": "<&> \"quer\" \x01", "kopf": ["a", "Wert"], "zeilen": [["ä & <b>", 1.5], ["", None], [True, -3]]},
                            {"name": "a/b: [x]" + "y" * 40, "titel": "", "zeilen": []}, {}])
        z = zipfile.ZipFile(io.BytesIO(daten))
        for teil in z.namelist():
            minidom.parseString(z.read(teil))
        namen = [s.getAttribute("name") for s in minidom.parseString(z.read("xl/workbook.xml")).getElementsByTagName("sheet")]
        self.assertEqual(len({n.lower() for n in namen}), 3)
        self.assertTrue(all(len(n) <= 31 for n in namen), namen)
        self.assertEqual([xlsx._spalte(i) for i in (0, 25, 26, 701, 702)], ["A", "Z", "AA", "ZZ", "AAA"])

    def rechnernamen_nur_erlaubte(self, ordner):
        """funktionen.md 8.1 (a), (d): Rechnernamen in allen Texten (auch Teilen von f-Strings) aller app/**/*.py. Erlaubt sind XML-Namensräume
        (werden nie aufgerufen), reservierte Beispielnamen (RFC 2606, nie auflösbar) und GitHub nur in den Konstanten der Ausnahmen aus CLAUDE.md.
        Die CSP des Dienstes bleibt bei connect-src 'self' und nennt keine fremde Adresse. IP-Adressen treffen das Muster nicht."""
        import ast
        import os
        import re
        rechner = re.compile(r"https?://([a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,})")
        namensraeume, github = {"schemas.openxmlformats.org", "www.w3.org"}, {"api.github.com", "github.com"}
        github_konstanten = {("sicherung", "GITHUB_API"), ("update", "RELEASE_API"), ("update", "RELEASE_SEITE")}
        for wurzel, _, dateien in os.walk(ordner):
            for datei in (d for d in dateien if d.endswith(".py")):
                with open(os.path.join(wurzel, datei), encoding="utf-8") as f:
                    baum = ast.parse(f.read())
                konstanten = {id(k.value): k.targets[0].id for k in baum.body if isinstance(k, ast.Assign) and isinstance(k.targets[0], ast.Name)}
                for k in ast.walk(baum):
                    for name in rechner.findall(k.value) if isinstance(k, ast.Constant) and isinstance(k.value, str) else ():
                        gut = name in namensraeume or name.endswith(".example") or (name in github and (datei[:-3], konstanten.get(id(k))) in github_konstanten)
                        self.assertTrue(gut, f"{datei}: fremde Adresse {name}")

    def mail_nur_im_anmeldedienst(self, app_ordner):
        """Ausnahme seit 12.12.2026 (Entscheidung des Entwicklers, N15): smtplib nur im Anmeldedienst (Server (Docker)), dort nur im Mail-Teil, nie in der App. Der Anmeldedienst
        bindet genau diese Module ein; smtplib und ssl nur für den Versand an den SMTP-Server, den der Admin selbst einträgt (mail_senden)."""
        import ast
        wurzel = os.path.dirname(os.path.abspath(app_ordner))
        def importe(pfad):
            """Alle eingebundenen Module einer Datei."""
            with open(pfad, encoding="utf-8") as f:
                baum = ast.parse(f.read())
            return {a.name for k in ast.walk(baum) if isinstance(k, ast.Import) for a in k.names} | {k.module for k in ast.walk(baum) if isinstance(k, ast.ImportFrom)}
        dienst = os.path.join(wurzel, "anmeldedienst")
        mail = os.path.join(dienst, "anmelde_mail.py")   # seit 16.12.2026 (Anmeldedienst in Teilen): nur der Mail-Teil versendet
        for ordner in ("app", "anmeldedienst", "mobil"):
            for w, unter, namen in os.walk(os.path.join(wurzel, ordner)):
                unter[:] = [u for u in unter if u not in BAU_ORDNER]   # Bauausgaben (Gradle/Chaquopy bringen fremdes pip mit) sind kein Code der App
                for pfad in (os.path.join(w, n) for n in namen if n.endswith(".py")):
                    if pfad != mail:
                        self.assertEqual({m for m in importe(pfad) if m and m.split(".")[0] in ("smtplib", "email")}, set(), pfad)
        teile = [os.path.join(dienst, n) for n in os.listdir(dienst) if n.endswith(".py")]
        eigene = {n[:-3] for n in os.listdir(dienst) if n.endswith(".py")}
        self.assertEqual(set().union(*map(importe, teile)) - eigene, {"base64", "concurrent.futures", "contextlib", "errno", "filecmp", "getpass", "hashlib", "hmac", "html", "http.client", "io",
                                   "ipaddress", "json", "os", "pathlib", "re", "secrets", "shutil", "signal", "socket", "sqlite3", "stat", "string", "subprocess",
                                   "sys", "tempfile", "threading", "time", "unicodedata", "urllib.parse", "uuid", "http.server",
                                   "email.message", "email.utils", "queue", "smtplib", "ssl", "functools", "importlib.util", "select"})

    def fremde_importe(self, ordner, app=None):
        """Alle Einbindungen in ordner/**/*.py, die nicht auf der Liste stehen. Rückgabe: Liste der Meldungen (leer = alles erlaubt).
        app: Ordner, dessen Module zusätzlich als eigene gelten (Python-Start der Handy-Fassungen lädt die App).
        Wer eine neue Bibliothek braucht, trägt sie hier bewusst ein; Netz-Bibliotheken und Zusatzpakete gehören nicht dazu (Regel des Projekts)."""
        import ast
        import os
        erlaubt = {"base64", "binascii", "calendar", "collections", "copy", "csv", "dataclasses", "datetime", "errno", "functools", "gzip", "hashlib", "hmac", "html", "io", "json", "mimetypes", "os", "re",
                   "random", "secrets", "struct", "msvcrt", "shutil", "subprocess", "webbrowser",     # letzte vier: nur der Desktop-Starter (Sperrdatei, Fenster öffnen)
                   "ctypes", "ctypes.util", "glob", "_hashlib",                                               # nur aes.py: ruft AES aus der OpenSSL-Bibliothek auf, die Python mitbringt (kein Netz)
                   "sqlite3", "stat", "sys", "tempfile", "threading", "time", "traceback", "unicodedata", "zipfile", "zlib", "http.server", "xml.sax.saxutils",
                   "socket",                                                                                  # seit 20261117.0300, Auftrag (direkter Sync): nur server.eigene_adressen, zeigt die eigene Adresse an, sendet nichts
                   "ipaddress",                                                                               # nur server.koppel_lesen: prüft, dass ein Kopplungs-Code auf eine Adresse im eigenen Netz zeigt
                   "js",                                                                                      # der Browser in der Web-App (Pyodide)
                   "contextlib",                                                                          # seit Phase 2: db.aufnahme (Rekorder für Rückgängig), konfig.eigener_stand; öffnet nichts
                   "itertools",                                                                           # seit Phase 2: nur konfig (eindeutige Zähler rev je Regelstand), öffnet nichts
                   "bisect"}                                                                              # seit 16.12.2026: nur sync (Stand der Geräte, Suche in sortierten Zeiten), öffnet nichts
        # Netz-Bibliotheken nur in diesen Dateien, sonst nirgends (auch nicht in neuen Modulen)
        netz = {"daten/sicherung.py": {"urllib.request", "urllib.error",   # seit 20261116.2400, Freigabe: NetzZiel, nur zur selbst eingetragenen Adresse des eigenen Servers; seit 20261117 (Sync über GitHub) GitHubZiel, nur sicherung.GITHUB_API
                                       "ssl"},                            # seit 18.11.2026 (Sync hinter dem Anmeldedienst): nur NetzZiel, erkennt ein nicht vertrautes Zertifikat, öffnet nichts
                "daten/wecker.py": {"select"},                          # seit 16.12.2026 (Sofort-Sync): getrennt sieht nur, ob die Seite ihre Warte-Anfrage abbricht, öffnet nichts
                "daten/update.py": {"urllib.request", "urllib.error",    # seit 18.11.2026 (Auftrag „Update-Prüfung“): _anfrage, nur GET an update.RELEASE_API
                                    "http.client", "urllib.parse"},     # seit 08.12.2026 (Selbst-Update): http.client nur Fehlerarten in _holen, urllib.parse nur Prüfen der Adressen
                # Anmeldedienst (seit 16.12.2026 in Teilen, je Teil nur, was er braucht): http.client reicht Anfragen nur an die Dienste auf 127.0.0.1
                # weiter (test_huellen_ohne_verbindung_nach_aussen), urllib.parse zerlegt Formulare und kodiert Kopfzeilen; die übrigen starten und
                # beenden Dienste oder fragen im Terminal und öffnen nichts nach außen
                "anmeldedienst.py": {"http.client", "urllib.parse", "getpass", "queue", "signal", "string"},
                "anmelde_grund.py": {"string"},
                "anmelde_sitzungen.py": {"string", "uuid"},
                "anmelde_personen.py": {"filecmp", "pathlib", "uuid"},
                "anmelde_betrieb.py": {"http.client", "concurrent.futures", "pathlib"},
                "anmelde_weiterleitung.py": {"http.client", "urllib.parse",
                                             "select"},             # seit 16.12.2026 (Sofort-Sync): merkt nur, ob der Browser eine Warte-Anfrage abbricht, öffnet nichts
                "anmelde_mail.py": {"smtplib", "ssl", "email.message", "email.utils", "queue",   # seit 12.12.2026 (N15): nur mail_senden an den SMTP-Server des Admins (mail_nur_im_anmeldedienst)
                                    "importlib.util",   # seit 13.12.2026 (N15c): lädt nur app/daten/aes.py der eigenen App (Passwort des Mail-Kontos verschlüsseln)
                                    "string", "urllib.parse"},
                "handy_start.py": {"java"}}                             # Android (Chaquopy): ruft Klassen der eigenen Hülle auf
        dateien = sorted((os.path.join(w, n), n[:-3]) for w, _, namen in os.walk(ordner) for n in namen if n.endswith(".py"))   # auch Unterordner (Schichten, Routen)
        pakete = {teil for p, _ in dateien for teil in os.path.relpath(os.path.dirname(p), ordner).split(os.sep) if teil != os.curdir}
        eigene = {name for _, name in dateien} | pakete | ({n.removesuffix(".py") for n in os.listdir(app)} if app else set())
        fehler = []
        for pfad, _ in dateien:
            datei = os.path.relpath(pfad, ordner).replace(os.sep, "/")   # Meldung und Ausnahme mit Ordner: gleiche Namen in Unterordnern (routen/server.py) sind andere Dateien
            with open(pfad, encoding="utf-8") as f:
                baum = ast.parse(f.read())
            for knoten in ast.walk(baum):
                module = []
                if isinstance(knoten, ast.Import):
                    module = [a.name for a in knoten.names]
                elif isinstance(knoten, ast.ImportFrom):
                    module = [knoten.module or ""] + [f"{knoten.module}.{a.name}" for a in knoten.names if knoten.module in ("urllib", "http", "xml")]
                elif isinstance(knoten, ast.Call) and getattr(knoten.func, "id", "") in ("__import__", "eval", "exec"):
                    fehler.append(f"{datei}: {knoten.func.id} ist nicht erlaubt")
                for m in module:
                    nur_desktop = datei == "desktop.py" and m == "webview"           # seit 17.11.2026, Freigabe: eigenes App-Fenster, nur in der Windows-Datei, mit Rückfall auf den Browser
                    nur_web = datei == "daten/aes.py" and m.split(".")[0] == "Crypto"   # seit 22.11.2026 (Auftrag „Prüfen und umsetzen“): pycryptodome nur, wo OpenSSL fehlt (Web-App, Pyodide 314); rechnet nur, öffnet nichts
                    nur_server = datei == "routen/routen_export.py" and m == "urllib.parse" and isinstance(knoten, ast.Import)   # seit 18.11.2026 (Kalender): nur routen_export._kalender_arten und _kalender_kopf (Content-Disposition), zerlegt Abfrage-Parameter, öffnet nichts; nur die Form „import urllib.parse“, damit die Namenprüfung unten alle Aufrufe sieht
                    if not (m in erlaubt or m in netz.get(datei, ()) or nur_desktop or nur_web or nur_server or m in eigene or m.split(".")[0] in eigene):
                        fehler.append(f"{datei} bindet „{m}“ ein (nicht auf der Liste)")
        return fehler

    def test_netz_bibliothek_nur_in_freigegebener_datei(self):
        """Probe mit einem Mini-Baum: urllib.request ist nur in den freigegebenen Dateien erlaubt, ein erfundenes Modul damit fällt auf."""
        with tempfile.TemporaryDirectory() as ordner:
            for name in ("daten/update.py", "daten/fremd.py"):
                os.makedirs(os.path.join(ordner, "daten"), exist_ok=True)
                with open(os.path.join(ordner, name), "w", encoding="utf-8") as f:
                    f.write("import urllib.error\nimport urllib.request\n")
            self.assertEqual(self.fremde_importe(ordner), ["daten/fremd.py bindet „urllib.error“ ein (nicht auf der Liste)",
                                                           "daten/fremd.py bindet „urllib.request“ ein (nicht auf der Liste)"])

    def test_pycryptodome_nur_in_aes(self):
        """Probe mit einem Mini-Baum: pycryptodome (nur für die Web-App ohne OpenSSL) ist nur in daten/aes.py erlaubt."""
        with tempfile.TemporaryDirectory() as ordner:
            os.makedirs(os.path.join(ordner, "daten"))
            for name in ("daten/aes.py", "daten/fremd.py"):
                with open(os.path.join(ordner, name), "w", encoding="utf-8") as f:
                    f.write("from Crypto.Cipher import AES\n")
            self.assertEqual(self.fremde_importe(ordner), ["daten/fremd.py bindet „Crypto.Cipher“ ein (nicht auf der Liste)"])

    def test_huellen_ohne_verbindung_nach_aussen(self):
        """Auch Anmeldedienst (Server-Fassung) und Python-Start der Handy-Fassungen binden nur Erlaubtes ein und nennen keine fremde Adresse.
        Der Anmeldedienst verbindet sich nur mit den Diensten auf 127.0.0.1."""
        import ast
        import re
        wurzel = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
        app = os.path.join(wurzel, "app")
        for teil in ("anmeldedienst", "mobil/android/app/src/main/python", "mobil/web"):
            ordner = os.path.join(wurzel, teil)
            self.assertEqual(self.fremde_importe(ordner, app), [], teil)
            self.rechnernamen_nur_erlaubte(ordner)
        baum = ast.Module(body=[], type_ignores=[])   # alle Teile des Anmeldedienstes (seit 16.12.2026 mehrere Dateien) zusammen
        for name in sorted(os.listdir(os.path.join(wurzel, "anmeldedienst"))):
            if name.endswith(".py"):
                with open(os.path.join(wurzel, "anmeldedienst", name), encoding="utf-8") as datei:
                    baum.body += ast.parse(datei.read()).body
        ziele = [ast.unparse(k.args[0]) for k in ast.walk(baum) if isinstance(k, ast.Call) and ast.unparse(k.func).endswith("Connection")]
        self.assertTrue(ziele)
        self.assertEqual(set(ziele), {"'127.0.0.1'"})
        namen = {ast.unparse(k) for k in ast.walk(baum) if isinstance(k, ast.Attribute)}
        self.assertLessEqual({n for n in namen if re.fullmatch(r"urllib(\.\w+)+", n)}, {"urllib.parse", "urllib.parse.parse_qs", "urllib.parse.quote",
                                                                                                     "urllib.parse.urlsplit"})   # urlsplit: nur basis_pruefen (N15), öffnet nichts

    def test_keine_verbindung_nach_aussen(self):
        """Der Code der App öffnet keine Verbindungen und braucht keine Zusatzpakete: Jede eingebundene Bibliothek steht auf der Liste in fremde_importe."""
        import ast
        import re
        ordner = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app")
        self.assertEqual(self.fremde_importe(ordner), [])
        # „import urllib.parse“ macht in routen_export.py das ganze Paket urllib greifbar, auch urllib.request: Erlaubt sind daraus nur diese Namen
        namen = {ast.unparse(k) for k in ast.walk(ast.parse(apptext.alle())) if isinstance(k, ast.Attribute)}
        self.assertLessEqual({n for n in namen if re.fullmatch(r"urllib(\.\w+)+", n)}, {"urllib.parse", "urllib.parse.parse_qs"})
        # Seit 18.11.2026 (Auftrag, Sync hinter dem Anmeldedienst): NetzZiel spricht an der eingetragenen Adresse nur die Ablage und die Geräte-Anmeldung an
        with open(os.path.join(ordner, "daten/sicherung.py"), encoding="utf-8") as datei:
            sicherung_text = datei.read()
        pfade = {k.value for k in ast.walk(ast.parse(sicherung_text))
                 if isinstance(k, ast.Constant) and isinstance(k.value, str) and re.match(r"/(api|anmeldedienst)/", k.value)}
        self.assertEqual(pfade, {"/api/ablage", "/anmeldedienst/geraet"})
        self.rechnernamen_nur_erlaubte(ordner)
        self.mail_nur_im_anmeldedienst(ordner)
        # funktionen.md 8.1 (b): update.py bindet nur diese Module ein
        with open(os.path.join(ordner, "daten/update.py"), encoding="utf-8") as datei:
            baum = ast.parse(datei.read())
        importe = {a.name for k in ast.walk(baum) if isinstance(k, ast.Import) for a in k.names} | {k.module for k in ast.walk(baum) if isinstance(k, ast.ImportFrom)}
        self.assertEqual(importe, {"base64", "hashlib", "json", "os", "re", "shutil", "stat", "sys", "tempfile", "time", "zipfile", "datetime", "urllib.parse",
                                   "urllib.request", "urllib.error", "http.client", "daten", "urheber"})
        # Selbst-Update (Entscheidung des Entwicklers 08.12.2026): genau diese Hosts, nur https; der Prüf-Spiegel nur lokal und nur in der Prüfversion
        from daten import update
        self.assertEqual(update.DOWNLOAD_HOSTS, {"github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"})
        self.assertEqual(update.START_HOST, "github.com")
        self.assertEqual(update.SPIEGEL_HOSTS, {"127.0.0.1"})
        self.assertEqual(update.RELEASE_API, "https://api.github.com/repos/davidsaluda/zeiterfassung-app/releases/latest")
        with unittest.mock.patch.object(update, "VERSION", "20261208.1200"), unittest.mock.patch.dict(os.environ, {"HO_UPDATE_SPIEGEL": "http://127.0.0.1:9"}):
            self.assertEqual(update._quelle()["hosts"], update.DOWNLOAD_HOSTS)
            self.assertEqual(update._quelle()["schemata"], {"https"})
        # Ausnahme seit 18.11.2026 (Auftrag): genau die Adresse des Wikis als Konstante WIKI, nur als angeklickter Link in der Hilfe (unten geprüft)
        # Ausnahme seit 18.11.2026 (Update-Prüfung): genau die Release-Seite als Konstante ZUTUN_RELEASE, nur als angeklickter Link der Karte Zu tun und in der Hilfe (Über diese App)
        verboten = re.compile(r"https?://(?!www\.w3\.org/|github\.com/davidsaluda/zeiterfassung-app/wiki\";|github\.com/davidsaluda/zeiterfassung-app/releases/latest\";|github\.com/davidsaluda/zeiterfassung-app/issues\";|github\.com/davidsaluda/zeiterfassung\";)|[\"'`(]//[a-z0-9]|\bWebSocket\b|\bEventSource\b|\bXMLHttpRequest\b|sendBeacon|importScripts|@import")
        for wurzel, _, namen in os.walk(os.path.join(ordner, "web")):                 # auch Unterordner der Oberfläche
            for name in sorted(n for n in namen if n.endswith((".js", ".html", ".css", ".webmanifest", ".svg"))):
                datei = os.path.relpath(os.path.join(wurzel, name), ordner).replace(os.sep, "/")
                with open(os.path.join(wurzel, name), encoding="utf-8") as datei_web:
                    text = datei_web.read()
                self.assertIsNone(verboten.search(text), datei)
                for ziel in re.findall(r"fetch\(\s*([^,)]+)", text):                    # geladen wird nur von der eigenen Adresse (relative Pfade)
                    self.assertNotRegex(ziel, r"^[\"'`](https?:)?//", datei)
        skripte = webtext.lesen("app.js", os.path.join(ordner, "web"))                   # das Wiki nur als Link mit neuem Fenster, nie geladen
        self.assertEqual(skripte.count("zeiterfassung-app/wiki"), 1)
        self.assertEqual(re.findall(r'href="\$\{WIKI\}[^"]*"[^>]*', skripte), ['href="${WIKI}${seite}" target="_blank" rel="noopener"${mehr}'])   # Kopf-Link und Tiefenlinks (seit 22.11.2026) aus einer Stelle
        self.assertNotIn("(WIKI", skripte)
        self.assertEqual(skripte.count("zeiterfassung-app/releases/latest"), 1)          # die Release-Seite ebenso nur als Link der Karte Zu tun
        # Hilfe „Über diese App“ (22.11.2026): Ziel nur aus den Konstanten; in der Android-Hülle die APK, die sie im Browser öffnet (Fund F5, 12.12.2026)
        self.assertIn('const [ziel, text] = globalThis.ZeiterfassungHuelle ? [ZUTUN_RELEASE_DATEIEN[1], "Neueste Version herunterladen"] : [ZUTUN_RELEASE, "Neueste Version auf der Release-Seite"];', skripte)
        self.assertEqual(re.findall(r'href="\$\{ziel\}"[^>]*', skripte), ['href="${ziel}" target="_blank" rel="noopener noreferrer"'])
        # Karte Zu tun: Release-Seite oder (seit 06.12.2026, „Jetzt aktualisieren“) die Datei der Fassung, nur aus den Konstanten, nie aus der Antwort
        self.assertIn('const ZUTUN_RELEASE_DATEIEN = [ZUTUN_RELEASE + "/download/Zeiterfassung-Windows.zip", ZUTUN_RELEASE + "/download/Zeiterfassung-Android.apk", ZUTUN_RELEASE + "/download/Zeiterfassung-Server-Docker.zip"];', skripte)
        self.assertEqual(re.findall(r'href="\$\{fremd\}"[^>]*', skripte), ['href="${fremd}" target="_blank" rel="noopener noreferrer"'])
        self.assertIn("const fremd = [ZUTUN_RELEASE, ...ZUTUN_RELEASE_DATEIEN].find(z => z === e.ziel);", skripte)
        self.assertIn("Neueste Version auf der Release-Seite", skripte)
        self.assertNotIn("(ZUTUN_RELEASE", skripte)
        # Ausnahme seit 02.12.2026 (Wunsch des Entwicklers): die Issues-Seite als Konstante ISSUES, nur als angeklickter Link der Hilfe in Android
        self.assertEqual(skripte.count("zeiterfassung-app/issues"), 1)
        self.assertEqual(re.findall(r'href="\$\{ISSUES\}"[^>]*', skripte), ['href="${ISSUES}" target="_blank" rel="noopener noreferrer"'])
        self.assertNotIn("(ISSUES", skripte)
        # Ausnahme seit 02.12.2026 (Quelltext öffentlich): das Quelltext-Repo als Konstante QUELLTEXT, nur als angeklickter Link der Hilfe (Über diese App)
        self.assertEqual(skripte.count('davidsaluda/zeiterfassung"'), 1)
        self.assertEqual(re.findall(r'href="\$\{QUELLTEXT\}"[^>]*', skripte), ['href="${QUELLTEXT}" target="_blank" rel="noopener noreferrer"'])
        self.assertNotIn("(QUELLTEXT", skripte)


if __name__ == "__main__":
    unittest.main()


class DokumentFreieTage(unittest.TestCase):
    """Prüft, dass Feiertage unter der Woche in PDF und Word grau wie das Wochenende erscheinen."""
    def test_feiertag_grau_und_xml_wurzel(self):
        """Feiertage unter der Woche sind in PDF und Word grau wie das Wochenende; Arbeitstage nicht."""
        import tempfile
        from ausgabe import dokument
        from daten.db import Db
        with tempfile.TemporaryDirectory() as ordner:
            db = Db(os.path.join(ordner, "t.db"))
            zeilen = dokument.monat_dokument(db, 2026, 5)[-1][2]
            nach_tag = {z[0]: dokument._frei_zeile(z) for z in zeilen}
            self.assertTrue(nach_tag["1. Fr"])                                    # Tag der Arbeit
            self.assertTrue(nach_tag["2. Sa"])
            self.assertFalse(nach_tag["4. Mo"])
            self.assertEqual(list(zeilen[0]), zeilen[0][:])                      # bleibt eine gewöhnliche Liste für alle Formate
            import re
            import zlib
            roh = dokument.monat_pdf(db, 2026, 5)
            inhalt = b"".join(zlib.decompress(s) for s in re.findall(rb"stream\r?\n(.*?)\r?\nendstream", roh, re.S) if s[:1] == b"x").decode("latin-1")
            grau = "#eceef3"
            r, g, b = (int(grau[i:i + 2], 16) / 255 for i in (1, 3, 5))
            flaechen = re.findall(rf"{r:.3f} {g:.3f} {b:.3f} rg [\d. ]+ re f", inhalt)
            self.assertEqual(len(flaechen), 13)                                   # 10 Tage Wochenende, 1.5., Christi Himmelfahrt, Pfingstmontag
        quelle = apptext.alle()
        self.assertNotIn("steuer_auswertung", quelle)


class NeuesPython(unittest.TestCase):
    """Die App läuft mit der jeweils neuesten Python-Fassung (Server, Windows und Android 3.15): nichts benutzen, was Python abkündigt."""

    def test_kalender_ohne_veraltete_aufrufe(self):
        import warnings
        from ausgabe import export
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            text = export.kalender_ics([], lambda d: False).decode("utf-8")
        self.assertIn("BEGIN:VCALENDAR", text)

    def test_zeitstempel_bleibt_in_weltzeit(self):
        from datetime import datetime, timezone, timedelta
        from ausgabe import export
        from kern.regeln import Tag
        import inspect
        self.assertNotIn("utcnow", inspect.getsource(export))
        felder = {n: "" for n in inspect.signature(Tag).parameters}
        tag = Tag(**{**felder, "datum": __import__("datetime").date(2036, 3, 4), "art": "urlaub"})
        ortszeit = datetime(2036, 3, 1, 12, 0, 0, tzinfo=timezone(timedelta(hours=1)))
        self.assertIn("DTSTAMP:20360301T110000Z", export.kalender_ics([tag], lambda d: False, ortszeit).decode("utf-8"))


class GleitzeitKachel(unittest.TestCase):
    """Meldung vom 16.11.2026 (Bild vom iPhone, Montag, Stempeluhr läuft seit 06:00): „Ist Tag“ und „Ist KW“ standen auf 00:00 und liefen nicht mit,
    und „Ist KW: 00:00 von 08:00“ nannte als Soll der Woche nur das Soll bis heute."""

    def setUp(self):
        """Legt einen Temp-Ordner mit leerer Datenbank an."""
        import tempfile
        from daten.db import Db
        self.ordner = tempfile.TemporaryDirectory()
        self.db = Db(os.path.join(self.ordner.name, "t.db"))

    def tearDown(self):
        """Räumt den Temp-Ordner weg."""
        self.ordner.cleanup()

    def test_woche_nennt_das_soll_der_ganzen_woche(self):
        from kern import bericht
        kommend = bericht.woche(self.db, 2038, 9)                 # 01.03. bis 07.03.2038, ohne Feiertag, liegt in der Zukunft
        self.assertEqual((kommend["von"], kommend["soll"], kommend["soll_woche"], kommend["soll_woche_min"]), ("2038-03-01", "00:00", "40:00", 2400))
        self.db.tag_setzen(date(2024, 1, 15), 0, 0, "", "Beginn")  # Gleitzeit-Konto beginnt hier, sonst zählt 2024 kein Soll (woche.konto_beginn)
        vergangen = bericht.woche(self.db, 2024, 3)               # 15.01. bis 21.01.2024: Soll bis heute und Soll der Woche sind gleich
        self.assertEqual((vergangen["soll"], vergangen["soll_woche"]), ("40:00", "40:00"))
        feiertag = bericht.woche(self.db, 2024, 18)               # 29.04. bis 05.05.2024 mit dem 1. Mai
        self.assertEqual(feiertag["soll_woche"], "32:00")

    def test_gleittage_und_urlaub_zaehlen_nicht_zur_arbeitszeit_der_woche(self):
        """Meldung vom 16.11.2026: Woche mit zwei Gleittagen zeigte „von 40:00“. Zu arbeiten sind aber nur drei Tage.
        Ein Gleittag behält sein Soll für das Gleitzeit-Konto (er kostet 8 Stunden Guthaben), gearbeitet wird an ihm nicht."""
        from kern import bericht
        import server
        for datum, art in (("2038-03-01", "urlaub"), ("2038-03-04", "gleittag"), ("2038-03-05", "gleittag")):
            server.tag_speichern(self.db, {"datum": datum, "ho": "", "dst": "", "art": art, "notiz": ""})
        w = bericht.woche(self.db, 2038, 9)
        self.assertEqual((w["soll_woche"], w["soll_woche_min"]), ("16:00", 960))             # Di und Mi
        self.assertEqual([t["arbeit_min"] for t in w["tage"]], [0, 480, 480, 0, 0, 0, 0])
        self.assertEqual([t["soll_min"] for t in w["tage"]], [0, 480, 480, 480, 480, 0, 0])  # das Soll fürs Konto bleibt am Gleittag stehen
        self.assertEqual(bericht.woche(self.db, 2038, 11)["soll_woche"], "40:00")             # Woche ohne Einträge (KW 10 hätte den Faschingsdienstag)

    def test_gleittag_zieht_das_tagessoll_erst_an_seinem_tag_ab(self):
        """Frage vom 17.11.2026: Ein Gleittag kostet das Tagessoll (bei 40 Std. an 5 Tagen 8 Stunden), aber erst an dem Tag selbst."""
        from kern import bericht
        import server
        from kern import woche
        server.tag_speichern(self.db, {"datum": "2038-03-01", "ho": "", "dst": "", "art": "urlaub", "notiz": ""})   # das Konto zählt ab dem ersten Eintrag
        vorher_mi, vorher_do = woche.konto(self.db, date(2038, 3, 3)), woche.konto(self.db, date(2038, 3, 4))
        heute_vorher = bericht.gleitzeit(self.db)["konto_min"]
        server.tag_speichern(self.db, {"datum": "2038-03-04", "ho": "", "dst": "", "art": "gleittag", "notiz": ""})
        self.assertEqual(woche.konto(self.db, date(2038, 3, 3)), vorher_mi)                  # am Tag davor: noch nichts abgezogen
        self.assertEqual(woche.konto(self.db, date(2038, 3, 4)), vorher_do)                  # an dem Tag: dasselbe Soll wie ein Tag ohne Arbeit
        self.assertEqual(woche.konto(self.db, date(2038, 3, 4)) - woche.konto(self.db, date(2038, 3, 3)), -480)   # 8 Stunden
        self.assertEqual(bericht.gleitzeit(self.db)["konto_min"], heute_vorher)              # ein geplanter Gleittag ändert das Konto von heute nicht

    def test_woche_nennt_den_saldo_der_ganzen_woche(self):
        """Wunsch vom 16.11.2026: „Diese Woche“ gilt für die ganze Woche, nicht nur bis heute."""
        from kern import bericht
        import server
        server.tag_speichern(self.db, {"datum": "2038-03-01", "ho": "", "dst": "", "art": "urlaub", "notiz": ""})
        server.tag_speichern(self.db, {"datum": "2038-03-02", "ho": "6:00", "dst": "", "art": "", "notiz": ""})
        server.tag_speichern(self.db, {"datum": "2038-03-06", "ho": "2:00", "dst": "", "art": "", "notiz": ""})   # Samstag: Freizeitkonto, nicht die Woche
        w = bericht.woche(self.db, 2038, 9)
        self.assertEqual((w["soll_woche"], w["ist"], w["saldo_woche_min"]), ("32:00", "06:00", -1560))
        for datum in ("2038-03-03", "2038-03-04", "2038-03-05"):
            server.tag_speichern(self.db, {"datum": datum, "ho": "9:00", "dst": "", "art": "", "notiz": ""})
        w = bericht.woche(self.db, 2038, 9)
        self.assertEqual(w["saldo_woche_min"], 60)                                                                      # mehr gearbeitet als die Woche verlangt
        leer = bericht.woche(self.db, 2038, 11)
        self.assertEqual(leer["saldo_woche_min"], -2400)

    def test_woche_ohne_stand_des_freizeitkontos(self):
        """Auftrag vom 26.11.2026: Die Seite Woche zeigt die Karte Freizeitkonto nicht mehr; den Stand liefert GET /api/gleitzeit.
        Die Woche trägt nur noch freizeit_woche_min (Prüfdatensatz) und die Werte je Tag."""
        from kern import bericht
        import server
        server.tag_speichern(self.db, {"datum": "2038-03-06", "ho": "2:00", "dst": "", "art": "", "notiz": ""})   # Samstag: Freizeitkonto
        w = bericht.woche(self.db, 2038, 9)
        for weg in ("freizeit_konto", "freizeit_konto_min", "freizeit_woche"):
            self.assertNotIn(weg, w)
        self.assertEqual((w["freizeit_woche_min"], w["tage"][5]["freizeit_min"]), (0, 120))   # künftige Woche: die Summe zählt erst bis heute

    def test_woche_liefert_die_ist_minuten_zum_weiterzaehlen(self):
        from kern import bericht
        import server
        server.tag_speichern(self.db, {"datum": "2024-01-15", "ho": "7:30", "dst": "0:45", "art": "", "notiz": ""})
        w = bericht.woche(self.db, 2024, 3)
        self.assertEqual((w["ist"], w["ist_min"], w["tage"][0]["ist_min"], w["tage"][1]["ist_min"]), ("08:15", 495, 495, 0))

    def test_kachel_laeuft_mit_der_stempeluhr_mit(self):
        """Die Kachel zeigt gebuchte Zeit plus laufende Stempeluhr (nur wenn die Uhr heute gestartet ist) und zählt jede Sekunde weiter."""
        js = webtext.lesen("app.js")
        self.assertIn('const istLive = (id, min) => `<span id="${id}" data-min="${min}">${zeitText(min + laufendeMinuten())}</span>`;', js)
        self.assertIn('istLive("gz-tag", t.ist_min || 0)', js)                         # seit 24.11.2026 groß in der Kachel „Heute“
        self.assertIn('istLive("gz-kw", wo.ist_min)', js)                              # seit 16.11.2026 groß in der Kachel „Diese Woche“
        self.assertIn("von ${einheitFest(wo.soll_woche)} in KW\\u00a0${kw}", js)
        self.assertIn("von ${einheitFest(zeitText(t.arbeit_min || 0))} Tagessoll", js)
        self.assertNotIn("von ${wo.soll}`", js)
        self.assertIn("function gleitzeitLaufend() {", js)
        self.assertIn("const stempelHeute = () => !!(stempelDaten && stempelDaten.laeuft) && !stempelFrueher();", js)
        self.assertIn("return wert + steigung * (i - von);", js)                    # seit 25.11.2026 aus den Stücken „live“ des Dienstes, wie „Gehen“ bucht (tests/test_tag_live.py)
        self.assertIn("setInterval(sekundenTakt, 1000);", js)                        # Web-Fund 14 (08.12.2026): nur bei laufender Uhr (test_abfragen_0812)
        self.assertIn("gleitzeitLaufend();", webtext.block(js, "function sekundenTakt("))


class HochrechnungRunden(unittest.TestCase):
    """Debug 20.12.2026: Die Büro-Minuten der Hochrechnung runden kaufmännisch (bericht.runden) wie die Büro-Tage derselben Antwort,
    nicht auf die gerade Zahl (round)."""

    def test_halbe_minute_rundet_auf(self):
        # Fünf Soll-Tage mit 485 Minuten, 0,5 Büro-Tage: 0,5 × 485 = 242,5 Minuten → 243 (round gab 242), Büro-Tage 0,5 → 1
        a = [Abschnitt(date(2037, 1, 1), date(2037, 12, 31), tagesminuten="Mo:485,Di:485,Mi:485,Do:485,Fr:485")]
        with konfig.eigener_stand():                                    # Voreinstellungen (Fasching, Feiertage), unabhängig vom Rechner
            h = bericht.hochrechnung([], set(), a, date(2037, 3, 2), date(2037, 3, 6), rate_hand=0.5, heute=date(2037, 3, 2))
        self.assertEqual((h["buero"], h["buero_tage"]), (bericht.fmt_dauer(243), 1))
