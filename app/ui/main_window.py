from app.ui.glass_menu import GlassMenu as QMenu
from pathlib import Path
from urllib.parse import urlencode, quote
from copy import deepcopy
from PySide6.QtCore import Qt, QSize, QUrl, QTimer
from PySide6.QtGui import QAction, QKeySequence, QDesktopServices, QPixmap, QIcon, QCursor, QColor
from app import APP_NAME, APP_VERSION, APP_DESCRIPTION, APP_AUTHOR
from app.services.logging_service import log_failure
from app.utils.resources import sponsor_qr_path, icon_path
from app.config.ssh_paths import get_settings_file_path
from app.services.settings_service import load_settings, save_settings
from app.services.login_service import set_start_at_login
from app.services.availability_service import AvailabilityMonitor
from app.services.sharing_service import sharing_services
from app.ui.dialogs.preferences_dialog import PreferencesDialog
from PySide6.QtWidgets import (
    QSystemTrayIcon, QDialog, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMainWindow, QMessageBox, QPushButton, QSplitter,
    QVBoxLayout, QWidget, QFileDialog, QGridLayout, QScrollArea, QApplication, QStackedWidget, QStyle, QToolButton,
    QWidgetAction,
)
from app.config.ssh_reader import read_connections, read_connections_snapshot
from app.config.ssh_writer import ConfigChangedError, set_connection_disabled, set_connection_tags
from app.services import tag_service
from app.config.tags import select_tag
from app.ui.tags import TagMenuRow, TagManagerOverlay
from app.services.key_validation_service import validate_private_key_path
from app.config.ssh_writer import delete_connection, save_connection, get_config_edit_error, duplicate_connection
from app.services import group_service
from app.services.legacy_group_service import get_groups_file, load_group_data as load_legacy_groups
from app.services.file_version_service import get_file_hash
from app.services.ssh_service import launch_ssh_terminal, get_effective_ssh_config, format_ssh_command
from app.ui.dialogs.connection_dialog import ConnectionDialog
from app.ui.icon_library import connection_icon
from app.ui.theme import apply_glass_theme
from app.ui.group_details import GroupDetails
from app.ui.connection_sidebar import ConnectionSidebar
from app.services.agent_service import get_agent_status, get_identity_status
from app.services.history_service import record_connection_launch, get_last_launched
from app.services.export_service import export_connections, export_host_config
from app.services.connection_management import import_into_config, rename_managed_connection


