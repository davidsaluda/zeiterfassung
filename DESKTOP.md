# Zeiterfassung als Windows-App (portabel) mit Synchronisieren zum Handy

Version 20261228.0540 (seit 22.11.2026 ein Ordner mit `Zeiterfassung.exe`, weitergegeben als Zip). Entwurf mit Empfehlung, Alternativen und Begründung. Das Synchronisieren ist im Code fertig und getestet
(`app/daten/sync.py`, `tests/test_sync.py`). Die portable Fassung für Windows ist gebaut und geprüft, siehe „Bauen und Stand“ unten.

## Ziel
- Dieselbe App wie im Browser, aber lokal: Doppelklick, kein Admin-Recht, keine Anmeldung, keine Installation.
- Ein Ordner `Zeiterfassung\` mit `Zeiterfassung.exe` und `_internal`, ausgeliefert als Zip.
- Update: Seit dem Auftrag 08.12.2026 aktualisiert sich die App selbst (siehe „Update“ unten). Von Hand geht es so:
  1. App beenden.
  2. Das Zip in einen neuen eigenen Ordner entpacken (nicht auf einen USB-Stick oder einen fremd beschreibbaren Ordner).
  3. Den alten Ordner löschen.
- Daten und Zugangsdaten liegen versteckt im Benutzerprofil (`%LOCALAPPDATA%\Zeiterfassung`) und bleiben erhalten. Im Ordner der App entsteht nichts (seit 17.11.2026 nachmittags, Wunsch).
- Synchronisieren mit dem Handy ohne eigenen Server und ohne fremde Dienste.

**Stand 17.11.2026 (Entscheidung):** Die Windows-App zeigt die Oberfläche im **eigenen App-Fenster** (pywebview 6.2.1 mit WebView2; `desktop.app_fenster`).
- Das ist die einzige Zusatzbibliothek. Sie steckt nur in `Zeiterfassung.exe`.
- Lässt sich das Fenster nicht öffnen, gilt der Weg unten (Browserfenster) als Rückfall.
- Seitdem ist auch `ssl` im Paket. Ohne ssl konnte die gebaute Datei nicht mit GitHub synchronisieren (https).
- Der Speicher des Fensters heißt `fenster-app` und liegt im Datenordner.
- Ein zweiter Start legt die Datei `zeigen` an. Das laufende Fenster kommt dann nach vorn.

**Nur Windows (seit 19.11.2026, Auftrag):** Das Programm für den Rechner gibt es nur für Windows (Windows-App). Auf anderen Systemen endet `app/desktop.py` mit einer Meldung (`NUR_WINDOWS`); dort gilt die Web-App im Browser. Die Windows-App ist unter Windows 11 geprüft; unter Windows 10 ist sie ungeprüft.

## Rückfall (früher Empfehlung): lokaler Dienst und Fenster des vorhandenen Browsers
Die App bleibt der Python-Dienst aus `app/server.py` mit der Oberfläche in `app/web/`. Dazu kommt ein kleiner Starter (`app/desktop.py`):

1. Datenordner festlegen:
   - Es gilt `HO_DATEN`. Sonst gilt bei der gebauten Datei `%LOCALAPPDATA%\Zeiterfassung`. Ist `LOCALAPPDATA` nicht gesetzt, gilt `AppData\Local\Zeiterfassung` im Benutzerordner. Aus dem Quelltext gestartet gilt `daten/` im Projektordner.
   - Ein Ordner `daten` einer älteren Fassung neben der Datei zieht beim ersten Start dorthin um, aber nur, wenn darin die Datenbank und sonst nur Dateien der App liegen.
   - Sonst bleibt er liegen. Er gilt nur, wenn in ihm die Datenbank liegt und im Profil noch keine.
   - `HO_PLATTFORM=desktop`.
2. Dienst nur auf `127.0.0.1` starten, auf einem festen Port je Datenordner (seit 12.12.2026):
   - Zuerst gilt der gemerkte Port (Datei `anschluss` im Datenordner), sonst 8796. Nie gilt 8793 oder 8794, die Ports der Freigaben.
   - Gemerkt wird der Port des ersten Starts. Ist er später belegt, läuft die App nur dieses Mal auf einem freien Port. Beim nächsten Start kehrt sie zurück.
   - Grund: Der Speicher des Fensters (etwa „Zu tun“ › „Ausblenden“ › „Nicht mehr zeigen“) gilt je Adresse samt Port. Mit einem neuen Port je Start war er nach jedem Neustart leer.
   - Der Dienst startet seit 30.11.2026 gleich nach dem Anlegen des Fensters, parallel zum Hochfahren von WebView2. Aus dem Quelltext gemessen: `laeuft.json` nach 0,40 s statt 1,25 s im Median. Das Fenster erscheint unverändert nach etwa 1,5 s. Die gebaute exe ist nicht gemessen.
   - `HO_HOSTS` lässt nur diese Adresse zu (Schutz vor fremden Webseiten, die auf den eigenen Rechner zeigen).
3. Das eigene App-Fenster (pywebview) öffnet seit 12.12.2026 so groß, dass der Live-Stand alle drei Kacheln (Heute, Woche, Gleitzeit) nebeneinander zeigt: 1229 × 860 logische Pixel.
   - Die Breite setzt sich zusammen aus: Stufe 860 px aus `seiten/start.css`, Seitenleiste und Ränder, Rinne des Scrollbalkens, Fensterrahmen und 8 px Reserve für das Runden bei 125 % und 150 %.
   - Das Fenster ist nie größer als die Arbeitsfläche des Bildschirms ohne Taskleiste und steht in deren Mitte (`desktop.startgroesse`).
   - Zieht die Person das Fenster auf eine andere Größe, merkt die App sie beim Schließen (`fenster.json` im Datenordner). Die unveränderte Startgröße wird nicht gemerkt. Beim nächsten Start öffnet das Fenster so, außer die Größe ist kleiner als die frühere Vorgabe 1180 × 860.
   - Gemessen wird am Hauptbildschirm. Startlage, Mitte und Arbeitsfläche beziehen sich nur auf ihn. Ein Fenster, das auf einem größeren zweiten Bildschirm größer gezogen wird als dessen Arbeitsfläche, gilt als maximiert und wird nicht gemerkt.
   - Gibt es kein eigenes App-Fenster, öffnet die App die Oberfläche im vorhandenen Browser:
     - wenn möglich als eigenes Fenster ohne Adresszeile (Edge oder Chrome mit `--app=`),
     - mit Firefox als gewöhnliches Fenster im eigenen Profil,
     - sonst als Tab.
   - Sind mehrere Browser da, fragt die App einmal nach dem bevorzugten. Du änderst ihn unter *Einstellungen → Aussehen*, „Browser für das Fenster der App“.
4. Läuft die App schon (Datei `laeuft.json` im Datenordner mit Port und Prozess), öffnet der zweite Doppelklick nur das Fenster.
5. Beenden:
   - Das Fenster hat ein eigenes Browser-Profil im Datenordner (`fenster`). Schließt die Person das letzte Fenster, endet dieser Browser-Prozess und mit ihm der Dienst.
   - Zusätzlich gibt es „App beenden“ in der Fußzeile. Das ist nötig, wenn nur ein gewöhnlicher Tab geöffnet werden konnte.
   - Davor fragt die App nach („Die Zeiterfassung beenden?“). Mit „Nicht mehr fragen“ oder dem Schalter unter *Einstellungen → Aussehen* entfällt die Frage. Sie gilt je Gerät und auch fürs Abmelden.

Verpackt wird das mit PyInstaller als Ordner `Zeiterfassung\` mit `Zeiterfassung.exe` und `_internal\` darin (onedir, seit 22.11.2026), weitergegeben als `Zeiterfassung-Windows.zip`.
Von 20261116.1550 bis 22.11.2026 war es eine einzige Datei (onefile). Sie packte sich bei jedem Start 22,7 MB in einen neuen Temp-Ordner aus: 0,7 bis 1,1 s, unter Last bis 6 s (Messung vom 22.11.2026).
Dazu öffnet das App-Fenster sofort mit einer Ladeseite, der Dienst startet parallel. Zur Laufzeit bleibt es bei der Python-Standardbibliothek. PyInstaller ist nur ein Bauwerkzeug.

**Warum so:** kein zweiter Code für die Oberfläche, dieselben Tests, dieselben Rechenregeln. Jede Verbesserung der Web-App ist sofort auch in der Windows-App. Kein Installationsprogramm, kein Eintrag in der Registrierung, kein Admin-Recht.

## Alternativen
| Weg | Vorteil | Nachteil | Urteil |
|-----|---------|----------|--------|
| PyInstaller-Datei und Browserfenster (Empfehlung) | nur Standardbibliothek zur Laufzeit, klein (11,57 MB, Bau 21.11.2026; vorher 15,53 MB), dieselbe App | braucht einen Browser auf dem Rechner (unter Windows immer vorhanden: Edge) | bis 17.11.2026 die Wahl, heute der Rückfall |
| Python „embeddable“ und Startdatei `.cmd` | gar kein Bauwerkzeug, alles Quelltext | schwarzes Fenster beim Start, keine `.exe` mit Symbol, nur Windows | als Notlösung dokumentiert |
| pywebview (eigenes Fenster über WebView2) | echtes App-Fenster, kein Browser sichtbar | Zusatzpaket zur Laufzeit, WebView2 muss vorhanden sein | genommen seit 17.11.2026 (siehe oben) |
| Electron oder Tauri | bekanntes Gerüst, eigene Fenster, Auto-Update möglich | 100 MB und mehr bzw. Rust-Werkzeugkette, zweite Laufzeit neben Python | zu schwer für diese App |
| Oberfläche neu als natives Programm | kein Browser | alles doppelt bauen und testen | ausgeschlossen |

## Der Ordner der App und der Datenordner (Ordner seit 22.11.2026, Datenordner seit 20261116.1550)
```
Zeiterfassung\Zeiterfassung.exe   Starter; im selben Ordner liegt _internal\ (Python, Bibliotheken, Oberfläche). Beides gehört zusammen.
%LOCALAPPDATA%\Zeiterfassung\    entsteht beim ersten Start: zeiterfassung.db, geraet.json, sicherung/, fenster/
```
- Nicht mehr tragbar: Ein Ordner `daten` neben der Datei (Fassungen 20261117.1201 bis .1422) wird beim ersten Start ins Profil verschoben; ein älterer Stand dort bleibt als `Zeiterfassung-vor-umzug-<Zeit>` liegen. Grund: Startet die Datei jedes Mal aus einem anderen Ordner (Download, entpacktes Zip), begann sie mit leerem Ordner und vergaß Passwort und GitHub-Zugang.
- Bis 20261116.1200 war es ein Ordner mit `_internal/` und `daten/` neben dem Programm. Seit 22.11.2026 wieder ein Ordner, die Daten bleiben aber im Profil.
- **Update:** Die App lädt eine neuere Version selbst und tauscht den Ordner beim nächsten Start.
  - Ab Werk ist das an. Abschalten kannst du es unter *Einstellungen → Über die App → Neue Version*. Den Ablauf beschreibt „Keine Telemetrie“ unten.
  - Dort fragt „Jetzt auf Update prüfen“ sofort nach, höchstens einmal je Minute. Es geht nicht über die Freigabe auf Port 8794.
  - Die Fassungen 20261206.2055 und älter haben das noch nicht. Das erste Update darauf und jedes Update mit ausgeschaltetem Selbst-Update geht von Hand:
    1. App beenden.
    2. `Zeiterfassung-Windows.zip` in einen **neuen** Ordner entpacken und dort `Zeiterfassung.exe` starten.
    3. Den alten Ordner danach löschen.
  - Entpacke nicht über den alten Ordner. Dateien, die es in der neuen Fassung nicht mehr gibt, blieben sonst in `_internal\` liegen. Die App läuft trotzdem, aber mit Resten.
  - Zur Sicherheit liefert der Dienst nur Dateien aus `_internal\web-dateien.txt` (die Liste des Baus) und antwortet auf alles andere mit 404. Reste eines alten Ordners erreicht so niemand.
  - Die Daten liegen nicht im Ordner der App. Sie bleiben bei jedem Update erhalten.
  - Wer von der Einzeldatei kommt: Lösche die alte `Zeiterfassung.exe` und lass Verknüpfungen auf die neue zeigen.
- **Zip aus dem Internet (Mark of the Web):** Windows markiert entpackte Dateien mit dem Stream `Zone.Identifier`.
  - .NET (pythonnet für das App-Fenster) lädt solche DLLs nicht. Dann käme statt des App-Fensters der Browser.
  - Die gebaute App entfernt die Markierung ihrer eigenen Dateien unter `_internal` bei jedem Start vor dem Laden der Anzeige (`desktop.eigene_markierung_entfernen`, rund 0,1 s, nur innerhalb von `sys._MEIPASS`).
  - Klappt das nicht (schreibgeschützter Ordner), steht es im `protokoll.txt`.
  - Notweg: **Rechtsklick auf die Zip > Eigenschaften > Zulassen** vor dem Entpacken.
  - Das App-Fenster braucht diese Entfernung. Ohne sie öffnet sich der Browser.
- `fenster` ist das Browser-Profil des App-Fensters (rund 30 MB, merkt sich Design und Farbe). Es darf jederzeit gelöscht werden.
- Sicherung im Datenordner (`sicherung/`): Die Windows-App legt sie beim Start an, wenn die von heute fehlt, und am neuen Tag, wenn sie über Mitternacht offen bleibt (seit 27.12.2026; ein Schloss verhindert zwei Kopien zugleich). Beim Start und nach jeder Sicherung spielt die App die jüngste Sicherung zur Probe in eine Wegwerf-Datenbank ein; das Ergebnis steht unter *Sicherung* als „Letzte Probe der Sicherung“, eine gescheiterte Probe auch in „Zu tun“.
- Umzug auf einen anderen Rechner: in der App „Sicherung herunterladen“ und auf dem neuen Rechner „Wiederherstellen“ (oder den Datenordner kopieren).
- `geraet.json` enthält die Kennung des Geräts und, wenn ein Passwort gesetzt ist, den daraus abgeleiteten Schlüssel für das Synchronisieren. Wer den Ordner weitergibt, gibt damit auch den Zugang zu den Sync-Dateien weiter.

## Synchronisieren Handy ↔ Desktop

Ältere Fassungen (bis Version 20261118.1825) können nicht mehr in die Ablage schreiben: alle Geräte aktualisieren.

Übersicht über alle Fassungen und die Schritte zum Einrichten: `WEITERGABE.md` (in der GitHub-Kopie die `README.md`), Abschnitt „Synchronisieren zwischen Geräten“.
- Seit 20261116.2300 nimmt auch die Web-App ohne Server (iPhone) teil, dort von Hand über Dateien.
- Seit 20261116.2400 kann der eigene Server der Speicherort sein. Trage in der Sync-Kachel der Windows-App die Adresse des Servers ein (`sicherung.NetzZiel`, Ablage `/api/ablage`).
- Ordner und Server lassen sich zugleich nutzen. Ist der Server gerade nicht erreichbar, ist das kein Fehler.
- Steht vor dem Server eine Anmeldung (Fassung Server (Docker) mit Anmeldedienst seit 18.11.2026), ist die Ablage ohne Anmeldung gesperrt (Antwort 401). Die Windows-App meldet sich dann in der Kachel „Synchronisieren“ bei „Eigener Server als Speicherort“ einmal mit Benutzername und Passwort an. Danach gleicht sie mit ihrem Geräte-Schlüssel ab (`/anmeldedienst/geraet`, Einzelheiten `anmeldedienst/README.md`, Abschnitt „Geräte“).

Koppeln per Code: „Synchronisieren → Geräte koppeln“. Am einfachsten geht es so:
1. Tippe auf einem Gerät (Windows oder Android) unter „Synchronisieren“ bei „Geräte koppeln“ auf „Code anzeigen“.
2. Gib auf dem anderen Gerät den Code (16 Zeichen) ein und tippe „Koppeln“.

Adresse und Passwort muss niemand tippen. Beide Geräte müssen im selben WLAN oder VPN sein. Der Code gilt fünf Minuten und für ein Gerät. Gleich danach haben beide Geräte die Daten des anderen. Bevor ein Gerät Einträge anderer Geräte übernimmt, sichert es seinen eigenen Stand. „App beenden“ steht in der Fußzeile und ganz unten im Menü.

Oberfläche fürs iPhone freigeben (seit 16.11.2026): Schalter „Diese Zeiterfassung am iPhone oder iPad bedienen“ in der Sync-Kachel.
- `anschluesse.oberflaeche_schalten` öffnet einen dritten Port (`OBERFLAECHE_PORT = 8794`, alle Netzkarten) mit derselben Oberfläche und denselben Daten.
- Zugang nur mit einem Geheimnis (128 Bit, `geraet.json`: `oberflaeche_zugang`). Es steckt im QR-Code (`http://<IP>:8794/?z=…`).
  - Nur genau `GET /?z=<Geheimnis>` meldet an und antwortet mit 303 und Cookie.
  - Andere Pfade oder Parameter wie `?zugang=` geben 403.
