"""Platform-neutral MAI runtime (MEM core entry point).

One short-lived call per native hook event: no service, no daemon. State and
the hash-chained evidence log live in the per-project store outside the
project tree. The runtime implements the three enforcement strategies:

* methodology context at session start (CTX);
* protected external actions need an explicit, one-use, turn-scoped user
  approval given in the user's own prompt (EXT / FLOW); an approval whose
  command the app itself did not run comes back for the identical command;
* a turn that changed project state must record a completion checkpoint
  before it finishes, with a bounded number of corrections (CONV / C1).
"""
from __future__ import annotations

import hashlib
import os
import subprocess
import re
import time
import uuid
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Callable

from .authority import AuthorityService
from .canonical import parameters_digest
from .contracts import ActionIntent, AuthorityScope, Decision, Outcome, Reason
from .events import CoreEvent, CoreResponse, NativeToolEvent
from .rules import Rule, RuleSet
from .external_action import ExternalActionGuard, ProtectedResourcePolicy, resource_identity
from .normalizer import ShellGitNormalizer, changes_hook_settings, changes_named_files
from .strategies import CompletionStrategy

# Approval classes the user can grant in a prompt, and the intents they cover.
APPROVAL_CLASS = {
    "git.publish": "push",
    "external.publish": "publish",
    "filesystem.write": "write",
    "filesystem.delete": "write",
}
# The whole line (v0.4.1): only space around it and a final full stop. "MAI approve push? no"
# or "MAI approve push tomorrow" approve nothing; the user is told the exact form instead.
APPROVAL_RE = re.compile(
    r"(?im)^[ \t]*MAI[ \t]+(?:approve|אשר|מאשר)[ \t]+(push|publish|write|config)[ \t]*\.?[ \t]*$"
)
# A line that starts like an approval or override but is not one in its exact form.
MAI_COMMAND_LINE_RE = re.compile(r"(?im)^[ \t]*MAI[ \t]+(?:approve|אשר|מאשר|override|עקיפה|עקוף)(?![\w-]).*$")
# Intents that change project state and therefore require a completion
# checkpoint before the turn may finish.
def _nothing_claimed() -> dict:
    """What a turn keeps about calls that MAI let through, in case the app reports that one did not run
    (R17, R18): what each call used, what came back, and the changes since the last checkpoint."""
    return {"claimed": {}, "returned": {}, "returned_overrides": {}, "unchecked": [], "before_change": None}


# Emergency override (MEM-UR-10): explicit, this turn only, with a reason,
# recorded; it waives one rule for this case and never changes the protocol.
CLOSURE_RE = re.compile(r"(?im)^[ \t]*(?:close chat|close session|final closure|סגור שיחה|סגירה סופית)[ \t.!]*$")
# A short message that ends the conversation informally (since v0.2): MAI, not the
# assistant's attention, triggers the summary question. Whole message only, to avoid false hits.
# A bare "done" / "זהו" usually means "this step is done", so it needs a time word ("for today").
_THANKS = r"(?:תודה(?:\s+רבה)?|thanks?(?:\s+(?:you|a\s+lot))?|thx)"
_BYE = (r"(?:להתראות|ביי|יאללה\s+ביי|לילה\s+טוב|נתראה(?:\s+מחר)?|נמשיך\s+מחר|נדבר\s+מחר"
        r"|(?:ok(?:ay)?,?\s+)?bye|good\s*night|see\s+you(?:\s+tomorrow)?|talk\s+tomorrow)")
_WHEN = r"(?:להיום|לבינתיים|for\s+(?:today|now|the\s+day))"
_DONE = (r"(?:(?:אז\s+)?(?:זהו\s*,?\s*)?(?:סיימנו|סיימתי|גמרנו|גמרתי|נסיים|בוא\s+נסיים|נסגור|זהו|די|מספיק)"
         r"|(?:ok(?:ay)?,?\s+)?(?:(?:we|i)(?:'re|'m|\s+are|\s+am)\s+)?(?:done|finished)"
         r"|that'?s\s+(?:all|it)|(?:let'?s\s+)?(?:wrap\s+up|call\s+it\s+a\s+day))")
_ALONE = (r"(?:(?:סיים|סיום|סגור|נסגור|נסיים)\s+(?:את\s+)?(?:ה)?שיחה|בוא\s+נסיים"
          r"|(?:let'?s\s+)?(?:end|close|finish)\s+(?:the\s+|this\s+|our\s+)?(?:chat|conversation|session)"
          r"|let'?s\s+wrap\s+up|let'?s\s+call\s+it\s+a\s+day|we(?:'re|\s+are)\s+done\s+here)")
# Thanks alone does not end a conversation ("done, thanks" after a step); a time word or a goodbye does.
# No nested repetition: each tail word is matched one way only (code review 2026-12-14, backtracking).
END_RE = re.compile(
    rf"(?i)^\W*(?:{_THANKS}\W*)?(?:{_DONE}\W*{_WHEN}|{_DONE}\W*{_BYE}|{_ALONE}|{_BYE})"
    rf"(?:\W+(?:{_THANKS}|{_BYE}))*\W*$")
END_MAX = 80  # an end signal is a short message; longer ones are work requests
TYPE2_RE = re.compile(r"(?im)^\W*Recommended:?\W*(yes|no)\b(?![ \t]*/)")
# The rule ID ends at a space or at the end of the line ("MAI override checkpoint? no" is not one).
OVERRIDE_RE = re.compile(
    r"(?im)^[ \t]*MAI[ \t]+(?:override|עקיפה|עקוף)[ \t]+([A-Za-z][A-Za-z0-9-]*)(?:[ \t]+(.*?))?[ \t]*$")
OVERRIDABLE_RULES = {"checkpoint"}
# What the assistant is told when the user removes or restores a built-in rule (O2, Q-029 B3).
RULE_REMOVED = {
    "outgoing": "MAI's rule that outgoing actions wait for approval: git push, PR merge, release "
                "and publish need no MAI approval line in this project",
    "methodology": "MAI's rule that you read PM-001 before your first change: MAI does not require "
                   "it in this project",
    "checkpoint": "MAI's rule that you record a completion checkpoint after changing files: MAI "
                  "does not require one in this project",
    "summary": "MAI's conversation summary: do not offer or save one unless the user asks",
}


def removed_rule_text(rule: str, rule_approvals: frozenset[str] = frozenset()) -> str:
    """What a removed built-in rule means; one text for the session start and for a change later."""
    text = RULE_REMOVED[rule]
    if rule == "outgoing" and {"push", "publish"} & set(rule_approvals):
        text += " (except where one of the user's own rules asks for one)"
    return text


RULE_RESTORED = {
    "outgoing": "git push, PR merge, release and publish wait again for the user's own line "
                "MAI approve push or MAI approve publish",
    "methodology": "MAI requires reading PM-001 again from the next new conversation",
    "checkpoint": "after changing files, record a completion checkpoint again before you finish",
    "summary": "MAI's conversation summary is offered again when the user ends a conversation",
}
# In-conversation rule (PM-001-LLM04): a checkpoint must say how it was verified.
VERIFICATION_RE = re.compile(
    r"(?i)(verif|test|pass|\bran\b|\brun\b|check|confirm|reproduc|inspect|בדק|בדיק|אומת|נבדק|עבר|הרצ)")
HISTORY_SIZE = 5
# The only shell commands an allow rule may waive (D-OWN-15): a plain push or PR merge /
# release with simple arguments. No quotes, '=', chaining, redirects, `git -c`, or
# options that run local code, so nothing can hide a change to MAI's own files.
_SAFE_ARG = r"(?:\s+(?!--(?:receive-pack|exec|repo)\b)[-\w./:@+^~]+)*"
SIMPLE_PUBLISH_RE = re.compile(
    rf"^\s*(?:git\s+push|gh\s+pr\s+merge|gh\s+release\s+create){_SAFE_ARG}\s*$")
