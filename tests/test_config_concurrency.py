import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest
from app.config import ssh_writer as writer
from app.models.connection import SSHConnection
from app.services import backup_service
from app.services.config_lock_service import lock_ssh_config
from app.services.file_version_service import get_file_hash, has_file_changed
from app.services.key_validation_service import validate_private_key_path
from app.services.connection_management import import_into_config, rename_managed_connection
from app.services.export_service import export_connections


@pytest.fixture(autouse=True)
def backups(tmp_path, monkeypatch):
    monkeypatch.setattr(backup_service, 'get_app_config_directory', lambda: tmp_path / 'data')


def test_hash_tracks_content_not_timestamp(tmp_path):
    path = tmp_path / 'config'
    assert get_file_hash(path) is None
    path.write_bytes(b'Host old\n')
    version = get_file_hash(path)
    before = path.stat()
    assert not has_file_changed(path, version)
    path.write_bytes(b'Host new\n')
    os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
    assert has_file_changed(path, version)
    with pytest.raises(ValueError):
        get_file_hash(tmp_path)


@pytest.mark.parametrize('operation', ['save', 'delete', 'rename', 'duplicate', 'import'])
def test_all_mutations_reject_stale_snapshot(tmp_path, operation):
    config = tmp_path / 'config'
    config.write_text('Host old\n HostName original\n')
    version = get_file_hash(config)
    external = b'Host old\n HostName external\n'
    config.write_bytes(external)
    imported = tmp_path / 'import.json'
    export_connections([SSHConnection('new', 'example.com')], imported)
    actions = {
        'save': lambda: writer.save_connection(SSHConnection('old', 'wrong'), config, version),
        'delete': lambda: writer.delete_connection('old', config, version),
        'rename': lambda: rename_managed_connection('old', 'new', config, tmp_path/'groups.json', tmp_path/'history.json', version),
        'duplicate': lambda: writer.duplicate_connection('old', SSHConnection('new', 'wrong'), config, version),
        'import': lambda: import_into_config(imported, config, tmp_path/'groups.json', version),
    }
    with pytest.raises(writer.ConfigChangedError):
        actions[operation]()
    assert config.read_bytes() == external
    assert not (tmp_path / 'data').exists()
    assert not (tmp_path / 'groups.json').exists()


def test_expected_missing_file_is_not_unspecified(tmp_path):
    config = tmp_path / 'config'
    writer.save_connection(SSHConnection('first', 'example.com'), config, None)
    with pytest.raises(writer.ConfigChangedError):
        writer.save_connection(SSHConnection('second', 'example.com'), config, None)
    writer.save_connection(SSHConnection('second', 'example.com'), config)


def test_change_between_precheck_and_read_is_rejected(tmp_path, monkeypatch):
    config = tmp_path / 'config'
    config.write_text('Host old\n HostName original\n')
    version = get_file_hash(config)
    check = writer.check_version
    def change(path, expected):
        check(path, expected)
        path.write_text('Host old\n HostName external\n')
    monkeypatch.setattr(writer, 'check_version', change)
    with pytest.raises(writer.ConfigChangedError):
        writer.save_connection(SSHConnection('old', 'wrong'), config, version)
    assert 'external' in config.read_text()


def test_lock_excludes_another_process_and_releases(tmp_path):
    config = tmp_path / 'config'
    code = '''import sys
from pathlib import Path
from app.services.config_lock_service import lock_ssh_config
with lock_ssh_config(Path(sys.argv[1])):
    print('locked', flush=True)
    sys.stdin.readline()
'''
    process = subprocess.Popen([sys.executable, '-c', code, str(config)], stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert process.stdout.readline().strip() == 'locked'
        with pytest.raises(RuntimeError, match='busy'):
            with lock_ssh_config(config, timeout=0.1):
                pytest.fail('Second process obtained lock')
    finally:
        process.communicate('\n', timeout=10)
    assert process.returncode == 0
    with lock_ssh_config(config, timeout=0.1):
        assert config.with_name('config.ssh-manager.lock').is_file()
    assert not config.exists()


def test_symlink_config_and_lock_are_rejected(tmp_path):
    target = tmp_path / 'target'
    target.write_text('Host old\n HostName example.com\n')
    link = tmp_path / 'config'
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip('Symlinks unavailable for this account')
    with pytest.raises(ValueError, match='Symbolic'):
        get_file_hash(link)
    with pytest.raises(ValueError):
        writer.rename_connection('old', 'new', link)
    link.unlink()
    lock = tmp_path / 'config.ssh-manager.lock'
    lock.unlink(missing_ok=True)
    lock.symlink_to(target)
    with pytest.raises(ValueError, match='lock'):
        writer.save_connection(SSHConnection('new', 'example.com'), link)
    assert target.read_text().startswith('Host old')


def test_private_files_and_key_warnings(tmp_path):
    config = tmp_path / 'config'
    config.write_text('Host old\n HostName example.com\n')
    writer.rename_connection('old', 'new', config)
    backup = next((tmp_path / 'data/backups').glob('*.bak'))
    key = tmp_path / 'key'
    key.touch()
    if os.name == 'posix':
        assert stat.S_IMODE(backup.stat().st_mode) == 0o600
        key.chmod(0o644)
        assert any('too broad' in s for s in validate_private_key_path(str(key)))
        assert stat.S_IMODE(key.stat().st_mode) == 0o644
        key.chmod(0o600)
    assert validate_private_key_path(str(key)) == []
    assert 'does not exist' in validate_private_key_path(str(tmp_path / 'missing'))[0]
    assert 'regular file' in validate_private_key_path(str(tmp_path))[0]
    assert 'expands' in validate_private_key_path('%d/.ssh/key')[0]


def test_import_stops_on_external_change_between_entries(tmp_path, monkeypatch):
    import app.services.connection_management as management
    config, exported, groups = (tmp_path / n for n in ('config', 'export.json', 'groups.json'))
    export_connections([SSHConnection('first', 'one'), SSHConnection('second', 'two')], exported)
    save = management._save_connection_unlocked
    def external_edit(connection, path, expected_hash):
        saved_hash = save(connection, path, expected_hash)
        config.write_text('Host external\n HostName preserved\n')
        return saved_hash
    monkeypatch.setattr(management, '_save_connection_unlocked', external_edit)
    with pytest.raises(writer.ConfigChangedError, match='Saved 1'):
        import_into_config(exported, config, groups, expected_hash=None)
    assert config.read_text() == 'Host external\n HostName preserved\n'
