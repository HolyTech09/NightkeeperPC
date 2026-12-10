"""Tema «Bento amable»: claro y calido, tarjetas blancas con sombra suave y un solo acento indigo.

Reglas:
- Fondo #F6F5F2, tarjetas blancas de radio 20 con sombra suave (nada de bordes de neon ni brillos).
- UN acento: indigo #4F5BD5 para acciones principales, seleccion, foco y enlaces.
- Los colores de estado (verde, ambar, rojo) solo dicen estados.
- La identidad de cada seccion esta SOLO en su mosaico pastel (`SECCIONES`: tinte + color del icono);
  el resto de la interfaz no cambia de color de una seccion a otra.
"""
from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication

# ================================================================ colores
# ---- superficies
FONDO = "#F6F5F2"            # la ventana
SUPERFICIE = "#FFFFFF"       # tarjetas, tablas, campos, dialogos
SUPERFICIE_SUAVE = "#FAF9F7"  # fila con el raton encima, zonas hundidas dentro de una tarjeta
HUNDIDO = "#F1EFEB"          # fondo de botones secundarios al pulsar, pistas de barras
LINEA = "#EEECE8"            # separadores finos entre filas
BORDE = "#E2DFD9"            # contorno de campos y botones secundarios
BORDE_FUERTE = "#CFCBC4"     # contorno con el raton encima
SOMBRA = "#1F2328"           # color base de las sombras (con alfa 0.06)

# ---- texto (todos pasan AA sobre FONDO y SUPERFICIE)
TEXTO = "#1F2328"            # tinta: 14.5:1 sobre el fondo
SECUNDARIO = "#6B7075"       # 4.6:1 sobre el fondo, 5.0:1 sobre blanco
SUAVE = "#454A50"            # texto de cuerpo un poco mas suave que la tinta
TENUE = SECUNDARIO
APAGADO = SECUNDARIO         # «—», sin dato
DESHABILITADO = "#A4A8AC"    # controles apagados (no necesitan AA)

# ---- el acento (uno solo)
ACENTO = "#4F5BD5"           # indigo: 5.5:1 con texto blanco encima
ACENTO_HOVER = "#3B45A8"
ACENTO_PULSADO = "#333C93"
ACENTO_TINTE = "#E8ECFF"     # seleccion, chips marcados, aro del boton Analizar
ACENTO_TINTE_HOVER = "#DCE2FF"
SOBRE_ACENTO = "#FFFFFF"

# ---- estado: relleno (puntos, anillos, barras) y texto (pasa AA)
OK, OK_TEXTO, OK_TINTE = "#2F9E6E", "#1E7A52", "#E3F4EC"
AVISO, AVISO_TEXTO, AVISO_TINTE = "#C98A1B", "#8F5F0B", "#FFF1DC"
ERROR, ERROR_TEXTO, ERROR_TINTE = "#C2413B", "#B0342F", "#FDE8E8"

# nombres que ya usan las paginas: son los de TEXTO (los ponen como color de letra)
VERDE = OK_TEXTO
AMBAR = AVISO_TEXTO
ROJO = ERROR_TEXTO
PELIGRO_TEXTO = ERROR_TEXTO

# ================================================================ identidad de cada seccion
# Solo el mosaico pastel cambia: (tinte del fondo, color del trazo del icono).
INDIGO = ("#E8ECFF", "#4F5BD5")
MENTA = ("#E3F4EC", "#2F7D5B")
MIEL = ("#FFF1DC", "#9A6512")
LILA = ("#F3E8FF", "#7A4BB8")
ROSA = ("#FDE8E8", "#B03A3A")

SECCIONES: dict[str, tuple[str, str]] = {
    "panel": INDIGO,
    "limpieza": MENTA,
    "espacio": MENTA,
    "rendimiento": INDIGO,
    "desinstalador": ROSA,
    "actualizar": MIEL,
    "drivers": LILA,
    "inicio": MIEL,
    "privacidad": MENTA,
    "herramientas": INDIGO,
    "equipo": LILA,
}


def mosaico_de(clave: str) -> tuple[str, str]:
    """(tinte, color del icono) del mosaico de una seccion; indigo si no se conoce."""
    return SECCIONES.get(clave, INDIGO)


def seccion(clave: str) -> tuple[str, str, str]:
    """Compatibilidad con las paginas de antes, que pedian (color, color 2, texto encima) para pintar
    botones y acentos con el color de su seccion. Ahora la interfaz usa un solo acento: siempre
    devuelve el indigo. Para la identidad de la seccion usa `mosaico_de` (o comunes.MosaicoIcono)."""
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


# ================================================================ hoja de estilo
def _qss(fam: str, titulos: str) -> str:
    palomita = _recurso("palomita.svg")
    flecha = _recurso("flecha_abajo.svg")
    arriba = _recurso("flecha_arriba.svg")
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
QToolTip {{ background: {TEXTO}; color: #FFFFFF; border: none; padding: 6px 10px; border-radius: 8px;
    font-size: {T_CAPTION}px; }}
a {{ color: {ACENTO}; }}

