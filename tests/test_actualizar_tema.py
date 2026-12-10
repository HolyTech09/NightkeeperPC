"""Pruebas de los arreglos de Actualizar, colores de estado y desinstalacion (sin tocar el sistema)."""
from __future__ import annotations

import os
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def test_un_solo_acento_para_todas_las_secciones():
    """Bento amable: la interfaz no cambia de color por seccion; solo el mosaico pastel."""
    from nightkeeper.gui import tema
    estados = {tema.VERDE.upper(), tema.ROJO.upper(), tema.OK.upper(), tema.ERROR.upper()}
    for clave in tema.SECCIONES:
        assert tema.seccion(clave)[0] == tema.ACENTO, clave
        tinte, trazo = tema.mosaico_de(clave)
        assert trazo.upper() not in estados, clave


@pytest.fixture
def pagina(monkeypatch):
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    from nightkeeper.core import actualizador
    monkeypatch.setattr(actualizador, "disponible", lambda: False)
    from nightkeeper.gui import pagina_actualizar
    from nightkeeper.gui.pagina_actualizar import PaginaActualizar
    monkeypatch.setattr(pagina_actualizar, "informar", lambda *a, **k: None)
    p = PaginaActualizar()
    lista = [actualizador.Actualizacion(f"P{i}", f"id.{i}", "1.0", "1.1") for i in range(3)]
    p._llenar(lista)
    yield p, lista
    p.deleteLater()
    app.processEvents()


def test_actualizados_quedan_fuera_de_marcados(pagina):
    from PySide6.QtCore import Qt
    p, lista = pagina
    assert len(p._marcados()) == 3
    p._hecho([(lista[0], True, "ok"), (lista[1], False, "fallo")])
    marcados = p._marcados()
    assert lista[0] not in marcados and lista[1] in marcados and len(marcados) == 2
    celda = p.t.item(0, 0)
    assert celda.checkState() == Qt.Unchecked
    assert not celda.flags() & Qt.ItemIsUserCheckable
    assert p.b_actualizar.text() == "Actualizar 2"


def test_todo_actualizado_apaga_el_boton(pagina):
    p, lista = pagina
    p._hecho([(a, True, "ok") for a in lista])
    assert p._marcados() == []
    assert not p.b_actualizar.isEnabled()
    assert p._resto() == []     # «Saltar» y «Nunca» no tocan lo ya actualizado


def test_al_desinstalar_revierte_privacidad_y_perfil(monkeypatch):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    import app
    from nightkeeper.core import inicio, privacidad, programada, rendimiento
    monkeypatch.setattr(programada, "programar", lambda _: None)
    monkeypatch.setattr(inicio, "listar", lambda: [])
    clave = privacidad.AJUSTES[0].clave
    monkeypatch.setattr(privacidad, "_guardados", lambda: {clave: [], "vieja": []})
    aplicados = []
    monkeypatch.setattr(privacidad, "aplicar", lambda c: aplicados.append(c) or [])
    cfg = {"estado": {"plan_anterior": "x"}, "activo": "juego"}
    monkeypatch.setattr(rendimiento, "cargar_config", lambda: cfg)
    restaurado, guardado = [], []
    monkeypatch.setattr(rendimiento, "_restaurar", lambda c, pasos: restaurado.append(c) or c.update(estado={}))
    monkeypatch.setattr(rendimiento, "guardar_config", lambda c: guardado.append(dict(c)))
    assert app._al_desinstalar() == 0
    assert aplicados == [{clave: False}]
    assert restaurado and guardado and guardado[0]["activo"] == "normal"


def test_al_desinstalar_sin_perfil_no_restaura(monkeypatch):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    import app
    from nightkeeper.core import inicio, privacidad, programada, rendimiento
    monkeypatch.setattr(programada, "programar", lambda _: None)
    monkeypatch.setattr(inicio, "listar", lambda: [])
    monkeypatch.setattr(privacidad, "_guardados", lambda: {})
    monkeypatch.setattr(privacidad, "aplicar", lambda c: pytest.fail("no debia aplicar"))
    monkeypatch.setattr(rendimiento, "cargar_config", lambda: {"estado": {}})
    monkeypatch.setattr(rendimiento, "_restaurar", lambda *a: pytest.fail("no debia restaurar"))
    assert app._al_desinstalar() == 0
