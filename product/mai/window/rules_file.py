"""A project's rules file as the window shows and changes it.

The form's fields become PM-001-format text (D-OWN-06) and back. Nothing is written
unless the loader that enforcement uses reads the result exactly as intended.
"""
from __future__ import annotations

import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..core.rules import (FIELD_RE, HEADING_RE, ITEM_RE, RULE_ID_RE, RuleSet, clean_path, load_rules,
                          rule_spans)

HEADER = ("# Project rules\n\nRules for working with the AI assistant, in the PM-001 format.\n"
          "A rule with an **Enforcement** block is checked by MAI; a rule without one is guidance only.\n")
TEXT_FIELDS = (("trigger", "Trigger"), ("required", "Required Application"),
               ("evidence", "Evidence / Gate"), ("failure", "Failure Response"))
# What the form can set, and the fields each one uses.
ACTIONS = {
    "": (), "reply:correct": ("reply", "unless"), "reply:warn": ("reply", "unless"),
    "turn:correct": ("requires",), "turn:warn": ("requires",), "prompt:remind": ("prompt",),
    **{name: ("intents", "paths", "commands") for name in (
        "deny", "warn", "approve:write", "approve:publish", "approve:push", "approve:config")},
}
PATTERNS = ("reply", "unless", "prompt", "commands")
EMPTY_PATTERN = {"mode": "words", "text": ""}


class RuleProblem(ValueError):
    """``code`` is explained to the user by the page; ``detail`` is MAI's own message."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(detail or code)
        self.code, self.detail = code, detail


# ----------------------------------------------------------- words <-> pattern
def _word(word: str) -> str:
    """Latin words match whole; Hebrew may carry a prefix (והושלם), so it matches anywhere.
    The words of a phrase may be separated by any space or line break."""
    def edge(char: str) -> str:
        return r"\b" if char.isascii() and char.isalnum() else ""
    return edge(word[0]) + r"\s+".join(map(re.escape, word.split())) + edge(word[-1])


def to_pattern(value: dict[str, str], *, command: bool = False) -> str:
    text = value.get("text", "").strip()
    if value.get("mode") == "pattern":
        return text
    words = [" ".join(w.split()) for w in text.split(",") if w.strip()]
    if not words:
        return ""
    return ("(?i)" if command else "") + "|".join(_word(w) for w in words)


def from_pattern(pattern: str, *, command: bool = False) -> dict[str, str]:
    body = pattern.removeprefix("(?i)") if command else pattern
    words = [re.sub(r"\\s\+|\\(.)", lambda m: m.group(1) or " ", part.removeprefix(r"\b").removesuffix(r"\b"))
             for part in re.split(r"(?<!\\)\|", body)]
    shown = {"mode": "words", "text": ", ".join(words)}
    return shown if to_pattern(shown, command=command) == pattern else {"mode": "pattern", "text": pattern}


# -------------------------------------------------------------- form <-> text
def _line(value: Any) -> str:
    return " ".join(str(value or "").split())


def clean(form: dict[str, Any]) -> dict[str, Any]:
    """The form's fields in their stored shape; fields its action does not use are dropped."""
    action = str(form.get("action") or "")
    if action not in ACTIONS:
        raise RuleProblem("action")
    used = ACTIONS[action]
    result: dict[str, Any] = {"id": _line(form.get("id")), "title": _line(form.get("title")), "action": action}
    for key, _ in TEXT_FIELDS:
        result[key] = _line(form.get(key))
    for key in PATTERNS:
        raw = form.get(key) if key in used else None
        raw = raw if isinstance(raw, dict) else {}
        mode = "pattern" if raw.get("mode") == "pattern" else "words"
        pattern = to_pattern({"mode": mode, "text": str(raw.get("text") or "")}, command=key == "commands")
        result[key] = from_pattern(pattern, command=key == "commands") if pattern else dict(EMPTY_PATTERN)
    for key in ("intents", "paths"):
        values = form.get(key) if key in used else None
        result[key] = [_line(v) for v in values if _line(v)] if isinstance(values, list) else []
    result["paths"] = [clean_path(v) for v in result["paths"] if clean_path(v)]
    result["requires"] = clean_path(_line(form.get("requires"))) if "requires" in used else ""
    return result


