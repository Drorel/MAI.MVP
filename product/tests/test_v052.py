"""v0.5.2: MAI is removed from one, several or all projects in one run (R19), and what v0.5.1 left (R18).

Everything runs in temporary folders; the user-level settings of the apps are temporary too (tests/__init__.py).
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from mai import cli
from mai.core.authority import AuthorityService
from mai.core.runtime import MemRuntime
from tests.test_removed_rules import PRODUCT, Fixture
from tests.test_setup import SETUP, _module
from tests.test_v051 import PUSH, Base

SETTINGS = ".claude/settings.local.json"


class RemoveProjects(unittest.TestCase):
    """The real setup program, as Uninstall-MAI.cmd starts it."""

    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name).resolve()
        self.home, self.claude = root / "MAI", root / "claude"
        env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
        self.env = {**env, "MAI_HOME": str(self.home), "CLAUDE_CONFIG_DIR": str(self.claude),
                    "MAI_GEMINI_DIR": str(root / "gemini")}
        self.projects = [root / name for name in ("אחד", "two", "three", "four")]
        with mock.patch.dict(os.environ, self.env):
            installation = cli.install_app(PRODUCT.parent / "Methodology")
            for project in self.projects:
                project.mkdir()
                cli.enable_project(installation, ["claude-code"], project)
            self.listed = sorted(root for root, _ in cli.configured_projects(self.home))  # as the setup shows it
        self.numbers = {p.name: 1 + [os.path.normcase(x) for x in self.listed].index(os.path.normcase(p))
                        for p in self.projects}

    def remove(self, *args: str, answers: str = "") -> tuple[int, str]:
        done = subprocess.run([sys.executable, "-I", str(SETUP), "uninstall", *args], input=answers.encode(),
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=self.env, timeout=60)
        return done.returncode, done.stdout.decode("utf-8")

    def active(self) -> set[str]:
        return {p.name for p in self.projects
                if (p / SETTINGS).exists() and "mai_cli.py" in (p / SETTINGS).read_text(encoding="utf-8")}

    def pick(self, *names: str) -> str:
        return ",".join(str(self.numbers[n]) for n in names)

    def test_several_in_one_run(self) -> None:
        code, out = self.remove(answers=f"{self.pick('אחד', 'three')}\nyes\n")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.active(), {"two", "four"})
        end = out.split("still active in", 1)[1]
        self.assertIn("two", end)
        self.assertIn("four", end)
        self.assertNotIn("three", end)
        self.assertIn("outside claude-code", (self.claude / "settings.json").read_text(encoding="utf-8"),
                      "the notice stays while a project uses MAI")

    def test_all_in_one_run(self) -> None:
        code, out = self.remove(answers="all\nyes\n")
        self.assertEqual((code, self.active()), (0, set()), out)
        self.assertIn("No project found on this computer uses MAI now", out)
        self.assertIn(str(self.home), out)
        self.assertTrue((self.home / "installation.json").exists(), "MAI's own folder is not deleted")
        self.assertNotIn("mai_cli.py", (self.claude / "settings.json").read_text(encoding="utf-8"))

    def test_the_list_is_shown_and_confirmed_first(self) -> None:
        for answer in ("", "no", "n", "1"):
            code, out = self.remove(answers=f"{self.pick('two', 'four')}\n{answer}\n")
            self.assertEqual((code, len(self.active())), (0, 4), out)
            self.assertIn("Nothing was removed", out)
        asked = out.split("will be removed from", 1)[1]
        self.assertIn(str(self.listed[self.numbers["two"] - 1]), asked)
        self.assertNotIn(str(self.listed[self.numbers["three"] - 1]), asked)

    def test_a_wrong_answer_removes_nothing(self) -> None:
        for answer in ("5", "0", "1,9", "2-9", "3-1", "one", "1;2", "-1", "1,,x", "²"):
            code, out = self.remove(answers=f"{answer}\nyes\n")
            self.assertEqual((code, len(self.active())), (2, 4), (answer, out))
            self.assertIn("Nothing was removed", out)

    def test_one_failure_does_not_stop_the_others(self) -> None:
        damaged = self.projects[1] / SETTINGS
        damaged.write_text(damaged.read_text(encoding="utf-8") + "}", encoding="utf-8")
        strange = self.projects[2] / SETTINGS  # valid JSON of another shape
        strange.write_text(json.dumps({"hooks": ["mai_cli.py"]}), encoding="utf-8")
        code, out = self.remove(answers="all\nyes\n")
        self.assertEqual(code, 2, out)
        self.assertEqual(self.active(), {"two", "three"})
        self.assertIn("not valid JSON", out)
        self.assertNotIn("Traceback", out)
        end = out.split("still active in", 1)[1]
        self.assertIn("two", end)
        self.assertIn("three", end)
        self.assertNotIn("uses MAI now", out)

    def test_named_project_needs_no_question(self) -> None:
        code, out = self.remove("--project", str(self.projects[1]))
        self.assertEqual((code, self.active()), (0, {"אחד", "three", "four"}), out)

    def test_a_project_on_a_missing_drive_is_named(self) -> None:
        missing = next(f"{c}:\\" for c in "QXYZWVU" if not Path(f"{c}:\\").exists()) if os.name == "nt" else None
        if missing is None:
            self.skipTest("drives are a Windows matter")
        record = next(p for p in (self.home / "projects").glob("*/project.json")
                      if json.loads(p.read_text(encoding="utf-8"))["project_root"].endswith("four"))
        with mock.patch.object(cli, "project_root_of", side_effect=lambda d, real=cli.project_root_of: (
                Path(missing) / "work" if d == record.parent else real(d))):
            self.assertEqual(cli.disconnected_projects(self.home), [Path(missing) / "work"])

    def test_mai_named_outside_the_hooks_is_not_mai_active(self) -> None:
        path = self.projects[1] / SETTINGS
        data = json.loads(path.read_text(encoding="utf-8"))
        data["permissions"] = {"allow": ["Bash(python C:/MAI/app/mai_cli.py checkpoint:*)"]}
        path.write_text(json.dumps(data), encoding="utf-8")
        code, out = self.remove(answers="all\nyes\n")
        self.assertEqual(code, 0, out)
        self.assertIn("No project found on this computer uses MAI now", out)
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"permissions": data["permissions"]})

    def test_a_settings_file_of_another_encoding_is_not_passed_over(self) -> None:
        path = self.projects[1] / SETTINGS
        path.write_bytes(path.read_bytes().replace(b"{", b'{"x": "\xe9",', 1))
        code, out = self.remove(answers="all\nyes\n")
        self.assertEqual(code, 2, out)
        self.assertIn("NOT removed", out)
        self.assertIn("two", out.split("still active in", 1)[1])
        self.assertNotIn("uses MAI now", out)

    def test_a_damaged_record_is_named_while_other_projects_remain(self) -> None:
        record = next(p for p in (self.home / "projects").glob("*/project.json")
                      if json.loads(p.read_text(encoding="utf-8"))["project_root"].endswith("four"))
        record.write_text("{", encoding="utf-8")
        code, out = self.remove("--project", str(self.projects[1]))
        self.assertEqual(code, 0, out)
        self.assertIn("still active in 2 projects", out)
        self.assertIn("may still be active in another project", out)
        self.assertIn(record.parent.name, out)

    def test_a_project_without_a_readable_record_is_never_passed_over(self) -> None:
        self.remove(answers=self.pick("two", "three", "four") + "\nyes\n")
        user = (self.claude / "settings.json").read_bytes()
        record = next((self.home / "projects").glob("*/project.json"))
        for path in (self.home / "projects").glob("*/project.json"):
            if json.loads(path.read_text(encoding="utf-8"))["project_root"].endswith("אחד"):
                record = path
        record.write_text("{", encoding="utf-8")
        for binding in (True, False):
            if not binding:
                (record.parent / "binding.json").unlink()
            code, out = self.remove()
            self.assertIn("may still be active in another project", out)
            self.assertIn(record.parent.name, out)
            self.assertNotIn("uses MAI now", out)
            self.assertEqual((self.claude / "settings.json").read_bytes(), user, "its notice stays")

    def test_a_folder_that_is_not_there_is_an_error(self) -> None:
        code, out = self.remove("--project", str(self.projects[1]) + "x")
        self.assertEqual(code, 2, out)
        self.assertIn("not found", out)
        code, out = self.remove("--project", str(self.projects[1]) + '"')  # "C:\\My Proj\\" in a .cmd file
        self.assertEqual((code, len(self.active())), (0, 3), out)

    def test_a_leftover_user_level_hook_is_named(self) -> None:
        user = self.claude / "settings.json"
        user.write_text(user.read_text(encoding="utf-8") + "}", encoding="utf-8")
        code, out = self.remove(answers="all\nyes\n")
        self.assertEqual((code, self.active()), (2, set()), out)
        self.assertIn(str(user), out)
        self.assertNotIn("You can delete that folder", out)

    def test_running_it_again_removes_the_leftover_hook(self) -> None:
        user = self.claude / "settings.json"
        good = user.read_text(encoding="utf-8")
        user.write_text(good + "}", encoding="utf-8")
        self.remove(answers="all\nyes\n")
        for again in ((), ("--project", str(self.projects[1]))):
            code, out = self.remove(*again)
            self.assertEqual(code, 2, out)
            self.assertIn(str(user), out)
            self.assertNotIn("You can delete that folder", out)
        (self.home / "installation.json").write_text("{", encoding="utf-8")  # not needed for a removal
        for again in ((), ("--project", str(self.projects[1]))):
            user.write_text(good, encoding="utf-8")
            code, out = self.remove(*again)
            self.assertEqual(code, 0, out)
            self.assertNotIn("mai_cli", user.read_text(encoding="utf-8"))
            self.assertIn("You can delete that folder", out)

    def test_a_drive_or_an_empty_name_is_never_the_current_folder(self) -> None:
        drive = self.projects[1].drive
        for name in (drive + '"', '"', drive, drive + "."):
            done = subprocess.run([sys.executable, "-I", str(SETUP), "uninstall", "--project", name],
                                  cwd=self.projects[1], env=self.env, input="", capture_output=True,
                                  encoding="utf-8", timeout=120)
            self.assertNotIn("Removed:", done.stdout, name)
            self.assertIn(done.returncode, (0, 2), done.stderr)
            self.assertEqual(done.stderr, "")
        self.assertEqual(len(self.active()), 4)

    def test_a_linked_settings_file_stays_a_link(self) -> None:
        path, shared = self.projects[1] / SETTINGS, self.projects[1].parent / "shared.json"
        os.replace(path, shared)
        try:
            path.symlink_to(shared)
        except OSError:
            self.skipTest("no right to make a link")
        code, out = self.remove("--project", str(self.projects[1]))
        self.assertEqual(code, 0, out)
        self.assertTrue(path.is_symlink())
        self.assertNotIn("mai_cli", shared.read_text(encoding="utf-8"))

    def test_a_utf_16_settings_file_is_not_passed_over(self) -> None:
        path = self.projects[1] / SETTINGS
        path.write_text(path.read_text(encoding="utf-8"), encoding="utf-16")
        code, out = self.remove(answers="all\nyes\n")
        self.assertEqual(code, 2, out)
        self.assertNotIn("uses MAI now", out)

    def test_an_unreadable_file_is_not_called_active(self) -> None:
        real = cli.hook_state

        def state(path, **k):
            return "unreadable" if path.parent.name == ".codex" and path.parent.parent.name == "two" \
                else real(path, **k)
        with mock.patch.object(cli, "hook_state", state):
            code, out = self.in_process(mock.patch.dict(os.environ, {}), self.projects[1])
        self.assertIn("MAI is active, or may be, in these", out)
        self.assertIn("claude-code, codex: settings cannot be read", out)
        self.assertEqual(code, 2, out)

    def in_process(self, patch, *projects: Path) -> tuple[int, str]:
        out, setup = io.StringIO(), _module()
        with mock.patch.dict(os.environ, self.env), patch, contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(out), mock.patch.object(
                    setup, "_ask", side_effect=[self.pick(*(p.name for p in projects)), "yes"]):
            code = setup.uninstall(None)
        return code, out.getvalue()

    def test_a_locked_file_is_not_reported_as_removed(self) -> None:
        """Another program holds the file from the moment MAI wants to write it."""
        held, real_read, real_write = [], Path.read_text, cli.write_hook_config

        def write(platform, project, command):
            if project.name == "two":
                held.append(project / SETTINGS)
                raise PermissionError(13, "in use")
            return real_write(platform, project, command)

        def read(path, *a, **k):
            if path in held:
                raise PermissionError(13, "in use")
            return real_read(path, *a, **k)

        def read_bytes(path, real=Path.read_bytes):
            if path in held:
                raise PermissionError(13, "in use")
            return real(path)
        both = mock.patch.multiple(Path, read_text=read, read_bytes=read_bytes)
        with mock.patch.object(cli, "write_hook_config", write):
            code, out = self.in_process(both, self.projects[1], self.projects[2])
        self.assertEqual(code, 2, out)
        self.assertIn("NOT removed", out)
        self.assertIn("in use", out)
        self.assertEqual(self.active(), {"אחד", "two", "four"})
        self.assertIn("two", out.split("could not read", 1)[1])

    def test_a_failed_write_keeps_the_settings_file(self) -> None:
        before = (self.projects[1] / SETTINGS).read_bytes()
        real = Path.write_text

        def full(path, data, *a, **k):
            if path.parent.parent.name == "two":
                real(path, "", encoding="utf-8")
                raise OSError(28, "No space left on device")
            return real(path, data, *a, **k)
        code, out = self.in_process(mock.patch.object(Path, "write_text", full), self.projects[1], self.projects[2])
        self.assertEqual(code, 2, out)
        self.assertIn("No space left", out)
        self.assertEqual((self.projects[1] / SETTINGS).read_bytes(), before)
        self.assertEqual([p.name for p in (self.projects[1] / ".claude").iterdir()], ["settings.local.json"])
        self.assertEqual(self.active(), {"אחד", "two", "four"})

    def test_the_end_names_a_project_on_a_missing_drive(self) -> None:
        away = mock.patch.object(cli, "disconnected_projects", return_value=[Path("Q:/work")])
        with away:  # before the setup program takes the name
            _, out = self.in_process(mock.patch.dict(os.environ, {}), self.projects[1])
            self.assertIn(str(Path("Q:/work")), out)
            self.assertIn("still active in 3 projects", out)

    def test_choices(self) -> None:
        chosen = _module().chosen_numbers
        self.assertEqual(chosen("2", 4), [2])
        self.assertEqual(chosen("3, 1 3", 4), [1, 3])
        self.assertEqual(chosen("2-4", 4), [2, 3, 4])
        self.assertEqual(chosen("ALL", 4), [1, 2, 3, 4])
        self.assertIsNone(chosen("1 - x", 4))


class OverrideOfACommandThatDidNotRun(Base):
    def setUp(self) -> None:
        super().setUp()
        (self.project / ".mai").mkdir(exist_ok=True)
        (self.project / ".mai" / "rules.json").write_text(json.dumps({"rules": [
            {"id": "no-deploy", "match": {"commands": ["deploy"]}, "action": "deny", "message": "no"},
            {"id": "no-prod", "match": {"commands": ["prod"]}, "action": "deny", "message": "no"},
        ]}), encoding="utf-8")

    def test_it_comes_back_for_the_identical_command_only(self) -> None:
        self.say("MAI override no-deploy agreed")
        allowed, used = self.call("./deploy a")
        self.assertTrue(allowed)
        self.assertFalse(self.call("./deploy a")[0], "one override, one command")
        self.stopped(used)
        self.assertFalse(self.call("./deploy b")[0])
        self.assertTrue(self.call("./deploy a")[0])
        self.assertFalse(self.call("./deploy a")[0])

    def test_not_twice_and_not_in_a_later_turn(self) -> None:
        self.say("MAI override no-deploy agreed")
        used = self.call("./deploy a")[1]
        self.stopped(used)
        self.stopped(used)
        self.assertTrue(self.call("./deploy a")[0])
        self.assertFalse(self.call("./deploy a")[0])
        self.say("MAI override no-deploy agreed", "t2")
        used = self.call("./deploy a", turn="t2")[1]
        self.say("go on", "t3")
        self.stopped(used, "t2")
        self.stopped(used, "t3")
        self.assertFalse(self.call("./deploy a", turn="t3")[0])

    def test_approval_and_override_come_back_together(self) -> None:
        self.say("MAI approve push\nMAI override no-prod agreed")
        push = "git push origin prod"
        self.stopped(self.call(push)[1])
        self.assertTrue(self.call(push)[0])
        self.assertFalse(self.call(push)[0])

    def test_a_command_that_mai_itself_refuses_does_not_use_it_up(self) -> None:
        self.say("MAI override no-deploy agreed")
        self.assertFalse(self.call("./deploy prod")[0], "the other rule still refuses")
        self.assertFalse(self.call("./deploy x && git push origin main")[0], "no approval")
        self.assertTrue(self.call("./deploy a")[0])

    def test_a_call_that_loses_the_approval_to_another_keeps_the_override(self) -> None:
        self.say("MAI approve push\nMAI override no-prod agreed")
        real, inner = MemRuntime._claim, []

        def between(runtime, event, *more):
            if not inner:
                inner.append(None)
                inner[0] = self.call()[0]  # a plain push takes the approval in between
            return real(runtime, event, *more)
        with mock.patch.object(MemRuntime, "_claim", between):
            self.assertFalse(self.call("git push origin prod")[0])
        self.assertEqual(inner, [True])
        self.assertTrue(self.call("./build prod")[0], "the override was not used")

    def test_an_expired_approval_does_not_use_up_the_override(self) -> None:
        self.say("MAI approve push\nMAI override no-prod agreed")
        real = AuthorityService.__init__

        def later(service, *a, **k):
            real(service, *a, **k)
            service.clock = lambda: time.time() + 10 ** 6
        with mock.patch.object(AuthorityService, "__init__", later):
            self.assertFalse(self.call("git push origin prod")[0])
        self.assertTrue(self.call("./build prod")[0], "the override was not used")

    def test_a_message_between_the_claim_and_the_use(self) -> None:
        self.say("MAI approve push")
        real = MemRuntime._claim

        def between(runtime, event, *more):
            claim = real(runtime, event, *more)
            self.say("go on", "t2")
            return claim
        with mock.patch.object(MemRuntime, "_claim", between):
            self.assertTrue(self.call()[0])

    def test_the_missing_approval_is_the_one_named(self) -> None:
        self.say("MAI approve push\nMAI approve write")
        path = self.project / ".mai" / "rules.json"
        path.write_text(json.dumps({"rules": [{"id": "build", "match": {"commands": ["prod"]},
                                               "action": "approve:write", "message": "m"}]}), encoding="utf-8")
        real, inner = MemRuntime._claim, []

        def between(runtime, event, *more):
            if not inner:
                inner.append(None)
                inner[0] = self.call("./build prod")[0]
            return real(runtime, event, *more)
        with mock.patch.object(MemRuntime, "_claim", between):
            answer = json.dumps(self.hook("PreToolUse", tool_name="Bash", tool_use_id="x", prompt_id="t1",
                                          tool_input={"command": "git push origin prod"}))
        self.assertEqual(inner, [True])
        self.assertIn("MAI approve write", answer)
        self.assertNotIn("MAI approve push", answer)

    def test_a_call_of_an_older_turn_does_not_use_it(self) -> None:
        self.say("go")
        self.say("MAI override no-deploy agreed", "t2")
        self.assertFalse(self.call("./deploy a", turn="t1")[0])
        self.assertTrue(self.call("./deploy a", turn="t2")[0])

    def test_two_calls_at_once_cannot_share_one_override(self) -> None:
        self.say("MAI override no-deploy agreed")
        real, inner = MemRuntime._claim, []

        def between(runtime, event, *more):
            if not inner:
                inner.append(None)
                inner[0] = self.call("./deploy a")[0]
            return real(runtime, event, *more)
        with mock.patch.object(MemRuntime, "_claim", between):
            outer = self.call("./deploy a")[0]
        self.assertEqual(sorted([outer, inner[0]]), [False, True])


class ChangeThatDidNotRun(Base):
    """The end of a turn asks for a checkpoint only for changes that ran, or that nobody reported."""

    def commit(self, text: str = "a", turn: str = "t1") -> str:
        allowed, used = self.call(f"git commit -m {text}", turn=turn)
        self.assertTrue(allowed)
        return used

    def asked(self) -> bool:
        return "completion checkpoint" in json.dumps(self.hook("Stop", stop_hook_active=False))

    def checkpoint(self) -> None:
        entry = (self.home / "app" / "mai_cli.py").as_posix()
        self.assertTrue(self.call(f'python "{entry}" checkpoint "done; tests pass"')[0])

    def test_no_checkpoint_when_the_only_change_did_not_run(self) -> None:
        self.say("commit it")
        self.stopped(self.commit())
        self.assertFalse(self.asked())

    def test_a_change_without_a_report_still_needs_one(self) -> None:
        self.say("commit it")
        self.commit()
        self.assertTrue(self.asked())

    def test_one_of_two_did_not_run(self) -> None:
        for order in ((0, 1), (1, 0)):
            self.start()
            self.say("commit twice")
            calls = [self.commit("a"), self.commit("b")]
            self.stopped(calls[order[0]])
            self.assertTrue(self.asked(), "the other one ran")
            self.stopped(calls[order[1]])
            self.assertFalse(self.asked())

    def test_after_a_checkpoint_only_newer_changes_count(self) -> None:
        self.say("commit")
        first = self.commit("a")
        self.checkpoint()
        used = self.commit("b")
        self.stopped(first)
        self.assertTrue(self.asked(), "b still counts")
        self.stopped(used)
        self.assertFalse(self.asked(), "the checkpoint of a stands")

    def test_a_checkpoint_covers_the_changes_before_it(self) -> None:
        self.say("commit")
        self.commit("a")
        self.checkpoint()
        self.stopped(self.commit("b"))
        self.assertFalse(self.asked())

    def test_a_report_from_an_earlier_turn_changes_nothing(self) -> None:
        self.say("commit")
        used = self.commit("a")
        self.say("again", "t2")
        self.commit("b", "t2")
        self.stopped(used, "t1")
        self.stopped(used, "t2")
        self.assertTrue(self.asked())

    def test_a_change_without_an_id_cannot_be_taken_back(self) -> None:
        self.say("commit")
        self.hook("PreToolUse", tool_name="Bash", prompt_id="t1", tool_input={"command": "git commit -m a"})
        self.stopped(self.commit("b"))
        self.assertTrue(self.asked())


class Texts(unittest.TestCase):
    def test_hebrew_digest_items_do_not_start_with_a_latin_word(self) -> None:
        text = (PRODUCT / "mai/digests/he/PM-001-Digest-v19-he.md").read_text(encoding="utf-8")
        items = re.findall(r"(?m)^\d+\. .*", text)
        self.assertEqual(len(items), 12)
        for item in items:
            first = re.search("[A-Za-z\u0590-\u05ff\u200f]", item)
            self.assertNotRegex(first.group(), "[A-Za-z]", item[:30])

    def test_no_hebrew_line_ends_with_a_latin_word_and_a_mark(self) -> None:
        """Right to left, the closing dot of "... Install-MAI.cmd." is shown as ".Install-MAI.cmd"."""
        for path in (PRODUCT / "setup/START-HERE.txt", PRODUCT.parent / "help/START-HERE.txt"):
            lines = path.read_text(encoding="utf-8-sig").splitlines()
            hebrew = [line for line in lines if re.search("[\u0590-\u05ff]", line)]
            self.assertGreater(len(hebrew), 5, path)
            self.assertEqual([line for line in hebrew if re.search(r"[A-Za-z0-9][^\w\s]+\s*$", line)], [], path)

    def test_the_tests_leave_nothing_in_the_temp_folder(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            env = {k: v for k, v in os.environ.items() if k not in ("MAI_TEST_CLAUDE_DIR", "MAI_GEMINI_DIR")}
            env.update({"TEMP": folder, "TMP": folder, "TMPDIR": folder})
            done = subprocess.run([sys.executable, "-c", "import os, tests; print(os.environ['MAI_GEMINI_DIR'])"],
                                  cwd=PRODUCT, env=env, capture_output=True, text=True, timeout=60)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertIn("mai-test-gemini-", done.stdout)
            self.assertEqual(os.listdir(folder), [])


if __name__ == "__main__":
    unittest.main()
