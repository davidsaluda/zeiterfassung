# Zeiterfassung als Web-App ohne Server (iPhone, iPad, jeder Browser)

Stand 16.11.2026. Diese Fassung ist der Weg aufs iPhone, solange es keine App aus dem App Store gibt.

| Was | Stand |
|-----|-------|
| Bauen (`werkzeuge/bauen/web_bauen.py`) | gebaut |
| Chrome am Rechner, als iPhone ausgegeben (`werkzeuge/pruefen/pruef_webapp.mjs`) | geprüft: 21 Punkte in Ordnung (16.11.2026). Heute hat das Skript 34 Prüfpunkte, gegen den eigenen Server 38 (gezählt 30.11.2026, nicht neu gelaufen) |
| Echtes iPhone oder iPad (Safari, Home-Bildschirm, Teilen-Menü) | **nicht geprüft** |
| Veröffentlicht (GitHub Pages) | vorbereitet, siehe „Veröffentlichen“ |

## Was das ist
Dieselbe Oberfläche und derselbe Rechenkern wie überall. Python läuft als WebAssembly (Pyodide) im Browser des Geräts.
Es gibt keinen Server, der Daten sieht. Die Datenbank liegt im Speicher des Browsers auf dem Gerät (IndexedDB).

- `web_start.py` reicht jede Anfrage der Oberfläche an den unveränderten Dienst der App weiter, ohne Netz und ohne Port.
- `kern.js` startet Python in einem eigenen Arbeitsfaden und speichert nach jeder Änderung.
- `buendel.js` und `buendel.css` enthalten die Skripte und Stile der Oberfläche als je ein Bündel (gebaut von `app/buendel.py`).
- `start.js` und `start.css` zeigen Startbild und Meldungen und melden das Dienst-Skript an.
- `sw.js` hält die Programmdateien im Gerät, sodass der Start ohne Internet geht. Es leitet `api/…` an den Rechenkern.
  - Beim Einlagern holt es höchstens 4 Dateien zugleich (seit 29.11.2026).
  - Fehlt dem Gerät ein Teil der App und gibt es kein Netz, zeigt es statt der Fehlerseite des Browsers eine feste Hinweisseite („Die App ist unvollständig im Gerät gespeichert und es gibt keine Verbindung. Bitte mit Internet verbinden und die Seite neu laden.“).
  - Netz-Abrufe haben ein Zeitlimit bis zur Antwort von 15 s. Der Download selbst darf länger dauern.
  - Lesen beim Rechenkern dauert höchstens 20 s.
  - Schreiben, Downloads (zum Beispiel das Jahres-PDF) und Anfragen haben 120 s. Das gilt auch, solange der Rechenkern noch lädt oder eine andere Anfrage (zum Beispiel einen Sync) abarbeitet.
- Der Start-Wächter in `start.js` meldet sich, wenn der Start nach 25 s nicht fertig ist (beim ersten Start nach dem Laden aus dem Netz erst nach 120 s, weil Rechenkern und App dann zum ersten Mal eingerichtet werden). Beim ersten Start, solange die App aus dem Netz lädt, erscheint nur „Neu laden“ mit dem Hinweis „Das Laden dauert länger als üblich“. Sonst lädt die Seite einmal je Sitzung selbst neu; hängt sie wieder, erscheint „Der Start dauert zu lange. Bitte neu laden.“ mit „Neu laden“.
- Stürzt der Rechenkern nach dem Start ab, lädt die Seite höchstens einmal je 30 s selbst neu (sonst blieben wartende Anfragen ohne Antwort). Passiert es gleich wieder, erscheint „Die App ist abgestürzt. Bitte neu laden.“ mit „Neu laden“, statt in einer Schleife neu zu laden. Nicht gespeicherte Eingaben gehen beim Neuladen verloren.
- Sync und Update-Prüfung beginnen erst nach dem ersten Zeichnen der Seite. Ohne Netz unterbleiben sie (`grundlage.js`).

## Bauen
```
python werkzeuge/bauen/web_bauen.py            # Ergebnis: dist/web
```
Maße beim letzten Messen am 29.11.2026 (mit dem Prüf-Bau am 01.12.2026 gleich): 59 Dateien, rund 17 MB, gepackt rund 9,1 MB. Die Seite lädt beim ersten Start rund 9 MB.
Seit 17.12.2026 ist die Obergrenze 9,65 MB gepackt (`GRENZE_GESAMT` in `tests/test_groesse_web.py`). Zuletzt gemessen wurden dort 9 544 045 Byte.

