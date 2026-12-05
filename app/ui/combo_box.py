"""Shared compact dropdown with chevrons and a checked current item."""
from PySide6.QtCore import Qt, QPointF
from PySide6.QtGui import QPainter, QPen, QPalette
from PySide6.QtWidgets import QComboBox, QListView, QStyledItemDelegate, QStyle, QFrame


class CurrentItemDelegate(QStyledItemDelegate):
    def __init__(self, combo):
        super().__init__(combo)
        self.combo = combo

    def paint(self, painter, option, index):
        super().paint(painter, option, index)
        if index.row() != self.combo.currentIndex():
            return
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        color = option.palette.color(QPalette.ColorRole.HighlightedText if selected else QPalette.ColorRole.Text)
        painter.setPen(QPen(color, 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        x, y = option.rect.left() + 8, option.rect.center().y()
        painter.drawLine(QPointF(x, y), QPointF(x + 3, y + 3))
        painter.drawLine(QPointF(x + 3, y + 3), QPointF(x + 8, y - 3))
        painter.restore()


class ComboBox(QComboBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setView(QListView())
        self.view().setItemDelegate(CurrentItemDelegate(self))
        self.view().setMouseTracking(True)
        self.setMaxVisibleItems(12)
        popup = self.view().window()
        popup.setObjectName('comboPopup')
        popup.setFrameShape(QFrame.Shape.NoFrame)
        popup.setWindowFlag(Qt.WindowType.FramelessWindowHint)
        popup.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = self.palette().color(QPalette.ColorRole.ButtonText)
        if not self.isEnabled():
            color.setAlpha(100)
        painter.setPen(QPen(color, 1.25, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        x = 13 if self.layoutDirection() == Qt.LayoutDirection.RightToLeft else self.width() - 13
        y = self.height() / 2
        for offset, direction in ((-2, -1), (2, 1)):
            painter.drawLine(QPointF(x - 3, y + offset), QPointF(x, y + offset + 3 * direction))
            painter.drawLine(QPointF(x, y + offset + 3 * direction), QPointF(x + 3, y + offset))
