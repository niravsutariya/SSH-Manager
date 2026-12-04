# Third-party software

SSH Manager's MIT license applies to its own source and artwork. Dependencies retain their copyrights and licenses.

| Component | License / upstream |
| --- | --- |
| Python | [PSF license and included notices](https://docs.python.org/3/license.html) |
| Qt / PySide6 / Shiboken6 | LGPL-3.0 option for the modules used; [Qt open-source licensing](https://www.qt.io/development/download-open-source), [Qt for Python source](https://code.qt.io/cgit/pyside/pyside-setup.git/) |
| platformdirs | MIT, [source](https://github.com/tox-dev/platformdirs) |
| Portalocker | BSD-3-Clause, [source](https://github.com/wolph/portalocker) |
| PyWin32 (Windows) | [PSF-based license and included notices](https://github.com/mhammond/pywin32/blob/main/License.txt) |
| PyInstaller bootloader | GPL with its application-distribution exception, [license](https://pyinstaller.org/en/stable/license.html) |

Qt includes further third-party components. Packages contain a `licenses/` directory with upstream license/copyright texts, attribution files, and a dependency version manifest. On macOS it is under the app's `Contents/Resources`; on Windows it is under `_internal`. The source archives for the bundled Qt modules and Qt for Python are also attached to releases as `ThirdPartySources.zip` and contain their build instructions and third-party source material. Those archives are unmodified upstream sources, not MIT-licensed SSH Manager code.

Qt/PySide libraries are dynamically bundled in a one-directory PyInstaller build. Users may modify these libraries and rebuild the application with compatible replacements; the project imposes no restriction on reverse engineering needed to debug such modifications. Use the source checkout, a Python environment with the replacement libraries, and `scripts/build.py`. Local builds are not required to use the release dependency pins. Replacing a signed Mach-O file may require locally re-signing the rebuilt macOS bundle; the build tool performs ad-hoc signing.

Build-time dependencies such as Pillow and pytest are not intentionally bundled as runtime application libraries. OpenSSH is provided by the operating system and is not distributed in these packages.
