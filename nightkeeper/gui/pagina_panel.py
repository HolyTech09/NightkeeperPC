"""Panel principal «bento»: saludo, la tarjeta grande de Limpieza inteligente con el boton redondo
de Analizar (avance real) y tarjetas chicas con los datos de la PC, cada una puerta a su seccion."""
from __future__ import annotations

import os
import shutil

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QGridLayout, QHBoxLayout, QLabel, QListWidget,
                               QSizePolicy, QStackedWidget, QVBoxLayout, QWidget)

from ..core import desinstalador as des
from ..core import drivers, historial, inicio, limpieza, rendimiento, sistema
from . import efectos, tema
from .comunes import (Cifra, MosaicoIcono, Tarjeta, boton, coma, en_fondo, fecha_corta, informar, nombre_de_pila,
                      preguntar, saludo)

# a que seccion lleva cada tarjeta (su mosaico lleva el pastel de esa seccion)
DESTINO = {"basura": "limpieza", "ram": "rendimiento", "inicio": "inicio",
           "restos": "desinstalador", "drivers": "drivers"}
ANTES = "Pulsa «Analizar» primero."     # tooltip de los botones apagados antes de analizar
POCO_LIBRE = 0.10      # menos de esto libre en el disco de Windows: se sugiere «Espacio en disco»


def poco_espacio(libre: int, total: int) -> bool:
    """True si el disco de Windows tiene menos del 10 % libre (o menos de 5 GB)."""
    return total > 0 and (libre / total < POCO_LIBRE or libre < 5 * 1024 ** 3)


PRIMER_USO = ("Pulsa «Analizar», mira lo que encuentro y luego «Arreglar todo». "
              "Nada se borra sin que lo veas antes.")

PASOS = (("basura", "Archivos basura"), ("ram", "Memoria"), ("inicio", "Arranque"),
         ("restos", "Restos"), ("drivers", "Drivers"))


def _tam(n: int) -> str:
    """Tamaño legible con coma decimal, como se escribe en español («8,3 GB»)."""
    return sistema.tamano_legible(n).replace(".", ",")


# ---------------------------------------------------------------- tarjetas chicas
class Ficha(Tarjeta):
    """Tarjeta chica del bento: mosaico pastel, cifra (22 px) y una linea que la explica. Toda la
    tarjeta lleva a su seccion (`pulsada`); `boton` es una accion rapida (Liberar, Revisar…) que solo
    se ve cuando se puede usar."""

    def __init__(self, icono: str, titulo: str, accion: str = "", seccion: str = "panel",
                 ayuda: str = "", inicial: str = "—", solo_ir: bool = True):
        super().__init__(relleno=18, clicable=True)
        self.solo_ir = solo_ir          # el boton solo lleva a la seccion (igual que pulsar la tarjeta)
        self.titulo = titulo
        self.inicial = inicial
        self.ayuda = ayuda
        self.setToolTip(ayuda)
        self.setAccessibleName(titulo)
        self.rejilla = QGridLayout()
        self.rejilla.setContentsMargins(0, 0, 0, 0)
        self.capa.addLayout(self.rejilla, 1)
        self.mosaico = MosaicoIcono(icono, seccion, 40)
        self.boton = boton(accion or "Ver", fantasma=True)
        self.boton.setMinimumHeight(30)
        self.boton.setMaximumHeight(30)
        self.boton.setEnabled(False)
        self.boton.setToolTip(ANTES)
        self.boton.setVisible(False)
        self.valor = QLabel(inicial)
        self.valor.setFont(tema.fuente(tema.T_CIFRA_S, 600, -0.5))
        self.valor.setStyleSheet(f"color: {tema.APAGADO};")
        self.valor.setMinimumWidth(10)
        self.detalle = QLabel(titulo)
        self.detalle.setObjectName("caption")
        self.detalle.setWordWrap(True)
        self.detalle.setMinimumWidth(10)
        self.detalle.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self._bajo: bool | None = None
        self.compactar(False)

    def compactar(self, bajo: bool):
        """Alto: mosaico arriba y la cifra abajo. Bajo (ventanas de poca altura): todo en una fila."""
        if bajo == self._bajo:
            return
        self._bajo = bajo
        g = self.rejilla
        for w in (self.mosaico, self.boton, self.valor, self.detalle):
            g.removeWidget(w)
        for fila in range(4):
            g.setRowStretch(fila, 0)
        g.setColumnStretch(0, 0)
        g.setColumnStretch(1, 0)
        g.setColumnStretch(2, 0)
        self.boton.setProperty("compacto", bajo)
        self._px = 0
        self._ajustar_cifra()
        self._sincronizar_boton()
        if bajo:
            self.relleno(14)
            g.setHorizontalSpacing(12)
            g.setVerticalSpacing(0)
            g.addWidget(self.mosaico, 0, 0, 2, 1, Qt.AlignVCenter)
            g.addWidget(self.valor, 0, 1, Qt.AlignBottom)
            g.addWidget(self.detalle, 1, 1, Qt.AlignTop)
            g.addWidget(self.boton, 0, 2, 2, 1, Qt.AlignVCenter)
            g.setColumnStretch(1, 1)
            self.setMinimumHeight(0)
        else:
            self.relleno(18)
            g.setHorizontalSpacing(6)
            g.setVerticalSpacing(2)
            g.addWidget(self.mosaico, 0, 0, Qt.AlignTop | Qt.AlignLeft)
            g.addWidget(self.boton, 0, 1, Qt.AlignTop | Qt.AlignRight)
            g.setRowStretch(1, 1)
            g.addWidget(self.valor, 2, 0, 1, 2)
            g.addWidget(self.detalle, 3, 0, 1, 2)
            g.setColumnStretch(1, 1)
            self.setMinimumHeight(132)

    def _ajustar_cifra(self):
        """Cifra de 20 px en fila (ventana baja), 26 px en tarjetas medianas y 34 px cuando la tarjeta
        es alta: asi una ventana grande no deja la tarjeta medio vacia."""
        px = 20 if self._bajo else (34 if self.height() >= 210 else tema.T_CIFRA_M)
        if px != getattr(self, "_px", 0):
            self._px = px
            self.valor.setFont(tema.fuente(px, 600, -1.0 if px >= 30 else -0.5))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self._bajo is not None:
            self._ajustar_cifra()

    def _sincronizar_boton(self):
        # en ventanas bajas no cabe: si el boton solo lleva a la seccion, ya lo hace la tarjeta
        self.boton.setVisible(self.boton.isEnabled() and not (self._bajo and self.solo_ir))

    def _activar(self, activo: bool, tooltip: str):
        self.boton.setEnabled(activo)
        self.boton.setToolTip(tooltip)
        self._sincronizar_boton()

    def revisando(self):
        self.valor.setText("…")
        self.valor.setStyleSheet(f"color: {tema.APAGADO};")
        self.detalle.setText(f"{self.titulo}: revisando…")
        self._activar(False, ANTES)

    def reiniciar(self):
        """Vuelve al estado de antes de analizar (por ejemplo si el analisis fallo a medias)."""
        self.valor.setText(self.inicial)
        self.valor.setStyleSheet(f"color: {tema.APAGADO};")
        self.detalle.setText(self.titulo)
        self._activar(False, ANTES)

    def dato(self, valor: str, detalle: str = "", color: str = ""):
        """Dato en vivo (sin analizar): no toca el boton."""
        self.valor.setText(valor)
        self.valor.setStyleSheet(f"color: {color};" if color else "")
        self.detalle.setText(detalle or self.titulo)

    def poner(self, valor: str, detalle: str, color: str = "", activo: bool = True):
        self.dato(valor, detalle, color)
        self._activar(activo, self.ayuda)


