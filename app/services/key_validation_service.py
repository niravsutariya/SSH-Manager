import os
import stat
from pathlib import Path


def validate_private_key_path(identity_file: str) -> list[str]:
    if not identity_file.strip() or identity_file.lower() == 'none':
        return []
    if '%' in identity_file or '${' in identity_file:
        return ['OpenSSH expands this key path; availability cannot be checked here.']
    path = Path(identity_file).expanduser()
    warnings = ['Private key path is a symbolic link.'] if path.is_symlink() else []
    try:
        if not path.exists():
            return warnings + ['Private key file does not exist.']
        if not path.is_file():
            return warnings + ['Private key path is not a regular file.']
        if os.name == 'posix' and stat.S_IMODE(path.stat().st_mode) & 0o077:
            warnings.append('Private key permissions are too broad. Consider chmod 600 on the key.')
    except OSError:
        warnings.append('Private key path could not be checked. Check access permissions.')
    return warnings
