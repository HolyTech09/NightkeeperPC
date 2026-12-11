from __future__ import annotations

import sys
from datetime import datetime, timedelta
from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, QSize, Qt, QTimer
from PySide6.QtGui import QAction, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QButtonGroup, QFrame, QHBoxLayout, QLabel,
                               QMainWindow, QMenu, QPushButton, QScrollArea, QStackedWidget,
                               QSystemTrayIcon, QVBoxLayout, QWidget)

from ..core import sistema
from . import efectos, modo, tema
from .comunes import en_fondo, preguntar, tareas_ocupadas, teclado
from .pagina_panel import PaginaPanel

# (titulo, clave). Al abrir solo se crea el Panel; las demas se importan y se crean una por una
# despues del primer pintado (ver VentanaPrincipal._crear_siguiente), o en el momento si alguien
# las pide antes: la ventana aparece sin esperar a las 11 paginas.
SECCIONES = [("Panel", "panel"), ("Limpieza", "limpieza"), ("Espacio en disco", "espacio"),
             ("Rendimiento", "rendimiento"), ("Desinstalador", "desinstalador"),
             ("Actualizar programas", "actualizar"), ("Drivers", "drivers"),
             ("Inicio de Windows", "inicio"), ("Privacidad", "privacidad"),
             ("Herramientas", "herramientas"), ("Mi equipo", "equipo")]
# rendimiento primero: arranca la vigilancia y la liberacion automatica de RAM
ORDEN_DE_CREACION = ["rendimiento"] + [c for _, c in SECCIONES if c != "rendimiento"]


def clase_de_pagina(clave: str) -> type[QWidget]:
    """Importa la pagina recien cuando hace falta. Imports escritos tal cual (no importlib) para
    que PyInstaller y Nuitka los vean y metan esos modulos en el .exe."""
    if clave == "panel":
        return PaginaPanel
    if clave == "limpieza":
        from .pagina_limpieza import PaginaLimpieza
        return PaginaLimpieza
    if clave == "espacio":
        from .pagina_espacio import PaginaEspacio
        return PaginaEspacio
    if clave == "rendimiento":
        from .pagina_rendimiento import PaginaRendimiento
        return PaginaRendimiento
    if clave == "desinstalador":
        from .pagina_desinstalador import PaginaDesinstalador
        return PaginaDesinstalador
    if clave == "actualizar":
        from .pagina_actualizar import PaginaActualizar
        return PaginaActualizar
    if clave == "drivers":
        from .pagina_drivers import PaginaDrivers
        return PaginaDrivers
    if clave == "inicio":
        from .pagina_inicio import PaginaInicio
        return PaginaInicio
    if clave == "privacidad":
        from .pagina_privacidad import PaginaPrivacidad
        return PaginaPrivacidad
    if clave == "herramientas":
        from .pagina_herramientas import PaginaHerramientas
        return PaginaHerramientas
    if clave == "equipo":
        from .pagina_equipo import PaginaEquipo
        return PaginaEquipo
    raise KeyError(clave)

BORDE_REDIMENSION = 6
# 1366x768 al 125 % deja unos 1092x566 utiles (sin la barra de tareas): la ventana minima cabe ahi
MINIMO = (1060, 560)
INACTIVO_MAX = 120          # segundos sin tocar la PC: despues no se avisa (nadie lo veria)


def atajo(indice: int) -> str:
    """Tecla del atajo Ctrl+N de la seccion `indice`: 1..9, luego 0; las demas no tienen."""
    return str(indice + 1) if indice < 9 else "0" if indice == 9 else ""


