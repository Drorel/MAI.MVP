"""MAI in ordinary Claude conversations (MM-UR-36 to MM-UR-38): the plugin file and what its hooks do.

The hooks run as Claude runs them: from the extracted file, in a process of their own.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

PRODUCT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PRODUCT))

from mai import cli, conversation  # noqa: E402
from mai.installation import Installation  # noqa: E402
from mai.settings import load_settings  # noqa: E402

RULES = """# Rules

## MY-001 — Every reply names the next step

**Required Application:** End every reply with the next step.

**Failure Response:** Add the next step.

**Enforcement:**
- When: reply
- Action: correct
- Unless: \\bnext step\\b|הצעד הבא

## MY-002 — No empty praise

**Required Application:** Do not open with praise.

**Enforcement:**
- When: reply
- Action: warn
- Reply: \\bgreat question\\b

## MY-003 — Reports name their sources

**Required Application:** Name a source for each fact.

**Enforcement:**
- When: prompt
- Action: remind
- Prompt: \\breport\\b|דוח

## MY-004 — Ask, do not guess

**Required Application:** Ask one short question when a request is not clear.

## MY-005 — Keep the status file

**Required Application:** Update Status.md.

**Enforcement:**
- When: turn
- Action: correct
- Requires: Status.md

## MY-006 — Approved documents wait

**Required Application:** Ask before changing them.

