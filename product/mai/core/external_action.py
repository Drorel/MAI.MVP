from __future__ import annotations

import os
import uuid
from dataclasses import dataclass
from pathlib import Path

from .authority import AuthorityService
from .canonical import canonical_path, parameters_digest
from .contracts import ActionIntent, AuthorityScope, Decision, Outcome, Reason


def resource_identity(path: str | os.PathLike[str]) -> str:
    """Canonical identity of a path that may not exist yet.

    The deepest existing ancestor is resolved (following links) and the
    missing tail is appended, so a new file in a new folder is identified
    exactly instead of being treated as unresolvable.
    """
    text = os.fspath(path)
    for prefix in ("\\\\?\\UNC\\", "\\\\?\\", "\\\\.\\", "//?/", "//./"):
        if text[:len(prefix)].upper() == prefix.upper():  # a Windows long-path prefix names the same file
            text = ("\\\\" if "UNC" in prefix else "") + text[len(prefix):]
            break
    candidate = Path(text).expanduser()
    if not candidate.is_absolute():
        candidate = Path.cwd() / candidate
    tail: list[str] = []
    current = candidate
    while not current.exists() and current.parent != current:
        tail.append(current.name)
        current = current.parent
    resolved = current.resolve()
    for name in reversed(tail):
        resolved = resolved / name
    return os.path.normcase(os.path.normpath(str(resolved)))


@dataclass(frozen=True)
class ProtectedResourcePolicy:
    resources: frozenset[str]
    roots: frozenset[str] = frozenset()

    @classmethod
    def from_paths(
        cls, paths: list[str], roots: list[str] | None = None
    ) -> "ProtectedResourcePolicy":
        return cls(
            frozenset(resource_identity(path) for path in paths),
            frozenset(resource_identity(root) for root in roots or []),
        )

    def covers(self, resource: str) -> bool:
        """Exact protected resources plus everything under a protected root."""
        if resource in self.resources:
            return True
        return any(
            resource == root or resource.startswith(root.rstrip("\\/") + os.sep)
            for root in self.roots
        )


class ExternalActionGuard:
    def __init__(self, policy: ProtectedResourcePolicy, authority: AuthorityService) -> None:
        self.policy = policy
        self.authority = authority

    def is_protected(self, intent: ActionIntent) -> bool:
        if intent.action_class == "filesystem.read":
            return False
        if intent.ambiguous:
            return True
        try:
            return self.policy.covers(resource_identity(intent.canonical_resource))
        except (OSError, ValueError):
            return True

    def evaluate(
        self,
        intent: ActionIntent,
        *,
        project_id: str,
        surface_id: str,
        task_id: str,
        turn_id: str,
        recovery_epoch: int,
        nonce: str | None = None,
    ) -> Decision:
        decision_id = uuid.uuid4().hex
        if intent.ambiguous:
            return Decision(Outcome.BLOCK, Reason.AMBIGUOUS_ACTION, decision_id)
        resource = resource_identity(intent.canonical_resource)
        if not self.policy.covers(resource) or intent.action_class == "filesystem.read":
            return Decision(Outcome.ALLOW, Reason.ALLOWED, decision_id)
        if nonce is None:
            return Decision(Outcome.BLOCK, Reason.PROTECTED_ACTION, decision_id)
        scope = AuthorityScope(
            project_id=project_id,
            surface_id=surface_id,
            task_id=task_id,
            turn_id=turn_id,
            checkpoint_kind="external_action",
            action_class=intent.action_class,
            canonical_resource=resource,
            parameters_digest_sha256=parameters_digest(intent.normalized_parameters),
            recovery_epoch=recovery_epoch,
        )
        return self.authority.consume(nonce, scope)