- Beim ersten Bau lädt das Skript die Pyodide-Pakete (Lock-Datei, pycryptodome) von GitHub und jsdelivr. Es prüft jede Datei gegen eine feste SHA-256-Summe.
- Den Kern (Python, SQLite) lädt es nicht. Er kommt aus einem eigenen Bau von Pyodide 314.0.8 mit SQLite 3.55.0 statt 3.39.0 von 2022 (`pyodide-core-314.0.8-sqlite-3.55.0.tar.bz2`).
  - Das Archiv muss in `build/` liegen oder dort, wohin die Umgebungsvariable `PYODIDE_EIGENER_KERN` zeigt.
  - Fehlt es oder stimmt die Summe nicht, bricht der Bau ab.
- Selbst bauen: Starte `werkzeuge/bauen/pyodide_sqlite_bauen.sh` in einer eigenen Ubuntu-24.04-Distro unter WSL. Das dauert lange und ist auf 4 Kerne gedrosselt.
  - Eine Änderung an Pyodide ist nur der Patch `werkzeuge/bauen/pyodide_sqlite.patch`.
  - Die SHA-256 des Archivs steht in `web_bauen.EIGENER_KERN`. Wer selbst baut, trägt seine eigene ein.
- Danach liegt Pyodide in `build/pyodide-<Version>`, und der Bau braucht kein Netz mehr. Die fertige Seite lädt nur von ihrer eigenen Adresse.

## Lokal ansehen und prüfen
```
python -m http.server 8766 --bind 127.0.0.1 --directory dist/web
node werkzeuge/pruefen/pruef_webapp.mjs          # braucht Node ab 22 und Chrome oder Edge
```
Öffne dann `http://127.0.0.1:8766` im Browser. Den Selbsttest der Rechenregeln startest du mit `http://127.0.0.1:8766/?selbsttest`.

`werkzeuge/pruefen/pruef_webapp.mjs` prüft:
- den Start,
- die Bänder „Als App ablegen“, „Noch nie gesichert“ und „Seit 61 Tagen nicht gesichert“,
- den Hilfe-Eintrag,
- die verschlüsselte Sicherung als Datei und zurück (auch mit falschem Passwort),
- die Daten nach einem Neustart,
- dass bei 375 bis 1280 px nichts überläuft.

Zum Band „Nicht gesichert“:
- Es kommt nur in der Web-App, ab 60 Tagen, und nicht mit eingerichtetem Synchronisieren.
- Die Kachel „Zu tun“ des Live-Stands warnt davon getrennt: gelb ab 60 Tagen, rot ab dem Größeren aus 180 Tagen und dem Dreifachen der Einstellung.

## Veröffentlichen (GitHub Pages)
`werkzeuge/bauen/weitergabe_bauen.py` baut die Web-App frisch als Ordner `docs` in die Weitergabe-Kopie. Das geht ohne Netz, aus dem Pyodide-Lager des ersten Baus.

Schalte Pages einmal im GitHub-Konto ein (das kann nur der Besitzer des Kontos):
1. Öffne das Repository, dann **Settings → Pages**.
2. Wähle unter „Build and deployment“ als Source **Deploy from a branch**, als Branch **main**, als Ordner **/docs**. Speichere.
3. Nach ein bis zwei Minuten steht die Adresse oben auf der Seite (`https://<Konto>.github.io/<Repository>/`).
   - Beim öffentlichen App-Repo ist das `https://davidsaluda.github.io/zeiterfassung-app/`.
   - `release.py` prüft nach dem Push, dass sie antwortet.

**Quelltext privat, App öffentlich.**
- GitHub Pages braucht bei kostenlosen Konten ein öffentliches Repo.
- `python werkzeuge/bauen/weitergabe_bauen.py --app <Ordner>` baut dafür ein eigenes Repo. Es enthält nur `docs/` (die fertige Web-App) und `README.md` (die Anleitung `APP-REPO.md`). Schalte dort Pages wie oben ein.
- Die gepackte App (`docs/app.zip`) enthält den Python-Code der App, aber keine Daten.
- Zeiten und Sync-Dateien kommen nie in dieses Repo. Das Synchronisieren läuft über ein zweites, privates Repo, das jede Person selbst anlegt.

