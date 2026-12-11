# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Routen der Ablage für andere Geräte (aus server.py geschnitten, Runde 1.4): /api/ablage, /api/ablage/koppeln und
/api/ablage/<Sync-Datei>, nur auf dem Server oder dem Anschluss der Freigabe (8793).
Mixin der Klasse server.Handler: Der Einstieg gibt ein dict (wird JSON), None (Antwort schon gesendet) oder NICHT_ZUSTAENDIG zurück.
Importiert nie server (beim Start als Skript entstünde eine zweite Kopie mit eigenem Fehler). Hängt eine neue Route von der Uhr oder
von Dateien ab, gehört ihr Pfad in server.NICHT_MERKEN."""
import os
import threading
import time

from daten import konfig
from daten import sync
from daten import sicherung
from routen.eingabe import ANMELDEDIENST, Fehler, NICHT_ZUSTAENDIG, base64_lesen, plattform
from routen.kopplung import KOPPEL_ABRUFE, _KOPPEL_SCHLOSS, _koppel_merken, _kopplung, partner_angekommen, partner_merken, versuch_zaehlen
from routen.ziele import ABLAGE_GERAETE, _ablage_liste, eigene_ablage, erstes_ablegen_merken, lesen_pruefen, platz_pruefen, schreiben_pruefen, zufall_neu


class AblageRouten:
    """Routen für Ablage der verschlüsselten Sync-Dateien für andere Geräte; Teil der Klasse Handler (Mixin)."""

    def _routen_ablage(self, m, p, db, demo_an):
        """Bedient Methode „m“ und Pfad „p“, wenn er zu diesem Bereich gehört; sonst NICHT_ZUSTAENDIG."""
        if p == "/api/ablage" or p.startswith("/api/ablage/"):
            if self.daten_ordner and sync.aus(self.daten_ordner):   # auch nicht als Speicherort für andere Geräte
                raise Fehler(sync.ABGESCHALTET, 403)
            return self._ablage(m, p)
        return NICHT_ZUSTAENDIG

    def _ablage(self, m: str, p: str):
        """Nur auf dem Server: die Ablage für die verschlüsselten Sync-Dateien aller Geräte (wie sonst der Cloud-Ordner). Der Server kann sie ohne das
        Passwort nicht lesen. Angenommen wird nur, was wie eine Sync-Datei heißt und beginnt und den Schreib-Nachweis besteht (schreiben_pruefen):
        Wer das Heimnetz erreicht, kann ohne das Passwort nichts ablegen oder ersetzen. Seit 10.12.2026 (S2) gibt sie eine Datei nur mit Lese-Nachweis
        heraus (lesen_pruefen), die Liste nennt dafür eine frische Zufallszahl statt der Probe."""
        if not (plattform() == "server" or self.nur_ablage) or not self.daten_ordner:
            raise Fehler("Nicht gefunden", 404)
        if p == "/api/ablage/koppeln":                          # Kopplung per Code (koppeln_starten): nur auf dem freigegebenen Anschluss, nur solange der Code gilt
            with _KOPPEL_SCHLOSS:                                # Prüfen und Zählen gehören zusammen: Gleichzeitige Versuche zählen einzeln
                if _kopplung and time.monotonic() > _kopplung["bis"]:
                    _kopplung.clear()
                if not self.nur_ablage or not _kopplung or m not in ("GET", "PUT"):
                    raise Fehler("Nicht gefunden", 404)
                # PUT zählt je Absender; GET zählt für alle zusammen (KOPPEL_ABRUFE): Wer das Paket dreimal holt, verbraucht den Code, dann hilft ein neuer
                if m == "PUT" and not versuch_zaehlen(self.client_address[0]):
                    raise Fehler("Nicht gefunden", 404)
                if m == "GET":                                   # das Paket nur wenige Male: Jede Kopie ließe sich offline raten
                    if _kopplung.get("abrufe", 0) >= KOPPEL_ABRUFE:
                        raise Fehler("Nicht gefunden", 404)
                    _kopplung["abrufe"] = _kopplung.get("abrufe", 0) + 1
                paket, schluessel = _kopplung["paket"], _kopplung["schluessel"]
            if m == "GET":
                self._senden(200, paket, "application/octet-stream")
                return None
            try:
                kopf, inhalt = sicherung.auspacken(base64_lesen(self._body().get("daten"), "daten"), schluessel=schluessel)
                if kopf["art"] != "kopplung" or kopf.get("geraet") == sicherung.geraet_lesen(self.daten_ordner)["geraet"]:
                    raise ValueError                             # das eigene Paket aus dem GET zurück: koppelt nichts und beendet die Kopplung nicht
            except (ValueError, Fehler):                         # falscher Code, kaputtes Paket oder Base64 (auch SicherungFehler)
                raise Fehler("Der Code stimmt nicht")
            _koppel_merken(self.daten_ordner, inhalt, uebernehmen=False)
            with _KOPPEL_SCHLOSS:
                _kopplung.clear()                                # ein Code koppelt genau ein Gerät
                partner_merken(kopf.get("geraet"))
            return {"ok": True}
        ziel = eigene_ablage(self.daten_ordner) if self.nur_ablage else self._ziel()
        try:
            namen = sorted(ziel.sync_namen())
            if m == "GET" and p == "/api/ablage":
                ankuendigung = sicherung.nachweis_ankuendigung(sicherung.geraet_lesen(self.daten_ordner))
                return {"dateien": _ablage_liste(ziel, namen), **({"nachweis": {**ankuendigung, "zufall": zufall_neu()}} if ankuendigung else {})}
            name = p[len("/api/ablage/"):]
            if not sicherung.SYNC_NAME.fullmatch(name):
                raise Fehler("Nicht gefunden", 404)
            if m == "GET":
                abfrage = dict(t.partition("=")[::2] for t in self.path.partition("?")[2].split("&"))   # Zufall und Nachweis sind Hex, nichts zu entschlüsseln
                lesen_pruefen(self.daten_ordner, name, *(abfrage.get(k, "") for k in ("zufall", "nachweis")),   # vor 404: Fremde erfahren nicht, welche Geräte es gibt
                              self._absender())
                if name not in namen:
                    raise Fehler("Nicht gefunden", 404)
                try:
                    roh = ziel.lesen(name)
                except sicherung.SicherungFehler:                # eben verschwunden (Gerät meldet sich ab): wie nie dagewesen
                    raise Fehler("Nicht gefunden", 404)
                self._senden(200, roh, "application/octet-stream")
                return None
            if m not in ("PUT", "DELETE"):
                raise Fehler("Nicht gefunden", 404)
            if name == sicherung.sync_name(sicherung.geraet_lesen(self.daten_ordner)["geraet"]):
                raise Fehler("Das ist die Sync-Datei des Servers selbst. Sie lässt sich nicht von außen ersetzen.")
            if m == "DELETE":
                return self._ablage_loeschen(ziel, name, namen)
            b = self._body()
            roh = base64_lesen(b.get("daten"), "daten")
            try:
                sicherung.kopf_lesen(roh)
            except konfig.Meldung as e:                          # nur bewusste Meldungen; ein anderer ValueError bleibt intern (Server: „Ungültige Eingabe“)
                raise Fehler(str(e))
            erster = schreiben_pruefen(self.daten_ordner, ziel, name, roh, b.get("nachweis"), self._absender())
            if name not in namen and len(namen) >= ABLAGE_GERAETE:   # erst nach dem Nachweis: Fremde erfahren nichts über die Belegung (wie platz_pruefen)
                raise Fehler(f"Der Speicherort nimmt höchstens {ABLAGE_GERAETE} Geräte an")
            platz_pruefen(ziel, name, roh, namen)
            ziel.ablegen(name, roh)
            if erster:
                erstes_ablegen_merken(self.daten_ordner, erster)
            if self.nur_ablage and partner_angekommen(name):     # eben gekoppelt: die Daten des neuen Geräts gleich holen, ohne auf Knopf oder Automatik zu warten
                threading.Thread(target=self._ablage_synchronisieren, args=(self.daten_ordner,), daemon=True).start()   # eigener Faden: das neue Gerät hält gerade _SCHLOSS
            return {"ok": True}
        except OSError:
            raise Fehler(sicherung.ZIEL_WEG, 503)

    def _absender(self) -> str:
        """Adresse des Absenders für den Zähler falscher Nachweise (Lesen und Schreiben), leer, wo nicht gezählt wird (_lese_zaehlen)."""
        return self.client_address[0] if self._lese_zaehlen() else ""

    def _lese_zaehlen(self) -> bool:
        """Zählen falsche Lese- und Schreib-Nachweise je Adresse des Absenders (ziele.LESE_VERSUCHE)? Auf 8793 und am Server ohne Anmeldedienst ja. Hinter dem
        Anmeldedienst nein: Dort kämen alle vom Proxy, ein Fremder sperrte alle aus; die Anmeldung bremst dort. Ein Server ohne Anmeldedienst hinter
        einem anderen Proxy teilt sich deshalb einen Zähler (README, Lese-Nachweis)."""
        return self.nur_ablage or (plattform() == "server" and os.environ.get(ANMELDEDIENST) != "1")

    def _ablage_loeschen(self, ziel, name: str, namen: list) -> dict:
        """DELETE /api/ablage/<Datei> (seit 22.11.2026): ein Gerät nimmt ein anderes aus dem Synchronisieren. Nur mit Schreib-Nachweis über die Datei,
        die dort liegt, und einen leeren Inhalt (sicherung.LOESCH_INHALT); ohne Passwort auf dem Host löscht die Ablage nichts (wie beim Ablegen). Fehler 404 ohne Datei, 403 ohne gültigen Nachweis."""
        if name not in namen:
            raise Fehler("Nicht gefunden", 404)
        schreiben_pruefen(self.daten_ordner, ziel, name, sicherung.LOESCH_INHALT, self._body().get("nachweis"), self._absender())
        ziel.loeschen(name)
        return {"ok": True}
