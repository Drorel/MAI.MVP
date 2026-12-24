"""Regression tests for the independent code review of 2026-12-10."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from mai import cli
from mai.core.authority import AuthorityService
from mai.core.contracts import Reason
from mai.core.events import CoreEvent, NativeToolEvent
from mai.core.external_action import ExternalActionGuard, ProtectedResourcePolicy
from mai.core.runtime import MemRuntime, MethodologyContext
from mai.core.state import ProjectStateStore
from mai.core.strategies import CompletionStrategy
from mai.installation import InstallationError

KEY = b"k" * 32


class ReviewFixTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.project = self.root / "project"
        (self.project / ".claude").mkdir(parents=True)
        self.settings = self.project / ".claude" / "settings.local.json"
        self.secret = self.project / "secret.cfg"
        self.secret.write_text("x", encoding="utf-8")
        self.runtime = self._runtime()

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def _runtime(self) -> MemRuntime:
        self.store = ProjectStateStore(self.root / "state", "p-1")
        authority = AuthorityService(self.store, digest_key=KEY)
        policy = ProtectedResourcePolicy.from_paths([str(self.secret), str(self.settings)])
        critical = ProtectedResourcePolicy.from_paths([str(self.settings)])
        ctx = MethodologyContext("METHODOLOGY", Reason.ALLOWED, "d" * 64)
        return MemRuntime(project_id="p-1", authority=authority,
                          guard=ExternalActionGuard(policy, authority),
                          completion=CompletionStrategy(2), context=lambda _s: ctx,
                          critical=critical)

    def event(self, kind: str, **kw) -> CoreEvent:
        return CoreEvent(kind=kind, platform="test", session_id="s1", cwd=str(self.project), **kw)

    def pre(self, *tools: NativeToolEvent, **kw):
        return self.runtime.handle(self.event("pre_tool", tools=tools, **kw))

    def shell(self, command: str):
        return self.pre(NativeToolEvent("shell", {"command": command, "cwd": str(self.project)}))

    def write(self, path: Path):
        return NativeToolEvent("filesystem.write", {"path": str(path)})

    # Finding 1: nothing rides along with a checkpoint.
    def test_checkpoint_chained_with_push_is_denied(self) -> None:
        self.runtime.handle(self.event("prompt_submit", prompt="go", turn_id="t1"))
        for command in ("python mai_cli.py checkpoint done && git push --force origin main",
                        "echo mai_cli.py checkpoint x; gh pr merge 1",
                        'python mai_cli.py checkpoint "$(git push origin main)"'):
            self.assertEqual(self.shell(command).action, "deny", command)

    def test_mai_uninstall_from_shell_is_banned(self) -> None:
        # v0.3.2 (O3): no approval line opens it.
        self.runtime.handle(self.event("prompt_submit", prompt="MAI approve config", turn_id="t1"))
        response = self.shell("python C:/mai/app/mai_cli.py uninstall")
        self.assertEqual((response.action, response.message_class), ("deny", "mai-files-banned"))

    # CC-AT-01 F-1: quoted text and read-only chain parts are not a push.
    def test_chained_verification_with_checkpoint_is_not_a_push(self) -> None:
        self.runtime.handle(self.event("prompt_submit", prompt="go", turn_id="t1"))
        response = self.shell('git ls-remote origin && git status -sb | head -1 && '
                              'python mai_cli.py checkpoint "Pushed fix; verified origin matches HEAD"')
        self.assertEqual(response.message_class, "checkpoint-recorded")
        self.assertEqual(self.shell('git status && echo "remember to git push"').action, "none")
        self.assertEqual(self.shell('grep -rn "git push" docs').action, "none")

    def test_hidden_push_after_chain_parsing_still_denied(self) -> None:
        self.runtime.handle(self.event("prompt_submit", prompt="go", turn_id="t1"))
        for command in ("cd sub && git push origin main", "sh -c 'git push origin main'",
                        "git status; git push origin main", "ls && npm publish"):
            self.assertEqual(self.shell(command).action, "deny", command)

    # MEM-UR-10: emergency override, this turn only, reason required, recorded.
    def _changed_turn(self, prompt: str, turn: str):
        self.runtime.handle(self.event("prompt_submit", prompt=prompt, turn_id=turn))
        self.pre(self.write(self.project / "a.py"))
        return self.runtime.handle(self.event("stop", turn_id=turn))

    def test_override_skips_checkpoint_for_this_turn_only(self) -> None:
        response = self._changed_turn("quick fix\nMAI override checkpoint demo, no tests yet", "t1")
        self.assertEqual(response.message_class, "override-applied")
        self.assertEqual(self._changed_turn("next change", "t2").action, "block")
        events = self.store.evidence_path.read_text(encoding="utf-8")
        self.assertIn("override_applied", events)
        self.assertIn("demo, no tests yet", events)

    def test_override_needs_reason_and_known_rule(self) -> None:
        self.assertEqual(self._changed_turn("MAI override checkpoint", "t1").action, "block")
        self.assertEqual(self._changed_turn("MAI override push because", "t2").action, "block")

    def test_override_inside_a_sentence_is_ignored(self) -> None:
        response = self._changed_turn("please do not write MAI override checkpoint x yourself", "t1")
        self.assertEqual(response.action, "block")

    def test_override_does_not_authorize_protected_actions(self) -> None:
        self.runtime.handle(self.event("prompt_submit", prompt="MAI override checkpoint hurry",
                                       turn_id="t1"))
        self.assertEqual(self.shell("git push origin main").action, "deny")

    # MEM-UR-08: uncertain deviation warns and records, does not enforce.
    def test_uncertain_command_warns_and_records(self) -> None:
        self.runtime.handle(self.event("prompt_submit", prompt="go", turn_id="t1"))
        for command in ("./deploy.sh", "make release", "npm run upload-assets"):
            response = self.shell(command)
            self.assertEqual(response.action, "none", command)
            self.assertEqual(response.message_class, "uncertain-warning", command)
        events = self.store.evidence_path.read_text(encoding="utf-8")
        self.assertIn("possible_unclear_requirement", events)

    def test_clear_cases_are_not_uncertain(self) -> None:
        self.runtime.handle(self.event("prompt_submit", prompt="go", turn_id="t1"))
        self.assertEqual(self.shell("pytest tests/test_release.py").message_class, "none")
        self.assertEqual(self.shell("npm publish").action, "deny")

    # Finding 6: compaction keeps the turn and its approvals.
    def test_compact_session_start_keeps_turn_state(self) -> None:
        self.runtime.handle(self.event("session_start", source="startup"))
        self.runtime.handle(self.event("prompt_submit", prompt="MAI approve push", turn_id="t1"))
        self.runtime.handle(self.event("session_start", source="compact"))
        self.assertEqual(self.shell("git push origin main").action, "none")

    # Finding 7: a mismatched turn does not burn the approval.
    def test_turn_mismatch_does_not_burn_approval(self) -> None:
        self.runtime.handle(self.event("prompt_submit", prompt="MAI approve write", turn_id="t1"))
        self.assertEqual(self.pre(self.write(self.secret), turn_id="other").action, "deny")
        self.assertEqual(self.pre(self.write(self.secret), turn_id="t1").action, "none")

    def test_write_approval_cannot_be_spent_on_hook_settings(self) -> None:
        self.runtime.handle(self.event("prompt_submit", prompt="MAI approve write", turn_id="t1"))
        response = self.pre(self.write(self.settings))
        self.assertEqual(response.action, "deny")
        self.assertEqual(response.detail["approval"], "config")
        self.assertEqual(self.pre(self.write(self.secret)).action, "none")

    def test_multi_file_action_does_not_consume_partial_approvals(self) -> None:
        self.runtime.handle(self.event("prompt_submit", prompt="MAI approve write", turn_id="t1"))
        self.assertEqual(self.pre(self.write(self.secret), self.write(self.settings)).action, "deny")
        # The write approval is still there for the action the user meant.
        self.assertEqual(self.pre(self.write(self.secret)).action, "none")

    # Finding 3: crash damage does not disable MAI.
    def test_truncated_evidence_log_is_quarantined_and_chain_continues(self) -> None:
        self.runtime.handle(self.event("session_start", source="startup"))
        with open(self.store.evidence_path, "ab") as stream:
            stream.write(b'{"partial')
        response = self.runtime.handle(self.event("prompt_submit", prompt="hi", turn_id="t1"))
        self.assertIsNotNone(response.decision.evidence_reference)
        last = json.loads(self.store.evidence_path.read_text(encoding="utf-8").splitlines()[-1])
        self.assertTrue(last.get("chain_break") or any(
            json.loads(line).get("chain_break")
            for line in self.store.evidence_path.read_text(encoding="utf-8").splitlines()))
        self.assertTrue(any(self.store.quarantine.iterdir()))

    def test_stale_pending_marker_from_crash_is_recovered(self) -> None:
        self.runtime.handle(self.event("session_start", source="startup"))
        state = self.store._read_unlocked()
        self.store.pending_path.write_text(json.dumps(
            {"state_version": state["state_version"] + 1, "event": "x"}), encoding="utf-8")
        self.store.reconcile()
        self.store.reconcile()  # idempotent
        self.assertFalse(self.store.pending_path.exists())


class FallbackAndInstallerTests(unittest.TestCase):
    # Finding 2: when the runtime fails, hook-setting writes stay closed.
    def test_fallback_treats_settings_writes_as_protected(self) -> None:
        payload = {"tool_name": "Write",
                   "tool_input": {"file_path": "C:\\p\\.claude\\settings.local.json"}}
        self.assertTrue(cli._looks_protected(payload))
        self.assertFalse(cli._looks_protected(
            {"tool_name": "Write", "tool_input": {"file_path": "C:\\p\\src\\a.py"}}))

    # Finding 8: installer keeps user hooks and refuses bad settings safely.
    def test_strip_keeps_user_hooks_in_shared_entry(self) -> None:
        entries = [{"matcher": "*", "hooks": [
            {"type": "command", "command": "python mai_cli.py hook claude-code"},
            {"type": "command", "command": "my-linter"}]}]
        self.assertEqual(cli._strip_mai(entries)[0]["hooks"],
                         [{"type": "command", "command": "my-linter"}])

    def test_invalid_settings_json_is_reported_not_crashed(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.local.json"
            path.write_text("{not json", encoding="utf-8")
            with self.assertRaises(InstallationError):
                cli._read_config(path)

    def test_hook_command_has_no_quotes(self) -> None:
        class Fake:
            entry = Path(__file__).resolve()
        command = cli._command(Fake(), "claude-code")
        self.assertNotIn('"', command)
        self.assertNotIn(" &", command)


class NonAsciiOutputTests(unittest.TestCase):
    """2026-12-14: a Hebrew checkpoint summary crashed the CLI on a cp1252 pipe (Windows)."""

    def run_cli(self, *args: str) -> subprocess.CompletedProcess:
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONIOENCODING", "PYTHONUTF8")}
        env["PYTHONIOENCODING"] = "cp1252"  # the Windows pipe default, forced on every system
        cli_path = Path(__file__).resolve().parents[1] / "mai_cli.py"
        # No -I: it implies -E, which would ignore PYTHONIOENCODING.
        return subprocess.run([sys.executable, "-X", "utf8=0", str(cli_path), *args],
                              env=env, capture_output=True)

    def test_hebrew_checkpoint_summary_prints_as_utf8(self) -> None:
        result = self.run_cli("checkpoint", "בדיקה עברית: \"מאשר\"")
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", "replace"))
        self.assertIn("בדיקה עברית", result.stdout.decode("utf-8"))

    def test_hebrew_summary_command_does_not_crash(self) -> None:
        result = self.run_cli("summary", "סיכום קצר")
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", "replace"))
        self.assertIn("MAI conversation summary", result.stdout.decode("utf-8"))


if __name__ == "__main__":
    unittest.main()
