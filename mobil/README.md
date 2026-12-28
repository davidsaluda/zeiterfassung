# Zeiterfassung als Android-App (iPhone und iPad: Web-App)

Version 20261228.0540 (Android mit Python 3.15).

| Plattform | Stand | Beleg |
|-----------|-------|-------|
| Android | **gebaut und im Emulator geprüft** (signierte Release-APK nur für arm64; im Emulator Android 14, x86_64, die Emulator-Fassung aus demselben Code) | Abschnitt „Android“ unten |
| Web-App ohne Server (iPhone, iPad, jeder Browser) | **gebaut, im Chrome als iPhone geprüft**, nicht auf einem echten iPhone | `web/README.md` |

Auf echten Geräten mit echtem Google-Konto ist nichts geprüft. Dafür steht unten eine Prüfliste.
Die Web-App auf einem Server hat keine Cloud-Funktion. Alles hier gilt nur, wenn die App mit `HO_PLATTFORM=android` startet.

## Zwei Sicherungen, die sich ergänzen
1. **Verschlüsselte Sicherung der App.**
   - Die App legt eine Datei `zeiterfassung-JJJJ-MM-TT_HHMMSS-<Gerät>.zsich` in einen Ordner.
   - Lesen kann sie nur, wer das Passwort kennt.
   - Du stellst sie unter *Sicherung* im Abschnitt „Sichern“ ein: Ziel, automatisch an oder aus, täglich, wöchentlich oder bei jeder Änderung, Anzahl der aufbewahrten Sicherungen, Passwort, „Jetzt sichern“.
   - Darunter folgen der Abschnitt „Wiederherstellen“ und der Abschnitt „Prüfen“.
   - „Wiederherstellen“ ist eine Kachel mit einer Dateiwahl für `.db` und `.zsich` und einer Auswahl aus dem Ziel.
2. **Sicherung des Geräts.**
   - Die Android-Sicherung ins Google-Konto nimmt nur die Datenbank mit.
   - Sie tut das nur, wenn das Gerät sie verschlüsselt (Bildschirmsperre gesetzt).
   - Der Umzug auf ein neues Gerät per Kabel oder WLAN geht ab Android 9 immer.
   - Android 7 und 8 sichern und übertragen die App gar nicht, weil sie die Bedingung „verschlüsselt“ nicht kennen. Dort ziehst du per Sicherungsdatei oder Synchronisieren um.
   - Die Regeln dazu stehen in `backup_rules.xml` und `data_extraction_rules.xml`.
   - Am Gerät nicht geprüft.

Dazu legt die App einmal am Tag eine Kopie in den Datenordner (`sicherung/`): beim Start, wenn die von heute fehlt, und bei einer App, die über Mitternacht offen bleibt, am neuen Tag (seit 27.12.2026; die Nachtsicherung um 03:10 gibt es nur im Server). Scheitert sie, versucht es der nächste Durchgang noch einmal.
Beim Start und nach jeder Sicherung spielt die App die jüngste Sicherung zur Probe in eine Wegwerf-Datenbank ein.
Das Ergebnis steht unter *Sicherung* als „Letzte Probe der Sicherung“. Eine gescheiterte Probe steht auch in „Zu tun“.

## Wie die App in die Cloud kommt, ohne selbst ins Netz zu gehen
Die App öffnet keine Verbindung nach außen. Sie schreibt nur in einen Ordner. Den Rest erledigt das Gerät.

| Variable | Bedeutung |
|----------|-----------|
| `HO_PLATTFORM` | `android`: schaltet die verschlüsselte Sicherung (Kachel „Sichern“) und die Adressen `/api/handysicherung…` ein |
| `HO_SICHERUNG_ZIEL` | Ordner, in den die App die `.zsich`-Dateien legt und aus dem sie beim Wiederherstellen liest; leer = „nicht eingerichtet“ |
| `HO_SICHERUNG_ART` | `drive` oder `lokal`: nur für die Anzeige („Google Drive“, „Ordner auf diesem Gerät“); iPhone und iPad nutzen die Web-App und sichern per Download oder Teilen |

- **Android:** Google Drive ist kein Ordner im Dateisystem.
  - Die App-Hülle lässt die Person einmal einen Drive-Ordner wählen (Systemauswahl, `ACTION_OPEN_DOCUMENT_TREE`).
  - Sie überträgt den Übergabe-Ordner `HO_SICHERUNG_ZIEL` (im App-Speicher) dorthin und zurück.
  - Ein Google-Konto in der App oder ein API-Schlüssel ist dafür nicht nötig.
- **Ohne Cloud:** Zeigt `HO_SICHERUNG_ZIEL` auf einen gewöhnlichen Ordner, liegen die verschlüsselten Sicherungen dort (Art `lokal`).

## Synchronisieren mit dem Desktop
Im selben Ordner (`HO_SICHERUNG_ZIEL`) liegt je Gerät eine Datei `abgleich-<Gerätekennung>.zsich` mit dem ganzen Stand.
Die Kachel *Mit anderen Geräten synchronisieren* steht unter *Synchronisieren*.
Die Regeln des Zusammenführens und die Grenzen stehen in `../DESKTOP.md`.
Das Passwort ist dasselbe wie für die Sicherung. Es muss auf allen Geräten gleich sein.

- Die Wahl des Cloud-Ordners schaltet „Automatisch synchronisieren“ selbst ein, außer du hast den Schalter vorher selbst bedient.
- Nach dem Update auf diese Version schaltet die App „Automatisch synchronisieren“ für einen schon gewählten Ordner einmal ein.
- Wer das nicht möchte, schaltet es unter *Synchronisieren* wieder aus.

**Dieses Gerät als Speicherort (Port 8793).** Einzelheiten stehen in `../DESKTOP.md`, Abschnitt „(b) Direkt im selben WLAN“.
- Die Freigabe gilt nur in dem Netz, in dem du sie einschaltest.
- Ohne Netz lässt sie sich nicht einschalten: „Dieses Gerät ist gerade in keinem Netz. Bitte WLAN oder VPN einschalten.“
- In einem anderen Netz schließt die laufende App sie von selbst nach etwa einer Minute. Im Netz des Einschaltens öffnet sie sie wieder.
- Läuft beim Einschalten ein VPN, das den ganzen Verkehr führt, merkt sich die App die VPN-Adresse. Die Freigabe bleibt dann in jedem WLAN offen, solange das VPN läuft.
- Wer nur zu Hause synchronisiert, schaltet sie ohne laufendes VPN ein.
- War sie vor dem Update von einer älteren Version eingeschaltet (auch durch „Code anzeigen“), ist sie danach pausiert. Der Schalter steht auf aus. Schalte ihn unter *Synchronisieren* einmal wieder ein, oder zeige auf diesem Gerät einen neuen Code an.
- Koppeln ersetzt einen eigenen Server nicht. Leere zuerst dessen Adresse.
- Sie lässt sich nur einschalten, wenn ein Sync-Passwort festgelegt ist. Neue Sync-Passwörter brauchen mindestens 12 Zeichen.
- Seit 10.12.2026 öffnet die Freigabe von selbst (beim Start, beim Netzwechsel) nur in einem Netz, das du einmal bestätigt hast („Ist das dein Heimnetz?“).
- Andere Geräte lesen dort nur mit dem Nachweis, dass sie das Sync-Passwort kennen.
- Eine Windows- oder Android-App mit einer älteren Version kann hier nichts mehr lesen. Sie bittet immer wieder um das Passwort, auch wenn es stimmt. Aktualisiere dann diese App.
- Solange die eigene Adresse der Hülle leer ist, lehnt der WebView Navigation und Downloads ab.

**Update (Android).**
- Die App fragt bei GitHub nach der neuesten Release-Nummer.
  - Das geschieht alle 30 Tage, nach einer Fehlantwort am nächsten Tag erneut, mit „Updates automatisch installieren“ täglich.
- Bei einer neueren Version lädt sie `Zeiterfassung-Android.apk` samt Signatur still nach (nur von GitHub, höchstens 64 MB).
- Sie prüft Größe, SHA-256 und Ed25519-Signatur. Der Schlüssel ist der fest eingebaute Release-Schlüssel oder der Notfall-Schlüssel (siehe ENTWICKLER „Schlüsselwechsel des Selbst-Updates“).
- Dazu prüft sie Paketname und Signaturzertifikat der APK.
- Beim nächsten Start übergibt sie die APK dem PackageInstaller.
- Ab Android 12 installiert sie ohne Rückfrage (Recht `UPDATE_PACKAGES_WITHOUT_USER_ACTION`). Auf Android 7 bis 11 fragt Android bei jedem Update mit einem Dialog.
- Du erlaubst der App dafür einmal „Unbekannte Apps installieren“ (Recht `REQUEST_INSTALL_PACKAGES`). Fehlt die Erlaubnis, zeigt die App einen Hinweis mit „Einstellung öffnen“.
- Brichst du den Dialog ab, läuft die alte Version weiter. Beim nächsten Start fragt die App für dieselbe Version nicht erneut. Du installierst dann mit „Jetzt installieren“ unter Einstellungen → Über die App → Neue Version.
- Lehnt Android das Paket ab (zum Beispiel wegen eines anderen Zertifikats), löscht die App es und lädt am nächsten Tag neu.
- Nach dem Update startet die App unter Android 17 selbst neu. Sonst öffnest du sie neu. Die Daten bleiben.
- Den Schalter „Updates automatisch installieren“ und den Knopf „Jetzt auf Update prüfen“ findest du unter Einstellungen → Über die App → Neue Version.
  - Der Knopf fragt sofort nach, höchstens einmal je Minute. Er meldet „Aktuell“ oder „Version X verfügbar“.
- Die Hülle prüft Prüfsumme und Signatur noch einmal über genau die Bytes, die sie installiert. Ab Android 13 prüft sie zusätzlich mit eigenem Ed25519. Ein Tausch der Datei danach wirkt nicht.
- Das erste Update von einer Fassung 20261206.2055 oder älter auf eine mit Selbst-Update geht einmal von Hand.
- Die Web-App im Browser (iPhone, iPad) fragt nie bei GitHub, nur bei ihrer eigenen Adresse.

