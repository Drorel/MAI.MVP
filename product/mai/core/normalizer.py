from __future__ import annotations

import re
import shlex
from typing import Any, Callable, Mapping, Sequence

from .contracts import ActionIntent
from .events import NativeToolEvent

__all__ = ["NativeToolEvent", "ShellGitNormalizer", "changes_hook_settings", "changes_named_files", "mentions_protected"]


# Text patterns that may publish outside the local machine. A shell command
# that cannot be parsed deterministically is treated as a protected, ambiguous
# publication only when it mentions one of these; otherwise it is ordinary
# local work. Platform tools (e.g. MCP servers) whose names match are treated
# the same way.
PROTECTED_TEXT_RE = re.compile(
    r"(?i)(?:\bgit\b[^\n]*\bpush\b|\bgh\s+(?:pr\s+merge|release\s+create|repo\s+delete)"
    r"|\b(?:npm|pnpm|yarn)\s+publish\b|\btwine\s+upload\b"
    r"|\bgh\s+api\b[^\n]*(?:-X|--method)[\s=]*(?:POST|PUT|PATCH|DELETE)\b)"
)
PROTECTED_TOOL_RE = re.compile(
    r"(?i)(?:merge|publish|push|release|deploy|send_?(?:email|message)|delete_?(?:repo|branch))"
)


# MAI's own administration commands. A folder called MAI or prose about MAI is not one.
# Repetitions are bounded: a hook has a time limit, and commands can be long.
_ADMIN_VERB = r"(?:install|uninstall|settings|window|type2\s+record)"
_VERB_END = r"(?![\w./\\-])"
# The unambiguous names of MAI's program.
_MAI_PROGRAM_RE = re.compile(
    r"(?i)(?:\bmai_cli\.py\b|\bmai\.cli\b|\bmai[\\/](?:cli|__main__)\.py\b"
    r"|\b(?:from|import)\s+mai\b|\s-I?mmai\b|-m['\"]?[\s,]{1,9}['\"]mai['\"]"
    r"|\brun_module\(\s{0,9}['\"]mai\b)")
# A subcommand straight after the program settles what that call does.
_ORDINARY_CALL_RE = re.compile(
    r"(?i)['\"]?\s+(?:hook|status|checkpoint|summary|type1)(?![\w./\\-])")
_ADMIN_WORD_RE = re.compile(r"(?i)(?<![\w./\\-])" + _ADMIN_VERB + _VERB_END)
# A variable set to the program ($name = ..., name=...) may be used anywhere later.
_ASSIGNMENT_RE = re.compile(r"[\w:\]]\s{0,9}=[^;\n]{0,300}$")
# "python -m mai uninstall", "python <...>/mai uninstall", or "mai uninstall" as a command.
_MAI_PACKAGE_RE = re.compile(
    r"(?i)(?:\b(?:python[\w.]{0,9}|py(?:\.exe)?|uv|uvx|pipx)\b['\"]?\s[^\n;&|]{0,300}?[\\/'\"\s]"
    r"|(?:^|[;&|(\n])[ \t]{0,40}['\"]?(?:[^\s'\";&|(]{0,300}[\\/])?)"
    r"mai(?:\.exe|\.cmd|\.bat)?['\"]?\s{1,9}['\"]?" + _ADMIN_VERB + _VERB_END)

# Python code that reaches the parts of MAI which change rules, projects or settings.
_PYTHON_RE = re.compile(r"(?i)(?<![\w.-])(?:python[\w.]{0,9}|py(?:\.exe)?|uv|uvx|pipx)\b")
_MAI_PARTS_RE = re.compile(
    r"\bmai\.(?:window|settings|installation)\b|\b(?:from|import)\s{1,9}mai\.cli\b"
    r"|\bfrom\s{1,9}mai\s{1,9}import\b[^\n;]{0,200}\b(?:window|settings|cli|installation)\b")
_PIPED_TO_PYTHON_RE = re.compile(
    r"(?i)\|\s{0,9}&?\s{0,9}(?:['\"][^'\"|]{0,300}?|[^\s'\"|]{0,300}?)(?<![\w.-])(?:python[\w.]{0,9}|py(?:\.exe)?|uv|uvx|pipx)\b")

# The setup files of the distribution package: running one is administration
# however it is started; these commands only read, copy or mention it.
_MAI_SETUP_RE = re.compile(
    r"(?i)(?<![\w-])(?:(?:(?:un)?install-mai|add-mai-rules)(?:\.cmd)?|mai_setup(?:\.py)?|mai\.lnk)(?![\w.-])")
_SIMPLE_COMMAND_RE = re.compile(r"[;&|\r\n`{}]|\$\(")
_FIRST_WORD_RE = re.compile(
    r"(?i)[\s({]*(?:(?:if|while|then|do|else|not|!)(?=[\s(])[\s({]*)*"
    r"(?:\"([^\"]*)\"|'([^']*)'|([^\s'\"(){}]*))")
# A mention handed on to something that runs it, and a message that is only text.
_PIPED_TO_RUN_RE = re.compile(
    r"(?i)\|\s*(?:invoke-item|ii|invoke-expression|iex|start-process|saps|start|foreach-object|foreach|%"
    r"|xargs|cmd|powershell|pwsh|bash|sh)(?![\w-])|\s-(?:exec|execdir|ok|okdir)\s")
_MESSAGE_RE = re.compile(r"(?:\s-m|\s--(?:message|body|title))[\s=]{1,9}(?:\"[^\"`$]*\"|'[^']*')")
_ONLY_MENTIONS = frozenset({
    "cat", "type", "get-content", "gc", "head", "tail", "less", "more", "wc", "file", "stat", "diff",
    "grep", "rg", "findstr", "select-string", "sls", "ls", "dir", "get-childitem", "gci", "get-item",
    "test-path", "resolve-path", "get-filehash", "sha256sum", "certutil", "unblock-file", "cp", "copy",
    "copy-item", "mv", "move", "move-item", "ren", "rename-item", "find", "sed", "test", "[", "notepad",
    "echo", "printf", "write-output", "write-host", "git", "gh"})


