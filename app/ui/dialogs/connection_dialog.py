from copy import deepcopy
from pathlib import Path
from PySide6.QtCore import Qt, Signal, QSize
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QGridLayout, QLabel,
    QWidgetAction, QStyle, QMenu, QLineEdit, QMessageBox, QSpinBox, QVBoxLayout, QPushButton, QFileDialog, QWidget, QHBoxLayout,
)
from app.config.ssh_writer import validate_connection
from app.models.connection import SSHConnection
from app.services.agent_service import get_identity_status
from app.ui.ssh_options_editor import SSHOptionsEditor


from app.ui.icon_library import ICONS, connection_icon


class ConnectionDialog(QDialog):
    changed = Signal(bool)
    def __init__(self, groups: list[str], connection: SSHConnection | None = None, parent=None, *, duplicate=False, embedded=False):
        super().__init__(parent)
        self.embedded = embedded
        if embedded:
            self.setWindowFlags(Qt.WindowType.Widget)
        self.setWindowTitle('Duplicate Connection' if duplicate else 'Edit Connection' if connection else 'New Connection')
        self.setObjectName('connectionEditor')
        self.setMinimumWidth(0 if embedded else 660)
        self.resize(740, 340)
        self.extra_options = deepcopy(connection.extra_options) if connection else {}
        self.alias_input = QLineEdit()
        self.alias_input.setPlaceholderText('e.g. production')
        self.hostname_input = QLineEdit()
        self.hostname_input.setPlaceholderText('Hostname or IP address')
        self.username_input = QLineEdit()
        self.username_input.setPlaceholderText('Default user')
        self.port_input = QSpinBox()
        self.port_input.setRange(1, 65535)
        self.port_input.setValue(22)
        self.group = connection.group if connection else 'Ungrouped'
        self.identity_rows = []
        identity_container = QWidget()
        self.identity_layout = QVBoxLayout(identity_container)
        self.identity_layout.setContentsMargins(0, 0, 0, 0)
        for value in (connection.identities() if connection else []) or ['']:
            self.add_identity(value)
        self.add_identity_button = QPushButton('+ Add identity')
        self.add_identity_button.clicked.connect(lambda: self.add_identity())
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(12)
        self.icon_name = connection.icon if connection else ''
        self.icon_button = QPushButton()
        self.icon_button.setFixedSize(40, 36)
        self.icon_button.setIconSize(QSize(24, 24))
        self.icon_button.setAccessibleName('Choose connection icon')
        self.icon_button.setToolTip('Choose connection icon')
        menu = QMenu(self.icon_button)
        grid_widget = QWidget(menu)
        grid = QGridLayout(grid_widget)
        grid.setContentsMargins(8, 8, 8, 8)
        grid.setSpacing(4)
        names = ['', *(name for category in ICONS.values() for name in category)]
        for index, name in enumerate(names):
            choice = QPushButton()
            choice.setFixedSize(36, 36)
            choice.setIconSize(QSize(24, 24))
            choice.setIcon(connection_icon(name) if name else
                           self.style().standardIcon(QStyle.StandardPixmap.SP_DialogCancelButton))
            description = name.replace('-', ' ').title() if name else 'Remove icon'
            choice.setToolTip(description)
            choice.setAccessibleName(description)
            choice.clicked.connect(lambda checked=False, name=name: (self.set_icon(name), menu.close()))
            grid.addWidget(choice, index // 4, index % 4)
        action = QWidgetAction(menu)
        action.setDefaultWidget(grid_widget)
        menu.addAction(action)
        self.icon_button.clicked.connect(lambda: menu.exec(
            self.icon_button.mapToGlobal(self.icon_button.rect().bottomLeft())))
        self.icon_button.setIcon(connection_icon(self.icon_name) if self.icon_name else
                                 self.style().standardIcon(QStyle.StandardPixmap.SP_FileIcon))
        alias_row = QWidget()
        alias_layout = QHBoxLayout(alias_row)
        alias_layout.setContentsMargins(0, 0, 0, 0)
        alias_layout.addWidget(self.icon_button)
        alias_layout.addWidget(self.alias_input)
        heading = QLabel(self.windowTitle())
        heading.setObjectName('editorTitle')
        if not connection or duplicate:
            layout.addWidget(heading)

        fields = QGridLayout()
        fields.setHorizontalSpacing(10)
        fields.setVerticalSpacing(5)
        fields.setColumnStretch(0, 2)
        fields.setColumnStretch(1, 4)
        fields.setColumnStretch(2, 1)
        self.port_input.setMinimumWidth(90)
        for text, widget, row, column, span in (
            ('Alias', alias_row, 0, 0, 3),
            ('Username', self.username_input, 2, 0, 1),
            ('Hostname', self.hostname_input, 2, 1, 1),
            ('Port', self.port_input, 2, 2, 1),
        ):
            label = QLabel(text)
            label.setProperty('role', 'muted')
            label.setBuddy(widget)
            widget.setAccessibleName(text)
            fields.addWidget(label, row, column, 1, span)
            fields.addWidget(widget, row + 1, column, 1, span)
        fields.setRowMinimumHeight(1, 38)
        layout.addLayout(fields)
        identity_heading = QLabel('IDENTITY')
        identity_heading.setProperty('role', 'section')
        layout.addWidget(identity_heading)
        self.identity_input.setAccessibleName('Private key')
        layout.addWidget(identity_container)
        layout.addWidget(self.add_identity_button, 0, Qt.AlignmentFlag.AlignLeft)
        self.options_editor = SSHOptionsEditor(self.extra_options)
        layout.addWidget(self.options_editor)
        layout.addStretch()
        if connection:
            self.alias_input.setText(connection.alias)
            self.alias_input.setReadOnly(False)
            self.hostname_input.setText(connection.hostname)
            self.username_input.setText(connection.username)
            self.port_input.setValue(connection.port)
        buttons = self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setProperty('role', 'primary')
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        tab_order = [self.alias_input, self.username_input,
                     self.hostname_input, self.port_input, self.identity_input,
                     self.browse_key_button, buttons.button(QDialogButtonBox.StandardButton.Save),
                     buttons.button(QDialogButtonBox.StandardButton.Cancel)]
        for previous, following in zip(tab_order, tab_order[1:]):
            self.setTabOrder(previous, following)
        self.update_identity_status()
        self.baseline = self.get_connection()
        self.new_record = connection is None or duplicate
        for field in (self.alias_input, self.hostname_input, self.username_input, self.identity_input):
            field.textChanged.connect(self.update_dirty)
        self.port_input.valueChanged.connect(self.update_dirty)
        self.options_editor.changed.connect(self.update_dirty)
        self.update_dirty()

    def is_dirty(self):
        return self.new_record or self.get_connection() != self.baseline

    def update_dirty(self, *args):
        dirty = self.is_dirty()
        self.buttons.button(QDialogButtonBox.StandardButton.Save).setEnabled(dirty)
        self.changed.emit(dirty)

    def set_icon(self, name):
        self.icon_name = name
        self.icon_button.setIcon(connection_icon(name) if name else
                                 self.style().standardIcon(QStyle.StandardPixmap.SP_FileIcon))
        self.update_dirty()

    def add_identity(self, value=''):
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        field = QLineEdit(value)
        field.setPlaceholderText('~/.ssh/id_ed25519 (optional)')
        field.setAccessibleName('Identity file')
        browse = QPushButton('Browse…')
        browse.clicked.connect(lambda: self.browse_private_key(field))
        remove = QPushButton('−')
        remove.setAccessibleName('Remove identity')
        remove.setToolTip('Remove identity')
        remove.clicked.connect(lambda: self.remove_identity(container))
        row.addWidget(field)
        row.addWidget(browse)
        row.addWidget(remove)
        status = QLabel()
        status.setWordWrap(True)
        status.setProperty('role', 'muted')
        status.setTextFormat(Qt.TextFormat.PlainText)
        field.textChanged.connect(lambda: status.setText(get_identity_status(field.text())))
        field.textChanged.connect(lambda: self.update_dirty() if hasattr(self, 'baseline') else None)
        status.setText(get_identity_status(value))
        layout.addLayout(row)
        layout.addWidget(status)
        self.identity_layout.addWidget(container)
        self.identity_rows.append((container, field))
        if len(self.identity_rows) == 1:
            self.identity_input, self.browse_key_button, self.identity_status = field, browse, status
        if hasattr(self, 'baseline'):
            field.setFocus()
            self.update_dirty()

    def remove_identity(self, container):
        self.identity_rows = [(row, field) for row, field in self.identity_rows if row is not container]
        self.identity_layout.removeWidget(container)
        container.deleteLater()
        self.update_dirty()

    def browse_private_key(self, field=None):
        field = field if field is not None else self.identity_input
        path, _ = QFileDialog.getOpenFileName(self, 'Select Private Key', str(Path.home() / '.ssh'), 'All Files (*)')
        if path:
            field.setText(path)

    def update_identity_status(self):
        self.identity_status.setText(get_identity_status(self.identity_input.text()))

    def get_connection(self) -> SSHConnection:
        return SSHConnection(
            alias=self.alias_input.text().strip(), hostname=self.hostname_input.text().strip(),
            username=self.username_input.text().strip(), port=self.port_input.value(),
            identity_file=next((field.text() for _, field in self.identity_rows if field.text()), ""),
            identity_files=[field.text() for _, field in self.identity_rows if field.text()], group=self.group,
            extra_options=self.options_editor.options(), icon=self.icon_name,
        )

    def accept(self):
        try:
            self.options_editor.validate_keys()
            validate_connection(self.get_connection())
        except ValueError as error:
            QMessageBox.warning(self, 'Invalid connection', str(error))
            return
        if self.embedded:
            self.accepted.emit()
        else:
            super().accept()

    def reject(self):
        if self.embedded:
            self.rejected.emit()
        else:
            super().reject()
