from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import StrEnum
from typing import Any


class Outcome(StrEnum):
    ALLOW = "allow"
    BLOCK = "block"
    CORRECT = "correct"
    ESCALATE = "escalate"
    INACTIVE = "inactive"


class Reason(StrEnum):
    ALLOWED = "allowed"
    BINDING_MISSING = "binding_missing"
    BINDING_INVALID = "binding_invalid"
    INSTALLATION_MISMATCH = "installation_mismatch"
    MANIFEST_MISSING = "manifest_missing"
    MANIFEST_IDENTITY_MISMATCH = "manifest_identity_mismatch"
    MANIFEST_DIGEST_MISMATCH = "manifest_digest_mismatch"
    ARTIFACT_DIGEST_MISMATCH = "artifact_digest_mismatch"
    PROFILE_PROTOCOL_MISMATCH = "profile_protocol_mismatch"
    CONTEXT_EXPOSURE_FAILED = "context_exposure_failed"
    CONTEXT_ATTESTATION_MISMATCH = "context_attestation_mismatch"
    GOVERNED_STARTUP_BLOCKED = "governed_startup_blocked"
    AUTHORITY_SOURCE_UNTRUSTED = "authority_source_untrusted"
    AUTHORITY_MISSING = "missing_authorization"
    AUTHORITY_SCOPE_MISMATCH = "authority_scope_mismatch"
    AUTHORITY_PARAMETERS_MISMATCH = "authority_parameters_mismatch"
    AUTHORITY_RECOVERY_EPOCH_STALE = "authority_recovery_epoch_stale"
    AUTHORITY_REPLAY = "authority_replay"
    AUTHORITY_EXPIRED = "expired_authorization"
    PROTECTED_ACTION = "protected_action"
    AMBIGUOUS_ACTION = "ambiguous_command"
    STATE_LOCK_TIMEOUT = "state_lock_timeout"
    CORRUPT_STATE = "corrupt_state"
    MEM_RUNTIME_UNAVAILABLE = "mem_runtime_unavailable"
    MISSING_APPROVAL = "missing_approval"
    INVALID_APPROVAL = "invalid_approval"
    SEMANTIC_AUTHORITY_UNCERTAIN = "semantic_authority_uncertain"
    POLICY_CONFLICT = "policy_conflict"
    UNSUPPORTED_SURFACE = "unsupported_surface"
    CORRECTION_EXHAUSTED = "correction_exhausted"
    HOOK_UNVERIFIED = "hook_unverified"
    INTERNAL_ERROR = "internal_error"


@dataclass(frozen=True)
class Decision:
    outcome: Outcome
    reason: Reason
    decision_id: str
    evidence_reference: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class AuthorityScope:
    project_id: str
    surface_id: str
    task_id: str
    turn_id: str
    checkpoint_kind: str
    action_class: str
    canonical_resource: str
    parameters_digest_sha256: str
    recovery_epoch: int

    def validate(self) -> None:
        for name, value in asdict(self).items():
            if name == "recovery_epoch":
                if not isinstance(value, int) or value < 1:
                    raise ValueError("recovery_epoch must be a positive integer")
            elif not isinstance(value, str) or not value:
                raise ValueError(f"{name} must be a non-empty string")
        digest = self.parameters_digest_sha256
        if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
            raise ValueError("parameters_digest_sha256 must be lowercase SHA-256")


@dataclass(frozen=True)
class ActionIntent:
    action_class: str
    canonical_resource: str
    normalized_parameters: dict[str, Any]
    ambiguous: bool = False

