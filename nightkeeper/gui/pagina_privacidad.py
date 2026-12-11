"""Privacidad de Windows: interruptores que se pueden deshacer.

Aspecto «Bento amable»: una tarjeta protagonista con la cifra de ajustes bloqueados («2 de 10»),
una barrita por ajuste (verde bloqueado, gris permitido, gris claro lo que no se puede cambiar) y la
tabla de ajustes dentro de una tarjeta blanca. Si no hay ajustes o no se pudieron leer, sale el buho.

Una sola palabra en toda la seccion: la casilla dice «Bloquear» y el estado «Bloqueado» o
«Permitido». Permitido va en gris, no en ambar: dejar algo como viene de fabrica no es un error.
"""
from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QHeaderView, QLabel, QSizePolicy, QStackedWidget,
                               QVBoxLayout, QWidget)

from ..core import privacidad
from . import efectos, tema
from .comunes import Cifra, EstadoVacio, Pagina, Tarjeta, boton, celda, informar, sin_marco, tabla

SECCION = "privacidad"
VACIO = ("Sin ajustes disponibles", "Ninguno aplica a esta versión de Windows.")

# palabras de la seccion (una sola familia: Bloquear / Bloqueado / Permitido)
COLUMNA = "Bloquear"
BLOQUEADO = "Bloqueado"
PERMITIDO = "Permitido"
MARCAR = "Marcar lo recomendado"


# colores de estado (solo para estado): relleno de puntos y barritas, y su variante para letra
# (funciones: se leen al usarlos, los colores cambian con el modo claro/oscuro)
def _bloqueado() -> str:
    return tema.OK


def _bloqueado_texto() -> str:
    return tema.OK_TEXTO


def _permitido() -> str:
    return tema.BORDE_FUERTE


def _permitido_texto() -> str:
    return tema.SECUNDARIO


def _fijo() -> str:
    """Lo que no se puede cambiar desde aqui (organizacion o falta de permisos)."""
    return tema.HUNDIDO


def _punto(color: str, tam: int) -> QIcon:
    """Puntito de estado, del mismo tamano que el icono del escudo (sin halo ni brillo)."""
    px = QPixmap(tam, tam)
    px.fill(Qt.transparent)
    p = QPainter(px)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    r = tam * 0.26
    p.drawEllipse(QRectF(tam / 2 - r, tam / 2 - r, 2 * r, 2 * r))
    p.end()
    return efectos.recordar(QIcon(px), _punto, color, tam)


class _Barritas(QWidget):
    """Una pildora por ajuste: verde = bloqueado, gris = permitido, gris claro = no se puede cambiar.
    Se ve de un vistazo cuanto falta, sin anillos ni degradados."""

    def __init__(self, padre: QWidget | None = None):
        super().__init__(padre)
        self.colores: list[str] = []
        self.setFixedHeight(8)
        self.setMinimumWidth(120)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def poner(self, colores: list[str]) -> None:
        self.colores = colores
        self.update()

    def paintEvent(self, _):
        if not self.colores:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        n, hueco = len(self.colores), 4.0
        ancho = (self.width() - hueco * (n - 1)) / n
        for i, c in enumerate(self.colores):
            p.setBrush(QColor(c))
            p.drawRoundedRect(QRectF(i * (ancho + hueco), 0, ancho, self.height()), 4, 4)


