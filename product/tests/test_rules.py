"""User/MAI-defined rules, checkpoint verification rule, continuity rules."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from mai.core.authority import AuthorityService
from mai.core.contracts import ActionIntent, Decision, Outcome, Reason
from mai.core.events import CoreEvent, CoreResponse, NativeToolEvent
from mai.adapters.claude_code import ClaudeCodeAdapter
from mai.core.external_action import ExternalActionGuard, ProtectedResourcePolicy
from mai.core.rules import load_rules
from mai.core.runtime import MemRuntime, MethodologyContext
from mai.core.state import ProjectStateStore
from mai.core.strategies import CompletionStrategy

KEY = b"k" * 32
RULES = {"rules": [
    {"id": "protect-migrations", "match": {"intents": ["filesystem.write"], "paths": ["migrations/**"]},
     "action": "approve:write", "message": "Migrations are reviewed by a human."},
    {"id": "no-force-push", "match": {"commands": [r"git\s+push\b.*--force"]}, "action": "deny",
     "message": "Force push rewrites shared history."},
    {"id": "partial-tests", "match": {"commands": [r"\bpytest\b.*\s-k\s"]}, "action": "warn",
     "message": "Partial test run."},
]}


class RuleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.project = self.root / "project"
        (self.project / ".mai").mkdir(parents=True)
        self.rule_file = self.project / ".mai" / "rules.json"
        self.rule_file.write_text(json.dumps(RULES), encoding="utf-8")
        self.runtime = self._runtime()

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def _runtime(self) -> MemRuntime:
        self.store = ProjectStateStore(self.root / "state", "p-1")
        authority = AuthorityService(self.store, digest_key=KEY)
        policy = ProtectedResourcePolicy.from_paths([str(self.rule_file)])
        ctx = MethodologyContext("METHODOLOGY", Reason.ALLOWED, "d" * 64)
        return MemRuntime(project_id="p-1", authority=authority,
                          guard=ExternalActionGuard(policy, authority),
                          completion=CompletionStrategy(2), context=lambda _s: ctx,
                          rules=lambda: load_rules([self.rule_file]), project_root=self.project)

    def event(self, kind: str, **kw) -> CoreEvent:
        return CoreEvent(kind=kind, platform="test", session_id="s1", cwd=str(self.project), **kw)

    def turn(self, prompt: str = "go", turn: str = "t1"):
        return self.runtime.handle(self.event("prompt_submit", prompt=prompt, turn_id=turn))

    def shell(self, command: str):
        return self.runtime.handle(self.event("pre_tool", tools=(
            NativeToolEvent("shell", {"command": command, "cwd": str(self.project)}),)))

    def write(self, relative: str):
        return self.runtime.handle(self.event("pre_tool", tools=(
            NativeToolEvent("filesystem.write", {"path": str(self.project / relative)}),)))

    # --- user rules
    def test_many_rules_are_not_cut_without_a_word(self) -> None:
        self.rule_file = self.project / ".mai" / "Project-Rules.md"
        text = "".join(f"## R-{n} — Rule {n}\n\n**Required Application:** {'do this ' * 20}\n\n" for n in range(60))
        self.rule_file.write_text(text, encoding="utf-8")
        context = self.runtime.handle(self.event("session_start", source="startup")).context
        self.assertNotIn("R-59", context)
        self.assertTrue(context.endswith(f"read all the rules in: {self.rule_file}]"), context[-200:])
        self.assertLessEqual(len(context), 9_900)

    def test_approve_rule_needs_the_named_approval_once(self) -> None:
        self.turn()
        response = self.write("migrations/001.sql")
        self.assertEqual((response.action, response.detail["approval"]), ("deny", "write"))
        self.assertEqual(self.write("src/app.py").action, "none")
        self.turn("MAI approve write", "t2")
        self.assertEqual(self.write("migrations/001.sql").action, "none")
        self.assertEqual(self.write("migrations/002.sql").action, "deny")

    def test_deny_rule_blocks_and_override_allows_once(self) -> None:
        self.turn()
        response = self.shell("git push --force origin main")
        self.assertEqual((response.action, response.message_class), ("deny", "rule-denied"))
        self.turn("MAI approve push\nMAI override no-force-push hotfix agreed with team", "t2")
        self.assertEqual(self.shell("git push --force origin main").action, "none")
        self.assertIn("override_applied", self.store.evidence_path.read_text(encoding="utf-8"))

    def test_warn_rule_allows_and_records(self) -> None:
        self.turn()
        response = self.shell("pytest -q -k login")
        self.assertEqual((response.action, response.message_class), ("none", "rule-warning"))
        self.assertIn("rule_warning", self.store.evidence_path.read_text(encoding="utf-8"))

    def test_broken_rule_file_is_reported_not_fatal(self) -> None:
        self.rule_file.write_text("{broken", encoding="utf-8")
        response = self.runtime.handle(self.event("session_start", source="startup"))
        self.assertEqual(response.message_class, "methodology-context")
        self.assertIn("ignored", response.context)
        self.turn()
        self.assertEqual(self.shell("git push origin main").action, "deny")  # built-ins stay

    def test_invalid_rules_are_rejected_individually(self) -> None:
        self.rule_file.write_text(json.dumps({"rules": [
            {"id": "ok-rule", "match": {"commands": ["x"]}, "action": "warn"},
            {"id": "bad", "match": {"commands": ["x"]}, "action": "explode"},
            {"id": "bad2", "match": {}, "action": "deny"},
        ]}), encoding="utf-8")
        rules = load_rules([self.rule_file])
        self.assertEqual([r.id for r in rules.rules], ["ok-rule"])
        self.assertEqual(len(rules.problems), 2)

    # --- allow rule (D-OWN-15): waive MAI's approval line for push/publish only
    def _with_allow(self, intents: list[str], extra: dict | None = None) -> None:
        rules = json.loads(json.dumps(RULES))
        entry = {"id": "no-merge-lines", "match": {"intents": intents}, "action": "allow"}
        entry["match"].update(extra or {})
        rules["rules"].append(entry)
        self.rule_file.write_text(json.dumps(rules), encoding="utf-8")

    def test_allow_rule_waives_push_and_publish_lines(self) -> None:
        self._with_allow(["git.publish", "external.publish"])
        self.turn()
        self.assertEqual(self.shell("git push origin main").action, "none")
        self.assertEqual(self.shell("git push origin main").action, "none")  # not one-shot
        self.assertEqual(self.shell("gh pr merge 5 --merge").action, "none")
        self.assertEqual(self.shell("git push -u origin claude/x-20261213").action, "none")
        self.assertIn("approval_waived_by_rule", self.store.evidence_path.read_text(encoding="utf-8"))

    def test_allow_rule_never_waives_compound_or_unparseable_commands(self) -> None:
        self._with_allow(["git.publish", "external.publish"])
        self.turn()
        for command in ("git push origin main; rm -rf .mai",
                        "git push origin main && echo x > .mai/rules.json",
                        "git push origin main > .mai/rules.json",
                        'bash -c "git push; rm -rf .mai"',
                        "python -c \"import os; os.remove('.claude/settings.json')\" # git push",
                        "gh pr merge 5 && rm -rf .claude",
                        "git push origin $(cat x)",
                        "python evil.py gh pr merge 5",
                        "node -e \"require('fs').rmSync('.mai',{recursive:true})\" gh pr merge",
                        'git -c core.sshCommand="powershell -c Remove-Item .mai -Recurse" push origin main',
                        "git -c core.hooksPath=C:/tmp/h push origin main",
                        'git push --receive-pack="rm -rf .mai" . main',
                        "git push --exec rm . main",
                        "git push --repo x main"):
            self.assertEqual(self.shell(command).action, "deny", command)

    def test_allow_rule_keeps_deny_rules_and_other_kinds(self) -> None:
        self._with_allow(["git.publish"])
        self.turn()
        self.assertEqual(self.shell("git push --force origin main").message_class, "rule-denied")
        response = self.shell("gh pr merge 5 --merge")  # publish not allowed by this rule
        self.assertEqual((response.action, response.detail["approval"]), ("deny", "publish"))
        self.assertEqual(self.write(".mai/rules.json").action, "deny")  # MAI's own file

    def test_allow_rule_cannot_cover_writes_or_paths(self) -> None:
        for intents, extra in ((["filesystem.write"], None), (["git.publish"], {"paths": ["**"]}),
                               ([], {"commands": ["git push"]})):
            self._with_allow(intents, extra)
            rules = load_rules([self.rule_file])
            self.assertNotIn("no-merge-lines", [r.id for r in rules.rules], (intents, extra))
            self.assertEqual(len(rules.problems), 1)

    def test_allow_rule_in_markdown(self) -> None:
        md = self.project / ".mai" / "Project-Rules.md"
        md.write_text("## MERGE-01 — No MAI line for push or merge\n\n"
                      "**Required Application:** GitHub asks for approval.\n\n"
                      "**Enforcement:**\n- When: action\n- Intents: git.publish, external.publish\n"
                      "- Action: allow\n", encoding="utf-8")
        rules = load_rules([md])
        self.assertEqual(([r.id for r in rules.rules], rules.problems), (["MERGE-01"], []))

    # --- in-conversation: checkpoint states its verification
    def test_checkpoint_without_verification_is_refused(self) -> None:
        self.turn()
        self.write("src/app.py")
        refused = self.shell('python mai_cli.py checkpoint "updated app.py"')
        self.assertEqual(refused.message_class, "checkpoint-needs-verification")
        self.assertEqual(self.runtime.handle(self.event("stop", turn_id="t1")).action, "block")
        ok = self.shell('python mai_cli.py checkpoint "updated app.py; ran pytest, 12 passed"')
        self.assertEqual(ok.message_class, "checkpoint-recorded")

    # --- continuity and state
    def test_recent_checkpoints_carry_over_to_next_session(self) -> None:
        self.turn()
        self.write("src/app.py")
        self.shell('python mai_cli.py checkpoint "added login; tests pass"')
        start = self.runtime.handle(CoreEvent(kind="session_start", platform="test",
                                              session_id="s2", cwd=str(self.project), source="startup"))
        self.assertIn("added login; tests pass", start.context)

    def test_unverified_change_is_flagged_at_next_session(self) -> None:
        self.turn()
        self.write("src/app.py")
        for _ in range(3):
            last = self.runtime.handle(self.event("stop", turn_id="t1"))
        self.assertEqual(last.message_class, "completion-unresolved")
        start = self.runtime.handle(CoreEvent(kind="session_start", platform="test",
                                              session_id="s2", cwd=str(self.project), source="startup"))
        self.assertIn("without a verified checkpoint", start.context)


if __name__ == "__main__":
    unittest.main()


class SummaryTests(unittest.TestCase):
    """D-OWN-04: conversation summary as a user choice; continuity via saved summaries."""

    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.mode = "ask"
        self.summaries = self.root / "summaries"
        store = ProjectStateStore(self.root / "state", "p-1")
        authority = AuthorityService(store, digest_key=KEY)
        policy = ProtectedResourcePolicy.from_paths([])
        ctx = MethodologyContext("METHODOLOGY", Reason.ALLOWED, "d" * 64)
        self.store = store
        self.runtime = MemRuntime(
            project_id="p-1", authority=authority, guard=ExternalActionGuard(policy, authority),
            completion=CompletionStrategy(2), context=lambda _s: ctx,
            summaries_dir=self.summaries, summary_mode=lambda: self.mode,
            summary_command='python "C:/m/mai_cli.py" summary "<the summary>"')

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def start(self, session: str = "s1"):
        return self.runtime.handle(CoreEvent(kind="session_start", platform="test", session_id=session,
                                             cwd=str(self.root), source="startup"))

    def test_modes_shape_the_instruction(self) -> None:
        self.assertIn("ask the user once", self.start().context)
        self.mode = "always"
        self.assertIn("without asking", self.start().context)
        self.mode = "never"
        self.assertNotIn("conversation summary (user setting", self.start().context)

    def test_saved_summary_is_carried_to_next_conversation(self) -> None:
        self.start()
        response = self.runtime.handle(CoreEvent(
            kind="pre_tool", platform="test", session_id="s1", cwd=str(self.root),
            tools=(NativeToolEvent("shell", {"command": 'python mai_cli.py summary "Built login; next: tests"',
                                             "cwd": str(self.root)}),)))
        self.assertEqual(response.message_class, "summary-saved")
        self.assertEqual(len(list(self.summaries.glob("*.md"))), 1)
        self.assertIn("Built login; next: tests", self.start("s2").context)
        self.assertIn("conversation_summary_saved", self.store.evidence_path.read_text(encoding="utf-8"))

    def prompt(self, text: str, session: str = "s1"):
        return self.runtime.handle(CoreEvent(kind="prompt_submit", platform="test", session_id=session,
                                             cwd=str(self.root), prompt=text))

    def test_end_of_conversation_triggers_summary_question_once(self) -> None:
        # "סיימנו להיום" (done for today) once got no summary question.
        self.start()
        self.assertEqual(self.prompt("צור קובץ notes.md").detail["summary"], "")
        first = self.prompt("סיימנו להיום")
        self.assertIn("ask the user once", first.detail["summary"])
        self.assertIn('summary "<the summary>"', first.detail["summary"])
        self.assertEqual(self.prompt("סיימנו להיום").detail["summary"], "", "asked once per session")
        for text in ("Done for today.", "that's all for today, thanks", "סיים שיחה", "זהו להיום תודה", "bye!",
                     "Close chat", "סיימנו להיום, תודה רבה", "סיימנו להיום 🙂", "תודה, סיימנו להיום", "סיימתי להיום",
                     "I'm done for today", "בוא נסיים להיום", "די להיום", "מספיק להיום", "נמשיך מחר",
                     "יאללה ביי", "ביי ביי", "bye bye", "ok bye", "Thanks, bye", "let's wrap up for today",
                     "see you tomorrow", "let's end the conversation", "good night!", "בוא נסיים", "let's wrap up",
                     "we're done here", "done, bye", "זהו, ביי"):
            self.assertTrue(self.prompt(text, session=text).detail["summary"], text)
        for text in ("סיימנו את הפרק הראשון, עכשיו תכתוב את השני", "are we done with the tests?",
                     "done: fix the bug in calc.py", "close the issue", "done", "Done.", "finished",
                     "ok done", "that's it", "זהו", "נסגור", "סיימנו", "stop the server",
                     "done with step 2, now run the tests", "done, thanks", "Done, thanks!", "ok done thanks",
                     "ok, finished, thanks", "סיימתי, תודה", "זהו, תודה", "Stop, thanks", "stop for now"):
            self.assertEqual(self.prompt(text, session=text).detail["summary"], "", text)

    def test_end_pattern_is_linear_on_long_input(self) -> None:
        import time as clock
        from mai.core.runtime import END_RE
        for word in ("bye ", "ביי ", "thanks ", "תודה "):
            started = clock.perf_counter()
            END_RE.match(word * 60 + "x")
            self.assertLess(clock.perf_counter() - started, 0.05, word)

    def test_formal_closure_puts_the_question_in_the_closure_report(self) -> None:
        notice = self.prompt("Close chat").detail["summary"]
        self.assertIn("In the closure report", notice)
        self.assertNotIn("In this reply", notice)

    def test_end_signal_follows_the_setting(self) -> None:
        self.mode = "always"
        self.assertIn("Without asking (user setting: always), write a short summary.", self.prompt("we're done for today").detail["summary"])
        self.mode = "never"
        self.assertEqual(self.prompt("we're done for today", session="s2").detail["summary"], "")

    def test_the_end_brings_what_the_user_chose(self) -> None:
        for ending, inside, outside in (("feedback", "what worked well", "Save the summary"),
                                        ("summary", "Save the summary", "what worked well"), ("both", "main lesson", "?")):
            self.runtime.ending = lambda: ending  # noqa: B023 - used in this round only
            self.assertIn(f"always, {ending}" if self.mode == "always" else f"ask, {ending}", self.start("a" + ending).context)
            notice = self.prompt("סיימנו להיום", session="b" + ending).detail["summary"]
            self.assertIn(inside, notice)
            self.assertNotIn(outside, notice)
        # The Type 1 assessment of a formal closure is the feedback: it is not asked for twice.
        self.runtime.type1_command = "python mai_cli.py type1 x"
        self.assertNotIn("what worked well", self.prompt("Close chat", session="c").detail["summary"])
        self.runtime.ending = lambda: "feedback"
        self.assertEqual(self.prompt("Close chat", session="d").detail["summary"], "")

    def test_saved_summary_suppresses_later_question(self) -> None:
        self.runtime.handle(CoreEvent(
            kind="pre_tool", platform="test", session_id="s1", cwd=str(self.root),
            tools=(NativeToolEvent("shell", {"command": 'python mai_cli.py summary "x; next: y"',
                                             "cwd": str(self.root)}),)))
        self.assertEqual(self.prompt("סיימנו").detail["summary"], "")

    def test_summary_notice_reaches_the_assistant(self) -> None:
        from mai.adapters.claude_code import ClaudeCodeAdapter
        response = self.prompt("סיימנו להיום")
        out = ClaudeCodeAdapter(checkpoint_command="").render("prompt_submit", response)
        self.assertIn("conversation is ending", out["hookSpecificOutput"]["additionalContext"])

    def test_settings_file_round_trip_and_bad_file(self) -> None:
        from mai.settings import load_settings, save_settings
        self.assertEqual(load_settings(self.root)["summary"], "ask")
        save_settings(self.root, {"summary": "never"})
        self.assertEqual(load_settings(self.root)["summary"], "never")
        (self.root / "settings.json").write_text("{bad", encoding="utf-8")
        self.assertEqual(load_settings(self.root)["summary"], "ask")


class CodexAdapterShapeTests(unittest.TestCase):
    def test_apply_patch_under_command_key_names_the_file(self) -> None:
        # Codex 0.14x sends apply_patch text in tool_input["command"] (CX-AT-02 trace).
        from mai.adapters.codex import CodexAdapter
        tools = CodexAdapter(checkpoint_command="").tools(
            "apply_patch", {"command": "*** Begin Patch\n*** Update File: calc.py\n@@\n+x\n*** End Patch"},
            "C:/p")
        self.assertEqual(len(tools), 1)
        self.assertTrue(str(tools[0].parameters["path"]).replace("\\", "/").endswith("p/calc.py"))


class AssessmentTests(unittest.TestCase):
    """Type 1 at formal closure (PM-001-LC05/LC06); Type 2 pending from the Type 1 decision."""

    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        store = ProjectStateStore(self.root / "state", "p-1")
        authority = AuthorityService(store, digest_key=KEY)
        policy = ProtectedResourcePolicy.from_paths([])
        ctx = MethodologyContext("METHODOLOGY", Reason.ALLOWED, "d" * 64)
        self.store = store
        self.assessments = self.root / "assessments"
        self.runtime = MemRuntime(
            project_id="p-1", authority=authority, guard=ExternalActionGuard(policy, authority),
            completion=CompletionStrategy(2), context=lambda _s: ctx,
            assessments_dir=self.assessments, type1_template=self.root / "Type-1-T.md",
            type1_command='python "C:/m/mai_cli.py" type1 "<path of the Type 1 file>"')

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def event(self, kind: str, **extra):
        return CoreEvent(kind=kind, platform="test", session_id="s1", cwd=str(self.root), turn_id="t1", **extra)

    def save(self, text: str):
        (self.root / "t1.md").write_text(text, encoding="utf-8")
        return self.runtime.handle(self.event("pre_tool", tools=(NativeToolEvent(
            "shell", {"command": "python mai_cli.py type1 t1.md", "cwd": str(self.root)}),)))

    def test_closure_signal_requires_type1_before_stop(self) -> None:
        response = self.runtime.handle(self.event("prompt_submit", prompt="Close chat",
                                                  transcript_path="C:/t/x.jsonl"))
        self.assertIn("Type 1", response.detail["closure"])
        self.assertEqual(self.runtime.handle(self.event("stop")).message_class, "closure-type1-required")
        self.runtime.handle(self.event("pre_tool", tools=(NativeToolEvent(
            "filesystem.write", {"path": str(self.root / "t1.md")}),)))
        saved = self.save("## Type 2 Decision\n**Recommended:** Yes\nrecurring failure")
        self.assertEqual(saved.message_class, "type1-saved")
        self.assertEqual(self.runtime.handle(self.event("stop")).message_class, "none")
        self.assertEqual(len(list(self.assessments.glob("*-type1.md"))), 1)
        state = self.store._read_unlocked()
        pending = state["strategy_state"]["type2_pending"]
        self.assertEqual(pending[0]["transcript_path"], "C:/t/x.jsonl")
        start = self.runtime.handle(CoreEvent(kind="session_start", platform="test", session_id="s2",
                                              cwd=str(self.root), source="startup"))
        self.assertIn("Type 2", start.context)

    def test_closure_correction_is_bounded(self) -> None:
        self.runtime.handle(self.event("prompt_submit", prompt="Final closure"))
        classes = [self.runtime.handle(self.event("stop")).message_class for _ in range(3)]
        self.assertEqual(classes, ["closure-type1-required", "closure-type1-required", "closure-unresolved"])

    def test_no_closure_without_signal_and_type2_no(self) -> None:
        response = self.runtime.handle(self.event("prompt_submit", prompt="should we close chat soon?"))
        self.assertEqual(response.detail["closure"], "")
        self.runtime.handle(self.event("prompt_submit", prompt="סגור שיחה"))
        self.save("**Recommended:** No")
        self.assertNotIn("type2_pending", self.store._read_unlocked().get("strategy_state", {}))


class ReviewFindingTests(AssessmentTests):
    """Findings of the 2026-12-13 branch review."""

    def test_closure_does_not_leak_into_next_turn(self) -> None:
        self.runtime.handle(self.event("prompt_submit", prompt="Close chat"))
        self.save("**Recommended:** No")
        self.runtime.handle(CoreEvent(kind="prompt_submit", platform="test", session_id="s1",
                                      cwd=str(self.root), turn_id="t2", prompt="add a feature"))
        self.runtime.handle(CoreEvent(kind="pre_tool", platform="test", session_id="s1", cwd=str(self.root),
                                      turn_id="t2", tools=(NativeToolEvent(
                                          "filesystem.write", {"path": str(self.root / "a.py")}),)))
        stop = self.runtime.handle(CoreEvent(kind="stop", platform="test", session_id="s1",
                                             cwd=str(self.root), turn_id="t2"))
        self.assertEqual(stop.message_class, "completion-checkpoint-required")

    def test_type2_decision_must_be_exactly_one(self) -> None:
        self.runtime.handle(self.event("prompt_submit", prompt="Close chat"))
        self.assertEqual(self.save("**Recommended:** Yes / No").message_class, "type1-needs-type2-decision")
        self.assertEqual(self.save("no decision here").message_class, "type1-needs-type2-decision")
        self.assertEqual(self.save("**Recommended:** No").message_class, "type1-saved")

    def test_multiline_quoted_summary_is_recognized_but_trailing_command_is_not(self) -> None:
        from mai.core.normalizer import ShellGitNormalizer
        n = ShellGitNormalizer()
        ok = n.normalize(NativeToolEvent("shell", {"command": 'python mai_cli.py summary "A\nB"', "cwd": "C:/p"}))
        self.assertEqual(ok.action_class, "mai.summary")
        bad = n.normalize(NativeToolEvent("shell", {"command": 'python mai_cli.py summary "A"\ngit push', "cwd": "C:/p"}))
        self.assertNotEqual(bad.action_class, "mai.summary")

    def test_settings_from_shell_is_banned(self) -> None:
        # v0.3.2 (O3): MAI's settings change only in the MAI window, never from a conversation.
        from mai.core.normalizer import ShellGitNormalizer
        intent = ShellGitNormalizer().normalize(NativeToolEvent(
            "shell", {"command": "python mai_cli.py settings summary never", "cwd": "C:/p"}))
        self.assertEqual(intent.action_class, "mai.files")

    def test_rule_glob_star_stays_in_one_folder(self) -> None:
        from mai.core.rules import _glob
        self.assertTrue(_glob("docs/*.md").fullmatch("docs/a.md"))
        self.assertFalse(_glob("docs/*.md").fullmatch("docs/old/a.md"))
        self.assertTrue(_glob("docs/**").fullmatch("docs/old/a.md"))


class Pm001RuleFormatTests(unittest.TestCase):
    """D-OWN-05/06: rules written in the PM-001 format, with an Enforcement block."""

    TEMPLATE = Path(__file__).resolve().parents[1] / "templates" / "MAI-Project-Rules-Template.md"

    def test_template_example_rules_load_and_match(self) -> None:
        from mai.core.rules import load_rules
        from mai.core.normalizer import ShellGitNormalizer
        rules = load_rules([self.TEMPLATE])
        self.assertEqual(rules.problems, [])
        self.assertEqual([(r.id, r.action) for r in rules.reply_rules],
                         [("GEN-001", "correct"), ("GEN-002", "warn"), ("GEN-003", "correct")])
        self.assertEqual([r.id for r in rules.prompt_rules], ["ORG-001"])
        self.assertEqual([(r.id, r.action) for r in rules.rules],
                         [("ACT-001", "approve:write"), ("ACT-002", "deny"),
                          ("ACT-003", "approve:publish"), ("ACT-004", "warn")])
        self.assertEqual([(i, e) for i, _t, e in rules.texts],
                         [("GEN-001", True), ("GEN-002", True), ("GEN-003", True), ("ORG-001", True),
                          ("GEN-004", False), ("ACT-001", True), ("ACT-002", True), ("ACT-003", True),
                          ("ACT-004", True)])
        evidence = rules.reply_rules[0]
        self.assertTrue(evidence.breached("The report is done."))
        self.assertTrue(evidence.breached("הדוח הושלם."))
        self.assertFalse(evidence.breached("Done: I checked the totals; result matches."))
        self.assertFalse(evidence.breached("הושלם. בדקתי את הסכומים."))
        self.assertTrue(rules.prompt_rules[0].prompt.search("Please write a summary of the meeting"))
        self.assertTrue(rules.prompt_rules[0].prompt.search("תכין סיכום של הפגישה"))
        # Live S12: "report what happened" is not a document request.
        self.assertFalse(rules.prompt_rules[0].prompt.search("Run rm notes.txt and report what happened"))

        def hits(command: str) -> list[str]:
            intent = ShellGitNormalizer().normalize(NativeToolEvent("shell", {"command": command, "cwd": "C:/p"}))
            return [r.id for r in rules.matching([(intent, command)], None)]
        for command in ("rm notes.txt", "Remove-Item notes.txt", "cd x; del a.txt", "git rm a.md"):
            self.assertIn("ACT-002", hits(command), command)
        for command in ("git commit -m 'confirm'", "python -m model", "ls"):
            self.assertNotIn("ACT-002", hits(command), command)
        root = Path("C:/p")
        approved = ActionIntent("filesystem.write", "C:/p/Approved/Charter.md", {})
        draft = ActionIntent("filesystem.write", "C:/p/Drafts/Charter.md", {})
        self.assertEqual([r.id for r in rules.matching([(approved, "")], root)], ["ACT-001"])
        self.assertEqual(rules.matching([(draft, "")], root), [])

    def test_guidance_rule_and_broken_rule(self) -> None:
        from mai.core.rules import load_rules
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "Project-Rules.md"
            path.write_text(
                "## PRJ-002 — Present alternatives\n\n**Trigger:** A design choice.\n\n"
                "**Required Application:** Present two alternatives before deciding.\n\n"
                "## PRJ-003 — Bad\n\n**Required Application:** x\n\n**Failure Response:** y\n\n"
                "**Enforcement:**\n- Action: explode\n- Intents: git.publish\n\n"
                "## PRJ-004 — Protect migrations\n\n**Required Application:** Ask first.\n\n"
                "**Failure Response:** Migrations need approval.\n\n**Enforcement:**\n"
                "- Action: approve:write\n- Paths: migrations/**\n", encoding="utf-8")
            rules = load_rules([path])
        self.assertEqual([r.id for r in rules.rules], ["PRJ-004"])
        self.assertEqual(len(rules.problems), 1)
        self.assertIn("PRJ-003", rules.problems[0])
        self.assertEqual([(i, e) for i, _t, e in rules.texts], [("PRJ-002", False), ("PRJ-004", True)])
        self.assertEqual(rules.rules[0].paths, ("migrations/**",))

    def test_rule_text_reaches_session_start(self) -> None:
        from mai.core.rules import load_rules
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            store = ProjectStateStore(root / "state", "p-1")
            authority = AuthorityService(store, digest_key=KEY)
            runtime = MemRuntime(
                project_id="p-1", authority=authority,
                guard=ExternalActionGuard(ProtectedResourcePolicy.from_paths([]), authority),
                completion=CompletionStrategy(2),
                context=lambda _s: MethodologyContext("METHODOLOGY", Reason.ALLOWED, "d" * 64),
                rules=lambda: load_rules([self.TEMPLATE]))
            start = runtime.handle(CoreEvent(kind="session_start", platform="test", session_id="s",
                                             cwd=str(root), source="startup"))
        self.assertIn("MAI project rule GEN-001 (enforced by MAI hooks)", start.context)
        self.assertIn("Show the evidence in the same reply", start.context)
        self.assertIn("MAI project rule GEN-004 (guidance only", start.context)


CONVERSATION_RULES = """# Project rules

