"""Tema «vidrio tecnologico»: fondo azul profundo, tarjetas translucidas y acentos cian-violeta."""
from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication

# ---- fondo (lo pinta efectos.Fondo)
FONDO_1 = "#060A16"
FONDO_2 = "#0A1430"
FONDO_3 = "#110B2E"
FONDO = FONDO_2
DIALOGO = "#0B1228"

# ---- vidrio
VIDRIO = "rgba(255, 255, 255, 0.045)"
VIDRIO_ALTO = "rgba(255, 255, 255, 0.075)"
VIDRIO_FUERTE = "rgba(255, 255, 255, 0.11)"
BORDE_VIDRIO = "rgba(255, 255, 255, 0.09)"
BORDE_VIDRIO_FUERTE = "rgba(255, 255, 255, 0.16)"

# ---- texto
TEXTO = "#EAF1FF"
SUAVE = "#C7D2E8"
TENUE = "#8C9AB8"
APAGADO = "#8592B2"         # «—», sin dato y deshabilitado: 4.6:1 sobre el vidrio (WCAG AA)

# ---- acentos
ACENTO = "#22D3EE"          # cian
ACENTO_CLARO = "#67E8F9"
AZUL = "#3B82F6"
VIOLETA = "#8B5CF6"
SOBRE_ACENTO = "#03131F"
VERDE = "#34D399"
AMBAR = "#FBBF24"
ROJO = "#FB7185"
PELIGRO_TEXTO = "#FDA4AF"

# ---- identidad de cada seccion: (color principal, color secundario, texto sobre el color)
# Cada seccion pinta con su color los botones principales, chips, casillas, selecciones,
# barras de avance, la cabecera, el boton del menu y los brillos del fondo.
SECCIONES = {
    "panel":         ("#22D3EE", "#8B5CF6", "#FFFFFF"),   # cian-violeta, la marca
    "limpieza":      ("#2DD4BF", "#0D9488", "#04140E"),   # menta (distinto del VERDE de «bien»)
    "rendimiento":   ("#FBBF24", "#F97316", "#1A0F00"),   # ambar-naranja
    "desinstalador": ("#F472B6", "#E11D48", "#FFFFFF"),   # coral-rosa (distinto del ROJO de error)
    "actualizar":    ("#60A5FA", "#2563EB", "#FFFFFF"),   # azul
    "drivers":       ("#A78BFA", "#7C3AED", "#FFFFFF"),   # violeta
    "inicio":        ("#38BDF8", "#0891B2", "#FFFFFF"),   # cielo
    "privacidad":    ("#818CF8", "#4338CA", "#FFFFFF"),   # indigo
    "herramientas":  ("#CBD5E1", "#64748B", "#0B1020"),   # acero
    "espacio":       ("#A3E635", "#65A30D", "#0F1A03"),   # lima (lejos del VERDE esmeralda de «bien»)
    "equipo":        ("#E879F9", "#C026D3", "#1A0420"),   # fucsia, entre el violeta y el coral
}


def seccion(clave: str) -> tuple[str, str, str]:
    return SECCIONES.get(clave, SECCIONES["panel"])


def rgba(color: str, alfa: float) -> str:
    c = QColor(color)
    return f"rgba({c.red()}, {c.green()}, {c.blue()}, {alfa})"


# nombres que usan las paginas
SUPERFICIE = "#121A33"
ELEVADO = "#1A2444"
FLOTANTE = "#22305A"
BORDE = "#1E2A4A"
BORDE_FUERTE = "#2A3A63"
BORDE_PUNTEADO = "#3A4C7A"


def con_alfa(color: str, alfa: float) -> QColor:
    c = QColor(color)
    c.setAlphaF(max(0.0, min(1.0, alfa)))
    return c


def _primera(familias: tuple[str, ...]) -> str:
    try:
        instaladas = set(QFontDatabase.families())
    except Exception:     # noqa: BLE001
        return "Segoe UI"
    return next((f for f in familias if f in instaladas), "Segoe UI")


def familia() -> str:
    return _primera(("Segoe UI Variable Text", "Segoe UI"))


