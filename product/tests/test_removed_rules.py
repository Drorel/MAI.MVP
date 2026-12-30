"""v0.3.3: a built-in rule the user removed is never asked for.

After the rule about outgoing actions was removed, the assistant still said that a push
needs "MAI approve push": the session text kept the approval word. These tests read every
text the assistant is given (session start, a message, the end of a turn, a denial) for each
of the four removable rules, and check that restoring the rule brings its text back.
"""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

PRODUCT = Path(__file__).resolve().parents[1]

from mai import cli, settings  # noqa: E402
from mai.installation import Installation, find_project  # noqa: E402


class Fixture(unittest.TestCase):
    """A project installed for Claude in a scratch MAI home, driven through the real hook."""

    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name).resolve()
        self.project = root / "project"
        self.project.mkdir()
        for name, value in (("MAI_HOME", root / "MAI"), ("CLAUDE_CONFIG_DIR", root / "claude")):
            old = os.environ.get(name)
            os.environ[name] = str(value)
            self.addCleanup(lambda name=name, old=old: os.environ.pop(name) if old is None
                            else os.environ.update({name: old}))
        cli.enable_project(cli.install_app(PRODUCT.parent / "Methodology"), ["claude-code"], self.project)
        self.home = Installation.load().home
        self.project_id = find_project(Installation.load(), str(self.project))[0]
        self.session = 0

    def off(self, *rules: str) -> None:
        settings.save_builtin_off(self.home, self.project_id, set(rules))

    def hook(self, name: str, **more: object) -> dict:
        return cli.run_hook("claude-code", json.dumps({
            "hook_event_name": name, "session_id": f"s{self.session}", "cwd": str(self.project),
            "transcript_path": "t", **more}).encode())

    def start(self) -> str:
        """Everything the assistant is given when a new conversation starts."""
        self.session += 1
        return json.dumps(self.hook("SessionStart", source="startup"), ensure_ascii=False)

    def turn(self) -> tuple[str, str, str]:
        """A message, a file change, and the end of the turn: what the assistant is told."""
        said = json.dumps(self.hook("UserPromptSubmit", prompt="change a.txt"), ensure_ascii=False)
        edit = json.dumps(self.hook("PreToolUse", tool_name="Write", tool_use_id="w",
                                    tool_input={"file_path": str(self.project / "a.txt"), "content": "x"}))
        end = json.dumps(self.hook("Stop", stop_hook_active=False), ensure_ascii=False)
        return said, edit, end


