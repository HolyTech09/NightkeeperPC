"""Panel principal «bento»: saludo, avisos importantes, la tarjeta grande «Revisión de tu PC» con el
boton redondo de Analizar (avance real) y fichas chicas con un veredicto (punto verde o ambar y una
linea de contexto). Cada ficha es una puerta a su seccion.

Para que la ventana abra rapido, en __init__ solo se leen archivos propios chicos (historial, la
ultima revision, el ultimo informe). Lo que tarda (programas al iniciar, Windows Update, puntos de
restauracion, salud de los discos, la tarea programada) se lee en otro hilo al mostrarse."""
from __future__ import annotations

import html
import json
import os
import shutil
import time
from datetime import datetime

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetrics
from PySide6.QtWidgets import (QAbstractItemView, QGridLayout, QHBoxLayout, QLabel, QListWidget,
                               QSizePolicy, QStackedWidget, QVBoxLayout, QWidget)

from ..core import desinstalador as des
from ..core import drivers, historial, inicio, limpieza, rendimiento, sistema
from . import efectos, tema
from .comunes import (Cifra, MosaicoIcono, Tarjeta, boton, coma, en_fondo, en_frase, fecha, informar, nombre_de_pila,
                      preguntar, saludo)
from .dialogos import CORTOS, aviso_automatico, cambiar_automatico, que_incluye

# nombres de las secciones a las que llevan las fichas (los que entiende ventana.ir_a_nombre)
SECCION = {"limpieza": "Limpieza", "espacio": "Espacio en disco", "ram": "Rendimiento",
           "inicio": "Al iniciar Windows", "restos": "Programas", "drivers": "Drivers",
           "actualizar": "Actualizar programas", "equipo": "Mi equipo",
           "proteccion": "Puntos de restauración", "salud": "Salud de los discos"}
# a que seccion lleva cada paso del analisis (su mosaico lleva el pastel de esa seccion)
DESTINO = {"basura": "limpieza", "ram": "rendimiento", "inicio": "inicio",
           "restos": "desinstalador", "drivers": "drivers"}
ANTES = "Disponible después de analizar."     # tooltip de los botones apagados antes de analizar
POCO_LIBRE = 0.10      # menos de esto libre en el disco de Windows: se sugiere «Espacio en disco»
ICONO_BITACORA = 14    # la bitácora va en letra de 12 px: un icono de 20 px estiraría cada línea
MUCHOS_AL_INICIAR = 8  # mas programas que esto al iniciar Windows: ambar
PAUSA_NORMAL_DIAS = 35  # Configuracion de Windows deja pausar hasta 5 semanas: mas que eso es raro
PUNTO_VIEJO_DIAS = 30  # un punto de restauracion mas viejo que esto ya no protege lo reciente
ARCHIVO_REVISION = "revision_panel.json"


def poco_espacio(libre: int, total: int) -> bool:
    """True si el disco de Windows tiene menos del 10 % libre (o menos de 5 GB)."""
    return total > 0 and (libre / total < POCO_LIBRE or libre < 5 * 1024 ** 3)


PRIMER_USO = "Nada se borra sin confirmar."
INVITACION = "Revisa tu PC en 1 minuto"

PASOS = (("basura", "Archivos basura"), ("ram", "Memoria"), ("inicio", "Programas al iniciar"),
         ("restos", "Restos de programas"), ("drivers", "Drivers"))


def fuente_inicio(e) -> str:
    """De dónde sale el icono de un programa al iniciar (el .exe que arranca)."""
    try:
        return getattr(e, "fuente_icono", "") or ""
    except Exception:     # noqa: BLE001
        return ""


def fuente_resto(r) -> str:
    """Un resto es de un programa que ya no está: solo si quedó su carpeta se busca ahí un .exe
    con icono; si no, va la inicial."""
    return f"app:{r.ruta}" if getattr(r, "tipo", "") == "carpeta" and getattr(r, "ruta", "") else ""


def _tam(n: int) -> str:
    """Tamaño legible con coma decimal, como se escribe en español («8,3 GB»)."""
    return sistema.tamano_legible(n).replace(".", ",")


def _gb(n: int) -> str:
    """«476 GB», «63,9 GB»: GB con un decimal solo si hace falta (para «14,8 de 63,9 GB»)."""
    g = n / 1024 ** 3
    return (f"{g:.0f}" if g >= 100 else f"{g:.1f}").replace(".", ",")


def _hace(fecha: datetime | None, ahora: datetime | None = None) -> str:
    """«hoy», «ayer», «hace 5 días» (la misma forma de decirlo que Mi equipo)."""
    from ..core import equipo
    return equipo.hace(fecha, ahora or datetime.now())


def _mayuscula(t: str) -> str:
    return t[:1].upper() + t[1:]


# ---------------------------------------------------------------- veredictos (puros, se prueban)
def veredicto_espacio(libre: int, total: int) -> tuple[str, str]:
    """(contexto, nivel) de la ficha Espacio."""
    if poco_espacio(libre, total):
        return f"Libres de {_gb(total)} GB · Queda poco", "ojo"
    return f"Libres de {_gb(total)} GB · Bien", "bien"


def veredicto_memoria(porcentaje: int, en_uso: int, total: int) -> tuple[str, str]:
    base = f"{_gb(en_uso)} de {_gb(total)} GB en uso"
    if porcentaje >= 85:
        return f"{base} · Muy alta", "mal"
    if porcentaje >= 70:
        return f"{base} · Alta", "ojo"
    return f"{base} · Bien", "bien"


def veredicto_inicio(n: int) -> tuple[str, str]:
    if n > MUCHOS_AL_INICIAR:
        return "Arrancan con Windows · Son muchos", "ojo"
    return "Arrancan con Windows · Bien", "bien"


