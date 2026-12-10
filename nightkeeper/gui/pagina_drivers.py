"""Drivers «bento»: la tarjeta protagonista con cuantos drivers nuevos hay (y el boton para buscarlos)
y, debajo, una tarjeta blanca con la lista de la vista elegida: actualizaciones, drivers instalados o
versiones viejas."""
from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QLabel,
                               QMenu, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget)

from ..core import drivers, sistema
from . import efectos, tema
from .comunes import (Cifra, Pagina, Tarjeta, boton, celda, chip, en_fondo, informar, preguntar,
                      sin_marco, tabla)

BAJO = 700      # alto del visor por debajo del cual la pagina se compacta
ANGOSTO = 1000  # ancho por debajo del cual se acortan los textos de los botones


def _tam(n: int) -> str:
    """Tamaño legible con coma decimal, como se escribe en español («1,2 GB»)."""
    return sistema.tamano_legible(n).replace(".", ",")


class _Vacio(QWidget):
    """Estado vacio encima de una tabla sin filas: el buho (si cabe), un titulo y una linea de ayuda."""

    def __init__(self, tabla_padre):
        super().__init__(tabla_padre)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        capa = QVBoxLayout(self)
        capa.setAlignment(Qt.AlignCenter)
        capa.setSpacing(6)
        self.mascota = QLabel()
        self.mascota.setAlignment(Qt.AlignCenter)
        self.mascota.setPixmap(efectos.pintar_mascota(84))
        self.titulo = QLabel()
        self.titulo.setObjectName("encabezado")
        self.titulo.setAlignment(Qt.AlignCenter)
        self.texto = QLabel()
        self.texto.setObjectName("tenue")
        self.texto.setAlignment(Qt.AlignCenter)
        self.texto.setWordWrap(True)
        capa.addWidget(self.mascota, 0, Qt.AlignHCenter)
        capa.addSpacing(6)
        capa.addWidget(self.titulo, 0, Qt.AlignHCenter)
        capa.addWidget(self.texto, 0, Qt.AlignHCenter)
        self._con_buho = True
        self._tabla = tabla_padre
        tabla_padre.installEventFilter(self)
        self.hide()

    def poner(self, titulo: str, texto: str, buho: bool = True):
        """`buho=False` para estados de espera («Leyendo…»): solo el texto."""
        self._con_buho = buho
        self.titulo.setText(titulo)
        self.texto.setText(texto)
        self._ajustar()
        self.show()
        self.raise_()

    def _ajustar(self):
        alto = self._tabla.horizontalHeader().height()
        libre = max(0, self._tabla.height() - alto)
        self.mascota.setVisible(self._con_buho and libre > 250)    # en ventanas bajas solo el texto
        # ancho fijo: sin esto el texto se envuelve en una columna muy angosta
        self.texto.setFixedWidth(min(460, max(200, self._tabla.width() - 60)))
        self.setGeometry(0, alto, self._tabla.width(), libre)

    def eventFilter(self, obj: QObject, ev: QEvent) -> bool:
        if obj is self._tabla and ev.type() in (QEvent.Resize, QEvent.Show):
            self._ajustar()
        return False


