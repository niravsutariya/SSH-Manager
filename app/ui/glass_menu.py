"""Standard Qt menus with a translucent surface and rounded stylesheet corners."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMenu


class GlassMenu(QMenu):
    def __init__(self, *args):
        super().__init__(*args)
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
