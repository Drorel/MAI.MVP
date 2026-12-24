"""A damaged project record: MAI goes on in the other projects, and repairs its own (v0.3.1)."""
from __future__ import annotations

import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mai import cli
from mai.assembly import methodology_context
from mai.installation import Installation, find_project, project_id_for, read_project, register_project

PRODUCT = Path(__file__).resolve().parents[1]


class DamagedRecordTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        root = Path(self.temporary.name)
        patch = mock.patch.dict(os.environ, {"MAI_HOME": str(root / "MAI")})
        patch.start()
        self.addCleanup(self.temporary.cleanup)
        self.addCleanup(patch.stop)
        self.good, self.bad = root / "good", root / "פרויקט פגום"
        (self.bad / "sub").mkdir(parents=True)
        self.good.mkdir()
        self.installation = cli.install_app(PRODUCT.parent / "Methodology")
        for project in (self.good, self.bad):
            cli.enable_project(self.installation, ["claude-code"], project, ["Approved"])
        self.bad_id = project_id_for(self.bad)
        self.record = self.installation.project_dir(self.bad_id) / "project.json"

    def damaged(self):
        """Every kind of damage, each on a fresh record."""
        valid = json.loads(self.record.read_text(encoding="utf-8"))
        for value in ("", "{", "[]", "5", "null", "[" * 100000, json.dumps({"project_id": self.bad_id}),
                      json.dumps({**valid, "project_id": "p-other"}), json.dumps({**valid, "project_root": 5}),
                      json.dumps({"project_root": valid["project_root"]}), json.dumps({**valid, "protected_paths": 7}),
                      json.dumps({**valid, "protected_paths": [7]})):
            with self.subTest(value=value[:60]):
                self.record.write_text(value, encoding="utf-8")
                yield value
        with self.subTest(value="not UTF-8"):
            self.record.write_bytes(b"\xff\xfe{")
            yield None

    def stop_push(self, folder: Path) -> dict:
        event = {"session_id": "s", "cwd": str(folder), "hook_event_name": "PreToolUse",
                 "tool_name": "Bash", "tool_input": {"command": "git push origin main"}}
        return cli.run_hook("claude-code", json.dumps(event).encode("utf-8"))

    def test_other_projects_go_on(self) -> None:
        for _ in self.damaged():
            self.assertEqual(find_project(self.installation, str(self.good))[0], project_id_for(self.good))
            self.assertIn(Path(os.path.normcase(str(self.good.resolve()))),
                          [r for r, _ in cli.configured_projects(self.installation.home)])

    def test_the_project_itself_stays_enforced_and_is_repaired(self) -> None:
        for _ in self.damaged():
            broken = self.record.read_bytes()
            answer = json.dumps(self.stop_push(self.bad / "sub"))
            self.assertIn("deny", answer)
            self.assertIn("MAI approve push", answer)
            self.assertNotIn("inactive", answer)
            self.assertEqual(read_project(self.record.parent)["project_id"], self.bad_id)
            copies = [p.read_bytes() for p in self.record.parent.glob("project.damaged-*.json")]
            self.assertIn(broken, copies)
            self.assertEqual(list(self.record.parent.glob(".*.tmp")), [])

    def test_a_missing_record_is_made_again(self) -> None:
        self.record.unlink()
        self.assertIn("deny", json.dumps(self.stop_push(self.bad)))
        self.assertIsNotNone(read_project(self.record.parent))

    def test_an_update_goes_on_and_the_project_gets_the_new_version(self) -> None:
        for _ in self.damaged():
            binding = self.record.with_name("binding.json")
            old = {**json.loads(binding.read_text(encoding="utf-8")), "manifest_id": "old", "manifest_digest_sha256": "0" * 64}
            binding.write_text(json.dumps(old), encoding="utf-8")  # an older version, as before an update
            said = io.StringIO()
            with contextlib.redirect_stderr(said):
                installation = cli.install_app(PRODUCT.parent / "Methodology")
            if read_project(self.record.parent) is None:  # the record does not say whose it is
                self.assertIn(str(self.record.parent), said.getvalue())
            self.assertIsNotNone(methodology_context(installation, project_id_for(self.good)).text)
            found = find_project(installation, str(self.bad))
            self.assertIsNotNone(methodology_context(installation, found[0]).text)

    def test_a_record_that_cannot_be_read_now_is_not_replaced(self) -> None:
        before = self.record.read_bytes()
        real = Path.read_text

        def held(path: Path, *args, **kwargs):
            if path == self.record:
                raise PermissionError(13, "held by another program")
            return real(path, *args, **kwargs)

        with mock.patch.object(Path, "read_text", held):
            self.assertEqual(find_project(self.installation, str(self.bad))[0], self.bad_id)
            said = io.StringIO()
            with contextlib.redirect_stderr(said):
                cli.install_app(PRODUCT.parent / "Methodology")
            self.assertIn("could not be renewed", said.getvalue())
            self.assertIn("another program holds", self.stop_push(self.bad)["systemMessage"])
            self.assertEqual(cli.unknown_projects(self.installation.home), [self.record.parent])
        self.assertEqual(self.record.read_bytes(), before)

    def test_protected_files_stay_protected_while_their_list_is_readable(self) -> None:
        valid = json.loads(self.record.read_text(encoding="utf-8"))
        for value in (valid, {**valid, "project_root": 5}, {**valid, "project_id": None}):
            for mark in ("utf-8", "utf-8-sig"):
                with self.subTest(value=value, mark=mark):
                    self.record.write_text(json.dumps(value), encoding=mark)
                    self.assertEqual(find_project(self.installation, str(self.bad))[1]["protected_paths"], ["Approved"])
                    self.assertNotIn("systemMessage", self.stop_push(self.bad))
                    cli.install_app(PRODUCT.parent / "Methodology")
                    self.assertEqual(read_project(self.record.parent)["protected_paths"], ["Approved"])

    def test_the_user_is_told_once_when_the_list_is_lost(self) -> None:
        self.record.write_text("{", encoding="utf-8")
        self.assertIn("--protect", self.stop_push(self.bad)["systemMessage"])
        self.assertNotIn("systemMessage", self.stop_push(self.bad))
        self.assertNotIn("protected_lost", read_project(self.record.parent))

    def test_the_user_is_told_also_when_an_update_made_the_repair(self) -> None:
        valid = json.loads(self.record.read_text(encoding="utf-8"))
        for value, kept in (({k: v for k, v in valid.items() if k != "protected_paths"}, []),
                            ({**valid, "protected_paths": "Approved"}, []), ({**valid, "protected_paths": ["Approved", 7]}, ["Approved"])):
            with self.subTest(value=value):
                self.record.write_text(json.dumps(value), encoding="utf-8")
                for _ in range(2):  # a second repair does not forget that the user was not told
                    cli.install_app(PRODUCT.parent / "Methodology")
                self.assertEqual(read_project(self.record.parent)["protected_paths"], kept)
                self.assertIn("--protect", self.stop_push(self.bad)["systemMessage"])
                self.assertNotIn("systemMessage", self.stop_push(self.bad))
        self.record.write_text("{", encoding="utf-8")
        register_project(self.installation, self.bad, protected_paths=["Approved"])  # the user gave the list again
        self.assertNotIn("systemMessage", self.stop_push(self.bad))

    def test_a_repair_that_stopped_halfway_is_tried_again(self) -> None:
        from mai import installation as module
        self.record.write_text("{", encoding="utf-8")
        (self.record.parent / "binding.json").write_text("{", encoding="utf-8")
        with mock.patch.object(module, "_write_json", side_effect=PermissionError(13, "held")):
            find_project(self.installation, str(self.bad))
        find_project(self.installation, str(self.bad))
        self.assertIsNotNone(methodology_context(self.installation, self.bad_id).text)
        self.record.write_text("{", encoding="utf-8")
        real, done = module._write_json, []

        def second_fails(path, value):
            if done:
                raise PermissionError(13, "held")
            done.append(path)
            real(path, value)

        with mock.patch.object(module, "_write_json", second_fails):
            find_project(self.installation, str(self.bad))
        self.assertIsNone(read_project(self.record.parent))
        find_project(self.installation, str(self.bad))
        self.assertIsNotNone(read_project(self.record.parent))

    def test_parallel_repairs_end_with_a_good_record(self) -> None:
        from concurrent.futures import ThreadPoolExecutor
        valid = json.loads(self.record.read_text(encoding="utf-8"))
        for _ in range(10):
            self.record.write_text(json.dumps({**valid, "project_id": 7}), encoding="utf-8")
            with ThreadPoolExecutor(6) as pool:
                found = list(pool.map(lambda _: find_project(self.installation, str(self.bad)), range(6)))
            self.assertEqual({f[0] for f in found}, {self.bad_id})
            self.assertEqual(read_project(self.record.parent)["protected_paths"], ["Approved"])

    def test_removal_does_not_say_that_nothing_uses_mai(self) -> None:
        self.assertEqual(cli.unknown_projects(self.installation.home), [])
        valid = json.loads(self.record.read_text(encoding="utf-8"))
        root = Path(valid["project_root"])
        self.record.write_text(json.dumps({**valid, "project_id": 5}), encoding="utf-8")
        self.assertIn(root, [r for r, _ in cli.configured_projects(self.installation.home)])  # it can be removed
        self.record.write_text("{", encoding="utf-8")
        self.assertEqual(cli.unknown_projects(self.installation.home), [self.record.parent])
        self.record.unlink()
        self.assertEqual(cli.unknown_projects(self.installation.home), [self.record.parent])

    def test_a_record_of_another_folder_is_not_believed(self) -> None:
        valid = json.loads(self.record.read_text(encoding="utf-8"))
        for root in (str(self.good), "\x00bad", valid["project_root"] + "x"):
            self.record.write_text(json.dumps({**valid, "project_root": root}), encoding="utf-8")
            self.assertEqual(len(cli.configured_projects(self.installation.home)), 1)
            with contextlib.redirect_stderr(io.StringIO()):
                cli.install_app(PRODUCT.parent / "Methodology")
            self.assertEqual(find_project(self.installation, str(self.good))[0], project_id_for(self.good))
        register_project(self.installation, self.bad)
        self.assertEqual(read_project(self.record.parent)["protected_paths"], ["Approved"])

    def test_a_project_inside_a_damaged_one_is_found_itself(self) -> None:
        inner = self.bad / "inner"
        inner.mkdir()
        cli.enable_project(self.installation, ["claude-code"], inner)
        self.record.write_text("{", encoding="utf-8")
        self.assertEqual(find_project(self.installation, str(inner))[0], project_id_for(inner))
        self.assertEqual(self.record.read_text(encoding="utf-8"), "{")
        self.assertIsNone(find_project(self.installation, self.temporary.name))
        self.assertIsNotNone(Installation.load())


if __name__ == "__main__":
    unittest.main()
