# Zeiterfassung als Web-App ohne Server (iPhone, iPad, jeder Browser)

Stand 16.11.2026. Diese Fassung ist der Weg aufs iPhone, solange es keine App aus dem App Store gibt.

| Was | Stand |
|-----|-------|
| Bauen (`werkzeuge/bauen/web_bauen.py`) | gebaut |
| Chrome am PC, als iPhone ausgegeben (`werkzeuge/pruefen/pruef_webapp.mjs`) | geprüft: 21 Punkte in Ordnung (16.11.2026); heute hat das Skript 34 Prüfpunkte, gegen den eigenen Server 38 (gezählt 30.11.2026, nicht neu gelaufen) |
| Echtes iPhone oder iPad (Safari, Home-Bildschirm, Teilen-Menü) | **nicht geprüft** |
| Veröffentlicht (GitHub Pages) | vorbereitet, siehe „Veröffentlichen“ |

## Was das ist
Dieselbe Oberfläche und derselbe Rechenkern wie überall. Python läuft als WebAssembly (Pyodide) im Browser des Geräts.
Es gibt keinen Server, der Daten sieht. Die Datenbank liegt im Speicher des Browsers auf dem Gerät (IndexedDB).

- `web_start.py`: reicht jede Anfrage der Oberfläche an den unveränderten Dienst der App weiter, ohne Netz und ohne Port.
- `kern.js`: startet Python in einem eigenen Arbeitsfaden und speichert nach jeder Änderung.
- `buendel.js`, `buendel.css`: die Skripte und Stile der Oberfläche als je ein Bündel (gebaut von `app/buendel.py`).
- `start.js`, `start.css`: Startbild, Meldungen, Anmeldung des Dienst-Skripts.
- `sw.js`: hält die Programmdateien im Gerät (Start ohne Internet; beim Einlagern höchstens 4 Dateien zugleich, seit 29.11.2026) und leitet `api/…` an den Rechenkern. Netz-Abrufe haben ein Zeitlimit bis zur Antwort (15 s, der Download selbst darf länger dauern); Lesen beim Rechenkern höchstens 20 s; Schreiben, Downloads (z. B. Jahres-PDF) und Anfragen, solange der Rechenkern noch lädt oder eine andere Anfrage (z. B. einen Sync) abarbeitet, 120 s.
- Start-Wächter in `start.js`: Ist der Start nach 25 s nicht fertig, erscheint „Neu laden“ (beim ersten Start mit dem Hinweis „Das Laden dauert länger als üblich“). Sync und Update-Prüfung beginnen erst nach dem ersten Zeichnen der Seite und unterbleiben ohne Netz (`grundlage.js`).

## Bauen
```
python werkzeuge/bauen/web_bauen.py            # Ergebnis: dist/web (59 Dateien, rund 17 MB, gepackt rund 9,1 MB; die Seite lädt beim ersten Start rund 9 MB, Grenze 9,4 MB in `tests/test_groesse_web.py`; gemessen 29.11.2026, mit dem Prüf-Bau am 01.12.2026 gleich)
```
Beim ersten Bau lädt das Skript die Pyodide-Pakete (Lock-Datei, pycryptodome) von GitHub und jsdelivr und prüft jede Datei gegen eine feste SHA-256-Summe.
Den Kern (Python, SQLite) lädt es nicht: Er kommt aus einem eigenen Bau von Pyodide 314.0.8 mit SQLite 3.55.0 statt 3.39.0 von 2022 (`pyodide-core-314.0.8-sqlite-3.55.0.tar.bz2`). Das Archiv muss in `build/` liegen oder dort, wohin die Umgebungsvariable `PYODIDE_EIGENER_KERN` zeigt; fehlt es oder stimmt die Summe nicht, bricht der Bau ab. Selbst bauen: `werkzeuge/bauen/pyodide_sqlite_bauen.sh` in einer eigenen Ubuntu-24.04-Distro unter WSL (dauert lange, gedrosselt auf 4 Kerne), Änderung an Pyodide nur der Patch `werkzeuge/bauen/pyodide_sqlite.patch`. Die SHA-256 des Archivs steht in `web_bauen.EIGENER_KERN`; wer selbst baut, trägt seine eigene ein.
Danach liegt Pyodide in `build/pyodide-<Version>`, und der Bau braucht kein Netz mehr. Die fertige Seite lädt nur von ihrer eigenen Adresse.

