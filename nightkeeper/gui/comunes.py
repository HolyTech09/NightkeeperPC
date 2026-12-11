"""Piezas compartidas por las paginas: trabajos en segundo plano, tablas, avisos y los componentes
del tema «Bento amable» (Tarjeta, Cifra, MosaicoIcono, Cabecera, Veredicto, EstadoVacio, FilaLista,
Lista)."""
from __future__ import annotations

import threading
import traceback
from contextlib import contextmanager
from typing import Any, Callable, Iterator

from PySide6.QtCore import QObject, QRectF, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (QAbstractItemView, QFrame, QHBoxLayout, QHeaderView, QLabel, QMessageBox,
                               QProgressBar, QPushButton, QSizePolicy, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

ORDEN = Qt.UserRole + 1


# ---------------------------------------------------------------- segundo plano
class _Senales(QObject):
    listo = Signal(object)
    fallo = Signal(str)
    avance = Signal(object)


class _Tarea(QRunnable):
    def __init__(self, funcion, senales: _Senales):
        super().__init__()
        self.funcion, self.senales = funcion, senales

    def run(self):
        try:
            resultado = self.funcion(self._avisar)
        except Exception as e:     # noqa: BLE001
            texto = f"{e}\n\n{traceback.format_exc(limit=3)}" if not str(e) else str(e)
            recordar_detalle(texto, traceback.format_exc())
            _anotar("Tarea en segundo plano falló")
            self._emitir(self.senales.fallo, texto)
            return
        self._emitir(self.senales.listo, resultado)

    def _avisar(self, dato) -> None:
        self._emitir(self.senales.avance, dato)

    @staticmethod
    def _emitir(senal, dato) -> None:
        """Si la ventana ya se cerro (y Qt borro las señales), no hay a quien avisar: sin esto
        sale «Signal source has been deleted» al salir con una tarea a medias."""
        try:
            senal.emit(dato)
        except RuntimeError:
            pass


def _anotar(texto: str) -> None:
    """Deja en registro.log el traceback de la excepcion que se esta atendiendo."""
    try:
        from ..core import autoregistro
        autoregistro.anotar_error(texto)
    except Exception:     # noqa: BLE001 - el registro nunca debe tumbar al programa
        pass


_vivas: set[_Senales] = set()

# ---------------------------------------------------------------- detalle de los errores
# El usuario ve un texto corto; el traceback completo se guarda aqui para «Copiar detalles».
_detalles: dict[str, str] = {}
_candado_detalles = threading.Lock()


def recordar_detalle(texto: str, detalle: str) -> None:
    with _candado_detalles:
        _detalles.pop(texto, None)
        _detalles[texto] = detalle
        while len(_detalles) > 20:
            _detalles.pop(next(iter(_detalles)))


def detalle_de(texto: str) -> str:
    """Traceback guardado para ese texto de error, o el mismo texto si no hay."""
    with _candado_detalles:
        return _detalles.get(texto, texto)


# ---------------------------------------------------------------- tareas que no conviene cortar
# Lo que esta a medias (instalar drivers, desinstalar…), para avisar antes de cerrar la app.
_ocupadas: dict[str, int] = {}
_candado_ocupadas = threading.Lock()


def marcar_ocupado(nombre: str) -> None:
    with _candado_ocupadas:
        _ocupadas[nombre] = _ocupadas.get(nombre, 0) + 1


def soltar_ocupado(nombre: str) -> None:
    with _candado_ocupadas:
        n = _ocupadas.get(nombre, 0) - 1
        if n > 0:
            _ocupadas[nombre] = n
        else:
            _ocupadas.pop(nombre, None)


@contextmanager
def ocupado(nombre: str) -> Iterator[None]:
    """`with ocupado("Instalación de drivers"): ...` marca la tarea mientras dura (en cualquier hilo)."""
    marcar_ocupado(nombre)
    try:
        yield
    finally:
        soltar_ocupado(nombre)


def tareas_ocupadas() -> list[str]:
    """Nombres de las tareas en curso que no conviene cortar al salir."""
    with _candado_ocupadas:
        return list(_ocupadas)


def en_fondo(funcion: Callable[[Callable[[Any], None]], Any], al_terminar: Callable[[Any], None],
             al_fallar: Callable[[str], None], al_avanzar: Callable[[Any], None] | None = None,
             ocupado: str = "") -> None:
    """Corre `funcion(avisar)` en otro hilo; las respuestas llegan al hilo de la ventana.
    Con `ocupado="Instalación de drivers"` la app avisa si la cierras antes de que termine."""
    s = _Senales()
    _vivas.add(s)
    if ocupado:
        marcar_ocupado(ocupado)

    def fin(r):
        _vivas.discard(s)
        if ocupado:
            soltar_ocupado(ocupado)
        al_terminar(r)

    def mal(t):
        _vivas.discard(s)
        if ocupado:
            soltar_ocupado(ocupado)
        al_fallar(t)

    s.listo.connect(fin)
    s.fallo.connect(mal)
    if al_avanzar:
        s.avance.connect(al_avanzar)
    QThreadPool.globalInstance().start(_Tarea(funcion, s))


# ---------------------------------------------------------------- celdas
def celda(texto: str, orden: Any = None, tooltip: str = "", check: bool | None = None,
          derecha: bool = False, color: str = "") -> QTableWidgetItem:
    it = _Celda(str(texto))
    it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
    if orden is not None:
        it.setData(ORDEN, orden)
    if tooltip:
        it.setToolTip(tooltip)
    if check is not None:
        it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
        it.setCheckState(Qt.Checked if check else Qt.Unchecked)
    if derecha:
        it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
    if color:
        from PySide6.QtGui import QColor
        it.setForeground(QColor(color))
    return it


class _Celda(QTableWidgetItem):
    def __lt__(self, otra):
        a, b = self.data(ORDEN), otra.data(ORDEN)
        if a is not None and b is not None:
            try:
                return a < b
            except TypeError:
                pass
        return self.text().lower() < otra.text().lower()


ALTO_FILA = 44         # alto minimo de una fila de tabla o lista

_MESES = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")


def tam(n: int | float) -> str:
    """Tamaño como se escribe en español: «8,3 GB» (coma decimal)."""
    from ..core import sistema
    return sistema.tamano_legible(max(0, n or 0)).replace(".", ",")


def coma(texto: str) -> str:
    """Cambia el punto decimal por coma en un texto ya armado («84.3 MB» -> «84,3 MB»)."""
    import re
    return re.sub(r"(\d)\.(\d)", r"\1,\2", texto)


def fecha_corta(iso: str) -> str:
    """«2026-12-08 21:48» o «2026-12-08T21:48:10» -> «8 dic, 21:48» (si no se entiende, tal cual)."""
    try:
        fecha, _, hora = iso.replace("T", " ").partition(" ")
        a, m, d = (int(x) for x in fecha.split("-"))
        from datetime import date
        txt = f"{d} {_MESES[m - 1]}" + ("" if a == date.today().year else f" {a}")
        return f"{txt}, {hora[:5]}" if hora else txt
    except (ValueError, IndexError):
        return iso


def sin_marco(t: QWidget) -> QWidget:
    """Tabla o arbol metido en una Tarjeta: sin filo ni esquinas propias (la tarjeta ya las tiene)."""
    t.setProperty("enTarjeta", True)
    t.style().unpolish(t)
    t.style().polish(t)
    return t


def tabla(columnas: list[str], estirar: int = 0) -> QTableWidget:
    """Tabla blanca con filas de 44 px y separadores finos. Para tamaños usa
    celda(texto, orden=bytes, derecha=True) y ordena por esa columna de mayor a menor."""
    t = QTableWidget(0, len(columnas))
    t.setHorizontalHeaderLabels(columnas)
    t.verticalHeader().setVisible(False)
    t.verticalHeader().setDefaultSectionSize(ALTO_FILA)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setSelectionMode(QAbstractItemView.SingleSelection)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setAlternatingRowColors(False)        # filas blancas con separador fino (tema._qss)
    t.setShowGrid(False)
    t.setWordWrap(False)
    cab = t.horizontalHeader()
    cab.setHighlightSections(False)
    cab.setSortIndicator(-1, Qt.AscendingOrder)     # sin orden hasta que el usuario lo pida
    cab.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    for i in range(len(columnas)):
        cab.setSectionResizeMode(i, QHeaderView.Stretch if i == estirar
                                 else QHeaderView.ResizeToContents)
    return t


def teclado(b: QPushButton) -> QPushButton:
    """Se alcanza con Tab (no con el clic: asi el borde de foco solo sale al usar el teclado) y
    se activa con Enter o Espacio."""
    b.setFocusPolicy(Qt.TabFocus)
    b.setAutoDefault(True)
    return b


def boton(texto: str, principal: bool = False, peligro: bool = False, fantasma: bool = False,
          icono: str = "") -> QPushButton:
    """Boton del tema. Sin nada: secundario (blanco con filo). principal: acento relleno (uno por
    zona). peligro: filo neutro y letra roja (nunca relleno rojo). fantasma: solo texto del acento, para
    acciones de poca importancia y enlaces. `icono`: nombre de efectos._TRAZOS (16 px)."""
    b = teclado(QPushButton(texto))
    b.setCursor(Qt.PointingHandCursor)
    if principal:
        b.setProperty("principal", True)
    if peligro:
        b.setProperty("peligro", True)
    if fantasma:
        b.setProperty("fantasma", True)
    if icono:
        from . import efectos, tema
        color = (tema.SOBRE_ACENTO if principal else tema.ERROR_TEXTO if peligro
                 else tema.ACENTO if fantasma else tema.TEXTO)
        b.setIcon(efectos.icono(icono, color, 16))
    return b


def chip(texto: str) -> QPushButton:
    b = teclado(QPushButton(texto))
    b.setProperty("chip", True)
    b.setCheckable(True)
    b.setCursor(Qt.PointingHandCursor)
    return b


# ---------------------------------------------------------------- avisos
def preguntar(padre: QWidget | None, titulo: str, texto: str, si: str = "Sí", no: str = "Cancelar",
              peligro: bool = False) -> bool:
    """Pregunta antes de actuar. Enter y Escape eligen «no»: para confirmar hay que pulsar «sí».
    `peligro`: icono de advertencia y el boton de confirmar en rojo (borrar, forzar…)."""
    m = QMessageBox(QMessageBox.Warning if peligro else QMessageBox.Question, titulo, texto,
                    parent=padre)
    bs = m.addButton(si, QMessageBox.AcceptRole)
    bn = m.addButton(no, QMessageBox.RejectRole)
    if peligro:
        bs.setProperty("peligro", True)
    m.setDefaultButton(bn)
    m.setEscapeButton(bn)
    m.exec()
    return m.clickedButton() is bs


def informar(padre: QWidget | None, titulo: str, texto: str, error: bool = False,
             detalle: str = "") -> None:
    """Aviso con «Aceptar». Los de error traen «Copiar detalles» (el traceback si lo hay, si no el
    texto) para pegarlo en un reporte, y «Abrir carpeta de errores» (donde esta registro.log)."""
    m = QMessageBox(QMessageBox.Critical if error else QMessageBox.Information, titulo, texto,
                    parent=padre)
    aceptar = m.addButton("Aceptar", QMessageBox.AcceptRole)
    m.setDefaultButton(aceptar)
    m.setEscapeButton(aceptar)
    copiar = m.addButton("Copiar detalles", QMessageBox.ActionRole) if error else None
    carpeta = m.addButton("Abrir carpeta de errores", QMessageBox.ActionRole) if error else None
    while True:
        m.exec()
        pulsado = m.clickedButton()
        if copiar is None or pulsado not in (copiar, carpeta):
            return
        # QMessageBox se cierra con cualquier boton: se vuelve a abrir
        if pulsado is copiar:
            from PySide6.QtWidgets import QApplication
            QApplication.clipboard().setText(detalle or detalle_de(texto))
            copiar.setText("Copiado")
        else:
            try:
                from ..core import autoregistro, sistema
                sistema.abrir_en_explorador(autoregistro.ruta_log().parent)
            except Exception:     # noqa: BLE001
                pass


# ================================================================ componentes del tema «Bento amable»
def nombre_de_pila() -> str:
    """Primer nombre del usuario de Windows (su nombre para mostrar), o "" si la cuenta no tiene."""
    try:
        import ctypes
        from ctypes import wintypes
        n = wintypes.DWORD(0)
        f = ctypes.windll.secur32.GetUserNameExW
        f(3, None, ctypes.byref(n))                    # 3 = NameDisplay («Irving Pérez»)
        if not n.value:
            return ""
        b = ctypes.create_unicode_buffer(n.value + 1)
        if not f(3, b, ctypes.byref(n)):
            return ""
        nombre = b.value.strip().split()
        return nombre[0] if nombre and nombre[0].isalpha() else ""
    except Exception:     # noqa: BLE001
        return ""


def saludo(nombre: str = "") -> str:
    """«Buenos días», «Buenas tardes» o «Buenas noches», con el nombre si hay."""
    from datetime import datetime
    h = datetime.now().hour
    s = "Buenos días" if 5 <= h < 12 else "Buenas tardes" if 12 <= h < 20 else "Buenas noches"
    return f"{s}, {nombre}" if nombre else s


class Tarjeta(QFrame):
    """Tarjeta blanca de radio 20 con sombra suave pintada (sin QGraphicsDropShadowEffect).

    Deja tema.SOMBRA_MARGEN (8 px a los lados, 4 arriba, 12 abajo) alrededor para su sombra: en una
    rejilla de tarjetas usa spacing 0 y el hueco visible queda de 16 px. El contenido va en
    `self.capa` (QVBoxLayout) con `relleno` px de margen interior.
    `clicable=True`: se resalta con el raton, toma el foco con Tab y emite `pulsada` (clic, Enter o
    Espacio). `tinte`: fondo de otro color (p. ej. tema.ACENTO_TINTE para un aviso suave)."""
    pulsada = Signal()

    def __init__(self, relleno: int = 20, clicable: bool = False, tinte: str = "", radio: int = 0,
                 padre: QWidget | None = None):
        super().__init__(padre)
        from . import tema
        self.setObjectName("tarjetaPintada")
        self.radio = radio or tema.RADIO_TARJETA
        self.tinte = tinte or ""                 # "" = tema.SUPERFICIE del modo actual
        self.clicable = clicable
        self._encima = False
        izq, arr, der, ab = tema.SOMBRA_MARGEN
        self.capa = QVBoxLayout(self)
        self.capa.setContentsMargins(izq + relleno, arr + relleno, der + relleno, ab + relleno)
        self.capa.setSpacing(8)
        if clicable:
            self.setCursor(Qt.PointingHandCursor)
            self.setFocusPolicy(Qt.TabFocus)
            self.setAttribute(Qt.WA_Hover)

    def relleno(self, n: int) -> None:
        from . import tema
        izq, arr, der, ab = tema.SOMBRA_MARGEN
        self.capa.setContentsMargins(izq + n, arr + n, der + n, ab + n)

    def cuerpo(self) -> QRectF:
        """Rectangulo blanco visible (sin el margen de la sombra)."""
        from . import tema
        izq, arr, der, ab = tema.SOMBRA_MARGEN
        return QRectF(self.rect()).adjusted(izq, arr, -der, -ab)

    def poner_tinte(self, color: str) -> None:
        from . import tema
        self.tinte = "" if not color or color == tema.SUPERFICIE else color
        self.update()

    def paintEvent(self, _):
        from . import efectos, tema
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.cuerpo()
        lisa = not self.tinte or self.tinte == tema.SUPERFICIE
        if lisa:
            efectos.pintar_sombra(p, r, self.radio, 1.35 if self._encima else 1.0)
        p.setBrush(QColor(tema.SUPERFICIE if lisa else self.tinte))
        if lisa and tema.TARJETA_BORDE:            # modo oscuro: filo de 1 px en lugar de sombra
            from PySide6.QtGui import QPen
            filo = tema.BORDE if self._encima else tema.TARJETA_BORDE
            p.setPen(QPen(QColor(filo), 1))
            p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), self.radio, self.radio)
        else:
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(r, self.radio, self.radio)
        if self.hasFocus():
            from PySide6.QtGui import QPen
            p.setPen(QPen(QColor(tema.ACENTO), 2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(r.adjusted(1, 1, -1, -1), self.radio - 1, self.radio - 1)

    def event(self, e):
        from PySide6.QtCore import QEvent
        if self.clicable and e.type() in (QEvent.HoverEnter, QEvent.HoverLeave):
            self._encima = e.type() == QEvent.HoverEnter
            self.update()
        return super().event(e)

    def mouseReleaseEvent(self, e):
        if self.clicable and e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.pulsada.emit()
        super().mouseReleaseEvent(e)

    def keyPressEvent(self, e):
        if self.clicable and e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space) and not e.isAutoRepeat():
            self.pulsada.emit()
            return
        super().keyPressEvent(e)

    def focusInEvent(self, e):
        super().focusInEvent(e)
        self.update()

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        self.update()


class Cifra(QWidget):
    """La cifra protagonista: numero grande semibold («8,3 GB») y debajo una linea que la explica.
    tam: tema.T_CIFRA_XL (64), T_CIFRA_L (40, por defecto), T_CIFRA_M (26) o T_CIFRA_S (22).
    `poner(valor, texto, color)`: None deja lo que habia; color "" vuelve a la tinta."""

    def __init__(self, valor: str = "", texto: str = "", tam: int = 40, padre: QWidget | None = None):
        super().__init__(padre)
        from . import tema
        c = QVBoxLayout(self)
        c.setContentsMargins(0, 0, 0, 0)
        c.setSpacing(2 if tam < 40 else 6)
        self.valor = QLabel(valor)
        self.valor.setObjectName("cifraValor")
        self.valor.setFont(tema.fuente(tam, 600, -1.5 if tam >= 40 else -0.5))
        self.texto = QLabel(texto)
        self.texto.setObjectName("caption" if tam < 40 else "subtitulo")
        self.texto.setWordWrap(True)
        self.texto.setVisible(bool(texto))
        c.addWidget(self.valor)
        c.addWidget(self.texto)

    def poner(self, valor: str | None = None, texto: str | None = None, color: str | None = None) -> None:
        if valor is not None:
            self.valor.setText(valor)
        if texto is not None:
            self.texto.setText(texto)
            self.texto.setVisible(bool(texto))
        if color is not None:
            self.valor.setStyleSheet(f"color: {color};" if color else "")


class MosaicoIcono(QLabel):
    """Mosaico pastel de 40 px (radio 12) con el icono de una seccion. `seccion` elige el tinte
    (tema.SECCIONES); sin ella se usa la del mismo nombre que el icono."""

    def __init__(self, icono: str, seccion: str = "", tam: int = 40, padre: QWidget | None = None):
        super().__init__(padre)
        self.tam = tam
        self.setFixedSize(tam, tam)
        self.poner(icono, seccion)

    def poner(self, icono: str, seccion: str = "") -> None:
        from . import efectos, tema
        tinte, trazo = tema.mosaico_de(seccion or icono)
        efectos.poner_imagen(self, efectos.mosaico(icono, trazo, tinte, self.tam))


class Cabecera(QFrame):
    """Cabecera de una pagina: mosaico pastel de la seccion, titulo de 30 px, una linea amable que
    explica y, a la derecha, sus datos clave («1,7 GB · por limpiar»). Las paginas los ponen con
    `dato(clave, valor, etiqueta, color, tooltip)` y los quitan con `quitar_dato(clave)`."""

    def __init__(self, titulo: str, subtitulo: str, seccion: str, icono: str):
        super().__init__()
        from . import tema
        self.setObjectName("cabecera")
        fila = QHBoxLayout(self)
        fila.setContentsMargins(tema.SOMBRA_MARGEN[0], 6, tema.SOMBRA_MARGEN[2], 6)
        fila.setSpacing(16)
        self.icono = MosaicoIcono(icono, seccion, 48)
        fila.addWidget(self.icono, 0, Qt.AlignTop)
        textos = QVBoxLayout()
        textos.setSpacing(2)
        self.titulo = QLabel(titulo)
        self.titulo.setObjectName("titulo")
        self.subtitulo = QLabel(subtitulo)
        self.subtitulo.setObjectName("subtitulo")
        self.subtitulo.setWordWrap(True)
        self.subtitulo.setVisible(bool(subtitulo))      # sin subtitulo: no deja hueco
        textos.addWidget(self.titulo)
        textos.addWidget(self.subtitulo)
        fila.addLayout(textos, 1)
        self.zona_datos = QHBoxLayout()
        self.zona_datos.setSpacing(20)
        fila.addLayout(self.zona_datos)
        self.datos: dict[str, tuple[QLabel, QLabel]] = {}
        self._separadores: dict[str, QFrame] = {}

    def dato(self, clave: str, valor: str, etiqueta: str = "", color: str | None = None,
             tooltip: str = "") -> None:
        """Pone o cambia un dato clave a la derecha. `color`: None = deja el que tenia; "" = la tinta;
        otro = ese color (usa solo colores de estado: tema.VERDE, tema.AMBAR, tema.ROJO)."""
        if clave not in self.datos:
            if self.datos:
                sep = QFrame()
                sep.setObjectName("separadorDato")
                sep.setFixedHeight(36)
                self.zona_datos.addWidget(sep, 0, Qt.AlignVCenter)
                self._separadores[clave] = sep
            caja = QVBoxLayout()
            caja.setSpacing(0)
            v, e = QLabel(), QLabel()
            v.setObjectName("datoValor")
            e.setObjectName("datoEtiqueta")
            v.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            e.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            caja.addWidget(v)
            caja.addWidget(e)
            self.zona_datos.addLayout(caja)
            self.datos[clave] = (v, e)
        v, e = self.datos[clave]
        v.setText(valor)
        if color is not None:
            v.setStyleSheet(f"color: {color};" if color else "")
        if etiqueta:
            # como se habla: «por limpiar», sin mayusculas ni espaciado
            e.setText(etiqueta.capitalize() if etiqueta.isupper() else etiqueta[:1].upper() + etiqueta[1:])
        for w in (v, e):
            w.setToolTip(tooltip)
        v.show()
        e.setVisible(bool(e.text()))           # sin etiqueta: solo la cifra
        self._separar()

    def compactar(self, bajo: bool) -> None:
        """Ventanas bajas: titulo de 24 px y subtitulo de 14 px (el texto amable se queda). Lo llama
        Pagina sola al cambiar de alto, igual en todas las secciones."""
        if bool(self.property("compacta")) == bajo:
            return
        self.setProperty("compacta", bajo)
        for w in (self, self.titulo, self.subtitulo):
            w.style().unpolish(w)
            w.style().polish(w)

    def _separar(self) -> None:
        """Una raya entre datos visibles: nunca al principio ni sola."""
        hay_antes = False
        for clave, (v, _) in self.datos.items():
            visible = not v.isHidden()
            if clave in self._separadores:
                self._separadores[clave].setVisible(visible and hay_antes)
            hay_antes = hay_antes or visible

    def quitar_dato(self, clave: str) -> None:
        """Oculta el dato y su raya separadora (vuelve con dato())."""
        if clave in self.datos:
            for w in self.datos[clave]:
                w.setText("")
                w.hide()
            self._separar()


class _Punto(QWidget):
    """Punto de 8 px del color de estado de su Veredicto (leido de `tema` al pintar)."""

    def __init__(self, padre: "Veredicto"):
        super().__init__(padre)
        self.setFixedSize(8, 8)
        self.veredicto = padre

    def paintEvent(self, _):
        from . import tema
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(getattr(tema, Veredicto.NIVELES.get(self.veredicto.nivel, "DESHABILITADO"))))
        p.drawEllipse(QRectF(0.5, 0.5, 7, 7))


