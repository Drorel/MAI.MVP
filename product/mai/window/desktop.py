"""The Windows side of the MAI window: the window itself, the folder window and the icons."""
from __future__ import annotations

import ctypes
import os
import re
import subprocess
import threading
import time
import uuid
import webbrowser
from pathlib import Path
from typing import Callable

from ..cli import HOOK_MARKER, _python
from ..installation import Installation

SHORTCUT = "MAI.lnk"
NO_CONSOLE = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# Windows' own folder window through its COM interface (IFileOpenDialog): the Python that MAI
# brings has no tkinter (v0.3.3). Cancel prints nothing and ends with 0; a failure ends with 1.
_CHOOSE_FOLDER = r"""
import ctypes, sys, uuid
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    pass
def guid(text):
    return (ctypes.c_byte * 16).from_buffer_copy(uuid.UUID(text).bytes_le)
def method(item, index, result, *kinds):
    table = ctypes.cast(item, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    return lambda *values: ctypes.WINFUNCTYPE(result, ctypes.c_void_p, *kinds)(table[index])(item, *values)
ole, user = ctypes.OleDLL("ole32"), ctypes.windll.user32
ole.CoInitializeEx(None, 2)
user.CreateWindowExW.restype = ctypes.c_void_p
user.CreateWindowExW.argtypes = [ctypes.c_ulong, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_ulong] \
    + [ctypes.c_int] * 4 + [ctypes.c_void_p] * 4
owner = user.CreateWindowExW(0x88, "STATIC", "MAI", 0x80000000, 0, 0, 0, 0, None, None, None, None)
dialog, item, text = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()
ole.CoCreateInstance(guid("DC1C5A9C-E88A-4DDE-A5A1-60F82A20AEF7"), None, 1,
                     guid("D57C7288-D4AD-4768-BE02-9D969532D960"), ctypes.byref(dialog))
options = ctypes.c_uint()
method(dialog, 10, ctypes.HRESULT, ctypes.c_void_p)(ctypes.byref(options))
method(dialog, 9, ctypes.HRESULT, ctypes.c_uint)(options.value | 0x20 | 0x40 | 0x800)
method(dialog, 17, ctypes.HRESULT, ctypes.c_wchar_p)("MAI")
shown = method(dialog, 3, ctypes.c_long, ctypes.c_void_p)(owner)
if shown == -2147023673:  # the user cancelled
    sys.exit(0)
if shown != 0:
    sys.exit(1)
method(dialog, 20, ctypes.HRESULT, ctypes.c_void_p)(ctypes.byref(item))
method(item, 5, ctypes.HRESULT, ctypes.c_uint, ctypes.c_void_p)(0x80058000, ctypes.byref(text))
picked = ctypes.wstring_at(text.value)
ctypes.windll.ole32.CoTaskMemFree(text)
sys.stdout.buffer.write(picked.encode("utf-8"))
"""


def windowless_python() -> Path:
    """pythonw.exe next to the Python MAI uses: no black window behind the MAI window."""
    python = _python()
    quiet = python.with_name("pythonw.exe")
    return quiet if quiet.is_file() else python


def choose_folder() -> str | None:
    """The folder the user picked, '' when they cancelled, None when no window could open."""
    try:
        done = subprocess.run([str(_python()), "-I", "-c", _CHOOSE_FOLDER], capture_output=True,
                              stdin=subprocess.DEVNULL, creationflags=NO_CONSOLE, timeout=900)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.decode("utf-8") if done.returncode == 0 else None


def downloads(home: Path) -> Path:
    """The user's Downloads folder, also when it was moved; a trial or test home keeps its files inside."""
    if os.environ.get("MAI_HOME"):
        return home / "downloads"
    if os.name == "nt":
        found = ctypes.c_wchar_p()
        folder = (ctypes.c_byte * 16).from_buffer_copy(uuid.UUID("374DE290-123F-4565-9164-39C4925E467B").bytes_le)
        try:
            if ctypes.windll.shell32.SHGetKnownFolderPath(folder, 0, None, ctypes.byref(found)) == 0 and found.value:
                return Path(found.value)
        finally:
            ctypes.windll.ole32.CoTaskMemFree(found)
    return Path.home() / "Downloads"


