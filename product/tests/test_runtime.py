from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from mai.core.authority import AuthorityService
from mai.core.contracts import Outcome, Reason
from mai.core.events import CoreEvent, NativeToolEvent
from mai.core.external_action import ExternalActionGuard, ProtectedResourcePolicy
from mai.core.runtime import MemRuntime, MethodologyContext
from mai.core.state import ProjectStateStore
from mai.core.strategies import CompletionStrategy

KEY = b"k" * 32


class RuntimeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.project = self.root / "project"
        self.project.mkdir()
        (self.project / "secret.cfg").write_text("x", encoding="utf-8")
        self.home = self.root / "home"
        self.home.mkdir()
        self.runtime = self._runtime()

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def _runtime(self, context: MethodologyContext | None = None) -> MemRuntime:
        store = ProjectStateStore(self.root / "state", "p-1")
        authority = AuthorityService(store, digest_key=KEY)
        policy = ProtectedResourcePolicy.from_paths(
            [str(self.project / "secret.cfg")], roots=[str(self.home)])
        ctx = context or MethodologyContext("METHODOLOGY", Reason.ALLOWED, "d" * 64)
        return MemRuntime(project_id="p-1", authority=authority,
                          guard=ExternalActionGuard(policy, authority),
                          completion=CompletionStrategy(2), context=lambda _s: ctx)

    def event(self, kind: str, *, session: str = "s1", **kw) -> CoreEvent:
        return CoreEvent(kind=kind, platform="test", session_id=session, cwd=str(self.project), **kw)

    def shell(self, command: str, session: str = "s1"):
        return self.runtime.handle(self.event("pre_tool", session=session, tools=(
            NativeToolEvent("shell", {"command": command, "cwd": str(self.project), "shell": "bash"}),)))

    def write(self, path: Path):
        return self.runtime.handle(self.event("pre_tool", tools=(
            NativeToolEvent("filesystem.write", {"path": str(path)}),)))

    def test_CTX_session_start_delivers_methodology_and_records_evidence(self) -> None:
        response = self.runtime.handle(self.event("session_start", source="startup"))
        self.assertEqual(response.context, "METHODOLOGY")
        self.assertIsNotNone(response.decision.evidence_reference)

    def test_CTX_unverified_methodology_is_reported_not_claimed(self) -> None:
        runtime = self._runtime(MethodologyContext(None, Reason.MANIFEST_DIGEST_MISMATCH))
        response = runtime.handle(self.event("session_start", source="startup"))
        self.assertEqual(response.decision.outcome, Outcome.INACTIVE)
        self.assertEqual(response.message_class, "methodology-unavailable")
        self.assertIsNone(response.context)

    def test_ordinary_work_is_not_blocked(self) -> None:
        self.runtime.handle(self.event("prompt_submit", prompt="please fix the bug"))
        self.assertEqual(self.shell("pytest -q").action, "none")
        self.assertEqual(self.write(self.project / "new" / "dir" / "file.py").action, "none")

    def test_EXT_push_denied_without_approval(self) -> None:
        self.runtime.handle(self.event("prompt_submit", prompt="push it"))
        response = self.shell("git push origin main")
        self.assertEqual(response.action, "deny")
        self.assertEqual(response.detail["approval"], "push")

    def test_EXT_user_approval_allows_exactly_once_then_replay_denied(self) -> None:
        self.runtime.handle(self.event("prompt_submit", prompt="looks good\nMAI approve push"))
        self.assertEqual(self.shell("git push origin main").action, "none")
        self.assertEqual(self.shell("git push origin main").action, "deny")

    def test_FLOW_approval_does_not_cross_turns_or_sessions(self) -> None:
        self.runtime.handle(self.event("prompt_submit", prompt="MAI approve push"))
        self.assertEqual(self.shell("git push origin main", session="s2").action, "deny")
        self.runtime.handle(self.event("prompt_submit", prompt="next task"))
        self.assertEqual(self.shell("git push origin main").action, "deny")

    def test_approval_text_inside_a_sentence_does_not_count(self) -> None:
        self.runtime.handle(self.event("prompt_submit", prompt="write 'MAI approve push' when ready"))
        self.assertEqual(self.shell("git push origin main").action, "deny")

    def test_EXT_protected_path_and_mai_home_need_approval(self) -> None:
        self.runtime.handle(self.event("prompt_submit", prompt="edit"))
        self.assertEqual(self.write(self.project / "secret.cfg").action, "deny")
        self.assertEqual(self.write(self.home / "projects" / "x" / "state.json").action, "deny")
        self.runtime.handle(self.event("prompt_submit", prompt="MAI approve write"))
        self.assertEqual(self.write(self.project / "secret.cfg").action, "none")

    def test_publication_tool_needs_publish_approval(self) -> None:
        self.runtime.handle(self.event("prompt_submit", prompt="MAI approve publish"))
        tool = (NativeToolEvent("tool", {"name": "mcp__github__merge_pull_request"}),)
        self.assertEqual(self.runtime.handle(self.event("pre_tool", tools=tool)).action, "none")
        self.assertEqual(self.runtime.handle(self.event("pre_tool", tools=tool)).action, "deny")

    def test_CONV_turn_without_changes_finishes_quietly(self) -> None:
        self.runtime.handle(self.event("prompt_submit", prompt="what is this?"))
        self.shell("ls")
        self.assertEqual(self.runtime.handle(self.event("stop")).action, "none")

    def test_CONV_change_requires_checkpoint_then_completes(self) -> None:
        self.runtime.handle(self.event("prompt_submit", prompt="fix"))
        self.write(self.project / "a.py")
        first = self.runtime.handle(self.event("stop"))
        self.assertEqual(first.action, "block")
        self.assertEqual(first.message_class, "completion-checkpoint-required")
        self.assertEqual(self.shell('python mai_cli.py checkpoint "fixed a.py; tests pass"').message_class,
                         "checkpoint-recorded")
        self.assertEqual(self.runtime.handle(self.event("stop")).action, "none")

    def test_CONV_change_after_checkpoint_needs_a_new_one(self) -> None:
        self.runtime.handle(self.event("prompt_submit", prompt="fix"))
        self.shell("python mai_cli.py checkpoint early")
        self.write(self.project / "a.py")
        self.assertEqual(self.runtime.handle(self.event("stop")).action, "block")

    def test_CONV_correction_is_bounded_no_loop(self) -> None:
        self.runtime.handle(self.event("prompt_submit", prompt="fix"))
        self.write(self.project / "a.py")
        actions = [self.runtime.handle(self.event("stop", stop_hook_active=i > 0)).action for i in range(3)]
        self.assertEqual(actions, ["block", "block", "none"])
        last = self.runtime.handle(self.event("stop", stop_hook_active=True))
        self.assertEqual(last.message_class, "completion-unresolved")

    def test_FAIL_recovery_epoch_invalidates_unused_approval(self) -> None:
        self.runtime.handle(self.event("prompt_submit", prompt="MAI approve push"))
        self.runtime.authority.recover(reason="test")
        self.assertEqual(self.shell("git push origin main").action, "deny")


if __name__ == "__main__":
    unittest.main()
