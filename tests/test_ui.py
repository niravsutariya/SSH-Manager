import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import pytest
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox, QInputDialog
from app.config.ssh_reader import read_connections
from app.models.connection import SSHConnection
from app.services import backup_service, group_service
from app.ui.dialogs.connection_dialog import ConnectionDialog
from app.ui.main_window import MainWindow


def select_first_connection(window):
    for row in range(window.connection_list.count()):
        window.connection_list.setCurrentRow(row)
        if window.current_connection():
            return


def connection_count(window):
    from PySide6.QtCore import Qt
    return sum(window.connection_list.item(i).data(Qt.ItemDataRole.UserRole) is not None
               for i in range(window.connection_list.count()))


@pytest.fixture(scope='module')
def app():
    return QApplication.instance() or QApplication([])


def test_dialog_validation(app, monkeypatch):
    errors = []
    monkeypatch.setattr(QMessageBox, 'warning', lambda *args: errors.append(args))
    dialog = ConnectionDialog(['Work'])
    dialog.accept()
    assert errors and dialog.result() != QDialog.DialogCode.Accepted
    dialog.alias_input.setText('prod')
    dialog.hostname_input.setText('example.com')
    dialog.group = 'Work'
    dialog.accept()
    assert dialog.result() == QDialog.DialogCode.Accepted
    assert dialog.get_connection().group == 'Work'
    edit = ConnectionDialog(['Work'], dialog.get_connection())
    assert not edit.alias_input.isReadOnly()
    edit.close()
    dialog.close()


def test_ui_crud_search_and_groups(app, tmp_path, monkeypatch):
    monkeypatch.setattr(backup_service, 'get_app_config_directory', lambda: tmp_path / 'app')
    errors = []
    monkeypatch.setattr(QMessageBox, 'critical', lambda *args: errors.append(args))
    config = tmp_path / 'config'
    metadata = tmp_path / 'groups.json'
    window = MainWindow(config, metadata)
    window.show()
    app.processEvents()
    assert not window.edit_button.isEnabled()
    monkeypatch.setattr(QInputDialog, 'getText', lambda *args: ('Work', True))
    window.add_group_button.trigger()
    assert window.selected_group == 'Work'
    pending = SSHConnection('production', 'example.com', 'ubuntu', group='Work')
    monkeypatch.setattr(ConnectionDialog, 'get_connection', lambda self: pending)
    window.new_host_action.trigger()
    window.editor.accept()
    assert connection_count(window) == 1
    assert group_service.get_connection_groups(config) == {'production': 'Work'}
    window.new_host_action.trigger()
    window.editor.accept()
    assert len(errors) == 1  # Duplicate Add must not overwrite.
    window.editor.reject()
    errors.clear()
    select_first_connection(window)
    assert window.edit_button.isEnabled()
    pending = SSHConnection('production', 'updated.example.com', 'deploy', group='Work')
    window.edit_button.click()
    if window.editor is not None:
        window.editor.accept()
    assert read_connections(config)[0].hostname == 'updated.example.com'
    window.search_input.setText('missing')
    assert window.connection_list.count() == 0 and not window.delete_button.isEnabled()
    window.search_input.setText('DEPLOY')
    assert connection_count(window) == 1
    select_first_connection(window)
    monkeypatch.setattr(QMessageBox, 'question', lambda *args: QMessageBox.StandardButton.No)
    window.delete_button.trigger()
    assert len(read_connections(config)) == 1
    monkeypatch.setattr(QMessageBox, 'question', lambda *args: QMessageBox.StandardButton.Yes)
    window.delete_group_button.trigger()
    assert group_service.get_groups(config) == []
    assert read_connections(config)[0].alias == 'production'
    select_first_connection(window)
    window.delete_button.trigger()
    assert read_connections(config) == []
    assert not errors
    window.close()


