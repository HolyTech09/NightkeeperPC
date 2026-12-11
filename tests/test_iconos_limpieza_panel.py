"""Iconos de programas en Limpieza, en la bitácora del Panel y en los diálogos de programas.
Todo con nombres y rutas de ejemplo en carpetas temporales: nada toca el sistema ni lee programas
reales (la búsqueda por nombre recibe una lista sintética)."""
from __future__ import annotations

import os
from types import SimpleNamespace as N

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSize, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def ia(app, tmp_path, monkeypatch):
    from nightkeeper.gui import iconos_app
    monkeypatch.setattr(iconos_app, "CARPETA_CACHE", tmp_path / "cache")
    iconos_app.olvidar_memoria()
    yield iconos_app
    iconos_app.olvidar_memoria()


@pytest.fixture
def datos(monkeypatch, tmp_path):
    from nightkeeper.core import programada, sistema
    monkeypatch.setattr(sistema, "carpeta_datos", lambda: tmp_path)
    monkeypatch.setattr(programada, "frecuencia", lambda: "semanal")
    monkeypatch.setattr(programada, "programar", lambda frec: pytest.fail("no debe programar"))
    return tmp_path


def _prog(nombre, icono=""):
    return N(nombre=nombre, fuentes_icono=(icono,) if icono else ())


# ---------------------------------------------------------------- búsqueda por nombre
def test_programa_por_nombre():
    from nightkeeper.gui.dialogos import programa_por_nombre
    lista = [_prog("Lumen Notas 3.2", r"C:\Ejemplo\lumen.exe"), _prog("Lumen Notas Helper"),
             _prog("Faro Player", r"C:\Ejemplo\faro.exe"), _prog("Faro Player Beta")]
    assert programa_por_nombre("Faro Player", lista).nombre == "Faro Player"       # exacto primero
    assert programa_por_nombre("Lumen Notas", lista).nombre == "Lumen Notas 3.2"   # con icono y corto
    assert programa_por_nombre("Go", lista) is None                               # muy corto
    assert programa_por_nombre("Cometa", lista) is None


def test_fuentes_por_nombre_con_lista():
    from nightkeeper.gui.dialogos import fuentes_por_nombre
    lista = [_prog("Faro Player", r"C:\Ejemplo\faro.exe")]
    assert fuentes_por_nombre(["Faro Player", "Nada"], lista) == [(r"C:\Ejemplo\faro.exe",), ()]


def test_programa_conservado():
    from nightkeeper.gui.dialogos import programa_conservado
    assert programa_conservado({"texto": "No actualizar: Faro Player",
                                "donde": "Actualizar programas"}) == "Faro Player"
    assert programa_conservado({"texto": r"Carpeta: C:\Ejemplo",
                                "donde": "Restos de programas desinstalados"}) == ""


# ---------------------------------------------------------------- Limpieza
def _cat(clave, nombre, grupo):
    from nightkeeper.core import limpieza
    return limpieza.Categoria(clave, nombre, "Ejemplo.", [], marcada=False, grupo=grupo)


def test_nombre_y_programa_de_categoria():
    from nightkeeper.gui import pagina_limpieza as pl
    assert pl.programa_de(_cat("hist_chrome", "Historial de Chrome", "Navegadores")) == "chrome"
    assert pl.nombre_programa(_cat("cookies_edge", "Cookies de Edge", "Navegadores")) == "Edge"
    assert pl.nombre_programa(_cat("app_steam", "Steam (páginas de la tienda)", "Apps")) == "Steam"
    assert pl.nombre_programa(_cat("dev_cargo", "Cargo (Rust)", "Programación")) == "Cargo"
    assert pl.nombre_programa(_cat("w2_x", "Faro Player ⚠", pl.limpiadores.GRUPO)) == "Faro Player"
    assert not pl.con_icono(_cat("temp_usuario", "Archivos temporales", "Windows"))


def test_resolver_iconos(tmp_path, monkeypatch):
    from nightkeeper.gui import pagina_limpieza as pl
    exe = tmp_path / "Faro" / "faro.exe"
    exe.parent.mkdir()
    exe.write_bytes(b"MZ")
    carpeta = tmp_path / "Lumen"
    carpeta.mkdir()
    monkeypatch.setitem(pl.PROGRAMAS, "faro", ("Faro", (str(tmp_path / "NoEsta" / "faro.exe"), str(exe))))
    monkeypatch.setitem(pl.PROGRAMAS, "lumen", ("Lumen", ("app:" + str(carpeta),)))
    monkeypatch.setitem(pl.COMANDOS, "dev_cometa", ("cometa", "otro"))
    rutas = {"cometa": r"C:\Ejemplo\cometa.cmd", "otro": r"C:\Ejemplo\otro.exe"}
    cats = [_cat("app_faro", "Faro", "Apps"), _cat("app_lumen", "Lumen", "Apps"),
            _cat("dev_cometa", "Cometa", "Programación"),
            _cat("w2_brisa", "Brisa Editor", pl.limpiadores.GRUPO),
            _cat("w2_nube", "Nube Rara", pl.limpiadores.GRUPO),
            _cat("temp", "Archivos temporales", "Windows")]
    r = pl.resolver_iconos(cats, programas=[_prog("Brisa Editor 2", r"C:\Ejemplo\brisa.exe")],
                           buscar=rutas.get)
    assert r["app_faro"] == (str(exe),)                       # solo la ruta que existe
    assert r["app_lumen"] == ("app:" + str(carpeta),)
    assert r["dev_cometa"] == (r"C:\Ejemplo\otro.exe",)       # el .cmd no da icono propio
    assert r["w2_brisa"] == (r"C:\Ejemplo\brisa.exe",)        # por nombre
    assert r["w2_nube"] == ()                                 # sin programa: la inicial
    assert "temp" not in r                                    # Windows: sin icono


