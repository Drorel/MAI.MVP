"""The product tests never touch the real Claude settings of this computer.

MAI v0.3.2 adds one hook to the user's Claude settings (the sub-folder notice).
Tests that add a project would otherwise write it into ~/.claude.
"""
import atexit
import os
import shutil
import tempfile


def _scratch(prefix: str) -> str:
    """A temporary folder that goes when this test process ends (v0.5.2)."""
    folder = tempfile.mkdtemp(prefix=prefix)
    atexit.register(shutil.rmtree, folder, ignore_errors=True)
    return folder


if not os.environ.get("MAI_TEST_CLAUDE_DIR"):
    os.environ["MAI_TEST_CLAUDE_DIR"] = _scratch("mai-test-claude-")
os.environ["CLAUDE_CONFIG_DIR"] = os.environ["MAI_TEST_CLAUDE_DIR"]
# The same for Antigravity's user-level hooks file (~/.gemini/config/hooks.json).
if not os.environ.get("MAI_GEMINI_DIR"):
    os.environ["MAI_GEMINI_DIR"] = _scratch("mai-test-gemini-")
