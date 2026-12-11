"""Correcciones de la auditoría del top 10 UX: las fichas del Panel dicen de qué hablan antes de
tener datos, la bitácora no infla la tarjeta grande (el Panel cabe en 1060x560) y el diálogo de
Actualizar programas usa el nombre del botón que lo abre. Nada toca el sistema."""
from __future__ import annotations

import os
from datetime import datetime

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def app():
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def datos(monkeypatch, tmp_path):
    from nightkeeper.core import programada, sistema
    monkeypatch.setattr(sistema, "carpeta_datos", lambda: tmp_path)
    monkeypatch.setattr(programada, "frecuencia", lambda: "semanal")
    monkeypatch.setattr(programada, "programar", lambda frec: pytest.fail("no debe programar"))
    return tmp_path


def test_fichas_sin_datos_nombran_su_tema(app, datos):
    from nightkeeper.gui import pagina_panel as pp
    p = pp.PaginaPanel()
    assert "Drivers" in p.f_drivers.detalle.text()
    p.poner_windows_update(datetime(2077, 1, 1), "todas")
    # «Sin revisar» habla de los programas, no de Windows Update
    assert p.f_actualizar.valor.text() == "Sin revisar"
    assert "Programas sin buscar" in p.f_actualizar.detalle.text()
    assert "Windows Update en pausa" in p.f_actualizar.detalle.text()
    p.deleteLater()


def test_boton_de_automatico_se_oculta_en_ventana_baja(app, datos):
    from nightkeeper.gui import pagina_panel as pp
    p = pp.PaginaPanel()
    assert p.f_auto.solo_ir          # el boton hace lo mismo que pulsar la tarjeta
    p.f_auto.compactar(True)
    assert p.f_auto.boton.isHidden()
    p.f_auto.compactar(False)
    assert not p.f_auto.boton.isHidden()
    p.deleteLater()


def test_bitacora_no_infla_la_tarjeta_grande(app):
    from PySide6.QtWidgets import QSizePolicy
    from nightkeeper.gui.pagina_panel import Bitacora
    b = Bitacora()
    assert b.sizePolicy().verticalPolicy() == QSizePolicy.Ignored
    b.deleteLater()


def test_dialogo_de_excluidos_usa_el_nombre_del_boton():
    from pathlib import Path
    import nightkeeper.gui.dialogos as d
    texto = Path(d.__file__).read_text(encoding="utf-8")
    assert '"Excluidos y automático"' in texto and "Reglas para actualizar" not in texto
