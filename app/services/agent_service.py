import shutil
import subprocess
from pathlib import Path
from app.services.startup_service import find_openssh_executable


def get_agent_status() -> dict:
    executable = find_openssh_executable('ssh-add')
    if not executable:
        return {'available': False, 'message': 'ssh-add was not found. Check your OpenSSH installation.', 'key_count': 0}
    try:
        result = subprocess.run([executable, '-l'], capture_output=True, text=True, timeout=5, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        return {'available': False, 'message': f'SSH agent check failed: {error}', 'key_count': 0}
    if result.returncode == 0:
        count = sum(bool(line.strip()) for line in result.stdout.splitlines())
        return {'available': True, 'message': f'SSH agent is available with {count} loaded identities.', 'key_count': count}
    if result.returncode == 1 and 'no identities' in (result.stdout + result.stderr).lower():
        return {'available': True, 'message': 'SSH agent is available but has no identities.', 'key_count': 0}
    return {'available': False, 'message': 'Cannot contact SSH agent. Check its service and SSH_AUTH_SOCK environment.', 'key_count': 0}


def get_identity_status(value: str) -> str:
    if not value:
        return 'No key selected. OpenSSH uses its default identities or ssh-agent.'
    if '%' in value or '${' in value:
        return 'Key path uses OpenSSH tokens; availability is resolved by OpenSSH.'
    try:
        path = Path(value).expanduser()
        if not path.is_absolute():
            return 'Relative key path: availability depends on the terminal working directory.'
        return 'Key file found (contents not inspected).' if path.is_file() else 'File not found. Check the selected path.'
    except (OSError, ValueError, RuntimeError):
        return 'Unable to check this key path.'
