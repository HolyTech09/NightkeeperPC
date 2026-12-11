"""Ventanas pequenas: historial de limpiezas y lista de lo que el usuario decidio conservar."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QVBoxLayout

from ..core import historial
from .comunes import boton, celda, coma, fecha_corta, tabla, tam


# como se guarda el origen en historial.jsonl -> como se lee en la tabla
ORIGENES = {"Programada": "Mantenimiento automático"}


def _base(dialogo: QDialog, titulo: str, nota: str) -> QVBoxLayout:
    dialogo.setWindowTitle(titulo)
    capa = QVBoxLayout(dialogo)
    capa.setContentsMargins(20, 18, 20, 16)
    t = QLabel(titulo)
    t.setObjectName("total")
    n = QLabel(nota)
    n.setObjectName("subtitulo")
    n.setWordWrap(True)
    n.setVisible(bool(nota))
    capa.addWidget(t)
    capa.addWidget(n)
    return capa


class DialogoHistorial(QDialog):
    def __init__(self, padre):
        super().__init__(padre)
        self.resize(980, 560)
        total, n, _ = historial.resumen()
        capa = _base(self, "Historial de limpiezas",
                     f"{tam(total)} liberados en {n} limpieza{'s' if n != 1 else ''}." if n
                     else "Sin limpiezas registradas.")
        t = tabla(["Fecha", "Desde", "Liberado", "Libre en C: antes → después", "Qué se limpió"],
                  estirar=4)
        for r in historial.registros():
            f = t.rowCount()
            t.insertRow(f)
            t.setItem(f, 0, celda(r.fecha))
            t.setItem(f, 1, celda(ORIGENES.get(r.origen, r.origen)))
            t.setItem(f, 2, celda(tam(r.liberado), orden=r.liberado, derecha=True))
            t.setItem(f, 3, celda(f"{tam(r.libre_antes)} → "
                                  f"{tam(r.libre_despues)}"))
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
                     "" if self.corridas else
                     "Todavía no se ha ejecutado. Se activa en Limpieza.")
        self.t = tabla(["Fecha", "Resultado"], estirar=1)
        for c in self.corridas:
            f = self.t.rowCount()
            self.t.insertRow(f)
            self.t.setItem(f, 0, celda(c.get("inicio", "").replace("T", " ")[:16]))
            self.t.setItem(f, 1, celda(coma(informe.resumen(c))))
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
            self.texto.setPlainText(coma(informe.texto(self.corridas[f])))


class DialogoConservar(QDialog):
    def __init__(self, padre):
        super().__init__(padre)
        self.resize(980, 520)
        capa = _base(self, "Elementos conservados",
                     "No se vuelven a proponer al analizar.")
        self.t = tabla(["Elemento", "Origen", "Fecha"], estirar=0)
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
        n = len(self.claves)
        self.cuenta.setText(f"{n} elemento{'s' if n != 1 else ''}" if n else "Lista vacía")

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
                     "Un programa por línea, con su nombre o su Id (el de la lista de Actualizar "
                     "programas). El asterisco cubre lo que sea: Microsoft.* son todos los de Microsoft.")
        capa.addWidget(QLabel("No actualizar nunca:"))
        self.bloquear = QPlainTextEdit("\n".join(self.pol.get("bloquear") or []))
        capa.addWidget(self.bloquear, 1)
        self.auto = QCheckBox("Actualizar en el mantenimiento automático")
        self.auto.setChecked(bool(self.pol.get("automatico")))
        self.auto.setToolTip("Solo cambios pequeños de versión (3.1 → 3.2, nunca 3 → 4), sin "
                             "ventanas y con el programa cerrado.")
        capa.addWidget(self.auto)
        capa.addWidget(QLabel("En automático, solo estos programas:"))
        self.solo = QPlainTextEdit("\n".join(self.pol.get("solo") or []))
        self.solo.setPlaceholderText("Vacío: todos")
        capa.addWidget(self.solo, 1)
        self.medida = QCheckBox("No actualizar con datos móviles o internet limitado")
        self.medida.setToolTip("Conexiones que Windows tiene marcadas como «de uso medido».")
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
        todos, ninguno = boton("Marcar todo"), boton("Desmarcar todo")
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
