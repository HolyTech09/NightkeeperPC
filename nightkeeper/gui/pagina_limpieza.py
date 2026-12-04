from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPalette
from PySide6.QtWidgets import (QApplication, QComboBox, QHBoxLayout, QHeaderView, QLabel,
                               QSizePolicy, QStyle, QStyledItemDelegate, QStyleOptionViewItem)

from ..core import historial, limpiadores, limpieza, programada, sistema
from . import tema
from .comunes import Pagina, boton, celda, en_fondo, preguntar, tabla

AUTO_LARGO, AUTO_CORTO = "Mantenimiento automático:", "Automático:"

COL_NOMBRE, COL_TAM, COL_ELEM, COL_RES = 0, 1, 2, 3
BYTES = Qt.UserRole + 1
C1, C2, _ = tema.seccion("limpieza")
MB, GB = 1024 ** 2, 1024 ** 3


def _color_tamano(n: int) -> str:
    """Mas grande = mas visible: menta desde 1 GB, normal desde 100 MB, tenue lo chico."""
    if n >= GB:
        return C1
    if n >= 100 * MB:
        return tema.TEXTO
    return tema.TENUE


class _BarraTamano(QStyledItemDelegate):
    """Pinta debajo del tamano una barrita proporcional al mas grande del analisis."""

    def __init__(self, pagina):
        super().__init__(pagina.t)
        self.pagina = pagina

    def paint(self, p, opcion, indice):
        n = indice.data(BYTES)
        maximo = self.pagina.mayor
        if n is None or maximo <= 0:
            super().paint(p, opcion, indice)
            return
        # fondo y seleccion normales, pero el numero se pinta un poco mas arriba para que no
        # quede pegado a la barrita
        opt = QStyleOptionViewItem(opcion)
        self.initStyleOption(opt, indice)
        texto, opt.text = opt.text, ""
        estilo = opt.widget.style() if opt.widget else QApplication.style()
        estilo.drawControl(QStyle.CE_ItemViewItem, opt, p, opt.widget)
        r = opcion.rect
        color = indice.data(Qt.ForegroundRole)
        p.save()
        p.setFont(opt.font)
        p.setPen(color.color() if isinstance(color, QBrush) else
                 color if isinstance(color, QColor) else opt.palette.color(QPalette.Text))
        p.drawText(QRectF(r.left() + 8.0, r.top(), r.width() - 16.0, r.height() - 4.0),
                   int(Qt.AlignRight | Qt.AlignVCenter), texto)
        p.restore()
        ancho = max(0.0, r.width() - 16.0)
        y = r.bottom() - 7.0
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        fondo = QRectF(r.left() + 8.0, y, ancho, 3.0)
        p.setBrush(tema.con_alfa(tema.TEXTO, 0.07))
        p.drawRoundedRect(fondo, 1.5, 1.5)
        parte = ancho * min(1.0, n / maximo)
        if n > 0:
            parte = max(parte, 3.0)
            barra = QRectF(fondo.right() - parte, y, parte, 3.0)
            g = QLinearGradient(barra.topLeft(), barra.topRight())
            g.setColorAt(0, tema.con_alfa(C2, 0.85))
            g.setColorAt(1, QColor(C1))
            p.setBrush(QBrush(g))
            p.drawRoundedRect(barra, 1.5, 1.5)
        p.restore()


class _ComboSinRueda(QComboBox):
    """Combo que no cambia con la rueda del ratón si no tiene el foco: así no se crea ni se borra
    la tarea programada solo por pasar la rueda encima al desplazarse."""

    def __init__(self):
        super().__init__()
        self.setFocusPolicy(Qt.StrongFocus)

    def wheelEvent(self, e):
        if self.hasFocus():
            super().wheelEvent(e)
        else:
            e.ignore()


