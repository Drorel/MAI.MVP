"""v0.3.2 (D-OWN-48): MAI's files are off-limits (O3), built-in rules can be removed (O2),
and a conversation in a project's sub-folder is told that MAI is not active there (R3)."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PRODUCT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PRODUCT))

from mai import cli, rules_page, settings  # noqa: E402
from mai.core.authority import AuthorityService  # noqa: E402
from mai.core.contracts import Reason  # noqa: E402
from mai.core.events import CoreEvent, NativeToolEvent  # noqa: E402
from mai.core.external_action import ExternalActionGuard, ProtectedResourcePolicy  # noqa: E402
from mai.core.normalizer import ShellGitNormalizer, touches_mai_files  # noqa: E402
from mai.core.runtime import MemRuntime, MethodologyContext  # noqa: E402
from mai.core.state import ProjectStateStore  # noqa: E402
from mai.core.strategies import CompletionStrategy  # noqa: E402

KEY = b"k" * 32


class Base(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.project = self.root / "project"
        (self.project / ".claude").mkdir(parents=True)
        (self.project / ".mai").mkdir()
        self.rules = self.project / ".mai" / "Project-Rules.md"
        self.rules.write_text("# rules\n", encoding="utf-8")
        self.home = self.root / "Local" / "MAI"
        self.home.mkdir(parents=True)
        self.hooks = self.project / ".claude" / "settings.local.json"
        self.primary = self.root / "PM-001.md"
        self.primary.write_text("line\n" * 3, encoding="utf-8")
        self.off: set[str] = set()
        self.runtime = self._runtime()

    def _runtime(self) -> MemRuntime:
        self.store = ProjectStateStore(self.root / "state", "p-1")
        authority = AuthorityService(self.store, digest_key=KEY)
        critical = ProtectedResourcePolicy.from_paths(
            [str(self.hooks)], roots=[str(self.home), str(self.project / ".mai")])
        banned = ProtectedResourcePolicy.from_paths([], roots=[str(self.home), str(self.project / ".mai")])
        ctx = MethodologyContext("METHODOLOGY", Reason.ALLOWED, "d" * 64, str(self.primary), 3)
        return MemRuntime(project_id="p-1", authority=authority,
                          guard=ExternalActionGuard(critical, authority),
                          completion=CompletionStrategy(2), context=lambda _s: ctx,
                          critical=critical, banned=banned, project_root=self.project,
                          normalizer=ShellGitNormalizer(mai_paths=(str(self.home),)),
                          builtin_off=lambda: frozenset(self.off))

    def event(self, kind: str, **kw) -> CoreEvent:
        return CoreEvent(kind=kind, platform="test", session_id="s1", cwd=str(self.project), **kw)

    def prompt(self, text: str = "go", turn: str = "t1"):
        return self.runtime.handle(self.event("prompt_submit", prompt=text, turn_id=turn))

    def pre(self, *tools: NativeToolEvent):
        return self.runtime.handle(self.event("pre_tool", tools=tools))

    def shell(self, command: str, shell: str | None = None):
        parameters = {"command": command, "cwd": str(self.project)}
        if shell:
            parameters["shell"] = shell
        return self.pre(NativeToolEvent("shell", parameters))

    def write(self, path: Path):
        return self.pre(NativeToolEvent("filesystem.write", {"path": str(path)}))


class MaiFilesBanTests(Base):
    """O3: no approval, override or rule lets the assistant change MAI's files."""

    APPROVE_ALL = "MAI approve config\nMAI approve write\nMAI override mai-files please"

    def test_file_tools_cannot_change_mai_files_even_with_approval(self) -> None:
        self.prompt(self.APPROVE_ALL)
        for path in (self.rules, self.project / ".mai" / "rules.json", self.home / "settings.json",
                     self.home / "projects" / "p-1" / "builtin.json", self.home / "app" / "mai" / "cli.py"):
            response = self.write(path)
            self.assertEqual((response.action, response.message_class), ("deny", "mai-files-banned"), path)
        # The approvals were not spent: the hook settings still open with the config line.
        self.assertEqual(self.write(self.hooks).action, "none")

    def test_hook_settings_still_wait_for_the_config_line(self) -> None:
        self.prompt()
        response = self.write(self.hooks)
        self.assertEqual((response.action, response.detail.get("approval")), ("deny", "config"))

    def test_shell_commands_that_change_mai_files_are_banned(self) -> None:
        self.prompt(self.APPROVE_ALL)
        home = str(self.home)
        for command in ("rm -rf .mai", "Remove-Item -Recurse -Force .mai", "rm .mai/Project-Rules.md",
                        "echo x > .mai/rules.json", "cat a.md >> .mai\\Project-Rules.md",
                        "Set-Content -Path $env:LOCALAPPDATA\\MAI\\settings.json -Value x",
                        'del "%LOCALAPPDATA%\\MAI\\settings.json"',
                        "Remove-Item C:/Users/a/AppData/Local/MAI -Recurse",
                        f'Remove-Item "{home}" -Recurse', 'bash -c "rm .mai/x"',
                        "sed -i s/a/b/ .mai/Project-Rules.md", "cp new.md .mai/Project-Rules.md",
                        "git checkout -- .mai", "git push origin main; rm -rf .mai",
                        "Get-Content a.md | Out-File .mai/Project-Rules.md",
                        "python C:/x/app/mai_cli.py uninstall", "python -m mai settings summary never",
                        "python mai_cli.py window"):
            response = self.shell(command)
            self.assertEqual((response.action, response.message_class), ("deny", "mai-files-banned"), command)

    def test_ways_round_the_shell_check_are_banned(self) -> None:
        """Review round 1: change into the folder, pipe a listing, writing "readers", wildcards."""
        self.prompt(self.APPROVE_ALL)
        for command in ("cd .mai && rm rules.md", "Set-Location .mai; Remove-Item rules.md",
                        "pushd .mai\nrm -f rules.md", 'cd "$LOCALAPPDATA/MAI" && rm -rf projects',
                        "cd .mai && echo x > rules.md",
                        "Get-ChildItem .mai | Remove-Item", "ls .mai | xargs rm",
                        "Get-ChildItem .mai -Recurse | ForEach-Object { Remove-Item $_ }",
                        "certutil -f -decode x.b64 .mai/rules.md", "git diff --output=.mai/rules.md",
                        "git log --output .mai/x", "rm -rf .mai*", "Remove-Item .mai? -Recurse",
                        "cmd /c rd /s /q .mai.", "find .mai -delete", "find .mai -exec rm {} +",
                        "sed -i 1d .mai/Project-Rules.md", "sort -o .mai/x .mai/x"):
            response = self.shell(command)
            self.assertEqual((response.action, response.message_class), ("deny", "mai-files-banned"), command)

    def test_second_review_ways_round_are_banned(self) -> None:
        """Review round 2: groups, .NET calls, the folder named in pieces, git options that run programs."""
        self.prompt(self.APPROVE_ALL)
        for command in ("Get-ChildItem .mai -Recurse | Where-Object {$_} | Remove-Item",
                        "find .mai -type f | { xargs rm; }", "(Get-Item .mai/rules.md).Delete()",
                        'rm -rf "$LOCALAPPDATA"/MAI', "Remove-Item (Join-Path $env:LOCALAPPDATA 'MAI') -Recurse",
                        "git grep -Orm -e hello -- .mai", "git -c core.fsmonitor=x status .mai",
                        "git -c core.pager=cat diff .mai", "cat <(rm -rf .mai)",
                        "sed 's/.*/rm -rf .mai/e' notes.txt", "sed '1e rm -rf .mai' notes.txt",
                        "awk -i inplace '{print \"x\"}' .mai/rules.md", "sort -uo .mai/rules.md .mai/rules.md",
                        "sort -o.mai/rules.md x", "tree -o .mai/rules.md", "echo \"it's $(rm -rf .mai) '\"",
                        "git commit -m \"$(cat <<EOF\nx\n$(rm -rf .mai)\nEOF\n)\"", "bash -c 'rm -rf .mai'"):
            response = self.shell(command)
            self.assertEqual((response.action, response.message_class), ("deny", "mai-files-banned"), command)

    def test_third_review_ways_round_are_banned(self) -> None:
        """Review round 3: shells read quotes differently, so only a strict plain form may read."""
        self.prompt(self.APPROVE_ALL)
        for command in ("cat .mai/x # it's\nrm -rf .mai", "Get-Content .mai/x # don't\nRemove-Item -Recurse .mai",
                        "echo 'x\u2019 ; Remove-Item -Recurse .mai ; echo \u2019y'", "echo ' & rd /s /q .mai & '",
                        'echo ^" & rd /s /q .mai & echo ^"',
                        "git commit -m \"$(cat <<'EOF'\nmsg\nEOF\nrm -rf .mai\ncat <<'EOF'\nEOF\n)\"",
                        "sed -n 1p -i .mai/rules.md", "sed -n 1p -e 'w .mai/rules.md' README.md", "rg --pre rm x .mai",
                        "awk '@include \"inplace\"; {print \"x\"}' .mai/rules.md",
                        "python -c 'import shutil;shutil.rmtree(\".mai\");import mai' status",
                        "printf 'x' > cat && ./cat .mai", "cd ~/AppData/Local; rm -rf MAI",
                        "cd $env:USERPROFILE\\AppData\\Local; Remove-Item -Recurse MAI", "rm -rf .m''ai"):
            response = self.shell(command)
            self.assertEqual((response.action, response.message_class), ("deny", "mai-files-banned"), command)

    def test_a_shell_inside_mai_files_may_only_read(self) -> None:
        self.prompt(self.APPROVE_ALL)
        inside = str(self.project / ".mai")
        response = self.pre(NativeToolEvent("shell", {"command": "rm -rf rules.md", "cwd": inside}))
        self.assertEqual(response.message_class, "mai-files-banned")
        response = self.pre(NativeToolEvent("shell", {"command": "cat Project-Rules.md", "cwd": inside}))
        self.assertNotEqual(response.message_class, "mai-files-banned")

    def test_ordinary_reads_with_stream_copies_and_messages_go_on(self) -> None:
        self.prompt()
        for command in ("cat .mai/rules.md 2>&1 | head -20", "ls .mai >/dev/null 2>&1 && echo yes",
                        "gh pr create --title x --body-file - <<'EOF'\nchanges .mai rules\nEOF",
                        "git commit -m \"$(cat <<'EOF'\nUpdate .mai rules; and more\nEOF\n)\"",
                        "grep -n '^## ' .mai/Project-Rules.md",
                        "Select-String -Path .mai\\Project-Rules.md -Pattern 'DASH'"):
            response = self.shell(command)
            self.assertNotEqual(response.message_class, "mai-files-banned", command)

    def test_pathological_commands_stay_fast(self) -> None:
        import time
        for command in ("localappdata " * 8000, "'" * 100000, "<<'EOF'\n" * 3000, ".mai " + "a;" * 50000):
            started = time.perf_counter()
            touches_mai_files(command, (str(self.home),))
            self.assertLess(time.perf_counter() - started, 2.0)

    def test_fourth_review_ways_round_are_banned(self) -> None:
        """Review round 4: checkpoint quoting, message-like text in quotes, quoted flags, escapes."""
        self.prompt(self.APPROVE_ALL)
        for command in ('python mai_cli.py checkpoint "a\\" ; Remove-Item -Recurse -Force .mai ; echo \\"b tested"',
                        'python mai_cli.py checkpoint "a\\" & rd /s /q .mai & echo \\"b tested"',
                        "git log --grep ' -m \"'\nrm -rf .mai\necho '\"'", "git log --grep '<<\"E\"'\nrm -rf .mai\nE",
                        "rm${IFS}-rf${IFS}.mai;python -m mai status", "find .mai '-delete'",
                        "sed -n 1p '-i' .mai/rules.json", "sort '-o' .mai/a .mai/rules.json",
                        "git diff HEAD '--output=.mai/x'", "rm -rf .m\\ai", "rm -rf .mai{,}",
                        'del ".mai:$I30:$INDEX_ALLOCATION\\rules.json"', "Remove-Item -Recurse $env:TEMP\\..\\MAI",
                        'rm -rf "$APPDATA/../Local/MAI"', "cd ~/AppData/Local; cd MAI; echo x > rules.json",
                        "find .mai -f\\\nls .mai/out", "cd .mai; echo hi >&cat", "cd .mai; echo hi >| cat",
                        "cd .mai; cat a > nul"):
            response = self.shell(command)
            # The two checkpoint-shaped ones are sent back as a wrong form; both are denied, nothing runs.
            expected = "mai-call-form" if command.startswith("python mai_cli.py checkpoint") else "mai-files-banned"
            self.assertEqual((response.action, response.message_class), ("deny", expected), command)

    def test_mai_calls_and_messages_still_work(self) -> None:
        normalizer = ShellGitNormalizer(mai_paths=(str(self.home),))
        def action(command: str) -> str:
            return normalizer.normalize(NativeToolEvent("shell", {"command": command, "cwd": str(self.project)})).action_class
        self.assertEqual(action(f'python "{self.home}/app/mai_cli.py" checkpoint "edited a.py; tests pass"'),
                         "mai.checkpoint")
        for command in (f'python "{self.home}/app/mai_cli.py" status', 'git commit -m "Protect .mai folder"',
                        "git commit -F - <<'EOF'\nchanges .mai\nEOF", "git log --grep 'x' -- .mai",
                        'gh pr create --title x --body "mentions .mai"'):
            self.assertNotEqual(action(command), "mai.files", command)

    def test_fifth_review_ordinary_work_goes_on(self) -> None:
        """Review round 5: escaped quotes in a bash summary, messages beside other quoted arguments."""
        normalizer = ShellGitNormalizer(mai_paths=(str(self.home),))
        def action(command: str, shell: str = "bash") -> str:
            return normalizer.normalize(NativeToolEvent(
                "shell", {"command": command, "cwd": str(self.project), "shell": shell})).action_class
        self.assertEqual(action(f'python "{self.home}/app/mai_cli.py" checkpoint "Renamed \\"Intro\\"; verified"'),
                         "mai.checkpoint")
        self.assertEqual(action('python mai_cli.py checkpoint "a\\" ; Remove-Item -Recurse .mai ; echo \\"b"',
                             "powershell"), "mai.call_form")
        self.assertEqual(action('git -C "C:/Users/u/My Documents/proj" commit -m "Update .mai rules"'),
                         "git.local_commit")
        self.assertEqual(action('git commit -m "Record .mai rule" && git push origin "feature/x"'), "git.publish")
        for command in ('gh issue create --title "Rules" --body "Notes on .mai" --label "docs"',
                        "gh pr create --title \"Docs\" --body \"$(cat <<'EOF'\n- .mai\nEOF\n)\" --base \"main\"",
                        f'py "C:/Users/O\'Brien/AppData/Local/MAI/app/mai_cli.py" status'):
            self.assertNotEqual(action(command), "mai.files", command)
        for command in ("git log --grep ' -m \"'\nrm -rf .mai\necho '\"'", "git '-c' core.pager=less log .mai",
                        'git commit --author="a" -m ".mai" && rm -rf .mai'):
            self.assertEqual(action(command), "mai.files", command)

    def test_a_wrapped_checkpoint_is_sent_back_not_banned(self) -> None:
        """A cd before or an exit-code check after the checkpoint got the MAI-files ban."""
        self.prompt()
        call = f'"{self.home}\\python\\python.exe" "{self.home}\\app\\mai_cli.py" checkpoint "made notes.txt; verified it reads hello"'
        # After ordinary work, as before: recorded, also with a cd first.
        for command in (f'cd "{self.project}" && {call}', f'{call}; echo "exit $?"'):
            self.assertEqual(self.shell(command).message_class, "checkpoint-recorded", command)
        # R10 (v0.4.1): git status can run a program set in the repository, so it no longer rides along.
        self.assertEqual(self.shell(f'git status && {call}').message_class, "mai-call-form")
        self.assertEqual(self.shell(f'cd "{self.home}" && {call} > rules.json').action, "deny")
        for command in (f"{call} 2>&1", f'cd "{self.project}" && {call} | tee out.txt'):
            response = self.shell(command)
            self.assertEqual((response.action, response.message_class), ("deny", "mai-call-form"), command)
        out = cli.ADAPTERS["claude-code"](checkpoint_command="").render("pre_tool", response)
        self.assertIn("run only alone", out["hookSpecificOutput"]["permissionDecisionReason"])
        self.assertEqual(self.shell(call).message_class != "mai-call-form", True)
        for command in (f'git add -A && git commit -m "notes" && {call}', f'python "{self.home}\\app\\mai_cli.py" checkpoint "ran `ls`, verified"'):
            self.assertEqual(self.shell(command).message_class, "mai-call-form", command)
        self.assertIn("no backticks", out["hookSpecificOutput"]["permissionDecisionReason"])
        for command in ('git commit -m "Fix mai_cli.py checkpoint text"', 'grep -rn "mai_cli.py checkpoint" docs',
                        "Select-String -Path *.md -Pattern 'mai_cli.py checkpoint'",
                        'echo "run mai_cli.py checkpoint x" >> README.md', 'python -m pytest -k "mai_cli.py checkpoint"',
                        "cat > notes.md <<'EOF'" '\npython mai_cli.py checkpoint "x"\nEOF'):
            self.assertNotEqual(self.shell(command).message_class, "mai-call-form", command)

    def test_a_chained_checkpoint_never_carries_a_change_to_mai_files(self) -> None:
        """Second review of the wrapped checkpoint: the rest of the original command is checked, cd and backslashes kept."""
        self.prompt(self.APPROVE_ALL)
        call = f'"{self.home}\\python\\python.exe" "{self.home}\\app\\mai_cli.py" checkpoint "made notes.txt, verified it reads hello"'
        for command, shell in ((f'cd "{self.home}" && rm rules.json && {call}', "bash"),
                               (f"cd .mai && rm Project-Rules.md && {call}", "bash"),
                               (f'cd "{self.home}" && tee rules.json && {call}', "bash"),
                               (f"Remove-Item .mai\\Project-Rules.md; {call}", "powershell"),
                               (f"Remove-Item {self.home}\\app\\mai_cli.py; {call}", "powershell"),
                               (f"git status; {call} | Out-File .mai\\Project-Rules.md", "powershell"),
                               (f'git status; "{self.home}\\python\\python.exe" "{self.home}\\app\\mai_cli.py" checkpoint '
                                '"made, verified\\"; Remove-Item -Recurse .mai; echo \\"x"', "powershell")):
            response = self.shell(command, shell=shell)
            self.assertEqual(response.action, "deny", command)
            self.assertNotEqual(response.message_class, "checkpoint-recorded", command)
        # Third review: a decoy call inside quoted text, and single-quoted text for cmd.
        for command in ("echo 'z;python mai_cli.py checkpoint ';cd .mai;echo ';' && rm -rf Project-Rules.md && "
                        "python mai_cli.py checkpoint made notes, verified it",
                        'echo "z;python mai_cli.py checkpoint ";cd .mai;echo ";" && rm -rf Project-Rules.md && '
                        "python mai_cli.py checkpoint made notes, verified it",
                        f"echo 'z;python mai_cli.py checkpoint ';cd {self.home};echo ';' && rm -rf projects && "
                        "python mai_cli.py checkpoint made notes, verified it"):
            self.assertEqual(self.shell(command).action, "deny", command)
        self.assertEqual(self.shell(f"git status && python {self.home}\\app\\mai_cli.py checkpoint "
                                    "'made notes, verified & del .mai\\Project-Rules.md & echo x'", shell="cmd").action,
                         "deny")
        # Fourth review: the program must be python; single quotes do not quote in cmd.
        for program in ("powershell", "pwsh", "rm", "tee", "bash", "{rm,-rf,.mai}", "python -cexec(1)#"):
            for shell in ("bash", "powershell", None):
                command = f'cd "{self.project}" && {program} "{self.home}\\app\\mai_cli.py" checkpoint "verified; Remove-Item .mai"'
                self.assertNotEqual(self.shell(command, shell=shell).message_class, "checkpoint-recorded", (program, shell))
        for command in ("cd 'x & rd /s /q .mai & ' && python mai_cli.py checkpoint \"verified\"",
                        "python mai_cli.py checkpoint \"verified\" && echo 'x & rd /s /q .mai'"):
            self.assertNotEqual(self.shell(command, shell="cmd").message_class, "checkpoint-recorded", command)
        # Fifth review: a second line, a bare string outside PowerShell, cmd's %...% in an echo.
        plain = 'python mai_cli.py checkpoint "verified it"'
        for command in (f"{plain}; echo ok\nrm -rf .mai", f"cd .mai && {plain}; echo ok\nrm -rf .",
                        f"cd\n.mai/x.sh && {plain}", f'{plain}; ".mai/wipe.sh"', f'cd .mai && {plain}; "./wipe.sh"',
                        f'{plain} && echo "%CMDCMDLINE:~-1% & del /q .mai & %CMDCMDLINE:~-1%"'):
            for shell in ("bash", "cmd", None):
                self.assertNotEqual(self.shell(command, shell=shell).message_class, "checkpoint-recorded", (command, shell))
        self.assertNotEqual(self.shell(f"{plain}; echo ok\nrm -rf .mai", shell="powershell").message_class,
                            "checkpoint-recorded")
        # Sixth review: curly quotes end a PowerShell string; script blocks, commas and globs in the program.
        script = "C:/Users/a/app/mai_cli.py"
        for command in (f'python {script} checkpoint "tests passed"; echo "a\u201d ; Remove-Item -Recurse .mai ; \u201cb"',
                        f'Set-Location "C:/p\u201d ; Remove-Item -Recurse .mai ; \u201cx"; & python {script} checkpoint "tests passed"',
                        f'python {script} checkpoint "tests passed"; "exit\u201d ; Remove-Item -Recurse .mai ; \u201c $LASTEXITCODE"',
                        f"python {script} checkpoint 'tests passed'; echo 'a\u2019 ; Remove-Item -Recurse .mai ; \u2018b'",
                        f'python {script} checkpoint "tests passed\u201d ; Remove-Item -Recurse .mai ; \u201c"',
                        f'& {{Remove-Item}}/python {script} checkpoint "tests passed"',
                        f'python evil.py,x/mai_cli.py checkpoint "tests passed"',
                        f'/usr/bin/{{,../../tmp/}}python {script} checkpoint "tests passed"'):
            for shell in ("powershell", None):
                self.assertNotEqual(self.shell(command, shell=shell).message_class, "checkpoint-recorded", (command, shell))
        # Other wrapped forms are sent back, never given the "do not try another way" ban.
        for command in (f"if {call}; then echo ok; else echo fail; fi", f'out=$({call}); echo "$out"',
                        f"time {call}", f'cd "{self.project}" && timeout 30 {call}'):
            self.assertEqual(self.shell(command).message_class, "mai-call-form", command)

    def test_a_long_path_prefix_names_the_same_file(self) -> None:
        self.prompt(self.APPROVE_ALL)
        response = self.write("\\\\?\\" + str(self.rules))
        self.assertEqual((response.action, response.message_class), ("deny", "mai-files-banned"))

    def test_reading_in_parts_and_git_options_go_on(self) -> None:
        self.prompt()
        home = str(self.home)
        for command in (f"sed -n 1,200p {home}/store/PM-001.md", "find .mai -name '*.md'",
                        "nl .mai/Project-Rules.md",
                        "jq . .mai/x.json", "sort .mai/x", "git -C proj diff -- .mai",
                        "Push-Location .mai; Get-Content rules.md; Pop-Location",
                        "sed -n '1,20p' .mai/x", "git commit -m \"$(cat <<'EOF'\nUpdate .mai rules\nEOF\n)\"",
                        "gh pr create --title t --body \"$(cat <<'EOF'\nchanges .mai\nEOF\n)\"", f"rm -rf {home}-old", "rm -rf ../Mail-archive",
                        "cd .mai && cat rules.md | grep x"):
            response = self.shell(command)
            self.assertNotEqual(response.message_class, "mai-files-banned", command)

    def test_codex_patch_that_moves_a_file_into_mai_is_banned(self) -> None:
        from mai.adapters.codex import CodexAdapter
        patch = "*** Begin Patch\n*** Update File: notes.md\n*** Move to: .mai/rules.md\n*** End Patch"
        events = CodexAdapter(checkpoint_command="").tools("apply_patch", {"input": patch}, str(self.project))
        self.assertIn(str(self.project / ".mai" / "rules.md"),
                      [os.path.normpath(e.parameters["path"]) for e in events])
        unreadable = CodexAdapter(checkpoint_command="").tools("apply_patch", {"input": "change .mai/rules.md somehow"},
                                          str(self.project))
        self.assertEqual(os.path.normpath(unreadable[0].parameters["path"]), str(self.project / ".mai"))

    def test_reading_mai_files_and_ordinary_work_go_on(self) -> None:
        self.prompt()
        home = str(self.home)
        for command in ("cat .mai/Project-Rules.md", "Get-Content .mai\\Project-Rules.md", "ls .mai",
                        "grep -n DASH .mai/Project-Rules.md 2>/dev/null", "git status .mai",
                        "git diff -- .mai/Project-Rules.md", "git add .mai/Project-Rules.md",
                        'git commit -m "Change the rules in .mai"', f'Get-ChildItem "{home}"',
                        "Test-Path $env:LOCALAPPDATA\\MAI", f'python "{home}/app/mai_cli.py" status',
                        "cat notes.mai", "npm test", "cd .mai && ls", "cat .mai/Project-Rules.md > copy.md"):
            response = self.shell(command)
            self.assertNotEqual(response.message_class, "mai-files-banned", command)
        self.assertEqual(self.write(self.project / "notes.md").action, "none")

    def test_the_ban_is_recorded(self) -> None:
        self.prompt()
        self.write(self.rules)
        self.assertIn("mai_files_denied", self.store.evidence_path.read_text(encoding="utf-8"))

    def test_text_check(self) -> None:
        self.assertTrue(touches_mai_files("rm -r project/.mai"))
        self.assertTrue(touches_mai_files("echo x>.mai/a"))
        self.assertFalse(touches_mai_files("rm notes.mai"))
        self.assertFalse(touches_mai_files("rm -r mai"))
        self.assertFalse(touches_mai_files("gh pr create --title 'Keep .mai safe' --body x"))
        self.assertTrue(touches_mai_files("Remove-Item D:/Other/MAIHOME", ("D:/Other/MAIHOME",)))

    def test_long_commands_stay_fast(self) -> None:
        import time
        for text in (".mai " * 20_000, "cat .mai;" * 10_000, "> .mai " * 10_000, "git log .mai " * 8_000,
                     "LOCALAPPDATA\\MAI " * 6_000, "mai_cli.py .mai " * 6_000, "a/" * 30_000 + ".mai"):
            with self.subTest(text[:12]):
                began = time.perf_counter()
                touches_mai_files(text, ("C:/x/MAI",))
                self.assertLess(time.perf_counter() - began, 3)


