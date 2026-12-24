# Project rules — <project name>

Your own methodology rules for working with the AI assistant, in the PM-001 format
(D-OWN-05). Save this file as `.mai/Project-Rules.md` in the project (or as
`Project-Rules.md` in MAI's home folder for all projects).

**Every conversation in this project follows the same rules.** MAI finds the project
from the conversation's folder, so you cannot give one conversation different rules
from another in the same project. For different rules, use a separate project folder.

The easiest way to write rules is the rule builder: open `MAI-Rule-Builder.html`
(next to this file) in your browser, pick from the lists, and download the file.
Or copy one of the example rules below and change it.

- MAI gives every rule's full text to the assistant at the start of each conversation.
- A rule with an **Enforcement** block is also enforced by MAI, in the conversation
  (the assistant's replies, your messages) or on the assistant's actions.
  A rule without one is guidance only, and MAI tells the assistant so.
- The assistant may not change this file (MAI's fixed rule, v0.3.2): change rules in the MAI window.
- A broken rule is reported and ignored; the other rules stay active.

## GEN-001 — Evidence before claiming done

**Trigger:** The assistant says that work is done, fixed, checked or verified.

**Required Application:** Show the evidence in the same reply: what was checked or run, and its result. If something was not checked, say so.

**Evidence / Gate:** MAI checks each reply: a completion claim without evidence words is sent back to be corrected.

**Failure Response:** You claimed completion without evidence. Add what you checked and its result, or say it was not checked.

**Enforcement:**
- When: reply
- Action: correct
- Reply: \b(done|completed|finished|fixed|verified|works)\b|הושלם|בוצע|תוקן|עובד
- Unless: \b(evidence|checked|tested|ran|result|verified by|source)\b|בדקתי|הרצתי|תוצאה|ראיה

## GEN-002 — Every reply names the next step

**Trigger:** The assistant ends a reply.

**Required Application:** End the reply with the next step: what happens next and who does it.

**Evidence / Gate:** MAI checks each reply for a next step and tells the owner and the assistant when it is missing.

**Failure Response:** Name the next step at the end of your reply.

**Enforcement:**
- When: reply
- Action: warn
- Unless: \b(next step|next:)|הצעד הבא|השלב הבא

## GEN-003 — A recommendation comes with its reason and an alternative

**Trigger:** The assistant recommends something.

**Required Application:** Give the reason, and at least one alternative with its trade-off, so the owner decides.

**Evidence / Gate:** MAI checks each reply: a recommendation without a reason or alternative is sent back to be corrected.

**Failure Response:** Give the reason for your recommendation and at least one alternative.

**Enforcement:**
- When: reply
- Action: correct
- Reply: \b(recommend|should|best option)\b|ממליץ|מומלץ
- Unless: \b(because|reason|trade-?off|alternative)\b|כי |סיבה|חלופה

## ORG-001 — Use the organization's approved sources and templates

**Trigger:** The owner asks for a report, summary, document or proposal.

**Required Application:** Use the organization's approved templates, terms and sources. Name the source for every fact that is not common knowledge.

**Evidence / Gate:** MAI reminds the assistant of this rule whenever the owner's message asks for a document.

**Failure Response:** Use the approved template and name your sources.

**Enforcement:**
- When: prompt
- Action: remind
- Prompt: \b(write|draft|prepare|create|make)\b.{0,40}\b(report|summary|document|proposal)\b|\bsummari[sz]e\b|(כתוב|תכתוב|תכין|הכן|נסח|תנסח).{0,40}(דוח|סיכום|מסמך|הצעה)|סכם

## GEN-004 — Ask when the request is unclear

**Trigger:** A request can reasonably be read in more than one way, or a needed fact is missing.

**Required Application:** Ask one short question before acting. Do not fill gaps with assumptions that change the result.

**Evidence / Gate:** Assumptions that matter are stated, or were confirmed by the owner.

**Failure Response:** Stop and ask the owner instead of guessing.

## ACT-001 — Approved documents change only with the owner's approval

**Trigger:** The assistant is about to change a document that the owner has approved.

**Required Application:** Propose the change and wait for the owner's approval. Do not edit an approved document on your own initiative.

**Evidence / Gate:** The edit runs only when the owner's message has MAI approve write.

**Failure Response:** This document is approved. Describe the change you propose and ask the owner to approve it (MAI approve write).

**Enforcement:**
- Action: approve:write
- Intents: filesystem.write
- Paths: Approved/**

## ACT-002 — No deleting files without the owner

**Trigger:** The assistant is about to delete a file.

**Required Application:** Do not delete files. Ask the owner, or move the file to an archive folder instead.

**Evidence / Gate:** Delete commands are blocked unless the owner overrides this rule for one turn.

**Failure Response:** Deleting files is not allowed. Ask the owner, or move the file to an archive folder instead.

**Enforcement:**
- Action: deny
- Commands: (^|[\s;&|(])(rm|rmdir|del|erase|rd|Remove-Item|ri)\b

## ACT-003 — Nothing is sent or published without the owner's approval

**Trigger:** The assistant is about to send, upload, publish or release anything outside this computer.

**Required Application:** Show the owner what will be sent and where, and wait for approval.

**Evidence / Gate:** The action runs only when the owner's message has MAI approve publish.

**Failure Response:** Sending or publishing needs the owner's approval. Show what will be sent and where, and ask for MAI approve publish.

**Enforcement:**
- Action: approve:publish
- Intents: external.publish, shell.uncertain

## ACT-004 — Record only decisions the owner made

**Trigger:** The assistant changes a decision register.

**Required Application:** Record only decisions the owner actually made, with who decided and when. Proposals go in a separate open-questions list.

**Evidence / Gate:** Every change to a decision register is flagged to the assistant and recorded in MAI's log.

**Failure Response:** You are changing a decision register. Record only the owner's own decisions, with who decided and when.

**Enforcement:**
- Action: warn
- Intents: filesystem.write
- Paths: **/*Decision*.md

---

## Enforcement — what you can write

**When** (one line, `- When:`; default `action`):

| When | MAI checks | Actions you can use |
|---|---|---|
| `reply` | each reply of the assistant, at the end of its turn (Stop hook) | `correct` — the reply is sent back to be corrected, up to 2 times, then recorded as unresolved; you can allow it once with `MAI override <rule ID> <reason>`. `warn` — you see a notice, the assistant is told at your next message, and it is recorded. |
| `prompt` | your message, when you send it (UserPromptSubmit hook) | `remind` — the rule's text is given to the assistant with that message. |
| `turn` | the end of each turn in which the assistant changed files (Stop hook) | `correct` or `warn`, as for `reply`. Write `- Requires: <path in the project>`: the turn breaks the rule when that file did not change. Use it for a status file or log that must stay current. |
| `action` | each command, file edit or tool call, before it runs (PreToolUse hook) | `deny`, `warn`, `allow`, `approve:push`, `approve:publish`, `approve:write`, `approve:config` (table below) |

**Matching a reply or a message** — regular expressions, case-insensitive:

| Field | For | Meaning |
|---|---|---|
| `Reply` | `reply` | The reply breaks the rule when it contains this. Leave it out to check every reply. |
| `Unless` | `reply` | …unless it also contains this (what shows the rule was followed). At least one of `Reply`/`Unless` is needed. |
| `Prompt` | `prompt` | Your message contains this. |

Text checks look for words or patterns; they are a safety net, not a judge of quality.
Write both English and Hebrew forms when you work in both (`\bdone\b|הושלם`).

**Actions** (`When: action`):

| Action | What happens |
|---|---|
| `deny` | The action is blocked. The assistant sees the rule's Failure Response. You can allow it for one turn with `MAI override <rule ID> <reason>`. |
| `warn` | The action runs; the assistant sees the Failure Response as a warning and MAI records it. |
| `approve:push` · `approve:publish` · `approve:write` · `approve:config` | The action runs only if your message in this turn has `MAI approve <kind>` on its own line (one use). |
| `allow` | MAI no longer asks for its approval line on these actions, for example when GitHub already asks for approval before a merge. Only for `- Intents: git.publish` (push) and/or `external.publish` (merge, release, publish); never for file edits or MAI's own files. `deny` rules still apply. Example: `- Intents: git.publish, external.publish` and `- Action: allow`. |

**Match an action** (one or more; all that you write must match):

| Field | Meaning | Example |
|---|---|---|
| `Intents` | Kinds of action, comma-separated (list below) | `filesystem.write, filesystem.delete` |
| `Paths` | Files, relative to the project folder. `*` stays within one folder, `**` crosses folders. Only for file actions. Comma-separated. | `Approved/**, Policies/*.md` |
| `Commands` | A regular expression on the shell command (best-effort) | `\b(Send-MailMessage|sendmail)\b` |

**Intents:**

| Intent | Covers |
|---|---|
| `filesystem.write` | creating or changing a file |
| `filesystem.delete` | deleting a file with the assistant's file tools |
| `external.publish` | sending or publishing outside the machine (release, upload, package publish…) |
| `shell.uncertain` | a command that sounds external (deploy, release, upload) but MAI cannot tell |
| `git.publish` | pushing commits to a shared repository |
| `git.local_commit` | saving a commit |
| `git.local` | other local version-control changes (branch, merge, reset…) |
| `shell.local` | any other local command |
