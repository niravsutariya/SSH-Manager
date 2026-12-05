from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPixmap, QPainter, QColor

STATUS_COLORS = {'available': '#36b66b', 'checking': '#e3b341',
                 'unavailable': '#e45c5c', 'unknown': '#88929f'}


def availability_icon(icon, status):
    """A leading dot, or a status badge on the host icon's bottom-right corner."""
    pixmap = QPixmap(44, 44)
    pixmap.setDevicePixelRatio(2)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    has_icon = not icon.isNull()
    if has_icon:
        icon.paint(painter, 1, 1, 18, 18)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(STATUS_COLORS[status]))
    position = 15 if has_icon else 8
    painter.drawEllipse(position, position, 6, 6)
    painter.end()
    return QIcon(pixmap)

ICONS = {'Computers': ('server', 'desktop', 'terminal'),
         'Services': ('git-alt', 'database', 'cloud', 'key')}


def connection_icon(name):
    if name not in {icon for icons in ICONS.values() for icon in icons}:
        return QIcon()
    return QIcon(str(Path(__file__).resolve().parents[2] / 'assets' / 'connection-icons' / f'{name}.png'))
