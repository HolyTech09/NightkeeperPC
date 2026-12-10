"""Ronda 2, grupo ventana: avisos de la bandeja, tareas a medias, errores, respaldos y contraste."""
from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


# ---------------------------------------------------------------- aviso del mantenimiento automatico
AHORA = datetime(2026, 12, 4, 9, 30)


def _corrida(**extra):
    c = {"inicio": "2026-12-04T03:00:00"}
    c.update(extra)
    return c


def _aviso(c, avisada=""):
    from nightkeeper.gui.ventana import aviso_de_corrida
    return aviso_de_corrida(c, avisada, AHORA)


def test_sin_corrida_o_sin_problemas_no_avisa():
    assert _aviso(None) is None
    assert _aviso(_corrida()) is None
    assert _aviso(_corrida(pospuesta="con batería", errores=["x"])) is None


def test_corrida_con_fallos_avisa_una_sola_vez():
    c = _corrida(fallidas=[["Temporales", "en uso"]])
    tipo, titulo, texto = _aviso(c)
    assert tipo == "informe" and "Temporales" in texto
    assert _aviso(c, avisada=c["inicio"]) is None


def test_disco_que_empeora_lleva_a_la_salud():
    c = _corrida(discos=["Samsung: 8 sectores reasignados"], errores=["otro"])
    tipo, _, texto = _aviso(c)
    assert tipo == "disco" and "y 1 más" in texto


def test_corrida_vieja_o_fecha_rara_no_avisa():
    assert _aviso({"inicio": "2026-12-01T03:00:00", "errores": ["x"]}) is None
    assert _aviso({"inicio": "ayer", "errores": ["x"]}) is None


# ---------------------------------------------------------------- tareas a medias
def test_ocupado_cuenta_y_suelta_aunque_falle():
    from nightkeeper.gui import comunes
    with comunes.ocupado("Instalación de drivers"):
        with comunes.ocupado("Instalación de drivers"):
            assert comunes.tareas_ocupadas() == ["Instalación de drivers"]
        assert comunes.tareas_ocupadas() == ["Instalación de drivers"]
    assert comunes.tareas_ocupadas() == []
    with pytest.raises(RuntimeError):
        with comunes.ocupado("Desinstalación"):
            raise RuntimeError("x")
    assert comunes.tareas_ocupadas() == []
    comunes.soltar_ocupado("nada")            # soltar de mas no rompe
    assert comunes.tareas_ocupadas() == []


# ---------------------------------------------------------------- detalle de los errores
def test_detalle_guardado_y_acotado():
    from nightkeeper.gui import comunes
    comunes.recordar_detalle("falló", "Traceback completo")
    assert comunes.detalle_de("falló") == "Traceback completo"
    assert comunes.detalle_de("otro texto") == "otro texto"
    for i in range(40):
        comunes.recordar_detalle(f"e{i}", "t")
    assert len(comunes._detalles) <= 20 and comunes.detalle_de("falló") == "falló"


# ---------------------------------------------------------------- accesos directos y papelera
def test_texto_papelera_explica_lo_que_no_se_toco():
    from nightkeeper.core.sistema import ResultadoPapelera
    from nightkeeper.gui.pagina_herramientas import texto_papelera
    assert texto_papelera(ResultadoPapelera(True), 3) == "Se mandaron 3 accesos a la papelera."
    t = texto_papelera(ResultadoPapelera(True, [r"E:\a.lnk"]), 3)
    assert "2 de 3" in t and r"E:\a.lnk" in t and "para siempre" in t
    assert "no se pudieron" in texto_papelera(ResultadoPapelera(False), 2)


# ---------------------------------------------------------------- respaldos pesados fuera de OneDrive
def test_respaldos_pesados_en_localappdata(monkeypatch, tmp_path):
    from nightkeeper.core import sistema
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    c = sistema.carpeta_respaldos_pesados(crear=False)
    assert c == tmp_path / "Local" / "NightkeeperPC" / "respaldos" and not c.exists()
    assert sistema.carpeta_respaldos_pesados().is_dir()


def test_respaldos_pesados_sin_localappdata(monkeypatch, tmp_path):
    from nightkeeper.core import sistema
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    assert sistema.carpeta_respaldos_pesados(crear=False) == (
        tmp_path / "AppData" / "Local" / "NightkeeperPC" / "respaldos")


