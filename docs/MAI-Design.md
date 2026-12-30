Describes: MAI v0.6.0

# MAI — Design

**Status:** Current technical design. It implements the approved [requirements](MAI-Requirements.md).

This is the one current design document of MAI (Methodology And I). It describes the product as it works in the version named above, and it is updated together with every change of the product. The package build stops when the first line does not name the version that is being built.

| Document version | Product version | Date | What changed |
|---|---|---|---|
| 0.1 | 0.3.3 | 2026-12-23 | First consolidated text, checked against the code, with a traceability table (section 13). |
| 0.2 | 0.4.1 | 2026-12-23 | Gemini through Antigravity CLI (v0.4.0); the fixes of v0.4.1 (approval line, hook settings and protected files by shell, failure, Stop notices, full rule text, approval digest, damaged save marker); the window in the default browser. |
| 0.3 | 0.5.0 | 2026-12-24 | The help panel of the MAI window and one help text for the panel and the guides (window help design v0.1, approved). The installed methodology folder has no `&` in its name, so the assistant can read every file in it (section 8). Codex and Antigravity: what was tested live (section 12). |
| 0.4 | 0.5.1 | 2026-12-25 | An approval comes back when Claude Code reports that it did not run the call (sections 3 and 5). Two methodology files about MAI's own project are not installed (section 4). |
| 0.5 | 0.5.2 | 2026-12-25 | Removal from one, several or all projects in one run (section 10). An override of a `deny` rule comes back, and a change needs no checkpoint, when Claude Code reports that it did not run the call (sections 3 and 5). |
| 0.6 | 0.6.0 | 2026-12-29 | Ordinary Claude conversations through a plugin file (new section 15, conversation plugin design v0.2, approved). The window changes the rules for all projects (section 10). |
| 0.7 | 0.6.0 | 2026-12-30 | At the end of a conversation the user chooses feedback, a summary or both (sections 9 and 15). The window shows PM-001 and lets the user keep an own version of its digest (sections 4 and 10) (D-OWN-98). |

**Consolidates:** General Design v0.1 and v0.3, Claude Platform Amendment v0.2 and Window Amendment v0.1 (all approved), and the working designs of the rule interface, conversation summary, localization, assessments, v0.3.2, v0.3.3 and the Antigravity adapter (v0.4.0). The approved originals are unchanged and are kept in the project's development records. What the product must do: [MAI-Requirements.md](MAI-Requirements.md).

Paths such as `mai/core/runtime.py` are inside `product/`.

## 1. Overview

MAI enforces a methodology on the conversation between a human and an LLM. The conversation stays in Claude Code, Codex or Antigravity CLI (Gemini). Each of these apps can run a command, called a hook, at fixed points of a conversation. MAI is that command.

```text
Claude Code, Codex or Antigravity
   | hook event (JSON on standard input)
   v
Adapter            native event -> neutral event
   v
Runtime (MEM)      rules, approvals, state, evidence -> decision
   v
Adapter            decision -> native answer (JSON on standard output)
   |
   v
The app adds text for the assistant, refuses an action, or sends the reply back
```

- There is no service and no daemon. Each hook event starts one short Python process.
- MAI makes no call to a language model and no network connection. Only the window opens a local address on the same computer.
- The runtime does not know which app it serves. The same rule therefore gives the same decision in every app.
- MAI uses only Python's standard library.

## 2. Parts

| Part | Files | What it does |
|---|---|---|
| Command line | `mai_cli.py`, `mai/cli.py` | Entry point of the hooks; installs and removes; writes the apps' hook settings; status, settings, Type 2 commands |
| Adapters | `mai/adapters/` | Read each app's hook input and write its output (`claude_code.py`, `codex.py`, `antigravity.py`); the texts of MAI's notices |
| Assembly | `mai/assembly.py` | Builds the runtime for one project; writes the text given at session start |
| Runtime | `mai/core/runtime.py` | Handles the hook events and decides |
| Normalizer | `mai/core/normalizer.py` | Turns a tool call or shell command into a neutral kind of action |
| Rules | `mai/core/rules.py` | Loads the user's rules and matches them |
| Approvals | `mai/core/authority.py`, `mai/core/external_action.py` | One-use approvals; protected paths |
| State and evidence | `mai/core/state.py` | One state file and one hash-chained event record for each project |
| Methodology binding | `mai/core/binding.py`, `mai/installation.py` | Installed copy of the methodology, its digests, and the project's link to it |
| Checkpoint strategy | `mai/core/strategies.py` | The limit of two corrections |
| Settings | `mai/settings.py` | Language, summary, removed built-in rules |
| List of rules | `mai/rules_page.py` | What MAI enforces in a project, in plain words |
| Window | `mai/window/` | Local window for projects, rules and settings, with a help panel |
| Ordinary conversations | `mai/conversation/` | Makes the plugin file, and holds the code that runs in Claude's cloud (section 15) |
| Help text | `mai/help/` | `answers.json`, the one source of the help panel and of the guides' shared answers; its check |
| Setup | `setup/` | Guided installation and removal for the package |
| Help | `help/` (top folder) | User guide, and a check that only reads |
| Methodology | `Methodology/` (top folder) | The methodology itself. PM-001 is its main document |

`mai/core/repository.py`, `MethodologyRuntime.start` and `ExternalActionGuard.evaluate` are kept from an earlier stage. The running product does not call them.

## 3. The flow of one turn

| Point | Hook | What MAI does |
|---|---|---|
| The conversation starts, resumes, is cleared or compacted | `SessionStart` | Verifies the methodology, then gives the assistant the session text (section 4) |
| The user sends a message | `UserPromptSubmit` | Starts a new turn. Reads approval and override lines, a closure signal and an end-of-conversation signal. Adds the user's reminders. Detects the language |
| The assistant is about to use a tool | `PreToolUse` | Classifies the action and allows or refuses it (below) |
| Claude Code's auto mode did not run a call that MAI had let through | `PermissionDenied` (Claude Code only) | Gives back the approval or override that the call used, and drops the change that the call was counted as (section 5). Answers nothing: the app's decision stands |
| The assistant finishes its reply | `Stop` | Checks what is still missing, and lets the turn end or sends the assistant back (below) |