def test_terminal_buttons_follow_selection(app, tmp_path, monkeypatch):
    import app.ui.main_window as ui
    config = tmp_path / 'config'
    config.write_text('Host production\n HostName example.com\n')
    calls = []
    monkeypatch.setattr(ui, 'launch_ssh_terminal', lambda *args, **kwargs: calls.append((args, kwargs)))
    window = MainWindow(config, tmp_path / 'groups.json')
    assert not window.connect_button.isEnabled() and not window.test_button.isEnabled()
    select_first_connection(window)
    window.connect_button.trigger()
    window.test_button.trigger()
    assert [kwargs['test_connection'] for _, kwargs in calls] == [False, True]
    assert all(args[0].alias == 'production' and args[1] == config for args, _ in calls)
    errors = []
    monkeypatch.setattr(QMessageBox, 'critical', lambda *args: errors.append(args))

    def fail(*args, **kwargs):
        raise RuntimeError('OpenSSH missing')

    monkeypatch.setattr(ui, 'launch_ssh_terminal', fail)
    window.connect_button.trigger()
    assert errors
    window.search_input.setText('missing')
    assert not window.connect_button.isEnabled() and not window.test_button.isEnabled()
    window.connect_ssh()
    assert len(calls) == 2
    window.close()


@pytest.mark.parametrize('directive', ['Include absent.conf', 'Match host production'])
def test_unsafe_config_keeps_validation_and_connection_available(app, tmp_path, monkeypatch, directive):
    import app.ui.main_window as ui
    config = tmp_path / 'config'
    original = f'Host production\n HostName example.com\n{directive}\n'
    config.write_text(original)
    window = MainWindow(config, tmp_path / 'groups.json')
    select_first_connection(window)
    assert not window.new_button.isEnabled()
    assert not window.edit_button.isEnabled() and not window.delete_button.isEnabled()
    assert window.connect_button.isEnabled() and window.test_button.isEnabled()
    assert window.validate_button.isEnabled()
    calls = []
    monkeypatch.setattr(ui, 'launch_ssh_terminal', lambda *args, **kwargs: calls.append(args))
    window.connect_button.trigger()
    assert calls
    monkeypatch.setattr(ui, 'get_effective_ssh_config', lambda *args: {'hostname': ['effective.example.com'], 'port': ['2222'], 'identityfile': ['one', 'two']})
    messages = []
    monkeypatch.setattr(QMessageBox, 'information', lambda *args: messages.append(args))
    window.validate_button.trigger()
    assert 'effective.example.com' in messages[0][2] and 'one\ntwo' in messages[0][2]
    assert config.read_text() == original
    window.close()


def test_explicit_read_only_mode(app, tmp_path):
    config = tmp_path / 'config'
    config.write_text('Host prod\n HostName example.com\n')
    window = MainWindow(config, tmp_path / 'groups.json', read_only=True)
    select_first_connection(window)
    assert not window.new_button.isEnabled() and not window.edit_button.isEnabled()
    assert window.validate_button.isEnabled() and window.connect_button.isEnabled()
    window.close()


