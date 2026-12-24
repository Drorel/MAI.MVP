"""MAI's help text: one source for the help panel of the MAI window and for the user guides.

`answers.json` holds every step and question in Hebrew and English. The window puts it into its
page as data; tools/make_guides.py fills the guides' layouts with the same answers.
"""
from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Any

ANSWERS = Path(__file__).with_name("answers.json")
LANGUAGES = ("he", "en")
PLACE_RE = re.compile(r"\{\{(q|a):([a-z0-9.\-]+)\}\}")
_MARK_RE = re.compile(r"`([^`\n]+)`|\*\*([^*\n]+)\*\*")
# Words of an action: help text explains; it never tells the window to do something itself.
_ACTION_RE = re.compile(r"(?i)<\s*(?:script|form|button|input|a\b|iframe)|javascript:|on\w+\s*=|/api/")


def load(path: Path = ANSWERS) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def inline_html(text: str) -> str:
    """The help markup as HTML: `code`, **bold** and new lines; everything else is escaped."""
    out, last = [], 0
    for found in _MARK_RE.finditer(text):
        out.append(html.escape(text[last:found.start()], quote=False))
        if found.group(1) is not None:
            out.append(f"<code>{html.escape(found.group(1), quote=False)}</code>")
        else:
            out.append(f"<b>{html.escape(found.group(2), quote=False)}</b>")
        last = found.end()
    out.append(html.escape(text[last:], quote=False))
    return "".join(out).replace("\n", "<br>")


def fill(layout: str, data: dict[str, Any], language: str) -> str:
    """A guide from its layout: {{q:id}} is the question, {{a:id}} the answer, in that language."""
    def one(found: re.Match) -> str:
        part, key = found.group(1), found.group(2)
        try:
            return inline_html(data["answers"][key][language][part])
        except KeyError:
            raise KeyError(f"{key}: no {part} in {language}") from None
    return PLACE_RE.sub(one, layout)


def used(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Every item that a screen or the general list names."""
    items = [item for screen in data["screens"].values() for group in ("steps", "questions")
             for item in screen.get(group, [])]
    return items + list(data["general"])


def problems(data: dict[str, Any], page: str, layouts: dict[str, str] | None = None) -> list[str]:
    """What is wrong with the help text, against the window page and the guides' layouts."""
    found: list[str] = []
    names = set(re.findall(r'data-help="([a-z0-9\-]+)"', page)) | set(re.findall(r'"data-help": "([a-z0-9\-]+)"', page)) | set(re.findall(r'helpName\(.*?, "([a-z0-9\-]+)"\)', page))
    marks = set(re.findall(r'\bmark\("([a-z0-9\-]+)"', page))
    answers = data["answers"]
    for key, entry in answers.items():
        for language in LANGUAGES:
            text = entry.get(language)
            if not isinstance(text, dict) or not str(text.get("a", "")).strip():
                found.append(f"{key}: no answer in {language}")
                continue
            for part in ("q", "a"):
                if _ACTION_RE.search(str(text.get(part, ""))):
                    found.append(f"{key}: {language} {part} holds markup of an action")
                if "{{" in str(text.get(part, "")):
                    found.append(f"{key}: {language} {part} holds {{{{, which the page and the guides use for their places")
        if bool(entry.get("he", {}).get("q")) != bool(entry.get("en", {}).get("q")):
            found.append(f"{key}: a question in one language only")
    for item in used(data):
        key = item.get("id")
        if key not in answers:
            found.append(f"{key}: used but not written")
        elif item in data["general"] or any(item in s.get("questions", []) for s in data["screens"].values()):
            if not answers[key]["he"].get("q"):
                found.append(f"{key}: listed as a question but has none")
        if item.get("show") and item["show"] not in names:
            found.append(f"{key}: shows {item['show']}, which the page does not name")
        for condition in ("when", "unless"):
            if item.get(condition) and item[condition] not in marks:
                found.append(f"{key}: {condition} {item[condition]}, which the page never marks")
    for name, layout in (layouts or {}).items():
        for part, key in PLACE_RE.findall(layout):
            if key not in answers or (part == "q" and not answers[key]["he"].get("q")):
                found.append(f"{name}: {{{{{part}:{key}}}}} names no such text")
    return found
