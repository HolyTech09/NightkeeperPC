"""Auditoria de la segunda tanda UX: frases con fecha que no digan «el hoy» ni «del hoy», la nota
de Al iniciar Windows segun los permisos, la tarjeta de salud de Herramientas y la hibernacion en
Espacio. No toca el sistema."""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

AHORA = datetime(2026, 12, 10, 12, 0)


@pytest.fixture
def app():
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def test_pausa_que_acaba_hoy_no_dice_el_hoy():
    from nightkeeper.core import equipo
    assert equipo.texto_pausa(AHORA + timedelta(hours=3), AHORA) == "Sí, hasta hoy"
    assert equipo.texto_pausa(AHORA + timedelta(days=20), AHORA) == "Sí, hasta el 30 dic"


def test_borrar_puntos_conserva_uno_de_hoy_sin_del_hoy():
    from nightkeeper.core import restauracion as rest
    ahora = datetime.now(timezone.utc)
    viejo = rest.Punto(1, ahora - timedelta(days=40), "Viejo", 0)
    nuevo = rest.Punto(2, ahora, "Antes de drivers", 0)
    e = rest.Estado(puntos=[nuevo, viejo])
    texto = rest.texto_confirmar_borrado(e)
    assert "«Antes de drivers», de hoy" in texto and "del hoy" not in texto


def test_nota_de_inicio_segun_permisos(monkeypatch):
    from nightkeeper.gui import pagina_inicio as mod
    monkeypatch.setattr(mod.sistema, "es_admin", lambda: True)
    assert mod.nota() == "Los cambios se notan al reiniciar."
    monkeypatch.setattr(mod.sistema, "es_admin", lambda: False)
    assert "Reabrir como administrador" in mod.nota()


def test_tarjeta_salud_lleva_rotulo_y_frase_corta(app):
    from nightkeeper.gui import pagina_herramientas as mod
    p = mod.PaginaHerramientas()
    p._poner_salud([], "")
    assert p.cifra_discos.valor.text() == "Sanos"
    assert p.cifra_discos.texto.text() == "Revisados ahora"
    p._poner_salud(["Disco 1"], "2025-06-02T10:00:00")
    assert p.cifra_discos.texto.text() == "Según la revisión del 2 jun 2025"
    p.deleteLater()


def test_activar_hibernacion_no_es_el_boton_principal_de_espacio(app):
    from nightkeeper.gui import pagina_espacio as mod
    assert "videos" not in mod.AYUDA_VIEJOS.split(".")[0]          # no se ofrecen como desechables
    p = mod.PaginaEspacio()
    assert not p.h_botones["encender"].property("principal")
    p.deleteLater()
