# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Quelltext des Webdienstes für Tests, die Texte im Code suchen: server.py, die Dienst-Dateien und alle app/routen_*.py
(seit dem Schnitt von server.py in Runde 1.4 stehen die Routen nicht mehr in einer Datei)."""
import os

APP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app")
DIENSTE = ("server", "routen.eingabe", "routen.anschluesse", "routen.kopplung", "routen.ziele")
ROUTEN_PRAEFIX = "routen_"


def namen() -> list:
    """Modulnamen des Webdienstes: server, die Dienst-Dateien, dann alle routen_*.py (sortiert)."""
    routen = sorted("routen." + n[:-3] for n in os.listdir(os.path.join(APP, "routen")) if n.startswith(ROUTEN_PRAEFIX) and n.endswith(".py"))
    return list(DIENSTE) + routen


def text(name: str) -> str:
    """Quelltext einer Datei des Webdienstes (Name ohne .py)."""
    with open(os.path.join(APP, *name.split(".")) + ".py", encoding="utf-8") as datei:
        return datei.read()


def einzeln() -> dict:
    """Name -> Quelltext für jede Datei des Webdienstes."""
    return {name: text(name) for name in namen()}


def alle() -> str:
    """Quelltext aller Dateien des Webdienstes, verkettet (Reihenfolge wie namen())."""
    return "\n".join(einzeln().values())
