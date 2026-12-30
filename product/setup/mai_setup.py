"""Guided install and removal of MAI.

Started by Install-MAI.cmd and Uninstall-MAI.cmd. Installing puts MAI and its icon on
the computer and opens the MAI window, where the user adds projects and rules. With
--project everything is done here, without a window.

    mai_setup.py install   [--no-window]
    mai_setup.py install   --project DIR [--platform claude-code|codex|antigravity|both]
    mai_setup.py uninstall [--project DIR]
"""
from __future__ import annotations

import argparse
import contextlib
import io
import os
import platform
import re
import subprocess
import sys
from pathlib import Path

PRODUCT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PRODUCT))

from mai import __version__, cli, rules_page  # noqa: E402
from mai.adapters import ADAPTERS  # noqa: E402
from mai.assembly import rule_files  # noqa: E402
from mai.cli import (configured_projects, disconnected_projects, hooked_platforms,  # noqa: E402
                     project_platforms, unknown_projects, unreadable_projects)
from mai.core.rules import load_rules  # noqa: E402
from mai.installation import (Installation, InstallationError, find_project, install_python,  # noqa: E402
                              mai_home)
from mai.settings import load_builtin_off, load_settings  # noqa: E402
from mai.window import desktop  # noqa: E402

MINIMUM = (3, 10)
BUNDLED = PRODUCT.parent / "python"  # the Python in the package (v0.3.3, D-OWN-49)
PYTHON_HELP = ("Install Python from https://www.python.org/downloads/ (not from the Microsoft Store), "
               "then run this again.")


def python_problem(version: tuple[int, ...], base_prefix: str) -> str | None:
    """Why this Python cannot run MAI, or None."""
    if tuple(version[:2]) < MINIMUM:
        return f"MAI needs Python {MINIMUM[0]}.{MINIMUM[1]} or newer. {PYTHON_HELP}"
    if "pythonsoftwarefoundation.python" in base_prefix.lower():
        # Windows hides a Store app's files under AppData from other programs, so the
        # assistant could not open the methodology that MAI installs there.
        return f"This Python comes from the Microsoft Store and cannot be used for MAI. {PYTHON_HELP}"
    return None


def runs_on_bundled_python() -> bool:
    """Whether this runs on the Python that came in the package, which may be deleted later."""
    try:
        return (BUNDLED / "python.exe").is_file() and Path(sys.executable).resolve().parent == BUNDLED.resolve()
    except OSError:
        return False


def install_from_bundled_python(argv: list[str]) -> int:
    """Copy the package's Python into MAI's folder and install again on that copy.

    Everything MAI writes (hooks, the icon, the window) then names the copy, not the package.
    """
    try:
        python = install_python(BUNDLED, platform.python_version())
        return subprocess.run([str(python), "-I", str(Path(__file__).resolve()), *argv]).returncode
    except (InstallationError, OSError) as exc:
        print(f"MAI was not installed: {exc}")
        return 2


def _ask(question: str) -> str:
    try:
        return input(question).strip()
    except EOFError:
        return ""


def chosen_numbers(answer: str, count: int) -> list[int] | None:
    """The projects an answer names: "2", "1,3", "1 3", "2-4" or "all". None when it is not clear."""
    if answer.lower() == "all":
        return list(range(1, count + 1))
    numbers: set[int] = set()
    for part in re.split(r"\s*,\s*|\s+", answer):
        found = re.fullmatch(r"([0-9]{1,6})(?:-([0-9]{1,6}))?", part)
        if not found:
            return None
        first, last = int(found[1]), int(found[2] or found[1])
        if not 1 <= first <= last <= count:
            return None
        numbers.update(range(first, last + 1))
    return sorted(numbers)


def choose_projects() -> tuple[list[Path], int]:
    """The projects to remove MAI from, confirmed by the user, and the exit code when there are none."""
    projects = projects_with_mai()
    if not projects:
        if not unknown_projects(mai_home()):
            print("MAI is not active in any project found on this computer.")
        return [], 0
    unsure = any(UNREADABLE in name for _, platforms in projects for name in platforms)
    print(f"MAI is active{', or may be,' if unsure else ''} in these project folders:")
    for index, (root, platforms) in enumerate(projects, 1):
        print(f"  {index}. {root}  ({', '.join(platforms)})")
    print("\nRemove MAI from which ones? Write one number, several (1,3 or 2-4), or all.")
    answer = _ask("Your choice (Enter: none): ")
    if not answer:
        return [], 0
    numbers = chosen_numbers(answer, len(projects))
    if numbers is None:
        print(f'"{answer}" is not a choice from this list.')
        return [], 2
    chosen = [projects[n - 1] for n in numbers]
    print(f"\nMAI will be removed from {len(chosen)} of {len(projects)}:")
    for root, platforms in chosen:
        print(f"  {root}  ({', '.join(platforms)})")
    print("Your own files, your rules (the .mai folder) and saved conversation summaries stay.")
    if _ask("Write yes to remove (Enter: cancel): ").lower() not in {"yes", "y"}:
        return [], 0
    print()
    return [root for root, _ in chosen], 0


