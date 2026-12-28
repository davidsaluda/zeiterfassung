# Zeiterfassung

Kleine, private Zeiterfassung für Büro und Homeoffice: Stempeluhr, Gleitzeit, Urlaub, Homeoffice-Quote und Exporte. Dieselbe App läuft unter Windows, auf Android, als Web-App im Browser (auch iPhone und iPad) und als eigener Server mit Docker. Ohne Benutzerkonto, ohne Cloud-Dienst, ohne Werbung.

> **Source Available:** Die Zeiterfassung steht unter der [PolyForm Noncommercial License 1.0.0](LICENSE): Nutzung, Änderung und Weitergabe nur für nicht-gewerbliche Zwecke.
>
> - Web-App: https://davidsaluda.github.io/zeiterfassung-app/
> - Fertige Apps (Windows, Android, Server mit Docker): [Releases](https://github.com/davidsaluda/zeiterfassung-app/releases/latest)
> - Anleitung Schritt für Schritt: [Wiki](https://github.com/davidsaluda/zeiterfassung-app/wiki)
> - Fehler und Wünsche: als [Issue](https://github.com/davidsaluda/zeiterfassung-app/issues) melden
> - Verbesserungen gern als Pull Request.

## Anleitung zur Weitergabe

Kleine, selbst gehostete Zeiterfassung für Büro und Homeoffice: Stempeluhr, Monats- und Jahresauswertung, Homeoffice-Grenze (einstellbar, auch ohne Grenze, kein oder nur Homeoffice), Urlaub, Gleittage, Krankmeldungen, Homeoffice-Übersicht und Export (PDF, Excel, CSV, Kalender als ICS; Word beim Monatsnachweis).
Die App hat keine Anmeldung und keine Cloud (einzige Ausnahme, nur wenn man sie selbst einrichtet: das Synchronisieren über ein eigenes GitHub-Repo). Welche Verbindungen sie sonst öffnet, steht unter „Regeln und Grenzen“. Sie gehört in ein privates Netz hinter einen Reverse-Proxy mit HTTPS oder läuft nur lokal. Jede Person betreibt ihre eigene Instanz mit eigener Datenbank.

**Fertige Apps:** Im Ordner [`fertige-apps`](fertige-apps/LIESMICH.md) liegen:

- **Windows:** Unterordner `windows`, Datei `Zeiterfassung-Windows.zip`.
  - Entpacke sie in einen neuen eigenen Ordner auf dem Rechner (nicht auf einen USB-Stick). Starte dann `Zeiterfassung\Zeiterfassung.exe`.
  - Ein Update von Hand geht genauso. Lösche danach den alten Ordner. Die Daten bleiben. Sonst aktualisiert sich die App selbst (siehe „Update“).
  - Öffnet sich statt des App-Fensters der Browser, hat Windows die Zip als „aus dem Internet“ markiert. Die App entfernt diese Markierung selbst.
  - Notweg für ältere Fassungen und falls es nicht klappt: Rechtsklick auf die Zip → Eigenschaften → Zulassen, dann neu entpacken.
- **Android:** Unterordner `android`, signierte APK.

Beide haben eine Prüfsumme. In jedem Unterordner steht die Anleitung als `README.md`. Alles Schritt für Schritt steht im [Wiki](https://github.com/davidsaluda/zeiterfassung-app/wiki), auch für iPhone und iPad (Unterordner `iphone`). Für iPhone und iPad gibt es keine App aus dem App Store, aber die Web-App ohne Server (Abschnitt unten).

## Web-App ohne Server (iPhone, iPad)
Dieselbe App läuft auch ganz im Browser des Geräts, ohne Server und ohne Konto. Python läuft dabei als WebAssembly, die Daten bleiben im Gerät. Beim ersten Start lädt die Seite rund 9 MB.
Der Ordner `docs/` enthält die fertige Web-App.
- Gibt es ihn nicht, baust du ihn mit `python werkzeuge/bauen/web_bauen.py`.
- Der Bau braucht das Archiv des Pyodide-Kerns mit SQLite 3.55.0 in `build/`. Baue es selbst mit `werkzeuge/bauen/pyodide_sqlite_bauen.sh`. Mehr dazu: [`mobil/web/README.md`](mobil/web/README.md).
- Mit GitHub Pages (Settings → Pages, Branch `main`, Ordner `/docs`) bekommt die App die Adresse `https://<Konto>.github.io/<Repo>/`.
- Wichtig: Alle GitHub-Pages-Seiten eines Kontos teilen sich im Browser einen Speicher (`<Konto>.github.io`). Eine andere Seite desselben Kontos könnte deine Zeiten und Zugangsdaten lesen. Betreibe auf diesem Konto keine weitere Pages-Seite, oder gib der App eine eigene Domain oder ein eigenes Konto.
- Am iPhone öffnest du sie in Safari und wählst „Zum Home-Bildschirm“.
- Die Web-App braucht Safari ab 17.2 oder Chrome ab 125. Die Android-App braucht Android System WebView ab 125. Ein älterer Browser zeigt einen Hinweis statt einer leeren Seite.
Soll der Quelltext privat bleiben: `python werkzeuge/bauen/weitergabe_bauen.py --app <Ordner>` baut ein zweites, öffentliches Repo nur mit der fertigen Web-App (`docs/`) und einer Anleitung für Nutzer (`mobil/web/APP-REPO.md`). Die Zeiten liegen nie dort: Sie bleiben im Gerät, das Synchronisieren läuft verschlüsselt über ein eigenes privates Repo (Abschnitt „GitHub als Speicherort“).
**Nur ein Pages-Projekt je Konto (Entscheidung des Entwicklers 09.12.2026):** Auf dem Konto der Web-App läuft kein weiteres Pages-Projekt, auch keine Vorschau, keine Demo und kein Fork mit Pages. Grund: Alle Pages-Seiten eines Kontos laufen unter derselben Adresse `<Konto>.github.io` (gleicher Ursprung) und teilen sich den Speicher im Browser (IndexedDB). Dort liegen Datenbank, Sync-Schlüssel und GitHub-Token.
Die Daten liegen nur im Gerät. Lege deshalb regelmäßig eine verschlüsselte Sicherung in Dateien oder iCloud Drive ab.
Hat ein Gerät vom Home-Bildschirm aus kein Teilen-Menü für Dateien, tippst du auf einen Export oder eine Sicherung. Dann zeigt die App die Meldung „Dieses Gerät kann aus dieser Ansicht keine Dateien weitergeben. Speichern geht hier deshalb nicht.“ Beim Server (Docker) und in der freigegebenen Windows-Oberfläche steht dahinter: „Öffne die Zeiterfassung dazu im Browser.“ In der Web-App ohne Server steht nichts dahinter, denn dort ist der Speicher vom Browser getrennt.
Bauen, Grenzen und Einrichtung: [`mobil/web/README.md`](mobil/web/README.md).

## Installation
1. Ordner `app/` und `compose.yaml` auf einen Rechner mit Docker legen. In `compose.yaml` bei Bedarf den Datenpfad anpassen. Empfohlen ohne Root: in einer `.env` neben `compose.yaml` `PUID=<uid>` und `PGID=<gid>` eintragen (Nummern mit `id <benutzer>`), `data` mit `sudo chown -R <uid>:<gid> data` dem Benutzer geben und in `compose.yaml` die Zeile `user:` einschalten. Ohne diese Zeile läuft die einfache Vorlage als root.
2. `docker compose up -d`. Die App lauscht auf `127.0.0.1:8099`. Die Datenbank liegt in `data/zeiterfassung.db`, nächtliche Sicherungen in `data/sicherung`. Das Docker-Log ist in `compose.yaml` begrenzt (`logging`: drei Dateien zu je 10 MB).
3. Öffnen:
   - Am selben Rechner: `http://127.0.0.1:8099`.
   - Für andere Geräte im eigenen Netz: Setze einen Reverse-Proxy mit HTTPS davor. Die App selbst ist von außen nicht erreichbar.
   - Gibt der Proxy seinen Namen an die App weiter, gehört er in `compose.yaml` unter `environment`, zum Beispiel `- HO_HOSTS=zeit.example,127.0.0.1:8099,localhost:8099,127.0.0.1:8000`. Die IP- und localhost-Angaben brauchen der Aufruf am Rechner und die Gesundheitsprüfung. Sonst meldet die App „Unbekannte Adresse“.
   - Die offene Seite hält bis zu 25 Sekunden eine Anfrage offen (Sofort-Sync). Die Wartezeit des Proxys beim Lesen muss darüber liegen. Sonst fällt die Seite auf den Takt von 90 Sekunden zurück.
   - Netzangaben, die nur dein Rechner kennt (eigener DNS, Name des Proxys), legst du lieber in eine `.env` neben `compose.yaml`. Verweise in der Compose mit `${NAME}` darauf. Die `.env` gehört nie ins Git (sie steht in der mitgelieferten `.gitignore`).
   - Wichtig beim Update von einer älteren Version: Ältere Versionen nahmen ohne `HO_HOSTS` jeden Namen an. Die neue antwortet ohne `HO_HOSTS` nur noch unter IP-Adressen und `localhost`. Unter einem Namen kommt „Unbekannte Adresse. Bitte den Namen dieser Seite in HO_HOSTS eintragen und die App neu starten.“ Wer die App unter einem Namen betreibt, trägt `HO_HOSTS` deshalb vor dem Update ein.
4. Prüfen: `http://127.0.0.1:8099/health` antwortet mit `{"ok": true, "version": "…"}` und zwei Zahlen: `alter_nachtsicherung_stunden` (ganze Stunden seit der jüngsten Nachtsicherung) und `platz_frei_prozent` (freier Platz auf dem Laufwerk der Daten). Daran erkennst du, ob die Sicherung läuft und der Platz reicht. Personen ohne eingetragene Tage zählen beim Alter der Nachtsicherung nicht mit. Hilfe zur Bedienung steht in der App unter *Hilfe*.
5. Mehr ist nicht nötig: Datenbank (SQLite), PDF- und Excel-Export sind eingebaut. Die App braucht keinen weiteren Container, keine Zusatzpakete und kein Internet.

### Ohne Docker
Die App läuft mit jedem Python ab 3.12 und braucht keine Pakete. Im Projektordner:

- Linux, macOS: `HO_DATEN=./data PORT=8099 HOST=127.0.0.1 python app/server.py`
- Windows (PowerShell): `$env:HO_DATEN="data"; $env:PORT="8099"; $env:HOST="127.0.0.1"; python app\server.py`

Danach wie oben `http://127.0.0.1:8099` öffnen. Beenden mit Strg+C. Ohne `HO_HOSTS` antwortet die App nur unter IP-Adressen und `localhost`
(Schutz vor fremden Webseiten, die per DNS auf den eigenen Rechner zeigen). Wer sie unter einem Namen öffnet, etwa über einen Reverse-Proxy, setzt
`HO_HOSTS` auf alle Adressen, unter denen sie erreichbar ist, mit Komma getrennt, zum Beispiel `HO_HOSTS=zeit.example,127.0.0.1:8099,localhost:8099`. Dann gilt nur diese Liste. Beim Update von einer älteren Version: erst `HO_HOSTS` setzen, dann die neue Version starten.

## Voreinstellungen (bitte prüfen)
- **Arbeitszeit:** Ohne Eintrag gelten 40 Wochenstunden, Montag bis Freitag. Abweichungen (Teilzeit, Elternzeit, Elternteilzeit) unter *Einstellungen → Arbeitszeit und Regeln* (Arbeitszeit-Abschnitte) anlegen.
- **Bereiche:** Die App hat acht Bereiche mit Reitern (Live-Stand, Zeit, Homeoffice, Abwesenheit, Auswertung, Daten, Einstellungen, Hilfe). Die Zahl am Symbol des Live-Stands zeigt offene Hinweise aus „Zu tun“ („Später“ und „Nicht mehr zeigen“ stehen je Eintrag unter „Ausblenden“). Beim ersten Start zeigt der Live-Stand nur die Einrichtung, das Angebot der Demo und die Hauptkachel, ohne Zahl am Symbol.
- **Aussehen:** Du stellst es unter *Einstellungen → Aussehen* ein.
  - Die Farbe folgt ab Werk dem System („Automatisch“). Hell oder Dunkel kannst du wählen. Eine gespeicherte Wahl bleibt.
  - Es gibt 6 Akzentfarben: Blau ab Werk, Grün, Orange, Rot, Violett, Graphit.
  - Den Glaseffekt wählst du dort auch: An ab Werk, Aus spart Leistung.
  - Den Hintergrund wählst du dort auch: Aurora ab Werk, Verlauf, Uni. Glaseffekt und Hintergrund gelten nur auf dem Gerät.
  - Die Darstellung (Web oder Handy) folgt der Fensterbreite. Dort steht auch das Zeitformat.
  - Nach Speichern, Leeren, Planen, Kommen, Gehen und Beginn korrigieren zeigt eine Leiste 15 Sekunden „Rückgängig“ (auch Strg+Z). Bei Kommen hält es die Uhr wieder an, bei Gehen läuft sie wieder.
  - Geleerte Tage und gelöschte Einträge liegen 30 Tage unter *Daten → Sicherung* in der Kachel „Gelöschte Tage (Papierkorb)“. Der Hinweis „Rückgängig“ verweist dorthin. Du kannst sie dort wiederherstellen (nur auf diesem Gerät).
  - Unter *Daten → Sicherung* prüft „Daten prüfen“ deine Einträge. „App prüfen“ prüft die Rechenregeln mit ausgedachten Tagen.
- **Module:** Unter *Einstellungen → Module und Profile* schaltest du ab, was du nicht brauchst.
  - Jede Seite des Menüs ist ein Modul: Monat, Woche, HO-Spielraum, Jahresübersicht, Urlaub, Krankmeldungen, Homeoffice-Übersicht, Export & Auswertung, Sicherung, Synchronisieren, Hilfe.
  - Weitere Module: Urlaubsplanung (Abschnitt der Seite Urlaub), Gleittage, Familientage, Angesparter Urlaub, Freizeitkonto, Sonderurlaub, Kind krank, Dienstbefreiung, Stempeluhr, Gehen vergessen?, Gleitzeit-Konto, einzelne Export-Formate, GitHub und Geräte koppeln.
  - Nur „Live-Stand“, „Tag“ und „Einstellungen“ bleiben immer.
  - Abgeschaltetes zeigt die App nirgends mehr. Gerechnet wird unverändert, vorhandene Einträge bleiben.
  - Die Seite ordnet die Module in eingeklappte Gruppen mit Zähler (z. B. „Abwesenheit: 6 von 9 an“). Die Export-Formate bilden eine Gruppe.
  - Oben setzt eine Voreinstellung (Einfach, Üblich, Alles) nur die Schalter (`module_aus`). Gezählte Daten bleiben sichtbar.
  - Ist „Synchronisieren“ aus, gleicht das Gerät nicht mehr ab. Das gilt auch für die Automatik und für den Speicherort.
  - „Synchronisieren“ gilt als einziges Modul nur für das Gerät, an dem du es schaltest. Es meldet sich mit einem letzten Synchronisieren ab.
  - Die anderen Geräte zählen mit („Geräte beim Synchronisieren“ auf der Seite „Synchronisieren“) und gleichen weiter ab, solange es mindestens zwei sind. Ein Gerät, das allein übrig ist, schaltet das Synchronisieren von selbst ab.
  - Das Profil „Büro + Homeoffice“ und die Werkseinstellungen schalten wieder alles ein außer dem Monatsnachweis.
  - Mitgelieferte Profile:
    - „Nur Zeiterfassung“: ohne Homeoffice-Grenze. Monatsnachweis, HO-Spielraum, Familientage und Angesparter Urlaub sind aus. Fasching zählt nicht, 24.12. und 31.12. sind nicht frei.
    - „Mit Homeoffice-Grenze“: Monatsnachweis, Familientage und Angesparter Urlaub sind aus. Fasching zählt nicht, 24.12. und 31.12. sind nicht frei.
    - „Büro + Homeoffice“: Voreinstellung, Bayern, alle Module an außer Monatsnachweis.
    - „Nur Büro“: 40,5 Stunden, 28 Urlaubstage, kein Homeoffice, mit Monatsnachweis, ohne Gleittage, Freizeitkonto und weitere Module.
    - „Nur Homeoffice“: nur Homeoffice. Monatsnachweis, HO-Spielraum, Gleittage, Familientage und Freizeitkonto sind aus.
  - Den Monatsnachweis schaltest du unter *Einstellungen → Module und Profile* ein.
  - Familientage gelten vor allem für Beamte (zum Beispiel in Bayern).
  - Angesparter Urlaub gilt nur für Beamte (Dienstverhältnis „Beamte Bayern“ oder „Eigene Frist“ mit Ansparen). Für Angestellte gilt die gesetzliche Regel ohne Ansparen. Ein Profil setzt auch die Module.
  - Regeln dazu: „Urlaubstage pro Jahr“ (gilt für Jahre ohne eigenen Wert, auch mit eigenen freien Tagen oder Übertrag von Hand) und „15.8. (Mariä Himmelfahrt) ist Feiertag“ (nur Bayern).
- **Fehlerprotokoll:** *Einstellungen → Über die App* zeigt die letzten 50 unerwarteten Fehler dieses Geräts. Sie bleiben auf dem Gerät; Zeiten, Daten, Pfade und Adressen fallen vorher weg.
- **Papierkorb:** Gelöschtes bleibt 30 Tage im Papierkorb, bei jedem Eintrag steht „wird am … entfernt“. Mit „Endgültig löschen“ (Rückfrage, nicht rückgängig zu machen) entfernst du einen Eintrag früher; bereits gemachte Sicherungsdateien behalten ihn. Nach der Nachtsicherung verdichtet die App die Datenbank, wenn viel Platz frei ist.
- **Update:** Die Windows- und die Android-App fragen bei GitHub nach der neuesten Release-Nummer.
  - Takt: alle 30 Tage (nach einer Fehlantwort am nächsten Tag erneut), mit „Updates automatisch installieren“ täglich.
  - Ist eine neuere Version da, laden sie die Datei ihrer Fassung still im Hintergrund (nur von GitHub, höchstens 64 MB).
  - Sie prüfen Größe, Prüfsumme und die Signatur des Entwicklers. Installiert wird beim nächsten Start. Danach steht einmal „Neue Version installiert“.
  - Android braucht dafür einmal die Erlaubnis „Unbekannte Apps installieren“ für die Zeiterfassung. Ab Android 12 läuft das Update danach ohne Rückfrage. Android 7 bis 11 fragt bei jedem Update.
  - Abschalten kannst du beides unter *Einstellungen → Über die App → Neue Version*. Ab Werk ist es an (Route `PUT /api/update`, auf dem Server nur für Admins).
  - „Jetzt auf Update prüfen“ fragt sofort nach, auch bei ausgeschalteter Prüfung, höchstens einmal je Minute. Es meldet „Aktuell“ oder „Version X verfügbar“. „Jetzt installieren“ installiert ein geladenes Paket sofort.
  - Die Web-App prüft dort bei ihrem eigenen Server. Die Daten bleiben.
  - Startet die neue Windows-Version nicht oder ist der Ordner der App nicht beschreibbar, bleibt die alte (mit Hinweis).
  - Wo die App nicht selbst installiert, öffnet „Jetzt aktualisieren“ in „Zu tun“ die Datei im Browser.
  - Der Server (Docker, nur für Admins) fragt nur und zeigt den Link. Er lädt und installiert nichts. Aktualisiere ihn wie im Wiki unter „Server (Docker)“, Abschnitt „Neue Version installieren“.
  - Fassungen bis 20261206.2055 haben den Updater noch nicht. Das erste Update darauf machst du einmal von Hand.
  - Auch ein anderes Gerät mit neuerer Version löst den Hinweis aus.
- **Regeln:** Du stellst sie unter *Einstellungen → Arbeitszeit und Regeln* ein.
  - Einstellbar sind: Bundesland, 24.12./31.12., Faschingsdienstag, Homeoffice, HO-Grenze, Gleittage, Höchstzahl der Familientage.
  - Voreinstellung: Bayern, mit Grenze 80 %, 20 Gleittage.
  - Urlaub und Sondertage springen nicht von selbst ins Folgejahr. Das Folgejahr erreichst du mit ›; ab 1.11. reicht auch die Jahr-Leiste der Einstellungen bis dorthin.
  - Bei „Kind krank“ zeigt das Feld nach Wahl der Vorgabe sofort deren Tage.
  - Dienstbefreiung gibt es als ganzen Tag (wie Sonderurlaub) oder stundenweise (z. B. „Feuerwehreinsatz 2:00 Std.“). Die Stunden zählen im Ist und in der Gleitzeit, nicht in der Quote.
  - Den Live-Stand passt du mit „Kacheln anpassen“ an.
  - Die Kachel „Regeln“ hat fünf eingeklappte Gruppen mit Kurzwerten in der Kopfzeile: Arbeitszeit, Homeoffice, Urlaub und Gleittage, Kappung der Gleitzeit, Pause und Kappzeit. Dazu kommt die Gruppe „Hinweise“ für die Schwellen von „Zu tun“.
  - „Regeln speichern“ steht in einer angehefteten Leiste und erscheint erst bei einer Änderung.
  - Vor einer rückwirkenden Änderung oder einem Datum in der Vergangenheit zeigt eine Rückfrage, wie viele Tage und wie viel Gleitzeit sich ändern. Das ist eine rein lesende Vorschau mit derselben Rechnung wie beim Speichern. Es ändern sich keine Daten.
  - Die Stempeluhr endet ab Werk spätestens um 23:59 am Tag des Beginns. Über Mitternacht erlaubst du sie mit „Stempeluhr über Mitternacht erlauben“.
  - Das Zeitformat wählst du als 7:30 oder 7,50.
  - Das Dienstverhältnis ist „Angestellte und andere“ (ab Werk), „Beamte Bayern“ oder „Eigene Frist“ für andere Beamte. Es bestimmt die Frist für den Resturlaub und die Kappung der Gleitzeit.
  - Davon getrennt wählst du die Vorgabe für „Kind krank“: gesetzlich versichert (15 Tage in 2024 bis 2026, sonst 10), Beamte in Bayern (12 bzw. 8) oder eine eigene Zahl.
  - Zusatzurlaub: keiner, Schwerbehinderung nach § 208 SGB IX oder eine eigene Zahl von 0 bis 30 Tagen. Er erhöht den Jahresanspruch. Jeder Bruchteil wird zugunsten der Person aufgerundet. Bei Beamten Bayern verfällt ein Zusatz-Rest am 30.06.
  - „Homeoffice“ hat vier Stufen:
    - mit Grenze (Quote, Warnung, HO-Spielraum),
    - ohne Grenze (Quote nur zur Info),
    - kein Homeoffice (nur ein Zeitfeld Büro),
    - nur Homeoffice (nur ein Zeitfeld HO).
  - „Hinweis ab Plus“ und „Hinweis ab Minus“ (ab Werk je 40 Stunden) legen fest, ab wann „Zu tun“ auf das Gleitzeit-Konto hinweist. 0 heißt: kein Hinweis in dieser Richtung.
  - Wer in einer älteren Version Minus 0 („wie Plus“) eingestellt hatte, bekommt beim Update den Wert von Plus.
- **Familientage:** in der Voreinstellung **aus**. Wer sie nutzt, schaltet sie je Jahr unter *Urlaub → Erweitert* ein. Dann gelten höchstens 10 pro Jahr (Höchstzahl unter Regeln änderbar).
- **Gleitzeit-Konto:** unter *Einstellungen → Person und Startwerte* den aktuellen Stand und das Datum einmal eintragen. Die Woche zählt Soll und Saldo wie das Gleitzeit-Konto erst ab seinem Beginn (Startwerte, sonst erster Eintrag, spätestens heute); Tage davor zählen nicht. Ebenso zählen Monat, Jahr und die Monatsexporte. Tage davor haben kein Soll; die Seite Tag zeigt dort „Vor dem Erfassungsbeginn“. Liegt ein ganzes Jahr vor dem Beginn, zeigen die Seiten Jahr, Urlaub, Sondertage, Krank und Steuer nur „Vor dem Erfassungsbeginn“ mit dem Datum statt Zahlen und Konten. Liegt ein ganzer Monat oder eine ganze Woche davor, steht der Satz dort über den Tagen; die Tage kannst du nachtragen.
- **Kappung der Gleitzeit:** unter *Einstellungen → Arbeitszeit und Regeln → Kappung der Gleitzeit* an, aus oder nach Dienstverhältnis (ab Werk an bei „Beamte Bayern“), Stichtag (ab Werk 30.09.) und Grenze (ab Werk 50 Stunden). Mit Ablauf des Stichtags verfällt das Plus über der Grenze; eine genehmigte Übernahme trägst du je Jahr darunter ein. Zum ersten Mal 2027, nicht rückwirkend.
- **Urlaub:** Jahresanspruch und Übertrag je Jahr unter *Urlaub → Erweitert* eintragen. Daneben steht „nach Regel“ oder „von Hand“; „Wieder nach Regel“ nimmt den eigenen Anspruch zurück. **Erholungsurlaub** und **Angesparter Urlaub** sind getrennte Konten. Angesparter Urlaub gibt es nur beim Dienstverhältnis „Beamte Bayern“ oder „Eigene Frist“ mit „Rest nach der Frist ansparen“. Bei *Urlaub planen* (Knopf in der Kachel „Erholungsurlaub“) teilt das Feld „Davon Angesparter Urlaub“ den Antrag auf beide (nur mit dem Modul und einem freien Konto).
- **Urlaub in der Elternzeit:** In einem Elternzeit-Abschnitt (0 Std.) lässt sich kein Urlaub eintragen. Ältere solche Einträge zählen nicht mehr, sie bleiben stehen und zeigen einen Hinweis. Ebenso zählen alte Urlaubstage an Wochenenden, Feiertagen und freien Tagen nirgends. Der Schalter „Urlaub bei Elternzeit kürzen (§ 17 BEEG)“ (*Einstellungen → Arbeitszeit und Regeln*, ab Werk aus) kürzt den Erholungsurlaub je vollem Monat Elternzeit um 1/12, auf ganze Tage aufgerundet.
- **Resturlaub:** Resturlaub aus 2025 und späteren Jahren gilt nur bis zu einer Frist (erste Frist 2026). Urlaub bis dahin verbraucht zuerst diesen Rest. Die Frist richtet sich nach dem Dienstverhältnis (unter *Regeln*).
  - **Angestellte und andere** (ab Werk): Der Rest gilt bis 31.03. Danach verfällt er voraussichtlich, nur wenn der Arbeitgeber vorher darauf hingewiesen hat. Wer ihn behalten darf, setzt unter *Urlaub* je Jahr den Haken „Resturlaub behalten“.
  - **Beamte Bayern:** Der Rest gilt bis 30.06. Danach spart die App ihn automatisch an, wenn das Modul „angespart“ an ist. Angespart wird höchstens die Hälfte des Erholungsurlaubs des Vorjahres und höchstens 15 Tage, nutzbar ab 01.07. Der übrige Rest verfällt. Das Ansparen von Hand im Januar gibt es dafür nicht mehr.
  - **Eigene Frist** (für andere Beamte, Bund und andere Länder): Trage den Tag der Frist selbst ein (ab Werk 31.03., nicht 29.02.). Wähle, ob der Rest danach angespart wird wie bei Beamten Bayern. Sonst verfällt er sicher. Die Kappung der Gleitzeit ist dabei ab Werk aus.
  - „Zu tun“ erinnert sechs Wochen vor der Frist.
- **Pause und Kappzeit:** „Pause“ an der Stempeluhr (auch als Knopf in der Hauptkachel bei laufender Uhr) bucht Gehen, „Weiter“ wieder Kommen; Lücken zählen auf die Pflichtpause an. Zeit außerhalb der Regelarbeitszeit (ab Werk 06:00–20:00) und netto über der Tagesgrenze (ab Werk 10 Stunden, ohne Freigabe) verfällt als Kappzeit; beides unter *Einstellungen → Arbeitszeit und Regeln* einstellbar. Läuft die Stempeluhr nach dem Ende der Regelarbeitszeit und hat sie davor begonnen, fragt die App einmal „Gehen vergessen?“ (wer erst nach dem Ende kommt, wird nicht gefragt); abschaltbar unter *Einstellungen → Arbeitszeit und Regeln*, ganz mit dem Modul „Gehen vergessen?“.
- **Pausen sichtbar:** Auf der Seite Tag zeigt eine Leiste der Regelarbeitszeit (ab Werk 06:00–20:00), welche Zeit Lücke, Pflichtpause oder Kappzeit ist, mit der Aufschlüsselung als Text darunter. Die laufende Stempeluhr nennt, wie lange es bis zur Pflichtpause dauert. Gerechnet wird nicht anders als vorher, nur die Anzeige ist neu.
- **Bedienung:** mit Maus, Finger oder Tastatur (Tab, Enter, Pfeiltasten im Monat; am Rechner auch K, G und P für Kommen, Gehen und Pause, ? oder der Link „Tastenkürzel“ in der Fußzeile zeigt die Kürzel; bei „Heute“ und „Heute eintragen“ steht das Kürzel im Hinweis am Knopf). Die Stempel-Taste macht in einer Pause von heute „Weiter“. Einzelheiten in der App unter *Hilfe*. Die Hilfe zur gerade offenen Seite öffnest du am Handy im Menü mit „Hilfe zu …“, am Rechner mit dem Eintrag „Hilfe“ in der Seitenleiste. Auf einem Server mit Anmeldung steht „Abmelden“ in der Seitenleiste, am Handy im Menü unter „Mehr“. Am Handy sitzt die Stempel-Taste mittig in der unteren Leiste.
- **Live-Stand:** Ab Werk zeigt er von oben nach unten:
  - Die Hauptkachel über die volle Breite. Sie hat den Hauptknopf Kommen bzw. Gehen. Bei nur einem Ort bucht er sofort. Dann öffnet der Textknopf „Stempeluhr“ das Blatt.
  - In der Hauptkachel stehen außerdem die Textknöpfe Pause, Beginn korrigieren und Heute eintragen. Darunter steht der Knopf „Notiz“ für die Notiz von heute.
  - Die Kacheln Heute, Diese Woche (beide mit Fortschrittsbalken) und Gleitzeit.
  - Rote und gelbe Einträge von „Zu tun“ stehen direkt unter der Hauptkachel. Die übrigen stehen als Kachel „Hinweise“ am Platz von „Zu tun“.
  - Die Kacheln Zu tun, Jahreswechsel, Quote Monat und Quote Jahr. Jede Quote-Kachel hat links einen Ring in der Farbe der Ampel, daneben Ampel-Wort, Satz und Zahlen. Die Ampel gibt es nur mit Homeoffice-Grenze. Ring, Hinweis „Gerade über/unter der Grenze“ und Prognose zeigen die Farbe der Ampel (auch auf den Seiten Monat und Jahr). Ist die Grenze nicht mehr zu halten, auch durch eingetragenen Urlaub, bleibt sie rot.
  - Urlaub, Krank und Freizeitkonto als eine Kachel mit drei Spalten.
  - Ändern kannst du das mit „Kacheln anpassen“ unten auf dem Live-Stand oder unter *Einstellungen → Aussehen*.
  - Die Ampel sagt, wie viel Büro-Zeit bis Monatsende oder bis 31.12. noch nötig ist. Eine eigene Warnung zur Jahres-Prognose gibt es auf dem Live-Stand nicht mehr.
  - Zeigt die Ampel eines Zeitraums gelb oder rot, fehlt der Hinweis zur Homeoffice-Quote desselben Zeitraums in „Zu tun“.
  - Bis „Erster Start“ erledigt ist, bleibt der Live-Stand ruhig: Er zeigt nur die Einrichtung, das Angebot der Demo und die Hauptkachel, ohne Zahl am Symbol.
  - Das Freizeitkonto steht als Kachel unter *Abwesend → Sondertage* (geleistet und genommen seit Beginn). Dorthin führt auch die Kachel auf dem Live-Stand.
  - Am Rechner stehen Heute, Woche und Gleitzeit in einer Reihe. Quote Monat steht links neben Quote Jahr.
  - Am Handy stehen Heute und Woche nebeneinander, Gleitzeit und die Quote-Kacheln darunter.
  - „Heute“ oben öffnet die Seite Tag.
  - Die Zahl am Symbol des Live-Stands erscheint nur, wenn „Zu tun“ eingeblendet ist.
- **Notiz zum Tag:** Die Notiz ist ein freier Text zu einem Tag, höchstens 300 Zeichen, zum Beispiel „Schulung in München“, „Dienstreise“ oder „Feuerwehreinsatz 10–12 Uhr“. Für heute schreibst du sie auf dem *Live-Stand* mit dem Knopf „Notiz“ in der Hauptkachel, für jeden anderen Tag im Feld „Notiz“ des Tag-Blatts. Sie steht in den Tageszeilen der Seiten Tag, Woche und Monat, ist über die Suche zu finden und steht in der Monatsübersicht als PDF und in Excel (Spalte „Hinweis“), im Monatsnachweis (Spalte „Anmerkung“) und in der CSV-Datei (Spalte `notiz`). Im Kalender (.ics) steht sie nicht. An Kranktagen steht sie nie im Monatsnachweis, damit deine Gesundheitsdaten geschützt bleiben. Sie wandert mit dem Synchronisieren auf deine anderen Geräte, lässt sich rückgängig machen und ändert nie die Zeiten des Tages.
- **Seite Tag:** Unter *Zeit → Tag* steht jeder Eintrag einzeln: Ort, von–bis, Dauer, eigene Pause, auch Stunden ohne Uhrzeit. Dazu kommen Soll und Ist des Tages.
  - Ein Tipp auf einen Eintrag ändert oder löscht ihn.
  - „+ neuer Eintrag“ öffnet dasselbe Formular wie „Bearbeiten“ mit einem leeren Block. Der Knopf erscheint erst, wenn der Tag Einträge hat oder die Stempeluhr läuft. „Bearbeiten“ gibt es nur am Handy.
  - Ein leerer Tag zeigt „Für diesen Tag eintragen“. Für heute steht dort „Heute eintragen“ und, mit Stempeluhr, „Stempeluhr“.
  - In der Spalte Pause stehen nur eigene Pausen und die Pflichtpause, nicht die Lücken. Die Lücken zählen aber auf die Pflichtpause an.
  - In Woche und Monat steht je Tag eine Zeile. Ein Tipp darauf öffnet die Seite Tag.
  - Im Bearbeiten-Formular stehen die Einträge als Blöcke („+ Block“). Monatsnachweis (mit Beginn und Ende) und Exporte haben je Block eine Zeile.
  - Die Einträge wandern mit dem Synchronisieren auf die anderen Geräte. Bring alle Geräte auf dieselbe Version. Das Format hat sich so entwickelt:
    - seit 25.11.2026 Format 8,
    - seit 01.12.2026 Format 10 (ausgeblendete Befunde von „Daten prüfen“),
    - seit 02.12.2026 Format 11 („Pause ausdrücklich 0“ je Eintrag),
    - seit 09.12.2026 Format 12 (Dienstbefreiung),
    - seit 16.12.2026 Format 13: Auch die laufende Stempeluhr und „Weiter“ nach einer Pause wandern mit. Bei zwei Uhren gilt das frühere Kommen,
    - seit 26.12.2026 Format 14: Der Jahresanspruch darf der Regel folgen. Nur dann trägt die Datei Format 14, und ältere Geräte warten bis zu ihrem Update.
  - Bei laufender Uhr ändert „Beginn korrigieren“ (Hauptkachel, Blatt der Stempeluhr, Band oben) nur den Beginn. Du setzt ihn früher oder später, nie in die Zukunft und ohne Überschneidung, mit Rückgängig.
  - „Gehen“ zeigt die Kommen-Zeit und meldet danach z. B. „Gehen um 16:05 Uhr gebucht · 08:05 Std.“
  - Das Band der laufenden Uhr nennt, wann Tagessoll und 10-Stunden-Grenze erreicht sind, z. B. „Soll erreicht um 16:30 · 10-Stunden-Grenze um 18:30“. Die 10 Stunden gelten ab Werk und folgen deiner Einstellung. Pause nach Regel und schon gebuchte Zeit sind eingerechnet.
  - Die Kachel Heute nennt die Grenze. Der Name folgt deiner Einstellung: bei ganzen Stunden „9-Stunden-Grenze“, sonst „Tagesgrenze 9:30 h“. Ist sie abgeschaltet, steht keine Zeile.
  - Die Zeit zählt minutengenau. Die Minute, in der du kommst oder gehst, gilt. Die Sekunden fallen weg, nichts wird gerundet (ab 26.11.2026, alte Tage bleiben, wie sie sind).
  - Der „Gleitzeit-Verlauf“ zeigt den Kontostand als Linie. Er steht auf den Seiten Tag (letzte 10 Tage), Woche (letzte 3 Wochen), Monat (letzte 3 Monate) und Jahr. Die Kachel Gleitzeit des Live-Stands zeigt dasselbe wie die Kachel der Woche.
- **Suche und Kürzel:**
  - Die **Suche** (Lupe oben, auch unter *Zeit → Suche*) findet Tage nach „Text in der Notiz“, Art, Ort und Zeitraum. Ein Treffer öffnet den Tag.
  - Die Taste N trägt am Rechner heute ein. Wischen blättert am Handy durch Tage, Wochen und Monate.
  - Nach einem Update zeigt die App einmal einen kurzen Hinweis mit Link auf die Neuigkeiten im Wiki. Du schaltest ihn ab mit „Nicht mehr zeigen“ oder unter *Einstellungen → Aussehen*.
  - Feiertage und eigene freie Tage sind im Monat und bei „Urlaub planen“ rot markiert.
  - Steuer, Monatsnachweis und Monats-Export zeigen nur Zeilen, die im Zeitraum zutreffen.
  - „Zu tun“ nennt fehlende Tage einzeln mit Sprung zum Nachtragen. Es warnt 90 Tage vorher vor verfallendem Angespartem Urlaub.
  - Exporte: PDF, Excel, CSV und Kalender. Word gibt es nur beim Monatsnachweis.
  - Am Rechner: K = Kommen, G = Gehen, P = Pause/Weiter, ? = Liste der Kürzel. Abschaltbar unter *Einstellungen → Aussehen → Tastenkürzel*.
- **Sicherungs-Erinnerung:** Der Live-Stand warnt gelb ab 60 Tagen ohne Sicherung (einstellbar), rot ab 180 Tagen oder dem Dreifachen der Einstellung, je nachdem, was größer ist. Das gilt nur ohne eingerichtetes Synchronisieren; mit ihr warnen stattdessen die Meldungen zum Abgleich. Den Wert für die Kachel „Zu tun“ liefert der Rechenkern. Die Web-App ohne Server zeigt außerdem ein eigenes Band „Seit N Tagen nicht gesichert“ ab 60 Tagen, unabhängig von dieser Einstellung, aber ebenfalls nicht mit eingerichtetem Synchronisieren.
- **Hinweise, Suche, Menü:** „Zu tun“ erinnert ab dem 1. Arbeitstag an den Monatsnachweis für den Vormonat (nur mit eingeschaltetem Monatsnachweis, Nachweis-Kopf und Einträgen im Vormonat) und im Einrichtungsjahr einmal an die Startwerte; der Monatsnachweis lässt sich je Monat abhaken, der Startwerte-Hinweis abschalten. Die Einrichtung fragt zuletzt, seit wann du hier erfasst. Die Suche bietet „Dieses Jahr“, „Letzte 12 Monate“ und „Alle Jahre“ und startet nach kurzer Tipp-Pause. Das Menü am Handy zeigt zuerst „Oft“ (Monatsnachweis, wenn eingeschaltet, Sicherung, Synchronisieren), dann „Mehr“.
- **Erinnerung am Abend** (Home Assistant) ist optional und nicht Teil der App.

## Sicherung und Wiederherstellen
- **Sicherung:** von Hand unter *Sicherung* („Sicherung herunterladen“). Zusätzlich legt die App nachts selbst eine Kopie nach `data/sicherung` und behält die letzten sieben. Sie liegen nur im Datenordner und erscheinen nicht in der Oberfläche. Beim Start und nach jeder Nachtsicherung spielt die App die jüngste Sicherung zur Probe in eine Wegwerf-Datenbank ein; das Ergebnis steht unter *Sicherung* als „Letzte Probe der Sicherung“, eine gescheiterte Probe auch in „Zu tun“. Die Web-App ohne Server hat keine Nachtsicherung und keine Probe.
- **Wiederherstellen:** unter *Sicherung* eine Sicherungsdatei (`.db`) vom Gerät hochladen. Die App sichert den Stand davor automatisch. Er lässt sich danach in derselben Kachel herunterladen. Mit Synchronisieren gilt der eingespielte Stand danach auf allen Geräten.
- **Keine Cloud in der Web-App:** Sicherungen bleiben auf dem eigenen Gerät oder Server. Nur die Android-App (`HO_PLATTFORM=android`) sichert zusätzlich verschlüsselt und mit eigenem Passwort in den Cloud-Ordner des Geräts (zum Beispiel Google Drive). Auch sie öffnet selbst keine Verbindung. Format, Einrichtung und Prüfliste: `mobil/README.md`. Ohne das Passwort ist eine solche Sicherung nicht lesbar. Die App verschlüsselt mit AES-256-GCM aus der OpenSSL-Bibliothek, die Python mitbringt (kein Zusatzpaket); nur die Web-App rechnet mit pycryptodome, weil Pyodide 314 kein OpenSSL mitbringt.
- **Synchronisieren zwischen Geräten:** siehe den Abschnitt „Synchronisieren zwischen Geräten“ weiter unten.
- **Als Programm statt im Browser:** Windows-App als Ordner mit `Zeiterfassung.exe` mit `python werkzeuge/bauen/desktop_bauen.py` (siehe `DESKTOP.md`), Android-App aus `mobil/android` (siehe `mobil/README.md`). Der Android-Bau braucht zwei OpenSSL-Archive in `build/openssl-android-3.5.10-korr` (Namen und Summen in `werkzeuge/bauen/android_openssl.py`): OpenSSL 3.5.10 mit den zwei Korrekturen für CVE-2026-120664 und CVE-2026-95690, selbst gebaut mit `werkzeuge/bauen/openssl_eigen_bauen.py android` (3.5.11 war am 26.12.2026 nicht veröffentlicht; die Summen der eigenen Archive trägt man danach in `android_openssl.py` ein, siehe ENTWICKLER „OpenSSL der Android-App“); ohne sie, ohne NDK (`llvm-strip`) oder bei falscher Summe bricht der Bau mit einer Meldung ab. Das Gleiche gilt für die Windows-App: Die zwei DLLs kommen aus `werkzeuge/bauen/openssl_eigen_bauen.py windows` in `build/openssl-3.5.10-korr` (Visual Studio nötig). Auf dem iPhone: die Web-App ohne Server (`mobil/web/README.md`). iPhone und iPad: Web-App auf iOS nutzen (Seite in Safari öffnen, Teilen unten oder im Menü „…“ → „Zum Home-Bildschirm“ → „Hinzufügen“); eine eigene iOS-App gibt es nicht.

## Synchronisieren zwischen Geräten (Handy, Desktop, Web-App)
Version 20261228.0540. Jede Fassung arbeitet ohne Verbindung weiter und synchronisiert, sobald der Speicherort erreichbar ist.
Jedes Gerät legt seinen Stand als **eine verschlüsselte Datei** `abgleich-<Gerätekennung>.zsich` an einer gemeinsamen Stelle ab und liest die Dateien der anderen. Diese Stelle ist **der eigene Server** (die Web-App im Heimnetz), **ein Cloud-Ordner** (iCloud Drive, Google Drive) oder **ein eigenes Repo bei GitHub** (seit 17.11.2026, alle Fassungen, von überall erreichbar). Mehrere zugleich gehen auch. Für GitHub empfiehlt die App ein privates Repo. Die Seite Synchronisieren nennt unter „Geräte“ zuerst dieses Gerät („<Name> · dieses Gerät“), Einstellungen → Geräte und Anmeldung zeigt dazu oben die Kachel „Dieses Gerät“.

| Fassung | Ohne Verbindung nutzbar | Synchronisieren | Speicherort |
|---------|-------------------------|----------|-----------------|
| Web-App auf dem eigenen Server (Docker) | nein, sie ist der Server | automatisch | sie selbst (Ordner `data/abgleich`) |
| Web-App ohne Server, vom eigenen Server geladen (iPhone, iPad, jedes Handy) | ja | automatisch, sobald der Server erreichbar ist | der eigene Server |
| Windows-App | ja | automatisch | Cloud-Ordner, eigener Server, GitHub-Repo oder ein anderes Gerät; kann selbst die Stelle sein |
| Android-App | ja | automatisch | Cloud-Ordner, eigener Server, GitHub-Repo oder ein anderes Gerät; kann selbst die Stelle sein |
| Web-App auf iOS (iPhone, iPad; Seite in Safari öffnen, Teilen unten oder im Menü „…“ → „Zum Home-Bildschirm“ → „Hinzufügen“) | ja | wie die Web-App ohne Server, vom eigenen Server oder von GitHub Pages | eigener Server, GitHub-Repo oder Cloud-Ordner |
| Web-App ohne Server von GitHub Pages | ja | über GitHub automatisch (solange die App offen ist), sonst von Hand über Dateien | GitHub-Repo oder Cloud-Ordner |

**Liste der Geräte:** Unter *Synchronisieren* und *Einstellungen → Geräte* steht je Gerät:
- ein Name (den eigenen legst du dort selbst fest),
- die Fassung,
- grob das Gerät (Android: Hersteller und Modell, Web-App: Browser und System, Windows-App: Windows),
- wann es zuletzt synchronisiert hat,
- seine Kennung.

Diese Angaben liegen verschlüsselt in der Sync-Datei, nie im Dateinamen. Eine Seriennummer oder IP-Adresse gehört nicht dazu. Ein Gerät mit älterer App-Version erscheint ohne Angaben.
Über der Liste zeigt „Stand der Geräte“, ob alle Geräte denselben Stand haben. Ein Gerät, das eine Änderung dieses Geräts seit mindestens einem Tag nicht hat, „hinkt hinterher“. Dann steht auch die Statuszeile oben auf gelb: „Synchronisiert, aber nicht alle Geräte auf dem Stand“.
„Zu tun“ meldet ein Gerät, das seit mehr als 7 Tagen hinterherhinkt. Welches, zeigt *Synchronisieren → Stand der Geräte*.

**Ohne eigenes Zertifikat, nur mit IP und Port (auch über VPN):**
- Windows-App und Android-App sprechen den Server auch über eine Adresse wie `http://192.0.2.10:8099` an, solange der Server keine Anmeldung verlangt. Du trägst sie unter „Synchronisieren“ im Feld „Eigener Server als Speicherort“ ein.
- Sie arbeiten ohne Verbindung weiter und synchronisieren, sobald der Server erreichbar ist.
- Verlangt der Server eine Anmeldung (Anmeldedienst), kommen Benutzername und Passwort dazu. Die Adresse muss dann https sein. Ohne Schema nimmt die App https. http gilt nur für dieses Gerät selbst (127.x).
- Die Meldungen sagen, ob eine Anmeldung nötig ist, das Gerät abgemeldet wurde, die Person gesperrt ist oder dem Zertifikat des Servers nicht vertraut wird.
- Die Web-App ohne Server (`…/mobil/`) geht so **nicht**. Ein Browser speichert eine Seite nur dann für den Betrieb ohne Verbindung, wenn sie über https mit einem Zertifikat kommt, dem das Gerät vertraut. Das ist eine Regel der Browser, keine der App.
- Am iPhone bleibt über IP und Port die Oberfläche des Servers selbst (mit Verbindung, auch über VPN; „Zum Home-Bildschirm“ geht). Oder du nimmst die Web-App von einer https-Adresse und synchronisierst über Dateien.

**Ohne Server und ohne Cloud, direkt von Gerät zu Gerät (seit 20261117.0300):**
- Windows-App und Android-App können sich selbst als Speicherort freigeben („Synchronisieren“, Schalter „Dieses Gerät als Speicherort“).
- Die App zeigt dann ihre Adresse (`http://<IP>:8793`). Die anderen Geräte im selben WLAN oder VPN tragen sie unter „Eigener Server als Speicherort“ ein.
- Synchronisiert wird, solange die freigebende App läuft und das Gerät in dem Netz ist, in dem du den Schalter eingeschaltet hast.
- In einem anderen Netz (Café, Hotel) schließt die App die Stelle von selbst, nach etwa einer Minute. Zu Hause öffnet sie sie wieder.
- Ohne Netz lässt sich der Schalter nicht einschalten: „Dieses Gerät ist gerade in keinem Netz. Bitte WLAN oder VPN einschalten.“
- Läuft beim Einschalten ein VPN, das den ganzen Verkehr führt, merkt sich die App die VPN-Adresse. Die Stelle bleibt dann in jedem WLAN offen, solange das VPN läuft. Wer nur zu Hause synchronisiert, schaltet sie ohne laufendes VPN ein.
- Bekommt das Gerät zu Hause eine neue IP-Adresse, bleibt die Stelle zu, bis du sie wieder einschaltest.
- Nach dem Update von einer älteren Version ist sie pausiert, wenn du sie dort eingeschaltet oder einen Kopplungs-Code gezeigt hattest. Der Schalter steht auf aus, und die anderen Geräte erreichen dieses Gerät nicht. Schalte ihn einmal wieder ein (am besten zu Hause) oder zeige auf diesem Gerät einen neuen Code an. Dann gilt dieses Netz.
- Koppeln ersetzt einen eigenen Server nicht. Gleicht das Gerät schon mit einem eigenen Server ab, lehnt die App den Code ab. Leere dann erst die Adresse des Servers.
- Die Freigabe lässt sich nur einschalten, wenn ein Sync-Passwort festgelegt ist („Erst ein Sync-Passwort festlegen.“). Ohne Passwort bleibt sie zu.
- Auf diesem Port gibt es nur die Ablage der verschlüsselten Sync-Dateien, keine Oberfläche und keine Daten.
- Windows fragt beim ersten Einschalten nach dem Netzzugriff. Erlaube ihn für private Netze.
- Die Web-App im Browser (iPhone) erreicht so eine Stelle nicht. Ein Browser darf von einer https-Seite aus keine http-Adresse ansprechen. Dort bleibt der eigene Server mit https oder der Austausch über Dateien.

**Vorbelegung der Regeln (Profile):**
- Beim ersten Start fragt die App „Wie arbeitest du?“ und bietet drei Profile an: „Büro + Homeoffice“, „Mit Homeoffice-Grenze“ und „Nur Zeiterfassung“ (ohne Homeoffice-Grenze).
- Danach folgen Bundesland, Arbeitszeit mit Dienstverhältnis, Urlaub und ein kurzer Rundgang. Meldet „Fertig“ einen Fehler, springt die Einrichtung in den Schritt mit dem betroffenen Feld.
- Im Schritt Arbeitszeit und unter *Einstellungen → Arbeitszeit* füllen Arbeitszeit-Vorlagen nur Wochenstunden und Arbeitstage: „Vollzeit 40 Std.“, „Vollzeit 40,5 Std.“, „Teilzeit 30 Std.“, „Teilzeit 20 Std.“.
- Das Dienstverhältnis („Angestellte und andere“ ab Werk, „Beamte Bayern“ oder „Eigene Frist“) wählst du daneben selbst. „Beamte Bayern“ stellt dabei Kind krank gleich mit auf Beamte Bayern (2024 bis 2026: 12 Tage, sonst 8).
- Später änderst du beides getrennt unter *Einstellungen → Arbeitszeit*. Eine Arbeitszeit-Vorlage ändert beides nicht.
- Gespeichert wird erst mit den Knöpfen. Alles bleibt änderbar.
- Wer schon ein Gerät nutzt, wählt „Ja, Daten holen“. Das Blatt „Auf ein anderes Gerät umziehen“ zeigt dann die Schritte für Synchronisieren und Sicherung. Du findest es später auch unter *Einstellungen → Geräte und Anmeldung* und in der Hilfe.
- Zwei weitere Profile sind mitgeliefert, aber ab Werk aus. Du schaltest sie unter *Einstellungen → Module und Profile* ein:
  - „Nur Büro“: 40,5 Std., 28 Urlaubstage, kein Homeoffice, Mariä Himmelfahrt frei, weniger Module.
  - „Nur Homeoffice“: nur Homeoffice, ohne Büro-Tage.
- Gleittage und Freizeitkonto sind bei „Nur Büro“ und „Nur Homeoffice“ aus. Du kannst sie unter *Einstellungen → Module und Profile* einschalten. In den anderen Profilen sind sie an.
- Den Monatsnachweis schaltet ab Werk nur „Nur Büro“ ein.
- Bis zur Wahl gilt „Büro + Homeoffice“. Später änderst du die Wahl unter *Einstellungen → Module und Profile*. Dort steht oben „Vorbelegung (Profile)“.
- Ein Profil ist ein fertiger Satz Regeln, wahlweise mit einer Akzentfarbe und Hell oder Dunkel.
- „Büro + Homeoffice“ enthält: Bayern, 40 Std. Mo bis Fr, 80 % HO, 20 Gleittage, Familientage höchstens 10, 24.12. und 31.12. frei, Fasching 4 Std., über 06:00 Std. 00:30 Pause, Akzentfarbe Blau, Farbe Automatisch (folgt dem System).
- Seine Regeln gelten in einer neuen Zeiterfassung. Beim ersten Start zeigt die App seine Farben. Ein Profil im Ordner `profile` mit `"voreinstellung": true` geht vor.
- Die aktuellen Regeln lassen sich unter einem eigenen Namen speichern, überschreiben und löschen. „Anwenden“ setzt die Regeln ab heute. Die Farbe bleibt unter *Einstellungen → Aussehen* änderbar.
- Mit dem Schalter in jeder Zeile blendest du ein Profil auf diesem Gerät aus der Auswahl aus. Angewendete Regeln bleiben.
- „Datei“ lädt ein Profil herunter. „Profil aus Datei übernehmen“ legt es als eigenes Profil an.
- Eigene Profile wandern mit dem Synchronisieren auf die anderen eigenen Geräte. Der Schalter zum Ausblenden gilt je Gerät.
- Seit Version 20261118 schreibt das Synchronisieren Format 3: je eigenes Profil ein Satz, Konflikte nur je Profil, ein ungültiges Profil eines neueren Geräts wird übersprungen. Ein Gerät mit älterer Version meldet dann „bitte aktualisieren“. Bring alle Geräte auf dieselbe Version.
- Wer einen Server betreibt, kann weitere feste Profile als JSON-Datei in den Ordner `profile` im Datenordner legen (Aufbau wie `app/daten/profil_buero_homeoffice.py`, eine Datei je Profil). Die App lädt sie beim Start.

**Koppeln per Code (ohne Adresse und Passwort zu tippen):** Am einfachsten geht es per Code.
1. Tippe auf einem Gerät (Windows oder Android) unter „Synchronisieren“ bei „Geräte koppeln“ auf „Code anzeigen“.
2. Gib auf dem anderen Gerät den Code (16 Zeichen) ein und tippe „Koppeln“.
3. Adresse und Passwort muss niemand tippen. Gleich danach haben beide Geräte die Daten des anderen.

Regeln dazu:
- Beide Geräte müssen im selben WLAN oder VPN sein.
- Der Code gilt fünf Minuten und für ein Gerät. Das Paket gibt die Ablage je Code höchstens drei Mal heraus.
- Bevor ein Gerät Einträge anderer Geräte übernimmt, sichert es seinen eigenen Stand.
- Technik: Im Code stecken die Adresse des Geräts im eigenen Netz und ein Einmal-Geheimnis. Der Code selbst geht nie über das Netz. Die Geräte tauschen ihre Schlüssel damit verschlüsselt aus.
- Die Android-App liest den Code auch als QR-Code: Tippe „QR-Code scannen“ und richte die Kamera auf den Code am anderen Gerät. Android fragt beim ersten Mal nach der Kamera. Das Bild bleibt im Gerät.

**Was jede Fassung anbietet:** Ist das Synchronisieren eingerichtet, zeigt die Seite „Synchronisieren“:
- oben eine Statuszeile mit Ampel und „Jetzt synchronisieren“,
- darunter die Kachel des aktiven Speicherorts.

Der Abschnitt „So synchronisiert diese Fassung“ und die anderen Wege stehen unter „Anderen Speicherort einrichten“. Jeder Weg hat eine eigene Kachel, aber nur für die Wege, die es in dieser Fassung gibt:
- **Windows-App:** Code, Cloud-Ordner, eigener Server, dieses Gerät als Stelle, Freigabe der Oberfläche für iPhone und iPad.
- **Android-App:** Code oder QR-Code, Cloud-Ordner, eigener Server, dieses Gerät als Stelle.
- **Web-App vom eigenen Server:** von selbst mit diesem Server.
- **Web-App ohne Server:** Dateien von Hand.
- **Server:** Er ist der Speicherort.
- **Dazu in jeder Fassung** (außer der Oberfläche am Handy über den Rechner): ein eigenes GitHub-Repo.

**Apple-Geräte:** iPhone und iPad (Web-App) kennen kein Koppeln per Code. Es gibt drei Wege:
- **Mit eigenem Server (empfohlen, zum Beispiel auf einer NAS):** Das iPhone nutzt die Web-App des Servers (…/mobil/). Die Windows-App trägt die Adresse des Servers unter „Eigener Server als Speicherort“ ein. Beide gleichen dann von selbst über den Server ab und arbeiten auch ohne Verbindung weiter.
- **Ohne Server:** Beide gleichen über ein eigenes GitHub-Repo ab.
- **Oberfläche des Rechners am iPhone:** Schalte in der Windows-App unter „Synchronisieren“ den Schalter „Diese Zeiterfassung am iPhone oder iPad bedienen“ ein. Scanne den QR-Code mit der Kamera des iPhones. Safari öffnet dann die Oberfläche des Rechners (http://<IP>:8794).
  - Das Handy arbeitet direkt in den Daten des Rechners. Es gibt nichts abzugleichen.
  - Der QR-Code gilt nur einmal und höchstens 10 Minuten.
  - Beim Scannen bekommt das Handy einen eigenen Schlüssel. Er läuft 7 Tage nach der letzten Nutzung ab, spätestens aber 30 Tage nach dem Scannen. Dann scannst du den QR-Code neu.
  - Unter „Verbundene Handys“ in der Sync-Kachel entfernst du jedes Handy einzeln. Es sind höchstens 10 Handys möglich.
  - Auch diese Freigabe öffnet von selbst nur in einem Netz, das du einmal bestätigt hast.
  - Es geht nur im selben WLAN oder VPN und solange die App am Rechner läuft.
  - Die Verbindung ist nicht verschlüsselt. Zeige den Code niemandem. Aus- und wieder Einschalten macht ihn ungültig.

Ein direktes Synchronisieren der Web-App mit der Windows-App (per Code oder QR-Code) ist nicht möglich. Safari lässt von einer https-Seite keine Verbindung zu einem Gerät im Netz über http zu.

Die Geräte müssen nicht dieselbe Stelle benutzen: Ein Gerät, das zwei Stellen kennt (die Windows-App mit Ordner und Server), trägt die Einträge von einer zur anderen.

### Der eigene Server als Speicherort (empfohlen, wenn es einen gibt)
Die Schritte gelten für einen Server ohne Anmeldung davor. Mit vorgeschaltetem Anmeldedienst (siehe „Sicherheit“) melden sich Windows- und Android-App unter „Eigener Server als Speicherort“ einmal mit Benutzername oder E-Mail und Passwort an (Adresse mit https); die Web-App des Servers gleicht nach der Anmeldung im Browser ab.
1. **Server:** Web-App wie unter „Installation“ einrichten. Dann `python werkzeuge/bauen/web_bauen.py` ausführen und den Inhalt von `dist/web` als Ordner `webapp` neben `server.py` legen (im Container: `/app/webapp`). Der Server liefert die Web-App fürs Handy dann unter `…/mobil/` aus und nimmt unter `/api/ablage` die verschlüsselten Dateien an.
2. **Passwort am Server:** In der Web-App unter *Synchronisieren → Mit anderen Geräten synchronisieren* ein Passwort festlegen und sicher notieren. Ein neues Sync-Passwort braucht mindestens 12 Zeichen. Ein älteres, kürzeres nimmt die App an, wenn es zu den vorhandenen Sync-Dateien passt. Danach synchronisiert der Server von selbst („Automatisch synchronisieren“ ist dort ab Werk an, sobald das Passwort gesetzt ist). Das ist der erste Schritt: Ohne Passwort am Server nimmt er keine Sync-Dateien an, das Gerät meldet „Der Server nimmt Sync-Dateien erst an, wenn dort ein Sync-Passwort festgelegt ist“. Erst mit Passwort gleicht auch der Server selbst mit ab. Ältere Windows- und Android-Versionen zeigen stattdessen die Passwortfrage.
3. **iPhone, iPad oder Android-Handy:** im Heimnetz in Safari bzw. Chrome `https://<dein-server>/mobil/` öffnen und zum Home-Bildschirm hinzufügen. In der App unter *Synchronisieren* dasselbe Passwort festlegen. Ab jetzt gleicht die App von selbst ab: beim Öffnen, beim Zurückkehren in die App, alle 10 Minuten und mit „Jetzt synchronisieren“. Unterwegs arbeitest du normal weiter.
4. **Windows-App:** unter *Synchronisieren → Eigener Server als Speicherort* die Adresse des Servers eintragen (so wie im Browser), oben in „Mit anderen Geräten synchronisieren“ dasselbe Passwort festlegen. „Automatisch synchronisieren“ schaltet sich mit der neuen Adresse selbst ein.
5. Kommt ein Gerät neu dazu, auf den anderen einmal das Passwort ins Feld der Sync-Kachel eingeben und „Jetzt synchronisieren“ wählen. Hat der Server ein Passwort, legt ein Gerät seine Datei nur ab, wenn es dasselbe Passwort kennt (Schreib-Nachweis). Fordert die App dazu auf, das Passwort am neuen Gerät einmal eingeben. Ältere Fassungen (bis Version 20261118.1825) können nicht mehr in die Ablage schreiben: alle Geräte aktualisieren.

Voraussetzungen: Der Server braucht HTTPS mit einem Zertifikat, dem die Geräte vertrauen (bei einer eigenen Zertifikatsstelle deren Profil auf dem Handy installieren und in Windows eintragen). Von außerhalb erreichen ihn die Geräte nur über ein VPN ins Heimnetz; nie direkt ins Internet stellen.

### GitHub als Speicherort (alle Fassungen, von überall)
Ausführliche Anleitung Schritt für Schritt (Repo, Token, Geräte, Fehlermeldungen, Token erneuern): im Wiki unter [Synchronisieren über GitHub](https://github.com/davidsaluda/zeiterfassung-app/wiki/GitHub-Synchronisieren). Kurzfassung:

1. Bei GitHub ein leeres Repo nur für das Synchronisieren anlegen. Es muss privat sein: Ein öffentliches Repo lehnt die App ab (die Dateien wären zwar verschlüsselt, aber für alle abrufbar).
2. Unter Settings → Developer settings → Fine-grained tokens ein Token anlegen: nur für dieses Repo, Berechtigung „Contents: Read and write“.
3. In der App unter *Synchronisieren → GitHub als Speicherort* Repo (`konto/name`) und Token eintragen, „Mit GitHub verbinden“. Die App lehnt ein öffentliches Repo ab (erst auf privat stellen) und ein klassisches Token (`ghp_…`); sie nimmt nur ein fein abgestuftes Token (`github_pat_…`).
4. Auf jedem Gerät dasselbe Passwort festlegen. Wer Geräte per Code koppelt, muss Repo und Token am zweiten Gerät nicht tippen. In der Web-App (iPhone) beides einmal eintragen.
5. „Jetzt synchronisieren“ oder „Automatisch synchronisieren“. Die Web-App gleicht von selbst ab, solange sie offen ist (alle 10 Minuten und beim Zurückkehren in die App). Eine offene Seite der Windows-App, der Android-App und des Servers zeigt sofort an, was das Synchronisieren im Hintergrund übernommen hat (sie hält dafür eine Anfrage bei der eigenen App offen, Rückfall alle 90 Sekunden). Dieses Nachsehen spricht nur mit der eigenen App.

Eine Anmeldung bei GitHub im Browser gibt es bewusst nicht: GitHub lässt sie aus einer Web-App heraus nicht zu, und sie gäbe der App Zugriff auf alle privaten Repos des Kontos. Das Token gilt nur für das eine Repo.

### Cloud-Ordner als Speicherort (ohne eigenen Server)
1. Am Rechner einen Ordner anlegen, den der Cloud-Anbieter synchronisiert (zum Beispiel `Zeiterfassung` in iCloud Drive oder Google Drive).
2. Windows-App: *Synchronisieren → Cloud-Ordner*. Den ganzen Pfad des Ordners eintragen, „Ordner speichern“. Ein Passwort festlegen und sicher notieren.
3. Android-App: *Sicherung*, Abschnitt „Sichern“. Dort dasselbe Passwort festlegen und denselben Ordner wählen.
4. Auf beiden Geräten „Jetzt synchronisieren“. In der Windows-App schaltet „Ordner speichern“, in der Android-App die Wahl des Cloud-Ordners „Automatisch synchronisieren“ selbst ein (außer du hast den Schalter vorher selbst bedient). Nach dem Update auf diese Version wird „Automatisch synchronisieren“ für einen schon gewählten Ordner einmal eingeschaltet. Wer das nicht möchte, schaltet es unter Synchronisieren wieder aus.
5. iPhone ohne eigenen Server (Web-App von GitHub Pages): „Jetzt synchronisieren“, „Meine Sync-Datei speichern“ (in den Ordner legen, eine ältere Datei ersetzen) und „Datei eines anderen Geräts einlesen“. Eine Automatik gibt es dort nicht.

### Regeln und Grenzen
- **Nichts wird still überschrieben.** Wurde derselbe Tag auf zwei Geräten verschieden geändert, steht er unter „Konflikte“, und du entscheidest.
- **Die laufende Stempeluhr wandert mit.** Kommen, Pause, Weiter, Gehen, Verwerfen und „Beginn korrigieren“ gehen hinaus, sobald Rückgängig vorbei ist.
  - Web-App sowie Windows und Android: meist nach rund 20 Sekunden, höchstens nach etwa 1 Minute, solange die App läuft.
  - Die anderen Geräte zeigen sie, sobald du sie öffnest oder zu ihnen zurückkehrst. Sonst zeigen sie sie spätestens nach 10 Minuten.
  - Windows und Android holen Änderungen vom eigenen Server binnen etwa einer Minute. Mit GitHub holen Windows, Android und der Server (Docker) Änderungen ebenfalls binnen etwa einer Minute.
  - Der Server (Docker) liest sie nach wenigen Sekunden. Dort ist „Automatisch synchronisieren“ ab Werk an, sobald der Sync eingerichtet ist. Seine offene Seite zeigt sie sofort danach, ohne Verbindung spätestens nach 90 Sekunden.
  - Ebenso sieht die geöffnete Web-App vom eigenen Server Änderungen am Server nach wenigen Sekunden.
  - Laufen vor dem Synchronisieren auf zwei Geräten Uhren, gilt das frühere Kommen. Die andere meldet die App mit Uhrzeit unter „Zu tun“ und „Daten prüfen“, bis du ihre Zeit nachgetragen hast.
  - Ältere Apps (vor diesem Format) melden „bitte aktualisieren“.
- **Ein Passwort für alle Geräte.** Ohne das Passwort sind die Dateien nicht lesbar (AES-256-GCM). Es lässt sich nicht zurücksetzen. Der Server speichert nur den daraus abgeleiteten Schlüssel, und erst, wenn du das Passwort dort festlegst.
- Die Ablage des Servers hat wie die ganze Web-App **keine Anmeldung**. Wer das Heimnetz erreicht, kann ohne das Passwort weder Dateien lesen noch ablegen noch gültige Einträge erzeugen.
  - Auch zum Lesen braucht ein Gerät den Nachweis, dass es das Sync-Passwort kennt.
  - Eine Windows- oder Android-App mit einer älteren Version kann hier nichts mehr lesen. Sie bittet dann immer wieder, dort einmal das Passwort einzugeben, auch wenn es stimmt. Aktualisiere diese App.
  - Eine kaputte Datei lehnen die Geräte ab.
  - Das gilt auch für die freigegebene Ablage eines Geräts (Port 8793). Sie öffnet von selbst nur in einem Netz, das du einmal bestätigt hast („Ist das dein Heimnetz?“). Ohne das Passwort kann ein Gerät im Netz dort weder lesen noch gültige Dateien ablegen. Alles ist verschlüsselt.
- Wer Passwort und Speicherort hat, kann Einträge auf allen Geräten ändern. Beides nicht mit anderen teilen. Jedes Gerät hält eigene Tagessicherungen.
- Die Windows- und die Android-App öffnen für das Synchronisieren selbst eine Verbindung, und nur zu der Adresse, die du eingetragen hast (eigener Server oder ein gekoppeltes Gerät im eigenen Netz). Ist ein GitHub-Repo verbunden, spricht die App außerdem mit der Schnittstelle von GitHub (nur verschlüsselte Sync-Dateien; GitHub sieht, wann ein Gerät synchronisiert, aber nicht, was). Dazu fragt die App bei GitHub nach Updates (siehe „Update“, abschaltbar), und der Anmeldedienst verschickt E-Mails nur über einen SMTP-Server, den du selbst einträgst. Sonst öffnet keine Fassung eine Verbindung.
- Web-App und Server-Oberfläche liegen unter derselben Adresse. Die Web-App benutzt deshalb eigene Namen für den Speicher und setzt keine Cookies; ihre Daten liegen im Gerät, die des Servers auf dem Server.
- Alle Geräte auf dieselbe App-Version bringen; eine ältere App kann neuere Dateien nicht lesen.
- Einzelheiten zum Zusammenführen: `DESKTOP.md`. Geprüft und nicht geprüft: `mobil/README.md` und `mobil/web/README.md`.

## Sicherheit
- Die App hat **keine Anmeldung**. Wer sie erreicht, kann alles lesen und ändern. Betreibe sie deshalb nur im privaten Netz und stelle sie nie direkt ins Internet.
- **Mehrere Personen auf einem Server:** Der Anmeldedienst (Ordner `anmeldedienst/`) ist Teil dieser Kopie. Er setzt eine Anmeldung vor die App. Jede Person hat einen eigenen Datenordner. Einrichtung und Befehle: `anmeldedienst/README.md`.
  - Er wird leer ausgeliefert. Die erste angelegte Person wird Admin.
  - Admins verwalten danach die anderen in der App: sperren, Passwort zurücksetzen, E-Mail-Adresse setzen, löschen, Papierkorb, eine Person überall abmelden.
  - Admins sehen Anmeldesperren nach Fehlversuchen und heben sie auf.
  - Admins schalten „Neu anlegen“ zu, auf „nur mit Einladungs-Code“ oder offen.
  - Admins legen die Passwort-Regeln fest. Ab Werk gelten mindestens 12 Zeichen mit Groß- und Kleinbuchstaben, Zahl und Sonderzeichen.
- **Geräte:** Hinter dem Anmeldedienst melden sich Windows- und Android-App einmal mit Benutzername oder E-Mail-Adresse und Passwort an (Synchronisieren, „Eigener Server als Speicherort“).
  - Das Gerät bekommt einen Geräte-Schlüssel. Das Passwort wird nicht gespeichert.
  - Unter „Angemeldete Geräte“ lassen sich Geräte abmelden (höchstens 10 je Person).
  - Eine Sperre löscht die Geräte. Ein neues Passwort meldet alle Geräte ab. Dann meldest du dich neu an.
- **Anmeldeseite:** Sie fragt nach „Benutzername oder E-Mail“ und zeigt keine Liste der Konten. Bei falschen Angaben kommt immer dieselbe Meldung.
  - Es gibt auf der Anmeldeseite keine Auswahl der Namen mehr. Du meldest dich mit Benutzername oder E-Mail-Adresse an.
  - Wer seinen Benutzernamen nicht kennt, findet ihn in der App unter Einstellungen › Geräte und Anmeldung in der Kachel „Person“. Admins sehen ihn in der Liste „Personen verwalten“.
  - Die Anmeldung im Browser bleibt 30 Tage (gleitend verlängert, höchstens 90 Tage) und übersteht einen Neustart des Servers.
- **E-Mail:** Die E-Mail-Adresse ist freiwillig (beim Anlegen, auf der Kontoseite oder durch Admins).
  - Freiwillig verschickt der Anmeldedienst Mails über deinen eigenen SMTP-Server (nur verschlüsselt): eine Bestätigung der Adresse bei „Neu anlegen“ und einen Link „Passwort vergessen“.
  - Ohne eingetragenen SMTP-Server verschickt er nichts. Dann setzt ein Admin das Passwort zurück.
- **Server für Docker oder Synology:** Jedes Release liefert ihn als `Zeiterfassung-Server-Docker.zip` mit (Fassung „Server (Docker)“, z. B. auf einer NAS). `anmeldedienst/README.md` erklärt die Einrichtung.
  - Der Container läuft dort nicht als root, sondern als eigener Benutzer.
  - Ermittle die Nummern am Server mit `id <benutzer>`. Speichere `.env.beispiel` als `.env` und trage `PUID`/`PGID` ein. Ohne sie startet nichts.
  - Lege vor dem ersten Start `data/` und `ablage/` an. Gib sie diesem Benutzer mit `sudo chown -R <uid>:<gid> data ablage`.
  - Rückweg: Kommentiere die Zeile `user` aus, führe `sudo chown -R 0:0 data ablage` aus und erstelle den Container neu.
  - Einzelheiten stehen im Wiki, Seite Server-Docker.
- Wer vom Server nur die Ablage braucht, kann weiter GitHub nehmen.
- Schreibzugriffe nimmt sie nur von der eigenen Seite an (Schutz vor fremden Webseiten). Antworten tragen Sicherheits-Kopfzeilen. Das Protokoll des Containers nennt bei einem Fehler nur seine Art, den Bereich der App (ohne Datum) und die Stelle im Programm, nie deine Eingaben. Unter HTTPS sendet der Anmeldedienst `Strict-Transport-Security` (ohne Unterdomänen). Einmal-Codes für neue Passwörter gelten 72 Stunden und stehen nie im Protokoll.
- E-Mails verschickt nur der Anmeldedienst, und nur, wenn du als Admin in der App einen eigenen SMTP-Server einträgst (Einstellungen › Geräte und Anmeldung › Personen verwalten › E-Mail-Versand einrichten; das Passwort liegt verschlüsselt nur auf deinem Server): Bestätigung der Adresse beim Neu anlegen und Ändern, „Passwort vergessen“. Nur verschlüsselt (SMTPS oder STARTTLS mit Zertifikatsprüfung); ohne Eintrag geht keine Mail hinaus, und ein neues Passwort gibt es wie bisher über den Einmal-Code eines Admins. Einzelheiten: `anmeldedienst/README.md`, Abschnitt „E-Mail“.
- Die Seite führt nur Skripte und Stile aus den eigenen Dateien aus (Content-Security-Policy ohne eingebettete Skripte und Stile) und lädt nichts von fremden Adressen.
- Seit 14.12.2026 sind Sicherungen nur für den Besitzer lesbar (Ordner `sicherung` 0700, Dateien 0600). Mit Anmeldedienst gilt das für alle neuen Datenordner und Dateien, und er stellt beim ersten Start auch den Bestand um. Sicherungsaufgaben am Server, die die Daten als anderer Benutzer lesen, brauchen danach eigene Rechte.
- Seit 14.12.2026 heißen die Variablen des Anmeldedienstes `ANMELDEDIENST_*`, alte Namen werden nicht mehr gelesen. Wer den Server selbst betreibt, benennt sie vor dem Update in der `.env` um (siehe `anmeldedienst/README.md`, Abschnitt mit den Variablen).
- Anfragen sind auf 8 MB begrenzt. Ein hängender oder abgebrochener Upload blockiert niemanden.
- Der Container läuft mit schreibgeschütztem Dateisystem und ohne Linux-Fähigkeiten (`read_only`, `cap_drop: ALL`, `no-new-privileges`). Das Server-Paket (Docker) läuft ab Werk ohne Root; die einfache Vorlage läuft als root, bis du die Zeile `user:` einschaltest (Installation, Schritt 1). Schreiben kann er nur in den Datenordner.

Aufbau des Quelltexts, Weg einer Anfrage, Prüfen und Bauen für Entwicklerinnen und Entwickler: [ENTWICKLER.md](ENTWICKLER.md). Jede Funktion im Quelltext hat eine kurze Beschreibung.

## Tests
Im Projektordner: `PYTHONPATH=app python -m unittest discover -s tests` (PowerShell: `$env:PYTHONPATH="app"; python -m unittest discover -s tests`).

Die Rechenregeln prüft ein fester Datensatz mit erfundenen Tagen (`tests/test_rechenwerte.py`). Seine Ergebnisse sind von Hand gerechnet. Derselbe Selbsttest läuft auch einzeln: `python app/pruefdaten.py` meldet „0 Abweichungen“, wenn die App richtig rechnet. In der App steht er als „App prüfen“ (`POST /api/selbsttest`, rechnet nur in einer Wegwerf-Datenbank, nie in den echten Daten).

## Datenschutz
Die Datenbank enthält alle Zeiten, Krank- und Urlaubstage. Sie gehört nicht ins Git. Sicherungen am gleichen Ort schützen wie die Datenbank selbst.
Die Web-App auf GitHub Pages hat eine eigene Datenschutzerklärung (`datenschutz.html`; der Link „Datenschutz“ in der Fußzeile führt auf Pages dorthin, in den anderen Fassungen zum Hilfe-Eintrag). Sie liegt nur im öffentlichen App-Repo, weil sie GitHub als Hoster nennt. Die anderen Fassungen erklären den Datenschutz in der Hilfe.

## Nutzung
Die Zeiterfassung steht unter der [PolyForm Noncommercial License 1.0.0](LICENSE). Das ist „Source Available“, nicht Open Source nach OSI: Den Quelltext darfst du lesen, nutzen, ändern und weitergeben, aber nur für nicht-gewerbliche Zwecke (zum Beispiel privat, Forschung, Bildung, gemeinnützige Einrichtungen, Behörden). Gewerbliche Nutzung ist nicht erlaubt. Die Zeile „Required Notice“ in `LICENSE` bleibt in jeder Kopie erhalten.
Der Urheber- und Lizenzhinweis bleibt in jeder Kopie erhalten, auch in den ersten Zeilen jeder Skript-Datei (Python, JavaScript, Java). Die Anwendung wird ohne Gewähr bereitgestellt; jede Person ist für ihre Installation und ihre Daten selbst verantwortlich.

## Urheberrecht und Mitwirkung

© 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic). Bei Weitergabe den Urheber- und Lizenzhinweis (Hilfe-Startseite, Datenschutz, `LICENSE`) nicht entfernen.

## Lizenz (PolyForm Noncommercial) und Urheber

Eigener Code: © 2026 David Saluda, Lizenz PolyForm Noncommercial 1.0.0 ([LICENSE](LICENSE)). Beiträge sind willkommen über Issues und Pull Requests.

Die Fassungen bringen fremde Bausteine mit (Python, OpenSSL, pywebview, Chaquopy, ZXing, Pyodide und weitere). Welche Fassung was mitliefert, mit Version, Lizenz und Quelle: [DRITTLIZENZEN.md](DRITTLIZENZEN.md).
Die Lizenztexte liegen in `app/web/lizenzen/` und kommen mit jeder Fassung mit; in der App unter Hilfe → „Über diese App“ → „Fremde Bausteine und Lizenzen“.