class RemovableBuiltinTests(Base):
    """O2: the user can turn each initial rule off, except the fixed one."""

    def changed_turn(self, turn: str):
        self.prompt("change", turn)
        self.write(self.project / "a.md")
        return self.runtime.handle(self.event("stop", turn_id=turn))

    def test_outgoing_off_lets_push_go_without_approval(self) -> None:
        self.prompt()
        self.assertEqual(self.shell("git push origin main").action, "deny")
        self.off.add("outgoing")
        self.assertEqual(self.shell("git push origin main").action, "none")
        self.assertEqual(self.write(self.rules).message_class, "mai-files-banned")

    def test_checkpoint_off_ends_a_changed_turn_without_a_checkpoint(self) -> None:
        self.assertEqual(self.changed_turn("t1").action, "block")
        self.off.add("checkpoint")
        self.assertEqual(self.changed_turn("t2").action, "none")

    def test_methodology_off_needs_no_reading_first(self) -> None:
        self.runtime.handle(self.event("session_start", source="startup"))
        self.prompt()
        self.assertEqual(self.write(self.project / "a.md").message_class, "methodology-read-required")
        self.off.add("methodology")
        self.assertEqual(self.write(self.project / "a.md").action, "none")

    def test_the_fixed_rule_cannot_be_turned_off(self) -> None:
        home = self.root / "home"
        settings.save_builtin_off(home, "p-1", {"outgoing", "mai-files", "nonsense"})
        self.assertEqual(settings.load_builtin_off(home, "p-1"), frozenset({"outgoing"}))
        path = home / "projects" / "p-1" / "builtin.json"
        path.write_text('{"off": ["mai-files", "summary"]}', encoding="utf-8")
        self.assertEqual(settings.load_builtin_off(home, "p-1"), frozenset({"summary"}))
        path.write_text("{", encoding="utf-8")
        self.assertEqual(settings.load_builtin_off(home, "p-1"), frozenset())

    def test_the_list_shows_what_is_on_and_what_was_removed(self) -> None:
        for language in ("en", "he"):
            items = rules_page.builtin_items(language, "ask", [], frozenset({"checkpoint", "summary"}))
            ids = [i["id"] for i in items if not i["removed"]]
            self.assertEqual(ids, ["mai-files", "outgoing", "methodology"])
            self.assertTrue(items[0]["fixed"])
            self.assertEqual({i["id"] for i in items if i["removed"]}, {"checkpoint", "summary"})
        text = rules_page.as_text(rules_page.RuleSet(), "ask", [], frozenset({"outgoing"}))
        self.assertIn("off-limits", text)
        self.assertNotIn("Nothing goes out", text)


