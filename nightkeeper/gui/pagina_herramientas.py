from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path

from PySide6.QtCore import QByteArray, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QPlainTextEdit,
                               QSizePolicy, QVBoxLayout, QWidget)

from ..core import arreglos, discos, historial, proyectos
from ..core import herramientas as her
from ..core import perfil, sistema
from ..core import restauracion as rest
from . import efectos, tema
from .comunes import (Cifra, EstadoVacio, Pagina, Tarjeta, boton, celda, en_fondo, en_frase, fecha, informar,
                      preguntar, tabla)


# cada cajon de herramientas lleva su par pastel (tinte, trazo) solo en los mosaicos: el resto de la
# interfaz no cambia de color
_TONOS = {"reparar": "MAR", "espacio": "MENTA", "windows": "LILA", "config": "MIEL"}


def _tono(clave: str) -> tuple[str, str]:
    """(tinte, trazo) del cajon `clave`, del modo claro/oscuro actual."""
    return getattr(tema, _TONOS[clave])


def _tam(n: int) -> str:
    """«8,3 GB»: tamaño con coma decimal, como en el Panel."""
    return sistema.tamano_legible(n).replace(".", ",")


def _comas(texto: str) -> str:
    """«Ocupan 9.1 GB de los 10.0 GB» -> «Ocupan 9,1 GB de los 10,0 GB»."""
    return re.sub(r"(\d)\.(\d)", r"\1,\2", texto)


def _hace(fecha: datetime | None) -> str:
    """«hoy», «ayer», «hace 3 días» (para el punto de restauración más reciente)."""
    if fecha is None:
        return ""
    try:
        ahora = datetime.now(fecha.tzinfo or timezone.utc)
        dias = (ahora.date() - fecha.astimezone(ahora.tzinfo).date()).days
    except (OverflowError, ValueError, OSError):
        return ""
    if dias <= 0:
        return "de hoy"
    if dias == 1:
        return "de ayer"
    return f"de hace {dias} días"


def _mosaico(nombre: str, tam: int = 36, tono: tuple[str, str] | None = None) -> QPixmap:
    """Mosaico pastel con el icono de la herramienta (los trazos viven en efectos._TRAZOS)."""
    tinte, trazo = tono or tema.mosaico_de("herramientas")
    nombre = nombre if nombre in efectos._TRAZOS else "herramientas"
    return efectos.mosaico(nombre, trazo, tinte, tam)


def _icono(nombre: str, tam: int = 36, tono: tuple[str, str] | None = None) -> QLabel:
    ico = QLabel()
    efectos.poner_imagen(ico, _mosaico(nombre, tam, tono))
    ico.setFixedSize(tam, tam)
    return ico


def _texto(texto: str, nombre: str = "", tam: int = 0, peso: int = 400) -> QLabel:
    et = QLabel(texto)
    et.setWordWrap(True)
    if nombre:
        et.setObjectName(nombre)
    if tam:
        et.setFont(tema.fuente(tam, peso))
    return et


def _pastilla(et: QLabel, texto: str, tipo: str, ayuda: str = "") -> None:
    """Pastilla de estado: «ok» (verde) o «aviso» (ámbar), en tinte suave. Solo para estados."""
    tinte, letra = ((tema.OK_TINTE, tema.OK_TEXTO) if tipo == "ok" else (tema.AVISO_TINTE, tema.AVISO_TEXTO))
    et.setText(texto)
    et.setToolTip(ayuda)
    et.setStyleSheet(f"color: {letra}; background: {tinte}; border-radius: 11px; padding: 3px 10px; "
                     f"font-size: {tema.T_CAPTION}px; font-weight: 600;")
    et.show()


def _herramienta(icono: str, titulo: str, texto: str, *botones, tono: tuple[str, str] | None = None) -> Tarjeta:
    """Tarjeta de la caja de herramientas: mosaico pastel, titulo, una explicacion corta y sus botones."""
    f = Tarjeta(relleno=18)
    c = QHBoxLayout()
    c.setSpacing(14)
    f.capa.addLayout(c)
    c.addWidget(_icono(icono, 40, tono), 0, Qt.AlignTop)
    izq = QVBoxLayout()
    izq.setSpacing(4)
    izq.addWidget(_texto(titulo, tam=tema.T_GRANDE, peso=600))     # en ventanas angostas baja de renglon
    if texto:
        izq.addWidget(_texto(texto, "caption"))
    c.addLayout(izq, 1)
    if len(botones) > 2:              # muchos botones: tarjeta a todo lo ancho, botones a la derecha
        f.setProperty("ancha", True)
        izq.addStretch(1)
        fila = QHBoxLayout()
        fila.setSpacing(8)
        for b in botones:
            b.setMinimumWidth(110)
            fila.addWidget(b, 0, Qt.AlignVCenter)
        c.addLayout(fila)
        return f
    # acciones abajo del texto, pegadas al fondo de la tarjeta (asi las de una fila quedan parejas)
    izq.addStretch(1)
    acciones = QHBoxLayout()
    acciones.setSpacing(8)
    for b in botones:
        b.setMinimumWidth(96)
        acciones.addWidget(b)
    acciones.addStretch(1)
    izq.addSpacing(8)
    izq.addLayout(acciones)
    return f


def _grupo(titulo: str, nota: str = "") -> QHBoxLayout:
    """Encabezado de un cajon de herramientas: nombre (19 px, minusculas normales) y una nota."""
    fila = QHBoxLayout()
    fila.setContentsMargins(8, 14, 8, 0)      # 8 px: alinea con el borde visible de las tarjetas
    fila.setSpacing(12)
    t = QLabel(titulo)
    t.setObjectName("encabezado")
    fila.addWidget(t, 0, Qt.AlignBaseline)
    if nota:
        n = QLabel(nota)
        n.setObjectName("caption")
        fila.addWidget(n, 0, Qt.AlignBaseline)
    fila.addStretch(1)
    return fila


def _rejilla(tarjetas: list) -> QGridLayout:
    """Dos columnas. Las tarjetas «ancha» ocupan las dos; si al final una queda sola en su renglon,
    tambien se estira para que no quede un hueco a su lado."""
    rejilla = QGridLayout()
    rejilla.setSpacing(0)
    rejilla.setColumnStretch(0, 1)
    rejilla.setColumnStretch(1, 1)
    # primero se acomoda (fila, columna, ancho) y luego se agrega: quitar y volver a poner un widget en
    # una rejilla sin padre hace que PySide suelte las tarjetas hermanas
    lugares = []
    fila_r = col = 0
    for t in tarjetas:
        if t.property("ancha"):          # ocupa las dos columnas
            if col:
                fila_r, col = fila_r + 1, 0
            lugares.append([t, fila_r, 0, 2])
            fila_r += 1
            continue
        lugares.append([t, fila_r, col, 1])
        fila_r, col = (fila_r + 1, 0) if col else (fila_r, 1)
    if col == 1:                         # la ultima quedo sola en su renglon: a todo lo ancho
        lugares[-1][3] = 2
    for t, r, c, ancho in lugares:
        rejilla.addWidget(t, r, c, 1, ancho)
    return rejilla


# el grupo «Avanzado» de Herramientas recuerda si se dejo abierto (preferencias.json)
CLAVE_AVANZADO = "herramientas_avanzado_abierto"


def leer_avanzado() -> bool:
    try:
        from ..core import configuracion
        return bool(configuracion.preferencias().get(CLAVE_AVANZADO, False))
    except Exception:     # noqa: BLE001
        return False


def guardar_avanzado(abierto: bool) -> None:
    try:
        from ..core import configuracion
        configuracion.guardar_preferencia(CLAVE_AVANZADO, bool(abierto))
    except Exception:     # noqa: BLE001  (sin permiso de escritura: solo se recuerda en esta sesion)
        pass


def texto_papelera(r, total: int, que: str = "accesos") -> str:
    """Resultado de mandar `total` cosas a la Papelera, dicho claro (sistema.ResultadoPapelera)."""
    fuera = list(getattr(r, "sin_papelera", []) or [])
    if r:
        return f"Se movieron {total} {que} a la Papelera."
    if fuera:
        # con ok=False otros tambien fallaron: no se sabe cuantos llegaron, no se da la cuenta
        inicio = (f"Se movieron {total - len(fuera)} de {total} {que} a la Papelera." if getattr(r, "ok", True)
                  else f"Algunos {que} no se pudieron mover a la Papelera.")
        return (f"{inicio} Estos no se tocaron porque Windows los borraría para siempre (su disco no "
                "tiene Papelera o no caben):\n\n" + "\n".join(fuera[:10]) + ("\n…" if len(fuera) > 10 else ""))
    return "Algunos no se pudieron mover a la Papelera."