def _runs_mai_setup(text: str) -> bool:
    if not _MAI_SETUP_RE.search(text):
        return False
    if _PIPED_TO_RUN_RE.search(text):
        return True
    if re.match(r"\s*(?:git|gh)\s", text):
        text = _MESSAGE_RE.sub(" ", text)
    for part in _SIMPLE_COMMAND_RE.split(text):
        if _MAI_SETUP_RE.search(part):
            first = next((g for g in _FIRST_WORD_RE.match(part).groups() if g), "")
            word = re.split(r"[\\/]", first)[-1].lower()
            if word.removesuffix(".exe") not in _ONLY_MENTIONS:
                return True
    return False


def runs_mai_admin(command: str) -> bool:
    """Whether the command may run MAI's installer, uninstaller, settings or window.

    When MAI's program is named without a recognizable subcommand (a variable, a
    copy, a Python list), an administration word later on the line is enough; after
    a variable is set to it, an administration word anywhere later is.
    """
    text = re.sub(r"[\\`^]\r?\n", " ", command)  # continued lines are one command
    if _MAI_PACKAGE_RE.search(text) or _runs_mai_setup(text):
        return True
    code = _MESSAGE_RE.sub(" ", text) if re.match(r"\s*(?:git|gh)\s", text) else text
    python = _PYTHON_RE.search(code)
    if python and _MAI_PARTS_RE.search(code, 0 if _PIPED_TO_PYTHON_RE.search(code) else python.end()):
        return True
    position = 0
    for line in text.splitlines(keepends=True):
        for match in _MAI_PROGRAM_RE.finditer(line):
            if _ORDINARY_CALL_RE.match(line, match.end()):
                continue
            assigned = _ASSIGNMENT_RE.search(line[max(0, match.start() - 320):match.start()])
            rest = text[position + match.end():] if assigned else line[match.end():]
            if _ADMIN_WORD_RE.search(rest):
                return True
            if assigned:
                return False  # everything that follows has been searched
            break  # later mentions on this line have only a shorter rest
        position += len(line)
    return False


# MAI's own files (O3, v0.3.2): the project's .mai folder and MAI's own folder. A shell
# command that names either, or runs inside either, may only read, and only in a strict
# plain form that bash, PowerShell and cmd.exe all read the same way: simple commands
# joined by ; & | && || or line breaks, quotes that hold no separator, and readers from a
# fixed list. Anything else is banned (best effort: a program that changes them without
# naming them is not caught).
_PATH_END = r"(?=[\\/\s\"'`;|&)<>*?.,+{\[:=]|$)"  # also .mai*, .mai{,}, .mai:stream, trailing dot
_DOT_MAI_RE = re.compile(r"(?i)(?:(?<![\w.$%-])|(?<=\s-\w)|(?<=\s-\w\w))\.mai" + _PATH_END)  # also -o.mai
_MAI_HOME_RE = re.compile(r"(?i)(?:localappdata[}%]?|appdata[\\/]+local)[\\/]+mai" + _PATH_END)
# MAI's folder named in pieces ("$LOCALAPPDATA"/MAI, Join-Path, cd ~/AppData/Local; rm MAI):
# the parent and a word MAI anywhere in one command (a false positive now and then).
_MAI_PARENT_RE = re.compile(r"(?i)appdata|(?<![\w-])te?mp(?![\w-])")
_MAI_WORD_RE = re.compile(r"(?i)(?<![\w.-])mai(?![\w-])")
_READ_ONLY = frozenset({
    "cat", "type", "get-content", "gc", "head", "tail", "wc", "grep", "egrep", "findstr",
    "select-string", "sls", "ls", "dir", "get-childitem", "gci", "get-item", "get-itemproperty",
    "test-path", "resolve-path", "get-filehash", "sha256sum", "md5sum", "echo", "printf",
    "write-output", "write-host", "cd", "pushd", "popd", "set-location", "sl", "chdir",
    "push-location", "pop-location", "du", "realpath", "nl", "measure-object", "format-hex",
    "select-object", "convertfrom-json", "true"})
_CHANGE_FOLDER = frozenset({"cd", "pushd", "set-location", "sl", "chdir", "push-location"})
# Read-only only in these forms (the arguments after the program); any other use is a change.
_READ_ONLY_FORMS = {
    "sed": re.compile(r"(?i)^\s+-n\s+(?:'[\d,$]+p'|\"[\d,$]+p\"|[\d,$]+p)(?:\s+[^-\s]\S*)+\s*$"),
    "find": re.compile(r"(?i)^(?!.*\s-(?:delete|exec|execdir|ok|okdir|fprint\w*|fls)\b)"),
    "sort": re.compile(r"(?i)^(?!.*(?:\s-[a-z]*o|--output|--compress))"),
    "jq": re.compile(r"(?i)^(?!.*\s-(?:-from-file|f)\b)"),
}
_READ_ONLY_GIT = frozenset({"status", "diff", "log", "show", "ls-files", "add", "commit", "blame", "grep",
                            "check-ignore", "rev-parse"})
_GIT_RUNS_RE = re.compile(  # git options that write a file or run a program
    r"\s(?:-c\b|--config-env|-O|--open-files-in-pager|--ext-diff|--textconv|--output|--exec\b)")
_GIT_VALUE_FLAGS = frozenset({"-C", "--git-dir", "--work-tree", "--namespace"})
_REDIRECT_RE = re.compile(r"\d?>{1,2}\s*([^\s;&|<>]+|\"[^\"]*\"|'[^']*')")
_NULL_SINK_RE = re.compile(r"(?i)^(?:/dev/null|\$null)$")
_NEVER_PLAIN_RE = re.compile(
    "[`\u2018\u2019\u201a\u201b\u201c\u201d\u201e]|\\$[({']|[<>]\\(|::|\\\\\r?\n|>\\||>&(?!\\d)")
