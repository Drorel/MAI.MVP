"""Faults found in the live Codex check of v0.5.0 (2026-12-24)."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mai import installation
from mai.core.normalizer import touches_mai_files

METHODOLOGY = Path(__file__).resolve().parents[2] / "Methodology"


class ReadTheMethodology(unittest.TestCase):
    """MAI tells the assistant to read these files, so the plain command that reads one must be free.
    A "&" in the folder name "Procedures & Profiles" made MAI refuse it; the installed copy has none."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        self.home = self.base / "home"
        environment = mock.patch.dict(os.environ, {"MAI_HOME": str(self.home)})
        environment.start()
        self.addCleanup(environment.stop)

    def test_every_installed_file_can_be_read_by_a_plain_command(self):
        installation._install_methodology(METHODOLOGY, self.home / "store")
        files = [p for p in (self.home / "store" / "methodology").rglob("*") if p.is_file()]
        self.assertEqual(len(files), len(installation.METHODOLOGY_ARTIFACTS))
        for path in files:
            for command in (f"Get-Content -Raw -LiteralPath '{path}'", f'cat "{path.as_posix()}"'):
                with self.subTest(command):
                    self.assertFalse(touches_mai_files(command, (str(self.home),)))
            with self.subTest(f"delete {path.name}"):
                self.assertTrue(touches_mai_files(f"Remove-Item -LiteralPath '{path}'", (str(self.home),)))

    def test_an_update_from_the_old_folder_name(self):
        from mai import cli
        project = self.base / "project"
        project.mkdir()
        with mock.patch.object(installation, "_stored_name", lambda relative: relative):
            old = cli.install_app(METHODOLOGY)
            project_id = installation.register_project(old, project)
        self.assertTrue((self.home / "store/methodology/Procedures & Profiles").is_dir())
        new = cli.install_app(METHODOLOGY)
        self.assertFalse((self.home / "store/methodology/Procedures & Profiles").exists())
        self.assertNotEqual(new.manifest_id, old.manifest_id)
        binding = json.loads((new.project_dir(project_id) / "binding.json").read_text(encoding="utf-8"))
        self.assertEqual(binding["manifest_id"], new.manifest_id, "the update binds the project again")

    def test_a_project_that_was_away_during_the_update(self):
        """A disconnected drive: the update skips the project, and the next conversation there binds it again."""
        from mai import cli
        project = self.base / "project"
        project.mkdir()
        with mock.patch.object(installation, "_stored_name", lambda relative: relative):
            old = cli.install_app(METHODOLOGY)
            project_id = installation.register_project(old, project, protected_paths=["a.txt"])
        project.rename(self.base / "away")
        new = cli.install_app(METHODOLOGY)
        (self.base / "away").rename(project)

        def bound():
            path = new.project_dir(project_id) / "binding.json"
            return json.loads(path.read_text(encoding="utf-8"))["manifest_id"]

        self.assertEqual(bound(), old.manifest_id)
        found_id, record = installation.find_project(new, str(project))
        self.assertEqual((found_id, record["protected_paths"]), (project_id, ["a.txt"]))
        self.assertEqual(bound(), new.manifest_id)
        # A MAI window that was open during the update still holds the old installation.
        installation.find_project(old, str(project))
        self.assertEqual(bound(), new.manifest_id)
        # A damaged binding must not stop MAI's hooks in the project.
        (new.project_dir(project_id) / "binding.json").write_text("[" * 200000, encoding="utf-8")
        self.assertEqual(installation.find_project(new, str(project))[0], project_id)


if __name__ == "__main__":
    unittest.main()
