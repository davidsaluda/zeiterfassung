# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Starter der portablen Desktop-Fassung (Entwurf: DESKTOP.md). Doppelklick genügt: kein Admin-Recht, keine Anmeldung, keine Installation.

- Die App ist ein Ordner (Zeiterfassung.exe mit _internal, seit 22.11.2026; vorher eine Datei). Daten und Zugangsdaten liegen versteckt im Benutzerprofil
  (siehe datenordner), oder in HO_DATEN. Im Ordner der App entsteht nichts, ein Update ersetzt ihn ganz.
- Der Dienst lauscht nur auf 127.0.0.1, auf einem freien Port, und lässt nur diese Adresse zu (HO_HOSTS).
- Die Oberfläche öffnet sich als eigenes App-Fenster (pywebview mit der Web-Anzeige von Windows, WebView2;
  Wunsch vom 17.11.2026). Schließt die Person das Fenster, endet der Dienst. Gibt es diese Anzeige nicht, öffnet sich wie früher ein Fenster von Edge
  oder Chrome (mit eigenem Profil im Datenordner) oder ein gewöhnlicher Tab; beendet wird dann über „App beenden“ in der Fußzeile.
- Ein zweiter Start öffnet nur das Fenster der laufenden App (Sperrdatei statt Netzabfrage).
- Andere Programme auf dem Rechner kommen nicht an den Dienst: Je Start gilt ein Zugangsgeheimnis, das nur das eigene Fenster bekommt."""
import io
import json
import os
import secrets
import shutil
import subprocess
import sys
import threading
import time
import webbrowser

from daten import einmal, protokoll

if os.name == "nt":                                          # nur Windows; der Import darf anderswo (Server, Tests) nicht scheitern
    import msvcrt

LAEUFT = "laeuft.json"
SPERRE = "laeuft.sperre"
DATENBANK = "zeiterfassung.db"                              # nur ein Ordner „daten“ mit dieser Datei stammt von der App
ZEITSTEMPEL = "%Y-%m-%d_%H%M%S"
UMZUG_SPERRE = "Zeiterfassung.umzug.sperre"                 # neben dem Profil: Zwei gleichzeitige Starts ziehen nie zugleich um
PROTOKOLL = "protokoll.txt"
PROTOKOLL_TAUSCH = "tausch.txt"                              # Hilfsprogramm des Selbst-Updates: angehängt, protokoll.txt gehört der neuen Fassung
FENSTER_PROFIL = "fenster"
APP_PROFIL = "fenster-app"                                  # Speicher des eigenen App-Fensters (Cookies, Darstellung) im Datenordner
ZEIGEN = "zeigen"                                           # ein zweiter Start legt diese Datei an: Das laufende App-Fenster kommt nach vorn
# Fester Port je Datenordner (N2, 12.12.2026): Der Speicher des Fensters (localStorage, etwa „Zu tun“ › „Ausblenden“ › „Nicht mehr zeigen“) gilt je Ursprung samt Port
# und war mit einem freien Port je Start nach jedem Neustart leer. Zuerst der gemerkte, sonst DESKTOP_ANSCHLUSS; belegt: einmal ein freier. Gemerkt wird
# nur der Port des ersten Starts: Ein später belegter Port verschiebt den Ursprung nicht dauerhaft (die Merker der Person liegen am alten).
ANSCHLUSS = "anschluss"
DESKTOP_ANSCHLUSS = 8796                                    # neben 8793/8794 (Freigaben) und 8795 (Android), außerhalb der Ports, die Windows frei vergibt
ANSCHLUSS_MIN, ANSCHLUSS_MAX = 1024, 65535
FREIGABEN = (8793, 8794)                                    # feste Ports der Freigaben (routen/anschluesse.py), nie für das Fenster
# Startgröße des App-Fensters (N9, 12.12.2026), in logischen Pixeln wie pywebview: Der Live-Stand zeigt Heute, Woche und Gleitzeit erst ab
# UEBERSICHT_DREI_KACHELN Breite der Inhaltsspalte nebeneinander (start.css, Container „uebersicht“, --start-kennzahlen:3). Daneben liegen Seitenleiste,
# Ränder (328 px, gemessen in Chrome) und die freigehaltene Rinne des Scrollbalkens (17 px, grundlage.css: scrollbar-gutter:stable; NEBEN_DER_UEBERSICHT)
# und der Rahmen des Fensters. Eine von der Person gezogene Größe (FENSTER_GROESSE) bleibt, außer sie ist kleiner als BISHERIGE_VORGABE (je Achse
# höchstens die Arbeitsfläche, sonst bliebe auf kleinen Bildschirmen nie eine).
UEBERSICHT_DREI_KACHELN = 860
NEBEN_DER_UEBERSICHT = 328 + 17                             # Messwert, kein Unit-Test; geprüft von pruef_windows_app.py (Startfenster: drei Kacheln)
FENSTER_RAHMEN = 16                                         # linker und rechter Rand eines Windows-Fensters (je 8 px bei 100 %)
SPIELRAUM = 8                                               # pywebview rundet beim Skalieren (125 %, 150 %) ab; ohne Reserve fiele der Live-Stand knapp unter die Stufe
FENSTER_BREITE = UEBERSICHT_DREI_KACHELN + NEBEN_DER_UEBERSICHT + FENSTER_RAHMEN + SPIELRAUM
FENSTER_HOEHE = 860
BISHERIGE_VORGABE = (1180, 860)                             # Startgröße bis 12.12.2026 (zwei Kacheln)
FENSTER_MIN = (360, 520)
FENSTER_GROESSE = "fenster.json"                            # zuletzt gezogene Größe des App-Fensters, logische Pixel
GROESSE_MAX = 32767                                         # größte Fenstergröße, die Windows kennt; mehr in fenster.json ist Unsinn
DPI_NORMAL = 96                                             # 100 % Skalierung unter Windows
SPI_GETWORKAREA = 0x0030                                    # SystemParametersInfoW: Arbeitsfläche des Hauptbildschirms ohne Taskleiste
DPI_SYSTEM = -2                                             # DPI_AWARENESS_CONTEXT_SYSTEM_AWARE: so misst pywebview (SetProcessDPIAware)
# Was die App selbst in ihren Datenordner legt (hier, in server.py, daten/sicherung.py und daten/konfig.py). Nur ein Ordner allein mit solchen Namen zieht ins Profil um;
# hat er weitere, gehört er der Person (Windows unterscheidet „daten“ und „Daten“ nicht), und nichts darin wandert.
APP_NAMEN = frozenset(n + endung for n in (DATENBANK, "homeoffice.db", "demo.db") for endung in ("", "-wal", "-shm", "-journal")) | {
    "geraet.json", "geraet.json.teil", LAEUFT, SPERRE, PROTOKOLL, ZEIGEN, ANSCHLUSS, FENSTER_GROESSE, FENSTER_PROFIL, FENSTER_PROFIL + "-firefox", APP_PROFIL,
    "sicherung", "abgleich", "profile"}
TITEL = "Zeiterfassung"
# Selbst-Update (Schnittstelle U „Windows-Tausch“): Die neue Zeiterfassung.exe aus <App>.neu tauscht die Ordner selbst. Die Befehlszeile
# --tauschen --app --pid --daten bleibt in allen Fassungen gleich, weil immer die alte Fassung die neue aufruft.
EXE = "Zeiterfassung.exe"
NEU, ALT, KAPUTT = ".neu", ".alt", ".kaputt"
TAUSCHEN = "--tauschen"
UPDATE_TAUSCH = "HO_UPDATE_TAUSCH"                          # "1": vom Hilfsprogramm gestartet (Lebenszeichen schreiben, <App>.neu stehen lassen)
UPDATE_VORHER = "HO_UPDATE_VORHER"                          # eigene Version der alten Fassung, nur für den Rückweg am Prüf-Spiegel
WARTEN_ENDE, WARTEN_LEBEN = 30.0, 90.0                      # Sekunden: Ende der alten Fassung, Lebenszeichen der neuen
WARTEN_BEENDEN = 10                                         # Sekunden nach terminate bzw. kill der neuen Fassung im Rückweg
VOR_UPDATE = "vor-update"                                   # Sicherung der Datenbank vor dem Tausch (Ordner „sicherung“)
UMBENENNEN_VERSUCHE = 20                                    # Windows gibt Ordner eines eben beendeten Prozesses (oder nach dem Virenscanner) erst kurz danach frei
MARKIERUNG = ":Zone.Identifier"                             # Stream, mit dem Windows Dateien aus dem Internet markiert (Mark of the Web)
NOTWEG = "Rechtsklick auf die Zip > Eigenschaften > Zulassen, danach neu entpacken"
# Erste Anzeige im App-Fenster, bis der Dienst antwortet (fester Text, keine Daten, kein Skript): WebView2 startet so parallel zum Dienst.
LADESEITE = ('<!doctype html><html lang="de"><head><meta charset="utf-8"><title>Zeiterfassung</title><style>:root{color-scheme:light dark}'
             'body{margin:0;height:100vh;display:grid;place-items:center;font:1.1rem system-ui,sans-serif}</style></head>'
             '<body><p role="status">Zeiterfassung startet …</p></body></html>')
# Startfehler (Fund 3, 08.12.2026): fester Text ohne Details; Einzelheiten nur im Protokoll
STARTFEHLER = ("Die Zeiterfassung konnte nicht starten. Häufige Gründe: Die Datenbank ist gesperrt oder der Datenordner ist nicht beschreibbar. "
               "Einzelheiten stehen in protokoll.txt im Datenordner der App (%LOCALAPPDATA%\\Zeiterfassung). Deine Daten bleiben.")
STARTFEHLER_SEITE = ('<!doctype html><html lang="de"><head><meta charset="utf-8"><title>Zeiterfassung</title><style>:root{color-scheme:light dark}'
                     'body{margin:0;min-height:100vh;display:grid;place-items:center;font:1.1rem system-ui,sans-serif}p{max-width:34rem;padding:1.5rem}</style>'
                     f'</head><body><p role="alert">{STARTFEHLER} Schließe dieses Fenster und starte die App neu.</p></body></html>')
# Rückweg gescheitert (Ordner gesperrt): fester Text mit den Ordnernamen, ohne Pfad; Einzelheiten nur im Protokoll
RUECKWEG_FEHLER = ("Das Update ist gescheitert, und die alte Version ließ sich nicht zurückholen. Sie liegt im Ordner „{alt}“ neben dem Ordner „{app}“: "
                   "„{app}“ löschen, „{alt}“ in „{app}“ umbenennen und die App starten. Deine Daten bleiben.")
NUR_WINDOWS = "Die Windows-App gibt es nur für Windows. Auf anderen Systemen: die Web-App im Browser."
WEITERGEREICHT = 3.0                                        # endet der Browser-Prozess so schnell, hat ein schon laufender Browser das Fenster übernommen
# Browser für das Fenster der App: Name -> Stellen unter Windows (Umgebungsvariable, Rest des Pfads). Die Reihenfolge gilt, solange die Person nichts gewählt hat.
BROWSER = {
    "edge": (("ProgramFiles(x86)", "Microsoft/Edge/Application/msedge.exe"), ("ProgramFiles", "Microsoft/Edge/Application/msedge.exe")),
    "chrome": (("ProgramFiles", "Google/Chrome/Application/chrome.exe"), ("ProgramFiles(x86)", "Google/Chrome/Application/chrome.exe"),
               ("LOCALAPPDATA", "Google/Chrome/Application/chrome.exe")),
    "firefox": (("ProgramFiles", "Mozilla Firefox/firefox.exe"), ("ProgramFiles(x86)", "Mozilla Firefox/firefox.exe"),
                ("LOCALAPPDATA", "Mozilla Firefox/firefox.exe")),
}
# Firefox im eigenen Profil: keine Begrüßungsseiten, keine Frage nach dem Standardbrowser, keine Messdaten, Fenster ohne wiederhergestellte Sitzung
FIREFOX_EINSTELLUNG = "".join(f'user_pref("{k}", {v});\n' for k, v in (
    ("browser.shell.checkDefaultBrowser", "false"), ("browser.aboutwelcome.enabled", "false"), ("startup.homepage_welcome_url", '""'),
    ("startup.homepage_welcome_url.additional", '""'), ("browser.startup.homepage_override.mstone", '"ignore"'), ("browser.startup.page", "0"),
    ("datareporting.policy.dataSubmissionEnabled", "false"), ("datareporting.healthreport.uploadEnabled", "false"), ("toolkit.telemetry.enabled", "false"),
    ("toolkit.telemetry.reporting.policy.firstRun", "false"), ("browser.sessionstore.resume_from_crash", "false"), ("app.update.auto", "false"),
    ("browser.tabs.warnOnClose", "false"), ("browser.warnOnQuit", "false")))


def basis() -> str:
    """Der Ordner des Programms: bei der gebauten Fassung der Ordner der .exe, sonst der Projektordner über „app“."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def hat_datenbank(ordner: str) -> bool:
    """Liegt die Datenbank der App in diesem Ordner?"""
    return os.path.isfile(os.path.join(ordner, DATENBANK))