**Antigravity.** It has no hook for the user's message alone: its first `PreInvocation` of a turn (`invocationNum` 0) plays that part. A hook cannot show the user a message there; MAI's notices go to the assistant, which is told to pass them on. Its shell is Windows PowerShell.

**Before a tool runs**, in this order; the first one that applies decides:

1. MAI's own checkpoint, summary or Type 1 command in a wrong form is refused, with the right form.
2. A change to MAI's own files is refused (section 8).
3. PM-001 has not been read in full: a change is refused, at most twice in a turn.
4. MAI's own checkpoint, summary or Type 1 command is recorded.
5. The user's `deny` rules refuse. Protected actions and `approve` rules need an approval; so does a shell command that changes the hook settings or a protected file (section 8). A tool call that needs approvals of several kinds runs only when all of them were given.
6. A command that only sounds like publishing is allowed. The user sees a warning, and it is recorded. A commit in the same line still marks the turn as changed.
7. The action is allowed. A file change or a local commit marks the turn as changed.

**When the assistant finishes**, in this order:

1. After a closure signal: a Type 1 assessment must have been saved.
2. PM-001 must have been read in full.
3. The user's rules for replies and for required files.
4. If the turn changed files: a completion checkpoint must have been recorded after the last change.

Each of these sends the assistant back at most twice in a turn. Then it is recorded and the turn can end. MAI never holds a conversation in an endless loop.

- A closure without a saved Type 1 assessment ends the turn after the two corrections, without the other three checks. A change without a checkpoint is then marked unverified, and the user is told.
- A turn that was closed with a saved Type 1 assessment needs no checkpoint; the closure report covers it.
- When the assistant is sent back, the first check that applies decides. When the turn ends, the user sees every notice of that end: the checkpoint first, then a reply rule, then PM-001.

A folder that is not a MAI project gets no output from the hook.

## 4. Methodology

`Methodology/` is copied at installation to MAI's folder, with a manifest that holds a SHA-256 for each document. Each project has a `binding.json` that names the installation, the baseline, the profile, the protocols and the manifest. Nothing is copied into the project.

Two files that the baseline names are not installed (v0.5.1): MAI's operating profile and MAI-LOC-001. They describe only the project that develops MAI, and an assistant in another project could take its repository rules for its own. The session text says that they do not apply. The `profile_id` in the binding is therefore `none`.

At session start MAI verifies binding, manifest and every document. If anything does not match, MAI says that it is not active and gives no methodology text. Otherwise the assistant gets (on Antigravity, also the line to tell the user that MAI is active here):

- where the methodology is, and that PM-001 must be read in full;
- what MAI enforces, which approval words exist, and which built-in rules the user removed;
- the exact checkpoint command;
- a short digest of PM-001: the user's own version when there is one, else the approved digest, only when the installed PM-001 has the SHA-256 that it was approved for;
- continuity: an unverified earlier change, the last conversation summary, the user's rules, and up to five recent checkpoints.

MAI keeps this text under 10,000 characters, the limit of Claude Code. Old checkpoints are dropped first. For each rule the assistant gets its full text and where MAI checks it, and the rules of `rules.json` in words. If the rules do not fit, the text says so and names the rule files to read.

**The user's own digest** (v0.6.0). The user may change the digest in the window. The change is kept as `methodology-digest.md` in MAI's folder: the date, the SHA-256 of the original that it started from, and the text. The approved digest and PM-001 stay as installed and verified. The assistant gets the user's text instead of the original, in the language the user wrote, with a note that it wins where it differs from PM-001. The limit is 4,500 characters, so that the text at the start of a conversation is not cut by MAI's own part. The user's rules come first: when they are long, the end of the digest is cut, as with the original. The text then names the file, for the assistant to read. When MAI's original changes later, the window says so. A damaged file counts as none. What MAI enforces does not follow from this text: only rules are enforced. This is the user's guidance for their own work, not a change of PM-001, which still goes through PM-000.

**Reading PM-001.** MAI records which lines of PM-001 the assistant reads, with the Read tool or common shell commands (`cat`, `sed -n`, `head`, `tail`, `Get-Content`). Commands that count, search or pipe the file do not count as reading. The duty starts again after a new, cleared or compacted conversation.

## 5. Actions and approvals

The normalizer gives each tool call one kind:

| Kind | Meaning |
|---|---|
| `git.publish` | `git push`, also through common indirect forms |
| `external.publish` | PR merge, release, package publish, changing calls of `gh api`, and MCP tools whose names sound like publishing or sending |
| `filesystem.write` | A file change by the app's file tools, or a shell command that changes the hook settings or a protected file (section 8) |
| `git.local_commit`, `git.local`, `git.read_or_local` | Local Git work |
| `shell.uncertain` | A command with a word such as deploy or upload that MAI does not recognize |
| `shell.local`, `observe`, `tool.other`, `filesystem.read` | Ordinary work |
| `mai.files`, `mai.call_form`, `mai.checkpoint`, `mai.summary`, `mai.type1` | MAI's own files and commands |

Commands are never executed or expanded in order to classify them. A command that MAI cannot read as one simple command, and that mentions a push, is treated as a push. A second, more lenient reading can only add the mark "this also changes the project"; it never makes a decision weaker.

**Approval.** The user writes a line of its own in a message:

| Line | Opens |
|---|---|
| `MAI approve push` | one push |
| `MAI approve publish` | one merge, release or publish |
| `MAI approve write` | one change of a protected file, or one action of an `approve:write` rule |
| `MAI approve config` | one change of the apps' hook settings |

An approval is bound to the project, the conversation, the turn and the kind. It works once, ends with the turn, and expires after one hour at the latest. It covers one tool call and is not bound to one command or file: a call that holds several pushes uses one approval.

**When the app does not run the call** (v0.5.1). MAI decides before the tool runs, and the app's own check comes after it. A call that MAI let through may therefore never run. Before v0.5.1 its approval was gone all the same: Claude Code stopped an approved push, asked for the identical call once more, and MAI refused it.

