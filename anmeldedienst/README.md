# Anmeldedienst: ein Container für mehrere Personen

Stand 19.11.2026. Die App unter `app/` bleibt unverändert. Der Anmeldedienst wird leer ausgeliefert (keine Personen, keine Personenliste).

## Aufbau

- `anmeldedienst.py` lauscht auf `HOST:PORT` (Vorgabe `0.0.0.0:8000`) und startet je Person den unveränderten Dienst `python -u /app/server.py`
  mit eigenem Datenordner (`HO_DATEN`) auf `127.0.0.1:<Anschluss>`. Stürzt ein Dienst ab, startet er ihn neu (Pause wächst bis 60 s).
  SIGTERM beendet alle Dienste sauber. Weitergeleitet wird nur an einen Dienst, den der Anmeldedienst selbst für genau diese ID gestartet hat, der noch läuft, seine Startzeile geschrieben hat und dessen Anschluss zum Eintrag der Person passt (sonst 502).
- **Anschluss und Startzeile (seit 18.11.2026):** Vor jedem Start eines Dienstes, auch nach einem Absturz, prüft der Anmeldedienst, ob der Anschluss der Person frei ist, mit derselben Regel wie `app/server.py` beim Binden. Ist er belegt, oder endete der Dienst davor, bevor er sich meldete, bekommt die Person einen Anschluss, den das System gerade vergibt. Er steht danach in der Personenliste und im Speicher, im Protokoll steht „Anmeldedienst: Dienst von <id> nutzt jetzt Anschluss N statt M“. Der Anschluss einer Person kann sich also beim Start ändern. Neu angelegte Personen bekommen weiter den nächsten Anschluss ab 8101, den keine andere Person und kein laufender Dienst belegt.
  Der Dienst meldet das Binden seines Anschlusses mit der Zeile „Zeiterfassung-App läuft auf Port …“ (`START_ZEILE`, eine Schnittstelle zu `app/server.py`: ändert sich der Text, leitet der Anmeldedienst nichts mehr weiter; `StartzeileTest` in `tests/test_anmeldedienst.py` fällt dann auf; `pruef_design.py` hat dieselbe Zeile als `DIENST_START`). Erst danach leitet der Anmeldedienst an ihn weiter: Bis dahin, etwa nach einem Neustart des Dienstes, bekommen Anfragen 502 und `/health` 503. Die Ausgabe (stdout und stderr) jedes Dienstes läuft über den Anmeldedienst in dessen Protokoll.
- Personenliste `anmeldedienst.json` im Ordner `PFOERTNER_DATEN` (Vorgabe `/data`), atomar geschrieben, nur für den Besitzer lesbar. Darin außerdem
  `geloescht` (IDs gelöschter Personen, nie wieder vergeben), `geloescht_ordner` (ihre Datenordner) und `neu_anlegen_offen` (Schalter der Admins).
  Liegt dort schon eine `pfoertner.json` (Bestand), gilt sie weiter und wird nie umbenannt. Liegen beide dort, startet der Anmeldedienst nicht (Meldung im Protokoll):
  dann die nicht benutzte beiseitelegen. Je Person:
  - ID (`kennung`): eine UUID4 (36 Zeichen), vom Anmeldedienst erzeugt, nie geändert, nie wiederverwendet. Ältere Einträge mit `p` und 8 Hex-Zeichen gelten weiter.
  - Benutzername (`benutzer`): 3 bis 80 Zeichen, nur `a-z 0-9 . _ -` oder eine E-Mail-Adresse, klein geschrieben, eindeutig, nie in der Form einer ID (sonst träfen `admin-setzen` und die Geräte-Anmeldung die falsche Person). E-Mails werden nie verschickt.
  - Anzeigename: bis 80 Zeichen, ohne Steuerzeichen und ohne `< > & " '`, nie doppelt (auch nicht in anderer Schreibweise: Groß/klein, Vollbreite, ß/ss,
    zusammengesetzte Umlaute), weil die Anmeldeseite ihn zur Auswahl zeigt. Ohne Angabe ist es der ganze Benutzername bzw. die ganze E-Mail-Adresse.
  - Datenordner, Anschluss des Dienstes, auf Wunsch ein interner Anschluss ohne Anmeldung (`intern`),
  - Passwort als PBKDF2-SHA256 (600 000 Runden, eigenes Salz), kein Klartext. Oder `passwort_offen`: Das Passwort legt die Person beim ersten Anmelden fest.
    Nach Zurücksetzen oder Wiederherstellen steht dazu `einmal_hash`, der sha256 des Einmal-Codes (nie der Code selbst), und `einmal_bis`, das Ende seiner Frist (72 Stunden, `CODE_DAUER`).
  - `admin: true` für Admins, `gesperrt: true` für gesperrte Personen (ihr Dienst läuft nicht).
