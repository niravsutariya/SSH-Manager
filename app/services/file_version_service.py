import hashlib
from pathlib import Path


def get_file_hash(path: Path) -> str | None:
    if path.is_symlink():
        raise ValueError('Symbolic SSH config files are not supported for editing.')
    if path.exists() and not path.is_file():
        raise ValueError('SSH config path is not a regular file.')
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except FileNotFoundError:
        return None
    except IsADirectoryError as error:
        raise ValueError('SSH config path is not a regular file.') from error


def has_file_changed(path: Path, expected_hash: str | None) -> bool:
    return get_file_hash(path) != expected_hash
