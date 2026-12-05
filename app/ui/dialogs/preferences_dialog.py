"""Application preferences and About, in one modeless window."""
from app.ui.combo_box import ComboBox
from PySide6.QtCore import Qt, QSize, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (QDialog, QWidget, QHBoxLayout, QVBoxLayout, QLabel,
    QListWidget, QListWidgetItem, QStackedWidget, QComboBox, QPushButton, QFrame)
from app import APP_NAME, APP_VERSION, APP_BUILD, APP_COPYRIGHT
from app.utils.resources import icon_path

REPOSITORY = 'https://github.com/niravsutariya/SSH-Manager'
COMMANDS = ['ssh alias', 'ssh user@hostname -p port', 'ssh://alias', 'ssh://user@hostname:port']


class PreferencesDialog(QDialog):
    setting_changed = Signal(str, object)

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.setWindowTitle(APP_NAME)
        self.setObjectName('preferencesDialog')
        self.resize(680, 380)
        self.setMinimumSize(660, 370)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)
        self.sidebar = QListWidget()
        self.sidebar.setAccessibleName('Settings sections')
        self.sidebar.setObjectName('preferencesSidebar')
        self.sidebar.setFixedWidth(142)
        self.sidebar.addItems(['General', 'SSH Command'])
        separator = QListWidgetItem()
        separator.setFlags(Qt.ItemFlag.NoItemFlags)
        separator.setSizeHint(QSize(120, 12))
        self.sidebar.addItem(separator)
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setObjectName('preferencesSeparator')
        self.sidebar.setItemWidget(separator, line)
        self.sidebar.addItem('About')
        layout.addWidget(self.sidebar)
        self.pages = QStackedWidget()
        self.pages.setObjectName('glassPanel')
        layout.addWidget(self.pages, 1)
        self.controls = {}
        general = self.page('General')
        self.toggle(general, 'Add SSH Manager in menu bar', 'show_menu_bar', settings)
        self.combo(general, 'Click on the menu bar icon to show', 'menu_bar_action',
                   ['Connection Menu', 'Editor Window'], settings)
        self.toggle(general, 'Start at Login', 'start_at_login', settings)
        general.addStretch()
        command = self.page('SSH Command')
        self.combo(command, 'Default command', 'ssh_command', COMMANDS, settings)
        self.toggle(command, 'Check host availability', 'check_host_availability', settings)
        note = QLabel('Checks SSH ports in the background every minute and on Refresh.\n'
                      'Sidebar dots: green = available, yellow = checking, red = not available.\n'
                      'Gray = proxy host (not checked). Checks do not verify login credentials '
                      'or block Connect.')
        note.setWordWrap(True)
        note.setProperty('role', 'muted')
        command.addWidget(note)
        command.addStretch()
        about = self.page()
        about.addStretch()
        logo = QLabel()
        logo.setPixmap(QPixmap(str(icon_path())).scaled(64, 64, Qt.AspectRatioMode.KeepAspectRatio,
                                                      Qt.TransformationMode.SmoothTransformation))
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        about.addWidget(logo)
        for text, name in [(APP_NAME, 'preferencesTitle'), (f'Version {APP_VERSION} ({APP_BUILD})', '')]:
            label = QLabel(text)
            label.setObjectName(name)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            about.addWidget(label)
        self.link(about, 'Release Notes', REPOSITORY + '/releases')
        self.link(about, 'Licensed under the MIT License', REPOSITORY + '/blob/main/LICENSE')
        copyright = QLabel(APP_COPYRIGHT)
        copyright.setProperty('role', 'muted')
        copyright.setAlignment(Qt.AlignmentFlag.AlignCenter)
        about.addWidget(copyright)
        sponsor = QPushButton('♡  Sponsor SSH Manager')
        sponsor.clicked.connect(parent.show_support)
        about.addWidget(sponsor, alignment=Qt.AlignmentFlag.AlignCenter)
        self.link(about, 'Send Feedback', 'mailto:sutariya_nirav@yahoo.com')
        about.addStretch()
        self.sidebar.currentRowChanged.connect(lambda row: self.pages.setCurrentIndex({0: 0, 1: 1, 3: 2}.get(row, 2)))
        self.sidebar.setCurrentRow(3)

    def page(self, title=''):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)
        if title:
            heading = QLabel(title)
            heading.setObjectName('preferencesTitle')
            layout.addWidget(heading)
            layout.addSpacing(6)
        self.pages.addWidget(widget)
        return layout

    def row(self, layout, text, control):
        row = QHBoxLayout()
        row.setSpacing(12)
        label = QLabel(text)
        label.setWordWrap(True)
        label.setBuddy(control)
        row.addWidget(label, 1)
        row.addWidget(control)
        layout.addLayout(row)
        control.setAccessibleName(text)

    def toggle(self, layout, text, key, settings):
        control = QPushButton()
        control.setCheckable(True)
        control.setChecked(settings[key])
        control.setText('On' if settings[key] else 'Off')
        control.setFixedSize(46, 24)
        control.setProperty('role', 'preferenceToggle')
        control.toggled.connect(lambda checked: control.setText('On' if checked else 'Off'))
        control.toggled.connect(lambda checked: self.setting_changed.emit(key, checked))
        self.controls[key] = control
        self.row(layout, text, control)

    def combo(self, layout, text, key, options, settings):
        control = ComboBox()
        control.addItems(options)
        control.setCurrentText(settings[key])
        control.currentTextChanged.connect(lambda value: self.setting_changed.emit(key, value))
        self.controls[key] = control
        self.row(layout, text, control)

    def link(self, layout, text, url):
        label = QLabel(f'<a href="{url}">{text}</a>')
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        label.linkActivated.connect(lambda target: QDesktopServices.openUrl(QUrl(target)))
        layout.addWidget(label)
