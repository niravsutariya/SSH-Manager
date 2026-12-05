import shlex

import pytest

from app.models.connection import SSHConnection
from app.services.forwarding_service import forwarding_value, parse_forwarding, forwarding_command


@pytest.mark.parametrize('kind,bind,listen,host,destination,expected', [
    ('localforward', '', '8080', 'localhost', '80', '8080 localhost:80'),
    ('remoteforward', '*', '9000', '127.0.0.1', '3000', '*:9000 127.0.0.1:3000'),
    ('localforward', '::1', '8080', '2001:db8::1', '443', '[::1]:8080 [2001:db8::1]:443'),
    ('remoteforward', '', '0', 'localhost', '80', '0 localhost:80'),
])
def test_forwarding_roundtrip(kind, bind, listen, host, destination, expected):
    assert forwarding_value(kind, bind, listen, host, destination) == expected
    assert forwarding_value(kind, *parse_forwarding(kind, expected)) == expected


@pytest.mark.parametrize('bind,listen,host,destination', [
    ('', '0', 'localhost', '80'), ('', '65536', 'localhost', '80'),
    ('', '8080', 'localhost', '0'), ('', '', 'localhost', '80'),
    ('', '8080', 'bad host', '80'), ('[bad]', '8080', 'localhost', '80'),
    ('', '8080', '/tmp/socket', '80'), ('', '8080', 'localhost', '80\nProxyCommand x'),
])
def test_forwarding_validation(bind, listen, host, destination):
    with pytest.raises(ValueError):
        forwarding_value('localforward', bind, listen, host, destination)


@pytest.mark.parametrize('kind,flag', [('localforward', '-L'), ('remoteforward', '-R')])
def test_forward_command_uses_only_alias_and_forwarding(monkeypatch, kind, flag):
    monkeypatch.setattr('app.services.forwarding_service.platform.system', lambda: 'Darwin')
    connection = SSHConnection('prod', 'example.com', username='deploy', port=2222,
        identity_files=['/keys/my key.pem'], extra_options={'proxyjump': ['bastion'], 'localforward': ['9000 localhost:90']})
    args = shlex.split(forwarding_command(connection, kind, '[::1]:8080 localhost:80'))
    assert args == ['ssh', '-nNT', flag, '[::1]:8080:localhost:80', 'prod']


def test_forward_command_allows_inherited_hostname(monkeypatch):
    monkeypatch.setattr('app.services.forwarding_service.platform.system', lambda: 'Darwin')
    assert forwarding_command(SSHConnection('alias-name'), 'localforward', '3308 localhost:3306') == (
        'ssh -nNT -L 3308:localhost:3306 alias-name')


def test_forward_command_windows_quoting(monkeypatch):
    monkeypatch.setattr('app.services.forwarding_service.platform.system', lambda: 'Windows')
    assert forwarding_command(SSHConnection('prod'), 'remoteforward', '9000 localhost:80') == (
        "& 'ssh' '-nNT' '-R' '9000:localhost:80' 'prod'")