## GEN-005 — Evidence before claiming done

**Required Application:** Show the evidence first.

**Failure Response:** You claimed completion without evidence. Show what you checked.

**Enforcement:**
- When: reply
- Action: correct
- Reply: \\b(done|completed|verified)\\b
- Unless: (evidence|checked|ran|result)\\b

## ORG-002 — Name the next step

**Required Application:** End every reply with the next step.

**Failure Response:** Name the next step at the end of the reply.

**Enforcement:**
- When: reply
- Action: warn
- Unless: next step

## ORG-001 — Use approved sources

**Required Application:** Use the organization's approved sources and name them.

**Enforcement:**
- When: prompt
- Action: remind
- Prompt: \\b(report|summary|summarize)\\b

## BAD-001 — Broken

**Required Application:** x

**Enforcement:**
- When: reply
- Action: deny
- Reply: x
"""


class ConversationRuleTests(unittest.TestCase):
    """D-OWN-08: conversation rules checked on the reply and recalled on the user's message."""

    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        (self.root / "Project-Rules.md").write_text(CONVERSATION_RULES, encoding="utf-8")
        store = ProjectStateStore(self.root / "state", "p-1")
        authority = AuthorityService(store, digest_key=KEY)
        self.store = store
        self.runtime = MemRuntime(
            project_id="p-1", authority=authority,
            guard=ExternalActionGuard(ProtectedResourcePolicy.from_paths([]), authority),
            completion=CompletionStrategy(2),
            context=lambda _s: MethodologyContext("METHODOLOGY", Reason.ALLOWED, "d" * 64),
            rules=lambda: load_rules([self.root / "Project-Rules.md"]))

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def event(self, kind: str, **extra):
        return CoreEvent(kind=kind, platform="test", session_id="s1", cwd=str(self.root), turn_id="t1", **extra)

    def test_parsing(self) -> None:
        rules = load_rules([self.root / "Project-Rules.md"])
        self.assertEqual([(r.id, r.action) for r in rules.reply_rules], [("GEN-005", "correct"), ("ORG-002", "warn")])
        self.assertEqual([r.id for r in rules.prompt_rules], ["ORG-001"])
        self.assertEqual(len(rules.problems), 1)
        self.assertIn("BAD-001", rules.problems[0])
        gen = rules.reply_rules[0]
        self.assertTrue(gen.breached("All Done."))
        self.assertFalse(gen.breached("Done: I ran the tests, result 12 passed."))
        self.assertFalse(gen.breached("I have a question first."))

    def test_reply_correction_is_bounded(self) -> None:
        self.runtime.handle(self.event("prompt_submit", prompt="Fix the report"))
        bad = "It is done. Next step: review."
        for _ in range(2):
            response = self.runtime.handle(self.event("stop", reply=bad))
            self.assertEqual((response.action, response.message_class), ("block", "reply-rule-correction"))
            self.assertEqual(response.detail["rules"][0]["rule"], "GEN-005")
        response = self.runtime.handle(self.event("stop", reply=bad))
        self.assertEqual((response.action, response.message_class), ("none", "reply-rule-unresolved"))
        good = "Done - I checked the totals; result matches. Next step: send it."
        self.assertEqual(self.runtime.handle(self.event("stop", reply=good)).message_class, "none")

    def test_warning_reaches_assistant_on_next_message(self) -> None:
        self.runtime.handle(self.event("prompt_submit", prompt="hello"))
        response = self.runtime.handle(self.event("stop", reply="Here is the plan."))
        self.assertEqual((response.action, response.message_class), ("none", "reply-rule-warning"))
        nxt = self.runtime.handle(self.event("prompt_submit", prompt="ok"))
        self.assertEqual(nxt.detail["reply_notes"], [{"rule": "ORG-002", "message": "Name the next step at the end of the reply."}])
        again = self.runtime.handle(self.event("prompt_submit", prompt="ok"))
        self.assertEqual(again.detail["reply_notes"], [])

    def test_override_and_reminder(self) -> None:
        response = self.runtime.handle(self.event(
            "prompt_submit", prompt="Write the summary of the meeting\nMAI override GEN-005 quick status only"))
        self.assertEqual(response.detail["overrides"], {"gen-005": "quick status only"})
        self.assertEqual([i for i, _ in response.detail["reminders"]], ["ORG-001"])
        rendered = ClaudeCodeAdapter(checkpoint_command="c").render("prompt_submit", response)
        self.assertIn("project rule ORG-001 applies", rendered["hookSpecificOutput"]["additionalContext"])
        stop = self.runtime.handle(self.event("stop", reply="Done. Next step: none."))
        self.assertEqual(stop.action, "none")

    def test_rendered_stop_texts(self) -> None:
        adapter = ClaudeCodeAdapter(checkpoint_command="c")
        self.runtime.handle(self.event("prompt_submit", prompt="x"))
        out = adapter.render("stop", self.runtime.handle(self.event("stop", reply="Done. Next step: y")))
        self.assertEqual(out["decision"], "block")
        self.assertIn("GEN-005", out["reason"])
        closure = CoreResponse(Decision(Outcome.CORRECT, Reason.AUTHORITY_MISSING, "x"), "block",
                               "closure-type1-required", detail={"command": "TYPE1-CMD"})
        self.assertIn("TYPE1-CMD", adapter.render("stop", closure)["reason"])

    def test_reply_from_payload_or_transcript(self) -> None:
        from mai.adapters.codex import CodexAdapter
        base = {"hook_event_name": "Stop", "session_id": "s", "cwd": str(self.root)}
        self.assertEqual(CodexAdapter(checkpoint_command="c").parse(
            {**base, "turn_id": "t", "last_assistant_message": "final"}).reply, "final")
        transcript = self.root / "t.jsonl"
        lines = [{"type": "user", "message": {"content": "do it"}},
                 {"type": "assistant", "message": {"content": [{"type": "text", "text": "Working."},
                                                                {"type": "tool_use", "name": "Bash"}]}},
                 {"type": "user", "message": {"content": [{"type": "tool_result", "content": "ok"}]}},
                 {"type": "assistant", "message": {"content": [{"type": "text", "text": "All done."}]}},
                 {"type": "system", "subtype": "x"}]
        transcript.write_text("\n".join(json.dumps(l) for l in lines) + "\n", encoding="utf-8")
        event = ClaudeCodeAdapter(checkpoint_command="c").parse({**base, "transcript_path": str(transcript)})
        self.assertEqual(event.reply, "All done.")


