"""Drivers «bento»: la tarjeta protagonista con cuantos drivers nuevos hay (y el boton para buscarlos
en Windows Update; el Catalogo de Microsoft queda en «Opciones avanzadas») y, debajo, una tarjeta
blanca con la lista de la vista elegida: actualizaciones, drivers instalados o versiones viejas.
Lo poco frecuente (drivers de red en USB, respaldar y restaurar) va en el menu «Más ▾»."""
from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import QByteArray, QEvent, QObject, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QFileDialog, QFrame, QHBoxLayout, QLabel,
                               QMenu, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget)

from ..core import drivers, sistema
from . import efectos, tema
from .comunes import (Cifra, Pagina, Tarjeta, boton, celda, chip, en_fondo, fecha, informar,
                      preguntar, sin_marco, tabla)

BAJO = 700      # alto del visor por debajo del cual la pagina se compacta
ANGOSTO = 1000  # ancho por debajo del cual se acortan los textos de los botones
SUBTITULO = ("Si todo funciona, no necesitas tocarlos. Antes de instalar se crea un punto de "
             "restauración.")
AVISO_CATALOGO = ("El Catálogo de Microsoft busca cada dispositivo sin pasar por Windows Update. "
                  "Puede ofrecer versiones más nuevas, pero también reemplazar el driver que puso "
                  "el fabricante de tu equipo. Úsalo solo si un dispositivo falla.")
CLAVE_ULTIMA = "drivers_ultima_busqueda"     # resumen de la ultima busqueda en preferencias.json
KIT = "Drivers de red en USB"


# ---------------------------------------------------------------- icono de la clase de dispositivo
TAM_ICONO = 20      # en las filas; el mosaico lleva el trazo de la clase, como los de efectos.py

# familia -> (trazo 24x24 al estilo de efectos._TRAZOS, mosaico de tema.py)
_FAMILIAS: dict[str, tuple[str, str]] = {
    "pantalla": ('<rect x="3" y="4.5" width="18" height="12" rx="2"/><path d="M9 20h6M12 16.5V20"/>', "MAR"),
    "audio": ('<path d="M4 9.5h3.5L12 5.5v13l-4.5-4H4z"/><path d="M15.5 9a4 4 0 0 1 0 6M18 6.5a7.5 7.5 0 0 1 0 11"/>',
              "ROSA"),
    "red": ('<path d="M3 9.5a13 13 0 0 1 18 0"/><path d="M6 12.8a8.5 8.5 0 0 1 12 0"/>'
            '<path d="M9 16a4 4 0 0 1 6 0"/><path d="M12 19.5v.01"/>', "MENTA"),
    "usb": ('<path d="M12 3.5v13"/><path d="M9.5 6L12 3.5 14.5 6"/><path d="M12 13.5l-4-2.5V8.5M12 11l4-2.5V7"/>'
            '<circle cx="12" cy="18.5" r="2"/>', "MIEL"),
    "bluetooth": ('<path d="M7 7.5l10 9-5 4.5V3l5 4.5-10 9"/>', "MAR"),
    "almacenamiento": ('<rect x="3" y="13" width="18" height="7" rx="2"/><path d="M5 13l2.5-8h9L19 13"/>'
                       '<path d="M16.5 16.5h.01"/>', "LILA"),
    "camara": ('<path d="M4 8.5a2 2 0 0 1 2-2h2l1.5-2h5l1.5 2h2a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2z"/>'
               '<circle cx="12" cy="13" r="3.5"/>', "ROSA"),
    "teclado": ('<rect x="2.5" y="6.5" width="19" height="11" rx="2"/>'
                '<path d="M6 10h.01M9.5 10h.01M13 10h.01M16.5 10h.01M7.5 14h9"/>', "MIEL"),
    "raton": ('<rect x="6.5" y="3" width="11" height="18" rx="5.5"/><path d="M12 7v3.5"/>', "MIEL"),
    "impresora": ('<path d="M7 9V3.5h10V9"/><rect x="3.5" y="9" width="17" height="7.5" rx="2"/>'
                  '<path d="M7 14h10v6.5H7z"/>', "LILA"),
    "bateria": ('<rect x="3" y="7.5" width="16" height="9" rx="2"/><path d="M21 10.5v3"/>'
                '<path d="M6.5 10.5v3M9.5 10.5v3"/>', "MENTA"),
    "seguridad": ('<path d="M12 3l7 3v6c0 4.5-3 8-7 9-4-1-7-4.5-7-9V6z"/><path d="M9 12l2 2 4-4"/>', "MENTA"),
    "software": ('<path d="M10 4a2 2 0 0 1 4 0v2h4v4h-2a2 2 0 0 0 0 4h2v4h-4v-2a2 2 0 0 0-4 0v2H6v-4h2a2 2 0 0 '
                 '0 0-4H6V6h4z"/>', "LILA"),
    "sistema": ('<rect x="6" y="6" width="12" height="12" rx="2"/><rect x="9.5" y="9.5" width="5" height="5" rx="1"/>'
                '<path d="M9 3v3M15 3v3M9 18v3M15 18v3M3 9h3M3 15h3M18 9h3M18 15h3"/>', "LILA"),
}

