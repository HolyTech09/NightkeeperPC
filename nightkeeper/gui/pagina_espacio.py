"""Espacio en disco: qué carpetas y archivos llenan un disco (como WizTree o TreeSize).

Solo lee hasta que el usuario pide mandar algo a la papelera, y eso pasa por la papelera de
Windows (se puede recuperar) y se niega con las carpetas del sistema y de programas."""
from __future__ import annotations

import os
import shutil
import threading
import time

from PySide6.QtCore import QAbstractItemModel, QModelIndex, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPalette
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QButtonGroup, QComboBox, QFileDialog,
                               QHBoxLayout, QHeaderView, QLabel, QProgressBar, QSpinBox,
                               QStackedWidget, QStyle, QStyledItemDelegate, QStyleOptionViewItem,
                               QTreeView, QVBoxLayout, QWidget)

from ..core import espacio, sistema
from . import efectos, tema
from .comunes import ORDEN, Pagina, boton, celda, chip, en_fondo, informar, preguntar, tabla

FRACCION = Qt.UserRole + 7        # 0..1: largo de la barrita de tamaño
MOTIVO = Qt.UserRole + 8          # por qué no se puede mandar a la papelera ("" si se puede)
ELEGIR = "__elegir__"
MAX_FILAS = 500
ICONO = "espacio"


def _colores() -> tuple[str, str, str]:
    return tema.seccion("espacio")


def _legible(n: int) -> str:
    return sistema.tamano_legible(max(0, n))


def _numero(n: int) -> str:
    return f"{n:,}".replace(",", " ")


def _fecha(t: float) -> str:
    return time.strftime("%d/%m/%Y", time.localtime(t)) if t > 0 else "—"


def _hace(t: float) -> str:
    if t <= 0:
        return "—"
    meses = int((time.time() - t) / espacio.MES)
    if meses < 1:
        return "este mes"
    if meses < 12:
        return f"hace {meses} mes{'es' if meses != 1 else ''}"
    anios = meses // 12
    return f"hace {anios} año{'s' if anios != 1 else ''}"


# ---------------------------------------------------------------- barrita de tamaño
class _Barra(QStyledItemDelegate):
    """Pinta una barrita proporcional detrás del texto (FRACCION 0..1) con el color de la sección."""

    def paint(self, p: QPainter, opcion, indice):
        frac = indice.data(FRACCION)
        if frac is None:
            return super().paint(p, opcion, indice)
        op = QStyleOptionViewItem(opcion)
        self.initStyleOption(op, indice)
        texto = op.text
        op.text = ""
        estilo = op.widget.style() if op.widget else QApplication.style()
        estilo.drawControl(QStyle.CE_ItemViewItem, op, p, op.widget)
        c1, c2, _ = _colores()
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.setClipRect(op.rect)
        r = op.rect.adjusted(8, 0, -8, 0)
        alto = 6
        pista = QRectF(r.left(), r.bottom() - alto - 5, r.width(), alto)
        p.setPen(Qt.NoPen)
        p.setBrush(tema.con_alfa("#FFFFFF", 0.06))
        p.drawRoundedRect(pista, 3, 3)
        if frac > 0:
            lleno = QRectF(pista.left(), pista.top(), max(3.0, pista.width() * min(1.0, frac)), alto)
            p.setBrush(tema.con_alfa(c1, 0.85))
            p.drawRoundedRect(lleno, 3, 3)
        p.setPen(op.palette.text().color() if not indice.data(Qt.ForegroundRole)
                 else indice.data(Qt.ForegroundRole))
        alin = indice.data(Qt.TextAlignmentRole) or (Qt.AlignLeft | Qt.AlignVCenter)
        p.drawText(r.adjusted(0, 0, 0, -alto - 4), int(alin), texto)
        p.restore()

    def sizeHint(self, opcion, indice):
        base = super().sizeHint(opcion, indice)
        return QSize(max(base.width() + 16, 96), max(base.height(), 34))