- Höchstens 20 Personen.

## Anmelden, neu anlegen, abmelden

- Anmeldeseite (`/`, `/anmelden`): Auswahl aus den Anzeigenamen (der Wert dahinter ist die ID), dazu das Passwort. Gibt es nur eine Person, ist sie vorausgewählt;
  nach einem Fehler bleibt die Auswahl stehen. Gesperrte Personen stehen nicht in der Auswahl.
- **Erste Person:** Gibt es noch niemanden, führt die Anmeldeseite direkt zu „Neu anlegen“ mit dem Hinweis „Erste Person anlegen: sie wird Admin“.
  Die zuerst angelegte Person wird Admin, egal ob über die Seite oder per Befehl.
  Ohne Personen ist „Neu anlegen“ immer offen, danach gilt der Schalter der Admins. Seit 21.11.2026 setzt die erste Person einer neuen Liste den Schalter auf zu;
  ältere Listen ohne Schalter bleiben offen. Die Ratenbegrenzung gilt immer.
- Person ohne Passwort (per Befehl mit `--passwort-beim-ersten-login` angelegt, zurückgesetzt, wiederhergestellt oder übernommen): Das Passwort legt sie
  mit einem Einmal-Code fest (`person-anlegen` gibt ihn aus, beim Zurücksetzen und Wiederherstellen steht er im Kopf der Antwort an den Admin; für übernommene
  Konten und offene Konten älterer Fassungen nennt das Protokoll nur den Befehl `einmal-code <id>`, nie den Code). Ein Code gilt 72 Stunden; danach gibt
  ein Admin mit „Passwort zurücksetzen“ oder der Befehl `einmal-code` einen neuen. Seit 30.11.2026 sieht die Anmeldeseite für alle Konten gleich aus: Die Person gibt
  den Einmal-Code ins Feld „Passwort“ ein (Hinweis darüber), erst dann kommt „Passwort festlegen“ (zweimal, mindestens 8 Zeichen; der Code geht verdeckt mit),
  danach normal. Ohne gültigen Code antwortet ein offenes Konto wie jedes Konto auf ein falsches Passwort (401 „Das Passwort stimmt nicht.“, gleiche Rechenzeit,
  Fehlversuch für die Sperre). Den gültigen Code hält keine Sperre auf (er lässt sich nicht erraten), so kann niemand das erste Anmelden verzögern. Per JSON:
  `{"kennung", "passwort": <Code>}` antwortet 409, `{"kennung", "passwort", "passwort2", "code"}` legt fest.
- „Neu anlegen“ (`/neu`): für alle, die die Seite erreichen, solange der Schalter offen ist (sonst eine freundliche Meldung, POST 403, kein Link auf der Anmeldeseite).
  Benutzername oder E-Mail, Anzeigename (freiwillig), Passwort zweimal (mindestens 8 Zeichen).
  Fehlgeschlagene Anfragen zählen je Adresse (Grenze 30 wie bei der Anmeldung, danach 429). Ein vergebener Benutzername bekommt nur die Meldung „Diesen Benutzernamen kann man nicht nehmen. Bitte einen anderen wählen.“ (verrät nicht, ob es ihn gibt).
  Der Anmeldedienst erzeugt die ID, legt den Datenordner `PFOERTNER_PERSONEN/<id>` an (Vorgabe `/ablage/personen`, nie woanders), kopiert die Profile aus `PFOERTNER_PROFILE`
  (alle `*.json` nach `<datenordner>/profile/`, vorhandene bleiben), trägt die Person ein, startet ihren Dienst sofort, wartet höchstens 30 s, bis er seine Startzeile geschrieben hat und auf `/health` antwortet, und meldet sie direkt an.
  Neue Personen bekommen von der App das Voreinstellungs-Profil („Büro + Homeoffice“; beim ersten Start fragt die App „Wie arbeitest du?“). Fehler kommen als deutsche Meldung, die Eingaben bleiben stehen, außer den Passwörtern.
