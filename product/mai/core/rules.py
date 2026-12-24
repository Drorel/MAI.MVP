"""User- and MAI-defined enforcement rules (JSON), platform-neutral.

A rule matches MAI's neutral action intents, so one definition applies to
every supported platform. A broken file never disables MAI: it is reported
and ignored, and the built-in rules stay active.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable

from .contracts import ActionIntent

ACTIONS = {"deny", "warn", "allow", "approve:push", "approve:publish", "approve:write", "approve:config"}
# "allow" (D-OWN-15) waives MAI's own approval line for these intents only. It never
# covers writes or MAI's own files: the rule file itself stays protected by 'config'.
ALLOWABLE_INTENTS = {"git.publish", "external.publish"}
# Conversation rules (D-OWN-08): checked on the assistant's reply, or recalled on the user's message.
REPLY_ACTIONS = {"correct", "warn"}
PROMPT_ACTIONS = {"remind"}
RULE_ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9-]{1,63}$")


@dataclass(frozen=True)
class Rule:
    id: str
    action: str
    message: str = ""
    intents: tuple[str, ...] = ()
    paths: tuple[str, ...] = ()
    commands: tuple[re.Pattern[str], ...] = ()
    source: str = ""

    def matches(self, intent: ActionIntent, command: str, root: Path | None) -> bool:
        if self.intents and intent.action_class not in self.intents:
            return False
        if self.paths:
            if intent.action_class not in {"filesystem.write", "filesystem.delete"}:
                return False
            if not any(_path_pattern(g).fullmatch(p) for p in _path_forms(intent.canonical_resource, root)
                       for g in self.paths):
                return False
        if self.commands:
            if not command or not any(c.search(command) for c in self.commands):
                return False
        return bool(self.intents or self.paths or self.commands)


@dataclass(frozen=True)
class ReplyRule:
    """Checked on the assistant's final reply at the end of a turn.

    Breached when ``reply`` (if set) is found and ``unless`` (if set) is not.
    """
    id: str
    action: str
    message: str
    reply: re.Pattern[str] | None = None
    unless: re.Pattern[str] | None = None
    source: str = ""

    def breached(self, text: str) -> bool:
        if self.reply is not None and not self.reply.search(text):
            return False
        return not (self.unless is not None and self.unless.search(text))


@dataclass(frozen=True)
class TurnRule:
    """Checked at the end of a turn that changed files (D-OWN-13).

    Breached when the turn changed files but ``requires`` (a path in the project) did not change.
    """
    id: str
    action: str
    message: str
    requires: str
    source: str = ""


@dataclass(frozen=True)
class PromptRule:
    """Recalled to the assistant when the user's message matches ``prompt``."""
    id: str
    prompt: re.Pattern[str]
    text: str
    source: str = ""


def _glob(pattern: str) -> re.Pattern[str]:
    """gitignore-style: '*' and '?' stay within one folder, '**' crosses folders."""
    out, i = [], 0
    while i < len(pattern):
        if pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif pattern[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(pattern[i]))
            i += 1
    return re.compile("".join(out), re.IGNORECASE)


def clean_path(path: str) -> str:
    """A file or pattern as MAI compares it: also when written the Windows way, in quotes or with './'."""
    value = path.strip(" \t\"'`\u201c\u201d").replace("\\", "/")
    while value.startswith("./"):
        value = value[2:]
    return value


def _path_pattern(pattern: str) -> re.Pattern[str]:
    """A plain folder name stands for everything in it."""
    value = clean_path(pattern)
    if value.endswith("/"):
        value += "**"
    elif "*" not in value.rsplit("/", 1)[-1]:
        return re.compile(_glob(value).pattern + "(?:/.*)?", re.IGNORECASE)
    return _glob(value)


def _path_forms(path: str, root: Path | None) -> list[str]:
    value = str(path).replace("\\", "/")
    forms = [value]
    if root is not None:
        base = str(root).replace("\\", "/").rstrip("/") + "/"
        if value.lower().startswith(base.lower()):
            forms += [value[len(base):], "/" + value[len(base):]]
    return forms


@dataclass
class RuleSet:
    rules: list[Rule] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    # PM-001-format rules: (rule id, full text, enforced?) for the assistant.
    texts: list[tuple[str, str, bool]] = field(default_factory=list)
    reply_rules: list[ReplyRule] = field(default_factory=list)
    prompt_rules: list[PromptRule] = field(default_factory=list)
    turn_rules: list[TurnRule] = field(default_factory=list)
    # For each rule in a Markdown file, by file and position: '' when it was read, else why not.
    outcomes: dict[tuple[str, int], str] = field(default_factory=dict)

    def ids(self) -> set[str]:
        return ({r.id.lower() for r in self.rules} | {r.id.lower() for r in self.reply_rules}
                | {r.id.lower() for r in self.prompt_rules} | {r.id.lower() for r in self.turn_rules})

    def matching(self, pairs: Iterable[tuple[ActionIntent, str]], root: Path | None) -> list[Rule]:
        """``pairs``: each normalized intent with the raw shell command ('' if none)."""
        found: list[Rule] = []
        for intent, command in pairs:
            for rule in self.rules:
                if rule not in found and rule.matches(intent, command, root):
                    found.append(rule)
        return found


