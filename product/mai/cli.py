"""MAI command line.

    mai_cli.py hook <platform>                 native hook entry (stdin JSON -> stdout JSON)
    mai_cli.py outside claude-code             user-level hook: notice in a project's sub-folder
    mai_cli.py install --platform P --project DIR [--methodology DIR] [--protect PATH ...]
    mai_cli.py uninstall --platform P --project DIR
    mai_cli.py status [--project DIR]
    mai_cli.py checkpoint <summary>            completion checkpoint (recorded by the hook)
    mai_cli.py summary <text>                  save a conversation summary (recorded by the hook)
    mai_cli.py settings [summary ask|always|never | language auto|he|en]   settings screen
    mai_cli.py window                          the MAI window: projects, rules and settings
    mai_cli.py type1 <file>                    save a Type 1 assessment (recorded by the hook)
    mai_cli.py type2 [list|prepare|record [report]]   pending Type 2 / frozen package / record the report
"""
from __future__ import annotations

import argparse
import copy
import json
import re
import os
import sys
import time
import traceback
from pathlib import Path
from typing import Any

from . import __version__
from .adapters import ADAPTERS, HookAdapter
from .adapters.antigravity import WRITE_VERB_RE
from .adapters.base import EVENT_KINDS, OUTSIDE_TEXT
from .core.atomic_fs import replace_atomic
from .core.normalizer import (_DOT_MAI_RE, PROTECTED_TOOL_RE, changes_hook_settings, changes_named_files,
                              mentions_protected, names_paths, touches_mai_files)
from .installation import (
    Installation, InstallationError, canonical_path, find_project, install_runtime, mai_home,
    project_root_of, protected_loss_told, read_project, register_project,
)

HOOK_MARKER = "mai_cli.py"


# --------------------------------------------------------------------- hook
def _write_stdout(value: dict[str, Any]) -> None:
    sys.stdout.buffer.write(json.dumps(value, ensure_ascii=True).encode("ascii"))
    sys.stdout.buffer.flush()


