"""Modo claro u oscuro: preferencia guardada («auto», «claro», «oscuro»), lectura del tema de
Windows y cambio en caliente.

Al cambiar: `tema.usar(modo)` pone los colores nuevos, `tema.aplicar(app)` rehace la hoja de estilo
y la paleta, y `recolorear` recorre los widgets vivos para traducir lo que ya tenia color puesto
(hojas de estilo sueltas, iconos y mosaicos hechos con efectos, colores de celdas, atributos con un
color guardado). Lo pintado a mano lee `tema.X` al pintar: basta con repintar. Para lo demas,
`tema.al_cambiar(funcion)`.
"""
from __future__ import annotations

import re

from PySide6.QtCore import QEvent, QObject, Qt, Signal
from PySide6.QtGui import QColor, QFont, QGuiApplication
from PySide6.QtWidgets import (QAbstractButton, QApplication, QComboBox, QDialog, QLabel, QListWidget,
                               QMainWindow, QTableWidget, QTreeWidget, QWidget)

from . import efectos, tema

PREFERENCIAS = ("auto", "claro", "oscuro")
NOMBRES = {"auto": "Igual que Windows", "claro": "Claro", "oscuro": "Oscuro"}
ICONOS = {"auto": "tema_auto", "claro": "sol", "oscuro": "luna"}

_HEX = re.compile(r"(?<![\w#])#[0-9A-Fa-f]{6}(?![0-9A-Za-z_])")


class _Aviso(QObject):
    cambiado = Signal(str, str)        # (preferencia, modo aplicado)


aviso = _Aviso()
_preferencia = "auto"
_vigilando = False


# ---------------------------------------------------------------- preferencia y Windows
def preferencia() -> str:
    return _preferencia


def windows_oscuro() -> bool:
    """True si Windows usa el modo oscuro para las apps. Primero Qt (6.5+); si no sabe, el registro
    (HKCU ... Themes\\Personalize, AppsUseLightTheme = 0), solo lectura. Si nada responde: claro."""
    app = QGuiApplication.instance()
    if app is not None:
        try:
            esquema = app.styleHints().colorScheme()
            if esquema == Qt.ColorScheme.Dark:
                return True
            if esquema == Qt.ColorScheme.Light:
                return False
        except Exception:     # noqa: BLE001
            pass
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            valor, _ = winreg.QueryValueEx(k, "AppsUseLightTheme")
        return int(valor) == 0
    except Exception:     # noqa: BLE001
        return False


def resolver(pref: str) -> str:
    """«claro» u «oscuro» para una preferencia («auto» pregunta a Windows)."""
    if pref in ("claro", "oscuro"):
        return pref
    return "oscuro" if windows_oscuro() else "claro"


# ---------------------------------------------------------------- arranque y cambio
def iniciar(app: QApplication, pref: str | None = None) -> str:
    """Antes de crear la ventana: lee la preferencia guardada (o usa `pref`), pone el modo y la hoja
    de estilo, y empieza a seguir a Windows si es «auto». Devuelve el modo aplicado."""
    global _preferencia
    if pref is None:
        from ..core import configuracion
        pref = configuracion.modo_tema()
    _preferencia = pref if pref in PREFERENCIAS else "auto"
    tema.usar(resolver(_preferencia))
    tema.aplicar(app)
    _seguir_a_windows(app)
    if not hasattr(app, "_nk_marcos"):
        app._nk_marcos = _Marcos(app)
        app.installEventFilter(app._nk_marcos)
    return tema.MODO


class _Marcos(QObject):
    """Dialogos y avisos: el marco de Windows (barra de titulo nativa) del modo del tema."""

    def eventFilter(self, obj, e):
        if e.type() == QEvent.Show and isinstance(obj, (QDialog, QMainWindow)):
            try:
                efectos.ventana_clara(int(obj.winId()))
            except Exception:     # noqa: BLE001
                pass
        return False


def poner(pref: str, guardar: bool = True) -> str:
    """Cambia la preferencia (y el modo si hace falta) sin reiniciar. Devuelve el modo aplicado."""
    global _preferencia
    _preferencia = pref if pref in PREFERENCIAS else "auto"
    if guardar:
        try:
            from ..core import configuracion
            configuracion.guardar_modo_tema(_preferencia)
        except OSError:
            pass
    cambiar(resolver(_preferencia))
    aviso.cambiado.emit(_preferencia, tema.MODO)
    return tema.MODO


def siguiente(pref: str) -> str:
    """Automático -> Claro -> Oscuro -> Automático."""
    return PREFERENCIAS[(PREFERENCIAS.index(pref) + 1) % len(PREFERENCIAS)] if pref in PREFERENCIAS else "auto"


def cambiar(modo: str) -> None:
    """Pone `modo` («claro» u «oscuro») en la app abierta y repinta todo."""
    app = QApplication.instance()
    if modo == tema.MODO:
        return
    mapa = tema.usar(modo)
    if app is None:
        return
    # La hoja de estilo nueva repule cada widget y Qt le devuelve la letra que tenia al pulirse la
    # primera vez, no la de su ultimo setFont (p. ej. la cifra de Inicio volvia de 64 a 40 px). El
    # modo solo cambia colores: se guarda la letra puesta a mano y se devuelve despues.
    fuentes = [(w, QFont(w.font())) for w in app.allWidgets() if w.testAttribute(Qt.WA_SetFont)]
    tema.aplicar(app)
    recolorear(mapa)
    for w, f in fuentes:
        try:
            if w.font() != f:
                w.setFont(f)
        except RuntimeError:          # widget borrado entre tanto
            continue
    tema.avisar_cambio()
    for w in app.topLevelWidgets():
        if w.isWindow() and w.isVisible():
            try:
                efectos.ventana_clara(int(w.winId()))
            except Exception:     # noqa: BLE001
                pass
        w.update()


