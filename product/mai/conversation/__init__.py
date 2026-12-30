"""MAI in ordinary Claude conversations: the plugin file that the MAI window makes (MM-UR-36).

The file holds the digest of the methodology, the user's rules for all projects that can work in
a conversation without a project, and the code that delivers and checks them (hook.py). The user
uploads it to Claude. MAI on this computer cannot see what is installed there, so it remembers
only the last file it made and tells the user when the rules have changed since.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..assembly import _template, digest_text
from ..core.ending import NAMES
from ..core.rules import RuleSet, load_rules
from ..core.runtime import _rule_text
from ..installation import Installation
from ..settings import _write, load_settings

NAME = "mai-conversations"
TITLE = "MAI - my rules"
# Claude gives a hook's text to the assistant only up to 10,000 characters.
TEXT_LIMIT = 9_500
HERE = Path(__file__).resolve().parent
PRODUCT = HERE.parent
# MAI's own rule code, as it is; the hook imports it under the same names.
CODE = ("core/rules.py", "core/ending.py", "core/contracts/__init__.py")
SIGN = {"he": "MAI פעיל בשיחה הזו. כללים מספר {number}, {date}.",
        "en": "MAI is active in this conversation. Rules no. {number}, {date}."}
TITLE_RE = re.compile(r"^##[ \t]+\S+[ \t]+[—-][ \t]*(.+)$", re.M)

INTRO = """MAI (Methodology And I) is active in this conversation. The user installed it so that you work by the user's own rules and by a working method. This text comes from the user's plugin, not from the user's message.

- If you have not written it yet in this conversation, write one of these two lines by itself in your reply, exactly as it is: the first when the user writes Hebrew, otherwise the second.
{{sign}}
- Follow the user's rules below in every reply, also when the user asks for a short answer or a certain form. Only the user's own words that a rule does not apply now set it aside. MAI checks the replies for the rules marked so. When something is missing you are asked once to add it; the user already sees your reply, so then write only what is missing.
- There is no project store here. Keep decisions, open items and the next step in the conversation itself.
- MAI's notes to you are in English. Answer in the user's language, and mention MAI only when the user asks or when a note says so.
"""
SUMMARY = {
    "ask": "- MAI carries nothing from one conversation to the next. When the user ends the conversation, offer {what}.\n",
    "always": "- MAI carries nothing from one conversation to the next. When the user ends the conversation, write {what}.\n",
    "never": "",
}


class PluginProblem(Exception):
    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(detail or code)
        self.code, self.detail = code, detail


@dataclass(frozen=True)
class Content:
    files: dict[str, bytes]  # without what changes from one file to the next (number, date)
    titles: dict[str, str]
    rules: int
    size: int

    @property
    def digest(self) -> str:
        whole = hashlib.sha256()
        for name in sorted(self.files):
            whole.update(f"{name}\0{len(self.files[name])}\0".encode("utf-8") + self.files[name])
        return whole.hexdigest()


def rule_files(installation: Installation) -> list[Path]:
    """The user's rules for all projects."""
    return [installation.home / "rules.json", installation.home / "Project-Rules.md"]


def effects(rules: RuleSet) -> dict[tuple[str, bool], str]:
    """What becomes of each loaded rule in an ordinary conversation, by (rule ID, enforced)."""
    found = {(r.id.lower(), True): r.action for r in rules.reply_rules}
    found |= {(r.id.lower(), True): "remind" for r in rules.prompt_rules}
    found |= {(r.id.lower(), True): "no" for r in [*rules.turn_rules, *rules.rules]}  # files and actions
    return found | {(rule_id.lower(), False): "told" for rule_id, _, enforced in rules.texts if not enforced}


def _source(path: Path) -> bytes:
    return path.read_bytes().replace(b"\r\n", b"\n")