class Veredicto(QWidget):
    """Punto de color y una linea de contexto, para que una cifra diga si esta bien o no:
    «● 350,8 GB libres de 476 · Bien». `nivel`: «bien» (verde), «atencion» (ambar), «mal» (rojo) o
    «» (gris: sin revisar). `poner(nivel, texto)` lo cambia; sin texto se esconde entero. Los colores
    salen de `tema` al pintar, asi que siguen al modo claro u oscuro sin hacer nada."""
    NIVELES = {"bien": "OK", "atencion": "AVISO", "mal": "ERROR", "": "DESHABILITADO"}

    def __init__(self, nivel: str = "", texto: str = "", padre: QWidget | None = None):
        super().__init__(padre)
        self.nivel = ""
        fila = QHBoxLayout(self)
        fila.setContentsMargins(0, 0, 0, 0)
        fila.setSpacing(6)
        self.punto = _Punto(self)
        fila.addWidget(self.punto, 0, Qt.AlignVCenter)
        self.texto = QLabel()
        self.texto.setObjectName("caption")
        self.texto.setMinimumWidth(10)
        self.texto.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        fila.addWidget(self.texto, 1)
        self.poner(nivel, texto)

    def poner(self, nivel: str, texto: str) -> None:
        if nivel not in self.NIVELES:
            raise ValueError(f"nivel desconocido: {nivel!r}")
        self.nivel = nivel
        self.texto.setText(texto)
        self.setToolTip(texto)
        self.setAccessibleName(texto)
        self.setVisible(bool(texto))
        self.punto.update()


