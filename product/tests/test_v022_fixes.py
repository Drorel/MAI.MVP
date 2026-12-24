"""v0.2.2: findings of the v0.2.1 test card and its independent review (D-OWN-31)."""
from __future__ import annotations

from mai.core.events import NativeToolEvent
from mai.core.contracts import Reason
from mai.core.normalizer import ShellGitNormalizer, runs_mai_admin
from mai.core.runtime import MethodologyContext
from tests import test_rules

import time
import unittest
from unittest import mock


class AdminCommandTests(unittest.TestCase):
    """Only MAI's own administration commands need the config approval."""

    ORDINARY = (
        "cd C:/Users/x/Documents/MAI-Release-Check && npm install",
        "Get-Content C:/Users/x/Documents/MAI-Test/Install.cmd",
        "cat C:/Users/x/AppData/Local/MAI/installation.json .claude/settings.local.json",
        'python "C:/x/MAI/app/mai_cli.py" status --project . && cat .claude/settings.local.json',
        "python mai_cli.py status; npm install",
        "git -C C:/GitHub/MAI log --oneline -- product/mai/settings.py",
        "grep -rn uninstall C:/GitHub/MAI/product",
        "cd MAI\nnpm install",
        "printf 'MAI blocks install commands by mistake' >> notes.md",
        'Get-ChildItem "MAI"; npm install',
        "python build.py C:/MAI/out && pip install x",
        "python mai_cli.py type2 list",
        "Get-Content C:/x/MAI-Setup/Uninstall-MAI.cmd",
        "grep -n pause 'C:/x y/Install-MAI.cmd'",
        "cd C:/x && git add product/setup/Install-MAI.cmd",
        "git commit -m 'Explain Install-MAI.cmd'",
        "cat product/setup/mai_setup.py product/setup/Add-MAI-Rules.cmd",
        "find . -name Install-MAI.cmd",
        "sed -n 1,5p product/setup/Install-MAI.cmd",
        "test -f setup/Install-MAI.cmd",
        "if (Test-Path ./Install-MAI.cmd) { 1 }",
        "git commit -m 'One\n\nInstall-MAI.cmd shows the rules\n'",
        'c="C:/x/mai_cli.py"; python "$c" status',
    )
    ADMIN = (
        "python C:/mai/app/mai_cli.py uninstall",
        'python -I "C:/x y/MAI/app/mai_cli.py" install --platform claude-code --project .',
        "python mai_cli.py settings --summary off",
        "python mai_cli.py type2 record --report r.md",
        "python mai_cli.py status && python mai_cli.py uninstall",
        'python mai_cli.py "uninstall"',
        "python mai_cli.py --project . uninstall",
        "python mai_cli.py \\\n uninstall",
        "python mai_cli.py `\n uninstall",
        "$c = 'C:/x/mai_cli.py'; python $c uninstall",
        "cp mai_cli.py x.py; python x.py uninstall",
        "python -c \"import subprocess; subprocess.run(['python', 'mai_cli.py', 'uninstall'])\"",
        "python -c \"from mai import cli; cli.main(['uninstall'])\"",
        "python -m mai uninstall",
        "python -m mai.cli uninstall",
        "python \"-m\" \"mai\" uninstall",
        "cd app && python -I -m mai settings",
        "python C:/x/MAI/app/mai uninstall",
        "python C:/x/MAI/app/mai/__main__.py uninstall",
        "python app\\mai\\cli.py uninstall",
        "mai uninstall",
        "python MAI/product/setup/mai_setup.py uninstall --project .",
        "./Uninstall-MAI.cmd --project .",
        "& 'C:/x y/Uninstall-MAI.cmd' --project .",
        "cd C:/x; cmd /c Uninstall-MAI.cmd",
        "cmd.exe /c \"C:/x y/Install-MAI.cmd\"",
        "Start-Process C:/x/Uninstall-MAI.cmd",
        "Start-Process -FilePath 'C:/x y/Uninstall-MAI.cmd'",
        "Invoke-Item C:/x/Uninstall-MAI.cmd",
        'start "" "C:/x/Uninstall-MAI.cmd"',
        'cmd //c "C:/x/Uninstall-MAI.cmd"',
        'cmd /d /s /c "C:/x/Uninstall-MAI.cmd"',
        'cmd /c call "C:/x/Uninstall-MAI.cmd"',
        'bash -c "C:/x/Uninstall-MAI.cmd"',
        'powershell -Command "C:/x/Uninstall-MAI.cmd"',
        'timeout 60 "C:/x/Uninstall-MAI.cmd"',
        'X=1 "C:/x/Uninstall-MAI.cmd"',
        "python -c \"import subprocess; subprocess.run(['C:/x/Uninstall-MAI.cmd'])\"",
        "cat notes.md; C:/x/Uninstall-MAI.cmd",
        "echo $(C:/x/Uninstall-MAI.cmd)",
        'MAI="C:/x/mai_cli.py"\npython "$MAI" uninstall',
        "$mai = 'C:/x/mai_cli.py'\r\npython $mai uninstall",
        "python -mmai uninstall",
        '& "C:/Users/a/Git projects/x/Uninstall-MAI.cmd"',
        '"C:/x/Copy of MAI-Setup/Uninstall-MAI.cmd"',
        'cd x && MAI="C:/x/mai_cli.py"\npython "$MAI" uninstall',
        'local m=C:/x/mai_cli.py\npython "$m" uninstall',
        "[string]$m='C:/x/mai_cli.py'\npython $m uninstall",
        "Get-Item C:/x/Uninstall-MAI.cmd | Invoke-Item",
        "find . -name Uninstall-MAI.cmd -exec {} ;",
        'if (Test-Path "C:/x/Uninstall-MAI.cmd") { cmd /c "C:/x/Uninstall-MAI.cmd" }',
        'if (Test-Path "C:/x/Uninstall-MAI.cmd") { Start-Process "C:/x/Uninstall-MAI.cmd" }',
        "while (Test-Path C:/x/Uninstall-MAI.cmd) { C:/x/Uninstall-MAI.cmd }",
        'm="C:/R&D/mai_cli.py"\npython "$m" uninstall',
        "if true; then ./Uninstall-MAI.cmd; fi",
        "git commit -m \"$(./Uninstall-MAI.cmd)\"",
        "python MAI/product/setup/mai_setup.py rules --project . --file r.md",
        "./Add-MAI-Rules.cmd --project . --file r.md",
        "cd x; ./mai.exe uninstall",
        "python -c \"import runpy; runpy.run_module('mai'); 'uninstall'\"",
    )

    def test_ordinary_commands_pass(self) -> None:
        for command in self.ORDINARY:
            with self.subTest(command):
                self.assertFalse(runs_mai_admin(command))

    def test_long_commands_stay_fast(self) -> None:
        for text in (";(" * 30_000, "(a;b" * 15_000, "\n" * 40_000, "python " * 10_000, "a/" * 30_000,
                     "mai_cli.py " * 6_000, "c=mai_cli.py\n" * 5_000, "Install-MAI.cmd " * 4_000, " " * 60_000):
            with self.subTest(text[:12]):
                began = time.perf_counter()
                runs_mai_admin(text)
                self.assertLess(time.perf_counter() - began, 3)

    def test_admin_commands_are_caught(self) -> None:
        for command in self.ADMIN:
            with self.subTest(command):
                self.assertTrue(runs_mai_admin(command))
                intent = ShellGitNormalizer().normalize(
                    NativeToolEvent("shell", {"command": command, "cwd": "C:/p"}))
                self.assertEqual(intent.action_class, "mai.files")  # banned since v0.3.2 (O3)


