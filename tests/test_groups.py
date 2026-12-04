import json
import shutil
import subprocess
from uuid import UUID
import pytest
from app.services import group_service as groups, backup_service
from app.config.ssh_reader import read_connections
from app.config.ssh_writer import save_connection, duplicate_connection, rename_connection, delete_connection, ConfigChangedError
from app.services.file_version_service import get_file_hash
from app.models.connection import SSHConnection


@pytest.fixture(autouse=True)
def backups(tmp_path, monkeypatch):
    monkeypatch.setattr(backup_service, 'get_app_config_directory', lambda: tmp_path / 'data')


def test_group_lifecycle_uuid_and_atomic_connection(tmp_path):
    path = tmp_path / 'config'
    save_connection(SSHConnection('prod', 'example.com', group='Work'), path)
    data = groups.load_group_data(path)
    identifier = next(iter(data['ids']))
    assert UUID(identifier)
    assert f'#SSHM_GROUP:{identifier}:::Work' in path.read_text()
    assert f'#SSHMGroup {identifier}' in path.read_text()
    groups.rename_group('Work', 'OTL', path)
    assert groups.load_group_data(path)['ids'] == {identifier: 'OTL'}
    assert read_connections(path)[0].group == 'OTL'
    duplicate_connection('prod', SSHConnection('copy', 'example.com', group='OTL'), path)
    rename_connection('prod', 'renamed', path)
    assert groups.get_connection_groups(path) == {'copy': 'OTL', 'renamed': 'OTL'}
    delete_connection('copy', path)
    assert groups.get_connection_groups(path) == {'renamed': 'OTL'}
    groups.delete_group('OTL', path)
    assert read_connections(path)[0].alias == 'renamed'
    assert '#SSHM' not in path.read_text()


def test_legacy_migration_idempotent_and_preserves_source(tmp_path):
    config, legacy = tmp_path / 'config', tmp_path / 'groups.json'
    config.write_text('Host prod\n HostName example.com\n # user comment\n #SSHMIcon server\n')
    original = json.dumps({'groups': ['Work', 'Empty'], 'assignments': {'prod': 'Work'}})
    legacy.write_text(original)
    groups.migrate_legacy_groups(legacy, config)
    migrated = config.read_bytes()
    groups.migrate_legacy_groups(legacy, config)
    assert config.read_bytes() == migrated
    assert legacy.read_text() == original
    assert set(groups.get_groups(config)) == {'Work', 'Empty'}
    assert '# user comment\n #SSHMIcon server' in config.read_text()
    assert groups.get_connection_groups(config) == {'prod': 'Work'}


def test_migration_failure_does_not_partially_write(tmp_path):
    config, legacy = tmp_path / 'config', tmp_path / 'groups.json'
    config.write_text('Host prod\n HostName example.com\n')
    legacy.write_text(json.dumps({'prod': 'Work', 'missing': 'Other'}))
    before = config.read_bytes()
    with pytest.raises(ValueError):
        groups.migrate_legacy_groups(legacy, config)
    assert config.read_bytes() == before


@pytest.mark.parametrize('content', [
    '#SSHM_GROUP:bad:::Work\n',
    '#SSHM_GROUP:4E27D118-F7B0-4288-A75C-9E9CAD67EFBC:::Work\n' * 2,
    'Host prod\n #SSHMGroup 4E27D118-F7B0-4288-A75C-9E9CAD67EFBC\n',
    'Host prod\n #SSHM_GROUP:4E27D118-F7B0-4288-A75C-9E9CAD67EFBC:::Work\n',
])
def test_invalid_group_metadata_preserved(tmp_path, content):
    config = tmp_path / 'config'
    config.write_text(content)
    with pytest.raises(ValueError):
        groups.create_group('Other', config)
    assert config.read_text() == content


def test_stale_and_unsupported_group_writes(tmp_path):
    path = tmp_path / 'config'
    path.write_text('Host prod\n HostName example.com\n')
    old = get_file_hash(path)
    path.write_text('Include config.d/*\n')
    with pytest.raises(ConfigChangedError):
        groups.create_group('Work', path, expected_hash=old)
    with pytest.raises(ValueError, match='Include'):
        groups.create_group('Work', path)
    assert path.read_text() == 'Include config.d/*\n'


def test_crlf_and_openssh_effective_settings(tmp_path):
    path = tmp_path / 'config'
    path.write_bytes(b'# ordinary comment\r\nHost prod\r\n HostName example.com\r\n User deploy\r\n')
    ssh = shutil.which('ssh')
    def effective():
        return subprocess.run([ssh, '-G', '-F', str(path), 'prod'], capture_output=True, text=True, check=True).stdout
    before = effective() if ssh else None
    groups.create_group('Work', path)
    groups.assign_group('prod', 'Work', path)
    assert b'\n' not in path.read_bytes().replace(b'\r\n', b'')
    if ssh:
        assert effective() == before


def test_group_and_connection_saved_with_one_backup(tmp_path):
    path = tmp_path / 'config'
    path.write_text('Host prod\n HostName old.example.com\n # keep me\n')
    original = path.read_bytes()
    save_connection(SSHConnection('prod', 'new.example.com', group='Work'), path)
    backups = list((tmp_path / 'data' / 'backups').glob('*.bak'))
    assert len(backups) == 1 and backups[0].read_bytes() == original
    assert read_connections(path)[0].group == 'Work'
    assert '# keep me' in path.read_text()


def test_repeated_migration_does_not_restore_deleted_groups(tmp_path):
    path, legacy = tmp_path / 'config', tmp_path / 'groups.json'
    path.write_text('Host prod\n HostName example.com\n')
    legacy.write_text(json.dumps({'prod': 'Work'}))
    groups.migrate_legacy_groups(legacy, path)
    groups.delete_group('Work', path)
    groups.migrate_legacy_groups(legacy, path)
    assert groups.get_groups(path) == []
