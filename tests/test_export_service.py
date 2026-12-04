import json
import pytest
from app.models.connection import SSHConnection
from app.services.export_service import export_connections, import_connections
from app.services.connection_management import import_into_config
from app.services import group_service, backup_service
from app.config.ssh_reader import read_connections


def test_export_import_roundtrip_without_key_contents(tmp_path):
    key = tmp_path / 'private-key'
    key.write_text('PRIVATE KEY CONTENT NEVER EXPORTED')
    original = SSHConnection('prod', 'example.com', 'ubuntu', 2222, str(key), 'Work', {'proxyjump': ['bastion']})
    path = tmp_path / 'export.json'
    export_connections([original], path)
    assert import_connections(path) == [original]
    assert 'PRIVATE KEY CONTENT' not in path.read_text()


@pytest.mark.parametrize('data', [[], {}, {'format': 'unknown', 'version': 1, 'connections': []},
    {'format': 'ssh-manager-connections', 'version': True, 'connections': []},
    {'format': 'ssh-manager-connections', 'version': 1, 'connections': 'bad'}])
def test_unknown_format_rejected(tmp_path, data):
    path = tmp_path / 'export.json'
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        import_connections(path)


@pytest.mark.parametrize('change', [dict(port=True), dict(hostname=None), dict(password='secret'),
    dict(extra_options={'Host': ['injected']}), dict(extra_options={'ProxyJump': ['good\nHost bad']}),
    dict(extra_options={'Include': ['elsewhere']}), dict(extra_options={'Port': ['22']}), dict(group=None)])
def test_invalid_records_fail_before_any_write(tmp_path, change):
    original = SSHConnection('prod', 'example.com').to_dict()
    path = tmp_path / 'export.json'
    path.write_text(json.dumps({'format': 'ssh-manager-connections', 'version': 1,
                              'connections': [original, {**original, 'alias': 'other', **change}]}))
    config = tmp_path / 'config'
    with pytest.raises(ValueError):
        import_into_config(path, config, tmp_path / 'groups.json')
    assert not config.exists()


def test_import_skips_duplicates_and_creates_groups(tmp_path, monkeypatch):
    monkeypatch.setattr(backup_service, 'get_app_config_directory', lambda: tmp_path / 'app')
    config, groups, export = (tmp_path / name for name in ('config', 'groups.json', 'export.json'))
    config.write_text('Host prod\n HostName original.example.com\n')
    export_connections([SSHConnection('PROD', 'wrong'), SSHConnection('new', 'new.example.com', group='Work', extra_options={'proxyjump': ['bastion']}), SSHConnection('new', 'duplicate')], export)
    assert import_into_config(export, config, groups) == (1, 2)
    connections = {c.alias: c for c in read_connections(config)}
    assert connections['prod'].hostname == 'original.example.com'
    assert connections['new'].extra_options == {'proxyjump': ['bastion']}
    assert group_service.get_connection_groups(config) == {'new': 'Work'}
    assert group_service.get_groups(config) == ['Work']


def test_import_reports_partial_progress(tmp_path, monkeypatch):
    import app.services.connection_management as management
    from app.config.ssh_writer import _save_connection_unlocked
    config, groups, export = (tmp_path / name for name in ('config', 'groups.json', 'export.json'))
    export_connections([SSHConnection('first', 'example.com'), SSHConnection('second', 'example.com')], export)

    def save(connection, path, expected_hash):
        if connection.alias == 'second':
            raise OSError('disk error')
        return _save_connection_unlocked(connection, path, expected_hash)

    monkeypatch.setattr(management, '_save_connection_unlocked', save)
    with pytest.raises(ValueError, match='Saved 1; skipped 0'):
        management.import_into_config(export, config, groups)
    assert [c.alias for c in read_connections(config)] == ['first']


def test_export_import_preserves_quoted_extra_options(tmp_path, monkeypatch):
    monkeypatch.setattr(backup_service, 'get_app_config_directory', lambda: tmp_path / 'app')
    source = tmp_path / 'source'
    source.write_text('Host prod\n HostName example.com\n ProxyCommand=ssh -W %h:%p "gateway name" # keep\n')
    export = tmp_path / 'export.json'
    export_connections(read_connections(source), export)
    target = tmp_path / 'target'
    import_into_config(export, target, tmp_path / 'groups.json')
    assert 'ProxyCommand' not in target.read_text()  # Keys are normalized to lowercase.
    assert 'proxycommand ssh -W %h:%p "gateway name" # keep' in target.read_text()
