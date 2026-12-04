from copy import deepcopy
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel,
    QLineEdit, QMessageBox, QSpinBox, QVBoxLayout, QPushButton, QFileDialog, QWidget, QHBoxLayout,
)
from app.config.ssh_writer import validate_connection
from app.models.connection import SSHConnection
from app.services.agent_service import get_identity_status


class ConnectionDialog(QDialog):
    def __init__(self, groups: list[str], connection: SSHConnection | None = None, parent=None, *, duplicate=False):
        super().__init__(parent)
        self.setWindowTitle('Edit Connection' if connection else 'New Connection')
        self.setMinimumWidth(520)
        self.extra_options = deepcopy(connection.extra_options) if connection else {}
        self.alias_input = QLineEdit()
        self.hostname_input = QLineEdit()
        self.username_input = QLineEdit()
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
        self.identity_status.setTextFormat(Qt.TextFormat.PlainText)
        identity_container = QWidget()
        identity_layout = QVBoxLayout(identity_container)
        identity_layout.setContentsMargins(0, 0, 0, 0)
        identity_layout.addLayout(identity_row)
        identity_layout.addWidget(self.identity_status)
        self.identity_input.textChanged.connect(self.update_identity_status)
        self.group_input = QComboBox()
        self.group_input.addItem('No group', 'Ungrouped')
        for group in groups:
            self.group_input.addItem(group, group)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(18)
        heading = QLabel(self.windowTitle())
        heading.setObjectName('detailTitle')
        layout.addWidget(heading)
        form = QFormLayout()
        form.setVerticalSpacing(14)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        for label, widget in (('Alias', self.alias_input), ('Hostname', self.hostname_input),
                              ('Username', self.username_input), ('Port', self.port_input),
                              ('Private key', identity_container), ('Group', self.group_input)):
            form.addRow(label, widget)
        layout.addLayout(form)
        if connection:
            self.alias_input.setText(connection.alias)
            self.alias_input.setReadOnly(not duplicate)
            self.hostname_input.setText(connection.hostname)
            self.username_input.setText(connection.username)
            self.port_input.setValue(connection.port)
            self.identity_input.setText(connection.identity_file)
            self.group_input.setCurrentIndex(max(0, self.group_input.findData(connection.group)))
            if not duplicate:
                layout.addWidget(QLabel('Use the Rename action to change this alias.'))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setProperty('role', 'primary')
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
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
        super().accept()
