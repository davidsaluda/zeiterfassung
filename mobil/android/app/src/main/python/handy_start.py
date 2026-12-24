# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Start der Zeiterfassung in der Handy-App (Android). Die Hülle ruft starten() auf und zeigt danach
http://127.0.0.1:<Port>/ in ihrem WebView.

Der Cloud-Ordner: Die Person wählt ihn über die Ordnerauswahl des Geräts. Die Hülle (Wolke.java) überträgt zwischen diesem Ordner und dem
Übergabe-Ordner im App-Speicher; HuellenZiel stößt das vor jedem Lesen und nach jedem Schreiben an. Die Python-App selbst öffnet keine Verbindung."""
import errno
import os
import threading

_zustand = {}
VOR_ERINNERUNG_FRIST = 8.0                                 # Sekunden für den Sync vor der Erinnerung; mit dem Start von Python unter 10 s (Frist des Alarms)
_start_sperre = threading.Lock()                           # zwei Fenster kurz hintereinander (Neustart der Activity) dürfen nicht zwei Dienste starten
# Fester Port, damit der WebView bei jedem Start denselben Ursprung sieht: Sein Speicher (letzte Sicherung von Hand, Darstellung) gilt je Ursprung
# und war mit einem freien Port nach jedem Neustart leer (Abnahme 30.11.2026). Nur 127.0.0.1, ohne Zugangs-Cookie antwortet der Dienst nicht.
HANDY_ANSCHLUSS = 8795
UPDATE_ABGEBROCHEN = 3                                     # PackageInstaller.STATUS_FAILURE_ABORTED: „Abbrechen“ im Dialog (Android 7–11)
UPDATE_OK = 0                                              # PackageInstaller.STATUS_SUCCESS
ERINNERUNG_MODULE = {"stempel", "gehen_vergessen"}         # eines davon aus (auch per Sync): keine Erinnerung „Gehen vergessen?“


def starten(daten: str, web: str, wolke: str, art: str, uebertragen=None, plattform: str = "android", zugang: str = "", api: int = 0) -> int:
    """-> Port des Dienstes. wolke: Übergabe-Ordner oder "" (noch kein Cloud-Ordner gewählt). uebertragen: Aufruf der Hülle, der den Ordner überträgt.
    zugang: Geheimnis, das die Hülle ihrem WebView als Cookie mitgibt; andere Apps auf dem Gerät kommen ohne es nicht an den Dienst.
    api: Android-Stufe des Geräts (Umgebung HO_ANDROID_API; daten.update leitet daraus ab, ob das Update still oder mit Dialog läuft)."""
    os.environ["HO_ANDROID_API"] = str(api)
    with _start_sperre:
        return _starten(daten, web, wolke, art, uebertragen, plattform, zugang)


def _huellen_ziel_klasse(uebertragen):
    """-> Klasse des Cloud-Ziels der Hülle; uebertragen: Aufruf der Hülle, der den Ordner überträgt (oder None)."""
    from daten import sicherung

    class HuellenZiel(sicherung.OrdnerZiel):
        """Cloud-Ziel mit Übertragung: Vor dem Lesen und nach dem Schreiben stößt es die Hülle an, den Ordner zu synchronisieren."""
        def _uebertragen(self, muss: bool):
            """muss: Nach dem Schreiben zählt die Sicherung nur, wenn sie im Ordner der Person angekommen ist. Beim Lesen genügt notfalls der letzte Stand."""
            if uebertragen is not None and not uebertragen.call() and muss:
                raise OSError(errno.EIO, "Ordner nicht erreichbar")

        def namen(self):
            """Namen der Sicherungen, vorher den Ordner holen."""
            self._uebertragen(False)
            return super().namen()

        def sync_namen(self):
            """Namen der Sync-Dateien, vorher den Ordner holen. Muss klappen: sonst gälte ein Sync mit dem alten Stand als gelungen. Der Fehler vergeht
            von selbst, die Automatik fragt nach 1, 5, 15 Minuten wieder."""
            self._uebertragen(True)
            return super().sync_namen()

        def ablegen(self, name, inhalt):
            """Datei ablegen und in den Ordner der Person übertragen (muss klappen)."""
            super().ablegen(name, inhalt)
            self._uebertragen(True)

        def loeschen(self, name):
            """Datei löschen und die Löschung in den Ordner übertragen."""
            super().loeschen(name)
            self._uebertragen(False)
    return HuellenZiel


def geraet_modell() -> str:
    """Gerät grob für die Liste der Geräte beim Synchronisieren: Hersteller und Modell aus android.os.Build (keine Seriennummer), zum Beispiel
    „Google Pixel 8“; nennt das Modell den Hersteller schon, nur das Modell. Ohne Chaquopy (Tests) oder bei einem Fehler leer, der Start geht weiter."""
    try:
        from java import jclass
        build = jclass("android.os.Build")
        hersteller, modell = str(build.MANUFACTURER or "").strip(), str(build.MODEL or "").strip()
    except Exception:                                       # nur eine Anzeige: Sie darf den Start der App nie aufhalten
        return ""
    if modell.lower().startswith(hersteller.lower()):
        return modell
    return f"{hersteller[:1].upper()}{hersteller[1:]} {modell}".strip()


def _starten(daten, web, wolke, art, uebertragen, plattform, zugang) -> int:
    """Startet den Dienst genau einmal: nur auf 127.0.0.1, mit Zugangsgeheimnis, auf HANDY_ANSCHLUSS (belegt: freier Port). Dazu Tagessicherung, der Automatik-Faden (alle 60 s)
    und einmal je Gerät die Automatik für einen schon gewählten Ordner (ziele.ordner_bestand_umstellen).
    Läuft der Dienst schon, kommt nur sein Port zurück."""
    if "port" in _zustand:
        return _zustand["port"]
    os.environ.update(HO_DATEN=daten, HO_PLATTFORM=plattform, HO_WEB=web, HO_GERAET=geraet_modell())
    import server
    HuellenZiel = _huellen_ziel_klasse(uebertragen)

    def ziel():
        """Das Cloud-Ziel, oder None, solange kein Ordner gewählt ist."""
        return HuellenZiel(_zustand["wolke"], _zustand["art"]) if _zustand.get("wolke") else None

    _zustand.update(wolke=wolke, art=art)
    httpd, db = _dienst_erstellen(server, daten, zugang)
    try:
        httpd.RequestHandlerClass._ziel = lambda self: ziel()
        from routen.ziele import ordner_bestand_umstellen
        ordner_bestand_umstellen(daten, wolke)
        server.tagessicherung(db, daten)
        _update_melden(daten)
    except BaseException:                                   # Port freigeben: „Erneut versuchen“ bindet sonst neben dem toten Dienst einen anderen Port (anderer Ursprung)
        httpd.server_close()
        raise
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    threading.Thread(target=server._lokale_automatik, args=(db, daten, threading.Event(), 60.0, ziel), daemon=True).start()
    _zustand.update(port=httpd.server_address[1], geraet=db.geraet, zugang=zugang, db=db, daten=daten)
    return _zustand["port"]


def _update_melden(daten: str) -> None:
    """Läuft hier die Version aus update_bereit, war das Selbst-Update erfolgreich: daten.update.installiert_melden räumt den Ordner update/ auf und merkt
    die Version für den einmaligen Hinweis „Neue Version installiert“ (E4 a; am Desktop macht das der Tausch). Kein Fehler dabei hält den Start an."""
    from daten import update
    try:
        update.installiert_melden(daten)
    except Exception as e:                                  # die Buchführung des Updates darf den Start der Zeiterfassung nie aufhalten
        print("Update melden:", type(e).__name__, flush=True)


def _dienst_erstellen(server, daten: str, zugang: str):
    """Erstellt den Dienst auf 127.0.0.1, zuerst auf HANDY_ANSCHLUSS; ist der belegt (etwa durch eine andere App), auf einem freien Port
    (server.erstellen öffnet die Datenbank dabei nur einmal). -> (httpd, db) wie server.erstellen."""
    # ausweichen positionell, wie am Desktop: Attrappen von server.erstellen in den Tests nehmen nur *a
    return server.erstellen(daten, HANDY_ANSCHLUSS, "127.0.0.1", "127.0.0.1:{port},localhost:{port}", zugang, True)


def ziel_setzen(wolke: str, art: str, erstwahl: bool = False) -> None:
    """Nach der Ordnerwahl: ab jetzt ist das Ziel eingerichtet (mit "" wieder entfernt). Eine neue Wahl schaltet „Automatisch synchronisieren“
    ein wie ordner_einrichten am Desktop (bewusst ausgeschaltet bleibt aus). Vorher gilt der Ordner im Prozess, nicht geraet.json: Der Übergabe-Pfad
    ist bei jeder Wahl derselbe, und der Aufruf beim Start (MainActivity) ist keine neue Wahl. ziel_ordner bleibt leer, das Ziel ist die Hülle.
    erstwahl: Die Hülle meldet eine erste Wahl, die Python noch nicht bekommen hat (Merker ORDNER_NEU übersteht ein Prozess-Ende während der
    Auswahl; starten hatte den Ordner dann schon, ein Wechsel im Prozess ist nicht zu sehen)."""
    vorher = "" if erstwahl else _zustand.get("wolke") or ""
    _zustand.update(wolke=wolke, art=art)
    if "daten" not in _zustand:                             # vor dem Start: starten übernimmt den Ordner, ohne Wahl
        return
    from daten import sicherung
    from routen.ziele import ordner_einrichten
    try:
        g = sicherung.geraet_lesen(_zustand["daten"])
        if ordner_einrichten({**g, "ziel_ordner": vorher}, wolke).get("abgleich_auto"):
            sicherung.geraet_aendern(_zustand["daten"], abgleich_auto=True)
    except OSError as e:                                    # die Ordnerwahl gilt trotzdem; die Automatik bleibt dann von Hand einzuschalten
        print("Automatik nach Ordnerwahl:", type(e).__name__, flush=True)


def zugang() -> str:
    """Das Geheimnis des laufenden Dienstes (die Hülle fragt es ab, wenn sie neu entsteht, der Dienst aber schon läuft)."""
    return _zustand.get("zugang", "")


def geraet() -> str:
    """Die Kennung dieses Geräts ("" vor dem Start)."""
    return _zustand.get("geraet", "")


def uhr_laeuft():
    """Läuft die Stempeluhr laut Datenbank des Dienstes (nach einem Sync auch mit „Gehen“ von einem anderen Gerät)? None vor dem Start des Dienstes.
    Die Hülle fragt das, bevor sie die Erinnerung „Gehen vergessen?“ zeigt; mit abgeschaltetem Modul (_erinnern) False."""
    db = _zustand.get("db")
    return None if db is None else _erinnern(db)


def _erinnern(db) -> bool:
    """Uhr läuft laut db und die Module aus ERINNERUNG_MODULE sind an. Ein per Sync abgeschaltetes Modul hat die Seite womöglich noch nicht
    gesehen (App geschlossen), ihr Alarm ist dann noch geplant."""
    from datetime import date
    from daten import konfig
    return db.stempel_lesen() is not None and not ERINNERUNG_MODULE & set(konfig.fuer(date.today())["module_aus"])


def _einmal_synchronisieren(db, daten: str, ziel) -> None:
    """Ein Durchgang des Synchronisierens wie die Automatik (server._lokale_automatik), aber sofort: Cloud-Ordner, eigener Server, GitHub.
    Jedes Ziel nur, wenn es ohne Eingabe geht (sync.automatik_schritt: Automatik an, Passwort gemerkt). Fehler stehen danach im Stand."""
    from datetime import datetime
    from daten import rueckgaengig, sicherung, sync
    from routen.ziele import github_ziel, netz_ziel
    if rueckgaengig.offen(db):                               # wie die Automatik: kein Stand hinaus, den die Person gleich zurücknimmt
        return
    jetzt, nie = datetime.now(), (-1, None)
    ziele = [ziel, netz_ziel(daten)] + ([github_ziel(daten, pruefen=True)] if sicherung.geraet_lesen(daten)["abgleich_auto"] else [])
    for z in ziele:
        if z is not None:
            sync.automatik_schritt(db, daten, z, jetzt, nie)


def vor_erinnerung(daten: str, web: str, wolke: str, art: str, uebertragen=None, frist: float = VOR_ERINNERUNG_FRIST):
    """Kalter Prozess (nur der Alarm der Erinnerung hat die App geweckt): einmal synchronisieren, dann den Stand der Uhr lesen.
    web, wolke, art, uebertragen: wie bei starten. -> True/False (Uhr läuft laut Datenbank), None (Frist überschritten oder Datenbank nicht lesbar: die Hülle erinnert wie bisher).
    Läuft der Dienst schon, zählt nur sein Stand (seine Automatik synchronisiert). Der Faden hält die Startsperre bis zum Ende: Öffnet die Person
    die App währenddessen, wartet der Start und liest danach dieselbe Datenbank frisch (nie zwei Dienste an einer Datei)."""
    if "db" in _zustand:
        return uhr_laeuft()
    ergebnis = {}

    def lauf():
        """Synchronisiert unter der Startsperre und merkt den Stand der Uhr."""
        with _start_sperre:
            if "db" in _zustand:
                ergebnis["laeuft"] = uhr_laeuft()
                return
            os.environ.update(HO_DATEN=daten, HO_PLATTFORM="android", HO_WEB=web, HO_GERAET=geraet_modell())   # server liest sie beim Import, auch für den späteren Dienst
            import server
            _, db = server.handler_erstellen(daten)
            _zustand.setdefault("geraet", db.geraet)          # die Übertragung der Hülle fragt danach (starten setzt es wieder)
            try:
                _einmal_synchronisieren(db, daten, _huellen_ziel_klasse(uebertragen)(wolke, art) if wolke else None)
            except Exception as e:                           # ein kaputtes Ziel darf die Erinnerung nicht verhindern
                print("Erinnerung, Sync:", type(e).__name__, flush=True)
            ergebnis["laeuft"] = _erinnern(db)
    faden = threading.Thread(target=lauf, daemon=True)
    faden.start()
    faden.join(frist)
    return ergebnis.get("laeuft")


def update_pfad(beim_start: bool = False) -> str:
    """-> Pfad der geladenen und geprüften APK (daten.update.bereit), sonst "" (auch vor dem Start des Dienstes). Die Hülle nimmt den Pfad nur von hier,
    nie aus der Seite. beim_start: "" auch dann, wenn die Person genau diese Version im Dialog abgebrochen hat (update_abgelehnt, Android 7–11);
    „Jetzt installieren“ fragt trotzdem."""
    daten = _zustand.get("daten")
    if not daten:
        return ""
    from daten import sicherung, update
    pfad = update.paket_pfad(daten)
    g = sicherung.geraet_lesen(daten)
    # update_bereit kann zwischen beiden Lesungen geleert worden sein (Laden im Hintergrund): dann gilt keine Ablehnung, aber beim Start auch kein Paket
    if not pfad or (beim_start and (not g.get("update_bereit") or g.get("update_abgelehnt") == g["update_bereit"].get("version"))):
        return ""
    return pfad


def update_signatur(sha256hex):
    """-> [version, datei, signatur, gueltig_bis ("" ohne)] des bereiten Pakets, wenn seine Ed25519-Signatur über sha256hex gilt (daten.update.signiert), sonst None
    (auch vor dem Start des Dienstes). sha256hex rechnet die Hülle über genau die Bytes, die sie an Android übergibt."""
    daten = _zustand.get("daten")
    if not daten:
        return None
    from daten import update
    return update.signiert(daten, sha256hex)


def update_ergebnis(daten: str, status: int) -> None:
    """Merkt das Ergebnis der Installation (Status des PackageInstallers oder der Hülle) nach festen Regeln: Erfolg nichts; Abbruch im Dialog den Text
    „abgebrochen“ und die Version (beim Start nicht erneut fragen, das Paket bleibt für „Jetzt installieren“); alles andere wie
    daten.update.scheitern mit „android“ (Paket weg, morgen neu laden). Nur feste Texte aus daten.update.FEHLER.
    daten: Datenordner (die Hülle nennt ihn, weil das Ergebnis auch in einem Prozess ohne Dienst ankommen kann)."""
    if status == UPDATE_OK:
        return
    from daten import sicherung, update
    if status == UPDATE_ABGEBROCHEN:
        version = (sicherung.geraet_lesen(daten).get("update_bereit") or {}).get("version", "")
        sicherung.geraet_aendern(daten, update_fehler=update.FEHLER["abgebrochen"], update_abgelehnt=version)
    else:      # Paket weg: sonst prüfte die Hülle es bei jedem Start neu und lehnte wieder ab
        update.scheitern(daten, "android")


def selbsttest() -> str:
    """Rechnet den festen Prüfdatensatz auf diesem Gerät nach (Wegwerf-Datenbank, die echten Daten bleiben unberührt) und prüft die Verschlüsselung.
    Text aus der gemeinsamen Quelle pruefdaten.geraet_selbsttest, gleich in allen Fassungen."""
    import pruefdaten
    return pruefdaten.geraet_selbsttest()
