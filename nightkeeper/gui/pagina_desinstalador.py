from __future__ import annotations

import math
import os

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QDialog, QFileDialog, QFrame,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMenu, QMessageBox,
                               QSizePolicy, QStackedWidget, QStyledItemDelegate, QVBoxLayout)

from ..core import desinstalador as des
from ..core import monitor, perfil, rastreo, sistema
from ..core import rendimiento as ren
from . import iconos_app, tema
from .comunes import (ORDEN, Cabecera, Cifra, EstadoVacio, Pagina, Tarjeta, boton, celda, chip,
                      en_fondo, fecha, informar, preguntar, sin_marco, tabla)

SECCION = "desinstalador"
GRANDE = 1024 ** 3          # desde 1 GB el tamano va en negrita y la rayita en el acento pleno
BAJO = 700                  # con un visor mas bajo que esto la pagina se compacta
TITULO = "Programas"
MAS_LARGO, MAS_CORTO = "Más opciones ▾", "Más ▾"
RELEER = "Volver a leer"
RESTOS_SIN_DESINSTALAR = "Buscar restos sin desinstalar"
AVISAR_NUEVOS = "Avisar al instalar un programa nuevo"
AYUDA_AVISAR = ("Avisa junto al reloj cuando aparece un programa nuevo en la PC. Con esta opción, "
                "NightkeeperPC sigue abierto junto al reloj al cerrar la ventana.")


ICONO = 20                  # icono de cada fila, del alto de la letra con aire (la fila sigue en 44)
ICONO_FICHA = 40            # el de la ficha del programa, mas grande
TIPOS_CON_ICONO = ("carpeta", "archivo", "acceso")     # restos que tienen icono propio en Windows


def _pedir_icono(gen, item, fuente, nombre: str, tam: int = ICONO) -> None:
    """Pide el icono para `item` sin bloquear. `gen()` es la vuelta de llenado vigente: si la tabla
    se volvio a llenar antes de que llegue el icono, el item viejo ya no existe y no se toca."""
    vuelta = gen()

    def poner(ico, it=item):
        if gen() == vuelta:
            it.setIcon(ico)

    iconos_app.pedir(poner, fuente, nombre, tam)


def _acepta_icono(funcion) -> bool:
    """True si `funcion` recibe `icono=` (comunes.informar lo recibira; mientras, sin icono)."""
    import inspect
    try:
        params = inspect.signature(funcion).parameters.values()
    except (TypeError, ValueError):
        return False
    return any(x.name == "icono" or x.kind == x.VAR_KEYWORD for x in params)


def _tam(n: int) -> str:
    """Tamaño legible con coma decimal, como se escribe en español («8,3 GB»)."""
    return sistema.tamano_legible(n).replace(".", ",")


class _BarraTamano(QStyledItemDelegate):
    """Pinta debajo del tamano una rayita del acento proporcional a lo que ocupa el programa."""

    def __init__(self, padre=None):
        super().__init__(padre)
        self.maximo = 1

    def paint(self, painter, option, index):
        super().paint(painter, option, index)
        valor = index.data(ORDEN)
        if not isinstance(valor, (int, float)) or valor <= 0 or self.maximo <= 0:
            return
        parte = max(0.04, math.sqrt(min(valor / self.maximo, 1.0)))   # raiz: los chicos tambien se ven
        r = option.rect.adjusted(10, 0, -10, 0)
        r.setLeft(max(r.left(), r.right() - 96))          # rayita corta, pegada a la derecha
        ancho = r.width() * parte
        barra = QRectF(r.right() - ancho, r.bottom() - 9, ancho, 3)
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(tema.HUNDIDO))
        painter.drawRoundedRect(QRectF(r.left(), barra.top(), r.width(), 3), 1.5, 1.5)
        painter.setBrush(tema.con_alfa(tema.ACENTO, 1.0 if valor >= GRANDE else 0.45))
        painter.drawRoundedRect(barra, 1.5, 1.5)
        painter.restore()


def _titulo_derecha(t, columna: int):
    """Alinea a la derecha el titulo de una columna de numeros, igual que sus valores."""
    item = t.horizontalHeaderItem(columna)
    if item is not None:
        item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)


def _negrita(item):
    f = QFont(item.font())
    f.setWeight(QFont.DemiBold)
    item.setFont(f)


def _sin_marco(t):
    """La tabla va dentro de una Tarjeta blanca: sin su propio filo ni esquinas."""
    t.setObjectName("tablaEnTarjeta")
    sin_marco(t)


TIPOS_RESTO = {"carpeta": "Carpeta", "archivo": "Archivo", "registro": "Clave del registro", "acceso": "Acceso directo",
               "valor": "Valor del registro", "servicio": "Servicio", "tarea": "Tarea programada",
               "firewall": "Permiso de red"}
AYUDA_TIPO = {"registro": "Clave del registro de Windows, donde los programas guardan sus ajustes",
              "valor": "Valor del registro de Windows, donde los programas guardan sus ajustes",
              "servicio": "Servicio: programa que corre en segundo plano, sin ventana",
              "tarea": "Tarea programada: algo que Windows abre solo a cierta hora o al encender",
              "firewall": "Regla del firewall: permiso del programa para usar internet o la red",
              "acceso": "Acceso directo del escritorio o del menú Inicio"}
ORDEN_TIPO = {"servicio": 0, "tarea": 1, "carpeta": 2, "archivo": 2, "acceso": 3, "registro": 4, "valor": 5,
              "firewall": 6}


