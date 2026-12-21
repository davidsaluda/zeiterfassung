# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Einmal-Token für den Fenster-Aufruf der Desktop-Fassung (Fund 8, 16.12.2026). Eigenes kleines Modul: Der zweite Start der Desktop-Fassung bildet
einen Token, ohne die Module des Dienstes zu laden (bleibt schnell); der Dienst (server._zugang_pruefen) löst ihn ein."""
import hashlib
import hmac
import secrets
import threading
import time

EINMAL_DAUER = 120                                         # Sekunden: so lange gilt ein Token (der Browser startet in der Zeit sicher), danach verfallen
_EINMAL_SCHLOSS = threading.Lock()
_einmal_benutzt = {}                                       # eingelöste Token -> Ablauf (time.time); abgelaufene fallen beim nächsten Einlösen weg


def einmal_token(geheimnis: str) -> str:
    """Einmal-Token für den Fenster-Aufruf der Desktop-Fassung (Fund 8, 16.12.2026): Zeit, Zufall und HMAC mit dem Zugangsgeheimnis. So steht das
    Geheimnis nie in der Befehlszeile des Browsers; auch ein zweiter Start (anderer Prozess, kennt das Geheimnis aus laeuft.json) kann einen bilden.
    Gilt EINMAL_DAUER Sekunden und nur einmal (einmal_einloesen)."""
    teil = f"{int(time.time()):x}.{secrets.token_hex(16)}"
    return f"{teil}.{_einmal_pruefwert(geheimnis, teil)}"


def _einmal_pruefwert(geheimnis: str, teil: str) -> str:
    """HMAC-SHA256 von teil mit dem Zugangsgeheimnis als Hex."""
    return hmac.new(geheimnis.encode(), teil.encode(), hashlib.sha256).hexdigest()


def einmal_einloesen(geheimnis: str, token: str) -> bool:
    """Gilt der Einmal-Token (einmal_token) für dieses Geheimnis, ist er jünger als EINMAL_DAUER und noch nicht eingelöst? Dann gilt er ab jetzt als
    eingelöst -> True. Sonst False (auch für Unlesbares)."""
    zeit, _, rest = token.partition(".")
    zufall, _, pruefwert = rest.partition(".")
    try:
        alter = time.time() - int(zeit, 16)
    except (ValueError, OverflowError):                    # OverflowError: eine Zeit mit hunderten Hex-Stellen passt nicht in float
        return False
    if not (zufall and 0 <= alter <= EINMAL_DAUER and token.isascii() and hmac.compare_digest(_einmal_pruefwert(geheimnis, f"{zeit}.{zufall}"), pruefwert)):
        return False
    with _EINMAL_SCHLOSS:
        jetzt = time.time()
        for alt in [t for t, bis in _einmal_benutzt.items() if bis < jetzt]:
            del _einmal_benutzt[alt]
        if token in _einmal_benutzt:
            return False
        _einmal_benutzt[token] = jetzt + EINMAL_DAUER
        return True