def familia_titulos() -> str:
    return _primera(("Segoe UI Variable Display", "Segoe UI Semibold", "Segoe UI"))


def _qss(fam: str, titulos: str) -> str:
    # «fam» ya es una familia instalada (ver familia()). Una sola: con lista de respaldo
    # («"X", "Segoe UI"») Qt arma la cadena de respaldos al primer pintado: ~250 ms al abrir.
    grad_principal = f"qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {ACENTO}, stop:0.55 {AZUL}, stop:1 {VIOLETA})"
    grad_hover = f"qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {ACENTO_CLARO}, stop:0.55 #60A5FA, stop:1 #A78BFA)"
    return f"""
* {{ font-family: "{fam}"; font-size: 13px; color: {TEXTO}; }}
QWidget#raiz, QStackedWidget, QStackedWidget > QWidget {{ background: transparent; }}
QScrollArea#paginaDesplazable, QScrollArea#paginaDesplazable > QWidget#qt_scrollarea_viewport {{
    background: transparent; border: none; }}
QDialog, QMessageBox {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {DIALOGO}, stop:1 #120E30);
}}
QLabel {{ background: transparent; }}
QToolTip {{ background: #141D3A; color: {TEXTO}; border: 1px solid {BORDE_FUERTE}; padding: 6px 9px;
    border-radius: 6px; }}

/* ---- barra de titulo propia */
QWidget#barraTitulo {{ background: transparent; }}
QPushButton#botonVentana {{ background: transparent; border: none; border-radius: 0; min-height: 0;
    min-width: 46px; max-width: 46px; padding: 0; }}
QPushButton#botonVentana:hover {{ background: {VIDRIO_FUERTE}; }}
QPushButton#botonVersion {{ background: rgba(34, 211, 238, 0.16); color: {ACENTO}; border: 1px solid
    rgba(34, 211, 238, 0.45); border-radius: 12px; min-height: 0; padding: 3px 10px; font-weight: 600; }}
QPushButton#botonVersion:hover {{ background: rgba(34, 211, 238, 0.28); }}
QPushButton#botonCerrar {{ background: transparent; border: none; border-radius: 0; min-height: 0;
    min-width: 46px; max-width: 46px; padding: 0; border-top-right-radius: 8px; }}
QPushButton#botonCerrar:hover {{ background: #E5484D; }}

/* ---- barra lateral de vidrio */
QFrame#lateral {{ background: rgba(8, 12, 28, 0.55); border: none; border-right: 1px solid {BORDE_VIDRIO}; }}
QLabel#marca {{ font-family: "{titulos}"; font-size: 19px; font-weight: 700; }}
QLabel#marcaSub {{ font-size: 10px; color: {ACENTO}; letter-spacing: 2px; }}
QPushButton#nav {{
    background: transparent; border: 1px solid transparent; border-radius: 10px; text-align: left;
    padding: 0 14px; min-height: 34px; color: {SUAVE}; font-size: 13px; font-weight: 500;
}}
QPushButton#nav:hover {{ background: {VIDRIO}; border-color: {BORDE_VIDRIO}; }}
QPushButton#nav:checked {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 rgba(34, 211, 238, 0.22), stop:1 rgba(139, 92, 246, 0.06));
    border: 1px solid rgba(34, 211, 238, 0.35); color: #FFFFFF; font-weight: 700;
}}
QLabel#avisoAdmin {{ font-size: 11px; color: {AMBAR}; }}
QLabel#notaLateral {{ font-size: 11px; color: {TENUE}; }}

/* ---- textos */
QLabel#titulo {{ font-family: "{titulos}"; font-size: 26px; font-weight: 700; }}
QLabel#subtitulo {{ color: {TENUE}; font-size: 13px; }}
QLabel#estado {{ color: {TENUE}; }}
QLabel#total {{ font-family: "{titulos}"; font-size: 16px; font-weight: 700; }}
QLabel#grande {{ font-family: "{titulos}"; font-size: 30px; font-weight: 700; }}
QLabel#tenue {{ font-size: 12px; color: {TENUE}; }}
QLabel#seccion {{ font-size: 11px; font-weight: 700; color: {ACENTO}; letter-spacing: 1.5px; }}

/* ---- tarjetas de vidrio */
QFrame#tarjeta, QFrame#banda {{
    background: {VIDRIO}; border: 1px solid {BORDE_VIDRIO}; border-radius: 16px;
}}
QFrame#banda {{ background: rgba(34, 211, 238, 0.10); border-color: rgba(34, 211, 238, 0.45); }}
QFrame#ficha {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 rgba(255,255,255,0.075), stop:1 rgba(255,255,255,0.025));
    border: 1px solid {BORDE_VIDRIO}; border-radius: 16px;
}}
QFrame#ficha:hover {{ border-color: rgba(34, 211, 238, 0.45); }}

/* ---- botones */
QPushButton {{
    background: {VIDRIO_ALTO}; border: 1px solid {BORDE_VIDRIO_FUERTE};
    border-radius: 10px; padding: 0 16px; min-height: 36px; font-weight: 600; color: {TEXTO};
}}
QPushButton:hover {{ background: {VIDRIO_FUERTE}; border-color: rgba(34, 211, 238, 0.55); }}
QPushButton:pressed {{ background: rgba(255,255,255,0.05); }}
QPushButton:disabled {{ color: {APAGADO}; border-color: rgba(255,255,255,0.05); background: rgba(255,255,255,0.02); }}
QPushButton[principal="true"] {{
    background: {grad_principal}; border: 1px solid rgba(255,255,255,0.25); color: #FFFFFF;
    font-weight: 700; padding: 0 22px; border-radius: 18px; min-height: 38px;
}}
QPushButton[principal="true"]:hover {{ background: {grad_hover}; }}
QPushButton[principal="true"]:disabled {{ background: rgba(59,130,246,0.18); color: {APAGADO}; border-color: rgba(255,255,255,0.06); }}
QPushButton[peligro="true"] {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #F43F5E, stop:1 #BE185D);
    border: 1px solid rgba(255,255,255,0.22); color: #FFFFFF; font-weight: 700; border-radius: 18px;
    padding: 0 22px; min-height: 38px;
}}
QPushButton[peligro="true"]:hover {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #FB7185, stop:1 #DB2777); }}
QPushButton[peligro="true"]:disabled {{ background: rgba(244,63,94,0.15); color: #8A5A6B; }}
QPushButton[chip="true"] {{
    background: {VIDRIO}; border: 1px solid {BORDE_VIDRIO_FUERTE}; border-radius: 16px;
    color: {SUAVE}; min-height: 30px; padding: 0 16px; font-weight: 500;
}}
QPushButton[chip="true"]:checked {{
    background: rgba(34, 211, 238, 0.18); border-color: {ACENTO}; color: #FFFFFF;
}}
QPushButton[perfil="true"] {{ min-height: 64px; border-radius: 14px; font-size: 14px; }}
QPushButton[perfil="true"]:checked {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 rgba(34,211,238,0.35), stop:1 rgba(139,92,246,0.35));
    border: 1px solid {ACENTO}; color: #FFFFFF;
}}

/* ---- campos */
QLineEdit, QComboBox, QSpinBox {{
    background: rgba(0, 0, 0, 0.25); border: 1px solid {BORDE_VIDRIO_FUERTE}; border-radius: 10px;
    padding: 0 12px; min-height: 34px; selection-background-color: {ACENTO}; selection-color: {SOBRE_ACENTO};
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{ border-color: {ACENTO}; }}
QComboBox::drop-down {{ border: none; width: 26px; }}
QComboBox QAbstractItemView {{ background: #121B38; border: 1px solid {BORDE_FUERTE};
    selection-background-color: rgba(34,211,238,0.25); selection-color: {TEXTO}; outline: none; padding: 4px; }}
QSpinBox::up-button, QSpinBox::down-button {{ width: 16px; border: none; background: transparent; }}
QCheckBox {{ spacing: 9px; }}
QCheckBox::indicator {{ width: 17px; height: 17px; border: 1px solid {BORDE_VIDRIO_FUERTE};
    border-radius: 5px; background: rgba(0,0,0,0.25); }}
QCheckBox::indicator:hover {{ border-color: {ACENTO}; }}
QCheckBox::indicator:checked {{ background: {grad_principal}; border-color: {ACENTO};
    image: url("{_recurso("palomita.svg")}"); }}
QCheckBox:disabled {{ color: {APAGADO}; }}

/* ---- tablas de vidrio */
QTableWidget {{
    background: {VIDRIO}; border: 1px solid {BORDE_VIDRIO}; border-radius: 14px;
    gridline-color: transparent; outline: none; alternate-background-color: rgba(255,255,255,0.022);
    selection-background-color: rgba(34, 211, 238, 0.20); selection-color: #FFFFFF;
}}
QTableWidget::item {{ padding: 0 8px; border: none; }}
QTableWidget::item:hover {{ background: rgba(255,255,255,0.04); }}
QTableWidget::indicator {{ width: 16px; height: 16px; border: 1px solid {BORDE_VIDRIO_FUERTE};
    border-radius: 5px; background: rgba(0,0,0,0.3); }}
QTableWidget::indicator:checked {{ background: {grad_principal}; border-color: {ACENTO};
    image: url("{_recurso("palomita.svg")}"); }}
QHeaderView {{ background: transparent; }}
QHeaderView::section {{
    background: transparent; color: {TENUE}; border: none; border-bottom: 1px solid {BORDE_VIDRIO};
    padding: 9px 8px; font-size: 11px; font-weight: 700; text-transform: uppercase;
}}
QTableCornerButton::section {{ background: transparent; border: none; }}

QProgressBar {{ background: rgba(255,255,255,0.07); border: none; border-radius: 3px; max-height: 6px; }}
QProgressBar::chunk {{ background: {grad_principal}; border-radius: 3px; }}
QPlainTextEdit {{ background: rgba(0,0,0,0.3); border: 1px solid {BORDE_VIDRIO}; border-radius: 12px;
    padding: 10px; font-family: "Cascadia Mono", "Consolas"; font-size: 12px; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 4px 2px 4px 0; }}
QScrollBar::handle:vertical {{ background: rgba(255,255,255,0.14); border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: rgba(34,211,238,0.5); }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 0 4px 2px 4px; }}
QScrollBar::handle:horizontal {{ background: rgba(255,255,255,0.14); border-radius: 4px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QMessageBox QLabel {{ font-size: 13px; }}
QMenu {{ background: #121B38; border: 1px solid {BORDE_FUERTE}; padding: 6px; border-radius: 10px; }}
QMenu::item {{ padding: 8px 18px; border-radius: 7px; }}
QMenu::item:selected {{ background: rgba(34,211,238,0.22); }}
"""


