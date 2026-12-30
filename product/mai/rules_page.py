"""What MAI enforces in one project, in plain words, for the user (D-OWN-32).

Shown in the MAI window, and in the console by a guided installation for one project.
Built from the rules MAI really loads, so the list and the enforcement cannot differ.
"""
from __future__ import annotations

import os
import re
from typing import Any

from .core.rules import PromptRule, ReplyRule, RuleSet, TurnRule
from .settings import FIXED_RULE, REMOVABLE_RULES

_TITLE_RE = re.compile(r"^##[ \t]+\S+[ \t]+[—-][ \t]*(.+)$", re.M)

TEXT = {
    "en": {
        "heading": "What MAI enforces in this project",
        "always": "Always",
        "yours": "Your rules",
        "none": "None yet. Open MAI from its icon to add one.",
        "ignored": "Not active - MAI could not read these",
        "limit": "MAI recognizes common commands and checks text by the words you chose. "
                 "It is a safety net, not a lock: some ways around it are not caught.",
        "builtin": {
            "mai-files": ("MAI's files are off-limits to the assistant",
                          "The assistant may not change or delete MAI's files: the .mai folder in this project and "
                          "MAI's own folder. No approval opens this; you change rules and settings here, in the MAI "
                          "window. Changes to the app settings that switch MAI on wait until you write: "
                          "MAI approve config. A program that changes MAI's files without naming them is not "
                          "caught."),
            "outgoing": ("Nothing goes out without you",
                         "Pushing, merging, releasing or publishing waits until you write: MAI approve push "
                         "(or publish)."),
            "methodology": ("Methodology first",
                            "In each new conversation MAI sends the assistant to read the working methodology before "
                            "its first change, and sends it back up to twice if it did not."),
            "checkpoint": ("Changes are checked",
                           "After changing files, the assistant must record how it checked the change. MAI sends it "
                           "back up to twice; if that does not help, you are told."),
        },
        "summary": {
            "ask": ("A conversation ends in order", "When you finish, the assistant asks whether to write {0}."),
            "always": ("A conversation ends in order", "When you finish, the assistant writes {0}."),
        },
        "ending": {"both": "feedback on the work by the method, and a short summary for the next conversation",
                   "feedback": "feedback on the work by the method",
                   "summary": "a short summary for the next conversation"},
        "protected": ("Protected files", "These change only after you write MAI approve write: {0}"),
        "reply:correct": "Checked in every reply. A reply that breaks it goes back to be corrected, up to twice.",
        "reply:warn": "Checked in every reply. You are told when it is broken.",
        "turn:correct": "Checked when the assistant changes files: it must also update {0}.",
        "turn:warn": "Checked when the assistant changes files: you are told if {0} was not updated.",
        "prompt": "The assistant is reminded of it when your message is about this.",
        "deny": "Blocked. To allow it once, write: MAI override {0} <reason>",
        "warn": "Allowed, but you get a notice and it is recorded.",
        "allow": "MAI does not ask for its own approval line for this.",
        "approve": "Waits until you write: MAI approve {0}",
        "guidance": "The assistant is told this rule. MAI does not check it.",
    },
    "he": {
        "heading": "מה MAI אוכף בפרויקט הזה",
        "always": "תמיד",
        "yours": "הכללים שלך",
        "none": "עדיין אין. כדי להוסיף כלל, פתח את MAI מהאייקון שלו.",
        "ignored": "לא פעילים - MAI לא הצליח לקרוא אותם",
        "limit": "MAI מזהה פקודות נפוצות ובודק טקסט לפי המילים שבחרת. הוא רשת ביטחון, לא מנעול: "
                 "יש דרכים לעקוף אותו שהוא לא יזהה.",
        "builtin": {
            "mai-files": ("הקבצים של MAI אסורים לעוזר",
                          "העוזר לא יכול לשנות או למחוק את הקבצים של MAI: התיקייה ‎.mai‎ בפרויקט הזה והתיקייה של "
                          "MAI עצמו. שום אישור לא פותח את זה; את הכללים וההגדרות משנים כאן, בחלון MAI. שינוי "
                          "בהגדרות האפליקציה שמפעילות את MAI מחכה עד שתכתוב: MAI approve config. תוכנה שמשנה את "
                          "הקבצים של MAI בלי לציין אותם בשם לא נתפסת."),
            "outgoing": ("שום דבר לא יוצא החוצה בלעדיך",
                         "העלאה (push), מיזוג, שחרור גרסה או פרסום מחכים עד שתכתוב: MAI approve push (או publish)."),
            "methodology": ("קודם המתודולוגיה",
                            "בכל שיחה חדשה MAI שולח את העוזר לקרוא את מתודולוגיית העבודה לפני השינוי הראשון, "
                            "ומחזיר אותו לזה עד פעמיים אם לא קרא."),
            "checkpoint": ("שינויים נבדקים",
                           "אחרי שינוי קבצים העוזר חייב לרשום איך בדק את השינוי. MAI מחזיר אותו לזה עד פעמיים; "
                           "אם זה לא עזר, תקבל הודעה."),
        },
        "summary": {
            "ask": ("שיחה מסתיימת בצורה מסודרת", "כשאתה מסיים, העוזר שואל אם לכתוב {0}."),
            "always": ("שיחה מסתיימת בצורה מסודרת", "כשאתה מסיים, העוזר כותב {0}."),
        },
        "ending": {"both": "משוב מתודולוגי על השיחה וסיכום קצר לשיחה הבאה",
                   "feedback": "משוב מתודולוגי על השיחה", "summary": "סיכום קצר לשיחה הבאה"},
        "protected": ("קבצים מוגנים", "משתנים רק אחרי שתכתוב MAI approve write: {0}"),
        "reply:correct": "נבדק בכל תשובה. תשובה שמפרה את הכלל חוזרת לתיקון, עד פעמיים.",
        "reply:warn": "נבדק בכל תשובה. אם הכלל הופר, תקבל הודעה.",
        "turn:correct": "נבדק כשהעוזר משנה קבצים: הוא חייב לעדכן גם את {0}.",
        "turn:warn": "נבדק כשהעוזר משנה קבצים: תקבל הודעה אם {0} לא עודכן.",
        "prompt": "העוזר מקבל תזכורת לכלל כשההודעה שלך עוסקת בזה.",
        "deny": "חסום. כדי לאפשר פעם אחת, כתוב: MAI override {0} ואחריו את הסיבה",
        "warn": "מותר, אבל תקבל הודעה והדבר נרשם.",
        "allow": "MAI לא מבקש על זה את שורת האישור שלו.",
        "approve": "מחכה עד שתכתוב: MAI approve {0}",
        "guidance": "העוזר מקבל את הכלל. MAI לא בודק אותו.",
    },
}


