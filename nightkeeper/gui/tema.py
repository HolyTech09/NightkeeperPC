"""Tema «Bento amable», paleta verde azulado, en modo claro y oscuro.

Reglas:
- Fondo liso, tarjetas de radio 20 (en claro con sombra suave; en oscuro sin sombra y con un filo
  de 1 px), nada de neon ni brillos.
- UN acento: verde azulado (#0E7C86 en claro, #3CC1C9 en oscuro) para acciones principales,
  seleccion, foco y enlaces.
- Los colores de estado (verde, ambar, rojo) solo dicen estados.
- La identidad de cada seccion esta SOLO en su mosaico pastel (`SECCIONES`: tinte + color del icono).

Los colores viven en dos diccionarios (`CLARO`, `OSCURO`). `usar(modo)` copia uno de ellos a las
constantes del modulo (FONDO, TEXTO, ACENTO...): las paginas leen `tema.X` al pintar, asi que basta
con llamar `usar` y volver a `aplicar(app)` (ver gui/modo.py para el cambio en caliente).
"""
from __future__ import annotations

from typing import Callable

from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication

# ================================================================ colores
# Cada modo define TODOS los tokens. Los mosaicos son (tinte del fondo, trazo del icono).
CLARO: dict[str, object] = {
    # ---- superficies (neutros frios: grises verdosos)
    "FONDO": "#F3F6F6",            # la ventana
    "SUPERFICIE": "#FFFFFF",       # tarjetas, tablas, campos, dialogos
    "SUPERFICIE_SUAVE": "#F7FAFA",  # fila con el raton encima, zonas hundidas dentro de una tarjeta
    "HUNDIDO": "#E9EFEF",          # fondo de botones secundarios al pulsar, pistas de barras
    "LINEA": "#E3EAEA",            # separadores finos entre filas
    "BORDE": "#D3DCDD",            # contorno de campos y botones secundarios
    "BORDE_FUERTE": "#B7C4C6",     # contorno con el raton encima
    "SOMBRA": "#172024",           # color base de las sombras
    "SOMBRA_FUERZA": 1.0,          # 0 = sin sombra pintada
    "TARJETA_BORDE": "",           # filo de las tarjetas pintadas ("" = sin filo)
    "HOVER_NEUTRO": "#E6EDED",     # raton encima de botones planos (barra, riel, pestañas)
    # ---- texto (pasan AA sobre FONDO y SUPERFICIE)
    "TEXTO": "#172024",            # 15.2:1 sobre el fondo
    "SECUNDARIO": "#5B6B6E",       # 5.1:1 sobre el fondo, 5.6:1 sobre blanco
    "SUAVE": "#3A474A",
    "DESHABILITADO": "#9AA7A9",    # controles apagados (no necesitan AA)
    "DESHAB_FONDO": "#F6F8F8",
    "DESHAB_BORDE": "#E4EAEA",
    # ---- el acento (uno solo)
    "ACENTO": "#0E7C86",           # 4.95:1 con texto blanco encima
    "ACENTO_HOVER": "#0B6870",
    "ACENTO_PULSADO": "#09575E",
    "ACENTO_TINTE": "#DDF1F2",     # seleccion, chips marcados, aro del boton Analizar
    "ACENTO_TINTE_HOVER": "#CCE8EA",
    "SOBRE_ACENTO": "#FFFFFF",
    "PRINCIPAL_DESHAB": "#D5E6E8",
    "PRINCIPAL_DESHAB_TEXTO": "#7B9598",
    # ---- estado: relleno (puntos, anillos, barras), texto (pasa AA) y tinte
    "OK": "#2F9A62", "OK_TEXTO": "#1F7246", "OK_TINTE": "#E2F3E8",
    "AVISO": "#C98A1B", "AVISO_TEXTO": "#8A5A0A", "AVISO_TINTE": "#FBF0D9",
    "ERROR": "#C8463D", "ERROR_TEXTO": "#AE352E", "ERROR_TINTE": "#FCE8E6",
    # boton de peligro (filo rojizo y letra roja)
    "PELIGRO_BORDE": "#EACDCA", "PELIGRO_HOVER": "#FDF3F2", "PELIGRO_HOVER_BORDE": "#DBA39E",
    "PELIGRO_DESHAB_TEXTO": "#D0A29E", "PELIGRO_DESHAB_BORDE": "#F0E2E1",
    # ---- piezas sueltas
    "TOOLTIP_FONDO": "#172024", "TOOLTIP_TEXTO": "#FFFFFF",
    "SCROLL": "#CAD4D5", "SCROLL_HOVER": "#A9B6B8",
    "CHECK_BORDE": "#AFBDBF",
    "CERRAR_HOVER": "#C42B1C", "SOBRE_CERRAR": "#FFFFFF",   # cerrar ventana: el rojo de Windows
    # ---- mosaicos de seccion (tinte, trazo): ninguno repite el acento exacto
    "MAR": ("#E1EDF6", "#2C6491"),       # azul petroleo
    "MENTA": ("#E0F2E8", "#24704C"),
    "MIEL": ("#FAEFD8", "#875A10"),
    "LILA": ("#ECE9F7", "#5E519A"),
    "ROSA": ("#FBE8E3", "#A4422F"),      # coral
}