class EstadoVacio(QWidget):
    """Estado vacio amable: el buho, un titulo corto, una linea de ayuda y, si hace falta, un boton
    principal (`self.boton`, ya conectado a la señal `accion`)."""
    accion = Signal()

    def __init__(self, titulo: str, texto: str = "", accion: str = "", mascota: int = 96,
                 padre: QWidget | None = None):
        """`mascota=0`: sin buho (p. ej. mientras carga, donde el buho sobra)."""
        super().__init__(padre)
        c = QVBoxLayout(self)
        c.setContentsMargins(24, 24, 24, 24)
        c.setSpacing(6)
        c.addStretch(1)
        self.mascota = QLabel()
        self.mascota.setAlignment(Qt.AlignCenter)
        c.addWidget(self.mascota)
        c.addSpacing(8)
        self.titulo = QLabel(titulo)
        self.titulo.setObjectName("encabezado")
        self.titulo.setAlignment(Qt.AlignCenter)
        self.titulo.setWordWrap(True)
        self.texto = QLabel(texto)
        self.texto.setObjectName("tenue")
        self.texto.setAlignment(Qt.AlignCenter)
        self.texto.setWordWrap(True)
        self.texto.setVisible(bool(texto))
        # lineas cortas (560 px como mucho): se leen mejor que una de lado a lado
        self.texto.setMaximumWidth(560)
        self.texto.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        centro = QHBoxLayout()
        centro.setContentsMargins(0, 0, 0, 0)
        centro.addStretch(1)
        centro.addWidget(self.texto, 100)
        centro.addStretch(1)
        c.addWidget(self.titulo)
        c.addLayout(centro)
        self.boton = boton(accion or "Aceptar", principal=True)
        self.boton.clicked.connect(self.accion)
        self.boton.setVisible(bool(accion))
        c.addSpacing(10)
        c.addWidget(self.boton, 0, Qt.AlignHCenter)
        c.addStretch(1)
        self.poner_mascota(mascota)

    def poner_mascota(self, tam: int) -> None:
        """Cambia el tamaño del buho; 0 lo esconde."""
        from . import efectos
        self._tam_mascota = tam
        if tam > 0:
            self.mascota.setPixmap(efectos.pintar_mascota(tam))
        self._ver_mascota()

    def _ver_mascota(self) -> None:
        """El buho acompaña los estados vacios, no las esperas («Leyendo…»): ahi sobra."""
        self.mascota.setVisible(self._tam_mascota > 0 and not self.titulo.text().endswith("…"))

    def poner(self, titulo: str | None = None, texto: str | None = None, accion: str | None = None) -> None:
        if titulo is not None:
            self.titulo.setText(titulo)
            self._ver_mascota()
        if texto is not None:
            self.texto.setText(texto)
            self.texto.setVisible(bool(texto))
        if accion is not None:
            self.boton.setText(accion)
            self.boton.setVisible(bool(accion))


