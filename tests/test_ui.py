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
    assert not window.connect_button.isEnabled()
    select_first_connection(window)
    window.connect_button.trigger()
    assert len(calls) == 1
    assert all(args[0].alias == 'production' and args[1] == config for args, _ in calls)
    errors = []
    monkeypatch.setattr(QMessageBox, 'critical', lambda *args: errors.append(args))

    def fail(*args, **kwargs):
        raise RuntimeError('OpenSSH missing')

    monkeypatch.setattr(ui, 'launch_ssh_terminal', fail)
    window.connect_button.trigger()
    assert errors
    window.search_input.setText('missing')
    assert not window.connect_button.isEnabled()
    window.connect_ssh()
    assert len(calls) == 1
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
    assert window.connect_button.isEnabled()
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
    assert 'found' in dialog.identity_status.toolTip()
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
    assert menus == [['Connect', 'Copy Command', 'Validate Config', 'SSH Agent Status',
                      'Duplicate', 'Disable', 'Delete', 'Tags', 'Share']]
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
    options.open_form(options.rows[0])
    options.overlay.form.value.setEditText('no')
    options.overlay.save.click()
    assert window.save_action.isEnabled()
    options.remove_row(options.rows[1])
    options.add_row('LocalForward', '8080 localhost:80')
    options.add_row('LocalForward', '9090 localhost:90')
    options.open_form()
    options.overlay.form.advanced.setChecked(True)
    options.overlay.form.custom_key.setText('CustomVendorOption')
    options.overlay.form.custom_value.setText('value')
    options.overlay.save.click()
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
    editor.open_form(editor.rows[0])
    overlay = editor.overlay
    form = overlay.form
    key, value = form.key, form.value
    assert not overlay.isWindow()
    assert key.completer().filterMode() == Qt.MatchFlag.MatchContains
    key.completer().setCompletionPrefix('alive')
    assert key.completer().completionCount() >= 3
    assert form.notes.text()
    assert form.switch.isVisible() and form.switch.isChecked()
    assert editor.options()['tcpkeepalive'] == ['yes # keep']
    form.switch.click()
    assert editor.options()['tcpkeepalive'] == ['yes # keep']
    overlay.save.click()
    assert editor.options()['tcpkeepalive'] == ['no']
    editor.open_form(editor.rows[1])
    assert not editor.overlay.form.switch.isVisible()
    assert editor.overlay.form.value.currentText() == 'ask'
    editor.overlay.cancel.click()
    editor.open_form()
    overlay = editor.overlay
    overlay.form.key.setEditText('UnknownCustomKey')
    overlay.form.value.setEditText('value')
    assert not overlay.save.isEnabled()
    overlay.form.advanced.setChecked(True)
    assert overlay.save.isEnabled()
    overlay.form.custom_key.setText('Include')
    assert not overlay.save.isEnabled()
    overlay.form.key.setEditText('UnknownCustomKey')
    overlay.cancel.click()
    assert 'unknowncustomkey' not in editor.options()
    editor.toggle.click()
    assert editor.rows_container.isHidden()
    editor.add_button.click()
    overlay = editor.overlay
    overlay.form.key.setEditText('ServerAliveInterval')
    overlay.form.value.setEditText('60')
    overlay.save.click()
    assert not editor.rows_container.isHidden()
    assert editor.options()['serveraliveinterval'] == ['60']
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