def _utf8_text_output() -> None:
    """Print user text (Hebrew summaries, paths) as UTF-8 on every console or pipe.

    On Windows a pipe defaults to cp1252, which cannot encode Hebrew and crashed
    `checkpoint`. Hook output is ASCII JSON written to the buffer and is unaffected.
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):
            pass  # a replaced stream (e.g. under a test runner) keeps its own encoding


def _log_error(text: str) -> None:
    try:
        if not (mai_home() / "installation.json").exists():
            return  # MAI is not installed: do not create its folder
        log = mai_home() / "logs" / "hook-errors.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        with open(log, "a", encoding="utf-8") as stream:
            stream.write(f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} {text}\n")
    except OSError:
        pass


PROTECTED_LOST = {
    "en": "MAI: MAI's record of this project could not be read. MAI goes on, and your rules are kept. "
          "Only if you chose protected files with --protect when you installed MAI: they may not be protected now, "
          "so install with --protect again.",
    "en-held": "MAI: another program holds MAI's record of this project. MAI goes on, but files you protected with "
               "--protect are not protected until that program lets go of it.",
    "he": "MAI: לא ניתן היה לקרוא את הרשומה של MAI לפרויקט הזה. MAI ממשיך לפעול, והכללים שלך נשמרו. "
          "רק אם בחרת קבצים מוגנים עם ‎--protect‎ בהתקנה: ייתכן שהם לא מוגנים עכשיו, ולכן התקן שוב עם ‎--protect‎.",
    "he-held": "MAI: תוכנה אחרת מחזיקה עכשיו את הרשומה של MAI לפרויקט הזה. MAI ממשיך לפעול, אבל קבצים שהגנת עליהם "
               "עם ‎--protect‎ לא מוגנים עד שהיא תשחרר אותה.",
}

WRITE_TOOL_NAMES = {"Write", "Edit", "MultiEdit", "NotebookEdit", "apply_patch",
                    "write_file", "edit_file", "write_to_file", "replace_file_content",
                    "multi_replace_file_content", "filesystem.write"}


def _critical_text(text: str) -> bool:
    value = re.sub(r"[\\/]+", "/", text).lower()  # JSON text doubles each backslash
    home = re.sub(r"[\\/]+", "/", str(mai_home())).lower()
    return bool(_DOT_MAI_RE.search(value)) or any(
        marker in value for marker in ("/.claude/", ".claude/settings", "/.codex/", ".codex/hooks",
                                       ".codex/config", "claudecode/", ".agents/hooks", "/.gemini/config/",
                                       "/.gemini/settings.json", home))


def _looks_protected(payload: Any) -> bool:
    """Used only when the runtime failed: keep protected actions closed."""
    if not isinstance(payload, dict):
        return False
    name = str(payload.get("tool_name", ""))
    tool_input = json.dumps(payload.get("tool_input", {}), ensure_ascii=False)
    raw_input = payload.get("tool_input")
    if isinstance(raw_input, dict) and "unreadable" in raw_input and name not in {
            "read_file", "view_file", "list_dir", "grep_search", "find_by_name"}:
        return True  # an Antigravity tool whose arguments MAI cannot read
    if (name.startswith(("mcp__", "mcp_")) or (name.islower() and "_" in name)) and PROTECTED_TOOL_RE.search(name):
        return True  # an MCP or Antigravity tool whose name looks like publishing
    writes = name in WRITE_TOOL_NAMES or (not name.startswith("mcp_") and WRITE_VERB_RE.search(name))
    if writes and _critical_text(tool_input):  # MAI is down: any change-named tool on a guarded path
        return True
    # A shell command that may change MAI's files or the apps' hook settings (v0.4.1); reads pass.
    commands = _commands_in(raw_input)
    if any(touches_mai_files(c, (str(mai_home()),)) or changes_hook_settings(c) for c in commands):
        return True
    protected = _protected_names(payload.get("cwd"))
    if protected and ((writes and names_paths(tool_input, protected))
                      or any(changes_named_files(c, protected) for c in commands)):
        return True
    return mentions_protected(tool_input)


def _commands_in(tool_input: Any) -> list[str]:
    """The shell commands in a tool's arguments, for every app's way of naming them."""
    if not isinstance(tool_input, dict):
        return []
    found = []
    for key in ("command", "CommandLine", "Input", "cmd"):
        value = tool_input.get(key)
        if isinstance(value, list):
            value = " ".join(str(part) for part in value)
        if isinstance(value, str) and value.strip():
            found.append(value)
    return found


def _protected_names(cwd: Any) -> list[str]:
    """The files the user protected with --protect in this folder's project, if MAI's record of it
    can still be read; else none (best effort while MAI itself has failed)."""
    try:
        project = find_project(Installation.load(), cwd) if isinstance(cwd, str) and cwd else None
        if project is None:
            return []
        root = Path(project[1]["project_root"])
        names = []
        for value in project[1].get("protected_paths") or []:
            path = Path(value) if Path(value).is_absolute() else root / value
            names.append(path.as_posix().lower())
            try:
                names.append(path.relative_to(root).as_posix().lower())
            except ValueError:
                pass
        return names
    except Exception:  # noqa: BLE001 - MAI has already failed; keep what can be kept
        return []


def run_hook(platform: str, raw: bytes) -> dict[str, Any]:
    adapter_type = ADAPTERS.get(platform)
    if adapter_type is None:
        return {}
    payload: Any = None
    kind = "unknown"
    try:
        payload = json.loads(raw.decode("utf-8") or "{}")
        trace = mai_home() / "logs" / "trace-hooks.on"
        if trace.exists():  # opt-in diagnostics: delete the marker file to stop
            with open(trace.with_name("hook-payloads.jsonl"), "a", encoding="utf-8") as stream:
                stream.write(json.dumps({"platform": platform, "payload": payload})[:8000] + "\n")
        payload = adapter_type.translate(payload)
        if payload is None:
            return {}  # an event of the platform that MAI does not act on
        kind = EVENT_KINDS.get(payload.get("hook_event_name"), "unknown") if isinstance(payload, dict) else "unknown"
        installation = Installation.load()
        from .assembly import build_runtime, checkpoint_command

        adapter: HookAdapter = adapter_type(checkpoint_command=checkpoint_command(installation))
        event = adapter.parse(payload)
        project = find_project(installation, event.cwd)
        if project is None:
            return {}  # MAI is not enabled for this folder: stay silent.
        runtime = build_runtime(installation, *project)
        response = runtime.handle(event)
        answer = adapter.render(event.kind, response)
        lost, held = project[1].get("protected_lost"), project[1].get("held")
        if lost or held:
            notice = PROTECTED_LOST[("he" if response.detail.get("language") == "he" else "en") + ("-held" if held else "")]
            answer["systemMessage"] = " ".join(filter(None, (answer.get("systemMessage"), notice)))
            if lost:
                protected_loss_told(installation, project[0])
        return adapter.finalize(event.kind, answer)
    except Exception as exc:  # fail-open for ordinary work, closed for protected actions
        _log_error(f"{platform} {kind}: {exc!r}\n{traceback.format_exc()}")
        reason = "not installed" if isinstance(exc, InstallationError) else type(exc).__name__
        try:  # MM-UR-07: only the setting is known here (no session state)
            from .settings import load_settings
            language = load_settings(mai_home())["language"]
        except Exception:
            language = "en"
        fallback = adapter_type(checkpoint_command="")
        return fallback.finalize(kind, fallback.render_unavailable(
            kind, protected=_looks_protected(payload), reason=reason, language=language), ok=False)


# ------------------------------------------------------------ hook configs
def _no_spaces(path: Path) -> str:
    """A path that works unquoted in both Git Bash and PowerShell.

    PowerShell cannot run a quoted executable path without ``&`` while Git
    Bash treats ``&`` as an operator, so the hook command must avoid quotes:
    use the Windows short (8.3) name when the path contains spaces.
    """
    value = str(path)
    if " " in value and os.name == "nt":
        import ctypes

        buffer = ctypes.create_unicode_buffer(1024)
        if ctypes.windll.kernel32.GetShortPathNameW(value, buffer, 1024):
            value = buffer.value
    if " " in value:
        raise InstallationError(f"path contains spaces and has no short name: {value}")
    return Path(value).as_posix()


def _python() -> Path:
    # A virtual environment may be deleted later; hooks use the base interpreter.
    python = Path(getattr(sys, "_base_executable", None) or sys.executable)
    if python.name.lower() == "pythonw.exe" and python.with_name("python.exe").is_file():
        return python.with_name("python.exe")  # the MAI window runs without a console; hooks need one
    return python


def _command(installation: Installation, platform: str) -> str:
    return f"{_no_spaces(_python())} -I {_no_spaces(installation.entry)} hook {platform}"


def _strip_mai(entries: list[Any]) -> list[Any]:
    """Remove only MAI's own hook commands; keep the user's hooks intact."""
    kept = []
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("hooks"), list):
            kept.append(entry)
            continue
        hooks = [h for h in entry["hooks"]
                 if not (isinstance(h, dict) and HOOK_MARKER in str(h.get("command", "")))]
        if hooks:
            kept.append({**entry, "hooks": hooks})
        elif len(hooks) == len(entry["hooks"]):
            kept.append(entry)
    return kept


def _read_config(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig") or "{}")
    except ValueError as exc:
        raise InstallationError(f"{path} is not valid JSON; fix the file and run this again") from exc
    hooks = data.get("hooks", {}) if isinstance(data, dict) else None
    if not isinstance(hooks, dict) or any(not isinstance(v, (list, type(None))) for v in hooks.values()):
        raise InstallationError(f"{path} has an unexpected structure; fix the file and run this again")
    return data


def _config_path(platform: str, project: Path) -> Path:
    if platform == "claude-code":
        return project / ".claude" / "settings.local.json"
    if platform == "antigravity":
        return project / ".agents" / "hooks.json"
    return project / ".codex" / "hooks.json"


ANTIGRAVITY_KEY = "mai"  # MAI's own entry in .agents/hooks.json; other entries are the user's
# MAI's entry in the user's own file has another name: Antigravity may merge the user's groups and the
# project's by name, and the sub-folder notice must never take the place of the project's hooks.
ANTIGRAVITY_USER_KEY = "mai-outside"


def _write_antigravity(path: Path, command: str | None, *, user_level: bool = False) -> Path:
    """MAI's one named entry in an Antigravity hooks file; nothing else changes.

    The workspace file gets MAI's four hooks; the user's own file (user_level) only the
    sub-folder notice at the start of a conversation.
    """
    data = _read_antigravity(path)
    before = copy.deepcopy(data)
    key = ANTIGRAVITY_USER_KEY if user_level else ANTIGRAVITY_KEY
    if user_level and _is_outside_entry(data.get(ANTIGRAVITY_KEY)):
        data.pop(ANTIGRAVITY_KEY)  # the notice under the old name, from a build before v0.4.0
    if command is None:
        data.pop(key, None)
    else:
        hook = {"type": "command", "command": command, "timeout": 30}
        data[key] = {"SessionStart": [hook]} if user_level else {
            "SessionStart": [hook], "PreInvocation": [hook],
            "PreToolUse": [{"matcher": "*", "hooks": [hook]}], "Stop": [hook]}
    if data == before:
        return path  # an update must not touch a file that is already right
    if not data and not path.is_symlink():
        path.unlink(missing_ok=True)
        return path
    _write_whole(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    return path


def _is_outside_entry(entry: Any) -> bool:
    """MAI's sub-folder notice: one SessionStart hook that runs `outside antigravity`."""
    if not isinstance(entry, dict) or set(entry) != {"SessionStart"} or not isinstance(entry["SessionStart"], list):
        return False
    return all(isinstance(h, dict) and str(h.get("command", "")).endswith(" outside antigravity")
               and HOOK_MARKER in str(h.get("command", ""))
               for h in entry["SessionStart"]) and bool(entry["SessionStart"])


