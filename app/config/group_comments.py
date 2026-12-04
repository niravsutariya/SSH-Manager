"""SSH Manager metadata comments. OpenSSH ignores these lines."""
from uuid import UUID, uuid4
from app.config.ssh_parser import parse_config, tokenize

DEFINITION = '#SSHM_GROUP:'
ASSIGNMENT = '#SSHMGroup'
HOST_ORDER = '#SSHMOrder'
MIGRATED = '#SSHM_LEGACY_GROUPS_MIGRATED'
RESERVED_GROUPS = {'All Connections', 'Ungrouped'}


def validate_group(name):
    if (not isinstance(name, str) or not name.strip() or name != name.strip()
            or name in RESERVED_GROUPS or any(ord(c) < 32 or ord(c) == 127 for c in name)
            or name.endswith('\\')):
        raise ValueError('Enter a nonempty group name without control characters.')


def group_id(value):
    try:
        return str(UUID(value)).upper()
    except (ValueError, AttributeError) as error:
        raise ValueError('Invalid SSH Manager group UUID.') from error


def parse_groups(content):
    lines = content.splitlines(keepends=True)
    blocks = parse_config(content)
    ids, assignments, host_order = {}, {}, {}
    first_section = next((i for i, line in enumerate(lines)
                          if tokenize(line) and tokenize(line)[0].lower() in {'host', 'match'}), len(lines))
    for i, line in enumerate(lines):
        text = line.strip()
        if text.startswith(DEFINITION):
            parts = text[len(DEFINITION):].split(':::', 1)
            if len(parts) != 2:
                raise ValueError('Invalid SSH Manager group definition.')
            identifier, name = group_id(parts[0]), parts[1]
            validate_group(name)
            if identifier in ids or name in ids.values():
                raise ValueError('Duplicate SSH Manager group UUID or name.')
            ids[identifier] = name
    for i, line in enumerate(lines):
        text = line.strip()
        if not text.startswith(ASSIGNMENT):
            continue
        parts = text.split()
        if len(parts) != 2 or parts[0] != ASSIGNMENT:
            raise ValueError('Invalid SSH Manager group assignment.')
        identifier = group_id(parts[1])
        if identifier not in ids:
            raise ValueError('SSH Manager assignment references an undefined group UUID.')
        owners = [b for b in blocks if b.start < i < b.end]
        if len(owners) != 1 or not owners[0].is_simple_alias:
            raise ValueError('Group assignments require a simple Host block.')
        alias = owners[0].patterns[0]
        if alias in assignments or sum(alias in b.patterns for b in blocks) != 1:
            raise ValueError('Ambiguous SSH Manager group assignment.')
        assignments[alias] = ids[identifier]
    for i, line in enumerate(lines):
        if not line.strip().startswith(HOST_ORDER):
            continue
        parts = line.split()
        if len(parts) != 2 or parts[0] != HOST_ORDER or not parts[1].isascii() or not parts[1].isdigit():
            raise ValueError('Invalid SSH Manager host order.')
        owners = [b for b in blocks if b.start < i < b.end]
        if len(owners) != 1 or not owners[0].is_simple_alias:
            raise ValueError('Host order requires a simple Host block.')
        alias = owners[0].patterns[0]
        if alias in host_order or sum(alias in b.patterns for b in blocks) != 1:
            raise ValueError('Ambiguous SSH Manager host order.')
        host_order[alias] = int(parts[1])
    return {'groups': list(ids.values()), 'assignments': assignments, 'ids': ids, 'host_order': host_order,
            'legacy_migrated': any(line.strip() == MIGRATED for line in lines[:first_section])}


def ensure_group(content, name):
    validate_group(name)
    data = parse_groups(content)
    if name in data['groups']:
        return content, next(key for key, value in data['ids'].items() if value == name)
    identifier = str(uuid4()).upper()
    newline = '\r\n' if '\r\n' in content else '\n'
    lines = content.splitlines(keepends=True)
    index = next((i for i, line in enumerate(lines)
                  if tokenize(line) and tokenize(line)[0].lower() in {'host', 'match'}), len(lines))
    if index and not lines[index - 1].endswith('\n'):
        lines[index - 1] += newline
    lines.insert(index, f'{DEFINITION}{identifier}:::{name}{newline}')
    return ''.join(lines), identifier


def set_assignment(content, alias, name):
    parse_groups(content)
    identifier = None
    if name != 'Ungrouped':
        content, identifier = ensure_group(content, name)
    blocks = parse_config(content)
    matches = [b for b in blocks if alias in b.patterns]
    if len(matches) != 1 or not matches[0].is_simple_alias:
        raise ValueError('Group assignment requires a unique simple SSH alias.')
    block = matches[0]
    lines = content.splitlines(keepends=True)
    newline = '\r\n' if '\r\n' in content else '\n'
    body = [line for line in lines[block.start + 1:block.end]
            if not line.strip().startswith(ASSIGNMENT)]
    if identifier:
        lines[block.start] = lines[block.start].rstrip('\r\n') + newline
        body.insert(0, f'    {ASSIGNMENT} {identifier}{newline}')
    lines[block.start + 1:block.end] = body
    return ''.join(lines)