## Lokal ansehen und prüfen
```
python -m http.server 8766 --bind 127.0.0.1 --directory dist/web
node werkzeuge/pruefen/pruef_webapp.mjs          # braucht Node ab 22 und Chrome oder Edge
```
Dann `http://127.0.0.1:8766` im Browser öffnen. Selbsttest der Rechenregeln: `http://127.0.0.1:8766/?selbsttest`.
`werkzeuge/pruefen/pruef_webapp.mjs` prüft: Start, Bänder („Als App ablegen“, „Noch nie gesichert“, „Seit 61 Tagen nicht gesichert“; das Band kommt nur in der Web-App, ab 60 Tagen und nicht mit eingerichtetem Synchronisieren, die Karte „Zu tun“ des Live-Stands warnt davon getrennt gelb ab 60, rot ab dem Größeren aus 180 Tagen und dem Dreifachen der Einstellung), Hilfe-Eintrag,
verschlüsselte Sicherung als Datei und zurück (auch mit falschem Passwort), Daten nach Neustart, kein Überlauf bei 375 bis 1280 px.

## Veröffentlichen (GitHub Pages)
`werkzeuge/bauen/weitergabe_bauen.py` baut die Web-App frisch als Ordner `docs` in die Weitergabe-Kopie (ohne Netz, aus dem Pyodide-Lager des ersten Baus).
Einmal im GitHub-Konto einschalten (kann nur der Besitzer des Kontos):
1. Repository öffnen, **Settings → Pages**.
2. Unter „Build and deployment“: Source **Deploy from a branch**, Branch **main**, Ordner **/docs**, speichern.
3. Nach ein bis zwei Minuten steht die Adresse oben auf der Seite (`https://<Konto>.github.io/<Repository>/`). Beim öffentlichen App-Repo ist das `https://davidsaluda.github.io/zeiterfassung-app/`; `release.py` prüft nach dem Push, dass sie antwortet.

**Quelltext privat, App öffentlich:** GitHub Pages braucht bei kostenlosen Konten ein öffentliches Repo. `python werkzeuge/bauen/weitergabe_bauen.py --app <Ordner>` baut dafür ein eigenes Repo, das nur `docs/` (die fertige Web-App) und `README.md` (die Anleitung `APP-REPO.md`) enthält. Dort Pages wie oben einschalten. Die gepackte App (`docs/app.zip`) enthält den Python-Code der App, aber keine Daten. Zeiten und Sync-Dateien kommen nie in dieses Repo: Das Synchronisieren läuft über ein zweites, privates Repo, das jede Person selbst anlegt.

**Datenschutzerklärung (seit 23.11.2026):** `mobil/web/datenschutz.html` kommt nur ins App-Repo (`docs/datenschutz.html`, `weitergabe_bauen.py`), nicht in `dist/web`: Sie nennt GitHub als Hoster, und dieselbe Web-App vom eigenen Server (`…/mobil/`) braucht sie nicht. Die Fußzeile zeigt in jeder Fassung „Über die App · Datenschutz“; auf `*.github.io` führt „Datenschutz“ zu dieser Seite, sonst zum Hilfe-Eintrag. Das Dienst-Skript lagert die Seite nicht ein; der Browser holt sie aus dem Netz.

**Wichtig, eigene Adresse:** Alle GitHub-Pages-Seiten eines Kontos teilen sich im Browser einen Speicher (`<Konto>.github.io`). Eine zweite Seite desselben Kontos könnte die Zeitdaten lesen. Deshalb auf diesem Konto keine weitere Pages-Seite betreiben, oder der App eine eigene Adresse geben (Custom Domain) oder ein eigenes Konto.

Jede neue Version kommt mit dem nächsten Push von selbst dorthin. Geöffnete Apps zeigen dann „Neue Version bereit“; die neue Version wartet, bis du „Neu laden“ tippst oder die App neu startest.

## Am iPhone einrichten
1. Die Adresse in **Safari** öffnen (nicht im privaten Modus).
2. Auf **Teilen** tippen (unten, bei neueren iOS-Versionen auch im Menü „…“), dann **„Zum Home-Bildschirm“**, dann **„Hinzufügen“**.
3. Ab jetzt nur über das Symbol starten und erst dort eintragen. Die App vom Home-Bildschirm hat einen eigenen Speicher, getrennt von Safari.
4. Unter *Sicherung* ein Passwort festlegen, „Sicherung erstellen“, die Datei mit „In Dateien sichern“ ablegen (zum Beispiel in iCloud Drive).

