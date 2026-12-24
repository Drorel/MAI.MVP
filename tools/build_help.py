"""Build MAI-Help-v<version>.zip, the help folder for users, from one commit.

    python -I tools/build_help.py <commit> <output folder>

It is a download of its own: the installation package (build_setup.py) does not change.
The same commit always gives the same bytes: the files are stored uncompressed, because the
compressed form differs between Python versions. The build stops when the requirements or the
design describe another version (check_docs.py), or when a guide is not what its layout and the
help text make (make_guides.py).
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # python -I leaves this folder out
from check_docs import require_described  # noqa: E402
from make_guides import made  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
LEFT_OUT = ("tests/", "layout/")
WINDOWS = (".cmd", ".txt", ".ps1")


def build(commit: str, out: Path) -> Path:
    require_described(REPO, commit)
    archive = subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "core.eol=lf", "-C", str(REPO),
                              "archive", "--format=tar", commit, "help"], check=True, capture_output=True).stdout
    files: dict[str, bytes] = {}
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        for member in tar:
            name = member.name.removeprefix("help/")
            if member.isfile() and not name.startswith(LEFT_OUT):
                data = tar.extractfile(member).read()
                if name.endswith(WINDOWS):
                    data = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
                # Notepad needs the mark to show Hebrew.
                files[name] = (b"\xef\xbb\xbf" if name.endswith(".txt") else b"") + data
    answers = json.loads(subprocess.run(["git", "-C", str(REPO), "show", f"{commit}:product/mai/help/answers.json"],
                                        check=True, capture_output=True).stdout.decode("utf-8"))
    layouts = {language: subprocess.run(["git", "-C", str(REPO), "show", f"{commit}:help/layout/Guide-{language.upper()}.html"],
                                        check=True, capture_output=True).stdout.decode("utf-8")
               for language in ("he", "en")}
    for language, text in made(layouts, answers).items():
        if files.get(f"Guide-{language.upper()}.html", b"").decode("utf-8") != text:
            raise SystemExit(f"help/Guide-{language.upper()}.html is not what its layout and the help text make: "
                             "run python -I tools/make_guides.py and commit")
    version = re.search(rb'MADE_FOR = "([^"]+)"', files["check_mai.py"]).group(1).decode()
    out.mkdir(parents=True, exist_ok=True)
    target = out / f"MAI-Help-v{version}.zip"
    with zipfile.ZipFile(target, "w") as package:
        for name in sorted(files):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            package.writestr(info, files[name])
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    (out / (target.name + ".sha256")).write_bytes(f"{digest}  {target.name}\n".encode("ascii"))
    print(f"{target}\n{len(files)} files, SHA-256 {digest}")
    return target


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    build(sys.argv[1], Path(sys.argv[2]))
