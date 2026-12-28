# Fertige Apps der Zeiterfassung

Stand: Version 1.1 20261228.0540, bereitgestellt am 28.12.2026. Gebaut aus dem Quellcode in diesem Projekt.

| Ordner | Für | Datei | Größe | SHA-256 | Anleitung |
|--------|-----|-------|-------|---------|-----------|
| [`windows`](windows/README.md) | Windows 10 und 11 (64 Bit) | `Zeiterfassung-Windows.zip` (entpacken, dann `Zeiterfassung/Zeiterfassung.exe`) | 13.0 MB | `c9cce98194aee99910e8e9c0361c7679350c1b7cc7596b2f10fdc79e5ec37b93` | [README](windows/README.md), [Wiki](https://github.com/davidsaluda/zeiterfassung-app/wiki/Windows#installieren) |
| [`android`](android/README.md) | Android 7 und neuer (64 Bit) | `Zeiterfassung-Android.apk` | 15.8 MB | `9220eaf913c64494c62828c74a15515aaf4557a259e181451ea2be8b43b1ed40` | [README](android/README.md), [Wiki](https://github.com/davidsaluda/zeiterfassung-app/wiki/Android#installieren) |
| [`iphone`](iphone/README.md) | iPhone und iPad | keine Datei: Web-App im Browser | – | – | [README](iphone/README.md), [Wiki](https://github.com/davidsaluda/zeiterfassung-app/wiki/iPhone-iPad-Browser#installieren) |
| [`nas`](nas/README.md) | Server (Docker), z. B. auf einer NAS | `Zeiterfassung-Server-Docker.zip` | 1.4 MB | `a4410efaef47f96567633aea5bda45d48f908d5c41cf594d8f48d44049ee10c7` | [README](nas/README.md), [Wiki](https://github.com/davidsaluda/zeiterfassung-app/wiki/Server-Docker#installieren) |
Die Anleitungen (Installieren, erste Schritte, Sichern, Synchronisieren) stehen im Wiki: https://github.com/davidsaluda/zeiterfassung-app/wiki/Home

Die APK ist signiert. Fingerabdruck des Zertifikats (SHA-256), zum Vergleichen mit `apksigner verify --print-certs`:
`ec:c6:f8:47:c9:de:0e:68:18:e4:c8:96:d9:c7:7b:6e:80:a0:45:cf:f7:b4:40:67:4d:fe:12:2f:84:7e:da:43`

## Hinweise
- Die Apps öffnen keine Verbindung ins Internet. Die Daten bleiben auf dem Gerät. Ausnahmen: das Synchronisieren mit dem eigenen Server, wenn dessen Adresse eingetragen ist, das Synchronisieren über ein eigenes GitHub-Repo, wenn es eingetragen ist (nur verschlüsselte Dateien), auf Android die Geräte-Sicherung des Google-Kontos (abschaltbar in den Einstellungen des Handys) und in Windows- und Android-App das Update: alle 30 Tage (mit „Updates automatisch installieren“ täglich) die Frage nach der Nummer der neuesten Version bei api.github.com, ohne Daten von dir; ist eine neuere da, lädt die App ihre Datei von github.com, prüft die Signatur und installiert sie (beides abschaltbar unter Einstellungen → Über die App → Neue Version).
- Die Fassung Server (Docker), z. B. für eine NAS, ist `nas/Zeiterfassung-Server-Docker.zip`, Prüfsumme auch in `nas/Zeiterfassung-Server-Docker.zip.sha256`.
- Lizenz: PolyForm Noncommercial 1.0.0 (siehe `LICENSE` im Hauptordner). Nutzen, Ändern und Weitergeben sind nur für nicht-gewerbliche Zwecke erlaubt. Wer die App oder Teile davon weitergibt, muss den Lizenztext (`LICENSE`, unverändert) oder seine Adresse https://polyformproject.org/licenses/noncommercial/1.0.0 sowie die Zeile „Required Notice: Copyright (c) 2026 David Saluda“ mitgeben.