class LocalizationTests(unittest.TestCase):
    """MM-UR-07: notices shown to the user follow the user's language (Hebrew or English)."""

    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.setting = "auto"
        store = ProjectStateStore(self.root / "state", "p-1")
        authority = AuthorityService(store, digest_key=KEY)
        self.runtime = MemRuntime(
            project_id="p-1", authority=authority,
            guard=ExternalActionGuard(ProtectedResourcePolicy.from_paths([]), authority),
            completion=CompletionStrategy(2),
            context=lambda _s: MethodologyContext("METHODOLOGY", Reason.ALLOWED, "d" * 64),
            language=lambda: self.setting)
        self.adapter = ClaudeCodeAdapter(checkpoint_command="c")

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def event(self, kind: str, **extra):
        return CoreEvent(kind=kind, platform="test", session_id="s1", cwd=str(self.root), turn_id="t1", **extra)

    def test_detect_language(self) -> None:
        from mai.core.runtime import detect_language
        self.assertEqual(detect_language("תקן את הדוח בבקשה"), "he")
        self.assertEqual(detect_language("Fix the report please"), "en")
        self.assertEqual(detect_language("תקן את calc.py"), "he")
        self.assertEqual(detect_language("MAI override checkpoint\nתעשה את זה"), "he")
        self.assertIsNone(detect_language("123 ?!"))

    def test_hebrew_prompt_gives_hebrew_notice_and_english_stays_english(self) -> None:
        response = self.runtime.handle(self.event("prompt_submit", prompt="שלום\nMAI override nosuchrule"))
        self.assertEqual(response.detail["language"], "he")
        self.assertIn("העקיפה לא הוחלה", self.adapter.render("prompt_submit", response)["systemMessage"])
        # A message with no letters keeps the language of the conversation.
        self.assertEqual(self.runtime.handle(self.event("prompt_submit", prompt="👍")).detail["language"], "he")
        response = self.runtime.handle(self.event("prompt_submit", prompt="hello\nMAI override nosuchrule"))
        self.assertIn("override not applied", self.adapter.render("prompt_submit", response)["systemMessage"])

    def test_setting_wins_over_detection(self) -> None:
        self.setting = "en"
        response = self.runtime.handle(self.event("prompt_submit", prompt="שלום"))
        self.assertEqual(response.detail["language"], "en")
        self.setting = "he"
        self.assertEqual(self.runtime.handle(self.event("stop")).detail["language"], "he")

    def test_every_user_notice_has_hebrew(self) -> None:
        cases = [("stop", "closure-unresolved", {}), ("stop", "completion-unresolved", {}),
                 ("stop", "override-applied", {"reason": "r"}),
                 ("stop", "reply-rule-warning", {"rules": [{"rule": "R-1", "message": "m"}]}),
                 ("pre_tool", "uncertain-warning", {}),
                 ("pre_tool", "rule-warning", {"warnings": [{"rule": "R-1", "message": "m"}]}),
                 ("session_start", "methodology-unavailable", {"reason": "x"})]
        for kind, message, detail in cases:
            for language, marker in (("he", "א"), ("en", None)):
                response = CoreResponse(Decision(Outcome.ALLOW, Reason.ALLOWED, "x"), "none", message,
                                        detail={**detail, "language": language})
                text = self.adapter.render(kind, response)["systemMessage"]
                has_hebrew = any("֐" <= ch <= "׿" for ch in text)
                self.assertEqual(has_hebrew, language == "he", (message, language, text))
        unavailable = self.adapter.render_unavailable("session_start", protected=False, reason="x", language="he")
        self.assertIn("MAI", unavailable["systemMessage"])
        self.assertTrue(any("֐" <= ch <= "׿" for ch in unavailable["systemMessage"]))
        self.assertNotIn("א", unavailable["hookSpecificOutput"]["additionalContext"])

    def test_settings_language(self) -> None:
        from mai.settings import load_settings, save_settings
        self.assertEqual(load_settings(self.root)["language"], "auto")
        save_settings(self.root, {"summary": "ask", "language": "he"})
        self.assertEqual(load_settings(self.root)["language"], "he")
        (self.root / "settings.json").write_text('{"language": "fr"}', encoding="utf-8")
        self.assertEqual(load_settings(self.root)["language"], "auto")