## Dateiformat `.zsich` (Version 2)
Der Kopf von `app/daten/sicherung.py` beschreibt es.
Die Teile: Kennung `ZEITSICH`, Version, Schlüsselableitung (PBKDF2-HMAC-SHA-256, 600 000 Runden), Salz, Einmalwert, Passwort-Probe, Inhalt verschlüsselt mit AES-256-GCM, Prüfmarke (16 Byte, schützt auch den Kopf).
Der Inhalt ist gepackt (zlib) und beginnt mit einem kleinen Kopf (`art`, `erstellt`, `app`, `geraet`).
`art` ist `sqlite` für die ganze Datenbank. Das Synchronisieren zwischen Geräten benutzt denselben Umschlag (`art` `abgleich`).

- **Verschlüsselung (seit 20261116.0700):** AES-256-GCM, der übliche Standard.
  - Python hat kein AES in der Standardbibliothek, bringt aber die Bibliothek OpenSSL mit (hashlib rechnet damit).
  - `app/daten/aes.py` ruft deren AES direkt auf (ctypes). Es gibt kein Zusatzpaket, keine eigene Verschlüsselung und keine Verbindung.
  - Geprüft mit den bekannten Prüfwerten für GCM unter Windows, im Android-Emulator und auf einem Unix-System (derselbe Weg wie im Server-Container).
  - Wo OpenSSL fehlt (nur die Web-App, Pyodide 314), rechnet `aes.py` seit 22.11.2026 mit pycryptodome, mit denselben Ergebnissen.
  - Fehlt beides, schreibt die App nichts und meldet es. Sie weicht nicht auf ein schwächeres Verfahren aus.
  - Der Schlüssel entsteht weiter mit PBKDF2-HMAC-SHA-256 (600 000 Runden) aus dem Passwort.
- **Altes Format 1 (bis 20261116.0410):** Schlüsselstrom aus HMAC-SHA-256 im Zählermodus, HMAC als Prüfsumme.
  - Die App liest es weiter, damit alte Sicherungen brauchbar bleiben. Sie schreibt es nicht mehr.
  - Das Passwort musst du nicht neu eingeben.
- **Mittlere Taste der unteren Leiste (seit 18.11.2026):**
  - Dreieck = Kommen. Du wählst nur den Ort, der Beginn ist jetzt. Bei nur einem Ort gilt er sofort. „Beginn ändern oder nachtragen“ öffnet die ausführliche Stempeluhr.
  - Quadrat = Gehen. Ein Tipp bucht aus: Ende jetzt, Pause nach Regel, Ort wie beim Kommen. Danach erscheint die Leiste „Rückgängig“, sonst eine Meldung oben mit dem Hinweis auf „Heute“.
  - Läuft die Uhr seit einem früheren Tag, öffnet die Taste das ausführliche Blatt (`schnellGehen`). So trägst du die echte Endzeit ein.
  - Seit 23.11.2026 sitzt die Taste ganz in der Leiste und mittig, ohne Überstand.
- **Schreib-Nachweis der Ablage:** Ältere Fassungen (bis Version 20261118.1825) können nicht mehr in die Ablage schreiben. Aktualisiere alle Geräte.
- **Alle Geräte aktualisieren:**
  - Eine ältere App kann Dateien im Format 2 nicht lesen. Sie meldet „neuere Version“, beim Synchronisieren „ungültig“.
  - Beim Synchronisieren gilt seit 18.11.2026 Format 3 mit eigenen Profilen, je Profil ein Satz. Format 2 war die Vorstufe. Ein älteres Gerät meldet „bitte aktualisieren“. Bringe alle Geräte auf dieselbe Version.
  - Das Ausblenden eines Profils gilt je Gerät.
  - Seit 23.11.2026 gilt Format 7 (Resturlaub behalten, Kappung der Gleitzeit, Zusatzurlaub). Die Handy-App rechnet den Zusatzurlaub mit demselben Rechenkern wie alle Fassungen.
  - Seit 25.11.2026 gilt Format 8 (einzelne Einträge je Tag). Bringe wieder alle Geräte auf dieselbe Version.
- **Passwort:** Die App speichert es nie.
  - Für die automatische Sicherung liegt der abgeleitete Schlüssel in `geraet.json` im Datenordner, zusammen mit der Gerätekennung und den Einstellungen.
  - Diese Datei gehört in **keine** Sicherung. Die Android-Regeln nehmen nur `zeiterfassung.db` mit.
  - Unter iOS nimmst du `geraet.json` mit `isExcludedFromBackup` aus.
  - Besser wäre (offen): den Schlüssel im Android Keystore bzw. iOS-Schlüsselbund abzulegen.
- **Passwort weg = Sicherung nicht lesbar.** Es gibt keinen zweiten Weg. So steht es auch in der App (Kachel und Hilfe).
- **Fehler:** Diese Fälle haben je eine eigene Meldung: falsches Passwort, beschädigte Datei, fremde Datei, Datei aus einer neueren App-Version, Ziel nicht erreichbar, Speicher voll und eine nach dem Schreiben nicht lesbare Datei.
  - Bei jedem Fehler bleiben die Daten in der App unverändert.
  - Vor dem Wiederherstellen sichert die App den jetzigen Stand (`sicherung/vor-wiederherstellung-….db`).
- **Mehrere Geräte im selben Ordner:** Jede Datei trägt die Kennung ihres Geräts. Die App räumt nur eigene alte Sicherungen auf. Sie zeigt aber alle zum Wiederherstellen an, fremde nur mit Passwort.

## Android
Das Projekt liegt in `android/`. Es besteht aus einer kleinen Hülle in Java (`MainActivity`, `Wolke`) und der unveränderten Python-App.
Die Python-App läuft über **Chaquopy**: Python 3.15 seit 20261116.1110, vorher 3.12. Es gibt keine weiteren Bibliotheken außer ZXing (siehe „Größe und Emulator“).

### Bauen
Voraussetzungen:

- Gradle prüft jede Abhängigkeit über SHA-256 und, wo vorhanden, über ihre PGP-Signatur. Die Dateien dazu sind `android/gradle/verification-metadata.xml` und der Schlüsselbund `verification-keyring.keys` (seit 14.12.2026).
- Jede Methode der Brücke `ZeiterfassungHuelle` (`@JavascriptInterface`) prüft zuerst, ob der WebView die eigene Seite zeigt. Sonst tut sie nichts.
- JDK 17 oder neuer.
  - Gebaut und geprüft wird seit 29.11.2026 mit JDK 25 (Temurin 25.0.5.1+2, neueste LTS-Fassung).
  - Gradle nimmt das JDK aus `JAVA_HOME`.
  - `alles_bauen.py` setzt `JAVA_HOME` selbst auf das neueste JDK 25 unter `%LOCALAPPDATA%\Programs\Eclipse Adoptium`. Ist keines da, ist die Android-Fassung rot.
  - Von Hand (`gradlew`) setzt du `JAVA_HOME` selbst auf ein JDK 25.
  - Gradle bekommt 4 GB (`gradle.properties`). Mit 2 GB brach der Wechsel `-Pemulator`/Handy im selben Daemon ab.
  - `alles_bauen.py` baut mit `--no-daemon`. Von Hand nach einem abgebrochenen Lauf zuerst `gradlew --stop`.
  - Von Hand setzt du außerdem `TMP` und `TEMP` auf einen leeren Ordner (wie `alles_bauen.py` mit `build/gradle-tmp`).
  - Das Startprogramm von Gradle hat nur 64 MB. Es brach bei vollem Temp-Ordner mit `OutOfMemoryError` im Faden `cleanup` ab (30.11.2026 nachgestellt; mit leerem Ordner war derselbe Bau grün).
- Android-SDK: Plattform 37 und 36, Build-Tools 37 (`sdkmanager "platforms;android-37.0" "build-tools;37.0.0"`).
  - Seit 29.11.2026 baut die App gegen Stufe 37 (`compileSdk 37`). Seit 01.12.2026 zielt sie auf Stufe 37 (Android 17, `targetSdk 37`).
  - Ab Zielstufe 37 sperrt Android den Weg ins eigene Netz, bis die Person das Recht „Geräte in der Nähe“ erteilt (`ACCESS_LOCAL_NETWORK`, im Manifest angemeldet).
  - Die Hülle fragt das Recht erst ab Android 17 (`MainActivity.LOKALES_NETZ_AB`). Sie fragt erst, wenn die Person einen dieser Wege nutzt:
    - „Eigener Server“ mit einer Adresse im eigenen Netz (`adresseImEigenenNetz` in `sync.js`: private IPv4, Link-Local, IPv6 ULA oder fe80, Name ohne Punkt oder mit Endung wie `.local` oder `.lan`),
    - „Per Code“,
    - „Dieses Gerät als Speicherort“.
  - Bei Ablehnung zeigt die Kachel eine Meldung mit „Erlauben“. Der Knopf fragt erneut, sonst öffnet er die Einstellungen der App.
  - Dieselbe Meldung erscheint, wenn der letzte Lauf zum Server ohne das Recht scheiterte (Split-DNS: ein öffentlicher Name, der zu Hause auf eine private Adresse zeigt).
  - Kein Recht brauchen die eigene Seite der App (127.0.0.1), GitHub, der Cloud-Ordner und ein Server mit öffentlicher Adresse.
  - Am Emulator mit API 37 geprüft (`ablauf_pruefen.py android --avd zeiterfassung_api37`). Das Gate prüft API 34. Nicht geprüft: ein echtes Gerät mit Android 17.
  - **Zurück mit Vorschau:** Ab Android 13 nimmt `OnBackInvokedCallback` die Geste nur, solange vor der aktuellen Ansicht eine eigene Seite der App liegt (`kannZurueck`). Bis Android 12 gilt `onBackPressed` mit derselben Prüfung.
  - Der Schritt zurück läuft als `history.back()` der Seite (`seiteZurueck`), nicht als `WebView.goBack()` (seit 28.12.2026): `goBack` überspringt Einträge, die die Seite ohne Tipp anlegt (der Eintrag des Blatts nach der Rückfrage „Änderungen verwerfen?“), und die Taste blieb sonst tot.
  - Seit 17.12.2026 fällt die Ladeseite beim ersten Eintrag der eigenen Seite aus dem Verlauf (`doUpdateVisitedHistory`). Zurück führt nie auf „Zeiterfassung startet …“, sondern verlässt die App. Bei offenem Menü schließt Zurück nicht mehr die App.
