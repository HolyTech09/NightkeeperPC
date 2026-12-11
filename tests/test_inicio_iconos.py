"""Iconos en «Al iniciar Windows»: cada programa y tarea lleva el icono de su ejecutable, que llega
después (la lista sale al instante con el mosaico de la inicial). Nombres de ejemplo; no toca el
sistema: el extractor de iconos se cambia por uno de prueba."""
import time

import pytest

from nightkeeper.core import inicio

QtWidgets = pytest.importorskip("PySide6.QtWidgets")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QColor, QImage  # noqa: E402


def _e(nombre, comando, activo=True, **kw):
    return inicio.Elemento(nombre, comando, "Registro (usuario)", activo, inicio.HKCU, "Run", **kw)


def _imagen(color="#FF0000", px=40) -> QImage:
    img = QImage(px, px, QImage.Format_ARGB32_Premultiplied)
    img.fill(QColor(color))
    return img


def _esperar(ia, segundos=3.0):
    fin = time.time() + segundos
    while ia.pendientes() and time.time() < fin:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)
    QtWidgets.QApplication.processEvents()


@pytest.fixture
def pagina(monkeypatch, tmp_path):
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    from nightkeeper.gui import iconos_app, pagina_inicio
    monkeypatch.setattr(iconos_app, "CARPETA_CACHE", tmp_path / "cache")
    iconos_app.olvidar_memoria()
    leidos = []

    def trabajo(fuentes, nombre, px):
        time.sleep(0.2)
        leidos.append(fuentes)
        return None if "sin_icono" in fuentes[0] else _imagen(px=px)
    monkeypatch.setattr(iconos_app, "_trabajo", trabajo)
    monkeypatch.setattr(pagina_inicio, "informar", lambda *a, **k: None)
    cambios = []

    def cambiar(e, activar):
        cambios.append((e.nombre, activar))
        e.activo = activar
    monkeypatch.setattr(inicio, "cambiar", cambiar)
    p = pagina_inicio.PaginaInicio()
    p.cargado = True          # que showEvent no lea el sistema
    els = inicio.completar([_e("VisorDemo", r'"C:\Demo\visor.exe" -bandeja'),
                            _e("NubeDemo", r'"C:\Demo\nube.exe"'),
                            _e("OtraNube", r'"C:\Demo\nube.exe" --min'),
                            _e("SinIcono", r'"C:\Demo\sin_icono.exe"', activo=False)],
                           leer_archivos=False)
    yield p, els, cambios, iconos_app, leidos
    _esperar(iconos_app)
    iconos_app.olvidar_memoria()
    p.deleteLater()
    app.processEvents()


def _celda(p, nombre):
    from nightkeeper.gui.pagina_inicio import C_PROGRAMA
    for f in range(p.t.rowCount()):
        it = p.t.item(f, C_PROGRAMA)
        if it.data(Qt.UserRole).nombre == nombre:
            return it
    raise AssertionError(nombre)


def _orden(p):
    from nightkeeper.gui.pagina_inicio import C_PROGRAMA
    return [p.t.item(f, C_PROGRAMA).data(Qt.UserRole).nombre for f in range(p.t.rowCount())]


def test_lista_al_instante_con_respaldo_y_luego_el_icono(pagina):
    from nightkeeper.gui.pagina_inicio import TAM_ICONO
    p, els, _, ia, _ = pagina
    inicio_ = time.perf_counter()
    p._llenar(els, {})
    assert time.perf_counter() - inicio_ < 0.15          # no espera a los iconos (0,2 s cada uno)
    assert p.t.iconSize().width() == TAM_ICONO == 20
    it = _celda(p, "VisorDemo")
    assert it.icon().cacheKey() == ia.respaldo(it.text(), TAM_ICONO).cacheKey()
    _esperar(ia)
    assert it.icon().cacheKey() != ia.respaldo(it.text(), TAM_ICONO).cacheKey()
    assert not it.icon().isNull()


def test_mismo_ejecutable_se_lee_una_vez_y_sin_icono_queda_el_respaldo(pagina):
    from nightkeeper.gui.pagina_inicio import TAM_ICONO
    p, els, _, ia, leidos = pagina
    p._llenar(els, {})
    _esperar(ia)
    assert sum(1 for f in leidos if f[0].endswith("nube.exe")) == 1
    a, b = _celda(p, "NubeDemo"), _celda(p, "OtraNube")
    assert a.icon().cacheKey() == b.icon().cacheKey()
    sin = _celda(p, "SinIcono")
    assert sin.icon().cacheKey() == ia.respaldo(sin.text(), TAM_ICONO).cacheKey()


def test_icono_no_cambia_casilla_orden_ni_alto(pagina):
    p, els, cambios, ia, _ = pagina
    p._llenar(els, {})
    orden, alto = _orden(p), p.t.rowHeight(0)
    _esperar(ia)
    assert cambios == []                       # poner el icono no se toma como cambio de casilla
    assert _orden(p) == orden and p.t.rowHeight(0) == alto
    assert not p.t.signalsBlocked()
    # y la casilla sigue funcionando
    _celda(p, "VisorDemo").setCheckState(Qt.Unchecked)
    assert cambios == [("VisorDemo", False)]


def test_volver_a_leer_antes_de_que_lleguen_no_truena(pagina):
    p, els, _, ia, _ = pagina
    p._llenar(els, {})
    p._llenar(els, {})                         # las celdas de la primera vuelta ya no existen
    _esperar(ia)
    assert not p.t.signalsBlocked()
    assert all(not _celda(p, e.nombre).icon().isNull() for e in els)
