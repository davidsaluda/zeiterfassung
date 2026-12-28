# Anmeldedienst: ein Container für mehrere Personen

Stand 16.12.2026. Die App unter `app/` bleibt unverändert. Der Anmeldedienst wird leer ausgeliefert (keine Personen, keine Personenliste).

## Aufbau

- **Dateien (seit 16.12.2026 in Teilen, Verhalten unverändert):** `anmeldedienst.py` ist der Einstieg (Start, Befehle, HTTP-Dienst mit `Server`, `Anmeldedienst`, `Handler`); `compose.yaml` startet weiter nur ihn. Die Teile im selben Ordner binden nur Teile weiter vorn ein und nichts aus `app/`: `anmelde_grund.py` (Konstanten mehrerer Teile, Fehlerarten, Personenliste lesen und schreiben), `anmelde_sitzungen.py` (Passwörter, Einmal-Codes, Links, Geräte, Sitzungen, Sperren, Anmeldeseiten), `anmelde_personen.py` (Personen anlegen und ändern, Papierkorb, Umzug), `anmelde_mail.py` (SMTP, Vorlagen, Versand, Grenzen, Seiten zu Links aus Mails; einzige Datei mit `smtplib`), `anmelde_betrieb.py` (Dienste der Personen, `/health`, Tageszähler, Rechte, Notdienst), `anmelde_weiterleitung.py` (Weiterleitung an die Dienste), `anmelde_verwaltung.py` (Admin-Seiten und -Aktionen). `Anmeldedienst` und `Handler` setzen sich aus den Teil-Klassen zusammen (`…Teil`, `…Seiten`). Der Einstieg stellt alle Namen weiter als `anmeldedienst.<name>` bereit; Tests ersetzen einen Namen dort, wo er definiert ist (`mock.patch.object(anmeldedienst.anmelde_mail, "mail_senden", …)`). `tests/test_anmeldedienst_aufbau.py` wacht über Teile, Reihenfolge und Kopien.
- **Sofort-Sync (16.12.2026):** `GET /api/stand/warten` (und `/api/ablage/warten` der Web-App vom eigenen Server) hält die App bis 25 s offen; der Anmeldedienst reicht sie wie jede Anfrage mit Sitzung weiter, seine Frist (`WEITER_ZEIT` in `anmelde_weiterleitung.py`) liegt darüber. Ohne Sitzung erreicht die Anfrage die App nicht, ein Geräte-Schlüssel gilt dafür nicht. Je Person höchstens 4 wartende Anfragen (`wecker.WARTE_PLAETZE`); eine weitere beendet die älteste sofort mit 200, 429 nur bei mehr als 60 Warte-Anfragen in 10 s (`wecker.MISSBRAUCH_GRENZE`). Über alle Personen halten höchstens 32 der 64 Plätze je Anschluss eine Warte-Anfrage (`WARTE_GRENZE` = `MAX_VERBINDUNGEN` − 2 × `RESERVE`, seit 16.12.2026); jede weitere gibt der Anmeldedienst ohne `seit` weiter, die App antwortet sofort mit 200 und dem aktuellen Stand, die Verbindung schließt, und die Seite fragt nach 2 s (`WARTEN_ABSTAND_MS`) wieder. So bleiben normale Anfragen schnell, auch hinter einem Proxy ohne `ANMELDEDIENST_PROXY` (dort greift ab 48 offenen Verbindungen die Grenze je Gegenstelle). Test `WarteGrenzeTest` in `tests/test_sicherheit_anmeldedienst.py`.
- `anmeldedienst.py` lauscht auf `HOST:PORT` (Vorgabe `0.0.0.0:8000`) und startet je Person den unveränderten Dienst `python -u /app/server.py`
  mit eigenem Datenordner (`HO_DATEN`) auf `127.0.0.1:<Anschluss>`. Stürzt ein Dienst ab, startet er ihn neu (Pause wächst bis 60 s).
  SIGTERM beendet alle Dienste sauber. Weitergeleitet wird nur an einen Dienst, den der Anmeldedienst selbst für genau diese ID gestartet hat, der noch läuft, seine Startzeile geschrieben hat und dessen Anschluss zum Eintrag der Person passt (sonst 502).
- **Anschluss und Startzeile (seit 18.11.2026):** Vor jedem Start eines Dienstes, auch nach einem Absturz, prüft der Anmeldedienst, ob der Anschluss der Person frei ist, mit derselben Regel wie `app/server.py` beim Binden. Ist er belegt, oder endete der Dienst davor, bevor er sich meldete, bekommt die Person einen Anschluss, den das System gerade vergibt. Er steht danach in der Personenliste und im Speicher, im Protokoll steht „Anmeldedienst: Dienst von <id> nutzt jetzt Anschluss N statt M“. Der Anschluss einer Person kann sich also beim Start ändern. Neu angelegte Personen bekommen weiter den nächsten Anschluss ab 8101, den keine andere Person und kein laufender Dienst belegt.
  Der Dienst meldet das Binden seines Anschlusses mit der Zeile „Zeiterfassung-App läuft auf Port …“ (`START_ZEILE`, eine Schnittstelle zu `app/server.py`: ändert sich der Text, leitet der Anmeldedienst nichts mehr weiter; `StartzeileTest` in `tests/test_anmeldedienst.py` fällt dann auf; `pruef_design.py` hat dieselbe Zeile als `DIENST_START`). Erst danach leitet der Anmeldedienst an ihn weiter: Bis dahin, etwa nach einem Neustart des Dienstes, bekommen Anfragen 502 und `/health` 503. Die Ausgabe (stdout und stderr) jedes Dienstes läuft über den Anmeldedienst in dessen Protokoll.
- Personenliste `anmeldedienst.json` im Ordner `ANMELDEDIENST_DATEN` (Vorgabe `/data`), atomar geschrieben, nur für den Besitzer lesbar. Darin außerdem
  `geloescht` (IDs gelöschter Personen, nie wieder vergeben), `geloescht_ordner` (ihre Datenordner), `neu_anlegen_offen` (Schalter der Admins), `neu_anlegen_einladung` („nur mit Einladung“) und `einladungen` (nur sha256 und Ablauf offener Einladungs-Codes, nie der Code).
  Liegt dort noch die Liste unter dem früheren Namen (Bestand vor dem 23.11.2026), benennt der Dienst sie beim Start einmal in `anmeldedienst.json` um (Inhalt unverändert). Liegen beide dort, startet der Anmeldedienst nicht (Meldung im Protokoll):
  dann die nicht benutzte beiseitelegen. Je Person:
  - ID (`kennung`): eine UUID4 (36 Zeichen), vom Anmeldedienst erzeugt, nie geändert, nie wiederverwendet. Ältere Einträge mit `p` und 8 Hex-Zeichen gelten weiter.
  - Benutzername (`benutzer`): 3 bis 80 Zeichen, nur `a-z 0-9 . _ -` oder eine E-Mail-Adresse, klein geschrieben, eindeutig, nie in der Form einer ID (sonst träfen `admin-setzen` und die Geräte-Anmeldung die falsche Person). E-Mails gehen nur hinaus, wenn der Admin einen SMTP-Server einträgt (Abschnitt „E-Mail“).
  - E-Mail-Adresse (`mail`, freiwillig, seit 12.12.2026): zweiter Name zum Anmelden, klein und in Normalform NFKC gespeichert (Vollbreite und Groß/klein zählen gleich),
    höchstens 80 Zeichen, eindeutig über alle Benutzernamen und Adressen aller Personen. Setzen beim Neu anlegen, in der App (Kachel „Person“) oder durch Admins.
    Ältere Listen ohne das Feld bleiben gültig (keine Umstellung). Ist der Benutzername selbst eine E-Mail-Adresse, gilt er auch als Adresse.
  - Anzeigename: bis 80 Zeichen, ohne Steuerzeichen und ohne `< > & " '`, nie doppelt (auch nicht in anderer Schreibweise: Groß/klein, Vollbreite, ß/ss,
    zusammengesetzte Umlaute), weil die Verwaltung und „Abmelden“ ihn zeigen. Ohne Angabe ist es der ganze Benutzername bzw. die ganze E-Mail-Adresse.
  - Datenordner, Anschluss des Dienstes, auf Wunsch ein interner Anschluss ohne Anmeldung (`intern`),
  - Passwort als PBKDF2-SHA256 (600 000 Runden, eigenes Salz), kein Klartext. Oder `passwort_offen`: Das Passwort legt die Person beim ersten Anmelden fest.
    Nach Zurücksetzen oder Wiederherstellen steht dazu `einmal_hash`, der sha256 des Einmal-Codes (nie der Code selbst), und `einmal_bis`, das Ende seiner Frist (72 Stunden, `CODE_DAUER`).
  - `admin: true` für Admins, `gesperrt: true` für gesperrte Personen (ihr Dienst läuft nicht; seit 21.12.2026 entwertet das Sperren auch offene Links aus Mails, also „Passwort vergessen“ und „neue Adresse“).