def _read_antigravity(path: Path) -> dict[str, Any]:
    """Antigravity's file is an object of named hook groups; anything else is left alone."""
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig") or "{}")
    except ValueError as exc:
        raise InstallationError(f"{path} is not valid JSON; fix the file and run this again") from exc
    if not isinstance(data, dict):
        raise InstallationError(f"{path} has an unexpected structure; fix the file and run this again")
    return data


def write_hook_config(platform: str, project: Path, command: str | None) -> Path:
    path = _config_path(platform, project)
    if platform == "antigravity":
        return _write_antigravity(path, command)
    data = _read_config(path)
    before = copy.deepcopy(data)
    hooks = data.setdefault("hooks", {})
    matchers = {"SessionStart": "startup|resume|clear|compact", "UserPromptSubmit": None,
                "PreToolUse": "*", "Stop": None}
    if platform == "claude-code":
        # Codex has no such event, and a changed file would make its user approve the hooks again.
        matchers["PermissionDenied"] = "*"
    for event, matcher in matchers.items():
        entries = _strip_mai(hooks.get(event) or [])
        if command is not None:
            hook = {"type": "command", "command": command, "timeout": 30}
            if platform == "codex":
                hook["commandWindows"] = command
            entry: dict[str, Any] = {"hooks": [hook]}
            if matcher:
                entry["matcher"] = matcher
            entries.append(entry)
        if entries:
            hooks[event] = entries
        else:
            hooks.pop(event, None)
    if not hooks:
        data.pop("hooks", None)
    if data == before:
        return path  # an update must not touch a file that is already right
    _write_whole(path, json.dumps(data, indent=2) + "\n")
    return path