- Sperre nach Fehlversuchen, drei Zähler: 5 Fehlversuche je Person und Adresse, 30 je Adresse, 50 je Person über alle Adressen. Ab der Grenze Sperre ab 30 s,
  jede weitere doppelt so lang, höchstens 1 h. Nach 24 h ohne Versuch beginnt ein Zähler neu.
  seit 10.12.2026 (S16): Die Sperren mit Zähler und Zeitpunkt stehen beim Ändern in einer kleinen JSON-Datei neben `sitzungen.json` und werden beim Start geladen (Wanduhr statt `monotonic`); ein Neustart des Containers setzt sie nicht mehr zurück.
  Die Grenze je Person über alle Adressen gilt nicht an Adressen, von denen sich die Person in den letzten 30 Tagen angemeldet hat (nur im Speicher,
  nach einem Neustart vergessen), und nicht für einen Browser mit ihrer Marke `ho_bekannt` (siehe Cookies). So sperren Fremde mit falschen Passwörtern
  eine Person nicht an ihren eigenen Geräten aus. Die Grenzen je Person und Adresse und je Adresse gelten auch mit Marke.
  Sperre prüfen, Passwort rechnen und Fehlversuch zählen geschehen in einem Schritt: Viele gleichzeitige Versuche überholen die Sperre nicht (höchstens ein Versuch zu viel).
  Unbekannte ID und falsches Passwort ergeben dieselbe Meldung und dieselbe Rechenzeit.
  Geräte-Anmeldungen (`/pfoertner/geraet`) auf ein Konto mit noch offenem Passwort zählen wie ein falsches Passwort für Person, Adresse und gesamt
  (seit 30.11.2026, vorher nur für die Adresse): Bei der Geräte-Anmeldung antworten alle Konten gleich (Meldung, Sperre, Rechenzeit), ein offenes
  Konto verrät sich dort nicht mehr. Das Festlegen mit dem gültigen Einmal-Code hält diese Sperre seit 30.11.2026 nicht mehr auf.
- Fehler, die `http.server` selbst meldet (fremde Methode, kaputte Anfragezeile, zu lange Zeile, zu viele Kopfzeilen), gehen wie in der App als kurzes JSON
  mit den Schutz-Kopfzeilen hinaus (`Handler.send_error`, seit 29.11.2026), auch am internen Anschluss.
- Schutz gegen Massenanlage: je Adresse 5 neue Personen, danach Sperre ab 1 h, jede weitere doppelt so lang, höchstens 24 h (auch bei gleichzeitigen Anfragen).
- Adresse für die Sperren: die Gegenstelle, IPv6 als ganzes /64 (ein Anschluss hat meist beliebig viele Adressen). Ist `PFOERTNER_PROXY` gesetzt und kommt die Anfrage
  von dieser Adresse, gilt der letzte Eintrag von `X-Forwarded-For` über alle Kopfzeilen (den setzt der eigene Proxy; frühere Einträge kann jeder fälschen).
  Trägt eine Anfrage `X-Forwarded-For`, ist `PFOERTNER_PROXY` aber leer, steht einmal je Lauf ein Hinweis im Protokoll.
  `X-Forwarded-Proto: https` (Secure für Cookies, Marke `ho_bekannt`) gilt ebenso nur von `PFOERTNER_PROXY`; sonst nur `PFOERTNER_SICHER=1`.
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
  - `X-Zeiterfassung-Admin: 1`, nur wenn die Person Admin ist.
- Ohne Sitzung gibt es nur `/`, `/anmelden`, `/neu`, `/abmelden`, `/anmeldedienst.css` (alt `/pfoertner.css`), `/health` und `POST /pfoertner/geraet`. API-Aufrufe bekommen 401, Seiten eine Umleitung auf `/anmelden`.
  Ausnahme: die Ablage des Abgleichs mit einem Geräte-Schlüssel (siehe Geräte).
- Jede 401 des Anmeldedienstes trägt `X-Zeiterfassung-Anmeldedienst` und `X-Zeiterfassung-Pfoertner` mit demselben Wert: `anmeldung` (keine oder ungültige Sitzung)
  bzw. `geraet-ungueltig` (Geräte-Schlüssel auf der Ablage ungültig). Installierte Apps lesen nur den alten Kopf.