class TarjetaRestauracion(Tarjeta):
    """Tarjeta «Puntos de restauración»: la lista de puntos, si la protección está encendida en C:,
    cuánto ocupan, y crear / abrir Restaurar sistema / borrar los viejos / encender la protección.
    Lee al abrir la sección (PaginaHerramientas.showEvent), en segundo plano."""

    FILAS_VISIBLES = 5

    def __init__(self, pagina: Pagina, admin: bool):
        super().__init__(relleno=18)
        self.pagina, self.admin = pagina, admin
        self.datos: rest.Estado | None = None
        self.trabajando = False
        self.setProperty("ancha", True)
        c = QHBoxLayout()
        c.setSpacing(14)
        self.capa.addLayout(c)
        c.addWidget(_icono("restauracion", 40, _tono("windows")), 0, Qt.AlignTop)
        izq = QVBoxLayout()
        izq.setSpacing(4)
        c.addLayout(izq, 1)

        arriba = QHBoxLayout()
        arriba.setSpacing(10)
        titulo = _texto("Puntos de restauración", tam=tema.T_GRANDE, peso=600)
        titulo.setWordWrap(False)
        titulo.setToolTip("Copias del estado de Windows para volver atrás si falla un driver, un programa "
                          "o una actualización. Tus documentos no se tocan. NightkeeperPC crea uno antes "
                          "de tocar drivers o el registro.")
        arriba.addWidget(titulo)
        self.pastilla = QLabel("")
        self.pastilla.hide()
        arriba.addWidget(self.pastilla, 0, Qt.AlignVCenter)
        arriba.addStretch(1)
        izq.addLayout(arriba)

        self.espacio = _texto("", "caption")
        self.espacio.hide()
        izq.addWidget(self.espacio)

        fila_estado = QHBoxLayout()
        fila_estado.setSpacing(8)
        self.estado = _texto("", "caption")
        self.estado.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
        self.b_reintentar = boton("Reintentar")
        self.b_reintentar.hide()
        fila_estado.addWidget(self.estado, 1)
        fila_estado.addWidget(self.b_reintentar, 0, Qt.AlignVCenter)
        izq.addSpacing(2)
        izq.addLayout(fila_estado)

        self.t = tabla(["N.º", "Fecha", "Descripción", "Tipo"], estirar=2)
        self.t.hide()
        izq.addSpacing(4)
        izq.addWidget(self.t)

        acciones = QHBoxLayout()
        acciones.setSpacing(8)
        self.b_crear = boton("Crear punto", principal=True)
        self.b_abrir = boton("Abrir Restaurar sistema")
        self.b_activar = boton("Activar la protección")
        self.b_activar.hide()
        self.b_borrar = boton("Borrar los viejos", peligro=True)
        for b in (self.b_crear, self.b_abrir, self.b_activar):
            acciones.addWidget(b)
        acciones.addStretch(1)
        acciones.addWidget(self.b_borrar)
        izq.addSpacing(8)
        izq.addLayout(acciones)

        self.b_crear.clicked.connect(self.crear)
        self.b_abrir.clicked.connect(self.abrir)
        self.b_activar.clicked.connect(self.activar)
        self.b_borrar.clicked.connect(self.borrar)
        self.b_reintentar.clicked.connect(self.cargar)
        self._poner_estado("")
        self._botones()

    # ------------------------------------------------------------ estado visible
    def _poner_estado(self, texto: str, color: str = "", reintentar: bool = False):
        """color: "" = secundario; tema.AMBAR / tema.ROJO solo para avisos y fallos."""
        self.estado.setText(texto)
        self.estado.setStyleSheet(f"color: {color};" if color and color != tema.TENUE else "")
        self.estado.setVisible(bool(texto))
        self.b_reintentar.setVisible(reintentar)

    def _pastilla(self, texto: str, color: str, ayuda: str = ""):
        _pastilla(self.pastilla, texto, "ok" if color == tema.VERDE else "aviso", ayuda)

    def _botones(self):
        """Habilita cada botón según lo leído; con una tarea en curso, ninguno."""
        e, libre = self.datos, not self.trabajando
        apagada = e is not None and e.protegido is False
        sin_admin = "Necesita permisos de administrador: usa «Reabrir como administrador», arriba a la derecha."
        self.b_abrir.setEnabled(libre)
        self.b_crear.setEnabled(libre and self.admin and e is not None and not apagada)
        self.b_crear.setToolTip(sin_admin if not self.admin else
                                "La protección del sistema está desactivada." if apagada else
                                "Windows permite uno cada 24 horas.")
        self.b_activar.setVisible(apagada)
        self.b_activar.setEnabled(libre and self.admin)
        self.b_activar.setToolTip(sin_admin if not self.admin else "")
        viejas = len(e.viejas) if e is not None and not e.error_puntos else 0
        # con la protección apagada su lugar lo toma «Encender la protección» (y no hay qué borrar)
        self.b_borrar.setVisible(not apagada or viejas > 0)
        self.b_borrar.setEnabled(libre and self.admin and viejas > 0)
        self.b_borrar.setText(f"Borrar los viejos ({viejas})" if viejas else "Borrar los viejos")
        self.b_borrar.setToolTip(sin_admin if not self.admin else
                                 "Borra todos menos el más reciente." if viejas else
                                 "No hay puntos viejos. El más reciente siempre se conserva.")
        self.b_reintentar.setEnabled(libre)

    # ------------------------------------------------------------ leer
    def cargar(self):
        if self.trabajando:
            return
        self.trabajando = True
        self._botones()
        self._poner_estado("Leyendo puntos de restauración…")
        en_fondo(lambda _: rest.leer(), self._leido, self._no_leido)

    def _no_leido(self, texto: str):
        self.trabajando = False
        self.datos = None
        self.t.hide()
        self.espacio.hide()
        self.pastilla.hide()
        lineas = (texto or "").strip().splitlines()
        primera = lineas[0][:160] if lineas else ""
        self._poner_estado("No se pudieron leer los puntos de restauración." +
                           (f" {primera}" if primera else ""), tema.ROJO, reintentar=True)
        self.estado.setToolTip(texto)
        self.pagina.resumen_restauracion(None, "No se pudieron leer los puntos de restauración.")
        self._botones()

    def _leido(self, e: rest.Estado):
        self.trabajando = False
        self.datos = e
        self.estado.setToolTip("")
        if e.protegido is True:
            self._pastilla("Protección activada", tema.VERDE,
                           "Windows guarda puntos de restauración del disco C:.")
        elif e.protegido is False:
            self._pastilla("Protección desactivada", tema.AMBAR,
                           "Windows no guarda puntos de restauración del disco C:.")
        else:
            self.pastilla.hide()
        self.espacio.setText(_comas(rest.texto_espacio(e)))
        self.espacio.setVisible(e.protegido is not False or e.usado > 0)
        if e.error_puntos:
            self.t.hide()
            if not self.admin:
                texto = "Necesita permisos de administrador: usa «Reabrir como administrador», arriba a la derecha."
            else:
                texto = f"Windows no permitió leer la lista. {e.error_puntos.splitlines()[0][:160]}"
            self._poner_estado(texto, tema.AMBAR, reintentar=self.admin)
            self.estado.setToolTip(e.error_puntos)
        elif not e.puntos:
            self.t.hide()
            if e.protegido is False:
                self._poner_estado("Protección del sistema desactivada en C:. Windows no guarda puntos.",
                                   tema.AMBAR)
            else:
                self._poner_estado("Sin puntos de restauración.")
        else:
            self._llenar(e.puntos)
            self._poner_estado("", "")
        self._dato_cabecera(e)
        self._botones()

    def _llenar(self, puntos: list):
        t = self.t
        t.setRowCount(len(puntos))
        for i, p in enumerate(puntos):
            ayuda = "El más reciente. «Borrar los viejos» no lo toca." if i == 0 else ""
            t.setItem(i, 0, celda(str(p.numero), orden=p.numero, derecha=True, tooltip=ayuda))
            t.setItem(i, 1, celda(p.fecha_texto, orden=p.fecha.timestamp() if p.fecha else 0,
                                  tooltip="\n".join(x for x in (rest.fecha_exacta(p.fecha), ayuda) if x),
                                  color=tema.ACENTO if i == 0 else ""))
            t.setItem(i, 2, celda(p.descripcion, tooltip=p.descripcion))
            t.setItem(i, 3, celda(p.tipo_texto, tooltip=p.tipo_texto))
        filas = min(len(puntos), self.FILAS_VISIBLES)
        alto = (t.horizontalHeader().sizeHint().height()
                + filas * t.verticalHeader().defaultSectionSize() + 6)
        t.setFixedHeight(alto)
        t.show()

    def _dato_cabecera(self, e: rest.Estado):
        """Lo leído se resume arriba, en la tarjeta grande de la página."""
        self.pagina.resumen_restauracion(e)

    # ------------------------------------------------------------ acciones
    def _empezar(self, texto: str):
        self.trabajando = True
        self._botones()
        self._poner_estado(texto)

    def _fallo(self, texto: str):
        self.trabajando = False
        if self.datos is not None:
            self._leido(self.datos)            # vuelve a mostrar lo que había
        else:
            self._botones()
        informar(self, "Puntos de restauración", texto, error=True)

    def crear(self):
        self._empezar("Creando punto de restauración (1 a 2 minutos)…")

        def fin(r):
            ok, mensaje = r
            self.trabajando = False
            informar(self, "Puntos de restauración", mensaje, error=not ok)
            self.cargar()

        en_fondo(lambda _: rest.crear_ahora(), fin, self._fallo, ocupado="Crear punto de restauración")

    def abrir(self):
        try:
            rest.abrir_restaurar_sistema()
        except OSError as e:
            informar(self, "Restaurar sistema", str(e), error=True)

    def activar(self):
        if not preguntar(self, "Protección del sistema",
                         "Windows guardará puntos de restauración del disco C: antes de "
                         "actualizaciones, drivers y programas. Ocupan espacio; Windows borra los más "
                         "viejos cuando hace falta.\n\n¿Activar la protección?",
                         si="Activar", no="Cancelar"):
            return
        self._empezar("Activando la protección del sistema…")

        def fin(r):
            ok, mensaje = r
            self.trabajando = False
            informar(self, "Protección del sistema", mensaje, error=not ok)
            self.cargar()

        en_fondo(lambda _: rest.activar_proteccion(), fin, self._fallo)

    def borrar(self):
        e = self.datos
        if e is None or e.error_puntos or not e.viejas or self.trabajando:
            return
        viejas = e.viejas
        if not preguntar(self, "Borrar puntos de restauración", rest.texto_confirmar_borrado(e),
                         si=f"Borrar {len(viejas)}", no="No", peligro=True):
            return
        ids = [i.id for i in viejas]
        self._empezar("Borrando puntos viejos…")

        def fin(r):
            borradas, errores = r
            self.trabajando = False
            texto = ("Puntos viejos borrados. Se conservó el más reciente."
                     if borradas == len(ids) else f"Se borraron {borradas} de {len(ids)}.")
            if errores:
                texto += "\n\nNo se pudo con:\n" + "\n".join(errores[:10])
            informar(self, "Puntos de restauración", texto, error=bool(errores) and not borradas)
            self.cargar()

        en_fondo(lambda avisar: rest.borrar_viejos(ids, avisar), fin, self._fallo,
                 lambda t: self.estado.setText(str(t)), ocupado="Borrar puntos de restauración")


