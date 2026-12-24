"""Claude Code adapter (CLI, desktop Code tab and IDE extensions share hooks)."""
from __future__ import annotations

from typing import Any

from ..core.events import NativeToolEvent
from .base import HookAdapter, absolute

WRITE_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
SHELL_TOOLS = {"Bash": "bash", "PowerShell": "powershell"}


class ClaudeCodeAdapter(HookAdapter):
    platform_id = "claude-code"
    pre_tool_context = True

    def tools(self, tool_name: str, tool_input: dict[str, Any], cwd: str) -> tuple[NativeToolEvent, ...]:
        if tool_name in SHELL_TOOLS:
            return (NativeToolEvent("shell", {"command": tool_input.get("command"), "cwd": cwd,
                                              "shell": SHELL_TOOLS[tool_name]}),)
        if tool_name in WRITE_TOOLS:
            path = tool_input.get("file_path") or tool_input.get("notebook_path")
            return (NativeToolEvent("filesystem.write", {"path": absolute(path, cwd)}),)
        if tool_name == "Read":
            return (NativeToolEvent("filesystem.read", {"path": absolute(tool_input.get("file_path"), cwd),
                                                        "offset": tool_input.get("offset"),
                                                        "limit": tool_input.get("limit")}),)
        if tool_name.startswith("mcp__"):
            # MCP tools may act outside the machine; names that look like
            # publication are protected, the rest are ordinary.
            return (NativeToolEvent("tool", {"name": tool_name}),)
        # Read, Glob, Grep, WebFetch, WebSearch, Task/Agent, TodoWrite, ...
        return (NativeToolEvent("observe", {"name": tool_name}),)
