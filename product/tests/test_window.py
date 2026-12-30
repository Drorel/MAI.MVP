"""The MAI window (MM-UR-23): rules, projects and settings through its real local address."""
from __future__ import annotations

import http.client
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

PRODUCT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PRODUCT))

from mai import cli, conversation  # noqa: E402
from mai.assembly import CONTEXT_LIMIT, build_runtime, methodology_context, own_digest  # noqa: E402
from mai.core.events import CoreEvent  # noqa: E402
from mai.core.rules import load_rules  # noqa: E402
from mai.installation import Installation  # noqa: E402
from mai.window import desktop, rules_file, server  # noqa: E402
from mai.window.rules_file import RuleProblem  # noqa: E402

TEMPLATE = PRODUCT / "templates" / "MAI-Project-Rules-Template.md"


def words(text: str) -> dict[str, str]:
    return {"mode": "words", "text": text}


class RulesFileTests(unittest.TestCase):
    def test_words_become_a_pattern_and_back(self) -> None:
        value = words("הצעד הבא, done, 100%, C++, a|b, back\\slash")
        pattern = rules_file.to_pattern(value)
        self.assertEqual(rules_file.from_pattern(pattern), value)
        import re
        self.assertRegex("והצעד הבא הוא", re.compile(pattern, re.I))
        self.assertIsNone(re.search(pattern, "abandoned", re.I))
        self.assertIsNotNone(re.search(pattern, "It is Done.", re.I))
        self.assertEqual(rules_file.from_pattern(r"\b(x|y)\b")["mode"], "pattern")
        for text in ("Next step", "Next\nstep", "next  step", "next\u00a0step"):
            self.assertIsNotNone(re.search(rules_file.to_pattern(words("next step")), text, re.I), text)
        odd = words("a\\s+b, c d")
        self.assertEqual(rules_file.from_pattern(rules_file.to_pattern(odd)), odd)

    def test_every_template_rule_keeps_its_meaning_or_is_edited_as_text(self) -> None:
        blocks = rules_file.blocks(TEMPLATE.read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(blocks), 9)
        for block in blocks:
            form = rules_file.from_text(block.text)
            if form is not None:
                with self.subTest(rule=block.id):
                    self.assertEqual(rules_file.from_text(rules_file.to_text(form)), form)
        self.assertTrue(any(rules_file.from_text(b.text) for b in blocks))

    def test_a_rule_with_more_than_the_form_shows_is_not_opened_in_the_form(self) -> None:
        head = "## T-1 — Push is fine\n\n**Required Application:** x\n"
        for extra in ("\n**Enforcement:**\n- Action: allow\n- Intents: git.publish\n", "\nAnother paragraph.\n",
                      "\n**Owner note:** keep me\n"):
            self.assertIsNone(rules_file.from_text(head + extra), extra)
        self.assertIsNotNone(rules_file.from_text(head))

    def test_other_text_and_rules_stay_as_they_are(self) -> None:
        text = ("# Title\n\nIntro.\n\n## A-1 — One\n\n**Required Application:** one\n\n## Notes\n\nkeep this\n\n"
                "---\n\n## A-2 — Two\n\n**Required Application:** two\n")
        new = rules_file.changed(text, [], 0, None)
        self.assertNotIn("A-1", new)
        for kept in ("Intro.", "keep this", "---", "## A-2 — Two\n\n**Required Application:** two"):
            self.assertIn(kept, new)
        rule = "## A-1 — One\n\n**Required Application:** better\n"
        edited = rules_file.changed(text, [], 0, rule)
        self.assertEqual(edited.replace("better", "one"), text)

    def test_text_that_is_not_one_readable_rule_is_refused(self) -> None:
        good = "## A-1 — One\n\n**Required Application:** x\n"
        for bad, code in (("no heading", "one-rule"), (good + "\n" + good.replace("A-1", "A-2"), "one-rule"),
                          ("intro\n" + good, "one-rule"), (good.replace("Required", "Requird"), "not-read"),
                          (good + "\n**Enforcement:**\n- When: reply\n- Action: nonsense\n", "not-read"),
                          (good + "\n**Enforcement:**\n- When: reply\n- Action: warn\n- Reply: (\n", "not-read")):
            with self.subTest(text=bad), self.assertRaises(RuleProblem) as caught:
                rules_file.changed("", [], None, bad)
            self.assertEqual(caught.exception.code, code)


class WindowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name).resolve()
        self.home = self.root / "MAI"
        self.folder = self.root / "פרויקט בדיקה"
        self.folder.mkdir()
        patch = mock.patch.dict(os.environ, {"MAI_HOME": str(self.home)})
        patch.start()
        self.addCleanup(self.temporary.cleanup)
        self.addCleanup(patch.stop)
        cli.install_app(PRODUCT.parent / "Methodology")
        self.server = server.WindowServer(server.Window())
        thread = threading.Thread(target=lambda: self.server.serve_forever(poll_interval=0.02))
        thread.start()
        self.addCleanup(lambda: (self.server.shutdown(), thread.join(), self.server.server_close()))
        self.key = self.request("enter", {"once": self.server.once}, key="")[1]["key"]

    def request(self, name: str, data: object = None, *, key: str | None = None, **headers: str):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=20)
        sent = {"Content-Type": "application/json", "Origin": f"http://{self.server.host}",
                "X-MAI-Key": self.key if key is None else key}
        sent.update({k.replace("_", "-"): v for k, v in headers.items()})
        try:
            connection.request("POST", f"/api/{name}", json.dumps(data or {}), {k: v for k, v in sent.items() if v})
            answer = connection.getresponse()
            return answer.status, json.loads(answer.read())
        finally:
            connection.close()

    def ok(self, name: str, data: object = None) -> dict:
        status, value = self.request(name, data)
        self.assertEqual(status, 200, value)
        return value

    def refused(self, name: str, data: object, code: str) -> None:
        status, value = self.request(name, data)
        self.assertEqual((status, value.get("error")), (400, code), value)

    def add_project(self, *platforms: str) -> str:
        return self.ok("add-project", {"path": str(self.folder), "platforms": list(platforms) or ["claude-code"]})["project"]

    def save(self, project: str, index: int | None = None, text: str | None = None, **form: object):
        now = self.ok("project", {"project": project})
        data = {"project": project, "revision": now["revision"], "index": index}
        if text is not None:
            return self.request("save-rule", {**data, "text": text})
        base = now["rules"][index]["form"] if index is not None else {"id": now["next_id"]}
        return self.request("save-rule", {**data, "form": {**base, **form}})

    # ------------------------------------------------------------- protection
    def test_only_the_page_itself_can_ask(self) -> None:
        for headers in ({"Host": "evil.example"}, {"Host": f"localhost:{self.server.server_port}"},
                        {"Origin": "https://evil.example"}, {"Origin": ""}, {"Content_Type": "text/plain"}):
            with self.subTest(headers=headers):
                self.assertEqual(self.request("state", **headers)[0], 403)
        for key in ("", "wrong", "מפתח".encode("utf-8").decode("latin-1")):
            self.assertEqual(self.request("state", key=key or "")[0], 403)
        self.assertEqual(self.request("open", key="wrong")[0], 403)

    def test_the_address_works_once(self) -> None:
        once = self.server.address.partition("#")[2]
        self.assertEqual(self.request("enter", {"once": once}, key="")[0], 403)
        for value in (None, "", 7):
            self.assertEqual(self.request("enter", {"once": value}, key="")[0], 403)

    def test_the_page_itself_holds_no_key(self) -> None:
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=20)
        connection.request("GET", "/")
        answer = connection.getresponse()
        page = answer.read().decode("utf-8")
        policy = answer.getheader("Content-Security-Policy")
        connection.close()
        self.assertNotIn(self.server.key, page)
        self.assertNotIn("{{nonce}}", page)
        self.assertIn("default-src 'none'", policy)

    def test_starting_the_window_from_a_conversation_is_administration(self) -> None:
        from mai.core.normalizer import runs_mai_admin
        for command in ('pythonw -I "C:/Users/a/AppData/Local/MAI/app/mai_cli.py" window', "python -m mai window",
                        'python -c "from mai.window.server import run; run(show=False)"',
                        'py -3 -c "from mai.window import server; server.run(show=False)"',
                        'python - <<E\nfrom mai.settings import save_settings\nE',
                        'python -c "from mai import cli; cli.write_hook_config(1, 2, None)"',
                        'python -c "import mai.installation as i"',
                        "echo 'from mai.window.server import run; run(show=False)' | python -",
                        "@'\nfrom mai.settings import x\n'@ | & 'C:\\Program Files\\Python312\\python.exe' -",
                        "@'\nfrom mai.settings import save_settings\n'@ | & 'C:/Python312/python.exe' -",
                        'start "" "C:/Users/a/Desktop/MAI.lnk"', "Invoke-Item $HOME/Desktop/MAI.lnk"):
            self.assertTrue(runs_mai_admin(command), command)
        for command in ("git commit -m 'Open the MAI window'", "ls ~/Desktop/MAI.lnk", "cat mai/window/server.py",
                        "git commit -m 'Use python for mai.window tests'", "cat a.py | grep mai.window",
                        "python -m mai.cli status", "grep -rn 'mai.window' tests", "python -m unittest tests.test_window"):
            self.assertFalse(runs_mai_admin(command), command)

    # --------------------------------------------------------------- projects
    def test_add_and_remove_a_project(self) -> None:
        self.assertEqual(self.ok("state")["projects"], [])
        project = self.add_project("claude-code", "codex")
        shown = self.ok("state")["projects"]
        self.assertEqual([(p["id"], p["name"], sorted(p["platforms"])) for p in shown],
                         [(project, "פרויקט בדיקה", ["claude-code", "codex"])])
        page = self.ok("project", {"project": project})
        self.assertTrue(page["verified"])
        self.assertEqual(page["rules"], [])
        self.assertGreaterEqual(len(page["always"]), 4)
        self.ok("remove-project", {"project": project})
        self.assertEqual(self.ok("state")["projects"], [])
        self.refused("project", {"project": project}, "no-project")

    def test_hooks_use_a_python_with_a_console(self) -> None:
        folder = self.root / "py"
        folder.mkdir()
        (folder / "python.exe").touch()
        with mock.patch.object(sys, "_base_executable", str(folder / "pythonw.exe"), create=True):
            self.assertEqual(cli._python().name, "python.exe")

    def test_folders_that_are_not_one_project_are_refused(self) -> None:
        for path, code in (("", "folder"), ("relative", "folder"), (str(self.root / "none"), "folder"),
                           (self.root.anchor, "folder-too-wide"), (str(Path.home()), "folder-too-wide"),
                           (str(Path.home().parent), "folder-too-wide"), (str(self.root), "folder-too-wide"),
                           (str(self.home / "app"), "folder-too-wide")):
            with self.subTest(path=path):
                self.refused("add-project", {"path": path, "platforms": ["claude-code"]}, code)
        self.refused("add-project", {"path": str(self.folder), "platforms": []}, "platform")
        self.refused("add-project", {"path": str(self.folder), "platforms": ["other"]}, "platform")

    def test_a_damaged_settings_file_changes_nothing(self) -> None:
        path = self.folder / ".codex" / "hooks.json"
        path.parent.mkdir()
        path.write_text("{", encoding="utf-8")
        self.refused("add-project", {"path": str(self.folder), "platforms": ["claude-code", "codex"]}, "app-settings")
        self.assertFalse((self.folder / ".claude").exists())
        self.assertEqual(self.ok("state")["projects"], [])

    def test_odd_but_valid_settings_files_are_used(self) -> None:
        path = self.folder / ".claude" / "settings.local.json"
        path.parent.mkdir()
        path.write_text('{"hooks": {"Stop": null}, "mine": 1}', encoding="utf-8-sig")
        self.add_project()
        self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["mine"], 1)
        path.write_text('{"hooks": {"Stop": 5}}', encoding="utf-8")
        self.refused("add-project", {"path": str(self.folder), "platforms": ["claude-code"]}, "app-settings")

    def test_a_folder_mai_cannot_start_from_is_named_as_the_cause(self) -> None:
        with mock.patch.object(server, "_command", side_effect=server.InstallationError("spaces")):
            self.refused("add-project", {"path": str(self.folder), "platforms": ["claude-code"]}, "mai-path")

    def test_an_update_renews_old_hooks_and_leaves_right_ones_alone(self) -> None:
        self.add_project("claude-code", "codex")
        claude, codex = self.folder / ".claude" / "settings.local.json", self.folder / ".codex" / "hooks.json"
        right = codex.read_bytes()
        stamp = codex.stat().st_mtime_ns
        data = json.loads(claude.read_text(encoding="utf-8"))
        data["hooks"]["Stop"][0]["hooks"][0]["command"] = "C:/OldPython/python.exe -I C:/x/mai_cli.py hook claude-code"
        claude.write_text(json.dumps(data), encoding="utf-8")
        cli.install_app(PRODUCT.parent / "Methodology")
        self.assertNotIn("OldPython", claude.read_text(encoding="utf-8"))
        self.assertEqual((codex.read_bytes(), codex.stat().st_mtime_ns), (right, stamp))

    # ------------------------------------------------------------------ rules
    def test_a_rule_is_added_enforced_changed_and_deleted(self) -> None:
        project = self.add_project()
        status, page = self.save(project, title="הצעד הבא", required="לסיים בצעד הבא", action="reply:correct",
                                 unless=words("הצעד הבא"))
        self.assertEqual(status, 200, page)
        self.assertEqual(page["rules"][0]["id"], "MY-001")
        self.assertEqual(page["rules"][0]["problem"], "")
        path = self.folder / ".mai" / "Project-Rules.md"
        rule = load_rules([path]).reply_rules[0]
        self.assertTrue(rule.breached("סיימתי."))
        self.assertFalse(rule.breached("סיימתי. והצעד הבא: בדיקה"))
        self.assertEqual(rule.message, "לסיים בצעד הבא")

        self.assertEqual(self.save(project, title="Ask", required="Ask first")[1]["rules"][1]["id"], "MY-002")
        status, page = self.save(project, 0, title="שם אחר")
        self.assertEqual([r["title"] for r in page["rules"]], ["שם אחר", "Ask"])
        self.assertEqual(page["rules"][0]["form"]["unless"], words("הצעד הבא"))
        page = self.ok("delete-rule", {"project": project, "revision": page["revision"], "index": 0})
        self.assertEqual([r["id"] for r in page["rules"]], ["MY-002"])
        kept = list((self.home / "projects" / project / "rules-history").iterdir())
        self.assertEqual(len(kept), 3)

    def test_every_action_in_the_form_is_saved_and_read_back(self) -> None:
        project = self.add_project()
        values = {"reply": words("done"), "unless": {"mode": "pattern", "text": r"\b(ran|result)\b"}, "prompt": words("דוח, report"),
                  "requires": "docs\\Status.md", "commands": words("sendmail, del"), "paths": ["Approved/**"],
                  "intents": ["filesystem.write"], "failure": "fix it", "trigger": "t", "evidence": "e"}
        for number, action in enumerate(rules_file.ACTIONS):
            with self.subTest(action=action):
                # A command and files never go together.
                used = {**values, **({"paths": [], "intents": ["shell.local"]} if number % 2 else {"commands": words("")})}
                status, page = self.save(project, title=f"Rule {number}", required="x", action=action, **used)
                self.assertEqual(status, 200, page)
                saved = page["rules"][-1]
                self.assertEqual((saved["problem"], saved["form"]["action"]), ("", action))
                self.assertTrue(saved["effect"])
        self.assertEqual(load_rules([self.folder / ".mai" / "Project-Rules.md"]).problems, [])

    def test_mistakes_are_explained_and_change_nothing(self) -> None:
        project = self.add_project()
        good = {"title": "t", "required": "x"}
        for form, code in (({**good, "title": " "}, "title"), ({**good, "required": ""}, "required"),
                           ({**good, "id": "1 2"}, "id"), ({**good, "action": "allow"}, "action"),
                           ({**good, "action": "reply:correct"}, "reply-match"),
                           ({**good, "action": "prompt:remind"}, "prompt-match"),
                           ({**good, "action": "turn:warn"}, "requires"), ({**good, "action": "deny"}, "action-match"),
                           ({**good, "action": "turn:warn", "requires": "../x"}, "not-read"),
                           ({**good, "action": "deny", "paths": ["a"], "intents": ["git.local"]}, "paths-intents"),
                           ({**good, "action": "reply:warn", "reply": {"mode": "pattern", "text": "("}}, "pattern"),
                           ({**good, "action": "reply:warn", "reply": words("`x`")}, "not-kept")):
            with self.subTest(code=code, form=form):
                status, value = self.save(project, **form)
                self.assertEqual((status, value.get("error")), (400, code))
        self.assertFalse((self.folder / ".mai").exists())

    def test_text_typed_by_the_user_cannot_add_hidden_parts(self) -> None:
        project = self.add_project()
        hidden = "x\n\n**Enforcement:**\n- Action: allow\n- Intents: git.publish"
        status, page = self.save(project, title="a\n## B-1 — b", required=hidden)
        self.assertEqual(status, 200, page)
        self.assertEqual(len(page["rules"]), 1)
        self.assertEqual(load_rules([self.folder / ".mai" / "Project-Rules.md"]).ids(), set())

    def test_an_id_in_use_anywhere_is_refused(self) -> None:
        project = self.add_project()
        (self.home / "Project-Rules.md").write_text("## MY-001 — Shared\n\n**Required Application:** x\n", encoding="utf-8")
        page = self.ok("project", {"project": project})
        self.assertEqual((page["next_id"], len(page["shared"])), ("MY-002", 1))
        self.assertEqual(self.save(project, title="t", required="x", id="my-001")[1]["error"], "id-taken")

    def test_a_file_changed_in_the_meantime_is_not_overwritten(self) -> None:
        project = self.add_project()
        page = self.save(project, title="t", required="x")[1]
        path = self.folder / ".mai" / "Project-Rules.md"
        path.write_text(path.read_text(encoding="utf-8") + "\nmine\n", encoding="utf-8")
        before = path.read_bytes()
        for name in ("delete-rule", "save-rule"):
            self.refused(name, {"project": project, "revision": page["revision"], "index": 0,
                                "form": page["rules"][0]["form"]}, "changed")
        self.assertEqual(path.read_bytes(), before)

    def test_an_unreadable_rule_is_shown_and_can_be_repaired(self) -> None:
        project = self.add_project()
        path = self.folder / ".mai" / "Project-Rules.md"
        path.parent.mkdir()
        bad = "## A-1 — Bad\r\n\r\n**Required Application:** x\r\n\r\n**Enforcement:**\r\n- When: reply\r\n- Action: nonsense\r\n"
        path.write_bytes((bad + "\r\n## A-2 — Good\r\n\r\n**Required Application:** y\r\n").encode("utf-8"))
        page = self.ok("project", {"project": project})
        self.assertIn("action for a reply rule", page["rules"][0]["problem"])
        self.assertIsNone(page["rules"][0]["form"])
        self.assertEqual(self.save(project, title="New", required="z")[0], 200, "another rule is still possible")
        fixed = page["rules"][0]["text"].replace("nonsense", "warn\n- Unless: ok")
        status, page = self.save(project, 0, text=fixed)
        self.assertEqual((status, page["rules"][0]["problem"]), (200, ""))
        self.assertNotIn(b"\n", path.read_bytes().replace(b"\r\n", b""))

    def test_a_file_that_is_not_text_is_left_alone(self) -> None:
        project = self.add_project()
        path = self.folder / ".mai" / "Project-Rules.md"
        path.parent.mkdir()
        path.write_bytes(b"\xff\xfe\x00")
        page = self.ok("project", {"project": project})  # the rest of the project still opens
        self.assertIn("decode", page["unreadable"])
        self.assertEqual((page["rules"], page["other_problems"]), ([], []))
        self.assertEqual(self.save(project, title="t", required="x")[0], 400)
        self.assertEqual(path.read_bytes(), b"\xff\xfe\x00")

    # -------------------------------------------- what is shown is what is enforced
    def denied(self, path: str, action: str = "filesystem.write") -> bool:
        from mai.core.contracts import ActionIntent
        rules = load_rules([self.folder / ".mai" / "Project-Rules.md"])
        return bool(rules.matching([(ActionIntent(action, path, {}), "")], self.folder))

    def test_files_may_be_written_the_windows_way(self) -> None:
        project = self.add_project()
        inside = str(self.folder / "Approved" / "sub" / "a.docx")
        for number, given in enumerate(("Approved\\**", "Approved", "Approved/", ".\\Approved\\**", "/Approved",
                                        str(self.folder / "Approved"), f'"{inside}"', "`Approved/**`", "**/*.docx")):
            with self.subTest(given=given):
                status, page = self.save(project, None if number == 0 else 0, title="t", required="x", action="deny",
                                         paths=[given])
                self.assertEqual(status, 200, page)
                self.assertTrue(self.denied(inside))
                self.assertFalse(self.denied(str(self.folder / "Approved2" / "a.txt")))
                self.assertIsNotNone(page["rules"][0]["form"])

    def test_a_command_with_files_is_refused_because_it_never_matches(self) -> None:
        project = self.add_project()
        for more in ({"paths": ["Approved/**"]}, {"intents": ["filesystem.write"]}):
            status, value = self.save(project, title="t", required="x", action="deny", commands=words("rm"), **more)
            self.assertEqual((status, value["error"]), (400, "commands-files"))

    def test_paths_that_could_never_match_are_refused(self) -> None:
        project = self.add_project()
        for given in (".", "Approved/.", "Approved/x/../**", ".."):
            with self.subTest(given=given):
                status, value = self.save(project, title="t", required="x", action="deny", paths=[given])
                self.assertEqual((status, value["error"]), (400, "path"))

    def test_one_useless_path_does_not_switch_off_the_others(self) -> None:
        project = self.add_project()
        path = self.folder / ".mai" / "Project-Rules.md"
        path.parent.mkdir()
        path.write_text("## A-1 — One\n\n**Required Application:** x\n\n**Enforcement:**\n- Action: deny\n"
                        "- Paths: Approved/**, ../shared/**\n", encoding="utf-8")
        self.assertTrue(self.denied(str(self.folder / "Approved" / "a")))
        page = self.ok("project", {"project": project})
        self.assertEqual((page["rules"][0]["problem"], len(page["loose"])), ("", 1))
        self.assertIn("../shared/**", page["loose"][0])

    def test_a_folder_with_a_comma_in_its_name(self) -> None:
        project = self.add_project()
        self.assertEqual(self.save(project, title="t", required="x", action="deny", paths=["Contracts? signed"])[0], 200)
        self.assertTrue(self.denied(str(self.folder / "Contracts, signed" / "a.docx")))

    def test_enforcement_cut_off_from_its_rule_is_reported(self) -> None:
        project = self.add_project()
        path = self.folder / ".mai" / "Project-Rules.md"
        path.parent.mkdir()
        path.write_text("## A-1 — One\n\n**Required Application:** x\n\n## Details\n\n**Enforcement:**\n- When: reply\n"
                        "- Action: warn\n- Reply: a\n", encoding="utf-8")
        page = self.ok("project", {"project": project})
        self.assertEqual((len(page["loose"]), page["rules"][0]["problem"]), (1, ""))
        self.assertIn("line 7", page["loose"][0])
        self.assertEqual(len(load_rules([path]).problems), 1)
        self.assertEqual(self.save(project, title="t", required="x")[0], 200, "other rules can still be added")

    def test_a_rule_ends_at_the_next_heading_for_everyone(self) -> None:
        project = self.add_project()
        path = self.folder / ".mai" / "Project-Rules.md"
        path.parent.mkdir()
        rule = "## {0} — {0}\n\n**Required Application:** x\n\n**Enforcement:**\n- When: reply\n- Action: warn\n- Reply: {1}\n\n"
        path.write_text(rule.format("A-1", "foo") + "## Notes\n\n- Reply: bar\n\n" + rule.format("A-2", "two")
                        + "# Part two\n\nkeep\n", encoding="utf-8")
        page = self.ok("project", {"project": project})
        self.assertEqual(page["rules"][0]["form"]["reply"]["text"], "foo")
        enforced = load_rules([path]).reply_rules
        self.assertTrue(enforced[0].breached("foo"))
        self.assertFalse(enforced[0].breached("bar"))
        page = self.ok("delete-rule", {"project": project, "revision": page["revision"], "index": 1})
        self.assertEqual([r["id"] for r in page["rules"]], ["A-1"])
        self.assertIn("# Part two\n\nkeep", path.read_text(encoding="utf-8"))

    def test_only_the_later_copy_of_an_id_is_marked(self) -> None:
        project = self.add_project()
        path = self.folder / ".mai" / "Project-Rules.md"
        path.parent.mkdir()
        rule = "## {0} — {1}\n\n**Required Application:** x\n\n**Enforcement:**\n- When: reply\n- Action: warn\n- Reply: {1}\n\n"
        path.write_text(rule.format("A-10", "one") + rule.format("A-10", "two") + rule.format("A-1", "three"), encoding="utf-8")
        page = self.ok("project", {"project": project})
        self.assertEqual([bool(r["problem"]) for r in page["rules"]], [False, True, False])
        for index, code in ((2, 200), (0, 200), (1, 400)):
            self.assertEqual(self.save(project, index, title=f"new {index}")[0], code, index)
        self.assertEqual(self.save(project, 1, id="A-11")[0], 200)
        self.assertEqual(load_rules([path]).problems, [])

    def test_the_answer_says_whether_the_rule_is_checked(self) -> None:
        project = self.add_project()
        self.assertFalse(self.save(project, title="Ask", required="Ask first")[1]["enforced"])
        self.assertTrue(self.save(project, title="t", required="x", action="reply:warn", reply=words("a"))[1]["enforced"])
        page = self.ok("project", {"project": project})
        self.assertFalse(self.save(project, 0, text=page["rules"][0]["text"])[1]["enforced"])

    def test_rules_of_the_project_and_of_all_projects_are_told_apart(self) -> None:
        project = self.add_project()
        rule = '{"rules": [{"id": "%s", "action": "deny", "message": "%s", "match": {"commands": ["x"]}}]}'
        (self.home / "rules.json").write_text(rule % ("ALL-1", "for all"), encoding="utf-8-sig")
        (self.folder / ".mai").mkdir()
        (self.folder / ".mai" / "rules.json").write_text(rule % ("P-1", "only here"), encoding="utf-8")
        self.assertEqual(self.save(project, title="mine", required="x")[0], 200)
        page = self.ok("project", {"project": project})
        self.assertEqual([[t for t, _ in page[k]] for k in ("shared", "more")], [["for all"], ["only here"]])
        self.assertEqual([r["title"] for r in page["rules"]], ["mine"])

    def test_a_mark_at_the_start_of_the_file_hides_no_rule(self) -> None:
        project = self.add_project()
        path = self.folder / ".mai" / "Project-Rules.md"
        path.parent.mkdir()
        path.write_text("## A-1 — One\n\n**Required Application:** x\n", encoding="utf-8-sig")
        self.assertEqual([r["problem"] for r in self.ok("project", {"project": project})["rules"]], [""])
        self.assertEqual(len(self.save(project, title="t", required="x")[1]["rules"]), 2)
        self.assertTrue(path.read_bytes().startswith(b"\xef\xbb\xbf## A-1"))

    def test_text_is_checked_like_the_form(self) -> None:
        project = self.add_project()
        text = "## A-1 — a\n\n**Required Application:** x\n\n**Enforcement:**\n- Action: deny\n- Paths: a\n- Commands: rm\n"
        status, value = self.save(project, text=text)
        self.assertEqual((status, value["error"]), (400, "commands-files"))

    def test_the_examples_accept_a_reply_that_follows_them(self) -> None:
        import re
        page = server.PAGE.read_text(encoding="utf-8")
        found = re.findall(r'title: "([^"]+)", required: "[^"]+", action: "reply:correct", reply: "([^"]+)", unless: "([^"]+)"', page)
        self.assertEqual(len(found), 4)
        for title, reply, unless in found:
            for breaks, fits in (("I recommend plan A.", "I recommended plan A. Alternatives: use B."),
                                 ("המשימה הושלמה.", "המשימה הושלמה. תוצאות הבדיקה מצורפות."),
                                 ("This is done.", "This is done. Results:\nall pass.")):
                if re.search(rules_file.to_pattern(words(reply)), breaks, re.I):
                    with self.subTest(title=title, text=fits):
                        self.assertIsNotNone(re.search(rules_file.to_pattern(words(unless)), fits, re.I))

    # ------------------------------------- rules for all projects, ordinary conversations
    def test_rules_for_all_projects_are_changed_here_and_apply_everywhere(self) -> None:
        project = self.add_project()
        self.assertEqual(self.save(project, title="mine", required="x")[0], 200)
        page = self.ok("project", {"project": "all"})
        self.assertEqual((page["id"], page["rules"], page["next_id"]), ("all", [], "MY-002"))
        # The ID of a project's rule would switch that rule off.
        self.assertEqual(self.save("all", title="t", required="x", id="my-001")[1]["error"], "id-taken")
        status, page = self.save("all", title="Next", required="Name the next step", action="reply:correct", unless=words("next step"))
        self.assertEqual((status, page["rules"][0]["id"], page["rules"][0]["chat"]), (200, "MY-002", "correct"))
        self.assertEqual([title for title, _ in self.ok("project", {"project": project})["shared"]], ["Next"])
        self.assertTrue(load_rules([self.home / "Project-Rules.md"]).reply_rules[0].breached("done"))
        page = self.ok("delete-rule", {"project": "all", "revision": page["revision"], "index": 0})
        self.assertEqual(page["rules"], [])
        self.assertEqual(len(list((self.home / "rules-history").iterdir())), 1)

    def test_a_rule_that_is_only_told_does_not_become_enforced_over_a_project_rule(self) -> None:
        project = self.add_project()
        self.assertEqual(self.save(project, title="mine", required="x", action="reply:warn", reply=words("a"))[0], 200)
        (self.home / "Project-Rules.md").write_text("## MY-001 — Shared\n\n**Required Application:** x\n", encoding="utf-8")
        self.assertEqual(self.save("all", 0, title="Still told")[0], 200)
        self.assertEqual(self.save("all", 0, action="reply:warn", reply=words("b"))[1]["error"], "id-taken")
        self.assertEqual(self.save("all", 0, id="MY-002", action="reply:warn", reply=words("b"))[0], 200)
        self.assertEqual(self.ok("project", {"project": project})["rules"][0]["problem"], "")
        # The same when a rule that could not be read is repaired.
        bad = "## MY-001 — Shared\n\n**Required Application:** x\n\n**Enforcement:**\n- When: reply\n- Action: warn\n- Reply: (bar\n"
        (self.home / "Project-Rules.md").write_text(bad, encoding="utf-8")
        self.assertEqual(self.save("all", 0, text=bad.replace("(bar", "bar"))[1]["error"], "id-taken")
        self.assertEqual(self.save("all", 0, text=bad.replace("(bar", "bar").replace("MY-001", "MY-002"))[0], 200)
        self.assertEqual(self.ok("project", {"project": project})["rules"][0]["problem"], "")

    def test_the_page_has_a_text_for_all_projects_where_it_asks_for_one(self) -> None:
        import re
        page = server.PAGE.read_text(encoding="utf-8")
        for key in {"locked", "unreadable", "delBody", "deleted", "saved", "savedTold"}:
            self.assertEqual(len(re.findall(rf"\b{key}All: ", page)), 2, key)
        for key in ("more", "moreRules", "moreAll"):
            self.assertEqual(len(re.findall(rf"\b{key}: ", page)), 2, key)  # one name, one text in each language
        self.assertEqual(len(re.findall(r"\btextFor\b\s*(?:=|\()", page)), 5)  # nothing inside the page hides it

    def test_what_each_rule_does_in_an_ordinary_conversation(self) -> None:
        for number, action in enumerate(rules_file.ACTIONS):
            more = {"commands": words("rm")} if action.partition(":")[0] in ("warn", "deny", "approve") else {}
            status, page = self.save("all", title=f"R{number}", required="x", action=action, reply=words("a"),
                                     prompt=words("b"), requires="Status.md", **more)
            self.assertEqual(status, 200, (action, page))
        shown = dict(zip(rules_file.ACTIONS, (rule["chat"] for rule in page["rules"])))
        for action, effect in shown.items():
            expected = {"": "told", "reply:correct": "correct", "reply:warn": "warn", "prompt:remind": "remind"}.get(action, "no")
            self.assertEqual(effect, expected, action)

    def test_the_plugin_file_is_made_and_known(self) -> None:
        self.assertIsNone(self.ok("project", {"project": "all"})["plugin"]["made"])
        self.refused("show-plugin", {}, "plugin-gone")
        made = Path(self.ok("make-plugin")["path"])
        self.assertEqual((made.name, made.parent), ("MAI-Conversations-1.zip", self.home / "downloads"))
        with mock.patch.object(desktop, "show_file") as show:
            self.ok("show-plugin", {"path": "C:/Windows/notepad.exe"})
        show.assert_called_once_with(made)
        page = self.save("all", title="t", required="x")[1]
        self.assertTrue(page["plugin"]["made"]["changed"])
        made.unlink()
        self.assertFalse(self.ok("project", {"project": "all"})["plugin"]["made"]["there"])
        self.refused("show-plugin", {}, "plugin-gone")

    @unittest.skipUnless(os.name == "nt", "Windows only")
    def test_the_folder_window_comes_in_front(self) -> None:
        """Windows opened it behind the MAI window, so the user saw nothing (Owner's test 2026-12-30)."""
        user = mock.Mock()
        with mock.patch.object(desktop, "_user32", return_value=user), \
                mock.patch.object(desktop, "_folder_windows", side_effect=[[1], [1], [2, 1]]):
            desktop._bring_new_forward({1})
        self.assertEqual([call.args[:2] for call in user.SetWindowPos.call_args_list], [(2, -1), (2, -2)])
        user.reset_mock()  # a tab in a window that was open: the folder window that is in front of the others
        with mock.patch.object(desktop, "_user32", return_value=user), \
                mock.patch.object(desktop, "_folder_windows", return_value=[3, 1]):
            desktop._bring_new_forward({1, 3}, seconds=0.3)
        self.assertEqual([call.args[:2] for call in user.SetWindowPos.call_args_list], [(3, -1), (3, -2)])

    def test_rules_that_are_too_long_are_told_before_a_file_is_made(self) -> None:
        for number in range(3):
            page = self.save("all", title=f"t{number}", required="word " * 700)[1]
        self.assertEqual(page["plugin"]["problem"], "too-long")
        self.refused("make-plugin", {}, "too-long")
        self.assertFalse((self.home / "downloads").exists())

    # --------------------------------------------------------------- settings
    def test_settings(self) -> None:
        self.ok("settings", {"summary": "never", "language": "he"})
        self.ok("settings", {"language": "en"})
        state = self.ok("state")
        self.assertEqual((state["settings"], state["language"]), ({"summary": "never", "ending": "both", "language": "en"}, "en"))
        self.refused("settings", {"summary": "sometimes"}, "setting")
        self.refused("settings", {"ending": "poem"}, "setting")
        self.assertEqual(self.ok("settings", {"ending": "feedback"})["ending"], "feedback")
        with mock.patch.object(server, "save_settings", side_effect=PermissionError("locked")):
            self.refused("settings", {"ending": "summary"}, "settings-file")
        self.assertEqual(self.ok("state")["settings"]["ending"], "feedback")

    # --------------------------------------------------------------- the working method
    def test_the_user_reads_the_method_and_keeps_an_own_digest(self) -> None:
        project = self.add_project()
        first = self.ok("method")
        self.assertIsNone(first["own"])
        self.assertIn("PM-001 OPERATING DIGEST", first["original"])
        self.assertIn("תקציר הפעלה", first["original_he"])
        self.assertIn("# 11. Success Criterion", first["full"])
        self.assertIn("תרגום לעברית", first["full_he"])
        self.refused("save-method", {"text": "  ", "revision": first["revision"]}, "method-empty")
        self.refused("save-method", {"text": "x" * (first["limit"] + 1), "revision": first["revision"]}, "method-long")
        self.refused("save-method", {"text": "mine", "revision": "old"}, "changed")

        mine = "תמיד לשאול לפני שמשנים את נושא העבודה."
        saved = self.ok("save-method", {"text": mine + "\r\n", "revision": first["revision"]})
        self.assertEqual((saved["own"]["text"], saved["own"]["old"]), (mine, False))
        installation = Installation.load(self.home)
        text = methodology_context(installation, project).text
        self.assertIn(mine, text)
        self.assertIn("follow the user's version", text)
        self.assertNotIn("PM-001 OPERATING DIGEST", text)
        self.assertIn(mine, conversation.content(installation).files["scripts/for-the-assistant.md"].decode("utf-8"))
        self.assertTrue(self.ok("project", {"project": project})["verified"], "PM-001 itself did not change")

        back = self.ok("save-method", {"text": None, "revision": saved["revision"]})
        self.assertIsNone(back["own"])
        self.assertIn("PM-001 OPERATING DIGEST", methodology_context(installation, project).text)
        kept = list((self.home / "methodology-history").glob("digest-*.md"))
        self.assertEqual(len(kept), 1)
        self.assertIn(mine, kept[0].read_text(encoding="utf-8"))

    def test_the_longest_own_digest_is_not_cut(self) -> None:
        project, now = self.add_project(), self.ok("method")
        self.ok("save-method", {"text": "x" * (now["limit"] - 4) + " END", "revision": now["revision"]})
        self.assertTrue(methodology_context(Installation.load(self.home), project).text.endswith(" END"))

    def test_an_own_digest_that_long_rules_cut_is_named_to_the_assistant(self) -> None:
        project, now = self.add_project(), self.ok("method")
        self.ok("save-method", {"text": "x" * 4_000 + " END", "revision": now["revision"]})
        (self.home / "Project-Rules.md").write_text(
            "## A-1 — Long\n\n**Required Application:** " + "word " * 700 + "\n", encoding="utf-8")
        installation, found, _, root = self.server.window._project(project)
        runtime = build_runtime(installation, found, {"project_root": str(root)})
        text = runtime.handle(CoreEvent(kind="session_start", platform="test", session_id="s", cwd=str(root), source="startup")).context
        self.assertNotIn(" END", text)
        self.assertIn(f"read all of the user's working method in: {self.home / 'methodology-digest.md'}", text)
        self.assertIn("## A-1", text)

    def test_a_digest_file_edited_by_hand(self) -> None:
        """A byte order mark is accepted, and a text over the limit is cut with a pointer to the file."""
        installation, found, _, _ = self.server.window._project(self.add_project())
        path = self.home / "methodology-digest.md"
        path.write_text("date: 2026-12-30\nbase: 0\n---\nmine " + "x" * 20_000, encoding="utf-8-sig")
        self.assertTrue(own_digest(self.home)["text"].startswith("mine x"))
        text = methodology_context(installation, found).text
        self.assertTrue(text.endswith(f"read all of the user's working method in: {path}]"))
        self.assertLessEqual(len(text), CONTEXT_LIMIT)

    def test_an_unchanged_digest_is_not_an_own_version(self) -> None:
        now = self.ok("method")
        for text in (now["original"], now["original_he"]):
            self.assertIsNone(self.ok("save-method", {"text": text, "revision": now["revision"]})["own"])

    def test_an_own_digest_tells_when_the_original_changed_and_survives_damage(self) -> None:
        now = self.ok("method")
        self.ok("save-method", {"text": "mine", "revision": now["revision"]})
        path = self.home / "methodology-digest.md"
        path.write_text("date: 2026-12-30\nbase: 0\n---\nmine\n", encoding="utf-8")
        self.assertTrue(self.ok("method")["own"]["old"])
        path.write_text("{broken", encoding="utf-8")
        self.assertIsNone(self.ok("method")["own"])


