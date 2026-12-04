from pathlib import Path

from app.config.ssh_paths import get_app_config_directory, get_settings_file_path
from app.services.settings_service import load_settings


def main() -> None:
    print("=" * 40)
    print("       SSH Manager")
    print("=" * 40)
    settings_file = get_settings_file_path()
    settings = load_settings(settings_file)
    ssh_config = Path(settings["ssh_config_path"]).expanduser()

    print(f"Application: {settings['app_name']}")
    print(f"Theme: {settings['theme']}")
    print(f"Terminal: {settings['terminal']}")
    print("\nSSH Configuration:")
    print(f"Path: {ssh_config}")
    print(f"Exists: {ssh_config.exists()}")
    if ssh_config.exists():
        print("SSH config file found.")
    else:
        print("SSH config file not found yet.")

    print("\nApplication Settings:")
    print(f"Directory: {get_app_config_directory()}")
    print(f"Settings: {settings_file}")
    print("\nSSH Manager initialized successfully!")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as error:
        raise SystemExit(f"Could not initialize SSH Manager: {error}") from error
