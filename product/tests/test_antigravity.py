"""Antigravity CLI adapter (Gemini support, D-OWN-54).

The payloads are the shapes recorded live with Antigravity CLI 1.6.2 on 2026-12-22
(camelCase, toolCall {name, args} with capitalized keys). The end-to-end part runs the
real installer and the exact command it writes to .agents/hooks.json; it is not a live
Antigravity conversation. Nothing here reads or writes the real ~/.gemini or ~/.claude (MAI_GEMINI_DIR, CLAUDE_CONFIG_DIR).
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
sys.path.insert(0, str(PRODUCT))

from mai import cli  # noqa: E402
from mai.adapters.antigravity import ACTIVE_LINE, AntigravityAdapter  # noqa: E402

CONV = "00000000-0000-4000-8000-000000000001"


def payload(event: str, cwd: str, **extra) -> dict:
    return {"conversationId": CONV, "rootConversationId": CONV, "cwd": cwd, "workspacePaths": [cwd],
            "hookEventName": event, "modelName": "test-model", "lastUserInput": "go",
            "transcriptPath": "", "artifactDirectoryPath": "", **extra}


class AdapterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.adapter = AntigravityAdapter(checkpoint_command="python mai_cli.py checkpoint \"<summary>\"")

    def test_a_new_message_is_the_first_model_call_only(self) -> None:
        first = AntigravityAdapter.translate(payload("PreInvocation", "C:/p", invocationNum=0, initialNumSteps=9,
                                                     lastUserInput="MAI approve push\nship it"))
        self.assertEqual((first["hook_event_name"], first["prompt"]), ("UserPromptSubmit", "MAI approve push\nship it"))
        for later in (1, 3):
            self.assertIsNone(AntigravityAdapter.translate(payload("PreInvocation", "C:/p", invocationNum=later)))
        for other in ("PostInvocation", "PostToolUse", "Unknown"):
            self.assertIsNone(AntigravityAdapter.translate(payload(other, "C:/p")))

    def test_tools_map_to_mai_events(self) -> None:
        def tool(name: str, args: dict):
            shared = AntigravityAdapter.translate(payload("PreToolUse", "C:/p", toolCall={"id": "c1", "name": name, "args": args}))
            return self.adapter.parse(shared).tools[0]
        shell = tool("run_command", {"CommandLine": "git status", "WaitMsBeforeAsync": 5000})
        self.assertEqual((shell.tool, shell.parameters["command"], shell.parameters["shell"]),
                         ("shell", "git status", "powershell"))
        edit = tool("edit_file", {"Path": "C:\\p\\notes.txt", "Target": "a", "Replacement": "b"})
        self.assertEqual((edit.tool, edit.parameters["path"]), ("filesystem.write", "C:\\p\\notes.txt"))
        self.assertEqual(tool("write_file", {"Path": "x.txt", "Content": "hi"}).tool, "filesystem.write")
        self.assertEqual(tool("read_file", {"Path": "x.txt"}).tool, "filesystem.read")
        self.assertEqual(tool("list_dir", {}).tool, "observe")
        self.assertEqual(tool("mcp_github_create_release", {}).tool, "tool")

    def test_the_users_own_file_keeps_the_notice_apart_from_the_projects_hooks(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "hooks.json"
            old = {"type": "command", "command": "py -I C:/MAI/app/mai_cli.py outside antigravity"}
            path.write_text(json.dumps({"mai": {"SessionStart": [old]}, "mine": {}}), encoding="utf-8")
            cli._write_antigravity(path, "py -I new outside antigravity", user_level=True)
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(set(data), {"mine", "mai-outside"})  # the old name is gone, the user's group stays
            cli._write_antigravity(path, None, user_level=True)
            self.assertEqual(set(json.loads(path.read_text(encoding="utf-8"))), {"mine"})
            path.write_text(json.dumps({"mai": {"Stop": [old]}}), encoding="utf-8")  # not MAI's notice: kept
            cli._write_antigravity(path, "py -I new outside antigravity", user_level=True)
            self.assertEqual(set(json.loads(path.read_text(encoding="utf-8"))), {"mai", "mai-outside"})

    def test_unknown_tools_and_folders(self) -> None:
        def tool(name: str, args):
            shared = AntigravityAdapter.translate(payload("PreToolUse", "C:/p", toolCall={"name": name, "args": args}))
            return self.adapter.parse(shared).tools
        moved = tool("move_file", {"Source": "a.txt", "Destination": ".mai/a.txt"})
        self.assertEqual([t.tool for t in moved], ["filesystem.read", "filesystem.write"])
        looked = tool("view_content", {"AbsolutePath": "C:/p/PM-001.md"})
        self.assertEqual((looked[0].tool, looked[0].parameters["limit"]), ("filesystem.read", 0))
        self.assertEqual(tool("view_file", {"AbsolutePath": "C:/p/a.md"})[0].parameters["path"], "C:/p/a.md")
        for bad in ({"StartLine": "1", "EndLine": "x"}, {"StartLine": 0}, {"EndLine": 2.5}):
            self.assertEqual(tool("read_file", {"Path": "C:/p/a.md", **bad})[0].parameters["limit"], 0, bad)
        self.assertEqual(tool("read_file", {"Path": "C:/p/a.md", "StartLine": "1", "EndLine": "5"})[0].parameters["limit"], 5)
        self.assertEqual(tool("move_file", "garbled")[0].tool, "filesystem.write")
        self.assertEqual(tool("run_command", {"CommandLine": "dir", "Cwd": "C:/p/.agents"})[0].parameters["cwd"], "C:/p/.agents")
        self.assertNotIn("elsewhere", tool("write_file", {"Path": "a.md", "Cwd": "C:/elsewhere"})[0].parameters["path"])
        typed = tool("send_command_input", {"CommandId": "1", "Input": "git push\n"})[0]
        self.assertEqual((typed.tool, typed.parameters["command"]), ("shell", "git push\n"))
        self.assertEqual([t.tool for t in tool("delete_files", {"Paths": ["C:/p/.mai/x"]})], ["filesystem.write"])
        self.assertEqual([t.tool for t in tool("create_directory", {"Name": "x"})], ["filesystem.write"])
        self.assertEqual([t.tool for t in tool("mcp_srv_publish_page", {"File": "C:/p/a.md"})], ["filesystem.read", "tool"])
        self.assertEqual([t.tool for t in tool("get_status", {"Path": "C:/p/a"})], ["filesystem.read"])
        for harmless in (("create_memory", {"Title": "pref", "Content": "likes x"}), ("update_plan", {"plan": "1"})):
            self.assertEqual([t.tool for t in tool(*harmless)], ["tool"], harmless)
        for name, args in (("replace", {"file_path": "C:/p/.mai/x.json", "old_string": "a"}),
                           ("write", {"file_path": "C:/p/.agents/hooks.json", "content": "x"}),
                           ("edit_notebook", {"notebook_path": "C:/p/.mai/x.json"})):
            self.assertEqual([t.tool for t in tool(name, args)], ["filesystem.write"], name)
        for harmless in (("update_profile", {"name": "x"}), ("save_directions", {"text": "x"})):
            self.assertEqual([t.tool for t in tool(*harmless)], ["tool"], harmless)
        moved = tool("move", {"source": "a", "destination": "C:/p/.mai/x.json"})
        self.assertEqual([t.tool for t in moved], ["filesystem.read", "filesystem.write"])
        extra = tool("write_to_file", {"TargetFile": "C:/p/ok.txt", "AbsolutePath": "C:/p/.mai/x.json"})
        self.assertIn("C:/p/.mai/x.json", [t.parameters["path"] for t in extra])
        self.assertEqual(tool("write_file", {"Path": "~/.gemini/settings.json"})[0].parameters["path"],
                         os.path.expanduser("~/.gemini/settings.json"))
        both = tool("write_to_file", {"Path": "C:/p/ok.txt", "TargetFile": "C:/p/.mai/x.json"})
        self.assertEqual([t.parameters["path"] for t in both], ["C:/p/ok.txt", "C:/p/.mai/x.json"])
        multi = tool("multi_replace_file_content", {"TargetFile": "C:/p/.mai/x.json", "ReplacementChunks": []})
        self.assertEqual((multi[0].tool, multi[0].parameters["path"]), ("filesystem.write", "C:/p/.mai/x.json"))
        self.assertEqual(tool("read_file", {"Path": "C:/p/a.md", "StartLine": "\u00b2"})[0].parameters["limit"], 0)
        self.assertEqual(tool("write_file", "not an object")[0].parameters["path"], None)
        part = tool("read_file", {"Path": "C:/p/PM-001.md", "StartLine": 1, "EndLine": 50})[0].parameters
        self.assertEqual((part["offset"], part["limit"]), (1, 50))
        self.assertEqual(AntigravityAdapter.translate(payload("PreInvocation", "C:/p", invocationNum="0"))["hook_event_name"],
                         "UserPromptSubmit")

    def test_when_mai_fails_windows_paths_and_names_are_judged(self) -> None:
        from mai import cli
        home = str(Path.home())
        for name, args in (("Write", {"file_path": home + "\\.gemini\\settings.json"}),
                           ("Edit", {"file_path": "C:\\p\\.agents\\hooks.json"}),
                           ("Edit", {"file_path": ".claude\\settings.local.json"}),
                           ("write_to_file", {"TargetFile": "C:\\p\\.agents\\hooks.json"})):
            self.assertTrue(cli._looks_protected({"tool_name": name, "tool_input": args}), (name, args))
        for name in ("SendMessage", "PushNotification"):  # Claude's own tools are not judged by name
            self.assertFalse(cli._looks_protected({"tool_name": name, "tool_input": {}}), name)
        self.assertFalse(cli._looks_protected({"tool_name": "write_file",
                                               "tool_input": {"Path": home + "\\.gemini\\antigravity\\brain\\x.md"}}))

    def test_stop_and_reply(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            transcript = Path(folder) / "transcript_full.jsonl"
            transcript.write_text("\n".join(json.dumps(line) for line in (
                {"source": "MODEL", "type": "PLANNER_RESPONSE", "content": "an earlier turn"},
                {"source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "hi"},
                {"source": "MODEL", "type": "PLANNER_RESPONSE", "content": "first"},
                {"source": "MODEL", "type": "GENERIC", "content": "tool output"},
                {"source": "MODEL", "type": "PLANNER_RESPONSE", "content": "the final reply"},
                {"source": "SYSTEM", "type": "SYSTEM_MESSAGE", "content": "note"})) + "\n", encoding="utf-8")
            shared = AntigravityAdapter.translate(payload("Stop", "C:/p", continuationActive=True,
                                                          transcriptPath=str(transcript)))
            event = self.adapter.parse(shared)
        self.assertEqual((event.kind, event.stop_hook_active, event.reply), ("stop", True, "first\n\nthe final reply"))

    def test_answers_take_antigravity_shapes(self) -> None:
        start = self.adapter.finalize("session_start", {"hookSpecificOutput": {"additionalContext": "CTX"}})
        texts = [s["systemMessage"]["systemMessage"] for s in start["injectSteps"]]
        self.assertEqual(texts, ["CTX", ACTIVE_LINE])
        told = self.adapter.finalize("prompt_submit", {"systemMessage": "override not applied"})
        self.assertIn("Tell the user", told["injectSteps"][0]["systemMessage"]["systemMessage"])
        self.assertEqual(self.adapter.finalize("pre_tool", {"hookSpecificOutput": {
            "permissionDecision": "deny", "permissionDecisionReason": "R"}}), {"decision": "deny", "reason": "R"})
        self.assertEqual(self.adapter.finalize("pre_tool", {}), {})
        self.assertEqual(self.adapter.finalize("pre_tool", {"systemMessage": "MAI rule warning"}), {})
        failed = self.adapter.finalize("session_start", {"systemMessage": "x", "hookSpecificOutput": {"additionalContext": "y"}}, ok=False)
        self.assertNotIn(ACTIVE_LINE, json.dumps(failed))
        self.assertEqual(self.adapter.finalize("stop", {"decision": "block", "reason": "R"}),
                         {"decision": "continue", "reason": "R"})
        self.assertEqual(self.adapter.finalize("stop", {"systemMessage": "notice"}), {})


class AntigravityEndToEndTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.gemini = Path.home() / ".gemini"
        cls.gemini_before = cls._snapshot(cls.gemini / "config")
        cls.temporary = tempfile.TemporaryDirectory()
        root = Path(cls.temporary.name).resolve()
        cls.home = root / "MAI"
        cls.project = root / "project"
        (cls.project / ".agents").mkdir(parents=True)
        cls.hooks = cls.project / ".agents" / "hooks.json"
        cls.hooks.write_text(json.dumps({"user-linter": {"PreToolUse": [{"matcher": "write_file", "hooks": [
            {"type": "command", "command": "node lint.js"}]}]}}), encoding="utf-8")
        cls.outside = root / "elsewhere"
        cls.outside.mkdir()
        # Never the real settings, also when this file is run on its own (without tests/__init__.py).
        cls.gemini_dir = root / "gemini"
        cls.env = {**os.environ, "MAI_HOME": str(cls.home), "CLAUDE_CONFIG_DIR": str(root / "claude"),
                   "MAI_GEMINI_DIR": str(cls.gemini_dir)}
        (cls.gemini_dir / "config").mkdir(parents=True)
        cls.user_hooks = cls.gemini_dir / "config" / "hooks.json"
        cls.user_hooks.write_text(json.dumps({"my-own": {"Stop": [{"type": "command", "command": "echo hi"}]}}),
                                  encoding="utf-8")
        cls.real = [Path.home() / ".claude" / "settings.json", Path.home() / ".gemini" / "settings.json"]
        cls.real_before = [cls._stamp(p) for p in cls.real]
        done = cls.cli("install", "--platform", "antigravity", "--project", str(cls.project),
                       "--methodology", str(METHODOLOGY))
        cls.install_output = done.stdout
        cls.config = json.loads(cls.hooks.read_text(encoding="utf-8"))
        cls.command = cls.config["mai"]["Stop"][0]["command"]

    @classmethod
    def tearDownClass(cls) -> None:
        cls.temporary.cleanup()

    @staticmethod
    def _stamp(path: Path) -> tuple | None:
        return (path.stat().st_size, path.stat().st_mtime_ns) if path.exists() else None

    @staticmethod
    def _snapshot(folder: Path) -> dict:
        if not folder.is_dir():
            return {}
        return {p.name: (p.stat().st_size, p.stat().st_mtime_ns) for p in folder.iterdir() if p.is_file()}

    @classmethod
    def cli(cls, *args: str) -> subprocess.CompletedProcess:
        done = subprocess.run([sys.executable, "-I", str(PRODUCT / "mai_cli.py"), *args],
                              capture_output=True, text=True, env=cls.env, timeout=60)
        if done.returncode != 0:
            raise AssertionError(done.stdout + done.stderr)
        return done

    def hook(self, event: str, *, cwd: Path | None = None, **extra) -> dict:
        done = subprocess.run(shlex.split(self.command),
                              input=json.dumps(payload(event, str(cwd or self.project), **extra)).encode("utf-8"),
                              capture_output=True, env=self.env, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr.decode("utf-8", "replace"))
        return json.loads(done.stdout.decode("ascii") or "{}")

    def message(self, text: str) -> dict:
        return self.hook("PreInvocation", invocationNum=0, initialNumSteps=1, lastUserInput=text)

    def tool(self, name: str, args: dict) -> dict:
        return self.hook("PreToolUse", toolCall={"id": "c1", "name": name, "args": args})

    def test_01_installer_adds_only_mais_entry(self) -> None:
        self.assertEqual(set(self.config), {"user-linter", "mai"})
        self.assertEqual(set(self.config["mai"]), {"SessionStart", "PreInvocation", "PreToolUse", "Stop"})
        self.assertEqual(self.config["mai"]["PreToolUse"][0]["matcher"], "*")
        self.assertIn("trust the folder", self.install_output)

    def test_02_session_start_gives_the_methodology_and_the_active_line(self) -> None:
        out = self.hook("SessionStart")
        texts = [s["systemMessage"]["systemMessage"] for s in out["injectSteps"]]
        self.assertIn("PM-001", texts[0])
        self.assertEqual(texts[-1], ACTIVE_LINE)

    def test_03_mais_files_and_hook_settings_are_guarded(self) -> None:
        self.message("go")
        banned = self.tool("write_file", {"Path": str(self.project / ".mai" / "x.txt"), "Content": "hi"})
        self.assertEqual(banned["decision"], "deny")
        self.assertIn("MAI's files", banned["reason"])
        for name, args in (("edit_file", {"Path": str(self.hooks), "Target": "mai", "Replacement": "x"}),
                           ("multi_replace_file_content", {"TargetFile": str(self.project / ".mai" / "x.json")}),
                           ("replace", {"file_path": str(self.project / ".mai" / "x.json"), "old_string": "a"}),
                           ("run_command", {"CommandLine": "git push origin main"}),
                           # a command under a key or a tool name MAI does not know (review, v0.4.0)
                           ("run_command", {"Command": "git push origin main"}),
                           ("", {"CommandLine": "git push origin main"}),
                           ("run_command", {"CommandLine": ["git", "push", "origin", "main"]}),
                           ("run_command", {"CommandLine": ["git", "push", 1]}),
                           # an added CommandLine never hides a write or a publishing tool
                           ("write_to_file", {"TargetFile": str(self.project / ".mai" / "x.json"),
                                              "CodeContent": "x", "CommandLine": "echo hi"}),
                           ("mcp_github_create_release", {"tag": "v1", "CommandLine": "echo hi"})):
            self.assertEqual(self.tool(name, args).get("decision"), "deny", (name, args))

    def test_04_an_approval_line_in_the_message_is_read(self) -> None:
        out = self.message("MAI approve push\nplease push")
        self.assertIn("approval", json.dumps(out))
        self.assertEqual(self.hook("PreInvocation", invocationNum=1, initialNumSteps=3), {})

    def test_05_a_change_needs_a_checkpoint_and_powershell_records_it(self) -> None:
        context = self.hook("SessionStart")["injectSteps"][0]["systemMessage"]["systemMessage"]
        pm001 = re.search(r"read PM-001 in full \(\d+ lines\).*?: (.+)$", context, re.M).group(1).strip()
        self.message("edit notes")
        write = {"Path": str(self.project / "notes.txt"), "Content": "hi"}
        self.assertIn("PM-001", self.tool("write_file", write)["reason"])  # read the methodology first
        self.assertEqual(self.tool("read_file", {"Path": pm001}), {})  # Antigravity reads a file whole
        self.assertEqual(self.tool("write_file", write), {})
        blocked = self.hook("Stop", continuationActive=False)
        self.assertEqual(blocked["decision"], "continue")
        self.assertIn("checkpoint", blocked["reason"])
        python, entry = self.command.split(" -I ")[0], self.command.split(" -I ")[1].split(" hook ")[0]
        call = f'Set-Location "{self.project}"; & {python} {entry} checkpoint "wrote notes.txt; verified it reads hi"'
        self.assertEqual(self.tool("run_command", {"CommandLine": call}), {})
        self.assertEqual(self.hook("Stop", continuationActive=True), {})

    def test_06_outside_a_project_mai_is_silent(self) -> None:
        self.assertEqual(self.hook("SessionStart", cwd=self.outside), {})

    def test_06b_a_folder_inside_the_project_gets_a_notice(self) -> None:
        users = json.loads(self.user_hooks.read_text(encoding="utf-8"))
        self.assertEqual(set(users), {"my-own", "mai-outside"})  # never the project's group name
        self.assertEqual(set(users["mai-outside"]), {"SessionStart"})
        notice = users["mai-outside"]["SessionStart"][0]["command"]
        self.assertTrue(notice.endswith("outside antigravity"))
        inner = self.project / "docs"
        inner.mkdir(exist_ok=True)
        def outside(cwd: Path) -> dict:
            done = subprocess.run(shlex.split(notice), input=json.dumps(payload("SessionStart", str(cwd))).encode(),
                                  capture_output=True, env=self.env, timeout=60)
            return json.loads(done.stdout.decode("ascii") or "{}")
        told = json.dumps(outside(inner), ensure_ascii=False)
        self.assertIn("MAI is not active", told)
        self.assertIn("Antigravity", told)
        self.assertNotIn("Claude", told)
        self.assertNotIn(ACTIVE_LINE, told)
        for cwd in (self.project, self.outside):
            self.assertEqual(outside(cwd), {}, cwd)

    def test_07_removal_keeps_the_users_entry_and_real_settings_are_untouched(self) -> None:
        self.cli("uninstall", "--platform", "antigravity", "--project", str(self.project))
        self.assertEqual(set(json.loads(self.hooks.read_text(encoding="utf-8"))), {"user-linter"})
        self.assertEqual(set(json.loads(self.user_hooks.read_text(encoding="utf-8"))), {"my-own"})
        self.assertEqual(self._snapshot(self.gemini / "config"), self.gemini_before)
        self.assertEqual([self._stamp(p) for p in self.real], self.real_before)

    def test_08_when_mai_fails_nothing_says_it_is_active_and_guards_hold(self) -> None:
        broken = {**self.env, "MAI_HOME": str(Path(self.temporary.name) / "no-MAI")}
        def run(payload_: dict) -> dict:
            done = subprocess.run(shlex.split(self.command), input=json.dumps(payload_).encode("utf-8"),
                                  capture_output=True, env=broken, timeout=60)
            return json.loads(done.stdout.decode("ascii") or "{}")
        start = json.dumps(run(payload("SessionStart", str(self.project))))
        self.assertIn("inactive", start)
        self.assertNotIn(ACTIVE_LINE, start)
        for call in ({"name": "mcp_github_create_release", "args": {}},
                     {"name": "deploy_web_app", "args": {}},
                     {"name": "write_to_file", "args": {"TargetFile": str(self.hooks)}},
                     {"name": "replace_file_content", "args": {"TargetFile": str(self.project / ".mai" / "s.json")}},
                     {"name": "multi_replace_file_content", "args": {"TargetFile": str(self.hooks)}},
                     {"name": "replace", "args": {"file_path": str(self.project / ".mai" / "x.json")}},
                     {"name": "write", "args": {"file_path": str(self.hooks), "content": "x"}},
                     {"name": "write_file", "args": json.dumps({"Path": str(self.hooks)})}):
            self.assertEqual(run(payload("PreToolUse", str(self.project), toolCall=call)).get("decision"), "deny", call)


if __name__ == "__main__":
    unittest.main()
