"""v0.3.3: a push or publish alone does not ask for a completion checkpoint.

A git push that failed, with no file changed, made MAI say "you changed project files in
this turn" and demand a checkpoint. A checkpoint is for changed files
or a local commit; a push still waits for the user's approval (when that rule is on) and for
PM-001 like any change.
"""
from __future__ import annotations

import json
import unittest

from tests.test_removed_rules import Fixture


class PushNeedsNoCheckpoint(Fixture):
    def bash(self, command: str) -> dict:
        return self.hook("PreToolUse", tool_name="Bash", tool_use_id="b", tool_input={"command": command})

    def stop(self) -> dict:
        return self.hook("Stop", stop_hook_active=False)

    def write(self, name: str = "a.txt") -> dict:
        return self.hook("PreToolUse", tool_name="Write", tool_use_id="w",
                         tool_input={"file_path": str(self.project / name), "content": "x"})

    def checkpoint(self) -> dict:
        entry = (self.home / "app" / "mai_cli.py").as_posix()
        return self.bash(f'python "{entry}" checkpoint "edited a.txt; tests pass, read it back and it holds x"')

    def off(self, *rules: str) -> None:
        # These tests are about the checkpoint, not about reading PM-001. One write per test:
        # Windows can briefly refuse to replace a file that was just replaced.
        super().off("methodology", *rules)


    def test_a_push_alone_with_the_outgoing_rule_removed(self) -> None:
        self.off("methodology", "outgoing")
        self.start()
        self.hook("UserPromptSubmit", prompt="run git push")
        self.assertEqual(self.bash("git push origin main"), {})
        self.assertEqual(self.stop(), {})

    def test_an_approved_push_alone(self) -> None:
        self.off()
        self.start()
        self.hook("UserPromptSubmit", prompt="push it")
        self.assertIn("MAI approve push", json.dumps(self.bash("git push origin main")))
        self.assertEqual(self.stop(), {}, "a push that was stopped changed nothing")
        self.hook("UserPromptSubmit", prompt="MAI approve push\npush it")
        self.assertEqual(self.bash("git push origin main"), {})
        self.assertEqual(self.stop(), {})

    def test_a_publish_alone(self) -> None:
        self.off("methodology", "outgoing")
        self.start()
        self.hook("UserPromptSubmit", prompt="release it")
        self.bash("gh release create v1")
        self.assertEqual(self.stop(), {})

    def test_changed_files_still_need_one_also_with_a_push(self) -> None:
        self.off("methodology", "outgoing")
        self.start()
        self.hook("UserPromptSubmit", prompt="edit and push")
        self.write()
        self.bash("git push origin main")
        self.assertEqual(self.stop().get("decision"), "block")

    def test_a_commit_and_push_in_one_command_still_needs_one(self) -> None:
        self.off("methodology", "outgoing")
        self.start()
        self.hook("UserPromptSubmit", prompt="commit and push")
        self.bash('git commit -am "x" && git push origin main')
        self.assertEqual(self.stop().get("decision"), "block")

    def test_an_approved_commit_and_push_runs_and_still_needs_one(self) -> None:
        self.off()
        self.start()
        self.hook("UserPromptSubmit", prompt="MAI approve push\ncommit and push")
        self.assertEqual(self.bash('git commit -am "x" && git push origin main'), {})
        self.assertEqual(self.stop().get("decision"), "block")

    def test_a_commit_message_with_operators_still_counts(self) -> None:
        self.off("methodology", "outgoing")
        for command in ("git commit -am 'fix a; b' && git push origin main", 'git commit -am "a && b | c"'):
            self.start()
            self.hook("UserPromptSubmit", prompt="commit")
            self.bash(command)
            self.assertEqual(self.stop().get("decision"), "block", command)
            self.checkpoint()
            self.stop()

    def test_a_push_cannot_hide_in_a_quoted_message(self) -> None:
        """PowerShell and cmd do not escape a quote with a backslash: what follows is a real chain."""
        self.off("methodology")
        self.start()
        self.hook("UserPromptSubmit", prompt="commit")
        for command in ('git commit -m "a\\"; git push origin main; \""', 'git commit -m "a\\" ; git push origin main ; \""',
                        'git commit -m "a\u201d; git push origin main; \u201cb"',
                        "git commit -m 'a\u2019; git push origin main; \u2018b'",
                        'git status "a\u201d; git push origin main; \u201cb"'):
            answer = self.hook("PreToolUse", tool_name="PowerShell", tool_use_id="p", tool_input={"command": command})
            self.assertIn("deny", json.dumps(answer), command)
        from mai.core.normalizer import ShellGitNormalizer
        from mai.core.events import NativeToolEvent
        intent = ShellGitNormalizer().normalize(NativeToolEvent(
            "shell", {"command": "git commit -m 'x & git push origin main & echo '", "shell": "cmd", "cwd": "C:/p"}))
        self.assertNotEqual(intent.action_class, "git.local_commit")

    def test_a_push_after_a_recorded_checkpoint_asks_for_no_other(self) -> None:
        self.off("methodology", "outgoing")
        self.start()
        self.hook("UserPromptSubmit", prompt="edit, check and push")
        self.write()
        self.assertNotIn("deny", json.dumps(self.checkpoint()))
        self.assertEqual(self.bash("git push origin main"), {})
        self.assertEqual(self.stop(), {})

    def test_a_push_alone_leaves_no_unverified_warning(self) -> None:
        self.off("methodology", "outgoing")
        self.start()
        self.hook("UserPromptSubmit", prompt="push")
        self.bash("git push origin main")
        self.stop()
        self.assertNotIn("without a verified checkpoint", self.start())

    def test_a_turn_rule_without_git_is_not_set_off_by_a_push(self) -> None:
        (self.project / ".mai").mkdir(exist_ok=True)
        (self.project / ".mai" / "Project-Rules.md").write_text(
            "## DASH-01 — Keep the dashboard current\n\n**Required Application:** Update the dashboard in "
            "every turn that changes files.\n\n**Failure Response:** Update docs/status.md.\n\n"
            "**Enforcement:**\n- When: turn\n- Requires: docs/status.md\n- Action: correct\n", encoding="utf-8")
        self.off("methodology", "outgoing", "checkpoint")
        self.start()
        self.hook("UserPromptSubmit", prompt="push")
        self.bash("git push origin main")
        self.assertEqual(self.stop(), {})
        self.hook("UserPromptSubmit", prompt="edit")
        self.write()
        self.assertIn("DASH-01", json.dumps(self.stop()))


