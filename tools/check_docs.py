"""The documents must describe the version that is built.

- The requirements and the design start with the line "Describes: MAI v<version>". They are in
  Development/ in the development repository and in docs/ in the public one.
- The public README names no other MAI version, and the third-party notices name no other Python
  or SHA-256 than build_setup.py pins. They are in public/ in the development repository and at
  the root of the public one.

The build tools call this before they build a commit; everything is read from that commit.

    python -I tools/check_docs.py [commit]
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DOCUMENTS = ("MAI-Requirements.md", "MAI-Design.md")
FOLDERS = ("Development", "docs")
README, NOTICES = "README.md", "THIRD-PARTY-NOTICES.md"
VERSION_FILE = "product/mai/__init__.py"
BUILD_FILE = "tools/build_setup.py"
FULL_VERSION = r"(?<![\w.])v?(\d+\.\d+\.\d+)(?!\w|\.\d)"  # 1.2.3, not 1.2


def _git(repo: Path, *args: str) -> str:
    done = subprocess.run(["git", "-C", str(repo), *args], capture_output=True)
    if done.returncode:
        raise SystemExit(f"git {args[0]}: {done.stderr.decode('utf-8', 'replace').strip()}")
    return done.stdout.decode("utf-8-sig")


def _constant(repo: Path, commit: str, path: str, name: str) -> str:
    found = re.search(rf'(?m)^{name} = "([^"]+)"', _git(repo, "show", f"{commit}:{path}"))
    if not found:
        raise SystemExit(f"{commit}: no {name} in {path}")
    return found.group(1)


def _public_texts(repo: Path, commit: str, version: str) -> list[str]:
    """Problems in the public README and the third-party notices."""
    there = _git(repo, "ls-tree", "--name-only", commit, "--", f"public/{NOTICES}", NOTICES).splitlines()
    if not there:
        return [f"{NOTICES} is missing (looked in public and the root)"]
    problems = []
    for notices in there:
        # The root README of the development repository is another document: take the one beside the notices.
        readme = notices.removesuffix(NOTICES) + README
        if not _git(repo, "ls-tree", "--name-only", commit, "--", readme).strip():
            problems.append(f"{readme} is missing")
            continue
        for path, what, value, pattern in (
                (readme, "MAI", version, FULL_VERSION),
                (notices, "Python", _constant(repo, commit, BUILD_FILE, "PYTHON_VERSION"), FULL_VERSION),
                (notices, "SHA-256", _constant(repo, commit, BUILD_FILE, "PYTHON_SHA256"), r"\b([0-9a-fA-F]{64})\b")):
            named = set(re.findall(pattern, _git(repo, "show", f"{commit}:{path}")))
            if not named:
                problems.append(f"{path} names no {what}; expected {value}")
            for other in sorted(named - {value}):
                problems.append(f"{path} names {what} {other}, not {value}")
    return problems


def require_described(repo: Path, commit: str) -> str:
    """The product version of the commit; stops when a document is missing or describes another one."""
    version, problems = _constant(repo, commit, VERSION_FILE, "__version__"), []
    for name in DOCUMENTS:
        paths = _git(repo, "ls-tree", "--name-only", commit, "--", *(f"{f}/{name}" for f in FOLDERS)).splitlines()
        if not paths:
            problems.append(f"{name} is missing (looked in {', '.join(FOLDERS)})")
        for path in paths:
            first = _git(repo, "show", f"{commit}:{path}").partition("\n")[0].strip()
            line = re.fullmatch(r"Describes: MAI v(\S+)", first)
            if not line:
                problems.append(f"{path}: the first line must be 'Describes: MAI v{version}'")
            elif line.group(1) != version:
                problems.append(f"{path} describes v{line.group(1)}")
    problems += _public_texts(repo, commit, version)
    if problems:
        raise SystemExit(f"{commit} is MAI v{version}, but its documents are not up to date:\n  "
                         + "\n  ".join(problems))
    return version


if __name__ == "__main__":
    if len(sys.argv) > 2:
        raise SystemExit(__doc__)
    print(f"OK: the documents describe MAI v{require_described(REPO, sys.argv[1] if len(sys.argv) == 2 else 'HEAD')}")