# trozos del nombre de la clase (Windows, Windows Update o el Catalogo, en minusculas y sin espacios)
# -> familia. Se revisan en orden: el primero que aparezca gana.
_CLASES: tuple[tuple[str, str], ...] = (
    ("bluetooth", "bluetooth"),
    ("audioendpoint", "audio"), ("media", "audio"), ("sound", "audio"), ("audio", "audio"),
    ("display", "pantalla"), ("monitor", "pantalla"), ("video", "pantalla"), ("graphics", "pantalla"),
    ("net", "red"), ("wlan", "red"), ("wifi", "red"), ("modem", "red"), ("infrared", "red"),
    ("usb", "usb"),
    ("diskdrive", "almacenamiento"), ("hdc", "almacenamiento"), ("scsi", "almacenamiento"),
    ("storage", "almacenamiento"), ("volume", "almacenamiento"), ("cdrom", "almacenamiento"),
    ("scmdisk", "almacenamiento"), ("sdhost", "almacenamiento"), ("disk", "almacenamiento"),
    ("camera", "camara"), ("image", "camara"), ("webcam", "camara"),
    ("keyboard", "teclado"),
    ("mouse", "raton"), ("hid", "raton"), ("input", "raton"), ("pointing", "raton"),
    ("print", "impresora"), ("scanner", "impresora"),
    ("battery", "bateria"),
    ("biometric", "seguridad"), ("security", "seguridad"), ("smartcard", "seguridad"),
    ("extension", "software"), ("softwarecomponent", "software"), ("softwaredevice", "software"),
    ("system", "sistema"), ("processor", "sistema"), ("computer", "sistema"), ("chipset", "sistema"),
    ("firmware", "sistema"), ("ports", "sistema"), ("sensor", "sistema"),
)


def familia_de(clase: str) -> str:
    """Familia del icono para una clase de dispositivo («Display», «MEDIA», «Drivers (Networking)»...).
    Lo que no se reconoce va con el chip de «sistema»."""
    c = str(clase or "").lower().replace(" ", "").replace("drivers(", "").rstrip(")")
    for trozo, familia in _CLASES:
        if trozo in c:
            return familia
    return "sistema"


_pintados: dict[tuple, QIcon] = {}