# ---------------------------------------------------------------- árbol
class _ModeloArbol(QAbstractItemModel):
    COLUMNAS = ["Carpeta", "Tamaño", "% de la de arriba", "Archivos", "Último cambio"]

    def __init__(self, padre=None):
        super().__init__(padre)
        self.res: espacio.Resultado | None = None

    def poner(self, res: espacio.Resultado | None):
        self.beginResetModel()
        self.res = res
        self.endResetModel()

    # --- estructura
    def index(self, fila, col, padre=QModelIndex()):
        if not self.hasIndex(fila, col, padre) or self.res is None:
            return QModelIndex()
        if not padre.isValid():
            return self.createIndex(fila, col, self.res.raiz)
        nodo: espacio.Nodo = padre.internalPointer()
        return self.createIndex(fila, col, nodo.hijos[fila])

    def parent(self, indice=QModelIndex()):
        if not indice.isValid():
            return QModelIndex()
        nodo: espacio.Nodo = indice.internalPointer()
        p = nodo.padre
        if p is None:
            return QModelIndex()
        return self.createIndex(0 if p.padre is None else p.fila, 0, p)

    def rowCount(self, padre=QModelIndex()):
        if self.res is None:
            return 0
        if not padre.isValid():
            return 1
        if padre.column() > 0:
            return 0
        return len(padre.internalPointer().hijos)

    def columnCount(self, padre=QModelIndex()):
        return len(self.COLUMNAS)

    def hasChildren(self, padre=QModelIndex()):
        if self.res is None:
            return False
        if not padre.isValid():
            return True
        return padre.column() == 0 and bool(padre.internalPointer().hijos)

    def headerData(self, seccion, orientacion, rol=Qt.DisplayRole):
        if orientacion == Qt.Horizontal and rol == Qt.DisplayRole:
            return self.COLUMNAS[seccion]
        if orientacion == Qt.Horizontal and rol == Qt.ToolTipRole and seccion == 2:
            return "Cuánto ocupa dentro de la carpeta que la contiene."
        return None

    def indice_de(self, nodo: espacio.Nodo, col: int = 0) -> QModelIndex:
        return self.createIndex(0 if nodo.padre is None else nodo.fila, col, nodo)

    # --- datos
    def data(self, indice, rol=Qt.DisplayRole):
        if not indice.isValid():
            return None
        n: espacio.Nodo = indice.internalPointer()
        col = indice.column()
        if rol == Qt.DisplayRole:
            if col == 0:
                return n.nombre
            if col == 1:
                return _legible(n.tamano)
            if col == 2:
                return f"{n.porcentaje():.1f} %" if n.padre is not None else "100 %"
            if col == 3:
                return _numero(n.archivos)
            if col == 4:
                return _hace(n.modificado)
        elif rol == FRACCION and col == 2:
            return n.porcentaje() / 100
        elif rol == Qt.TextAlignmentRole and col in (1, 3, 4):
            return int(Qt.AlignRight | Qt.AlignVCenter)
        elif rol == Qt.ForegroundRole:
            if n.sueltos or n.sin_acceso:
                return QColor(tema.TENUE)
            if col == 1 and n.padre is not None and n.porcentaje() >= 25:
                return QColor(_colores()[0])
        elif rol == Qt.ToolTipRole:
            if n.sueltos:
                return f"Archivos que están directo en {n.ruta} (no en una subcarpeta)."
            texto = (f"{n.ruta}\n{_legible(n.tamano)} · {_numero(n.archivos)} archivos · "
                     f"{_numero(n.carpetas)} carpetas")
            if n.modificado:
                texto += f"\nÚltimo cambio: {_fecha(n.modificado)}"
            if n.sin_acceso:
                texto += "\nWindows no deja leerla: no se cuenta lo de adentro."
            return texto
        return None

    # --- cambios
    def quitar_carpeta(self, nodo: espacio.Nodo) -> None:
        padre = nodo.padre
        if padre is None or self.res is None:
            return
        self.beginRemoveRows(self.indice_de(padre), nodo.fila, nodo.fila)
        self.res.quitar(nodo.ruta)
        self.endRemoveRows()
        self.refrescar(padre)

    def refrescar(self, nodo: espacio.Nodo | None) -> None:
        """Avisa a la vista que cambiaron los números de esa carpeta, sus hijos y sus ancestros."""
        while nodo is not None:
            ult = self.columnCount() - 1
            self.dataChanged.emit(self.indice_de(nodo), self.indice_de(nodo, ult))
            if nodo.hijos:
                self.dataChanged.emit(self.indice_de(nodo.hijos[0]), self.indice_de(nodo.hijos[-1], ult))
            nodo = nodo.padre