- Höchstens 20 Personen.

## Anmelden, neu anlegen, abmelden

- Anmeldeseite (`/`, `/anmelden`, seit 12.12.2026): ein Feld „Benutzername oder E-Mail“ (`autocomplete=username`, `autocapitalize=none`) und das Passwort. Es gibt keine Auswahlliste der Anzeigenamen mehr, sie verriete, wer ein Konto hat.
  Gesucht wird ohne Groß/klein in `benutzer` und `mail`. Die Fehlermeldung ist immer dieselbe („Benutzername/E-Mail oder Passwort falsch“), egal ob es die Person nicht gibt, sie gesperrt ist oder das Passwort nicht stimmt; auch die Rechenzeit ist gleich (bei einem unbekannten Namen rechnet der Dienst ein Schein-PBKDF2). Nach einem Fehler bleibt der eingegebene Name stehen (maskiert).
  Ältere Formulare und Apps schicken die ID im Feld `kennung`, die gilt weiter.
  Seit 12.12.2026 zeigt die Anmeldeseite keine Namen mehr. Wer seinen Benutzernamen vergessen hat, fragt eine Person, die hier verwaltet: Admins sehen ihn unter Einstellungen › Geräte und Anmeldung in „Personen verwalten“.
- **Erste Person:** Gibt es noch niemanden, führt die Anmeldeseite direkt zu „Neu anlegen“ mit dem Hinweis „Erste Person anlegen: sie wird Admin“.
  Die zuerst angelegte Person wird Admin, egal ob über die Seite oder per Befehl.
  Ohne Personen ist „Neu anlegen“ immer offen, danach gilt der Schalter der Admins. Seit 21.11.2026 setzt die erste Person einer neuen Liste den Schalter auf zu;
  ältere Listen ohne Schalter bleiben offen. Die Ratenbegrenzung gilt immer.
- Person ohne Passwort (per Befehl mit `--passwort-beim-ersten-login` angelegt, zurückgesetzt, wiederhergestellt oder übernommen): Das Passwort legt sie
  mit einem Einmal-Code fest (`person-anlegen` gibt ihn aus, beim Zurücksetzen und Wiederherstellen steht er im Kopf der Antwort an den Admin; für übernommene
  Konten und offene Konten älterer Fassungen nennt das Protokoll nur den Befehl `einmal-code <id>`, nie den Code). Ein Code gilt 72 Stunden; danach gibt
  ein Admin mit „Passwort zurücksetzen“ oder der Befehl `einmal-code` einen neuen. Seit 30.11.2026 sieht die Anmeldeseite für alle Konten gleich aus: Die Person gibt
  den Einmal-Code ins Feld „Passwort“ ein (Hinweis darüber), erst dann kommt „Passwort festlegen“ (zweimal, nach den Passwort-Regeln; der Code geht verdeckt mit),
  danach normal. Ohne gültigen Code antwortet ein offenes Konto wie jedes Konto auf ein falsches Passwort (401 „Benutzername/E-Mail oder Passwort falsch.“, gleiche Rechenzeit,
  Fehlversuch für die Sperre). Den gültigen Code hält keine Sperre auf (er lässt sich nicht erraten), so kann niemand das erste Anmelden verzögern. Per JSON:
  `{"benutzer", "passwort": <Code>}` antwortet 409, `{"benutzer", "passwort", "passwort2", "code"}` legt fest (statt `benutzer` geht auch `kennung` mit der ID).
- „Neu anlegen“ (`/neu`): für alle, die die Seite erreichen, solange der Schalter offen ist (sonst eine freundliche Meldung, POST 403, kein Link auf der Anmeldeseite).
- **Nur mit Einladung (Sicherheit Punkt 14, Entscheidung der Leitung, 16.12.2026):** Dritte Stellung des Schalters neben zu und offen. Der Admin erzeugt in der
  Verwaltung einen Einladungs-Code (zufällig wie ein Einmal-Code, 16 Zeichen); die Liste speichert nur seinen sha256 und den Ablauf, der Code steht nur einmal im Kopf
  `X-Zeiterfassung-Code` der Antwort an den Admin, nie im Protokoll. Ein Code gilt 7 Tage (`EINLADUNG_DAUER`) und genau einmal, höchstens 50 offene (`EINLADUNGEN_MAX`,
  darüber fällt der älteste weg). `/neu` fragt dann zuerst nach dem Code (Feld `einladung`). Ein falscher, abgelaufener oder schon benutzter Code bekommt dieselbe
  Meldung (403) und zählt als Fehlversuch wie beim Neu anlegen (Grenze 30 je Adresse, danach 429); er wird vor allen anderen Feldern geprüft, so lässt sich ohne Code
  kein Name ausprobieren. Eingelöst wird er erst, wenn alle Angaben passen (ein vergebener Name verbraucht ihn nicht), mit E-Mail-Versand schon beim Absenden des
  Formulars: Eine zweite Anlage mit demselben Code geht dann nicht, der Bestätigungslink der ersten gilt weiter (die Anlage trägt den Merker `eingeladen`; eine Anlage aus der Zeit, als Neu anlegen offen war, wird nach dem Umstellen auf „nur mit Einladung“ keine Person, wie bei zu). Ein eingelöster Code ist verbraucht, auch wenn danach keine Mail hinausgeht (Adresse vergeben, Grenzen) oder die Liste beim Bestätigen voll ist: dann einen neuen erzeugen. Ohne E-Mail-Versand prüft `/neu` die volle Liste vor dem Einlösen; scheitert das Anlegen danach trotzdem (Datenordner nicht anlegbar, gleichzeitig derselbe Name per Befehl), ist der Code verbraucht (Restrisiko, selten). Die Anmeldeseite sieht für Fremde aus wie bei zu
  (kein Weg zum Neu anlegen); der Admin gibt die Adresse `…/neu` mit dem Code weiter. Die erste Person einer leeren Liste braucht keinen Code. Gespeichert wird der
  Schalter mit `neu_anlegen_offen` = false: Eine ältere Fassung sieht „zu“ und legt nie jemanden ohne Code an. Ab Werk bleibt eine neue Einrichtung zu.
  Benutzername oder E-Mail, Anzeigename (freiwillig), E-Mail-Adresse zum Anmelden (freiwillig; mit E-Mail-Versand Pflicht, siehe E-Mail), Passwort zweimal (nach den Passwort-Regeln, ab Werk mindestens 12 Zeichen).
  Fehlgeschlagene Anfragen zählen je Adresse (Grenze 30 wie bei der Anmeldung, danach 429). Ein vergebener Benutzername bekommt nur die Meldung „Diesen Benutzernamen kann man nicht nehmen. Bitte einen anderen wählen.“,
  eine vergebene Adresse „Diese E-Mail-Adresse kann man nicht nehmen. Bitte eine andere wählen.“ (verrät nicht, ob es sie gibt).
  Der Anmeldedienst erzeugt die ID, legt den Datenordner `ANMELDEDIENST_PERSONEN/<id>` an (Vorgabe `/ablage/personen`, nie woanders), kopiert die Profile aus `ANMELDEDIENST_PROFILE`
  (alle `*.json` nach `<datenordner>/profile/`, vorhandene bleiben), trägt die Person ein, startet ihren Dienst sofort, wartet höchstens 30 s, bis er seine Startzeile geschrieben hat und auf `/health` antwortet, und meldet sie direkt an.
  Neue Personen bekommen von der App das Voreinstellungs-Profil („Büro + Homeoffice“; beim ersten Start fragt die App zuerst, ob du sie schon auf einem anderen Gerät nutzt, und danach „Wie arbeitest du?“). Fehler kommen als deutsche Meldung, die Eingaben bleiben stehen, außer den Passwörtern.
