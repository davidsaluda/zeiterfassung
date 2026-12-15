# Fertige Apps der Zeiterfassung

Stand: Version 20261215.1746, bereitgestellt am 15.12.2026. Gebaut aus dem Quellcode in diesem Projekt.

| Ordner | Für | Datei | Größe | SHA-256 | Anleitung |
|--------|-----|-------|-------|---------|-----------|
| [`windows`](windows/README.md) | Windows 10 und 11 (64 Bit) | `Zeiterfassung-Windows.zip` (entpacken, dann `Zeiterfassung/Zeiterfassung.exe`) | 12.9 MB | `b9f4fc0abb57cde9ee8bf5a2d47a7a225a3adceff600901a67063198a0f11ab2` | [README](windows/README.md), [Wiki](https://github.com/davidsaluda/zeiterfassung-app/wiki/Windows#installieren) |
| [`android`](android/README.md) | Android 7 und neuer (64 Bit) | `Zeiterfassung-Android.apk` | 15.7 MB | `d4146fa377fa1c5608c757bb8dd7cf076d1c3ef7106cac156f2f15491ee42b12` | [README](android/README.md), [Wiki](https://github.com/davidsaluda/zeiterfassung-app/wiki/Android#installieren) |
| [`iphone`](iphone/README.md) | iPhone und iPad | keine Datei: Web-App im Browser | – | – | [README](iphone/README.md), [Wiki](https://github.com/davidsaluda/zeiterfassung-app/wiki/iPhone-iPad-Browser#installieren) |
| [`nas`](nas/README.md) | Server (Docker), z. B. auf einer NAS | `Zeiterfassung-Server-Docker.zip` | 1.3 MB | `be16729f6ca6179b27950ccaff32b52ceb7f14c1bc4b01266e557e2b9f4c49f3` | [README](nas/README.md), [Wiki](https://github.com/davidsaluda/zeiterfassung-app/wiki/Server-Docker#installieren) |
Die Anleitungen (Installieren, erste Schritte, Sichern, Synchronisieren) stehen im Wiki: https://github.com/davidsaluda/zeiterfassung-app/wiki/Home

Die APK ist signiert. Fingerabdruck des Zertifikats (SHA-256), zum Vergleichen mit `apksigner verify --print-certs`:
`ec:c6:f8:47:c9:de:0e:68:18:e4:c8:96:d9:c7:7b:6e:80:a0:45:cf:f7:b4:40:67:4d:fe:12:2f:84:7e:da:43`

## Hinweise
- Die Apps öffnen keine Verbindung ins Internet. Die Daten bleiben auf dem Gerät. Ausnahmen: das Synchronisieren mit dem eigenen Server, wenn dessen Adresse eingetragen ist, das Synchronisieren über ein eigenes GitHub-Repo, wenn es eingetragen ist (nur verschlüsselte Dateien), auf Android die Geräte-Sicherung des Google-Kontos (abschaltbar in den Einstellungen des Handys) und in Windows- und Android-App alle 30 Tage die Frage nach der Nummer der neuesten Version bei api.github.com (ohne Daten von dir, abschaltbar unter Einstellungen → Über die App → Neue Version).
- Die Fassung Server (Docker), z. B. für eine NAS, ist `nas/Zeiterfassung-Server-Docker.zip`, Prüfsumme auch in `nas/Zeiterfassung-Server-Docker.zip.sha256`.
- Lizenz: PolyForm Noncommercial 1.0.0 (siehe `LICENSE` im Hauptordner). Nutzen, Ändern und Weitergeben sind nur für nicht-gewerbliche Zwecke erlaubt. Wer die App oder Teile davon weitergibt, muss den Lizenztext (`LICENSE`, unverändert) oder seine Adresse https://polyformproject.org/licenses/noncommercial/1.0.0 sowie die Zeile „Required Notice: Copyright (c) 2026 David Saluda“ mitgeben.