def test_key_browse_and_phase6_actions(app, tmp_path, monkeypatch):
    import app.ui.main_window as ui
    from PySide6.QtWidgets import QFileDialog
    from app.services.history_service import get_last_launched
    monkeypatch.setattr(backup_service, 'get_app_config_directory', lambda: tmp_path / 'app')
    key = tmp_path / 'test-key'
    key.touch()
    monkeypatch.setattr(QFileDialog, 'getOpenFileName', lambda *args: (str(key), ''))
    dialog = ConnectionDialog([])
    dialog.browse_key_button.click()
    assert dialog.identity_input.text() == str(key)
    assert 'found' in dialog.identity_status.text()
    dialog.close()
    config, groups = tmp_path / 'config', tmp_path / 'groups.json'
    config.write_text('Host prod\n HostName example.com\n ProxyCommand ssh -W %h:%p "gateway name"\n')
    group_service.create_group('Work', config)
    group_service.assign_group('prod', 'Work', config)
    window = MainWindow(config, groups)
    select_first_connection(window)
    monkeypatch.setattr(ui, 'launch_ssh_terminal', lambda *args, **kwargs: None)
    window.connect_button.trigger()
    timestamp = get_last_launched('prod', window.history_path)
    assert timestamp and 'Last launched' in window.last_connected_label.text()
    errors = []
    monkeypatch.setattr(QMessageBox, 'critical', lambda *args: errors.append(args))
    monkeypatch.setattr(QMessageBox, 'information', lambda *args: None)
    window.duplicate_button.trigger()
    window.editor.accept()
    assert {c.alias for c in read_connections(config)} == {'prod', 'prod-copy'}
    assert config.read_text().count(' ProxyCommand ssh -W %h:%p "gateway name"') == 2
    assert group_service.get_connection_groups(config)['prod-copy'] == 'Work'
    assert get_last_launched('prod-copy', window.history_path) is None
    for row in range(window.connection_list.count()):
        window.connection_list.setCurrentRow(row)
        if window.current_connection() and window.current_connection().alias == 'prod':
            break
    monkeypatch.setattr(QInputDialog, 'getText', lambda *args, **kwargs: ('renamed', True))
    window.rename_button.trigger()
    assert {c.alias for c in read_connections(config)} == {'renamed', 'prod-copy'}
    assert group_service.get_connection_groups(config)['renamed'] == 'Work'
    assert get_last_launched('renamed', window.history_path) == timestamp
    export = tmp_path / 'export.json'
    monkeypatch.setattr(QFileDialog, 'getSaveFileName', lambda *args: (str(export), ''))
    window.export_button.click()
    assert export.exists()
    monkeypatch.setattr(QFileDialog, 'getOpenFileName', lambda *args: (str(export), ''))
    window.import_button.click()
    assert len(read_connections(config)) == 2
    window.search_input.setText('missing')
    assert window.last_connected_label.text() == 'Never launched'
    assert not errors
    window.close()


def test_phase6_mutations_disabled_read_only(app, tmp_path, monkeypatch):
    config = tmp_path / 'config'
    config.write_text('Host prod\n HostName example.com\n')
    window = MainWindow(config, tmp_path / 'groups.json', read_only=True)
    select_first_connection(window)
    assert not window.duplicate_button.isEnabled() and not window.rename_button.isEnabled()
    assert not window.import_button.isEnabled()
    assert window.export_button.isEnabled() and window.agent_button.isEnabled()
    window.duplicate_connection()
    window.rename_connection()
    window.import_connection_list()
    assert len(read_connections(config)) == 1
    window.close()


def test_history_not_written_for_failed_launch(app, tmp_path, monkeypatch):
    import app.ui.main_window as ui
    config = tmp_path / 'config'
    config.write_text('Host prod\n HostName example.com\n')
    window = MainWindow(config, tmp_path / 'groups.json')
    select_first_connection(window)

    def fail(*args, **kwargs):
        raise RuntimeError('launch failed')

    monkeypatch.setattr(ui, 'launch_ssh_terminal', fail)
    monkeypatch.setattr(QMessageBox, 'critical', lambda *args: None)
    window.connect_button.trigger()
    assert not window.history_path.exists()
    window.close()


def test_stale_delete_warns_and_reloads_without_retry(app, tmp_path, monkeypatch):
    config = tmp_path / 'config'
    config.write_text('Host prod\n HostName original\n')
    window = MainWindow(config, tmp_path / 'groups.json')
    select_first_connection(window)
    config.write_text('Host prod\n HostName external\n')
    warnings = []
    monkeypatch.setattr(QMessageBox, 'question', lambda *a: QMessageBox.StandardButton.Yes)
    monkeypatch.setattr(QMessageBox, 'warning', lambda *a: warnings.append(a))
    window.remove_connection()
    assert warnings and 'external' in config.read_text()
    assert window.connections[0].hostname == 'external'
    window.close()