def test_compact_identities_collapse_add_and_focus(app, tmp_path):
    from PySide6.QtCore import Qt
    dialog = ConnectionDialog([], SSHConnection('prod', 'example.com', identity_files=['first', 'second']))
    dialog.show()
    app.processEvents()
    dialog.identity_toggle.click()
    assert dialog.identity_container.isHidden()
    assert dialog.identity_toggle.arrowType() == Qt.ArrowType.RightArrow
    assert dialog.get_connection().identities() == ['first', 'second']
    assert not dialog.is_dirty()
    dialog.add_identity_button.click()
    app.processEvents()
    assert not dialog.identity_container.isHidden()
    assert dialog.identity_toggle.arrowType() == Qt.ArrowType.DownArrow
    row, field = dialog.identity_rows[-1]
    assert field.hasFocus()
    assert field.isReadOnly()
    from PySide6.QtTest import QTest
    QTest.keyClicks(field, 'cannot-edit')
    assert field.text() == ''
    assert all(not control.isHidden() for control in row.controls)
    field.setText(str(tmp_path / 'missing-key'))
    assert 'not found' in row.controls[1].toolTip()
    row.controls[0].click()
    assert dialog.get_connection().identities() == ['first', 'second']
    dialog.close()


def test_option_overlay_stays_inside_window_and_escape_cancels(app):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    dialog = ConnectionDialog([], SSHConnection('prod', 'example.com', extra_options={'tcpkeepalive': ['yes']}))
    dialog.show()
    app.processEvents()
    editor = dialog.options_editor
    editor.open_form(editor.rows[0])
    overlay = editor.overlay
    assert overlay.parentWidget() is dialog
    assert not dialog.alias_input.isEnabled()
    overlay.form.value.setEditText('no')
    dialog.resize(850, 550)
    app.processEvents()
    assert overlay.geometry() == dialog.rect()
    assert overlay.rect().contains(overlay.panel.geometry())
    QTest.keyClick(overlay.form.key, Qt.Key.Key_Escape)
    app.processEvents()
    assert editor.overlay is None
    assert dialog.alias_input.isEnabled()
    assert editor.options() == {'tcpkeepalive': ['yes']}
    assert not dialog.is_dirty()
    dialog.close()


def test_option_form_fixed_width_advanced_text_and_defaults(app):
    from app.ui.ssh_options_editor import SSHOptionsEditor
    editor = SSHOptionsEditor({})
    editor.resize(700, 400)
    editor.show()
    editor.open_form()
    overlay = editor.overlay
    form = overlay.form
    form.key.setCurrentText('TCPKeepAlive')
    app.processEvents()
    assert form.key.width() == 200
    assert not form.switch.isHidden()
    assert form.switch.isChecked()
    assert form.value.currentText() == 'yes'
    assert overlay.save.isEnabled()
    form.value.setEditText('no')
    assert not form.switch.isHidden()
    assert not form.switch.isChecked()
    assert overlay.save.isEnabled()
    form.switch.click()
    assert form.value.currentText() == 'yes'
    form.key.setCurrentText('AddressFamily')
    assert form.value.currentText() == 'any'
    form.key.setCurrentText('TCPKeepAlive')
    assert form.value.currentText() == 'yes'
    form.key.setCurrentText('ServerAliveInterval')
    app.processEvents()
    assert form.key.width() == 200
    form.advanced.setChecked(True)
    assert form.key.isHidden() and not form.custom_key.isHidden()
    assert form.custom_key.width() == 200
    form.custom_key.setText('VendorOption')
    assert form.value.isHidden() and form.switch.isHidden()
    assert not form.custom_value.isHidden()
    form.custom_value.setText('custom value')
    assert form.validate() == ('VendorOption', 'custom value')
    form.advanced.setChecked(False)
    assert not form.key.isHidden() and form.custom_key.isHidden()
    assert form.key.currentText() == 'VendorOption'
    assert not overlay.save.isEnabled()
    form.advanced.setChecked(True)
    assert overlay.save.isEnabled()
    assert overlay.panel.height() <= 260
    overlay.save.click()
    assert editor.options() == {'vendoroption': ['custom value']}
    editor.close()


