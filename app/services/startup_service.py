import os
import platform
import shutil
from pathlib import Path
from app.config.ssh_paths import get_ssh_directory, get_ssh_config_path


def find_openssh_executable(name: str = 'ssh') -> str | None:
    executable = shutil.which(name)
    if executable:
        return executable
    if platform.system() == 'Darwin':
        candidate = Path('/usr/bin') / name
    elif platform.system() == 'Windows':
        root = os.environ.get('SystemRoot')
        if not root:
            return None
        candidate = Path(root) / 'System32' / 'OpenSSH' / (name + '.exe')
    else:
        return None
    return str(candidate) if candidate.is_file() else None


def get_startup_status(config_path: Path | None = None) -> dict:
    path = config_path if config_path is not None else get_ssh_config_path()
    executable = find_openssh_executable()
    return {'ssh_available': executable is not None, 'ssh_executable': executable,
            'ssh_directory_exists': get_ssh_directory().is_dir(),
            'config_exists': path.is_file(), 'config_path': path}


def create_ssh_directory() -> Path:
    directory = get_ssh_directory()
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    if os.name != 'nt':
        directory.chmod(0o700)
    return directory