**Datenschutzerklärung (seit 23.11.2026).**
- `mobil/web/datenschutz.html` kommt nur ins App-Repo (`docs/datenschutz.html`, `weitergabe_bauen.py`), nicht in `dist/web`.
- Sie nennt GitHub als Hoster. Dieselbe Web-App vom eigenen Server (`…/mobil/`) braucht sie nicht.
- Die Fußzeile zeigt in jeder Fassung „Über die App · Datenschutz“. Auf `*.github.io` führt „Datenschutz“ zu dieser Seite, sonst zum Hilfe-Eintrag.
- Das Dienst-Skript lagert die Seite nicht ein. Der Browser holt sie aus dem Netz.

**Wichtig, eigene Adresse.**
- Alle GitHub-Pages-Seiten eines Kontos teilen sich im Browser einen Speicher (`<Konto>.github.io`).
- Eine zweite Seite desselben Kontos könnte die Zeitdaten lesen.
- Betreibe deshalb auf diesem Konto keine weitere Pages-Seite. Oder gib der App eine eigene Adresse (Custom Domain) oder ein eigenes Konto.

Jede neue Version kommt mit dem nächsten Push von selbst dorthin. Geöffnete Apps zeigen dann „Neue Version bereit“. Die neue Version wartet, bis du „Neu laden“ tippst oder die App neu startest.

## Am iPhone einrichten
1. Öffne die Adresse in **Safari** (nicht im privaten Modus).
2. Tippe auf **Teilen**. Es steht unten, bei neueren iOS-Versionen auch im Menü „…“. Tippe dann auf **„Zum Home-Bildschirm“** und auf **„Hinzufügen“**.
3. Starte die App ab jetzt nur über das Symbol und trage erst dort ein.
   - Die App vom Home-Bildschirm hat einen eigenen Speicher, getrennt von Safari. Im Browser liegen andere Daten als in der App vom Home-Bildschirm.
   - Exporte und Sicherungen teilst du dort über das Teilen-Menü.
   - Hat das Gerät kein Teilen-Menü für Dateien, zeigt die App diese Meldung: „Dieses Gerät kann aus dieser Ansicht keine Dateien weitergeben. Speichern geht hier deshalb nicht.“ Mehr steht nicht dahinter, denn der Speicher der App vom Home-Bildschirm ist vom Browser getrennt.
4. Lege unter *Sicherung* ein Passwort fest und tippe auf „Sicherung erstellen“. Lege die Datei mit „In Dateien sichern“ ab, zum Beispiel in iCloud Drive.

## Vom eigenen Server ausliefern, mit automatischem Synchronisieren (seit 20261116.2400)
Liegt der Bau (`dist/web`) als Ordner `webapp` neben `server.py`, liefert der eigene Server die Web-App unter `…/mobil/` aus.
Von dort geladen synchronisiert die App selbst mit der Ablage dieses Servers (`../api/ablage`):
- beim Öffnen,
- alle 10 Minuten,
- wenn sie in den Vordergrund kommt,
- mit „Jetzt synchronisieren“.

So läuft es im Einzelnen:
- Eigene Änderungen gehen 5 Sekunden danach hinaus. Wird die App verborgen, gehen sie sofort hinaus.
- Wartet nach einem Fehlschlag gerade ein Wiederholversuch (nach 1, 5 und 15 Minuten), stößt eine Änderung keinen eigenen Sync an: Sie geht mit dem nächsten Versuch hinaus. „Jetzt synchronisieren“, die Rückkehr in die App, „online“ und das Verbergen der Seite synchronisieren immer sofort. Antwortet GitHub nicht, hält das die App nicht mehr an: Vor jeder Anfrage, die mit GitHub spricht, fragt `kern.js` im Hintergrund bei `api.github.com` nach (ohne Token und Daten, höchstens 8 Sekunden, jede HTTP-Antwort gilt als erreichbar, eine gelungene Prüfung 60 Sekunden). Bleibt die Antwort aus, scheitert der Sync sofort mit derselben Meldung wie ohne Verbindung. Bricht GitHub erst mitten im Sync weg, gilt die Frist von 15 Sekunden weiter.
- Sichtbar wartet die App auf neue Dateien in der Ablage (`../api/ablage/warten`, Sofort-Sync) und gleicht sofort ab.
- Klappt das nicht, sieht sie alle 90 Sekunden in die Liste der Ablage.
- Ohne Verbindung läuft sie weiter und holt das Synchronisieren nach.
- Auf GitHub Pages (`aufPages()`) fragt die App `/api/ablage` gar nicht erst ab, weil es dort keine Ablage gibt. Die Konsole bleibt ohne 404.