- Abmelden: `POST /abmelden` per fetch mit JSON antwortet `{"ok": true}`, als Formular leitet es zur Anmeldung um. Die Seite `/abmelden` hat einen Knopf dafür.
- `/health` ist 200, wenn alle laufenden Dienste ihre Startzeile geschrieben haben und auf `/health` antworten (gesperrte zählen nicht), sonst 503, auch solange ein Dienst neu startet. Die Antwort nennt seit 29.11.2026 dazu `version`, `alter_nachtsicherung_stunden` (älteste jüngste Nachtsicherung aller Dienste, ganze Stunden) und `platz_frei_prozent` (kleinster Wert), zusammengefasst ohne Personen, Pfade und Namen (`health_zusammenfassen`). Seit 30.11.2026 nur für angemeldete, nicht gesperrte Admins und für Anfragen aus dem Container selbst (Gegenstelle Loopback, kein `X-Forwarded-For`, `Forwarded` oder `X-Real-IP`, nicht vom Proxy, und `PFOERTNER_PROXY` eingetragen; `health_ausfuehrlich`). Alle anderen bekommen nur `ok` und `version` (die braucht das Ausrollen). Die Dienste werden gleichzeitig gefragt (höchstens 3 Sekunden, `GESUND_ZEIT`). Ein gutes Ergebnis gilt 3 Sekunden (`GESUND_MERKEN`), ein schlechtes 0,5 Sekunden (`GESUND_SCHLECHT_MERKEN`). Ohne `PFOERTNER_PROXY` steht beim Start ein Hinweis im Log (`TEXT_PROXY_LEER`).

## JSON-Wege des Anmeldedienstes (gehen nie an den Dienst)

Gemeinsame Regeln: ohne Sitzung 401, fremde Seite 403, ohne `Content-Type: application/json` 415, Körper höchstens 1 KB und ein JSON-Objekt (sonst 400).
Antwort `{"ok": true, …}` oder `{"fehler": "<deutscher Text>"}` mit 400 (Regel verletzt), 403 (kein Admin) bzw. 409 (letzter Admin).
Jeder Weg `/pfoertner/…` hier und bei den Geräten gilt auch als `/anmeldedienst/…` (genau diese Paare, `WEGE_NEU`); die alten Namen bleiben ohne Frist.

Für jede angemeldete Person (nur die eigene):

| Weg | Körper | Antwort |
|---|---|---|
| `POST /pfoertner/name` | `{"name": "…"}` | `{"ok": true, "name": …}` |
| `POST /pfoertner/benutzer` | `{"benutzer": "…"}` | `{"ok": true, "benutzer": …}`. Regeln wie beim Anlegen. War der Anzeigename gleich dem alten Benutzernamen, wandert er mit; ein eigener bleibt. Die Sitzung bleibt. |
| `POST /pfoertner/selbst-loeschen` | `{"passwort": "…"}` | `{"ok": true}` und abgemeldet. Falsches Passwort 403, gesperrt 429 (Zähler wie beim Anmelden, der je Person aber ohne Adresse), letzter Admin 409. Daten wie beim Löschen durch einen Admin. |

Nur für Admins (sonst 403):

| Weg | Körper | Wirkung |
|---|---|---|
| `GET /pfoertner/personen` | – | `{"personen": [{"id", "benutzer", "anzeige", "admin", "gesperrt", "passwort_offen", "geraete"}], "neu_anlegen_offen": bool, "papierkorb": [{"name", "datum", "groesse"}]}`; keine Pfade, Anschlüsse oder Hashes. `datum` als `JJJJ-MM-TTTHH:MM`, `groesse` in Bytes. |
| `POST /pfoertner/admin/loeschen` | `{"id"}` | Dienst stoppt sofort, Sitzungen enden, ID kommt nach `geloescht`. Ein Datenordner unter `PFOERTNER_PERSONEN` wandert nach `PFOERTNER_PAPIERKORB/<JJJJ-MM-TT_HHMM>_<id>`. Ordner außerhalb von `PFOERTNER_PERSONEN` bleiben, wo sie sind; die Antwort sagt dann `"hinweis": "Daten bleiben in <Ordnername>"` (nie ein Pfad). |
| `POST /pfoertner/admin/papierkorb/leeren` | `{"name"}` | löscht den Eintrag endgültig. Der Name muss genau dem Muster entsprechen (kein `..`, kein Pfad). |
| `POST /pfoertner/admin/papierkorb/zurueck` | `{"name", "benutzer"}` | stellt den Eintrag als neue Person her (neue ID, Passwort beim ersten Anmelden mit Einmal-Code), Dienst startet sofort. Code wie beim Zurücksetzen. |
| `POST /pfoertner/admin/passwort-zuruecksetzen` | `{"id"}` | Passwort beim nächsten Anmelden mit Einmal-Code neu festlegen, Sitzungen und Geräte-Schlüssel enden. Der Code (16 Zeichen) steht im Kopf `X-Zeiterfassung-Code` der Antwort, der Körper bleibt `{"ok": true}`; in der Liste steht nur sein sha256. Ein neuer Aufruf gibt einen neuen Code, der alte gilt nicht mehr. |
| `POST /pfoertner/admin/sperren` | `{"id", "gesperrt": bool}` | gesperrt: kein Anmelden, Sitzungen enden, Dienst stoppt. Entsperren beendet alte Sitzungen und startet ihn. |
| `POST /pfoertner/admin/neu-anlegen` | `{"offen": bool}` | Schalter für „Neu anlegen“. |
| `POST /pfoertner/admin/rolle` | `{"id", "admin": bool}` | Admin-Recht geben oder nehmen. |

