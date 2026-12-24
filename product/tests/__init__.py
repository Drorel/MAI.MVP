"""The product tests never touch the real Claude settings of this computer.

MAI v0.3.2 adds one hook to the user's Claude settings (the sub-folder notice).
Tests that add a project would otherwise write it into ~/.claude.
"""
import os
import tempfile

if not os.environ.get("MAI_TEST_CLAUDE_DIR"):
    os.environ["MAI_TEST_CLAUDE_DIR"] = tempfile.mkdtemp(prefix="mai-test-claude-")
os.environ["CLAUDE_CONFIG_DIR"] = os.environ["MAI_TEST_CLAUDE_DIR"]
# The same for Antigravity's user-level hooks file (~/.gemini/config/hooks.json).
if not os.environ.get("MAI_GEMINI_DIR"):
    os.environ["MAI_GEMINI_DIR"] = tempfile.mkdtemp(prefix="mai-test-gemini-")