class MainWindow(QMainWindow):
    def __init__(self, config_path: Path, groups_path: Path | None = None, read_only: bool = False,
                 require_edit_confirmation: bool = False):
        super().__init__()
        self.config_path = config_path
        self.groups_path = groups_path
        self.history_path = (config_path.with_name(config_path.name + '.history.json')
                             if groups_path is not None else None)
        self.read_only = read_only
        self.edit_authorized = not require_edit_confirmation
        self.edit_error = None
        self.editor = None
        self.connections = []
        self.groups = []
        self.collapsed_groups = set()
        self.selected_group = 'All Connections'
        self.setWindowTitle(APP_NAME)
        self.settings_path = (config_path.with_name(config_path.name + '.settings.json')
                              if groups_path is not None else get_settings_file_path())
        self.settings = load_settings(self.settings_path)
        self.preferences = None
        self.tray = QSystemTrayIcon(QIcon(str(icon_path())), self)
        self.tray.setToolTip(APP_NAME)
        self.tray_menu = QMenu(self)
        self.tray_menu.aboutToShow.connect(self.populate_tray_menu)
        self.tray.activated.connect(self.activate_tray)
        self.apply_tray_settings()
        self.resize(1180, 740)
        self.setMinimumSize(900, 580)
        root = QWidget()
        root.setObjectName('glassRoot')
        layout = QVBoxLayout(root)
        layout.setContentsMargins(24, 22, 24, 12)
        layout.setSpacing(14)
        self.action_bar = QWidget()
        self.action_bar.setObjectName('glassActionBar')
        header = QHBoxLayout(self.action_bar)
        header.setContentsMargins(14, 10, 14, 10)
        header.setSpacing(8)
        title = QLabel('SSH Manager')
        title.setObjectName('toolbarTitle')
        header.addWidget(title)
        header.addSpacing(12)
        self.new_button = QPushButton('+ New')
        self.new_button.setProperty('role', 'primary')
        self.new_button.setAccessibleName('Create host or group')
        self.new_button.setToolTip('Create a new host or group')
        new_menu = QMenu(self.new_button)
        self.new_host_action = new_menu.addAction('New Host', self.add_connection)
        self.add_group_button = new_menu.addAction('New Group', self.add_group)
        self.new_button.setMenu(new_menu)
        header.addWidget(self.new_button)
        self.import_button = QPushButton('Import')
        self.import_button.clicked.connect(self.import_connection_list)
        self.export_button = QPushButton('Export')
        self.export_button.clicked.connect(self.export_connection_list)
        header.addWidget(self.import_button)
        header.addWidget(self.export_button)
        self.refresh_button = QPushButton('Refresh')
        self.refresh_button.clicked.connect(self.reload)
        header.addWidget(self.refresh_button)
        header.addStretch()
        self.search_input = QLineEdit()
        self.search_input.setObjectName('toolbarSearch')
        self.search_input.setAccessibleName('Search connections')
        self.search_input.setPlaceholderText('Search connections…')
        self.search_input.setToolTip('Search by alias, hostname, or username in the selected group')
        self.search_input.setClearButtonEnabled(True)
        self.search_input.setMinimumWidth(210)
        self.search_input.setMaximumWidth(360)
        self.search_input.textChanged.connect(self.filter_connections)
        header.addWidget(self.search_input, 1)
        self.sponsor_button = QPushButton('♡ Sponsor')
        self.sponsor_button.setAccessibleName('Sponsor SSH Manager')
        self.sponsor_button.setToolTip('Support this free, open-source project')
        self.sponsor_button.clicked.connect(self.show_support)
        header.addWidget(self.sponsor_button)
        layout.addWidget(self.action_bar)
        self.safety_label = QLabel()
        self.safety_label.setObjectName('safetyNotice')
        self.safety_label.setWordWrap(True)
        self.safety_label.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.safety_label)
        self.migration_label = QLabel()
        self.migration_label.setWordWrap(True)
        self.migration_label.setProperty('role', 'muted')
        layout.addWidget(self.migration_label)
        splitter = QSplitter()
        splitter.setHandleWidth(14)
        layout.addWidget(splitter, 1)
        self.setCentralWidget(root)

        left = QWidget()
        left.setObjectName('glassPanel')
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(6, 6, 6, 6)
        left_layout.setSpacing(4)
        groups_label = QLabel('Groups')
        groups_label.setProperty('role', 'section')
        groups_label.setContentsMargins(6, 0, 0, 0)
        left_layout.addWidget(groups_label)
        splitter.addWidget(left)
        self.sidebar = left
        self.connection_list = ConnectionSidebar()
        self.connection_list.move_requested.connect(self.move_sidebar_item)
        self.connection_list.tag_color = lambda name: tag_service.tag_color(name, self.settings)
        self.tag_manager = None
        self.connection_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.connection_list.customContextMenuRequested.connect(self.show_connection_menu)
        self.connection_list.setObjectName('compactConnections')
        self.connection_list.setIconSize(QSize(16, 16))
        self.connection_list.currentItemChanged.connect(self.show_details)
        self.connection_list.itemDoubleClicked.connect(self.edit_connection)
        left_layout.addWidget(self.connection_list, 1)
        self.empty_label = QLabel('No connections. Add one to get started.')
        self.empty_label.setWordWrap(True)
        left_layout.addWidget(self.empty_label)

        right = QWidget()
        right.setObjectName('glassPanel')
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(18, 18, 18, 18)
        right_layout.setSpacing(12)
        section = QLabel('DETAILS')
        section.setProperty('role', 'section')
        right_layout.addWidget(section)
        self.detail_title = QLabel('Your workspace')
        self.detail_title.setObjectName('detailTitle')
        self.detail_title.setTextFormat(Qt.TextFormat.PlainText)
        self.detail_title.setWordWrap(True)
        right_layout.addWidget(self.detail_title)
        self.detail_label = QLabel('Select a connection to view details.')
        self.detail_label.setTextFormat(Qt.TextFormat.PlainText)
        self.detail_label.setWordWrap(True)
        self.detail_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        right_layout.addWidget(self.detail_label)
        self.identity_status_label = QLabel()
        self.identity_status_label.setProperty('role', 'muted')
        self.identity_status_label.setTextFormat(Qt.TextFormat.PlainText)
        self.identity_status_label.setWordWrap(True)
        right_layout.addWidget(self.identity_status_label)
        self.last_connected_label = QLabel('Never launched')
        self.last_connected_label.setProperty('role', 'muted')
        self.last_connected_label.setWordWrap(True)
        right_layout.addWidget(self.last_connected_label)
        right_layout.addStretch()
        self.edit_button = QPushButton('Edit')
        self.edit_button.clicked.connect(self.edit_connection)
        self.delete_button = QAction('Delete')
        self.delete_button.setProperty('role', 'danger')
        self.delete_button.triggered.connect(self.remove_connection)
        self.connect_button = QAction('Connect')
        self.connect_button.setProperty('role', 'primary')
        self.connect_button.triggered.connect(self.connect_ssh)
        self.copy_command_button = QAction('Copy Command')
        self.copy_command_button.triggered.connect(self.copy_ssh_command)
        self.validate_button = QAction('Validate Config')
        self.validate_button.triggered.connect(self.validate_ssh_config)
        self.validate_button.setToolTip('Evaluates the config without opening an SSH session. Match exec may run local commands.')
        self.duplicate_button = QAction('Duplicate')
        self.duplicate_button.triggered.connect(self.duplicate_connection)
        self.disable_button = QAction('Disable')
        self.disable_button.triggered.connect(self.toggle_connection_disabled)
        self.rename_button = QAction('Rename')
        self.rename_button.triggered.connect(self.rename_connection)
        self.agent_button = QAction('SSH Agent Status')
        self.agent_button.triggered.connect(self.show_agent_status)
        self.edit_button.hide()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(right)
        self.detail_stack = QStackedWidget()
        self.detail_stack.addWidget(scroll)
        self.group_details = GroupDetails()
        self.group_details.connection_selected.connect(self.select_connection)
        self.group_details.rename_requested.connect(self.rename_group_inline)
        self.group_details.add_requested.connect(self.add_connection)
        self.group_scroll = QScrollArea()
        self.group_scroll.setWidgetResizable(True)
        self.group_scroll.setWidget(self.group_details)
        self.detail_stack.addWidget(self.group_scroll)
        detail_container = QWidget()
        detail_layout = QVBoxLayout(detail_container)
        detail_layout.setContentsMargins(0, 0, 0, 0)
        detail_layout.addWidget(self.detail_stack)
        splitter.addWidget(detail_container)
        splitter.setChildrenCollapsible(False)
        splitter.setSizes([280, 800])
        self.setup_menus()
        hints = QApplication.instance().styleHints()
        apply_glass_theme(self, hints.colorScheme())
        hints.colorSchemeChanged.connect(self.update_appearance)
        self.availability_monitor = AvailabilityMonitor(self)
        self.availability_monitor.changed.connect(self.connection_list.set_availability)
        self.availability_monitor.changed.connect(self.group_details.set_availability)
        self.refresh_data()

    def show_connection_menu(self, position):
        item = self.connection_list.itemAt(position)
        if item is None:
            return
        connection = item.data(Qt.ItemDataRole.UserRole)
        if connection is None:
            return
        alias = connection.alias
        self.connection_list.setCurrentItem(item)
        # Selection may be cancelled by the unsaved-changes prompt.
        selected = self.current_connection()
        if selected is None or selected.alias != alias:
            return
        menu = QMenu(self)
        menu.addActions([self.connect_button, self.copy_command_button, self.validate_button,
                         self.agent_button])
        menu.addSeparator()
        menu.addActions([self.duplicate_button, self.disable_button, self.delete_button])
        menu.addSeparator()
        catalog = tag_service.all_tags(self.settings)
        tags_row = TagMenuRow([(name, catalog[name]) for name in tag_service.favorite_tags(self.settings)],
                              connection.tags, enabled=self.edit_error is None and not connection.disabled)
        tags_row.toggled.connect(lambda name: (menu.close(), self.toggle_tag(alias, name)))
        tags_row.manage.connect(lambda: (menu.close(), self.open_tag_manager(alias)))
        tags_action = QWidgetAction(menu)
        tags_action.setText('Tags')
        tags_action.setDefaultWidget(tags_row)
        menu.addAction(tags_action)
        menu.addSeparator()
        share_menu = QMenu('Share', menu)
        share_menu.aboutToShow.connect(lambda: self.populate_share_menu(share_menu))
        share_menu.setEnabled(self.editor is None or not self.editor.is_dirty())
        menu.addMenu(share_menu)
        menu.exec(self.connection_list.viewport().mapToGlobal(position))
        menu.deleteLater()

    def update_appearance(self, scheme):
        apply_glass_theme(self, scheme)

    def setup_menus(self):
        self.find_action = QAction('Search Connections', self)
        self.find_action.setShortcut(QKeySequence.StandardKey.Find)
        self.find_action.triggered.connect(self.focus_search)
        self.addAction(self.find_action)
        file_menu = QMenu('&File', self)
        self.menuBar().addMenu(file_menu)
        self.save_action = file_menu.addAction('Save Connection', self.save_current_editor)
        self.save_action.setShortcut(QKeySequence.StandardKey.Save)
        self.save_action.setEnabled(False)
        self.import_action = QAction('Import Connections…', self)
        self.import_action.setShortcut(QKeySequence.StandardKey.Open)
        self.import_action.triggered.connect(self.import_connection_list)
        file_menu.addAction(self.import_action)
        export_action = QAction('Export Connections…', self)
        export_action.setShortcut(QKeySequence.StandardKey.SaveAs)
        export_action.triggered.connect(self.export_connection_list)
        file_menu.addAction(export_action)
        self.migrate_action = file_menu.addAction('Migrate Legacy Groups…', self.migrate_groups)
        file_menu.addSeparator()
        self.rename_group_action = file_menu.addAction('Rename Selected Group…', self.rename_selected_group)
        self.delete_group_button = file_menu.addAction('Delete Selected Group…', self.remove_selected_group)
        file_menu.addSeparator()
        quit_action = QAction('Quit', self)
        quit_action.setMenuRole(QAction.MenuRole.QuitRole)
        quit_action.setShortcut(QKeySequence.StandardKey.Quit)
        quit_action.triggered.connect(self.close)
        file_menu.addAction(quit_action)
        help_menu = QMenu('&Help', self)
        self.menuBar().addMenu(help_menu)
        about_action = QAction(f'About {APP_NAME}', self)
        about_action.setMenuRole(QAction.MenuRole.AboutRole)
        about_action.triggered.connect(self.show_about)
        help_menu.addAction(about_action)
        help_menu.addAction('Sponsor / Contribute…', self.show_support)

    def show_support(self):
        dialog = QMessageBox(self)
        dialog.setWindowTitle('Support SSH Manager')
        qr = QPixmap(str(sponsor_qr_path()))
        if not qr.isNull():
            dialog.setIconPixmap(qr.scaled(240, 240, Qt.AspectRatioMode.KeepAspectRatio,
                                           Qt.TransformationMode.SmoothTransformation))
        dialog.setText('Help keep SSH Manager free and open source.')
        dialog.setInformativeText(
            'Maintained by Nirav Sutariya. Sponsorship supports ongoing development, '
            'macOS and Windows testing, and release maintenance.\n\n'
            'Everyone can contribute: report a bug, improve documentation, test a build, '
            'or submit a fix. Small contributions make a difference.\n\n'
            'Scan the QR code for Buy Me a Coffee, or support the project through GitHub Sponsors.')
        sponsor = dialog.addButton('Buy me a coffee', QMessageBox.ButtonRole.ActionRole)
        github_sponsor = dialog.addButton('GitHub Sponsors', QMessageBox.ButtonRole.ActionRole)
        contribute = dialog.addButton('Contribute', QMessageBox.ButtonRole.ActionRole)
        dialog.addButton(QMessageBox.StandardButton.Close)
        dialog.exec()
        if dialog.clickedButton() is sponsor:
            url = 'https://buymeacoffee.com/niravsutariya'
        elif dialog.clickedButton() is github_sponsor:
            url = 'https://github.com/sponsors/niravsutariya'
        elif dialog.clickedButton() is contribute:
            url = 'https://github.com/niravsutariya/SSH-Manager/blob/main/CONTRIBUTING.md'
        else:
            return
        if not QDesktopServices.openUrl(QUrl(url)):
            QMessageBox.warning(self, 'Unable to open browser', f'Open this link in your browser:\n{url}')

    def focus_search(self):
        if self.search_input.isEnabled():
            self.search_input.setFocus()
            self.search_input.selectAll()

    def show_about(self):
        if self.preferences is None:
            self.preferences = PreferencesDialog(self.settings, self)
            self.preferences.setting_changed.connect(self.change_setting)
        self.preferences.sidebar.setCurrentRow(3)
        self.preferences.show()
        self.preferences.raise_()
        self.preferences.activateWindow()

    def change_setting(self, key, value):
        previous = self.settings[key]
        try:
            if key == 'start_at_login':
                set_start_at_login(value)
            updated = self.settings | {key: value}
            save_settings(self.settings_path, updated)
            self.settings = updated
            self.apply_tray_settings()
            if key == 'check_host_availability':
                self.start_availability_checks()
        except (OSError, ValueError, RuntimeError) as error:
            if key == 'start_at_login':
                try:
                    set_start_at_login(previous)
                except (OSError, RuntimeError):
                    pass
            control = self.preferences.controls[key]
            control.blockSignals(True)
            if isinstance(control, QPushButton):
                control.setChecked(previous)
                control.setText('On' if previous else 'Off')
            else:
                control.setCurrentText(previous)
            control.blockSignals(False)
            self.report_error('Unable to save preference', error)

    def apply_tray_settings(self):
        self.tray.setContextMenu(self.tray_menu if self.settings['menu_bar_action'] == 'Connection Menu' else None)
        self.tray.setVisible(self.settings['show_menu_bar'])

    def show_editor_window(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def activate_tray(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            if self.settings['menu_bar_action'] == 'Editor Window':
                self.show_editor_window()
            elif not self.tray_menu.isVisible():
                self.tray_menu.popup(QCursor.pos())

    def populate_tray_menu(self):
        self.tray_menu.clear()
        for connection in self.connections:
            action = self.tray_menu.addAction(connection.alias)
            action.setEnabled(not connection.disabled)
            action.triggered.connect(lambda checked=False, host=connection: self.open_terminal(host))
        if not self.connections:
            self.tray_menu.addAction('No connections').setEnabled(False)
        self.tray_menu.addSeparator()
        self.tray_menu.addAction('Editor Window', self.show_editor_window)
        self.tray_menu.addAction('About SSH Manager', self.show_about)
        self.tray_menu.addAction('Quit', self.close)

    def current_connection(self):
        item = self.connection_list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def start_availability_checks(self):
        self.connection_list.availability.clear()
        for _, (alias, _) in self.group_details.cards:
            self.group_details.set_availability(alias, None, '')
        for row in range(self.connection_list.count()):
            self.connection_list.decorate_availability(self.connection_list.item(row))
        self.availability_monitor.configure(
            self.connections, self.config_path, self.settings['check_host_availability'])

    def refresh_data(self):
        if self.editor is not None and not self.editor.is_dirty():
            self.close_editor(reload=False)
        connections, config_hash = read_connections_snapshot(self.config_path)
        data = group_service.load_group_data(self.config_path)
        if get_file_hash(self.config_path) != config_hash:
            raise ConfigChangedError('SSH config changed while loading. Refresh to load a consistent snapshot.')
        self.edit_error = ('Read-only mode: SSH config editing is disabled.' if self.read_only
                           else get_config_edit_error(self.config_path))
        self.new_button.setEnabled(self.edit_error is None)
        self.new_host_action.setEnabled(self.edit_error is None)
        self.import_button.setEnabled(self.edit_error is None)
        self.import_action.setEnabled(self.edit_error is None)
        self.add_group_button.setEnabled(self.edit_error is None)
        self.migrate_action.setEnabled(self.edit_error is None)
        self.safety_label.setText(self.edit_error or '')
        self.safety_label.setVisible(self.edit_error is not None)
        for connection in connections:
            connection.group = data['assignments'].get(connection.alias, 'Ungrouped')
        self.config_hash = config_hash
        connections.sort(key=lambda c: data['host_order'].get(c.alias, float('inf')))
        self.connections = connections
        self.groups = data['groups']
        legacy_path = self.groups_path if self.groups_path is not None else get_groups_file()
        migration_notice = ''
        if legacy_path.is_file() and not data['legacy_migrated']:
            try:
                legacy = load_legacy_groups(legacy_path)
                pending = (not set(legacy['groups']).issubset(self.groups) or
                           any(data['assignments'].get(alias) != group for alias, group in legacy['assignments'].items()))
                if pending:
                    migration_notice = 'Legacy groups found. Use File → Migrate Legacy Groups to copy them into SSH config comments.'
            except (OSError, ValueError):
                migration_notice = 'Legacy groups could not be read. Use File → Migrate Legacy Groups for details.'
        self.migration_label.setText(migration_notice)
        self.migration_label.setVisible(bool(migration_notice))
        if self.selected_group not in ['All Connections', *self.groups]:
            self.selected_group = 'All Connections'
        self.filter_connections()
        self.start_availability_checks()
        self.statusBar().showMessage(f'{len(connections)} connections · System appearance')

    def reload(self):
        try:
            self.refresh_data()
        except (OSError, ValueError, RuntimeError) as error:
            self.report_error('Unable to reload', error)

    def authorize_config_edit(self):
        if self.read_only or self.edit_error:
            return False
        if self.edit_authorized:
            return True
        answer = QMessageBox.question(
            self, 'Allow SSH configuration changes?',
            'Allow SSH Manager to edit your SSH configuration during this session?\n\n'
            f'{self.config_path}\n\n'
            'Changes affect other SSH tools. A backup is created before each existing-file change. '
            'Imports may partially complete. You can cancel to keep browsing.',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        self.edit_authorized = answer == QMessageBox.StandardButton.Yes
        return self.edit_authorized

    def report_error(self, title, error):
        if isinstance(error, ConfigChangedError):
            QMessageBox.warning(self, "SSH Config Changed", str(error))
            self.reload()
            return
        if isinstance(error, BaseException):
            log_failure(title, error)
        if isinstance(error, PermissionError):
            QMessageBox.critical(self, 'File access denied',
                'The operating system denied file access. Check that your account can read and write '
                'the SSH config and its containing folder, and the application data folder. '
                'If macOS requests file access, allow it in System Settings > Privacy & Security. '
                'Then retry the operation.\n\n' + str(error))
            return
        QMessageBox.critical(self, title, str(error))

    def filter_connections(self):
        selected = self.current_connection()
        alias = selected.alias if selected else None
        query = self.search_input.text().casefold().strip()
        self.connection_list.moves_enabled = self.edit_error is None and not query and self.editor is None
        self.connection_list.blockSignals(True)
        self.connection_list.clear()
        visible = 0
        for group in [*self.groups, 'Ungrouped']:
            matches = [c for c in self.connections if c.group == group and
                       query in ' '.join((c.alias, c.hostname, c.username, group, *c.tags)).casefold()]
            if group != 'Ungrouped' and (matches or not query):
                heading = QListWidgetItem()
                heading.setData(Qt.ItemDataRole.UserRole + 1, group)
                heading.setSizeHint(QSize(0, 32))
                self.connection_list.addItem(heading)
                if alias is None and group == self.selected_group:
                    self.connection_list.setCurrentItem(heading)
                header = QWidget()
                header_layout = QHBoxLayout(header)
                header_layout.setContentsMargins(5, 0, 4, 0)
                label = QLabel(group)
                label.setTextFormat(Qt.TextFormat.PlainText)
                label.setProperty('role', 'groupHeading')
                label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
                header_layout.addWidget(label, 1)
                toggle = QToolButton()
                toggle.setObjectName('groupToggle')
                toggle.setFixedSize(18, 18)
                toggle.setCursor(Qt.CursorShape.PointingHandCursor)
                toggle.setCheckable(True)
                toggle.setChecked(group not in self.collapsed_groups)
                self.update_group_toggle(toggle, group)
                toggle.clicked.connect(lambda expanded, name=group, button=toggle:
                                       self.toggle_sidebar_group(name, button))
                header_layout.addWidget(toggle, 0, Qt.AlignmentFlag.AlignVCenter)
                self.connection_list.setItemWidget(heading, header)
            for connection in matches:
                item = QListWidgetItem(connection_icon(connection.icon), connection.alias)
                item.setToolTip(f'{connection.alias}\n{connection.username}@{connection.hostname}'
                                + ('\nDisabled — enable from the host menu.' if connection.disabled else ''))
                if connection.disabled:
                    item.setForeground(QColor('#88929f'))
                item.setData(Qt.ItemDataRole.UserRole, connection)
                item.setData(Qt.ItemDataRole.UserRole + 1, group)
                self.connection_list.decorate_availability(item)
                self.connection_list.addItem(item)
                item.setHidden(group in self.collapsed_groups)
                visible += 1
                if connection.alias == alias:
                    self.connection_list.setCurrentItem(item)
        self.connection_list.blockSignals(False)
        self.empty_label.setVisible(visible == 0)
        self.empty_label.setText('No matching connections.' if query else 'Add a connection to get started.')
        self.show_details()

    def update_group_toggle(self, button, group):
        expanded = group not in self.collapsed_groups
        button.setChecked(expanded)
        button.setArrowType(Qt.ArrowType.DownArrow if expanded else Qt.ArrowType.RightArrow)
        action = f"{'Collapse' if expanded else 'Expand'} {group}"
        button.setToolTip(action)
        button.setAccessibleName(action)

    def toggle_sidebar_group(self, group, button):
        if group in self.collapsed_groups:
            self.collapsed_groups.remove(group)
        else:
            self.collapsed_groups.add(group)
        for row in range(self.connection_list.count()):
            item = self.connection_list.item(row)
            if (item.data(Qt.ItemDataRole.UserRole) is not None and
                    item.data(Qt.ItemDataRole.UserRole + 1) == group):
                item.setHidden(group in self.collapsed_groups)
        self.update_group_toggle(button, group)

    def move_sidebar_item(self, source, target, after):
        if (self.editor is not None and self.editor.is_dirty()) or self.search_input.text().strip() or not self.authorize_config_edit():
            return
        try:
            if source[0] == 'group':
                destination = target[1] if target and target[0] == 'group' else target[2] if target else None
                if destination == source[1]:
                    return
                if destination == 'Ungrouped':
                    destination = None
                if after and destination in self.groups:
                    index = self.groups.index(destination) + 1
                    destination = self.groups[index] if index < len(self.groups) else None
                group_service.reorder_group(source[1], destination, self.config_path, expected_hash=self.config_hash)
                self.selected_group = source[1]
            else:
                alias = source[1]
                if target and target[0] == 'host' and target[1] == alias:
                    return
                group = target[1] if target and target[0] == 'group' else target[2] if target else 'Ungrouped'
                before = target[1] if target and target[0] == 'host' else None
                if after and before:
                    members = [c.alias for c in self.connections if c.group == group and c.alias != alias]
                    index = members.index(before) + 1
                    before = members[index] if index < len(members) else None
                group_service.move_connection(alias, group, before, self.config_path, expected_hash=self.config_hash)
            self.refresh_data()
        except (OSError, ValueError, RuntimeError) as error:
            self.report_error('Unable to move sidebar item', error)

    def show_details(self, *args):
        connection = self.current_connection()
        same_editor = (self.editor is not None and self.editing_existing is not None and connection
                       and connection.alias == self.editing_existing.alias)
        if self.editor is not None and not same_editor:
            target = self.connection_list.currentItem()
            target_alias = connection.alias if connection else None
            target_group = target.data(Qt.ItemDataRole.UserRole + 1) if target else None
            if not self.leave_editor():
                if self.editing_existing:
                    self.connection_list.blockSignals(True)
                    for row in range(self.connection_list.count()):
                        record = self.connection_list.item(row).data(Qt.ItemDataRole.UserRole)
                        if record and record.alias == self.editing_existing.alias:
                            self.connection_list.setCurrentRow(row)
                            break
                    self.connection_list.blockSignals(False)
                return
            self.connection_list.blockSignals(True)
            for row in range(self.connection_list.count()):
                candidate = self.connection_list.item(row)
                record = candidate.data(Qt.ItemDataRole.UserRole)
                if ((record and record.alias == target_alias) or
                    (not record and target_alias is None and candidate.data(Qt.ItemDataRole.UserRole + 1) == target_group)):
                    self.connection_list.setCurrentRow(row)
                    break
            self.connection_list.blockSignals(False)
        item = self.connection_list.currentItem()
        if item:
            self.selected_group = item.data(Qt.ItemDataRole.UserRole + 1) or 'Ungrouped'
        can_manage_group = self.selected_group in self.groups and self.edit_error is None
        self.delete_group_button.setEnabled(can_manage_group)
        self.rename_group_action.setEnabled(can_manage_group)
        connection = self.current_connection()
        active = connection is not None and not connection.disabled
        self.disable_button.setText("Enable" if connection and connection.disabled else "Disable")
        self.disable_button.setEnabled(connection is not None and self.edit_error is None)
        self.edit_button.setEnabled(active and self.edit_error is None)
        self.delete_button.setEnabled(active and self.edit_error is None)
        self.duplicate_button.setEnabled(active and self.edit_error is None)
        self.rename_button.setEnabled(active and self.edit_error is None)
        self.validate_button.setEnabled(active)
        self.connect_button.setEnabled(active)
        self.copy_command_button.setEnabled(active)
        if self.editor is None:
            if item and connection is None and self.selected_group in self.groups:
                self.group_details.set_group(self.selected_group,
                    [c for c in self.connections if c.group == self.selected_group], can_manage_group,
                    self.connection_list.availability)
                self.detail_stack.setCurrentWidget(self.group_scroll)
            else:
                self.detail_stack.setCurrentIndex(0)
        if connection is None:
            self.detail_title.setText('Your workspace')
            self.detail_label.setText('Select a connection to view details.')
            self.last_connected_label.setText('Never launched')
            self.identity_status_label.clear()
            return
        self.detail_title.setText(connection.alias)
        self.identity_status_label.setText('\n'.join([get_identity_status(connection.identity_file),
            *validate_private_key_path(connection.identity_file)]))
        try:
            timestamp = get_last_launched(connection.alias, self.history_path)
            self.last_connected_label.setText(f'Last launched (UTC): {timestamp}' if timestamp else 'Never launched')
        except (OSError, ValueError, RuntimeError) as error:
            self.last_connected_label.setText(f'History unavailable: {error}')
        self.detail_label.setText(
            ('Disabled — enable this host from its right-click menu.\n\n' if connection.disabled else '') +
            f'Host: {connection.hostname or "Inherited / alias"}'
            f'\nUser: {connection.username or "Default"}\nPort: {connection.port}'
            f'\nKey: {connection.identity_file or "Default"}'
            + (f'\nGroup: {connection.group}' if connection.group != 'Ungrouped' else '')
            + (f'\nTag: {connection.tags[0]}' if connection.tags else '') +
            '\n\nValues shown are from this Host block; SSH defaults may also apply.')
        if not connection.disabled and self.edit_error is None and self.editor is None:
            self.open_connection_dialog(connection)
        if self.editor is not None:
            self.editor_dirty_changed(self.editor.is_dirty())

    def toggle_connection_disabled(self):
        connection = self.current_connection()
        if connection is None or not self.authorize_config_edit() or not self.leave_editor():
            return
        try:
            set_connection_disabled(connection.alias, not connection.disabled,
                                    self.config_path, expected_hash=self.config_hash)
            self.reload()
            self.select_connection(connection.alias)
        except (OSError, ValueError, RuntimeError) as error:
            self.report_error('Unable to change host state', error)

    def toggle_tag(self, alias, name):
        """Set or clear the host's single tag; returns True when the SSH config was updated."""
        connection = next((c for c in self.connections if c.alias == alias), None)
        if connection is None or not self.authorize_config_edit() or not self.leave_editor():
            return False
        tags = select_tag(connection.tags, name)
        try:
            set_connection_tags(alias, tags, self.config_path, expected_hash=self.config_hash)
            self.refresh_data()
        except (OSError, ValueError, RuntimeError) as error:
            self.report_error('Unable to update tags', error)
            return False
        return True

    def open_tag_manager(self, alias):
        if self.tag_manager is None:
            self.tag_manager = TagManagerOverlay(self, self, alias)

    def tag_manager_closed(self, overlay):
        self.tag_manager = None
        self.reload()  # Restore enabled states that the modal suspended.

    def tags_for(self, alias):
        return next((c.tags for c in self.connections if c.alias == alias), [])

    def apply_tag_changes(self, alias, settings, tags):
        """Save the tag manager's draft; returns an error message, or None on success."""
        if settings != self.settings:
            try:
                save_settings(self.settings_path, settings)
            except (OSError, ValueError) as error:
                return f'Unable to save tags: {error}'
            self.settings = settings
            self.connection_list.viewport().update()
        if tags == self.tags_for(alias):
            return None
        if not self.authorize_config_edit() or not self.leave_editor():
            return 'Tag changes to this host were not saved.'
        try:
            set_connection_tags(alias, tags, self.config_path, expected_hash=self.config_hash)
        except ConfigChangedError as error:
            return f'{error} Cancel, then reopen Tags to try again.'
        except (OSError, ValueError, RuntimeError) as error:
            log_failure('Unable to update tags', error)
            return f'Unable to update tags: {error}'
        return None

    def connect_ssh(self):
        self.open_terminal()

    def validate_ssh_config(self):
        connection = self.current_connection()
        if connection is None or connection.disabled:
            return
        try:
            settings = get_effective_ssh_config(connection.alias, self.config_path)
            identities = '\n'.join(settings.get('identityfile', [])) or 'OpenSSH defaults / ssh-agent'
            QMessageBox.information(self, 'SSH Configuration Valid',
                f"Alias: {connection.alias}\n\n"
                f"Hostname: {settings.get('hostname', ['Not configured'])[0]}\n"
                f"Username: {settings.get('user', ['Not configured'])[0]}\n"
                f"Port: {settings.get('port', ['22'])[0]}\nIdentity files:\n{identities}\n\n"
                'OpenSSH successfully evaluated this configuration.\n'
                'This does not test server reachability or authentication.')
        except (OSError, ValueError, RuntimeError) as error:
            self.report_error('SSH Configuration Error', error)

    def populate_share_menu(self, menu):
        menu.clear()
        menu.addAction('Copy to Clipboard', self.copy_host_config)
        connection = self.current_connection()
        if connection is None:
            return
        try:
            text = export_host_config(connection.alias, self.config_path)
            services = sharing_services(text)
        except Exception as error:
            log_failure('Unable to discover sharing apps', error)
            services = []
        menu.addSeparator()
        if services:
            for title, service in services:
                menu.addAction(title, lambda checked=False, target=service, body=text:
                               self.open_native_share(target, body))
        else:
            menu.addAction('Mail', lambda: self.share_host_config('email'))
            menu.addAction('Messages', lambda: self.share_host_config('messages'))

    def open_native_share(self, service, text):
        # Retain the service while its composer is open, and close the Qt menu first.
        self.active_share_service = service
        def open_composer():
            try:
                service.performWithItems_([text])
            except Exception as error:
                self.report_error('Unable to open sharing app', error)
        QTimer.singleShot(0, open_composer)

    def copy_host_config(self):
        connection = self.current_connection()
        if connection is None or (self.editor is not None and self.editor.is_dirty()):
            return
        try:
            text = export_host_config(connection.alias, self.config_path)
            QApplication.clipboard().setText(text)
            self.statusBar().showMessage('Host config copied with export date and time in IST.')
        except (OSError, ValueError, RuntimeError) as error:
            self.report_error('Unable to copy host config', error)

    def share_host_config(self, destination):
        connection = self.current_connection()
        if connection is None or (self.editor is not None and self.editor.is_dirty()):
            return
        try:
            text = export_host_config(connection.alias, self.config_path)
            if destination == 'email':
                url = QUrl('mailto:?' + urlencode({
                    'subject': f'SSH Manager — {connection.alias}', 'body': text,
                }, quote_via=quote))
                status = 'Email draft opened. Choose a recipient and review before sending.'
            else:
                # Messaging apps do not consistently support prefilled SMS bodies.
                QApplication.clipboard().setText(text)
                url = QUrl('sms:')
                status = 'Host config copied. Choose a conversation in Messages and paste to share.'
            if not QDesktopServices.openUrl(url):
                QApplication.clipboard().setText(text)
                QMessageBox.information(self, 'Host config copied',
                    'No compatible app could be opened. The host config is on your clipboard; '
                    'paste it into your preferred email or messaging app.')
                return
            self.statusBar().showMessage(status)
        except (OSError, ValueError, RuntimeError) as error:
            self.report_error('Unable to share host config', error)

    def copy_ssh_command(self):
        connection = self.current_connection()
        if connection is None or connection.disabled:
            return
        try:
            command = format_ssh_command(connection, self.config_path, self.settings['ssh_command'])
            QApplication.clipboard().setText(command)
            self.statusBar().showMessage('SSH command copied.')
        except (OSError, ValueError, RuntimeError) as error:
            self.report_error('Unable to copy SSH command', error)

    def open_terminal(self, connection=None):
        connection = connection or self.current_connection()
        if connection is None or connection.disabled:
            return
        try:
            launch_ssh_terminal(connection, self.config_path,
                                command_format=self.settings['ssh_command'])
            self.statusBar().showMessage('Terminal opened. Authentication and results appear there.')
        except (OSError, ValueError, RuntimeError) as error:
            self.report_error('SSH Connection Error', error)
            return
        try:
            record_connection_launch(connection.alias, self.history_path)
        except (OSError, ValueError, RuntimeError) as error:
            self.report_error('Terminal opened, but history could not be saved', error)
        self.show_details()

    def show_agent_status(self):
        status = get_agent_status()
        QMessageBox.information(self, 'SSH Agent Status', status['message'])

    def duplicate_connection(self):
        connection = self.current_connection()
        if connection is None or self.edit_error:
            return
        duplicate = deepcopy(connection)
        aliases = {c.alias.casefold() for c in self.connections}
        duplicate.alias = connection.alias + '-copy'
        suffix = 2
        while duplicate.alias.casefold() in aliases:
            duplicate.alias = f'{connection.alias}-copy-{suffix}'
            suffix += 1
        self.open_connection_dialog(duplicate, duplicate=True, source_alias=connection.alias)

    def rename_connection(self):
        connection = self.current_connection()
        if connection is None or self.edit_error:
            return
        if not self.authorize_config_edit():
            return
        name, accepted = QInputDialog.getText(self, 'Rename Connection',
            'New alias (references in other SSH options are not renamed):', text=connection.alias)
        if not accepted or name.strip() == connection.alias:
            return
        try:
            rename_managed_connection(connection.alias, name.strip(), self.config_path,
                                      self.groups_path, self.history_path, expected_hash=self.config_hash)
        except (OSError, ValueError, RuntimeError) as error:
            self.report_error('Rename Connection', error)
        self.reload()

    def export_connection_list(self):
        path, _ = QFileDialog.getSaveFileName(self, 'Export SSH Connections',
                                             'ssh-manager-connections.json', 'JSON Files (*.json)')
        if not path:
            return
        try:
            if Path(path).resolve() in {self.config_path.resolve(),
                                      *(p.resolve() for p in (self.groups_path, self.history_path) if p is not None)}:
                raise ValueError('Choose a separate export file, not your config or metadata file.')
            export_connections(self.connections, Path(path))
            QMessageBox.information(self, 'Export Complete',
                'Connection records exported. This file contains hostnames, usernames and key paths; keep it private.')
        except (OSError, ValueError, RuntimeError) as error:
            self.report_error('Export Error', error)

    def import_connection_list(self):
        if self.edit_error:
            return
        if not self.authorize_config_edit():
            return
        path, _ = QFileDialog.getOpenFileName(self, 'Import SSH Connections', str(Path.home()), 'JSON Files (*.json)')
        if not path:
            return
        try:
            added, skipped = import_into_config(Path(path), self.config_path, self.groups_path, expected_hash=self.config_hash)
            QMessageBox.information(self, 'Import Complete', f'Imported: {added}\nSkipped existing aliases: {skipped}')
        except (OSError, ValueError, RuntimeError) as error:
            self.report_error('Import Error', error)
        self.reload()

    def add_connection(self):
        self.open_connection_dialog()

    def edit_connection(self, *args):
        if self.editor is not None:
            return
        connection = self.current_connection()
        if connection:
            self.open_connection_dialog(connection)

    def open_connection_dialog(self, existing=None, *, duplicate=False, source_alias=None):
        if existing and existing.disabled:
            return
        if self.edit_error:
            self.report_error('Read-only SSH config', self.edit_error)
            return
        if self.editor is not None and not self.leave_editor():
            return
        self.editor = ConnectionDialog(self.groups, existing, self, duplicate=duplicate, embedded=True)
        if existing is None and self.selected_group in self.groups:
            self.editor.group = self.selected_group
        self.editing_existing = existing
        self.editing_duplicate = duplicate
        self.editing_source_alias = source_alias
        self.editing_hash = self.config_hash
        self.editor.accepted.connect(self.save_editor)
        self.editor.rejected.connect(self.close_editor)
        self.editor_scroll = QScrollArea()
        self.editor_scroll.setWidgetResizable(True)
        self.editor_scroll.setWidget(self.editor)
        self.detail_stack.addWidget(self.editor_scroll)
        self.detail_stack.setCurrentWidget(self.editor_scroll)
        self.editor.changed.connect(self.editor_dirty_changed)
        self.editor_dirty_changed(self.editor.is_dirty())

    def editor_dirty_changed(self, dirty):
        self.connection_list.moves_enabled = not dirty and not self.search_input.text().strip()
        for widget in (self.new_button, self.import_button, self.refresh_button, self.search_input):
            widget.setEnabled(not dirty)
        self.import_action.setEnabled(not dirty)
        self.migrate_action.setEnabled(not dirty)
        self.save_action.setEnabled(dirty)
        for button in (self.delete_button, self.rename_button, self.duplicate_button, self.disable_button):
            button.setEnabled(not dirty and self.current_connection() is not None)
        self.rename_group_action.setEnabled(not dirty and self.selected_group in self.groups)
        self.delete_group_button.setEnabled(not dirty and self.selected_group in self.groups)

    def save_current_editor(self):
        if self.editor and self.editor.is_dirty():
            self.editor.accept()

    def leave_editor(self):
        if self.editor and self.editor.is_dirty():
            answer = QMessageBox.question(self, 'Unsaved changes', 'Save changes before leaving this connection?',
                QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel)
            if answer == QMessageBox.StandardButton.Cancel:
                return False
            if answer == QMessageBox.StandardButton.Save:
                self.editor.accept()
                if self.editor and self.editor.is_dirty():
                    return False
        self.close_editor(reload=False)
        return True

    def close_editor(self, *, reload=True):
        if self.editor is None:
            return
        self.detail_stack.setCurrentIndex(0)
        self.detail_stack.removeWidget(self.editor_scroll)
        self.editor_scroll.deleteLater()
        self.editor = None
        for widget in (self.sidebar, self.new_button, self.import_button, self.refresh_button, self.search_input):
            widget.setEnabled(True)
        if reload:
            self.reload()

    def closeEvent(self, event):
        if self.editor is not None and self.editor.is_dirty():
            answer = QMessageBox.question(self, 'Discard connection changes?',
                'Close SSH Manager without saving this connection?',
                QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel)
            if answer != QMessageBox.StandardButton.Discard:
                event.ignore()
                return
        self.availability_monitor.stop()
        event.accept()

    def save_editor(self):
        if not self.editor or not self.editor.is_dirty() or not self.authorize_config_edit():
            return
        connection = self.editor.get_connection()
        existing = self.editing_existing
        duplicate = self.editing_duplicate
        source_alias = self.editing_source_alias
        try:
            # Re-read before creation so a stale list cannot silently turn Add into Edit.
            aliases = [c.alias.casefold() for c in read_connections(self.config_path)]
            if (existing is None or duplicate) and connection.alias.casefold() in aliases:
                raise ValueError('That alias already exists. Select it and choose Edit.')
            if existing is not None and not duplicate and existing.alias.casefold() not in aliases:
                raise ValueError('That alias was removed externally. Refresh before editing.')
            data = group_service.load_group_data(self.config_path)
            if connection.group != 'Ungrouped' and connection.group not in data['groups']:
                raise ValueError('That group was removed externally. Refresh before saving.')
            if duplicate:
                duplicate_connection(source_alias, connection, self.config_path, expected_hash=self.editing_hash)
            else:
                save_connection(connection, self.config_path, expected_hash=self.editing_hash,
                                original_alias=existing.alias if existing else None, replace_extra_options=True)
        except (OSError, ValueError, RuntimeError) as error:
            if isinstance(error, ConfigChangedError):
                QMessageBox.warning(self, 'SSH Config Changed',
                    'Your draft has been kept. Cancel and reopen the editor to load the latest configuration.\n\n' + str(error))
            else:
                self.report_error('Unable to save connection', error)
            return
        if existing and not duplicate and existing.alias != connection.alias:
            try:
                from app.services.history_service import rename_history
                rename_history(existing.alias, connection.alias, self.history_path)
            except (OSError, ValueError) as error:
                QMessageBox.warning(self, 'Connection saved',
                    f'The SSH config was saved, but history could not be renamed: {error}')
        self.close_editor()
        for row in range(self.connection_list.count()):
            record = self.connection_list.item(row).data(Qt.ItemDataRole.UserRole)
            if record and record.alias == connection.alias:
                self.connection_list.setCurrentRow(row)
                break

    def remove_connection(self):
        if self.edit_error:
            self.report_error('Read-only SSH config', self.edit_error)
            return
        connection = self.current_connection()
        if connection is None:
            return
        if not self.authorize_config_edit():
            return
        answer = QMessageBox.question(self, 'Delete connection', f"Delete '{connection.alias}' from the SSH config?",
                                      QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                      QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            delete_connection(connection.alias, self.config_path, expected_hash=self.config_hash)
        except (OSError, ValueError, RuntimeError) as error:
            self.report_error('Unable to delete connection', error)
            return
        self.reload()

    def add_group(self):
        if not self.authorize_config_edit():
            return
        name, accepted = QInputDialog.getText(self, 'New Group', 'Group name:')
        if not accepted:
            return
        try:
            group_service.create_group(name.strip(), self.config_path, expected_hash=self.config_hash)
            self.selected_group = name.strip()
            self.refresh_data()
        except (OSError, ValueError, RuntimeError) as error:
            self.report_error('Unable to create group', error)

    def remove_selected_group(self):
        group = self.selected_group
        if group in group_service.RESERVED_GROUPS or not self.authorize_config_edit():
            return
        answer = QMessageBox.question(self, 'Delete Group', f"Delete group '{group}'?\nConnections will remain in the sidebar without a group.",
                                      QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                      QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            group_service.delete_group(group, self.config_path, expected_hash=self.config_hash)
            self.selected_group = 'All Connections'
            self.refresh_data()
        except (OSError, ValueError, RuntimeError) as error:
            self.report_error('Unable to delete group', error)

    def select_connection(self, alias):
        # A group overview shows every member, even when the sidebar is filtered.
        self.search_input.clear()
        for row in range(self.connection_list.count()):
            item = self.connection_list.item(row)
            connection = item.data(Qt.ItemDataRole.UserRole)
            if connection and connection.alias == alias:
                if connection.group in self.collapsed_groups:
                    self.collapsed_groups.remove(connection.group)
                    self.filter_connections()
                    self.select_connection(alias)
                    return
                self.connection_list.setCurrentItem(item)
                return

    def rename_group_inline(self, name):
        if self.selected_group not in self.groups or name == self.selected_group:
            return
        if not self.authorize_config_edit():
            return
        try:
            group_service.rename_group(self.selected_group, name, self.config_path, expected_hash=self.config_hash)
            self.selected_group = name
            self.refresh_data()
        except (OSError, ValueError, RuntimeError) as error:
            self.report_error('Unable to rename group', error)

    def rename_selected_group(self):
        if self.selected_group not in self.groups or not self.authorize_config_edit():
            return
        name, accepted = QInputDialog.getText(self, 'Rename Group', 'Group name:', text=self.selected_group)
        if not accepted or name.strip() == self.selected_group:
            return
        try:
            group_service.rename_group(self.selected_group, name.strip(), self.config_path, expected_hash=self.config_hash)
            self.selected_group = name.strip()
            self.refresh_data()
        except (OSError, ValueError, RuntimeError) as error:
            self.report_error('Unable to rename group', error)

    def migrate_groups(self):
        if not self.authorize_config_edit():
            return
        path = self.groups_path if self.groups_path is not None else get_groups_file()
        if not path.is_file():
            QMessageBox.information(self, 'Legacy Groups', 'No legacy groups file was found.')
            return
        answer = QMessageBox.question(self, 'Migrate Legacy Groups',
            'Copy legacy groups into SSH config comments? The existing JSON file will be kept as a recovery copy.',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel)
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            group_service.migrate_legacy_groups(path, self.config_path, expected_hash=self.config_hash)
            self.refresh_data()
        except (OSError, ValueError, RuntimeError) as error:
            self.report_error('Unable to migrate groups', error)
