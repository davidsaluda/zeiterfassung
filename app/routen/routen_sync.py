# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Routen des Synchronisierens (aus server.py geschnitten, Runde 1.4): /api/abgleich mit allen Unterrouten (Stand, Einrichten,
Koppeln, Passwort, Jetzt, Einlesen, Entscheiden, Abmelden, Entfernen). Klasse SyncRouten und Einstieg _routen_sync
behalten ihren Namen bis zur Umbenennung.
Mixin der Klasse server.Handler: Der Einstieg gibt ein dict (wird JSON), None (Antwort schon gesendet) oder NICHT_ZUSTAENDIG zurück.
Importiert nie server (beim Start als Skript entstünde eine zweite Kopie mit eigenem Fehler). Hängt eine neue Route von der Uhr oder
von Dateien ab, gehört ihr Pfad in server.NICHT_MERKEN."""
import os
import re
import time

from daten import demo
from daten import konfig, protokoll
from daten import sync
from daten import wecker
from routen import anschluesse
from ausgabe import qr
from daten import rueckgaengig
from daten import sicherung
from kern import zutun
from routen.anschluesse import _freigabe, _oberflaeche, freigabe_an, freigabe_schalten, oberflaeche_schalten, oberflaeche_stand
from routen.eingabe import Fehler, MIT_ADRESSE, NICHT_ZUSTAENDIG, NUR_AM_RECHNER, _text, base64_lesen, plattform
from routen.kopplung import _KOPPEL_SCHLOSS, _kopplung, koppeln_annehmen, koppeln_starten
from routen.ziele import ABLAGE_GERAETE, ADRESSE, ANMELDE_MAX, ablage_einrichten, eigene_ablage, github_verbinden, github_ziel, netz_ziel, ordner_einrichten

BELEGE_FALSCH = f"Belege: Liste mit höchstens {sicherung.KURZ_PRUEFEN_MAX} Dateien erwartet"
KEINE_SYNCDATEI = "Noch keine Sync-Datei. Erst „Jetzt synchronisieren“ wählen."
# PUT /api/abgleich mit einem dieser Felder wählt einen Speicherort (Schritt 2 der Einrichtung); dazu das Ziel, das ihn liest
WEG_ZIELE = {"ordner": lambda h: h._ziel(), "server": lambda h: netz_ziel(h.daten_ordner), "github": lambda h: github_ziel(h.daten_ordner)}
KURZ = 6                                                  # Kurzform der Gerätekennung auf der Karte, wie sync.andere_geraete „kurz“
SYNC_IM_NAMEN = re.compile(r"abgleich-[0-9a-f]{16}")     # Gerätekennung im Namen einer hereingeholten Sync-Datei (Browser-Fassung)


def _anschluss_fehler(port: int, schalten, *args, **kw) -> None:
    """Ruft „schalten“ (Freigabe oder Oberfläche) mit den übrigen Angaben auf; ist der Anschluss „port“ belegt (OSError), wird daraus ein Fehler für die Person."""
    try:
        schalten(*args, **kw)
    except OSError:
        raise Fehler(f"Der Port {port} ist auf diesem Gerät belegt. Die Freigabe geht gerade nicht.")


def _offen_an() -> dict:
    """Wo 8793 („freigabe“) und 8794 („oberflaeche“) gerade lauschen: Adresse oder "" (zu)."""
    return {name: d.server_address[0] if (d := stand["dienst"]) is not None else "" for name, stand in (("freigabe", _freigabe), ("oberflaeche", _oberflaeche))}


WIEDERHOLEN_KENNUNG = "wiederholen"                     # Kennung der Antwort: Der Fehlschlag vergeht von selbst (auch bei „Jetzt synchronisieren“)
NICHT_ERREICHBAR = 503                                   # Status, wenn ein Sync an einem Fehler scheitert, der von selbst vergeht (sicherung.voruebergehend)
STAND_WARTEN = "/api/stand/warten"                       # Sofort-Sync: eine offene Seite wartet hier auf einen neuen Datenstand (wecker.warten)
STAND_SEIT = re.compile(r"\d{1,15}")                     # seit=<Datenstand> wie „stand“ aus GET /api/abgleich
WARTEN_UNGUELTIG = "seit: Stand erwartet"
PLAETZE_VOLL = "Zu viele Abfragen in kurzer Zeit. Die Seite fragt später wieder."
PLAETZE_VOLL_STATUS = 429                                # nur bei Missbrauch (wecker.MISSBRAUCH_GRENZE); volle Plätze beenden die älteste mit 200


class SyncRouten:
    """Routen für das Synchronisieren der Oberfläche; Teil der Klasse Handler (Mixin)."""

    def _routen_sync(self, m, p, db, demo_an):
        """Bedient Methode „m“ und Pfad „p“, wenn er zu diesem Bereich gehört; sonst NICHT_ZUSTAENDIG."""
        if p == "/api/abgleich" or p.startswith("/api/abgleich/"):
            return self._sync(m, p, demo_an, db)
        if p == STAND_WARTEN and m == "GET":
            return self._stand_warten()
        return NICHT_ZUSTAENDIG

    def _stand_warten(self) -> dict:
        """GET /api/stand/warten?seit=<Stand> (Sofort-Sync, Entscheidung des Entwicklers 16.12.2026): antwortet, sobald der Datenstand (db.gen, wie
        „stand“ in GET /api/abgleich) nicht mehr seit ist, sonst nach wecker.WARTE_FRIST; ohne seit sofort. -> {"stand": Datenstand}, nichts sonst.
        Sind alle Plätze belegt, endet die älteste wartende Anfrage sofort mit 200 und ihrem Stand. Fehler 400 bei ungültigem seit, 429 nur bei
        Missbrauch (wecker.MISSBRAUCH_GRENZE, die Seite fällt dann auf ihren Takt zurück). Bricht die Seite ab, ist ihr Platz sofort frei, ohne Antwort."""
        seit = self._abfrage().get("seit", "")
        if seit and not STAND_SEIT.fullmatch(seit):
            raise Fehler(WARTEN_UNGUELTIG)
        return {"stand": self._warten(lambda: self.db.gen, int(seit)) if seit else self.db.gen}

    def _warten(self, kennzeichen, seit):
        """wecker.warten ohne Schloss der Datenbank -> neues Kennzeichen; Fehler 429 nur bei Missbrauch (wecker.MISSBRAUCH_GRENZE). Schließt die Seite
        die Verbindung, ConnectionAbortedError: Der Platz ist sofort frei, _bearbeiten schreibt keine Antwort mehr."""
        stand = wecker.warten(kennzeichen, seit, lambda: wecker.getrennt(self.connection))
        if stand is None:
            raise Fehler(PLAETZE_VOLL, PLAETZE_VOLL_STATUS)
        return stand

    def _sync_ziele(self, pruefen: bool = False, warten: float = None, melden: bool = False) -> list:
        """Alle eingetragenen Ziele des Synchronisierens dieses Geräts in fester Reihenfolge: Ordner, eigene Ablage (Freigabe), eigener Server, GitHub.
        Server und GitHub nur, wenn sie gerade antworten (GitHub nur mit pruefen, der Server nur ohne melden). warten: kürzere Zeitgrenze je Anfrage in Sekunden."""
        ordner = self.daten_ordner
        frei = eigene_ablage(ordner) if freigabe_an(ordner) else None
        ziele = (self._ziel(), frei, netz_ziel(ordner, warten=warten, melden=melden), github_ziel(ordner, pruefen=pruefen, warten=warten))
        return [z for z in ziele if z is not None]

    def _passwort_setzen(self, b: dict) -> None:
        """POST …/passwort (Sync und Handysicherung): Passwort festlegen. Ein kürzeres, älteres gilt nur, wenn es eine vorhandene Sync-Datei öffnet:
        an den Speicherorten dieses Geräts (erst gefragt, wenn es kurz ist) oder in „belege“ (Liste mit höchstens KURZ_PRUEFEN_MAX Dateien als Base64,
        die Web-App vom eigenen Server holt sie selbst; sonst 400). Belege nimmt nur die Web-App: Die anderen Fassungen lesen ihre Speicherorte selbst,
        dort bewiese eine mitgeschickte Datei nichts."""
        def ziele():
            """Die Ziele erst beim ersten Zugriff: Ein langes Passwort fragt keinen Speicherort."""
            yield from self._sync_ziele()
        belege = b.get("belege") or []
        if not isinstance(belege, list) or len(belege) > sicherung.KURZ_PRUEFEN_MAX:
            raise Fehler(BELEGE_FALSCH)
        belege = [base64_lesen(beleg, "Beleg") for beleg in belege]
        sicherung.passwort_setzen(self.daten_ordner, b.get("passwort"), ziele=ziele(), belege=belege if plattform() == "browser" else [])

    def _sync(self, m: str, p: str, demo_an: bool, db=None) -> dict:
        """Synchronisieren der lokalen Fassungen (Desktop, Handy) über den Cloud-Ordner. Auf einem Server gibt es diese Adressen nicht.
        db: die Datenbank der Anfrage (im Demo-Modus die Demo); daraus entstehen dort die Beispielgeräte der Liste."""
        if not self.daten_ordner:
            raise Fehler("Nicht gefunden", 404)
        ordner = self.daten_ordner
        if m == "GET" and p == "/api/abgleich":
            stand = self._sync_stand()
            if not demo_an or db is None:
                return stand
            return demo.sync_stand(stand, demo.geraete_fuer(db, plattform()))
        if sync.aus(ordner):                                 # Modul „Sync“ aus: nichts senden, lesen, koppeln oder einstellen
            raise Fehler(sync.ABGESCHALTET, 403)
        if m == "POST" and p == "/api/abgleich/abmelden" and plattform() == "browser" and not demo_an and not self.fern:   # Web-App: Der letzte Sync (über Dateien) ist durch
            sync.abmelden(ordner)
            return self._sync_stand()
        if m == "GET" and p == "/api/abgleich/datei" and plattform() == "browser":
            return self._syncdatei(demo_an)
        if demo_an:
            raise Fehler("Im Demo-Modus wird nichts synchronisiert")
        b = self._body()
        if self.fern and p not in ("/api/abgleich/jetzt", "/api/abgleich/entscheiden"):
            raise Fehler(NUR_AM_RECHNER, 403)
        unerreicht, hinweis, dateien_da = False, "", False
        try:
            if m == "PUT" and p == "/api/abgleich":
                hinweis = self._sync_einstellen(ordner, b)
                dateien_da = self._dateien_da([w for w in WEG_ZIELE if b.get(w)])   # nur gesetzte Werte: Leeren und Trennen fragen nichts
            elif m == "POST" and p in ("/api/abgleich/koppeln", "/api/abgleich/koppeln/annehmen"):
                hinweis = self._sync_koppeln(ordner, p, b)
            elif m == "POST" and p == "/api/abgleich/server-abmelden" and plattform() in MIT_ADRESSE:
                sicherung.geraet_aendern(ordner, ablage_schluessel="", ablage_geraet="", ablage_fehler="")    # nur hier: Am Server entfernt das Gerät die Person selbst
            elif m == "POST" and p == "/api/abgleich/passwort":
                self._passwort_setzen(b)
            elif m == "POST" and p == "/api/abgleich/jetzt":
                unerreicht = self._sync_jetzt(ordner, b)
            elif m == "POST" and p == "/api/abgleich/einlesen" and plattform() == "browser":
                self._sync_einlesen(ordner, b)
            elif m == "POST" and p == "/api/abgleich/netz-bestaetigen" and plattform() in MIT_ADRESSE:   # „Ist das dein Heimnetz?“ – Ja
                anschluesse.netz_bestaetigen(ordner)
                anschluesse.freigabe_angleichen(ordner)
            elif m == "POST" and p == "/api/abgleich/handy-entfernen" and plattform() == "desktop":   # S5: ein Handy an 8794 abmelden (nur am Rechner)
                if not anschluesse.handy_entfernen(ordner, b.get("id")):
                    raise Fehler(anschluesse.HANDY_UNBEKANNT)
            elif m == "POST" and p == "/api/abgleich/entfernen":     # ein anderes Gerät aus dem Synchronisieren nehmen (nur seine Sync-Datei)
                # melden: ein gerade unerreichbarer Server fällt nicht still heraus, sonst bliebe die Datei dort und das Gerät käme zurück
                sync.entfernen(ordner, self._sync_ziele(melden=True), b.get("name"), _text(b.get("passwort"), "Passwort") or None)
            elif m == "POST" and p == "/api/abgleich/nachweis" and plattform() == "browser":
                return self._sync_nachweis(ordner, b)
            elif m == "POST" and p == "/api/abgleich/entscheiden":
                if "alle" in b:
                    sync.alle_entscheiden(self.db, b["alle"])
                else:
                    sync.entscheiden(self.db, _text(b.get("art"), "Art"), _text(b.get("schluessel"), "Schlüssel"), b.get("wahl"))
            else:
                raise Fehler("Nicht gefunden", 404)
        except OSError as e:                                  # Ziel weg oder Speicher des Geräts voll (ziel_fehler unterscheidet sie)
            protokoll.melden(f"sync {type(e).__name__}", f"Synchronisieren {p}: {protokoll.fehler_text(e)}")
            raise Fehler(sicherung.ziel_fehler(e), 503)
        except konfig.Meldung as e:                           # SicherungFehler, SyncFehler; andere ValueError: allgemeine Meldung (server)
            wiederholen = getattr(e, "wiederholen", False)
            von_selbst = wiederholen and b.get("automatik") is True       # nur die Automatik: „Jetzt synchronisieren“ meldet wie bisher (400), mit Kennung
            uebernommen = getattr(e, "uebernommen", 0)          # Stand der anderen Geräte schon da, erst das Hochladen scheiterte: die Seite zeichnet sich neu
            raise Fehler(str(e), NICHT_ERREICHBAR if von_selbst else 400, WIEDERHOLEN_KENNUNG if wiederholen else "", {"uebernommen": uebernommen} if uebernommen else None)   # die Web-App versucht es nach der Staffel wieder
        self.antworten.clear()
        self.gepackt.clear()
        return {"ok": True, **self._sync_stand(), **({"unerreicht": True} if unerreicht else {}), **({"hinweis": hinweis} if hinweis else {}),
                **({"dateien_da": True} if dateien_da else {})}

    def _sync_einstellen(self, ordner: str, b: dict) -> str:
        """PUT /api/abgleich: eigener Name, Automatik, Ordner, Server, GitHub, Freigabe und Oberflächen-Freigabe dieses Geräts einstellen.
        Erst prüfen, dann schalten: Jede vorhersehbar ungültige Angabe (Typ, Plattform, Passwort, Netz) scheitert, bevor etwas wirkt. Scheitert danach
        ein Schritt (GitHub, Server, belegter Anschluss), nimmt die Route alles zurück: Anschlüsse und geraet.json wie vorher, Fehler weiter.
        Sonst stehen alle Angaben zusammen in geraet.json. -> Hinweis für die Antwort (Server ohne Sync-Passwort) oder ""."""
        neu, server = self._angaben_pruefen(b)
        hinweis = ""
        an = {k: b[k] is True for k in ("freigabe", "oberflaeche") if k in b}
        ip = anschluesse.netz_adresse() if any(an.values()) else ""
        self._schalter_pruefen(ordner, an, ip)
        vorher, offen = sicherung.geraet_lesen(ordner), _offen_an()
        if "ziel_ordner" in neu:                         # eine ausdrückliche Wahl „auto“ derselben Anfrage gilt vor der Vorgabe des neuen Ordners
            neu = {**ordner_einrichten(vorher, neu["ziel_ordner"]), **neu}
        try:
            if "github" in b:                            # ein eigenes Repo bei GitHub als Speicherort (alle Fassungen); None trennt die Verbindung
                neu.update(github_verbinden(b["github"]))
            if server:                                   # zuletzt im Netz: Scheitert danach nichts mehr außer einem Anschluss, bleibt die Anmeldung gültig
                felder, hinweis = ablage_einrichten(ordner, *server)
                neu = {**felder, **neu}                  # eine ausdrückliche Wahl „auto“ derselben Anfrage gilt vor der Vorgabe der neuen Adresse
            if "freigabe" in an:                         # dieses Gerät als Speicherort für die anderen (ohne eigenen Server, ohne Cloud)
                adresse = ip if an["freigabe"] else ""
                _anschluss_fehler(anschluesse.FREIGABE_PORT, freigabe_schalten, self.__class__, an["freigabe"], ausdruecklich=True, adresse=adresse)
                anschluesse.freigabe_merken(ordner, adresse)   # an in diesem Netz, sofort (siehe freigabe_merken)
            if "oberflaeche" in an:                      # die Oberfläche dieses Rechners für das eigene Handy im selben Netz (iPhone: Safari)
                neu["oberflaeche"] = self._oberflaeche_einstellen(ordner, an["oberflaeche"], ip if an["oberflaeche"] else "")
                if an["oberflaeche"]:
                    anschluesse.netz_bestaetigen(ordner, ip)   # ausdrücklich eingeschaltet: dieses Netz gilt als bestätigt
            sicherung.geraet_aendern(ordner, **neu)
        except BaseException:
            self._einstellen_zuruecknehmen(ordner, vorher, offen, neu.keys() | an.keys() | {"oberflaeche_zugang", "oberflaeche_code_bis", "oberflaeche_handys"})
            raise
        return hinweis

    def _einstellen_zuruecknehmen(self, ordner: str, vorher: dict, offen: dict, felder) -> None:
        """Nach einem Fehler in _sync_einstellen: 8793 und 8794 wieder an die Adresse von vorher (offen: Adresse oder "") und die Felder von
        geraet.json auf den Stand vorher. Ein Anschluss, der sich nicht zurückschalten lässt, bleibt still; die Automatik gleicht ihn später an.
        War 8793 oder 8794 zu, aber ein Netz gemerkt (unterwegs), bekommt die Automatik den Handler zurück (anschluesse.handler_zurueckgeben)."""
        for name, schalten in (("freigabe", lambda auf, adresse: freigabe_schalten(self.__class__, auf, ausdruecklich=True, adresse=adresse)),
                               ("oberflaeche", lambda auf, adresse: oberflaeche_schalten(self.__class__, ordner, auf, adresse=adresse))):
            if _offen_an()[name] != offen[name]:
                try:
                    schalten(bool(offen[name]), offen[name])
                except OSError:
                    pass
        sicherung.geraet_aendern(ordner, **{k: vorher[k] for k in felder if k in vorher})
        anschluesse.handler_zurueckgeben(self.__class__, ordner, {k: vorher.get(k) for k in offen if not offen[k]})

    @staticmethod
    def _angaben_pruefen(b: dict) -> tuple:
        """Name, Automatik, Ordner und Server der Anfrage prüfen, ohne etwas zu ändern. -> (Felder für geraet.json, (Adresse, Benutzer, Passwort)
        für ablage_einrichten oder None ohne „server“). Fehler bei ungültiger Angabe."""
        neu, server = {}, None
        if "geraet_name" in b:                           # eigener Name dieses Geräts in der Liste der anderen (01.12.2026)
            neu["geraet_name"] = sync.geraet_name_pruefen(b["geraet_name"])
        if "auto" in b:
            if not isinstance(b["auto"], bool):
                raise Fehler("Automatisch synchronisieren: an oder aus")
            neu["abgleich_auto"] = b["auto"]
            neu["sync_auto_gewaehlt"] = True         # ab jetzt gilt der Schalter, auch am Server (sync.automatisch)
        if "ordner" in b:
            if plattform() != "desktop":
                raise Fehler("Den Ordner legt auf diesem Gerät die App fest")
            pfad = _text(b["ordner"], "Ordner").strip()
            if pfad and (len(pfad) > 500 or "\x00" in pfad or not os.path.isabs(pfad) or not os.path.isdir(pfad)):
                raise Fehler("Diesen Ordner gibt es nicht. Bitte den ganzen Pfad eines vorhandenen Ordners angeben.")
            neu["ziel_ordner"] = pfad
        if "server" in b:
            if plattform() not in MIT_ADRESSE:
                raise Fehler("Die Adresse des Servers gibt es nur in der Windows-App und in den Handy-Apps")
            adresse = _text(b["server"], "Adresse").strip()
            if adresse and (len(adresse) > 200 or not ADRESSE.fullmatch(adresse)):
                raise Fehler("Adresse des eigenen Servers: so wie im Browser, zum Beispiel https://zeiterfassung.example oder mit IP und Port wie http://192.0.2.10:8099")
            benutzer, passwort = _text(b.get("benutzer"), "Benutzername oder E-Mail").strip(), _text(b.get("passwort"), "Passwort")
            if len(benutzer) > ANMELDE_MAX or len(passwort) > sicherung.PASSWORT_MAX:
                raise Fehler(f"Benutzername oder E-Mail und Passwort: höchstens {ANMELDE_MAX} Zeichen")
            server = (adresse, benutzer, passwort)
        return neu, server

    @staticmethod
    def _schalter_pruefen(ordner: str, an: dict, ip: str) -> None:
        """Freigabe (8793) und Oberflächen-Freigabe (8794) vor dem Schalten prüfen. an: {"freigabe"/"oberflaeche": einschalten?}, nur die
        angefragten; ip: eigene Adresse im Netz (leer: kein Netz). Fehler bei falscher Plattform, ohne Sync-Passwort (8793) oder ohne Netz."""
        if "freigabe" in an:
            if plattform() not in MIT_ADRESSE:
                raise Fehler("Die Freigabe gibt es nur in der Windows-App und in den Handy-Apps")
            if an["freigabe"] and not sicherung.geraet_lesen(ordner)["schluessel"]:
                raise Fehler(anschluesse.FREIGABE_OHNE_PASSWORT)
        if "oberflaeche" in an and plattform() != "desktop":
            raise Fehler("Die Freigabe der Oberfläche gibt es nur in der Windows-App")
        if any(an.values()) and not ip:                  # beide merken sich das Netz und öffnen nur dort (siehe freigabe_schalten)
            raise Fehler(anschluesse.KEIN_NETZ)

    def _oberflaeche_einstellen(self, ordner: str, an: bool, ip: str):
        """8794 schalten. Jedes Einschalten vergisst Code und verbundene Handys (ein alter QR-Code oder ein altes Cookie gilt nicht mehr). -> Wert für
        geraet.json „oberflaeche“ (Adresse oder False). Fehler, wenn der Anschluss belegt ist."""
        if an and _oberflaeche["dienst"] is None:
            anschluesse.handys_vergessen(ordner)
        _anschluss_fehler(anschluesse.OBERFLAECHE_PORT, oberflaeche_schalten, self.__class__, ordner, an, adresse=ip)
        return ip or False

    def _sync_koppeln(self, ordner: str, p: str, b: dict) -> str:
        """POST /api/abgleich/koppeln startet die Kopplung per Code; …/koppeln/annehmen nimmt den Code eines anderen Geräts an und synchronisiert gleich.
        -> Hinweis für die Antwort (GitHub-Verbindung des anderen Geräts nicht übernommen, koppeln_annehmen), sonst ""."""
        if plattform() not in MIT_ADRESSE:
            raise Fehler("Die Kopplung per Code gibt es nur in der Windows-App und in den Handy-Apps")
        if p.endswith("/koppeln"):
            koppeln_starten(self.__class__, ordner)
            self._ablage_synchronisieren(ordner)              # sonst fände das neue Gerät beim ersten Sync noch keine Datei dieses Geräts (0 Tage)
            return ""
        hinweis = koppeln_annehmen(ordner, b.get("code"), ersetzen=b.get("bestaetigt") is True)
        sync.synchronisieren(self.db, ordner, netz_ziel(ordner, melden=True))
        return hinweis

    def _ablage_synchronisieren(self, ordner: str) -> None:
        """Rund ums Koppeln: mit der eigenen Ablage synchronisieren (eigene Datei ablegen, die des neuen Geräts lesen). Ein Fehler bleibt still:
        Die Kopplung gilt trotzdem, der nächste Sync holt es nach und meldet ihn dann."""
        try:
            sync.synchronisieren(self.db, ordner, eigene_ablage(ordner))
        except ValueError:                               # SicherungFehler, SyncFehler (auch nicht erreichbar)
            pass

    def _sync_jetzt(self, ordner: str, b: dict) -> bool:
        """POST /api/abgleich/jetzt: mit jeder eingerichteten Stelle synchronisieren (Ordner, Freigabe, Server, GitHub); danach ggf. abmelden.
        Bei der Rückkehr in die App (automatik) wartet das Synchronisieren, solange ein Rückgängig offen ist; „Jetzt synchronisieren“ schließt das Fenster.
        Rückgabe: True, wenn GitHub eingetragen, mit automatik aber gerade nicht erreichbar war (die Web-App versucht es nach der Staffel wieder)."""
        # automatik: Zurückkehren in die App. Wie die Automatik im Hintergrund still, wenn GitHub gerade nicht erreichbar oder nichts eingerichtet ist
        automatik = b.get("automatik") is True
        if automatik and rueckgaengig.offen(self.db):    # Kein Stand geht hinaus, den Rückgängig gleich zurücknimmt
            return False
        rueckgaengig.verwerfen(self.db)
        passwort = _text(b.get("passwort"), "Passwort") or None
        ziele = self._sync_ziele(pruefen=automatik, melden=not automatik)
        if not ziele and not automatik:                  # ohne Ordner, Server, Freigabe und GitHub meldet der Sync, dass nichts eingerichtet ist
            sync.synchronisieren(self.db, ordner, None, passwort)
        fehler, uebernommen = None, 0
        for ziel in ziele:                               # ein Ziel, das scheitert, hält die dahinter nicht auf; gemeldet wird der erste Fehler
            try:
                uebernommen += sync.synchronisieren(self.db, ordner, ziel, passwort)["uebernommen"]
            except konfig.Meldung as e:
                uebernommen += getattr(e, "uebernommen", 0)
                fehler = fehler or e
        if fehler:
            sync.uebernommen_nachtragen(fehler, uebernommen)
            if uebernommen:                              # Der Stand hat sich geändert, wie im Erfolgsweg
                self.antworten.clear()
                self.gepackt.clear()
            raise fehler
        # Modul aus: Ging der letzte Sync an jedes eingerichtete Ziel hinaus, wissen die anderen Geräte jetzt Bescheid
        sync.abmelden_nach(ordner, self._ziel())
        g = sicherung.geraet_lesen(ordner)
        return automatik and bool(g["github_repo"] and g["github_token"]) and not any(z.art == "github" for z in ziele)

    def _sync_einlesen(self, ordner: str, b: dict) -> None:
        """POST /api/abgleich/einlesen (nur Browser): die hereingeholte Sync-Datei eines anderen Geräts prüfen, ablegen und synchronisieren."""
        # Die Web-App im Browser hat keinen Cloud-Ordner: Die Person holt die Datei des anderen Geräts selbst herein.
        # Der Name darf vom Gerät verändert sein (Kopie mit Zusatz wie „ 2“ vor .zsich, Schnittstelle S3); es zählt die Gerätekennung darin.
        treffer = SYNC_IM_NAMEN.search(_text(b.get("name"), "Name"))
        ziel = self._ziel()
        if not treffer or ziel is None:
            raise Fehler("Das ist keine Sync-Datei dieser App (erwartet: abgleich-….zsich)")
        name = treffer.group(0) + sicherung.ENDUNG
        if name == sicherung.sync_name(sicherung.geraet_lesen(ordner)["geraet"]):
            raise Fehler("Das ist die Sync-Datei dieses Geräts. Bitte die Datei des anderen Geräts wählen.")
        roh = base64_lesen(b.get("daten"), "daten")
        sicherung.kopf_lesen(roh)                         # passt die Datei überhaupt? (SicherungFehler)
        ziel.ablegen(name, roh)
        sync.synchronisieren(self.db, ordner, ziel, _text(b.get("passwort"), "Passwort") or None)

    def _sync_nachweis(self, ordner: str, b: dict) -> dict:
        """POST /api/abgleich/nachweis (nur Browser, seit 21.11.2026): Schreib-Nachweis für die eigene Sync-Datei. Eingabe: „ablage“, die Ankündigung
        aus der Liste der Ablage, „vorher“, die Summe der Datei, die dort schon liegt (aus derselben Liste, leer ohne Datei), und „passwort“
        (leer: nur gemerkte Schlüssel). Rückgabe {"nachweis": Hex}, leer ohne passenden Schlüssel. Fehler 400, wenn „vorher“ keine Summe ist.
        Mit „loeschen“ (seit 22.11.2026, Gerät entfernen) gilt der Nachweis dem Löschen der Datei eines anderen Geräts wie bei NetzZiel.loeschen
        (leerer Inhalt LOESCH_INHALT, „vorher“ Pflicht); nie für die eigene Datei. Der Schlüssel bleibt in der App; die Oberfläche reicht nur den Nachweis weiter."""
        if "lesen" in b:
            return self._lese_nachweise(ordner, b)
        vorher = _text(b.get("vorher"), "vorher")
        if vorher and not sicherung.SUMME.fullmatch(vorher):
            raise Fehler("vorher: Prüfsumme aus der Liste des Speicherorts erwartet")
        name = eigene = sicherung.sync_name(sicherung.geraet_lesen(ordner)["geraet"])
        if "loeschen" in b:
            name = b["loeschen"]
            if not (isinstance(name, str) and sicherung.SYNC_NAME.fullmatch(name) and name != eigene and vorher):
                raise Fehler("loeschen: Sync-Datei eines anderen Geräts aus der Liste des Speicherorts erwartet")
        halter = sicherung.NetzZiel("")                      # trägt nur Ankündigung, Vorgänger und Schlüssel, öffnet nie eine Verbindung
        halter.ankuendigung, halter.summen = sicherung.ankuendigung_lesen(b.get("ablage")), {name: vorher}
        sync.schreib_schluessel_setzen(ordner, halter, _text(b.get("passwort"), "Passwort") or None)
        inhalt = sicherung.LOESCH_INHALT if name != eigene else self._eigene_syncdatei(name, False)
        return {"nachweis": halter.nachweis_holen(name, inhalt) or ""}

    def _lese_nachweise(self, ordner: str, b: dict) -> dict:
        """POST /api/abgleich/nachweis mit „lesen“ (seit 10.12.2026, S2): Lese-Nachweise für die Dateien der Ablage in einer Anfrage (sonst je Datei
        einmal PBKDF2). Eingabe: „ablage“ (Ankündigung mit Zufallszahl), „lesen“ (höchstens ziele.ABLAGE_GERAETE Sync-Namen), „passwort“ (leer: nur
        gemerkte Schlüssel). Rückgabe {"nachweise": {Name: Hex}}, leer ohne passenden Schlüssel. Fehler 400 bei falschen Namen."""
        namen = b.get("lesen")
        if not (isinstance(namen, list) and len(namen) <= ABLAGE_GERAETE and all(isinstance(n, str) and sicherung.SYNC_NAME.fullmatch(n) for n in namen)):
            raise Fehler("lesen: Liste von Sync-Dateien aus der Liste des Speicherorts erwartet")
        halter = sicherung.NetzZiel("")                      # trägt nur Ankündigung und Schlüssel, öffnet nie eine Verbindung
        halter.ankuendigung = sicherung.ankuendigung_lesen(b.get("ablage"))
        sync.schreib_schluessel_setzen(ordner, halter, _text(b.get("passwort"), "Passwort") or None)
        a = halter.ankuendigung
        if not (a and a["zufall"] and halter.schreib_schluessel):
            return {"nachweise": {}}
        return {"nachweise": {n: sicherung.lese_nachweis(halter.schreib_schluessel, a["salz"], a["zufall"], n) for n in namen}}

    def _eigene_syncdatei(self, name: str, demo_an: bool) -> bytes:
        """Die eigene Sync-Datei aus dem Ziel. Fehler 404, wenn es (noch) keine gibt oder kein Ziel; OSError, wenn das Ziel nicht erreichbar ist."""
        ziel = self._ziel()
        if demo_an or ziel is None or name not in ziel.sync_namen():
            raise Fehler(KEINE_SYNCDATEI, 404)
        return ziel.lesen(name)

    def _syncdatei(self, demo_an: bool) -> None:
        """Browser-Fassung: die eigene, verschlüsselte Sync-Datei herausgeben. Die Person legt sie selbst in den Ordner der anderen Geräte."""
        name = sicherung.sync_name(sicherung.geraet_lesen(self.daten_ordner)["geraet"])
        try:
            self._senden(200, self._eigene_syncdatei(name, demo_an), "application/octet-stream", {"Content-Disposition": f'attachment; filename="{name}"'})
        except OSError as e:
            protokoll.melden(f"sync {type(e).__name__}", f"Sync-Datei lesen: {protokoll.fehler_text(e)}")
            raise Fehler(sicherung.ziel_fehler(e), 503)

    def _dateien_da(self, wege: list) -> bool:
        """Liegen an einem der Speicherorte wege (Schlüssel von WEG_ZIELE) schon Sync-Dateien anderer Geräte? Für die Überschrift von Schritt 3 der
        Einrichtung („eingeben“ statt „festlegen“), deshalb nur ohne Sync-Passwort: Mit einem fragt nichts nach. Nur ein Wahrheitswert, keine Namen;
        ein Ziel, das fehlt, nicht antwortet oder abweist, zählt wie leer (das Speichern ist dann schon geschehen und scheitert daran nicht)."""
        g = sicherung.geraet_lesen(self.daten_ordner)
        if g["schluessel"]:
            return False
        eigene = sicherung.sync_name(g["geraet"])
        for weg in wege:
            try:
                ziel = WEG_ZIELE[weg](self)
                if ziel is not None and any(name != eigene for name in ziel.sync_namen()):
                    return True
            except (OSError, ValueError):
                continue
        return False

    def _sync_stand(self) -> dict:
        """Der Stand des Synchronisierens für die Oberfläche. Am Handy der freigegebenen Oberfläche nur die Grundangaben; sonst mit GitHub-Repo (nie das Token), am Desktop auch Ordner, Server und Oberflächen-Freigabe."""
        d = {"plattform": plattform(), "fern": self.fern, "stand": self.db.gen, **sync.stand(self.db, self.daten_ordner, self._ziel())}   # stand: ändert sich mit jedem Schreiben, auch durch den Sync im Hintergrund
        d["alt_tage"] = zutun.SYNC_ALT_TAGE                    # ab da nennt die Statuszeile „Länger nicht synchronisiert“, dieselbe Grenze wie „Zu tun“
        if d.get("fehler_ziele"):                             # Wolke und Seite nennen fehlgeschlagene Ziele mit dem Text von „Zu tun“ (nur Namen, nie Repo oder Pfad)
            d["fehler_text"] = zutun.sync_fehler_text(d, None)
        if not self.fern and plattform() != "server" and self._dateien_da(["ordner"]):
            d["dateien_da"] = True                            # nur der lokale Ordner (Android wählt ihn ohne PUT), nur dann: Form der Antwort im Golden Master
        if self.fern:                                         # das Handy an der freigegebenen Oberfläche: Eingerichtet wird am Rechner
            return {**d, "sync_eingerichtet": zutun._sync_eingerichtet(d)}
        g = sicherung.geraet_lesen(self.daten_ordner)
        a = sync.eigene_angaben(g)                           # eigener Name, Fassung und Gerät grob wie in der eigenen Sync-Datei (01.12.2026)
        d["dieses_geraet"] = {"name": sicherung.sync_name(g["geraet"]), "kurz": g["geraet"][:KURZ],   # nur die Kennung (Auftrag 29.11.2026); am Handy oben nicht: Dort wäre es der Rechner
                              "eigener_name": a["name"], "fassung": a["fassung"], "modell": a["modell"], "name_max": sync.GERAET_NAME_MAX}
        d["github"] = {"repo": g["github_repo"], "privat": g["github_privat"]} if g["github_repo"] else None     # nie das Token
        if plattform() == "desktop":                          # am Desktop wählt die Person den Ordner selbst und sieht ihn deshalb auch
            g = sicherung.geraet_lesen(self.daten_ordner)
            d["ordner"], d["server"] = g["ziel_ordner"], g["ablage_adresse"]
            d["oberflaeche"] = oberflaeche_stand(self.daten_ordner)
        elif plattform() in MIT_ADRESSE:
            d["server"] = sicherung.geraet_lesen(self.daten_ordner)["ablage_adresse"]
        if plattform() in MIT_ADRESSE:
            d["freigabe"] = freigabe_an(self.daten_ordner)
            if anschluesse.netz_frage(self.daten_ordner):    # nur dann: die Form der Antwort ohne Frage hält der Golden Master fest
                d["netz_frage"] = True
            if g.get("freigabe") and not d["freigabe"]:      # eingeschaltet, hier aber zu: anderes Netz, ohne Netz oder Wert einer älteren Fassung
                d["freigabe_pausiert"] = True                # nur dann: Die Form der Antwort ohne Freigabe hält der Golden Master (tests/altstand/routen.json) fest
            d["server_anmeldung"] = {"angemeldet": bool(g["ablage_schluessel"]), "geraet": g["ablage_geraet"] if g["ablage_schluessel"] else "", "fehler": g["ablage_fehler"]}   # nie den Schlüssel
            d["freigabe_adressen"] = anschluesse.freigabe_adressen() if d["freigabe"] else []
            with _KOPPEL_SCHLOSS:                             # die Ablage leert _kopplung aus einem anderen Faden
                k = dict(_kopplung)
            rest = int(k["bis"] - time.monotonic()) if k else 0
            d["kopplung"] = {"code": k["code"], "sekunden": rest, "qr": qr.svg(k["code"])} if rest > 0 and d["freigabe"] else None
        d["sync_eingerichtet"] = zutun._sync_eingerichtet(d)   # derselbe Maßstab wie „Zu tun“: Die Web-App zeigt damit kein Band zur Sicherung
        return d
