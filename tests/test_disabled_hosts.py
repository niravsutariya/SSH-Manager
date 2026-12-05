import pytest
from app.config.ssh_reader import read_connections
from app.config.ssh_writer import set_connection_disabled, save_connection, ConfigChangedError
from app.models.connection import SSHConnection
from app.services import group_service
from app.services.file_version_service import get_file_hash
from app.services.ssh_service import build_ssh_arguments


@pytest.fixture(autouse=True)
def isolated_backups(tmp_path, monkeypatch):
    monkeypatch.setattr('app.services.backup_service.get_app_config_directory', lambda: tmp_path / 'app')


@pytest.mark.parametrize('newline', ['\n', '\r\n'])
def test_disable_enable_preserves_bytes_and_neighbors(tmp_path, newline):
    path = tmp_path / 'config'
    content = newline.join(['# user comment', 'Host first', ' HostName one',
        ' IdentityFile "~/a key" # key', ' RemoteCommand bash', '',
        'Host second', ' HostName two', ''])
    path.write_bytes(content.encode())
    set_connection_disabled('first', True, path, expected_hash=get_file_hash(path))
    assert '#SSHMDisabled Host first' in path.read_text()
    assert '#SSHMDisabled  RemoteCommand bash' in path.read_text()
    first, second = read_connections(path)
    assert first.disabled and not second.disabled
    assert first.hostname == 'one' and first.identities() == ['~/a key']
    with pytest.raises(ValueError, match='Enable this host'):
        build_ssh_arguments(first, path)
    # Disabling the adjacent host must not nest or consume the first block.
    set_connection_disabled('second', True, path)
    set_connection_disabled('first', False, path)
    set_connection_disabled('second', False, path)
    assert path.read_bytes() == content.encode()


def test_disabled_metadata_survives_group_changes_and_neighbor_edit(tmp_path):
    path = tmp_path / 'config'
    save_connection(SSHConnection('first', 'one', group='Work', icon='server'), path)
    save_connection(SSHConnection('second', 'two'), path)
    set_connection_disabled('first', True, path)
    assert group_service.get_connection_groups(path)['first'] == 'Work'
    group_service.rename_group('Work', 'Personal', path)
    save_connection(SSHConnection('second', 'updated'), path)
    first = next(c for c in read_connections(path) if c.alias == 'first')
    assert first.disabled and first.group == 'Personal' and first.icon == 'server'
    with pytest.raises(ValueError, match='Enable this host'):
        save_connection(SSHConnection('first', 'replacement'), path)
    set_connection_disabled('first', False, path)
    assert not next(c for c in read_connections(path) if c.alias == 'first').disabled


def test_disable_rejects_stale_config(tmp_path):
    path = tmp_path / 'config'
    path.write_text('Host first\n HostName one\n')
    version = get_file_hash(path)
    path.write_text('Host first\n HostName changed\n')
    with pytest.raises(ConfigChangedError):
        set_connection_disabled('first', True, path, expected_hash=version)
    assert '#SSHMDisabled' not in path.read_text()


def test_saved_disabled_record_remains_disabled(tmp_path):
    path = tmp_path / 'config'
    save_connection(SSHConnection('first', 'one', disabled=True), path)
    assert read_connections(path)[0].disabled
    assert path.read_text().startswith('#SSHMDisabled Host first')


def test_openssh_ignores_disabled_host(tmp_path):
    import shutil
    import subprocess
    ssh = shutil.which('ssh')
    if not ssh:
        pytest.skip('OpenSSH unavailable')
    path = tmp_path / 'config'
    path.write_text('Host first\n HostName disabled.example.com\n RemoteCommand bash\n')
    set_connection_disabled('first', True, path)
    result = subprocess.run([ssh, '-G', '-F', str(path), 'first'], capture_output=True, text=True, check=True)
    assert 'hostname first\n' in result.stdout
    assert 'remotecommand bash\n' not in result.stdout
    set_connection_disabled('first', False, path)
    result = subprocess.run([ssh, '-G', '-F', str(path), 'first'], capture_output=True, text=True, check=True)
    assert 'hostname disabled.example.com\n' in result.stdout
    assert 'remotecommand bash\n' in result.stdout