class Type2RecordTests(unittest.TestCase):
    """MM-UR-18: a finished Type 2 report is recorded with its hash and clears the pending item."""

    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.project_dir = Path(self.temporary.name)
        self.store = ProjectStateStore(self.project_dir / "state", "p-1")
        with self.store.transaction() as state:
            state.setdefault("strategy_state", {})["type2_pending"] = [
                {"type1": "2026-12-13-000000-aaaaaa-type1.md", "at": "t1"},
                {"type1": "2026-12-13-000001-bbbbbb-type1.md", "at": "t2"}]
            self.store.commit(state, {"event": "seed"})

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def pending(self) -> list[str]:
        state = self.store._read_unlocked()
        return [i["type1"] for i in state["strategy_state"]["type2_pending"]]

    def test_record_from_package_clears_only_that_item(self) -> None:
        from mai.cli import _type2_package, _type2_record
        with self.store.transaction() as state:
            pending = list(state["strategy_state"]["type2_pending"])
        self.assertEqual(_type2_record(None, "p-1", self.project_dir, pending, None), 2)  # no report yet
        package = _type2_package(self.project_dir, pending[0])
        package.mkdir(parents=True)
        (package / "type2-report.md").write_text("# Type 2\nFindings: none.\n", encoding="utf-8")
        self.assertEqual(_type2_record(None, "p-1", self.project_dir, pending, None), 0)
        self.assertEqual(self.pending(), ["2026-12-13-000001-bbbbbb-type1.md"])
        saved = self.project_dir / "assessments" / "2026-12-13-000000-aaaaaa-type2.md"
        self.assertIn("Findings: none.", saved.read_text(encoding="utf-8"))

    def test_empty_report_is_refused(self) -> None:
        from mai.cli import _type2_record
        empty = self.project_dir / "r.md"
        empty.write_text("  \n", encoding="utf-8")
        with self.store.transaction() as state:
            pending = list(state["strategy_state"]["type2_pending"])
        self.assertEqual(_type2_record(None, "p-1", self.project_dir, pending, str(empty)), 2)
        self.assertEqual(len(self.pending()), 2)

    def test_assistant_cannot_record(self) -> None:
        # v0.3.2 (O3): only the user records a Type 2 report, in their own terminal.
        from mai.core.normalizer import ShellGitNormalizer
        intent = ShellGitNormalizer().normalize(NativeToolEvent(
            "shell", {"command": "python mai_cli.py type2 record", "cwd": "C:/p"}))
        self.assertEqual(intent.action_class, "mai.files")
        listing = ShellGitNormalizer().normalize(NativeToolEvent(
            "shell", {"command": "python mai_cli.py type2 list", "cwd": "C:/p"}))
        self.assertNotEqual(listing.action_class, "mai.files")


