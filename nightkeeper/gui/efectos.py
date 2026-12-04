"""Efectos visuales: fondo tecnologico, vidrio de Windows 11, iconos, anillos animados y brillos."""
from __future__ import annotations

import ctypes
import math
from ctypes import wintypes

from PySide6.QtCore import QByteArray, QEvent, QLineF, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (QBrush, QColor, QConicalGradient, QFont, QFontMetrics, QIcon, QLinearGradient,
                           QPainter, QPainterPath, QPen, QPixmap, QRadialGradient)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QGraphicsDropShadowEffect, QWidget

from . import tema


# ---------------------------------------------------------------- vidrio de Windows
class _MARGINS(ctypes.Structure):
    _fields_ = [("l", ctypes.c_int), ("r", ctypes.c_int), ("t", ctypes.c_int), ("b", ctypes.c_int)]


def aplicar_vidrio(hwnd: int) -> bool:
    """Pide a Windows 11 el fondo acrilico (vidrio esmerilado) detras de la ventana.
    Devuelve False si Windows no lo permite (Windows 10 o efectos apagados)."""
    try:
        dwm = ctypes.windll.dwmapi
        h = wintypes.HWND(hwnd)
        oscuro = ctypes.c_int(1)
        dwm.DwmSetWindowAttribute(h, 20, ctypes.byref(oscuro), 4)        # modo oscuro
        esquinas = ctypes.c_int(2)
        dwm.DwmSetWindowAttribute(h, 33, ctypes.byref(esquinas), 4)      # esquinas redondeadas
        margenes = _MARGINS(-1, -1, -1, -1)
        dwm.DwmExtendFrameIntoClientArea(h, ctypes.byref(margenes))
        acrilico = ctypes.c_int(3)                                       # DWMSBT_TRANSIENTWINDOW
        return dwm.DwmSetWindowAttribute(h, 38, ctypes.byref(acrilico), 4) == 0
    except Exception:     # noqa: BLE001
        return False


# ---------------------------------------------------------------- fondo
class Fondo(QWidget):
    """Degradado profundo con brillos de color y una cuadricula tenue, estilo tecnologico.
    Con vidrio activo se pinta semitransparente para que se vea el esmerilado de Windows."""

    def __init__(self, padre=None):
        super().__init__(padre)
        self.vidrio = False
        self.acento = (tema.ACENTO, tema.VIOLETA)      # cambia con la seccion abierta
        self.setAttribute(Qt.WA_StyledBackground, False)

    def poner_acento(self, c1: str, c2: str) -> None:
        if self.acento != (c1, c2):
            self.acento = (c1, c2)
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.rect()
        alfa = 0.80 if self.vidrio else 1.0
        g = QLinearGradient(0, 0, r.width(), r.height())
        g.setColorAt(0.0, tema.con_alfa(tema.FONDO_1, alfa))
        g.setColorAt(0.55, tema.con_alfa(tema.FONDO_2, alfa))
        g.setColorAt(1.0, tema.con_alfa(tema.FONDO_3, alfa))
        if self.vidrio:
            p.setCompositionMode(QPainter.CompositionMode_Source)
        p.fillRect(r, g)
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        for cx, cy, radio, color, a in ((0.85, 0.05, 0.55, self.acento[0], 0.16),
                                        (0.10, 0.95, 0.50, self.acento[1], 0.14),
                                        (0.55, 0.60, 0.35, tema.AZUL, 0.07)):
            rg = QRadialGradient(QPointF(r.width() * cx, r.height() * cy), max(r.width(), r.height()) * radio)
            rg.setColorAt(0, tema.con_alfa(color, a))
            rg.setColorAt(1, tema.con_alfa(color, 0))
            p.fillRect(r, rg)
        p.setPen(QPen(tema.con_alfa("#FFFFFF", 0.025), 1))
        paso = 36
        for x in range(0, r.width(), paso):
            p.drawLine(x, 0, x, r.height())
        for y in range(0, r.height(), paso):
            p.drawLine(0, y, r.width(), y)