- Python 3.15 auf dem Baurechner, zum Vorübersetzen des Codes. Chaquopy findet es über `py -3.15`. Sonst nennt `ZEITERFASSUNG_BAU_PYTHON=<Pfad zu python.exe>` den Ort.
- In `android/local.properties` steht der Ort des SDK (`sdk.dir=…`). Die Datei gehört nicht ins Git.
  - Fehlt sie (frische Arbeitskopie) und ist weder `ANDROID_HOME` noch `ANDROID_SDK_ROOT` gesetzt, gibt `alles_bauen.py` Gradle den Ort ab Werk des Android-Studios mit (`%LOCALAPPDATA%\Android\Sdk`).

```
cd mobil/android
./gradlew assembleDebug          # Windows: gradlew.bat assembleDebug
```
Ergebnis: `app/build/outputs/apk/debug/app-debug.apk` (nur für `arm64-v8a`; für den Emulator am Rechner mit `-Pemulator`, dann auch `x86_64`). Installieren: `adb install -r app-debug.apk`.

Selbsttest der Rechenregeln auf dem Gerät:
1. Beende die App (`adb shell am force-stop de.zeiterfassung.app`). Sonst läuft er nicht (Log: „Selbsttest übersprungen: App läuft schon“).
2. Starte ihn mit `adb shell am start -n de.zeiterfassung.app/.MainActivity --ez selbsttest true`.
3. Lies das Ergebnis mit `adb logcat -d -s Zeiterfassung`: „54 Rechenwerte, 0 Abweichungen, AES-256-GCM in Ordnung“.

Das Extra `selbsttest` wirkt nur in Debug- und Prüfbauten (Emulator-Bau oder ungestempelte Prüfversion). Die signierte Release-APK übergeht es.

### Wie die Hülle arbeitet
- **Start.**
  - Die Hülle zeigt sofort eine feste Ladeseite („Zeiterfassung startet …“). Sie ist hell oder dunkel nach der zuletzt in der App gewählten Farbe.
  - Die Hülle merkt sich das Thema aus `themaMelden` in ihren Einstellungen (`thema_dunkel`). Beim ersten Start folgt sie dem Gerät.
  - Ab Android 15 folgen Symbole der Leisten und Fenstergrund ebenso (seit 17.12.2026).
  - Ein Hintergrund-Faden packt die Oberfläche (`app/web`) in den App-Speicher, aber nur nach einer Installation oder einem Update (Merker `no_backup/web.stand` aus Version und Installationszeit).
  - Dann startet er Python (nicht mehr im Hauptfaden vor dem ersten Bild) und den Dienst der App.
  - Der Dienst läuft auf `127.0.0.1`, Port 8795 (`handy_start.HANDY_ANSCHLUSS`; belegt: freier Port). So behält der WebView bei jedem Start denselben Ursprung und damit seinen Speicher (letzte Sicherung von Hand, Darstellung; seit 30.11.2026).
  - Danach lädt die Hülle den Dienst in den WebView. Die Daten liegen in `files/daten`.
  - Das Log `adb logcat -s Zeiterfassung` nennt die Dauer der Stufen („Start: Oberfläche … ms, Python … ms“, „Dienst bereit“, „Seite geladen“).
- **Schutz vor anderen Apps:** Andere Apps im Gerät können Ports auf `127.0.0.1` erreichen.
  - Die Hülle erzeugt deshalb bei jedem Start ein zufälliges Geheimnis und gibt es nur ihrem WebView als Cookie mit.
  - Ohne das Geheimnis antwortet der Dienst mit 403. Im Emulator geprüft: von außen 403 auf alle Adressen, die App selbst läuft normal.
- Der WebView lädt nur die eigene Adresse. Unverschlüsselt ist allein `127.0.0.1` erlaubt (`network_security_config.xml`).
- Die Berechtigung `INTERNET` ist nötig, damit der WebView den Dienst im eigenen Gerät erreicht. Die App öffnet keine Verbindung nach außen.
- **Cloud-Ordner:** In der Kachel „Sichern“ öffnet „Cloud-Ordner wählen“ die Ordnerauswahl des Geräts.
  - Die Person wählt einen Ordner, zum Beispiel in Google Drive. Die App darf dann nur diesen einen Ordner lesen und schreiben.
  - `Wolke.java` überträgt vor jedem Lesen und nach jedem Schreiben zwischen diesem Ordner und dem Übergabe-Ordner `files/wolke`: eigene Dateien hinauf, Dateien anderer Geräte herunter. Was lokal aufgeräumt wird, entfernt sie auch im Ordner. Hat ein anderes Gerät seine Sync-Datei aus dem Ordner entfernt (und wir haben sie einmal geholt), verschwindet auch die lokale Kopie. Nennt der Anbieter keine Änderungszeit, lädt die App die Datei bei jedem Lauf neu (Kompromiss, seit 25.12.2026); antwortet er gar nicht, gilt der Ordner nicht als leer. Eine Datei über 65 MiB (`MAX_DATEI`) mit dem Namen einer Sicherung oder Sync-Datei überspringt die App, statt abzubrechen (Protokoll „Zu große Datei im Ordner übersprungen“); meldet der Anbieter keine Größe, gilt das alte Verhalten.
  - Andere Dateien im Ordner fasst die App nicht an.
  - Erteilt der Anbieter keine bleibende Freigabe (`SecurityException`), meldet die Hülle „Dieser Ordner kann nicht dauerhaft verbunden werden“ und übernimmt ihn nicht (seit 20.12.2026).
  - Seit 16.12.2026 schaltet die Wahl eines Cloud-Ordners „Automatisch synchronisieren“ ein, wenn vorher keiner gewählt war (wie in der Windows-App; `handy_start.ziel_setzen`). Hat die Person den Schalter schon selbst bedient, bleibt ihre Wahl.
  - Ein Google-Konto in der App oder ein API-Schlüssel ist nicht nötig.
- **Eigener Server hinter dem Anmeldedienst (seit 18.11.2026):**
  - Trage Adresse, Benutzername oder E-Mail-Adresse und Passwort einmal ein.
  - Die App speichert nur den Geräte-Schlüssel (`geraet.json`), nie das Passwort. Sie nutzt ihn nur für `/api/ablage`.
  - Mit Anmeldung geht es nur über https (ohne Schema nimmt die App https, http nur für 127.x).
  - Es gibt höchstens 10 Geräte je Person.
  - Mögliche Meldungen: Anmeldung nötig, Gerät abgemeldet (zum Beispiel nach neuem Passwort), gesperrt, Zertifikat nicht vertraut.
  - Der Server nimmt Sync-Dateien erst an, wenn dort ein Sync-Passwort festgelegt ist. Lege es erst am Server fest, dann am Gerät dasselbe (Meldung `sicherung.ABLAGE_OHNE_PASSWORT`).
  - Die Automatik prüft dann jede Minute die Liste der Ablage. Sie synchronisiert sofort, wenn ein anderes Gerät etwas abgelegt hat. Sonst synchronisiert sie alle 10 Minuten.
  - Nicht auf einem Gerät geprüft, nur durch Tests des Python-Teils.
- **Leisten ab Android 15 (seit 15.12.2026):**
  - Ab Zielstufe 35 zeichnet Android die App bis unter Status- und Navigationsleiste. Der WebView füllt den Bildschirm, damit der Hintergrund der Seite bis an den Rand reicht.
  - Padding am WebView wirkt dort nicht auf den Inhalt. Der Kopf lag deshalb unter der Statusleiste.
  - Darum gibt die Hülle die Höhe der Leisten in ganzen CSS-Pixeln als Variablen `--rand-oben` und `--rand-unten` an die Seite. Das geschieht bei jeder geladenen Seite neu (`MainActivity.mitRand`, `randAnSeite`).
  - Vor dem ersten Zeichnen holt `browserpruefung.js` die Werte schon über die Brücke `rand()`, damit der Kopf beim Start nicht springt.
  - `grundlage.css` nimmt für `--sicher-oben` und `--sicher-unten` das Größere aus diesen Variablen und `env(safe-area-inset-*)`.
  - Tastatur und seitliche Leisten im Querformat hält ein Rahmen um den WebView als Padding. `--rand-unten` ist nur der Teil der Leiste, den die Tastatur nicht deckt: bei angedockter Tastatur 0, bei schwebender bleibt er.
  - Die native Meldungsseite bekommt Padding ringsum.
  - Die Seite meldet ihr Thema über `ZeiterfassungHuelle.themaMelden("hell"|"dunkel")` (`darstellung.js`, auch bei „Automatisch“ der angewendete Wert). Danach stellt die Hülle Symbole der Leisten und Fenstergrund auf diese Wahl (`leistenNachThema`), auch nach einem Wechsel des Geräte-Themas.
  - Android 7 bis 14 bleibt ohne Edge-to-Edge. Die Leisten folgen dort dem Gerät (`res/values*/fenster.xml`).
- Die Hülle stellt ihren Prozess vor dem ersten WebView auf Deutsch (`deutschEinstellen`). Datumsfelder zeigen TT.MM.JJJJ so auch auf Geräten mit anderer Sprache.
- **Speichern und Wiederherstellen:**
  - Exporte (auch PDF) und die Sicherungsdatei speichert die Hülle über den „Speichern“-Dialog des Geräts (`ACTION_CREATE_DOCUMENT` mit Dateiname und Typ).
  - „Wiederherstellen“ benutzt die Dateiauswahl des Geräts. Gibt es keine (Dateien-App abgeschaltet), meldet die Hülle „Keine Dateiauswahl gefunden. Bitte die Dateien-App des Geräts einschalten.“ (seit 25.12.2026).
  - Seit 16.12.2026 nimmt die Oberfläche für PDF in der Hülle den Download statt `showSaveFilePicker`.
  - Fragt eine Seite trotzdem im Speichermodus (`FileChooserParams.MODE_SAVE`), bekommt sie den Speichern-Dialog, nie den Öffnen-Dialog. Der WebView überschrieb sonst die dort gewählte Datei. Andere Modi (Ordner) bekommen nichts.
  - Die Ablauf-Prüfung prüft im Rauchtest, dass „PDF“ im Monatsnachweis den Speichern-Dialog startet.
