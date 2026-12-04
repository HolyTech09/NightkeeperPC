from __future__ import annotations

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QScrollArea, QSizePolicy, QSpinBox,
                               QVBoxLayout, QWidget)

from ..core import rendimiento as ren
from ..core import sistema
from . import efectos, tema
from .comunes import Pagina, boton, en_fondo, informar, preguntar

# icono y frase corta de cada perfil (la descripcion completa queda en el tooltip)
_ICONO_PERFIL = {"normal": "escudo", "trabajo": "panel", "gamer": "cohete"}
_FRASE_PERFIL = {"normal": "Todo como estaba", "trabajo": "Sin distracciones de juegos",
                 "gamer": "Cierra Teams y OneDrive"}   # corta: cabe a 1060 px
# colores apagados para el mosaico de los perfiles que no estan activos
_GRIS1, _GRIS2 = "#94A3B8", "#475569"


def _tarjeta() -> tuple[QFrame, QVBoxLayout]:
    f = QFrame()
    f.setObjectName("tarjeta")
    c = QVBoxLayout(f)
    c.setContentsMargins(18, 14, 18, 14)
    c.setSpacing(10)
    return f, c


def _seccion(texto: str) -> QLabel:
    l = QLabel(texto)
    l.setObjectName("seccion")
    return l


def _etiqueta(texto: str) -> QLabel:
    l = QLabel(texto)
    l.setObjectName("campoPerfil")
    return l


def _hoja(c1: str, c2: str, sobre: str) -> str:
    """Estilos propios de la pagina: tarjetas de perfil y etiquetas del formulario."""
    return f"""
QPushButton#perfilCarta {{
    background: {tema.VIDRIO}; border: 1px solid {tema.BORDE_VIDRIO_FUERTE}; border-radius: 16px;
    padding: 0; min-height: 72px;
}}
QPushButton#perfilCarta:hover {{ background: {tema.VIDRIO_ALTO}; border-color: {tema.rgba(c1, 0.55)}; }}
QPushButton#perfilCarta:checked {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {tema.rgba(c1, 0.26)},
        stop:1 {tema.rgba(c2, 0.12)});
    border: 2px solid {c1};
}}
QPushButton#perfilCarta:disabled {{ background: rgba(255,255,255,0.02); }}
QLabel#perfilNombre {{ font-family: "{tema.familia_titulos()}"; font-size: 15px; font-weight: 700;
    color: {tema.TEXTO}; background: transparent; }}
QLabel#perfilFrase {{ font-size: 12px; color: {tema.TENUE}; background: transparent; }}
QLabel#perfilInsignia {{ background: {c1}; color: {sobre}; border-radius: 8px;
    font-size: 10px; font-weight: 800; padding: 2px 8px; }}
QLabel#campoPerfil {{ color: {tema.SUAVE}; }}
QScrollArea#cuerpo, QWidget#cuerpoInterior {{ background: transparent; border: none; }}
"""


