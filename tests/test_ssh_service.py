import base64
import getpass
import os
import shlex
import shutil
import subprocess

import pytest
from app.models.connection import SSHConnection
from app.services import ssh_service as ssh


@pytest.fixture
def config(tmp_path):
    path = tmp_path / "config with ' spaces"
    path.write_text('Host production\n HostName example.com\n')
    return path


@pytest.fixture
def executables(monkeypatch):
    monkeypatch.setattr(ssh.shutil, 'which', lambda name: '/mock/' + name)


def test_builds_basic_arguments(config, executables):
    arguments = ssh.build_ssh_arguments(SSHConnection('production', 'example.com', 'ubuntu', 2222), config)
    assert arguments[0] == 'ssh'
    assert '-p' not in arguments and '-l' not in arguments
    assert arguments[arguments.index('-F') + 1] == str(config)
    assert arguments[-1] == 'production'
    assert '-i' not in arguments and 'IdentitiesOnly=yes' not in arguments
    assert not any('StrictHostKeyChecking' in arg or 'BatchMode' in arg or 'UserKnownHostsFile' in arg for arg in arguments)


def test_invalid_arguments_and_missing_config(config, executables):
    for alias in ('', '-oProxyCommand=bad', 'a b', 'a;echo bad', 'a\nHost other'):
        with pytest.raises(ValueError):
            ssh.build_ssh_arguments(SSHConnection(alias), config)
    for port in (0, 65536, True, '22'):
        with pytest.raises(ValueError):
            ssh.build_ssh_arguments(SSHConnection('prod', port=port), config)
    with pytest.raises(ValueError):
        ssh.build_ssh_arguments(SSHConnection('prod', identity_file='bad\npath'), config)
    with pytest.raises(FileNotFoundError):
        ssh.build_ssh_arguments(SSHConnection('prod'), config.with_name('missing'))


def test_missing_ssh(config, monkeypatch):
    monkeypatch.setattr(ssh, 'find_openssh_executable', lambda: None)
    with pytest.raises(RuntimeError, match='OpenSSH'):
        ssh.build_ssh_arguments(SSHConnection('prod'), config)


def test_macos_launch_and_error(config, executables, monkeypatch):
    monkeypatch.setattr(ssh.platform, 'system', lambda: 'Darwin')
    calls = []
    monkeypatch.setattr(ssh.subprocess, 'run', lambda args, **kwargs: calls.append((args, kwargs)))
    ssh.launch_ssh_terminal(SSHConnection('production'), config)
    args, kwargs = calls[0]
    assert args[0] == '/mock/osascript'
    script = args[2]
    assert 'set connectionTab to do script ""' in script
    assert script.index('delay 1') < script.index('do script (item 1 of argv) in connectionTab')
    assert 'if busy of connectionTab then error' in script
    assert script.count('do script (item 1 of argv)') == 1
    assert shlex.split(args[3]) == ['ssh', '-F', str(config), 'production']
    assert kwargs['check'] and 'shell' not in kwargs

    def fail(*args, **kwargs):
        raise subprocess.CalledProcessError(1, args[0], stderr='Automation denied')

    monkeypatch.setattr(ssh.subprocess, 'run', fail)
    with pytest.raises(RuntimeError, match='Automation denied'):
        ssh.launch_ssh_terminal(SSHConnection('production'), config)


@pytest.mark.parametrize('has_terminal', [True, False])
def test_windows_launcher(config, monkeypatch, has_terminal):
    monkeypatch.setattr(ssh.platform, 'system', lambda: 'Windows')
    monkeypatch.setattr(ssh.shutil, 'which', lambda name: None if name == 'wt.exe' and not has_terminal else 'C:\\Tools\\' + name)
    calls = []
    monkeypatch.setattr(ssh.subprocess, 'Popen', lambda args, **kwargs: calls.append((args, kwargs)))
    connection = SSHConnection('production', identity_file="C:\\key folder\\key';&")
    ssh.launch_ssh_terminal(connection, config)
    args, kwargs = calls[0]
    assert '-NoExit' in args and '-NoProfile' in args
    script = base64.b64decode(args[-1]).decode('utf-16-le')
    assert '-NoNewWindow -Wait -PassThru' in script
    assert "key'';&" not in script
    assert '$process.ExitCode' in script
    assert ('new-tab' in args) == has_terminal
    assert kwargs == ({} if has_terminal else {'creationflags': 0x10})


def test_openssh_evaluates_generated_arguments(config):
    if not shutil.which('ssh'):
        pytest.skip('OpenSSH unavailable')
    config.write_text('Host production\n HostName example.com\nHost *\n User ubuntu\n Port 2222\n')
    arguments = ssh.build_ssh_arguments(SSHConnection('production'), config)
    result = subprocess.run([arguments[0], '-G', *arguments[1:]], text=True, capture_output=True, check=True)
    assert 'hostname example.com\n' in result.stdout
    assert 'user ubuntu\n' in result.stdout and 'port 2222\n' in result.stdout
    assert 'stricthostkeychecking ask\n' in result.stdout


def test_effective_config_preserves_multiple_values(config, executables, monkeypatch):
    calls = []

    def evaluate(args, **kwargs):
        calls.append((args, kwargs))
        return subprocess.CompletedProcess(args, 0, 'hostname example.com\nport 2222\nidentityfile ~/key one\nidentityfile ~/key-two\n', '')

    monkeypatch.setattr(ssh.subprocess, 'run', evaluate)
    settings = ssh.get_effective_ssh_config('production', config)
    assert settings['identityfile'] == ['~/key one', '~/key-two']
    assert settings['port'] == ['2222']
    assert calls[0][0] == ['/mock/ssh', '-G', '-F', str(config), 'production']
    assert calls[0][1]['timeout'] == 15


