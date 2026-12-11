"""Privacidad: una sola palabra (Bloquear / Bloqueado / Permitido), barras grises y «Marcar lo
recomendado» sin Copilot ni Recall. No lee ni escribe el registro: los estados son falsos."""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def app():
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def _estados(bloqueados=(), fijos=()):
    from nightkeeper.core import privacidad
    return [privacidad.Estado(a, a.clave in bloqueados, False, a.clave not in fijos)
            for a in privacidad.AJUSTES]


@pytest.fixture
def pagina(app, monkeypatch):
    from nightkeeper.core import privacidad

    def crear(**kw):
        monkeypatch.setattr(privacidad, "estados", lambda: _estados(**kw))
        from nightkeeper.gui.pagina_privacidad import PaginaPrivacidad
        return PaginaPrivacidad()
    return crear


def test_copilot_y_recall_no_son_recomendados():
    from nightkeeper.core import privacidad
    fuera = {a.clave for a in privacidad.AJUSTES if not a.recomendado}
    assert fuera == {"copilot", "recall"}


def test_una_sola_palabra(pagina):
    p = pagina(bloqueados={"publicidad"})
    textos = [p.t.horizontalHeaderItem(0).text(), p.res_titulo.text(), p.b_todo.text(),
              p.b_aplicar.toolTip(), p.b_todo.toolTip(), p.barritas.toolTip(), p.res_texto.text()]
    textos += [p.t.item(i, 1).text() + p.t.item(i, 1).toolTip() for i in range(p.t.rowCount())]
    junto = " ".join(textos)
    assert p.t.horizontalHeaderItem(0).text() == "Bloquear"
    assert p.b_todo.text() == "Marcar lo recomendado"
    for vieja in ("Desactiv", "Activado", "Ámbar", "Marcar todo"):
        assert vieja not in junto
    estados = {p.t.item(i, 1).text() for i in range(p.t.rowCount())}
    assert estados == {"Bloqueado", "Permitido"}
    assert p.res_texto.text() == f"{p.t.rowCount() - 1} permitidos"
    p.deleteLater()


def test_barras_grises_no_ambar(pagina):
    from nightkeeper.gui import tema
    p = pagina(bloqueados={"publicidad"}, fijos={"telemetria"})
    assert tema.AVISO not in p.barritas.colores
    assert p.barritas.colores[0] == tema.OK
    assert tema.BORDE_FUERTE in p.barritas.colores        # permitido
    assert tema.HUNDIDO in p.barritas.colores             # no se puede cambiar
    p.deleteLater()


def test_marcar_lo_recomendado_deja_copilot_y_recall(pagina):
    from PySide6.QtCore import Qt
    p = pagina()
    assert p.b_todo.isEnabled()
    p.marcar_recomendado()
    marcados = {e.ajuste.clave for i, e in enumerate(p.estados)
                if p.t.item(i, 0).checkState() == Qt.Checked}
    assert "copilot" not in marcados and "recall" not in marcados
    assert marcados == {e.ajuste.clave for e in p.estados if e.ajuste.recomendado}
    assert not p.b_todo.isEnabled()          # ya no queda nada recomendado sin marcar
    assert set(p._cambios()) == marcados
    p.deleteLater()


def test_marcar_lo_recomendado_respeta_lo_marcado_a_mano(pagina):
    from PySide6.QtCore import Qt
    p = pagina()
    fila = next(i for i, e in enumerate(p.estados) if e.ajuste.clave == "copilot")
    p.t.item(fila, 0).setCheckState(Qt.Checked)
    p.marcar_recomendado()
    assert p.t.item(fila, 0).checkState() == Qt.Checked
    p.deleteLater()
