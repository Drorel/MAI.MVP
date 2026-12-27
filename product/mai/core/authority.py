from __future__ import annotations

import hashlib
import hmac
import secrets
import time
import uuid
from dataclasses import asdict, replace
from typing import Callable

from .contracts import AuthorityScope, Decision, Outcome, Reason
from .canonical import canonical_path
from .state import CorruptState, ProjectStateStore, StateLockTimeout


class AuthorityService:
    def __init__(
        self,
        store: ProjectStateStore,
        *,
        clock: Callable[[], float] = time.time,
        digest_key: bytes,
    ) -> None:
        if len(digest_key) < 32:
            raise ValueError("digest_key must contain at least 32 bytes")
        self.store = store
        self.clock = clock
        self.digest_key = digest_key

    def _digest_nonce(self, nonce: str) -> str:
        return hmac.new(self.digest_key, nonce.encode("utf-8"), hashlib.sha256).hexdigest()

    @staticmethod
    def canonicalize_scope(scope: AuthorityScope) -> AuthorityScope:
        """Canonicalize trusted authority input before issue and persistence."""
        scope.validate()
        if not scope.action_class.startswith("filesystem."):
            return scope
        try:
            resource = canonical_path(scope.canonical_resource, strict=False)
        except (OSError, ValueError) as exc:
            raise ValueError("filesystem authority resource is not canonicalizable") from exc
        return replace(scope, canonical_resource=resource)

    def issue(
        self,
        scope: AuthorityScope,
        *,
        authority_source: str,
        source_trusted: bool,
        ttl_seconds: int = 300,
    ) -> tuple[str | None, Decision]:
        decision_id = uuid.uuid4().hex
        if not source_trusted or not authority_source:
            return None, Decision(Outcome.BLOCK, Reason.AUTHORITY_SOURCE_UNTRUSTED, decision_id)
        scope = self.canonicalize_scope(scope)
        if ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be positive")
        nonce = secrets.token_urlsafe(32)
        nonce_digest = self._digest_nonce(nonce)
        try:
            with self.store.transaction() as state:
                if state["recovery_epoch"] != scope.recovery_epoch:
                    return None, Decision(
                        Outcome.BLOCK, Reason.AUTHORITY_RECOVERY_EPOCH_STALE, decision_id
                    )
                state["authorities"][nonce_digest] = {
                    "scope": asdict(scope),
                    "authority_source": authority_source,
                    "issued_at": self.clock(),
                    "expires_at": self.clock() + ttl_seconds,
                    "consumed": False,
                }
                reference = self.store.commit(
                    state,
                    {"event": "authority_issued", "decision_id": decision_id, "nonce_digest": nonce_digest},
                )
        except StateLockTimeout:
            return None, Decision(Outcome.BLOCK, Reason.STATE_LOCK_TIMEOUT, decision_id)
        except CorruptState:
            return None, Decision(Outcome.BLOCK, Reason.CORRUPT_STATE, decision_id)
        return nonce, Decision(Outcome.ALLOW, Reason.ALLOWED, decision_id, reference)

    def digest_of(self, nonce: str) -> str:
        """What a caller may keep instead of the nonce itself."""
        return self._digest_nonce(nonce)

    def refusal(self, state: dict, nonce_digest: str | None) -> Reason | None:
        """Why this authority cannot be used now, whatever it is for, or None."""
        record = state["authorities"].get(nonce_digest)
        if record is None:
            return Reason.AUTHORITY_MISSING
        if record["consumed"]:
            return Reason.AUTHORITY_REPLAY
        if record["expires_at"] < self.clock():
            return Reason.AUTHORITY_EXPIRED
        if record["scope"]["recovery_epoch"] != state["recovery_epoch"]:
            return Reason.AUTHORITY_RECOVERY_EPOCH_STALE
        return None

    def consume(self, nonce: str, expected_scope: AuthorityScope) -> Decision:
        return self.consume_digest(self._digest_nonce(nonce), expected_scope)

    def consume_digest(self, nonce_digest: str, expected_scope: AuthorityScope) -> Decision:
        expected_scope.validate()
        decision_id = uuid.uuid4().hex
        try:
            with self.store.transaction() as state:
                record = state["authorities"].get(nonce_digest)
                reason = self.refusal(state, nonce_digest)
                if reason is not None:
                    pass
                elif record["scope"]["parameters_digest_sha256"] != expected_scope.parameters_digest_sha256:
                    reason = Reason.AUTHORITY_PARAMETERS_MISMATCH
                elif record["scope"] != asdict(expected_scope):
                    reason = Reason.AUTHORITY_SCOPE_MISMATCH
                if reason is not None:
                    reference = self.store.commit(
                        state,
                        {"event": "authority_denied", "decision_id": decision_id, "reason": reason, "nonce_digest": nonce_digest},
                    )
                    return Decision(Outcome.BLOCK, reason, decision_id, reference)
                record["consumed"] = True
                reference = self.store.commit(
                    state,
                    {"event": "authority_consumed", "decision_id": decision_id, "nonce_digest": nonce_digest},
                )
                return Decision(Outcome.ALLOW, Reason.ALLOWED, decision_id, reference)
        except StateLockTimeout:
            return Decision(Outcome.BLOCK, Reason.STATE_LOCK_TIMEOUT, decision_id)
        except CorruptState:
            return Decision(Outcome.BLOCK, Reason.CORRUPT_STATE, decision_id)

    def give_back(self, nonce_digest: str) -> bool:
        """Reopen an authority whose action did not run (R17). Nothing else about it changes: it keeps its
        scope and its expiry, and one that expired or belongs to an earlier recovery epoch stays closed."""
        with self.store.transaction() as state:
            record = state["authorities"].get(nonce_digest)
            if (record is None or not record["consumed"] or record["expires_at"] < self.clock()
                    or record["scope"]["recovery_epoch"] != state["recovery_epoch"]):
                return False
            record["consumed"] = False
            self.store.commit(state, {"event": "authority_given_back", "nonce_digest": nonce_digest})
            return True

    def recover(self, *, reason: str) -> int:
        with self.store.transaction() as state:
            state["recovery_epoch"] += 1
            reference = self.store.commit(state, {"event": "recovery", "reason": reason})
            del reference
            return state["recovery_epoch"]