class DialogoRestos(QDialog):
    """Lista de restos con casillas. Devuelve los marcados en `self.elegidos`.

    marcar: True/False marca o desmarca todo; None usa lo que sugiere cada resto.
    fuentes: nombre del programa en minusculas -> de donde sacar su icono (Programa.fuentes_icono).
    Los que no esten (ya desinstalados) llevan el mosaico con su inicial."""

    def __init__(self, padre, titulo: str, nota: str, restos: list[des.Resto],
                 marcar: bool | None = None, aceptar: str = "Borrar lo marcado",
                 rechazar: str = "Cancelar", peligro: bool = True, nombre: str | None = None,
                 conservar: bool = False, fuentes: dict[str, tuple] | None = None):
        super().__init__(padre)
        fuentes = fuentes or {}
        # al cerrar, los iconos que sigan en camino ya no se ponen (la tabla se va con el dialogo)
        self._vuelta = [0]
        gen = lambda v=self._vuelta: v[0]          # noqa: E731
        self.finished.connect(lambda *_: self._vuelta.__setitem__(0, self._vuelta[0] + 1))
        self.setWindowTitle(titulo)
        self.resize(1180, 640)
        self.restos = sorted(restos, key=lambda r: (r.programa.lower(), ORDEN_TIPO.get(r.tipo, 9)))
        self.elegidos: list[des.Resto] = []
        capa = QVBoxLayout(self)
        capa.setContentsMargins(20, 18, 20, 16)
        capa.setSpacing(12)
        # cabecera igual que la de la pagina: basura para restos, escudo para la bitacora
        self.cabecera = Cabecera(titulo, nota, SECCION, "basura" if peligro else "escudo")
        capa.addWidget(self.cabecera)
        self._etiqueta_peso = "se liberan" if peligro else "en disco"
        self.nombre = None
        if nombre is not None:
            fila = QHBoxLayout()
            fila.setContentsMargins(8, 0, 8, 0)
            fila.addWidget(QLabel("Nombre del programa:"))
            self.nombre = QLineEdit(nombre)
            fila.addWidget(self.nombre, 1)
            capa.addLayout(fila)

        varios = len({r.programa for r in self.restos}) > 1
        columnas = (["Programa"] if varios else []) + ["Tipo", "Qué es", "Tamaño", "Confianza", "Por qué"]
        self.t = tabla(columnas, estirar=columnas.index("Qué es"))
        self.t.setIconSize(QSize(ICONO, ICONO))
        self.t.setRowCount(len(self.restos))
        self.col_check = 0
        anterior = None
        for i, r in enumerate(self.restos):
            c = 0
            marcado = r.marcado if marcar is None else marcar
            if varios:
                # la primera fila de cada programa va en negrita, como encabezado del grupo
                nuevo = r.programa.lower() != anterior
                anterior = r.programa.lower()
                prog = celda(r.programa, check=marcado, tooltip=r.programa,
                             color="" if nuevo else tema.SECUNDARIO)
                if nuevo:
                    _negrita(prog)
                    # el icono solo en la cabeza del grupo: marca donde empieza cada programa
                    _pedir_icono(gen, prog, fuentes.get(r.programa.lower()), r.programa)
                self.t.setItem(i, c, prog)
                c += 1
            tipo = celda(TIPOS_RESTO.get(r.tipo, r.tipo), check=None if varios else marcado,
                         tooltip=AYUDA_TIPO.get(r.tipo, ""))
            self.t.setItem(i, c, tipo)
            que = celda(r.texto, tooltip=r.texto)
            if r.tipo in TIPOS_CON_ICONO and r.ruta:
                # carpetas, archivos y accesos directos: el mismo icono que en el Explorador
                _pedir_icono(gen, que, r.ruta, os.path.basename(r.ruta.rstrip("\\/")) or r.ruta)
            self.t.setItem(i, c + 1, que)
            self.t.setItem(i, c + 2, celda(_tam(r.tamano) if r.tamano else "—",
                                           orden=r.tamano, derecha=True))
            self.t.setItem(i, c + 3, celda(r.texto_confianza, orden=-r.confianza, color=(
                tema.ROJO, tema.AMBAR, tema.VERDE, tema.VERDE)[r.confianza],
                tooltip="Qué tan seguro es que sea de este programa. Se marca solo de «Alta» para arriba."))
            self.t.setItem(i, c + 4, celda(r.motivo, tooltip=r.motivo))
        _titulo_derecha(self.t, columnas.index("Tamaño"))
        cab = self.t.horizontalHeader()
        ultima = len(columnas) - 1
        cab.setSectionResizeMode(ultima, QHeaderView.Interactive)
        cab.resizeSection(ultima, 300)
        if varios:
            cab.setSectionResizeMode(0, QHeaderView.Interactive)
            cab.resizeSection(0, 170)
        _sin_marco(self.t)
        caja = Tarjeta(relleno=4)
        caja.capa.addWidget(self.t)
        capa.addWidget(caja, 1)

        self.cuenta = QLabel("")
        self.cuenta.setObjectName("tenue")
        botones = QHBoxLayout()
        botones.setContentsMargins(8, 0, 8, 0)
        todo, nada = boton("Marcar todo", fantasma=True), boton("Desmarcar todo", fantasma=True)
        todo.clicked.connect(lambda: self._marcar(True))
        nada.clicked.connect(lambda: self._marcar(False))
        cancelar = boton(rechazar)
        borrar = boton(aceptar, peligro=peligro, principal=not peligro)
        cancelar.clicked.connect(self.reject)
        borrar.clicked.connect(self._aceptar)
        botones.addWidget(todo)
        botones.addWidget(nada)
        botones.addSpacing(8)
        botones.addWidget(self.cuenta, 1)
        if conservar:
            b_cons = boton("Conservar los desmarcados")
            b_cons.setToolTip("Lo desmarcado no se vuelve a proponer.\n"
                              "Se puede recuperar en Herramientas.")
            b_cons.clicked.connect(self._conservar)
            botones.addWidget(b_cons)
        botones.addWidget(cancelar)
        botones.addWidget(borrar)
        capa.addLayout(botones)
        self.t.itemChanged.connect(lambda *_: self._contar())
        self._contar()

    def _marcados(self) -> list[des.Resto]:
        return [r for i, r in enumerate(self.restos)
                if self.t.item(i, self.col_check).checkState() == Qt.Checked]

    def _contar(self):
        marcados = self._marcados()
        self.cuenta.setText("")         # la cuenta ya va en la cabecera
        peso = sum(r.tamano or 0 for r in marcados)
        self.cabecera.dato("marcados", f"{len(marcados)}/{len(self.restos)}", "marcados")
        self.cabecera.dato("peso", _tam(peso) if peso else "—", self._etiqueta_peso,
                           tooltip="Tamaño en disco de lo marcado")

    def _marcar(self, si: bool):
        for i in range(self.t.rowCount()):
            self.t.item(i, self.col_check).setCheckState(Qt.Checked if si else Qt.Unchecked)

    def _conservar(self):
        from ..core import historial
        marcados = {id(r) for r in self._marcados()}
        resto = [r for r in self.restos if id(r) not in marcados]
        historial.conservar([(des.clave_resto(r), f"{TIPOS_RESTO.get(r.tipo, r.tipo)}: {r.texto}",
                              "Restos de programas desinstalados") for r in resto])
        for i in reversed(range(len(self.restos))):
            if id(self.restos[i]) not in marcados:
                self.t.removeRow(i)
                del self.restos[i]
        self._contar()
        # despues de recontar, para que el aviso no se borre al instante
        self.cuenta.setText(f"{len(resto)} conservados")

    def _aceptar(self):
        self.elegidos = self._marcados()
        if self.elegidos:
            self.accept()


class _Dato(QFrame):
    """Dato chico de la tarjeta de arriba: valor semibold de 22 px y una linea que lo explica."""

    def __init__(self):
        super().__init__()
        c = QVBoxLayout(self)
        c.setContentsMargins(0, 0, 0, 0)
        c.setSpacing(0)
        self.valor = QLabel("—")
        self.valor.setFont(tema.fuente(tema.T_CIFRA_S, 600, -0.5))
        self.texto = QLabel("")
        self.texto.setObjectName("caption")
        for l in (self.valor, self.texto):
            l.setMinimumWidth(10)
            l.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        c.addWidget(self.valor)
        c.addWidget(self.texto)
        self._completo = ""

    def poner(self, valor: str, texto: str, color: str = "", tooltip: str = ""):
        self.valor.setText(valor)
        self.valor.setStyleSheet(f"color: {color};" if color else "")
        self._completo = texto
        self._recortar()
        self.setToolTip(tooltip)

    def _recortar(self):
        fm = self.texto.fontMetrics()
        self.texto.setText(fm.elidedText(self._completo, Qt.ElideRight, max(20, self.width())))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._recortar()


