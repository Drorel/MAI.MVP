"""The MAI window's page and the requests it makes, on this computer only.

MAI's rules decide what an assistant may do, so the address must not be a way around
them: it opens with a key that works once, and every request needs the key the page
got for it, the exact host name and the page's own origin.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import shutil
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable

from .. import conversation, rules_page
from ..adapters import ADAPTERS
from ..assembly import (DIGEST_LIMIT, _template, _text_id, approved_digest, hebrew, methodology_context, own_digest,
                        own_digest_path, rule_files, save_own_digest)
from ..cli import (_command, _log_error, configured_projects, enable_project, hooked_platforms,
                   sync_user_hook, write_hook_config)
from ..core.atomic_fs import replace_atomic
from ..core.rules import decode_rules, load_rules
from ..installation import Installation, InstallationError, find_project
from ..settings import (ENDINGS, LANGUAGES, REMOVABLE_RULES, SUMMARY_MODES, load_builtin_off, load_settings,
                        save_builtin_off, save_settings)
from .. import help as mai_help
from . import desktop, rules_file
from .rules_file import RuleProblem

PAGE = Path(__file__).with_name("page.html")
MAX_REQUEST = 1_000_000
KEPT_COPIES = 20
FIRST_VISIT_SECONDS = 120
CLOSED_SECONDS = 12
BEAT_SECONDS = 3
ALL = "all"  # the rules for all projects, where the page would name a project


def help_data() -> str:
    """The help text as JSON that cannot end its script element (no "<" at all)."""
    return json.dumps(mai_help.load(), ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


class WindowError(Exception):
    """``code`` is explained to the user by the page."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(detail or code)
        self.code, self.detail = code, detail