## Vom eigenen Server ausliefern, mit automatischem Synchronisieren (seit 20261116.2400)
Liegt der Bau (`dist/web`) als Ordner `webapp` neben `server.py`, liefert die Web-App auf dem eigenen Server ihn unter `…/mobil/` aus. Von dort geladen synchronisiert die App selbst mit der Ablage dieses Servers (`../api/ablage`): beim Öffnen, alle 15 Minuten, wenn sie in den Vordergrund kommt, und mit „Jetzt synchronisieren“. Eigene Änderungen gehen 5 Sekunden danach hinaus (sofort, wenn die App verborgen wird); sichtbar wartet sie auf neue Dateien in der Ablage (`../api/ablage/warten`, Sofort-Sync) und gleicht sofort ab; klappt das nicht, sieht sie alle 90 Sekunden in die Liste der Ablage. Ohne Verbindung läuft sie weiter und holt das Synchronisieren nach. Auf GitHub Pages (`aufPages()`) fragt die App `/api/ablage` gar nicht erst ab (dort gibt es keine Ablage), die Konsole bleibt ohne 404.
- Einrichten Schritt für Schritt: Haupt-README, Abschnitt „Synchronisieren zwischen Geräten“.
- Die App liegt dann unter derselben Adresse wie die Server-Oberfläche. Sie setzt den Ort (`/mobil/`) vor jeden Speicher-Schlüssel, damit sich die beiden nichts teilen. Cookies setzt die Web-App nicht; Demo und Akzentfarbe liegen im Speicher des Browsers.
- Der Server schickt für `/mobil/` seine eigene Sicherheitsrichtlinie nicht mit; die Web-App bringt ihre mit (sie erlaubt WebAssembly für den Rechenkern).
- Geprüft: `tests/test_ablage.py`; `werkzeuge/pruefen/pruef_webapp.mjs http://127.0.0.1:<Port>/mobil` gegen einen lokalen Server (seit 20261117.0010 mit vier Prüfpunkten für das automatisches Synchronisieren in beide Richtungen: 25 in Ordnung; vorher 21 in Ordnung, danach lag die Datei der App in der Ablage, und der Server übernahm ihren Eintrag); einmal lesend gegen den eigenen Server geöffnet (App startet, Ablage antwortet). **Nicht geprüft:** echtes iPhone, die Richtung Server → App im Browser (nur als Unit-Test), längerer Betrieb.

## Synchronisieren mit Desktop und Android (seit 20261116.2300)
Unter *Synchronisieren → Mit anderen Geräten synchronisieren*: „Jetzt synchronisieren“, „Meine Sync-Datei speichern“ (in den gemeinsamen Cloud-Ordner legen) und „Datei eines anderen Geräts einlesen“. Schritt für Schritt: Haupt-README, Abschnitt „Synchronisieren zwischen Geräten“.
Technik: dieselbe Datei `abgleich-<Gerätekennung>.zsich` und dieselben Regeln wie in den anderen Fassungen (`app/daten/sync.py`). Neu sind nur zwei Adressen der Browser-Fassung: `GET api/abgleich/datei` und `POST api/abgleich/einlesen`.
Geprüft: Unit-Test mit zwei Geräten (`tests/test_browser.py`), `werkzeuge/pruefen/pruef_webapp.mjs` (eigene Datei entsteht, ist verschlüsselt, Karte zeigt beide Knöpfe). **Nicht geprüft:** am echten iPhone (Speichern in „Dateien“, Auswahl der Datei), und der Austausch mit einer echten Windows- oder Android-App über einen Cloud-Ordner.

