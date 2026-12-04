"""Piezas compartidas por las paginas: trabajos en segundo plano, tablas y avisos."""
from __future__ import annotations

import threading
import traceback
from contextlib import contextmanager
from typing import Any, Callable, Iterator

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtWidgets import (QAbstractItemView, QFrame, QHBoxLayout, QHeaderView, QLabel, QMessageBox,
                               QProgressBar, QPushButton, QTableWidget, QTableWidgetItem,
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


def tabla(columnas: list[str], estirar: int = 0) -> QTableWidget:
    t = QTableWidget(0, len(columnas))
    t.setHorizontalHeaderLabels(columnas)
    t.verticalHeader().setVisible(False)
    t.verticalHeader().setDefaultSectionSize(34)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setSelectionMode(QAbstractItemView.SingleSelection)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setAlternatingRowColors(True)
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


def boton(texto: str, principal: bool = False, peligro: bool = False) -> QPushButton:
    b = teclado(QPushButton(texto))
    b.setCursor(Qt.PointingHandCursor)
    if principal:
        b.setProperty("principal", True)
    if peligro:
        b.setProperty("peligro", True)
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
    texto) para pegarlo en un reporte, y «Abrir carpeta del registro» (donde esta registro.log)."""
    m = QMessageBox(QMessageBox.Critical if error else QMessageBox.Information, titulo, texto,
                    parent=padre)
    aceptar = m.addButton("Aceptar", QMessageBox.AcceptRole)
    m.setDefaultButton(aceptar)
    m.setEscapeButton(aceptar)
    copiar = m.addButton("Copiar detalles", QMessageBox.ActionRole) if error else None
    carpeta = m.addButton("Abrir carpeta del registro", QMessageBox.ActionRole) if error else None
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


class Cabecera(QFrame):
    """Cabecera de una seccion: su icono en un mosaico de color, el titulo, una linea de
    explicacion y, a la derecha, sus datos clave («1.7 GB por limpiar», «14 dispositivos»)."""

    def __init__(self, titulo: str, subtitulo: str, seccion: str, icono: str):
        super().__init__()
        from . import efectos, tema
        self.setObjectName("cabecera")
        c1, c2, _ = tema.seccion(seccion)
        fila = QHBoxLayout(self)
        fila.setContentsMargins(18, 14, 20, 14)
        fila.setSpacing(16)
        self.icono = QLabel()
        self.icono.setPixmap(efectos.mosaico(icono, c1, c2, 58))
        self.icono.setFixedSize(58, 58)
        fila.addWidget(self.icono, 0, Qt.AlignVCenter)
        textos = QVBoxLayout()
        textos.setSpacing(3)
        self.titulo = QLabel(titulo)
        self.titulo.setObjectName("titulo")
        self.subtitulo = QLabel(subtitulo)
        self.subtitulo.setObjectName("subtitulo")
        self.subtitulo.setWordWrap(True)
        textos.addWidget(self.titulo)
        textos.addWidget(self.subtitulo)
        fila.addLayout(textos, 1)
        self.zona_datos = QHBoxLayout()
        self.zona_datos.setSpacing(18)
        fila.addLayout(self.zona_datos)
        self.datos: dict[str, tuple[QLabel, QLabel]] = {}
        self._separadores: dict[str, QFrame] = {}

    def dato(self, clave: str, valor: str, etiqueta: str = "", color: str | None = None,
             tooltip: str = "") -> None:
        """Pone o cambia un dato clave a la derecha de la cabecera. `color`: None = deja el que
        tenia; "" = el de la seccion; otro = ese color."""
        if clave not in self.datos:
            if self.datos:
                sep = QFrame()
                sep.setObjectName("separadorDato")
                sep.setFixedHeight(38)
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
            e.setText(etiqueta.upper())
            # el espaciado entre letras de la hoja de estilo no entra en el ancho que calcula Qt:
            # sin esto, a 1060 px la etiqueta se corta por la izquierda
            e.ensurePolished()
            e.setMinimumWidth(int(e.fontMetrics().horizontalAdvance(e.text()) * 1.12) + 6)
        for w in (v, e):
            w.setToolTip(tooltip)
            w.show()
        if clave in self._separadores:
            self._separadores[clave].show()

    def quitar_dato(self, clave: str) -> None:
        """Oculta el dato y su raya separadora (vuelve con dato())."""
        if clave in self.datos:
            for w in self.datos[clave]:
                w.setText("")
                w.hide()
            if clave in self._separadores:
                self._separadores[clave].hide()


ICONOS = {"limpieza": "limpieza", "rendimiento": "rendimiento", "desinstalador": "desinstalador",
          "actualizar": "actualizar", "drivers": "drivers", "inicio": "inicio",
          "privacidad": "privacidad", "herramientas": "herramientas", "panel": "panel",
          "espacio": "espacio", "equipo": "equipo"}


class Pagina(QWidget):
    """Cabecera de la seccion (icono, titulo, explicacion y datos clave), una zona de contenido y
    una barra de estado con avance. `seccion` da el color de todo lo de adentro (tema.SECCIONES)."""

    def __init__(self, titulo: str, subtitulo: str, seccion: str = "panel"):
        super().__init__()
        self.setObjectName("raiz")
        self.seccion = seccion
        self.setProperty("seccion", seccion)
        self.capa = QVBoxLayout(self)
        self.capa.setContentsMargins(34, 2, 34, 20)
        self.capa.setSpacing(12)
        self.cabecera = Cabecera(titulo, subtitulo, seccion, ICONOS.get(seccion, "panel"))
        self.capa.addWidget(self.cabecera)
        self.capa.addSpacing(2)

        self.pie = QHBoxLayout()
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
        self.libre("Algo salió mal.")
        informar(self, "No se pudo", texto, error=True)