# ---------------------------------------------------------------- aviso grande (vacío / cargando / error)
class _Aviso(QWidget):
    def __init__(self):
        super().__init__()
        capa = QVBoxLayout(self)
        capa.setAlignment(Qt.AlignCenter)
        capa.setSpacing(8)
        self.icono = QLabel()
        self.icono.setAlignment(Qt.AlignCenter)
        self.titulo = QLabel()
        self.titulo.setObjectName("total")
        self.titulo.setAlignment(Qt.AlignCenter)
        self.texto = QLabel()
        self.texto.setObjectName("tenue")
        self.texto.setAlignment(Qt.AlignCenter)
        self.texto.setWordWrap(True)
        self.texto.setFixedWidth(460)
        self.barra = QProgressBar()
        self.barra.setTextVisible(False)
        self.barra.setFixedWidth(320)
        self.barra.hide()
        self.ruta = QLabel()
        self.ruta.setObjectName("tenue")
        self.ruta.setAlignment(Qt.AlignCenter)
        self.ruta.setFixedWidth(460)
        capa.addWidget(self.icono, 0, Qt.AlignHCenter)
        capa.addSpacing(4)
        capa.addWidget(self.titulo, 0, Qt.AlignHCenter)
        capa.addWidget(self.texto, 0, Qt.AlignHCenter)
        capa.addSpacing(6)
        capa.addWidget(self.barra, 0, Qt.AlignHCenter)
        capa.addWidget(self.ruta, 0, Qt.AlignHCenter)

    def poner(self, icono: str, titulo: str, texto: str, avance: float | None = None,
              ruta: str = "", error: bool = False):
        c1, c2, _ = _colores()
        if error:
            c1, c2 = tema.ROJO, "#BE185D"
        self.icono.setPixmap(efectos.mosaico(icono, c1, c2, 64))
        self.titulo.setText(titulo)
        self.texto.setText(texto)
        if avance is None:
            self.barra.hide()
        else:
            self.barra.show()
            if avance < 0:
                self.barra.setRange(0, 0)
            else:
                self.barra.setRange(0, 1000)
                self.barra.setValue(int(avance * 1000))
        self._ruta(ruta)

    def avanzar(self, texto: str, avance: float, ruta: str):
        """Solo cambia los números (sin volver a pintar el icono): llega varias veces por segundo."""
        self.texto.setText(texto)
        if avance >= 0 and self.barra.maximum() > 0:
            self.barra.setValue(int(avance * 1000))
        self._ruta(ruta)

    def _ruta(self, ruta: str):
        self.ruta.setText(self.ruta.fontMetrics().elidedText(ruta, Qt.ElideMiddle, 450))
        self.ruta.setToolTip(ruta)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.icono.setVisible(self.height() > 230)     # en ventanas bajitas solo el texto


