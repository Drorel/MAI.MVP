"""MAI installation: home directory, methodology store, project registration.

Layout (``MAI_HOME``, default ``%LOCALAPPDATA%\\MAI``)::

    installation.json              installation identity and digest key
    app/mai/...                    installed runtime package
    app/mai_cli.py                 entry point used by native hooks
    python/<version>-<digest>/     the Python that came in the package (v0.3.3), when there was one
    store/methodology/...          installed canonical methodology copy
    store/manifests/<id>.json      methodology manifest (artifact digests)
    projects/<project_id>/         per-project binding, state and evidence

Nothing MAI needs is kept inside the user's project tree, so project files
(SOURCES) never have to carry methodology documents.
"""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import shutil
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import __version__
from .core.atomic_fs import replace_atomic
from .core.canonical import canonical_json, canonical_path, file_digest, sha256_bytes

# Methodology artifacts registered from the active baseline (Methodology/README).
# role "context" artifacts are delivered inline; the rest are referenced by path.
# Two files of the baseline are left out (R16, v0.5.1): the operating profile and MAI-LOC-001 describe
# only the project that develops MAI, and an assistant in another project must not follow them.
METHODOLOGY_ARTIFACTS: tuple[tuple[str, str], ...] = (
    ("baseline", "MAI-METHODOLOGY-BASELINE_v0.8-Approved.md"),
    ("pm-000", "PM/PM-000/PM-000-Operational-Methodological-Requirement-Standard_v0.1.md"),
    ("pm-001", "PM/PM-001/PM-001-Human-LLM-Project-Development-Methodology_v19-Approved.md"),
    ("wd-009", "Protocols/WD-009-Conversation-Transcript-Format_v4.md"),
    ("ex-001", "Protocols/EX-001-Conversation-Assessment-and-Execution-Latency-Protocol_v0.4.md"),
    ("ownership-procedure", "Procedures & Profiles/MAI-Methodology-Ownership-and-Versioning-Procedure_v0.2-Approved.md"),
    ("type1-template", "Templates/Type-1-Post-Closure-Assessment-Template_v0.3.md"),
    ("type2-template", "Templates/Type-2-Independent-Conversation-Assessment-Template_v0.3.md"),
)
BASELINE_ID = "MAI-METHODOLOGY-BL-2026-12-14-R8"
PROFILE_ID = "none"  # MAI installs no operating profile: a user's project has its own, or none
STORE_RESOLVER = "mai-home-store"


class InstallationError(RuntimeError):
    pass


def mai_home() -> Path:
    value = os.environ.get("MAI_HOME")
    if value:
        return Path(value)
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    return Path(base) / "MAI"