def test_option_advanced_value_preserves_existing_boolean(app):
    from app.ui.ssh_options_editor import OptionForm
    form = OptionForm('TCPKeepAlive', 'no')
    assert form.value.currentText() == 'no'
    assert not form.switch.isChecked()
    form.advanced.setChecked(True)
    assert form.custom_value.text() == 'no'
    assert form.value.isHidden() and form.switch.isHidden()
    form.custom_value.setText('yes # keep comment')
    assert form.validate() == ('TCPKeepAlive', 'yes # keep comment')
    form.advanced.setChecked(False)
    assert form.value.currentText() == 'yes # keep comment'
    assert form.switch.isChecked()
    form.close()


def test_option_without_choices_uses_textbox(app):
    from app.ui.ssh_options_editor import OptionForm
    form = OptionForm('RemoteCommand', 'exec bash')
    assert form.value.isHidden()
    assert form.switch.isHidden()
    assert not form.custom_value.isHidden()
    assert form.custom_value.text() == 'exec bash'
    form.custom_value.setText('exec zsh')
    assert form.validate() == ('RemoteCommand', 'exec zsh')
    form.advanced.setChecked(True)
    form.advanced.setChecked(False)
    assert form.custom_value.text() == 'exec zsh'
    form.key.setCurrentText('AddressFamily')
    assert not form.value.isHidden()
    assert form.custom_value.isHidden()
    assert form.value.currentText() == 'any'
    form.key.setCurrentText('TCPKeepAlive')
    assert not form.switch.isHidden()
    assert form.switch.isChecked()
    form.close()


def test_forwarding_modal_add_copy_edit_cancel_and_save(app, tmp_path, monkeypatch):
    from app.ui.forwarding_editor import ForwardingForm
    monkeypatch.setattr(backup_service, 'get_app_config_directory', lambda: tmp_path / 'data')
    config = tmp_path / 'config'
    config.write_text('Host prod\n HostName example.com\n LocalForward 8000 localhost:80 # keep\n TCPKeepAlive yes\n')
    window = MainWindow(config, tmp_path / 'groups.json')
    select_first_connection(window)
    window.show()
    app.processEvents()
    editor = window.editor.forwarding_editor
    assert editor.options() == {'localforward': ['8000 localhost:80 # keep']}
    assert 'localforward' not in window.editor.options_editor.options()
    editor.open_form(editor.rows[0])
    overlay = editor.overlay
    form = overlay.form
    assert isinstance(form, ForwardingForm)
    assert not overlay.isWindow()
    assert form.validate() == ('localforward', '8000 localhost:80 # keep')
    assert not form.diagram.pixmap().isNull()
    assert form.diagram.pixmap().hasAlphaChannel()
    form.copy.click()
    import platform
    expected = ("& 'ssh' '-nNT' '-L' '8000:localhost:80' 'prod'" if platform.system() == 'Windows'
                else 'ssh -nNT -L 8000:localhost:80 prod')
    assert app.clipboard().text() == expected
    form.listen.setText('9000')
    overlay.cancel.click()
    assert not window.editor.is_dirty()
    editor.toggle.click()
    assert editor.rows_container.isHidden()
    editor.add_button.click()
    overlay = editor.overlay
    form = overlay.form
    assert not overlay.save.isEnabled()
    assert not form.copy.isEnabled()
    form.remote.click()
    form.listen.setText('9000')
    form.destination.setText('3000')
    assert form.prefix.text() == 'ssh -R'
    assert overlay.save.isEnabled()
    form.copy.click()
    assert app.clipboard().text() == expected.replace('-L', '-R').replace('8000:localhost:80', '9000:localhost:3000')
    overlay.save.click()
    assert not editor.rows_container.isHidden()
    window.save_current_editor()
    saved = read_connections(config)[0]
    assert saved.extra_options['localforward'] == ['8000 localhost:80 # keep']
    assert saved.extra_options['remoteforward'] == ['9000 localhost:3000']
    assert saved.extra_options['tcpkeepalive'] == ['yes']
    window.close()


