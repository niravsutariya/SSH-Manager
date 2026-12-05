"""Compact SSH options with an in-window add/edit form."""
from app.ui.combo_box import ComboBox
from PySide6.QtCore import Signal, Qt, QEvent
from PySide6.QtGui import QShortcut, QKeySequence, QAction
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QComboBox,
    QPushButton, QCheckBox, QLabel, QCompleter, QToolButton, QFrame, QScrollArea, QLineEdit)
from app.config.ssh_options import SSH_OPTIONS
from app.config.ssh_parser import tokenize
from app.config.ssh_writer import validate_connection
from app.models.connection import SSHConnection
from app.ui.hover_row import HoverRow
from app.services.forwarding_service import FORWARDING_KEYS

EXCLUDED = {'host', 'match', 'include', 'hostname', 'user', 'port', 'identityfile'}
CATALOG = {key.lower(): (key, metadata) for key, metadata in SSH_OPTIONS.items()
           if key.lower() not in EXCLUDED}


class OptionForm(QWidget):
    changed = Signal()

    def __init__(self, name='', text='', parent=None):
        super().__init__(parent)
        self.original_key = name.lower()
        container = self
        outer = QVBoxLayout(container)
        outer.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        outer.addLayout(row)
        key = ComboBox()
        key.setAccessibleName('SSH option key')
        key.setFixedWidth(200)
        key.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        key.addItems(sorted(item[0] for name, item in CATALOG.items() if name not in FORWARDING_KEYS))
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
        value = ComboBox()
        value.setEditable(True)
        value.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        value.setAccessibleName('SSH option value')
        value.lineEdit().setPlaceholderText('Value')
        row.addWidget(key)
        self.custom_key = QLineEdit()
        self.custom_key.setFixedWidth(200)
        self.custom_key.setPlaceholderText('Custom SSH option')
        self.custom_key.setAccessibleName('Custom SSH option key')
        self.custom_key.hide()
        row.addWidget(self.custom_key)
        row.addWidget(value, 3)
        self.custom_value = QLineEdit()
        self.custom_value.setPlaceholderText('Value')
        self.custom_value.setAccessibleName('SSH option value')
        self.custom_value.hide()
        row.addWidget(self.custom_value, 3)
        switch = QPushButton('No')
        switch.setCheckable(True)
        switch.setFixedWidth(78)
        switch.setAccessibleName('SSH option enabled')
        switch.setStyleSheet('QPushButton { border-radius: 14px; } QPushButton:checked { background: #287eaf; color: white; }')
        row.addWidget(switch)
        row.addStretch()
        container.switch = switch
        notes = QLabel()
        notes.setWordWrap(True)
        notes.setTextFormat(Qt.TextFormat.PlainText)
        notes.setProperty('role', 'muted')
        outer.addWidget(notes)
        container.notes = notes
        self.key, self.value = key, value
        self.advanced = QCheckBox('Advanced mode: allow custom option keys')
        outer.addWidget(self.advanced)
        hint = QLabel('Values use SSH config syntax. Quote paths containing spaces. Support depends on your installed OpenSSH.')
        hint.setWordWrap(True)
        hint.setProperty('role', 'muted')
        outer.addWidget(hint)
        outer.addStretch()

        self._suggested_key = None

        def update_suggestions():
            previous = value.currentText()
            option_name = self.option_name().lower()
            metadata = CATALOG.get(self.option_name().lower(), ('', {}))[1]
            value.blockSignals(True)
            value.clear()
            value.addItems([str(item) for item in metadata.get('values', [])])
            if option_name != self._suggested_key and not self.advanced.isChecked():
                previous = 'yes' if metadata.get('type') == 'boolean' else value.itemText(0)
            self._suggested_key = option_name
            value.setEditText(previous)
            value.blockSignals(False)
            description = metadata.get('description', '') + '\n' + metadata.get('notes', '')
            key.setToolTip(description.strip())
            value.setToolTip(description.strip())
            notes.setText(description.strip() or 'Custom directive. Check support with your installed OpenSSH client.')
            sync_switch()
            self.changed.emit()

        def sync_switch():
            metadata = CATALOG.get(self.option_name().lower(), ('', {}))[1]
            raw = value.currentText()
            try:
                tokens = tokenize('Value ' + raw)[1:]
            except ValueError:
                tokens = []
            simple = len(tokens) == 1 and tokens[0].lower() in ('yes', 'no', 'true', 'false')
            binary = metadata.get('type') == 'boolean' and simple
            advanced = self.advanced.isChecked()
            switch.setVisible(binary and not advanced)
            plain_text = advanced or (not binary and not metadata.get('values'))
            value.setVisible(not binary and not plain_text)
            self.custom_value.setVisible(plain_text)
            if not advanced:
                self.custom_value.blockSignals(True)
                self.custom_value.setText(raw)
                self.custom_value.blockSignals(False)
            switch.blockSignals(True)
            switch.setChecked(simple and tokens[0].lower() in ('yes', 'true'))
            switch.setText('Yes' if switch.isChecked() else 'No')
            switch.blockSignals(False)

        def update_text_value(text):
            if not self.advanced.isChecked():
                value.setEditText(text)
            self.changed.emit()

        self.refresh = update_suggestions
        self.custom_value.textChanged.connect(update_text_value)
        switch.toggled.connect(lambda checked: value.setEditText('yes' if checked else 'no'))
        value.currentTextChanged.connect(sync_switch)
        key.currentTextChanged.connect(update_suggestions)
        self.custom_key.textChanged.connect(update_suggestions)
        self.advanced.toggled.connect(self.toggle_advanced)
        value.currentTextChanged.connect(lambda _text: self.changed.emit())
        update_suggestions()
        if text:
            value.setEditText(text)
        self.changed.emit()
        if name and name.lower() not in CATALOG:
            self.advanced.setChecked(True)

    def focus_input(self):
        (self.custom_key if self.advanced.isChecked() else self.key).setFocus()

    def option_name(self):
        return (self.custom_key.text() if self.advanced.isChecked() else self.key.currentText()).strip()

    def toggle_advanced(self, enabled):
        name = self.key.currentText() if enabled else self.custom_key.text()
        text = self.value.currentText() if enabled else self.custom_value.text()
        target = self.custom_key if enabled else self.key
        target.blockSignals(True)
        if enabled:
            target.setText(name)
            self.custom_value.setText(text)
        else:
            target.setEditText(name)
            self.value.setEditText(text)
        target.blockSignals(False)
        self._suggested_key = name.strip().lower()
        self.key.setVisible(not enabled)
        self.custom_key.setVisible(enabled)
        self.refresh()
        target.setFocus()
        self.changed.emit()

    def validate(self):
        name = self.option_name()
        value = self.custom_value.text() if self.advanced.isChecked() else self.value.currentText()
        if name.lower() not in CATALOG and name.lower() != self.original_key and not self.advanced.isChecked():
            raise ValueError('Select an option from the search results, or enable Advanced for a custom key.')
        validate_connection(SSHConnection('validation', 'example.com', extra_options={name: [value]}))
        return name, value