- Sperre nach Fehlversuchen, drei Zähler: 5 Fehlversuche je eingegebenem Namen und Adresse (seit 12.12.2026; vorher je Person und Adresse; gespeichert nur der sha256 des Namens),
  30 je Adresse, 50 je eingegebenem Namen über alle Adressen (seit 14.12.2026; vorher je Person). Benutzername und E-Mail-Adresse derselben Person zählen beim ersten Zähler getrennt,
  wie zwei fremde Namen, damit sich nicht erkennen lässt, dass beide zu einem Konto gehören. Auch die ID (ältere Apps, Feld `kennung`) zählt als eigener Name. Ab der Grenze Sperre ab 30 s,
  jede weitere doppelt so lang, höchstens 1 h. Nach 24 h ohne Versuch beginnt ein Zähler neu.
  seit 10.12.2026 (S16): Die Sperren mit Zähler und Zeitpunkt stehen beim Ändern in einer kleinen JSON-Datei neben `sitzungen.json` und werden beim Start geladen (Wanduhr statt `monotonic`); ein Neustart des Containers setzt sie nicht mehr zurück.
  Die Grenze über alle Adressen gilt nicht an Adressen, von denen sich die Person in den letzten 30 Tagen angemeldet hat (nur im Speicher,
  nach einem Neustart vergessen), und nicht für einen Browser mit ihrer Marke `ho_bekannt` (siehe Cookies). So sperren Fremde mit falschen Passwörtern
  eine Person nicht an ihren eigenen Geräten aus. Die Grenzen je Name und Adresse und je Adresse gelten auch mit Marke.
  Sperre prüfen, Passwort rechnen und Fehlversuch zählen geschehen in einem Schritt: Viele gleichzeitige Versuche überholen die Sperre nicht (höchstens ein Versuch zu viel).
  Seit 14.12.2026 (Z10) sehen Admins unter Personen verwalten › **Anmeldesperren**, welche Personen gerade gesperrt sind (je Name oder über alle Adressen, mit „gesperrt bis“),
  und heben die Sperre einer Person nach Rückfrage auf (im Log vermerkt). Unbekannte Namen und gesperrte Adressen erscheinen nur als Anzahl, nie eine Adresse oder ein Hash.
  Unbekannter Name und falsches Passwort ergeben dieselbe Meldung und dieselbe Rechenzeit.
  Die Geräte-Anmeldung (`/anmeldedienst/geraet`) nimmt ebenfalls Benutzername oder E-Mail an (ohne Groß/klein), mit derselben Meldung und Sperre. Geräte-Anmeldungen auf ein Konto mit noch offenem Passwort zählen wie ein falsches Passwort für Person, Adresse und gesamt
  (seit 30.11.2026, vorher nur für die Adresse): Bei der Geräte-Anmeldung antworten alle Konten gleich (Meldung, Sperre, Rechenzeit), ein offenes
  Konto verrät sich dort nicht mehr. Das Festlegen mit dem gültigen Einmal-Code hält diese Sperre seit 30.11.2026 nicht mehr auf.
- Fehler, die `http.server` selbst meldet (fremde Methode, kaputte Anfragezeile, zu lange Zeile, zu viele Kopfzeilen), gehen wie in der App als kurzes JSON
  mit den Schutz-Kopfzeilen hinaus (`Handler.send_error`, seit 29.11.2026), auch am internen Anschluss.
- Schutz gegen Massenanlage: je Adresse 5 neue Personen, danach Sperre ab 1 h, jede weitere doppelt so lang, höchstens 24 h (auch bei gleichzeitigen Anfragen).
- Adresse für die Sperren: die Gegenstelle, IPv6 als ganzes /64 (ein Anschluss hat meist beliebig viele Adressen). Ist `ANMELDEDIENST_PROXY` gesetzt und kommt die Anfrage
  von dieser Adresse, gilt der letzte Eintrag von `X-Forwarded-For` über alle Kopfzeilen (den setzt der eigene Proxy; frühere Einträge kann jeder fälschen).
  Trägt eine Anfrage `X-Forwarded-For`, ist `ANMELDEDIENST_PROXY` aber leer, steht einmal je Lauf ein Hinweis im Protokoll.
  `X-Forwarded-Proto: https` (Secure für Cookies, Marke `ho_bekannt`) gilt ebenso nur von `ANMELDEDIENST_PROXY`; sonst nur `ANMELDEDIENST_SICHER=1`.
  Unter HTTPS trägt jede Antwort `Strict-Transport-Security: max-age=31536000`, ohne `includeSubDomains`, weil unter demselben Namen andere Dienste laufen können. Über http fehlt der Kopf.
- Anmelden, Neu anlegen und Abmelden nur von der eigenen Seite (`Sec-Fetch-Site` bzw. `Origin`).
- Cookies nach der Anmeldung (30 Tage, SameSite=Strict, über HTTPS mit Secure):
  - `ho_sitzung`: die Sitzung, HttpOnly. Höchstens 20 je Person, die älteste dieser Person fällt weg.
    Sie bleibt über einen Neustart des Containers erhalten: `sitzungen.json` neben der Personenliste (atomar geschrieben, nur für den Besitzer lesbar)
    enthält je Sitzung nur den sha256 des Cookie-Werts, ID, Salz, Ablauf und Beginn, nie den Wert selbst. Geschrieben wird nur beim Anmelden, Abmelden,
    Beenden und Verlängern, nicht je Anfrage. Beim Start fallen abgelaufene Einträge weg; eine kaputte Datei gilt als leer.
    Unter HTTPS heißt das Cookie `__Host-ho_sitzung` (Secure, Path=/, ohne Domain). Ältere Sitzungen gelten als `ho_sitzung` bis zu ihrem Ablauf weiter, Anmelden und Abmelden löschen das alte Cookie. Über http bleibt `ho_sitzung`.
    Gleitende Verlängerung: Wer die Seite benutzt und dessen letzte Verlängerung über einen Tag her ist, bekommt wieder 30 Tage ab jetzt (neues Cookie),
    höchstens 90 Tage nach der Anmeldung. Neues Passwort, Zurücksetzen, Sperre, Löschen und Abmelden beenden Sitzungen auch in der Datei;
    ein neues Passwort per Befehl (anderer Prozess) gilt über das Salz.
  - `ho_person`: nur die ID (UUID oder altes Format), für die App lesbar. Daran merkt sie, dass im selben Browser eine andere Person angemeldet ist.
  - `ho_bekannt` (Marke „bekannter Browser“): nur über HTTPS, HttpOnly und Secure, 90 Tage ab der Anmeldung. HMAC über ID und Ablauf mit dem Passwort-Hash
    als Schlüssel, ohne Datei. Öffnet nur die Sperre je Person über alle Adressen. Wer sie kopiert, rät von vielen Adressen ohne diese Grenze;
    einen Widerruf gibt es nur über ein neues Passwort (auch Zurücksetzen). Abmelden mit dem Häkchen „Gemeinsamer Rechner“ löscht sie im Browser.
- Mit Sitzung geht jede Anfrage an den Dienst der Person. Host, Origin und Sec-Fetch-Site gehen unverändert weiter, damit die Schutzprüfungen der App greifen.
  Die Cookies des Anmeldedienstes gehen nicht weiter.
- Rolle an den Dienst (seit 06.12.2026, Update-Hinweis nur für Admins): Jede Anfrage mit Sitzung bekommt `X-Zeiterfassung-Admin: 1` (Admin) bzw. `0`
  (andere Person). Ein gleichnamiger Kopf aus dem Browser wird immer verworfen (`kopf_weitergeben`). Der Dienst glaubt dem Kopf nur mit der Umgebung
  `HO_ANMELDEDIENST=1`; die setzt allein der Anmeldedienst beim Start des Dienstes (`umgebung`), nie von Hand. Ohne sie fragt ein Server nie nach
  einer neuen Version und lässt die Update-Prüfung nicht schalten (403). Fehlt der Kopf (interner Anschluss, Geräte), bleibt die gemerkte Rolle.
- Jede Antwort trägt diese Köpfe (gleichnamige Köpfe aus der Antwort der App fallen weg):
  - `X-Zeiterfassung-Person`: Anzeigename, URL-codiert; daran zeigt die App „Abmelden“ im Menü,
  - `X-Zeiterfassung-Benutzer`: Benutzername, URL-codiert,
  - `X-Zeiterfassung-Mail`: E-Mail-Adresse zum Anmelden, URL-codiert, nur wenn gesetzt,
  - `X-Zeiterfassung-Admin: 1`, nur wenn die Person Admin ist.
- Ohne Sitzung gibt es nur `/`, `/anmelden`, `/neu`, `/abmelden`, `/anmeldedienst.css`, `/health` und `POST /anmeldedienst/geraet`, mit E-Mail-Versand dazu `/passwort-vergessen`, `/zuruecksetzen` und `/bestaetigen` (siehe E-Mail). API-Aufrufe bekommen 401, Seiten eine Umleitung auf `/anmelden`.
  Ausnahme: die Ablage des Synchronisierens mit einem Geräte-Schlüssel (siehe Geräte).
- Jede 401 des Anmeldedienstes trägt `X-Zeiterfassung-Anmeldedienst` mit dem Wert `anmeldung` (keine oder ungültige Sitzung)
  bzw. `geraet-ungueltig` (Geräte-Schlüssel auf der Ablage ungültig).
