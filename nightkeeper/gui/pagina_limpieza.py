from __future__ import annotations

import os

from PySide6.QtCore import QEvent, QRectF, QSize, Qt
from PySide6.QtGui import QBrush, QColor, QPainter, QPalette
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QHeaderView, QLabel,
                               QSizePolicy, QStackedWidget, QStyle, QStyledItemDelegate,
                               QStyleOptionViewItem, QVBoxLayout)

from ..core import historial, limpiadores, limpieza, programada, sistema
from . import efectos, iconos_app, tema
from .comunes import (Cifra, EstadoVacio, Pagina, Tarjeta, boton, celda, en_fondo, fecha,
                      preguntar, sin_marco, tabla)
from .dialogos import CORTOS, aviso_automatico, cambiar_automatico

COL_NOMBRE, COL_TAM, COL_ELEM, COL_RES = 0, 1, 2, 3
BYTES = Qt.UserRole + 1
MB, GB = 1024 ** 2, 1024 ** 3

# titulos de grupo, como se habla (sin mayusculas ni espaciado)
TITULOS = {"Windows": "Windows",
           "Navegadores": "Historial y cookies",
           limpieza.GRUPO_RESTOS: "Restos de actualizaciones de Windows",
           "Apps": "Caché de apps",
           "Programación": "Herramientas de programación",
           limpiadores.GRUPO: "Otros programas (winapp2.ini)",
           limpiadores.GRUPO_PROPIOS: "Mis limpiadores (limpiadores.json)"}

# antes de analizar: una frase discreta (no una cifra gigante que dice «nada»)
ANTES_DE_ANALIZAR = "Mide cuánto puedes liberar"
AYUDA_AUTO = ("El mantenimiento automático limpia lo marcado en esta lista (salvo la Papelera). "
              "Se configura en el Panel, en la ficha Automático.")


def texto_automatico(frec: str | None) -> str:
    """Enlace corto de Limpieza: «Automático: cada domingo». None = aún no se sabe."""
    if frec is None:
        return "Automático: …"
    return f"Automático: {CORTOS.get(frec, frec).lower()}"


def texto_ultima_limpieza(veces: int, cuando: str, ultimo: int) -> str:
    """Línea bajo la frase de antes de analizar: el último resultado guardado, si lo hay."""
    if not veces:
        return "Analizar solo mide. Nada se borra sin confirmar."
    return f"Última limpieza: {fecha(cuando)} · {_tam(ultimo)} liberados"


# ---------------------------------------------------------------- iconos de programas
# Las categorías de un programa concreto llevan su icono (o su inicial si no se encuentra). Las de
# Windows y los restos de actualizaciones se quedan como estaban, sin icono.
GRUPOS_CON_ICONO = frozenset({"Navegadores", "Apps", "Programación", limpiadores.GRUPO,
                              limpiadores.GRUPO_PROPIOS})
TAM_ICONO = 20
_PF, _PF86, _LOCAL, _ROAM = "%ProgramFiles%", "%ProgramFiles(x86)%", "%LOCALAPPDATA%", "%APPDATA%"

# programa -> (nombre, dónde suele estar su .exe o «app:<carpeta>» para buscarlo ahí)
PROGRAMAS = {
    "chrome": ("Chrome", tuple(b + r"\Google\Chrome\Application\chrome.exe" for b in (_PF, _PF86, _LOCAL))),
    "edge": ("Edge", tuple(b + r"\Microsoft\Edge\Application\msedge.exe" for b in (_PF86, _PF))),
    "brave": ("Brave", tuple(b + r"\BraveSoftware\Brave-Browser\Application\brave.exe"
                             for b in (_PF, _PF86, _LOCAL))),
    "vivaldi": ("Vivaldi", tuple(b + r"\Vivaldi\Application\vivaldi.exe" for b in (_LOCAL, _PF, _PF86))),
    "firefox": ("Firefox", tuple(b + r"\Mozilla Firefox\firefox.exe" for b in (_PF, _PF86))),
    "claude": ("Claude", ("app:" + _LOCAL + r"\AnthropicClaude",)),
    "discord": ("Discord", tuple("app:" + _LOCAL + "\\" + n for n in ("Discord", "DiscordPTB", "DiscordCanary"))),
    "teams": ("Microsoft Teams", ()),
    "slack": ("Slack", ("app:" + _LOCAL + r"\slack",)),
    "code": ("Visual Studio Code", (_LOCAL + r"\Programs\Microsoft VS Code\Code.exe",
                                    _PF + r"\Microsoft VS Code\Code.exe")),
    "cursor": ("Cursor", (_LOCAL + r"\Programs\cursor\Cursor.exe",)),
    "postman": ("Postman", ("app:" + _LOCAL + r"\Postman",)),
    "notion": ("Notion", (_LOCAL + r"\Programs\Notion\Notion.exe",)),
    "spotify": ("Spotify", (_ROAM + r"\Spotify\Spotify.exe",)),
    "steam": ("Steam", tuple(b + r"\Steam\steam.exe" for b in (_PF86, _PF))),
}
# herramientas de programación: el .exe que da su icono, buscado en el PATH, en orden
COMANDOS = {"dev_npm": ("node",), "dev_pnpm": ("pnpm", "node"), "dev_yarn": ("yarn", "node"),
            "dev_pip": ("python", "py"), "dev_uv": ("uv", "python"), "dev_nuget": ("dotnet",),
            "dev_cargo": ("cargo", "rustc"), "dev_gradle": ("java",), "dev_go": ("go",)}


