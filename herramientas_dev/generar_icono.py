"""Genera los archivos del logo a partir del SVG.

Uso:  python herramientas_dev/generar_icono.py <logo.svg> [<logo_chico.svg>]
Escribe en recursos/: nightkeeper.svg (y nightkeeper_chico.svg), nightkeeper.png (256 px) y
nightkeeper.ico con 16, 20, 24, 32, 40, 48, 64, 128 y 256 px. Hasta 24 px usa el dibujo chico si
se da (Windows elige del .ico el tamaño que necesita).
"""
import shutil
import struct
import sys
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

app = QGuiApplication(sys.argv[:1])
RECURSOS = Path(__file__).resolve().parents[1] / "recursos"
grande = Path(sys.argv[1])
chico = Path(sys.argv[2]) if len(sys.argv) > 2 else grande
CHICOS = (16, 20, 24)
TAMANOS = (16, 20, 24, 32, 40, 48, 64, 128, 256)


def render(svg: Path, tam: int) -> QImage:
    r = QSvgRenderer(QByteArray(svg.read_bytes()))
    if not r.isValid():
        sys.exit(f"SVG invalido: {svg}")
    img = QImage(tam, tam, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    r.render(p, QRectF(0, 0, tam, tam))
    p.end()
    return img


def png_bytes(img: QImage) -> bytes:
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "PNG")
    return bytes(buf.data())


imagenes = [(t, png_bytes(render(chico if t in CHICOS else grande, t))) for t in TAMANOS]
# ICO con entradas PNG (Windows Vista en adelante)
cab = struct.pack("<HHH", 0, 1, len(imagenes))
desplaza = 6 + 16 * len(imagenes)
entradas, datos = b"", b""
for t, b in imagenes:
    entradas += struct.pack("<BBBBHHII", t % 256, t % 256, 0, 0, 1, 32, len(b), desplaza + len(datos))
    datos += b
(RECURSOS / "nightkeeper.ico").write_bytes(cab + entradas + datos)
render(grande, 256).save(str(RECURSOS / "nightkeeper.png"))
shutil.copyfile(grande, RECURSOS / "nightkeeper.svg")
if chico != grande:
    shutil.copyfile(chico, RECURSOS / "nightkeeper_chico.svg")
print("ok:", ", ".join(f"{t}px" for t, _ in imagenes))
