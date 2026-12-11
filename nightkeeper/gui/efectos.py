"""Pintura propia del tema «Bento amable»: fondo liso, iconos de trazo, mosaicos pastel, sombras
suaves pintadas, el boton redondo de Analizar (con su avance real) y el medidor de anillo fino.

Todo lo pintado aqui lee los colores de `tema` al pintar. Los iconos y mosaicos ya hechos (QIcon y
QPixmap) se anotan en `_HECHOS` con su receta, para rehacerlos con los colores nuevos al cambiar de
modo (ver gui/modo.py)."""
from __future__ import annotations

import ctypes
from ctypes import wintypes

from collections import OrderedDict

from PySide6.QtCore import QByteArray, QEvent, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetrics, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QGraphicsDropShadowEffect, QWidget

from . import tema


# ---------------------------------------------------------------- recetas de iconos ya hechos
# cacheKey del QIcon/QPixmap -> (funcion, argumentos). Acotado: las tablas hacen muchos.
_HECHOS: "OrderedDict[tuple, tuple]" = OrderedDict()
_MAX_HECHOS = 6000


def _clave(obj) -> str | None:
    """Clave de un QIcon (su cacheKey) o de un QPixmap (su contenido)."""
    if isinstance(obj, QPixmap):
        if obj.isNull():
            return None
        import hashlib
        img = obj.toImage()
        return f"p{img.width()}x{img.height()}:" + hashlib.blake2b(bytes(img.constBits()), digest_size=16).hexdigest()
    return f"i{obj.cacheKey()}"


def poner_imagen(etiqueta, pm: QPixmap) -> None:
    """etiqueta.setPixmap(pm) recordando la receta en la etiqueta: QLabel guarda una copia
    reescalada a la pantalla, que ya no se reconoce por su contenido."""
    etiqueta.setPixmap(pm)
    etiqueta.setProperty("nkReceta", _clave(pm) or "")


def rehacer_etiqueta(etiqueta, mapa: dict[str, str]) -> bool:
    """Rehace el pixmap de una etiqueta puesta con poner_imagen (o reconocible por su contenido)."""
    clave = etiqueta.property("nkReceta")
    receta = _HECHOS.get(clave) if clave else None
    if receta is None:
        pm = etiqueta.pixmap()
        nuevo = rehacer(pm, mapa) if pm is not None and not pm.isNull() else None
        if nuevo is None:
            return False
        etiqueta.setPixmap(nuevo)
        return True
    poner_imagen(etiqueta, _hacer(receta, mapa))
    return True


def _hacer(receta: tuple, mapa: dict[str, str]):
    funcion, args = receta
    nuevos = tuple(mapa.get(a.upper(), a) if isinstance(a, str) and a.startswith("#") else a for a in args)
    return funcion(*nuevos)


def recordar(obj, funcion, *args):
    """Anota como se hizo `obj` (QIcon o QPixmap) para rehacerlo al cambiar de modo. Devuelve `obj`."""
    try:
        _HECHOS[_clave(obj)] = (funcion, args)
        if len(_HECHOS) > _MAX_HECHOS:
            _HECHOS.popitem(last=False)
    except Exception:     # noqa: BLE001
        pass
    return obj


def rehacer(obj, mapa: dict[str, str]):
    """El mismo icono o mosaico con los colores del modo nuevo (los argumentos que eran colores del
    modo anterior se traducen con `mapa`), o None si `obj` no lo hizo este modulo."""
    try:
        receta = _HECHOS.get(_clave(obj))
    except Exception:     # noqa: BLE001
        return None
    if receta is None:
        return None
    return _hacer(receta, mapa)


