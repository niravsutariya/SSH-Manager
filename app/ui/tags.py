"""Tag dots for the host menu, the sidebar, and the in-window tag manager."""
import shiboken6
from PySide6.QtCore import Qt, QPointF, QRectF, QMimeData, QEvent, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPainterPath, QDrag, QAction, QKeySequence, QShortcut
from app.services import tag_service
from app.config.tags import select_tag
from PySide6.QtWidgets import (QColorDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QMenu, QPushButton,
                               QScrollArea, QToolButton, QVBoxLayout, QWidget)

TAG_MIME = 'application/x-ssh-manager-tag'


def paint_dot(painter, rect: QRectF, color: str, checked=False):
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    fill = QColor(color)
    painter.setPen(QPen(fill.darker(135), 1))
    painter.setBrush(fill)
    painter.drawEllipse(rect.adjusted(0.5, 0.5, -0.5, -0.5))
    if checked:
        path = QPainterPath()
        w, h, x, y = rect.width(), rect.height(), rect.x(), rect.y()
        path.moveTo(x + w * 0.28, y + h * 0.52)
        path.lineTo(x + w * 0.44, y + h * 0.68)
        path.lineTo(x + w * 0.74, y + h * 0.34)
        painter.setPen(QPen(QColor('white'), max(1.4, w / 9), Qt.PenStyle.SolidLine,
                            Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)
    painter.restore()


class TagDot(QToolButton):
    """A round color swatch; the tag name is its tooltip and accessible name."""

    def __init__(self, name: str, color: str, applied=False, size=18, parent=None):
        super().__init__(parent)
        self.name, self.color, self.applied = name, color, applied
        self.setFixedSize(size + 4, size + 4)
        self.setToolTip(name)
        self.setAccessibleName(f'Tag {name}' + (', applied' if applied else ''))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.drag_start = None
        self.draggable = False

    def paintEvent(self, event):
        painter = QPainter(self)
        rect = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        if self.underMouse() or self.hasFocus():
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(QPen(QColor(self.color).lighter(130), 1.5))
            painter.drawEllipse(QRectF(self.rect()).adjusted(0.75, 0.75, -0.75, -0.75))
        paint_dot(painter, rect, self.color, self.applied)

    def mousePressEvent(self, event):
        self.drag_start = event.position().toPoint()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if (self.draggable and self.drag_start is not None and event.buttons() & Qt.MouseButton.LeftButton
                and (event.position().toPoint() - self.drag_start).manhattanLength() > 6):
            self.drag_start = None
            self.setDown(False)
            start_tag_drag(self, self.name)
            return
        super().mouseMoveEvent(event)


class AddTagDot(QToolButton):
    def __init__(self, size=18, parent=None):
        super().__init__(parent)
        self.setFixedSize(size + 4, size + 4)
        self.setToolTip('Custom tags…')
        self.setAccessibleName('Manage tags')
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = self.palette().windowText().color()
        color.setAlpha(255 if self.underMouse() else 170)
        rect = QRectF(self.rect()).adjusted(2.5, 2.5, -2.5, -2.5)
        painter.setPen(QPen(color, 1.3))
        painter.drawEllipse(rect)
        center, arm = rect.center(), rect.width() * 0.26
        painter.drawLine(QPointF(center.x() - arm, center.y()), QPointF(center.x() + arm, center.y()))
        painter.drawLine(QPointF(center.x(), center.y() - arm), QPointF(center.x(), center.y() + arm))


def start_tag_drag(source, name):
    drag = QDrag(source)
    mime = QMimeData()
    mime.setData(TAG_MIME, name.encode('utf-8'))
    drag.setMimeData(mime)
    pixmap = source.grab()
    drag.setPixmap(pixmap)
    drag.setHotSpot(pixmap.rect().center())
    drag.exec(Qt.DropAction.MoveAction)


def dropped_tag(event):
    return bytes(event.mimeData().data(TAG_MIME)).decode('utf-8') if event.mimeData().hasFormat(TAG_MIME) else None


class TagMenuRow(QWidget):
    """Embedded in the host context menu: a "Tags" label, favorite dots, and a + button."""
    toggled = Signal(str)
    manage = Signal()

    def __init__(self, favorites: list[tuple[str, str]], applied: list[str], enabled=True, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 4, 12, 4)
        layout.setSpacing(3)
        label = QLabel('Tags')
        label.setProperty('role', 'muted')
        layout.addWidget(label)
        row = QHBoxLayout()
        row.setSpacing(2)
        row.setContentsMargins(0, 0, 0, 0)
        applied_keys = {tag.casefold() for tag in applied}
        self.dots = []
        for name, color in favorites:
            dot = TagDot(name, color, name.casefold() in applied_keys)
            dot.setEnabled(enabled)
            dot.clicked.connect(lambda checked=False, tag=name: self.toggled.emit(tag))
            row.addWidget(dot)
            self.dots.append(dot)
        self.add_button = AddTagDot()
        self.add_button.setEnabled(enabled)
        self.add_button.clicked.connect(self.manage.emit)
        row.addWidget(self.add_button)
        row.addStretch()
        layout.addLayout(row)


class FavoriteStrip(QWidget):
    """Drop target for favorites; dots can be reordered by dragging within the strip."""
    dropped = Signal(str, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setMinimumHeight(30)
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(4, 3, 4, 3)
        self.row.setSpacing(4)
        self.row.addStretch()

    def dragEnterEvent(self, event):
        event.acceptProposedAction() if dropped_tag(event) else event.ignore()

    dragMoveEvent = dragEnterEvent

    def dropEvent(self, event):
        name = dropped_tag(event)
        if not name:
            return event.ignore()
        x = event.position().x()
        dots = [self.row.itemAt(i).widget() for i in range(self.row.count()) if self.row.itemAt(i).widget()]
        index = sum(1 for dot in dots if dot.name != name and dot.geometry().center().x() < x)
        event.acceptProposedAction()
        self.dropped.emit(name, index)


class TagChip(QWidget):
    """A pill in All Tags: click to apply/remove on the host, drag to favorites."""
    clicked = Signal(str)

    def __init__(self, name, color, applied, parent=None):
        super().__init__(parent)
        self.name, self.color, self.applied = name, color, applied
        self.drag_start = None
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(('Clear host tag' if applied else 'Set as host tag') + ' · drag to favorites')
        self.setAccessibleName(f'Tag {name}' + (', applied' if applied else ''))
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setFixedHeight(24)
        width = self.fontMetrics().horizontalAdvance(name) + 40
        self.setFixedWidth(width)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        tint = QColor(self.color)
        tint.setAlpha(110 if self.applied else 55)
        painter.setPen(QPen(QColor(self.color), 1.2) if self.applied or self.hasFocus() else Qt.PenStyle.NoPen)
        painter.setBrush(tint)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        paint_dot(painter, QRectF(5, 4, 16, 16), self.color, self.applied)
        painter.setPen(self.palette().windowText().color())
        font = painter.font()
        font.setWeight(font.Weight.DemiBold)
        painter.setFont(font)
        painter.drawText(QRectF(26, 0, self.width() - 30, self.height()),
                         Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.name)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_start = event.position().toPoint()

    def mouseMoveEvent(self, event):
        if self.drag_start is not None and (event.position().toPoint() - self.drag_start).manhattanLength() > 6:
            self.drag_start = None
            start_tag_drag(self, self.name)

    def mouseReleaseEvent(self, event):
        if self.drag_start is not None and self.rect().contains(event.position().toPoint()):
            self.clicked.emit(self.name)
        self.drag_start = None

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.clicked.emit(self.name)
        else:
            super().keyPressEvent(event)


class TagList(QWidget):
    """All Tags column; dropping a favorite here removes it from favorites."""
    dropped = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.column = QVBoxLayout(self)
        self.column.setContentsMargins(0, 0, 0, 0)
        self.column.setSpacing(5)

    def dragEnterEvent(self, event):
        event.acceptProposedAction() if dropped_tag(event) else event.ignore()

    dragMoveEvent = dragEnterEvent

    def dropEvent(self, event):
        if name := dropped_tag(event):
            event.acceptProposedAction()
            self.dropped.emit(name)


class TagManagerOverlay(QWidget):
    """Modal tag manager drawn inside the main window, like the SSH option editor.

    Edits are a draft until Done; Cancel or Escape discards them. The controller
    (the main window) persists the result through the settings and SSH config services.
    """

    def __init__(self, window, controller, alias: str):
        super().__init__(window)
        self.controller, self.alias = controller, alias
        self.settings = dict(controller.settings)
        self.tags = list(controller.tags_for(alias))
        self.new_color = '#2f7cf6'
        self.previous_focus = window.focusWidget()
        self.setObjectName('optionOverlay')
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setGeometry(window.rect())
        window.installEventFilter(self)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 12, 12, 12)
        outer.addStretch()
        self.panel = panel = QFrame()
        panel.setObjectName('optionModal')
        panel.setFixedWidth(300)
        panel.setMaximumHeight(max(260, self.height() - 24))
        content = QVBoxLayout(panel)
        content.setContentsMargins(16, 14, 16, 14)
        content.setSpacing(8)
        title = QLabel(f'Tags · {alias}')
        title.setObjectName('editorTitle')
        title.setTextFormat(Qt.TextFormat.PlainText)
        content.addWidget(title)

        content.addWidget(self.section('New Tag'))
        create = QHBoxLayout()
        create.setSpacing(6)
        self.color_button = TagDot('Choose color', self.new_color, size=20)
        self.color_button.setToolTip('Choose color')
        self.color_button.setAccessibleName('Choose tag color')
        self.color_button.clicked.connect(self.choose_color)
        create.addWidget(self.color_button)
        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText('Label')
        self.name_input.setMaxLength(32)
        self.name_input.setAccessibleName('New tag label')
        self.name_input.returnPressed.connect(self.add_tag)
        self.name_input.textChanged.connect(lambda: self.show_error(''))
        create.addWidget(self.name_input, 1)
        self.add_button = QPushButton('Add')
        self.add_button.clicked.connect(self.add_tag)
        create.addWidget(self.add_button)
        content.addLayout(create)
        self.error = QLabel()
        self.error.setProperty('role', 'muted')
        self.error.setWordWrap(True)
        self.error.setTextFormat(Qt.TextFormat.PlainText)
        self.error.hide()
        content.addWidget(self.error)

        content.addWidget(self.section('Favorite Tags', 'to use from menu'))
        self.favorites = FavoriteStrip()
        self.favorites.dropped.connect(self.drop_favorite)
        content.addWidget(self.favorites)

        content.addWidget(self.section('All Tags', 'click to set · drag to favorites'))
        self.all_tags = TagList()
        self.all_tags.dropped.connect(lambda name: self.change_settings(
            tag_service.set_favorite, name, False))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.all_tags)
        scroll.setMinimumHeight(200)
        content.addWidget(scroll, 1)

        actions = QHBoxLayout()
        actions.addStretch()
        self.cancel_button = QPushButton('Cancel')
        self.cancel_button.clicked.connect(self.dismiss)
        actions.addWidget(self.cancel_button)
        self.done_button = QPushButton('Done')
        self.done_button.setProperty('role', 'primary')
        self.done_button.clicked.connect(self.commit)
        actions.addWidget(self.done_button)
        content.addLayout(actions)
        outer.addWidget(panel, 0, Qt.AlignmentFlag.AlignHCenter)
        outer.addStretch()

        self.escape = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        self.escape.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.escape.activated.connect(self.dismiss)
        # Keep the modal inside the host window, including keyboard shortcuts.
        self.disabled = [child for child in window.findChildren(QWidget, options=Qt.FindChildOption.FindDirectChildrenOnly)
                         if child is not self and child.isEnabled()]
        self.disabled += [action for action in window.findChildren(QAction) if action.isEnabled()]
        for child in self.disabled:
            child.setEnabled(False)
        self.rebuild()
        self.show()
        self.raise_()
        self.name_input.setFocus()

    @staticmethod
    def section(title, hint=''):
        label = QLabel(f'{title}' + (f'  <span style="font-weight:400">– {hint}</span>' if hint else ''))
        label.setProperty('role', 'groupHeading')
        return label

    @staticmethod
    def clear(layout, keep_stretch=False):
        for index in reversed(range(layout.count())):
            item = layout.itemAt(index)
            if item.widget():
                widget = layout.takeAt(index).widget()
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
            elif not keep_stretch:
                layout.takeAt(index)

    def rebuild(self):
        catalog = tag_service.all_tags(self.settings)
        applied = {tag.casefold() for tag in self.tags}
        self.clear(self.favorites.row, keep_stretch=True)
        for index, name in enumerate(tag_service.favorite_tags(self.settings)):
            dot = TagDot(name, catalog[name], name.casefold() in applied)
            dot.draggable = True
            dot.clicked.connect(lambda checked=False, tag=name: self.toggle(tag))
            dot.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            dot.customContextMenuRequested.connect(
                lambda position, tag=name, widget=dot: self.favorite_menu(tag, widget.mapToGlobal(position)))
            self.favorites.row.insertWidget(index, dot)
        self.clear(self.all_tags.column)
        for name in sorted(catalog, key=str.casefold):
            chip = TagChip(name, catalog[name], name.casefold() in applied)
            chip.clicked.connect(self.toggle)
            chip.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            chip.customContextMenuRequested.connect(
                lambda position, tag=name, widget=chip: self.chip_menu(tag, widget.mapToGlobal(position)))
            self.all_tags.column.addWidget(chip)
        self.all_tags.column.addStretch()

    def favorite_menu(self, name, position):
        menu = QMenu(self)
        menu.addAction('Remove from Favorites',
                       lambda: self.change_settings(tag_service.set_favorite, name, False))
        menu.exec(position)

    def chip_menu(self, name, position):
        menu = QMenu(self)
        favorite = name in tag_service.favorite_tags(self.settings)
        menu.addAction('Remove from Favorites' if favorite else 'Add to Favorites',
                       lambda: self.change_settings(tag_service.set_favorite, name, not favorite))
        delete = menu.addAction('Delete Tag', lambda: self.change_settings(tag_service.delete_custom_tag, name))
        delete.setEnabled(name in self.settings.get('custom_tags', {}))
        menu.exec(position)

    def drop_favorite(self, name, index):
        self.change_settings(tag_service.set_favorite, name, True, index)

    def change_settings(self, update, *args):
        try:
            self.settings = update(self.settings, *args)
        except ValueError as error:
            self.show_error(str(error))
            return False
        self.show_error('')
        self.rebuild()
        return True

    def toggle(self, name):
        self.tags = select_tag(self.tags, name)
        self.rebuild()

    def choose_color(self):
        color = QColorDialog.getColor(QColor(self.new_color), self, 'Tag Color')
        if color.isValid():
            self.new_color = color.name()
            self.color_button.color = self.new_color
            self.color_button.update()

    def add_tag(self):
        name = self.name_input.text().strip()
        if not name:
            self.show_error('Enter a label for the new tag.')
            return
        if self.change_settings(tag_service.add_custom_tag, name, self.new_color):
            self.name_input.clear()

    def show_error(self, text):
        self.error.setText(text)
        self.error.setVisible(bool(text))

    def eventFilter(self, watched, event):
        if watched is self.parentWidget() and event.type() == QEvent.Type.Resize:
            self.setGeometry(watched.rect())
            self.panel.setMaximumHeight(max(260, self.height() - 24))
        return super().eventFilter(watched, event)

    def commit(self):
        error = self.controller.apply_tag_changes(self.alias, self.settings, self.tags)
        if error:
            self.show_error(error)
            return
        self.dismiss()

    def dismiss(self):
        for child in self.disabled:
            # The host context menu that opened this modal is deleted once it closes.
            if shiboken6.isValid(child):
                child.setEnabled(True)
        self.parentWidget().removeEventFilter(self)
        self.hide()
        if self.previous_focus:
            self.previous_focus.setFocus()
        self.controller.tag_manager_closed(self)
        self.deleteLater()


def sidebar_dot_rects(rect, count, size=11, spacing=3, margin=9):
    """Right-aligned dot positions inside a sidebar row, leftmost first."""
    rects = []
    x = rect.right() - margin - size + 1
    top = rect.top() + (rect.height() - size) / 2
    for _ in range(count):
        rects.insert(0, QRectF(x, top, size, size))
        x -= size + spacing
    return rects


MAX_SIDEBAR_DOTS = 5