def test_limpieza_pone_icono_solo_a_programas(ia, datos, monkeypatch):
    from nightkeeper.core import limpieza
    monkeypatch.setattr(limpieza, "todas", lambda: [])
    from nightkeeper.gui import pagina_limpieza as pl
    p = pl.PaginaLimpieza()
    p.categorias = [_cat("temp", "Archivos temporales", "Windows"),
                    _cat("app_faro", "Faro", "Apps"), _cat("app_lumen", "Lumen", "Apps")]
    p.fase = "listo"
    p.iconos = {"app_faro": ()}
    p._llenar()
    assert p.t.iconSize() == QSize(20, 20)
    temp = p.t.item(p.fila_de[0], pl.COL_NOMBRE)
    faro = p.t.item(p.fila_de[1], pl.COL_NOMBRE)
    assert temp.icon().isNull()                               # Windows conserva lo de antes
    assert not faro.icon().isNull()                           # programa: su inicial al instante
    assert not p.t.item(p.fila_de[2], pl.COL_NOMBRE).icon().isNull()
    assert p.t.rowHeight(p.fila_de[1]) == p.t.rowHeight(p.fila_de[0])   # la fila no crece
    # ordenar por tamaño mueve el item con su icono
    p.analisis = {"app_lumen": limpieza.Analisis(bytes=10), "app_faro": limpieza.Analisis(bytes=1)}
    p._ordenar_por_tamano()
    assert p.t.item(p.fila_de[2], pl.COL_NOMBRE).text() == "Lumen"
    assert not p.t.item(p.fila_de[1], pl.COL_NOMBRE).icon().isNull()
    p.deleteLater()


# ---------------------------------------------------------------- Panel: bitácora
def test_bitacora_icono_de_programas_y_hueco(ia, app):
    from nightkeeper.gui.pagina_panel import ICONO_BITACORA, Bitacora
    b = Bitacora()
    assert b.lista.iconSize() == QSize(ICONO_BITACORA, ICONO_BITACORA)
    b.recibir(("log", "Memoria (RAM)  40 %"))
    b.recibir(("log", "Inicio: Faro  arranca solo", "", "", "Faro"))
    b.recibir(("log", "Resto: Lumen", "#C08000", None, "Lumen"))
    sin, faro, lumen = (b.lista.item(i) for i in range(3))
    assert not sin.icon().isNull()            # hueco transparente: el texto no se desalinea
    assert not faro.icon().isNull() and not lumen.icon().isNull()
    assert lumen.foreground().color().name().lower() == "#c08000"
    b.deleteLater()


def test_fuentes_de_inicio_y_restos():
    from nightkeeper.gui.pagina_panel import fuente_inicio, fuente_resto
    assert fuente_inicio(N(fuente_icono=r"C:\Ejemplo\faro.exe")) == r"C:\Ejemplo\faro.exe"
    assert fuente_inicio(N()) == ""
    assert fuente_resto(N(tipo="carpeta", ruta=r"C:\Ejemplo\Lumen")) == r"app:C:\Ejemplo\Lumen"
    assert fuente_resto(N(tipo="registro", ruta=r"HKCU\Software\Lumen")) == ""


# ---------------------------------------------------------------- diálogos
def test_dialogo_elegir_con_iconos(ia, monkeypatch):
    from nightkeeper.gui import dialogos
    monkeypatch.setattr(dialogos, "fuentes_por_nombre", lambda nombres, programas=None: [()] * len(nombres))
    d = dialogos.DialogoElegir(None, "Programas", "", [("Faro Player", "Ejemplo.Faro", True),
                                                       ("Lumen Notas", "Ejemplo.Lumen", False)])
    assert d.t.iconSize() == QSize(20, 20)
    assert all(not d.t.item(f, 0).icon().isNull() for f in range(2))
    assert d.elegidos() == [0]
    d2 = dialogos.DialogoElegir(None, "Otra", "", [("Cosa", "x", True)], columnas=("Elemento", "Id"))
    assert d2.t.item(0, 0).icon().isNull()           # sin programas: sin icono
    d.deleteLater()
    d2.deleteLater()


def test_dialogo_conservar_alinea(ia, datos, monkeypatch):
    from nightkeeper.core import historial
    from nightkeeper.gui import dialogos
    monkeypatch.setattr(dialogos, "fuentes_por_nombre", lambda nombres, programas=None: [()] * len(nombres))
    historial.conservar([("a", "No actualizar: Faro Player", "Actualizar programas"),
                         ("b", r"Carpeta: C:\Ejemplo\Lumen", "Restos de programas desinstalados")])
    d = dialogos.DialogoConservar(None)
    iconos = {d.t.item(f, 0).text(): d.t.item(f, 0).icon() for f in range(d.t.rowCount())}
    assert not iconos["No actualizar: Faro Player"].isNull()
    assert not iconos[r"Carpeta: C:\Ejemplo\Lumen"].isNull()      # hueco del mismo ancho
    d.deleteLater()