class PaginaRendimiento(Pagina):
    perfil_cambiado = Signal(str)
    auto_cambiado = Signal(bool)

    def __init__(self):
        super().__init__("Rendimiento",
                         "Libera memoria RAM y cambia la PC entre los perfiles Normal, Trabajo y Gamer.", seccion="rendimiento")
        self.cfg = ren.cargar_config()
        self.trabajando = False
        self.c1, self.c2, self.sobre = tema.seccion("rendimiento")
        self.setStyleSheet(_hoja(self.c1, self.c2, self.sobre))

        # todo lo de abajo de la cabecera va en un area con desplazamiento (ventana chica)
        cuerpo = QScrollArea()
        cuerpo.setObjectName("cuerpo")
        cuerpo.setWidgetResizable(True)
        cuerpo.setFrameShape(QFrame.NoFrame)
        cuerpo.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        interior = QWidget()
        interior.setObjectName("cuerpoInterior")
        capa = QVBoxLayout(interior)
        capa.setContentsMargins(0, 0, 0, 0)
        capa.setSpacing(12)
        cuerpo.setWidget(interior)
        cuerpo.viewport().setAutoFillBackground(False)

        # ---------------- memoria
        tarjeta, c = _tarjeta()
        fila = QHBoxLayout()
        fila.setSpacing(20)
        # colores neutros: el ambar de la seccion es el mismo del aviso y no se notaria
        self.barra = efectos.Medidor(120, 10, colores=(tema.ACENTO, tema.AZUL))
        fila.addWidget(self.barra, 0, Qt.AlignVCenter)
        der = QVBoxLayout()
        der.setSpacing(7)
        der.addWidget(_seccion("MEMORIA RAM"))
        self.texto_ram = QLabel("")
        self.texto_ram.setObjectName("total")
        der.addWidget(self.texto_ram)
        auto = QHBoxLayout()
        auto.setSpacing(8)
        self.ch_auto = QCheckBox("Liberar automáticamente al pasar de")
        self.ch_auto.setToolTip("Libera la RAM sola cuando el uso pase de este límite "
                                "(como mucho cada 2 minutos).")
        self.limite = QSpinBox()
        self.limite.setRange(50, 95)
        self.limite.setSuffix(" %")
        self.limite.setFixedWidth(92)
        self.limite.setValue(int(self.cfg["auto_ram"].get("limite", 80)))
        self.ch_auto.setChecked(bool(self.cfg["auto_ram"].get("activo")))
        auto.addWidget(self.ch_auto)
        auto.addWidget(self.limite)
        auto.addStretch(1)
        der.addLayout(auto)
        self.ch_vigilar = QCheckBox("Avisarme cuando se instale un programa nuevo")
        self.ch_vigilar.setChecked(bool(self.cfg.get("vigilar", True)))
        der.addWidget(self.ch_vigilar)
        nota = QLabel("Con cualquiera de las dos, al cerrar la ventana NightkeeperPC sigue junto al reloj.")
        nota.setObjectName("tenue")
        nota.setWordWrap(True)
        der.addWidget(nota)
        fila.addLayout(der, 1)
        self.b_ram = boton("Liberar RAM ahora", principal=True)
        self.b_ram.setIcon(efectos.icono("memoria", self.sobre, 18))
        self.b_ram.setIconSize(QSize(18, 18))
        self.b_ram.setMinimumWidth(176)
        efectos.brillo(self.b_ram, self.c2, 30, 0.45)
        fila.addWidget(self.b_ram, 0, Qt.AlignVCenter)
        c.addLayout(fila)
        capa.addWidget(tarjeta)

        # ---------------- perfiles
        tarjeta, c = _tarjeta()
        c.addWidget(_seccion("PERFILES"))
        botones = QHBoxLayout()
        botones.setSpacing(12)
        self.b_perfiles = {}
        self._partes = {}           # clave -> (mosaico, insignia)
        for p in self.cfg["perfiles"]:
            b = QPushButton()
            b.setObjectName("perfilCarta")
            b.setCursor(Qt.PointingHandCursor)
            b.setCheckable(True)
            b.setMinimumHeight(72)
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            b.setToolTip(p.descripcion)
            dentro = QHBoxLayout(b)
            dentro.setContentsMargins(14, 10, 12, 10)
            dentro.setSpacing(12)
            ico = QLabel()
            ico.setFixedSize(46, 46)
            textos = QVBoxLayout()
            textos.setSpacing(2)
            nombre = QLabel(p.nombre)
            nombre.setObjectName("perfilNombre")
            frase = QLabel(_FRASE_PERFIL.get(p.clave, ren.PLANES.get(p.plan, ("",))[0]))
            frase.setObjectName("perfilFrase")
            insignia = QLabel("ACTIVO")
            insignia.setObjectName("perfilInsignia")
            insignia.hide()
            arriba = QHBoxLayout()
            arriba.setSpacing(8)
            arriba.addWidget(nombre)
            arriba.addWidget(insignia, 0, Qt.AlignVCenter)
            arriba.addStretch(1)
            textos.addStretch(1)
            textos.addLayout(arriba)
            textos.addWidget(frase)
            textos.addStretch(1)
            dentro.addWidget(ico, 0, Qt.AlignVCenter)
            dentro.addLayout(textos, 1)
            for w in (ico, nombre, frase, insignia):
                w.setAttribute(Qt.WA_TransparentForMouseEvents)
            b.clicked.connect(lambda _=False, k=p.clave: self.activar(k))
            botones.addWidget(b)
            self.b_perfiles[p.clave] = b
            self._partes[p.clave] = (ico, insignia)
        c.addLayout(botones)
        self.activo = QLabel("")
        self.activo.setObjectName("tenue")
        self.activo.setWordWrap(True)
        c.addWidget(self.activo)
        capa.addWidget(tarjeta)

        # ---------------- configurar perfil
        tarjeta, c = _tarjeta()
        cab = QHBoxLayout()
        cab.setSpacing(12)
        cab.addWidget(_seccion("CONFIGURAR PERFIL"))
        self.combo = QComboBox()
        self.combo.setMinimumWidth(150)
        for p in self.cfg["perfiles"]:
            if p.clave != "normal":
                self.combo.addItem(efectos.icono(_ICONO_PERFIL.get(p.clave, "panel"), self.c1, 16),
                                   p.nombre, p.clave)
        cab.addWidget(self.combo)
        cab.addStretch(1)
        ayuda = QLabel("Elige qué hace cada perfil al activarlo.")
        ayuda.setObjectName("tenue")
        cab.addWidget(ayuda)
        c.addLayout(cab)

        g = QGridLayout()
        g.setHorizontalSpacing(16)
        g.setVerticalSpacing(12)     # separa los grupos (servicios / ademas) entre si
        g.addWidget(_etiqueta("Plan de energía"), 0, 0)
        self.plan = QComboBox()
        for clave, (nombre, _) in ren.PLANES.items():
            self.plan.addItem(nombre, clave)
        g.addWidget(self.plan, 0, 1)
        g.addWidget(_etiqueta("Programas que cierra"), 1, 0)
        self.cerrar = QLineEdit()
        self.cerrar.setPlaceholderText("Nombres de .exe separados por coma, p. ej. steam.exe, discord.exe")
        g.addWidget(self.cerrar, 1, 1)
        g.addWidget(_etiqueta("Servicios que pausa"), 2, 0, Qt.AlignTop)
        self.rejilla_serv = QGridLayout()
        self.rejilla_serv.setHorizontalSpacing(22)
        self.rejilla_serv.setVerticalSpacing(8)
        self.ch_serv = {}
        for s, nombre in ren.SERVICIOS.items():
            self.ch_serv[s] = QCheckBox(nombre)
        g.addLayout(self.rejilla_serv, 2, 1)
        self.rejilla_otros = QGridLayout()
        self.rejilla_otros.setHorizontalSpacing(22)
        self.rejilla_otros.setVerticalSpacing(8)
        self.ch_notif = QCheckBox("Silenciar notificaciones")
        self.ch_ram = QCheckBox("Liberar RAM al activarlo")
        self.ch_juego = QCheckBox("Modo de juego de Windows")
        self.ch_wsl = QCheckBox("Apagar WSL (Docker, Podman)")
        self.ch_wsl.setToolTip("Libera la RAM que usan WSL, Docker y Podman. Arrancan otra vez "
                               "cuando los abras.")
        self.ch_reabrir = QCheckBox("Reabrir lo cerrado al volver a Normal")
        self._otros = (self.ch_notif, self.ch_ram, self.ch_juego, self.ch_wsl, self.ch_reabrir)
        g.addWidget(_etiqueta("Además"), 3, 0, Qt.AlignTop)
        g.addLayout(self.rejilla_otros, 3, 1)
        g.addWidget(_etiqueta("Nunca cerrar"), 4, 0)
        self.nunca = QLineEdit(", ".join(self.cfg.get("nunca_cerrar", [])))
        # el placeholder largo se cortaba a 1060 px: lo demas va en el tooltip
        self.nunca.setPlaceholderText("Para todos los perfiles, p. ej. obs64.exe, discord.exe")
        self.nunca.setToolTip("Programas que ningún perfil va a cerrar. Antivirus, VPN y "
                              "agentes de TI ya están protegidos.")
        g.addWidget(self.nunca, 4, 1)
        g.setColumnStretch(1, 1)
        c.addLayout(g)
        self._columnas = 0
        self._acomodar(3)
        pie = QLabel("Los servicios pausados vuelven a arrancar al elegir «Normal» o al reiniciar. "
                     "Los cambios se guardan solos.")
        pie.setObjectName("tenue")
        pie.setWordWrap(True)
        c.addWidget(pie)
        capa.addWidget(tarjeta)
        capa.addStretch(1)
        self.capa.addWidget(cuerpo, 1)
        self.terminar_capa()

        # ---------------- conexiones
        self.b_ram.clicked.connect(self.liberar)
        self.ch_auto.toggled.connect(self._guardar_auto)
        self.limite.valueChanged.connect(self._guardar_auto)
        self.ch_vigilar.toggled.connect(self._guardar_auto)
        self.combo.currentIndexChanged.connect(self._mostrar_perfil)
        self.plan.currentIndexChanged.connect(self._guardar_perfil)
        self.cerrar.editingFinished.connect(self._guardar_perfil)
        for ch in (*self.ch_serv.values(), self.ch_notif, self.ch_ram, self.ch_juego, self.ch_wsl,
                   self.ch_reabrir):
            ch.toggled.connect(self._guardar_perfil)
        self.nunca.editingFinished.connect(self._guardar_perfil)

        self._cargando = False
        self._mostrar_perfil()
        self._marcar_activo()
        self.reloj = QTimer(self)
        self.reloj.timeout.connect(self._medir)
        self.reloj.start(2000)
        self._ultimo_auto = 0
        self._nivel_ram = None      # color del dato «RAM en uso»: solo se toca si cambia
        self._medir()

    # ------------------------------------------------------------ acomodo
    def _acomodar(self, columnas: int):
        """Reparte las casillas en 3 columnas (ventana ancha) o 2 (ventana chica)."""
        if columnas == self._columnas:
            return
        self._columnas = columnas
        for rejilla, casillas in ((self.rejilla_serv, list(self.ch_serv.values())),
                                  (self.rejilla_otros, list(self._otros))):
            for w in casillas:
                rejilla.removeWidget(w)
            for i in range(4):
                rejilla.setColumnStretch(i, 0)
            for i, w in enumerate(casillas):
                rejilla.addWidget(w, i // columnas, i % columnas)
            for i in range(columnas):
                rejilla.setColumnStretch(i, 1)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._acomodar(3 if self.width() >= 1000 else 2)

    # ------------------------------------------------------------ memoria
    def _avisar_bandeja(self, titulo: str, texto: str) -> None:
        """Si la ventana esta oculta (se uso el menu del reloj), el resultado sale en un globo."""
        from PySide6.QtWidgets import QSystemTrayIcon
        ventana = self.window()
        if ventana.isVisible():
            return
        bandeja = ventana.findChild(QSystemTrayIcon)
        if bandeja is not None and bandeja.isVisible():
            bandeja.showMessage(titulo, texto, QSystemTrayIcon.Information, 5000)

    def showEvent(self, e):
        super().showEvent(e)
        self._medir()           # al volver a la pagina, el dato al dia sin esperar el reloj

    def _medir(self):
        m = ren.memoria()
        if self._nivel_ram is None or self.isVisible():     # oculta: solo vigila el limite
            self._pintar_ram(m)
        if self.ch_auto.isChecked() and not self.trabajando and m.porcentaje >= self.limite.value():
            import time
            if time.time() - self._ultimo_auto > 120:       # como mucho cada 2 minutos
                self._ultimo_auto = time.time()
                self.liberar(silencioso=True)

    def _pintar_ram(self, m):
        if abs(self.barra.valor - m.porcentaje) >= 1 or not self.barra.subtexto:
            self.barra.poner(m.porcentaje, "", "en uso")
        self.texto_ram.setText(f"{sistema.tamano_legible(m.en_uso)} de "
                               f"{sistema.tamano_legible(m.total)} en uso")
        nivel = (tema.ROJO if m.porcentaje >= 85
                 else tema.AMBAR if m.porcentaje >= 70 else tema.TEXTO)
        # el estilo y la etiqueta solo se ponen cuando cambia el nivel (si no, cada 2 s se
        # recalculaba el estilo de la cabecera sin que nada cambiara)
        nuevo = nivel != self._nivel_ram
        self._nivel_ram = nivel
        self.cabecera.dato("ram", f"{m.porcentaje:.0f}%", "RAM en uso" if nuevo else "",
                           color=nivel if nuevo else None,
                           tooltip=f"{sistema.tamano_legible(m.en_uso)} de "
                                   f"{sistema.tamano_legible(m.total)}")

    def liberar(self, silencioso: bool = False):
        if self.trabajando:
            return
        self.trabajando = True
        self.b_ram.setEnabled(False)
        self.ocupado("Liberando RAM…")

        def fin(r):
            self.trabajando = False
            self.b_ram.setEnabled(True)
            liberado, aviso = r
            texto = f"Se liberaron {sistema.tamano_legible(liberado)} de RAM."
            if silencioso:
                texto = "Liberación automática: " + texto[0].lower() + texto[1:]
            self.libre(texto + (f" {aviso}" if aviso else ""))
            if not silencioso:
                self._avisar_bandeja("Liberar RAM", texto + (f" {aviso}" if aviso else ""))
            self._medir()

        def mal(t):
            self.trabajando = False
            self.b_ram.setEnabled(True)
            self.mostrar_fallo(t)
            if not silencioso:
                self._avisar_bandeja("Liberar RAM", f"No se pudo liberar la RAM: {t}")

        en_fondo(lambda _: ren.liberar_ram(), fin, mal)

    def _guardar_auto(self, *_):
        self.cfg["auto_ram"] = {"activo": self.ch_auto.isChecked(), "limite": self.limite.value()}
        self.cfg["vigilar"] = self.ch_vigilar.isChecked()
        ren.guardar_config(self.cfg)
        self.auto_cambiado.emit(self.ch_auto.isChecked())

    # ------------------------------------------------------------ perfiles
    def _perfil(self, clave: str) -> ren.Perfil:
        return next(p for p in self.cfg["perfiles"] if p.clave == clave)

    def _mostrar_perfil(self, *_):
        self._cargando = True
        p = self._perfil(self.combo.currentData())
        self.plan.setCurrentIndex(max(0, self.plan.findData(p.plan)))
        self.cerrar.setText(", ".join(p.cerrar))
        for s, ch in self.ch_serv.items():
            ch.setChecked(s in p.pausar_servicios)
        self.ch_notif.setChecked(p.silenciar_notificaciones)
        self.ch_ram.setChecked(p.liberar_ram)
        self.ch_juego.setChecked(p.modo_juego)
        self.ch_wsl.setChecked(p.apagar_wsl)
        self.ch_reabrir.setChecked(p.reabrir)
        self._cargando = False

    def _guardar_perfil(self, *_):
        if self._cargando:
            return
        p = self._perfil(self.combo.currentData())
        p.plan = self.plan.currentData()
        p.cerrar = [x.strip() for x in self.cerrar.text().split(",") if x.strip()]
        p.pausar_servicios = [s for s, ch in self.ch_serv.items() if ch.isChecked()]
        p.silenciar_notificaciones = self.ch_notif.isChecked()
        p.liberar_ram = self.ch_ram.isChecked()
        p.modo_juego = self.ch_juego.isChecked()
        p.apagar_wsl = self.ch_wsl.isChecked()
        p.reabrir = self.ch_reabrir.isChecked()
        self.cfg["nunca_cerrar"] = [x.strip() for x in self.nunca.text().split(",") if x.strip()]
        ren.guardar_config(self.cfg)

    def _datos_perfil(self):
        """Datos clave de la cabecera: perfil activo y, si no es Normal, su plan de energia."""
        activo = self._perfil(self.cfg.get("activo", "normal"))
        self.cabecera.dato("perfil", activo.nombre, "Perfil activo", tooltip=activo.descripcion)
        if activo.clave != "normal" and activo.plan in ren.PLANES:
            self.cabecera.dato("plan", ren.PLANES[activo.plan][0], "Plan de energía",
                               color=tema.TEXTO,
                               tooltip="El plan de energía que puso este perfil al activarse.")
        else:
            self.cabecera.quitar_dato("plan")

    def _marcar_activo(self):
        activo = self.cfg.get("activo", "normal")
        for k, b in self.b_perfiles.items():
            marcado = k == activo
            b.setChecked(marcado)
            ico, insignia = self._partes[k]
            icono = _ICONO_PERFIL.get(k, "panel")
            ico.setPixmap(efectos.mosaico(icono, self.c1, self.c2, 46) if marcado
                          else efectos.mosaico(icono, _GRIS1, _GRIS2, 46))
            insignia.setVisible(marcado)
            if marcado:
                efectos.brillo(b, self.c2, 26, 0.35)
            else:
                b.setGraphicsEffect(None)
        self.activo.setText(f"Perfil activo: {self._perfil(activo).nombre}. "
                            f"{self._perfil(activo).descripcion}")
        self._datos_perfil()

    def activar(self, clave: str):
        if self.trabajando:
            self._marcar_activo()
            return
        if not sistema.es_admin() and clave != "normal":
            informar(self, "Perfiles", "Para cambiar de perfil abre NightkeeperPC como administrador.",
                     error=True)
            self._marcar_activo()
            return
        p = self._perfil(clave)
        abiertos = ren.abiertos(self.cfg, clave) if clave != "normal" else []
        if abiertos:
            servicios = [ren.SERVICIOS.get(s, s) for s in p.pausar_servicios]
            texto = ("Se cerrarán estos programas que tienes abiertos (guarda lo que estés haciendo; "
                     "una llamada en curso se corta):\n\n" + "\n".join(f"•  {x}" for x in abiertos))
            if servicios:
                texto += "\n\nTambién se pausan: " + ", ".join(servicios) + "."
            if not preguntar(self, f"Perfil {p.nombre}", texto + f"\n\n¿Activar {p.nombre}?",
                             si=f"Activar {p.nombre}"):
                self._marcar_activo()
                return
        self.trabajando = True
        for b in self.b_perfiles.values():
            b.setEnabled(False)
        self.ocupado(f"Activando perfil {self._perfil(clave).nombre}…")

        def fin(pasos):
            self.trabajando = False
            for b in self.b_perfiles.values():
                b.setEnabled(True)
            self._marcar_activo()
            self.libre(f"Perfil {self._perfil(clave).nombre} activado.")
            self.perfil_cambiado.emit(clave)
            if not self.window().isVisible():
                self._avisar_bandeja(f"Perfil {self._perfil(clave).nombre} activado",
                                     "; ".join(pasos)[:250])
                self._medir()
                return
            informar(self, f"Perfil {self._perfil(clave).nombre}",
                     "\n".join(f"•  {x}" for x in pasos))
            self._medir()

        def mal(t):
            self.trabajando = False
            for b in self.b_perfiles.values():
                b.setEnabled(True)
            self._marcar_activo()
            self.mostrar_fallo(t)
            self._avisar_bandeja("Perfiles", f"No se pudo activar el perfil: {t}")

        en_fondo(lambda avisar: ren.aplicar_perfil(self.cfg, clave, avisar), fin, mal,
                 lambda t: self.estado.setText(t))
