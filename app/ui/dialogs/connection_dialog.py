from app.ui.glass_menu import GlassMenu as QMenu
from copy import deepcopy
from pathlib import Path
from PySide6.QtCore import Qt, Signal, QSize
from PySide6.QtWidgets import (
    QToolButton, QToolTip, QComboBox, QDialog, QDialogButtonBox, QGridLayout, QLabel,
    QWidgetAction, QStyle, QLineEdit, QMessageBox, QSpinBox, QVBoxLayout, QPushButton, QFileDialog, QWidget, QHBoxLayout,
)
from app.config.ssh_writer import validate_connection
from app.models.connection import SSHConnection
from app.services.agent_service import get_identity_status
from app.ui.ssh_options_editor import SSHOptionsEditor
from app.ui.hover_row import HoverRow
from app.ui.forwarding_editor import ForwardingEditor
from app.services.forwarding_service import FORWARDING_KEYS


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
        self.alias_input.setPlaceholderText('Alias (e.g. production)')
        self.alias_input.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hostname_input = QLineEdit()
        self.hostname_input.setPlaceholderText('Hostname or IP address')
        self.username_input = QLineEdit()
        self.username_input.setPlaceholderText('Username (default user)')
        self.username_input.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.port_input = QSpinBox()
        self.port_input.setRange(1, 65535)
        self.port_input.setValue(22)
        self.group = connection.group if connection else 'Ungrouped'
        self.tags = list(connection.tags) if connection else []
        self.identity_rows = []
        self.identity_container = identity_container = QWidget()
        self.identity_layout = QVBoxLayout(identity_container)
        self.identity_layout.setContentsMargins(0, 0, 0, 0)
        self.identity_layout.setSpacing(0)
        for value in (connection.identities() if connection else []) or ['']:
            self.add_identity(value)
        self.add_identity_button = QToolButton()
        self.add_identity_button.setText('+')
        self.add_identity_button.setFixedSize(22, 22)
        self.add_identity_button.setProperty('role', 'identityAction')
        self.add_identity_button.setAccessibleName('Add identity')
        self.add_identity_button.setToolTip('Add identity')
        self.add_identity_button.setObjectName('addIdentity')
        self.add_identity_button.clicked.connect(lambda: self.add_identity())
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(12)
        self.icon_name = connection.icon if connection else ''
        self.icon_button = QPushButton()
        self.icon_button.setFixedSize(26, 26)
        self.icon_button.setObjectName('connectionIcon')
        self.icon_button.setIconSize(QSize(20, 20))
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
        alias_layout.setSpacing(6)
        alias_layout.addWidget(self.icon_button)
        alias_layout.addWidget(self.alias_input)
        heading = QLabel(self.windowTitle())
        heading.setObjectName('editorTitle')
        if not connection or duplicate:
            layout.addWidget(heading)

        fields = QVBoxLayout()
        fields.setSpacing(6)
        fields.addWidget(alias_row)
        address_row = QHBoxLayout()
        address_row.setSpacing(4)
        address_row.addWidget(self.username_input, 1)
        address_row.addWidget(QLabel('@'))
        address_row.addWidget(self.hostname_input, 2)
        address_row.addWidget(QLabel(':'))
        self.port_input.setFixedWidth(62)
        self.port_input.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.port_input.lineEdit().setPlaceholderText('Port')
        address_row.addWidget(self.port_input)
        fields.addLayout(address_row)
        for name, widget in (
            ('Alias', self.alias_input),
            ('Username', self.username_input),
            ('Hostname', self.hostname_input),
            ('Port', self.port_input),
        ):
            widget.setAccessibleName(name)
            widget.setToolTip(name)
            widget.setProperty('role', 'connectionField')
            widget.setFixedHeight(26)
        layout.addLayout(fields)
        identities = QVBoxLayout()
        identities.setSpacing(2)
        header = QHBoxLayout()
        self.identity_toggle = QToolButton()
        self.identity_toggle.setObjectName('groupToggle')
        self.identity_toggle.setFixedSize(18, 18)
        self.identity_toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self.identity_toggle.setAccessibleName('Fold or unfold identities')
        self.identity_toggle.setToolTip('Fold or unfold identities')
        self.identity_toggle.setCheckable(True)
        self.identity_toggle.setChecked(True)
        self.identity_toggle.setArrowType(Qt.ArrowType.DownArrow)
        self.identity_toggle.toggled.connect(self.toggle_identities)
        header.addWidget(self.identity_toggle)
        identity_label = QLabel('Identities')
        identity_label.setProperty('role', 'groupHeading')
        header.addWidget(identity_label)
        header.addStretch()
        header.addWidget(self.add_identity_button)
        identities.addLayout(header)
        identities.addWidget(identity_container)
        layout.addLayout(identities)
        forwarding = {key: values for key, values in self.extra_options.items() if key.lower() in FORWARDING_KEYS}
        other_options = {key: values for key, values in self.extra_options.items() if key.lower() not in FORWARDING_KEYS}
        self.forwarding_editor = ForwardingEditor(forwarding, self.get_connection)
        layout.addWidget(self.forwarding_editor)
        self.options_editor = SSHOptionsEditor(other_options)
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
        self.forwarding_editor.changed.connect(self.update_dirty)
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

    def toggle_identities(self, expanded):
        self.identity_container.setVisible(expanded)
        self.identity_toggle.setArrowType(Qt.ArrowType.DownArrow if expanded else Qt.ArrowType.RightArrow)

    def add_identity(self, value=''):
        container = HoverRow()
        row = QHBoxLayout(container)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        field = QLineEdit(value)
        field.setObjectName('identityPath')
        field.setReadOnly(True)
        field.setFrame(False)
        field.setFixedHeight(24)
        field.setPlaceholderText('Select an identity file using the folder button')
        field.setAccessibleName('Identity file')
        browse = QToolButton()
        browse.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_DirOpenIcon))
        browse.setAccessibleName('Browse private key')
        browse.setToolTip('Browse private key')
        browse.clicked.connect(lambda: self.browse_private_key(field))
        remove = QToolButton()
        remove.setText('−')
        remove.setObjectName('removeIdentity')
        remove.setAccessibleName('Remove identity')
        remove.setToolTip('Remove identity')
        remove.clicked.connect(lambda: self.remove_identity(container))
        status = QToolButton()
        status.setText('ⓘ')
        status.setAccessibleName('Identity file status')
        status.clicked.connect(lambda: QToolTip.showText(status.mapToGlobal(status.rect().bottomLeft()), status.toolTip(), status))
        field.textChanged.connect(lambda: status.setToolTip(get_identity_status(field.text())))
        field.textChanged.connect(lambda: self.update_dirty() if hasattr(self, 'baseline') else None)
        status.setToolTip(get_identity_status(value))
        label = QLabel('IdentityFile')
        label.setProperty('role', 'muted')
        label.setBuddy(field)
        row.addWidget(remove)
        row.addWidget(label)
        row.addWidget(field, 1)
        row.addWidget(status)
        row.addWidget(browse)
        container.controls = [remove, status, browse]
        for control in container.controls:
            size = 18 if control is status else 22
            control.setFixedSize(size, size)
            control.setIconSize(QSize(14, 14))
            control.setProperty('role', 'identityAction')
            policy = control.sizePolicy()
            policy.setRetainSizeWhenHidden(True)
            control.setSizePolicy(policy)
        container.update_controls()
        self.identity_layout.addWidget(container)
        self.identity_rows.append((container, field))
        if len(self.identity_rows) == 1:
            self.identity_input, self.browse_key_button, self.identity_status = field, browse, status
        if hasattr(self, 'baseline'):
            self.identity_toggle.setChecked(True)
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
        self.identity_status.setToolTip(get_identity_status(self.identity_input.text()))

    def get_connection(self) -> SSHConnection:
        options = self.options_editor.options()
        for key, values in self.forwarding_editor.options().items():
            options.setdefault(key, []).extend(values)
        return SSHConnection(
            alias=self.alias_input.text().strip(), hostname=self.hostname_input.text().strip(),
            username=self.username_input.text().strip(), port=self.port_input.value(),
            identity_file=next((field.text() for _, field in self.identity_rows if field.text()), ""),
            identity_files=[field.text() for _, field in self.identity_rows if field.text()], group=self.group,
            extra_options=options, icon=self.icon_name, tags=list(self.tags),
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