- **Sicherung des Geräts (Google-Konto):** `res/xml/backup_rules.xml` und `data_extraction_rules.xml` nehmen nur `daten/zeiterfassung.db` mit. Nicht dabei sind `geraet.json`, `demo.db`, `sicherung/` und der Übergabe-Ordner.

### Kurzbefehle am App-Symbol
- Langes Drücken auf das Symbol zeigt fünf feste Kurzbefehle: „Kommen Homeoffice“, „Kommen Büro“, „Gehen“, „Pause“, „Weiter“.
  - Die Kurztexte lauten „Homeoffice“, „Büro“, „Gehen“, „Pause“, „Weiter“. Pause und Weiter gibt es seit 16.12.2026.
  - Sie gelten ab Android 7.1. Auf Android 7.0 fehlen sie. Manche Startbildschirme zeigen nur die ersten vier.
  - Sie passen sich nicht an Module an.
- „Pause“ bucht nur bei laufender Uhr, nicht bei vergessenem Gehen. „Weiter“ bucht nur in einer Pause von heute. Sonst öffnet sich das Blatt der Stempeluhr. Die Wege sind dieselben wie in der Hauptkachel (`kurzbefehl` in `stempeluhr.js`).
- Aufbau: `res/xml/shortcuts.xml` (ids `kommen_ho`, `kommen_dst`, `gehen`, `pause`, `weiter`, Action `de.zeiterfassung.app.KURZBEFEHL`, Extra `kurzbefehl`), Texte in `res/values/strings.xml`, Eintrag `android.app.shortcuts` im Manifest. Es gibt keine Bibliothek.
- `MainActivity` nimmt einen Kurzbefehl nur über den nicht exportierten Alias `Kurzbefehl` an (Manifest).
  - Sie akzeptiert nur diese Action und nur einen der fünf Werte.
  - Nach dem Laden der eigenen Seite ruft sie `kurzbefehl("<id>")` der Oberfläche auf, mit der Konstanten aus ihrer Liste, nie mit Text aus dem Intent.
  - Keine Adresse stempelt.
  - Jeder Kurzbefehl zählt einmal. Drehen, Neuaufbau und Start aus den Letzten Apps stempeln nicht erneut.
- Im Emulator (Android 17, API 37) sind die Kurzbefehle geprüft (kalt und warm; 25. bis 27.12.2026), auf einem echten Gerät nicht. Steht ein Blatt mit ungespeicherten Eingaben offen, fragt die Oberfläche vor dem Buchen „Änderungen verwerfen?“ (seit 28.12.2026); bei nein wird nichts gebucht. Der Tipp trägt seine Zeit: Bucht die Oberfläche erst nach mehr als 2 Minuten (`KURZBEFEHL_FRIST_MS` in `MainActivity.java`, etwa nach einem beendeten Prozess), bucht sie nicht, und ein Hinweis sagt „Nichts gebucht“.
- Fremde Apps können keinen Kurzbefehl auslösen: Der Alias ist nicht exportiert, die exportierte Activity übergeht das Extra (seit 08.12.2026).
- Gerätetest: Drücke das Symbol lange und sieh die fünf Einträge (manche Startbildschirme zeigen nur vier). Tippe je einmal bei geschlossener und bei offener App. Prüfe Buchung und Rückgängig.
- Nach „Kommen Homeoffice“ und „Kommen Büro“ zeigt die App wie bei „Kommen“ in der App kurz die Leiste „Rückgängig“ (15 Sekunden). Sie hält die gestartete Uhr wieder an. Die Tage bleiben unberührt.
- Die laufende Stempeluhr wandert seit 16.12.2026 mit dem Synchronisieren auf die anderen Geräte (Sync-Format 13).

### Widget am Startbildschirm (seit 29.11.2026)
- „Stempeluhr“ steht in der Widget-Liste des Startbildschirms. Es zeigt:
  - „HO seit 07:30“ (bzw. „Büro seit …“; von einem früheren Tag mit Datum),
  - die Dauer als hh:mm,
  - oben eine kleine, gedämpfte Kopfzeile „Zeiterfassung“ mit dem Zustand („läuft“, „Pause“ oder nichts), unten eine Fußzeile wie die Kachel „Heute“ (seit 27.12.2026): mit Uhr „Soll 08:00 · erreicht um 16:30“ (`soll_erreicht_um` von GET /api/stempel), ohne Uhr „Heute 04:12 von 08:00“, an einem freien Tag „Kein Arbeitstag“,
  - in einer Pause von heute „Pause seit 12:00“,
  - sonst „Keine Zeit läuft“.
- Knöpfe: „Homeoffice“ und „Büro“ ohne laufende Uhr, „Pause“ und „Gehen“ mit laufender Uhr, „Weiter“ in einer Pause. Ein Tipp auf die Fläche öffnet die App.
- Aufbau: `Widget.java` (AppWidgetProvider, Empfänger nicht exportiert, nur `APPWIDGET_UPDATE`), `res/xml/widget.xml` (`updatePeriodMillis="0"`), `res/layout/widget.xml`, Farben in `res/values/widget.xml` und `res/values-night/widget.xml`. Es gibt keine neue Bibliothek, kein neues Recht, kein Netz.
- Die Knöpfe starten die App über den Alias `Kurzbefehl` mit denselben festen Kurzbefehlen wie oben. Die PendingIntents sind unveränderlich, `CLEAR_TOP|SINGLE_TOP` greift bei offener App über `onNewIntent`. Das Widget bucht nie selbst.
- Den Stand meldet die eigene Seite bei jeder Anzeige der Stempeluhr über `ZeiterfassungHuelle.uhrMelden(beginn, art, pause, soll, meldung)` (`widgetMelden` in `stempeluhr.js`).
  - Zeitpunkte sind ms seit 1970, 0 = keiner. Gerechnet wird nur von der Seite und dem Dienst.
  - `Widget.uhrSetzen` nimmt nur „ho“/„dst“ und einen Beginn bis eine Minute in der Zukunft.
  - Eine Pause nimmt es nur ohne laufende Uhr, nicht in der Zukunft und nur von heute (eine Pause von gestern zeigt es nicht mehr). „erreicht um“ nimmt es nur mit laufender Uhr und höchstens zwei Tage von jetzt.
  - Es rundet den Beginn auf die Minute. Es schreibt nur bei Änderung in die Einstellungen der Hülle (nicht in die Sicherung).
  - Text aus der Seite gelangt nie ins Widget.
  - Die Fußzeile braucht zwei Zahlen, die die Seite beim Zeichnen der Kachel „Heute“ meldet (`ZeiterfassungHuelle.tagMelden(soll, ist)`, `widgetTagMelden` in `stempeluhr.js`): Tagessoll in Minuten (0 freier Tag, -1 Abwesenheit) und das Ist ohne laufende Uhr (-1 mit Uhr). Die Hülle formatiert nur. Eine Meldung von gestern gilt nicht (`Widget.fuss`); ändert sich der Stand der Uhr (Kommen, Pause, Gehen), vergisst die Hülle das Ist, bis die Seite neu meldet, damit es nie veraltet zeigt. Ohne Meldung (App noch nie geöffnet) fehlt die Fußzeile. Bearbeitest du den heutigen Tag ohne die Startseite zu öffnen, bleibt das Ist bis dahin alt; die Grenze steht in „Neu in 1.1“.
  - Kopf- und Fußzeile richten sich nach der Höhe (`getAppWidgetOptions`, `onAppWidgetOptionsChanged`, Schrift 100 %): ab 148 dp beide, ab 130 dp nur die Fußzeile, darunter keine; bei Systemschrift über 130 % keine von beiden (sonst schnitte die Breite die Zeilen ab). Schon abgelegte Widgets behalten ihre Größe, `minHeight` bleibt 130 dp.
- Die Dauer zählt der Startbildschirm selbst weiter (seit Durchgang 11, 27.12.2026): ein `TextClock` mit fester Zeitzone `GMT±hh:mm` (höchstens 12 Stunden, siehe unten), die „jetzt minus Beginn“ als `HH:mm` zeigt (`Widget.dauerZone`, auch bei 12-Stunden-Anzeige des Geräts, ohne Sommerzeit). Es gibt keinen Alarm je Minute mehr, das Widget steht darum auch im Akku-Sparmodus nicht still.
  - Ab 24 Stunden Dauer (Uhr vergessen) zeigt ein `Chronometer` des Systems `h:mm:ss`; den Wechsel löst ein einziger einmaliger, ungenauer Alarm (`AlarmManager.RTC`, ohne Wecken, kein Recht) aus. Im Sparmodus kommt er später; bis dahin zeigt die Uhr `00:00` und zählt neu.
  - Fehler vom 27.12.2026: Der Versatz stand zuerst als `GMT-hh:mm` bis 23:59. Android 17 wertet die Zone über java.time aus, das nur Versätze bis 18 Stunden kennt, und nahm sonst die Zone des Geräts: Das Widget zeigte die Uhrzeit statt der Dauer, sobald der Beginn (in UTC) nach 18:00 lag. Jetzt steht ein Versatz über 12 Stunden als `GMT+(24 h minus Versatz)` (zeigt modulo 24 Stunden dasselbe).
  - Der Vorlesetext der Dauer ist fest „Dauer“ (`widget_dauer_beschriftung`), nie die Zahl (sie wäre im Sparmodus sofort veraltet); TalkBack liest Beschriftung und Anzeige.
- Nach einem Neustart des Geräts zeigt das Widget Beginn und Dauer wieder richtig (Emulator, API 37, 26.12.2026). Im Akku-Sparmodus zählt es mit (Emulator, API 37, 27.12.2026, siehe OPTIMIERUNG Durchgang 11).
- Grenze: Der Stand ist der zuletzt in der App gesehene.
  - Die laufende Stempeluhr wird synchronisiert (seit 16.12.2026, Sync-Format 13).
  - Bucht ein anderes Gerät oder der Server, zeigt das Widget den neuen Stand, sobald die geöffnete App den Stand synchronisiert hat. Sonst zeigt es ihn erst nach dem nächsten Öffnen der App.
  - Ein Tipp auf „Gehen“ ohne laufende Uhr öffnet dann nur das Blatt der Stempeluhr.

