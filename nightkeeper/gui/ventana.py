from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QPoint, QSize, Qt, QTimer
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import (QApplication, QButtonGroup, QFrame, QHBoxLayout, QLabel,
                               QMainWindow, QMenu, QPushButton, QStackedWidget, QSystemTrayIcon,
                               QVBoxLayout, QWidget)

from ..core import desinstalador as des
from ..core import sistema
from . import efectos, tema
from .comunes import en_fondo
from .pagina_actualizar import PaginaActualizar
from .pagina_desinstalador import PaginaDesinstalador
from .pagina_drivers import PaginaDrivers
from .pagina_herramientas import PaginaHerramientas
from .pagina_inicio import PaginaInicio
from .pagina_limpieza import PaginaLimpieza
from .pagina_panel import PaginaPanel
from .pagina_privacidad import PaginaPrivacidad
from .pagina_rendimiento import PaginaRendimiento

BORDE_REDIMENSION = 6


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
        self.b_version = QPushButton("")
        self.b_version.setObjectName("botonVersion")
        self.b_version.setCursor(Qt.PointingHandCursor)
        self.b_version.hide()
        c.addWidget(self.b_version)
        c.addSpacing(8)
        self.b_min = self._boton("minimizar", "botonVentana", ventana.showMinimized)
        self.b_max = self._boton("maximizar", "botonVentana", self.alternar)
        self.b_cerrar = self._boton("cerrar", "botonCerrar", ventana.close)
        for b in (self.b_min, self.b_max, self.b_cerrar):
            c.addWidget(b)

    def _boton(self, ico: str, nombre: str, accion) -> QPushButton:
        b = QPushButton()
        b.setObjectName(nombre)
        b.setIcon(efectos.icono(ico, tema.SUAVE, 16))
        b.setIconSize(QSize(14, 14))
        b.setFixedHeight(40)
        b.clicked.connect(accion)
        return b

    def alternar(self):
        if self.ventana.isMaximized():
            self.ventana.showNormal()
        else:
            self.ventana.showMaximized()
        self.actualizar()

    def actualizar(self):
        self.b_max.setIcon(efectos.icono("restaurar" if self.ventana.isMaximized() else "maximizar",
                                         tema.SUAVE, 16))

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


