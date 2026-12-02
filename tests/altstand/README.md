# Testdaten vom Stand 1825 (Sicherungsnetz N2)

Diese Dateien halten fest, wie Daten und Schnittstellen der App vor dem Umbau aussahen. `tests/test_altstand.py` prüft damit,
dass die heutige App sie weiter liest und gleich antwortet, auch wenn Namen im Code und Ordner umziehen
(Abgleich → Sync, Pförtner → Anmeldedienst) und die Git-Geschichte beim Release neu aufgebaut wird.

**Nie neu erzeugen.** `erzeugen.py` ist ein Beleg, wie die Dateien entstanden sind. Nach dem Release gibt es den Commit
`fb9a58a` nicht mehr; die Teile „alt“ und „abgemeldet“ lassen sich dann nicht wiederholen. Die Tests laden `dienst.py` und aus `erzeugen.py`
die Testwerte, die Anfrage-Liste und `werte_rechnen`; das Skript bleibt deshalb im Repo.
Ändert sich etwas gewollt, gehört die Abweichung mit Grund in `test_altstand.py` (`GEWOLLT_WERTE`, `GEWOLLT_FELDER`).

## Herkunft

| Teil | Code | Version | Erzeugt |
|---|---|---|---|
| Stand 1825 | Commit `fb9a58a` (letzter veröffentlichter Stand) | `20261118.1825` | 19.11.2026, 05:36 |
| Stand 1825, abgemeldetes Gerät (`abgleich-00000000000000a2.zsich.b64`) | Commit `fb9a58a` | `20261118.1825` | 19.11.2026, 06:36 |
| Golden Master | Commit `6ce06b3` (Bezugs-Commit, Zusammenführen `strang/kern`; vorher `bb2cee9`) | wie im Commit | 19.11.2026, 20:16 (siehe unten) |

Golden Master am 19.11.2026 um 06:37 neu erzeugt (Prüfer-Funde zu N2): Die Sync-Klartexte enthalten jetzt alle Einstellungen, die mitwandern
(Regeln, Büro je Woche, Familientage, Freizeit-Start, ein Profil), dazu kommt der Klartext eines abgemeldeten Geräts.
An `routen.json` sind gültige Aufrufe schreibender Wege angehängt; die Zeilen davor sind byte-gleich geblieben.

Am 19.11.2026 um 20:16 mit dem Zusammenführen von `strang/kern` (Stufen a bis d) gegen den Merge-Commit `6ce06b3` neu erzeugt. Grund: gewollte
Änderungen des Strangs Kern; nur neue Felder, Gleitzeit-Konto +05:00 (R3 „Krank im Dienst füllt auf“), Abgleich-Format 5, Regel `zeitformat`,
neue Reihenfolge der Profile; Antworten mit Rückgängig-Kennung zählen nur nach Status und Form. Ergebnis byte-gleich mit der Probe (`probe/zusammen`).

Der alte Code kam nur lesend aus dem Git, nie per checkout oder worktree im Repo:

```
git archive --format=tar -o <scratch>/altstand-quelle.tar fb9a58a app pfoertner
(auspacken nach <scratch>/altstand-quelle)
PYTHONPATH=<scratch>/altstand-quelle/app py -3.15 tests/altstand/erzeugen.py alt <scratch>/altstand-quelle
PYTHONPATH=<scratch>/altstand-quelle/app py -3.15 tests/altstand/erzeugen.py abgemeldet <scratch>/altstand-quelle

git archive --format=tar -o <scratch>/bezug.tar 6ce06b3 app
(auspacken nach <scratch>/bezug)
PYTHONPATH=<scratch>/bezug/app py -3.15 tests/altstand/erzeugen.py bezug <scratch>/bezug
```

## Dateien