def _write_whole(path: Path, text: str) -> None:
    """Write beside the file and then replace it, so a failed write leaves the user's file as it was."""
    path = path.resolve()  # a file that is a link stays one
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".mai-new")
    try:
        temporary.write_text(text, encoding="utf-8")
        replace_atomic(temporary, path)
    except OSError:
        temporary.unlink(missing_ok=True)
        raise


# ------------------------------------------------ sub-folder notice (R3)


def claude_user_settings() -> Path:
    """The user's own Claude settings file, where a hook applies in every folder."""
    base = os.environ.get("CLAUDE_CONFIG_DIR")
    return (Path(base) if base else Path.home() / ".claude") / "settings.json"


def antigravity_user_hooks() -> Path:
    """The user's own Antigravity hooks file, which runs in every folder (MAI_GEMINI_DIR for tests)."""
    base = os.environ.get("MAI_GEMINI_DIR")
    return (Path(base) if base else Path.home() / ".gemini") / "config" / "hooks.json"


def _sync_antigravity_user_hook(installation: Installation | None) -> None:
    """The same for Antigravity (Q-030): MAI's one entry while any project has MAI's Antigravity hooks."""
    path, home = antigravity_user_hooks(), installation.home if installation else mai_home()
    try:
        wanted = any("antigravity" in platforms for _, platforms in configured_projects(home))
        if (wanted and installation is None) or (not wanted and (not path.exists() or unknown_projects(home))):
            return  # a project whose record is damaged may still need the entry
        command = f"{_no_spaces(_python())} -I {_no_spaces(installation.entry)} outside antigravity" if wanted else None
        _write_antigravity(path, command, user_level=True)
    except (InstallationError, OSError) as exc:
        print(f"MAI could not update {path}, so an Antigravity conversation opened inside a project folder "
              f"is not told that MAI is not active there: {exc}", file=sys.stderr)


def sync_user_hook(installation: Installation | None = None) -> None:
    """Each app's user-level notice entry; a fault in one never stops the other or the caller.

    Without a readable installation an entry that no project needs is still removed; no other is written.
    """
    if installation is None:
        try:
            installation = Installation.load()
        except InstallationError:
            pass
    for sync in (_sync_antigravity_user_hook, _sync_claude_user_hook):
        try:
            sync(installation)
        except Exception as exc:  # the notice is a convenience: install and removal go on
            print(f"MAI could not update the user-level notice ({sync.__name__}): {exc!r}", file=sys.stderr)


def _sync_claude_user_hook(installation: Installation | None) -> None:
    """Keep MAI's one user-level hook while any project has MAI's Claude hooks, and only then.

    Claude does not load a project's hooks in a conversation opened in a folder inside it, but it
    runs the user's own hooks everywhere (checked 2026-12-22). Only MAI's own entry is changed; a
    damaged file is left alone, and then only the notice is missing.
    """
    path, home = claude_user_settings(), installation.home if installation else mai_home()
    try:
        wanted = any("claude-code" in platforms for _, platforms in configured_projects(home))
        if (wanted and installation is None) or (not wanted and (not path.exists() or unknown_projects(home))):
            return  # a project whose record is damaged may still need the entry
        data = _read_config(path)
        hooks = data.get("hooks") or {}
        current = hooks.get("SessionStart") or []
        entries = _strip_mai(current)
        mine = [entry for entry in current if entry not in entries]
        wanted_entries = []
        if wanted:
            command = f"{_no_spaces(_python())} -I {_no_spaces(installation.entry)} outside claude-code"
            wanted_entries = [{"matcher": "startup|resume|clear",
                               "hooks": [{"type": "command", "command": command, "timeout": 30}]}]
        if mine == wanted_entries:
            return  # only MAI's own entry is compared: the rest of the file is left as it is
        entries += wanted_entries
        hooks = data.setdefault("hooks", hooks)
        if entries:
            hooks["SessionStart"] = entries
        else:
            hooks.pop("SessionStart", None)
            if not hooks:
                data.pop("hooks", None)
        _write_whole(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    except (InstallationError, OSError) as exc:
        print(f"MAI could not update {path}, so a conversation opened inside a project folder is not "
              f"told that MAI is not active there: {exc}", file=sys.stderr)


def run_outside(platform: str, raw: bytes) -> dict[str, Any]:
    """The user-level hook (R3): a notice when a conversation opens in a folder inside a project.

    It runs in every Claude conversation on this computer, so it only reads and stays silent
    anywhere else and on any error. It never blocks anything.
    """
    try:
        adapter = ADAPTERS.get(platform)
        if platform not in {"claude-code", "antigravity"} or adapter is None:
            return {}
        payload = adapter.translate(json.loads(raw.decode("utf-8") or "{}"))
        if not isinstance(payload, dict) or payload.get("hook_event_name") != "SessionStart":
            return {}
        cwd = payload.get("cwd")
        if not isinstance(cwd, str) or not cwd:
            return {}
        if platform in hooked_platforms(Path(cwd)):
            return {}  # the folder has MAI's hooks itself (the project, or a copy of its settings)
        installation = Installation.load()
        root = _containing_project(installation, cwd)
        if root is None or Path(cwd).resolve() == root or platform not in hooked_platforms(root):
            return {}  # in the project folder itself the project's own hooks run
        from .rules_page import system_language
        from .settings import load_settings
        language = load_settings(installation.home)["language"]
        language = language if language in OUTSIDE_TEXT else system_language()
        context = (f"MAI notice: this conversation was opened in {cwd}, a folder inside the MAI project {root}. "
                   f"{'Antigravity' if platform == 'antigravity' else 'Claude'} does not load the project's "
                   "hooks here, so MAI is not active: no methodology, no "
                   "approvals, no checks. At the start of your first reply, tell the user this in one short "
                   "line in their language, and that to work with MAI they open a new conversation in "
                   f"{root}.")
        shown = OUTSIDE_TEXT[language].format(root)
        answer = {"systemMessage": shown.replace("Claude", "Antigravity") if platform == "antigravity" else shown,
                  "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": context}}
        # Antigravity has no line for the user: only the assistant's first reply carries the notice.
        if platform == "antigravity":
            return adapter(checkpoint_command="").finalize("session_start", answer, ok=False)
        return answer
    except Exception as exc:  # never disturb a conversation outside MAI
        _log_error(f"outside {platform}: {exc!r}")
        return {}