def aviso_de_corrida(c: dict | None, avisada: str, ahora: datetime) -> tuple[str, str, str] | None:
    """(tipo, titulo, texto) del aviso de bandeja para la ultima corrida automatica, o None.
    Solo una vez por corrida (`avisada` = su «inicio»), solo si tuvo problemas y si es de las
    ultimas 24 horas. tipo: «disco» si un disco empeoro; si no, «informe»."""
    from ..core import informe
    if (not c or c.get("pospuesta") or c.get("en_curso") or not c.get("inicio")
            or c["inicio"] == avisada):         # en curso: se avisa al terminar, con todo
        return None
    try:
        inicio = datetime.fromisoformat(c["inicio"])
    except (TypeError, ValueError):
        return None
    if not timedelta(0) <= ahora - inicio <= timedelta(hours=24):
        return None
    problemas = informe.problemas(c)
    if not problemas:
        return None
    extra = f" (y {len(problemas) - 1} más)" if len(problemas) > 1 else ""
    texto = problemas[0][:160].rstrip(".") + extra + ". Clic para ver el informe."
    if c.get("discos"):
        return "disco", "Aviso de disco", texto
    return "informe", "Mantenimiento automático con problemas", texto


class Bandeja(QSystemTrayIcon):
    """Icono junto al reloj que recuerda de que fue el ultimo aviso, para que al hacerle clic se
    abra la pagina que toca. Las paginas que llaman showMessage directo usan `siguiente`."""

    def __init__(self, ico: QIcon, padre):
        super().__init__(ico, padre)
        self.tipo = ""            # del aviso que se ve ahora
        self.siguiente = ""       # tipo para el proximo showMessage

    def avisar(self, tipo: str, titulo: str, texto: str, ms: int = 8000) -> None:
        self.siguiente = tipo
        self.showMessage(titulo, texto, QSystemTrayIcon.Information, ms)

    def showMessage(self, *args):
        self.tipo, self.siguiente = self.siguiente, ""
        super().showMessage(*args)


class Desplazable(QScrollArea):
    """La pagina se desplaza a lo alto, solo cuando la ventana es mas baja que su minimo; a lo ancho
    se acomoda como antes. (Con setWidgetResizable la pagina tomaria su alto *preferido* y las
    tablas dejarian de encogerse: siempre habria barra.)"""

    def __init__(self, pagina: QWidget | None = None):
        super().__init__()
        self.setObjectName("paginaDesplazable")      # fondo transparente: ver tema._qss
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        if pagina is not None:
            self.poner(pagina)

    def poner(self, pagina: QWidget) -> None:
        self.setWidget(pagina)
        pagina.installEventFilter(self)

    def _acomodar(self):
        pagina = self.widget()
        if pagina is None:             # pagina que aun no se crea (ver VentanaPrincipal._crear)
            return
        ancho = self.viewport().width()
        capa = pagina.layout()
        minimo = capa.totalMinimumHeightForWidth(ancho) if capa else pagina.minimumSizeHint().height()
        alto = max(self.viewport().height(), minimo, pagina.minimumHeight())
        if pagina.size() != QSize(ancho, alto):
            pagina.resize(ancho, alto)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._acomodar()

    def eventFilter(self, obj, e):
        if obj is self.widget() and e.type() == QEvent.LayoutRequest:
            QTimer.singleShot(0, self._acomodar)
        return super().eventFilter(obj, e)


def icono() -> QIcon:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    return QIcon(str(base / "recursos" / "nightkeeper.ico"))


