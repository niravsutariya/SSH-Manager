import os
import hashlib
import re
import stat
import tempfile
from pathlib import Path

from app.config.ssh_parser import parse_config, tokenize, DISABLED_PREFIX
from app.config.group_comments import parse_groups, set_assignment, ASSIGNMENT, DEFINITION, MIGRATED, HOST_ORDER
from app.config.ssh_reader import MANAGED_OPTIONS
from app.config.tags import TAGS_MARKER, format_tags, validate_tags
from app.models.connection import SSHConnection
from app.services.backup_service import create_backup
from app.services.config_lock_service import lock_ssh_config
from app.services.file_version_service import get_file_hash

_UNSET = object()


class ConfigChangedError(RuntimeError):
    pass


def check_version(config_path, expected_hash):
    actual = get_file_hash(config_path)
    if expected_hash is not _UNSET and actual != expected_hash:
        raise ConfigChangedError("SSH config changed outside SSH Manager. Refresh before saving; no changes were written.")



def ensure_config_is_safe_to_modify(content: str) -> None:
    for line_number, line in enumerate(content.splitlines(), start=1):
        tokens = tokenize(line)
        if tokens and tokens[0].lower() in {"include", "match"}:
            directive = tokens[0].capitalize()
            raise ValueError(
                f"Cannot safely modify this SSH config: {directive} found on line {line_number}. "
                "Include and Match are not supported for editing. Connections remain available."
            )


def get_config_edit_error(config_path: Path) -> str | None:
    """Return a user-facing reason for read-only mode; the writer checks again on save."""
    try:
        _load(config_path)
    except ValueError as error:
        return str(error)
    return None


def validate_alias(alias: str) -> None:
    if not isinstance(alias, str) or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9._-]*", alias):
        raise ValueError("Invalid SSH alias.")


def validate_connection(connection: SSHConnection) -> None:
    validate_alias(connection.alias)
    if type(connection.disabled) is not bool:
        raise ValueError("Disabled must be a boolean.")
    if not isinstance(connection.icon, str) or (connection.icon and not re.fullmatch(r"[A-Za-z0-9_-]+", connection.icon)):
        raise ValueError("Invalid icon identifier.")
    validate_tags(connection.tags)
    if not isinstance(connection.identity_files, list) or not all(isinstance(value, str) and value for value in connection.identity_files):
        raise ValueError('Identity files must be a list of nonempty paths.')
    for value in (connection.hostname, connection.username, connection.identity_file, *connection.identity_files):
        if not isinstance(value, str) or any(ord(char) < 32 or ord(char) == 127 for char in value):
            raise ValueError("SSH fields must be strings without control characters.")
    if not connection.hostname.strip():
        raise ValueError("Hostname is required.")
    if any(char.isspace() for char in connection.hostname) or connection.hostname.startswith('-'):
        raise ValueError("Hostname cannot contain whitespace or start with a dash.")
    if any(char.isspace() for char in connection.username):
        raise ValueError("Username cannot contain whitespace.")
    if type(connection.port) is not int or not 1 <= connection.port <= 65535:
        raise ValueError("Port must be an integer between 1 and 65535.")
    if not isinstance(connection.extra_options, dict):
        raise ValueError('Extra options must be an object.')
    for key, values in connection.extra_options.items():
        if (not isinstance(key, str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9]*', key)
                or key.lower() in MANAGED_OPTIONS | {'host', 'match', 'include'}
                or not isinstance(values, list) or not values):
            raise ValueError('Invalid extra SSH directive.')
        for value in values:
            if (not isinstance(value, str) or not value.strip()
                    or any(ord(c) < 32 or ord(c) == 127 for c in value)):
                raise ValueError('Invalid extra SSH option value.')
            if len(tokenize(f'{key} {value}')) < 2:
                raise ValueError('SSH option must have a value.')


