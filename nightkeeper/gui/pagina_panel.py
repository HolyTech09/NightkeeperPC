"""Panel principal: un boton grande que revisa toda la PC y la deja lista con un clic."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ..core import desinstalador as des
from ..core import drivers, historial, inicio, limpieza, rendimiento, sistema
from . import efectos, tema
from .comunes import boton, en_fondo, informar, preguntar


class Ficha(QFrame):
    """Tarjeta de resultado: icono, titulo, numero grande, explicacion y un boton."""

    def __init__(self, icono: str, titulo: str, accion: str):
        super().__init__()
        self.setObjectName("ficha")
        self.setMinimumHeight(170)
        c = QVBoxLayout(self)
        c.setContentsMargins(18, 16, 18, 16)
        c.setSpacing(6)
        arriba = QHBoxLayout()
        ico = QLabel()
        ico.setPixmap(efectos.icono(icono, tema.ACENTO, 22).pixmap(22, 22))
        t = QLabel(titulo.upper())
        t.setObjectName("seccion")
        arriba.addWidget(ico)
        arriba.addSpacing(4)
        arriba.addWidget(t, 1)
        c.addLayout(arriba)
        self.valor = QLabel("—")
        self.valor.setObjectName("grande")
        self.detalle = QLabel("Pulsa «Analizar»")
        self.detalle.setObjectName("tenue")
        self.detalle.setWordWrap(True)
        c.addWidget(self.valor)
        c.addWidget(self.detalle)
        c.addStretch(1)
        self.boton = boton(accion)
        self.boton.setEnabled(False)
        c.addWidget(self.boton, 0, Qt.AlignLeft)

    def poner(self, valor: str, detalle: str, color: str = tema.TEXTO, activo: bool = True):
        self.valor.setText(valor)
        self.valor.setStyleSheet(f"color: {color};")
        self.detalle.setText(detalle)
        self.boton.setEnabled(activo)


class PaginaPanel(QWidget):
    ir_a = Signal(str)          # nombre de la pagina a la que llevar

    def __init__(self):
        super().__init__()
        self.setObjectName("raiz")
        self.analisis: dict[str, limpieza.Analisis] = {}
        self.cats = [c for c in limpieza.categorias()
                     if c.marcada and (sistema.es_admin() or not c.requiere_admin)]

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
        self.titulo.setStyleSheet("font-size: 26px;")
        self.sub = QLabel("Busca archivos basura, memoria ocupada, programas que arrancan solos, "
                          "restos de programas borrados y drivers con problemas.")
        self.sub.setObjectName("subtitulo")
        self.sub.setWordWrap(True)
        self.medidor = efectos.Medidor(120, 9)
        self.medidor.poner(0, "—", "salud")
        fila = QHBoxLayout()
        self.b_arreglar = boton("Arreglar todo", principal=True)
        self.b_arreglar.setMinimumWidth(200)
        self.b_arreglar.setEnabled(False)
        efectos.brillo(self.b_arreglar)
        self.estado = QLabel("")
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
        self.b_historial = boton("Ver historial")
        self.b_historial.clicked.connect(self.ver_historial)
        fila_h.addWidget(self.resumen)
        fila_h.addSpacing(8)
        fila_h.addWidget(self.b_historial)
        fila_h.addStretch(1)
        texto.addLayout(fila_h)
        self.ultima_auto = QLabel("")
        self.ultima_auto.setObjectName("tenue")
        self.ultima_auto.setWordWrap(True)
        self.ultima_auto.hide()
        texto.addWidget(self.ultima_auto)
        texto.addStretch(1)
        arriba.addLayout(texto, 1)
        arriba.addWidget(self.medidor, 0, Qt.AlignVCenter)
        capa.addLayout(arriba)

        rejilla = QGridLayout()
        rejilla.setSpacing(14)
        self.f_basura = Ficha("basura", "Archivos basura", "Limpiar")
        self.f_ram = Ficha("memoria", "Memoria RAM", "Liberar")
        self.f_inicio = Ficha("inicio", "Arranque", "Revisar")
        self.f_restos = Ficha("desinstalador", "Restos", "Revisar")
        self.f_drivers = Ficha("drivers", "Drivers", "Revisar")
        for i, f in enumerate((self.f_basura, self.f_ram, self.f_inicio, self.f_restos, self.f_drivers)):
            rejilla.addWidget(f, 0, i)
        capa.addLayout(rejilla, 1)

        self.boton.clicked.connect(self.analizar)
        self.b_arreglar.clicked.connect(self.arreglar)
        self.f_basura.boton.clicked.connect(self.limpiar_basura)
        self.f_ram.boton.clicked.connect(self.liberar_ram)
        self.f_inicio.boton.clicked.connect(lambda: self.ir_a.emit("Inicio de Windows"))
        self.f_restos.boton.clicked.connect(lambda: self.ir_a.emit("Desinstalador"))
        self.f_drivers.boton.clicked.connect(lambda: self.ir_a.emit("Drivers"))
        self.datos: dict = {}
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
        if malos:
            self.resumen.setText(self.resumen.text() + f"  ·  ⚠ Disco con aviso: {', '.join(malos)} "
                                 "(Herramientas → Salud de los discos)")
        try:
            from ..core import informe
            c = informe.ultima()
        except Exception:     # noqa: BLE001
            c = None
        if c:
            self.ultima_auto.setText(f"Mantenimiento automático del {c['inicio'].replace('T', ' ')[:16]}: "
                                     f"{informe.resumen(c)}")
            self.ultima_auto.setStyleSheet(f"color: {tema.AMBAR};" if informe.problemas(c) else "")
        self.ultima_auto.setVisible(bool(c))

    def ver_historial(self):
        from .dialogos import DialogoHistorial
        DialogoHistorial(self).exec()

    # ------------------------------------------------------------ analisis
    def analizar(self):
        self.boton.poner("ANALIZANDO", "un momento…", trabajando=True)
        self.b_arreglar.setEnabled(False)
        cats = self.cats

        def trabajo(avisar):
            d = {}
            avisar("Buscando archivos basura…")
            d["basura"] = {c.clave: c.analizar() for c in cats}
            d["ram"] = rendimiento.memoria()
            avisar("Revisando el arranque…")
            d["inicio"] = sum(1 for e in inicio.listar() if e.activo)
            avisar("Buscando restos de programas…")
            try:
                d["restos"] = sum(1 for r in des.buscar_restos_antiguos() if r.marcado)
            except Exception:     # noqa: BLE001
                d["restos"] = 0
            avisar("Revisando drivers…")
            try:
                d["drivers"] = sum(1 for x in drivers.listar_drivers() if x.problema)
            except Exception:     # noqa: BLE001
                d["drivers"] = 0
            return d

        en_fondo(trabajo, self._resultado, self._fallo,
                 lambda t: self.boton.poner("ANALIZANDO", t))

    def _resultado(self, d):
        self.datos = d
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
        self.f_inicio.poner(str(d["inicio"]), "programas arrancan con Windows",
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
        self.titulo.setStyleSheet(f"font-size: 26px; color: {color};")
        self.sub.setText("«Arreglar todo» borra los archivos basura y libera la RAM. Lo demás se "
                         "revisa en su sección, porque ahí conviene que elijas tú.")
        self.b_arreglar.setEnabled(basura > 0 or ram.porcentaje >= 50)
        self.estado.setText(getattr(self, "mensaje", ""))
        self.mensaje = ""

    def _fallo(self, texto):
        self.boton.poner("ANALIZAR", "toca para empezar", trabajando=False)
        informar(self, "No se pudo", texto, error=True)

    # ------------------------------------------------------------ arreglar
    def _limpiar(self, avisar) -> int:
        total = 0
        antes = historial.libre()
        hechas = []
        for c in self.cats:
            a = self.analisis.get(c.clave)
            if a and (a.bytes or a.elementos):
                avisar(f"Limpiando: {c.nombre}…")
                total += c.limpiar(a).liberado
                hechas.append(c.nombre)
        self.analisis = {}
        if hechas:
            historial.registrar("Panel", total, antes, hechas)
        return total

    def limpiar_basura(self):
        if not self.analisis or not preguntar(self, "Limpiar", "¿Borrar los archivos basura encontrados?",
                                              si="Limpiar"):
            return
        self.boton.poner("LIMPIANDO", "", trabajando=True)
        en_fondo(lambda avisar: self._limpiar(avisar),
                 lambda t: self._hecho(f"Se liberaron {sistema.tamano_legible(t)} de disco."),
                 self._fallo, lambda t: self.boton.poner("LIMPIANDO", t))

    def liberar_ram(self):
        self.boton.poner("LIBERANDO", "memoria RAM", trabajando=True)
        en_fondo(lambda _: rendimiento.liberar_ram(),
                 lambda r: self._hecho(f"Se liberaron {sistema.tamano_legible(r[0])} de RAM."),
                 self._fallo)

    def arreglar(self):
        if not preguntar(self, "Arreglar todo",
                         "Se borrarán los archivos basura encontrados y se liberará la RAM. ¿Continuar?",
                         si="Arreglar"):
            return
        self.b_arreglar.setEnabled(False)
        self.boton.poner("ARREGLANDO", "", trabajando=True)

        def trabajo(avisar):
            disco = self._limpiar(avisar) if self.analisis else 0
            avisar("Liberando RAM…")
            ram, _ = rendimiento.liberar_ram()
            return disco, ram

        en_fondo(trabajo, lambda r: self._hecho(
            f"Listo: {sistema.tamano_legible(r[0])} de disco y {sistema.tamano_legible(r[1])} de RAM "
            "liberados."), self._fallo, lambda t: self.boton.poner("ARREGLANDO", t))

    def _hecho(self, texto: str):
        self.poner_resumen()
        self.boton.poner("ANALIZAR", "otra vez", trabajando=False)
        self.mensaje = texto
        self.analizar()