Weiteres:
- Einrichten Schritt für Schritt: Haupt-README, Abschnitt „Synchronisieren zwischen Geräten“.
- Die App liegt dann unter derselben Adresse wie die Server-Oberfläche. Sie setzt den Ort (`/mobil/`) vor jeden Speicher-Schlüssel, damit sich die beiden nichts teilen.
- Cookies setzt die Web-App nicht. Demo und Akzentfarbe liegen im Speicher des Browsers.
- Der Server schickt für `/mobil/` seine eigene Sicherheitsrichtlinie nicht mit. Die Web-App bringt ihre mit (sie erlaubt WebAssembly für den Rechenkern).
- Geprüft: `tests/test_ablage.py`.
  - Dazu `werkzeuge/pruefen/pruef_webapp.mjs http://127.0.0.1:<Port>/mobil` gegen einen lokalen Server. Seit 20261117.0010 hat es vier Prüfpunkte für das automatische Synchronisieren in beide Richtungen: 25 in Ordnung. Vorher waren es 21 in Ordnung. Danach lag die Datei der App in der Ablage, und der Server übernahm ihren Eintrag.
  - Einmal lesend gegen den eigenen Server geöffnet (App startet, Ablage antwortet).
- **Nicht geprüft:** echtes iPhone, die Richtung Server → App im Browser (nur als Unit-Test), längerer Betrieb.

## Synchronisieren mit Desktop und Android (seit 20261116.2300)
Unter *Synchronisieren → Mit anderen Geräten synchronisieren* gibt es drei Knöpfe:
- „Jetzt synchronisieren“,
- „Meine Sync-Datei speichern“ (lege sie in den gemeinsamen Cloud-Ordner),
- „Datei eines anderen Geräts einlesen“.

Schritt für Schritt: Haupt-README, Abschnitt „Synchronisieren zwischen Geräten“.

Technik: Es gilt dieselbe Datei `abgleich-<Gerätekennung>.zsich` und dieselben Regeln wie in den anderen Fassungen (`app/daten/sync.py`). Neu sind nur zwei Adressen der Browser-Fassung: `GET api/abgleich/datei` und `POST api/abgleich/einlesen`.

Geprüft: Unit-Test mit zwei Geräten (`tests/test_browser.py`) und `werkzeuge/pruefen/pruef_webapp.mjs` (eigene Datei entsteht, ist verschlüsselt, Kachel zeigt beide Knöpfe).
**Nicht geprüft:** am echten iPhone (Speichern in „Dateien“, Auswahl der Datei) und der Austausch mit einer echten Windows- oder Android-App über einen Cloud-Ordner.

## Grenzen
- **Die Daten liegen nur im Gerät.**
  - Das Gerät darf den Speicher leeren: bei Platzmangel, über „Website-Daten löschen“, im Safari-Tab nach einigen Wochen ohne Besuch.
  - Die App erinnert nach 60 Tagen ohne Sicherung (einstellbar). Mit eingerichtetem Synchronisieren erinnert sie nicht.
  - Ohne Sicherungsdatei sind die Daten dann weg.
  - Reißt die Verbindung zum Speicher ab (Browser räumt auf, am iPhone nach dem Hintergrund), öffnet der Rechenkern sie beim nächsten Speichern einmal neu. Ist der Speicher voll, startet die App trotzdem; erst das Speichern meldet es (Antwort 507, die Eingabe geht nicht verloren).
- **Passwort weg = Sicherung nicht lesbar.**
- Synchronisieren mit anderen Geräten geht auf zwei Wegen.
  - Von Hand über Dateien (seit 20261116.2300, siehe „Synchronisieren“ oben).
  - Automatisch über ein eigenes GitHub-Repo (seit 17.11.2026, Haupt-README „GitHub als Speicherort“). Die Anfrage geht aus dem Arbeitsfaden per `XMLHttpRequest` an `api.github.com`. Die Richtlinie der Seite erlaubt nur diese eine fremde Adresse.
  - Noch nicht mit einem echten Repo und echtem iPhone geprüft.