- Abmelden: `POST /abmelden` per fetch mit JSON antwortet `{"ok": true}`, als Formular leitet es zur Anmeldung um. Die Seite `/abmelden` hat einen Knopf dafür.
- `/health` ist 200, wenn alle laufenden Dienste ihre Startzeile geschrieben haben und auf `/health` antworten (gesperrte zählen nicht), sonst 503, auch solange ein Dienst neu startet. Die Antwort nennt seit 29.11.2026 dazu `version`, `alter_nachtsicherung_stunden` (älteste jüngste Nachtsicherung aller Dienste, ganze Stunden) und `platz_frei_prozent` (kleinster Wert), zusammengefasst ohne Personen, Pfade und Namen (`health_zusammenfassen`). Seit 30.11.2026 nur für angemeldete, nicht gesperrte Admins und für Anfragen aus dem Container selbst (Gegenstelle Loopback, kein `X-Forwarded-For`, `Forwarded` oder `X-Real-IP`, nicht vom Proxy, und `ANMELDEDIENST_PROXY` eingetragen; `health_ausfuehrlich`). Alle anderen bekommen nur `ok` und `version` (die braucht das Ausrollen). Die Dienste werden gleichzeitig gefragt (höchstens 3 Sekunden, `GESUND_ZEIT`). Ein gutes Ergebnis gilt 3 Sekunden (`GESUND_MERKEN`), ein schlechtes 0,5 Sekunden (`GESUND_SCHLECHT_MERKEN`). Ohne `ANMELDEDIENST_PROXY` steht beim Start ein Hinweis im Log (`TEXT_PROXY_LEER`). Seit 16.12.2026 ruft der Healthcheck in `compose.yaml` und `compose-vorschlag.yaml` den Befehl `python /anmeldedienst/anmeldedienst.py gesund` auf. Er liest `/health` von innen und meldet unhealthy (Rückgabe 1), wenn ein Dienst nicht antwortet, die Nachtsicherung älter als 36 Stunden ist (`NACHTSICHERUNG_MAX_STUNDEN`) oder weniger als 10 % frei sind (`PLATZ_MIN_PROZENT`). Ein fehlender Wert zählt als gut. Die Schwellen wirken nur mit eingetragenem `ANMELDEDIENST_PROXY`.

## JSON-Wege des Anmeldedienstes (gehen nie an den Dienst)

Gemeinsame Regeln: ohne Sitzung 401, fremde Seite 403, ohne `Content-Type: application/json` 415, Körper höchstens 1 KB und ein JSON-Objekt (sonst 400).
Antwort `{"ok": true, …}` oder `{"fehler": "<deutscher Text>"}` mit 400 (Regel verletzt), 403 (kein Admin) bzw. 409 (letzter Admin).
Alle Wege heißen `/anmeldedienst/…`. Es gibt keine Brücke: Die früheren Adressen unter dem alten Namen antworten wie jede unbekannte Adresse (ohne Anmeldung Umleitung zur Anmeldung bzw. 401, angemeldet 404). Ältere Apps melden sich erst nach ihrem Update wieder am Server an.

Für jede angemeldete Person (nur die eigene):

| Weg | Körper | Antwort |
|---|---|---|
| `POST /anmeldedienst/name` | `{"name": "…"}` | `{"ok": true, "name": …}` |
| `POST /anmeldedienst/benutzer` | `{"benutzer": "…"}` | `{"ok": true, "benutzer": …}`. Regeln wie beim Anlegen. War der Anzeigename gleich dem alten Benutzernamen, wandert er mit; ein eigener bleibt. Die Sitzung bleibt. |
| `POST /anmeldedienst/mail` | `{"mail": "…"}` | `{"ok": true, "mail": …}`; mit E-Mail-Versand `{"ok": true, "mail": <bisherige>, "ausstehend": <neue>}`, die neue gilt erst nach dem Link (neuer Link frühestens nach 5 Minuten, sonst 429). Eigene E-Mail-Adresse zum Anmelden; leer nimmt sie weg. Ungültig oder schon vergeben 400. |
| `POST /anmeldedienst/selbst-loeschen` | `{"passwort": "…"}` | `{"ok": true}` und abgemeldet. Falsches Passwort 403, gesperrt 429 (Zähler wie beim Anmelden, der je Person aber ohne Adresse), letzter Admin 409. Daten wie beim Löschen durch einen Admin. |

Nur für Admins (sonst 403):

| Weg | Körper | Wirkung |
|---|---|---|
| `GET /anmeldedienst/personen` | – | `{"personen": [{"id", "benutzer", "mail" ("" ohne), "anzeige", "admin", "gesperrt", "passwort_offen", "geraete", "mail_bestaetigt"}], "mail_versand": bool, "neu_anlegen_offen": bool, "neu_anlegen_einladung": bool, "einladungen": <Anzahl gültiger Codes>, "passwort_regeln": {"min", "gross", "klein", "zahl", "sonder"}, "anmeldesperren": {"namen": [{"id", "benutzer", "anzeige", "bis", "name", "gesamt"}], "unbekannt", "adressen"}, "papierkorb": [{"name", "datum", "groesse"}], "smtp_vorlagen": […], "smtp": {"eingerichtet", "host", "port", "verschluesselung", "benutzer", "absender", "basis", "passwort_gesetzt", "fehler"}}`; keine Pfade, Anschlüsse der Personen, Hashes und nie das SMTP-Passwort. `datum` als `JJJJ-MM-TTTHH:MM`, `groesse` in Bytes. |
| `POST /anmeldedienst/admin/loeschen` | `{"id"}` | Dienst stoppt sofort, Sitzungen enden, ID kommt nach `geloescht`. Ein Datenordner unter `ANMELDEDIENST_PERSONEN` wandert nach `ANMELDEDIENST_PAPIERKORB/<JJJJ-MM-TT_HHMM>_<id>`. Ordner außerhalb von `ANMELDEDIENST_PERSONEN` bleiben, wo sie sind; die Antwort sagt dann `"hinweis": "Daten bleiben in <Ordnername>"` (nie ein Pfad). |
| `POST /anmeldedienst/admin/papierkorb/leeren` | `{"name"}` | löscht den Eintrag endgültig. Der Name muss genau dem Muster entsprechen (kein `..`, kein Pfad). |
| `POST /anmeldedienst/admin/papierkorb/zurueck` | `{"name", "benutzer"}` | stellt den Eintrag als neue Person her (neue ID, Passwort beim ersten Anmelden mit Einmal-Code), Dienst startet sofort. Code wie beim Zurücksetzen. |
| `POST /anmeldedienst/admin/passwort-zuruecksetzen` | `{"id"}` | Passwort beim nächsten Anmelden mit Einmal-Code neu festlegen, Sitzungen und Geräte-Schlüssel enden. Der Code (16 Zeichen) steht im Kopf `X-Zeiterfassung-Code` der Antwort, der Körper bleibt `{"ok": true}`; in der Liste steht nur sein sha256. Ein neuer Aufruf gibt einen neuen Code, der alte gilt nicht mehr. |
| `POST /anmeldedienst/admin/sperren` | `{"id", "gesperrt": bool}` | gesperrt: kein Anmelden, Sitzungen enden, Dienst stoppt. Entsperren beendet alte Sitzungen und startet ihn. |
| `POST /anmeldedienst/admin/anmeldesperre-aufheben` | `{"id"}` | hebt die Sperren nach Fehlversuchen für alle Namen der Person auf (je Name und Adresse, über alle Adressen); Sperren je Adresse bleiben. Unbekannte ID 400. |
| `POST /anmeldedienst/admin/passwort-regeln` | `{"min", "gross", "klein", "zahl", "sonder"}` | Passwort-Regeln für neue Passwörter: `min` ganze Zahl 1 bis 128, die Zeichenarten `true`/`false`, alle Felder Pflicht (sonst 400). Ab Werk 12 Zeichen mit Groß- und Kleinbuchstaben, Zahl und Sonderzeichen; keine Sperrliste. Gespeicherte Passwörter bleiben gültig. Antwort `{"ok": true, "passwort_regeln": {…}}`. |
| `POST /anmeldedienst/admin/neu-anlegen` | `{"offen": bool[, "einladung": bool]}` | Schalter für „Neu anlegen“: offen, sonst zu oder mit `einladung` nur mit Einladungs-Code (ältere Apps schicken nur `offen`). |
| `POST /anmeldedienst/admin/einladung` | `{}` | Neuer Einladungs-Code (7 Tage, einmalig), Code im Kopf `X-Zeiterfassung-Code`, Körper `{"ok": true, "bis": <Sekunden seit 1970>}`. |
| `POST /anmeldedienst/admin/rolle` | `{"id", "admin": bool}` | Admin-Recht geben oder nehmen. |
| `POST /anmeldedienst/admin/test-mail` | `{}` | Test-Mail an die eigene bestätigte Adresse, gleich (nicht im Hintergrund); 400 ohne Versand oder ohne bestätigte Adresse, 429 bei mehr als einer je 30 s, 502, wenn der SMTP-Server sie nicht annimmt. |
| `POST /anmeldedienst/admin/smtp` | `{"host", "port", "verschluesselung", "benutzer", "absender", "basis", "passwort"}` | E-Mail-Versand einrichten (N15c), wirkt sofort; `passwort` leer behält das gespeicherte. Antwort `{"ok": true, "smtp": {…}}` wie in der Liste; 400 mit Grund bei falscher Angabe. |
| `POST /anmeldedienst/admin/smtp/passwort-entfernen` | `{}` | gespeichertes Passwort löschen; Antwort wie oben. |
| `POST /anmeldedienst/admin/smtp/aus` | `{}` | E-Mail-Versand aus: `smtp.json` und Schlüssel werden gelöscht. |
| `POST /anmeldedienst/admin/mail` | `{"id", "mail"}` | E-Mail-Adresse zum Anmelden setzen (leer: entfernen), Regeln wie bei `/anmeldedienst/mail`; Antwort `{"ok": true, "mail": …}`. |

