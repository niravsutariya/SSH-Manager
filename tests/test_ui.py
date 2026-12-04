import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import pytest
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox, QInputDialog
from app.config.ssh_reader import read_connections
from app.models.connection import SSHConnection
from app.services import backup_service, group_service
from app.ui.dialogs.connection_dialog import ConnectionDialog
from app.ui.main_window import MainWindow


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
    dialog.group_input.setCurrentText('Work')
    dialog.accept()
    assert dialog.result() == QDialog.DialogCode.Accepted
    assert dialog.get_connection().group == 'Work'
    edit = ConnectionDialog(['Work'], dialog.get_connection())
    assert edit.alias_input.isReadOnly()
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
    window.add_group_button.click()
    assert window.selected_group == 'Work'
    pending = SSHConnection('production', 'example.com', 'ubuntu', group='Work')
    monkeypatch.setattr(ConnectionDialog, 'get_connection', lambda self: pending)
    window.new_button.click()
    window.editor.accept()
    assert window.connection_list.count() == 1
    assert group_service.get_connection_groups(metadata) == {'production': 'Work'}
    window.new_button.click()
    window.editor.accept()
    assert len(errors) == 1  # Duplicate Add must not overwrite.
    window.editor.reject()
    errors.clear()
    window.connection_list.setCurrentRow(0)
    assert window.edit_button.isEnabled()
    pending = SSHConnection('production', 'updated.example.com', 'deploy', group='Work')
    window.edit_button.click()
    if window.editor is not None:
        window.editor.accept()
    assert read_connections(config)[0].hostname == 'updated.example.com'
    window.search_input.setText('missing')
    assert window.connection_list.count() == 0 and not window.delete_button.isEnabled()
    window.search_input.setText('DEPLOY')
    assert window.connection_list.count() == 1
    window.connection_list.setCurrentRow(0)
    monkeypatch.setattr(QMessageBox, 'question', lambda *args: QMessageBox.StandardButton.No)
    window.delete_button.click()
    assert len(read_connections(config)) == 1
    monkeypatch.setattr(QMessageBox, 'question', lambda *args: QMessageBox.StandardButton.Yes)
    window.delete_group_button.click()
    assert group_service.get_groups(metadata) == []
    assert read_connections(config)[0].alias == 'production'
    window.connection_list.setCurrentRow(0)
    window.delete_button.click()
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
    window.connection_list.setCurrentRow(0)
    window.connect_button.click()
    window.test_button.click()
    assert [kwargs['test_connection'] for _, kwargs in calls] == [False, True]
    assert all(args[0].alias == 'production' and args[1] == config for args, _ in calls)
    errors = []
    monkeypatch.setattr(QMessageBox, 'critical', lambda *args: errors.append(args))

    def fail(*args, **kwargs):
        raise RuntimeError('OpenSSH missing')

    monkeypatch.setattr(ui, 'launch_ssh_terminal', fail)
    window.connect_button.click()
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
    window.connection_list.setCurrentRow(0)
    assert not window.new_button.isEnabled()
    assert not window.edit_button.isEnabled() and not window.delete_button.isEnabled()
    assert window.connect_button.isEnabled() and window.test_button.isEnabled()
    assert window.validate_button.isEnabled()
    calls = []
    monkeypatch.setattr(ui, 'launch_ssh_terminal', lambda *args, **kwargs: calls.append(args))
    window.connect_button.click()
    assert calls
    monkeypatch.setattr(ui, 'get_effective_ssh_config', lambda *args: {'hostname': ['effective.example.com'], 'port': ['2222'], 'identityfile': ['one', 'two']})
    messages = []
    monkeypatch.setattr(QMessageBox, 'information', lambda *args: messages.append(args))
    window.validate_button.click()
    assert 'effective.example.com' in messages[0][2] and 'one\ntwo' in messages[0][2]
    assert config.read_text() == original
    window.close()


