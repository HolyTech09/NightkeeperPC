from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QPainter, QPen
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QInputDialog, QLabel, QStyle,
                               QStyledItemDelegate, QStyleOptionViewItem)

from ..core import inicio, sistema
from . import tema
from .comunes import Pagina, boton, celda, en_fondo, informar, tabla


# rol con el tipo de estado de la fila: «activo», «retrasado» o «apagado»
TIPO_ESTADO = Qt.UserRole + 1


def _texto_retraso(e: inicio.Elemento) -> str:
    if e.retraso >= 60 and e.retraso % 60 == 0:
        return f"{e.retraso // 60} min"
    return f"{e.retraso} s"


class _PildoraEstado(QStyledItemDelegate):
    """Pinta el estado como una pildora de color: cielo llena = arranca al entrar, cielo con
    borde = arranca pero retrasado, gris = no arranca."""

    def __init__(self, padre=None):
        super().__init__(padre)
        self.c1, self.c2, _ = tema.seccion("inicio")

    def sizeHint(self, opcion, indice):
        base = super().sizeHint(opcion, indice)
        return QSize(base.width() + 34, max(base.height(), 26))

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
        fm = op.fontMetrics
        alto = 22
        disponible = max(0, op.rect.width() - 12 - 34)
        texto = fm.elidedText(texto, Qt.ElideRight, disponible)
        ancho = fm.horizontalAdvance(texto) + 34
        r = QRectF(op.rect.left() + 6, op.rect.center().y() - alto / 2 + 1, ancho, alto)
        if tipo == "activo":
            fondo, borde, tinta = tema.con_alfa(self.c1, 0.16), tema.con_alfa(self.c1, 0.50), self.c1
        elif tipo == "retrasado":
            fondo, borde, tinta = tema.con_alfa(self.c1, 0.05), tema.con_alfa(self.c1, 0.55), self.c1
        else:
            fondo, borde = tema.con_alfa("#FFFFFF", 0.04), tema.con_alfa("#FFFFFF", 0.12)
            tinta = tema.TENUE
        p.setPen(QPen(borde, 1, Qt.DashLine if tipo == "retrasado" else Qt.SolidLine))
        p.setBrush(fondo)
        p.drawRoundedRect(r, alto / 2, alto / 2)
        # puntito: lleno si arranca, aro si no
        punto = QRectF(r.left() + 9, r.center().y() - 3.5, 7, 7)
        if tipo == "apagado":
            p.setPen(QPen(tema.con_alfa(tema.TENUE, 0.9), 1.4))
            p.setBrush(Qt.NoBrush)
        else:
            p.setPen(Qt.NoPen)
            p.setBrush(tema.con_alfa(self.c1, 1.0))
        p.drawEllipse(punto)
        p.setPen(tema.con_alfa(tinta, 1.0))
        p.drawText(r.adjusted(22, 0, -8, 0), Qt.AlignVCenter | Qt.AlignLeft, texto)
        p.restore()


