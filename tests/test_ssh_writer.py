import os
import shutil
import stat
import subprocess

import pytest

from app.config import ssh_writer
from app.config.ssh_reader import read_connections
from app.config.ssh_writer import delete_connection, save_connection
from app.models.connection import SSHConnection
from app.services import backup_service


@pytest.fixture(autouse=True)
def isolated_backups(tmp_path, monkeypatch):
    monkeypatch.setattr(backup_service, "get_app_config_directory", lambda: tmp_path / "app")


def test_create_connection(tmp_path):
    path = tmp_path / ".ssh" / "config"
    connection = SSHConnection("production", "192.168.1.100", "ubuntu", 2222, "~/key #1")
    save_connection(connection, path)
    loaded = read_connections(path)[0]
    assert loaded.identities() == connection.identities()
    assert loaded.alias == connection.alias and loaded.hostname == connection.hostname
    assert not (tmp_path / "app" / "backups").exists()
    if os.name != "nt":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_update_preserves_unrelated_content(tmp_path):
    path = tmp_path / "config"
    tail = ('Host staging\r\n HostName staging.example.com\r\n'
            'Host *\r\n ServerAliveCountMax 3\r\n')
    path.write_bytes(('# Intro\r\nHost production # alias\r\n'
                      ' HostName old.example.com # hostname\r\n'
                      ' User old\r\n IdentityFile old_key\r\n'
                      ' ServerAliveInterval 60\r\n# Next server\r\n' + tail).encode())
    if os.name != "nt":
        path.chmod(0o640)
    save_connection(SSHConnection("production", "new.example.com"), path)
    result = path.read_bytes().decode()
    assert result.endswith(tail)
    assert '# Intro\r\nHost production # alias\r\n' in result
    assert '# hostname\r\n' in result and '# Next server\r\n' in result
    assert ' ServerAliveInterval 60\r\n' in result
    assert 'old_key' not in result and 'User old' not in result
    assert '\n' not in result.replace('\r\n', '')
    if os.name != "nt":
        assert stat.S_IMODE(path.stat().st_mode) == 0o640


def test_delete_preserves_comments_and_other_sections(tmp_path):
    path = tmp_path / "config"
    tail = 'Host staging\n HostName staging.example.com\n'
    path.write_text('# Intro\nHost production # alias\n HostName old # host\n'
                    ' ProxyJump gateway\n# Keep\n' + tail, encoding="utf-8")
    delete_connection("production", path)
    result = path.read_text()
    assert result.endswith(tail)
    assert all(comment in result for comment in ('# Intro', '# alias', '# host', '# Keep'))
    assert 'ProxyJump' not in result and 'Host production' not in result
    with pytest.raises(ValueError):
        delete_connection("missing", path)


def test_multi_pattern_alias_is_rejected(tmp_path):
    path = tmp_path / "config"
    original = 'Host production staging\n HostName shared.example.com\nHost *\n Port 2222\n'
    path.write_text(original, encoding="utf-8")
    with pytest.raises(ValueError):
        delete_connection("production", path)
    with pytest.raises(ValueError, match="multi-pattern"):
        save_connection(SSHConnection("production", "new.example.com"), path)
    assert path.read_text() == original


def test_backups_and_atomic_failure(tmp_path, monkeypatch):
    path = tmp_path / "config"
    original = b'Host production\n HostName old.example.com\n'
    path.write_bytes(original)
    save_connection(SSHConnection("production", "new.example.com"), path)
    backups = list((tmp_path / "app" / "backups").glob("*.bak"))
    assert len(backups) == 1 and backups[0].read_bytes() == original
    updated = path.read_bytes()

    def fail(*args):
        raise OSError("simulated failure")

    with monkeypatch.context() as patch:
        patch.setattr(ssh_writer.os, "replace", fail)
        with pytest.raises(OSError):
            delete_connection("production", path)
    assert path.read_bytes() == updated
    assert sorted(p.name for p in tmp_path.iterdir()) == ["app", "config", "config.ssh-manager.lock"]
    with monkeypatch.context() as patch:
        patch.setattr(ssh_writer, "create_backup", fail)
        with pytest.raises(OSError):
            delete_connection("production", path)
    assert path.read_bytes() == updated
    delete_connection("production", path)
    assert any(p.read_bytes() == updated for p in (tmp_path / "app" / "backups").glob("*.bak"))


