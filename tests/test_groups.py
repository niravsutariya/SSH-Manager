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


def test_interleaved_existing_group_definitions(tmp_path):
    path = tmp_path / 'config'
    work = '4E27D118-F7B0-4288-A75C-9E9CAD67EFBC'
    git = '02B1E224-03DE-4435-96BB-CFBE6F452064'
    path.write_text(f'#SSHM_GROUP:{work}:::Work\n'
                    f'Host prod\n HostName example.com\n #SSHMGroup {work}\n'
                    f'#SSHM_GROUP:{git}:::Git\n'
                    f'Host git\n HostName github.com\n #SSHMGroup {git}\n')
    original = path.read_bytes()
    assert groups.get_connection_groups(path) == {'prod': 'Work', 'git': 'Git'}
    assert [c.group for c in read_connections(path)] == ['Work', 'Git']
    assert path.read_bytes() == original
    duplicate_connection('prod', SSHConnection('copy', 'example.com', group='Work'), path)
    assert path.read_text().count(f'#SSHM_GROUP:{git}') == 1
    save_connection(SSHConnection('prod', 'updated.example.com', group='Work'), path)
    delete_connection('prod', path)
    assert groups.get_connection_groups(path) == {'copy': 'Work', 'git': 'Git'}
    groups.rename_group('Git', 'Source control', path)
    assert groups.load_group_data(path)['ids'][git] == 'Source control'


def test_sidebar_moves_preserve_ssh_directive_order(tmp_path):
    path = tmp_path / 'config'
    save_connection(SSHConnection('one', 'one.example.com', group='Work'), path)
    save_connection(SSHConnection('two', 'two.example.com', group='Work'), path)
    save_connection(SSHConnection('three', 'three.example.com', group='Personal'), path)
    def directives():
        return [line for line in path.read_text().splitlines() if line.strip() and not line.lstrip().startswith('#')]
    original = directives()
    ids = groups.load_group_data(path)['ids'].copy()
    groups.reorder_group('Personal', 'Work', path)
    assert groups.get_groups(path) == ['Personal', 'Work']
    assert groups.load_group_data(path)['ids'] == ids
    groups.move_connection('one', 'Personal', 'three', path)
    data = groups.load_group_data(path)
    assert data['assignments']['one'] == 'Personal'
    assert data['host_order']['one'] < data['host_order']['three']
    groups.move_connection('one', 'Ungrouped', path=path)
    assert 'one' not in groups.get_connection_groups(path)
    assert directives() == original
    duplicate_connection('three', SSHConnection('copy', 'three.example.com', group='Personal'), path)
    assert 'copy' not in groups.load_group_data(path)['host_order']
    delete_connection('three', path)
    assert 'three' not in groups.load_group_data(path)['host_order']


def test_sidebar_move_rejects_stale_snapshot(tmp_path):
    path = tmp_path / 'config'
    save_connection(SSHConnection('one', 'example.com', group='Work'), path)
    snapshot = get_file_hash(path)
    path.write_text(path.read_text() + '# external edit\n')
    original = path.read_bytes()
    with pytest.raises(ConfigChangedError):
        groups.move_connection('one', 'Ungrouped', path=path, expected_hash=snapshot)
    with pytest.raises(ConfigChangedError):
        groups.reorder_group('Work', path=path, expected_hash=snapshot)
    assert path.read_bytes() == original