def quote_value(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _load(config_path: Path, expected_hash=_UNSET):
    if config_path.is_symlink():
        raise ValueError("Editing symlinked SSH configs is not supported.")
    if config_path.exists() and not config_path.is_file():
        raise ValueError("SSH config path is not a regular file.")
    try:
        original = config_path.read_bytes()
    except FileNotFoundError:
        original = None
    actual_hash = hashlib.sha256(original).hexdigest() if original is not None else None
    if expected_hash is not _UNSET and actual_hash != expected_hash:
        raise ConfigChangedError("SSH config changed before reading. Refresh before saving.")
    content = original.decode("utf-8") if original is not None else ""
    ensure_config_is_safe_to_modify(content)
    parse_groups(content)
    return original, content.splitlines(keepends=True), parse_config(content)


def _target(blocks, alias: str):
    for block in blocks:
        if not block.is_simple_alias and alias.casefold() in [p.casefold() for p in block.patterns]:
            raise ValueError(f"Alias '{alias}' is part of a multi-pattern Host block. Edit it manually.")
    matches = [block for block in blocks
               if block.is_simple_alias and block.patterns[0] == alias]
    if len(matches) > 1:
        raise ValueError(f"Duplicate SSH alias: {alias}")
    if matches:
        block = matches[0]
        if block.disabled:
            raise ValueError("Enable this host before editing it.")
        if "include" in block.options:
            raise ValueError("Cannot edit a Host block containing Include.")
        if any(len(block.options.get(key, [])) > 1 for key in MANAGED_OPTIONS - {"identityfile"}):
            raise ValueError("Cannot edit repeated managed directives unambiguously.")
        return block
    return None


def _comment(line: str) -> str:
    """Retain inline comments when replacing or deleting a directive."""
    quote = None
    escaped = False
    for index, char in enumerate(line):
        if escaped:
            escaped = False
        elif char == "\\":
            escaped = True
        elif quote:
            if char == quote:
                quote = None
        elif char in "\"'":
            quote = char
        elif char == "#":
            return line[index:]
    return ""


def _replace(config_path: Path, original: bytes | None, content: str) -> str:
    data = content.encode("utf-8")
    if data == original:
        return hashlib.sha256(data).hexdigest()
    config_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    mode = stat.S_IMODE(config_path.stat().st_mode) if original is not None else 0o600
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=config_path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, mode)
        # Other editors do not honor our lock; check again immediately before replacement.
        current = config_path.read_bytes() if config_path.exists() else None
        if config_path.is_symlink() or current != original:
            raise ConfigChangedError("SSH config changed during editing; reload and retry.")
        backup = create_backup(config_path)
        if original is not None and (backup is None or backup.read_bytes() != original):
            raise ConfigChangedError("SSH config changed while backing up; reload and retry.")
        current = config_path.read_bytes() if config_path.exists() else None
        if config_path.is_symlink() or current != original:
            raise ConfigChangedError("SSH config changed during backup; reload and retry.")
        os.replace(temporary, config_path)
        return hashlib.sha256(data).hexdigest()
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _save_connection_unlocked(connection: SSHConnection, config_path: Path, expected_hash=_UNSET, original_alias=None, replace_extra_options=False) -> None:
    """Upsert an exact alias. Groups are stored with the connection in the same atomic replacement."""
    validate_connection(connection)
    original, lines, blocks = _load(config_path, expected_hash)
    block = _target(blocks, original_alias or connection.alias)
    if original_alias is not None:
        if block is None:
            raise ValueError('The original alias no longer exists.')
        if original_alias != connection.alias and any(
                connection.alias.casefold() == pattern.casefold()
                for candidate in blocks if candidate is not block for pattern in candidate.patterns):
            raise ValueError('The destination alias already exists.')
    newline = "\r\n" if any(line.endswith("\r\n") for line in lines) else "\n"
    values = [("HostName", connection.hostname), ("Port", str(connection.port)),
              ("User", connection.username), *[("IdentityFile", value) for value in connection.identities()]]
    managed = [f"    {key} {quote_value(value)}{newline}" for key, value in values if value]
    if block:
        changed_options = changed_extra_options(block, connection) if replace_extra_options else {}
        for key, values in changed_options.items():
            managed.extend(f'    {key} {value}{newline}' for value in values)
        retained = []
        for line in lines[block.start + 1:block.end]:
            tokens = tokenize(line)
            if tokens and tokens[0].lower() in MANAGED_OPTIONS | changed_options.keys():
                comment = _comment(line)
                if comment:
                    retained.append("    " + comment)
            else:
                retained.append(line)
        header = lines[block.start].rstrip("\r\n") + newline
        if original_alias is not None and original_alias != connection.alias:
            comment = _comment(header).rstrip('\r\n')
            header = f'Host {connection.alias}' + (' ' + comment if comment else '') + newline
        lines[block.start:block.end] = [header, *managed, *retained]
    else:
        for key, values in connection.extra_options.items():
            managed.extend(f'    {key} {value}{newline}' for value in values)
        # Insert before conditional blocks so earlier wildcard defaults cannot win.
        index = next((i for i, line in enumerate(lines)
                      if tokenize(line) and tokenize(line)[0].lower() in {"host", "match"}), len(lines))
        if index and not lines[index - 1].endswith("\n"):
            lines[index - 1] += newline
        lines[index:index] = [f"Host {connection.alias}{newline}", *managed, newline]
    content = set_assignment("".join(lines), connection.alias, connection.group)
    content = set_icon(content, connection.alias, connection.icon)
    content = set_tags(content, connection.alias, connection.tags)
    if connection.disabled:
        lines = content.splitlines(keepends=True)
        block = next(b for b in parse_config(content) if b.patterns == [connection.alias])
        for index in range(block.start, block.end):
            if tokenize(lines[index]):
                lines[index] = DISABLED_PREFIX + lines[index]
        content = ''.join(lines)
    return _replace(config_path, original, content)