# ---------------------------------------------------------------- página
class PaginaEspacio(Pagina):
    def __init__(self):
        super().__init__("Espacio en disco",
                         "Qué carpetas y archivos llenan tu disco. Solo lee: lo que tú elijas "
                         "quitar va a la papelera.", seccion="espacio")
        self.res: espacio.Resultado | None = None
        self.discos: dict[str, espacio.Disco] = {}
        self.analizando = False
        self._cancelar: threading.Event | None = None
        self._protector = None
        self._turno = 0
        self._origen = ""
        self._cargado = False
        c1, _, _ = _colores()

        # --- origen
        fila = QHBoxLayout()
        fila.setSpacing(10)
        self.origen = QComboBox()
        self.origen.setMinimumWidth(240)
        self.origen.setMaximumWidth(380)
        self.origen.setToolTip("El disco o la carpeta que quieres revisar.")
        self.origen.setAccessibleName("Qué analizar")
        self._poner_origenes([])
        self.origen.activated.connect(self._origen_elegido)
        self.b_analizar = boton("Analizar", principal=True)
        self.b_analizar.setMinimumWidth(120)
        self.b_analizar.clicked.connect(self._analizar_o_detener)
        self.b_carpeta = boton("Elegir carpeta…")
        self.b_carpeta.clicked.connect(self._elegir_carpeta)
        fila.addWidget(self.origen, 1)
        fila.addWidget(self.b_analizar)
        fila.addWidget(self.b_carpeta)
        fila.addStretch(0)
        self.capa.addLayout(fila)

        # --- vistas
        vistas = QHBoxLayout()
        vistas.setSpacing(8)
        self.c_carpetas = chip("Carpetas")
        self.c_grandes = chip("Archivos grandes")
        self.c_viejos = chip("Grandes y viejos")
        self.c_carpetas.setToolTip("Las carpetas de mayor a menor. Abre una para ver qué tiene adentro.")
        self.c_grandes.setToolTip(f"Los {espacio.TOP_ARCHIVOS} archivos más grandes de lo que analizaste.")
        self.c_viejos.setToolTip("Archivos grandes que nadie cambia desde hace meses: instaladores, "
                                 "videos y copias que se quedaron olvidadas.")
        self.c_carpetas.setChecked(True)
        grupo = QButtonGroup(self)
        for i, c in enumerate((self.c_carpetas, self.c_grandes, self.c_viejos)):
            grupo.addButton(c, i)
            vistas.addWidget(c)
        grupo.idClicked.connect(self._ver)
        vistas.addStretch(1)
        self.filtro = QWidget()
        f = QHBoxLayout(self.filtro)
        f.setContentsMargins(0, 0, 0, 0)
        f.setSpacing(6)
        self.meses = QSpinBox()
        self.meses.setRange(1, 120)
        self.meses.setValue(12)
        self.meses.setSuffix(" meses")
        self.meses.setAccessibleName("Meses sin cambios")
        self.meses.setFixedWidth(100)
        self.minimo = QSpinBox()
        self.minimo.setRange(20, 100000)
        self.minimo.setSingleStep(50)
        self.minimo.setValue(100)
        self.minimo.setSuffix(" MB")
        self.minimo.setAccessibleName("Tamaño mínimo")
        self.minimo.setFixedWidth(100)
        for w in (QLabel("Sin cambios hace"), self.meses, QLabel("y desde"), self.minimo):
            if isinstance(w, QLabel):
                w.setObjectName("tenue")
            f.addWidget(w)
        self.meses.valueChanged.connect(lambda *_: self._llenar_viejos())
        self.minimo.valueChanged.connect(lambda *_: self._llenar_viejos())
        self.filtro.hide()
        vistas.addWidget(self.filtro)
        self.capa.addLayout(vistas)
        self._total_viejos = 0

        self.pila = QStackedWidget()
        self.aviso = _Aviso()
        self.arbol = QTreeView()
        self.modelo = _ModeloArbol(self.arbol)
        self.arbol.setModel(self.modelo)
        self.arbol.setUniformRowHeights(True)
        self.arbol.setAlternatingRowColors(True)
        self.arbol.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.arbol.setSelectionMode(QAbstractItemView.SingleSelection)
        self.arbol.setTextElideMode(Qt.ElideMiddle)
        self.arbol.setItemDelegateForColumn(2, _Barra(self.arbol))
        self.arbol.setAccessibleName("Carpetas de mayor a menor")
        self.arbol.doubleClicked.connect(lambda i: self.arbol.setExpanded(i, not self.arbol.isExpanded(i)))
        cab = self.arbol.header()
        cab.setStretchLastSection(False)
        cab.setSectionResizeMode(0, QHeaderView.Stretch)
        for i in (1, 3, 4):
            cab.setSectionResizeMode(i, QHeaderView.ResizeToContents)
        cab.setSectionResizeMode(2, QHeaderView.Fixed)
        cab.resizeSection(2, 150)
        cab.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self._estilo_arbol()

        self.t_grandes = self._tabla_archivos()
        self.t_viejos = self._tabla_archivos()
        self.vacio_viejos = QLabel()
        self.vacio_viejos.setObjectName("tenue")
        self.vacio_viejos.setAlignment(Qt.AlignCenter)
        self.vacio_viejos.setWordWrap(True)
        caja_viejos = QStackedWidget()
        caja_viejos.addWidget(self.t_viejos)
        caja_viejos.addWidget(self.vacio_viejos)
        self.caja_viejos = caja_viejos
        for w in (self.aviso, self.arbol, self.t_grandes, caja_viejos):
            self.pila.addWidget(w)
        self.pila.setMinimumHeight(220)
        self.capa.addWidget(self.pila, 1)

        # --- acciones
        acciones = QHBoxLayout()
        self.resumen = QLabel("")
        self.resumen.setObjectName("tenue")
        self.resumen.setWordWrap(True)
        self.b_abrir = boton("Abrir en el Explorador")
        self.b_abrir.setToolTip("Abre la carpeta, o la carpeta del archivo con el archivo elegido.")
        self.b_abrir.clicked.connect(self._abrir)
        self.b_papelera = boton("Mandar a la papelera", peligro=True)
        self.b_papelera.setToolTip("Lo puedes recuperar desde la papelera mientras no la vacíes. "
                                   "Las carpetas de Windows y de programas no se pueden quitar desde aquí.")
        self.b_papelera.clicked.connect(self._a_la_papelera)
        acciones.addWidget(self.resumen, 1)
        acciones.addWidget(self.b_abrir)
        acciones.addWidget(self.b_papelera)
        self.capa.addLayout(acciones)
        self.terminar_capa()

        self.cabecera.dato("analizado", "–", "analizado", color=c1,
                           tooltip="Lo que suman los archivos que se revisaron.")
        self.cabecera.dato("archivos", "–", "archivos", color=tema.SUAVE)
        # la etiqueta ya trae la letra del disco: si cambiara de largo, la cabecera se recortaría
        self.cabecera.dato("libre", "–", f"libre en {os.environ.get('SystemDrive', 'C:')}", color=tema.SUAVE,
                           tooltip="Espacio libre del disco donde está lo que analizas.")

        self.arbol.selectionModel().selectionChanged.connect(lambda *_: self._botones())
        for t in (self.t_grandes, self.t_viejos):
            t.itemSelectionChanged.connect(self._botones)
        self._mostrar_inicio()
        self._botones()
        app = QApplication.instance()
        if app is not None:
            # que un análisis a medias no detenga el cierre de la app
            app.aboutToQuit.connect(self._detener)

    def _detener(self):
        if self._cancelar is not None:
            self._cancelar.set()

    # ------------------------------------------------------------ armado
    def _estilo_arbol(self):
        c1, _, _ = _colores()
        # Fusion pinta la zona de la flechita con el Highlight de la paleta: que sea el mismo
        # tono translúcido de la fila elegida y no un bloque sólido
        paleta = self.arbol.palette()
        paleta.setColor(QPalette.Highlight, tema.con_alfa(c1, 0.20))
        paleta.setColor(QPalette.HighlightedText, QColor("#FFFFFF"))
        self.arbol.setPalette(paleta)
        self.arbol.setStyleSheet(f"""
QTreeView {{ background: {tema.VIDRIO}; border: 1px solid {tema.BORDE_VIDRIO}; border-radius: 14px;
    outline: none; alternate-background-color: rgba(255,255,255,0.022); padding: 2px;
    show-decoration-selected: 1;
    selection-background-color: {tema.rgba(c1, 0.20)}; selection-color: #FFFFFF; }}
QTreeView:focus {{ border-color: {tema.rgba(c1, 0.6)}; }}
QTreeView::item {{ min-height: 32px; padding: 0 6px; border: none; }}
QTreeView::item:hover {{ background: rgba(255,255,255,0.04); }}
QTreeView::item:selected {{ background: {tema.rgba(c1, 0.20)}; color: #FFFFFF; }}
QTreeView::branch:hover {{ background: transparent; }}
""")

    def _tabla_archivos(self):
        t = tabla(["Archivo", "Tamaño", "Último cambio", "Carpeta"], estirar=0)
        t.setSelectionMode(QAbstractItemView.ExtendedSelection)
        t.setTextElideMode(Qt.ElideMiddle)
        t.setSortingEnabled(True)
        cab = t.horizontalHeader()
        cab.setSectionResizeMode(0, QHeaderView.Stretch)
        cab.setSectionResizeMode(1, QHeaderView.Fixed)
        cab.resizeSection(1, 130)
        cab.setSectionResizeMode(3, QHeaderView.Stretch)
        t.setItemDelegateForColumn(1, _Barra(t))
        t.doubleClicked.connect(lambda *_: self._abrir())
        return t

    def _poner_origenes(self, discos: list[espacio.Disco]):
        actual = self._origen       # lo último que eligió el usuario; si nada, el disco de Windows
        self.origen.blockSignals(True)
        self.origen.clear()
        for d in discos:
            letra = d.raiz.rstrip("\\")
            nombre = d.etiqueta or ("USB" if d.extraible else "Disco local")
            self.origen.addItem(f"{nombre} ({letra})  ·  {_legible(d.libre)} libres de {_legible(d.total)}",
                                d.raiz)
        perfil = os.environ.get("USERPROFILE", "")
        if perfil:
            self.origen.addItem("Tu carpeta de usuario", perfil)
        if self._origen and self.origen.findData(self._origen) < 0:
            self.origen.addItem(self._origen, self._origen)
        self.origen.addItem("Elegir carpeta…", ELEGIR)
        i = self.origen.findData(actual) if actual else -1
        if i < 0:
            sistema_raiz = os.environ.get("SystemDrive", "C:") + "\\"
            i = max(0, self.origen.findData(sistema_raiz))
        self.origen.setCurrentIndex(i)
        self.origen.blockSignals(False)

    # ------------------------------------------------------------ al abrir
    def showEvent(self, e):
        super().showEvent(e)
        if not self._cargado:
            self._cargado = True
            self._leer_discos()

    def _leer_discos(self):
        en_fondo(lambda _: espacio.discos(), self._discos_leidos, lambda t: None)

    def _discos_leidos(self, lista: list[espacio.Disco]):
        self.discos = {d.raiz.lower(): d for d in lista}
        self._poner_origenes(lista)
        self._datos_disco()

    def _disco_de(self, ruta: str) -> espacio.Disco | None:
        return self.discos.get(os.path.splitdrive(ruta)[0].lower() + "\\") if ruta else None

    def _datos_disco(self):
        ruta = self._origen or self.origen.currentData() or ""
        d = self._disco_de(ruta if ruta != ELEGIR else "")
        if d is None:
            return
        usado = d.usado / d.total if d.total else 0
        letra = d.raiz.rstrip("\\")
        self.cabecera.dato("libre", _legible(d.libre), f"libre en {letra}",
                           color=tema.AMBAR if d.libre < 0.10 * d.total else tema.SUAVE,
                           tooltip=f"Disco {letra}: {_legible(d.total)} en total, lleno al "
                                   f"{usado * 100:.0f} %.")

    # ------------------------------------------------------------ elegir qué analizar
    def _origen_elegido(self, _i: int):
        if self.origen.currentData() == ELEGIR:
            self._elegir_carpeta()
        elif not self.analizando:
            self._datos_disco()

    def _elegir_carpeta(self):
        inicio = self._origen if self._origen and os.path.isdir(self._origen) else os.environ.get("USERPROFILE", "")
        ruta = QFileDialog.getExistingDirectory(self, "Elige qué carpeta analizar", inicio)
        if not ruta:
            self._poner_origenes(list(self.discos.values()))
            return
        ruta = os.path.normpath(ruta)
        i = self.origen.findData(ruta)
        if i < 0:
            self.origen.insertItem(self.origen.count() - 1, ruta, ruta)
            i = self.origen.findData(ruta)
        self.origen.setCurrentIndex(i)
        if not self.analizando:
            self._analizar()

    # ------------------------------------------------------------ análisis
    def _analizar_o_detener(self):
        if self.analizando:
            if self._cancelar is not None:
                self._cancelar.set()
            self.b_analizar.setEnabled(False)
            self.b_analizar.setText("Deteniendo…")
        else:
            self._analizar()

    def _analizar(self):
        ruta = self.origen.currentData()
        if not ruta or ruta == ELEGIR:
            self._elegir_carpeta()
            return
        if not os.path.isdir(ruta):
            informar(self, "No se encontró", f"No existe o no se puede abrir:\n{ruta}", error=True)
            return
        self._origen = ruta
        self._turno += 1
        turno = self._turno
        self._cancelar = cancelar = threading.Event()
        self.analizando = True
        self.b_analizar.setText("Detener")
        self.b_carpeta.setEnabled(False)
        self.origen.setEnabled(False)
        self._datos_disco()
        d = self._disco_de(ruta)
        es_disco = d is not None and len(ruta.rstrip("\\")) == 2
        usado = d.usado if es_disco else 0
        self.pila.setCurrentWidget(self.aviso)
        self.aviso.poner(ICONO, "Analizando…", "Contando carpetas y archivos. Puedes seguir usando la app.",
                         avance=0 if usado else -1, ruta=ruta)
        self.ocupado("Analizando…")
        self.filtro.hide()
        self._botones()

        def avanzar(dato):
            if turno != self._turno:
                return
            texto = (f"{_numero(dato['archivos'])} archivos · {_numero(dato['carpetas'])} carpetas · "
                     f"{_legible(dato['bytes'])}")
            frac = min(0.99, dato["bytes"] / usado) if usado else -1
            self.aviso.avanzar(texto, frac, dato["actual"])
            self.cabecera.dato("analizado", _legible(dato["bytes"]), "analizado")
            self.cabecera.dato("archivos", _numero(dato["archivos"]), "archivos")
            self.estado.setText(texto)

        def trabajo(avisar):
            return espacio.analizar(ruta, avisar, cancelar.is_set)

        en_fondo(trabajo, lambda r: self._listo(r, turno), lambda t: self._fallo(t, turno), avanzar)

    def _terminar_analisis(self):
        self.analizando = False
        self.b_analizar.setEnabled(True)
        self.b_analizar.setText("Analizar")
        self.b_carpeta.setEnabled(True)
        self.origen.setEnabled(True)

    def _fallo(self, texto: str, turno: int):
        if turno != self._turno:
            return
        self._terminar_analisis()
        self.libre("")
        self.aviso.poner(ICONO, "No se pudo analizar",
                         "Algo salió mal al leer las carpetas. Prueba otra vez o elige otra carpeta.",
                         error=True)
        self.pila.setCurrentWidget(self.aviso)
        self._botones()
        informar(self, "No se pudo analizar", texto, error=True)

    def _listo(self, res: espacio.Resultado, turno: int):
        if turno != self._turno:
            return
        self._terminar_analisis()
        self.res = res
        self._protector = None
        self.modelo.poner(res)
        self.arbol.expand(self.modelo.index(0, 0))
        self._llenar_grandes()
        self._llenar_viejos()
        self._cabecera()
        nota = f"{_numero(res.archivos)} archivos en {res.segundos:.1f} s"
        if res.cancelado:
            nota = "Lo detuviste: los números son parciales. " + nota
        self.libre(nota)
        if res.raiz.archivos == 0 and not res.raiz.hijos:
            texto = ("Windows no deja leer esta carpeta." if res.raiz.sin_acceso
                     else "No tiene archivos que ocupen espacio en este equipo.")
            self.aviso.poner(ICONO, "Carpeta vacía", texto)
            self.pila.setCurrentWidget(self.aviso)
        else:
            self._ver(self._vista())
        self._botones()

    def _cabecera(self):
        res = self.res
        if res is None:
            return
        self.cabecera.dato("analizado", _legible(res.raiz.tamano), "analizado",
                           tooltip=f"{res.raiz.ruta}\n{_numero(res.carpetas)} carpetas · "
                                   f"{_numero(res.archivos)} archivos")
        self.cabecera.dato("archivos", _numero(res.archivos), "archivos")
        self._datos_disco()
        partes = []
        if res.cancelado:
            partes.append("Análisis detenido: faltan carpetas por contar.")
        if res.sin_acceso:
            partes.append(f"{_numero(res.sin_acceso)} carpetas no se pudieron leer (permisos).")
        if res.en_nube:
            partes.append(f"{_legible(res.en_nube)} de OneDrive están solo en la nube y no ocupan disco.")
        d = self._disco_de(res.raiz.ruta)
        if d is not None and len(res.raiz.ruta.rstrip("\\")) == 2 and res.raiz.tamano > d.usado * 1.05:
            partes.append("Suma más que lo usado del disco porque Windows guarda archivos compartidos "
                          "en dos lugares (enlaces duros): se cuentan en ambos.")
        self.resumen.setText(" ".join(partes) or "Elige una carpeta o un archivo para abrirlo o "
                             "mandarlo a la papelera.")

    def _mostrar_inicio(self):
        self.aviso.poner(ICONO, "¿Qué te llena el disco?",
                         "Elige un disco o una carpeta y pulsa «Analizar». Un disco con medio millón "
                         "de archivos tarda unos 15 segundos.")
        self.pila.setCurrentWidget(self.aviso)
        self.resumen.setText("Solo lee. Nada se borra si no lo eliges tú.")

    # ------------------------------------------------------------ vistas
    def _vista(self) -> int:
        return 0 if self.c_carpetas.isChecked() else 1 if self.c_grandes.isChecked() else 2

    def _ver(self, i: int):
        self.filtro.setVisible(i == 2)
        self._texto_viejos()
        if self.res is None or self.analizando:
            self._botones()
            return
        self.pila.setCurrentIndex(i + 1)
        self._botones()

    def _llenar(self, t, archivos: list[espacio.Archivo]):
        t.setSortingEnabled(False)
        t.setRowCount(0)
        t.clearSelection()
        mayor = max((a.tamano for a in archivos), default=1) or 1
        motivo_de = espacio.protector()
        for a in archivos[:MAX_FILAS]:
            f = t.rowCount()
            t.insertRow(f)
            motivo = motivo_de(a.ruta)
            consejo = a.ruta + (f"\n\nNo se quita desde aquí: {motivo}" if motivo else "")
            nombre = celda(a.nombre, tooltip=consejo, color=tema.TENUE if motivo else "")
            nombre.setData(Qt.UserRole, a.ruta)
            nombre.setData(MOTIVO, motivo)
            t.setItem(f, 0, nombre)
            tam = celda(_legible(a.tamano), orden=a.tamano, derecha=True)
            tam.setData(FRACCION, a.tamano / mayor)
            t.setItem(f, 1, tam)
            t.setItem(f, 2, celda(_hace(a.modificado), orden=a.modificado, tooltip=_fecha(a.modificado)))
            t.setItem(f, 3, celda(a.carpeta, tooltip=a.carpeta))
        t.setSortingEnabled(True)

    def _llenar_grandes(self):
        self._llenar(self.t_grandes, self.res.grandes if self.res else [])

    def _llenar_viejos(self):
        if self.res is None:
            return
        lista = self.res.viejos(self.meses.value(), self.minimo.value() * 1024 * 1024)
        self._llenar(self.t_viejos, lista)
        if lista:
            self.caja_viejos.setCurrentWidget(self.t_viejos)
            self._total_viejos = sum(a.tamano for a in lista)
        else:
            self.vacio_viejos.setText(
                f"No hay archivos de {self.minimo.value()} MB o más sin cambios en "
                f"{self.meses.value()} meses. Prueba con menos meses o un tamaño menor.")
            self.caja_viejos.setCurrentWidget(self.vacio_viejos)
            self._total_viejos = 0
        self._texto_viejos()
        self._botones()

    def _texto_viejos(self):
        """El total va en el chip solo fuera de su vista: con el filtro al lado no cabe a 1060 px
        (las etiquetas del filtro se encimaban con los números)."""
        total = self._total_viejos if self.res is not None else 0
        con_total = total and not self.filtro.isVisibleTo(self)
        self.c_viejos.setText(f"Grandes y viejos · {_legible(total)}" if con_total else "Grandes y viejos")
        self.c_viejos.setToolTip(("Archivos grandes que nadie cambia desde hace meses: instaladores, "
                                  "videos y copias que se quedaron olvidadas.")
                                 + (f"\nCon el filtro de ahora suman {_legible(total)}." if total else ""))

    # ------------------------------------------------------------ selección
    def _motivo(self, ruta: str, nodo: espacio.Nodo | None) -> str:
        """Por qué no se puede mandar a la papelera ("" si se puede)."""
        if nodo is not None and nodo.sueltos:
            return "«Archivos sueltos» junta varios archivos: elígelos en «Archivos grandes»."
        if nodo is not None and nodo.padre is None:
            return "Es la carpeta que analizaste. Analiza la de arriba para quitarla completa."
        if self._protector is None:          # lee las carpetas protegidas una vez por análisis
            self._protector = espacio.protector()
        return self._protector(ruta)

    def _elegidos(self) -> list[tuple[str, int, espacio.Nodo | None]]:
        """(ruta, tamaño, nodo del árbol o None si es archivo) de lo seleccionado en la vista."""
        if self.res is None or self.analizando:
            return []
        i = self._vista()
        if i == 0:
            sel = self.arbol.selectionModel().selectedRows(0)
            return [(ix.internalPointer().ruta, ix.internalPointer().tamano, ix.internalPointer())
                    for ix in sel]
        t = self.t_grandes if i == 1 else self.t_viejos
        if i == 2 and self.caja_viejos.currentWidget() is not self.t_viejos:
            return []
        filas = sorted({ix.row() for ix in t.selectedIndexes()})
        salida = []
        for f in filas:
            it, tam = t.item(f, 0), t.item(f, 1)
            if it is not None and tam is not None:
                salida.append((it.data(Qt.UserRole), int(tam.data(ORDEN) or 0), None))
        return salida

    def _botones(self):
        elegidos = self._elegidos()
        self.b_abrir.setEnabled(len(elegidos) == 1)
        motivos = [self._motivo(r, n) for r, _, n in elegidos[:50]]
        se_puede = bool(elegidos) and (len(elegidos) > 50 or not all(motivos))
        self.b_papelera.setEnabled(se_puede)
        self.b_papelera.setToolTip(
            motivos[0] if elegidos and not se_puede else
            "Lo puedes recuperar desde la papelera mientras no la vacíes. Las carpetas de Windows y "
            "de programas no se pueden quitar desde aquí.")

    # ------------------------------------------------------------ acciones
    def _abrir(self):
        elegidos = self._elegidos()
        if len(elegidos) != 1:
            return
        ruta = elegidos[0][0]
        if not os.path.exists(ruta):
            informar(self, "Ya no está", f"Ya no existe:\n{ruta}")
            return
        try:
            sistema.abrir_en_explorador(ruta)
        except OSError as e:
            informar(self, "No se pudo abrir", str(e), error=True)

    def _a_la_papelera(self):
        elegidos = self._elegidos()
        if not elegidos:
            return
        motivos = [self._motivo(r, n) for r, _, n in elegidos]
        bloqueados = [(e[0], m) for e, m in zip(elegidos, motivos) if m]
        libres = [e for e, m in zip(elegidos, motivos) if not m]
        if not libres:
            r, motivo = bloqueados[0]
            informar(self, "Eso no se quita desde aquí", f"{os.path.basename(r) or r}\n\n{motivo}")
            return
        total = sum(t for _, t, _ in libres)
        lineas = [f"• {os.path.basename(r) or r}  ({_legible(t)}){'  — carpeta completa' if n else ''}"
                  for r, t, n in libres[:8]]
        if len(libres) > 8:
            lineas.append(f"• y {len(libres) - 8} más")
        texto = ("¿Mandar esto a la papelera?\n\n" + "\n".join(lineas) +
                 f"\n\nTotal: {_legible(total)}. Lo puedes recuperar desde la papelera mientras no "
                 "la vacíes. Si un programa lo usa, puede dejar de funcionar.")
        if bloqueados:
            texto += (f"\n\n{len(bloqueados)} no se tocarán porque son de Windows, de programas o "
                      "carpetas principales.")
        if not preguntar(self, "Mandar a la papelera", texto, si="Mandar a la papelera",
                         no="Cancelar", peligro=True):
            return
        rutas = [r for r, _, _ in libres]
        self.b_papelera.setEnabled(False)
        self.b_analizar.setEnabled(False)
        self.ocupado("Mandando a la papelera…")
        raiz = self.res.raiz.ruta if self.res else ""

        def trabajo(_):
            resultado = sistema.a_la_papelera(rutas)
            fuera = [r for r in rutas if not os.path.exists(r)]
            libre = None
            try:
                libre = shutil.disk_usage(raiz).free if raiz else None
            except OSError:
                pass
            return resultado, fuera, libre

        en_fondo(trabajo, lambda r: self._papelera_lista(libres, *r), self._papelera_fallo,
                 ocupado="Mandar a la papelera")

    def _papelera_fallo(self, texto: str):
        self.b_analizar.setEnabled(True)
        self._botones()
        self.mostrar_fallo(texto)

    def _papelera_lista(self, libres, resultado, fuera: list[str], libre: int | None):
        self.b_analizar.setEnabled(True)
        quitado = 0
        idos = set(fuera)
        for ruta, tam, nodo in libres:
            if ruta not in idos or self.res is None:
                continue
            quitado += tam
            if nodo is not None and nodo.padre is not None:
                self.modelo.quitar_carpeta(nodo)
            else:
                self.res.quitar(ruta)
                self.modelo.refrescar(espacio.buscar(self.res.raiz, os.path.dirname(ruta)))
        if fuera:
            self._llenar_grandes()
            self._llenar_viejos()
            self._cabecera()
        if libre is not None:
            d = self._disco_de(self.res.raiz.ruta) if self.res else None
            if d is not None:
                d.libre = libre
                self._datos_disco()
        self.libre(f"Se mandaron {_legible(quitado)} a la papelera." if fuera else "")
        self._botones()
        avisos = []
        if resultado.sin_papelera:
            nombres = "\n".join(f"• {r}" for r in resultado.sin_papelera[:6])
            avisos.append("Estos NO se tocaron porque Windows los borraría para siempre (están en una "
                          "USB o unidad sin papelera, o no caben en ella):\n" + nombres +
                          "\n\nSi de verdad no los quieres, bórralos tú desde el Explorador.")
        faltan = [r for r, _, _ in libres if r not in idos and r not in resultado.sin_papelera]
        if faltan and not resultado.ok:
            avisos.append("Windows no pudo mandar algunos, quizá porque un programa los tiene "
                          "abiertos:\n" + "\n".join(f"• {r}" for r in faltan[:6]))
        if avisos:
            informar(self, "Mandar a la papelera", "\n\n".join(avisos))