## Grenzen
- **Die Daten liegen nur im Gerät.** Das Gerät darf den Speicher leeren: bei Platzmangel, über „Website-Daten löschen“, im Safari-Tab nach einigen Wochen ohne Besuch. Die App erinnert nach 60 Tagen ohne Sicherung (einstellbar), nicht mit eingerichtetem Synchronisieren. Ohne Sicherungsdatei sind die Daten dann weg.
- **Passwort weg = Sicherung nicht lesbar.**
- Synchronisieren mit anderen Geräten von Hand über Dateien (seit 20261116.2300, siehe „Synchronisieren“ unten) oder automatisch über ein eigenes GitHub-Repo (seit 17.11.2026, Haupt-README „GitHub als Speicherort“; die Anfrage geht aus dem Arbeitsfaden per `XMLHttpRequest` an `api.github.com`, die Richtlinie der Seite erlaubt nur diese eine fremde Adresse). Noch nicht mit einem echten Repo und echtem iPhone geprüft.
- Beim Start zeigt die Web-App sofort die geöffnete Seite so, wie du sie heute zuletzt gesehen hast, mit dem Band „Wird aktualisiert …“; Eingaben gehen erst, wenn der Rechenkern bereit ist.
- Beim ersten Start lädt die Oberfläche gleichzeitig mit dem Rechenkern (rund 0,4 s schneller, gemessen 18.11.2026). Beim Wiederbesuch bleibt der alte Weg.
- Der Rechenkern darf nur seine eigene Adresse und `api.github.com` erreichen. Das schützt vor versehentlichen Zielen, ist aber keine dichte Sperre.
- Misslingt ein Update der App, zeigt sie eine Leiste mit dem Hinweis.
- Nur ein Fenster gleichzeitig. Ein zweites meldet, dass die App schon offen ist.
- Das Dienst-Skript lagert Skripte, Rechenkern und Bilder nur ein, wenn ihre SHA-256-Summe zum Bau passt. Die Startseite ist ausgenommen: Virenschutz mit Web-Schutz (am Bau-PC Kaspersky) schreibt in HTML-Seiten hinein, die App ließe sich dort sonst nicht einrichten. Eingebettet in eine fremde Seite startet die App nicht.
- Die Programmdateien kommen von einer öffentlichen Adresse. Deren Betreiber sieht wie bei jeder Webseite die IP-Adresse, aber keine Eingaben.
- Pyodide 314.0.8 (seit 22.11.2026, vorher 0.29.5 mit dem nicht mehr gepflegten OpenSSL 1.1.1w; seit 30.11.2026 als eigener Bau, derzeit mit SQLite 3.55.0, die offizielle Fassung hat 3.39.0, eine neuere gibt es nicht) bringt Python 3.14.2 und kein OpenSSL mit. AES-256-GCM und die Schlüsselableitung (PBKDF2) rechnet die Web-App deshalb mit pycryptodome 3.23.0 aus dem Pyodide-Verzeichnis (BSD-2-Clause und gemeinfrei, ohne OpenSSL). Diese Ausnahme vom Grundsatz „nur Standardbibliothek“ gilt nur in der Web-App; die anderen Fassungen rechnen weiter mit OpenSSL. Die Ergebnisse sind bitgleich (Test `test_verschluesselung_in_pyodide_gleich_wie_mit_openssl` in `tests/test_groesse_web.py`). Die Web-App öffnet damit keine Verbindung. Seit 29.11.2026 lässt der Bau aus dem Paket die Teile weg, die die App nicht braucht (`web_bauen.paket_kuerzen`: öffentliche Schlüssel, Signaturen, Selbsttests und weitere Ordner aus `PAKET_WEGLASSEN`, dazu Typ-Hinweise); das Paket schrumpft von rund 1,1 MB auf 346 KB.

## Keine native iOS-App
Auf iPhone und iPad läuft immer diese Web-App (Entscheidung 18.11.2026). Eine native App bräuchte einen Mac zum Bauen und für den dauerhaften Betrieb das Apple Developer Program (99 USD im Jahr); kostenlos selbst signierte Apps laufen nur 7 Tage.

## Nicht geprüft
- Echtes iPhone und iPad: Safari, Start vom Home-Bildschirm, Speicher nach Wochen, Download und Teilen-Menü, Startbilder, Verhalten bei wenig Speicher.
- Firefox und Safari am Mac.
- Die veröffentlichte Adresse (GitHub Pages), solange sie nicht eingeschaltet ist.

- Apple-Geräte und die Windows-App: Ein direktes Synchronisieren ist nicht möglich (Safari spricht von einer https-Seite keine http-Adresse im Netz an). Empfohlen: Synchronisieren über den eigenen Server (iPhone mit …/mobil/, Windows-App mit der Adresse des Servers). Ohne Server: Die Windows-App gibt ihre Oberfläche im WLAN frei (Schalter „Diese Zeiterfassung am iPhone oder iPad bedienen“, QR-Code); das iPhone bedient dann den Rechner, ohne Synchronisieren. Sonst über Dateien.