def test_explicit_read_only_mode(app, tmp_path):
    config = tmp_path / 'config'
    config.write_text('Host prod\n HostName example.com\n')
    window = MainWindow(config, tmp_path / 'groups.json', read_only=True)
    window.connection_list.setCurrentRow(0)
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
    group_service.create_group('Work', groups)
    group_service.assign_group('prod', 'Work', groups)
    window = MainWindow(config, groups)
    window.connection_list.setCurrentRow(0)
    monkeypatch.setattr(ui, 'launch_ssh_terminal', lambda *args, **kwargs: None)
    window.connect_button.click()
    timestamp = get_last_launched('prod', window.history_path)
    assert timestamp and 'Last launched' in window.last_connected_label.text()
    errors = []
    monkeypatch.setattr(QMessageBox, 'critical', lambda *args: errors.append(args))
    monkeypatch.setattr(QMessageBox, 'information', lambda *args: None)
    window.duplicate_button.click()
    window.editor.accept()
    assert {c.alias for c in read_connections(config)} == {'prod', 'prod-copy'}
    assert config.read_text().count(' ProxyCommand ssh -W %h:%p "gateway name"') == 2
    assert group_service.get_connection_groups(groups)['prod-copy'] == 'Work'
    assert get_last_launched('prod-copy', window.history_path) is None
    for row in range(window.connection_list.count()):
        window.connection_list.setCurrentRow(row)
        if window.current_connection().alias == 'prod':
            break
    monkeypatch.setattr(QInputDialog, 'getText', lambda *args, **kwargs: ('renamed', True))
    window.rename_button.click()
    assert {c.alias for c in read_connections(config)} == {'renamed', 'prod-copy'}
    assert group_service.get_connection_groups(groups)['renamed'] == 'Work'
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
    window.connection_list.setCurrentRow(0)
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
    window.connection_list.setCurrentRow(0)

    def fail(*args, **kwargs):
        raise RuntimeError('launch failed')

    monkeypatch.setattr(ui, 'launch_ssh_terminal', fail)
    monkeypatch.setattr(QMessageBox, 'critical', lambda *args: None)
    window.connect_button.click()
    assert not window.history_path.exists()
    window.close()


def test_stale_delete_warns_and_reloads_without_retry(app, tmp_path, monkeypatch):
    config = tmp_path / 'config'
    config.write_text('Host prod\n HostName original\n')
    window = MainWindow(config, tmp_path / 'groups.json')
    window.connection_list.setCurrentRow(0)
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
    window.connection_list.setCurrentRow(0)
    assert window.edit_button.isEnabled() and window.delete_button.isEnabled()
    assert [window.group_list.item(i).text() for i in range(window.group_list.count())] == ['All Connections']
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
    window.connection_list.setCurrentRow(0)
    window.delete_button.click()
    assert read_connections(config) == []
    assert prompts == ['Allow SSH configuration changes?', 'Allow SSH configuration changes?', 'Delete connection']
    window.close()


def test_no_group_dialog_uses_existing_metadata_value(app):
    dialog = ConnectionDialog(['Work'], SSHConnection('prod', 'example.com'))
    assert dialog.group_input.currentText() == 'No group'
    assert dialog.get_connection().group == 'Ungrouped'
    dialog.close()


def test_inline_editor_cancel_and_stale_draft(app, tmp_path, monkeypatch):
    config = tmp_path / 'config'
    original = 'Host prod\n HostName example.com\n'
    config.write_text(original)
    window = MainWindow(config, tmp_path / 'groups.json')
    window.show()
    window.connection_list.setCurrentRow(0)
    window.edit_button.click()
    assert not window.editor.isWindow()
    assert not window.sidebar.isEnabled()
    window.editor.hostname_input.setText('unsaved.example.com')
    window.editor.reject()
    assert window.editor is None and window.sidebar.isEnabled()
    assert config.read_text() == original
    window.connection_list.setCurrentRow(0)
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
    window.new_button.click()
    window.editor.alias_input.setText('new-server')
    window.editor.hostname_input.setText('example.com')
    window.editor.username_input.setText('deploy')
    window.editor.accept()
    assert window.editor is None
    assert read_connections(config)[0].username == 'deploy'
    window.close()


def test_toolbar_search_and_draft_protection(app, tmp_path):
    config = tmp_path / 'config'
    config.write_text('Host production\n HostName prod.example.com\nHost staging\n HostName stage.example.com\n')
    window = MainWindow(config, tmp_path / 'groups.json')
    window.show()
    assert window.action_bar.isAncestorOf(window.search_input)
    window.search_input.setText('staging')
    assert window.connection_list.count() == 1
    window.find_action.trigger()
    assert window.search_input.selectedText() == 'staging'
    window.connection_list.setCurrentRow(0)
    window.edit_button.click()
    assert not window.search_input.isEnabled()
    window.editor.reject()
    assert window.search_input.isEnabled()
    window.search_input.clear()
    assert window.connection_list.count() == 2
    window.close()