# titulos de la tarjeta de resultados, segun lo que se busco
_TITULOS = {
    "accesos": "Accesos directos rotos",
    "proyectos": "Proyectos y modelos",
    "vhdx": "Discos virtuales",
    "juegos": "Componentes para juegos",
    "extensiones": "Extensiones de navegadores",
    "firmas": "Firmas digitales",
    "duplicados": "Archivos duplicados",
}
# resultados cuya primera columna lleva el icono de Windows de lo que nombra
_CON_ICONO = {"duplicados", "vhdx", "proyectos", "accesos", "firmas"}


class _Icono:
    """Pone el icono de una celda sin disparar itemChanged: esa señal recuenta los marcados y con
    miles de duplicados el recuento por cada icono que llega frenaba la tabla."""
    __slots__ = ("t", "it")

    def __init__(self, t, it):
        self.t, self.it = t, it

    def setIcon(self, ico) -> None:          # noqa: N802  (lo llama iconos_app como a una celda)
        antes = self.t.blockSignals(True)
        try:
            self.it.setIcon(ico)
        finally:
            self.t.blockSignals(antes)


def _si_propio(destino, ico, respaldo: int) -> None:
    """Pone `ico` salvo que sea la inicial de respaldo (en una carpeta se queda la genérica)."""
    if ico is None or ico.isNull() or ico.cacheKey() == respaldo:
        return
    try:
        destino.setIcon(ico)
    except RuntimeError:          # la tabla ya se volvió a llenar
        pass


