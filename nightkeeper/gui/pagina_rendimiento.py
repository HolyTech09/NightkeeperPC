from __future__ import annotations

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QScrollArea, QSizePolicy, QSpinBox,
                               QVBoxLayout, QWidget)

from ..core import rendimiento as ren
from ..core import sistema
from . import efectos, tema
from .comunes import Cifra, MosaicoIcono, Pagina, Tarjeta, boton, en_fondo, informar, preguntar

# icono y frase corta de cada perfil (la descripcion completa queda en el tooltip)
_ICONO_PERFIL = {"normal": "escudo", "trabajo": "panel", "gamer": "cohete"}
_FRASE_PERFIL = {"normal": "Sin cambios", "trabajo": "Cierra lanzadores de juegos",
                 "gamer": "Cierra Teams y OneDrive"}   # corta: cabe a 1060 px


def _tam(n: float) -> str:
    """Tamaño legible con coma decimal, como se escribe en español («8,3 GB»)."""
    return sistema.tamano_legible(n).replace(".", ",").replace(" ", "\u00a0")   # «45,1 GB» no se parte


def _etiqueta(texto: str) -> QLabel:
    l = QLabel(texto)
    l.setObjectName("seccion")
    l.setMinimumWidth(132)
    return l


def _titulo_tarjeta(icono: str, seccion: str, texto: str, ayuda: str = "") -> tuple[QHBoxLayout, QLabel]:
    """Fila de titulo de una tarjeta: mosaico pastel de 32, titulo de 19 y una ayuda corta."""
    fila = QHBoxLayout()
    fila.setSpacing(12)
    fila.addWidget(MosaicoIcono(icono, seccion, 32), 0, Qt.AlignVCenter)
    titulo = QLabel(texto)
    titulo.setObjectName("encabezado")
    fila.addWidget(titulo, 0, Qt.AlignVCenter)
    fila.addStretch(1)
    nota = QLabel(ayuda)
    nota.setObjectName("tenue")
    nota.setVisible(bool(ayuda))
    fila.addWidget(nota, 0, Qt.AlignVCenter)
    return fila, nota


# solo lo que la hoja global no cubre: los textos dentro de las tarjetas de perfil y su insignia
def _hoja() -> str:
    return f"""
QLabel#perfilNombre {{ font-size: {tema.T_GRANDE}px; font-weight: 600; color: {tema.TEXTO};
    background: transparent; }}
QLabel#perfilFrase {{ font-size: {tema.T_CAPTION}px; font-weight: 400; color: {tema.SUAVE};
    background: transparent; }}
QLabel#perfilInsignia {{ background: {tema.ACENTO}; color: {tema.SOBRE_ACENTO}; border-radius: 9px;
    font-size: 12px; font-weight: 600; padding: 1px 9px; }}
QScrollArea#cuerpo, QWidget#cuerpoInterior {{ background: transparent; border: none; }}
"""


class _OpcionGuardada:
    """Responde `isChecked()` como una casilla, con lo que diga `leer` (una opcion que se cambia en
    otra pagina)."""

    def __init__(self, leer):
        self._leer = leer

    def isChecked(self) -> bool:
        return bool(self._leer())


