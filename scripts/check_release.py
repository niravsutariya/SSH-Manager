"""Reject a release tag whose version differs from the app or installer metadata."""
import os
from pathlib import Path
import sys

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from app import APP_VERSION

if os.environ.get('GITHUB_REF_NAME') != f'v{APP_VERSION}':
    raise SystemExit('Release tag must equal v' + APP_VERSION)
installer = (root / 'installer/windows-installer.iss').read_text()
version = (root / 'installer/windows-version.txt').read_text()
if f'#define AppVersion "{APP_VERSION}"' not in installer or f"'FileVersion', '{APP_VERSION}'" not in version:
    raise SystemExit('Windows metadata must match APP_VERSION')
print('Release metadata matches', APP_VERSION)