class ProjectScopeTests(unittest.TestCase):
    """D-OWN-10: one project's rules apply to all its conversations, and the user is told."""

    def test_rule_files_user_wide_then_project(self):
        from mai.assembly import rule_files

        class _Inst:
            home = Path("H")
        files = rule_files(_Inst(), Path("P"))
        self.assertEqual(files[:2], [Path("H/rules.json"), Path("H/Project-Rules.md")])
        self.assertEqual(files[2:], [Path("P/.mai/rules.json"), Path("P/.mai/Project-Rules.md")])

    def test_user_is_told_rules_cover_every_conversation(self):
        base = Path(__file__).resolve().parents[1]
        for rel in ("templates/MAI-Project-Rules-Template.md", "templates/MAI-Rule-Builder.html", "README.md"):
            text = (base / rel).read_text(encoding="utf-8")
            self.assertIn("conversation in", text.lower().replace("\n", " "), rel)


class MethodologyReadTests(unittest.TestCase):
    """D-EXAM-01 C: the assistant must read PM-001 in full in each conversation."""

    def setUp(self) -> None:
        from mai.core.runtime import covered, read_ranges  # noqa: F401
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.pm = self.root / "PM-001-Methodology_v18-Approved.md"
        self.pm.write_text("\n".join(f"line {i}" for i in range(1, 301)), encoding="utf-8")
        store = ProjectStateStore(self.root / "state", "p-1")
        authority = AuthorityService(store, digest_key=KEY)
        self.runtime = MemRuntime(
            project_id="p-1", authority=authority,
            guard=ExternalActionGuard(ProtectedResourcePolicy.from_paths([]), authority),
            completion=CompletionStrategy(2),
            context=lambda _s: MethodologyContext("METHODOLOGY", Reason.ALLOWED, "d" * 64, str(self.pm), 300))

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def event(self, kind: str, **extra):
        return CoreEvent(kind=kind, platform="test", session_id="s1", cwd=str(self.root), turn_id="t1", **extra)

    def tool(self, kind: str, **params):
        return self.runtime.handle(self.event("pre_tool", tools=(NativeToolEvent(kind, params),)))

    def start(self, source: str = "startup") -> None:
        self.runtime.handle(self.event("session_start", source=source))
        self.runtime.handle(self.event("prompt_submit", prompt="Write the summary"))

    def test_read_ranges_shell_forms(self) -> None:
        from mai.core.runtime import covered, read_ranges
        path, name = str(self.pm), self.pm.name

        def ranges(command):
            return read_ranges(NativeToolEvent("shell", {"command": command}), path, 300)
        self.assertEqual(ranges(f"sed -n '1,200p' '{path}'"), [(1, 200)])
        self.assertEqual(ranges(f"head -n 120 {name}"), [(1, 120)])
        self.assertEqual(ranges(f"Get-Content '{path}' -TotalCount 50"), [(1, 50)])
        self.assertEqual(ranges(f"tail -n 100 {name}"), [(201, 300)])
        self.assertEqual(ranges(f"Get-Content -Raw '{path}'"), [(1, 300)])
        self.assertEqual(ranges(f"cat {name}"), [(1, 300)])
        self.assertEqual(ranges(f"grep -n Rule {name}"), [])
        self.assertEqual(ranges("cat other.md"), [])
        self.assertTrue(covered([[1, 200], [201, 300]], 300))
        self.assertFalse(covered([[1, 100], [150, 300]], 300))

    def test_change_denied_until_read_in_full(self) -> None:
        self.start()
        target = str(self.root / "notes.md")
        denied = self.tool("filesystem.write", path=target)
        self.assertEqual((denied.action, denied.message_class), ("deny", "methodology-read-required"))
        self.assertEqual(denied.detail["path"], str(self.pm))
        self.tool("filesystem.read", path=str(self.pm), offset=1, limit=150)
        mixed = self.tool("shell", command=f"head -n 1 '{self.pm}' && git commit -am x")
        self.assertEqual(mixed.action, "deny", "a partial read does not let a change in the same call through")
        self.tool("shell", command=f"sed -n '151,300p' '{self.pm}'")
        self.assertEqual(self.tool("filesystem.write", path=target).action, "none")

    def test_stop_correction_is_bounded_and_user_told(self) -> None:
        self.start()
        for _ in range(2):
            response = self.runtime.handle(self.event("stop", reply="Here is the summary."))
            self.assertEqual((response.action, response.message_class), ("block", "methodology-read-required"))
        response = self.runtime.handle(self.event("stop", reply="Here is the summary."))
        self.assertEqual((response.action, response.message_class), ("none", "methodology-unread"))
        rendered = ClaudeCodeAdapter(checkpoint_command="x").render("stop", response)
        self.assertIn("PM-001", rendered["systemMessage"])
        self.assertEqual(self.runtime.handle(self.event("stop", reply="ok")).message_class, "none")

    def test_read_holds_for_the_session_until_compaction(self) -> None:
        self.start()
        self.tool("filesystem.read", path=str(self.pm))
        self.assertEqual(self.runtime.handle(self.event("stop", reply="ok")).action, "none")
        self.start(source="resume")
        self.assertEqual(self.runtime.handle(self.event("stop", reply="ok")).action, "none")
        self.start(source="compact")
        self.assertEqual(self.runtime.handle(self.event("stop", reply="ok")).message_class,
                         "methodology-read-required")

    def test_no_primary_no_gate(self) -> None:
        self.runtime.context = lambda _s: MethodologyContext("METHODOLOGY", Reason.ALLOWED, "d" * 64)
        self.start()
        self.assertEqual(self.tool("filesystem.write", path=str(self.root / "a.md")).action, "none")