class PaginaRendimiento(Pagina):
    perfil_cambiado = Signal(str)
    auto_cambiado = Signal(bool)

    def __init__(self):
        super().__init__("Rendimiento", "", seccion="rendimiento")
        self.cabecera.subtitulo.hide()      # el titulo basta
        self.cfg = ren.cargar_config()
        self.trabajando = False
        self.setStyleSheet(_hoja())

        # todo lo de abajo de la cabecera va en un area con desplazamiento (ventana chica): asi la
        # linea de estado de abajo siempre se ve
        cuerpo = QScrollArea()
        cuerpo.setObjectName("cuerpo")
        cuerpo.setWidgetResizable(True)
        cuerpo.setFrameShape(QFrame.NoFrame)
        cuerpo.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        interior = QWidget()
        interior.setObjectName("cuerpoInterior")
        capa = QVBoxLayout(interior)
        capa.setContentsMargins(0, 0, 0, 0)
        capa.setSpacing(0)              # las Tarjetas ya dejan su margen de sombra: hueco de 16 px
        cuerpo.setWidget(interior)
        cuerpo.viewport().setAutoFillBackground(False)
        self.cuerpo = cuerpo
        self._compacta = None

        # ---------------- memoria (la cifra protagonista), a todo lo ancho. La hibernacion se mudo a
        # Espacio en disco y «Avisar al instalar un programa nuevo» a Programas
        self.t_ram = self._tarjeta_memoria()
        # ventana.py pregunta `rendimiento.ch_vigilar.isChecked()`: la casilla vive ahora en
        # Programas, pero aqui queda quien responda con lo guardado
        self.ch_vigilar = _OpcionGuardada(self.vigilar_activo)
        capa.addWidget(self.t_ram)

        # ---------------- perfiles
        tarjeta = Tarjeta(relleno=20)
        c = tarjeta.capa
        c.setSpacing(14)
        cab, _ = _titulo_tarjeta("cohete", "rendimiento", "Perfiles")
        c.addLayout(cab)
        botones = QHBoxLayout()
        botones.setSpacing(12)
        self.b_perfiles = {}
        self._partes = {}           # clave -> (mosaico, insignia)
        for p in self.cfg["perfiles"]:
            b = QPushButton()
            b.setProperty("perfil", True)
            b.setCursor(Qt.PointingHandCursor)
            b.setCheckable(True)
            b.setMinimumHeight(72)
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            b.setToolTip(p.descripcion)
            b.setAccessibleName(f"Perfil {p.nombre}")
            dentro = QHBoxLayout(b)
            dentro.setContentsMargins(14, 10, 12, 10)
            dentro.setSpacing(12)
            ico = QLabel()
            ico.setFixedSize(40, 40)
            textos = QVBoxLayout()
            textos.setSpacing(1)
            nombre = QLabel(p.nombre)
            nombre.setObjectName("perfilNombre")
            frase = QLabel(_FRASE_PERFIL.get(p.clave, ren.PLANES.get(p.plan, ("",))[0]))
            frase.setObjectName("perfilFrase")
            insignia = QLabel("Activo")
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
        capa.addWidget(tarjeta)

        # ---------------- configurar perfil: plegado; abre en el perfil activo y su titulo lo nombra
        tarjeta = Tarjeta(relleno=20)
        c = tarjeta.capa
        c.setSpacing(14)
        cab, _ = _titulo_tarjeta("herramientas", "rendimiento", "Ajustes del perfil")
        self.t_editor = cab.itemAt(1).widget()          # «Ajustes de Gamer»
        self.combo = QComboBox()
        self.combo.setMinimumWidth(150)
        self.combo.setAccessibleName("Perfil a configurar")
        self.combo.setToolTip("Elegir otro perfil para cambiar sus ajustes.")
        for p in self.cfg["perfiles"]:
            if p.clave != "normal":
                self.combo.addItem(efectos.icono(_ICONO_PERFIL.get(p.clave, "panel"), tema.ACENTO, 16),
                                   p.nombre, p.clave)
        self.b_plegar = boton("Personalizar perfil ▸", fantasma=True)
        self.b_plegar.setCheckable(True)
        self.b_plegar.setAccessibleName("Personalizar perfil")
        cab.insertWidget(3, self.combo, 0, Qt.AlignVCenter)
        cab.addWidget(self.b_plegar, 0, Qt.AlignVCenter)
        c.addLayout(cab)
        self.editor = QWidget()
        self.editor.setObjectName("cuerpoInterior")       # fondo transparente (hoja de la pagina)
        ce = QVBoxLayout(self.editor)
        ce.setContentsMargins(0, 0, 0, 0)
        ce.setSpacing(14)
        sep = QFrame()
        sep.setObjectName("separador")
        ce.addWidget(sep)

        g = QGridLayout()
        g.setHorizontalSpacing(20)
        g.setVerticalSpacing(14)     # separa los grupos (servicios / ademas) entre si
        g.addWidget(_etiqueta("Plan de energía"), 0, 0)
        self.plan = QComboBox()
        for clave, (nombre, _) in ren.PLANES.items():
            self.plan.addItem(nombre, clave)
        g.addWidget(self.plan, 0, 1)
        g.addWidget(_etiqueta("Programas que cierra"), 1, 0)
        self.cerrar = QLineEdit()
        self.cerrar.setPlaceholderText("Ej.: steam.exe, discord.exe")
        self.cerrar.setToolTip("Nombre del archivo de cada programa (.exe), separados por coma.\n"
                               "Lo ves en el Administrador de tareas, pestaña Detalles.")
        g.addWidget(self.cerrar, 1, 1)
        servicios = _etiqueta("Pausar en segundo plano")
        servicios.setToolTip("Servicios de Windows. Se reanudan al volver a Normal o al reiniciar.")
        g.addWidget(servicios, 2, 0, Qt.AlignTop)
        self.rejilla_serv = QGridLayout()
        self.rejilla_serv.setHorizontalSpacing(22)
        self.rejilla_serv.setVerticalSpacing(10)
        self.ch_serv = {}
        for s, nombre in ren.SERVICIOS.items():
            self.ch_serv[s] = QCheckBox(nombre)
            self.ch_serv[s].setToolTip(f"Servicio {s}. Se reanuda al volver a Normal o al reiniciar.")
        g.addLayout(self.rejilla_serv, 2, 1)
        self.rejilla_otros = QGridLayout()
        self.rejilla_otros.setHorizontalSpacing(22)
        self.rejilla_otros.setVerticalSpacing(10)
        self.ch_notif = QCheckBox("Silenciar notificaciones")
        self.ch_ram = QCheckBox("Liberar memoria")
        self.ch_juego = QCheckBox("Modo de juego")
        self.ch_juego.setToolTip("Modo de juego de Windows: le da prioridad al juego abierto.")
        self.ch_wsl = QCheckBox("Apagar Docker y Linux (WSL)")
        self.ch_wsl.setToolTip("Apaga Linux para Windows (WSL), Docker y Podman y libera la "
                               "memoria que usan. Vuelven a arrancar al abrirlos.")
        self.ch_reabrir = QCheckBox("Reabrir programas al volver a Normal")
        self._otros = (self.ch_notif, self.ch_ram, self.ch_juego, self.ch_wsl, self.ch_reabrir)
        g.addWidget(_etiqueta("Además"), 3, 0, Qt.AlignTop)
        g.addLayout(self.rejilla_otros, 3, 1)
        g.addWidget(_etiqueta("Nunca cerrar"), 4, 0)
        self.nunca = QLineEdit(", ".join(self.cfg.get("nunca_cerrar", [])))
        self.nunca.setPlaceholderText("Ej.: obs64.exe, discord.exe")
        self.nunca.setToolTip("Ningún perfil cierra estos programas. El antivirus, la VPN y los "
                              "programas de la empresa ya están protegidos.")
        g.addWidget(self.nunca, 4, 1)
        g.setColumnStretch(1, 1)
        ce.addLayout(g)
        c.addWidget(self.editor)
        self._columnas = 0
        self._acomodar(3)
        capa.addWidget(tarjeta)
        capa.addStretch(1)
        self.capa.addWidget(cuerpo, 1)
        self.terminar_capa()

        # ---------------- conexiones
        self.b_ram.clicked.connect(self.liberar)
        self.ch_auto.toggled.connect(self._guardar_auto)
        self.limite.valueChanged.connect(self._guardar_auto)
        self.combo.currentIndexChanged.connect(self._mostrar_perfil)
        self.b_plegar.toggled.connect(self.plegar_editor)
        self.plan.currentIndexChanged.connect(self._guardar_perfil)
        self.cerrar.editingFinished.connect(self._guardar_perfil)
        for ch in (*self.ch_serv.values(), self.ch_notif, self.ch_ram, self.ch_juego, self.ch_wsl,
                   self.ch_reabrir):
            ch.toggled.connect(self._guardar_perfil)
        self.nunca.editingFinished.connect(self._guardar_perfil)

        self._cargando = False
        self._activo_editor = None      # ultimo perfil activo que se llevo al editor
        self.plegar_editor(False)
        self._marcar_activo()
        self._mostrar_perfil()
        self.reloj = QTimer(self)
        self.reloj.timeout.connect(self._medir)
        self.reloj.start(2000)
        self._ultimo_auto = 0
        self._ram_pintada = False   # oculta, la memoria se pinta una vez y luego solo se vigila
        self._medir()

    def _tarjeta_memoria(self) -> Tarjeta:
        """La tarjeta protagonista: cuanta RAM se usa ahora, el anillo y «Liberar RAM»."""
        tarjeta = Tarjeta(relleno=24)
        c = tarjeta.capa
        c.setSpacing(14)
        fila = QHBoxLayout()
        fila.setSpacing(20)
        izq = QVBoxLayout()
        izq.setSpacing(6)
        rot = QLabel("Memoria en uso")
        rot.setObjectName("rotulo")
        izq.addWidget(rot)
        self.cifra_ram = Cifra("—", "", tema.T_CIFRA_XL)
        izq.addWidget(self.cifra_ram)
        # la linea de debajo de la cifra («de 16 GB · 9,2 GB libres»); el nombre viejo sigue sirviendo
        self.texto_ram = self.cifra_ram.texto
        izq.addSpacing(6)
        acciones = QHBoxLayout()
        acciones.setSpacing(10)
        self.b_ram = boton("Liberar memoria", principal=True, icono="memoria")
        self.b_ram.setToolTip("Vacía la memoria (RAM) que los programas tienen apartada sin usar. "
                              "Windows vuelve a cargar lo que haga falta.")
        self.b_ram.setIconSize(QSize(18, 18))
        self.b_ram.setMinimumWidth(176)
        acciones.addWidget(self.b_ram)
        acciones.addStretch(1)
        izq.addLayout(acciones)
        izq.addStretch(1)
        fila.addLayout(izq, 1)
        # anillo fino: acento; ambar o rojo solo si la memoria va llena
        self.barra = efectos.Medidor(132, 8)
        fila.addWidget(self.barra, 0, Qt.AlignTop | Qt.AlignRight)
        c.addLayout(fila)

        sep = QFrame()
        sep.setObjectName("separador")
        c.addWidget(sep)
        auto = QHBoxLayout()
        auto.setSpacing(8)
        self.ch_auto = QCheckBox("Liberar automáticamente al pasar de")
        self.ch_auto.setToolTip("Como máximo una vez cada 2 minutos. Con esta opción, NightkeeperPC "
                                "sigue abierto junto al reloj al cerrar la ventana.")
        self.limite = QSpinBox()
        self.limite.setRange(50, 95)
        self.limite.setSuffix(" %")
        self.limite.setFixedWidth(92)
        self.limite.setAlignment(Qt.AlignCenter)
        self.limite.setAccessibleName("Límite de uso de memoria")
        self.limite.setValue(int(self.cfg["auto_ram"].get("limite", 80)))
        self.ch_auto.setChecked(bool(self.cfg["auto_ram"].get("activo")))
        auto.addWidget(self.ch_auto)
        auto.addWidget(self.limite)
        auto.addStretch(1)
        c.addLayout(auto)
        return tarjeta

    def _compactar(self, si: bool):
        """Ventana baja: la cifra protagonista baja de 64 a 48 px, el anillo se achica y la tarjeta
        se aprieta, para que se vea un poco mas sin desplazarse."""
        if si == self._compacta:
            return
        self._compacta = si
        self.cifra_ram.valor.setFont(tema.fuente(48 if si else tema.T_CIFRA_XL, 600, -1.5))
        self.t_ram.relleno(18 if si else 24)
        lado = 108 if si else 132
        self.barra.setFixedSize(lado, lado)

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
        self._compactar(self.cuerpo.viewport().height() < 440)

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
        if not self._ram_pintada or self.isVisible():       # oculta: solo vigila el limite
            self._pintar_ram(m)
        if self.ch_auto.isChecked() and not self.trabajando and m.porcentaje >= self.limite.value():
            import time
            if time.time() - self._ultimo_auto > 120:       # como mucho cada 2 minutos
                self._ultimo_auto = time.time()
                self.liberar(silencioso=True)

    def _pintar_ram(self, m):
        if abs(self.barra.valor - m.porcentaje) >= 1 or not self.barra.subtexto:
            self.barra.poner(m.porcentaje, f"{m.porcentaje:.0f} %", "en uso")
        libre = _tam(m.total - m.en_uso)
        self.cifra_ram.poner(_tam(m.en_uso), f"de {_tam(m.total)} · {libre} libres")
        # el porcentaje ya lo dice el anillo (que se pone ambar o rojo si va llena): la cabecera
        # no lo repite
        self._ram_pintada = True

    def liberar(self, silencioso: bool = False):
        if self.trabajando:
            return
        self.trabajando = True
        self.b_ram.setEnabled(False)
        self.b_ram.setText("Liberando…")
        self.ocupado("Liberando memoria…")

        def fin(r):
            self.trabajando = False
            self.b_ram.setEnabled(True)
            self.b_ram.setText("Liberar memoria")
            liberado, aviso = r
            texto = f"{_tam(liberado)} de memoria liberados."
            if silencioso:
                texto = f"Liberación automática: {_tam(liberado)} de memoria."
            self.libre(texto + (f" {aviso}" if aviso else ""))
            if not silencioso:
                self._avisar_bandeja("Liberar memoria", texto + (f" {aviso}" if aviso else ""))
            self._medir()

        def mal(t):
            self.trabajando = False
            self.b_ram.setEnabled(True)
            self.b_ram.setText("Liberar memoria")
            self.mostrar_fallo(t)
            if not silencioso:
                self._avisar_bandeja("Liberar memoria", f"No se pudo liberar la memoria: {t}")

        en_fondo(lambda _: ren.liberar_ram(), fin, mal)

    def _guardar_auto(self, *_):
        self.cfg["auto_ram"] = {"activo": self.ch_auto.isChecked(), "limite": self.limite.value()}
        self._guardar()
        self.auto_cambiado.emit(self.ch_auto.isChecked())

    def _guardar(self) -> None:
        """Guarda la configuracion sin pisar «vigilar», que ahora se cambia desde Programas."""
        self.vigilar_activo()
        ren.guardar_config(self.cfg)

    # ------------------------------------------------------------ aviso de programas nuevos
    def vigilar_activo(self) -> bool:
        """Si esta encendido «Avisar al instalar un programa nuevo» (se cambia en Programas). Lee lo
        guardado y lo copia a la configuracion en memoria, para no pisarlo al guardar perfiles."""
        try:
            valor = bool(ren.cargar_config().get("vigilar", True))
        except Exception:      # noqa: BLE001 - un archivo roto no debe tumbar el aviso ni el cierre
            valor = bool(self.cfg.get("vigilar", True))
        self.cfg["vigilar"] = valor
        return valor

    def poner_vigilar(self, si: bool) -> None:
        """Para conectar a `PaginaDesinstalador.vigilar_cambiado`: deja la copia en memoria al dia."""
        self.cfg["vigilar"] = bool(si)

    # ------------------------------------------------------------ perfiles
    def _perfil(self, clave: str) -> ren.Perfil:
        return next(p for p in self.cfg["perfiles"] if p.clave == clave)

    def plegar_editor(self, abierto: bool) -> None:
        """Abre o pliega los ajustes del perfil. Va plegado por defecto: el uso diario es elegir
        perfil, no editarlo."""
        if self.b_plegar.isChecked() != abierto:
            self.b_plegar.setChecked(abierto)       # vuelve a entrar por toggled
            return
        self.editor.setVisible(abierto)
        self.combo.setVisible(abierto)
        self.b_plegar.setText("Ocultar ajustes ▾" if abierto else "Personalizar perfil ▸")
        self.b_plegar.setToolTip("" if abierto else "Plan de energía, programas que cierra y "
                                 "servicios que pausa.")

    def _llevar_editor_al_activo(self) -> None:
        """El editor muestra el perfil activo (Normal no tiene ajustes: se queda en el que estaba).
        Solo se mueve cuando cambia el perfil activo, para no sacar al usuario de lo que edita."""
        activo = self.cfg.get("activo", "normal")
        if activo == self._activo_editor:
            return
        self._activo_editor = activo
        i = self.combo.findData(activo)
        if i >= 0 and i != self.combo.currentIndex():
            self.combo.setCurrentIndex(i)           # dispara _mostrar_perfil

    def _mostrar_perfil(self, *_):
        self._cargando = True
        p = self._perfil(self.combo.currentData())
        self.t_editor.setText(f"Ajustes de {p.nombre}")
        self.t_editor.setAccessibleName(f"Ajustes del perfil {p.nombre}")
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
        self._guardar()

    def _datos_perfil(self):
        """Datos clave de la cabecera: perfil activo y, si no es Normal, su plan de energia."""
        activo = self._perfil(self.cfg.get("activo", "normal"))
        self.cabecera.dato("perfil", activo.nombre, "Perfil activo", tooltip=activo.descripcion)
        if activo.clave != "normal" and activo.plan in ren.PLANES:
            self.cabecera.dato("plan", ren.PLANES[activo.plan][0], "Plan de energía",
                               color=tema.TEXTO,
                               tooltip="Lo puso el perfil al activarse.")
        else:
            self.cabecera.quitar_dato("plan")

    def _marcar_activo(self):
        activo = self.cfg.get("activo", "normal")
        for k, b in self.b_perfiles.items():
            marcado = k == activo
            b.setChecked(marcado)
            ico, insignia = self._partes[k]
            icono = _ICONO_PERFIL.get(k, "panel")
            # marcado: mosaico blanco con el icono del acento (sobre el tinte de la tarjeta); si no, gris
            efectos.poner_imagen(ico, efectos.mosaico(icono, tema.ACENTO, tema.SUPERFICIE, 40) if marcado
                          else efectos.mosaico(icono, tema.SECUNDARIO, tema.HUNDIDO, 40))
            insignia.setVisible(marcado)
        self._llevar_editor_al_activo()
        self._datos_perfil()

    def activar(self, clave: str):
        if self.trabajando:
            self._marcar_activo()
            return
        if not sistema.es_admin() and clave != "normal":
            informar(self, "Perfiles", "Para cambiar de perfil hacen falta permisos de administrador. "
                     "Usa «Reabrir como administrador», arriba a la derecha.", error=True)
            self._marcar_activo()
            return
        p = self._perfil(clave)
        abiertos = ren.abiertos(self.cfg, clave) if clave != "normal" else []
        if abiertos:
            servicios = [ren.SERVICIOS.get(s, s) for s in p.pausar_servicios]
            texto = ("Se van a cerrar estos programas. Guarda tu trabajo; las llamadas en curso "
                     "se cortan.\n\n" + "\n".join(f"•  {x}" for x in abiertos))
            if servicios:
                texto += "\n\nTambién se pausan: " + ", ".join(servicios) + "."
            if not preguntar(self, f"Perfil {p.nombre}", texto, si=f"Activar {p.nombre}"):
                self._marcar_activo()
                return
        self.trabajando = True
        self.vigilar_activo()       # aplicar_perfil guarda la configuracion: con «vigilar» al dia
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