def test_segundos_inactivo_no_falla():
    from nightkeeper.core import sistema
    assert sistema.segundos_inactivo() >= 0


# ---------------------------------------------------------------- contraste
def _luz(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def _contraste(a, b):
    x, y = sorted((_luz(a), _luz(b)))
    return (y + 0.05) / (x + 0.05)


def test_texto_apagado_con_contraste_aa():
    from nightkeeper.gui import tema
    for fondo in (tema.FONDO, tema.SUPERFICIE):          # fondo de la ventana y de las tarjetas
        for texto in (tema.APAGADO, tema.SECUNDARIO, tema.TEXTO, tema.VERDE, tema.AMBAR, tema.ROJO,
                      tema.ACENTO):
            assert _contraste(texto, fondo) >= 4.5, (texto, fondo)
    assert _contraste(tema.SOBRE_ACENTO, tema.ACENTO) >= 4.5      # texto blanco del boton principal


# ---------------------------------------------------------------- dialogos y teclado (sin pantalla)
@pytest.fixture
def app():
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def test_preguntar_enter_y_escape_dicen_que_no(app):
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QMessageBox
    from nightkeeper.gui import comunes
    visto = {}

    def mirar():
        m = next(w for w in app.topLevelWidgets() if isinstance(w, QMessageBox) and w.isVisible())
        visto["defecto"] = m.defaultButton().text()
        visto["escape"] = m.escapeButton().text()
        m.defaultButton().click()

    QTimer.singleShot(0, mirar)
    assert comunes.preguntar(None, "Borrar", "¿Seguro?", si="Borrar", peligro=True) is False
    assert visto == {"defecto": "Cancelar", "escape": "Cancelar"}


def test_boton_analizar_con_teclado(app):
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent
    from nightkeeper.gui.efectos import BotonAnalisis
    b = BotonAnalisis()
    clics = []
    b.clicked.connect(lambda: clics.append(1))
    for tecla in (Qt.Key_Return, Qt.Key_Space):
        app.sendEvent(b, QKeyEvent(QEvent.KeyPress, tecla, Qt.NoModifier))
    assert clics == [1, 1] and b.focusPolicy() == Qt.TabFocus
    b.poner("ANALIZANDO", "", trabajando=True)
    app.sendEvent(b, QKeyEvent(QEvent.KeyPress, Qt.Key_Return, Qt.NoModifier))
    assert clics == [1, 1]


# ---------------------------------------------------------------- revision
def test_corrida_en_curso_espera_a_terminar():
    c = _corrida(en_curso=True, errores=["x"])
    assert _aviso(c) is None
    tipo, _, texto = _aviso({**c, "en_curso": False})
    assert tipo == "informe" and ".." not in texto


def test_texto_papelera_sin_cuenta_si_otros_fallaron():
    from nightkeeper.core.sistema import ResultadoPapelera
    from nightkeeper.gui.pagina_herramientas import texto_papelera
    t = texto_papelera(ResultadoPapelera(False, [r"E:\a.lnk"]), 3)
    assert "2 de 3" not in t and "no se pudieron" in t and r"E:\a.lnk" in t


# ---------------------------------------------------------------- arranque: paginas bajo demanda
def test_cada_seccion_tiene_su_pagina():
    """Las paginas se importan al crearlas (ventana.clase_de_pagina): cada seccion debe tener la suya
    y ser distinta, y el orden de creacion debe incluirlas todas una vez."""
    from PySide6.QtWidgets import QWidget
    from nightkeeper.gui.ventana import ORDEN_DE_CREACION, SECCIONES, clase_de_pagina
    clases = [clase_de_pagina(clave) for _, clave in SECCIONES]
    assert all(issubclass(c, QWidget) for c in clases)
    assert len(set(clases)) == len(SECCIONES)
    assert sorted(ORDEN_DE_CREACION) == sorted(c for _, c in SECCIONES)
    with pytest.raises(KeyError):
        clase_de_pagina("no existe")


def test_tema_usa_una_sola_familia_por_regla():
    """Con lista de respaldo en font-family («"X", "Y"») Qt tarda ~250 ms mas en el primer pintado.
    La letra base la pone app.setFont; cada font-family de la hoja nombra una sola familia."""
    import re
    from nightkeeper.gui import tema
    familias = re.findall(r"font-family:([^;}]*)", tema._qss("Segoe UI", "Segoe UI"))
    assert familias
    assert all("," not in f for f in familias), familias