class BarraTitulo(QWidget):
    """Barra de titulo propia: se arrastra para mover y tiene los tres botones de Windows."""

    def __init__(self, ventana: QMainWindow):
        super().__init__()
        self.ventana = ventana
        self.setObjectName("barraTitulo")
        self.setFixedHeight(40)
        c = QHBoxLayout(self)
        c.setContentsMargins(0, 0, 0, 0)
        c.setSpacing(0)
        c.addStretch(1)
        if not sistema.es_admin():
            aviso = QLabel("Sin permisos de administrador")
            aviso.setObjectName("avisoAdmin")
            aviso.setToolTip("Algunas funciones están desactivadas. Para usarlas, cierra NightkeeperPC "
                            "y ábrelo con clic derecho > Ejecutar como administrador.")
            c.addWidget(aviso, 0, Qt.AlignVCenter)
            c.addSpacing(8)
        self.b_datos = QPushButton(" Respaldos y bitácoras")
        self.b_datos.setObjectName("botonBarra")
        self.b_datos.setIcon(efectos.icono("carpeta", tema.SECUNDARIO, 16))
        self.b_datos.setCursor(Qt.PointingHandCursor)
        self.b_datos.setFocusPolicy(Qt.TabFocus)
        self.b_datos.setToolTip(f"Copias de seguridad e historial de NightkeeperPC:\n{sistema.carpeta_datos()}"
                                f"\nCopias de los drivers: {sistema.carpeta_respaldos_pesados(crear=False)}")
        self.b_datos.clicked.connect(lambda: sistema.abrir_en_explorador(sistema.carpeta_datos()))
        c.addWidget(self.b_datos, 0, Qt.AlignVCenter)
        c.addSpacing(2)
        self.b_tema = QPushButton()
        self.b_tema.setObjectName("botonTema")
        self.b_tema.setCursor(Qt.PointingHandCursor)
        self.b_tema.setFocusPolicy(Qt.TabFocus)
        self.b_tema.setIconSize(QSize(16, 16))
        menu = QMenu(self.b_tema)
        self.acciones_tema: dict[str, QAction] = {}
        for clave in modo.PREFERENCIAS:
            a = menu.addAction(modo.NOMBRES[clave])
            a.setCheckable(True)
            a.triggered.connect(lambda _=False, k=clave: modo.poner(k))
            self.acciones_tema[clave] = a
        self.b_tema.setMenu(menu)
        c.addWidget(self.b_tema, 0, Qt.AlignVCenter)
        c.addSpacing(6)
        self.mostrar_tema(modo.preferencia())
        modo.aviso.cambiado.connect(lambda pref, _m: self.mostrar_tema(pref))
        self.b_version = QPushButton("")
        self.b_version.setObjectName("botonVersion")
        self.b_version.setCursor(Qt.PointingHandCursor)
        self.b_version.hide()
        c.addWidget(self.b_version)
        c.addSpacing(8)
        self.b_min = self._boton("minimizar", "botonVentana", ventana.showMinimized, "Minimizar")
        self.b_max = self._boton("maximizar", "botonVentana", self.alternar, "Maximizar")
        self.b_cerrar = self._boton("cerrar", "botonCerrar", ventana.close, "Cerrar")
        for b in (self.b_min, self.b_max, self.b_cerrar):
            c.addWidget(b)

    def mostrar_tema(self, pref: str) -> None:
        """Icono y tooltip del selector de tema: sol, luna o medio circulo (automatico)."""
        try:
            self.b_tema.setIcon(efectos.icono(modo.ICONOS.get(pref, "tema_auto"), tema.SECUNDARIO, 16))
        except RuntimeError:          # la barra ya no existe
            return
        texto = f"Tema: {modo.NOMBRES.get(pref, modo.NOMBRES['auto'])}"
        self.b_tema.setToolTip(texto)
        self.b_tema.setAccessibleName(texto)
        for clave, a in self.acciones_tema.items():
            a.setChecked(clave == pref)

    def _boton(self, ico: str, nombre: str, accion, texto: str) -> QPushButton:
        b = QPushButton()
        b.setObjectName(nombre)
        b.setToolTip(texto)
        b.setAccessibleName(texto)
        b.setFocusPolicy(Qt.NoFocus)          # como en Windows: con el teclado se usa Alt+F4 o Win+flechas
        b.setIcon(efectos.icono(ico, tema.SUAVE, 16))
        if nombre == "botonCerrar":          # icono blanco sobre el rojo de Windows al pasar el raton
            b.installEventFilter(self)
        b.setIconSize(QSize(14, 14))
        b.setFixedHeight(40)
        b.clicked.connect(accion)
        return b

    def eventFilter(self, obj, e):
        if obj is self.b_cerrar and e.type() in (QEvent.Enter, QEvent.Leave):
            obj.setIcon(efectos.icono("cerrar", tema.SOBRE_CERRAR if e.type() == QEvent.Enter else tema.SUAVE, 16))
        return super().eventFilter(obj, e)

    def alternar(self):
        if self.ventana.isMaximized():
            self.ventana.showNormal()
        else:
            self.ventana.showMaximized()
        self.actualizar()

    def actualizar(self):
        maxima = self.ventana.isMaximized()
        self.b_max.setIcon(efectos.icono("restaurar" if maxima else "maximizar", tema.SUAVE, 16))
        self.ventana.raiz.update()
        self.b_max.setToolTip("Restaurar" if maxima else "Maximizar")
        self.b_max.setAccessibleName(self.b_max.toolTip())

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.ventana.windowHandle().startSystemMove()

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.alternar()