class _FichaBasura:
    """La «ficha» de los archivos basura es la tarjeta grande: misma interfaz que Ficha
    (valor, detalle, boton, poner, revisando, reiniciar) sobre su cifra protagonista."""

    def __init__(self, cifra: Cifra, b):
        self.cifra = cifra
        self.valor, self.detalle, self.boton = cifra.valor, cifra.texto, b
        self.inicial = ("Temporales, caché y restos que solo ocupan lugar. Pulsa «Analizar» y te "
                        "digo cuánto hay.")
        self.boton.setToolTip(ANTES)

    def compactar(self, bajo: bool):
        self.valor.setFont(tema.fuente(tema.T_CIFRA_L if bajo else tema.T_CIFRA_XL, 600, -1.5))

    def revisando(self):
        self.cifra.poner("…", "Buscando archivos que sobran…", "")
        self.boton.setEnabled(False)

    def reiniciar(self):
        self.cifra.poner("Sin revisar", self.inicial, tema.APAGADO)
        self.boton.setEnabled(False)
        self.boton.setToolTip(ANTES)

    def poner(self, valor: str, detalle: str, color: str = "", activo: bool = True):
        self.cifra.poner(valor, detalle, color)
        self.boton.setEnabled(activo)
        self.boton.setToolTip("Borra solo los archivos basura (no toca la RAM)")


# ---------------------------------------------------------------- bitacora en vivo
class Bitacora(QWidget):
    """Lo que el analisis va revisando, en vivo: los pasos arriba, el elemento actual y la lista de lo
    ya revisado con lo que se encontro. Vive dentro de la tarjeta grande."""

    def __init__(self):
        super().__init__()
        c = QVBoxLayout(self)
        c.setContentsMargins(0, 0, 0, 0)
        c.setSpacing(8)
        fila = QHBoxLayout()
        fila.setSpacing(6)
        self.pasos: dict[str, QLabel] = {}
        cortos = {"basura": "Basura"}
        for clave, titulo in PASOS:
            l = QLabel()
            l.setProperty("titulo", cortos.get(clave, titulo))
            l.setToolTip(titulo)
            l.setTextFormat(Qt.RichText)
            l.setMinimumWidth(10)
            l.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            self.pasos[clave] = l
            fila.addWidget(l, 1)
        c.addLayout(fila)
        fila2 = QHBoxLayout()
        self.ahora = QLabel("")
        self.ahora.setMinimumWidth(10)
        self.ahora.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.cuenta = QLabel("")
        self.cuenta.setObjectName("caption")
        fila2.addWidget(self.ahora, 1)
        fila2.addWidget(self.cuenta)
        c.addLayout(fila2)
        self.lista = QListWidget()
        self.lista.setObjectName("bitacora")
        self.lista.setSelectionMode(QAbstractItemView.NoSelection)
        self.lista.setFocusPolicy(Qt.NoFocus)
        self.lista.setMinimumHeight(48)
        self.lista.setStyleSheet(
            f"QListWidget#bitacora {{ background: {tema.SUPERFICIE_SUAVE}; border: 1px solid {tema.LINEA};"
            f" border-radius: 12px; padding: 6px 10px; color: {tema.SUAVE};"
            " font-family: 'Cascadia Mono', Consolas, monospace; font-size: 12px; }"
            " QListWidget#bitacora::item { padding: 1px 0; border: none; }"
            " QListWidget#bitacora::item:hover { background: transparent; }")
        c.addWidget(self.lista, 1)
        self.reiniciar()

    def _pastilla(self, clave: str, marca: str, color_marca: str, sub: str, fondo: str, texto: str = ""):
        l = self.pasos[clave]
        l.setText(f"<span style='font-size:12px; font-weight:600; color:{texto or tema.TEXTO};'>"
                  f"<span style='color:{color_marca};'>{marca}</span>&nbsp;{l.property('titulo')}</span>"
                  f"<br><span style='font-size:12px; color:{tema.SECUNDARIO};'>{sub}</span>")
        l.setStyleSheet(f"QLabel {{ background: {fondo}; border-radius: 10px; padding: 6px 10px; }}")

    def reiniciar(self):
        self.lista.clear()
        self.n = 0
        self.cuenta.setText("")
        self.ahora.setText("")
        self.ahora.setStyleSheet(f"color: {tema.ACENTO};")
        self._sub = {clave: "en espera" for clave in self.pasos}
        for clave in self.pasos:
            self._pastilla(clave, "○", tema.SECUNDARIO, "en espera", tema.HUNDIDO, tema.SECUNDARIO)

    def paso(self, clave: str):
        self._sub[clave] = "revisando…"
        self._pastilla(clave, "●", tema.ACENTO, "revisando…", tema.ACENTO_TINTE, tema.ACENTO_HOVER)
        self.ahora.setStyleSheet(f"color: {tema.ACENTO};")

    def hecho(self, clave: str, resumen: str, color: str = tema.VERDE):
        self._sub[clave] = resumen
        self._pastilla(clave, "✓", color, resumen, tema.SUPERFICIE_SUAVE)
        self.ahora.setStyleSheet(f"color: {tema.SUAVE};")

    def fallo(self):
        """El analisis se corto: los pasos que iban a la mitad quedan marcados en rojo.
        Si no habia ningun paso a la mitad (fallo una limpieza, no el analisis) no cambia nada."""
        if "revisando…" not in self._sub.values():
            return
        for clave in self.pasos:
            if self._sub.get(clave) == "revisando…":
                self._sub[clave] = "no se pudo"
                self._pastilla(clave, "✕", tema.ROJO, "no se pudo", tema.ERROR_TINTE)
        self.ahora.setStyleSheet(f"color: {tema.ROJO};")
        self.ahora.setText("El análisis no pudo terminar.")

    def poner_ahora(self, texto: str):
        m = self.ahora.fontMetrics()
        self.ahora.setText(m.elidedText(texto, Qt.ElideMiddle, max(200, self.ahora.width())))

    def anotar(self, texto: str, color: str = ""):
        self.n += 1
        self.lista.addItem(texto)
        if color:
            self.lista.item(self.lista.count() - 1).setForeground(QColor(color))
        while self.lista.count() > 300:
            self.lista.takeItem(0)
        self.lista.scrollToBottom()
        self.cuenta.setText(f"{self.n} revisados")

    def recibir(self, m):
        """Mensajes del hilo del analisis: ("paso", clave), ("ahora", texto), ("log", texto[, color]),
        ("hecho", clave, resumen[, color]) o ("progreso", 0..1) (este lo usa el boton)."""
        if not isinstance(m, tuple):
            self.poner_ahora(str(m))
            return
        tipo = m[0]
        if tipo == "paso":
            self.paso(m[1])
        elif tipo == "ahora":
            self.poner_ahora(m[1])
        elif tipo == "log":
            self.anotar(m[1], m[2] if len(m) > 2 else "")
        elif tipo == "hecho":
            self.hecho(m[1], m[2], m[3] if len(m) > 3 else tema.VERDE)


