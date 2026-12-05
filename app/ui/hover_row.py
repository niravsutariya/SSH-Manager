"""Compact rows whose actions appear on hover or keyboard focus."""
from PySide6.QtWidgets import QApplication, QWidget


class HoverRow(QWidget):
    def __init__(self):
        super().__init__()
        self.controls = []
        QApplication.instance().focusChanged.connect(self.update_controls)

    def update_controls(self, *args):
        focus = QApplication.focusWidget()
        visible = self.underMouse() or (focus is not None and self.isAncestorOf(focus))
        for control in self.controls:
            control.setVisible(visible)

    def enterEvent(self, event):
        super().enterEvent(event)
        self.update_controls()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.update_controls()


