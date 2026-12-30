"""The language of a user's message, for the texts that MAI shows the user (MM-UR-07)."""
from __future__ import annotations

import re

_HEBREW_RE = re.compile(r"[\u0590-\u05FF]+")
_LATIN_RE = re.compile(r"[A-Za-z]+")
_MAI_LINE_RE = re.compile(r"(?im)^[ \t]*MAI[ \t]+\S+.*$")


def detect_language(text: str) -> str | None:
    """'he' or 'en' by words, ignoring MAI command lines; None if no words.

    Hebrew writers mix in English names (files, tools), so a message is Hebrew
    when at least a third of its words are Hebrew.
    """
    text = _MAI_LINE_RE.sub("", text)
    hebrew, latin = len(_HEBREW_RE.findall(text)), len(_LATIN_RE.findall(text))
    if not hebrew and not latin:
        return None
    return "he" if hebrew * 3 >= hebrew + latin else "en"
