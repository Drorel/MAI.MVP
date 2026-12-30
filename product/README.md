# MAI product (lean line)

MAI is a quiet methodology and enforcement layer behind the AI app the user already uses. It is not a new chat or agent. This folder is the product line restarted on 2026-12-10 (Decision Register D-PROC-03/05, design review `History/Reviews/MAI-Design-Review-2026-12-10.md`) from the core that passed native Codex validation in August.

## What it does

| Behaviour | How |
|---|---|
| Methodology at session start | The SessionStart hook verifies the project's methodology binding and every artifact digest, then gives the assistant a short context with the installed document paths. If verification fails it says so; it never claims to be active. |
| Protected external actions | `git push`, PR merge, release/publish commands, publication-like MCP tools, edits to protected paths and to hook settings are denied unless the user approves in their own message, on its own line: `MAI approve push` / `publish` / `write`, and `MAI approve config` for hook settings (project, user and managed). The approval line is the whole line: only space around it and a final full stop; a line that only starts like one approves nothing, and the user is told the exact form (v0.4.1). A shell command that changes or removes hook settings, or the folders that hold them, waits for `MAI approve config`, and one that changes a `--protect` file waits for `MAI approve write` (v0.4.1, best effort, as for MAI's own files; reading them stays free). One approval = one action, this turn only; replay is denied. When Claude Code itself reports that it did not run the approved call, the approval stays valid for the identical call in the same turn (v0.5.1). A project rule with `Action: allow` can waive the line for push (`git.publish`) and merge/publish (`external.publish`) when another system already asks (for example GitHub before a merge, D-OWN-15); it cannot waive file edits or MAI's own files. |
| MAI's own files (fixed, v0.3.2) | The assistant may not change or delete the project's `.mai` folder or MAI's folder, nor run MAI's install, uninstall, settings, window or `type2 record` from a conversation. No approval line, override or rule opens it; the user changes rules and settings in the MAI window. Shell commands that name these folders are allowed only when they only read (best effort). |
| Built-in rules (v0.3.2) | Push/publish approval, methodology first, the completion checkpoint and the end-of-conversation step can each be removed per project in the MAI window, and restored (`projects/<id>/builtin.json`). |
| Sub-folder notice (v0.3.2) | Claude does not load a project's hooks in a conversation opened in a folder inside it. MAI adds one SessionStart hook to the user's `~/.claude/settings.json` (`mai_cli.py outside claude-code`) that tells the user and the assistant that MAI is not active there. It is silent anywhere else and is removed with the last Claude project. Gemini (Antigravity) gets the same notice from the user's own `~/.gemini/config/hooks.json`, under the group `mai-outside` (v0.4.0). |
| Completion checkpoint | A turn that changed files must record how the change was verified (`mai_cli.py checkpoint "<summary>"`) before it finishes. The assistant is reminded at most twice; then the turn ends and the user is told it is unresolved. |
| Your rules | Rules in MAI's home `Project-Rules.md` apply to all projects; rules in the project's `.mai/Project-Rules.md` apply to that project. **Every conversation in a project follows the same rules**: MAI finds the project from the conversation's folder. `mai_cli.py status` shows which rules are in force. At the start of each conversation the assistant gets each rule's full text, and the rules of `rules.json` in words; if the start's size limit cuts them, it is told which files to read (v0.4.1). |
| MAI window | Optional, opened from the MAI icon or `mai_cli.py window` (MM-UR-23), in the user's default browser (v0.4.1), with a help panel (Help or F1, v0.5.0) that explains each screen and points at its controls, from the same text as the user guides: add and remove projects; see what MAI enforces; add, edit and delete rules in ordinary words, each checked by the loader that enforcement uses before it is saved; language and summary settings. No conversations, no enforcement log, no switch that turns enforcement off. The assistant cannot open it from a conversation (v0.3.2). Design: `MAI-Design.md` (see [Design](#design)). |
| Ordinary Claude conversations (v0.6.0) | The MAI window makes one plugin file with the methodology digest and the user's rules for all projects; the user uploads it to Claude. There MAI gives the assistant the rules and sends a reply that breaks one back once. No approvals, checkpoint or saved summaries there (`mai/conversation/`, MM-UR-36 to MM-UR-38). |
| A file kept current | A rule with `When: turn` and `Requires: <path>` sends the turn back when the assistant changed files but not that file (for example a status dashboard). In a git project MAI sees changes made by any tool, through the project's git state; you can let one turn pass with `MAI override <rule ID> <reason>`. |
| Methodology read | The assistant must read PM-001 in full in each conversation (new, cleared or compacted). Until it does, its first changes are denied and the end of the turn is sent back, each at most twice per turn; then the user is told. |
| Methodology digest | At the start of each conversation the assistant also gets a short, Owner-approved summary of PM-001, only when the installed PM-001 is the exact text it summarizes. PM-001 itself governs, and reading it in full is still required. The user can read both in the MAI window and keep an own version of the digest, which the assistant then gets instead (v0.6.0). |
| End of a conversation (v0.6.0) | When the user ends a conversation, the assistant asks (or always, or never) whether to write feedback on the work by the method, a summary for the next conversation, or both: `mai_cli.py settings ending both\|feedback\|summary`, or in the window. |
| Evidence | Every hook decision is appended to a hash-chained log per project. |
| Failure | When MAI itself fails, ordinary work continues and protected actions stay denied. The user sees the "inactive" notice only when the failure happens at the start of a conversation; a failure later in the conversation is logged (`logs/hook-errors.log`) but not shown. While MAI is down, shell changes to `.mai`, to hook settings and, when MAI's record of the project can still be read, to `--protect` files stay denied too (v0.4.1). |

Ordinary work (reading, editing project files, running tests and local Git) needs no approval. MAI still steps in there in a few cases: a change before PM-001 was read, a turn that ends without what a rule asks for, and now and then a harmless command that names MAI's own files or mentions a push.

## Design

`MAI-Design.md` says how the product works, and `MAI-Requirements.md` what it must do. In the public repository they are in `docs/`; in the development repository in `Development/`.

## Platforms

| Platform | Adapter | Hook configuration written by the installer |
|---|---|---|
| Claude Code (CLI, desktop Code tab, IDE) | `mai/adapters/claude_code.py` | `<project>/.claude/settings.local.json` |
| Codex | `mai/adapters/codex.py` | `<project>/.codex/hooks.json` |
| Gemini (Antigravity CLI, `agy`), since v0.4.0 | `mai/adapters/antigravity.py` | `<project>/.agents/hooks.json` |

## Install and use

For another computer, use the distribution package `MAI-Setup-v<version>.zip` (D-OWN-30): extract it and run `Install-MAI.cmd`, which puts MAI and its icon on the computer and opens the MAI window, where the user adds a project; `START-HERE.txt` explains the rest in Hebrew and English. Since v0.3.3 it needs no Python on the computer: the package holds Windows' embeddable Python, which setup copies into MAI's own folder and which the hooks, the icon and the window use (D-OWN-49, `MAI-Design.md` section 10). Build it from a commit with `python -I tools/build_setup.py <commit> <output folder>`.

From the repository:

```powershell
python -I product\mai_cli.py install --platform claude-code --project C:\path\to\project
python -I "$env:LOCALAPPDATA\MAI\app\mai_cli.py" status --project C:\path\to\project
```

Then open a new Claude Code session in exactly the project folder and trust the folder when asked. In Codex, write `/hooks` once and approve MAI's hooks. In Gemini (Antigravity), open the conversation with `agy` in exactly the project folder and trust it; the assistant says in its first reply that MAI is active (`MAI-Design.md` section 3). `uninstall --platform claude-code --project <dir>` removes the hooks.

Files: `%LOCALAPPDATA%\MAI` (override with `MAI_HOME`): `app\` runtime, `store\` methodology copy and manifest, `projects\<id>\` binding, state and evidence. Nothing is added to a project except the hook configuration and, when you make rules in the MAI window, `.mai\Project-Rules.md`.

## Layout

```
mai/core/        platform-neutral MEM core (contracts, state + evidence, authority,
                 guards, normalizer, completion strategy, binding, runtime)
mai/adapters/    native hook payload <-> core events (claude_code, codex, antigravity)
mai/window/      the MAI window: page, local requests, rules file, icons
mai/installation.py, assembly.py, cli.py
mai_cli.py       entry point used by hook commands
setup/           guided install and removal for the distribution package
tests/           unit tests + end-to-end hook tests (python -I run_tests.py)
mai/digests/he/  Hebrew reader translations of PM-001 v19 and its digest (not normative;
                 the English texts govern, and the assistant still gets the English)
```

## Known limits (MEM-UR-04: demonstrate capability, not complete enforcement)

- Shell command detection is best-effort: obvious and common publish forms are caught (including chained, aliased and `gh api` mutations), but an agent determined to hide a publish inside a script can evade it. The assistant's own file tools on hook settings are covered exactly; shell commands that change hook settings or `--protect` files are caught best effort (a program that changes them without naming them is not), a copy into the settings folder as a whole is not caught either; a read chained with another command, or through another program (for example `python -c` or an editor), waits for approval too; and a folder given to `--protect` covers every file in it for the file tools, but the shell check covers protected files only.

- Project-level hooks: a user can remove them or use bypass mode. Strong enforcement needs Claude Code managed settings; not configured by default. How: [MAI-Strong-Enforcement.md](MAI-Strong-Enforcement.md).
- A command that names MAI's own program together with `install`, `uninstall`, `settings` or `window` is blocked even when it only mentions them as text. So is a Python command that names `mai.window`, `mai.settings` or `mai.installation`, and a command that names `.mai` or MAI's folder and does more than read (for example `cp` out of `.mai`).
- A script or program that changes MAI's files without naming them in the command is not caught.
- Claude Code on Windows runs a project's hooks only in a session opened in exactly the project folder. In a folder inside it MAI does not run; the sub-folder notice (above) tells the user and the assistant so at the start of the conversation, and so do the window and `START-HERE.txt`.
- A rule about files covers the assistant's file tools, not a change made by a command (usual for Word and Excel files); the window says so under such a rule.
- A damaged project record is made again in the next conversation in that project, and the damaged file is kept beside it as `project.damaged-<hash>.json`. The `--protect` paths are kept when that part is readable; otherwise the user is told. While another program holds the record, the `--protect` paths are not known and the user is told too.
- The MAI window is local to the computer and protected by a key that only its page holds; a program that already runs as the user and can read the page's memory or change MAI's files directly is outside that protection.
- File-based local state is tamper-evident (hash chain), not tamper-proof against arbitrary shell commands.
- Shell commands that modify files without the Write/Edit tools do not trigger the completion checkpoint.
- MAI's notices to the user come in Hebrew or English only (auto-detected or `mai_cli.py settings language`); other languages get English, and the assistant relays them in the user's language.
- Reading PM-001 is checked by line range on Claude Code's Read tool and on common shell read commands (cat, sed -n, head, tail, Get-Content); a read that MAI cannot see as a read counts as not read, and the assistant is asked again (at most twice per turn).
- Commands that count, search or pipe PM-001 (for example `wc -l`, `.Count`, `| Select-Object`) do not count as reading it.
- A subagent shares its conversation's record: a PM-001 read by a subagent counts for the conversation, and a subagent's change can be held until the conversation reads PM-001.
- A `When: turn` rule sees every change in the project's folder during the turn, including changes by another conversation or by you in the same folder. Without git it sees only MAI's file-change actions.
