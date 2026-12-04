"""Editable Host options. Values use OpenSSH syntax, including quotes."""
from PySide6.QtCore import Signal, Qt
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QComboBox, QPushButton, QCheckBox, QLabel, QCompleter
from app.config.ssh_options import SSH_OPTIONS
from app.config.ssh_parser import tokenize

EXCLUDED = {'host', 'match', 'include', 'hostname', 'user', 'port', 'identityfile'}
CATALOG = {key.lower(): (key, metadata) for key, metadata in SSH_OPTIONS.items()
           if key.lower() not in EXCLUDED}


class SSHOptionsEditor(QWidget):
    changed = Signal()

    def __init__(self, options, parent=None):
        super().__init__(parent)
        self.rows = []
        self.original_keys = {key.lower() for key in options}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        title = QLabel('SSH OPTIONS')
        title.setProperty('role', 'section')
        layout.addWidget(title)
        self.rows_layout = QVBoxLayout()
        layout.addLayout(self.rows_layout)
        add = QPushButton('+ Add SSH option')
        add.clicked.connect(lambda: self.add_row())
        layout.addWidget(add)
        self.advanced = QCheckBox('Advanced: allow custom option keys')
        self.advanced.setToolTip('Enter an OpenSSH directive name manually. Structural directives remain protected.')
        self.advanced.toggled.connect(self.toggle_custom)
        layout.addWidget(self.advanced)
        hint = QLabel('Values use SSH config syntax. Quote paths containing spaces. Support depends on your installed OpenSSH.')
        hint.setWordWrap(True)
        hint.setProperty('role', 'muted')
        layout.addWidget(hint)
        for key, values in options.items():
            for value in values:
                self.add_row(key, value)

    def add_row(self, name='', text=''):
        container = QWidget()
        outer = QVBoxLayout(container)
        outer.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        outer.addLayout(row)
        key = QComboBox()
        key.setAccessibleName('SSH option key')
        key.setMinimumWidth(180)
        key.addItems(sorted(item[0] for item in CATALOG.values()))
        known = CATALOG.get(name.lower())
        name = known[0] if known else name
        if name and key.findText(name) == -1:
            key.addItem(name)
        key.setCurrentIndex(key.findText(name) if name else -1)
        key.setPlaceholderText('Select SSH option…')
        key.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        key.setEditable(True)
        key.lineEdit().setPlaceholderText('Search SSH options…')
        key.completer().setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        key.completer().setFilterMode(Qt.MatchFlag.MatchContains)
        key.completer().setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        value = QComboBox()
        value.setEditable(True)
        value.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        value.setAccessibleName('SSH option value')
        value.lineEdit().setPlaceholderText('Value')
        remove = QPushButton('−')
        remove.setAccessibleName('Remove SSH option')
        remove.setToolTip('Remove SSH option')
        row.addWidget(key, 2)
        row.addWidget(value, 3)
        switch = QPushButton('No')
        switch.setCheckable(True)
        switch.setFixedWidth(78)
        switch.setAccessibleName('SSH option enabled')
        switch.setStyleSheet('QPushButton { border-radius: 14px; } QPushButton:checked { background: #287eaf; color: white; }')
        row.addWidget(switch)
        container.switch = switch
        notes = QLabel()
        notes.setWordWrap(True)
        notes.setTextFormat(Qt.TextFormat.PlainText)
        notes.setProperty('role', 'muted')
        outer.addWidget(notes)
        container.notes = notes
        row.addWidget(remove)
        self.rows_layout.addWidget(container)
        record = (container, key, value)
        self.rows.append(record)

        def update_suggestions():
            previous = value.currentText()
            metadata = CATALOG.get(key.currentText().lower(), ('', {}))[1]
            value.blockSignals(True)
            value.clear()
            value.addItems([str(item) for item in metadata.get('values', [])])
            value.setEditText(previous)
            value.blockSignals(False)
            description = metadata.get('description', '') + '\n' + metadata.get('notes', '')
            key.setToolTip(description.strip())
            value.setToolTip(description.strip())
            notes.setText(description.strip() or 'Custom directive. Check support with your installed OpenSSH client.')
            sync_switch()
            self.changed.emit()

        def sync_switch():
            metadata = CATALOG.get(key.currentText().lower(), ('', {}))[1]
            raw = value.currentText()
            try:
                tokens = tokenize('Value ' + raw)[1:]
            except ValueError:
                tokens = []
            simple = len(tokens) == 1 and tokens[0].lower() in ('yes', 'no', 'true', 'false')
            binary = metadata.get('type') == 'boolean' and (simple or not raw)
            switch.setVisible(binary)
            value.setVisible(not binary)
            switch.blockSignals(True)
            switch.setChecked(simple and tokens[0].lower() in ('yes', 'true'))
            switch.setText('Yes' if switch.isChecked() else 'No' if raw else 'Set Yes/No')
            switch.blockSignals(False)

        switch.toggled.connect(lambda checked: value.setEditText('yes' if checked else 'no'))
        value.currentTextChanged.connect(sync_switch)
        key.currentTextChanged.connect(update_suggestions)
        value.currentTextChanged.connect(lambda _text: self.changed.emit())
        remove.clicked.connect(lambda: self.remove_row(record))
        update_suggestions()
        value.setEditText(text)
        self.changed.emit()

    def remove_row(self, record):
        self.rows.remove(record)
        self.rows_layout.removeWidget(record[0])
        record[0].deleteLater()
        self.changed.emit()

    def toggle_custom(self, enabled):
        self.changed.emit()

    def validate_keys(self):
        if self.advanced.isChecked():
            return
        for _, key, _ in self.rows:
            name = key.currentText().strip().lower()
            if name and name not in CATALOG and name not in self.original_keys:
                raise ValueError('Select an option from the search results, or enable Advanced for a custom key.')

    def options(self):
        result = {}
        for _, key, value in self.rows:
            name, text = key.currentText().strip().lower(), value.currentText()
            if not name and not text:
                continue
            result.setdefault(name, []).append(text)
        return result
