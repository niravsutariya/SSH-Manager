from pathlib import Path

from platformdirs import user_config_path

APP_NAME = "SSH Manager"


def get_ssh_directory() -> Path:
    return Path.home() / ".ssh"


def get_ssh_config_path() -> Path:
    return get_ssh_directory() / "config"


def get_app_config_directory() -> Path:
    return user_config_path(APP_NAME, appauthor=False)


def get_settings_file_path() -> Path:
    return get_app_config_directory() / "settings.json"