def _pintar_clase(familia: str, tinte: str, trazo: str, tam: int) -> QIcon:
    """Mosaico redondeado de `tinte` con el trazo de la familia en `trazo` (a 1x y 2x). Queda anotado
    en efectos para rehacerlo con los colores del otro modo; los mismos colores dan el mismo icono."""
    clave = (familia, tinte, trazo, tam)
    if clave in _pintados:
        return _pintados[clave]
    dibujo = _FAMILIAS.get(familia, _FAMILIAS["sistema"])[0]
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{trazo}" '
           f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{dibujo}</svg>').encode()
    render = QSvgRenderer(QByteArray(svg))
    ico = QIcon()
    for escala in (1, 2):
        lado = tam * escala
        pm = QPixmap(lado, lado)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(tinte))
        p.drawRoundedRect(QRectF(0, 0, lado, lado), lado * 0.28, lado * 0.28)
        dentro = lado * 0.66
        render.render(p, QRectF((lado - dentro) / 2, (lado - dentro) / 2, dentro, dentro))
        p.end()
        pm.setDevicePixelRatio(escala)
        ico.addPixmap(pm)
    _pintados[clave] = efectos.recordar(ico, _pintar_clase, familia, tinte, trazo, tam)
    return ico


def icono_clase(clase: str, tam: int = TAM_ICONO) -> QIcon:
    """Icono de la clase de dispositivo con los colores del modo vigente (tema.MAR, tema.LILA...)."""
    familia = familia_de(clase)
    tinte, trazo = getattr(tema, _FAMILIAS[familia][1])
    return _pintar_clase(familia, tinte, trazo, tam)


def _tam(n: int) -> str:
    """Tamaño legible con coma decimal, como se escribe en español («1,2 GB»)."""
    return sistema.tamano_legible(n).replace(".", ",")


def leer_ultima() -> dict:
    """Resumen de la ultima busqueda guardada ({} si nunca se busco): fecha, fuente, nuevos y
    sin_revisar. Solo lectura de Documentos\\NightkeeperPC\\preferencias.json."""
    try:
        from ..core import configuracion
        dato = configuracion.preferencias().get(CLAVE_ULTIMA)
        return dato if isinstance(dato, dict) and dato.get("fecha") else {}
    except Exception:       # noqa: BLE001 - sin el resumen la pagina funciona igual
        return {}


def guardar_ultima(resumen: dict) -> None:
    try:
        from ..core import configuracion
        configuracion.guardar_preferencia(CLAVE_ULTIMA, resumen)
    except Exception:       # noqa: BLE001
        pass


def _dia(iso: str) -> str:
    """Fecha de un driver («2024-03-07») como se ve en la app («7 mar 2024»); «?» si no trae."""
    return fecha(iso, hora=False) if iso else "?"


