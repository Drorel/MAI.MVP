"""MAI's hook in an ordinary Claude conversation (MM-UR-37, MM-UR-38).

This file runs inside the plugin that the MAI window makes, in Claude's cloud and not on the
user's computer. Everything it needs is beside it: the text for the assistant, the user's rules
and MAI's own rule code. It sends nothing. Between the messages of one conversation it keeps a
small file with counters and rule IDs, and none of what was written.

Whatever goes wrong here, the conversation goes on without MAI.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))  # python -I leaves this folder out

from mai.core.ending import CONTENT, NAMES, line_that_ends  # noqa: E402
from mai.core.rules import ReplyRule, RuleSet, load_rules  # noqa: E402

AGAIN_AFTER = 20  # messages: Claude shortens a long conversation, and the rules may go with it
KEEP_DAYS = 30
CONTEXT_LIMIT = 9_900
ENDING = {
    "ask": "in this reply ask the user once, in one short line, whether to write {name}. Write it only if they say yes",
    "always": "end this reply with {name}",
}
HOOK_MARKER = "mai_cli.py"  # as in mai/cli.py: a project's settings that run MAI name this file


def mai_is_here(folder: str) -> bool:
    """A Claude Code conversation in a MAI project: MAI itself works there, with the same rules."""
    for name in ("settings.local.json", "settings.json"):
        try:
            if HOOK_MARKER in (Path(folder) / ".claude" / name).read_text(encoding="utf-8", errors="replace"):
                return True
        except OSError:
            continue
    return False


# ------------------------------------------------------------ this conversation's counters
def _places(session: str) -> list[Path]:
    name = f"mai-conversation-{hashlib.sha256(session.encode('utf-8')).hexdigest()[:24]}.json"
    given = os.environ.get("CLAUDE_PLUGIN_DATA")
    return [Path(folder) / name for folder in (given, tempfile.gettempdir()) if folder]


def read_state(session: str) -> dict[str, Any]:
    for path in _places(session):
        try:
            state = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(state, dict):
            return state
    return {}


def write_state(session: str, state: dict[str, Any]) -> None:
    for path in _places(session):
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            if not path.exists():
                for old in path.parent.glob("mai-conversation-*.json"):
                    if time.time() - old.stat().st_mtime > KEEP_DAYS * 86400:
                        old.unlink(missing_ok=True)
            path.write_text(json.dumps(state), encoding="utf-8")
            return
        except OSError:
            continue


# --------------------------------------------------------------------------- the two hooks
def _signs(made: dict[str, Any]) -> str:
    """Both lines: in Claude's cloud the language of the text that arrives is not always the user's."""
    return f"  {made['sign']['he']}\n  {made['sign']['en']}"


def on_message(data: dict[str, Any], made: dict[str, Any], rules: RuleSet) -> dict[str, Any]:
    session, prompt = str(data.get("session_id") or ""), str(data.get("prompt") or "")
    state = read_state(session)
    count = int(state.get("messages", 0)) + 1
    parts, whole = [], count % AGAIN_AFTER == 1

    def add(note: str) -> bool:
        """Claude passes on 10,000 characters. A note that does not fit is left out whole, never cut."""
        fits = sum(len(part) + 2 for part in parts) + len(note) <= CONTEXT_LIMIT
        if fits:
            parts.append(note)
        return fits

    if whole:
        text = (HERE / "for-the-assistant.md").read_text(encoding="utf-8")
        parts.append(text.replace("{{sign}}", _signs(made), 1))
    if made.get("summary") in ENDING and line_that_ends(prompt):
        what = made["ending"]
        copy = " MAI does not keep the summary: say that it is for copying into the next conversation." if what != "feedback" else ""
        add(f"MAI: if the user is ending the conversation with this message, {ENDING[made['summary']].format(name=NAMES[what])}. "
            f"It holds {CONTENT[what]}.{copy} Not if you already did so, and an answer the user already gave wins.")
    # Beside the whole text, which has the rules, the name of a rule is enough.
    waiting = []
    for rule in rules.reply_rules:
        if rule.id in state.get("tell", []) and not add(
                f"MAI: your previous reply did not follow the user's rule \"{made['titles'].get(rule.id, rule.id)}\"."
                f"{'' if whole else ' ' + rule.message[:500]} Tell the user so in one short line, and follow the rule from now on. If the user had set the rule aside, say nothing about it."):
            waiting.append(rule.id)  # with the next message
    fitting = [rule for rule in rules.prompt_rules if rule.prompt.search(prompt)]
    for rule in fitting:
        if whole:
            add(f"MAI reminder: the user's rule \"{made['titles'].get(rule.id, rule.id)}\" applies to this message.")
        else:
            cut = "" if len(rule.text) <= 1500 else " [...] The rest is in the user's rules that you got earlier."
            add(f"MAI reminder: this rule of the user applies to this message:\n{rule.text[:1500]}{cut}")
    write_state(session, {"messages": count, "signed": bool(state.get("signed")), "tell": waiting})
    if not parts:
        return {}
    return {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": "\n\n".join(parts)}}


def _with(state: dict[str, Any], rules: list[ReplyRule]) -> list[str]:
    return list(dict.fromkeys([*state.get("tell", []), *(rule.id for rule in rules)]))


def on_reply(data: dict[str, Any], made: dict[str, Any], rules: RuleSet) -> dict[str, Any]:
    session, reply = str(data.get("session_id") or ""), data.get("last_assistant_message")
    if not isinstance(reply, str) or not reply.strip():
        return {}
    state = read_state(session)
    signed = bool(state.get("signed")) or any(sign in reply for sign in made["sign"].values())
    if data.get("stop_hook_active") or state.get("sent") is not None:
        # The one correction was used. What is still wrong is told with the next message. The reply now holds
        # only what was added, so of the other rules only one that forbids words can be judged by it.
        sent = state.get("sent") or []
        left = [r for r in rules.reply_rules if r.breached(reply) and (r.id in sent or r.unless is None)]
        write_state(session, {**state, "signed": signed, "tell": _with(state, left), "sent": []})
        return {}
    broken = [r for r in rules.reply_rules if r.breached(reply)]
    correct = [r for r in broken if r.action == "correct"]
    state.update(signed=signed, tell=_with(state, [r for r in broken if r.action == "warn"]))
    # Only a conversation that MAI could count has a first reply to sign.
    unsigned = not signed and state.get("messages") == 1
    if not correct and not unsigned:
        write_state(session, state)
        return {}
    write_state(session, {**state, "sent": [r.id for r in correct]})
    lines = ["MAI: something is missing in your reply. The user already sees the reply, so do not write it again. "
             "Write only what is missing, or only the corrected part. The user made these rules for every reply; "
             "asking for a short answer does not cancel them. Leave out a rule only if the user said that it does not apply now:"]
    lines += [f"- The user's rule \"{made['titles'].get(r.id, r.id)}\": {r.message}" for r in correct]
    if unsigned:
        lines.append(f"- One of these two lines, by itself, exactly: the first when the user writes Hebrew, otherwise the second.\n{_signs(made)}")
    return {"decision": "block", "reason": "\n".join(lines)}


def main() -> int:
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        if not isinstance(data, dict):
            return 0
        # The assistant may have moved into a folder inside the project.
        folders = (data.get("cwd"), os.environ.get("CLAUDE_PROJECT_DIR"))
        if any(mai_is_here(str(folder)) for folder in folders if folder):
            return 0
        made = json.loads((HERE / "made.json").read_text(encoding="utf-8"))
        rules = load_rules([HERE / "Rules.md"])
        answer = {"message": on_message, "reply": on_reply}[sys.argv[1]](data, made, rules)
        if answer:
            sys.stdout.buffer.write(json.dumps(answer, ensure_ascii=False).encode("utf-8"))
    except Exception:  # noqa: BLE001 - MAI never stops an ordinary conversation
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
