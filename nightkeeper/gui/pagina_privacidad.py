"""Privacidad de Windows: interruptores que se pueden deshacer."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QHBoxLayout, QLabel

from ..core import privacidad
from . import tema
from .comunes import Pagina, boton, celda, informar, tabla


class PaginaPrivacidad(Pagina):
    def __init__(self):
        super().__init__("Privacidad",
                         "Apaga anuncios, sugerencias y envío de datos de Windows. Marca lo que quieras "
                         "apagar y pulsa «Aplicar»; desmarcarlo después lo deja como estaba.")
        barra = QHBoxLayout()
        self.b_todo = boton("Marcar todo")
        self.b_aplicar = boton("Aplicar", principal=True)
        self.cuenta = QLabel("")
        self.cuenta.setObjectName("tenue")
        barra.addWidget(self.b_todo)
        barra.addSpacing(12)
        barra.addWidget(self.cuenta)
        barra.addStretch(1)
        barra.addWidget(self.b_aplicar)
        self.capa.addLayout(barra)
        self.t = tabla(["Apagar", "Estado", "Qué hace"], estirar=2)
        self.t.verticalHeader().setDefaultSectionSize(44)
        from PySide6.QtWidgets import QHeaderView
        self.t.horizontalHeader().setSectionResizeMode(0, QHeaderView.Interactive)
        self.t.horizontalHeader().resizeSection(0, 320)
        self.capa.addWidget(self.t, 1)
        nota = QLabel("Lo que dice «Lo controla tu organización» lo puso tu empresa o escuela y NightkeeperPC "
                      "no lo toca. Algunos cambios se notan al cerrar sesión y volver a entrar.")
        nota.setObjectName("tenue")
        nota.setWordWrap(True)
        self.capa.addWidget(nota)
        self.terminar_capa()
        self.b_aplicar.clicked.connect(self.aplicar)
        self.b_todo.clicked.connect(self.marcar_todo)
        self.t.itemChanged.connect(lambda *_: self._contar())
        self.cargar()

    def cargar(self):
        self.estados = privacidad.estados()
        self.t.blockSignals(True)
        self.t.setRowCount(len(self.estados))
        for i, e in enumerate(self.estados):
            it = celda(e.ajuste.nombre, check=e.activo, tooltip=e.ajuste.descripcion)
            if e.empresa or not e.puede:
                it.setFlags(Qt.ItemIsEnabled)
            self.t.setItem(i, 0, it)
            if e.empresa:
                estado, color = "Lo controla tu organización", tema.TENUE
            elif not e.puede:
                estado, color = "Necesita administrador", tema.TENUE
            else:
                estado, color = ("Apagado", tema.VERDE) if e.activo else ("Encendido", tema.AMBAR)
            self.t.setItem(i, 1, celda(estado, color=color))
            texto = e.ajuste.descripcion + (f"  {e.ajuste.nota}" if e.ajuste.nota else "")
            self.t.setItem(i, 2, celda(texto, tooltip=texto))
        self.t.blockSignals(False)
        self._contar()

    def _cambios(self) -> dict[str, bool]:
        c = {}
        for i, e in enumerate(self.estados):
            if e.empresa or not e.puede:
                continue
            marcado = self.t.item(i, 0).checkState() == Qt.Checked
            if marcado != e.activo:
                c[e.ajuste.clave] = marcado
        return c

    def _contar(self):
        n = len(self._cambios())
        self.cuenta.setText(f"{n} cambios sin aplicar" if n else "")
        self.b_aplicar.setEnabled(bool(n))

    def marcar_todo(self):
        for i, e in enumerate(self.estados):
            if not (e.empresa or not e.puede):
                self.t.item(i, 0).setCheckState(Qt.Checked)

    def aplicar(self):
        errores = privacidad.aplicar(self._cambios())
        self.cargar()
        if errores:
            informar(self, "Privacidad", "No se pudo cambiar:\n\n" + "\n".join(errores), error=True)
        else:
            self.libre("Cambios aplicados. Algunos se notan al cerrar sesión y volver a entrar.")