OSCURO: dict[str, object] = {
    "FONDO": "#0F1416",
    "SUPERFICIE": "#182024",
    "SUPERFICIE_SUAVE": "#1D272B",
    "HUNDIDO": "#243034",
    "LINEA": "#253136",
    "BORDE": "#33424A",
    "BORDE_FUERTE": "#4A5D66",
    "SOMBRA": "#000000",
    "SOMBRA_FUERZA": 0.0,          # en oscuro la tarjeta se separa del fondo por su tono
    "TARJETA_BORDE": "#222D31",
    "HOVER_NEUTRO": "#1F292D",
    "TEXTO": "#E6ECEE",            # 15.5:1 sobre el fondo
    "SECUNDARIO": "#98A7AC",       # 7.5:1 sobre el fondo, 6.7:1 sobre la tarjeta
    "SUAVE": "#C3CED1",
    "DESHABILITADO": "#5A6970",
    "DESHAB_FONDO": "#151C1F",
    "DESHAB_BORDE": "#222C30",
    "ACENTO": "#3CC1C9",
    "ACENTO_HOVER": "#62D0D6",
    "ACENTO_PULSADO": "#2BA8B0",
    "ACENTO_TINTE": "#12363A",
    "ACENTO_TINTE_HOVER": "#174348",
    "SOBRE_ACENTO": "#0B1F22",     # blanco sobre #3CC1C9 da 2.2:1: la letra va oscura (7.8:1)
    "PRINCIPAL_DESHAB": "#1C3437",
    "PRINCIPAL_DESHAB_TEXTO": "#5D8085",
    "OK": "#4CC38A", "OK_TEXTO": "#72D6A2", "OK_TINTE": "#143026",
    "AVISO": "#E0A84A", "AVISO_TEXTO": "#F0C274", "AVISO_TINTE": "#35291A",
    "ERROR": "#E66A61", "ERROR_TEXTO": "#F3958D", "ERROR_TINTE": "#3A1F1F",
    "PELIGRO_BORDE": "#5A3231", "PELIGRO_HOVER": "#271C1D", "PELIGRO_HOVER_BORDE": "#7C4441",
    "PELIGRO_DESHAB_TEXTO": "#6D4C4A", "PELIGRO_DESHAB_BORDE": "#2E2526",
    "TOOLTIP_FONDO": "#E6ECEE", "TOOLTIP_TEXTO": "#0F1416",
    "SCROLL": "#34444B", "SCROLL_HOVER": "#4C5F68",
    "CHECK_BORDE": "#557077",
    "CERRAR_HOVER": "#C42B1C", "SOBRE_CERRAR": "#FFFFFF",
    "MAR": ("#18293A", "#8CBDE6"),
    "MENTA": ("#152F27", "#7AD2A5"),
    "MIEL": ("#33291A", "#E6BD6E"),
    "LILA": ("#252338", "#B6A9E6"),
    "ROSA": ("#36211F", "#EE9E8C"),
}

MODOS = {"claro": CLARO, "oscuro": OSCURO}
MODO = "claro"

# Valores del modo claro como arranque (las constantes existen desde el import); `usar` las cambia.
FONDO = SUPERFICIE = SUPERFICIE_SUAVE = HUNDIDO = LINEA = BORDE = BORDE_FUERTE = SOMBRA = ""
TARJETA_BORDE = HOVER_NEUTRO = TEXTO = SECUNDARIO = SUAVE = DESHABILITADO = DESHAB_FONDO = ""
DESHAB_BORDE = ACENTO = ACENTO_HOVER = ACENTO_PULSADO = ACENTO_TINTE = ACENTO_TINTE_HOVER = ""
SOBRE_ACENTO = PRINCIPAL_DESHAB = PRINCIPAL_DESHAB_TEXTO = ""
OK = OK_TEXTO = OK_TINTE = AVISO = AVISO_TEXTO = AVISO_TINTE = ERROR = ERROR_TEXTO = ERROR_TINTE = ""
PELIGRO_BORDE = PELIGRO_HOVER = PELIGRO_HOVER_BORDE = PELIGRO_DESHAB_TEXTO = PELIGRO_DESHAB_BORDE = ""
TOOLTIP_FONDO = TOOLTIP_TEXTO = SCROLL = SCROLL_HOVER = CHECK_BORDE = CERRAR_HOVER = SOBRE_CERRAR = ""
SOMBRA_FUERZA = 1.0
# alias de antes (las paginas los ponen como color de letra)
TENUE = APAGADO = VERDE = AMBAR = ROJO = PELIGRO_TEXTO = ""
# mosaicos: INDIGO queda como nombre viejo del azul petroleo (MAR)
MAR = MENTA = MIEL = LILA = ROSA = INDIGO = ("", "")
SECCIONES: dict[str, tuple[str, str]] = {}

