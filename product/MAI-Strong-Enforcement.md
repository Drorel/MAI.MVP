# Strong enforcement: Claude Code (managed settings) and Codex (requirements.toml) — R-05

By default MAI installs its hooks at project level (`.claude/settings.local.json`). That shows
MAI working (MEM-UR-04), but anyone at the keyboard can remove those hooks or start Claude Code in
bypass mode. If MAI must hold even then (for example, an organization enforcing its methodology),
an administrator moves MAI's hooks into Claude Code's **managed settings**. Nothing in a user's or
project's settings can override those.

Not done by default. It needs administrator rights, and it applies to every Claude Code session
on the machine.

## Steps (Windows, administrator, ~10 min)

1. Install MAI as usual for one project. Then copy the hook command MAI wrote: it's the
   `command` value in that project's `.claude/settings.local.json`. It has this form:
   `<python> -I <MAI home>\app\mai_cli.py hook claude-code`.
   Use the same `<python>` and `<MAI home>`, both full paths, in the commands below: MAI brings its own
   Python, and the computer may have no other.
2. Create or edit `C:\Program Files\ClaudeCode\managed-settings.json`. Claude Code no longer reads
   the old `C:\ProgramData\ClaudeCode\` path.
3. Put in it (replace `<COMMAND>` with the command from step 1, with JSON escaping):

```json
{
  "allowManagedHooksOnly": true,
  "permissions": { "disableBypassPermissionsMode": "disable" },
  "hooks": {
    "SessionStart":     [{ "matcher": "startup|resume|clear|compact",
                           "hooks": [{ "type": "command", "command": "<COMMAND>", "timeout": 30 }] }],
    "UserPromptSubmit": [{ "hooks": [{ "type": "command", "command": "<COMMAND>", "timeout": 30 }] }],
    "PreToolUse":       [{ "matcher": "*",
                           "hooks": [{ "type": "command", "command": "<COMMAND>", "timeout": 30 }] }],
    "PermissionDenied": [{ "matcher": "*",
                           "hooks": [{ "type": "command", "command": "<COMMAND>", "timeout": 30 }] }],
    "Stop":             [{ "hooks": [{ "type": "command", "command": "<COMMAND>", "timeout": 30 }] }]
  }
}
```

4. Remove MAI's project-level hooks so they don't run twice:
   `<python> -I <MAI home>\app\mai_cli.py uninstall --platform claude-code --project <project>`. The project stays
   registered with MAI, and its rules and evidence stay.
5. Check: start Claude Code in the project, and in a terminal of your own run
   `<python> -I <MAI home>\app\mai_cli.py status --project <project>`. A new "Last hook"
   line shows the managed hooks are running.

## What each setting does

| Setting | Effect |
|---|---|
| `hooks` (in managed settings) | MAI's hooks run in every Claude Code session on this machine. In folders that aren't registered with MAI, the hook does nothing. |
| `allowManagedHooksOnly: true` | Only managed hooks run; user, project, local and plugin hooks are blocked. Side effects: the status line and file suggestion also come only from managed settings, and plugins with a `command` source are disabled. |
| `permissions.disableBypassPermissionsMode: "disable"` | Bypass mode can't be used, so the permission checks that MAI's denials rely on stay in force. |

Precedence: managed settings come first, above the command line, project local, shared project
and user settings. No user or project value overrides a managed key.
Source: Claude Code docs, pages managed-settings, settings, hooks and permissions (checked 2026-12-13).

## Codex (requirements.toml) — R-05

Codex has its own administrator layer: **`requirements.toml`**. Users can't override what it sets.
On Windows it is `%ProgramData%\OpenAI\Codex\requirements.toml`; on Linux and macOS it is
`/etc/codex/requirements.toml`. On macOS, MDM (`requirements_toml_base64`) takes precedence over that file.

### Steps (Windows, administrator, ~10 min)

1. Install MAI as usual for one project with `--platform codex`. Copy the hook command MAI wrote:
   it's the `command` value in that project's `.codex/hooks.json`. It has the form
   `<python> -I <MAI home>\app\mai_cli.py hook codex`. Use the same `<python>` and `<MAI home>` below.
2. Create or edit `%ProgramData%\OpenAI\Codex\requirements.toml` and put in it (replace `<COMMAND>`;
   TOML single quotes keep Windows backslashes as they are):

```toml
allow_managed_hooks_only = true            # skip user, project, session and plugin hooks
allowed_approval_policies = ["on-request", "untrusted"]   # blocks --ask-for-approval never
allowed_sandbox_modes = ["read-only", "workspace-write"]  # blocks danger-full-access / --yolo

[features]
hooks = true                               # users can't turn hooks off

[[hooks.SessionStart]]
matcher = "startup|resume|clear|compact"
[[hooks.SessionStart.hooks]]
type = "command"
command = '<COMMAND>'
command_windows = '<COMMAND>'
timeout = 30

[[hooks.UserPromptSubmit]]
[[hooks.UserPromptSubmit.hooks]]
type = "command"
command = '<COMMAND>'
command_windows = '<COMMAND>'
timeout = 30

[[hooks.PreToolUse]]
matcher = ".*"
[[hooks.PreToolUse.hooks]]
type = "command"
command = '<COMMAND>'
command_windows = '<COMMAND>'
timeout = 30

[[hooks.Stop]]
[[hooks.Stop.hooks]]
type = "command"
command = '<COMMAND>'
command_windows = '<COMMAND>'
timeout = 30
```

3. Remove MAI's project-level Codex hooks so they don't run twice:
   `<python> -I <MAI home>\app\mai_cli.py uninstall --platform codex --project <project>`.
4. Check: start Codex in the project, and in a terminal of your own run
   `<python> -I <MAI home>\app\mai_cli.py status --project <project>`. A new "Last hook" line
   from codex shows the managed hooks are running. Also try `codex --ask-for-approval never`:
   Codex should refuse it.

| Setting | Effect |
|---|---|
| `[hooks]` in requirements.toml | Managed hooks run in every Codex session. Users can't disable them in the hook browser. |
| `allow_managed_hooks_only = true` | User, project, session and plugin hooks are skipped; managed hooks still load. |
| `[features] hooks = true` | Hooks stay on even if a user sets `hooks = false` in `config.toml`. |
| `allowed_approval_policies`, `allowed_sandbox_modes` | Codex refuses `--ask-for-approval never` and `--sandbox danger-full-access` (`--yolo`). The newer docs prefer `allowed_permission_profiles` to `allowed_sandbox_modes`. |

Source: OpenAI Codex docs, pages "Managed configuration" and "Hooks"
(developers.openai.com/codex/enterprise/managed-configuration, /codex/hooks; checked 2026-12-14).
**Verify on the docs page before use:** the page gave no complete requirements.toml hook example,
so the TOML table layout above is built from the docs' `config.toml` hook example and the event
names MAI already uses for Codex. The docs don't say whether a local hook that crashes or times out
blocks the tool. MAI's own hook fails closed for protected actions; a hook that never starts
(wrong path, no Python) is not covered.

## Limits

- Local state is tamper-evident (hash chain), not tamper-proof against an administrator.
- To undo: remove MAI's entries from `managed-settings.json` and run
  `<python> -I <MAI home>\app\mai_cli.py install --platform claude-code --project <project>` again.