def _recurso(nombre: str) -> str:
    """Ruta (con / para la hoja de estilo) de un archivo de recursos/, tambien dentro del .exe."""
    import sys
    from pathlib import Path
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    return (base / "recursos" / nombre).as_posix()


def _qss_seccion(clave: str) -> str:
    """Reglas que cambian el acento dentro de una seccion (y su boton del menu)."""
    c1, c2, sobre = seccion(clave)
    cl1, cl2 = QColor(c1).lighter(118).name(), QColor(c2).lighter(125).name()
    s = f'QWidget[seccion="{clave}"]'
    g = f"qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {c1}, stop:1 {c2})"
    gh = f"qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {cl1}, stop:1 {cl2})"
    return f"""
{s} QPushButton:hover {{ border-color: {rgba(c1, 0.6)}; }}
{s} QPushButton[principal="true"] {{ background: {g}; color: {sobre}; }}
{s} QPushButton[principal="true"]:hover {{ background: {gh}; }}
{s} QPushButton[principal="true"]:disabled {{ background: {rgba(c2, 0.16)}; color: {APAGADO}; }}
{s} QPushButton[chip="true"]:checked {{ background: {rgba(c1, 0.18)}; border-color: {c1}; color: #FFFFFF; }}
{s} QPushButton[perfil="true"]:checked {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
    stop:0 {rgba(c1, 0.38)}, stop:1 {rgba(c2, 0.38)}); border-color: {c1}; }}
{s} QCheckBox::indicator:checked, {s} QTableWidget::indicator:checked {{ background: {g}; border-color: {c1};
    image: url("{_recurso("palomita_oscura.svg" if sobre != "#FFFFFF" else "palomita.svg")}"); }}
{s} QCheckBox::indicator:hover {{ border-color: {c1}; }}
{s} QTableWidget {{ selection-background-color: {rgba(c1, 0.20)}; }}
{s} QProgressBar::chunk {{ background: {g}; }}
{s} QLabel#seccion {{ color: {c1}; }}
{s} QFrame#ficha:hover {{ border-color: {rgba(c1, 0.5)}; }}
{s} QFrame#banda {{ background: {rgba(c1, 0.10)}; border-color: {rgba(c1, 0.45)}; }}
{s} QLineEdit:focus, {s} QComboBox:focus, {s} QSpinBox:focus {{ border-color: {c1}; }}
{s} QScrollBar::handle:vertical:hover, {s} QScrollBar::handle:horizontal:hover {{ background: {rgba(c1, 0.5)}; }}
{s} QFrame#cabecera {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {rgba(c1, 0.13)},
    stop:0.6 {rgba(c2, 0.05)}, stop:1 rgba(255,255,255,0.02)); border: 1px solid {rgba(c1, 0.28)}; }}
{s} QLabel#datoValor {{ color: {c1}; }}
QPushButton#nav[seccion="{clave}"]:checked {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {rgba(c1, 0.24)}, stop:1 {rgba(c2, 0.05)});
    border: 1px solid {rgba(c1, 0.40)}; }}
"""


