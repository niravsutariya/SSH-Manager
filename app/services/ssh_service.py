"""Launch system OpenSSH in an external terminal; never handle credentials."""
import base64
import platform
import re
import shlex
import shutil
import subprocess
import socket
from urllib.parse import quote
from pathlib import Path

from app.models.connection import SSHConnection
from app.config.ssh_writer import validate_alias
from app.config.ssh_paths import get_ssh_config_path
from app.services.startup_service import find_openssh_executable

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
                        command_format: str = "ssh alias") -> list[str]:
    if connection.disabled:
        raise ValueError('Enable this host before connecting.')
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
    # Let OpenSSH read identities, timeouts, and all other options from config,
    # exactly as it does for a command typed in the user's terminal.
    arguments = ['ssh']
    if config_path != get_ssh_config_path().expanduser().absolute():
        arguments.extend(['-F', str(config_path)])
    formats = ('ssh alias', 'ssh user@hostname -p port', 'ssh://alias', 'ssh://user@hostname:port')
    if command_format not in formats:
        raise ValueError('Unknown SSH command format.')
    destination = connection.alias
    if command_format in (formats[1], formats[3]):
        effective = get_effective_ssh_config(connection.alias, config_path)
        hostname = effective['hostname'][0]
        username = effective['user'][0]
        port = effective['port'][0]
        if (not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.:%-]*', hostname)
                or not username or username.startswith('-')
                or any(char.isspace() or ord(char) < 32 or ord(char) == 127 or char == '@'
                       for char in username)
                or not port.isdecimal() or not 1 <= int(port) <= 65535):
            raise ValueError('Invalid resolved SSH endpoint.')
        if command_format == formats[1]:
            arguments.extend(['-p', port])
            destination = f'{username}@{hostname}'
        else:
            uri_host = f'[{hostname}]' if ':' in hostname else hostname
            destination = f'ssh://{quote(username, safe="")}@{uri_host}:{port}'
    elif command_format == formats[2]:
        destination = 'ssh://' + connection.alias
    arguments.append(destination)
    return arguments


def format_ssh_command(connection: SSHConnection, config_path: Path,
                       command_format: str = 'ssh alias') -> str:
    """Copy the same arguments used to connect, quoted for the platform shell."""
    arguments = build_ssh_arguments(connection, config_path, command_format=command_format)
    if platform.system() == 'Windows':
        return '& ' + ' '.join(_powershell_literal(argument) for argument in arguments)
    return shlex.join(arguments)


def _powershell_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _windows_script(arguments: list[str]) -> str:
    # Start-Process receives a Windows command line, not PowerShell expressions.
    # list2cmdline preserves embedded quotes, spaces, and trailing backslashes.
    command_line = subprocess.list2cmdline(arguments[1:])
    script = ("$ErrorActionPreference = 'Stop'; "
              f'$process = Start-Process -FilePath {_powershell_literal(arguments[0])} '
              f'-ArgumentList {_powershell_literal(command_line)} -NoNewWindow -Wait -PassThru; '
              '$result = $process.ExitCode; ')
    return script


def check_host_availability(alias: str, config_path: Path) -> bool:
    """Return True for an open TCP port, False for a proxy, or raise on failure."""
    effective = get_effective_ssh_config(alias, config_path)
    if (effective.get('proxyjump', ['none'])[0] != 'none'
            or effective.get('proxycommand', ['none'])[0] != 'none'):
        return False
    try:
        with socket.create_connection((effective['hostname'][0], int(effective['port'][0])), timeout=3):
            return True
    except OSError as error:
        raise RuntimeError(f'Host is unavailable on its SSH port: {error}') from error


def launch_ssh_terminal(connection: SSHConnection, config_path: Path,
                        command_format: str = 'ssh alias',
                        check_availability: bool = False) -> None:
    if check_availability:
        check_host_availability(connection.alias, config_path)
    arguments = build_ssh_arguments(connection, config_path,
                                    command_format)
    system = platform.system()
    if system == 'Darwin':
        osascript = shutil.which('osascript')
        if not osascript:
            raise RuntimeError('macOS AppleScript launcher was not found.')
        script = ('on run argv\n'
                  'tell application "Terminal"\n'
                  'set connectionTab to do script ""\n'
                  'activate\n'
                  'delay 1\n'
                  'repeat 100 times\n'
                  'if not busy of connectionTab then exit repeat\n'
                  'delay 0.1\n'
                  'end repeat\n'
                  'if busy of connectionTab then error "Terminal shell is still starting. Please try again."\n'
                  'do script (item 1 of argv) in connectionTab\n'
                  'end tell\nend run')
        try:
            subprocess.run([osascript, '-e', script, shlex.join(arguments)],
                           check=True, capture_output=True, text=True, timeout=20)
        except subprocess.CalledProcessError as error:
            raise RuntimeError(f'Unable to open Terminal: {error.stderr.strip()}') from error
        except subprocess.TimeoutExpired as error:
            raise RuntimeError('Terminal launch timed out. Check macOS Automation permissions.') from error
    elif system == 'Windows':
        powershell = shutil.which('powershell.exe') or shutil.which('pwsh.exe')
        if not powershell:
            raise RuntimeError('PowerShell was not found. Install or enable PowerShell.')
        script = _windows_script(arguments)
        encoded = base64.b64encode(script.encode('utf-16-le')).decode('ascii')
        command = [powershell, '-NoLogo', '-NoProfile', '-NoExit', '-EncodedCommand', encoded]
        terminal = shutil.which('wt.exe')
        if terminal:
            subprocess.Popen([terminal, 'new-tab', *command])
        else:
            subprocess.Popen(command, creationflags=0x00000010)  # CREATE_NEW_CONSOLE
    else:
        raise RuntimeError('External terminals are currently supported on macOS and Windows.')
