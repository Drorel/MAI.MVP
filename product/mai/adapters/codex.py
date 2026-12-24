"""Codex adapter (Codex hooks: same output contract as Claude Code)."""
from __future__ import annotations

import re
from typing import Any

from ..core.events import NativeToolEvent
from ..core.normalizer import _DOT_MAI_RE
from .base import HookAdapter, HookContractError, absolute

PATCH_FILE_RE = re.compile(r"^\*\*\* (?:(?:Add|Update|Delete) File|Move to): (.+?)\s*$", re.M)


class CodexAdapter(HookAdapter):
    platform_id = "codex"

    def parse(self, payload: Any):
        event = super().parse(payload)
        if event.kind != "session_start" and not event.turn_id:
            raise HookContractError("Codex turn-scoped hooks require turn_id")
        return event

    def tools(self, tool_name: str, tool_input: dict[str, Any], cwd: str) -> tuple[NativeToolEvent, ...]:
        if tool_name in {"Bash", "shell", "local_shell"}:
            command = tool_input.get("command")
            if isinstance(command, list):
                command = " ".join(str(part) for part in command)
            return (NativeToolEvent("shell", {"command": command, "cwd": cwd, "shell": "bash"}),)
        if tool_name == "apply_patch":
            text = tool_input.get("input") or tool_input.get("patch") or tool_input.get("command") or ""
            paths = PATCH_FILE_RE.findall(text) if isinstance(text, str) else []
            if not paths:
                if isinstance(text, str) and _DOT_MAI_RE.search(text):
                    paths = [".mai"]  # a patch MAI cannot read that names MAI's folder: banned
                else:
                    return (NativeToolEvent("filesystem.write", {"path": None}),)
            return tuple(NativeToolEvent("filesystem.write", {"path": absolute(p, cwd)}) for p in paths)
        if tool_name in {"write_file", "filesystem.write"}:
            return (NativeToolEvent("filesystem.write", {"path": absolute(tool_input.get("path"), cwd)}),)
        if tool_name.startswith("mcp__"):
            return (NativeToolEvent("tool", {"name": tool_name}),)
        return (NativeToolEvent("observe", {"name": tool_name}),)
