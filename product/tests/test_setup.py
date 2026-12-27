"""The guided setup of the distribution package (D-OWN-30)."""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PRODUCT = Path(__file__).resolve().parents[1]
SETUP = PRODUCT / "setup" / "mai_setup.py"


def _module():
    spec = importlib.util.spec_from_file_location("mai_setup", SETUP)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class PythonCheckTests(unittest.TestCase):
    def test_supported_python_passes(self) -> None:
        self.assertIsNone(_module().python_problem((3, 10, 0), r"C:\Python310"))

    def test_old_and_store_python_are_refused(self) -> None:
        problem = _module().python_problem
        self.assertIn("3.10", problem((3, 9, 13), r"C:\Python39"))
        store = r"C:\Program Files\WindowsApps\PythonSoftwareFoundation.Python.3.12_3.12.2800.0_x64__qbz5n2kfra8p0"
        self.assertIn("Microsoft Store", problem((3, 12, 0), store))


class GuidedSetupTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        root = Path(self.temporary.name)
        self.home = root / "MAI"
        self.project = root / "פרויקט בדיקה"
        self.project.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
        self.env["MAI_HOME"] = str(self.home)

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def run_setup(self, *args: str, answers: str = "") -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, "-I", str(SETUP), *args], input=answers.encode("utf-8"),
                              capture_output=True, env=self.env, timeout=60)

    def hooks(self, name: str) -> bool:
        path = self.project / name
        return path.exists() and "mai_cli.py" in path.read_text(encoding="utf-8")

    def test_install_then_choose_what_to_remove(self) -> None:
        done = self.run_setup("install", "--project", str(self.project), answers="\n")
        out = done.stdout.decode("utf-8")
        self.assertEqual(done.returncode, 0, out + done.stderr.decode("utf-8"))
        self.assertIn("its methodology is verified", out)
        self.assertTrue(self.hooks(".claude/settings.local.json"))
        self.assertFalse(self.hooks(".codex/hooks.json"))
        kept = self.run_setup("uninstall", answers="\n")
        self.assertIn("Nothing was removed", kept.stdout.decode("utf-8"))
        self.assertTrue(self.hooks(".claude/settings.local.json"))
        removed = self.run_setup("uninstall", answers="1\nyes\n").stdout.decode("utf-8")
        self.assertFalse(self.hooks(".claude/settings.local.json"), removed)
        self.assertIn(str(self.home), removed)

    def test_both_platforms_are_installed_and_removed(self) -> None:
        self.assertEqual(self.run_setup("install", "--project", str(self.project), "--platform", "both").returncode, 0)
        self.assertTrue(self.hooks(".claude/settings.local.json") and self.hooks(".codex/hooks.json"))
        self.assertFalse((self.project / ".agents").exists())  # both = Claude and Codex, never Gemini
        self.assertEqual(self.run_setup("uninstall", "--project", str(self.project)).returncode, 0)
        self.assertFalse(self.hooks(".claude/settings.local.json") or self.hooks(".codex/hooks.json"))

    def test_mai_itself_is_installed_without_a_project(self) -> None:
        for _ in range(2):  # the second time is an update
            done = self.run_setup("install", "--no-window")
            out = done.stdout.decode("utf-8")
            self.assertEqual(done.returncode, 0, out + done.stderr.decode("utf-8"))
            self.assertIn("is installed", out)
            self.assertNotIn("icon", out)  # a test home makes none
        self.assertTrue((self.home / "app" / "mai" / "window" / "page.html").is_file())
        self.assertTrue((self.home / "app" / "mai" / "window" / "mai.ico").is_file())
        self.assertFalse((self.project / ".claude").exists())

    def test_mai_without_projects_can_be_removed(self) -> None:
        self.assertNotIn(str(self.home), self.run_setup("uninstall").stdout.decode("utf-8"), "nothing is installed")
        self.run_setup("install", "--no-window")
        done = self.run_setup("uninstall")
        out = done.stdout.decode("utf-8")
        self.assertEqual(done.returncode, 0)
        self.assertIn(str(self.home), out)
        self.assertNotIn("Nothing was removed", out)

    def test_installation_shows_what_mai_enforces(self) -> None:
        done = self.run_setup("install", "--project", str(self.project), "--platform", "claude-code")
        out = done.stdout.decode("utf-8")
        self.assertIn("Nothing goes out without you", out)
        self.assertIn("None yet", out)
        self.assertIn("trust the folder", out)
        self.assertIn("not a lock", out)
        self.assertNotIn("Project id", out)  # technical detail stays out of the way

    def test_one_damaged_app_does_not_keep_mai_in_the_other(self) -> None:
        self.run_setup("install", "--project", str(self.project), "--platform", "both")
        path = self.project / ".claude" / "settings.local.json"
        path.write_text(path.read_text(encoding="utf-8") + "}", encoding="utf-8")
        self.assertEqual(self.run_setup("uninstall", "--project", str(self.project)).returncode, 2)
        self.assertFalse(self.hooks(".codex/hooks.json"))

    def test_removal_is_careful_when_a_record_is_damaged(self) -> None:
        self.run_setup("install", "--project", str(self.project), "--platform", "claude-code")
        record = next((self.home / "projects").glob("*/project.json"))
        record.write_text("{", encoding="utf-8")
        out = self.run_setup("uninstall", answers="\n").stdout.decode("utf-8")
        self.assertIn("MAI may still be active in another project", out)
        self.assertIn("saved conversation summaries", out)
        self.assertNotIn("MAI is not active in any project", out)
        self.assertNotIn("No project found on this computer uses MAI now", out)
        self.assertTrue(self.hooks(".claude/settings.local.json"))

    def test_damaged_settings_file_is_reported(self) -> None:
        self.run_setup("install", "--project", str(self.project), "--platform", "claude-code")
        path = self.project / ".claude" / "settings.local.json"
        path.write_text(path.read_text(encoding="utf-8") + "}", encoding="utf-8")
        done = self.run_setup("uninstall", "--project", str(self.project))
        self.assertEqual(done.returncode, 2)
        self.assertIn("not valid JSON", done.stderr.decode("utf-8"))

    def test_missing_folder_and_bad_answer_install_nothing(self) -> None:
        self.assertEqual(self.run_setup("install", "--project", str(self.project / "none")).returncode, 2)
        self.assertEqual(self.run_setup("install", "--project", str(self.project), answers="7\n").returncode, 2)
        self.assertFalse(self.home.exists())


if __name__ == "__main__":
    unittest.main()