class FilaLista(QWidget):
    """Fila de lista de 56 px (minimo 44): [mosaico] titulo / detalle … valor a la derecha [boton].
    Pinta su separador fino abajo (salvo la ultima de una Lista). `boton` es None si no se pidio."""
    pulsada = Signal()

    def __init__(self, titulo: str, detalle: str = "", valor: str = "", icono: str = "",
                 seccion: str = "", accion: str = "", padre: QWidget | None = None):
        super().__init__(padre)
        self.ultima = False
        self.setAttribute(Qt.WA_Hover)
        self.setMinimumHeight(56 if detalle else ALTO_FILA)
        fila = QHBoxLayout(self)
        fila.setContentsMargins(14, 8, 14, 8)
        fila.setSpacing(12)
        self.mosaico = MosaicoIcono(icono, seccion, 32) if icono else None
        if self.mosaico:
            fila.addWidget(self.mosaico, 0, Qt.AlignVCenter)
        textos = QVBoxLayout()
        textos.setSpacing(0)
        self.titulo = QLabel(titulo)
        self.titulo.setObjectName("fuerte")
        self.detalle = QLabel(detalle)
        self.detalle.setObjectName("tenue")
        self.detalle.setVisible(bool(detalle))
        for l in (self.titulo, self.detalle):
            l.setMinimumWidth(10)
            l.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        textos.addWidget(self.titulo)
        textos.addWidget(self.detalle)
        fila.addLayout(textos, 1)
        self.valor = QLabel(valor)
        self.valor.setObjectName("fuerte")
        self.valor.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        fila.addWidget(self.valor)
        self.boton = boton(accion, fantasma=True) if accion else None
        if self.boton:
            fila.addWidget(self.boton)

    def poner(self, titulo: str | None = None, detalle: str | None = None, valor: str | None = None,
              color: str | None = None) -> None:
        if titulo is not None:
            self.titulo.setText(titulo)
        if detalle is not None:
            self.detalle.setText(detalle)
            self.detalle.setVisible(bool(detalle))
        if valor is not None:
            self.valor.setText(valor)
        if color is not None:
            self.valor.setStyleSheet(f"color: {color};" if color else "")

    def paintEvent(self, _):
        from . import tema
        p = QPainter(self)
        if self.underMouse():
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(tema.SUPERFICIE_SUAVE))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(4, 1, -4, -1), 10, 10)
        if not self.ultima:
            p.setPen(QColor(tema.LINEA))
            p.drawLine(14, self.height() - 1, self.width() - 14, self.height() - 1)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.pulsada.emit()
        super().mouseReleaseEvent(e)


