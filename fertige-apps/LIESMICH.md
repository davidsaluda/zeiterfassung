# Fertige Apps der Zeiterfassung

Stand: Version 20261203.0703, bereitgestellt am 03.12.2026. Gebaut aus dem Quellcode in diesem Projekt.

| Ordner | Für | Datei | Größe | SHA-256 | Anleitung |
|--------|-----|-------|-------|---------|-----------|
| [`windows`](windows/README.md) | Windows 10 und 11 (64 Bit) | `Zeiterfassung-Windows.zip` (entpacken, dann `Zeiterfassung/Zeiterfassung.exe`) | 12.6 MB | `2f11bd1a077c3f658e4dcaf6807fbc7e75c1d0108f25c201e992ccee1dcd54fc` | [README](windows/README.md), [Wiki](https://github.com/davidsaluda/zeiterfassung-app/wiki/Windows#installieren) |
| [`android`](android/README.md) | Android 7 und neuer (64 Bit) | `Zeiterfassung-Android.apk` | 15.4 MB | `3993bb764e06173cc0d725862e42bde574dc128e0eff55541c6c4feabd843396` | [README](android/README.md), [Wiki](https://github.com/davidsaluda/zeiterfassung-app/wiki/Android#installieren) |
| [`iphone`](iphone/README.md) | iPhone und iPad | keine Datei: Web-App im Browser | – | – | [README](iphone/README.md), [Wiki](https://github.com/davidsaluda/zeiterfassung-app/wiki/iPhone-iPad-Browser#installieren) |
| [`nas`](nas/README.md) | Server (Docker), z. B. auf einer NAS | `Zeiterfassung-Server-Docker.zip` | 1.0 MB | `d46955b00874a0358b725e847cdd9d6e6baace74f3acbbb8a5cba4fe8b2ded2a` | [README](nas/README.md), [Wiki](https://github.com/davidsaluda/zeiterfassung-app/wiki/Server-Docker#installieren) |
Die Anleitungen (Installieren, erste Schritte, Sichern, Synchronisieren) stehen im Wiki: https://github.com/davidsaluda/zeiterfassung-app/wiki/Home

Die APK ist signiert. Fingerabdruck des Zertifikats (SHA-256), zum Vergleichen mit `apksigner verify --print-certs`:
`ec:c6:f8:47:c9:de:0e:68:18:e4:c8:96:d9:c7:7b:6e:80:a0:45:cf:f7:b4:40:67:4d:fe:12:2f:84:7e:da:43`

## Hinweise
- Die Apps öffnen keine Verbindung ins Internet. Die Daten bleiben auf dem Gerät. Ausnahmen: die Synchronisierung mit dem eigenen Server, wenn dessen Adresse eingetragen ist, die Synchronisierung über ein eigenes GitHub-Repo, wenn es eingetragen ist (nur verschlüsselte Dateien), und auf Android die Geräte-Sicherung des Google-Kontos (abschaltbar in den Einstellungen des Handys).
- Die Fassung Server (Docker), z. B. für eine NAS, ist `nas/Zeiterfassung-Server-Docker.zip`, Prüfsumme auch in `nas/Zeiterfassung-Server-Docker.zip.sha256`.
- Nutzung: nur privat, kein Weitergeben oder gewerblicher Einsatz ohne Zustimmung des Urhebers (siehe Hauptordner).
