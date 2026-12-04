from contextlib import contextmanager
from pathlib import Path
import os
import portalocker


@contextmanager
def lock_ssh_config(config_path: Path, timeout: float = 10):
    # Resolve parent aliases, but never dereference a symbolic config itself.
    config_path = config_path.parent.resolve() / config_path.name
    lock_path = config_path.with_name(config_path.name + '.ssh-manager.lock')
    lock_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if lock_path.is_symlink():
        raise ValueError('Symbolic SSH Manager lock files are not supported.')
    fd = os.open(lock_path, os.O_CREAT | os.O_APPEND | os.O_WRONLY | getattr(os, 'O_NOFOLLOW', 0), 0o600)
    os.close(fd)
    try:
        with portalocker.Lock(str(lock_path), mode='a', timeout=timeout):
            yield
    except portalocker.exceptions.LockException as error:
        raise RuntimeError('SSH config is busy in another SSH Manager process. Try again after it finishes.') from error
