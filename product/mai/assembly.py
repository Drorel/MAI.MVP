"""Build a MemRuntime for one project from the installation on disk."""
from __future__ import annotations

import hashlib
import re
import time
import uuid
import os
import shutil
from pathlib import Path
from typing import Any

from .core.rules import load_rules
from .core.runtime import RULE_REMOVED, removed_rule_text
from .settings import load_builtin_off, load_settings
from .core.atomic_fs import replace_atomic
from .core.authority import AuthorityService
from .core.binding import BindingFailure, MethodologyRuntime
from .core.contracts import Reason
from .core.external_action import ExternalActionGuard, ProtectedResourcePolicy
from .core.normalizer import ShellGitNormalizer
from .core.runtime import MemRuntime, MethodologyContext, own_cut
from .core.state import ProjectStateStore
from .core.strategies import CompletionStrategy
from .installation import STORE_RESOLVER, Installation, InstallationError

CONTEXT_LIMIT = 8_000  # Claude caps SessionStart context at 10,000 chars; the rest is for continuity.
CORRECTION_BOUND = 2
# Hook configuration that would let the agent switch MAI off (project level),
# plus user-level and managed settings. Changing these needs "MAI approve config".
# MAI's own files (the project's .mai folder and MAI's folder) are banned outright (O3).
DEFAULT_PROTECTED = (".claude/settings.json", ".claude/settings.local.json", ".codex/hooks.json",
                     ".agents/hooks.json")


def _user_level_protected() -> tuple[list[str], list[str]]:
    home = Path.home()
    paths = [str(home / ".claude" / "settings.json"), str(home / ".claude" / "settings.local.json"),
             str(home / ".codex" / "hooks.json"), str(home / ".codex" / "config.toml"),
             str(home / ".gemini" / "config" / "hooks.json"), str(home / ".gemini" / "config" / "config.json"),
             str(home / ".gemini" / "settings.json")]
    config_dir = os.environ.get("CLAUDE_CONFIG_DIR")
    if config_dir:  # Claude then reads the user's settings from there
        paths += [str(Path(config_dir) / "settings.json"), str(Path(config_dir) / "settings.local.json")]
    roots = [r"C:\Program Files\ClaudeCode", r"C:\ProgramData\ClaudeCode"]
    return paths, roots


def python_command() -> str:
    """The Python that MAI brought, else "python" where that runs, else the one that runs MAI's hooks.

    The Windows launcher (py) alone, or the Microsoft Store placeholder called
    python.exe, would make the assistant's checkpoint command fail; so could a
    "python" on PATH that is too old for MAI when MAI brought its own (v0.3.3).
    """
    from .cli import _no_spaces, _python
    from .installation import mai_home
    if _python().resolve().parent.parent == mai_home().resolve() / "python":  # hooks may name the 8.3 short form
        try:
            return _no_spaces(_python())
        except InstallationError:
            pass
    found = shutil.which("python")
    if found and "windowsapps" not in found.lower():
        return "python"
    try:
        return _no_spaces(_python())
    except InstallationError:
        return "python"


def checkpoint_command(installation: Installation) -> str:
    return (f'{python_command()} "{installation.entry.as_posix()}" checkpoint '
            '"<what changed and how you verified it>"')


def _template(installation: Installation, prefix: str) -> Path | None:
    """The installed (verified) methodology template whose file name starts with prefix."""
    def version(path: Path) -> tuple[int, ...]:
        match = re.search(r"_v(\d+(?:\.\d+)*)\.md$", path.name)
        return tuple(int(n) for n in match.group(1).split(".")) if match else ()
    found = sorted(installation.store_root.rglob(f"{prefix}*.md"), key=version)
    return found[-1] if found else None


DIGEST_DIR = Path(__file__).resolve().parent / "digests"