class Raiz(efectos.Fondo):
    """Fondo de toda la ventana. Sus orillas sirven para cambiar el tamano."""

    def __init__(self, ventana: QMainWindow):
        super().__init__()
        self.ventana = ventana
        self.setMouseTracking(True)
        self.setContentsMargins(1, 1, 1, 1)

    def paintEvent(self, e):
        super().paintEvent(e)
        if not self.ventana.isMaximized():       # filo fino para que la ventana no se pierda en el fondo
            from PySide6.QtGui import QColor, QPainter
            p = QPainter(self)
            p.setPen(QColor(tema.BORDE))
            p.drawRect(self.rect().adjusted(0, 0, -1, -1))

    def _orillas(self, pos: QPoint) -> Qt.Edges:
        if self.ventana.isMaximized():
            return Qt.Edges()
        b, r = BORDE_REDIMENSION, self.rect()
        e = Qt.Edges()
        if pos.x() <= b:
            e |= Qt.LeftEdge
        if pos.x() >= r.width() - b:
            e |= Qt.RightEdge
        if pos.y() <= b:
            e |= Qt.TopEdge
        if pos.y() >= r.height() - b:
            e |= Qt.BottomEdge
        return e

    def mouseMoveEvent(self, e):
        o = self._orillas(e.position().toPoint())
        cursores = {Qt.LeftEdge | Qt.TopEdge: Qt.SizeFDiagCursor, Qt.RightEdge | Qt.BottomEdge: Qt.SizeFDiagCursor,
                    Qt.RightEdge | Qt.TopEdge: Qt.SizeBDiagCursor, Qt.LeftEdge | Qt.BottomEdge: Qt.SizeBDiagCursor}
        if o in cursores:
            self.setCursor(cursores[o])
        elif o & (Qt.LeftEdge | Qt.RightEdge):
            self.setCursor(Qt.SizeHorCursor)
        elif o & (Qt.TopEdge | Qt.BottomEdge):
            self.setCursor(Qt.SizeVerCursor)
        else:
            self.unsetCursor()

    def mousePressEvent(self, e):
        o = self._orillas(e.position().toPoint())
        if e.button() == Qt.LeftButton and o:
            self.ventana.windowHandle().startSystemResize(o)