def check(form: dict[str, Any]) -> None:
    """The mistakes a user can make in the form, each with its own explanation."""
    if not RULE_ID_RE.match(form["id"]):
        raise RuleProblem("id")
    if not form["title"]:
        raise RuleProblem("title")
    if not form["required"]:
        raise RuleProblem("required")
    for key in PATTERNS:
        try:
            re.compile(to_pattern(form[key], command=key == "commands"))
        except re.error as exc:
            raise RuleProblem("pattern", str(exc)) from exc
    kind = form["action"].partition(":")[0]
    if kind == "reply" and not (form["reply"]["text"] or form["unless"]["text"]):
        raise RuleProblem("reply-match")
    if kind == "prompt" and not form["prompt"]["text"]:
        raise RuleProblem("prompt-match")
    if kind == "turn" and not form["requires"]:
        raise RuleProblem("requires")
    if form["action"] and kind in {"deny", "warn", "approve"}:
        if not (form["intents"] or form["paths"] or form["commands"]["text"]):
            raise RuleProblem("action-match")
        if any({".", ".."} & set(p.split("/")) for p in form["paths"]):
            raise RuleProblem("path")
        if form["paths"] and any(not i.startswith("filesystem.") for i in form["intents"]):
            raise RuleProblem("paths-intents")
        if form["commands"]["text"] and (form["paths"] or any(i.startswith("filesystem.") for i in form["intents"])):
            raise RuleProblem("commands-files")  # the file tools run no command: it could never match


def to_text(form: dict[str, Any]) -> str:
    lines = [f"## {form['id']} — {form['title']}"]
    for key, name in TEXT_FIELDS:
        if form[key]:
            lines += ["", f"**{name}:** {form[key]}"]
    action = form["action"]
    if action:
        lines += ["", "**Enforcement:**"]
        kind, _, what = action.partition(":")
        if kind in {"reply", "turn", "prompt"}:
            lines += [f"- When: {kind}", f"- Action: {what}"]
        else:
            lines.append(f"- Action: {action}")
        for key in ACTIONS[action]:
            if key in PATTERNS:
                value = to_pattern(form[key], command=key == "commands")
            else:
                value = form[key] if isinstance(form[key], str) else ", ".join(form[key])
            if value:
                lines.append(f"- {key.capitalize()}: {value}")
    return "\n".join(lines) + "\n"


def _comparable(text: str) -> list[str]:
    """Text without what carries no meaning: empty lines and empty fields."""
    lines = [line.rstrip() for line in text.splitlines()]
    heading = HEADING_RE.match(lines[0]) if lines else None
    if heading:
        lines[0] = f"## {heading.group(1)} — {heading.group(2)}"
    return [line for line in lines if line and (
        line == "**Enforcement:**" or not re.fullmatch(r"\*\*[A-Za-z /]+:\*\*", line))]


def from_text(text: str) -> dict[str, Any] | None:
    """The form for a rule, or None when the form could not show everything in it."""
    heading = HEADING_RE.match(text)
    if heading is None:
        return None
    fields = {m.group(1).strip().lower(): m for m in FIELD_RE.finditer(text)}
    form: dict[str, Any] = {"id": heading.group(1), "title": heading.group(2), "action": ""}
    for key, name in TEXT_FIELDS:
        found = fields.get(name.lower())
        form[key] = found.group(2) if found else ""
    if "enforcement" in fields:
        items = {k.lower(): v for k, v in ITEM_RE.findall(text[fields["enforcement"].end():])}
        when = items.get("when", "action").lower()
        action = items.get("action", "").lower()
        form["action"] = action if when == "action" else f"{when}:{action}"
        for key in PATTERNS:
            if key in items:
                form[key] = from_pattern(items[key].strip("`"), command=key == "commands")  # as the loader does
        for key in ("intents", "paths"):
            form[key] = [v.strip() for v in items.get(key, "").split(",") if v.strip()]
        form["requires"] = items.get("requires", "").strip("`")
    try:
        form = clean(form)
    except RuleProblem:
        return None
    return form if _comparable(to_text(form)) == _comparable(text) else None


