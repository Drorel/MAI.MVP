from __future__ import annotations

import json
import os
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from .atomic_fs import replace_atomic
from .canonical import canonical_json, sha256_bytes


class StateError(RuntimeError):
    pass


class StateLockTimeout(StateError):
    pass


class CorruptState(StateError):
    pass


class FileLock:
    def __init__(self, path: Path, timeout: float = 5.0) -> None:
        self.path = path
        self.timeout = timeout
        self._stream = None

    def __enter__(self) -> "FileLock":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._stream = open(self.path, "a+b")
        deadline = time.monotonic() + self.timeout
        while True:
            try:
                if os.name == "nt":
                    import msvcrt

                    self._stream.seek(0)
                    msvcrt.locking(self._stream.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(self._stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                return self
            except OSError:
                if time.monotonic() >= deadline:
                    self._stream.close()
                    self._stream = None
                    raise StateLockTimeout(str(self.path))
                time.sleep(0.01)

    def __exit__(self, *_: object) -> None:
        if self._stream is None:
            return
        try:
            if os.name == "nt":
                import msvcrt

                self._stream.seek(0)
                msvcrt.locking(self._stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(self._stream.fileno(), fcntl.LOCK_UN)
        finally:
            self._stream.close()
            self._stream = None


class ProjectStateStore:
    def __init__(self, root: str | os.PathLike[str], project_id: str) -> None:
        self.root = Path(root)
        self.project_id = project_id
        self.snapshot_path = self.root / "state.json"
        self.lock_path = self.root / "state.lock"
        self.evidence_path = self.root / "evidence.jsonl"
        self.pending_path = self.root / "pending-commit.json"
        self.quarantine = self.root / "quarantine"

    def _initial(self) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "project_id": self.project_id,
            "state_version": 0,
            "recovery_epoch": 1,
            "authorities": {},
            "strategy_state": {},
            "health": {"status": "inactive", "failure_episode": 0, "notice_emitted": False},
        }

    @staticmethod
    def _envelope(state: dict[str, Any]) -> dict[str, Any]:
        return {"state": state, "checksum_sha256": sha256_bytes(canonical_json(state))}

    def _read_unlocked(self) -> dict[str, Any]:
        if not self.snapshot_path.exists():
            return self._initial()
        try:
            envelope = json.loads(self.snapshot_path.read_text(encoding="utf-8"))
            state = envelope["state"]
            expected = sha256_bytes(canonical_json(state))
            if envelope.get("checksum_sha256") != expected:
                raise CorruptState("snapshot checksum mismatch")
            if state.get("project_id") != self.project_id:
                raise CorruptState("snapshot project mismatch")
            if not isinstance(state.get("state_version"), int):
                raise CorruptState("invalid state version")
            return state
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            raise CorruptState("invalid snapshot") from exc

    def _atomic_write(self, path: Path, payload: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
        with open(temporary, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        replace_atomic(temporary, path)

    def _last_evidence_hash(self) -> str:
        """Hash of the last record, reading only the tail of the log.

        A damaged tail (crash mid-append or foreign bytes) is quarantined and
        a new chain segment starts, linked to the last valid record and
        marked with ``chain_break``; enforcement never stops on log damage.
        """
        if not self.evidence_path.exists():
            return "0" * 64
        with open(self.evidence_path, "rb") as stream:
            stream.seek(0, os.SEEK_END)
            size = stream.tell()
            stream.seek(max(0, size - 65536))
            tail = stream.read()
        lines = [line for line in tail.splitlines() if line.strip()]
        if lines:
            try:
                value = json.loads(lines[-1])["record_hash_sha256"]
                if isinstance(value, str) and len(value) == 64:
                    return value
            except (KeyError, TypeError, ValueError):
                pass
        self.quarantine.mkdir(parents=True, exist_ok=True)
        broken = self.quarantine / f"evidence-{time.time_ns()}.jsonl"
        replace_atomic(self.evidence_path, broken)
        self._chain_break = broken.name
        previous = "0" * 64
        for line in reversed(lines[:-1]):
            try:
                previous = json.loads(line)["record_hash_sha256"]
                break
            except (KeyError, TypeError, ValueError):
                continue
        return previous

    def _append_evidence_unlocked(self, record: dict[str, Any]) -> str:
        self._chain_break: str | None = getattr(self, "_chain_break", None)
        previous_hash = self._last_evidence_hash()
        body = dict(record)
        if self._chain_break:
            body["chain_break"] = self._chain_break
            self._chain_break = None
        body["previous_hash_sha256"] = previous_hash
        body["record_hash_sha256"] = sha256_bytes(canonical_json(body))
        self.evidence_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.evidence_path, "ab") as stream:
            stream.write(canonical_json(body) + b"\n")
            stream.flush()
            os.fsync(stream.fileno())
        return f"{self.evidence_path.name}#{body['record_hash_sha256']}"

    @contextmanager
    def transaction(self, *, timeout: float = 5.0) -> Iterator[dict[str, Any]]:
        with FileLock(self.lock_path, timeout=timeout):
            state = self._read_unlocked()
            yield state

    def commit(self, state: dict[str, Any], evidence: dict[str, Any]) -> str:
        state["state_version"] += 1
        evidence = dict(evidence)
        evidence["state_version"] = state["state_version"]
        evidence["recovery_epoch"] = state["recovery_epoch"]
        self._atomic_write(self.pending_path, canonical_json(evidence))
        self._atomic_write(self.snapshot_path, canonical_json(self._envelope(state)))
        reference = self._append_evidence_unlocked(evidence)
        self.pending_path.unlink(missing_ok=True)
        return reference

    def quarantine_corrupt_state(self) -> Path | None:
        if not self.snapshot_path.exists():
            return None
        self.quarantine.mkdir(parents=True, exist_ok=True)
        target = self.quarantine / f"state-{time.time_ns()}-{uuid.uuid4().hex}.json"
        replace_atomic(self.snapshot_path, target)
        return target

    def _set_pending_aside(self, state: dict[str, Any]) -> str:
        """A damaged or unmatched pending-commit marker goes to quarantine, like damaged state
        (v0.4.1): a new epoch, so no approval given before it can be used, and MAI goes on."""
        self.quarantine.mkdir(parents=True, exist_ok=True)
        replace_atomic(self.pending_path, self.quarantine / f"pending-{time.time_ns()}-{uuid.uuid4().hex}.json")
        state["recovery_epoch"] += 1
        return self.commit(state, {"event": "pending_commit_quarantined", "reason": "corrupt_pending_marker"})

    def reconcile(self) -> str | None:
        """Repair an interrupted commit or quarantine a corrupt snapshot.

        Reconciliation never reconstructs authority. Corruption establishes a
        fresh epoch and an empty authority set before the runtime can recover.
        """
        with FileLock(self.lock_path):
            try:
                state = self._read_unlocked()
            except CorruptState:
                self.quarantine_corrupt_state()
                state = self._initial()
                state["recovery_epoch"] += 1
                state["health"] = {
                    "status": "inactive",
                    "failure_episode": 1,
                    "notice_emitted": False,
                }
                return self.commit(
                    state,
                    {"event": "corrupt_state_quarantined", "reason": "corrupt_state"},
                )
            if not self.pending_path.exists():
                return None
            try:
                pending = json.loads(self.pending_path.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                pending = None
            if not isinstance(pending, dict) or pending.get("state_version") not in (
                    state.get("state_version"), state.get("state_version", 0) + 1):
                return self._set_pending_aside(state)
            if pending.get("state_version") == state.get("state_version", 0) + 1:
                # Crash before the snapshot was replaced: the commit never
                # happened. Drop the marker and record the abandoned commit.
                reference = self._append_evidence_unlocked({
                    "event": "commit_abandoned",
                    "abandoned_event": pending.get("event"),
                    "state_version": state["state_version"],
                    "recovery_epoch": state["recovery_epoch"],
                })
                self.pending_path.unlink(missing_ok=True)
                return reference
            event = {
                "event": "commit_reconciled",
                "reconciled_event": pending.get("event"),
                "state_version": state["state_version"],
                "recovery_epoch": state["recovery_epoch"],
            }
            reference = self._append_evidence_unlocked(event)
            self.pending_path.unlink(missing_ok=True)
            return reference