class PaginaInicio(Pagina):
    def __init__(self):
        super().__init__("Programas de inicio",
                         "Lo que arranca solo al prender la computadora. Desmarca lo que no necesites "
                         "desde el principio: no se borra nada y lo puedes volver a activar cuando quieras.", seccion="inicio")
        self.elementos: list[inicio.Elemento] = []
        self.cargado = False

        self.t = tabla(["Programa", "Estado", "Desde dónde arranca", "Comando"], estirar=3)
        self.t.setSortingEnabled(True)
        self.t.setItemDelegateForColumn(1, _PildoraEstado(self.t))
        self.t.itemChanged.connect(self._cambio)
        self.capa.addWidget(self.t, 1)

        acciones = QHBoxLayout()
        self.resumen = QLabel("")
        self.resumen.setObjectName("tenue")
        self.b_retrasar = boton("Retrasar…")
        self.b_retrasar.setToolTip("Lo abre unos segundos después de entrar, para que Windows "
                                   "responda antes.")
        self.b_normal = boton("Quitar retraso")
        self.b_normal.setToolTip("Vuelve a abrirlo en cuanto entras a Windows, sin esperar.")
        self.b_escalonar = boton("Escalonar automáticamente", principal=True)
        self.b_escalonar.setToolTip("Mide cuánto pesa cada programa al abrir y calcula cuánto "
                                    "retrasar cada uno para que la PC no se trabe al prender.")
        self.b_abrir = boton("Abrir ubicación")
        self.b_actualizar = boton("Actualizar lista")
        acciones.addStretch(1)
        acciones.addWidget(self.b_escalonar)
        acciones.addWidget(self.b_retrasar)
        acciones.addWidget(self.b_normal)
        acciones.addWidget(self.b_abrir)
        acciones.addWidget(self.b_actualizar)
        self.capa.addLayout(acciones)
        nota = QLabel("Los que dicen «todos los usuarios» solo se pueden cambiar abriendo NightkeeperPC "
                      "como administrador. Los cambios se notan al reiniciar.")
        nota.setObjectName("tenue")
        nota.setWordWrap(True)
        # el resumen va junto a la nota para que los botones quepan en ventanas chicas
        pie = QHBoxLayout()
        pie.setSpacing(14)
        pie.addWidget(self.resumen, 0, Qt.AlignTop)
        pie.addWidget(nota, 1)
        self.capa.addLayout(pie)
        self.terminar_capa()

        c1, _, _ = tema.seccion("inicio")
        self.cabecera.dato("activos", "–", "arrancan", color=c1,
                           tooltip="Programas que se abren solos al entrar a Windows.")
        self.cabecera.dato("apagados", "–", "desactivados", color=tema.SUAVE,
                           tooltip="Programas que dejaste de abrir al prender. Siguen instalados.")
        self.cabecera.dato("retrasados", "–", "retrasados",
                           tooltip="Arrancan unos segundos después de entrar, para que Windows "
                                   "responda antes.")

        self.b_actualizar.clicked.connect(self.cargar)
        self.b_abrir.clicked.connect(self._abrir)
        self.b_retrasar.clicked.connect(self._retrasar)
        self.b_normal.clicked.connect(self._quitar_retraso)
        self.b_escalonar.clicked.connect(self._escalonar)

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
        from ..core import escalonado
        from .comunes import preguntar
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
        from .comunes import preguntar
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

    def showEvent(self, e):
        super().showEvent(e)
        if not self.cargado:
            self.cargado = True
            self.cargar()

    def cargar(self):
        self.ocupado("Leyendo programas de inicio…")
        en_fondo(lambda _: inicio.listar(), self._llenar, self.mostrar_fallo)

    def _llenar(self, elementos):
        self.elementos = elementos
        self.libre(getattr(self, "_aviso", ""))
        self._aviso = ""
        t = self.t
        t.blockSignals(True)
        t.setSortingEnabled(False)
        t.clearContents()
        t.setRowCount(len(elementos))
        for i, e in enumerate(elementos):
            nombre = celda(e.nombre, check=e.activo, tooltip="Marcado = arranca con Windows")
            nombre.setData(Qt.UserRole, e)
            t.setItem(i, 0, nombre)
            t.setItem(i, 1, self._celda_estado(e))
            t.setItem(i, 2, celda(e.origen))
            t.setItem(i, 3, celda(e.comando, tooltip=e.comando))
            self._atenuar(i, e.activo)
        t.setSortingEnabled(True)
        t.blockSignals(False)
        self._resumir()

    def _celda_estado(self, e: inicio.Elemento):
        retrasado = e.activo and e.subclave == "Retrasado"
        if retrasado:
            texto, tipo, ayuda = (f"Activo · a los {_texto_retraso(e)}", "retrasado",
                                  "Arranca con Windows, pero unos segundos después de entrar.")
        elif e.activo:
            texto, tipo, ayuda = "Activo", "activo", "Arranca en cuanto entras a Windows."
        else:
            texto, tipo, ayuda = "Desactivado", "apagado", "No arranca con Windows."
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
        self.resumen.setText(f"{activos} de {len(self.elementos)} arrancan con Windows")
        self.cabecera.dato("activos", str(activos), color=tema.seccion("inicio")[0])
        self.cabecera.dato("apagados", str(apagados), color=tema.SUAVE)
        self.cabecera.dato("retrasados", str(retrasados))

    def _cambio(self, item):
        if item.column() != 0:
            return
        e: inicio.Elemento = item.data(Qt.UserRole)
        quiere = item.checkState() == Qt.Checked
        if e is None or quiere == e.activo:
            return
        if e.subclave == "Retrasado":
            # es una tarea programada: PowerShell tarda, se hace en otro hilo con la tabla quieta
            quietos = (self.t, self.b_actualizar, self.b_retrasar, self.b_normal, self.b_escalonar)
            antes = [w.isEnabled() for w in quietos]
            for w in quietos:
                w.setEnabled(False)
            self.ocupado(f"Cambiando «{e.nombre}»…")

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

    def _no_cambio(self, item, e: inicio.Elemento, detalle: str):
        """Regresa la casilla a como estaba y dice por qué."""
        self.t.blockSignals(True)
        item.setCheckState(Qt.Checked if e.activo else Qt.Unchecked)
        self.t.blockSignals(False)
        informar(self, "No se pudo", f"No se pudo cambiar «{e.nombre}». {detalle}", error=True)

    def _cambiado(self, item, e: inicio.Elemento):
        self.t.blockSignals(True)
        self.t.setItem(item.row(), 1, self._celda_estado(e))
        self._atenuar(item.row(), e.activo)
        self.t.blockSignals(False)
        self.libre(f"«{e.nombre}» {'arrancará' if e.activo else 'ya no arrancará'} con Windows.")
        self._resumir()

    def _abrir(self):
        filas = self.t.selectionModel().selectedRows()
        if filas:
            e = self.t.item(filas[0].row(), 0).data(Qt.UserRole)
            sistema.abrir_en_explorador(e.ejecutable)

    def _seleccionado(self):
        filas = self.t.selectionModel().selectedRows()
        return self.t.item(filas[0].row(), 0).data(Qt.UserRole) if filas else None

    def _retrasar(self):
        e = self._seleccionado()
        if e is None:
            informar(self, "Retrasar", "Primero selecciona un programa de la lista.")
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
                                                "(en Estado dice «Activo · a los …»).")
            return
        self.ocupado(f"Devolviendo «{e.nombre}» al inicio normal…")
        en_fondo(lambda _: inicio.quitar_retraso(e),
                 lambda _: self._recargar(f"«{e.nombre}» vuelve a abrirse al entrar."),
                 self.mostrar_fallo)

    def _recargar(self, aviso: str):
        self._aviso = aviso
        self.cargar()