CHANGE_CLASSES = {
    "filesystem.write", "filesystem.delete", "git.local_commit", "git.publish",
    "external.publish",
}
# What makes a turn need a completion checkpoint: changed files or a local commit (Q-031). A push or
# publish alone changes no file here; it still waits for PM-001 like any change (CHANGE_CLASSES).
CHECKPOINT_CLASSES = CHANGE_CLASSES - {"git.publish", "external.publish"}

ContextProvider = Callable[[str], "MethodologyContext"]


@dataclass(frozen=True)
class MethodologyContext:
    text: str | None
    reason: Reason
    artifact_set_digest_sha256: str | None = None
    # The primary methodology document (PM-001) the assistant must read in each
    # conversation (D-EXAM-01 option C), and its line count.
    primary: str | None = None
    primary_lines: int = 0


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


_WHEN_RE = re.compile(r"^[ \t]*-[ \t]*When:[ \t]*(\w+)", re.M | re.I)


def _rule_text(text: str) -> str:
    """The rule's full text, as the rules template promises (v0.4.1), and where MAI checks it.
    Only the session-start limit can cut it, and then the assistant is told where to read the rest."""
    when = _WHEN_RE.search(text)
    where = {"reply": "MAI checks your replies.", "prompt": "MAI reminds you when the user's message matches."
             }.get(when.group(1).lower() if when else "", "")
    return text.strip() + (f"\n({where})" if where else "")


_ACTION_TEXT = {"deny": "MAI blocks matching actions", "warn": "MAI tells the user about matching actions",
                "allow": "matching actions need no MAI approval line"}


def _json_rule_text(rule: Rule) -> str:
    """A rule from rules.json in words, so the assistant knows it too (v0.4.1)."""
    action = _ACTION_TEXT.get(rule.action) or (
        f"matching actions wait for the user's line MAI approve {rule.action.split(':', 1)[1]}"
        if rule.action.startswith("approve:") else rule.action)
    match = "; ".join(part for part in (
        "actions: " + ", ".join(rule.intents) if rule.intents else "",
        "files: " + ", ".join(rule.paths) if rule.paths else "",
        "commands matching: " + ", ".join(c.pattern for c in rule.commands) if rule.commands else "") if part)
    return f"{action} ({match}).{' ' + rule.message if rule.message else ''}"


_SED_RANGE_RE = re.compile(r"\bsed\s+-n\s+['\"]?(\d+)\s*,\s*(\d+)\s*p")
_HEAD_RE = re.compile(r"\bhead\s+(?:-n\s*)?-?(\d+)|-(?:TotalCount|Head|First)\s+(\d+)", re.I)
_TAIL_RE = re.compile(r"\btail\s+(?:-n\s*)?-?(\d+)|-(?:Tail|Last)\s+(\d+)", re.I)
READ_TOOL_DEFAULT_LINES = 2_000  # Claude Code's Read returns at most this many lines without a limit.
_SEGMENT_SPLIT_RE = re.compile(r"&&|\|\||;|\n")
_NOT_A_READ_RE = re.compile(r"\||\)\s*(?:\[|\.(?!read\b))|\blen\(|\bwc\b|measure-object|select-string|\bgrep\b"
                            r"|\.count\b|\.length\b", re.I)
_READER_RE = re.compile(r"(?i)(^|[\s;&|(])(cat|type|get-content|gc|more|less|nl|bat)(?=\s)|open\(")


def _same_file(a: str, b: str) -> bool:
    try:
        return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))
    except (OSError, ValueError):
        return False


def read_ranges(tool: NativeToolEvent, path: str, lines: int) -> list[tuple[int, int]]:
    """Line ranges of ``path`` that this tool call reads (best effort for shell)."""
    if tool.tool == "filesystem.read":
        target = tool.parameters.get("path")
        if not isinstance(target, str) or not _same_file(target, path):
            return []
        try:
            start = max(int(tool.parameters.get("offset") or 1), 1)
            limit = tool.parameters.get("limit")
            count = READ_TOOL_DEFAULT_LINES if limit is None else int(limit)
        except (TypeError, ValueError):
            return []
        if count <= 0:
            return []
        return [(start, min(start + count - 1, lines))]
    if tool.tool != "shell":
        return []
    command = str(tool.parameters.get("command") or "")
    if os.path.basename(path).lower() not in command.lower().replace("\\", "/"):
        return []
    name = os.path.basename(path).lower()
    found: list[tuple[int, int]] = []
    # Credit only a segment that names the file and prints it as it is: no pipe, no counting,
    # searching or indexing of the result (those do not show the text to the assistant).
    for segment in _SEGMENT_SPLIT_RE.split(command):
        if name not in segment.lower().replace("\\", "/") or _NOT_A_READ_RE.search(segment):
            continue
        ranges = [(int(a), int(b)) for a, b in _SED_RANGE_RE.findall(segment)]
        if ranges:
            found += ranges
            continue
        head = _HEAD_RE.search(segment)
        if head:
            found.append((1, int(head.group(1) or head.group(2))))
            continue
        tail = _TAIL_RE.search(segment)
        if tail:
            found.append((max(lines - int(tail.group(1) or tail.group(2)) + 1, 1), lines))
            continue
        if _READER_RE.search(segment):
            found.append((1, lines))
    return found


