"""Graba una demostración de NightkeeperPC en GIF (y fotos fijas en PNG) sin tocar el sistema.

Uso:  python herramientas_dev/demo.py <carpeta_salida>
      (QT_QPA_PLATFORM=offscreen y QT_QPA_FONTDIR=C:/Windows/Fonts para no abrir ventana)
Recorre la app con un cursor dibujado: pulsa «Analizar» del Panel (solo mide, no borra nada),
visita varias secciones y cambia a modo oscuro sin guardar la preferencia. No pulsa ningún botón
que limpie, desinstale o cambie algo.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PIL import Image, ImageDraw  # noqa: E402
from PySide6.QtCore import QPoint, QTimer  # noqa: E402
from PySide6.QtGui import QImage  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

salida = Path(sys.argv[1] if len(sys.argv) > 1 else "demo")
salida.mkdir(parents=True, exist_ok=True)
app = QApplication(sys.argv[:1])

from nightkeeper.gui import modo  # noqa: E402

modo.iniciar(app, "claro")
from nightkeeper.core import desinstalador as des  # noqa: E402
from nightkeeper.gui import pagina_panel  # noqa: E402
from nightkeeper.gui.ventana import VentanaPrincipal  # noqa: E402

# Datos de ejemplo donde la PC real diria demasiado de su dueño (para publicar la demo)
GB = 1024 ** 3
EJEMPLO = [("Steam", "Valve Corporation", 2.1), ("DaVinci Resolve", "Blackmagic Design", 6.2),
           ("Microsoft Edge", "Microsoft Corporation", 2.9), ("LibreOffice", "The Document Foundation", 1.5),
           ("Visual Studio Code", "Microsoft Corporation", 0.6), ("Spotify", "Spotify AB", 0.4),
           ("Google Chrome", "Google LLC", 1.1), ("OBS Studio", "OBS Project", 0.5),
           ("7-Zip", "Igor Pavlov", 0.01), ("VLC media player", "VideoLAN", 0.2),
           ("Discord", "Discord Inc.", 0.9), ("GIMP", "The GIMP Team", 0.4)]
des.listar_programas = lambda: [des.Programa(n, "1.0", e, "2026-11-20", int(g * GB))
                                for n, e, g in EJEMPLO]
des.listar_apps_tienda = lambda: []
pagina_panel.pausa_windows_update = lambda *a, **k: (None, "")

ANCHO, ALTO = 1280, 800
FPS = 10
v = VentanaPrincipal()
v._vigia.stop()
v.resize(ANCHO, ALTO)
v.show()

cuadros: list[Image.Image] = []
cursor = [ANCHO * 0.55, ALTO * 0.55]
pulso = [0]          # cuadros que le quedan al circulo de «clic»
FLECHA = [(0, 0), (0, 17), (4.5, 13), (7.5, 20), (10.5, 18.8), (7.6, 12), (13, 12)]


def a_pil(img: QImage) -> Image.Image:
    img = img.convertToFormat(QImage.Format_RGB888)
    return Image.frombuffer("RGB", (img.width(), img.height()), bytes(img.constBits()),
                            "raw", "RGB", img.bytesPerLine(), 1).copy()


def grabar():
    im = a_pil(v.grab().toImage()).resize((ANCHO, ALTO))
    d = ImageDraw.Draw(im, "RGBA")
    x, y = cursor
    if pulso[0]:
        r = 10 + (4 - pulso[0]) * 5
        d.ellipse((x - r, y - r, x + r, y + r), outline=(14, 124, 134, 160), width=3)
        pulso[0] -= 1
    d.polygon([(x + px, y + py) for px, py in FLECHA], fill=(255, 255, 255), outline=(20, 20, 20))
    cuadros.append(im)


def centro(w) -> tuple[float, float]:
    p = w.mapTo(v, QPoint(w.width() // 2, w.height() // 2))
    return p.x(), p.y()


pasos: list = []          # (cuadros, funcion o None); la funcion corre al empezar el paso


def esperar(seg):
    pasos.append((int(seg * FPS), None))


def mover(destino, seg=0.7):
    """Lleva el cursor a `destino` (widget o funcion que da el widget) con suavidad."""
    n = int(seg * FPS)
    estado = {}

    def empezar():
        w = destino() if callable(destino) else destino
        estado["de"] = tuple(cursor)
        estado["a"] = centro(w)
        estado["i"] = 0
    pasos.append((0, empezar))
    for _ in range(n):
        def paso():
            estado["i"] += 1
            t = estado["i"] / n
            t = t * t * (3 - 2 * t)
            cursor[0] = estado["de"][0] + (estado["a"][0] - estado["de"][0]) * t
            cursor[1] = estado["de"][1] + (estado["a"][1] - estado["de"][1]) * t
        pasos.append((1, paso))


def clic(accion):
    def hacer():
        pulso[0] = 4
        accion()
    pasos.append((0, hacer))


def foto(nombre):
    pasos.append((0, lambda: v.grab().save(str(salida / f"{nombre}.png"))))


def seccion(clave):
    claves = [c for _, c, _ in v.paginas]
    return v.botones[claves.index(clave)]


def ir(clave, seg=2.6, nombre=None):
    mover(lambda: seccion(clave))
    clic(lambda: seccion(clave).click())
    esperar(seg)
    foto(nombre or clave)


# ---------------- guion
esperar(1.5)
foto("panel_inicio")
mover(lambda: v.panel.boton, 0.9)
clic(lambda: v.panel.analizar())
esperar(9)
foto("panel")
ir("limpieza")
ir("espacio", 3)
ir("rendimiento")
ir("desinstalador", 3)
ir("inicio", 3)
ir("drivers")
mover(lambda: v.barra.b_tema if hasattr(v.barra, "b_tema") else v.b_tema)
clic(lambda: modo.poner("oscuro", guardar=False))
esperar(1.5)
ir("panel", 3, "panel_oscuro")
ir("limpieza", 2.2, "limpieza_oscuro")
esperar(0.5)

cola = list(pasos)
pendiente = [0]


def tic():
    while pendiente[0] == 0:
        if not cola:
            t.stop()
            terminar()
            return
        n, f = cola.pop(0)
        if f:
            f()
        pendiente[0] = n
    pendiente[0] -= 1
    grabar()


def terminar():
    v.bandeja.hide()
    escala = 960 / ANCHO
    chicos = [c.resize((960, int(ALTO * escala)), Image.LANCZOS) for c in cuadros]
    # una sola paleta para todo el GIF: los colores no «tiemblan» entre cuadros
    base = chicos[len(chicos) // 3].quantize(colors=128, method=Image.Quantize.MEDIANCUT)
    gif = [c.quantize(palette=base, dither=Image.Dither.NONE) for c in chicos]
    gif[0].save(salida / "demo.gif", save_all=True, append_images=gif[1:], duration=1000 // FPS,
                loop=0, optimize=True, disposal=1)
    chicos[0].save(salida / "demo.webp", save_all=True, append_images=chicos[1:],
                   duration=1000 // FPS, loop=0, quality=80, method=4)
    print(f"{len(cuadros)} cuadros en", salida)
    from PySide6.QtCore import QThreadPool
    QThreadPool.globalInstance().waitForDone(15000)
    app.quit()


t = QTimer()
t.timeout.connect(tic)
# deja que se creen las paginas diferidas antes de empezar
QTimer.singleShot(1500, lambda: t.start(1000 // FPS))
app.exec()