Es zählen nur Admins, die nicht gesperrt sind. Der letzte von ihnen kann sich das Recht nicht nehmen und weder gesperrt noch gelöscht werden (409);
einen gesperrten Admin herabstufen geht. Ob die ausführende Person noch Admin und nicht gesperrt ist, prüft der Anmeldedienst nach dem Lesen der Anfrage
noch einmal auf der aktuellen Liste (sonst 403). Haben sich trotzdem alle Admins ausgesperrt: Befehl `admin-setzen` (siehe Befehle).

## Geräte (Synchronisieren der Desktop- und Handy-App mit diesem Server)

Ein Gerät meldet sich einmal mit Benutzername oder E-Mail-Adresse und Passwort an und bekommt einen Geräte-Schlüssel; das Passwort speichert es nie. Die App schickt beides nur über https (http nur an 127.x); dafür gehört der Anmeldedienst hinter einen Reverse-Proxy mit Zertifikat.

- `POST /anmeldedienst/geraet`, JSON `{"benutzer": "<Benutzername, E-Mail-Adresse oder ID>", "passwort": "…", "name": "<Gerätename, bis 60 Zeichen>"}`
  -> 200 `{"schluessel": "<43 Zeichen>", "id": "<Geräte-ID>"}`. Falsch oder unbekannt 401 (gleiche Meldung, gleiche Rechenzeit), gesperrt 429
  (dieselbe Sperre wie die Anmeldung), Passwort noch nicht festgelegt wie falsch 401, Person gesperrt 403 (erst nach richtigem Passwort), ohne JSON 415, Gerätename ungültig 400.
  Herkunft wie beim Anmelden (Anfragen ohne `Origin`/`Sec-Fetch-Site` gehen, fremde Seiten nicht).
- In der Personenliste steht je Person unter `geraete` nur `id`, `name`, sha256 des Schlüssels, das Salz der Person bei der Ausgabe und das Datum (`seit`).
  Höchstens 10 je Person, das älteste fällt weg.
- `Authorization: Bearer <schluessel>` gilt nur für `GET /api/ablage`, `GET /api/ablage/abgleich-<16 hex>.zsich` sowie `PUT` und `DELETE` auf denselben Namen (`DELETE` seit 22.11.2026: ein Gerät entfernen)
  (Pfad genau so, ohne Umwege). Alles andere mit nur einem Schlüssel: 401. Eine gültige Sitzung geht vor, der Schlüssel zählt dann nicht.
  Mit gültigem Schlüssel gilt die Grenze von 8 MB, sonst die Grenze ohne Sitzung (64 KB); darüber 401 wie bei kleinen Anfragen, ohne den Körper zu lesen (über 8 MB 413). Nach dem Lesen des Körpers prüft der Anmeldedienst den Schlüssel noch einmal.
- Weitergeleitet wird an den Dienst der Person ohne `Authorization` und ohne Cookies, ohne die Personen-Köpfe. `Authorization` geht auch sonst nie an einen Dienst.
- Falsche Schlüssel: 401 `geraet-ungueltig`, sie zählen nicht in die Sperre je Adresse (256 Bit Zufall sind nicht zu raten; ein abgemeldetes Gerät,
  das jede Minute fragt, würde sonst die ganze Adresse aussperren). Die Hashes liegen im Speicher, die Liste wird nur nach einer Änderung neu gelesen.
- Ein Schlüssel gilt nicht mehr nach neuem Passwort oder Zurücksetzen (Salz), Sperre (auch nicht nach dem Entsperren), Löschen der Person oder Entfernen des Geräts.
- Mit Sitzung: `GET /anmeldedienst/geraete` -> `{"geraete": [{"id", "name", "seit"}]}` (nie Hash oder Salz).
  `POST /anmeldedienst/geraet-entfernen` `{"id"}` für eigene Geräte, Admins auch `{"id", "kennung"}` für andere (Regeln wie die übrigen JSON-Wege, unbekanntes Gerät 400).
  Die Admin-Liste `/anmeldedienst/personen` zeigt je Person die Zahl der Geräte (`geraete`).
- Protokoll (seit 16.12.2026): keine Zeile je Anfrage, nur einmal am Tag eine Übersicht über alle Personen zusammen, ohne Namen, Kennungen oder Adressen: „Geräte-Ablage am TT.MM.JJJJ: N abrufe, N schreibzugriffe, N abgewiesen“ (`GERAETE_ZAEHLER`; abgewiesen = Schlüssel ungültig oder Gerät nicht mehr aktiv). Sie erscheint mit dem ersten Abruf des nächsten Tages.

## Angemeldete Geräte sehen und abmelden (Z5, Entscheidung des Entwicklers 14.12.2026)

Jede angemeldete Person sieht ihre aktiven Sitzungen: Browser-Sitzungen (Cookie) und Geräte-Schlüssel (siehe Geräte). Je Eintrag: grobe Art (Browser mit Browser und System aus dem User-Agent, z. B. „Browser · Chrome · Windows“; Apps als Android-App oder Windows-App nach der Fassung, die die App bei der Anmeldung mitschickt; kein Fingerprinting), angemeldet seit, zuletzt aktiv (Datum, Uhrzeit), „Dieses Gerät“ markiert.

- Wege: `GET /anmeldedienst/sitzungen` (die Liste), `POST /anmeldedienst/sitzung-beenden` `{"id"}` (einen Eintrag abmelden) und `POST /anmeldedienst/sitzungen-beenden` `{}` („Alle anderen Geräte abmelden“).
- Aktionen: einzelne Sitzung abmelden, „Alle anderen Geräte abmelden“ (alle außer der aktuellen), beides mit Rückfrage. Ein abgemeldeter Geräte-Schlüssel ist ungültig; das Gerät meldet sich neu an (mit Passwort).
- Admin: kann für eine Person alle Browser-Sitzungen und Geräte beenden (`POST /anmeldedienst/admin/sitzungen-beenden` `{"id"}`); wählt er sich selbst, bleibt seine gerade benutzte Sitzung.
- Neues Passwort und „Passwort vergessen“ beenden schon immer alle Sitzungen und Geräte-Schlüssel der Person (neues Salz, siehe oben); dafür ist nichts Neues nötig.
- Sicherheit: nur eigene Sitzungen sichtbar. Die Antworten tragen nur zufällige Kennungen je Eintrag, nie Sitzungs-IDs, Hashes oder Schlüssel. Schreibzugriffe gelten wie alle JSON-Wege (JSON-Kopf, Herkunft, begrenzt gegen Missbrauch).
- Gespeichert wird nur, was die Liste braucht (Art, Zeitpunkte), nur solange die Sitzung bzw. das Gerät gilt. IP-Adresse und vollständiger User-Agent werden nicht gespeichert (Datenschutz; zum Wiedererkennen reichen Art und Zeiten). Eine Sicherung des Datenordners (Personenliste, `sitzungen.json`) enthält Art und Zeitpunkte, solange sie aufbewahrt wird.

## Interner Anschluss (z. B. Home Assistant)

Reicht ohne Anmeldung, aber nur mit Token (`Authorization: Bearer <Token>`, sonst 401), nur `GET` und `HEAD` auf `/health`, `/api/heute` und `/api/version` an den Dienst einer Person durch. Andere Methoden bekommen 405,
andere Wege 404 (bis 18.11.2026 ging jeder Lesezugriff durch, auch Exporte). Host: Mit `HO_HOSTS` prüft die App (dort steht `127.0.0.1:<intern>`),
ohne Liste lässt der Anmeldedienst nur IP-Adressen und `localhost` durch (sonst 421).
Er lauscht auf `ANMELDEDIENST_INTERN_HOST` (Vorgabe `127.0.0.1`).
Im Container steht im Vorschlag `0.0.0.0`, nach außen nur `127.0.0.1:8099:8099`: Docker leitet Anschlüsse an die Netzadresse des Containers, nicht an sein 127.0.0.1.
Ein Lauschen auf `127.0.0.1` im Container ginge deshalb nicht. Darum verlangt jeder interne Port seit 14.12.2026 immer das Token (D1): Mit Docker Engine vor 28 kann ein Gerät im selben LAN `<container-ip>:8099` direkt erreichen, die Bindung an `127.0.0.1` gilt dort nicht. Das Token kommt aus `ANMELDEDIENST_INTERN_TOKEN` (in der `.env`, die Hausautomation schickt `Authorization: Bearer <Token>`); fehlt es, erzeugt der Anmeldedienst beim Start ein zufälliges (256 Bit, nur im Speicher, nie im Protokoll), dann bleibt der interne Port für alle zu (401). Es darf trotzdem kein weiterer Container in dieses Netz (Kommentar in `compose.yaml`).

