from copy import deepcopy
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QGridLayout, QLabel,
    QLineEdit, QMessageBox, QSpinBox, QVBoxLayout, QPushButton, QFileDialog, QWidget, QHBoxLayout,
)
from app.config.ssh_writer import validate_connection
from app.models.connection import SSHConnection
from app.services.agent_service import get_identity_status


class ConnectionDialog(QDialog):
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
        self.identity_input = QLineEdit()
        self.identity_input.setPlaceholderText('~/.ssh/id_ed25519 (optional)')
        self.browse_key_button = QPushButton('Browse…')
        self.browse_key_button.clicked.connect(self.browse_private_key)
        identity_row = QHBoxLayout()
        identity_row.addWidget(self.identity_input)
        identity_row.addWidget(self.browse_key_button)
        self.identity_status = QLabel()
        self.identity_status.setWordWrap(True)
        self.identity_status.setProperty('role', 'muted')
        self.identity_status.setTextFormat(Qt.TextFormat.PlainText)
        identity_container = QWidget()
        identity_layout = QVBoxLayout(identity_container)
        identity_layout.setContentsMargins(0, 0, 0, 0)
        identity_layout.addLayout(identity_row)
        identity_layout.addWidget(self.identity_status)
        self.identity_input.textChanged.connect(self.update_identity_status)
        self.group_input = QComboBox()
        self.group_input.setMinimumWidth(145)
        self.group_input.addItem('No group', 'Ungrouped')
        for group in groups:
            self.group_input.addItem(group, group)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(12)
        heading = QLabel(self.windowTitle())
        heading.setObjectName('editorTitle')
        layout.addWidget(heading)

        fields = QGridLayout()
        fields.setHorizontalSpacing(10)
        fields.setVerticalSpacing(5)
        fields.setColumnStretch(0, 2)
        fields.setColumnStretch(1, 4)
        fields.setColumnStretch(2, 1)
        self.port_input.setMinimumWidth(90)
        for text, widget, row, column, span in (
            ('Alias', self.alias_input, 0, 0, 2),
            ('Group', self.group_input, 0, 2, 1),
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
        if self.extra_options:
            preserved = QLabel('Additional SSH options are preserved when saving.')
            preserved.setProperty('role', 'muted')
            layout.addWidget(preserved)
        layout.addStretch()
        if connection:
            self.alias_input.setText(connection.alias)
            self.alias_input.setReadOnly(not duplicate)
            self.hostname_input.setText(connection.hostname)
            self.username_input.setText(connection.username)
            self.port_input.setValue(connection.port)
            self.identity_input.setText(connection.identity_file)
            self.group_input.setCurrentIndex(max(0, self.group_input.findData(connection.group)))
            if not duplicate:
                self.alias_input.setToolTip('Use the Rename action to change this alias.')
        buttons = self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setProperty('role', 'primary')
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        tab_order = [self.alias_input, self.group_input, self.username_input,
                     self.hostname_input, self.port_input, self.identity_input,
                     self.browse_key_button, buttons.button(QDialogButtonBox.StandardButton.Save),
                     buttons.button(QDialogButtonBox.StandardButton.Cancel)]
        for previous, following in zip(tab_order, tab_order[1:]):
            self.setTabOrder(previous, following)
        self.update_identity_status()

    def browse_private_key(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Select Private Key', str(Path.home() / '.ssh'), 'All Files (*)')
        if path:
            self.identity_input.setText(path)

    def update_identity_status(self):
        self.identity_status.setText(get_identity_status(self.identity_input.text()))

    def get_connection(self) -> SSHConnection:
        return SSHConnection(
            alias=self.alias_input.text().strip(), hostname=self.hostname_input.text().strip(),
            username=self.username_input.text().strip(), port=self.port_input.value(),
            identity_file=self.identity_input.text(), group=self.group_input.currentData(),
            extra_options=deepcopy(self.extra_options),
        )

    def accept(self):
        try:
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
