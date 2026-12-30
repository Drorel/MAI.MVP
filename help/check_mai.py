"""What is the state of MAI on this computer? Reads only; changes nothing and sends nothing.

    python -I check_mai.py            MAI itself, every project, recent stops
    python -I check_mai.py <folder>   the same, for the project that contains this folder

For the assistant in the MAI help conversation. Lines that start with "PROBLEM" need action.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True  # the installed files stay as they are
MADE_FOR = "0.6.0"
PROGRAM = "e77ffd2c3f7cfae96a9e909fbc7db171c27e01ac6e8d65953715c92e2f4a47fd"  # program_digest() of that version
MARKER = "mai_cli.py"
APPS = {"Claude": (".claude", "settings.local.json"), "Codex": (".codex", "hooks.json"),
        "Gemini (Antigravity)": (".agents", "hooks.json")}
EVENTS = {"SessionStart", "UserPromptSubmit", "PreToolUse", "Stop"}
CLAUDE_EVENTS = EVENTS | {"PermissionDenied"}
ANTIGRAVITY_EVENTS = {"SessionStart", "PreInvocation", "PreToolUse", "Stop"}
BAD_FILE = (OSError, ValueError, AttributeError, TypeError, KeyError, RecursionError)
AGAIN = "run Install-MAI.cmd again; if this check still says so, write a report for the developers"
NOT_RUN = {
    "Claude": "open a NEW conversation in exactly this folder, not in a folder inside it, and trust the folder when asked",
    "Codex": "in Codex, open a new conversation in this folder, type /hooks and approve MAI's hooks",
    "Gemini (Antigravity)": "open a NEW Antigravity conversation in exactly this folder and trust the folder when asked",
}
STOPS = {
    "mai-call-form": "MAI's own checkpoint or summary command was written in another form; the assistant runs it again alone",
    "mai-files-banned": "the assistant tried to change MAI's files, settings or installation; this is never allowed",
    "protected-action-denied": "an action waited for the user's approval line",
    "rule-denied": "a rule of the user blocked an action",
    "rule-warning": "an action matched a rule that only warns",
    "methodology-read-required": "the assistant was sent to read PM-001 first",
    "methodology-unread": "the assistant did not read PM-001 even after reminders",
    "methodology-unavailable": "the methodology could not be verified",
    "reply-rule-correction": "a reply broke a rule and was sent back",
    "reply-rule-unresolved": "a reply still broke a rule after two corrections",
    "reply-rule-warning": "a reply broke a rule; the user was told",
    "completion-checkpoint-required": "files changed and no check was recorded; sent back",
    "completion-unresolved": "the turn ended without a recorded check",
    "checkpoint-needs-verification": "a recorded check did not say how the change was checked",
    "uncertain-warning": "a command that might publish; it was not blocked",
    "closure-type1-required": "formal closure: the assessment was missing",
    "closure-unresolved": "the conversation was closed without its assessment",
}
problems = 0


def problem(text: str, action: str) -> None:
    global problems
    problems += 1
    print(f"PROBLEM: {text}\n  What to do: {action}")


def mai_home() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    return Path(os.environ.get("MAI_HOME") or Path(base) / "MAI")


def read_json(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError("not a JSON object")
    return value


def move_away(folder: Path) -> str:
    return (f"close the conversations, move the folder {folder} out of the projects folder, for example to the desktop "
            "(it holds this project's summaries), run Install-MAI.cmd again, and add the project again in the MAI window")


def program_digest(app: Path) -> str:
    """One value for the program files, the same for both kinds of line endings."""
    total = hashlib.sha256()
    for path in sorted(app.rglob("*"), key=lambda p: p.relative_to(app).as_posix()):
        if path.is_file() and path.suffix != ".pyc":
            total.update(path.relative_to(app).as_posix().encode() + b"\0")
            total.update(hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).digest())
    return total.hexdigest()


# ---------------------------------------------------------------- one project
def check_python(python: Path, seen: set = set()) -> None:
    """The Python that MAI's hooks use; it can be another one than the one running this check."""
    if python in seen:
        return
    seen.add(python)
    try:
        answer = subprocess.run([str(python), "-I", "-c", "import sys; print(*sys.version_info[:2]); print(sys.base_prefix)"],
                                capture_output=True, timeout=30, stdin=subprocess.DEVNULL).stdout.decode("utf-8", "replace")
        version, prefix = answer.splitlines()[:2]
        good = tuple(map(int, version.split())) >= (3, 10)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        problem(f"the Python that MAI uses does not run: {python} ({exc})",
                "run Install-MAI.cmd of MAI 0.3.3 or later again: it brings its own Python")
        return
    if not good or "pythonsoftwarefoundation.python" in prefix.lower():
        problem(f"MAI uses a Python that does not suit it (too old, or from the Microsoft Store): {python}",
                "run Install-MAI.cmd of MAI 0.3.3 or later again: it brings its own Python")


