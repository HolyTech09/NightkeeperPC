"""Ventanas pequenas: historial de limpiezas, lista de lo que el usuario decidio conservar y el
mantenimiento automatico (frecuencia y que incluye), que se cambia desde el Panel o desde Limpieza."""
from __future__ import annotations

import re

from PySide6.QtCore import QObject, QSize, Qt, Signal
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import QCheckBox, QComboBox, QDialog, QHBoxLayout, QLabel, QVBoxLayout

from ..core import historial
from .comunes import boton, celda, coma, en_fondo, fecha, fecha_y_hora, informar, tabla, tam


# como se guarda el origen en historial.jsonl -> como se lee en la tabla
ORIGENES = {"Programada": "Mantenimiento automático"}


# ---------------------------------------------------------------- iconos de programas
TAM_ICONO = 20         # filas normales de tabla


def _normal(texto: str) -> str:
    """«Microsoft Visual Studio Code (User)» -> «microsoftvisualstudiocodeuser»."""
    return re.sub(r"[^0-9a-z]+", "", (texto or "").lower())


def programa_por_nombre(nombre: str, programas: list) -> object | None:
    """El programa instalado (desinstalador.Programa) que se llama como `nombre`: igual, o que
    empieza igual («Audacity» -> «Audacity 3.4.2»). Con menos de 3 letras no se adivina."""
    buscado = _normal(nombre)
    if len(buscado) < 3:
        return None
    exactos, parecidos = [], []
    for p in programas:
        n = _normal(getattr(p, "nombre", ""))
        if not n:
            continue
        if n == buscado:
            exactos.append(p)
        elif n.startswith(buscado) or (len(n) >= 4 and buscado.startswith(n)):
            parecidos.append(p)
    elegidos = exactos or parecidos
    if not elegidos:
        return None
    # el que tenga icono y el nombre más corto («Steam» antes que «Steam Link»)
    return min(elegidos, key=lambda p: (not getattr(p, "fuentes_icono", ()), len(p.nombre)))


def fuentes_por_nombre(nombres: list[str], programas: list | None = None) -> list[tuple[str, ...]]:
    """Fuentes de icono (ver iconos_app) de cada nombre, buscándolo entre los programas
    instalados. () si no está. Lee el registro: va en otro hilo."""
    if programas is None:
        try:
            from ..core import desinstalador
            programas = desinstalador.listar_programas()
        except Exception:     # noqa: BLE001
            programas = []
    salida = []
    for n in nombres:
        p = programa_por_nombre(n, programas) if programas else None
        salida.append(tuple(getattr(p, "fuentes_icono", ())) if p is not None else ())
    return salida


_huecos: dict[int, QIcon] = {}


def icono_hueco(tam: int = TAM_ICONO) -> QIcon:
    """Icono transparente: deja el texto de las filas sin programa alineado con las que sí lo
    tienen."""
    ico = _huecos.get(tam)
    if ico is None:
        pm = QPixmap(tam * 2, tam * 2)
        pm.fill(Qt.transparent)
        pm.setDevicePixelRatio(2.0)
        ico = _huecos[tam] = QIcon(pm)
    return ico


def iconos_por_nombre(filas: list[tuple[object, str]], tam: int = TAM_ICONO) -> None:
    """Pone ya la inicial en cada destino [(destino, nombre)] y, cuando se sabe qué programa es
    (lectura del registro en otro hilo), su icono real. No bloquea la ventana. Si el diálogo ya se
    cerró, iconos_app ignora los destinos borrados."""
    from . import iconos_app
    if not filas:
        return
    for destino, nombre in filas:
        iconos_app.pedir(destino, None, nombre, tam)

    def fin(fuentes):
        for (destino, nombre), f in zip(filas, fuentes):
            if f:
                iconos_app.pedir(destino, f, nombre, tam)

    en_fondo(lambda _: fuentes_por_nombre([n for _, n in filas]), fin, lambda _t: None)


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
            t.setItem(f, 0, celda(fecha(r.fecha), orden=r.fecha, tooltip=fecha_y_hora(r.fecha)))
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
                     "Todavía no se ha ejecutado. Se activa en el Panel, en la ficha Automático.")
        self.t = tabla(["Fecha", "Resultado"], estirar=1)
        for c in self.corridas:
            f = self.t.rowCount()
            self.t.insertRow(f)
            self.t.setItem(f, 0, celda(fecha(c.get("inicio", "")), orden=c.get("inicio", ""),
                                     tooltip=fecha_y_hora(c.get("inicio", ""))))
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


