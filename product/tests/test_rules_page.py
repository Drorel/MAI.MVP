"""The user's list of enforced rules says what MAI really does."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mai import rules_page  # noqa: E402
from mai.core.rules import load_rules  # noqa: E402

TEMPLATE = Path(__file__).resolve().parents[1] / "templates" / "MAI-Project-Rules-Template.md"


class RulesPageTests(unittest.TestCase):
    def test_every_kind_of_rule_is_explained_in_both_languages(self) -> None:
        rules = load_rules([TEMPLATE])
        self.assertEqual(rules.problems, [])
        for language in ("en", "he"):
            shown = {title: effect for _, title, effect in rules_page.described(rules, language)}
            self.assertEqual(len(shown), 9)
            self.assertIn("MAI approve write", shown["Approved documents change only with the owner's approval"])
            self.assertIn("MAI override ACT-002", shown["No deleting files without the owner"])
            self.assertEqual(shown["Ask when the request is unclear"], rules_page.TEXT[language]["guidance"])

    def test_turn_allow_json_and_broken_rules(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            md, js = Path(folder) / "Project-Rules.md", Path(folder) / "rules.json"
            head = "\n\n**Required Application:** x\n\n**Failure Response:** x\n\n**Enforcement:**\n"
            md.write_text("## T-01 — Status{0}- When: turn\n- Action: correct\n- Requires: STATUS.md\n\n"
                          "## T-02 — Push is fine{0}- Action: allow\n- Intents: git.publish\n\n"
                          "## T-03 — Broken <b>{0}- When: reply\n- Action: nonsense\n".format(head), encoding="utf-8")
            js.write_text('{"rules": [{"id": "no-mail", "match": {"commands": ["sendmail"]}, '
                          '"action": "warn", "message": "Mail <script>"}]}', encoding="utf-8")
            rules = load_rules([js, md])
            shown = {rule_id: (title, effect) for rule_id, title, effect in rules_page.described(rules, "he")}
            self.assertEqual(set(shown), {"T-01", "T-02", "no-mail"})
            self.assertIn("חייב לעדכן גם את STATUS.md", shown["T-01"][1])
            text = rules_page.as_text(rules, "ask", ["Approved"])
            self.assertIn("Not active", text)
            self.assertIn("T-03", text)
            self.assertIn("MAI approve write: Approved", text)
            self.assertIn("Push is fine: MAI does not ask", rules_page.as_text(rules, "never", []))
            self.assertNotIn("between conversations", rules_page.as_text(rules, "never", []))

    def test_the_assistant_also_sees_a_warning_where_the_app_supports_it(self) -> None:
        from mai.adapters import ADAPTERS
        from mai.core.contracts import Decision, Outcome, Reason
        from mai.core.events import CoreResponse

        response = CoreResponse(Decision(Outcome.ALLOW, Reason.ALLOWED, "d"), "none", "rule-warning",
                                detail={"warnings": [{"rule": "R-1", "message": "careful"}]})
        claude = ADAPTERS["claude-code"](checkpoint_command="").render("pre_tool", response)
        self.assertIn("careful", claude["hookSpecificOutput"]["additionalContext"])
        self.assertNotIn("permissionDecision", claude["hookSpecificOutput"])
        self.assertEqual(set(ADAPTERS["codex"](checkpoint_command="").render("pre_tool", response)), {"systemMessage"})

    def test_both_languages_have_the_same_entries(self) -> None:
        self.assertEqual(set(rules_page.TEXT["en"]), set(rules_page.TEXT["he"]))
        self.assertEqual(len(rules_page.TEXT["en"]["builtin"]), len(rules_page.TEXT["he"]["builtin"]))


if __name__ == "__main__":
    unittest.main()
