"""Ventanas pequenas: historial de limpiezas y lista de lo que el usuario decidio conservar."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QVBoxLayout

from ..core import historial, sistema
from .comunes import boton, celda, tabla


def _base(dialogo: QDialog, titulo: str, nota: str) -> QVBoxLayout:
    dialogo.setWindowTitle(titulo)
    capa = QVBoxLayout(dialogo)
    capa.setContentsMargins(20, 18, 20, 16)
    t = QLabel(titulo)
    t.setObjectName("total")
    n = QLabel(nota)
    n.setObjectName("subtitulo")
    n.setWordWrap(True)
    capa.addWidget(t)
    capa.addWidget(n)
    return capa


class DialogoHistorial(QDialog):
    def __init__(self, padre):
        super().__init__(padre)
        self.resize(980, 560)
        total, n, _ = historial.resumen()
        capa = _base(self, "Historial de limpiezas",
                     f"En total se han liberado {sistema.tamano_legible(total)} en {n} limpiezas. "
                     "«Libre en C:» es el espacio libre del disco antes y después de cada limpieza.")
        t = tabla(["Fecha", "Desde", "Liberado", "Libre en C: antes → después", "Qué se limpió"],
                  estirar=4)
        for r in historial.registros():
            f = t.rowCount()
            t.insertRow(f)
            t.setItem(f, 0, celda(r.fecha))
            t.setItem(f, 1, celda(r.origen))
            t.setItem(f, 2, celda(sistema.tamano_legible(r.liberado), orden=r.liberado, derecha=True))
            t.setItem(f, 3, celda(f"{sistema.tamano_legible(r.libre_antes)} → "
                                  f"{sistema.tamano_legible(r.libre_despues)}"))
            que = ", ".join(r.detalle)
            t.setItem(f, 4, celda(que, tooltip="\n".join(r.detalle)))
        capa.addWidget(t, 1)
        fila = QHBoxLayout()
        fila.addStretch(1)
        cerrar = boton("Cerrar", principal=True)
        cerrar.clicked.connect(self.accept)
        fila.addWidget(cerrar)
        capa.addLayout(fila)


class DialogoConservar(QDialog):
    def __init__(self, padre):
        super().__init__(padre)
        self.resize(980, 520)
        capa = _base(self, "Lo que decidí conservar",
                     "NightkeeperPC no vuelve a proponer lo que está en esta lista. Marca lo que quieras "
                     "que vuelva a revisar y pulsa «Quitar de la lista».")
        self.t = tabla(["Qué es", "Dónde se encontró", "Desde"], estirar=0)
        capa.addWidget(self.t, 1)
        fila = QHBoxLayout()
        self.cuenta = QLabel("")
        self.cuenta.setObjectName("tenue")
        quitar = boton("Quitar de la lista", peligro=True)
        quitar.clicked.connect(self._quitar)
        cerrar = boton("Cerrar", principal=True)
        cerrar.clicked.connect(self.accept)
        fila.addWidget(self.cuenta, 1)
        fila.addWidget(quitar)
        fila.addWidget(cerrar)
        capa.addLayout(fila)
        self._llenar()

    def _llenar(self):
        self.claves = []
        self.t.setRowCount(0)
        for clave, d in sorted(historial.conservados().items(), key=lambda x: x[1].get("texto", "")):
            f = self.t.rowCount()
            self.t.insertRow(f)
            self.claves.append(clave)
            self.t.setItem(f, 0, celda(d.get("texto", clave), tooltip=d.get("texto", clave), check=False))
            self.t.setItem(f, 1, celda(d.get("donde", "")))
            self.t.setItem(f, 2, celda(d.get("fecha", "")))
        self.cuenta.setText(f"{len(self.claves)} elementos" if self.claves else "La lista está vacía.")

    def _quitar(self):
        elegidas = [c for i, c in enumerate(self.claves)
                    if self.t.item(i, 0).checkState() == Qt.Checked]
        if elegidas:
            historial.olvidar(elegidas)
            self._llenar()