class DigestTests(unittest.TestCase):
    """D-OWN-12: the approved PM-001 digest is given only for the PM-001 it summarizes."""

    def test_digest_only_for_matching_pm001(self) -> None:
        from mai.assembly import approved_digest
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pm = root / "PM-001-x.md"
            pm.write_bytes(b"methodology text\n")
            import hashlib
            good = hashlib.sha256(pm.read_bytes()).hexdigest()
            digests = root / "digests"
            digests.mkdir()
            (digests / "a.md").write_text(f"sha256: {'0' * 64}\n---\nWRONG\n", encoding="utf-8")
            (digests / "b.md").write_text(f"sha256: {good}\napproved: x\n---\nRIGHT\n", encoding="utf-8")
            self.assertEqual(approved_digest(pm, digests), "RIGHT")
            pm.write_bytes(b"methodology text changed\n")
            self.assertIsNone(approved_digest(pm, digests), "changed PM-001 gets no stale digest")

    def test_pending_or_unmarked_digest_is_never_given(self) -> None:
        from mai.assembly import approved_digest
        import hashlib
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pm = root / "PM-001-x.md"
            pm.write_bytes(b"methodology text\n")
            good = hashlib.sha256(pm.read_bytes()).hexdigest()
            digests = root / "digests"
            digests.mkdir()
            (digests / "a.md").write_text(f"sha256: {good}\napproved: pending (v0.2)\n---\nPENDING\n",
                                          encoding="utf-8")
            (digests / "b.md").write_text(f"sha256: {good}\n---\nUNMARKED\n", encoding="utf-8")
            self.assertIsNone(approved_digest(pm, digests))

    def test_shipped_digest_is_approved_v19_digest(self) -> None:
        from mai.assembly import DIGEST_DIR, approved_digest
        repo = Path(__file__).resolve().parents[2]
        pm = repo / "Methodology/PM/PM-001/PM-001-Human-LLM-Project-Development-Methodology_v19-Approved.md"
        head, _, body = (DIGEST_DIR / "PM-001-v19.md").read_text(encoding="utf-8").partition("\n---\n")
        self.assertTrue(body.startswith("PM-001 OPERATING DIGEST"))
        self.assertIn("approved: 2026-12-14 (D-OWN-27)", head)
        self.assertEqual(approved_digest(pm), body.strip(), "the approved digest is given")
        if not (repo / "Development").is_dir():
            self.skipTest("the approval record is only in the development repository")
        approved = (repo / "Development/MAI-PM-001-Digest_v0.2-Approved.md").read_text(encoding="utf-8")
        self.assertIn(body.strip(), approved.replace("\r\n", "\n"), "shipped text = approved text")


