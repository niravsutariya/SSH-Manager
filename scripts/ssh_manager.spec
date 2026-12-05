# Reproducible platform-native PyInstaller build. No personal data is collected.
import sys
from pathlib import Path
root = Path(SPECPATH).parent
sys.path.insert(0, str(root))
from app import APP_NAME, APP_VERSION, APP_BUILD, APP_COPYRIGHT
mac = sys.platform == 'darwin'
icon = str(root / 'assets' / 'icons' / ('app.icns' if mac else 'app.ico'))
a = Analysis([str(root / 'main.py')], pathex=[str(root)],
             datas=[(str(root / 'assets/forwarding'), 'assets/forwarding'), (str(root / 'assets/sponsor'), 'assets/sponsor'), (str(root / 'assets/connection-icons'), 'assets/connection-icons'), (str(root / 'assets' / 'icons' / 'app.png'), 'assets/icons'),
                    (str(root / 'build/third-party-notices'), 'licenses')],
             excludes=['pytest', 'PIL', 'PySide6.QtSvg', 'PySide6.QtNetwork'],
             hiddenimports=[], noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name=APP_NAME,
          debug=False, strip=False, upx=False, console=False, icon=icon,
          version=str(root / 'installer' / 'windows-version.txt') if not mac else None)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name=APP_NAME)
if mac:
    app = BUNDLE(coll, name=APP_NAME + '.app', icon=icon,
                 bundle_identifier='com.sshmanager.app', version=APP_VERSION,
                 info_plist={'CFBundleShortVersionString': APP_VERSION,
                             'CFBundleVersion': APP_BUILD,
                             'NSHumanReadableCopyright': APP_COPYRIGHT,
                             'NSHighResolutionCapable': True,
                             'LSMinimumSystemVersion': '14.0',
                             'NSAppleEventsUsageDescription': 'SSH Manager opens Terminal to run the system SSH client.'})