What each app reports:

| App | It did not run the call | It ran the call |
|---|---|---|
| Claude Code | `PermissionDenied`, with the `tool_use_id` of the call: only when auto mode stopped it, also when auto mode gave no verdict. Nothing when the user declines, a `deny` rule matches or another hook refuses | `PostToolUse`, or `PostToolUseFailure` when the command ran and failed |
| Codex | Nothing documented | `PostToolUse`, also for a command that failed |
| Antigravity | Nothing documented | `PostToolUse`, with the same call ID |

Three ways were compared:

1. **Count the approval when the call ran.** Not chosen. Until the report comes the approval would be open, so two calls sent together could both pass on one approval, and a report that never comes would leave it open.
2. **Allow an identical repeat in the same turn.** Not chosen. MAI would also allow it after the first call ran, so one approval would cover two pushes.
3. **Count it when MAI lets the call through, and give it back only when the app reports that it did not run this call.** Chosen. Without a report the approval stays used, so every doubt ends in asking the user again, never in a second action.

How it works: the state keeps which call (`tool_use_id`) used which approvals, with a digest of the call: the tool, its arguments and the folder, without the free-text description of a shell command. A `PermissionDenied` for that call, in the same turn, gives the approvals back for a call with the same digest only. A report counts once. A new message or a new or cleared conversation drops both lists. The approval keeps its one-hour limit and its recovery epoch. MAI does not ask Claude Code to try again; whether a repeat runs is still the app's decision. A command that names MAI's hook program is refused (section 8), so the assistant cannot send such a report by mistake. A script that runs the program without the command naming it is not caught; it could forge a report, as it could already forge a user message. That is the best-effort limit of the shell check (R-10), not a security boundary.

Codex and Antigravity keep the old behaviour, because they report nothing to act on; the hooks file for Codex is unchanged, so its users are not asked to approve the hooks again. The hook needs Claude Code 2.1.89 or later; versions before 2.1.101 ignore a whole settings file with an event name they do not know, so on a version before 2.1.89 MAI would not run at all.

- The approval is the whole line: the words (`MAI approve`, or `MAI אשר` / `MAI מאשר`) and the kind, with only space around them and a final full stop. A line that only starts like one, such as `MAI approve push? no, not yet`, approves nothing, and the user is told the exact form. Windows line ends (CR LF) count like any other.
- Only a digest of each approval's random value is kept, in the record and in the project's `state.json`.

**Override.** `MAI override <rule ID> <reason>`, also a whole line whose rule ID ends at a space, skips one rule in this turn: a `deny` rule for one action, a `correct` rule or `checkpoint` for the rest of the turn. The reason is required and recorded.

All the overrides and approvals that a call needs are taken together, in one transaction (v0.5.2). When one is missing nothing is taken, so a call that MAI refuses for want of something else does not use up an override, and two calls sent together cannot share one. An override counts only for calls of its own turn. When Claude Code reports that it did not run the call, the override comes back in the same way as an approval: once, in the same turn, for the identical call only (v0.5.2).

**A change that did not run** (v0.5.2). MAI counts a write or commit as a change when it lets the call through, and then asks for a checkpoint. The state keeps the IDs of the calls counted since the last checkpoint. When Claude Code reports that one did not run, its ID is dropped; when none is left, the turn stands as it did before them. A call without an ID, or without such a report, always counts. A checkpoint command counts when it reaches MAI, also when the app then does not run it: MAI records its text before the command would run.

**Protected files.** `install --protect <path>` on the command line names project files that wait for `MAI approve write`. The window shows them but does not set them. The check is exact for the app's file tools. A shell command that names such a file and does more than read waits for the approval too, best effort as in section 8.

## 6. Built-in rules

| ID | What it does | The user can remove it |
|---|---|---|
| `mai-files` | The assistant may not change MAI's own files (section 8) | No |
| `outgoing` | Push, merge, release and publish wait for approval | Yes |
| `methodology` | PM-001 is read before the first change | Yes |
| `checkpoint` | A turn that changed files records how the change was checked | Yes |
| `summary` | At the end of a conversation, feedback, a summary or both are offered | Yes |

The user removes or restores a rule for one project, in the window. The choice is in `builtin.json` in MAI's folder. The runtime, the window and the session text read the same file. An open conversation is told once about a change.

**Checkpoint.** The assistant runs `mai_cli.py checkpoint "<what changed and how it was verified>"`. The hook records it; the command itself only prints a line. Text without a word that says how the change was verified is refused. Only MAI's installed `mai_cli.py` counts, run by a Python given with its full path or by name. Some wrapped forms are accepted: a change of folder before it, an echo of the exit code after it. `git status` before it is sent back with the right form, because it can run a program set in the repository.

## 7. The user's rules

Rules are read on every event, in this order: `rules.json` and `Project-Rules.md` in MAI's folder (all projects), then `.mai/rules.json` and `.mai/Project-Rules.md` in the project. Rule IDs must be unique; a later duplicate is ignored and reported. A rule that MAI cannot read is reported and ignored, and the others stay active. One case is quieter:

- A rule with neither an Enforcement block nor a Required Application is ignored, and the assistant is not told. The window shows it as not read.

A rule is written in the PM-001 format:

```markdown
## GEN-002 — Every reply names the next step

**Trigger:** The assistant ends a reply.

**Required Application:** End the reply with the next step and who does it.

**Failure Response:** Name the next step at the end of your reply.

**Enforcement:**
- When: reply
- Action: correct
- Unless: \b(next step|next:)
```

Without an Enforcement block a rule is guidance: the assistant is told the rule, and told that MAI does not check it. The rule ends at the next heading of its level or at a line of dashes.

| When | Checked | Actions | Fields |
|---|---|---|---|
| `reply` | the final reply of a turn | `correct`, `warn` | `Reply` (breaks the rule when found), `Unless` (keeps the rule when found); at least one |
| `turn` | the end of a turn that changed the project | `correct`, `warn` | `Requires`: a file that must also change |
| `prompt` | the user's message | `remind` | `Prompt` |
| `action` (default) | a tool call, before it runs | `deny`, `warn`, `allow`, `approve:push`, `approve:publish`, `approve:write`, `approve:config` | `Intents`, `Paths`, `Commands`; all that are given must match |

