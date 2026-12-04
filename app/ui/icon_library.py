from pathlib import Path
from PySide6.QtGui import QIcon

ICONS = {'Computers': ('server', 'desktop', 'terminal'),
         'Services': ('git-alt', 'database', 'cloud', 'key')}


def connection_icon(name):
    if name not in {icon for icons in ICONS.values() for icon in icons}:
        return QIcon()
    return QIcon(str(Path(__file__).resolve().parents[2] / 'assets' / 'connection-icons' / f'{name}.png'))
