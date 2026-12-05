"""Inline group overview with responsive connection cards."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLineEdit, QPushButton, QLabel


class GroupDetails(QWidget):
    connection_selected = Signal(str)
    rename_requested = Signal(str)
    add_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('glassPanel')
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(16)
        header = QHBoxLayout()
        self.name_input = QLineEdit()
        self.name_input.setAccessibleName('Group name')
        self.rename_button = QPushButton('Rename Group')
        self.rename_button.clicked.connect(lambda: self.rename_requested.emit(self.name_input.text().strip()))
        self.name_input.returnPressed.connect(self.rename_button.click)
        header.addWidget(self.name_input, 1)
        header.addWidget(self.rename_button)
        layout.addLayout(header)
        self.grid = QGridLayout()
        self.grid.setSpacing(12)
        layout.addLayout(self.grid)
        self.count_label = QLabel()
        self.count_label.setProperty('role', 'muted')
        self.count_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.count_label)
        self.add_button = QPushButton('+ Add Connection')
        self.add_button.setProperty('role', 'primary')
        self.add_button.clicked.connect(self.add_requested.emit)
        layout.addWidget(self.add_button, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addStretch()
        self.cards = []
        self.columns = 0

    def set_group(self, name, connections, editable, availability=None):
        self.name_input.setText(name)
        self.name_input.setReadOnly(not editable)
        self.rename_button.setEnabled(editable)
        self.add_button.setEnabled(editable)
        for card, _ in self.cards:
            self.grid.removeWidget(card)
            card.deleteLater()
        self.cards = []
        for connection in connections:
            card = QPushButton()
            card.setObjectName('connectionCard')
            card.setProperty('hostDisabled', connection.disabled)
            card.setMinimumWidth(0)
            card.setFixedHeight(72)
            endpoint = f'{connection.username + "@" if connection.username else ""}{connection.hostname or connection.alias}'
            card.setAccessibleName(f'{connection.alias}, {endpoint}')
            card.setToolTip(f'{connection.alias}\n{endpoint}\nOpen connection details')
            card.setProperty('baseTooltip', card.toolTip())
            status_label = QLabel(card)
            status_label.setObjectName('availabilityStatus')
            status_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            status_label.setTextFormat(Qt.TextFormat.PlainText)
            status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            status_label.setFixedHeight(24)
            endpoint_label = QLabel(card)
            endpoint_label.setObjectName('connectionEndpoint')
            endpoint_label.setTextFormat(Qt.TextFormat.PlainText)
            endpoint_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            endpoint_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(1, 1, 1, 1)
            card_layout.setSpacing(0)
            card_layout.addWidget(status_label)
            card_layout.addWidget(endpoint_label, 1)
            card.clicked.connect(lambda checked=False, alias=connection.alias: self.connection_selected.emit(alias))
            self.cards.append((card, (connection.alias, 'Disabled' if connection.disabled else endpoint)))
            status, detail = (availability or {}).get(connection.alias, (None, ''))
            self.set_availability(connection.alias, status, detail)
        count = len(connections)
        self.count_label.setText(f'{count} connection' + ('' if count == 1 else 's') if count else 'No connections in this group yet.')
        self.arrange_cards()

    def set_availability(self, alias, status, detail):
        for card, (host_alias, _) in self.cards:
            if host_alias != alias:
                continue
            label = card.findChild(QLabel, 'availabilityStatus')
            if card.property('hostDisabled'):
                status, detail = None, ''
            color = {'available': '#2e7d42', 'checking': '#896600',
                     'unavailable': '#ac3737', 'unknown': '#56616f'}.get(status)
            background = color or 'transparent'
            foreground = 'color: white;' if color else ''
            label.setStyleSheet(
                f'background: {background}; {foreground} font-weight: 600; '
                'border: none; border-top-left-radius: 10px; border-top-right-radius: 10px;')
            card.setToolTip(card.property('baseTooltip') + (f'\n{detail}' if detail else ''))
            card.setAccessibleDescription(detail)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange_cards()

    def arrange_cards(self):
        columns = max(1, min(3, (self.width() - 36) // 230))
        for column in range(max(self.columns, columns)):
            self.grid.setColumnStretch(column, 1 if column < columns else 0)
        for card, _ in self.cards:
            self.grid.removeWidget(card)
        width = max(100, (self.width() - 36 - 12 * (columns - 1)) // columns - 28)
        for index, (card, lines) in enumerate(self.cards):
            for object_name, line in zip(('availabilityStatus', 'connectionEndpoint'), lines):
                label = card.findChild(QLabel, object_name)
                label.setText(label.fontMetrics().elidedText(line, Qt.TextElideMode.ElideRight, width))
            self.grid.addWidget(card, index // columns, index % columns)
        self.columns = columns
