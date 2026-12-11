"""Punto 5 del informe UX: la pagina Programas (antes Desinstalador) sin acciones peligrosas a mano.

No toca el sistema: no lee programas reales ni abre la pagina completa en pantalla."""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def pagina(monkeypatch):
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    from nightkeeper.core import desinstalador as des
    from nightkeeper.gui import pagina_desinstalador as pd
    avisos = []
    monkeypatch.setattr(pd, "informar", lambda *a, **k: avisos.append(a))
    monkeypatch.setattr(pd, "preguntar", lambda *a, **k: pytest.fail("no debe preguntar"))
    p = pd.PaginaDesinstalador()
    p.cargado = True                       # que showEvent no lea los programas reales
    p.programas = [des.Programa("Juego", "2.0", "Estudio", "2026-09-23", 5 * 1024 ** 3,
                                ubicacion=r"C:\Juego"),
                   des.Programa("Editor", "1.0", "Empresa")]
    p._leido = True
    p._llenar()
    yield p, avisos, pd
    p.deleteLater()
    app.processEvents()


def test_titulo_y_volver_a_leer(pagina):
    p, _, pd = pagina
    assert p.cabecera.titulo.text() == "Programas"
    assert p.b_actualizar.text() == "Volver a leer"
    assert pd.RELEER == "Volver a leer"


def test_forzada_fuera_de_la_barra(pagina):
    from PySide6.QtWidgets import QPushButton
    p, _, _ = pagina
    textos = [b.text() for b in p.lista_tarjeta.findChildren(QPushButton)]
    assert not any("forzada" in t.lower() for t in textos)
    assert not hasattr(p, "b_forzar")


def test_mas_opciones_tiene_vigilar_y_restos(pagina):
    p, _, _ = pagina
    assert p.b_mas.text() in ("Más opciones ▾", "Más ▾")
    acciones = [a for a in p.menu_mas.actions() if not a.isSeparator()]
    textos = [a.text() for a in acciones]
    assert textos == ["Instalar y vigilar…", "Buscar restos sin desinstalar", "Buscar restos antiguos",
                      "Avisar al instalar un programa nuevo"]
    assert all(a.toolTip() for a in acciones)


def test_bloquear_apaga_mas_opciones(pagina):
    p, _, _ = pagina
    p._bloquear(True)
    assert not p.b_mas.isEnabled()
    p._bloquear(False)
    assert p.b_mas.isEnabled()


def test_doble_clic_muestra_detalles_y_no_desinstala(pagina, monkeypatch):
    p, avisos, _ = pagina
    monkeypatch.setattr(p, "desinstalar", lambda: pytest.fail("el doble clic no desinstala"))
    monkeypatch.setattr(p, "forzar", lambda: pytest.fail("el doble clic no fuerza"))
    fila = next(i for i in range(p.t.rowCount()) if p.t.item(i, 0).data(0x0100).nombre == "Juego")
    p.t.doubleClicked.emit(p.t.model().index(fila, 0))
    assert len(avisos) == 1
    _, titulo, texto = avisos[0][:3]
    assert titulo == "Juego"
    assert "Editor: Estudio" in texto and "Versión: 2.0" in texto and r"C:\Juego" in texto
    assert "!" not in texto and "—" not in texto


def test_detalles_omiten_datos_vacios(pagina):
    from nightkeeper.core import desinstalador as des
    p, _, _ = pagina
    texto = p.texto_detalles(des.Programa("Solo nombre"))
    assert "Editor" not in texto and "Tamaño" not in texto
    assert "Desinstalar" in texto
