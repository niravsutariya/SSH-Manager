import json
from pathlib import Path
from app.utils.json_storage import write_json

from app.config.ssh_paths import APP_NAME, get_ssh_config_path

DEFAULT_SETTINGS = {
    "app_name": APP_NAME,
    "theme": "system",
    "terminal": "external",
    "ssh_config_path": str(get_ssh_config_path()),
}


def save_settings(settings_file: Path, settings: dict) -> None:
    write_json(settings_file, settings)


def load_settings(settings_file: Path) -> dict:
    if not settings_file.exists():
        save_settings(settings_file, DEFAULT_SETTINGS.copy())

    try:
        settings = json.loads(settings_file.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"Invalid settings file: {settings_file}") from error

    if not isinstance(settings, dict):
        raise ValueError(f"Settings must be a JSON object: {settings_file}")
    for key in DEFAULT_SETTINGS:
        if key in settings and not isinstance(settings[key], str):
            raise ValueError(f"Setting '{key}' must be a string: {settings_file}")

    return DEFAULT_SETTINGS | settings