def con_icono(c) -> bool:
    return c.grupo in GRUPOS_CON_ICONO


def programa_de(c) -> str:
    """Clave de PROGRAMAS de una categoría («hist_chrome» -> «chrome», «app_steam» -> «steam»)."""
    for prefijo in ("hist_", "cookies_", "app_"):
        if c.clave.startswith(prefijo):
            return c.clave[len(prefijo):]
    return ""


def nombre_programa(c) -> str:
    """Cómo se llama el programa de la categoría (para la inicial y para buscarlo instalado)."""
    p = PROGRAMAS.get(programa_de(c))
    if p:
        return p[0]
    nombre = c.nombre.removesuffix("⚠").strip().split(" (")[0]
    return nombre.removeprefix("Navegadores de ").strip()


def resolver_iconos(cats, programas=None, buscar=None) -> dict[str, tuple[str, ...]]:
    """{clave: fuentes de icono} de las categorías de un programa. Mira rutas conocidas, el PATH
    y, si no, el programa instalado que se llama igual. Lee disco y registro: va en otro hilo."""
    import shutil
    buscar = buscar or shutil.which
    salida: dict[str, tuple[str, ...]] = {}
    sin_ruta = []
    for c in cats:
        if not con_icono(c):
            continue
        fuentes: list[str] = []
        for f in PROGRAMAS.get(programa_de(c), ("", ()))[1]:
            ruta = os.path.expandvars(f[4:] if f.startswith("app:") else f)
            if (os.path.isdir(ruta) if f.startswith("app:") else os.path.isfile(ruta)):
                fuentes.append(("app:" + ruta) if f.startswith("app:") else ruta)
        for cmd in COMANDOS.get(c.clave, ()):
            try:
                ruta = buscar(cmd)
            except Exception:     # noqa: BLE001
                ruta = None
            if ruta and ruta.lower().endswith(".exe"):      # los .cmd darían el icono genérico
                fuentes.append(ruta)
        salida[c.clave] = tuple(dict.fromkeys(fuentes))
        if not fuentes:
            sin_ruta.append(c)
    if sin_ruta:
        from .dialogos import fuentes_por_nombre
        for c, f in zip(sin_ruta, fuentes_por_nombre([nombre_programa(c) for c in sin_ruta], programas)):
            salida[c.clave] = f
    return salida


def _tam(n: int) -> str:
    """Tamaño con coma decimal, como en el Panel («8,3 GB»)."""
    return sistema.tamano_legible(n).replace(".", ",")


def _color_tamano(n: int) -> str:
    """Más grande = más visible: tinta desde 100 MB, gris lo chico."""
    return tema.TEXTO if n >= 100 * MB else tema.SECUNDARIO


class _BarraTamano(QStyledItemDelegate):
    """Pinta debajo del tamaño una barrita del acento proporcional al más grande del análisis."""

    def __init__(self, pagina):
        super().__init__(pagina.t)
        self.pagina = pagina

    def paint(self, p, opcion, indice):
        n = indice.data(BYTES)
        maximo = self.pagina.mayor
        if n is None or maximo <= 0:
            super().paint(p, opcion, indice)
            return
        # fondo y selección normales; el número va un poco más arriba para dejar sitio a la barra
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
        p.drawText(QRectF(r.left() + 10.0, r.top(), r.width() - 20.0, r.height() - 6.0),
                   int(Qt.AlignRight | Qt.AlignVCenter), texto)
        p.restore()
        ancho = max(0.0, r.width() - 20.0)
        y = r.bottom() - 9.0
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        fondo = QRectF(r.left() + 10.0, y, ancho, 4.0)
        p.setBrush(QColor(tema.HUNDIDO))
        p.drawRoundedRect(fondo, 2.0, 2.0)
        parte = ancho * min(1.0, n / maximo)
        if n > 0:
            parte = max(parte, 4.0)
            p.setBrush(QColor(tema.ACENTO) if n >= 100 * MB else tema.con_alfa(tema.ACENTO, 0.45))
            p.drawRoundedRect(QRectF(fondo.right() - parte, y, parte, 4.0), 2.0, 2.0)
        p.restore()