## Befehle

Im laufenden Container (`-it` nur, wenn ein Passwort abgefragt wird):

```
docker exec -it zeiterfassung python /anmeldedienst/anmeldedienst.py person-anlegen <benutzer> [--anzeige "<Name>"] <datenordner> [--passwort-beim-ersten-login] [--intern <anschluss>] [--admin]
docker exec -it zeiterfassung python /anmeldedienst/anmeldedienst.py passwort-setzen <id>
docker exec zeiterfassung python /anmeldedienst/anmeldedienst.py einmal-code <id>
docker exec -it zeiterfassung python /anmeldedienst/anmeldedienst.py person-loeschen <id>
docker exec zeiterfassung python /anmeldedienst/anmeldedienst.py liste
docker exec zeiterfassung python /anmeldedienst/anmeldedienst.py admin-setzen <id|benutzer>
docker exec zeiterfassung python /anmeldedienst/anmeldedienst.py gesund
```

- `person-anlegen` gibt die ID und den Anschluss aus; der Anschluss kann sich beim Start der Person ändern (siehe Aufbau), die Ausgabe veraltet dann. Mit `--passwort-beim-ersten-login` fragt es kein Passwort ab und läuft ohne Terminal.
- `einmal-code` gibt einem Konto ohne Passwort einen neuen Einmal-Code (gilt 72 Stunden, der alte gilt danach nicht mehr) und zeigt ihn nur auf der Konsole des Befehls. Beim Start meldet das Protokoll den Befehl (seit 10.12.2026, Rest a aus T5) auch für Konten, deren Frist (`einmal_bis`) schon abgelaufen ist.
- `liste` zeigt ID, Benutzername, Anzeigename, Datenordner und internen Anschluss.
- Ein Datenordner und ein Anschluss gehören nur einer Person. Neues Passwort gilt sofort und beendet die offenen Sitzungen dieser Person.
- Per Befehl Angelegte und Gelöschte wirken nach einem Neustart des Containers (auf der Seite Angelegte sofort). `person-loeschen` entfernt nur den Eintrag, nie die Daten.
  Läuft der Dienst einer so gelöschten Person noch, bekommt keine neue Person seinen Anschluss.
- `gesund` (seit 16.12.2026) ist der Healthcheck des Containers (siehe `/health` oben; `interval: 60s`, `timeout: 15s`, `retries: 3`, `start_period: 120s`: Fehlschläge in den ersten zwei Minuten zählen nicht): Rückgabe 0 gesund, 1 unhealthy, keine Ausgabe (Docker speichert sie sonst im Status des Containers).
- `admin-setzen` ist der Notausgang, wenn kein nicht gesperrter Admin mehr übrig ist: Die Person wird Admin, ihre Sperre fällt weg (wirksam nach Neustart).
- `umziehen <neuer datenordner> [--probe]` (nur bei gestopptem Container, also mit `docker compose run --rm`, nicht `docker exec`): kopiert jeden Ordner außerhalb von `ANMELDEDIENST_PERSONEN` nach `ANMELDEDIENST_PERSONEN/<id>`,
  vergleicht jede Datei Byte für Byte und prüft jede Datenbank mit `integrity_check`, dann schreibt es die Liste mit den neuen Ordnern als `anmeldedienst.json` in den neuen Datenordner (dazu `sitzungen.json`, bei eingerichtetem E-Mail-Versand `smtp.json` und `.smtp_schluessel`, Rechte 0600, nie in den Ausgaben).
  Interner Anschluss, Admin, Passwörter und Geräte bleiben. Alte Ordner und die alte Personenliste bleiben unberührt liegen (Rückweg). Bei einem Fehler legt es nichts an (außer er kommt erst nach dem Schreiben der neuen Liste: dann meldet es „Umzug fertig“ mit dem Grund); ein zweiter Aufruf ändert nichts. `--probe` zeigt nur, was passieren würde.
  Vorher prüft es den freien Platz (Bytes aller Ordner plus 256 MB) und lehnt ab, wenn eine Datenbank einen `-journal`-Rest hat oder im Ziel eine Personenliste unter dem früheren Namen liegt.
  Ob der Container läuft, sieht der Befehl in `docker compose run` nicht: vorher `docker compose stop` und mit `docker compose ps` prüfen, dass er nicht mehr läuft.
- Dienst und Befehle ändern die Liste nie gleichzeitig: Wer schreibt, legt vorher `<Personenliste>.sperre` an, also `anmeldedienst.json.sperre` (die anderen warten).
  Eine Sperre älter als 30 s gilt als Rest eines abgestürzten Prozesses und wird entfernt.

## E-Mail (seit 12.12.2026, N15, Entscheidung des Entwicklers 12.12.2026)

**Einrichten (seit 13.12.2026, N15c, Entscheidung des Entwicklers 13.12.2026):** nur in der App, als Admin unter Einstellungen › Geräte und Anmeldung ›
Personen verwalten › **E-Mail-Versand einrichten**. „Anbieter“ füllt Server, Port und Verschlüsselung aus den Vorlagen, dazu Benutzer, Absender (leer: der Benutzer),
die öffentliche Adresse dieses Servers (`https://…`, ohne Pfad) und das Passwort des Mail-Kontos. **Speichern** wirkt sofort, ohne Neustart; danach
**Test-Mail an mich senden** (an die eigene bestätigte Adresse, höchstens eine je 30 Sekunden). **E-Mail-Versand ausschalten** löscht die Einrichtung samt Passwort.
Über die Umgebung lässt sich der Versand nicht mehr einrichten (die früheren `ANMELDEDIENST_SMTP_*` wirken nicht).

Ohne Einrichtung verschickt der Anmeldedienst keine E-Mails, und alles bleibt wie vorher (kein Link „Passwort vergessen“, die Wege unten
leiten zur Anmeldung bzw. antworten 404, ein neues Passwort gibt es nur über „Passwort zurücksetzen“ mit Einmal-Code). Mit ihr:

- Versand nur über den SMTP-Server, den der Admin einträgt, nur verschlüsselt: SMTPS (`ssl`, Vorgabe-Anschluss 465) oder STARTTLS (`starttls`, 587),
  immer mit Prüfung von Zertifikat und Hostname (`ssl.create_default_context()`). Bietet der Server kein STARTTLS an, geht nichts hinaus, auch kein Passwort.
  Nur `smtplib` der Standardbibliothek, nur Text-Mails, Absender aus der Einrichtung, Empfänger genau eine geprüfte Adresse (keine Kopfzeilen aus Eingaben).
  Versendet wird im Hintergrund (höchstens 100 Aufträge warten, Zeitlimit 20 s je Schritt); Fehler stehen nur mit ihrer Art im Protokoll, nie mit Adresse oder Passwort.
  EHLO nennt nur `localhost` (nie den Rechnernamen oder eine interne Adresse).
- Erlaubte Ziele (gegen SSRF): Port nur 25, 465, 587 oder 2525 (auch in Vorlagen). Der Server darf nicht auf diesen Rechner zeigen (`localhost`, 127.0.0.0/8, ::1),
  nicht auf Link-Local (IPv4 und IPv6, auch die Cloud-Metadaten-Adresse), 0.0.0.0, :: oder Multicast. Geprüft beim Speichern (IP-Angaben und `localhost`),
  beim Verbinden für jede Adresse der Namensauflösung und nach dem Verbinden noch einmal für die Gegenstelle (gegen DNS-Rebinding), bevor etwas gesendet wird.
  Private Adressen im eigenen Netz (eigenes Mail-Relay) bleiben erlaubt. Eine Datei mit anderem Port oder gesperrtem Ziel gilt als kaputt (kein Versand).
- Links nur aus der eingetragenen öffentlichen Adresse (nur `https`, ohne Pfad, Benutzer und Abfrage), nie aus dem Host-Kopf der Anfrage.
- Ablage: `smtp.json` im Datenordner (`ANMELDEDIENST_DATEN`, atomar geschrieben, nur für den Besitzer lesbar). Das Passwort steht dort nur verschlüsselt
  (AES-256-GCM über OpenSSL wie bei Sicherung und Synchronisieren, `app/daten/aes.py`; je Speichern ein neuer Einmalwert; Server, Port, Verschlüsselung und Benutzer
  sind mit geprüft). Der Schlüssel (32 Byte Zufall) liegt getrennt in `.smtp_schluessel` daneben, ebenfalls nur für den Besitzer. Das Passwort ist nur schreibbar:
  Antworten sagen nur „Passwort gesetzt“ ja/nein, ein leeres Feld behält das alte (nicht, wenn sich Server, Port, Verschlüsselung oder Benutzer ändern: dann neu eintragen),
  „Passwort entfernen“ löscht es. Es steht nie in einer Antwort, im Protokoll, in der Personenliste, in den Daten der Personen (Sicherungen der Zeiten) oder in der Umgebung
  der Dienste. Schutz: Wer nur `smtp.json` oder eine Kopie davon hat, liest das Passwort nicht. Kein Schutz: Wer den ganzen Datenordner samt `.smtp_schluessel` hat,
  kann es entschlüsseln; den Datenordner deshalb wie bisher nur für den Container lesbar halten.
  Sicherungen von `/data` enthalten das SMTP-Passwort (verschlüsselt, Schlüssel liegt daneben) – sicher aufbewahren.
