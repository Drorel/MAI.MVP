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
import platform
import subprocess
import sys
from pathlib import Path

PRODUCT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PRODUCT))

from mai import __version__, cli, rules_page  # noqa: E402
from mai.adapters import ADAPTERS  # noqa: E402
from mai.assembly import rule_files  # noqa: E402
from mai.cli import configured_projects, hooked_platforms, unknown_projects  # noqa: E402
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


def choose_project(question: str) -> tuple[Path | None, int]:
    """One of the projects where MAI is active, and the exit code when none was chosen."""
    projects = configured_projects(mai_home())
    if not projects:
        if not unknown_projects(mai_home()):
            print("MAI is not active in any project on this computer.")
        return None, 0
    print("MAI is active in these project folders:")
    for index, (root, platforms) in enumerate(projects, 1):
        print(f"  {index}. {root}  ({', '.join(platforms)})")
    answer = _ask(f"{question}, 1-{len(projects)} (Enter: none): ")
    if answer not in {str(i) for i in range(1, len(projects) + 1)}:
        return None, 0 if not answer else 2
    return projects[int(answer) - 1][0], 0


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
                                        load_builtin_off(installation.home, found[0])))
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


def uninstall(project: Path | None) -> int:
    if project is None:
        project, code = choose_project("Remove MAI from which one")
        if project is None:
            if not _finish_removal():
                print("Nothing was removed.")
            return code
    platforms = hooked_platforms(project)
    if not platforms:
        print(f"MAI is not active in {project}.")
        _finish_removal()
        return 0
    # One damaged settings file must not keep MAI in the other app.
    failed = [name for name in platforms
              if cli.main(["uninstall", "--platform", name, "--project", str(project)])]
    if failed:
        print(f"MAI is still in this project for: {', '.join(failed)}.")
        return 2
    _finish_removal()
    return 0


KEEP = ("That folder also holds your saved conversation summaries. Keep it if a project on a drive that is\n"
        "not connected now still uses MAI.")


def _finish_removal() -> bool:
    """When no project uses MAI: remove its icons and say how to delete the rest."""
    if configured_projects(mai_home()):
        return False
    unknown = unknown_projects(mai_home())
    if unknown:
        print("\nMAI may still be active in another project: its record is damaged or in use.")
        for folder in unknown:
            print(f"  {folder}")
        print("If there is such a project, open a new conversation in it, so that MAI makes the record again, and")
        print(f"run this again. If there is none, you can remove MAI completely: delete MAI's icons and the folder\n{mai_home()}")
        print(KEEP)
        return True
    desktop.remove_icons()
    if not mai_home().exists():  # already deleted by the user
        return False
    print(f"\nNo project found on this computer uses MAI now. MAI's icons are removed. Its own files are in:\n{mai_home()}")
    print("You can delete that folder to remove MAI completely.")
    print(KEEP)
    return True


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
    project = Path(args.project).resolve() if args.project else None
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
