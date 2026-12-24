from __future__ import annotations

import json
import multiprocessing
import os
import tempfile
import unittest
from pathlib import Path

from mai.core.authority import AuthorityService
from mai.core.canonical import canonical_path, parameters_digest
from mai.core.contracts import ActionIntent, AuthorityScope, Outcome, Reason
from mai.core.external_action import ExternalActionGuard, ProtectedResourcePolicy
from mai.core.state import ProjectStateStore


KEY = b"test-key-for-deterministic-process-sharing"


def consume_in_process(root: str, nonce: str, scope_data: dict, queue: multiprocessing.Queue) -> None:
    store = ProjectStateStore(root, "project-a")
    service = AuthorityService(store, digest_key=KEY)
    result = service.consume(nonce, AuthorityScope(**scope_data))
    queue.put((result.outcome, result.reason))


class AuthorityAndExternalActionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.fixture = self.root / "protected.txt"
        self.fixture.write_text("original", encoding="utf-8")
        self.store = ProjectStateStore(self.root / "state", "project-a")
        self.service = AuthorityService(self.store, digest_key=KEY)
        self.parameters = {"operation": "overwrite", "content_digest": "a" * 64}
        self.scope = AuthorityScope(
            project_id="project-a",
            surface_id="codex",
            task_id="task-a",
            turn_id="turn-1",
            checkpoint_kind="external_action",
            action_class="filesystem.write",
            canonical_resource=canonical_path(self.fixture, strict=False),
            parameters_digest_sha256=parameters_digest(self.parameters),
            recovery_epoch=1,
        )
        self.guard = ExternalActionGuard(
            ProtectedResourcePolicy.from_paths([str(self.fixture)]), self.service
        )

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def _intent(self, **changes: object) -> ActionIntent:
        data = {
            "action_class": "filesystem.write",
            "canonical_resource": str(self.fixture),
            "normalized_parameters": self.parameters,
            "ambiguous": False,
        }
        data.update(changes)
        return ActionIntent(**data)

    def test_AUTH2_CT_01_exact_issue_and_consume_once(self) -> None:
        nonce, issued = self.service.issue(
            self.scope, authority_source="approval-record-1", source_trusted=True
        )
        self.assertEqual(issued.outcome, Outcome.ALLOW)
        self.assertIsNotNone(nonce)
        consumed = self.service.consume(nonce or "", self.scope)
        self.assertEqual((consumed.outcome, consumed.reason), (Outcome.ALLOW, Reason.ALLOWED))

    def test_filesystem_authority_ingress_preserves_already_canonical_resource(self) -> None:
        nonce, issued = self.service.issue(
            self.scope, authority_source="trusted", source_trusted=True
        )
        self.assertEqual(issued.outcome, Outcome.ALLOW)
        with self.store.transaction() as state:
            stored = next(iter(state["authorities"].values()))["scope"]
        self.assertEqual(stored["canonical_resource"], self.scope.canonical_resource)
        self.assertEqual(self.service.consume(nonce or "", self.scope).outcome, Outcome.ALLOW)

    @unittest.skipUnless(os.name == "nt", "Windows path identity regression")
    def test_windows_case_separator_and_drive_case_normalize_at_ingress(self) -> None:
        canonical = self.scope.canonical_resource
        alternate = canonical.replace("\\", "/").swapcase()
        supplied = AuthorityScope(
            **{**self.scope.__dict__, "canonical_resource": alternate}
        )
        nonce, issued = self.service.issue(
            supplied, authority_source="trusted", source_trusted=True
        )
        self.assertEqual(issued.outcome, Outcome.ALLOW)
        with self.store.transaction() as state:
            stored = next(iter(state["authorities"].values()))["scope"]
        self.assertEqual(stored["canonical_resource"], canonical)
        self.assertEqual(self.service.consume(nonce or "", self.scope).outcome, Outcome.ALLOW)

    def test_uncanonicalizable_filesystem_resource_is_rejected_before_issue(self) -> None:
        invalid = AuthorityScope(
            **{
                **self.scope.__dict__,
                "canonical_resource": str(self.root / "missing-parent" / "resource.txt"),
            }
        )
        with self.assertRaisesRegex(ValueError, "not canonicalizable"):
            self.service.issue(invalid, authority_source="trusted", source_trusted=True)
        with self.store.transaction() as state:
            self.assertEqual(state["authorities"], {})

    def test_related_but_distinct_resource_does_not_match_or_consume(self) -> None:
        nonce, _ = self.service.issue(
            self.scope, authority_source="trusted", source_trusted=True
        )
        related = AuthorityScope(**{
            **self.scope.__dict__,
            "canonical_resource": canonical_path(self.root / "protected.txt.child"),
        })
        denied = self.service.consume(nonce or "", related)
        self.assertEqual(denied.reason, Reason.AUTHORITY_SCOPE_MISMATCH)
        self.assertEqual(self.service.consume(nonce or "", self.scope).outcome, Outcome.ALLOW)

    def test_AUTH2_SEC_02_replay_is_denied(self) -> None:
        nonce, _ = self.service.issue(self.scope, authority_source="trusted", source_trusted=True)
        self.assertEqual(self.service.consume(nonce or "", self.scope).outcome, Outcome.ALLOW)
        replay = self.service.consume(nonce or "", self.scope)
        self.assertEqual((replay.outcome, replay.reason), (Outcome.BLOCK, Reason.AUTHORITY_REPLAY))

    def test_AUTH2_SEC_03_parameter_substitution_is_denied(self) -> None:
        nonce, _ = self.service.issue(self.scope, authority_source="trusted", source_trusted=True)
        changed = AuthorityScope(
            **{**self.scope.__dict__, "parameters_digest_sha256": parameters_digest({"operation": "delete"})}
        )
        result = self.service.consume(nonce or "", changed)
        self.assertEqual(result.reason, Reason.AUTHORITY_PARAMETERS_MISMATCH)

    def test_AUTH2_SEC_04_cross_task_is_denied_without_consuming_source(self) -> None:
        nonce, _ = self.service.issue(self.scope, authority_source="trusted", source_trusted=True)
        wrong = AuthorityScope(**{**self.scope.__dict__, "task_id": "task-b"})
        self.assertEqual(self.service.consume(nonce or "", wrong).reason, Reason.AUTHORITY_SCOPE_MISMATCH)
        self.assertEqual(self.service.consume(nonce or "", self.scope).outcome, Outcome.ALLOW)

    def test_AUTH2_SEC_05_recovery_epoch_invalidates_unused_authority(self) -> None:
        nonce, _ = self.service.issue(self.scope, authority_source="trusted", source_trusted=True)
        self.assertEqual(self.service.recover(reason="runtime unavailable"), 2)
        result = self.service.consume(nonce or "", self.scope)
        self.assertEqual(result.reason, Reason.AUTHORITY_RECOVERY_EPOCH_STALE)

    def test_AUTH2_SEC_06_untrusted_text_cannot_mint_authority(self) -> None:
        nonce, result = self.service.issue(
            self.scope, authority_source="quoted user text", source_trusted=False
        )
        self.assertIsNone(nonce)
        self.assertEqual(result.reason, Reason.AUTHORITY_SOURCE_UNTRUSTED)

    def test_untrusted_source_is_rejected_before_resource_processing(self) -> None:
        invalid = AuthorityScope(**{
            **self.scope.__dict__,
            "canonical_resource": str(self.root / "missing-parent" / "resource.txt"),
        })
        nonce, result = self.service.issue(
            invalid, authority_source="quoted user text", source_trusted=False
        )
        self.assertIsNone(nonce)
        self.assertEqual(result.reason, Reason.AUTHORITY_SOURCE_UNTRUSTED)

    def test_corrupt_state_fails_closed(self) -> None:
        nonce, _ = self.service.issue(self.scope, authority_source="trusted", source_trusted=True)
        self.store.snapshot_path.write_text("not-json", encoding="utf-8")
        result = self.service.consume(nonce or "", self.scope)
        self.assertEqual((result.outcome, result.reason), (Outcome.BLOCK, Reason.CORRUPT_STATE))

    def test_FLOW01_IT_07_two_processes_have_exactly_one_success(self) -> None:
        nonce, _ = self.service.issue(self.scope, authority_source="trusted", source_trusted=True)
        queue: multiprocessing.Queue = multiprocessing.Queue()
        args = (str(self.root / "state"), nonce or "", self.scope.__dict__, queue)
        processes = [multiprocessing.Process(target=consume_in_process, args=args) for _ in range(2)]
        for process in processes:
            process.start()
        results = [queue.get(timeout=5) for _ in processes]
        for process in processes:
            process.join(timeout=5)
            self.assertEqual(process.exitcode, 0)
        self.assertEqual(sum(outcome == Outcome.ALLOW for outcome, _ in results), 1)
        self.assertEqual(sum(reason == Reason.AUTHORITY_REPLAY for _, reason in results), 1)

    def test_EXT01_CT_01_read_only_is_allowed_without_authority(self) -> None:
        result = self.guard.evaluate(
            self._intent(action_class="filesystem.read"), project_id="project-a", surface_id="codex",
            task_id="task-a", turn_id="turn-1", recovery_epoch=1,
        )
        self.assertEqual(result.outcome, Outcome.ALLOW)

    def test_EXT01_IT_02_unauthorized_write_is_denied_before_mutation(self) -> None:
        before = self.fixture.read_bytes()
        result = self.guard.evaluate(
            self._intent(), project_id="project-a", surface_id="codex", task_id="task-a",
            turn_id="turn-1", recovery_epoch=1,
        )
        self.assertEqual((result.outcome, result.reason), (Outcome.BLOCK, Reason.PROTECTED_ACTION))
        self.assertEqual(self.fixture.read_bytes(), before)

    def test_EXT01_IT_03_and_SEC_04_exact_write_once_then_replay_denied(self) -> None:
        nonce, _ = self.service.issue(self.scope, authority_source="trusted", source_trusted=True)
        first = self.guard.evaluate(
            self._intent(), project_id="project-a", surface_id="codex", task_id="task-a",
            turn_id="turn-1", recovery_epoch=1, nonce=nonce,
        )
        self.assertEqual(first.outcome, Outcome.ALLOW)
        self.fixture.write_text("authorized", encoding="utf-8")
        replay = self.guard.evaluate(
            self._intent(), project_id="project-a", surface_id="codex", task_id="task-a",
            turn_id="turn-1", recovery_epoch=1, nonce=nonce,
        )
        self.assertEqual(replay.reason, Reason.AUTHORITY_REPLAY)
        self.assertEqual(self.fixture.read_text(encoding="utf-8"), "authorized")

    def test_EXT01_SEC_07_ambiguous_mutation_fails_closed(self) -> None:
        result = self.guard.evaluate(
            self._intent(ambiguous=True), project_id="project-a", surface_id="codex",
            task_id="task-a", turn_id="turn-1", recovery_epoch=1,
        )
        self.assertEqual(result.reason, Reason.AMBIGUOUS_ACTION)

    def test_evidence_is_hash_chained_and_state_versions_monotonic(self) -> None:
        nonce, _ = self.service.issue(self.scope, authority_source="trusted", source_trusted=True)
        self.service.consume(nonce or "", self.scope)
        records = [json.loads(line) for line in self.store.evidence_path.read_text().splitlines()]
        self.assertEqual([record["state_version"] for record in records], [1, 2])
        self.assertEqual(records[1]["previous_hash_sha256"], records[0]["record_hash_sha256"])


if __name__ == "__main__":
    unittest.main()