| Datei | Inhalt |
|---|---|
| `abgleich-00000000000000a1.zsich.b64` | Sync-Datei von 1825 (Format 3, Gerät `00000000000000a1`), Prüfdatensatz, Passwort `altstand-passwort-1` |
| `abgleich-00000000000000a2.zsich.b64` | Sync-Datei von 1825 eines Geräts, das sich abgemeldet hat (Modul aus, letzter Abgleich): ein Tag, `"abgemeldet": true`, Schlüssel wie a1 |
| `zeiterfassung-2026-11-18_182500-000000.zsich.b64` | verschlüsselte Sicherung von 1825 (Art `sqlite`), dieselben Daten, Regeln mit `module_aus = ["gleittage"]`, gleiches Passwort |
| `tage-1825.json` | alle Tage dieser Datenbank, wie sie 1825 gelesen wurden |
| `werte-1825.json` | Rechenwerte von 1825: Prüfdatensatz (`pruefdaten.ERWARTET`), je Monat und Jahr die Kernzahlen der Berichte, Konten an Stichtagen |
| `geraet-1825.json` | `geraet.json` von 1825 mit allen Feldern, Sync aus und abgemeldet, Server- und GitHub-Angaben als Testwerte |
| `pfoertner-1825.json`, `sitzungen-1825.json` | Personenliste und Sitzungen des Pförtners von 1825: Anna Beispiel (Admin), Ben Muster (ein Geräte-Schlüssel), Clara Test (gesperrt) |
| `app-wege-1825.json` | alle API-Aufrufe der Oberfläche von 1825 (`app.js`) |
| `routen-1825.json` | die Anfragen des Golden Masters mit dem Status und den obersten Antwortfeldern von 1825 |
| `routen.json` | Golden Master: dieselben Anfragen (und angehängte weitere) mit Status, Content-Type, Content-Disposition, Form der JSON-Antwort und bei kleinen Antworten dem Wert (Stand `6ce06b3`) |
| `sync-inhalt-vor-umbenennung.json` | Klartext der Sync-Datei aus dem Prüfdatensatz mit allen Einstellungen, die mitwandern (Gerät a1, feste Änderungszeit), Stand `6ce06b3`; die Umbenennung darf kein Byte ändern |
| `sync-inhalt-abgemeldet-vor-umbenennung.json` | dasselbe nach „Modul aus“ und dem letzten Abgleich: mit `"abgemeldet": true` |
| `dienst.py` | startet die App für den Golden Master mit fester Uhr (18.11.2026, 10:30) und fester Demo, je Plattform ein Prozess |
| `erzeugen.py` | Beleg, wie alles entstand (siehe oben), und Testwerte und Anfrage-Liste für den Test |

Die verschlüsselten Dateien liegen als Base64 vor: Die Weitergabe nimmt keine `.zsich`-Dateien an (`weitergabe_bauen.ARCHIVE`),
als Text prüft sie sie auf Heimnetz-Angaben wie jede andere Datei.

Nur erfundene Daten: Prüfdatensatz, Testpasswörter und Testschlüssel aus `erzeugen.py`, Namen Anna Beispiel, Ben Muster, Clara Test.
Keine echten Daten, keine Heimnetz-Angaben (der Test `Altstand.test_keine_verbotenen_namen` prüft auch den entschlüsselten Inhalt).

## Gültigkeit

Golden Master der Routen und der Sync-Dateien gelten von N2 bis zum Ende von N4b (Umbenennung und Ordner-Umzug ändern keine Schnittstelle).
Danach ändern Phase-2-Teams Wege und das Sync-Format gewollt; dann `routen.json` und die beiden `sync-inhalt-*.json` mit `erzeugen.py bezug`
gegen den neuen Bezugs-Commit neu erzeugen, nur mit Grund in OPTIMIERUNG.md. Der Test ordnet die Anfragen von 1825 über einen Schlüssel zu
(Plattform, Methode, Weg, Art, Körper, Lauf-Nummer): Neue Anfragen dürfen dazukommen, auch mitten in der Liste; keine von 1825 darf fehlen.
Die Dateien vom Stand 1825 bleiben immer.

Ausnahme seit 19.11.2026 (Runde 1.4, von der Leitung genehmigt): In `routen.json` heißen die zwei Einträge `GET /app.js` und `GET /style.css` jetzt
`GET /grundlage.js` und `GET /grundlage.css`, Status und Typ unverändert. Grund: Der Schnitt der Oberfläche hat `app.js` und `style.css` in
Grundlage, `bausteine/` und `seiten/` zerlegt; die alten Wege gibt es nicht mehr (404 gewollt), geprüft wird die Auslieferung jetzt an der Grundlage.

Neu erzeugt am 20.11.2026 (Runde 2.4/2.5, Team K2): `sync.ABGESCHALTET` nennt den Weg „Einstellungen → Module und Profile“ (Wege-Texte nach AU 7),
das Ergebnis eines Sync-Laufs (`letzter`, `POST /api/abgleich/jetzt`) trägt `uebersprungen` (U1). `dienst.WERT_GRENZE` steigt von 400 auf 450:
Sonst fielen vier Sync-Antworten durch das neue Feld aus dem Wertvergleich; dafür kommen `GET /api/abschnitte` und drei Android-Antworten mit Wert dazu.

