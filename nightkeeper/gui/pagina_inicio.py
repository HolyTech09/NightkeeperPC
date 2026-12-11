"""Al iniciar Windows: lo que arranca solo con Windows, en el tema «Bento amable».

Arriba, la cifra protagonista (cuantos programas se abren solos) y la tarjeta para escalonar el
arranque; abajo, la tabla en una tarjeta blanca con sus acciones. Cada programa va con su nombre
amigable («Seguridad de Windows») y el de Windows en gris, la etiqueta «Recomendado dejar» en lo
que no conviene quitar y su impacto al arrancar. Al deshabilitar uno sale un aviso con «Deshacer»."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QInputDialog, QLabel, QSizePolicy,
                               QStyle, QStyledItemDelegate, QStyleOptionViewItem, QVBoxLayout, QWidget)

from ..core import inicio, sistema
from . import tema
from .comunes import (Cifra, EstadoVacio, MosaicoIcono, Pagina, Tarjeta, boton, celda, en_fondo,
                      informar, preguntar, sin_marco, tabla)


# rol con el nivel de impacto de la fila: «alto», «medio», «bajo» o «apagado». No puede ser
# Qt.UserRole + 1: ese es comunes.ORDEN, la clave con la que se ordena la columna.
TIPO_IMPACTO = Qt.UserRole + 3
# rol con la etiqueta de tipo que se pinta antes del origen («Tarea» o «Retrasado»)
TIPO_ORIGEN = Qt.UserRole + 2
# en la columna «Programa»: el nombre de Windows (en gris) y el motivo para dejarlo
TECNICO = Qt.UserRole + 4
DEJAR = Qt.UserRole + 5
# True si el impacto es aproximado (por el tipo de programa, sin medir): el punto va hueco
APROX = Qt.UserRole + 6

COLUMNAS = ["Programa", "Impacto al arrancar", "Origen"]
C_PROGRAMA, C_IMPACTO, C_ORIGEN = range(3)
RECOMENDADO = "Recomendado dejar"
NIVELES = {"alto": ("Alto", 0), "medio": ("Medio", 1), "bajo": ("Bajo", 2), "": ("—", 3)}
SEGUNDOS_DESHACER = 12
# icono del ejecutable junto al nombre (cabe en ALTO_FILA sin cambiar el alto de fila)
TAM_ICONO = 20

# alto del visor por debajo del cual la pagina se compacta (ventana minima: 560 px)
ALTO_COMPACTO = 700

# colores de la pildora de impacto: (fondo, punto, letra). Ambar = pesa mucho, acento = medio,
# verde = ligero y gris lo deshabilitado. Se leen al pintar: siguen el modo claro/oscuro.
def _pildora(tipo: str) -> tuple[str, str, str]:
    """(fondo, punto, letra) de la pildora, del modo claro/oscuro actual."""
    return {"alto": (tema.AVISO_TINTE, tema.AVISO, tema.AVISO_TEXTO),
            "medio": (tema.ACENTO_TINTE, tema.ACENTO, tema.ACENTO_HOVER),
            "bajo": (tema.OK_TINTE, tema.OK, tema.OK_TEXTO),
            }.get(tipo, (tema.HUNDIDO, tema.SECUNDARIO, tema.SECUNDARIO))


def _texto_retraso(e: inicio.Elemento) -> str:
    if e.retraso >= 60 and e.retraso % 60 == 0:
        return f"{e.retraso // 60} min"
    return f"{e.retraso} s"


def texto_impacto(e: inicio.Elemento, perfil: dict | None = None) -> tuple[str, str, object, str, bool]:
    """(texto, tipo de pildora, orden, tooltip, aproximado) de la columna «Impacto al arrancar».
    Se ordena de mas a menos pesado y lo deshabilitado al final."""
    nivel, fuente = inicio.impacto(e, perfil)
    if nivel == "ninguno":
        ayuda = ("Deshabilitado: la tarea no se ejecuta." if e.es_tarea else
                 "Deshabilitado: no se abre al iniciar Windows.")
        return "Deshabilitado", "apagado", (1, 0), ayuda, False
    texto, orden = NIVELES.get(nivel, NIVELES[""])
    if fuente == "medido":
        cpu, disco = sum(perfil.get("cpu") or []), sum(perfil.get("disco") or [])
        ayuda = (f"Medido en esta PC con «Calcular turnos»: {cpu:.0f} s de procesador y "
                 f"{disco:.0f} MB de disco al abrirse.")
    elif fuente == "aprox":
        ayuda = ("Aproximado según el tipo de programa. «Calcular turnos» lo mide en esta PC "
                 "(procesador y disco que usa al abrirse).")
    else:
        ayuda = "Sin medir. «Calcular turnos» lo mide en esta PC."
    if e.subclave == "Retrasado":
        ayuda += f"\nSe abre {_texto_retraso(e)} después de iniciar sesión, así estorba menos."
    return texto, (nivel or ""), (0, orden), ayuda, fuente == "aprox"


def _programas(n: int) -> str:
    return f"{n} programa" if n == 1 else f"{n} programas"


def _veredicto(activos: int, total: int) -> str:
    """Linea bajo la cifra: cuantos hay en total."""
    if total == 0:
        return "Ningún programa se abre solo"
    if activos == 0:
        return "Todos deshabilitados"
    return f"de {total} en la lista"


class _PildoraImpacto(QStyledItemDelegate):
    """Pinta el impacto como una pildora suave: ambar = alto, acento = medio, verde = bajo,
    gris = deshabilitado. El punto va hueco si el impacto es aproximado (sin medir)."""

    @staticmethod
    def _negrita(fuente):
        f = type(fuente)(fuente)
        f.setWeight(f.Weight.DemiBold)
        return f

    def sizeHint(self, opcion, indice):
        base = super().sizeHint(opcion, indice)
        if not indice.data(TIPO_IMPACTO):
            return base
        from PySide6.QtGui import QFontMetrics
        texto = str(indice.data(Qt.DisplayRole) or "")
        ancho = QFontMetrics(self._negrita(opcion.font)).horizontalAdvance(texto) + 32 + 8 + 16
        return QSize(max(base.width(), ancho), max(base.height(), 28))

    def paint(self, p: QPainter, opcion, indice):
        tipo = indice.data(TIPO_IMPACTO)
        if not tipo:
            return super().paint(p, opcion, indice)
        op = QStyleOptionViewItem(opcion)
        self.initStyleOption(op, indice)
        texto = op.text
        op.text = ""
        estilo = op.widget.style() if op.widget else QApplication.style()
        estilo.drawControl(QStyle.CE_ItemViewItem, op, p, op.widget)

        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        # que la pildora nunca se salga de su celda si la columna queda angosta
        p.setClipRect(op.rect)
        from PySide6.QtGui import QFontMetrics
        p.setFont(self._negrita(op.font))
        fm = QFontMetrics(p.font())
        alto = 24
        disponible = max(0, op.rect.width() - 12 - 32)
        texto = fm.elidedText(texto, Qt.ElideRight, disponible)
        ancho = fm.horizontalAdvance(texto) + 32
        r = QRectF(op.rect.left() + 8, op.rect.center().y() - alto / 2 + 0.5, ancho, alto)
        fondo, punto, tinta = _pildora(tipo)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(fondo))
        p.drawRoundedRect(r, alto / 2, alto / 2)
        # puntito: lleno si esta medido, con la mitad llena si es aproximado, aro si no arranca
        c = QRectF(r.left() + 10, r.center().y() - 3.5, 7, 7)
        if tipo == "apagado":
            p.setPen(QPen(QColor(punto), 1.4))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(c.adjusted(0.5, 0.5, -0.5, -0.5))
        elif indice.data(APROX):
            p.setPen(QPen(QColor(punto), 1.4))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(c.adjusted(0.5, 0.5, -0.5, -0.5))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(punto))
            p.drawPie(c.adjusted(0.5, 0.5, -0.5, -0.5), 90 * 16, -180 * 16)
        else:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(punto))
            p.drawEllipse(c)
        p.setPen(QColor(tinta))
        p.drawText(r.adjusted(23, 0, -8, 0), Qt.AlignVCenter | Qt.AlignLeft, texto)
        p.restore()


class _PildoraTipo(QStyledItemDelegate):
    """En «Origen», las tareas programadas llevan una etiqueta «Tarea» antes del texto y lo que
    NightkeeperPC retraso una «Retrasado» (en el acento), para distinguirlos de un vistazo de lo
    que arranca desde el registro o la carpeta."""

    def sizeHint(self, opcion, indice):
        base = super().sizeHint(opcion, indice)
        etiqueta = indice.data(TIPO_ORIGEN)
        if not etiqueta:
            return base
        return QSize(base.width() + opcion.fontMetrics.horizontalAdvance(etiqueta) + 26,
                     max(base.height(), 26))

    def paint(self, p: QPainter, opcion, indice):
        etiqueta = indice.data(TIPO_ORIGEN)
        if not etiqueta:
            return super().paint(p, opcion, indice)
        op = QStyleOptionViewItem(opcion)
        self.initStyleOption(op, indice)
        texto = op.text
        op.text = ""
        estilo = op.widget.style() if op.widget else QApplication.style()
        estilo.drawControl(QStyle.CE_ItemViewItem, op, p, op.widget)

        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.setClipRect(op.rect)
        fm = op.fontMetrics
        alto = 22
        ancho = fm.horizontalAdvance(etiqueta) + 16
        r = QRectF(op.rect.left() + 8, op.rect.center().y() - alto / 2 + 0.5, ancho, alto)
        fondo, tinta = ((tema.ACENTO_TINTE, tema.ACENTO_HOVER) if etiqueta == "Retrasado"
                        else (tema.HUNDIDO, tema.SUAVE))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(fondo))
        p.drawRoundedRect(r, tema.RADIO_CHICO, tema.RADIO_CHICO)
        p.setPen(QColor(tinta))
        p.drawText(r, Qt.AlignCenter, etiqueta)
        resto = op.rect.adjusted(int(r.width()) + 16, 0, -4, 0)
        color = op.palette.color(op.palette.ColorRole.Text)
        pincel = indice.data(Qt.ForegroundRole)
        if pincel is not None:
            color = pincel.color()
        p.setPen(color)
        p.drawText(resto, Qt.AlignVCenter | Qt.AlignLeft,
                   fm.elidedText(texto, Qt.ElideRight, max(0, resto.width())))
        p.restore()


class _CeldaPrograma(QStyledItemDelegate):
    """Casilla, nombre amigable, el nombre de Windows en gris y, a la derecha, la etiqueta
    «Recomendado dejar» en lo que no conviene deshabilitar (seguridad, audio, drivers)."""

    HUECO = 8

    def sizeHint(self, opcion, indice):
        base = super().sizeHint(opcion, indice)
        fm = opcion.fontMetrics
        extra = 0
        tecnico = indice.data(TECNICO)
        if tecnico:
            extra += fm.horizontalAdvance(tecnico) + self.HUECO
        if indice.data(DEJAR):
            extra += fm.horizontalAdvance(RECOMENDADO) + 16 + 12
        return QSize(base.width() + extra, max(base.height(), 26))

    def paint(self, p: QPainter, opcion, indice):
        tecnico, dejar = indice.data(TECNICO), indice.data(DEJAR)
        if not tecnico and not dejar:
            return super().paint(p, opcion, indice)
        op = QStyleOptionViewItem(opcion)
        self.initStyleOption(op, indice)
        texto = op.text
        estilo = op.widget.style() if op.widget else QApplication.style()
        zona = estilo.subElementRect(QStyle.SE_ItemViewItemText, op, op.widget)
        op.text = ""
        estilo.drawControl(QStyle.CE_ItemViewItem, op, p, op.widget)

        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.setClipRect(op.rect)
        p.setFont(op.font)
        fm = QFontMetrics(op.font)
        derecha = zona.right() - 4
        if dejar:
            ancho = fm.horizontalAdvance(RECOMENDADO) + 16
            # solo si cabe junto a un nombre legible; si no, queda en el tooltip
            if zona.width() >= ancho + 90:
                alto = 22
                r = QRectF(derecha - ancho, zona.center().y() - alto / 2 + 0.5, ancho, alto)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(tema.OK_TINTE))
                p.drawRoundedRect(r, tema.RADIO_CHICO, tema.RADIO_CHICO)
                p.setPen(QColor(tema.OK_TEXTO))
                p.drawText(r, Qt.AlignCenter, RECOMENDADO)
                derecha = int(r.left()) - 12
        resto = zona.adjusted(0, 0, derecha - zona.right(), 0)
        color = op.palette.color(op.palette.ColorRole.Text)
        pincel = indice.data(Qt.ForegroundRole)
        if pincel is not None:
            color = pincel.color()
        nombre = fm.elidedText(texto, Qt.ElideRight, max(0, resto.width()))
        p.setPen(color)
        p.drawText(resto, Qt.AlignVCenter | Qt.AlignLeft, nombre)
        if tecnico and nombre == texto:
            x = resto.left() + fm.horizontalAdvance(texto) + self.HUECO
            gris = resto.adjusted(x - resto.left(), 0, 0, 0)
            if gris.width() > 24:
                chica = QFont(op.font)
                # un punto menos que el nombre amigable (T_CAPTION fijo salia mas grande que la tabla)
                if op.font.pixelSize() > 0:
                    chica.setPixelSize(max(9, op.font.pixelSize() - 1))
                else:
                    chica.setPointSizeF(max(7.0, op.font.pointSizeF() - 1))
                p.setFont(chica)
                p.setPen(QColor(tema.SUAVE))
                p.drawText(gris, Qt.AlignVCenter | Qt.AlignLeft,
                           QFontMetrics(chica).elidedText(tecnico, Qt.ElideRight, gris.width()))
        p.restore()


class _Deshacer(QFrame):
    """Aviso que sale al deshabilitar un programa: dice que paso y ofrece «Deshacer». Se esconde
    solo a los SEGUNDOS_DESHACER segundos o al volver a leer la lista."""

    def __init__(self, al_deshacer):
        super().__init__()
        self.setObjectName("banda")
        self.elemento: inicio.Elemento | None = None
        capa = QHBoxLayout(self)
        capa.setContentsMargins(16, 6, 8, 6)
        capa.setSpacing(8)
        self.texto = QLabel("")
        self.texto.setWordWrap(True)
        capa.addWidget(self.texto, 1)
        self.boton = boton("Deshacer", fantasma=True)
        self.boton.setToolTip("Lo vuelve a habilitar.")
        self.boton.clicked.connect(lambda: al_deshacer(self.elemento))
        capa.addWidget(self.boton, 0, Qt.AlignVCenter)
        self.reloj = QTimer(self)
        self.reloj.setSingleShot(True)
        self.reloj.timeout.connect(self.quitar)
        self.hide()

    def mostrar(self, texto: str, e: inicio.Elemento) -> None:
        self.elemento = e
        self.texto.setText(texto)
        self.show()
        self.reloj.start(SEGUNDOS_DESHACER * 1000)

    def quitar(self) -> None:
        self.reloj.stop()
        self.elemento = None
        self.hide()


class _Dato(QWidget):
    """Dato chico de la tarjeta protagonista: numero semibold de 22 px y su etiqueta debajo."""

    def __init__(self, etiqueta: str, tooltip: str = ""):
        super().__init__()
        c = QVBoxLayout(self)
        c.setContentsMargins(0, 0, 0, 0)
        c.setSpacing(0)
        self.valor = QLabel("–")
        self.valor.setFont(tema.fuente(tema.T_CIFRA_S, 600, -0.5))
        self.etiqueta = QLabel(etiqueta)
        self.etiqueta.setObjectName("caption")
        c.addWidget(self.valor)
        c.addWidget(self.etiqueta)
        self.setToolTip(tooltip)

    def poner(self, valor: str, tooltip: str | None = None) -> None:
        self.valor.setText(valor)
        if tooltip is not None:
            self.setToolTip(tooltip)


NOTA = ("Para cambiar lo de todos los usuarios y las tareas programadas hacen falta permisos de "
        "administrador: usa «Reabrir como administrador», arriba a la derecha. Los cambios se notan al "
        "reiniciar.")
NOTA_ADMIN = "Los cambios se notan al reiniciar."


def nota() -> str:
    """La nota del pie: como administrador ya no hay que pedir nada."""
    return NOTA_ADMIN if sistema.es_admin() else NOTA
RETRASAR = "Abre el programa seleccionado unos segundos después, para que la PC responda antes."


def leer() -> tuple[list[inicio.Elemento], dict]:
    """Lo que necesita la pagina, en otro hilo: la lista con nombres amigables y lo medido con
    «Calcular turnos» (para el impacto). Si no hay medidas, el impacto sale aproximado o «—»."""
    elementos = inicio.completar(inicio.listar(editores=True))
    try:
        from ..core import escalonado
        perfiles = escalonado.perfiles_guardados()
    except Exception:     # noqa: BLE001 - sin medidas la lista sirve igual
        perfiles = {}
    return elementos, perfiles


class PaginaInicio(Pagina):
    def __init__(self):
        super().__init__("Al iniciar Windows",
                         "Programas que se abren solos al iniciar Windows. Deshabilitar uno no lo desinstala.", seccion="inicio")
        self.elementos: list[inicio.Elemento] = []
        self.perfiles: dict = {}          # lo medido con «Calcular turnos», para el impacto
        self.cargado = False
        self._aviso = ""
        self._bajo: bool | None = None

        # ---- arriba: la cifra protagonista y la tarjeta para escalonar
        arriba = QHBoxLayout()
        arriba.setSpacing(0)          # las tarjetas ya dejan su margen de sombra (16 px visibles)
        self.capa.addLayout(arriba)

        self.heroe = Tarjeta(relleno=24)
        fila = QHBoxLayout()
        fila.setSpacing(28)
        self.heroe.capa.addLayout(fila)
        izq = QVBoxLayout()
        izq.setSpacing(4)
        self.antetitulo = QLabel("Se abren solos")
        self.antetitulo.setObjectName("rotulo")
        self.cifra = Cifra("–", "", tam=tema.T_CIFRA_XL)
        self.cifra.texto.setObjectName("subtitulo")
        izq.addWidget(self.antetitulo)
        izq.addWidget(self.cifra)
        fila.addLayout(izq, 1)

        self.raya = QFrame()
        self.raya.setObjectName("separadorDato")
        self.raya.setFixedWidth(1)
        self.raya.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        fila.addWidget(self.raya)
        datos = QVBoxLayout()
        datos.setSpacing(10)
        self.d_apagados = _Dato("deshabilitados", "No se inician con Windows. Siguen instalados.")
        self.d_retrasados = _Dato("retrasados", "Se abren unos segundos después de iniciar sesión, "
                                                "para que la PC responda antes.")
        self.d_tareas = _Dato("tareas programadas", "Tareas de otros programas, como actualizadores, "
                                                    "que Windows ejecuta al encender la PC o al "
                                                    "iniciar sesión.")
        self.datos = (self.d_apagados, self.d_retrasados, self.d_tareas)
        # en ventanas anchas van en columna junto a la cifra; en bajas, en fila (ver _acomodar)
        self.rejilla_datos = QHBoxLayout()
        self.rejilla_datos.setSpacing(28)
        for d in self.datos:
            self.rejilla_datos.addWidget(d)
        datos.addStretch(1)
        datos.addLayout(self.rejilla_datos)
        datos.addStretch(1)
        fila.addLayout(datos)
        # en ventanas bajas el boton de escalonar se muda aqui y la tarjeta de turnos se oculta
        self.sitio_boton = QVBoxLayout()
        self.sitio_boton.setContentsMargins(0, 0, 0, 0)
        fila.addLayout(self.sitio_boton)
        arriba.addWidget(self.heroe, 3)

        self.turnos = Tarjeta(relleno=22)
        self.turnos.setMinimumWidth(300)
        self.turnos.setMaximumWidth(380)
        cab = QHBoxLayout()
        cab.setSpacing(12)
        cab.addWidget(MosaicoIcono("reloj", "inicio", 40), 0, Qt.AlignVCenter)
        t_turnos = QLabel("Inicio por turnos")
        t_turnos.setObjectName("encabezado")
        cab.addWidget(t_turnos, 1)
        self.turnos.capa.addLayout(cab)
        self.turnos.capa.addSpacing(10)
        self.b_escalonar = boton("Calcular turnos", principal=True)
        self.b_escalonar.setToolTip("Abre y cierra cada programa de inicio para medir cuánto carga "
                                    "la PC y calcula cuántos segundos esperar para abrir cada uno, "
                                    "para que no arranquen todos a la vez (inicio escalonado).")
        self.sitio_turnos = QVBoxLayout()
        self.sitio_turnos.setContentsMargins(0, 0, 0, 0)
        self.sitio_turnos.addWidget(self.b_escalonar)
        self.turnos.capa.addLayout(self.sitio_turnos)
        arriba.addWidget(self.turnos, 2, Qt.AlignTop)     # a su alto: el boton va bajo el titulo, sin hueco

        # ---- abajo: la lista en una tarjeta blanca
        self.lista = Tarjeta(relleno=0)
        self.lista.capa.setSpacing(0)
        barra = QHBoxLayout()
        barra.setContentsMargins(20, 14, 14, 10)
        barra.setSpacing(8)
        self.t_lista = QLabel("Programas de inicio")
        self.t_lista.setObjectName("encabezado")
        barra.addWidget(self.t_lista, 1, Qt.AlignVCenter)
        self.b_retrasar = boton("Retrasar…", icono="reloj")
        self.b_retrasar.setToolTip(RETRASAR)
        self.b_normal = boton("Quitar retraso")
        self.b_normal.setToolTip("Vuelve a abrirlo al iniciar sesión, sin esperar.")
        self.b_abrir = boton("Abrir ubicación", icono="carpeta")
        self.b_abrir.setToolTip("Abre la carpeta del programa en el Explorador.")
        self.b_actualizar = boton("Volver a leer", fantasma=True, icono="recargar")
        self.b_actualizar.setToolTip("Vuelve a leer de Windows la lista de programas de inicio.")
        for b in (self.b_retrasar, self.b_normal, self.b_abrir, self.b_actualizar):
            barra.addWidget(b, 0, Qt.AlignVCenter)
        self.lista.capa.addLayout(barra)

        self.t = tabla(COLUMNAS, estirar=C_PROGRAMA)
        self.t.horizontalHeaderItem(C_PROGRAMA).setToolTip(
            "Marcado: se abre al iniciar Windows. Pasa el ratón sobre un programa para ver su ruta.")
        self.t.horizontalHeaderItem(C_IMPACTO).setToolTip(
            "Cuánto frena el arranque: procesador y disco que usa al abrirse.")
        self.t.horizontalHeaderItem(C_ORIGEN).setToolTip(
            "Desde dónde se abre: el registro de Windows, la carpeta Inicio o una tarea programada.")
        # la tarjeta ya es el contenedor blanco: la tabla va sin filo propio (solo el aro de foco)
        self.t.setObjectName("tablaInicio")
        sin_marco(self.t)
        self.t.setSortingEnabled(True)
        self.t.setIconSize(QSize(TAM_ICONO, TAM_ICONO))
        self.t.setItemDelegateForColumn(C_PROGRAMA, _CeldaPrograma(self.t))
        self.t.setItemDelegateForColumn(C_IMPACTO, _PildoraImpacto(self.t))
        self.t.setItemDelegateForColumn(C_ORIGEN, _PildoraTipo(self.t))
        self.t.itemChanged.connect(self._cambio)
        self.t.itemSelectionChanged.connect(self._seleccion)
        self.t.setMinimumHeight(140)
        cuerpo = QVBoxLayout()
        cuerpo.setContentsMargins(10, 0, 10, 0)
        cuerpo.addWidget(self.t, 1)

        # cargando, lista vacia o error al leer: en lugar de la tabla, con el buho
        self.vacio = EstadoVacio("Leyendo programas de inicio…", mascota=80)
        self.vacio.accion.connect(self.cargar)
        self.vacio.setMinimumHeight(140)
        self.vacio.hide()
        cuerpo.addWidget(self.vacio, 1)
        self.lista.capa.addLayout(cuerpo, 1)

        # aviso con «Deshacer» al deshabilitar un programa
        self.deshacer = _Deshacer(self._deshacer)
        sitio = QVBoxLayout()
        sitio.setContentsMargins(14, 8, 14, 0)
        sitio.addWidget(self.deshacer)
        self.lista.capa.addLayout(sitio)

        self.nota = QLabel(nota())
        self.nota.setObjectName("caption")
        self.nota.setWordWrap(True)
        self.nota.setContentsMargins(20, 8, 20, 14)
        self.lista.capa.addWidget(self.nota)
        self.capa.addWidget(self.lista, 1)
        self.terminar_capa()

        self.b_actualizar.clicked.connect(self.cargar)
        self.b_abrir.clicked.connect(self._abrir)
        self.b_retrasar.clicked.connect(self._retrasar)
        self.b_normal.clicked.connect(self._quitar_retraso)
        self.b_escalonar.clicked.connect(self._escalonar)
        self._seleccion()
        self._acomodar()
        tema.al_cambiar(self._repintar)

    def _repintar(self):
        """Al cambiar de modo claro/oscuro: los colores de letra de las filas se guardaron ya
        hechos, se vuelven a poner con los del modo nuevo."""
        for fila in range(self.t.rowCount()):
            it = self.t.item(fila, C_PROGRAMA)
            e = it.data(Qt.UserRole) if it is not None else None
            if e is not None:
                self._atenuar(fila, e.activo)

    # ------------------------------------------------------------ ventanas bajas
    def eventFilter(self, obj, e):
        if obj is self.parentWidget() and e.type() == QEvent.Resize:
            self._acomodar()
        return super().eventFilter(obj, e)

    def _acomodar(self):
        """En ventanas bajas todo se compacta para que la tabla conserve varias filas. Se mira el
        alto del visor (la pagina vive en un Desplazable), no el de la pagina."""
        padre = self.parentWidget()
        if padre is not None and not getattr(self, "_mirando_padre", False):
            self._mirando_padre = True
            padre.installEventFilter(self)
        bajo = (padre.height() if padre is not None else self.height()) < ALTO_COMPACTO
        if bajo == self._bajo:
            return
        self._bajo = bajo
        self.layout().setContentsMargins(24, 2 if bajo else 6, 24, 6 if bajo else 16)
        self.layout().setSpacing(6 if bajo else 12)
        self.heroe.relleno(14 if bajo else 24)
        self.turnos.relleno(14 if bajo else 22)
        self.cifra.valor.setFont(tema.fuente(tema.T_CIFRA_L if bajo else tema.T_CIFRA_XL, 600, -1.5))
        self.antetitulo.setVisible(not bajo)
        self.cifra.texto.setVisible(not bajo and bool(self.cifra.texto.text()))
        self.cifra.valor.setToolTip(self.cifra.texto.text() if bajo else "")
        # el boton de escalonar se muda a la tarjeta protagonista y la nota pasa a tooltip, para
        # dejarle alto a la tabla
        (self.sitio_boton if bajo else self.sitio_turnos).addWidget(self.b_escalonar, 0, Qt.AlignVCenter)
        self.turnos.setVisible(not bajo)
        from . import efectos
        self.vacio.poner_mascota(52 if bajo else 80)
        self.vacio.layout().setContentsMargins(16, 6 if bajo else 24, 16, 6 if bajo else 24)
        self.nota.setVisible(not bajo)
        self.t_lista.setToolTip(self.nota.text() if bajo else "")

    # ------------------------------------------------------------ escalonado automatico
    def _escalonar(self):
        from ..core import escalonado
        # leer la lista y ver qué está abierto tarda: en otro hilo, para no congelar la ventana
        self.b_escalonar.setEnabled(False)
        self.ocupado("Revisando programas de inicio…")
        ya_leidos = list(self.elementos) if self.cargado and self.elementos else None

        def revisar(_):
            cands = escalonado.candidatos(ya_leidos)
            guardados = escalonado.perfiles_guardados()
            return (cands, [e.visible for e in cands if escalonado.abierto(e)],
                    [e for e in cands if e.nombre not in guardados])

        en_fondo(revisar, lambda r: self._escalonar_con(*r),
                 lambda t: (self.b_escalonar.setEnabled(True), self.mostrar_fallo(t)))

    def _escalonar_con(self, cands, abiertos, faltan):
        self.b_escalonar.setEnabled(True)
        self.libre("")
        if not cands:
            informar(self, "Inicio por turnos", "Ningún programa de inicio se puede retrasar.")
            return
        texto = ("Se abrirá y cerrará cada programa de inicio para medir cuánto carga la PC: "
                 f"{len(faltan)} por medir, unos 40 segundos cada uno. No uses la PC mientras tanto.")
        if abiertos:
            texto += ("\n\nYa están abiertos y no se medirán (ciérralos para incluirlos): "
                      + ", ".join(abiertos))
        if faltan and not preguntar(self, "Inicio por turnos", texto, si="Medir"):
            return
        from ..core import escalonado
        self.b_escalonar.setEnabled(False)
        self.ocupado("Midiendo programas de inicio…")

        def trabajo(avisar):
            perfiles = escalonado.medir_todos(cands, avisar)
            cap = escalonado.capacidad()
            return escalonado.planear(cands, perfiles, cap), cap

        en_fondo(trabajo, self._plan, lambda t: (self.b_escalonar.setEnabled(True), self.mostrar_fallo(t)),
                 lambda t: self.estado.setText(t))

    def _plan(self, r):
        from ..core import escalonado
        planes, cap = r
        self.b_escalonar.setEnabled(True)
        self.libre("")
        lineas = []
        for p in sorted(planes, key=lambda p: (-p.retraso, p.elemento.visible.lower())):
            if not p.medido:
                lineas.append(f"• {p.elemento.visible}: sin medir, sin cambios")
                continue
            cuando = "al iniciar sesión" if p.retraso == 0 else f"{p.retraso} s después"
            lineas.append(f"• {p.elemento.visible}: {cuando}  (procesador {p.cpu_s:.0f} s, disco "
                          f"{p.disco_mb:.0f} MB)")
        cambios = [p for p in planes if p.medido and p.retraso != p.elemento.retraso]
        resumen = (f"Esta PC: {int(cap['cpu'])} núcleos, disco {cap['tipo_disco']}.\n\n" + "\n".join(lineas))
        if not cambios:
            informar(self, "Inicio por turnos", resumen + "\n\nNo hay cambios que hacer.")
            return
        if all(p.retraso == 0 for p in planes if p.medido):
            resumen += "\n\nEsta PC puede abrir todo a la vez; no hace falta retrasar nada."
        if not preguntar(self, "Inicio por turnos", resumen + "\n\n¿Aplicar?", si="Aplicar"):
            return
        self.ocupado("Aplicando…")
        en_fondo(lambda avisar: escalonado.aplicar(planes, avisar),
                 lambda hechos: self._recargar("Turnos aplicados: " + "; ".join(hechos)), self.mostrar_fallo)

    # ------------------------------------------------------------ lista
    def showEvent(self, e):
        super().showEvent(e)
        self._acomodar()
        if not self.cargado:
            self.cargado = True
            self.cargar()

    def _mostrar_vacio(self, titulo: str, texto: str = "", accion: str = ""):
        self.vacio.poner(titulo, texto, accion)
        self.t.hide()
        self.vacio.show()

    def _mostrar_tabla(self):
        self.vacio.hide()
        self.t.show()

    def cargar(self):
        self.b_actualizar.setEnabled(False)
        self.ocupado("Leyendo programas y tareas de inicio…")
        if not self.elementos:
            self._mostrar_vacio("Leyendo programas de inicio…")
        en_fondo(lambda _: leer(), lambda r: self._llenar(*r), self._fallo_carga)

    def _fallo_carga(self, texto: str):
        self.b_actualizar.setEnabled(True)
        self.libre("No se pudo leer la lista.")
        if not self.elementos:
            self._mostrar_vacio("No se pudo leer la lista de inicio",
                                "Puede faltar un permiso o Windows estaba ocupado.",
                                accion="Reintentar")
            self.cifra.poner("–", "")
            self.cifra.texto.setVisible(False)
            for d in self.datos:
                d.poner("–")
        informar(self, "No se pudo", texto, error=True)

    def _llenar(self, elementos, perfiles: dict | None = None):
        self.elementos = elementos
        self.perfiles = perfiles or {}
        self.deshacer.quitar()          # las filas se rehacen: el aviso ya no apunta a ninguna
        self.b_actualizar.setEnabled(True)
        self.libre(self._aviso)
        self._aviso = ""
        t = self.t
        t.blockSignals(True)
        t.setSortingEnabled(False)
        t.clearContents()
        t.setRowCount(len(elementos))
        for i, e in enumerate(elementos):
            t.setItem(i, C_PROGRAMA, self._celda_programa(e))
            t.setItem(i, C_IMPACTO, self._celda_impacto(e))
            t.setItem(i, C_ORIGEN, self._celda_origen(e))
            self._atenuar(i, e.activo)
        t.setSortingEnabled(True)
        # los iconos llegan despues: la lista ya se ve con el mosaico de la inicial
        for i in range(t.rowCount()):
            self._pedir_icono(t.item(i, C_PROGRAMA))
        if not 0 <= t.horizontalHeader().sortIndicatorSection() < t.columnCount():
            # la primera vez: lo que mas pesa arriba y al final lo deshabilitado
            t.sortItems(C_IMPACTO, Qt.AscendingOrder)
        t.blockSignals(False)
        if elementos:
            self._mostrar_tabla()
        else:
            self._mostrar_vacio("Ningún programa se abre solo")
        self._resumir()
        self._seleccion()

    def _celda_programa(self, e: inicio.Elemento):
        """Nombre amigable con el de Windows en gris; la ruta y el motivo para dejarlo, al tooltip."""
        lineas = []
        if e.amigable:
            lineas.append(f"Nombre en Windows: {e.nombre}")
        lineas.append(f"Ruta: {e.comando}")
        if e.dejar:
            lineas.append(f"{RECOMENDADO}: {e.dejar}")
        lineas.append("Marcado: tarea habilitada" if e.es_tarea else
                      "Marcado: se abre al iniciar Windows")
        it = celda(e.visible, check=e.activo, tooltip="\n".join(lineas))
        it.setData(Qt.UserRole, e)
        if e.amigable:
            it.setData(TECNICO, e.nombre)
        if e.dejar:
            it.setData(DEJAR, e.dejar)
        return it

    def _pedir_icono(self, it) -> None:
        """Icono del ejecutable en la celda «Programa», sin bloquear. Se pone con las señales de la
        tabla quietas: un cambio de icono no es un cambio de casilla."""
        e = it.data(Qt.UserRole) if it is not None else None
        if e is None:
            return
        from . import iconos_app
        t = self.t

        def poner(ico, it=it):
            antes = t.signalsBlocked()
            t.blockSignals(True)
            try:
                it.setIcon(ico)
            finally:
                t.blockSignals(antes)
        iconos_app.pedir(poner, e.fuente_icono, e.visible, TAM_ICONO)

    def _celda_impacto(self, e: inicio.Elemento):
        texto, tipo, orden, ayuda, aprox = texto_impacto(e, self.perfiles.get(e.nombre))
        it = celda(texto, orden=orden, tooltip=ayuda)
        if tipo:
            it.setData(TIPO_IMPACTO, tipo)
        if aprox:
            it.setData(APROX, True)
        return it

    def _celda_origen(self, e: inicio.Elemento):
        if e.subclave == "Retrasado":
            texto = f"{inicio.texto_retraso(e.retraso).capitalize()} después"
            it = celda(texto, orden=f"retrasado {e.retraso:06d}",
                       tooltip=f"NightkeeperPC lo abre {inicio.texto_retraso(e.retraso)} después de "
                               "iniciar sesión, para que la PC responda antes.")
            it.setData(TIPO_ORIGEN, "Retrasado")
            return it
        if not e.es_tarea:
            return celda(e.origen)
        texto = e.origen.removeprefix("Tarea ")
        texto = texto[:1].upper() + texto[1:]
        ayuda = (f"Tarea programada que se ejecuta {inicio.TEXTO_DISPARO.get(e.disparo, '')}.\n"
                 f"Publicado por: {e.editor or 'desconocido'}\nRuta en el Programador de tareas: {e.tarea}")
        it = celda(texto, orden=f"tarea {texto.lower()}", tooltip=ayuda)
        it.setData(TIPO_ORIGEN, "Tarea")
        return it

    def _atenuar(self, fila: int, activo: bool):
        """Las filas que no arrancan se ven mas apagadas, para distinguirlas de un vistazo."""
        from PySide6.QtGui import QColor
        color = QColor(tema.TEXTO if activo else tema.TENUE)
        for col in (C_PROGRAMA, C_ORIGEN):
            it = self.t.item(fila, col)
            if it is not None:
                it.setForeground(color)

    def _resumir(self):
        activos = sum(1 for e in self.elementos if e.activo)
        apagados = len(self.elementos) - activos
        retrasados = sum(1 for e in self.elementos if e.activo and e.subclave == "Retrasado")
        tareas = [e for e in self.elementos if e.es_tarea]
        tareas_activas = sum(1 for e in tareas if e.activo)
        total = len(self.elementos)
        self.cifra.poner(_programas(activos), _veredicto(activos, total))
        if self._bajo:
            self.cifra.texto.hide()
            self.cifra.valor.setToolTip(self.cifra.texto.text())
        self.d_apagados.poner(str(apagados))
        self.d_retrasados.poner(str(retrasados))
        self.d_tareas.poner(f"{tareas_activas} de {len(tareas)}" if tareas else "0",
                            f"{tareas_activas} de {len(tareas)} tareas de otros programas "
                            "habilitadas." if tareas else
                            "Ninguna tarea de otros programas se ejecuta al iniciar Windows.")

    # ------------------------------------------------------------ activar o desactivar
    def _quietos(self):
        return (self.t, self.b_actualizar, self.b_retrasar, self.b_normal, self.b_escalonar,
                self.deshacer.boton)

    def _cambio(self, item):
        if item.column() != C_PROGRAMA:
            return
        e: inicio.Elemento = item.data(Qt.UserRole)
        quiere = item.checkState() == Qt.Checked
        if e is None or quiere == e.activo:
            return
        if e.es_tarea and not quiere and e.disparo == "arranque":
            texto = (f"«{e.visible}» se ejecuta al encender la PC, antes de iniciar sesión. Suele "
                     "ser una parte que el programa necesita (por ejemplo, la conexión de una VPN "
                     "o el control de una impresora o un mouse).\n\nSi la deshabilitas, ese "
                     "programa puede dejar de funcionar bien. Puedes volver a habilitarla aquí.\n\n"
                     "¿Deshabilitar la tarea?")
            if not preguntar(self, "Deshabilitar tarea", texto, si="Deshabilitar", no="Cancelar"):
                self._regresar(item, e)
                return
        if e.subclave in ("Retrasado", "Tarea"):
            # es una tarea programada: PowerShell tarda, se hace en otro hilo con la tabla quieta
            quietos = self._quietos()
            antes = [w.isEnabled() for w in quietos]
            for w in quietos:
                w.setEnabled(False)
            self.ocupado(f"{'Habilitando' if quiere else 'Deshabilitando'} «{e.visible}»…")

            def soltar():
                for w, si in zip(quietos, antes):
                    w.setEnabled(si)

            def listo(_):
                soltar()
                self._cambiado(item, e)

            def mal(texto):
                soltar()
                self.libre("")
                if not sistema.es_admin():
                    texto += "\n\nPrueba abrir NightkeeperPC como administrador."
                self._no_cambio(item, e, texto)

            en_fondo(lambda _: inicio.cambiar(e, quiere), listo, mal)
            return
        try:
            inicio.cambiar(e, quiere)
        except OSError as err:
            self._no_cambio(item, e, "Abre NightkeeperPC como administrador para cambiarlo."
                            if not sistema.es_admin() else str(err))
            return
        self._cambiado(item, e)

    def _regresar(self, item, e: inicio.Elemento):
        self.t.blockSignals(True)
        item.setCheckState(Qt.Checked if e.activo else Qt.Unchecked)
        self.t.blockSignals(False)

    def _no_cambio(self, item, e: inicio.Elemento, detalle: str):
        """Regresa la casilla a como estaba y dice por qué."""
        self._regresar(item, e)
        informar(self, "No se pudo", f"No se pudo cambiar «{e.visible}». {detalle}", error=True)

    def _cambiado(self, item, e: inicio.Elemento):
        self.t.blockSignals(True)
        self.t.setItem(item.row(), C_IMPACTO, self._celda_impacto(e))
        self._atenuar(item.row(), e.activo)
        self.t.blockSignals(False)
        if e.es_tarea:
            texto = f"Tarea «{e.visible}» {'habilitada' if e.activo else 'deshabilitada'}."
        else:
            texto = f"«{e.visible}» {'se abrirá' if e.activo else 'ya no se abrirá'} al iniciar Windows."
        self.libre(texto)
        if e.activo:
            if self.deshacer.elemento is e:
                self.deshacer.quitar()
        else:
            if e.dejar:
                texto += " Se recomienda dejarlo habilitado."
            self.deshacer.mostrar(texto, e)
        self._resumir()

    def _deshacer(self, e: inicio.Elemento | None):
        """Vuelve a marcar la casilla del programa: _cambio lo habilita como si fuera a mano."""
        self.deshacer.quitar()
        fila = self._fila_de(e)
        if fila < 0:
            return
        self.t.item(fila, C_PROGRAMA).setCheckState(Qt.Checked)

    def _fila_de(self, e: inicio.Elemento | None) -> int:
        if e is None:
            return -1
        for fila in range(self.t.rowCount()):
            it = self.t.item(fila, C_PROGRAMA)
            if it is not None and it.data(Qt.UserRole) is e:
                return fila
        return -1

    # ------------------------------------------------------------ botones
    def _seleccionado(self):
        filas = self.t.selectionModel().selectedRows()
        return self.t.item(filas[0].row(), C_PROGRAMA).data(Qt.UserRole) if filas else None

    def _seleccion(self):
        """Retrasar no aplica a las tareas de otros programas; quitar retraso solo a las retrasadas."""
        e = self._seleccionado()
        self.b_abrir.setEnabled(e is not None)
        self.b_retrasar.setEnabled(e is None or not e.es_tarea)
        self.b_normal.setEnabled(e is None or e.subclave == "Retrasado")
        if e is not None and e.es_tarea:
            self.b_retrasar.setToolTip("Las tareas no se pueden retrasar, solo habilitar o "
                                       "deshabilitar.")
        else:
            self.b_retrasar.setToolTip(RETRASAR)

    def _abrir(self):
        e = self._seleccionado()
        if e is not None:
            sistema.abrir_en_explorador(e.ejecutable)

    def _retrasar(self):
        e = self._seleccionado()
        if e is None:
            informar(self, "Retrasar", "Selecciona un programa de la lista.")
            return
        if e.es_tarea:
            informar(self, "Retrasar", f"«{e.visible}» es una tarea programada: no se puede "
                                       "retrasar, solo habilitar o deshabilitar.")
            return
        textos = [t for _, t in inicio.RETRASOS]
        actual = next((i for i, (s, _) in enumerate(inicio.RETRASOS) if s == e.retraso), 1)
        texto, ok = QInputDialog.getItem(self, "Retrasar",
                                         f"Esperar antes de abrir «{e.visible}»:",
                                         textos, actual, False)
        if not ok:
            return
        segundos = dict((t, s) for s, t in inicio.RETRASOS)[texto]
        self.ocupado(f"Retrasando «{e.visible}»…")
        en_fondo(lambda _: inicio.retrasar(e, segundos),
                 lambda _: self._recargar(f"«{e.visible}» se abrirá {texto} después de iniciar sesión."),
                 self.mostrar_fallo)

    def _quitar_retraso(self):
        e = self._seleccionado()
        if e is None or e.subclave != "Retrasado":
            informar(self, "Quitar retraso", "Selecciona un programa con estado «Retrasado».")
            return
        self.ocupado(f"Quitando el retraso de «{e.visible}»…")
        en_fondo(lambda _: inicio.quitar_retraso(e),
                 lambda _: self._recargar(f"«{e.visible}» se abrirá al iniciar sesión, sin esperar."),
                 self.mostrar_fallo)

    def _recargar(self, aviso: str):
        self._aviso = aviso
        self.cargar()