# ---------------------------------------------------------------- marco de Windows
def ventana_clara(hwnd: int, oscura: bool | None = None) -> bool:
    """Marco del modo del tema (claro u oscuro) y esquinas redondeadas de Windows 11 (sin acrilico:
    el fondo se pinta liso). Devuelve False siempre: la ventana se pinta entera."""
    if oscura is None:
        oscura = tema.oscuro()
    try:
        dwm = ctypes.windll.dwmapi
        h = wintypes.HWND(hwnd)
        modo = ctypes.c_int(1 if oscura else 0)
        dwm.DwmSetWindowAttribute(h, 20, ctypes.byref(modo), 4)         # 20 = modo oscuro del marco
        esquinas = ctypes.c_int(2)
        dwm.DwmSetWindowAttribute(h, 33, ctypes.byref(esquinas), 4)     # esquinas redondeadas
    except Exception:     # noqa: BLE001
        pass
    return False


# ---------------------------------------------------------------- fondo
class Fondo(QWidget):
    """Fondo liso (tema.FONDO) de la ventana. Sin brillos, degradados ni animaciones."""

    def __init__(self, padre=None):
        super().__init__(padre)
        self.clara = False           # True si Windows acepto el marco claro (ventana_clara)
        self.setAttribute(Qt.WA_StyledBackground, False)

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(tema.FONDO))


# ---------------------------------------------------------------- sombras
# Dos capas, como «0 1px 2px rgba(31,35,40,.06), 0 8px 24px rgba(31,35,40,.06)», pero que caben en
# tema.SOMBRA_MARGEN (8 px a los lados, 4 arriba y 12 abajo): las tarjetas pintan su propia sombra
# en ese margen, sin QGraphicsDropShadowEffect (que vuelve lento repintar muchas tarjetas).
_CAPAS_SOMBRA = 7


def pintar_sombra(p: QPainter, r: QRectF, radio: float, fuerza: float = 1.0) -> None:
    """Sombra suave debajo del rectangulo redondeado `r` (pintar antes que la tarjeta). En modo
    oscuro (tema.SOMBRA_FUERZA 0) no pinta nada."""
    fuerza *= tema.SOMBRA_FUERZA
    if fuerza <= 0:
        return
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    base = QColor(tema.SOMBRA)
    # capa difusa: anillos que crecen hacia afuera y se van apagando (caida lineal ~ gaussiana suave)
    for i in range(_CAPAS_SOMBRA, 0, -1):
        e = i * 1.15
        base.setAlphaF(0.011 * fuerza)
        p.setBrush(base)
        p.drawRoundedRect(r.adjusted(-e, -e + 4, e, e + 4), radio + e, radio + e)
    # capa de contacto, nitida
    base.setAlphaF(0.06 * fuerza)
    p.setBrush(base)
    p.drawRoundedRect(r.adjusted(-0.5, 0.5, 0.5, 1.5), radio + 0.5, radio + 0.5)
    p.restore()


def sombra(widget: QWidget, radio: int = 24, alfa: float = 0.10, dy: int = 6) -> None:
    """Sombra con QGraphicsDropShadowEffect para UN widget suelto (un dialogo, un menu flotante).
    Para tarjetas usa comunes.Tarjeta, que la pinta mas barato."""
    s = QGraphicsDropShadowEffect(widget)
    s.setBlurRadius(radio)
    s.setOffset(0, dy)
    s.setColor(tema.con_alfa(tema.SOMBRA, alfa))
    widget.setGraphicsEffect(s)


