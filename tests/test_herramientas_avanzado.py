"""Segunda tanda UX en Herramientas: grupo «Avanzado» cerrado por defecto que recuerda si se abrio, sin
duplicados («Uso del disco», «Tema», «0 GB liberados con Herramientas») y sin huecos en las rejillas.
Nada toca el sistema: la preferencia guardada va con monkeypatch."""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def app():
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def _pagina(app, monkeypatch, abierto=False):
    from nightkeeper.gui import pagina_herramientas as mod
    guardado = []
    monkeypatch.setattr(mod, "leer_avanzado", lambda: abierto)
    monkeypatch.setattr(mod, "guardar_avanzado", lambda v: guardado.append(v))
    return mod.PaginaHerramientas(), guardado


def _textos(p):
    from PySide6.QtWidgets import QLabel
    return [et.text() for et in p.findChildren(QLabel)]


def test_avanzado_cerrado_por_defecto_y_recuerda(app, monkeypatch):
    p, guardado = _pagina(app, monkeypatch)
    assert p.avanzado.isHidden() and "Mostrar" in p.b_avanzado.text()
    for b in (p.b_reparar, p.b_componentes, p.b_compact, p.b_firmas, p.b_proyectos, p.b_vhdx):
        assert p.avanzado.isAncestorOf(b)
    for b in (p.b_salud, p.b_duplicados, p.b_onedrive, p.b_discos, p.b_exportar):
        assert not p.avanzado.isAncestorOf(b)
    assert not p.avanzado.isAncestorOf(p.restauracion)
    p.b_avanzado.setChecked(True)
    assert not p.avanzado.isHidden() and "Ocultar" in p.b_avanzado.text()
    p.b_avanzado.setChecked(False)
    assert guardado == [True, False]
    p.deleteLater()


def test_avanzado_abre_si_se_dejo_abierto(app, monkeypatch):
    p, guardado = _pagina(app, monkeypatch, abierto=True)
    assert not p.avanzado.isHidden() and p.b_avanzado.isChecked()
    assert guardado == []                       # leer no vuelve a guardar
    p.deleteLater()


def test_sin_duplicados(app, monkeypatch):
    p, _ = _pagina(app, monkeypatch)
    textos = " ".join(_textos(p))
    assert "Uso del disco" not in textos
    assert "liberados con Herramientas" not in textos
    assert "Tema" not in _textos(p)
    for nombre in ("c_tema", "b_espacio", "c_recuperado", "cifra_recuperado"):
        assert not hasattr(p, nombre)
    p.deleteLater()


def test_todas_las_tarjetas_siguen_vivas(app, monkeypatch):
    shiboken6 = pytest.importorskip("shiboken6")
    p, _ = _pagina(app, monkeypatch)
    for n in ("b_sonido", "b_internet", "b_juegos", "b_ext", "b_salud", "b_accesos", "b_duplicados",
              "b_onedrive", "b_discos", "b_exportar", "b_conservar", "b_reparar", "b_componentes",
              "b_compact", "b_firmas", "b_proyectos", "b_vhdx"):
        assert shiboken6.isValid(getattr(p, n)), n
    p.deleteLater()


def test_rejilla_sin_huecos(app):
    from PySide6.QtWidgets import QLabel
    from nightkeeper.gui import pagina_herramientas as mod
    tarjetas = [QLabel(str(i)) for i in range(3)]
    r = mod._rejilla(tarjetas)
    i = r.indexOf(tarjetas[2])
    assert r.getItemPosition(i) == (1, 0, 1, 2)      # la que queda sola se estira
    pares = [QLabel(str(i)) for i in range(2)]
    r2 = mod._rejilla(pares)
    assert r2.getItemPosition(r2.indexOf(pares[1])) == (0, 1, 1, 1)