- Das Geheimnis gilt einmal und 10 Minuten (`HANDY_CODE_DAUER`). Das Handy tauscht es gegen ein eigenes Geräte-Cookie. In `geraet.json` steht nur dessen SHA-256 (`oberflaeche_handys`), dazu Adresse und Port des Einlösens. Nur dort gilt es.
- Das Cookie gilt 7 Tage nach der letzten Nutzung (gleitend, höchstens einmal am Tag neu gesetzt). Spätestens 30 Tage nach dem Scannen läuft es ab (`HANDY_HOECHSTDAUER`). Danach koppelst du neu. Es sind höchstens 10 Handys möglich (`HANDYS_MAX`), das am längsten unbenutzte fällt weg.
- Die Sync-Kachel zeigt „Verbundene Handys“ und meldet jedes einzeln ab.
- Der Port nimmt nur IP-Adressen an.
- Seit 16.12.2026 nimmt er höchstens 32 Verbindungen an, 8 je Adresse. Die erste Anfrage muss ihren Kopf binnen 10 Sekunden schicken (README, „Sicherheit Welle 2“).
- Jedes Aus- und Einschalten erzeugt ein neues Geheimnis.
- Auf diesem Port (`Handler.fern`) gibt es kein „App beenden“, keine Browserwahl und keine Einrichtung des Synchronisierens.
- Die Verbindung ist nicht verschlüsselt. Nutze sie nur im eigenen WLAN oder VPN.
- Nach einem Neustart der App ist die Freigabe wieder an, wenn sie es vorher war.
- Seit 20261119.0650 (Entscheidung) gehen „Wiederherstellen“ und „Werkseinstellungen“ über diesen Port nicht mehr (403, Kacheln ausgeblendet). Alles ersetzen oder löschen geht nur am Rechner.
- Seit 16.12.2026 gibt es über diesen Port auch keinen Download der Datenbank mehr. `GET /api/sicherung` und `/api/sicherung/davor/*` ergeben 403. Statt des Knopfs steht ein Hinweis. Sicherungsdateien lädst du am Rechner.
- Test: `tests/test_ablage.py`, `test_7_oberflaeche_fuers_handy`.
- Nicht geprüft: echtes iPhone (Kamera, Safari, „Zum Home-Bildschirm“), Windows-Firewall-Abfrage.
- Grenze des Vertrauens: Wer Passwort und Ordner hat, kann mit eigenen Dateien Einträge auf allen Geräten ändern oder löschen. Die Tagessicherung jedes Geräts fängt das ab.
### (a) Standard: verschlüsselte Dateien im eigenen Cloud-Ordner
Jedes Gerät legt seinen ganzen Stand als **eine** verschlüsselte Datei `abgleich-<Gerätekennung>.zsich` in denselben Ordner (iCloud Drive, Google Drive oder ein anderer Ordner, den die Person selbst synchronisiert) und liest die Dateien der anderen Geräte. Im verschlüsselten Inhalt steht seit 01.12.2026 auch das Feld `angaben` (Name des Geräts, Fassung, grob das Gerät), aus dem die Liste der Geräte entsteht; im Dateinamen steht davon nichts, eine Seriennummer oder IP-Adresse nie.
Die App öffnet dabei keine Verbindung. Das Hoch- und Herunterladen erledigt das Programm des Cloud-Anbieters. Umschlag und Verschlüsselung sind dieselben wie bei der Handy-Sicherung (`app/daten/sicherung.py`, Format `.zsich` Version 2 mit AES-256-GCM, Art `abgleich`). Alle Geräte brauchen dafür eine App ab 20261116.0700. Eine ältere App meldet bei Dateien im neuen Format „ungültig“ und übernimmt nichts. Die neuere liest auch das alte Format.