_TIGHT_QUOTE_RE = re.compile(r"'[^'\r\n;&|<>%]*'|\"[^\"\r\n;&|<>^%`]*\"")
_NOT_PLAIN_RE = re.compile(r"[(){}#^'\"]")  # outside tight quotes
_STREAM_COPY_RE = re.compile(r"\d?>&\d|&>")
_CHAIN_RE = re.compile(r"\|\||&&|[;&|\r\n]")
_MAI_CALL_NAMED_RE = re.compile(r"(?i)(?:mai_cli\.py(['\"]?)|-m\s+mai)\s+(?:checkpoint|summary|type1)(?![\w-])")
# A wrapped checkpoint that is recorded: at most a change of folder before the call, and at most
# echoes of the exit code after it, all on one line. Every part but the call only reads. A bare
# string after the call is a print only in PowerShell (elsewhere a program). Not `git status`
# since v0.4.1 (R10): it can run a program set in the repository's Git settings.
_WRAP_PATH = r"(?:\"(?:[^\"`$%^!\\\r\n]|\\(?=[^\"\r\n]))*\"|'[^'\r\n]*'|[^\s\"'`$%^!;&|<>(){}]+)"
_WRAP_ECHO_ARG = r"(?:\"(?:[^\"`$%^!\\\r\n]|\$\?|\$LASTEXITCODE)*\"|'[^'\r\n]*'|[\w.:,-]+)"
_WRAP_PS_STRING = r"\"(?:[^\"`$%^!\\\r\n]|\$LASTEXITCODE)*\""


def _wrapped_checkpoint_re(powershell: bool, folder: str = "cd|pushd") -> re.Pattern[str]:
    after = r"echo[ \t]+" + _WRAP_ECHO_ARG + r"(?:[ \t]+" + _WRAP_ECHO_ARG + r")*"
    if powershell:
        after = r"(?:" + after + r"|" + _WRAP_PS_STRING + r")"
    return re.compile(
        r"(?i)^[ \t]*(?:(?:(?:" + folder + r")[ \t]+" + _WRAP_PATH + r")[ \t]*(?:&&|;)[ \t]*){0,2}"
        r"(?:&[ \t]*)?(?P<call>(?:\"[^\"`$%\r\n]*\"|[^\s\"'`$%;&|<>]+)[ \t]+(?:-I[ \t]+)?"
        r"(?:\"[^\"`$%\r\n]*mai_cli\.py\"|[^\s\"'`$%;&|<>]*mai_cli\.py)[ \t]+checkpoint[ \t]+"
        r"(?:\"[^\"`$%\\\r\n]*\"|'[^'\r\n]*'))"
        r"(?:[ \t]*(?:;|&&|\|\|)[ \t]*" + after + r")*[ \t]*;?[ \t]*$")


_WRAPPED_CHECKPOINT_RE = _wrapped_checkpoint_re(powershell=False)  # bash, or shell unknown
_WRAPPED_CHECKPOINT_CMD_RE = _wrapped_checkpoint_re(powershell=False, folder="cd|chdir|pushd")
_SMART_QUOTE_RE = re.compile("[\u2018-\u201f]")  # PowerShell reads these as quote marks
_WRAPPED_CHECKPOINT_PS_RE = _wrapped_checkpoint_re(
    powershell=True, folder="cd|chdir|pushd|sl|set-location|push-location")


def _runs_mai_call(command: str) -> bool:
    """True when the command runs MAI's checkpoint, summary or Type 1 call, not merely names it in text."""
    body = _without_heredoc_bodies(command)
    text = command if body is None else body
    for match in _MAI_CALL_NAMED_RE.finditer(text):
        before = text[:match.start()]
        if match.group(1) or (before.count('"') % 2 == 0 and before.count("'") % 2 == 0):
            return True
    return False


_MAI_STATUS_RE = re.compile(  # python [-I] <MAI's program> status, and nothing else
    r"(?i)^\s*(?:\"[\w:\\/. '()+&,-]*(?:python[\d.]*|py)(?:\.exe)?\"|[\w:\\/.-]*(?:python[\d.]*|py)(?:\.exe)?)\s+"
    r"(?:-I\s+)?(?:-m\s+mai|\"[\w:\\/. '()+&,-]*[\\/]mai_cli\.py\"|[\w:\\/.-]*mai_cli\.py)\s+status\s*$")
# A git/gh message in a heredoc with a quoted delimiter is only text.
_HEREDOC_START_RE = re.compile(r"<<(-?)\s*(['\"])(\w+)\2[^\n]*\n")


def _without_heredoc_bodies(command: str) -> str | None:
    """The command with the bodies of quoted-delimiter heredocs removed (None: one never ends)."""
    out, position = [], 0
    while True:
        start = _HEREDOC_START_RE.search(command, position)
        if start is None:
            return "".join(out) + command[position:]
        end_line = re.compile(r"^" + (r"\t*" if start.group(1) else "") + re.escape(start.group(3)) + r"$", re.M)
        end = end_line.search(command, start.end())
        if end is None:
            return None
        out.append(command[position:start.end()])
        position = end.start()


def _without_git_messages(command: str) -> str | None:
    """A git/gh command with its message text removed, or None when that is not certain.

    Messages are -m "..." (no $ or backtick), "$(cat <<'EOF' ... EOF\n)" and <<'EOF' ... EOF
    with a quoted delimiter. They are removed only when what is left holds no quote mark and
    no line break, so a message-like text inside another quoted argument never hides a line.
    """
    stripped = _without_heredoc_bodies(command)
    if stripped is None:
        return None
    stripped = re.sub(r"\"\$\(cat\s*<<-?\s*(['\"])(\w+)\1[^\n]*\n\s*\2\s*\n\s*\)\"", " ", stripped)
    stripped = re.sub(r"<<-?\s*(['\"])(\w+)\1[^\n]*\n\t*\2[ \t]*(?=\n|$)", " ", stripped)
    # A removed message leaves a ";" here, so another quoted argument cannot reach across it.
    rest = _TIGHT_QUOTE_RE.sub(lambda m: "_" * len(m.group(0)), _MESSAGE_RE.sub(";", stripped))
    if re.search(r"['\"\r\n]", rest.rstrip()):
        return None
    return _MESSAGE_RE.sub(" ", stripped)


