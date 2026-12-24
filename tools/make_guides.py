"""Make the user guides from their layouts and MAI's one help text (product/mai/help/answers.json).

    python -I tools/make_guides.py

help/layout/Guide-HE.html and Guide-EN.html hold the guides with places for answers ({{q:id}},
{{a:id}}); this writes help/Guide-HE.html and Guide-EN.html. The help panel of the MAI window
shows the same answers, so the two never say different things. A test fails, and the help kit's
build stops, when a guide in the repository differs from what this makes.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "product"))
from mai.help import fill  # noqa: E402

LANGUAGES = ("he", "en")


def made(layouts: dict[str, str], answers: dict) -> dict[str, str]:
    """The guide of each language: its layout filled with the answers."""
    return {language: fill(layouts[language], answers, language) for language in LANGUAGES}


def main() -> None:
    answers = json.loads((REPO / "product" / "mai" / "help" / "answers.json").read_text(encoding="utf-8"))
    layouts = {l: (REPO / "help" / "layout" / f"Guide-{l.upper()}.html").read_text(encoding="utf-8") for l in LANGUAGES}
    for language, text in made(layouts, answers).items():
        (REPO / "help" / f"Guide-{language.upper()}.html").write_text(text, encoding="utf-8", newline="\n")
        print(f"help/Guide-{language.upper()}.html")


if __name__ == "__main__":
    main()