# ---------------------------------------------------------------- iconos
_TRAZOS = {
    "panel": '<path d="M4 13a8 8 0 1 1 16 0"/><path d="M12 13l4-4"/><circle cx="12" cy="13" r="1.4"/>'
             '<path d="M5 19h14"/>',
    "limpieza": '<path d="M14 3l-3.5 8"/><path d="M6.5 11h9l1.5 10H5z"/><path d="M9 15v3M12.5 15v3"/>'
                '<path d="M19 4l.7 1.3L21 6l-1.3.7L19 8l-.7-1.3L17 6l1.3-.7z"/>',
    "rendimiento": '<path d="M13 2L5 13h6l-1 9 8-11h-6z"/>',
    "desinstalador": '<rect x="4" y="4" width="7" height="7" rx="1.5"/><rect x="13" y="4" width="7" '
                     'height="7" rx="1.5"/><rect x="4" y="13" width="7" height="7" rx="1.5"/>'
                     '<path d="M14 15l5 5M19 15l-5 5"/>',
    "drivers": '<rect x="6" y="6" width="12" height="12" rx="2"/><rect x="9.5" y="9.5" width="5" '
               'height="5" rx="1"/><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/>',
    "inicio": '<path d="M12 3v8"/><path d="M6.3 7.3a8 8 0 1 0 11.4 0"/>',
    "herramientas": '<path d="M14.7 6.3a4 4 0 0 0-5.4 5.2L3.5 17.3a1.8 1.8 0 0 0 2.6 2.6l5.8-5.8a4 4 0 0 0 '
                    '5.2-5.4l-2.6 2.6-2.3-.5-.5-2.3z"/>',
    "actualizar": '<path d="M20 11a8 8 0 0 0-14.5-4.5L4 8"/><path d="M4 4v4h4"/>'
                  '<path d="M4 13a8 8 0 0 0 14.5 4.5L20 16"/><path d="M20 20v-4h-4"/>',
    "privacidad": '<path d="M12 3l7 3v5c0 4.5-3 8.5-7 10-4-1.5-7-5.5-7-10V6z"/>'
                  '<path d="M9.5 12a2.5 2.5 0 0 1 5 0v0"/><rect x="9" y="12" width="6" height="4.5" rx="1"/>',
    "espacio": '<path d="M12 3a9 9 0 1 0 9 9h-9z"/><path d="M15 2.6A9 9 0 0 1 21.4 9H15z"/>',
    "equipo": '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M9 20h6M12 16v4"/>'
              '<rect x="9.5" y="7.5" width="5" height="5" rx="1"/>',
    "minimizar": '<path d="M6 12h12"/>',
    "maximizar": '<rect x="6" y="6" width="12" height="12" rx="1.5"/>',
    "restaurar": '<rect x="5" y="9" width="10" height="10" rx="1.5"/><path d="M9 9V6.5A1.5 1.5 0 0 1 '
                 '10.5 5H17.5A1.5 1.5 0 0 1 19 6.5V13.5A1.5 1.5 0 0 1 17.5 15H15"/>',
    "cerrar": '<path d="M7 7l10 10M17 7L7 17"/>',
    "escudo": '<path d="M12 3l7 3v6c0 4.5-3 8-7 9-4-1-7-4.5-7-9V6z"/><path d="M9 12l2 2 4-4"/>',
    "memoria": '<rect x="3" y="7" width="18" height="10" rx="2"/><path d="M7 7v10M11 7v10M15 7v10'
               'M7 17v3M17 17v3"/>',
    "basura": '<path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"/>',
    "cohete": '<path d="M12 15l-3-3c1-4 4-8 10-9-1 6-5 9-9 10z"/><path d="M9 12l-4 1-2 3 4 1M12 15l-1 4'
              ' -3 2-1-4"/><circle cx="15" cy="9" r="1.5"/>',
}


def icono(nombre: str, color: str = tema.TEXTO, tam: int = 20) -> QIcon:
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
           f'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">{_TRAZOS[nombre]}</svg>')
    render = QSvgRenderer(QByteArray(svg.encode()))
    ico = QIcon()
    for escala in (1, 2):
        pm = QPixmap(tam * escala, tam * escala)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        render.render(p)
        p.end()
        pm.setDevicePixelRatio(escala)
        ico.addPixmap(pm)
    return ico


def mosaico(nombre: str, c1: str, c2: str, tam: int = 58) -> QPixmap:
    """Icono de una seccion dentro de un cuadro redondeado con su degradado (para la cabecera)."""
    escala = 2
    pm = QPixmap(tam * escala, tam * escala)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    r = QRectF(1, 1, tam * escala - 2, tam * escala - 2)
    g = QLinearGradient(r.topLeft(), r.bottomRight())
    g.setColorAt(0, tema.con_alfa(c1, 0.30))
    g.setColorAt(1, tema.con_alfa(c2, 0.22))
    p.setBrush(g)
    p.setPen(QPen(tema.con_alfa(c1, 0.65), 1.5 * escala))
    p.drawRoundedRect(r, 16 * escala, 16 * escala)
    lado = tam * escala * 0.52
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{c1}" '
           f'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">{_TRAZOS[nombre]}</svg>')
    QSvgRenderer(QByteArray(svg.encode())).render(
        p, QRectF((tam * escala - lado) / 2, (tam * escala - lado) / 2, lado, lado))
    p.end()
    pm.setDevicePixelRatio(escala)
    return pm