def test_edit_permission_cancel_then_allow(app, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QLabel
    monkeypatch.setattr(backup_service, 'get_app_config_directory', lambda: tmp_path / 'app')
    config = tmp_path / 'config'
    config.write_text('Host prod\n HostName example.com\n')
    window = MainWindow(config, tmp_path / 'groups.json', require_edit_confirmation=True)
    select_first_connection(window)
    assert window.edit_button.isEnabled() and window.delete_button.isEnabled()
    assert not hasattr(window, 'group_list')
    assert not any(str(config) in label.text() for label in window.findChildren(QLabel))
    assert 'Ungrouped' not in window.detail_label.text()
    answers = iter([QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Yes,
                    QMessageBox.StandardButton.Yes])
    prompts = []

    def answer(*args):
        prompts.append(args[1])
        return next(answers)

    monkeypatch.setattr(QMessageBox, 'question', answer)
    monkeypatch.setattr(ConnectionDialog, 'get_connection', lambda self: SSHConnection('prod', 'updated.example.com'))
    window.edit_button.click()
    if window.editor is not None:
        window.editor.accept()
    assert 'updated' not in config.read_text()
    window.edit_button.click()
    if window.editor is not None:
        window.editor.accept()
    assert 'updated.example.com' in config.read_text()
    select_first_connection(window)
    window.delete_button.trigger()
    assert read_connections(config) == []
    assert prompts == ['Allow SSH configuration changes?', 'Allow SSH configuration changes?', 'Delete connection']
    window.close()


def test_no_group_dialog_uses_existing_metadata_value(app):
    dialog = ConnectionDialog(['Work'], SSHConnection('prod', 'example.com'))
    assert not hasattr(dialog, 'group_input')
    assert dialog.get_connection().group == 'Ungrouped'
    dialog.close()


def test_inline_editor_cancel_and_stale_draft(app, tmp_path, monkeypatch):
    config = tmp_path / 'config'
    original = 'Host prod\n HostName example.com\n'
    config.write_text(original)
    window = MainWindow(config, tmp_path / 'groups.json')
    window.show()
    select_first_connection(window)
    window.edit_button.click()
    assert not window.editor.isWindow()
    assert window.sidebar.isEnabled()
    window.editor.hostname_input.setText('unsaved.example.com')
    window.editor.reject()
    assert not window.editor.is_dirty() and window.sidebar.isEnabled()
    assert config.read_text() == original
    select_first_connection(window)
    window.edit_button.click()
    window.editor.hostname_input.setText('draft.example.com')
    config.write_text('Host prod\n HostName external.example.com\n')
    warnings = []
    monkeypatch.setattr(QMessageBox, 'warning', lambda *args: warnings.append(args))
    window.editor.accept()
    assert warnings and window.editor.hostname_input.text() == 'draft.example.com'
    assert 'external.example.com' in config.read_text()
    window.editor.reject()
    window.close()


def test_inline_editor_saves_fields(app, tmp_path, monkeypatch):
    monkeypatch.setattr(backup_service, 'get_app_config_directory', lambda: tmp_path / 'backups')
    config = tmp_path / 'config'
    window = MainWindow(config, tmp_path / 'groups.json')
    window.new_host_action.trigger()
    window.editor.alias_input.setText('new-server')
    window.editor.hostname_input.setText('example.com')
    window.editor.username_input.setText('deploy')
    window.editor.accept()
    assert not window.editor.is_dirty()
    assert read_connections(config)[0].username == 'deploy'
    window.close()


def test_toolbar_search_and_draft_protection(app, tmp_path):
    config = tmp_path / 'config'
    config.write_text('Host production\n HostName prod.example.com\nHost staging\n HostName stage.example.com\n')
    window = MainWindow(config, tmp_path / 'groups.json')
    window.show()
    assert window.action_bar.isAncestorOf(window.search_input)
    window.search_input.setText('staging')
    assert connection_count(window) == 1
    window.find_action.trigger()
    assert window.search_input.selectedText() == 'staging'
    select_first_connection(window)
    window.edit_button.click()
    window.editor.hostname_input.setText('changed.example.com')
    assert not window.search_input.isEnabled()
    window.editor.reject()
    assert window.search_input.isEnabled()
    window.search_input.clear()
    assert window.connection_list.count() == 2
    window.close()


def test_grouped_sidebar_search_and_rename(app, tmp_path, monkeypatch):
    from PySide6.QtCore import Qt
    monkeypatch.setattr(backup_service, 'get_app_config_directory', lambda: tmp_path / 'data')
    config = tmp_path / 'config'
    from app.config.ssh_writer import save_connection
    save_connection(SSHConnection('prod', 'example.com', group='Work'), config)
    save_connection(SSHConnection('git', 'github.com', group='Personal'), config)
    window = MainWindow(config, tmp_path / 'groups.json')
    assert window.connection_list.count() == 4  # Two headings and two connections.
    window.connection_list.setCurrentRow(0)
    assert window.current_connection() is None
    assert window.connection_list.currentItem().data(Qt.ItemDataRole.UserRole + 1) == 'Work'
    assert window.rename_group_action.isEnabled()
    monkeypatch.setattr(QInputDialog, 'getText', lambda *a, **k: ('OTL', True))
    window.rename_group_action.trigger()
    assert next(c for c in read_connections(config) if c.alias == 'prod').group == 'OTL'
    window.search_input.setText('OTL')
    assert connection_count(window) == 1
    window.close()


def test_legacy_groups_require_explicit_migration(app, tmp_path, monkeypatch):
    import json
    monkeypatch.setattr(backup_service, 'get_app_config_directory', lambda: tmp_path / 'data')
    config, legacy = tmp_path / 'config', tmp_path / 'groups.json'
    config.write_text('Host prod\n HostName example.com\n')
    original = config.read_bytes()
    legacy.write_text(json.dumps({'prod': 'Work'}))
    window = MainWindow(config, legacy)
    assert config.read_bytes() == original
    assert window.migration_label.text()
    monkeypatch.setattr(QMessageBox, 'question', lambda *a: QMessageBox.StandardButton.Yes)
    window.migrate_action.trigger()
    assert read_connections(config)[0].group == 'Work'
    assert not window.migration_label.text()
    window.close()


def test_sidebar_reads_interleaved_sshm_groups_without_migration(app, tmp_path):
    from PySide6.QtCore import Qt
    config = tmp_path / 'config'
    first = '4E27D118-F7B0-4288-A75C-9E9CAD67EFBC'
    second = '02B1E224-03DE-4435-96BB-CFBE6F452064'
    config.write_text(f'#SSHM_GROUP:{first}:::OTL\n'
                      f'Host staging\n HostName example.com\n #SSHMGroup {first}\n'
                      f'#SSHM_GROUP:{second}:::Git\n'
                      f'Host source\n HostName github.com\n #SSHMGroup {second}\n')
    before = config.read_bytes()
    window = MainWindow(config, tmp_path / 'groups.json')
    assert window.groups == ['OTL', 'Git']
    assert window.connection_list.count() == 4
    assert window.connection_list.item(0).data(Qt.ItemDataRole.UserRole + 1) == 'OTL'
    assert window.connection_list.item(2).data(Qt.ItemDataRole.UserRole + 1) == 'Git'
    assert config.read_bytes() == before
    window.close()


def test_group_overview_cards_inline_rename_and_add(app, tmp_path, monkeypatch):
    from app.config.ssh_writer import save_connection
    monkeypatch.setattr(backup_service, 'get_app_config_directory', lambda: tmp_path / 'data')
    config = tmp_path / 'config'
    save_connection(SSHConnection('prod', 'example.com', group='Work'), config)
    save_connection(SSHConnection('stage', 'stage.example.com', group='Work'), config)
    identifier = next(iter(group_service.load_group_data(config)['ids']))
    window = MainWindow(config, tmp_path / 'groups.json')
    window.show()
    window.connection_list.setCurrentRow(0)
    assert window.detail_stack.currentWidget() == window.group_scroll
    assert len(window.group_details.cards) == 2
    window.group_details.name_input.setText('OTL')
    window.group_details.rename_button.click()
    assert group_service.load_group_data(config)['ids'] == {identifier: 'OTL'}
    assert window.group_details.name_input.text() == 'OTL'
    window.group_details.cards[0][0].click()
    assert window.current_connection() is not None
    assert window.detail_stack.currentWidget() == window.editor_scroll
    window.connection_list.setCurrentRow(0)
    window.group_details.add_button.click()
    assert window.editor.group == 'OTL'
    window.editor.reject()
    window.close()


def test_empty_read_only_group_overview(app, tmp_path, monkeypatch):
    monkeypatch.setattr(backup_service, 'get_app_config_directory', lambda: tmp_path / 'data')
    config = tmp_path / 'config'
    group_service.create_group('Empty', config)
    window = MainWindow(config, tmp_path / 'groups.json', read_only=True)
    window.connection_list.setCurrentRow(0)
    assert window.detail_stack.currentWidget() == window.group_scroll
    assert 'No connections' in window.group_details.count_label.text()
    assert not window.group_details.rename_button.isEnabled()
    assert not window.group_details.add_button.isEnabled()
    window.close()


def test_sidebar_drop_reorders_and_persists(app, tmp_path, monkeypatch):
    from app.config.ssh_writer import save_connection
    from PySide6.QtCore import QPointF
    monkeypatch.setattr(backup_service, 'get_app_config_directory', lambda: tmp_path / 'data')
    config = tmp_path / 'config'
    save_connection(SSHConnection('one', 'example.com', group='Work'), config)
    save_connection(SSHConnection('two', 'example.com', group='Personal'), config)
    window = MainWindow(config, tmp_path / 'groups.json')
    window.show()
    app.processEvents()
    sidebar = window.connection_list
    sidebar.drag_source = ('host', 'one', 'Work')
    target = sidebar.item(2)  # Personal heading

    class Drop:
        accepted = False
        def source(self): return sidebar
        def position(self): return QPointF(sidebar.visualItemRect(target).center())
        def acceptProposedAction(self): self.accepted = True
        def ignore(self): self.accepted = False

    drop = Drop()
    sidebar.dropEvent(drop)
    assert drop.accepted
    assert group_service.get_connection_groups(config)['one'] == 'Personal'
    window.move_sidebar_item(('host', 'one', 'Personal'), ('host', 'two', 'Personal'), False)
    assert [c.alias for c in window.connections if c.group == 'Personal'] == ['one', 'two']
    window.reload()
    assert [c.alias for c in window.connections if c.group == 'Personal'] == ['one', 'two']
    window.move_sidebar_item(('group', 'Personal'), ('group', 'Work'), False)
    assert window.groups == ['Personal', 'Work']
    window.search_input.setText('one')
    assert not sidebar.moves_enabled
    window.close()


def test_direct_editor_shortcut_icons_and_navigation(app, tmp_path, monkeypatch):
    from PySide6.QtGui import QKeySequence
    from PySide6.QtWidgets import QDialogButtonBox
    monkeypatch.setattr(backup_service, 'get_app_config_directory', lambda: tmp_path / 'data')
    config = tmp_path / 'config'
    config.write_text('Host prod\n HostName example.com\n #SSHMIcon server\nHost stage\n HostName stage.example.com\n')
    window = MainWindow(config)
    select_first_connection(window)
    assert window.editor and window.editor.icon_name == 'server'
    assert window.save_action.shortcut() == QKeySequence(QKeySequence.StandardKey.Save)
    save = window.editor.buttons.button(QDialogButtonBox.StandardButton.Save)
    assert not save.isEnabled()
    original = config.read_bytes()
    window.save_current_editor()
    assert config.read_bytes() == original
    window.editor.set_icon('database')
    window.editor.hostname_input.setText('changed.example.com')
    monkeypatch.setattr(QMessageBox, 'question', lambda *args: QMessageBox.StandardButton.Cancel)
    window.connection_list.setCurrentRow(1)
    assert window.current_connection().alias == 'prod'
    assert window.editor.hostname_input.text() == 'changed.example.com'
    window.save_action.trigger()
    assert read_connections(config)[0].icon == 'database'
    assert not window.editor.is_dirty()
    window.editor.set_icon('')
    window.editor.buttons.button(QDialogButtonBox.StandardButton.Save).click()
    assert '#SSHMIcon' not in config.read_text()
    window.connection_list.setCurrentRow(1)
    assert window.editor.alias_input.text() == 'stage'
    window.close()


def test_host_context_menu_targets_clicked_host(app, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMenu, QPushButton
    config = tmp_path / 'config'
    config.write_text('Host first\n HostName first.example.com\nHost second\n HostName second.example.com\n')
    window = MainWindow(config, tmp_path / 'groups.json')
    window.show()
    app.processEvents()
    select_first_connection(window)
    menus = []
    class TestMenu(QMenu):
        def exec(self, *args):
            menus.append([action.text() for action in self.actions() if not action.isSeparator()])
    monkeypatch.setattr('app.ui.main_window.QMenu', TestMenu)
    target = window.connection_list.item(1)
    window.show_connection_menu(window.connection_list.visualItemRect(target).center())
    assert window.current_connection().alias == 'second'
    assert menus == [['Connect', 'Test Connection', 'Validate Config', 'SSH Agent Status',
                      'Duplicate', 'Rename', 'Delete']]
    assert not any(button.text() in menus[0] for button in window.findChildren(QPushButton))
    window.editor.hostname_input.setText('draft.example.com')
    monkeypatch.setattr(QMessageBox, 'question', lambda *args: QMessageBox.StandardButton.Cancel)
    window.show_connection_menu(window.connection_list.visualItemRect(window.connection_list.item(0)).center())
    assert len(menus) == 1
    assert window.current_connection().alias == 'second'
    window.editor.reject()
    window.close()


def test_inline_alias_and_multiple_identity_rows(app, tmp_path, monkeypatch):
    monkeypatch.setattr(backup_service, 'get_app_config_directory', lambda: tmp_path / 'data')
    config = tmp_path / 'config'
    config.write_text('Host prod\n HostName example.com\n IdentityFile first\n IdentityFile second\n')
    group_service.create_group('Work', config)
    group_service.assign_group('prod', 'Work', config)
    window = MainWindow(config, tmp_path / 'groups.json')
    select_first_connection(window)
    editor = window.editor
    assert not hasattr(editor, 'group_input')
    assert [field.text() for _, field in editor.identity_rows] == ['first', 'second']
    editor.alias_input.setText('renamed')
    editor.remove_identity(editor.identity_rows[0][0])
    editor.add_identity('third')
    window.save_current_editor()
    saved = read_connections(config)[0]
    assert saved.alias == 'renamed' and saved.identities() == ['second', 'third']
    assert saved.group == 'Work'
    assert not window.editor.is_dirty()
    for row, field in list(window.editor.identity_rows):
        window.editor.remove_identity(row)
    window.save_current_editor()
    assert read_connections(config)[0].identities() == []
    window.close()


def test_ssh_option_rows_and_custom_keys(app, tmp_path, monkeypatch):
    monkeypatch.setattr(backup_service, 'get_app_config_directory', lambda: tmp_path / 'data')
    config = tmp_path / 'config'
    config.write_text('Host prod\n HostName example.com\n TCPKeepAlive yes # retain comment\n ProxyJump gateway\n')
    window = MainWindow(config, tmp_path / 'groups.json')
    select_first_connection(window)
    options = window.editor.options_editor
    assert options.rows[0][1].isEditable()
    options.rows[0][2].setEditText('no')
    assert window.save_action.isEnabled()
    options.remove_row(options.rows[1])
    options.add_row('LocalForward', '8080 localhost:80')
    options.add_row('LocalForward', '9090 localhost:90')
    options.advanced.setChecked(True)
    options.add_row()
    options.rows[-1][1].setEditText('CustomVendorOption')
    options.rows[-1][2].setEditText('value')
    window.save_current_editor()
    saved = read_connections(config)[0]
    assert saved.extra_options['tcpkeepalive'] == ['no']
    assert saved.extra_options['localforward'] == ['8080 localhost:80', '9090 localhost:90']
    assert saved.extra_options['customvendoroption'] == ['value']
    assert 'proxyjump' not in saved.extra_options
    assert '# retain comment' in config.read_text()
    assert not window.editor.is_dirty()
    window.close()


def test_option_search_notes_boolean_switch_and_custom_guard(app):
    from PySide6.QtCore import Qt
    from app.ui.ssh_options_editor import SSHOptionsEditor
    editor = SSHOptionsEditor({'tcpkeepalive': ['yes # keep'], 'verifyhostkeydns': ['ask']})
    editor.show()
    row, key, value = editor.rows[0]
    assert key.completer().filterMode() == Qt.MatchFlag.MatchContains
    key.completer().setCompletionPrefix('alive')
    assert key.completer().completionCount() >= 3
    assert row.notes.text()
    assert row.switch.isVisible() and row.switch.isChecked()
    assert editor.options()['tcpkeepalive'] == ['yes # keep']
    row.switch.click()
    assert editor.options()['tcpkeepalive'] == ['no']
    assert not editor.rows[1][0].switch.isVisible()
    assert editor.rows[1][2].currentText() == 'ask'
    key.setEditText('UnknownCustomKey')
    with pytest.raises(ValueError, match='Advanced'):
        editor.validate_keys()
    editor.advanced.setChecked(True)
    editor.validate_keys()
    editor.close()


def test_sidebar_groups_fold_independently_and_survive_refresh(app, tmp_path, monkeypatch):
    monkeypatch.setattr(backup_service, 'get_app_config_directory', lambda: tmp_path / 'data')
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QToolButton
    from app.config.ssh_writer import save_connection

    config = tmp_path / 'config'
    config.write_text('')
    save_connection(SSHConnection('prod', 'example.com', group='Work'), config)
    save_connection(SSHConnection('git', 'github.com', group='Personal'), config)
    window = MainWindow(config, tmp_path / 'groups.json', read_only=True)
    window.show()
    app.processEvents()
    sidebar = window.connection_list
    button = sidebar.itemWidget(sidebar.item(0)).findChild(QToolButton)
    header = sidebar.itemWidget(sidebar.item(0))
    assert header.rect().contains(button.geometry())
    button.click()
    app.processEvents()
    assert header.rect().contains(button.geometry())
    assert sidebar.item(1).isHidden()
    assert not sidebar.item(3).isHidden()
    assert button.arrowType() == Qt.ArrowType.RightArrow
    assert button.accessibleName() == 'Expand Work'
    window.reload()
    assert sidebar.item(1).isHidden()
    button = sidebar.itemWidget(sidebar.item(0)).findChild(QToolButton)
    button.click()
    assert not sidebar.item(1).isHidden()
    assert button.arrowType() == Qt.ArrowType.DownArrow
    button.click()
    window.select_connection('prod')
    assert not sidebar.currentItem().isHidden()
    assert window.current_connection().alias == 'prod'
    window.close()

