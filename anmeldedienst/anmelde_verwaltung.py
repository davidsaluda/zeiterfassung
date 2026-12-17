# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Verwaltung des Anmeldedienstes: Admin-Seiten und Aktionen (Personen, Papierkorb, Sperren, Rollen, Passwort-Regeln, SMTP).

Teil des Anmeldedienstes (Einstieg: anmeldedienst.py); bindet nichts aus app/ ein."""
import json

import anmelde_grund
from anmelde_grund import (
    ID_MUSTER, CODE_KOPF, CODE_FELD, FELD_MAIL_BESTAETIGT, TEXT_KEIN_ADMIN, TEXT_ID, TEXT_GESPERRT, TEXT_KEINE_SITZUNG, TEXT_JSON, TEXT_UNGUELTIG, NICHT_FREI,
    Eingabefehler, Ungueltig, LetzterAdmin, KeinAdmin, _aktiver_admin
)
from anmelde_sitzungen import schluessel_hash, gueltige_geraete
from anmelde_mail import smtp_anzeige


NAME_MAX_BODY = 1024
TEXT_NEU_MAIL_GESTOERT = "E-Mail-Versand gestört – Passwort neu eintragen"


class VerwaltungSeiten:
    """Teil von Handler: Admin-Liste und Admin-Aktionen."""

    def _json_auftrag(self, person) -> dict:
        """Gemeinsame Prüfung der JSON-Wege des Anmeldedienstes: Sitzung (sonst 401), eigene Seite (403), JSON-Kopf (415), höchstens NAME_MAX_BODY,
        ein JSON-Objekt (400). -> die Daten."""
        if not person:
            raise Eingabefehler(TEXT_KEINE_SITZUNG, 401)
        self._herkunft_pruefen()
        if not self._ist_json():
            raise Eingabefehler(TEXT_JSON, 415)
        if len(self._koerper) > NAME_MAX_BODY:
            raise Eingabefehler(TEXT_UNGUELTIG)
        try:
            daten = json.loads(self._koerper or b"{}")
        except (ValueError, RecursionError):                   # kaputtes JSON
            raise Eingabefehler(TEXT_UNGUELTIG)
        if not isinstance(daten, dict):
            raise Eingabefehler(TEXT_UNGUELTIG)
        return daten

    @staticmethod
    def _regeln(auftrag):
        """Führt auftrag() aus; verletzte Regeln werden zur Antwort: KeinAdmin 403, LetzterAdmin 409, sonst 400, jeweils mit der deutschen Meldung."""
        try:
            return auftrag()
        except KeinAdmin as e:
            raise Eingabefehler(str(e), 403)
        except LetzterAdmin as e:
            raise Eingabefehler(str(e), 409)
        except Ungueltig as e:
            raise Eingabefehler(str(e))

    def _gezaehlt(self, auftrag):
        """Eigenen Benutzernamen oder eigene Adresse setzen, mit Fehlerzählung je Adresse wie beim Neu anlegen (sperre_neu_fehler):
        sonst ließe sich über „hat schon eine andere Person“ unbegrenzt prüfen, welche Namen es gibt. Vergeben heißt wie dort nur „kann man nicht nehmen“.
        Gesperrt: 429, sonst wie _regeln."""
        if self.pf.sperre_neu_fehler.gesperrt(self._adresse()):
            raise Eingabefehler(TEXT_GESPERRT, 429)
        try:
            with self.pf.liste_lock:
                return self._regeln(auftrag)
        except Eingabefehler as e:
            self.pf.sperre_neu_fehler.fehlversuch(self._adresse())
            raise Eingabefehler(NICHT_FREI.get(str(e), str(e)), e.status, e.kopf) from None

    def _admin_liste(self, person) -> None:
        """GET /anmeldedienst/personen (nur Admins, eigene Seite): {"personen": [{id, benutzer, mail ("" ohne), anzeige, admin, gesperrt, passwort_offen, geraete (Anzahl),
        mail_bestaetigt}], "neu_anlegen_offen": bool, "neu_anlegen_einladung": bool, "einladungen": Anzahl gültiger Einladungs-Codes, "neu_anlegen_grund": "" oder Text, "papierkorb": [{name, datum, groesse}], "mail_versand": bool, "smtp_vorlagen": [smtp_vorlage_pruefen],
        "smtp": smtp_anzeige, "passwort_regeln": passwort_regeln,
        "anmeldesperren": Anmeldedienst.anmeldesperren}. Keine Pfade, Anschlüsse der Personen, Hashes und nie das SMTP-Passwort (nur „gesetzt“ ja/nein)."""
        if not person:
            raise Eingabefehler(TEXT_KEINE_SITZUNG, 401)
        self._herkunft_pruefen()
        if not _aktiver_admin(person):
            raise Eingabefehler(TEXT_KEIN_ADMIN, 403)
        personen = [{"id": p["kennung"], "benutzer": p["benutzer"], "mail": p["mail"] if isinstance(p.get("mail"), str) else "", "anzeige": p["anzeigename"], "admin": bool(p.get("admin")),
                     "gesperrt": bool(p.get("gesperrt")), "passwort_offen": bool(p.get("passwort_offen")), "geraete": len(gueltige_geraete(p)),
                     "mail_bestaetigt": bool(p.get(FELD_MAIL_BESTAETIGT))}
                    for p in anmelde_grund.personen_lesen(self.pf.liste)]
        gelesen = self.pf.smtp_gelesen()
        self._json(200, {"personen": personen, "neu_anlegen_offen": self.pf.neu_offen(), "neu_anlegen_einladung": self.pf.neu_einladung(),
                         "einladungen": self.pf.einladungen_offen(),
                         "neu_anlegen_grund": TEXT_NEU_MAIL_GESTOERT if self.pf.mail_gestoert() else "", "papierkorb": self.pf.papierkorb_liste(),
                         "mail_versand": bool(gelesen[0]), "smtp_vorlagen": self.pf.smtp_vorlagen, "smtp": smtp_anzeige(self.pf.daten, gelesen),
                         "passwort_regeln": self.pf.passwort_regeln(),
                         "anmeldesperren": self.pf.anmeldesperren()})

    def _admin(self, person, aktion: str) -> None:
        """POST /anmeldedienst/admin/…: Sitzung, eigene Seite, JSON, Admin (sonst 401/403/415/403); dann die Aktion.
        Die Aktion prüft unter liste_lock noch einmal, ob die Person Admin ist (von). 200 {"ok": true, …}, 400 bzw. 409 (letzter Admin) {"fehler": …}.
        Ein Einmal-Code der Aktion geht im Kopf CODE_KOPF zurück, nicht im Körper. Geht nie an den Dienst."""
        daten = self._json_auftrag(person)
        if not _aktiver_admin(person):
            raise Eingabefehler(TEXT_KEIN_ADMIN, 403)
        zusatz = dict(self._regeln(lambda: getattr(self, aktion)(daten, person["kennung"])) or {})
        code = zusatz.pop(CODE_FELD, None)
        self._json(200, {"ok": True, **zusatz}, {CODE_KOPF: code} if code else None)

    @staticmethod
    def _id(daten: dict) -> str:
        """Die ID aus den Daten („id“), im gültigen Format, sonst Ungueltig."""
        kennung = daten.get("id")
        if not isinstance(kennung, str) or not ID_MUSTER.fullmatch(kennung):
            raise Ungueltig(TEXT_ID)
        return kennung

    @staticmethod
    def _schalter(daten: dict, feld: str) -> bool:
        """Ein Wahrheitswert aus den Daten (genau true oder false), sonst Ungueltig."""
        if not isinstance(daten.get(feld), bool):
            raise Ungueltig(TEXT_UNGUELTIG)
        return daten[feld]

    def _admin_loeschen(self, d: dict, von: str) -> dict:
        """{id}: Person löschen; übernommene Ordner bleiben (Hinweis mit dem Ordnernamen). von: ID des Admins."""
        hinweis = self.pf.loeschen(self._id(d), von)
        return {"hinweis": hinweis} if hinweis else {}

    def _admin_korb_leeren(self, d: dict, von: str) -> None:
        """{name}: Eintrag im Papierkorb endgültig löschen."""
        self.pf.korb_leeren(d.get("name"), von)

    def _admin_korb_zurueck(self, d: dict, von: str) -> dict:
        """{name, benutzer}: Eintrag als neue Person wiederherstellen -> Einmal-Code."""
        return {CODE_FELD: self.pf.korb_zurueck(d.get("name"), d.get("benutzer"), von)}

    def _admin_passwort(self, d: dict, von: str) -> dict:
        """{id}: Passwort beim nächsten Anmelden mit Einmal-Code neu festlegen, Sitzungen enden -> Einmal-Code."""
        return {CODE_FELD: self.pf.passwort_zuruecksetzen(self._id(d), von)}

    def _admin_sitzungen_beenden(self, d: dict, von: str) -> dict:
        """{id}: alle Sitzungen und Geräte der Person beenden (sie muss sich überall neu anmelden) -> {"beendet": Anzahl}.
        Wählt der Admin sich selbst, bleibt die gerade benutzte Sitzung (sonst wäre er nach der Meldung abgemeldet)."""
        kennung = self._id(d)
        geraete = self.pf.geraete_beenden(kennung, von)
        ausser = schluessel_hash(self._sitzung()) if kennung == von else ""
        return {"beendet": self.pf.sitzungen_beenden(kennung, ausser=ausser) + geraete}

    def _admin_sperren(self, d: dict, von: str) -> None:
        """{id, gesperrt}: sperren oder entsperren."""
        self.pf.sperren(self._id(d), self._schalter(d, "gesperrt"), von)

    def _admin_anmeldesperre(self, d: dict, von: str) -> None:
        """{id}: Sperre nach Fehlversuchen für die Namen der Person aufheben (Z10)."""
        self.pf.anmeldesperre_aufheben(self._id(d), von)

    def _admin_neu_anlegen(self, d: dict, von: str) -> None:
        """{offen[, einladung]}: Schalter „Neu anlegen“; einladung (nur mit offen false) heißt „nur mit Einladung“. Ältere Apps schicken nur offen."""
        self.pf.neu_schalten(self._schalter(d, "offen"), von, self._schalter(d, "einladung") if "einladung" in d else False)

    def _admin_einladung(self, _d: dict, von: str) -> dict:
        """{}: neuer Einladungs-Code -> Code (im Kopf CODE_KOPF) und {"bis": Ablauf in Sekunden seit 1970}."""
        code, bis = self.pf.einladung_neu(von)
        return {CODE_FELD: code, "bis": bis}

    def _admin_passwort_regeln(self, d: dict, von: str) -> dict:
        """{min, gross, klein, zahl, sonder}: Passwort-Regeln -> {"passwort_regeln": …}."""
        return {"passwort_regeln": self.pf.passwort_regeln_setzen(d, von)}

    def _admin_mail(self, d: dict, von: str) -> dict:
        """{id, mail}: E-Mail-Adresse einer Person setzen oder entfernen (leer)."""
        return {"mail": self.pf.mail(self._id(d), d.get("mail"), von)}

    def _admin_test_mail(self, _d: dict, von: str) -> None:
        """{}: Test-Mail an die eigene bestätigte Adresse (test_mail)."""
        self.pf.test_mail(von)

    def _admin_smtp(self, d: dict, von: str) -> dict:
        """{host, port, verschluesselung, benutzer, absender, basis, passwort}: E-Mail-Versand einrichten -> {"smtp": smtp_anzeige}."""
        return {"smtp": self.pf.smtp_einrichten(d, von)}

    def _admin_smtp_passwort_weg(self, _d: dict, von: str) -> dict:
        """{}: gespeichertes SMTP-Passwort entfernen -> {"smtp": smtp_anzeige}."""
        return {"smtp": self.pf.smtp_passwort_weg(von)}

    def _admin_smtp_aus(self, _d: dict, von: str) -> None:
        """{}: E-Mail-Versand ausschalten."""
        self.pf.smtp_aus(von)

    def _admin_rolle(self, d: dict, von: str) -> None:
        """{id, admin}: Admin-Recht geben oder nehmen."""
        self.pf.rolle(self._id(d), self._schalter(d, "admin"), von)