class UpgradeTests(unittest.TestCase):
    """A session left open during an upgrade is sent to the installed PM-001, not the removed one."""

    setUp = test_rules.MethodologyReadTests.setUp
    tearDown = test_rules.MethodologyReadTests.tearDown
    event = test_rules.MethodologyReadTests.event
    tool = test_rules.MethodologyReadTests.tool
    start = test_rules.MethodologyReadTests.start

    def upgrade(self):
        new = self.root / "PM-001-Methodology_v19-Approved.md"
        new.write_text("\n".join(f"line {i}" for i in range(1, 321)), encoding="utf-8")
        self.pm.unlink()
        self.runtime.context = lambda _s: MethodologyContext(
            "METHODOLOGY", Reason.ALLOWED, "e" * 64, str(new), 320)
        return new

    def test_change_gate_names_the_new_file_and_accepts_reading_it(self) -> None:
        self.start()
        self.tool("filesystem.read", path=str(self.pm), offset=1, limit=150)
        new = self.upgrade()
        target = str(self.root / "notes.md")
        denied = self.tool("filesystem.write", path=target)
        self.assertEqual((denied.action, denied.detail["path"], denied.detail["lines"]), ("deny", str(new), 320))
        self.tool("filesystem.read", path=str(new), offset=151)
        self.assertEqual(self.tool("filesystem.write", path=target).action, "deny",
                         "lines read in the old version do not count for the new one")
        self.tool("filesystem.read", path=str(new), offset=1, limit=150)
        self.assertEqual(self.tool("filesystem.write", path=target).action, "none")

    def test_stop_gate_names_the_new_file(self) -> None:
        self.start()
        new = self.upgrade()
        response = self.runtime.handle(self.event("stop", reply="Here is the summary."))
        self.assertEqual((response.action, response.detail["path"]), ("block", str(new)))

    def test_finished_read_is_not_asked_again(self) -> None:
        self.start()
        self.tool("filesystem.read", path=str(self.pm))
        self.upgrade()
        self.assertEqual(self.tool("filesystem.write", path=str(self.root / "a.md")).action, "none")