def icono_doble(nombre: str, tam: int = 20, color: str = tema.ACENTO) -> QIcon:
    """Icono gris que se vuelve del color de su seccion al estar marcado (barra lateral)."""
    ico = QIcon()
    for estado, color in ((QIcon.Off, tema.TENUE), (QIcon.On, color)):
        base = icono(nombre, color, tam)
        for pm_tam in (QSize(tam, tam), QSize(tam * 2, tam * 2)):
            ico.addPixmap(base.pixmap(pm_tam), QIcon.Normal, estado)
    return ico


# ---------------------------------------------------------------- brillos
def brillo(widget: QWidget, color: str = tema.ACENTO, radio: int = 28, alfa: float = 0.55) -> None:
    sombra = QGraphicsDropShadowEffect(widget)
    sombra.setBlurRadius(radio)
    sombra.setOffset(0, 0)
    sombra.setColor(tema.con_alfa(color, alfa))
    widget.setGraphicsEffect(sombra)


# ---------------------------------------------------------------- boton de analisis
class BotonAnalisis(QWidget):
    """Boton circular grande con un anillo de luz que gira mientras trabaja."""
    clicked = Signal()

    def __init__(self, texto: str = "ANALIZAR", tam: int = 230, padre=None):
        super().__init__(padre)
        self.setFixedSize(tam, tam)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)        # con Tab se llega; Enter o Espacio lo pulsan
        self.texto, self.subtexto = texto, "toca para empezar"
        self.setAccessibleName(texto.capitalize())
        self.angulo = 0.0
        self.trabajando = False
        self.encima = False
        self.pulso = 0.0
        self._marcas: tuple[float, list[QLineF]] | None = None     # radio y las 60 marcas (se calculan una vez)
        self._letra: tuple[tuple[str, int], int] | None = None     # (texto, ancho) -> tamano de letra
        self._ventana = None
        # el reloj solo corre con el boton a la vista: 60 fps trabajando, 20 fps en reposo
        self.reloj = QTimer(self)
        self.reloj.timeout.connect(self._paso)

    def _intervalo(self) -> int:
        return 16 if self.trabajando else 50

    def _animar(self):
        """Arranca o para el reloj segun si el boton se ve (no oculto ni con la ventana minimizada)."""
        ventana = self.window()
        if self.isVisible() and not (ventana and ventana.isMinimized()):
            self.reloj.start(self._intervalo())
        else:
            self.reloj.stop()

    def _paso(self):
        paso = self.reloj.interval() / 16          # la velocidad no cambia con los fps
        self.angulo = (self.angulo + (6 if self.trabajando else 0.6) * paso) % 360
        self.pulso = (self.pulso + 0.035 * paso) % (2 * math.pi)
        self.update()

    def poner(self, texto: str, subtexto: str = "", trabajando: bool | None = None):
        self.texto, self.subtexto = texto, subtexto
        self.setAccessibleName(texto.capitalize())
        self.setAccessibleDescription(subtexto)
        if trabajando is not None:
            self.trabajando = trabajando
            self.setCursor(Qt.WaitCursor if trabajando else Qt.PointingHandCursor)
            if self.reloj.isActive() and self.reloj.interval() != self._intervalo():
                self.reloj.start(self._intervalo())
        self.update()

    def showEvent(self, e):
        super().showEvent(e)
        ventana = self.window()
        if ventana is not self._ventana:        # para enterarse de cuando se minimiza
            if self._ventana is not None:
                self._ventana.removeEventFilter(self)
            self._ventana = ventana
            ventana.installEventFilter(self)
        self._animar()

    def hideEvent(self, e):
        super().hideEvent(e)
        self.reloj.stop()

    def eventFilter(self, obj, e):
        if obj is self._ventana and e.type() == QEvent.WindowStateChange:
            self._animar()
        return super().eventFilter(obj, e)

    def enterEvent(self, _):
        self.encima = True
        self.update()

    def leaveEvent(self, _):
        self.encima = False
        self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and not self.trabajando and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space) and not e.isAutoRepeat():
            if not self.trabajando:
                self.clicked.emit()
            return
        super().keyPressEvent(e)

    def focusInEvent(self, e):
        super().focusInEvent(e)
        self.update()

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QPointF(self.width() / 2, self.height() / 2)
        r = self.width() / 2 - 6
        # halo que respira
        halo = QRadialGradient(c, r)
        fuerza = 0.18 + 0.08 * math.sin(self.pulso) + (0.08 if self.encima else 0)
        halo.setColorAt(0.70, tema.con_alfa(tema.ACENTO, fuerza))
        halo.setColorAt(1.0, tema.con_alfa(tema.ACENTO, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(halo)
        p.drawEllipse(c, r, r)
        if self.hasFocus():                  # foco del teclado: aro claro por fuera
            p.setPen(QPen(QColor(tema.ACENTO_CLARO), 2, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(c, r + 2, r + 2)
            p.setPen(Qt.NoPen)
        # anillo giratorio
        anillo = QConicalGradient(c, -self.angulo)
        anillo.setColorAt(0.0, QColor(tema.ACENTO))
        anillo.setColorAt(0.33, QColor(tema.AZUL))
        anillo.setColorAt(0.66, QColor(tema.VIOLETA))
        anillo.setColorAt(1.0, QColor(tema.ACENTO))
        p.setPen(QPen(QBrush(anillo), 5, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        ri = r - 18
        p.drawEllipse(c, ri, ri)
        # marcas finas alrededor
        if self._marcas is None or self._marcas[0] != r:
            lineas = []
            for i in range(60):
                a = math.radians(i * 6)
                largo = 6 if i % 5 == 0 else 3
                lineas.append(QLineF(math.cos(a) * (r - 4), math.sin(a) * (r - 4),
                                     math.cos(a) * (r - 4 - largo), math.sin(a) * (r - 4 - largo)))
            self._marcas = (r, lineas)
        p.setPen(QPen(tema.con_alfa("#FFFFFF", 0.18), 1.2))
        p.save()
        p.translate(c)
        p.rotate(self.angulo * 0.25)
        p.drawLines(self._marcas[1])
        p.restore()
        # disco de vidrio
        disco = QRadialGradient(QPointF(c.x(), c.y() - ri * 0.4), ri * 1.3)
        disco.setColorAt(0, QColor(40, 70, 120, 235 if self.encima else 215))
        disco.setColorAt(1, QColor(10, 18, 38, 235))
        p.setPen(QPen(tema.con_alfa("#FFFFFF", 0.10), 1))
        p.setBrush(disco)
        p.drawEllipse(c, ri - 10, ri - 10)
        # texto
        f = QFont(tema.familia_titulos())
        f.setWeight(QFont.Bold)
        f.setLetterSpacing(QFont.PercentageSpacing, 108)
        clave = (self.texto, self.width())
        if self._letra is None or self._letra[0] != clave:
            tam_letra = int(self.width() * 0.105)
            while tam_letra > 10:              # «ANALIZANDO» y «ARREGLANDO» no deben salirse del disco
                f.setPixelSize(tam_letra)
                if QFontMetrics(f).horizontalAdvance(self.texto) <= (ri - 18) * 2:
                    break
                tam_letra -= 1
            self._letra = (clave, tam_letra)
        f.setPixelSize(self._letra[1])
        p.setFont(f)
        p.setPen(QColor(tema.TEXTO))
        caja = QRectF(0, c.y() - self.width() * 0.10, self.width(), self.width() * 0.14)
        p.drawText(caja, Qt.AlignCenter, self.texto)
        f2 = QFont(tema.familia())
        f2.setPixelSize(12)
        p.setFont(f2)
        p.setPen(QColor(tema.TENUE))
        p.drawText(QRectF(20, c.y() + self.width() * 0.05, self.width() - 40, 34),
                   Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, self.subtexto)


# ---------------------------------------------------------------- medidor circular
class Medidor(QWidget):
    """Anillo con porcentaje en medio (RAM, puntuacion…)."""

    def __init__(self, tam: int = 150, grosor: int = 11, padre=None,
                 colores: tuple[str, str] | None = None, alto_es_bueno: bool = False):
        super().__init__(padre)
        self.setFixedSize(tam, tam)
        self.grosor = grosor
        # colores del anillo cuando el valor es normal (los de la seccion); ambar y rojo avisan
        self.colores = colores or (tema.ACENTO, tema.VIOLETA)
        # RAM: alto = malo (ambar/rojo arriba). Salud o % protegido: alto = bueno (rojo abajo).
        self.alto_es_bueno = alto_es_bueno
        self.valor = 0.0
        self.mostrado = 0.0
        self.texto = ""
        self.subtexto = ""
        self.reloj = QTimer(self)
        self.reloj.timeout.connect(self._animar)

    def poner(self, valor: float, texto: str = "", subtexto: str = ""):
        self.valor = max(0.0, min(100.0, valor))
        self.texto, self.subtexto = texto, subtexto
        self.reloj.start(16)

    def _animar(self):
        dif = self.valor - self.mostrado
        if abs(dif) < 0.3:
            self.mostrado = self.valor
            self.reloj.stop()
        else:
            self.mostrado += dif * 0.12
        self.update()

    def color(self) -> str:
        if self.alto_es_bueno:
            return tema.ROJO if self.valor < 40 else tema.AMBAR if self.valor < 70 else self.colores[0]
        return tema.ROJO if self.valor >= 85 else tema.AMBAR if self.valor >= 70 else self.colores[0]

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        m = self.grosor / 2 + 4
        caja = QRectF(m, m, self.width() - 2 * m, self.height() - 2 * m)
        p.setPen(QPen(tema.con_alfa("#FFFFFF", 0.07), self.grosor, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(caja, 0, 360 * 16)
        g = QConicalGradient(caja.center(), 90)
        g.setColorAt(0, QColor(self.color()))
        normal = self.color() == self.colores[0]
        g.setColorAt(0.5, QColor(self.colores[1] if normal else self.color()))
        g.setColorAt(1, QColor(self.colores[1] if normal else self.color()))
        p.setPen(QPen(QBrush(g), self.grosor, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(caja, 90 * 16, int(-self.mostrado / 100 * 360 * 16))
        f = QFont(tema.familia_titulos())
        f.setPixelSize(int(self.width() * 0.2))
        f.setWeight(QFont.Bold)
        p.setFont(f)
        p.setPen(QColor(tema.TEXTO))
        p.drawText(QRectF(0, self.height() * 0.30, self.width(), self.height() * 0.3), Qt.AlignCenter,
                   self.texto or f"{self.mostrado:.0f}%")
        f2 = QFont(tema.familia())
        f2.setPixelSize(11)
        p.setFont(f2)
        p.setPen(QColor(tema.TENUE))
        p.drawText(QRectF(10, self.height() * 0.58, self.width() - 20, 20), Qt.AlignCenter, self.subtexto)


# ---------------------------------------------------------------- logo
def pintar_logo(tam: int = 34) -> QPixmap:
    """El logo (recursos/nightkeeper.svg; el dibujo simplificado si es muy chico)."""
    import sys
    from pathlib import Path
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2])) / "recursos"
    svg = base / ("nightkeeper_chico.svg" if tam <= 24 and (base / "nightkeeper_chico.svg").exists()
                  else "nightkeeper.svg")
    if svg.exists():
        r = QSvgRenderer(str(svg))
        if r.isValid():
            pm = QPixmap(tam * 2, tam * 2)
            pm.fill(Qt.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.Antialiasing)
            r.render(p, QRectF(0, 0, tam * 2, tam * 2))
            p.end()
            pm.setDevicePixelRatio(2)
            return pm
    return _logo_viejo(tam)


def _logo_viejo(tam: int) -> QPixmap:
    pm = QPixmap(tam * 2, tam * 2)
    pm.fill(Qt.transparent)
    pm.setDevicePixelRatio(2)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    g = QLinearGradient(0, 0, tam, tam)
    g.setColorAt(0, QColor(tema.ACENTO))
    g.setColorAt(1, QColor(tema.VIOLETA))
    camino = QPainterPath()
    camino.addRoundedRect(QRectF(1, 1, tam - 2, tam - 2), tam * 0.3, tam * 0.3)
    p.fillPath(camino, g)
    p.setPen(QPen(QColor("#FFFFFF"), 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    s = tam / 24
    rayo = QPainterPath()
    rayo.moveTo(13.5 * s, 4.5 * s)
    rayo.lineTo(7.5 * s, 13 * s)
    rayo.lineTo(12 * s, 13 * s)
    rayo.lineTo(10.5 * s, 19.5 * s)
    rayo.lineTo(16.5 * s, 11 * s)
    rayo.lineTo(12 * s, 11 * s)
    rayo.closeSubpath()
    p.fillPath(rayo, QColor("#FFFFFF"))
    p.end()
    return pm