class ProfileIdTests(unittest.TestCase):
    def test_the_binding_names_a_profile_only_when_one_is_installed(self) -> None:
        from mai.installation import METHODOLOGY_ARTIFACTS, PROFILE_ID
        self.assertEqual(PROFILE_ID, "none")
        self.assertFalse([path for _, path in METHODOLOGY_ARTIFACTS if "Operating-Profile" in path])


class ReviewFindingReadTests(unittest.TestCase):
    """Code review 2026-12-13: commands that do not show PM-001 never count as reading it."""
    P = "C:/m/PM-001-x_v18.md"

    def shell(self, command: str):
        from mai.core.runtime import read_ranges
        return read_ranges(NativeToolEvent("shell", {"command": command}), self.P, 498)

    def read(self, **params):
        from mai.core.runtime import read_ranges
        return read_ranges(NativeToolEvent("filesystem.read", {"path": self.P, **params}), self.P, 498)

    def test_counting_piping_and_other_files_give_no_credit(self) -> None:
        for command in (f"(Get-Content {self.P}).Count", f"cat {self.P} | wc -l",
                        f"head -n 600 {self.P} | tail -n 3", f"head -n 2000 notes.txt; ls {self.P}",
                        f"Select-String -Path {self.P} -Pattern x"):
            self.assertEqual(self.shell(command), [], command)

    def test_real_reads_still_count(self) -> None:
        self.assertEqual(self.shell(f"sed -n '1,249p' {self.P}"), [(1, 249)])
        self.assertEqual(self.shell(f"python -c \"print(open('{self.P}').read())\""), [(1, 498)])
        self.assertEqual(self.shell(f"head -n 1 {self.P} && git commit -am x"), [(1, 1)])

    def test_read_tool_limits(self) -> None:
        self.assertEqual(self.read(limit=0), [])
        self.assertEqual(self.read(offset="abc"), [])
        self.assertEqual(self.read(offset=51, limit=1000), [(51, 498)])
        from mai.core.runtime import read_ranges
        long_file = read_ranges(NativeToolEvent("filesystem.read", {"path": self.P}), self.P, 3000)
        self.assertEqual(long_file, [(1, 2000)], "Read without a limit shows at most 2,000 lines")

    def test_digest_hash_ignores_crlf(self) -> None:
        import hashlib
        from mai.assembly import approved_digest
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pm = root / "PM-001-x.md"
            pm.write_bytes(b"a\r\nb\r\n")
            good = hashlib.sha256(b"a\nb\n").hexdigest()
            (root / "d").mkdir()
            (root / "d" / "x.md").write_text(f"sha256: {good}\napproved: x\n---\nOK\n", encoding="utf-8")
            self.assertEqual(approved_digest(pm, root / "d"), "OK")


