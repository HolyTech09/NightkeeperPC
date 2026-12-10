"""Programas de inicio: lo que arranca solo con Windows, en el tema «Bento amable».

Arriba, la cifra protagonista (cuantos programas se abren solos) y la tarjeta para escalonar el
arranque; abajo, la tabla en una tarjeta blanca con sus acciones."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QInputDialog, QLabel, QSizePolicy,
                               QStyle, QStyledItemDelegate, QStyleOptionViewItem, QVBoxLayout, QWidget)

from ..core import inicio, sistema
from . import tema
from .comunes import (Cifra, EstadoVacio, MosaicoIcono, Pagina, Tarjeta, boton, celda, en_fondo,
                      informar, preguntar, sin_marco, tabla)


# rol con el tipo de estado de la fila: «activo», «retrasado» o «apagado». No puede ser
# Qt.UserRole + 1: ese es comunes.ORDEN, la clave con la que se ordena la columna.
TIPO_ESTADO = Qt.UserRole + 3
# rol con la etiqueta de tipo que se pinta antes del origen («Tarea»)
TIPO_ORIGEN = Qt.UserRole + 2

# alto del visor por debajo del cual la pagina se compacta (ventana minima: 560 px)
ALTO_COMPACTO = 700

# colores de la pildora de estado: (fondo, punto, letra). El verde es de estado (arranca), el
# indigo marca lo que NightkeeperPC retraso y el gris lo apagado.
_PILDORA = {
    "activo": (tema.OK_TINTE, tema.OK, tema.OK_TEXTO),
    "retrasado": (tema.ACENTO_TINTE, tema.ACENTO, tema.ACENTO_HOVER),
    "apagado": (tema.HUNDIDO, tema.SECUNDARIO, tema.SECUNDARIO),
}


def _texto_retraso(e: inicio.Elemento) -> str:
    if e.retraso >= 60 and e.retraso % 60 == 0:
        return f"{e.retraso // 60} min"
    return f"{e.retraso} s"


def _programas(n: int) -> str:
    return f"{n} programa" if n == 1 else f"{n} programas"


def _veredicto(activos: int, total: int) -> str:
    """Una linea amable que dice que tan cargado esta el arranque."""
    if total == 0:
        return "Nada se abre solo al prender. Tu PC arranca lo más ligera posible."
    if activos == 0:
        return "Apagaste todo lo que se abría solo. Tu PC arranca ligera."
    if activos <= 4:
        return "Tu PC arranca ligera. Si algo de aquí no lo usas al prender, apágalo."
    if activos <= 8:
        return ("Tu PC está bien. Si apagas lo que no usas al prender, arrancará un poco más "
                "rápido.")
    return ("Son bastantes. Apaga lo que no necesites al prender o escalónalos para que tu PC no "
            "se trabe.")


class _PildoraEstado(QStyledItemDelegate):
    """Pinta el estado como una pildora suave: verde = arranca al entrar, indigo = arranca pero
    retrasado, gris = no arranca."""

    @staticmethod
    def _negrita(fuente):
        f = type(fuente)(fuente)
        f.setWeight(f.Weight.DemiBold)
        return f

    def sizeHint(self, opcion, indice):
        base = super().sizeHint(opcion, indice)
        if not indice.data(TIPO_ESTADO):
            return base
        from PySide6.QtGui import QFontMetrics
        texto = str(indice.data(Qt.DisplayRole) or "")
        ancho = QFontMetrics(self._negrita(opcion.font)).horizontalAdvance(texto) + 32 + 8 + 16
        return QSize(max(base.width(), ancho), max(base.height(), 28))

    def paint(self, p: QPainter, opcion, indice):
        tipo = indice.data(TIPO_ESTADO)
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
        fondo, punto, tinta = _PILDORA.get(tipo, _PILDORA["apagado"])
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(fondo))
        p.drawRoundedRect(r, alto / 2, alto / 2)
        # puntito: lleno si arranca, aro si no; el retrasado lleva un aro con su mitad llena
        c = QRectF(r.left() + 10, r.center().y() - 3.5, 7, 7)
        if tipo == "apagado":
            p.setPen(QPen(QColor(punto), 1.4))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(c.adjusted(0.5, 0.5, -0.5, -0.5))
        elif tipo == "retrasado":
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
    """En «Desde dónde arranca», las tareas programadas llevan una etiqueta «Tarea» antes del
    texto, para distinguirlas de un vistazo de lo que arranca desde el registro o la carpeta."""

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
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(tema.HUNDIDO))
        p.drawRoundedRect(r, tema.RADIO_CHICO, tema.RADIO_CHICO)
        p.setPen(QColor(tema.SUAVE))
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


NOTA = ("Lo de «todos los usuarios» y las tareas se cambian con NightkeeperPC abierto como "
        "administrador. Las tareas no se retrasan: solo se encienden o se apagan. Los cambios se "
        "notan al reiniciar.")


class PaginaInicio(Pagina):
    def __init__(self):
        super().__init__("Programas de inicio",
                         "Lo que se abre solo al prender tu PC. Apagar algo aquí no lo borra: lo "
                         "vuelves a encender cuando quieras.", seccion="inicio")
        self.elementos: list[inicio.Elemento] = []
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
        self.antetitulo = QLabel("Se abren solos al entrar a Windows")
        self.antetitulo.setObjectName("rotulo")
        self.cifra = Cifra("–", "Leyendo lo que arranca con tu PC…", tam=tema.T_CIFRA_XL)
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
        self.d_apagados = _Dato("apagados", "Lo que dejaste de abrir al prender. Sigue instalado.")
        self.d_retrasados = _Dato("con retraso", "Arrancan unos segundos después de entrar, para "
                                                 "que Windows responda antes.")
        self.d_tareas = _Dato("tareas activas", "Tareas programadas de otros programas "
                                                "(actualizadores, launchers) que corren al iniciar "
                                                "sesión o al arrancar.")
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
        t_turnos = QLabel("Arranque por turnos")
        t_turnos.setObjectName("encabezado")
        cab.addWidget(t_turnos, 1)
        self.turnos.capa.addLayout(cab)
        self.texto_turnos = QLabel("Mido cuánto pesa cada programa al abrir y los acomodo por "
                                   "turnos, para que tu PC no se trabe al prender.")
        self.texto_turnos.setObjectName("tenue")
        self.texto_turnos.setWordWrap(True)
        self.turnos.capa.addWidget(self.texto_turnos)
        self.turnos.capa.addStretch(1)
        self.b_escalonar = boton("Escalonar automáticamente", principal=True)
        self.b_escalonar.setToolTip("Mide cuánto pesa cada programa al abrir y calcula cuánto "
                                    "retrasar cada uno para que la PC no se trabe al prender.")
        self.sitio_turnos = QVBoxLayout()
        self.sitio_turnos.setContentsMargins(0, 0, 0, 0)
        self.sitio_turnos.addWidget(self.b_escalonar)
        self.turnos.capa.addLayout(self.sitio_turnos)
        arriba.addWidget(self.turnos, 2)

        # ---- abajo: la lista en una tarjeta blanca
        self.lista = Tarjeta(relleno=0)
        self.lista.capa.setSpacing(0)
        barra = QHBoxLayout()
        barra.setContentsMargins(20, 14, 14, 10)
        barra.setSpacing(8)
        titulos = QVBoxLayout()
        titulos.setSpacing(0)
        self.t_lista = QLabel("Lo que arranca con Windows")
        self.t_lista.setObjectName("encabezado")
        self.resumen = QLabel("")
        self.resumen.setObjectName("caption")
        titulos.addWidget(self.t_lista)
        titulos.addWidget(self.resumen)
        barra.addLayout(titulos, 1)
        self.b_retrasar = boton("Retrasar…", icono="reloj")
        self.b_retrasar.setToolTip("Lo abre unos segundos después de entrar, para que Windows "
                                   "responda antes.")
        self.b_normal = boton("Quitar retraso")
        self.b_normal.setToolTip("Vuelve a abrirlo en cuanto entras a Windows, sin esperar.")
        self.b_abrir = boton("Abrir ubicación", icono="carpeta")
        self.b_abrir.setToolTip("Abre en el Explorador la carpeta del programa seleccionado.")
        self.b_actualizar = boton("Actualizar", fantasma=True, icono="actualizar")
        self.b_actualizar.setToolTip("Vuelve a leer lo que arranca con Windows.")
        for b in (self.b_retrasar, self.b_normal, self.b_abrir, self.b_actualizar):
            barra.addWidget(b, 0, Qt.AlignVCenter)
        self.lista.capa.addLayout(barra)

        self.t = tabla(["Programa", "Estado", "Desde dónde arranca", "Comando"], estirar=3)
        # la tarjeta ya es el contenedor blanco: la tabla va sin filo propio (solo el aro de foco)
        self.t.setObjectName("tablaInicio")
        sin_marco(self.t)
        self.t.setSortingEnabled(True)
        self.t.setItemDelegateForColumn(1, _PildoraEstado(self.t))
        self.t.setItemDelegateForColumn(2, _PildoraTipo(self.t))
        self.t.itemChanged.connect(self._cambio)
        self.t.itemSelectionChanged.connect(self._seleccion)
        self.t.setMinimumHeight(140)
        cuerpo = QVBoxLayout()
        cuerpo.setContentsMargins(10, 0, 10, 0)
        cuerpo.addWidget(self.t, 1)

        # cargando, lista vacia o error al leer: en lugar de la tabla, con el buho
        self.vacio = EstadoVacio("Leyendo lo que arranca con Windows…", "Tardo unos segundos.",
                                 mascota=80)
        self.vacio.accion.connect(self.cargar)
        self.vacio.setMinimumHeight(140)
        self.vacio.hide()
        cuerpo.addWidget(self.vacio, 1)
        self.lista.capa.addLayout(cuerpo, 1)

        self.nota = QLabel(NOTA)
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
        self.t_lista.setToolTip(NOTA if bajo else "")
        self.resumen.setToolTip(NOTA if bajo else "")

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
            return (cands, [e.nombre for e in cands if escalonado.abierto(e)],
                    [e for e in cands if e.nombre not in guardados])

        en_fondo(revisar, lambda r: self._escalonar_con(*r),
                 lambda t: (self.b_escalonar.setEnabled(True), self.mostrar_fallo(t)))

    def _escalonar_con(self, cands, abiertos, faltan):
        self.b_escalonar.setEnabled(True)
        self.libre("")
        if not cands:
            informar(self, "Escalonar", "No hay programas de inicio que se puedan retrasar.")
            return
        texto = ("NightkeeperPC abrirá y cerrará uno por uno tus programas de inicio para medir cuánto "
                 f"pesan al arrancar (40 segundos cada uno, {len(faltan)} por medir). No toques la PC "
                 "mientras tanto para que la medición sea limpia.")
        if abiertos:
            texto += ("\n\nEstos ya están abiertos y no se medirán (ciérralos antes si quieres "
                      "incluirlos): " + ", ".join(abiertos))
        if faltan and not preguntar(self, "Escalonar automáticamente", texto, si="Medir"):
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
        for p in sorted(planes, key=lambda p: (-p.retraso, p.elemento.nombre.lower())):
            if not p.medido:
                lineas.append(f"• {p.elemento.nombre}: sin medir, se deja como está")
                continue
            cuando = "al entrar" if p.retraso == 0 else f"{p.retraso} s después"
            lineas.append(f"• {p.elemento.nombre}: {cuando}  (CPU {p.cpu_s:.0f} s, disco "
                          f"{p.disco_mb:.0f} MB)")
        cambios = [p for p in planes if p.medido and p.retraso != p.elemento.retraso]
        resumen = (f"Esta PC: {int(cap['cpu'])} núcleos, disco {cap['tipo_disco']}.\n\n" + "\n".join(lineas))
        if not cambios:
            informar(self, "Escalonar", resumen + "\n\nYa está como conviene: no hay nada que cambiar.")
            return
        if all(p.retraso == 0 for p in planes if p.medido):
            resumen += ("\n\nEsta PC aguanta abrir todo al mismo tiempo: retrasar solo te haría "
                        "esperar.")
        if not preguntar(self, "Escalonar", resumen + "\n\n¿Aplicar?", si="Aplicar"):
            return
        self.ocupado("Aplicando…")
        en_fondo(lambda avisar: escalonado.aplicar(planes, avisar),
                 lambda hechos: self._recargar("Escalonado: " + "; ".join(hechos)), self.mostrar_fallo)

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
            self._mostrar_vacio("Leyendo lo que arranca con Windows…", "Tardo unos segundos.")
        en_fondo(lambda _: inicio.listar(editores=True), self._llenar, self._fallo_carga)

    def _fallo_carga(self, texto: str):
        self.b_actualizar.setEnabled(True)
        self.libre("No pude leer la lista.")
        if not self.elementos:
            self._mostrar_vacio("No pude leer lo que arranca con Windows",
                                "A veces es un permiso o Windows estaba ocupado. Vuelve a "
                                "intentarlo en un momento.", accion="Intentar otra vez")
            self.cifra.poner("–", "No pude leer la lista.")
            self.cifra.texto.setVisible(not self._bajo)
            for d in self.datos:
                d.poner("–")
            self.resumen.setText("")
        informar(self, "No se pudo", texto, error=True)

    def _llenar(self, elementos):
        self.elementos = elementos
        self.b_actualizar.setEnabled(True)
        self.libre(self._aviso)
        self._aviso = ""
        t = self.t
        t.blockSignals(True)
        t.setSortingEnabled(False)
        t.clearContents()
        t.setRowCount(len(elementos))
        for i, e in enumerate(elementos):
            if e.es_tarea:
                ayuda = (f"Marcado = la tarea está activa\n{e.tarea}" if e.tarea else
                         "Marcado = la tarea está activa")
            else:
                ayuda = "Marcado = arranca con Windows"
            nombre = celda(e.nombre, check=e.activo, tooltip=ayuda)
            nombre.setData(Qt.UserRole, e)
            t.setItem(i, 0, nombre)
            t.setItem(i, 1, self._celda_estado(e))
            t.setItem(i, 2, self._celda_origen(e))
            t.setItem(i, 3, celda(e.comando, tooltip=e.comando))
            self._atenuar(i, e.activo)
        t.setSortingEnabled(True)
        if not 0 <= t.horizontalHeader().sortIndicatorSection() < t.columnCount():
            # la primera vez: lo que arranca arriba, luego lo retrasado y al final lo apagado
            t.sortItems(1, Qt.AscendingOrder)
        t.blockSignals(False)
        if elementos:
            self._mostrar_tabla()
        else:
            self._mostrar_vacio("Nada se abre solo al prender",
                                "Tu PC arranca limpia. Cuando instales algo que se abra solo, "
                                "aparecerá aquí.")
        self._resumir()
        self._seleccion()

    def _celda_origen(self, e: inicio.Elemento):
        if not e.es_tarea:
            return celda(e.origen)
        texto = e.origen.removeprefix("Tarea ")
        texto = texto[:1].upper() + texto[1:]
        ayuda = (f"Tarea programada que corre {inicio.TEXTO_DISPARO.get(e.disparo, '')}.\n"
                 f"Publica: {e.editor or 'no se sabe'}\nRuta en el Programador de tareas: {e.tarea}")
        it = celda(texto, orden=f"tarea {texto.lower()}", tooltip=ayuda)
        it.setData(TIPO_ORIGEN, "Tarea")
        return it

    def _celda_estado(self, e: inicio.Elemento):
        retrasado = e.activo and e.subclave == "Retrasado"
        if retrasado:
            texto, tipo, ayuda = (f"Arranca · a los {_texto_retraso(e)}", "retrasado",
                                  "Arranca con Windows, pero unos segundos después de entrar.")
        elif e.activo and e.es_tarea:
            texto, tipo = "Arranca", "activo"
            ayuda = f"La tarea corre {inicio.TEXTO_DISPARO.get(e.disparo, 'al entrar')}."
        elif e.activo:
            texto, tipo, ayuda = "Arranca", "activo", "Arranca en cuanto entras a Windows."
        elif e.es_tarea:
            texto, tipo, ayuda = "Apagado", "apagado", "La tarea está desactivada: no corre."
        else:
            texto, tipo, ayuda = "Apagado", "apagado", "No arranca con Windows."
        it = celda(texto, orden=(0, e.retraso) if e.activo else (1, 0), tooltip=ayuda)
        it.setData(TIPO_ESTADO, tipo)
        return it

    def _atenuar(self, fila: int, activo: bool):
        """Las filas que no arrancan se ven mas apagadas, para distinguirlas de un vistazo."""
        from PySide6.QtGui import QColor
        color = QColor(tema.TEXTO if activo else tema.TENUE)
        for col in (0, 2, 3):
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
        self.resumen.setText(f"{activos} de {total} se abren solos" if total else "")
        self.cifra.poner(_programas(activos), _veredicto(activos, total))
        if self._bajo:
            self.cifra.texto.hide()
            self.cifra.valor.setToolTip(self.cifra.texto.text())
        self.d_apagados.poner(str(apagados))
        self.d_retrasados.poner(str(retrasados))
        self.d_tareas.poner(f"{tareas_activas} de {len(tareas)}" if tareas else "0",
                            f"{tareas_activas} tareas de otros programas activas de {len(tareas)} "
                            "que corren al iniciar sesión o al arrancar." if tareas else
                            "No hay tareas programadas de otros programas que corran al iniciar.")

    # ------------------------------------------------------------ activar o desactivar
    def _quietos(self):
        return (self.t, self.b_actualizar, self.b_retrasar, self.b_normal, self.b_escalonar)

    def _cambio(self, item):
        if item.column() != 0:
            return
        e: inicio.Elemento = item.data(Qt.UserRole)
        quiere = item.checkState() == Qt.Checked
        if e is None or quiere == e.activo:
            return
        if e.es_tarea and not quiere and e.disparo == "arranque":
            texto = (f"«{e.nombre}» corre al arrancar Windows, antes de que entres. Suelen ser "
                     "piezas que el programa necesita para funcionar (por ejemplo, la protección de "
                     "una VPN o el control de un dispositivo).\n\nSi la desactivas, ese programa "
                     "puede dejar de funcionar bien. La puedes volver a activar desde aquí.\n\n"
                     "¿Desactivarla?")
            if not preguntar(self, "Desactivar tarea", texto, si="Desactivar", no="No"):
                self._regresar(item, e)
                return
        if e.subclave in ("Retrasado", "Tarea"):
            # es una tarea programada: PowerShell tarda, se hace en otro hilo con la tabla quieta
            quietos = self._quietos()
            antes = [w.isEnabled() for w in quietos]
            for w in quietos:
                w.setEnabled(False)
            self.ocupado(f"{'Activando' if quiere else 'Desactivando'} «{e.nombre}»…")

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
                    texto += ("\n\nSi es un permiso lo que falta, abre NightkeeperPC como "
                              "administrador y vuelve a intentarlo.")
                self._no_cambio(item, e, texto)

            en_fondo(lambda _: inicio.cambiar(e, quiere), listo, mal)
            return
        try:
            inicio.cambiar(e, quiere)
        except OSError as err:
            self._no_cambio(item, e, "Abre NightkeeperPC como administrador."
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
        informar(self, "No se pudo", f"No se pudo cambiar «{e.nombre}». {detalle}", error=True)

    def _cambiado(self, item, e: inicio.Elemento):
        self.t.blockSignals(True)
        self.t.setItem(item.row(), 1, self._celda_estado(e))
        self._atenuar(item.row(), e.activo)
        self.t.blockSignals(False)
        if e.es_tarea:
            self.libre(f"La tarea «{e.nombre}» quedó {'activada' if e.activo else 'desactivada'}.")
        else:
            self.libre(f"«{e.nombre}» {'arrancará' if e.activo else 'ya no arrancará'} con Windows.")
        self._resumir()

    # ------------------------------------------------------------ botones
    def _seleccionado(self):
        filas = self.t.selectionModel().selectedRows()
        return self.t.item(filas[0].row(), 0).data(Qt.UserRole) if filas else None

    def _seleccion(self):
        """Retrasar no aplica a las tareas de otros programas; quitar retraso solo a las retrasadas."""
        e = self._seleccionado()
        self.b_abrir.setEnabled(e is not None)
        self.b_retrasar.setEnabled(e is None or not e.es_tarea)
        self.b_normal.setEnabled(e is None or e.subclave == "Retrasado")
        if e is not None and e.es_tarea:
            self.b_retrasar.setToolTip("Las tareas de otros programas no se retrasan: solo se "
                                       "activan o desactivan con su casilla.")
        else:
            self.b_retrasar.setToolTip("Lo abre unos segundos después de entrar, para que Windows "
                                       "responda antes.")

    def _abrir(self):
        e = self._seleccionado()
        if e is not None:
            sistema.abrir_en_explorador(e.ejecutable)

    def _retrasar(self):
        e = self._seleccionado()
        if e is None:
            informar(self, "Retrasar", "Primero selecciona un programa de la lista.")
            return
        if e.es_tarea:
            informar(self, "Retrasar", f"«{e.nombre}» es una tarea programada de otro programa: "
                                       "no se puede retrasar, solo activar o desactivar con su casilla.")
            return
        textos = [t for _, t in inicio.RETRASOS]
        actual = next((i for i, (s, _) in enumerate(inicio.RETRASOS) if s == e.retraso), 1)
        texto, ok = QInputDialog.getItem(self, "Retrasar",
                                         f"¿Cuánto después de entrar a Windows se abre «{e.nombre}»?",
                                         textos, actual, False)
        if not ok:
            return
        segundos = dict((t, s) for s, t in inicio.RETRASOS)[texto]
        self.ocupado(f"Retrasando «{e.nombre}»…")
        en_fondo(lambda _: inicio.retrasar(e, segundos),
                 lambda _: self._recargar(f"«{e.nombre}» se abrirá {texto} después de entrar."),
                 self.mostrar_fallo)

    def _quitar_retraso(self):
        e = self._seleccionado()
        if e is None or e.subclave != "Retrasado":
            informar(self, "Quitar retraso", "Selecciona un programa con inicio retrasado "
                                                "(en Estado dice «Arranca · a los …»).")
            return
        self.ocupado(f"Devolviendo «{e.nombre}» al inicio normal…")
        en_fondo(lambda _: inicio.quitar_retraso(e),
                 lambda _: self._recargar(f"«{e.nombre}» vuelve a abrirse al entrar."),
                 self.mostrar_fallo)

    def _recargar(self, aviso: str):
        self._aviso = aviso
        self.cargar()
