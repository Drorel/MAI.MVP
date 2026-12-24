from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any


def canonical_json(value: Any) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def parameters_digest(parameters: dict[str, Any]) -> str:
    return sha256_bytes(canonical_json(parameters))


def canonical_path(path: str | os.PathLike[str], *, strict: bool = False) -> str:
    candidate = Path(path).expanduser()
    if strict or candidate.exists():
        resolved = candidate.resolve(strict=True)
    elif candidate.is_symlink():
        # A broken or racing link is not a stable resource identity.
        resolved = candidate.resolve(strict=True)
    else:
        parent = candidate.parent.resolve(strict=True)
        resolved = parent / candidate.name
    return os.path.normcase(os.path.normpath(str(resolved)))


def file_digest(path: str | os.PathLike[str]) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
