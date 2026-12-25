"""Platform-neutral lifecycle events and responses.

Platform adapters translate native hook payloads into ``CoreEvent`` and render
``CoreResponse`` back into the native hook output format. The runtime never
sees a platform payload.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from .contracts import Decision

EventKind = Literal["session_start", "prompt_submit", "pre_tool", "tool_denied", "stop"]
NativeAction = Literal["allow", "deny", "block", "none"]


@dataclass(frozen=True)
class NativeToolEvent:
    """A tool call, already mapped to a neutral tool family by the adapter.

    ``tool`` is one of: ``shell``, ``filesystem.read``, ``filesystem.write``,
    ``filesystem.delete``, ``observe`` (read-only platform tools) or ``tool``
    (any other platform tool; ``parameters["name"]`` holds its native name).
    """

    tool: str
    parameters: dict[str, Any]


@dataclass(frozen=True)
class CoreEvent:
    kind: EventKind
    platform: str
    session_id: str
    cwd: str
    turn_id: str | None = None
    source: str | None = None
    prompt: str | None = None
    tools: tuple[NativeToolEvent, ...] = ()
    tool_use_id: str | None = None
    # pre_tool only: a digest of the native call as it was given (tool, arguments, folder). Two calls
    # with the same digest are the same action (R17, v0.5.1).
    action_digest: str | None = None
    stop_hook_active: bool = False
    transcript_path: str | None = None
    # Stop only: the assistant's final reply of the turn (conversation rules, D-OWN-08).
    reply: str | None = None


@dataclass(frozen=True)
class CoreResponse:
    decision: Decision
    action: NativeAction
    message_class: str = "none"
    context: str | None = None
    detail: dict[str, Any] = field(default_factory=dict)