def _path_key(path: str) -> str:
    """A path for comparison: / for \\, lower case, no trailing separator."""
    return re.sub(r"[\\/]+", "/", path).rstrip("/").lower()


def _names_mai_files(text: str, extra: Sequence[str]) -> bool:
    for value in (text, re.sub(r"['\"^`]", "", text), re.sub(r"(?<=[\w.])\\(?=[a-zA-Z])", "", text)):  # .m''ai, .m\\ai
        if _DOT_MAI_RE.search(value) or _MAI_HOME_RE.search(value):
            return True
        if _MAI_PARENT_RE.search(value) and _MAI_WORD_RE.search(value):
            return True
        lowered = value.replace("\\", "/").lower()
        for name in extra:
            name = name.replace("\\", "/").rstrip("/").lower()
            if name and re.search(re.escape(name) + r"(?=[/\s\"'`;|&)<>*?.,+]|$)", lowered):
                return True
    return False


def _inside_mai_files(cwd: object, extra: Sequence[str]) -> bool:
    if not isinstance(cwd, str) or not cwd:
        return False
    value = cwd.replace("\\", "/").rstrip("/").lower() + "/"
    if re.search(r"/\.mai\.?/", value):
        return True
    return any(name and value.startswith(name.replace("\\", "/").rstrip("/").lower() + "/") for name in extra)


def _git_only_reads(part: str) -> bool:
    if _GIT_RUNS_RE.search(re.sub(r"['\"]", "", part)):  # '-c' is -c to git
        return False
    words = [w.strip("'\"") for w in re.findall(r"'[^']*'|\"[^\"]*\"|\S+", part)]
    index = 1
    while index < len(words):
        word = words[index]
        if word in _GIT_VALUE_FLAGS:
            index += 2
        elif word.startswith("-"):
            index += 1
        else:
            return word.lower() in _READ_ONLY_GIT
    return False


def _first_word(part: str) -> tuple[str, int]:
    match = re.match(r"\s*([^\s'\"]*)", part)
    return match.group(1), match.end()


def _part_only_reads(part: str, names: Callable[[str], bool], inside: bool) -> bool:
    """Whether one simple command only reads (inside: it runs in one of the guarded folders)."""
    for target in _REDIRECT_RE.findall(part):
        if names(target) or (inside and not _NULL_SINK_RE.match(target.strip("\"'"))):
            return False
    first, end = _first_word(part)
    if not first:
        return not part.strip()
    word = first.lower()
    if re.search(r"[\\/]", word):
        return False  # ./cat is not cat: a reader is a bare name
    word = word.removesuffix(".exe")
    bare = re.sub(r"['\"]", "", part)  # '-delete' is -delete to the program
    if word == "git":
        return _git_only_reads(part)
    if word in _READ_ONLY:
        return True
    if word in _READ_ONLY_FORMS:
        return bool(_READ_ONLY_FORMS[word].search(bare[_first_word(bare)[1]:] + " "))
    return False


def touches_mai_files(command: str, extra: Sequence[str] = (), cwd: object = None) -> bool:
    """Whether a shell command may change the project's .mai folder or MAI's own folder.

    A command that names them, or runs inside them, is allowed only in the strict plain form
    described above. After a change into one of the folders, output may go only to a null device.
    """
    if _MAI_STATUS_RE.match(command):
        return False  # MAI's own status call
    return _changes_named(command, lambda text: _names_mai_files(text, extra), _inside_mai_files(cwd, extra))


def _changes_named(command: str, names: Callable[[str], bool], inside: bool) -> bool:
    """Whether a shell command that names guarded files (``names``), or runs inside their folder
    (``inside``), may do more than read them: the strict plain form described above."""
    if not inside and not names(command):
        return False
    if re.match(r"\s*(?:git|gh)\s", command):  # a commit message or PR text only mentions them
        stripped = _without_git_messages(command)
        if stripped is not None:
            if not inside and not names(stripped):
                return False
            command = stripped
    if _NEVER_PLAIN_RE.search(command):
        return True
    masked = _TIGHT_QUOTE_RE.sub(lambda m: "_" * len(m.group(0)), command)
    masked = _STREAM_COPY_RE.sub(lambda m: " " * len(m.group(0)), masked)
    if _NOT_PLAIN_RE.search(masked):
        return True
    parts, start = [], 0
    for match in _CHAIN_RE.finditer(masked):
        parts.append(command[start:match.start()])
        start = match.end()
    parts.append(command[start:])
    for part in parts:
        if not _part_only_reads(part, names, inside):
            return True
        if _first_word(part)[0].lower() in _CHANGE_FOLDER:
            inside = True  # the folder may be reached in pieces (cd ~/AppData/Local; cd MAI)
    return False


# The apps' hook settings (v0.4.1): a shell command that changes them may switch MAI off, so it
# waits for "MAI approve config", best effort as for MAI's own files. Reading them stays free.
# Names are matched at the end of a path, so a user-level file (~/.claude/settings.json) counts too.
HOOK_SETTINGS = (".claude/settings.json", ".claude/settings.local.json", ".codex/hooks.json", ".codex/config.toml",
                 ".agents/hooks.json", ".gemini/config/hooks.json", ".gemini/config/config.json",
                 ".gemini/settings.json")
_SETTINGS_FOLDERS_RE = re.compile(r"(?i)(?<![\w.$%-])\.(?:claude|codex|agents|gemini(?:[\\/]+config)?)[\\/]*"
                                  r"(?=[\s\"'`;|&)]|$)")
_SETTINGS_FOLDER_NAMED_RE = re.compile(r"(?i)(?<![\w.$%-])\.(?:claude|codex|agents|gemini)(?![\w-])")
_SETTINGS_BASENAMES = ("settings.json", "settings.local.json", "hooks.json", "config.toml", "config.json")
_REMOVERS = frozenset({"rm", "rmdir", "rd", "del", "erase", "remove-item", "ri", "mv", "move", "move-item", "mi",
                       "ren", "rename-item", "rni"})