def _icono_lupa():
    from . import efectos
    return efectos.icono("lupa", tema.SECUNDARIO, 16)


def _raya() -> QFrame:
    r = QFrame()
    r.setObjectName("separadorDato")
    r.setFixedWidth(1)
    r.setFixedHeight(44)
    return r


def leer_vigilar() -> bool:
    """Lo guardado de «Avisar al instalar un programa nuevo» (encendido si no hay nada)."""
    try:
        return bool(ren.cargar_config().get("vigilar", True))
    except Exception:      # noqa: BLE001 - un archivo roto no debe impedir abrir la pagina
        return True


def guardar_vigilar(si: bool) -> None:
    """Guarda «Avisar al instalar un programa nuevo» en la misma configuracion de siempre
    (perfiles.json, clave «vigilar»), sin tocar lo demas."""
    cfg = ren.cargar_config()
    cfg["vigilar"] = bool(si)
    ren.guardar_config(cfg)


class PaginaDesinstalador(Pagina):
    # «Avisar al instalar un programa nuevo» cambio (ya guardado)
    vigilar_cambiado = Signal(bool)

    def __init__(self):
        super().__init__(TITULO, "", seccion=SECCION)
        self.cabecera.subtitulo.hide()
        self.programas: list[des.Programa] = []
        self.apps: list[des.Programa] = []
        self.con_bitacora: set[str] = set()
        self.cargado = False
        self._leido = False
        self._fallo_lectura = False
        self._bajo = None
        self._estrecha = None
        self._restos_vistos = 0
        self._restos_info = None      # (cuantos, etiqueta, tooltip) del ultimo rastreo

        # ---- arriba: la cifra protagonista (lo que ocupan tus programas) y las herramientas
        self.resumen_tarjeta = Tarjeta(relleno=20)
        fila = QHBoxLayout()
        fila.setSpacing(24)
        self.cifra = Cifra("…", "Leyendo programas", tam=tema.T_CIFRA_L)
        self.cifra.texto.setObjectName("caption")
        self.cifra.texto.setWordWrap(False)
        fila.addWidget(self.cifra)
        self._rayas = [_raya(), _raya()]
        self.d_mayor, self.d_extra = _Dato(), _Dato()
        fila.addWidget(self._rayas[0], 0, Qt.AlignVCenter)
        fila.addWidget(self.d_mayor, 1, Qt.AlignVCenter)
        fila.addWidget(self._rayas[1], 0, Qt.AlignVCenter)
        fila.addWidget(self.d_extra, 1, Qt.AlignVCenter)
        # lo que se usa poco va junto en un menu, para no competir con «Desinstalar»
        self.b_mas = boton(MAS_LARGO)
        self.b_mas.setToolTip("Instalar vigilando, buscar restos y avisos de programas nuevos")
        self.menu_mas = QMenu(self.b_mas)
        self.menu_mas.setToolTipsVisible(True)
        self.a_monitor = self.menu_mas.addAction("Instalar y vigilar…", self.monitorear)
        self.a_monitor.setToolTip("Abre un instalador y anota todo lo que agrega a la PC, para "
                                  "quitar el programa completo cuando lo desinstales")
        # antes era un boton junto a «Desinstalar»: aqui (y en el clic derecho) no compite con el
        self.a_restos = self.menu_mas.addAction(RESTOS_SIN_DESINSTALAR, self.solo_restos)
        self.a_viejos = self.menu_mas.addAction("Buscar restos antiguos", self.restos_viejos)
        self.a_viejos.setToolTip("Carpetas, ajustes del registro y servicios que dejaron "
                                 "programas que ya desinstalaste")
        self.menu_mas.addSeparator()
        # antes estaba en Rendimiento; misma opcion guardada («vigilar» en perfiles.json)
        self.a_avisar = self.menu_mas.addAction(AVISAR_NUEVOS)
        self.a_avisar.setCheckable(True)
        self.a_avisar.setChecked(leer_vigilar())
        self.a_avisar.setToolTip(AYUDA_AVISAR)
        self.a_avisar.toggled.connect(self._cambiar_vigilar)
        self.ch_vigilar = self.a_avisar      # mismo nombre que tenia en Rendimiento (isChecked)
        self.b_mas.clicked.connect(self.abrir_mas)
        fila.addStretch(0)            # sin datos chicos, el boton no se estira
        fila.addWidget(self.b_mas, 0, Qt.AlignVCenter)
        self.resumen_tarjeta.capa.addLayout(fila)
        self._fila_resumen = fila
        self.capa.addWidget(self.resumen_tarjeta)

        # aviso mientras el monitor espera a que termine una instalacion
        self.banda = Tarjeta(relleno=14, tinte=tema.ACENTO_TINTE, radio=16)
        bl = QHBoxLayout()
        bl.setSpacing(10)
        self.banda_texto = QLabel("")
        self.banda_texto.setWordWrap(True)
        self.b_termino = boton("Terminar", principal=True)
        self.b_cancelar_monitor = boton("Cancelar")
        bl.addWidget(self.banda_texto, 1)
        bl.addWidget(self.b_cancelar_monitor, 0, Qt.AlignVCenter)
        bl.addWidget(self.b_termino, 0, Qt.AlignVCenter)
        self.banda.capa.addLayout(bl)
        self.banda.hide()
        self.capa.addWidget(self.banda)
        self.foto_antes = None
        self.instalador = ""

        # ---- la lista, en su tarjeta: filtros arriba, tabla y acciones abajo
        self.lista_tarjeta = Tarjeta(relleno=14)
        self.lista_tarjeta.capa.setSpacing(10)
        barra = QHBoxLayout()
        barra.setSpacing(8)
        self.c_prog, self.c_apps = chip("Programas"), chip("Apps de la Tienda")
        self.c_prog.setChecked(True)
        grupo = QButtonGroup(self)
        grupo.addButton(self.c_prog)
        grupo.addButton(self.c_apps)
        self.buscar = QLineEdit()
        self.buscar.setPlaceholderText("Buscar por nombre o editor")
        self.buscar.setClearButtonEnabled(True)
        self.buscar.setMinimumWidth(150)
        self.buscar.addAction(_icono_lupa(), QLineEdit.LeadingPosition)
        self.b_actualizar = boton(RELEER, fantasma=True, icono="recargar")
        self.b_actualizar.setToolTip("Leer otra vez la lista de programas instalados")
        barra.addWidget(self.c_prog)
        barra.addWidget(self.c_apps)
        barra.addSpacing(4)
        barra.addWidget(self.buscar, 1)
        barra.addWidget(self.b_actualizar)
        self.lista_tarjeta.capa.addLayout(barra)
        self._barra = barra

        self.t = tabla(["Nombre", "Editor", "Tamaño", "Instalado", "Versión"], estirar=0)
        self.t.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.t.setSortingEnabled(True)
        self.t.setContextMenuPolicy(Qt.CustomContextMenu)
        self.t.setIconSize(QSize(ICONO, ICONO))      # icono junto al nombre; la fila sigue en 44 px
        self._vuelta = [0]                           # sube en cada _llenar (ver _pedir_icono)
        self.barra_tamano = _BarraTamano(self.t)
        self.t.setItemDelegateForColumn(2, self.barra_tamano)
        cab = self.t.horizontalHeader()
        cab.setSectionResizeMode(2, QHeaderView.Interactive)
        cab.resizeSection(2, 130)
        cab.setSectionResizeMode(1, QHeaderView.Interactive)     # el editor no le gana al nombre
        cab.resizeSection(1, 260)
        _titulo_derecha(self.t, 2)
        _sin_marco(self.t)
        self._editor_a_mano = False   # si el usuario ya arrastro la columna «Editor», no se toca
        self._ajustando = False
        cab.sectionResized.connect(self._columna_movida)

        # la tabla o, en su lugar, un estado vacio (leyendo, vacio, sin coincidencias, fallo)
        self.vacio = EstadoVacio("Leyendo programas…", "", mascota=72)
        self.vacio.accion.connect(self._accion_vacio)
        self.vista = QStackedWidget()
        self.vista.addWidget(self.t)
        self.vista.addWidget(self.vacio)
        self.vista.setCurrentWidget(self.vacio)
        self.lista_tarjeta.capa.addWidget(self.vista, 1)

        sep = QFrame()
        sep.setObjectName("separador")
        self.lista_tarjeta.capa.addWidget(sep)
        acciones = QHBoxLayout()
        acciones.setSpacing(8)
        self.resumen = QLabel("")
        self.resumen.setObjectName("tenue")
        self.resumen.setWordWrap(True)
        self.resumen.setMinimumWidth(10)
        self.resumen.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.b_desinstalar = boton("Desinstalar", principal=True)
        self.b_desinstalar.setToolTip("Abre el desinstalador del programa y después busca lo que "
                                      "dejó: carpetas, accesos directos, ajustes del registro, "
                                      "servicios, tareas programadas y permisos de red (firewall)."
                                      "\nCtrl+clic para elegir varios. Para buscar restos sin "
                                      "desinstalar: clic derecho o «Más opciones».")
        acciones.addWidget(self.resumen, 1)
        acciones.addWidget(self.b_desinstalar)
        self.lista_tarjeta.capa.addLayout(acciones)
        self.capa.addWidget(self.lista_tarjeta, 1)
        self.capa.setSpacing(4)        # las tarjetas ya dejan el margen de su sombra
        self.terminar_capa()
        self.estado.hide()

        self.c_prog.toggled.connect(lambda _: self._llenar())
        self.buscar.textChanged.connect(self._filtrar)
        self.b_actualizar.clicked.connect(self.cargar)
        self.b_desinstalar.clicked.connect(self.desinstalar)
        self.b_termino.clicked.connect(self.terminar_monitor)
        self.b_cancelar_monitor.clicked.connect(self.cancelar_monitor)
        # el doble clic solo muestra la ficha: desinstalar siempre pasa por el boton o el menu
        self.t.doubleClicked.connect(self.ver_detalles)
        self.t.customContextMenuRequested.connect(self._menu)
        self.t.itemSelectionChanged.connect(self._seleccion)
        self._datos_resumen()
        self._seleccion()

    # ------------------------------------------------------------ acomodo
    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._acomodar_alto()
        # en ventana angosta los botones de arriba usan textos cortos
        estrecha = self.width() < self._ancho_textos_largos()
        if estrecha != self._estrecha:
            self._estrecha = estrecha
            if not self._editor_a_mano:
                self._ajustando = True
                self.t.horizontalHeader().resizeSection(
                    1, max(150, min(300, int((self.width() - 70) * 0.25))))
                self._ajustando = False
            self.c_apps.setText("Apps" if estrecha else "Apps de la Tienda")
            self.c_apps.setToolTip("Apps de la Tienda de Microsoft" if estrecha else "")
            self.b_mas.setText(MAS_CORTO if estrecha else MAS_LARGO)
            self._datos_resumen()

    def eventFilter(self, obj, e):
        from PySide6.QtCore import QEvent
        if obj is self.parentWidget() and e.type() == QEvent.Resize:
            self._acomodar_alto()
        return super().eventFilter(obj, e)

    def _acomodar_alto(self):
        """En ventanas bajas todo se aprieta para que la lista conserve sus filas. Se mira el alto
        del visor (la pagina vive en un Desplazable), no el de la pagina."""
        padre = self.parentWidget()
        if padre is not None and not getattr(self, "_mirando_padre", False):
            self._mirando_padre = True
            padre.installEventFilter(self)
        bajo = (padre.height() if padre is not None else self.height()) < BAJO
        if bajo == self._bajo:
            return
        self._bajo = bajo
        self.layout().setContentsMargins(24, 2 if bajo else 6, 24, 6 if bajo else 12)
        izq, arr, der, ab = tema.SOMBRA_MARGEN
        v, h = (10, 16) if bajo else (20, 22)
        self.resumen_tarjeta.capa.setContentsMargins(izq + h, arr + v, der + h, ab + v)
        self.cifra.valor.setFont(tema.fuente(tema.T_CIFRA_M if bajo else tema.T_CIFRA_L, 600,
                                             -0.5 if bajo else -1.5))
        self.cifra.layout().setSpacing(0 if bajo else 4)
        for r in self._rayas:
            r.setFixedHeight(36 if bajo else 44)
        self.lista_tarjeta.relleno(10 if bajo else 14)
        self.lista_tarjeta.capa.setSpacing(6 if bajo else 10)
        self.vacio.poner_mascota(0 if bajo else 72)

    def _ancho_textos_largos(self) -> int:
        """Lo que mide la tarjeta de arriba con los textos largos (los datos chicos con un minimo
        de 140 px): con menos ancho que eso se usan los cortos. Se mide con la letra real."""
        extra = 0
        fm = self.b_mas.fontMetrics()
        extra += fm.horizontalAdvance(MAS_LARGO) - fm.horizontalAdvance(self.b_mas.text())
        m = self.capa.contentsMargins()
        r = self.resumen_tarjeta.capa.contentsMargins()
        return (self._fila_resumen.minimumSize().width() + extra + 2 * 140
                + m.left() + m.right() + r.left() + r.right())

    def _columna_movida(self, columna, _viejo, _nuevo):
        if columna == 1 and not self._ajustando:
            self._editor_a_mano = True

    def showEvent(self, e):
        super().showEvent(e)
        if not self.cargado:
            self.cargado = True
            self.cargar()

    # la linea de estado de abajo solo ocupa lugar cuando dice algo
    def ocupado(self, texto: str) -> None:
        super().ocupado(texto)
        self.estado.show()

    def libre(self, texto: str = "") -> None:
        super().libre(texto)
        self.estado.setVisible(bool(texto))

    # ------------------------------------------------------------ lista
    def cargar(self):
        self.ocupado("Leyendo programas instalados…")
        self.b_actualizar.setEnabled(False)
        if not self._leido:
            self._fallo_lectura = False
            self.vacio.poner("Leyendo programas…", "", "")
            self.vista.setCurrentWidget(self.vacio)

        def trabajo(_):
            progs = des.listar_programas()
            try:
                apps = des.listar_apps_tienda()
            except Exception:     # noqa: BLE001
                apps = []
            marcas = set()
            for b in monitor.bitacoras():
                marcas |= {b.clave.lower(), b.programa.lower()}
            return progs, apps, marcas - {""}

        en_fondo(trabajo, self._cargado, self._fallo)

    def _cargado(self, datos):
        self.programas, self.apps, self.con_bitacora = datos
        self._leido = True
        self._fallo_lectura = False
        self.b_actualizar.setEnabled(True)
        self.libre("")
        self._llenar()

    def _lista_actual(self) -> list[des.Programa]:
        return self.programas if self.c_prog.isChecked() else self.apps

    def _vigilado(self, p) -> bool:
        return p.clave.lower() in self.con_bitacora or p.nombre.lower() in self.con_bitacora

    def _llenar(self):
        lista = self._lista_actual()
        self._vuelta[0] += 1                 # los iconos pedidos para la tabla anterior ya no van
        gen = lambda v=self._vuelta: v[0]    # noqa: E731
        self.t.setSortingEnabled(False)
        self.t.clearContents()
        self.t.setRowCount(len(lista))
        self.barra_tamano.maximo = max((p.tamano for p in lista), default=0) or 1
        for i, p in enumerate(lista):
            con_bitacora = self._vigilado(p)
            nombre = celda(("◉  " if con_bitacora else "") + p.nombre,
                           tooltip=("Instalado con vigilancia: hay bitácora de todo lo que agregó\n"
                                    if con_bitacora else "") + (p.ubicacion or p.nombre),
                           color=tema.ACENTO if con_bitacora else "")
            nombre.setData(ORDEN, p.nombre.lower())     # el ◉ no debe mandarlos al final al ordenar
            nombre.setData(Qt.UserRole, p)
            # la lista sale ya con el mosaico de la inicial; el icono real llega despues
            _pedir_icono(gen, nombre, p.fuentes_icono, p.nombre)
            self.t.setItem(i, 0, nombre)
            self.t.setItem(i, 1, celda(p.editor, tooltip=p.editor, color=tema.SECUNDARIO))
            grande = p.tamano >= GRANDE
            tamano = celda(_tam(p.tamano) if p.tamano else "—", orden=p.tamano, derecha=True,
                           color="" if p.tamano else tema.SECUNDARIO,
                           tooltip="Ocupa más de 1 GB" if grande else "")
            if grande:
                _negrita(tamano)
            self.t.setItem(i, 2, tamano)
            self.t.setItem(i, 3, celda(fecha(p.fecha, hora=False), orden=p.fecha or "", color=tema.SECUNDARIO))
            self.t.setItem(i, 4, celda(p.version, color=tema.SECUNDARIO))
        self.t.setSortingEnabled(True)
        # lo que mas ocupa primero: es lo que conviene revisar
        self.t.sortItems(2, Qt.DescendingOrder)
        self._filtrar(self.buscar.text())
        self._seleccion()
        self._datos_resumen()

    def _datos_resumen(self):
        """Llena la tarjeta de arriba: lo que ocupan, el mas pesado y restos o bitacoras."""
        if not self._leido:
            if self._fallo_lectura:
                self.cifra.poner("—", "No se pudo leer la lista")
            else:
                self.cifra.poner("…", "Leyendo programas")
            self._ver_datos(False, False)
            return
        lista = self._lista_actual()
        programas = self.c_prog.isChecked()
        tipo = "programas" if programas else "apps"
        total = sum(p.tamano for p in lista)
        n = len(lista)
        if total:
            self.cifra.poner(_tam(total), f"en {n} {tipo}" if n != 1 else f"en 1 {tipo[:-1]}")
        else:
            self.cifra.poner(str(n), "programas instalados" if programas else "apps de la Tienda")
        self.cifra.setToolTip("Suma de lo que dice ocupar cada programa; puede no ser exacta"
                              if total else "")

        mayor = max(lista, key=lambda p: p.tamano, default=None)
        hay_mayor = mayor is not None and mayor.tamano > 0
        if hay_mayor:
            self.d_mayor.poner(_tam(mayor.tamano), f"Mayor: {mayor.nombre}",
                               tooltip=f"El que más ocupa: {mayor.nombre}")
        # sin programas no hay nada que contar a un lado (salvo los restos del ultimo rastreo)
        self._ver_datos(hay_mayor, bool(lista) or self._restos_info is not None)

        if self._restos_info is not None:
            cuantos, etiqueta, tooltip = self._restos_info
            self.d_extra.poner(str(cuantos), etiqueta,
                               color="" if cuantos else tema.VERDE, tooltip=tooltip)
            return
        vigilados = sum(1 for p in lista if self._vigilado(p)) if programas else 0
        if vigilados:
            self.d_extra.poner(str(vigilados), "Con bitácora (◉)",
                               tooltip="Instalados con vigilancia: se sabe exactamente qué quitar")
            return
        grandes = sum(1 for p in lista if p.tamano >= GRANDE)
        self.d_extra.poner(str(grandes), "Más de 1 GB",
                           tooltip=f"{tipo.capitalize()} que ocupan más de 1 GB")

    def _ver_datos(self, mayor: bool, extra: bool):
        self.d_mayor.setVisible(mayor)
        self._rayas[0].setVisible(mayor)
        self.d_extra.setVisible(extra)
        self._rayas[1].setVisible(extra)

    def _poner_restos(self):
        """Pinta el dato de restos del ultimo rastreo (si ya hubo alguno)."""
        self._datos_resumen()

    def _anotar_restos(self, restos):
        """Anota cuántos restos dejó el ultimo rastreo."""
        self._restos_vistos = len(restos)
        peso = sum(r.tamano or 0 for r in restos)
        self._restos_info = (len(restos), "Restos encontrados", "En la última búsqueda" + (
            f" · {_tam(peso)}" if peso else ""))
        self._poner_restos()

    def _filtrar(self, texto: str):
        texto = texto.lower().strip()
        visibles = 0
        for i in range(self.t.rowCount()):
            p = self.t.item(i, 0).data(Qt.UserRole)
            visible = not texto or texto in p.nombre.lower() or texto in p.editor.lower()
            self.t.setRowHidden(i, not visible)
            visibles += visible
        self._estado_lista(visibles, texto)
        self._seleccion()          # lo elegido que quedo oculto ya no cuenta

    def _estado_lista(self, visibles: int, texto: str):
        """La tabla o, si no hay nada que mostrar, un estado amable con el buho."""
        if not self._leido:
            return
        if visibles:
            self.vista.setCurrentWidget(self.t)
            return
        if texto:
            self.vacio.poner(f"Sin resultados para «{texto}»", "", "Borrar búsqueda")
        elif self.c_prog.isChecked():
            self.vacio.poner("No hay programas instalados", "", RELEER)
        else:
            self.vacio.poner("No hay apps de la Tienda", "", "")
        self.vista.setCurrentWidget(self.vacio)

    def _accion_vacio(self):
        if self.buscar.text().strip():
            self.buscar.clear()
        else:
            self.cargar()

    def _elegidos(self) -> list[des.Programa]:
        filas = sorted({ix.row() for ix in self.t.selectionModel().selectedRows()})
        return [self.t.item(f, 0).data(Qt.UserRole) for f in filas if not self.t.isRowHidden(f)]

    def _seleccion(self):
        elegidos = self._elegidos()
        n = len(elegidos)
        self.b_desinstalar.setEnabled(n >= 1)
        self.b_desinstalar.setText(f"Desinstalar {n} programas" if n > 1 else "Desinstalar")
        self.a_restos.setEnabled(n == 1)
        self.a_restos.setToolTip("Busca lo que el programa elegido dejó en carpetas y en el "
                                 "registro, sin desinstalarlo" if n == 1 else
                                 "Elige un programa de la lista")
        if n == 1:
            p = elegidos[0]
            texto = p.nombre + (f" · {_tam(p.tamano)}" if p.tamano else "")
        elif n > 1:
            peso = sum(p.tamano for p in elegidos)
            texto = f"{n} seleccionados" + (f" · {_tam(peso)}" if peso else "")
        else:
            texto = ""
        self.resumen.setText(texto)

    def _menu(self, pos):
        elegidos = self._elegidos()
        if not elegidos:
            return
        m = QMenu(self)
        m.addAction(self.b_desinstalar.text(), self.desinstalar)
        if len(elegidos) == 1:
            p = elegidos[0]
            m.addAction(RESTOS_SIN_DESINSTALAR, self.solo_restos)
            m.addAction("Ver detalles", lambda: self.mostrar_detalles(p))
            if p.ubicacion:
                m.addAction("Abrir carpeta de instalación",
                            lambda: sistema.abrir_en_explorador(p.ubicacion))
            if p.tipo == "escritorio":
                # lo riesgoso va al final y separado, lejos de un clic por error
                m.addSeparator()
                forzada = m.addAction("Desinstalación forzada…", self.forzar)
                forzada.setToolTip("Para programas que no se dejan desinstalar. Cierra el programa "
                                   "y borra sus archivos, ajustes y servicios. Antes crea un punto "
                                   "de restauración para poder regresar Windows a como estaba.")
                m.setToolTipsVisible(True)
        m.exec(self.t.viewport().mapToGlobal(pos))

    def abrir_mas(self):
        """Abre «Más opciones» debajo de su boton."""
        self._leer_vigilar()           # por si cambio por fuera (p. ej. al importar la configuracion)
        self.menu_mas.exec(self.b_mas.mapToGlobal(self.b_mas.rect().bottomLeft()))

    # ------------------------------------------------------------ aviso de programas nuevos
    def _leer_vigilar(self) -> None:
        self.a_avisar.blockSignals(True)
        self.a_avisar.setChecked(leer_vigilar())
        self.a_avisar.blockSignals(False)

    def _cambiar_vigilar(self, si: bool) -> None:
        try:
            guardar_vigilar(si)
        except OSError as e:
            self._leer_vigilar()
            self.mostrar_fallo(f"No se pudo guardar el ajuste: {e}")
            return
        self.libre("Aviso de programas nuevos encendido." if si else
                   "Aviso de programas nuevos apagado.")
        self.vigilar_cambiado.emit(si)

    def vigilar_activo(self) -> bool:
        return self.a_avisar.isChecked()

    def ver_detalles(self, index=None):
        """Doble clic en una fila: la ficha del programa. Nunca desinstala."""
        fila = index.row() if index is not None and index.isValid() else self.t.currentRow()
        item = self.t.item(fila, 0) if fila >= 0 else None
        p = item.data(Qt.UserRole) if item is not None else None
        if p is not None:
            self.mostrar_detalles(p)

    @staticmethod
    def texto_detalles(p: des.Programa) -> str:
        """Lo que se sabe del programa, una linea por dato (sin los que estan vacios)."""
        instalado = fecha(p.fecha, hora=False) if p.fecha else ""
        datos = [("Editor", p.editor), ("Versión", p.version), ("Instalado", instalado),
                 ("Tamaño", _tam(p.tamano) if p.tamano else ""), ("Carpeta", p.ubicacion)]
        lineas = [f"{k}: {v}" for k, v in datos if v]
        if p.tipo == "tienda":
            lineas.append("App de la Tienda de Microsoft")
        lineas.append("")
        lineas.append("Para quitarlo, usa «Desinstalar». Clic derecho para más acciones.")
        return "\n".join(lineas).strip()

    def mostrar_detalles(self, p: des.Programa):
        # la ficha lleva el icono del programa en grande, si `informar` ya sabe ponerlo
        if _acepta_icono(informar):
            informar(self, p.nombre, self.texto_detalles(p),
                     icono=iconos_app.icono_de(p.fuentes_icono, p.nombre, ICONO_FICHA))
        else:
            informar(self, p.nombre, self.texto_detalles(p))

    def _fuentes_restos(self) -> dict[str, tuple]:
        """Nombre en minusculas -> fuentes de su icono, para la columna «Programa» de los restos."""
        return {p.nombre.lower(): p.fuentes_icono for p in self.programas + self.apps if p.nombre}

    def _bloquear(self, si: bool):
        for w in (self.t, self.b_desinstalar, self.b_actualizar,
                  self.b_mas, self.c_prog, self.c_apps):
            w.setEnabled(not si)
        if not si:
            self._seleccion()

    def _fallo(self, texto):
        self._bloquear(False)
        if not self._leido:           # no se pudo leer la lista: que no se quede en «…»
            self._fallo_lectura = True
            self._datos_resumen()
            self.vacio.poner("No se pudo leer la lista de programas", "", "Reintentar")
            self.vista.setCurrentWidget(self.vacio)
        self.mostrar_fallo(texto)

    # ------------------------------------------------------------ desinstalar (uno o varios)
    def desinstalar(self):
        progs = self._elegidos()
        if not progs:
            return
        if len(progs) == 1:
            texto = (f"¿Desinstalar «{progs[0].nombre}»?\n\nSe abrirá su desinstalador. Al "
                     "terminar se buscan los restos.")
        else:
            texto = (f"¿Desinstalar estos {len(progs)} programas?\n\n"
                     + "\n".join(f"•  {p.nombre}" for p in progs[:15])
                     + ("\n…" if len(progs) > 15 else "")
                     + "\n\nLos desinstaladores se abren uno por uno. Al final se muestran los "
                     "restos de todos.")
        if not preguntar(self, "Desinstalar", texto, si="Desinstalar"):
            return
        self._bloquear(True)
        self.ocupado("Desinstalando…")

        def trabajo(avisar):
            quitados, siguen, errores = [], [], []
            for i, p in enumerate(progs, 1):
                avisar(f"({i}/{len(progs)}) Desinstalando {p.nombre}. Completa los pasos en "
                       "su ventana.")
                try:
                    des.desinstalar(p)
                    (quitados if des.esperar_desinstalacion(p, 30) else siguen).append(p)
                except Exception as e:     # noqa: BLE001
                    errores.append(f"{p.nombre}: {e}")
                    siguen.append(p)
            avisar("Buscando restos…")
            indice = rastreo.indice()
            restos = []
            for p in quitados:
                restos += des.buscar_restos(p, indice)
            for p in siguen:            # siguen instalados: se muestran pero sin marcar
                for r in des.buscar_restos(p, indice):
                    r.marcado = False
                    r.motivo = "Sigue instalado · " + r.motivo
                    restos.append(r)
            return quitados, siguen, errores, restos

        en_fondo(trabajo, self._tras_desinstalar, self._fallo, lambda t: self.estado.setText(t),
                 ocupado="Desinstalación")

    def _tras_desinstalar(self, datos):
        quitados, siguen, errores, restos = datos
        self._bloquear(False)
        aviso = ""
        if siguen:
            aviso = ("Siguen instalados: " + ", ".join(p.nombre for p in siguen)
                     + ". Sus restos aparecen sin marcar. ")
        if errores:
            aviso += "\n" + "\n".join(errores)
        hecho = f"Desinstalado: {', '.join(p.nombre for p in quitados)}.\n" if quitados else ""
        if not restos:
            self.libre("Sin restos.")
            self._anotar_restos([])
            informar(self, "Desinstalar", f"{hecho}No quedaron restos.\n{aviso}".strip())
            self.cargar()
            return
        titulo = (f"Restos de {quitados[0].nombre}" if len(quitados) == 1 and not siguen
                  else f"Restos de {len(quitados) + len(siguen)} programas")
        self._mostrar_restos(titulo, aviso + _NOTA_RESTOS, restos, None, "Desinstalación")

    # ------------------------------------------------------------ restos de uno
    def solo_restos(self):
        progs = self._elegidos()
        if len(progs) != 1:
            return
        p = progs[0]
        self._bloquear(True)
        self.ocupado(f"Buscando restos de {p.nombre}…")
        en_fondo(lambda _: (des.sigue_instalado(p), des.buscar_restos(p)),
                 lambda r: self._restos_de(p, *r), self._fallo)

    def _restos_de(self, p, instalado, restos):
        self._bloquear(False)
        if not restos:
            self.libre(f"No se encontraron restos de {p.nombre}.")
            self._anotar_restos([])
            return
        if instalado:
            nota = ("El programa sigue instalado. Borrar esto lo quita sin su desinstalador; por "
                    "eso nada viene marcado.")
        else:
            nota = _NOTA_RESTOS
        self._mostrar_restos(f"Restos de {p.nombre}", nota, restos, False if instalado else None,
                             p.nombre)

    def forzar(self):
        progs = self._elegidos()
        if len(progs) != 1:
            return
        p = progs[0]
        if not preguntar(self, "Desinstalación forzada",
                         f"Se borrarán los archivos, ajustes del registro y servicios de "
                         f"«{p.nombre}» sin pasar por su desinstalador. Si está abierto, se pide "
                         "confirmación antes de cerrarlo.\n\nÚsalo solo si el desinstalador "
                         "normal no funciona. Antes se crea un punto de restauración, una copia "
                         "de Windows para regresar a como estaba si algo sale mal.",
                         si="Continuar", peligro=True):
            return
        self._bloquear(True)
        self.ocupado(f"Buscando todo lo de {p.nombre}…")

        def trabajo(avisar):
            restos = des.buscar_restos(p)
            avisar("Revisando programas abiertos…")
            # solo las carpetas seguras: el usuario aun no reviso la lista
            carpetas = des.carpetas_de([r for r in restos if r.confianza >= 2])
            return restos, carpetas, des.procesos_en(carpetas)

        en_fondo(trabajo, lambda r: self._cerrar_antes(p, *r), self._fallo,
                 lambda t: self.estado.setText(t))

    def _cerrar_antes(self, p, restos, carpetas, abiertos):
        """Muestra qué se va a cerrar y lo cierra solo si el usuario dice que sí."""
        if not abiertos:
            self._forzado(p, [], restos)
            return
        nombres = sorted({n for _, n in abiertos}, key=str.lower)
        if not preguntar(self, "Cerrar programas",
                         f"Para quitar «{p.nombre}» hay que cerrar estos programas. Lo que no "
                         "esté guardado en ellos se pierde.\n\n"
                         + "\n".join(f"•  {n}" for n in nombres[:20])
                         + ("\n…" if len(nombres) > 20 else ""), si="Cerrar programas", peligro=True):
            self._bloquear(False)
            self.libre("No se cerró ni se borró nada.")
            return
        self.ocupado("Cerrando programas…")
        ids = {i for i, _ in abiertos}
        en_fondo(lambda _: des.cerrar_procesos(carpetas, ids),
                 lambda cerrados: self._forzado(p, cerrados, restos), self._fallo,
                 ocupado="Desinstalación")

    def _forzado(self, p, cerrados, restos):
        self._bloquear(False)
        if not restos:
            self.libre(f"No se encontró nada de {p.nombre}.")
            self._anotar_restos([])
            return
        nota = ("Todo viene marcado. Los servicios (programas en segundo plano) se detienen y se "
                "borran, las carpetas van a la Papelera de reciclaje y del registro se guarda una "
                "copia antes.")
        if cerrados:
            nota += f" Se cerraron: {', '.join(cerrados)}."
        self._mostrar_restos(f"Desinstalación forzada: {p.nombre}", nota, restos, True, p.nombre)

    # ------------------------------------------------------------ restos viejos
    def restos_viejos(self):
        self._bloquear(True)
        self.ocupado("Buscando restos de programas desinstalados…")
        en_fondo(lambda avisar: des.buscar_restos_antiguos(avisar), self._viejos, self._fallo,
                 lambda t: self.estado.setText(t))

    def _viejos(self, restos):
        self._bloquear(False)
        if not restos:
            self.libre("Sin restos de programas desinstalados.")
            self._anotar_restos([])
            informar(self, "Restos", "No hay restos de programas desinstalados.")
            return
        nota = ("Cosas que dejaron programas que ya no están instalados. Las carpetas con "
                "archivos, los servicios y las tareas programadas vienen sin marcar: revísalos "
                "antes.")
        self._mostrar_restos("Restos de programas desinstalados", nota, restos, None,
                             "restos antiguos")

    # ------------------------------------------------------------ borrar
    def _mostrar_restos(self, titulo, nota, restos, marcar, nombre_respaldo):
        self._anotar_restos(restos)
        d = DialogoRestos(self, titulo, nota, restos, marcar,
                          conservar=nombre_respaldo == "restos antiguos",
                          fuentes=self._fuentes_restos())
        if d.exec() != QDialog.Accepted:
            self.libre("No se borró ningún resto.")
            self.cargar()
            return
        elegidos = d.elegidos
        self._bloquear(True)
        if not any(r.tipo not in ("carpeta", "acceso") for r in elegidos):
            self._borrar_restos(elegidos, nombre_respaldo)
            return
        self.ocupado("Creando punto de restauración…")
        # sin apóstrofos: PowerShell los toma como fin de la cadena
        descripcion = f"NightkeeperPC: {nombre_respaldo}"[:60].replace("'", "").replace("’", "")
        en_fondo(lambda _: sistema.crear_punto_restauracion(descripcion),
                 lambda r: self._tras_punto(r, elegidos, nombre_respaldo), self._fallo,
                 ocupado="Desinstalación")

    def _tras_punto(self, resultado, elegidos, nombre_respaldo):
        ok, mensaje = resultado
        if not ok:
            mensaje = mensaje.removeprefix("No se pudo crear el punto de restauración. ")
            m = QMessageBox(QMessageBox.Warning, "Punto de restauración",
                            f"No se pudo crear el punto de restauración: {mensaje}\n\n"
                            "Sin él no hay forma de regresar Windows a como estaba si algo sale "
                            "mal. ¿Continuar sin él?",
                            parent=self)
            si = m.addButton("Sí", QMessageBox.AcceptRole)
            no = m.addButton("No", QMessageBox.RejectRole)
            m.setDefaultButton(no)
            m.setEscapeButton(no)
            m.exec()
            if m.clickedButton() is not si:
                self._bloquear(False)
                self.libre("No se borró ningún resto.")
                self.cargar()
                return
        self._borrar_restos(elegidos, nombre_respaldo)

    def _borrar_restos(self, elegidos, nombre_respaldo):
        self.ocupado("Borrando restos…")

        vigilados = [p for p in self.programas + self.apps
                     if p.clave.lower() in self.con_bitacora or p.nombre.lower() in self.con_bitacora]

        def trabajo(avisar):
            if any(r.tipo == "servicio" for r in elegidos):
                avisar("Cerrando programas que usan esas carpetas…")
                des.cerrar_procesos(des.carpetas_de(elegidos))
            avisar("Borrando restos…")
            r = des.eliminar_restos(elegidos, nombre_respaldo)
            # las bitacoras de programas que ya no estan sobran. Se revisa aqui y no en la
            # ventana; para las apps de la Tienda, un solo PowerShell para todas
            tienda = des.paquetes_tienda() if any(p.tipo == "tienda" for p in vigilados) else set()
            for p in vigilados:
                if p.tipo == "tienda" and not tienda:
                    continue                  # no se pudo leer la lista (o salió vacía): no se borra
                if not des.sigue_instalado(p, tienda):
                    monitor.borrar_bitacora(p)
            return r

        en_fondo(trabajo, self._restos_borrados, self._fallo, lambda t: self.estado.setText(t),
                 ocupado="Borrado de restos")

    def _restos_borrados(self, r: des.ResultadoRestos):
        self._bloquear(False)
        self.libre(f"Restos borrados: {r.borrados}.")
        # el dato de la cabecera ya no debe presumir restos que se acaban de borrar
        quedan = max(0, self._restos_vistos - r.borrados)
        self._restos_vistos = quedan
        self._restos_info = (quedan, "Restos pendientes",
                             f"Borrados: {r.borrados}. Pendientes: {quedan} (sin marcar o con "
                             "error).")
        self._poner_restos()
        texto = f"Restos borrados: {r.borrados}."
        if r.respaldo:
            texto += ("\n\nCopia del registro (doble clic en el archivo para restaurarla):"
                      f"\n{r.respaldo}")
        if r.respaldo_firewall:
            texto += ("\n\nCopia de las reglas del firewall (se restaura con «netsh "
                      f"advfirewall import»):\n{r.respaldo_firewall}")
        if r.fallidos:
            texto += f"\n\nNo se pudieron borrar {len(r.fallidos)}:\n" + "\n".join(r.fallidos[:10])
        informar(self, "Restos", texto, error=bool(r.fallidos) and not r.borrados)
        self.cargar()
    # ------------------------------------------------------------ monitor de instalacion
    def monitorear(self):
        archivo, _ = QFileDialog.getOpenFileName(
            self, "Seleccionar instalador", str(perfil.carpeta("Downloads")),
            "Instaladores (*.exe *.msi);;Todos los archivos (*)")
        if not archivo:
            return
        self.instalador = archivo
        self._bloquear(True)
        self.ocupado("Anotando cómo está la PC antes de instalar…")
        en_fondo(lambda _: monitor.tomar_foto(), self._foto_lista, self._fallo)

    def _foto_lista(self, foto):
        self.foto_antes = foto
        self.libre("")
        try:
            os.startfile(self.instalador)        # noqa: S606 - abre el instalador como doble clic
        except OSError as e:
            self.foto_antes = None
            self._bloquear(False)
            informar(self, "No se pudo abrir", f"No se pudo abrir el instalador:\n{e}", error=True)
            return
        self.banda_texto.setText(
            f"<b>Vigilando la instalación de {os.path.basename(self.instalador)}.</b><br>"
            "Completa la instalación y cierra el programa si se abre. Después pulsa «Terminar». "
            "No instales otra cosa mientras tanto.")
        self.banda.show()

    def cancelar_monitor(self):
        self.foto_antes = None
        self.banda.hide()
        self._bloquear(False)
        self.libre("Vigilancia cancelada.")

    def terminar_monitor(self):
        antes = self.foto_antes
        if antes is None:
            return
        self.banda.hide()
        self.ocupado("Comparando con cómo estaba la PC antes…")
        en_fondo(lambda _: monitor.diferencia(antes, monitor.tomar_foto()), self._diferencia,
                 self._fallo)

    def _diferencia(self, datos):
        restos, programas = datos
        self.foto_antes = None
        self._bloquear(False)
        self.libre("")
        if not restos:
            informar(self, "Instalación vigilada", "No se detectaron cambios. La instalación no "
                     "terminó o se canceló.")
            return
        nombre = programas[0].nombre if programas else \
            os.path.splitext(os.path.basename(self.instalador))[0]
        nota = ("Lo que se agregó durante la instalación. Desmarca lo que no sea de este "
                "programa. Esta bitácora sirve para quitarlo completo al desinstalarlo.")
        d = DialogoRestos(self, "Cambios de la instalación", nota, restos, True, aceptar="Guardar bitácora",
                          rechazar="Descartar", peligro=False, nombre=nombre,
                          fuentes={p.nombre.lower(): iconos_app.fuentes_programa(p) for p in programas if p.nombre})
        if d.exec() != QDialog.Accepted:
            return
        nombre = (d.nombre.text().strip() if d.nombre else "") or nombre
        clave = programas[0].clave if programas else ""
        archivo = monitor.guardar_bitacora(nombre, clave, self.instalador, d.elegidos)
        self.libre(f"Bitácora guardada: {len(d.elegidos)} elementos de {nombre}.")
        informar(self, "Instalación vigilada", f"Bitácora guardada con {len(d.elegidos)} elementos.\n\n{archivo}")
        self.cargar()


_NOTA_RESTOS = ("Desmarca lo que quieras conservar, como tus ajustes si vas a reinstalarlo. "
                "Las carpetas van a la Papelera de reciclaje; del registro, los servicios y las "
                "tareas se guarda una copia antes en Documentos\\NightkeeperPC.")