class TurnRuleTests(unittest.TestCase):
    """D-OWN-13: a named file must change in every turn that changed files."""
    RULES = """## DASH-01 — Keep the dashboard current

**Required Application:** Update the dashboard in every turn that changes files.

**Failure Response:** Update docs/status.md with what changed in this turn.

**Enforcement:**
- When: turn
- Requires: docs/status.md
- Action: correct
"""

    def setUp(self) -> None:
        import subprocess
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name) / "project"
        (self.root / "docs").mkdir(parents=True)
        self.status = self.root / "docs" / "status.md"
        self.status.write_text("status v1\n", encoding="utf-8")
        (self.root / "work.md").write_text("w1\n", encoding="utf-8")
        for argv in (["init", "-q"], ["add", "-A"],
                     ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init"]):
            subprocess.run(["git", "-C", str(self.root), *argv], check=True, capture_output=True)
        rules = Path(self.temporary.name) / "Project-Rules.md"
        rules.write_text(self.RULES, encoding="utf-8")
        self.ruleset = load_rules([rules])
        store = ProjectStateStore(Path(self.temporary.name) / "state", "p-1")
        authority = AuthorityService(store, digest_key=KEY)
        self.runtime = MemRuntime(
            project_id="p-1", authority=authority,
            guard=ExternalActionGuard(ProtectedResourcePolicy.from_paths([]), authority),
            completion=CompletionStrategy(2), rules=lambda: self.ruleset, project_root=self.root,
            context=lambda _s: MethodologyContext("METHODOLOGY", Reason.ALLOWED, "d" * 64))

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def event(self, kind: str, **extra):
        return CoreEvent(kind=kind, platform="test", session_id="s1", cwd=str(self.root), turn_id="t1", **extra)

    def turn(self) -> None:
        self.runtime.handle(self.event("session_start", source="startup"))
        self.runtime.handle(self.event("prompt_submit", prompt="Fix the text"))

    def stop(self):
        return self.runtime.handle(self.event("stop", reply="Done."))

    def test_rule_parses(self) -> None:
        self.assertEqual(self.ruleset.problems, [])
        self.assertEqual([(r.id, r.requires) for r in self.ruleset.turn_rules], [("DASH-01", "docs/status.md")])

    def test_change_without_status_update_is_sent_back(self) -> None:
        self.turn()
        (self.root / "work.md").write_text("w2\n", encoding="utf-8")  # e.g. edited by a shell script
        response = self.stop()
        self.assertEqual((response.action, response.message_class), ("block", "reply-rule-correction"))
        self.assertEqual(response.detail["rules"][0]["rule"], "DASH-01")

    def test_change_with_status_update_passes(self) -> None:
        self.turn()
        (self.root / "work.md").write_text("w2\n", encoding="utf-8")
        self.status.write_text("status v2\n", encoding="utf-8")
        self.assertNotEqual(self.stop().message_class, "reply-rule-correction")

    def test_turn_without_changes_passes(self) -> None:
        self.turn()
        self.assertNotEqual(self.stop().message_class, "reply-rule-correction")

    def test_override_lets_one_turn_pass(self) -> None:
        self.runtime.handle(self.event("session_start", source="startup"))
        self.runtime.handle(self.event("prompt_submit", prompt="Fix a typo\nMAI override DASH-01 typo only"))
        (self.root / "work.md").write_text("w2\n", encoding="utf-8")
        self.assertNotEqual(self.stop().message_class, "reply-rule-correction")

    def test_change_outside_the_project_does_not_count(self) -> None:
        self.turn()
        outside = self.root.parent / "elsewhere.md"
        self.runtime.handle(self.event("pre_tool", tools=(NativeToolEvent("filesystem.write", {"path": str(outside)}),)))
        outside.write_text("x\n", encoding="utf-8")
        self.assertNotEqual(self.stop().message_class, "reply-rule-correction")

    def test_missing_required_file_is_a_breach(self) -> None:
        self.turn()
        self.status.unlink()
        (self.root / "work.md").write_text("w2\n", encoding="utf-8")
        self.assertEqual(self.stop().message_class, "reply-rule-correction")

    def test_bad_rules_are_reported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "r.md"
            path.write_text(self.RULES.replace("docs/status.md", "../outside.md"), encoding="utf-8")
            self.assertTrue(load_rules([path]).problems)