def _qss_cabecera(titulos: str) -> str:
    return f"""
QFrame#cabecera {{ border-radius: 18px; }}
QLabel#datoValor {{ font-family: "{titulos}"; font-size: 22px; font-weight: 700; }}
QLabel#datoEtiqueta {{ font-size: 11px; font-weight: 700; color: {TENUE}; letter-spacing: 1.2px; }}
QFrame#separadorDato {{ background: {BORDE_VIDRIO}; max-width: 1px; min-width: 1px; }}
"""


def _qss_foco() -> str:
    """Borde visible en lo que tiene el foco del teclado (va al final para ganarle a los demas)."""
    nav = "".join(f'QPushButton#nav[seccion="{c}"]:focus, ' for c in SECCIONES)
    return f"""
{nav}QPushButton:focus, QPushButton#nav:focus, QPushButton[principal="true"]:focus,
QPushButton[peligro="true"]:focus, QPushButton[chip="true"]:focus, QPushButton[perfil="true"]:focus {{
    border: 1px solid {ACENTO_CLARO}; }}
QTableWidget:focus {{ border-color: {rgba(ACENTO, 0.6)}; }}
QCheckBox:focus {{ color: #FFFFFF; }}
QCheckBox::indicator:focus {{ border-color: {ACENTO_CLARO}; }}
"""


def aplicar(app: QApplication) -> None:
    app.setStyle("Fusion")
    paleta = QPalette()
    for rol, color in ((QPalette.Window, DIALOGO), (QPalette.Base, "#0E1630"),
                       (QPalette.AlternateBase, "#121A36"), (QPalette.Button, ELEVADO),
                       (QPalette.WindowText, TEXTO), (QPalette.Text, TEXTO),
                       (QPalette.ButtonText, TEXTO), (QPalette.Highlight, ACENTO),
                       (QPalette.HighlightedText, SOBRE_ACENTO),
                       (QPalette.PlaceholderText, APAGADO)):
        paleta.setColor(rol, QColor(color))
    app.setPalette(paleta)
    fam = familia()
    base = QFont(fam)
    base.setPixelSize(13)
    app.setFont(base)
    titulos = familia_titulos()
    app.setStyleSheet(_qss(fam, titulos) + _qss_cabecera(titulos)
                      + "".join(_qss_seccion(c) for c in SECCIONES) + _qss_foco())