# ---------------------------------------------------------------- iconos
_TRAZOS = {
    "panel": '<path d="M4 13a8 8 0 1 1 16 0"/><path d="M12 13l4-4"/><circle cx="12" cy="13" r="1.4"/>'
             '<path d="M5 19h14"/>',
    "limpieza": '<path d="M14 3l-3.5 8"/><path d="M6.5 11h9l1.5 10H5z"/><path d="M9 15v3M12.5 15v3"/>'
                '<path d="M19 4l.7 1.3L21 6l-1.3.7L19 8l-.7-1.3L17 6l1.3-.7z"/>',
    "rendimiento": '<path d="M13 2L5 13h6l-1 9 8-11h-6z"/>',
    # Programas (antes Desinstalador): ventana de programa con un menos (quitar), no una cuadricula con X
    "desinstalador": '<rect x="3.5" y="4.5" width="17" height="15" rx="2.5"/><path d="M3.5 9h17"/>'
                     '<path d="M6.5 6.8h.01M9 6.8h.01"/><path d="M9 14.5h6"/>',
    "drivers": '<rect x="6" y="6" width="12" height="12" rx="2"/><rect x="9.5" y="9.5" width="5" '
               'height="5" rx="1"/><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/>',
    # Al iniciar Windows: cronometro con «play» (arrancar), no el boton de encendido (se leia «apagar»)
    "inicio": '<circle cx="12" cy="13.5" r="7.5"/><path d="M10 2.5h4M12 2.5V6"/>'
              '<path d="M10.6 10.6v5.8l4.6-2.9z"/>',
    "herramientas": '<path d="M14.7 6.3a4 4 0 0 0-5.4 5.2L3.5 17.3a1.8 1.8 0 0 0 2.6 2.6l5.8-5.8a4 4 0 0 0 '
                    '5.2-5.4l-2.6 2.6-2.3-.5-.5-2.3z"/>',
    # flechas en circulo = «volver a leer» (botones de recargar). La SECCION Actualizar se pinta con
    # «descargar» (ver ICONO_DE_SECCION): las flechas circulares se leian como «recargar»
    "actualizar": '<path d="M20 11a8 8 0 0 0-14.5-4.5L4 8"/><path d="M4 4v4h4"/>'
                  '<path d="M4 13a8 8 0 0 0 14.5 4.5L20 16"/><path d="M20 20v-4h-4"/>',
    "recargar": '<path d="M20 11a8 8 0 0 0-14.5-4.5L4 8"/><path d="M4 4v4h4"/>'
                '<path d="M4 13a8 8 0 0 0 14.5 4.5L20 16"/><path d="M20 20v-4h-4"/>',
    "descargar": '<path d="M12 3.5v10"/><path d="M7.5 9.5L12 14l4.5-4.5"/>'
                 '<path d="M4 14.5V18a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3.5"/>',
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
    "chispa": '<path d="M11 3.5l1.9 5.1 5.1 1.9-5.1 1.9L11 17.5l-1.9-5.1L4 10.5l5.1-1.9z"/>'
              '<path d="M18.5 14.5l.8 2.1 2.2.9-2.2.8-.8 2.2-.9-2.2-2.1-.8 2.1-.9z"/>',
    "lupa": '<circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5l5 5"/>',
    "reloj": '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
    "historial": '<path d="M4 12a8 8 0 1 0 2.4-5.7L4 8.5"/><path d="M4 4v4.5h4.5"/><path d="M12 8v4l2.8 1.8"/>',
    "aviso": '<path d="M12 4l9 16H3z"/><path d="M12 10v4.5M12 17.5v.01"/>',
    "carpeta": '<path d="M3.5 7.5A2 2 0 0 1 5.5 5.5h4l2 2.5h7a2 2 0 0 1 2 2v7.5a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2z"/>',
    "bateria": '<rect x="3" y="7.5" width="16" height="9" rx="2"/><path d="M21 10.5v3"/><path d="M6.5 10.5v3M9.5 10.5v3"/>',
    "programas": '<rect x="3.5" y="4.5" width="17" height="15" rx="2.5"/><path d="M3.5 9h17"/>'
                 '<path d="M6.5 6.8h.01M9 6.8h.01"/>',
    "flecha": '<path d="M9 6l6 6-6 6"/>',
    "palomita": '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    # herramientas (pagina Herramientas)
    "disco": '<rect x="3" y="13" width="18" height="7" rx="2"/><path d="M5 13l2.5-8h9L19 13"/>'
             '<path d="M7 16.5h.01M11 16.5h6"/>',
    "pieza": '<path d="M10 4a2 2 0 0 1 4 0v2h4v4h-2a2 2 0 0 0 0 4h2v4h-4v-2a2 2 0 0 0-4 0v2H6v-4h2a2 2 '
             '0 0 0 0-4H6V6h4z"/>',
    "copias": '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V5.5A1.5 1.5 0 0 0 14.5 4h-9'
              'A1.5 1.5 0 0 0 4 5.5v9A1.5 1.5 0 0 0 5.5 16H8"/>',
    "codigo": '<path d="M8 8l-4 4 4 4M16 8l4 4-4 4M13.5 5l-3 14"/>',
    "caja": '<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z"/><path d="M4 7.5l8 4.5 8-4.5M12 12v9"/>',
    "nube": '<path d="M7 18a4 4 0 0 1-.5-8A5.5 5.5 0 0 1 17 8.5a4.5 4.5 0 0 1 .5 9.5z"/>',
    "enlace": '<path d="M9 15l-1.5 1.5a3 3 0 0 1-4.2-4.2L6 9.5"/><path d="M15 9l1.5-1.5a3 3 0 0 1 4.2 '
              '4.2L18 14.5"/><path d="M8 3v2M3 8h2M16 21v-2M21 16h-2"/>',
    "ventana": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 8h18"/><path d="M9 14l2 2 4-4"/>',
    "comprimir": '<path d="M4 14h6v6M20 10h-6V4M14 10l7-7M3 21l7-7"/>',
    "exportar": '<path d="M12 15V3M8 7l4-4 4 4"/><path d="M5 12v7a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-7"/>',
    "marcador": '<path d="M6 4h12v17l-6-4-6 4z"/>',
    "restauracion": '<path d="M3.5 12a8.5 8.5 0 1 0 2.6-6.1L3.5 8.5"/><path d="M3.5 3.5v5h5"/>'
                    '<path d="M12 7.5V12l3 2"/>',
    # selector de tema (barra de titulo)
    "sol": '<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4'
           'M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4"/>',
    "luna": '<path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/>',
    "tema_auto": '<circle cx="12" cy="12" r="8.5"/><path d="M12 3.5v17a8.5 8.5 0 0 0 0-17z" fill="currentColor"/>',
    "optimizar": '<path d="M4 17a8 8 0 1 1 16 0"/><path d="M12 17l4-5"/><path d="M7 17h.01M17 17h.01"/>',
}