def _containing_project(installation: Installation, cwd: str) -> Path | None:
    """The registered project that holds cwd, read only (find_project may repair a record)."""
    projects = installation.home / "projects"
    if not projects.is_dir():
        return None
    here = canonical_path(cwd, strict=True)
    best = None
    for entry in projects.iterdir():
        try:
            value = read_project(entry)
        except OSError:
            continue
        root = value.get("project_root") if isinstance(value, dict) else None
        if isinstance(root, str) and (here == root or here.startswith(root.rstrip("\\/") + os.sep)):
            if best is None or len(root) > len(best):
                best = root
    return Path(best).resolve() if best else None


def hook_state(path: Path, *, antigravity: bool = False) -> str:
    """Whether an app's settings file runs MAI: "on", "off" or "unreadable".

    Only the hooks count: the name of MAI's program elsewhere, such as in a permission, does not run it.
    A file that is not valid JSON but names the program counts as "on", because nobody can tell.
    """
    try:
        # Without the zero bytes, the name is also found in a UTF-16 file.
        text = path.read_bytes().replace(b"\0", b"").decode("utf-8-sig", "replace")
    except (FileNotFoundError, NotADirectoryError):
        return "off"
    except OSError:
        return "unreadable"
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            text = json.dumps(data if antigravity else data.get("hooks"), ensure_ascii=False)
    except (ValueError, RecursionError):
        pass
    return "on" if HOOK_MARKER in text else "off"


def project_platforms(project: Path, state: str) -> list[str]:
    """The apps whose settings file in this project is in this state (see hook_state)."""
    return [name for name in ADAPTERS
            if hook_state(_config_path(name, project), antigravity=name == "antigravity") == state]


def hooked_platforms(project: Path) -> list[str]:
    """The apps in which MAI is active for this project."""
    return project_platforms(project, "on")


def user_hooks_left() -> list[Path]:
    """The apps' user-level settings files that still run MAI, or cannot be read."""
    return [path for path, antigravity in ((claude_user_settings(), False), (antigravity_user_hooks(), True))
            if hook_state(path, antigravity=antigravity) != "off"]


def configured_projects(home: Path) -> list[tuple[Path, list[str]]]:
    """Registered projects that still have MAI's hooks, with their platforms."""
    found = []
    for entry in sorted((home / "projects").glob("*/project.json")):
        try:
            root = project_root_of(entry.parent)
        except OSError:
            continue
        if root is None:
            continue
        platforms = hooked_platforms(root)
        if platforms:
            found.append((root, platforms))
    return found


def unreadable_projects(home: Path) -> list[tuple[Path, list[str]]]:
    """Registered projects with an app's settings file that cannot be read now, with those apps."""
    found = []
    for entry in sorted((home / "projects").glob("*/project.json")):
        try:
            root = project_root_of(entry.parent)
        except OSError:
            continue
        if root is not None and (platforms := project_platforms(root, "unreadable")):
            found.append((root, platforms))
    return found


def disconnected_projects(home: Path) -> list[Path]:
    """Registered projects on a drive that is not connected now: MAI may still be active there."""
    found = []
    for entry in sorted((home / "projects").glob("*/project.json")):
        try:
            root = project_root_of(entry.parent)
            if root is not None and root.anchor and not Path(root.anchor).exists():
                found.append(root)
        except OSError:
            continue
    return found


def unknown_projects(home: Path) -> list[Path]:
    """Records that do not say which project they belong to, so MAI may still be active there."""
    found = []
    for folder in sorted((home / "projects").glob("*/")):
        try:
            if any(folder.iterdir()) and project_root_of(folder) is None:
                found.append(folder)
        except OSError:
            found.append(folder)
    return found


