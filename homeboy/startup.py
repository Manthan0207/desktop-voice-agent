"""Start with Windows, start without a window, and never run twice.

Windows starts every program listed in a registry key when you log in. We use the
one for your user only, so it needs no admin rights and doesn't affect others.
Homeboy also shows up in Task Manager, under "Startup apps".
"""
import ctypes
import sys
import winreg
from pathlib import Path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
# When you switch an app off in Task Manager, Windows notes it here.
TASK_MANAGER_KEY = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
NAME = "Homeboy"

PROJECT_FOLDER = Path(__file__).parent.parent


def start_command() -> str:
    """What Windows runs at login. pythonw.exe is Python without a terminal window."""
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    return f'"{pythonw}" "{PROJECT_FOLDER / "assistant.py"}"'


def starts_with_windows() -> bool:
    return _read(RUN_KEY) is not None and not _switched_off_in_task_manager()


def start_with_windows(on: bool) -> None:
    """Add Homeboy to the programs Windows starts at login, or remove it."""
    _delete(TASK_MANAGER_KEY)  # forget an old "off" from Task Manager
    if on:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, start_command())
    else:
        _delete(RUN_KEY)


def _switched_off_in_task_manager() -> bool:
    value = _read(TASK_MANAGER_KEY)
    return bool(value) and value[0] % 2 == 1  # an odd first byte means "off"


def _read(key_path: str):
    """Homeboy's value in a registry key, or None if it isn't there."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
            return winreg.QueryValueEx(key, NAME)[0]
    except FileNotFoundError:
        return None


def _delete(key_path: str) -> None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, access=winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, NAME)
    except FileNotFoundError:
        pass  # it wasn't there


_mutex = None  # kept for as long as Homeboy runs (see below)


def already_running(name: str = "HomeboyVoiceAssistant") -> bool:
    """Is another Homeboy running? Two would both answer you.

    We ask Windows for a "mutex": a named thing only one program can create.
    Windows removes it when Homeboy ends, even if it crashed.
    """
    global _mutex
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    _mutex = kernel32.CreateMutexW(None, False, name)
    ALREADY_EXISTS = 183
    return ctypes.get_last_error() == ALREADY_EXISTS