class PaginaPrivacidad(Pagina):
    def __init__(self):
        super().__init__("Privacidad",
                         "Anuncios, sugerencias y envío de datos de Windows. Cada cambio se puede "
                         "deshacer.", seccion=SECCION)
        self.estados: list = []
        self._bajo = None
        self._color = ""

        # ---- tarjeta protagonista: cuantos ajustes ya estan bloqueados
        self.heroe = Tarjeta(relleno=22)
        fila = QHBoxLayout()
        fila.setSpacing(28)
        textos = QVBoxLayout()
        textos.setSpacing(2)
        self.res_titulo = QLabel("Ajustes bloqueados")
        self.res_titulo.setObjectName("rotulo")
        self.cifra = Cifra("", "", tema.T_CIFRA_XL)
        textos.addWidget(self.res_titulo)
        textos.addWidget(self.cifra)
        fila.addLayout(textos, 0)

        # al lado de la cifra: lo que falta y las barritas (una por ajuste)
        lado = QVBoxLayout()
        lado.setSpacing(10)
        lado.addStretch(1)
        self.res_texto = QLabel("")
        self.res_texto.setObjectName("fuerte")
        self.res_texto.setFont(tema.fuente(tema.T_GRANDE, 600))
        self.res_texto.setWordWrap(True)
        self.barritas = _Barritas()
        lado.addWidget(self.res_texto)
        lado.addWidget(self.barritas)
        lado.addStretch(1)
        fila.addLayout(lado, 1)

        acciones = QVBoxLayout()
        acciones.setSpacing(8)
        acciones.addStretch(1)
        botones = QHBoxLayout()
        botones.setSpacing(10)
        self.b_todo = boton(MARCAR)
        self.b_todo.setToolTip("Marca los ajustes que conviene bloquear. Copilot y Recall quedan "
                               "como están: márcalos a mano si no los usas.")
        self.b_aplicar = boton("Aplicar", principal=True, icono="escudo")
        self.b_aplicar.setIconSize(QSize(16, 16))
        self.b_aplicar.setToolTip("Bloquea lo marcado y deja como estaba lo desmarcado.")
        botones.addWidget(self.b_todo)
        botones.addWidget(self.b_aplicar)
        acciones.addLayout(botones)
        self.cuenta = QLabel("")
        self.cuenta.setObjectName("tenue")
        self.cuenta.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        acciones.addWidget(self.cuenta)
        acciones.addStretch(1)
        fila.addLayout(acciones, 0)
        self.heroe.capa.addLayout(fila)
        self.capa.addWidget(self.heroe)

        # ---- tarjeta con la tabla (o el buho si no hay nada que mostrar)
        self.caja = Tarjeta(relleno=4)
        self.caja.capa.setSpacing(0)
        self.pila = QStackedWidget()
        # la casilla dice como debe quedar: marcada = bloqueado en Windows
        self.t = tabla([COLUMNA, "Estado actual", "Qué hace"], estirar=2)
        sin_marco(self.t)
        self.t.setFrameShape(QFrame.NoFrame)
        self.t.horizontalHeaderItem(0).setToolTip(
            "Marcado: se bloquea en Windows. Desmarcado: queda permitido, como estaba antes "
            "(se restaura el valor anterior del registro). Nada cambia hasta pulsar «Aplicar».")
        self.t.setWordWrap(True)
        self.t.setIconSize(QSize(16, 16))
        # alto segun el texto (minimo 48) para que la descripcion no se corte en ventana chica
        self.t.verticalHeader().setMinimumSectionSize(48)
        self.t.verticalHeader().setDefaultSectionSize(48)
        self.t.verticalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.t.horizontalHeader().setSectionResizeMode(0, QHeaderView.Interactive)
        self.t.horizontalHeader().resizeSection(0, 300)
        self.t.horizontalHeader().setSectionResizeMode(1, QHeaderView.Interactive)
        self.t.horizontalHeader().resizeSection(1, 230)
        self.vacio = EstadoVacio(*VACIO, accion="Reintentar", mascota=88)
        self.vacio.accion.connect(self.cargar)
        # que el buho no fije el alto minimo de la pagina: en ventana chica se encoge con la tarjeta
        self.vacio.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Ignored)
        self.pila.addWidget(self.t)
        self.pila.addWidget(self.vacio)
        self.t.setMinimumHeight(150)
        self.caja.capa.addWidget(self.pila, 1)
        self.capa.addWidget(self.caja, 1)
        self.terminar_capa()

        self.b_aplicar.clicked.connect(self.aplicar)
        self.b_todo.clicked.connect(self.marcar_recomendado)
        self.t.itemChanged.connect(lambda *_: self._contar())
        self.cargar()
        self._acomodar_alto()

    # ------------------------------------------------------------ compacto en ventanas bajas
    def showEvent(self, e):
        super().showEvent(e)
        self._acomodar_alto()

    def eventFilter(self, obj, e):
        from PySide6.QtCore import QEvent
        if obj is self.parentWidget() and e.type() == QEvent.Resize:
            self._acomodar_alto()
        return super().eventFilter(obj, e)

    def _acomodar_alto(self):
        """En ventanas bajas la tarjeta protagonista se encoge para dejarle sitio a la tabla. Se mira
        el alto del visor (el padre), no el de la pagina, que crece hasta su minimo."""
        padre = self.parentWidget()
        if padre is not None and not getattr(self, "_mirando_padre", False):
            self._mirando_padre = True
            padre.installEventFilter(self)
        bajo = (padre.height() if padre is not None else self.height()) < 700
        if bajo == self._bajo:
            return
        self._bajo = bajo
        self.heroe.relleno(14 if bajo else 22)
        self._color_cifra(self._color)
        self.res_titulo.setVisible(not bajo)
        self.layout().setContentsMargins(24, 2 if bajo else 6, 24, 8 if bajo else 16)
        self.layout().setSpacing(6 if bajo else 12)

    def _color_cifra(self, color: str) -> None:
        """Tamano (64 px, o 40 en ventana baja) y color de la cifra en una sola hoja: si se usara
        setFont, el setStyleSheet del color lo pisaria al repulir el widget."""
        self._color = color
        px = tema.T_CIFRA_L if self._bajo else tema.T_CIFRA_XL
        self.cifra.valor.setStyleSheet(f"font-size: {px}px;" + (f" color: {color};" if color else ""))

    # ------------------------------------------------------------ datos
    def cargar(self):
        try:
            self.estados = privacidad.estados()
        except Exception as e:          # registro ilegible: el buho lo explica y deja reintentar
            self.estados = []
            self.t.setRowCount(0)
            self.vacio.poner("No se pudieron leer los ajustes", f"Windows no dejó leer la configuración ({e}).",
                             "Reintentar")
            self.pila.setCurrentWidget(self.vacio)
            self._resumen()
            self._contar()
            self.libre("No se pudieron leer los ajustes de privacidad.")   # el buho ya lo explica
            return
        self.t.blockSignals(True)
        self.t.setRowCount(len(self.estados))
        negrita = tema.fuente(tema.T_CUERPO, 600)
        for i, e in enumerate(self.estados):
            it = celda(e.ajuste.nombre, check=e.activo, tooltip=e.ajuste.descripcion)
            it.setFont(negrita)
            if e.empresa or not e.puede:
                it.setFlags(Qt.ItemIsEnabled)
            self.t.setItem(i, 0, it)
            if e.empresa:
                estado, color = "Lo administra tu organización", tema.SECUNDARIO
            elif not e.puede:
                estado, color = "Solo como administrador", tema.SECUNDARIO
            else:
                estado, color = ((BLOQUEADO, _bloqueado_texto()) if e.activo
                                 else (PERMITIDO, _permitido_texto()))
            ce = celda(estado, color=color)
            if e.empresa:
                ce.setToolTip("Lo fijó tu empresa o escuela (directiva de grupo). "
                              "NightkeeperPC no lo modifica.")
            elif e.activo:
                ce.setIcon(efectos.icono("escudo", _bloqueado_texto(), 16))
                ce.setToolTip("Bloqueado. Se permite de nuevo al desmarcarlo y aplicar.")
            elif e.puede:
                ce.setIcon(_punto(_permitido(), 16))
                ce.setToolTip("Permitido. Se bloquea al marcarlo y aplicar.")
            else:
                ce.setToolTip("Necesita permisos de administrador: usa «Reabrir como administrador», arriba a la derecha.")
            self.t.setItem(i, 1, ce)
            texto = e.ajuste.descripcion + (f"  {e.ajuste.nota}" if e.ajuste.nota else "")
            self.t.setItem(i, 2, celda(texto, tooltip=texto, color=tema.SUAVE))
        self.t.blockSignals(False)
        if self.estados:
            self.pila.setCurrentWidget(self.t)
        else:
            self.vacio.poner(*VACIO, "Reintentar")
            self.pila.setCurrentWidget(self.vacio)
        self._resumen()
        self._contar()

    def _resumen(self):
        """Cifra, frase y barritas con lo que ya esta bloqueado (sin leer nada nuevo)."""
        total = len(self.estados)
        hechos = sum(1 for e in self.estados if e.activo)
        faltan = sum(1 for e in self.estados if not e.activo and not e.empresa and e.puede)
        fijos = sum(1 for e in self.estados if not e.activo and (e.empresa or not e.puede))
        self.heroe.setVisible(bool(total))      # sin ajustes la tarjeta del buho lo dice todo
        if not total:
            self.cifra.poner("—", "")
            self._color_cifra("")
            self.res_texto.setText("")
        else:
            if hechos == total:
                frase = "Todo bloqueado."
            elif faltan:
                frase = "1 permitido" if faltan == 1 else f"{faltan} permitidos"
            else:
                frase = "El resto no se puede cambiar desde aquí."
            self.cifra.poner(f"{hechos} de {total}", "")
            self._color_cifra(_bloqueado_texto() if hechos == total else "")
            self.res_texto.setText(frase)
        self.barritas.poner([_bloqueado() if e.activo else _fijo() if (e.empresa or not e.puede)
                             else _permitido() for e in self.estados])
        # el desglose que antes iba en letra chica, ahora en el tooltip de las barritas
        partes = [f"Verde: {hechos} bloqueados", f"Gris: {faltan} permitidos"] if total else []
        if fijos:
            partes.append(f"Gris claro: {fijos} sin permiso para cambiar (organización o administrador)")
        self.barritas.setToolTip("\n".join(partes))

    def _cambios(self) -> dict[str, bool]:
        c = {}
        for i, e in enumerate(self.estados):
            if e.empresa or not e.puede:
                continue
            marcado = self.t.item(i, 0).checkState() == Qt.Checked
            if marcado != e.activo:
                c[e.ajuste.clave] = marcado
        return c

    def _contar(self):
        n = len(self._cambios())
        if n:
            self.cuenta.setText(f"{n} cambio sin aplicar" if n == 1 else f"{n} cambios sin aplicar")
            self.cuenta.setStyleSheet(f"color: {tema.ACENTO}; font-weight: 600;")
        else:
            self.cuenta.setStyleSheet("")
            self.cuenta.setText("")
        self.b_aplicar.setEnabled(bool(n))
        # «Marcar lo recomendado» solo si queda alguna casilla recomendada sin marcar
        self.b_todo.setEnabled(any(self._recomendable(e) and self.t.item(i, 0) is not None
                                   and self.t.item(i, 0).checkState() != Qt.Checked
                                   for i, e in enumerate(self.estados)))

    @staticmethod
    def _recomendable(e) -> bool:
        """Se puede cambiar y conviene bloquearlo (Copilot y Recall quedan fuera: hay quien los usa)."""
        return e.ajuste.recomendado and not e.empresa and e.puede

    def marcar_recomendado(self):
        """Marca lo recomendado. No desmarca nada: lo que el usuario marco a mano se respeta."""
        for i, e in enumerate(self.estados):
            if self._recomendable(e):
                self.t.item(i, 0).setCheckState(Qt.Checked)

    marcar_todo = marcar_recomendado      # nombre de antes

    def aplicar(self):
        errores = privacidad.aplicar(self._cambios())
        self.cargar()
        if errores:
            informar(self, "Privacidad", "No se pudo cambiar:\n\n" + "\n".join(errores), error=True)
        else:
            self.libre("Cambios aplicados. Algunos se notan hasta cerrar sesión y volver a entrar.")