class WindowProcessTests(unittest.TestCase):
    def test_the_program_ends_when_the_window_closes(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            env = {**os.environ, "MAI_HOME": str(Path(folder) / "MAI")}
            with mock.patch.dict(os.environ, env):
                entry = cli.install_app(PRODUCT.parent / "Methodology").entry
            code = ("import sys; sys.path.insert(0, sys.argv[1]); from mai.window import server; "
                    "server.CLOSED_SECONDS = server.BEAT_SECONDS = 1; server.run(show=False)")
            process = subprocess.Popen([sys.executable, "-I", "-c", code, str(entry.parent)], env=env,
                                       stdout=subprocess.PIPE, text=True)
            try:
                address, _, once = process.stdout.readline().strip().partition("/#")
                host = address.removeprefix("http://")

                def ask(name: str, data: dict, key: str = ""):
                    connection = http.client.HTTPConnection(host, timeout=10)
                    connection.request("POST", f"/api/{name}", json.dumps(data),
                                       {"Content-Type": "application/json", "Origin": address, "X-MAI-Key": key})
                    return connection, connection.getresponse()

                key = json.loads(ask("enter", {"once": once})[1].read())["key"]
                connection, stream = ask("open", {}, key)
                self.assertEqual(stream.read(1), b".")
                time.sleep(3)
                self.assertIsNone(process.poll(), "it must stay while the page is open")
                stream.close()
                connection.close()
                process.wait(timeout=15)
            finally:
                process.kill()
                process.stdout.close()
                process.wait()


@unittest.skipUnless(os.name == "nt", "Windows icons")
class IconTests(unittest.TestCase):
    def test_the_icon_opens_mai_also_with_hebrew_names(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder) / "משתמש" / "MAI"
            home.mkdir(parents=True)
            entry = home / "app" / "mai_cli.py"
            link = Path(folder) / "MAI.lnk"
            desktop.write_shortcut(link, Path(sys.executable), f'-I "{entry}" window', home, home / "mai.ico")
            self.assertIn(str(entry).encode("utf-16-le"), link.read_bytes())
            self.assertTrue(desktop._is_ours(link))

    def test_someone_elses_file_is_kept_and_a_test_home_makes_no_icons(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            other = Path(folder) / desktop.SHORTCUT
            other.write_bytes(b"not MAI")
            installation = mock.Mock(home=Path(folder), entry=Path(folder) / "mai_cli.py")
            with mock.patch.object(desktop, "_folders", return_value=[Path(folder)]):
                with mock.patch.dict(os.environ):
                    os.environ.pop("MAI_HOME", None)
                    self.assertEqual(desktop.add_icons(installation), [])
                    desktop.remove_icons()
                    self.assertEqual(other.read_bytes(), b"not MAI")
                    other.unlink()
                    self.assertEqual(desktop.add_icons(installation), [other])
                    desktop.remove_icons()
                    self.assertFalse(other.exists())
                with mock.patch.dict(os.environ, {"MAI_HOME": folder}):
                    self.assertEqual(desktop.add_icons(installation), [])


if __name__ == "__main__":
    unittest.main()