# ------------------------------------------------------------------- the file
@dataclass(frozen=True)
class Block:
    id: str
    title: str
    start: int
    end: int
    text: str
    enforced: bool


def blocks(text: str) -> list[Block]:
    """The rules in the file, also those MAI cannot read; other headings are only text."""
    found = []
    for heading, end in rule_spans(text):
        body = text[heading.start():end]
        names = {m.group(1).strip().lower() for m in FIELD_RE.finditer(body)}
        if names & {"required application", "enforcement"} or re.search(r"-\d", heading.group(1)):
            found.append(Block(heading.group(1), heading.group(2), heading.start(), end, body.strip() + "\n",
                               "enforcement" in names))
    return found


def _load_text(text: str, others: list[Path]) -> tuple[RuleSet, dict[int, str]]:
    """What enforcement would load with this text as the project's file, and what became of each rule in it."""
    with tempfile.TemporaryDirectory(prefix="mai-rules-") as folder:
        candidate = Path(folder) / "Project-Rules.md"
        candidate.write_bytes(text.encode("utf-8"))
        loaded = load_rules([*others, candidate])
        return loaded, {start: problem for (path, start), problem in loaded.outcomes.items() if path == str(candidate)}


def _texts(loaded: RuleSet) -> dict[str, list[tuple[str, bool]]]:
    result: dict[str, list[tuple[str, bool]]] = {}
    for rule_id, text, enforced in loaded.texts:
        result.setdefault(rule_id.lower(), []).append((text, enforced))
    return result


def changed(text: str, others: list[Path], index: int | None, rule: str | None,
            reserved: frozenset[str] = frozenset()) -> str:
    """The file with one rule added (index None), replaced, or deleted (rule None), checked as a whole.
    ``reserved``: IDs, in small letters, that rules elsewhere already use."""
    present = blocks(text)
    if index is not None and not 0 <= index < len(present):
        raise RuleProblem("changed")
    old = present[index] if index is not None else None
    if rule is not None:
        rule = rule.strip() + "\n"
        parsed = blocks(rule)
        if len(parsed) != 1 or parsed[0].text != rule:
            raise RuleProblem("one-rule")
        taken = {b.id.lower() for i, b in enumerate(present) if i != index}
        taken |= load_rules(others).ids() | {i for i in _texts(load_rules(others))} | reserved
        if parsed[0].id.lower() in taken and (old is None or parsed[0].id.lower() != old.id.lower()):
            raise RuleProblem("id-taken", parsed[0].id)
    if old is None:
        new = (text.rstrip() or HEADER.rstrip()) + "\n\n" + (rule or "")
    else:
        rest = text[old.end:]
        new = text[:old.start] + (rule + ("\n" if rest else "") if rule else "") + rest
        new = new.rstrip() + "\n"

    before, was = _load_text(text, others)
    after, now = _load_text(new, others)
    if rule is not None:
        start = old.start if old else len(new) - len(rule)
        problem = now.get(start, "not read")
        if problem:
            raise RuleProblem("id-taken" if problem.startswith("duplicate") else "not-read", problem)
        if not any(b.start == start and b.text == rule for b in blocks(new)):
            raise RuleProblem("not-read", parsed[0].id)
        if parsed[0].id.lower() in (after.ids() - before.ids()) & reserved:
            raise RuleProblem("id-taken", parsed[0].id)  # the ID was harmless while the rule was told or not read
    touched = {b.lower() for b in ([old.id] if old else []) + ([parsed[0].id] if rule else [])}
    untouched = ({k: v for k, v in _texts(s).items() if k not in touched} for s in (before, after))
    if next(untouched) != next(untouched) or sum(map(bool, now.values())) > sum(map(bool, was.values())):
        raise RuleProblem("others", "; ".join(filter(None, now.values())))
    return new


def next_id(taken: set[str]) -> str:
    return next(i for n in range(1, 10000) if (i := f"MY-{n:03d}").lower() not in taken)