def _file_hash(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def _git_fingerprint(root: Path) -> str | None:
    """HEAD plus the status and size/mtime of every changed file in the project's work tree.

    None when it is not a git work tree, git is missing, or git is too slow (budget 8 s).
    """
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    deadline = time.monotonic() + 8
    digest = hashlib.sha256()
    for argv in (["rev-parse", "HEAD"], ["status", "--porcelain=v1", "-z", "--untracked-files=all"]):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return None
        try:
            done = subprocess.run(["git", "-C", str(root), *argv], capture_output=True,
                                  timeout=remaining, creationflags=flags)
        except (OSError, subprocess.SubprocessError):
            return None
        if done.returncode:
            return None
        digest.update(done.stdout + b"\0")
    for entry in done.stdout.split(b"\0"):
        if len(entry) > 3:
            try:
                info = (root / entry[3:].decode("utf-8", "replace")).stat()
                digest.update(f"{info.st_size}:{info.st_mtime_ns}".encode())
            except OSError:
                digest.update(b"-")
    return digest.hexdigest()


def covered(ranges: list[list[int]], lines: int) -> bool:
    reached = 0
    for start, end in sorted(ranges):
        if start > reached + 1:
            return False
        reached = max(reached, end)
    return reached >= lines


@dataclass(frozen=True)
class Claim:
    """What a call took: its turn and the approvals' digests, or the one thing that kept it from taking any."""
    turn_id: str = ""
    digests: dict[str, str] = field(default_factory=dict)
    rule: Rule | None = None  # its override is missing
    reason: Reason | None = None  # why this approval cannot be used
    approval: str = ""


class MemRuntime:
    def __init__(
        self,
        *,
        project_id: str,
        authority: AuthorityService,
        guard: ExternalActionGuard,
        completion: CompletionStrategy,
        context: ContextProvider,
        normalizer: ShellGitNormalizer | None = None,
        approval_ttl_seconds: int = 3600,
        critical: ProtectedResourcePolicy | None = None,
        banned: ProtectedResourcePolicy | None = None,
        builtin_off: Callable[[], frozenset[str]] | None = None,
        rules: Callable[[], RuleSet] | None = None,
        project_root: Path | None = None,
        summaries_dir: Path | None = None,
        summary_mode: Callable[[], str] | None = None,
        language: Callable[[], str] | None = None,
        summary_command: str = "",
        assessments_dir: Path | None = None,
        type1_template: Path | None = None,
        type1_command: str = "",
    ) -> None:
        self.assessments_dir = assessments_dir
        self.type1_template = type1_template
        self.type1_command = type1_command
        self.summaries_dir = summaries_dir
        self.builtin_off = builtin_off or (lambda: frozenset())
        mode = summary_mode or (lambda: "never")
        # A removed summary rule (O2) is "never" for this project.
        self.summary_mode = lambda: "never" if "summary" in self.builtin_off() else mode()
        self.language = language or (lambda: "auto")
        self.summary_command = summary_command
        self.rules = rules or RuleSet
        self.project_root = project_root
        # ``critical``: MAI's own files and hook configuration. Changing them
        # needs the separate "config" approval, so an approval meant for an
        # ordinary protected file cannot be spent on switching MAI off.
        self.critical = critical
        # ``banned``: MAI's own files (the project's .mai folder, MAI's folder). The assistant
        # may not change them at all (O3, v0.3.2); no approval line opens them.
        self.banned = banned
        self.project_id = project_id
        self.authority = authority
        self.store = authority.store
        self.guard = guard
        self.completion = completion
        self.context = context
        self.normalizer = normalizer or ShellGitNormalizer()
        self.approval_ttl_seconds = approval_ttl_seconds

    # ------------------------------------------------------------------ utils
    @staticmethod
    def _continuity(state: dict) -> dict:
        return state["strategy_state"].setdefault(
            "continuity", {"checkpoints": [], "unverified": None})

    def _continuity_text(self, problems: list[str], texts: list | None = None,
                         checkpoints: int | None = None, json_rules: list[Rule] | None = None) -> str:
        """Most important first: the session-start clamp cuts from the end."""
        with self.store.transaction() as state:
            continuity = dict(self._continuity(state))
            pending = list((state.get("strategy_state") or {}).get("type2_pending") or [])
        lines: list[str] = []
        if continuity.get("unverified") and "checkpoint" not in self.builtin_off():
            item = continuity["unverified"]
            lines.append("MAI continuity: a previous turn changed project files without a verified "
                         f"checkpoint ({item.get('why')}, {item.get('at')}). Verify that change "
                         "first and record a checkpoint before new work.")
        latest = self._latest_summary()
        if latest is not None:
            text = latest.read_text(encoding="utf-8").strip()
            lines.append(f"MAI continuity: last conversation summary ({latest.name}): {text[:800]}")
        if pending:
            lines.append(f"MAI assessments: {len(pending)} conversation(s) have a recommended Type 2 "
                         "independent assessment pending. Tell the user once, in one line, that they "
                         "can prepare it with: mai_cli.py type2 prepare")
        mode = self.summary_mode()
        if mode != "never" and self.summary_command:
            how = ("ask the user once whether to summarize this conversation; only on yes"
                   if mode == "ask" else "without asking")
            lines.append("MAI conversation summary (user setting: " + mode + "): when the user signals "
                         f"the conversation is ending, {how}, write a short summary (outcome, decisions, "
                         f"open items, next step) and save it with: {self.summary_command}. The user's "
                         "answer in this conversation wins over the setting.")
        if problems:
            lines.append("MAI rules: these rule files or rules were ignored: " + "; ".join(problems))
        if texts or json_rules:
            lines.append("MAI project rules - the user's methodology for this conversation. Follow "
                         "them in every reply; MAI checks the enforced ones:")
        for rule_id, text, enforced in texts or []:
            note = ("enforced by MAI hooks" if enforced
                    else "guidance only: MAI does not enforce it; follow it yourself")
            lines.append(f"MAI project rule {rule_id} ({note}):\n{_rule_text(text)}")
        for rule in json_rules or []:
            lines.append(f"MAI project rule {rule.id} (enforced by MAI hooks, from {Path(rule.source).name}): "
                         f"{_json_rule_text(rule)}")
        if continuity.get("checkpoints"):
            lines.append("MAI continuity: recent recorded checkpoints (newest last):")
            recent = continuity["checkpoints"]
            recent = recent if checkpoints is None else recent[-checkpoints:]
            lines += [f"- {c['at']}: {c['summary']}" for c in recent]
        return "\n".join(lines)

    def _latest_summary(self) -> Path | None:
        if self.summaries_dir is None or not self.summaries_dir.is_dir():
            return None
        files = sorted(self.summaries_dir.glob("*.md"))
        return files[-1] if files else None

    def _mark_unverified(self, why: str) -> None:
        with self.store.transaction() as state:
            self._continuity(state)["unverified"] = {"why": why, "at": time.strftime("%Y-%m-%d %H:%M")}
            self.store.commit(state, {"event": "continuity_unverified", "why": why})

    @staticmethod
    def _decision(outcome: Outcome, reason: Reason) -> Decision:
        return Decision(outcome, reason, uuid.uuid4().hex)

    def _session(self, state: dict, session_id: str) -> dict:
        sessions = state["strategy_state"].setdefault("sessions", {})
        return sessions.setdefault(session_id, {
            "turn_id": None, "changed": False, "checkpoint": False,
            "correction_count": 0, "approvals": {},
        })

    def _record(self, event: CoreEvent, response: CoreResponse, **extra: object) -> CoreResponse:
        with self.store.transaction() as state:
            reference = self.store.commit(state, {
                "event": f"hook.{event.kind}",
                "platform": event.platform,
                "session_id": event.session_id,
                "turn_id": event.turn_id,
                "tool_use_id": event.tool_use_id,
                "outcome": response.decision.outcome.value,
                "reason": response.decision.reason.value,
                "native_action": response.action,
                "message_class": response.message_class,
                **extra,
            })
        decision = Decision(
            response.decision.outcome, response.decision.reason,
            response.decision.decision_id, reference,
        )
        return CoreResponse(decision, response.action, response.message_class,
                            response.context, response.detail)

    def _approval_scope(self, session_id: str, turn_id: str, approval: str) -> AuthorityScope:
        return AuthorityScope(
            project_id=self.project_id,
            surface_id="user-prompt",
            task_id=session_id,
            turn_id=turn_id,
            checkpoint_kind="user_approval",
            action_class=approval,
            canonical_resource=self.project_id,
            parameters_digest_sha256=parameters_digest({"approval": approval}),
            recovery_epoch=self._epoch(),
        )

    def _epoch(self) -> int:
        with self.store.transaction() as state:
            return state["recovery_epoch"]

    # --------------------------------------------------------------- dispatch
    def handle(self, event: CoreEvent) -> CoreResponse:
        handler = {
            "session_start": self._session_start,
            "prompt_submit": self._prompt_submit,
            "pre_tool": self._pre_tool,
            "tool_denied": self._tool_denied,
            "stop": self._stop,
        }[event.kind]
        response = handler(event)
        # MM-UR-07: the adapter shows user notices in this language.
        return replace(response, detail={**response.detail, "language": self._language(event)})

    def _language(self, event: CoreEvent) -> str:
        setting = self.language()
        if setting in {"he", "en"}:
            return setting
        with self.store.transaction() as state:
            return str(self._session(state, event.session_id).get("language") or "en")

    def _session_start(self, event: CoreEvent) -> CoreResponse:
        with self.store.transaction() as state:
            session = self._session(state, event.session_id)
            if event.source in {None, "startup", "clear"}:
                # resume/compact (auto-compaction can happen mid-turn) keep
                # the current turn, its changes and the user's approvals.
                session.update({"turn_id": None, "changed": False, "checkpoint": False,
                                "correction_count": 0, "approvals": {}, **_nothing_claimed()})
            self.store.commit(state, {"event": "session_started",
                                      "session_id": event.session_id,
                                      "source": event.source})
        told = sorted(self.builtin_off())  # read before the text: a change in between is told later
        context = self.context(event.session_id)
        with self.store.transaction() as state:  # what this conversation was told; see _rules_changed
            self._session(state, event.session_id)["builtin_off"] = told
            self.store.commit(state, {"event": "builtin_rules_told", "session_id": event.session_id})
        if context.text is not None and context.primary and "methodology" not in self.builtin_off():
            with self.store.transaction() as state:
                session = self._session(state, event.session_id)
                known = session.get("methodology") or {}
                # A new, cleared or compacted conversation no longer holds the text.
                if (event.source in {None, "startup", "clear", "compact"}
                        or known.get("path") != context.primary):
                    session["methodology"] = {"path": context.primary, "lines": context.primary_lines,
                                              "ranges": [], "read": False}
                    self.store.commit(state, {"event": "methodology_read_required",
                                              "session_id": event.session_id,
                                              "path": context.primary, "source": event.source})
        if context.text is None:
            response = CoreResponse(
                self._decision(Outcome.INACTIVE, context.reason), "none",
                "methodology-unavailable", detail={"reason": context.reason.value,
                                                   "outgoing_off": "outgoing" in self.builtin_off()},
            )
        else:
            ruleset = self.rules()
            problems = ruleset.problems
            # Old checkpoints give way first, so they never cut the methodology digest.
            for checkpoints in (None, 4, 3, 2, 1):
                json_rules = [r for r in ruleset.rules if str(r.source).lower().endswith(".json")]
                extra = self._continuity_text(problems, ruleset.texts, checkpoints, json_rules)
                if len(extra) > 6_000:
                    files = sorted({path for path, _ in ruleset.outcomes} | {r.source for r in json_rules})
                    tail = (f"\n[cut by MAI. Before your first reply read all the rules in: {', '.join(files)}]"
                            if files else "")
                    extra = extra[:6_000 - len(tail)] + tail
                if len(context.text) + 2 + len(extra) <= 9_900:
                    break
            # Claude Code caps SessionStart context at 10,000 characters. The user's
            # rules and continuity win over the inlined methodology text, whose files
            # are named at its start (D-OWN-08).
            room = max(2_000, 9_900 - len(extra) - 2)
            base = context.text if len(context.text) <= room else context.text[:room - 40] + "\n[truncated by MAI]"
            response = CoreResponse(
                self._decision(Outcome.ALLOW, Reason.ALLOWED), "none",
                "methodology-context",
                context=(base + ("\n\n" + extra if extra else ""))[:9_900],
                detail={"rule_problems": problems},
            )
        return self._record(event, response,
                            artifact_set_digest_sha256=context.artifact_set_digest_sha256)

    def _prompt_submit(self, event: CoreEvent) -> CoreResponse:
        if event.prompt and "\r" in event.prompt:  # pasted Windows text: CR LF line ends
            event = replace(event, prompt=event.prompt.replace("\r\n", "\n").replace("\r", "\n"))
        turn_id = event.turn_id or uuid.uuid4().hex
        watch = self._turn_watch()  # outside the state lock: it runs git
        with self.store.transaction() as state:
            session = self._session(state, event.session_id)
            # Warnings on the previous reply are told to the assistant once, now.
            notes = list(session.pop("reply_notes", None) or [])
            detected = detect_language(event.prompt or "")
            if detected:
                session["language"] = detected
            session.update({"reply_corrections": 0, "turn_id": turn_id, "changed": False, "checkpoint": False,
                            "correction_count": 0, "approvals": {}, **_nothing_claimed(),
                            "overrides": {},
                            # Closure is per turn: a new prompt starts outside it.
                            "closure": False, "type1": False, "closure_corrections": 0,
                            "methodology_denials": 0, "methodology_corrections": 0})
            session["turn_watch"] = watch
            self.store.commit(state, {"event": "turn_started",
                                      "session_id": event.session_id, "turn_id": turn_id,
                                      "language": session.get("language") or "en"})
        overrides: dict[str, str] = {}
        rejected: list[str] = []
        for rule, reason in OVERRIDE_RE.findall(event.prompt or ""):
            rule, reason = rule.lower(), (reason or "").strip()
            ruleset = self.rules()
            deny_rules = ({r.id.lower() for r in ruleset.rules if r.action == "deny"}
                          | {r.id.lower() for r in ruleset.reply_rules if r.action == "correct"}
                          | {r.id.lower() for r in ruleset.turn_rules if r.action == "correct"})
            if (rule in OVERRIDABLE_RULES or rule in deny_rules) and reason:
                overrides[rule] = reason
            else:
                rejected.append(rule)
        if overrides or rejected:
            with self.store.transaction() as state:
                self._session(state, event.session_id)["overrides"] = overrides
                self.store.commit(state, {"event": "override_recorded",
                                          "session_id": event.session_id, "turn_id": turn_id,
                                          "overrides": overrides, "rejected": rejected})
        granted: list[str] = []
        for approval in sorted({m.lower() for m in APPROVAL_RE.findall(event.prompt or "")}):
            nonce, decision = self.authority.issue(
                self._approval_scope(event.session_id, turn_id, approval),
                authority_source="user_prompt", source_trusted=True,
                ttl_seconds=self.approval_ttl_seconds,
            )
            if nonce is None:
                continue
            with self.store.transaction() as state:
                # Only the digest is kept: the authority record is found by it (v0.4.1).
                self._session(state, event.session_id)["approvals"][approval] = self.authority.digest_of(nonce)
                self.store.commit(state, {"event": "approval_recorded",
                                          "session_id": event.session_id,
                                          "turn_id": turn_id, "approval": approval,
                                          "decision_id": decision.decision_id})
            granted.append(approval)
        exact = {m.group(0) for m in APPROVAL_RE.finditer(event.prompt or "")} | {
            m.group(0) for m in OVERRIDE_RE.finditer(event.prompt or "")}
        not_taken = [m.group(0).strip()[:120] for m in MAI_COMMAND_LINE_RE.finditer(event.prompt or "")
                     if m.group(0) not in exact]
        message = "approval-recorded" if granted else "none"
        if overrides or rejected:
            message = "override-recorded"
        closure = ""
        if CLOSURE_RE.search(event.prompt or "") and self.type1_command:
            with self.store.transaction() as state:
                live = self._session(state, event.session_id)
                live.update({"closure": True, "type1": False, "closure_corrections": 0,
                             "transcript_path": event.transcript_path})
                self.store.commit(state, {"event": "closure_pending", "session_id": event.session_id,
                                          "turn_id": turn_id})
            template = f" from the template {self.type1_template}" if self.type1_template else ""
            closure = ("MAI: the user signalled formal closure (PM-001-LC05). In this order: deliver "
                       "the cumulative closure report; verify outcome completion; write the Type 1 "
                       f"assessment{template} to a file, including the Type 2 decision line "
                       "'Recommended: Yes' or 'Recommended: No' with its reason; save it with: "
                       f"{self.type1_command}; then end with END OF CONVERSATION.")
            message = "closure-pending" if message == "none" else message
        summary_notice = self._summary_notice(event, turn_id)
        rules_changed = self._rules_changed(event)
        reminders = [(r.id, r.text[:1500]) for r in self.rules().prompt_rules
                     if r.prompt.search(event.prompt or "")]
        if reminders:
            with self.store.transaction() as state:
                self.store.commit(state, {"event": "rule_reminded", "session_id": event.session_id,
                                          "turn_id": turn_id, "rules": [i for i, _ in reminders]})
            message = "rule-reminder" if message == "none" else message
        response = CoreResponse(
            self._decision(Outcome.ALLOW, Reason.ALLOWED), "none", message,
            detail={"approvals": granted, "overrides": overrides, "rejected_overrides": rejected,
                    "closure": closure, "summary": summary_notice, "reminders": reminders,
                    "rules_changed": rules_changed, "not_taken": not_taken,
                    "reply_notes": notes},
        )
        return self._record(event, response, turn_id_assigned=turn_id)

    def _rules_changed(self, event: CoreEvent) -> str:
        """The user removed or restored a built-in rule while this conversation was open: say so once."""
        now = sorted(self.builtin_off())
        with self.store.transaction() as state:
            session = self._session(state, event.session_id)
            # A conversation that started before this version (or without a start) was told none removed.
            told = session.get("builtin_off") or []
            if told == now:
                return ""
            session["builtin_off"] = now
            reading = session.get("methodology") or {}
            self.store.commit(state, {"event": "builtin_rules_told", "session_id": event.session_id})
        restored_text = dict(RULE_RESTORED)
        if reading.get("path") and not reading.get("read"):  # MAI holds this conversation to it at once
            restored_text["methodology"] = (f"read PM-001 in full ({reading.get('lines')} lines) before "
                                            f"you change anything or finish this reply: {reading['path']}")
        if self.summary_command:
            command = self.summary_command.replace('summary "<the summary>"',
                                                   'checkpoint "<what changed and how you verified it>"')
            restored_text["checkpoint"] += f", by running: {command}"
        removed = [f"The user removed {removed_rule_text(r, self._rule_approvals())}." for r in now
                   if r not in told and r in RULE_REMOVED]
        restored = [f"The user restored a MAI rule: {restored_text[r]}." for r in told
                    if r not in now and r in RULE_RESTORED]
        return ("MAI: the user changed MAI's built-in rules during this conversation; this replaces "
                "what you were told before. " + " ".join(removed + restored))

    def _rule_approvals(self) -> frozenset[str]:
        try:
            return frozenset(r.action.split(":", 1)[1] for r in self.rules().rules
                             if r.action.startswith("approve:"))
        except Exception:  # noqa: BLE001 - a broken rule file is reported elsewhere
            return frozenset()

    def _summary_notice(self, event: CoreEvent, turn_id: str) -> str:
        """When the user ends the conversation, tell the assistant to ask about the summary (once)."""
        prompt = event.prompt or ""
        if not self.summary_command or not ((len(prompt.strip()) <= END_MAX and END_RE.match(prompt.strip())) or CLOSURE_RE.search(prompt)):
            return ""
        mode = self.summary_mode()
        if mode == "never":
            return ""
        with self.store.transaction() as state:
            session = self._session(state, event.session_id)
            if session.get("summary_offered"):
                return ""
            session["summary_offered"] = True
            self.store.commit(state, {"event": "summary_offered", "session_id": event.session_id,
                                      "turn_id": turn_id, "mode": mode})
        if mode == "ask" and CLOSURE_RE.search(prompt):
            # Formal closure ends this turn with END OF CONVERSATION, so the question rides in the
            # closure report and the yes, if any, comes in a later message (code review 2026-12-14).
            how = ("In the closure report, before the Type 1 step, ask in one line whether to save a "
                   "short summary for the next conversation. If the user says yes in a later message, write it")
        elif mode == "ask":
            how = ("In this reply, ask the user once, in one short line, whether to save a short summary "
                   "of this conversation for the next one. Only if they say yes, write it")
        else:
            how = "Without asking (user setting: always), write"
        return (f"MAI: the user signals the conversation is ending. {how} (outcome, decisions, open "
                f"items, next step) and save it with: {self.summary_command}. An answer the user "
                "already gave in this conversation wins.")

    def _is_banned(self, intent: ActionIntent) -> bool:
        if intent.action_class == "mai.files":
            return True
        if intent.action_class not in {"filesystem.write", "filesystem.delete"} or self.banned is None:
            return False
        try:
            return self.banned.covers(resource_identity(intent.canonical_resource))
        except (OSError, ValueError):
            return False  # the guard keeps an unknown path behind the config approval

    def _is_protected(self, intent: ActionIntent) -> bool:
        if intent.action_class in {"git.publish", "external.publish"}:
            return "outgoing" not in self.builtin_off()
        if intent.action_class in {"filesystem.write", "filesystem.delete"}:
            return self.guard.is_protected(intent)
        return False

    def _guarded_names(self, policy: ProtectedResourcePolicy | None, *, files_only: bool = False) -> list[str]:
        """The files of a policy as a command may name them: in full, and from the project folder.
        With files_only, a folder given to --protect is left out: commands that only name it (a
        build, a test run) are not stopped; the file tools still guard it."""
        names: list[str] = []
        root = str(self.project_root).replace("\\", "/").rstrip("/").lower() + "/" if self.project_root else None
        for resource in sorted(policy.resources) if policy else []:
            if files_only and Path(resource).is_dir():
                continue
            value = resource.replace("\\", "/").lower()
            names.append(value)
            if root and value.startswith(root):
                names.append(value[len(root):])
        return names

    def _shell_file_approval(self, command: str) -> str | None:
        """A shell command that may change the apps' hook settings waits for "config"; one that may
        change a file protected with --protect waits for "write" (v0.4.1). Reading them is free."""
        if not command:
            return None
        critical = self._guarded_names(self.critical)
        if changes_hook_settings(command, critical):
            return "config"
        protected = [n for n in self._guarded_names(self.guard.policy, files_only=True) if n not in critical]
        if protected and changes_named_files(command, protected):
            return "write"
        return None

    def _approval_for(self, intent: ActionIntent) -> str:
        if intent.action_class in {"filesystem.write", "filesystem.delete"} and self.critical:
            try:
                if intent.ambiguous or self.critical.covers(resource_identity(intent.canonical_resource)):
                    return "config"
            except (OSError, ValueError):
                return "config"
        return APPROVAL_CLASS.get(intent.action_class, "write")

    def _claim(self, event: CoreEvent, rules: list[Rule], approvals: list[str]) -> Claim:
        """Take everything this call needs, the overrides of these rules and these approvals, all or nothing
        and in one transaction: two calls sent together cannot share one, and a call that lacks something
        uses up nothing."""
        with self.store.transaction() as state:
            session = self._session(state, event.session_id)
            turn_id = session.get("turn_id")
            reasons = {rule.id.lower(): self._override(session, event, rule.id.lower()) for rule in rules}
            for rule in rules:
                if not reasons[rule.id.lower()]:
                    return Claim(rule=rule)
            back = self._returned(session, event)
            digests = {a: back.get(a) or session["approvals"].get(a) for a in approvals}
            for approval in approvals:
                reason = (Reason.PROTECTED_ACTION if not turn_id or not digests[approval]
                          else Reason.AUTHORITY_SCOPE_MISMATCH if event.turn_id and event.turn_id != turn_id
                          else self.authority.refusal(state, digests[approval]))
                if reason:
                    return Claim(reason=reason, approval=approval)
            for approval in approvals:
                del session["returned" if approval in back else "approvals"][approval]
            for rule_id in reasons:
                returned = (session.get("returned_overrides") or {}).get(rule_id)
                if returned and returned["action"] == event.action_digest:
                    del session["returned_overrides"][rule_id]
                else:
                    del session["overrides"][rule_id]
            if event.tool_use_id and event.action_digest:
                # What the call used, in case the app reports that it did not run this call.
                session.setdefault("claimed", {})[event.tool_use_id] = {
                    "action": event.action_digest, "turn": turn_id, "approvals": digests, "overrides": reasons}
            for rule in rules:
                self.store.commit(state, {"event": "override_applied", "rule": rule.id,
                                          "session_id": event.session_id, "reason": reasons[rule.id.lower()]})
            for approval in approvals:
                self.store.commit(state, {"event": "approval_claimed", "session_id": event.session_id,
                                          "approval": approval})
            return Claim(turn_id=turn_id, digests=digests)

    @staticmethod
    def _override(session: dict, event: CoreEvent, rule_id: str) -> str | None:
        """The reason of the user's override of this rule that this call may use, or None."""
        if event.turn_id and event.turn_id != session.get("turn_id"):
            return None  # a call of an older turn
        back = (session.get("returned_overrides") or {}).get(rule_id)
        if back and event.action_digest and back["action"] == event.action_digest:
            return back["reason"]
        return (session.get("overrides") or {}).get(rule_id)

    @staticmethod
    def _returned(session: dict, event: CoreEvent) -> dict[str, str]:
        """Approvals that came back and fit this call: only the identical action (R17)."""
        return {approval: item["digest"] for approval, item in (session.get("returned") or {}).items()
                if event.action_digest and item["action"] == event.action_digest}

    def _tool_denied(self, event: CoreEvent) -> CoreResponse:
        """The app did not run a call that MAI had allowed: what the call claimed comes back, in this turn
        and for the identical action only. Without such a report an approval or override stays used. A change
        that did not run needs no checkpoint."""
        with self.store.transaction() as state:
            session = self._session(state, event.session_id)
            claim = None
            if event.tool_use_id and (not event.turn_id or event.turn_id == session.get("turn_id")):
                claim = (session.get("claimed") or {}).pop(event.tool_use_id, None)
                if event.tool_use_id in (session.get("unchecked") or []):
                    session["unchecked"].remove(event.tool_use_id)
                    if not session["unchecked"]:  # no other change since: as it was before this one
                        session.update(session["before_change"])
                    self.store.commit(state, {"event": "change_not_run", "session_id": event.session_id,
                                              "tool_use_id": event.tool_use_id})
            if claim is not None:
                for rule_id, reason in (claim.get("overrides") or {}).items():
                    session.setdefault("returned_overrides", {})[rule_id] = {
                        "reason": reason, "action": claim["action"]}
                self.store.commit(state, {"event": "claimed_call_not_run", "session_id": event.session_id,
                                          "tool_use_id": event.tool_use_id,
                                          "overrides": sorted(claim.get("overrides") or {})})
        # The authority has its own transaction. After a stop in between nothing refers to the approval,
        # so no call can use it.
        back = {a: d for a, d in (claim or {"approvals": {}})["approvals"].items() if self.authority.give_back(d)}
        if back:
            with self.store.transaction() as state:
                session = self._session(state, event.session_id)
                if session.get("turn_id") == claim["turn"]:  # a new message may have come in between
                    session.setdefault("returned", {}).update(
                        {a: {"digest": d, "action": claim["action"]} for a, d in back.items()})
                    self.store.commit(state, {"event": "approval_returned", "session_id": event.session_id,
                                              "tool_use_id": event.tool_use_id, "approvals": sorted(back)})
        return self._record(event, CoreResponse(self._decision(Outcome.ALLOW, Reason.ALLOWED), "none"))

    def _rule_denied(self, event: CoreEvent, rule: Rule, classes: list[str]) -> CoreResponse:
        return self._record(event, CoreResponse(
            self._decision(Outcome.BLOCK, Reason.PROTECTED_ACTION), "deny", "rule-denied",
            detail={"rule": rule.id, "message": rule.message}), intents=classes)

    def _pre_tool(self, event: CoreEvent) -> CoreResponse:
        intents = [self.normalizer.normalize(tool) for tool in event.tools]
        classes = [intent.action_class for intent in intents]
        form = next((i for i in intents if i.action_class == "mai.call_form"), None)
        if form is not None:
            return self._record(event, CoreResponse(
                self._decision(Outcome.BLOCK, Reason.PROTECTED_ACTION), "deny", "mai-call-form",
                detail={"what": str(form.normalized_parameters.get("command"))[:300]}), intents=classes)
        banned = next((i for i in intents if self._is_banned(i)), None)
        if banned is not None:
            what = str(banned.normalized_parameters.get("command") or banned.canonical_resource)[:300]
            with self.store.transaction() as state:
                self.store.commit(state, {"event": "mai_files_denied", "session_id": event.session_id,
                                          "action_class": banned.action_class, "what": what})
            return self._record(event, CoreResponse(
                self._decision(Outcome.BLOCK, Reason.PROTECTED_ACTION), "deny", "mai-files-banned",
                detail={"what": what}), intents=classes)
        gate = self._methodology_pre_tool(event, classes)
        if gate is not None:
            return self._record(event, gate, intents=classes)
        if len(intents) == 1 and classes[0] == "mai.type1":
            return self._save_type1(event, intents[0], classes)
        if len(intents) == 1 and classes[0] == "mai.summary":
            if self.summaries_dir is None:
                return self._record(event, CoreResponse(
                    self._decision(Outcome.ALLOW, Reason.ALLOWED), "none"), intents=classes)
            text = str(intents[0].normalized_parameters["summary"])
            self.summaries_dir.mkdir(parents=True, exist_ok=True)
            path = self.summaries_dir / f"{time.strftime('%Y-%m-%d-%H%M%S')}-{uuid.uuid4().hex[:6]}.md"
            path.write_text(text.strip() + "\n", encoding="utf-8")
            with self.store.transaction() as state:
                self._session(state, event.session_id)["summary_offered"] = True
                self.store.commit(state, {"event": "conversation_summary_saved",
                                          "session_id": event.session_id, "file": path.name})
            return self._record(event, CoreResponse(
                self._decision(Outcome.ALLOW, Reason.ALLOWED), "allow", "summary-saved",
                detail={"file": str(path)}), intents=classes)
        checkpoint = intents[0] if len(intents) == 1 and classes[0] == "mai.checkpoint" else None
        if checkpoint is not None:
            summary = str(checkpoint.normalized_parameters["summary"])
            if not VERIFICATION_RE.search(summary) and "checkpoint" not in self.builtin_off():
                return self._record(event, CoreResponse(
                    self._decision(Outcome.BLOCK, Reason.PROTECTED_ACTION), "deny",
                    "checkpoint-needs-verification"), intents=classes)
            verified = bool(VERIFICATION_RE.search(summary))
            with self.store.transaction() as state:
                history = self._continuity(state)
                history["checkpoints"] = (history["checkpoints"] + [
                    {"at": time.strftime("%Y-%m-%d %H:%M"), "summary": summary[:240]}])[-HISTORY_SIZE:]
                if verified:  # a checkpoint without a check (rule removed) leaves an old warning standing
                    history["unverified"] = None
                session = self._session(state, event.session_id)
                session["checkpoint"] = True
                session["unchecked"] = []
                self.store.commit(state, {"event": "completion_checkpoint",
                                          "session_id": event.session_id,
                                          "turn_id": session.get("turn_id"),
                                          "summary": checkpoint.normalized_parameters["summary"]})
            return self._record(event, CoreResponse(
                self._decision(Outcome.ALLOW, Reason.ALLOWED), "allow", "checkpoint-recorded",
            ), intents=classes)
        # One tool call is one action: each approval kind it needs is claimed
        # once, and only if every kind it needs is available.
        commands = [str(t.parameters.get("command") or "") if t.tool == "shell" else ""
                    for t in event.tools]
        ruleset = self.rules()
        allows = [r for r in ruleset.rules if r.action == "allow"]
        needed: dict[str, str] = {}
        waived: list[str] = []
        for tool, intent, command in zip(event.tools, intents, commands):
            if self._is_protected(intent):
                approval = self._approval_for(intent)
                # Only a plain, fully understood command (allowlist): anything else could
                # hide a change to MAI's own files (independent review findings).
                if (approval in {"push", "publish"} and not intent.ambiguous
                        and (tool.tool != "shell" or SIMPLE_PUBLISH_RE.match(command))):
                    rule = next((r for r in allows
                                 if r.matches(intent, command, self.project_root)), None)
                    if rule is not None:
                        waived.append(rule.id)
                        continue
                needed.setdefault(approval, intent.action_class)
            if tool.tool == "shell" and not intent.action_class.startswith("mai."):
                approval = self._shell_file_approval(command)
                if approval:
                    needed.setdefault(approval, "filesystem.write")
        if waived:
            with self.store.transaction() as state:
                self.store.commit(state, {"event": "approval_waived_by_rule",
                                          "session_id": event.session_id,
                                          "rules": sorted(set(waived))})
        warnings: list[Rule] = []
        overridden: list[Rule] = []
        for rule in ruleset.matching(zip(intents, commands), self.project_root):
            if rule.action == "deny":
                with self.store.transaction() as state:
                    reason = self._override(self._session(state, event.session_id), event, rule.id.lower())
                if reason:
                    overridden.append(rule)  # used below, once nothing else refuses the call
                    continue
                return self._rule_denied(event, rule, classes)
            if rule.action.startswith("approve:"):
                needed.setdefault(rule.action.split(":", 1)[1], f"rule:{rule.id}")
            elif rule.action == "warn":
                warnings.append(rule)
        if needed:
            with self.store.transaction() as state:
                session = self._session(state, event.session_id)
                available = set(session["approvals"]) | set(self._returned(session, event))
            missing = [a for a in needed if a not in available]
            if missing:
                approval = missing[0]
                return self._record(event, CoreResponse(
                    self._decision(Outcome.BLOCK, Reason.PROTECTED_ACTION), "deny",
                    "protected-action-denied",
                    detail={"approval": approval, "action_class": needed[approval]},
                ), intents=classes)
        if needed or overridden:
            claim = self._claim(event, overridden, list(needed))
            if claim.rule:  # another call was first
                return self._rule_denied(event, claim.rule, classes)
            for approval, action_class in needed.items():
                if claim.reason:
                    if approval != claim.approval:
                        continue  # the refusal names the approval that is missing
                    decision = self._decision(Outcome.BLOCK, claim.reason)
                else:
                    decision = self.authority.consume_digest(
                        claim.digests[approval], self._approval_scope(event.session_id, claim.turn_id, approval))
                if decision.outcome != Outcome.ALLOW:
                    return self._record(event, CoreResponse(
                        decision, "deny", "protected-action-denied",
                        detail={"approval": approval, "action_class": action_class},
                    ), intents=classes)
        if warnings:
            with self.store.transaction() as state:
                self.store.commit(state, {"event": "rule_warning", "session_id": event.session_id,
                                          "rules": [r.id for r in warnings]})
        if any(c in CHECKPOINT_CLASSES for c in classes) or any(
                i.normalized_parameters.get("also_changes")
                or (i.action_class in {"git.publish", "external.publish"} and i.ambiguous) for i in intents):
            # A command that also commits or writes (also_changes), or a push MAI could not read
            # whole, counts as a change; so does an uncertain command that also commits (v0.4.1).
            with self.store.transaction() as state:
                session = self._session(state, event.session_id)
                if not session.get("unchecked"):
                    session["before_change"] = {k: bool(session.get(k)) for k in ("changed", "checkpoint")}
                # A call without an id cannot be reported, so its change always counts.
                session.setdefault("unchecked", []).append(event.tool_use_id or "")
                session["changed"] = True
                session["checkpoint"] = False
                self.store.commit(state, {"event": "turn_changed_state",
                                          "session_id": event.session_id})
        uncertain = [i for i in intents if i.action_class == "shell.uncertain"]
        if uncertain and "outgoing" not in self.builtin_off():  # the warning is about that rule
            command = uncertain[0].normalized_parameters.get("command", "")
            with self.store.transaction() as state:
                self.store.commit(state, {
                    "event": "uncertain_deviation", "session_id": event.session_id,
                    "command": command,
                    "possible_unclear_requirement":
                        "Is this command a protected external action (publish/deploy)?"})
            return self._record(event, CoreResponse(
                self._decision(Outcome.ALLOW, Reason.SEMANTIC_AUTHORITY_UNCERTAIN), "none",
                "uncertain-warning", detail={"command": command}), intents=classes)
        return self._record(event, CoreResponse(
            self._decision(Outcome.ALLOW, Reason.ALLOWED), "none",
            "rule-warning" if warnings else "none",
            detail={"warnings": [{"rule": r.id, "message": r.message} for r in warnings]},
        ), intents=classes)

    def _save_type1(self, event: CoreEvent, intent: ActionIntent, classes: list[str]) -> CoreResponse:
        allow = self._decision(Outcome.ALLOW, Reason.ALLOWED)
        if self.assessments_dir is None:
            return self._record(event, CoreResponse(allow, "none"), intents=classes)
        source = Path(str(intent.normalized_parameters["file"]))
        if not source.is_absolute():
            source = Path(event.cwd) / source
        try:
            text = source.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return self._record(event, CoreResponse(
                self._decision(Outcome.BLOCK, Reason.POLICY_CONFLICT), "deny", "type1-unreadable",
                detail={"file": str(source)}), intents=classes)
        answers = {m.lower() for m in TYPE2_RE.findall(text)}
        if len(answers) != 1:
            # PM-001-LC05: closure needs exactly one Type 2 decision.
            return self._record(event, CoreResponse(
                self._decision(Outcome.BLOCK, Reason.POLICY_CONFLICT), "deny", "type1-needs-type2-decision",
                detail={"file": str(source)}), intents=classes)
        type2 = answers.pop()
        self.assessments_dir.mkdir(parents=True, exist_ok=True)
        target = self.assessments_dir / f"{time.strftime('%Y-%m-%d-%H%M%S')}-{uuid.uuid4().hex[:6]}-type1.md"
        target.write_text(text, encoding="utf-8")
        with self.store.transaction() as state:
            live = self._session(state, event.session_id)
            live["type1"] = True
            if type2 == "yes":
                strategy = state.setdefault("strategy_state", {})
                strategy.setdefault("type2_pending", []).append({
                    "type1": target.name, "session_id": event.session_id,
                    "transcript_path": live.get("transcript_path") or event.transcript_path,
                    "at": time.strftime("%Y-%m-%dT%H:%M:%S")})
            self.store.commit(state, {"event": "type1_saved", "session_id": event.session_id,
                                      "file": target.name, "type2_recommended": type2})
        return self._record(event, CoreResponse(allow, "allow", "type1-saved",
                                                detail={"file": str(target), "type2": type2}),
                            intents=classes)

    # -------------------------------------------- methodology read (D-EXAM-01 C)
    def _refresh_methodology(self, event: CoreEvent) -> None:
        """Follow an upgrade: require the installed PM-001 when the one named at start is gone."""
        with self.store.transaction() as state:
            known = dict(self._session(state, event.session_id).get("methodology") or {})
        if not known or known.get("read") or Path(known["path"]).exists():
            return
        context = self.context(event.session_id)
        if not context.primary or context.primary == known["path"]:
            return
        with self.store.transaction() as state:
            session = self._session(state, event.session_id)
            if (session.get("methodology") or {}).get("path") != known["path"]:
                return  # a parallel hook has already done this; keep what it recorded
            session["methodology"] = {
                "path": context.primary, "lines": context.primary_lines, "ranges": [], "read": False}
            self.store.commit(state, {"event": "methodology_read_required",
                                      "session_id": event.session_id,
                                      "path": context.primary, "source": "upgrade"})

    def _methodology_pre_tool(self, event: CoreEvent, classes: list[str]) -> CoreResponse | None:
        """Record reads of PM-001; deny the first changes until it has been read."""
        if "methodology" in self.builtin_off():
            return None
        self._refresh_methodology(event)
        with self.store.transaction() as state:
            session = self._session(state, event.session_id)
            known = session.get("methodology")
            if not known or known.get("read"):
                return None
            found = [r for tool in event.tools for r in read_ranges(tool, known["path"], known["lines"])]
            if found:
                known["ranges"] = [list(r) for r in known["ranges"]] + [list(r) for r in found]
                known["read"] = covered(known["ranges"], known["lines"])
                self.store.commit(state, {"event": "methodology_read" if known["read"]
                                          else "methodology_read_partial",
                                          "session_id": event.session_id,
                                          "ranges": [list(r) for r in found]})
                if known["read"]:
                    return None
            if not any(c in CHANGE_CLASSES for c in classes):
                return None
            count = int(session.get("methodology_denials", 0))
            session["methodology_denials"] = count + 1
            self.store.commit(state, {"event": "methodology_unread_change_denied" if count < 2
                                      else "methodology_unread_change_allowed",
                                      "session_id": event.session_id})
            detail = {"path": known["path"], "lines": known["lines"]}
        if count < 2:
            return CoreResponse(self._decision(Outcome.CORRECT, Reason.AUTHORITY_MISSING), "deny",
                                "methodology-read-required", detail=detail)
        return None

    def _methodology_stop(self, event: CoreEvent, session: dict) -> CoreResponse | None:
        known = session.get("methodology")
        if not known or known.get("read") or "methodology" in self.builtin_off():
            return None
        count = int(session.get("methodology_corrections", 0))
        with self.store.transaction() as state:
            self._session(state, event.session_id)["methodology_corrections"] = count + 1
            self.store.commit(state, {"event": "methodology_read_correction" if count < 2
                                      else "methodology_unread", "session_id": event.session_id})
        detail = {"path": known["path"], "lines": known["lines"]}
        if count < 2:
            return CoreResponse(self._decision(Outcome.CORRECT, Reason.AUTHORITY_MISSING), "block",
                                "methodology-read-required", detail=detail)
        if count == 2:
            return CoreResponse(self._decision(Outcome.BLOCK, Reason.CORRECTION_EXHAUSTED), "none",
                                "methodology-unread", detail=detail)
        return None

    def _stop(self, event: CoreEvent) -> CoreResponse:
        self._refresh_methodology(event)
        with self.store.transaction() as state:
            session = dict(self._session(state, event.session_id))
        if session.get("closure") and not session.get("type1"):
            count = int(session.get("closure_corrections", 0))
            with self.store.transaction() as state:
                live = self._session(state, event.session_id)
                live["closure_corrections"] = count + 1
                if count >= 2:
                    live["closure"] = False
                self.store.commit(state, {"event": "closure_correction" if count < 2
                                          else "closure_unresolved", "session_id": event.session_id})
            if count < 2:
                return self._record(event, CoreResponse(
                    self._decision(Outcome.CORRECT, Reason.AUTHORITY_MISSING), "block",
                    "closure-type1-required", detail={"command": self.type1_command}))
            # The turn ends here, so a change without a checkpoint is marked now (v0.4.1).
            also = []
            if (session.get("changed") and not session.get("checkpoint")
                    and "checkpoint" not in self.builtin_off()):
                reason = (session.get("overrides") or {}).get("checkpoint")
                self._mark_unverified(f"checkpoint overridden: {reason}" if reason
                                      else "closure ended without a checkpoint")
                if not reason:
                    also.append({"message_class": "completion-unresolved"})
            return self._record(event, CoreResponse(
                self._decision(Outcome.BLOCK, Reason.CORRECTION_EXHAUSTED), "none", "closure-unresolved",
                detail={"also": also}))
        unread = self._methodology_stop(event, session)
        if unread is not None and unread.action == "block":
            return self._record(event, unread)
        reply = self._reply_gate(event, session)
        if reply is not None and reply.action == "block":
            return self._record(event, reply)
        response = self._checkpoint_gate(event, session)
        # Every notice of this Stop reaches the user, not only the first (v0.4.1). A blocked turn
        # comes back to Stop, where the reply and the methodology are checked again.
        if response.action != "block":
            for notice in (reply, unread):
                if notice is None:
                    continue
                if response.message_class == "none":
                    response = replace(response, message_class=notice.message_class, detail=notice.detail)
                else:
                    also = [*response.detail.get("also", []), {"message_class": notice.message_class,
                                                                **notice.detail}]
                    response = replace(response, detail={**response.detail, "also": also})
        return self._record(event, response)

    def _turn_watch(self) -> dict | None:
        """What turn rules compare at the end of the turn (D-OWN-13): the required files and the
        project's git state. None when there are no turn rules."""
        rules = self.rules().turn_rules
        if not rules or self.project_root is None:
            return None
        return {"git": _git_fingerprint(self.project_root),
                "files": {r.requires: _file_hash(self.project_root / r.requires) for r in rules}}

    def _turn_breaches(self, session: dict) -> list:
        rules = self.rules().turn_rules
        before = session.get("turn_watch")
        if not rules or not before or self.project_root is None:
            return []
        if before.get("git") is not None:
            # Only changes inside this project count (work in another folder or worktree does not).
            changed = _git_fingerprint(self.project_root) != before["git"]
        else:
            changed = bool(session.get("changed"))
        if not changed:
            return []
        breached = []
        for rule in rules:
            then = before["files"].get(rule.requires)
            now = _file_hash(self.project_root / rule.requires)
            # A missing required file is a breach too, so a wrong path cannot silently disable the rule.
            if now is None or now == then:
                breached.append(rule)
        return breached

    def _reply_gate(self, event: CoreEvent, session: dict) -> CoreResponse | None:
        """Conversation rules (D-OWN-08): check the assistant's final reply, and turn rules
        (D-OWN-13): files that must change in a turn that changed files."""
        text = event.reply or ""
        rules = self.rules().reply_rules
        breached = [r for r in rules if r.breached(text)] if text.strip() else []
        breached += self._turn_breaches(session)
        if not breached:
            return None
        overrides = dict(session.get("overrides") or {})
        corrections, warnings, applied = [], [], []
        for rule in breached:
            if rule.action == "correct" and overrides.get(rule.id.lower()):
                applied.append(rule.id)
            elif rule.action == "correct":
                corrections.append(rule)
            else:
                warnings.append(rule)
        found = [{"rule": r.id, "message": r.message} for r in corrections + warnings]
        count = int(session.get("reply_corrections", 0))
        with self.store.transaction() as state:
            live = self._session(state, event.session_id)
            for rule_id in applied:
                self.store.commit(state, {"event": "override_applied", "rule": rule_id,
                                          "session_id": event.session_id,
                                          "reason": overrides[rule_id.lower()]})
            if warnings:
                notes = list(live.get("reply_notes") or [])
                notes += [n for n in ({"rule": r.id, "message": r.message} for r in warnings)
                          if n not in notes]
                live["reply_notes"] = notes
                self.store.commit(state, {"event": "reply_rule_warned", "session_id": event.session_id,
                                          "rules": [r.id for r in warnings]})
            if corrections:
                live["reply_corrections"] = count + 1
                self.store.commit(state, {"event": "reply_rule_correction" if count < 2
                                          else "reply_rule_unresolved",
                                          "session_id": event.session_id,
                                          "rules": [r.id for r in corrections]})
        if corrections and count < 2:
            return CoreResponse(self._decision(Outcome.CORRECT, Reason.POLICY_CONFLICT), "block",
                                "reply-rule-correction",
                                detail={"rules": [{"rule": r.id, "message": r.message}
                                                  for r in corrections]})
        if corrections:
            return CoreResponse(self._decision(Outcome.BLOCK, Reason.CORRECTION_EXHAUSTED), "none",
                                "reply-rule-unresolved", detail={"rules": found})
        if warnings:
            return CoreResponse(self._decision(Outcome.ALLOW, Reason.ALLOWED), "none",
                                "reply-rule-warning", detail={"rules": found})
        return None

    def _checkpoint_gate(self, event: CoreEvent, session: dict) -> CoreResponse:
        if (not session.get("changed") or (session.get("closure") and session.get("type1"))
                or "checkpoint" in self.builtin_off()):
            # A closing turn is covered by the closure report and its Type 1 (LC05).
            return (CoreResponse(
                self._decision(Outcome.ALLOW, Reason.ALLOWED), "none"))
        reason = (session.get("overrides") or {}).get("checkpoint")
        if reason and not session.get("checkpoint"):
            with self.store.transaction() as state:
                self.store.commit(state, {"event": "override_applied", "rule": "checkpoint",
                                          "session_id": event.session_id, "reason": reason})
            self._mark_unverified(f"checkpoint overridden: {reason}")
            return (CoreResponse(
                self._decision(Outcome.ALLOW, Reason.ALLOWED), "none", "override-applied",
                detail={"rule": "checkpoint", "reason": reason}))
        decision = self.completion.evaluate(
            checkpoint_consumed=bool(session.get("checkpoint")),
            correction_count=int(session.get("correction_count", 0)),
        )
        if decision.outcome == Outcome.CORRECT:
            with self.store.transaction() as state:
                live = self._session(state, event.session_id)
                live["correction_count"] = int(live.get("correction_count", 0)) + 1
                self.store.commit(state, {"event": "completion_correction",
                                          "session_id": event.session_id})
            return (CoreResponse(
                decision, "block", "completion-checkpoint-required"))
        if decision.outcome == Outcome.BLOCK:
            # Bounded: never trap the user in a loop. Report and let the turn end.
            self._mark_unverified("checkpoint unresolved after correction")
            return (CoreResponse(decision, "none", "completion-unresolved"))
        return (CoreResponse(decision, "none"))