def system_language() -> str:
    """'he' when Windows, its regional format or an installed keyboard is Hebrew, else 'en'."""
    if os.name != "nt":
        return "en"
    import ctypes

    keyboards = (ctypes.c_void_p * 32)()
    count = ctypes.windll.user32.GetKeyboardLayoutList(32, keyboards)
    used = [ctypes.windll.kernel32.GetUserDefaultUILanguage(), ctypes.windll.kernel32.GetUserDefaultLCID(),
            *(int(k or 0) & 0xFFFF for k in keyboards[:count])]
    hebrew = 0x0D  # primary language id
    return "he" if any(language & 0x3FF == hebrew for language in used) else "en"


def _effect(rule: Any, text: dict[str, Any]) -> str:
    if isinstance(rule, ReplyRule):
        return text[f"reply:{rule.action}"]
    if isinstance(rule, TurnRule):
        return text[f"turn:{rule.action}"].format(rule.requires)
    if isinstance(rule, PromptRule):
        return text["prompt"]
    if rule.action.startswith("approve:"):
        return text["approve"].format(rule.action.split(":", 1)[1])
    return text[rule.action].format(rule.id)


def builtin_items(language: str, summary: str, protected: list[str],
                  off: frozenset[str] = frozenset(), ending: str = "both") -> list[dict[str, Any]]:
    """Every built-in rule with its ID; ``removed`` for the ones the user removed (O2).

    "mai-files" is fixed (O3); the files chosen with --protect are the user's own choice, not an
    initial rule, so they are not removed here either.
    """
    text = TEXT[language]
    items = [{"id": rule_id, "title": title, "text": body, "fixed": rule_id == FIXED_RULE,
              "removable": rule_id in REMOVABLE_RULES, "removed": rule_id in off}
             for rule_id, (title, body) in text["builtin"].items()]
    if protected:
        title, body = text["protected"]
        items.append({"id": "protected", "title": title, "text": body.format(", ".join(protected)),
                      "fixed": False, "removable": False, "removed": False})
    shown = summary if summary in text["summary"] else "ask"
    if summary in text["summary"] or "summary" in off:
        title, body = text["summary"][shown]
        items.append({"id": "summary", "title": title, "text": body.format(text["ending"][ending]), "fixed": False,
                      "removable": True, "removed": "summary" in off})
    return items


def builtin_rules(language: str, summary: str, protected: list[str],
                  off: frozenset[str] = frozenset(), ending: str = "both") -> list[tuple[str, str]]:
    """(title, what it does) of the built-in rules in force."""
    return [(i["title"], i["text"]) for i in builtin_items(language, summary, protected, off, ending) if not i["removed"]]


def described(rules: RuleSet, language: str) -> list[tuple[str, str, str]]:
    """(rule ID, the user's own title, what MAI does about it) for every loaded rule."""
    text = TEXT[language]
    titles = {rule_id.lower(): match.group(1).strip() for rule_id, body, _ in rules.texts
              if (match := _TITLE_RE.search(body))}
    loaded = [*rules.reply_rules, *rules.turn_rules, *rules.prompt_rules, *rules.rules]
    items = [(r.id, titles.get(r.id.lower()) or getattr(r, "message", "") or r.id, _effect(r, text)) for r in loaded]
    items += [(rule_id, titles.get(rule_id.lower()) or rule_id, text["guidance"])
              for rule_id, _, enforced in rules.texts if not enforced]
    return items


def as_text(rules: RuleSet, summary: str, protected: list[str], off: frozenset[str] = frozenset(),
            ending: str = "both") -> str:
    """The same list for the console, in English."""
    text = TEXT["en"]
    lines = [text["heading"] + ":"]
    lines += [f"  - {title}. {body}" for title, body in builtin_rules("en", summary, protected, off, ending)]
    lines.append(text["yours"] + ":")
    lines += [f"  - {title}: {body}" for _, title, body in described(rules, "en")] or [f"  {text['none']}"]
    if rules.problems:
        lines += [text["ignored"] + ":", *(f"  - {p}" for p in rules.problems)]
    lines.append(text["limit"])
    return "\n".join(lines)
