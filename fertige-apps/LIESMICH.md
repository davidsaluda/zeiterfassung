# Fertige Apps der Zeiterfassung

Stand: Version 20261206.1600, bereitgestellt am 06.12.2026. Gebaut aus dem Quellcode in diesem Projekt.

| Ordner | Für | Datei | Größe | SHA-256 | Anleitung |
|--------|-----|-------|-------|---------|-----------|
| [`windows`](windows/README.md) | Windows 10 und 11 (64 Bit) | `Zeiterfassung-Windows.zip` (entpacken, dann `Zeiterfassung/Zeiterfassung.exe`) | 12.7 MB | `07a224b44a71589e17638c6081fde8c9b10178930fdc031594cbf9c3351eadc0` | [README](windows/README.md), [Wiki](https://github.com/davidsaluda/zeiterfassung-app/wiki/Windows#installieren) |
| [`android`](android/README.md) | Android 7 und neuer (64 Bit) | `Zeiterfassung-Android.apk` | 15.4 MB | `093332266dd2d1b9dea9a684da5eeb78694e8852a38b10429c57c773cf083d42` | [README](android/README.md), [Wiki](https://github.com/davidsaluda/zeiterfassung-app/wiki/Android#installieren) |
| [`iphone`](iphone/README.md) | iPhone und iPad | keine Datei: Web-App im Browser | – | – | [README](iphone/README.md), [Wiki](https://github.com/davidsaluda/zeiterfassung-app/wiki/iPhone-iPad-Browser#installieren) |
| [`nas`](nas/README.md) | Server (Docker), z. B. auf einer NAS | `Zeiterfassung-Server-Docker.zip` | 1.1 MB | `73285faca0edeb00aacbafb3213d1fc8c065cdf8f713a68833ff454061199ba1` | [README](nas/README.md), [Wiki](https://github.com/davidsaluda/zeiterfassung-app/wiki/Server-Docker#installieren) |
Die Anleitungen (Installieren, erste Schritte, Sichern, Synchronisieren) stehen im Wiki: https://github.com/davidsaluda/zeiterfassung-app/wiki/Home

Die APK ist signiert. Fingerabdruck des Zertifikats (SHA-256), zum Vergleichen mit `apksigner verify --print-certs`:
`ec:c6:f8:47:c9:de:0e:68:18:e4:c8:96:d9:c7:7b:6e:80:a0:45:cf:f7:b4:40:67:4d:fe:12:2f:84:7e:da:43`

## Hinweise
- Die Apps öffnen keine Verbindung ins Internet. Die Daten bleiben auf dem Gerät. Ausnahmen: die Synchronisierung mit dem eigenen Server, wenn dessen Adresse eingetragen ist, die Synchronisierung über ein eigenes GitHub-Repo, wenn es eingetragen ist (nur verschlüsselte Dateien), auf Android die Geräte-Sicherung des Google-Kontos (abschaltbar in den Einstellungen des Handys) und in Windows- und Android-App alle 30 Tage die Frage nach der Nummer der neuesten Version bei api.github.com (ohne Daten von dir, abschaltbar unter Einstellungen → Geräte und Anmeldung → Neue Version).
- Die Fassung Server (Docker), z. B. für eine NAS, ist `nas/Zeiterfassung-Server-Docker.zip`, Prüfsumme auch in `nas/Zeiterfassung-Server-Docker.zip.sha256`.
- Lizenz: PolyForm Noncommercial 1.0.0 (siehe `LICENSE` im Hauptordner). Nutzen, Ändern und Weitergeben sind nur für nicht-gewerbliche Zwecke erlaubt. Wer die App oder Teile davon weitergibt, muss den Lizenztext (`LICENSE`, unverändert) oder seine Adresse https://polyformproject.org/licenses/noncommercial/1.0.0 sowie die Zeile „Required Notice: Copyright (c) 2026 David Saluda“ mitgeben.