Es zählen nur Admins, die nicht gesperrt sind. Der letzte von ihnen kann sich das Recht nicht nehmen und weder gesperrt noch gelöscht werden (409);
einen gesperrten Admin herabstufen geht. Ob die ausführende Person noch Admin und nicht gesperrt ist, prüft der Anmeldedienst nach dem Lesen der Anfrage
noch einmal auf der aktuellen Liste (sonst 403). Haben sich trotzdem alle Admins ausgesperrt: Befehl `admin-setzen` (siehe Befehle).

## Geräte (Synchronisieren der Desktop- und Handy-App mit diesem Server)

Ein Gerät meldet sich einmal mit Benutzername und Passwort an und bekommt einen Geräte-Schlüssel; das Passwort speichert es nie. Die App schickt beides nur über https (http nur an 127.x); dafür gehört der Anmeldedienst hinter einen Reverse-Proxy mit Zertifikat.

- `POST /pfoertner/geraet`, JSON `{"benutzer": "<Benutzername oder ID>", "passwort": "…", "name": "<Gerätename, bis 60 Zeichen>"}`
  -> 200 `{"schluessel": "<43 Zeichen>", "id": "<Geräte-ID>"}`. Falsch oder unbekannt 401 (gleiche Meldung, gleiche Rechenzeit), gesperrt 429
  (dieselbe Sperre wie die Anmeldung), Passwort noch nicht festgelegt wie falsch 401, Person gesperrt 403 (erst nach richtigem Passwort), ohne JSON 415, Gerätename ungültig 400.
  Herkunft wie beim Anmelden (Anfragen ohne `Origin`/`Sec-Fetch-Site` gehen, fremde Seiten nicht).
- In der Personenliste steht je Person unter `geraete` nur `id`, `name`, sha256 des Schlüssels, das Salz der Person bei der Ausgabe und das Datum (`seit`).
  Höchstens 10 je Person, das älteste fällt weg.
- `Authorization: Bearer <schluessel>` gilt nur für `GET /api/ablage`, `GET /api/ablage/abgleich-<16 hex>.zsich` und `PUT` auf denselben Namen
  (Pfad genau so, ohne Umwege). Alles andere mit nur einem Schlüssel: 401. Eine gültige Sitzung geht vor, der Schlüssel zählt dann nicht.
  Mit gültigem Schlüssel gilt die Grenze von 8 MB, sonst die Grenze ohne Sitzung (64 KB); darüber 413. Nach dem Lesen des Körpers prüft der Anmeldedienst den Schlüssel noch einmal.
- Weitergeleitet wird an den Dienst der Person ohne `Authorization` und ohne Cookies, ohne die Personen-Köpfe. `Authorization` geht auch sonst nie an einen Dienst.
- Falsche Schlüssel: 401 `geraet-ungueltig`, sie zählen nicht in die Sperre je Adresse (256 Bit Zufall sind nicht zu raten; ein abgemeldetes Gerät,
  das jede Minute fragt, würde sonst die ganze Adresse aussperren). Die Hashes liegen im Speicher, die Liste wird nur nach einer Änderung neu gelesen.