def load_rules(paths: Iterable[Path]) -> RuleSet:
    result = RuleSet()
    seen: set[str] = set()
    for path in paths:
        if not path.exists():
            continue
        if path.suffix.lower() == ".md":
            _load_markdown(path, result, seen)
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            entries = data["rules"] if isinstance(data, dict) else None
            if not isinstance(entries, list):
                raise ValueError("expected {\"rules\": [...]}")
        except (OSError, ValueError, KeyError) as exc:
            result.problems.append(f"{path}: {exc}")
            continue
        for index, entry in enumerate(entries):
            try:
                rule = _parse(entry, str(path), lambda p: result.problems.append(f"{path} rule {index + 1}: {p}"))
            except (TypeError, ValueError, re.error) as exc:
                result.problems.append(f"{path} rule {index + 1}: {exc}")
                continue
            if rule.id.lower() in seen:
                result.problems.append(f"{path}: duplicate rule id {rule.id}")
                continue
            seen.add(rule.id.lower())
            result.rules.append(rule)
    return result


def _parse(entry: object, source: str, report: Callable[[str], None]) -> Rule:
    if not isinstance(entry, dict):
        raise TypeError("rule must be an object")
    rule_id = entry.get("id")
    if not isinstance(rule_id, str) or not RULE_ID_RE.match(rule_id):
        raise ValueError("id must be letters, digits and '-', starting with a letter")
    action = entry.get("action")
    if action not in ACTIONS:
        raise ValueError(f"action must be one of {sorted(ACTIONS)}")
    match = entry.get("match")
    if not isinstance(match, dict) or not match:
        raise ValueError("match must be a non-empty object")
    unknown = set(match) - {"intents", "paths", "commands"}
    if unknown:
        raise ValueError(f"unknown match keys: {sorted(unknown)}")

    def strings(key: str) -> tuple[str, ...]:
        value = match.get(key, [])
        if not isinstance(value, list) or not all(isinstance(v, str) and v for v in value):
            raise ValueError(f"match.{key} must be a list of strings")
        return tuple(value)

    paths = strings("paths")
    useless = [p for p in paths if {".", ".."} & set(clean_path(p).split("/"))]
    if useless:
        problem = f"a path cannot have '.' or '..' as a folder: {', '.join(useless)}"
        paths = tuple(p for p in paths if p not in useless)
        if not paths:
            raise ValueError(problem)
        report(f"{problem} (ignored; the rule's other paths are active)")
    if action == "allow":
        intents = set(strings("intents"))
        if not intents or not intents <= ALLOWABLE_INTENTS or match.get("paths"):
            raise ValueError("an allow rule needs Intents from "
                             f"{sorted(ALLOWABLE_INTENTS)} and no Paths")
    return Rule(id=rule_id, action=action, message=str(entry.get("message") or ""),
                intents=strings("intents"), paths=paths,
                commands=tuple(re.compile(c) for c in strings("commands")), source=source)


# ------------------------------------------------- PM-001-format rules (D-OWN-05/06)
HEADING_RE = re.compile(r"^##[ \t]+([A-Za-z][A-Za-z0-9-]{1,63})[ \t]+[—-][ \t]*(.+?)[ \t]*$", re.M)
FIELD_RE = re.compile(r"^\*\*([A-Za-z /]+):\*\*[ \t]*(.*)$", re.M)
ITEM_RE = re.compile(r"^[ \t]*[-*][ \t]*([A-Za-z]+)[ \t]*:[ \t]*(.+?)[ \t]*$", re.M)


# A rule ends at the next heading of its level or above, or at a line of dashes.
RULE_END_RE = re.compile(r"^#{1,2}[ \t]|^---", re.M)


def decode_rules(raw: bytes) -> str:
    return raw.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")


def rule_spans(text: str) -> list[tuple[re.Match[str], int]]:
    """Each rule's heading and where the rule ends. The MAI window uses this too, so that
    what it shows and what is enforced are the same text."""
    return [(heading, stop.start() if (stop := RULE_END_RE.search(text, heading.end())) else len(text))
            for heading in HEADING_RE.finditer(text)]


