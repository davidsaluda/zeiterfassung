# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Version, Urheberhinweis und Fußzeilentexte für App und Exportdateien (an einer Stelle pflegen)."""
# Bis zum Release trägt jeder Stand dieselbe Prüfversion: Tests, Design und Prüf-Zustände hängen so nie an einer Uhrzeit (Plan 8a, Entscheidung
# des Entwicklers 01.12.2026). Nur ASCII, weil sie in Adressen (?v=), im Kopf X-Version und im ETag steht.
PRUEFVERSION = "pruefversion"
PRUEFVERSION_TEXT = "Prüfversion (vor dem Release)"   # so zeigen App und Exporte die Prüfversion (gleich in app/web/grundlage.js)
VERSION = "20261228.0540"               # bis zum Release PRUEFVERSION; release.py stempelt vor dem Bau die echte Uhrzeit (JJJJMMTT.HHMM, version_setzen.py)
VERSIONSNAME = "1.1"                   # Anzeigename des Release (Entscheidung des Entwicklers 26.12.2026): nur Anzeige vor dem Stempel, nie Vergleich, Tag oder Dateiname
VEROEFFENTLICHT = "20261228.0540"      # zuletzt gestempelte Version (JJJJMMTT.HHMM): die nennen die Anleitungen, setzt version_setzen.py
HINWEIS = "© 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic)."   # Kopfzeile jeder Skript-Datei (tests/test_urheber.py)


def mit_namen(text: str) -> str:
    """Der Anzeigename vor dem Stempel: „1.1 20261228.0300“ (ohne Klammern, Entscheidung des Entwicklers 27.12.2026)."""
    return f"{VERSIONSNAME} {text}"


def version_text(version: str) -> str:
    """Anzeige einer Version: PRUEFVERSION_TEXT für die Prüfversion, sonst die Nummer; die eigene Version (VERSION) trägt davor VERSIONSNAME."""
    text = PRUEFVERSION_TEXT if version == PRUEFVERSION else version
    return mit_namen(text) if version == VERSION else text


# Exporte nennen nur App und Version: © und KI-Hinweis stehen sichtbar nur in Hilfe und Datenschutz (Entscheidung des Entwicklers 24.11.2026)
FUSS = f"Zeiterfassung · Version {version_text(VERSION)}"       # Seitenfuß von PDF, Word, Writer, Excel und Calc
VERMERK = f"Zeiterfassung Version {version_text(VERSION)}"      # letzte Zeile von CSV und Tabellen