def test_advanced_forwarding_keeps_raw_value(app):
    from app.ui.ssh_options_editor import OptionForm
    dialog = ConnectionDialog([], SSHConnection('prod', 'example.com', extra_options={
        'localforward': ['/tmp/listener.sock /tmp/service.sock'], 'remoteforward': ['8080']}))
    dialog.show()
    editor = dialog.forwarding_editor
    for record in editor.rows:
        editor.open_form(record)
        assert isinstance(editor.overlay.form, OptionForm)
        editor.overlay.save.click()
    assert not dialog.is_dirty()
    editor.remove_row(editor.rows[0])
    assert 'localforward' not in dialog.get_connection().extra_options
    dialog.close()


def test_preferences_navigation_and_persistence(app, tmp_path, monkeypatch):
    from app.services.settings_service import load_settings
    config = tmp_path / 'config'
    config.write_text('Host prod\n HostName example.com\n')
    window = MainWindow(config, tmp_path / 'groups.json')
    window.show_about()
    dialog = window.preferences
    assert dialog.windowTitle() == window.windowTitle() == 'SSH Manager'
    assert dialog.sidebar.currentRow() == 3 and dialog.pages.currentIndex() == 2
    assert dialog.controls['show_menu_bar'].isChecked()
    assert not dialog.controls['start_at_login'].isChecked()
    assert dialog.controls['check_host_availability'].isChecked()
    dialog.sidebar.setCurrentRow(0)
    assert dialog.pages.currentIndex() == 0
    dialog.controls['show_menu_bar'].click()
    assert not window.tray.isVisible()
    dialog.sidebar.setCurrentRow(1)
    assert dialog.pages.currentIndex() == 1
    dialog.controls['ssh_command'].setCurrentText('ssh://alias')
    assert load_settings(window.settings_path)['ssh_command'] == 'ssh://alias'
    calls = []
    monkeypatch.setattr('app.ui.main_window.set_start_at_login', calls.append)
    dialog.controls['start_at_login'].click()
    assert calls == [True]
    dialog.close()
    window.close()


def test_shared_dropdown_keyboard_and_editable_search(app):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from app.ui.combo_box import ComboBox
    combo = ComboBox()
    combo.addItems(['First', 'Second', 'Third'])
    combo.show()
    combo.showPopup()
    app.processEvents()
    QTest.keyClick(combo.view(), Qt.Key.Key_Down)
    QTest.keyClick(combo.view(), Qt.Key.Key_Return)
    assert combo.currentText() == 'Second'
    assert not combo.view().isVisible()
    combo.setEditable(True)
    combo.lineEdit().selectAll()
    QTest.keyClicks(combo.lineEdit(), 'Custom')
    assert combo.currentText() == 'Custom'
    combo.close()


def test_command_preference_used_by_connect_and_copy(app, tmp_path, monkeypatch):
    import app.ui.main_window as ui
    config = tmp_path / 'config'
    config.write_text('Host prod\n HostName example.com\n')
    window = MainWindow(config, tmp_path / 'groups.json')
    select_first_connection(window)
    calls = []
    monkeypatch.setattr(ui, 'launch_ssh_terminal', lambda *args, **kwargs: calls.append(kwargs))
    monkeypatch.setattr(ui, 'format_ssh_command', lambda host, path, mode: mode)
    for mode in ('ssh alias', 'ssh user@hostname -p port', 'ssh://alias', 'ssh://user@hostname:port'):
        window.settings['ssh_command'] = mode
        window.connect_button.trigger()
        window.copy_command_button.trigger()
        assert calls[-1]['command_format'] == mode
        assert app.clipboard().text() == mode
    window.close()