- Einrichten in der Windows-App: unter *Synchronisieren → Cloud-Ordner* den Ordner eintragen und ein Passwort festlegen. Ein neu eingetragener Ordner schaltet „Automatisch synchronisieren“ ein, wie Server und GitHub; hat die Person den Schalter schon selbst bedient, bleibt ihre Wahl. Nach dem Update auf diese Version wird „Automatisch synchronisieren“ für einen schon gewählten Ordner einmal eingeschaltet. Wer das nicht möchte, schaltet es unter Synchronisieren wieder aus. Am Handy nennt die App-Hülle den Ordner. Das Passwort ist das der Sicherung.
- Auf allen Geräten gilt dasselbe Passwort. Jedes Gerät hat ein eigenes Salz. Für die Datei eines neuen Geräts fragt die App einmal nach dem Passwort und merkt sich danach nur den abgeleiteten Schlüssel.
- „Jetzt synchronisieren“ oder automatisch (nach jeder Änderung, beim Zurückkehren in die App und alle 10 Minuten; mit eigenem Server oder GitHub prüft die Automatik jede Minute die Liste der Ablage bzw. des Repos und gleicht sofort ab, wenn ein anderes Gerät etwas abgelegt hat). Eine offene Seite erfährt über den Sofort-Sync (`/api/stand/warten`) sofort, wenn das Synchronisieren im Hintergrund etwas übernommen hat, und zeigt es an; klappt das nicht, schaut sie alle 90 Sekunden nach. Das ist kein Synchronisieren: Dabei geht nichts zu GitHub oder zu anderen Geräten.