- Patterns are regular expressions. Those for replies and messages ignore case.
- A reminder gives the assistant the first 1,500 characters of the rule, without a notice that it was cut.
- In `Paths`, `*` stays in one folder and `**` crosses folders. Paths apply only to the file tools.
- `allow` waives MAI's own approval line, only for `git.publish` and `external.publish`, and only for a plain command.
- In a Git project a `turn` rule compares the Git state at the start and the end of the turn, so it sees changes by any program. Without Git it sees only what MAI itself recognized as a change.

The full reference and examples are in `product/templates/MAI-Project-Rules-Template.md`. `MAI-Rule-Builder.html`, next to it, is a form that works offline.

## 8. MAI's own files

The assistant may not change the project's `.mai` folder or MAI's folder, or run MAI's `install`, `uninstall`, `settings`, `window` and `type2 record` commands. No approval, override or rule opens this. The user makes these changes in the window or in their own terminal, where no hook runs.

- **File tools:** exact, for every path under these folders.
- **Shell commands:** a command that names these folders, or runs inside them, is allowed only when every part is a known read-only command in a plain form. `git add`, `git commit` and MAI's own `status` command are allowed too. Anything else is refused, so a harmless command is refused now and then. A separator (`;`, `&`, `|`) inside quotes is refused too, because the quotes may only look paired. Therefore the installed copy of the methodology folder `Procedures & Profiles` is named `Procedures and Profiles` (v0.5.0); the approved source keeps its name. `rg`, the usual search in Codex, is not a listed reader: a search that names `.mai` is refused, and the assistant goes on without it.
- **Not caught:** a program or script that changes the files without naming them in the command, a name built inside the command, and a wildcard that does not start with `.mai`. This guards against ordinary mistakes. It is not a security boundary against an assistant that looks for a way round.

The apps' hook settings (`.claude/settings.json`, `.claude/settings.local.json`, `.codex/hooks.json`, `.codex/config.toml`, `.agents/hooks.json`, `~/.gemini/config/hooks.json`, `~/.gemini/config/config.json`, `~/.gemini/settings.json`, and the user-level and managed ones) also hold the user's own settings. A change therefore waits for `MAI approve config` instead of being refused:

- **File tools:** exact.
- **Shell commands** (v0.4.1): the same strict check as for MAI's files. A command that names one of these files, or names the folder that holds them with a command that removes or moves it, and does more than read waits for `MAI approve config`. Reading them stays free. A command that names a protected file in the same way waits for `MAI approve write`.
- **Not caught:** the same as for MAI's files, and also a copy into the settings folder as a whole (`cp -r x/. .claude/`, `robocopy`, `git checkout main -- .claude`), `git clean` or `git stash -u` removing an untracked settings file, and a command run from inside `~/.claude`. When MAI itself fails, settings under a custom `CLAUDE_CONFIG_DIR` are not guarded by shell.
- **Caught too often:** a read chained with another command (`cat .claude/settings.json && npm test`) or written to a file waits too, and so does a command that only reads a settings file through another program (`python -c`, an editor) or names `.codex/config.toml` as an argument.
- A folder given to `--protect` covers every file in it for the file tools (v0.4.1); the shell check covers protected files only. When MAI itself fails, a shell command that names a protected folder is refused too.

## 9. End of a conversation, assessments and language

**End of a conversation.** `summary` says when: `ask` (default), `always` or `never`. `ending` says what (v0.6.0): `both` (default), `feedback` or `summary`. When a short message only ends the conversation ("done for today", "סיימנו להיום"), MAI tells the assistant, once in a conversation, to ask or to write.

- The **feedback** is a short form of the Type 1 assessment, in the reply itself: what worked well, avoidable effort of the user, where the assistant did not follow the method or the rules, and, only with evidence, one thing the user could do differently. It is the assistant's own view of its work, it is not saved, and it changes no rule. With `both`, its main lesson goes into the summary in one line.
- The **summary** is saved for the next conversation.
- In a formal closure the Type 1 assessment is the feedback, so only the summary is asked about.

The words are in `core/ending.py`, for the computer and for the plugin. No hook runs when a conversation is simply left. The next conversation gets the last summary, up to 800 characters.

**Type 1.** The user starts formal closure with a line of its own: `Close chat`, `Close session`, `Final closure`, `סגור שיחה` or `סגירה סופית`. The assistant writes a Type 1 assessment from the installed template and saves it with `mai_cli.py type1 <file>`. It must hold exactly one decision, `Recommended: Yes` or `Recommended: No`, on a Type 2 assessment.

**Type 2.** An independent assessment in a separate context. `type2 list` shows what is waiting. `type2 prepare` makes a folder with a copy of the transcript, its SHA-256, the template and a brief. The user opens a new conversation there. `type2 record` stores the report. The user runs these commands; no command runs the assessor.

**Language.** What the user sees is in Hebrew or English: the `language` setting, or with `auto` the language of the latest message, which counts as Hebrew when at least a third of its words are Hebrew. Texts for the assistant are in English, and it is told to relay them in the user's language.

## 10. Installation, files and window

The package holds the setup files, the product, `Methodology/` and Windows' embeddable Python 3.14.9 (64-bit). `Install-MAI.cmd` runs on that Python, copies it into MAI's folder and continues on the copy, so the extracted package can be deleted. It installs or updates MAI, renews every registered project (one whose folder is away then is renewed at its next conversation), adds an icon on the desktop and in the Start menu, and opens the window. PATH does not change.

```text
%LOCALAPPDATA%\MAI\                 (another folder with MAI_HOME)
  installation.json                 identity, version, secret for approvals
  settings.json                     language, end of a conversation
  methodology-digest.md             the user's own digest, when there is one
  methodology-history\              the last 20 versions of it
  conversation-plugin.json          the last plugin file: number, date, digest, path
  rules-history\                    the last 20 versions of the rules for all projects
  Project-Rules.md, rules.json      the user's rules for all projects (optional)
  app\                              the installed program
  python\<version>-<digest>\        MAI's own Python
  store\                            methodology and manifest
  logs\                             errors of the hooks; hook input, only when tracing is on
  projects\<id>\                    one folder for each project:
    project.json, binding.json      its path, protected files and methodology link
    builtin.json                    built-in rules the user removed
    state\                          state.json, evidence.jsonl, quarantine
    summaries\, assessments\, type2\, rules-history\
```