def mit_datenbank(*ordner: str) -> str:
    """Der erste der Ordner, in dem die Datenbank liegt, sonst der erste: So startet die App nie leer, solange es ihre Daten noch gibt."""
    return next((o for o in ordner if hat_datenbank(o)), ordner[0])


def alter_datenordner(ordner: str) -> bool:
    """Stammt der Ordner von den Fassungen 20261117.1201 bis .1422? Nur mit Datenbank und nur mit Namen aus APP_NAMEN (Schreibweise egal)."""
    try:
        namen = os.listdir(ordner)
    except OSError:
        return False
    return hat_datenbank(ordner) and all(n.lower() in APP_NAMEN for n in namen)


def umzug_offen(neben: str, profil: str) -> bool:
    """Gibt es etwas umzuziehen? Ein alter Datenordner neben der .exe, oder ein abgebrochener Umzug: Das Profil hat keine Datenbank, „.neu“ schon."""
    return alter_datenordner(neben) or (not hat_datenbank(profil) and hat_datenbank(profil + ".neu"))


def datenordner() -> str:
    """HO_DATEN, sonst bei der gebauten Fassung der versteckte Ordner im Benutzerprofil (%LOCALAPPDATA%\\Zeiterfassung).
    Daten und Zugangsdaten bleiben so am selben Ort, egal von wo die Datei startet (auch aus einem Download oder einem entpackten Zip), und niemand sieht sie neben der .exe.
    Den Ordner „daten“ neben der .exe (Fassungen 20261117.1201 bis .1422) zieht der erste Start ins Profil um (siehe umziehen), aber nur, wenn darin die
    Datenbank und sonst nur Dateien der App liegen. Ein Ordner „Daten“ der Person mit eigenen Dateien bleibt liegen; hat das Profil noch keine Datenbank,
    gilt er an Ort und Stelle wie in den alten Fassungen. Der Umzug läuft unter einer eigenen Sperre: Ein gleichzeitiger zweiter Start wartet und prüft neu.
    Bekommt er sie nicht, zieht er nicht um. Beim Arbeiten am Quelltext: „daten“ im Projektordner."""
    eigen = os.environ.get("HO_DATEN", "").strip()
    if eigen:
        return eigen
    neben = os.path.join(basis(), "daten")
    if not getattr(sys, "frozen", False):
        return neben
    wurzel = os.environ.get("LOCALAPPDATA", "").strip() or os.path.join(os.path.expanduser("~"), "AppData", "Local")
    profil = os.path.join(wurzel, "Zeiterfassung")
    if not umzug_offen(neben, profil):
        return mit_datenbank(profil, neben)
    try:
        os.makedirs(wurzel, exist_ok=True)
        with open(os.path.join(wurzel, UMZUG_SPERRE), "a+b") as sperre:   # Schließen gibt die Sperre frei
            sperre.seek(0)
            msvcrt.locking(sperre.fileno(), msvcrt.LK_LOCK, 1)          # wartet bis etwa 10 s, bis ein gleichzeitiger Start fertig umgezogen ist
            return umziehen(neben, profil)
    except OSError:
        return mit_datenbank(profil, neben, profil + ".neu")