### (b) Direkt im selben WLAN (gebaut)
Ein Gerät zeigt einen Kopplungscode oder QR-Code, das andere übernimmt damit Adresse und Schlüssel. Eine Desktop- oder Android-App kann selbst der Speicherort sein: Sie gibt dafür auf Port 8793 nur die Ablage der verschlüsselten Sync-Dateien frei (`anschluesse.freigabe_schalten`, nur `/api/ablage`, nur wenn die Person es einschaltet, als Adresse nur die IP). Seit 10.12.2026 (Plan T13) liest man dort auch nur mit Nachweis, dass man das Sync-Passwort kennt, und die Freigabe öffnet von selbst nur in einem Netz, das die Person bestätigt hat („Ist das dein Heimnetz?“). Einzelheiten: README, „Koppeln per Code“ und „Prüfung vor dem Release“.

Seit 19.11.2026 gilt diese Freigabe nur in dem Netz, in dem die Person sie einschaltet (Schalter „Dieses Gerät als Speicherort“ oder „Code anzeigen“):

- Ohne Netz lässt sie sich nicht einschalten. Die App meldet: „Dieses Gerät ist gerade in keinem Netz. Bitte WLAN oder VPN einschalten.“
- In einem anderen Netz schließt die App den Port von selbst, nach etwa einer Minute. Im Netz des Einschaltens öffnet sie ihn wieder, auch nach einem Neustart.
- Läuft beim Einschalten ein VPN, das den ganzen Verkehr führt, merkt sich die App die VPN-Adresse: Der Port bleibt dann in jedem WLAN offen, solange das VPN läuft. Wer nur zu Hause synchronisiert, schaltet die Freigabe ohne laufendes VPN ein.
- Bekommt das Gerät dort eine neue IP-Adresse, bleibt der Port zu, bis die Person die Freigabe wieder einschaltet.
- Nach dem Update von einer älteren Version ist eine dort eingeschaltete Freigabe pausiert (auch nach „Code anzeigen“): Der Schalter steht auf aus, die anderen Geräte erreichen dieses Gerät nicht. Einmal wieder einschalten (am besten im eigenen WLAN) oder auf diesem Gerät einen neuen Code anzeigen, dann gilt dieses Netz.
- Koppeln ersetzt einen eigenen Server nicht: Gleicht das Gerät schon mit einem eigenen Server ab, lehnt die App den Code ab. Erst die Adresse des Servers leeren; „Abmelden“ allein reicht nicht, die Adresse bleibt stehen.
- Vorher meldet sich das Gerät an jedem eingerichteten Ziel mit einem letzten Synchronisieren ab (höchstens 15 Sekunden); eine laufende Stempeluhr läuft auf den anderen Geräten weiter. „Werkseinstellungen“ löschen auch Passwort-Schlüssel, gemerkte Schlüssel, GitHub-Token, Server-Adresse samt Anmeldung und die Merklisten des Synchronisierens. Sie beenden eine laufende Kopplung und schließen die Ports 8793 und 8794. Nur die Gerätekennung bleibt.

