"""Panel principal: un boton grande que revisa toda la PC y la deja lista con un clic."""
from __future__ import annotations

from PySide6.QtCore import QPointF, Qt, QTimer, Signal
import os
import shutil

from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (QAbstractItemView, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QListWidget, QVBoxLayout, QWidget)

from ..core import desinstalador as des
from ..core import drivers, historial, inicio, limpieza, rendimiento, sistema
from . import efectos, tema
from .comunes import boton, en_fondo, informar, preguntar


# cada tarjeta y cada paso del analisis lleva el color de la seccion a la que lleva
DESTINO = {"basura": "limpieza", "ram": "rendimiento", "inicio": "inicio",
           "restos": "desinstalador", "drivers": "drivers"}
ANTES = "Pulsa ANALIZAR primero."     # tooltip de los botones apagados antes de analizar
POCO_LIBRE = 0.10      # menos de esto libre en el disco de Windows: se sugiere «Espacio en disco»


def poco_espacio(libre: int, total: int) -> bool:
    """True si el disco de Windows tiene menos del 10 % libre (o menos de 5 GB)."""
    return total > 0 and (libre / total < POCO_LIBRE or libre < 5 * 1024 ** 3)


PRIMER_USO = ("Para empezar: 1) pulsa ANALIZAR, 2) revisa lo que encuentra en las tarjetas y "
              "3) pulsa «Arreglar todo». No se borra nada sin que lo pidas.")


