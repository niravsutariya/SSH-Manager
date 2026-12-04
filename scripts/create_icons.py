from pathlib import Path
from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

root = Path(__file__).resolve().parents[1]
directory = root / 'assets' / 'icons'
# Deterministic source artwork; no fonts or platform-dependent glyph rendering.
canvas = QImage(1024, 1024, QImage.Format.Format_ARGB32)
canvas.fill(Qt.GlobalColor.transparent)
painter = QPainter(canvas)
QSvgRenderer(str(directory / 'app.svg')).render(painter)
painter.end()
if not canvas.save(str(directory / 'app.png')):
    raise RuntimeError('Unable to write icon PNG')
source = Image.open(directory / 'app.png').convert('RGBA')
source.save(directory / 'app.ico', format='ICO', sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])
source.save(directory / 'app.icns', format='ICNS')
print('Generated PNG, ICO and ICNS icons.')