def hooks_switched_off(root: Path) -> None:
    for path in (root / ".claude" / "settings.json", root / ".claude" / "settings.local.json",
                 Path.home() / ".claude" / "settings.json"):
        try:
            if read_json(path).get("disableAllHooks") is True:
                problem(f"all hooks are switched off in {path}, so MAI does not run in Claude",
                        "remove disableAllHooks from that file")
        except BAD_FILE:
            continue


def check_app(app: str, root: Path) -> bool | None:
    """Whether MAI is set up for this app in this project; None when its settings cannot be read."""
    path = root.joinpath(*APPS[app])
    if not path.exists():
        return False
    try:
        data = read_json(path)
        hooks = (data.get("mai") if app.startswith("Gemini") else data.get("hooks")) or {}
        ours = {event: str(hook["command"]) for event, entries in hooks.items() for entry in entries or []
                for hook in (entry.get("hooks") if "hooks" in entry else [entry]) or []
                if MARKER in str(hook.get("command", ""))}
    except BAD_FILE as exc:
        problem(f"the {app} settings file cannot be read: {path} ({exc})",
                "fix or rename that file, then add the project again in the MAI window")
        return None
    if not ours:
        return False
    print(f"  {app}: MAI is set up")
    events = ANTIGRAVITY_EVENTS if app.startswith("Gemini") else CLAUDE_EVENTS if app == "Claude" else EVENTS
    if events - set(ours):
        problem(f"part of MAI is missing for {app}: {', '.join(sorted(events - set(ours)))}",
                "add the project again in the MAI window")
    for command in sorted(set(ours.values())):
        parts = re.fullmatch(r'"?(?P<python>[^"]+?)"? -I "?(?P<entry>[^"]+?)"? hook \S+', command)
        if not parts or not Path(parts["python"]).is_absolute():
            print(f"  NOTE: {app} starts MAI with a command that MAI did not write; not checked: {command}")
            continue
        python, entry = Path(parts["python"]), Path(parts["entry"])
        for what, file in (("Python", python), ("MAI's program", entry)):
            if not file.is_file():
                problem(f"{app} starts MAI with a file that is gone ({what}): {file}",
                        "run Install-MAI.cmd again; it repairs this in every project")
        if python.is_file():
            check_python(python)
    if app == "Claude":
        hooks_switched_off(root)
    return True


def check_rules(home: Path, root: Path, package: bool) -> None:
    files = [home / "rules.json", home / "Project-Rules.md",
             root / ".mai" / "rules.json", root / ".mai" / "Project-Rules.md"]
    files = [f for f in files if f.exists()]
    if not files:
        print("  Rules of the user: none")
        return
    if not package:
        print("  Rules of the user, not checked: " + ", ".join(map(str, files)))
        return
    from mai.core.rules import load_rules
    from mai.rules_page import described

    rules = load_rules(files)
    print("  Rules of the user, from " + ", ".join(map(str, files)))
    for rule_id, title, effect in described(rules, "en"):
        print(f"    {rule_id} - {title}: {effect}")
    for text in rules.problems:
        problem(f"not active: {text}", "a rule in the project's .mai\\Project-Rules.md: correct it in the MAI window, or delete it there "
                "and create it again; a rule in another file: correct that file in a text editor")


def marker_problem(state_dir: Path) -> str | None:
    """MAI's unfinished-save marker, judged as MAI itself judges it; read twice, as MAI may be saving right now."""
    found = None
    for attempt in range(2):
        try:
            pending = read_json(state_dir / "pending-commit.json").get("state_version")
            try:
                state = read_json(state_dir / "state.json")["state"]["state_version"]
            except FileNotFoundError:
                state = 0
            except BAD_FILE:
                return None  # MAI repairs a damaged state by itself
            found = None if pending in (state, state + 1) else f"marker {pending}, state {state}"
        except FileNotFoundError:
            return None
        except BAD_FILE as exc:
            found = str(exc)
        if found is None:
            return None
        if attempt == 0:
            time.sleep(0.5)
    return found