def test_host_disable_enable_round_trip(app, tmp_path, monkeypatch):
    monkeypatch.setattr(backup_service, 'get_app_config_directory', lambda: tmp_path / 'app')
    import app.ui.main_window as ui
    config = tmp_path / 'config'
    config.write_text('Host prod\n HostName example.com\n')
    original = config.read_bytes()
    window = MainWindow(config, tmp_path / 'groups.json')
    select_first_connection(window)
    assert window.disable_button.text() == 'Disable'
    window.disable_button.trigger()
    assert window.current_connection().disabled
    assert window.disable_button.text() == 'Enable'
    assert not window.connect_button.isEnabled()
    assert not window.copy_command_button.isEnabled()
    assert window.editor is None
    assert 'Disabled' in window.connection_list.currentItem().toolTip()
    window.populate_tray_menu()
    assert not window.tray_menu.actions()[0].isEnabled()
    calls = []
    monkeypatch.setattr(ui, 'launch_ssh_terminal', lambda *a, **kw: calls.append(a))
    window.connect_ssh()
    assert not calls
    window.disable_button.trigger()
    assert not window.current_connection().disabled
    assert window.connect_button.isEnabled()
    assert config.read_bytes() == original
    window.close()


def test_copy_host_config(app, tmp_path):
    config = tmp_path / 'config'
    config.write_text('Host prod\n HostName example.com\n IdentityFile ~/.ssh/key\nHost other\n HostName other.com\n')
    window = MainWindow(config, tmp_path / 'groups.json')
    window.select_connection('prod')
    window.copy_host_config()
    copied = app.clipboard().text()
    assert copied.startswith('# Export from SSH Manager ')
    assert ' IST\nHost prod\n' in copied
    assert ' IdentityFile ~/.ssh/key\n' in copied
    assert 'Host other' not in copied
    window.close()


@pytest.mark.parametrize('destination', ['email', 'messages'])
def test_share_host_opens_composer_without_sending(app, tmp_path, monkeypatch, destination):
    from PySide6.QtCore import QUrl, QUrlQuery
    import app.ui.main_window as ui
    config = tmp_path / 'config'
    config.write_text('Host prod\n HostName example.com\n IdentityFile "~/key & one"\n')
    window = MainWindow(config, tmp_path / 'groups.json')
    window.select_connection('prod')
    urls = []
    monkeypatch.setattr(ui.QDesktopServices, 'openUrl', lambda url: urls.append(url) or True)
    window.share_host_config(destination)
    assert len(urls) == 1
    if destination == 'email':
        assert urls[0].scheme() == 'mailto'
        query = QUrlQuery(urls[0])
        assert query.queryItemValue('subject') == 'SSH Manager — prod'
        body = query.queryItemValue('body', QUrl.ComponentFormattingOption.FullyDecoded)
        assert body.startswith('# Export from SSH Manager ')
        assert 'Host prod\n' in body and '~/key & one' in body
    else:
        assert urls[0].scheme() == 'sms'
        assert 'Host prod\n' in app.clipboard().text()
        assert 'paste' in window.statusBar().currentMessage()
    window.close()


def test_share_menu_uses_system_apps(app, tmp_path, monkeypatch):
    import app.ui.main_window as ui
    config = tmp_path / 'config'
    config.write_text('Host prod\n HostName example.com\n')
    window = MainWindow(config, tmp_path / 'groups.json')
    window.select_connection('prod')
    shared = []
    class Service:
        def performWithItems_(self, items):
            shared.append(items)
    service = Service()
    monkeypatch.setattr(ui, 'sharing_services', lambda text: [('Mail', service), ('Notes', service)])
    callbacks = []
    monkeypatch.setattr(ui.QTimer, 'singleShot', lambda delay, callback: callbacks.append(callback))
    menu = ui.QMenu(window)
    window.populate_share_menu(menu)
    assert [a.text() for a in menu.actions() if not a.isSeparator()] == ['Copy to Clipboard', 'Mail', 'Notes']
    menu.actions()[-1].trigger()
    assert shared == []
    callbacks[0]()
    assert shared[0][0].startswith('# Export from SSH Manager ')
    assert 'Host prod\n' in shared[0][0]
    window.close()
