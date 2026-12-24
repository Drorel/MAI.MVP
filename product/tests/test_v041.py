"""v0.4.1: faults found by the independent review of v0.3.3 (confirmed on v0.4.0) and three
small backlog items (R10, R11's wording, R12). Each class is one fault."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PRODUCT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PRODUCT))

from mai import cli, settings  # noqa: E402
from mai.adapters.claude_code import ClaudeCodeAdapter  # noqa: E402
from mai.core.authority import AuthorityService  # noqa: E402
from mai.core.contracts import Reason  # noqa: E402
from mai.core.events import CoreEvent, NativeToolEvent  # noqa: E402
from mai.core.external_action import ExternalActionGuard, ProtectedResourcePolicy  # noqa: E402
from mai.core.normalizer import ShellGitNormalizer  # noqa: E402
from mai.core.runtime import MemRuntime, MethodologyContext  # noqa: E402
from mai.core.state import ProjectStateStore  # noqa: E402
from mai.core.strategies import CompletionStrategy  # noqa: E402

KEY = b"k" * 32
HOOK_FILES = (".claude/settings.json", ".claude/settings.local.json", ".codex/hooks.json", ".agents/hooks.json")
REPLY_RULE = """# rules

## MY-001 — Every reply names the next step

**Required Application:** End every reply with the next step.

**Failure Response:** Name the next step.