_CLAVES_SECCION = {"panel": "MAR", "limpieza": "MENTA", "espacio": "MENTA", "rendimiento": "MAR",
                   "desinstalador": "ROSA", "actualizar": "MIEL", "drivers": "LILA", "inicio": "MIEL",
                   "privacidad": "MENTA", "herramientas": "MAR", "equipo": "LILA"}

_al_cambiar: list = []
_PRIMERO = ["SUPERFICIE", "FONDO", "TEXTO", "SECUNDARIO", "SUAVE", "ACENTO", "ACENTO_HOVER",
            "ACENTO_TINTE", "OK_TEXTO", "AVISO_TEXTO", "ERROR_TEXTO", "OK", "AVISO", "ERROR",
            "OK_TINTE", "AVISO_TINTE", "ERROR_TINTE", "LINEA", "BORDE", "HUNDIDO", "SUPERFICIE_SUAVE"]


def usar(modo: str) -> dict[str, str]:
    """Pone las constantes del modulo con los colores de `modo` («claro» u «oscuro»). Devuelve
    {color viejo: color nuevo} (en mayusculas la clave) para recolorear lo ya pintado."""
    global MODO
    modo = modo if modo in MODOS else "claro"
    viejos = colores()
    g = globals()
    for clave, valor in MODOS[modo].items():
        g[clave] = valor
    g.update(TENUE=g["SECUNDARIO"], APAGADO=g["SECUNDARIO"], VERDE=g["OK_TEXTO"],
             AMBAR=g["AVISO_TEXTO"], ROJO=g["ERROR_TEXTO"], PELIGRO_TEXTO=g["ERROR_TEXTO"],
             INDIGO=g["MAR"])
    SECCIONES.clear()
    SECCIONES.update({k: g[v] for k, v in _CLAVES_SECCION.items()})
    MODO = modo
    nuevos = colores()
    mapa: dict[str, str] = {}
    # si dos tokens comparten color, gana el de _PRIMERO (blanco = tarjeta, no letra sobre el acento)
    orden = sorted(viejos, key=lambda n: _PRIMERO.index(n) if n in _PRIMERO else len(_PRIMERO))
    for nombre in orden:
        viejo = viejos[nombre]
        if viejo and nuevos.get(nombre) and viejo.upper() not in mapa:
            mapa[viejo.upper()] = nuevos[nombre]
    return mapa


def colores() -> dict[str, str]:
    """{nombre: color} de los tokens de color del modo actual (los mosaicos como NOMBRE_TINTE y
    NOMBRE_TRAZO). Vacio antes del primer `usar`."""
    g = globals()
    salida: dict[str, str] = {}
    for clave, valor in CLARO.items():
        actual = g.get(clave)
        if isinstance(valor, str) and isinstance(actual, str):
            salida[clave] = actual
        elif isinstance(valor, tuple) and isinstance(actual, tuple):
            salida[clave + "_TINTE"], salida[clave + "_TRAZO"] = actual
    return salida


def oscuro() -> bool:
    return MODO == "oscuro"


def al_cambiar(funcion: Callable[[], None]) -> Callable[[], None]:
    """Registra `funcion` para llamarla despues de cada cambio de modo (para widgets que guardan
    iconos o colores ya hechos). Los metodos se guardan con referencia debil."""
    import weakref
    try:
        _al_cambiar.append(weakref.WeakMethod(funcion))
    except TypeError:
        _al_cambiar.append(lambda f=funcion: f)
    return funcion


def avisar_cambio() -> None:
    """Llama lo registrado con `al_cambiar` (y olvida los metodos de objetos que ya no existen)."""
    vivos = []
    for ref in _al_cambiar:
        f = ref()
        if f is None:
            continue
        vivos.append(ref)
        try:
            f()
        except RuntimeError:          # widget de Qt ya borrado
            vivos.pop()
    _al_cambiar[:] = vivos


usar("claro")


def mosaico_de(clave: str) -> tuple[str, str]:
    """(tinte, color del icono) del mosaico de una seccion; azul petroleo si no se conoce."""
    return SECCIONES.get(clave, MAR)


def seccion(clave: str) -> tuple[str, str, str]:
    """Compatibilidad con las paginas de antes, que pedian (color, color 2, texto encima) para pintar
    botones y acentos con el color de su seccion. Ahora la interfaz usa un solo acento: siempre
    devuelve el acento. Para la identidad de la seccion usa `mosaico_de` (o comunes.MosaicoIcono)."""
    return ACENTO, ACENTO_HOVER, SOBRE_ACENTO


# ================================================================ forma y letra
RADIO_TARJETA = 20
RADIO = 12                   # botones, campos, mosaicos
RADIO_CHICO = 8
# sombra de las tarjetas: 0 1px 2px rgba(31,35,40,.06) + 0 8px 24px rgba(31,35,40,.06)
SOMBRA_MARGEN = (8, 4, 8, 12)    # lo que una Tarjeta deja alrededor para pintar su sombra (izq, arr, der, ab)