class Lista(Tarjeta):
    """Tarjeta con filas (FilaLista) una debajo de otra y separadores finos. `agregar(fila)`,
    `limpiar()`, `filas`. Para listas largas o que se ordenan por columnas usa tabla()."""

    def __init__(self, titulo: str = "", padre: QWidget | None = None):
        super().__init__(relleno=6, padre=padre)
        self.capa.setSpacing(0)
        self.filas: list[FilaLista] = []
        if titulo:
            t = QLabel(titulo)
            t.setObjectName("encabezado")
            t.setContentsMargins(14, 10, 14, 6)
            self.capa.addWidget(t)

    def agregar(self, fila: FilaLista) -> FilaLista:
        if self.filas:
            self.filas[-1].ultima = False
            self.filas[-1].update()
        fila.ultima = True
        self.filas.append(fila)
        self.capa.addWidget(fila)
        return fila

    def limpiar(self) -> None:
        for f in self.filas:
            f.setParent(None)
            f.deleteLater()
        self.filas = []


ICONOS = {"limpieza": "limpieza", "rendimiento": "rendimiento", "desinstalador": "desinstalador",
          "actualizar": "actualizar", "drivers": "drivers", "inicio": "inicio",
          "privacidad": "privacidad", "herramientas": "herramientas", "panel": "panel",
          "espacio": "espacio", "equipo": "equipo"}


