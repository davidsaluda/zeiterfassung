# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Durchgang 8 (27.12.2026) zur Android-Fassung, Thema Dauerbetrieb: Die Tagessicherung im Datenordner.

Am Handy lebt der Prozess der App oft mehrere Tage (Android hält ihn zwischengespeichert). Die Tagessicherung lief dort nur beim Start des Dienstes;
die Nachtschleife gibt es nur im Server. Wer die App Montag öffnet und bis Freitag benutzt, bekam so nach Montag keine Sicherung im Datenordner mehr.
Nur Wegwerf-Ordner und erfundene Tage, nie die echte Datenbank."""
import contextlib
import io
import os
import threading
import time
import unittest
from datetime import date, datetime, timedelta
from unittest import mock

from tests.test_betrieb_protokoll import KEIN_SYNC, Durchgaenge, MitDatenbank, server, sync

TAG = date(2026, 12, 27)


class Uhr(datetime):
    """datetime mit einstellbarem „jetzt“ (nur now), damit zwei Durchgänge der Automatik auf zwei Tagen laufen."""
    stand = datetime(2026, 12, 27, 23, 59)

    @classmethod
    def now(cls, tz=None):
        """Der eingestellte Zeitpunkt."""
        return cls.stand


class TagessicherungImDauerbetrieb(MitDatenbank):
    """_lokale_automatik holt die Tagessicherung am neuen Tag nach, wenn der Prozess über Mitternacht lebt (Android)."""

    def laufen(self, plattform: str, tage: int, ergebnisse=None, nur_ein_tagwechsel: bool = False) -> mock.Mock:
        """Lässt die Automatik `tage` Durchgänge laufen, jeder einen Tag später (nur der erste mit nur_ein_tagwechsel).
        ergebnisse: Rückgaben der Reihe nach für server.tagessicherung. -> Mock von server.tagessicherung."""
        Uhr.stand = datetime(2026, 12, 27, 23, 59)

        def naechster_tag(*_a, **_k):
            """Nach dem Sync-Schritt eines Durchgangs ist es einen Tag später."""
            if Uhr.stand.date() == TAG or not nur_ein_tagwechsel:
                Uhr.stand += timedelta(days=1)
            return KEIN_SYNC

        with contextlib.ExitStack() as stapel:
            stapel.enter_context(mock.patch.dict(os.environ, HO_PLATTFORM=plattform, HO_OHNE_UPDATE="1"))
            stapel.enter_context(mock.patch.object(server, "datetime", Uhr))
            stapel.enter_context(mock.patch.object(sync, "automatik_schritt", side_effect=naechster_tag))
            stapel.enter_context(mock.patch.object(sync, "abmelden_nach"))
            stapel.enter_context(contextlib.redirect_stdout(io.StringIO()))
            sicherung = stapel.enter_context(mock.patch.object(server, "tagessicherung", side_effect=ergebnisse))
            server._lokale_automatik(self.db, self.daten, Durchgaenge(tage), 0, ziel_holen=lambda: None)
        return sicherung

    def test_android_sichert_am_neuen_tag(self):
        """Start 23:59, erster Durchgang nach Mitternacht: der neue Tag bekommt seine Sicherung (nicht erst am Folgetag)."""
        sicherung = self.laufen("android", 2)
        self.assertEqual(sicherung.call_count, 2)

    def test_windows_sichert_am_neuen_tag(self):
        """Auch die Windows-App bleibt oft über Nacht offen (Ruhezustand) und bekommt am neuen Tag ihre Sicherung."""
        self.assertEqual(self.laufen("desktop", 2).call_count, 2)

    def test_start_und_automatik_zugleich_sichern_einmal(self):
        """Fragen der Start und die Automatik im selben Augenblick, wird nur einmal kopiert, und jeder Aufruf gelingt."""
        kopien, echt = [], self.db.sicherung

        def langsam(ordner):
            """Zählt die Kopie und hält sie kurz auf, damit der zweite Faden mittendrin käme."""
            kopien.append(ordner)
            time.sleep(0.2)
            return echt(ordner)

        with mock.patch.object(self.db, "sicherung", side_effect=langsam), mock.patch.object(self.db, "hat_tage", return_value=True), \
                mock.patch.object(server, "_probe_starten"), contextlib.redirect_stdout(io.StringIO()):
            faeden = [threading.Thread(target=server.tagessicherung, args=(self.db, self.daten)) for _ in range(2)]
            for f in faeden:
                f.start()
            for f in faeden:
                f.join()
        self.assertEqual(len(kopien), 1)

    def test_android_prueft_den_tag_des_starts_ohne_doppelte_sicherung(self):
        """Der erste Durchgang fragt nach (tagessicherung legt nur an, was fehlt): so geht auch eine gescheiterte Start-Sicherung nicht verloren."""
        self.assertEqual(self.laufen("android", 1).call_count, 1)

    def test_gescheiterte_tagessicherung_wird_im_naechsten_durchgang_wiederholt(self):
        """Scheitert sie (Rückgabe None), wartet die Automatik nicht bis zum Folgetag; gelingt sie, ist Ruhe."""
        sicherung = self.laufen("android", 4, ergebnisse=[None, mock.Mock(), mock.Mock()], nur_ein_tagwechsel=True)
        self.assertEqual(sicherung.call_count, 2)

    def test_server_hat_seine_eigene_nachtschleife(self):
        """Im Server (Docker) sichert _sicherung_schleife um 03:10; die Automatik fasst es nicht an."""
        self.assertEqual(self.laufen("server", 2).call_count, 0)


if __name__ == "__main__":
    unittest.main()