def _path_text(text: str) -> list[str]:
    """The ways a command may spell a path: as written, without quote tricks, with / for \\."""
    values = (text, re.sub(r"['\"^`]", "", text), re.sub(r"(?<=[\w.])\\(?=[a-zA-Z])", "", text))
    return [re.sub(r"[\\/]+", "/", value).lower() for value in values]


def names_paths(text: str, names: Sequence[str]) -> bool:
    """Whether the text names one of these paths (lowercase, / separated; the end of a longer path counts)."""
    for value in _path_text(text):
        for name in names:
            if name and re.search(r"(?<![\w.$%-])" + re.escape(name) + r"(?=[/\s\"'`;|&)<>*?,+]|$)", value):
                return True
    return False


def changes_named_files(command: str, names: Sequence[str]) -> bool:
    """Whether a shell command may change one of these files: it names one and is not a plain read."""
    names = [re.sub(r"[\\/]+", "/", n).rstrip("/").lower() for n in names if n]
    return bool(names) and _changes_named(command, lambda text: names_paths(text, names), False)


def changes_hook_settings(command: str, extra: Sequence[str] = ()) -> bool:
    """Whether a shell command may change or remove the apps' hook settings (``extra``: more of them,
    such as the settings in CLAUDE_CONFIG_DIR). Removing or moving a folder that holds them counts."""
    names = [*HOOK_SETTINGS, *extra]
    if _SETTINGS_FOLDER_NAMED_RE.search(re.sub(r"[\\/]+", "/", command)):
        names += _SETTINGS_BASENAMES  # cd .claude; rm settings.json
    if changes_named_files(command, names):
        return True
    masked = _TIGHT_QUOTE_RE.sub(lambda m: m.group(0)[0] + m.group(0)[1:-1].replace(";", "_") + m.group(0)[-1], command)
    for part in _CHAIN_RE.split(masked):
        word = re.split(r"[\\/]", _first_word(part)[0].strip("'\""))[-1].lower().removesuffix(".exe")
        if word in _REMOVERS and any(_SETTINGS_FOLDERS_RE.search(v) for v in _path_text(part)):
            return True
    return False


# Words that suggest an external effect without a recognizable command:
# MAI cannot tell, so it warns and records instead of enforcing (MEM-UR-08).
def _unquoted_line_break(command: str) -> bool:
    quote = ""
    escaped = False
    for ch in command:
        if escaped:
            escaped = False
        elif ch == "\\" and quote != "'":
            escaped = True
        elif quote:
            if ch == quote:
                quote = ""
        elif ch in "'\"":
            quote = ch
        elif ch in "\r\n":
            return True
    return bool(quote)  # unbalanced quotes: not safe to recognize


UNCERTAIN_TEXT_RE = re.compile(r"(?i)\b(?:deploy|release|publish|upload|ship)\b")
GIT_PUSH_TEXT_RE = re.compile(r"(?i)\bgit\b[^\n]*\bpush\b")


def mentions_protected(text: str) -> bool:
    return bool(PROTECTED_TEXT_RE.search(text))


