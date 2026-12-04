"""Renderiza un logo SVG a PNG en varios tamaños y arma una hoja de prueba.

Uso:  python herramientas_dev/render_logo.py <logo.svg> <carpeta_salida>
Deja <nombre>_256.png, _48.png, _32.png, _16.png y <nombre>_hoja.png (los tamaños sobre el fondo
oscuro de la app, sobre blanco y una maqueta de la barra lateral) para juzgar si se lee en chico.
"""
import sys
from pathlib import Path

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

app = QGuiApplication(sys.argv[:1])
svg, salida = Path(sys.argv[1]), Path(sys.argv[2])
salida.mkdir(parents=True, exist_ok=True)
r = QSvgRenderer(QByteArray(svg.read_bytes()))
if not r.isValid():
    sys.exit(f"SVG invalido: {svg}")


def png(tam: int) -> QImage:
    img = QImage(tam, tam, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    r.render(p, QRectF(0, 0, tam, tam))
    p.end()
    return img


tams = (256, 48, 32, 16)
imgs = {t: png(t) for t in tams}
for t, img in imgs.items():
    img.save(str(salida / f"{svg.stem}_{t}.png"))

hoja = QImage(760, 330, QImage.Format_ARGB32_Premultiplied)
hoja.fill(QColor("#0A1430"))
p = QPainter(hoja)
p.setRenderHint(QPainter.Antialiasing)
p.fillRect(470, 0, 290, 160, QColor("#F3F4F6"))
p.drawImage(20, 20, imgs[256].scaled(200, 200, Qt.KeepAspectRatio, Qt.SmoothTransformation))
x = 250
for t in (48, 32, 16):
    p.drawImage(x, 40, imgs[t])
    p.drawImage(x + 260, 40, imgs[t])            # sobre blanco
    x += t + 24
# maqueta de la barra lateral: logo 36 px + nombre
p.fillRect(250, 200, 236, 110, QColor(8, 12, 28))
p.drawImage(266, 220, png(72).scaled(36, 36, Qt.KeepAspectRatio, Qt.SmoothTransformation))
f = QFont("Segoe UI", 13)
f.setBold(True)
p.setFont(f)
p.setPen(QColor("#EAF1FF"))
p.drawText(310, 236, "NightkeeperPC")
f2 = QFont("Segoe UI", 7)
p.setFont(f2)
p.setPen(QColor("#22D3EE"))
p.drawText(311, 252, "M A N T E N I M I E N T O")
# barra de tareas: 24 px sobre gris oscuro
p.fillRect(520, 200, 220, 110, QColor("#202020"))
p.drawImage(612, 243, png(24))
p.end()
hoja.save(str(salida / f"{svg.stem}_hoja.png"))
print("ok", salida)
