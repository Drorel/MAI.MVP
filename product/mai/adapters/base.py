"""Shared hook adapter: parsing helpers and native output rendering.

Claude Code and Codex use the same hook output shapes
(``hookSpecificOutput.additionalContext``, ``permissionDecision: deny``,
``{"decision": "block"}`` for Stop and ``systemMessage`` for user notices),
so rendering lives here and subclasses only map the input payload.
"""
from __future__ import annotations

import hashlib
import json
import os
from typing import Any

from ..core.events import CoreEvent, CoreResponse, NativeToolEvent

EVENT_KINDS = {
    "SessionStart": "session_start",
    "UserPromptSubmit": "prompt_submit",
    "PreToolUse": "pre_tool",
    "PermissionDenied": "tool_denied",  # Claude Code only: it did not run a call that MAI had allowed
    "Stop": "stop",
}


# R3 (v0.3.2): the user-level hook's notice in a conversation opened inside a project folder.
OUTSIDE_TEXT = {
    "en": "MAI is not active in this conversation: it was opened in a folder inside the project {0}. "
          "Claude starts MAI only in a conversation opened in exactly that folder. To work with MAI, "
          "open a new conversation there.",
    "he": "MAI לא פעיל בשיחה הזו: היא נפתחה בתיקייה שבתוך הפרויקט {0}. Claude מפעיל את MAI רק "
          "בשיחה שנפתחת בדיוק בתיקייה הזו. כדי לעבוד עם MAI, פתח שיחה חדשה שם.",
}


class HookContractError(ValueError):
    pass


def absolute(path: Any, cwd: str) -> Any:
    """Resolve a tool's relative path against the session cwd, not the hook's."""
    if not isinstance(path, str) or not path:
        return path
    path = os.path.expanduser(path) if path.startswith("~") else path  # ~ is the user's folder, not cwd/~
    return path if os.path.isabs(path) else os.path.join(cwd, path)


def action_digest(tool_name: str, tool_input: dict[str, Any], cwd: str) -> str:
    """What makes two calls the same action: the tool, its arguments and the folder. The description of a
    shell command is left out: it is the assistant's own words about the command, and does nothing.
    Any other tool's description is content, so it counts."""
    shell = tool_name in ("Bash", "PowerShell")
    given = {k: v for k, v in tool_input.items() if not (shell and k == "description")}
    return hashlib.sha256(json.dumps([tool_name, given, cwd], sort_keys=True).encode("utf-8")).hexdigest()


def last_assistant_text(path: str, tail_bytes: int = 2_000_000) -> str | None:
    """Text of the assistant entries after the last user entry in a JSONL transcript.

    Claude Code records tool results as user entries, so this is the final
    message of the turn. Unreadable or unknown formats give None (no check).
    """
    try:
        with open(path, "rb") as handle:
            handle.seek(0, os.SEEK_END)
            size = handle.tell()
            handle.seek(max(0, size - tail_bytes))
            lines = handle.read().decode("utf-8", errors="replace").splitlines()
    except OSError:
        return None
    parts: list[str] = []
    for line in reversed(lines):
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        kind = entry.get("type") if isinstance(entry, dict) else None
        if kind == "user":
            break
        if kind != "assistant":
            continue
        content = (entry.get("message") or {}).get("content")
        if isinstance(content, str):
            parts.append(content)
        elif isinstance(content, list):
            parts.append("\n".join(b.get("text", "") for b in content
                                   if isinstance(b, dict) and b.get("type") == "text"))
    text = "\n".join(p for p in reversed(parts) if p)
    return text or None


def _read_pm001(response: CoreResponse) -> str:
    return (f"MAI: read the methodology PM-001 in full ({response.detail.get('lines')} lines) before "
            f"you continue: {response.detail.get('path')}. MAI checks that every part of it was read. "
            "Then continue with the user's request under it.")


def _he(response: CoreResponse) -> bool:
    """MM-UR-07: user notices in Hebrew when the runtime says so; English otherwise."""
    return response.detail.get("language") == "he"


