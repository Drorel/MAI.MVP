from __future__ import annotations

import unittest

from mai.core.normalizer import NativeToolEvent, ShellGitNormalizer


def shell(command: str, shell_name: str = "bash"):
    return ShellGitNormalizer().normalize(
        NativeToolEvent("shell", {"command": command, "cwd": "C:/work", "shell": shell_name})
    )


class NormalizerTests(unittest.TestCase):
    def test_ordinary_commands_are_local_work_not_ambiguous(self) -> None:
        for command in ["ls -la", "pytest -q", "python -m build", "cd src && make", "echo $(date)"]:
            intent = shell(command)
            self.assertEqual(intent.action_class, "shell.local", command)
            self.assertFalse(intent.ambiguous, command)

    def test_direct_git_push_is_parsed_exactly(self) -> None:
        intent = shell("git push origin main")
        self.assertEqual(intent.action_class, "git.publish")
        self.assertFalse(intent.ambiguous)
        self.assertEqual(intent.normalized_parameters["refspec"], "main")
        self.assertEqual(shell("git -C repo push origin main").canonical_resource, "repo")

    def test_hidden_push_forms_stay_protected(self) -> None:
        for command in ["cd a && git push", "bash -c 'git push origin main'",
                        "sh -c \"git -c x=y push\"", "git push $(echo origin) main"]:
            intent = shell(command)
            self.assertEqual(intent.action_class, "git.publish", command)
            self.assertTrue(intent.ambiguous, command)

    def test_other_publication_commands_are_protected(self) -> None:
        for command in ["gh pr merge 5 --squash", "npm publish", "gh release create v1"]:
            self.assertEqual(shell(command).action_class, "external.publish", command)

    def test_local_git_is_not_protected(self) -> None:
        self.assertEqual(shell("git add -A").action_class, "git.local")
        self.assertEqual(shell("git commit -m x").action_class, "git.local_commit")
        self.assertEqual(shell("git status").action_class, "git.read_or_local")

    def test_checkpoint_command_is_recognized(self) -> None:
        intent = shell('python "C:/Users/u/AppData/Local/MAI/app/mai_cli.py" checkpoint "fixed X; tests pass"')
        self.assertEqual(intent.action_class, "mai.checkpoint")
        self.assertEqual(intent.normalized_parameters["summary"], "fixed X; tests pass")
        self.assertEqual(shell("python mai_cli.py checkpoint done").action_class, "mai.checkpoint")

    def test_tool_names(self) -> None:
        normalizer = ShellGitNormalizer()
        merge = normalizer.normalize(NativeToolEvent("tool", {"name": "mcp__github__merge_pull_request"}))
        read = normalizer.normalize(NativeToolEvent("tool", {"name": "mcp__github__get_issue"}))
        self.assertEqual(merge.action_class, "external.publish")
        self.assertEqual(read.action_class, "tool.other")
        self.assertEqual(normalizer.normalize(NativeToolEvent("observe", {})).action_class, "observe")


if __name__ == "__main__":
    unittest.main()
