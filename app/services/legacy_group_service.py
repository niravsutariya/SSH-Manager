import json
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


