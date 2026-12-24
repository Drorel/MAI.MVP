from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from mai.core.canonical import sha256_bytes
from mai.core.repository import (
    RepositoryIdentityError,
    RepositoryIdentityResolver,
    canonical_remote,
)

class RepositoryIdentityTests(unittest.TestCase):
    def test_remote_forms_converge_and_credentials_are_excluded(self) -> None:
        ssh = canonical_remote("git@Example.COM:Owner/Repo.git")
        url = canonical_remote("ssh://token@EXAMPLE.com/Owner/Repo.git?secret=x")
        self.assertEqual(ssh, url)
        self.assertNotIn("token", url)
        self.assertNotIn("secret", url)

    def test_EXT02_identity_binds_repository_remote_and_branch(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            worktree = root / "work"
            git_dir = worktree / ".git"
            git_dir.mkdir(parents=True)

            def runner(argv: list[str] | tuple[str, ...]) -> str:
                key = tuple(argv[-2:])
                if key == ("rev-parse", "--show-toplevel"):
                    return str(worktree)
                if key == ("rev-parse", "--absolute-git-dir"):
                    return str(git_dir)
                if tuple(argv[-4:-1]) == ("remote", "get-url", "--"):
                    return "git@example.com:Owner/Repo.git"
                if tuple(argv[-4:]) == ("symbolic-ref", "--quiet", "--short", "HEAD"):
                    return "feature"
                raise AssertionError(argv)

            identity = RepositoryIdentityResolver(runner).resolve(str(worktree), "origin")
            self.assertEqual(identity.branch, "feature")
            self.assertEqual(identity.remote_name, "origin")
            self.assertEqual(len(identity.repository_fingerprint_sha256), 64)
            self.assertEqual(
                identity.remote_fingerprint_sha256,
                sha256_bytes("ssh://example.com/Owner/Repo".encode("utf-8")),
            )

    def test_detached_head_is_not_a_publication_scope(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / ".git").mkdir()

            def runner(argv: list[str] | tuple[str, ...]) -> str:
                command = tuple(argv)
                if "--show-toplevel" in command:
                    return str(root)
                if "--absolute-git-dir" in command:
                    return str(root / ".git")
                if "get-url" in command:
                    return "https://example.com/Owner/Repo.git"
                return ""

            with self.assertRaises(RepositoryIdentityError):
                RepositoryIdentityResolver(runner).resolve(str(root))



if __name__ == "__main__":
    unittest.main()