- Ist `smtp.json` kaputt oder passt das Passwort nicht mehr (Schlüssel fehlt oder falsch, Datei verändert), verschickt der Dienst nichts (wie ohne Einrichtung),
  die Verwaltung zeigt „Bitte das Passwort neu eintragen“ bzw. „Angaben neu speichern“, und das Protokoll eine Zeile ohne Einzelheiten.
  Ist der Versand eingerichtet, aber so gestört, bleibt „Neu anlegen“ zu (Meldung wie bei abgeschaltetem Neu anlegen; Admins sehen in der Verwaltung „E-Mail-Versand gestört – Passwort neu eintragen“), damit nie Konten ohne Bestätigung entstehen. Ohne `smtp.json` (nie eingerichtet oder ausgeschaltet) bleibt alles wie ohne Versand.
- **Neu anlegen:** Die Adresse ist Pflicht. Die Anlage wird keine Person, sondern wartet in der Liste unter `ausstehend` (Namen, Adresse, Passwort-Hash, sha256 des Links),
  ohne Dienst, nicht anmeldbar. Die Mail enthält `/bestaetigen?t=<Link>` (32 Byte Zufall, gespeichert nur der sha256), gültig 24 Stunden und nur einmal.
  Der Link zeigt ein Passwortfeld mit Knopf; erst der Knopf (POST von der eigenen Seite, mit dem beim Neu anlegen gewählten Passwort, falsch: 401) legt die Person an,
  startet ihren Dienst und meldet sie an. Mail-Scanner, die Links abrufen, legen so nichts an, und wer die Mail liest, bestätigt nie ein Konto mit einem Passwort,
  das ein anderer gewählt hat. Ist „Neu anlegen“ inzwischen zu, der Name inzwischen vergeben oder kein Platz mehr frei, entsteht kein Konto (409); dann bitte neu anlegen.
  Mit E-Mail-Versand nimmt „Neu anlegen“ keinen Benutzernamen mit @ an (sonst verriete die Antwort, ob eine Person diese Adresse hat), ebenso das Ändern des eigenen
  Benutzernamens (`POST /anmeldedienst/benutzer`, 400, sonst würde der Name eine Anmelde-Adresse ohne Bestätigung); Admins legen solche weiter an.
  Die Antwort auf das Formular ist für jede Adresse gleich („falls die Adresse noch nicht verwendet wird“); an eine vergebene Adresse geht nichts.
  Ein zweites Formular mit denselben Angaben (Benutzername und Passwort) schickt frühestens nach 5 Minuten einen neuen Link (der alte gilt nicht mehr).
  Andere Angaben zur selben Adresse ersetzen keine wartende Anlage: Bis zu 3 Anlagen je Adresse warten nebeneinander, jede mit eigener Mail und eigenem Link;
  wer zuerst mit dem passenden Passwort bestätigt, bekommt die Adresse, die anderen verfallen. So blockiert eine fremde Anlage keine Adresse.
  Höchstens 40 Anlagen warten zugleich, und im ganzen Dienst gehen höchstens 20 Bestätigungsmails je Stunde hinaus (`AUSSTEHEND_MAX`, `ANLAGE_MAILS_JE_STUNDE`, seit 14.12.2026: sonst schickte, wer viele Adressen hat, beliebig viele Mails über das SMTP-Konto des Admins). Darüber gleiche Antwort ohne Mail und ohne Anlage, mit einer Zeile im Protokoll; wartende Anlagen bleiben bis zum Ablauf (keine neue verdrängt sie); abgelaufene räumt der Anmeldedienst stündlich weg. Die erste Person bestätigt ebenso (bis dahin bleibt „Neu anlegen“ offen); ohne E-Mail-Versand wird
  sie wie bisher sofort angelegt. Anlegen durch einen Admin (Befehl, Papierkorb) bleibt unverändert.
- **Passwort vergessen** (`/passwort-vergessen`, Link auf der Anmeldeseite): Benutzername oder E-Mail eingeben, die Antwort ist immer gleich. Eine Mail geht nur an eine
  bestätigte Adresse (`mail_bestaetigt`) einer nicht gesperrten Person, höchstens 3 je Person und Stunde; je Adresse der Anfrage höchstens 3 Anfragen je Stunde (danach 429).
  Hinter einem Proxy deshalb `ANMELDEDIENST_PROXY` setzen: Ohne ihn teilen sich alle die Adresse des Proxys, und 3 Anfragen von irgendwem sperren „Passwort vergessen“ eine Stunde für alle.
  Der Link `/zuruecksetzen?t=<Link>` gilt 60 Minuten (nur der sha256 in der Liste). Ein neuer ersetzt keinen gültigen: Höchstens 2 gelten zugleich, danach geht keine
  Mail mehr hinaus, bis einer abläuft (so macht eine fremde Anfrage den Link der Person nicht ungültig). Einlösen und jedes neue Passwort entwerten alle.
  Abrufen zeigt nur das Formular; das neue Passwort (Regeln wie sonst) beendet alle Sitzungen, und wie bei jedem neuen Passwort gelten Geräte-Schlüssel und die Marke
  „bekannter Browser“ nicht mehr (sie hängen am Salz: Wer sein Passwort vergessen hat, meldet seine Geräte bewusst neu an).
- **Eigene Adresse ändern** (`POST /anmeldedienst/mail`): Die neue Adresse gilt erst nach dem Link an sie (24 Stunden, einmalig, Knopf mit dem eigenen Passwort);
  bis dahin bleibt die alte, auch zum Anmelden. Danach gilt ein offener Link „Passwort vergessen“ an die alte Adresse nicht mehr. Ein neuer Link frühestens
  nach 5 Minuten (sonst 429). Falsche Passwörter am Knopf zählen je Person wie beim Anmelden (gesperrt: 429); nach 5 falschen ist die neue Adresse verworfen.
  Leer nimmt die Adresse sofort weg. Vom Admin gesetzte Adressen gelten als bestätigt; selbst gesetzte ohne E-Mail-Versand (wie vor N15) nicht.
- Falsche Links zählen je Adresse wie Anmeldeversuche (30, danach 429). Die Verwaltung zeigt, ob der Versand eingerichtet ist und welche Adressen bestätigt sind,
  und schickt auf Wunsch eine Test-Mail an die eigene bestätigte Adresse.

Vorlagen: In der Verwaltung unter „E-Mail-Versand einrichten“ füllt die Auswahl „Anbieter“ Server, Port und Verschlüsselung für gängige Anbieter aus
`smtp_vorlagen.json` (neben `anmeldedienst.py`, mit Quelle je Anbieter) und zeigt deren Hinweis (etwa App-Passwort nötig); „Eigener Server“ lässt alles von Hand.
Nicht nutzbare Anbieter (Outlook.com, Microsoft 365: nur OAuth, das der Dienst nicht kann) stehen ausgegraut mit Grund da. Eigene Vorlagen ergänzen: `smtp_vorlagen.json` im Datenordner
(`ANMELDEDIENST_DATEN`, gleiche Form `{"vorlagen": [{"id", "name", "host", "port", "verschluesselung", "benutzer", "hinweis", "nutzbar"}]}`; `id` aus `a-z 0-9 _ -`,
nur `ssl` oder `starttls`, Port 1 bis 65535, Host ohne `https://` und Pfad); gleiche `id` ersetzt eine mitgelieferte. Ist die Datei kaputt, steht eine Zeile
im Protokoll und es gelten nur die mitgelieferten. Gelesen wird beim Start.
Erster Start: Eingerichtet wird der Versand von einem Admin in der App, also erst, wenn die erste Person angelegt ist.

## Umgebung

