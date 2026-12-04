from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QFileDialog, QFrame, QHBoxLayout,
                               QLabel, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget)

from ..core import drivers, sistema
from . import efectos, tema
from .comunes import Pagina, boton, celda, chip, en_fondo, informar, preguntar, tabla

C1, C2, SOBRE = tema.seccion("drivers")
NUEVA = "#C4B5FD"        # violeta claro: la version nueva se lee bien sobre el vidrio oscuro


class _Vacio(QWidget):
    """Aviso centrado encima de una tabla vacia (icono, titulo y una linea de explicacion)."""

    def __init__(self, tabla_padre):
        super().__init__(tabla_padre)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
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
        self.texto.setMaximumWidth(440)
        capa.addWidget(self.icono, 0, Qt.AlignHCenter)
        capa.addSpacing(4)
        capa.addWidget(self.titulo, 0, Qt.AlignHCenter)
        capa.addWidget(self.texto, 0, Qt.AlignHCenter)
        self._tabla = tabla_padre
        tabla_padre.installEventFilter(self)
        self.hide()

    def poner(self, icono: str, titulo: str, texto: str, c1: str = C1, c2: str = C2):
        self.icono.setPixmap(efectos.mosaico(icono, c1, c2, 64))
        self.titulo.setText(titulo)
        self.texto.setText(texto)
        self._ajustar()
        self.show()
        self.raise_()

    def _ajustar(self):
        alto = self._tabla.horizontalHeader().height()
        libre = max(0, self._tabla.height() - alto)
        self.icono.setVisible(libre > 240)      # en ventanas bajitas solo el texto
        # ancho fijo: sin esto el texto se envuelve en una columna muy angosta
        self.texto.setFixedWidth(min(440, max(200, self._tabla.width() - 60)))
        self.setGeometry(0, alto, self._tabla.width(), libre)

    def eventFilter(self, obj: QObject, ev: QEvent) -> bool:
        if obj is self._tabla and ev.type() in (QEvent.Resize, QEvent.Show):
            self._ajustar()
        return False


