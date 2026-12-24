"""Platform adapters: native hook payload <-> platform-neutral core events."""
from __future__ import annotations

from .antigravity import AntigravityAdapter
from .base import HookAdapter, HookContractError
from .claude_code import ClaudeCodeAdapter
from .codex import CodexAdapter

ADAPTERS: dict[str, type[HookAdapter]] = {
    ClaudeCodeAdapter.platform_id: ClaudeCodeAdapter,
    CodexAdapter.platform_id: CodexAdapter,
    AntigravityAdapter.platform_id: AntigravityAdapter,
}

__all__ = ["ADAPTERS", "AntigravityAdapter", "ClaudeCodeAdapter", "CodexAdapter", "HookAdapter", "HookContractError"]