def texto_ultima(u: dict) -> str:
    """«Última búsqueda: hoy, 21:48 · 2 drivers nuevos en Windows Update» (fecha con comunes.fecha)."""
    if not u:
        return ""
    n = int(u.get("nuevos") or 0)
    fuente = "el Catálogo de Microsoft" if u.get("fuente") == "catalogo" else "Windows Update"
    que = ("1 driver nuevo" if n == 1 else f"{n} drivers nuevos") if n else "sin drivers nuevos"
    return f"Última búsqueda: {fecha(str(u['fecha']))} · {que} en {fuente}"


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
        super().__init__("Drivers", SUBTITULO,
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
        self.ultima = leer_ultima()      # resumen de la ultima busqueda (de otra sesion)

        # ---------------------------------------------------- tarjeta protagonista
        self.heroe = Tarjeta(relleno=24)
        fila = QHBoxLayout()
        fila.setSpacing(24)
        self.heroe.capa.addLayout(fila)
        izq = QVBoxLayout()
        izq.setSpacing(4)
        self.h_titulo = QLabel("Actualizaciones de drivers")
        self.h_titulo.setObjectName("rotulo")
        self.cifra = Cifra("", "", tema.T_CIFRA_XL)
        self.cifra.texto.setMinimumWidth(10)
        self.cifra.texto.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        izq.addWidget(self.h_titulo)
        izq.addWidget(self.cifra)
        fila.addLayout(izq, 1)

        der = QVBoxLayout()
        der.setSpacing(8)
        der.addStretch(1)
        self.b_buscar = boton(self._txt_buscar, principal=True, icono="lupa")
        self.b_buscar.setToolTip("Busca en Windows Update los drivers que Windows ofrece para esta PC. "
                                 "Funciona aunque las actualizaciones estén en pausa. No se instala "
                                 "nada sin preguntarte.")
        self.b_avanzado = boton("Opciones avanzadas ▾", fantasma=True)
        self.b_avanzado.setCheckable(True)
        self.b_avanzado.setToolTip("Buscar en el Catálogo de Microsoft.")
        busca = QHBoxLayout()
        busca.setSpacing(10)
        busca.addWidget(self.b_avanzado)
        busca.addWidget(self.b_buscar)
        der.addLayout(busca)
        fila.addLayout(der)

        # opciones avanzadas: el Catalogo, con su aviso a la vista (cerradas por defecto)
        self.avanzado = QWidget()
        av = QVBoxLayout(self.avanzado)
        av.setContentsMargins(0, 8, 0, 0)
        av.setSpacing(10)
        linea = QFrame()
        linea.setObjectName("separador")
        linea.setFixedHeight(1)
        av.addWidget(linea)
        fila_av = QHBoxLayout()
        fila_av.setSpacing(16)
        self.aviso_catalogo = QLabel(AVISO_CATALOGO)
        self.aviso_catalogo.setObjectName("tenue")
        self.aviso_catalogo.setWordWrap(True)
        self.aviso_catalogo.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.b_catalogo = boton("Buscar en el Catálogo", icono="lupa")
        self.b_catalogo.setToolTip("Busca cada dispositivo en el sitio de Microsoft. Los que no "
                                   "tienes instalados vienen sin marcar.")
        fila_av.addWidget(self.aviso_catalogo, 1)
        fila_av.addWidget(self.b_catalogo, 0, Qt.AlignVCenter)
        av.addLayout(fila_av)
        self.avanzado.hide()
        self.heroe.capa.addWidget(self.avanzado)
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
        # lo poco frecuente va junto en «Más ▾»: drivers de red en USB, respaldar y restaurar
        self.b_mas = boton("Más ▾", fantasma=True)
        self.b_mas.setToolTip("Drivers de red en USB, respaldar y restaurar drivers.")
        self.menu_mas = QMenu(self.b_mas)
        self.menu_mas.setToolTipsVisible(True)
        self.menu_kit = self.menu_mas.addMenu(KIT)
        self.menu_kit.setToolTipsVisible(True)
        self.menu_kit.setToolTip("Drivers de red (Wi-Fi y cable) en una USB, para una PC que se "
                                 "queda sin internet después de formatear.")
        self.a_preparar_kit = self.menu_kit.addAction("Preparar en una USB…", self.preparar_kit)
        self.a_instalar_kit = self.menu_kit.addAction("Instalar en esta PC…", self.instalar_kit)
        self.menu_mas.addSeparator()
        self.a_respaldar = self.menu_mas.addAction("Respaldar drivers…", self.respaldar)
        self.a_restaurar = self.menu_mas.addAction("Restaurar un respaldo…", self.restaurar)
        self.a_respaldar.setToolTip("Guardar una copia de los drivers instalados en una carpeta, para "
                                    "reinstalarlos después de formatear.")
        self.a_restaurar.setToolTip("Reinstalar los drivers de una copia guardada antes.")
        self.b_mas.clicked.connect(
            lambda: self.menu_mas.exec(self.b_mas.mapToGlobal(self.b_mas.rect().bottomLeft())))
        barra.addWidget(self.b_mas)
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
        for t in (self.t_act, self.t_inst, self.t_viejos):
            t.setIconSize(QSize(TAM_ICONO, TAM_ICONO))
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
        self.b_buscar.clicked.connect(lambda: self.buscar("wu"))
        self.b_catalogo.clicked.connect(lambda: self.buscar("catalogo"))
        self.b_avanzado.toggled.connect(self._ver_avanzado)
        self.b_instalar.clicked.connect(self.instalar)

        if not sistema.es_admin():
            admin = "Necesita permisos de administrador: usa «Reabrir como administrador», arriba a la derecha."
            for b in (self.b_instalar, self.b_quitar):
                b.setToolTip(admin)
            for a in (self.a_respaldar, self.a_restaurar):
                a.setToolTip(admin)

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
                  (self.b_buscar, "Buscar drivers nuevos", "Buscar"))
        for w, largo, corto in textos:
            w.setText(corto if si else largo)
        self._txt_buscar = "Buscar" if si else "Buscar drivers nuevos"
        self._texto_avanzado()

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
    def _poner_cifra(self, valor: str, texto: str, color: str = ""):
        """La cifra grande solo cuando hay un resultado; sin el, queda solo la linea discreta."""
        self.cifra.poner(valor, texto, color=color)
        self.cifra.valor.setVisible(bool(valor))

    def _pintar_heroe(self):
        """La cifra protagonista: cuantos drivers nuevos hay en la ultima busqueda. Antes de buscar
        no hay cifra gigante: una linea con la ultima busqueda guardada o con lo que tarda."""
        fuente = self._nombre_fuente(self._buscado_en)
        if self.buscando:
            self._poner_cifra("", f"Buscando en {fuente}… Tarda de 30 segundos a 3 minutos.")
            return
        n = len(self.actualizaciones)
        if n:
            peso = sum(a.tamano for a in self.actualizaciones)
            self._poner_cifra("1 driver nuevo" if n == 1 else f"{n} drivers nuevos",
                              f"En {fuente}"
                              + (f" · {_tam(peso)} en total" if peso else "")
                              + (f" · {len(self._sin_revisar)} sin revisar" if self._sin_revisar else ""))
        elif self.buscado and self._sin_revisar:
            self._poner_cifra("0 drivers nuevos", f"{len(self._sin_revisar)} dispositivos sin revisar")
        elif self.buscado:
            self._poner_cifra("Al día", f"Sin versiones nuevas en {fuente}", color=tema.VERDE)
        elif self.ultima:
            self._poner_cifra("", texto_ultima(self.ultima) + ". Busca otra vez para ver la lista.")
        else:
            self._poner_cifra("", "Windows Update revisa si hay drivers nuevos para esta PC. Tarda "
                                  "de 30 segundos a 3 minutos.")

    def _ver_avanzado(self, si: bool):
        self.avanzado.setVisible(si)
        self._texto_avanzado()

    def _texto_avanzado(self):
        corto = bool(self._es_compacto)
        base = "Avanzado" if corto else "Opciones avanzadas"
        self.b_avanzado.setText(f"{base} {'▴' if self.b_avanzado.isChecked() else '▾'}")

    def _aviso_busqueda(self, al_dia: bool | None = None):
        if self.buscado if al_dia is None else al_dia:
            if self._buscado_en == "catalogo":
                self.vacio_act.poner("Drivers al día", "Windows Update puede tener otras versiones.")
            else:
                self.vacio_act.poner("Drivers al día", "Si un dispositivo falla, prueba en Opciones "
                                     "avanzadas con el Catálogo de Microsoft.")
        else:
            # la linea de arriba ya dice que hay que buscar y cuanto tarda: aqui solo que aparecen
            self.vacio_act.poner("Drivers nuevos", "Aparecen aquí después de buscar. No se instala "
                                 "nada sin preguntarte.")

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
        for w in (self.b_buscar, self.b_catalogo, self.c_act, self.c_inst, self.c_viejos, self.b_mas):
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
            nombre = celda(f"{p.original} · {p.proveedor}", check=True,
                           tooltip=f"{p.inf} en la carpeta de drivers de Windows (DriverStore)")
            nombre.setIcon(icono_clase(p.clase))
            t.setItem(i, 0, nombre)
            t.setItem(i, 1, celda(p.clase))
            t.setItem(i, 2, celda(p.version))
            t.setItem(i, 3, celda(fecha(p.fecha, hora=False), orden=p.fecha))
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
                "reinstalar con Más > «Restaurar un respaldo».", si="Quitar", peligro=True):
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
            nombre = celda(d.dispositivo, tooltip=f"{d.fabricante}\n{d.inf}".strip())
            nombre.setIcon(icono_clase(d.clase))
            t.setItem(i, 0, nombre)
            t.setItem(i, 1, celda(d.clase))
            t.setItem(i, 2, celda(d.proveedor))
            t.setItem(i, 3, celda(d.version))
            t.setItem(i, 4, celda(fecha(d.fecha, hora=False), orden=d.fecha))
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
        clave = clave or self._buscado_en
        return "el Catálogo de Microsoft" if clave == "catalogo" else "Windows Update"

    def buscar(self, fuente: str = "wu"):
        """fuente: «wu» (Windows Update, el boton principal) o «catalogo» (Opciones avanzadas)."""
        self._bloquear(True)
        self.ocupado("Preparando…")
        self._buscado_en = "catalogo" if fuente == "catalogo" else "wu"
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
        self.ultima = {"fecha": time.strftime("%Y-%m-%d %H:%M"), "fuente": self._buscado_en,
                       "nuevos": len(lista), "sin_revisar": len(self._sin_revisar)}
        guardar_ultima(self.ultima)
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
            nombre = celda(a.dispositivo or a.titulo, check=marcar,
                           tooltip=f"{a.titulo}\n{a.hwid_exacto or a.hwid}".strip())
            nombre.setIcon(icono_clase(a.clase))
            t.setItem(i, 0, nombre)
            if a.tiene_version or a.tiene_fecha:
                t.setItem(i, 1, celda(f"{a.tiene_version or '?'}  ·  {_dia(a.tiene_fecha)}",
                                      color=tema.SECUNDARIO))
            else:
                t.setItem(i, 1, celda("No instalado", tooltip=(
                    "Sin versión instalada. Suele ser un complemento: extensión, componente "
                    "de audio o panel del fabricante.")))
            nueva = celda(f"{a.version or '?'}  ·  {_dia(a.fecha)}", color=tema.TEXTO,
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
        self.buscar(self._buscado_en)

    # ------------------------------------------------------------ drivers de red en USB
    def preparar_kit(self):
        from ..core import kit_red
        base = QFileDialog.getExistingDirectory(
            self, "Carpeta para los drivers de red (raíz de la USB, junto al instalador)",
            str(sistema.carpeta_datos()))
        if not base or not preguntar(
                self, KIT,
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
        self.libre("Drivers de red listos en la USB.")
        chips = sum(len(p["chips"]) for p in m["paquetes"])
        informar(self, KIT,
                 f"{len(m['paquetes'])} paquetes para {chips} modelos de tarjeta de red "
                 f"({_tam(kit_red.tamano(carpeta))}).\n\nEn la PC sin internet: copia el instalador "
                 "de NightkeeperPC junto a la carpeta «Drivers de red» y los drivers se instalan con "
                 f"el programa. También desde Drivers > Más > {KIT} > Instalar en esta PC."
                 + (f"\n\n{len(m['sin_driver'])} modelos no tienen driver en el Catálogo "
                    "(lista en kit.json)."
                    if m["sin_driver"] else ""))
        sistema.abrir_en_explorador(carpeta)

    def instalar_kit(self):
        from ..core import kit_red
        carpeta = QFileDialog.getExistingDirectory(self, "Carpeta «Drivers de red» de la USB",
                                                   str(sistema.carpeta_datos()))
        if not carpeta:
            return
        c = Path(carpeta)
        if not any(c.glob("*.cab")) and not any((c / kit_red.CARPETA).glob("*.cab")):
            informar(self, KIT, "Esa carpeta no tiene drivers de red preparados con NightkeeperPC.", error=True)
            return
        self._bloquear(True)
        self.ocupado("Instalando…")
        en_fondo(lambda avisar: kit_red.instalar(c, avisar),
                 lambda t: (self._bloquear(False), self.libre(""), informar(self, KIT, t)),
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