class Riel(QFrame):
    """Riel de navegacion de 88 px: el logo arriba y un boton de 48x48 (radio 14) por seccion.
    Marcado = tinte del acento con el icono del acento; cada boton dice su nombre en el tooltip y se
    alcanza con Tab. En ventanas bajas los botones se achican (hasta 40 px) y, si aun asi no caben,
    el riel se desplaza con la rueda (y solo, al llegar con Tab a uno que no se ve)."""
    ANCHO = 88

    def __init__(self):
        super().__init__()
        self.setObjectName("lateral")
        self.setFixedWidth(self.ANCHO)
        c = QVBoxLayout(self)
        c.setContentsMargins(0, 18, 0, 12)
        c.setSpacing(0)
        self.logo = QLabel()
        self.logo.setPixmap(efectos.pintar_logo(40))
        self.logo.setFixedSize(40, 40)
        self.logo.setToolTip("NightkeeperPC")
        c.addWidget(self.logo, 0, Qt.AlignHCenter)
        self.hueco_logo = c.itemAt(c.count() - 1)
        c.addSpacing(14)
        self.desplazar = QScrollArea()
        self.desplazar.setObjectName("rielDesplazable")
        self.desplazar.setFrameShape(QFrame.NoFrame)
        self.desplazar.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.desplazar.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.desplazar.setWidgetResizable(True)
        self.desplazar.setFocusPolicy(Qt.NoFocus)
        interior = QWidget()
        interior.setObjectName("rielInterior")
        interior.setAttribute(Qt.WA_TranslucentBackground)
        self.lista = QVBoxLayout(interior)
        self.lista.setContentsMargins(0, 2, 0, 2)
        self.lista.setSpacing(6)
        self.lista.addStretch(1)
        self.desplazar.setWidget(interior)
        self.desplazar.viewport().setAutoFillBackground(False)
        interior.setAutoFillBackground(False)
        interior.setStyleSheet("QWidget#rielInterior { background: transparent; }")
        c.addWidget(self.desplazar, 1)
        self.botones: list[QPushButton] = []
        # el alto util es el del visor: si cambia sin que cambie el riel (p. ej. al volver a aplicar
        # la hoja de estilo al cambiar de tema) los botones se vuelven a medir
        self.desplazar.viewport().installEventFilter(self)
        tema.al_cambiar(self._tema_cambiado)

    def _tema_cambiado(self):
        """La hoja de estilo nueva repule los botones y su «min-height: 0» pisa el tamaño fijo."""
        self._acomodar()
        QTimer.singleShot(0, self._acomodar)

    def agregar(self, b: QPushButton) -> None:
        b.setFixedSize(48, 48)
        b.installEventFilter(self)
        self.lista.insertWidget(self.lista.count() - 1, b, 0, Qt.AlignHCenter)
        self.botones.append(b)

    def eventFilter(self, obj, e):
        if e.type() == QEvent.FocusIn and obj in self.botones:
            self.desplazar.ensureWidgetVisible(obj, 0, 8)
        elif e.type() == QEvent.Resize and obj is self.desplazar.viewport():
            self._acomodar()
        return super().eventFilter(obj, e)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._acomodar()

    def _acomodar(self):
        n = len(self.botones)
        if not n:
            return
        alto = self.desplazar.viewport().height() - 4
        # 48 px y 6 de separacion si cabe; si no, se achica la separacion y luego el boton
        esp, lado = 6, 48
        while n * lado + (n - 1) * esp > alto and esp > 2:
            esp -= 1
        while n * lado + (n - 1) * esp > alto and lado > 40:
            lado -= 1
        self.lista.setSpacing(esp)
        for b in self.botones:
            if b.minimumSize() != QSize(lado, lado) or b.maximumSize() != QSize(lado, lado):
                b.setFixedSize(lado, lado)
                b.setIconSize(QSize(22 if lado >= 44 else 20, 22 if lado >= 44 else 20))