Eigener Server hinter dem Anmeldedienst (seit 18.11.2026): Trage Adresse, Benutzername oder E-Mail-Adresse und Passwort einmal ein.
- Die App holt einen Geräte-Schlüssel (`POST /anmeldedienst/geraet`) und speichert nur ihn. Er liegt in `geraet.json`, nie in Export, Sicherung oder Koppel-Code. Das Passwort wird verworfen.
- Das geht nur über https. Ohne Schema nimmt die App https, http nur für 127.x.
- Der Schlüssel gilt nur für die Ablage. Es gibt höchstens 10 Geräte je Person.
- „Abmelden“ löscht den Schlüssel am Gerät. „Angemeldete Geräte“ am Server meldet Geräte ab. Ein neues Passwort meldet alle ab. Eine Sperre löscht sie.
- Bei Anmelde-Fehlern wird die Wolke rot. Die Automatik ruht bis zur neuen Anmeldung. Auch die Windows-App zeigt die Wolke.
- Reihenfolge: Lege erst am Server ein Sync-Passwort fest (sonst nimmt er keine Sync-Dateien an, `sicherung.ABLAGE_OHNE_PASSWORT`). Dann setze am Gerät dasselbe.

### Regeln des Zusammenführens
Synchronisiert wird je Tag und je Einstellung (Jahr mit Anspruch, Übertrag und eigenen freien Tagen; Konto für Angesparten Urlaub; Regeln; Startstände; Familientage; Büro-Tage; die Abschnitte als Ganzes).
Mit synchronisiert werden auch die eigenen Profile und weitere Einstellungen. Das Format ist im Lauf der Zeit gewachsen:
- seit 18.11.2026 Sync-Format 3: die eigenen Profile, je Profil ein Satz,
- seit 23.11.2026 Sync-Format 6: die Angaben der Unterschrift des Monatsnachweises (`nachweis_*`) und die Notiz-Vorlagen (die gibt es seit 26.11.2026 nicht mehr),
- Sync-Format 7: „Resturlaub behalten“ je Jahr, die Kappung der Gleitzeit mit der genehmigten Übernahme je Jahr, die Regel Zusatzurlaub (`zusatzurlaub_art`/`zusatzurlaub_tage`) und das Dienstverhältnis samt Eigener Frist (`dienstverhaeltnis`, `resturlaub_frist`, `resturlaub_ansparen`),
- seit 25.11.2026 Sync-Format 8: die einzelnen Einträge je Tag,
- seit 29.11.2026 Sync-Format 9: die Regel „Urlaub bei Elternzeit kürzen“,
- seit 01.12.2026 Sync-Format 10: die ignorierten Befunde von „Daten prüfen“,
- seit 02.12.2026 Sync-Format 11: „Pause von Hand ausdrücklich 0“ je Eintrag,
- seit 09.12.2026 Sync-Format 12: die Dienstbefreiung als ganzer Tag und in Stunden (Dateien bis Format 11 ohne das Feld gelten weiter, befreit 0),
- seit 16.12.2026 Sync-Format 13: die laufende Stempeluhr samt „Weiter“ nach einer Pause. Liefen auf zwei Geräten Uhren, gilt das frühere Kommen. Die andere nennen „Daten prüfen“ und „Zu tun“. Im selben Format wandern auch „Später“ und „Nicht mehr zeigen“ der Kachel „Zu tun“ mit (vorher nur je Gerät),
- seit 26.12.2026 Sync-Format 14: der Jahresanspruch „nach Regel“. Nur eine Datei mit so einem Jahr trägt die 14. Dann synchronisieren ältere Versionen erst nach ihrem Update wieder, ihre Einträge bleiben erhalten.

Ein Gerät mit älterer Version meldet „bitte aktualisieren“. Nicht synchronisiert werden die Anordnung des Live-Stands, das Aussehen (Design, Farbe) und das Ausblenden von Profilen. Sie gelten je Gerät.

1. Jeder Eintrag trägt die Zeit der letzten Änderung (Weltzeit), das Gerät und eine **Fassung**: je Gerät ein Zähler, der bei jeder Änderung auf diesem Gerät um eins steigt (Tabelle `stand` in der Datenbank).
2. Kennt ein Eintrag alle Änderungen des anderen (seine Zähler sind überall mindestens so hoch), ist er die spätere Änderung und **gewinnt**. Das gilt auch, wenn die Uhr eines Geräts falsch geht.
3. Haben zwei Geräte denselben Eintrag geändert, ohne die Änderung des anderen zu kennen, ist das ein **Konflikt**. Der eigene Eintrag bleibt, der fremde steht in der Liste „Konflikte“. Die Person wählt „Dieses Gerät“ oder „Anderes Gerät“. Die Uhrzeit dient nur als Vorschlag („neuer“). Die App überschreibt nichts still. Ein Tag und seine einzelnen Einträge (Kommen und Gehen) gehören zusammen: Steht der Tag im Konflikt und sind die Einträge verschieden, warten auch sie, und eine Wahl gilt für beides.
4. Gleicher Inhalt auf beiden Seiten ist nie ein Konflikt.
5. **Löschen** ist eine Änderung: Der Eintrag verschwindet, sein Vermerk bleibt als Markierung. So kommt ein gelöschter Tag nicht vom anderen Gerät zurück.
6. Eine Entscheidung ist selbst eine neue Änderung, die beide alten Fassungen kennt. Sie setzt sich beim nächsten Synchronisieren auf allen Geräten durch.
7. Einträge aus der Zeit vor dem Synchronisieren haben keinen Vermerk. Sind sie auf zwei Geräten gleich, passiert nichts. Sind sie verschieden, fragt die App.
8. Übertragen werden nur Eingaben. Quote, Urlaubskonten und Gleitzeit rechnet jedes Gerät nach dem Synchronisieren neu.
9. Alles aus der Datei eines anderen Geräts prüft die App wie eine Eingabe über die Oberfläche (Datum 1970 bis 2200, bekannte Arten, Grenzen, keine Steuerzeichen). Eine ungültige Datei verwirft sie ganz.
10. Wer eine ältere Sicherung einspielt, macht ihren Stand zum neuesten: Er gilt nach dem nächsten Synchronisieren auf allen Geräten. Hat ein anderes Gerät inzwischen etwas geändert, das dieses Gerät noch nicht kannte, ist das ein Konflikt (Regel 3).

