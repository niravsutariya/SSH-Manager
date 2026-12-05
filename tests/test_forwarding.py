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


def test_forward_command_preserves_identity_and_quotes(monkeypatch):
    monkeypatch.setattr('app.services.forwarding_service.platform.system', lambda: 'Darwin')
    connection = SSHConnection('prod', 'example.com', username='deploy', port=2222,
        identity_files=['/keys/my key.pem'], extra_options={'proxyjump': ['bastion'], 'localforward': ['9000 localhost:90']})
    args = shlex.split(forwarding_command(connection, 'localforward', '[::1]:8080 localhost:80'))
    assert args[:3] == ['ssh', '-L', '[::1]:8080:localhost:80']
    assert args[args.index('-i') + 1] == '/keys/my key.pem'
    assert args[args.index('-p') + 1] == '2222'
    assert args[args.index('-l') + 1] == 'deploy'
    assert 'proxyjump bastion' in args
    assert args[-1] == 'example.com'
    assert '9000 localhost:90' not in args
