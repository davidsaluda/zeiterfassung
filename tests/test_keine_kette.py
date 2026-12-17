# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Hook .claude/hooks/keine_kette.py: echte Ketten schwerer Läufe bleiben blockiert, Namen nur als Text (echo, printf, Heredoc,
Commit-Nachricht, Kommentar) geben keinen Alarm mehr (Fehlalarm 16.12.2026)."""
import importlib.util
import io
import json
import os
import unittest
from unittest import mock

PFAD = os.path.join(os.path.dirname(__file__), "..", ".claude", "hooks", "keine_kette.py")
if not os.path.exists(PFAD):
    raise unittest.SkipTest("nur im Quellprojekt")                                # Hooks fehlen in der Weitergabe-Kopie
_spec = importlib.util.spec_from_file_location("keine_kette", PFAD)
kette = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(kette)

LAUF_A = "py -3.15 tests_laufen.py --schnell"
LAUF_B = "py -3.15 pruef_design.py --nur x"


class EchteKetten(unittest.TestCase):
    """Gegenproben: tatsächlich aufgerufene Läufe zählen weiter."""

    def test_trenner(self):
        for trenner in (" && ", "; ", " || ", " | ", "\n", " & "):
            with self.subTest(trenner=trenner):
                self.assertEqual(kette.arten(LAUF_A + trenner + LAUF_B), ["Tests", "Design"])

    def test_bash_c(self):
        self.assertEqual(kette.arten(f'bash -c "{LAUF_A} && {LAUF_B}"'), ["Tests", "Design"])

    def test_echo_daneben_zaehlt_nicht_mit_aber_lauf_bleibt(self):
        self.assertEqual(kette.arten(f'echo "start pruef_design.py"; {LAUF_A}'), ["Tests"])
        self.assertEqual(kette.arten(f'echo los && {LAUF_A} && {LAUF_B}'), ["Tests", "Design"])

    def test_kommandoersetzung_im_echo_zaehlt(self):
        self.assertEqual(kette.arten(f'echo "$({LAUF_A})"; {LAUF_B}'), ["Tests", "Design"])

    def test_raute_in_anfuehrung_ist_kein_kommentar(self):
        self.assertEqual(kette.arten(f'bash -c "x#y; {LAUF_A}; {LAUF_B}"'), ["Tests", "Design"])

    def test_probe_mit_argumenten(self):
        self.assertEqual(kette.arten("py release.py --ohne-bezug --probe && py -3.15 web_bauen.py"), ["Probe", "Bau"])

    def test_py_m_unittest_ist_kein_commit_text(self):
        self.assertEqual(kette.arten(f"py -m unittest discover -s tests; {LAUF_B}"), ["Tests", "Design"])


class NurText(unittest.TestCase):
    """Fehlalarme: Namen schwerer Läufe nur als Text."""

    def test_echo_und_printf(self):
        self.assertEqual(kette.arten("echo tests_laufen.py und pruef_design.py"), [])
        self.assertEqual(kette.arten("printf '%s\\n' 'tests_laufen.py && web_bauen.py'"), [])
        self.assertEqual(kette.arten('Write-Host "tests_laufen.py; pruef_design.py"'), [])

    def test_heredoc(self):
        self.assertEqual(kette.arten("cat > notiz.md <<'EOF'\nerst tests_laufen.py, dann pruef_design.py\nEOF\ngit add notiz.md"), [])
        self.assertEqual(kette.arten('py - <<EOF\ntext = "unittest discover und alles_bauen.py"\nEOF'), [])

    def test_powershell_here_string(self):
        self.assertEqual(kette.arten("$t = @'\ntests_laufen.py und pruef_design.py\n'@\nSet-Content a.txt $t"), [])

    def test_commit_nachricht(self):
        self.assertEqual(kette.arten('git commit -m "tests_laufen.py und pruef_design.py repariert"'), [])
        self.assertEqual(kette.arten("git -C x commit -q --message='web_bauen.py; tests_laufen.py'"), [])
        self.assertEqual(kette.arten('git commit -m "Design: pruef_design.py" && ' + LAUF_A), ["Tests"])

    def test_kommentar(self):
        self.assertEqual(kette.arten(f"{LAUF_A}  # danach pruef_design.py"), ["Tests"])
        self.assertEqual(kette.arten("# tests_laufen.py && pruef_design.py\ngit status"), [])


class Entscheidung(unittest.TestCase):
    """main: Ablehnung nur bei echter Kette ohne Merker."""

    def lauf(self, befehl: str) -> str:
        """Führt main mit dem Befehl als Hook-Eingabe aus und liefert die Ausgabe."""
        eingabe = io.StringIO(json.dumps({"tool_input": {"command": befehl}}))
        with mock.patch("sys.stdin", eingabe), mock.patch("sys.stdout", new_callable=io.StringIO) as aus:
            self.assertEqual(kette.main(), 0)
        return aus.getvalue()

    def test_kette_abgelehnt(self):
        self.assertIn('"deny"', self.lauf(f"{LAUF_A} && {LAUF_B}"))

    def test_merker_erlaubt(self):
        self.assertEqual(self.lauf(f"{LAUF_A} && {LAUF_B}  # SERIELL_BEGRUENDET:Bau braucht Tests"), "")

    def test_nur_text_erlaubt(self):
        self.assertEqual(self.lauf('git commit -m "tests_laufen.py und pruef_design.py"'), "")


if __name__ == "__main__":
    unittest.main()
