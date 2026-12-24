"""The help folder: the check tells the truth, and the guide uses the product's own words.

    python -X utf8 -m unittest discover -s help/tests
"""
import html
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HELP = Path(__file__).resolve().parents[1]
PRODUCT = HELP.parent / "product"
sys.path.insert(0, str(PRODUCT))

from mai import __version__, cli  # noqa: E402
from mai.rules_page import TEXT  # noqa: E402


class Check(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.home = Path(self.temporary.name).resolve() / "MAI"
        self.project = Path(self.temporary.name).resolve() / "הפרויקט שלי"
        self.project.mkdir()
        # The user-level Claude hook (v0.3.2) goes to a scratch settings folder, never the real one.
        for name, value in (("MAI_HOME", self.home), ("CLAUDE_CONFIG_DIR", Path(self.temporary.name) / "claude"),
                            ("MAI_GEMINI_DIR", Path(self.temporary.name) / "gemini")):
            old = os.environ.get(name)
            os.environ[name] = str(value)
            self.addCleanup(lambda name=name, old=old: os.environ.pop(name) if old is None else os.environ.update({name: old}))

    def add(self, *platforms: str) -> None:
        cli.enable_project(cli.install_app(HELP.parent / "Methodology"), list(platforms or ("claude-code",)), self.project)

    def check(self, *args: object) -> tuple[int, str]:
        done = subprocess.run([sys.executable, "-I", str(HELP / "check_mai.py"), *map(str, args)],
                              capture_output=True, env=os.environ.copy(), timeout=60)
        self.assertEqual(done.stderr, b"")
        return done.returncode, done.stdout.decode("utf-8")

    def hook(self, name: str, **more: object) -> None:
        cli.run_hook("claude-code", json.dumps({"hook_event_name": name, "session_id": "s", "cwd": str(self.project),
                                                "transcript_path": "t", **more}).encode())

    def test_not_installed(self) -> None:
        code, out = self.check()
        self.assertEqual(code, 1)
        self.assertIn("MAI is not installed", out)

    def test_added_but_never_ran(self) -> None:
        self.add("claude-code", "codex")
        code, out = self.check(self.project)
        self.assertEqual(code, 1)
        self.assertIn("MAI has not run in Claude in this project yet", out)
        self.assertIn("MAI has not run in Codex in this project yet", out)
        self.assertIn("/hooks", out)
        self.assertIn("Claude: MAI is set up", out)
        self.assertIn("Codex: MAI is set up", out)
        self.assertIn("Methodology: verified", out)

    def test_gemini_antigravity(self) -> None:
        self.add("antigravity")
        code, out = self.check(self.project)
        self.assertIn("Gemini (Antigravity): MAI is set up", out)
        self.assertIn("MAI has not run in Gemini (Antigravity) in this project yet", out)
        cli.run_hook("antigravity", json.dumps({"hookEventName": "SessionStart", "conversationId": "c",
                                                "cwd": str(self.project)}).encode())
        code, out = self.check(self.project)
        self.assertNotIn("has not run in Gemini", out)
        self.assertNotIn("part of MAI is missing", out)

    def test_healthy_project_rules_and_stops(self) -> None:
        self.add()
        rules = self.project / ".mai" / "Project-Rules.md"
        rules.parent.mkdir()
        rules.write_text("## MY-001 — הצעד הבא\n\n**Required Application:** x\n\n**Enforcement:**\n- When: reply\n"
                         "- Action: correct\n- Unless: next step\n", encoding="utf-8")
        self.hook("SessionStart", source="startup")
        self.hook("UserPromptSubmit", prompt="hello")
        self.hook("PreToolUse", tool_name="Bash", tool_use_id="1", tool_input={"command": "git " + "push"})
        code, out = self.check(str(self.project) + '\\"')
        self.assertEqual(code, 0, out)
        self.assertIn("MY-001 - הצעד הבא: Checked in every reply", out)
        self.assertTrue("approval line [git.publish]" in out or "read PM-001 first [git.publish]" in out, out)
        self.assertIn("No problem found.", out)

    def test_what_is_broken_is_named(self) -> None:
        self.add()
        self.hook("SessionStart", source="startup")
        settings = self.project / ".claude" / "settings.local.json"
        good = settings.read_text(encoding="utf-8")
        settings.write_text(good.replace("python.exe", "gone.exe"), encoding="utf-8")
        self.assertIn("a file that is gone (Python)", self.check(self.project)[1])
        settings.write_text("{", encoding="utf-8")
        self.assertIn("settings file cannot be read", self.check(self.project)[1])
        settings.write_text(good, encoding="utf-8")
        (self.project / ".mai").mkdir()
        (self.project / ".mai" / "Project-Rules.md").write_text(
            "## A-1 — One\n\n**Enforcement:**\n- Action: nonsense\n", encoding="utf-8")
        self.assertIn("PROBLEM: not active:", self.check(self.project)[1])
        next((self.home / "store" / "methodology").rglob("PM-001-*.md")).write_text("changed", encoding="utf-8")
        self.assertIn("the methodology did not pass its check", self.check(self.project)[1])

    def test_a_folder_inside_the_project(self) -> None:
        # Checked live on 2026-12-17: Claude on Windows does not load MAI's hooks from the folder above.
        self.add()
        self.hook("SessionStart", source="startup")
        (self.project / "inside").mkdir()
        self.assertIn("a folder inside the project", self.check(self.project / "inside")[1])

    def broken(self, expected: str, *args: object) -> str:
        code, out = self.check(*args)
        self.assertEqual(code, 1, out)
        self.assertIn("PROBLEM: " + expected, out)
        self.assertNotIn("No problem found", out)
        return out

    def test_a_dead_mai_is_never_called_healthy(self) -> None:
        self.add()
        self.hook("SessionStart", source="startup")
        self.assertEqual(self.check()[0], 0)
        app, record = self.home / "app", next((self.home / "projects").glob("*/project.json"))
        marker = record.parent / "state" / "pending-commit.json"
        for path, text, expected in (
                (app / "mai" / "adapters" / "claude_code.py", "damaged(", "MAI's program does not start"),
                (app / "mai" / "cli.py", None, "MAI's program does not start"),
                (app / "mai_cli.py", "", "MAI's program files are damaged"),
                (app / "mai" / "rules_page.py", None, "MAI's program files are damaged"),
                (marker, "{", "MAI's record of this project is damaged"),
                (marker, '{"state_version": 999}', "MAI's record of this project is damaged"),
                (record, "{", "a project record is damaged"),
                (record, "[]", "a project record is damaged"),
                (record, json.dumps({"project_root": 5, "project_id": record.parent.name}), "a project record is damaged"),
                (record, json.dumps({"project_root": str(self.project)}), "a project record is damaged"),
                (self.home / "installation.json", "[" * 100000, "the installation record of MAI is damaged")):
            with self.subTest(file=path.name, text=(text or "gone")[:20]):
                before = path.read_bytes() if path.exists() else None
                path.unlink(missing_ok=True) if text is None else path.write_text(text, encoding="utf-8")
                self.broken(expected)
                path.unlink(missing_ok=True) if before is None else path.write_bytes(before)
        self.assertEqual(self.check()[0], 0)

    def test_an_error_after_the_last_run(self) -> None:
        self.add()
        self.hook("SessionStart", source="startup")
        log = self.home / "logs" / "hook-errors.log"
        log.parent.mkdir(exist_ok=True)
        log.write_text("2020-01-01T00:00:00Z claude-code stop: old\n", encoding="utf-8")
        self.assertEqual(self.check()[0], 0)
        log.write_text("2020-01-01T00:00:00Z old\n2090-01-01T00:00:00Z claude-code stop: new\nTraceback\n", encoding="utf-8")
        self.broken("the last thing MAI recorded is an error")
        log.write_text("2090-01-01T00:00:00Z window save-rule: PermissionError\n", encoding="utf-8")
        self.assertEqual(self.check()[0], 0)

    def test_an_error_of_another_project_that_works_again(self) -> None:
        self.add()
        self.hook("SessionStart", source="startup")
        first = self.project
        os.utime(next(self.home.rglob("evidence.jsonl")), (1_600_000_000, 1_600_000_000))
        self.project = first.with_name("second")
        self.project.mkdir()
        self.add()
        log = self.home / "logs" / "hook-errors.log"
        log.parent.mkdir(exist_ok=True)
        log.write_text("2024-01-01T00:00:00Z claude-code stop: solved\n", encoding="utf-8")
        self.hook("SessionStart", source="startup")
        code, out = self.check(first)
        self.assertEqual(code, 0, out)

    def test_a_project_inside_a_project(self) -> None:
        self.add()
        self.hook("SessionStart", source="startup")
        outer, self.project = self.project, self.project / "inner"
        self.project.mkdir()
        self.add()
        self.hook("SessionStart", source="startup")
        code, out = self.check(self.project)
        self.assertEqual(code, 0, out)
        self.assertEqual(out.count("\nProject "), 1)
        self.assertEqual(self.check(outer)[0], 0)

    @unittest.skipUnless(os.name == "nt", "Windows only")
    def test_a_file_that_another_program_holds(self) -> None:
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL("kernel32")
        kernel.CreateFileW.restype = wintypes.HANDLE
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        self.add()
        self.hook("SessionStart", source="startup")
        for path, expected in ((self.home / "app" / "mai" / "settings.py", "a program file of MAI cannot be read"),
                               (next(self.home.rglob("evidence.jsonl")), "MAI's records of this project are not accessible now")):
            handle = kernel.CreateFileW(str(path), 0x80000000, 0, None, 3, 0, None)  # no sharing
            try:
                self.broken(expected)
            finally:
                kernel.CloseHandle(handle)
        self.assertEqual(self.check()[0], 0)

    def test_a_hook_command_written_by_hand(self) -> None:
        self.add()
        self.hook("SessionStart", source="startup")
        settings = self.project / ".claude" / "settings.local.json"
        command = cli._command(cli.Installation.load(), "claude-code")
        for start in ("python -I", "py -3 -I"):
            text = settings.read_text(encoding="utf-8")
            settings.write_text(text.replace(json.dumps(command)[1:-1], start + json.dumps(command)[1:-1].split(" -I")[1]), encoding="utf-8")
            code, out = self.check()
            settings.write_text(text, encoding="utf-8")
            self.assertEqual(code, 0, out)
            self.assertIn("a command that MAI did not write", out)

    def test_odd_records_do_not_stop_the_check(self) -> None:
        self.add()
        self.hook("SessionStart", source="startup")
        evidence = next(self.home.rglob("evidence.jsonl"))
        with open(evidence, "a", encoding="utf-8") as stream:
            stream.write('5\n{"rules": 5, "intents": 7, "message_class": []}\nnot json\n'
                         '{"message_class": "rule-denied", "intents": 7}\n')
        code, out = self.check()
        self.assertEqual(code, 0, out)
        self.assertIn("a rule of the user blocked an action", out)
        evidence.unlink()
        evidence.write_bytes(b'')
        self.broken("MAI has not run in Claude")
        evidence.unlink()
        evidence.mkdir()
        (self.home / "logs" / "hook-errors.log").mkdir(parents=True)
        self.broken("MAI's records of this project are not accessible now")

    def test_removed_from_the_only_project(self) -> None:
        self.add()
        (self.project / ".claude" / "settings.local.json").unlink()
        self.broken("MAI is not active in any project")

    def test_one_app_does_not_hide_the_other(self) -> None:
        self.add("claude-code", "codex")
        self.hook("SessionStart", source="startup")
        out = self.broken("MAI has not run in Codex in this project yet")
        self.assertNotIn("has not run in Claude", out)

    def test_hooks_switched_off(self) -> None:
        self.add()
        self.hook("SessionStart", source="startup")
        (self.project / ".claude" / "settings.json").write_text('{"disableAllHooks": true}', encoding="utf-8")
        self.broken("all hooks are switched off")

    def test_folder_without_mai(self) -> None:
        self.add()
        other = self.project.with_name("other")
        other.mkdir()
        code, out = self.check(other)
        self.assertEqual(code, 1)
        self.assertIn("MAI is not active for this folder", out)
        self.assertIn("there is no such folder", self.check(self.project / "missing")[1])

    def test_it_changes_nothing(self) -> None:
        self.add()
        self.hook("SessionStart", source="startup")

        def files() -> dict:
            return {p: p.read_bytes() for p in Path(self.temporary.name).rglob("*") if p.is_file()}

        before = files()
        self.check()
        self.assertEqual(files(), before)


class Guide(unittest.TestCase):
    """A guide that names a button which is not there sends the user looking for it."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.page = (PRODUCT / "mai" / "window" / "page.html").read_text(encoding="utf-8")
        cls.notices = "".join(p.read_text(encoding="utf-8") for p in (PRODUCT / "mai" / "adapters").glob("*.py"))
        cls.he, cls.en = ((HELP / f"Guide-{x}.html").read_text(encoding="utf-8") for x in ("HE", "EN"))

    @staticmethod
    def rows(text: str, anchor: str) -> list[list[str]]:
        part = text.split(f'id="{anchor}"')[1].split("<h2")[0]
        return [[html.unescape(re.sub(r"<[^>]+>", "", c)).strip() for c in re.findall(r"<td>(.*?)</td>", row, re.S)]
                for row in re.findall(r"<tr>(.*?)</tr>", part, re.S)]

    def test_version(self) -> None:
        for text in (self.he, self.en, *((HELP / n).read_text(encoding="utf-8") for n in ("AGENTS.md", "START-HERE.txt", "check_mai.py"))):
            self.assertIn(__version__, text)

    def test_rule_kinds_and_fields_are_the_windows_own(self) -> None:
        for text in (self.he, self.en):
            rows = [r for r in self.rows(text, "rules") if len(r) == 2]
            self.assertGreater(len(rows), 15)
            for want, choose in rows[:7]:
                self.assertIn(f'"{choose}"', self.page, want)
            for field, _ in rows[7:]:
                self.assertIn(f'"{field}"', self.page)

    def test_quoted_notices_are_real(self) -> None:
        source = re.sub(r'"\s*\n?\s*f?"', "", self.notices)
        for text in (self.he, self.en):
            quotes = [q for r in self.rows(text, "messages") if len(r) == 3 for q in re.findall("[״“](.+?)[״”]", r[0])]
            self.assertGreater(len(quotes), 8)
            for seen in quotes:
                seen = seen.strip("…")
                for start in ("תשובת העוזר ", "the assistant's reply "):  # MAI puts this one together
                    if seen.startswith(start):
                        self.assertTrue(start in source)
                        seen = seen.removeprefix(start)
                self.assertTrue(seen in source, seen)

    def test_both_languages_say_the_same_things(self) -> None:
        for tag in ("<h2", "<h3", "<tr", "<li", "<p", "<code"):
            self.assertEqual(self.he.count(tag), self.en.count(tag), tag)

    def test_every_approval_word_exists(self) -> None:
        for text in (self.he, self.en, TEXT["en"]["limit"]):
            for word in re.findall(r"MAI approve (\w+)", text):
                self.assertIn(word, {"push", "publish", "write", "config"})


class Folder(unittest.TestCase):
    def test_permissions_file(self) -> None:
        rules = json.loads((HELP / ".claude" / "settings.json").read_text(encoding="utf-8"))["permissions"]
        self.assertIn("Edit(~/AppData/Local/MAI/**)", rules["deny"])
        self.assertIn("Edit(//**/.mai/**)", rules["deny"])  # without // it covers only this folder
        self.assertTrue(all("check_mai.py" in r for r in rules["allow"]))

    @unittest.skipUnless(os.name == "nt", "Windows only")
    def test_link_to_claude(self) -> None:
        from urllib.parse import parse_qs, urlsplit
        done = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(HELP / "open-help.ps1"),
                               "-Folder", "C:\\a & b\\עזרה\\.", "-Show"], capture_output=True, timeout=60)
        link = urlsplit(done.stdout.decode("ascii").strip())
        self.assertEqual((link.scheme, link.netloc + link.path), ("claude", "code/new"))
        self.assertEqual(parse_qs(link.query)["folder"], ["C:\\a & b\\עזרה"])
        self.assertTrue(parse_qs(link.query)["q"][0])
        done = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(HELP / "open-help.ps1"),
                               "-Folder", "D:\\.", "-Show"], capture_output=True, timeout=60)
        self.assertEqual(parse_qs(urlsplit(done.stdout.decode("ascii").strip()).query)["folder"], ["D:\\"])


if __name__ == "__main__":
    unittest.main()