T_TITULO = 30                # titulo de pagina, semibold
T_ENCABEZADO = 19            # titulos de grupo / de tarjeta
T_CUERPO = 14
T_GRANDE = 15                # subtitulo de pagina y textos destacados
T_CAPTION = 13
T_CIFRA_XL = 64              # la cifra protagonista de la pagina
T_CIFRA_L = 40
T_CIFRA_M = 26
T_CIFRA_S = 22

DURACION = 200               # ms de las transiciones (150-250)


def rgba(color: str, alfa: float) -> str:
    c = QColor(color)
    return f"rgba({c.red()}, {c.green()}, {c.blue()}, {alfa})"


def con_alfa(color: str, alfa: float) -> QColor:
    c = QColor(color)
    c.setAlphaF(max(0.0, min(1.0, alfa)))
    return c


def mezcla(a: str, b: str, t: float) -> str:
    """Color entre `a` (t=0) y `b` (t=1)."""
    ca, cb = QColor(a), QColor(b)
    return QColor(round(ca.red() + (cb.red() - ca.red()) * t), round(ca.green() + (cb.green() - ca.green()) * t),
                  round(ca.blue() + (cb.blue() - ca.blue()) * t)).name()


def _primera(familias: tuple[str, ...]) -> str:
    try:
        instaladas = set(QFontDatabase.families())
    except Exception:     # noqa: BLE001
        return "Segoe UI"
    return next((f for f in familias if f in instaladas), "Segoe UI")


def familia() -> str:
    return _primera(("Segoe UI Variable", "Segoe UI Variable Text", "Segoe UI"))


def familia_titulos() -> str:
    return _primera(("Segoe UI Variable", "Segoe UI Variable Display", "Segoe UI"))


def familia_mono() -> str:
    return _primera(("Cascadia Mono", "Consolas", "Courier New"))


def fuente(px: int, peso: int = 400, espaciado: float = 0.0) -> QFont:
    """Fuente del tema en pixeles. peso: 400 normal, 600 semibold. `espaciado` en px (las cifras
    grandes usan -1.5). Pensada para pintar a mano o para widgets sin hoja de estilo propia."""
    f = QFont(familia_titulos() if px >= 20 else familia())
    f.setPixelSize(px)
    f.setWeight(QFont.Weight(peso))
    if espaciado:
        f.setLetterSpacing(QFont.AbsoluteSpacing, espaciado)
    f.setHintingPreference(QFont.PreferNoHinting)
    return f


def _recurso(nombre: str) -> str:
    """Ruta (con / para la hoja de estilo) de un archivo de recursos/, tambien dentro del .exe."""
    import sys
    from pathlib import Path
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    return (base / "recursos" / nombre).as_posix()


_TRAZOS_QSS = {"palomita": ('stroke-width="2.4"', '<path d="M3.6 8.4l2.9 2.9 5.9-6.3"/>'),
               "flecha_abajo": ('stroke-width="1.8"', '<path d="M4.5 6.5l3.5 3.5 3.5-3.5"/>'),
               "flecha_arriba": ('stroke-width="1.8"', '<path d="M4.5 9.5l3.5-3.5 3.5 3.5"/>')}


def _svg_tema(nombre: str, color: str) -> str:
    """Ruta (con /) de un SVG de la hoja de estilo (palomita, flechas) pintado con `color`. Se
    escribe una vez por color en %TEMP%\\nightkeeper_tema; si no se puede, el de recursos/."""
    import tempfile
    from pathlib import Path
    grosor, trazo = _TRAZOS_QSS[nombre]
    ruta = Path(tempfile.gettempdir()) / "nightkeeper_tema" / f"{nombre}_{color.lstrip('#').lower()}.svg"
    if not ruta.exists():
        try:
            ruta.parent.mkdir(parents=True, exist_ok=True)
            ruta.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" '
                            f'stroke="{color}" {grosor} stroke-linecap="round" stroke-linejoin="round">'
                            f'{trazo}</svg>', encoding="utf-8")
        except OSError:
            return _recurso(f"{nombre}.svg")
    return ruta.as_posix()


