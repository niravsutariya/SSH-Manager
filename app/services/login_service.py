"""Register the current installation for login, only on explicit preference changes."""
import platform
import plistlib
import subprocess
import sys
from pathlib import Path


def set_start_at_login(enabled: bool) -> None:
    arguments = ([sys.executable] if getattr(sys, 'frozen', False)
                 else [sys.executable, str(Path(__file__).resolve().parents[2] / 'main.py')])
    if platform.system() == 'Darwin':
        path = Path.home() / 'Library/LaunchAgents/com.niravsutariya.ssh-manager.plist'
        if enabled:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(plistlib.dumps({'Label': 'com.niravsutariya.ssh-manager',
                                            'ProgramArguments': arguments, 'RunAtLoad': True}))
        else:
            path.unlink(missing_ok=True)
    elif platform.system() == 'Windows':
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r'Software\Microsoft\Windows\CurrentVersion\Run', 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                winreg.SetValueEx(key, 'SSH Manager', 0, winreg.REG_SZ, subprocess.list2cmdline(arguments))
            else:
                try:
                    winreg.DeleteValue(key, 'SSH Manager')
                except FileNotFoundError:
                    pass
    else:
        raise RuntimeError('Start at Login is supported on macOS and Windows.')
