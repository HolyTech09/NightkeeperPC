"""Integracion del top 10 UX: los nombres que piden el Panel y Herramientas llegan a su seccion, y las
señales que la ventana conecta al Panel (Actualizar programas y Herramientas) existen y avisan.
Nada toca el sistema: la busqueda y lo guardado van con monkeypatch."""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def app():
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def test_los_destinos_del_panel_existen_en_el_riel():
    from nightkeeper.gui.pagina_panel import SECCION
    from nightkeeper.gui.ventana import SECCIONES, indice_de
    especiales = {"Salud de los discos", "Puntos de restauración"}   # ir_a_nombre los resuelve aparte
    titulos = {t for t, _ in SECCIONES}
    for nombre in SECCION.values():
        if nombre in especiales:
            continue
        assert indice_de(nombre) is not None, nombre
        assert nombre in titulos, f"{nombre}: el Panel debe usar el titulo del riel"


def test_titulos_de_pagina_iguales_al_riel():
    import ast
    from pathlib import Path
    from nightkeeper.gui.ventana import SECCIONES
    raiz = Path(__file__).resolve().parents[1] / "nightkeeper" / "gui"
    for titulo, clave in SECCIONES:
        if clave == "panel":
            continue
        arbol = ast.parse((raiz / f"pagina_{clave}.py").read_text(encoding="utf-8"))
        textos = {n.value for n in ast.walk(arbol) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
        assert titulo in textos, f"pagina_{clave}.py no usa el titulo «{titulo}»"


def _actualizar(monkeypatch, guardada=("", [])):
    from nightkeeper.core import actualizador
    from nightkeeper.gui import pagina_actualizar as mod
    monkeypatch.setattr(actualizador, "disponible", lambda: True)
    monkeypatch.setattr(actualizador, "politicas", lambda: dict(actualizador.POLITICAS))
    monkeypatch.setattr(mod, "leer_ultima", lambda: guardada)
    monkeypatch.setattr(mod, "guardar_ultima", lambda fecha, lista: None)
    return mod.PaginaActualizar(), actualizador


def test_actualizar_avisa_al_panel_lo_que_falta(app, monkeypatch):
    p, actualizador = _actualizar(monkeypatch)
    assert p.resumen() is None                      # nunca se ha buscado
    avisos = []
    p.buscadas.connect(lambda n, cuando: avisos.append((n, cuando)))
    p._buscado([actualizador.Actualizacion("Dos", "id.2", "2.0", "2.1")])
    assert avisos and avisos[-1][0] == 1 and avisos[-1][1]
    assert p.resumen() == avisos[-1]
    p.deleteLater()


def test_actualizar_resume_la_lista_guardada(app, monkeypatch):
    from nightkeeper.core import actualizador
    lista = [actualizador.Actualizacion("Uno", "id.1", "1.0", "1.5")]
    p, _ = _actualizar(monkeypatch, ("2026-12-08 21:48", lista))
    from nightkeeper.gui.comunes import fecha
    assert p.resumen() == (1, fecha("2026-12-08 21:48"))      # «8 dic» (o con año si ya es otro)
    p.deleteLater()


def test_herramientas_tiene_la_senal_de_proteccion():
    from nightkeeper.gui.pagina_herramientas import PaginaHerramientas
    assert hasattr(PaginaHerramientas, "proteccion_cambio")