def show_file(path: Path) -> None:
    """The file, marked in its folder, in Windows' own file window, in front of the MAI window."""
    if os.name == "nt":
        before = set(_folder_windows())
        subprocess.Popen(f'explorer.exe /select,"{path}"', close_fds=True)
        threading.Thread(target=_bring_new_forward, args=(before,), daemon=True).start()


def _user32() -> ctypes.WinDLL:
    user, handle, number = ctypes.WinDLL("user32"), ctypes.c_void_p, ctypes.c_int
    user.FindWindowExW.argtypes, user.FindWindowExW.restype = [handle, handle, ctypes.c_wchar_p, ctypes.c_wchar_p], handle
    user.IsWindowVisible.argtypes = [handle]
    user.SetWindowPos.argtypes = [handle, handle, number, number, number, number, ctypes.c_uint]
    return user


def _folder_windows() -> list[int]:
    user, found, last = _user32(), [], None
    while (last := user.FindWindowExW(None, last, "CabinetWClass", None)) and last not in found:
        found.append(last)
    return [window for window in found if user.IsWindowVisible(window)]


def _bring_new_forward(before: set[int], seconds: float = 5) -> None:
    """Windows opens a window behind the one the user works in when a program without a window asks for it.

    Topmost and back again puts it in front, and does not take the keyboard from the user. When no new window
    comes, Windows opened the folder as a tab of a window that was there: the one the user had in front last.
    """
    user, end = _user32(), time.monotonic() + seconds
    while time.monotonic() < end:
        if chosen := [window for window in _folder_windows() if window not in before]:
            break
        time.sleep(0.1)
    else:
        chosen = _folder_windows()[:1]
    for window in chosen:
        for place in (-1, -2):  # topmost, and an ordinary window again
            user.SetWindowPos(window, place, 0, 0, 0, 0, 0x1 | 0x2 | 0x10)  # no size, no move, no activation


