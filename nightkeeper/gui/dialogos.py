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
        informes = boton("Mantenimiento automático…")
        informes.clicked.connect(lambda: DialogoInformes(self).exec())
        fila.addWidget(informes)
        fila.addStretch(1)
        cerrar = boton("Cerrar", principal=True)
        cerrar.clicked.connect(self.accept)
        fila.addWidget(cerrar)
        capa.addLayout(fila)


class DialogoInformes(QDialog):
    """Informe de cada mantenimiento automatico: que se hizo, que se salto y que fallo."""

    def __init__(self, padre):
        from PySide6.QtWidgets import QPlainTextEdit, QSplitter
        from ..core import informe
        super().__init__(padre)
        self.resize(1000, 640)
        self.corridas = informe.corridas()
        capa = _base(self, "Mantenimiento automático",
                     "Lo que hizo NightkeeperPC cada vez que corrió solo. Elige una fila para ver el "
                     "informe completo." if self.corridas else
                     "Todavía no ha corrido el mantenimiento automático (se activa en Limpieza).")
        self.t = tabla(["Fecha", "Resultado"], estirar=1)
        for c in self.corridas:
            f = self.t.rowCount()
            self.t.insertRow(f)
            self.t.setItem(f, 0, celda(c.get("inicio", "").replace("T", " ")[:16]))
            self.t.setItem(f, 1, celda(informe.resumen(c)))
        self.texto = QPlainTextEdit()
        self.texto.setReadOnly(True)
        division = QSplitter(Qt.Vertical)
        division.addWidget(self.t)
        division.addWidget(self.texto)
        division.setSizes([260, 340])
        capa.addWidget(division, 1)
        self.t.currentCellChanged.connect(lambda f, *_: self._ver(f))
        fila = QHBoxLayout()
        fila.addStretch(1)
        cerrar = boton("Cerrar", principal=True)
        cerrar.clicked.connect(self.accept)
        fila.addWidget(cerrar)
        capa.addLayout(fila)
        if self.corridas:
            self.t.selectRow(0)
            self._ver(0)

    def _ver(self, f: int):
        from ..core import informe
        if 0 <= f < len(self.corridas):
            self.texto.setPlainText(informe.texto(self.corridas[f]))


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


class DialogoReglasActualizar(QDialog):
    """Politicas del actualizador: bloquear, permitir en automatico, conexion medida."""

    def __init__(self, padre):
        from PySide6.QtWidgets import QCheckBox, QPlainTextEdit
        from ..core import actualizador
        super().__init__(padre)
        self.resize(720, 600)
        self.pol = actualizador.politicas()
        capa = _base(self, "Reglas para actualizar",
                     "Un programa por línea, por nombre o id de winget. Se aceptan comodines: "
                     "«Microsoft.*», «*Podman*».")
        capa.addWidget(QLabel("Nunca actualizar (no se proponen):"))
        self.bloquear = QPlainTextEdit("\n".join(self.pol.get("bloquear") or []))
        capa.addWidget(self.bloquear, 1)
        self.auto = QCheckBox("Actualizar solos en el mantenimiento automático")
        self.auto.setChecked(bool(self.pol.get("automatico")))
        self.auto.setToolTip("Solo versiones menores, sin avisos y con el programa cerrado.")
        capa.addWidget(self.auto)
        nota = QLabel("En automático solo se actualizan versiones menores (3.1 → 3.2, nunca 3 → 4), "
                      "lo que no tiene aviso y lo que esté cerrado en ese momento. Si escribes "
                      "programas abajo, solo esos:")
        nota.setObjectName("tenue")
        nota.setWordWrap(True)
        capa.addWidget(nota)
        self.solo = QPlainTextEdit("\n".join(self.pol.get("solo") or []))
        self.solo.setPlaceholderText("(vacío = todos los que cumplan lo de arriba)")
        capa.addWidget(self.solo, 1)
        self.medida = QCheckBox("No actualizar con conexión medida (datos del celular o plan con límite)")
        self.medida.setChecked(self.pol.get("medida", True))
        capa.addWidget(self.medida)
        saltadas = self.pol.get("saltar") or {}
        self.limpiar_saltadas = QCheckBox(f"Volver a proponer las {len(saltadas)} versiones saltadas")
        self.limpiar_saltadas.setVisible(bool(saltadas))
        capa.addWidget(self.limpiar_saltadas)
        fila = QHBoxLayout()
        fila.addStretch(1)
        cancelar = boton("Cancelar")
        guardar = boton("Guardar", principal=True)
        cancelar.clicked.connect(self.reject)
        guardar.clicked.connect(self._guardar)
        fila.addWidget(cancelar)
        fila.addWidget(guardar)
        capa.addLayout(fila)

    def _guardar(self):
        from ..core import actualizador
        lineas = lambda w: [l.strip() for l in w.toPlainText().splitlines() if l.strip()]
        self.pol.update(bloquear=lineas(self.bloquear), solo=lineas(self.solo),
                        automatico=self.auto.isChecked(), medida=self.medida.isChecked())
        if self.limpiar_saltadas.isChecked():
            self.pol["saltar"] = {}
        actualizador.guardar_politicas(self.pol)
        self.accept()


class DialogoElegir(QDialog):
    """Lista con casillas: (texto, detalle, marcado). `elegidos()` da los indices marcados."""

    def __init__(self, padre, titulo: str, nota: str, filas: list[tuple[str, str, bool]],
                 columnas=("Programa", "Id"), si: str = "Aceptar"):
        super().__init__(padre)
        self.resize(760, 600)
        capa = _base(self, titulo, nota)
        self.t = tabla(list(columnas), estirar=0)
        self.t.setSortingEnabled(False)
        for i, (texto, detalle, marcado) in enumerate(filas):
            f = self.t.rowCount()
            self.t.insertRow(f)
            it = celda(texto, check=marcado)
            it.setData(Qt.UserRole + 7, i)
            self.t.setItem(f, 0, it)
            self.t.setItem(f, 1, celda(detalle))
        capa.addWidget(self.t, 1)
        fila = QHBoxLayout()
        todos, ninguno = boton("Marcar todos"), boton("Ninguno")
        todos.clicked.connect(lambda: self._todos(True))
        ninguno.clicked.connect(lambda: self._todos(False))
        fila.addWidget(todos)
        fila.addWidget(ninguno)
        fila.addStretch(1)
        cancelar, aceptar = boton("Cancelar"), boton(si, principal=True)
        cancelar.clicked.connect(self.reject)
        aceptar.clicked.connect(self.accept)
        fila.addWidget(cancelar)
        fila.addWidget(aceptar)
        capa.addLayout(fila)

    def _todos(self, si: bool):
        for f in range(self.t.rowCount()):
            self.t.item(f, 0).setCheckState(Qt.Checked if si else Qt.Unchecked)

    def elegidos(self) -> list[int]:
        return sorted(self.t.item(f, 0).data(Qt.UserRole + 7) for f in range(self.t.rowCount())
                      if self.t.item(f, 0).checkState() == Qt.Checked)
