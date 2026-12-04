import json
from datetime import datetime, timezone
from pathlib import Path
from app.config.ssh_paths import get_app_config_directory
from app.config.ssh_writer import validate_alias
from app.utils.json_storage import write_json


def get_history_file() -> Path:
    return get_app_config_directory() / 'connection_history.json'


def load_history(path: Path | None = None) -> dict:
    path = path if path is not None else get_history_file()
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data, dict):
        raise ValueError('Connection history must be a JSON object.')
    for alias, entry in data.items():
        if not isinstance(alias, str) or not isinstance(entry, dict) or not isinstance(entry.get('last_launched_at'), str):
            raise ValueError('Invalid connection history entry.')
        try:
            timestamp = datetime.fromisoformat(entry['last_launched_at'])
        except ValueError as error:
            raise ValueError('Invalid launch timestamp.') from error
        if timestamp.tzinfo is None:
            raise ValueError('Launch timestamps must include a timezone.')
    return data


def record_connection_launch(alias: str, path: Path | None = None) -> None:
    validate_alias(alias)
    history = load_history(path)
    history[alias] = {'last_launched_at': datetime.now(timezone.utc).isoformat()}
    write_json(path if path is not None else get_history_file(), history)


def get_last_launched(alias: str, path: Path | None = None) -> str | None:
    return load_history(path).get(alias, {}).get('last_launched_at')


def rename_history(old_alias: str, new_alias: str, path: Path | None = None) -> None:
    history = load_history(path)
    if old_alias == new_alias:
        return
    previous = history.pop(new_alias, None)
    if old_alias in history:
        history[new_alias] = history.pop(old_alias)
        previous = True
    if previous is not None:
        write_json(path if path is not None else get_history_file(), history)
