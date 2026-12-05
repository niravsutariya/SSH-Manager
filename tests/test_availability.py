import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import threading
import time
from contextlib import nullcontext

import pytest
from PySide6.QtWidgets import QApplication, QListWidgetItem
from PySide6.QtCore import Qt

from app.models.connection import SSHConnection
from app.services import availability_service as availability, ssh_service as ssh
from app.ui.connection_sidebar import ConnectionSidebar, STATUS_ROLE


def wait_for(app, predicate):
    deadline = time.monotonic() + 3
    while not predicate() and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.005)
    assert predicate()


def test_tcp_probe_and_proxy_skip(monkeypatch, tmp_path):
    effective = {'hostname': ['resolved.example'], 'port': ['2222']}
    monkeypatch.setattr(ssh, 'get_effective_ssh_config', lambda *args: effective)
    calls = []
    def connect(endpoint, timeout):
        calls.append((endpoint, timeout))
        return nullcontext()
    monkeypatch.setattr(ssh.socket, 'create_connection', connect)
    assert ssh.check_host_availability('alias', tmp_path / 'config') is True
    assert calls == [(('resolved.example', 2222), 3)]
    for proxy in ('proxyjump', 'proxycommand'):
        effective[proxy] = ['jump-host']
        assert ssh.check_host_availability('alias', tmp_path / 'config') is False
        del effective[proxy]
    assert len(calls) == 1
    def refuse(*args, **kwargs):
        raise OSError('Connection refused')
    monkeypatch.setattr(ssh.socket, 'create_connection', refuse)
    with pytest.raises(RuntimeError, match='Connection refused'):
        ssh.check_host_availability('alias', tmp_path / 'config')


def test_background_states_sidebar_and_stale_results(monkeypatch, tmp_path):
    app = QApplication.instance() or QApplication([])
    monitor = availability.AvailabilityMonitor()
    sidebar = ConnectionSidebar()
    hosts = [SSHConnection(alias) for alias in ('up', 'down', 'proxy', 'disabled')]
    hosts[-1].disabled = True
    for host in hosts:
        item = QListWidgetItem(host.alias)
        item.setData(Qt.ItemDataRole.UserRole, host)
        sidebar.addItem(item)
    monitor.changed.connect(sidebar.set_availability)
    gate = threading.Event()
    threads = []
    def probe(alias, path):
        threads.append(threading.get_ident())
        assert gate.wait(3)
        if alias == 'down':
            raise RuntimeError('Connection refused')
        return alias != 'proxy'
    monkeypatch.setattr(availability, 'check_host_availability', probe)
    try:
        monitor.configure(hosts, tmp_path / 'config', True)
        app.processEvents()  # Workers remain blocked; the GUI thread is free.
        assert sidebar.item(0).data(STATUS_ROLE) == 'checking'
        assert sidebar.item(3).data(STATUS_ROLE) is None
        gate.set()
        wait_for(app, lambda: not monitor.pending)
        assert [sidebar.item(i).data(STATUS_ROLE) for i in range(3)] == [
            'available', 'unavailable', 'unknown']
        assert 'Connection refused' in sidebar.item(1).toolTip()
        assert 'ProxyJump' in sidebar.item(2).data(Qt.ItemDataRole.AccessibleDescriptionRole)
        assert all(t != threading.get_ident() for t in threads)
        assert monitor.timer.isActive()
        old_token = monitor.token
        monitor.configure(hosts, tmp_path / 'config', False)
        monitor.receive(old_token, 'up', 'unavailable', 'stale result')
        assert sidebar.item(0).data(STATUS_ROLE) == 'available'
        assert not monitor.timer.isActive()
        assert not monitor.pending
    finally:
        gate.set()
        monitor.stop()
        availability._POOL.waitForDone(3000)
        sidebar.close()


def test_setting_refresh_and_filter_preserve_status(monkeypatch, tmp_path):
    from app.ui.main_window import MainWindow
    app = QApplication.instance() or QApplication([])
    config = tmp_path / 'config'
    config.write_text('Host production\n HostName example.com\n')
    monkeypatch.setattr(availability, 'check_host_availability', lambda *args: True)
    window = MainWindow(config, tmp_path / 'groups.json')
    try:
        assert window.settings['check_host_availability'] is True
        assert window.connection_list.item(0).data(STATUS_ROLE) == 'checking'
        wait_for(app, lambda: not window.availability_monitor.pending)
        window.search_input.setText('prod')
        assert window.connection_list.item(0).data(STATUS_ROLE) == 'available'
        window.reload()
        assert window.connection_list.item(0).data(STATUS_ROLE) == 'checking'
        wait_for(app, lambda: not window.availability_monitor.pending)
        window.change_setting('check_host_availability', False)
        assert window.connection_list.item(0).data(STATUS_ROLE) is None
        assert not window.availability_monitor.timer.isActive()
    finally:
        window.close()
        availability._POOL.waitForDone(3000)


def test_group_cards_receive_and_clear_live_status():
    from PySide6.QtWidgets import QLabel
    from app.ui.group_details import GroupDetails
    app = QApplication.instance() or QApplication([])
    group = GroupDetails()
    monitor = availability.AvailabilityMonitor()
    monitor.changed.connect(group.set_availability)
    host = SSHConnection('production', hostname='example.com')
    group.set_group('Work', [host], True, {'production': ('checking', 'Checking SSH port…')})
    card = group.cards[0][0]
    label = card.findChild(QLabel, 'availabilityStatus')
    assert label.text() == 'production'
    assert '#896600' in label.styleSheet()
    monitor.changed.emit('production', 'available', 'SSH port accepts connections.')
    app.processEvents()
    assert label.text() == 'production'
    assert '#2e7d42' in label.styleSheet()
    assert 'SSH port accepts connections.' in card.toolTip()
    assert card.accessibleDescription() == 'SSH port accepts connections.'
    group.set_availability('production', None, '')
    assert 'background: transparent' in label.styleSheet()
    assert not card.accessibleDescription()
    assert 'SSH port accepts connections.' not in card.toolTip()
    monitor.stop()
    group.close()