SHELLS = ("bash", "powershell", "cmd")
QUOTES = ['"', "'", "\u201c", "\u201d", "\u201e", "\u2018", "\u2019", "\u201b", "\\\"", "`\"", '""', "''"]
SEPARATORS = [";", " ; ", "&&", "&", "|", "||", "\n", "\r\n"]


def table() -> list[str]:
    """Commands that try to hide a push (or publish) inside quoted text, in many shapes."""
    commands = ["git commit -am 'fix a; b' && git push origin main", 'git commit -am "a && b | c"',
                "git commit -m 'it''s; git push origin main; ok'", 'git commit -m "a""; git push origin main; ""b"',
                "git commit -m $'a\\'; git push origin main; \\''", 'git commit -m "x ^" & git push origin main & echo "',
                "git commit -m x ^& git push origin main", "echo 'git push origin main; rm -rf x'"]
    for open_ in QUOTES:
        for close in QUOTES:
            for sep in SEPARATORS:
                for head in ("git commit -m", "git status", "echo"):
                    for tail in ("git push origin main", "gh release create v1", "git push --force"):
                        commands.append(f"{head} {open_}a{close}{sep}{tail}{sep}{close}b{open_}")
    return commands


class StrictReadingDecides(unittest.TestCase):
    """Round 5 (Q-031): the lenient, quote-aware reading may only add "also_changes"; what an
    action is, and whether it is ambiguous, is always the strict reading's answer."""

    def test_the_lenient_reading_never_changes_what_is_stopped(self) -> None:
        from mai.core.normalizer import ShellGitNormalizer
        from mai.core.events import NativeToolEvent
        normalizer = ShellGitNormalizer()
        checked = 0
        for shell in SHELLS:
            for command in table():
                event = NativeToolEvent("shell", {"command": command, "shell": shell, "cwd": "C:/p"})
                strict, full = normalizer._classify(event), normalizer.normalize(event)
                self.assertEqual((full.action_class, full.ambiguous), (strict.action_class, strict.ambiguous),
                                 (shell, command))
                extra = set(full.normalized_parameters) - set(strict.normalized_parameters)
                self.assertLessEqual(extra, {"also_changes"}, (shell, command))
                checked += 1
        self.assertGreater(checked, 10000)

    def test_curly_quotes_do_not_hide_a_push(self) -> None:
        from mai.core.normalizer import ShellGitNormalizer
        from mai.core.events import NativeToolEvent
        for command in ('git commit -m "a\u201d; git push origin main; \u201cb"',
                        "git commit -m 'a\u2019; git push origin main; \u2018b'",
                        'git status "a\u201d; git push origin main; \u201cb"'):
            intent = ShellGitNormalizer().normalize(
                NativeToolEvent("shell", {"command": command, "shell": "powershell", "cwd": "C:/p"}))
            self.assertEqual(intent.action_class, "git.publish", command)


if __name__ == "__main__":
    unittest.main()