def test_effective_config_errors(config, executables, monkeypatch):
    for alias in ('', '-option', 'two hosts', 'host;bad'):
        with pytest.raises(ValueError):
            ssh.get_effective_ssh_config(alias, config)
    with pytest.raises(FileNotFoundError):
        ssh.get_effective_ssh_config('production', config.with_name('missing'))
    monkeypatch.setattr(ssh.subprocess, 'run', lambda *args, **kwargs: subprocess.CompletedProcess(args, 255, '', 'Bad configuration option'))
    with pytest.raises(RuntimeError, match='Bad configuration option'):
        ssh.get_effective_ssh_config('production', config)

    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired(args[0], 15)

    monkeypatch.setattr(ssh.subprocess, 'run', timeout)
    with pytest.raises(RuntimeError, match='timed out'):
        ssh.get_effective_ssh_config('production', config)
    monkeypatch.setattr(ssh, 'find_openssh_executable', lambda: None)
    with pytest.raises(RuntimeError, match='OpenSSH'):
        ssh.get_effective_ssh_config('production', config)


def test_effective_config_uses_real_wildcards_and_include(tmp_path):
    if not shutil.which('ssh'):
        pytest.skip('OpenSSH unavailable')
    extra = tmp_path / 'included.conf'
    extra.write_text('Host production\n User deploy\n IdentityFile ~/key-one\n IdentityFile ~/key-two\n')
    if os.name == 'nt':
        # pytest's Windows temp ACL includes OWNER RIGHTS, which OpenSSH rejects
        # on included files. Restrict only this disposable integration fixture.
        subprocess.run(['icacls', str(extra), '/inheritance:r', '/grant:r',
                        getpass.getuser() + ':(F)', '/remove', '*S-1-3-4'],
                       capture_output=True, text=True, check=True)
    path = tmp_path / 'config'
    path.write_text(f'Include "{extra.as_posix()}"\nHost production\n HostName example.com\nHost *\n Port 2222\n')
    settings = ssh.get_effective_ssh_config('production', path)
    assert settings['hostname'] == ['example.com']
    assert settings['user'] == ['deploy']
    assert settings['port'] == ['2222']
    assert settings['identityfile'] == ['~/key-one', '~/key-two']


def test_multiple_identity_arguments(config, executables):
    connection = SSHConnection('production', 'example.com', identity_files=['first key', 'second'])
    args = ssh.build_ssh_arguments(connection, config)
    assert '-i' not in args  # IdentityFile entries are read by OpenSSH itself.


def test_preferred_commands_use_selected_destination(config, executables, monkeypatch):
    monkeypatch.setattr(ssh, 'get_effective_ssh_config', lambda *args: {
        'hostname': ['example.com'], 'user': ['deploy'], 'port': ['2222']})
    host = SSHConnection('production')
    assert ssh.build_ssh_arguments(host, config, command_format='ssh://alias')[-1] == 'ssh://production'
    args = ssh.build_ssh_arguments(host, config, command_format='ssh user@hostname -p port')
    assert args[-1] == 'deploy@example.com' and 'Hostname=example.com' not in args
    assert args[args.index('-p') + 1] == '2222'
    args = ssh.build_ssh_arguments(host, config, command_format='ssh://user@hostname:port')
    assert args[-1] == 'ssh://deploy@example.com:2222'


def test_availability_failure_stops_launch(config, executables, monkeypatch):
    monkeypatch.setattr(ssh, 'get_effective_ssh_config', lambda *args: {
        'hostname': ['example.com'], 'port': ['22']})
    def unavailable(*args, **kwargs):
        raise OSError('Connection refused')
    monkeypatch.setattr(ssh.socket, 'create_connection', unavailable)
    with pytest.raises(RuntimeError, match='Host is unavailable'):
        ssh.launch_ssh_terminal(SSHConnection('production'), config, check_availability=True)


@pytest.mark.parametrize('command_format', [
    'ssh alias', 'ssh user@hostname -p port', 'ssh://alias', 'ssh://user@hostname:port'])
def test_copy_shares_connect_arguments(config, executables, monkeypatch, command_format):
    monkeypatch.setattr(ssh.platform, 'system', lambda: 'Darwin')
    monkeypatch.setattr(ssh, 'get_effective_ssh_config', lambda *args: {
        'hostname': ['2001:db8::1'], 'user': ['deploy'], 'port': ['2222']})
    host = SSHConnection('production')
    connect = ssh.build_ssh_arguments(host, config, command_format=command_format)
    assert shlex.split(ssh.format_ssh_command(host, config, command_format)) == connect
    if command_format == 'ssh://user@hostname:port':
        assert connect[-1] == 'ssh://deploy@[2001:db8::1]:2222'


def test_default_config_alias_is_exact_manual_command(config, executables, monkeypatch):
    monkeypatch.setattr(ssh, 'get_ssh_config_path', lambda: config)
    monkeypatch.setattr(ssh.platform, 'system', lambda: 'Darwin')
    host = SSHConnection('otl-staging-nirav', identity_files=['/missing/key', '~/another/key'])
    assert ssh.build_ssh_arguments(host, config) == ['ssh', 'otl-staging-nirav']
    assert ssh.format_ssh_command(host, config) == 'ssh otl-staging-nirav'
    calls = []
    monkeypatch.setattr(ssh.subprocess, 'run', lambda args, **kwargs: calls.append(args))
    ssh.launch_ssh_terminal(host, config)
    assert calls[0][-1] == 'ssh otl-staging-nirav'