**Warum Zähler je Gerät und nicht nur die Uhrzeit:** „Die neuere Uhrzeit gewinnt“ überschreibt still, sobald zwei Geräte denselben Tag ändern oder eine Uhr falsch geht. Mit den Zählern erkennt die App sicher, ob eine Änderung die andere kannte. Das funktioniert auch mit drei und mehr Geräten.

### Bekannte Grenzen
- Abschnitte (Teilzeit, Elternzeit) gelten als ein Eintrag. Ändern zwei Geräte verschiedene Abschnitte gleichzeitig, ist das ein Konflikt über die ganze Liste.
- Je Eintrag merkt sich die App einen offenen Konflikt (den zuletzt gesehenen). Ein weiterer mit einem dritten Gerät erscheint nach der Entscheidung beim nächsten Synchronisieren.
- Die Sync-Datei enthält immer den ganzen Stand. Bei den Datenmengen dieser App (einige tausend Tage) sind das wenige hundert Kilobyte.

## Oberfläche (Stand 20.11.2026, Nachträge bis 30.11.2026)

Die Windows-App zeigt dieselbe Oberfläche wie die Web-Fassung, im Stil Glas.
- Farbmodus: ab Werk Automatisch (folgt dem System, seit 05.12.2026). Wählbar sind Hell, Dunkel oder Automatisch.
- Dazu kommen 6 Akzentfarben, der Glaseffekt (An ab Werk, Aus) und der Hintergrund (Aurora ab Werk, Verlauf, Uni). Beides gilt nur auf dem Gerät.
- Es gibt acht Bereiche mit Reitern: in der Seitenleiste, im schmalen Fenster in der Tableiste unten. Die übrigen Bereiche stehen hinter „Menü“ oben.
- Seit 23.11.2026 steht das „?“ zur Hilfe der offenen Seite als rundes Symbol oben. Seit 29.11.2026 stehen dort Hilfe, Suche, Synchronisieren, Hell/Dunkel und Heute in dieser Folge. Die aktive Seite trägt in Seitenleiste und Tableiste eine in der Akzentfarbe getönte Pille (Stand 30.11.2026).
- Auf dem Live-Stand stehen unter der Hauptkachel ab Werk die Kacheln „Heute“ und „Diese Woche“, dann Gleitzeit, Zu tun und die Quoten (Stand 30.11.2026, `UEBERSICHT_KACHELN`). Kleine Kacheln stehen zu zweit nebeneinander. Das Band der laufenden Stempeluhr fehlt dort.
- Seit 16.12.2026 stehen rote und gelbe Einträge von „Zu tun“ direkt unter der Hauptkachel, die übrigen als Kachel „Hinweise“. Die Hauptkachel zeigt mit dem Knopf „Notiz“ die Notiz von heute.
- „App prüfen“ rechnet auch hier den Prüfdatensatz.
- Neu sind unter anderem das Raster im Monat, das Blatt zum Bearbeiten des Tages, die Leiste „Rückgängig“, der Monatsnachweis, „Daten prüfen“ und „App prüfen“ (Seite Sicherung) und die geführte Einrichtung des Synchronisierens.
- Seit 16.12.2026 ist der Monatsnachweis ab Werk nur im Profil „Nur Büro“ an. Sonst schaltest du ihn unter *Einstellungen → Module und Profile* ein. Beim Update schaltet die App ihn einmal aus, außer bei „Nur Büro“ oder „kein Homeoffice“.
- Seit 26.11.2026 hat die Stempeluhr die Knöpfe „Pause“ und „Weiter“. Zeit außerhalb der Regelarbeitszeit oder über der Tagesgrenze zählt als Kappzeit (Seite Tag, Monatsnachweis, CSV). Du stellst das unter *Einstellungen → Arbeitszeit und Regeln* ein.
- Beschreibung: README, Abschnitt „Bedienung“.
- Am Rechner: K = Kommen, G = Gehen, P = Pause/Weiter, ? = Liste der Kürzel. Abschaltbar unter *Einstellungen → Aussehen → Tastenkürzel*.

Seit 05.12.2026: Die Symbole oben stehen an festen Plätzen (Hilfe, Suche, Synchronisieren, Hell/Dunkel, Heute, Menü), je Seite fällt keines weg. Die Hauptkachel hat bei laufender Uhr einen Knopf „Pause“. Die Seite Tag zeigt an Tagen mit Uhrzeiten eine Leiste über die Regelarbeitszeit und darunter, woraus die Pause besteht. Mehrere Kranktage am Stück trägt „Krank eintragen“ ein (Seite Krankmeldungen), „Urlaub planen“ steht in der Kachel Erholungsurlaub, und die Kachel „Brückentage“ zeigt für das gewählte Jahr die 3 besten Vorschläge, die übrigen unter „Alle Vorschläge“. Urlaub und Sondertage öffnen im laufenden Jahr. Rückfragen nennen auf beiden Knöpfen, was passiert („Änderungen verwerfen“, „Weiter bearbeiten“); Schließen verwirft nie ungefragt. Schalter haben eine Trefferfläche von mindestens 44 px, und eine abgelehnte Eingabe zeigt den Fehler am Feld.