def _load_markdown(path: Path, result: RuleSet, seen: set[str]) -> None:
    try:
        text = decode_rules(path.read_bytes())
    except (OSError, UnicodeDecodeError) as exc:
        result.problems.append(f"{path}: {exc}")
        return
    spans = rule_spans(text)
    for found in FIELD_RE.finditer(text):
        if found.group(1).strip().lower() == "enforcement" and not any(
                heading.start() < found.start() < end for heading, end in spans):
            line = text.count("\n", 0, found.start()) + 1
            problem = f"line {line}: this Enforcement block belongs to no rule, because a heading or --- ended the rule before it"
            result.problems.append(f"{path}: {problem}")
            result.outcomes[(str(path), found.start())] = problem
    for heading, end in spans:
        body = text[heading.end():end]
        place = (str(path), heading.start())
        rule_id = heading.group(1)
        fields = {m.group(1).strip().lower(): m for m in FIELD_RE.finditer(body)}
        if "enforcement" not in fields:
            if "required application" in fields:
                result.texts.append((rule_id, (heading.group(0) + body).strip(), False))
                result.outcomes[place] = ""
            continue
        block = body[fields["enforcement"].end():]
        items = {k.lower(): v for k, v in ITEM_RE.findall(block)}
        failure = fields.get("failure response")
        message = failure.group(2).strip() if failure else heading.group(2)
        rule_text = (heading.group(0) + body).strip()
        when = items.get("when", "action").strip().lower()
        if rule_id.lower() in seen:
            result.problems.append(f"{path}: duplicate rule id {rule_id}")
            result.outcomes[place] = f"duplicate rule id {rule_id}"
            continue
        try:
            if when == "reply":
                built = _conversation_rule(rule_id, items, message, rule_text, str(path), reply=True)
            elif when == "turn":
                built = _turn_rule(rule_id, items, message, str(path))
            elif when == "prompt":
                built = _conversation_rule(rule_id, items, message, rule_text, str(path), reply=False)
            elif when == "action":
                entry = {"id": rule_id, "action": items.get("action", "").strip().lower(),
                         "message": message, "match": {}}
                if "intents" in items:
                    entry["match"]["intents"] = [v.strip() for v in items["intents"].split(",") if v.strip()]
                if "paths" in items:
                    entry["match"]["paths"] = [v.strip() for v in items["paths"].split(",") if v.strip()]
                if "commands" in items:
                    entry["match"]["commands"] = [items["commands"].strip().strip("`")]
                ignored: list[str] = []
                built = _parse(entry, str(path), ignored.append)
                for problem in ignored:
                    result.problems.append(f"{path} rule {rule_id}: {problem}")
                    # The rule itself is read, so this has a place of its own.
                    result.outcomes[(str(path), heading.start() + 1)] = f"{rule_id}: {problem}"
            else:
                raise ValueError("When must be action, reply, prompt or turn")
        except (TypeError, ValueError, re.error) as exc:
            result.problems.append(f"{path} rule {rule_id}: {exc}")
            result.outcomes[place] = str(exc)
            continue
        result.outcomes[place] = ""
        seen.add(rule_id.lower())
        if isinstance(built, ReplyRule):
            result.reply_rules.append(built)
        elif isinstance(built, TurnRule):
            result.turn_rules.append(built)
        elif isinstance(built, PromptRule):
            result.prompt_rules.append(built)
        else:
            result.rules.append(built)
        result.texts.append((rule_id, rule_text, True))


def _pattern(items: dict[str, str], key: str) -> re.Pattern[str] | None:
    value = items.get(key, "").strip().strip("`")
    return re.compile(value, re.IGNORECASE | re.MULTILINE) if value else None


def _conversation_rule(rule_id: str, items: dict[str, str], message: str, text: str,
                       source: str, *, reply: bool) -> ReplyRule | PromptRule:
    unknown = set(items) - {"when", "action", "reply", "unless", "prompt"}
    if unknown:
        raise ValueError(f"unknown fields for this kind of rule: {sorted(unknown)}")
    action = items.get("action", "").strip().lower()
    if reply:
        if action not in REPLY_ACTIONS:
            raise ValueError(f"action for a reply rule must be one of {sorted(REPLY_ACTIONS)}")
        found, unless = _pattern(items, "reply"), _pattern(items, "unless")
        if found is None and unless is None:
            raise ValueError("a reply rule needs Reply, Unless, or both")
        return ReplyRule(rule_id, action, message, found, unless, source)
    if action not in PROMPT_ACTIONS:
        raise ValueError(f"action for a prompt rule must be one of {sorted(PROMPT_ACTIONS)}")
    prompt = _pattern(items, "prompt")
    if prompt is None:
        raise ValueError("a prompt rule needs Prompt")
    return PromptRule(rule_id, prompt, text, source)


def _turn_rule(rule_id: str, items: dict[str, str], message: str, source: str) -> TurnRule:
    unknown = set(items) - {"when", "action", "requires"}
    if unknown:
        raise ValueError(f"unknown fields for this kind of rule: {sorted(unknown)}")
    action = items.get("action", "").strip().lower()
    if action not in REPLY_ACTIONS:
        raise ValueError(f"action for a turn rule must be one of {sorted(REPLY_ACTIONS)}")
    requires = clean_path(items.get("requires", "").strip().strip("`"))
    if not requires or requires.startswith("/") or ".." in requires.split("/") or ":" in requires:
        raise ValueError("a turn rule needs Requires: a path inside the project")
    return TurnRule(rule_id, action, message, requires, source)