**Enforcement:**
- Action: approve:write
- Paths: Approved/**
"""


class PluginCase(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.home = self.root / "MAI"
        patch = mock.patch.dict(os.environ, {"MAI_HOME": str(self.home)})
        patch.start()
        self.addCleanup(patch.stop)
        cli.install_app(PRODUCT.parent / "Methodology")
        self.installation = Installation.load(self.home)
        self.write(RULES)

    def write(self, text: str) -> None:
        (self.home / "Project-Rules.md").write_text(text, encoding="utf-8")

    def make(self) -> Path:
        """The plugin, extracted as Claude has it."""
        package = conversation.make(self.installation, self.root / "out", today="2026-12-29")
        folder = self.root / f"plugin {package.stem}"
        with zipfile.ZipFile(package) as archive:
            archive.extractall(folder)
        return folder

    def hook(self, plugin: Path, what: str, session: str = "s-1", cwd: Path | None = None, *,
             data: Path | None = None, **fields: object) -> dict:
        env = {k: v for k, v in os.environ.items() if k != "MAI_HOME"}
        env["CLAUDE_PLUGIN_DATA"] = str(data or self.root / "data")
        payload = {"session_id": session, "cwd": str(cwd or self.root), **fields}
        done = subprocess.run([sys.executable, "-I", "-X", "utf8", str(plugin / "scripts/mai_conversation.py"), what],
                              input=json.dumps(payload).encode("utf-8"), capture_output=True, env=env, timeout=60)
        self.assertEqual((done.returncode, done.stderr), (0, b""))
        return json.loads(done.stdout.decode("utf-8")) if done.stdout else {}

    def told(self, plugin: Path, prompt: str, **more: object) -> str:
        return self.hook(plugin, "message", prompt=prompt, **more).get("hookSpecificOutput", {}).get("additionalContext", "")

    def reply(self, plugin: Path, text: str, *, again: bool = False, **more: object) -> str:
        answer = self.hook(plugin, "reply", last_assistant_message=text, stop_hook_active=again, **more)
        self.assertIn(answer.get("decision"), (None, "block"))
        return answer.get("reason", "")


class FileTests(PluginCase):
    def test_the_file_holds_what_can_work_without_a_project(self) -> None:
        plugin = self.make()
        manifest = json.loads((plugin / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertEqual((manifest["name"], manifest["version"]), ("mai-conversations", "1.0.1"))
        rules = (plugin / "scripts/Rules.md").read_text(encoding="utf-8")
        text = (plugin / "scripts/for-the-assistant.md").read_text(encoding="utf-8")
        for present in ("MY-001", "MY-002", "MY-003", "MY-004"):
            self.assertIn(present, rules)
            self.assertIn(present, text)
        for absent in ("MY-005", "MY-006"):
            self.assertNotIn(absent, rules + text)
        self.assertIn("LLM04", text)  # the digest of the methodology
        self.assertFalse((plugin / "bin").exists())  # Claude refuses a plugin that has one
        for path in plugin.rglob("*"):
            if path.is_file():
                self.assertNotIn(b"\r\n", path.read_bytes(), path.name)

    def test_nothing_of_this_computer_is_in_the_file(self) -> None:
        plugin = self.make()
        everything = b"".join(p.read_bytes() for p in plugin.rglob("*") if p.is_file())
        record = json.loads((self.home / "installation.json").read_text(encoding="utf-8"))
        for private in (str(self.home), self.home.as_posix(), Path.home().name, record["digest_key_hex"],
                        record["installation_id"]):
            self.assertNotIn(private.encode("utf-8"), everything)

    def test_the_window_can_say_when_the_file_is_old(self) -> None:
        self.assertIsNone(conversation.status(self.installation)["made"])
        self.make()
        made = conversation.status(self.installation)["made"]
        self.assertEqual((made["number"], made["changed"], made["there"]), (1, False, True))
        self.write(RULES.replace("Requires: Status.md", "Requires: Other.md"))  # not part of the file
        self.assertFalse(conversation.status(self.installation)["made"]["changed"])
        self.write(RULES.replace("Add the next step.", "Say who does what next."))
        self.assertTrue(conversation.status(self.installation)["made"]["changed"])
        self.make()
        made = conversation.status(self.installation)["made"]
        self.assertEqual((made["number"], made["changed"]), (2, False))

    def test_a_file_that_is_there_is_never_replaced(self) -> None:
        first = conversation.make(self.installation, self.root / "out")
        before = first.read_bytes()
        conversation.record_path(self.installation).write_text("damaged", encoding="utf-8")
        self.assertIsNone(conversation.last_made(self.installation))
        second = conversation.make(self.installation, self.root / "out")
        self.assertEqual(second.name, "MAI-Conversations-2.zip")
        self.assertEqual(first.read_bytes(), before)

    def test_rules_that_do_not_fit_are_refused_not_cut(self) -> None:
        self.write(RULES + "\n## MY-009 — Long\n\n**Required Application:** " + "word " * 2000 + "\n")
        status = conversation.status(self.installation)
        self.assertEqual(status["problem"], "too-long")
        self.assertGreater(status["over"], 0)
        with self.assertRaises(conversation.PluginProblem):
            conversation.make(self.installation, self.root / "out")
        self.assertFalse((self.root / "out").exists())

    def test_it_works_without_rules(self) -> None:
        (self.home / "Project-Rules.md").unlink()
        plugin = self.make()
        self.assertIn("LLM01", self.told(plugin, "Hello"))
        self.assertEqual(self.reply(plugin, "MAI is active in this conversation. Rules no. 1, 2026-12-29.\nHi"), "")


class ConversationTests(PluginCase):
    SIGN = "MAI is active in this conversation. Rules no. 1, 2026-12-29."

    def setUp(self) -> None:
        super().setUp()
        self.plugin = self.make()

    def test_the_rules_come_once_and_again_after_twenty_messages(self) -> None:
        first = self.told(self.plugin, "How many days are in April?")
        self.assertIn("MY-001", first)
        self.assertIn(self.SIGN, first)
        self.assertNotIn("{{", first)
        self.assertLess(len(first), 10_000)
        for _ in range(19):
            self.assertEqual(self.told(self.plugin, "And in May?"), "")
        self.assertIn("MY-001", self.told(self.plugin, "And in June?"))
        self.assertIn("MY-001", self.told(self.plugin, "Hello", session="another"))

    def test_a_reminder_comes_with_the_message_it_fits(self) -> None:
        self.told(self.plugin, "Hello")
        self.assertIn("Name a source for each fact", self.told(self.plugin, "Write a short report"))
        self.assertIn("Name a source for each fact", self.told(self.plugin, "כתוב דוח קצר"))
        self.assertEqual(self.told(self.plugin, "Thanks"), "")

    def test_a_broken_rule_sends_the_reply_back_once_for_the_missing_part(self) -> None:
        self.told(self.plugin, "Hello")
        asked = self.reply(self.plugin, self.SIGN + "\nHi there.")
        self.assertIn("Add the next step.", asked)
        self.assertIn("do not write it again", asked)
        self.assertNotIn(self.SIGN, asked)
        self.assertEqual(self.reply(self.plugin, "Next step: tell me more.", again=True), "")
        self.assertEqual(self.told(self.plugin, "Fine"), "")  # corrected: nothing more to say

    def test_a_correction_that_did_not_help_is_told_and_never_repeated(self) -> None:
        self.told(self.plugin, "Hello")
        self.assertTrue(self.reply(self.plugin, self.SIGN + "\nHi."))
        self.assertEqual(self.reply(self.plugin, "All good.", again=True), "")
        note = self.told(self.plugin, "Fine")
        self.assertIn("Every reply names the next step", note)
        self.assertIn("Tell the user", note)
        # A platform that does not report the second round does not get an endless one.
        self.assertTrue(self.reply(self.plugin, "Hi."))
        self.assertEqual(self.reply(self.plugin, "Hi."), "")

    def test_a_warning_does_not_send_back_and_is_told_with_the_next_message(self) -> None:
        self.told(self.plugin, "Hello")
        self.assertEqual(self.reply(self.plugin, self.SIGN + "\nGreat question. Next step: read."), "")
        self.assertIn("No empty praise", self.told(self.plugin, "Go on"))
        self.assertEqual(self.told(self.plugin, "Go on"), "")

    def test_a_correction_that_does_what_the_rule_asks_is_accepted(self) -> None:
        self.write("## D-1 — Done\n\n**Required Application:** Show a check.\n\n**Enforcement:**\n- When: reply\n"
                   "- Action: correct\n- Reply: \\bdone\\b\n- Unless: \\bresult\\b\n\n"
                   "## D-2 — No praise\n\n**Required Application:** x\n\n**Enforcement:**\n- When: reply\n"
                   "- Action: correct\n- Reply: \\bgreat\\b\n")
        plugin = self.make()
        sign = "MAI is active in this conversation. Rules no. 2, 2026-12-29.\n"
        self.told(plugin, "Hello")
        self.assertTrue(self.reply(plugin, sign + "It is done."))
        self.assertEqual(self.reply(plugin, "I have not verified it yet.", again=True), "")
        self.assertEqual(self.told(plugin, "Fine"), "")
        # The addition itself broke another rule: not sent back again, but told.
        self.assertTrue(self.reply(plugin, "It is done."))
        self.assertEqual(self.reply(plugin, "Great! The result is 4.", again=True), "")
        note = self.told(plugin, "Fine")
        self.assertIn("No praise", note)
        self.assertNotIn('"Done"', note)

    def test_a_note_that_does_not_fit_waits_and_is_not_cut(self) -> None:
        rule = ("## W-{0} — " + "Long name {0} " * 6 + "\n\n**Required Application:** x\n\n**Enforcement:**\n- When: reply\n"
                "- Action: warn\n- Reply: \\bgreat\\b\n\n")
        rules = "".join(rule.format(n) for n in range(5))
        self.write(rules)
        room = conversation.TEXT_LIMIT - conversation.content(self.installation).size - 80
        self.write(rules + "## L-1 — Long\n\n**Required Application:** " + "w" * room + "\n")
        self.assertGreater(conversation.content(self.installation).size, conversation.TEXT_LIMIT - 200)
        plugin = self.make()
        for _ in range(20):
            self.told(plugin, "Hello")
        self.reply(plugin, "Great")
        first, second = self.told(plugin, "Hello"), self.told(plugin, "Hello")
        self.assertLess(len(first), 10_000)
        for number in range(5):
            told = [f'"Long name {number} ' in text.partition("did not follow")[2] for text in (first, second)]
            self.assertEqual(sum(told), 1, (number, told))
        self.assertEqual(self.told(plugin, "Hello"), "")

    def test_a_second_end_of_the_reply_keeps_the_note(self) -> None:
        self.told(self.plugin, "Hello")
        self.assertEqual(self.reply(self.plugin, self.SIGN + "\nGreat question. Next step: read."), "")
        self.assertEqual(self.reply(self.plugin, "Next step: read."), "")
        self.assertIn("No empty praise", self.told(self.plugin, "Go on"))

    def test_a_guidance_rule_with_the_same_id_does_not_lend_its_name(self) -> None:
        self.write(RULES + "\n## MY-001 — Be polite\n\n**Required Application:** Be polite.\n")
        plugin = self.make()
        self.told(plugin, "Hello")
        self.assertIn('"Every reply names the next step"', self.reply(plugin, "Hi."))

    def test_the_first_reply_shows_that_mai_is_active(self) -> None:
        # In Claude's cloud other text may come with the message (Owner's test 2026-12-30: an English line for
        # a Hebrew question), so the assistant gets both lines and chooses by what the user writes.
        first = self.told(self.plugin, "<context>Some English words that the app adds here</context> כמה ימים יש באפריל?")
        asked = self.reply(self.plugin, "30. הצעד הבא: אין.")
        for text in (first, asked):
            self.assertIn("MAI פעיל בשיחה הזו. כללים מספר 1, 2026-12-29.", text)
            self.assertIn(self.SIGN, text)
        self.assertEqual(self.reply(self.plugin, "MAI פעיל בשיחה הזו. כללים מספר 1, 2026-12-29.", again=True), "")
        self.told(self.plugin, "ובמאי?")
        self.assertEqual(self.reply(self.plugin, "31. הצעד הבא: אין."), "")

    def test_the_end_of_a_conversation_brings_the_summary(self) -> None:
        self.told(self.plugin, "Hello")
        for prompt in ("סיימנו להיום", "done for today, thanks", "Close chat", "<context>\nadded by the app\n</context>\n\nסיימנו להיום",
                       "<context>added by the app</context> סיימנו להיום", "סיימנו\nלהיום"):
            note = self.told(self.plugin, prompt)
            self.assertIn("ask the user once", note, prompt)
            self.assertIn("copying into the next conversation", note)
            self.assertIn("feedback on the work by the method and a short summary", note)
            self.assertIn("what worked well", note)
        self.assertEqual(self.told(self.plugin, "סיימתי את הפרק הראשון, מה עכשיו?"), "")
        for mode, expected in (("always", "end this reply with a short summary"), ("never", "")):
            settings = {**load_settings(self.home), "summary": mode, "ending": "summary"}
            (self.home / "settings.json").write_text(json.dumps(settings), encoding="utf-8")
            plugin = self.make()
            self.told(plugin, "Hello", session=mode)
            note = self.told(plugin, "סיימנו להיום", session=mode)
            self.assertIn(expected, note) if expected else self.assertEqual(note, "")
            self.assertNotIn("what worked well", note)
        (self.home / "settings.json").write_text('{"ending": "feedback"}', encoding="utf-8")
        plugin = self.make()
        self.told(plugin, "Hello", session="feedback")
        note = self.told(plugin, "סיימנו להיום", session="feedback")
        self.assertIn("what worked well", note)
        self.assertNotIn("summary", note)

    def test_it_is_silent_where_mai_itself_works(self) -> None:
        project = self.root / "project"
        (project / ".claude").mkdir(parents=True)
        (project / ".mai").mkdir()
        self.assertTrue(self.told(self.plugin, "Hello", cwd=project))  # rules are kept, but MAI was removed
        (project / ".claude/settings.local.json").write_text('{"hooks": "python C:/MAI/app/mai_cli.py hook"}', encoding="utf-8")
        self.assertEqual(self.told(self.plugin, "Hello", cwd=project, session="s-2"), "")
        self.assertEqual(self.reply(self.plugin, "Hi.", cwd=project, session="s-2"), "")
        with mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": str(project)}):  # the assistant went into a folder
            self.assertEqual(self.told(self.plugin, "Hello", cwd=project / ".mai", session="s-3"), "")

    def test_a_failure_never_stops_the_conversation(self) -> None:
        for name in ("made.json", "Rules.md"):
            shutil.move(self.plugin / "scripts" / name, self.root / name)
        self.assertEqual(self.told(self.plugin, "Hello"), "")
        self.assertEqual(self.reply(self.plugin, "Hi."), "")
        done = subprocess.run([sys.executable, "-I", str(self.plugin / "scripts/mai_conversation.py"), "message"],
                              input=b"not json", capture_output=True, timeout=60)
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, b"", b""))

    def test_what_is_kept_between_messages_holds_no_text(self) -> None:
        self.told(self.plugin, "a secret question")
        self.reply(self.plugin, "a secret answer")
        kept = [p.read_text(encoding="utf-8") for p in (self.root / "data").iterdir()]
        self.assertEqual(len(kept), 1)
        self.assertNotIn("secret", kept[0])
        self.assertNotIn("s-1", kept[0])

    @unittest.skipUnless(shutil.which("sh"), "needs a POSIX shell")
    def test_the_command_that_claude_runs(self) -> None:
        hooks = json.loads((self.plugin / "hooks/hooks.json").read_text(encoding="utf-8"))["hooks"]
        self.assertEqual(set(hooks), {"UserPromptSubmit", "Stop"})
        command = hooks["UserPromptSubmit"][0]["hooks"][0]["command"].replace(
            "${CLAUDE_PLUGIN_ROOT}", self.plugin.as_posix())
        env = {**os.environ, "CLAUDE_PLUGIN_DATA": str(self.root / "data")}
        done = subprocess.run([shutil.which("sh"), "-c", command], capture_output=True, env=env, timeout=60,
                              input=json.dumps({"session_id": "x", "cwd": str(self.root), "prompt": "שלום"}).encode("utf-8"))
        self.assertIn("MAI פעיל", done.stdout.decode("utf-8"), done.stderr)


if __name__ == "__main__":
    unittest.main()
