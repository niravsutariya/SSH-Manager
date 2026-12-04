import subprocess
from datetime import datetime
import pytest
from app.services import agent_service as agent, history_service as history


@pytest.mark.parametrize('code,out,available,count', [(0, 'fingerprint one\nfingerprint two\n', True, 2),
    (1, 'The agent has no identities.\n', True, 0), (2, 'No agent', False, 0), (1, 'Unexpected error', False, 0)])
def test_agent_states(monkeypatch, code, out, available, count):
    monkeypatch.setattr(agent, 'find_openssh_executable', lambda name: '/usr/bin/ssh-add')
    monkeypatch.setattr(agent.subprocess, 'run', lambda *args, **kwargs: subprocess.CompletedProcess(args, code, out, ''))
    result = agent.get_agent_status()
    assert result['available'] is available and result['key_count'] == count
    assert 'fingerprint' not in result['message']


def test_agent_missing_and_timeout(monkeypatch):
    monkeypatch.setattr(agent, 'find_openssh_executable', lambda name: None)
    assert not agent.get_agent_status()['available']
    monkeypatch.setattr(agent, 'find_openssh_executable', lambda name: '/usr/bin/ssh-add')

    def fail(*args, **kwargs):
        raise subprocess.TimeoutExpired(args[0], 5)

    monkeypatch.setattr(agent.subprocess, 'run', fail)
    assert not agent.get_agent_status()['available']


def test_key_availability_without_reading(tmp_path):
    key = tmp_path / 'key'
    key.touch()
    assert 'found' in agent.get_identity_status(str(key))
    assert 'not found' in agent.get_identity_status(str(tmp_path / 'missing'))
    assert 'default identities' in agent.get_identity_status('')
    assert 'tokens' in agent.get_identity_status('%d/.ssh/key')


def test_history_utc_persistence_and_corruption(tmp_path):
    path = tmp_path / 'history.json'
    assert history.get_last_launched('prod', path) is None
    history.record_connection_launch('prod', path)
    timestamp = history.get_last_launched('prod', path)
    assert datetime.fromisoformat(timestamp).utcoffset().total_seconds() == 0
    history.rename_history('prod', 'new', path)
    assert history.get_last_launched('new', path) == timestamp
    assert history.get_last_launched('prod', path) is None
    for invalid in ('{broken', '[]', '{"prod":{"last_launched_at":"not-a-date"}}'):
        path.write_text(invalid)
        with pytest.raises(ValueError):
            history.record_connection_launch('prod', path)
        assert path.read_text() == invalid