class HookAdapter:
    platform_id = "generic"
    shell_name = "bash"

    # Whether the platform passes a PreToolUse additionalContext on to the assistant.
    pre_tool_context = False

    def __init__(self, *, checkpoint_command: str) -> None:
        self.checkpoint_command = checkpoint_command

    # ----------------------------------------------------------------- input
    @classmethod
    def translate(cls, payload: Any) -> Any:
        """The platform's payload in the shared shape (None: MAI has nothing to do with it)."""
        return payload

    def finalize(self, kind: str, answer: dict[str, Any], ok: bool = True) -> dict[str, Any]:
        """The shared answer in the platform's own output shape."""
        return answer

    def tools(self, tool_name: str, tool_input: dict[str, Any], cwd: str) -> tuple[NativeToolEvent, ...]:
        raise NotImplementedError

    def turn_id(self, payload: dict[str, Any]) -> str | None:
        value = payload.get("turn_id") or payload.get("prompt_id")
        return value if isinstance(value, str) and value else None

    def parse(self, payload: Any) -> CoreEvent:
        if not isinstance(payload, dict):
            raise HookContractError("hook input must be a JSON object")
        name = payload.get("hook_event_name")
        kind = EVENT_KINDS.get(name)
        if kind is None:
            raise HookContractError(f"unsupported hook event: {name!r}")
        session_id, cwd = payload.get("session_id"), payload.get("cwd")
        if not (isinstance(session_id, str) and session_id and isinstance(cwd, str) and cwd):
            raise HookContractError("session_id and cwd are required")
        tools: tuple[NativeToolEvent, ...] = ()
        digest = None
        if kind == "pre_tool":
            tool_name, tool_input = payload.get("tool_name"), payload.get("tool_input")
            if not (isinstance(tool_name, str) and tool_name and isinstance(tool_input, dict)):
                raise HookContractError("PreToolUse requires tool_name and object tool_input")
            tools = self.tools(tool_name, tool_input, cwd)
            digest = action_digest(tool_name, tool_input, cwd)
        return CoreEvent(
            kind=kind, platform=self.platform_id, session_id=session_id, cwd=cwd,
            turn_id=self.turn_id(payload),
            source=payload.get("source") if isinstance(payload.get("source"), str) else None,
            prompt=payload.get("prompt") if isinstance(payload.get("prompt"), str) else None,
            transcript_path=payload.get("transcript_path") if isinstance(payload.get("transcript_path"), str) else None,
            tools=tools,
            tool_use_id=payload.get("tool_use_id") if isinstance(payload.get("tool_use_id"), str) else None,
            action_digest=digest,
            stop_hook_active=bool(payload.get("stop_hook_active", False)),
            reply=self.reply(payload) if kind == "stop" else None,
        )

    def reply(self, payload: dict[str, Any]) -> str | None:
        """The assistant's final message: from the payload, else from the transcript."""
        value = payload.get("last_assistant_message")
        if isinstance(value, str):
            return value
        path = payload.get("transcript_path")
        return last_assistant_text(path) if isinstance(path, str) and path else None

    # ---------------------------------------------------------------- output
    def render(self, kind: str, response: CoreResponse) -> dict[str, Any]:
        message = response.message_class
        if kind == "session_start":
            if message == "methodology-context" and response.context:
                return {"hookSpecificOutput": {"hookEventName": "SessionStart",
                                               "additionalContext": response.context}}
            if message == "methodology-unavailable":
                reason = response.detail.get("reason", "unknown")
                return {
                    "systemMessage": (f"MAI: לא ניתן היה לאמת את המתודולוגיה ({reason}); MAI אינו פעיל "
                                      "בשיחה הזו. פעולות מוגנות נשארות שמורות." if _he(response) else
                                      f"MAI: the methodology could not be verified ({reason}); "
                                      "MAI is not active for this session. Protected actions stay guarded."),
                    "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext":
                        f"MAI could not verify its methodology ({reason}). Tell the user that MAI "
                        "methodology is not active in this session." + (
                            "" if response.detail.get("outgoing_off") else
                            " Protected external actions still require the user's approval.")},
                }
            return {}
        if kind == "prompt_submit":
            approvals = response.detail.get("approvals") or []
            overrides = response.detail.get("overrides") or {}
            rejected = response.detail.get("rejected_overrides") or []
            parts = []
            if approvals:
                parts.append("MAI recorded the user's approval for one action of each kind in "
                             f"this turn: {', '.join(approvals)}.")
            if response.detail.get("closure"):
                parts.append(response.detail["closure"])
            if response.detail.get("rules_changed"):
                parts.append(response.detail["rules_changed"])
            if response.detail.get("summary"):
                parts.append(response.detail["summary"])
            for note in response.detail.get("reply_notes") or []:
                parts.append(f"MAI: your previous reply did not follow project rule {note['rule']}: "
                             f"{note['message']} Apply it from now on.")
            for rule_id, text in response.detail.get("reminders") or []:
                parts.append(f"MAI reminder - project rule {rule_id} applies to this message:\n{text}")
            if overrides:
                parts.append("MAI recorded the user's emergency override for this turn only: "
                             + "; ".join(f"{rule} (reason: {why})" for rule, why in overrides.items())
                             + ". The methodology itself is unchanged.")
            out: dict[str, Any] = {}
            if parts:
                out["hookSpecificOutput"] = {"hookEventName": "UserPromptSubmit",
                                             "additionalContext": " ".join(parts)}
            not_taken = response.detail.get("not_taken") or []
            if not_taken:
                lines = "; ".join(f"'{line}'" for line in not_taken)
                out["systemMessage"] = (
                    f"MAI: השורה {lines} לא נקלטה. אישור הוא שורה נפרדת, בדיוק כך: MAI approve push "
                    "(או publish, write, config). עקיפה: MAI override <מזהה כלל> <סיבה>." if _he(response) else
                    f"MAI: the line {lines} was not taken. An approval is a line of its own, exactly: "
                    "MAI approve push (or publish, write, config). An override: MAI override <rule ID> <reason>.")
            if rejected:
                out["systemMessage"] = " ".join(filter(None, (out.get("systemMessage"), (
                    "MAI: העקיפה לא הוחלה עבור " + ", ".join(rejected) + ". כתבו בשורה נפרדת "
                    "'MAI override <מזהה כלל> <סיבה>'; חובה לציין סיבה." if _he(response) else
                    "MAI: override not applied for " + ", ".join(rejected)
                    + ". Use 'MAI override <rule ID> <reason>' on its own line; a reason is required."))))
            return out
        if kind == "pre_tool":
            if response.action == "deny" and message == "methodology-read-required":
                return {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                        "permissionDecision": "deny",
                        "permissionDecisionReason": _read_pm001(response)}}
            if response.action == "deny" and message == "mai-call-form":
                return {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                        "permissionDecision": "deny",
                        "permissionDecisionReason": "MAI: MAI's checkpoint, summary and Type 1 commands run only "
                        "alone, exactly in the form MAI gave you: nothing before them (no cd) and nothing after "
                        "them (no ;, &&, |, 2>&1 or exit-code check), with the text in one pair of quotes and in plain "
                        "words: no backticks, $(, ${ or %...% and no escaped quotes inside it. This one was not "
                        "run. Run it again now in that form."}}
            if response.action == "deny" and message == "mai-files-banned":
                # O3 (v0.3.2): fixed; no approval line, override or rule opens it.
                return {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                        "permissionDecision": "deny",
                        "permissionDecisionReason": "MAI: you may not change or delete MAI's files (this "
                        "project's .mai folder and MAI's own folder) or run MAI's install, uninstall, settings "
                        "or window commands, and no approval line opens this. A command that names those files "
                        "may only read them, alone and in a plain form, for example: cat <file>, Get-Content "
                        "<file>, ls <folder> or grep <text> <file>, with no other command chained to it and no "
                        "output written there. If you only meant to read, run the read that way. If the user "
                        "wants a change, tell them, in their language, that they make it themselves in the "
                        "MAI window (the MAI icon)."}}
            if response.action == "deny" and message == "rule-denied":
                rule = response.detail.get("rule")
                text = (f"MAI rule '{rule}' blocks this action. {response.detail.get('message') or ''} "
                        f"If the user wants an exception this time, they write on its own line: "
                        f"MAI override {rule} <reason>. Do not write it yourself.").replace("  ", " ")
                return {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                               "permissionDecision": "deny",
                                               "permissionDecisionReason": text}}
            if response.action == "deny" and message == "type1-needs-type2-decision":
                return {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                        "permissionDecision": "deny",
                        "permissionDecisionReason": "MAI: the Type 1 assessment must state exactly one "
                        "Type 2 decision, 'Recommended: Yes' or 'Recommended: No', with its reason. "
                        "Fix the file and save it again."}}
            if response.action == "deny" and message == "type1-unreadable":
                return {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                        "permissionDecision": "deny",
                        "permissionDecisionReason": "MAI could not read the Type 1 file "
                        f"{response.detail.get('file')}. Write it first, then save it again."}}
            if response.action == "deny" and message == "checkpoint-needs-verification":
                return {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                        "permissionDecision": "deny",
                        "permissionDecisionReason": "MAI: the checkpoint must say how you verified "
                        "the change (for example which tests or checks you ran and their result). "
                        "Verify if you have not, then run the checkpoint again with that summary."}}
            if response.action == "deny":
                approval = response.detail.get("approval", "write")
                reason = response.decision.reason.value
                text = (f"MAI: protected action ({response.detail.get('action_class')}) needs the "
                        f"user's approval in this turn. Ask the user to reply with a line "
                        f"'MAI approve {approval}'; do not write it yourself. If the command only "
                        f"reads or checks, run that part as a separate command. [{reason}]")
                return {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                               "permissionDecision": "deny",
                                               "permissionDecisionReason": text}}
            if message == "rule-warning":
                notes = "; ".join(f"{w['rule']}: {w['message'] or 'see the rule'}"
                                  for w in response.detail.get("warnings", []))
                shown: dict[str, Any] = {"systemMessage": f"אזהרת כלל של MAI – {notes}" if _he(response)
                                         else f"MAI rule warning - {notes}"}
                if self.pre_tool_context:
                    shown["hookSpecificOutput"] = {"hookEventName": "PreToolUse", "additionalContext":
                                                   f"MAI rule warning (the action was allowed) - {notes}"}
                return shown
            if message == "uncertain-warning":
                return {"systemMessage": (
                    "MAI: לא ברור אם הפקודה הזו מפרסמת או פורסת משהו מחוץ למחשב; היא לא נחסמה. "
                    "נרשמה לבדיקה מתודולוגית." if _he(response) else
                    "MAI: not sure whether this command publishes or deploys outside this computer; "
                    "it was not blocked. Recorded for methodology review.")}
            return {}
        if kind == "tool_denied":
            return {}  # MAI only takes note; the app's own decision stands
        if kind == "stop":
            answer = self._render_stop(response)
            for item in response.detail.get("also") or []:  # more notices of the same Stop (v0.4.1)
                more = self._render_stop(CoreResponse(response.decision, "none", item.get("message_class", "none"),
                                                      detail={**item, "language": response.detail.get("language")}))
                if more.get("systemMessage"):
                    answer["systemMessage"] = " ".join(filter(None, (answer.get("systemMessage"),
                                                                     more["systemMessage"])))
            return answer
        raise HookContractError(f"unsupported output event: {kind}")

    def _render_stop(self, response: CoreResponse) -> dict[str, Any]:
        message = response.message_class
        if response.action == "block" and message == "methodology-read-required":
            return {"decision": "block", "reason": _read_pm001(response)}
        if message == "methodology-unread":
            return {"systemMessage": (
                "MAI: העוזר לא קרא את המתודולוגיה (PM-001) בשיחה הזו גם אחרי תיקון; העבודה לא "
                "מתנהלת לפיה. מומלץ: בקשו ממנו לקרוא אותה עכשיו." if _he(response) else
                "MAI: the assistant has not read the methodology (PM-001) in this conversation, "
                "even after correction, so the work is not following it. Recommended: ask it to "
                "read it now.")}
        if response.action == "block" and message == "reply-rule-correction":
            broken = "; ".join(f"{r['rule']}: {r['message']}" for r in response.detail.get("rules", []))
            return {"decision": "block", "reason":
                    f"MAI: your reply does not follow the project's conversation rules - {broken} "
                    "Give a corrected reply now that follows the rule. If the user wants an "
                    "exception this time, they write on its own line: MAI override <rule ID> <reason>."}
        if message in {"reply-rule-unresolved", "reply-rule-warning"}:
            broken = "; ".join(f"{r['rule']}: {r['message']}" for r in response.detail.get("rules", []))
            if _he(response):
                lead = ("עדיין אינה עומדת בכלל של הפרויקט גם אחרי תיקון"
                        if message == "reply-rule-unresolved" else "לא עמדה בכלל של הפרויקט")
                return {"systemMessage": f"MAI: תשובת העוזר {lead} – {broken} נרשם."}
            lead = ("still does not follow a project rule after correction"
                    if message == "reply-rule-unresolved" else "did not follow a project rule")
            return {"systemMessage": f"MAI: the assistant's reply {lead} - {broken} Recorded."}
        if response.action == "block" and message == "completion-checkpoint-required":
            return {"decision": "block", "reason":
                    "MAI: you changed project files in this turn but have not recorded a "
                    "completion checkpoint. Verify the change (run the relevant tests or "
                    "checks), then run, as a command of its own (MAI does not count a "
                    f"checkpoint chained with other commands): {self.checkpoint_command} - "
                    "and then finish."}
        if response.action == "block" and message == "closure-type1-required":
            return {"decision": "block", "reason":
                    "MAI: this is a formal closure. Before ending, write the Type 1 assessment "
                    "(installed template), include the Type 2 decision, and save it with: "
                    f"{response.detail.get('command')} - then finish with END OF CONVERSATION."}
        if message == "closure-unresolved":
            return {"systemMessage": (
                "MAI: השיחה נסגרה בלי הערכת Type 1 (לא נפתר גם אחרי תיקון). מומלץ: בקשו "
                "מהעוזר להשלים אותה לפני שתסגרו שוב." if _he(response) else
                "MAI: the conversation was closed without a Type 1 assessment (unresolved after "
                "correction). Recommended: ask the assistant to complete it before closing again.")}
        if message == "completion-unresolved":
            return {"systemMessage": (
                "MAI: התור הסתיים בלי נקודת ביקורת של השלמה (לא נפתר גם אחרי תיקון). מומלץ: "
                "בקשו מהעוזר לאמת את השינוי ולרשום נקודת ביקורת, או, אם במקרה הזה אין בה צורך, "
                "כתבו בשורה נפרדת: MAI override checkpoint <סיבה>." if _he(response) else
                "MAI: this turn ended without a completion checkpoint (unresolved after "
                "correction). Recommended: ask the assistant to verify the change and record a "
                "checkpoint, or, if this case should skip it, write on its own line: "
                "MAI override checkpoint <reason>.")}
        if message == "override-applied":
            return {"systemMessage": (
                f"MAI: נקודת הביקורת דולגה לפי העקיפה שלכם ({response.detail.get('reason')}); נרשם."
                if _he(response) else
                f"MAI: completion checkpoint skipped by your override ({response.detail.get('reason')}); recorded.")}
        return {}

    def render_unavailable(self, kind: str, *, protected: bool, reason: str,
                           language: str = "en") -> dict[str, Any]:
        """Fail-open notice; protected actions stay denied (no false enforcement)."""
        notice = f"MAI enforcement is inactive ({reason}); ordinary work may continue."
        shown = (f"האכיפה של MAI אינה פעילה ({reason}); אפשר להמשיך בעבודה רגילה."
                 if language == "he" else notice)
        if kind == "pre_tool" and protected:
            return {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": "MAI is unavailable, so this protected action "
                                                f"cannot be approved now ({reason})."}}
        if kind == "session_start":
            return {"systemMessage": shown,
                    "hookSpecificOutput": {"hookEventName": "SessionStart",
                                           "additionalContext": notice}}
        return {}