def show_rules(project: Path) -> None:
    """What MAI enforces in this project, in short."""
    try:
        installation = Installation.load()
        found = find_project(installation, str(project))
        if found is None:
            return
        info = found[1]
        rules = load_rules(rule_files(installation, Path(info["project_root"])))
        print("\n" + rules_page.as_text(rules, load_settings(installation.home)["summary"],
                                        list(info.get("protected_paths") or []),
                                        load_builtin_off(installation.home, found[0]),
                                        load_settings(installation.home)["ending"]))
    except (InstallationError, OSError, ValueError) as exc:  # the installation itself is fine
        print(f"The list of rules could not be shown: {exc}")


def install_mai(window: bool) -> int:
    """MAI itself and its icon; projects are added in the MAI window."""
    try:
        installation = cli.install_app()
    except (InstallationError, OSError, ValueError) as exc:
        print(f"MAI was not installed: {exc}")
        return 2
    print(f"MAI {__version__} is installed.")
    if desktop.add_icons(installation):
        print("To open MAI later, use the MAI icon on your desktop or in the Start menu.")
    if window:
        print("\nThe MAI window is opening. Add your project there.")
        desktop.start(installation)
    return 0


def install(project: Path, platform: str | None) -> int:
    print(f"Project folder: {project}")
    if not project.is_dir():
        print("This folder does not exist. Nothing was installed.")
        return 2
    if platform is None:
        answer = _ask("Which app do you use?  1 = Claude (Enter)   2 = Codex   3 = Claude and Codex   "
                      "4 = Gemini (Antigravity) : ")
        platform = {"": "claude-code", "1": "claude-code", "2": "codex", "3": "both",
                    "4": "antigravity"}.get(answer)
        if platform is None:
            print("Please answer 1, 2, 3 or 4. Nothing was installed.")
            return 2
    print()
    details = io.StringIO()
    with contextlib.redirect_stdout(details):  # shown only when something is wrong
        code = 0
        for name in ["claude-code", "codex"] if platform == "both" else [platform]:  # both = Claude and Codex
            code = code or cli.main(["install", "--platform", name, "--project", str(project)])
        code = code or cli.main(["status", "--project", str(project)])
    if code or "Methodology: verified" not in details.getvalue():
        print(details.getvalue())
        print("MAI is not ready. Follow the message above, then run this file again.")
        return code or 2
    print(f"MAI {__version__} is installed and its methodology is verified.")
    show_rules(project)
    print("\nDone. Open a NEW conversation in exactly this folder, not in a folder inside it. If the app asks")
    print("whether you trust the folder, say yes: MAI does not work there until you do. The first reply takes")
    print("a little longer, because the assistant reads the methodology first.")
    if platform == "antigravity":
        print("In Gemini (Antigravity), the assistant says in its first reply that MAI is active. If it does not,")
        print("MAI is not running there: Antigravity goes on without MAI and shows no message about it.")
    elif platform != "claude-code":
        print("In Codex, write /hooks in that conversation and approve MAI's hooks: MAI does not work there")
        print("until you do.")
    print("To add your own rules, open MAI from its icon.")
    return 0


def project_folder(value: str) -> Path | None:
    """The folder that --project names, or None when the value holds no name."""
    if os.name == "nt" and value.endswith('"'):
        value = value[:-1] + "\\"  # in a .cmd file, "C:\\My Project\\" arrives with the closing quote in it
    path = Path(value)
    if not value.strip(' "\\/') or (path.drive and not path.root):
        return None  # "C:" means the current folder of that drive, which the user did not name
    return path.resolve()


def uninstall(project: Path | None) -> int:
    """Remove MAI from the project given, or from the ones the user chooses, one after the other."""
    if project is not None:
        if not project.is_dir():
            print(f"Project folder not found: {project}\nNothing was removed.")
            return 2
        projects = [project]
    else:
        projects, code = choose_projects()
        if not projects and projects_with_mai():
            print("Nothing was removed.")
            return code
    done = all([remove_from(root) for root in projects])
    cli.sync_user_hook()  # also when no project is left: an earlier run may have failed to do it
    if not projects_with_mai() and not unknown_projects(mai_home()):
        for path in cli.user_hooks_left():
            done = False
            print(f"\nMAI's notice for folders inside a project may still be in your own settings file:\n  {path}")
            print("MAI could not change that file. Correct it, or close the program that uses it, and run this again\n"
                  "before you delete anything of MAI.")
    finish_removal(done)
    return 0 if done else 2