- Ein Schlüssel gilt nicht mehr nach neuem Passwort oder Zurücksetzen (Salz), Sperre (auch nicht nach dem Entsperren), Löschen der Person oder Entfernen des Geräts.
- Mit Sitzung: `GET /pfoertner/geraete` -> `{"geraete": [{"id", "name", "seit"}]}` (nie Hash oder Salz).
  `POST /pfoertner/geraet-entfernen` `{"id"}` für eigene Geräte, Admins auch `{"id", "kennung"}` für andere (Regeln wie die übrigen JSON-Wege, unbekanntes Gerät 400).
  Die Admin-Liste `/pfoertner/personen` zeigt je Person die Zahl der Geräte (`geraete`).

## Interner Anschluss (z. B. Home Assistant)

Reicht ohne Anmeldung nur `GET` und `HEAD` auf `/health`, `/api/heute` und `/api/version` an den Dienst einer Person durch. Andere Methoden bekommen 405,
andere Wege 404 (bis 18.11.2026 ging jeder Lesezugriff durch, auch Exporte). Host: Mit `HO_HOSTS` prüft die App (dort steht `127.0.0.1:<intern>`),
ohne Liste lässt der Anmeldedienst nur IP-Adressen und `localhost` durch (sonst 421).
Er lauscht auf `PFOERTNER_INTERN_HOST` (Vorgabe `127.0.0.1`).
Im Container steht im Vorschlag `0.0.0.0`, nach außen nur `127.0.0.1:8099:8099`: Docker leitet Anschlüsse an die Netzadresse des Containers, nicht an sein 127.0.0.1.
Das ist vertretbar, weil im Compose-Projekt der Zeiterfassung nur dieser eine Container läuft und er sein Netz mit niemandem teilt. Es darf kein weiterer Container in dieses Netz (Kommentar in `compose.yaml`). Wer es genauer will, setzt `PFOERTNER_INTERN_TOKEN` (seit 10.12.2026): Dann nimmt jeder interne Anschluss nur Anfragen mit `Authorization: Bearer <Token>`, auch von Containern im selben Netz.

## Befehle

Im laufenden Container (`-it` nur, wenn ein Passwort abgefragt wird):

```
docker exec -it zeiterfassung python /anmeldedienst/anmeldedienst.py person-anlegen <benutzer> [--anzeige "<Name>"] <datenordner> [--passwort-beim-ersten-login] [--intern <anschluss>] [--admin]
docker exec -it zeiterfassung python /anmeldedienst/anmeldedienst.py passwort-setzen <id>
docker exec zeiterfassung python /anmeldedienst/anmeldedienst.py einmal-code <id>
docker exec -it zeiterfassung python /anmeldedienst/anmeldedienst.py person-loeschen <id>
docker exec zeiterfassung python /anmeldedienst/anmeldedienst.py liste
docker exec zeiterfassung python /anmeldedienst/anmeldedienst.py admin-setzen <id|benutzer>
```

- `person-anlegen` gibt die ID und den Anschluss aus; der Anschluss kann sich beim Start der Person ändern (siehe Aufbau), die Ausgabe veraltet dann. Mit `--passwort-beim-ersten-login` fragt es kein Passwort ab und läuft ohne Terminal.
- `einmal-code` gibt einem Konto ohne Passwort einen neuen Einmal-Code (gilt 72 Stunden, der alte gilt danach nicht mehr) und zeigt ihn nur auf der Konsole des Befehls. Beim Start meldet das Protokoll den Befehl (seit 10.12.2026, Rest a aus T5) auch für Konten, deren Frist (`einmal_bis`) schon abgelaufen ist.
- `liste` zeigt ID, Benutzername, Anzeigename, Datenordner und internen Anschluss.
- Ein Datenordner und ein Anschluss gehören nur einer Person. Neues Passwort gilt sofort und beendet die offenen Sitzungen dieser Person.
- Per Befehl Angelegte und Gelöschte wirken nach einem Neustart des Containers (auf der Seite Angelegte sofort). `person-loeschen` entfernt nur den Eintrag, nie die Daten.
  Läuft der Dienst einer so gelöschten Person noch, bekommt keine neue Person seinen Anschluss.