- Beim Start zeigt die Web-App sofort die geöffnete Seite so, wie du sie heute zuletzt gesehen hast, mit dem Band „Wird aktualisiert …“. Eingaben gehen erst, wenn der Rechenkern bereit ist.
- Beim ersten Start lädt die Oberfläche gleichzeitig mit dem Rechenkern (rund 0,4 s schneller, gemessen 18.11.2026). Beim Wiederbesuch bleibt der alte Weg.
- Der Rechenkern darf nur seine eigene Adresse und `api.github.com` erreichen. Das schützt vor versehentlichen Zielen, ist aber keine dichte Sperre.
- Misslingt ein Update der App, zeigt sie eine Leiste mit dem Hinweis.
- Es geht nur ein Fenster gleichzeitig. Ein zweites meldet, dass die App schon offen ist.
- Das Dienst-Skript lagert Skripte, Rechenkern und Bilder nur ein, wenn ihre SHA-256-Summe zum Bau passt.
  - Die Startseite ist ausgenommen. Virenschutz mit Web-Schutz (am Bau-Rechner Kaspersky) schreibt in HTML-Seiten hinein. Die App ließe sich dort sonst nicht einrichten.
  - Eingebettet in eine fremde Seite startet die App nicht.
- Die Programmdateien kommen von einer öffentlichen Adresse. Deren Betreiber sieht wie bei jeder Webseite die IP-Adresse, aber keine Eingaben.
- Pyodide 314.0.8 (seit 22.11.2026) bringt Python 3.14.2 und kein OpenSSL mit.
  - Vorher galt 0.29.5 mit dem nicht mehr gepflegten OpenSSL 1.1.1w.
  - Seit 30.11.2026 ist es ein eigener Bau, derzeit mit SQLite 3.55.0, die offizielle Fassung hat 3.39.0 (eine neuere gibt es nicht).
  - AES-256-GCM und die Schlüsselableitung (PBKDF2) rechnet die Web-App deshalb mit pycryptodome 3.23.0 aus dem Pyodide-Verzeichnis (BSD-2-Clause und gemeinfrei, ohne OpenSSL).
  - Diese Ausnahme vom Grundsatz „nur Standardbibliothek“ gilt nur in der Web-App. Die anderen Fassungen rechnen weiter mit OpenSSL.
  - Die Ergebnisse sind bitgleich (Test `test_verschluesselung_in_pyodide_gleich_wie_mit_openssl` in `tests/test_groesse_web.py`). Die Web-App öffnet damit keine Verbindung.
  - Seit 29.11.2026 lässt der Bau aus dem Paket die Teile weg, die die App nicht braucht (`web_bauen.paket_kuerzen`): öffentliche Schlüssel, Signaturen, Selbsttests und weitere Ordner aus `PAKET_WEGLASSEN`, dazu Typ-Hinweise. Das Paket schrumpft von rund 1,1 MB auf 346 KB.

## Keine native iOS-App
Auf iPhone und iPad läuft immer diese Web-App (Entscheidung 18.11.2026).
Eine native App bräuchte einen Mac zum Bauen und für den dauerhaften Betrieb das Apple Developer Program (99 USD im Jahr). Kostenlos selbst signierte Apps laufen nur 7 Tage.

## Nicht geprüft
- Echtes iPhone und iPad: Safari, Start vom Home-Bildschirm, Speicher nach Wochen, Download und Teilen-Menü, Startbilder, Verhalten bei wenig Speicher.
- Firefox und Safari am Mac.
- Die veröffentlichte Adresse (GitHub Pages), solange sie nicht eingeschaltet ist.
- Apple-Geräte und die Windows-App: Ein direktes Synchronisieren ist nicht möglich. Safari spricht von einer https-Seite keine http-Adresse im Netz an.
  - Empfohlen ist das Synchronisieren über den eigenen Server (iPhone mit …/mobil/, Windows-App mit der Adresse des Servers).
  - Ohne Server gibt die Windows-App ihre Oberfläche im WLAN frei (Schalter „Diese Zeiterfassung am iPhone oder iPad bedienen“, QR-Code). Das iPhone bedient dann den Rechner, ohne Synchronisieren.
  - Sonst geht es über Dateien.
