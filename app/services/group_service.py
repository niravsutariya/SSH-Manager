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


def reorder_group(name, before=None, path=None, expected_hash=_UNSET):
    """Reorder definition comments only; never move OpenSSH directives."""
    def transform(content):
        data = parse_groups(content)
        names = data['groups']
        if name not in names or (before is not None and before not in names):
            raise ValueError('The group no longer exists.')
        if name == before:
            return content
        names.remove(name)
        names.insert(names.index(before) if before is not None else len(names), name)
        lines = content.splitlines(keepends=True)
        positions = [i for i, line in enumerate(lines) if line.strip().startswith(DEFINITION)]
        definitions = {line.strip().split(':::', 1)[1]: line.rstrip('\r\n')
                       for line in lines if line.strip().startswith(DEFINITION)}
        for index, group_name in zip(positions, names):
            ending = '\r\n' if lines[index].endswith('\r\n') else '\n' if lines[index].endswith('\n') else ''
            lines[index] = definitions[group_name] + ending
        return ''.join(lines)
    return _change(path, transform, expected_hash)


def move_connection(alias, group, before_alias=None, path=None, expected_hash=_UNSET):
    from app.config.group_comments import HOST_ORDER
    from app.config.ssh_parser import parse_config
    def transform(content):
        data = parse_groups(content)
        if group != 'Ungrouped' and group not in data['groups']:
            raise ValueError('The destination group no longer exists.')
        blocks = parse_config(content)
        aliases = [b.patterns[0] for b in blocks if b.is_simple_alias]
        if aliases.count(alias) != 1:
            raise ValueError('The connection is missing or ambiguous.')
        members = [a for a in aliases if a != alias and data['assignments'].get(a, 'Ungrouped') == group]
        members.sort(key=lambda a: data['host_order'].get(a, float('inf')))
        if before_alias == alias:
            return content
        if before_alias is not None and before_alias not in members:
            raise ValueError('The destination connection no longer exists.')
        members.insert(members.index(before_alias) if before_alias is not None else len(members), alias)
        content = set_assignment(content, alias, group)
        lines = content.splitlines(keepends=True)
        newline = '\r\n' if '\r\n' in content else '\n'
        ranks = {name: rank for rank, name in enumerate(members)}
        for block in reversed(parse_config(content)):
            if not block.is_simple_alias or block.patterns[0] not in ranks:
                continue
            name = block.patterns[0]
            if aliases.count(name) != 1:
                raise ValueError('Cannot reorder duplicate SSH aliases.')
            body = [line for line in lines[block.start + 1:block.end] if not line.strip().startswith(HOST_ORDER)]
            lines[block.start] = lines[block.start].rstrip('\r\n') + newline
            lines[block.start + 1:block.end] = [f'    {HOST_ORDER} {ranks[name]}{newline}', *body]
        return ''.join(lines)
    return _change(path, transform, expected_hash)
