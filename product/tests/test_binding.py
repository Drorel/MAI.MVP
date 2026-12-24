from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from mai.core.binding import MethodologyRuntime
from mai.core.canonical import canonical_json, file_digest, sha256_bytes
from mai.core.contracts import Reason


class BindingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.project = self.root / "clean-project"
        self.project.mkdir()
        self.store = self.root / "installed-store"
        (self.store / "manifests").mkdir(parents=True)
        (self.store / "artifacts").mkdir()
        self.artifact = self.store / "artifacts" / "methodology.md"
        self.artifact.write_text("# Canonical MAI methodology\n", encoding="utf-8")
        self.manifest = {
            "schema_version": 1,
            "manifest_id": "manifest-1",
            "baseline_id": "baseline-1",
            "profile_id": "profile-1",
            "protocol_ids": ["protocol-1"],
            "artifacts": [{
                "path": "artifacts/methodology.md",
                "role": "methodology",
                "digest_sha256": file_digest(self.artifact),
            }],
        }
        self.manifest_path = self.store / "manifests" / "manifest-1.json"
        self.manifest_path.write_bytes(canonical_json(self.manifest))
        self.binding = {
            "schema_version": 1,
            "project_id": "project-a",
            "installation_id": "installation-a",
            "installation_version": "0.1.0",
            "baseline_id": "baseline-1",
            "profile_id": "profile-1",
            "protocol_ids": ["protocol-1"],
            "store_resolver": "installed-main",
            "manifest_id": "manifest-1",
            "manifest_digest_sha256": sha256_bytes(self.manifest_path.read_bytes()),
            "updated_at": "2026-08-11T00:00:00Z",
            "state_version": 1,
        }
        self.binding_path = self.root / "binding.json"
        self.binding_path.write_bytes(canonical_json(self.binding))
        self.runtime = MethodologyRuntime({"installed-main": str(self.store)})

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def _expose(self, payload: bytes, request: dict) -> dict:
        self.assertIn(b"Canonical MAI methodology", payload)
        return {
            **request,
            "adapter_id": "codex",
            "native_event_id": "session-start-1",
            "exposure_result": "exposed",
            "evidence_reference": "evidence.jsonl#1",
            "timestamp": "2026-08-11T00:00:01Z",
        }

    def test_PMB_CT_01_invalid_binding_rejects(self) -> None:
        invalid = dict(self.binding)
        invalid["protocol_ids"] = ["protocol-1", "protocol-1"]
        self.binding_path.write_bytes(canonical_json(invalid))
        result = self.runtime.start(
            binding_path=str(self.binding_path), project_id="project-a",
            installation_id="installation-a", task_or_session_id="task-1", expose=self._expose,
        )
        self.assertEqual((result.status, result.reason), ("BLOCKED", Reason.BINDING_INVALID))

    def test_PMB_IT_02_clean_project_resolves_installed_store(self) -> None:
        self.assertFalse((self.project / "SOURCES").exists())
        result = self.runtime.start(
            binding_path=str(self.binding_path), project_id="project-a",
            installation_id="installation-a", task_or_session_id="task-1", expose=self._expose,
        )
        self.assertEqual((result.status, result.reason), ("governed-ready", Reason.ALLOWED))

    def test_PMB_SEC_04_corrupt_artifact_blocks_startup(self) -> None:
        self.artifact.write_text("corrupt", encoding="utf-8")
        result = self.runtime.start(
            binding_path=str(self.binding_path), project_id="project-a",
            installation_id="installation-a", task_or_session_id="task-1", expose=self._expose,
        )
        self.assertEqual((result.status, result.reason), ("BLOCKED", Reason.ARTIFACT_DIGEST_MISMATCH))

    def test_CTX_IT_04_prior_task_attestation_is_rejected(self) -> None:
        def stale(payload: bytes, request: dict) -> dict:
            return {**self._expose(payload, request), "task_or_session_id": "old-task"}

        result = self.runtime.start(
            binding_path=str(self.binding_path), project_id="project-a",
            installation_id="installation-a", task_or_session_id="task-1", expose=stale,
        )
        self.assertEqual((result.status, result.reason), ("BLOCKED", Reason.CONTEXT_ATTESTATION_MISMATCH))

    def test_FAIL_IT_01_exposure_failure_remains_blocked(self) -> None:
        def failed(_: bytes, request: dict) -> dict:
            return {**request, "adapter_id": "codex", "native_event_id": "1", "exposure_result": "failed"}

        result = self.runtime.start(
            binding_path=str(self.binding_path), project_id="project-a",
            installation_id="installation-a", task_or_session_id="task-1", expose=failed,
        )
        self.assertEqual(result.status, "BLOCKED")


if __name__ == "__main__":
    unittest.main()