### Benachrichtigung, solange die Uhr läuft (seit 16.12.2026)
- `Uhrmeldung.java` zeigt eine leise Benachrichtigung: eigener Kanal „Stempeluhr läuft“, `IMPORTANCE_LOW`, unter Android 8 `PRIORITY_LOW`, `setOngoing`.
  - Sie nennt Ort und Beginn, die laufende Zeit (Chronometer des Systems) und „Soll um“.
  - Sie hat die Knöpfe „Gehen“ und „Pause“. Das sind dieselben festen Kurzbefehle über den Alias `Kurzbefehl` wie beim Widget, mit eigenen Request-Codes.
  - Gebucht wird nur in der Seite.
- Sie erscheint nur, wenn alle drei Dinge gelten:
  - Die Uhr läuft.
  - Benachrichtigungen sind erlaubt (`POST_NOTIFICATIONS` der Erinnerung). Gefragt wird ab Android 13, sobald die App eine laufende Uhr zeigt, einmal je Prozess.
  - Der Schalter ist an (Einstellungen → Aussehen, Kachel „Benachrichtigung“; nur auf diesem Gerät, ab Werk an).
- Es gibt kein neues Recht und keinen Dienst im Vordergrund.
- Sie wird bei jeder Meldung der Seite neu gezeichnet, nach erteiltem Recht und nach Neustart oder neuer Version (`Erinnerung.onReceive`).
- Grenzen:
  - Ab Android 14 lässt sie sich trotzdem wegwischen. Sie kommt mit der nächsten Meldung der Seite wieder.
  - Bucht ein anderes Gerät, stimmt sie wie das Widget erst nach dem Öffnen der App.
  - Zeitzone (Entscheidung des Entwicklers 27.12.2026): Die Uhr zeigt überall die Uhrzeit ihrer Buchung. Die Seite meldet der Hülle vor jedem Stand die Wanduhr, in der sie zeigt (`uhrZone`); weicht sie von der Zone des Geräts ab, formatieren Meldung, Widget und Erinnerung in dieser Zone (`Widget.zone`, `Widget.seit(c, …)`). Grenze: Der Versatz ist fest, eine Sommerzeit-Umstellung der fremden Zone mitten in der Uhr zählt nicht mit.
  - Im Emulator (API 37) geprüft, auch Neustart, „Beenden erzwingen“, Mitternacht und Zeitumstellung (26. und 27.12.2026); auf einem echten Gerät nicht.
- **Uhr von einem anderen Gerät** (Entscheidung des Entwicklers 16.12.2026):
  - Übernimmt der Sync eine laufende Uhr mit fremder Kennung (`sync._fremde_uhr`, gemerkt in `geraet.json` unter `sync_fremde_uhr`), nennt `GET /api/stempel` sie als `fremd` {kennung, name}.
  - Die Seite meldet sie einmal je Kennung (`fremdeUhrMelden` in `stempeluhr.js`, Toast in jeder Fassung) und ruft die Brücke `uhrFremdMelden(seit, name)`.
  - `Uhrmeldung.fremd` zeigt dann im selben leisen Kanal „Kommen um hh:mm auf <Gerät> – die Uhr läuft auch hier“. Sie hat eigene Kennung 3 und lässt sich wegwischen.
  - Das geschieht nur mit Schalter an und erlaubten Benachrichtigungen.
  - Die Uhrzeit steht nur als hh:mm. Der Name hat höchstens 40 Zeichen ohne Steuerzeichen, sonst steht „einem anderen Gerät“.
  - Sie kommt erst, wenn die Seite das nächste Mal zeichnet, nicht aus dem reinen Hintergrund-Sync.
  - Der Name ist der des Geräts, das den Satz zuletzt geschrieben hat.

### Benachrichtigung „Gehen vergessen?“ (seit 29.11.2026)
- Sie erscheint, wenn alle drei Dinge gelten:
  - Die Stempeluhr läuft nach dem Ende der Regelarbeitszeit (ab Werk 20:00).
  - Sie hat vor diesem Ende begonnen (seit 05.12.2026).
  - „Nach der Regelarbeitszeit an Gehen erinnern“ ist an.
- Dann zeigt die Hülle die Benachrichtigung „Gehen vergessen?“, auch bei geschlossener App.
  - Sie nennt Beginn, Ort und den Satz zur Kappzeit (Wortlaut wie das Blatt der App, `res/values/strings.xml`).
- Tippen öffnet die App (MAIN/LAUNCHER). Dort fragt das Blatt.
- Eine Regel gilt für alle Fassungen.
  - Die Seite rechnet den Zeitpunkt (`erinnerungMelden` in `stempeluhr.js`, dieselbe Grenze `regelzeitEnde` wie die Rückfrage, Ortszeit).
  - Sie meldet bei jeder Anzeige der Uhr nur die Zahl über `ZeiterfassungHuelle.erinnerungMelden(zeitpunkt)`.
  - 0 heißt keine Erinnerung. Das gilt bei: gegangen, Schalter aus, Regelzeit aus, Beginn am Ende der Regelarbeitszeit oder danach, früherer Tag, Demo, Stempeluhr aus.
- `Erinnerung.java` ist ein BroadcastReceiver, nicht exportiert, Filter nur für Neustart, neue Version und erteiltes Recht für genaue Alarme. Er plant nur bei Änderung zwei Alarme (`RTC_WAKEUP`: GENAU und RUHE). Seit 27.12.2026 (Entscheidung des Entwicklers) hat die App das Recht `SCHEDULE_EXACT_ALARM` (nie `USE_EXACT_ALARM`):
  - Mit Recht (oder vor Android 12) ist GENAU ein `setExactAndAllowWhileIdle`; wird das Recht zwischen Abfrage und Stellen entzogen, fängt `wecken` die `SecurityException` und plant das Fenster. Ohne Recht bleibt es beim Fenster (10 Minuten) plus RUHE, wie vorher.
  - Wird das Recht erteilt (Broadcast `ACTION_SCHEDULE_EXACT_ALARM_PERMISSION_STATE_CHANGED`, Filter im Manifest), stellt `Erinnerung.neuPlanen` sofort neu. Beim Entziehen beendet Android die App und löscht alle Alarme; der nächste Start meldet den Zeitpunkt wieder und plant ungenau.
  - Oberfläche: Brücke `alarmRechtFehlt()` und `alarmRechtOeffnen()` (nur von der eigenen Seite). In den Einstellungen unter „Gehen vergessen nach“ steht, nur in der Android-App, nur bei eingeschalteter Erinnerung und fehlendem Recht, ein Satz mit dem Knopf „Pünktlich erinnern erlauben“. Er öffnet `ACTION_REQUEST_SCHEDULE_EXACT_ALARM` der App, sonst die App-Einstellungen. Die App fragt nie von selbst.
  - Vorher gab es nur `setAndAllowWhileIdle`. Android legt das bei einem Zeitpunkt Stunden voraus in ein Fenster von bis zu einer Stunde (am Emulator gemessen: +47 min).
  - Der genaue Alarm nutzt `setExactAndAllowWhileIdle` bis Android 11 oder wenn `canScheduleExactAlarms()` schon wahr ist. Sonst nutzt er `setWindow` mit 10 Minuten, dem kürzesten Fenster ohne das Recht.
  - Dazu kommt weiter der ungenaue `setAndAllowWhileIdle`, weil `setWindow` im Tiefschlaf (Doze) bis zum nächsten Wartungsfenster wartet.
  - Im Tiefschlaf kommt die Erinnerung bis zu 1 Stunde nach dem Soll (am Emulator mit erzwungenem Doze gemessen: 61 Minuten bei Beginn um 08:00 und Soll 20:01), weil Android das Fenster eines ungenauen Alarms aus der Vorlaufzeit bis zu einer Stunde rechnet. Genauer ginge nur mit dem Recht für genaue Alarme.
  - Im Akku-Sparmodus schiebt Android `setWindow` auf; die Erinnerung kommt über den ungenauen Alarm, also bis zu 1 Stunde nach dem Soll. Das Widget zählt dort mit, weil es keinen Alarm braucht (`TextClock`). `setAndAllowWhileIdle` für einen Minutentakt war keine Lösung: Android begrenzt solche Alarme im Sparmodus (rund 7 je Stunde), dann bliebe auch die Erinnerung liegen (am Emulator gemessen; ein Test hält das Widget frei davon: `test_gegen_dbg9_2712_android`).
  - Wer zuerst kommt, zeigt. Der zweite findet den Merker „gezeigt“ und zeigt nichts. Die Prüfung und das Setzen des Merkers laufen gesperrt in `Erinnerung.zeigen` (seit 20.12.2026), auch wenn im kalten Prozess zwei Fäden zugleich fertig werden.
  - Das Recht für genaue Alarme trägt die App ein, fragt aber nie von selbst; die Person erlaubt es per Knopf in den Einstellungen.
  - Bei 0 löscht sie Alarm, Benachrichtigung und den Merker „gezeigt“ (je Zeitpunkt einmal).
  - Nach `BOOT_COMPLETED` und `MY_PACKAGE_REPLACED` plant sie einen noch nicht gezeigten Zeitpunkt von heute neu (Recht `RECEIVE_BOOT_COMPLETED`).
  - Wird das Recht für Benachrichtigungen erteilt, während die Erinnerung fällig ist, zeigt sie sie sofort.
  - Läuft der Dienst im Prozess, fragt sie vor dem Zeigen `handy_start.uhr_laeuft()`. Nach einem Sync erkennt sie so auch „Gehen“ von einem anderen Gerät.
  - Im kalten Prozess (nur der Alarm hat die App geweckt; seit 30.11.2026) startet sie in einem eigenen Faden (`goAsync`) Python unter `MainActivity.START_SPERRE` und ruft `handy_start.vor_erinnerung`.
    - Das ist ein Sync-Durchgang wie die Automatik (Cloud-Ordner, eigener Server, GitHub; nur ohne Eingabe, `sync.automatik_schritt`), höchstens 8 s (`VOR_ERINNERUNG_FRIST`).
    - Danach gilt der Stand der Uhr aus der Datenbank. Bei Fehler oder überschrittener Frist zeigt sie wie bisher.
  - Öffnet die Person die App währenddessen, wartet ihr Start auf die Sperre. Nie laufen zwei Dienste an einer Datei.
  - Nach einem Sync mit neuem Stand holt die Seite die Uhr neu (`stempelAuffrischen`) und meldet 0.
  - Neue Rechte gibt es nur `POST_NOTIFICATIONS`, `RECEIVE_BOOT_COMPLETED` und seit 27.12.2026 `SCHEDULE_EXACT_ALARM` (die Person erlaubt es selbst). Die App fragt ab Android 13 erst, wenn eine Erinnerung ansteht, höchstens einmal je Prozess. Bei Ablehnung zeigt sie nichts.
  - Es gibt keine neue Bibliothek. Netz gibt es nur zu den eigenen Sync-Zielen.
