# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Prüft Ed25519-Signaturen (RFC 8032) der Update-Pakete (update.py, Entscheidung des Entwicklers 08.12.2026, E2).

Rechnet mit OpenSSL per ctypes wie aes.py, lädt die Bibliothek aber nur von festen Orten (aes._mitgeliefert), nie über den Suchpfad:
Eine untergeschobene libcrypto könnte sonst jede Signatur gültig nennen. Vor jeder Prüfung läuft der Selbsttest mit einem Gut- und einem
Falschfall. Es entsteht keine Verbindung. Fehlt OpenSSL oder eine der Funktionen, meldet verfuegbar() False: Dann installiert die App nichts
selbst, es bleibt beim Link."""
import ctypes

from daten import aes, protokoll

ED25519 = 1087                                             # EVP_PKEY_ED25519 (NID)
LAENGE_SCHLUESSEL, LAENGE_SIG = 32, 64
_FUNKTIONEN = ("EVP_PKEY_new_raw_public_key", "EVP_PKEY_free", "EVP_MD_CTX_new", "EVP_MD_CTX_free", "EVP_DigestVerifyInit", "EVP_DigestVerify")
# RFC 8032, Abschnitt 7.1, Testfall 1: leere Nachricht
_TEST_OEFFENTLICH = "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a"
_TEST_SIG = ("e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065"
             "224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b")
_TEST_FALSCH = b"x"                                        # Nachricht, zu der die Testsignatur nicht passt
SELBSTTEST_FEHLT = "Update: Selbsttest der Signaturprüfung fehlgeschlagen, Paket abgelehnt"


def _einrichten(lib):
    """Legt Rückgabe- und Argumenttypen der genutzten OpenSSL-Funktionen fest (ctypes). Gibt die Bibliothek zurück."""
    zeiger, zahl, groesse = ctypes.c_void_p, ctypes.c_int, ctypes.c_size_t
    lib.EVP_PKEY_new_raw_public_key.restype, lib.EVP_PKEY_new_raw_public_key.argtypes = zeiger, [zahl, zeiger, ctypes.c_char_p, groesse]
    lib.EVP_PKEY_free.restype, lib.EVP_PKEY_free.argtypes = None, [zeiger]
    lib.EVP_MD_CTX_new.restype, lib.EVP_MD_CTX_new.argtypes = zeiger, []
    lib.EVP_MD_CTX_free.restype, lib.EVP_MD_CTX_free.argtypes = None, [zeiger]
    lib.EVP_DigestVerifyInit.restype, lib.EVP_DigestVerifyInit.argtypes = zahl, [zeiger, zeiger, zeiger, zeiger, zeiger]
    lib.EVP_DigestVerify.restype, lib.EVP_DigestVerify.argtypes = zahl, [zeiger, ctypes.c_char_p, groesse, ctypes.c_char_p, groesse]
    return lib


_lib = aes._laden(_FUNKTIONEN, _einrichten, aes._mitgeliefert)


def verfuegbar() -> bool:
    """Kann dieses Gerät Ed25519-Signaturen prüfen?"""
    return _lib is not None


def pruefen(oeffentlich: bytes, sig: bytes, nachricht: bytes) -> bool:
    """True nur, wenn sig (64 Byte) eine gültige Ed25519-Signatur von nachricht zum öffentlichen Schlüssel (32 Byte) ist.
    False bei jeder anderen Lage: falsche Typen oder Längen, OpenSSL fehlt, OpenSSL meldet einen Fehler, der Selbsttest schlägt fehl (dann mit
    Eintrag im Protokoll)."""
    if _lib is None or not all(isinstance(x, bytes) for x in (oeffentlich, sig, nachricht)):
        return False
    if not selbsttest():
        protokoll.melden(SELBSTTEST_FEHLT, SELBSTTEST_FEHLT)
        return False
    return _rechnen(oeffentlich, sig, nachricht)


def _rechnen(oeffentlich: bytes, sig: bytes, nachricht: bytes) -> bool:
    """Die eigentliche Ed25519-Prüfung mit OpenSSL, ohne Selbsttest. True nur bei gültiger Signatur und passenden Längen."""
    if _lib is None or len(oeffentlich) != LAENGE_SCHLUESSEL or len(sig) != LAENGE_SIG:
        return False
    schluessel = _lib.EVP_PKEY_new_raw_public_key(ED25519, None, oeffentlich, LAENGE_SCHLUESSEL)
    if not schluessel:
        return False
    ctx = _lib.EVP_MD_CTX_new()
    try:
        return bool(ctx) and _lib.EVP_DigestVerifyInit(ctx, None, None, None, schluessel) == 1 \
            and _lib.EVP_DigestVerify(ctx, sig, LAENGE_SIG, nachricht, len(nachricht)) == 1
    finally:
        _lib.EVP_MD_CTX_free(ctx)
        _lib.EVP_PKEY_free(schluessel)


def selbsttest() -> bool:
    """Prüft RFC 8032 Testfall 1 nach (muss gültig sein) und dieselbe Signatur zu einer anderen Nachricht (muss ungültig sein).
    So zeigt jede Fassung, ob ihr Ed25519 richtig rechnet, und eine Bibliothek, die alles gültig nennt, fällt auf."""
    schluessel, sig = bytes.fromhex(_TEST_OEFFENTLICH), bytes.fromhex(_TEST_SIG)
    return _rechnen(schluessel, sig, b"") and not _rechnen(schluessel, sig, _TEST_FALSCH)