/* ---- barra de titulo propia */
QWidget#barraTitulo {{ background: transparent; }}
QPushButton#botonVentana, QPushButton#botonCerrar {{ background: transparent; border: none; border-radius: 0;
    min-height: 0; min-width: 46px; max-width: 46px; padding: 0; }}
QPushButton#botonVentana:hover {{ background: #E9E7E3; }}
QPushButton#botonCerrar:hover {{ background: #C42B1C; }}
QPushButton#botonVersion {{ background: {ACENTO_TINTE}; color: {ACENTO_HOVER}; border: none; border-radius: 13px;
    min-height: 26px; max-height: 26px; padding: 0 12px; font-size: {T_CAPTION}px; font-weight: 600; }}
QPushButton#botonVersion:hover {{ background: {ACENTO_TINTE_HOVER}; }}
QPushButton#botonBarra {{ background: transparent; border: none; border-radius: 10px; min-height: 30px;
    max-height: 30px; padding: 0 10px; color: {SECUNDARIO}; font-size: {T_CAPTION}px; font-weight: 400; }}
QPushButton#botonBarra:hover {{ background: #ECEAE6; color: {TEXTO}; }}
QLabel#avisoAdmin {{ background: {AVISO_TINTE}; color: {AVISO_TEXTO}; border-radius: 13px; padding: 4px 12px;
    font-size: {T_CAPTION}px; font-weight: 600; }}

/* ---- riel de navegacion */
QFrame#lateral {{ background: transparent; border: none; }}
QPushButton#nav {{ background: transparent; border: 2px solid transparent; border-radius: 14px; padding: 0;
    min-height: 0; }}
QPushButton#nav:hover {{ background: #ECEAE6; }}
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
QPushButton:disabled {{ color: {DESHABILITADO}; background: #F8F7F5; border-color: #ECEAE6; }}
QPushButton[principal="true"] {{ background: {ACENTO}; border: 1px solid {ACENTO}; color: {SOBRE_ACENTO}; }}
QPushButton[principal="true"]:hover {{ background: {ACENTO_HOVER}; border-color: {ACENTO_HOVER}; }}
QPushButton[principal="true"]:pressed {{ background: {ACENTO_PULSADO}; }}
QPushButton[principal="true"]:disabled {{ background: #E4E6F6; border-color: #E4E6F6; color: #8C91B5; }}
QPushButton[peligro="true"] {{ background: {SUPERFICIE}; border: 1px solid #EBCFCC; color: {ERROR_TEXTO}; }}
QPushButton[peligro="true"]:hover {{ background: #FDF3F2; border-color: #DCA5A0; }}
QPushButton[peligro="true"]:pressed {{ background: {ERROR_TINTE}; }}
QPushButton[peligro="true"]:disabled {{ color: #D2A3A0; border-color: #F1E3E2; background: #FCF9F8; }}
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
QToolButton:hover {{ background: #ECEAE6; }}

/* ---- campos */
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit, QTimeEdit {{
    background: {SUPERFICIE}; border: 1px solid {BORDE}; border-radius: {RADIO}px; padding: 0 12px;
    min-height: 38px; selection-background-color: {ACENTO_TINTE}; selection-color: {TEXTO};
}}
QLineEdit:hover, QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover {{ border-color: {BORDE_FUERTE}; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{ border: 2px solid {ACENTO}; padding: 0 11px; }}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled {{ color: {DESHABILITADO}; background: #F8F7F5; }}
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
QCheckBox::indicator {{ width: 18px; height: 18px; border: 1.5px solid #C9C5BE; border-radius: 6px; background: {SUPERFICIE}; }}
QCheckBox::indicator:hover {{ border-color: {ACENTO}; }}
QCheckBox::indicator:checked {{ background: {ACENTO}; border-color: {ACENTO}; image: url("{palomita}"); }}
QCheckBox::indicator:disabled {{ background: #F3F2EF; border-color: #E2DFD9; }}
QCheckBox:disabled, QRadioButton:disabled {{ color: {DESHABILITADO}; }}
QRadioButton::indicator {{ width: 18px; height: 18px; border: 1.5px solid #C9C5BE; border-radius: 10px; background: {SUPERFICIE}; }}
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
    border: 1.5px solid #C9C5BE; border-radius: 6px; background: {SUPERFICIE}; }}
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
QTabBar::tab:hover {{ background: #ECEAE6; color: {TEXTO}; }}
QTabBar::tab:selected {{ background: {ACENTO_TINTE}; color: {ACENTO_HOVER}; }}
QGroupBox {{ background: {SUPERFICIE}; border: 1px solid {LINEA}; border-radius: 16px; margin-top: 22px; padding: 14px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 6px; color: {SUAVE}; font-weight: 600; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 4px 2px 4px 0; }}
QScrollBar::handle:vertical {{ background: #D6D3CD; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: #BDB9B2; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 0 4px 2px 4px; }}
QScrollBar::handle:horizontal {{ background: #D6D3CD; border-radius: 4px; min-width: 30px; }}
QScrollBar::handle:horizontal:hover {{ background: #BDB9B2; }}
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
                       (QPalette.ToolTipBase, TEXTO), (QPalette.ToolTipText, "#FFFFFF"),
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