- Grenzen:
  - Nach „Beenden erzwingen“ löscht Android die Alarme, bis die App wieder geöffnet wird. Android schickt danach auch kein `BOOT_COMPLETED`.
  - Beim nächsten Öffnen meldet die Seite den Zeitpunkt wieder. Ein neuer Prozess plant neu (`Erinnerung.geplant` gilt je Prozess).
  - Ohne Sync-Ziel weiß ein kalter Prozess nichts von einem „Gehen“ auf einem anderen Gerät.
  - Ohne Tiefschlaf kommt die Benachrichtigung höchstens 10 Minuten nach dem Zeitpunkt. Im Tiefschlaf (Gerät lange still mit dunklem Bildschirm) kommt sie bis zu einer Stunde später (ungenauer Alarm).
  - Im Emulator mit Android 8 und 11 (Abbilder ohne Play Store, WebView 83 und älter) zeigt die App seit 30.11.2026 die Meldung zur alten WebView (siehe unten).

### Mindestversion der WebView (seit 30.11.2026)
- Die Oberfläche braucht Chromium 125.
  - `round()` für ganze Pixel braucht 125 (seit 02.12.2026, vorher 111). `color-mix` braucht 111, `:has` 105, `Object.hasOwn` 93, `??=` 85.
  - Seit Runde 4 am 30.11.2026 gilt eine höhere Grenze als vorher (93).
- `MainActivity.webViewZuAlt` liest beim Start die Version. Ab Android 8 nutzt sie `WebView.getCurrentWebViewPackage()`, sonst „Chrome/NN“ aus `WebSettings.getDefaultUserAgent`.
- Ist die Version älter, zeigt die App statt der Oberfläche den festen Text `webview_alt` mit dem Knopf „Im Play Store öffnen“. Der Dienst startet dann nicht.
  - Der Knopf öffnet `market://details?id=<Paket des Anbieters>`, ohne Play Store die https-Adresse, beides nur als Intent.
- `WEBVIEW_MIN` und `CHROME_MIN` in `app/web/browserpruefung.js` sind dieselbe Zahl (Test).
- `browserpruefung.js` (ES5, vor allen Skripten, nicht im Bündel: `buendel.VORAB`) meldet einen zu alten Browser in jeder Fassung lesbar, statt eine leere Seite zu lassen.
  - Die Prüfung läuft über Merkmale, weil die Schutzregel `eval` verbietet: `Object.hasOwn`, `Array.prototype.at` und `CSS.supports` für `color-mix` und `selector(:has(a))`.
  - So greift sie auch in Safari und Firefox ohne Chrome-Versionsnummer. Safari braucht ab 17.2 `mod()` mit % und px und Lookbehind.
  - `sw.js` hält sie offline mit.

### Signierte APK (seit 16.11.2026)
- Die Debug-APK (`assembleDebug`) ist mit dem Debug-Schlüssel des Rechners signiert und nur zum Testen gedacht. Zum Verteilen gilt die signierte Release-APK.
- Schlüssel: Er liegt außerhalb des Projekts. Der Ordner enthält `zeiterfassung-release.jks` und `keystore.properties` (`storeFile`, `storePassword`, `keyAlias`, `keyPassword`).
  - Nie ins Git (`.gitignore` schließt `*.jks` aus). Bewahre ihn sicher auf (Passwort-Tresor): Ohne ihn lässt sich die installierte App nicht mehr aktualisieren.
- Neuen Schlüssel erzeugen (einmalig, nur wenn es noch keinen gibt): `keytool -genkeypair -v -keystore zeiterfassung-release.jks -keyalg RSA -keysize 4096 -validity 10000 -alias zeiterfassung`.
- Bauen: Setze `ZEITERFASSUNG_SCHLUESSEL=<Pfad zu keystore.properties>`, dann `gradlew assembleRelease`.
  - Ohne die Variable entsteht die Release-APK unsigniert (`app-release-unsigned.apk`).
  - Von Hand signieren geht mit `apksigner sign --ks <Schlüsseldatei> --out zeiterfassung.apk app-release-unsigned.apk` (in den Build-Tools des SDK).
  - Prüfen: `apksigner verify --print-certs app/build/outputs/apk/release/app-release.apk`.
- Verteilen: `python ../../fertige_apps.py` legt die APK nach `fertige-apps/android/`, mit Anleitung als README (Verweis aufs Wiki). Ohne Store kopierst du die signierte APK direkt auf das Handy und installierst sie.
- Play Store (blockiert, braucht den Besitzer der App): Google-Play-Entwicklerkonto (einmalig 25 USD), App-Bundle (`./gradlew bundleRelease`), Datenschutzerklärung, Angaben zur Datensicherheit.
- Werkzeuge: Gradle 9.9.4, Android-Plugin 9.5.3, Chaquopy 17.2.0.
  - In der APK stecken Python 3.15.0 und SQLite 3.53.4 (aus den Bibliotheken der APK gelesen). OpenSSL 3.5.10 mit den zwei Korrekturen steckt in der APK (eigener Bau, unten); die laufende App meldet 3.5.10 (Emulator-Prüfung `pruef_emulator.py openssl` und `openssl-voll` am 27.12.2026 bestanden).
  - Chaquopy 17.2.0 bringt für die Reihe 3.15 die Fassung 3.15.0 mit. python.org ist bei 3.15.3.
  - OpenSSL 3.5.10 mit den Korrekturen für CVE-2026-120664 und CVE-2026-95690 (seit 26.12.2026): Chaquopy 17.2.0 bringt 3.5.9 mit. Beim Bau ersetzt `werkzeuge/bauen/android_openssl.py` die Bibliotheken `libssl_python.so` und `libcrypto_python.so` (`arm64-v8a` und `x86_64`) durch die eigenen. OpenSSL 3.5.11, das beide Lücken behebt, war am 26.12.2026 nicht veröffentlicht (auch nicht in github.com/beeware/cpython-android-source-deps, neuester Tag `openssl-3.5.10-0`); darum baut `werkzeuge/bauen/openssl_eigen_bauen.py android` (WSL, NDK r27c) das Rezept von beeware (Tag `openssl-3.5.10-0`) mit dem Quelltext 3.5.10 und genau den zwei Korrektur-Commits. Die Bibliothek meldet sich weiter als „OpenSSL 3.5.10“; den Beleg liefern die festen Summen im Bau.
    - `build.gradle` ruft das Skript nach Chaquopys Aufgabe `generate<Bauart>PythonJniLibs` auf. Die Archive und die Bibliotheken darin werden gegen ihre SHA-256 geprüft, die Fehlersuch-Teile mit `llvm-strip --strip-all` aus dem NDK entfernt (wie Chaquopy).
    - Der Bau lädt nichts. Die zwei Archive des eigenen Baus liegen in `build/openssl-android-3.5.10-korr` (Arbeitskopie oder Hauptarbeitskopie; die amtlichen in `build/openssl-android-3.5.10` bleiben als Rückweg) oder in dem Ordner, auf den `OPENSSL_ANDROID_ORT` zeigt. Fehlt die Ablage, stimmt eine Summe nicht, fehlt das NDK oder eine Bibliothek, bricht der Bau ab, nie ein stiller Rückfall auf 3.5.9.
    - Bringt ein neues Chaquopy-Target dieselbe oder eine neuere Fassung mit, bricht der Bau ebenfalls ab: dann den Ersatz streichen (Skript, Aufruf in `build.gradle`, Baustein `openssl-android`).
    - `libssl_chaquopy.so` und `libcrypto_chaquopy.so` sind nur Stümpfe (3,5 KB), die von den `_python`-Bibliotheken abhängen (NEEDED), und bleiben unverändert.
    - Am Gerät prüfen (Emulator mit `adb root`): `py -3.15 werkzeuge/pruefen/pruef_emulator.py openssl [<APK>]` vergleicht die Bibliotheken, die die laufende App geladen hat (`/proc/<pid>/maps`), mit denen der APK und nennt Fassung und SHA-256.
    - Nach jedem OpenSSL-Austausch zusätzlich (Emulator-APK mit `-Pemulator` installiert, kein `adb root` nötig): `py -3.15 werkzeuge/pruefen/pruef_emulator.py openssl-voll [<APK>]` prüft im Prozess der App PBKDF2, AES-GCM, Ed25519, Sicherung, TLS (gültig, abgelaufen, falscher Name, unbekannte CA) und Synchronisieren gegen Attrappen am Rechner (Rückgabe 0 gut, 1 Befund, 2 nicht durchführbar); der Einstieg (`src/emulator`) steckt nur in der Emulator-APK.
    - CVE-2026-120664 und CVE-2026-95690 (beide Low) sind mit dem eigenen Bau behoben (Korrektur-Commits `7b8b7696…` und `efa1372d…` von OpenSSL, Zweig 3.5). Sobald amtliche Archive ab 3.5.11 in der Ablage liegen, ersetzen sie den eigenen Bau (ENTWICKLER, „OpenSSL der Android-App“).
    - Gegenprobe des Baus (26.12.2026): ohne die Korrekturen gebaut ist `libssl_python.so` Byte für Byte die amtliche (SHA-256 gleich), `libcrypto_python.so` unterscheidet sich nur in Bauzeit und NDK-Pfad (zwei Zeichenketten); die exportierten Symbole des eigenen Baus sind je Bibliothek und Architektur gleich denen der amtlichen 3.5.10 (5 873 in libcrypto, 603 in libssl), alle LOAD-Abschnitte auf 16 KiB (0x4000) ausgerichtet.
  - Die 13 CVEs gegen 3.5.9 sind „Low“ und treffen keinen Weg der App (OPTIMIERUNG).