Ausnahme am 20.11.2026 (Runde 2.6, Team UI-Auswertung, von der Leitung freigegeben): In `routen.json` fehlen beim Eintrag `GET /api/steuer/2023` die Felder
`krank_liste` und `elternzeit_liste`, sonst unverändert. Grund: Die Seite „Steuer“ zeigt die Zeiträume (`krank_zeitraeume`, `elternzeit_zeitraeume`),
die alten Listen liest keiner mehr. Von Hand statt neu erzeugt, damit parallele Teams keinen Konflikt in der ganzen Datei bekommen.

Ausnahme am 22.11.2026 (Wunsch „Rückgängig nach Kommen“): In `routen.json` tragen die zwei Einträge `POST /api/stempel` mit `aktion: start` das Feld
`rueckgaengig` ({id, text}) und werden nur noch in der Form verglichen (`vergleich: form`, wie `aktion: stop`), weil die Kennung zufällig ist.
Den Wert der laufenden Uhr prüft weiter der folgende Eintrag `GET /api/stempel`. Von Hand statt neu erzeugt.

Ausnahme am 22.11.2026 (Sync-Nacharbeit, Merge `fix/syncnach`): In `routen.json` tragen die Antworten der Wege `/api/abgleich*` (33 Einträge, `form` und `wert`) das Feld `veraltet_tage`
(`sync.VERALTET_TAGE`, damit die Oberfläche die Grenze nicht doppelt kennt). Bei `POST /api/abgleich/jetzt` (server, browser) fällt der Wert weg, weil die Antwort über `dienst.WERT_GRENZE`
wuchs; sie wird nur noch in der Form verglichen. Sonst nichts geändert. Von Hand aus der heutigen App übernommen statt neu erzeugt (nur diese Einträge, Format der Datei gleich).

Ausnahme am 22.11.2026 (Wunsch „Wochenziel-Anzeige“): In `routen.json` trägt der Eintrag `GET /api/woche/2023/1` in der Form das Feld `wochenziel`
({soll_min, ist_min, soll, ist, soll_heute_min, soll_heute, prozent, marke, satz, gehen}, `woche.wochenziel_balken` und `woche.wochenziel_satz`:
Balken Ist von Soll der Woche mit Marke „Soll bis heute“ und der Satz „Heute bis hh:mm, dann bist du im Wochensoll“). Sonst nichts geändert. Von Hand statt neu erzeugt.

Ausnahme am 23.11.2026 (Folge-Release, `tests/test_altstand.py`): Drei gewollte Änderungen sind dort als Tabelle festgehalten, die Dateien bleiben unverändert.
`GEWOLLT_NEUE_REGELN` (Regel `notiz_vorlagen`) fällt vor dem Vergleich aus den Antworten und aus dem Satz „konfig“ der Sync-Datei heraus.
`GEWOLLT_NEU` nennt Felder, die heute zusätzlich in einer Antwort stehen (`brueckentage` in `GET /api/urlaub/2023`); verglichen wird die Form ohne sie.
`GEWOLLT_SYNC_FORMAT` ersetzt in der alten Sync-Datei `{"format":5,` durch `{"format":7,` (Sync-Format 6, Unterschrift des Monatsnachweises; Sync-Format 7, Kappung der Gleitzeit). Die neuen Regeln der Kappung (`GEWOLLT_NEUE_REGELN`) fallen vor dem Vergleich aus den Sätzen „konfig“ und „profil:<Name>“ heraus, das Feld `kappung` (`GEWOLLT_NEU`) aus Gleitzeit, Freizeit und Woche.

Ausnahme am 26.11.2026 (Auftrag „Woche nur mit der Woche“): `GET /api/woche/2023/1` trägt `freizeit_woche`, `freizeit_konto` und `freizeit_konto_min` nicht mehr,
weil die Seite Woche keine Karte Freizeitkonto mehr hat (Stand in `GET /api/gleitzeit`). Die Dateien bleiben unverändert: `GEWOLLT_FELDER` nennt die Felder mit Grund,
der Formvergleich lässt sie im Bezug weg.
