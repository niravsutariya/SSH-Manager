"""Groups live in SSH config; every mutation uses the config writer's transaction."""
from pathlib import Path
from app.config.ssh_paths import get_ssh_config_path
from app.config.group_comments import (parse_groups, ensure_group, set_assignment,
                                       validate_group, RESERVED_GROUPS, DEFINITION, ASSIGNMENT, MIGRATED, group_id)
from app.config.ssh_writer import _load, _replace, _UNSET
from app.services.config_lock_service import lock_ssh_config


def load_group_data(path: Path | None = None):
    path = path if path is not None else get_ssh_config_path()
    try:
        return parse_groups(path.read_bytes().decode('utf-8'))
    except FileNotFoundError:
        return parse_groups('')


def get_groups(path=None):
    return load_group_data(path)['groups']


def get_connection_groups(path=None):
    return load_group_data(path)['assignments']


def _change(path, transform, expected_hash):
    path = path if path is not None else get_ssh_config_path()
    with lock_ssh_config(path):
        original, lines, _ = _load(path, expected_hash)
        content = ''.join(lines)
        parse_groups(content)
        updated = transform(content)
        parse_groups(updated)
        return _replace(path, original, updated)


def create_group(name, path=None, expected_hash=_UNSET):
    validate_group(name)
    def transform(content):
        if name in parse_groups(content)['groups']:
            raise ValueError('That group already exists.')
        return ensure_group(content, name)[0]
    return _change(path, transform, expected_hash)


def assign_group(alias, group, path=None, expected_hash=_UNSET):
    return _change(path, lambda content: set_assignment(content, alias, group), expected_hash)


def delete_group(name, path=None, expected_hash=_UNSET):
    def transform(content):
        data = parse_groups(content)
        if name not in data['groups']:
            raise ValueError('Group does not exist.')
        identifier = next(key for key, value in data['ids'].items() if value == name)
        retained = []
        for line in content.splitlines(keepends=True):
            text = line.strip()
            if text.startswith(DEFINITION) and group_id(text[len(DEFINITION):].split(':::', 1)[0]) == identifier:
                continue
            if text.startswith(ASSIGNMENT) and group_id(text.split()[1]) == identifier:
                continue
            retained.append(line)
        return ''.join(retained)
    return _change(path, transform, expected_hash)


def rename_group(old_name, new_name, path=None, expected_hash=_UNSET):
    validate_group(new_name)
    def transform(content):
        data = parse_groups(content)
        if old_name not in data['groups'] or new_name in data['groups']:
            raise ValueError('Group is missing or the new name already exists.')
        lines = content.splitlines(keepends=True)
        for i, line in enumerate(lines):
            text = line.strip()
            if text.startswith(DEFINITION) and text.split(':::', 1)[1] == old_name:
                ending = '\r\n' if line.endswith('\r\n') else '\n'
                lines[i] = text.split(':::', 1)[0] + ':::' + new_name + ending
        return ''.join(lines)
    return _change(path, transform, expected_hash)


def migrate_legacy_groups(legacy_path, config_path, expected_hash=_UNSET):
    from app.services.legacy_group_service import load_group_data as load_legacy
    legacy = load_legacy(legacy_path)
    def transform(content):
        data = parse_groups(content)
        if data['legacy_migrated']:
            return content
        for name in legacy['groups']:
            content, _ = ensure_group(content, name)
        for alias, name in legacy['assignments'].items():
            if alias in data['assignments'] and data['assignments'][alias] != name:
                raise ValueError(f'Conflicting group for {alias}; resolve it before migration.')
            content = set_assignment(content, alias, name)
        newline = '\r\n' if '\r\n' in content else '\n'
        return MIGRATED + newline + content
    # Leave the legacy file unchanged as a recovery copy. Migration is idempotent.
    return _change(config_path, transform, expected_hash)
