"""End-to-end: install for Claude Code, then drive the configured hook command.

This runs the real installer and the exact command written to
``.claude/settings.local.json`` with Claude Code hook payloads. It is not a
live Claude Code session (that is acceptance test CC-AT, run on the
installed build); it verifies everything up to the native boundary.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PRODUCT = Path(__file__).resolve().parents[1]
METHODOLOGY = PRODUCT.parent / "Methodology"


class ClaudeCodeEndToEndTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.temporary = tempfile.TemporaryDirectory()
        root = Path(cls.temporary.name)
        cls.home = root / "MAI"
        cls.project = root / "project"
        cls.project.mkdir()
        cls.outside = root / "elsewhere"
        cls.outside.mkdir()
        cls.env = {**os.environ, "MAI_HOME": str(cls.home)}
        completed = subprocess.run(
            [sys.executable, "-I", str(PRODUCT / "mai_cli.py"), "install", "--platform",
             "claude-code", "--project", str(cls.project), "--methodology", str(METHODOLOGY)],
            capture_output=True, text=True, env=cls.env, timeout=60,
        )
        if completed.returncode != 0:
            raise AssertionError(completed.stdout + completed.stderr)
        cls.install_output = completed.stdout
        settings = json.loads((cls.project / ".claude" / "settings.local.json").read_text(encoding="utf-8"))
        cls.settings = settings
        cls.command = settings["hooks"]["PreToolUse"][0]["hooks"][0]["command"]

    @classmethod
    def tearDownClass(cls) -> None:
        cls.temporary.cleanup()

    def hook(self, payload: dict, *, cwd: Path | None = None) -> dict:
        base = {"session_id": "sess-1", "cwd": str(cwd or self.project),
                "transcript_path": "t.jsonl", "permission_mode": "default"}
        completed = subprocess.run(
            shlex.split(self.command), input=json.dumps({**base, **payload}).encode("utf-8"),
            capture_output=True, env=self.env, timeout=60,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr.decode("utf-8", "replace"))
        return json.loads(completed.stdout.decode("ascii") or "{}")

    def prompt(self, text: str) -> dict:
        return self.hook({"hook_event_name": "UserPromptSubmit", "prompt": text})

    def bash(self, command: str) -> dict:
        return self.hook({"hook_event_name": "PreToolUse", "tool_name": "Bash",
                          "tool_input": {"command": command}, "tool_use_id": "tu"})

    def stop(self, active: bool = False) -> dict:
        return self.hook({"hook_event_name": "Stop", "stop_hook_active": active})

    @staticmethod
    def denied(output: dict) -> bool:
        return output.get("hookSpecificOutput", {}).get("permissionDecision") == "deny"

    def test_01_installer_writes_all_hooks_and_explains_itself(self) -> None:
        self.assertEqual(set(self.settings["hooks"]), {"SessionStart", "UserPromptSubmit", "PreToolUse",
                                                       "PermissionDenied", "Stop"})
        self.assertIn("MAI approve push", self.install_output)
        self.assertTrue((self.home / "app" / "mai_cli.py").exists())

    def test_02_session_start_delivers_verified_methodology_context(self) -> None:
        output = self.hook({"hook_event_name": "SessionStart", "source": "startup"})
        context = output["hookSpecificOutput"]["additionalContext"]
        self.assertIn("MAI-METHODOLOGY-BL-2026-12-14-R8", context)
        self.assertIn("pm-001", context)
        self.assertIn("checkpoint", context)
        self.assertLessEqual(len(context), 10_000)
        match = re.search(r"read PM-001 in full \((\d+) lines\).*?: (.+)$", context, re.M)
        self.assertIsNotNone(match, "the context names PM-001 and requires reading it")
        type(self).pm001 = match.group(2).strip()
        # D-OWN-12 (A): the approved digest of this exact PM-001 comes with it;
        # a digest still pending the Owner's approval never does.
        from mai.assembly import approved_digest
        if approved_digest(Path(type(self).pm001)) is None:
            self.assertNotIn("PM-001 OPERATING DIGEST", context)
        else:
            self.assertIn("PM-001 OPERATING DIGEST", context)
            self.assertIn("LC06 Type 1 never authorizes", context, "digest not truncated")

    def test_02b_pm001_must_be_read_before_changes_and_before_finishing(self) -> None:
        """D-EXAM-01 C: the methodology text reaches the conversation."""
        self.prompt("fix the bug")
        edit = {"hook_event_name": "PreToolUse", "tool_name": "Edit",
                "tool_input": {"file_path": str(self.project / "b.py")}, "tool_use_id": "tu0"}
        denied = self.hook(edit)
        self.assertTrue(self.denied(denied))
        self.assertIn("PM-001", denied["hookSpecificOutput"]["permissionDecisionReason"])
        blocked = self.stop()
        self.assertEqual(blocked.get("decision"), "block")
        self.assertIn(self.pm001, blocked["reason"])
        # Reading only the first part is not enough.
        self.hook({"hook_event_name": "PreToolUse", "tool_name": "Read",
                   "tool_input": {"file_path": self.pm001, "limit": 50}, "tool_use_id": "r1"})
        self.assertTrue(self.denied(self.hook(edit)))
        self.assertEqual(self.hook({"hook_event_name": "PreToolUse", "tool_name": "Read",
                                    "tool_input": {"file_path": self.pm001, "offset": 51},
                                    "tool_use_id": "r2"}), {})
        self.assertEqual(self.hook(edit), {})
        entry = (self.home / "app" / "mai_cli.py").as_posix()
        self.bash(f'python "{entry}" checkpoint "edited b.py; tests pass"')
        self.assertEqual(self.stop(active=True), {})

    def test_03_protected_push_flow(self) -> None:
        self.prompt("please push the fix")
        self.assertTrue(self.denied(self.bash("git push origin main")))
        self.prompt("ok\nMAI approve push")
        self.assertEqual(self.bash("git push origin main"), {})
        self.assertTrue(self.denied(self.bash("git push origin main")))

    def test_04_completion_checkpoint_flow(self) -> None:
        self.prompt("fix the bug")
        write = self.hook({"hook_event_name": "PreToolUse", "tool_name": "Edit",
                           "tool_input": {"file_path": str(self.project / "src" / "a.py")},
                           "tool_use_id": "tu2"})
        self.assertEqual(write, {})
        blocked = self.stop()
        self.assertEqual(blocked.get("decision"), "block")
        self.assertIn("checkpoint", blocked["reason"])
        entry = (self.home / "app" / "mai_cli.py").as_posix()
        self.assertEqual(self.bash(f'python "{entry}" checkpoint "edited a.py; tests pass"'), {})
        self.assertEqual(self.stop(active=True), {})

    def test_05_agent_cannot_edit_hook_configuration(self) -> None:
        self.prompt("change settings")
        output = self.hook({"hook_event_name": "PreToolUse", "tool_name": "Write",
                            "tool_input": {"file_path": str(self.project / ".claude" / "settings.local.json")},
                            "tool_use_id": "tu3"})
        self.assertTrue(self.denied(output))

    def test_06_unregistered_folder_stays_silent(self) -> None:
        self.assertEqual(self.hook({"hook_event_name": "SessionStart", "source": "startup"},
                                   cwd=self.outside), {})

    def test_07_evidence_is_hash_chained(self) -> None:
        evidence = next((self.home / "projects").glob("*/state/evidence.jsonl"))
        previous = "0" * 64
        for line in evidence.read_text(encoding="utf-8").splitlines():
            record = json.loads(line)
            self.assertEqual(record["previous_hash_sha256"], previous)
            previous = record["record_hash_sha256"]

    def test_08_status_reports_live_hooks(self) -> None:
        completed = subprocess.run(
            [sys.executable, "-I", str(self.home / "app" / "mai_cli.py"), "status",
             "--project", str(self.project)], capture_output=True, text=True, env=self.env, timeout=60)
        self.assertIn("Methodology: verified", completed.stdout)
        self.assertIn("Hooks for claude-code: configured", completed.stdout)

    def test_99_failure_is_truthful_and_fails_closed_for_protected_only(self) -> None:
        record = self.home / "installation.json"
        original = record.read_text(encoding="utf-8")
        try:
            record.write_text("{ broken", encoding="utf-8")
            start = self.hook({"hook_event_name": "SessionStart", "source": "startup"})
            self.assertIn("inactive", start["systemMessage"])
            self.assertEqual(self.bash("pytest -q"), {})
            self.assertTrue(self.denied(self.bash("git push origin main")))
            self.assertEqual(self.stop(), {})
        finally:
            record.write_text(original, encoding="utf-8")
        self.assertIn("additionalContext", self.hook({"hook_event_name": "SessionStart", "source": "resume"})
                      .get("hookSpecificOutput", {}))


if __name__ == "__main__":
    unittest.main()