class PaginaLimpieza(Pagina):
    def __init__(self):
        super().__init__("Limpieza",
                         "Borra archivos que Windows y tus programas vuelven a crear solos. "
                         "Solo se borra lo marcado.",
                         seccion="limpieza")
        self.admin = sistema.es_admin()
        self.categorias: list[limpieza.Categoria] = []     # se cargan en segundo plano
        self.analisis: dict[str, limpieza.Analisis] = {}
        self.mayor = 0      # bytes de la categoria mas grande, para las barritas de tamano

        barra = QHBoxLayout()
        self.b_analizar = boton("Analizar")
        self.b_limpiar = boton("Limpiar lo marcado", principal=True)
        self.b_limpiar.setEnabled(False)
        self.total = QLabel("")
        self.total.setObjectName("total")
        # si falta espacio se recorta este texto (el mismo dato esta arriba, en «Por limpiar»)
        self.total.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.total.setMinimumWidth(0)
        barra.addWidget(self.b_analizar)
        barra.addWidget(self.b_limpiar)
        barra.addSpacing(12)
        barra.addWidget(self.total, 1)     # se queda con el espacio libre de la barra
        barra.addStretch(0)                # por si el total se oculta en ventana chica
        auto = self.l_auto = QLabel(AUTO_LARGO)
        auto.setObjectName("tenue")
        self.c_auto = _ComboSinRueda()
        for clave, nombre in programada.NOMBRES.items():
            self.c_auto.addItem(nombre, clave)
        ayuda = ("Mantenimiento automático: una tarea de Windows limpia sola lo que dejes marcado "
                 "aquí (menos la papelera), actualiza los programas que pusiste en automático en "
                 "«Actualizar», revisa los discos y deja un informe en el Panel. No hace falta "
                 "tener NightkeeperPC abierto.")
        self.c_auto.setToolTip(ayuda)
        auto.setToolTip(ayuda)
        self.c_auto.setEnabled(False)          # hasta saber si la tarea ya existe
        self.frec_auto = ""
        self.c_auto.currentIndexChanged.connect(self._programar)
        barra.addWidget(auto)
        barra.addWidget(self.c_auto)
        self.b_winapp2 = boton("Más programas…")
        self.b_winapp2.setToolTip(
            "Baja winapp2.ini (proyecto comunitario, CC BY-SA 4.0, github.com/MoscaDotTo/Winapp2): "
            "describe dónde dejan caché y registros miles de programas. Solo se usan los que están "
            "en esta PC, solo archivos (nunca el registro) y aparecen desmarcados.\n"
            "También lee tus propios limpiadores de limpiadores.json en la carpeta de datos.")
        self.b_winapp2.clicked.connect(self._winapp2)
        barra.addWidget(self.b_winapp2)
        for b in (self.b_analizar, self.b_limpiar, self.b_winapp2, self.c_auto):
            b.setMinimumWidth(b.sizeHint().width())
        self.capa.addLayout(barra)

        self.t = tabla(["Qué se limpia", "Tamaño", "Archivos", "Resultado"], estirar=0)
        self.t.verticalHeader().setDefaultSectionSize(40)
        self.t.horizontalHeader().setSectionResizeMode(COL_TAM, QHeaderView.Fixed)
        self.t.horizontalHeader().resizeSection(COL_TAM, 116)
        self.t.setItemDelegateForColumn(COL_TAM, _BarraTamano(self))
        for col in (COL_TAM, COL_ELEM):   # titulo alineado con los numeros, que van a la derecha
            self.t.horizontalHeaderItem(col).setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.fila_de: dict[int, int] = {}
        self._llenar()
        self.t.itemChanged.connect(lambda *_: self._sumar())
        self.t.itemChanged.connect(lambda *_: historial.guardar_marcas(
            {c.clave: i in set(self._marcadas()) for i, c in enumerate(self.categorias)}))
        self.capa.addWidget(self.t, 1)
        nota = QLabel("Pasa el ratón sobre cada fila para ver qué incluye. "
                      "Los archivos que estén abiertos por algún programa se saltan sin problema.")
        nota.setObjectName("tenue")
        nota.setWordWrap(True)
        self.capa.addWidget(nota)
        self.terminar_capa()
        self._kpis()
        self._historial()

        self.b_analizar.clicked.connect(self.analizar)
        self.b_limpiar.clicked.connect(self.limpiar)
        self._cargar()

    def _cargar(self):
        """La lista (unos 190 glob) y la tarea programada (schtasks) se leen en segundo plano,
        para que la ventana no espere por ellas al abrir."""
        self.b_analizar.setEnabled(False)
        self.b_winapp2.setEnabled(False)
        self.ocupado("Cargando la lista…")

        def fin(cats):
            self.categorias = cats
            self._llenar()
            self._kpis()
            self.b_analizar.setEnabled(True)
            self.b_winapp2.setEnabled(True)
            if self.estado.text() == "Cargando la lista…":    # no pisar «Guardando…» si ya empezó
                self.libre()

        def fallo(t):
            self.b_winapp2.setEnabled(True)
            self._fallo(t)

        en_fondo(lambda _: limpieza.todas(), fin, fallo)
        en_fondo(lambda _: programada.frecuencia(), self._frecuencia_leida,
                 lambda _: self.c_auto.setEnabled(True))

    def _frecuencia_leida(self, frec: str):
        self.frec_auto = frec
        self._poner_auto(frec)
        self.c_auto.setEnabled(True)

    def _poner_auto(self, frec: str):
        """Cambia el combo sin volver a programar la tarea."""
        self.c_auto.blockSignals(True)
        self.c_auto.setCurrentIndex(max(0, self.c_auto.findData(frec)))
        self.c_auto.blockSignals(False)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        # en ventana chica la etiqueta se acorta y se quita el total de la barra (lo que se puede
        # liberar esta en la cabecera; lo liberado, en la barra de estado), para no cortar texto
        ancha = self.width() >= 960
        self.l_auto.setText(AUTO_LARGO if ancha else AUTO_CORTO)
        self.total.setVisible(ancha)

    # ------------------------------------------------------------
    def _llenar(self):
        self.t.blockSignals(True)
        self.t.clearSpans()
        self.t.setRowCount(0)
        self.fila_de.clear()
        titulos = {"Windows": "WINDOWS", "Navegadores": "NAVEGADORES: HISTORIAL Y COOKIES",
                   limpieza.GRUPO_RESTOS: "RESTOS DE ACTUALIZACIONES DE WINDOWS",
                   "Apps": "CACHÉ DE APPS",
                   "Programación": "PROGRAMACIÓN (CACHÉS DE PAQUETES Y HERRAMIENTAS)",
                   limpiadores.GRUPO: "OTROS PROGRAMAS (WINAPP2.INI, COMUNIDAD, CC BY-SA 4.0)",
                   limpiadores.GRUPO_PROPIOS: "MIS LIMPIADORES (LIMPIADORES.JSON)"}
        grupo = None
        marcas = historial.marcas()
        for i, c in enumerate(self.categorias):
            if c.grupo != grupo:
                grupo = c.grupo
                f = self.t.rowCount()
                self.t.insertRow(f)
                cab = celda(titulos.get(grupo, grupo.upper()))
                cab.setFlags(Qt.ItemIsEnabled)
                cab.setForeground(QColor(C1))
                cab.setBackground(tema.con_alfa(C1, 0.06))
                fuente = cab.font()
                fuente.setBold(True)
                if fuente.pixelSize() > 0:          # la app fija la letra en pixeles (tema.aplicar)
                    fuente.setPixelSize(max(9, round(fuente.pixelSize() * 0.85)))
                elif fuente.pointSizeF() > 0:
                    fuente.setPointSizeF(fuente.pointSizeF() * 0.85)
                cab.setFont(fuente)
                self.t.setItem(f, COL_NOMBRE, cab)
                self.t.setSpan(f, 0, 1, 4)
            f = self.t.rowCount()
            self.t.insertRow(f)
            self.fila_de[i] = f
            puede = self.admin or not c.requiere_admin
            # lo que lleva advertencia y no se recuerda (Windows.old…) siempre empieza desmarcado
            marcada = marcas.get(c.clave, c.marcada) if c.recordar_marca else c.marcada
            it = celda(c.nombre, tooltip=c.descripcion, check=marcada and puede)
            if not puede:
                it.setFlags(Qt.NoItemFlags)
                it.setToolTip(c.descripcion + "\n\nNecesita abrir NightkeeperPC como administrador.")
            self.t.setItem(f, COL_NOMBRE, it)
            for col in (COL_TAM, COL_ELEM, COL_RES):
                self.t.setItem(f, col, celda("—" if col != COL_RES else "", derecha=col != COL_RES))
        self.t.blockSignals(False)

    def _winapp2(self):
        version = limpiadores.info_winapp2()
        texto = ("Se va a bajar winapp2.ini (≈2 MB) de GitHub: una lista comunitaria (licencia "
                 "CC BY-SA 4.0, github.com/MoscaDotTo/Winapp2) de dónde dejan caché y registros "
                 "miles de programas.\n\nSolo se muestran los programas que están en esta PC, "
                 "solo se borran archivos (nunca el registro), las rutas peligrosas se descartan y "
                 "todo aparece desmarcado. Revisa cada uno antes de marcarlo.")
        if version:
            texto = f"Ya tienes winapp2.ini (versión {version}). ¿Bajar la más nueva?"
        if not preguntar(self, "Más programas", texto, si="Bajar"):
            return
        self._bloquear(True)
        self.b_winapp2.setEnabled(False)
        self.ocupado("Bajando winapp2.ini…")

        def trabajo(_avisar):
            n, v = limpiadores.bajar_winapp2()
            return n, v, limpieza.todas()

        def fin(res):
            n, v, cats = res
            self.categorias = cats
            self.analisis.clear()
            self.mayor = 0
            self._llenar()
            self._kpis()
            self._bloquear(False)
            self.b_winapp2.setEnabled(True)
            aplican = sum(c.grupo == limpiadores.GRUPO for c in cats)
            self.libre(f"winapp2.ini {v}: {n:,} programas descritos, {aplican} están en esta PC. "
                       "Pulsa «Analizar».".replace(",", " "))

        def fallo(t):
            self.b_winapp2.setEnabled(True)
            self._fallo(t)

        en_fondo(trabajo, fin, fallo)

    def _programar(self):
        frec = self.c_auto.currentData()
        if frec == self.frec_auto:
            return
        if frec:
            si = "Cambiar" if self.frec_auto else "Activar"
            texto = (f"Se va a {'cambiar' if self.frec_auto else 'crear'} la tarea de Windows: "
                     f"{programada.NOMBRES[frec].lower()}, desde las 12:00, en cuanto la PC lleve "
                     "un rato sin usarse.\n\n"
                     "Limpiará lo que dejes marcado aquí (menos la papelera) y actualizará lo que "
                     "tengas en automático, aunque NightkeeperPC esté cerrado. "
                     f"¿{si} el mantenimiento automático?")
        else:
            texto = "¿Apagar el mantenimiento automático? Se quita la tarea de Windows."
            si = "Apagar"
        if not preguntar(self, "Mantenimiento automático", texto, si=si):
            self._poner_auto(self.frec_auto)
            return
        self.c_auto.setEnabled(False)
        self.ocupado("Guardando el mantenimiento automático…")

        def fin(texto):
            self.frec_auto = frec
            self.c_auto.setEnabled(True)
            self.libre(texto)

        def fallo(t):
            self._poner_auto(self.frec_auto)
            self.c_auto.setEnabled(True)
            self.mostrar_fallo(t)

        en_fondo(lambda _: programada.programar(frec), fin, fallo)

    def _marcadas(self) -> list[int]:
        return [i for i, f in self.fila_de.items()
                if self.t.item(f, COL_NOMBRE).checkState() == Qt.Checked]

    def _por_limpiar(self) -> int:
        return sum(self.analisis[self.categorias[i].clave].bytes for i in self._marcadas()
                   if self.categorias[i].clave in self.analisis)

    def _historial(self):
        """Lo liberado con NightkeeperPC desde siempre (lectura local de historial.json)."""
        try:
            total, veces, fecha = historial.resumen()
        except Exception:      # noqa: BLE001
            total, veces, fecha = 0, 0, ""
        ayuda = (f"{veces} limpieza{'s' if veces != 1 else ''} "
                 f"registrada{'s' if veces != 1 else ''}"
                 + (f"; la última: {fecha}" if fecha else "") if veces else "Aún no has limpiado.")
        self.cabecera.dato("historial", sistema.tamano_legible(total) if veces else "—",
                           "Liberado en total", color=tema.TEXTO, tooltip=ayuda)

    def _kpis(self):
        marcadas = len(self._marcadas())
        posibles = sum(1 for i, c in enumerate(self.categorias)
                       if i in self.fila_de and (self.admin or not c.requiere_admin))
        if self.analisis:
            self.cabecera.dato("por_limpiar", sistema.tamano_legible(self._por_limpiar()),
                               "Por limpiar", tooltip="Lo que ocupa lo marcado según el último análisis.")
        else:
            self.cabecera.dato("por_limpiar", "—", "Por limpiar",
                               tooltip="Pulsa «Analizar» para ver cuánto se puede liberar.")
        self.cabecera.dato("marcadas", f"{marcadas}/{posibles}", "Marcadas", color=tema.TEXTO,
                           tooltip="Cuántas cosas de la lista vas a limpiar.")

    def _recalcular_mayor(self):
        self.mayor = max((a.bytes for a in self.analisis.values()), default=0)
        self.t.viewport().update()

    def _sumar(self):
        self._kpis()
        if not self.analisis:
            return
        total = self._por_limpiar()
        self.total.setText(f"Se pueden liberar {sistema.tamano_legible(total)}")
        self.b_limpiar.setEnabled(total > 0 or any(
            self.analisis.get(self.categorias[i].clave, limpieza.Analisis()).elementos
            for i in self._marcadas()))

    def _bloquear(self, si: bool):
        self.b_analizar.setEnabled(not si)
        self.b_limpiar.setEnabled(not si and bool(self.analisis))
        self.t.setEnabled(not si)

    def analizar(self):
        self._bloquear(True)
        self.mayor = 0
        self.ocupado("Analizando…")
        cats = list(enumerate(self.categorias))

        def trabajo(avisar):
            for i, c in cats:
                if not self.admin and c.requiere_admin:
                    continue
                avisar(("analizando", i, None))
                a = c.analizar()
                ab = c.abiertos()
                if ab:
                    a.aviso = f"Abierto: {', '.join(ab)}. Ciérralo para limpiar."
                avisar(("listo", i, a))

        en_fondo(trabajo, lambda _: self._fin_analisis(), self._fallo, self._avance_analisis)

    def _avance_analisis(self, dato):
        fase, i, a = dato
        if fase == "analizando":
            self.estado.setText(f"Analizando: {self.categorias[i].nombre}…")
            return
        self.analisis[self.categorias[i].clave] = a
        self.mayor = max(self.mayor, a.bytes)
        i = self.fila_de[i]
        # sin señales: si no, cada cambio de texto volveria a activar «Limpiar» a medio analisis
        # y guardaria las marcas varias veces por fila
        self.t.blockSignals(True)
        tam = self.t.item(i, COL_TAM)
        tam.setText(sistema.tamano_legible(a.bytes))
        tam.setData(BYTES, a.bytes)
        tam.setForeground(QColor(_color_tamano(a.bytes)))
        self.t.viewport().update()
        self.t.item(i, COL_ELEM).setText(f"{a.elementos:,}".replace(",", " "))
        self.t.item(i, COL_RES).setText(a.aviso)
        self.t.item(i, COL_RES).setToolTip(a.aviso)     # por si no cabe completo
        self.t.item(i, COL_RES).setForeground(QColor(tema.AMBAR))
        self.t.blockSignals(False)
        self._kpis()

    def _fin_analisis(self):
        self.libre("Análisis terminado. Marca lo que quieras borrar y pulsa «Limpiar lo marcado».")
        self._bloquear(False)
        self._sumar()

    def limpiar(self):
        filas = [i for i in self._marcadas() if self.categorias[i].clave in self.analisis]
        if not filas:
            return
        nombres = "\n".join(f"•  {self.categorias[i].nombre}" for i in filas)
        avisos = [self.categorias[i] for i in filas if self.categorias[i].advertencia]
        if avisos:
            # Windows.old y compañía: aviso propio, botón rojo y «Cancelar» por defecto
            texto = (f"Se va a borrar:\n\n{nombres}\n\nAntes de seguir:\n\n"
                     + "\n\n".join(f"•  {c.nombre}: {c.advertencia}" for c in avisos)
                     + "\n\nEsto no va a la papelera. ¿Borrar de todos modos?")
            if not preguntar(self, "Limpiar", texto, si="Borrar", peligro=True):
                return
        elif not preguntar(self, "Limpiar", f"Se va a borrar:\n\n{nombres}\n\n¿Continuar?",
                           si="Limpiar"):
            return
        self._bloquear(True)
        self.ocupado("Limpiando…")
        trabajos = [(i, self.categorias[i], self.analisis[self.categorias[i].clave]) for i in filas]

        def trabajo(avisar):
            total = 0
            antes = historial.libre()
            for i, c, a in trabajos:
                avisar(("limpiando", i, None))
                r = c.limpiar(a)
                total += r.liberado
                avisar(("listo", i, r))
            historial.registrar("Limpieza", total, antes, [
                f"{c.nombre}" for _, c, _ in trabajos])
            return total

        # «ocupado»: si cierras la app a media limpieza (borrar Windows.old tarda), te avisa
        en_fondo(trabajo, self._fin_limpieza, self._fallo, self._avance_limpieza,
                 ocupado="Limpieza")

    def _avance_limpieza(self, dato):
        fase, i, r = dato
        if fase == "limpiando":
            self.estado.setText(f"Limpiando: {self.categorias[i].nombre}…")
            return
        texto = f"Liberado {sistema.tamano_legible(r.liberado)}"
        if r.en_uso:
            texto += f" · {r.en_uso} en uso"
        if r.aviso and not r.liberado:
            texto = r.aviso
        clave = self.categorias[i].clave
        i = self.fila_de[i]
        self.t.blockSignals(True)      # igual que en el analisis: que «Limpiar» siga apagado
        item = self.t.item(i, COL_RES)
        item.setText(texto)
        item.setForeground(QColor(tema.VERDE if not r.aviso else tema.AMBAR))
        if r.aviso:
            item.setToolTip(r.aviso)
        self.analisis.pop(clave, None)
        tam = self.t.item(i, COL_TAM)
        tam.setText("—")
        tam.setData(BYTES, None)
        tam.setData(Qt.ForegroundRole, None)
        self.t.item(i, COL_ELEM).setText("—")
        self.t.blockSignals(False)
        self.t.viewport().update()
        self._kpis()

    def _fin_limpieza(self, total):
        self.libre(f"Limpieza terminada: se liberaron {sistema.tamano_legible(total)}.")
        self.total.setText(f"Se liberaron {sistema.tamano_legible(total)}")
        self._bloquear(False)
        self.b_limpiar.setEnabled(False)
        self._recalcular_mayor()
        self._historial()
        self._kpis()

    def _fallo(self, texto):
        self._bloquear(False)
        self.mostrar_fallo(texto)