def _seguir_a_windows(app: QApplication) -> None:
    """En «auto», si Windows cambia de tema con la app abierta, la app lo sigue."""
    global _vigilando
    if _vigilando:
        return
    try:
        app.styleHints().colorSchemeChanged.connect(_windows_cambio)
        _vigilando = True
    except Exception:     # noqa: BLE001
        pass


def _windows_cambio(*_):
    if _preferencia == "auto":
        cambiar(resolver("auto"))
        aviso.cambiado.emit(_preferencia, tema.MODO)


# ---------------------------------------------------------------- recolorear lo ya hecho
def _color(valor: str, mapa: dict[str, str]) -> str:
    return mapa.get(valor.upper(), valor) if isinstance(valor, str) and valor.startswith("#") else valor


def _hoja(hoja: str, mapa: dict[str, str]) -> str:
    return _HEX.sub(lambda m: mapa.get(m.group(0).upper(), m.group(0)), hoja)


def _pincel(item, mapa: dict[str, str], col: int | None = None) -> None:
    """Traduce el color de letra y de fondo de una celda (QTableWidgetItem, QTreeWidgetItem...)."""
    for leer, poner in (("foreground", "setForeground"), ("background", "setBackground")):
        b = getattr(item, leer)() if col is None else getattr(item, leer)(col)
        if b.style() == Qt.NoBrush:
            continue
        nombre = b.color().name().upper()
        if nombre in mapa:
            nuevo = QColor(mapa[nombre])
            getattr(item, poner)(nuevo) if col is None else getattr(item, poner)(col, nuevo)


def _icono_item(item, mapa: dict[str, str], col: int | None = None) -> None:
    ico = item.icon() if col is None else item.icon(col)
    if ico.isNull():
        return
    nuevo = efectos.rehacer(ico, mapa)
    if nuevo is not None:
        item.setIcon(nuevo) if col is None else item.setIcon(col, nuevo)


def _atributos(w: QWidget, mapa: dict[str, str]) -> None:
    """Colores guardados en atributos de los widgets propios (p. ej. Tarjeta.tinte)."""
    if not type(w).__module__.startswith("nightkeeper"):
        return
    try:
        atributos = vars(w)
    except TypeError:
        return
    for k, v in list(atributos.items()):
        if isinstance(v, str) and v.startswith("#"):
            nuevo = _color(v, mapa)
        elif isinstance(v, (tuple, list)) and v and all(isinstance(x, str) for x in v):
            nuevo = type(v)(_color(x, mapa) for x in v)
        else:
            continue
        if nuevo != v:
            setattr(w, k, nuevo)


def recolorear(mapa: dict[str, str]) -> None:
    """Recorre los widgets vivos y les pone los colores del modo nuevo."""
    app = QApplication.instance()
    if app is None:
        return
    for w in app.allWidgets():
        try:
            hoja = w.styleSheet()
            if hoja:
                nueva = _hoja(hoja, mapa)
                if nueva != hoja:
                    w.setStyleSheet(nueva)
            if isinstance(w, QAbstractButton):
                nuevo = efectos.rehacer(w.icon(), mapa)
                if nuevo is not None:
                    w.setIcon(nuevo)
            elif isinstance(w, QLabel):
                efectos.rehacer_etiqueta(w, mapa)
                # texto enriquecido con colores en linea («<span style='color:#...'>●</span>»)
                texto = w.text()
                if "#" in texto and "<" in texto:
                    nuevo_texto = _hoja(texto, mapa)
                    if nuevo_texto != texto:
                        w.setText(nuevo_texto)
            elif isinstance(w, QComboBox):
                for i in range(w.count()):
                    nuevo = efectos.rehacer(w.itemIcon(i), mapa)
                    if nuevo is not None:
                        w.setItemIcon(i, nuevo)
            elif isinstance(w, QTableWidget):
                for f in range(w.rowCount()):
                    for c in range(w.columnCount()):
                        it = w.item(f, c)
                        if it is not None:
                            _pincel(it, mapa)
                            _icono_item(it, mapa)
            elif isinstance(w, QTreeWidget):
                pendientes = [w.topLevelItem(i) for i in range(w.topLevelItemCount())]
                while pendientes:
                    it = pendientes.pop()
                    for c in range(w.columnCount()):
                        _pincel(it, mapa, c)
                        _icono_item(it, mapa, c)
                    pendientes.extend(it.child(i) for i in range(it.childCount()))
            elif isinstance(w, QListWidget):
                for i in range(w.count()):
                    _pincel(w.item(i), mapa)
                    _icono_item(w.item(i), mapa)
            # acciones con icono: la lupa dentro de un QLineEdit, entradas de menus
            for a in w.actions():
                nuevo = efectos.rehacer(a.icon(), mapa)
                if nuevo is not None:
                    a.setIcon(nuevo)
            _atributos(w, mapa)
            w.update()
        except RuntimeError:          # widget borrado a medio recorrido
            continue