**Enforcement:**
- When: reply
- Action: correct
- Unless: NEXT
"""


class Base(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.project = self.root / "project"
        for folder in (".claude", ".codex", ".agents", ".mai", "docs"):
            (self.project / folder).mkdir(parents=True)
        self.home = self.root / "Local" / "MAI"
        self.home.mkdir(parents=True)
        self.entry = self.home / "mai_cli.py"
        self.protected = self.project / "docs" / "approved.md"
        self.rules_file = self.project / ".mai" / "Project-Rules.md"
        self.rules_file.write_text("# rules\n", encoding="utf-8")
        self.off = {"methodology"}
        self.runtime = self._runtime()

    def _runtime(self, **extra) -> MemRuntime:
        from mai.core.rules import load_rules
        self.store = ProjectStateStore(self.root / "state", "p-1")
        authority = AuthorityService(self.store, digest_key=KEY)
        roots = [str(self.home), str(self.project / ".mai")]
        hooks = [str(self.project / p) for p in HOOK_FILES]
        critical = ProtectedResourcePolicy.from_paths(hooks, roots=roots)
        policy = ProtectedResourcePolicy.from_paths(hooks + [str(self.protected)], roots=roots)
        ctx = MethodologyContext("METHODOLOGY", Reason.ALLOWED, "d" * 64, None, 0)
        files = [self.project / ".mai" / "rules.json", self.rules_file]
        values = dict(project_id="p-1", authority=authority, guard=ExternalActionGuard(policy, authority),
                      completion=CompletionStrategy(2), context=lambda _s: ctx, critical=critical,
                      banned=ProtectedResourcePolicy.from_paths([], roots=roots), project_root=self.project,
                      normalizer=ShellGitNormalizer(mai_paths=(str(self.home),), mai_entry=str(self.entry)),
                      builtin_off=lambda: frozenset(self.off), rules=lambda: load_rules(files))
        values.update(extra)
        return MemRuntime(**values)

    def event(self, kind: str, **kw) -> CoreEvent:
        return CoreEvent(kind=kind, platform="test", session_id="s1", cwd=str(self.project), **kw)

    def prompt(self, text: str = "go", turn: str = "t1"):
        return self.runtime.handle(self.event("prompt_submit", prompt=text, turn_id=turn))

    def shell(self, command: str):
        return self.runtime.handle(self.event("pre_tool", tools=(NativeToolEvent(
            "shell", {"command": command, "cwd": str(self.project), "shell": "powershell"}),)))

    def stop(self, reply: str = "ok"):
        return self.runtime.handle(self.event("stop", reply=reply))

    def changed(self) -> None:
        self.runtime.handle(self.event("pre_tool", tools=(NativeToolEvent(
            "filesystem.write", {"path": str(self.project / "a.txt")}),)))

    def unverified(self):
        with self.store.transaction() as state:
            return (state["strategy_state"].get("continuity") or {}).get("unverified")


class ExactApprovalLineTests(Base):
    """Fault 1: an approval or override counts only as a whole line of its own."""

    def test_line_that_only_starts_with_the_phrase_approves_nothing_and_says_so(self) -> None:
        for text in ("MAI approve push? no, not yet", "MAI approve push only after I say so tomorrow",
                     "MAI approve pushing", "MAI approve push, publish"):
            with self.subTest(text=text):
                response = self.prompt(text)
                self.assertEqual(response.detail["approvals"], [])
                self.assertTrue(response.detail.get("not_taken"))
                shown = ClaudeCodeAdapter(checkpoint_command="x").render("prompt_submit", response)
                self.assertIn("MAI approve push", shown.get("systemMessage", ""))
                self.assertEqual(self.shell("git push").action, "deny")

    def test_whole_line_with_space_and_a_final_full_stop_approves(self) -> None:
        for text in ("MAI approve push", "  MAI approve push  ", "MAI approve push.", "ok\nMAI approve push\nthanks",
                     "MAI אשר push"):
            with self.subTest(text=text):
                response = self.prompt(text)
                self.assertEqual(response.detail["approvals"], ["push"])
                self.assertFalse(response.detail.get("not_taken"))

    def test_windows_line_ends_count(self) -> None:
        """Review of v0.4.1: a message with CR LF line ends (pasted Windows text)."""
        for text in ("MAI approve push\r\n", "ok\r\nMAI approve push\r\nthanks", "MAI approve push\r"):
            with self.subTest(text=text):
                response = self.prompt(text)
                self.assertEqual(response.detail["approvals"], ["push"])
                self.assertFalse(response.detail.get("not_taken"))
        response = self.prompt("MAI override checkpoint the change is a comment\r\nthanks", turn="t9")
        self.assertEqual(response.detail["overrides"], {"checkpoint": "the change is a comment"})

    def test_override_needs_its_exact_form(self) -> None:
        for text in ("MAI override checkpoint? no", "MAI override checkpoint, maybe later"):
            with self.subTest(text=text):
                response = self.prompt(text)
                self.assertEqual(response.detail["overrides"], {})
                self.assertTrue(response.detail.get("not_taken") or response.detail.get("rejected_overrides"))
        response = self.prompt("MAI override checkpoint the change is a comment")
        self.assertEqual(response.detail["overrides"], {"checkpoint": "the change is a comment"})

    def test_prose_about_mai_is_not_a_near_miss(self) -> None:
        response = self.prompt("MAI is great. Please explain what MAI approve push does.")
        self.assertFalse(response.detail.get("not_taken"))


class HookSettingsByShellTests(Base):
    """Fault 2: a shell command that changes the apps' hook settings waits for MAI approve config;
    one that changes a --protect file waits for MAI approve write; reads pass."""

    CHANGES = ("rm .claude/settings.json", "rm -f .claude/settings.local.json",
               "Remove-Item .claude\\settings.local.json", "del .codex\\hooks.json", "rm -rf .claude",
               "Remove-Item -Recurse -Force .agents", "rmdir /s /q .codex", "echo {} > .claude/settings.json",
               "Set-Content .claude/settings.local.json '{}'", "cp empty.json .claude/settings.json",
               "mv .claude/settings.json .claude/old.json", "git checkout -- .claude/settings.json",
               "rm ~/.claude/settings.json", "rm -rf ~/.gemini", "Remove-Item $env:USERPROFILE\\.codex\\hooks.json",
               "cd .claude && rm settings.json", "rm ~/.gemini/config/hooks.json")
    READS = ("cat .claude/settings.json", "Get-Content .claude\\settings.local.json", "type .codex\\hooks.json",
             "ls .claude", "cat ~/.claude/settings.json", "git diff .claude/settings.json",
             "git add .claude/settings.json", "grep -n hooks .claude/settings.json", "mkdir .claude/commands",
             "cp review.md .claude/commands/review.md", "cat docs/approved.md", "rm -rf build")

    def test_changes_wait_for_config(self) -> None:
        self.prompt()
        for command in self.CHANGES:
            with self.subTest(command=command):
                response = self.shell(command)
                self.assertEqual((response.action, response.detail.get("approval")), ("deny", "config"))

    def test_reads_and_other_work_pass(self) -> None:
        self.prompt()
        for command in self.READS:
            with self.subTest(command=command):
                self.assertNotEqual(self.shell(command).action, "deny")

    def test_config_approval_lets_one_through(self) -> None:
        self.prompt("MAI approve config")
        self.assertNotEqual(self.shell("rm .claude/settings.json").action, "deny")
        self.assertEqual(self.shell("rm .codex/hooks.json").action, "deny")

    def test_protected_file_waits_for_write(self) -> None:
        self.prompt()
        for command in ("rm docs/approved.md", "echo x > docs/approved.md", "cp new.md docs/approved.md",
                        f"Remove-Item {self.protected}"):
            with self.subTest(command=command):
                response = self.shell(command)
                self.assertEqual((response.action, response.detail.get("approval")), ("deny", "write"))
        self.prompt("MAI approve write", turn="t2")
        self.assertNotEqual(self.shell("rm docs/approved.md").action, "deny")


class ProtectedFolderTests(Base):
    """Review of v0.4.1: a folder given to --protect is guarded for the file tools; commands that
    only name it (a build, a test run) are not stopped by the shell check."""

    def test_a_protected_folder_covers_its_files_for_the_file_tools(self) -> None:
        """Second review of v0.4.1: a folder given to --protect protected nothing inside it."""
        from mai.assembly import protected_policy
        folder = self.project / "site"
        folder.mkdir()
        policy = protected_policy([], [str(folder), str(self.protected)], [])
        self.runtime = self._runtime(guard=ExternalActionGuard(policy, AuthorityService(self.store, digest_key=KEY)))
        self.prompt()
        response = self.runtime.handle(self.event("pre_tool", tools=(NativeToolEvent(
            "filesystem.write", {"path": str(folder / "a.txt")}),)))
        self.assertEqual(response.action, "deny")
        self.prompt("MAI approve write", turn="t2")
        response = self.runtime.handle(self.event("pre_tool", tools=(NativeToolEvent(
            "filesystem.write", {"path": str(folder / "a.txt")}),)))
        self.assertNotEqual(response.action, "deny")

    def test_commands_naming_a_protected_folder_pass(self) -> None:
        self.protected = self.project / "site"
        self.protected.mkdir()
        self.runtime = self._runtime()
        self.prompt()
        for command in ("cd site && make html", "pytest tests site", "mkdocs build --config-file site/mkdocs.yml"):
            with self.subTest(command=command):
                self.assertNotEqual(self.shell(command).action, "deny")


class FailureGuardTests(unittest.TestCase):
    """Fault 3: when MAI itself fails, shell changes to .mai, to hook settings and to --protect
    files stay closed; reads do not."""

    def payload(self, command: str, cwd: str = "C:/work/p") -> dict:
        return {"hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": cwd,
                "tool_input": {"command": command}}

    def test_shell_changes_to_mai_files_and_hook_settings(self) -> None:
        for command in ("rm -rf .mai", "echo x > .mai/rules.json", "rm .claude/settings.json",
                        "Remove-Item -Recurse .codex", "del .agents\\hooks.json"):
            with self.subTest(command=command):
                self.assertTrue(cli._looks_protected(self.payload(command)))
        for command in ("cat .mai/Project-Rules.md", "cat .claude/settings.json", "ls", "rm -rf build"):
            with self.subTest(command=command):
                self.assertFalse(cli._looks_protected(self.payload(command)))

    def test_protect_files_of_the_project(self) -> None:
        project = ("p-1", {"project_root": "C:/work/p", "protected_paths": ["docs/approved.md"]})
        with mock.patch.object(cli.Installation, "load", return_value=object()), \
                mock.patch.object(cli, "find_project", return_value=project):
            self.assertTrue(cli._looks_protected(self.payload("rm docs/approved.md")))
            self.assertTrue(cli._looks_protected({"hook_event_name": "PreToolUse", "tool_name": "Write",
                                                  "cwd": "C:/work/p",
                                                  "tool_input": {"file_path": "C:/work/p/docs/approved.md"}}))
            self.assertFalse(cli._looks_protected(self.payload("cat docs/approved.md")))


class DamagedPendingMarkerTests(unittest.TestCase):
    """Fault 4: a damaged pending-commit marker is set aside; MAI keeps working."""

    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.store = ProjectStateStore(Path(temporary.name), "p-1")
        with self.store.transaction() as state:
            self.store.commit(state, {"event": "first"})

    def check(self, content: bytes) -> None:
        self.store.pending_path.write_bytes(content)
        self.assertIsNotNone(self.store.reconcile())
        self.assertFalse(self.store.pending_path.exists())
        self.assertTrue(any(self.store.quarantine.glob("pending-*")))
        self.assertIsNone(self.store.reconcile())
        with self.store.transaction() as state:
            self.assertEqual(state["recovery_epoch"], 2)

    def test_not_json(self) -> None:
        self.check(b"\x00garbage{")

    def test_not_an_object(self) -> None:
        self.check(b"[1, 2]")

    def test_version_that_matches_nothing(self) -> None:
        self.check(json.dumps({"event": "x", "state_version": 99}).encode())


class StopNoticeTests(Base):
    """Fault 5: an unresolved reply rule is told even when a checkpoint notice ends the turn, and an
    unresolved closure still checks the checkpoint."""

    def test_reply_rule_and_checkpoint_notices_both_reach_the_user(self) -> None:
        self.off = set()
        self.rules_file.write_text(REPLY_RULE, encoding="utf-8")
        self.runtime = self._runtime()
        self.prompt()
        self.changed()
        shown = ""
        for _ in range(6):
            response = self.stop("all fine")
            if response.action != "block":
                shown = ClaudeCodeAdapter(checkpoint_command="x").render("stop", response).get("systemMessage", "")
                break
        self.assertIn("MY-001", shown)
        self.assertIn("checkpoint", shown)

    def test_unresolved_closure_marks_an_unverified_change(self) -> None:
        self.runtime = self._runtime(type1_command="python mai_cli.py type1 x")
        self.prompt("close chat")
        self.changed()
        for _ in range(3):
            response = self.stop()
        self.assertEqual(response.message_class, "closure-unresolved")
        self.assertIsNotNone(self.unverified())


class FullRuleTextTests(Base):
    """Fault 6: the assistant gets a rule's full text, is told when something is cut, and is told
    about rules from rules.json too."""

    def start(self) -> str:
        return self.runtime.handle(self.event("session_start")).context or ""

    def test_long_rule_is_given_in_full(self) -> None:
        long = " ".join(f"word{i}" for i in range(200))
        self.rules_file.write_text(REPLY_RULE.replace("End every reply with the next step.", long + " END."),
                                   encoding="utf-8")
        self.assertIn("word199 END.", self.start())

    def test_cut_is_told(self) -> None:
        rules = "# rules\n" + "".join(
            f"\n## MY-{i:03d} — Rule {i}\n\n**Required Application:** {'x' * 900}\n" for i in range(1, 12))
        self.rules_file.write_text(rules, encoding="utf-8")
        context = self.start()
        self.assertIn("cut by MAI", context)
        self.assertLessEqual(len(context), 9_900)

    def test_rules_json_rules_are_told(self) -> None:
        (self.project / ".mai" / "rules.json").write_text(json.dumps({"rules": [
            {"id": "JS-001", "action": "deny", "message": "No deploys from here.",
             "match": {"commands": ["\\bdeploy\\b"]}}]}), encoding="utf-8")
        context = self.start()
        self.assertIn("JS-001", context)
        self.assertIn("No deploys from here.", context)


class NonceTests(Base):
    """Fault 7: the raw approval nonce is not kept in state.json; the approval still works."""

    def test_only_a_digest_is_stored(self) -> None:
        with mock.patch("mai.core.authority.secrets.token_urlsafe", return_value="RAW-NONCE-VALUE-123"):
            self.prompt("MAI approve push")
        self.assertNotIn("RAW-NONCE-VALUE-123", self.store.snapshot_path.read_text(encoding="utf-8"))
        self.assertNotEqual(self.shell("git push").action, "deny")
        self.assertEqual(self.shell("git push").action, "deny")


class UncertainCommitTests(Base):
    """Fault 8: an uncertain command that also commits asks for a checkpoint."""

    def test_checkpoint_is_asked(self) -> None:
        self.off = {"methodology"}
        self.prompt()
        for command in ("./deploy.sh && git commit -am x", "ship.sh; git commit -m x"):
            with self.subTest(command=command):
                self.prompt(turn=command)
                response = self.shell(command)
                self.assertEqual(response.message_class, "uncertain-warning")
                self.assertEqual(self.stop().message_class, "completion-checkpoint-required")


class CheckpointCallTests(Base):
    """R10: only MAI's installed program records a checkpoint, and no git command rides along."""

    def test_installed_program_records(self) -> None:
        self.prompt()
        entry = self.entry.as_posix()
        for command in (f'python "{entry}" checkpoint "ran tests: pass"',
                        f'cd docs && python -I "{entry}" checkpoint "ran tests: pass"'):
            with self.subTest(command=command):
                self.assertEqual(self.shell(command).message_class, "checkpoint-recorded")

    def test_other_program_or_git_beside_it_does_not(self) -> None:
        self.prompt()
        entry = self.entry.as_posix()
        for command in ('python other/mai_cli.py checkpoint "ran tests: pass"',
                        f'python "{self.project.as_posix()}/mai_cli.py" checkpoint "ran tests: pass"',
                        f'git status && python "{entry}" checkpoint "ran tests: pass"',
                        f'.\\python.exe "{entry}" checkpoint "ran tests: pass"'):
            with self.subTest(command=command):
                self.assertNotEqual(self.shell(command).message_class, "checkpoint-recorded")


