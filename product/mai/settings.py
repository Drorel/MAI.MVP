"""User settings for MAI. They are MAI's own files: the assistant may not change them
(O3, v0.3.2); the user changes them in the MAI window."""
from __future__ import annotations

import json
import uuid
from pathlib import Path

from .core.atomic_fs import replace_atomic


def _write(path: Path, value: object) -> None:
    """Write through a file of its own, and retry while Windows holds the old one for a moment (R12)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        temporary.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
        replace_atomic(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)

SUMMARY_MODES = ("ask", "always", "never")
# What the assistant writes when the user ends a conversation; "summary" above says when (MM-UR-28, v0.6.0).
ENDINGS = ("both", "feedback", "summary")
# MM-UR-07: language of MAI's messages shown to the user. auto = the language of
# the user's latest message (Hebrew or English).
LANGUAGES = ("auto", "he", "en")
DEFAULTS = {"summary": "ask", "ending": "both", "language": "auto"}


def settings_path(home: Path) -> Path:
    return home / "settings.json"


def load_settings(home: Path) -> dict[str, str]:
    values = dict(DEFAULTS)
    try:
        data = json.loads(settings_path(home).read_text(encoding="utf-8"))
        if isinstance(data, dict) and data.get("summary") in SUMMARY_MODES:
            values["summary"] = data["summary"]
        if isinstance(data, dict) and data.get("ending") in ENDINGS:
            values["ending"] = data["ending"]
        if isinstance(data, dict) and data.get("language") in LANGUAGES:
            values["language"] = data["language"]
    except (OSError, ValueError):
        pass  # missing or broken file: defaults, MAI keeps working
    return values


def save_settings(home: Path, values: dict[str, str]) -> None:
    _write(settings_path(home), values)


# Built-in rules (O2, v0.3.2). The user may remove each of them for one project in the
# MAI window; "mai-files" (O3) is fixed and cannot be removed.
FIXED_RULE = "mai-files"
REMOVABLE_RULES = ("outgoing", "methodology", "checkpoint", "summary")


def builtin_path(home: Path, project_id: str) -> Path:
    return home / "projects" / project_id / "builtin.json"


def load_builtin_off(home: Path, project_id: str) -> frozenset[str]:
    """The built-in rules removed in this project; a missing or broken file removes none."""
    try:
        data = json.loads(builtin_path(home, project_id).read_text(encoding="utf-8"))
        off = data.get("off") if isinstance(data, dict) else None
        return frozenset(r for r in off if r in REMOVABLE_RULES) if isinstance(off, list) else frozenset()
    except (OSError, ValueError, TypeError):
        return frozenset()


def save_builtin_off(home: Path, project_id: str, off: set[str] | frozenset[str]) -> None:
    _write(builtin_path(home, project_id), {"off": [r for r in REMOVABLE_RULES if r in off]})