class PythonCommandTests(unittest.TestCase):
    """The assistant is told to run an interpreter that exists on this computer."""

    def command(self, found):
        from mai import assembly
        with mock.patch.object(assembly.shutil, "which", return_value=found):
            return assembly.python_command()

    def test_python_on_path_is_used_by_name(self) -> None:
        self.assertEqual(self.command(r"C:\Python312\python.exe"), "python")

    def test_launcher_only_or_store_placeholder_uses_the_hook_interpreter(self) -> None:
        for found in (None, r"C:\Users\u\AppData\Local\Microsoft\WindowsApps\python.exe"):
            command = self.command(found)
            self.assertTrue(command.lower().endswith((".exe", "python", "python3")) and "/" in command, command)
            intent = ShellGitNormalizer().normalize(NativeToolEvent("shell", {
                "command": f'{command} "C:/x/mai_cli.py" checkpoint "done; tests pass"', "cwd": "C:/p"}))
            self.assertEqual(intent.action_class, "mai.checkpoint")


class DigestRoomTests(unittest.TestCase):
    """The session-start limit drops old checkpoints before it cuts the methodology text."""

    setUp = test_rules.MethodologyReadTests.setUp
    tearDown = test_rules.MethodologyReadTests.tearDown
    event = test_rules.MethodologyReadTests.event

    def context_for(self, base_length: int) -> str:
        with self.runtime.store.transaction() as state:
            self.runtime._continuity(state)["checkpoints"] = [
                {"at": f"day {i}", "summary": f"CP{i} " + "x" * 290} for i in range(1, 6)]
            self.runtime.store.commit(state, {"event": "test"})
        text = "M" * (base_length - 10) + "DIGEST-END"
        self.runtime.context = lambda _s: MethodologyContext(text, Reason.ALLOWED, "d" * 64)
        context = self.runtime.handle(self.event("session_start", source="startup")).context
        self.assertLessEqual(len(context), 9_900)
        return context

    def test_all_checkpoints_when_there_is_room(self) -> None:
        context = self.context_for(7_000)
        self.assertIn("DIGEST-END", context)
        self.assertIn("CP1 ", context)

    def test_oldest_checkpoints_are_dropped_first(self) -> None:
        context = self.context_for(9_000)
        self.assertIn("DIGEST-END", context)
        self.assertNotIn("CP1 ", context)
        self.assertIn("CP5 ", context)
        self.assertNotIn("[truncated by MAI]", context)


if __name__ == "__main__":
    unittest.main()
