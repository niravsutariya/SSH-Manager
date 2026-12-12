import json
from pathlib import Path
from app.utils.json_storage import write_json

from app.config.ssh_paths import APP_NAME, get_ssh_config_path
from app.config.tags import PREDEFINED_TAGS

DEFAULT_SETTINGS = {
    "app_name": APP_NAME,
    "theme": "system",
    "terminal": "external",
    "show_menu_bar": True,
    "menu_bar_action": "Connection Menu",
    "start_at_login": False,
    "ssh_command": "ssh alias",
    "check_host_availability": True,
    "ssh_config_path": str(get_ssh_config_path()),
    # Custom tag colors and the tags offered in the host menu; host tags themselves live in SSH config.
    "custom_tags": {},
    "favorite_tags": list(PREDEFINED_TAGS),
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
        if key in settings and type(settings[key]) is not type(DEFAULT_SETTINGS[key]):
            raise ValueError(f"Setting '{key}' has an invalid type: {settings_file}")

    return DEFAULT_SETTINGS | settings