Seit 09.12.2026 (D12) fehlt das „?“ oben, und die Folgen der Symbole vom 29.11. und 05.12.2026 gelten nicht mehr. Am Handy stehen oben rechts Suche, Synchronisieren und Menü; die Hilfe zur Seite steht im Menü unter „Hilfe zu …“. Am Rechner stehen oben rechts Suche, Synchronisieren, Hell/Dunkel und Heute; Hilfe und Abmelden stehen in der Seitenleiste, die Hilfe öffnet den Abschnitt zur gezeigten Seite.

Seit 29.11.2026 (Debugging):
- **Erholungsurlaub** und **Angesparter Urlaub** sind getrennte Konten. Bei „Urlaub planen“ teilt das Feld „Davon Angesparter Urlaub“ einen Antrag auf beide (nur mit dem Modul und einem freien Konto).
- In einem Elternzeit-Abschnitt (0 Std.) lässt sich kein Urlaub mehr eintragen. Ältere solche Einträge und alte Urlaubstage an Nicht-Werktagen zählen nicht mehr. Sie bleiben stehen und zeigen einen Hinweis („Zählt nicht: …. Bitte ändern oder leeren.“).
- Der Schalter „Urlaub bei Elternzeit kürzen (§ 17 BEEG)“ (*Einstellungen → Arbeitszeit und Regeln*, ab Werk aus) kürzt nur den Erholungsurlaub, je vollem Monat um 1/12, auf ganze Tage aufgerundet.
- Das Fehlerprotokoll (*Einstellungen → Über die App*) zeigt die letzten 50 Fehler nur dieses Geräts, ohne Zeiten, Daten, Pfade und Adressen. Die App sendet nichts.
- Der Papierkorb nennt je Eintrag „wird am … entfernt“. Nach jeder Sicherung im Datenordner verdichtet die App die Datenbank, wenn viel Platz frei geworden ist.
- Die Hilfe beginnt mit „Häufige Fragen“ und hat ein Suchfeld.
- Am Rechner öffnen K, G und P die Stempeluhr für Kommen, Gehen und Pause. Nach einer Pause heißt es Weiter, gebucht wird mit Enter. ? zeigt die Kürzel (abschaltbar unter *Einstellungen → Aussehen*). Die Stempel-Taste macht in einer Pause von heute „Weiter“.

## Sicherheit der lokalen Fassungen
- Dienst nur auf `127.0.0.1`, Host-Prüfung über `HO_HOSTS`, Schreibzugriffe nur mit JSON-Kopf und von der eigenen Seite, strenge Content-Security-Policy: alles wie in der Web-App.
- **Zugangsgeheimnis je Start (seit 20261116.0120):** Im eigenen Gerät erreicht jedes Programm den Port. Deshalb erzeugt der Starter bei jedem Start ein zufälliges Geheimnis (256 Bit).
  - Das eigene Fenster bekommt über die Einstiegsadresse `/?z=…` nur einen Einmal-Token, nie das Geheimnis selbst. Der Token ist ein HMAC mit dem Geheimnis, gilt 120 Sekunden und einmal (seit 16.12.2026; `app/daten/einmal.py`). So steht das Geheimnis nicht in der Befehlszeile des Browsers.
  - Der Dienst setzt daraufhin ein Cookie (`HttpOnly`, `SameSite=Strict`) und leitet auf `/` um.
  - Ohne das Cookie antwortet der Dienst auf alles mit 403, auch auf die Oberfläche.
  - Für den zweiten Start steht das Geheimnis in `laeuft.json` im Datenordner. Wer diese Datei lesen darf, darf auch die Datenbank daneben lesen.
  - Unter Android setzt die Hülle das Cookie direkt im WebView.
- Unter Windows teilt sich der Dienst seinen Port nicht mit anderen Programmen (seit 20261116.0081).
- Der Ordner für das Synchronisieren lässt sich nur in der Windows-App über die Oberfläche setzen und muss ein vorhandener Ordner mit ganzem Pfad sein.
- Keine Telemetrie, keine Verbindung nach außen außer den Sync-Wegen, die die Person selbst einrichtet (eigener Server, eigenes GitHub-Repo, Freigabe im eigenen Netz) und dem Update.
  - Update-Abfrage: alle 30 Tage (mit „Updates automatisch installieren“ täglich; nach einer Fehlantwort am nächsten Tag erneut) eine Abfrage der Release-Schnittstelle von GitHub (nur `GET`).
  - Ist eine neuere Version da, lädt die App die Datei `Zeiterfassung-Windows.zip` samt Signatur still nach `<Datenordner>\update`. Sie lädt nur von `github.com` und GitHubs Datei-Servern, höchstens 64 MB.
  - Sie prüft Größe, SHA-256 und Ed25519-Signatur (fest eingebauter Release-Schlüssel oder Notfall-Schlüssel, siehe ENTWICKLER „Schlüsselwechsel des Selbst-Updates“).
  - Sie tauscht den App-Ordner beim nächsten Start (`Zeiterfassung.exe --tauschen`). Die alte Fassung bleibt als `Zeiterfassung.alt`. Startet die neue nicht, kehrt die App zurück.
  - Ist der App-Ordner nicht beschreibbar, bleibt es beim Link „Jetzt aktualisieren“.
  - Die Datenbank liegt außerhalb des App-Ordners und bleibt unberührt.
  - Ab Werk an, abschaltbar unter *Einstellungen → Über die App* (`app/daten/update.py`).

## Bauen und Stand

Das Paket enthält seit Runde 2.7 auch `pruefdaten.py`, damit `POST /api/selbsttest` („App prüfen“) in der Windows-App rechnet (`NUR_MOBIL` in `werkzeuge/bauen/desktop_bauen.py` ist leer). Alle Fassungen mit einem Befehl: `py -3.15 alles_bauen.py` (siehe ENTWICKLER).

```
pip install pyinstaller==6.22.3 pywebview==6.2.1   # Bauwerkzeug und App-Fenster, feste Fassungen (werkzeuge/bauen/desktop_bauen.py bricht bei anderen ab)
py -3.15 werkzeuge/bauen/desktop_bauen.py    # Ergebnis: dist/Zeiterfassung/ mit Zeiterfassung.exe (onedir); fertige_apps.py packt den Ordner als Zip
```
SQLite (seit 23.11.2026): Statt der `sqlite3.dll` von Python kommt die DLL von sqlite.org in fester Fassung ins Paket (`SQLITE`, `SQLITE_ARCHIV`, `SQLITE_SHA3` in `desktop_bauen.py`).