# ================================================================ hoja de estilo
def _qss(fam: str, titulos: str) -> str:
    palomita = _svg_tema("palomita", SOBRE_ACENTO)
    flecha = _svg_tema("flecha_abajo", SECUNDARIO)
    arriba = _svg_tema("flecha_arriba", SECUNDARIO)
    # Una familia por regla, ya resuelta a una instalada: con lista de respaldo («"X", "Y"») Qt
    # arma la cadena de respaldos al primer pintado y el arranque se alarga (~250 ms en 1.9).
    mono = familia_mono()
    return f"""
/* la letra base (familia y 14 px) la pone app.setFont: asi setFont() de cada widget sigue valiendo */
* {{ color: {TEXTO}; }}
QWidget#raiz, QStackedWidget, QStackedWidget > QWidget {{ background: transparent; }}
QScrollArea#paginaDesplazable, QScrollArea#paginaDesplazable > QWidget#qt_scrollarea_viewport,
QScrollArea#rielDesplazable, QScrollArea#rielDesplazable > QWidget#qt_scrollarea_viewport {{
    background: transparent; border: none; }}
QDialog, QMessageBox {{ background: {SUPERFICIE}; }}
QLabel {{ background: transparent; }}
QToolTip {{ background: {TOOLTIP_FONDO}; color: {TOOLTIP_TEXTO}; border: none; padding: 6px 10px; border-radius: 8px;
    font-size: {T_CAPTION}px; }}
a {{ color: {ACENTO}; }}

/* ---- barra de titulo propia */
QWidget#barraTitulo {{ background: transparent; }}
QPushButton#botonVentana, QPushButton#botonCerrar {{ background: transparent; border: none; border-radius: 0;
    min-height: 0; min-width: 46px; max-width: 46px; padding: 0; }}
QPushButton#botonVentana:hover {{ background: {HOVER_NEUTRO}; }}
QPushButton#botonCerrar:hover {{ background: {CERRAR_HOVER}; }}
QPushButton#botonVersion {{ background: {ACENTO_TINTE}; color: {ACENTO_HOVER}; border: none; border-radius: 13px;
    min-height: 26px; max-height: 26px; padding: 0 12px; font-size: {T_CAPTION}px; font-weight: 600; }}
QPushButton#botonVersion:hover {{ background: {ACENTO_TINTE_HOVER}; }}
QPushButton#botonBarra {{ background: transparent; border: none; border-radius: 10px; min-height: 30px;
    max-height: 30px; padding: 0 10px; color: {SECUNDARIO}; font-size: {T_CAPTION}px; font-weight: 400; }}
QPushButton#botonBarra:hover {{ background: {HOVER_NEUTRO}; color: {TEXTO}; }}
QPushButton#botonTema {{ background: transparent; border: none; border-radius: 10px; min-height: 30px;
    max-height: 30px; min-width: 32px; max-width: 32px; padding: 0; }}
QPushButton#botonTema:hover {{ background: {HOVER_NEUTRO}; }}
QPushButton#botonTema::menu-indicator {{ image: none; width: 0; }}
QLabel#avisoAdmin {{ background: {AVISO_TINTE}; color: {AVISO_TEXTO}; border-radius: 13px; padding: 4px 12px;
    font-size: {T_CAPTION}px; font-weight: 600; }}

/* ---- riel de navegacion: ventana.BotonRiel se pinta solo (fondo, icono y nombre corto con los
   tokens de este modulo); aqui solo se quita el alto minimo de los botones normales */
QFrame#lateral {{ background: transparent; border: none; }}
QPushButton#nav {{ background: transparent; border: 2px solid transparent; border-radius: 14px; padding: 0;
    min-height: 0; }}
QPushButton#nav:hover {{ background: {HOVER_NEUTRO}; }}
QPushButton#nav:checked {{ background: {ACENTO_TINTE}; }}
QPushButton#nav:focus {{ border: 2px solid {ACENTO}; }}

/* ---- textos */
QLabel#titulo {{ font-family: "{titulos}"; font-size: {T_TITULO}px; font-weight: 600; }}
QLabel#subtitulo {{ color: {SECUNDARIO}; font-size: {T_GRANDE}px; }}
QFrame#cabecera[compacta="true"] QLabel#titulo {{ font-size: 24px; }}
QFrame#cabecera[compacta="true"] QLabel#subtitulo {{ font-size: {T_CUERPO}px; }}
QLabel#encabezado {{ font-family: "{titulos}"; font-size: {T_ENCABEZADO}px; font-weight: 600; }}
QLabel#estado {{ color: {SECUNDARIO}; font-size: {T_CAPTION}px; }}
QLabel#total {{ font-family: "{titulos}"; font-size: 18px; font-weight: 600; }}
QLabel#grande {{ font-family: "{titulos}"; font-size: {T_CIFRA_L}px; font-weight: 600; }}
QLabel#tenue, QLabel#caption {{ font-size: {T_CAPTION}px; color: {SECUNDARIO}; }}
QLabel#seccion {{ font-size: {T_CAPTION}px; font-weight: 600; color: {SUAVE}; }}
/* rotulo encima de la cifra protagonista de una tarjeta («Limpieza inteligente», «Memoria en uso») */
QLabel#rotulo {{ font-size: {T_CUERPO}px; font-weight: 400; color: {SECUNDARIO}; }}
QLabel#fuerte {{ font-weight: 600; }}
QLabel#enlace {{ color: {ACENTO}; }}

/* ---- tarjetas: las de comunes.Tarjeta se pintan solas (con sombra); las de antes llevan un filo */
QFrame#tarjetaPintada {{ background: transparent; border: none; }}
QFrame#tarjeta, QFrame#ficha {{ background: {SUPERFICIE}; border: 1px solid {LINEA}; border-radius: {RADIO_TARJETA}px; }}
QFrame#ficha:hover {{ border-color: {BORDE}; }}
QFrame#banda {{ background: {ACENTO_TINTE}; border: none; border-radius: 16px; }}
QFrame#aviso {{ background: {AVISO_TINTE}; border: none; border-radius: 16px; }}
QFrame#alerta {{ background: {ERROR_TINTE}; border: none; border-radius: 16px; }}
QFrame#separador {{ background: {LINEA}; border: none; min-height: 1px; max-height: 1px; }}
QFrame#cabecera {{ background: transparent; border: none; }}
QLabel#datoValor {{ font-family: "{titulos}"; font-size: {T_CIFRA_S}px; font-weight: 600; }}
QLabel#datoEtiqueta {{ font-size: {T_CAPTION}px; color: {SECUNDARIO}; }}
QFrame#separadorDato {{ background: {LINEA}; max-width: 1px; min-width: 1px; border: none; }}

/* ---- botones: secundario (por defecto), principal, peligro, fantasma, chip */
QPushButton {{
    background: {SUPERFICIE}; border: 1px solid {BORDE}; border-radius: {RADIO}px; padding: 0 18px;
    min-height: 38px; font-weight: 600; color: {TEXTO};
}}
QPushButton:hover {{ background: {SUPERFICIE_SUAVE}; border-color: {BORDE_FUERTE}; }}
QPushButton:pressed {{ background: {HUNDIDO}; }}
QPushButton:disabled {{ color: {DESHABILITADO}; background: {DESHAB_FONDO}; border-color: {DESHAB_BORDE}; }}
QPushButton[principal="true"] {{ background: {ACENTO}; border: 1px solid {ACENTO}; color: {SOBRE_ACENTO}; }}
QPushButton[principal="true"]:hover {{ background: {ACENTO_HOVER}; border-color: {ACENTO_HOVER}; }}
QPushButton[principal="true"]:pressed {{ background: {ACENTO_PULSADO}; }}
QPushButton[principal="true"]:disabled {{ background: {PRINCIPAL_DESHAB}; border-color: {PRINCIPAL_DESHAB};
    color: {PRINCIPAL_DESHAB_TEXTO}; }}
QPushButton[peligro="true"] {{ background: {SUPERFICIE}; border: 1px solid {PELIGRO_BORDE}; color: {ERROR_TEXTO}; }}
QPushButton[peligro="true"]:hover {{ background: {PELIGRO_HOVER}; border-color: {PELIGRO_HOVER_BORDE}; }}
QPushButton[peligro="true"]:pressed {{ background: {ERROR_TINTE}; }}
QPushButton[peligro="true"]:disabled {{ color: {PELIGRO_DESHAB_TEXTO}; border-color: {PELIGRO_DESHAB_BORDE};
    background: {DESHAB_FONDO}; }}
QPushButton[fantasma="true"] {{ background: transparent; border: 1px solid transparent; color: {ACENTO}; padding: 0 10px; }}
QPushButton[fantasma="true"]:hover {{ background: {ACENTO_TINTE}; }}
QPushButton[fantasma="true"]:disabled {{ background: transparent; color: {DESHABILITADO}; }}
QPushButton[chip="true"] {{
    background: {SUPERFICIE}; border: 1px solid {BORDE}; border-radius: 16px; color: {SUAVE};
    min-height: 32px; padding: 0 14px; font-weight: 600;   /* mismo peso marcado o no: no cambia de ancho */
}}
QPushButton[chip="true"]:hover {{ border-color: {BORDE_FUERTE}; }}
QPushButton[chip="true"]:checked {{ background: {ACENTO_TINTE}; border-color: {ACENTO_TINTE}; color: {ACENTO_HOVER}; }}
QPushButton[perfil="true"] {{ min-height: 64px; border-radius: 16px; font-size: {T_GRANDE}px; }}
QPushButton[perfil="true"]:checked {{ background: {ACENTO_TINTE}; border: 1px solid {ACENTO}; color: {ACENTO_HOVER}; }}
QToolButton {{ background: transparent; border: none; border-radius: 10px; padding: 4px; }}
QToolButton:hover {{ background: {HOVER_NEUTRO}; }}

/* ---- campos */
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit, QTimeEdit {{
    background: {SUPERFICIE}; border: 1px solid {BORDE}; border-radius: {RADIO}px; padding: 0 12px;
    min-height: 38px; selection-background-color: {ACENTO_TINTE}; selection-color: {TEXTO};
}}
QLineEdit:hover, QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover {{ border-color: {BORDE_FUERTE}; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{ border: 2px solid {ACENTO}; padding: 0 11px; }}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled {{ color: {DESHABILITADO}; background: {DESHAB_FONDO}; }}
QComboBox::drop-down {{ border: none; width: 30px; }}
QComboBox::down-arrow {{ image: url("{flecha}"); width: 16px; height: 16px; }}
QComboBox QAbstractItemView {{ background: {SUPERFICIE}; border: 1px solid {BORDE}; border-radius: 10px;
    selection-background-color: {ACENTO_TINTE}; selection-color: {TEXTO}; outline: none; padding: 4px; }}
QSpinBox, QDoubleSpinBox {{ padding-right: 26px; }}
QSpinBox:focus, QDoubleSpinBox:focus {{ padding-right: 25px; }}
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{
    subcontrol-origin: border; width: 24px; border: none; background: transparent; }}
QSpinBox::up-button, QDoubleSpinBox::up-button {{ subcontrol-position: top right; margin: 3px 3px 0 0;
    border-top-right-radius: 9px; }}
QSpinBox::down-button, QDoubleSpinBox::down-button {{ subcontrol-position: bottom right; margin: 0 3px 3px 0;
    border-bottom-right-radius: 9px; }}
QSpinBox::up-button:hover, QSpinBox::down-button:hover, QDoubleSpinBox::up-button:hover,
QDoubleSpinBox::down-button:hover {{ background: {HUNDIDO}; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url("{arriba}"); width: 12px; height: 12px; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url("{flecha}"); width: 12px; height: 12px; }}
QSpinBox::up-arrow:disabled, QSpinBox::down-arrow:disabled {{ image: none; }}
QCheckBox, QRadioButton {{ spacing: 10px; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border: 1.5px solid {CHECK_BORDE}; border-radius: 6px; background: {SUPERFICIE}; }}
QCheckBox::indicator:hover {{ border-color: {ACENTO}; }}
QCheckBox::indicator:checked {{ background: {ACENTO}; border-color: {ACENTO}; image: url("{palomita}"); }}
QCheckBox::indicator:disabled {{ background: {DESHAB_FONDO}; border-color: {DESHAB_BORDE}; }}
QCheckBox:disabled, QRadioButton:disabled {{ color: {DESHABILITADO}; }}
QRadioButton::indicator {{ width: 18px; height: 18px; border: 1.5px solid {CHECK_BORDE}; border-radius: 10px; background: {SUPERFICIE}; }}
QRadioButton::indicator:checked {{ border: 5px solid {ACENTO}; }}

/* ---- tablas, arboles y listas: blancas, filas altas y separadores finos */
QTableWidget, QTableView, QTreeWidget, QTreeView, QListWidget, QListView {{
    background: {SUPERFICIE}; border: 1px solid {LINEA}; border-radius: 16px; outline: none;
    gridline-color: transparent; alternate-background-color: {SUPERFICIE};
    selection-background-color: {ACENTO_TINTE}; selection-color: {TEXTO};
}}
QTableView::item, QTreeView::item {{ padding: 0 10px; border: none; border-bottom: 1px solid {LINEA}; }}
QListView::item {{ padding: 6px 10px; border: none; }}
QTableView::item:hover, QTreeView::item:hover, QListView::item:hover {{ background: {SUPERFICIE_SUAVE}; }}
QTableView::item:selected, QTreeView::item:selected, QListView::item:selected {{ background: {ACENTO_TINTE}; color: {TEXTO}; }}
QTableView::indicator, QTreeView::indicator, QListView::indicator {{ width: 18px; height: 18px;
    border: 1.5px solid {CHECK_BORDE}; border-radius: 6px; background: {SUPERFICIE}; }}
QTableView::indicator:checked, QTreeView::indicator:checked, QListView::indicator:checked {{
    background: {ACENTO}; border-color: {ACENTO}; image: url("{palomita}"); }}
QHeaderView {{ background: transparent; border: none; }}
QHeaderView::section {{
    background: {SUPERFICIE}; color: {SECUNDARIO}; border: none; border-bottom: 1px solid {LINEA};
    padding: 10px 10px; font-size: {T_CAPTION}px; font-weight: 600;
}}
QHeaderView::section:first {{ border-top-left-radius: 16px; }}
QHeaderView::section:last {{ border-top-right-radius: 16px; }}
/* hueco a la derecha del titulo: la flecha de orden no queda pegada a «Tamaño» (alineado a la derecha) */
QHeaderView::section:horizontal {{ padding-right: 18px; }}
QHeaderView::up-arrow, QHeaderView::down-arrow {{ width: 12px; height: 12px; }}
QHeaderView::up-arrow {{ image: url("{arriba}"); }}
QHeaderView::down-arrow {{ image: url("{flecha}"); }}
/* tabla o arbol dentro de una Tarjeta (comunes.sin_marco): sin filo propio; el foco del teclado
   sigue marcandose con un filo indigo fino */
QTableWidget[enTarjeta="true"], QTableView[enTarjeta="true"], QTreeView[enTarjeta="true"],
QTreeWidget[enTarjeta="true"] {{ border: 1px solid transparent; border-radius: 14px; background: transparent; }}
QTableView[enTarjeta="true"]:focus, QTreeView[enTarjeta="true"]:focus {{ border: 1px solid {ACENTO}; }}
QTableView[enTarjeta="true"] QHeaderView::section:first, QTreeView[enTarjeta="true"] QHeaderView::section:first {{
    border-top-left-radius: 14px; }}
QTableView[enTarjeta="true"] QHeaderView::section:last, QTreeView[enTarjeta="true"] QHeaderView::section:last {{
    border-top-right-radius: 14px; }}
QTableCornerButton::section {{ background: transparent; border: none; }}

QProgressBar {{ background: {HUNDIDO}; border: none; border-radius: 3px; max-height: 6px; min-height: 6px; }}
QProgressBar::chunk {{ background: {ACENTO}; border-radius: 3px; }}
QPlainTextEdit, QTextEdit, QTextBrowser {{ background: {SUPERFICIE_SUAVE}; border: 1px solid {LINEA}; border-radius: {RADIO}px;
    padding: 10px; selection-background-color: {ACENTO_TINTE}; selection-color: {TEXTO}; }}
QPlainTextEdit {{ font-family: "{mono}"; font-size: 12px; }}

QTabWidget::pane {{ border: none; }}
QTabBar::tab {{ background: transparent; color: {SECUNDARIO}; border: none; border-radius: 10px; padding: 8px 14px;
    margin-right: 4px; font-weight: 600; }}
QTabBar::tab:hover {{ background: {HOVER_NEUTRO}; color: {TEXTO}; }}
QTabBar::tab:selected {{ background: {ACENTO_TINTE}; color: {ACENTO_HOVER}; }}
QGroupBox {{ background: {SUPERFICIE}; border: 1px solid {LINEA}; border-radius: 16px; margin-top: 22px; padding: 14px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 6px; color: {SUAVE}; font-weight: 600; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 4px 2px 4px 0; }}
QScrollBar::handle:vertical {{ background: {SCROLL}; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {SCROLL_HOVER}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 0 4px 2px 4px; }}
QScrollBar::handle:horizontal {{ background: {SCROLL}; border-radius: 4px; min-width: 30px; }}
QScrollBar::handle:horizontal:hover {{ background: {SCROLL_HOVER}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QMessageBox QLabel {{ font-size: {T_CUERPO}px; }}
QMenu {{ background: {SUPERFICIE}; border: 1px solid {BORDE}; padding: 6px; border-radius: 12px; }}
QMenu::item {{ padding: 8px 18px; border-radius: 8px; }}
QMenu::item:selected {{ background: {ACENTO_TINTE}; color: {TEXTO}; }}
QMenu::separator {{ height: 1px; background: {LINEA}; margin: 4px 8px; }}
"""