# Seccion cuyo dibujo (riel y mosaicos) no es el trazo del mismo nombre. «actualizar» sigue siendo
# las flechas en circulo para los botones de recargar que lo piden por nombre (icono("actualizar")).
ICONO_DE_SECCION = {"actualizar": "descargar"}


def trazo_de_seccion(nombre: str) -> str:
    """Nombre del trazo con que se dibuja `nombre` en el riel y en los mosaicos."""
    return ICONO_DE_SECCION.get(nombre, nombre)


def _svg(nombre: str, color: str, grosor: float = 1.8) -> bytes:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
            f'stroke-width="{grosor}" stroke-linecap="round" stroke-linejoin="round">'
            f'{_TRAZOS[nombre].replace("currentColor", color)}</svg>').encode()


def icono(nombre: str, color: str | None = None, tam: int = 20) -> QIcon:
    """Icono de trazo de `color` (por defecto tema.TEXTO)."""
    color = color or tema.TEXTO
    render = QSvgRenderer(QByteArray(_svg(nombre, color)))
    ico = QIcon()
    for escala in (1, 2):
        pm = QPixmap(tam * escala, tam * escala)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        render.render(p)
        p.end()
        pm.setDevicePixelRatio(escala)
        ico.addPixmap(pm)
    return recordar(ico, icono, nombre, color, tam)


def icono_pixmap(nombre: str, color: str | None = None, tam: int = 20) -> QPixmap:
    """Lo mismo que icono(...).pixmap(tam, tam), para un QLabel (tambien se rehace al cambiar de modo)."""
    color = color or tema.TEXTO
    return recordar(icono(nombre, color, tam).pixmap(tam, tam), icono_pixmap, nombre, color, tam)


def _colores_mosaico(nombre: str, c1: str | None, c2: str | None) -> tuple[str, str]:
    """(tinte, trazo). Sin colores, o con los de compatibilidad de tema.seccion(), toma el pastel de
    la seccion del mismo nombre. Con colores propios: c1 es el trazo y c2 el fondo (si es claro)."""
    if c1 is None or (c1, c2) == tema.seccion("")[:2]:
        return tema.mosaico_de(nombre)
    tinte = c2 or tema.mezcla(c1, tema.SUPERFICIE, 0.86)
    return tinte, c1