In a project MAI writes only `.claude/settings.local.json`, `.codex/hooks.json` or `.agents/hooks.json` (one key, `mai`), and `.mai/Project-Rules.md` when the user makes a rule in the window. It keeps the user's own entries in those files.

**Sub-folder notice.** Claude Code on Windows loads a project's hooks only when the conversation opens in exactly the project folder. While at least one project uses MAI with Claude, MAI keeps one more hook in the user's own Claude settings. It says that MAI is not active when a conversation opens in a folder inside a project. Everywhere else it is silent. Antigravity behaves the same and gets the same notice from one entry, `mai-outside`, in the user's `~/.gemini/config/hooks.json`. Codex has no such notice.

**Window.** A page in the user's default browser (v0.4.1), served by a local process that ends shortly after the window closes. The address is on `127.0.0.1`, on a random port. It opens with a key that works once and is exchanged for a second key that only the page holds; every request for data or a change needs that key, the exact host name and the page's own origin. The empty page itself needs only the host name. A rule is saved only if the loader that enforcement uses reads it back as entered and every other rule stays as it was. The last 20 versions of the file are kept. If the file changed in the meantime, nothing is overwritten. The rules for all projects have a screen of their own (v0.6.0), with the same form and checks; there a rule ID that any project already uses is refused, because it would switch that project's rule off. Rules in the `rules.json` of all projects are shown there, not edited. The **Methodology** screen (v0.6.0) shows the digest and the whole PM-001, in the Hebrew window as MAI's Hebrew translations (`mai/digests/he/`, only when they belong to the installed PM-001) with a button for the English source. Only the digest can be edited; the page draws the text as text, never as HTML.

The browser is the one the user chose in Windows for web addresses. MAI takes only the program's path from its registered command line, and only an existing `.exe` with a full path; it never runs the rest of that line. It does not check that the program is a browser: whoever can change the user's choice of browser decides what starts. A Chromium browser that supports it (Chrome, Edge, Brave, Vivaldi and the like) gets a window of its own (`--app`); any other, such as Firefox, a normal tab. When none is found or it does not start: Python's own choice of browser, which on Windows asks Windows to open the address as usual, and Edge only if that fails.

**Help panel** (v0.5.0, window help design v0.1). The **Help** button in the window's menu, or F1, opens a panel on the side opposite the menu. It stays open between screens and has, for the current screen, "What to do here now" (steps chosen by what the screen shows), common questions, general questions, and where the guide and the help conversation are.

- **One text.** `mai/help/answers.json` holds every step and question in Hebrew and English. The server puts it into the page as data when the window opens (a `<script type="application/json">` with no `<`, `>` or `&`), so there is no new address and no new action. `help/layout/Guide-HE.html` and `Guide-EN.html` are the guides with places for answers; `tools/make_guides.py` fills them, and the filled guides are kept in the repository. A test fails, and the help kit's build stops, when a guide differs from what the layout and the answers make.
- **Show me.** A step or question may name a control (`data-help` in the page). "Show me" opens a closed section if needed, scrolls the control into view and outlines it for six seconds. It never clicks, focuses or fills anything. A control that is not on the screen is said to be missing; nothing else is outlined. In a narrow window the panel covers the page and closes when "show me" is pressed.
- **State.** A step may depend on marks the page draws (`data-help-state`: for example `no-rules`, `codex`, `unverified`, `kind-reply`).
- **Only explains.** The panel's code calls no address and changes no form or setting; the help text is shown as text, never as HTML. A test checks both, and that every control and mark the help names exists in the page and every answer has both languages.
- The panel has no button that opens the help conversation; it says where the help kit is. Its voice is the masculine singular of the rest of MAI.

**Removal.** `Uninstall-MAI.cmd` lists the projects where MAI is active. The user names one, several (`1,3` or `2-4`) or `all`, sees the chosen list, and writes `yes`; any other answer removes nothing. MAI then removes its hooks project by project. A settings file is written beside the old one and then takes its place, so a failed write leaves it as it was. The result is read back from the settings files: a project counts as removed only when the write gave no error and the hooks in the file, read again, no longer name MAI. A project that fails, for any reason, is reported and the next one goes on. The run ends with the projects where MAI is still active, those whose settings cannot be read, damaged records, and projects on a drive that is not connected now. The exit code is 2 when a project failed, when the answer was not clear, when the folder given does not exist, and when MAI's entry in the user's own settings could not be removed after the last project. `--project <folder>` removes one project without questions. When no project uses MAI, the setup removes the icons and names the folder that the user can delete; it never deletes that folder, because it holds the conversation summaries. The window removes MAI from the project it shows, with a confirmation. It stays open, so the user can go on to the next project; it has no choice of several.

## 11. State, evidence and failure

- Each project has one state file, written atomically under a lock and protected by a checksum.
- Each decision is added to `evidence.jsonl`. Every record holds the hash of the one before it, so a change inside the file can be detected. The log has no signature: whoever can write the file can also rebuild the chain.
- The record holds decisions, rule IDs, checkpoint texts, override reasons, and short parts of refused commands and of commands allowed with a warning. It does not hold the user's messages or the assistant's replies. Nothing is deleted automatically.
- **Tracing for diagnosis** is off. It is on while a file named `logs\trace-hooks.on` exists. Then every hook input, cut at 8,000 characters, is added to `logs\hook-payloads.jsonl`. That includes the user's messages, the assistant's replies and commands.
- A damaged state file is set aside and a new state starts; all open approvals become invalid. A damaged end of the log is set aside and marked in the new one.
- A damaged or unmatched `pending-commit.json`, the marker of an unfinished save, is set aside in `quarantine` in the same way, and a new recovery epoch starts.
- A damaged project record is made again at the next event in that project, and the user is told if the list of protected files was lost.
- **When MAI itself fails,** ordinary work goes on. These are still refused, because no approval can be checked: a push or publish; a change of MAI's files or the hook settings, by a file tool or by a shell command (best effort); and a change of a `--protect` file, when MAI's record of the project can still be read. The notice that MAI is inactive is shown only at the start of a conversation; at other events the failure is only written to `logs\hook-errors.log`. On Antigravity, when MAI's hook cannot run at all, the app goes on without MAI and shows nothing.