def recent(project_dir: Path, apps: list[str]) -> None:
    """Print what happened lately in this project."""
    damaged = marker_problem(project_dir / "state")
    if damaged:
        problem(f"MAI's record of this project is damaged, so MAI fails in every conversation here ({damaged})",
                move_away(project_dir))
    log = project_dir / "state" / "evidence.jsonl"
    ran: set[str] = set()
    records = []
    if log.exists():
        with open(log, "rb") as stream:
            for line in stream:
                ran |= {app for app, name in (("Claude", b'"claude-code"'), ("Codex", b'"codex"'),
                                              ("Gemini (Antigravity)", b'"antigravity"')) if name in line}
                if ran.issuperset(apps):
                    break
            stream.seek(0, os.SEEK_END)
            size = stream.tell()
            stream.seek(max(0, size - 1_000_000))
            lines = stream.read().decode("utf-8", "replace").splitlines()[1 if size > 1_000_000 else 0:]
        for line in lines:
            try:
                record = json.loads(line)
            except (ValueError, RecursionError):
                continue
            if isinstance(record, dict):
                records.append(record)
        last = datetime.datetime.fromtimestamp(log.stat().st_mtime)
        print(f"  MAI last ran here: {last:%Y-%m-%d %H:%M}")
    for app in apps:
        if app not in ran:
            problem(f"MAI has not run in {app} in this project yet", NOT_RUN[app])

    def names(value: object) -> str:
        return ", ".join(map(str, value)) if isinstance(value, list) else ""

    found, rules = [], ""
    for record in records:
        rules = names(record.get("rules")) or rules
        kind = record.get("message_class")
        if isinstance(kind, str) and kind in STOPS:
            about = rules if kind.startswith("reply-rule") else names(record.get("intents"))
            found.append(STOPS[kind] + (f" [{about}]" if about else ""))
    if found:
        print("  Latest stops and notices, newest last (MAI does not record their time):")
        for text in found[-12:]:
            print(f"    - {text}")


# ---------------------------------------------------------------- the whole installation
def check_errors(home: Path) -> None:
    log = home / "logs" / "hook-errors.log"
    if not log.exists():
        return
    with open(log, "rb") as stream:
        stream.seek(max(0, log.stat().st_size - 1_000_000))
        text = stream.read().decode("utf-8", "replace")
    tops = re.findall(r"^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) (.*)$", text, re.M)
    hooks = [when for when, what in tops if not what.startswith("window")]
    if not tops:
        return
    print("\nLatest errors MAI recorded (UTC); old ones may be solved already:")
    for when, what in tops[-5:]:
        print(f"  {when} {what[:280]}")
    if not hooks:
        return
    newest = datetime.datetime.strptime(hooks[-1], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)
    last_run = max((p.stat().st_mtime for p in (home / "projects").glob("*/state/evidence.jsonl")), default=0.0)
    if newest.timestamp() >= last_run - 1:
        problem("the last thing MAI recorded is an error, so it may not be working now",
                "run Install-MAI.cmd again and open a new conversation; if the error comes back, write a report for the developers")


def check_program(home: Path, version: str) -> bool:
    """Whether the rules can be described with the installed program."""
    app = home / "app"
    try:
        if version == MADE_FOR and program_digest(app) != PROGRAM:
            problem("MAI's program files are damaged or were changed", AGAIN)
    except OSError as exc:
        problem(f"a program file of MAI cannot be read ({exc})", "close other programs that may use it and run this check again")
    sys.path.insert(0, str(app))
    try:
        import mai.cli  # noqa: F401  what every hook loads
    except BaseException as exc:  # whatever is wrong with the installed copy, say so and go on
        problem(f"MAI's program does not start ({type(exc).__name__}: {exc})", AGAIN)
    return (app / "mai" / "rules_page.py").is_file()