class RemovedRules(Fixture):
    def test_outgoing(self) -> None:
        self.off("outgoing", "methodology")  # methodology too, so the push is not held for reading
        text = self.start()
        self.assertNotIn("MAI approve push", text)
        self.assertNotIn("MAI approve publish", text)
        self.assertIn("git push, PR merge, release and publish need no MAI approval line", text)
        self.hook("UserPromptSubmit", prompt="push it")
        self.assertEqual(self.hook("PreToolUse", tool_name="Bash", tool_use_id="p",
                                   tool_input={"command": "git push origin main"}), {})
        self.off("methodology")
        text = self.start()
        self.assertIn("MAI approve push | MAI approve publish", text)
        self.assertNotIn("need no MAI approval line", text)
        self.hook("UserPromptSubmit", prompt="push it")
        denied = self.hook("PreToolUse", tool_name="Bash", tool_use_id="p",
                           tool_input={"command": "git push origin main"})
        self.assertIn("MAI approve push", json.dumps(denied))

    def test_outgoing_removed_but_a_users_rule_still_asks(self) -> None:
        (self.project / ".mai").mkdir(exist_ok=True)
        (self.project / ".mai" / "rules.json").write_text(json.dumps({"rules": [
            {"id": "push-main", "match": {"commands": [r"git\s+push\b.*\bmain\b"]}, "action": "approve:push"}]}),
            encoding="utf-8")
        self.off("outgoing")
        text = self.start()
        self.assertIn("MAI approve push", text)
        self.assertNotIn("MAI approve publish", text)
        self.assertIn("except where one of the user's own rules asks for one", text)
        self.off("outgoing", "methodology")
        self.start()
        self.hook("UserPromptSubmit", prompt="push it")
        self.assertIn("MAI approve push", json.dumps(self.hook(
            "PreToolUse", tool_name="Bash", tool_use_id="p", tool_input={"command": "git push origin main"})))

    def test_methodology(self) -> None:
        self.off("methodology")
        text = self.start()
        for demand in ("read PM-001 in full", "Read the documents relevant to the task"):
            self.assertNotIn(demand, text)
        self.assertIn("read PM-001 before your first change: MAI does not require it", text)
        said, edit, end = self.turn()
        for told in (said, edit, end):
            self.assertNotIn("PM-001 in full", told)
        self.off()
        self.assertIn("read PM-001 in full", self.start())

    def test_checkpoint(self) -> None:
        self.off("methodology", "checkpoint")
        text = self.start()
        self.assertNotIn("record a completion checkpoint by running", text)
        self.assertIn("completion checkpoint after changing files: MAI does not require one", text)
        said, edit, end = self.turn()
        for told in (said, edit, end):
            self.assertNotIn("checkpoint", told.replace("does not require one", ""))
        # A checkpoint the assistant runs anyway is recorded, not sent back for its wording.
        entry = (self.home / "app" / "mai_cli.py").as_posix()
        answer = self.hook("PreToolUse", tool_name="Bash", tool_use_id="c",
                           tool_input={"command": f'python "{entry}" checkpoint "edited a.txt"'})
        self.assertNotEqual((answer.get("hookSpecificOutput") or {}).get("permissionDecision"), "deny")
        # Restored: the instruction comes back, and a changed turn needs a checkpoint again.
        self.off("methodology")
        self.assertIn("record a completion checkpoint by running", self.start())
        end = self.turn()[2]
        self.assertEqual(json.loads(end).get("decision"), "block")

    def test_a_change_while_the_conversation_is_open_is_told_once(self) -> None:
        self.off("methodology")
        self.assertIn("MAI approve push", self.start())
        self.assertNotIn("changed MAI's built-in rules", json.dumps(self.hook("UserPromptSubmit", prompt="hi")))
        self.off("methodology", "outgoing")
        told = json.dumps(self.hook("UserPromptSubmit", prompt="push it"))
        self.assertIn("changed MAI's built-in rules during this conversation", told)
        self.assertIn("need no MAI approval line", told)
        self.assertNotIn("changed MAI's built-in rules", json.dumps(self.hook("UserPromptSubmit", prompt="again")))
        self.off("methodology")
        told = json.dumps(self.hook("UserPromptSubmit", prompt="and now"))
        self.assertIn("wait again for the user's own line MAI approve push", told)

    def test_a_change_while_open_matches_what_mai_enforces(self) -> None:
        # Methodology restored while open: MAI holds this conversation to it at once, and says so.
        self.start()
        self.off("methodology")
        self.hook("UserPromptSubmit", prompt="a")
        self.off()
        told = json.dumps(self.hook("UserPromptSubmit", prompt="b"))
        self.assertIn("read PM-001 in full", told)
        self.assertIn("record a completion checkpoint", json.dumps(self.start()))
        # Outgoing removed while open, with a user's own push rule: the exception is kept.
        (self.project / ".mai").mkdir(exist_ok=True)
        (self.project / ".mai" / "rules.json").write_text(json.dumps({"rules": [
            {"id": "push-main", "match": {"commands": [r"git\s+push\b.*\bmain\b"]}, "action": "approve:push"}]}),
            encoding="utf-8")
        self.off("methodology")
        self.start()
        self.off("methodology", "outgoing")
        self.assertIn("except where one of the user's own rules asks for one",
                      json.dumps(self.hook("UserPromptSubmit", prompt="c")))
        # Checkpoint restored while open: the command comes with it.
        self.off("methodology", "checkpoint")
        self.start()
        self.off("methodology")
        told = json.dumps(self.hook("UserPromptSubmit", prompt="d"))
        self.assertIn("record a completion checkpoint again", told)
        self.assertIn("mai_cli.py", told)

    def test_a_conversation_with_nothing_stored_is_told(self) -> None:
        self.off("outgoing")
        told = json.dumps(self.hook("UserPromptSubmit", prompt="no session start here"))
        self.assertIn("need no MAI approval line", told)

    def test_summary(self) -> None:
        self.off("summary")
        text = self.start()
        self.assertNotIn("MAI end of a conversation (user setting", text)
        self.assertIn("end of a conversation: do not offer or write feedback or a summary unless the user asks", text)
        self.assertNotIn("summary", json.dumps(self.hook("UserPromptSubmit", prompt="thanks, bye")).lower())
        self.off()
        self.assertIn("MAI end of a conversation (user setting", self.start())
        self.assertIn("summary", json.dumps(self.hook("UserPromptSubmit", prompt="thanks, bye")).lower())


if __name__ == "__main__":
    unittest.main()