OpenSSL (seit 06.12.2026, eigener Bau seit 26.12.2026): Statt `libssl-3.dll` und `libcrypto-3.dll` von Python (3.5.9 in Python 3.15.2) kommen sie in fester Fassung ins Paket (`OPENSSL`, `OPENSSL_QUELLE`, `OPENSSL_DLLS` in `desktop_bauen.py`): OpenSSL 3.5.10 mit den zwei Korrekturen für CVE-2026-120664 und CVE-2026-95690, die erst 3.5.11 enthält (am 26.12.2026 nicht veröffentlicht, auch nicht in github.com/python/cpython-bin-deps), selbst gebaut mit `werkzeuge/bauen/openssl_eigen_bauen.py windows` (gleiche Einstellungen wie die DLLs dort). Der Bau lädt sie nicht, sondern nimmt sie aus der Ablage `build/openssl-<Fassung>-korr` (diese Arbeitskopie, sonst die Hauptarbeitskopie; `OPENSSL_ORT` übersteuert) und prüft ihre SHA-256 vor und nach dem Bau. Die DLLs tragen keine Authenticode-Signatur mehr (vorher die der Python Software Foundation). Wie man anhebt: ENTWICKLER „Abhängigkeiten aktualisieren“.
Der erste Bau lädt das Archiv nach `build/sqlite-<Fassung>/`, danach baut er ohne Netz. Jeder Bau prüft die SHA3-256-Summe von sqlite.org und bricht bei Abweichung ab; nach dem Bau zeigt er die Fassung der DLL im Paket und bricht ab, wenn sie nicht stimmt.
Geprüft am 16.11.2026 unter Windows 11 mit der gebauten Fassung aus einem kopierten Ordner:

- Start per Programmdatei (Dienst bereit nach 3,4 s beim ersten Start), eigenes Edge-Fenster.
- Alle Hauptseiten, Speichern eines Tages, PDF.
- Seite „Synchronisieren“ sichtbar und die verschlüsselte Sicherung (Kachel „Sichern“, `.zsich`) nicht.
- Fremde Host-Angabe abgelehnt (421).
- Zweiter Start öffnet nur ein weiteres Fenster (kein zweiter Dienst).
- Nach dem Schließen des letzten Fensters endet der Dienst und `laeuft.json` ist weg.

Mit Version 20261116.0120 erneut gebaut und geprüft:

- Ohne Geheimnis 403 auf `/`, `/api/version` und `/api/sicherung`, mit Cookie 200, Einstieg 303.
- Fenstertitel „Übersicht · Zeiterfassung“.
- „App beenden“ (nach der Rückfrage) schließt Dienst und Fenster.
- Läuft schon ein Browser mit dem Profil der App, bleibt der Dienst nach dem Start am Leben.

Mit Version 20261116.1550 als eine Datei gebaut und mit `werkzeuge/pruefen/pruef_windows_app.py` geprüft: 78 Punkte in Ordnung, darunter „nichts neben der .exe angelegt“ (Daten im Profil).

Tests: `tests/test_desktop.py` (52 Tests, Stand 16.12.2026).

## Nicht geprüft
- Start per Doppelklick im Explorer.
- Start von einem USB-Stick.
- Ein Rechner ohne Edge und Chrome (dort öffnet sich ein Tab im Standardbrowser).
- Virenscanner anderer Hersteller.
- „App beenden“ im echten Fenster (geprüft nur über die Schnittstelle).
- Synchronisieren über einen echten Cloud-Ordner mit Verzögerungen, halb geladenen Dateien oder „Konfliktkopien“ des Cloud-Programms (geprüft sind ein Testziel und ein gewöhnlicher Ordner auf demselben Rechner).
- Sehr große Datenbestände (über 50 000 Tage).

**Nachtrag 20261116.1145:** Gebaut wird jetzt mit Python 3.15 (`py -3.15 werkzeuge/bauen/desktop_bauen.py`, das Bauskript lehnt Älteres ab). Das Paket enthielt damals Python 3.15.2 und OpenSSL 3.5.9 (seit 06.12.2026 3.5.10, siehe oben). `werkzeuge/pruefen/pruef_windows_app.py`: 77 in Ordnung, 0 Fehler.

**Nachtrag 20261116.1020:** Gebaut wird mit Python 3.14 oder neuer (`py -3.14 werkzeuge/bauen/desktop_bauen.py`). Das Paket enthält damit Python 3.14.10 und OpenSSL 3.5.9. Die Netz-Verschlüsselung (`ssl`) bleibt draußen. Komplette Prüfung der gebauten App: `python werkzeuge/pruefen/pruef_windows_app.py` (77 Punkte, 0 Fehler). Die fertige App liegt in `fertige-apps/` (bis 20261116.1200 als Zip-Datei, jetzt `Zeiterfassung.exe`).

**Nachtrag 24.11.2026:** Beginn korrigieren, die Regel „Stempeluhr über Mitternacht erlauben“ (ab Werk aus), die Kachel „Heute“ und die Einzeleinträge im Formular gelten unverändert auch in der Windows-App (gleiche Oberfläche, gleicher Rechenkern). Die Fußzeile zeigt „Version …“ und „Über die App · Datenschutz“; © und KI-Hinweis stehen nur in der Hilfe und im Datenschutz.

## Lizenz

Die Zeiterfassung steht unter der [PolyForm Noncommercial License 1.0.0](LICENSE). Das ist „Source Available“, nicht Open Source nach OSI: Den Quelltext darfst du lesen, nutzen, ändern und weitergeben, aber nur für nicht-gewerbliche Zwecke (zum Beispiel privat, Forschung, Bildung, gemeinnützige Einrichtungen, Behörden). Gewerbliche Nutzung ist nicht erlaubt. Die Zeile „Required Notice“ in `LICENSE` bleibt in jeder Kopie erhalten. Die Anwendung wird ohne Gewähr bereitgestellt. Beiträge sind willkommen über Issues und Pull Requests.