def programa_conservado(d: dict) -> str:
    """Nombre del programa de un elemento conservado, si es de un programa instalado («No
    actualizar: Audacity» -> «Audacity»). "" en los restos y lo demás: no hay programa al que
    pedirle icono."""
    if d.get("donde") != "Actualizar programas":
        return ""
    texto = str(d.get("texto", ""))
    return texto.split(":", 1)[1].strip() if ":" in texto else texto.strip()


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
        programas, otros = [], []
        for clave, d in sorted(historial.conservados().items(), key=lambda x: x[1].get("texto", "")):
            f = self.t.rowCount()
            self.t.insertRow(f)
            self.claves.append(clave)
            it = celda(d.get("texto", clave), tooltip=d.get("texto", clave), check=False)
            self.t.setItem(f, 0, it)
            self.t.setItem(f, 1, celda(d.get("donde", "")))
            self.t.setItem(f, 2, celda(fecha(d.get("fecha", ""), hora=False), orden=d.get("fecha", "")))
            nombre = programa_conservado(d)
            (programas if nombre else otros).append((it, nombre))
        # solo las filas de un programa llevan icono; las demás, un hueco para no desalinear
        if programas:
            self.t.setIconSize(QSize(TAM_ICONO, TAM_ICONO))
            for it, _ in otros:
                it.setIcon(icono_hueco(TAM_ICONO))
            iconos_por_nombre(programas)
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
        capa = _base(self, "Excluidos y automático",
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
    """Lista con casillas: (texto, detalle, marcado). `elegidos()` da los indices marcados.

    Si la primera columna es «Programa», cada fila lleva el icono del programa: el de `iconos`
    (fuentes de iconos_app, una por fila) o, sin `iconos`, el del programa instalado que se llama
    igual (o su inicial si no está)."""

    def __init__(self, padre, titulo: str, nota: str, filas: list[tuple[str, str, bool]],
                 columnas=("Programa", "Id"), si: str = "Aceptar", iconos: list | None = None):
        super().__init__(padre)
        self.resize(760, 600)
        capa = _base(self, titulo, nota)
        self.t = tabla(list(columnas), estirar=0)
        self.t.setSortingEnabled(False)
        con_icono = iconos is not None or (columnas and columnas[0] == "Programa")
        if con_icono:
            self.t.setIconSize(QSize(TAM_ICONO, TAM_ICONO))
        por_nombre = []
        for i, (texto, detalle, marcado) in enumerate(filas):
            f = self.t.rowCount()
            self.t.insertRow(f)
            it = celda(texto, check=marcado)
            it.setData(Qt.UserRole + 7, i)
            self.t.setItem(f, 0, it)
            self.t.setItem(f, 1, celda(detalle))
            if iconos is not None:
                from . import iconos_app
                iconos_app.pedir(it, iconos[i] if i < len(iconos) else None, texto, TAM_ICONO)
            elif con_icono:
                por_nombre.append((it, texto))
        iconos_por_nombre(por_nombre)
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


# ---------------------------------------------------------------- mantenimiento automatico
# como se nombra la frecuencia en las fichas y enlaces («Automático: cada domingo»)
CORTOS = {"": "Apagado", "diaria": "Cada día", "semanal": "Cada domingo", "mensual": "Cada mes"}


class _AvisoAutomatico(QObject):
    """Se emite cuando cambia el mantenimiento automatico (frecuencia o lo que incluye), para que el
    Panel y Limpieza digan lo mismo sin conectarse entre si. Lleva la frecuencia («» = apagado)."""
    cambiado = Signal(str)


aviso_automatico = _AvisoAutomatico()


def que_incluye(actualiza: bool) -> list[str]:
    """Lo que hace cada corrida, como se dice en la ficha y en el diálogo."""
    return ["Limpia lo marcado en Limpieza", *(["actualiza programas"] if actualiza else []),
            "revisa los discos"]


class DialogoAutomatico(QDialog):
    """Cuándo corre el mantenimiento automático y qué incluye, con casillas a la vista. Solo
    recoge la elección: `aplicar_automatico` la guarda (programar la tarea tarda, va en otro hilo)."""

    def __init__(self, padre, frec: str, actualiza: bool | None = None):
        from ..core import programada
        super().__init__(padre)
        self.resize(560, 0)
        if actualiza is None:
            actualiza = _actualiza_en_automatico()
        capa = _base(self, "Mantenimiento automático",
                     "NightkeeperPC lo hace por su cuenta, aunque esté cerrado, cuando la PC lleva "
                     "10 minutos sin usarse. Si a esa hora está apagada, lo hace al encenderla.")
        fila = QHBoxLayout()
        fila.addWidget(QLabel("Cuándo"))
        self.c_frec = QComboBox()
        self.c_frec.setAccessibleName("Cuándo")
        for clave, nombre in programada.NOMBRES.items():
            self.c_frec.addItem(nombre, clave)
        self.c_frec.setCurrentIndex(max(0, self.c_frec.findData(frec)))
        fila.addWidget(self.c_frec, 1)
        capa.addLayout(fila)
        capa.addSpacing(6)
        capa.addWidget(QLabel("Qué incluye"))
        self.c_limpiar = QCheckBox("Limpiar lo marcado en Limpieza")
        self.c_limpiar.setChecked(True)
        self.c_limpiar.setEnabled(False)
        self.c_limpiar.setToolTip("Siempre se incluye. La Papelera de reciclaje nunca se vacía sola. "
                                  "Lo que se limpia se elige en Limpieza.")
        self.c_actualizar = QCheckBox("Actualizar programas")
        self.c_actualizar.setChecked(bool(actualiza))
        self.c_actualizar.setToolTip("Solo cambios pequeños de versión (3.1 a 3.2, nunca 3 a 4), sin "
                                     "ventanas y con el programa cerrado. Los programas excluidos se "
                                     "eligen en Actualizar programas.")
        self.c_discos = QCheckBox("Revisar la salud de los discos")
        self.c_discos.setChecked(True)
        self.c_discos.setEnabled(False)
        self.c_discos.setToolTip("Siempre se incluye. Si un disco da señales de falla, se avisa en el "
                                 "Panel.")
        for c in (self.c_limpiar, self.c_actualizar, self.c_discos):
            capa.addWidget(c)
        self.nota = QLabel("")
        self.nota.setObjectName("caption")
        self.nota.setWordWrap(True)
        capa.addWidget(self.nota)
        capa.addStretch(1)
        botones = QHBoxLayout()
        informes = boton("Ver informes")
        informes.setToolTip("Qué hizo cada mantenimiento automático")
        informes.clicked.connect(lambda: DialogoInformes(self).exec())
        botones.addWidget(informes)
        botones.addStretch(1)
        cancelar, guardar = boton("Cancelar"), boton("Guardar", principal=True)
        cancelar.clicked.connect(self.reject)
        guardar.clicked.connect(self.accept)
        botones.addWidget(cancelar)
        botones.addWidget(guardar)
        capa.addLayout(botones)
        self.c_frec.currentIndexChanged.connect(lambda _i: self._sincronizar())
        self._sincronizar()

    def _sincronizar(self):
        """Apagado: las casillas no aplican y se dice que no se hara nada solo."""
        activo = bool(self.frecuencia())
        self.c_actualizar.setEnabled(activo)
        self.nota.setText("" if activo else "Apagado: NightkeeperPC no hará nada por su cuenta.")
        self.nota.setVisible(not activo)

    def frecuencia(self) -> str:
        return self.c_frec.currentData() or ""

    def actualiza(self) -> bool:
        return self.c_actualizar.isChecked()


def _actualiza_en_automatico() -> bool:
    try:
        from ..core import actualizador
        return bool(actualizador.politicas().get("automatico"))
    except Exception:     # noqa: BLE001
        return False


def aplicar_automatico(frec_antes: str, frec: str, actualiza: bool, al_terminar=None,
                       al_fallar=None) -> bool:
    """Guarda si se actualizan programas (al momento) y, si cambio la frecuencia, programa o quita
    la tarea en otro hilo. Al terminar emite `aviso_automatico.cambiado`. True si hubo que
    programar (el resultado llega despues por `al_terminar(texto)` o `al_fallar(texto)`)."""
    from ..core import actualizador, programada
    try:
        pol = actualizador.politicas()
        if bool(pol.get("automatico")) != bool(actualiza):
            pol["automatico"] = bool(actualiza)
            actualizador.guardar_politicas(pol)
    except Exception:     # noqa: BLE001 - no poder guardar esto no debe impedir programar
        pass
    if frec == frec_antes:
        aviso_automatico.cambiado.emit(frec)
        if al_terminar:
            al_terminar("")
        return False

    def fin(texto):
        aviso_automatico.cambiado.emit(frec)
        if al_terminar:
            al_terminar(texto)

    def fallo(texto):
        if al_fallar:
            al_fallar(texto)

    en_fondo(lambda _: programada.programar(frec), fin, fallo)
    return True


def cambiar_automatico(padre, frec: str, al_terminar=None, al_fallar=None) -> bool:
    """Abre el diálogo y, si se guarda, aplica la elección. False si se canceló."""
    d = DialogoAutomatico(padre, frec)
    if d.exec() != QDialog.Accepted:
        return False
    aplicar_automatico(frec, d.frecuencia(), d.actualiza(), al_terminar,
                       al_fallar or (lambda t: informar(padre, "No se pudo", t, error=True)))
    return True