- `admin-setzen` ist der Notausgang, wenn kein nicht gesperrter Admin mehr übrig ist: Die Person wird Admin, ihre Sperre fällt weg (wirksam nach Neustart).
- `umziehen <neuer datenordner> [--probe]` (nur bei gestopptem Container, also mit `docker compose run --rm`, nicht `docker exec`): kopiert jeden Ordner außerhalb von `PFOERTNER_PERSONEN` nach `PFOERTNER_PERSONEN/<id>`,
  vergleicht jede Datei Byte für Byte und prüft jede Datenbank mit `integrity_check`, dann schreibt es die Liste mit den neuen Ordnern als `anmeldedienst.json` in den neuen Datenordner (dazu `sitzungen.json`).
  Interner Anschluss, Admin, Passwörter und Geräte bleiben. Alte Ordner und `pfoertner.json` bleiben unberührt liegen (Rückweg). Bei einem Fehler legt es nichts an (außer er kommt erst nach dem Schreiben der neuen Liste: dann meldet es „Umzug fertig“ mit dem Grund); ein zweiter Aufruf ändert nichts. `--probe` zeigt nur, was passieren würde.
  Vorher prüft es den freien Platz (Bytes aller Ordner plus 256 MB) und lehnt ab, wenn eine Datenbank einen `-journal`-Rest hat oder im Ziel eine `pfoertner.json` liegt.
  Ob der Container läuft, sieht der Befehl in `docker compose run` nicht: vorher `docker compose stop` und mit `docker compose ps` prüfen, dass er nicht mehr läuft.
- Dienst und Befehle ändern die Liste nie gleichzeitig: Wer schreibt, legt vorher `<Personenliste>.sperre` an, also `anmeldedienst.json.sperre` bzw. `pfoertner.json.sperre` (die anderen warten).
  Eine Sperre älter als 30 s gilt als Rest eines abgestürzten Prozesses und wird entfernt.

## Umgebung

| Variable | Vorgabe | Bedeutung |
|---|---|---|
| `PFOERTNER_DATEN` | `/data` | Ordner der Personenliste (`anmeldedienst.json`, Bestand `pfoertner.json`) und der Sitzungen (`sitzungen.json`) |
| `PFOERTNER_APP` | `/app/server.py` | Dienst je Person |
| `PFOERTNER_PERSONEN` | `/ablage/personen` | Datenordner neuer Personen |
| `PFOERTNER_PAPIERKORB` | `/ablage/papierkorb` | Daten gelöschter Personen. Im selben Mount wie `PFOERTNER_PERSONEN` (Vorschlag: ein Mount `/ablage`), dann ist Verschieben ein Umbenennen. Sonst wird erst nach `<eintrag>.teil` kopiert und dann umbenannt; `.teil` zeigt der Papierkorb nie. Scheitert das Verschieben, bleibt die Person samt Daten. |
| `PFOERTNER_PROFILE` | – | Profile (`*.json`) für jede neue Person |
| `PFOERTNER_PROXY` | – | Adresse des eigenen Proxys (siehe Sperre nach Fehlversuchen) |
| `PFOERTNER_SICHER` | – | `1`: Cookies immer mit Secure |
| `PFOERTNER_INTERN_HOST` | `127.0.0.1` | Adresse der internen Anschlüsse |
| `PFOERTNER_INTERN_TOKEN` | – | optional (seit 10.12.2026): Die internen Anschlüsse verlangen dann den Kopf `Authorization: Bearer <Token>`; ohne Wert wie bisher |
| `HOST`, `PORT`, `HO_HOSTS` | `0.0.0.0`, `8000`, – | wie bei der App. `HO_HOSTS` leer: nur IP-Adressen und `localhost`, andere Namen bekommen 421 „Unbekannte Adresse …“; beim Start steht dazu eine Zeile im Protokoll. |

Jede Variable `PFOERTNER_<Endung>` gilt auch als `ANMELDEDIENST_<Endung>`. Ist diese gesetzt und nicht leer, gewinnt sie; sind beide verschieden gesetzt,
nennt eine Zeile im Protokoll nur die Namen, nie die Werte.

Grenzen gegen Überlast: höchstens 64 gleichzeitige Verbindungen je Anschluss (weitere schließt der Anmeldedienst sofort); sind nur noch 16 oder weniger frei,
höchstens 8 je Gegenstelle (nicht für `PFOERTNER_PROXY`). Anfragezeile und Kopf zusammen höchstens 10 s, 60 s je Lese- oder Schreibschritt, ein ganzer Körper höchstens 30 s (über 64 KB 300 s),
höchstens 2 große Körper (über 64 KB) zugleich, sonst nach 30 s 503. Ein Körper über der Grenze (8 MB mit Sitzung oder gültigem Geräte-Schlüssel, sonst 64 KB)
bekommt 413; den ungelesenen Rest liest der Anmeldedienst danach höchstens 1 s lang und verwirft ihn, damit die Antwort ankommt. Im Vorschlag zusätzlich `mem_limit` und `pids_limit`.

