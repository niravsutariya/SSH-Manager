import json
import os
import tempfile
from pathlib import Path
from app.config.ssh_paths import get_app_config_directory

RESERVED_GROUPS = {'All Connections', 'Ungrouped'}


def get_groups_file() -> Path:
    return get_app_config_directory() / 'groups.json'


def validate_group(name: str) -> None:
    if (not isinstance(name, str) or not name.strip() or name != name.strip()
            or name in RESERVED_GROUPS or any(ord(c) < 32 for c in name)):
        raise ValueError('Enter a nonempty group name other than All Connections or Ungrouped.')


def load_group_data(path: Path | None = None) -> dict:
    path = path if path is not None else get_groups_file()
    if not path.exists():
        return {'groups': [], 'assignments': {}}
    data = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data, dict):
        raise ValueError('Invalid groups data: expected an object.')
    if not isinstance(data.get('assignments'), dict) and all(isinstance(v, str) for v in data.values()):
        data = {'groups': list(dict.fromkeys(data.values())), 'assignments': data}
    if not isinstance(data.get('groups'), list) or not isinstance(data.get('assignments'), dict):
        raise ValueError('Invalid groups data.')
    for name in data['groups']:
        validate_group(name)
    if len(set(data['groups'])) != len(data['groups']):
        raise ValueError('Duplicate groups in groups.json.')
    for alias, group in data['assignments'].items():
        if not isinstance(alias, str) or not alias or not isinstance(group, str) or group not in data['groups']:
            raise ValueError('Invalid group assignment.')
    return data


def _save(data: dict, path: Path | None) -> None:
    path = path if path is not None else get_groups_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(data, stream, indent=4)
            stream.write('\n')
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def get_groups(path: Path | None = None) -> list[str]:
    return load_group_data(path)['groups']


def get_connection_groups(path: Path | None = None) -> dict[str, str]:
    return load_group_data(path)['assignments']


def create_group(name: str, path: Path | None = None) -> None:
    validate_group(name)
    data = load_group_data(path)
    if name in data['groups']:
        raise ValueError('That group already exists.')
    data['groups'].append(name)
    _save(data, path)


def assign_group(alias: str, group: str, path: Path | None = None) -> None:
    data = load_group_data(path)
    if group == 'Ungrouped':
        data['assignments'].pop(alias, None)
    elif group in data['groups']:
        data['assignments'][alias] = group
    else:
        raise ValueError('The selected group no longer exists.')
    _save(data, path)


def delete_group(name: str, path: Path | None = None) -> None:
    validate_group(name)
    data = load_group_data(path)
    if name not in data['groups']:
        raise ValueError('Group does not exist.')
    data['groups'].remove(name)
    data['assignments'] = {alias: group for alias, group in data['assignments'].items() if group != name}
    _save(data, path)


def rename_assignment(old_alias: str, new_alias: str, path: Path | None = None) -> None:
    data = load_group_data(path)
    data['assignments'].pop(new_alias, None)
    if old_alias in data['assignments']:
        data['assignments'][new_alias] = data['assignments'].pop(old_alias)
    _save(data, path)