class PaginaDrivers(Pagina):
    def __init__(self):
        super().__init__("Drivers",
                         "Busca versiones nuevas, guarda un respaldo de los tuyos y quita las viejas "
                         "que ya no se usan.", seccion="drivers")
        self.lista: list[drivers.Driver] = []
        self.actualizaciones: list[drivers.Actualizacion] = []
        self.cargado = False
        self.buscado = False
        self.buscando = False
        self._sin_revisar: list[str] = []  # dispositivos que el Catalogo no pudo revisar
        self._buscado_en = "wu"          # fuente de la ultima busqueda (la de la tabla)
        self._txt_buscar = "Buscar drivers nuevos"
        self._nota_punto = ""            # como salio el punto de restauracion (va al informe)
        self._bajo: bool | None = None
        self._es_compacto: bool | None = None

        # ---------------------------------------------------- tarjeta protagonista
        self.heroe = Tarjeta(relleno=24)
        fila = QHBoxLayout()
        fila.setSpacing(24)
        self.heroe.capa.addLayout(fila)
        izq = QVBoxLayout()
        izq.setSpacing(4)
        self.h_titulo = QLabel("Actualizaciones de drivers")
        self.h_titulo.setObjectName("rotulo")
        self.cifra = Cifra("—", "", tema.T_CIFRA_XL)
        self.cifra.texto.setMinimumWidth(10)
        self.cifra.texto.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        izq.addWidget(self.h_titulo)
        izq.addWidget(self.cifra)
        fila.addLayout(izq, 1)

        der = QVBoxLayout()
        der.setSpacing(8)
        der.addStretch(1)
        self.fuente = QComboBox()
        self.fuente.addItem("Windows Update", "wu")
        self.fuente.addItem("Catálogo de Microsoft", "catalogo")
        self.fuente.setToolTip(
            "Windows Update: lo que Windows elegiría para tu PC (funciona aunque tengas las "
            "actualizaciones en pausa).\nCatálogo de Microsoft: busca cada dispositivo por internet "
            "sin usar el servicio de Windows Update y ofrece lo que sea más nuevo que lo tuyo.")
        self.fuente.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self.fuente.setAccessibleName("Buscar en")
        self.b_buscar = boton(self._txt_buscar, principal=True, icono="lupa")
        self.b_buscar.setToolTip("Busca drivers más nuevos en la fuente elegida. No instala nada.")
        busca = QHBoxLayout()
        busca.setSpacing(10)
        self.etiqueta_fuente = QLabel("Buscar en")
        self.etiqueta_fuente.setObjectName("tenue")
        self.etiqueta_fuente.setBuddy(self.fuente)
        busca.addWidget(self.etiqueta_fuente)
        busca.addWidget(self.fuente)
        busca.addWidget(self.b_buscar)
        der.addLayout(busca)
        self.h_nota = QLabel("No se instala nada sin preguntarte.")
        self.h_nota.setObjectName("tenue")
        self.h_nota.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        der.addWidget(self.h_nota)
        fila.addLayout(der)
        self.capa.addWidget(self.heroe)

        # ---------------------------------------------------- vistas y herramientas
        barra = QHBoxLayout()
        barra.setContentsMargins(tema.SOMBRA_MARGEN[0], 0, tema.SOMBRA_MARGEN[2], 0)
        barra.setSpacing(8)
        self.c_act, self.c_inst = chip("Actualizaciones"), chip("Drivers instalados")
        self.c_viejos = chip("Versiones viejas")
        self.c_viejos.setToolTip("Las versiones anteriores que Windows guarda cada vez que se "
                                 "actualiza un driver. Las de video pesan cerca de 1 GB cada una.")
        self.c_act.setChecked(True)
        g = QButtonGroup(self)
        for c in (self.c_act, self.c_inst, self.c_viejos):
            g.addButton(c)
            barra.addWidget(c)
        barra.addStretch(1)
        self.b_kit = boton("Kit sin internet ▾", fantasma=True)
        self.b_kit.setToolTip("Drivers de red (Wi-Fi y Ethernet) en una USB para PCs que se quedan "
                              "sin red después de formatear.")
        menu = QMenu(self.b_kit)
        menu.addAction("Preparar kit en una USB…", self.preparar_kit)
        menu.addAction("Instalar kit en esta PC…", self.instalar_kit)
        self.b_kit.clicked.connect(lambda: menu.exec(self.b_kit.mapToGlobal(self.b_kit.rect().bottomLeft())))
        self.b_respaldar = boton("Respaldar drivers", fantasma=True, icono="carpeta")
        self.b_restaurar = boton("Restaurar respaldo", fantasma=True, icono="historial")
        self.b_respaldar.setToolTip("Copia los drivers que tienes a una carpeta para reinstalarlos después.")
        self.b_restaurar.setToolTip("Instala los drivers de un respaldo que hiciste antes.")
        for b in (self.b_kit, self.b_respaldar, self.b_restaurar):
            barra.addWidget(b)
        self.capa.addLayout(barra)

        # ---------------------------------------------------- la lista (tarjeta blanca)
        self.hoja = Tarjeta(relleno=0)
        self.hoja.capa.setSpacing(0)
        self.pilas = QStackedWidget()
        # --- actualizaciones
        self.t_act = tabla(["Dispositivo", "Tienes", "Nueva", "Tipo", "Tamaño"], estirar=0)
        self.t_act.itemChanged.connect(lambda *_: self._contar())
        self.t_act.horizontalHeaderItem(2).setToolTip("La versión que te llega si la instalas (versión · fecha).")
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
        for t in (self.t_act, self.t_inst, self.t_viejos):
            sin_marco(t)
            self.pilas.addWidget(t)
        self.hoja.capa.addWidget(self.pilas, 1)
        self.vacio_act = _Vacio(self.t_act)
        self.vacio_inst = _Vacio(self.t_inst)
        self.vacio_viejos = _Vacio(self.t_viejos)

        # pie de la tarjeta: resumen de lo marcado y la accion de la vista
        self.acciones = QHBoxLayout()
        self.acciones.setContentsMargins(20, 12, 16, 14)
        self.acciones.setSpacing(12)
        self.resumen = QLabel("Cuando busques, aquí eliges qué instalar.")
        self.resumen.setObjectName("tenue")
        self.resumen.setWordWrap(True)
        self.ocultar_ms = QCheckBox("Ocultar los drivers genéricos de Microsoft")
        self.ocultar_ms.setChecked(True)
        self.ocultar_ms.hide()
        self.b_instalar = boton("Instalar las marcadas", principal=True)
        self.b_instalar.setEnabled(False)
        self.b_quitar = boton("Quitar las marcadas", peligro=True)
        self.b_quitar.hide()
        self.acciones.addWidget(self.resumen, 1)
        self.acciones.addWidget(self.ocultar_ms)
        self.acciones.addWidget(self.b_instalar)
        self.acciones.addWidget(self.b_quitar)
        self.hoja.capa.addLayout(self.acciones)
        self.capa.addWidget(self.hoja, 1)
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
        self.cabecera.dato("problemas", "—", "Con problemas", color=tema.APAGADO,
                           tooltip="Abre «Drivers instalados» para revisarlos.")
        self.cabecera.dato("viejas", "—", "En versiones viejas", color=tema.APAGADO,
                           tooltip="Abre «Versiones viejas» para medirlas.")
        for clave in ("dispositivos", "problemas", "viejas"):    # salen cuando hay datos de verdad
            self.cabecera.quitar_dato(clave)
        self._aviso_busqueda()
        self._pintar_heroe()
        self.estado.hide()

    # ------------------------------------------------------------ tamaño de la ventana
    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        compacto = self.width() < ANGOSTO
        if compacto != self._es_compacto:
            self._es_compacto = compacto
            self._compactar(compacto)
        self._acomodar_alto()

    def showEvent(self, ev):
        super().showEvent(ev)
        self._acomodar_alto()

    def eventFilter(self, obj, e):
        if obj is self.parentWidget() and e.type() == QEvent.Resize:
            self._acomodar_alto()
        return super().eventFilter(obj, e)

    def _compactar(self, si: bool):
        """En la ventana angosta se acortan textos para que todo quepa sin cortarse."""
        textos = ((self.c_inst, "Drivers instalados", "Instalados"),
                  (self.b_kit, "Kit sin internet ▾", "Kit sin red ▾"),
                  (self.b_respaldar, "Respaldar drivers", "Respaldar"),
                  (self.b_restaurar, "Restaurar respaldo", "Restaurar"),
                  (self.b_buscar, "Buscar drivers nuevos", "Buscar"))
        for w, largo, corto in textos:
            w.setText(corto if si else largo)
        self._txt_buscar = "Buscar" if si else "Buscar drivers nuevos"
        if not self.actualizaciones and not self.vacio_act.isHidden():
            self._aviso_busqueda()      # el aviso nombra el boton con su texto actual
        self.etiqueta_fuente.setVisible(not si)

    def _acomodar_alto(self):
        """En ventanas bajas la tarjeta protagonista se encoge para dejarle sitio a la lista. Se mira
        el alto del visor (dentro de Desplazable), no el de la pagina."""
        padre = self.parentWidget()
        if padre is not None and not getattr(self, "_mirando_padre", False):
            self._mirando_padre = True
            padre.installEventFilter(self)
        bajo = (padre.height() if padre is not None else self.height()) < BAJO
        if bajo == self._bajo:
            return
        self._bajo = bajo
        self.heroe.relleno(16 if bajo else 24)
        self.cifra.valor.setFont(tema.fuente(tema.T_CIFRA_L if bajo else tema.T_CIFRA_XL, 600, -1.5))
        self.h_nota.setVisible(not bajo)
        self.h_titulo.setVisible(not bajo)
        self.capa.setSpacing(8 if bajo else 12)
        self.capa.setContentsMargins(24, 2 if bajo else 6, 24, 8 if bajo else 16)
        self.acciones.setContentsMargins(20, 8 if bajo else 12, 16, 10 if bajo else 14)

    # ------------------------------------------------------------ barra de estado
    def ocupado(self, texto: str) -> None:
        super().ocupado(texto)
        self.estado.show()

    def libre(self, texto: str = "") -> None:
        super().libre(texto)
        self.estado.setVisible(bool(texto))     # sin nada que decir no ocupa lugar

    # ------------------------------------------------------------ tarjeta protagonista y avisos
    def _pintar_heroe(self):
        """La cifra protagonista: cuantos drivers nuevos hay en la ultima busqueda."""
        fuente = self._nombre_fuente(self._buscado_en if self.buscado else None)
        if self.buscando:
            self.cifra.poner("Buscando…", f"Reviso {self._nombre_fuente()}: tarda de 30 segundos a "
                                          "3 minutos.", color=tema.APAGADO)
            return
        n = len(self.actualizaciones)
        if n:
            peso = sum(a.tamano for a in self.actualizaciones)
            self.cifra.poner("1 driver nuevo" if n == 1 else f"{n} drivers nuevos",
                             f"Más recientes que los tuyos en {fuente}"
                             + (f" · {_tam(peso)} en total" if peso else "")
                             + (f" · {len(self._sin_revisar)} sin revisar" if self._sin_revisar else ""),
                             color="")
        elif self.buscado and self._sin_revisar:
            self.cifra.poner("0 drivers nuevos", f"Lo que revisé está al día, pero faltaron "
                                         f"{len(self._sin_revisar)} dispositivos. Vuelve a buscar en un rato.",
                             color="")
        elif self.buscado:
            self.cifra.poner("Al día", f"{fuente} no tiene versiones más nuevas que las tuyas.",
                             color=tema.VERDE)
        else:
            self.cifra.poner("Sin buscar", f"Reviso {fuente} y te enseño lo que haya para tu PC.",
                             color=tema.APAGADO)

    def _cambio_fuente(self):
        if not self.actualizaciones:
            # sin resultados en pantalla: la busqueda anterior solo vale para su propia fuente
            self.buscado = self.buscado and self.fuente.currentData() == self._buscado_en
            self._aviso_busqueda()
            self._contar()
            self._pintar_heroe()

    def _aviso_busqueda(self, al_dia: bool | None = None):
        if self.buscado if al_dia is None else al_dia:
            self.vacio_act.poner("Tus drivers están al día",
                                 f"{self._nombre_fuente(self._buscado_en)} no tiene versiones más "
                                 "nuevas que las tuyas. Puedes probar con la otra fuente.")
        else:
            self.vacio_act.poner("¿Hay drivers nuevos para tu PC?",
                                 f"Pulsa «{self._txt_buscar}» para revisar en "
                                 f"{self._nombre_fuente()}. Tarda de 30 segundos a 3 minutos y no "
                                 "instala nada hasta que tú lo digas.")

    def _cambiar_vista(self, vista: int):
        self.pilas.setCurrentIndex(vista)
        self.b_instalar.setVisible(vista == 0)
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
        if not self.viejos:
            self.vacio_viejos.poner("Buscando versiones viejas…",
                                    "Reviso el almacén de drivers de Windows. Tarda unos segundos.",
                                    buho=False)

        def mal(texto):
            self.viejos_cargados = False          # al volver a la vista se intenta otra vez
            if not self.viejos:
                self.vacio_viejos.poner("No pude revisar las versiones viejas",
                                        "Vuelve a abrir esta vista para intentarlo otra vez.")
            self._fallo(texto)
        en_fondo(lambda _: drivers.versiones_viejas(), self._llenar_viejos, mal)

    def _llenar_viejos(self, lista):
        lista = sorted(lista, key=lambda p: p.tamano or 0, reverse=True)     # lo que mas pesa arriba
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
            t.setItem(i, 4, celda(p.queda, tooltip="La versión que usas: esta no se toca."))
            t.setItem(i, 5, celda(_tam(p.tamano), orden=p.tamano, derecha=True))
        t.blockSignals(False)
        if lista:
            self.vacio_viejos.hide()
        else:
            self.vacio_viejos.poner("Nada que quitar",
                                    "Windows no guarda versiones viejas de drivers que ya no se usen.")
        total = sum(p.tamano for p in lista)
        self.cabecera.dato("viejas", _tam(total) if lista else "0", "En versiones viejas", color="",
                           tooltip=f"{len(lista)} versiones viejas que ya no usa ningún dispositivo."
                           if lista else "No hay versiones viejas guardadas.")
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
            self.resumen.setText("No hay versiones viejas guardadas: nada que quitar.")
        else:
            self.resumen.setText(
                f"{len(self.viejos)} versiones viejas que ya no usa ningún dispositivo · {len(m)} "
                f"marcadas · {_tam(sum(p.tamano for p in m))}. La versión que "
                "usas se queda siempre.")
        self.b_quitar.setEnabled(bool(m) and sistema.es_admin() and self.c_act.isEnabled())

    def quitar_viejos(self):
        m = self._viejos_marcados()
        if not m or not preguntar(
                self, "Quitar versiones viejas",
                f"Se quitarán {len(m)} versiones viejas de drivers "
                f"({_tam(sum(p.tamano for p in m))}). Antes se copia cada una a "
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
        self.libre(f"Se liberaron {_tam(liberado)}.")
        informar(self, "Versiones viejas", f"{informe}\n\nRespaldo en:\n{respaldo}")
        self.cargar_viejos()

    def _fallo(self, texto):
        self._bloquear(False)
        self.mostrar_fallo(texto)

    # ------------------------------------------------------------ instalados
    def cargar_instalados(self):
        self.ocupado("Leyendo drivers instalados…")
        if not self.lista:
            self.vacio_inst.poner("Leyendo tus drivers…", "Tarda unos segundos.", buho=False)

        def mal(texto):
            self.cargado = False                  # al volver a la vista se intenta otra vez
            if not self.lista:
                self.vacio_inst.poner("No pude leer tus drivers",
                                      "Vuelve a abrir esta vista para intentarlo otra vez.")
            self._fallo(texto)
        en_fondo(lambda _: drivers.listar_drivers(), self._instalados, mal)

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
        self.cabecera.dato("dispositivos", str(len(self.lista)), "Dispositivos", color="",
                           tooltip="Drivers instalados en esta PC (contando los genéricos de Microsoft).")
        self.cabecera.dato("problemas", str(problemas), "Con problemas",
                           color=tema.ROJO if problemas else tema.VERDE,
                           tooltip="Dispositivos que Windows marca con error." if problemas
                           else "Ningún dispositivo tiene errores.")
        if lista:
            self.vacio_inst.hide()
        else:
            self.vacio_inst.poner("Sin drivers para mostrar",
                                  "Quita la marca de «Ocultar los drivers genéricos de Microsoft» "
                                  "para verlos todos.")
        if self.c_inst.isChecked():
            self.resumen.setText(f"Ves {len(lista)} de {len(self.lista)} drivers"
                                 + (f" · {problemas} con problemas" if problemas else
                                    " · todos funcionan bien"))

    # ------------------------------------------------------------ actualizaciones
    def _nombre_fuente(self, clave: str | None = None) -> str:
        clave = clave or self.fuente.currentData()
        return "el Catálogo de Microsoft" if clave == "catalogo" else "Windows Update"

    def buscar(self):
        self._bloquear(True)
        self.ocupado("Preparando…")
        self._buscado_en = self.fuente.currentData()
        self.buscando = True
        self._pintar_heroe()
        if not self.actualizaciones:
            self.vacio_act.poner(f"Buscando en {self._nombre_fuente()}…",
                                 "Tarda de 30 segundos a 3 minutos. Puedes seguir usando la PC.",
                                 buho=False)
        f = drivers.buscar_en_catalogo if self._buscado_en == "catalogo" else drivers.buscar_actualizaciones
        en_fondo(f, self._encontradas, self._fallo_busqueda, lambda t: self.estado.setText(t))

    def _fallo_busqueda(self, texto):
        self.buscando = False
        self._pintar_heroe()
        if not self.actualizaciones:
            self.vacio_act.poner("No pude terminar la búsqueda",
                                 "Revisa tu conexión a internet y vuelve a intentarlo.")
        self._fallo(texto)

    def _encontradas(self, lista):
        self._sin_revisar = list(getattr(lista, "sin_revisar", []))
        lista = sorted(lista, key=lambda a: a.tamano or 0, reverse=True)     # lo que mas pesa arriba
        self.actualizaciones = lista
        self.buscado = True
        self.buscando = False
        t = self.t_act
        t.blockSignals(True)
        t.clearContents()
        t.setRowCount(len(lista))
        negrita = QFont(t.font())
        negrita.setWeight(QFont.DemiBold)
        for i, a in enumerate(lista):
            # del Catalogo solo vienen marcados los que reemplazan un driver que ya tienes: los
            # «no instalado» son complementos que no tenías
            marcar = a.origen != "catalogo" or bool(a.tiene_version or a.tiene_fecha)
            t.setItem(i, 0, celda(a.dispositivo or a.titulo, check=marcar,
                                  tooltip=f"{a.titulo}\n{a.hwid_exacto or a.hwid}".strip()))
            if a.tiene_version or a.tiene_fecha:
                t.setItem(i, 1, celda(f"{a.tiene_version or '?'}  ·  {a.tiene_fecha or '?'}",
                                      color=tema.SECUNDARIO))
            else:
                t.setItem(i, 1, celda("— no instalado", tooltip=(
                    "No hay una versión instalada de este paquete. Suelen ser complementos "
                    "(extensiones, componentes de audio o del panel del fabricante).")))
            nueva = celda(f"{a.version or '?'}  ·  {a.fecha or '?'}", color=tema.TEXTO,
                          tooltip="La versión que se instala si la marcas.")
            nueva.setFont(negrita)
            t.setItem(i, 2, nueva)
            t.setItem(i, 3, celda(a.clase, color=tema.SECUNDARIO))
            t.setItem(i, 4, celda(_tam(a.tamano) if a.tamano else "—",
                                  orden=a.tamano, derecha=True))
        t.blockSignals(False)
        faltan = self._sin_revisar
        if lista:
            self.vacio_act.hide()
        elif faltan:
            # no decir «al día» si hubo dispositivos que no se pudieron revisar
            self.vacio_act.poner("No pude revisar todo",
                                 f"Lo que sí se revisó está al día, pero no se pudo revisar: "
                                 f"{self._lista_corta(faltan)}. Vuelve a buscar en un rato.")
        else:
            self._aviso_busqueda()
        self._pintar_heroe()
        self._bloquear(False)
        if faltan:
            self.libre(f"No se pudo revisar: {self._lista_corta(faltan)}. Vuelve a buscar.")
        else:
            self.libre("")       # la tarjeta de arriba ya lo dice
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
                "Nada por instalar: ya tienes lo más reciente."
                if self.buscado else "Cuando busques, aquí eliges qué instalar.")
            self.b_instalar.setEnabled(False)
            return
        m = self._marcadas()
        self.resumen.setText(f"{len(m)} de {len(self.actualizaciones)} marcados · "
                             f"{_tam(sum(a.tamano for a in m))} por descargar"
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
                 f"({_tam(kit_red.tamano(carpeta))}).\n\nEn la PC sin red: copia junto "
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
