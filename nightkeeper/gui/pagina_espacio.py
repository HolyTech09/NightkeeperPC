"""Espacio en disco: qué carpetas y archivos llenan un disco (como WizTree o TreeSize).

Solo lee hasta que el usuario pide mandar algo a la papelera, y eso pasa por la papelera de
Windows (se puede recuperar) y se niega con las carpetas del sistema y de programas.

Aspecto «Bento amable»: arriba una tarjeta con la cifra protagonista (lo libre del disco antes de
analizar; lo que ocupa lo analizado después) y la barra de uso del disco; abajo una tarjeta blanca
con las tres vistas (carpetas, archivos grandes, grandes y viejos) y las acciones. Entre las dos, una
franja con el archivo de hibernación (hiberfil.sys), otra forma de recuperar espacio."""
from __future__ import annotations

import os
import shutil
import threading
import time

from PySide6.QtCore import QAbstractItemModel, QEvent, QModelIndex, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPalette
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QButtonGroup, QComboBox, QFileDialog,
                               QFrame, QHBoxLayout, QHeaderView, QLabel, QProgressBar, QSizePolicy,
                               QSpinBox, QStackedWidget, QStyle, QStyledItemDelegate,
                               QStyleOptionViewItem, QTreeView, QVBoxLayout, QWidget)

from ..core import espacio, sistema
from ..core import rendimiento as ren
from . import efectos, tema
from .comunes import (ORDEN, Cifra, EstadoVacio, MosaicoIcono, Pagina, Tarjeta, boton, celda, chip,
                      en_fondo, fecha, informar, preguntar, sin_marco, tabla)

FRACCION = Qt.UserRole + 7        # 0..1: largo de la barrita de tamaño
MOTIVO = Qt.UserRole + 8          # por qué no se puede mandar a la Papelera ("" si se puede)
ELEGIR = "__elegir__"
MAX_FILAS = 500
ICONO = "espacio"
ALTO_BAJO = 700                   # con el visor más bajo que esto, la página se compacta
AYUDA_VIEJOS = ("Archivos grandes sin cambios en meses: instaladores, copias viejas, descargas olvidadas. "
                "Revisa que no sean tus fotos o videos.")
# fotos y videos: nunca se proponen solos y, si se eligen, la confirmacion lo dice aparte
FOTOS_VIDEOS = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".gif", ".bmp", ".tif", ".tiff", ".webp",
                ".raw", ".cr2", ".cr3", ".nef", ".arw", ".dng", ".mp4", ".mov", ".avi", ".mkv", ".wmv",
                ".m4v", ".3gp", ".mts", ".m2ts"}
VACIO_INICIO = ("Carpetas y archivos más grandes",
                "«Analizar» los ordena de mayor a menor. Un disco con medio millón de archivos tarda "
                "unos 15 segundos.")
AYUDA_PAPELERA = ("Se puede recuperar mientras no se vacíe la Papelera. Las carpetas de Windows "
                  "y de programas están protegidas.")


def _legible(n: int) -> str:
    """Tamaño con coma decimal, como se escribe en español («8,3 GB»)."""
    return sistema.tamano_legible(max(0, n)).replace(".", ",")


def _numero(n: int) -> str:
    return f"{n:,}".replace(",", " ")


def _fecha(t: float) -> str:
    """El dia de un archivo con el formato de la app («hoy», «8 dic», «23 sep 2025»)."""
    return fecha(t, hora=False) if t > 0 else "—"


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


def es_foto_o_video(ruta: str) -> bool:
    return os.path.splitext(ruta)[1].lower() in FOTOS_VIDEOS


def _nombre_disco(d: espacio.Disco) -> str:
    return f"{d.etiqueta or ('USB' if d.extraible else 'Disco local')} ({d.raiz.rstrip(chr(92))})"


# ---------------------------------------------------------------- iconos del shell
TAM_ICONO = 20                    # filas de 44 px: el icono va a la altura del texto
POR_ARCHIVO = {".exe"}            # traen su propio icono: ese sí se lee del archivo


def fuente_de_archivo(ruta: str, muestras: dict[str, str]) -> str:
    """De dónde sale el icono de un archivo. Por extensión: la primera ruta con esa extensión sirve
    para todas (Windows da el icono del tipo sin abrir el archivo), así se pide uno por extensión y
    no uno por archivo. Los .exe usan su propio icono."""
    ext = os.path.splitext(ruta)[1].lower()
    if ext in POR_ARCHIVO:
        return ruta
    return muestras.setdefault(ext, ruta)


def pedir_iconos_archivos(pares, tam: int = TAM_ICONO) -> None:
    """pares: (celda con setIcon, ruta del archivo). Pone ya el icono de archivo genérico y el del
    tipo cuando llega, sin bloquear (iconos_app.pedir, una lectura por extensión). Si no hay icono
    se queda el genérico: la inicial de respaldo no sirve para un archivo. iconos_app se importa
    aquí para no cargarlo al arrancar."""
    from . import iconos_app
    muestras: dict[str, str] = {}
    grupos: dict[str, list] = {}
    for destino, ruta in pares:
        ruta = str(ruta or "")
        if ruta:
            grupos.setdefault(fuente_de_archivo(ruta, muestras), []).append(destino)
    if not grupos:
        return
    generico = icono_generico(False)
    for fuente, destinos in grupos.items():
        for d in destinos:
            _poner_icono(d, generico)
        nombre = os.path.splitext(fuente)[1].lstrip(".").upper() or os.path.basename(fuente)
        respaldo = iconos_app.respaldo(nombre, tam).cacheKey()

        def llego(ico, destinos=destinos, respaldo=respaldo):
            if ico is None or ico.isNull() or ico.cacheKey() == respaldo:
                return
            for d in destinos:
                _poner_icono(d, ico)

        iconos_app.pedir(llego, fuente, nombre, tam)


def _poner_icono(destino, ico) -> None:
    try:
        destino.setIcon(ico)
    except RuntimeError:          # la fila ya se borró (se volvió a llenar la tabla)
        pass


_proveedor = None


def icono_generico(carpeta: bool):
    """Icono de carpeta o de archivo de Windows mientras llega el propio (QFileIconProvider)."""
    global _proveedor
    from PySide6.QtWidgets import QFileIconProvider
    if _proveedor is None:
        _proveedor = QFileIconProvider()
    return _proveedor.icon(QFileIconProvider.Folder if carpeta else QFileIconProvider.File)