def _rename_connection_unlocked(old_alias: str, new_alias: str, config_path: Path, expected_hash=_UNSET) -> None:
    """Rename one header in a single backed-up replacement, preserving its body."""
    validate_alias(old_alias)
    validate_alias(new_alias)
    original, lines, blocks = _load(config_path, expected_hash)
    block = _target(blocks, old_alias)
    if block is None:
        raise ValueError(f'No simple SSH alias found: {old_alias}')
    if new_alias == old_alias:
        return
    if any(new_alias.casefold() == pattern.casefold() for b in blocks for pattern in b.patterns):
        raise ValueError('The destination alias already exists.')
    header = lines[block.start]
    newline = '\r\n' if header.endswith('\r\n') else '\n' if header.endswith('\n') else ''
    comment = _comment(header).rstrip('\r\n')
    lines[block.start] = f'Host {new_alias}' + (' ' + comment if comment else '') + newline
    _replace(config_path, original, ''.join(lines))


def _duplicate_connection_unlocked(source_alias: str, connection: SSHConnection, config_path: Path, expected_hash=_UNSET) -> None:
    """Copy a simple block while retaining raw unknown directives and comments."""
    validate_alias(source_alias)
    validate_connection(connection)
    original, lines, blocks = _load(config_path, expected_hash)
    source = _target(blocks, source_alias)
    if source is None:
        raise ValueError('The source alias no longer exists.')
    if any(connection.alias.casefold() == p.casefold() for b in blocks for p in b.patterns):
        raise ValueError('The destination alias already exists.')
    newline = '\r\n' if any(line.endswith('\r\n') for line in lines) else '\n'
    copied = [f'Host {connection.alias}{newline}']
    for key, value in (('HostName', connection.hostname), ('Port', str(connection.port)),
                       ('User', connection.username), *[('IdentityFile', value) for value in connection.identities()]):
        if value:
            copied.append(f'    {key} {quote_value(value)}{newline}')
    changed_options = changed_extra_options(source, connection)
    for key, values in changed_options.items():
        copied.extend(f'    {key} {value}{newline}' for value in values)
    for line in lines[source.start + 1:source.end]:
        # Definitions belong to the whole file, even when located between hosts.
        if line.strip().startswith((DEFINITION, HOST_ORDER)) or line.strip() == MIGRATED:
            continue
        tokens = tokenize(line)
        if tokens and tokens[0].lower() in MANAGED_OPTIONS | changed_options.keys():
            if comment := _comment(line):
                copied.append('    ' + comment)
        else:
            copied.append(line)
    if not copied[-1].endswith('\n'):
        copied[-1] += newline
    copied.append(newline)
    lines[blocks[0].start:blocks[0].start] = copied
    content = set_assignment(''.join(lines), connection.alias, connection.group)
    content = set_icon(content, connection.alias, connection.icon)
    content = set_tags(content, connection.alias, connection.tags)
    _replace(config_path, original, content)


def _delete_connection_unlocked(alias: str, config_path: Path, expected_hash=_UNSET) -> None:
    validate_alias(alias)
    original, lines, blocks = _load(config_path, expected_hash)
    block = _target(blocks, alias)
    if block is None:
        raise ValueError(f"No simple SSH alias found: {alias}")
    retained = []
    for line in lines[block.start:block.end]:
        if line.strip().startswith((ASSIGNMENT, HOST_ORDER, '#SSHMIcon', TAGS_MARKER)):
            continue
        if not tokenize(line):
            retained.append(line)
        elif comment := _comment(line):
            retained.append(comment)
    lines[block.start:block.end] = retained
    return _replace(config_path, original, "".join(lines))