def test_ambiguous_edits_rejected(tmp_path):
    path = tmp_path / "config"
    for original in ('Host production\nHost production\n',
                     'Host production\n Include extras\n',
                     'Host production\n User one\n User two\n',
                     'Host production\n HostName "broken\n'):
        path.write_text(original, encoding="utf-8")
        for action in (lambda: save_connection(SSHConnection("production", "new"), path),
                       lambda: delete_connection("production", path)):
            with pytest.raises(ValueError):
                action()
            assert path.read_text() == original
    assert not (tmp_path / "app").exists()


def test_validation(tmp_path):
    path = tmp_path / "config"
    invalid = [SSHConnection(alias, "example.com") for alias in ('*', 'a b', '!prod', 'x\nHost bad')]
    invalid += [SSHConnection("prod", "example.com", port=p) for p in (0, 65536, True, "22")]
    invalid += [SSHConnection("prod", ""), SSHConnection("prod", "good\nHost bad"),
                SSHConnection("prod", "good", identity_file="bad\x00")]
    for connection in invalid:
        with pytest.raises(ValueError):
            save_connection(connection, path)
    assert not path.exists()


def test_generated_config_with_openssh(tmp_path):
    ssh = shutil.which("ssh")
    if ssh is None:
        pytest.skip("System OpenSSH is not installed")
    path = tmp_path / "config"
    path.write_text('Host *\n Port 2222\n', encoding="utf-8")
    connection = SSHConnection("test-server", "example.com", "ubuntu", 22, "~/key with # spaces")
    save_connection(connection, path)
    result = subprocess.run([ssh, "-G", "-F", str(path), connection.alias],
                            text=True, capture_output=True, timeout=10, check=True)
    assert 'hostname example.com\n' in result.stdout
    assert 'user ubuntu\n' in result.stdout
    assert 'port 22\n' in result.stdout
    assert 'identityfile ~/key with # spaces\n' in result.stdout


@pytest.mark.parametrize('directive', ['Include extras/*', 'iNcLuDe=extras/*', 'Match host production', 'mAtCh=all'])
def test_file_wide_guard_blocks_every_mutation(tmp_path, directive):
    path = tmp_path / 'config'
    original = f'Host production\n HostName old.example.com\nHost other\n {directive}\n'.encode()
    path.write_bytes(original)
    for action in (lambda: save_connection(SSHConnection('production', 'new.example.com'), path),
                   lambda: save_connection(SSHConnection('new', 'new.example.com'), path),
                   lambda: delete_connection('production', path)):
        with pytest.raises(ValueError, match='Include|Match'):
            action()
        assert path.read_bytes() == original
    assert not (tmp_path / 'app').exists()


def test_comments_are_not_directives_and_globals_stay_first(tmp_path):
    path = tmp_path / 'config'
    original = '# Include ignored\nServerAliveInterval 15\nHost *\n Port 2222\n'
    path.write_text(original)
    save_connection(SSHConnection('prod', 'example.com'), path)
    content = path.read_text()
    assert content.startswith('# Include ignored\nServerAliveInterval 15\nHost prod\n')
    assert content.endswith('Host *\n Port 2222\n')


def test_change_during_backup_is_not_overwritten(tmp_path, monkeypatch):
    path = tmp_path / 'config'
    path.write_text('Host prod\n HostName old\n')
    external = b'Host prod\n HostName externally-changed\n'
    original_backup = ssh_writer.create_backup

    def change_after_backup(path):
        backup = original_backup(path)
        path.write_bytes(external)
        return backup

    monkeypatch.setattr(ssh_writer, 'create_backup', change_after_backup)
    with pytest.raises(ssh_writer.ConfigChangedError, match='changed'):
        save_connection(SSHConnection('prod', 'new'), path)
    assert path.read_bytes() == external
    assert sorted(p.name for p in tmp_path.iterdir()) == ['app', 'config', 'config.ssh-manager.lock']