class Ficha(QFrame):
    """Tarjeta de resultado: icono, titulo, numero grande, explicacion y un boton. Es la puerta a
    su seccion, asi que se viste con el color de esa seccion (el numero conserva el color de estado)."""

    def __init__(self, icono: str, titulo: str, accion: str, seccion: str = "panel", ayuda: str = "",
                 inicial: str = ""):
        super().__init__()
        self.inicial = inicial or "Pulsa «Analizar»"
        self.setObjectName("ficha")
        self.icono_nombre = icono
        self.c1, self.c2, _ = tema.seccion(seccion)
        c1, c2 = self.c1, self.c2
        self._marca = None          # icono grande y tenue del fondo (se crea al pintar)
        self.setStyleSheet(
            "QFrame#ficha { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, "
            f"stop:0 {tema.rgba(c1, 0.11)}, stop:0.42 rgba(255,255,255,0.045), stop:1 rgba(255,255,255,0.02));"
            f" border: 1px solid {tema.rgba(c1, 0.22)}; border-radius: 16px; }}"
            f" QFrame#ficha:hover {{ border-color: {tema.rgba(c1, 0.6)}; }}")
        c = QVBoxLayout(self)
        c.setContentsMargins(16, 16, 16, 16)
        c.setSpacing(6)
        arriba = QHBoxLayout()
        arriba.setSpacing(10)
        ico = QLabel()
        ico.setPixmap(efectos.mosaico(icono, c1, c2, 34))
        ico.setFixedSize(34, 34)
        t = QLabel(titulo.upper())
        t.setObjectName("seccion")
        t.setStyleSheet(f"color: {c1};")
        t.setWordWrap(True)
        arriba.addWidget(ico, 0, Qt.AlignVCenter)
        arriba.addWidget(t, 1, Qt.AlignVCenter)
        c.addLayout(arriba)
        c.addSpacing(4)
        self.valor = QLabel("—")
        self.valor.setObjectName("grande")
        self.valor.setStyleSheet(f"color: {tema.APAGADO};")
        self.detalle = QLabel(self.inicial)
        self.detalle.setObjectName("tenue")
        self.detalle.setWordWrap(True)
        c.addWidget(self.valor)
        c.addWidget(self.detalle)
        c.addStretch(1)
        self.boton = boton(accion)
        self.boton.setEnabled(False)
        self.boton.setCursor(Qt.PointingHandCursor)
        self.ayuda = ayuda
        self.boton.setToolTip(ANTES)
        self.boton.setStyleSheet(
            f"QPushButton {{ background: {tema.rgba(c1, 0.14)}; border: 1px solid {tema.rgba(c1, 0.45)};"
            f" color: {c1}; border-radius: 16px; padding: 0 18px; min-height: 32px; }}"
            f" QPushButton:hover {{ background: {tema.rgba(c1, 0.26)}; border-color: {c1}; color: #FFFFFF; }}"
            f" QPushButton:pressed {{ background: {tema.rgba(c2, 0.30)}; }}"
            " QPushButton:disabled { background: rgba(255,255,255,0.03); border-color: rgba(255,255,255,0.07);"
            f" color: {tema.APAGADO}; }}"
            # esta hoja propia le gana a la global: el borde de foco del teclado va aqui tambien
            f" QPushButton:focus {{ border-color: {tema.ACENTO_CLARO}; color: #FFFFFF; }}")
        c.addWidget(self.boton, 0, Qt.AlignLeft)

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        # linea de acento arriba, del color de la seccion, que se desvanece hacia la derecha
        r = 16
        g = QLinearGradient(r, 0, self.width() - r, 0)
        g.setColorAt(0, tema.con_alfa(self.c1, 0.95))
        g.setColorAt(0.55, tema.con_alfa(self.c2, 0.45))
        g.setColorAt(1, tema.con_alfa(self.c2, 0.0))
        p.setPen(QPen(QBrush(g), 2, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(r, 1.5), QPointF(self.width() - r, 1.5))
        # icono grande y tenue de fondo, solo si sobra espacio (no tapa texto ni boton)
        lado = 88
        x = self.width() - lado - 12
        y = self.boton.geometry().top() - lado - 6
        if x > 60 and y > self.detalle.geometry().bottom() + 8:
            if self._marca is None:
                self._marca = efectos.icono(self.icono_nombre, self.c1, lado).pixmap(lado, lado)
            p.setOpacity(0.07)
            p.drawPixmap(int(x), int(y), self._marca)
        p.end()

    def compactar(self, bajo: bool):
        m = 14 if bajo else 16
        self.layout().setContentsMargins(m, m, m, 12 if bajo else 16)
        self.layout().setSpacing(4 if bajo else 6)

    def revisando(self):
        self.valor.setText("…")
        self.valor.setStyleSheet(f"color: {self.c1};")
        self.detalle.setText("Revisando…")
        self.boton.setEnabled(False)

    def reiniciar(self):
        """Vuelve al estado de antes de analizar (por ejemplo si el analisis fallo a medias)."""
        self.valor.setText("—")
        self.valor.setStyleSheet(f"color: {tema.APAGADO};")
        self.detalle.setText(self.inicial)
        self.boton.setEnabled(False)
        self.boton.setToolTip(ANTES)

    def poner(self, valor: str, detalle: str, color: str = tema.TEXTO, activo: bool = True):
        self.valor.setText(valor)
        self.valor.setStyleSheet(f"color: {color};")
        self.detalle.setText(detalle)
        self.boton.setEnabled(activo)
        self.boton.setToolTip(self.ayuda)


PASOS = (("basura", "Archivos basura"), ("ram", "Memoria"), ("inicio", "Arranque"),
         ("restos", "Restos"), ("drivers", "Drivers"))


class Bitacora(QFrame):
    """Lo que el analisis va revisando, en vivo: los pasos arriba, el elemento actual y la lista
    de lo ya revisado con lo que se encontro."""

    def __init__(self):
        super().__init__()
        self.setObjectName("ficha")
        c = QVBoxLayout(self)
        c.setContentsMargins(16, 12, 16, 10)
        c.setSpacing(6)
        fila = QHBoxLayout()
        fila.setSpacing(6)
        self.pasos: dict[str, QLabel] = {}
        for clave, titulo in PASOS:
            l = QLabel()
            l.setProperty("titulo", titulo)
            l.setTextFormat(Qt.RichText)
            l.setMinimumWidth(10)
            self.pasos[clave] = l
            fila.addWidget(l, 1)
        c.addLayout(fila)
        fila2 = QHBoxLayout()
        self.ahora = QLabel("")
        self.ahora.setStyleSheet(f"color: {tema.ACENTO_CLARO};")
        self.ahora.setMinimumWidth(10)
        self.cuenta = QLabel("")
        self.cuenta.setObjectName("tenue")
        fila2.addWidget(self.ahora, 1)
        fila2.addWidget(self.cuenta)
        c.addLayout(fila2)
        self.lista = QListWidget()
        self.lista.setObjectName("bitacora")
        self.lista.setSelectionMode(QAbstractItemView.NoSelection)
        self.lista.setFocusPolicy(Qt.NoFocus)
        self.lista.setFixedHeight(118)
        self.lista.setStyleSheet(
            f"QListWidget#bitacora {{ background: rgba(0,0,0,0.18); border: 1px solid {tema.BORDE_VIDRIO};"
            f" border-radius: 10px; padding: 4px 8px; color: {tema.TENUE};"
            " font-family: 'Cascadia Mono', Consolas, monospace; font-size: 12px; }"
            " QListWidget#bitacora::item { padding: 1px 0; }")
        c.addWidget(self.lista)
        self.reiniciar()

    def _pastilla(self, clave: str, marca: str, linea: str, texto: str, fondo: str, borde: str,
                  negrita: bool = False):
        l = self.pasos[clave]
        peso = 700 if negrita else 600
        l.setText(f"<span style='font-size:12px; font-weight:{peso}; color:{texto};'>{marca}&nbsp;"
                  f"{l.property('titulo')}</span>"
                  f"<br><span style='font-size:11px; color:{linea};'>{self._sub.get(clave, '')}</span>")
        l.setStyleSheet(f"QLabel {{ background: {fondo}; border: 1px solid {borde}; border-radius: 10px;"
                        " padding: 5px 9px; }")

    def reiniciar(self):
        self.lista.clear()
        self.n = 0
        self.cuenta.setText("")
        self.ahora.setText("")
        self.ahora.setStyleSheet(f"color: {tema.ACENTO_CLARO};")
        self._sub = {clave: "en espera" for clave in self.pasos}
        for clave in self.pasos:
            self._pastilla(clave, "○", tema.TENUE, tema.TENUE, "rgba(255,255,255,0.03)",
                           "rgba(255,255,255,0.09)")

    def paso(self, clave: str):
        c1, _, _ = tema.seccion(DESTINO.get(clave, "panel"))
        self._sub[clave] = "revisando…"
        self._pastilla(clave, "◉", c1, c1, tema.rgba(c1, 0.16), tema.rgba(c1, 0.60), negrita=True)
        self.ahora.setStyleSheet(f"color: {c1};")

    def hecho(self, clave: str, resumen: str, color: str = tema.VERDE):
        c1, _, _ = tema.seccion(DESTINO.get(clave, "panel"))
        self._sub[clave] = resumen
        # el borde recuerda la seccion; el resultado lleva el color de estado
        self._pastilla(clave, "✓", color, tema.TEXTO, tema.rgba(c1, 0.07), tema.rgba(c1, 0.30))
        self.ahora.setStyleSheet(f"color: {tema.SUAVE};")

    def fallo(self):
        """El analisis se corto: los pasos que iban a la mitad quedan marcados en rojo.
        Si no habia ningun paso a la mitad (fallo una limpieza, no el analisis) no cambia nada."""
        if "revisando…" not in self._sub.values():
            return
        for clave in self.pasos:
            if self._sub.get(clave) == "revisando…":
                self._sub[clave] = "no se pudo"
                self._pastilla(clave, "✕", tema.ROJO, tema.TEXTO, tema.rgba(tema.ROJO, 0.08),
                               tema.rgba(tema.ROJO, 0.35))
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
        """Mensajes del hilo del analisis: ("paso", clave), ("ahora", texto),
        ("log", texto[, color]) o ("hecho", clave, resumen[, color])."""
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
    """Medidor de la salud de la PC. Aqui un valor alto es bueno: el Medidor base piensa en la RAM
    y pintaria de rojo una PC sana. Usa los mismos colores que el titulo (verde, ambar, rojo)."""

    @staticmethod
    def color_para(valor: float) -> str:
        return tema.VERDE if valor >= 85 else tema.AMBAR if valor >= 60 else tema.ROJO

    def poner(self, valor: float, texto: str = "", subtexto: str = ""):
        col = self.color_para(valor)
        self.colores = (col, QColor(col).darker(135).name())
        super().poner(valor, texto, subtexto)

    def color(self) -> str:
        return self.color_para(self.valor) if self.valor else self.colores[0]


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

        capa = QVBoxLayout(self)
        capa.setContentsMargins(34, 10, 34, 24)
        capa.setSpacing(14)

        arriba = QHBoxLayout()
        arriba.setSpacing(30)
        self.boton = efectos.BotonAnalisis("ANALIZAR", 236)
        arriba.addWidget(self.boton, 0, Qt.AlignVCenter)
        texto = QVBoxLayout()
        texto.setSpacing(8)
        self.titulo = QLabel("Revisa tu PC en un clic")
        self.titulo.setObjectName("titulo")
        self.titulo.setWordWrap(True)
        self._bajo = False
        self._color_titulo = ""
        self.titulo.setStyleSheet("font-size: 26px;")
        self.sub = QLabel("Busca archivos basura, memoria ocupada, programas que arrancan solos, "
                          "restos de programas borrados y drivers con problemas.")
        self.sub.setObjectName("subtitulo")
        self.sub.setWordWrap(True)
        self.medidor = MedidorSalud(120, 9)
        self.medidor.poner(0, "—", "salud")
        fila = QHBoxLayout()
        self.b_arreglar = boton("Arreglar todo", principal=True)
        self.b_arreglar.setMinimumWidth(200)
        self.b_arreglar.setEnabled(False)
        self.b_arreglar.setToolTip(ANTES)
        efectos.brillo(self.b_arreglar)
        self.estado = QLabel(PRIMER_USO)
        self.estado.setObjectName("tenue")
        self.estado.setWordWrap(True)
        fila.addWidget(self.b_arreglar)
        fila.addSpacing(10)
        fila.addWidget(self.estado, 1)
        texto.addStretch(1)
        texto.addWidget(self.titulo)
        texto.addWidget(self.sub)
        texto.addSpacing(10)
        texto.addLayout(fila)
        fila_h = QHBoxLayout()
        self.resumen = QLabel("")
        self.resumen.setObjectName("tenue")
        self.resumen.setWordWrap(True)
        self.b_historial = boton("Ver historial")
        self.b_historial.clicked.connect(self.ver_historial)
        fila_h.addWidget(self.resumen, 1)
        fila_h.addSpacing(8)
        fila_h.addWidget(self.b_historial, 0, Qt.AlignVCenter)
        texto.addLayout(fila_h)
        # el aviso de disco va aparte y en rojo: es lo mas importante y no debe quedar escondido
        self.fila_disco = QWidget()
        fila_d = QHBoxLayout(self.fila_disco)
        fila_d.setContentsMargins(0, 0, 0, 0)
        self.aviso_disco = QLabel("")
        self.aviso_disco.setWordWrap(True)
        self.aviso_disco.setStyleSheet(f"color: {tema.ROJO}; font-weight: 600;")
        self.b_discos = boton("Ver salud de los discos")
        self.b_discos.setToolTip("Te lleva a Herramientas → Salud de los discos")
        self.b_discos.clicked.connect(lambda: self.ir_a.emit("Salud de los discos"))
        fila_d.addWidget(self.aviso_disco, 1)
        fila_d.addSpacing(8)
        fila_d.addWidget(self.b_discos, 0, Qt.AlignVCenter)
        self.fila_disco.hide()
        texto.addWidget(self.fila_disco)
        # poco espacio libre en el disco de Windows (sale del analisis): lleva a «Espacio en disco»
        self.fila_espacio = QWidget()
        fila_e = QHBoxLayout(self.fila_espacio)
        fila_e.setContentsMargins(0, 0, 0, 0)
        self.aviso_espacio = QLabel("")
        self.aviso_espacio.setWordWrap(True)
        self.aviso_espacio.setStyleSheet(f"color: {tema.AMBAR}; font-weight: 600;")
        self.b_espacio = boton("Ver qué lo ocupa")
        self.b_espacio.setToolTip("Te lleva a «Espacio en disco»")
        self.b_espacio.clicked.connect(lambda: self.ir_a.emit("Espacio en disco"))
        fila_e.addWidget(self.aviso_espacio, 1)
        fila_e.addSpacing(8)
        fila_e.addWidget(self.b_espacio, 0, Qt.AlignVCenter)
        self.fila_espacio.hide()
        texto.addWidget(self.fila_espacio)
        self.ultima_auto = QLabel("")
        self.ultima_auto.setObjectName("tenue")
        self.ultima_auto.setWordWrap(True)
        self.ultima_auto.hide()
        texto.addWidget(self.ultima_auto)
        texto.addStretch(1)
        arriba.addLayout(texto, 1)
        arriba.addWidget(self.medidor, 0, Qt.AlignVCenter)
        capa.addLayout(arriba)

        self.bitacora = Bitacora()
        self.bitacora.hide()
        capa.addWidget(self.bitacora)

        rejilla = QGridLayout()
        rejilla.setSpacing(14)
        self.f_basura = Ficha("basura", "Archivos basura", "Limpiar", DESTINO["basura"],
                              "Borra aquí mismo los archivos basura encontrados",
                              "Temporales y caché que solo ocupan espacio (lo que marcaste en Limpieza).")
        self.f_ram = Ficha("memoria", "Memoria RAM", "Liberar", DESTINO["ram"],
                           "Libera aquí mismo la memoria RAM que no se está usando",
                           "Cuánta memoria está ocupada ahora mismo.")
        self.f_inicio = Ficha("inicio", "Arranque", "Revisar", DESTINO["inicio"],
                              "Te lleva a «Inicio de Windows» para elegir qué arranca solo",
                              "Programas y tareas que se abren solos al prender la PC.")
        self.f_restos = Ficha("desinstalador", "Restos", "Revisar", DESTINO["restos"],
                              "Te lleva al Desinstalador para revisar los restos",
                              "Carpetas que dejaron programas que ya borraste.")
        self.f_drivers = Ficha("drivers", "Drivers", "Revisar", DESTINO["drivers"],
                               "Te lleva a Drivers para ver qué dispositivo falla",
                               "Dispositivos que Windows marca con problemas.")
        self.fichas = (self.f_basura, self.f_ram, self.f_inicio, self.f_restos, self.f_drivers)
        for i, f in enumerate(self.fichas):
            rejilla.addWidget(f, 0, i)
            rejilla.setColumnStretch(i, 1)      # las cinco del mismo ancho
        capa.addLayout(rejilla, 1)

        self.boton.clicked.connect(self.analizar)
        self.b_arreglar.clicked.connect(self.arreglar)
        self.f_basura.boton.clicked.connect(self.limpiar_basura)
        self.f_ram.boton.clicked.connect(self.liberar_ram)
        self.f_inicio.boton.clicked.connect(lambda: self.ir_a.emit("Inicio de Windows"))
        self.f_restos.boton.clicked.connect(lambda: self.ir_a.emit("Desinstalador"))
        self.f_drivers.boton.clicked.connect(lambda: self.ir_a.emit("Drivers"))
        self.datos: dict = {}
        self._auto = None           # frecuencia del mantenimiento automatico (se lee al mostrarse)
        self.poner_resumen()

    def showEvent(self, e):
        super().showEvent(e)
        # schtasks tarda un poco: en otro hilo, para no frenar la ventana
        from ..core import programada
        en_fondo(lambda _: programada.frecuencia(), self._poner_auto, lambda _t: None)

    def _poner_auto(self, frec: str):
        self._auto = frec
        self.poner_resumen()

    def poner_resumen(self):
        total, n, ultima = historial.resumen()
        if n:
            self.resumen.setText(f"NightkeeperPC ha liberado {sistema.tamano_legible(total)} en {n} "
                                 f"limpieza{'s' if n != 1 else ''} · última: {ultima}")
        else:
            self.resumen.setText("Aún no hay limpiezas registradas.")
        try:
            from ..core import salud
            malos = salud.ultima_alerta()
        except Exception:     # noqa: BLE001
            malos = []
        self.aviso_disco.setText(f"⚠ Disco con aviso: {', '.join(malos)}. Revísalo en Herramientas → "
                                 "Salud de los discos." if malos else "")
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
            lineas.append(f"Último mantenimiento automático, del {c['inicio'].replace('T', ' ')[:16]}: "
                          f"{informe.resumen(c)}")
        self.ultima_auto.setText(" ".join(lineas))
        self.ultima_auto.setStyleSheet(f"color: {tema.AMBAR};" if c and informe.problemas(c) else "")
        self.ultima_auto.setVisible(bool(lineas))
        QTimer.singleShot(0, self._ajustar_textos)

    def resizeEvent(self, e):
        # en ventanas bajas se compacta el boton y la bitacora para que todo quepa sin cortarse
        super().resizeEvent(e)
        bajo = self.height() < 760
        tam = 190 if bajo else 236
        if self.boton.width() != tam:
            self.boton.setFixedSize(tam, tam)
        self.bitacora.lista.setFixedHeight(56 if bajo else 118)
        for f in self.fichas:
            f.compactar(bajo)
        if bajo != self._bajo:
            self._bajo = bajo
            self._estilo_titulo()
        QTimer.singleShot(0, self._ajustar_textos)

    def _estilo_titulo(self, color: str | None = None):
        if color is not None:
            self._color_titulo = color
        tam = 22 if self._bajo else 26
        self.titulo.setStyleSheet(f"font-size: {tam}px;"
                                  + (f" color: {self._color_titulo};" if self._color_titulo else ""))
        QTimer.singleShot(0, self._ajustar_textos)

    def _ajustar_textos(self):
        # los textos que se parten en varias lineas piden su alto real para no quedar cortados
        for l in (self.titulo, self.sub, self.resumen, self.aviso_disco, self.aviso_espacio):
            if l.width() > 50:
                l.setMinimumHeight(max(0, l.heightForWidth(l.width())))   # vacia: -1

    def ver_historial(self):
        from .dialogos import DialogoHistorial
        DialogoHistorial(self).exec()

    # ------------------------------------------------------------ analisis
    def _ocupado(self) -> bool:
        return self._analizando or self._arreglando

    def _apagar_botones(self):
        self.b_arreglar.setEnabled(False)
        for f in self.fichas:
            f.boton.setEnabled(False)

    def _reactivar(self):
        """Vuelve a encender los botones con los datos que ya hay (tras un fallo)."""
        for f in self.fichas:
            f.boton.setEnabled(f.valor.text() not in ("—", "…"))
        basura = sum(a.bytes for a in self.analisis.values()) if self.analisis else 0
        hay_basura = self.f_basura.boton.isEnabled() and basura > 0
        self.f_basura.boton.setEnabled(hay_basura)
        ram = self.datos.get("ram")
        hay_ram = self.f_ram.boton.isEnabled() and ram is not None and ram.porcentaje >= 50
        self.b_arreglar.setEnabled(hay_basura or hay_ram)

    def analizar(self):
        if self._ocupado():
            return
        self._analizando = True
        self.boton.poner("ANALIZANDO", "un momento…", trabajando=True)
        self._apagar_botones()
        admin = sistema.es_admin()

        self.bitacora.reiniciar()
        self.bitacora.show()
        fichas = {"basura": self.f_basura, "ram": self.f_ram, "inicio": self.f_inicio,
                  "restos": self.f_restos, "drivers": self.f_drivers}
        tam = sistema.tamano_legible

        def trabajo(avisar):
            d = {}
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
                    avisar(("log", f"{c.nombre:<42} {a.elementos:>7} archivos  {tam(a.bytes):>10}",
                            tema.SUAVE))
                else:
                    avisar(("log", f"{c.nombre:<42} limpio"))
            avisar(("hecho", "basura", tam(total), tema.AMBAR if total > 500 * 1024 ** 2 else tema.VERDE))
            # --- RAM
            avisar(("paso", "ram"))
            avisar(("ahora", "Midiendo la memoria RAM…"))
            d["ram"] = ram = rendimiento.memoria()
            avisar(("log", f"{'Memoria RAM':<42} {ram.porcentaje}% en uso ({tam(ram.en_uso)} de {tam(ram.total)})"))
            avisar(("hecho", "ram", f"{ram.porcentaje}%", tema.AMBAR if ram.porcentaje >= 70 else tema.VERDE))
            # --- arranque
            avisar(("paso", "inicio"))
            avisar(("ahora", "Leyendo lo que arranca con Windows…"))
            activos = 0
            for e in inicio.listar():         # incluye las tareas de otros programas al iniciar
                activos += bool(e.activo)
                tipo = "Tarea" if e.es_tarea else "Arranque"
                avisar(("log", f"{tipo}: {e.nombre:<32} {'arranca solo' if e.activo else 'desactivado'}",
                        "" if e.activo else tema.APAGADO))
            d["inicio"] = activos
            avisar(("hecho", "inicio", f"{activos} activos", tema.AMBAR if activos > 8 else tema.VERDE))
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
            avisar(("hecho", "restos", str(d["restos"]), tema.AMBAR if d["restos"] else tema.VERDE))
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
            except Exception:     # noqa: BLE001
                d["drivers"] = 0
            avisar(("hecho", "drivers", f"{d['drivers']} con problema", tema.ROJO if d["drivers"] else tema.VERDE))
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
            self.bitacora.recibir(m)
            if isinstance(m, tuple) and m[0] == "paso":
                fichas[m[1]].revisando()
                self.boton.poner("ANALIZANDO", dict(PASOS)[m[1]].lower())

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
        color = tema.VERDE if puntos >= 85 else tema.AMBAR if puntos >= 60 else tema.ROJO
        self.medidor.poner(puntos, str(puntos), "salud")
        self.boton.poner("ANALIZAR", "otra vez", trabajando=False)

        self.f_basura.poner(sistema.tamano_legible(basura),
                            f"{sum(a.elementos for a in self.analisis.values()):,} archivos que se pueden "
                            "borrar sin problema".replace(",", " "),
                            tema.AMBAR if basura > 500 * 1024 ** 2 else tema.VERDE, basura > 0)
        self.f_ram.poner(f"{ram.porcentaje}%", f"{sistema.tamano_legible(ram.en_uso)} de "
                         f"{sistema.tamano_legible(ram.total)} en uso",
                         tema.ROJO if ram.porcentaje >= 85 else tema.AMBAR if ram.porcentaje >= 70
                         else tema.VERDE)
        self.f_inicio.poner(str(d["inicio"]), "programas y tareas arrancan con Windows",
                            tema.AMBAR if d["inicio"] > 8 else tema.VERDE)
        self.f_restos.poner(str(d["restos"]), "restos seguros de programas ya borrados",
                            tema.AMBAR if d["restos"] else tema.VERDE)
        self.f_drivers.poner(str(d["drivers"]), "dispositivos con problemas de driver",
                             tema.ROJO if d["drivers"] else tema.VERDE)
        if puntos >= 90:
            self.titulo.setText("Tu PC está en muy buen estado")
        elif puntos >= 70:
            self.titulo.setText("Tu PC está bien, pero se puede mejorar")
        else:
            self.titulo.setText("Tu PC necesita una limpieza")
        self.sub.setText("«Arreglar todo» borra los archivos basura que tienes marcados en Limpieza "
                         "(nunca la papelera) y libera la RAM. Lo demás se revisa en su sección, "
                         "porque ahí conviene que elijas tú.")
        self._estilo_titulo(color)
        esp = d.get("espacio")
        if esp and poco_espacio(esp[1], esp[2]):
            letra, libre, total = esp
            self.aviso_espacio.setText(f"Queda poco espacio en {letra}: {sistema.tamano_legible(libre)} "
                                       f"libres de {sistema.tamano_legible(total)}.")
            self.fila_espacio.show()
        else:
            self.fila_espacio.hide()
        self.b_arreglar.setEnabled(basura > 0 or ram.porcentaje >= 50)
        self.b_arreglar.setToolTip("" if self.b_arreglar.isEnabled() else "No hay nada que arreglar aquí.")
        self.estado.setText(getattr(self, "mensaje", ""))
        self.mensaje = ""

    def _fallo(self, texto):
        self._analizando = False
        self._arreglando = False
        self.boton.poner("ANALIZAR", "toca para empezar", trabajando=False)
        # si fallo el analisis, las fichas que se quedaron en «Revisando…» vuelven a su estado inicial
        for f in self.fichas:
            if f.valor.text() == "…":
                f.reiniciar()
        # y lo que ya tenia datos (o la limpieza que fallo) vuelve a poder usarse
        self._reactivar()
        self.bitacora.fallo()
        informar(self, "No se pudo", texto, error=True)

    # ------------------------------------------------------------ arreglar
    def _limpiar(self, avisar, cats: list, analisis: dict) -> int:
        """Corre en otro hilo: recibe copias y no toca `self` (el analisis se vacia en `_hecho`)."""
        total = 0
        antes = historial.libre()
        hechas = []
        for c in cats:
            a = analisis.get(c.clave)
            if a and (a.bytes or a.elementos):
                avisar(f"Limpiando: {c.nombre}…")
                total += c.limpiar(a).liberado
                hechas.append(c.nombre)
        if hechas:
            historial.registrar("Panel", total, antes, hechas)
        return total

    def _a_borrar(self) -> list[str]:
        """Nombres de lo que se va a limpiar, para decirlo antes de borrar."""
        return [c.nombre for c in self.cats
                if (a := self.analisis.get(c.clave)) and (a.bytes or a.elementos)]

    def _empezar(self, texto: str, subtexto: str = ""):
        self._arreglando = True
        self._apagar_botones()
        self.boton.poner(texto, subtexto, trabajando=True)

    def limpiar_basura(self):
        if self._ocupado() or not self.analisis:
            return
        nombres = "\n".join(f"• {n}" for n in self._a_borrar())
        if not nombres or not preguntar(
                self, "Limpiar", f"Se va a borrar:\n\n{nombres}\n\nLa papelera no se toca. ¿Continuar?",
                si="Limpiar"):
            return
        self._empezar("LIMPIANDO")
        cats, analisis = list(self.cats), dict(self.analisis)
        en_fondo(lambda avisar: self._limpiar(avisar, cats, analisis),
                 lambda t: self._hecho(f"Se liberaron {sistema.tamano_legible(t)} de disco."),
                 self._fallo, lambda t: self.boton.poner("LIMPIANDO", t))

    def liberar_ram(self):
        if self._ocupado():
            return
        self._empezar("LIBERANDO", "memoria RAM")
        en_fondo(lambda _: rendimiento.liberar_ram(),
                 lambda r: self._hecho(f"Se liberaron {sistema.tamano_legible(r[0])} de RAM."),
                 self._fallo)

    def arreglar(self):
        if self._ocupado():
            return
        nombres = "\n".join(f"• {n}" for n in self._a_borrar()) if self.analisis else ""
        texto = (f"Se va a borrar:\n\n{nombres}\n\nY se liberará la RAM. La papelera no se toca. ¿Continuar?"
                 if nombres else "Se liberará la RAM. ¿Continuar?")
        if not preguntar(self, "Arreglar todo", texto, si="Arreglar"):
            return
        self._empezar("ARREGLANDO")
        cats, analisis = list(self.cats), dict(self.analisis)

        def trabajo(avisar):
            disco = self._limpiar(avisar, cats, analisis) if analisis else 0
            avisar("Liberando RAM…")
            ram, _ = rendimiento.liberar_ram()
            return disco, ram

        en_fondo(trabajo, lambda r: self._hecho(
            f"Listo: {sistema.tamano_legible(r[0])} de disco y {sistema.tamano_legible(r[1])} de RAM "
            "liberados."), self._fallo, lambda t: self.boton.poner("ARREGLANDO", t))

    def _hecho(self, texto: str):
        self._arreglando = False
        self.analisis = {}            # ya se limpio: lo que habia se volvera a medir
        self.poner_resumen()
        self.boton.poner("ANALIZAR", "otra vez", trabajando=False)
        self.mensaje = texto
        self.analizar()
