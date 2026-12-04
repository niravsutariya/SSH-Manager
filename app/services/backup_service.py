import shutil
import tempfile
from pathlib import Path

from app.config.ssh_paths import get_app_config_directory


def create_backup(config_path: Path) -> Path | None:
    if not config_path.exists():
        return None
    directory = get_app_config_directory() / "backups"
    directory.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.NamedTemporaryFile(prefix="ssh_config_", suffix=".bak",
                                     dir=directory, delete=False) as backup:
        backup_path = Path(backup.name)
    try:
        shutil.copyfile(config_path, backup_path)
    except OSError:
        backup_path.unlink(missing_ok=True)
        raise
    return backup_path