def umziehen(neben: str, profil: str) -> str:
    """Zieht unter der Umzugssperre den alten Datenordner ins Profil um und gibt den Datenordner für diesen Start zurück.
    Erst ganz nach „.neu“, dann umbenennen: Scheitert das Verschieben, ist im Profil nichts verändert. Ein älterer Stand im Profil bleibt als Reserve
    „-vor-umzug-<Zeit>“ liegen. Ein Rest „.neu“ eines abgebrochenen Umzugs wird fertig eingesetzt, wenn es keinen alten Ordner mehr gibt, sonst
    unter Zeitstempel beiseitegelegt (er kann die einzige Kopie sein). Scheitert ein Schritt (Datei gesperrt, etwa weil die App schon läuft), wird der
    Stand vor dem Versuch hergestellt, so weit das geht; zurück kommt dann der erste Ordner mit der Datenbank, und der nächste Start versucht es neu."""
    halb, zeit = profil + ".neu", time.strftime(ZEITSTEMPEL)
    if not umzug_offen(neben, profil):                       # erneut unter der Sperre: Ein gleichzeitiger Start kann inzwischen umgezogen sein
        return mit_datenbank(profil, neben)
    verschoben = alter_datenordner(neben)                    # sonst wird nur ein Rest „.neu“ fertig eingesetzt
    if verschoben:
        try:
            if os.path.exists(halb):
                os.rename(halb, f"{halb}-{zeit}")
            shutil.move(neben, halb)
        except OSError:
            return mit_datenbank(neben, halb, profil)
    reserve = f"{profil}-vor-umzug-{zeit}"
    try:
        if os.path.exists(profil):
            os.rename(profil, reserve)
        os.rename(halb, profil)
    except OSError:                                          # z. B. hält eine laufende App Dateien im Profil offen
        try:
            if os.path.isdir(reserve) and not os.path.exists(profil):
                os.rename(reserve, profil)
            if verschoben:                                   # nur zurück, was dieser Start verschoben hat: nie in einen Ordner „Daten“ der Person
                shutil.move(halb, neben)
        except OSError:                                      # auch der Rückweg scheitert (etwa ein Virenscanner hält Dateien offen)
            pass
        return mit_datenbank(neben, halb, profil, reserve)
    return profil


