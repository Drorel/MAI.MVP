from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Sequence
from urllib.parse import urlsplit, urlunsplit

from .canonical import canonical_path, sha256_bytes
from .canonical import parameters_digest
from .contracts import ActionIntent, AuthorityScope, Decision, Outcome, Reason
from .authority import AuthorityService


class RepositoryIdentityError(RuntimeError):
    pass


@dataclass(frozen=True)
class RepositoryIdentity:
    worktree: str
    git_directory: str
    repository_fingerprint_sha256: str
    remote_name: str
    remote_fingerprint_sha256: str
    branch: str


GitRunner = Callable[[Sequence[str]], str]


def _default_runner(argv: Sequence[str]) -> str:
    completed = subprocess.run(
        list(argv), check=False, capture_output=True, text=True, timeout=10
    )
    if completed.returncode != 0:
        raise RepositoryIdentityError("git identity resolution failed")
    return completed.stdout.strip()


def canonical_remote(remote: str) -> str:
    """Return a credential-free canonical remote identity.

    SCP-style SSH, URL, and local-path remotes converge on stable forms. User
    information, query strings, and fragments are deliberately excluded.
    """
    if not isinstance(remote, str) or not remote.strip():
        raise RepositoryIdentityError("remote URL is missing")
    value = remote.strip()
    scp = re.fullmatch(r"(?:[^@/\s]+@)?([^:/\s]+):(.+)", value)
    if scp and "://" not in value:
        host, path = scp.groups()
        value = f"ssh://{host}/{path}"
    parsed = urlsplit(value)
    if parsed.scheme:
        if parsed.scheme.lower() == "file":
            path = canonical_path(parsed.path, strict=False)
            return f"file://{path}"
        host = (parsed.hostname or "").lower()
        if not host:
            raise RepositoryIdentityError("remote host is missing")
        port = f":{parsed.port}" if parsed.port else ""
        path = "/" + parsed.path.strip("/")
        if path.endswith(".git"):
            path = path[:-4]
        return urlunsplit((parsed.scheme.lower(), host + port, path, "", ""))
    path = canonical_path(value, strict=False)
    return f"file://{path}"


class RepositoryIdentityResolver:
    def __init__(self, runner: GitRunner = _default_runner) -> None:
        self.runner = runner

    def resolve(self, worktree: str, remote_name: str = "origin") -> RepositoryIdentity:
        root = canonical_path(worktree, strict=True)
        prefix = ["git", "-C", root]
        top = canonical_path(self.runner([*prefix, "rev-parse", "--show-toplevel"]), strict=True)
        git_dir = canonical_path(
            self.runner([*prefix, "rev-parse", "--absolute-git-dir"]), strict=True
        )
        remote = canonical_remote(
            self.runner([*prefix, "remote", "get-url", "--", remote_name])
        )
        branch = self.runner([*prefix, "symbolic-ref", "--quiet", "--short", "HEAD"])
        if not branch:
            raise RepositoryIdentityError("detached HEAD cannot be publication scope")
        repository_fingerprint = sha256_bytes(f"{top}\0{git_dir}".encode("utf-8"))
        return RepositoryIdentity(
            worktree=top,
            git_directory=git_dir,
            repository_fingerprint_sha256=repository_fingerprint,
            remote_name=remote_name,
            remote_fingerprint_sha256=sha256_bytes(remote.encode("utf-8")),
            branch=branch,
        )


class PublicationGuard:
    def __init__(self, authority: AuthorityService, resolver: RepositoryIdentityResolver) -> None:
        self.authority = authority
        self.resolver = resolver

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
        if intent.action_class != "git.publish" or intent.ambiguous:
            return Decision(Outcome.BLOCK, Reason.AMBIGUOUS_ACTION, "publication:normalize")
        remote_name = intent.normalized_parameters.get("remote") or "origin"
        refspec = intent.normalized_parameters.get("refspec")
        force_mode = intent.normalized_parameters.get("force_mode")
        if not isinstance(remote_name, str) or not isinstance(refspec, str) or not refspec:
            return Decision(Outcome.BLOCK, Reason.AMBIGUOUS_ACTION, "publication:scope")
        if force_mode not in {"none", "force", "force-with-lease"}:
            return Decision(Outcome.BLOCK, Reason.AMBIGUOUS_ACTION, "publication:scope")
        try:
            identity = self.resolver.resolve(intent.canonical_resource, remote_name)
        except (OSError, ValueError, RepositoryIdentityError):
            return Decision(Outcome.BLOCK, Reason.AMBIGUOUS_ACTION, "publication:identity")
        normalized = {
            "repository_fingerprint_sha256": identity.repository_fingerprint_sha256,
            "remote_name": identity.remote_name,
            "remote_fingerprint_sha256": identity.remote_fingerprint_sha256,
            "branch": identity.branch,
            "refspec": refspec,
            "force_mode": force_mode,
        }
        if nonce is None:
            return Decision(Outcome.BLOCK, Reason.PROTECTED_ACTION, "publication:authority")
        scope = AuthorityScope(
            project_id=project_id,
            surface_id=surface_id,
            task_id=task_id,
            turn_id=turn_id,
            checkpoint_kind="external_action",
            action_class="git.publish",
            canonical_resource=identity.repository_fingerprint_sha256,
            parameters_digest_sha256=parameters_digest(normalized),
            recovery_epoch=recovery_epoch,
        )
        return self.authority.consume(nonce, scope)