def puntuacion(d: dict) -> tuple[int, list[str]]:
    """Estado de la PC de 0 a 100 y de donde sale cada resta («−12 por 1,2 GB de basura»)."""
    basura = sum(a.bytes for a in d.get("basura", {}).values())
    ram = d["ram"].porcentaje
    restas = [
        (min(30, int(basura / (1024 ** 3) * 10)), f"por {_tam(basura)} de archivos basura"),
        (max(0, ram - 60) // 2, f"por {ram} % de memoria en uso"),
        (min(15, max(0, d.get("inicio", 0) - 5) * 3), f"por {d.get('inicio', 0)} programas al iniciar"),
        (min(15, d.get("restos", 0) * 2), f"por {d.get('restos', 0)} restos de programas"),
        (min(20, d.get("drivers", 0) * 10), f"por {d.get('drivers', 0)} drivers con fallas"),
    ]
    puntos = max(5, 100 - sum(r for r, _ in restas))
    return puntos, [f"−{r} {texto}" for r, texto in restas if r > 0]


def ayuda_puntuacion(puntos: int, lineas: list[str]) -> str:
    return ("Estado de la PC en el último análisis, de 0 a 100 (más alto es mejor).\n"
            "Se parte de 100:\n" + ("\n".join(lineas) if lineas else "Nada que restar.")
            + f"\nResultado: {puntos}.")


def pendientes(d: dict) -> list[tuple[str, str, int, str]]:
    """Lo que «Limpiar y liberar memoria» no arregla y conviene mirar a mano:
    [(clave, nombre corto, cuantos, seccion)]."""
    salida = []
    if d.get("drivers"):
        salida.append(("drivers", "Drivers", d["drivers"], SECCION["drivers"]))
    if d.get("inicio", 0) > MUCHOS_AL_INICIAR:
        salida.append(("inicio", "Arranque", d["inicio"], SECCION["inicio"]))
    if d.get("restos"):
        salida.append(("restos", "Restos", d["restos"], SECCION["restos"]))
    return salida


def texto_pendientes(n: int, despues_de_limpiar: bool) -> str:
    cosas = "1 cosa" if n == 1 else f"{n} cosas"
    if despues_de_limpiar:
        return f"Queda{'' if n == 1 else 'n'} {cosas} por revisar"
    return f"Además, {cosas} por revisar a mano"


# ---------------------------------------------------------------- Windows Update en pausa
def pausa_windows_update(ahora: datetime | None = None) -> tuple[datetime | None, str]:
    """(hasta, de_que) de la pausa vigente de Windows Update, o (None, ""). Solo lee el registro
    (HKLM\\SOFTWARE\\Microsoft\\WindowsUpdate\\UX\\Settings), igual que Mi equipo (equipo.pausa)."""
    from ..core import equipo
    ux: dict[str, str] = {}
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\WindowsUpdate\UX\Settings") as k:
            for corto, nombre in (("PE", "PauseUpdatesExpiryTime"), ("PQ", "PauseQualityUpdatesEndTime"),
                                  ("PF", "PauseFeatureUpdatesEndTime")):
                try:
                    ux[corto] = str(winreg.QueryValueEx(k, nombre)[0])
                except OSError:
                    pass
    except (OSError, ImportError):
        return None, ""
    hasta, de, _solo_funciones = equipo.pausa(ux, ahora or datetime.now())
    return hasta, de


def aviso_pausa(hasta: datetime | None, de: str, ahora: datetime | None = None) -> str:
    """Texto para la franja de avisos, solo si la pausa es mas larga de lo que deja Configuracion
    (5 semanas): eso lo hizo el registro u otro programa y Windows ya no se reanuda solo pronto."""
    from ..core import equipo
    ahora = ahora or datetime.now()
    if not hasta or (hasta - ahora).days <= PAUSA_NORMAL_DIAS:
        return ""
    que = "Windows Update está en pausa" if de == "todas" else \
        "Las actualizaciones mensuales de Windows están en pausa"
    cuando = f"hasta {hasta.year}" if (hasta - ahora).days > 5 * 365 else f"hasta {en_frase(equipo.fecha_corta(hasta, ahora))}"
    return f"{que} {cuando}. Tu PC no recibe parches de seguridad."


# ---------------------------------------------------------------- fichas Protección y Automático
def texto_proteccion(punto: datetime | None, protegido: bool | None, error_puntos: str,
                     alertas: list[str] | None, discos: int | None,
                     ahora: datetime | None = None) -> tuple[str, str, str]:
    """(valor, contexto, nivel). `punto` = fecha local del punto de restauracion mas nuevo;
    `alertas` = discos con señales de falla (None = no se sabe); `discos` = cuantos se revisaron."""
    ahora = ahora or datetime.now()
    if alertas:
        discos_txt = "Disco con señales de falla"
    elif alertas is None or not discos:
        discos_txt = "Discos sin revisar"
    else:
        discos_txt = "Discos sanos"
    if punto is not None:
        valor = _mayuscula(_hace(punto, ahora))
        contexto = f"Punto de restauración · {discos_txt}"
        viejo = (ahora - punto).days > PUNTO_VIEJO_DIAS
    elif protegido is False:
        valor, contexto, viejo = "Apagada", f"Protección del sistema · {discos_txt}", True
    elif error_puntos:
        valor, contexto, viejo = "Sin datos", f"Puntos de restauración · {discos_txt}", False
    else:
        valor, contexto, viejo = "Sin puntos", f"Puntos de restauración · {discos_txt}", True
    nivel = "mal" if alertas else "ojo" if viejo or protegido is False else \
        "bien" if punto is not None and discos_txt == "Discos sanos" else "nada"
    return valor, contexto, nivel


def texto_automatico(frec: str, actualiza: bool, corrida: dict | None, problemas: int = 0) -> tuple[str, str, str]:
    """(valor, contexto, nivel) de la ficha Automático."""
    if not frec:
        return CORTOS[""], "Actívalo para limpiar sin acordarte", "ojo"
    incluye = "Limpia y actualiza" if actualiza else "Limpia"
    if not corrida:
        return CORTOS.get(frec, frec), f"{incluye} · Aún no se ha hecho", "bien"
    cuando = fecha(corrida.get("inicio", ""), hora=False)
    if problemas:
        return (CORTOS.get(frec, frec),
                f"Último: {cuando}, {problemas} problema{'s' if problemas != 1 else ''}", "ojo")
    if corrida.get("pospuesta") or corrida.get("interrumpida") or corrida.get("en_curso"):
        return CORTOS.get(frec, frec), f"{incluye} · Último: {cuando}", "bien"
    return (CORTOS.get(frec, frec),
            f"{incluye} · Último: {cuando}, {_tam(corrida.get('liberado', 0))}", "bien")


# ---------------------------------------------------------------- ultima revision guardada
def leer_revision() -> dict | None:
    try:
        with open(sistema.carpeta_datos() / ARCHIVO_REVISION, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) and d.get("fecha") else None
    except (OSError, ValueError):
        return None


def guardar_revision(basura: int, puntos: int, d: dict) -> None:
    datos = {"fecha": time.strftime("%Y-%m-%dT%H:%M:%S"), "basura": int(basura), "puntos": int(puntos),
             "inicio": d.get("inicio", 0), "restos": d.get("restos", 0), "drivers": d.get("drivers", 0)}
    try:
        with open(sistema.carpeta_datos() / ARCHIVO_REVISION, "w", encoding="utf-8") as f:
            json.dump(datos, f, ensure_ascii=False)
    except OSError:
        pass


def texto_revision(rev: dict | None, ahora: datetime | None = None) -> tuple[str, str]:
    """(cifra, linea) de la tarjeta grande antes de analizar en esta sesion: el ultimo resultado
    guardado o, la primera vez, la invitacion."""
    if not rev:
        return INVITACION, ""
    try:
        revisado = datetime.fromisoformat(rev["fecha"])
    except (KeyError, ValueError):
        return INVITACION, ""
    hace = _hace(revisado, ahora)
    if rev.get("basura"):
        return _tam(rev["basura"]), f"Último análisis: {hace} · archivos basura por limpiar"
    return "Sin basura", f"Último análisis: {hace}"


# ---------------------------------------------------------------- tarjetas chicas
NIVELES = {"bien": "VERDE", "ojo": "AMBAR", "mal": "ROJO", "nada": "APAGADO"}


def linea_veredicto(texto: str, nivel: str = "") -> str:
    """Texto de la ficha con el punto de color delante (rich text; el color se rehace al cambiar
    de modo porque modo.recolorear traduce los colores de las etiquetas)."""
    t = html.escape(texto)
    if not nivel:
        return t
    color = getattr(tema, NIVELES.get(nivel, "APAGADO"))
    return f"<span style='color:{color};'>●</span>&nbsp;{t}"


class Ficha(Tarjeta):
    """Tarjeta chica del bento: mosaico pastel, cifra (22 px) y una linea con el veredicto. Toda la
    tarjeta lleva a su seccion (`pulsada`); `boton` es una accion rapida (Liberar, Revisar…) que solo
    se ve cuando se puede usar."""

    def __init__(self, icono: str, titulo: str, accion: str = "", seccion: str = "panel",
                 ayuda: str = "", inicial: str = "Sin revisar", solo_ir: bool = True, vacio: str = ""):
        super().__init__(relleno=18, clicable=True)
        self.solo_ir = solo_ir          # el boton solo lleva a la seccion (igual que pulsar la tarjeta)
        self.titulo = titulo
        self.inicial = inicial
        self.vacio = vacio or titulo    # linea de contexto antes de tener datos
        self.ayuda = ayuda
        self.con_datos = False          # ya tiene un resultado del analisis (enciende su boton)
        self.setToolTip(ayuda)
        self.setAccessibleName(titulo)
        self.rejilla = QGridLayout()
        self.rejilla.setContentsMargins(0, 0, 0, 0)
        self.capa.addLayout(self.rejilla, 1)
        self.mosaico = MosaicoIcono(icono, seccion, 40)
        self.boton = boton(accion or "Ver", fantasma=True)
        self.boton.setMinimumHeight(30)
        self.boton.setMaximumHeight(30)
        self.boton.setEnabled(False)
        self.boton.setToolTip(ANTES)
        self.boton.setVisible(False)
        self.valor = QLabel(inicial)
        self.valor.setFont(tema.fuente(tema.T_CIFRA_S, 600, -0.5))
        self.valor.setStyleSheet(f"color: {tema.APAGADO};")
        self.valor.setMinimumWidth(10)
        self.detalle = QLabel()
        self.detalle.setObjectName("caption")
        self.detalle.setTextFormat(Qt.RichText)
        self.detalle.setWordWrap(True)
        self.detalle.setMinimumWidth(10)
        self.detalle.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.detalle.setText(linea_veredicto(self.vacio, "nada"))
        self._bajo: bool | None = None
        self.compactar(False)

    def compactar(self, bajo: bool):
        """Alto: mosaico arriba y la cifra abajo. Bajo (ventanas de poca altura): todo en una fila."""
        if bajo == self._bajo:
            return
        self._bajo = bajo
        g = self.rejilla
        for w in (self.mosaico, self.boton, self.valor, self.detalle):
            g.removeWidget(w)
        for fila in range(4):
            g.setRowStretch(fila, 0)
        g.setColumnStretch(0, 0)
        g.setColumnStretch(1, 0)
        g.setColumnStretch(2, 0)
        self.boton.setProperty("compacto", bajo)
        self._px = 0
        self._ajustar_cifra()
        self._sincronizar_boton()
        if bajo:
            self.relleno(14)
            g.setHorizontalSpacing(12)
            g.setVerticalSpacing(0)
            g.addWidget(self.mosaico, 0, 0, 2, 1, Qt.AlignVCenter)
            g.addWidget(self.valor, 0, 1, Qt.AlignBottom)
            g.addWidget(self.detalle, 1, 1, Qt.AlignTop)
            g.addWidget(self.boton, 0, 2, 2, 1, Qt.AlignVCenter)
            g.setColumnStretch(1, 1)
            self.setMinimumHeight(0)
        else:
            self.relleno(18)
            g.setHorizontalSpacing(6)
            g.setVerticalSpacing(2)
            g.addWidget(self.mosaico, 0, 0, Qt.AlignTop | Qt.AlignLeft)
            g.addWidget(self.boton, 0, 1, Qt.AlignTop | Qt.AlignRight)
            g.setRowStretch(1, 1)
            g.addWidget(self.valor, 2, 0, 1, 2)
            g.addWidget(self.detalle, 3, 0, 1, 2)
            g.setColumnStretch(1, 1)
            self.setMinimumHeight(132)

    def _ajustar_cifra(self):
        """Cifra de 20 px en fila (ventana baja), 26 px en tarjetas medianas y 34 px cuando la tarjeta
        es alta: asi una ventana grande no deja la tarjeta medio vacia."""
        px = 20 if self._bajo else (34 if self.height() >= 210 else tema.T_CIFRA_M)
        # si la cifra no cabe a lo ancho («Cada domingo» en la ventana minima), baja hasta 15 px
        # en lugar de cortarse
        ancho = self.valor.width()
        if self.valor.text() and ancho > 20:
            while px > 15 and QFontMetrics(tema.fuente(px, 600, -1.0 if px >= 30 else -0.5)
                                           ).horizontalAdvance(self.valor.text()) > ancho:
                px -= 1
        if px != getattr(self, "_px", 0):
            self._px = px
            self.valor.setFont(tema.fuente(px, 600, -1.0 if px >= 30 else -0.5))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self._bajo is not None:
            self._ajustar_cifra()

    def _sincronizar_boton(self):
        # en ventanas bajas no cabe: si el boton solo lleva a la seccion, ya lo hace la tarjeta
        self.boton.setVisible(self.boton.isEnabled() and not (self._bajo and self.solo_ir))

    def _activar(self, activo: bool, tooltip: str):
        self.boton.setEnabled(activo)
        self.boton.setToolTip(tooltip)
        self._sincronizar_boton()

    def revisando(self):
        self.con_datos = False
        self.valor.setText("…")
        self.valor.setStyleSheet(f"color: {tema.APAGADO};")
        self.detalle.setText(linea_veredicto("Revisando…"))
        self._activar(False, ANTES)

    def reiniciar(self):
        """Vuelve al estado de antes de analizar (por ejemplo si el analisis fallo a medias)."""
        self.con_datos = False
        self.valor.setText(self.inicial)
        self.valor.setStyleSheet(f"color: {tema.APAGADO};")
        self.detalle.setText(linea_veredicto(self.vacio, "nada"))
        self._activar(False, ANTES)

    def dato(self, valor: str, detalle: str = "", color: str = "", nivel: str = ""):
        """Dato en vivo (sin analizar): no toca el boton. `nivel` pone el punto del veredicto."""
        self.valor.setText(valor)
        self.valor.setStyleSheet(f"color: {color};" if color else "")
        self.detalle.setText(linea_veredicto(detalle or self.titulo, nivel))
        if self._bajo is not None:
            self._ajustar_cifra()

    def poner(self, valor: str, detalle: str, color: str = "", activo: bool = True, nivel: str = ""):
        self.con_datos = True
        self.dato(valor, detalle, color, nivel)
        self._activar(activo, self.ayuda)


class _FichaBasura:
    """La «ficha» de los archivos basura es la tarjeta grande: misma interfaz que Ficha
    (valor, detalle, boton, poner, revisando, reiniciar) sobre su cifra protagonista.
    Antes de analizar no dice «Sin analizar»: muestra el ultimo resultado guardado o, la primera
    vez, «Revisa tu PC en 1 minuto» (en letra mas chica, porque es una frase y no una cifra)."""

    def __init__(self, cifra: Cifra, b):
        self.cifra = cifra
        self.valor, self.detalle, self.boton = cifra.valor, cifra.texto, b
        self.con_datos = False
        self._bajo = False
        self._frase = False
        self.boton.setToolTip(ANTES)

    def _fuente(self):
        if self._frase:
            tam = tema.T_CIFRA_M if self._bajo else tema.T_CIFRA_L
        else:
            tam = tema.T_CIFRA_L if self._bajo else tema.T_CIFRA_XL
        self.valor.setFont(tema.fuente(tam, 600, -1.5 if tam >= 40 else -0.5))

    def compactar(self, bajo: bool):
        self._bajo = bajo
        self._fuente()

    def _cifra(self, valor: str, texto: str, color: str, frase: bool = False):
        if frase != self._frase:
            self._frase = frase
            self._fuente()
        self.cifra.poner(valor, texto, color)

    def revisando(self):
        self.con_datos = False
        self._cifra("…", "Buscando…", "")
        self.boton.setEnabled(False)

    def reiniciar(self):
        self.con_datos = False
        valor, texto = texto_revision(leer_revision())
        self._cifra(valor, texto, "" if valor == INVITACION else tema.APAGADO, frase=valor == INVITACION)
        self.boton.setEnabled(False)
        self.boton.setToolTip(ANTES)

    def poner(self, valor: str, detalle: str, color: str = "", activo: bool = True, nivel: str = ""):
        self.con_datos = True
        self._cifra(valor, detalle, color)
        self.boton.setEnabled(activo)
        self.boton.setToolTip("Borrar solo los archivos basura, sin liberar memoria")


# ---------------------------------------------------------------- bitacora en vivo
class Bitacora(QWidget):
    """Lo que el analisis va revisando, en vivo: los pasos arriba, el elemento actual y la lista de lo
    ya revisado con lo que se encontro. Vive dentro de la tarjeta grande."""

    def __init__(self):
        super().__init__()
        c = QVBoxLayout(self)
        c.setContentsMargins(0, 0, 0, 0)
        c.setSpacing(8)
        fila = QHBoxLayout()
        fila.setSpacing(6)
        self.pasos: dict[str, QLabel] = {}
        cortos = {"basura": "Basura", "inicio": "Arranque", "restos": "Restos"}
        for clave, titulo in PASOS:
            l = QLabel()
            l.setProperty("titulo", cortos.get(clave, titulo))
            l.setToolTip(titulo)
            l.setTextFormat(Qt.RichText)
            l.setMinimumWidth(10)
            l.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            self.pasos[clave] = l
            fila.addWidget(l, 1)
        c.addLayout(fila)
        fila2 = QHBoxLayout()
        self.ahora = QLabel("")
        self.ahora.setMinimumWidth(10)
        self.ahora.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.cuenta = QLabel("")
        self.cuenta.setObjectName("caption")
        fila2.addWidget(self.ahora, 1)
        fila2.addWidget(self.cuenta)
        c.addLayout(fila2)
        self.lista = QListWidget()
        self.lista.setObjectName("bitacora")
        self.lista.setSelectionMode(QAbstractItemView.NoSelection)
        self.lista.setFocusPolicy(Qt.NoFocus)
        self.lista.setMinimumHeight(48)
        # icono de cada programa (arranque, restos) a la altura de la letra: la fila no crece
        self.lista.setIconSize(QSize(ICONO_BITACORA, ICONO_BITACORA))
        self.lista.setStyleSheet(
            f"QListWidget#bitacora {{ background: {tema.SUPERFICIE_SUAVE}; border: 1px solid {tema.LINEA};"
            f" border-radius: 12px; padding: 6px 10px; color: {tema.SUAVE};"
            f" font-family: '{tema.familia_mono()}'; font-size: 12px; }}"
            " QListWidget#bitacora::item { padding: 1px 0; border: none; }"
            " QListWidget#bitacora::item:hover { background: transparent; }")
        c.addWidget(self.lista, 1)
        # su alto preferido (el de la lista) no debe inflar la tarjeta grande: el QStackedWidget toma
        # el mayor de sus paginas y, en ventanas bajas, eso obligaba a desplazar el Panel
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Ignored)
        self.reiniciar()

    def _pastilla(self, clave: str, marca: str, color_marca: str, sub: str, fondo: str, texto: str = ""):
        l = self.pasos[clave]
        l.setText(f"<span style='font-size:12px; font-weight:600; color:{texto or tema.TEXTO};'>"
                  f"<span style='color:{color_marca};'>{marca}</span>&nbsp;{l.property('titulo')}</span>"
                  f"<br><span style='font-size:12px; color:{tema.SECUNDARIO};'>{sub}</span>")
        l.setStyleSheet(f"QLabel {{ background: {fondo}; border-radius: 10px; padding: 6px 10px; }}")

    def reiniciar(self):
        self.lista.clear()
        self.n = 0
        self.cuenta.setText("")
        self.ahora.setText("")
        self.ahora.setStyleSheet(f"color: {tema.ACENTO};")
        self._sub = {clave: "en espera" for clave in self.pasos}
        for clave in self.pasos:
            self._pastilla(clave, "○", tema.SECUNDARIO, "en espera", tema.HUNDIDO, tema.SECUNDARIO)

    def paso(self, clave: str):
        self._sub[clave] = "revisando…"
        self._pastilla(clave, "●", tema.ACENTO, "revisando…", tema.ACENTO_TINTE, tema.ACENTO_HOVER)
        self.ahora.setStyleSheet(f"color: {tema.ACENTO};")

    def hecho(self, clave: str, resumen: str, color: str | None = None):
        color = color or tema.VERDE
        self._sub[clave] = resumen
        self._pastilla(clave, "✓", color, resumen, tema.SUPERFICIE_SUAVE)
        self.ahora.setStyleSheet(f"color: {tema.SUAVE};")

    def fallo(self):
        """El analisis se corto: los pasos que iban a la mitad quedan marcados en rojo.
        Si no habia ningun paso a la mitad (fallo una limpieza, no el analisis) no cambia nada."""
        if "revisando…" not in self._sub.values():
            return
        for clave in self.pasos:
            if self._sub.get(clave) == "revisando…":
                self._sub[clave] = "error"
                self._pastilla(clave, "✕", tema.ROJO, "falló", tema.ERROR_TINTE)
        self.ahora.setStyleSheet(f"color: {tema.ROJO};")
        self.ahora.setText("Análisis interrumpido.")

    def poner_ahora(self, texto: str):
        m = self.ahora.fontMetrics()
        self.ahora.setText(m.elidedText(texto, Qt.ElideMiddle, max(200, self.ahora.width())))

    def anotar(self, texto: str, color: str = "", fuente=None, nombre: str = ""):
        """Una línea de la lista. Con `nombre` (un programa) lleva su icono: el de `fuente` (ver
        iconos_app) o su inicial. Sin programa, un hueco del mismo ancho para no desalinear."""
        self.n += 1
        self.lista.addItem(texto)
        item = self.lista.item(self.lista.count() - 1)
        if color:
            item.setForeground(QColor(color))
        from .dialogos import icono_hueco
        if nombre:
            from . import iconos_app      # aquí y no arriba: no hace falta para abrir la ventana
            iconos_app.pedir(item, fuente, nombre, ICONO_BITACORA)
        else:
            item.setIcon(icono_hueco(ICONO_BITACORA))
        while self.lista.count() > 300:
            self.lista.takeItem(0)
        self.lista.scrollToBottom()
        self.cuenta.setText(f"{self.n} revisados")

    def recibir(self, m):
        """Mensajes del hilo del analisis: ("paso", clave), ("ahora", texto), ("log", texto[, color]),
        ("hecho", clave, resumen[, color]) o ("progreso", 0..1) (este lo usa el boton)."""
        if not isinstance(m, tuple):
            self.poner_ahora(str(m))
            return
        tipo = m[0]
        if tipo == "paso":
            self.paso(m[1])
        elif tipo == "ahora":
            self.poner_ahora(m[1])
        elif tipo == "log":
            self.anotar(m[1], m[2] if len(m) > 2 else "", m[3] if len(m) > 3 else None,
                        m[4] if len(m) > 4 else "")
        elif tipo == "hecho":
            self.hecho(m[1], m[2], m[3] if len(m) > 3 else tema.VERDE)


