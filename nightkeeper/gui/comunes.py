"""Piezas compartidas por las paginas: trabajos en segundo plano, tablas y avisos."""
from __future__ import annotations

import traceback
from typing import Any, Callable

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QHeaderView, QLabel, QMessageBox,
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
            resultado = self.funcion(self.senales.avance.emit)
        except Exception as e:     # noqa: BLE001
            self.senales.fallo.emit(f"{e}\n\n{traceback.format_exc(limit=3)}"
                                    if not str(e) else str(e))
            return
        self.senales.listo.emit(resultado)


_vivas: set[_Senales] = set()


def en_fondo(funcion: Callable[[Callable[[Any], None]], Any], al_terminar: Callable[[Any], None],
             al_fallar: Callable[[str], None], al_avanzar: Callable[[Any], None] | None = None) -> None:
    """Corre `funcion(avisar)` en otro hilo; las respuestas llegan al hilo de la ventana."""
    s = _Senales()
    _vivas.add(s)

    def fin(r):
        _vivas.discard(s)
        al_terminar(r)

    def mal(t):
        _vivas.discard(s)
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


def boton(texto: str, principal: bool = False, peligro: bool = False) -> QPushButton:
    b = QPushButton(texto)
    b.setCursor(Qt.PointingHandCursor)
    if principal:
        b.setProperty("principal", True)
    if peligro:
        b.setProperty("peligro", True)
    return b


def chip(texto: str) -> QPushButton:
    b = QPushButton(texto)
    b.setProperty("chip", True)
    b.setCheckable(True)
    b.setCursor(Qt.PointingHandCursor)
    return b


# ---------------------------------------------------------------- avisos
def preguntar(padre: QWidget, titulo: str, texto: str, si: str = "Sí", no: str = "Cancelar") -> bool:
    m = QMessageBox(QMessageBox.Question, titulo, texto, parent=padre)
    bs = m.addButton(si, QMessageBox.AcceptRole)
    m.addButton(no, QMessageBox.RejectRole)
    m.exec()
    return m.clickedButton() is bs


def informar(padre: QWidget, titulo: str, texto: str, error: bool = False) -> None:
    m = QMessageBox(QMessageBox.Critical if error else QMessageBox.Information, titulo, texto,
                    parent=padre)
    m.addButton("Aceptar", QMessageBox.AcceptRole)
    m.exec()


class Pagina(QWidget):
    """Cabecera (titulo + subtitulo), una zona de contenido y una barra de estado con avance."""

    def __init__(self, titulo: str, subtitulo: str):
        super().__init__()
        self.setObjectName("raiz")
        self.capa = QVBoxLayout(self)
        self.capa.setContentsMargins(34, 2, 34, 20)
        self.capa.setSpacing(12)
        t = QLabel(titulo)
        t.setObjectName("titulo")
        s = QLabel(subtitulo)
        s.setObjectName("subtitulo")
        s.setWordWrap(True)
        self.capa.addWidget(t)
        self.capa.addWidget(s)
        self.capa.addSpacing(4)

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