class VentanaPrincipal(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("NightkeeperPC")
        self.setWindowIcon(icono())
        self.setWindowFlag(Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.resize(1280, 800)
        self.setMinimumSize(1060, 660)
        self.salir_de_verdad = False

        raiz = Raiz(self)
        raiz.setObjectName("raiz")
        self.raiz = raiz
        capa = QHBoxLayout(raiz)
        capa.setContentsMargins(1, 1, 1, 1)
        capa.setSpacing(0)

        # ---------------- barra lateral
        lateral = QFrame()
        lateral.setObjectName("lateral")
        lateral.setFixedWidth(236)
        lc = QVBoxLayout(lateral)
        lc.setContentsMargins(16, 20, 16, 16)
        lc.setSpacing(5)
        marca = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(efectos.pintar_logo(36))
        textos = QVBoxLayout()
        textos.setSpacing(0)
        n = QLabel("NightkeeperPC")
        n.setObjectName("marca")
        s = QLabel("MANTENIMIENTO")
        s.setObjectName("marcaSub")
        textos.addWidget(n)
        textos.addWidget(s)
        marca.addWidget(logo)
        marca.addSpacing(6)
        marca.addLayout(textos, 1)
        lc.addLayout(marca)
        lc.addSpacing(24)

        self.rendimiento = PaginaRendimiento()
        self.desinstalador = PaginaDesinstalador()
        self.panel = PaginaPanel()
        self.pilas = QStackedWidget()
        self.paginas = [("Panel", "panel", self.panel),
                        ("Limpieza", "limpieza", PaginaLimpieza()),
                        ("Rendimiento", "rendimiento", self.rendimiento),
                        ("Desinstalador", "desinstalador", self.desinstalador),
                        ("Actualizar programas", "actualizar", PaginaActualizar()),
                        ("Drivers", "drivers", PaginaDrivers()),
                        ("Inicio de Windows", "inicio", PaginaInicio()),
                        ("Privacidad", "privacidad", PaginaPrivacidad()),
                        ("Herramientas", "herramientas", PaginaHerramientas())]
        grupo = QButtonGroup(self)
        self.botones: list[QPushButton] = []
        for i, (nombre, ico, pagina) in enumerate(self.paginas):
            self.pilas.addWidget(pagina)
            b = QPushButton("  " + nombre)
            b.setObjectName("nav")
            b.setCheckable(True)
            b.setProperty("seccion", ico)
            b.setIcon(efectos.icono_doble(ico, color=tema.seccion(ico)[0]))
            b.setIconSize(QSize(20, 20))
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=i: self.pilas.setCurrentIndex(k))
            grupo.addButton(b)
            lc.addWidget(b)
            self.botones.append(b)
        self.botones[0].setChecked(True)
        self.pilas.currentChanged.connect(self._color_de_seccion)
        lc.addStretch(1)
        if not sistema.es_admin():
            aviso = QLabel("Sin permisos de administrador: algunas funciones están desactivadas. "
                           "Ciérralo y ábrelo otra vez aceptando el aviso de Windows.")
            aviso.setObjectName("avisoAdmin")
            aviso.setWordWrap(True)
            lc.addWidget(aviso)
        nota = QLabel('Respaldos y bitácoras en<br><a href="#" style="color:#22D3EE; '
                      'text-decoration:none">Documentos\\NightkeeperPC</a>')
        nota.setObjectName("notaLateral")
        nota.setToolTip(str(sistema.carpeta_datos()))
        nota.linkActivated.connect(lambda _: sistema.abrir_en_explorador(sistema.carpeta_datos()))
        lc.addWidget(nota)
        capa.addWidget(lateral)

        # ---------------- contenido
        derecha = QVBoxLayout()
        derecha.setContentsMargins(0, 0, 0, 0)
        derecha.setSpacing(0)
        self.barra = BarraTitulo(self)
        derecha.addWidget(self.barra)
        derecha.addWidget(self.pilas, 1)
        capa.addLayout(derecha, 1)
        self.setCentralWidget(raiz)

        self.panel.ir_a.connect(self.ir_a_nombre)
        self._bandeja()
        self._vigilar_instalaciones()
        self.version_nueva: dict | None = None
        self.barra.b_version.clicked.connect(self._actualizar_app)
        QTimer.singleShot(8000, self._revisar_version)

    # ------------------------------------------------------------ ventana
    def showEvent(self, e):
        super().showEvent(e)
        if not getattr(self, "_vidrio_listo", False):
            self._vidrio_listo = True
            self.raiz.vidrio = efectos.aplicar_vidrio(int(self.winId()))
            self.raiz.update()

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == e.Type.WindowStateChange:
            self.barra.actualizar()

    def _color_de_seccion(self, indice: int) -> None:
        """El fondo toma los colores de la seccion abierta."""
        c1, c2, _ = tema.seccion(self.paginas[indice][1])
        self.raiz.poner_acento(c1, c2)

    def ir_a(self, indice: int) -> None:
        self.botones[indice].setChecked(True)
        self.pilas.setCurrentIndex(indice)

    def ir_a_nombre(self, nombre: str) -> None:
        for i, (n, _, _) in enumerate(self.paginas):
            if n == nombre:
                self.ir_a(i)

    # ------------------------------------------------------------ icono junto al reloj
    def _bandeja(self):
        self.bandeja = QSystemTrayIcon(icono(), self)
        self.bandeja.setToolTip("NightkeeperPC")
        menu = QMenu()
        menu.addAction("Abrir NightkeeperPC", self.mostrar)
        menu.addAction("Liberar RAM ahora", lambda: self.rendimiento.liberar())
        perfiles = menu.addMenu("Perfil")
        for p in self.rendimiento.cfg["perfiles"]:
            a = QAction(p.nombre, perfiles)
            a.triggered.connect(lambda _=False, k=p.clave: self.rendimiento.activar(k))
            perfiles.addAction(a)
        menu.addSeparator()
        menu.addAction("Salir", self.salir)
        self.bandeja.setContextMenu(menu)
        self.bandeja.activated.connect(
            lambda motivo: self.mostrar() if motivo in (QSystemTrayIcon.Trigger,
                                                        QSystemTrayIcon.DoubleClick) else None)
        self.bandeja.messageClicked.connect(self._abrir_desinstalador)
        self.bandeja.show()

    def _abrir_desinstalador(self):
        self.mostrar()
        self.ir_a_nombre("Desinstalador")
        self.desinstalador.cargar()

    # ------------------------------------------------------------ aviso de instalaciones nuevas
    def _vigilar_instalaciones(self):
        self._conocidos: dict[str, str] | None = None
        self._vigia = QTimer(self)
        self._vigia.timeout.connect(self._revisar_instalaciones)
        self._vigia.start(60_000)
        self._revisar_instalaciones()

    def _revisar_instalaciones(self):
        def trabajo(_):
            return {p.clave.lower(): p.nombre for p in des.listar_programas()}

        def listo(actuales: dict[str, str]):
            if self._conocidos is not None:
                nuevos = [n for k, n in actuales.items() if k not in self._conocidos]
                monitoreando = self.desinstalador.foto_antes is not None
                if nuevos and not monitoreando and self.rendimiento.ch_vigilar.isChecked():
                    texto = ", ".join(nuevos[:3]) + (" y más" if len(nuevos) > 3 else "")
                    self.bandeja.showMessage(
                        "Se instaló un programa nuevo", f"{texto}. Si no lo instalaste tú, ábrelo en "
                        "el Desinstalador para quitarlo.", QSystemTrayIcon.Information, 8000)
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
                self.barra.b_version.setText(f"  NightkeeperPC {datos['version']} disponible  ")
                self.barra.b_version.setToolTip("Bajar e instalar la versión nueva.")
                self.barra.b_version.show()

        en_fondo(lambda _: version_nueva.revisar(), listo, lambda _: None)   # sin internet: nada

    def _actualizar_app(self):
        from ..core import version_nueva
        from .comunes import preguntar
        d = self.version_nueva
        if not d:
            return
        notas = (d.get("notas") or "").strip()
        texto = (f"Hay NightkeeperPC {d['version']} (tienes la {version_nueva.__version__}).\n\n"
                 + (notas[:900] + "\n\n" if notas else "")
                 + "Se baja el instalador desde GitHub y se abre; NightkeeperPC se cierra para "
                 "actualizarse. Tu configuración se queda igual.")
        if not preguntar(self, "Versión nueva", texto, si="Actualizar"):
            return
        if not version_nueva.se_puede_verificar(d):
            # sin SHA-256 de GitHub no se ejecuta nada bajado: se abre la página del release
            from .comunes import informar
            pagina = d.get("pagina") or ""
            if not pagina.startswith("https://github.com/HolyTech09/NightkeeperPC/"):
                pagina = "https://github.com/HolyTech09/NightkeeperPC/releases/latest"
            informar(self, "Versión nueva", "No se pudo revisar el instalador de forma automática. "
                     "Se abre la página de GitHub para que lo bajes tú.")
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
            self.barra.b_version.setText(f"  NightkeeperPC {d['version']} disponible  ")
            from .comunes import informar
            informar(self, "Versión nueva", t, error=True)

        en_fondo(lambda avisar: version_nueva.bajar(d, avisar), listo, fallo,
                 lambda t: self.barra.b_version.setText(f"  {t}  "))

    def salir(self):
        self.salir_de_verdad = True
        self.close()
        QApplication.quit()

    def closeEvent(self, e):
        if (not self.salir_de_verdad and QSystemTrayIcon.isSystemTrayAvailable()
                and (self.rendimiento.ch_auto.isChecked() or self.rendimiento.ch_vigilar.isChecked())):
            e.ignore()
            self.hide()
            self.bandeja.showMessage("NightkeeperPC sigue junto al reloj",
                                     "Sigue cuidando tu PC. Para cerrarlo del todo: clic derecho en "
                                     "este icono → Salir.", QSystemTrayIcon.Information, 4000)
            return
        self.bandeja.hide()
        e.accept()
        QApplication.quit()