class MedidorSalud(efectos.Medidor):
    """Salud de la PC: aqui un valor alto es bueno (verde arriba, ambar y rojo abajo)."""

    @staticmethod
    def color_para(valor: float) -> str:
        return tema.OK if valor >= 85 else tema.AVISO if valor >= 60 else tema.ERROR

    def color(self) -> str:
        return self.color_para(self.valor)


def elegir_categorias(todas: list, marcas: dict, admin: bool) -> list:
    """Lo que limpia el Panel: lo marcado en Limpieza (o lo de fabrica si nunca se cambio), igual
    que la limpieza programada. Nunca la papelera (lo que se borra de ahi no se recupera), ni
    cookies ni lo que lleva advertencia: eso se elige a mano en Limpieza."""
    from ..core.programada import NUNCA_SOLAS
    return [c for c in todas
            if marcas.get(c.clave, c.marcada) and c.clave not in NUNCA_SOLAS
            and not c.clave.startswith("cookies_") and not getattr(c, "advertencia", "")
            and (admin or not c.requiere_admin)]


def _ruta_de(c) -> str:
    try:
        return os.path.expandvars(c.objetivos[0][0]) if c.objetivos else ""
    except Exception:     # noqa: BLE001
        return ""


# ---------------------------------------------------------------- pagina
class PaginaPanel(QWidget):
    ir_a = Signal(str)          # nombre de la pagina a la que llevar

    def __init__(self):
        super().__init__()
        self.setObjectName("raiz")
        self.setProperty("seccion", "panel")
        self.analisis: dict[str, limpieza.Analisis] = {}
        self.cats: list = []            # se eligen en cada analisis, con las marcas de Limpieza
        self._analizando = False        # nunca dos analisis a la vez
        self._arreglando = False        # ni un analisis y una limpieza a la vez
        self._limpio = False            # el ultimo analisis vino despues de limpiar desde aqui
        self._bajo = None
        self._vivos_cargados = False
        self._proteccion_pedida = False
        self.mensaje = ""

        capa = QVBoxLayout(self)
        capa.setContentsMargins(24, 6, 24, 12)
        capa.setSpacing(6)

        # ---------------- saludo (el historial se abre desde la ficha «Liberado»)
        cab = QHBoxLayout()
        cab.setContentsMargins(tema.SOMBRA_MARGEN[0], 2, tema.SOMBRA_MARGEN[2], 4)
        self.titulo = QLabel(saludo(nombre_de_pila()))
        self.titulo.setObjectName("titulo")
        cab.addWidget(self.titulo, 1)
        capa.addLayout(cab)

        # ---------------- avisos importantes (disco con fallas, Windows Update en pausa, poco espacio)
        self.fila_disco, self.aviso_disco, self.b_discos = self._aviso(
            tema.ERROR_TINTE, tema.ERROR_TEXTO, "aviso", "Ver salud de los discos",
            "Herramientas > Salud de los discos")
        self.b_discos.clicked.connect(lambda: self.ir_a.emit(SECCION["salud"]))
        capa.addWidget(self.fila_disco)
        self.fila_wu, self.aviso_wu, self.b_wu = self._aviso(
            tema.ERROR_TINTE, tema.ERROR_TEXTO, "actualizar", "Ver en Mi equipo",
            "Mi equipo > Windows Update. NightkeeperPC no cambia la pausa: se quita con «Reanudar "
            "actualizaciones» en Configuración > Windows Update.")
        self.b_wu.clicked.connect(lambda: self.ir_a.emit(SECCION["equipo"]))
        capa.addWidget(self.fila_wu)
        self.fila_espacio, self.aviso_espacio, self.b_espacio = self._aviso(
            tema.AVISO_TINTE, tema.AVISO_TEXTO, "espacio", "Ver qué lo ocupa", "Abrir Espacio en disco")
        self.b_espacio.clicked.connect(lambda: self.ir_a.emit(SECCION["espacio"]))
        capa.addWidget(self.fila_espacio)

        # ---------------- bento
        rejilla = QGridLayout()
        rejilla.setSpacing(0)                     # el hueco lo dan los margenes de sombra (16 px)
        self.rejilla = rejilla
        grande = self._tarjeta_grande()
        rejilla.addWidget(grande, 0, 0, 2, 2)

        self.f_espacio = Ficha("espacio", "Espacio libre", "", "espacio", "Abrir Espacio en disco",
                               inicial="…", vacio="Espacio libre")
        self.f_actualizar = Ficha("actualizar", "Actualizaciones", "Buscar", "actualizar",
                                  "Programas y Windows. Abrir Actualizar programas",
                                  vacio="Programas y Windows")
        self.f_ram = Ficha("memoria", "Memoria en uso", "Liberar", DESTINO["ram"],
                           "Liberar memoria (RAM) que los programas apartaron y no usan", solo_ir=False,
                           inicial="…", vacio="Memoria en uso")
        self.f_inicio = Ficha("inicio", "Al iniciar Windows", "Revisar", DESTINO["inicio"],
                              "Abrir Al iniciar Windows", inicial="…", vacio="Arrancan con Windows")
        self.f_proteccion = Ficha("restauracion", "Protección", "", "herramientas",
                                  "Último punto de restauración y salud de los discos. Abrir Puntos de "
                                  "restauración", inicial="…", vacio="Punto de restauración y discos")
        self.f_drivers = Ficha("drivers", "Drivers", "Revisar", DESTINO["drivers"], "Abrir Drivers",
                               vacio="Drivers: se revisan al analizar")
        # su boton hace lo mismo que pulsar la tarjeta: en ventanas bajas se oculta y deja sitio
        self.f_auto = Ficha("reloj", "Automático", "Cambiar", "limpieza",
                            "Mantenimiento automático: cuándo y qué incluye",
                            inicial="…", vacio="Mantenimiento automático")
        self.f_liberado = Ficha("historial", "Liberado", "", "limpieza",
                                "Ver el historial de limpiezas", inicial="0 B", vacio="Sin limpiezas")
        self.f_actualizar.boton.setEnabled(True)
        self.f_actualizar.boton.setToolTip(self.f_actualizar.ayuda)
        self.f_actualizar._sincronizar_boton()
        self.f_auto._activar(True, "Cambiar cuándo se hace y qué incluye")
        # orden del informe UX: riesgo y frecuencia
        chicas = (self.f_espacio, self.f_actualizar, self.f_ram, self.f_inicio,
                  self.f_proteccion, self.f_drivers, self.f_auto, self.f_liberado)
        posiciones = ((0, 2), (0, 3), (1, 2), (1, 3), (2, 0), (2, 1), (2, 2), (2, 3))
        for f, (fi, co) in zip(chicas, posiciones):
            rejilla.addWidget(f, fi, co)
        for co in range(4):
            rejilla.setColumnStretch(co, 1)
        for fi in range(3):
            rejilla.setRowStretch(fi, 1)
        self.chicas = chicas
        capa.addLayout(rejilla, 1)

        # ---------------- conexiones
        self.fichas = (self.f_basura, self.f_ram, self.f_inicio, self.f_drivers)
        self.boton.clicked.connect(self.analizar)
        self.b_arreglar.clicked.connect(self.arreglar)
        self.f_basura.boton.clicked.connect(self.limpiar_basura)
        self.f_ram.boton.clicked.connect(self.liberar_ram)
        self.f_inicio.boton.clicked.connect(lambda: self.ir_a.emit(SECCION["inicio"]))
        self.f_drivers.boton.clicked.connect(lambda: self.ir_a.emit(SECCION["drivers"]))
        self.f_actualizar.boton.clicked.connect(lambda: self.ir_a.emit(SECCION["actualizar"]))
        self.f_auto.boton.clicked.connect(self.cambiar_automatico)
        destinos = {self.f_espacio: "espacio", self.f_ram: "ram", self.f_inicio: "inicio",
                    self.f_drivers: "drivers", self.f_actualizar: "actualizar",
                    self.f_proteccion: "proteccion"}
        for f, clave in destinos.items():
            f.pulsada.connect(lambda c=clave: self.ir_a.emit(SECCION[c]))
        self.f_auto.pulsada.connect(self.cambiar_automatico)
        self.f_liberado.pulsada.connect(self.ver_historial)
        aviso_automatico.cambiado.connect(self._poner_auto)
        self.datos: dict = {}
        self._auto = None           # frecuencia del mantenimiento automatico (se lee al mostrarse)
        self._wu: tuple[datetime | None, str] | None = None     # pausa de Windows Update (en otro hilo)
        self.reloj_vivo = QTimer(self)
        self.reloj_vivo.setInterval(5000)
        self.reloj_vivo.timeout.connect(self._datos_rapidos)
        self.poner_resumen()
        self._datos_rapidos()

    # ------------------------------------------------------------ construccion
    def _aviso(self, tinte: str, color: str, icono: str, accion: str, ayuda: str):
        t = Tarjeta(relleno=12, tinte=tinte, radio=16)
        fila = QHBoxLayout()
        fila.setSpacing(12)
        ico = QLabel()
        efectos.poner_imagen(ico, efectos.icono_pixmap(icono if icono in efectos._TRAZOS else "aviso", color, 20))
        texto = QLabel("")
        texto.setWordWrap(True)
        texto.setStyleSheet(f"color: {color}; font-weight: 600;")
        b = boton(accion)
        b.setToolTip(ayuda)
        fila.addWidget(ico, 0, Qt.AlignVCenter)
        fila.addWidget(texto, 1)
        fila.addWidget(b, 0, Qt.AlignVCenter)
        t.capa.addLayout(fila)
        t.hide()
        return t, texto, b

    def _tarjeta_grande(self) -> Tarjeta:
        t = Tarjeta(relleno=28)
        self.grande = t
        c = t.capa
        c.setSpacing(6)
        arriba = QHBoxLayout()
        etiqueta = QLabel("Revisión de tu PC")
        etiqueta.setObjectName("rotulo")
        arriba.addWidget(etiqueta, 0, Qt.AlignTop)
        arriba.addStretch(1)
        self.b_detalle = boton("Ver detalle", fantasma=True)
        self.b_detalle.setMaximumHeight(30)
        self.b_detalle.setMinimumHeight(30)
        self.b_detalle.hide()
        self.b_detalle.clicked.connect(self._alternar_detalle)
        arriba.addWidget(self.b_detalle, 0, Qt.AlignTop)
        self.medidor = MedidorSalud(56, 5, alto_es_bueno=True)
        self.medidor.setToolTip(ayuda_puntuacion(100, []))
        self.medidor.hide()
        arriba.addWidget(self.medidor, 0, Qt.AlignTop)
        c.addLayout(arriba)

        self.vista = QStackedWidget()
        resumen = QWidget()
        rc = QVBoxLayout(resumen)
        rc.setContentsMargins(0, 0, 0, 0)
        self.cifra = Cifra("—", "", tema.T_CIFRA_XL)
        self.cifra.texto.setMaximumWidth(440)
        rc.addWidget(self.cifra)
        rc.addStretch(1)
        self.vista.addWidget(resumen)
        self.bitacora = Bitacora()
        self.vista.addWidget(self.bitacora)
        c.addWidget(self.vista, 1)

        abajo = QHBoxLayout()
        abajo.setSpacing(18)
        self.boton = efectos.BotonAnalisis("Analizar", 96)
        abajo.addWidget(self.boton, 0, Qt.AlignVCenter)
        txt = QVBoxLayout()
        txt.setSpacing(2)
        self.accion_titulo = QLabel("Basura, memoria, programas al iniciar y drivers")
        self.accion_titulo.setToolTip("Revisa archivos basura, uso de memoria (RAM), programas que arrancan "
                                      "con Windows, restos de programas desinstalados y drivers con fallas.")
        self.accion_titulo.setObjectName("fuerte")
        self.estado = QLabel(PRIMER_USO)
        self.estado.setObjectName("caption")
        self.estado.setWordWrap(True)
        self.estado.setMinimumWidth(10)
        self.estado.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        txt.addStretch(1)
        txt.addWidget(self.accion_titulo)
        txt.addWidget(self.estado)
        botones = QHBoxLayout()
        botones.setSpacing(8)
        self.b_arreglar = boton("Limpiar y liberar memoria", principal=True)
        self.b_arreglar.setEnabled(False)
        self.b_arreglar.setToolTip(ANTES)
        self.b_limpiar = boton("Solo limpiar")
        self.b_limpiar.setEnabled(False)
        botones.addWidget(self.b_arreglar)
        botones.addWidget(self.b_limpiar)
        botones.addStretch(1)
        self.zona_botones = QWidget()
        self.zona_botones.setLayout(botones)
        botones.setContentsMargins(0, 6, 0, 0)
        self.zona_botones.hide()
        txt.addWidget(self.zona_botones)
        # lo que no se arregla solo: «Quedan 3 cosas por revisar» con un enlace a cada seccion
        self.zona_pendientes = QWidget()
        cp = QVBoxLayout(self.zona_pendientes)
        cp.setContentsMargins(0, 6, 0, 0)
        cp.setSpacing(0)
        self.l_pendientes = QLabel("")
        self.l_pendientes.setObjectName("caption")
        self.l_pendientes.setMinimumWidth(10)
        self.l_pendientes.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        cp.addWidget(self.l_pendientes)
        fp = QHBoxLayout()
        fp.setContentsMargins(0, 0, 0, 0)
        fp.setSpacing(4)
        cp.addLayout(fp)
        self.enlaces: dict[str, object] = {}
        for clave, nombre in (("drivers", "Drivers"), ("inicio", "Arranque"), ("restos", "Restos")):
            b = boton(nombre, fantasma=True)
            b.setMaximumHeight(28)
            b.setMinimumHeight(28)
            b.hide()
            b.clicked.connect(lambda _=False, k=clave: self.ir_a.emit(SECCION[k]))
            self.enlaces[clave] = b
            fp.addWidget(b)
        fp.addStretch(1)
        self.zona_pendientes.hide()
        txt.addWidget(self.zona_pendientes)
        txt.addStretch(1)
        abajo.addLayout(txt, 1)
        c.addLayout(abajo)
        self.f_basura = _FichaBasura(self.cifra, self.b_limpiar)
        self.f_basura.reiniciar()
        return t

    # ------------------------------------------------------------ datos en vivo
    def showEvent(self, e):
        super().showEvent(e)
        # schtasks tarda un poco: en otro hilo, para no frenar la ventana
        from ..core import programada
        en_fondo(lambda _: programada.frecuencia(), self._poner_auto, lambda _t: None)
        self._datos_rapidos()
        self.reloj_vivo.start()
        if not self._vivos_cargados:
            self._vivos_cargados = True
            en_fondo(lambda _: self._leer_vivos(), self._poner_vivos, lambda _t: None)
        if not self._proteccion_pedida:
            # PowerShell (puntos de restauracion y discos): despues de que la ventana ya se pinto
            self._proteccion_pedida = True
            QTimer.singleShot(1500, self._pedir_proteccion)

    def hideEvent(self, e):
        super().hideEvent(e)
        self.reloj_vivo.stop()

    def _datos_rapidos(self):
        """Espacio libre en C: y RAM: lecturas instantaneas, en el hilo de la ventana."""
        try:
            letra = (os.environ.get("SystemDrive") or "C:")[:2]
            uso = shutil.disk_usage(letra + "\\")
            contexto, nivel = veredicto_espacio(uso.free, uso.total)
            self.f_espacio.dato(_tam(uso.free), contexto, nivel=nivel)
            self.f_espacio.setToolTip(f"{_tam(uso.free)} libres en {letra}. {self.f_espacio.ayuda}")
        except OSError:
            pass
        if not self._analizando and not self.f_ram.boton.isEnabled():
            try:
                ram = rendimiento.memoria()
                contexto, nivel = veredicto_memoria(ram.porcentaje, ram.en_uso, ram.total)
                self.f_ram.dato(f"{ram.porcentaje} %", contexto, tema.ROJO if nivel == "mal" else "", nivel)
            except Exception:     # noqa: BLE001
                pass

    @staticmethod
    def _leer_vivos() -> dict:
        """En otro hilo: lo que tarda un poco pero solo lee (arranque y Windows Update)."""
        d: dict = {}
        try:
            d["inicio"] = sum(1 for e in inicio.listar() if e.activo)
        except Exception:     # noqa: BLE001
            pass
        try:
            d["wu"] = pausa_windows_update()
        except Exception:     # noqa: BLE001
            pass
        return d

    def _poner_vivos(self, d: dict):
        if "inicio" in d and not self.f_inicio.boton.isEnabled() and not self._analizando:
            contexto, nivel = veredicto_inicio(d["inicio"])
            self.f_inicio.dato(f"{d['inicio']} programas", contexto, nivel=nivel)
        if "wu" in d:
            self.poner_windows_update(*d["wu"])

    def poner_windows_update(self, hasta: datetime | None, de: str = ""):
        """Pausa de Windows Update: aviso en la franja (si es mas larga de lo normal) y linea de la
        ficha Actualizaciones."""
        self._wu = (hasta, de)
        texto = aviso_pausa(hasta, de)
        self.aviso_wu.setText(texto)
        self.fila_wu.setVisible(bool(texto))
        self._poner_actualizaciones()

    def poner_actualizaciones(self, n: int | None, cuando: str = ""):
        """Para quien busque actualizaciones de programas (p. ej. Actualizar programas al terminar
        de buscar): `n` disponibles, `cuando` = hora o fecha de la busqueda. None = sin dato."""
        self._act = (n, cuando)
        self._poner_actualizaciones()

    def _poner_actualizaciones(self):
        n, cuando = getattr(self, "_act", (None, ""))
        hasta = self._wu[0] if self._wu else None
        if self._wu is None:
            windows, nivel = "Programas y Windows", "nada"
        elif hasta:
            windows, nivel = "Windows Update en pausa", "ojo"
        else:
            windows, nivel = "Windows Update activo", "bien"
        if n is None:
            # sin la palabra «programas» la cifra «Sin revisar» parecia hablar de Windows Update
            linea = "Programas y Windows" if self._wu is None else f"Programas sin buscar · {windows}"
            self.f_actualizar.dato("Sin revisar", linea, tema.APAGADO, nivel)
            return
        if n:
            nivel = "ojo"
        valor = f"{n} pendiente{'s' if n != 1 else ''}" if n else "Al día"
        self.f_actualizar.dato(valor, windows + (f" · {cuando}" if cuando else ""), "", nivel)

    # ---------------- Proteccion (PowerShell: solo lee, en otro hilo y una vez por sesion)
    def actualizar_proteccion(self):
        """Vuelve a leer la ficha Protección (p. ej. tras crear un punto de restauración o revisar
        los discos en Herramientas). Solo lee, en otro hilo."""
        self._proteccion_pedida = True
        self._pedir_proteccion()

    def _pedir_proteccion(self):
        en_fondo(lambda _: self._leer_proteccion(), self._poner_proteccion,
                 lambda _t: self.f_proteccion.dato("Sin datos", "No se pudo leer", tema.APAGADO, "nada"))

    @staticmethod
    def _leer_proteccion() -> dict:
        d: dict = {}
        try:
            from ..core import restauracion
            e = restauracion.leer()
            p = e.mas_reciente
            d["punto"] = p.fecha.astimezone().replace(tzinfo=None) if p and p.fecha else None
            d["protegido"] = e.protegido
            d["error"] = e.error_puntos
        except Exception as ex:     # noqa: BLE001
            d.update(punto=None, protegido=None, error=str(ex) or "error")
        try:
            from ..core import salud
            if salud.historial():
                # la revision guardada (la hace Herramientas o el mantenimiento): sin volver a leer
                d["alertas"] = salud.ultima_alerta()
                d["discos"] = len(salud.historial()[-1].get("discos", {}))
            else:
                discos = salud.revisar(guardar=False)
                d["alertas"] = [x.nombre for x in discos if x.alerta]
                d["discos"] = len(discos)
        except Exception:     # noqa: BLE001
            d["alertas"], d["discos"] = None, None
        return d

    def _poner_proteccion(self, d: dict):
        valor, contexto, nivel = texto_proteccion(d.get("punto"), d.get("protegido"), d.get("error", ""),
                                                  d.get("alertas"), d.get("discos"))
        self.f_proteccion.dato(valor, contexto, tema.ROJO if nivel == "mal" else
                               tema.APAGADO if nivel == "nada" else "", nivel)
        ayuda = []
        if d.get("punto"):
            ayuda.append(f"Último punto de restauración: {fecha(d['punto'])}.")
        elif d.get("error"):
            ayuda.append("No se pudieron leer los puntos de restauración (puede requerir administrador).")
        if d.get("alertas"):
            ayuda.append(f"Con señales de falla: {', '.join(d['alertas'])}.")
        ayuda.append("Pulsa para ver los puntos de restauración.")
        self.f_proteccion.setToolTip(" ".join(ayuda))

    # ---------------- Automatico
    def _poner_auto(self, frec: str):
        self._auto = frec
        self.poner_resumen()

    def cambiar_automatico(self):
        if self._auto is None:          # aun no se sabe como esta la tarea: no adivinar
            self.estado.setText("Leyendo el mantenimiento automático…")
            return
        cambiar_automatico(self, self._auto)

    def _poner_ficha_auto(self, c: dict | None):
        if self._auto is None:
            return
        from ..core import actualizador, informe
        try:
            actualiza = bool(actualizador.politicas().get("automatico"))
        except Exception:     # noqa: BLE001
            actualiza = False
        problemas = len(informe.problemas(c)) if c else 0
        valor, contexto, nivel = texto_automatico(self._auto, actualiza, c, problemas)
        self.f_auto.dato(valor, contexto, tema.APAGADO if not self._auto else "", nivel)
        ayuda = [f"Mantenimiento automático: {CORTOS.get(self._auto, self._auto).lower()}."]
        if self._auto:
            ayuda.append(", ".join(que_incluye(actualiza)) + ".")
        try:
            ram = rendimiento.cargar_config().get("auto_ram", {})
            if ram.get("activo"):
                ayuda.append(f"Libera memoria al pasar de {ram.get('limite', 80)} % (se cambia en Rendimiento).")
        except Exception:     # noqa: BLE001
            pass
        if c:
            ayuda.append(f"Último: {fecha(c.get('inicio', ''))} · "
                         f"{coma(informe.resumen(c)).removeprefix('Hecho: ')}.")
        ayuda.append("Pulsa para cambiarlo.")
        self.f_auto.setToolTip("\n".join(ayuda))

    def poner_resumen(self):
        total, n, ultima = historial.resumen()
        self.f_liberado.dato(_tam(total) if n else "0 B",
                             f"En {n} limpieza{'s' if n != 1 else ''} · Ver historial" if n else "Sin limpiezas",
                             "" if n else tema.APAGADO)
        self.f_liberado.setToolTip((f"Última limpieza: {fecha(ultima)}. " if n else "")
                                   + "Pulsa para ver el historial de limpiezas.")
        try:
            from ..core import salud
            malos = salud.ultima_alerta()
        except Exception:     # noqa: BLE001
            malos = []
        self.aviso_disco.setText(f"Disco con señales de falla: {', '.join(malos)}. Respalda tus archivos "
                                 "cuanto antes." if malos else "")
        self.fila_disco.setVisible(bool(malos))
        try:
            from ..core import informe
            c = informe.ultima()
        except Exception:     # noqa: BLE001
            c = None
        self._poner_ficha_auto(c)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._acomodar_alto()

    def eventFilter(self, obj, e):
        from PySide6.QtCore import QEvent
        if obj is self.parentWidget() and e.type() == QEvent.Resize:
            self._acomodar_alto()
        return super().eventFilter(obj, e)

    def _acomodar_alto(self):
        """En ventanas bajas se compacta todo para que quepa sin desplazarse. Se mira el alto de lo
        que se ve (el visor de la pagina), no el de la pagina, que crece hasta su minimo."""
        padre = self.parentWidget()
        if padre is not None and not getattr(self, "_mirando_padre", False):
            self._mirando_padre = True
            padre.installEventFilter(self)
        bajo = (padre.height() if padre is not None else self.height()) < 700
        if bajo != self._bajo:
            self._bajo = bajo
            self.grande.relleno(18 if bajo else 28)
            for aviso in (self.fila_disco, self.fila_wu, self.fila_espacio):
                aviso.relleno(6 if bajo else 12)
            self.grande.capa.setSpacing(2 if bajo else 6)
            self.layout().setContentsMargins(24, 2 if bajo else 6, 24, 6 if bajo else 12)
            self.f_basura.compactar(bajo)
            for f in self.chicas:
                f.compactar(bajo)
            self.titulo.setStyleSheet("font-size: 24px;" if bajo else "")

    def ver_historial(self):
        from .dialogos import DialogoHistorial
        DialogoHistorial(self).exec()

    def _alternar_detalle(self):
        ver = self.vista.currentIndex() == 0
        self.vista.setCurrentIndex(1 if ver else 0)
        self.b_detalle.setText("Ver resumen" if ver else "Ver detalle")

    # ------------------------------------------------------------ analisis
    def _ocupado(self) -> bool:
        return self._analizando or self._arreglando

    def _apagar_botones(self):
        self.b_arreglar.setEnabled(False)
        for f in self.fichas:
            if isinstance(f, Ficha):
                f._activar(False, ANTES)
            else:
                f.boton.setEnabled(False)

    def _reactivar(self):
        """Vuelve a encender los botones con los datos que ya hay (tras un fallo)."""
        for f in self.fichas:
            activo = f.con_datos and (not isinstance(f, Ficha) or bool(self.datos))
            if isinstance(f, Ficha):
                f._activar(activo, f.ayuda if activo else ANTES)
            else:
                f.boton.setEnabled(activo)
        basura = sum(a.bytes for a in self.analisis.values()) if self.analisis else 0
        hay_basura = self.f_basura.boton.isEnabled() and basura > 0
        self.f_basura.boton.setEnabled(hay_basura)
        ram = self.datos.get("ram")
        hay_ram = self.f_ram.boton.isEnabled() and ram is not None and ram.porcentaje >= 50
        self.b_arreglar.setEnabled(hay_basura or hay_ram)

    def _trabajando(self, texto: str, detalle: str):
        self.accion_titulo.setText(texto)
        self.estado.setText(detalle)

    def analizar(self):
        if self._ocupado():
            return
        self._analizando = True
        self.boton.poner("Analizando", "", trabajando=True)
        self.boton.progreso(0)
        self._apagar_botones()
        self.zona_botones.hide()
        self.zona_pendientes.hide()
        self._trabajando("Analizando…", "")
        admin = sistema.es_admin()

        self.bitacora.reiniciar()
        self.vista.setCurrentIndex(1)
        self.b_detalle.hide()
        fichas = {"basura": self.f_basura, "ram": self.f_ram, "inicio": self.f_inicio,
                  "drivers": self.f_drivers}
        tam = _tam
        total_pasos = len(PASOS)

        def trabajo(avisar):
            d = {}

            def avance(paso: int, parte: float = 0.0):
                avisar(("progreso", (paso + parte) / total_pasos))

            # --- basura: una linea por cada cosa revisada
            avisar(("paso", "basura"))
            d["cats"] = cats = elegir_categorias(limpieza.todas(), historial.marcas(), admin)
            d["basura"], total, archivos = {}, 0, 0
            for n, c in enumerate(cats, 1):
                avisar(("ahora", f"Archivos basura ({n}/{len(cats)}): {c.nombre}   {_ruta_de(c)}"))
                a = c.analizar()
                d["basura"][c.clave] = a
                total += a.bytes
                archivos += a.elementos
                if a.bytes or a.elementos:
                    avisar(("log", f"{c.nombre:<42} {a.elementos:>7} archivos  {tam(a.bytes):>10}"))
                else:
                    avisar(("log", f"{c.nombre:<42} limpio", tema.SECUNDARIO))
                avance(0, n / max(1, len(cats)))
            avisar(("hecho", "basura", _tam(total), tema.AMBAR if total > 500 * 1024 ** 2 else tema.VERDE))
            # --- RAM
            avisar(("paso", "ram"))
            avisar(("ahora", "Midiendo la memoria…"))
            d["ram"] = ram = rendimiento.memoria()
            avisar(("log", f"{'Memoria (RAM)':<42} {ram.porcentaje}% en uso ({tam(ram.en_uso)} de {tam(ram.total)})"))
            avisar(("hecho", "ram", f"{ram.porcentaje} %", tema.AMBAR if ram.porcentaje >= 70 else tema.VERDE))
            avance(2)
            # --- arranque
            avisar(("paso", "inicio"))
            avisar(("ahora", "Leyendo programas al iniciar…"))
            activos = 0
            for e in inicio.listar():         # incluye las tareas de otros programas al iniciar
                activos += bool(e.activo)
                tipo = "Tarea" if e.es_tarea else "Inicio"
                avisar(("log", f"{tipo}: {e.nombre:<32} {'arranca solo' if e.activo else 'desactivado'}",
                        "" if e.activo else tema.SECUNDARIO, fuente_inicio(e), e.nombre))
            d["inicio"] = activos
            avisar(("hecho", "inicio", f"{activos} al iniciar",
                     tema.AMBAR if activos > MUCHOS_AL_INICIAR else tema.VERDE))
            avance(3)
            # --- restos
            avisar(("paso", "restos"))
            try:
                restos = des.buscar_restos_antiguos(lambda t: avisar(("ahora", f"Restos: {t}")))
                seguros = [r for r in restos if r.marcado]
                for r in seguros[:40]:
                    quien = r.programa or os.path.basename(str(r.ruta)) or r.ruta
                    avisar(("log", f"Resto: {quien}  ·  {r.motivo}", tema.AMBAR, fuente_resto(r), quien))
                d["restos"] = len(seguros)
            except Exception as e:     # noqa: BLE001
                avisar(("log", f"Restos: no se pudo revisar ({e})", tema.ROJO))
                d["restos"] = 0
            avisar(("hecho", "restos", str(d["restos"]), tema.AMBAR if d["restos"] else tema.VERDE))
            avance(4)
            # --- drivers
            avisar(("paso", "drivers"))
            avisar(("ahora", "Revisando dispositivos…"))
            try:
                lista = drivers.listar_drivers()
                malos = [x for x in lista if x.problema]
                avisar(("log", f"{'Dispositivos revisados':<42} {len(lista)}"))
                for x in malos:
                    avisar(("log", f"Driver: {x.dispositivo}  ·  {x.problema}", tema.ROJO))
                d["drivers"] = len(malos)
                d["dispositivos"] = len(lista)
            except Exception:     # noqa: BLE001
                d["drivers"] = 0
            avisar(("hecho", "drivers", f"{d['drivers']} con problema", tema.ROJO if d["drivers"] else tema.VERDE))
            avance(5)
            # --- espacio libre en el disco de Windows (rapido; solo se avisa si queda poco)
            try:
                letra = (os.environ.get("SystemDrive") or "C:")[:2]
                uso = shutil.disk_usage(letra + "\\")
                d["espacio"] = (letra, uso.free, uso.total)
            except OSError:
                d["espacio"] = None
            avisar(("ahora", "Análisis terminado."))
            return d

        def avance(m):
            if isinstance(m, tuple) and m[0] == "progreso":
                self.boton.progreso(m[1])
                return
            self.bitacora.recibir(m)
            if isinstance(m, tuple) and m[0] == "paso":
                if m[1] in fichas:
                    fichas[m[1]].revisando()
                self.estado.setText(f"Revisando: {dict(PASOS)[m[1]].lower()}")

        en_fondo(trabajo, self._resultado, self._fallo, avance)

    def _resultado(self, d):
        self._analizando = False
        self.datos = d
        self.cats = d["cats"]
        self.analisis = d["basura"]
        basura = sum(a.bytes for a in self.analisis.values())
        ram = d["ram"]
        puntos, restas = puntuacion(d)
        self.medidor.poner(puntos, str(puntos), "")
        self.medidor.setToolTip(ayuda_puntuacion(puntos, restas))
        self.medidor.show()
        self.boton.poner("Analizar", "otra vez", trabajando=False)
        guardar_revision(basura, puntos, d)

        archivos = sum(a.elementos for a in self.analisis.values())
        n_archivos = f"{archivos:,}".replace(",", " ")
        self.f_basura.poner(_tam(basura),
                            f"en {n_archivos} archivos temporales y de caché" if basura
                            else "Sin archivos basura",
                            "", basura > 0)
        contexto, nivel = veredicto_memoria(ram.porcentaje, ram.en_uso, ram.total)
        self.f_ram.poner(f"{ram.porcentaje} %", contexto, tema.ROJO if nivel == "mal" else "", nivel=nivel)
        self.f_ram.setToolTip(f"{_tam(ram.en_uso)} de {_tam(ram.total)} en uso. {self.f_ram.ayuda}")
        contexto, nivel = veredicto_inicio(d["inicio"])
        self.f_inicio.poner(f"{d['inicio']} programas", contexto, nivel=nivel)
        revisados = d.get("dispositivos", 0)
        self.f_drivers.poner("Sin fallas" if not d["drivers"] else f"{d['drivers']} con fallas",
                             f"{revisados} dispositivos revisados" + (" · Bien" if not d["drivers"] else ""),
                             tema.ROJO if d["drivers"] else "", nivel="mal" if d["drivers"] else "bien")
        self.f_drivers.setToolTip(f"{revisados} dispositivos revisados. {self.f_drivers.ayuda}")
        esp = d.get("espacio")
        if esp and poco_espacio(esp[1], esp[2]):
            letra, libre, total = esp
            self.aviso_espacio.setText(f"Queda poco espacio en {letra} {_tam(libre)} libres de {_tam(total)}. "
                                       "Windows puede ponerse lento.")
            self.fila_espacio.show()
        else:
            self.fila_espacio.hide()
        self.b_arreglar.setEnabled(basura > 0 or ram.porcentaje >= 50)
        self.b_arreglar.setToolTip("Borra los archivos basura marcados en Limpieza y libera memoria (RAM). "
                                   "No toca drivers, programas al iniciar ni restos: esos se revisan a "
                                   "mano. La Papelera de reciclaje no se toca."
                                   if self.b_arreglar.isEnabled() else "Nada que limpiar.")
        self.zona_botones.setVisible(self.b_arreglar.isEnabled() or self.b_limpiar.isEnabled())
        self._poner_pendientes(d)
        self.vista.setCurrentIndex(0)
        self.b_detalle.setText("Ver detalle")
        self.b_detalle.show()
        self.accion_titulo.setText(self.mensaje or "Análisis terminado")
        self.estado.setText(PRIMER_USO if not self.zona_botones.isHidden() else "Nada que limpiar.")
        self.mensaje = ""
        self._limpio = False
        self._datos_rapidos()

    def _poner_pendientes(self, d: dict):
        lista = pendientes(d)
        for clave, b in self.enlaces.items():
            b.hide()
        for clave, nombre, n, _seccion in lista:
            b = self.enlaces[clave]
            b.setText(f"{nombre} ({n})")
            b.setToolTip(f"Abrir {_seccion}")
            b.show()
        self.l_pendientes.setText(texto_pendientes(len(lista), self._limpio) + ":" if lista else "")
        self.zona_pendientes.setVisible(bool(lista))

    def _fallo(self, texto):
        self._analizando = False
        self._arreglando = False
        self.boton.poner("Analizar", "", trabajando=False)
        # si fallo el analisis, las fichas que se quedaron en «Revisando…» vuelven a su estado inicial
        for f in self.fichas:
            if f.valor.text() == "…":
                f.reiniciar()
        # y lo que ya tenia datos (o la limpieza que fallo) vuelve a poder usarse
        self._reactivar()
        self.bitacora.fallo()
        self.accion_titulo.setText("Error")
        self.estado.setText("")
        self.zona_botones.setVisible(self.b_arreglar.isEnabled() or self.b_limpiar.isEnabled())
        informar(self, "No se pudo", texto, error=True)

    # ------------------------------------------------------------ limpiar y liberar memoria
    def _limpiar(self, avisar, cats: list, analisis: dict) -> int:
        """Corre en otro hilo: recibe copias y no toca `self` (el analisis se vacia en `_hecho`).
        Avisa (texto, avance 0..1)."""
        total = 0
        antes = historial.libre()
        hechas = []
        pendientes_ = [c for c in cats if (a := analisis.get(c.clave)) and (a.bytes or a.elementos)]
        for i, c in enumerate(pendientes_):
            avisar((f"Limpiando: {c.nombre}…", i / max(1, len(pendientes_))))
            total += c.limpiar(analisis[c.clave]).liberado
            hechas.append(c.nombre)
        if hechas:
            historial.registrar("Panel", total, antes, hechas)
        return total

    def _a_borrar(self) -> list[str]:
        """Nombres de lo que se va a limpiar, para decirlo antes de borrar."""
        return [c.nombre for c in self.cats
                if (a := self.analisis.get(c.clave)) and (a.bytes or a.elementos)]

    def _empezar(self, texto: str, detalle: str = ""):
        self._arreglando = True
        self._apagar_botones()
        self.zona_botones.hide()
        self.zona_pendientes.hide()
        self.boton.poner(texto, "", trabajando=True)
        self._trabajando(f"{texto}…", detalle)

    def _avance_limpieza(self, m, escala: float = 1.0):
        texto, parte = m if isinstance(m, tuple) else (str(m), None)
        self.estado.setText(texto)
        if parte is not None:
            self.boton.progreso(parte * escala)

    def limpiar_basura(self):
        if self._ocupado() or not self.analisis:
            return
        nombres = "\n".join(f"• {n}" for n in self._a_borrar())
        if not nombres or not preguntar(
                self, "Limpiar", f"Se borrará:\n\n{nombres}\n\nLa Papelera de reciclaje no se toca.",
                si="Limpiar"):
            return
        self._empezar("Limpiando")
        cats, analisis = list(self.cats), dict(self.analisis)
        en_fondo(lambda avisar: self._limpiar(avisar, cats, analisis),
                 lambda t: self._hecho(f"{_tam(t)} de disco liberados"),
                 self._fallo, self._avance_limpieza)

    def liberar_ram(self):
        if self._ocupado():
            return
        self._empezar("Liberando memoria")
        en_fondo(lambda _: rendimiento.liberar_ram(),
                 lambda r: self._hecho(f"{_tam(r[0])} de memoria liberados"),
                 self._fallo)

    def arreglar(self):
        """«Limpiar y liberar memoria»: borra la basura marcada en Limpieza y libera RAM. Nada mas:
        drivers, arranque y restos quedan como enlaces («Quedan N cosas por revisar»)."""
        if self._ocupado():
            return
        nombres = "\n".join(f"• {n}" for n in self._a_borrar()) if self.analisis else ""
        texto = (f"Se borrará:\n\n{nombres}\n\nTambién se liberará memoria. La Papelera de reciclaje no se toca."
                 if nombres else "Se liberará memoria (RAM) que no se está usando.")
        if not preguntar(self, "Limpiar y liberar memoria", texto, si="Limpiar"):
            return
        self._empezar("Limpiando")
        cats, analisis = list(self.cats), dict(self.analisis)

        def trabajo(avisar):
            disco = self._limpiar(avisar, cats, analisis) if analisis else 0
            avisar(("Liberando memoria…", 1.0))
            ram, _ = rendimiento.liberar_ram()
            return disco, ram

        en_fondo(trabajo, lambda r: self._hecho(
            f"{_tam(r[0])} de disco y {_tam(r[1])} de memoria liberados"), self._fallo,
            lambda m: self._avance_limpieza(m, 0.9))

    def _hecho(self, texto: str):
        self._arreglando = False
        self.analisis = {}            # ya se limpio: lo que habia se volvera a medir
        self.poner_resumen()
        self.boton.poner("Analizar", "", trabajando=False)
        self.mensaje = texto
        self.analizar()
        self._limpio = True           # el analisis que sigue dice «Quedan N cosas por revisar»