## 12. How strong the enforcement is

MAI is a safety net, not a lock.

| What | Strength |
|---|---|
| MAI's files, hook settings and `--protect` files, through the app's file tools | Exact |
| MAI's files, hook settings and `--protect` files, through a shell | Best effort (section 8) |
| Push and publish through a shell | Best effort: common forms, also chained and nested. A push hidden in a script is not caught |
| Reply rules | They look for words, not for meaning or truth |
| Reading PM-001, checkpoint, closure | Two reminders, then the user is told |
| The hooks | Written at project level. The user can remove them, and an app started in a mode that skips hooks skips MAI. Administrators can make them mandatory: `product/MAI-Strong-Enforcement.md` |

Further limits:

- Codex was tested live on 2026-12-24 with v0.5.0 and the Codex command line 0.177.1, in single-message conversations (`codex exec`), and by the Owner on 2026-12-25 in an interactive conversation. The Codex desktop app was not tested with this version. Codex usually obeys MAI's instructions without trying a forbidden action; the refusal itself was then checked by giving MAI's hook the same events directly (`Development/Tests/CX-AT-04-Hook-Check-v0.5.0.md`). Codex's sandbox may stop the checkpoint command from running Python; Codex then tells the user that the checkpoint failed, although MAI's hook has recorded it.
- An approval whose command did not run comes back only on Claude Code and only when its auto mode stopped the command (section 5). The same holds for an override of a `deny` rule and for a change that needs no checkpoint. Checked live on 2026-12-25 with Claude Code 2.1.341: its auto mode refused an approved push, and MAI let the identical repeat through. The refusal without a verdict, which was the case of the fault, cannot be caused on purpose; the documentation says that the same event is sent then.
- Antigravity was tested live with version 1.6.2 in headless mode, and by the Owner in interactive mode with v0.4.1 (2026-12-24), with folder trust and the sub-folder notice. Its IDE was not checked.
- A rule about files covers the assistant's file tools, not a change made by a command. Word and Excel files are usually changed by a command.
- A file changed by a shell command does not ask for a checkpoint, unless the same command commits.
- Both `Delete File` in a Codex patch and other file changes arrive as `filesystem.write`. No adapter reports `filesystem.delete`, so a rule with only that intent never matches.
- Every Codex shell command is read by the rules of bash.
- On Codex, the assistant is not told about a `warn` rule on an action; the user is. On Antigravity, the user hears MAI only through the assistant.
- A subagent shares the record of its conversation.
- A `turn` rule also counts changes that the user or another conversation made in the same folder.
- The assistant reads the text of a changed rule only in a new conversation, although MAI checks it at once.
- Ordinary Claude conversations: the limits are in section 15.
- The package is not digitally signed, so Windows may warn about it. ARM64 Windows has not been checked.

## 13. Traceability

Test modules are in `product/tests/`, except `help/tests/test_help.py`. A test named here covers at least part of the requirement. **Gap** means that no automated test covers it.