def _write_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")
        replace_atomic(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def project_id_for(project_root: str | os.PathLike[str]) -> str:
    return "p-" + sha256_bytes(canonical_path(project_root, strict=True).encode("utf-8"))[:16]


@dataclass(frozen=True)
class Installation:
    home: Path
    installation_id: str
    version: str
    digest_key: bytes
    manifest_id: str
    manifest_digest_sha256: str

    @property
    def store_root(self) -> Path:
        return self.home / "store"

    @property
    def entry(self) -> Path:
        return self.home / "app" / "mai_cli.py"

    def project_dir(self, project_id: str) -> Path:
        return self.home / "projects" / project_id

    @classmethod
    def load(cls, home: Path | None = None) -> "Installation":
        home = home or mai_home()
        path = home / "installation.json"
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
            return cls(
                home=home,
                installation_id=value["installation_id"],
                version=value["version"],
                digest_key=bytes.fromhex(value["digest_key_hex"]),
                manifest_id=value["manifest_id"],
                manifest_digest_sha256=value["manifest_digest_sha256"],
            )
        except FileNotFoundError as exc:
            raise InstallationError("MAI is not installed") from exc
        except (OSError, KeyError, TypeError, ValueError) as exc:
            raise InstallationError("installation record is invalid") from exc


def _stored_name(relative: str) -> str:
    """The installed copy has no "&" in a folder name. It separates commands in a shell, so MAI refuses it
    in a command that names MAI's files, and the assistant could not read what MAI tells it to (v0.5.0)."""
    return relative.replace(" & ", " and ")


def _install_methodology(source: Path, store: Path) -> tuple[str, str]:
    """Copy registered artifacts into the store and write a digest manifest."""
    target = store / "methodology"
    if target.exists():
        shutil.rmtree(target)
    artifacts = []
    for role, relative in METHODOLOGY_ARTIFACTS:
        origin = source / relative
        if not origin.is_file():
            raise InstallationError(f"methodology artifact missing: {relative}")
        stored = _stored_name(relative)
        destination = target / stored
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(origin, destination)
        artifacts.append({
            "role": role,
            "path": f"methodology/{stored}",
            "digest_sha256": file_digest(destination),
        })
    manifest_id = f"{BASELINE_ID}-{sha256_bytes(canonical_json(artifacts))[:12]}"
    manifest = {
        "schema_version": 1,
        "manifest_id": manifest_id,
        "baseline_id": BASELINE_ID,
        "profile_id": PROFILE_ID,
        "protocol_ids": [role for role, _ in METHODOLOGY_ARTIFACTS],
        "artifacts": artifacts,
    }
    manifest_path = store / "manifests" / f"{manifest_id}.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    raw = canonical_json(manifest)
    manifest_path.write_bytes(raw)
    return manifest_id, sha256_bytes(raw)


def install_python(source: Path, version: str, home: Path | None = None) -> Path:
    """Copy the Python that came in the package into MAI's own folder; its python.exe there.

    The extracted package may be deleted later, so hooks, the window and the icon use this copy
    (D-OWN-49). The folder is named after the files, so an update never replaces files that a
    running hook or MAI window is using: a folder that is already right is used as it is.
    Nothing else on the computer changes (no PATH, no registry).
    """
    home = home or mai_home()
    files = sorted(p for p in source.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    if not (source / "python.exe").is_file():
        raise InstallationError(f"python.exe is missing in {source}; extract the whole zip file again")
    digest = hashlib.sha256()
    for path in files:
        digest.update(path.relative_to(source).as_posix().encode("utf-8") + b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    folder = home / "python"
    target = folder / f"{version}-{digest.hexdigest()[:16]}"

    def same(path: Path) -> bool:
        copy = target / path.relative_to(source)
        try:
            return copy.stat().st_size == path.stat().st_size and copy.read_bytes() == path.read_bytes()
        except OSError:
            return False

    if not all(same(path) for path in files):
        folder.mkdir(parents=True, exist_ok=True)
        if target.exists():  # damaged; Windows refuses this while the folder is in use
            try:
                os.replace(target, folder / f".old-{uuid.uuid4().hex}")
            except OSError as exc:
                raise InstallationError(f"{target} is damaged or cannot be read now, and is in use. Close the MAI "
                                        "window and the conversations in Claude and Codex, then run this again") from exc
        staging = folder / f".new-{uuid.uuid4().hex}"
        shutil.copytree(source, staging, ignore=shutil.ignore_patterns("__pycache__"))
        if os.name == "nt":
            # The mark of a downloaded zip would make Windows warn each time the MAI icon starts pythonw.exe.
            for path in staging.rglob("*"):
                try:
                    os.remove(f"{path}:Zone.Identifier")
                except OSError:
                    pass
        os.replace(staging, target)
    for left in folder.glob(".*"):  # from an earlier attempt; anything in use stays
        shutil.rmtree(left, ignore_errors=True)
    return target / "python.exe"


def install_runtime(*, package_dir: Path, methodology_dir: Path, home: Path | None = None) -> Installation:
    """Install or upgrade the runtime and methodology store (idempotent)."""
    home = home or mai_home()
    home.mkdir(parents=True, exist_ok=True)
    record_path = home / "installation.json"
    previous: dict[str, Any] = {}
    if record_path.exists():
        try:
            previous = json.loads(record_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            previous = {}
    app = home / "app"
    staging = home / f".app-{uuid.uuid4().hex}"
    shutil.copytree(package_dir, staging / "mai",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    shutil.copyfile(package_dir.parent / "mai_cli.py", staging / "mai_cli.py")
    if app.exists():
        shutil.rmtree(app)
    replace_atomic(staging, app)
    manifest_id, manifest_digest = _install_methodology(methodology_dir, home / "store")
    record = {
        "schema_version": 1,
        "installation_id": previous.get("installation_id") or f"mai-{uuid.uuid4().hex[:12]}",
        "version": __version__,
        "digest_key_hex": previous.get("digest_key_hex") or secrets.token_hex(32),
        "manifest_id": manifest_id,
        "manifest_digest_sha256": manifest_digest,
        "installed_at": previous.get("installed_at") or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    _write_json(record_path, record)
    return Installation.load(home)


def _record(directory: Path) -> Any:
    """What ``project.json`` holds; None when it is missing or is not JSON.

    ``OSError`` means that it cannot be read now (another program holds it), also after a short wait.
    """
    for attempt in range(3):
        try:
            return json.loads((directory / "project.json").read_text(encoding="utf-8-sig"))
        except (FileNotFoundError, NotADirectoryError, ValueError, RecursionError):
            return None
        except OSError:
            if attempt == 2:
                raise
            time.sleep(0.05 * (attempt + 1))


def _root(value: Any, project_id: str) -> str | None:
    """The project's path in a record; the record's folder is named after it, so a wrong one shows."""
    root = value.get("project_root") if isinstance(value, dict) else None
    if not isinstance(root, str) or not root:
        return None
    return root if "p-" + sha256_bytes(root.encode("utf-8", "replace"))[:16] == project_id else None


def _protected(value: Any) -> tuple[list[str], bool]:
    """The readable part of the list of protected files, and whether all of it was readable."""
    found = value.get("protected_paths") if isinstance(value, dict) else None
    if not isinstance(found, list):
        return [], False
    good = [p for p in found if isinstance(p, str)]
    return good, len(good) == len(found)


def read_project(directory: Path) -> dict[str, Any] | None:
    """The record of one project; None when it is missing or damaged, ``OSError`` when it is held now."""
    value = _record(directory)
    if _root(value, directory.name) is None or not _protected(value)[1] \
            or value.get("project_id") != directory.name:
        return None
    return value


def project_root_of(directory: Path) -> Path | None:
    """The project's folder, also from a damaged record as long as that part of it is readable."""
    root = _root(_record(directory), directory.name)
    return Path(root) if root else None


def _keep_damaged(path: Path) -> None:
    """Copy a damaged record aside, once for each content: it may name files the user protected."""
    raw = path.read_bytes()
    copy = path.with_name(f"project.damaged-{sha256_bytes(raw)[:8]}.json")
    if not copy.exists():
        copy.write_bytes(raw)


def register_project(installation: Installation, project_root: Path, *,
                     protected_paths: list[str] | None = None) -> str:
    """Bind a project to the installed methodology (Project Methodology Binding)."""
    project_id = project_id_for(project_root)
    directory = installation.project_dir(project_id)
    project_path = directory / "project.json"
    existing = read_project(directory)
    if existing is None:
        good, whole = _protected(_record(directory))
        existing = {"protected_paths": good,
                    "protected_lost": not whole and (project_path.exists() or (directory / "binding.json").exists())}
        if project_path.exists():
            _keep_damaged(project_path)
    binding_path = directory / "binding.json"
    state_version = 1
    if binding_path.exists():
        try:
            state_version = int(json.loads(binding_path.read_text(encoding="utf-8"))["state_version"]) + 1
        except (OSError, KeyError, TypeError, ValueError, RecursionError):
            state_version = 1
    _write_json(binding_path, {
        "schema_version": 1,
        "project_id": project_id,
        "installation_id": installation.installation_id,
        "installation_version": installation.version,
        "baseline_id": BASELINE_ID,
        "profile_id": PROFILE_ID,
        "protocol_ids": [role for role, _ in METHODOLOGY_ARTIFACTS],
        "store_resolver": STORE_RESOLVER,
        "manifest_id": installation.manifest_id,
        "manifest_digest_sha256": installation.manifest_digest_sha256,
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "state_version": state_version,
    })
    # Last, so that a repair that stops halfway is tried again.
    _write_json(project_path, {
        "schema_version": 1,
        "project_id": project_id,
        "project_root": canonical_path(project_root, strict=True),
        "protected_paths": sorted(set(existing.get("protected_paths", [])) | set(protected_paths or [])),
        "registered_at": existing.get("registered_at") or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        # Until the user is told in a conversation, or gives the list again.
        **({"protected_lost": True} if existing.get("protected_lost") and not protected_paths else {}),
    })
    return project_id


def protected_loss_told(installation: Installation, project_id: str) -> None:
    """The user was told that the list of protected files was lost; do not tell it again."""
    directory = installation.project_dir(project_id)
    try:
        record = read_project(directory)
        if record and record.pop("protected_lost", None):
            _write_json(directory / "project.json", record)
    except OSError:
        pass  # it is told again


def find_project(installation: Installation, cwd: str) -> tuple[str, dict[str, Any]] | None:
    """The registered project containing ``cwd``, bound to the methodology that is installed now.

    An update binds the projects again, but not one whose folder was away then, for example on a
    disconnected drive. Its next conversation does (v0.5.0).
    """
    found = _find_project(installation, cwd)
    if found is None or found[1].get("held"):
        return found
    try:
        path = installation.project_dir(found[0]) / "binding.json"
        bound = json.loads(path.read_text(encoding="utf-8"))["manifest_id"]
        if bound != installation.manifest_id:
            current = Installation.load(installation.home)  # an open window may hold the one before the update
            if bound != current.manifest_id:
                register_project(current, Path(found[1]["project_root"]))
    except (OSError, KeyError, TypeError, ValueError, RecursionError, InstallationError):
        pass  # the binding check reports a binding that cannot be used
    return found


def _find_project(installation: Installation, cwd: str) -> tuple[str, dict[str, Any]] | None:
    """Return the registered project containing ``cwd`` (deepest match).

    One project's damaged record must not stop MAI in the others, and must not switch MAI
    off in its own project without a word: the folder's name is made from the project's
    path, so the record is made again from there. ``protected_lost`` in the result means that
    the list of files the user protected was damaged, and ``held`` that it cannot be read now.
    """
    projects = installation.home / "projects"
    if not projects.is_dir():
        return None
    try:
        here = canonical_path(cwd, strict=True)
    except (OSError, ValueError):
        return None
    best: tuple[str, dict[str, Any]] | None = None
    damaged: set[str] = set()
    unreadable: set[str] = set()
    for entry in projects.iterdir():
        try:
            value = read_project(entry)
        except OSError:
            unreadable.add(entry.name)
            continue
        if value is None:
            damaged.add(entry.name)
            continue
        root = value["project_root"]
        if here == root or here.startswith(root.rstrip("\\/") + os.sep):
            if best is None or len(root) > len(best[1]["project_root"]):
                best = (value["project_id"], value)
    if not damaged and not unreadable:
        return best
    for folder in (Path(here), *Path(here).parents):
        if best is not None and len(str(folder)) <= len(best[1]["project_root"]):
            break
        try:
            project_id = project_id_for(folder)
        except (OSError, ValueError):
            continue
        if project_id not in damaged | unreadable:
            continue
        value = {"project_id": project_id, "project_root": str(folder), "protected_paths": []}
        if project_id in unreadable:
            return project_id, {**value, "held": True}
        try:
            value["protected_paths"], whole = _protected(_record(projects / project_id))
            value["protected_lost"] = not whole
            register_project(installation, folder)
            return project_id, read_project(projects / project_id) or value
        except (OSError, ValueError):
            return project_id, value  # it is tried again at the next event
    return best