## Einrichtung

1. Ordner `app` und `anmeldedienst` auf den Server kopieren, leere Ordner `anmeldedienst-daten` und `personen-ablage` (mit den Unterordnern `personen` und `papierkorb`) anlegen.
2. `compose.yaml` nach `compose-vorschlag.yaml` anlegen (echte Namen, Adressen und Pfade einsetzen). Vor dem ersten Start `.env` aus `.env.beispiel` mit `PUID` und `PGID` anlegen (Nummern: `id <benutzer>`) und die beiden beschreibbaren Ordner aus Schritt 1 (`anmeldedienst-daten` und `personen-ablage`, im Paket `data` und `ablage`) mit `sudo chown -R <uid>:<gid>` diesem Benutzer geben (Wiki Server-Docker). Netzangaben wie DNS und `PFOERTNER_PROXY` kannst du ebenso als Variablen in dieselbe `.env` legen und in der Compose mit `${NAME}` einsetzen; die `.env` gehört nie ins Git. Der Vorschlag begrenzt das Docker-Log auf drei Dateien zu je 10 MB (`logging`, gilt erst nach „Erstellen“ des Containers, also das Projekt neu erstellen) und gibt dem Dienst beim Stoppen 20 Sekunden (`stop_grace_period`). Dann den Container starten.
3. Sofort die erste Person auf der Anmeldeseite anlegen (sie wird Admin), solange der Proxy noch nicht auf den Anmeldedienst zeigt
   (dann erreicht die Seite nur das Gerät selbst).
4. Erst danach den Proxy für alle Namen und die Notfall-Wege auf den Anschluss des Anmeldedienstes zeigen lassen (im Vorschlag 127.0.0.1:8100).
   Der interne Anschluss bleibt auf 127.0.0.1:8099. Eine Person bekommt ihn nur, wenn ein Admin sie mit `person-anlegen <name> … --intern 8099` einträgt
   (siehe Befehle); wer sich über „Neu anlegen“ anlegt, hat keinen. Nicht gebraucht: die Zeile `127.0.0.1:8099:8099` löschen. `PFOERTNER_PROXY` auf die Adresse setzen, von der der Proxy den Anmeldedienst erreicht.
5. Geräte, die diesen Server als Server-Adresse für den Abgleich eintragen: in der App unter Synchronisieren in der Karte „Eigener Server als Speicherort“ Benutzername und
   Passwort eintragen. Das Gerät meldet sich damit einmal an und gleicht danach mit seinem Geräte-Schlüssel ab (siehe Geräte). Ohne Anmeldung
   bekommt `/api/ablage` 401 und die App zeigt „Der Server verlangt eine Anmeldung“.
6. Im Browser „Abmelden“ im Menü der App und „Neu anlegen“ ausprobieren.

## Grenzen

- Die Anmeldeseite zeigt allen, die sie erreichen, die Anzeigenamen (bei Personen ohne eigenen Anzeigenamen also den Benutzernamen bzw. die E-Mail-Adresse).
- Ohne `PFOERTNER_PROXY` sehen die Sperren je Adresse hinter dem Proxy nur dessen Adresse: dann teilen sich alle diese Grenzen (auch die 5 Anlagen und die Geräte-Anmeldung).
- Nach der Anmeldung geht es immer zu `/` (keine Rückkehr zur vorher aufgerufenen Seite, damit keine Umleitung auf fremde Seiten möglich ist).
- Ob der Dienst am Anschluss wirklich der eigene ist, prüft der Anmeldedienst an der Startzeile in der eigenen Ausgabe des Prozesses und am eingetragenen Anschluss (seit 18.11.2026). Die frühere Lücke in der ersten Sekunde nach einem Neustart („nicht ganz dicht“) ist behoben: Ein fremder Prozess auf dem Anschluss bekommt nichts weitergeleitet.
- Zwischen der Probe des Anschlusses und dem Binden durch den Dienst liegt ein kurzes Fenster, in dem ein anderer Prozess den Anschluss nehmen kann. Das ist unschädlich: Bis zur Startzeile geht nichts durch (Anfragen bekommen 502), und die Person bekommt danach einen neuen Anschluss. Ganz ohne Fenster ginge es nur, wenn der Anmeldedienst den gebundenen Anschluss an `app/server.py` übergäbe.
- Interne Anschlüsse (z. B. Home Assistant) sind fest und werden nicht neu gewählt.