def remove_from(project: Path) -> bool:
    """Remove MAI from one project and say how it went. Nothing here may stop the next project."""
    platforms = hooked_platforms(project) + project_platforms(project, "unreadable")
    if not platforms:
        print(f"MAI is not active in {project}.")
        return True
    failed: dict[str, str] = {}
    for name in platforms:  # one damaged settings file must not keep MAI in the other app
        try:
            cli.write_hook_config(name, project, None)
        except Exception as exc:  # also a settings file of an unknown shape
            failed[name] = str(exc) or type(exc).__name__
    for name in hooked_platforms(project) + project_platforms(project, "unreadable"):
        failed.setdefault(name, "MAI is still in its settings file, or the file cannot be read")
    removed = [name for name in platforms if name not in failed]
    if removed:
        print(f"Removed: {project}  ({', '.join(removed)})", flush=True)
    if failed:
        print(f"NOT removed: {project}  ({', '.join(failed)})", flush=True)
        for name, reason in failed.items():
            print(f"  {name}: {reason}", file=sys.stderr, flush=True)
    return not failed


UNREADABLE = ": settings cannot be read"


def projects_with_mai() -> list[tuple[Path, list[str]]]:
    """Projects where MAI is active, and those whose settings cannot be read, so nobody can tell."""
    found = dict(configured_projects(mai_home()))
    for root, platforms in unreadable_projects(mai_home()):
        found[root] = found.get(root, []) + [name + UNREADABLE for name in platforms]
    return sorted(found.items())


KEEP = ("That folder also holds your saved conversation summaries. Keep it if a project on a drive that is\n"
        "not connected now still uses MAI.")


def finish_removal(done: bool) -> None:
    """Say where MAI is still active or may be. When it is nowhere and all went well: remove its icons
    and say how to delete the rest."""
    active, unreadable = configured_projects(mai_home()), unreadable_projects(mai_home())
    unknown = unknown_projects(mai_home())
    if active:
        print(f"\nMAI is still active in {len(active)} project{'s' if len(active) > 1 else ''}:")
        for root, platforms in active:
            print(f"  {root}  ({', '.join(platforms)})")
    if unreadable:
        print("\nMAI could not read these settings, so it may still be active there. Close the program that uses\n"
              "the file, or correct its permissions, and run this again:")
        for root, platforms in unreadable:
            print(f"  {root}  ({', '.join(platforms)})")
    if unknown:
        print("\nMAI may still be active in another project: its record is damaged or in use.")
        for folder in unknown:
            print(f"  {folder}")
        print("If there is such a project, open a new conversation in it, so that MAI makes the record again, and")
        print("run this again.", end="\n" if active or unreadable or not done else " ")
        if done and not active and not unreadable:
            print("If there is none, you can remove MAI completely: delete MAI's icons and the folder\n"
                  f"{mai_home()}")
            print(KEEP)
    away = disconnected_projects(mai_home())
    if away:
        print("\nThese projects are on a drive that is not connected now, so MAI may still be active there:")
        for root in away:
            print(f"  {root}")
    if active or unreadable or unknown or not done:
        return
    desktop.remove_icons()
    if not mai_home().exists():  # already deleted by the user
        return
    print(f"\nNo project found on this computer uses MAI now. MAI's icons are removed. Its own files are in:\n{mai_home()}")
    print("You can delete that folder to remove MAI completely.")
    print(KEEP)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mai_setup")
    parser.add_argument("action", choices=["install", "uninstall"])
    parser.add_argument("--project")
    parser.add_argument("--platform", choices=[*sorted(ADAPTERS), "both"])
    parser.add_argument("--no-window", action="store_true", help="install without opening the MAI window")
    args = parser.parse_args(argv)
    cli._utf8_text_output()
    if args.action == "install" and runs_on_bundled_python():
        return install_from_bundled_python(sys.argv[1:] if argv is None else list(argv))
    print(f"MAI {__version__} setup\n")
    problem = python_problem(sys.version_info, sys.base_prefix)
    if problem and args.action == "install":
        print(problem)
        return 2
    project = project_folder(args.project) if args.project else None
    if args.project and project is None:
        print(f"This is not the name of a folder: {args.project}")
        return 2
    if args.action == "uninstall":
        return uninstall(project)
    if project is None:
        return install_mai(window=not args.no_window)
    code = install(project, args.platform)
    if code == 0:
        desktop.add_icons(Installation.load())
    return code


if __name__ == "__main__":
    raise SystemExit(main())
