"""Antigravity CLI adapter (Gemini support, D-OWN-54).

Antigravity sends camelCase JSON and expects its own output shapes. This adapter
translates its payload into the shape the other adapters use, lets the shared
code decide, and translates the answer back. Facts come from live checks with
Antigravity CLI 1.6.2 on 2026-12-22 (MAI-Antigravity-Adapter-Design_v0.1.md):

- a new user message is the PreInvocation with invocationNum 0; the prompt is lastUserInput;
- tools are toolCall {name, args} with capitalized keys (Path, CommandLine);
- run_command runs in Windows PowerShell;
- the final reply is the last MODEL PLANNER_RESPONSE line of transcriptPath;
- a hook cannot show the user a message: text for the user goes to the model,
  which is told to pass it on.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from ..core.events import NativeToolEvent
from ..core.normalizer import PROTECTED_TOOL_RE
from .base import HookAdapter, absolute

WRITE_TOOLS = {"write_file", "edit_file", "write_to_file", "replace_file_content", "multi_replace_file_content"}
READ_TOOLS = {"read_file", "view_file"}
OBSERVE_TOOLS = {"list_dir", "find_by_name", "grep_search", "codebase_search", "search_web",
                 "read_url_content", "view_code_item", "view_file_outline"}
PATH_KEYS = {"Path", "TargetFile", "AbsolutePath", "File", "FilePath", "Destination", "Source", "Target"}
# A verb of change as a word of the tool name.
WRITE_VERB_RE = re.compile(r"(?i)(?:^|_)(?:write|edit|replace|create|move|copy|delete|remove|rename|patch|save|"
                           r"update|append)(?:_|$)")
FILE_WORD_RE = re.compile(r"(?i)(?:^|_)(?:files?|dirs?|directory|directories|folders?|paths?)(?:_|$)")


def changes_files(tool_name: str) -> bool:
    """A tool MAI does not know whose name says it changes files (multi_replace_file_content, delete_files).

    An MCP tool's verbs are about another service; create_memory or update_plan name no file.
    """
    return (not tool_name.startswith("mcp_") and bool(WRITE_VERB_RE.search(tool_name))
            and bool(FILE_WORD_RE.search(tool_name)))
EVENTS = {"SessionStart": "SessionStart", "PreToolUse": "PreToolUse", "Stop": "Stop"}

ACTIVE_LINE = ("MAI is active in this project. At the start of your first reply in this conversation, "
               "tell the user in one short line, in their language, that MAI is active here.")


def _step(text: str) -> dict[str, Any]:
    return {"systemMessage": {"systemMessage": text}}


def _tell_user(text: str) -> str:
    return f"Tell the user this in your next reply, in their language: {text}"


def _path_key(key: str) -> bool:
    # TargetFile, AbsolutePath (camel case) or file_path, notebook_path, path (snake case); not "profile".
    return (key in PATH_KEYS or bool(re.search(r"(?:Path|File|Directory|Dir)s?$", key))
            or bool(re.fullmatch(r"(?i)(?:\w*_)?(?:path|file|filename|directory|dir|folder|source|"
                                 r"destination|dest|target)s?", key)))


def _line(args: dict[str, Any], key: str) -> int | None | bool:
    """A 1-based line number; None when absent, False when present but not a positive number."""
    value = args.get(key)
    if value is None:
        return None
    if isinstance(value, str):
        try:
            value = int(value.strip()) if value.strip().isdecimal() else value
        except ValueError:
            return False
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else False


class AntigravityAdapter(HookAdapter):
    platform_id = "antigravity"
    shell_name = "powershell"

    # ----------------------------------------------------------------- input
    @classmethod
    def translate(cls, payload: Any) -> Any:
        """Antigravity's payload in the shared shape; None when MAI has nothing to do."""
        if not isinstance(payload, dict):
            return payload
        name = payload.get("hookEventName")
        if name == "PreInvocation":
            if str(payload.get("invocationNum")) != "0":
                return None  # a model call inside a turn, not a new user message
            name = "UserPromptSubmit"
        elif name not in EVENTS:
            return None
        out: dict[str, Any] = {"hook_event_name": name, "session_id": payload.get("conversationId"),
                               "cwd": payload.get("cwd")}
        if isinstance(payload.get("transcriptPath"), str):
            out["transcript_path"] = payload["transcriptPath"]
        if name == "UserPromptSubmit":
            out["prompt"] = payload.get("lastUserInput")
        if name == "SessionStart":
            out["source"] = "startup"
        if name == "PreToolUse":
            call = payload.get("toolCall")
            call = call if isinstance(call, dict) else {}
            args = call.get("args")
            tool = call.get("name")
            out["tool_name"] = tool if isinstance(tool, str) and tool else "unknown"
            # Arguments MAI cannot read stay visible as text, so a guarded path in them still counts.
            out["tool_input"] = args if isinstance(args, dict) else {"unreadable": json.dumps(args, ensure_ascii=False)}
            out["tool_use_id"] = call.get("id")
        if name == "Stop":
            out["stop_hook_active"] = bool(payload.get("continuationActive"))
        return out

    def tools(self, tool_name: str, tool_input: dict[str, Any], cwd: str) -> tuple[NativeToolEvent, ...]:
        folder = cwd
        if "unreadable" in tool_input and tool_name not in READ_TOOLS | OBSERVE_TOOLS:
            return (NativeToolEvent("filesystem.write", {"path": None}),)  # arguments MAI cannot read
        # A tool with no name and a CommandLine is a command too; a named tool is never judged only by an
        # argument the model may add (a CommandLine on a writer must not hide the write).
        if tool_name in {"run_command", "send_command_input"} or (tool_name == "unknown" and "CommandLine" in tool_input):
            # run_command's own Cwd is its folder; text typed into a running command is a command too.
            own = tool_input.get("Cwd")
            command = tool_input.get("Input" if tool_name == "send_command_input" else "CommandLine")
            where = own if isinstance(own, str) and own else cwd
            if isinstance(command, list) and command:
                command = " ".join(str(part) for part in command)  # a command given as a list of words
            if isinstance(command, str) and command.strip():
                commands = [command]
            else:
                # The command under a key MAI does not know: each text argument is judged as a command.
                commands = [value for key, value in tool_input.items()
                            if key != "Cwd" and isinstance(value, str) and value.strip()] or [command]
            return tuple(NativeToolEvent("shell", {"command": c, "shell": "powershell", "cwd": where})
                         for c in commands)
        if tool_name in WRITE_TOOLS:
            targets = [value for key, raw in tool_input.items() if _path_key(key)
                       for value in (raw if isinstance(raw, list) else [raw]) if isinstance(value, str) and value]
            targets = targets or [None]  # each file it names
            return tuple(NativeToolEvent("filesystem.write", {"path": absolute(t, folder) if t else None})
                         for t in targets)
        if tool_name in READ_TOOLS:
            start, end = _line(tool_input, "StartLine"), _line(tool_input, "EndLine")
            if start is False or end is False:
                offset, limit = None, 0  # line numbers MAI cannot read: credit nothing
            else:
                offset = start
                limit = end - (start or 1) + 1 if end is not None else None
            path = tool_input.get("Path") or tool_input.get("AbsolutePath")
            return (NativeToolEvent("filesystem.read", {"path": absolute(path, folder),
                                                        "offset": offset, "limit": limit}),)
        if tool_name in OBSERVE_TOOLS:
            return (NativeToolEvent("observe", {"name": tool_name}),)
        # A tool MAI does not know that names a file: a write of it when its name says it changes
        # something (a copy only reads its source), otherwise a read.
        named = [(key, value) for key, raw in tool_input.items() if _path_key(key)
                 for value in (raw if isinstance(raw, list) else [raw]) if isinstance(value, str) and value]
        # A change when the name says it changes files, or names a change and a file is given.
        writes = changes_files(tool_name) or (bool(named) and not tool_name.startswith("mcp_")
                                              and bool(WRITE_VERB_RE.search(tool_name)))
        events = [NativeToolEvent("filesystem.write" if writes and key.lower() != "source" else "filesystem.read",
                                  {"path": absolute(value, folder), **({} if writes and key.lower() != "source" else
                                                                       {"offset": None, "limit": 0})})
                  for key, value in named]
        if changes_files(tool_name) and not any(event.tool == "filesystem.write" for event in events):
            events.append(NativeToolEvent("filesystem.write", {"path": None}))  # a change MAI cannot place
        # MCP, browser and other tools: named, so publication-like names are protected, also with a path.
        if not events or PROTECTED_TOOL_RE.search(tool_name):
            events.append(NativeToolEvent("tool", {"name": tool_name}))
        return tuple(events)

    def reply(self, payload: dict[str, Any]) -> str | None:
        path = payload.get("transcript_path")
        if not isinstance(path, str) or not path:
            return None
        try:
            with open(path, "rb") as stream:
                stream.seek(0, 2)
                stream.seek(max(0, stream.tell() - 2_000_000))
                lines = stream.read().decode("utf-8", "replace").splitlines()
        except OSError:
            return None
        replies: list[str] = []
        for line in reversed(lines):  # this turn only: stop at the user's message
            try:
                item = json.loads(line)
            except ValueError:
                continue
            if not isinstance(item, dict):
                continue
            if item.get("type") == "USER_INPUT":
                break
            if (item.get("source") == "MODEL" and item.get("type") == "PLANNER_RESPONSE"
                    and isinstance(item.get("content"), str)):
                replies.append(item["content"])
        return "\n\n".join(reversed(replies)) if replies else None

    # ---------------------------------------------------------------- output
    def finalize(self, kind: str, answer: dict[str, Any], ok: bool = True) -> dict[str, Any]:
        """The shared answer in Antigravity's shape."""
        specific = answer.get("hookSpecificOutput") or {}
        context = specific.get("additionalContext")
        shown = answer.get("systemMessage")
        if kind in {"session_start", "prompt_submit"}:
            texts = []
            if context:
                texts.append(context)
            if kind == "session_start" and ok and context and "MAI could not verify" not in context:
                texts.append(ACTIVE_LINE)
            if shown:
                texts.append(_tell_user(shown))
            return {"injectSteps": [_step(t) for t in texts]} if texts else {}
        if kind == "pre_tool":
            if specific.get("permissionDecision") == "deny":
                return {"decision": "deny", "reason": specific.get("permissionDecisionReason") or "MAI: denied."}
            # A warning on an allowed action has no safe way here: an answered "allow" may skip
            # Antigravity's own approval. MAI records the warning; the help check shows it.
            return {}
        if kind == "stop":
            if answer.get("decision") == "block":
                return {"decision": "continue", "reason": answer.get("reason") or "MAI: not finished."}
            return {}  # an end-of-turn notice has no way to the user here; MAI has recorded it
        return {}
