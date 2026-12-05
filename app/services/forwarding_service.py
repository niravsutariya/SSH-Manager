"""TCP forwarding values shared by the editor and command preview."""
import ipaddress
import platform
import re
import shlex

from app.config.ssh_parser import tokenize
from app.config.ssh_writer import validate_connection

FORWARDING_KEYS = {'localforward', 'remoteforward'}


def address(value, *, optional=False):
    value = value.strip()
    if not value and optional:
        return ''
    if value == '*' and optional:
        return value
    if value.startswith('[') and value.endswith(']'):
        value = value[1:-1]
        if ':' not in value:
            raise ValueError('Brackets are only supported around IPv6 addresses.')
    if ':' in value:
        try:
            ipaddress.IPv6Address(value)
        except ValueError:
            raise ValueError('Enter a valid IPv6 address.') from None
        return f'[{value}]'
    if not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.-]*', value):
        raise ValueError('Enter a hostname or IP address without spaces.')
    return value


def port(value, *, allow_zero=False):
    if not re.fullmatch(r'[0-9]+', value) or not (0 if allow_zero else 1) <= int(value) <= 65535:
        raise ValueError(f'Port must be between {0 if allow_zero else 1} and 65535.')
    return str(int(value))


def forwarding_value(kind, bind, listen, host, destination):
    if kind not in FORWARDING_KEYS:
        raise ValueError('Choose Local or Remote forwarding.')
    bind = address(bind, optional=True)
    listen = port(listen.strip(), allow_zero=kind == 'remoteforward')
    host = address(host)
    destination = port(destination.strip())
    return f'{bind + ":" if bind else ""}{listen} {host}:{destination}'


def parse_forwarding(kind, value):
    parts = tokenize(value)
    if len(parts) != 2:
        raise ValueError('This forwarding uses an advanced OpenSSH format.')
    listener, target = parts
    bind, listen = listener.rsplit(':', 1) if ':' in listener else ('', listener)
    if ':' not in target:
        raise ValueError('This forwarding uses an advanced OpenSSH format.')
    host, destination = target.rsplit(':', 1)
    forwarding_value(kind, bind, listen, host, destination)
    return bind, listen, host, destination


def forwarding_command(connection, kind, value):
    validate_connection(connection)
    bind, listen, host, destination = parse_forwarding(kind, value)
    spec = forwarding_value(kind, bind, listen, host, destination).replace(' ', ':', 1)
    args = ['ssh', '-L' if kind == 'localforward' else '-R', spec]
    if connection.port != 22:
        args += ['-p', str(connection.port)]
    if connection.username:
        args += ['-l', connection.username]
    for identity in connection.identities():
        args += ['-i', identity]
    for key, values in connection.extra_options.items():
        if key.lower() not in FORWARDING_KEYS:
            for option in values:
                args += ['-o', f'{key} {option}']
    args.append(connection.hostname)
    if platform.system() == 'Windows':
        return '& ' + ' '.join("'" + arg.replace("'", "''") + "'" for arg in args)
    return shlex.join(args)
