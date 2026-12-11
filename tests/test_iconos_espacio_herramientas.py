"""Iconos de Windows en Espacio en disco (árbol de carpetas y tablas de archivos) y en los
resultados de Herramientas (duplicados, proyectos, discos virtuales). Solo se crean archivos de
ejemplo en tmp_path; nada toca el sistema."""
from __future__ import annotations

import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QColor, QImage  # noqa: E402
from PySide6.QtWidgets import QApplication, QTableWidget, QTableWidgetItem  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def ia(app, tmp_path, monkeypatch):
    from nightkeeper.gui import iconos_app
    monkeypatch.setattr(iconos_app, "CARPETA_CACHE", tmp_path / "cache")
    iconos_app.olvidar_memoria()
    yield iconos_app
    _esperar(iconos_app, 3)
    iconos_app.olvidar_memoria()


def _esperar(ia, segundos: float) -> None:
    fin = time.time() + segundos
    while ia.pendientes() and time.time() < fin:
        QApplication.processEvents()
        time.sleep(0.01)
    QApplication.processEvents()


def _imagen(color: str, px: int = 32) -> QImage:
    img = QImage(px, px, QImage.Format_ARGB32_Premultiplied)
    img.fill(QColor(color))
    return img


def _color(ico) -> str:
    return ico.pixmap(16, 16).toImage().pixelColor(8, 8).name()


def _archivo(ruta, tam=10):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with open(ruta, "wb") as f:
        f.truncate(tam)
    return ruta


# ---------------------------------------------------------------- por extensión
def test_fuente_por_extension_y_exe_propio(ia):
    from nightkeeper.gui.pagina_espacio import fuente_de_archivo
    muestras: dict[str, str] = {}
    assert fuente_de_archivo(r"C:\a\uno.PDF", muestras) == r"C:\a\uno.PDF"
    assert fuente_de_archivo(r"C:\b\dos.pdf", muestras) == r"C:\a\uno.PDF"     # misma extensión
    assert fuente_de_archivo(r"C:\c\video.mp4", muestras) == r"C:\c\video.mp4"
    assert fuente_de_archivo(r"C:\d\Instalador.exe", muestras) == r"C:\d\Instalador.exe"
    assert fuente_de_archivo(r"C:\e\Otro.exe", muestras) == r"C:\e\Otro.exe"   # cada .exe el suyo


def test_pedir_iconos_archivos_uno_por_extension_sin_bloquear(ia, monkeypatch, tmp_path):
    from nightkeeper.gui import pagina_espacio as pe
    llamadas = []

    def lento(fuentes, nombre, px):
        llamadas.append(fuentes)
        time.sleep(0.3)
        return _imagen("#00aa00")

    monkeypatch.setattr(ia, "_extraer", lento)
    rutas = [_archivo(tmp_path / f"f{i}.pdf") for i in range(6)] + [_archivo(tmp_path / "v.mp4")]
    celdas = [QTableWidgetItem(r.name) for r in rutas]
    t0 = time.perf_counter()
    pe.pedir_iconos_archivos(list(zip(celdas, rutas)))
    assert time.perf_counter() - t0 < 0.1                    # la lista no espera a los iconos
    generico = pe.icono_generico(False).cacheKey()
    assert all(c.icon().cacheKey() == generico for c in celdas)    # genérico, no la inicial
    _esperar(ia, 3)
    assert len(llamadas) == 2                                 # .pdf y .mp4: una lectura cada uno
    assert all(_color(c.icon()) == "#00aa00" for c in celdas)


def test_sin_icono_se_queda_el_generico(ia, monkeypatch, tmp_path):
    from nightkeeper.gui import pagina_espacio as pe
    monkeypatch.setattr(ia, "_extraer", lambda *_: None)
    c = QTableWidgetItem("x")
    pe.pedir_iconos_archivos([(c, _archivo(tmp_path / "x.raro"))])
    _esperar(ia, 3)
    assert c.icon().cacheKey() == pe.icono_generico(False).cacheKey()


def test_fila_borrada_antes_del_icono(ia, monkeypatch, tmp_path):
    from nightkeeper.gui import pagina_espacio as pe
    monkeypatch.setattr(ia, "_extraer", lambda *_: (time.sleep(0.2), _imagen("#123456"))[1])
    t = QTableWidget(1, 1)
    it = QTableWidgetItem("a")
    t.setItem(0, 0, it)
    pe.pedir_iconos_archivos([(it, _archivo(tmp_path / "a.zip"))])
    t.setRowCount(0)                                          # se vuelve a llenar la tabla
    _esperar(ia, 3)                                           # no truena