def install_app(methodology: Path | None = None) -> Installation:
    """Install or update MAI itself from this package, and renew it in the projects where it is active."""
    package_dir = Path(__file__).resolve().parent
    _no_spaces(_python())
    installation = install_runtime(package_dir=package_dir,
                                   methodology_dir=methodology or package_dir.parents[1] / "Methodology")
    # An upgrade replaces the methodology store: re-bind every registered project.
    for entry in sorted((installation.home / "projects").glob("*/project.json")):
        try:  # one project must not stop the update of MAI and of the others
            root = project_root_of(entry.parent)
            if root is None:
                print(f"MAI's record of one project is damaged: {entry.parent}\nMAI makes it again in the next "
                      "conversation in that project. If MAI does not react there, add the project again in the MAI "
                      "window.", file=sys.stderr)
            elif root.is_dir():
                register_project(installation, root)
        except (OSError, ValueError) as exc:
            print(f"MAI's record of one project could not be renewed: {entry.parent} ({exc}). Run this again.",
                  file=sys.stderr)
    # Python may have moved since a project was added; its hooks would fail without a word.
    for root, platforms in configured_projects(installation.home):
        for platform in platforms:
            try:
                write_hook_config(platform, root, _command(installation, platform))
            except (InstallationError, OSError) as exc:
                print(f"MAI could not be renewed in {root}: {exc}", file=sys.stderr)
    sync_user_hook(installation)
    return installation


def enable_project(installation: Installation, platforms: list[str], project: Path,
                   protect: list[str] | None = None) -> tuple[str, list[Path]]:
    """Make MAI active in a project; nothing changes when one of its settings files is damaged."""
    for platform in platforms:
        (_read_antigravity if platform == "antigravity" else _read_config)(_config_path(platform, project))
    project_id = register_project(installation, project, protected_paths=protect)
    written = [write_hook_config(p, project, _command(installation, p)) for p in platforms]
    sync_user_hook(installation)
    return project_id, written


