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
    assert arguments[0] == '/mock/ssh'
    assert '-p' not in arguments and '-l' not in arguments
    assert arguments[arguments.index('-F') + 1] == str(config)
    assert arguments[-1] == 'production'
    assert '-i' not in arguments and 'IdentitiesOnly=yes' not in arguments
    assert not any('StrictHostKeyChecking' in arg or 'BatchMode' in arg or 'UserKnownHostsFile' in arg for arg in arguments)


def test_explicit_identity_and_remote_command(config, executables):
    connection = SSHConnection('production', identity_file='~/.ssh/key with # spaces')
    arguments = ssh.build_ssh_arguments(connection, config, ssh.TEST_COMMAND)
    assert arguments[arguments.index('-i') + 1] == connection.identity_file
    assert 'IdentitiesOnly=yes' in arguments
    assert arguments[-2:] == ['production', ssh.TEST_COMMAND]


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


@pytest.mark.parametrize('status', [0, 7])
@pytest.mark.skipif(os.name == 'nt', reason='Exercises the macOS POSIX shell launcher')
def test_mac_test_command_quotes_and_preserves_status(tmp_path, status):
    # Exercise real shell parsing without executing SSH or contacting a server.
    fake = tmp_path / 'fake ssh'
    fake.write_text(f'#!/bin/sh\nprintf "%s\\n" "$@"\nexit {status}\n')
    fake.chmod(0o700)
    arguments = [str(fake), "key ' with ; $(echo INJECTION) # spaces", ssh.TEST_COMMAND]
    command = ssh._mac_command(arguments, True)
    result = subprocess.run(shlex.split(command), input='\n', text=True, capture_output=True, check=True)
    assert arguments[1] in result.stdout
    assert arguments[2] in result.stdout
    assert ('completed successfully' if status == 0 else 'failed (exit code 7)') in result.stdout
    assert 'Press Enter' in result.stdout


def test_macos_launch_and_error(config, executables, monkeypatch):
    monkeypatch.setattr(ssh.platform, 'system', lambda: 'Darwin')
    calls = []
    monkeypatch.setattr(ssh.subprocess, 'run', lambda args, **kwargs: calls.append((args, kwargs)))
    ssh.launch_ssh_terminal(SSHConnection('production'), config, True)
    args, kwargs = calls[0]
    assert args[0] == '/mock/osascript'
    assert 'do script (item 1 of argv)' in args[2]
    assert 'printf' in args[3]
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
    ssh.launch_ssh_terminal(connection, config, True)
    args, kwargs = calls[0]
    assert '-NoExit' in args and '-NoProfile' in args
    script = base64.b64decode(args[-1]).decode('utf-16-le')
    assert '-NoNewWindow -Wait -PassThru' in script
    assert "key'';&" in script
    assert '$process.ExitCode' in script and 'test completed successfully' in script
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
    assert [args[i + 1] for i, value in enumerate(args) if value == '-i'] == ['first key', 'second']
