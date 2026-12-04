"""Collect upstream notices and source archives for redistributable packages."""
import hashlib
from importlib.metadata import distribution
import json
from pathlib import Path, PurePosixPath
import shutil
import sys
import sysconfig
import tarfile
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]


def main():
    notices = ROOT / 'build/third-party-notices'
    sources = ROOT / 'build/dependency-sources'
    notices.mkdir(parents=True, exist_ok=True)
    sources.mkdir(parents=True, exist_ok=True)
    versions = {'Python': sys.version.split()[0]}
    packages = ['PySide6-Essentials', 'shiboken6', 'platformdirs', 'portalocker', 'pyinstaller']
    if sys.platform == 'win32':
        packages.append('pywin32')
    for name in packages:
        dist = distribution(name)
        versions[name] = dist.version
        license_count = 0
        for file in dist.files or []:
            if any(word in str(file).lower() for word in ('license', 'copying', 'copyright', 'notice')):
                source = Path(dist.locate_file(file))
                if source.is_file():
                    target = notices / name / str(file)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(source, target)
                    license_count += 1
        if name == 'pywin32' and not license_count:
            raise RuntimeError('PyWin32 license was not found in the installed distribution.')
    python_license = Path(sysconfig.get_path('stdlib')) / 'LICENSE.txt'
    if not python_license.is_file():
            if name == 'pywin32' and not license_count:
            raise RuntimeError('PyWin32 license was not found in the installed distribution.')
    python_license = Path(sys.base_prefix) / 'LICENSE.txt'
    shutil.copyfile(python_license, notices / 'Python-LICENSE.txt')
    version = versions['PySide6-Essentials']
    minor = '.'.join(version.split('.')[:2])
    urls = [f'https://download.qt.io/official_releases/qt/{minor}/{version}/submodules/{module}-everywhere-src-{version}.tar.xz'
            for module in ('qtbase', 'qtsvg', 'qtimageformats')]
    urls.append(f'https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-{version}-src/pyside-setup-everywhere-src-{version}.tar.xz')
    manifest = []
    for url in urls:
        archive = sources / url.rsplit('/', 1)[-1]
        if not archive.exists():
            temporary = archive.with_suffix('.download')
            print('Downloading', archive.name, flush=True)
            with urlopen(url, timeout=120) as response, temporary.open('wb') as stream:
                shutil.copyfileobj(response, stream)
            temporary.replace(archive)
        manifest.append({'url': url, 'sha256': hashlib.sha256(archive.read_bytes()).hexdigest()})
        with tarfile.open(archive) as tar:
            for member in tar:
                path = PurePosixPath(member.name)
                name = path.name.lower()
                if (member.isfile() and not path.is_absolute() and '..' not in path.parts
                    and (name.startswith(('license', 'licence', 'copying', 'copyright', 'notice'))
                         or name == 'qt_attribution.json' or 'LICENSES' in path.parts)):
                    target = notices.joinpath(*path.parts)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with tar.extractfile(member) as source, target.open('wb') as output:
                        shutil.copyfileobj(source, output)
    (notices / 'versions.json').write_text(json.dumps(versions, indent=2), encoding='utf-8')
    (sources / 'sources.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    shutil.copyfile(sources / 'sources.json', notices / 'sources.json')
    for name in ('LICENSE', 'THIRD_PARTY_NOTICES.md'):
        shutil.copyfile(ROOT / name, notices / name)
    print('Prepared notices and upstream sources.', flush=True)


if __name__ == '__main__':
    main()