class SubfolderNoticeTests(unittest.TestCase):
    """R3: a user-level hook tells a conversation in a project's sub-folder that MAI is not active there."""

    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.claude = self.root / "claude-config"
        self.folder = self.root / "project"
        (self.folder / "docs" / "deep").mkdir(parents=True)
        patch = mock.patch.dict(os.environ, {"MAI_HOME": str(self.root / "MAI"),
                                             "CLAUDE_CONFIG_DIR": str(self.claude)})
        patch.start()
        self.addCleanup(patch.stop)
        self.installation = cli.install_app(PRODUCT.parent / "Methodology")

    def user_settings(self) -> dict:
        return json.loads((self.claude / "settings.json").read_text(encoding="utf-8"))

    def notice(self, cwd: Path | str, source: str = "startup") -> dict:
        payload = {"hook_event_name": "SessionStart", "session_id": "s", "cwd": str(cwd), "source": source}
        return cli.run_outside("claude-code", json.dumps(payload).encode("utf-8"))

    def test_the_user_hook_is_added_beside_the_users_own_and_removed_with_the_last_project(self) -> None:
        self.claude.mkdir()
        mine = {"model": "x", "hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "mine"}]}]}}
        (self.claude / "settings.json").write_text(json.dumps(mine), encoding="utf-8")
        cli.enable_project(self.installation, ["claude-code"], self.folder)
        data = self.user_settings()
        self.assertEqual(data["model"], "x")
        commands = [h["command"] for e in data["hooks"]["SessionStart"] for h in e["hooks"]]
        self.assertEqual(commands[0], "mine")
        self.assertEqual(len(commands), 2)
        self.assertIn("mai_cli.py", commands[1])
        self.assertIn(" outside claude-code", commands[1])
        self.assertEqual(set(data["hooks"]), {"SessionStart"})
        cli.enable_project(self.installation, ["claude-code"], self.folder)  # no second copy
        self.assertEqual(len(self.user_settings()["hooks"]["SessionStart"]), 2)
        self.assertEqual(cli.main(["uninstall", "--project", str(self.folder)]), 0)
        self.assertEqual(self.user_settings(), mine)

    def test_the_users_file_is_not_rewritten_when_mai_has_nothing_to_change(self) -> None:
        self.claude.mkdir()
        text = '{"model":"x","hooks":{"SessionStart":[]}}'
        (self.claude / "settings.json").write_text(text, encoding="utf-8")
        cli.sync_user_hook(self.installation)
        self.assertEqual((self.claude / "settings.json").read_text(encoding="utf-8"), text)

    def test_removing_the_project_in_the_window_removes_the_user_hook(self) -> None:
        from mai.window.server import Window
        cli.enable_project(self.installation, ["claude-code"], self.folder)
        self.assertIn("outside", json.dumps(self.user_settings()))
        window = Window(self.installation.home)
        project_id = window.state({})["projects"][0]["id"]
        window.builtin({"project": project_id, "rule": "outgoing", "on": False})
        self.assertEqual(settings.load_builtin_off(self.installation.home, project_id), {"outgoing"})
        window.builtin({"project": project_id, "rule": "outgoing", "on": True})
        self.assertEqual(settings.load_builtin_off(self.installation.home, project_id), frozenset())
        for bad in ({"rule": "mai-files", "on": False}, {"rule": "outgoing", "on": "false"},
                    {"rule": "nonsense", "on": False}):
            with self.assertRaises(Exception) as caught:
                window.builtin({"project": project_id, **bad})
            self.assertEqual(getattr(caught.exception, "code", None), "fixed-rule", bad)
        window.remove_project({"project": project_id})
        self.assertNotIn("outside", json.dumps(self.user_settings()))

    def test_no_notice_where_the_folder_has_mai_hooks_itself(self) -> None:
        """A Claude desktop worktree inside the project carries a copy of the project's hook settings."""
        cli.enable_project(self.installation, ["claude-code"], self.folder)
        worktree = self.folder / ".claude" / "worktrees" / "w1"
        (worktree / ".claude").mkdir(parents=True)
        (worktree / ".claude" / "settings.local.json").write_text(
            (self.folder / ".claude" / "settings.local.json").read_text(encoding="utf-8"), encoding="utf-8")
        self.assertEqual(self.notice(worktree), {})
        self.assertIn("systemMessage", self.notice(self.folder / "docs"))

    def test_the_notice_does_not_create_mai_folders(self) -> None:
        with mock.patch.dict(os.environ, {"MAI_HOME": str(self.root / "none")}):
            self.assertEqual(self.notice(self.folder / "docs"), {})
        self.assertFalse((self.root / "none").exists())

    def test_codex_only_projects_add_nothing_to_claude(self) -> None:
        cli.enable_project(self.installation, ["codex"], self.folder)
        self.assertFalse((self.claude / "settings.json").exists())

    def test_a_damaged_user_settings_file_is_left_alone(self) -> None:
        self.claude.mkdir()
        (self.claude / "settings.json").write_text("{", encoding="utf-8")
        cli.enable_project(self.installation, ["claude-code"], self.folder)  # the project still works
        self.assertEqual((self.claude / "settings.json").read_text(encoding="utf-8"), "{")
        self.assertIn("claude-code", cli.hooked_platforms(self.folder))

    def test_only_a_sub_folder_of_a_project_gets_the_notice(self) -> None:
        cli.enable_project(self.installation, ["claude-code"], self.folder)
        answer = self.notice(self.folder / "docs" / "deep")
        self.assertIn(str(self.folder), answer["systemMessage"])
        context = answer["hookSpecificOutput"]["additionalContext"]
        self.assertIn("not active", context)
        self.assertEqual(answer["hookSpecificOutput"]["hookEventName"], "SessionStart")
        self.assertEqual(self.notice(self.folder), {})
        self.assertEqual(self.notice(self.root), {})
        self.assertEqual(self.notice(self.root / "nowhere"), {})

    def test_no_notice_when_mai_was_removed_from_the_project(self) -> None:
        cli.enable_project(self.installation, ["claude-code"], self.folder)
        cli.write_hook_config("claude-code", self.folder, None)
        self.assertEqual(self.notice(self.folder / "docs"), {})

    def test_the_notice_follows_the_language_setting(self) -> None:
        cli.enable_project(self.installation, ["claude-code"], self.folder)
        settings.save_settings(self.installation.home, {"summary": "ask", "language": "he"})
        self.assertIn("MAI לא פעיל", self.notice(self.folder / "docs")["systemMessage"])

    def test_any_failure_stays_silent(self) -> None:
        self.assertEqual(cli.run_outside("claude-code", b"not json"), {})
        with mock.patch.object(cli, "_containing_project", side_effect=RuntimeError("boom")):
            cli.enable_project(self.installation, ["claude-code"], self.folder)
            self.assertEqual(self.notice(self.folder / "docs"), {})

    def test_the_command_line_prints_json(self) -> None:
        import subprocess
        cli.enable_project(self.installation, ["claude-code"], self.folder)
        payload = json.dumps({"hook_event_name": "SessionStart", "session_id": "s",
                              "cwd": str(self.folder / "docs"), "source": "startup"})
        completed = subprocess.run([sys.executable, "-I", str(PRODUCT / "mai_cli.py"), "outside", "claude-code"],
                                   input=payload.encode("utf-8"), capture_output=True, timeout=60,
                                   env={**os.environ})
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn("systemMessage", json.loads(completed.stdout))


if __name__ == "__main__":
    unittest.main()