| Variable | Vorgabe | Bedeutung |
|---|---|---|
| `ANMELDEDIENST_DATEN` | `/data` | Ordner der Personenliste (`anmeldedienst.json`; eine ältere Liste benennt der Dienst beim Start um) und der Sitzungen (`sitzungen.json`) |
| `ANMELDEDIENST_APP` | `/app/server.py` | Dienst je Person |
| `ANMELDEDIENST_PERSONEN` | `/ablage/personen` | Datenordner neuer Personen |
| `ANMELDEDIENST_PAPIERKORB` | `/ablage/papierkorb` | Daten gelöschter Personen. Im selben Mount wie `ANMELDEDIENST_PERSONEN` (Vorschlag: ein Mount `/ablage`), dann ist Verschieben ein Umbenennen. Sonst wird erst nach `<eintrag>.teil` kopiert und dann umbenannt; `.teil` zeigt der Papierkorb nie. Scheitert das Verschieben, bleibt die Person samt Daten. |
| `ANMELDEDIENST_PROFILE` | – | Profile (`*.json`) für jede neue Person |
| `ANMELDEDIENST_PROXY` | – | Adresse des eigenen Proxys (siehe Sperre nach Fehlversuchen) |
| `ANMELDEDIENST_SICHER` | – | `1`: Cookies immer mit Secure |
| `ANMELDEDIENST_INTERN_HOST` | `127.0.0.1` | Adresse der internen Anschlüsse |
| `ANMELDEDIENST_INTERN_TOKEN` | zufällig | Die internen Ports verlangen immer den Kopf `Authorization: Bearer <Token>` (seit 14.12.2026); ohne Wert erzeugt der Dienst beim Start ein zufälliges nur im Speicher, der interne Port bleibt dann zu |
| `HOST`, `PORT`, `HO_HOSTS` | `0.0.0.0`, `8000`, – | wie bei der App. `HO_HOSTS` leer: nur IP-Adressen und `localhost`, andere Namen bekommen 421 „Unbekannte Adresse …“; beim Start steht dazu eine Zeile im Protokoll. |

Es gibt keine Brücke: Variablen mit dem früheren Namen werden nicht mehr gelesen. Beim Ausrollen (`werkzeuge/bauen/zeiterfassung_ausrollen.py`) benennt das Werkzeug die Schlüssel in der `.env` am Ziel einmal um (Werte unverändert, nie in der Ausgabe); der Rückweg spielt die gesicherte alte `.env` zurück. Wer den Server selbst betreibt: vor dem Update in der `.env` bei jeder Variable des Anmeldedienstes den Vorsatz auf `ANMELDEDIENST_` ändern (Rest des Namens und Wert bleiben), dann neu starten. Mehr in den Versionshinweisen bzw. im Wiki (Server-Docker).

Grenzen gegen Überlast: höchstens 64 gleichzeitige Verbindungen je Anschluss (weitere schließt der Anmeldedienst sofort); sind nur noch 16 oder weniger frei,
höchstens 8 je Gegenstelle (nicht für `ANMELDEDIENST_PROXY`); höchstens 32 davon für Warte-Anfragen des Sofort-Syncs (`WARTE_GRENZE`, siehe oben). Anfragezeile und Kopf zusammen höchstens 10 s, 60 s je Lese- oder Schreibschritt, ein ganzer Körper höchstens 30 s (über 64 KB 300 s),
höchstens 2 große Körper (über 64 KB) zugleich, sonst nach 30 s 503. Ein Körper über der Grenze (8 MB mit Sitzung oder gültigem Geräte-Schlüssel, sonst 64 KB)
bekommt 413, auf den Wegen der App (`/api/…`, Ablage) ohne Sitzung oder gültigen Schlüssel bis 8 MB 401; den ungelesenen Rest liest der Anmeldedienst danach höchstens 1 s lang und verwirft ihn, damit die Antwort ankommt. Im Vorschlag zusätzlich `mem_limit` und `pids_limit`.

## Einrichtung

1. Ordner `app` und `anmeldedienst` auf den Server kopieren, leere Ordner `anmeldedienst-daten` und `personen-ablage` (mit den Unterordnern `personen` und `papierkorb`) anlegen.
2. `compose.yaml` nach `compose-vorschlag.yaml` anlegen (echte Namen, Adressen und Pfade einsetzen). Vor dem ersten Start `.env` aus `.env.beispiel` mit `PUID` und `PGID` anlegen (Nummern: `id <benutzer>`) und die beiden beschreibbaren Ordner aus Schritt 1 (`anmeldedienst-daten` und `personen-ablage`, im Paket `data` und `ablage`) mit `sudo chown -R <uid>:<gid>` diesem Benutzer geben (Wiki Server-Docker). Netzangaben wie DNS und `ANMELDEDIENST_PROXY` kannst du ebenso als Variablen in dieselbe `.env` legen und in der Compose mit `${NAME}` einsetzen; die `.env` gehört nie ins Git. Der Vorschlag begrenzt das Docker-Log auf drei Dateien zu je 10 MB (`logging`, gilt erst nach „Erstellen“ des Containers, also das Projekt neu erstellen) und gibt dem Dienst beim Stoppen 20 Sekunden (`stop_grace_period`). Dann den Container starten.
3. Sofort die erste Person auf der Anmeldeseite anlegen (sie wird Admin), solange der Proxy noch nicht auf den Anmeldedienst zeigt
   (dann erreicht die Seite nur das Gerät selbst).
4. Erst danach den Proxy für alle Namen und die Notfall-Wege auf den Anschluss des Anmeldedienstes zeigen lassen (im Vorschlag 127.0.0.1:8100).
   Der interne Anschluss bleibt auf 127.0.0.1:8099. Eine Person bekommt ihn nur, wenn ein Admin sie mit `person-anlegen <name> … --intern 8099` einträgt
   (siehe Befehle); wer sich über „Neu anlegen“ anlegt, hat keinen. Nicht gebraucht: die Zeile `127.0.0.1:8099:8099` löschen. `ANMELDEDIENST_PROXY` auf die Adresse setzen, von der der Proxy den Anmeldedienst erreicht.
   Wer den internen Port nutzt: in der `.env` `ANMELDEDIENST_INTERN_TOKEN=<langer Zufallswert>` eintragen und denselben Wert in der Hausautomation als Kopf `Authorization: Bearer <Token>` senden. Ohne Token bleibt der Port zu (401).
5. Geräte, die diesen Server als Server-Adresse zum Synchronisieren eintragen: in der App unter Synchronisieren in der Kachel „Eigener Server als Speicherort“ Benutzername oder E-Mail und
   Passwort eintragen. Das Gerät meldet sich damit einmal an und gleicht danach mit seinem Geräte-Schlüssel ab (siehe Geräte). Ohne Anmeldung
   bekommt `/api/ablage` 401 und die App zeigt „Der Server verlangt eine Anmeldung“.
6. Im Browser „Abmelden“ im Menü der App und „Neu anlegen“ ausprobieren.

## Grenzen

- Seit 14.12.2026 stellt der Anmeldedienst beim ersten Start einmal alle Daten auf nur Besitzer um (Ordner 0700, Dateien 0600) und sichert vorher jede Datenbank. Sicherungsaufgaben am Server, die als anderer Benutzer lesen, brauchen danach eigene Rechte.
- E-Mails nur mit eigenem SMTP-Server; ohne ihn gibt es kein Zurücksetzen per Mail. Wer die Basis-Adresse falsch einträgt, verschickt Links, die nicht gehen:
  dann „Test-Mail an mich senden“ und einen Link aus der Mail selbst ausprobieren.
- Die Anmeldeseite nennt keine Namen mehr (seit 12.12.2026). Wer einen Namen kennt, kann ihn eintippen; ob es ihn gibt, verraten weder Meldung noch Rechenzeit noch Sperre.
  Seit 14.12.2026 zählt auch die Grenze über alle Adressen je eingegebenem Namen; auch eine Sperre verrät nicht mehr, dass zwei Namen zu einem Konto gehören.
- Eigenen Benutzernamen oder eigene E-Mail-Adresse ändern (`POST /anmeldedienst/benutzer`, `/anmeldedienst/mail`) verrät nicht, ob es den Namen oder die Adresse schon gibt (Meldung „kann man nicht nehmen“ wie beim Neu anlegen). Jede Fehlanfrage zählt je Adresse mit den Fehlversuchen beim Neu anlegen; ab der Grenze antwortet der Dienst mit 429.
- Ohne `ANMELDEDIENST_PROXY` sehen die Sperren je Adresse hinter dem Proxy nur dessen Adresse: dann teilen sich alle diese Grenzen (auch die 5 Anlagen und die Geräte-Anmeldung).
- Nach der Anmeldung geht es immer zu `/` (keine Rückkehr zur vorher aufgerufenen Seite, damit keine Umleitung auf fremde Seiten möglich ist).
- Ob der Dienst am Anschluss wirklich der eigene ist, prüft der Anmeldedienst an der Startzeile in der eigenen Ausgabe des Prozesses und am eingetragenen Anschluss (seit 18.11.2026). Die frühere Lücke in der ersten Sekunde nach einem Neustart („nicht ganz dicht“) ist behoben: Ein fremder Prozess auf dem Anschluss bekommt nichts weitergeleitet.
- Zwischen der Probe des Anschlusses und dem Binden durch den Dienst liegt ein kurzes Fenster, in dem ein anderer Prozess den Anschluss nehmen kann. Das ist unschädlich: Bis zur Startzeile geht nichts durch (Anfragen bekommen 502), und die Person bekommt danach einen neuen Anschluss. Ganz ohne Fenster ginge es nur, wenn der Anmeldedienst den gebundenen Anschluss an `app/server.py` übergäbe.
- Interne Anschlüsse (z. B. Home Assistant) sind fest und werden nicht neu gewählt.
