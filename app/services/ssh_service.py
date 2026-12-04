"""Launch system OpenSSH in an external terminal; never handle credentials."""
import base64
import platform
import re
import shlex
import shutil
import subprocess
from pathlib import Path

from app.models.connection import SSHConnection
from app.config.ssh_writer import validate_alias
from app.services.startup_service import find_openssh_executable

TEST_COMMAND = "printf 'SSH Manager connection test succeeded\\n'"


def get_effective_ssh_config(alias: str, config_path: Path) -> dict[str, list[str]]:
    """Evaluate a trusted config. Match exec may run local commands; no SSH session opens."""
    validate_alias(alias)
    executable = find_openssh_executable()
    if not executable:
        raise RuntimeError('OpenSSH was not found. Install or enable the OpenSSH client.')
    config_path = config_path.expanduser().absolute()
    if not config_path.is_file():
        raise FileNotFoundError(f'SSH config file not found: {config_path}')
    try:
        result = subprocess.run([executable, '-G', '-F', str(config_path), alias],
                                capture_output=True, text=True, timeout=15, check=False)
    except subprocess.TimeoutExpired as error:
        raise RuntimeError('OpenSSH configuration validation timed out after 15 seconds.') from error
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or 'OpenSSH configuration validation failed.')
    settings = {}
    for line in result.stdout.splitlines():
        parts = line.split(None, 1)
        if len(parts) == 2:
            settings.setdefault(parts[0].lower(), []).append(parts[1])
    return settings


def build_ssh_arguments(connection: SSHConnection, config_path: Path,
                        remote_command: str | None = None) -> list[str]:
    executable = find_openssh_executable()
    if not executable:
        raise RuntimeError('OpenSSH was not found. Install or enable the OpenSSH client.')
    # A leading dash is an SSH option, even when correctly shell-quoted.
    if not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9._-]*', connection.alias):
        raise ValueError('Invalid SSH alias.')
    if type(connection.port) is not int or not 1 <= connection.port <= 65535:
        raise ValueError('Port must be an integer between 1 and 65535.')
    for value in (connection.username, *connection.identities()):
        if any(ord(char) < 32 or ord(char) == 127 for char in value):
            raise ValueError('SSH fields cannot contain control characters.')
    config_path = config_path.expanduser().absolute()
    if not config_path.is_file():
        raise FileNotFoundError(f'SSH config not found: {config_path}. Refresh before connecting.')
    arguments = [executable, '-o', 'ConnectTimeout=10',
                 '-o', 'ServerAliveInterval=30', '-o', 'ServerAliveCountMax=3',
                 '-F', str(config_path)]
    # Let OpenSSH resolve user and port from Host, Include, Match and defaults.
    # The reader's fallback port=22 is not necessarily the effective port.
    if connection.identities():
        # OpenSSH expands ~ and config tokens itself; no shell expansion is needed.
        for identity in connection.identities():
            arguments.extend(['-i', identity])
        arguments.extend(['-o', 'IdentitiesOnly=yes'])
    arguments.append(connection.alias)
    if remote_command is not None:
        if '\x00' in remote_command:
            raise ValueError('Remote command cannot contain NUL.')
        arguments.append(remote_command)
    return arguments


def _mac_command(arguments: list[str], test_connection: bool) -> str:
    command = shlex.join(arguments)
    if test_connection:
        command += (
            '; result=$?; if [ "$result" -eq 0 ]; then '
            "echo 'Connection test completed successfully.'; else "
            'echo "Connection test failed (exit code $result)."; fi; echo; '
            "printf 'Press Enter to return to the terminal...'; read -r answer"
        )
    # Terminal may use a non-POSIX login shell; run the script explicitly in sh.
    return shlex.join(['/bin/sh', '-c', command])


def _powershell_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _windows_script(arguments: list[str], test_connection: bool) -> str:
    # Start-Process receives a Windows command line, not PowerShell expressions.
    # list2cmdline preserves embedded quotes, spaces, and trailing backslashes.
    command_line = subprocess.list2cmdline(arguments[1:])
    script = ("$ErrorActionPreference = 'Stop'; "
              f'$process = Start-Process -FilePath {_powershell_literal(arguments[0])} '
              f'-ArgumentList {_powershell_literal(command_line)} -NoNewWindow -Wait -PassThru; '
              '$result = $process.ExitCode; ')
    if test_connection:
        script += ("if ($result -eq 0) { Write-Host 'Connection test completed successfully.' } "
                   'else { Write-Host "Connection test failed (exit code $result)." }; ')
    return script


def launch_ssh_terminal(connection: SSHConnection, config_path: Path,
                        test_connection: bool = False) -> None:
    arguments = build_ssh_arguments(connection, config_path,
                                    TEST_COMMAND if test_connection else None)
    system = platform.system()
    if system == 'Darwin':
        osascript = shutil.which('osascript')
        if not osascript:
            raise RuntimeError('macOS AppleScript launcher was not found.')
        script = ('on run argv\n'
                  'tell application "Terminal"\n'
                  'activate\n'
                  'do script (item 1 of argv)\n'
                  'end tell\nend run')
        try:
            subprocess.run([osascript, '-e', script, _mac_command(arguments, test_connection)],
                           check=True, capture_output=True, text=True, timeout=20)
        except subprocess.CalledProcessError as error:
            raise RuntimeError(f'Unable to open Terminal: {error.stderr.strip()}') from error
        except subprocess.TimeoutExpired as error:
            raise RuntimeError('Terminal launch timed out. Check macOS Automation permissions.') from error
    elif system == 'Windows':
        powershell = shutil.which('powershell.exe') or shutil.which('pwsh.exe')
        if not powershell:
            raise RuntimeError('PowerShell was not found. Install or enable PowerShell.')
        script = _windows_script(arguments, test_connection)
        encoded = base64.b64encode(script.encode('utf-16-le')).decode('ascii')
        command = [powershell, '-NoLogo', '-NoProfile', '-NoExit', '-EncodedCommand', encoded]
        terminal = shutil.which('wt.exe')
        if terminal:
            subprocess.Popen([terminal, 'new-tab', *command])
        else:
            subprocess.Popen(command, creationflags=0x00000010)  # CREATE_NEW_CONSOLE
    else:
        raise RuntimeError('External terminals are currently supported on macOS and Windows.')