# ---------------------------------------------------------------- barrita de tamaño
class _Barra(QStyledItemDelegate):
    """Pinta una barrita proporcional debajo del texto (FRACCION 0..1), del acento sobre la pista."""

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
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.setClipRect(op.rect)
        r = op.rect.adjusted(10, 0, -10, 0)
        alto = 4
        pista = QRectF(r.left(), r.bottom() - alto - 9, r.width(), alto)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(tema.HUNDIDO))
        p.drawRoundedRect(pista, 2, 2)
        if frac > 0:
            lleno = QRectF(pista.left(), pista.top(), max(4.0, pista.width() * min(1.0, frac)), alto)
            p.setBrush(QColor(tema.ACENTO))
            p.drawRoundedRect(lleno, 2, 2)
        color = indice.data(Qt.ForegroundRole)
        p.setPen(color if color is not None else QColor(tema.TEXTO))
        fuente = indice.data(Qt.FontRole)
        if fuente is not None:
            p.setFont(fuente)
        alin = indice.data(Qt.TextAlignmentRole) or (Qt.AlignLeft | Qt.AlignVCenter)
        p.drawText(r.adjusted(0, 0, 0, -alto - 8), int(alin), texto)
        p.restore()

    def sizeHint(self, opcion, indice):
        base = super().sizeHint(opcion, indice)
        return QSize(max(base.width() + 20, 96), max(base.height(), 44))


# ---------------------------------------------------------------- árbol
class _ModeloArbol(QAbstractItemModel):
    COLUMNAS = ["Carpeta", "Tamaño", "% en su carpeta", "Archivos", "Último cambio"]
    # llegó el icono propio de alguna carpeta: la vista se vuelve a pintar
    iconos_llegaron = Signal()

    def __init__(self, padre=None):
        super().__init__(padre)
        self.res: espacio.Resultado | None = None
        self._negrita = QFont()
        self._negrita.setWeight(QFont.DemiBold)
        self._iconos: dict[str, object] = {}     # ruta en minúsculas -> QIcon del shell
        self._pedidos: set[str] = set()

    def poner(self, res: espacio.Resultado | None):
        self.beginResetModel()
        self.res = res
        self._iconos.clear()
        self._pedidos.clear()
        self.endResetModel()

    def _icono(self, n: espacio.Nodo):
        """Icono de la carpeta como en el Explorador (Descargas, Imágenes, el disco…). Solo se pide
        el de las filas que se pintan; mientras llega va el de carpeta genérica."""
        if n.sueltos:
            return icono_generico(False)
        clave = n.ruta.lower()
        if clave not in self._iconos and clave not in self._pedidos:
            self._pedidos.add(clave)
            from . import iconos_app
            respaldo = iconos_app.respaldo(n.nombre, TAM_ICONO).cacheKey()

            def llego(ico, clave=clave, respaldo=respaldo):
                # la inicial de respaldo no sirve para una carpeta: se queda la genérica
                if ico is None or ico.isNull() or ico.cacheKey() == respaldo:
                    return
                self._iconos[clave] = ico
                self.iconos_llegaron.emit()

            iconos_app.pedir(llego, n.ruta, n.nombre, TAM_ICONO)
        return self._iconos.get(clave) or icono_generico(True)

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
            return "Porcentaje que ocupa dentro de la carpeta que la contiene."
        if orientacion == Qt.Horizontal and rol == Qt.TextAlignmentRole and seccion in (1, 3, 4):
            return int(Qt.AlignRight | Qt.AlignVCenter)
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
                return f"{n.porcentaje():.1f} %".replace(".", ",") if n.padre is not None else "100 %"
            if col == 3:
                return _numero(n.archivos)
            if col == 4:
                return _hace(n.modificado)
        elif rol == Qt.DecorationRole and col == 0:
            return self._icono(n)
        elif rol == FRACCION and col == 2:
            return n.porcentaje() / 100
        elif rol == Qt.TextAlignmentRole and col in (1, 3, 4):
            return int(Qt.AlignRight | Qt.AlignVCenter)
        elif rol == Qt.ForegroundRole:
            if n.sueltos or n.sin_acceso:
                return QColor(tema.SECUNDARIO)
        elif rol == Qt.FontRole:
            # lo que pesa una cuarta parte o más de su carpeta va en semibold (sin color de sección)
            if col == 1 and n.padre is not None and n.porcentaje() >= 25 and not n.sueltos:
                return self._negrita
        elif rol == Qt.ToolTipRole:
            if n.sueltos:
                return f"Archivos fuera de subcarpetas en {n.ruta}."
            texto = (f"{n.ruta}\n{_legible(n.tamano)} · {_numero(n.archivos)} archivos · "
                     f"{_numero(n.carpetas)} carpetas")
            if n.modificado:
                texto += f"\nÚltimo cambio: {_fecha(n.modificado)}"
            if n.sin_acceso:
                texto += "\nWindows no deja leerla: su contenido no se cuenta."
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


