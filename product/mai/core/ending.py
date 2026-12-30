"""How a user ends a conversation: the formal closure words and the short informal messages."""
from __future__ import annotations

import re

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
_TAG_RE = re.compile(r"</?[A-Za-z][^<>]{0,200}>")


def line_that_ends(prompt: str) -> bool:
    """One line of the message is an end signal. In Claude's cloud a message may arrive with other text around it."""
    prompt = _TAG_RE.sub("\n", prompt).strip()
    parts = [prompt, *(line.strip() for line in prompt.splitlines())]
    return bool(CLOSURE_RE.search(prompt)) or any(part and len(part) <= END_MAX and END_RE.match(part) for part in parts)


# What the assistant writes at the end. The feedback is the short form of the Type 1 assessment: the same
# questions, in the conversation itself. It changes no rule and no methodology (PM-001-LC06).
_SUMMARY = "a short summary (outcome, decisions, open items, next step)"
_FEEDBACK = ("short feedback on how this conversation went by the working method: what worked well; effort, delay or "
             "rework of the user that could have been avoided; where you did not follow the method or the user's rules; "
             "and, only where the conversation shows it, one thing that the user could do differently. At most eight "
             "lines, each point with what happened. Be honest about your own faults, and do not invent points")
CONTENT = {"summary": _SUMMARY, "feedback": _FEEDBACK, "both": f"two parts, (1) {_FEEDBACK}; and (2) {_SUMMARY}"}
NAMES = {"summary": "a short summary", "feedback": "feedback on the work by the method",
         "both": "feedback on the work by the method and a short summary"}