| Requirement | Design section | Code | Test |
|---|---|---|---|
| MM-UR-01 | 1 | whole product | **Gap** (an outcome) |
| MM-UR-02 | 1 | `adapters/` | **Gap** (by construction) |
| MM-UR-03 | 3 | `cli.py`, `core/runtime.py` | `test_claude_code_e2e`, `test_runtime` |
| MM-UR-04 | 1 | `adapters/` | **Gap** (by construction) |
| MM-UR-05 | 1, 2 | `adapters/claude_code.py`, `adapters/codex.py` | `test_claude_code_e2e`; for Codex, only the form of a patch: `test_rules`, `test_v032` |
| MM-UR-32 | 1–3, 10 | `adapters/antigravity.py`, `cli.py` | `test_antigravity` |
| MM-UR-33 | 10 | `window/desktop.py` | `test_v041` (a fake reading of the default browser) |
| MM-UR-34 | 10 | `help/`, `window/page.html`, `window/server.py`, `tools/make_guides.py` | `test_help_panel` |
| MM-UR-05C | 3–7, 11 | `core/runtime.py`, `assembly.py` | `test_runtime`, `test_rules`, `test_claude_code_e2e` |
| MM-UR-05D | 7 | `core/rules.py` | `test_rules`, `test_window` |
| MM-UR-06 | 1 | `cli.py` | **Gap** (only the speed of the command checks is tested) |
| MM-UR-07 | 9 | `core/runtime.py`, `adapters/base.py`, `rules_page.py` | `test_rules`, `test_rules_page` |
| MM-UR-08 | 10 | `installation.py`, `cli.py`, `setup/mai_setup.py` | `test_setup`, `test_claude_code_e2e` |
| MM-UR-09 | 3, 10 | `cli.py` | `test_claude_code_e2e` |
| MM-UR-10 | 10 | `cli.py`, `setup/mai_setup.py` | `test_claude_code_e2e`, `test_setup` |
| MM-UR-11 | 10 | `setup/mai_setup.py` | **Gap** |
| MM-UR-12 | 4 | `assembly.py`, `core/binding.py` | `test_binding`, `test_rules` |
| MM-UR-12A | 4 | `installation.py`, `core/binding.py` | `test_binding`, `test_claude_code_e2e`, `test_v051` |
| MM-UR-13 | 5 | `core/authority.py`, `core/runtime.py` | `test_runtime`, `test_authority_external` |
| MM-UR-14 | 5 | `core/runtime.py`, `adapters/base.py` | `test_runtime` (external actions only) |
| MM-UR-15 | — | — (`Methodology/`) | **Gap** (a written process) |
| MM-UR-16 | 9, 11 | `core/runtime.py`, `core/state.py` | `test_rules` (summaries, checkpoints, assessments) |
| MM-UR-17 | 4, 11 | `core/runtime.py`, `core/state.py` | `test_rules` |
| MM-UR-18 | 5, 9 | `core/runtime.py`, `cli.py` | `test_rules`, `test_review_fixes` |
| MM-UR-18A | 4, 10 | `installation.py` | `test_binding` |
| MM-UR-19 | 11 | `core/state.py` | `test_claude_code_e2e` (the record exists) |
| MM-UR-20 | 11 | `cli.py`, `adapters/base.py` | `test_claude_code_e2e`, `test_review_fixes`, `test_v041` |
| MM-UR-21 | 1, 10, 11 | `installation.py`, `window/server.py` | `test_window` (the window's address); **Gap** for the rest |
| MM-UR-22 | — | — | — (closed) |
| MM-UR-23 | 10 | `window/` | `test_window` |
| MM-UR-24 | 6 | `settings.py`, `assembly.py`, `core/runtime.py` | `test_v032`, `test_removed_rules` |
| MM-UR-25 | 10 | `cli.py` | `test_v032`, `test_antigravity` |
| MM-UR-26 | 10 | `installation.py`, `setup/mai_setup.py`, `window/desktop.py` | `test_v033` |
| MM-UR-35 | 10 | `setup/mai_setup.py`, `cli.py` | `test_v052`, `test_setup` |
| MM-UR-36 | 10, 15 | `conversation/__init__.py`, `window/server.py`, `window/page.html` | `test_conversation`, `test_window` |
| MM-UR-37 | 15 | `conversation/hook.py` | `test_conversation`; in Claude's cloud **Gap** (the Owner's test card) |
| MM-UR-38 | 15 | `conversation/hook.py` | `test_conversation` |
| MM-UR-39 | 4, 10 | `assembly.py`, `window/server.py`, `window/page.html` | `test_window` |
| MM-UR-27 | 10 | `setup/`, `tools/build_setup.py` | `test_setup`; **Gap** for the two `.cmd` files and the build |
| MM-UR-28 | 9, 15 | `settings.py`, `core/ending.py`, `core/runtime.py`, `conversation/hook.py` | `test_rules`, `test_window`, `test_conversation` |
| MM-UR-29 | 6 | `rules_page.py` | `test_rules_page`, `test_setup` |
| MM-UR-30 | 11 | `installation.py`, `cli.py` | `test_project_record` |
| MM-UR-31 | 2 | `help/`, `tools/build_help.py` | `test_help` |
| MEM-UR-01 | 3 | `core/runtime.py` | `test_runtime`, `test_rules` |
| MEM-UR-02 | 1, 5 | `core/normalizer.py`, `adapters/` | `test_rules` and `test_v032` (one Codex case each); **Gap**: no test compares the platforms |
| MEM-UR-03 | 4, 7 | `core/rules.py` | **Gap** |
| MEM-UR-04 | 12 | whole product | **Gap** (a scope statement) |
| MEM-UR-05 | 3, 6 | `core/runtime.py` | `test_runtime`, `test_rules` |
| MEM-UR-06 | 3 | `cli.py` | `test_claude_code_e2e` |
| MEM-UR-07 | 3 | `core/runtime.py`, `core/strategies.py` | `test_runtime`, `test_rules` |
| MEM-UR-08 | 3, 5 | `core/normalizer.py`, `core/runtime.py` | `test_review_fixes` |
| MEM-UR-09 | 3 | `core/runtime.py`, `adapters/base.py` | `test_runtime`, `test_rules`, `test_v041` |
| MEM-UR-10 | 5 | `core/runtime.py` | `test_review_fixes`, `test_rules`, `test_v052` |
| MEM-UR-11 | 6 | `settings.py`, `window/server.py` | `test_v032` (the fixed rule) |
| MEM-UR-12 | 11 | `cli.py`, `adapters/base.py`, `core/state.py` | `test_claude_code_e2e`, `test_review_fixes`, `test_v041` |
| MEM-UR-13 | 4 | `core/binding.py` | `test_binding` |
| MEM-UR-14 | 9 | `cli.py` | `test_rules` (the assistant cannot record a Type 2) |
| MEM-UR-15 | 11 | `core/state.py`, `core/runtime.py` | `test_claude_code_e2e`, `test_authority_external`, `test_v032` |
| MEM-UR-16 | 10, 11 | `window/server.py` | **Gap** |
| MEM-UR-17 | 11 | `core/runtime.py` | **Gap** |
| MEM-UR-18 | 11 | `core/state.py` | **Gap** |
| MEM-UR-19 | 12 | — | **Gap** (shown by live tests, which are not part of the unit suite) |
| MEM-UR-20 | 5 | `core/authority.py`, `core/runtime.py` | `test_runtime`, `test_review_fixes`, `test_authority_external`, `test_v041`, `test_v051`, `test_v052` |
| MEM-UR-21 | 5 | `core/runtime.py`, `core/normalizer.py` | `test_runtime`, `test_authority_external`, `test_v041` |
| MEM-UR-22 | 8 | `core/normalizer.py`, `core/runtime.py` | `test_v032`, `test_v022_fixes` |
| MEM-UR-23 | 8 | `assembly.py`, `core/runtime.py`, `core/normalizer.py` | `test_v032`, `test_review_fixes`, `test_v041` |
| MEM-UR-24 | 7 | `core/rules.py`, `core/runtime.py` | `test_rules` |
| MEM-UR-25 | 7 | `core/rules.py`, `core/runtime.py` | `test_rules`, `test_push_checkpoint` |
| MEM-UR-26 | 5 | `assembly.py`, `core/external_action.py`, `core/normalizer.py` | `test_runtime`, `test_project_record`, `test_v041` |

**Tests without a requirement of their own**

- `test_repository` tests `core/repository.py`, which the product does not call.
- Parts of `test_binding` (attestation) and `test_authority_external` (`ExternalActionGuard.evaluate`) test functions that the product does not call.
- `test_build_tools` tests that the package build refuses documents of another version. This is a rule for development, not a product requirement. In the development repository, `test_export_public` does the same for the list of published files.