class MedidorSalud(efectos.Medidor):
    """Salud de la PC: aqui un valor alto es bueno (verde arriba, ambar y rojo abajo)."""

    @staticmethod
    def color_para(valor: float) -> str:
        return tema.OK if valor >= 85 else tema.AVISO if valor >= 60 else tema.ERROR

    def color(self) -> str:
        return self.color_para(self.valor)


def elegir_categorias(todas: list, marcas: dict, admin: bool) -> list:
    """Lo que limpia el Panel: lo marcado en Limpieza (o lo de fabrica si nunca se cambio), igual
    que la limpieza programada. Nunca la papelera (lo que se borra de ahi no se recupera), ni
    cookies ni lo que lleva advertencia: eso se elige a mano en Limpieza."""
    from ..core.programada import NUNCA_SOLAS
    return [c for c in todas
            if marcas.get(c.clave, c.marcada) and c.clave not in NUNCA_SOLAS
            and not c.clave.startswith("cookies_") and not getattr(c, "advertencia", "")
            and (admin or not c.requiere_admin)]


def _ruta_de(c) -> str:
    try:
        return os.path.expandvars(c.objetivos[0][0]) if c.objetivos else ""
    except Exception:     # noqa: BLE001
        return ""


def _bateria() -> tuple[int, bool] | None:
    """(% de carga, enchufada) o None si la PC no tiene bateria."""
    import ctypes
    from ctypes import wintypes

    class _Estado(ctypes.Structure):
        _fields_ = [("ac", ctypes.c_ubyte), ("bandera", ctypes.c_ubyte), ("pct", ctypes.c_ubyte),
                    ("ahorro", ctypes.c_ubyte), ("seg", wintypes.DWORD), ("total", wintypes.DWORD)]
    e = _Estado()
    try:
        if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(e)):
            return None
    except Exception:     # noqa: BLE001
        return None
    if e.bandera in (128, 255) or e.pct > 100:
        return None
    return int(e.pct), e.ac == 1