### Geprüft im Emulator (16.11.2026, Android 14, Bild `../doku/android-emulator-start.png`)
- Nachtrag 20261116.0700 (AES): Der Selbsttest im Emulator meldete damals „37 Rechenwerte, 0 Abweichungen, AES-256-GCM in Ordnung“.
  - Die Dateien vom 15.11.2026 lagen dort noch im Format 1.
  - Nach „Jetzt synchronisieren“ war die eigene Datei im Format 2. Die fremde alte Datei las die App weiter.
  - Nicht erneut geprüft: Sicherung und Wiederherstellen über die Oberfläche.
- Nachtrag 20261116.1110 (Python 3.15):
  - Die signierte APK ließ sich über die 20261116.1020 installieren. Die Daten blieben.
  - Der Selbsttest meldete „37 Rechenwerte, 0 Abweichungen, AES-256-GCM in Ordnung“.
  - Die Übersicht zeigte die alten Daten. „Jetzt sichern“ meldete „Gesichert.“.
  - Nicht erneut geprüft: Synchronisieren, Wiederherstellen, PDF, Cloud-Ordner wählen.
- Nachtrag 20261116.1020 (komplette Prüfung):
  - Debug-APK über den alten Daten: Stempeluhr, „Heute eintragen“, Monats-PDF über den Speichern-Dialog, „Jetzt sichern“, „Jetzt synchronisieren“, Konflikt entschieden, Wiederherstellen aus der Sicherung, von außen ohne Geheimnis 403.
  - Signierte Release-APK: frisch installiert, Tag eingetragen, Cloud-Ordner gewählt, Passwort festgelegt, gesichert, Neustart. Danach Update auf die nächste signierte Fassung mit erhaltenen Daten.
  - Nicht geprüft: arm64, echte Geräte, echtes Google Drive.

Geprüft (Stand 16.11.2026):

- Start (rund 1,3 s bis zum Fenster, Dienst bereit kurz danach).
- Selbsttest „37 Rechenwerte, 0 Abweichungen“ (heute sind es 54).
- Übersicht im Handy-Design, Tag speichern.
- PDF erzeugen und über den Dialog des Geräts speichern (Datei beginnt mit `%PDF`).
- Fremde Host-Angabe abgelehnt (421).
- Passwort setzen. „Cloud-Ordner wählen“ öffnet die Ordnerauswahl.
- Nach der Wahl von „Documents“: „Jetzt sichern“ legt die verschlüsselte Datei in den Ordner (Anfang `ZEITSICH`, kein lesbarer Datenbank-Kopf).
- Synchronisieren legt `abgleich-….zsich` ab.
- Die Datei eines zweiten Geräts im Ordner liest die App erst mit Passwort („ein Gerät, eine Änderung übernommen“).
- Ein Konflikt erscheint in der Liste.
- Nach Beenden und Neustart sind Daten, Ordner und Passwort noch da.

## iPhone und iPad
Eine native iOS-App gibt es nicht (Entscheidung 18.11.2026). Auf iPhone und iPad läuft die Web-App auf iOS:
1. Öffne die Seite (GitHub Pages oder eigener Server) in Safari.
2. Tippe auf Teilen → „Zum Home-Bildschirm“.
3. Starte die App vom Home-Bildschirm.

Mehr steht in `web/README.md`.

## Oberfläche (Stand 20.11.2026, Nachträge bis 30.11.2026)

Die Handy-Fassungen zeigen dieselbe Oberfläche wie die Web-Fassung. Die Nachträge unten nennen, was sich seit 20.11.2026 geändert hat.

**Aufbau und Aussehen**
- Stil: Glas.
- Farbe: ab Werk Automatisch (folgt dem System, seit 05.12.2026). Wählbar sind Hell, Dunkel oder Automatisch.
- Dazu 6 Akzentfarben.
- Glaseffekt: An ab Werk, Aus. Hintergrund: Aurora ab Werk, Verlauf, Uni. Beides gilt nur auf dem Gerät.
- Acht Bereiche mit Reitern. Am Handy gibt es eine Tableiste (Live-Stand, Zeit, Kommen/Gehen, Homeoffice, Abwesenheit). Der Rest steht hinter „Menü“.
- Seit 23.11.2026 gab es oben ein rundes „?“ mit der Hilfe zur offenen Seite.
- Seit 29.11.2026 standen oben Hilfe, Suche, Synchronisieren, Hell/Dunkel und Heute in dieser Folge. Die aktive Seite der Tableiste trägt eine in der Akzentfarbe getönte Pille (Stand 30.11.2026).

**Live-Stand (Stand 30.11.2026)**
- Unter der Hauptkachel stehen ab Werk die Kacheln „Heute“ und „Diese Woche“. Dann folgen Gleitzeit, Zu tun und die Quoten.
- Das Band der laufenden Stempeluhr fehlt dort.
- Seit 16.12.2026 stehen rote und gelbe Einträge von „Zu tun“ direkt unter der Hauptkachel. Die übrigen stehen in der Kachel „Hinweise“.
- Die Hauptkachel zeigt mit dem Knopf „Notiz“ die Notiz von heute.

**Neu seit dem ersten Stand:**
- das Raster im Monat,
- das Blatt zum Bearbeiten des Tages,
- die Leiste „Rückgängig“,
- der Monatsnachweis,
- „Daten prüfen“ und „App prüfen“ (Seite Sicherung),
- die geführte Einrichtung des Synchronisierens.

**Monatsnachweis (seit 16.12.2026)**
- Er ist ab Werk nur im Profil „Nur Büro“ an.
- In anderen Profilen schaltest du ihn unter Einstellungen → Module und Profile ein.
- Beim Update schaltet die App ihn einmal aus, außer bei „Nur Büro“ oder „kein Homeoffice“.

**Stempeluhr und Kappzeit (seit 26.11.2026)**
- Die Stempeluhr hat die Knöpfe „Pause“ und „Weiter“.
- Zeit außerhalb der Regelarbeitszeit oder über der Tagesgrenze zählt als Kappzeit (Seite Tag, Monatsnachweis, CSV).
- Du stellst sie unter Einstellungen → Arbeitszeit und Regeln ein.
- Die Beschreibung steht in der README, Abschnitt „Bedienung“.

**Tastenkürzel am Rechner:** K = Kommen, G = Gehen, P = Pause/Weiter, ? = Liste der Kürzel. Abschaltbar unter Einstellungen → Aussehen → Tastenkürzel.

**Seit 05.12.2026:**
- Die Symbole oben standen an festen Plätzen (Hilfe, Suche, Synchronisieren, Hell/Dunkel, Heute, Menü). Je Seite fiel keines weg.
- Die Hauptkachel hat bei laufender Uhr einen Knopf „Pause“.
- Die Seite Tag zeigt an Tagen mit Uhrzeiten eine Leiste über die Regelarbeitszeit und darunter, woraus die Pause besteht.
- „Krank eintragen“ (Seite Krankmeldungen) trägt mehrere Kranktage am Stück ein.
- „Urlaub planen“ steht in der Kachel Erholungsurlaub.
- Die Kachel „Brückentage“ zeigt für das gewählte Jahr die 3 besten Vorschläge. Die übrigen stehen unter „Alle Vorschläge“.
- Urlaub und Sondertage öffnen im laufenden Jahr.
- Rückfragen nennen auf beiden Knöpfen, was passiert („Änderungen verwerfen“, „Weiter bearbeiten“). Schließen verwirft nie ungefragt.
- Schalter haben eine Trefferfläche von mindestens 44 px.
- Eine abgelehnte Eingabe zeigt den Fehler am Feld.

**Seit 09.12.2026 (D12) fehlt das „?“ oben**, und die Folgen der Symbole vom 29.11. und 05.12.2026 gelten nicht mehr.
- Am Handy stehen oben rechts Suche, Synchronisieren und Menü. Die Hilfe zur Seite steht im Menü unter „Hilfe zu …“.
- Am Rechner stehen oben rechts Suche, Synchronisieren, Hell/Dunkel und Heute. Hilfe und Abmelden stehen in der Seitenleiste. Die Hilfe öffnet den Abschnitt zur gezeigten Seite.

**Seit 29.11.2026 (Debugging):**
- **Erholungsurlaub** und **Angesparter Urlaub** sind getrennte Konten. Bei „Urlaub planen“ teilt das Feld „Davon Angesparter Urlaub“ einen Antrag auf beide (nur mit dem Modul und einem freien Konto).
- In einem Elternzeit-Abschnitt (0 Std.) lässt sich kein Urlaub mehr eintragen.
  - Ältere solche Einträge und alte Urlaubstage an Nicht-Werktagen zählen nicht mehr. Sie bleiben stehen und zeigen einen Hinweis („Zählt nicht: …. Bitte ändern oder leeren.“).
- Der Schalter „Urlaub bei Elternzeit kürzen (§ 17 BEEG)“ (Einstellungen → Arbeitszeit und Regeln, ab Werk aus) kürzt nur den Erholungsurlaub. Er kürzt je vollem Monat um 1/12, auf ganze Tage aufgerundet.
- Das Fehlerprotokoll (Einstellungen → Über die App) zeigt die letzten 50 Fehler nur dieses Geräts, ohne Zeiten, Daten, Pfade und Adressen. Die App sendet nichts.
- Der Papierkorb nennt je Eintrag „wird am … entfernt“. Nach jeder Sicherung im Datenordner verdichtet die App die Datenbank, wenn viel Platz frei geworden ist.
- Die Hilfe beginnt mit „Häufige Fragen“ und hat ein Suchfeld.
- Auf Android gibt es dazu das Widget „Stempeluhr“ und die Benachrichtigung „Gehen vergessen?“ (siehe oben).

