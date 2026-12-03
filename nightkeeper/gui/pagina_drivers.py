from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QButtonGroup, QCheckBox, QFileDialog, QHBoxLayout, QLabel, QStackedWidget

from ..core import drivers, sistema
from . import tema
from .comunes import Pagina, boton, celda, chip, en_fondo, informar, preguntar, tabla


class PaginaDrivers(Pagina):
    def __init__(self):
        super().__init__("Drivers",
                         "Busca drivers nuevos en Windows Update (la fuente oficial de los fabricantes "
                         "para Windows) y respalda los que tienes para poder reinstalarlos.")
        self.lista: list[drivers.Driver] = []
        self.actualizaciones: list[drivers.Actualizacion] = []
        self.cargado = False
        self.buscado = False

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
        self.t_act = tabla(["Driver", "Tipo", "Fecha", "Tamaño"], estirar=0)
        self.t_act.itemChanged.connect(lambda *_: self._contar())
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

        self.acciones = QHBoxLayout()
        self.resumen = QLabel("Pulsa «Buscar actualizaciones». Tarda de 30 segundos a 3 minutos.")
        self.resumen.setObjectName("tenue")
        self.resumen.setWordWrap(True)
        self.ocultar_ms = QCheckBox("Ocultar los drivers genéricos de Microsoft")
        self.ocultar_ms.setChecked(True)
        self.ocultar_ms.hide()
        self.b_buscar = boton("Buscar actualizaciones")
        self.b_instalar = boton("Instalar las marcadas", principal=True)
        self.b_instalar.setEnabled(False)
        self.acciones.addWidget(self.resumen, 1)
        self.acciones.addWidget(self.ocultar_ms)
        self.b_quitar = boton("Quitar las marcadas", peligro=True)
        self.b_quitar.hide()
        self.acciones.addWidget(self.b_buscar)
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

        if not sistema.es_admin():
            for b in (self.b_instalar, self.b_respaldar, self.b_restaurar, self.b_quitar):
                b.setToolTip("Necesita abrir NightkeeperPC como administrador.")

    def _cambiar_vista(self, vista: int):
        self.pilas.setCurrentIndex(vista)
        for w in (self.b_buscar, self.b_instalar):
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
                  self.c_viejos, self.b_kit):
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
                "Documentos\\NightkeeperPC\\Drivers quitados: con «Restaurar respaldo» se "
                "devuelven.", si="Quitar"):
            return
        self._bloquear(True)
        self.ocupado("Preparando…")
        en_fondo(lambda avisar: drivers.quitar_viejos(m, avisar), self._quitados, self._fallo,
                 lambda t: self.estado.setText(t))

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
        self.resumen.setText(f"{len(lista)} drivers mostrados de {len(self.lista)}"
                             + (f" · {problemas} con problemas" if problemas else ""))

    # ------------------------------------------------------------ actualizaciones
    def buscar(self):
        self._bloquear(True)
        self.ocupado("Preguntando a Windows Update… (puede tardar unos minutos)")
        en_fondo(lambda _: drivers.buscar_actualizaciones(), self._encontradas, self._fallo)

    def _encontradas(self, lista):
        self.actualizaciones = lista
        self.buscado = True
        t = self.t_act
        t.blockSignals(True)
        t.clearContents()
        t.setRowCount(len(lista))
        for i, a in enumerate(lista):
            t.setItem(i, 0, celda(a.titulo, check=True, tooltip=f"{a.fabricante} · {a.modelo}"))
            t.setItem(i, 1, celda(a.clase))
            t.setItem(i, 2, celda(a.fecha or "—"))
            t.setItem(i, 3, celda(sistema.tamano_legible(a.tamano) if a.tamano else "—",
                                  derecha=True))
        t.blockSignals(False)
        self._bloquear(False)
        self.libre("" if lista else "Windows Update no tiene drivers nuevos para esta computadora.")
        self._contar()

    def _marcadas(self) -> list[drivers.Actualizacion]:
        return [a for i, a in enumerate(self.actualizaciones)
                if self.t_act.item(i, 0) and self.t_act.item(i, 0).checkState() == Qt.Checked]

    def _contar(self):
        if not self.c_act.isChecked():
            return
        if not self.actualizaciones:
            self.resumen.setText("Tus drivers están al día según Windows Update." if self.buscado else
                                 "Pulsa «Buscar actualizaciones». Tarda de 30 segundos a 3 minutos.")
            self.b_instalar.setEnabled(False)
            return
        m = self._marcadas()
        self.resumen.setText(f"{len(self.actualizaciones)} drivers nuevos · {len(m)} marcados · "
                             f"{sistema.tamano_legible(sum(a.tamano for a in m))} a descargar")
        self.b_instalar.setEnabled(bool(m) and self.b_buscar.isEnabled())

    def instalar(self):
        m = self._marcadas()
        if not m or not preguntar(
                self, "Instalar drivers",
                f"Se van a descargar e instalar {len(m)} drivers desde Windows Update.\n\n"
                "Antes se crea un punto de restauración. Puede que la pantalla parpadee o el "
                "sonido o la red se corten unos segundos mientras se instalan.", si="Instalar"):
            return
        self._bloquear(True)

        def trabajo(avisar):
            avisar("Creando punto de restauración…")
            sistema.crear_punto_restauracion("NightkeeperPC: antes de actualizar drivers")
            avisar(f"Descargando e instalando {len(m)} drivers…")
            return drivers.instalar_actualizaciones([a.id for a in m])

        self.ocupado("Preparando…")
        en_fondo(trabajo, self._instaladas, self._fallo, lambda t: self.estado.setText(t))

    def _instaladas(self, r: drivers.ResultadoInstalacion):
        self._bloquear(False)
        self.libre("Instalación terminada.")
        texto = f"Instalados: {len(r.instaladas)}"
        if r.fallidas:
            texto += "\n\nNo se pudieron instalar:\n" + "\n".join(f"•  {x}" for x in r.fallidas)
        if r.reiniciar:
            texto += "\n\nReinicia la computadora para terminar."
        informar(self, "Drivers", texto, error=not r.instaladas and bool(r.fallidas))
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
                 self._fallo, lambda t: self.estado.setText(t))

    # ------------------------------------------------------------ respaldo
    def respaldar(self):
        base = QFileDialog.getExistingDirectory(self, "¿Dónde guardar el respaldo de drivers?",
                                                str(sistema.carpeta_datos()))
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
                                                  str(sistema.carpeta_datos()))
        if not origen or not preguntar(
                self, "Restaurar drivers",
                f"Se instalarán todos los drivers que hay en:\n{origen}\n\n¿Continuar?", si="Instalar"):
            return
        self._bloquear(True)
        self.ocupado("Instalando drivers del respaldo…")
        en_fondo(lambda _: drivers.restaurar(Path(origen)), self._restaurado, self._fallo)

    def _restaurado(self, r):
        self._bloquear(False)
        ok, texto = r
        self.libre("Restauración terminada." if ok else "")
        informar(self, "Restaurar drivers", texto, error=not ok)
