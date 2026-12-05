"""Local and remote TCP forwarding with an in-window diagram and copyable command."""
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QButtonGroup,
)

from app.services.forwarding_service import parse_forwarding, forwarding_value, forwarding_command
from app.ui.ssh_options_editor import SSHOptionsEditor, OptionForm


class ForwardingForm(QWidget):
    changed = Signal()

    def __init__(self, name, value, connection):
        super().__init__()
        self.connection = connection
        self.original = (name.lower(), value)
        self.original_fields = parse_forwarding(name.lower(), value) if name else None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self.header_controls = QWidget()
        tabs = QHBoxLayout(self.header_controls)
        tabs.setContentsMargins(0, 0, 0, 0)
        self.local = QPushButton('Local')
        self.remote = QPushButton('Remote')
        self.modes = QButtonGroup(self)
        for button in (self.local, self.remote):
            button.setCheckable(True)
            button.setProperty('role', 'forwardMode')
            self.modes.addButton(button)
            tabs.addWidget(button)
        self.remote.setChecked(name.lower() == 'remoteforward')
        self.local.setChecked(not self.remote.isChecked())
        fields = QHBoxLayout()
        self.prefix = QLabel()
        fields.addWidget(self.prefix)
        self.bind = QLineEdit()
        self.listen = QLineEdit()
        self.host = QLineEdit('localhost')
        self.destination = QLineEdit()
        for title, field, placeholder, stretch in (
            ('Bind address', self.bind, 'optional', 2),
            ('Port', self.listen, 'required', 1),
            ('Destination host', self.host, 'localhost', 2),
            ('Host port', self.destination, 'required', 1),
        ):
            column = QVBoxLayout()
            column.setSpacing(3)
            label = QLabel(title)
            label.setProperty('role', 'muted')
            label.setBuddy(field)
            field.setPlaceholderText(placeholder)
            field.setAccessibleName(title)
            field.setMinimumWidth(50)
            column.addWidget(label)
            column.addWidget(field)
            fields.addLayout(column, stretch)
        layout.addLayout(fields)
        if self.original_fields:
            for field, text in zip((self.bind, self.listen, self.host, self.destination), self.original_fields):
                field.setText(text)
        self.diagram = QLabel()
        self.diagram.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.diagram.setAccessibleName('SSH forwarding example: listening port 8000 and service port 80')
        self.diagram.setToolTip('Example uses ports 8000 and 80. Use the fields above to configure your ports.')
        self.diagram.setContentsMargins(0, 10, 0, 10)
        layout.addWidget(self.diagram)
        self.command_text = ''
        self.copy = QPushButton('Copy Command')
        self.copy.clicked.connect(lambda: QApplication.clipboard().setText(self.command_text))
        layout.addStretch()
        for field in (self.bind, self.listen, self.host, self.destination):
            field.textChanged.connect(self.refresh)
        self.local.toggled.connect(self.refresh)
        self.refresh()

    def option_name(self):
        return 'localforward' if self.local.isChecked() else 'remoteforward'

    def focus_input(self):
        self.bind.setFocus()

    def validate(self):
        name = self.option_name()
        fields = tuple(field.text().strip() for field in (self.bind, self.listen, self.host, self.destination))
        value = forwarding_value(name, *fields)
        if name == self.original[0] and fields == self.original_fields:
            value = self.original[1]
        return name, value

    def refresh(self, *args):
        local = self.local.isChecked()
        self.prefix.setText('ssh -L' if local else 'ssh -R')
        image = Path(__file__).resolve().parents[2] / 'assets' / 'forwarding' / ('local.png' if local else 'remote.png')
        pixmap = QPixmap(str(image))
        if not pixmap.isNull():
            self.diagram.setPixmap(pixmap.scaled(400, 150, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        self.copy.setEnabled(False)
        self.command_text = ''
        try:
            name, value = self.validate()
            command = forwarding_command(self.connection(), name, value)
        except ValueError as error:
            self.copy.setToolTip(str(error))
        else:
            self.command_text = command
            self.copy.setEnabled(True)
            self.copy.setToolTip('Copy tunnel command using the alias. Save host settings before running it.')
        self.changed.emit()


class ForwardingEditor(SSHOptionsEditor):
    section_name = 'Forwarding'
    item_name = 'Forwarding'
    modal_title = 'Port Forwarding'
    modal_size = (680, 380)

    def __init__(self, options, connection, parent=None):
        self.connection = connection
        super().__init__(options, parent)

    def create_form(self, name, value):
        if name:
            try:
                parse_forwarding(name.lower(), value)
            except ValueError:
                # Preserve socket, dynamic remote and token-based forwards in their raw format.
                return OptionForm(name, value)
        return ForwardingForm(name, value, self.connection)