def save_connection(connection, config_path: Path, expected_hash=_UNSET, *, original_alias=None, replace_extra_options=False) -> None:
    with lock_ssh_config(config_path):
        check_version(config_path, expected_hash)
        _save_connection_unlocked(connection, config_path, expected_hash, original_alias, replace_extra_options)


def delete_connection(alias, config_path: Path, expected_hash=_UNSET) -> None:
    with lock_ssh_config(config_path):
        check_version(config_path, expected_hash)
        _delete_connection_unlocked(alias, config_path, expected_hash)


def rename_connection(old_alias, new_alias, config_path: Path, expected_hash=_UNSET) -> None:
    with lock_ssh_config(config_path):
        check_version(config_path, expected_hash)
        _rename_connection_unlocked(old_alias, new_alias, config_path, expected_hash)


def duplicate_connection(source_alias, connection, config_path: Path, expected_hash=_UNSET) -> None:
    with lock_ssh_config(config_path):
        check_version(config_path, expected_hash)
        _duplicate_connection_unlocked(source_alias, connection, config_path, expected_hash)


def set_icon(content: str, alias: str, icon: str) -> str:
    lines = content.splitlines(keepends=True)
    block = next(block for block in parse_config(content) if block.patterns == [alias])
    body = [line for line in lines[block.start + 1:block.end]
            if not line.strip().split(maxsplit=1)[:1] == ['#SSHMIcon']]
    if icon:
        newline = '\r\n' if lines[block.start].endswith('\r\n') else '\n'
        if not lines[block.start].endswith(('\n', '\r')):
            lines[block.start] += newline
        body.insert(0, f'    #SSHMIcon {icon}{newline}')
    lines[block.start + 1:block.end] = body
    return ''.join(lines)


def set_tags(content: str, alias: str, tags: list[str]) -> str:
    lines = content.splitlines(keepends=True)
    block = next(block for block in parse_config(content) if block.patterns == [alias])
    body = [line for line in lines[block.start + 1:block.end]
            if not line.strip().split(maxsplit=1)[:1] == [TAGS_MARKER]]
    if tags:
        newline = '\r\n' if lines[block.start].endswith('\r\n') else '\n'
        if not lines[block.start].endswith(('\n', '\r')):
            lines[block.start] += newline
        # Keep tags directly after the icon marker, if any.
        position = next((i + 1 for i, line in enumerate(body) if line.strip().startswith('#SSHMIcon ')), 0)
        body.insert(position, f'    {format_tags(tags)}{newline}')
    lines[block.start + 1:block.end] = body
    return ''.join(lines)


def set_connection_tags(alias: str, tags: list[str], config_path: Path, expected_hash=_UNSET) -> str:
    """Replace one host's tags only, leaving every other line untouched."""
    validate_alias(alias)
    validate_tags(tags)
    with lock_ssh_config(config_path):
        check_version(config_path, expected_hash)
        original, lines, blocks = _load(config_path, expected_hash)
        if _target(blocks, alias) is None:
            raise ValueError(f'No simple SSH alias found: {alias}')
        return _replace(config_path, original, set_tags(''.join(lines), alias, tags))


def changed_extra_options(block, connection):
    previous = {key: values for key, values in block.raw_options.items() if key not in MANAGED_OPTIONS}
    updated = {}
    for key, values in connection.extra_options.items():
        updated.setdefault(key.lower(), []).extend(values)
    return {key: updated.get(key, []) for key in dict.fromkeys([*previous, *updated])
            if previous.get(key, []) != updated.get(key, [])}


def set_connection_disabled(alias: str, disabled: bool, config_path: Path, expected_hash=_UNSET):
    """Comment/uncomment directives without changing original text or metadata."""
    validate_alias(alias)
    with lock_ssh_config(config_path):
        original, lines, blocks = _load(config_path, expected_hash)
        matches = [block for block in blocks if any(p.casefold() == alias.casefold() for p in block.patterns)]
        if len(matches) != 1 or not matches[0].is_simple_alias:
            raise ValueError('Disabling requires a unique simple SSH alias.')
        block = matches[0]
        if block.disabled == disabled:
            return
        for index in range(block.start, block.end):
            line = lines[index]
            if disabled:
                if line.startswith(DISABLED_PREFIX):
                    raise ValueError('Host contains inconsistent disabled directives.')
                if tokenize(line):
                    lines[index] = DISABLED_PREFIX + line
            elif line.startswith(DISABLED_PREFIX):
                lines[index] = line[len(DISABLED_PREFIX):]
        content = ''.join(lines)
        ensure_config_is_safe_to_modify(content)
        parse_groups(content)
        return _replace(config_path, original, content)