def _edge() -> str | None:
    if os.name != "nt":
        return None
    import winreg

    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            path = winreg.QueryValue(root, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe")
        except OSError:
            continue
        if path and Path(path.strip('"')).is_file():
            return path.strip('"')
    return None


# The user's own choice of browser for web addresses (Windows' Default apps), then how its program runs.
_USER_CHOICE = r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\{}\UserChoice"
# Chromium browsers that open a window of their own with --app; any other browser gets a normal tab.
APP_WINDOW_BROWSERS = frozenset({"chrome.exe", "msedge.exe", "brave.exe", "vivaldi.exe", "chromium.exe",
                                 "thorium.exe", "slimjet.exe"})
Reader = Callable[[str, str, str], "str | None"]


def _read_registry(root: str, key: str, name: str) -> str | None:
    """One value from the registry ("HKCU" or "HKCR"); None when it is not there."""
    if os.name != "nt":
        return None
    import winreg

    hive = {"HKCU": winreg.HKEY_CURRENT_USER, "HKCR": winreg.HKEY_CLASSES_ROOT}[root]
    try:
        with winreg.OpenKey(hive, key) as opened:
            value, _ = winreg.QueryValueEx(opened, name)
    except OSError:
        return None
    return value if isinstance(value, str) else None


def default_browser(read: Reader = _read_registry) -> str | None:
    """The program of the user's default browser, if it can be found and exists.

    Only the program's path is taken from its registered command line; the rest of that line
    is never run (the window passes its own arguments).
    """
    for scheme in ("https", "http"):
        kind = read("HKCU", _USER_CHOICE.format(scheme), "ProgId")
        if not kind or not re.fullmatch(r"[\w.\-]+", kind):
            continue
        command = read("HKCR", kind + r"\shell\open\command", "") or ""
        found = re.match(r'\s*(?:"([^"]+)"|([^\s"]+\.exe)(?=\s|$))', command, re.I)
        program = (found.group(1) or found.group(2)) if found else None
        if program and program.lower().endswith(".exe") and Path(program).is_absolute() and Path(program).is_file():
            return program
    return None


def browser_command(program: str, address: str) -> list[str]:
    """A window of its own in a Chromium browser that supports it; a normal tab in any other."""
    if Path(program).name.lower() in APP_WINDOW_BROWSERS:
        return [program, f"--app={address}", "--window-size=1040,800"]
    return [program, address]


def open_window(address: str, read: Reader = _read_registry) -> None:
    """In the user's default browser; else the way Python finds one; Edge only as the last resort."""
    program = default_browser(read)
    if program:
        try:
            subprocess.Popen(browser_command(program, address), close_fds=True)
            return
        except OSError:
            pass
    try:
        if webbrowser.open(address):
            return
    except webbrowser.Error:
        pass
    edge = _edge()
    if edge:
        try:
            subprocess.Popen(browser_command(edge, address), close_fds=True)
        except OSError:
            pass


def start(installation: Installation) -> None:
    """Open the window from another program (the installer) and leave it running."""
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    subprocess.Popen([str(windowless_python()), "-I", str(installation.entry), "window"],
                     cwd=installation.home, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, close_fds=True, creationflags=flags)


def tell(text: str) -> None:
    """A message for someone who started the window from its icon and has no console."""
    if os.name == "nt":
        ctypes.windll.user32.MessageBoxW(None, text, "MAI", 0x40)


# ---------------------------------------------------------------------- icons
def _folders() -> list[Path]:
    """The user's desktop and Start menu."""
    found = []
    for number in (0x10, 0x02):
        buffer = ctypes.create_unicode_buffer(260)
        if ctypes.windll.shell32.SHGetFolderPathW(None, number, None, 0, buffer) == 0:
            found.append(Path(buffer.value))
    return found


def _is_ours(path: Path) -> bool:
    try:
        return HOOK_MARKER.encode("utf-16-le") in path.read_bytes()
    except OSError:
        return False


def write_shortcut(path: Path, target: Path, arguments: str, folder: Path, icon: Path) -> None:
    """A .lnk file through Windows' own interface: the scripting one loses Hebrew paths."""
    def guid(text: str) -> ctypes.Array:
        return (ctypes.c_byte * 16).from_buffer_copy(uuid.UUID(text).bytes_le)

    def call(item: ctypes.c_void_p, index: int, kinds: tuple, *values: object) -> None:
        table = ctypes.cast(item, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *kinds)(table[index])(item, *values)

    def release(item: ctypes.c_void_p) -> None:
        table = ctypes.cast(item, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(table[2])(item)

    ole, text, number = ctypes.OleDLL("ole32"), ctypes.c_wchar_p, ctypes.c_int
    ole.CoInitialize(None)
    link, file = ctypes.c_void_p(), ctypes.c_void_p()
    try:
        ole.CoCreateInstance(guid("00021401-0000-0000-C000-000000000046"), None, 1,
                             guid("000214F9-0000-0000-C000-000000000046"), ctypes.byref(link))
        call(link, 20, (text,), str(target))
        call(link, 11, (text,), arguments)
        call(link, 9, (text,), str(folder))
        call(link, 17, (text, number), str(icon), 0)
        call(link, 7, (text,), "MAI - projects, rules and settings")
        call(link, 0, (ctypes.c_void_p, ctypes.c_void_p),
             guid("0000010B-0000-0000-C000-000000000046"), ctypes.byref(file))
        call(file, 6, (text, number), str(path), 1)
    finally:
        for item in (file, link):
            if item:
                release(item)
        ole.CoUninitialize()


def add_icons(installation: Installation) -> list[Path]:
    """The MAI icon on the desktop and in the Start menu. Never replaces someone else's file."""
    if os.name != "nt" or os.environ.get("MAI_HOME"):
        return []  # a trial or test home is not the user's MAI
    icon = installation.home / "app" / "mai" / "window" / "mai.ico"
    made = []
    for folder in _folders():
        path = folder / SHORTCUT
        if path.exists() and not _is_ours(path):
            continue
        try:
            write_shortcut(path, windowless_python(), f'-I "{installation.entry}" window', installation.home, icon)
            made.append(path)
        except OSError:
            continue  # the other icon, or the next installation, still works
    return made


def remove_icons() -> None:
    if os.name != "nt" or os.environ.get("MAI_HOME"):
        return
    for folder in _folders():
        path = folder / SHORTCUT
        if _is_ours(path):
            try:
                path.unlink()
            except OSError:
                pass
