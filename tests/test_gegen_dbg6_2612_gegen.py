# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zu Durchgang 6 der Fehlersuche Web-Oberfläche vom 26.12.2026, unabhängig vom Bauteam geschrieben (nur Tests).

Blickwinkel: (3) Formular „Arbeitszeit und Regeln“ über Mitternacht offen, (4) Adressen von Hand (ungültiges Datum, 1970, 2200, unbekannte Seite,
Sonderzeichen), (5) Rückgängig nach jeder Art Änderung einmal und nach einer weiteren Änderung. Treiber und Hilfen aus test_gegen_dbg_2512_web
(Chrome über das DevTools-Protokoll, Wegwerf-Dienst mit erfundenen Tagen, Uhr der Seite verstellt wie in test_gegen_dbg3_2612_web).
Jede Browser-Probe prüft zuerst ihren Aufbau (Fehler „Aufbau: …“): Rot heißt sonst fehlendes Verhalten.

Entscheidung: Die Behebung fragt vor dem Speichern „Neuer Tag seit dem Öffnen“ (test_gegen_dbg6_2612_web), statt unberührte Felder nachzuziehen;
die Annahme „unberührtes Feld zieht nach“ des ersten Entwurfs entfällt, die Eingabe der Person muss weiter stehen bleiben (test_getippter_wert_bleibt)."""
import os
import sys
import unittest
from datetime import datetime

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from test_gegen_dbg_2512_web import MIT_BROWSER, RECHNER, MitSeite  # noqa: E402,F401
from test_gegen_dbg3_2612_web import UHR_VORSTELLEN  # noqa: E402
from test_kern_routen import MitDienst  # noqa: E402

URLAUB_ALT = 30                                   # Urlaubstage ab Werk
URLAUB_NEU = 25                                   # die „neue Regel“, die nach Mitternacht gilt
GLEITTAGE_GETIPPT = "7"                           # Eingabe der Person im offenen Formular
FRUEHESTE_STUNDE = 7                              # vor dieser Uhrzeit lässt sich „Beginn 06:30“ nicht buchen (Beginn läge in der Zukunft)
AB_FRAGMENT_FEHLER = ("undefined", "NaN", "[object", "null")   # dürfen nie im sichtbaren Text stehen


@MIT_BROWSER
class FormularUeberMitternacht(MitSeite):
    """Das Formular der Regeln steht offen, die Uhr rückt über Mitternacht, am neuen Tag gilt serverseitig eine andere Regel (Antwort von GET /konfig verändert)."""

    SKRIPT = f"""{UHR_VORSTELLEN}
      const echt = window.fetch;
      window.fetch = async (u, o = {{}}) => {{
        const r = await echt(u, o);
        if (window.__neuerTag && (o.method || "GET") === "GET" && String(u).includes("/konfig") && !String(u).includes("vorschau")) {{
          const d = await r.clone().json(); if (d.werte) d.werte.urlaub_tage = {URLAUB_NEU};
          return new Response(JSON.stringify(d), {{status: 200, headers: {{"Content-Type": "application/json"}}}});
        }}
        return r;
      }};
      __stelle(2026, 12, 31, 23, 59, 50); await __pause(1200);
      await __bis(() => document.querySelector("#r-ut"), "Formular der Regeln fehlt"); await __ruhig();
      if (+document.querySelector("#r-ut").value !== {URLAUB_ALT}) throw new Error("Aufbau: Urlaubstage nicht " + {URLAUB_ALT});
      __tippen("#r-gt", "{GLEITTAGE_GETIPPT}");
      window.__neuerTag = true; __stelle(2027, 1, 1, 0, 0, 5); await __pause(2500); await __ruhig();
      return {{urlaub: +document.querySelector("#r-ut").value, gleittage: document.querySelector("#r-gt").value}};"""

    def lauf(self):
        """Führt die Probe aus und liefert Urlaubstage und Gleittage des Formulars nach Mitternacht."""
        return self.probe(self.SKRIPT, seite="#/einstellungen/arbeitszeit", breite=1280)

    def test_getippter_wert_bleibt(self):
        """Was die Person getippt hat, bleibt über Mitternacht stehen."""
        self.assertEqual(self.lauf()["gleittage"], GLEITTAGE_GETIPPT)


@MIT_BROWSER
class AdressenVonHand(MitSeite):
    """Adressen aus Lesezeichen und von Hand führen zu einer verständlichen Seite: kein JavaScript-Fehler, kein leerer Inhalt, kein „undefined“ im Text."""

    ADRESSEN = ["#/tag/2026-13-45", "#/tag/1970-01-01", "#/tag/2200-12-31", "#/tag/1969-12-31", "#/tag/2201-01-01", "#/tag/abc",
                "#/monat/1970/1", "#/monat/2200/12", "#/monat/2026/13", "#/monat/2026/0", "#/jahr/1970", "#/jahr/2200", "#/jahr/99999",
                "#/gibtesnicht", "#/gibtesnicht/x/y", "#/suche/%3Cimg%20src%3Dx%20onerror%3Dalert(1)%3E", "#/suche/%00%0A%25", "#/suche/" + "a" * 3000,
                "#/urlaub/1970", "#/urlaub/2200/planung", "#/krank/%E0%A4%A", "#/woche/2026-02-30", "#//", "#/tag/"]

    def test_keine_fehlerseite(self):
        """Jede Adresse: kein Skriptfehler, Inhalt nicht leer, keine Platzhalterwörter im sichtbaren Text."""
        r = self.probe(f"""const funde = [], adressen = {self.ADRESSEN!r};
          window.addEventListener("error", e => funde.push("Fehler: " + e.message));
          window.addEventListener("unhandledrejection", e => funde.push("Zusage: " + (e.reason && e.reason.message || e.reason)));
          for (const a of adressen) {{
            location.hash = a; await __pause(700); await __ruhig();
            const t = document.querySelector("#inhalt")?.innerText || "";
            if (!t.trim()) funde.push("leer: " + a.slice(0, 40));
            for (const w of {list(AB_FRAGMENT_FEHLER)!r}) if (new RegExp("\\\\b" + w.replace("[", "\\\\[") + "\\\\b").test(t)) funde.push(w + ": " + a.slice(0, 40));
          }}
          return funde;""", breite=375)
        self.assertEqual(r, [], r)


def _stand(test) -> dict:
    """Alle Tage und die Stempeluhr als Vergleichswert (Rückgängig muss genau diesen Stand wiederherstellen)."""
    return {"tage": {k: repr(v) for k, v in test.tage().items()}, "uhr": test.db.stempel_lesen()}


class RueckgaengigGenau(MitDienst):
    """Rückgängig nach jeder Art Änderung: Stand genau wie davor; nach einer weiteren Änderung ist die alte Kennung abgelaufen (410) und ändert nichts."""

    def aktion(self, methode, pfad, daten=None):
        """Führt die Aktion aus, verlangt 200 und eine Kennung für Rückgängig; Rückgabe: Kennung."""
        r = self.gut(methode, pfad, daten)
        self.assertTrue(r.get("rueckgaengig"), f"Aufbau: Antwort ohne Rückgängig {r}")
        return r["rueckgaengig"]["id"]

    def pruefen(self, vorbereiten, aktion):
        """Stand merken, aktion ausführen, zurück: gleicher Stand; dann noch einmal aktion, danach weitere Änderung: alte Kennung 410, Stand bleibt."""
        vorbereiten()
        vorher = _stand(self)
        kennung = self.aktion(*aktion)
        self.assertNotEqual(_stand(self), vorher, "Aufbau: Aktion hat nichts geändert")
        self.gut("POST", "/api/rueckgaengig", {"id": kennung})
        self.assertEqual(_stand(self), vorher)
        kennung = self.aktion(*aktion)
        self.gut("PUT", "/api/tag", {"datum": "2027-05-04", "art": "", "ho": "01:00", "dst": ""})
        nach = _stand(self)
        status, _ = self.js("POST", "/api/rueckgaengig", {"id": kennung})
        self.assertEqual(status, 410)
        self.assertEqual(_stand(self), nach)

    def nichts(self):
        """Keine Vorbereitung."""

    def tag_da(self):
        """Legt den Tag 2027-03-02 an."""
        self.gut("PUT", "/api/tag", {"datum": "2027-03-02", "art": "", "ho": "08:00", "dst": ""})

    def test_tag_neu(self):
        """Neuer Tag speichern."""
        self.pruefen(self.nichts, ("PUT", "/api/tag", {"datum": "2027-03-02", "art": "", "ho": "08:00", "dst": ""}))

    def test_tag_aendern(self):
        """Vorhandenen Tag ändern."""
        self.pruefen(self.tag_da, ("PUT", "/api/tag", {"datum": "2027-03-02", "art": "", "ho": "05:00", "dst": "01:00"}))

    def test_tag_leeren(self):
        """Tag leeren (Papierkorb)."""
        self.pruefen(self.tag_da, ("PUT", "/api/tag", {"datum": "2027-03-02", "art": "", "ho": "", "dst": ""}))

    def test_urlaub_planen_und_loeschen(self):
        """Urlaubszeitraum eintragen, dann löschen."""
        self.pruefen(self.nichts, ("POST", "/api/planung", {"art": "urlaub", "von": "2027-06-07", "bis": "2027-06-09"}))

        def geplant():
            """Plant den Urlaub, der danach gelöscht wird."""
            self.gut("POST", "/api/planung", {"art": "urlaub", "von": "2027-08-02", "bis": "2027-08-04"})
        self.pruefen(geplant, ("DELETE", "/api/planung/2027-08-02_2027-08-04_urlaub"))

    def test_krank(self):
        """Krank über mehrere Tage."""
        self.pruefen(self.nichts, ("POST", "/api/krank", {"von": "2026-11-02", "bis": "2026-11-04"}))

    @unittest.skipIf(datetime.now().hour < FRUEHESTE_STUNDE, "Beginn 06:30 läge vor jetzt nicht")
    def test_kommen_und_gehen(self):
        """Kommen mit Beginn 06:30 (Rückgängig hält die Uhr an), dann Gehen (Rückgängig lässt sie wieder laufen)."""
        vorher = _stand(self)
        kennung = self.aktion("POST", "/api/stempel", {"aktion": "start", "art": "ho", "beginn": "06:30"})
        self.gut("POST", "/api/rueckgaengig", {"id": kennung})
        self.assertEqual(_stand(self), vorher)
        self.gut("POST", "/api/stempel", {"aktion": "start", "art": "ho", "beginn": "06:30"})
        laeuft = _stand(self)
        kennung = self.aktion("POST", "/api/stempel", {"aktion": "stop"})
        self.assertNotEqual(_stand(self), laeuft)
        self.gut("POST", "/api/rueckgaengig", {"id": kennung})
        self.assertEqual(_stand(self), laeuft)


if __name__ == "__main__":
    unittest.main()