def mosaico(nombre: str, c1: str | None = None, c2: str | None = None, tam: int = 40) -> QPixmap:
    """Mosaico pastel: cuadrado redondeado (radio 12 a 40 px) con el icono en el tono oscuro del tinte.
    `mosaico("drivers")` usa el pastel de esa seccion (tema.SECCIONES)."""
    tinte, trazo = _colores_mosaico(nombre, c1, c2)
    escala = 2
    lado_pm = tam * escala
    pm = QPixmap(lado_pm, lado_pm)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(tinte))
    radio = lado_pm * 0.3
    p.drawRoundedRect(QRectF(0, 0, lado_pm, lado_pm), radio, radio)
    lado = lado_pm * 0.5
    QSvgRenderer(QByteArray(_svg(trazo_de_seccion(nombre), trazo, 1.9))).render(
        p, QRectF((lado_pm - lado) / 2, (lado_pm - lado) / 2, lado, lado))
    p.end()
    pm.setDevicePixelRatio(escala)
    return recordar(pm, mosaico, nombre, c1, c2, tam)


def icono_doble(nombre: str, tam: int = 20, color: str | None = None) -> QIcon:
    """Icono gris que se vuelve del acento al estar marcado (riel de navegacion)."""
    ico = QIcon()
    for estado, c in ((QIcon.Off, tema.SECUNDARIO), (QIcon.On, color or tema.ACENTO)):
        base = icono(trazo_de_seccion(nombre), c, tam)
        for pm_tam in (QSize(tam, tam), QSize(tam * 2, tam * 2)):
            ico.addPixmap(base.pixmap(pm_tam), QIcon.Normal, estado)
    return recordar(ico, icono_doble, nombre, tam, color)


