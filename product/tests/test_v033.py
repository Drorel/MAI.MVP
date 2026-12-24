"""v0.3.3 (D-OWN-49, D-OWN-51): MAI brings its own Python; the user's computer needs none.

The package holds Windows' embeddable Python. Setup copies it into MAI's own folder and
installs again on that copy, so hooks, the window and the icon never name the extracted
package, which the user may delete.
"""
from __future__ import annotations

import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PRODUCT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PRODUCT))

from mai import assembly, cli  # noqa: E402
from mai.installation import InstallationError, install_python  # noqa: E402
from mai.window import desktop  # noqa: E402


def _setup_module():
    spec = importlib.util.spec_from_file_location("mai_setup_v033", PRODUCT / "setup" / "mai_setup.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class InstallPythonTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        root = Path(self.temporary.name)
        self.source, self.home = root / "package" / "python", root / "MAI home"
        self.source.mkdir(parents=True)
        (self.source / "python.exe").write_bytes(b"exe")
        (self.source / "python314.zip").write_bytes(b"stdlib")

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_copy_in_mai_folder_named_by_version_and_contents(self) -> None:
        python = install_python(self.source, "3.14.9", self.home)
        self.assertEqual(python.name, "python.exe")
        self.assertEqual(python.parent.parent, self.home / "python")
        self.assertTrue(python.parent.name.startswith("3.14.9-"))
        self.assertEqual((python.parent / "python314.zip").read_bytes(), b"stdlib")

    def test_same_python_is_reused_without_writing(self) -> None:
        first = install_python(self.source, "3.14.9", self.home)
        before = first.stat().st_mtime_ns
        with mock.patch("shutil.copytree", side_effect=AssertionError("copied again")):
            self.assertEqual(install_python(self.source, "3.14.9", self.home), first)
        self.assertEqual(first.stat().st_mtime_ns, before)

    def test_other_python_gets_its_own_folder_and_the_old_one_stays(self) -> None:
        first = install_python(self.source, "3.14.9", self.home)
        (self.source / "python314.zip").write_bytes(b"other stdlib")
        second = install_python(self.source, "3.14.9", self.home)
        self.assertNotEqual(first.parent, second.parent)
        self.assertTrue(first.is_file())  # a hook of a project on a drive not connected now may name it

    def test_damaged_copy_is_replaced(self) -> None:
        python = install_python(self.source, "3.14.9", self.home)
        (python.parent / "python314.zip").write_bytes(b"damaged")
        (python.parent / "python.exe").unlink()
        self.assertEqual(install_python(self.source, "3.14.9", self.home), python)
        self.assertEqual((python.parent / "python314.zip").read_bytes(), b"stdlib")
        self.assertTrue(python.is_file())
        self.assertEqual([p.name for p in (self.home / "python").iterdir()], [python.parent.name])

    @unittest.skipUnless(os.name == "nt", "Windows download mark")
    def test_download_mark_is_not_copied(self) -> None:
        marked = f"{self.source / 'python.exe'}:Zone.Identifier"
        with open(marked, "w", encoding="ascii") as stream:
            stream.write("[ZoneTransfer]\nZoneId=3\n")
        python = install_python(self.source, "3.14.9", self.home)
        self.assertFalse(os.path.exists(f"{python}:Zone.Identifier"))
        self.assertEqual(python.read_bytes(), b"exe")

    def test_package_without_python_is_refused(self) -> None:
        (self.source / "python.exe").unlink()
        with self.assertRaises(InstallationError):
            install_python(self.source, "3.14.9", self.home)


class SetupOnBundledPythonTests(unittest.TestCase):
    """Install-MAI.cmd starts setup on the package's Python; setup goes on from MAI's copy."""

    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.module = _setup_module()
        self.bundled = Path(self.temporary.name) / "MAI" / "python"
        self.bundled.mkdir(parents=True)
        (self.bundled / "python.exe").write_bytes(b"exe")
        self.module.BUNDLED = self.bundled

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_install_continues_on_the_copy_with_the_same_arguments(self) -> None:
        copy = Path(self.temporary.name) / "home" / "python" / "3.14.9-x" / "python.exe"
        with mock.patch.object(self.module.sys, "executable", str(self.bundled / "python.exe")), \
                mock.patch.object(self.module, "install_python", return_value=copy) as installed, \
                mock.patch.object(self.module.subprocess, "run") as run:
            run.return_value.returncode = 0
            self.assertEqual(self.module.main(["install", "--project", "x", "--platform", "codex"]), 0)
        self.assertEqual(installed.call_args.args[0], self.bundled)
        argv = run.call_args.args[0]
        self.assertEqual(argv[:2], [str(copy), "-I"])
        self.assertEqual(Path(argv[2]).name, "mai_setup.py")
        self.assertEqual(argv[3:], ["install", "--project", "x", "--platform", "codex"])

    def test_failed_copy_installs_nothing(self) -> None:
        with mock.patch.object(self.module.sys, "executable", str(self.bundled / "python.exe")), \
                mock.patch.object(self.module, "install_python", side_effect=OSError("disk full")), \
                mock.patch.object(self.module.subprocess, "run") as run, \
                mock.patch("builtins.print"):
            self.assertEqual(self.module.main(["install", "--no-window"]), 2)
        run.assert_not_called()

    def test_other_python_and_uninstall_run_here(self) -> None:
        self.assertFalse(self.module.runs_on_bundled_python())  # the tests' own Python
        with mock.patch.object(self.module.sys, "executable", str(self.bundled / "python.exe")):
            self.assertTrue(self.module.runs_on_bundled_python())
            with mock.patch.object(self.module, "uninstall", return_value=0) as removed, \
                    mock.patch.object(self.module, "install_python") as installed, \
                    mock.patch("builtins.print"):
                self.assertEqual(self.module.main(["uninstall"]), 0)
        removed.assert_called_once()
        installed.assert_not_called()


class CommandsNameMaisPythonTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.home = Path(self.temporary.name) / "MAI home"
        self.python = self.home / "python" / "3.14.9-abc" / "python.exe"
        self.python.parent.mkdir(parents=True)
        self.python.write_bytes(b"exe")
        self.env = mock.patch.dict(os.environ, {"MAI_HOME": str(self.home)})
        self.env.start()

    def tearDown(self) -> None:
        self.env.stop()
        self.temporary.cleanup()

    def test_checkpoint_uses_mais_python_even_with_python_on_path(self) -> None:
        with mock.patch.object(cli, "_python", return_value=self.python), \
                mock.patch.object(assembly.shutil, "which", return_value=r"C:\Python39\python.exe"):
            self.assertEqual(assembly.python_command(), cli._no_spaces(self.python))

    @unittest.skipUnless(os.name == "nt", "Windows short names")
    def test_short_name_of_mais_python_is_recognized(self) -> None:
        import ctypes
        buffer = ctypes.create_unicode_buffer(1024)
        spaced = self.home / "python" / "3.14.9-abc" / "python.exe"
        os.environ["MAI_HOME"] = str(self.home)
        if " " not in str(spaced) or not ctypes.windll.kernel32.GetShortPathNameW(str(spaced), buffer, 1024) \
                or " " in buffer.value:
            self.skipTest("no 8.3 short names on this volume")
        with mock.patch.object(cli, "_python", return_value=Path(buffer.value)), \
                mock.patch.object(assembly.shutil, "which", return_value=r"C:\Python39\python.exe"):
            self.assertEqual(assembly.python_command(), cli._no_spaces(Path(buffer.value)))

    def test_other_python_keeps_the_v032_choice(self) -> None:
        elsewhere = Path(self.temporary.name) / "Python314" / "python.exe"
        with mock.patch.object(cli, "_python", return_value=elsewhere), \
                mock.patch.object(assembly.shutil, "which", return_value=r"C:\Python314\python.exe"):
            self.assertEqual(assembly.python_command(), "python")


class FolderWindowTests(unittest.TestCase):
    def test_folder_window_needs_no_tkinter(self) -> None:
        self.assertNotIn("tkinter", desktop._CHOOSE_FOLDER)
        compile(desktop._CHOOSE_FOLDER, "choose_folder", "exec")


if __name__ == "__main__":
    unittest.main()