## 14. Build and test

Needed: Windows, Git, and Python. The builds and tests of this version ran on Python 3.12; the product itself needs 3.10 or newer. No other package.

```powershell
python -I product\run_tests.py                        # product tests
python -I -m unittest discover -s help\tests          # help tests
python -I tools\build_setup.py HEAD C:\out            # MAI-Setup-v<version>.zip
python -I tools\build_help.py HEAD C:\out             # MAI-Help-v<version>.zip
python -I tools\make_guides.py                        # the guides from their layouts and the help text
```

- The tests use temporary folders and leave the user's own Claude settings and MAI alone.
- One product test, `test_shipped_digest_is_approved_v19_digest`, compares the PM-001 digest with its approval record. That record is only in the development repository, so this comparison is skipped in a public copy.
- Both tools build from a commit, not from the working files, and print the SHA-256. The same commit gives the same bytes with the same Python. Another Python version may compress differently and give the setup package another SHA-256 with the same content.
- `build_setup.py` downloads the pinned Python from python.org and compares it with the pinned and the published SHA-256.
- Both tools read the documents from the same commit. They stop when this document, the requirements or the public README names another MAI version, or when the third-party notices name another Python or SHA-256 than the build uses.
- To run MAI from the source: `python -I product\mai_cli.py install --platform claude-code --project <folder>`.

## 15. Ordinary Claude conversations

A conversation in the Claude app that was not opened in a folder runs in Claude's cloud, where MAI on this computer has no part. There MAI works as a Claude plugin with two hooks (v0.6.0). The two trials behind this design, and the ways that were not chosen, are in the conversation plugin design v0.2 in the project's development records.

```text
MAI window                         Claude
digest + rules for all projects -> MAI-Conversations-<n>.zip -> uploaded by the user
                                   user's message -> `message` hook: the text, or what fits
                                   reply          -> `reply` hook: sent back once
```

**The file.** `mai/conversation/__init__.py` makes it, in the user's Downloads folder; a file that is there is never replaced. The window then opens that folder with the file marked, and names the file beside the button. Windows opens a folder window behind the MAI window, because MAI's server has no window of its own; `desktop.show_file` therefore puts the new folder window in front (the Owner's test of 2026-12-30). It holds:

| In the zip | What |
|---|---|
| `.claude-plugin/plugin.json` | Name `mai-conversations`, shown as "MAI - my rules"; version `1.0.<n>` |
| `hooks/hooks.json` | `UserPromptSubmit` and `Stop`. The start hook is not used: in the trials its text did not reach the first reply |
| `scripts/run.sh` | Starts Python 3.11 or later; without one it ends silently |
| `scripts/mai_conversation.py` | The hook (`mai/conversation/hook.py`) |
| `scripts/for-the-assistant.md` | MAI's introduction, the rules and the digest: the user's own version or the approved one |
| `scripts/Rules.md` | The rules, as the hook loads them |
| `scripts/made.json` | The line for the first reply, in Hebrew and English, the user's choices for the end of a conversation, and the rules' titles |
| `scripts/mai/core/` | `rules.py`, `ending.py` and `contracts`, byte for byte the installed program's |

- Only the rules for all projects go in, and of them only guidance, reply rules and reminders. Rules on files, actions and `turn` are left out, and the window says so at each rule.
- Nothing about the computer is in the file: no path, name, installation ID or key.
- Claude passes on at most 10,000 characters from a hook. The text for the assistant may therefore have up to 9,500. When it is longer, no file is made, and the window says by how much; nothing is cut silently.
- `<n>` rises with every file. MAI keeps the number, the date and a digest of the content in `conversation-plugin.json`. The window compares that digest with what a new file would hold now, so it also says "changed" after an update of MAI that changes the file.

**With a message.** The first message of a conversation, and every twentieth after it, brings the whole text, because Claude shortens long conversations. A reminder rule comes with a message that fits it: its first 1,500 characters, with a note when there is more, or only its name beside the whole text. A note about a broken rule that does not fit into 10,000 characters waits for the next message. PM-001 itself is not given; the digest is.

**With a reply.** The reply rules are checked by the same code as on the computer. A reply that breaks a `correct` rule is sent back once. The request says that the user already sees the reply, and asks only for what is missing. The addition is then checked. A rule that is still broken, a rule against certain words that the addition breaks, and every broken `warn` rule, is told to the assistant with the next message, for the user: a Claude page does not promise that a hook's own notice is shown there.

**The sign.** The first reply has the line "MAI is active in this conversation. Rules no. <n>, <date>." When it is missing, it is asked for once. The assistant gets the line in Hebrew and in English and chooses by the user's language. The hook does not choose: in the Owner's test of 2026-12-30 Hebrew questions were taken for English in Claude's cloud, probably because Claude adds text of its own to the message. The number and the date are the only way to see which file is installed in Claude.

**The end of a conversation.** MAI carries nothing to the next conversation. When a line of the message is one of the end signals that MAI knows on the computer (`core/ending.py`), the assistant is told to offer, or to write, what the user chose (section 9): feedback, a summary that the user copies into the next conversation, or both. The note is conditional, because the line may be part of a longer text.

**State.** One small file for each conversation, in the folder Claude gives to the plugin or in the temporary folder, holds counters and rule IDs, no text of the conversation. Files older than 30 days are removed.

**Failure.** Any fault ends the hook silently, and the conversation goes on. The hook never refuses a message.

**In Claude Code.** An uploaded plugin may load there too. Where the folder's `.claude/settings.local.json` or `settings.json` holds MAI's own hook, the plugin does nothing. The folder is the one the conversation is in now, or the project folder that Claude Code names.

**Limits**

- It needs an account that has Claude's unified conversation. The old chat ignores the plugin without a message.
- "Replace" in Claude did not bring the new version in the trials (2026-12-29). The window tells the user to delete the plugin and then upload.
- No approvals, no checkpoint, no saved assessments, no event record, and no summary that the next conversation gets.
- Removing MAI from the computer does not remove the plugin from the Claude account.
- It depends on a new feature of one supplier, which may change.
