"""The help panel of the MAI window and the guides: one help text (window help design, D-OWN-69)."""
from __future__ import annotations

import http.client
import json
import os
import re
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

PRODUCT = Path(__file__).resolve().parents[1]
REPO = PRODUCT.parent
sys.path.insert(0, str(PRODUCT))

from mai import cli, help as mai_help  # noqa: E402
from mai.window import server  # noqa: E402

PAGE = PRODUCT / "mai" / "window" / "page.html"
LAYOUTS = {language: REPO / "help" / "layout" / f"Guide-{language.upper()}.html" for language in ("he", "en")}
GUIDES = {language: REPO / "help" / f"Guide-{language.upper()}.html" for language in ("he", "en")}


def panel_code() -> str:
    page = PAGE.read_text(encoding="utf-8")
    start, end = page.index("// ---- help panel"), page.index("// ---- end of help panel")
    return page[start:end]


class HelpTextTests(unittest.TestCase):
    def setUp(self) -> None:
        self.data = mai_help.load()

    def test_the_help_text_is_whole_and_matches_the_page(self) -> None:
        layouts = {name: path.read_text(encoding="utf-8") for name, path in LAYOUTS.items()}
        self.assertEqual(mai_help.problems(self.data, PAGE.read_text(encoding="utf-8"), layouts), [])

    def test_every_screen_of_the_window_has_help(self) -> None:
        self.assertEqual(set(self.data["screens"]), {"add", "everywhere", "method", "project", "rule", "settings"})
        for name, screen in self.data["screens"].items():
            self.assertTrue(screen["steps"] and screen["questions"], name)

    def test_the_check_finds_what_is_wrong(self) -> None:
        bad = json.loads(json.dumps(self.data))
        bad["answers"]["q.approve"]["en"]["a"] = ""
        bad["answers"]["g.more"]["he"]["a"] += " <button onclick=x>"
        bad["answers"]["g.net"]["en"]["q"] += " {{nonce}}"
        bad["screens"]["project"]["steps"].append({"id": "nothing", "show": "no-such-control", "when": "no-such-mark"})
        found = "\n".join(mai_help.problems(bad, PAGE.read_text(encoding="utf-8"), {"x": "{{q:proj.rules}}"}))
        for part in ("q.approve: no answer in en", "g.more: he a holds markup", "nothing: used but not written",
                     "no-such-control", "no-such-mark", "{{q:proj.rules}}", "g.net: en q holds {{"):
            self.assertIn(part, found)

    def test_markup_is_escaped(self) -> None:
        self.assertEqual(mai_help.inline_html("a <b> `x<y` **c**\nd"),
                         "a &lt;b&gt; <code>x&lt;y</code> <b>c</b><br>d")


class GuideTests(unittest.TestCase):
    def test_the_guides_are_what_the_answers_make(self) -> None:
        """The drift test: a guide in the repository is exactly its layout filled with the answers."""
        data = mai_help.load()
        for language in ("he", "en"):
            with self.subTest(language=language):
                made = mai_help.fill(LAYOUTS[language].read_text(encoding="utf-8"), data, language)
                self.assertEqual(GUIDES[language].read_text(encoding="utf-8"), made,
                                 "run: python -I tools/make_guides.py")

    def test_the_guides_use_the_answers(self) -> None:
        for language, path in LAYOUTS.items():
            self.assertGreaterEqual(len(mai_help.PLACE_RE.findall(path.read_text(encoding="utf-8"))), 8, language)


class PanelTests(unittest.TestCase):
    def test_the_panel_only_explains(self) -> None:
        code = panel_code()
        for word in ("call(", "fetch", "XMLHttpRequest", "sendBeacon", ".submit", "localStorage", "innerHTML",
                     "insertAdjacentHTML", ".click()", ".focus(", "value =", "checked ="):
            self.assertNotIn(word, code, word)

    def test_the_page_names_and_marks_what_the_help_uses(self) -> None:
        page = PAGE.read_text(encoding="utf-8")
        self.assertIn('id="help-data"', page)
        self.assertIn("{{help}}", page)


class ServedHelpTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        patch = mock.patch.dict(os.environ, {"MAI_HOME": str(Path(temporary.name) / "MAI")})
        patch.start()
        self.addCleanup(patch.stop)
        cli.install_app(REPO / "Methodology")
        self.server = server.WindowServer(server.Window())
        thread = threading.Thread(target=lambda: self.server.serve_forever(poll_interval=0.02))
        thread.start()
        self.addCleanup(lambda: (self.server.shutdown(), thread.join(), self.server.server_close()))

    def test_the_page_carries_the_answers_as_data(self) -> None:
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=20)
        connection.request("GET", "/")
        page = connection.getresponse().read().decode("utf-8")
        connection.close()
        self.assertNotIn("{{help}}", page)
        found = re.search(r'<script type="application/json" id="help-data">(.*?)</script>', page, re.S)
        self.assertIsNotNone(found)
        self.assertEqual(json.loads(found.group(1)), mai_help.load())
        self.assertNotIn("</", found.group(1))


if __name__ == "__main__":
    unittest.main()