def approved_digest(primary: Path, digest_dir: Path = DIGEST_DIR) -> str | None:
    """The Owner-approved digest of this exact PM-001 text (D-OWN-12), or None.

    Each digest file starts with "sha256: <hash of the PM-001 it summarizes>" and
    "approved: <the Owner's approval>", then "---". A digest still marked "pending" is skipped.
    A digest is given only when the installed PM-001 has that hash, so a changed PM-001
    never gets a stale summary.
    """
    try:
        # Hash LF text: Git may check PM-001 out with CRLF line endings on Windows.
        actual = hashlib.sha256(primary.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        candidates = sorted(digest_dir.glob("*.md"))
    except OSError:
        return None
    for path in candidates:
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        head, sep, body = text.partition("\n---\n")
        if not sep:
            continue
        fields = dict(line.split(":", 1) for line in head.splitlines() if ":" in line)
        approved = fields.get("approved", "").strip().lower()
        if not approved or approved.startswith("pending"):
            continue  # a Review Candidate is never given as the approved digest
        if fields.get("sha256", "").strip().lower() == actual:
            return body.strip()
    return None


# The user's own version of the digest (v0.6.0). MAI's file, so the assistant cannot change it; the user
# changes it in the MAI window. The original is never touched, and PM-001 itself stays as installed.
DIGEST_LIMIT = 4_500  # characters: a longer one would be cut at the start of a conversation
OWN_NOTE = ("The user changed this summary of the working method. Where it differs from PM-001 or from anything else "
            "MAI says about the method, follow the user's version.")


def hebrew(primary: Path, digest: bool, digest_dir: Path = DIGEST_DIR) -> str:
    """MAI's Hebrew translation of the installed PM-001 or of its digest, for reading; "" when there is none."""
    version = re.search(r"_(v\d+)-", primary.name)
    if version is None or approved_digest(primary, digest_dir) is None:  # a changed PM-001: not its translation
        return ""
    try:
        text = (digest_dir / "he" / f"PM-001-{'Digest-' if digest else ''}{version.group(1)}-he.md").read_text(encoding="utf-8")
    except OSError:
        return ""
    return text.split("\n---\n", 1)[-1].strip() if digest else text


def own_digest_path(home: Path) -> Path:
    """Text that the assistant can also read: "date:" and "base:", then "---", then the user's digest."""
    return home / "methodology-digest.md"


def _text_id(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def own_digest(home: Path) -> dict[str, str] | None:
    """{"text", "date", "base"}; base is the ID of the original that the user started from."""
    try:
        head, sep, text = own_digest_path(home).read_text(encoding="utf-8-sig").partition("\n---\n")
    except (OSError, ValueError):
        return None
    fields = {name: value.strip() for name, colon, value in (line.partition(":") for line in head.splitlines()) if colon}
    if not sep or not text.strip() or not {"date", "base"} <= set(fields):
        return None
    return {"text": text.strip(), "date": fields["date"], "base": fields["base"]}


def save_own_digest(home: Path, text: str, original: str) -> None:
    path = own_digest_path(home)
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        temporary.write_text(f"date: {time.strftime('%Y-%m-%d')}\nbase: {_text_id(original)}\n---\n{text}\n",
                             encoding="utf-8", newline="\n")
        replace_atomic(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def digest_text(home: Path, primary: Path) -> str | None:
    """What the assistant gets: the user's own version, else the approved digest of the installed PM-001."""
    own = own_digest(home)
    return f"{OWN_NOTE}\n\n{own['text'].strip()}" if own else approved_digest(primary)


def methodology_context(installation: Installation, project_id: str,
                        off: frozenset[str] = frozenset(),
                        rule_approvals: frozenset[str] = frozenset()) -> MethodologyContext:
    """The session-start text. A removed built-in rule (O2) is said to be removed, never asked for;
    rule_approvals are the approval words ("push", "publish") that the user's own rules still ask for."""
    runtime = MethodologyRuntime({STORE_RESOLVER: str(installation.store_root)})
    try:
        binding, manifest, root, digest = runtime.resolve(
            binding_path=str(installation.project_dir(project_id) / "binding.json"),
            project_id=project_id,
            installation_id=installation.installation_id,
        )
    except BindingFailure as failure:
        return MethodologyContext(None, failure.reason)
    except (OSError, KeyError, TypeError, ValueError):
        return MethodologyContext(None, Reason.GOVERNED_STARTUP_BLOCKED)
    lines = [
        "MAI (Methodology And I) is active for this project.",
        f"Methodology baseline {binding['baseline_id']} is installed and verified "
        f"(manifest {binding['manifest_id']}).",
        "",
        "Work under this methodology. " + ("Read the documents relevant to the task before substantive work. "
                                           if "methodology" not in off else "")
        + f"They are in {(root / 'methodology').resolve()}:",
    ]
    inline: list[str] = []
    primary: Path | None = None
    for artifact in manifest["artifacts"]:
        path = (root / artifact["path"]).resolve()
        # Relative names keep room for the digest under the platform's context limit.
        lines.append(f"- {artifact['role']}: {artifact['path'].removeprefix('methodology/')}")
        if artifact["role"] == "context":
            inline.append(path.read_text(encoding="utf-8"))
        if path.name.startswith("PM-001-"):
            primary = path
    lines.append("The baseline also names an operating profile and MAI-LOC-001. They describe only MAI's own "
                 "project, are not installed, and do not apply here. If this project has no profile of its own, "
                 "continue without one.")
    primary_lines = 0
    if primary is not None:
        primary_lines = len(primary.read_text(encoding="utf-8").splitlines())
        if "methodology" not in off:
            lines += ["", f"MAI requires you to read PM-001 in full ({primary_lines} lines) in this "
                      f"conversation before you change anything or finish your first reply: {primary}"]
    outgoing = ("" if "outgoing" not in off or not {"push", "publish"} & set(rule_approvals)
                else "pushes or publishing that the user's own rules name, ")
    outgoing = "git push, PR merge, release, publish, and " if "outgoing" not in off else outgoing
    words = ([] if "outgoing" in off else ["push", "publish"]) + sorted(
        {"push", "publish"} & set(rule_approvals) if "outgoing" in off else set())
    words += ["write", "config (hook settings)"]
    lines += [
        "",
        "MAI enforcement in this project:",
        "- MAI's own files are off-limits: never change or delete anything in this project's .mai "
        "folder or in MAI's folder, and do not run MAI's install, uninstall, settings or window "
        "commands. No approval opens this. The user changes rules and settings in the MAI window.",
        f"- Protected actions ({outgoing}edits to protected paths and to the app's hook settings) "
        "are denied unless the user approves them in their own message for "
        "this turn, by writing on its own line: " + " | ".join(f"MAI approve {w}" for w in words)
        + ". Each approval covers one action. Never write that phrase yourself; ask the user.",
        "- MAI's notices to you are in English. When you tell the user about them, use the "
        "user's language.",
    ]
    for rule in RULE_REMOVED:
        if rule in off:
            lines.append(f"- The user removed {removed_rule_text(rule, rule_approvals)}.")
    if "checkpoint" not in off:
        lines += [
            "- Before you finish a turn in which you changed files or committed, verify the change "
            "and record a completion checkpoint by running:",
            f"  {checkpoint_command(installation)}",
        ]
    summary = digest_text(installation.home, primary) if primary is not None else None
    if summary:
        # After the enforcement block, so a tight context budget cuts the digest, not the rules.
        lines += ["", summary]
    text = "\n".join(lines)
    for body in inline:
        room = CONTEXT_LIMIT - len(text) - 2
        if room <= 200:
            break
        text += "\n\n" + (body if len(body) <= room else body[: room - 40] + "\n[truncated by MAI]")
    own = str(own_digest_path(installation.home)) if own_digest(installation.home) else None
    if own and len(text) > CONTEXT_LIMIT:  # the window keeps the limit, an edit of the file itself does not
        text = text[:CONTEXT_LIMIT - len(own_cut(own))] + own_cut(own)
    return MethodologyContext(text[:CONTEXT_LIMIT], Reason.ALLOWED, digest,
                              str(primary) if primary else None, primary_lines, own)


def _rule_approvals(files: list[Path]) -> frozenset[str]:
    """The approval words the user's own rules ask for (approve:push -> "push")."""
    try:
        return frozenset(r.action.split(":", 1)[1] for r in load_rules(files).rules
                         if r.action.startswith("approve:"))
    except Exception:  # noqa: BLE001 - a broken rule file is reported elsewhere
        return frozenset()


def rule_files(installation: Installation, root: Path) -> list[Path]:
    """User-wide rules first, then the project's. One project's rules apply to all its conversations (D-OWN-10)."""
    return [installation.home / "rules.json", installation.home / "Project-Rules.md",
            root / ".mai" / "rules.json", root / ".mai" / "Project-Rules.md"]


def protected_policy(critical_paths: list[str], project_paths: list[str],
                     critical_roots: list[str]) -> ProtectedResourcePolicy:
    """The hook settings and the --protect paths. A protected folder covers every file in it (v0.4.1)."""
    folders = [p for p in project_paths if Path(p).is_dir()]
    files = [p for p in project_paths if p not in folders]
    return ProtectedResourcePolicy.from_paths(critical_paths + files, roots=[*critical_roots, *folders])


def build_runtime(installation: Installation, project_id: str, project: dict[str, Any]) -> MemRuntime:
    store = ProjectStateStore(installation.project_dir(project_id) / "state", project_id)
    store.reconcile()
    authority = AuthorityService(store, digest_key=installation.digest_key)
    root = Path(project["project_root"])
    user_paths, managed_roots = _user_level_protected()
    critical_paths = [str(root / p) for p in DEFAULT_PROTECTED] + user_paths
    mai_roots = [str(installation.home), str(root / ".mai")]
    critical_roots = [*mai_roots, *managed_roots]
    project_paths = [str(root / p) if not Path(p).is_absolute() else p
                     for p in project.get("protected_paths", [])]
    policy = protected_policy(critical_paths, project_paths, critical_roots)
    critical = ProtectedResourcePolicy.from_paths(critical_paths, roots=critical_roots)
    files = rule_files(installation, root)
    off = lambda: load_builtin_off(installation.home, project_id)  # noqa: E731
    return MemRuntime(
        summaries_dir=installation.project_dir(project_id) / "summaries",
        assessments_dir=installation.project_dir(project_id) / "assessments",
        type1_template=_template(installation, "Type-1-"),
        type1_command=checkpoint_command(installation).replace(
            'checkpoint "<what changed and how you verified it>"', 'type1 "<path of the Type 1 file>"'),
        summary_mode=lambda: load_settings(installation.home)["summary"],
        ending=lambda: load_settings(installation.home)["ending"],
        language=lambda: load_settings(installation.home)["language"],
        summary_command=checkpoint_command(installation).replace(
            'checkpoint "<what changed and how you verified it>"', 'summary "<the summary>"'),
        rules=lambda: load_rules(files),
        project_root=root,
        critical=critical,
        banned=ProtectedResourcePolicy.from_paths([], roots=mai_roots),
        builtin_off=off,
        normalizer=ShellGitNormalizer(mai_paths=(str(installation.home),), mai_entry=str(installation.entry)),
        project_id=project_id,
        authority=authority,
        guard=ExternalActionGuard(policy, authority),
        completion=CompletionStrategy(CORRECTION_BOUND),
        context=lambda _session: methodology_context(installation, project_id, off(), _rule_approvals(files)),
    )