def check_project(home: Path, entry: Path, root: Path, asked: str | None, package: bool) -> bool:
    """Report on one project; whether MAI is set up in it."""
    states = {app: check_app(app, root) for app in APPS}
    apps = [app for app, state in states.items() if state]
    if not apps:
        if None in states.values():
            return True
        print("  MAI is not active here: it was removed, or never finished being added.")
        return False
    if asked and asked != os.path.normcase(str(root)) and "Claude" in apps:
        problem("this is a folder inside the project; Claude runs MAI only in a conversation opened in the project folder itself",
                f"open the conversation in {root}")
    try:
        from mai.assembly import methodology_context
        from mai.installation import Installation

        context = methodology_context(Installation.load(home), entry.parent.name)
        if context.text:
            print("  Methodology: verified")
        else:
            problem(f"the methodology did not pass its check ({context.reason.value})", AGAIN)
    except Exception as exc:
        problem(f"MAI cannot load its installation ({type(exc).__name__}: {exc})", AGAIN)
    try:
        check_rules(home, root, package)
    except Exception as exc:
        problem(f"the rules could not be read ({type(exc).__name__}: {exc})", "open the project in the MAI window")
    try:
        recent(entry.parent, apps)
    except PermissionError as exc:
        problem(f"MAI's records of this project are not accessible now ({exc})",
                "close other programs that may use them and run this check again; if it stays so, write a report for the developers")
    except Exception as exc:
        problem(f"MAI's records of this project cannot be read ({type(exc).__name__}: {exc})", move_away(entry.parent))
    return True


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    home = mai_home()
    print(f"Python {sys.version.split()[0]} at {sys.executable} (runs this check)")
    try:
        version = str(read_json(home / "installation.json")["version"])
    except FileNotFoundError:
        problem(f"MAI is not installed for this Windows user (looked in {home})", "run Install-MAI.cmd")
        if sys.version_info < (3, 10) or "pythonsoftwarefoundation.python" in sys.base_prefix.lower():
            problem("this Python does not suit MAI (too old, or from the Microsoft Store)", "first install Python from python.org")
        return 1
    except BAD_FILE as exc:
        problem(f"the installation record of MAI is damaged ({exc})", AGAIN)
        return 1
    print(f"MAI {version} in {home}")
    if version != MADE_FOR:
        print(f"NOTE: this help folder was written for MAI {MADE_FOR}; some answers may not fit.")
    asked = None
    if len(sys.argv) > 1:
        folder = Path(sys.argv[1].strip('"'))
        if not folder.is_dir():
            problem(f"there is no such folder: {folder}", "check the path of the project")
            return 1
        asked = os.path.normcase(os.path.realpath(folder))
    package = check_program(home, version)

    active = 0
    projects = []
    for entry in sorted((home / "projects").glob("*/project.json")):
        try:
            record = read_json(entry)
            root = Path(record["project_root"])
            if record["project_id"] != entry.parent.name:
                raise ValueError("wrong project_id")
            if "p-" + hashlib.sha256(record["project_root"].encode("utf-8", "replace")).hexdigest()[:16] != entry.parent.name:
                raise ValueError("wrong project_root")
            if not isinstance(record["protected_paths"], list) or not all(isinstance(p, str) for p in record["protected_paths"]):
                raise ValueError("wrong protected_paths")
        except BAD_FILE as exc:
            problem(f"a project record is damaged ({type(exc).__name__}: {exc}); other projects are not affected",
                    "open a new conversation in the folder of the project in which MAI does not react, and write anything: MAI makes "
                    f"the record again. If this check still says so, {move_away(entry.parent)}")
            continue
        projects.append((entry, root))
    if asked:
        bases = {os.path.normcase(str(root)): (entry, root) for entry, root in projects}
        around = [base for base in bases if asked == base or asked.startswith(base.rstrip("\\/") + os.sep)]
        projects = [bases[max(around, key=len)]] if around else []
    gone = [root for _, root in projects if not root.is_dir()]
    for entry, root in projects:
        if root not in gone:
            print(f"\nProject {root}")
            active += check_project(home, entry, root, asked, package)
    if not active:
        problem("MAI is not active for this folder" if asked else "MAI is not active in any project",
                "open MAI from its icon and add the project folder")
    if gone:
        print(f"\n{len(gone)} registered project folder(s) do not exist now; MAI ignores them.")
    try:
        check_errors(home)
    except (OSError, ValueError) as exc:
        print(f"\nNOTE: MAI's error log cannot be read ({exc}).")
    print(f"\n{problems} problem(s) found." if problems else
          "\nNo problem found. This does not prove that MAI runs in the user's conversation; see the guide.")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
