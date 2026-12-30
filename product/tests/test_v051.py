"""v0.5.1: an approval is not used up by a command that the app itself did not run (R17).

On 2026-12-25 MAI allowed an approved push and counted the approval. Claude Code's own auto-mode
check then stopped the command and asked for the identical call once more; MAI refused the repeat.
Claude Code reports such a stop with the PermissionDenied event, with the tool_use_id of the call.
"""
from __future__ import annotations

import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mai import cli
from mai.core.authority import AuthorityService
from mai.core.normalizer import touches_mai_files
from tests.test_removed_rules import PRODUCT, Fixture

PUSH = "git push origin main"


class Base(Fixture):
    def setUp(self) -> None:
        super().setUp()
        self.off("methodology")  # these tests are about approvals, not about reading PM-001
        self.calls = 0
        self.start()

    def say(self, text: str, turn: str = "t1") -> None:
        self.hook("UserPromptSubmit", prompt=text, prompt_id=turn)

    def call(self, command: str = PUSH, *, turn: str = "t1", tool: str = "Bash", tool_input: dict | None = None,
             cwd: str | None = None) -> tuple[bool, str]:
        """A tool call: whether MAI let it through, and its id."""
        self.calls += 1
        used = f"call-{self.calls}"
        more = {"cwd": cwd} if cwd else {}
        answer = self.hook("PreToolUse", tool_name=tool, tool_use_id=used, prompt_id=turn,
                           tool_input=tool_input or {"command": command, "description": f"try {self.calls}"}, **more)
        return "deny" not in json.dumps(answer), used

    def stopped(self, used: str, turn: str = "t1", command: str = PUSH) -> dict:
        """Claude Code did not run the call."""
        return self.hook("PermissionDenied", tool_name="Bash", tool_use_id=used, prompt_id=turn,
                         tool_input={"command": command}, reason="auto mode could not evaluate this action")

    def evidence(self) -> list[dict]:
        path = self.home / "projects" / self.project_id / "state" / "evidence.jsonl"
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


class ApprovalOfACommandThatDidNotRun(Base):
    def test_the_identical_repeat_is_allowed_and_then_the_approval_is_used(self) -> None:
        self.say("MAI approve push")
        allowed, first = self.call()
        self.assertTrue(allowed)
        self.assertEqual(self.stopped(first), {}, "MAI only takes note; it never reopens the app's own decision")
        self.assertTrue(self.call()[0], "the push never ran, so its approval still stands")
        self.assertFalse(self.call()[0], "the repeat ran: one approval, one action")
        events = [e["event"] for e in self.evidence()]
        self.assertEqual(events.count("approval_returned"), 1)

    def test_stopped_more_than_once(self) -> None:
        self.say("MAI approve push")
        for _ in range(3):
            allowed, used = self.call()
            self.assertTrue(allowed)
            self.stopped(used)
        self.assertTrue(self.call()[0])
        self.assertFalse(self.call()[0])

    def test_without_a_report_the_approval_stays_used(self) -> None:
        self.say("MAI approve push")
        self.assertTrue(self.call()[0])
        self.assertFalse(self.call()[0])

    def test_not_for_another_command(self) -> None:
        self.say("MAI approve push")
        self.stopped(self.call()[1])
        self.assertFalse(self.call("git push --force origin main")[0])
        self.assertTrue(self.call()[0], "a refused other command does not use it up")

    def test_not_in_another_folder(self) -> None:
        (self.project / "sub").mkdir()
        self.say("MAI approve push")
        self.stopped(self.call()[1])
        self.assertFalse(self.call(cwd=str(self.project / "sub"))[0])

    def test_not_in_a_later_turn(self) -> None:
        self.say("MAI approve push")
        self.stopped(self.call()[1])
        self.say("go on", "t2")
        self.assertFalse(self.call(turn="t2")[0])

    def test_a_report_that_arrives_in_a_later_turn_gives_nothing_back(self) -> None:
        self.say("MAI approve push")
        used = self.call()[1]
        self.say("go on", "t2")
        self.stopped(used)
        self.stopped(used, "t2")
        self.assertFalse(self.call(turn="t2")[0])

    def test_a_report_counts_once_and_only_for_its_own_call(self) -> None:
        self.say("MAI approve push")
        first = self.call()[1]
        self.stopped("another-call")
        self.assertFalse(self.call()[0], "a report on another call gives nothing back")
        self.stopped(first)
        self.assertTrue(self.call()[0])
        self.stopped(first)
        self.assertFalse(self.call()[0], "the same report again gives nothing back")

    def test_not_in_another_conversation_or_a_cleared_one(self) -> None:
        self.say("MAI approve push")
        used = self.call()[1]
        self.start()
        self.say("push")
        self.stopped(used)
        self.assertFalse(self.call()[0])
        self.session -= 1
        self.stopped(used)
        self.hook("SessionStart", source="clear")
        self.assertFalse(self.call()[0])

    def test_a_connector_call_with_other_arguments_is_another_action(self) -> None:
        self.say("MAI approve publish")
        merge = "mcp__github__merge_pull_request"
        self.stopped(self.call(tool=merge, tool_input={"number": 5})[1])
        self.assertFalse(self.call(tool=merge, tool_input={"number": 6})[0])
        self.assertTrue(self.call(tool=merge, tool_input={"number": 5})[0])

    def test_every_argument_and_the_tool_count(self) -> None:
        """Only the description of a shell command is left out; a connector's description is content."""
        self.say("MAI approve publish")
        release = "mcp__x__create_release"
        given = {"command": "r1", "description": "notes A"}
        self.stopped(self.call(tool=release, tool_input=given)[1])
        self.assertFalse(self.call(tool=release, tool_input={**given, "description": "notes B"})[0])
        self.assertFalse(self.call(tool="mcp__y__create_release", tool_input=given)[0])
        self.assertTrue(self.call(tool=release, tool_input=given)[0])

    def test_a_shell_call_with_another_option_is_another_action(self) -> None:
        self.say("MAI approve push")
        self.stopped(self.call(tool_input={"command": PUSH, "timeout": 1000})[1])
        self.assertFalse(self.call(tool_input={"command": PUSH, "run_in_background": True})[0])
        self.assertTrue(self.call(tool_input={"command": PUSH, "timeout": 1000, "description": "again"})[0])

    def test_a_new_message_during_the_report_does_not_spoil_its_own_approval(self) -> None:
        self.say("MAI approve push")
        used = self.call()[1]
        real = AuthorityService.give_back

        def slow(service, digest):
            done = real(service, digest)
            self.say("MAI approve push", "t2")
            return done
        with mock.patch.object(AuthorityService, "give_back", slow):
            self.stopped(used)
        self.assertTrue(self.call(turn="t2")[0], "the approval of the new message is valid")
        self.assertFalse(self.call(turn="t2")[0])

    def test_a_call_that_needs_two_approvals_gets_both_back(self) -> None:
        both = "git push origin main && echo {} > .claude/settings.json"
        self.say("MAI approve push\nMAI approve config")
        allowed, used = self.call(both)
        self.assertTrue(allowed)
        self.stopped(used)
        self.assertFalse(self.call()[0], "the push alone is another command")
        self.assertTrue(self.call(both)[0])
        self.assertFalse(self.call(both)[0])


