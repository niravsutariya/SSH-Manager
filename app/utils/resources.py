from pathlib import Path


def icon_path() -> Path:
    # PyInstaller preserves __file__ relative to the bundled data root.
    return Path(__file__).resolve().parents[2] / 'assets' / 'icons' / 'app.png'