class Sperre:
    """Nur eine laufende App je Datenordner. Die Sperre hält das Betriebssystem; sie fällt weg, wenn der Prozess endet (auch nach einem Absturz)."""

    def __init__(self, daten: str):
        """Merkt den Pfad der Sperrdatei im Datenordner."""
        self.pfad, self.datei = os.path.join(daten, SPERRE), None

    def bekommen(self) -> bool:
        """Versucht, die Sperre zu bekommen. True, wenn die App sonst nicht läuft; False, wenn schon eine Instanz läuft."""
        datei = open(self.pfad, "a+b")
        try:
            datei.seek(0)
            msvcrt.locking(datei.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            datei.close()
            return False
        self.datei = datei
        return True

    def freigeben(self) -> None:
        """Gibt die Sperre frei (Datei schließen)."""
        if self.datei is not None:
            self.datei.close()                              # Schließen gibt die Sperre frei
            self.datei = None


def browser_vorhanden(umgebung=os.environ, vorhanden=os.path.isfile) -> dict:
    """Die installierten Browser: Name -> Pfad, in der Reihenfolge von BROWSER."""
    gefunden = {}
    for name, stellen in BROWSER.items():
        pfad = next((p for variable, rest in stellen if umgebung.get(variable) for p in [os.path.join(umgebung[variable], *rest.split("/"))] if vorhanden(p)), None)
        if pfad:
            gefunden[name] = pfad
    return gefunden


def browser_suchen(umgebung=os.environ, vorhanden=os.path.isfile, wahl: str = ""):
    """Pfad des gewählten Browsers, sonst des ersten vorhandenen (Edge, Chrome, Firefox), oder None."""
    gefunden = browser_vorhanden(umgebung, vorhanden)
    return gefunden.get(wahl) or next(iter(gefunden.values()), None)


def browser_wahl(daten: str) -> str:
    """Die Wahl der Person aus geraet.json („“ = noch keine, „standard“ = gewöhnlicher Tab im Standardbrowser)."""
    try:
        with open(os.path.join(daten, "geraet.json"), encoding="utf-8") as f:
            wahl = json.load(f).get("browser", "")
        return wahl if isinstance(wahl, str) else ""
    except (OSError, ValueError, AttributeError):
        return ""


def fenster_befehl(browser: str, adresse: str, daten: str) -> list:
    """Eigenes Fenster mit eigenem Profil: Der gestartete Prozess lebt genau so lange wie das Fenster, und die Darstellung wandert mit dem Ordner mit.
    Edge und Chrome zeigen ein Fenster ohne Adresszeile. Firefox kennt das nicht: Dort ist es ein gewöhnliches Fenster im eigenen Profil."""
    if os.path.basename(browser).lower().startswith("firefox"):
        profil = os.path.join(daten, FENSTER_PROFIL + "-firefox")
        os.makedirs(profil, exist_ok=True)
        with open(os.path.join(profil, "user.js"), "w", encoding="utf-8") as f:
            f.write(FIREFOX_EINSTELLUNG)
        # -wait-for-browser: Unter Windows startet sonst nur ein Starter, der sofort endet; so lebt der Prozess mit dem Fenster
        return [browser, "-no-remote", "-wait-for-browser", "-profile", profil, "-new-window", adresse, "-width", "1180", "-height", "860"]
    return [browser, f"--app={adresse}", f"--user-data-dir={os.path.join(daten, FENSTER_PROFIL)}", "--no-first-run", "--no-default-browser-check",
            "--disable-background-mode", "--disable-features=msEdgeStartupBoost,Translate", "--window-size=1180,860"]


def fenster_oeffnen(adresse: str, daten: str):
    """-> der Prozess des Fensters (endet mit dem Fenster) oder None, wenn nur ein gewöhnlicher Tab geöffnet werden konnte."""
    wahl = browser_wahl(daten)
    browser = None if wahl == "standard" else browser_suchen(wahl=wahl)
    if browser:
        try:
            return subprocess.Popen(fenster_befehl(browser, adresse, daten), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            pass
    webbrowser.open(adresse)
    return None


def markierung_entfernen(ordner: str) -> int:
    """Den Stream Zone.Identifier von allen Dateien unter ordner entfernen: .NET (pythonnet für das App-Fenster) lädt keine Assemblys,
    die als „aus dem Internet“ markiert sind. -> Zahl der entfernten Markierungen. Fehler (z. B. schreibgeschützter Ort) still, einmal gemeldet."""
    entfernt, gemeldet = 0, False
    for wurzel, _, dateien in os.walk(ordner):
        for name in dateien:
            try:
                os.remove(os.path.join(wurzel, name) + MARKIERUNG)
                entfernt += 1
            except FileNotFoundError:
                pass
            except OSError as e:
                if not gemeldet:
                    protokoll.fehler(f"Markierung „aus dem Internet“ ließ sich nicht entfernen. Falls kein App-Fenster kommt: {NOTWEG}.", e, drosseln=False)
                    gemeldet = True
    return entfernt


def eigene_markierung_entfernen() -> None:
    """Nur in der gebauten Fassung: die Markierung der eigenen Programmdateien (sys._MEIPASS, nie außerhalb) vor dem Laden der Anzeige entfernen."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        beginn = time.perf_counter()
        entfernt = markierung_entfernen(sys._MEIPASS)
        print(f"Markierung „aus dem Internet“: {entfernt} entfernt ({(time.perf_counter() - beginn) * 1000:.0f} ms)", flush=True)


def arbeitsflaeche():
    """-> ((links, oben, Breite, Höhe) der Arbeitsfläche des Hauptbildschirms ohne Taskleiste in physischen Pixeln, Skala = DPI / 96),
    oder None, wenn Windows sie nicht nennt. Gemessen wie pywebview (systemweite Skalierung), ob der Prozess schon DPI-bewusst ist oder nicht."""
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
        user32.SetThreadDpiAwarenessContext.argtypes = (ctypes.c_void_p,)
        vorher = user32.SetThreadDpiAwarenessContext(DPI_SYSTEM)
        try:
            r = wintypes.RECT()
            if not user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(r), 0):
                return None
            dpi = user32.GetDpiForSystem() or DPI_NORMAL
        finally:
            user32.SetThreadDpiAwarenessContext(vorher)
        return (r.left, r.top, r.right - r.left, r.bottom - r.top), dpi / DPI_NORMAL
    except (AttributeError, OSError):                        # kein Windows oder eine Fassung ohne diese Aufrufe: die Vorgabe
        return None


def startgroesse(flaeche, skala: float, gespeichert=None) -> tuple:
    """Lage und Größe des App-Fensters beim Start -> (x, y, Breite, Höhe) in logischen Pixeln (wie pywebview).
    flaeche: Arbeitsfläche (links, oben, Breite, Höhe) in physischen Pixeln, skala: DPI / 96, gespeichert: (Breite, Höhe) der Person oder None.
    Die gespeicherte Größe gilt, wenn sie je Achse nicht kleiner als BISHERIGE_VORGABE bzw. die kleinere Arbeitsfläche ist, sonst
    FENSTER_BREITE × FENSTER_HOEHE (3 Kacheln); beides höchstens die Arbeitsfläche (abgerundet), das Fenster in deren Mitte."""
    links, oben, breite, hoehe = (int(v / skala) for v in flaeche)
    gilt = gespeichert and all(g >= min(v, f) for g, v, f in zip(gespeichert, BISHERIGE_VORGABE, (breite, hoehe)))
    b, h = gespeichert if gilt else (FENSTER_BREITE, FENSTER_HOEHE)
    b, h = min(b, breite), min(h, hoehe)
    return links + (breite - b) // 2, oben + (hoehe - h) // 2, b, h


def gewaehlte_groesse(gemeldet: list, start: tuple, flaeche) -> tuple:
    """Die Größe, die die Person zuletzt im normalen Fenster gewählt hat -> (Breite, Höhe) oder None.
    gemeldet: alle Größen aus resized in logischen Pixeln, zuletzt die beim Schließen, start: Startgröße, wie pywebview sie zurückmeldet, flaeche: (Breite, Höhe) der
    Arbeitsfläche oder None. Minimiert (kleiner als FENSTER_MIN) und maximiert (samt Rahmen größer als die Arbeitsfläche) zählen nicht; nach
    Größe statt über die Ereignisse maximized/minimized, weil pywebview jedes Ereignis in einem eigenen Faden ruft (Reihenfolge offen).
    Bekannte Grenze: flaeche ist die des Hauptbildschirms; auf einem größeren zweiten Bildschirm gilt ein größeres Fenster als maximiert."""
    grenze = flaeche or (GROESSE_MAX, GROESSE_MAX)
    for groesse in reversed(gemeldet):
        if all(klein <= g <= gross for g, klein, gross in zip(groesse, FENSTER_MIN, grenze)):
            return None if tuple(groesse) == tuple(start) else groesse
    return None


def groesse_lesen(daten: str):
    """Die zuletzt gezogene Fenstergröße aus FENSTER_GROESSE -> (Breite, Höhe) oder None (fehlt, kaputt, keine ganzen Zahlen in Grenzen)."""
    try:
        with open(os.path.join(daten, FENSTER_GROESSE), encoding="utf-8") as f:
            werte = json.load(f)
        groesse = (werte["breite"], werte["hoehe"])
    except (OSError, ValueError, TypeError, KeyError):
        return None
    if all(type(g) is int and 0 < g <= GROESSE_MAX for g in groesse):
        return groesse
    return None


def groesse_schreiben(daten: str, groesse) -> None:
    """Merkt die Fenstergröße (Breite, Höhe) in FENSTER_GROESSE; scheitert das Schreiben, startet das Fenster beim nächsten Mal mit der Vorgabe."""
    try:
        with open(os.path.join(daten, FENSTER_GROESSE), "w", encoding="utf-8") as f:
            json.dump({"breite": int(groesse[0]), "hoehe": int(groesse[1])}, f)
    except OSError:
        pass


def app_fenster_da() -> bool:
    """Gibt es das eigene App-Fenster (pywebview ist in der gebauten Datei, beim Arbeiten am Quelltext nur, wenn installiert)?"""
    try:
        import webview  # noqa: F401
        return True
    except Exception as e:                                   # auch ein Fehler beim Laden der Anzeige
        protokoll.fehler("Kein eigenes App-Fenster, es öffnet sich der Browser", e, drosseln=False)
        return False


def app_fenster(adresse_holen, daten: str, halt: threading.Event) -> bool:
    """Das eigene App-Fenster zeigen und warten, bis es geschlossen ist. -> False, wenn es nicht geöffnet werden konnte (dann der Browser).
    Das Fenster öffnet sofort mit LADESEITE; adresse_holen() startet gleich danach im Hintergrund den Dienst (parallel zum Hochfahren der Anzeige)
    und liefert die Adresse, die das Fenster dann lädt.
    Scheitert adresse_holen, schließt sich das Fenster und der Fehler kommt hier heraus.
    „App beenden“ (halt) schließt das Fenster; ein zweiter Start (Datei ZEIGEN) holt es nach vorn."""
    try:
        import webview
        webview.settings["ALLOW_DOWNLOADS"] = True              # Exporte und Sicherungen speichern (fragt nach dem Ort)
        webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
        gemessen = arbeitsflaeche()
        lage = startgroesse(*gemessen, groesse_lesen(daten)) if gemessen else (None, None, FENSTER_BREITE, FENSTER_HOEHE)
        skala = gemessen[1] if gemessen else 1.0
        start = tuple(int(int(v * skala) / skala) for v in lage[2:])  # wie pywebview: in physische Pixel und zurück, je abgerundet
        flaeche = tuple(int(v / skala) for v in gemessen[0][2:]) if gemessen else None
        fenster = webview.create_window(TITEL, html=LADESEITE, x=lage[0], y=lage[1], width=lage[2], height=lage[3], min_size=FENSTER_MIN,
                                        text_select=True)    # sonst hängt pywebview einen <style>-Block an, den die CSP sperrt; das Markieren regelt grundlage.css
    except Exception as e:
        protokoll.fehler("Kein eigenes App-Fenster, es öffnet sich der Browser", e, drosseln=False)
        return False
    gezogen, am_ende = [], []
    try:
        fenster.events.resized += lambda breite, hoehe: gezogen.append((breite, hoehe))
    except AttributeError:                                      # Fenster ohne Ereignisse: Es öffnet trotzdem, nur ohne gemerkte Größe
        pass

    def beim_schliessen():
        """Merkt die Größe beim Schließen. closing läuft gesperrt im Fenster-Faden, resized je Handler in einem eigenen Faden (Reihenfolge offen):
        Nur diese Größe ist sicher die letzte. Vor shown nicht lesen (width wartet sonst bis 15 s auf shown)."""
        if fenster.events.shown.is_set():
            am_ende.append((fenster.width, fenster.height))
    try:
        fenster.events.closing += beim_schliessen
    except AttributeError:
        pass
    gescheitert, verworfen = [], threading.Event()            # verworfen: webview.start scheiterte, lauf nimmt den Browser (Fund 2)
    # der Dienst startet, während webview.start WebView2 und .NET lädt (bis zu Sekunden); der Wächter holt nur noch die Adresse ab
    adresse_kommt = {}

    def vorstarten():
        """Startet den Dienst und merkt die Adresse oder den Fehler für den Wächter."""
        try:
            adresse_kommt["wert"] = adresse_holen()
        except Exception as e:
            adresse_kommt["fehler"] = e
    vorstart = threading.Thread(target=vorstarten, daemon=True)
    vorstart.start()

    def wache():
        """Wächter im Hintergrund: wartet auf den Dienst und lädt die App ins Fenster, holt es danach nach vorn, wenn ein zweiter Start
        die Datei „zeigen“ anlegt, und schließt es bei „App beenden“."""
        try:
            vorstart.join()
            if "fehler" in adresse_kommt:
                raise adresse_kommt["fehler"]
            fenster.load_url(adresse_kommt["wert"])
        except Exception as e:
            if verworfen.is_set():                              # kein Fenster: lauf ist schon auf dem Browser-Weg, den darf der Wächter nicht beenden
                return
            gescheitert.append(e)                               # Dienst startet nicht: fester Text im Fenster, die Person schließt es (Fund 3)
            try:
                fenster.load_html(STARTFEHLER_SEITE)
                e.gezeigt = True
            except Exception:
                halt.set()
        while not halt.wait(0.5) and not verworfen.is_set():
            zeigen = os.path.join(daten, ZEIGEN)
            if os.path.exists(zeigen):
                try:
                    os.remove(zeigen)
                    fenster.restore()
                    fenster.show()
                except Exception:
                    pass
        try:
            fenster.destroy()                                   # „App beenden“; ist das Fenster schon zu, passiert nichts
        except Exception:
            pass

    try:
        webview.start(wache, private_mode=False, storage_path=os.path.join(daten, APP_PROFIL))
    except Exception as e:
        verworfen.set()
        protokoll.fehler(f"Das App-Fenster ließ sich nicht starten, es öffnet sich der Browser. Stammt die Zip aus dem Internet: {NOTWEG}.", e, drosseln=False)
        return False
    gewaehlt = gewaehlte_groesse(gezogen + am_ende, start, flaeche)   # pywebview meldet auch die Startgröße: gemerkt wird nur eine gewählte
    if gewaehlt:
        groesse_schreiben(daten, gewaehlt)
    if gescheitert:
        raise gescheitert[0]
    return True


def _prozess_warten(pid: int, frist: float) -> bool:
    """Wartet bis frist Sekunden auf das Ende des Prozesses pid (Windows: WaitForSingleObject). True, wenn er beendet ist oder nicht mehr da."""
    import ctypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = ctypes.c_void_p
    griff = kernel.OpenProcess(0x00100000, False, pid)        # SYNCHRONIZE
    if not griff:
        return True                                         # kein solcher Prozess (mehr)
    try:
        return kernel.WaitForSingleObject(ctypes.c_void_p(griff), int(frist * 1000)) == 0
    finally:
        kernel.CloseHandle(ctypes.c_void_p(griff))


def _programm_starten(befehl: list, umgebung: dict = None):
    """Startet ein Programm unabhängig von diesem Prozess (ohne Konsole, ohne geerbte Ein- und Ausgabe) mit seinem eigenen Ordner als Arbeitsverzeichnis:
    Windows benennt keinen Ordner um, der das Arbeitsverzeichnis eines laufenden Prozesses ist (sonst scheiterte der Tausch nach einem Start per Doppelklick)."""
    return subprocess.Popen(befehl, env=umgebung, cwd=os.path.dirname(befehl[0]), close_fds=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            creationflags=getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))


def _umbenennen(von: str, nach: str) -> None:
    """os.rename mit Wiederholung: Ein eben beendeter Prozess hält Dateien unter Windows noch kurz. Fehler: OSError nach dem letzten Versuch."""
    for versuch in range(UMBENENNEN_VERSUCHE):
        try:
            os.rename(von, nach)
            return
        except OSError:
            if versuch == UMBENENNEN_VERSUCHE - 1:
                raise
            time.sleep(0.5)


def tausch_argumente(argv: list):
    """Befehlszeile des Hilfsprogramms: --tauschen --app <Ordner> --pid <Zahl> --daten <Ordner>. -> {"app", "pid", "daten"} oder None."""
    if len(argv) != 7 or argv[0] != TAUSCHEN or argv[1::2][1:] != ["--pid", "--daten"] or argv[1] != "--app" or not argv[4].isdigit():
        return None
    return {"app": argv[2], "pid": int(argv[4]), "daten": argv[6]}


def _auf_lebenszeichen_warten(daten: str, version: str, prozess, frist: float) -> bool:
    """Wartet bis frist Sekunden, bis die neue Fassung ihr Lebenszeichen mit version schreibt. False, wenn sie vorher endet oder die Frist abläuft."""
    from daten import update
    ende = time.monotonic() + frist
    while time.monotonic() < ende:
        if update.lebenszeichen_lesen(daten) == version:
            return True
        if prozess.poll() is not None:
            return False
        time.sleep(0.1)
    return update.lebenszeichen_lesen(daten) == version


def _rueckweg(app: str, daten: str, version: str, prozess, starten, gelaufen: bool = True) -> int:
    """Die neue Fassung startete nicht: diese Version nicht erneut laden, beenden, <App> -> <App>.kaputt, <App>.alt -> <App>, alte Fassung starten. -> 1.
    gelaufen=False (Kopieren oder Starten scheiterte, die neue Fassung lief nie): vorübergehend (update.scheitern), die Version bleibt erlaubt.
    Kein Schritt endet mit Traceback (das Hilfsprogramm hat keine Konsole): Fehler kommen mit Art und Stapel, ohne Meldungstext ins Protokoll. Scheitert das Umbenennen,
    bleibt <App>.alt stehen und die Person sieht RUECKWEG_FEHLER mit den Ordnernamen."""
    from daten import update
    if gelaufen:                                            # zuerst: auch wenn danach etwas scheitert, lädt die App diese Version nie wieder
        _versuchen(update.ablehnen, daten, version, "start")
    else:
        _versuchen(update.scheitern, daten, "tausch")
    if prozess is not None:
        _versuchen(_beenden, prozess)
    try:
        shutil.rmtree(app + KAPUTT, ignore_errors=True)
        if os.path.isdir(app):
            _umbenennen(app, app + KAPUTT)
        _umbenennen(app + ALT, app)
    except OSError as e:
        protokoll.fehler("Rückweg", e, drosseln=False)
        name = os.path.basename(app)
        startfehler_zeigen(RUECKWEG_FEHLER.format(app=name, alt=name + ALT))
        return 1
    _versuchen(starten, [os.path.join(app, EXE)], _alte_umgebung())
    return 1


def _beenden(prozess) -> None:
    """Beendet die gestartete neue Fassung: terminate, nach WARTEN_BEENDEN Sekunden kill. Fehler: subprocess.TimeoutExpired, wenn auch kill nicht wirkt."""
    prozess.terminate()
    try:
        prozess.wait(WARTEN_BEENDEN)
    except subprocess.TimeoutExpired:
        prozess.kill()
        prozess.wait(WARTEN_BEENDEN)


def _versuchen(schritt, *argumente) -> None:
    """Ein Schritt des Rückwegs; ein Fehler kommt mit Art und Stapel, ohne Meldungstext ins Protokoll, die nächsten Schritte laufen weiter."""
    try:
        schritt(*argumente)
    except Exception as e:                                  # jeder Fehler: das Hilfsprogramm soll die alte Fassung trotzdem zurückholen
        protokoll.fehler("Rückweg", e, drosseln=False)


def _alte_umgebung() -> dict:
    """Umgebung für den Neustart der alten Fassung: ohne UPDATE_TAUSCH, mit ihrer eigenen Version (nur am Prüf-Spiegel wirksam)."""
    from daten import update
    umgebung = {k: v for k, v in os.environ.items() if k != UPDATE_TAUSCH}
    umgebung[update.EIGENE] = os.environ.get(UPDATE_VORHER, "")
    return umgebung


def tauschen(app: str, pid: int, daten: str, quelle: str = None, warten=_prozess_warten, starten=_programm_starten, frist: float = WARTEN_LEBEN) -> int:
    """Hilfsprogramm des Selbst-Updates (läuft als neue Zeiterfassung.exe aus <App>.neu = quelle): wartet auf das Ende der alten Fassung (pid),
    <App> -> <App>.alt (ein älteres .alt wird ersetzt), quelle -> <App> kopiert, neue Fassung gestartet; sie muss binnen frist ihr Lebenszeichen schreiben,
    sonst Rückweg (_rueckweg). Die Datenbank liegt außerhalb von <App> und bleibt unberührt. Rückgabe: 0 Erfolg, 1 sonst (alte Fassung läuft dann wieder,
    oder sie lief noch und es wurde nichts getauscht), 2 bei fremdem Ziel (_tausch_ziel_passt, _tausch_daten_passt) oder Daten in <App>
    (update.daten_im_app_ordner): nichts angefasst."""
    from daten import update
    quelle, version, prozess = quelle or basis(), update.eigene(), None
    if not _tausch_ziel_passt(app, quelle) or not _tausch_daten_passt(daten, version) or update.daten_im_app_ordner(app, daten):
        return 2
    _versuchen(_protokoll, daten, PROTOKOLL_TAUSCH, "a", getattr(sys, "frozen", False))   # erst jetzt: --daten ist der eigene Datenordner
    if not warten(pid, WARTEN_ENDE):                        # vorübergehend: sonst lehnte der nächste Start die Version wegen update_tauschversuch ab
        _versuchen(update.scheitern, daten, "tausch")
        return 1
    try:
        shutil.rmtree(app + ALT, ignore_errors=True)
        update.lebenszeichen_loeschen(daten)
        _umbenennen(app, app + ALT)
    except OSError:                                         # nichts verschoben (meist kurz gesperrt): die alte Fassung wieder starten
        _versuchen(update.scheitern, daten, "tausch")
        _versuchen(starten, [os.path.join(app, EXE)], _alte_umgebung())
        return 1
    try:
        shutil.copytree(quelle, app)
        prozess = starten([os.path.join(app, EXE)], {**os.environ, UPDATE_TAUSCH: "1"})
    except OSError as e:                                    # die neue Fassung lief nie (Platte voll, Virenscanner): vorübergehend, nicht sperren
        protokoll.fehler("Tausch", e, drosseln=False)
        return _rueckweg(app, daten, version, None, starten, gelaufen=False)
    if _auf_lebenszeichen_warten(daten, version, prozess, frist):
        return 0
    return _rueckweg(app, daten, version, prozess, starten)


def _tausch_daten_passt(daten: str, version: str) -> bool:
    """Ist --daten der Datenordner, der genau diese Version als bereit gemerkt hat (geraet.json „update_bereit“)? Nur lesen: Eine fremde Befehlszeile
    lässt so in keinem anderen Ordner etwas schreiben (Ablehnen, Lebenszeichen)."""
    from daten import sicherung
    if not os.path.isfile(os.path.join(daten, sicherung.GERAET_DATEI)):    # geraet_lesen legte die Datei sonst an
        return False
    try:
        b = sicherung.geraet_lesen(daten).get("update_bereit")
    except OSError:
        return False
    return isinstance(b, dict) and b.get("version") == version


def _tausch_ziel_passt(app: str, quelle: str) -> bool:
    """Gehört --app zu diesem Hilfsprogramm? Nur, wenn es aus <app>.neu läuft und in <app> eine Zeiterfassung.exe liegt: Eine fremde Befehlszeile
    lässt so keinen anderen Ordner löschen oder umbenennen."""
    gleich = os.path.normcase(os.path.abspath(quelle)) == os.path.normcase(os.path.abspath(app) + NEU)
    return gleich and os.path.isfile(os.path.join(app, EXE)) and not os.path.islink(app)


def _sichern_vor_update(daten: str) -> None:
    """Kopie der Datenbank nach sicherung/vor-update-<Zeit>.db (wie vor dem Wiederherstellen), wenn es sie gibt."""
    pfad = os.path.join(daten, DATENBANK)
    if os.path.isfile(pfad):
        from daten.db import Db
        Db(pfad)._kopie(VOR_UPDATE)


def tausch_starten(daten: str, app: str, starten=_programm_starten) -> bool:
    """Startet das Hilfsprogramm, wenn ein geprüftes Paket bereitliegt: Datenbank sichern, Paket nach <App>.neu entpacken (ein altes .neu wird ersetzt),
    <App>.neu/Zeiterfassung.exe --tauschen … starten. Danach muss diese Fassung sofort enden. -> True, wenn das Hilfsprogramm läuft.
    Ein Fehler steht danach in update_fehler; ein beschädigtes Paket wird abgelehnt, ein Dateifehler oder ein Paket ohne Signatur gilt als
    vorübergehend (update.scheitern).
    Dann läuft diese Fassung normal weiter. Lief für diese Version schon ein Hilfsprogramm, und diese (alte) Fassung startet trotzdem wieder
    (update_tauschversuch), tat es nichts: Die Version wird abgelehnt („start“), sonst endete jeder Start gleich wieder."""
    import sqlite3                                          # erst hier: der zweite Start bleibt schnell
    from daten import sicherung, update
    b = update.bereit(daten)
    if not b:
        return False
    if update.daten_im_app_ordner(app, daten):             # der Tausch zöge die Daten mit nach <App>.alt
        update.scheitern(daten, "daten")
        return False
    if sicherung.geraet_lesen(daten).get("update_tauschversuch") == b["version"]:
        update.ablehnen(daten, b["version"], "start")
        return False
    neu = app + NEU
    try:
        inhalt = update.gepruefter_inhalt(daten, b)          # erst nach der Signatur sichern, entpacken und tauschen
        _sichern_vor_update(daten)
        shutil.rmtree(neu, ignore_errors=True)
        update.entpacken(io.BytesIO(inhalt), neu)
        umgebung = {**os.environ, update.EIGENE: b["version"], UPDATE_VORHER: update.eigene()}
        sicherung.geraet_aendern(daten, update_tauschversuch=b["version"])
        starten([os.path.join(neu, EXE), TAUSCHEN, "--app", app, "--pid", str(os.getpid()), "--daten", daten], umgebung)
        return True
    except update.UpdateFehler as e:
        if e.art == "tausch":                               # vorübergehend (Paket ohne Signatur aus älterer Fassung): neu laden
            update.scheitern(daten, e.art)
        else:
            update.ablehnen(daten, b["version"], e.art)
    except (OSError, sqlite3.Error):                        # vorübergehend (Sicherung, gesperrtes .neu, Platte voll): Version nicht sperren
        update.scheitern(daten, "tausch")
    shutil.rmtree(neu, ignore_errors=True)
    return False


def update_beim_start(daten: str, app) -> bool:
    """Beim Start (E4 a): Reste eines Tauschs löschen und ein bereitliegendes Paket installieren. -> True, wenn das Hilfsprogramm läuft und diese
    Fassung sofort enden muss. Ohne App-Ordner (Quelltext) nichts. Die vom Hilfsprogramm gestartete Fassung installiert nichts und meldet
    „installiert“ erst mit dem Lebenszeichen (_lebenszeichen): Startet ihr Dienst nicht, bliebe die Meldung sonst nach dem Rückweg stehen.
    Jeder Fehler hier kommt mit Art und Stapel, ohne Meldungstext ins Protokoll (-> False): Ein Update darf den Start nie verhindern."""
    if not app:
        return False
    try:
        update_aufraeumen(app)
        if os.environ.get(UPDATE_TAUSCH) == "1":
            return False
        from daten import update
        return update.art() == "still" and tausch_starten(daten, app)
    except Exception as e:                                  # auch Fehler beim Merken des Fehlers (geraet.json gesperrt)
        protokoll.fehler("Update beim Start", e, drosseln=False)
        return False


def update_aufraeumen(app: str) -> None:
    """Beim Start: Reste eines Tauschs löschen (<App>.neu, <App>.kaputt); <App>.alt bleibt bis zum nächsten Tausch (Rückweg von Hand).
    Die vom Hilfsprogramm gestartete Fassung lässt .neu stehen: Das Hilfsprogramm läuft noch daraus."""
    if os.environ.get(UPDATE_TAUSCH) != "1":
        shutil.rmtree(app + NEU, ignore_errors=True)
    shutil.rmtree(app + KAPUTT, ignore_errors=True)


def _protokoll(daten: str, name: str = PROTOKOLL, modus: str = "w", immer: bool = False) -> None:
    """Die gebaute Fassung hat keine Konsole: Meldungen gehen in eine kleine Datei im Datenordner (Vorgabe: protokoll.txt, bei jedem Start neu).
    immer: auch mit vorhandenem sys.stdout (das Hilfsprogramm läuft mit stdout auf DEVNULL, siehe _programm_starten)."""
    if immer or sys.stdout is None or sys.stderr is None:
        sys.stdout = sys.stderr = open(os.path.join(daten, name), modus, encoding="utf-8", buffering=1)


def _zweiter_start(daten: str, fenster) -> int:
    """Die App läuft schon: deren Fenster zeigen. Steht laeuft.json noch nicht (erste Sekunden) oder ist das eigene App-Fenster offen, legt dieser
    Start „zeigen“ an; das App-Fenster holt sich dann selbst nach vorn (Fund 5). Im Browser-Weg öffnet er dessen Adresse. -> 0."""
    laeuft = _laeuft_lesen(daten)
    if laeuft and not _laeuft_lesen(daten, "app_fenster"):
        fenster(adresse(*laeuft), daten)
    else:
        open(os.path.join(daten, ZEIGEN), "w").close()
    return 0


def _laeuft_lesen(daten: str, feld: str = ""):
    """-> (Port, Zugangsgeheimnis) der laufenden App oder None. Mit feld: nur dieser Wert aus der Datei."""
    try:
        with open(os.path.join(daten, LAEUFT), encoding="utf-8") as f:
            d = json.load(f)
        if feld:
            return d.get(feld)
        port, zugang = d["port"], d["zugang"]
        return (port, zugang) if isinstance(port, int) and 0 < port < 65536 and isinstance(zugang, str) and zugang.isalnum() else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _laeuft_schreiben(daten: str, port: int, zugang: str, eigen: bool) -> None:
    """laeuft.json für den zweiten Start schreiben: Port, Prozess, Zugangsgeheimnis und ob das eigene App-Fenster offen ist (eigen).
    Wer diese Datei lesen darf, darf auch die Datenbank lesen."""
    # laeuft.json liegt im geschützten Datenordner (ordner_schuetzen); 0o600 schadet unter Windows nicht
    with os.fdopen(os.open(os.path.join(daten, LAEUFT), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        json.dump({"port": port, "pid": os.getpid(), "zugang": zugang, "app_fenster": eigen}, f)


def anschluss_lesen(daten: str) -> int:
    """Der gemerkte Port dieses Datenordners; fehlt die Datei oder steht Unsinn darin: DESKTOP_ANSCHLUSS."""
    try:
        with open(os.path.join(daten, ANSCHLUSS), encoding="ascii") as f:
            port = int(f.read().strip())
    except (OSError, ValueError, UnicodeDecodeError):
        return DESKTOP_ANSCHLUSS
    return port if ANSCHLUSS_MIN <= port <= ANSCHLUSS_MAX and port not in FREIGABEN else DESKTOP_ANSCHLUSS


def _dienst_erstellen(server, daten: str, zugang: str):
    """Erstellt den Dienst auf 127.0.0.1, zuerst auf dem gemerkten Port (anschluss_lesen), ist der belegt, auf einem freien (server.erstellen
    öffnet die Datenbank dabei nur einmal).
    Beim ersten Start (noch kein Merker) merkt er sich den Port, auf dem er läuft. Dazu einmal je Gerät die Automatik für einen schon gewählten
    Ordner (ziele.ordner_bestand_umstellen). -> (httpd, db) wie server.erstellen."""
    # ausweichen positionell: Attrappen von server.erstellen in den Tests nehmen nur *a
    httpd, db = server.erstellen(daten, anschluss_lesen(daten), "127.0.0.1", "127.0.0.1:{port},localhost:{port}", zugang, True)
    if not os.path.exists(os.path.join(daten, ANSCHLUSS)):
        try:
            with open(os.path.join(daten, ANSCHLUSS), "w", encoding="ascii") as f:
                f.write(str(httpd.server_address[1]))
        except OSError:                                     # ohne Merker starten; gemerkt wird beim nächsten Start
            pass
    from routen.ziele import ordner_bestand_umstellen
    ordner_bestand_umstellen(daten)
    return httpd, db


def adresse(port: int, zugang: str) -> str:
    """Einstieg für das eigene Fenster: Der Dienst setzt daraufhin das Zugangs-Cookie und leitet auf / um."""
    return f"http://127.0.0.1:{port}/?z={einmal.einmal_token(zugang)}"


def ordner_schuetzen(daten: str) -> None:
    """Datenordner anlegen und nur für die Person lesbar machen (unter Windows ab Python 3.13 über mode=0o700).
    makedirs verschärft einen vorhandenen oder umgezogenen Ordner nicht."""
    os.makedirs(daten, mode=0o700, exist_ok=True)


def lauf(daten: str, fenster=fenster_oeffnen, halt: threading.Event = None, bereit=None) -> int:
    """Die App starten und warten, bis das Fenster geschlossen oder „App beenden“ gewählt wird. bereit(port, zugang): Rückruf für Tests."""
    ordner_schuetzen(daten)
    os.environ["HO_PLATTFORM"] = "desktop"
    sperre = Sperre(daten)
    if not sperre.bekommen():                               # läuft schon: nur das Fenster zeigen
        return _zweiter_start(daten, fenster)
    _protokoll(daten)                                       # erst mit der Sperre: Ein zweiter Start leerte sonst das Protokoll der laufenden App (Fund 4)
    halt = halt or threading.Event()
    eigene_markierung_entfernen()                           # vor dem ersten „import webview“ (lädt pythonnet)
    eigen = fenster is fenster_oeffnen and app_fenster_da()     # Tests geben ein eigenes „fenster“ mit und bekommen den Browser-Weg
    if eigen:
        os.environ["HO_FENSTER"] = "app"                    # der Dienst bietet dann keine Browser-Wahl an
    app = update_app_ordner()
    if update_beim_start(daten, app):                       # das Hilfsprogramm tauscht die Ordner, sobald dieser Prozess endet
        sperre.freigeben()
        return 0
    zugang = secrets.token_hex(32)                          # gilt nur für diesen Start
    dienst = {}                                             # httpd und port, sobald der Dienst läuft; ende, sobald lauf aufräumt
    start_sperre = threading.Lock()                         # das Aufräumen wartet auf einen laufenden Start (Fenster zu während des Starts)

    def installieren() -> None:
        """POST /api/update/installieren: App beenden, danach startet lauf das Hilfsprogramm des Tauschs."""
        dienst["installieren"] = True
        halt.set()

    def starten() -> int:
        """Startet den Dienst genau einmal (im App-Fenster aus dessen Wächter, parallel zum Start der Anzeige) -> Port.
        Fehler: RuntimeError, wenn lauf schon aufräumt (sonst schriebe ein später Start laeuft.json mit einem toten Geheimnis)."""
        with start_sperre:
            return _dienst_starten(daten, zugang, eigen, halt, dienst, installieren, bereit)
    try:
        if eigen and app_fenster(lambda: adresse(starten(), zugang), daten, halt):
            halt.set()                                      # Fenster geschlossen oder „App beenden“: Wächter und Automatik enden, finally beendet den Dienst
            return 0
        os.environ.pop("HO_FENSTER", None)                  # kein App-Fenster möglich: wie bisher mit Browser-Wahl
        port = starten()
        if eigen:
            _laeuft_schreiben(daten, port, zugang, False)   # sonst hielte ein zweiter Start den Browser für das App-Fenster
        beginn = time.monotonic()
        prozess = fenster(adresse(port, zugang), daten)
        while not halt.is_set():
            if prozess is not None and prozess.poll() is not None:
                if time.monotonic() - beginn >= WEITERGEREICHT:
                    break                                   # die Person hat das Fenster geschlossen
                prozess = None                              # ein laufender Browser mit demselben Profil zeigt das Fenster: weiter, bis „App beenden“
            halt.wait(0.5)
        halt.set()
        if prozess is not None and prozess.poll() is None:
            prozess.terminate()                             # „App beenden“: auch das Fenster schließen, sonst bliebe ein totes Fenster stehen
        return 0
    finally:
        _aufraeumen(daten, app, dienst, start_sperre, sperre)


def _dienst_starten(daten: str, zugang: str, eigen: bool, halt: threading.Event, dienst: dict, installieren, bereit) -> int:
    """Startet den lokalen Dienst, falls er noch nicht läuft, und trägt httpd und port in dienst ein -> Port. Nur unter start_sperre aufrufen (lauf).
    Danach laufen Dienst, Tagessicherung und Automatik in eigenen Fäden; laeuft.json und Lebenszeichen sind geschrieben, bereit(port, zugang) gerufen.
    Fehler: RuntimeError, wenn lauf schon aufräumt (dienst hat „ende“)."""
    if "ende" in dienst:
        raise RuntimeError("Die App wird beendet")
    if "port" not in dienst:
        import server                                   # erst hier: Der zweite Start bleibt schnell, und das Fenster wartet nicht auf die Importe
        dienst["httpd"], db = _dienst_erstellen(server, daten, zugang)
        port = dienst["httpd"].server_address[1]
        dienst["httpd"].RequestHandlerClass.beenden = halt.set
        _laeuft_schreiben(daten, port, zugang, eigen)
        dienst["httpd"].RequestHandlerClass.installieren = staticmethod(installieren)   # sonst bekäme sie den Handler als erstes Argument
        threading.Thread(target=dienst["httpd"].serve_forever, daemon=True).start()
        _lebenszeichen(daten)
        threading.Thread(target=server.tagessicherung, args=(db, daten), daemon=True).start()   # nach dem Start: die Seite wartet nicht aufs Kopieren (Fund 14)
        threading.Thread(target=server._lokale_automatik, args=(db, daten, halt), daemon=True).start()
        print(f"Zeiterfassung (Desktop) läuft auf Port {port}", flush=True)
        dienst["port"] = port
        if bereit:
            bereit(port, zugang)
    return dienst["port"]


def _aufraeumen(daten: str, app: str, dienst: dict, start_sperre: threading.Lock, sperre) -> None:
    """Ende von lauf, in dieser Folge: Start sperren (dienst „ende“), Dienst beenden, laeuft.json löschen, Sperre freigeben,
    danach „Jetzt installieren“, falls gewählt."""
    with start_sperre:
        dienst["ende"] = True
    if "port" in dienst:                                # nur ein laufender Dienst lässt sich beenden (shutdown wartet sonst ewig)
        dienst["httpd"].shutdown()
        dienst["httpd"].server_close()
    elif "httpd" in dienst:
        dienst["httpd"].server_close()
    try:
        os.remove(os.path.join(daten, LAEUFT))
    except OSError:
        pass
    sperre.freigeben()
    if dienst.get("installieren"):
        jetzt_installieren(daten, app)


def jetzt_installieren(daten: str, app: str, starten=_programm_starten) -> None:
    """„Jetzt installieren“, nachdem der Dienst beendet ist: Hilfsprogramm starten (tausch_starten). Scheitert das, startet diese Fassung neu,
    sonst wäre die App ohne Meldung weg; der Fehler steht dann in update_fehler."""
    try:
        if tausch_starten(daten, app, starten):
            return
    except OSError as e:                                    # auch das Merken des Fehlers scheiterte: trotzdem neu starten
        protokoll.fehler("Installieren", e, drosseln=False)
    starten([sys.executable], {k: v for k, v in os.environ.items() if k != UPDATE_TAUSCH})


def update_app_ordner():
    """Ordner der gebauten App für das Selbst-Update (update.app_ordner) oder None beim Arbeiten am Quelltext."""
    from daten import update
    return update.app_ordner()


def _lebenszeichen(daten: str) -> None:
    """Vom Hilfsprogramm gestartet: Der Dienst antwortet, also gilt das Update als installiert (update.installiert_melden), und das Lebenszeichen
    beendet das Warten des Tauschs. Ein Schreibfehler hält den Start nicht an."""
    if os.environ.get(UPDATE_TAUSCH) == "1":
        from daten import update
        try:
            update.lebenszeichen(daten)                     # zuerst: ohne Lebenszeichen geht das Hilfsprogramm den Rückweg, „installiert“ wäre falsch
            update.installiert_melden(daten)
        except OSError as e:
            protokoll.fehler("Lebenszeichen", e, drosseln=False)


def startfehler_zeigen(text: str = STARTFEHLER) -> None:
    """Zeigt text (Vorgabe STARTFEHLER) als Meldung von Windows (die gebaute App hat keine Konsole). Scheitert auch das, bleibt nur das Protokoll."""
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, TITEL, 0x10)     # MB_ICONERROR
    except Exception:
        pass


def main(argv: list) -> int:
    """Einstieg der gebauten App: Hilfsprogramm des Selbst-Updates (--tauschen …) oder die App. Scheitert der Start, sieht die Person eine feste
    Meldung (außer das App-Fenster zeigte sie schon); der Traceback geht nur ins Protokoll, Rückgabe dann 1. -> Rückgabe für sys.exit."""
    if argv[:1] == [TAUSCHEN]:                              # Hilfsprogramm des Selbst-Updates (läuft aus <App>.neu)
        argumente = tausch_argumente(argv)
        return tauschen(**argumente) if argumente else 2
    try:
        return lauf(datenordner())
    except Exception as e:                                  # nicht weiterwerfen: die exe ohne Konsole zeigte sonst einen zweiten Dialog mit internen Pfaden
        if not getattr(e, "gezeigt", False):
            startfehler_zeigen()
        if sys.stderr is not None:                          # vor _protokoll (Datenordner nicht beschreibbar) gibt es keins
            print(protokoll.fehler_text(e), file=sys.stderr, flush=True)   # S9: Meldungstext nur mit HO_DEBUG
        return 1


if __name__ == "__main__":
    if os.name != "nt":                                     # sonst bräche die Sperre ohne msvcrt mit einem Traceback ab
        sys.exit(NUR_WINDOWS)
    sys.exit(main(sys.argv[1:]))