class WhichAppsReportIt(Base):
    def test_only_claude_gets_the_new_hook(self) -> None:
        """Codex and Antigravity have no such event; a changed hooks file would ask Codex users to approve again."""
        claude = json.loads((self.project / ".claude" / "settings.local.json").read_text(encoding="utf-8"))
        self.assertEqual(claude["hooks"]["PermissionDenied"][0]["matcher"], "*")
        with tempfile.TemporaryDirectory() as folder:
            codex = json.loads(cli.write_hook_config("codex", Path(folder), "x mai_cli.py hook codex").read_text())
            self.assertEqual(set(codex["hooks"]), {"SessionStart", "UserPromptSubmit", "PreToolUse", "Stop"})

    def test_removal_takes_the_new_hook_away(self) -> None:
        path = cli.write_hook_config("claude-code", self.project, None)
        self.assertNotIn("mai_cli.py", path.read_text(encoding="utf-8"))

    def test_a_command_that_names_mais_program_is_refused(self) -> None:
        """Best effort: a script that runs the program without the command naming it is not caught (R-10)."""
        entry = (self.home / "app" / "mai_cli.py").as_posix()
        self.assertTrue(touches_mai_files(f'echo {{}} | python "{entry}" hook claude-code', (str(self.home),)))


class TextsOfThePackage(Base):
    """R16: what the packages say, and which methodology files a user's assistant gets."""

    def test_files_about_mais_own_project_are_not_given(self) -> None:
        names = [p.name for p in (self.home / "store" / "methodology").rglob("*.md")]
        self.assertTrue(any(name.startswith("PM-001-") for name in names))
        self.assertFalse([n for n in names if "Operating-Profile" in n or "MAI-LOC-001" in n])
        text = self.start()
        self.assertNotIn("MAI-Product-Operating-Profile", text)
        self.assertIn("do not apply here", text)
        self.assertIn("continue without one", text)
        self.assertIn("PM-001 OPERATING DIGEST", text)

    def test_the_administrators_guide_lists_the_hooks_that_mai_installs(self) -> None:
        guide = (PRODUCT / "MAI-Strong-Enforcement.md").read_text(encoding="utf-8")
        shown = json.loads(guide.split("```json\n", 1)[1].split("```", 1)[0])
        written = json.loads((self.project / ".claude" / "settings.local.json").read_text(encoding="utf-8"))
        self.assertEqual({e: v[0].get("matcher") for e, v in shown["hooks"].items()},
                         {e: v[0].get("matcher") for e, v in written["hooks"].items()})
        self.assertNotRegex(guide, r"`(?:python )?mai_cli\.py", "every command names its Python and MAI's folder")

    def test_hebrew_paragraphs_do_not_start_with_a_latin_word(self) -> None:
        """GitHub takes a paragraph's direction from its first letter; a right-to-left mark comes first."""
        code = False
        for number, line in enumerate((PRODUCT / "mai/digests/he/PM-001-v19-he.md").read_text(encoding="utf-8").split("\n"), 1):
            code ^= line.startswith("```")
            if code or line.startswith(("|", ">")) or not re.search("[\u0590-\u05ff]", line):
                continue
            first = re.search("[A-Za-z\u0590-\u05ff\u200f]", line)
            self.assertNotRegex(first.group(), "[A-Za-z]", f"line {number}")


if __name__ == "__main__":
    unittest.main()