# ---------------------------------------------------------------- boton de analisis
class BotonAnalisis(QWidget):
    """Boton redondo del acento de 96 px con un aro claro de 6 px. Mientras trabaja, el aro se llena con
    el avance REAL (`progreso(0..1)`); si no se sabe cuanto falta, el aro queda quieto."""
    clicked = Signal()

    def __init__(self, texto: str = "Analizar", tam: int = 96, padre=None):
        super().__init__(padre)
        self.diametro = tam
        self.setFixedSize(tam + 8, tam + 8)           # 4 px por lado para el aro de foco
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)              # con Tab se llega; Enter o Espacio lo pulsan
        self.texto, self.subtexto = texto, ""
        self.setAccessibleName(texto.capitalize())
        self.trabajando = False
        self.encima = False
        self.valor: float | None = None               # avance pedido (0..1) o None
        self.mostrado = 0.0                           # avance dibujado (se acerca a `valor` en ~200 ms)
        self.reloj = QTimer(self)
        self.reloj.setInterval(16)
        self.reloj.timeout.connect(self._paso)

    def poner_tam(self, tam: int) -> None:
        """Cambia el diametro (p. ej. 80 px en ventanas bajas y 96 en grandes)."""
        if tam != self.diametro:
            self.diametro = tam
            self.setFixedSize(tam + 8, tam + 8)
            self.update()

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.EnabledChange:
            if not self.isEnabled():
                self.setCursor(Qt.ArrowCursor)
            else:
                self.setCursor(Qt.WaitCursor if self.trabajando else Qt.PointingHandCursor)
            self.update()

    def poner(self, texto: str, subtexto: str = "", trabajando: bool | None = None):
        self.texto, self.subtexto = texto, subtexto
        self.setAccessibleName(texto.capitalize())
        self.setAccessibleDescription(subtexto)
        if trabajando is not None and trabajando != self.trabajando:
            self.trabajando = trabajando
            self.setCursor(Qt.WaitCursor if trabajando else Qt.PointingHandCursor)
            self.valor, self.mostrado = None, 0.0
            self.reloj.stop()
        self.update()

    def progreso(self, valor: float | None) -> None:
        """Avance real de 0 a 1 (None: no se sabe). Solo se ve mientras trabaja."""
        self.valor = None if valor is None else max(0.0, min(1.0, float(valor)))
        if self.valor is not None and self.isVisible():
            self.reloj.start()
        else:
            self.mostrado = self.valor or 0.0
        self.update()

    def _paso(self):
        if self.valor is None:
            self.reloj.stop()
            return
        dif = self.valor - self.mostrado
        if abs(dif) < 0.004:
            self.mostrado = self.valor
            self.reloj.stop()
        else:
            self.mostrado += dif * 0.22          # unos 200 ms para llegar
        self.update()

    def hideEvent(self, e):
        super().hideEvent(e)
        self.reloj.stop()
        if self.valor is not None:
            self.mostrado = self.valor

    def enterEvent(self, _):
        self.encima = True
        self.update()

    def leaveEvent(self, _):
        self.encima = False
        self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and not self.trabajando and self.isEnabled() and self.rect().contains(e.position().toPoint()):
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

    def _letra(self, texto: str, px: int, ancho: float):
        f = tema.fuente(px, 600)
        while px > 10 and QFontMetrics(f).horizontalAdvance(texto) > ancho:
            px -= 1
            f = tema.fuente(px, 600)
        return f

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QPointF(self.width() / 2, self.height() / 2)
        r = self.diametro / 2
        aro = 6
        if self.hasFocus():                    # foco del teclado: aro del acento por fuera
            p.setPen(QPen(QColor(tema.ACENTO), 2))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(c, r + 2.5, r + 2.5)
        activo = self.isEnabled() or self.trabajando     # trabajando se ve vivo aunque este bloqueado
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(tema.ACENTO_TINTE if activo else tema.HUNDIDO))
        p.drawEllipse(c, r, r)
        if not activo:                         # apagado: disco gris claro, letra gris
            p.setBrush(QColor(tema.BORDE))
            p.drawEllipse(c, r - aro, r - aro)
            p.setPen(QColor(tema.SECUNDARIO))
            p.setFont(self._letra(self.texto, 15, (r - aro) * 2 - 14))
            p.drawText(QRectF(0, 0, self.width(), self.height()), Qt.AlignCenter, self.texto)
            return
        p.setBrush(QColor(tema.ACENTO_HOVER if self.encima and not self.trabajando else tema.ACENTO))
        p.drawEllipse(c, r - aro, r - aro)
        # avance real sobre el aro claro
        if self.trabajando and self.valor is not None:
            p.setPen(QPen(QColor(tema.ACENTO), aro - 1, Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            rr = r - aro / 2
            caja = QRectF(c.x() - rr, c.y() - rr, rr * 2, rr * 2)
            p.drawArc(caja, 90 * 16, int(-max(0.01, self.mostrado) * 360 * 16))
        # texto
        p.setPen(QColor(tema.SOBRE_ACENTO))
        interior = (r - aro) * 2 - 14
        if self.trabajando and self.valor is not None:
            f = tema.fuente(22, 600, -0.5)
            p.setFont(f)
            p.drawText(QRectF(0, c.y() - 20, self.width(), 26), Qt.AlignCenter, f"{round(self.mostrado * 100)} %")
            p.setFont(self._letra(self.texto, 11, interior))
            p.drawText(QRectF(0, c.y() + 6, self.width(), 16), Qt.AlignCenter, self.texto)
        else:
            p.setFont(self._letra(self.texto, 15, interior))
            p.drawText(QRectF(0, 0, self.width(), self.height()), Qt.AlignCenter, self.texto)


# ---------------------------------------------------------------- medidor circular
class Medidor(QWidget):
    """Anillo fino con la cifra en medio (RAM, salud, % protegido…). El arco es del acento; ambar o rojo
    solo cuando el valor es un aviso. `alto_es_bueno`: salud y % protegido (rojo abajo, no arriba)."""

    def __init__(self, tam: int = 150, grosor: int = 8, padre=None,
                 colores: tuple[str, str] | None = None, alto_es_bueno: bool = False):
        super().__init__(padre)
        self.setFixedSize(tam, tam)
        self.grosor = max(4, min(grosor, 8))          # anillo fino
        self._colores = colores               # None: el acento del modo actual (se lee al pintar)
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
            self.mostrado += dif * 0.2
        self.update()

    @property
    def colores(self) -> tuple[str, str]:
        return self._colores or (tema.ACENTO, tema.ACENTO_HOVER)

    @colores.setter
    def colores(self, valor: tuple[str, str] | None) -> None:
        self._colores = valor

    def color(self) -> str:
        if self.alto_es_bueno:
            return tema.ERROR if self.valor < 40 else tema.AVISO if self.valor < 70 else self.colores[0]
        return tema.ERROR if self.valor >= 85 else tema.AVISO if self.valor >= 70 else self.colores[0]

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        m = self.grosor / 2 + 2
        caja = QRectF(m, m, self.width() - 2 * m, self.height() - 2 * m)
        p.setPen(QPen(QColor(tema.HUNDIDO), self.grosor, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(caja, 0, 360 * 16)
        if self.mostrado > 0.2:
            p.setPen(QPen(QColor(self.color()), self.grosor, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(caja, 90 * 16, int(-self.mostrado / 100 * 360 * 16))
        texto = self.texto or f"{self.mostrado:.0f}%"
        px = int(self.width() * (0.22 if len(texto) <= 4 else 0.17))
        p.setFont(tema.fuente(px, 600, -0.5))
        p.setPen(QColor(tema.TEXTO))
        alto_sub = 16 if self.subtexto else 0
        p.drawText(QRectF(0, (self.height() - px * 1.25 - alto_sub) / 2, self.width(), px * 1.25),
                   Qt.AlignCenter, texto)
        if self.subtexto:
            p.setFont(tema.fuente(12 if self.width() >= 100 else 11))
            p.setPen(QColor(tema.SECUNDARIO))
            p.drawText(QRectF(8, (self.height() + px * 1.25 - alto_sub) / 2, self.width() - 16, alto_sub),
                       Qt.AlignCenter, self.subtexto)


# ---------------------------------------------------------------- logo y mascota
def _recursos():
    import sys
    from pathlib import Path
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2])) / "recursos"


def _svg_a_pixmap(ruta, ancho: int, alto: int | None = None) -> QPixmap | None:
    if not ruta.exists():
        return None
    r = QSvgRenderer(str(ruta))
    if not r.isValid():
        return None
    alto = alto or ancho
    pm = QPixmap(ancho * 2, alto * 2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    r.render(p, QRectF(0, 0, ancho * 2, alto * 2))
    p.end()
    pm.setDevicePixelRatio(2)
    return pm


def pintar_logo(tam: int = 34) -> QPixmap:
    """El logo (recursos/nightkeeper.svg; el dibujo simplificado si es muy chico)."""
    base = _recursos()
    svg = base / ("nightkeeper_chico.svg" if tam <= 24 and (base / "nightkeeper_chico.svg").exists()
                  else "nightkeeper.svg")
    return recordar(_svg_a_pixmap(svg, tam) or _logo_viejo(tam), pintar_logo, tam)


def pintar_mascota(tam: int = 120) -> QPixmap:
    """El buho de cuerpo entero, sin el cuadro del logo (estados vacios). `tam` = alto en px."""
    pm = _svg_a_pixmap(_recursos() / "nightkeeper_mascota.svg", round(tam * 200 / 204), tam)
    return recordar(pm, pintar_mascota, tam) if pm else pintar_logo(tam)


def _logo_viejo(tam: int) -> QPixmap:
    pm = QPixmap(tam * 2, tam * 2)
    pm.fill(Qt.transparent)
    pm.setDevicePixelRatio(2)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    camino = QPainterPath()
    camino.addRoundedRect(QRectF(1, 1, tam - 2, tam - 2), tam * 0.3, tam * 0.3)
    p.fillPath(camino, QColor(tema.ACENTO))
    p.end()
    return pm