def _qss_foco() -> str:
    """Aro de foco del teclado (va al final para ganarle a las demas reglas)."""
    return f"""
QPushButton:focus, QPushButton[chip="true"]:focus, QPushButton[perfil="true"]:focus,
QPushButton[peligro="true"]:focus, QPushButton[fantasma="true"]:focus {{ border: 2px solid {ACENTO}; }}
QPushButton[principal="true"]:focus {{ border: 2px solid {TEXTO}; }}
QPushButton#nav:focus {{ border: 2px solid {ACENTO}; }}
QTableView:focus, QTreeView:focus, QListView:focus {{ border: 1px solid {ACENTO}; }}
QCheckBox::indicator:focus, QRadioButton::indicator:focus {{ border: 2px solid {ACENTO}; }}
"""


def aplicar(app: QApplication) -> None:
    app.setStyle("Fusion")
    paleta = QPalette()
    for rol, color in ((QPalette.Window, FONDO), (QPalette.Base, SUPERFICIE),
                       (QPalette.AlternateBase, SUPERFICIE), (QPalette.Button, SUPERFICIE),
                       (QPalette.WindowText, TEXTO), (QPalette.Text, TEXTO),
                       (QPalette.ButtonText, TEXTO), (QPalette.Highlight, ACENTO),
                       (QPalette.HighlightedText, SOBRE_ACENTO), (QPalette.Link, ACENTO),
                       (QPalette.ToolTipBase, TOOLTIP_FONDO), (QPalette.ToolTipText, TOOLTIP_TEXTO),
                       (QPalette.PlaceholderText, SECUNDARIO), (QPalette.Mid, BORDE),
                       (QPalette.Light, SUPERFICIE), (QPalette.Midlight, LINEA), (QPalette.Dark, BORDE_FUERTE)):
        paleta.setColor(rol, QColor(color))
    for rol in (QPalette.Text, QPalette.WindowText, QPalette.ButtonText):
        paleta.setColor(QPalette.Disabled, rol, QColor(DESHABILITADO))
    app.setPalette(paleta)
    fam = familia()
    base = QFont(fam)
    base.setPixelSize(T_CUERPO)
    app.setFont(base)
    app.setStyleSheet(_qss(fam, familia_titulos()) + _qss_foco())