ALTO_COMPACTO = 660        # alto de pagina (sin la barra de titulo) por debajo del cual todo se compacta


class _VigiaAlto(QObject):
    """Avisa a la Cabecera de una Pagina cuando la pagina pasa de alta a baja (o al reves). Es un
    filtro aparte para no depender de que cada pagina llame a super().resizeEvent()."""

    def __init__(self, pagina: "Pagina"):
        super().__init__(pagina)
        self.pagina = pagina

    def eventFilter(self, obj, e):
        if e.type() == e.Type.Resize:
            self.pagina.cabecera.compactar(self.pagina.height() < ALTO_COMPACTO)
        return False


class Pagina(QWidget):
    """Cabecera de la seccion (mosaico pastel, titulo, explicacion y datos clave), una zona de
    contenido (`self.capa`) y una barra de estado con avance. La seccion solo cambia el mosaico."""

    def __init__(self, titulo: str, subtitulo: str, seccion: str = "panel"):
        super().__init__()
        self.setObjectName("raiz")
        self.seccion = seccion
        self.setProperty("seccion", seccion)
        self.capa = QVBoxLayout(self)
        self.capa.setContentsMargins(24, 6, 24, 16)
        self.capa.setSpacing(12)
        self.cabecera = Cabecera(titulo, subtitulo, seccion, ICONOS.get(seccion, "panel"))
        self.capa.addWidget(self.cabecera)
        self.capa.addSpacing(2)
        self.installEventFilter(_VigiaAlto(self))

        self.pie = QHBoxLayout()
        self.pie.setContentsMargins(8, 0, 8, 0)
        self.estado = QLabel("")
        self.estado.setObjectName("estado")
        self.estado.setWordWrap(True)
        self.avance = QProgressBar()
        self.avance.setTextVisible(False)
        self.avance.setFixedWidth(180)
        self.avance.setRange(0, 0)
        self.avance.hide()
        self.pie.addWidget(self.estado, 1)
        self.pie.addWidget(self.avance)

    def terminar_capa(self):
        self.capa.addLayout(self.pie)

    def ocupado(self, texto: str) -> None:
        self.estado.setText(texto)
        self.avance.show()

    def libre(self, texto: str = "") -> None:
        self.estado.setText(texto)
        self.avance.hide()

    def mostrar_fallo(self, texto: str) -> None:
        self.libre("No se completó.")
        informar(self, "Error", texto, error=True)
