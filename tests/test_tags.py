import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import pytest
from PySide6.QtWidgets import QApplication
from app.config.ssh_reader import read_connections
from app.config.ssh_writer import save_connection, set_connection_tags, duplicate_connection, delete_connection, ConfigChangedError
from app.config.tags import parse_tags, select_tag
from app.models.connection import SSHConnection
from app.services import backup_service, tag_service
from app.services.export_service import export_host_config
from app.services.settings_service import DEFAULT_SETTINGS


@pytest.fixture(autouse=True)
def isolated_backups(tmp_path, monkeypatch):
    monkeypatch.setattr(backup_service, 'get_app_config_directory', lambda: tmp_path / 'app')


def test_tags_round_trip_and_editor_save(tmp_path):
    config = tmp_path / 'config'
    config.write_text('Host prod\n    HostName example.com\n    #SSHMIcon server\nHost other\n    HostName other\n')
    set_connection_tags('prod', ['Production'], config)
    text = config.read_text()
    assert '    #SSHMIcon server\n    #SSHMTags Production\n' in text
    prod = read_connections(config)[0]
    assert prod.tags == ['Production'] and prod.icon == 'server'
    prod.username = 'deploy'
    save_connection(prod, config, original_alias='prod')
    assert read_connections(config)[0].tags == ['Production']
    assert text.count('#SSHMTags') == config.read_text().count('#SSHMTags') == 1
    set_connection_tags('prod', [], config)
    assert '#SSHMTags' not in config.read_text()


def test_tags_follow_duplicate_delete_and_share(tmp_path):
    config = tmp_path / 'config'
    save_connection(SSHConnection('prod', 'example.com', tags=['Blue']), config)
    duplicate_connection('prod', SSHConnection('copy', 'example.com', tags=['Blue']), config)
    assert [c.tags for c in read_connections(config)] == [['Blue'], ['Blue']]
    assert config.read_text().count('#SSHMTags') == 2
    assert '#SSHMTags' not in export_host_config('prod', config)
    delete_connection('copy', config)
    assert config.read_text().count('#SSHMTags') == 1


def test_tag_writes_check_version_and_validate(tmp_path):
    config = tmp_path / 'config'
    config.write_text('Host prod\n    HostName example.com\n')
    with pytest.raises(ConfigChangedError):
        set_connection_tags('prod', ['Red'], config, expected_hash='stale')
    for bad in (['bad,name'], ['Red', 'Blue'], [' x']):
        with pytest.raises(ValueError):
            set_connection_tags('prod', bad, config)
    assert '#SSHMTags' not in config.read_text()
    assert parse_tags(' !bad, Red, Blue') == ['Red']
    assert select_tag([], 'Red') == ['Red']
    assert select_tag(['Red'], 'Blue') == ['Blue']
    assert select_tag(['Red'], 'red') == []


def test_tag_catalog():
    settings = dict(DEFAULT_SETTINGS)
    assert tag_service.favorite_tags(settings) == ['Red', 'Pink', 'Yellow', 'Green', 'Blue', 'Purple', 'Gray']
    settings = tag_service.add_custom_tag(settings, 'Prod', '#AA00FF')
    assert tag_service.all_tags(settings)['Prod'] == '#aa00ff'
    assert tag_service.favorite_tags(settings)[-1] == 'Prod'
    with pytest.raises(ValueError):
        tag_service.add_custom_tag(settings, 'red', '#000000')
    settings = tag_service.set_favorite(settings, 'Prod', True, 0)
    assert tag_service.favorite_tags(settings)[0] == 'Prod'
    settings = tag_service.delete_custom_tag(settings, 'Prod')
    assert 'Prod' not in tag_service.all_tags(settings) and 'Prod' not in tag_service.favorite_tags(settings)
    assert tag_service.tag_color('Unknown', settings).startswith('#')


def test_tag_menu_and_manager(tmp_path):
    app = QApplication.instance() or QApplication([])
    from app.ui.main_window import MainWindow
    config = tmp_path / 'config'
    config.write_text('Host prod\n    HostName example.com\n')
    (tmp_path / 'config.settings.json').write_text('{"check_host_availability": false}')
    window = MainWindow(config, tmp_path / 'groups.json')
    window.show()
    app.processEvents()
    assert window.toggle_tag('prod', 'Green')
    assert read_connections(config)[0].tags == ['Green']
    window.open_tag_manager('prod')
    overlay = window.tag_manager
    assert overlay is not None and not window.centralWidget().isEnabled()
    overlay.name_input.setText('Production')
    overlay.add_tag()
    overlay.toggle('Production')
    # Cancel discards the draft: no config or settings changes.
    overlay.cancel_button.click()
    app.processEvents()
    assert window.tag_manager is None and window.centralWidget().isEnabled()
    assert read_connections(config)[0].tags == ['Green']
    assert 'Production' not in window.settings['custom_tags']
    window.open_tag_manager('prod')
    overlay = window.tag_manager
    overlay.name_input.setText('Production')
    overlay.add_tag()
    overlay.toggle('Production')
    assert overlay.tags == ['Production']  # Replaces Green: one tag per host.
    overlay.done_button.click()
    app.processEvents()
    assert window.tag_manager is None
    assert read_connections(config)[0].tags == ['Production']
    assert 'Production' in tag_service.favorite_tags(window.settings)
    window.close()


@pytest.mark.parametrize('button', ['cancel_button', 'done_button'])
def test_tag_manager_closes_after_opening_from_host_menu(tmp_path, button):
    from PySide6.QtCore import QEvent, QTimer
    from app.ui.main_window import MainWindow
    from app.ui.tags import TagMenuRow
    app = QApplication.instance() or QApplication([])
    config = tmp_path / 'config'
    config.write_text('Host prod\n    HostName example.com\n')
    (tmp_path / 'config.settings.json').write_text('{"check_host_availability": false}')
    window = MainWindow(config, tmp_path / 'groups.json')
    window.show()
    app.processEvents()
    window.connection_list.setCurrentRow(0)

    def click_add():
        for widget in app.topLevelWidgets():
            if rows := widget.findChildren(TagMenuRow):
                rows[0].add_button.click()
                return
    QTimer.singleShot(0, click_add)
    window.show_connection_menu(window.connection_list.visualItemRect(window.connection_list.item(0)).center())
    # The context menu is deleted after it closes, while the modal is still open.
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
    window.tag_manager.toggle('Red')
    getattr(window.tag_manager, button).click()
    app.processEvents()
    assert window.tag_manager is None and window.centralWidget().isEnabled()
    assert read_connections(config)[0].tags == (['Red'] if button == 'done_button' else [])
    window.close()