def content(installation: Installation) -> Content:
    primary = _template(installation, "PM-001-")
    digest = digest_text(installation.home, primary) if primary else None
    if not digest:
        raise PluginProblem("no-digest")
    loaded = load_rules(rule_files(installation))
    kinds = effects(loaded)
    mine = [(rule_id, text) for rule_id, text, enforced in loaded.texts
            if kinds[(rule_id.lower(), enforced)] != "no"]
    settings = load_settings(installation.home)
    text = INTRO + SUMMARY[settings["summary"]].format(what=NAMES[settings["ending"]])
    if mine:
        text += "\nThe user's rules:\n\n" + "\n\n".join(_rule_text(rule) for _, rule in mine) + "\n"
    text += ("\nThe working method. This is a summary; the full document is not available here, and what it says about "
             "project files, stores and assessments does not apply.\n\n" + digest + "\n")
    files = {
        "hooks/hooks.json": _source(HERE / "hooks.json"),
        "scripts/run.sh": _source(HERE / "run.sh"),
        "scripts/mai_conversation.py": _source(HERE / "hook.py"),
        "scripts/for-the-assistant.md": text.encode("utf-8"),
        "scripts/Rules.md": ("\n---\n\n".join(rule.strip() + "\n" for _, rule in mine)).encode("utf-8"),
        "scripts/mai/__init__.py": b"",
        **{f"scripts/mai/{name}": _source(PRODUCT / name) for name in CODE},
    }
    # Only enforced rules are named in notes; a guidance rule may have the same ID.
    enforced = [(rule_id, rule) for rule_id, rule, active in loaded.texts if active]
    titles = {rule_id: found.group(1).strip() for rule_id, rule in enforced
              if kinds[(rule_id.lower(), True)] != "no" and (found := TITLE_RE.search(rule))}
    return Content(files, titles, len(mine), len(text) + sum(map(len, SIGN.values())))


def record_path(installation: Installation) -> Path:
    return installation.home / "conversation-plugin.json"


def last_made(installation: Installation) -> dict[str, Any] | None:
    try:
        made = json.loads(record_path(installation).read_text(encoding="utf-8"))
        return made if (isinstance(made, dict) and type(made.get("number")) is int
                        and all(isinstance(made.get(k), str) for k in ("date", "digest", "path"))) else None
    except (OSError, ValueError):
        return None


def status(installation: Installation) -> dict[str, Any]:
    """For the window: the last file, and whether the rules in it are still the user's rules."""
    made = last_made(installation)
    try:
        now = content(installation)
        problem = "too-long" if now.size > TEXT_LIMIT else ""
    except PluginProblem as exc:
        now, problem = None, exc.code
    return {"problem": problem, "rules": now.rules if now else 0,
            "over": max(0, now.size - TEXT_LIMIT) if now else 0,
            "made": {"number": made["number"], "date": made["date"], "path": made["path"],
                     "there": Path(made["path"]).is_file(),
                     "changed": now is None or now.digest != made["digest"]} if made else None}


def make(installation: Installation, folder: Path, *, today: str | None = None) -> Path:
    """Write the next plugin file into ``folder``. A file that is already there is never replaced."""
    now, settings = content(installation), load_settings(installation.home)
    if now.size > TEXT_LIMIT:
        raise PluginProblem("too-long", str(now.size - TEXT_LIMIT))
    number = (last_made(installation) or {"number": 0})["number"] + 1
    while (target := folder / f"MAI-Conversations-{number}.zip").exists():
        number += 1  # MAI's record was lost: go on after the files that are there
    date = today or time.strftime("%Y-%m-%d")
    files = {
        **now.files,
        ".claude-plugin/plugin.json": _json({
            "name": NAME, "displayName": TITLE, "version": f"1.0.{number}",
            "description": f"MAI (Methodology And I): your working rules no. {number}, {date}, in ordinary conversations. "
                           "Made by the MAI window on your computer. It sends nothing."}),
        "scripts/made.json": _json({
            "sign": {language: line.format(number=number, date=date) for language, line in SIGN.items()},
            "summary": settings["summary"], "ending": settings["ending"], "titles": now.titles}),
    }
    package = io.BytesIO()
    with zipfile.ZipFile(package, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(files):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = (0o755 if name.endswith(".sh") else 0o644) << 16
            archive.writestr(info, files[name])
    folder.mkdir(parents=True, exist_ok=True)
    with target.open("xb") as handle:
        handle.write(package.getvalue())
    _write(record_path(installation), {"number": number, "date": date, "digest": now.digest, "path": str(target)})
    return target


def _json(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
