"""Privacidad de Windows: interruptores que se pueden deshacer."""
from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QFrame, QHBoxLayout, QHeaderView, QLabel, QVBoxLayout

from ..core import privacidad
from . import efectos, tema
from .comunes import Pagina, boton, celda, informar, tabla

SECCION = "privacidad"


class _Escudo(efectos.Medidor):
    """Anillo de «cuanto esta protegido»: aqui lleno es bueno, asi que nunca se pone ambar ni rojo."""

    def color(self) -> str:
        return self.colores[0]


def _punto(color: str, tam: int) -> QIcon:
    """Puntito de color con halo suave, del mismo tamano que el icono del escudo."""
    px = QPixmap(tam, tam)
    px.fill(Qt.transparent)
    p = QPainter(px)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(tema.con_alfa(color, 0.25))
    p.drawEllipse(QRectF(1.5, 1.5, tam - 3, tam - 3))
    p.setBrush(tema.con_alfa(color, 1.0))
    r = tam * 0.22
    p.drawEllipse(QRectF(tam / 2 - r, tam / 2 - r, 2 * r, 2 * r))
    p.end()
    return QIcon(px)


class PaginaPrivacidad(Pagina):
    def __init__(self):
        super().__init__("Privacidad",
                         "Apaga anuncios, sugerencias y envío de datos de Windows. Casilla marcada = "
                         "protegido (apagado). Marca lo que quieras apagar y pulsa «Aplicar»; "
                         "desmarcarlo después lo deja como estaba.", seccion=SECCION)
        self.c1, self.c2, _ = tema.seccion(SECCION)

        # banda de resumen: anillo de proteccion, frase y botones
        banda = QFrame()
        banda.setObjectName("banda")
        fila = QHBoxLayout(banda)
        fila.setContentsMargins(16, 6, 18, 6)
        fila.setSpacing(16)
        self.escudo = _Escudo(88, 8, colores=(self.c1, self.c2))
        self.escudo.setToolTip("Cuántos ajustes de privacidad ya están apagados")
        fila.addWidget(self.escudo, 0, Qt.AlignVCenter)
        textos = QVBoxLayout()
        textos.setSpacing(4)
        self.res_titulo = QLabel("TU PRIVACIDAD")
        self.res_titulo.setObjectName("seccion")
        self.res_texto = QLabel("")
        self.res_texto.setWordWrap(True)
        self.res_texto.setStyleSheet("font-size: 14px; font-weight: 600;")
        self.cuenta = QLabel("")
        self.cuenta.setObjectName("tenue")
        textos.addStretch(1)
        textos.addWidget(self.res_titulo)
        textos.addWidget(self.res_texto)
        textos.addWidget(self.cuenta)
        textos.addStretch(1)
        fila.addLayout(textos, 1)
        self.b_todo = boton("Marcar todo")
        self.b_todo.setToolTip("Marca todos los ajustes que se pueden cambiar")
        self.b_aplicar = boton("Aplicar", principal=True)
        self.b_aplicar.setIcon(efectos.icono("escudo", tema.TEXTO, 16))
        self.b_aplicar.setIconSize(QSize(16, 16))
        fila.addWidget(self.b_todo, 0, Qt.AlignVCenter)
        fila.addWidget(self.b_aplicar, 0, Qt.AlignVCenter)
        self.capa.addWidget(banda)

        # la casilla dice como quieres que quede: marcada = protegido (eso queda apagado en Windows)
        self.t = tabla(["Protegido  (✓ = apagado en Windows)", "Ahora en Windows", "Qué hace"],
                       estirar=2)
        self.t.horizontalHeaderItem(0).setToolTip(
            "Marcado: NightkeeperPC lo apaga y tu privacidad queda protegida. Desmarcado: queda como "
            "estaba. No cambia nada hasta que pulses «Aplicar».")
        self.t.horizontalHeaderItem(1).setToolTip("Cómo está ahora mismo en Windows.")
        self.t.setWordWrap(True)
        self.t.setIconSize(QSize(15, 15))
        # alto segun el texto (minimo 46) para que la descripcion no se corte en ventana chica
        self.t.verticalHeader().setMinimumSectionSize(46)
        self.t.verticalHeader().setDefaultSectionSize(46)
        self.t.verticalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.t.horizontalHeader().setSectionResizeMode(0, QHeaderView.Interactive)
        self.t.horizontalHeader().resizeSection(0, 290)
        self.capa.addWidget(self.t, 1)
        nota = QLabel("Lo que dice «Lo controla tu organización» lo puso tu empresa o escuela y NightkeeperPC "
                      "no lo toca. Algunos cambios se notan al cerrar sesión y volver a entrar.")
        nota.setObjectName("tenue")
        nota.setWordWrap(True)
        self.capa.addWidget(nota)
        self.terminar_capa()
        self.i_protegido = efectos.icono("escudo", self.c1, 15)
        self.i_encendido = _punto(tema.AMBAR, 15)
        self.b_aplicar.clicked.connect(self.aplicar)
        self.b_todo.clicked.connect(self.marcar_todo)
        self.t.itemChanged.connect(lambda *_: self._contar())
        self.cargar()

    def cargar(self):
        self.estados = privacidad.estados()
        self.t.blockSignals(True)
        self.t.setRowCount(len(self.estados))
        for i, e in enumerate(self.estados):
            it = celda(e.ajuste.nombre, check=e.activo, tooltip=e.ajuste.descripcion)
            if e.empresa or not e.puede:
                it.setFlags(Qt.ItemIsEnabled)
            self.t.setItem(i, 0, it)
            if e.empresa:
                estado, color = "Lo controla tu organización", tema.TENUE
            elif not e.puede:
                estado, color = "Necesita administrador", tema.TENUE
            else:
                estado, color = ("Apagado", self.c1) if e.activo else ("Encendido", tema.AMBAR)
            ce = celda(estado, color=color)
            if e.activo and not e.empresa:
                ce.setIcon(self.i_protegido)
                ce.setToolTip("Ya está apagado: Windows no usa esto")
            elif not e.empresa and e.puede:
                ce.setIcon(self.i_encendido)
                ce.setToolTip("Sigue encendido: márcalo y pulsa «Aplicar» para apagarlo")
            self.t.setItem(i, 1, ce)
            texto = e.ajuste.descripcion + (f"  {e.ajuste.nota}" if e.ajuste.nota else "")
            self.t.setItem(i, 2, celda(texto, tooltip=texto))
        self.t.blockSignals(False)
        self._resumen()
        self._contar()

    def _resumen(self):
        """Anillo, frase y datos de la cabecera con lo que ya esta apagado (sin leer nada nuevo)."""
        total = len(self.estados)
        hechos = sum(1 for e in self.estados if e.activo)
        faltan = sum(1 for e in self.estados if not e.activo and not e.empresa and e.puede)
        bloqueados = sum(1 for e in self.estados if not e.activo and (e.empresa or not e.puede))
        pct = 100 * hechos / total if total else 0
        self.escudo.poner(pct, f"{pct:.0f}%", "protegido")
        if not total:
            frase = "No hay ajustes que revisar."
        elif hechos == total:
            frase = "Todo apagado. Windows no usa ninguno de estos datos."
        elif faltan:
            frase = (f"Tienes {hechos} de {total} ajustes apagados. "
                     f"{'Queda 1 encendido' if faltan == 1 else f'Quedan {faltan} encendidos'}.")
        else:
            frase = f"Tienes {hechos} de {total} ajustes apagados. Los demás no se pueden cambiar desde aquí."
        self.res_texto.setText(frase)
        self.cabecera.dato("hechos", f"{hechos}/{total}", "apagados",
                           tooltip="Ajustes de privacidad que ya están apagados")
        self.cabecera.dato("faltan", str(faltan), "siguen encendidos",
                           color=tema.AMBAR if faltan else tema.VERDE,
                           tooltip="Ajustes que todavía puedes apagar")
        if bloqueados:
            self.cabecera.dato("bloqueados", str(bloqueados), "no se pueden", color=tema.TENUE,
                               tooltip="Los controla tu organización o necesitan abrir como administrador")
        else:
            self.cabecera.quitar_dato("bloqueados")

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
            self.cuenta.setStyleSheet(f"color: {self.c1}; font-weight: 600;")
        else:
            self.cuenta.setStyleSheet("")
            self.cuenta.setText("Sin cambios pendientes.")
        self.b_aplicar.setEnabled(bool(n))

    def marcar_todo(self):
        for i, e in enumerate(self.estados):
            if not (e.empresa or not e.puede):
                self.t.item(i, 0).setCheckState(Qt.Checked)

    def aplicar(self):
        errores = privacidad.aplicar(self._cambios())
        self.cargar()
        if errores:
            informar(self, "Privacidad", "No se pudo cambiar:\n\n" + "\n".join(errores), error=True)
        else:
            self.libre("Cambios aplicados. Algunos se notan al cerrar sesión y volver a entrar.")