class PaginaDrivers(Pagina):
    def __init__(self):
        super().__init__("Drivers",
                         "Drivers nuevos desde Windows Update o el Catálogo de Microsoft (la fuente "
                         "oficial de los fabricantes), respaldo de los tuyos y limpieza de versiones "
                         "viejas.", seccion="drivers")
        self.lista: list[drivers.Driver] = []
        self.actualizaciones: list[drivers.Actualizacion] = []
        self.cargado = False
        self.buscado = False
        self._sin_revisar: list[str] = []  # dispositivos que el Catalogo no pudo revisar
        self._buscado_en = "wu"          # fuente de la ultima busqueda (la de la tabla)
        self._txt_buscar = "Buscar actualizaciones"
        self._nota_punto = ""            # como salio el punto de restauracion (va al informe)

        barra = QHBoxLayout()
        self.c_act, self.c_inst = chip("Actualizaciones"), chip("Drivers instalados")
        self.c_viejos = chip("Versiones viejas")
        self.c_viejos.setToolTip("Las versiones anteriores que Windows guarda cada vez que se "
                                 "actualiza un driver. Las de video pesan cerca de 1 GB cada una.")
        self.c_act.setChecked(True)
        g = QButtonGroup(self)
        for c in (self.c_act, self.c_inst, self.c_viejos):
            g.addButton(c)
        self.b_respaldar = boton("Respaldar drivers")
        self.b_restaurar = boton("Restaurar respaldo")
        self.b_respaldar.setToolTip("Copia los drivers que tienes a una carpeta para reinstalarlos después.")
        self.b_restaurar.setToolTip("Instala los drivers de un respaldo que hiciste antes.")
        self.b_kit = boton("Kit sin internet ▾")
        self.b_kit.setToolTip("Drivers de red (Wi-Fi y Ethernet) en una USB para PCs que se quedan "
                              "sin red después de formatear.")
        from PySide6.QtWidgets import QMenu
        menu = QMenu(self.b_kit)
        menu.addAction("Preparar kit en una USB…", self.preparar_kit)
        menu.addAction("Instalar kit en esta PC…", self.instalar_kit)
        self.b_kit.clicked.connect(lambda: menu.exec(self.b_kit.mapToGlobal(self.b_kit.rect().bottomLeft())))
        barra.addWidget(self.c_act)
        barra.addWidget(self.c_inst)
        barra.addWidget(self.c_viejos)
        barra.addStretch(1)
        barra.addWidget(self.b_kit)
        barra.addWidget(self.b_respaldar)
        barra.addWidget(self.b_restaurar)
        self.capa.addLayout(barra)

        self.pilas = QStackedWidget()
        # --- actualizaciones
        self.t_act = tabla(["Dispositivo", "Tienes", "Nueva", "Tipo", "Tamaño"], estirar=0)
        self.t_act.itemChanged.connect(lambda *_: self._contar())
        cab_nueva = self.t_act.horizontalHeaderItem(2)
        cab_nueva.setForeground(QColor(C1))
        cab_nueva.setToolTip("La versión que te llega si la instalas (versión · fecha).")
        # --- instalados
        self.t_inst = tabla(["Dispositivo", "Tipo", "Proveedor", "Versión", "Fecha", "Estado"],
                            estirar=0)
        self.t_inst.setSortingEnabled(True)
        # --- versiones viejas
        self.t_viejos = tabla(["Driver", "Tipo", "Versión vieja", "Fecha", "Se queda", "Tamaño"],
                              estirar=0)
        self.t_viejos.itemChanged.connect(lambda *_: self._contar_viejos())
        self.viejos: list[drivers.PaqueteViejo] = []
        self.viejos_cargados = False
        self.pilas.addWidget(self.t_act)
        self.pilas.addWidget(self.t_inst)
        self.pilas.addWidget(self.t_viejos)
        self.capa.addWidget(self.pilas, 1)
        self.vacio_act = _Vacio(self.t_act)
        self.vacio_inst = _Vacio(self.t_inst)
        self.vacio_viejos = _Vacio(self.t_viejos)

        self.acciones = QHBoxLayout()
        self.resumen = QLabel("Todavía no has buscado. No se instala nada sin preguntarte.")
        self.resumen.setObjectName("tenue")
        self.resumen.setWordWrap(True)
        self.ocultar_ms = QCheckBox("Ocultar los drivers genéricos de Microsoft")
        self.ocultar_ms.setChecked(True)
        self.ocultar_ms.hide()
        self.fuente = QComboBox()
        self.fuente.addItem("Windows Update", "wu")
        self.fuente.addItem("Catálogo de Microsoft", "catalogo")
        self.fuente.setToolTip(
            "Windows Update: lo que Windows elegiría para tu PC (funciona aunque tengas las "
            "actualizaciones en pausa).\nCatálogo de Microsoft: busca cada dispositivo por internet "
            "sin usar el servicio de Windows Update y ofrece lo que sea más nuevo que lo tuyo.")
        self.b_buscar = boton("Buscar actualizaciones")
        self.b_buscar.setIcon(efectos.icono("drivers", C1, 16))
        self.b_buscar.setToolTip("Busca drivers más nuevos en la fuente elegida. No instala nada.")
        self.b_instalar = boton("Instalar las marcadas", principal=True)
        self.b_instalar.setEnabled(False)

        # fuente + buscar: un solo control («Buscar en [fuente] | Buscar actualizaciones»)
        self.grupo_buscar = QFrame()
        self.grupo_buscar.setObjectName("grupoBuscar")
        self.grupo_buscar.setStyleSheet(f"""
QFrame#grupoBuscar {{ background: {tema.rgba(C1, 0.09)}; border: 1px solid {tema.rgba(C1, 0.38)};
    border-radius: 12px; }}
QFrame#grupoBuscar QLabel#etiquetaFuente {{ color: {tema.TENUE}; font-size: 10px; font-weight: 700;
    letter-spacing: 1.2px; }}
QFrame#grupoBuscar QComboBox {{ background: transparent; border: none; min-height: 34px;
    padding: 0 4px 0 6px; font-weight: 600; }}
QFrame#grupoBuscar QComboBox:hover {{ color: #FFFFFF; }}
QFrame#grupoBuscar QFrame#rayaGrupo {{ background: {tema.rgba(C1, 0.38)}; min-width: 1px; max-width: 1px; }}
QFrame#grupoBuscar QPushButton {{ background: {tema.rgba(C1, 0.20)}; border: none;
    border-top-left-radius: 0; border-bottom-left-radius: 0; border-top-right-radius: 11px;
    border-bottom-right-radius: 11px; min-height: 36px; padding: 0 16px; color: #FFFFFF; }}
QFrame#grupoBuscar QPushButton:hover {{ background: {tema.rgba(C1, 0.34)}; }}
QFrame#grupoBuscar QPushButton:pressed {{ background: {tema.rgba(C2, 0.40)}; }}
QFrame#grupoBuscar QPushButton:disabled {{ background: rgba(255,255,255,0.03); color: {tema.APAGADO}; }}
""")
        self.grupo_buscar.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.fuente.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self.fuente.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        # flechita del selector (el tema no dibuja la del QComboBox)
        flecha = QLabel("▾")
        flecha.setAttribute(Qt.WA_TransparentForMouseEvents)
        flecha.setStyleSheet(f"color: {C1}; font-size: 13px;")
        f_capa = QHBoxLayout(self.fuente)
        f_capa.setContentsMargins(0, 0, 8, 0)
        f_capa.addStretch(1)
        f_capa.addWidget(flecha)
        g_capa = QHBoxLayout(self.grupo_buscar)
        g_capa.setContentsMargins(12, 1, 1, 1)
        g_capa.setSpacing(4)
        etiqueta = QLabel("BUSCAR EN")
        etiqueta.setObjectName("etiquetaFuente")
        self.etiqueta_fuente = etiqueta
        raya = QFrame()
        raya.setObjectName("rayaGrupo")
        raya.setFixedHeight(22)
        g_capa.addWidget(etiqueta)
        g_capa.addWidget(self.fuente)
        g_capa.addSpacing(4)
        g_capa.addWidget(raya)
        g_capa.addWidget(self.b_buscar)

        self.acciones.addWidget(self.resumen, 1)
        self.acciones.addWidget(self.ocultar_ms)
        self.b_quitar = boton("Quitar las marcadas", peligro=True)
        self.b_quitar.hide()
        self.acciones.addWidget(self.grupo_buscar)
        self.acciones.addSpacing(4)
        self.acciones.addWidget(self.b_instalar)
        self.acciones.addWidget(self.b_quitar)
        self.capa.addLayout(self.acciones)
        self.terminar_capa()

        self.c_act.toggled.connect(lambda si: si and self._cambiar_vista(0))
        self.c_inst.toggled.connect(lambda si: si and self._cambiar_vista(1))
        self.c_viejos.toggled.connect(lambda si: si and self._cambiar_vista(2))
        self.b_quitar.clicked.connect(self.quitar_viejos)
        self.ocultar_ms.toggled.connect(lambda _: self._llenar_instalados())
        self.b_buscar.clicked.connect(self.buscar)
        self.b_instalar.clicked.connect(self.instalar)
        self.b_respaldar.clicked.connect(self.respaldar)
        self.b_restaurar.clicked.connect(self.restaurar)
        self.fuente.currentIndexChanged.connect(lambda _: self._cambio_fuente())

        if not sistema.es_admin():
            for b in (self.b_instalar, self.b_respaldar, self.b_restaurar, self.b_quitar):
                b.setToolTip("Necesita abrir NightkeeperPC como administrador.")

        # datos clave de la cabecera (se llenan cuando la pagina ya tiene los datos)
        self.cabecera.dato("dispositivos", "—", "Dispositivos", color=tema.APAGADO,
                           tooltip="Abre «Drivers instalados» para contarlos.")
        self.cabecera.dato("problemas", "—", "Problemas", color=tema.APAGADO,
                           tooltip="Abre «Drivers instalados» para revisarlos.")
        self.cabecera.dato("nuevos", "—", "Nuevos", color=tema.APAGADO,
                           tooltip="Pulsa «Buscar actualizaciones» para saberlo.")
        self._dato_fuente()
        # la raya que separa «Fuente» del dato anterior (para ocultarla junto con el dato)
        zona, v_fuente = self.cabecera.zona_datos, self.cabecera.datos["fuente"][0]
        self._raya_fuente = None
        for i in range(1, zona.count()):
            caja = zona.itemAt(i).layout()
            if caja is not None and caja.indexOf(v_fuente) >= 0:
                self._raya_fuente = zona.itemAt(i - 1).widget()
        self._es_compacto = None
        self._aviso_busqueda()

    # ------------------------------------------------------------ ventana chica
    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        compacto = self.width() < 1000
        if compacto != self._es_compacto:
            self._es_compacto = compacto
            self._compactar(compacto)

    def _compactar(self, si: bool):
        """En la ventana minima se acortan textos para que todo quepa sin cortarse."""
        textos = ((self.c_inst, "Drivers instalados", "Instalados"),
                  (self.b_kit, "Kit sin internet ▾", "Kit sin red ▾"),
                  (self.b_respaldar, "Respaldar drivers", "Respaldar"),
                  (self.b_restaurar, "Restaurar respaldo", "Restaurar"),
                  (self.b_buscar, "Buscar actualizaciones", "Buscar"))
        for w, largo, corto in textos:
            w.setText(corto if si else largo)
        self._txt_buscar = "Buscar" if si else "Buscar actualizaciones"
        if not self.actualizaciones and not self.vacio_act.isHidden():
            self._aviso_busqueda()      # el aviso nombra el boton con su texto actual
        self.etiqueta_fuente.setVisible(not si)
        # la fuente ya se ve en el selector de abajo: en chico se quita de la cabecera
        for w in (*self.cabecera.datos["fuente"], self._raya_fuente):
            if w is not None:
                w.setVisible(not si)

    # ------------------------------------------------------------ cabecera y avisos
    def _dato_fuente(self):
        catalogo = self.fuente.currentData() == "catalogo"
        self.cabecera.dato("fuente", "Catálogo" if catalogo else "Windows Update", "Fuente",
                           tooltip=self.fuente.toolTip())
        # el nombre de la fuente es texto, no cifra: un poco mas chico para que quepa
        self.cabecera.datos["fuente"][0].setStyleSheet(f"color: {C1}; font-size: 16px;")
        if getattr(self, "_es_compacto", None):
            # dato() lo vuelve a mostrar: en la ventana chica sigue oculto
            for w in (*self.cabecera.datos["fuente"], self._raya_fuente):
                if w is not None:
                    w.setVisible(False)

    def _cambio_fuente(self):
        self._dato_fuente()
        if not self.actualizaciones:
            # sin resultados en pantalla: la busqueda anterior solo vale para su propia fuente
            self.buscado = self.buscado and self.fuente.currentData() == self._buscado_en
            if not self.buscado:
                self.cabecera.dato("nuevos", "—", "Nuevos", color=tema.APAGADO,
                                   tooltip=f"Pulsa «{self._txt_buscar}» para saberlo.")
            self._aviso_busqueda()
            self._contar()

    def _aviso_busqueda(self, al_dia: bool | None = None):
        if self.buscado if al_dia is None else al_dia:
            self.vacio_act.poner("escudo", "Tus drivers están al día",
                                 f"{self._nombre_fuente(self._buscado_en)} no tiene versiones más "
                                 "nuevas que las tuyas. "
                                 "Puedes probar con la otra fuente.", tema.VERDE, "#0D9488")
        else:
            self.vacio_act.poner("drivers", "¿Hay drivers nuevos para tu PC?",
                                 f"Pulsa «{self._txt_buscar}» para revisar en "
                                 f"{self._nombre_fuente()}. Tarda de 30 segundos a 3 minutos y no "
                                 "instala nada hasta que tú lo digas.")

    def _cambiar_vista(self, vista: int):
        self.pilas.setCurrentIndex(vista)
        self.grupo_buscar.setVisible(vista == 0)
        for w in (self.b_buscar, self.b_instalar, self.fuente):
            w.setVisible(vista == 0)
        self.ocultar_ms.setVisible(vista == 1)
        self.b_quitar.setVisible(vista == 2)
        if vista == 0:
            self._contar()
        elif vista == 1:
            if not self.cargado:
                self.cargado = True
                self.cargar_instalados()
            else:
                self._llenar_instalados()
        elif not self.viejos_cargados:
            self.viejos_cargados = True
            self.cargar_viejos()
        else:
            self._contar_viejos()

    def _bloquear(self, si: bool):
        for w in (self.b_buscar, self.b_respaldar, self.b_restaurar, self.c_act, self.c_inst,
                  self.c_viejos, self.b_kit, self.fuente):
            w.setEnabled(not si)
        self.b_instalar.setEnabled(not si and bool(self._marcadas()))
        self.b_quitar.setEnabled(not si and bool(self._viejos_marcados()) and sistema.es_admin())

    # ------------------------------------------------------------ versiones viejas
    def cargar_viejos(self):
        self._bloquear(True)
        self.ocupado("Buscando versiones viejas de drivers…")
        en_fondo(lambda _: drivers.versiones_viejas(), self._llenar_viejos, self._fallo)

    def _llenar_viejos(self, lista):
        self.viejos = lista
        t = self.t_viejos
        t.blockSignals(True)
        t.clearContents()
        t.setRowCount(len(lista))
        for i, p in enumerate(lista):
            t.setItem(i, 0, celda(f"{p.original} · {p.proveedor}", check=True,
                                  tooltip=f"{p.inf} en el almacén de drivers de Windows"))
            t.setItem(i, 1, celda(p.clase))
            t.setItem(i, 2, celda(p.version))
            t.setItem(i, 3, celda(p.fecha or "—"))
            t.setItem(i, 4, celda(p.queda, color=tema.VERDE))
            t.setItem(i, 5, celda(sistema.tamano_legible(p.tamano), orden=p.tamano, derecha=True))
        t.blockSignals(False)
        if lista:
            self.vacio_viejos.hide()
        else:
            self.vacio_viejos.poner("escudo", "Nada que quitar",
                                    "Windows no guarda versiones viejas de drivers que ya no se usen.",
                                    tema.VERDE, "#0D9488")
        self._bloquear(False)
        self.libre("")
        self._contar_viejos()

    def _viejos_marcados(self) -> list[drivers.PaqueteViejo]:
        return [p for i, p in enumerate(self.viejos)
                if self.t_viejos.item(i, 0) and self.t_viejos.item(i, 0).checkState() == Qt.Checked]

    def _contar_viejos(self):
        if not self.c_viejos.isChecked():
            return
        m = self._viejos_marcados()
        if not self.viejos:
            self.resumen.setText("No hay versiones viejas de drivers guardadas: nada que quitar.")
        else:
            self.resumen.setText(
                f"{len(self.viejos)} versiones viejas que ya no usa ningún dispositivo · {len(m)} "
                f"marcadas · {sistema.tamano_legible(sum(p.tamano for p in m))}. La versión que "
                "usas se queda siempre.")
        self.b_quitar.setEnabled(bool(m) and sistema.es_admin() and self.c_act.isEnabled())

    def quitar_viejos(self):
        m = self._viejos_marcados()
        if not m or not preguntar(
                self, "Quitar versiones viejas",
                f"Se quitarán {len(m)} versiones viejas de drivers "
                f"({sistema.tamano_legible(sum(p.tamano for p in m))}). Antes se copia cada una a "
                "%LOCALAPPDATA%\\NightkeeperPC\\respaldos\\Drivers quitados (en esta PC, fuera "
                "de OneDrive): con «Restaurar respaldo» se devuelven.", si="Quitar", peligro=True):
            return
        self._bloquear(True)
        self.ocupado("Preparando…")
        en_fondo(lambda avisar: drivers.quitar_viejos(m, avisar), self._quitados, self._fallo,
                 lambda t: self.estado.setText(t), ocupado="Limpieza de versiones viejas de drivers")

    def _quitados(self, r):
        informe, liberado, respaldo = r
        self._bloquear(False)
        self.libre(f"Se liberaron {sistema.tamano_legible(liberado)}.")
        informar(self, "Versiones viejas", f"{informe}\n\nRespaldo en:\n{respaldo}")
        self.cargar_viejos()

    def _fallo(self, texto):
        self._bloquear(False)
        self.mostrar_fallo(texto)

    # ------------------------------------------------------------ instalados
    def cargar_instalados(self):
        self.ocupado("Leyendo drivers instalados…")
        en_fondo(lambda _: drivers.listar_drivers(), self._instalados, self._fallo)

    def _instalados(self, lista):
        self.lista = lista
        self.libre("")
        self._llenar_instalados()

    def _llenar_instalados(self):
        ocultar = self.ocultar_ms.isChecked()
        lista = [d for d in self.lista
                 if not (ocultar and d.proveedor.lower().startswith("microsoft") and not d.problema)]
        t = self.t_inst
        t.setSortingEnabled(False)
        t.clearContents()
        t.setRowCount(len(lista))
        for i, d in enumerate(lista):
            t.setItem(i, 0, celda(d.dispositivo, tooltip=f"{d.fabricante}\n{d.inf}".strip()))
            t.setItem(i, 1, celda(d.clase))
            t.setItem(i, 2, celda(d.proveedor))
            t.setItem(i, 3, celda(d.version))
            t.setItem(i, 4, celda(d.fecha or "—", orden=d.fecha))
            if d.problema:
                t.setItem(i, 5, celda(d.problema, orden=0, color=tema.ROJO))
            elif not d.firmado:
                t.setItem(i, 5, celda("Sin firma digital", orden=1, color=tema.AMBAR))
            else:
                t.setItem(i, 5, celda("Funciona", orden=2, color=tema.VERDE))
        t.setSortingEnabled(True)
        problemas = sum(1 for d in self.lista if d.problema)
        self.cabecera.dato("dispositivos", str(len(self.lista)), "Dispositivos",
                           tooltip="Drivers instalados en esta PC (contando los genéricos de Microsoft).")
        self.cabecera.dato("problemas", str(problemas), "Problemas",
                           color=tema.ROJO if problemas else tema.VERDE,
                           tooltip="Dispositivos que Windows marca con error." if problemas
                           else "Ningún dispositivo tiene errores.")
        if lista:
            self.vacio_inst.hide()
        else:
            self.vacio_inst.poner("drivers", "Sin drivers para mostrar",
                                  "Quita la marca de «Ocultar los drivers genéricos de Microsoft» "
                                  "para verlos todos.")
        self.resumen.setText(f"{len(lista)} drivers mostrados de {len(self.lista)}"
                             + (f" · {problemas} con problemas" if problemas else ""))

    # ------------------------------------------------------------ actualizaciones
    def _nombre_fuente(self, clave: str | None = None) -> str:
        clave = clave or self.fuente.currentData()
        return "el Catálogo de Microsoft" if clave == "catalogo" else "Windows Update"

    def buscar(self):
        self._bloquear(True)
        self.ocupado("Preparando…")
        self._buscado_en = self.fuente.currentData()
        f = drivers.buscar_en_catalogo if self._buscado_en == "catalogo" else drivers.buscar_actualizaciones
        en_fondo(f, self._encontradas, self._fallo, lambda t: self.estado.setText(t))

    def _encontradas(self, lista):
        self.actualizaciones = lista
        self.buscado = True
        self._sin_revisar = list(getattr(lista, "sin_revisar", []))
        t = self.t_act
        t.blockSignals(True)
        t.clearContents()
        t.setRowCount(len(lista))
        negrita = QFont(t.font())
        negrita.setBold(True)
        for i, a in enumerate(lista):
            # del Catalogo solo vienen marcados los que reemplazan un driver que ya tienes: los
            # «no instalado» son complementos que no tenías
            marcar = a.origen != "catalogo" or bool(a.tiene_version or a.tiene_fecha)
            t.setItem(i, 0, celda(a.dispositivo or a.titulo, check=marcar,
                                  tooltip=f"{a.titulo}\n{a.hwid_exacto or a.hwid}".strip()))
            if a.tiene_version or a.tiene_fecha:
                t.setItem(i, 1, celda(f"{a.tiene_version or '?'}  ·  {a.tiene_fecha or '?'}",
                                      color=tema.TENUE))
            else:
                t.setItem(i, 1, celda("— no instalado", tooltip=(
                    "No hay una versión instalada de este paquete. Suelen ser complementos "
                    "(extensiones, componentes de audio o del panel del fabricante).")))
            nueva = celda(f"{a.version or '?'}  ·  {a.fecha or '?'}", color=NUEVA,
                          tooltip="La versión que se instala si la marcas.")
            nueva.setFont(negrita)
            t.setItem(i, 2, nueva)
            t.setItem(i, 3, celda(a.clase, color=tema.SUAVE))
            t.setItem(i, 4, celda(sistema.tamano_legible(a.tamano) if a.tamano else "—",
                                  orden=a.tamano, derecha=True))
        t.blockSignals(False)
        self.cabecera.dato("nuevos", str(len(lista)), "Nuevos",
                           color="" if lista or self._sin_revisar else tema.VERDE,
                           tooltip=f"Drivers más nuevos que los tuyos en "
                                   f"{self._nombre_fuente(self._buscado_en)}.")
        faltan = self._sin_revisar
        if lista:
            self.vacio_act.hide()
        elif faltan:
            # no decir «al día» si hubo dispositivos que no se pudieron revisar
            self.vacio_act.poner("drivers", "No se pudo revisar todo",
                                 f"Lo que sí se revisó está al día, pero no se pudo revisar: "
                                 f"{self._lista_corta(faltan)}. Vuelve a buscar en un rato.")
        else:
            self._aviso_busqueda()
        self._bloquear(False)
        if faltan:
            self.libre(f"No se pudo revisar: {self._lista_corta(faltan)}. Vuelve a buscar.")
        else:
            self.libre("" if lista else f"{self._nombre_fuente(self._buscado_en)} no tiene drivers "
                       "más nuevos para esta computadora.")
        self._contar()

    @staticmethod
    def _lista_corta(nombres: list[str], tope: int = 5) -> str:
        return ", ".join(nombres[:tope]) + (f" y {len(nombres) - tope} más" if len(nombres) > tope else "")

    def _marcadas(self) -> list[drivers.Actualizacion]:
        return [a for i, a in enumerate(self.actualizaciones)
                if self.t_act.item(i, 0) and self.t_act.item(i, 0).checkState() == Qt.Checked]

    def _contar(self):
        if not self.c_act.isChecked():
            return
        if not self.actualizaciones:
            self.resumen.setText(
                f"Tus drivers están al día según {self._nombre_fuente(self._buscado_en)}."
                if self.buscado else "Todavía no has buscado. No se instala nada sin preguntarte.")
            self.b_instalar.setEnabled(False)
            return
        m = self._marcadas()
        self.resumen.setText(f"{len(self.actualizaciones)} drivers nuevos · {len(m)} marcados · "
                             f"{sistema.tamano_legible(sum(a.tamano for a in m))} a descargar"
                             + (f" · {len(self._sin_revisar)} sin revisar" if self._sin_revisar else ""))
        self.resumen.setToolTip("No se pudo revisar:\n" + "\n".join(self._sin_revisar)
                                if self._sin_revisar else "")
        self.b_instalar.setEnabled(bool(m) and self.b_buscar.isEnabled())

    def instalar(self):
        m = self._marcadas()
        catalogo = ("\n\nDel Catálogo: puede reemplazar el driver que puso el fabricante de tu "
                    "laptop o PC." if any(a.origen == "catalogo" for a in m) else "")
        if not m or not preguntar(
                self, "Instalar drivers",
                f"Se van a descargar e instalar {len(m)} drivers desde "
                f"{self._nombre_fuente(self._buscado_en)}.\n\n"
                "Antes se crea un punto de restauración. Puede que la pantalla parpadee o el "
                "sonido o la red se corten unos segundos mientras se instalan." + catalogo,
                si="Instalar"):
            return
        self._bloquear(True)
        self._nota_punto = ""
        self.ocupado("Creando punto de restauración…")
        en_fondo(lambda _: sistema.crear_punto_restauracion("NightkeeperPC: antes de actualizar drivers"),
                 lambda r: self._punto_listo(r, m), self._fallo, ocupado="Instalación de drivers")

    def _punto_listo(self, r, m):
        ok, mensaje = r
        if not ok and not self._seguir_sin_punto(mensaje):
            self._bloquear(False)
            self.libre("No se instaló nada.")
            return
        self._nota_punto = mensaje if ok else "No se creó punto de restauración (elegiste seguir sin él)."
        self.ocupado("Preparando…")
        en_fondo(lambda avisar: drivers.instalar(m, avisar), self._instaladas, self._fallo,
                 lambda t: self.estado.setText(t), ocupado="Instalación de drivers")

    def _seguir_sin_punto(self, mensaje: str) -> bool:
        """Pregunta si se sigue sin punto de restauración. «No» es la opción por defecto."""
        from PySide6.QtWidgets import QMessageBox
        caja = QMessageBox(QMessageBox.Warning, "Punto de restauración",
                           f"{mensaje}\n\n¿Seguir sin él?", parent=self)
        si = caja.addButton("Sí, seguir", QMessageBox.AcceptRole)
        no = caja.addButton("No", QMessageBox.RejectRole)
        caja.setDefaultButton(no)
        caja.setEscapeButton(no)
        caja.exec()
        return caja.clickedButton() is si

    def _instaladas(self, r: drivers.ResultadoInstalacion):
        self._bloquear(False)
        self.libre("Instalación terminada.")
        texto = f"Instalados: {len(r.instaladas)}"
        if self._nota_punto:
            texto += f"\n{self._nota_punto}"
        almacen = getattr(r, "solo_en_almacen", [])
        if almacen:
            texto += ("\n\nQuedaron guardados en Windows, pero el dispositivo sigue con su driver "
                      "de antes (Windows considera que el suyo es igual o mejor):\n"
                      + "\n".join(f"•  {x}" for x in almacen))
        if r.fallidas:
            texto += "\n\nNo se pudieron instalar:\n" + "\n".join(f"•  {x}" for x in r.fallidas)
        if r.reiniciar:
            texto += "\n\nReinicia la computadora para terminar."
        informar(self, "Drivers", texto,
                 error=not r.instaladas and not almacen and bool(r.fallidas))
        self.buscar()

    # ------------------------------------------------------------ kit sin internet
    def preparar_kit(self):
        from ..core import kit_red
        base = QFileDialog.getExistingDirectory(
            self, "¿Dónde preparar el kit? (la raíz de tu USB, junto al instalador)",
            str(sistema.carpeta_datos()))
        if not base or not preguntar(
                self, "Kit sin internet",
                f"Se bajarán del Catálogo de Microsoft Update los drivers de red de unos "
                f"{len(kit_red.CHIPS)} chips comunes de Wi-Fi y Ethernet (Intel, Realtek, MediaTek, "
                "Qualcomm, Broadcom y adaptadores USB) más los de esta PC: de 300 MB a 1 GB, tarda "
                f"varios minutos.\n\nQuedan en:\n{Path(base) / kit_red.CARPETA}", si="Preparar"):
            return
        self._bloquear(True)
        self.ocupado("Preparando…")
        en_fondo(lambda avisar: (kit_red.armar(Path(base), avisar), Path(base) / kit_red.CARPETA),
                 self._kit_listo, self._fallo,
                 lambda t: self.estado.setText(t))

    def _kit_listo(self, r):
        from ..core import kit_red
        m, carpeta = r
        self._bloquear(False)
        self.libre("Kit listo.")
        chips = sum(len(p["chips"]) for p in m["paquetes"])
        informar(self, "Kit sin internet",
                 f"{len(m['paquetes'])} paquetes para {chips} chips de red "
                 f"({sistema.tamano_legible(kit_red.tamano(carpeta))}).\n\nEn la PC sin red: copia junto "
                 "a la carpeta «Drivers de red» el instalador de NightkeeperPC y se instalan solos al "
                 "instalarlo; o abre NightkeeperPC → Drivers → Kit sin internet → Instalar kit."
                 + (f"\n\nSin driver en el catálogo: {len(m['sin_driver'])} chips (ver kit.json)."
                    if m["sin_driver"] else ""))
        sistema.abrir_en_explorador(carpeta)

    def instalar_kit(self):
        from ..core import kit_red
        carpeta = QFileDialog.getExistingDirectory(self, "Elige la carpeta «Drivers de red» del kit",
                                                   str(sistema.carpeta_datos()))
        if not carpeta:
            return
        c = Path(carpeta)
        if not any(c.glob("*.cab")) and not any((c / kit_red.CARPETA).glob("*.cab")):
            informar(self, "Kit sin internet", "Esa carpeta no tiene un kit de drivers.", error=True)
            return
        self._bloquear(True)
        self.ocupado("Instalando…")
        en_fondo(lambda avisar: kit_red.instalar(c, avisar),
                 lambda t: (self._bloquear(False), self.libre(""), informar(self, "Kit sin internet", t)),
                 self._fallo, lambda t: self.estado.setText(t), ocupado="Instalación del kit de red")

    # ------------------------------------------------------------ respaldo
    def respaldar(self):
        base = QFileDialog.getExistingDirectory(self, "¿Dónde guardar el respaldo de drivers?",
                                                str(sistema.carpeta_respaldos_pesados()))
        if not base:
            return
        destino = Path(base) / f"Drivers {time.strftime('%Y-%m-%d')}"
        self._bloquear(True)
        self.ocupado("Copiando drivers… (puede tardar unos minutos)")
        en_fondo(lambda _: drivers.respaldar(destino), lambda r: self._respaldo(r, destino), self._fallo)

    def _respaldo(self, r, destino):
        self._bloquear(False)
        ok, texto = r
        self.libre("Respaldo terminado." if ok else "")
        informar(self, "Respaldo de drivers", texto, error=not ok)
        if ok:
            sistema.abrir_en_explorador(destino)

    def restaurar(self):
        origen = QFileDialog.getExistingDirectory(self, "Elige la carpeta del respaldo de drivers",
                                                  str(sistema.carpeta_respaldos_pesados()))
        if not origen or not preguntar(
                self, "Restaurar drivers",
                f"Se instalarán todos los drivers que hay en:\n{origen}\n\n¿Continuar?", si="Instalar"):
            return
        self._bloquear(True)
        self.ocupado("Instalando drivers del respaldo…")
        en_fondo(lambda _: drivers.restaurar(Path(origen)), self._restaurado, self._fallo,
                 ocupado="Restauración de drivers")

    def _restaurado(self, r):
        self._bloquear(False)
        ok, texto = r
        self.libre("Restauración terminada." if ok else "")
        informar(self, "Restaurar drivers", texto, error=not ok)
