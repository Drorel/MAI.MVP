"""Build the distribution package MAI-Setup-v<version>.zip from one commit.

    python -I tools/build_setup.py <commit> <output folder>

The package holds what a user needs: the setup files at its root, and the
product (without tests), Methodology and Windows' embeddable Python under MAI/
(the user's computer needs no Python). The same commit gives the same bytes when the
same Python runs the build. The build stops when the requirements or the design
describe another version (check_docs.py).

The Python is pinned below. Its SHA-256 must match both the pinned value and the
value python.org publishes now; the build stops otherwise. The download is kept in
%LOCALAPPDATA%\\MAI-build and checked again on every build; it is never run here.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # python -I leaves this folder out
from check_docs import require_described  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
ROOT_FILES = ("Install-MAI.cmd", "Uninstall-MAI.cmd", "START-HERE.txt")
LEFT_OUT = ("product/tests/", "product/live_tests/", "product/run_tests.py")

PYTHON_VERSION = "3.14.9"
PYTHON_ZIP = f"python-{PYTHON_VERSION}-embed-amd64.zip"
PYTHON_URL = f"https://www.python.org/ftp/python/{PYTHON_VERSION}/{PYTHON_ZIP}"
PYTHON_SHA256 = "3c01d7cfc666f746a6f064f60fb2156ab0ec464d3d738ab796371a46a9bb24a2"
API = "https://www.python.org/api/v2/downloads/"


def _get(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=120) as response:
        return response.read()


def published_sha256() -> str:
    """The SHA-256 that python.org publishes now for the pinned embeddable package."""
    name = urllib.request.quote(f"Python {PYTHON_VERSION}")
    releases = json.loads(_get(f"{API}release/?name={name}"))
    if len(releases) != 1:
        raise SystemExit(f"python.org lists {len(releases)} releases named Python {PYTHON_VERSION}")
    number = releases[0]["resource_uri"].rstrip("/").rsplit("/", 1)[-1]
    found = [f.get("sha256_sum") for f in json.loads(_get(f"{API}release_file/?release={number}"))
             if f.get("url") == PYTHON_URL]
    if len(found) != 1 or not found[0]:
        raise SystemExit(f"python.org publishes no single SHA-256 for {PYTHON_URL}")
    return found[0].lower()


def embeddable_python() -> dict[str, bytes]:
    """The files of the pinned embeddable Python, checked against the pin and python.org."""
    published = published_sha256()
    if published != PYTHON_SHA256:
        raise SystemExit(f"python.org now publishes {published} for {PYTHON_ZIP}, not the pinned {PYTHON_SHA256}")
    cache = Path(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()) / "MAI-build" / PYTHON_ZIP
    data = cache.read_bytes() if cache.is_file() else b""
    if hashlib.sha256(data).hexdigest() != PYTHON_SHA256:
        data = _get(PYTHON_URL)
        if hashlib.sha256(data).hexdigest() != PYTHON_SHA256:
            raise SystemExit(f"the download of {PYTHON_URL} does not match its SHA-256")
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_bytes(data)
    files = {}
    with zipfile.ZipFile(io.BytesIO(data)) as embedded:
        for info in embedded.infolist():
            if not info.is_dir():
                files["MAI/python/" + info.filename] = embedded.read(info)
    if "MAI/python/python.exe" not in files:
        raise SystemExit(f"{PYTHON_ZIP} has no python.exe")
    return files


def build(commit: str, out: Path) -> Path:
    require_described(REPO, commit)
    # Fixed line endings: the result must not depend on this computer's Git settings.
    archive = subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "core.eol=lf", "-C", str(REPO),
                              "archive", "--format=tar", commit, "product", "Methodology"],
                             check=True, capture_output=True).stdout
    files: dict[str, bytes] = {}
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        for member in tar:
            if not member.isfile() or member.name.startswith(LEFT_OUT):
                continue
            data = tar.extractfile(member).read()
            name = member.name.removeprefix("product/setup/")
            if name in ROOT_FILES:
                # Notepad and cmd.exe expect Windows line endings; Notepad needs the BOM for Hebrew.
                data = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
                files[name] = (b"\xef\xbb\xbf" if name.endswith(".txt") else b"") + data
            else:
                files["MAI/" + member.name] = data
    files.update(embeddable_python())
    missing = [name for name in ROOT_FILES if name not in files]
    if missing:
        raise SystemExit(f"missing in {commit}: {missing}")
    version = re.search(rb'__version__ = "([^"]+)"', files["MAI/product/mai/__init__.py"]).group(1).decode()
    out.mkdir(parents=True, exist_ok=True)
    target = out / f"MAI-Setup-v{version}.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as package:
        for name in sorted(files):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            package.writestr(info, files[name])
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    (out / (target.name + ".sha256")).write_bytes(f"{digest}  {target.name}\n".encode("ascii"))
    print(f"{target}\n{len(files)} files, SHA-256 {digest}")
    return target


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    build(sys.argv[1], Path(sys.argv[2]))
