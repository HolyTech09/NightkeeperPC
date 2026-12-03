from __future__ import annotations

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QProgressBar, QSpinBox, QVBoxLayout)

from ..core import rendimiento as ren
from ..core import sistema
from . import efectos, tema
from .comunes import Pagina, boton, en_fondo, informar


def _tarjeta() -> tuple[QFrame, QVBoxLayout]:
    f = QFrame()
    f.setObjectName("tarjeta")
    c = QVBoxLayout(f)
    c.setContentsMargins(18, 16, 18, 16)
    c.setSpacing(10)
    return f, c


def _seccion(texto: str) -> QLabel:
    l = QLabel(texto)
    l.setObjectName("seccion")
    return l


class PaginaRendimiento(Pagina):
    perfil_cambiado = Signal(str)
    auto_cambiado = Signal(bool)

    def __init__(self):
        super().__init__("Rendimiento",
                         "Libera memoria RAM y cambia la PC entre los perfiles Normal, Trabajo y Gamer.")
        self.cfg = ren.cargar_config()
        self.trabajando = False

        # ---------------- memoria
        tarjeta, c = _tarjeta()
        fila = QHBoxLayout()
        fila.setSpacing(22)
        self.barra = efectos.Medidor(132, 10)
        fila.addWidget(self.barra)
        der = QVBoxLayout()
        der.setSpacing(8)
        der.addWidget(_seccion("MEMORIA RAM"))
        self.texto_ram = QLabel("")
        self.texto_ram.setObjectName("total")
        der.addWidget(self.texto_ram)
        auto = QHBoxLayout()
        self.ch_auto = QCheckBox("Liberar automáticamente cuando el uso pase de")
        self.limite = QSpinBox()
        self.limite.setRange(50, 95)
        self.limite.setSuffix(" %")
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
        der.addWidget(nota)
        fila.addLayout(der, 1)
        self.b_ram = boton("Liberar RAM ahora", principal=True)
        self.b_ram.setMinimumWidth(190)
        efectos.brillo(self.b_ram)
        fila.addWidget(self.b_ram, 0, Qt.AlignVCenter)
        c.addLayout(fila)
        self.capa.addWidget(tarjeta)

        # ---------------- perfiles
        tarjeta, c = _tarjeta()
        c.addWidget(_seccion("PERFILES"))
        botones = QHBoxLayout()
        self.b_perfiles = {}
        for p in self.cfg["perfiles"]:
            b = boton(p.nombre)
            b.setCheckable(True)
            b.setProperty("perfil", True)
            b.setIcon(efectos.icono({"normal": "escudo", "trabajo": "panel", "gamer": "cohete"}
                                    .get(p.clave, "panel"), tema.TEXTO, 22))
            b.setIconSize(QSize(22, 22))
            b.setToolTip(p.descripcion)
            b.clicked.connect(lambda _=False, k=p.clave: self.activar(k))
            botones.addWidget(b)
            self.b_perfiles[p.clave] = b
        c.addLayout(botones)
        self.activo = QLabel("")
        self.activo.setObjectName("tenue")
        c.addWidget(self.activo)

        c.addSpacing(6)
        cab = QHBoxLayout()
        cab.addWidget(_seccion("CONFIGURAR PERFIL"))
        self.combo = QComboBox()
        for p in self.cfg["perfiles"]:
            if p.clave != "normal":
                self.combo.addItem(p.nombre, p.clave)
        cab.addWidget(self.combo)
        cab.addStretch(1)
        c.addLayout(cab)

        g = QGridLayout()
        g.setHorizontalSpacing(14)
        g.setVerticalSpacing(8)
        g.addWidget(QLabel("Plan de energía"), 0, 0)
        self.plan = QComboBox()
        for clave, (nombre, _) in ren.PLANES.items():
            self.plan.addItem(nombre, clave)
        g.addWidget(self.plan, 0, 1)
        g.addWidget(QLabel("Programas que cierra"), 1, 0)
        self.cerrar = QLineEdit()
        self.cerrar.setPlaceholderText("Nombres de .exe separados por coma, p. ej. steam.exe, discord.exe")
        g.addWidget(self.cerrar, 1, 1)
        g.addWidget(QLabel("Servicios que pausa"), 2, 0, Qt.AlignTop)
        serv = QGridLayout()
        serv.setVerticalSpacing(10)
        self.ch_serv = {}
        for i, (s, nombre) in enumerate(ren.SERVICIOS.items()):
            ch = QCheckBox(nombre)
            self.ch_serv[s] = ch
            serv.addWidget(ch, i // 3, i % 3)
        g.addLayout(serv, 2, 1)
        otros = QGridLayout()
        otros.setHorizontalSpacing(22)
        otros.setVerticalSpacing(10)
        self.ch_notif = QCheckBox("Silenciar notificaciones")
        self.ch_ram = QCheckBox("Liberar RAM al activarlo")
        self.ch_juego = QCheckBox("Modo de juego de Windows")
        self.ch_wsl = QCheckBox("Apagar WSL (Docker, Podman)")
        self.ch_wsl.setToolTip("Libera la RAM que usan WSL, Docker y Podman. Arrancan otra vez "
                               "cuando los abras.")
        self.ch_reabrir = QCheckBox("Reabrir lo cerrado al volver a Normal")
        for i, w in enumerate((self.ch_notif, self.ch_ram, self.ch_juego, self.ch_wsl,
                               self.ch_reabrir)):
            otros.addWidget(w, i // 3, i % 3)
        g.addWidget(QLabel("Además"), 3, 0, Qt.AlignTop)
        g.addLayout(otros, 3, 1)
        g.addWidget(QLabel("Nunca cerrar"), 4, 0)
        self.nunca = QLineEdit(", ".join(self.cfg.get("nunca_cerrar", [])))
        self.nunca.setPlaceholderText("Para todos los perfiles, p. ej. obs64.exe. Antivirus, VPN y "
                                      "agentes de TI ya están protegidos.")
        g.addWidget(self.nunca, 4, 1)
        g.setColumnStretch(1, 1)
        c.addLayout(g)
        pie = QLabel("Los servicios pausados vuelven a arrancar al elegir «Normal» o al reiniciar. "
                     "Los cambios se guardan solos.")
        pie.setObjectName("tenue")
        pie.setWordWrap(True)
        c.addWidget(pie)
        self.capa.addWidget(tarjeta)
        self.capa.addStretch(1)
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
        self._medir()

    # ------------------------------------------------------------ memoria
    def _medir(self):
        m = ren.memoria()
        if abs(self.barra.valor - m.porcentaje) >= 1 or not self.barra.subtexto:
            self.barra.poner(m.porcentaje, "", "en uso")
        self.texto_ram.setText(f"{sistema.tamano_legible(m.en_uso)} de "
                               f"{sistema.tamano_legible(m.total)} en uso")
        if self.ch_auto.isChecked() and not self.trabajando and m.porcentaje >= self.limite.value():
            import time
            if time.time() - self._ultimo_auto > 120:       # como mucho cada 2 minutos
                self._ultimo_auto = time.time()
                self.liberar(silencioso=True)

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
            self._medir()

        def mal(t):
            self.trabajando = False
            self.b_ram.setEnabled(True)
            self.mostrar_fallo(t)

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

    def _marcar_activo(self):
        activo = self.cfg.get("activo", "normal")
        for k, b in self.b_perfiles.items():
            b.setChecked(k == activo)
        self.activo.setText(f"Perfil activo: {self._perfil(activo).nombre}. "
                            f"{self._perfil(activo).descripcion}")

    def activar(self, clave: str):
        if self.trabajando:
            self._marcar_activo()
            return
        if not sistema.es_admin() and clave != "normal":
            informar(self, "Perfiles", "Para cambiar de perfil abre NightkeeperPC como administrador.",
                     error=True)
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
            informar(self, f"Perfil {self._perfil(clave).nombre}",
                     "\n".join(f"•  {x}" for x in pasos))
            self._medir()

        def mal(t):
            self.trabajando = False
            for b in self.b_perfiles.values():
                b.setEnabled(True)
            self._marcar_activo()
            self.mostrar_fallo(t)

        en_fondo(lambda avisar: ren.aplicar_perfil(self.cfg, clave, avisar), fin, mal,
                 lambda t: self.estado.setText(t))