class PaginaHerramientas(Pagina):
    # nombre de otra seccion a la que llevar. Hoy nadie la emite (se quito el atajo «Uso del disco»)
    # y la ventana ya no la conecta; si vuelve a hacer falta, conectarla en VentanaPrincipal._crear.
    ir_a = Signal(str)
    # cambio algo de la proteccion (puntos de restauracion o revision de discos) despues de la
    # primera lectura: el Panel vuelve a leer su ficha «Protección»
    proteccion_cambio = Signal()

    def __init__(self):
        super().__init__("Herramientas", "", seccion="herramientas")
        self.admin = sistema.es_admin()
        self.b_reparar = boton("Reparar")
        self.b_componentes = boton("Limpiar")
        self.b_discos = boton("Optimizar")
        self.b_compact = boton("Revisar")
        self.b_exportar = boton("Exportar…")
        self.b_importar = boton("Importar…")
        self.b_accesos = boton("Buscar")
        self.b_proyectos = boton("Buscar")
        self.b_otra = boton("Otra carpeta…")
        self.b_vhdx = boton("Revisar")
        self.b_onedrive = boton("Elegir carpeta…")
        self.b_conservar = boton("Ver lista")
        self.b_sonido = boton("Sin sonido")
        self.b_internet = boton("Sin internet")
        self.b_juegos = boton("Juegos que no abren")
        self.b_salud = boton("Revisar")
        self.b_chkdsk = boton("Buscar errores")
        self.b_ext = boton("Ver")
        self.b_firmas = boton("Revisar")
        self.b_duplicados = boton("Buscar")
        self.b_dup_otra = boton("Otra carpeta…")
        self.b_sonido.setToolTip("Reinicia los servicios de audio de Windows.")
        self.b_internet.setToolTip("Borra la lista de direcciones guardadas (caché DNS) y restablece la red "
                                   "de Windows. Hay que reiniciar al terminar.")
        self.b_juegos.setToolTip("Revisa e instala los componentes que piden muchos juegos (Visual C++ y "
                                 "DirectX). Suelen faltar cuando un juego avisa que no encuentra una DLL.")
        self.b_chkdsk.setToolTip("Revisa que el índice de archivos de cada disco no tenga errores (CHKDSK), "
                                 "sin reiniciar.")
        self.b_firmas.setToolTip("Solo lee; no cambia nada.")
        self.b_exportar.setToolTip("Un «nightkeeper.json» junto al instalador se aplica al instalar.")

        sin_admin = "" if self.admin else "Solo como administrador"
        self.restauracion = TarjetaRestauracion(self, self.admin)
        rep, esp, win, cfg = (_tono(k) for k in ("reparar", "espacio", "windows", "config"))
        # lo tecnico (comandos y nombres de Windows) va en el tooltip de la tarjeta
        firmas_t = _herramienta("escudo", "Firmas digitales",
                                "Programas que arrancan con Windows sin firma válida del fabricante, o "
                                "que se ejecutan desde carpetas temporales.", self.b_firmas, tono=rep)
        firmas_t.setToolTip("Servicios, drivers y tareas programadas sin firma válida o que lanzan "
                            "PowerShell o cmd desde AppData o Temp.")
        reparar_t = _herramienta("ventana", "Reparar Windows",
                                 "Revisa y repara archivos dañados de Windows. De 15 a 45 minutos; "
                                 "necesita internet.", self.b_reparar, tono=win)
        reparar_t.setToolTip("DISM /RestoreHealth y después SFC /scannow.")
        profunda_t = _herramienta("basura", "Limpieza profunda de Windows",
                                  "Borra copias viejas que dejan las actualizaciones. De 5 a 20 minutos. "
                                  "Después ya no se pueden desinstalar las actualizaciones instaladas.",
                                  self.b_componentes, tono=win)
        profunda_t.setToolTip("DISM /StartComponentCleanup.")
        optimizar_t = _herramienta("optimizar", "Optimizar discos",
                                   "Ordena los discos duros y prepara el espacio libre de los SSD, como "
                                   "«Optimizar unidades» de Windows.", self.b_discos, tono=win)
        optimizar_t.setToolTip("TRIM en SSD y desfragmentación en discos duros.")
        self.f_salud = _herramienta("disco", "Salud de los discos",
                                    "Temperatura, desgaste y señales de que un disco puede fallar.",
                                    self.b_salud, self.b_chkdsk, tono=rep)
        self.f_salud.setToolTip("Lee los datos SMART que reporta cada disco y los compara con la revisión "
                                "anterior.")
        # «Uso del disco» y «Tema» se quitaron: repetian la seccion Espacio en disco y el boton de tema
        # de la barra de titulo
        grupos = [
            ("Reparar y revisar", "", [
                _herramienta("herramientas", "Reparaciones rápidas", "",
                             self.b_sonido, self.b_internet, self.b_juegos, tono=rep),
                self.f_salud,
                _herramienta("pieza", "Extensiones de navegadores",
                             "Chrome, Edge, Brave, Vivaldi y Firefox. Señala las de fuera de la tienda "
                             "oficial.", self.b_ext, tono=rep),
                _herramienta("enlace", "Accesos directos rotos",
                             "Escritorio y menú Inicio.", self.b_accesos, tono=rep),
            ]),
            ("Recuperar espacio", "", [
                _herramienta("copias", "Archivos duplicados",
                             "1 MB o más en Documentos, Descargas, Escritorio, Imágenes y Videos. Se "
                             "conserva una copia; el resto va a la Papelera.",
                             self.b_duplicados, self.b_dup_otra, tono=esp),
                _herramienta("nube", "OneDrive: solo en la nube",
                             "Libera una carpeta sin borrarla. Cada archivo se descarga al abrirlo.",
                             self.b_onedrive, tono=esp),
            ]),
            ("Sistema", sin_admin, [self.restauracion, optimizar_t]),
            ("Configuración", "", [
                _herramienta("exportar", "Exportar configuración",
                             "Ajustes de NightkeeperPC y, opcional, la lista de programas.",
                             self.b_exportar, self.b_importar, tono=cfg),
                _herramienta("marcador", "Elementos conservados",
                             "Lo que no se vuelve a proponer.", self.b_conservar, tono=cfg),
            ]),
        ]
        # lo que un usuario comun no necesita: reparaciones profundas de Windows (DISM, SFC, CompactOS),
        # firmas y herramientas para programadores. Cerrado por defecto.
        avanzadas = [
            reparar_t, profunda_t,
            _herramienta("comprimir", "Comprimir Windows (CompactOS)",
                         "Comprime los archivos de Windows y libera de 2 a 4 GB. Útil en discos de "
                         "32 o 64 GB. Se puede deshacer.",
                         self.b_compact, tono=win),
            firmas_t,
            _herramienta("codigo", "Proyectos y modelos",
                         "Para programadores: carpetas que se pueden volver a generar (node_modules, "
                         "entornos de Python, compilados, worktrees de git) y modelos de Hugging "
                         f"Face, de proyectos sin cambios en {proyectos.DIAS_VIEJO} días.",
                         self.b_proyectos, self.b_otra, tono=esp),
            _herramienta("caja", "Discos virtuales (WSL, Docker, Podman)",
                         "Recupera el espacio que Linux para Windows (WSL), Docker y Podman no "
                         "devuelven solos. Compactar los apaga.",
                         self.b_vhdx, tono=esp),
        ]

        # con muchas tarjetas no caben en ventanas bajas: el resumen y los cajones se desplazan juntos
        from PySide6.QtWidgets import QScrollArea
        contenido = QWidget()
        # con selector: «background: transparent» suelto se hereda a todos los hijos
        contenido.setObjectName("cajaHerramientas")
        contenido.setStyleSheet("QWidget#cajaHerramientas { background: transparent; }")
        caja = QVBoxLayout(contenido)
        caja.setContentsMargins(0, 0, 4, 4)
        caja.setSpacing(0)               # las tarjetas ya dejan su margen de sombra (16 px visibles)
        caja.addLayout(self._armar_resumen())
        for titulo, nota, tarjetas in grupos:
            caja.addLayout(_grupo(titulo, nota))
            caja.addSpacing(6)
            caja.addLayout(_rejilla(tarjetas))

        # grupo «Avanzado»: encabezado con «Mostrar ▾ / Ocultar ▴»; recuerda si se dejo abierto
        cab = _grupo("Avanzado", "Reparaciones profundas y herramientas para programadores")
        self.b_avanzado = boton("Mostrar ▾", fantasma=True)
        self.b_avanzado.setCheckable(True)
        self.b_avanzado.setToolTip("Reparar Windows (DISM y SFC), limpieza profunda, comprimir Windows, "
                                   "firmas digitales, proyectos y modelos, y discos virtuales.")
        cab.addWidget(self.b_avanzado, 0, Qt.AlignVCenter)
        caja.addLayout(cab)
        self.avanzado = QWidget()
        self.avanzado.setObjectName("avanzadoHerramientas")
        self.avanzado.setStyleSheet("QWidget#avanzadoHerramientas { background: transparent; }")
        av = QVBoxLayout(self.avanzado)
        av.setContentsMargins(0, 0, 0, 0)
        av.setSpacing(0)
        av.addSpacing(6)
        av.addLayout(_rejilla(avanzadas))
        caja.addWidget(self.avanzado)
        abierto = leer_avanzado()
        self.b_avanzado.setChecked(abierto)
        self._ver_avanzado(abierto, guardar=False)
        self.b_avanzado.toggled.connect(self._ver_avanzado)
        caja.addStretch(1)
        self.desplazar = QScrollArea()
        self.desplazar.setWidgetResizable(True)
        self.desplazar.setFrameShape(QFrame.NoFrame)
        self.desplazar.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.desplazar.setStyleSheet("QScrollArea { background: transparent; }")
        self.desplazar.viewport().setObjectName("vistaHerramientas")
        self.desplazar.viewport().setStyleSheet("QWidget#vistaHerramientas { background: transparent; }")
        self.desplazar.setWidget(contenido)
        self.desplazar.setMinimumHeight(120)
        self.capa.addWidget(self.desplazar, 1)

        # resultado de la ultima herramienta: tabla, informe o estado vacio, en una tarjeta blanca
        self.zona = Tarjeta(relleno=16)
        arriba = QHBoxLayout()
        arriba.setSpacing(10)
        self.titulo_zona = _texto("Resultado", tam=tema.T_GRANDE, peso=600)
        self.titulo_zona.setWordWrap(False)
        self.b_cerrar = boton("Cerrar", fantasma=True)
        arriba.addWidget(self.titulo_zona, 1)
        arriba.addWidget(self.b_cerrar)
        self.zona.capa.addLayout(arriba)
        self.t = tabla(["Qué", "Tamaño", "Detalle"], estirar=0)
        self.t.setIconSize(QSize(20, 20))          # filas de 44 px: a la altura del texto
        self.t.hide()
        self.vacio = EstadoVacio("", mascota=64)
        self.vacio.layout().setContentsMargins(8, 0, 8, 4)
        self.vacio.hide()
        self.b_accion = boton("", peligro=True)
        self.b_accion.hide()
        self.resumen = QLabel("")
        self.resumen.setObjectName("caption")
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.hide()
        self.zona.capa.addWidget(self.t, 1)
        self.zona.capa.addWidget(self.vacio, 1)
        self.zona.capa.addWidget(self.log, 1)
        fila = QHBoxLayout()
        fila.setSpacing(10)
        fila.addWidget(self.resumen, 1)
        fila.addWidget(self.b_accion)
        self.zona.capa.addLayout(fila)
        self.zona.setMinimumHeight(190)
        # mismo borde derecho que las tarjetas de arriba (que dejan sitio a la barra de desplazamiento)
        self.zona_caja = QWidget()
        orilla = QHBoxLayout(self.zona_caja)
        orilla.setContentsMargins(0, 0, self.desplazar.verticalScrollBar().sizeHint().width() + 4, 0)
        orilla.addWidget(self.zona)
        self.zona_caja.hide()
        self.capa.addWidget(self.zona_caja, 2)
        self.terminar_capa()

        self.modo = ""
        self.elementos: list = []
        self.b_reparar.clicked.connect(self.reparar)
        self.b_componentes.clicked.connect(self.componentes)
        self.b_discos.clicked.connect(self.optimizar)
        self.b_compact.clicked.connect(self.compact)
        self.b_exportar.clicked.connect(self.exportar)
        self.b_importar.clicked.connect(self.importar)
        self.b_accesos.clicked.connect(self.buscar_accesos)
        self.b_proyectos.clicked.connect(lambda: self.buscar_proyectos(None))
        self.b_otra.clicked.connect(self.otra_carpeta)
        self.b_vhdx.clicked.connect(self.buscar_vhdx)
        self.b_onedrive.clicked.connect(self.onedrive)
        self.b_conservar.clicked.connect(self.ver_conservar)
        self.b_sonido.clicked.connect(self.sonido)
        self.b_internet.clicked.connect(self.internet)
        self.b_juegos.clicked.connect(self.juegos)
        self.b_salud.clicked.connect(self.salud)
        self.b_chkdsk.clicked.connect(self.chkdsk)
        self.b_ext.clicked.connect(self.ver_extensiones)
        self.b_firmas.clicked.connect(self.ver_firmas)
        self.b_duplicados.clicked.connect(lambda: self.buscar_duplicados(None))
        self.b_dup_otra.clicked.connect(self.duplicados_otra)
        self.b_accion.clicked.connect(self.accion)
        self.b_cerrar.clicked.connect(self.cerrar_resultado)
        self.t.itemChanged.connect(lambda *_: self._contar())
        self._bloquear(False)
        self._dato_salud_guardada()
        self._restauracion_leida = False

    # ------------------------------------------------------------ resumen de arriba
    def _armar_resumen(self) -> QHBoxLayout:
        """Fila bento de arriba: la tarjeta grande con los puntos de restauración (la red de seguridad
        de todo lo demás) y una alta: la salud de los discos."""
        fila = QHBoxLayout()
        fila.setSpacing(0)

        self.hero = Tarjeta(relleno=24)
        self.hero.capa.setSpacing(10)
        arriba = QHBoxLayout()
        arriba.setSpacing(10)
        rotulo = _texto("Puntos de restauración", "rotulo")
        rotulo.setWordWrap(False)       # con ajuste, la fila lo partia en dos lineas sobrando espacio
        rotulo.setToolTip("Copias del estado de Windows para volver atrás si algo falla. Tus documentos "
                          "no se tocan.")
        arriba.addWidget(rotulo, 0, Qt.AlignVCenter)
        arriba.addStretch(1)
        self.hero_pastilla = QLabel("")
        self.hero_pastilla.hide()
        arriba.addWidget(self.hero_pastilla, 0, Qt.AlignVCenter)
        self.hero.capa.addLayout(arriba)
        self.cifra = Cifra("…", "Leyendo…", tam=tema.T_CIFRA_XL)
        self.cifra.texto.setMaximumWidth(620)
        self.hero.capa.addWidget(self.cifra)
        self.hero.capa.addStretch(1)
        abajo = QHBoxLayout()
        abajo.setSpacing(8)
        self.b_ver_puntos = boton("Ver puntos", fantasma=True, icono="flecha")
        self.b_ver_puntos.setLayoutDirection(Qt.RightToLeft)          # la flecha va despues del texto
        self.b_ver_puntos.clicked.connect(self.ir_a_restauracion)
        abajo.addWidget(self.b_ver_puntos)
        abajo.addStretch(1)
        self.hero.capa.addLayout(abajo)
        fila.addWidget(self.hero, 3)

        columna = QVBoxLayout()
        columna.setSpacing(0)
        self.c_discos = Tarjeta(relleno=24, clicable=True)
        self.c_discos.setToolTip("Revisar la salud de los discos")
        self.c_discos.setAccessibleName("Salud de los discos")
        self.cifra_discos = self._alta(self.c_discos, "Salud de los discos", "disco", _tono("reparar"))
        self.c_discos.pulsada.connect(self.ir_a_salud)
        columna.addWidget(self.c_discos, 1)
        fila.addLayout(columna, 2)
        return fila

    @staticmethod
    def _alta(tarjeta: Tarjeta, rotulo: str, icono: str, tono) -> Cifra:
        """Tarjeta alta de la fila de arriba, con el mismo orden que la grande: rótulo arriba (con su
        icono a la derecha) y debajo la cifra. Antes la cifra iba centrada y dejaba un hueco arriba y
        abajo al quedarse sola en la columna."""
        arriba = QHBoxLayout()
        arriba.setSpacing(10)
        et = _texto(rotulo, "rotulo")
        et.setWordWrap(False)
        arriba.addWidget(et, 0, Qt.AlignVCenter)
        arriba.addStretch(1)
        tarjeta.icono = _icono(icono, 36, tono)
        arriba.addWidget(tarjeta.icono, 0, Qt.AlignVCenter)
        tarjeta.capa.setSpacing(10)
        tarjeta.capa.addLayout(arriba)
        cifra = Cifra("…", "Leyendo…", tam=tema.T_CIFRA_L)
        tarjeta.capa.addWidget(cifra)
        tarjeta.capa.addStretch(1)
        return cifra

    def resumen_restauracion(self, e: rest.Estado | None, fallo: str = ""):
        """La cifra protagonista: cuántos puntos de restauración hay (o por qué no se sabe)."""
        if e is not None:
            if getattr(self, "_restauracion_resumida", False):   # la primera lectura no cambia nada
                self.proteccion_cambio.emit()
            self._restauracion_resumida = True
        self.hero_pastilla.hide()
        self.b_ver_puntos.setText("Activar la protección" if e is not None and e.protegido is False
                                  else "Ver puntos")
        if e is None:
            self.cifra.poner("Sin leer", fallo or "Leyendo…", tema.TENUE)
            return
        if e.protegido is True:
            _pastilla(self.hero_pastilla, "Protección activada", "ok",
                      "Windows guarda puntos de restauración del disco C:.")
        elif e.protegido is False:
            _pastilla(self.hero_pastilla, "Protección desactivada", "aviso",
                      "Windows no guarda puntos de restauración del disco C:.")
        if e.protegido is False and not e.puntos:
            self.cifra.poner("Desactivada", "Sin puntos a los que volver si algo falla.", tema.AMBAR)
        elif e.error_puntos:
            texto = ("Necesita permisos de administrador: usa «Reabrir como administrador», arriba a la derecha."
                     if not self.admin else "Windows no permitió leer la lista.")
            self.cifra.poner("Sin leer", texto, tema.TENUE)
        elif not e.puntos:
            self.cifra.poner("0 puntos", "Conviene crear uno antes de tocar drivers.", tema.AMBAR)
        else:
            reciente = _hace(e.puntos[0].fecha)
            self.cifra.poner(rest.texto_cantidad(len(e.puntos)),
                             f"El más reciente es {reciente}." if reciente else "", "")
        self.cifra.setToolTip(_comas(rest.texto_espacio(e)) if e.protegido is not False or e.usado else "")

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._acomodar_alto()

    def _acomodar_alto(self):
        """En ventanas bajas la cifra protagonista baja de 64 a 40 px para dejar ver las herramientas.
        Se mira el alto del visor (Desplazable), no el de la pagina, que puede ser mas alta."""
        visor = self.parentWidget()
        alto = visor.height() if visor is not None else self.height()
        compacto = alto < 700
        if getattr(self, "_compacto", None) is compacto:
            return
        self._compacto = compacto
        self._ajustar_zona()
        self.cifra.valor.setFont(tema.fuente(tema.T_CIFRA_L if compacto else tema.T_CIFRA_XL, 600, -1.5))
        self.hero.relleno(18 if compacto else 24)
        self.hero.capa.setSpacing(6 if compacto else 10)
        self.c_discos.relleno(18 if compacto else 24)
        self.c_discos.capa.setSpacing(6 if compacto else 10)
        self.cifra_discos.valor.setFont(tema.fuente(tema.T_CIFRA_M if compacto else tema.T_CIFRA_L, 600,
                                                    -0.5 if compacto else -1.5))

    def showEvent(self, e):
        super().showEvent(e)
        self._acomodar_alto()
        if not self._restauracion_leida:      # se lee al abrir la seccion, no al arrancar la app
            self._restauracion_leida = True
            self.restauracion.cargar()

    def ir_a_restauracion(self):
        """Lleva a la tarjeta «Puntos de restauración» (para enlazarla desde el Panel)."""
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0, lambda: self.desplazar.ensureWidgetVisible(self.restauracion, 0, 40))

    def _ver_avanzado(self, abierto: bool, guardar: bool = True):
        """Abre o cierra el grupo «Avanzado». Al abrirlo con un clic, lo trae a la vista."""
        self.avanzado.setVisible(abierto)
        self.b_avanzado.setText("Ocultar ▴" if abierto else "Mostrar ▾")
        self.b_avanzado.setAccessibleName("Ocultar avanzado" if abierto else "Mostrar avanzado")
        if not guardar:
            return
        guardar_avanzado(abierto)
        if abierto:
            from PySide6.QtCore import QTimer
            QTimer.singleShot(0, lambda: self.desplazar.ensureWidgetVisible(self.avanzado, 0, 40))

    # ------------------------------------------------------------ salud de los discos
    def _dato_salud_guardada(self):
        """Salud de los discos segun la ultima revision guardada (lectura local, sin PowerShell)."""
        from ..core import salud
        try:
            h = salud.historial()
            alertas = salud.ultima_alerta() if h else []
        except Exception:     # noqa: BLE001
            h, alertas = [], []
        if not h or not h[-1].get("discos"):     # sin revision guardada (o sin discos en ella)
            self.cifra_discos.poner("Sin revisar", "Clic para revisarlos", tema.TENUE)
            self.c_discos.setToolTip("Sin revisiones guardadas. Clic para revisar.")
            return
        self._poner_salud(alertas, str(h[-1].get("fecha", "")))

    def _poner_salud(self, alertas: list[str], revisado: str = ""):
        """`revisado`: fecha guardada de la revision («2026-12-06T21:48:10»); vacio = recien revisados."""
        cuando = (f"Según la revisión {en_frase(fecha(revisado, hora=False), de=True)}" if revisado
                  else "Revisados ahora")
        if alertas:
            self.cifra_discos.poner(f"{len(alertas)} con aviso", cuando, tema.AMBAR)
            self.c_discos.setToolTip(f"Con aviso: {', '.join(alertas)}\nClic para revisar otra vez.")
        else:
            self.cifra_discos.poner("Sanos", cuando, tema.VERDE)
            self.c_discos.setToolTip("Clic para revisar otra vez.")

    # ------------------------------------------------------------ comunes
    def _bloquear(self, si: bool):
        for b in (self.b_reparar, self.b_discos, self.b_componentes, self.b_vhdx, self.b_sonido,
                  self.b_internet, self.b_juegos, self.b_salud, self.b_chkdsk, self.b_compact):
            b.setEnabled(not si and self.admin)
            if not self.admin:
                b.setToolTip("Necesita permisos de administrador: usa «Reabrir como administrador», arriba a la derecha.")
        for b in (self.b_accesos, self.b_proyectos, self.b_otra, self.b_onedrive, self.b_conservar,
                  self.b_accion, self.b_ext, self.b_firmas, self.b_duplicados, self.b_dup_otra):
            b.setEnabled(not si)
        self.b_cerrar.setEnabled(not si)

    def _abrir_zona(self, titulo: str, que: QWidget | None):
        """Muestra la tarjeta de resultado con uno solo de: tabla, informe o estado vacio."""
        self.titulo_zona.setText(titulo)
        for w in (self.t, self.log, self.vacio):
            w.setVisible(w is que)
        self.zona_caja.show()
        self._ajustar_zona()

    def _ajustar_zona(self):
        """Con poco alto (1060x560) el resultado se queda con todo el espacio y las herramientas
        vuelven con «Volver a las herramientas»; con alto de sobra se ven las dos cosas."""
        abierto = not self.zona_caja.isHidden()
        solo = abierto and bool(getattr(self, "_compacto", False))
        self.desplazar.setVisible(not solo)
        self.b_cerrar.setText("Volver a las herramientas" if solo else "Cerrar")

    def cerrar_resultado(self):
        self.zona_caja.hide()
        self._ajustar_zona()
        self.modo = ""
        self.elementos = []
        self.b_accion.hide()
        self.resumen.setText("")

    def _ver_log(self, texto: str, titulo: str = ""):
        self.b_accion.hide()
        self.resumen.setText("")
        if not titulo:              # sin titulo nuevo: el de la tarea que sigue en curso, o «Resultado»
            abierto = not self.zona_caja.isHidden() and not self.log.isHidden()
            titulo = self.titulo_zona.text() if abierto else "Resultado"
        self._abrir_zona(titulo, self.log)
        self.log.setPlainText(texto)

    def _vacio(self, titulo: str, texto: str = "", encabezado: str = ""):
        """Nada que mostrar: el buho con una frase amable, en lugar de una tabla vacia."""
        self.modo = ""
        self.elementos = []
        self.b_accion.hide()
        self.resumen.setText("")
        self.vacio.poner(titulo, texto, "")
        self._abrir_zona(encabezado or "Resultado", self.vacio)

    def _fallo(self, t):
        self._bloquear(False)
        self.mostrar_fallo(t)

    def _mostrar_tabla(self, modo: str, filas: list[tuple], accion: str):
        """filas: (elemento, texto, tamano, detalle, marcado). Sin grupos, de la mas grande a la mas chica."""
        if modo in ("proyectos", "vhdx"):
            filas = sorted(filas, key=lambda f: f[2] or 0, reverse=True)
        self.modo = modo
        self.elementos = [f[0] for f in filas]
        self.t.blockSignals(True)
        self.t.setRowCount(len(filas))
        for i, (_, texto, tam, detalle, marcado) in enumerate(filas):
            self.t.setItem(i, 0, celda(texto, check=marcado, tooltip=texto))
            self.t.setItem(i, 1, celda(_tam(tam) if tam else "—", orden=tam, derecha=True))
            self.t.setItem(i, 2, celda(detalle, tooltip=detalle))
        self.t.blockSignals(False)
        self._abrir_zona(_TITULOS.get(modo, "Resultado"), self.t)
        self._iconos(modo)
        self.b_accion.setText(accion)
        # rojo solo si borra algo; instalar, compactar o abrir son la accion principal de la tarjeta
        destructiva = modo in ("accesos", "proyectos", "duplicados")
        self.b_accion.setProperty("peligro", destructiva)
        self.b_accion.setProperty("principal", not destructiva)
        self.b_accion.style().unpolish(self.b_accion)
        self.b_accion.style().polish(self.b_accion)
        self.b_accion.show()
        self._contar()

    def _iconos(self, modo: str):
        """Icono de Windows en la primera columna, sin frenar la tabla (llega después):
        duplicados y discos virtuales por tipo de archivo, proyectos y modelos con el de su carpeta,
        accesos rotos con el del acceso y firmas con el del programa que corre."""
        if modo not in _CON_ICONO:
            return
        from .pagina_espacio import TAM_ICONO, icono_generico, pedir_iconos_archivos
        celdas = [(self.t.item(i, 0), e) for i, e in enumerate(self.elementos)]
        celdas = [(_Icono(self.t, it), e) for it, e in celdas if it is not None]
        if modo in ("duplicados", "vhdx"):
            pedir_iconos_archivos([(d, getattr(e, "ruta", "")) for d, e in celdas])
            return
        from . import iconos_app
        for d, e in celdas:
            ruta = str(getattr(e, "ruta", "") or "")
            if modo == "proyectos":
                # la carpeta de dependencias o del modelo: si no llega el suyo, el de carpeta
                d.setIcon(icono_generico(True))
                nombre = getattr(e, "proyecto", "") or Path(ruta).name
                respaldo = iconos_app.respaldo(nombre, TAM_ICONO).cacheKey()
                iconos_app.pedir(lambda ico, d=d, r=respaldo: _si_propio(d, ico, r),
                                 ruta or None, nombre, TAM_ICONO)
            else:
                nombre = getattr(e, "nombre", "") or Path(ruta).stem
                iconos_app.pedir(d, ruta or None, nombre, TAM_ICONO)

    def _marcados(self) -> list:
        return [e for i, e in enumerate(self.elementos)
                if self.t.item(i, 0).checkState() == Qt.Checked]

    def _contar(self):
        if not self.elementos:
            return
        m = self._marcados()
        tam = sum(getattr(e, "tamano", 0) for e in m)
        self.resumen.setText(f"{len(m)} de {len(self.elementos)} marcados"
                             + (f" · {_tam(tam)}" if tam else ""))

    def accion(self):
        {"accesos": self.borrar_accesos, "proyectos": self.borrar_proyectos,
         "vhdx": self.compactar, "juegos": self.instalar_juegos,
         "extensiones": self.quitar_extensiones, "firmas": self.ubicar_firmas,
         "duplicados": self.borrar_duplicados}.get(self.modo, lambda: None)()

    # ------------------------------------------------------------ Windows
    def reparar(self):
        if not preguntar(self, "Reparar Windows",
                         "Tarda de 15 a 45 minutos. La PC se puede seguir usando. ¿Empezar?",
                         si="Empezar"):
            return
        self._bloquear(True)
        self.ocupado("Preparando…")
        self._ver_log("En curso…", "Reparar Windows")
        en_fondo(lambda avisar: her.reparar_windows(avisar), self._reparado, self._fallo,
                 lambda t: self.estado.setText(t), ocupado="Reparar Windows")

    def _reparado(self, texto):
        self._bloquear(False)
        self.libre("Reparación terminada.")
        self._ver_log(texto + "\n\nSi se repararon archivos, reinicia la PC.")

    def componentes(self):
        if not preguntar(self, "Limpieza profunda de Windows",
                         "Tarda de 5 a 20 minutos. Después no se podrán desinstalar las "
                         "actualizaciones de Windows ya instaladas. ¿Empezar?", si="Empezar"):
            return
        self._bloquear(True)
        self.ocupado("Borrando copias viejas de las actualizaciones…")
        self._ver_log("En curso…", "Limpieza profunda de Windows")

        def trabajo(avisar):
            antes = historial.libre()
            texto = discos.limpiar_componentes(avisar)
            liberado = max(0, historial.libre() - antes)
            historial.registrar("Herramientas", liberado, antes, ["Componentes viejos de Windows"])
            return f"{texto}\n\nEspacio recuperado: {_tam(liberado)}"

        en_fondo(trabajo, lambda t: (self._bloquear(False), self.libre("Limpieza terminada."), self._ver_log(t)),
                 self._fallo, lambda t: self.estado.setText(t), ocupado="Limpieza profunda de Windows")

    def exportar(self):
        from ..core import configuracion
        ruta, _ = QFileDialog.getSaveFileName(self, "Guardar configuración",
                                              str(perfil.carpeta("Desktop") / "nightkeeper.json"),
                                              "Configuración (*.json)")
        if not ruta:
            return
        if not preguntar(self, "Exportar", "¿Incluir la lista de programas instalados? En la otra PC "
                         "se pueden reinstalar con winget.",
                         si="Incluir programas", no="Solo la configuración"):
            self._guardar_export(ruta, None)
            return
        self.ocupado("Armando la lista de programas con winget…")
        from ..core import programas
        en_fondo(lambda _: programas.instalados(), lambda lista: self._elegir_export(ruta, lista),
                 self._fallo)

    def _elegir_export(self, ruta, lista):
        from .dialogos import DialogoElegir
        self.libre("")
        d = DialogoElegir(self, "Programas para la otra PC",
                          f"{len(lista)} programas que winget puede reinstalar. Las dependencias "
                          "(Visual C++, runtimes, WebView…) van desmarcadas: cada programa instala "
                          "las suyas.",[(p.nombre, p.id, p.marcado) for p in lista],
                          si="Guardar")
        if d.exec():
            self._guardar_export(ruta, [lista[i] for i in d.elegidos()])

    def _guardar_export(self, ruta, lista):
        from ..core import configuracion
        try:
            configuracion.exportar(Path(ruta), lista)
        except Exception as e:     # noqa: BLE001
            informar(self, "Exportar", str(e), error=True)
            return
        extra = f"\n\nIncluye {len(lista)} programas para reinstalar." if lista else ""
        informar(self, "Exportar", f"Guardado en:\n{ruta}{extra}\n\nEn otra PC: cópialo junto a "
                 "«Instalar NightkeeperPC.exe» como nightkeeper.json (se aplica al instalar) o ábrelo "
                 "con «Importar…».")

    def importar(self):
        from ..core import configuracion
        ruta, _ = QFileDialog.getOpenFileName(self, "Elegir configuración", str(perfil.carpeta("Desktop")),
                                              "Configuración (*.json)")
        if not ruta or not preguntar(self, "Importar", "La configuración de esta PC se reemplazará por la "
                                     "del archivo (limpieza, perfiles, privacidad, reglas de "
                                     "actualización y mantenimiento). ¿Continuar?", si="Importar"):
            return
        self.ocupado("Importando…")

        def fin(hecho):
            self.libre("Configuración importada.")
            informar(self, "Importar", "\n".join(hecho) or "El archivo no contiene configuración.")
            self.reinstalar_programas(Path(ruta))

        en_fondo(lambda _: configuracion.importar(Path(ruta)), fin, self._fallo)

    def reinstalar_programas(self, ruta: Path):
        """Instala con winget los programas de nightkeeper.json que falten en esta PC."""
        from ..core import actualizador, configuracion, programas
        try:
            lista = configuracion.programas_del_archivo(ruta)
        except (OSError, ValueError) as e:
            self.mostrar_fallo(str(e))
            return
        if not lista:
            return
        if not actualizador.disponible():
            self.mostrar_fallo("winget no está instalado. Se instala con «Instalador de aplicación» "
                               "desde Microsoft Store.")
            return
        self.ocupado("Comprobando programas instalados…")
        en_fondo(lambda _: programas.faltantes(lista), self._elegir_reinstalar, self._fallo)

    def _elegir_reinstalar(self, faltan):
        from ..core import programas
        from .dialogos import DialogoElegir
        if not faltan:
            self.libre("Todos los programas del archivo ya están instalados.")
            return
        self.libre("")
        d = DialogoElegir(self, "Reinstalar programas",
                          f"Faltan {len(faltan)} programas del archivo. Se instalan con winget uno por "
                          "uno, sin asistentes. Puede tardar.",
                          [(p.nombre, p.id, True) for p in faltan], si="Instalar")
        if not d.exec():
            return
        elegidos = [faltan[i] for i in d.elegidos()]
        if not elegidos:
            return
        self._bloquear(True)
        self.ocupado("Instalando programas…")
        self._ver_log(f"Instalando {len(elegidos)} programas…", "Reinstalar programas")
        en_fondo(lambda avisar: programas.informe(programas.instalar(elegidos, avisar)),
                 lambda t: (self._bloquear(False), self.libre("Instalación terminada."), self._ver_log(t)),
                 self._fallo, lambda t: self.estado.setText(t))

    def compact(self):
        activo = her.compactos_activo()
        conviene, razon = her.compactos_conviene()
        if activo:
            texto, si = ("Windows ya está comprimido. ¿Descomprimirlo? Vuelve a ocupar de 2 a 4 GB."
                         "\n\n" + razon), "Descomprimir"
        else:
            texto, si = (razon + "\n\nTarda de 10 a 30 minutos; la PC se puede seguir usando. "
                         "Se puede deshacer desde esta misma herramienta. ¿Comprimir?"), "Comprimir"
        if not preguntar(self, "Comprimir Windows", texto, si=si):
            return
        self._bloquear(True)
        self.ocupado("En curso…")
        self._ver_log("En curso…", "Comprimir Windows")
        en_fondo(lambda avisar: her.compactos(not activo, avisar),
                 lambda t: (self._bloquear(False), self.libre(""), self._ver_log(t)),
                 self._fallo, lambda t: self.estado.setText(t), ocupado="Comprimir Windows")

    def optimizar(self):
        self._bloquear(True)
        self.ocupado("Optimizando…")
        en_fondo(lambda avisar: her.optimizar_discos(avisar),
                 lambda t: (self._bloquear(False), self.libre("Discos optimizados."),
                            self._ver_log(t, "Optimizar discos")),
                 self._fallo, lambda t: self.estado.setText(t))

    # ------------------------------------------------------------ accesos rotos
    def buscar_accesos(self):
        self._bloquear(True)
        self.ocupado("Revisando accesos directos…")
        en_fondo(lambda _: her.buscar_accesos_rotos(), self._accesos, self._fallo)

    def _accesos(self, rotos):
        self._bloquear(False)
        if not rotos:
            self._vacio("Sin accesos rotos", "", _TITULOS["accesos"])
            self.libre("")
            return
        self._mostrar_tabla("accesos", [(r, r.ruta, 0, f"Apuntaba a {r.destino}", True) for r in rotos],
                            "Mover a la Papelera")
        self.libre(f"{len(rotos)} accesos directos rotos.")

    def borrar_accesos(self):
        elegidos = [r.ruta for r in self._marcados()]
        if not elegidos:
            return
        r = sistema.a_la_papelera(elegidos)
        informar(self, "Accesos directos", texto_papelera(r, len(elegidos)), error=not r)
        self.buscar_accesos()

    # ------------------------------------------------------------ proyectos
    def otra_carpeta(self):
        c = QFileDialog.getExistingDirectory(self, "Carpeta de proyectos")
        if c:
            self.buscar_proyectos([Path(c)])

    def buscar_proyectos(self, carpetas):
        self._bloquear(True)
        self.ocupado("Buscando proyectos…")
        self.ultimas = carpetas
        en_fondo(lambda avisar: proyectos.buscar(carpetas, avisar), self._proyectos, self._fallo,
                 lambda t: self.estado.setText(t[:140]))

    def _proyectos(self, cands):
        self._bloquear(False)
        if not cands:
            self._vacio("Nada que quitar", "", _TITULOS["proyectos"])
            self.libre("")
            return
        tipos = {"dependencias": "", "worktree": "Worktree · ", "modelo": "Modelo · "}
        filas = []
        for c in cands:
            texto = f"{tipos[c.tipo]}{c.proyecto} · {c.ruta}" if c.tipo != "modelo" else f"Modelo · {c.proyecto}"
            edad = f"sin tocar hace {c.dias} días · " if c.dias < 9999 else ""
            filas.append((c, texto, c.tamano, edad + c.detalle, c.marcado))
        self._mostrar_tabla("proyectos", filas, "Borrar los marcados")
        self.libre("")

    def borrar_proyectos(self):
        elegidos = self._marcados()
        if not elegidos:
            return
        from PySide6.QtWidgets import QMessageBox
        modelos = [c for c in elegidos if c.tipo == "modelo"]
        otros = [c for c in elegidos if c.tipo != "modelo"]
        tam = _tam
        partes = []
        if otros:
            partes.append(f"Se borrarán {len(otros)} carpetas ({tam(sum(c.tamano for c in otros))}) "
                          "de forma definitiva, sin pasar por la Papelera: se pueden regenerar. Los "
                          "worktrees se quitan con git y solo si no tienen cambios pendientes.")
        if modelos:
            partes.append(f"{len(modelos)} modelos de Hugging Face ({tam(sum(c.tamano for c in modelos))}) "
                          "van a la Papelera; se pueden recuperar de ahí sin volver a descargarlos.")
        m = QMessageBox(QMessageBox.Warning, "Borrar",
                        "\n\n".join(partes) + "\n\n¿Guardar también los desmarcados en «conservar» "
                        "para que no vuelvan a aparecer?", parent=self)
        b_conservar = m.addButton("Borrar y conservar el resto", QMessageBox.AcceptRole)
        b_solo = m.addButton("Solo borrar", QMessageBox.AcceptRole)
        b_no = m.addButton("Cancelar", QMessageBox.RejectRole)
        for b in (b_conservar, b_solo):
            b.setProperty("peligro", True)
        m.setDefaultButton(b_no)          # Enter y Escape no borran nada
        m.setEscapeButton(b_no)
        m.exec()
        if m.clickedButton() not in (b_conservar, b_solo):
            return
        conservar = m.clickedButton() is b_conservar
        # aparte y con «No» por defecto: borrar los modelos para siempre solo si se pide claramente
        modelos_definitivo = bool(modelos) and preguntar(
            self, "Modelos de Hugging Face",
            f"¿Borrar para siempre los {len(modelos)} modelos en lugar de moverlos a la Papelera?\n\n"
            "El espacio se libera de inmediato, pero si se vuelven a necesitar hay que descargarlos "
            "otra vez (varios GB). Con «No», van a la Papelera.",
            si="Borrar para siempre", no="No, a la Papelera", peligro=True)
        if conservar:
            marcados = {id(c) for c in elegidos}
            historial.conservar([(c.clave, f"{c.proyecto}: {c.ruta}", "Proyectos y modelos")
                                 for c in self.elementos if id(c) not in marcados])
        self._bloquear(True)
        self.ocupado("Borrando…")

        def trabajo(avisar):
            antes = historial.libre()
            liberado, errores = proyectos.borrar(elegidos, avisar, modelos_definitivo=modelos_definitivo)
            historial.registrar("Herramientas", liberado, antes, [c.ruta for c in elegidos])
            return liberado, errores

        def fin(r):
            liberado, errores = r
            self._bloquear(False)
            texto = f"Se liberaron {_tam(liberado)}."
            if errores:
                texto += "\n\nNo se pudo con:\n" + "\n".join(errores[:15])
            informar(self, "Proyectos y modelos", texto, error=bool(errores) and not liberado)
            self.buscar_proyectos(getattr(self, "ultimas", None))

        en_fondo(trabajo, fin, self._fallo, lambda t: self.estado.setText(t[:140]))

    # ------------------------------------------------------------ discos virtuales
    def buscar_vhdx(self):
        self._bloquear(True)
        self.ocupado("Buscando discos virtuales…")
        en_fondo(lambda _: discos.discos_virtuales(), self._vhdx, self._fallo)

    def _vhdx(self, lista):
        self._bloquear(False)
        if not lista:
            self._vacio("Sin discos virtuales", "", _TITULOS["vhdx"])
            self.libre("")
            return
        self._mostrar_tabla("vhdx", [(d, d.nombre, d.tamano, d.ruta, True) for d in lista],
                            "Compactar los marcados")
        self.libre(f"{len(lista)} disco{'s' if len(lista) != 1 else ''} virtual{'es' if len(lista) != 1 else ''}.")

    def compactar(self):
        elegidos = self._marcados()
        if not elegidos or not preguntar(
                self, "Compactar", "Se apagará Linux para Windows (WSL) y, con él, Docker, Podman y "
                "las distros de Linux. "
                "Guarda el trabajo abierto en ellos y respalda las bases de datos de contenedores.\n\n"
                "¿Continuar?", si="Compactar"):
            return
        self._bloquear(True)
        self.ocupado("Compactando…")
        self._ver_log("Compactando… varios minutos por disco.", _TITULOS["vhdx"])

        def trabajo(avisar):
            antes = historial.libre()
            recuperado, informe = discos.compactar(elegidos, avisar)
            historial.registrar("Herramientas", recuperado, antes, [d.nombre for d in elegidos])
            return f"Recuperado: {_tam(recuperado)}\n\n{informe}"

        en_fondo(trabajo, lambda t: (self._bloquear(False), self.libre("Compactación terminada."),
                                     self._ver_log(t)),
                 self._fallo, lambda t: self.estado.setText(t))

    # ------------------------------------------------------------ OneDrive
    def onedrive(self):
        raices = discos.raices_onedrive()
        if not raices:
            informar(self, "OneDrive", "OneDrive no está configurado en este usuario.")
            return
        c = QFileDialog.getExistingDirectory(self, "Carpeta de OneDrive para dejar solo en la nube",
                                             str(raices[0]))
        if not c:
            return
        carpeta = Path(c)
        if not discos.en_onedrive(carpeta):
            informar(self, "OneDrive", "Esa carpeta no está dentro de OneDrive.", error=True)
            return
        if not preguntar(self, "OneDrive", f"«{carpeta.name}» quedará solo en la nube. No se borra "
                         "nada; cada archivo se descarga al abrirlo.\n\n¿Continuar?",
                         si="Liberar espacio"):
            return
        self._bloquear(True)
        self.ocupado("Marcando archivos…")
        en_fondo(lambda _: discos.liberar_onedrive(carpeta),
                 lambda t: (self._bloquear(False), self.libre(""), self._ver_log(t, "OneDrive")), self._fallo)

    # ------------------------------------------------------------ conservar
    def ver_conservar(self):
        from .dialogos import DialogoConservar
        DialogoConservar(self).exec()

    # ------------------------------------------------------------ reparaciones rapidas
    def _tarea_log(self, ocupado: str, funcion, listo: str = "Terminado.", titulo: str = ""):
        self._bloquear(True)
        self.ocupado(ocupado)
        self._ver_log("En curso…", titulo)
        en_fondo(funcion, lambda t: (self._bloquear(False), self.libre(listo), self._ver_log(t)),
                 self._fallo, lambda t: self.estado.setText(t))

    def sonido(self):
        self._tarea_log("Reiniciando el audio…", lambda _: arreglos.arreglar_sonido(), titulo="Sin sonido")

    def internet(self):
        if not preguntar(self, "Sin internet", "Se borrará la lista de direcciones guardadas (caché DNS) "
                         "y se restablecerá la configuración de red de Windows. Las redes Wi-Fi y sus "
                         "contraseñas se conservan.\n\nSi usas una IP fija o una VPN, puede que haya que "
                         "configurarlas otra vez.\n\n"
                         "Hay que reiniciar la PC al terminar.\n\n¿Continuar?", si="Reparar"):
            return
        self._bloquear(True)
        self.ocupado("Restableciendo la red…")
        self._ver_log("En curso…", "Sin internet")

        def fin(t):
            self._bloquear(False)
            self.libre("Reinicia para terminar.")
            self._ver_log(t)
            if preguntar(self, "Reiniciar", "La reparación de red termina al reiniciar. Guarda lo que "
                         "tengas abierto.\n\n¿Reiniciar ahora?",
                         si="Reiniciar ahora", no="Más tarde"):
                arreglos.reiniciar_pc()
                self.libre("La PC se reinicia en 15 segundos.")

        en_fondo(arreglos.arreglar_internet, fin, self._fallo, lambda t: self.estado.setText(t))

    def juegos(self):
        self._bloquear(True)
        self.ocupado("Revisando los componentes para juegos…")
        en_fondo(lambda _: arreglos.componentes_juegos(), self._juegos, self._fallo)

    def _juegos(self, comps):
        self._bloquear(False)
        faltan = [c for c in comps if not c.instalado]
        if not faltan:
            self._vacio("Componentes completos", "Visual C++ 2005 a 2022 (32 y 64 bits) y DirectX 9 "
                        "instalados.", _TITULOS["juegos"])
            self.libre("")
            return
        filas = [(c, c.nombre, 0, "Falta" if not c.instalado else "Instalado", not c.instalado)
                 for c in comps if not c.instalado]
        self._mostrar_tabla("juegos", filas, "Instalar los marcados")
        self.libre(f"Faltan {len(faltan)}. Se descargan de Microsoft (con winget).")

    def instalar_juegos(self):
        ids = [c.id_winget for c in self._marcados()]
        if ids:
            self._tarea_log("Instalando…", lambda avisar: arreglos.instalar_componentes(ids, avisar),
                            titulo=_TITULOS["juegos"])

    # ------------------------------------------------------------ salud de discos
    def ir_a_salud(self):
        """Lleva a la tarjeta «Salud de los discos» y, si no hay otra tarea, la revisa."""
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0, lambda: self.desplazar.ensureWidgetVisible(self.f_salud, 0, 40))
        self.b_salud.setFocus(Qt.TabFocusReason)
        if self.b_salud.isEnabled():
            self.salud()

    def salud(self):
        self._bloquear(True)
        self.ocupado("Leyendo el estado de los discos…")
        en_fondo(lambda _: arreglos.salud_discos(), self._salud, self._fallo)

    def _salud(self, lista):
        self._bloquear(False)
        from ..core import salud
        lineas = []
        for d in lista:
            marca = "⚠ " if d.alerta else "✓ "
            lineas.append(f"{marca}{d.nombre} · {d.tipo}, {_tam(d.tamano)}\n"
                          f"   {d.salud}. {d.detalle}")
            for c in d.cambios:
                lineas.append(f"   ↗ {c}")
        if any(d.alerta for d in lista):
            lineas.append("\nHay un disco con avisos: respalda su contenido importante cuanto antes.")
        h = salud.historial()
        if h:
            lineas.append(f"\nHistorial: {len(h)} revisiones desde {en_frase(fecha(h[0]['fecha'], hora=False))}. Si un contador "
                          "sube (↗), el disco se está dañando aunque Windows diga «Sano».")
        self._ver_log("\n".join(lineas) or "Windows no reportó discos.", "Salud de los discos")
        self.libre("")
        if lista:
            self._poner_salud([d.nombre for d in lista if d.alerta])
            self.proteccion_cambio.emit()

    def chkdsk(self):
        self._tarea_log("Buscando errores en los discos…", arreglos.revisar_volumenes,
                        titulo="Buscar errores en los discos")

    # ------------------------------------------------------------ extensiones
    def ver_extensiones(self):
        self._bloquear(True)
        self.ocupado("Leyendo extensiones…")
        en_fondo(lambda _: arreglos.extensiones(), self._extensiones, self._fallo)

    def _extensiones(self, lista):
        self._bloquear(False)
        if not lista:
            self._vacio("Sin extensiones", "", _TITULOS["extensiones"])
            self.libre("")
            return
        filas = []
        for e in lista:
            detalle = f"{e.navegador} · {e.perfil} · v{e.version} · " + ("activada" if e.activa else "desactivada")
            if not e.de_tienda:
                detalle += " · fuera de la tienda oficial"
            filas.append((e, e.nombre, 0, detalle, False))
        self._mostrar_tabla("extensiones", filas, "Abrir para quitar las marcadas")
        n = sum(1 for e in lista if not e.de_tienda)
        self.libre(f"{n} fuera de la tienda oficial." if n else "")

    # ------------------------------------------------------------ firmas
    def ver_firmas(self):
        from ..core import firmas
        self._bloquear(True)
        self.ocupado("Leyendo servicios, drivers y tareas…")
        en_fondo(lambda avisar: firmas.revisar(avisar), self._firmas, self._fallo,
                 lambda t: self.estado.setText(t))

    def _firmas(self, lista):
        from ..core import firmas
        self._bloquear(False)
        raros = [e for e in lista if e.gravedad]
        otros = [e for e in lista if not e.gravedad and not e.firma.microsoft
                 and not e.de_windows_sin_archivo]
        ms = len(lista) - len(raros) - len(otros)
        filas = []
        for e in raros + otros:
            marca = "⚠ " if e.gravedad == 2 else "• " if e.gravedad else ""
            filas.append((e, f"{marca}{e.tipo} · {e.nombre}", 0,
                          f"{firmas.describir(e)} · {e.ruta or e.comando}", False))
        self._mostrar_tabla("firmas", filas, "Abrir la ubicación de los marcados")
        if raros:
            self.libre(f"{len(raros)} de {len(lista)} para revisar (arriba); {ms} de Microsoft ocultos. "
                       "Sin firma no implica malware.")
        else:
            self.libre(f"Todo firmado: {ms} de Microsoft (ocultos) y {len(otros)} de otros fabricantes.")

    def ubicar_firmas(self):
        elegidos = [e for e in self._marcados() if e.ruta]
        for e in elegidos[:10]:
            sistema.abrir_en_explorador(e.ruta if Path(e.ruta).exists() else Path(e.ruta).parent)

    # ------------------------------------------------------------ duplicados
    def duplicados_otra(self):
        c = QFileDialog.getExistingDirectory(self, "Carpeta donde buscar duplicados")
        if c:
            self.buscar_duplicados([Path(c)])

    def buscar_duplicados(self, carpetas):
        from ..core import duplicados
        self._bloquear(True)
        self.ocupado("Buscando duplicados…")
        self.dup_carpetas = carpetas
        en_fondo(lambda avisar: duplicados.buscar(carpetas, avisar=avisar), self._duplicados,
                 self._fallo, lambda t: self.estado.setText(t))

    def _duplicados(self, grupos):
        from ..core import duplicados
        self._bloquear(False)
        self.grupos = grupos
        saltadas = len(getattr(duplicados.buscar, "programas", []))
        nota = (f" No se revisaron {saltadas} carpetas de programas o juegos." if saltadas else "")
        if not grupos:
            self._vacio("Sin duplicados", nota.strip(), _TITULOS["duplicados"])
            self.libre("")
            return
        filas = []
        for n, g in enumerate(grupos, 1):
            for a in g.archivos:
                dia = fecha(a.modificado, hora=False)
                papel = "copia" if a.marcado else "se conserva"
                filas.append((a, a.ruta, a.tamano, f"Grupo {n} · {len(g.archivos)} copias · {dia} · {papel}",
                              a.marcado))
        self._mostrar_tabla("duplicados", filas, "Mover a la Papelera")
        total = sum(g.desperdicio for g in grupos)
        self.libre(f"{len(grupos)} grupos, {_tam(total)} repetidos. Se conserva el más antiguo de cada "
                   "grupo (nunca el de Descargas)." + nota)

    def borrar_duplicados(self):
        from ..core import duplicados
        elegidos = self._marcados()
        if not elegidos or not preguntar(
                self, "Duplicados", f"Se mandarán {len(elegidos)} archivos "
                f"({_tam(sum(a.tamano for a in elegidos))}) a la Papelera. Se pueden "
                "recuperar de ahí; el espacio se libera al vaciarla.\n\n¿Continuar?",
                si="Mover a la Papelera"):
            return
        self._bloquear(True)
        self.ocupado("Moviendo a la Papelera…")

        def fin(r):
            n, b, errores = r
            self._bloquear(False)
            texto = f"Se movieron {n} archivos ({_tam(b)}) a la Papelera."
            if errores:
                texto += "\n\n" + "\n".join(errores[:15])
            informar(self, "Duplicados", texto, error=bool(errores) and not n)
            self.buscar_duplicados(getattr(self, "dup_carpetas", None))

        en_fondo(lambda _: duplicados.a_la_papelera(self.grupos, elegidos), fin, self._fallo)

    def quitar_extensiones(self):
        errores = []
        for e in self._marcados():
            try:
                arreglos.abrir_para_quitar(e)
            except OSError as err:
                errores.append(str(err))
        if errores:
            informar(self, "Extensiones", "\n".join(errores), error=True)