# ---------------------------------------------------------------- pagina
class PaginaPanel(QWidget):
    ir_a = Signal(str)          # nombre de la pagina a la que llevar

    def __init__(self):
        super().__init__()
        self.setObjectName("raiz")
        self.setProperty("seccion", "panel")
        self.analisis: dict[str, limpieza.Analisis] = {}
        self.cats: list = []            # se eligen en cada analisis, con las marcas de Limpieza
        self._analizando = False        # nunca dos analisis a la vez
        self._arreglando = False        # ni un analisis y una limpieza a la vez
        self._bajo = None
        self._vivos_cargados = False
        self.mensaje = ""

        capa = QVBoxLayout(self)
        capa.setContentsMargins(24, 6, 24, 12)
        capa.setSpacing(6)

        # ---------------- saludo
        cab = QHBoxLayout()
        cab.setContentsMargins(tema.SOMBRA_MARGEN[0], 2, tema.SOMBRA_MARGEN[2], 4)
        textos = QVBoxLayout()
        textos.setSpacing(2)
        self.titulo = QLabel(saludo(nombre_de_pila()))
        self.titulo.setObjectName("titulo")
        self.sub = QLabel("Revisemos tu PC. Pulsa «Analizar» y te digo qué se puede ordenar.")
        self.sub.setObjectName("subtitulo")
        self.sub.setWordWrap(True)
        textos.addWidget(self.titulo)
        textos.addWidget(self.sub)
        cab.addLayout(textos, 1)
        self.b_historial = boton("Ver historial", fantasma=True, icono="historial")
        self.b_historial.clicked.connect(self.ver_historial)
        cab.addWidget(self.b_historial, 0, Qt.AlignBottom)
        capa.addLayout(cab)

        # ---------------- avisos importantes (disco con fallas, poco espacio)
        self.fila_disco, self.aviso_disco, self.b_discos = self._aviso(
            tema.ERROR_TINTE, tema.ERROR_TEXTO, "aviso", "Ver salud de los discos",
            "Te lleva a Herramientas → Salud de los discos")
        self.b_discos.clicked.connect(lambda: self.ir_a.emit("Salud de los discos"))
        capa.addWidget(self.fila_disco)
        self.fila_espacio, self.aviso_espacio, self.b_espacio = self._aviso(
            tema.AVISO_TINTE, tema.AVISO_TEXTO, "espacio", "Ver qué lo ocupa", "Te lleva a «Espacio en disco»")
        self.b_espacio.clicked.connect(lambda: self.ir_a.emit("Espacio en disco"))
        capa.addWidget(self.fila_espacio)

        # ---------------- bento
        rejilla = QGridLayout()
        rejilla.setSpacing(0)                     # el hueco lo dan los margenes de sombra (16 px)
        self.rejilla = rejilla
        grande = self._tarjeta_grande()
        rejilla.addWidget(grande, 0, 0, 2, 2)

        self.f_espacio = Ficha("espacio", "Espacio libre", "", "espacio",
                               "Te lleva a «Espacio en disco» para ver qué ocupa tu disco")
        self.f_ram = Ficha("memoria", "Memoria en uso", "Liberar", DESTINO["ram"],
                           "Libera aquí mismo la memoria RAM que no se está usando", solo_ir=False)
        self.f_actualizar = Ficha("actualizar", "Actualizaciones de programas", "Buscar", "actualizar",
                                  "Te lleva a «Actualizar programas» para buscar versiones nuevas",
                                  inicial="Sin buscar")
        self.f_drivers = Ficha("drivers", "Drivers con problemas", "Revisar", DESTINO["drivers"],
                               "Te lleva a Drivers para ver qué dispositivo falla")
        self.f_inicio = Ficha("inicio", "Arrancan con Windows", "Revisar", DESTINO["inicio"],
                              "Te lleva a «Inicio de Windows» para elegir qué arranca solo")
        self.f_privacidad = Ficha("privacidad", "Ajustes de privacidad", "", "privacidad",
                                  "Te lleva a Privacidad")
        self.f_restos = Ficha("desinstalador", "Programas instalados", "Revisar", DESTINO["restos"],
                              "Te lleva al Desinstalador para revisar los restos")
        bat = _bateria()
        if bat is not None:
            self.f_extra = Ficha("bateria", "Batería", "", "equipo", "Te lleva a «Mi equipo»")
            self._destino_extra = "Mi equipo"
        else:
            self.f_extra = Ficha("historial", "Liberado con NightkeeperPC", "", "limpieza",
                                 "Abre el historial de limpiezas")
            self._destino_extra = ""
        self.f_actualizar.boton.setEnabled(True)
        self.f_actualizar.boton.setToolTip(self.f_actualizar.ayuda)
        self.f_actualizar._sincronizar_boton()
        chicas = (self.f_espacio, self.f_ram, self.f_inicio, self.f_drivers,
                  self.f_actualizar, self.f_privacidad, self.f_restos, self.f_extra)
        posiciones = ((0, 2), (0, 3), (1, 2), (1, 3), (2, 0), (2, 1), (2, 2), (2, 3))
        for f, (fi, co) in zip(chicas, posiciones):
            rejilla.addWidget(f, fi, co)
        for co in range(4):
            rejilla.setColumnStretch(co, 1)
        for fi in range(3):
            rejilla.setRowStretch(fi, 1)
        self.chicas = chicas
        capa.addLayout(rejilla, 1)

        # ---------------- pie: historial y mantenimiento automatico
        pie = QHBoxLayout()
        pie.setContentsMargins(tema.SOMBRA_MARGEN[0], 0, tema.SOMBRA_MARGEN[2], 0)
        pie.setSpacing(16)
        self.resumen = QLabel("")
        self.resumen.setObjectName("caption")
        self.resumen.setWordWrap(True)
        self.ultima_auto = QLabel("")
        self.ultima_auto.setObjectName("caption")
        self.ultima_auto.setWordWrap(True)
        self.ultima_auto.hide()
        pie.addWidget(self.resumen, 2)
        pie.addWidget(self.ultima_auto, 3)
        capa.addLayout(pie)

        # ---------------- conexiones
        self.fichas = (self.f_basura, self.f_ram, self.f_inicio, self.f_restos, self.f_drivers)
        self.boton.clicked.connect(self.analizar)
        self.b_arreglar.clicked.connect(self.arreglar)
        self.f_basura.boton.clicked.connect(self.limpiar_basura)
        self.f_ram.boton.clicked.connect(self.liberar_ram)
        self.f_inicio.boton.clicked.connect(lambda: self.ir_a.emit("Inicio de Windows"))
        self.f_restos.boton.clicked.connect(lambda: self.ir_a.emit("Desinstalador"))
        self.f_drivers.boton.clicked.connect(lambda: self.ir_a.emit("Drivers"))
        self.f_actualizar.boton.clicked.connect(lambda: self.ir_a.emit("Actualizar programas"))
        destinos = {self.f_espacio: "Espacio en disco", self.f_ram: "Rendimiento",
                    self.f_inicio: "Inicio de Windows", self.f_drivers: "Drivers",
                    self.f_actualizar: "Actualizar programas", self.f_privacidad: "Privacidad",
                    self.f_restos: "Desinstalador"}
        for f, nombre in destinos.items():
            f.pulsada.connect(lambda n=nombre: self.ir_a.emit(n))
        if self._destino_extra:
            self.f_extra.pulsada.connect(lambda: self.ir_a.emit(self._destino_extra))
        else:
            self.f_extra.pulsada.connect(self.ver_historial)
        self.datos: dict = {}
        self._auto = None           # frecuencia del mantenimiento automatico (se lee al mostrarse)
        self.reloj_vivo = QTimer(self)
        self.reloj_vivo.setInterval(5000)
        self.reloj_vivo.timeout.connect(self._datos_rapidos)
        self.poner_resumen()
        self._datos_rapidos()

    # ------------------------------------------------------------ construccion
    def _aviso(self, tinte: str, color: str, icono: str, accion: str, ayuda: str):
        t = Tarjeta(relleno=12, tinte=tinte, radio=16)
        fila = QHBoxLayout()
        fila.setSpacing(12)
        ico = QLabel()
        ico.setPixmap(efectos.icono(icono if icono in efectos._TRAZOS else "aviso", color, 20).pixmap(20, 20))
        texto = QLabel("")
        texto.setWordWrap(True)
        texto.setStyleSheet(f"color: {color}; font-weight: 600;")
        b = boton(accion)
        b.setToolTip(ayuda)
        fila.addWidget(ico, 0, Qt.AlignVCenter)
        fila.addWidget(texto, 1)
        fila.addWidget(b, 0, Qt.AlignVCenter)
        t.capa.addLayout(fila)
        t.hide()
        return t, texto, b

    def _tarjeta_grande(self) -> Tarjeta:
        t = Tarjeta(relleno=28)
        self.grande = t
        c = t.capa
        c.setSpacing(6)
        arriba = QHBoxLayout()
        etiqueta = QLabel("Limpieza inteligente")
        etiqueta.setObjectName("rotulo")
        arriba.addWidget(etiqueta, 0, Qt.AlignTop)
        arriba.addStretch(1)
        self.b_detalle = boton("Ver detalle", fantasma=True)
        self.b_detalle.setMaximumHeight(30)
        self.b_detalle.setMinimumHeight(30)
        self.b_detalle.hide()
        self.b_detalle.clicked.connect(self._alternar_detalle)
        arriba.addWidget(self.b_detalle, 0, Qt.AlignTop)
        self.medidor = MedidorSalud(56, 5, alto_es_bueno=True)
        self.medidor.setToolTip("Salud de tu PC según el último análisis (100 = perfecta)")
        self.medidor.hide()
        arriba.addWidget(self.medidor, 0, Qt.AlignTop)
        c.addLayout(arriba)

        self.vista = QStackedWidget()
        resumen = QWidget()
        rc = QVBoxLayout(resumen)
        rc.setContentsMargins(0, 0, 0, 0)
        self.cifra = Cifra("—", "", tema.T_CIFRA_XL)
        self.cifra.texto.setMaximumWidth(440)
        rc.addWidget(self.cifra)
        rc.addStretch(1)
        self.vista.addWidget(resumen)
        self.bitacora = Bitacora()
        self.vista.addWidget(self.bitacora)
        c.addWidget(self.vista, 1)

        abajo = QHBoxLayout()
        abajo.setSpacing(18)
        self.boton = efectos.BotonAnalisis("Analizar", 96)
        abajo.addWidget(self.boton, 0, Qt.AlignVCenter)
        txt = QVBoxLayout()
        txt.setSpacing(2)
        self.accion_titulo = QLabel("Se revisan 5 cosas")
        self.accion_titulo.setObjectName("fuerte")
        self.estado = QLabel(PRIMER_USO)
        self.estado.setObjectName("caption")
        self.estado.setWordWrap(True)
        self.estado.setMinimumWidth(10)
        self.estado.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        txt.addStretch(1)
        txt.addWidget(self.accion_titulo)
        txt.addWidget(self.estado)
        botones = QHBoxLayout()
        botones.setSpacing(8)
        self.b_arreglar = boton("Arreglar todo", principal=True)
        self.b_arreglar.setEnabled(False)
        self.b_arreglar.setToolTip(ANTES)
        self.b_limpiar = boton("Solo limpiar")
        self.b_limpiar.setEnabled(False)
        botones.addWidget(self.b_arreglar)
        botones.addWidget(self.b_limpiar)
        botones.addStretch(1)
        self.zona_botones = QWidget()
        self.zona_botones.setLayout(botones)
        botones.setContentsMargins(0, 6, 0, 0)
        self.zona_botones.hide()
        txt.addWidget(self.zona_botones)
        txt.addStretch(1)
        abajo.addLayout(txt, 1)
        c.addLayout(abajo)
        self.f_basura = _FichaBasura(self.cifra, self.b_limpiar)
        self.f_basura.reiniciar()
        return t

    # ------------------------------------------------------------ datos en vivo
    def showEvent(self, e):
        super().showEvent(e)
        # schtasks tarda un poco: en otro hilo, para no frenar la ventana
        from ..core import programada
        en_fondo(lambda _: programada.frecuencia(), self._poner_auto, lambda _t: None)
        self._datos_rapidos()
        self.reloj_vivo.start()
        if not self._vivos_cargados:
            self._vivos_cargados = True
            en_fondo(lambda _: self._leer_vivos(), self._poner_vivos, lambda _t: None)

    def hideEvent(self, e):
        super().hideEvent(e)
        self.reloj_vivo.stop()

    def _datos_rapidos(self):
        """Espacio libre en C:, RAM y bateria: lecturas instantaneas, en el hilo de la ventana."""
        try:
            letra = (os.environ.get("SystemDrive") or "C:")[:2]
            uso = shutil.disk_usage(letra + "\\")
            self.f_espacio.dato(_tam(uso.free), f"Libres en {letra}",
                                tema.AMBAR if poco_espacio(uso.free, uso.total) else "")
        except OSError:
            pass
        if not self._analizando and not self.f_ram.boton.isEnabled():
            try:
                ram = rendimiento.memoria()
                self.f_ram.dato(f"{ram.porcentaje} %", "Memoria en uso",
                                tema.ROJO if ram.porcentaje >= 85 else tema.AMBAR if ram.porcentaje >= 70 else "")
            except Exception:     # noqa: BLE001
                pass
        if self._destino_extra:
            bat = _bateria()
            if bat:
                self.f_extra.dato(f"{bat[0]} %", "Batería" + (", cargando" if bat[1] else ""),
                                  tema.AMBAR if bat[0] < 20 and not bat[1] else "")

    @staticmethod
    def _leer_vivos() -> dict:
        """En otro hilo: lo que tarda un poco pero solo lee (programas, privacidad, arranque)."""
        d: dict = {}
        try:
            d["programas"] = len(des.listar_programas())
        except Exception:     # noqa: BLE001
            pass
        try:
            from ..core import privacidad
            est = privacidad.estados()
            d["privacidad"] = (sum(1 for e in est if e.activo), len(est))
        except Exception:     # noqa: BLE001
            pass
        try:
            d["inicio"] = sum(1 for e in inicio.listar() if e.activo)
        except Exception:     # noqa: BLE001
            pass
        return d

    def _poner_vivos(self, d: dict):
        if "programas" in d and not self.f_restos.boton.isEnabled():
            self.f_restos.dato(str(d["programas"]), "Programas instalados")
        if "privacidad" in d:
            hechos, total = d["privacidad"]
            self.f_privacidad.dato(f"{hechos} de {total}", "Ajustes de privacidad puestos",
                                   tema.VERDE if hechos == total else "")
        if "inicio" in d and not self.f_inicio.boton.isEnabled() and not self._analizando:
            self.f_inicio.dato(f"{d['inicio']} programas", "Arrancan con Windows",
                               tema.AMBAR if d["inicio"] > 8 else "")

    def _poner_auto(self, frec: str):
        self._auto = frec
        self.poner_resumen()

    def poner_resumen(self):
        total, n, ultima = historial.resumen()
        if n:
            self.resumen.setText(f"NightkeeperPC ha liberado {_tam(total)} en {n} "
                                 f"limpieza{'s' if n != 1 else ''} · la última, el {fecha_corta(ultima)}")
        else:
            self.resumen.setText("Aún no hay limpiezas registradas.")
        if not self._destino_extra:
            self.f_extra.dato(_tam(total) if n else "0 B",
                              f"Liberados en {n} limpieza{'s' if n != 1 else ''}" if n else "Aún sin limpiezas")
        try:
            from ..core import salud
            malos = salud.ultima_alerta()
        except Exception:     # noqa: BLE001
            malos = []
        self.aviso_disco.setText(f"Un disco tiene avisos: {', '.join(malos)}. Conviene revisarlo y "
                                 "tener copia de tus archivos." if malos else "")
        self.fila_disco.setVisible(bool(malos))
        try:
            from ..core import informe
            c = informe.ultima()
        except Exception:     # noqa: BLE001
            c = None
        lineas = []
        if self._auto is not None:
            from ..core import actualizador, programada
            if self._auto:
                incluye = "limpieza" + (" y actualizaciones"
                                        if actualizador.politicas().get("automatico") else "")
                lineas.append(f"Mantenimiento automático: {programada.NOMBRES[self._auto].lower()}. "
                              f"Incluye {incluye}.")
            else:
                lineas.append("Mantenimiento automático apagado: lo enciendes en Limpieza, arriba a "
                              "la derecha.")
        if c:
            lineas.append(f"El último, el {fecha_corta(c['inicio'])}: "
                          f"{coma(informe.resumen(c)).removeprefix('Hecho: ')}.")
        self.ultima_auto.setText(" ".join(lineas))
        self.ultima_auto.setStyleSheet(f"color: {tema.AMBAR};" if c and informe.problemas(c) else "")
        self._pie_visible()

    def _pie_visible(self):
        """En ventanas bajas el pie va en una sola linea: lo del mantenimiento automatico pasa al
        tooltip del resumen (y se ve completo al pasar el raton)."""
        texto = self.ultima_auto.text()
        self.ultima_auto.setVisible(bool(texto) and not self._bajo)
        self.resumen.setToolTip(texto if self._bajo else "")

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._acomodar_alto()

    def eventFilter(self, obj, e):
        from PySide6.QtCore import QEvent
        if obj is self.parentWidget() and e.type() == QEvent.Resize:
            self._acomodar_alto()
        return super().eventFilter(obj, e)

    def _acomodar_alto(self):
        """En ventanas bajas se compacta todo para que quepa sin desplazarse. Se mira el alto de lo
        que se ve (el visor de la pagina), no el de la pagina, que crece hasta su minimo."""
        padre = self.parentWidget()
        if padre is not None and not getattr(self, "_mirando_padre", False):
            self._mirando_padre = True
            padre.installEventFilter(self)
        bajo = (padre.height() if padre is not None else self.height()) < 700
        if bajo != self._bajo:
            self._bajo = bajo
            self.grande.relleno(18 if bajo else 28)
            for aviso in (self.fila_disco, self.fila_espacio):
                aviso.relleno(6 if bajo else 12)
            self.grande.capa.setSpacing(2 if bajo else 6)
            self.layout().setContentsMargins(24, 2 if bajo else 6, 24, 6 if bajo else 12)
            self.f_basura.compactar(bajo)
            for f in self.chicas:
                f.compactar(bajo)
            self.titulo.setStyleSheet("font-size: 24px;" if bajo else "")
            self._pie_visible()

    def ver_historial(self):
        from .dialogos import DialogoHistorial
        DialogoHistorial(self).exec()

    def _alternar_detalle(self):
        ver = self.vista.currentIndex() == 0
        self.vista.setCurrentIndex(1 if ver else 0)
        self.b_detalle.setText("Ver resumen" if ver else "Ver detalle")

    # ------------------------------------------------------------ analisis
    def _ocupado(self) -> bool:
        return self._analizando or self._arreglando

    def _apagar_botones(self):
        self.b_arreglar.setEnabled(False)
        for f in self.fichas:
            if isinstance(f, Ficha):
                f._activar(False, ANTES)
            else:
                f.boton.setEnabled(False)

    def _reactivar(self):
        """Vuelve a encender los botones con los datos que ya hay (tras un fallo)."""
        for f in self.fichas:
            activo = f.valor.text() not in ("—", "…", "Sin revisar") and (not isinstance(f, Ficha) or bool(self.datos))
            if isinstance(f, Ficha):
                f._activar(activo, f.ayuda if activo else ANTES)
            else:
                f.boton.setEnabled(activo)
        basura = sum(a.bytes for a in self.analisis.values()) if self.analisis else 0
        hay_basura = self.f_basura.boton.isEnabled() and basura > 0
        self.f_basura.boton.setEnabled(hay_basura)
        ram = self.datos.get("ram")
        hay_ram = self.f_ram.boton.isEnabled() and ram is not None and ram.porcentaje >= 50
        self.b_arreglar.setEnabled(hay_basura or hay_ram)

    def _trabajando(self, texto: str, detalle: str):
        self.accion_titulo.setText(texto)
        self.estado.setText(detalle)

    def analizar(self):
        if self._ocupado():
            return
        self._analizando = True
        self.boton.poner("Analizando", "", trabajando=True)
        self.boton.progreso(0)
        self._apagar_botones()
        self.zona_botones.hide()
        self._trabajando("Revisando tu PC…", "Puedes seguir usando la PC mientras tanto.")
        admin = sistema.es_admin()

        self.bitacora.reiniciar()
        self.vista.setCurrentIndex(1)
        self.b_detalle.hide()
        fichas = {"basura": self.f_basura, "ram": self.f_ram, "inicio": self.f_inicio,
                  "restos": self.f_restos, "drivers": self.f_drivers}
        tam = _tam
        total_pasos = len(PASOS)

        def trabajo(avisar):
            d = {}

            def avance(paso: int, parte: float = 0.0):
                avisar(("progreso", (paso + parte) / total_pasos))

            # --- basura: una linea por cada cosa revisada
            avisar(("paso", "basura"))
            d["cats"] = cats = elegir_categorias(limpieza.todas(), historial.marcas(), admin)
            d["basura"], total, archivos = {}, 0, 0
            for n, c in enumerate(cats, 1):
                avisar(("ahora", f"Archivos basura ({n}/{len(cats)}): {c.nombre}   {_ruta_de(c)}"))
                a = c.analizar()
                d["basura"][c.clave] = a
                total += a.bytes
                archivos += a.elementos
                if a.bytes or a.elementos:
                    avisar(("log", f"{c.nombre:<42} {a.elementos:>7} archivos  {tam(a.bytes):>10}"))
                else:
                    avisar(("log", f"{c.nombre:<42} limpio", tema.SECUNDARIO))
                avance(0, n / max(1, len(cats)))
            avisar(("hecho", "basura", _tam(total), tema.AMBAR if total > 500 * 1024 ** 2 else tema.VERDE))
            # --- RAM
            avisar(("paso", "ram"))
            avisar(("ahora", "Midiendo la memoria RAM…"))
            d["ram"] = ram = rendimiento.memoria()
            avisar(("log", f"{'Memoria RAM':<42} {ram.porcentaje}% en uso ({tam(ram.en_uso)} de {tam(ram.total)})"))
            avisar(("hecho", "ram", f"{ram.porcentaje} %", tema.AMBAR if ram.porcentaje >= 70 else tema.VERDE))
            avance(2)
            # --- arranque
            avisar(("paso", "inicio"))
            avisar(("ahora", "Leyendo lo que arranca con Windows…"))
            activos = 0
            for e in inicio.listar():         # incluye las tareas de otros programas al iniciar
                activos += bool(e.activo)
                tipo = "Tarea" if e.es_tarea else "Arranque"
                avisar(("log", f"{tipo}: {e.nombre:<32} {'arranca solo' if e.activo else 'desactivado'}",
                        "" if e.activo else tema.SECUNDARIO))
            d["inicio"] = activos
            avisar(("hecho", "inicio", f"{activos} activos", tema.AMBAR if activos > 8 else tema.VERDE))
            avance(3)
            # --- restos
            avisar(("paso", "restos"))
            try:
                restos = des.buscar_restos_antiguos(lambda t: avisar(("ahora", f"Restos: {t}")))
                seguros = [r for r in restos if r.marcado]
                for r in seguros[:40]:
                    avisar(("log", f"Resto: {r.programa or os.path.basename(str(r.ruta)) or r.ruta}  ·  {r.motivo}",
                            tema.AMBAR))
                d["restos"] = len(seguros)
            except Exception as e:     # noqa: BLE001
                avisar(("log", f"Restos: no se pudo revisar ({e})", tema.ROJO))
                d["restos"] = 0
            try:
                d["programas"] = len(des.listar_programas())
            except Exception:     # noqa: BLE001
                d["programas"] = None
            avisar(("hecho", "restos", str(d["restos"]), tema.AMBAR if d["restos"] else tema.VERDE))
            avance(4)
            # --- drivers
            avisar(("paso", "drivers"))
            avisar(("ahora", "Revisando el estado de cada dispositivo…"))
            try:
                lista = drivers.listar_drivers()
                malos = [x for x in lista if x.problema]
                avisar(("log", f"{'Dispositivos revisados':<42} {len(lista)}"))
                for x in malos:
                    avisar(("log", f"Driver: {x.dispositivo}  ·  {x.problema}", tema.ROJO))
                d["drivers"] = len(malos)
                d["dispositivos"] = len(lista)
            except Exception:     # noqa: BLE001
                d["drivers"] = 0
            avisar(("hecho", "drivers", f"{d['drivers']} con problema", tema.ROJO if d["drivers"] else tema.VERDE))
            avance(5)
            # --- espacio libre en el disco de Windows (rapido; solo se avisa si queda poco)
            try:
                letra = (os.environ.get("SystemDrive") or "C:")[:2]
                uso = shutil.disk_usage(letra + "\\")
                d["espacio"] = (letra, uso.free, uso.total)
            except OSError:
                d["espacio"] = None
            avisar(("ahora", "Análisis terminado."))
            return d

        def avance(m):
            if isinstance(m, tuple) and m[0] == "progreso":
                self.boton.progreso(m[1])
                return
            self.bitacora.recibir(m)
            if isinstance(m, tuple) and m[0] == "paso":
                fichas[m[1]].revisando()
                self.estado.setText(f"Ahora: {dict(PASOS)[m[1]].lower()}.")

        en_fondo(trabajo, self._resultado, self._fallo, avance)

    def _resultado(self, d):
        self._analizando = False
        self.datos = d
        self.cats = d["cats"]
        self.analisis = d["basura"]
        basura = sum(a.bytes for a in self.analisis.values())
        ram = d["ram"]
        puntos = 100
        puntos -= min(30, int(basura / (1024 ** 3) * 10))            # 10 puntos por GB, max 30
        puntos -= max(0, (ram.porcentaje - 60)) // 2
        puntos -= min(15, max(0, d["inicio"] - 5) * 3)
        puntos -= min(15, d["restos"] * 2)
        puntos -= min(20, d["drivers"] * 10)
        puntos = max(5, puntos)
        self.medidor.poner(puntos, str(puntos), "")
        self.medidor.show()
        self.boton.poner("Analizar", "otra vez", trabajando=False)

        archivos = sum(a.elementos for a in self.analisis.values())
        n_archivos = f"{archivos:,}".replace(",", " ")
        self.f_basura.poner(_tam(basura),
                            f"en {n_archivos} archivos temporales, caché y restos que se pueden borrar "
                            "sin problema" if basura else "No hay archivos basura que valga la pena borrar.",
                            "", basura > 0)
        self.f_ram.poner(f"{ram.porcentaje} %", "Memoria en uso",
                         tema.ROJO if ram.porcentaje >= 85 else tema.AMBAR if ram.porcentaje >= 70 else "")
        self.f_ram.setToolTip(f"{_tam(ram.en_uso)} de {_tam(ram.total)} en uso. {self.f_ram.ayuda}")
        self.f_inicio.poner(f"{d['inicio']} programas", "Arrancan con Windows",
                            tema.AMBAR if d["inicio"] > 8 else "")
        progs = d.get("programas")
        self.f_restos.poner(f"{d['restos']} restos" if d["restos"] else (str(progs) if progs else "0 restos"),
                            "De programas quitados" if d["restos"] else
                            ("Programas instalados, sin restos" if progs else "Sin restos de programas"),
                            tema.AMBAR if d["restos"] else "")
        self.f_drivers.poner("Todo bien" if not d["drivers"] else f"{d['drivers']} con fallas",
                             "Drivers" if not d["drivers"] else "Drivers con problemas",
                             tema.ROJO if d["drivers"] else tema.VERDE)
        self.f_drivers.setToolTip(f"{d.get('dispositivos', 0)} dispositivos revisados. {self.f_drivers.ayuda}")
        if puntos >= 90:
            self.sub.setText("Tu PC está en muy buen estado. Igual te dejo lo que encontré.")
        elif puntos >= 70:
            self.sub.setText("Tu PC está bien. Hay un par de cosas que puedo ordenar.")
        else:
            self.sub.setText("Tu PC necesita una limpieza. Abajo te digo qué encontré.")
        esp = d.get("espacio")
        if esp and poco_espacio(esp[1], esp[2]):
            letra, libre, total = esp
            self.aviso_espacio.setText(f"Queda poco espacio en {letra} {_tam(libre)} libres de {_tam(total)}.")
            self.fila_espacio.show()
        else:
            self.fila_espacio.hide()
        self.b_arreglar.setEnabled(basura > 0 or ram.porcentaje >= 50)
        self.b_arreglar.setToolTip("Borra los archivos basura que tienes marcados en Limpieza (nunca la "
                                   "papelera) y libera la RAM. Lo demás se revisa en su sección."
                                   if self.b_arreglar.isEnabled() else "No hay nada que arreglar aquí.")
        self.zona_botones.setVisible(self.b_arreglar.isEnabled() or self.b_limpiar.isEnabled())
        self.vista.setCurrentIndex(0)
        self.b_detalle.setText("Ver detalle")
        self.b_detalle.show()
        self.accion_titulo.setText(self.mensaje or "Análisis listo")
        self.estado.setText("Nada se borra sin que lo veas antes." if self.zona_botones.isVisible()
                            else "No hace falta limpiar nada por ahora.")
        self.mensaje = ""
        self._datos_rapidos()

    def _fallo(self, texto):
        self._analizando = False
        self._arreglando = False
        self.boton.poner("Analizar", "", trabajando=False)
        # si fallo el analisis, las fichas que se quedaron en «Revisando…» vuelven a su estado inicial
        for f in self.fichas:
            if f.valor.text() == "…":
                f.reiniciar()
        # y lo que ya tenia datos (o la limpieza que fallo) vuelve a poder usarse
        self._reactivar()
        self.bitacora.fallo()
        self.accion_titulo.setText("Algo salió mal")
        self.estado.setText("Puedes volver a intentarlo.")
        self.zona_botones.setVisible(self.b_arreglar.isEnabled() or self.b_limpiar.isEnabled())
        informar(self, "No se pudo", texto, error=True)

    # ------------------------------------------------------------ arreglar
    def _limpiar(self, avisar, cats: list, analisis: dict) -> int:
        """Corre en otro hilo: recibe copias y no toca `self` (el analisis se vacia en `_hecho`).
        Avisa (texto, avance 0..1)."""
        total = 0
        antes = historial.libre()
        hechas = []
        pendientes = [c for c in cats if (a := analisis.get(c.clave)) and (a.bytes or a.elementos)]
        for i, c in enumerate(pendientes):
            avisar((f"Limpiando: {c.nombre}…", i / max(1, len(pendientes))))
            total += c.limpiar(analisis[c.clave]).liberado
            hechas.append(c.nombre)
        if hechas:
            historial.registrar("Panel", total, antes, hechas)
        return total

    def _a_borrar(self) -> list[str]:
        """Nombres de lo que se va a limpiar, para decirlo antes de borrar."""
        return [c.nombre for c in self.cats
                if (a := self.analisis.get(c.clave)) and (a.bytes or a.elementos)]

    def _empezar(self, texto: str, detalle: str = ""):
        self._arreglando = True
        self._apagar_botones()
        self.zona_botones.hide()
        self.boton.poner(texto, "", trabajando=True)
        self._trabajando(f"{texto}…", detalle)

    def _avance_limpieza(self, m, escala: float = 1.0):
        texto, parte = m if isinstance(m, tuple) else (str(m), None)
        self.estado.setText(texto)
        if parte is not None:
            self.boton.progreso(parte * escala)

    def limpiar_basura(self):
        if self._ocupado() or not self.analisis:
            return
        nombres = "\n".join(f"• {n}" for n in self._a_borrar())
        if not nombres or not preguntar(
                self, "Limpiar", f"Se va a borrar:\n\n{nombres}\n\nLa papelera no se toca. ¿Continuar?",
                si="Limpiar"):
            return
        self._empezar("Limpiando")
        cats, analisis = list(self.cats), dict(self.analisis)
        en_fondo(lambda avisar: self._limpiar(avisar, cats, analisis),
                 lambda t: self._hecho(f"Listo: se liberaron {_tam(t)} de disco."),
                 self._fallo, self._avance_limpieza)

    def liberar_ram(self):
        if self._ocupado():
            return
        self._empezar("Liberando", "Memoria RAM que no se está usando.")
        en_fondo(lambda _: rendimiento.liberar_ram(),
                 lambda r: self._hecho(f"Listo: se liberaron {_tam(r[0])} de RAM."),
                 self._fallo)

    def arreglar(self):
        if self._ocupado():
            return
        nombres = "\n".join(f"• {n}" for n in self._a_borrar()) if self.analisis else ""
        texto = (f"Se va a borrar:\n\n{nombres}\n\nY se liberará la RAM. La papelera no se toca. ¿Continuar?"
                 if nombres else "Se liberará la RAM. ¿Continuar?")
        if not preguntar(self, "Arreglar todo", texto, si="Arreglar"):
            return
        self._empezar("Arreglando")
        cats, analisis = list(self.cats), dict(self.analisis)

        def trabajo(avisar):
            disco = self._limpiar(avisar, cats, analisis) if analisis else 0
            avisar(("Liberando RAM…", 1.0))
            ram, _ = rendimiento.liberar_ram()
            return disco, ram

        en_fondo(trabajo, lambda r: self._hecho(
            f"Listo: {_tam(r[0])} de disco y {_tam(r[1])} de RAM liberados."), self._fallo,
            lambda m: self._avance_limpieza(m, 0.9))

    def _hecho(self, texto: str):
        self._arreglando = False
        self.analisis = {}            # ya se limpio: lo que habia se volvera a medir
        self.poner_resumen()
        self.boton.poner("Analizar", "", trabajando=False)
        self.mensaje = texto
        self.analizar()