@pytest.mark.parametrize('fields', [dict(alias='-option'), dict(hostname='host name'), dict(hostname='-bad'), dict(username='two names')])
def test_stronger_connection_validation(tmp_path, fields):
    values = {'alias': 'prod', 'hostname': 'example.com', **fields}
    with pytest.raises(ValueError):
        save_connection(SSHConnection(**values), tmp_path / 'config')


def test_atomic_rename_preserves_body_and_backup(tmp_path, monkeypatch):
    path = tmp_path / 'config'
    original = b'# intro\r\nHost production # header\r\n HostName example.com\r\n ProxyCommand ssh -W %h:%p gateway\r\n IdentityFile one\r\n'
    path.write_bytes(original)
    ssh_writer.rename_connection('production', 'renamed', path)
    expected = original.replace(b'Host production', b'Host renamed')
    assert path.read_bytes() == expected
    backups = list((tmp_path / 'app' / 'backups').glob('*.bak'))
    assert len(backups) == 1 and backups[0].read_bytes() == original

    def fail(*args):
        raise OSError('replace failed')

    monkeypatch.setattr(ssh_writer.os, 'replace', fail)
    with pytest.raises(OSError):
        ssh_writer.rename_connection('renamed', 'third', path)
    assert path.read_bytes() == expected


def test_rename_collision_and_unsafe_config(tmp_path):
    path = tmp_path / 'config'
    for content, target in [('Host old\nHost exists other\n', 'EXISTS'),
                            ('Include more\nHost old\n', 'new'), ('Match all\nHost old\n', 'new')]:
        path.write_text(content)
        with pytest.raises(ValueError):
            ssh_writer.rename_connection('old', target, path)
        assert path.read_text() == content


def test_atomic_edit_rename_multiple_identities(tmp_path):
    from app.services.file_version_service import get_file_hash
    path = tmp_path / 'config'
    original = 'Host prod # keep\n HostName old\n IdentityFile one # first\n IdentityFile two\n ProxyJump gateway\n #SSHMIcon server\nHost other\n HostName other\n'
    path.write_text(original)
    connection = read_connections(path)[0]
    assert connection.identities() == ['one', 'two']
    connection.alias = 'renamed'
    connection.hostname = 'new'
    connection.identity_files = ['~/new key', 'second', 'third']
    save_connection(connection, path, expected_hash=get_file_hash(path), original_alias='prod')
    result = read_connections(path)[0]
    assert result.alias == 'renamed' and result.hostname == 'new'
    assert result.identities() == ['~/new key', 'second', 'third']
    assert 'ProxyJump gateway' in path.read_text() and '# keep' in path.read_text() and '# first' in path.read_text()
    assert len(list((tmp_path / 'app/backups').glob('*.bak'))) == 1
    previous = path.read_bytes()
    connection.alias = 'other'
    with pytest.raises(ValueError, match='already exists'):
        save_connection(connection, path, original_alias='renamed')
    assert path.read_bytes() == previous


def test_extra_option_update_preserves_unchanged_lines(tmp_path):
    path = tmp_path / 'config'
    path.write_text('Host prod\n HostName example.com\n\tProxyCommand ssh -W %h:%p "gateway name" # keep\n ServerAliveInterval 30 # note\n')
    connection = read_connections(path)[0]
    connection.extra_options['serveraliveinterval'] = ['60']
    save_connection(connection, path, original_alias='prod', replace_extra_options=True)
    assert '\tProxyCommand ssh -W %h:%p "gateway name" # keep\n' in path.read_text()
    assert '# note' in path.read_text()
    original = path.read_bytes()
    for key, value in [('Include', 'file'), ('Host', 'injected'), ('Match', 'all'), ('Port', '23'), ('Bad', '# comment'), ('Bad', 'yes\nHost injected')]:
        connection.extra_options = {key: [value]}
        with pytest.raises(ValueError):
            save_connection(connection, path, original_alias='prod', replace_extra_options=True)
        assert path.read_bytes() == original