# ---------------------------------------------------------------- Espacio en disco
def test_arbol_lleva_icono_de_carpeta(ia, monkeypatch, tmp_path):
    from nightkeeper.core import espacio
    from nightkeeper.gui import pagina_espacio as pe
    monkeypatch.setattr(ia, "_extraer", lambda *_: _imagen("#aa5500"))
    _archivo(tmp_path / "Fotos" / "a.bin", 3000)
    _archivo(tmp_path / "suelto.txt", 10)
    modelo = pe._ModeloArbol()
    modelo.poner(espacio.analizar(tmp_path))
    avisos = []
    modelo.iconos_llegaron.connect(lambda: avisos.append(1))
    raiz = modelo.index(0, 0)
    fotos = next(modelo.index(i, 0, raiz) for i in range(modelo.rowCount(raiz))
                 if modelo.data(modelo.index(i, 0, raiz)) == "Fotos")
    sueltos = next(modelo.index(i, 0, raiz) for i in range(modelo.rowCount(raiz))
                   if modelo.index(i, 0, raiz).internalPointer().sueltos)
    carpeta = pe.icono_generico(True).cacheKey()
    assert modelo.data(fotos, Qt.DecorationRole).cacheKey() == carpeta    # mientras llega
    assert modelo.data(sueltos, Qt.DecorationRole).cacheKey() == pe.icono_generico(False).cacheKey()
    assert modelo.data(modelo.index(fotos.row(), 1, raiz), Qt.DecorationRole) is None
    _esperar(ia, 3)
    assert avisos
    assert _color(modelo.data(fotos, Qt.DecorationRole)) == "#aa5500"


def test_tabla_de_archivos_con_icono_y_mismo_orden(ia, monkeypatch, tmp_path):
    from nightkeeper.core import espacio
    from nightkeeper.gui import pagina_espacio as pe
    monkeypatch.setattr(ia, "_extraer", lambda *_: _imagen("#0055aa"))
    p = pe.PaginaEspacio()
    alto = p.t_grandes.verticalHeader().defaultSectionSize()
    archivos = [espacio.Archivo(str(_archivo(tmp_path / n, t)), t, time.time())
                for n, t in (("chico.txt", 10), ("grande.iso", 5000), ("medio.pdf", 300))]
    p._llenar(p.t_grandes, archivos)
    t = p.t_grandes
    assert [t.item(f, 0).text() for f in range(3)] == ["grande.iso", "medio.pdf", "chico.txt"]
    assert t.iconSize().width() == pe.TAM_ICONO
    _esperar(ia, 3)
    assert all(_color(t.item(f, 0).icon()) == "#0055aa" for f in range(3))
    assert [t.item(f, 0).text() for f in range(3)] == ["grande.iso", "medio.pdf", "chico.txt"]
    assert t.verticalHeader().defaultSectionSize() == alto
    p.deleteLater()


# ---------------------------------------------------------------- Herramientas
def _herramientas(monkeypatch):
    from nightkeeper.gui import pagina_herramientas as mod
    monkeypatch.setattr(mod, "leer_avanzado", lambda: False)
    monkeypatch.setattr(mod, "guardar_avanzado", lambda v: None)
    return mod.PaginaHerramientas()


def test_duplicados_con_icono_sin_recontar(ia, monkeypatch, tmp_path):
    from types import SimpleNamespace as Ns
    monkeypatch.setattr(ia, "_extraer", lambda *_: _imagen("#aa00aa"))
    p = _herramientas(monkeypatch)
    rutas = [str(_archivo(tmp_path / d / "foto.jpg", 2000)) for d in ("a", "b", "c")]
    archivos = [Ns(ruta=r, tamano=2000, modificado=time.time(), marcado=i > 0)
                for i, r in enumerate(rutas)]
    p._duplicados([Ns(archivos=archivos, desperdicio=4000)])
    assert p.t.iconSize().width() == 20
    cuentas = []
    monkeypatch.setattr(p, "_contar", lambda: cuentas.append(1))
    _esperar(ia, 3)
    assert all(_color(p.t.item(i, 0).icon()) == "#aa00aa" for i in range(3))
    assert not cuentas                       # los iconos no disparan el recuento de marcados
    assert [p.t.item(i, 0).text() for i in range(3)] == rutas
    assert len(p._marcados()) == 2
    p.deleteLater()


def test_proyectos_con_icono_de_carpeta(ia, monkeypatch, tmp_path):
    from nightkeeper.gui import pagina_espacio as pe
    monkeypatch.setattr(ia, "_extraer", lambda *_: None)      # sin icono propio: el de carpeta
    p = _herramientas(monkeypatch)

    class Cand:
        tipo, proyecto, dias, detalle, marcado, tamano, clave = ("dependencias", "demo", 90,
                                                                 "node_modules", True, 100, "k")
        ruta = str(tmp_path / "demo" / "node_modules")

    os.makedirs(Cand.ruta)
    p._proyectos([Cand()])
    _esperar(ia, 3)
    assert p.t.item(0, 0).icon().cacheKey() == pe.icono_generico(True).cacheKey()
    p.deleteLater()


def test_sin_icono_en_modos_que_no_aplican(ia, monkeypatch):
    p = _herramientas(monkeypatch)

    class Comp:
        nombre, instalado, id_winget = "Visual C++ de ejemplo", False, "x"

    p._juegos([Comp()])
    assert p.t.item(0, 0).icon().isNull()
    p.deleteLater()
