from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel

from ..core import historial, limpiadores, limpieza, programada, sistema
from . import tema
from .comunes import Pagina, boton, celda, en_fondo, preguntar, tabla

COL_NOMBRE, COL_TAM, COL_ELEM, COL_RES = 0, 1, 2, 3


class PaginaLimpieza(Pagina):
    def __init__(self):
        super().__init__("Limpieza",
                         "Borra archivos que Windows y los programas vuelven a crear solos. "
                         "Primero analiza para ver cuánto ocupa cada cosa; solo se borra lo marcado.")
        self.admin = sistema.es_admin()
        self.categorias = limpieza.todas()
        self.analisis: dict[str, limpieza.Analisis] = {}

        barra = QHBoxLayout()
        self.b_analizar = boton("Analizar")
        self.b_limpiar = boton("Limpiar lo marcado", principal=True)
        self.b_limpiar.setEnabled(False)
        self.total = QLabel("")
        self.total.setObjectName("total")
        barra.addWidget(self.b_analizar)
        barra.addWidget(self.b_limpiar)
        barra.addSpacing(12)
        barra.addWidget(self.total)
        barra.addStretch(1)
        auto = QLabel("Limpieza automática:")
        auto.setObjectName("tenue")
        self.c_auto = QComboBox()
        for clave, nombre in programada.NOMBRES.items():
            self.c_auto.addItem(nombre, clave)
        self.c_auto.setToolTip("Limpia sola lo que dejes marcado aquí (menos la papelera), "
                               "con una tarea de Windows. No hace falta tener NightkeeperPC abierto.")
        actual = programada.frecuencia()
        self.c_auto.setCurrentIndex(max(0, self.c_auto.findData(actual)))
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
        self.capa.addLayout(barra)

        self.t = tabla(["Qué se limpia", "Tamaño", "Archivos", "Resultado"], estirar=0)
        self.t.verticalHeader().setDefaultSectionSize(40)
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

        self.b_analizar.clicked.connect(self.analizar)
        self.b_limpiar.clicked.connect(self.limpiar)

    # ------------------------------------------------------------
    def _llenar(self):
        self.t.blockSignals(True)
        self.t.clearSpans()
        self.t.setRowCount(0)
        self.fila_de.clear()
        titulos = {"Windows": "WINDOWS", "Navegadores": "NAVEGADORES: HISTORIAL Y COOKIES",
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
                cab.setForeground(QColor(tema.ACENTO))
                fuente = cab.font()
                fuente.setBold(True)
                fuente.setPointSizeF(fuente.pointSizeF() * 0.85)
                cab.setFont(fuente)
                self.t.setItem(f, COL_NOMBRE, cab)
                self.t.setSpan(f, 0, 1, 4)
            f = self.t.rowCount()
            self.t.insertRow(f)
            self.fila_de[i] = f
            puede = self.admin or not c.requiere_admin
            marcada = marcas.get(c.clave, c.marcada)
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
            self._llenar()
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
        try:
            self.libre(programada.programar(self.c_auto.currentData()))
        except Exception as e:     # noqa: BLE001
            self.mostrar_fallo(str(e))

    def _marcadas(self) -> list[int]:
        return [i for i, f in self.fila_de.items()
                if self.t.item(f, COL_NOMBRE).checkState() == Qt.Checked]

    def _sumar(self):
        if not self.analisis:
            return
        total = sum(self.analisis[self.categorias[i].clave].bytes for i in self._marcadas()
                    if self.categorias[i].clave in self.analisis)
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
        i = self.fila_de[i]
        self.t.item(i, COL_TAM).setText(sistema.tamano_legible(a.bytes))
        self.t.item(i, COL_TAM).setData(Qt.UserRole + 1, a.bytes)
        self.t.item(i, COL_ELEM).setText(f"{a.elementos:,}".replace(",", " "))
        self.t.item(i, COL_RES).setText(a.aviso)
        self.t.item(i, COL_RES).setForeground(QColor(tema.AMBAR))

    def _fin_analisis(self):
        self.libre("Análisis terminado. Marca lo que quieras borrar y pulsa «Limpiar lo marcado».")
        self._bloquear(False)
        self._sumar()

    def limpiar(self):
        filas = [i for i in self._marcadas() if self.categorias[i].clave in self.analisis]
        if not filas:
            return
        nombres = "\n".join(f"•  {self.categorias[i].nombre}" for i in filas)
        if not preguntar(self, "Limpiar", f"Se va a borrar:\n\n{nombres}\n\n¿Continuar?",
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

        en_fondo(trabajo, self._fin_limpieza, self._fallo, self._avance_limpieza)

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
        item = self.t.item(i, COL_RES)
        item.setText(texto)
        item.setForeground(QColor(tema.VERDE if not r.aviso else tema.AMBAR))
        if r.aviso:
            item.setToolTip(r.aviso)
        self.analisis.pop(clave, None)
        self.t.item(i, COL_TAM).setText("—")
        self.t.item(i, COL_ELEM).setText("—")

    def _fin_limpieza(self, total):
        self.libre("Limpieza terminada.")
        self.total.setText(f"Se liberaron {sistema.tamano_legible(total)}")
        self._bloquear(False)
        self.b_limpiar.setEnabled(False)

    def _fallo(self, texto):
        self._bloquear(False)
        self.mostrar_fallo(texto)
