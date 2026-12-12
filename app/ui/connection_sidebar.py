"""Indented sidebar with app-owned drops; writes are handled before refreshing rows."""
from PySide6.QtCore import Qt, Signal, QMimeData, QSize
from PySide6.QtGui import QDrag, QPainter, QColor, QPen
from PySide6.QtWidgets import QListWidget, QStyledItemDelegate, QStyleOptionViewItem, QAbstractItemView, QToolTip
from app.ui.icon_library import availability_icon
from app.ui.tags import paint_dot, sidebar_dot_rects, MAX_SIDEBAR_DOTS

STATUS_ROLE = Qt.ItemDataRole.UserRole + 2


class IndentedHostDelegate(QStyledItemDelegate):
    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        status = index.data(STATUS_ROLE)
        if status:
            option.icon = availability_icon(option.icon, status)
            option.decorationSize = QSize(22, 22)
            option.features |= QStyleOptionViewItem.ViewItemFeature.HasDecoration
        tags = self.tags(index)
        if tags:
            # Leave room for the right-aligned tag dots.
            reserved = len(tags) * 14 + 14 + 14 + option.decorationSize.width() + 24
            option.text = option.fontMetrics.elidedText(option.text, Qt.TextElideMode.ElideRight,
                                                        max(20, option.rect.width() - reserved))

    def tags(self, index):
        connection = index.data(Qt.ItemDataRole.UserRole)
        return connection.tags[:MAX_SIDEBAR_DOTS] if connection is not None else []

    def helpEvent(self, event, view, option, index):
        for name, rect in zip(self.tags(index), sidebar_dot_rects(option.rect, len(self.tags(index)))):
            if rect.adjusted(-2, -3, 2, 3).contains(event.pos()):
                QToolTip.showText(event.globalPos(), name, view)
                return True
        return super().helpEvent(event, view, option, index)

    def paint(self, painter, option, index):
        option = QStyleOptionViewItem(option)
        if index.data(Qt.ItemDataRole.UserRole) is not None:
            option.rect.adjust(14, 0, 0, 0)
        connection = index.data(Qt.ItemDataRole.UserRole)
        painter.save()
        if connection is not None and connection.disabled:
            painter.setOpacity(0.45)
        super().paint(painter, option, index)
        tags = self.tags(index)
        color = self.parent().tag_color
        for name, rect in zip(tags, sidebar_dot_rects(option.rect, len(tags))):
            paint_dot(painter, rect, color(name))
        painter.restore()


class ConnectionSidebar(QListWidget):
    move_requested = Signal(object, object, bool)
    MIME = 'application/x-ssh-manager-sidebar'

    def __init__(self):
        super().__init__()
        self.setItemDelegate(IndentedHostDelegate(self))
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setAutoScroll(True)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.drag_source = None
        self.drop_line = None
        self.moves_enabled = False
        self.availability = {}
        self.tag_color = lambda name: '#8e8e93'

    def decorate_availability(self, item):
        connection = item.data(Qt.ItemDataRole.UserRole)
        if connection is None:
            return
        status, detail = self.availability.get(connection.alias, (None, ''))
        if connection.disabled:
            status, detail = None, 'Disabled — enable from the host menu.'
        item.setData(STATUS_ROLE, status)
        item.setToolTip(f'{connection.alias}\n{connection.username}@{connection.hostname}'
                        + (f'\n{detail}' if detail else ''))
        item.setData(Qt.ItemDataRole.AccessibleDescriptionRole, detail)

    def set_availability(self, alias, status, detail):
        self.availability[alias] = (status, detail)
        for row in range(self.count()):
            item = self.item(row)
            connection = item.data(Qt.ItemDataRole.UserRole)
            if connection and connection.alias == alias:
                self.decorate_availability(item)

    def row_identity(self, item):
        if item is None:
            return None
        connection = item.data(Qt.ItemDataRole.UserRole)
        group = item.data(Qt.ItemDataRole.UserRole + 1)
        return ('host', connection.alias, group) if connection else ('group', group)

    def startDrag(self, supported_actions):
        if not self.moves_enabled:
            return
        self.drag_source = self.row_identity(self.currentItem())
        if self.drag_source is None:
            return
        drag = QDrag(self)
        mime = QMimeData()
        mime.setData(self.MIME, b'move')
        drag.setMimeData(mime)
        drag.exec(Qt.DropAction.MoveAction)
        self.drag_source = None
        self.drop_line = None
        self.viewport().update()

    def accepts_move(self, event):
        return self.moves_enabled and event.source() is self and self.drag_source is not None

    def dragEnterEvent(self, event):
        if self.accepts_move(event):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if not self.accepts_move(event):
            event.ignore()
            return
        point = event.position().toPoint()
        item = self.itemAt(point)
        rect = self.visualItemRect(item) if item else None
        self.drop_line = (rect.bottom() if point.y() > rect.center().y() else rect.top()) if rect else point.y()
        self.viewport().update()
        event.acceptProposedAction()

    def dragLeaveEvent(self, event):
        self.drop_line = None
        self.viewport().update()
        event.accept()

    def dropEvent(self, event):
        if not self.accepts_move(event):
            event.ignore()
            return
        point = event.position().toPoint()
        item = self.itemAt(point)
        after = bool(item and point.y() > self.visualItemRect(item).center().y())
        self.drop_line = None
        self.viewport().update()
        self.move_requested.emit(self.drag_source, self.row_identity(item), after)
        event.acceptProposedAction()

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.drop_line is not None:
            painter = QPainter(self.viewport())
            painter.setPen(QPen(QColor('#f39c43'), 2))
            painter.drawLine(4, self.drop_line, self.viewport().width() - 4, self.drop_line)