class Window:
    """What the page can do. Every change is made by the user, in the window."""

    def __init__(self, home: Path | None = None) -> None:
        self.home = Installation.load(home).home
        self._lock = threading.Lock()
        self._choosing = threading.Lock()

    # -- reading
    def _language(self, asked: object) -> str:
        chosen = load_settings(self.home)["language"]
        if asked in rules_page.TEXT:
            return str(asked)
        return chosen if chosen in rules_page.TEXT else rules_page.system_language()

    def _project(self, project: object) -> tuple[Installation, str, dict[str, Any], Path]:
        installation = Installation.load(self.home)
        for root, _ in configured_projects(self.home):
            found = find_project(installation, str(root))
            if found and found[0] == project:
                return installation, found[0], found[1], Path(found[1]["project_root"])
        raise WindowError("no-project")

    def state(self, data: dict[str, Any]) -> dict[str, Any]:
        installation = Installation.load(self.home)
        projects = []
        for root, platforms in configured_projects(self.home):
            found = find_project(installation, str(root))
            if found:
                root = root.resolve()  # the name as the user wrote it; the record keeps small letters
                projects.append({"id": found[0], "name": root.name or str(root), "path": str(root),
                                 "platforms": platforms})
        return {"version": installation.version, "language": self._language(data.get("language")),
                "settings": load_settings(self.home), "projects": projects}

    @staticmethod
    def _read(path: Path) -> tuple[str, bytes]:
        try:
            raw = path.read_bytes()
        except FileNotFoundError:
            return "", b""
        except OSError as exc:
            raise WindowError("file", str(exc)) from exc
        try:
            return decode_rules(raw), raw
        except UnicodeDecodeError as exc:
            raise WindowError("file", f"{path}: {exc}") from exc

    def _reserved(self) -> frozenset[str]:
        """The rule IDs of every project: a rule for all projects with such an ID would switch that one off."""
        found: set[str] = set()
        for root, _ in configured_projects(self.home):
            rules = load_rules(rule_files(Installation.load(self.home), root)[2:])
            found |= rules.ids() | {rule_id.lower() for rule_id, _, _ in rules.texts}
        return frozenset(found)

    def everywhere(self, data: dict[str, Any]) -> dict[str, Any]:
        """The rules for all projects, and the file that takes them to ordinary Claude conversations."""
        installation = Installation.load(self.home)
        language = self._language(data.get("language"))
        files = conversation.rule_files(installation)
        value = self._rules(files, language)
        kinds = conversation.effects(load_rules(files))
        for rule in value["rules"]:
            enforced = any(block.enforced for block in rules_file.blocks(rule["text"]))
            rule["chat"] = "" if rule["problem"] else kinds.get((rule["id"].lower(), enforced), "")
        taken = {rule["id"].lower() for rule in value["rules"]} | self._reserved()
        taken |= {rule_id.lower() for rule_id, _, _ in rules_page.described(load_rules(files), language)}
        return {**value, "id": ALL, "path": str(files[-1]), "platforms": [], "verified": True, "always": [], "shared": [],
                "next_id": rules_file.next_id(taken), "plugin": conversation.status(installation)}

    def make_plugin(self, data: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            installation = Installation.load(self.home)
            try:
                target = conversation.make(installation, desktop.downloads(self.home))
            except conversation.PluginProblem as exc:
                raise WindowError(exc.code, exc.detail) from exc
            except OSError as exc:
                raise WindowError("plugin-file", str(exc)) from exc
        return {"path": str(target)}

    def show_plugin(self, data: dict[str, Any]) -> dict[str, Any]:
        """Only the file that MAI made last; the page names no path."""
        made = conversation.last_made(Installation.load(self.home))
        if made is None or not Path(made["path"]).is_file():
            raise WindowError("plugin-gone")
        desktop.show_file(Path(made["path"]))
        return {}

    def _rules(self, files: list[Path], language: str) -> dict[str, Any]:
        """The last of these files as the page shows and changes it, read together with the ones before it."""
        loaded = load_rules(files)
        told = rules_page.TEXT[language]["guidance"]
        everything = rules_page.described(loaded, language)
        effects = {(rule_id.lower(), effect != told): effect for rule_id, _, effect in everything}
        path = files[-1]
        unreadable, locked = "", False
        try:
            text, raw = self._read(path)
        except WindowError as exc:  # the project's other parts still work
            text, raw, unreadable = "", b"", exc.detail
            locked = isinstance(exc.__cause__, OSError)
        mine = []
        blocks = rules_file.blocks(text)
        starts = {block.start for block in blocks}
        for block in blocks:
            problem = loaded.outcomes.get((str(path), block.start), "not read")
            mine.append({"id": block.id, "title": block.title, "problem": problem,
                         "effect": "" if problem else effects.get((block.id.lower(), block.enforced), ""),
                         "form": rules_file.from_text(block.text), "text": block.text})
        known = {rule["id"].lower() for rule in mine}
        return {
            "rules": mine,
            "unreadable": unreadable, "locked": locked,
            "loose": [problem for (name, start), problem in loaded.outcomes.items()
                      if problem and name == str(path) and start not in starts],
            "more": [[title, effect] for rule_id, title, effect in everything if rule_id.lower() not in known],
            "other_problems": [p for p in loaded.problems if not p.startswith(str(path))],
            "next_id": rules_file.next_id(known | {rule_id.lower() for rule_id, _, _ in everything}),
            "revision": hashlib.sha256(raw).hexdigest(),
            "limit": rules_page.TEXT[language]["limit"],
        }

    def project(self, data: dict[str, Any]) -> dict[str, Any]:
        if data.get("project") == ALL:
            return self.everywhere(data)
        installation, project_id, info, root = self._project(data.get("project"))
        language = self._language(data.get("language"))
        files = rule_files(installation, root)
        value = self._rules(files, language)
        shared = rules_page.described(load_rules(files[:2]), language)
        known = {rule_id.lower() for rule_id, _, _ in shared} | {rule["id"].lower() for rule in value["rules"]}
        everything = rules_page.described(load_rules(files), language)
        return {
            **value,
            "id": project_id, "path": str(root.resolve()), "platforms": hooked_platforms(root),
            "verified": methodology_context(installation, project_id).text is not None,
            "always": rules_page.builtin_items(language, load_settings(self.home)["summary"],
                                               list(info.get("protected_paths") or []),
                                               load_builtin_off(self.home, project_id), load_settings(self.home)["ending"]),
            "shared": [[title, effect] for _, title, effect in shared],
            "more": [[title, effect] for rule_id, title, effect in everything if rule_id.lower() not in known],
        }

    # -- changing
    def _change_rules(self, data: dict[str, Any], rule: str | None) -> dict[str, Any]:
        with self._lock:
            if data.get("project") == ALL:
                installation, reserved = Installation.load(self.home), self._reserved()
                (*others, path), kept = conversation.rule_files(installation), self.home / "rules-history"
            else:
                installation, project_id, _, root = self._project(data.get("project"))
                *others, path = rule_files(installation, root)
                reserved, kept = frozenset(), installation.project_dir(project_id) / "rules-history"
            text, raw = self._read(path)
            if hashlib.sha256(raw).hexdigest() != data.get("revision"):
                raise WindowError("changed")
            index = data.get("index")
            if index is not None and type(index) is not int:
                raise WindowError("changed")
            new = rules_file.changed(text, others, index, rule, reserved)
            if raw:
                self._keep(kept, raw)
            if b"\r\n" in raw:
                new = new.replace("\n", "\r\n")
            if raw.startswith(b"\xef\xbb\xbf"):
                new = "\ufeff" + new
            try:
                path.parent.mkdir(exist_ok=True)
                temporary = path.with_name(f".{path.name}.{secrets.token_hex(4)}.tmp")
                temporary.write_bytes(new.encode("utf-8"))
                try:
                    replace_atomic(temporary, path)
                finally:
                    temporary.unlink(missing_ok=True)
            except OSError as exc:
                raise WindowError("file", str(exc)) from exc
        return self.project(data)

    @staticmethod
    def _keep(folder: Path, raw: bytes, name: str = "Project-Rules", ending: str = "md") -> None:
        folder.mkdir(parents=True, exist_ok=True)
        stamp = f"{time.strftime('%Y%m%d-%H%M%S')}-{time.time_ns() % 10**9:09d}"
        (folder / f"{name}-{stamp}.{ending}").write_bytes(raw)
        for old in sorted(folder.glob(f"{name}-*.{ending}"))[:-KEPT_COPIES]:
            old.unlink(missing_ok=True)

    def save_rule(self, data: dict[str, Any]) -> dict[str, Any]:
        if isinstance(data.get("form"), dict):
            form = rules_file.clean(data["form"])
            rules_file.check(form)
            if form["action"] and not form["failure"]:
                form["failure"] = form["required"]  # what the assistant is told
            rule = rules_file.to_text(form)
            if rules_file.from_text(rule) != form:
                raise RuleProblem("not-kept")
        elif isinstance(data.get("text"), str) and data["text"].strip():
            rule = data["text"].replace("\r\n", "\n")
            form = rules_file.from_text(rule.strip())
            if form is not None:
                rules_file.check(form)
        else:
            raise RuleProblem("required")
        enforced = any(block.enforced for block in rules_file.blocks(rule))
        return {**self._change_rules(data, rule), "enforced": enforced}

    def delete_rule(self, data: dict[str, Any]) -> dict[str, Any]:
        if data.get("index") is None:
            raise WindowError("changed")
        return self._change_rules(data, None)

    # -- the working method: PM-001 is shown, its digest is the user's to change
    def _method_file(self) -> bytes:
        try:
            return own_digest_path(self.home).read_bytes()
        except FileNotFoundError:
            return b""
        except OSError as exc:
            raise WindowError("file", str(exc)) from exc

    def method(self, data: dict[str, Any]) -> dict[str, Any]:
        primary = _template(Installation.load(self.home), "PM-001-")
        if primary is None:
            raise WindowError("no-digest")
        original, own = approved_digest(primary) or "", own_digest(self.home)
        return {"original": original, "original_he": hebrew(primary, True),
                "full": self._read(primary)[0], "full_he": hebrew(primary, False), "path": str(primary),
                "own": {"text": own["text"], "date": own["date"],
                        "old": bool(original) and own["base"] != _text_id(original)} if own else None,
                "limit": DIGEST_LIMIT, "revision": hashlib.sha256(self._method_file()).hexdigest()}

    def save_method(self, data: dict[str, Any]) -> dict[str, Any]:
        """The user's own version of the digest; an empty "text" is refused, and None brings MAI's back."""
        text = data.get("text")
        if text is not None:
            if not isinstance(text, str) or not text.strip():
                raise WindowError("method-empty")
            text = text.replace("\r\n", "\n").strip()
            if len(text) > DIGEST_LIMIT:
                raise WindowError("method-long", str(len(text) - DIGEST_LIMIT))
        with self._lock:
            now = self.method({})
            if now["revision"] != data.get("revision"):
                raise WindowError("changed")
            if text in (now["original"], now["original_he"]):
                text = None  # nothing of the user's own in it
            raw = self._method_file()
            try:
                if raw:
                    self._keep(self.home / "methodology-history", raw, "digest")
                if text is None:
                    own_digest_path(self.home).unlink(missing_ok=True)
                else:
                    save_own_digest(self.home, text, now["original"])
            except OSError as exc:
                raise WindowError("file", str(exc)) from exc
        return self.method({})

    def choose_folder(self, data: dict[str, Any]) -> dict[str, Any]:
        if not self._choosing.acquire(blocking=False):
            raise WindowError("choosing")
        try:
            picked = desktop.choose_folder()
        finally:
            self._choosing.release()
        if picked is None:
            raise WindowError("no-folder-window")
        return {"path": str(Path(picked)) if picked else ""}

    def add_project(self, data: dict[str, Any]) -> dict[str, Any]:
        platforms = data.get("platforms")
        if not isinstance(platforms, list) or not platforms or any(p not in ADAPTERS for p in platforms):
            raise WindowError("platform")
        given = str(data.get("path") or "").strip().strip('"')
        root = Path(given)
        if not given or not root.is_absolute() or not root.is_dir():
            raise WindowError("folder")
        root = root.resolve()
        home = self.home.resolve()
        if Path.home().resolve().is_relative_to(root) or home.is_relative_to(root) or root.is_relative_to(home):
            raise WindowError("folder-too-wide")  # it would not be one project
        with self._lock:
            installation = Installation.load(self.home)
            try:
                _command(installation, platforms[0])
            except InstallationError as exc:
                raise WindowError("mai-path", str(exc)) from exc
            try:
                project_id, _ = enable_project(installation, platforms, root)
            except (InstallationError, OSError) as exc:
                raise WindowError("app-settings", str(exc)) from exc
        return {"project": project_id}

    def builtin(self, data: dict[str, Any]) -> dict[str, Any]:
        """Remove or restore one built-in rule in this project (O2); the fixed one cannot be removed."""
        rule, on = data.get("rule"), data.get("on")
        if rule not in REMOVABLE_RULES or type(on) is not bool:
            raise WindowError("fixed-rule")
        with self._lock:
            _, project_id, _, _ = self._project(data.get("project"))
            off = set(load_builtin_off(self.home, project_id))
            if on:
                off.discard(rule)
            else:
                off.add(rule)
            try:
                save_builtin_off(self.home, project_id, off)
            except OSError as exc:
                raise WindowError("file", str(exc)) from exc
        return self.project(data)

    def remove_project(self, data: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            root = self._project(data.get("project"))[3]
            failed = []
            for platform in hooked_platforms(root):
                try:  # one damaged settings file must not keep MAI in the other app
                    write_hook_config(platform, root, None)
                except (InstallationError, OSError) as exc:
                    failed.append(str(exc))
            sync_user_hook(Installation.load(self.home))
            if failed:
                raise WindowError("app-settings", "; ".join(failed))
        return {}

    def save_settings(self, data: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            values = load_settings(self.home)
            for name, allowed in (("summary", SUMMARY_MODES), ("ending", ENDINGS), ("language", LANGUAGES)):
                if name in data:
                    if data[name] not in allowed:
                        raise WindowError("setting")
                    values[name] = data[name]
            try:
                save_settings(self.home, values)
            except OSError as exc:
                raise WindowError("settings-file", str(exc)) from exc
        return values


class WindowServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, window: Window) -> None:
        super().__init__(("127.0.0.1", 0), _Handler)
        self.window = window
        self.host = f"127.0.0.1:{self.server_port}"
        self.once: str | None = secrets.token_urlsafe(32)
        self.key = secrets.token_urlsafe(32)
        self.address = f"http://{self.host}/#{self.once}"
        # Read once: an update may replace the files while this runs. The help text comes inside
        # the page as data (window help design): no address of its own, nothing it can send.
        self.page = PAGE.read_text(encoding="utf-8").replace("{{help}}", help_data())
        self.guard = threading.Lock()
        self.open_pages = 0
        self.last_seen = time.monotonic() + FIRST_VISIT_SECONDS - CLOSED_SECONDS
        self.actions: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
            "state": window.state, "project": window.project, "save-rule": window.save_rule,
            "delete-rule": window.delete_rule, "choose-folder": window.choose_folder,
            "add-project": window.add_project, "remove-project": window.remove_project,
            "settings": window.save_settings, "builtin": window.builtin,
            "method": window.method, "save-method": window.save_method,
            "make-plugin": window.make_plugin, "show-plugin": window.show_plugin,
        }

    def enter(self, once: object) -> str | None:
        """Exchange the key in the address, which other programs may see, for the page's own."""
        with self.guard:
            if self.once is None or not isinstance(once, str) or not _same(once, self.once):
                return None
            self.once = None
            return self.key

    def page_opened(self) -> None:
        with self.guard:
            self.open_pages += 1

    def page_closed(self) -> None:
        with self.guard:
            self.open_pages -= 1
            self.last_seen = time.monotonic()

    def run_until_closed(self) -> None:
        """Serve while a page is open; a reload has a few seconds to come back."""
        def watch() -> None:
            while True:
                time.sleep(1)
                with self.guard:
                    if not self.open_pages and time.monotonic() - self.last_seen > CLOSED_SECONDS:
                        break
            self.shutdown()

        threading.Thread(target=watch, daemon=True).start()
        self.serve_forever(poll_interval=0.2)


def _same(given: str, expected: str) -> bool:
    return hmac.compare_digest(given.encode("utf-8"), expected.encode("utf-8"))


class _Handler(BaseHTTPRequestHandler):
    server: WindowServer
    timeout = 30

    def log_message(self, *args: object) -> None:
        pass

    def _send(self, status: int, body: bytes, kind: str, **extra: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self._common_headers()
        for name, value in extra.items():
            self.send_header(name.replace("_", "-"), value)
        self.end_headers()
        self.wfile.write(body)

    def _common_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")

    def _json(self, value: dict[str, Any], status: int = 200) -> None:
        self._send(status, json.dumps(value, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _our_host(self) -> bool:
        return self.headers.get("Host") == self.server.host

    def do_GET(self) -> None:
        if not self._our_host() or self.path != "/":
            self._json({"error": "not-found"}, 404)
            return
        nonce = secrets.token_urlsafe(16)
        self._send(200, self.server.page.replace("{{nonce}}", nonce).encode("utf-8"), "text/html; charset=utf-8",
                   Content_Security_Policy=f"default-src 'none'; script-src 'nonce-{nonce}'; "
                   f"style-src 'nonce-{nonce}'; connect-src 'self'; img-src data:; base-uri 'none'; "
                   "form-action 'none'; frame-ancestors 'none'",
                   X_Frame_Options="DENY")

    def do_POST(self) -> None:
        name = self.path.removeprefix("/api/")
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        body = self.rfile.read(length) if 0 <= length <= MAX_REQUEST else None
        if (body is None or not self._our_host() or self.headers.get("Origin") != f"http://{self.server.host}"
                or self.headers.get_content_type() != "application/json"):
            self._json({"error": "refused"}, 403)
            return
        try:
            data = json.loads(body or b"{}")
        except ValueError:
            data = None
        if not isinstance(data, dict):
            self._json({"error": "refused"}, 400)
            return
        if name == "enter":
            key = self.server.enter(data.get("once"))
            self._json({"key": key} if key else {"error": "refused"}, 200 if key else 403)
            return
        if not _same(self.headers.get("X-MAI-Key") or "", self.server.key):
            self._json({"error": "refused"}, 403)
            return
        if name == "open":
            self._stay_open()
            return
        action = self.server.actions.get(name)
        if action is None:
            self._json({"error": "not-found"}, 404)
            return
        try:
            self._json(action(data))
        except (WindowError, RuleProblem) as exc:
            self._json({"error": exc.code, "detail": exc.detail}, 400)
        except InstallationError as exc:
            self._json({"error": "not-installed", "detail": str(exc)}, 400)
        except ConnectionError:
            pass  # the window was closed
        except Exception as exc:
            _log_error(f"window {name}: {exc!r}")
            self._json({"error": "unexpected", "detail": str(exc)}, 500)

    def _stay_open(self) -> None:
        """A response that lasts as long as the page: this is how MAI knows the window closed."""
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self._common_headers()
        self.end_headers()
        self.server.page_opened()
        try:
            while True:
                self.wfile.write(b".")
                self.wfile.flush()
                time.sleep(BEAT_SECONDS)
        except OSError:
            pass
        finally:
            self.server.page_closed()
            self.close_connection = True


def run(*, show: bool = True) -> int:
    try:
        server = WindowServer(Window())
    except (InstallationError, OSError) as exc:
        _log_error(f"window: {exc!r}")
        message = f"MAI could not open: {exc}. Run Install-MAI.cmd again."
        if show:
            desktop.tell(message)
        else:
            print(message)
        return 2
    try:
        if show:
            desktop.open_window(server.address)
        else:
            print(server.address, flush=True)
        server.run_until_closed()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0
