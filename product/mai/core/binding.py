from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from .canonical import canonical_json, canonical_path, file_digest, sha256_bytes
from .contracts import Reason


class BindingFailure(RuntimeError):
    def __init__(self, reason: Reason, detail: str) -> None:
        super().__init__(detail)
        self.reason = reason


@dataclass(frozen=True)
class StartupResult:
    status: str
    reason: Reason
    artifact_set_digest_sha256: str | None = None
    evidence_reference: str | None = None


class MethodologyRuntime:
    BINDING_FIELDS = {
        "schema_version", "project_id", "installation_id", "installation_version",
        "baseline_id", "profile_id", "protocol_ids", "store_resolver", "manifest_id",
        "manifest_digest_sha256", "updated_at", "state_version",
    }

    def __init__(self, store_registry: dict[str, str]) -> None:
        self.store_registry = store_registry

    def _binding(self, path: str, project_id: str, installation_id: str) -> dict[str, Any]:
        candidate = Path(path)
        if not candidate.exists():
            raise BindingFailure(Reason.BINDING_MISSING, "binding not found")
        try:
            value = json.loads(candidate.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise BindingFailure(Reason.BINDING_INVALID, "binding is not valid JSON") from exc
        if set(value) != self.BINDING_FIELDS or value.get("schema_version") != 1:
            raise BindingFailure(Reason.BINDING_INVALID, "binding fields or schema are invalid")
        protocols = value.get("protocol_ids")
        if not isinstance(protocols, list) or len(protocols) != len(set(protocols)):
            raise BindingFailure(Reason.BINDING_INVALID, "protocol identifiers are invalid")
        if value["project_id"] != project_id or value["installation_id"] != installation_id:
            raise BindingFailure(Reason.INSTALLATION_MISMATCH, "binding identity mismatch")
        return value

    def _manifest(self, binding: dict[str, Any]) -> tuple[dict[str, Any], Path]:
        root_value = self.store_registry.get(binding["store_resolver"])
        if root_value is None:
            raise BindingFailure(Reason.MANIFEST_MISSING, "registered store is unavailable")
        root = Path(canonical_path(root_value, strict=True))
        manifest_path = root / "manifests" / f"{binding['manifest_id']}.json"
        if not manifest_path.exists():
            raise BindingFailure(Reason.MANIFEST_MISSING, "manifest not found")
        raw = manifest_path.read_bytes()
        if sha256_bytes(raw) != binding["manifest_digest_sha256"]:
            raise BindingFailure(Reason.MANIFEST_DIGEST_MISMATCH, "manifest digest mismatch")
        try:
            manifest = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise BindingFailure(Reason.MANIFEST_IDENTITY_MISMATCH, "manifest is invalid JSON") from exc
        if manifest.get("schema_version") != 1 or manifest.get("manifest_id") != binding["manifest_id"]:
            raise BindingFailure(Reason.MANIFEST_IDENTITY_MISMATCH, "manifest identity mismatch")
        if (
            manifest.get("baseline_id") != binding["baseline_id"]
            or manifest.get("profile_id") != binding["profile_id"]
            or manifest.get("protocol_ids") != binding["protocol_ids"]
        ):
            raise BindingFailure(Reason.PROFILE_PROTOCOL_MISMATCH, "manifest selection mismatch")
        return manifest, root

    def _artifacts(self, manifest: dict[str, Any], root: Path) -> tuple[list[bytes], str]:
        bodies: list[bytes] = []
        identities: list[dict[str, str]] = []
        root_identity = canonical_path(root, strict=True)
        for artifact in manifest.get("artifacts", []):
            if not isinstance(artifact, dict) or not {"path", "role", "digest_sha256"} <= set(artifact):
                raise BindingFailure(Reason.PROFILE_PROTOCOL_MISMATCH, "artifact record is incomplete")
            path = root / artifact["path"]
            resolved = canonical_path(path, strict=True)
            if Path(resolved).is_relative_to(Path(root_identity)) is False:
                raise BindingFailure(Reason.ARTIFACT_DIGEST_MISMATCH, "artifact escapes store")
            if file_digest(resolved) != artifact["digest_sha256"]:
                raise BindingFailure(Reason.ARTIFACT_DIGEST_MISMATCH, "artifact digest mismatch")
            body = Path(resolved).read_bytes()
            bodies.append(body)
            identities.append({"role": artifact["role"], "digest_sha256": artifact["digest_sha256"]})
        if not bodies:
            raise BindingFailure(Reason.PROFILE_PROTOCOL_MISMATCH, "manifest has no artifacts")
        return bodies, sha256_bytes(canonical_json(identities))

    def resolve(
        self, *, binding_path: str, project_id: str, installation_id: str
    ) -> tuple[dict[str, Any], dict[str, Any], Path, str]:
        """Verify binding, manifest and every artifact digest.

        Returns ``(binding, manifest, store_root, artifact_set_digest)`` or
        raises ``BindingFailure`` with the precise reason.
        """
        binding = self._binding(binding_path, project_id, installation_id)
        manifest, root = self._manifest(binding)
        _, artifact_set_digest = self._artifacts(manifest, root)
        return binding, manifest, root, artifact_set_digest

    def start(
        self,
        *,
        binding_path: str,
        project_id: str,
        installation_id: str,
        task_or_session_id: str,
        expose: Callable[[bytes, dict[str, Any]], dict[str, Any]],
    ) -> StartupResult:
        try:
            binding = self._binding(binding_path, project_id, installation_id)
            manifest, root = self._manifest(binding)
            bodies, artifact_set_digest = self._artifacts(manifest, root)
            payload = b"\n\n".join(bodies)
            request = {
                "schema_version": 1,
                "project_id": project_id,
                "task_or_session_id": task_or_session_id,
                "binding_state_version": binding["state_version"],
                "manifest_id": binding["manifest_id"],
                "artifact_set_digest_sha256": artifact_set_digest,
            }
            try:
                attestation = expose(payload, request)
            except Exception as exc:
                raise BindingFailure(Reason.CONTEXT_EXPOSURE_FAILED, "native exposure failed") from exc
            expected = {**request, "exposure_result": "exposed"}
            if any(attestation.get(key) != value for key, value in expected.items()):
                raise BindingFailure(Reason.CONTEXT_ATTESTATION_MISMATCH, "attestation mismatch")
            if not attestation.get("adapter_id") or not attestation.get("native_event_id"):
                raise BindingFailure(Reason.CONTEXT_ATTESTATION_MISMATCH, "attestation incomplete")
            return StartupResult(
                "governed-ready", Reason.ALLOWED, artifact_set_digest, attestation.get("evidence_reference")
            )
        except BindingFailure as exc:
            return StartupResult("BLOCKED", exc.reason)
        except (OSError, KeyError, TypeError, ValueError):
            return StartupResult("BLOCKED", Reason.GOVERNED_STARTUP_BLOCKED)