# ----------------------------------------------------------------- commands
def cmd_install(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    if not project.is_dir():
        print(f"Project folder not found: {project}", file=sys.stderr)
        return 2
    try:
        (_read_antigravity if args.platform == "antigravity" else _read_config)(
            _config_path(args.platform, project))  # validate before changing anything
        installation = install_app(Path(args.methodology).resolve() if args.methodology else None)
        project_id, (config,) = enable_project(installation, [args.platform], project, args.protect)
    except InstallationError as exc:
        print(f"MAI install failed: {exc}", file=sys.stderr)
        return 2
    print(f"MAI {__version__} is installed for {project}.")
    print("What changes for you: nothing in your normal work. MAI gives the assistant the")
    print("methodology at the start of each session, asks you before protected actions")
    print("(push, merge, publish) - approve with a line 'MAI approve push' - and makes sure")
    print("the assistant records how it verified its work before it finishes.")
    print(f"Project id: {project_id}; hooks: {config}")
    if args.platform == "claude-code":
        print("Start a new Claude Code session in exactly this folder, not in a folder inside it "
              "(trust the folder when asked).")
    elif args.platform == "antigravity":
        print("Start a new Antigravity (agy) conversation in exactly this folder, not in a folder inside "
              "it, and trust the folder when asked. The assistant's first reply says that MAI is active; "
              "if it does not, MAI is not running there.")
    else:
        print("In Codex, open a new conversation in this folder, write /hooks and approve MAI's hooks. "
              "MAI does not work there until you do.")
    return 0


def cmd_uninstall(args: argparse.Namespace) -> int:
    try:
        path = write_hook_config(args.platform, Path(args.project).resolve(), None)
    except InstallationError as exc:
        print(f"MAI uninstall failed: {exc}", file=sys.stderr)
        return 2
    sync_user_hook()
    print(f"MAI hooks removed from {path}. Installed files remain in {mai_home()}.")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    try:
        installation = Installation.load()
    except InstallationError as exc:
        print(f"MAI: {exc}.")
        return 1
    print(f"MAI {installation.version} at {installation.home} (installation {installation.installation_id})")
    project = find_project(installation, args.project or os.getcwd())
    if project is None:
        print("This folder is not registered with MAI.")
        return 1
    from .assembly import methodology_context

    project_id, info = project
    context = methodology_context(installation, project_id)
    print(f"Project {project_id}: {info['project_root']}")
    print("Methodology: " + ("verified" if context.text else f"NOT verified ({context.reason.value})"))
    for platform in ADAPTERS:
        path = _config_path(platform, Path(info["project_root"]))
        configured = path.exists() and HOOK_MARKER in path.read_text(encoding="utf-8")
        print(f"Hooks for {platform}: {'configured' if configured else 'not configured'}")
    from .assembly import rule_files
    from .core.rules import load_rules

    files = [f for f in rule_files(installation, Path(info["project_root"])) if f.exists()]
    try:
        count = len(load_rules(files).ids()) if files else 0
        print(f"Rules: {count} from " + (", ".join(str(f) for f in files) if files else "no rule file"))
    except Exception as exc:  # a broken rule file must not hide the rest of the status
        print(f"Rules: NOT loaded ({exc})")
    print("Every conversation in this project folder follows these same rules.")
    evidence = installation.project_dir(project_id) / "state" / "evidence.jsonl"
    last = None
    if evidence.exists():
        for line in evidence.read_text(encoding="utf-8").splitlines():
            record = json.loads(line)
            if str(record.get("event", "")).startswith("hook."):
                last = record
    if last is None:
        print("Enforcement: no hook has run yet - MAI is not yet active in a live session.")
    else:
        print(f"Last hook: {last['event']} from {last.get('platform')} (state v{last.get('state_version')})")
    return 0


def cmd_checkpoint(args: argparse.Namespace) -> int:
    summary = " ".join(args.summary).strip()
    if not summary:
        print("Give a short summary of what changed and how it was verified.", file=sys.stderr)
        return 2
    print(f"MAI completion checkpoint: {summary}")
    return 0


def cmd_summary(args: argparse.Namespace) -> int:
    text = " ".join(args.summary).strip()
    if not text:
        print("Give the conversation summary text.", file=sys.stderr)
        return 2
    print("MAI conversation summary sent to MAI (the hook records it; if MAI denied the command, it was not saved).")
    return 0


def cmd_type1(args: argparse.Namespace) -> int:
    if not " ".join(args.file).strip():
        print("Give the path of the Type 1 assessment file.", file=sys.stderr)
        return 2
    print("MAI Type 1 assessment saved (recorded by the hook).")
    return 0


def cmd_type2(args: argparse.Namespace) -> int:
    """List pending Type 2 assessments, or prepare a frozen package for an independent assessor."""
    import hashlib
    import shutil

    installation = Installation.load()
    project = find_project(installation, str(Path(args.project or Path.cwd()).resolve()))
    if project is None:
        print("This folder is not a MAI project.", file=sys.stderr)
        return 2
    project_id = project[0]
    project_dir = installation.project_dir(project_id)
    snapshot = project_dir / "state" / "state.json"
    try:
        state = json.loads(snapshot.read_text(encoding="utf-8")).get("state") or {}
    except (OSError, ValueError):
        state = {}
    pending = list((state.get("strategy_state") or {}).get("type2_pending") or [])
    if args.action == "record":
        return _type2_record(installation, project_id, project_dir, pending, args.report)
    if args.action != "prepare":
        if not pending:
            print("No Type 2 assessment is pending.")
        for index, item in enumerate(pending, 1):
            ready = (_type2_package(project_dir, item) / "type2-report.md").is_file()
            print(f"{index}. Type 1 {item['type1']} ({item['at']}); transcript: "
                  f"{item.get('transcript_path') or 'not available'}"
                  + ("; report written - record it with: type2 record" if ready else ""))
        return 0
    if not pending:
        print("No Type 2 assessment is pending.")
        return 0
    item = pending[-1]
    package = _type2_package(project_dir, item)
    package.mkdir(parents=True, exist_ok=True)
    lines = [f"# Type 2 package - {item['type1']}", ""]
    transcript = Path(item.get("transcript_path") or "")
    if transcript.is_file():
        copy = package / ("transcript" + transcript.suffix)
        shutil.copyfile(transcript, copy)  # the original is never modified
        digest = hashlib.sha256(copy.read_bytes()).hexdigest()
        lines += [f"- Source transcript: `{transcript}`", f"- Frozen copy: `{copy.name}`", f"- SHA-256: `{digest}`"]
    else:
        lines += ["- Transcript: **not available** from the platform; supply the export before assessing (pending_export)."]
    from .assembly import _template
    template = _template(installation, "Type-2-")
    if template is not None:
        shutil.copyfile(template, package / template.name)
        lines.append(f"- Frozen template: `{template.name}`")
    lines += ["", "## Assessor brief", "",
              "Assess the conversation in the frozen transcript with the frozen Type 2 template, in a "
              "separate context. Do not read the Type 1 assessment before finishing (independence, "
              "PM-001-LC06). Type 2 does not authorize normative change; recommendations follow LLM07/PM-000.",
              "", "Write the report as `type2-report.md` in this folder."]
    (package / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Type 2 package ready: {package}")
    print("Open a separate conversation in that folder and ask it to follow README.md.")
    return 0


def _type2_package(project_dir: Path, item: dict) -> Path:
    return project_dir / "type2" / item["type1"].replace("-type1.md", "")


def _type2_record(installation, project_id: str, project_dir: Path, pending: list,
                  report_arg: str | None) -> int:
    """Record a finished Type 2 report: keep a copy with its hash and clear the pending item.

    The user runs this (from inside a session it needs 'MAI approve config'), so an
    assistant cannot mark its own conversation as independently assessed.
    """
    import hashlib
    from .core.state import ProjectStateStore

    if not pending:
        print("No Type 2 assessment is pending.")
        return 0
    if report_arg:
        report = Path(report_arg).resolve()
        item = next((i for i in pending if _type2_package(project_dir, i) == report.parent), pending[-1])
    else:
        item = next((i for i in reversed(pending)
                     if (_type2_package(project_dir, i) / "type2-report.md").is_file()), None)
        if item is None:
            print("No Type 2 report found. Write it as type2-report.md in the package folder "
                  "(mai_cli.py type2 prepare), or give its path.", file=sys.stderr)
            return 2
        report = _type2_package(project_dir, item) / "type2-report.md"
    try:
        text = report.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        print(f"Cannot read the Type 2 report {report}: {exc}", file=sys.stderr)
        return 2
    if not text.strip():
        print(f"The Type 2 report {report} is empty.", file=sys.stderr)
        return 2
    target = project_dir / "assessments" / item["type1"].replace("-type1.md", "-type2.md")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    store = ProjectStateStore(project_dir / "state", project_id)
    with store.transaction() as state:
        strategy = state.setdefault("strategy_state", {})
        strategy["type2_pending"] = [i for i in strategy.get("type2_pending") or []
                                     if i.get("type1") != item["type1"]]
        store.commit(state, {"event": "type2_recorded", "type1": item["type1"],
                             "file": target.name, "sha256": digest, "source": str(report)})
    print(f"Type 2 report recorded: {target}")
    print(f"SHA-256: {digest}")
    print("Its recommendations do not change the methodology by themselves; act on them through "
          "the normal change process (LLM07 / PM-000) if you decide to.")
    return 0


def cmd_settings(args: argparse.Namespace) -> int:
    from .settings import ENDINGS, LANGUAGES, SUMMARY_MODES, load_settings, save_settings

    home = mai_home()
    values = load_settings(home)
    options = {
        "summary": (SUMMARY_MODES, "Summary at the end of a conversation",
                    {"ask": "ask me at the end of each conversation",
                     "always": "always write (yes)", "never": "never write (no)"}),
        "ending": (ENDINGS, "What the summary contains",
                   {"both": "feedback on the work by the method, and a summary",
                    "feedback": "feedback on the work by the method", "summary": "a summary"}),
        "language": (LANGUAGES, "Language of MAI's messages to you",
                     {"auto": "the language of my latest message (Hebrew or English)",
                      "he": "always Hebrew", "en": "always English"}),
    }
    if args.name is None:
        print("MAI settings")
        names = list(options)
        for index, name in enumerate(names, 1):
            choices, title, labels = options[name]
            print(f"  {index}. {title}: {values[name]} - {labels[values[name]]}")
        try:
            pick = input(f"Which setting to change, 1-{len(names)} (Enter: none): ").strip()
            if not pick:
                return 0
            if pick not in {str(i) for i in range(1, len(names) + 1)}:
                print("No change.")
                return 2
            name = names[int(pick) - 1]
            choices, title, labels = options[name]
            for index, value in enumerate(choices, 1):
                print(f"    {index}. {value} - {labels[value]}")
            choice = input(f"Choose 1-{len(choices)} (Enter keeps the current value): ").strip()
        except EOFError:
            return 0
        if not choice:
            return 0
        if choice not in {str(i) for i in range(1, len(choices) + 1)}:
            print("No change.")
            return 2
        values[name] = choices[int(choice) - 1]
    else:
        if args.name not in options or args.value not in options[args.name][0]:
            print("Usage: settings summary " + "|".join(SUMMARY_MODES)
                  + "  or  settings ending " + "|".join(ENDINGS) + "  or  settings language " + "|".join(LANGUAGES), file=sys.stderr)
            return 2
        name = args.name
        values[name] = args.value
    save_settings(home, values)
    choices, title, labels = options[name]
    print(f"{title}: {values[name]} - {labels[values[name]]}")
    return 0


def cmd_window(args: argparse.Namespace) -> int:
    from .window.server import run

    return run(show=not args.no_open)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mai")
    sub = parser.add_subparsers(dest="command", required=True)
    hook = sub.add_parser("hook")
    hook.add_argument("platform", choices=sorted(ADAPTERS))
    outside = sub.add_parser("outside")
    outside.add_argument("platform")
    install = sub.add_parser("install")
    install.add_argument("--platform", choices=sorted(ADAPTERS), default="claude-code")
    install.add_argument("--project", required=True)
    install.add_argument("--methodology")
    install.add_argument("--protect", nargs="*", default=[])
    uninstall = sub.add_parser("uninstall")
    uninstall.add_argument("--platform", choices=sorted(ADAPTERS), default="claude-code")
    uninstall.add_argument("--project", required=True)
    status = sub.add_parser("status")
    status.add_argument("--project")
    checkpoint = sub.add_parser("checkpoint")
    checkpoint.add_argument("summary", nargs="*")
    summary = sub.add_parser("summary")
    summary.add_argument("summary", nargs="*")
    type1 = sub.add_parser("type1")
    type1.add_argument("file", nargs="*")
    type2 = sub.add_parser("type2")
    type2.add_argument("action", nargs="?", choices=["list", "prepare", "record"], default="list")
    type2.add_argument("report", nargs="?", help="record: path of the report (default: type2-report.md in the package)")
    type2.add_argument("--project")
    settings = sub.add_parser("settings")
    settings.add_argument("name", nargs="?")
    settings.add_argument("value", nargs="?")
    window = sub.add_parser("window")
    window.add_argument("--no-open", action="store_true", help="print the address instead of opening the window")
    args = parser.parse_args(argv)
    if args.command != "hook":
        _utf8_text_output()
    if args.command == "hook":
        _write_stdout(run_hook(args.platform, sys.stdin.buffer.read()))
        return 0
    if args.command == "outside":
        _write_stdout(run_outside(args.platform, sys.stdin.buffer.read()))
        return 0
    return {"install": cmd_install, "uninstall": cmd_uninstall, "status": cmd_status,
            "checkpoint": cmd_checkpoint, "summary": cmd_summary,
            "settings": cmd_settings, "window": cmd_window, "type1": cmd_type1, "type2": cmd_type2}[args.command](args)