# ---------------------------------------------------------------- barra de uso del disco
class _BarraDisco(QWidget):
    """Barra de 10 px: lo usado del disco en el acento (ámbar si queda poco) sobre la pista clara."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(10)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.frac = 0.0
        self.color = tema.ACENTO

    def poner(self, frac: float, color: str) -> None:
        self.frac = max(0.0, min(1.0, frac))
        self.color = color
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(tema.HUNDIDO))
        p.drawRoundedRect(r, 5, 5)
        if self.frac > 0:
            p.setBrush(QColor(self.color))
            p.drawRoundedRect(QRectF(r.left(), r.top(), max(10.0, r.width() * self.frac), r.height()), 5, 5)


# ---------------------------------------------------------------- estados de la zona de contenido
class _Vacio(EstadoVacio):
    """EstadoVacio con el búho que se lo guarda cuando la zona es bajita (ventana mínima)."""

    def resizeEvent(self, e):
        super().resizeEvent(e)
        bajo = self.height() < 250
        self.mascota.setVisible(not bajo)
        m = 8 if bajo else 24
        self.layout().setContentsMargins(m, m, m, m)


class _Aviso(QWidget):
    """Analizando (con el avance real) o no se pudo: mosaico, título, una línea y la ruta."""

    def __init__(self):
        super().__init__()
        capa = QVBoxLayout(self)
        capa.setAlignment(Qt.AlignCenter)
        capa.setSpacing(6)
        self.icono = QLabel()
        self.icono.setAlignment(Qt.AlignCenter)
        self.titulo = QLabel()
        self.titulo.setObjectName("encabezado")
        self.titulo.setAlignment(Qt.AlignCenter)
        self.texto = QLabel()
        self.texto.setObjectName("tenue")
        self.texto.setAlignment(Qt.AlignCenter)
        self.texto.setWordWrap(True)
        self.texto.setFixedWidth(460)
        self.barra = QProgressBar()
        self.barra.setTextVisible(False)
        self.barra.setRange(0, 1000)
        self.barra.setFixedWidth(340)
        self.barra.hide()
        self.ruta = QLabel()
        self.ruta.setObjectName("tenue")
        self.ruta.setAlignment(Qt.AlignCenter)
        self.ruta.setFixedWidth(460)
        capa.addWidget(self.icono, 0, Qt.AlignHCenter)
        capa.addSpacing(6)
        capa.addWidget(self.titulo, 0, Qt.AlignHCenter)
        capa.addWidget(self.texto, 0, Qt.AlignHCenter)
        capa.addSpacing(8)
        capa.addWidget(self.barra, 0, Qt.AlignHCenter)
        capa.addWidget(self.ruta, 0, Qt.AlignHCenter)

    def poner(self, titulo: str, texto: str, avance: float | None = None, ruta: str = "",
              error: bool = False):
        """avance: 0..1 = avance real; None o < 0 = no se sabe cuánto falta (sin barra)."""
        if error:
            efectos.poner_imagen(self.icono, efectos.mosaico("aviso", tema.ERROR_TEXTO, tema.ERROR_TINTE, 56))
        else:
            efectos.poner_imagen(self.icono, efectos.mosaico(ICONO, tam=56))
        self.titulo.setText(titulo)
        self.texto.setText(texto)
        self.barra.setVisible(avance is not None and avance >= 0)
        if avance is not None and avance >= 0:
            self.barra.setValue(int(avance * 1000))
        self._ruta(ruta)

    def avanzar(self, texto: str, avance: float, ruta: str):
        """Solo cambia los números (sin volver a pintar el icono): llega varias veces por segundo."""
        self.texto.setText(texto)
        if avance >= 0 and self.barra.isVisibleTo(self):
            self.barra.setValue(int(avance * 1000))
        self._ruta(ruta)

    def _ruta(self, ruta: str):
        self.ruta.setText(self.ruta.fontMetrics().elidedText(ruta, Qt.ElideMiddle, 450))
        self.ruta.setToolTip(ruta)
        self.ruta.setVisible(bool(ruta))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.icono.setVisible(self.height() > 230)     # en zonas bajitas solo el texto


# ---------------------------------------------------------------- página
class PaginaEspacio(Pagina):
    def __init__(self):
        super().__init__("Espacio en disco", "Lo que se quita va a la Papelera de reciclaje.",
                         seccion="espacio")
        self.res: espacio.Resultado | None = None
        self.discos: dict[str, espacio.Disco] = {}
        self.analizando = False
        self._cancelar: threading.Event | None = None
        self._protector = None
        self._turno = 0
        self._origen = ""
        self._cargado = False
        self._bajo: bool | None = None
        self._total_viejos = 0

        tarjetas = QVBoxLayout()
        tarjetas.setSpacing(0)            # las tarjetas ya dejan su margen de sombra (16 px visibles)

        # --- tarjeta protagonista: la cifra, la barra del disco y qué analizar
        self.heroe = Tarjeta(relleno=24)
        self.heroe.capa.setSpacing(14)
        arriba = QHBoxLayout()
        arriba.setSpacing(12)
        self.cifra = Cifra("–", "Leyendo discos…", tam=tema.T_CIFRA_XL)
        self.cifra.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.cifra.texto.setMinimumWidth(200)
        arriba.addWidget(self.cifra, 1, Qt.AlignVCenter)
        self.origen = QComboBox()
        self.origen.setMinimumWidth(270)
        self.origen.setMaximumWidth(340)
        self.origen.setAccessibleName("Qué analizar")
        self._poner_origenes([])
        self.origen.activated.connect(self._origen_elegido)
        self.b_analizar = boton("Analizar", principal=True, icono="lupa")
        self.b_analizar.setMinimumWidth(124)
        self.b_analizar.clicked.connect(self._analizar_o_detener)
        self.b_carpeta = boton("Elegir carpeta…", icono="carpeta")
        self.b_carpeta.clicked.connect(self._elegir_carpeta)
        arriba.addWidget(self.origen, 0, Qt.AlignVCenter)
        arriba.addWidget(self.b_analizar, 0, Qt.AlignVCenter)
        arriba.addWidget(self.b_carpeta, 0, Qt.AlignVCenter)
        self.heroe.capa.addLayout(arriba)

        self.zona_barra = QWidget()
        zb = QVBoxLayout(self.zona_barra)
        zb.setContentsMargins(0, 0, 0, 0)
        zb.setSpacing(8)
        self.barra_disco = _BarraDisco()
        zb.addWidget(self.barra_disco)
        leyenda = QHBoxLayout()
        leyenda.setSpacing(12)
        self.leyenda = QLabel("")
        self.leyenda.setObjectName("tenue")
        self.b_viejos = boton("", fantasma=True)
        self.b_viejos.setToolTip(AYUDA_VIEJOS)
        self.b_viejos.clicked.connect(lambda: self.c_viejos.click())
        self.b_viejos.hide()
        leyenda.addWidget(self.leyenda, 1)
        leyenda.addWidget(self.b_viejos)
        zb.addLayout(leyenda)
        self.heroe.capa.addWidget(self.zona_barra)
        tarjetas.addWidget(self.heroe)

        # --- archivo de hibernación: una franja delgada (antes era una tarjeta de Rendimiento)
        self.t_hiber = self._tarjeta_hibernacion()
        tarjetas.addWidget(self.t_hiber)

        # --- tarjeta de contenido: vistas, lista y acciones
        self.contenido = Tarjeta(relleno=16)
        self.contenido.capa.setSpacing(12)
        vistas = QHBoxLayout()
        vistas.setSpacing(8)
        self.c_carpetas = chip("Carpetas")
        self.c_grandes = chip("Archivos grandes")
        self.c_viejos = chip("Grandes y viejos")
        self.c_carpetas.setToolTip("Carpetas ordenadas por tamaño.")
        self.c_grandes.setToolTip(f"Los {espacio.TOP_ARCHIVOS} archivos más grandes.")
        self.c_viejos.setToolTip(AYUDA_VIEJOS)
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
        f.setSpacing(8)
        self.meses = QSpinBox()
        self.meses.setRange(1, 120)
        self.meses.setValue(12)
        self.meses.setSuffix(" meses")
        self.meses.setAccessibleName("Meses sin cambios")
        self.meses.setFixedWidth(108)
        self.minimo = QSpinBox()
        self.minimo.setRange(20, 100000)
        self.minimo.setSingleStep(50)
        self.minimo.setValue(100)
        self.minimo.setSuffix(" MB")
        self.minimo.setAccessibleName("Tamaño mínimo")
        self.minimo.setFixedWidth(108)
        for w in (QLabel("Sin cambios en"), self.meses, QLabel("y de"), self.minimo, QLabel("o más")):
            if isinstance(w, QLabel):
                w.setObjectName("tenue")
            f.addWidget(w)
        for caja in (self.meses, self.minimo):
            # a la altura de los chips (34 px) para que la fila no brinque al cambiar de vista
            caja.setStyleSheet("QSpinBox { min-height: 32px; max-height: 34px; padding-left: 10px; }")
            caja.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.meses.valueChanged.connect(lambda *_: self._llenar_viejos())
        self.minimo.valueChanged.connect(lambda *_: self._llenar_viejos())
        self.filtro.hide()
        vistas.addWidget(self.filtro)
        self.contenido.capa.addLayout(vistas)

        self.pila = QStackedWidget()
        self.inicio = _Vacio(*VACIO_INICIO)
        self.aviso = _Aviso()
        self.arbol = QTreeView()
        self.modelo = _ModeloArbol(self.arbol)
        self.arbol.setModel(self.modelo)
        self.arbol.setIconSize(QSize(TAM_ICONO, TAM_ICONO))
        self.modelo.iconos_llegaron.connect(self.arbol.viewport().update)
        self.arbol.setUniformRowHeights(True)
        self.arbol.setAlternatingRowColors(False)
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
        cab.resizeSection(2, 160)
        cab.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self._estilo_arbol()

        self.t_grandes = self._tabla_archivos()
        self.t_viejos = self._tabla_archivos()
        self.vacio_viejos = _Vacio("Sin archivos grandes y viejos", "")
        caja_viejos = QStackedWidget()
        caja_viejos.addWidget(self.t_viejos)
        caja_viejos.addWidget(self.vacio_viejos)
        self.caja_viejos = caja_viejos
        for w in (self.aviso, self.arbol, self.t_grandes, caja_viejos, self.inicio):
            self.pila.addWidget(w)
        # los estados con búho no deben fijar el alto mínimo de la pila (a 1060x560 el búho se oculta)
        for w in (self.aviso, self.inicio, self.vacio_viejos, caja_viejos):
            w.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Ignored)
        self.pila.setMinimumHeight(130)
        self.contenido.capa.addWidget(self.pila, 1)

        linea = QFrame()
        linea.setObjectName("separador")
        linea.setFixedHeight(1)
        self.contenido.capa.addWidget(linea)
        acciones = QHBoxLayout()
        acciones.setSpacing(10)
        self.resumen = QLabel("")
        self.resumen.setObjectName("tenue")
        self.resumen.setWordWrap(True)
        self.resumen.setMinimumWidth(120)
        self.resumen.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.b_abrir = boton("Abrir en el Explorador", icono="carpeta")
        self.b_abrir.setToolTip("Abre la carpeta, o la carpeta del archivo con el archivo seleccionado.")
        self.b_abrir.clicked.connect(self._abrir)
        self.b_papelera = boton("Mover a la Papelera", peligro=True)
        self.b_papelera.setToolTip(AYUDA_PAPELERA)
        self.b_papelera.clicked.connect(self._a_la_papelera)
        acciones.addWidget(self.resumen, 1)
        acciones.addWidget(self.b_abrir)
        acciones.addWidget(self.b_papelera)
        self.contenido.capa.addLayout(acciones)
        tarjetas.addWidget(self.contenido, 1)

        self.capa.addLayout(tarjetas, 1)
        self.terminar_capa()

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
        # Fusion pinta la zona de la flechita con el Highlight de la paleta: que sea el mismo
        # tinte claro de la fila elegida y no un bloque sólido
        paleta = self.arbol.palette()
        paleta.setColor(QPalette.Highlight, QColor(tema.ACENTO_TINTE))
        paleta.setColor(QPalette.HighlightedText, QColor(tema.TEXTO))
        self.arbol.setPalette(paleta)
        self.arbol.setFrameShape(QFrame.NoFrame)
        # dentro de la tarjeta blanca: sin filo propio; filas de 44 px como el resto de las tablas
        sin_marco(self.arbol)
        self.arbol.setStyleSheet("QTreeView { show-decoration-selected: 1; }"
                                 "QTreeView::item { min-height: 43px; }"
                                 "QTreeView::branch:hover { background: transparent; }")

    def _tabla_archivos(self):
        t = tabla(["Archivo", "Tamaño", "Último cambio", "Carpeta"], estirar=0)
        t.setSelectionMode(QAbstractItemView.ExtendedSelection)
        t.setTextElideMode(Qt.ElideMiddle)
        t.setIconSize(QSize(TAM_ICONO, TAM_ICONO))
        t.setSortingEnabled(True)
        t.setFrameShape(QFrame.NoFrame)
        sin_marco(t)
        cab = t.horizontalHeader()
        cab.setSectionResizeMode(0, QHeaderView.Stretch)
        cab.setSectionResizeMode(1, QHeaderView.Fixed)
        cab.resizeSection(1, 140)
        cab.setSectionResizeMode(3, QHeaderView.Stretch)
        it = t.horizontalHeaderItem(1)
        if it is not None:
            it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        t.setItemDelegateForColumn(1, _Barra(t))
        t.doubleClicked.connect(lambda *_: self._abrir())
        return t

    def _poner_origenes(self, discos: list[espacio.Disco]):
        actual = self._origen       # lo último que eligió el usuario; si nada, el disco de Windows
        self.origen.blockSignals(True)
        self.origen.clear()
        for d in discos:
            i = self.origen.count()
            self.origen.addItem(f"{_nombre_disco(d)}  ·  {_legible(d.libre)} libres", d.raiz)
            self.origen.setItemData(i, f"{_legible(d.libre)} libres de {_legible(d.total)}", Qt.ToolTipRole)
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

    # ------------------------------------------------------------ alto de la ventana
    def showEvent(self, e):
        super().showEvent(e)
        self._acomodar_alto()
        if not self._cargado:
            self._cargado = True
            self._leer_discos()
        if not self._hiber_ocupado:      # al volver a la página, el dato al día
            self._leer_hibernacion()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._acomodar_alto()

    def eventFilter(self, obj, e):
        if obj is self.parentWidget() and e.type() == QEvent.Resize:
            self._acomodar_alto()
        return super().eventFilter(obj, e)

    def _acomodar_alto(self):
        """En ventanas bajas se compacta la tarjeta de arriba (cifra más chica, sin la barra del
        disco). Se mira el alto del visor, no el de la página, que crece hasta su mínimo."""
        padre = self.parentWidget()
        if padre is not None and not getattr(self, "_mirando_padre", False):
            self._mirando_padre = True
            padre.installEventFilter(self)
        bajo = (padre.height() if padre is not None else self.height()) < ALTO_BAJO
        if bajo == self._bajo:
            return
        self._bajo = bajo
        tam = tema.T_CIFRA_M if bajo else tema.T_CIFRA_XL
        self.cifra.valor.setFont(tema.fuente(tam, 600, -0.5 if bajo else -1.5))
        self.cifra.layout().setSpacing(0 if bajo else 4)
        self.heroe.relleno(14 if bajo else 24)
        self.contenido.relleno(10 if bajo else 16)
        self.contenido.capa.setSpacing(8 if bajo else 12)
        self.zona_barra.setVisible(not bajo)
        self._relleno_hiber(bajo)
        self.layout().setContentsMargins(24, 2 if bajo else 6, 24, 6 if bajo else 16)

    # ------------------------------------------------------------ discos
    def _leer_discos(self):
        en_fondo(lambda _: espacio.discos(), self._discos_leidos, lambda t: self._sin_discos())

    def _sin_discos(self):
        if self.res is None and not self.analizando:
            self.cifra.poner("–", "No se pudieron leer los discos.")

    def _discos_leidos(self, lista: list[espacio.Disco]):
        self.discos = {d.raiz.lower(): d for d in lista}
        self._poner_origenes(lista)
        self._datos_disco()

    def _disco_de(self, ruta: str) -> espacio.Disco | None:
        return self.discos.get(os.path.splitdrive(ruta)[0].lower() + "\\") if ruta else None

    def _datos_disco(self):
        """Barra y leyenda del disco donde está lo que se analiza; antes de analizar, también la
        cifra grande (lo libre)."""
        ruta = self._origen or self.origen.currentData() or ""
        d = self._disco_de(ruta if ruta != ELEGIR else "")
        if d is None:
            return
        usado = d.usado / d.total if d.total else 0
        poco = d.libre < 0.10 * d.total
        self.barra_disco.poner(usado, tema.AVISO if poco else tema.ACENTO)
        # antes de analizar la cifra grande ya dice lo libre del disco: la leyenda solo dice lo usado
        repetida = self.res is None and not self.analizando
        aviso = " · poco espacio libre" if poco else ""
        self.leyenda.setText(f"{_legible(d.usado)} usados ({usado * 100:.0f} %){aviso}" if repetida else
                             f"{_nombre_disco(d)}: {_legible(d.usado)} de {_legible(d.total)} usados "
                             f"({usado * 100:.0f} %){aviso}")
        self.leyenda.setStyleSheet(f"color: {tema.AMBAR};" if poco else "")
        self.barra_disco.setToolTip(f"{_legible(d.libre)} libres en {_nombre_disco(d)}.")
        if repetida:
            self.cifra.poner(_legible(d.libre), f"libres en {_nombre_disco(d)} de {_legible(d.total)}",
                             color=tema.AMBAR if poco else "")

    # ------------------------------------------------------------ elegir qué analizar
    def _origen_elegido(self, _i: int):
        if self.origen.currentData() == ELEGIR:
            self._elegir_carpeta()
        elif not self.analizando:
            self._datos_disco()

    def _elegir_carpeta(self):
        inicio = self._origen if self._origen and os.path.isdir(self._origen) else os.environ.get("USERPROFILE", "")
        ruta = QFileDialog.getExistingDirectory(self, "Carpeta para analizar", inicio)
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
        self.aviso.poner("Analizando…", "", avance=0 if usado else None, ruta=ruta)
        self.cifra.poner("0 B", f"contados en {ruta}", color="")
        self.b_viejos.hide()
        # el avance va en la zona de contenido: el pie no lo repite
        self.libre("")
        self.filtro.hide()
        self._botones()

        def avanzar(dato):
            if turno != self._turno:
                return
            texto = (f"{_numero(dato['archivos'])} archivos · {_numero(dato['carpetas'])} carpetas · "
                     f"{_legible(dato['bytes'])}")
            frac = min(0.99, dato["bytes"] / usado) if usado else -1
            self.aviso.avanzar(texto, frac, dato["actual"])
            pct = f" · {frac * 100:.0f} %" if frac >= 0 else ""
            self.cifra.poner(_legible(dato["bytes"]), f"contados en {ruta}{pct}")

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
        self.aviso.poner("No se pudo analizar", "", error=True)
        self.pila.setCurrentWidget(self.aviso)
        if self.res is not None:
            self._cabecera()            # vuelve la cifra del análisis anterior
        else:
            self._datos_disco()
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
        nota = f"{_numero(res.archivos)} archivos en {res.segundos:.1f} s".replace(".", ",")
        if res.cancelado:
            nota = "Análisis detenido, cifras parciales · " + nota
        self.libre(nota)
        if res.raiz.archivos == 0 and not res.raiz.hijos:
            if res.raiz.sin_acceso:
                self.inicio.poner("Sin permiso para leerla", "Windows no permite leer esta carpeta.")
            else:
                self.inicio.poner("Carpeta vacía", f"{_legible(res.en_nube)} solo en la nube (OneDrive)."
                                  if res.en_nube else "")
            self.pila.setCurrentWidget(self.inicio)
        else:
            self._ver(self._vista())
        self._botones()

    def _cabecera(self):
        """La cifra protagonista y el resumen después de analizar (antes iban en la cabecera)."""
        res = self.res
        if res is None:
            return
        nombre = res.raiz.ruta
        d = self._disco_de(nombre)
        if d is not None and len(nombre.rstrip("\\")) == 2:
            nombre = _nombre_disco(d)
        self.cifra.poner(_legible(res.raiz.tamano),
                         f"en {nombre} · {_numero(res.archivos)} archivos"
                         + (" · parcial" if res.cancelado else ""), color="")
        self.cifra.setToolTip(f"{res.raiz.ruta}\n{_numero(res.archivos)} archivos en "
                              f"{_numero(res.carpetas)} carpetas")
        self._datos_disco()
        self._boton_viejos()
        partes, ayuda = [], []
        if res.sin_acceso:
            partes.append(f"{_numero(res.sin_acceso)} carpetas que Windows no deja leer.")
        if res.en_nube:
            partes.append(f"{_legible(res.en_nube)} de OneDrive solo en la nube (no ocupan disco).")
        if d is not None and len(res.raiz.ruta.rstrip("\\")) == 2 and res.raiz.tamano > d.usado * 1.05:
            partes.append("Suma más que lo usado del disco: algunos archivos de Windows se cuentan dos veces.")
            ayuda.append("Windows tiene archivos que aparecen en dos carpetas a la vez y ocupan una sola "
                         "vez (enlaces duros, como WinSxS y System32).")
        self.resumen.setText(" ".join(partes))
        self.resumen.setToolTip("\n".join(ayuda))

    def _boton_viejos(self):
        total = self._total_viejos if self.res is not None and not self.analizando else 0
        self.b_viejos.setText(f"{_legible(total)} en archivos grandes y viejos  →")
        self.b_viejos.setVisible(bool(total))

    def _mostrar_inicio(self):
        self.pila.setCurrentWidget(self.inicio)
        self.resumen.setText("")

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
        iconos = []
        for a in archivos[:MAX_FILAS]:
            f = t.rowCount()
            t.insertRow(f)
            motivo = motivo_de(a.ruta)
            consejo = a.ruta + (f"\n\nProtegido: {motivo}" if motivo else "")
            nombre = celda(a.nombre, tooltip=consejo, color=tema.SECUNDARIO if motivo else "")
            nombre.setData(Qt.UserRole, a.ruta)
            nombre.setData(MOTIVO, motivo)
            t.setItem(f, 0, nombre)
            iconos.append((nombre, a.ruta))
            tam = celda(_legible(a.tamano), orden=a.tamano, derecha=True)
            tam.setData(FRACCION, a.tamano / mayor)
            t.setItem(f, 1, tam)
            t.setItem(f, 2, celda(_hace(a.modificado), orden=a.modificado, tooltip=_fecha(a.modificado)))
            t.setItem(f, 3, celda(a.carpeta, tooltip=a.carpeta))
        t.setSortingEnabled(True)
        t.sortItems(1, Qt.DescendingOrder)       # de mayor a menor
        # después de llenar: el icono viaja con su celda al reordenar y llega sin frenar la lista
        pedir_iconos_archivos(iconos)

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
            self.vacio_viejos.poner(
                "Sin archivos grandes y viejos",
                f"Ninguno de {self.minimo.value()} MB o más sin cambios en {self.meses.value()} meses.")
            self.caja_viejos.setCurrentWidget(self.vacio_viejos)
            self._total_viejos = 0
        self._texto_viejos()
        self._boton_viejos()
        self._botones()

    def _texto_viejos(self):
        """El total va en el chip solo fuera de su vista: con el filtro al lado no cabe a 1060 px
        (las etiquetas del filtro se encimaban con los números)."""
        total = self._total_viejos if self.res is not None else 0
        con_total = total and not self.filtro.isVisibleTo(self)
        self.c_viejos.setText(f"Grandes y viejos · {_legible(total)}" if con_total else "Grandes y viejos")
        self.c_viejos.setToolTip(AYUDA_VIEJOS + (f"\nCon este filtro: {_legible(total)}." if total else ""))

    # ------------------------------------------------------------ selección
    def _motivo(self, ruta: str, nodo: espacio.Nodo | None) -> str:
        """Por qué no se puede mandar a la Papelera ("" si se puede)."""
        if nodo is not None and nodo.sueltos:
            return "Son varios archivos. Se eligen uno por uno en «Archivos grandes»."
        if nodo is not None and nodo.padre is None:
            return "Es la carpeta analizada. Para quitarla, analiza la carpeta que la contiene."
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
            motivos[0] if elegidos and not se_puede else AYUDA_PAPELERA)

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
            informar(self, "Protegido", f"{os.path.basename(r) or r}\n\n{motivo}")
            return
        total = sum(t for _, t, _ in libres)
        lineas = [f"• {os.path.basename(r) or r}  ({_legible(t)}{', carpeta completa' if n else ''})"
                  for r, t, n in libres[:8]]
        if len(libres) > 8:
            lineas.append(f"• y {len(libres) - 8} más")
        texto = ("\n".join(lineas) +
                 f"\n\nTotal: {_legible(total)}. Se puede recuperar mientras no se vacíe la Papelera. "
                 "Si un programa usa estos archivos, puede dejar de funcionar.")
        fotos = sum(1 for r, _, n in libres if n is None and es_foto_o_video(r))
        if fotos:
            texto += (f"\n\n{'Hay 1 foto o video' if fotos == 1 else f'Hay {fotos} fotos o videos'} en "
                      "la lista. Revisa que no sean personales antes de seguir.")
        if bloqueados:
            texto += (f"\n\n{len(bloqueados)} se dejan como están porque son de Windows, de "
                      "programas o carpetas principales.")
        if not preguntar(self, "Mover a la Papelera", texto, si="Mover a la Papelera",
                         no="Cancelar", peligro=True):
            return
        rutas = [r for r, _, _ in libres]
        self.b_papelera.setEnabled(False)
        self.b_analizar.setEnabled(False)
        self.ocupado("Moviendo a la Papelera…")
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
                 ocupado="Mover a la Papelera")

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
        if libre is not None:
            d = self._disco_de(self.res.raiz.ruta) if self.res else None
            if d is not None:
                d.libre = libre
        if fuera:
            self._llenar_grandes()
            self._llenar_viejos()
            self._cabecera()
        elif libre is not None:
            self._datos_disco()
        self.libre(f"{_legible(quitado)} movidos a la Papelera." if fuera else "")
        self._botones()
        avisos = []
        if resultado.sin_papelera:
            nombres = "\n".join(f"• {r}" for r in resultado.sin_papelera[:6])
            avisos.append("No se movieron: Windows los borraría sin pasar por la Papelera (unidad "
                          "sin Papelera o archivo demasiado grande).\n" + nombres +
                          "\n\nPara borrarlos, usa el Explorador.")
        faltan = [r for r, _, _ in libres if r not in idos and r not in resultado.sin_papelera]
        if faltan and not resultado.ok:
            avisos.append("Windows no pudo moverlos; puede que estén abiertos en otro programa. Ciérralo y "
                          "vuelve a intentar:\n"
                          + "\n".join(f"• {r}" for r in faltan[:6]))
        if avisos:
            informar(self, "Mover a la Papelera", "\n\n".join(avisos))

    # ------------------------------------------------------------ archivo de hibernación
    def _tarjeta_hibernacion(self) -> Tarjeta:
        """Franja de una línea: tamaño y estado de hiberfil.sys, con Reducir / Desactivar / Activar
        (powercfg /h). Cada botón pregunta antes de cambiar nada."""
        self.hiber: ren.Hibernacion | None = None
        self._hiber_ocupado = False
        self._dato_hiber: tuple[str, str, str] | None = None     # valor, color, ayuda
        tarjeta = Tarjeta(relleno=14)
        c = tarjeta.capa
        c.setSpacing(8)
        fila = QHBoxLayout()
        fila.setSpacing(12)
        fila.addWidget(MosaicoIcono("luna", "espacio", 32), 0, Qt.AlignVCenter)
        textos = QVBoxLayout()
        textos.setSpacing(0)
        titulo = QLabel("Archivo de hibernación")
        titulo.setObjectName("fuerte")
        titulo.setToolTip("hiberfil.sys: Windows guarda ahí lo que tienes abierto al hibernar.")
        textos.addWidget(titulo)
        # «Completa · C:\hiberfil.sys»: estado y ruta, debajo del título
        self.h_estado = QLabel("Leyendo…")
        self.h_estado.setObjectName("tenue")
        self.h_estado.setMinimumWidth(10)
        self.h_estado.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        textos.addWidget(self.h_estado)
        fila.addLayout(textos, 1)
        self.h_cifra = QLabel("…")
        self.h_cifra.setFont(tema.fuente(tema.T_CIFRA_S, 600, -0.5))
        self.h_cifra.setAccessibleName("Tamaño del archivo de hibernación")
        fila.addWidget(self.h_cifra, 0, Qt.AlignVCenter)
        fila.addSpacing(8)
        self.h_botones = {           # en este orden; cada estado muestra dos (acciones_hibernacion)
            "encender": boton("Activar"),          # secundario: aqui se viene a liberar espacio
            "reducir": boton("Reducir", principal=True),
            "completo": boton("Volver a completa"),
            "apagar": boton("Desactivar hibernación", peligro=True),
        }
        for accion, b in self.h_botones.items():
            b.hide()
            b.clicked.connect(lambda _=False, a=accion: self._cambiar_hibernacion(a))
            fila.addWidget(b, 0, Qt.AlignVCenter)
        self.h_reintentar = boton("Reintentar", icono="recargar")
        self.h_reintentar.hide()
        self.h_reintentar.clicked.connect(self._leer_hibernacion)
        fila.addWidget(self.h_reintentar, 0, Qt.AlignVCenter)
        c.addLayout(fila)
        # aviso de batería: franja ámbar suave (#aviso) con letra de aviso
        self.h_aviso_caja = QFrame()
        self.h_aviso_caja.setObjectName("aviso")
        caja = QHBoxLayout(self.h_aviso_caja)
        caja.setContentsMargins(12, 6, 12, 6)
        caja.setSpacing(8)
        ico = QLabel()
        efectos.poner_imagen(ico, efectos.icono_pixmap("aviso", tema.AVISO_TEXTO, 16))
        caja.addWidget(ico, 0, Qt.AlignVCenter)
        self.h_aviso = QLabel("")
        self.h_aviso.setWordWrap(True)
        self.h_aviso.setFont(tema.fuente(tema.T_CAPTION))
        self.h_aviso.setStyleSheet(f"color: {tema.AVISO_TEXTO}; background: transparent;")
        caja.addWidget(self.h_aviso, 1)
        self.h_aviso_caja.hide()
        c.addWidget(self.h_aviso_caja)
        self.t_hiber = tarjeta
        self._relleno_hiber(False)
        return tarjeta

    def _relleno_hiber(self, bajo: bool) -> None:
        """Franja delgada: poco relleno arriba y abajo, y a los lados el mismo de la tarjeta de
        arriba, para que el icono quede alineado con la cifra."""
        izq, arr, der, ab = tema.SOMBRA_MARGEN
        v, h = (6, 14) if bajo else (12, 24)
        self.t_hiber.capa.setContentsMargins(izq + h, arr + v, der + h, ab + v)

    def _leer_hibernacion(self):
        self._hiber_ocupado = True
        self.h_reintentar.hide()
        if self.hiber is None:
            self._poner_cifra_hiber("…", "")
            self.h_estado.setText("Leyendo…")
            self.h_estado.setToolTip("")

        def fin(h):
            self._hiber_ocupado = False
            self._pintar_hibernacion(h)

        def mal(t):
            self._hiber_ocupado = False
            self.hiber = None
            self.h_estado.setText("No se pudo leer el estado de la hibernación.")
            self.h_estado.setToolTip(t.splitlines()[0][:200] if t else "")
            self.h_aviso_caja.hide()
            for b in self.h_botones.values():
                b.hide()
            self.h_reintentar.show()
            self._dato_hiber = ("—", tema.SECUNDARIO, t[:300])
            self._poner_dato_hiber()

        en_fondo(lambda _: ren.hibernacion(), fin, mal)

    def _pintar_hibernacion(self, h: ren.Hibernacion):
        self.hiber = h
        ram = ren.memoria().total
        completo, reducido = _legible(int(ram * 0.4)), _legible(int(ram * 0.2))
        self.h_estado.setToolTip("")
        if h.encendida:
            self.h_estado.setText(f"{h.texto} · {h.ruta}")
            self.h_estado.setToolTip(f"{h.texto} · {h.ruta}")
            dato = _legible(h.tamano) if h.tamano else h.texto
            color = tema.TEXTO
        else:
            self.h_estado.setText("Sin archivo en el disco")
            dato, color = "Desactivada", tema.SECUNDARIO
        # lo que hace cada botón va en su tooltip
        ayudas = {
            "encender": f"Ocupa cerca de {completo}. Vuelven «Hibernar» y el Inicio rápido.",
            "reducir": (f"Queda en cerca de {reducido}. Se conserva el Inicio rápido; «Hibernar» "
                        "desaparece del menú de apagado." if h.encendida else
                        f"Ocupa cerca de {reducido}. Solo Inicio rápido, sin «Hibernar»."),
            "completo": f"Ocupa cerca de {completo}. «Hibernar» vuelve al menú de apagado.",
            "apagar": ("Borra el archivo. Se pierden «Hibernar» y el Inicio rápido; la PC tarda "
                       "un poco más en encender."),
        }
        aviso = ""
        if h.bateria and (not h.encendida or h.tipo == "reducido"):
            aviso = ("Esta PC tiene batería. Sin «Hibernar», si la batería se agota en suspensión "
                     "se pierde lo no guardado.")
        self.h_aviso.setText(aviso)
        self.h_aviso_caja.setVisible(bool(aviso))
        self.h_reintentar.hide()
        admin = sistema.es_admin()
        acciones = ren.acciones_hibernacion(h)
        for accion, b in self.h_botones.items():
            b.setVisible(accion in acciones)
            b.setEnabled(admin)
            b.setToolTip(ayudas[accion] + ("" if admin else
                                           "\nUsa «Reabrir como administrador», arriba a la derecha."))
        # apagada, «Activar» es el principal y «Activar reducida» queda normal
        reducir = self.h_botones["reducir"]
        reducir.setText("Reducir" if h.encendida else "Activar reducida")
        reducir.setProperty("principal", h.encendida)
        reducir.style().unpolish(reducir)
        reducir.style().polish(reducir)
        self._dato_hiber = (dato, color, "Windows guarda aquí lo que tienes abierto al hibernar y "
                            "lo usa para encender más rápido.\n"
                            f"Archivo de hibernación (hiberfil.sys): {h.texto.lower()}"
                            + (f", {_legible(h.tamano)}" if h.tamano else "")
                            + (". Inicio rápido activo." if h.inicio_rapido else "."))
        self._poner_dato_hiber()

    def _poner_cifra_hiber(self, valor: str, color: str):
        self.h_cifra.setText(valor)
        self.h_cifra.setStyleSheet(f"color: {color};" if color and color != tema.TEXTO else "")

    def _poner_dato_hiber(self):
        """La cifra de la franja: lo que ocupa hiberfil.sys, o «Desactivada»."""
        if self._dato_hiber is None:
            return
        valor, color, ayuda = self._dato_hiber
        self._poner_cifra_hiber(valor, color)
        self.h_cifra.setToolTip(ayuda)

    def _texto_confirmar(self, accion: str, h: ren.Hibernacion) -> tuple[str, str, str, bool]:
        """(título, texto, botón, peligro) de la pregunta antes de cambiar la hibernación."""
        ram = ren.memoria().total
        actual = _legible(h.tamano) if h.tamano else "su tamaño actual"
        completo, reducido = _legible(int(ram * 0.4)), _legible(int(ram * 0.2))
        bateria = ("\n\nEsta PC tiene batería. Sin «Hibernar», si la batería se agota en "
                   "suspensión se pierde lo no guardado." if h.bateria else "")
        if accion == "apagar":
            return ("Desactivar hibernación",
                    f"Se borra {h.ruta} ({actual}) y se desactivan la hibernación y el Inicio rápido: "
                    "la PC tardará un poco más en encender." + bateria
                    + "\n\nSe puede deshacer con «Activar».",
                    "Desactivar", True)
        if accion == "reducir" and h.encendida:
            return ("Reducir el archivo de hibernación",
                    f"El archivo baja de {actual} a cerca de {reducido}. Se conserva el Inicio "
                    "rápido, pero «Hibernar» desaparece del menú de apagado." + bateria
                    + "\n\nSe puede deshacer con «Volver a completa».",
                    "Reducir", False)
        if accion == "reducir":
            return ("Activar hibernación reducida",
                    f"Se crea {h.ruta} en tamaño reducido (cerca de {reducido}). Vuelve el Inicio "
                    "rápido, pero no «Hibernar».", "Activar", False)
        if accion == "completo":
            return ("Volver a completa",
                    f"El archivo vuelve a su tamaño completo (cerca de {completo}) y «Hibernar» "
                    "vuelve al menú de apagado.", "Volver a completa", False)
        return ("Activar hibernación",
                f"Se crea otra vez {h.ruta} (cerca de {completo}) y vuelven la hibernación y el "
                "Inicio rápido.", "Activar", False)

    def _cambiar_hibernacion(self, accion: str):
        h = self.hiber
        if h is None or self._hiber_ocupado:
            return
        if not sistema.es_admin():
            informar(self, "Hibernación", "Para cambiar la hibernación hacen falta permisos de administrador. "
                     "Usa «Reabrir como administrador», arriba a la derecha.", error=True)
            return
        titulo, texto, si, peligro = self._texto_confirmar(accion, h)
        if not preguntar(self, titulo, texto, si=si, peligro=peligro):
            return
        self._hiber_ocupado = True
        for b in self.h_botones.values():
            b.setEnabled(False)
        self.ocupado("Cambiando la hibernación…")

        def fin(nuevo):
            self._hiber_ocupado = False
            self._pintar_hibernacion(nuevo)
            texto = f"Hibernación: {nuevo.texto.lower()}."
            if h.tamano > nuevo.tamano:
                texto += f" {_legible(h.tamano - nuevo.tamano)} liberados."
            self.libre(texto)
            self._leer_discos()          # lo libre del disco cambió: la cifra y la barra al día

        def mal(t):
            self._hiber_ocupado = False
            self.mostrar_fallo(t)
            self._leer_hibernacion()

        en_fondo(lambda _: ren.cambiar_hibernacion(accion), fin, mal, ocupado="Hibernación")
