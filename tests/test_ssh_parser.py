import pytest

from app.config.ssh_parser import parse_config
from app.config.ssh_reader import read_connections


def test_parse_simple_host():
    blocks = parse_config("Host production\n    HostName 192.168.1.100\n    User ubuntu\n    Port 22\n")
    assert len(blocks) == 1
    assert blocks[0].patterns == ["production"]
    assert blocks[0].options == {"hostname": ["192.168.1.100"], "user": ["ubuntu"], "port": ["22"]}
    assert (blocks[0].start, blocks[0].end) == (0, 4)


def test_ignore_patterns_as_simple_aliases():
    blocks = parse_config("Host *\nHost prod staging\nHost !excluded\nHost dev?\n")
    assert not any(block.is_simple_alias for block in blocks)


def test_match_boundary_and_reader(tmp_path):
    content = ('Host prod\n HostName=prod.example.com\n User first\n User second\n'
               ' IdentityFile "~/key with # spaces"\n ServerAliveInterval 60\n'
               'Match host prod\n User conditional\n'
               'Host staging\n HostName staging.example.com\nHost *\n Port 2222\n')
    blocks = parse_config(content)
    assert blocks[0].end == 6
    path = tmp_path / "config"
    assert read_connections(path) == []
    path.write_text(content, encoding="utf-8")
    connections = read_connections(path)
    assert [c.alias for c in connections] == ["prod", "staging"]
    assert connections[0].username == "first"
    assert connections[0].identity_file == "~/key with # spaces"
    assert connections[0].extra_options == {"serveraliveinterval": ["60"]}
    assert connections[0].port == 22  # Explicit block fields, not effective defaults.


def test_reject_malformed_or_unsupported_input():
    for content in ('Host "broken\n', 'Host prod\\\n', 'Host\n'):
        with pytest.raises(ValueError):
            parse_config(content)
