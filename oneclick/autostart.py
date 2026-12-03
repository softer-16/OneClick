"""Optional login launch for the current Windows user only."""

import os
import winreg

from .storage import ROOT


KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAME = "OneClick.LearningWorkspace"


def autostart_enabled():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as key:
            winreg.QueryValueEx(key, NAME)
            return True
    except FileNotFoundError:
        return False


def set_autostart(enabled):
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, KEY, access=winreg.KEY_SET_VALUE) as key:
        if enabled:
            host = os.path.join(os.environ["WINDIR"], "System32", "wscript.exe")
            winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, f'"{host}" "{ROOT / "OneClick.vbs"}" /startup')
        else:
            try:
                winreg.DeleteValue(key, NAME)
            except FileNotFoundError:
                pass