class ShellGitNormalizer:
    """Normalize platform tool events into platform-neutral action intents.

    Shell evaluation is deliberately forbidden. Direct Git invocations and
    explicitly configured token-vector aliases are parsed exactly. Commands
    that cannot be parsed (chains, substitutions, nested shells) are ambiguous
    publications when they mention a protected operation, so protected actions
    fail closed; any other command is ordinary local work and is not blocked.
    """

    _CHAIN_RE = re.compile(r"(?:\r|\n|&&|\|\||[;|<>\x60])")
    _SUBSTITUTION_RE = re.compile(r"(?:\$\(|\x60|%[^%]+%|\$\{[^}]+\})")
    _POWERSHELL_UNSAFE_RE = re.compile(
        r"(?i)(?:--%|-encodedcommand\b|-enc\b|invoke-expression\b|iex\b|start-process\b)"
    )
    _CMD_UNSAFE_RE = re.compile(r"(?i)(?:\^|\bcall\b|\bstart\b|/c\b|/k\b)")
    _READ_ONLY = {"status", "log", "diff", "show", "rev-parse", "ls-remote", "ls-files", "blame", "describe"}
    _GIT_GLOBAL_VALUE_OPTIONS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}
    _PUSH_VALUE_OPTIONS = {"--receive-pack", "--repo", "--exec", "--push-option"}

    def __init__(self, *, aliases: Mapping[str, Sequence[str]] | None = None,
                 mai_paths: Sequence[str] = (), mai_entry: str | None = None) -> None:
        self.mai_paths = tuple(mai_paths)
        # MAI's installed program (R10): only it records a checkpoint, summary or Type 1.
        self.mai_entry = _path_key(mai_entry) if mai_entry else None
        self.aliases = {
            name.lower(): tuple(tokens) for name, tokens in (aliases or {}).items()
        }
        if any(not name or not tokens or any(not isinstance(t, str) or not t for t in tokens)
               for name, tokens in self.aliases.items()):
            raise ValueError("aliases must be non-empty deterministic token vectors")

    @staticmethod
    def _basename(value: str) -> str:
        return re.split(r"[\\/]", value)[-1].lower()

    def _tokenize(self, command: str, shell: str, lenient: bool = False) -> list[str] | None:
        shell = shell.lower()
        # The strict reading decides what a command is: any chain character, even inside quotes,
        # makes it unreadable as a single command. The lenient reading (see normalize) only asks
        # whether a command changes the project: operators inside complete quotes are text there
        # (a commit message "fix a; b"). It never decides what is stopped (Q-031, round 5).
        unquoted = command
        if lenient:
            if shell in {"cmd", "cmd.exe", "batch"}:
                quoted = r'"[^"]*"'
            elif shell in {"powershell", "pwsh"}:
                quoted = r"'[^']*'|\"[^\"]*\""
            else:
                quoted = r"'[^']*'|\"(?:[^\"\\]|\\.)*\""
            unquoted = re.sub(quoted, " ", command)
        if (self._CHAIN_RE.search(unquoted) or re.search(r"[\r\n\x60]", command)
                or (shell in {"cmd", "cmd.exe", "batch"} and "&" in unquoted)  # cmd's own separator
                or self._SUBSTITUTION_RE.search(command)):
            return None
        if shell in {"powershell", "pwsh"} and self._POWERSHELL_UNSAFE_RE.search(command):
            return None
        if shell in {"cmd", "cmd.exe", "batch"} and self._CMD_UNSAFE_RE.search(command):
            return None
        supported = {
            "posix", "bash", "sh", "direct", "powershell", "pwsh",
            "cmd", "cmd.exe", "batch",
        }
        if shell not in supported:
            return None
        try:
            argv = shlex.split(
                command, posix=shell in {"posix", "bash", "sh", "direct"}
            )
        except ValueError:
            return None
        if shell not in {"posix", "bash", "sh", "direct"}:
            argv = [
                arg[1:-1] if len(arg) >= 2 and arg[0] == arg[-1] == '"' else arg
                for arg in argv
            ]
        return argv or None

    def _expand_entrypoint(self, argv: list[str]) -> list[str] | None:
        executable = self._basename(argv[0])
        if executable in {"git", "git.exe"}:
            return argv
        alias = self.aliases.get(executable)
        if alias is not None:
            expanded = [*alias, *argv[1:]]
            return expanded if self._basename(expanded[0]) in {"git", "git.exe"} else None
        if executable in {"command", "command.exe"} and len(argv) > 1:
            return argv[1:] if self._basename(argv[1]) in {"git", "git.exe"} else None
        if executable == "env":
            index = 1
            while index < len(argv) and re.fullmatch(
                r"[A-Za-z_][A-Za-z0-9_]*=[^\x00]*", argv[index]
            ):
                index += 1
            if index < len(argv) and self._basename(argv[index]) in {"git", "git.exe"}:
                return argv[index:]
        return None

    def _split_git(self, argv: list[str]) -> tuple[str | None, list[str], str | None]:
        index = 1
        cwd_override: str | None = None
        while index < len(argv):
            token = argv[index]
            if token == "--":
                index += 1
                break
            if token in self._GIT_GLOBAL_VALUE_OPTIONS:
                if index + 1 >= len(argv):
                    return None, [], None
                if token == "-C":
                    cwd_override = argv[index + 1]
                if token == "-c" and argv[index + 1].lower().startswith("alias."):
                    return None, [], None  # an inline alias can hide any subcommand
                index += 2
                continue
            if token.startswith(("--git-dir=", "--work-tree=", "--namespace=")):
                index += 1
                continue
            if token.startswith("-"):
                return None, [], None
            return token.lower(), argv[index + 1 :], cwd_override
        return None, [], cwd_override

    def _normalize_push(self, args: list[str], worktree: str) -> ActionIntent:
        force_mode = "none"
        positional: list[str] = []
        delete = False
        tags = False
        set_upstream = False
        index = 0
        while index < len(args):
            token = args[index]
            if token == "--":
                positional.extend(args[index + 1 :])
                break
            if token in {"--force", "-f"}:
                force_mode = "force"
            elif token == "--force-with-lease" or token.startswith("--force-with-lease="):
                force_mode = "force-with-lease"
            elif token in {"--delete", "-d"}:
                delete = True
            elif token == "--tags":
                tags = True
            elif token in {"--set-upstream", "-u"}:
                set_upstream = True
            elif token in self._PUSH_VALUE_OPTIONS:
                if index + 1 >= len(args):
                    return ActionIntent("git.publish", worktree, {"argv": args}, ambiguous=True)
                index += 1
            elif any(token.startswith(option + "=") for option in self._PUSH_VALUE_OPTIONS):
                pass
            elif token.startswith("-"):
                return ActionIntent("git.publish", worktree, {"argv": args}, ambiguous=True)
            else:
                positional.append(token)
            index += 1
        if len(positional) > 2 or (delete and len(positional) != 2):
            return ActionIntent("git.publish", worktree, {"argv": args}, ambiguous=True)
        parameters: dict[str, Any] = {
            "remote": positional[0] if positional else None,
            "refspec": positional[1] if len(positional) == 2 else None,
            "force_mode": force_mode,
        }
        if delete:
            parameters["delete"] = True
        if tags:
            parameters["tags"] = True
        if set_upstream:
            parameters["set_upstream"] = True
        return ActionIntent("git.publish", worktree, parameters)

    _CHANGES = {"git.local_commit", "filesystem.write", "filesystem.delete"}

    def normalize(self, event: NativeToolEvent) -> ActionIntent:
        """What the action is (strict reading), plus "also_changes" when a lenient reading of the
        same shell command finds a change to the project that the strict reading could not see.
        The lenient reading only ever adds that mark; the class and "ambiguous" stay strict."""
        intent = self._classify(event)
        if (event.tool != "shell" or event.parameters.get("_lenient") or intent.action_class in self._CHANGES
                or intent.action_class.startswith("mai.") or intent.normalized_parameters.get("also_changes")):
            return intent
        lenient = self._classify(NativeToolEvent(event.tool, {**event.parameters, "_lenient": True}))
        if lenient.action_class in self._CHANGES or lenient.normalized_parameters.get("also_changes"):
            return ActionIntent(intent.action_class, intent.canonical_resource,
                                {**intent.normalized_parameters, "also_changes": True}, ambiguous=intent.ambiguous)
        return intent

    def _classify(self, event: NativeToolEvent) -> ActionIntent:
        if event.tool == "filesystem.read":
            path = event.parameters.get("path")
            return ActionIntent(
                "filesystem.read", str(path or "."), {},
                ambiguous=not isinstance(path, str),
            )
        if event.tool in {"filesystem.write", "filesystem.delete"}:
            path = event.parameters.get("path")
            if not isinstance(path, str) or not path:
                return ActionIntent(event.tool, ".", dict(event.parameters), ambiguous=True)
            return ActionIntent(
                event.tool, path,
                {k: v for k, v in event.parameters.items() if k != "path"},
            )
        if event.tool == "observe":
            return ActionIntent("observe", ".", {})
        if event.tool == "tool":
            name = str(event.parameters.get("name", ""))
            if PROTECTED_TOOL_RE.search(name):
                return ActionIntent("external.publish", name, {"tool": name})
            return ActionIntent("tool.other", name or "unknown", {})
        if event.tool != "shell":
            return ActionIntent("unknown", ".", dict(event.parameters), ambiguous=True)
        command = event.parameters.get("command")
        cwd = event.parameters.get("cwd", ".")
        if not isinstance(command, str) or not command.strip():
            return ActionIntent("unknown", ".", {}, ambiguous=True)
        shell = event.parameters.get("shell")
        checkpoint = self._checkpoint(command, shell=shell)
        if checkpoint is not None:
            return ActionIntent("mai.checkpoint", str(cwd), {"summary": checkpoint})
        summary = self._checkpoint(command, verb="summary", shell=shell)
        if summary is not None:
            return ActionIntent("mai.summary", str(cwd), {"summary": summary})
        type1 = self._checkpoint(command, verb="type1", shell=shell)
        if type1 is not None:
            return ActionIntent("mai.type1", str(cwd), {"file": type1})
        if _runs_mai_call(command):
            # MAI's own checkpoint, summary or Type 1 call in another form. A checkpoint after a
            # change of folder or before an exit-code echo is recorded (every other part only
            # reads). A command that does not name MAI's files is handled as before this rule.
            # Anything else is not run, and the assistant is told to run the call alone.
            # The call itself must pass the exact checkpoint check (a python interpreter, MAI's
            # program, plain text); single quotes count as quotes only in bash and PowerShell.
            pattern = {"powershell": _WRAPPED_CHECKPOINT_PS_RE, "cmd": _WRAPPED_CHECKPOINT_CMD_RE}.get(
                str(shell), _WRAPPED_CHECKPOINT_RE)
            wrapped = None if re.search("[\r\n\u2018-\u201f]", command) else pattern.match(command)
            if wrapped is not None and ("'" not in command or shell in ("bash", "powershell")):
                text = self._checkpoint(wrapped.group("call"), shell=shell)
                if text is not None:
                    return ActionIntent("mai.checkpoint", str(cwd), {"summary": text})
            if runs_mai_admin(command) or touches_mai_files(command, self.mai_paths, cwd):
                return ActionIntent("mai.call_form", str(cwd), {"command": command[:300]})
        if runs_mai_admin(command) or touches_mai_files(command, self.mai_paths, cwd):
            # MAI's installer, settings, window or files: the assistant may not change
            # MAI from a conversation (O3); the user does it in the MAI window.
            return ActionIntent("mai.files", str(cwd), {"command": command[:300]})
        segments = self._segments(command)
        if segments is not None and len(segments) > 1:
            return self._normalize_chain(segments, event)
        argv = self._tokenize(command, str(event.parameters.get("shell", "posix")),
                              lenient=bool(event.parameters.get("_lenient")))
        if argv is None:
            return self._local_or_ambiguous(command, cwd)
        expanded = self._expand_entrypoint(argv)
        if not expanded:
            executable = self._basename(argv[0])
            if executable in self._RUNNERS or executable.endswith((".sh", ".ps1", ".bat", ".cmd")):
                return self._local_or_ambiguous(command, cwd)  # may run arbitrary text
            if executable in {"echo", "printf", "write-output", "write-host", "cat", "type"}:
                return ActionIntent("shell.local", str(cwd), {})
            # Quoted multi-word arguments are data, not commands.
            visible = " ".join(t for t in argv if not any(ch.isspace() for ch in t))
            return self._local_or_ambiguous(visible, cwd)
        argv = expanded
        subcommand, args, cwd_override = self._split_git(argv)
        worktree = cwd_override or cwd
        if not isinstance(worktree, str) or not worktree:
            return ActionIntent("git.publish", ".", {"argv": args}, ambiguous=True)
        if subcommand == "commit":
            return ActionIntent("git.local_commit", worktree, {"argv": args})
        if subcommand in self._READ_ONLY:
            return ActionIntent("git.read_or_local", worktree, {"argv": [subcommand, *args]})
        if subcommand is None:
            if any(t.lower().startswith("alias.") for t in argv):
                return ActionIntent("git.publish", worktree, {"command": command}, ambiguous=True)
            return self._local_or_ambiguous(command, worktree)
        if subcommand in {"send-pack", "svn"} or (subcommand == "subtree" and "push" in args):
            return ActionIntent("git.publish", worktree, {"argv": [subcommand, *args]}, ambiguous=True)
        if subcommand != "push":
            return ActionIntent("git.local", worktree, {"argv": [subcommand, *args]})
        return self._normalize_push(args, worktree)

    _RUNNERS = {"sh", "bash", "zsh", "dash", "sh.exe", "bash.exe", "cmd", "cmd.exe", "powershell",
                "powershell.exe", "pwsh", "pwsh.exe", "python", "python.exe", "python3", "py",
                "node", "node.exe", "eval", "xargs", "ssh", "wsl", "wsl.exe", "env", "start",
                "invoke-expression", "iex", "make", "npx", "uvx", "pipx"}
    _OPERATORS = set(";&|()")
    _SEVERITY = {"mai.files": 7, "mai.call_form": 7, "git.publish": 6, "external.publish": 5, "filesystem.write": 4,
                 "filesystem.delete": 4, "unknown": 4, "git.local_commit": 3, "shell.uncertain": 3,
                 "git.local": 2, "mai.checkpoint": 1, "mai.summary": 1, "mai.type1": 1}

    def _segments(self, command: str) -> list[str] | None:
        """Split a chained command into simple commands, quote-aware.

        Returns None when the command cannot be split safely (substitutions,
        line breaks, unbalanced quotes); the caller then falls back to the
        conservative text check. Redirections and their targets are dropped
        from a segment; quoted text never creates a separator.
        """
        if self._SUBSTITUTION_RE.search(command) or "\n" in command or "\r" in command:
            return None
        try:
            lexer = shlex.shlex(command, posix=True, punctuation_chars=";&|<>()")
            lexer.whitespace_split = True
            tokens = list(lexer)
        except ValueError:
            return None
        segments: list[list[str]] = [[]]
        skip_next = False
        for token in tokens:
            if skip_next:
                skip_next = False
                continue
            if token and set(token) <= set("<>&") and ("<" in token or ">" in token):
                skip_next = not token.endswith("&")  # "2>&1" style keeps no target
                continue
            if token and set(token) <= self._OPERATORS:
                segments.append([])
                continue
            segments[-1].append(token)
        return [shlex.join(seg) for seg in segments if seg]

    def _normalize_chain(self, segments: list[str], event: NativeToolEvent) -> ActionIntent:
        """Classify each simple command; the most serious one stands for the chain.

        A checkpoint at the end of a chain whose other parts are all ordinary
        local work is recorded; a protected part always wins over it.
        """
        intents = [self.normalize(NativeToolEvent("shell", {**event.parameters, "command": seg}))
                   for seg in segments]
        worst = max(intents, key=lambda i: (self._SEVERITY.get(i.action_class, 0), i.ambiguous))
        moves = any(self._basename(seg.split(" ", 1)[0]) in {"cd", "pushd", "set-location", "sl", "chdir"}
                    for seg in segments)
        if moves and worst.action_class.startswith("git.") and not worst.ambiguous:
            # The directory changed inside the chain: the repository is not certain.
            worst = ActionIntent(worst.action_class, worst.canonical_resource,
                                 dict(worst.normalized_parameters), ambiguous=True)
        if worst.action_class in {"git.publish", "external.publish", "shell.uncertain"} and any(
                i.action_class in self._CHANGES or i.normalized_parameters.get("also_changes") for i in intents):
            # "commit && push": the push stands for the chain, and the chain still changed the project.
            worst = ActionIntent(worst.action_class, worst.canonical_resource,
                                 {**worst.normalized_parameters, "also_changes": True}, ambiguous=worst.ambiguous)
        checkpoints = [i for i in intents if i.action_class == "mai.checkpoint"]
        if (checkpoints and self._SEVERITY.get(worst.action_class, 0) <= 2 and not worst.ambiguous
                and not any(i.normalized_parameters.get("also_changes") for i in intents)):
            return checkpoints[-1]
        if worst.action_class == "mai.checkpoint":
            return ActionIntent("shell.local", worst.canonical_resource, {})
        return worst

    _INTERPRETERS = {"python", "python.exe", "python3", "python3.exe", "py", "py.exe"}

    def _checkpoint(self, command: str, verb: str = "checkpoint", shell: object = None) -> str | None:
        """Recognize exactly ``<python> [-I] <...>/mai_cli.py checkpoint <summary...>``.

        Chains, substitutions and redirections are rejected first, so nothing
        can ride along with a checkpoint. The checkpoint is recorded by the
        PreToolUse hook (which knows the session); the command itself only
        prints a confirmation.
        """
        # Substitutions expand even inside double quotes: reject anywhere.
        # Chain/redirect operators are rejected only outside quotes, so a
        # quoted summary may contain ";" but nothing can run after it.
        # A line break separates commands unless it is inside quotes, so a
        # multi-line quoted summary is fine but nothing may follow on a new line.
        if "mai_cli.py" not in command.lower() or verb not in command:
            return None  # quick: most commands are not MAI's own calls
        if self._SUBSTITUTION_RE.search(command) or _unquoted_line_break(command):
            return None
        if shell != "bash" and re.search(r"\\[\"']", command):
            return None  # bash reads \" as a quote mark in the text; PowerShell and cmd end the string there
        if _SMART_QUOTE_RE.search(command):
            return None  # PowerShell ends a string at a curly quote; shlex does not
        try:
            lexer = shlex.shlex(command, posix=True, punctuation_chars=";&|<>()")
            lexer.whitespace_split = True
            argv = list(lexer)
        except ValueError:
            return None
        if argv and argv[0] == "&":
            argv = argv[1:]
        if any(token and set(token) <= set(";&|<>()") for token in argv):
            return None
        if argv and argv[0] == "&":  # PowerShell call operator
            argv = argv[1:]
        if len(argv) < 3 or self._basename(argv[0]) not in self._INTERPRETERS:
            return None
        if re.search(r"[\\/]", argv[0]) and not re.match(r"(?:[A-Za-z]:)?[\\/]", argv[0]):
            return None  # a python in a folder named from here (.\python.exe) is not one MAI knows
        if any(re.search(r"[{},*?\[\]~]", token) for token in argv[:3]):
            return None  # script blocks, PowerShell argument lists, expansions in the program or its path
        index = 1
        if argv[index] == "-I":
            index += 1
        if index + 1 >= len(argv) or self._basename(argv[index]) != "mai_cli.py":
            return None
        if self.mai_entry is not None and _path_key(argv[index]) != self.mai_entry:
            return None  # another file with the same name (R10)
        if argv[index + 1] != verb:
            return None
        summary = " ".join(argv[index + 2:]).strip()
        return summary or None

    @staticmethod
    def _local_or_ambiguous(command: str, cwd: object) -> ActionIntent:
        worktree = cwd if isinstance(cwd, str) and cwd else "."
        if GIT_PUSH_TEXT_RE.search(command):
            return ActionIntent("git.publish", worktree, {"command": command}, ambiguous=True)
        if mentions_protected(command):
            return ActionIntent("external.publish", worktree, {"command": command})
        if UNCERTAIN_TEXT_RE.search(command):
            return ActionIntent("shell.uncertain", worktree, {"command": command[:300]})
        return ActionIntent("shell.local", worktree, {})