**Format der Sync-Dateien:** Ein Gerät mit älterer Version meldet „bitte aktualisieren“.
- Seit 26.12.2026 gilt Format 14 (Jahresanspruch „nach Regel“). Nur eine Datei mit so einem Jahr trägt es, sonst bleibt es bei Format 13. Ein älteres Gerät behält seine Einträge und synchronisiert nach seinem Update wieder.
- Seit 16.12.2026 gilt Format 13: Die laufende Stempeluhr und „Weiter“ nach einer Pause wandern mit. Bei zwei Uhren gilt das frühere Kommen.
- Seit 09.12.2026 gilt Format 12 (wegen der Dienstbefreiung, ganzer Tag und Stunden).
- Seit 02.12.2026 gilt Format 11 (wegen „Pause von Hand ausdrücklich 0“ je Eintrag).
- Seit 01.12.2026 gilt Format 10 (wegen der ignorierten Befunde von „Daten prüfen“).
- Seit 29.11.2026 gilt Format 9 (wegen der Regel zum Kürzen des Urlaubs).

## Prüfliste für echte Geräte (je Gerät etwa 15 Minuten)
Lege vorher in der App unter *Sicherung* ein Passwort fest und notiere es.

| Nr | Schritt | Erwartet |
|----|---------|----------|
| 1 | „Jetzt sichern“ tippen | „Gesichert.“, „Letzte Sicherung“ zeigt die Uhrzeit, „Sicherungen im Ziel“ zählt 1 |
| 2 | In der Dateien-App (Drive-Ordner) nachsehen | eine Datei `zeiterfassung-….zsich`; in einem Texteditor ist nichts lesbar |
| 3 | Automatik an, „bei jeder Änderung“, einen Tag eintragen, etwa 10 Sekunden warten | eine zweite Datei erscheint |
| 4 | Flugmodus an, „Jetzt sichern“ | klare Meldung oder spätere Übertragung, keine Daten verloren |
| 5 | Einen Tag ändern, dann „Aus Sicherung wiederherstellen“ mit der ersten Sicherung | Rückfrage, danach der alte Stand; unter „Wiederherstellen“ liegt der Stand davor zum Herunterladen |
| 6 | Wiederherstellen mit falschem Passwort (Feld ausfüllen) | „Das Passwort passt nicht zu dieser Sicherung.“, Daten unverändert |
| 7 | App löschen, neu installieren, „Aus Sicherung wiederherstellen“ mit Passwort | alle Tage und Einstellungen sind wieder da |
| 8 | Zweites Gerät am selben Konto: Sicherung des ersten wählen, Passwort eingeben | Daten erscheinen; Eintrag ist als „anderes Gerät“ markiert |
| 9 | „Aufbewahren“ auf 3 stellen, viermal mit Änderung sichern | es bleiben drei eigene Dateien |
| 10 | Synchronisieren: in der Windows-App denselben Ordner und dasselbe Passwort eintragen, auf beiden Geräten „Jetzt synchronisieren“ (in der Windows-App beim ersten Mal mit Passwort im Feld) | „ein anderes Gerät gelesen“, die Tage des Handys stehen in der Windows-App und umgekehrt |
| 11 | Denselben Tag auf beiden Geräten verschieden ändern, auf beiden synchronisieren | der Tag steht unter „Konflikte“, der eigene Eintrag ist unverändert; nach der Wahl und einem weiteren Synchronisieren zeigen beide Geräte dasselbe |
| 12 | Einen Tag am Handy löschen, synchronisieren, in der Windows-App synchronisieren | der Tag ist auch in der Windows-App weg und kommt nicht zurück |

## Nicht geprüft
- Echte Geräte und echtes Google Drive. Geprüft sind ein Testziel im Arbeitsspeicher, ein gewöhnlicher Ordner und im Android-Emulator der Ordner „Documents“ über die Ordnerauswahl.
- Das braucht ein echtes Gerät mit Google-Konto:
  - das Verhalten ohne Netz mit einem Drive-Ordner (geprüft ist nur ein entfernter Ordner: Die App meldet dann „Das Sicherungsziel ist nicht erreichbar“),
  - die Android-Sicherung ins Google-Konto (`bmgr`),
  - Platzhalterdateien von Google Drive. Das sind Dateien, die die Cloud erst später herunterlädt. Sie erscheinen nicht in der Liste, bis sie geladen sind.
- Im Emulator prüfbar, noch offen: die Dateiauswahl beim „Wiederherstellen“ aus einer Datei, das Drehen des Geräts, ältere Android-Versionen als 14.
- Die Grenzen und Attribute von Google und Apple gegen deren aktuelle Dokumentation (vor dem Bau prüfen).

## Koppeln per Code oder QR-Code

**Per Code (am einfachsten):**
1. Tippe auf einem Gerät (Windows oder Android) unter „Synchronisieren“ bei „Geräte koppeln“ auf „Code anzeigen“.
2. Gib auf dem anderen Gerät den Code ein (16 Zeichen) und tippe auf „Koppeln“.
- Niemand muss Adresse und Passwort tippen.
- Beide Geräte müssen im selben WLAN oder VPN sein.
- Der Code gilt fünf Minuten und für ein Gerät.
- Bevor ein Gerät Einträge anderer Geräte übernimmt, sichert es seinen eigenen Stand.

**Per QR-Code:** Die Android-App liest den Code auch als QR-Code.
- Tippe auf „QR-Code scannen“ und richte die Kamera auf den Code am anderen Gerät.
- Android fragt beim ersten Mal nach der Kamera. Das Bild bleibt im Gerät.

**iPhone und iPad (Web-App):** Sie kennen kein Koppeln per Code.

**Zusammen mit dem Rechner:**
- Empfohlen, wenn es einen eigenen Server gibt (zum Beispiel auf einer NAS):
  - Das iPhone nutzt die Web-App des Servers (…/mobil/).
  - Die Windows-App trägt die Adresse des Servers unter „Eigener Server als Speicherort“ ein.
  - Beide synchronisieren dann von selbst über den Server und arbeiten auch ohne Verbindung weiter.
- Ohne Server synchronisieren beide über ein eigenes GitHub-Repo.
- Oder das iPhone bedient den Rechner direkt:
  1. Schalte in der Windows-App unter „Synchronisieren“ den Schalter „Diese Zeiterfassung am iPhone oder iPad bedienen“ ein.
  2. Scanne den QR-Code mit der Kamera des iPhones.
  3. Safari öffnet dann die Oberfläche des Rechners (http://<IP>:8794).
- Dabei arbeitet das Handy direkt in den Daten des Rechners. Es gibt nichts zu synchronisieren.
- Das geht nur im selben WLAN oder VPN und nur, solange die App am Rechner läuft.
- Die Verbindung ist nicht verschlüsselt. Zeige den Code niemandem. Aus- und wieder Einschalten macht ihn ungültig.
- Ein direktes Synchronisieren der Web-App mit der Windows-App (per Code oder QR-Code) ist nicht möglich. Safari lässt von einer https-Seite keine Verbindung zu einem Gerät im Netz über http zu.

## Größe und Emulator

Das Paket enthält nur den Teil für Handys (arm64).
- Für den Emulator am Rechner (x86_64) baust du mit `gradlew assembleRelease -Pemulator`. Dieses Paket ist rund 16 MB größer und nicht zur Weitergabe gedacht.
- Im Abbild API 37 (google_apis x86_64) läuft die Release-APK per ARM-Übersetzung, deutlich langsamer. Ältere x86_64-Abbilder ohne Übersetzung brauchen die Emulator-Fassung.
- `alles_bauen.py` installiert für seinen Selbsttest immer die Emulator-Fassung.
- `py -3.15 werkzeuge/pruefen/pruef_emulator.py installieren` wählt die passende APK selbst nach der ABI des Geräts.
- Zum Lesen des QR-Codes beim Koppeln nutzt die App die Bibliothek ZXing (core 3.6.0, Apache-Lizenz 2.0). Sie fragt dafür einmal nach der Kamera.

**Rauchtest am Emulator (seit 30.11.2026):**
- Das Release-Gate (`werkzeuge/pruefen/ablauf_pruefen.py android`) startet den Emulator, wenn keiner läuft.
- Es installiert die Emulator-APK frisch.
- Es prüft den Ladekreis (kleines, mittiges Feld mit farbigen Punkten, nicht der Startbildschirm), die erste Seite, Logcat und die Erinnerung „Gehen vergessen?“ (Soll aus der Regel, Ist vom Gerät).
- Dann deinstalliert es die App wieder und beendet den Emulator.
- Der Rauchtest löscht die App samt Daten. Er läuft darum nur am Emulator: Ein echtes Gerät in `adb devices` macht ihn rot.
- Stellt das Abbild die Uhr nicht, bricht der Alarm-Teil ab.
- Belege (Bildfolge, Alarm-Protokoll) liegen in `doku/emulator/rauchtest`.
- Der Ladekreis erscheint seit 30.11.2026 sofort beim Erststart. Vorher blendete er mit Verzögerung ein und blieb am Emulator mit WebView 113 unsichtbar, solange der Haupt-Faden die Skripte lud.

**Nachtrag 24.11.2026:** Die Handy-Fassungen übernehmen den neuen Live-Stand unverändert.
- Oben steht die Hauptkachel mit „Beginn korrigieren“. Der Knopf heißt seit 29.11.2026 „Gehen (14:32)“ mit der Uhrzeit von jetzt.
- Darunter stehen Heute | Diese Woche, dann Gleitzeit.
- Unten auf dem Live-Stand steht „Kacheln anpassen“.
- Die Regel „Stempeluhr über Mitternacht erlauben“ (ab Werk aus) gilt auch am Handy.
- Die Fußzeile zeigt „Version …“ und „Über die App · Datenschutz“. © und KI-Hinweis stehen nur in Hilfe und Datenschutz.

## Lizenz

Die Zeiterfassung steht unter der [PolyForm Noncommercial License 1.0.0](../LICENSE). Das ist „Source Available“, nicht Open Source nach OSI.
Den Quelltext darfst du lesen, nutzen, ändern und weitergeben, aber nur für nicht-gewerbliche Zwecke. Beispiele: privat, Forschung, Bildung, gemeinnützige Einrichtungen, Behörden.
Gewerbliche Nutzung ist nicht erlaubt.
Die Zeile „Required Notice“ in `LICENSE` bleibt in jeder Kopie erhalten.
Die Anwendung wird ohne Gewähr bereitgestellt.
Beiträge sind willkommen über Issues und Pull Requests.