class VentanaPrincipal(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("NightkeeperPC")
        self.setWindowIcon(icono())
        self.setWindowFlag(Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.resize(1280, 800)
        self.setMinimumSize(*MINIMO)
        self.salir_de_verdad = False

        raiz = Raiz(self)
        raiz.setObjectName("raiz")
        self.raiz = raiz
        # Arranque: con la hoja de estilo de la app, cada vez que un widget cambia de padre Qt le
        # vuelve a aplicar el estilo a el y a todo lo que lleva dentro. Por eso el esqueleto
        # (raiz, lateral, pilas) entra a la ventana primero y cada pagina se cuelga una sola vez.
        self.setCentralWidget(raiz)
        capa = QHBoxLayout(raiz)
        capa.setContentsMargins(1, 1, 1, 1)
        capa.setSpacing(0)

        # ---------------- riel de iconos (88 px)
        lateral = Riel()
        self.lateral = lateral
        capa.addWidget(lateral)

        # ---------------- contenido
        derecha = QVBoxLayout()
        derecha.setContentsMargins(0, 0, 0, 0)
        derecha.setSpacing(0)
        self.barra = BarraTitulo(self)
        derecha.addWidget(self.barra)
        self.pilas = QStackedWidget()
        derecha.addWidget(self.pilas, 1)
        capa.addLayout(derecha, 1)

        # (titulo, clave, pagina o None si aun no se crea): ver SECCIONES y _pagina
        self.paginas: list[tuple[str, str, QWidget | None]] = []
        self._cajas: list[Desplazable] = []
        self._todas_creadas = False
        self._pintada = False
        grupo = QButtonGroup(self)
        self.botones: list[QPushButton] = []
        for i, (nombre, ico) in enumerate(SECCIONES):
            caja = Desplazable()
            self.pilas.addWidget(caja)
            self._cajas.append(caja)
            self.paginas.append((nombre, ico, None))
            b = teclado(QPushButton())
            b.setObjectName("nav")
            tecla = atajo(i)
            b.setToolTip(f"{nombre} (Ctrl+{tecla})" if tecla else nombre)
            b.setAccessibleName(nombre)
            b.setCheckable(True)
            b.setProperty("seccion", ico)
            b.setIcon(efectos.icono_doble(ico))
            b.setIconSize(QSize(22, 22))
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=i: self.ir_a(k))
            grupo.addButton(b)
            lateral.agregar(b)
            self.botones.append(b)
            if tecla:
                QShortcut(QKeySequence(f"Ctrl+{tecla}"), self, lambda k=i: self.ir_a(k))
        self._crear(0)
        self.botones[0].setChecked(True)
        # sin esto, al abrir Qt le da el foco al primer boton del menu y su borde de foco (el del
        # teclado) se queda pintado junto a la seccion elegida aunque solo se use el raton
        raiz.setFocusPolicy(Qt.ClickFocus)
        raiz.setFocus(Qt.OtherFocusReason)

        self._bandeja()
        self._vigilar_instalaciones()
        self.version_nueva: dict | None = None
        self.barra.b_version.clicked.connect(self._actualizar_app)
        QTimer.singleShot(8000, self._revisar_version)

    # ------------------------------------------------------------ paginas
    panel = property(lambda self: self._pagina("panel"))
    espacio = property(lambda self: self._pagina("espacio"))
    rendimiento = property(lambda self: self._pagina("rendimiento"))
    desinstalador = property(lambda self: self._pagina("desinstalador"))
    herramientas = property(lambda self: self._pagina("herramientas"))

    def _pagina(self, clave: str) -> QWidget:
        """La pagina `clave` de SECCIONES; si aun no existe, se crea ahora."""
        for i, (_, c) in enumerate(SECCIONES):
            if c == clave:
                return self._crear(i)
        raise KeyError(clave)

    def _crear(self, indice: int) -> QWidget:
        nombre, clave, pagina = self.paginas[indice]
        if pagina is not None:
            return pagina
        pagina = clase_de_pagina(clave)()
        self.paginas[indice] = (nombre, clave, pagina)
        self._cajas[indice].poner(pagina)     # la caja ya esta en la ventana: un solo repulido
        if clave in ("panel", "herramientas"):
            pagina.ir_a.connect(self.ir_a_nombre)
        if clave == "rendimiento" and hasattr(self, "_menu_perfiles"):
            self._llenar_perfiles(pagina)
        return pagina

    def _crear_siguiente(self) -> None:
        """Crea la siguiente pagina pendiente y deja que la ventana respire entre una y otra."""
        for clave in ORDEN_DE_CREACION:
            i = next(k for k, (_, c) in enumerate(SECCIONES) if c == clave)
            if self.paginas[i][2] is None:
                self._crear(i)
                QTimer.singleShot(0, self._crear_siguiente)
                return
        self._todas_creadas = True
        self._revisar_instalaciones()

    def paintEvent(self, e):
        super().paintEvent(e)
        if not self._pintada:            # ya se ve la ventana: ahora si, el resto de las paginas
            self._pintada = True
            QTimer.singleShot(0, self._crear_siguiente)

    # ------------------------------------------------------------ ventana
    def showEvent(self, e):
        super().showEvent(e)
        if not getattr(self, "_marco_listo", False):
            self._marco_listo = True
            self.raiz.clara = efectos.ventana_clara(int(self.winId()))
            self.raiz.update()

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == e.Type.WindowStateChange:
            self.barra.actualizar()

    def ir_a(self, indice: int) -> None:
        self._crear(indice)
        self.botones[indice].setChecked(True)
        self.pilas.setCurrentIndex(indice)

    def ir_a_nombre(self, nombre: str) -> None:
        """Nombre de una pagina, o «Salud de los discos» / «Puntos de restauración» (Herramientas,
        en esa tarjeta)."""
        if nombre == "Salud de los discos":
            self.ir_a_salud()
            return
        if nombre == "Puntos de restauración":
            self.ir_a_nombre("Herramientas")
            self.herramientas.ir_a_restauracion()
            return
        for i, (n, _, _) in enumerate(self.paginas):
            if n == nombre:
                self.ir_a(i)

    def ir_a_salud(self) -> None:
        self.ir_a_nombre("Herramientas")
        self.herramientas.ir_a_salud()

    # ------------------------------------------------------------ icono junto al reloj
    def _bandeja(self):
        self.bandeja = Bandeja(icono(), self)
        self.bandeja.setToolTip("NightkeeperPC")
        menu = QMenu()
        menu.addAction("Abrir NightkeeperPC", self.mostrar)
        # Rendimiento avisa el resultado en un globo si la ventana esta oculta; al pulsarlo, a Rendimiento
        menu.addAction("Liberar memoria", lambda: self._desde_bandeja(self.rendimiento.liberar))
        self._menu_perfiles = menu.addMenu("Perfil de rendimiento")     # se llena al crear Rendimiento
        if (rendimiento := dict((c, p) for _, c, p in self.paginas)["rendimiento"]) is not None:
            self._llenar_perfiles(rendimiento)
        menu.addSeparator()
        menu.addAction("Salir", self.salir)
        self.bandeja.setContextMenu(menu)
        self.bandeja.activated.connect(
            lambda motivo: self.mostrar() if motivo in (QSystemTrayIcon.Trigger,
                                                        QSystemTrayIcon.DoubleClick) else None)
        self.bandeja.messageClicked.connect(self._aviso_pulsado)
        self.bandeja.show()

    def _llenar_perfiles(self, rendimiento) -> None:
        for p in rendimiento.cfg["perfiles"]:
            a = QAction(p.nombre, self._menu_perfiles)
            a.triggered.connect(lambda _=False, k=p.clave:
                                self._desde_bandeja(lambda: self.rendimiento.activar(k)))
            self._menu_perfiles.addAction(a)

    def _desde_bandeja(self, accion) -> None:
        self.bandeja.siguiente = "rendimiento"
        accion()

    def _aviso_pulsado(self):
        """Abre la pagina de la que habla el aviso (el de «sigue junto al reloj» solo abre la ventana)."""
        tipo = self.bandeja.tipo
        self.mostrar()
        if tipo == "instalacion":
            self.ir_a_nombre("Desinstalador")
            self.desinstalador.cargar()
        elif tipo == "rendimiento":
            self.ir_a_nombre("Rendimiento")
        elif tipo == "disco":
            self.ir_a_salud()
        elif tipo == "informe":
            from .dialogos import DialogoInformes
            self.ir_a_nombre("Panel")
            DialogoInformes(self.panel).exec()

    # ------------------------------------------------------------ aviso del mantenimiento automatico
    def _revisar_informe(self):
        """Si la ultima corrida automatica tuvo problemas, un globo (una vez, con alguien frente a la PC)."""
        try:
            from ..core import informe
            c = informe.ultima()
            aviso = aviso_de_corrida(c, self._corrida_avisada, datetime.now())
        except Exception:     # noqa: BLE001
            return
        if aviso is None or sistema.segundos_inactivo() > INACTIVO_MAX:
            return
        self._corrida_avisada = c["inicio"]
        tipo, titulo, texto = aviso
        self.bandeja.avisar(tipo, titulo, texto, 10000)

    # ------------------------------------------------------------ aviso de instalaciones nuevas
    def _vigilar_instalaciones(self):
        self._conocidos: dict[str, str] | None = None
        self._corrida_avisada = ""
        self._vigia = QTimer(self)
        self._vigia.timeout.connect(self._revisar_instalaciones)
        self._vigia.timeout.connect(self._revisar_informe)
        self._vigia.start(60_000)
        # la primera lectura (la de referencia) espera a que esten todas las paginas: ver _crear_siguiente
        QTimer.singleShot(15_000, self._revisar_informe)

    def _revisar_instalaciones(self):
        def trabajo(_):
            from ..core import desinstalador as des      # aqui: no hace falta para abrir la ventana
            return {p.clave.lower(): p.nombre for p in des.listar_programas()}

        def listo(actuales: dict[str, str]):
            if self._conocidos is not None:
                nuevos = [n for k, n in actuales.items() if k not in self._conocidos]
                monitoreando = self.desinstalador.foto_antes is not None
                if nuevos and not monitoreando and self.rendimiento.ch_vigilar.isChecked():
                    texto = ", ".join(nuevos[:3]) + (" y más" if len(nuevos) > 3 else "")
                    self.bandeja.avisar(
                        "instalacion", "Programas nuevos instalados" if len(nuevos) > 1
                        else "Programa nuevo instalado", f"{texto}. Clic para abrir el Desinstalador.")
            self._conocidos = actuales

        en_fondo(trabajo, listo, lambda _: None)

    def mostrar(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    # ------------------------------------------------------------ version nueva
    def _revisar_version(self):
        from ..core import version_nueva

        def listo(datos):
            self.version_nueva = datos
            if datos:
                self.barra.b_version.setText(f"  Versión {datos['version']} disponible  ")
                self.barra.b_version.setToolTip("Descargar e instalar")
                self.barra.b_version.show()

        en_fondo(lambda _: version_nueva.revisar(), listo, lambda _: None)   # sin internet: nada

    def _actualizar_app(self):
        from ..core import version_nueva
        from .comunes import preguntar
        d = self.version_nueva
        if not d:
            return
        notas = (d.get("notas") or "").strip()
        texto = (f"Versión instalada: {version_nueva.__version__}. Nueva: {d['version']}.\n\n"
                 + (notas[:900] + "\n\n" if notas else "")
                 + "NightkeeperPC se cierra para instalar la versión nueva (se descarga de GitHub). "
                 "Tus ajustes se conservan.")
        if not preguntar(self, "Versión nueva", texto, si="Actualizar"):
            return
        if not version_nueva.se_puede_verificar(d):
            # sin SHA-256 de GitHub no se ejecuta nada bajado: se abre la página del release
            from .comunes import informar
            pagina = d.get("pagina") or ""
            if not pagina.startswith("https://github.com/HolyTech09/NightkeeperPC/"):
                pagina = "https://github.com/HolyTech09/NightkeeperPC/releases/latest"
            informar(self, "Versión nueva", "No se pudo comprobar que el instalador sea el original. "
                     "Se abre la página de descarga en GitHub para bajarlo a mano.")
            import webbrowser
            webbrowser.open(pagina)
            return
        self.barra.b_version.setEnabled(False)

        def listo(ruta):
            import subprocess
            subprocess.Popen([str(ruta)], close_fds=True)
            self.salir()

        def fallo(t):
            self.barra.b_version.setEnabled(True)
            self.barra.b_version.setText(f"  Versión {d['version']} disponible  ")
            from .comunes import informar
            informar(self, "Versión nueva", t, error=True)

        en_fondo(lambda avisar: version_nueva.bajar(d, avisar), listo, fallo,
                 lambda t: self.barra.b_version.setText(f"  {t}  "))

    def _confirmar_salida(self) -> bool:
        """Si hay algo a medias (instalar drivers, desinstalar…), pregunta antes de cerrar."""
        tareas = tareas_ocupadas()
        if not tareas:
            return True
        self.mostrar()
        return preguntar(self, "Tarea en curso",
                         f"En curso: {', '.join(tareas)}.\n\nSi sales ahora, quedará a medias y puede que haya que "
                         "repetirla.",
                         si="Salir", no="Esperar", peligro=True)

    def salir(self):
        if not self._confirmar_salida():
            return
        self.salir_de_verdad = True
        self.close()
        QApplication.quit()

    def closeEvent(self, e):
        if (not self.salir_de_verdad and QSystemTrayIcon.isSystemTrayAvailable()
                and (self.rendimiento.ch_auto.isChecked() or self.rendimiento.ch_vigilar.isChecked())):
            e.ignore()
            self.hide()
            self.bandeja.avisar("cierre", "NightkeeperPC sigue en segundo plano",
                                "Sigue junto al reloj. Para cerrarlo: clic derecho en su icono > Salir.", 4000)
            return
        if not self.salir_de_verdad and not self._confirmar_salida():
            e.ignore()
            return
        self.salir_de_verdad = True
        self.bandeja.hide()
        e.accept()
        QApplication.quit()
