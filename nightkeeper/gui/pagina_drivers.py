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
        super().__init__("Drivers", "",
                         seccion="drivers")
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
            "Windows Update: los drivers que Windows ofrece para esta PC. Funciona aunque las "
            "actualizaciones estén en pausa.\nCatálogo de Microsoft: busca cada dispositivo en el "
            "sitio de Microsoft, sin pasar por Windows Update. Puede ofrecer versiones más recientes.")
        self.fuente.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self.fuente.setAccessibleName("Buscar en")
        self.b_buscar = boton(self._txt_buscar, principal=True, icono="lupa")
        self.b_buscar.setToolTip("Buscar en la fuente elegida. No se instala nada sin preguntarte.")
        busca = QHBoxLayout()
        busca.setSpacing(10)
        self.etiqueta_fuente = QLabel("Buscar en")
        self.etiqueta_fuente.setObjectName("tenue")
        self.etiqueta_fuente.setBuddy(self.fuente)
        busca.addWidget(self.etiqueta_fuente)
        busca.addWidget(self.fuente)
        busca.addWidget(self.b_buscar)
        der.addLayout(busca)
        fila.addLayout(der)
        self.capa.addWidget(self.heroe)

        # ---------------------------------------------------- vistas y herramientas
        barra = QHBoxLayout()
        barra.setContentsMargins(tema.SOMBRA_MARGEN[0], 0, tema.SOMBRA_MARGEN[2], 0)
        barra.setSpacing(8)
        self.c_act, self.c_inst = chip("Actualizaciones"), chip("Drivers instalados")
        self.c_viejos = chip("Versiones viejas")
        self.c_viejos.setToolTip("Copias de drivers anteriores que Windows guarda al actualizar. "
                                 "Las de la tarjeta de video ocupan cerca de 1 GB cada una.")
        self.c_act.setChecked(True)
        g = QButtonGroup(self)
        for c in (self.c_act, self.c_inst, self.c_viejos):
            g.addButton(c)
            barra.addWidget(c)
        barra.addStretch(1)
        self.b_kit = boton("Kit sin internet ▾", fantasma=True)
        self.b_kit.setToolTip("Drivers de red (Wi-Fi y cable) en una USB, para una PC que se queda "
                              "sin internet después de formatear.")
        menu = QMenu(self.b_kit)
        menu.addAction("Preparar kit en una USB…", self.preparar_kit)
        menu.addAction("Instalar kit en esta PC…", self.instalar_kit)
        self.b_kit.clicked.connect(lambda: menu.exec(self.b_kit.mapToGlobal(self.b_kit.rect().bottomLeft())))
        self.b_respaldar = boton("Respaldar drivers", fantasma=True, icono="carpeta")
        self.b_restaurar = boton("Restaurar respaldo", fantasma=True, icono="historial")
        self.b_respaldar.setToolTip("Guardar una copia de los drivers instalados en una carpeta, para reinstalarlos "
                                    "después de formatear.")
        self.b_restaurar.setToolTip("Reinstalar los drivers de una copia guardada antes.")
        for b in (self.b_kit, self.b_respaldar, self.b_restaurar):
            barra.addWidget(b)
        self.capa.addLayout(barra)

        # ---------------------------------------------------- la lista (tarjeta blanca)
        self.hoja = Tarjeta(relleno=0)
        self.hoja.capa.setSpacing(0)
        self.pilas = QStackedWidget()
        # --- actualizaciones
        self.t_act = tabla(["Dispositivo", "Instalada", "Nueva", "Tipo", "Tamaño"], estirar=0)
        self.t_act.itemChanged.connect(lambda *_: self._contar())
        self.t_act.horizontalHeaderItem(2).setToolTip("Versión y fecha del driver nuevo.")
        # --- instalados
        self.t_inst = tabla(["Dispositivo", "Tipo", "Proveedor", "Versión", "Fecha", "Estado"],
                            estirar=0)
        self.t_inst.setSortingEnabled(True)
        # --- versiones viejas
        self.t_viejos = tabla(["Driver", "Tipo", "Versión vieja", "Fecha", "Se queda", "Tamaño"],
                              estirar=0)
        self.t_viejos.horizontalHeaderItem(4).setToolTip("Versión en uso, que no se toca.")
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
        self.resumen = QLabel("")
        self.resumen.setObjectName("tenue")
        self.resumen.setWordWrap(True)
        self.ocultar_ms = QCheckBox("Ocultar los drivers básicos de Windows")
        self.ocultar_ms.setToolTip("Los drivers genéricos de Microsoft que trae Windows. Los que "
                                   "tienen problemas se muestran siempre.")
        self.ocultar_ms.setChecked(True)
        self.ocultar_ms.hide()
        self.b_instalar = boton("Instalar lo marcado", principal=True)
        self.b_instalar.setEnabled(False)
        self.b_quitar = boton("Quitar lo marcado", peligro=True)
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
                b.setToolTip("Abre NightkeeperPC como administrador para usar esto.")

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
            self.cifra.poner("Buscando…", f"En {self._nombre_fuente()} · de 30 segundos a 3 minutos",
                             color=tema.APAGADO)
            return
        n = len(self.actualizaciones)
        if n:
            peso = sum(a.tamano for a in self.actualizaciones)
            self.cifra.poner("1 driver nuevo" if n == 1 else f"{n} drivers nuevos",
                             f"En {fuente}"
                             + (f" · {_tam(peso)} en total" if peso else "")
                             + (f" · {len(self._sin_revisar)} sin revisar" if self._sin_revisar else ""),
                             color="")
        elif self.buscado and self._sin_revisar:
            self.cifra.poner("0 drivers nuevos", f"{len(self._sin_revisar)} dispositivos sin revisar",
                             color="")
        elif self.buscado:
            self.cifra.poner("Al día", f"Sin versiones nuevas en {fuente}",
                             color=tema.VERDE)
        else:
            self.cifra.poner("Sin buscar", "",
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
            otra = self._nombre_fuente("wu" if self._buscado_en == "catalogo" else "catalogo")
            self.vacio_act.poner("Drivers al día", f"{otra[0].upper()}{otra[1:]} puede tener otras versiones.")
        else:
            self.vacio_act.poner("Sin buscar",
                                 f"Buscar en {self._nombre_fuente()} tarda de 30 segundos a 3 minutos.")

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
            self.vacio_viejos.poner("Buscando versiones viejas…", "", buho=False)

        def mal(texto):
            self.viejos_cargados = False          # al volver a la vista se intenta otra vez
            if not self.viejos:
                self.vacio_viejos.poner("No se pudieron leer las versiones viejas",
                                        "Se reintenta al volver a abrir esta vista.")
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
                                  tooltip=f"{p.inf} en la carpeta de drivers de Windows (DriverStore)"))
            t.setItem(i, 1, celda(p.clase))
            t.setItem(i, 2, celda(p.version))
            t.setItem(i, 3, celda(p.fecha or "—"))
            t.setItem(i, 4, celda(p.queda, tooltip="Versión en uso. No se quita."))
            t.setItem(i, 5, celda(_tam(p.tamano), orden=p.tamano, derecha=True))
        t.blockSignals(False)
        if lista:
            self.vacio_viejos.hide()
        else:
            self.vacio_viejos.poner("Nada que quitar",
                                    "Windows no guarda copias viejas sin usar.")
        total = sum(p.tamano for p in lista)
        self.cabecera.dato("viejas", _tam(total) if lista else "0", "En versiones viejas", color="",
                           tooltip=f"{len(lista)} copias viejas que ningún dispositivo usa."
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
            self.resumen.setText("")
            self.resumen.setToolTip("")
        else:
            self.resumen.setText(
                f"{len(m)} de {len(self.viejos)} marcadas · {_tam(sum(p.tamano for p in m))}")
            self.resumen.setToolTip("La versión en uso nunca se quita.")
        self.b_quitar.setEnabled(bool(m) and sistema.es_admin() and self.c_act.isEnabled())

    def quitar_viejos(self):
        m = self._viejos_marcados()
        if not m or not preguntar(
                self, "Quitar versiones viejas",
                f"Se borrarán {len(m)} copias viejas de drivers que ningún dispositivo usa "
                f"({_tam(sum(p.tamano for p in m))}). Antes se guarda una copia de cada una en "
                "la carpeta de respaldos de NightkeeperPC («Drivers quitados»); se pueden "
                "reinstalar con «Restaurar respaldo».", si="Quitar", peligro=True):
            return
        self._bloquear(True)
        self.ocupado("Preparando…")
        en_fondo(lambda avisar: drivers.quitar_viejos(m, avisar), self._quitados, self._fallo,
                 lambda t: self.estado.setText(t), ocupado="Limpieza de versiones viejas de drivers")

    def _quitados(self, r):
        informe, liberado, respaldo = r
        self._bloquear(False)
        self.libre(f"Se liberaron {_tam(liberado)}.")
        informar(self, "Versiones viejas", f"{informe}\n\nCopia guardada en:\n{respaldo}")
        self.cargar_viejos()

    def _fallo(self, texto):
        self._bloquear(False)
        self.mostrar_fallo(texto)

    # ------------------------------------------------------------ instalados
    def cargar_instalados(self):
        self.ocupado("Leyendo drivers instalados…")
        if not self.lista:
            self.vacio_inst.poner("Leyendo drivers…", "", buho=False)

        def mal(texto):
            self.cargado = False                  # al volver a la vista se intenta otra vez
            if not self.lista:
                self.vacio_inst.poner("No se pudieron leer los drivers",
                                      "Se reintenta al volver a abrir esta vista.")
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
                t.setItem(i, 5, celda("Sin firma digital", orden=1, color=tema.AMBAR,
                                      tooltip="Windows no puede comprobar quién hizo este driver."))
            else:
                t.setItem(i, 5, celda("Funciona", orden=2, color=tema.VERDE))
        t.setSortingEnabled(True)
        problemas = sum(1 for d in self.lista if d.problema)
        self.cabecera.dato("dispositivos", str(len(self.lista)), "Dispositivos", color="",
                           tooltip="Drivers instalados, incluidos los básicos de Windows.")
        self.cabecera.dato("problemas", str(problemas), "Con problemas",
                           color=tema.ROJO if problemas else tema.VERDE,
                           tooltip="Dispositivos que Windows marca con error." if problemas
                           else "Ningún dispositivo tiene errores.")
        if lista:
            self.vacio_inst.hide()
        else:
            self.vacio_inst.poner("Sin drivers para mostrar",
                                  "Los drivers básicos de Windows están ocultos.")
        if self.c_inst.isChecked():
            self.resumen.setToolTip("")
            self.resumen.setText(f"{len(lista)} de {len(self.lista)} drivers"
                                 + (f" · {problemas} con problemas" if problemas else ""))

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
            self.vacio_act.poner(f"Buscando en {self._nombre_fuente()}…", "", buho=False)
        f = drivers.buscar_en_catalogo if self._buscado_en == "catalogo" else drivers.buscar_actualizaciones
        en_fondo(f, self._encontradas, self._fallo_busqueda, lambda t: self.estado.setText(t))

    def _fallo_busqueda(self, texto):
        self.buscando = False
        self._pintar_heroe()
        if not self.actualizaciones:
            self.vacio_act.poner("Búsqueda incompleta",
                                 "Revisa la conexión a internet.")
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
                t.setItem(i, 1, celda("No instalado", tooltip=(
                    "Sin versión instalada. Suele ser un complemento: extensión, componente "
                    "de audio o panel del fabricante.")))
            nueva = celda(f"{a.version or '?'}  ·  {a.fecha or '?'}", color=tema.TEXTO,
                          tooltip="Versión que se instala.")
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
            self.vacio_act.poner("Búsqueda incompleta",
                                 f"Lo revisado está al día. Sin revisar: "
                                 f"{self._lista_corta(faltan)}.")
        else:
            self._aviso_busqueda()
        self._pintar_heroe()
        self._bloquear(False)
        if faltan:
            self.libre(f"Sin revisar: {self._lista_corta(faltan)}.")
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
            self.resumen.setText("")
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
        catalogo = ("\n\nLos del Catálogo pueden reemplazar el driver que puso el fabricante de "
                    "tu equipo."
                    if any(a.origen == "catalogo" for a in m) else "")
        if not m or not preguntar(
                self, "Instalar drivers",
                f"Se van a descargar e instalar {len(m)} drivers desde "
                f"{self._nombre_fuente(self._buscado_en)}.\n\n"
                "Antes se crea un punto de restauración, una copia de Windows para regresar a "
                "como estaba si algo sale mal. Durante la instalación la pantalla puede parpadear y "
                "el sonido o internet cortarse unos segundos." + catalogo,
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
        self._nota_punto = mensaje if ok else "Sin punto de restauración (se continuó sin él)."
        self.ocupado("Preparando…")
        en_fondo(lambda avisar: drivers.instalar(m, avisar), self._instaladas, self._fallo,
                 lambda t: self.estado.setText(t), ocupado="Instalación de drivers")

    def _seguir_sin_punto(self, mensaje: str) -> bool:
        """Pregunta si se sigue sin punto de restauración. «No» es la opción por defecto."""
        from PySide6.QtWidgets import QMessageBox
        caja = QMessageBox(QMessageBox.Warning, "Punto de restauración",
                           f"{mensaje}\n\nSin él no hay forma rápida de regresar si un driver falla. "
                           "¿Seguir de todos modos?", parent=self)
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
            texto += ("\n\nSe guardaron en Windows, pero el dispositivo sigue con su driver de "
                      "antes porque Windows lo considera igual o mejor:\n"
                      + "\n".join(f"•  {x}" for x in almacen))
        if r.fallidas:
            texto += "\n\nNo se pudieron instalar:\n" + "\n".join(f"•  {x}" for x in r.fallidas)
        if r.reiniciar:
            texto += "\n\nFalta reiniciar la PC para terminar."
        informar(self, "Drivers", texto,
                 error=not r.instaladas and not almacen and bool(r.fallidas))
        self.buscar()

    # ------------------------------------------------------------ kit sin internet
    def preparar_kit(self):
        from ..core import kit_red
        base = QFileDialog.getExistingDirectory(
            self, "Carpeta del kit (raíz de la USB, junto al instalador)",
            str(sistema.carpeta_datos()))
        if not base or not preguntar(
                self, "Kit sin internet",
                f"Se descargarán del Catálogo de Microsoft los drivers de unos "
                f"{len(kit_red.CHIPS)} modelos comunes de tarjeta de red, Wi-Fi y de cable (Intel, "
                "Realtek, MediaTek, Qualcomm, Broadcom y adaptadores USB), más los de esta PC. "
                "Ocupan de 300 MB a 1 GB y tarda varios minutos."
                f"\n\nQuedan en:\n{Path(base) / kit_red.CARPETA}", si="Preparar"):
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
                 f"{len(m['paquetes'])} paquetes para {chips} modelos de tarjeta de red "
                 f"({_tam(kit_red.tamano(carpeta))}).\n\nEn la PC sin internet: copia el instalador "
                 "de NightkeeperPC junto a la carpeta «Drivers de red» y los drivers se instalan con "
                 "el programa. También desde Drivers > Kit sin internet > Instalar kit en esta PC."
                 + (f"\n\n{len(m['sin_driver'])} modelos no tienen driver en el Catálogo "
                    "(lista en kit.json)."
                    if m["sin_driver"] else ""))
        sistema.abrir_en_explorador(carpeta)

    def instalar_kit(self):
        from ..core import kit_red
        carpeta = QFileDialog.getExistingDirectory(self, "Carpeta «Drivers de red» del kit",
                                                   str(sistema.carpeta_datos()))
        if not carpeta:
            return
        c = Path(carpeta)
        if not any(c.glob("*.cab")) and not any((c / kit_red.CARPETA).glob("*.cab")):
            informar(self, "Kit sin internet", "Esa carpeta no tiene un kit de drivers de red.", error=True)
            return
        self._bloquear(True)
        self.ocupado("Instalando…")
        en_fondo(lambda avisar: kit_red.instalar(c, avisar),
                 lambda t: (self._bloquear(False), self.libre(""), informar(self, "Kit sin internet", t)),
                 self._fallo, lambda t: self.estado.setText(t), ocupado="Instalación del kit de red")

    # ------------------------------------------------------------ respaldo
    def respaldar(self):
        base = QFileDialog.getExistingDirectory(self, "Carpeta para el respaldo de drivers",
                                                str(sistema.carpeta_respaldos_pesados()))
        if not base:
            return
        destino = Path(base) / f"Drivers {time.strftime('%Y-%m-%d')}"
        self._bloquear(True)
        self.ocupado("Copiando drivers…")
        en_fondo(lambda _: drivers.respaldar(destino), lambda r: self._respaldo(r, destino), self._fallo)

    def _respaldo(self, r, destino):
        self._bloquear(False)
        ok, texto = r
        self.libre("Respaldo terminado." if ok else "")
        informar(self, "Respaldo de drivers", texto, error=not ok)
        if ok:
            sistema.abrir_en_explorador(destino)

    def restaurar(self):
        origen = QFileDialog.getExistingDirectory(self, "Carpeta del respaldo de drivers",
                                                  str(sistema.carpeta_respaldos_pesados()))
        if not origen or not preguntar(
                self, "Restaurar drivers",
                f"Se instalarán todos los drivers de:\n{origen}", si="Instalar"):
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
