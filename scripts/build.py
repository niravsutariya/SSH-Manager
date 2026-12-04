"""Build on the target OS. Run with the project's virtual-environment Python."""
import argparse
import platform
import shutil
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from app import APP_NAME, APP_VERSION


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--dmg', action='store_true', help='Also create a macOS disk image')
    args = parser.parse_args()
    system = platform.system()
    if system not in {'Darwin', 'Windows'} or (args.dmg and system != 'Darwin'):
        parser.error('Build on macOS or Windows; DMG creation requires macOS.')
    subprocess.run([sys.executable, str(root / 'scripts/prepare_notices.py')], check=True, cwd=root)
    subprocess.run([sys.executable, str(root / 'scripts/create_icons.py')], check=True, cwd=root)
    subprocess.run([sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean',
                    str(root / 'scripts/ssh_manager.spec')], check=True, cwd=root)
    if args.dmg:
        releases = root / 'dist/releases'
        releases.mkdir(parents=True, exist_ok=True)
        shutil.make_archive(str(releases / f'SSH-Manager-{APP_VERSION}-ThirdPartySources'), 'zip',
                            root / 'build/dependency-sources')
        subprocess.run(['hdiutil', 'create', '-volname', APP_NAME,
                        '-srcfolder', str(root / 'dist' / (APP_NAME + '.app')),
                        '-ov', '-format', 'UDZO', str(releases / f'SSH-Manager-{APP_VERSION}.dmg')], check=True)


if __name__ == '__main__':
    main()