class OptionOverlay(QWidget):
    def __init__(self, editor, record=None):
        super().__init__(editor.window())
        self.editor, self.record = editor, record
        self.previous_focus = self.window().focusWidget()
        self.setObjectName('optionOverlay')
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setGeometry(self.parentWidget().rect())
        self.parentWidget().installEventFilter(self)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.addStretch()
        self.panel = panel = QFrame()
        panel.setObjectName('optionModal')
        panel.setFixedSize(min(editor.modal_size[0], self.width() - 24), min(editor.modal_size[1], self.height() - 24))
        content = QVBoxLayout(panel)
        content.setContentsMargins(18, 18, 18, 18)
        title = QLabel(editor.modal_title or (f'Edit {editor.item_name}' if record else f'Add {editor.item_name}'))
        title.setObjectName('editorTitle')
        heading = QHBoxLayout()
        heading.addWidget(title)
        heading.addStretch()
        content.addLayout(heading)
        name, value = (record[1].text(), record[2].text()) if record else ('', '')
        self.form = editor.create_form(name, value)
        if hasattr(self.form, 'header_controls'):
            heading.addWidget(self.form.header_controls)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.form)
        scroll.setMinimumHeight(80)
        content.addWidget(scroll)
        self.error = QLabel()
        self.error.setWordWrap(True)
        self.error.setTextFormat(Qt.TextFormat.PlainText)
        self.error.setProperty('role', 'muted')
        content.addWidget(self.error)
        actions = QHBoxLayout()
        if hasattr(self.form, 'copy'):
            actions.addWidget(self.form.copy)
        actions.addStretch()
        self.cancel = QPushButton('Cancel')
        self.cancel.clicked.connect(self.dismiss)
        actions.addWidget(self.cancel)
        self.save = QPushButton('Save Changes' if record else f'Add {editor.item_name}')
        self.save.setProperty('role', 'primary')
        self.save.clicked.connect(self.commit)
        actions.addWidget(self.save)
        content.addLayout(actions)
        layout.addWidget(panel, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addStretch()
        self.form.changed.connect(self.update_validity)
        self.update_validity()
        self.escape = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        self.escape.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.escape.activated.connect(self.dismiss)
        # Keep this modal inside the host window, including keyboard shortcuts.
        self.disabled = [child for child in self.parentWidget().findChildren(QWidget, options=Qt.FindChildOption.FindDirectChildrenOnly)
                         if child is not self and child.isEnabled()]
        self.disabled += [action for action in self.parentWidget().findChildren(QAction) if action.isEnabled()]
        for child in self.disabled:
            child.setEnabled(False)
        self.show()
        self.raise_()
        self.form.focus_input()

    def eventFilter(self, watched, event):
        if watched is self.parentWidget() and event.type() == QEvent.Type.Resize:
            self.setGeometry(watched.rect())
            self.panel.setFixedSize(min(self.editor.modal_size[0], self.width() - 24), min(self.editor.modal_size[1], self.height() - 24))
        return super().eventFilter(watched, event)

    def update_validity(self, *args):
        try:
            self.form.validate()
        except ValueError as error:
            self.save.setEnabled(False)
            self.error.setText(str(error) if self.form.option_name() else '')
        else:
            self.save.setEnabled(True)
            self.error.clear()

    def commit(self):
        try:
            name, value = self.form.validate()
        except ValueError as error:
            self.error.setText(str(error))
            return
        if self.record:
            self.editor.update_row(self.record, name, value)
        else:
            self.editor.add_row(name, value)
        self.editor.toggle.setChecked(True)
        self.dismiss()

    def dismiss(self):
        for child in self.disabled:
            child.setEnabled(True)
        self.parentWidget().removeEventFilter(self)
        self.editor.overlay = None
        self.hide()
        if self.previous_focus:
            self.previous_focus.setFocus()
        self.deleteLater()


class SSHOptionsEditor(QWidget):
    changed = Signal()
    section_name = 'SSH Options'
    item_name = 'SSH Option'
    modal_title = None
    modal_size = (560, 260)

    def __init__(self, options, parent=None):
        super().__init__(parent)
        self.rows = []
        self.overlay = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        header = QHBoxLayout()
        self.toggle = QToolButton()
        self.toggle.setObjectName('groupToggle')
        self.toggle.setFixedSize(18, 18)
        self.toggle.setCheckable(True)
        self.toggle.setChecked(True)
        self.toggle.setArrowType(Qt.ArrowType.DownArrow)
        self.toggle.setAccessibleName(f'Fold or unfold {self.section_name}')
        self.toggle.setToolTip(f'Fold or unfold {self.section_name}')
        header.addWidget(self.toggle)
        title = QLabel(self.section_name)
        title.setProperty('role', 'groupHeading')
        header.addWidget(title)
        header.addStretch()
        self.add_button = QToolButton()
        self.add_button.setText('+')
        self.add_button.setObjectName('addIdentity')
        self.add_button.setProperty('role', 'identityAction')
        self.add_button.setFixedSize(22, 22)
        self.add_button.setAccessibleName(f'Add {self.item_name}')
        self.add_button.setToolTip(f'Add {self.item_name}')
        self.add_button.clicked.connect(lambda: self.open_form())
        header.addWidget(self.add_button)
        layout.addLayout(header)
        self.rows_container = QWidget()
        self.rows_layout = QVBoxLayout(self.rows_container)
        self.rows_layout.setContentsMargins(0, 0, 0, 0)
        self.rows_layout.setSpacing(0)
        layout.addWidget(self.rows_container)
        self.toggle.toggled.connect(self.set_expanded)
        for name, values in options.items():
            for value in values:
                self.add_row(name, value)

    def create_form(self, name, value):
        return OptionForm(name, value)

    def set_expanded(self, expanded):
        self.rows_container.setVisible(expanded)
        self.toggle.setArrowType(Qt.ArrowType.DownArrow if expanded else Qt.ArrowType.RightArrow)

    def open_form(self, record=None):
        if self.overlay is None:
            self.overlay = OptionOverlay(self, record)

    def add_row(self, name, text):
        container = HoverRow()
        row = QHBoxLayout(container)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        key, value = QLabel(), QLabel()
        key.setProperty('role', 'muted')
        key.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse | Qt.TextInteractionFlag.TextSelectableByKeyboard)
        for label in (key, value):
            label.setTextFormat(Qt.TextFormat.PlainText)
        record = (container, key, value)
        remove, info, edit = QToolButton(), QToolButton(), QToolButton()
        remove.setText('−')
        remove.setObjectName('removeIdentity')
        info.setText('ⓘ')
        edit.setText('✎')
        for button, title in ((remove, f'Remove {self.item_name}'), (info, f'{self.item_name} information'), (edit, f'Edit {self.item_name}')):
            button.setAccessibleName(title)
            button.setToolTip(title)
            button.setProperty('role', 'identityAction')
            button.setFixedSize(18 if button is info else 22, 18 if button is info else 22)
            policy = button.sizePolicy()
            policy.setRetainSizeWhenHidden(True)
            button.setSizePolicy(policy)
        remove.clicked.connect(lambda: self.remove_row(record))
        info.clicked.connect(lambda: self.open_form(record))
        edit.clicked.connect(lambda: self.open_form(record))
        row.addWidget(remove)
        row.addWidget(key)
        row.addWidget(value, 1)
        row.addWidget(info)
        row.addWidget(edit)
        container.controls = [remove, info, edit]
        container.update_controls()
        self.rows_layout.addWidget(container)
        self.rows.append(record)
        self.update_row(record, name, text)

    def update_row(self, record, name, text):
        known = CATALOG.get(name.lower())
        record[1].setText(known[0] if known else name)
        record[2].setText(text)
        record[2].setToolTip(text)
        width = max(key.fontMetrics().horizontalAdvance(key.text()) for _, key, _ in self.rows)
        for _, key, _ in self.rows:
            key.setFixedWidth(width + 4)
        self.changed.emit()

    def remove_row(self, record):
        self.rows.remove(record)
        self.rows_layout.removeWidget(record[0])
        record[0].deleteLater()
        self.changed.emit()

    def options(self):
        result = {}
        for _, key, value in self.rows:
            result.setdefault(key.text().strip().lower(), []).append(value.text())
        return result
