"""The package build refuses a commit whose documents describe another version of MAI."""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools"))

import build_help  # noqa: E402
import build_setup  # noqa: E402
import check_docs  # noqa: E402

HASH = "a" * 64


class TemporaryRepository(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.repo = Path(temporary.name) / "repo"
        self.out = Path(temporary.name) / "out"
        self.repo.mkdir()
        self.git("init", "-q")

    def git(self, *args: str, **kwargs) -> bytes:
        return subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=test", "-c", "user.email=test@example.invalid",
                               "-c", "commit.gpgsign=false", *args], check=True, capture_output=True, **kwargs).stdout

    def commit(self, files: dict[str, str | None]) -> None:
        for name, text in files.items():
            path = self.repo / name
            if text is None:
                path.unlink()
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8", newline="\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "x")

    @staticmethod
    def tree(public: bool = True, requirements: str = "1.2.3", design: str = "1.2.3") -> dict[str, str]:
        """The files that the check reads, in the public or in the development layout."""
        docs, texts = ("docs", "") if public else ("Development", "public/")
        return {"product/mai/__init__.py": '__version__ = "1.2.3"\n',
                "tools/build_setup.py": f'PYTHON_VERSION = "3.9.8"\nPYTHON_SHA256 = "{HASH}"\n',
                f"{texts}README.md": "Version 1.2.3; MAI-Setup-v1.2.3.zip. Python 3.12 was used; last tested there: v0.2.\n",
                f"{texts}THIRD-PARTY-NOTICES.md": f"Python 3.9.8, python-3.9.8-embed-amd64.zip, `{HASH}`\n",
                f"{docs}/MAI-Requirements.md": f"Describes: MAI v{requirements}\n\n# R\n",
                f"{docs}/MAI-Design.md": f"Describes: MAI v{design}\n\n# D\n"}


class DocumentsDescribeTheProduct(TemporaryRepository):
    def refused(self, *words: str) -> None:
        with self.assertRaises(SystemExit) as caught:
            check_docs.require_described(self.repo, "HEAD")
        for word in words:
            self.assertIn(word, str(caught.exception))

    def test_the_public_layout_passes(self) -> None:
        self.commit(self.tree())
        self.assertEqual(check_docs.require_described(self.repo, "HEAD"), "1.2.3")

    def test_the_development_layout_passes_whatever_its_own_readme_names(self) -> None:
        self.commit({**self.tree(public=False), "README.md": "MAI v0.0.1, v1.0.0\n"})
        self.assertEqual(check_docs.require_described(self.repo, "HEAD"), "1.2.3")

    def test_either_document_of_another_version_is_refused(self) -> None:
        self.commit(self.tree(requirements="1.2.2"))
        self.refused("docs/MAI-Requirements.md", "1.2.2", "1.2.3")
        self.commit(self.tree(design="1.2.30"))
        self.refused("docs/MAI-Design.md", "1.2.30")

    def test_a_missing_document_or_line_is_refused(self) -> None:
        self.commit({**self.tree(), "docs/MAI-Design.md": "# D\n\nDescribes: MAI v1.2.3\n"})
        self.refused("docs/MAI-Design.md", "first line")
        self.commit({"docs/MAI-Design.md": None})
        self.refused("MAI-Design.md", "missing")

    def test_an_old_copy_in_the_other_folder_is_refused(self) -> None:
        self.commit({**self.tree(public=False), "docs/MAI-Design.md": "Describes: MAI v1.0.0\n"})
        self.refused("docs/MAI-Design.md", "1.0.0")

    def test_a_readme_of_another_version_is_refused(self) -> None:
        for public, readme in ((True, "README.md"), (False, "public/README.md")):
            for text, word in (("Version 1.2.3; MAI-Setup-v1.2.2.zip\n", "1.2.2"), ("No version.\n", "names no MAI")):
                with self.subTest(readme=readme, text=text):
                    self.commit({**self.tree(public=public), readme: text})
                    self.refused(readme, word)
            self.git("rm", "-q", "-r", ".")

    def test_notices_of_another_python_are_refused(self) -> None:
        for text, word in ((f"Python 3.9.7 {HASH}\n", "3.9.7"), (f"Python 3.9.8 {'b' * 64}\n", "b" * 64),
                           ("Python 3.9.8\n", "names no SHA-256")):
            with self.subTest(text=text):
                self.commit({**self.tree(), "THIRD-PARTY-NOTICES.md": text})
                self.refused("THIRD-PARTY-NOTICES.md", word)
        self.commit({"THIRD-PARTY-NOTICES.md": None})
        self.refused("THIRD-PARTY-NOTICES.md is missing")

    def test_the_commit_counts_and_not_the_working_files(self) -> None:
        self.commit(self.tree(design="1.0.0"))
        (self.repo / "docs" / "MAI-Design.md").write_text("Describes: MAI v1.2.3\n", encoding="utf-8")
        self.refused("1.0.0")

    def test_both_build_tools_stop_before_they_write_anything(self) -> None:
        self.commit(self.tree(design="1.0.0"))
        for tool in (build_setup, build_help):
            with self.subTest(tool=tool.__name__), mock.patch.object(tool, "REPO", self.repo):
                with self.assertRaisesRegex(SystemExit, "1.0.0"):
                    tool.build("HEAD", self.out)
                self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main()