class PaginaLimpieza(Pagina):
    def __init__(self):
        super().__init__("Limpieza",
                         "Archivos temporales y restos que dejan Windows y los programas.",
                         seccion="limpieza")
        self.admin = sistema.es_admin()
        self.categorias: list[limpieza.Categoria] = []     # se cargan en segundo plano
        self.analisis: dict[str, limpieza.Analisis] = {}
        self.iconos: dict[str, tuple[str, ...]] = {}       # clave -> fuentes; llegan después de la lista
        self.mayor = 0      # bytes de la categoria mas grande, para las barritas de tamano
        self.fase = "cargando"       # cargando, error, listo, analizando, limpiando
        self.liberado: int | None = None    # lo que libero la ultima limpieza (se muestra arriba)
        self.actual = ""             # lo que se analiza o limpia ahora mismo
        self.hechos, self.cuantos = 0, 0    # avance real del analisis o la limpieza
        self._bajo: bool | None = None

        arriba = QHBoxLayout()
        arriba.setSpacing(0)          # las tarjetas ya dejan su margen de sombra (16 px visibles)

        # ---- tarjeta protagonista: boton redondo, cifra grande y «Limpiar lo marcado»
        self.heroe = Tarjeta(relleno=24)
        h = QHBoxLayout()
        h.setSpacing(24)
        self.b_analizar = efectos.BotonAnalisis("Analizar", 96)
        self.b_analizar.setToolTip("Mide cuánto ocupa cada elemento. No borra nada.")
        h.addWidget(self.b_analizar, 0, Qt.AlignVCenter)
        self.cifra = Cifra("…", "", tema.T_CIFRA_XL)
        self._frase = False          # la cifra es una frase (antes de analizar): letra mas chica
        self.cifra.texto.setMinimumWidth(10)
        self.cifra.texto.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.cifra.setMinimumWidth(10)
        self.cifra.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        h.addWidget(self.cifra, 1, Qt.AlignVCenter)
        acciones = QVBoxLayout()
        acciones.setSpacing(6)
        acciones.addStretch(1)
        self.b_limpiar = boton("Limpiar lo marcado", principal=True, icono="limpieza")
        self.b_limpiar.setEnabled(False)
        self.b_limpiar.setMinimumWidth(self.b_limpiar.sizeHint().width())
        acciones.addWidget(self.b_limpiar)
        self.l_marcadas = QLabel("")
        self.l_marcadas.setObjectName("caption")
        self.l_marcadas.setAlignment(Qt.AlignCenter)
        acciones.addWidget(self.l_marcadas)
        acciones.addStretch(1)
        h.addLayout(acciones)
        self.heroe.capa.addLayout(h)
        arriba.addWidget(self.heroe, 1)

        self.capa.addLayout(arriba)

        # ---- la lista, en una tarjeta blanca
        self.tarjeta_lista = Tarjeta(relleno=0)
        izq, arr, der, ab = tema.SOMBRA_MARGEN
        self.tarjeta_lista.capa.setContentsMargins(izq + 6, arr + 4, der + 6, ab + 10)
        self.tarjeta_lista.capa.setSpacing(4)
        cab = self.cab_lista = QHBoxLayout()
        cab.setContentsMargins(14, 12, 10, 4)
        cab.setSpacing(12)
        t_lista = QLabel("Qué se limpia")
        t_lista.setObjectName("encabezado")
        t_lista.setToolTip("Pasa el ratón sobre una fila para ver qué incluye. Los archivos en uso "
                           "se omiten.")
        cab.addWidget(t_lista, 1, Qt.AlignVCenter)
        # el mantenimiento automatico vive en el Panel: aqui solo un enlace corto que lo cambia
        self.frec_auto: str | None = None
        self.l_auto = QLabel(texto_automatico(None) + " ·")
        self.l_auto.setObjectName("caption")
        self.l_auto.setToolTip(AYUDA_AUTO)
        enlace = QHBoxLayout()          # «Automático: cada domingo · Cambiar» se lee junto
        enlace.setSpacing(0)
        enlace.addWidget(self.l_auto, 0, Qt.AlignVCenter)
        self.b_auto = boton("Cambiar", fantasma=True)
        self.b_auto.setToolTip("Cambiar cuándo se hace el mantenimiento automático y qué incluye")
        self.b_auto.setAccessibleName("Cambiar el mantenimiento automático")
        self.b_auto.setEnabled(False)          # hasta saber si la tarea ya existe
        self.b_auto.clicked.connect(self._cambiar_auto)
        enlace.addWidget(self.b_auto, 0, Qt.AlignVCenter)
        cab.addLayout(enlace)
        self.b_winapp2 = boton("Más programas…", icono="programas")
        self.b_winapp2.setToolTip(
            "Descarga una lista comunitaria con dónde guardan sus temporales miles de programas "
            "(winapp2.ini, CC BY-SA 4.0). Solo aparecen los instalados en esta PC, desmarcados, "
            "y solo se borran archivos, nunca el registro.\n"
            "También lee tus limpiadores propios de limpiadores.json, en la carpeta de datos.")
        self.b_winapp2.clicked.connect(self._winapp2)
        self.b_winapp2.setMinimumWidth(self.b_winapp2.sizeHint().width())
        cab.addWidget(self.b_winapp2, 0, Qt.AlignVCenter)
        self.tarjeta_lista.capa.addLayout(cab)

        self.t = tabla(["Nombre", "Tamaño", "Archivos", "Resultado"], estirar=0)
        self.t.setObjectName("tablaEnTarjeta")
        # la tarjeta ya es el contenedor blanco: sin un segundo filo alrededor de la tabla
        sin_marco(self.t)
        self.t.setMinimumHeight(3 * 44)
        self.t.setIconSize(QSize(TAM_ICONO, TAM_ICONO))     # cabe en la fila de 44 px sin estirarla
        self.t.horizontalHeader().setSectionResizeMode(COL_TAM, QHeaderView.Fixed)
        self.t.horizontalHeader().resizeSection(COL_TAM, 128)
        self.t.setItemDelegateForColumn(COL_TAM, _BarraTamano(self))
        for col in (COL_TAM, COL_ELEM):   # titulo alineado con los numeros, que van a la derecha
            self.t.horizontalHeaderItem(col).setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.fila_de: dict[int, int] = {}
        self._llenar()
        self.t.itemChanged.connect(lambda *_: self._sumar())
        self.t.itemChanged.connect(lambda *_: historial.guardar_marcas(
            {c.clave: i in set(self._marcadas()) for i, c in enumerate(self.categorias)}))

        self.vacio = EstadoVacio("Cargando la lista…", mascota=88)
        self.vacio.accion.connect(self._cargar)
        # su alto mínimo no debe empujar la página: en ventana baja se recorta su aire
        self.vacio.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Ignored)
        self.vacio.setMinimumSize(1, 1)
        self.pila = QStackedWidget()
        self.pila.addWidget(self.t)
        self.pila.addWidget(self.vacio)
        self.pila.setCurrentWidget(self.vacio)
        self.tarjeta_lista.capa.addWidget(self.pila, 1)
        self.capa.addWidget(self.tarjeta_lista, 1)

        self.terminar_capa()
        self._kpis()
        self._historial()
        self._heroe()

        self.b_analizar.clicked.connect(self.analizar)
        self.b_limpiar.clicked.connect(self.limpiar)
        aviso_automatico.cambiado.connect(self._frecuencia_leida)
        self._cargar()

    # ------------------------------------------------------------ estado de la pagina
    def ocupado(self, texto: str) -> None:
        """Solo el texto: el avance real lo muestra el botón redondo (sin barra que gira sola)."""
        self.estado.setText(texto)
        self.avance.hide()

    def _cargar(self):
        """La lista (unos 190 glob) y la tarea programada (schtasks) se leen en segundo plano,
        para que la ventana no espere por ellas al abrir."""
        self.fase = "cargando"
        self.b_analizar.setEnabled(False)
        self.b_winapp2.setEnabled(False)
        self.vacio.poner("Cargando la lista…", "", "")
        self.pila.setCurrentWidget(self.vacio)
        self._heroe()
        self.ocupado("Cargando la lista…")

        def fin(cats):
            self.categorias = cats
            self.fase = "listo"
            self._llenar()
            self._pedir_iconos()
            self._kpis()
            self.b_analizar.setEnabled(True)
            self.b_winapp2.setEnabled(True)
            self._heroe()
            if self.estado.text() == "Cargando la lista…":    # no pisar «Guardando…» si ya empezó
                self.libre()

        def fallo(t):
            self.fase = "error"
            self.b_winapp2.setEnabled(True)
            self.vacio.poner("No se pudo cargar la lista", "", "Reintentar")
            self.pila.setCurrentWidget(self.vacio)
            self._heroe()
            self._fallo(t)
            self.b_analizar.setEnabled(False)       # sin lista no hay nada que analizar

        en_fondo(lambda _: limpieza.todas(), fin, fallo)
        if not getattr(self, "_auto_pedida", False):     # la tarea solo se lee una vez
            self._auto_pedida = True
            en_fondo(lambda _: programada.frecuencia(), self._frecuencia_leida,
                     lambda _: self.b_auto.setEnabled(True))

    def _frecuencia_leida(self, frec: str):
        self.frec_auto = frec
        self.l_auto.setText(texto_automatico(frec) + " ·")
        self.b_auto.setEnabled(True)

    def _cambiar_auto(self):
        """El mismo diálogo que la ficha Automático del Panel (dialogos.cambiar_automatico)."""
        if self.frec_auto is None:
            return

        def fin(texto):
            self.b_auto.setEnabled(True)
            self.libre(texto)

        def fallo(texto):
            self.b_auto.setEnabled(True)
            self.mostrar_fallo(texto)

        self.b_auto.setEnabled(False)
        if cambiar_automatico(self, self.frec_auto, fin, fallo):
            self.ocupado("Guardando el mantenimiento automático…")
        else:
            self.b_auto.setEnabled(True)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._acomodar_alto()

    def eventFilter(self, obj, e):
        if obj is self.parentWidget() and e.type() == QEvent.Resize:
            self._acomodar_alto()
        return super().eventFilter(obj, e)

    def _acomodar_alto(self):
        """En ventanas bajas la tarjeta de arriba se compacta para dejarle sitio a la lista. Se mira
        el alto de lo que se ve (el visor), no el de la página, que crece hasta su mínimo."""
        padre = self.parentWidget()
        if padre is not None and not getattr(self, "_mirando_padre", False):
            self._mirando_padre = True
            padre.installEventFilter(self)
        bajo = (padre.height() if padre is not None else self.height()) < 700
        if bajo == self._bajo:
            return
        self._bajo = bajo
        self.heroe.relleno(14 if bajo else 24)
        self.b_analizar.poner_tam(80 if bajo else 96)
        self._fuente_cifra()
        self.cifra.layout().setSpacing(2 if bajo else 6)
        self.capa.setSpacing(6 if bajo else 12)
        self.capa.setContentsMargins(24, 2 if bajo else 6, 24, 8 if bajo else 16)
        self.cabecera.layout().setContentsMargins(tema.SOMBRA_MARGEN[0], 2 if bajo else 6,
                                                  tema.SOMBRA_MARGEN[2], 2 if bajo else 6)
        self.cab_lista.setContentsMargins(14, 6 if bajo else 12, 10, 0 if bajo else 4)
        self.vacio.poner_mascota(56 if bajo else 88)
        self.vacio.layout().setContentsMargins(24, 4 if bajo else 24, 24, 4 if bajo else 24)

    def _fuente_cifra(self):
        """Cifra grande para numeros; una frase (antes de analizar, sin lista) va mas chica."""
        bajo = bool(self._bajo)
        if self._frase:
            tam = tema.T_CIFRA_S if bajo else tema.T_CIFRA_M
        else:
            tam = tema.T_CIFRA_L if bajo else tema.T_CIFRA_XL
        self.cifra.valor.setFont(tema.fuente(tam, 600, -1.5 if tam >= 40 else -0.5))

    def _poner_cifra(self, valor: str, texto: str, color: str, frase: bool = False):
        if frase != self._frase:
            self._frase = frase
            self._fuente_cifra()
        self.cifra.poner(valor, texto, color)

    def _heroe(self):
        """La cifra de arriba cuenta lo que importa en cada momento."""
        apagado = tema.APAGADO
        if self.fase == "cargando":
            self._poner_cifra("…", "", apagado)
        elif self.fase == "error":
            self._poner_cifra("No se pudo cargar la lista", "", apagado, frase=True)
        elif self.fase == "analizando":
            self._poner_cifra(_tam(self._por_limpiar()),
                             f"Analizando: {self.actual}…" if self.actual else "Analizando…", "")
        elif self.fase == "limpiando":
            self._poner_cifra(_tam(self.liberado or 0),
                             f"Limpiando: {self.actual}…" if self.actual else "Limpiando…", "")
        elif self.liberado is not None:
            self._poner_cifra(_tam(self.liberado),
                              "Espacio liberado" if self.liberado else "No se liberó espacio",
                              tema.VERDE)
        elif not self.analisis:
            self._poner_cifra(ANTES_DE_ANALIZAR, self._ultima_limpieza(), "", frase=True)
        else:
            total = self._por_limpiar()
            encontrado = sum(a.bytes for a in self.analisis.values())
            if encontrado == 0:
                self._poner_cifra("Nada que limpiar", "", tema.VERDE)
            elif total == 0:
                self._poner_cifra(_tam(0), f"Nada marcado · {_tam(encontrado)} en total", "")
            else:
                extra = (f" · {_tam(encontrado)} en total" if encontrado - total >= MB else "")
                self._poner_cifra(_tam(total), "Por liberar" + extra, "")

    def _ultima_limpieza(self) -> str:
        """El último resultado guardado (historial.jsonl, lectura local)."""
        try:
            rs = historial.registros()
        except Exception:      # noqa: BLE001
            rs = []
        return texto_ultima_limpieza(len(rs), rs[0].fecha if rs else "", rs[0].liberado if rs else 0)

    # ------------------------------------------------------------
    def _llenar(self):
        self.t.blockSignals(True)
        self.t.clearSpans()
        self.t.setRowCount(0)
        self.fila_de.clear()
        grupo = None
        marcas = historial.marcas()
        for i, c in enumerate(self.categorias):
            if c.grupo != grupo:
                grupo = c.grupo
                f = self.t.rowCount()
                self.t.insertRow(f)
                cab = celda(TITULOS.get(grupo, grupo))
                cab.setFlags(Qt.ItemIsEnabled)
                cab.setForeground(QColor(tema.SUAVE))
                cab.setBackground(QColor(tema.SUPERFICIE_SUAVE))
                cab.setFont(tema.fuente(tema.T_CAPTION, 600))
                self.t.setItem(f, COL_NOMBRE, cab)
                self.t.setSpan(f, 0, 1, 4)
                self.t.setRowHeight(f, 36)
            f = self.t.rowCount()
            self.t.insertRow(f)
            self.fila_de[i] = f
            puede = self.admin or not c.requiere_admin
            # lo que lleva advertencia y no se recuerda (Windows.old…) siempre empieza desmarcado
            marcada = marcas.get(c.clave, c.marcada) if c.recordar_marca else c.marcada
            it = celda(c.nombre, tooltip=c.descripcion, check=marcada and puede)
            if not puede:
                it.setFlags(Qt.NoItemFlags)
                it.setToolTip(c.descripcion + "\n\nPara limpiar esto, abre NightkeeperPC como "
                              "administrador.")
            if con_icono(c):
                # la inicial ya; el icono real cuando se lee (o al momento si ya está en caché)
                iconos_app.pedir(it, self.iconos.get(c.clave), nombre_programa(c), TAM_ICONO)
            self.t.setItem(f, COL_NOMBRE, it)
            for col in (COL_TAM, COL_ELEM, COL_RES):
                self.t.setItem(f, col, celda("—" if col != COL_RES else "", derecha=col != COL_RES,
                                             color=tema.APAGADO if col != COL_RES else ""))
        self.t.blockSignals(False)
        if self.categorias:
            self.pila.setCurrentWidget(self.t)
        elif self.fase == "listo":
            self.vacio.poner("Nada que limpiar", "", "")
            self.pila.setCurrentWidget(self.vacio)

    def _pedir_iconos(self):
        """Busca en otro hilo dónde está cada programa y luego pide sus iconos (también en otro
        hilo): la lista ya se ve y los iconos llegan solos."""
        cats = [c for c in self.categorias if con_icono(c) and c.clave not in self.iconos]
        if not cats:
            return

        def fin(nuevos):
            self.iconos.update(nuevos)
            for i, f in self.fila_de.items():
                c = self.categorias[i] if i < len(self.categorias) else None
                it = self.t.item(f, COL_NOMBRE)
                if c is not None and it is not None and nuevos.get(c.clave):
                    iconos_app.pedir(it, nuevos[c.clave], nombre_programa(c), TAM_ICONO)

        en_fondo(lambda _: resolver_iconos(cats), fin, lambda _t: None)

    def _ordenar_por_tamano(self):
        """Dentro de cada grupo, lo más grande arriba. Las filas de grupo no se mueven: solo se
        reparten las filas de cada grupo en otro orden (con sus marcas, textos y colores)."""
        grupos: dict[str, list[int]] = {}
        for i in sorted(self.fila_de):
            grupos.setdefault(self.categorias[i].grupo, []).append(i)

        def peso(i: int) -> int:
            a = self.analisis.get(self.categorias[i].clave)
            return a.bytes if a is not None else -1

        self.t.blockSignals(True)
        nuevas: dict[int, int] = {}
        for indices in grupos.values():
            filas = sorted(self.fila_de[i] for i in indices)
            orden = sorted(indices, key=lambda i: (-peso(i), i))
            items = {i: [self.t.takeItem(self.fila_de[i], col) for col in range(4)] for i in indices}
            for fila, i in zip(filas, orden):
                for col, it in enumerate(items[i]):
                    self.t.setItem(fila, col, it)
                nuevas[i] = fila
        self.fila_de = nuevas
        self.t.blockSignals(False)
        self.t.viewport().update()

    def _winapp2(self):
        version = limpiadores.info_winapp2()
        texto = ("Se descargará una lista comunitaria (unos 2 MB) con dónde guardan sus "
                 "temporales miles de programas.\n\nSolo aparecen los programas instalados en "
                 "esta PC, siempre desmarcados. Solo se borran archivos, nunca el registro, y las "
                 "carpetas del sistema o personales se descartan.\n\n"
                 "Fuente: winapp2.ini (CC BY-SA 4.0, github.com/MoscaDotTo/Winapp2).")
        if version:
            texto = (f"Ya tienes la lista de programas (winapp2.ini, versión {version}). "
                     "¿Descargar la más reciente?")
        if not preguntar(self, "Más programas", texto, si="Descargar"):
            return
        self._bloquear(True)
        self.b_winapp2.setEnabled(False)
        self.b_analizar.poner("Bajando", "", trabajando=True)
        self.ocupado("Descargando la lista de programas…")

        def trabajo(_avisar):
            n, v = limpiadores.bajar_winapp2()
            return n, v, limpieza.todas()

        def fin(res):
            n, v, cats = res
            self.categorias = cats
            self.analisis.clear()
            self.mayor = 0
            self.liberado = None
            self.fase = "listo"
            self._llenar()
            self._pedir_iconos()
            self._kpis()
            self.b_analizar.poner("Analizar", "", trabajando=False)
            self._bloquear(False)
            self.b_winapp2.setEnabled(True)
            self._heroe()
            aplican = sum(c.grupo == limpiadores.GRUPO for c in cats)
            self.libre(f"Lista de programas actualizada (versión {v}): {aplican} de {n:,} "
                       "están en esta PC.".replace(",", " "))

        def fallo(t):
            self.b_winapp2.setEnabled(True)
            self._fallo(t)

        en_fondo(trabajo, fin, fallo)

    def _marcadas(self) -> list[int]:
        return [i for i, f in self.fila_de.items()
                if self.t.item(f, COL_NOMBRE).checkState() == Qt.Checked]

    def _por_limpiar(self) -> int:
        return sum(self.analisis[self.categorias[i].clave].bytes for i in self._marcadas()
                   if self.categorias[i].clave in self.analisis)

    def _historial(self):
        """Lo liberado con NightkeeperPC desde siempre (lectura local de historial.json)."""
        try:
            total, veces, cuando = historial.resumen()
        except Exception:      # noqa: BLE001
            total, veces, cuando = 0, 0, ""
        ayuda = (f"{veces} limpieza{'s' if veces != 1 else ''}"
                 + (f" · última: {fecha(cuando)}" if cuando else "") if veces else "Sin limpiezas registradas")
        self.cabecera.dato("historial", _tam(total) if veces else "—",
                           "Liberado en total", color="", tooltip=ayuda)

    def _kpis(self):
        marcadas = len(self._marcadas())
        posibles = sum(1 for i, c in enumerate(self.categorias)
                       if i in self.fila_de and (self.admin or not c.requiere_admin))
        self.l_marcadas.setText(f"{marcadas} de {posibles} marcadas" if posibles else "")
        self.l_marcadas.setToolTip("Solo se borra lo marcado.")
        if self.fase not in ("analizando", "limpiando"):
            self._heroe()

    def _recalcular_mayor(self):
        self.mayor = max((a.bytes for a in self.analisis.values()), default=0)
        self.t.viewport().update()

    def _sumar(self):
        if self.analisis and self.fase == "listo":
            self.liberado = None        # cambiaste las marcas: arriba vuelve a contar lo marcado
        self._kpis()
        if not self.analisis:
            return
        self.b_limpiar.setEnabled(self._por_limpiar() > 0 or any(
            self.analisis.get(self.categorias[i].clave, limpieza.Analisis()).elementos
            for i in self._marcadas()))

    def _bloquear(self, si: bool):
        self.b_analizar.setEnabled(not si)
        self.b_limpiar.setEnabled(not si and bool(self.analisis))
        self.t.setEnabled(not si)

    def analizar(self):
        self._bloquear(True)
        self.mayor = 0
        self.liberado = None
        self.fase = "analizando"
        self.actual = ""
        cats = list(enumerate(self.categorias))
        self.hechos = 0
        self.cuantos = sum(1 for _, c in cats if self.admin or not c.requiere_admin)
        self.b_analizar.poner("Analizando", "", trabajando=True)
        self.b_analizar.progreso(0)
        self._heroe()
        self.ocupado("Analizando…")

        def trabajo(avisar):
            for i, c in cats:
                if not self.admin and c.requiere_admin:
                    continue
                avisar(("analizando", i, None))
                a = c.analizar()
                ab = c.abiertos()
                if ab:
                    a.aviso = f"Cierra {', '.join(ab)} para poder limpiar."
                avisar(("listo", i, a))

        en_fondo(trabajo, lambda _: self._fin_analisis(), self._fallo, self._avance_analisis)

    def _avance_analisis(self, dato):
        fase, i, a = dato
        if fase == "analizando":
            self.actual = self.categorias[i].nombre
            self.estado.setText(f"Analizando: {self.categorias[i].nombre}…")
            self._heroe()
            return
        self.analisis[self.categorias[i].clave] = a
        self.mayor = max(self.mayor, a.bytes)
        self.hechos += 1
        self.b_analizar.progreso(self.hechos / max(1, self.cuantos))
        i = self.fila_de[i]
        # sin señales: si no, cada cambio de texto volveria a activar «Limpiar» a medio analisis
        # y guardaria las marcas varias veces por fila
        self.t.blockSignals(True)
        tam = self.t.item(i, COL_TAM)
        tam.setText(_tam(a.bytes))
        tam.setData(BYTES, a.bytes)
        tam.setForeground(QColor(_color_tamano(a.bytes)))
        if a.bytes >= GB:
            tam.setFont(tema.fuente(tema.T_CUERPO, 600))
        self.t.viewport().update()
        elem = self.t.item(i, COL_ELEM)
        elem.setText(f"{a.elementos:,}".replace(",", " "))
        elem.setForeground(QColor(tema.SECUNDARIO))
        self.t.item(i, COL_RES).setText(a.aviso)
        self.t.item(i, COL_RES).setToolTip(a.aviso)     # por si no cabe completo
        self.t.item(i, COL_RES).setForeground(QColor(tema.AMBAR))
        self.t.blockSignals(False)
        self._kpis()
        self._heroe()

    def _fin_analisis(self):
        self.fase = "listo"
        self.actual = ""
        self.b_analizar.poner("Analizar", "", trabajando=False)
        self._ordenar_por_tamano()
        self.libre("Análisis terminado.")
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
            texto = (f"Se borrará:\n\n{nombres}\n\nAvisos:\n\n"
                     + "\n\n".join(f"•  {c.nombre}: {c.advertencia}" for c in avisos)
                     + "\n\nSe borra sin pasar por la Papelera: no se puede deshacer.")
            if not preguntar(self, "Limpiar", texto, si="Borrar", peligro=True):
                return
        elif not preguntar(self, "Limpiar", f"Se borrará:\n\n{nombres}",
                           si="Limpiar"):
            return
        self._bloquear(True)
        self.fase = "limpiando"
        self.liberado = 0
        self.actual = ""
        self.hechos, self.cuantos = 0, len(filas)
        self.b_analizar.poner("Limpiando", "", trabajando=True)
        self.b_analizar.progreso(0)
        self._heroe()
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
            self.actual = self.categorias[i].nombre
            self.estado.setText(f"Limpiando: {self.categorias[i].nombre}…")
            self._heroe()
            return
        texto = f"{_tam(r.liberado)} liberados"
        if r.en_uso:
            texto += f" · {r.en_uso} en uso, omitidos"
        if r.aviso and not r.liberado:
            texto = r.aviso
        self.liberado = (self.liberado or 0) + r.liberado
        self.hechos += 1
        self.b_analizar.progreso(self.hechos / max(1, self.cuantos))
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
        tam.setForeground(QColor(tema.APAGADO))
        tam.setFont(tema.fuente(tema.T_CUERPO))
        self.t.item(i, COL_ELEM).setText("—")
        self.t.item(i, COL_ELEM).setForeground(QColor(tema.APAGADO))
        self.t.blockSignals(False)
        self.t.viewport().update()
        self._kpis()
        self._heroe()

    def _fin_limpieza(self, total):
        self.fase = "listo"
        self.actual = ""
        self.liberado = total
        self.b_analizar.poner("Analizar", "", trabajando=False)
        self.libre(f"Limpieza terminada: {_tam(total)} liberados.")
        self._bloquear(False)
        self.b_limpiar.setEnabled(False)
        self._recalcular_mayor()
        self._historial()
        self._kpis()

    def _fallo(self, texto):
        if self.fase in ("analizando", "limpiando"):
            self.fase = "listo"
        self.actual = ""
        self.b_analizar.poner("Analizar", "", trabajando=False)
        self._bloquear(False)
        self._heroe()
        self.mostrar_fallo(texto)