class BanWordingTests(unittest.TestCase):
    """R11 (wording only): the ban says what a harmless command may do instead."""

    def test_it_names_the_plain_reading_form(self) -> None:
        from mai.core.contracts import Decision, Outcome
        from mai.core.events import CoreResponse
        response = CoreResponse(Decision(Outcome.BLOCK, Reason.PROTECTED_ACTION, "x"), "deny", "mai-files-banned",
                                detail={"what": "x"})
        text = ClaudeCodeAdapter(checkpoint_command="x").render("pre_tool", response)[
            "hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn("read", text)
        self.assertIn("alone", text)
        self.assertNotIn("do not try another way", text)


class SaveRetryTests(unittest.TestCase):
    """R12: saving a built-in rule or a setting retries when Windows refuses the replace for a moment."""

    def test_retry_on_access_denied(self) -> None:
        with tempfile.TemporaryDirectory() as name:
            home = Path(name)
            refused = PermissionError(13, "Access is denied")
            refused.winerror = 5
            real = os.replace
            calls = []

            def flaky(source, destination):
                calls.append(destination)
                if len(calls) == 1:
                    raise refused
                return real(source, destination)

            with mock.patch("os.replace", flaky):
                settings.save_builtin_off(home, "p-1", {"checkpoint"})
            self.assertEqual(settings.load_builtin_off(home, "p-1"), frozenset({"checkpoint"}))
            calls.clear()
            with mock.patch("os.replace", flaky):
                settings.save_settings(home, {"summary": "never", "language": "he"})
            self.assertEqual(settings.load_settings(home)["summary"], "never")


class DefaultBrowserTests(unittest.TestCase):
    """The MAI window opens in the user's default browser (v0.4.1): a window of its own in a Chromium
    browser, a normal tab in any other, Python's choice when none is found, Edge only last."""

    def setUp(self) -> None:
        from mai.window import desktop
        self.desktop = desktop
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)

    def program(self, name: str) -> str:
        path = self.folder / name
        path.write_bytes(b"exe")
        return str(path)

    def reader(self, kind: str | None, command: str | None):
        def read(root: str, key: str, name: str):
            if root == "HKCU" and key.endswith("UserChoice") and name == "ProgId":
                return kind
            if root == "HKCR" and kind and key == kind + r"\shell\open\command":
                return command
            return None
        return read

    def opened(self, read, webbrowser_works: bool = True, edge: str | None = None):
        with mock.patch.object(self.desktop.subprocess, "Popen") as popen, \
                mock.patch.object(self.desktop.webbrowser, "open", return_value=webbrowser_works) as browser, \
                mock.patch.object(self.desktop, "_edge", return_value=edge):
            self.desktop.open_window("http://127.0.0.1:5000/#x", read=read)
        return [c.args[0] for c in popen.call_args_list], browser.called

    def test_chrome_gets_a_window_of_its_own(self) -> None:
        chrome = self.program("chrome.exe")
        started, fell_back = self.opened(self.reader("ChromeHTML", f'"{chrome}" --single-argument %1'))
        self.assertEqual(started, [[chrome, "--app=http://127.0.0.1:5000/#x", "--window-size=1040,800"]])
        self.assertFalse(fell_back)

    def test_firefox_gets_a_normal_tab(self) -> None:
        firefox = self.program("firefox.exe")
        started, _ = self.opened(self.reader("FirefoxURL-308046B0AF4A39CB", f'"{firefox}" -osint -url "%1"'))
        self.assertEqual(started, [[firefox, "http://127.0.0.1:5000/#x"]])

    def test_edge_as_the_default(self) -> None:
        edge = self.program("msedge.exe")
        started, _ = self.opened(self.reader("MSEdgeHTM", f'"{edge}" --single-argument %1'))
        self.assertEqual(started[0][:2], [edge, "--app=http://127.0.0.1:5000/#x"])

    def test_none_found_uses_python_then_edge_last(self) -> None:
        started, fell_back = self.opened(self.reader(None, None))
        self.assertEqual(started, [])
        self.assertTrue(fell_back)
        edge = self.program("msedge.exe")
        started, _ = self.opened(self.reader(None, None), webbrowser_works=False, edge=edge)
        self.assertEqual(started[0][:2], [edge, "--app=http://127.0.0.1:5000/#x"])

    def test_a_program_that_does_not_exist_or_a_bare_command_is_not_run(self) -> None:
        for command in (f'"{self.folder / "gone.exe"}" %1', "cmd.exe /c calc %1", 'rundll32.exe url.dll,FileProtocolHandler %1',
                        f'"{self.program("x.bat")}" %1'):
            with self.subTest(command=command):
                started, fell_back = self.opened(self.reader("SomeHTML", command))
                self.assertEqual(started, [])
                self.assertTrue(fell_back)


if __name__ == "__main__":
    unittest.main()
