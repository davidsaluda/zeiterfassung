# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Unabhängige Gegentests zu „Neu anlegen nur mit Einladung“ im Anmeldedienst (Auftrag 16.12.2026), nur über HTTP wie ein Browser.

Geprüft wird das Verhalten nach dem Auftrag, nicht die Umsetzung. Angenommene Schnittstelle (je ein Helfer, eine Umbenennung kostet eine Zeile):
- Schalter: POST /anmeldedienst/admin/neu-anlegen {"offen": false, "einladung": true}; Stand in GET /anmeldedienst/personen als „neu_anlegen_einladung“.
- Code erzeugen: POST /anmeldedienst/admin/einladung {} -> Code im Kopf X-Zeiterfassung-Code (oder im Feld „code“), Ablauf im Feld „bis“ (Sekunden seit 1970).
- Neu anlegen: POST /neu mit dem Feld „einladung“.
- Ablauf: Die Zeitpunkte der Einladung stehen als Sekunden seit 1970 in anmeldedienst.json (nur so lässt sich „7 Tage“ ohne Warten prüfen)."""
import http.client
import json
import os
import threading
import time
import unittest
import urllib.parse

from tests.test_anmeldedienst_ablauf import LaufenderAnmeldedienst, Browser, Person, neu_anlegen, anmelden, angemeldet, PERSONEN_DATEI, ZEIT

SCHALTER = "/anmeldedienst/admin/neu-anlegen"
EINLADUNG = "/anmeldedienst/admin/einladung"
PERSONEN = "/anmeldedienst/personen"
FELD_STAND = "neu_anlegen_einladung"
FELD_CODE = "einladung"
CODE_KOPF = "x-zeiterfassung-code"
TAG = 24 * 3600
GUELTIG = 7 * TAG
TOLERANZ = 300                                             # Sekunden Spiel für „bis ≈ jetzt + 7 Tage“
EPOCHE_AB = 1_000_000_000                                  # Zahlen darüber gelten als Zeitpunkt in Sekunden
SPERR_VERSUCHE_MAX = 80                                    # so viele falsche Codes höchstens, bis 429 kommen muss
CODE_MIN_LAENGE = 10
FALSCHER_CODE = "falsch-0000000000000000"


def einrichtung() -> tuple:
    """Neuer Anmeldedienst mit der ersten Person anna (Admin, angemeldet) -> (Dienst, Browser von anna)."""
    pf = LaufenderAnmeldedienst()
    try:
        return pf, neu_anlegen(pf, Person("anna", "Anna"))
    except BaseException:
        pf.beenden()
        raise


def schalten(admin: Browser, offen: bool, einladung: bool) -> int:
    """Stellt den Schalter „Neu anlegen“ (zu, offen oder nur mit Einladung) -> Status."""
    return admin.json("POST", SCHALTER, {"offen": offen, "einladung": einladung})[0]


def stand(admin: Browser) -> dict:
    """Die Verwaltungsansicht GET /anmeldedienst/personen als dict (leer, wenn sie kein JSON liefert)."""
    return admin.json("GET", PERSONEN)[2] or {}


def code_erzeugen(b: Browser, **kw) -> tuple:
    """Fordert einen Einladungs-Code an -> (Status, Kopfzeilen, Körper als dict oder None, Code oder "")."""
    status, kopf, daten = b.json("POST", EINLADUNG, {}, **kw)
    code = kopf.get(CODE_KOPF) or (daten or {}).get("code") or ""
    return status, kopf, daten, code if status == 200 else ""


def neu_daten(person: Person, code=None) -> dict:
    """Felder für POST /neu; code None lässt das Feld weg."""
    d = {"benutzer": person.benutzer, "anzeige": person.anzeige, "passwort": person.passwort, "passwort2": person.passwort}
    if code is not None:
        d[FELD_CODE] = code
    return d


def registrieren(pf: LaufenderAnmeldedienst, person: Person, code=None) -> tuple:
    """Neu anlegen als Fremder (JSON) -> (Status, Browser, Körper)."""
    b = Browser(pf)
    status, _, text = b.anfrage("POST", "/neu", neu_daten(person, code))
    return status, b, text


def formular_senden(b: Browser, pfad: str, felder: dict) -> tuple:
    """POST als HTML-Formular (application/x-www-form-urlencoded) von der eigenen Seite -> (Status, Körper)."""
    kopf = {"Content-Type": "application/x-www-form-urlencoded", "Origin": f"http://127.0.0.1:{b.pf.port}", "Sec-Fetch-Site": "same-origin"}
    v = http.client.HTTPConnection("127.0.0.1", b.pf.port, timeout=ZEIT)
    try:
        v.request("POST", pfad, body=urllib.parse.urlencode(felder).encode(), headers=kopf)
        r = v.getresponse()
        return r.status, r.read()
    finally:
        v.close()


def kann_sich_anmelden(pf: LaufenderAnmeldedienst, person: Person) -> bool:
    """Gibt es die Person mit diesem Passwort (Anmeldung führt zur App)?"""
    return angemeldet(anmelden(pf, person)[1])


def personen_zahl(admin: Browser) -> int:
    """Anzahl der Personen laut Verwaltung."""
    return len(stand(admin).get("personen", []))


def _zahlen(wert, pfad=()) -> dict:
    """Alle Zahlen-Blätter eines JSON-Werts -> {Pfad: Zahl}."""
    if isinstance(wert, dict):
        return {p: z for k, v in wert.items() for p, z in _zahlen(v, pfad + (k,)).items()}
    if isinstance(wert, list):
        return {p: z for i, v in enumerate(wert) for p, z in _zahlen(v, pfad + (i,)).items()}
    return {pfad: wert} if isinstance(wert, (int, float)) and not isinstance(wert, bool) else {}


def _liste_lesen(pf: LaufenderAnmeldedienst) -> dict:
    """Die Personenliste anmeldedienst.json des Dienstes."""
    with open(os.path.join(pf.daten, PERSONEN_DATEI), encoding="utf-8") as f:
        return json.load(f)


def zeitpunkte_merken(pf: LaufenderAnmeldedienst) -> dict:
    """Merkt alle Zeitpunkte der Personenliste (vor dem Erzeugen eines Codes)."""
    return {p: z for p, z in _zahlen(_liste_lesen(pf)).items() if z >= EPOCHE_AB}


def zeitpunkte_verschieben(pf: LaufenderAnmeldedienst, vorher: dict, sekunden: int) -> int:
    """Verschiebt die seit vorher neuen Zeitpunkte der Personenliste um sekunden in die Vergangenheit (die des neuen Codes) und setzt die
    Datei per os.replace neu ein (der Dienst liest sie dann frisch). -> Anzahl verschobener Werte."""
    daten = _liste_lesen(pf)
    neu = [p for p, z in _zahlen(daten).items() if z >= EPOCHE_AB and vorher.get(p) != z]
    for pfad in neu:
        knoten = daten
        for schritt in pfad[:-1]:
            knoten = knoten[schritt]
        knoten[pfad[-1]] -= sekunden
    ziel = os.path.join(pf.daten, PERSONEN_DATEI)
    with open(ziel + ".test", "w", encoding="utf-8") as f:
        json.dump(daten, f)
    os.replace(ziel + ".test", ziel)
    return len(neu)


def dateien_mit(ordner: str, suche: bytes) -> list:
    """Alle Dateien unter ordner, die suche enthalten (Daten, Personen, Protokoll)."""
    treffer = []
    for wurzel, _, namen in os.walk(ordner):
        for name in namen:
            pfad = os.path.join(wurzel, name)
            try:
                with open(pfad, "rb") as f:
                    if suche in f.read():
                        treffer.append(pfad)
            except OSError:
                continue                                   # gerade ersetzte Datei: ihr Nachfolger wird mit gelesen
    return treffer


class EinladungTest(unittest.TestCase):
    """Je Test ein eigener Anmeldedienst mit Admin anna (höchstens 5 Anlagen je Dienst wegen der Sperre gegen Massenanlage)."""

    def setUp(self):
        """Dienst mit anna starten."""
        self.pf, self.admin = einrichtung()
        self.addCleanup(self.pf.beenden)

    def nur_mit_einladung(self) -> None:
        """Schaltet auf „nur mit Einladung“ und prüft, dass die Verwaltung den Stand zeigt."""
        self.assertEqual(schalten(self.admin, False, True), 200)
        d = stand(self.admin)
        self.assertIs(d.get(FELD_STAND), True, "Verwaltung zeigt „nur mit Einladung“")
        self.assertIs(d.get("neu_anlegen_offen"), False)

    def neuer_code(self) -> str:
        """Erzeugt als Admin einen Code und prüft, dass er kommt."""
        status, _, _, code = code_erzeugen(self.admin)
        self.assertEqual(status, 200, "Admin erzeugt einen Einladungs-Code")
        self.assertTrue(code, "Code in der Antwort an den Admin")
        return code

    def abgelehnt(self, person: Person, status: int, b: Browser) -> None:
        """Die Anlage ist abgelehnt: kein Erfolg, keine Sitzung, die Person kann sich nicht anmelden."""
        self.assertNotEqual(status, 200)
        self.assertFalse(angemeldet(b))
        self.assertFalse(kann_sich_anmelden(self.pf, person))

    def test_neue_einrichtung_bleibt_zu(self):
        """Ab Werk ist Neu anlegen nach der ersten Person zu, nicht „nur mit Einladung“, und ohne Code geht nichts."""
        d = stand(self.admin)
        self.assertIn(FELD_STAND, d, "Verwaltung nennt den Stand „nur mit Einladung“")
        self.assertIs(d[FELD_STAND], False)
        self.assertIs(d.get("neu_anlegen_offen"), False)
        bert = Person("bert", "Bert")
        status, b, _ = registrieren(self.pf, bert, FALSCHER_CODE)
        self.abgelehnt(bert, status, b)

    def test_mit_gueltigem_code_angelegt_und_7_tage_gueltig(self):
        """Mit Einladung legt ein gültiger Code die Person an (angemeldet); der Code gilt 7 Tage."""
        self.nur_mit_einladung()
        status, _, daten, code = code_erzeugen(self.admin)
        self.assertEqual(status, 200)
        self.assertAlmostEqual(int((daten or {}).get("bis", 0)), int(time.time()) + GUELTIG, delta=TOLERANZ)
        bert = Person("bert", "Bert")
        status, b, text = registrieren(self.pf, bert, code)
        self.assertEqual(status, 200, text[:300])
        self.assertTrue(angemeldet(b))
        self.assertEqual(personen_zahl(self.admin), 2)

    def test_ohne_code_abgelehnt(self):
        """Mit Einladung ohne Code-Feld abgelehnt, obwohl ein gültiger Code existiert; danach legt derselbe Code an."""
        self.nur_mit_einladung()
        code = self.neuer_code()
        bert = Person("bert", "Bert")
        status, b, _ = registrieren(self.pf, bert)
        self.abgelehnt(bert, status, b)
        status, b, _ = registrieren(self.pf, Person("clara", "Clara"), "")
        self.assertNotEqual(status, 200)
        self.assertEqual(registrieren(self.pf, bert, code)[0], 200)

    def test_falscher_code_abgelehnt(self):
        """Ein falscher Code legt niemanden an, der echte danach schon."""
        self.nur_mit_einladung()
        code = self.neuer_code()
        bert = Person("bert", "Bert")
        status, b, _ = registrieren(self.pf, bert, code[:-1] + ("A" if code[-1] != "A" else "B"))
        self.abgelehnt(bert, status, b)
        self.assertEqual(registrieren(self.pf, bert, code)[0], 200)
        self.assertEqual(personen_zahl(self.admin), 2)

    def test_code_nur_einmal(self):
        """Ein benutzter Code legt keine zweite Person an."""
        self.nur_mit_einladung()
        code = self.neuer_code()
        self.assertEqual(registrieren(self.pf, Person("bert", "Bert"), code)[0], 200)
        clara = Person("clara", "Clara")
        status, b, _ = registrieren(self.pf, clara, code)
        self.abgelehnt(clara, status, b)
        self.assertEqual(personen_zahl(self.admin), 2)

    def test_code_gleichzeitig_nur_einmal(self):
        """Zwei gleichzeitige Anlagen mit demselben Code: genau eine gelingt."""
        self.nur_mit_einladung()
        code = self.neuer_code()
        ergebnis = {}

        def anlegen(name):
            """Eine Anlage im eigenen Faden."""
            ergebnis[name] = registrieren(self.pf, Person(name, name.title()), code)[0]
        faeden = [threading.Thread(target=anlegen, args=(n,)) for n in ("bert", "clara")]
        for f in faeden:
            f.start()
        for f in faeden:
            f.join(ZEIT)
        self.assertEqual(sorted(ergebnis.values()).count(200), 1, ergebnis)
        self.assertEqual(personen_zahl(self.admin), 2)

    def test_abgelaufener_code_abgelehnt(self):
        """Ein Code älter als 7 Tage gilt nicht mehr; ein frischer Code danach schon."""
        self.nur_mit_einladung()
        vorher = zeitpunkte_merken(self.pf)
        alt = self.neuer_code()
        self.assertGreater(zeitpunkte_verschieben(self.pf, vorher, GUELTIG + 60), 0, "Ablauf der Einladung in der Personenliste")
        frisch = self.neuer_code()
        bert = Person("bert", "Bert")
        status, b, _ = registrieren(self.pf, bert, alt)
        self.abgelehnt(bert, status, b)
        self.assertEqual(registrieren(self.pf, bert, frisch)[0], 200)

    def test_code_nach_6_tagen_gilt_noch(self):
        """Ein 6 Tage alter Code gilt noch (Ablauf nicht kürzer als 7 Tage)."""
        self.nur_mit_einladung()
        vorher = zeitpunkte_merken(self.pf)
        code = self.neuer_code()
        self.assertGreater(zeitpunkte_verschieben(self.pf, vorher, 6 * TAG), 0, "Ablauf der Einladung in der Personenliste")
        self.assertEqual(registrieren(self.pf, Person("bert", "Bert"), code)[0], 200)

    def test_ablehnung_verraet_nicht_ob_es_codes_gibt(self):
        """Falsch ohne offene Codes, falsch mit offenem Code, benutzt und abgelaufen antworten gleich (Status und Text)."""
        self.nur_mit_einladung()
        probe = Person("zeno", "Zeno")
        ohne_codes = registrieren(self.pf, probe, FALSCHER_CODE)
        code = self.neuer_code()
        mit_code = registrieren(self.pf, probe, FALSCHER_CODE)
        self.assertEqual(registrieren(self.pf, Person("bert", "Bert"), code)[0], 200)
        benutzt = registrieren(self.pf, probe, code)
        vorher = zeitpunkte_merken(self.pf)
        alt = self.neuer_code()
        self.assertGreater(zeitpunkte_verschieben(self.pf, vorher, GUELTIG + 60), 0)
        abgelaufen = registrieren(self.pf, probe, alt)
        antworten = {"ohne Codes": ohne_codes, "mit Code": mit_code, "benutzt": benutzt, "abgelaufen": abgelaufen}
        self.assertNotEqual(ohne_codes[0], 200)
        for name, (status, _, text) in antworten.items():
            self.assertEqual((status, text), (ohne_codes[0], ohne_codes[2]), name)

    def test_offen_bleibt_waehlbar(self):
        """Von „nur mit Einladung“ zurück auf offen: Neu anlegen ohne Code geht wieder."""
        self.nur_mit_einladung()
        self.assertEqual(schalten(self.admin, True, False), 200)
        d = stand(self.admin)
        self.assertIs(d.get("neu_anlegen_offen"), True)
        self.assertIs(d.get(FELD_STAND), False)
        status, b, text = registrieren(self.pf, Person("bert", "Bert"))
        self.assertEqual(status, 200, text[:300])
        self.assertTrue(angemeldet(b))

    def test_wieder_zu_schaltet_einladung_ab(self):
        """Von „nur mit Einladung“ auf zu: ein vorher erzeugter Code legt niemanden mehr an."""
        self.nur_mit_einladung()
        code = self.neuer_code()
        self.assertEqual(schalten(self.admin, False, False), 200)
        self.assertIs(stand(self.admin).get(FELD_STAND), False)
        bert = Person("bert", "Bert")
        status, b, _ = registrieren(self.pf, bert, code)
        self.abgelehnt(bert, status, b)

    def test_anmeldeseite_wie_bei_zu(self):
        """Fremde sehen auf / und /anmelden bei „nur mit Einladung“ dieselbe Seite wie bei zu (kein Weg zum Neu anlegen)."""
        zu = {p: Browser(self.pf).anfrage("GET", p) for p in ("/", "/anmelden")}
        self.nur_mit_einladung()
        for pfad, (status, _, text) in zu.items():
            jetzt = Browser(self.pf).anfrage("GET", pfad)
            self.assertEqual((jetzt[0], jetzt[2]), (status, text), pfad)
            self.assertNotIn(b'href="/neu"', jetzt[2], pfad)

    def test_code_nie_im_klartext(self):
        """Der Code steht nur in der einen Antwort an den Admin: nicht in Dateien, Protokoll, Verwaltung, Formular-Antworten."""
        self.nur_mit_einladung()
        status, kopf, daten, code = code_erzeugen(self.admin)
        self.assertEqual(status, 200)
        self.assertGreaterEqual(len(code), CODE_MIN_LAENGE)
        suche = code.encode()
        self.assertEqual(dateien_mit(self.pf.tmp, suche), [], "nach dem Erzeugen")
        self.assertNotIn(code, json.dumps(stand(self.admin)), "Verwaltung")
        bert = Person("bert", "Bert")
        falsch = {**neu_daten(bert, code), "passwort2": "Anders-123456789"}
        text = formular_senden(Browser(self.pf), "/neu", falsch)[1]
        self.assertIn(b"<form", text, "Formular kommt mit Meldung zurück")
        self.assertNotIn(suche, text, "Formular nach Fehler")
        status, _, text = Browser(self.pf).anfrage("POST", "/neu", falsch)
        self.assertNotIn(suche, text, "JSON nach Fehler")
        status, b, text = registrieren(self.pf, bert, code)
        self.assertEqual(status, 200)
        self.assertNotIn(suche, text, "Antwort beim Anlegen")
        self.assertEqual(dateien_mit(self.pf.tmp, suche), [], "nach dem Einlösen")
        self.assertNotIn(code, self.pf.protokoll())

    def test_codes_zufaellig(self):
        """Zwei Codes sind verschieden und nicht zu kurz."""
        self.nur_mit_einladung()
        a, b = self.neuer_code(), self.neuer_code()
        self.assertNotEqual(a, b)
        self.assertGreaterEqual(min(len(a), len(b)), CODE_MIN_LAENGE)

    def test_nur_admins_erzeugen_codes(self):
        """Ohne Sitzung, von fremder Seite oder als Person ohne Admin-Recht kommt kein Code und kein Schalter."""
        self.assertEqual(code_erzeugen(self.admin)[0], 200, "Admin erzeugt einen Code")
        self.assertEqual(code_erzeugen(Browser(self.pf))[3], "", "ohne Sitzung")
        self.assertNotEqual(code_erzeugen(Browser(self.pf))[0], 200)
        fremd = code_erzeugen(self.admin, kopf={"Origin": "https://fremd.example", "Sec-Fetch-Site": "cross-site"})
        self.assertNotEqual(fremd[0], 200, "fremde Seite")
        self.assertEqual(fremd[3], "")
        self.assertEqual(schalten(self.admin, True, False), 200)
        bert = Person("bert", "Bert")
        status, b, _ = registrieren(self.pf, bert)
        self.assertEqual(status, 200)
        self.assertEqual(code_erzeugen(b)[0], 403, "ohne Admin-Recht")
        self.assertNotEqual(schalten(b, False, True), 200)
        self.assertIs(stand(self.admin).get(FELD_STAND), False)


class EinladungSperreTest(unittest.TestCase):
    """Eigener Dienst: falsche Codes zählen als Fehlversuche je Adresse wie bei der Anmeldung."""

    def setUp(self):
        """Dienst mit anna starten."""
        self.pf, self.admin = einrichtung()
        self.addCleanup(self.pf.beenden)

    def test_falsche_codes_sperren(self):
        """Nach zu vielen falschen Codes kommt 429; dann legt auch ein gültiger Code niemanden an."""
        self.assertEqual(schalten(self.admin, False, True), 200)
        self.assertIs(stand(self.admin).get(FELD_STAND), True)
        status, _, _, code = code_erzeugen(self.admin)
        self.assertEqual(status, 200)
        probe = Person("zeno", "Zeno")
        gesperrt = False
        for i in range(SPERR_VERSUCHE_MAX):
            status = registrieren(self.pf, probe, f"{FALSCHER_CODE}{i}")[0]
            self.assertNotEqual(status, 200)
            if status == 429:
                gesperrt = True
                break
        self.assertTrue(gesperrt, f"keine Sperre nach {SPERR_VERSUCHE_MAX} falschen Codes")
        bert = Person("bert", "Bert")
        status, b, _ = registrieren(self.pf, bert, code)
        self.assertEqual(status, 429)
        self.assertFalse(angemeldet(b))
        self.assertEqual(personen_zahl(self.admin), 1)


if __name__ == "__main__":
    unittest.main()
